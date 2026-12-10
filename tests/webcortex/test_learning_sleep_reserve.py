"""RECURSIVE R1-C: the reserve of the day's autonomous task count for the sleep window (WebConfig.sleep_reserve,
autonomy.sleep_reserve). Off (0) by default: nothing is held and nothing but the setting is read. On, the day's paths
(the timer's pass, the idle investigation, the check inside submit's transaction) leave the kept places, Sleep's own
path ("sleep", named by Sleep's own submissions) may use the whole count, the owner's re-queue is held by the cap
only, a window's places are held until the window's end (an early close or a cycle that never opened lends nothing
before then), and they return to the day at once when Sleep is off or paused or its admission admits nothing. The
scratch individuals, the sleep window (08:00 to 10:00 UTC) and the stubbed research ranking are the sleep test kit's
(tests/sleep/sleep_testkit.py)."""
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
from neuroscifi.webcortex import autonomy, orchestrator, recheck, scheduler, services, state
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
    for name in ("_sleep_window", "sleep_tasks", "sleep_admissible"):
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


def test_nsf_sleep_config_shows_the_reserve_beside_sleeps_own_settings(db, monkeypatch, capsys):
    from neuroscifi import cli
    reserve(db, monkeypatch, share=0)
    path = db_path(db)
    assert cli.main(["sleep", "config", "--db", path]) == 0
    out = capsys.readouterr().out
    assert "Intensity" in out and "Places kept for the sleep window: none." in out
    state.set_config(db, {"sleep_reserve": 0.25}, kit.ON_AT)
    assert cli.main(["sleep", "config", "--db", path, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["sleep_reserve"] == 0.25
    assert cli.main(["sleep", "config", "--db", path]) == 0
    assert "Places kept for the sleep window: 25% of the day's research tasks" in capsys.readouterr().out


# ---- reserve 0 is today's behaviour: the twin run --------------------------------------------------------------------

def _mains_count(conn, now):
    """Main's arithmetic of the day's count (788cc4dd, autonomy._tasks_spent and orchestrator._within_task_count),
    written out here and checked against the code at every pass: (used, cap, main's refusal or None)."""
    cap = int(state.get_config(conn).daily_autonomous.get("tasks", 0))
    n = conn.execute(f"SELECT count(*) FROM web_tasks WHERE {scheduler._window(now)[0]} AND (origin='curiosity' OR "
                     "origin GLOB 'refresh:*')", scheduler._window(now)[1]).fetchone()[0]
    return n, cap, (f"daily autonomous cap reached: tasks {n} of {cap}" if n >= cap else None)


def _off_path_is_mains(conn, now, counts):
    used_now, cap, refusal = _mains_count(conn, now)
    counts.append((used_now, cap))
    assert autonomy._tasks_spent(conn, now) == refusal
    assert autonomy._tasks_spent(conn, now, reserved=0) == refusal
    with store.write(conn):
        if refusal is None:
            orchestrator._within_task_count(conn, now)
        else:
            with pytest.raises(autonomy.BudgetRefused) as raised:
                orchestrator._within_task_count(conn, now)
            assert str(raised.value) == refusal


def _week(path, monkeypatch, *, hooked, counts=None):
    """A week of timer passes every 3 hours (sleep advances in each; the 08:00 window opens), each followed by one idle
    decision; every task the passes queued ends before the next pass. Returns every row of every table. `counts`: a
    list to record (used, cap) in, after the off path's count was checked against main's arithmetic at every pass."""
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
            if counts is not None:
                _off_path_is_mains(conn, now, counts)
            scheduler.tick(conn, now, None, queue=True)
            autonomy.idle(conn, now, worker="twin")
            if counts is not None:
                _off_path_is_mains(conn, now, counts)
            for tid, status, *_ in kit.tasks(conn):
                if status == "queued":
                    kit.finish(conn, tid)
        return kit.dump(conn)
    finally:
        conn.close()


def test_reserve_zero_runs_alike_with_the_reserves_functions_removed_over_a_week(tmp_path, monkeypatch):
    """The NEW code compared with itself: three copies of one individual through the same week: the default (never
    set), one where every function of the reserve fails the test if it is asked anything (nothing is held, nothing is
    read), and one at 0.5 (which must differ, or the comparison would prove nothing). This is not a comparison with
    main: that is tests/uat/test_uat_wave0_equivalence.py, which holds main's digest. What ties this run to main is
    the count: at every pass, before and after the tick and the idle decision, the off path's _tasks_spent and the
    check inside submit's transaction give exactly main's arithmetic and words (_mains_count), and the week reaches
    the cap, so both of main's answers were checked."""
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
    seen, counts = {}, []
    for name, hooked in (("default", None), ("unread", {"held_for_sleep": boom, "sleep_reserve": boom,
                                                        "_sleep_window": boom, "sleep_tasks": boom,
                                                        "sleep_admissible": boom}),
                         ("half", None)):
        with monkeypatch.context() as m:
            seen[name] = _week(copies[name], m, hooked=hooked, counts=counts if name == "default" else None)
    assert seen["default"]["web_tasks"] and seen["default"]["sleep_cycles"], "the week did work to compare"
    assert any(n >= cap for n, cap in counts) and any(n < cap for n, cap in counts), "both answers were checked"
    assert seen["default"] == seen["unread"]
    assert seen["half"]["web_tasks"] != seen["default"]["web_tasks"]
    # the timer fills the day at once (0 then 4): every count between, one task at a time, on a fresh individual
    conn = kit.create(tmp_path / "steps.sqlite")
    try:
        kit.sleep_on(conn)
        reserve(conn, monkeypatch, share=0)
        steps = []
        for n in range(CAP["tasks"] + 1):
            _off_path_is_mains(conn, BEFORE, steps)
            if n < CAP["tasks"]:
                day_task(conn, n)
        assert [u for u, _ in steps] == list(range(CAP["tasks"] + 1))
    finally:
        conn.close()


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


def test_the_path_is_named_by_the_caller_and_a_held_lease_does_not_make_a_day_submission_sleeps(db, monkeypatch):
    reserve(db, monkeypatch)
    day_task(db, 1)
    day_task(db, 2)
    opened = cycle.start_now(db, BEFORE, by=kit.BY)
    row = cycle.get(db, opened["cycle"])
    assert cycle._take(db, row, services.holder_id(), BEFORE) is None     # this thread holds Sleep's lease
    with pytest.raises(autonomy.BudgetRefused, match="sleep window"):      # still the day's: the kept places stay
        day_task(db, 3)
    with store.write(db):
        with pytest.raises(autonomy.BudgetRefused, match="sleep window"):
            orchestrator._within_task_count(db, BEFORE)
        orchestrator._within_task_count(db, BEFORE, path="sleep")         # Sleep's own submission: the whole count
    assert autonomy.sleep_reserve(db, BEFORE)["path"] == "day"
    assert autonomy.sleep_reserve(db, BEFORE, path="sleep")["released"] == "sleep_path"
    with pytest.raises(ValueError):
        autonomy.sleep_reserve(db, BEFORE, path="lease")
    # a re-check queued by Sleep names its path through recheck.submit; the same pick on the day's path is refused
    kit.knowledge(db, 9)
    pick = {"knowledge_id": 9, "key": "k9", "mode": "fact_verification"}
    admitted = {"chosen": [pick], "refused": [], "gate": None, "rule": "unified", "path": "recheck"}
    with pytest.raises(autonomy.BudgetRefused, match="sleep window"):
        recheck.submit(db, pick, admitted, BEFORE)
    task = recheck.submit(db, pick, admitted, BEFORE, path="sleep")
    assert task["origin"] == "refresh:9" and used(db, BEFORE) == 3


def test_the_owners_requeue_is_held_by_the_cap_only(db, monkeypatch):
    reserve(db, monkeypatch)
    failed = []
    for days in (4, 3, 2):                                    # one failed curiosity task on each of three past days
        task = day_task(db, -days, now=BEFORE - days * kit.DAY)
        kit.finish(db, task["id"], status="failed")
        failed.append(task["id"])
    last, later, old = failed
    day_task(db, 1)
    day_task(db, 2)
    with pytest.raises(autonomy.BudgetRefused, match="sleep window"):
        day_task(db, 3)                                       # the day's own submission leaves the two kept places
    again = orchestrator.requeue(db, old, BEFORE)            # the owner asks again: only the cap counts
    assert again["requeued"] == "same" and used(db, BEFORE) == 3
    assert orchestrator.requeue(db, later, BEFORE)["requeued"] == "same" and used(db, BEFORE) == 4
    with pytest.raises(autonomy.BudgetRefused, match="daily autonomous cap reached: tasks 4 of 4"):
        orchestrator.requeue(db, last, BEFORE)               # the cap, exactly as on main


def test_nothing_is_ranked_while_the_write_lock_is_held(db, monkeypatch):
    reserve(db, monkeypatch)
    real, calls = autonomy.admission, []

    def admission(conn, now, **kw):
        if kw.get("path") == "sleep":
            calls.append(conn.in_transaction)
        return real(conn, now, **kw)
    monkeypatch.setattr(autonomy, "admission", admission)
    day_task(db, 1)
    kit.knowledge(db, 9)
    pick = {"knowledge_id": 9, "key": "k9", "mode": "fact_verification"}
    recheck.submit(db, pick, {"chosen": [pick], "refused": [], "gate": None, "rule": "unified", "path": "recheck"}, BEFORE)
    assert used(db, BEFORE) == 2 and len(calls) >= 2 and not any(calls)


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


def _weekly(db):
    """One window a week, T0's weekday 08:00 to 10:00: after it ends, the next starts 7 days later."""
    days = [None] * 7
    days[window._local_day(T0, window.zone("UTC")[0]).weekday()] = window.Span(kit.START, kit.END)
    kit.sleep_on(db, schedule=window.Schedule(tuple(days)))


def test_an_early_close_keeps_the_windows_places_until_its_end(db, monkeypatch):
    ranked = reserve(db, monkeypatch, kids=(3,))
    _weekly(db)
    out = kit.run_cycle(db, T0 + 60, until=lambda n: n == 1 and [kit.finish(db, t) for t, *_ in kit.tasks(db)])
    assert out["state"] == "completed"                       # work done well before the window's end (10:00)
    assert used(db, T0 + 600) == 1
    kit.knowledge(db, 7)                                     # Sleep has something admissible again (#3 in cooldown)
    ranked.extend(kit.ranking(7))
    kept = autonomy.sleep_reserve(db, T0 + 600)
    assert kept["released"] is None and kept["window"]["start"] == T0 and kept["held"] == 1     # 2 less Sleep's one
    day_task(db, 1, now=T0 + 600)
    day_task(db, 2, now=T0 + 600)
    with pytest.raises(autonomy.BudgetRefused, match="sleep window"):
        day_task(db, 3, now=kit.W_END - 1)                   # not lent to the day before the window's end
    end = autonomy.sleep_reserve(db, kit.W_END)
    assert (end["held"], end["released"]) == (0, "no_window")  # at its end, and no window within 24 h: released
    day_task(db, 3, now=kit.W_END)
    assert used(db, kit.W_END) == 4


def test_the_next_window_starts_with_its_places_kept(db, monkeypatch):
    ranked = reserve(db, monkeypatch, kids=(3,))
    kit.run_cycle(db, T0 + 60, until=lambda n: n == 1 and [kit.finish(db, t) for t, *_ in kit.tasks(db)])
    kit.knowledge(db, 7)
    ranked.extend(kit.ranking(7))
    for n, at in enumerate((T0 + 600, kit.W_END, kit.W_END + 6 * 3600.0, T0 + kit.DAY - 60)):
        try:
            day_task(db, n, now=at)                          # the day takes what it may, all day long
        except autonomy.BudgetRefused as exc:
            assert "sleep window" in str(exc)
    start = T0 + kit.DAY
    kept = autonomy.sleep_reserve(db, start)
    assert kept["window"]["start"] == start and kept["sleep_tasks"] == 1 and kept["held"] == 1
    assert CAP["tasks"] - used(db, start) == kept["held"]     # the next window opens with its places free
    out = cycle.advance(db, start)
    assert out["state"] == "running" and len(cycle.linked_tasks(db, out["cycle"])) == 1


def test_a_window_whose_cycle_never_opened_keeps_its_places_until_its_end(db, monkeypatch):
    reserve(db, monkeypatch)
    _weekly(db)
    for at in (T0, T0 + 60, kit.W_END - 1):                  # no cycle opened (no advance): the schedule's window
        out = autonomy.sleep_reserve(db, at)
        assert out["held"] == 2 and out["window"] == {"start": T0, "end": kit.W_END, "open": True}
    cycle.advance(db, kit.W_END + 60)                        # the window passed: recorded as missed
    assert cycle.history(db)[0]["state"] == "missed"
    assert autonomy.sleep_reserve(db, kit.W_END + 60)["released"] == "no_window"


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
