"""Presence of an action task (NERVOUS SPEC 16.1, AMENDMENTS E7; lane N7): the loop's phases map onto the existing
activity words, never `web_research` nor the web cortex; an in-flight nervous phase is never counted as a model call;
an action task's question is not counted as a research question. The rows are inserted as lane N5's loop writes them
(tests/nervous/nervous_rowkit.py documents the shapes)."""
from contextlib import closing
import json
import time

import pytest

from neuroscifi.instance import store
from neuroscifi.presence import activity, aggregator
from neuroscifi.webcortex import state

NOW = time.time()
TASK = "44444444-4444-4444-8444-444444444444"


@pytest.fixture
def inst(tmp_path):
    path = tmp_path / "individual.sqlite"
    with closing(store.create(path, NOW - 7200)) as db:
        state.set_config(db, {"enabled": True}, NOW - 7200)
    db = store.connect(path)
    yield db, path
    db.close()


def acting(db, *, status="acting", origin="cli", events=(), at=NOW):
    with store.write(db):
        db.execute("INSERT INTO web_tasks(id, objective, mode, status, stage, origin, created_at, updated_at, "
                   "started_at, lease_holder, lease_expires_at) VALUES(?, 'tidy the Notes folder', 'act', ?, ?, ?, "
                   "?, ?, ?, 'w:1', ?)", (TASK, status, status, origin, at - 10, at, at - 5, at + 600))
        for i, (kind, detail) in enumerate(events):
            db.execute("INSERT INTO web_events(task_id, kind, detail, created_at) VALUES(?, ?, ?, ?)",
                       (TASK, kind, json.dumps(detail), at - 3 + i * 0.1))


def the_task(s):
    return [a for a in s["activities"] if a.get("task_id") == TASK]


@pytest.mark.parametrize("kind,detail,expected", [
    ("stage", {"phase": "perceive", "digest": "a" * 64, "entities": 3, "ms": 4}, "analyzing"),
    ("stage", {"phase": "observe", "step": 1}, "analyzing"),
    ("decision", {"phase": "understand", "intentions": 2, "goal": 1}, "interpreting"),
    ("stage", {"phase": "predict", "step": 1, "predicates": 2}, "predicting"),
    ("decision", {"phase": "decide", "step": 1, "level": "cli", "device": "home", "theta": 0.8, "explored": False},
     "planning"),
    ("stage", {"phase": "act", "step": 1, "op": "write_file", "risk": "persistent", "ms": 3}, "executing"),
    ("stage", {"phase": "verify", "step": 1, "verdict": "pass", "channel": "independent", "failed": 0,
               "unexpected": 0, "error": 0}, "verifying"),
    ("stage", {"phase": "adapt", "step": 1, "rung": "switch_level"}, "recovering"),
    ("started", {"holder": "w:1"}, "executing"),            # no phase named yet: acting is what it is there for
])
def test_act_task_maps_phases_to_existing_words(inst, kind, detail, expected):
    db, path = inst
    acting(db, events=[(kind, detail)])
    s = aggregator.derive(db, path, NOW)
    (a,) = the_task(s)
    assert a["activity"] == expected and expected in aggregator.ACTIVITIES
    assert a["subsystem"] == "nervous" and "web_research" not in a["secondary"]
    assert a["secondary"] == ["tool_execution"]
    assert a["detail"] == aggregator._NERVOUS_DETAIL[expected]
    assert all(x in aggregator.SECONDARY for x in a["secondary"])
    assert s["primary"]["activity"] == expected


def test_a_step_on_another_device_adds_device_sync(inst):
    db, path = inst
    acting(db, events=[("decision", {"phase": "decide", "step": 1, "level": "input", "device": "d_" + "1" * 32,
                                     "theta": 0.6, "explored": False})])
    (a,) = the_task(aggregator.derive(db, path, NOW))
    assert a["secondary"] == ["tool_execution", "device_sync"]


def test_queued_and_finished_act_tasks_are_not_research(inst):
    db, path = inst
    acting(db, status="queued")
    (a,) = the_task(aggregator.derive(db, path, NOW))
    assert a["activity"] == "waiting" and a["subsystem"] == "nervous" and a["secondary"] == []
    with store.write(db):
        db.execute("UPDATE web_tasks SET status='failed', finished_at=?, error='refused: out_of_scope' WHERE id=?",
                   (NOW - 1, TASK))
    (a,) = the_task(aggregator.derive(db, path, NOW))
    assert a["subsystem"] == "nervous" and a["detail"] == "An action task failed: refused: out_of_scope"
    with store.write(db):
        db.execute("UPDATE web_tasks SET status='partial' WHERE id=?", (TASK,))
    (a,) = the_task(aggregator.derive(db, path, NOW))
    assert a["activity"] == "responding" and a["detail"] == "Action finished with a partial result"


def test_nervous_inflight_not_counted_as_inference(inst):
    db, path = inst
    with activity.track("executing", subsystem="nervous", purpose="act", task_id=TASK):
        s = aggregator.derive(db, path, NOW)
        assert s["signals"]["inflight_inference"] == 0 and s["signals"]["tokens_30s"] == 0
        (a,) = [x for x in s["activities"] if x["subsystem"] == "nervous"]
        assert a["activity"] == "executing" and a["detail"] == "Acting in a place you allowed"
    with activity.track("swimming", subsystem="nervous", purpose="act", task_id=TASK):
        (a,) = [x for x in aggregator.derive(db, path, NOW)["activities"] if x["subsystem"] == "nervous"]
        assert a["activity"] == "executing" and a["activity"] in aggregator.ACTIVITIES


def test_an_action_question_is_not_about_research(inst):
    db, path = inst
    with store.write(db):
        db.execute("INSERT INTO pending(epoch, kind, scope, question, created_at) VALUES(NULL, 'ask', ?, "
                   "'Allow the folder Photos?', ?)", ("web:action:" + TASK, NOW - 5))
    s = aggregator.derive(db, path, NOW)
    (a,) = [x for x in s["activities"] if x.get("concept") == "asking"]
    assert "research" not in a["detail"]


def test_no_act_task_derives_as_before(inst):
    """Without an action task nothing of the above appears."""
    db, path = inst
    s = aggregator.derive(db, path, NOW)
    assert not [a for a in s["activities"] if a["subsystem"] == "nervous"]


def test_a_model_call_with_no_word_for_15_seconds_is_said_plainly(inst):
    """Day 1 package 7 item 3: a silent model is named within 15 s, in the one table's words (trouble.py)."""
    from neuroscifi import trouble
    db, path = inst
    with activity.track("generating", subsystem="reasoning", purpose="talk_reply", clock=lambda: NOW) as streamed:
        (a,) = [x for x in aggregator.derive(db, path, NOW + 14)["activities"] if x["subsystem"] == "reasoning"]
        assert a["detail"].startswith("Model call in progress")
        (a,) = [x for x in aggregator.derive(db, path, NOW + 15)["activities"] if x["subsystem"] == "reasoning"]
        assert a["detail"] == trouble.said("model_silent")
        streamed()
        (a,) = [x for x in aggregator.derive(db, path, NOW + 40)["activities"] if x["subsystem"] == "reasoning"]
        assert a["detail"].startswith("Model call in progress")      # words came: it is answering, slowly
