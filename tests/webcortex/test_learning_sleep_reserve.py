"""RECURSIVE R1-C: the reserve of the day's autonomous task count for the sleep window (WebConfig.sleep_reserve,
autonomy.sleep_reserve). Off (0) by default: nothing is held and nothing but the setting is read. On, the day's paths
(the timer's pass, the idle investigation, the check inside submit's transaction) leave the kept places, Sleep's own
path may use the whole count, and the places return to the day when the window's cycle has closed, when Sleep is
off or paused, or when its admission admits nothing. The scratch individuals, the sleep window (08:00 to 10:00 UTC)
and the stubbed research ranking are the sleep test kit's (tests/sleep/sleep_testkit.py)."""
import itertools
import json
import math
from pathlib import Path
import shutil
import sqlite3
import sys
import threading
import uuid

import pytest

from neuroscifi.instance import store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.sleep import cycle, window
from neuroscifi.webcortex import autonomy, orchestrator, scheduler, services, state
from neuroscifi.webcortex.config import WebConfig

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sleep"))
import sleep_testkit as kit  # noqa: E402

T0 = kit.T0                     # 08:00 UTC, the window's start (08:00 to 10:00 every day)
BEFORE = T0 - 3 * 3600.0        # 05:00: the window starts in 3 hours
CAP = {"tasks": 4, "requests": 400, "bytes": 80_000_000}


@pytest.fixture
def db(tmp_path):
    conn = kit.create(tmp_path / "i.sqlite")
    kit.sleep_on(conn)
    yield conn
    conn.close()


def reserve(db, monkeypatch, share=0.5, kids=(3, 4, 5, 6)):
    """Research on (the kit's ranking of `kids`), a cap of four tasks a day, sleep_reserve at `share`."""
    ranked = kit.research_on(db, monkeypatch, kids=kids)
    state.set_config(db, {"daily_autonomous": CAP, "sleep_reserve": share}, kit.ON_AT)
    return ranked


def day_task(db, n, now=BEFORE):
    return orchestrator.submit(db, f"Orchid database replicas part {n}", now, mode="fact_verification",
                               origin="curiosity")


def used(db, now):
    return scheduler.autonomous_usage(db, now)["tasks"]


# ---- the setting -------------------------------------------------------------------------------------------------------

def test_the_setting_is_off_by_default_and_refuses_what_it_cannot_mean(db):
    assert WebConfig().sleep_reserve == 0.0 and state.get_config(db).sleep_reserve == 0.0
    for value in (0, 0.25, 0.5):
        state.set_config(db, {"sleep_reserve": value}, kit.ON_AT)
        assert state.get_config(db).sleep_reserve == float(value)
    for value in (-0.1, 0.51, 1, True, "0.2", float("nan"), None):
        with pytest.raises(ValidationError):
            state.set_config(db, {"sleep_reserve": value}, kit.ON_AT)


def test_a_damaged_saved_reserve_reads_as_off(db):
    raw = state.get_config(db).to_json() | {"sleep_reserve": 7}
    with store.write(db):
        db.execute("UPDATE meta SET value=? WHERE key='webcortex'", (json.dumps(raw),))
    assert state.get_config(db).sleep_reserve == 0.0


def test_at_zero_nothing_but_the_setting_is_read(db, monkeypatch):
    reserve(db, monkeypatch, share=0)

    def boom(*a, **k):
        raise AssertionError("read with sleep_reserve 0")
    for name in ("_sleep_window", "sleep_tasks", "_sleep_slice"):
        monkeypatch.setattr(autonomy, name, boom)
    assert autonomy.sleep_reserve(db, BEFORE) == {"share": 0.0, "held": 0}
    report = {"skipped": []}
    assert scheduler._sleep_reserve(db, BEFORE, state.get_config(db), report) == 0 and report == {"skipped": []}
    monkeypatch.setattr(autonomy, "held_for_sleep", boom)
    monkeypatch.setattr(autonomy, "sleep_reserve", boom)
    for n in range(4):
        day_task(db, n)
    assert used(db, BEFORE) == 4


