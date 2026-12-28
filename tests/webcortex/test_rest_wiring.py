"""Rest's tick on the two timers that exist: the research worker's loop with its heartbeat thread, and `nsf start`'s
passes (`nsf sleep tick`, and the watch kept between two of them where there is no worker)."""
import json
from pathlib import Path
import sys
import threading

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rest"))

import restkit  # noqa: E402
from neuroscifi import cli, start_cli  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.nervous import grants  # noqa: E402
from neuroscifi.resources import policy  # noqa: E402
from neuroscifi.rest import observe, run  # noqa: E402
from neuroscifi.webcortex import orchestrator, scheduler, state  # noqa: E402

MINUTE = 60.0


@pytest.fixture
def rest(tmp_path, monkeypatch):
    machine = restkit.Machine()
    monkeypatch.setattr(run, "moment", machine)
    monkeypatch.setattr(run, "_WALL", {})
    monkeypatch.setattr(policy, "background_gate", lambda *a, **k: {"allowed": True, "reason": None, "why": None})
    rest = restkit.Rest(tmp_path / "i.sqlite", machine)
    yield rest
    rest.db.close()


def loop(rest, seconds, step=5.0, **kw):
    """The real worker, whose every wait moves the clocks by one poll."""
    stop, end = threading.Event(), rest.machine.mono + seconds

    def sleep(_):
        rest.machine.awake(step)
        if rest.machine.mono >= end:
            stop.set()
    return scheduler.work(rest.path, stop=stop, sleep=sleep, clock=lambda: rest.machine.now, **kw)


def failures(rest):
    return rest.db.execute("SELECT count(*) FROM web_events WHERE json_extract(detail,'$.worker') LIKE "
                           "'the rest pass failed%'").fetchone()[0]


# ---- the worker ------------------------------------------------------------------------------------------------------

def test_the_worker_opens_a_period_after_31_minutes_with_web_access_off(rest):
    rest.on()
    assert not state.get_config(rest.db).enabled
    loop(rest, 29 * MINUTE)
    assert rest.closed == []
    loop(rest, 2 * MINUTE)
    assert rest.closed == ["no_work"]


def test_rest_ticks_with_web_access_off_and_a_live_grant(rest, tmp_path, monkeypatch):
    """G17: neither idle pass of the worker runs in this state."""
    (tmp_path / "ws").mkdir()
    grants.grant(rest.db, {"environment": "files", "scope_value": str(tmp_path / "ws"), "risk_max": "persistent"},
                 rest.machine.now, by="owner_cli")
    assert orchestrator.actions_open(rest.db, rest.machine.now)
    monkeypatch.setattr(scheduler, "claim_next", lambda db, holder, now, **kw: None)
    rest.on()
    loop(rest, 31 * MINUTE, 30.0)
    assert rest.closed == ["no_work"]


def test_a_write_pause_ends_a_period(rest, monkeypatch):
    rest.on()
    monkeypatch.setattr(store, "write_allowed", lambda db, path=None: (False, "the disk is full"))
    state.set_config(rest.db, {"enabled": True}, rest.machine.now)
    asked = []
    real = run.tick
    monkeypatch.setattr(run, "tick", lambda *a, **k: asked.append(real(*a, **k)) or asked[-1])
    loop(rest, 31 * MINUTE, 30.0)
    assert asked[-1]["reason"] == "writes_paused" or {"action": "refused", "reason": "writes_paused"} in asked


def test_a_worker_told_not_to_idle_does_not_rest(rest):
    rest.on()
    loop(rest, 60, idle=False)
    assert rest.watch is None


def test_the_heartbeat_thread_keeps_the_watch_only_while_rest_is_on(rest, monkeypatch):
    beaten, beats = threading.Event(), []
    monkeypatch.setattr(scheduler, "HEARTBEAT_EVERY", 0.01)

    def beat_file(db_path, holder, clock):
        beats.append((str(db_path), holder))
        beaten.set()
    monkeypatch.setattr(run, "beat_file", beat_file)
    held = []
    real = run.tick
    monkeypatch.setattr(run, "tick", lambda *a, holder, **k: held.append(holder) or real(*a, holder=holder, **k))

    def once(wait):
        stop = threading.Event()

        def sleep(_):                                       # the loop is held here, as a long task holds it
            beaten.wait(wait)
            stop.set()
        scheduler.work(rest.path, stop=stop, sleep=sleep, clock=lambda: rest.machine.now)
    once(0.2)
    assert beats == []
    rest.on()
    once(30)
    assert beaten.is_set() and set(beats) == {(rest.path, held[-1])}


