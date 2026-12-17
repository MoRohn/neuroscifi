"""v1 lane N2, spec-v1 N-e (findings N4, N6): an operation acknowledged, a step passed and a goal verified another way
are three separate facts, and every surface says the same one.

- The task report: an act that could not be checked says it acted and could not check, lists the operations it
  performed, what else in the place changed or that nothing did (the whole-place comparison of lane N1), why a place
  was not compared (never "checked"), and the undo that really exists.
- The daily summary (`nsf nervous status`): only a step checked another way counts as checked and passed; the day's
  ended tasks are said by their report's outcome.
- The activity history: the console's task listing (`orchestrator.listing`, its status) and `nsf nervous explain`
  (its outcome line and the report's own first sentence).
- Presence: only a verified action is an achievement; every finished action carries its report's outcome.

The four agree for a verified run, an unverified run and a run that failed because something else changed. Expected
words come from the spec's wording and the place's own files, never from the code's output."""
import pytest

from nervous_loopkit import Scripted, act, call, handle
from neuroscifi.nervous import explain, loop, report, status, vocab, words
from neuroscifi.presence import aggregator
from neuroscifi.webcortex import orchestrator, state
from test_end_to_end import Product

RENAME_PLAN = {"intentions": [{"verb": "organize", "object": "notes.txt", "expect": [],
                               "parameters": {"path": "notes.txt", "to": "ideas.txt"}}],
               "goal": [{"p": "file_exists", "path": "ideas.txt"}, {"p": "file_absent", "path": "notes.txt"}]}
# the model composes the greeting itself: the goal holds only the text that was written (R-12 "composed")
GREETING = "Write a short greeting into hi.txt in my workspace"
GREETING_PLAN = {"intentions": [{"verb": "create", "object": "hi.txt", "expect": [], "parameters": {"path": "hi.txt"}}],
                 "goal": [{"p": "file_contains", "path": "hi.txt", "text": "Good morning, Ada"}]}


@pytest.fixture
def product(tmp_path, monkeypatch):
    p = Product(tmp_path, monkeypatch)
    try:
        yield p
    finally:
        p.db.close()


def _verified(p):
    p.submit("Rename notes.txt to ideas.txt in my workspace")
    return p.work(Scripted(RENAME_PLAN, [lambda m: [act(0, "move", handle(m, "notes.txt"))],
                                         [call("finish", summary="done")]]))


def _unverified(p):
    p.submit(GREETING)
    return p.work(Scripted(GREETING_PLAN, [[act(0, "write", None, {"text": "Good morning, Ada"})],
                                           [call("finish", summary="done")]]))


def _collateral(p):
    p.submit("Rename notes.txt to ideas.txt in my workspace")
    def gone(m):     # Day 1 (DAY1-L01): made by something else while the task runs, no longer by a mis-bound removal
        (p.ws / "keep.txt").unlink()
        return [call("finish", summary="done")]
    return p.work(Scripted(RENAME_PLAN, [lambda m: [act(0, "move", handle(m, "notes.txt"))], gone]))


def _surfaces(p, task_id):
    """(report, listing status, explain lines, presence candidate) of one finished action task."""
    task = state.task(p.db, task_id)
    listed = next(t for t in orchestrator.listing(p.db) if t["id"] == task_id)
    _rows, lines = explain.explain(p.db, task_id, p.clock())
    presence = aggregator.derive(p.db, p.path, p.clock(), worker_alive=False, voice=False)
    (cand,) = [c for c in presence["activities"] if c["task_id"] == task_id]
    return task["result"], listed["status"], lines, cand


STATUS_OF = {"verified": "completed", "unverified": "partial", "failed": "failed"}


@pytest.mark.parametrize("run,outcome", [(_verified, "verified"), (_unverified, "unverified"),
                                         (_collateral, "failed")])
def test_n2_the_report_the_history_and_presence_say_the_same_outcome(product, run, outcome):
    p = product
    (p.ws / "keep.txt").write_text("keep")
    p.grant_workspace()
    out = run(p)
    rep, listed, lines, cand = _surfaces(p, out["id"])
    assert rep["action"]["outcome"] == outcome, rep
    assert listed == STATUS_OF[outcome] == vocab.TASK_STATUS_OF[outcome]                   # the console's history
    assert any(line.startswith("Outcome: " + words.OUTCOME_WORDS[outcome]) for line in lines), lines
    assert "The task's report says: " + rep["answer"][0]["text"] in lines                # the CLI's history
    assert cand["outcome"] == outcome                                                     # Presence
    assert (cand["concept"] == "achievement") == (outcome == "verified")
    if outcome == "failed":
        assert cand["concept"] == "error"
    said = " ".join(rep["limitations"])
    if outcome == "verified":
        assert rep["answer"][0]["text"].startswith("Your Neuro agent did what was asked and checked")
        assert "Nothing else in the place changed" in said and rep["action"]["place_compared"] is True
    elif outcome == "unverified":
        text = rep["answer"][0]["text"]
        assert text.startswith("Your Neuro agent acted on the request;") and "did what was asked" not in text
        assert "not checked another way" in text
        assert "What was done: wrote hi.txt." in said                                    # the operation performed
        assert "Nothing else in the place changed" in said                               # what was left untouched
        assert "How to undo it: remove hi.txt, which was made new." in said              # the undo that exists
        assert (p.ws / "hi.txt").read_text() == "Good morning, Ada"
    else:
        assert not (p.ws / "keep.txt").exists()
        assert rep["action"]["other_changes"] == ["keep.txt"]
        assert "What was done: moved notes.txt to ideas.txt." in said      # keep.txt went by something else
        assert "keep.txt" in said and "not counted as done" in said
        assert "move ideas.txt back to notes.txt" in said
        assert "Nothing else in the place changed" not in said


