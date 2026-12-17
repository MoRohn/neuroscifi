"""Conversation's slow learning (dialogue/learn.py) and what triggers it: one isolated reaction makes no habit, three
agreeing conversations do, a held-out third that disagrees refuses, later contrary reactions and a forget of the
support retire a habit, a replay that moves nothing refuses it, learning off learns nothing while old text still
expires, and the worker's idle pass and Sleep's step run it, yield to the owner and never stop the worker. The model
is a stub: nothing here calls a live one."""
import json
from pathlib import Path
import sys
import threading
from types import SimpleNamespace

import pytest

from neuroscifi.dialogue import config, learn, store, style
from neuroscifi.inference.gateway import InferenceError
from neuroscifi.instance import store as instance_store
from neuroscifi.sleep import cycle, foreground, refs
from neuroscifi.voice import transcripts
from neuroscifi.webcortex import scheduler, state

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sleep"))
from test_storage import DAY, FAMILY, T0, seen, three_conversations, turn  # noqa: E402
import sleep_testkit as sk  # noqa: E402

FULLER = style.DIMENSIONS["length"][2]          # the words a +1 length habit puts in the system prompt


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "i.sqlite"
    db = instance_store.create(path, T0)
    try:
        yield db, path
    finally:
        db.close()


class Stub:
    """An answer model that replies `short` words, or `long` words when the system prompt carries the length habit."""

    def __init__(self, short=12, long=12):
        self.short, self.long, self.calls = short, long, []

    def chat(self, messages, **kwargs):
        self.calls.append(kwargs.get("purpose"))
        system = " ".join(m["content"] for m in messages if m["role"] == "system")
        return SimpleNamespace(text=" ".join(["word"] * (self.long if FULLER in system else self.short)) + ".")


def states(db, person=store.OWNER):
    return [(h["dimension"], h["direction"], h["state"], h["reason"])
            for h in store.habits(db, person, states=("trial", "adopted", "retired"))]


LEARNED = ("trial", "adopted")      # Day 1 package 8: a new habit is tried first (instance/learning_gate.py)


def in_arm(habit_id):
    """A new conversation in the trial arm of the habit (learning_gate.trial_arm)."""
    from neuroscifi.instance import learning_gate
    while not learning_gate.trial_arm(habit_id, thread := store.new_id("dh_")):
        pass
    return thread


# ---- what makes a habit, and what does not -------------------------------------------------------------------------

def test_one_isolated_reaction_makes_no_habit(individual):
    db, _ = individual
    tid, thread = turn(db)
    seen(db, tid, thread, source="feedback")                       # "shorter, please", once
    seen(db, tid, thread, dimension="warmth", source="said", at=T0 + 2)
    for i in range(1, 4):                                          # later conversations say nothing about it
        turn(db, at=T0 + i * DAY)
    assert learn.candidates(store.evidence(db, store.OWNER), T0 + 5 * DAY) == []
    assert learn.consolidate(db, T0 + 5 * DAY)["adopted"] == 0 and states(db) == []
    rows = store.evidence(db, store.OWNER)
    # it holds in its own conversation, and nowhere else
    assert style.resolve(rows, [], thread=thread, situation="casual")["length"].source == "thread"
    assert "length" not in style.resolve(rows, [], thread=store.new_id("dh_"), situation="casual")


def test_three_agreeing_conversations_make_a_habit(individual):
    db, _ = individual
    three_conversations(db)
    out = learn.consolidate(db, T0 + 4 * DAY)
    assert out["adopted"] == 1 and states(db) == [("length", 1, "trial", "")]
    (habit,) = store.habits(db, store.OWNER, states=LEARNED)
    assert habit["basis"]["conversations"] == 3 and habit["situation"] == "any"
    level = style.resolve(store.evidence(db, store.OWNER), store.habits(db, store.OWNER, states=LEARNED),
                          thread=in_arm(habit["id"]), situation="casual")["length"]
    assert (level.level, level.source) == (1, "habit")                  # one step, never more
    assert learn.consolidate(db, T0 + 5 * DAY)["adopted"] == 0             # nothing new: nothing again


def test_a_held_out_third_that_disagrees_refuses(individual):
    db, _ = individual
    three_conversations(db, n=4)                                           # the earlier conversations propose it
    for i in range(4, 6):                                                  # the latest third, unseen, says otherwise
        tid, thread = turn(db, at=T0 + i * DAY)
        seen(db, tid, thread, direction=-1, at=T0 + i * DAY + 1)
    assert learn.candidates(store.evidence(db, store.OWNER), T0 + 7 * DAY) == []
    assert learn.consolidate(db, T0 + 7 * DAY)["adopted"] == 0 and states(db) == []


