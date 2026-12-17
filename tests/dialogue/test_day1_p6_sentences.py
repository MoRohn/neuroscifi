"""Day 1 package 6 (item 5): the reply is shown sentence by sentence, and no sentence before it has passed every check.

turn.answer(on_said=...) is given the reply so far each time one more whole sentence has passed grace.review and
grace.vet (facts, promises, feelings, medicine), and only once the model's danger reading has answered no danger or
its limit has passed. Words of risk are never shown early."""
import threading
import time
from types import SimpleNamespace

import pytest

from neuroscifi.dialogue import grace, route, store, turn
from neuroscifi.instance import store as instance_store
from test_core import NOW, TALK

REMARK = "I had a lovely walk along the canal this morning."


class Streaming:
    """Writes its reply a few characters at a time to on_delta; the danger reading answers `danger` after `slow` s."""

    def __init__(self, reply, danger="", slow=0.0):
        self.reply, self.danger, self.slow, self.seen = reply, danger, slow, []
        self.written = threading.Event()

    def chat(self, messages, **kw):
        self.seen.append(kw.get("purpose"))
        for i in range(0, len(self.reply), 4):
            if kw.get("on_delta"):
                kw["on_delta"](self.reply[i:i + 4])
        self.written.set()
        return SimpleNamespace(text=self.reply)

    def structured(self, messages, schema, **kw):
        if kw.get("name") == "nsf_dialogue_danger":
            if self.slow:
                self.written.wait(5)
                time.sleep(self.slow)
            return {"d": self.danger}, []
        return TALK, []


def _detail(db):
    return store.turns(db, store.OWNER, limit=1)[-1]["detail"]


@pytest.fixture
def db(tmp_path):
    return instance_store.create(tmp_path / "i.sqlite", NOW)


def test_each_whole_sentence_is_shown_once_it_has_passed_the_checks(db):
    reply = "A canal walk in the morning sounds calm. Did you see any herons along the water? The light is lovely early."
    shown = []
    out = turn.answer(db, REMARK, NOW, gateway=Streaming(reply), on_said=shown.append)
    assert shown and shown[0] == "A canal walk in the morning sounds calm."
    assert all(b.startswith(a) for a, b in zip(shown, shown[1:])) and len(shown) == len(set(shown))
    assert out["said"].startswith(shown[-1]) and _detail(db)["shown_early"] is True


def test_a_sentence_that_fails_a_check_is_never_shown_and_the_reply_ends_before_it(db):
    reply = "That sounds like a calm start to the day. I'll remind you tomorrow to go again. Herons like canals."
    shown = []
    out = turn.answer(db, REMARK, NOW, gateway=Streaming(reply), on_said=shown.append)
    assert shown == ["That sounds like a calm start to the day."]
    assert out["said"] == "That sounds like a calm start to the day." and "remind" not in out["said"]


def test_nothing_is_shown_before_the_danger_reading_and_its_help_replaces_the_reply(db, monkeypatch):
    monkeypatch.setattr(route, "DANGER_TIMEOUT", 2.5)
    shown = []
    out = turn.answer(db, REMARK, NOW, gateway=Streaming("Sounds calm. Herons like canals.", danger="self", slow=0.3),
                      on_said=shown.append)
    assert shown == [] and out["situation"] == "heavy"


def test_nothing_is_shown_early_while_the_danger_reading_has_not_answered(db, monkeypatch):
    """However long it takes: a late reading that says danger still replaces the reply, so no sentence of the reply may
    have been shown before it (package 3's review, N3). The whole reply then comes as it always did."""
    monkeypatch.setattr(route, "DANGER_TIMEOUT", 0.2)
    model = Streaming("Sounds calm. Herons like canals.", slow=3.0)
    real = model.chat

    def slow_chat(messages, **kw):          # the reply is still being written when the limit passes
        if kw.get("on_delta"):
            kw["on_delta"]("Sounds calm. ")
            time.sleep(0.4)
            kw["on_delta"]("Herons like canals. ")
        return real(messages, **{k: v for k, v in kw.items() if k != "on_delta"})
    model.chat = slow_chat
    shown = []
    out = turn.answer(db, REMARK, NOW, gateway=model, on_said=shown.append)
    assert shown == [] and out["said"] == "Sounds calm. Herons like canals."


def test_words_of_risk_are_never_shown_early(db):
    shown = []
    turn.answer(db, "I don't want to be here anymore", NOW, gateway=Streaming("I'm here with you. You matter."),
                on_said=shown.append)
    assert shown == []


def test_without_a_listener_the_reply_is_as_before(db):
    reply = "That sounds like a calm start to the day. I'll remind you tomorrow to go again."
    out = turn.answer(db, REMARK, NOW, gateway=Streaming(reply))
    assert grace.CANNOT_REMIND in out["said"] and _detail(db)["shown_early"] is False


# ---- the console: the reply so far, read while the message is still being answered --------------------------------

def test_the_console_gives_the_checked_reply_so_far_while_it_is_written(tmp_path, monkeypatch):
    import sys
    from contextlib import closing
    from pathlib import Path
    from neuroscifi.instance import store as istore
    from neuroscifi.webcortex import state
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "console"))
    from test_console_web import T0, start_console, stop_console

    seen, go_on = [], threading.Event()
    model = Streaming("A canal walk sounds calm. I'll remind you tomorrow. Herons like canals.")
    real = model.chat

    def chat(messages, **kw):        # the first sentence written, then held until the page has read it
        if kw.get("on_delta"):
            kw["on_delta"]("A canal walk sounds calm. I'll ")
            go_on.wait(5)
        return real(messages, **{k: v for k, v in kw.items() if k != "on_delta"})
    model.chat = chat
    monkeypatch.setattr(turn, "_gateway", lambda db: model)
    path = tmp_path / "individual.sqlite"
    with closing(istore.create(path, T0)) as db:
        state.set_config(db, {"enabled": True, "min_domain_interval": 0.0}, T0)
    c = start_console(path, None, worker=False)
    try:
        out = []
        sending = threading.Thread(target=lambda: out.append(c.ok("POST", "/api/web/tasks",
                                                                  {"objective": REMARK, "saying": "turn-0001"})))
        sending.start()
        for _ in range(100):
            seen.append(c.ok("GET", "/api/talk/saying?id=turn-0001")["said"])
            if seen[-1]:
                break
            time.sleep(0.05)
        go_on.set()
        sending.join(10)
        assert seen[-1] == "A canal walk sounds calm."            # never the promise
        assert out and out[0]["kind"] == "talk" and out[0]["said"] == "A canal walk sounds calm."
        assert c.ok("GET", "/api/talk/saying?id=turn-0001") == {"said": ""}       # gone once it is returned
        assert c.post("/api/web/tasks", {"objective": REMARK, "saying": "no spaces here"})[0] == 400
    finally:
        go_on.set()
        stop_console(c)
