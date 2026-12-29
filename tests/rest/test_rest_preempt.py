"""How long the person waits for Rest: the one test of this package with a real worker thread on the real clocks.

Not flaky by construction: nothing is timed but the release itself, the request is sent when a sandbox trial has just
begun (an event, no sleep), each trial is made 0.25 s longer than it is, so the request always lands inside one, and
the limit (2.0 s) is about eight times what the release then takes. The waits for events are bounded only so that a
broken worker fails the test instead of hanging it."""
from contextlib import closing
from pathlib import Path
import sys
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "growth"))

import chainkit as ck  # noqa: E402
from nervous_loopkit import Scripted  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.nervous import loop, trials  # noqa: E402
from neuroscifi.rest import period, run  # noqa: E402
from neuroscifi.webcortex import orchestrator, scheduler  # noqa: E402

LIMIT = 2.0
TRIAL = 0.25


def question(world, db, now):
    with store.write(db):
        db.execute("INSERT INTO web_tasks(id, objective, mode, status, origin, created_at, updated_at) "
                   "VALUES('t-1', 'Which plover nests here?', 'quick_lookup', 'queued', 'cli', ?, ?)", (now, now))


def action(world, db, now):
    (world.ws / "plan.txt").write_text("plan\n")
    orchestrator.submit(db, "Rename plan.txt to goal.txt", now, origin="cli")


@pytest.mark.parametrize("request_, begins", [(question, False), (action, True)])
def test_a_request_during_a_trial_has_the_machine_back_within_two_seconds(tmp_path, monkeypatch, record_property,
                                                                          request_, begins):
    """A question and an action stop the trials by different checks; with the web off the worker then begins the action."""
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    world.rested(29)
    world.machine.awake(90)                                 # the gap is long enough; from here the clocks are real
    began, wall, mono, boottime = time.monotonic(), world.clock.t, world.machine.mono, world.machine.boottime

    def real(clock=None):
        passed = time.monotonic() - began
        return run.Moment(wall + passed, mono + passed, boottime + passed, world.machine.boot)
    monkeypatch.setattr(run, "moment", real)
    trying, served, sandbox = threading.Event(), [], trials.sandbox

    def slow(*args, **kwargs):
        trying.set()
        time.sleep(TRIAL)
        return sandbox(*args, **kwargs)
    monkeypatch.setattr(trials, "sandbox", slow)

    def model(db, db_path, task_id):
        served.append(time.monotonic())
        return Scripted({"goal": []})
    monkeypatch.setattr(loop, "gateway_for", model)
    stop = threading.Event()
    worker = threading.Thread(target=scheduler.work, args=(world.path,), daemon=True,
                              kwargs={"stop": stop, "sleep": stop.wait, "clock": lambda: real().now})
    worker.start()
    try:
        assert trying.wait(30), world.failures()
        with closing(store.open_existing(world.path)) as db:
            held = period.current(db)
            asked = time.monotonic()
            request_(world, db, real().now)
            while period.current(db) is not None and time.monotonic() - asked < 30:
                time.sleep(0.002)
            released = time.monotonic() - asked
            while begins and not served and time.monotonic() - asked < 30:
                time.sleep(0.002)
            (ended,) = period.periods(db)
            leased = db.execute("SELECT count(*) FROM growth_steps WHERE state='leased'").fetchone()[0]
            tried = len(world.trials("sandbox"))
    finally:
        stop.set()
        worker.join(30)
    waited = served[0] - asked if begins else 0.0
    record_property("released_s", round(released, 3))
    record_property("begun_s", round(waited, 3))
    print(f"released after {released:.3f} s, the request's own work began after {waited:.3f} s")
    assert held is not None and (ended["id"], ended["close_reason"]) == (held["id"], "user_returned")
    assert leased == 0 and 1 <= tried < 15                  # it stopped at a trial's end, with trials left to do
    assert released <= LIMIT and waited <= LIMIT
