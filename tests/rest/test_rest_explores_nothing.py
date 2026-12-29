"""Rest never explores and never writes a row of Sleep's, whatever the night's exploration limit: with the limit at zero and
above it, over a whole Rest period, and where the learning runs in Sleep only. Read from the rows of a scratch profile that
has something to explore (a granted folder whose operations were seen and seldom tried), and shown to have it by a night
that does explore. No network."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "growth"))

import chainkit as ck  # noqa: E402
from neuroscifi.growth import queue  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.nervous import config as nervous_config, explore  # noqa: E402

SLEEPS = ("sleep_cycles", "sleep_steps", "sleep_agenda", "sleep_snapshots")
LIMITS = pytest.mark.parametrize("n", [0, 200])


def world(tmp_path, monkeypatch, n, **rest):
    """Three requests made, 45 minutes before Sleep's window; the owner's night exploration limit is `n`."""
    w = ck.in_reach_of_the_window(tmp_path, monkeypatch, **rest)
    with store.write(w.db):
        nervous_config.write_row(w.db, nervous_config.NervousConfig(night_operations=n, night_operations_cap=n), w.clock(),
                                 by=nervous_config.OWNER_WRITERS[0])
    assert explore.discover(w.db, w.clock())["found"] > 0
    return w


def explored(w):
    """What exploring leaves: a pass that practised or that asked what is least known, a look of the night, and an
    observation of a route that no live step made."""
    passes = w.db.execute("SELECT detail FROM web_events WHERE json_extract(detail,'$.nervous.parts.explore') IS NOT NULL "
                          "OR json_extract(detail,'$.growth.night_look') IS NOT NULL").fetchall()
    return passes, w.db.execute("SELECT environment, verb, level, n FROM nervous_routes WHERE env_class='*' ORDER BY 1, 2, 3").fetchall()


def closed(w):
    """Whether Rest had its period, or more than one, and each is over."""
    states = [s for s, in w.db.execute("SELECT state FROM rest_periods")]
    return states and set(states) == {"closed"}


def sleeps(w):
    return {table: w.db.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall() for table in SLEEPS}


@LIMITS
def test_a_whole_period_of_rest_explores_nothing_and_writes_no_row_of_sleeps(tmp_path, monkeypatch, n):
    w = world(tmp_path, monkeypatch, n)
    before, asleep = explored(w), sleeps(w)
    w.rested(44)
    done = [s for s in queue.steps(w.db) if s["state"] == "done"]
    assert done and {s["mode"] for s in done} == {"rest"} and closed(w)                              # Rest did its work
    assert explored(w) == before and before[0] == [] and sleeps(w) == asleep and not any(asleep.values())
    assert explore.spent_today(w.db, w.clock()) == 0


@LIMITS
def test_learning_in_sleep_only_explores_as_the_nights_limit_says_and_rest_writes_none_of_it(tmp_path, monkeypatch, n):
    """With `idle` off the waking hours write nothing at all; the night's own cycle then learns, and explores only where the
    owner's limit is above zero."""
    w = world(tmp_path, monkeypatch, n, idle=False)
    before = explored(w)
    w.rested(44)
    assert explored(w) == before and not any(sleeps(w).values()) and w.count("rest_periods") == w.count("growth_steps") == 0
    ck.until(w, ck.WINDOW + 30)
    assert ck.night(w)["state"] == "completed"
    done = {s["mode"] for s in queue.steps(w.db) if s["state"] == "done"}
    assert done == {"sleep"} and w.count("rest_periods") == 0
    spent = explore.spent_today(w.db, w.clock())
    assert (spent == 0 and explored(w)[1] == before[1]) if n == 0 else (0 < spent <= n and explored(w)[1] != before[1])


@LIMITS
def test_rest_after_a_night_adds_no_exploration_and_no_row_of_sleeps(tmp_path, monkeypatch, n):
    w = world(tmp_path, monkeypatch, n)
    ck.until(w, ck.WINDOW + 30)
    assert ck.night(w)["state"] == "completed"
    ck.until(w, ck.WINDOW + 6 * 3600)
    w.rename(3)
    routes, asleep = explored(w), sleeps(w)
    w.rested(44)
    assert closed(w) and explored(w) == routes and sleeps(w) == asleep
