"""The wiring lane N17: the runner's Setup by name (R1), ruling R-12 (verification honesty), the organs' call sites in
the loop (B), the mesh wiring (C) and the smaller seams (D). The scripted gateway stands in for the answer model; the
fake web levels of nervous_loopkit stand in for a browser unless a test says otherwise."""
import json

import pytest

from nervous_loopkit import Scripted, World, act, act_task, call, events, fake_web, grant, handle, individual, run
from neuroscifi.nervous import explain, loop, record, report, skills, verify, vocab, words
from neuroscifi.nervous import percept as pc
from neuroscifi.webcortex import state

NAME = {"intentions": [{"verb": "edit", "object": "your name", "expect": [], "parameters": {"name": "Ada"}}],
        "goal": [{"p": "value_equals", "target": {"role": "textbox"}, "value": "Ada"}]}


@pytest.fixture
def world(tmp_path):
    db, path = individual(tmp_path)
    try:
        yield db, path, tmp_path
    finally:
        db.close()


def web(db, w, **spec):
    return grant(db, environment="web", scope_value=w.domain, loopback=True, risk_max="persistent", **spec)


def fill(value):
    return lambda m: [act(0, "enter_text", handle(m, "Your name"), value)]


# ---- R1: the runner names Setup's fields ---------------------------------------------------------------------------
def test_r1_the_runner_gives_the_loop_its_skipped_levels_and_never_turns_trials_on(world, monkeypatch):
    """The skills lane inserted `trial_in_use` before `skipped` in Setup; the runner passed `skipped` by position, so
    the skipped levels became `trial_in_use` (truthy: eligible skills offered as tools) and B2's reason was lost."""
    db, path, _tmp = world
    seen = []
    real = loop.Loop

    class Spy(real):
        def __init__(self, setup):
            seen.append(setup)
            super().__init__(setup)
    monkeypatch.setattr(loop, "Loop", Spy)
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    run(db, path, task_id, Scripted(NAME, [fill({"param": "name"}), [call("finish", summary="ok")]]),
        factories=fake_web(w))
    (setup,) = seen
    assert setup.trial_in_use is False and isinstance(setup.skipped, dict) and setup.secrets == {}