def test_later_contrary_reactions_retire_the_habit(individual):
    db, _ = individual
    three_conversations(db)
    learn.consolidate(db, T0 + 4 * DAY)
    tid, thread = turn(db, at=T0 + 5 * DAY)
    with instance_store.write(db):
        store.add_evidence(db, person=store.OWNER, dimension="length", direction=-1, scope="thread", situation="casual",
                           source="feedback", weight=1.0, turn_id=tid, thread=thread, now=T0 + 5 * DAY + 1)
        assert learn.recheck(db, T0 + 5 * DAY + 2) == 0                    # one reaction is not enough
    tid, thread = turn(db, at=T0 + 6 * DAY)
    with instance_store.write(db):
        store.add_evidence(db, person=store.OWNER, dimension="length", direction=-1, scope="thread", situation="casual",
                           source="feedback", weight=1.0, turn_id=tid, thread=thread, now=T0 + 6 * DAY + 1)
        assert learn.recheck(db, T0 + 6 * DAY + 2) == 1
    assert states(db) == [("length", 1, "retired", "contradicted")]


def test_forgetting_the_support_retires_the_habit(individual):
    db, _ = individual
    a = three_conversations(db)
    learn.consolidate(db, T0 + 4 * DAY)
    assert store.forget_turns(db, store.OWNER, T0 + 5 * DAY, thread=a[0][1])["habits"] == 0     # two still carry it
    assert states(db) == [("length", 1, "trial", "")]
    assert store.forget_turns(db, store.OWNER, T0 + 5 * DAY, thread=a[1][1])["habits"] == 1
    assert states(db) == [("length", 1, "retired", "support_forgotten")]


def test_withdrawing_the_support_retires_the_habit(individual):
    db, _ = individual
    a = three_conversations(db)
    learn.consolidate(db, T0 + 4 * DAY)
    store.withdraw(db, store.OWNER, a[0][2], T0 + 5 * DAY)
    assert states(db) == [("length", 1, "trial", "")]
    store.withdraw(db, store.OWNER, a[1][2], T0 + 5 * DAY)
    assert states(db) == [("length", 1, "retired", "support_forgotten")]


def test_deleting_the_voice_sessions_that_carried_it_retires_the_habit(individual):
    db, _ = individual
    spoken = []
    for i in range(3):
        sid = transcripts.start_session(db, "owner", "console:x1", "voice_text", T0 + i * DAY)
        tid, thread = turn(db, at=T0 + i * DAY, voice=sid)
        seen(db, tid, thread, at=T0 + i * DAY + 1)
        spoken.append(sid)
    learn.consolidate(db, T0 + 4 * DAY)
    assert states(db) == [("length", 1, "trial", "")]
    for sid in spoken[:2]:
        transcripts.forget_session(db, sid, now=T0 + 5 * DAY)
    assert [s[2] for s in states(db)] == ["retired"]


# ---- the replay ----------------------------------------------------------------------------------------------------

def test_a_replay_that_moves_the_replies_adopts_and_one_that_does_not_refuses(individual):
    db, _ = individual
    three_conversations(db)
    moving = Stub(short=12, long=40)
    assert learn.consolidate(db, T0 + 4 * DAY, gateway=moving)["adopted"] == 1
    (habit,) = store.habits(db, store.OWNER, states=LEARNED)
    assert habit["basis"]["replay"]["measured"] and habit["basis"]["replay"]["moved"] == 28.0
    assert set(moving.calls) == {"conversation_replay"}

    three_conversations(db, person=FAMILY)
    still = Stub(short=12, long=12)
    out = learn.consolidate(db, T0 + 4 * DAY + 7 * learn.EVERY, gateway=still)
    assert out["refused"] == 1 and out["adopted"] == 0
    assert states(db, FAMILY) == [("length", 1, "retired", "replay_refused")]
    asked = len(still.calls)
    learn.consolidate(db, T0 + 4 * DAY + 9 * learn.EVERY, gateway=still)       # refused once: not tried again
    assert len(still.calls) == asked and states(db, FAMILY) == [("length", 1, "retired", "replay_refused")]


# ---- learning off --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("how", ["fails", "stopped"])
def test_a_replay_cut_short_adopts_nothing_and_comes_back_sooner(individual, how):
    db, _ = individual
    three_conversations(db)
    now, calls = T0 + 4 * DAY, []

    class Cut:
        def chat(self, messages, **kw):
            calls.append(1)
            if how == "fails":
                raise InferenceError("unavailable", "no model")
            return SimpleNamespace(text="Fine.")
    done = learn.consolidate(db, now, gateway=Cut(), stop=(lambda: bool(calls)) if how == "stopped" else None)
    assert calls and done["adopted"] == 0 and store.habits(db, store.OWNER, states=("adopted", "retired", "trial")) == []
    assert not learn.due(db, now + learn.EVERY / 5) and learn.due(db, now + learn.EVERY / 3)


