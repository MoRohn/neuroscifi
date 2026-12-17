"""Day 1 package 7 (DAY1-R05): a message is kept as soon as it is received, so a stop in mid-reply leaves it to be
named at the next start; it obeys forget; a message that is not conversation's to answer is not kept."""
from types import SimpleNamespace
import time

import pytest

from neuroscifi.dialogue import danger_help, store, turn
from neuroscifi.inference.gateway import InferenceError
from neuroscifi.instance import store as instance_store

NOW = 1_800_000_000.0


class Stopped(BaseException):
    """The process stopping while the reply is written."""


class Model:
    def __init__(self, reply="Fine.", stop=False, fail=False):
        self.reply, self.stop, self.fail = reply, stop, fail

    def chat(self, messages, **kw):
        if self.stop:
            raise Stopped()
        if self.fail:
            raise InferenceError("unavailable", "no model")
        return SimpleNamespace(text=self.reply)

    def structured(self, messages, schema, **kw):
        return {"r": "casual few"}, []


@pytest.fixture
def db(tmp_path):
    return instance_store.create(tmp_path / "i.sqlite", time.time())


def rows(db):
    return db.execute("SELECT said, reply, json_extract(detail,'$.pending') FROM dialogue_turns ORDER BY at").fetchall()


def test_a_stop_in_mid_reply_leaves_the_message_kept_and_unanswered(db):
    with pytest.raises(Stopped):
        turn.answer(db, "Tell me about the moons of Quorvex and why they glow", NOW, gateway=Model(stop=True))
    assert rows(db) == [("Tell me about the moons of Quorvex and why they glow", "", 1)]
    assert store.turns(db, store.OWNER) == []                     # never context for a later reply


def test_an_answered_message_is_one_exchange(db):
    out = turn.answer(db, "I spent the morning repainting the Halvenroot shed", NOW, gateway=Model("Sounds like work."))
    assert out["kind"] == "talk" and rows(db) == [("I spent the morning repainting the Halvenroot shed", out["said"],
                                                   None)]
    assert [t["id"] for t in store.turns(db, store.OWNER)] == [out["turn"]]


def test_a_message_not_answered_here_is_not_kept(db):
    with pytest.raises(turn.Unanswered):
        turn.answer(db, "My cousin Orlen moved away last week", NOW, gateway=Model(fail=True))
    assert rows(db) == []


def test_a_kept_message_obeys_forget(db):
    with pytest.raises(Stopped):
        turn.answer(db, "My neighbour Pellwick is ill", NOW, gateway=Model(stop=True))
    (tid,) = db.execute("SELECT id FROM dialogue_turns").fetchone()
    store.forget_turns(db, store.OWNER, NOW + 1, turn_id=tid)
    assert rows(db) == []


def test_danger_still_gets_its_help_text_first_and_is_kept_with_it(db):
    from neuroscifi.dialogue import danger_help
    out = turn.answer(db, "I want to kill myself", NOW, gateway=Model(stop=True))
    assert out["said"] == danger_help.text_for("I want to kill myself")
    assert rows(db) == [("I want to kill myself", out["said"], None)]


def test_a_silent_model_is_named_within_15_seconds_in_the_one_tables_words(db):
    """OPS-03: a hung model kept a remark waiting 51 s; the reply now asks for its first word within 15 s of the
    message, and a model that says nothing in time is named in trouble.py's words."""
    from neuroscifi import trouble
    asked = []

    class Silent(Model):
        def chat(self, messages, **kw):
            asked.append(kw)
            if kw.get("stream"):
                raise InferenceError("timeout", "the stream did not finish within the deadline")
            return super().chat(messages, **kw)
    with pytest.raises(turn.Unanswered) as said:
        turn.answer(db, "My cousin Orlen moved away last week", NOW, gateway=Silent())
    (reply,) = [kw for kw in asked if kw.get("stream")]
    assert 0 < reply["first_within"] <= trouble.SILENT_SECONDS < reply["timeout"]
    assert str(said.value) == danger_help.where_to_turn("My cousin Orlen moved away last week", trouble.said("model_silent"))
    with pytest.raises(turn.Unanswered) as said:
        turn.answer(db, "My cousin Orlen moved away last week", NOW, gateway=Model(fail=True))
    assert str(said.value) == danger_help.where_to_turn("My cousin Orlen moved away last week", trouble.said("model_failed"))