# ---- A: ruling R-12 ------------------------------------------------------------------------------------------------
def test_r12_the_owners_value_read_back_on_a_fresh_look_is_verified(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    out = run(db, path, task_id, Scripted(NAME, [fill({"param": "name"}), [call("finish", summary="ok")]]),
              factories=fake_web(w))
    action = out["result"]["action"]
    assert (out["status"], action["outcome"], action["channel"]) == ("completed", "verified", "independent")
    assert action["checked"] == [{"p": "value_equals", "subject": "textbox", "value": "Ada", "evidence": "read_back"}]
    assert action["independent"] is True
    assert any("textbox shows “Ada” when read back after the action" in x for x in out["result"]["limitations"])


def test_r12_text_the_model_composed_and_wrote_is_done_not_independently_checked(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name")
    plan = {"intentions": [{"verb": "edit", "object": "your name", "expect": [], "parameters": {}}],
            "goal": [{"p": "value_equals", "target": {"role": "textbox"}, "value": "Bob"}]}
    out = run(db, path, task_id, Scripted(plan, [fill({"text": "Bob"}), [call("finish", summary="ok")]]),
              factories=fake_web(w))
    action = out["result"]["action"]
    assert (out["status"], action["outcome"], action["channel"]) == ("partial", "unverified", "same_channel")
    assert [c["evidence"] for c in action["checked"]] == ["composed"]
    assert out["result"]["answer"][0]["text"].startswith("Your Neuro agent acted on the request; done, not "
                                                         "independently checked: Fill in your name")
    assert vocab.TASK_STATUS_OF[action["outcome"]] == out["status"]
    episode = record.episode(db, action["episode"])
    assert (episode["outcome"], episode["channel"], episode["reason"]) == ("unverified", "same_channel", None)
    # never a skill's source: the skills lane takes verified, independently checked episodes only
    assert skills.candidates(db, episode["intent_class"], episode["env_class"], 1) == []
    _rows, lines = explain.explain(db, task_id, 0.0)
    assert any(line.startswith("Outcome: done, not independently checked") for line in lines), lines
    assert "What the final check read: textbox shows “Bob” and holds the text that was written; whether that text " \
           "is right was not checked." in lines


def test_r12_a_goal_that_held_at_the_first_look_proves_nothing(world):
    db, path, _tmp = world
    w = World()
    w.value = "Ada"
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    out = run(db, path, task_id, Scripted(NAME, [fill({"param": "name"}), [call("finish", summary="ok")]]),
              factories=fake_web(w))
    assert out["status"] == "partial" and [c["evidence"] for c in out["result"]["action"]["checked"]] == ["unchanged"]
    verdicts = [d for k, d in events(db, task_id) if k == "decision" and d.get("phase") == "verify"]
    assert verdicts[-1]["evidence"] == ["unchanged"] and verdicts[-1]["channel"] == "same_channel"


def _service(*, answer=None, tools=("get_note", "update_note")):
    b = pc.Builder("service", "service:ng_1", "home")
    b.fact("server", "notes")
    for name in tools:
        b.affordance(b.entity(f"tool:{name}", "tool", f"notes.{name}", None), ["edit"], ["api"])
        b.block(f"tool:{name}#description", f"The {name} tool, which reads or writes")
    if answer is not None:
        b.fact("tool", "update_note")
        b.fact("result", answer)
        b.entity("result:title", "field", "title", str(answer.get("title")))
        b.block("result#0", json.dumps(answer))
    return b.build(env_class="0" * 16, at=0.0)


def test_r12_evidence_of_a_tool_answer():
    after = _service(answer={"updated": True, "title": "Milk"})
    updated = {"p": "text_contains", "target": "page", "text": "updated"}
    titled = {"p": "field_equals", "path": "title", "value": "Milk"}
    # the changing call's own answer: acknowledged; the same answer from a read made after a change: read back
    assert verify.evidence(updated, after, answer_read=False) == "acknowledged"
    assert verify.evidence(titled, after, answer_read=False) == "acknowledged"
    assert verify.evidence(titled, after, answer_read=True, objective="Set the title to Milk") == "read_back"
    # ... unless the model composed the value and the owner never said it
    assert verify.evidence(titled, after, answer_read=True, objective="Set the title",
                           written={"paths": set(), "texts": ['{"title": "Milk"}']}) == "composed"
    # the tools' descriptions are a fresh read of the server, not the call's answer
    view = verify.without_answer(after)
    assert [b.text for b in view.text] == ["The get_note tool, which reads or writes",
                                           "The update_note tool, which reads or writes"]
    assert "result" not in view.facts and not [e for e in view.entities if e.role == "field"]
    # text the server always shows (a description) was there at the first look: it proves nothing
    static = {"p": "text_contains", "target": "page", "text": "reads or writes"}
    assert verify.evidence(static, after, first=_service()) == "unchanged"


def test_r12_reads_and_channels():
    from neuroscifi.nervous.environments import Environment
    from neuroscifi.nervous.levels import Operation
    env = Environment("service", "service:ng_1", "home", "ng_1", None, {"tool_risks": {"notes.get": "observe"}})
    read = Operation("mcp_call", "api", "edit", "call", 0, (), {"tool": "notes.get"})
    write = Operation("mcp_call", "api", "edit", "call", 0, (), {"tool": "notes.update"})
    assert verify.reads(read, env) and not verify.reads(write, env)
    assert verify.channel_for(write, [], env, {"api"}).channel == "same_channel"


def test_r12_report_words_and_mapping():
    rep = report.build(objective="Sort the list", outcome="unverified", channel="same_channel", episode=None, steps=1,
                       levels=["cli"], checked=[{"p": "file_exists", "subject": "names.txt", "value": None,
                                                 "evidence": "composed"}], unchecked=True)
    assert rep["answer"][0]["text"] == ("Your Neuro agent acted on the request; done, not independently checked: "
                                        "Sort the list.")
    assert "What the final check read: the file names.txt exists and holds the text that was written; whether that " \
           "text is right was not checked." in rep["limitations"]
    assert rep["action"]["independent"] is False
    with pytest.raises(ValueError):
        report.build(objective="x", outcome="verified", channel="independent", episode=None, steps=1, levels=[],
                     unchecked=True)
    assert set(words.EVIDENCE_WORDS) == set(vocab.EVIDENCE)
    assert set(words.CHECK_WORDS) == set(__import__("neuroscifi.nervous.predicates", fromlist=["x"]).PREDICATES)


def test_r12_the_status_mapping_is_partial_for_an_unchecked_goal(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name")
    plan = {"intentions": [{"verb": "edit", "object": "your name", "expect": [], "parameters": {}}],
            "goal": [{"p": "value_equals", "target": {"role": "textbox"}, "value": "Bob"}]}
    run(db, path, task_id, Scripted(plan, [fill({"text": "Bob"}), [call("finish", summary="ok")]]),
        factories=fake_web(w))
    task = state.task(db, task_id)
    assert task["status"] == "partial" and task["error"] is None
    assert [k for k, _ in events(db, task_id)][-1] == "partial"