def test_the_owner_sees_the_reserve_with_nsf_web_autonomy(db, monkeypatch):
    reserve(db, monkeypatch, share=0)
    assert autonomy.status(db, BEFORE)["sleep_reserve"] == {"share": 0.0, "held": 0}
    state.set_config(db, {"sleep_reserve": 0.25}, kit.ON_AT)
    shown = autonomy.status(db, BEFORE)["sleep_reserve"]
    assert shown["share"] == 0.25 and shown["reserve"] == 1 and shown["held"] == 1 and shown["path"] == "day"


# ---- reserve 0 is today's behaviour: the twin run --------------------------------------------------------------------

def _week(path, monkeypatch, *, hooked):
    """A week of timer passes every 3 hours (sleep advances in each; the 08:00 window opens), each followed by one idle
    decision; every task the passes queued ends before the next pass. Returns every row of every table."""
    ids = itertools.count(1)
    monkeypatch.setattr(uuid, "uuid4", lambda: uuid.UUID(int=next(ids)))
    tokens = itertools.count(1)
    monkeypatch.setattr(cycle.secrets, "token_hex", lambda n=16: f"{next(tokens):0{2 * n}x}")
    monkeypatch.setattr(cycle, "_monotonic", lambda: 0.0)      # no wall time inside a pass: the twins' clocks agree
    if hooked is not None:
        for name, fn in hooked.items():
            monkeypatch.setattr(autonomy, name, fn)
    conn = store.connect(path)
    try:
        for n in range(7 * 8):
            now = T0 - 6 * 3600.0 + n * 3 * 3600.0
            scheduler.tick(conn, now, None, queue=True)
            autonomy.idle(conn, now, worker="twin")
            for tid, status, *_ in kit.tasks(conn):
                if status == "queued":
                    kit.finish(conn, tid)
        return kit.dump(conn)
    finally:
        conn.close()


def test_reserve_zero_is_identical_to_today_over_a_week_of_ticks(tmp_path, monkeypatch):
    """Three copies of one individual through the same week: the default (never set), one where every function of the
    reserve fails the test if it is asked anything (today's code path: nothing is held, nothing is read), and one at
    0.5 (which must differ, or the comparison would prove nothing)."""
    first = tmp_path / "default.sqlite"
    conn = kit.create(first)
    kit.sleep_on(conn)
    reserve(conn, monkeypatch, share=0)
    conn.close()
    copies = {"default": first}
    for name in ("unread", "half"):
        copies[name] = tmp_path / f"{name}.sqlite"
        shutil.copyfile(first, copies[name])
    conn = store.connect(copies["half"])
    state.set_config(conn, {"sleep_reserve": 0.5}, kit.ON_AT)
    conn.close()

    def boom(*a, **k):
        raise AssertionError("the reserve was read with sleep_reserve 0")
    seen = {}
    for name, hooked in (("default", None), ("unread", {"held_for_sleep": boom, "sleep_reserve": boom,
                                                        "_sleep_window": boom, "sleep_tasks": boom}),
                         ("half", None)):
        with monkeypatch.context() as m:
            seen[name] = _week(copies[name], m, hooked=hooked)
    assert seen["default"]["web_tasks"] and seen["default"]["sleep_cycles"], "the week did work to compare"
    assert seen["default"] == seen["unread"]
    assert seen["half"]["web_tasks"] != seen["default"]["web_tasks"]


# ---- the reserve holds places from the day and gives them to Sleep -------------------------------------------------

