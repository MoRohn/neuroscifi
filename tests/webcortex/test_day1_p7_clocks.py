"""Day 1 package 7 item 4: a clock that jumps does not use up the day's research (OPS-06), stall every read (OPS-17)
or silence a monitor (OPS-18)."""
import time

import pytest

from neuroscifi.webcortex import orchestrator, scheduler, state
from neuroscifi.webcortex.net import NetPolicy, SafeFetcher
from neuroscifi.webcortex.types import FetchError
from test_orchestrator import QUESTION, T0, open_individual

DAY, HOUR = 86400.0, 3600.0


@pytest.fixture
def individual(tmp_path):
    yield from open_individual(tmp_path)


def test_a_monitor_set_while_the_clock_was_ahead_runs_once_the_clock_is_put_right(individual):
    db, _ = individual
    mon = scheduler.monitor_add(db, "Zephyr compiler latest version", T0, interval=HOUR, authorized_by="owner")
    ahead = T0 + 8 * DAY
    assert [q["origin"] for q in scheduler.tick(db, ahead, None, queue=True)["queued"]] == [f"monitor:{mon['id']}"]
    assert scheduler.monitor_list(db)[0]["next_run_at"] == ahead + HOUR
    db.execute("UPDATE web_tasks SET status='completed', finished_at=? WHERE status='queued'", (ahead,))
    db.commit()
    later = T0 + 60                                   # the clock is put right: within the hour, not in 8 days
    assert [q["origin"] for q in scheduler.tick(db, later, None, queue=True)["queued"]] == [f"monitor:{mon['id']}"]
    assert scheduler.monitor_list(db)[0]["next_run_at"] == later + HOUR
    assert scheduler.tick(db, later + 60, None, queue=True)["queued"] == []        # and then not again at once


def test_after_the_clock_steps_back_a_host_is_read_again_at_once():
    now = [T0 + 8 * DAY]
    fetcher = SafeFetcher(NetPolicy(min_domain_interval=1.0), clock=lambda: now[0], sleep=lambda s: None)
    fetcher._throttle("site1.example", 1.0)
    now[0] = T0                                       # 8 days back
    wait, _ = fetcher._throttle("site1.example", 1.0)
    assert wait == 0.0
    wait, _ = fetcher._throttle("site1.example", 1.0)
    assert wait == 1.0                                # pacing itself still holds
    fetcher._last_request["site1.example"] = T0 + 10 * fetcher.policy.timeout - 1   # a real slot is never that far
    with pytest.raises(FetchError):
        fetcher._throttle("site1.example", 10 * fetcher.policy.timeout)


def test_active_time_follows_a_steady_clock_when_the_wall_clock_jumps(individual, monkeypatch):
    db, _ = individual
    wall, steady = [T0], [100.0]
    monkeypatch.setattr(time, "time", lambda: wall[0])
    monkeypatch.setattr(time, "monotonic", lambda: steady[0])
    task = state.task(db, orchestrator.submit(db, QUESTION, T0)["id"])

    class Services:
        clock, holder = time.time, "nsf-test:1:1"           # the product's wall clock
    run = orchestrator._Run(db, task, Services, False)
    wall[0] += DAY                                           # a forward step (or a suspend) of a day
    steady[0] += 2.0                                         # two seconds of work
    assert run.elapsed() == pytest.approx(2.0)

    class Injected:
        clock, holder = (lambda: wall[0]), "nsf-test:1:1"   # a test's or a replay's clock is its own measure
    run = orchestrator._Run(db, task, Injected, False)
    wall[0] += 30.0
    assert run.elapsed() == pytest.approx(30.0)
