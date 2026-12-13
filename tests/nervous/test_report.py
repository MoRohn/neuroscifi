"""nervous/report.py: the act report in the research report's shape (NERVOUS SPEC 10.2, AMENDMENTS G2), read by the
voice bridge and by the console's `orchestrator.get` with no change to either."""
import re

import pytest

from nervous_loopkit import Scripted, act, act_task, grant, handle, individual, run
from neuroscifi import agent_words
from neuroscifi.nervous import report, vocab
from neuroscifi.voice import bridge
from neuroscifi.webcortex import orchestrator, state

OBJECTIVE = "Rename a.txt to b.txt"


@pytest.fixture
def finished(tmp_path):
    db, path = individual(tmp_path)
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "a.txt").write_text("a")
    grant(db, environment="files", scope_value=str(ws), risk_max="persistent")
    task_id = act_task(db, OBJECTIVE)
    plan = {"intentions": [{"verb": "organize", "object": "a.txt", "expect": [],
                            "parameters": {"path": "a.txt", "to": "b.txt"}}],
            "goal": [{"p": "file_exists", "path": "b.txt"}]}
    run(db, path, task_id, Scripted(plan, [lambda m: [act(0, "move", handle(m, "a.txt"))], "All done."]))
    try:
        yield db, task_id
    finally:
        db.close()


def test_report_shape_is_read_by_voice(finished):
    db, task_id = finished
    task = state.task(db, task_id)
    assert set(task["result"]) == {"answer", "sources", "limitations", "live", "action"}
    reply = bridge.compose_answer(task)
    assert reply.text.startswith("Your Neuro agent did what was asked and checked the result another way")
    assert OBJECTIVE in reply.text and reply.task_id == task_id


def test_console_get_renders_act_task(finished):
    db, task_id = finished
    out = orchestrator.get(db, task_id)
    assert out["status"] == "completed" and out["mode"] == "act"
    assert out["result"]["action"]["outcome"] == "verified"
    assert [p["kind"] for p in out["progress"]][0] == "started" and out["progress"][-1]["kind"] == "completed"


@pytest.mark.parametrize("outcome,channel,reason,performed", [
    ("verified", "independent", None, 1), ("verified", "same_channel", None, 1), ("unverified", "none", None, 1),
    ("exhausted", "same_channel", "budget_steps", 2), ("failed", "none", "same_failure_twice", 1),
    ("refused", "none", "no_grant", 0), ("refused", "none", "refused_repeatedly", 2), ("cancelled", "none", None, 0)])
def test_each_sentence_is_honest_and_plain(outcome, channel, reason, performed):
    text = report.sentence(outcome, channel, OBJECTIVE, reason, performed=performed)
    assert "{" not in text and "OBJECT" not in text and "REASON" not in text and "COUNT" not in text
    assert not re.search(r"\b(improv|better|faster|learn)", text, re.I)           # no claim beyond what happened
    if outcome == "verified":
        assert ("another way" in text) == (channel == "independent")
    if outcome == "refused":
        assert text.endswith("Nothing was changed.") == (not performed)
    if reason is not None:
        assert report.REASON_WORDS[reason] in text


def test_named_agent_and_objective_words_are_kept():
    text = report.sentence("verified", "same_channel", "Fill REASON and OBJECT in the form", name="Juno")
    assert text == "Juno did what was asked; the check read the same place Juno acted on: Fill REASON and OBJECT in " \
                   "the form."


def test_every_reason_word_has_a_phrase_and_templates_are_plain_literals():
    assert set(vocab.GIVE_UP_REASONS) | set(vocab.REFUSALS) <= set(report.REASON_WORDS)
    for template in report.TEMPLATES.values():
        agent_words.words(template)                         # renders; the tokens are plain literals (G1, G2)
        assert not re.search(r"\b(it|its|itself)\b", template)


def test_limitations_and_action_block():
    rep = report.build(objective=OBJECTIVE, outcome="verified", channel="same_channel", episode="ne_x", steps=2,
                       levels=["input", "structure"], undo=[{"step": 1}])
    # v1 N2: the undo is said in plain words; a note that names no undo says the change cannot be undone from here
    assert rep["limitations"] == [report.LIMITATIONS["same_channel"],
                                  report.LIMITATIONS["cannot_undo"].replace("PATHS", "a change")]
    assert rep["action"]["levels"] == ["structure", "input"] and rep["live"] is False and rep["sources"] == []
    unchecked = report.build(objective=OBJECTIVE, outcome="unverified", channel="none", episode=None, steps=1,
                             levels=[])
    assert unchecked["limitations"] == [report.LIMITATIONS["none"]]
    with pytest.raises(ValueError):
        report.build(objective=OBJECTIVE, outcome="done", channel="none", episode=None, steps=0, levels=[])