def test_the_day_leaves_the_kept_places_on_every_path(db, monkeypatch):
    reserve(db, monkeypatch)
    out = autonomy.sleep_reserve(db, BEFORE)
    assert (out["reserve"], out["sleep_tasks"], out["held"], out["released"]) == (2, 0, 2, None)
    assert out["window"] == {"start": T0, "end": kit.W_END, "open": False}
    cfg = state.get_config(db)
    day_task(db, 1)
    day_task(db, 2)
    assert used(db, BEFORE) == 2
    assert scheduler._over_cap(db, BEFORE, cfg) is None                    # the count itself has room (2 of 4)
    assert autonomy.HELD_FOR_SLEEP in scheduler._over_cap(db, BEFORE, cfg, reserved=2)
    assert autonomy.HELD_FOR_SLEEP in autonomy._tasks_spent(db, BEFORE, reserved=2)
    refused = autonomy.idle(db, BEFORE, worker="a")
    assert refused["action"] == "refused" and autonomy.HELD_FOR_SLEEP in refused["reason"]
    with pytest.raises(autonomy.BudgetRefused, match="sleep window"):      # the check inside the transaction
        day_task(db, 3)
    report = scheduler.tick(db, BEFORE, None, queue=True)
    assert report["sleep_reserve"]["held"] == 2 and not report["queued"]
    assert used(db, BEFORE) == 2
    assert autonomy.admission(db, BEFORE, path="sleep")["gate"] is None    # Sleep's own path is not held


def test_sleeps_own_path_takes_the_kept_places(db, monkeypatch):
    reserve(db, monkeypatch)
    day_task(db, 1)
    day_task(db, 2)
    out = cycle.advance(db, T0 + 60)                    # the window opens; Sleep submits within the whole count
    assert out["state"] == "running"
    assert used(db, T0 + 60) == 4 and len(cycle.linked_tasks(db, out["cycle"])) == 2
    after = autonomy.sleep_reserve(db, T0 + 60)
    assert (after["sleep_tasks"], after["held"]) == (2, 0)


def test_the_check_inside_submit_tells_sleeps_slice_from_the_day_by_the_lease(db, monkeypatch):
    reserve(db, monkeypatch)
    day_task(db, 1)
    day_task(db, 2)
    opened = cycle.start_now(db, BEFORE, by=kit.BY)
    row = cycle.get(db, opened["cycle"])
    with store.write(db):
        with pytest.raises(autonomy.BudgetRefused):
            orchestrator._within_task_count(db, BEFORE)         # no lease held: the day's
    assert cycle._take(db, row, services.holder_id(), BEFORE) is None
    assert autonomy.sleep_reserve(db, BEFORE)["path"] == "sleep"
    with store.write(db):
        orchestrator._within_task_count(db, BEFORE)             # this thread holds Sleep's lease: the whole count
    seen, path = {}, db_path(db)
    worker = threading.Thread(target=lambda: seen.update(autonomy.sleep_reserve(store.connect(path), BEFORE)))
    worker.start()
    worker.join()
    assert seen["path"] == "day" and seen["held"] == 2           # another thread is the day's


def db_path(db):
    return db.execute("PRAGMA database_list").fetchone()[2]


# ---- the places return to the day --------------------------------------------------------------------------------

def test_the_places_return_when_nothing_is_admissible(db, monkeypatch):
    ranked = reserve(db, monkeypatch)
    assert autonomy.sleep_reserve(db, BEFORE)["held"] == 2
    ranked.clear()                                       # Sleep's admission admits nothing now
    out = autonomy.sleep_reserve(db, BEFORE)
    assert (out["held"], out["released"]) == (0, "nothing_admissible")
    for n in range(4):
        day_task(db, n)
    assert used(db, BEFORE) == 4


def test_the_places_return_when_sleep_is_off_or_paused(db, monkeypatch):
    reserve(db, monkeypatch)
    kit.sleep_on(db, enabled=False)
    assert autonomy.sleep_reserve(db, BEFORE)["released"] == "sleep_off"
    kit.sleep_on(db)
    opened = cycle.start_now(db, BEFORE, by=kit.BY)
    assert autonomy.sleep_reserve(db, BEFORE)["held"] == 2          # an open manual window holds them
    cycle.request(db, BEFORE, "pause", by=kit.BY)
    assert cycle.get(db, opened["cycle"])["state"] == "paused"
    assert autonomy.sleep_reserve(db, BEFORE)["released"] == "sleep_paused"


