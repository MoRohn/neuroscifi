"""Closing the hub wakes the requests that wait in it: an events long-poll or a wait for a sentence's speech returns
as when its wait runs out, at once, so its server thread ends with the server (it used to wait out its full wait,
up to 20 s, after the console had closed)."""
import threading
import time

import pytest

from neuroscifi.instance.errors import Conflict
from neuroscifi.voice import hub as vhub

from .conftest import OWNER, pocket_principal
from .test_hub_transcripts import start

BOUND = 0.5      # seconds from close() to the waiting call's return; the waits below are 15 s


def _waiting(fn):
    """Run fn in a thread; returns (thread, out) where out gets the result (or the exception) and when it came."""
    out = {}

    def run():
        try:
            out["value"] = fn()
        except Exception as exc:         # noqa: BLE001 - the test looks at it
            out["error"] = exc
        out["at"] = time.monotonic()
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t, out


def _seq(hub, sid, principal=OWNER):
    return hub.events(sid, principal, 0, wait=0)["seq"]


def test_close_wakes_every_waiting_events_request_at_once(hub):
    pocket = pocket_principal()
    a = start(hub, mic=False)
    b = start(hub, pocket, device="dev5678", mic=False)
    waiters = [_waiting(lambda: hub.events(a, OWNER, _seq(hub, a), wait=15)),
               _waiting(lambda: hub.events(a, OWNER, _seq(hub, a), wait=15)),
               _waiting(lambda: hub.events(b, pocket, _seq(hub, b, pocket), wait=15))]
    time.sleep(0.3)
    assert all(t.is_alive() for t, _ in waiters)          # they wait while the hub is open
    closed = time.monotonic()
    hub.close()
    for t, out in waiters:
        t.join(BOUND + 1)
        assert not t.is_alive()
        assert "error" not in out
        assert out["at"] - closed < BOUND
        assert out["value"]["events"] == [] and out["value"]["active"] is True   # as a wait that ran out


def test_close_wakes_a_request_waiting_for_speech(hub):
    sid = start(hub, mode="voice_text", mic=False)
    s = hub.sessions[sid]
    turn = vhub.Turn("r1-abc", "r1-abc", ["One sentence."], "voice", 1.0)    # its audio never comes
    with s.lock:
        s.turns[turn.id] = turn
    t, out = _waiting(lambda: hub.speech(sid, OWNER, turn.id, 0, wait=15))
    time.sleep(0.3)
    assert t.is_alive()
    closed = time.monotonic()
    hub.close()
    t.join(BOUND + 1)
    assert not t.is_alive() and out["at"] - closed < BOUND
    assert isinstance(out["error"], Conflict) and "not ready" in str(out["error"])     # as a wait that ran out


def test_close_is_idempotent_and_safe_with_no_waiters(hub):
    sid = start(hub, mic=False)
    hub.close()
    hub.close()
    began = time.monotonic()
    got = hub.events(sid, OWNER, _seq(hub, sid), wait=15)      # after close nothing waits
    assert time.monotonic() - began < BOUND and got["events"] == []


def test_an_open_hub_still_waits_its_full_wait(hub):
    sid = start(hub, mic=False)
    began = time.monotonic()
    assert hub.events(sid, OWNER, _seq(hub, sid), wait=0.4)["events"] == []
    assert time.monotonic() - began >= 0.4


@pytest.mark.parametrize("sessions", [0, 3])
def test_close_with_no_sessions_or_idle_sessions_returns_at_once(hub, sessions):
    for i in range(sessions):
        start(hub, device=f"dev{i}abc", mic=False)
    began = time.monotonic()
    hub.close()
    hub.close()
    assert time.monotonic() - began < BOUND
