"""rest/run.py's watch: what breaks it, what that does to the gap, the history and an open period, and what does not."""
from types import SimpleNamespace

import pytest

from neuroscifi import machine as machine_layer
from neuroscifi.growth import queue
from neuroscifi.machine import select
from neuroscifi.rest import observe, run
from restkit import HOLDER, MINUTE, NOON, OTHER, more

import growthkit as kit  # noqa: I001 - (its folder is on the path once restkit is imported)


def suspend(rest):
    rest.machine.suspended(3600)
    rest.machine.awake(5)


def reboot(rest):
    rest.machine.rebooted()


def silence(rest):
    rest.machine.awake(run.BEAT_LIMIT + 1)


def clock_back(rest):
    rest.machine.awake(5)
    rest.machine.now -= 3600


def clock_ahead(rest):
    rest.machine.awake(5)
    rest.machine.now += 3600


BREAKS = {"suspend": suspend, "downtime": reboot, "stale": silence, "clock": clock_back}


@pytest.mark.parametrize("word, happen", [*BREAKS.items(), ("clock", clock_ahead)])
def test_a_break_closes_the_period_and_starts_the_gap_again(rest, word, happen):
    rest.on()
    rest.tick()
    rest.rested(work=more)
    held = rest.period["id"]
    happen(rest)
    assert rest.tick(work=more) == {"action": "refused", "reason": "uncertain"}
    assert rest.watch["uncertain"] == word and rest.period is None and rest.closed == ["lost"]
    # the time before it does not count: a whole new gap is waited, and the old period is never taken up
    said = rest.rested(29, work=more)
    assert rest.period is None and {o["reason"] for o in said} <= {"gap_short", "uncertain"}
    rest.rested(3, work=more)
    assert rest.period["id"] != held and rest.period["gap_seconds"] < 32 * MINUTE


def test_a_clock_set_back_an_hour_freezes_nothing(rest):
    """Critic, must-fix 2: no waiting time, lease or signal waits for the wall clock to catch up."""
    rest.on()
    rest.tick()
    task = rest.task()
    rest.finish(task)
    rest.write("INSERT INTO voice_sessions(id, principal, device, mode, status, started_at, updated_at) "
               "VALUES('v1', 'owner', 'phone', 'voice_text', 'active', ?, ?)", (NOON, rest.machine.now))
    rest.rested(5)
    found = kit.opportunity(rest.db, [("task", kit.task(rest.db, 7))], now=rest.machine.now)
    step = queue.add(rest.db, found, "review", 1, {}, rest.machine.now, not_before=rest.machine.now + 60)
    leased = queue.add(rest.db, found, "review", 2, {}, rest.machine.now)
    assert kit.lease(rest.db, leased, OTHER, now=rest.machine.now, mono=rest.machine.mono - 200)
    observe.put_watch(rest.db, next_mono=rest.machine.mono + 3000, backoff=4)
    clock_back(rest)
    rest.tick()
    assert rest.watch["next_mono"] <= rest.machine.mono + run.BUSY_CHECK and rest.watch["backoff"] == 0
    assert queue.get(rest.db, step)["not_before"] <= rest.machine.now
    assert queue.get(rest.db, leased)["state"] == "queued"
    rest.rested(32, work=more)
    assert rest.machine.now < NOON and rest.period is not None


def test_a_clock_set_back_while_nothing_watched_is_seen_in_the_records(rest):
    rest.on()
    rest.tick()
    rest.finish(rest.task())
    rest.tick()
    run._WALL.clear()                                                   # another process: it has no earlier reading
    rest.machine.awake(5)
    rest.machine.now -= 3600
    rest.tick()
    assert rest.watch["uncertain"] == "clock" and all(k["at"] <= rest.machine.now for k in observe.marks(rest.db))


def test_a_clock_that_drifts_is_no_break(rest):
    rest.on()
    rest.tick()
    for _ in range(40):
        rest.machine.now += 1.0
        rest.rested(1, work=more)
    assert rest.period is not None and rest.closed == []


def test_the_pace_of_the_heartbeat_is_one_watch(rest):
    """Critic, must-fix 1: a task that holds the worker's loop for ten minutes; only the heartbeat thread beats."""
    rest.on()
    rest.tick()
    rest.rested(work=more)
    held, gap = rest.period, rest.watch["gap_mono"]
    for _ in range(60):
        rest.machine.awake(10)
        assert rest.beat() is None
    assert rest.period["lease_mono"] > held["lease_mono"] + 500
    assert rest.tick(work=more) == {"action": "resting", "period": held["id"]}
    assert rest.watch["gap_mono"] == gap and rest.closed == []


def test_a_beat_renews_its_own_workers_period_only_and_starts_no_watch(rest):
    rest.on()
    assert rest.beat() is None and rest.rows()["rest_watch"] == 0
    rest.tick()
    rest.rested(work=more)
    lease = rest.period["lease_mono"]
    rest.machine.awake(60)
    rest.beat(OTHER)
    assert rest.period["lease_mono"] == lease
    rest.machine.awake(30)
    rest.beat(HOLDER)
    assert rest.period["lease_mono"] == rest.machine.mono + 120


def test_the_watch_is_written_every_half_minute_at_most(rest):
    rest.on()
    rest.tick()
    before = rest.db.total_changes
    rest.through(25)
    # one admission check writes when to look next; nothing else is written between two beats
    assert rest.db.total_changes - before <= 1


def test_a_machine_that_cannot_tell_a_suspend_is_refused(rest, monkeypatch):
    rest.on()
    monkeypatch.setattr(run, "moment", lambda clock=None: None)
    assert rest.tick() == {"action": "refused", "reason": "uncertain"} and set(rest.rows().values()) == {0}


def test_the_clocks_of_this_machine():
    first, second = run.moment(lambda: 5.0), run.moment()
    if first is None:
        pytest.skip("no boot identity here")
    assert first.now == 5.0 and first.boot == second.boot and first.mono <= second.mono
    assert first.boottime >= first.mono


def test_the_boot_is_asked_of_the_machine_layer_and_without_one_there_are_no_clocks():
    named = SimpleNamespace(facts=SimpleNamespace(boot=lambda: "boot-1"))
    with machine_layer.use(named):
        assert run.moment(lambda: 5.0).boot == "boot-1"
    for kernel in ("darwin", "sunos5"):
        with machine_layer.use(select.build(kernel)):
            assert run.moment() is None


@pytest.mark.parametrize("word", BREAKS)
def test_a_break_censors_the_open_gap_at_the_last_reliable_time(rest, word):
    rest.on()
    rest.tick()
    rest.finish(rest.task())
    rest.rested(21)
    BREAKS[word](rest)
    rest.tick()
    (gap,) = observe.gaps(rest.db)
    assert gap["ended"] == run._GAP_ENDS[word]
    # (after another boot nothing tells when the last beat was: the gap ends where it began)
    assert gap["end_bucket"] - gap["start_bucket"] == (0 if word == "downtime" else 4)
    rest.rested(10)
    assert len(observe.gaps(rest.db)) == 1                  # and none begins before the person was seen again
