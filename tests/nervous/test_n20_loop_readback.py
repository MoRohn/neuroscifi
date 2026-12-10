"""Lane N20 in the loop, through the product's runner (tests/nervous/test_end_to_end.Product: `nsf nervous grant`,
the console's submit, the scheduler's claim, orchestrator.run with the real cli level; the answer model scripted):
ruling R-18 (the loop reads the result back itself, each read decided by authority at `observe` and charged), ruling
R-15 (an episode is a learning source only when every passed goal claim was read back or held before) and the goal
check's `verify` event written once when the model answers in plain text after a `finish` that did not end the task.
"""
import pytest

from nervous_loopkit import Scripted, act, call, events, handle
from neuroscifi.nervous import experience, explain, loop, record, skills
from test_end_to_end import Product


@pytest.fixture
def product(tmp_path, monkeypatch):
    p = Product(tmp_path, monkeypatch)
    try:
        yield p
    finally:
        p.db.close()


def verify_events(db, task_id) -> list:
    return [d for k, d in events(db, task_id) if k == "decision" and d.get("phase") == "verify" and "claims" in d]


# ---- ruling R-18: a relation the loop checks on its own read-back ---------------------------------------------------
QUOTE = "Write \"see you at noon\" into note.txt in my workspace"
QUOTE_PLAN = {"intentions": [{"verb": "create", "object": "note.txt", "expect": [], "parameters": {"path": "note.txt"}}],
              "goal": [{"p": "same_text", "path": "note.txt", "text": "see you at noon"}]}


@pytest.mark.parametrize("written, status", [("see you at noon\n", "completed"), ("see you at one\n", "failed")])
def test_r18_a_write_is_verified_only_when_code_finds_what_the_owner_quoted(product, written, status):
    p = product
    p.grant_workspace()
    task = p.submit(QUOTE)
    out = p.work(Scripted(QUOTE_PLAN, [[act(0, "write", None, {"text": written})], [call("finish", summary="done")]]))
    action = out["result"]["action"]
    assert out["status"] == status, (out["result"], events(p.db, task["id"]))
    if status == "completed":
        assert action["outcome"] == "verified" and action["channel"] == "independent"
        assert action["checked"] == [{"p": "same_text", "subject": "note.txt", "value": "see you at noon",
                                      "evidence": "read_back"}]
        assert "checked the result another way" in out["result"]["answer"][0]["text"]
    else:                     # the model wrote its own text and said it was done: code reads it back and rejects it
        assert action["outcome"] == "failed" and action["checked"] == []
    (event,) = verify_events(p.db, task["id"])
    assert event["goal"] == ("pass" if status == "completed" else "fail")


def test_r18_a_grant_revoked_after_the_write_ends_the_task_unverified(product):
    p = product
    gid = p.grant_workspace()
    task = p.submit(QUOTE)

    def revoke(messages):
        assert p.nsf("revoke", gid) == 0             # after the write, before the model says it is done
        return [call("finish", summary="done")]
    out = p.work(Scripted(QUOTE_PLAN, [[act(0, "write", None, {"text": "see you at noon\n"})], revoke]))
    assert (p.ws / "note.txt").read_text() == "see you at noon\n"
    assert out["status"] == "failed" and out["result"]["action"]["reason"] == "grant_revoked", out["result"]
    assert verify_events(p.db, task["id"]) == []                    # the task stopped: nothing was read back


def test_r18_a_read_back_refused_mid_check_leaves_the_result_not_checked(product, monkeypatch):
    p = product
    gid = p.grant_workspace()
    task = p.submit(QUOTE)
    real = loop.Loop.read_paths

    def revoked_first(self, paths):           # the owner revokes between the final look and the read of the files
        assert p.nsf("revoke", gid) == 0
        return real(self, paths)
    monkeypatch.setattr(loop.Loop, "read_paths", revoked_first)
    out = p.work(Scripted(QUOTE_PLAN, [[act(0, "write", None, {"text": "see you at noon\n"})],
                                       [call("finish", summary="done")]]))
    action = out["result"]["action"]
    assert (p.ws / "note.txt").read_text() == "see you at noon\n"
    # the change was made, but the loop could not read it back: never `verified`
    assert out["status"] == "partial" and action["outcome"] == "unverified", out["result"]
    refused = [d for k, d in events(p.db, task["id"]) if k == "decision" and d.get("read_back")]
    assert refused == [{"phase": "verify", "read_back": "read_file", "refused": "no_grant"}]
    (event,) = verify_events(p.db, task["id"])
    assert event["goal"] == "unknown" and event["not_checked"] == [
        {"p": "same_text", "subject": "note.txt", "why": "not_read"}]
    assert action["not_checked"] == event["not_checked"]
    assert any(x.startswith("Not checked: whether the file note.txt holds exactly")
               and "the reading it needs was refused" in x for x in out["result"]["limitations"])
    _value, lines = explain.explain(p.db, task["id"], p.clock())
    assert any(line.startswith("Not checked: ") for line in lines)