def test_a_failing_tick_is_one_event_and_the_worker_goes_on(rest, monkeypatch):
    calls = []

    def broken(*args, **kwargs):
        calls.append(1)
        raise RuntimeError("a message that is never recorded")
    monkeypatch.setattr(run, "tick", broken)
    loop(rest, 60)
    assert len(calls) == failures(rest) == 1
    (detail,) = rest.db.execute("SELECT detail FROM web_events").fetchone()
    assert json.loads(detail) == {"worker": "the rest pass failed; research goes on", "reason": "failed: RuntimeError"}


def test_with_rest_off_the_worker_writes_no_rest_row_and_beats_nothing(rest, monkeypatch):
    monkeypatch.setattr(run, "beat_file", lambda *a: pytest.fail("a beat with Rest off"))
    monkeypatch.setattr(scheduler, "HEARTBEAT_EVERY", 0.01)
    before = rest.db.execute("PRAGMA data_version").fetchone()
    loop(rest, 40 * MINUTE, 30.0)
    assert set(rest.rows().values()) == {0} and rest.db.execute("PRAGMA data_version").fetchone() == before


# ---- nsf start ------------------------------------------------------------------------------------------------------

def sleep_tick(rest, capsys):
    assert cli.main(["sleep", "tick", "--json", "--db", rest.path]) == 0
    return json.loads(capsys.readouterr().out)


def test_the_sleep_pass_ends_with_rests_and_says_nothing_of_it_while_it_is_off(rest, capsys, monkeypatch):
    assert "rest" not in json.dumps(sleep_tick(rest, capsys))
    rest.on()
    assert sleep_tick(rest, capsys)["rest"]["action"] in ("refused", "waiting")
    monkeypatch.setattr(run, "tick", lambda *a, **k: 1 / 0)
    assert sleep_tick(rest, capsys)["rest"] == {"action": "failed", "reason": "ZeroDivisionError"}


def test_without_a_worker_nsf_start_keeps_the_watch_and_its_sleep_pass_opens_the_period(rest):
    """The pass comes every 15 minutes, which alone would read as silence each time."""
    rest.on()
    said = []

    def spawn(argv):
        if argv[:2] == ["sleep", "tick"]:
            said.append(rest.tick(holder=f"h:{len(said)}:1:pass", once=True))
        return type("Done", (), {"poll": lambda self: 0, "returncode": 0})()
    ticks = start_cli._Ticks({"db": rest.path, "services": [{"name": "console"}]}, print,
                             clock=lambda: rest.machine.mono, spawn=spawn, idle_on=lambda db: False)
    for _ in range(50 * 12):
        rest.machine.awake(5)
        ticks.poll()
    assert [o["reason"] for o in said] == ["gap_short", "gap_short", "no_work", "no_work"]
    assert rest.closed == ["no_work", "no_work"] and rest.watch["uncertain"] == ""


def test_with_a_worker_the_supervisor_does_not_beat_and_a_missing_file_is_nothing(rest, monkeypatch, tmp_path):
    clock = [0.0]
    beats = []
    monkeypatch.setattr(run, "beat_file", lambda db: beats.append(db))
    for names in ([{"name": "research"}], []):
        ticks = start_cli._Ticks({"db": rest.path, "services": names}, print, clock=lambda: clock[0],
                                 spawn=lambda argv: type("Done", (), {"poll": lambda self: 0, "returncode": 0})(),
                                 idle_on=lambda db: False)
        clock[0] += start_cli.FIRST_TICK
        ticks.poll()
        ticks.poll()
    assert beats == [rest.path]
    monkeypatch.undo()
    run.beat_file(tmp_path / "none.sqlite")
    assert not (tmp_path / "none.sqlite").exists()


def test_a_beat_of_its_own_connection_keeps_the_watch(rest):
    run.beat_file(rest.path, "h:1:1:worker", lambda: rest.machine.now)
    assert rest.watch is None                               # off: nothing
    rest.on()
    rest.tick()
    rest.machine.awake(60)
    run.beat_file(rest.path, "h:1:1:worker", lambda: rest.machine.now)
    assert observe.watch(rest.db)["mono"] == rest.machine.mono