def test_n2_the_daily_summary_agrees_with_the_three_reports(product):
    p = product
    (p.ws / "keep.txt").write_text("keep")
    p.grant_workspace()
    outcomes = []
    for run in (_verified, _unverified, _collateral):
        if not (p.ws / "notes.txt").exists():
            (p.ws / "ideas.txt").rename(p.ws / "notes.txt")
        outcomes.append(run(p)["result"]["action"]["outcome"])
    assert outcomes == ["verified", "unverified", "failed"]
    out, lines = status.build(p.db, p.clock(), web_on=None)
    assert out["today"]["ended"] == {"verified": 1, "unverified": 1, "failed": 1}
    assert "Action tasks that ended today: 1 done and checked; 1 acted, not checked; 1 not done." in lines
    # a step counts as checked and passed only when another way read it back (independent channel); from the rows
    rows = p.db.execute("SELECT channel, verdict, decision, result FROM nervous_steps").fetchall()
    independent = sum(1 for c, v, d, r in rows if d == "allowed" and r != "performing" and v == "pass"
                      and c == "independent")
    same = sum(1 for c, v, d, r in rows if d == "allowed" and r != "performing" and v == "pass"
               and c != "independent")
    assert (out["today"]["passed"], out["today"]["same_place"]) == (independent, same)
    (today,) = [line for line in lines if line.startswith("Today:")]
    assert f"; {independent} checked another way and passed," in today


def test_n2_control_an_untouched_file_in_the_folder_changes_nothing(product):
    """Control: an unrelated file present before and after (untouched) leaves the verified report as it was."""
    p = product
    (p.ws / "unrelated.md").write_text("mine")
    p.grant_workspace()
    out = _verified(p)
    rep = out["result"]
    assert rep["action"]["outcome"] == "verified" and "other_changes" not in rep["action"]
    assert (p.ws / "unrelated.md").read_text() == "mine"


def test_n2_presence_shows_an_unverified_action_as_not_an_achievement_and_a_verified_one_as_one(product):
    p = product
    p.grant_workspace()
    out = _unverified(p)
    presence = aggregator.derive(p.db, p.path, p.clock(), worker_alive=False, voice=False)
    (cand,) = [c for c in presence["activities"] if c["task_id"] == out["id"]]
    assert cand["concept"] is None and cand["outcome"] == "unverified"
    assert cand["detail"] == "Action ended; its result was not checked another way"


# ---- the place not compared is said so, never "checked" ----------------------------------------------------------------

@pytest.mark.parametrize("why,words_", [("no_listing", "gives no list of everything in it to compare"),
                                        ("too_large", "longer than one answer holds")])
def test_n2_a_place_that_was_not_compared_says_so_and_never_checked(why, words_):
    rep = report.build(objective="Fill in the form", outcome="verified", channel="independent", episode=None, steps=1,
                       levels=["structure"], checked=[{"p": "value_equals", "subject": "name", "value": "Ada",
                                                       "evidence": "read_back"}], place_unchecked=why)
    (line,) = [x for x in rep["limitations"] if x.startswith("Whether anything else in the place changed")]
    assert line == f"Whether anything else in the place changed was not compared: {words.PLACE_WHY[why]}."
    assert words_ in line and "checked" not in line and rep["action"]["place_compared"] is False


def test_n2_a_site_an_application_or_a_phone_has_no_listing_to_compare():
    class Fake:
        intentions = {}
        objective = "Fill in the form"

    for kind in ("web", "desktop", "mobile"):
        fake = Fake()
        fake.env = type("Env", (), {"kind": kind})()
        assert loop.Loop.other_changes(fake, [], None, {}, {}) == ([], "no_listing")


def test_n2_a_service_change_says_there_is_no_undo():
    rep = report.build(objective="Save hello through the echo tool", outcome="unverified", channel="same_channel",
                       episode=None, steps=1, levels=["api"], unchecked=True,
                       checked=[{"p": "field_equals", "subject": "echo", "value": "hello", "evidence": "acknowledged"}],
                       operations=[{"op": "mcp_call", "said": "called the tool echo"}])
    assert "What was done: called the tool echo." in rep["limitations"]
    assert any(x.startswith("There is no undo for this (called the tool echo): it went through a service") for x in rep["limitations"])
    # the phrase comes from the step row's arguments, each slot as a whole word (TOOL is not TO + "OL")
    assert words.operation_words({"op": "mcp_call", "args": {"tool": "echo", "server": "echo"}}) == \
        "called the tool echo"
    assert words.operation_words({"op": "move_path", "args": {"path": "a.txt", "to": "TOOLS/a.txt"}}) == \
        "moved a.txt to TOOLS/a.txt"


# ---- n1's schema refusal in its own words ----------------------------------------------------------------------------

def test_n2_a_schema_refusal_is_not_said_as_a_value_that_did_not_come_from_the_request():
    text = report.sentence("refused", "none", "Set the supplier", words.SCHEMA_REASON)
    assert "the arguments were not in the form the tool takes" in text
    assert report.REASON_WORDS["value_not_in_plan"] not in text
    step = {"n": 1, "intention": {"verb": "edit", "object": "supplier"}, "decision": "refused",
            "refusal": "value_not_in_plan"}
    assert explain.step_sentence(step, schema=True).endswith("refused: the arguments were not in the form the tool "
                                                             "takes; nothing was done.")
    # control: an authority refusal with the same stored word keeps its own words
    assert explain.step_sentence(step).endswith("refused: the value did not come from the request; nothing was done.")