def test_the_places_return_when_the_windows_cycle_has_closed(db, monkeypatch):
    ranked = reserve(db, monkeypatch, kids=(3,))
    out = kit.run_cycle(db, T0 + 60, until=lambda n: n == 1 and [kit.finish(db, t) for t, *_ in kit.tasks(db)])
    assert out["state"] == "completed"                       # work done well before the window's end (10:00)
    assert used(db, T0 + 600) == 1
    back = autonomy.sleep_reserve(db, T0 + 600)
    assert (back["held"], back["released"]) == (0, "window_closed")
    # at the window's end the next window (tomorrow 08:00) is inside the rolling 24 h: kept again, less Sleep's task,
    # while Sleep's admission admits something (#3 is inside its cooldown now: a new subject)
    kit.knowledge(db, 7)
    ranked.extend(kit.ranking(7))
    nxt = autonomy.sleep_reserve(db, kit.W_END)
    assert nxt["released"] is None and nxt["window"]["start"] == T0 + kit.DAY and nxt["sleep_tasks"] == 1
    assert nxt["held"] == 1
    for n in range(3):          # meanwhile the unused place is the day's again: 3 more, where 2 were left before
        day_task(db, n, now=T0 + 600)
    assert used(db, T0 + 600) == 4


# ---- the rolling 24 hours, at the edge ---------------------------------------------------------------------------------

def test_a_window_exactly_24_hours_ahead_is_outside_the_rolling_count(db, monkeypatch):
    reserve(db, monkeypatch)
    # one window a week, on the weekday after T0's (2027-01-15 is a Friday): Saturday 08:00, T0 + 24 h
    days = [None] * 7
    days[(window._local_day(T0, window.zone("UTC")[0]).weekday() + 1) % 7] = window.Span(kit.START, kit.END)
    kit.sleep_on(db, schedule=window.Schedule(tuple(days)))
    edge = autonomy.sleep_reserve(db, T0)
    assert (edge["held"], edge["released"]) == (0, "no_window")       # a place taken now has left by its start
    inside = autonomy.sleep_reserve(db, T0 + 1)
    assert inside["held"] == 2 and inside["window"]["start"] == T0 + kit.DAY


def test_sleeps_tasks_leave_the_rolling_count_exactly_24_hours_after(db, monkeypatch):
    reserve(db, monkeypatch, kids=(3,))
    out = cycle.advance(db, T0 + 60)
    assert len(cycle.linked_tasks(db, out["cycle"])) == 1
    task_id = kit.tasks(db)[0][0]
    kit.finish(db, task_id)
    at = db.execute("SELECT max(created_at, coalesce(started_at, 0)) FROM web_tasks WHERE id=?",
                    (task_id,)).fetchone()[0]
    assert autonomy.sleep_tasks(db, at + kit.DAY - 0.001) == 1
    assert autonomy.sleep_tasks(db, at + kit.DAY) == 0


# ---- concurrent submitters ---------------------------------------------------------------------------------------------

def test_concurrent_day_submitters_cannot_overdraw_the_kept_places(db, monkeypatch):
    reserve(db, monkeypatch)
    path = db_path(db)
    start = threading.Barrier(8)
    results = []

    def submit(n):
        conn = store.connect(path)
        try:
            start.wait()
            for attempt in range(200):              # a busy file is retried: the count decides, not the lock
                try:
                    day_task(conn, n)
                    results.append("queued")
                    return
                except autonomy.BudgetRefused:
                    results.append("refused")
                    return
                except sqlite3.OperationalError:
                    continue
            results.append("busy")
        finally:
            conn.close()
    threads = [threading.Thread(target=submit, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == ["queued"] * 2 + ["refused"] * 6
    assert used(db, BEFORE) == 4 - math.ceil(0.5 * 4)
