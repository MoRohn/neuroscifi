"""Sleep's wiring into the product (S1-B2): advance as the first step of the timer's pass, the `sleep` path of the
autonomy admission, `nsf start`'s sleep pass, the activities, and the twin run (sleep off changes nothing)."""
import itertools
import shutil
import uuid

import pytest

from neuroscifi import background, start_cli
from neuroscifi.instance import store
from neuroscifi.sleep import cycle
from neuroscifi.webcortex import autonomy, curiosity, scheduler, state
from sleep_testkit import T0, create, dump, noop, open_gate, rows, sleep_on, steps


@pytest.fixture
def db(tmp_path, monkeypatch):
    conn = create(tmp_path / "individual.sqlite")
    open_gate(monkeypatch)
    try:
        yield conn
    finally:
        conn.close()


def test_advance_is_the_first_step_of_the_timers_pass(db, monkeypatch):
    order = []
    monkeypatch.setattr(cycle, "advance", lambda db, now: order.append("advance") or {"action": "off"})
    real = state.get_config
    monkeypatch.setattr(state, "get_config", lambda db: order.append("web access") or real(db))
    report = scheduler.tick(db, T0, None, queue=True)
    assert order[:2] == ["advance", "web access"] and "sleep" not in report


def test_web_access_off_still_runs_a_cycle(db, monkeypatch):
    steps(monkeypatch, noop())
    sleep_on(db)
    state.set_config(db, {"enabled": False}, T0)
    report = scheduler.tick(db, T0 + 60, None, queue=True)
    assert report["skipped"][-1]["what"] == "everything"
    assert report["sleep"]["action"] == "worked" and report["sleep"]["state"] == "completed"
    assert rows(db) == 1


def test_the_timers_pass_survives_an_exception_in_advance(db, monkeypatch):
    def broken(db, now):
        raise RuntimeError("a private subject the log must not hold")
    monkeypatch.setattr(cycle, "advance", broken)
    state.set_config(db, {"enabled": True}, T0)
    report = scheduler.tick(db, T0, None, queue=True)
    assert {"what": "sleep", "reason": "failed: RuntimeError"} in report["skipped"]
    assert "sleep" not in report and not any(s["what"] == "everything" for s in report["skipped"])


def test_the_sleep_path_of_admission_is_the_idle_path_behind_the_days_allowance(db, monkeypatch):
    rows_ = [(3, "ostra basin area", "The Ostra basin covers 9,400 square kilometres of lowland.", 0.5)]
    ranked = [{"excluded": False, "kind": "stale", "mode": "fact_verification", "reason": "stale", "info_gain": g,
               "target": {"knowledge_id": k, "key": key, "statement": s}} for k, key, s, g in rows_]
    monkeypatch.setattr(curiosity, "rank", lambda db, now, limit=10: ranked)
    state.set_config(db, {"enabled": True}, T0)
    off = autonomy.admission(db, T0, path="sleep")
    assert off["chosen"] == [] and off["gate"] == autonomy.admission(db, T0, path="idle")["gate"]
    autonomy.enable(db, T0)
    idle, slept = autonomy.admission(db, T0, path="idle"), autonomy.admission(db, T0, path="sleep")
    assert slept["gate"] is None and slept["path"] == "sleep"
    assert {k: v for k, v in slept.items() if k != "path"} == {k: v for k, v in idle.items() if k != "path"}
    monkeypatch.setattr(autonomy, "_tasks_spent", lambda db, now: "the day's tasks are spent")
    spent = autonomy.admission(db, T0, path="sleep")
    assert spent["gate"] == "the day's tasks are spent" and spent["chosen"] == []


def test_the_activities_are_registered_with_their_kinds():
    assert background.ACTIVITIES["sleep.cycle"]["kind"] == "cognition"
    assert background.ACTIVITIES["sleep.close"]["kind"] == "maintenance"


def test_nsf_start_always_schedules_the_sleep_pass_every_15_minutes():
    ticks = start_cli._Ticks({"db": "/x/ind.sqlite", "services": []}, print, idle_on=lambda db: False)
    job = [j for j in ticks.jobs if j["argv"][0] == "sleep"]
    assert job == [job[0]] and job[0]["argv"] == ["sleep", "tick", "--db", "/x/ind.sqlite"]
    assert job[0]["every"] == start_cli.SLEEP_TICK == 900.0 and job[0]["when"] is None


# ---- the twin run ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("setting", ["none", "off"])
def test_with_sleep_off_an_individual_is_the_same_with_or_without_advance(tmp_path, monkeypatch, setting):
    """Two copies of one individual driven through the same timer passes, one with advance removed from the pass:
    every table of the two is the same, row for row."""
    first = tmp_path / "with.sqlite"
    db = create(first)
    state.set_config(db, {"enabled": True}, T0 - 7200)
    scheduler.monitor_add(db, "Zephyr compiler latest version", T0 - 7200, interval=3600.0, authorized_by="owner")
    if setting == "off":
        sleep_on(db, enabled=False, at=T0 - 7200)
    db.close()
    second = tmp_path / "without.sqlite"
    shutil.copyfile(first, second)
    real = cycle.advance
    seen = {}
    for path, advance in ((first, real), (second, lambda db, now: None)):
        ids = itertools.count(1)
        monkeypatch.setattr(uuid, "uuid4", lambda: uuid.UUID(int=next(ids)))
        monkeypatch.setattr(cycle, "advance", advance)
        conn = store.connect(path)
        try:
            for n in range(6):
                scheduler.tick(conn, T0 + n * 900.0, None, queue=True)
            seen[path.name] = dump(conn)
        finally:
            conn.close()
    assert seen["with.sqlite"]["web_tasks"], "the passes did some work to compare"
    assert seen["with.sqlite"] == seen["without.sqlite"]
    assert seen["with.sqlite"]["sleep_cycles"] == [] and seen["with.sqlite"]["sleep_steps"] == []