def test_with_learning_off_nothing_is_learned_and_old_text_still_expires(individual):
    db, _ = individual
    three_conversations(db)
    old, _ = turn(db, at=T0 - 200 * DAY)
    config.set_(db, {"learn": False})
    out = learn.consolidate(db, T0 + 4 * DAY, gateway=Stub(long=40))
    assert out == {"expired": 1, "adopted": 0, "retired": 0, "refused": 0}
    assert states(db) == [] and old not in {t["id"] for t in store.turns(db, store.OWNER, limit=50)}


# ---- the worker's idle pass ----------------------------------------------------------------------------------------

def _old_and_learnable(db):
    three_conversations(db)
    three_conversations(db, person=FAMILY)
    return turn(db, at=T0 - 200 * DAY)[0]


def test_the_worker_runs_the_pass_with_web_access_off_and_no_model(individual, monkeypatch):
    db, path = individual
    old = _old_and_learnable(db)
    monkeypatch.setattr(foreground, "active", lambda db, now, **kw: None)
    assert state.get_config(db).enabled is False
    scheduler.work(path, once=True, clock=lambda: T0 + 4 * DAY)
    assert old not in {t["id"] for t in store.turns(db, store.OWNER, limit=50)}
    assert states(db) == [("length", 1, "trial", "")] and states(db, FAMILY) == [("length", 1, "trial", "")]
    assert instance_store.counter(db, learn.COUNTER) == int(T0 + 4 * DAY)


def test_owner_activity_stops_the_pass(individual, monkeypatch):
    db, path = individual
    old = _old_and_learnable(db)
    monkeypatch.setattr(foreground, "active", lambda db, now, **kw: "owner_task")
    scheduler._dialogue_pass(db, path, lambda: T0 + 4 * DAY)            # the owner is busy: nothing at all
    assert old in {t["id"] for t in store.turns(db, store.OWNER, limit=50)} and states(db) == []
    asked = iter([None])                     # free when the pass starts, busy from its first look between people
    monkeypatch.setattr(foreground, "active", lambda db, now, **kw: next(asked, "owner_task"))
    scheduler._dialogue_pass(db, path, lambda: T0 + 4 * DAY)
    assert old not in {t["id"] for t in store.turns(db, store.OWNER, limit=50)}       # expiry ran first
    assert states(db) == [] and states(db, FAMILY) == []


def test_a_worker_told_to_stop_leaves_the_pass(individual, monkeypatch):
    db, path = individual
    _old_and_learnable(db)
    monkeypatch.setattr(foreground, "active", lambda db, now, **kw: None)
    stop = threading.Event()
    stop.set()
    scheduler._dialogue_pass(db, path, lambda: T0 + 4 * DAY, stop)
    assert states(db) == [] and states(db, FAMILY) == []


def test_a_failing_pass_never_stops_the_worker_and_says_so(individual, monkeypatch):
    db, path = individual
    _old_and_learnable(db)
    monkeypatch.setattr(foreground, "active", lambda db, now, **kw: None)

    def broken(*args, **kwargs):
        raise RuntimeError("/private/path/in/the/message")
    monkeypatch.setattr(learn, "consolidate", broken)
    scheduler.work(path, once=True, clock=lambda: T0 + 4 * DAY)
    (detail,) = [json.loads(d) for (d,) in db.execute("SELECT detail FROM web_events WHERE kind='decision'")]
    assert detail == {"worker": "the conversation pass failed; research goes on", "reason": "failed: RuntimeError"}
    assert instance_store.counter(db, learn.COUNTER) == int(T0 + 4 * DAY)        # not retried before EVERY
    assert learn.due(db, T0 + 4 * DAY + 60) is False


# ---- Sleep's step ----------------------------------------------------------------------------------------------------

def test_sleep_has_the_step_only_with_conversation_and_runs_it_without_a_model(tmp_path, monkeypatch):
    db = sk.create(tmp_path / "i.sqlite")
    assert "dialogue.consolidate" not in [s.step for s in cycle.plan(db)]
    night = sk.T0 + DAY + 60
    three_conversations(db, at=night - 10 * DAY)
    old, _ = turn(db, at=night - 200 * DAY)
    (step,) = [s for s in cycle.plan(db) if s.step == "dialogue.consolidate"]
    assert (step.phase, step.kind, step.local) == ("consolidate", "safe", False)
    sk.sleep_on(db)
    sk.open_gate(monkeypatch)
    out = sk.run_cycle(db, night, passes=20)
    assert out["state"] == "completed"
    state_, result = db.execute("SELECT state, result FROM sleep_steps WHERE cycle_id=? AND step=?",
                                (out["cycle"], "dialogue.consolidate")).fetchone()
    result = json.loads(result)
    assert state_ == "done" and result == {"expired": 1, "adopted": 1, "retired": 0, "refused": 0}
    refs.checked(result, strict=True)
    assert old not in {t["id"] for t in store.turns(db, store.OWNER, limit=50)}