def test_r18_the_read_back_counts_against_the_grants_daily_operations(product):
    p = product
    assert p.nsf("grant", "files", str(p.ws), "--up-to", "persistent", "--ops", "2") == 0
    task = p.submit(QUOTE)
    out = p.work(Scripted(QUOTE_PLAN, [[act(0, "write", None, {"text": "see you at noon\n"})],
                                       [call("finish", summary="done")]]))
    # the first look and the write were the day's two operations: the final look and the read are refused
    assert out["status"] == "partial" and out["result"]["action"]["outcome"] == "unverified", out["result"]
    refused = [d["refused"] for k, d in events(p.db, task["id"]) if k == "decision" and d.get("read_back")]
    assert refused == ["budget_day", "budget_day"]


def test_r18_each_read_back_is_one_operation(product):
    p = product
    gid = p.grant_workspace()
    p.submit(QUOTE)
    p.work(Scripted(QUOTE_PLAN, [[act(0, "write", None, {"text": "see you at noon\n"})],
                                 [call("finish", summary="done")]]))
    used = record.usage(p.db, gid, record.day_of(p.clock()))
    assert used["operations"] == 4           # the first look, the write, the final look and the read of note.txt


# ---- ruling R-15: learning is stricter than the outcome --------------------------------------------------------------
BOTH = "Rename notes.txt to ideas.txt in my workspace and write a summary of it into summary.txt"
BOTH_PLAN = {"intentions": [{"verb": "organize", "object": "notes.txt", "expect": [],
                             "parameters": {"path": "notes.txt", "to": "ideas.txt"}},
                            {"verb": "create", "object": "summary.txt", "expect": [],
                             "parameters": {"path": "summary.txt"}}],
             "goal": [{"p": "file_exists", "path": "ideas.txt"}, {"p": "file_absent", "path": "notes.txt"},
                      {"p": "file_contains", "path": "summary.txt", "text": "A greeting."}]}


def test_r15_one_read_back_beside_composed_text_is_verified_but_no_learning_source(product):
    """Before lane N20 the goal's channel was `independent` on ONE read-back claim, so this episode (the summary's
    text is the model's own, `composed`) became a skill source and a worked example."""
    p = product
    p.grant_workspace()
    task = p.submit(BOTH)
    out = p.work(Scripted(BOTH_PLAN, [lambda m: [act(0, "move", handle(m, "notes.txt"))],
                                      [act(1, "write", None, {"text": "A greeting."})],
                                      [call("finish", summary="done")]]))
    action = out["result"]["action"]
    assert out["status"] == "completed" and action["outcome"] == "verified", out["result"]     # R-12 stays
    assert [c["evidence"] for c in action["checked"]] == ["read_back", "read_back", "composed"]
    (episode,) = record.episodes(p.db, task_id=task["id"])
    assert episode["outcome"] == "verified" and episode["channel"] == "same_channel"
    assert all(s["channel"] == "independent" for s in record.steps(p.db, episode["id"]) if s["result"] == "performed")
    assert experience.examples(p.db, episode["intent_class"], episode["env_class"]) == []
    assert skills.candidates(p.db, episode["intent_class"], episode["env_class"], 5) == []
    text =out["result"]["answer"][0]["text"]
    assert "checked part of the result another way" in text
    assert any("Only part of the result was read back" in x for x in out["result"]["limitations"])


def test_r15_every_claim_read_back_is_a_learning_source(product):
    p = product
    p.grant_workspace()
    task = p.submit(QUOTE)
    p.work(Scripted(QUOTE_PLAN, [[act(0, "write", None, {"text": "see you at noon\n"})],
                                 [call("finish", summary="done")]]))
    (episode,) = record.episodes(p.db, task_id=task["id"])
    assert (episode["outcome"], episode["channel"]) == ("verified", "independent")
    assert len(experience.examples(p.db, episode["intent_class"], episode["env_class"])) == 1


# ---- the final `verify` event is written once ------------------------------------------------------------------------
def test_a_plain_answer_after_a_finish_that_did_not_end_the_task_checks_nothing_again(product):
    """The model said `finish` while the goal failed (the task does not end on it), then answered in plain text; a plain
    answer is a finish (SPEC 8.6), and before lane N20 the goal was checked, and its `verify` event written, twice."""
    p = product
    p.grant_workspace()
    task = p.submit("Rename notes.txt to ideas.txt in my workspace")
    plan = {"intentions": [{"verb": "organize", "object": "notes.txt", "expect": [],
                            "parameters": {"path": "notes.txt", "to": "ideas.txt"}}],
            "goal": [{"p": "file_exists", "path": "ideas.txt"}]}
    out = p.work(Scripted(plan, [[call("finish", summary="done")], "Done."]))
    assert out["status"] == "failed" and out["result"]["action"]["outcome"] == "failed", out["result"]
    assert len(verify_events(p.db, task["id"])) == 1
