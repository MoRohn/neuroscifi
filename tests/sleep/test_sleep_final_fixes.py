"""The three final reviews' findings on the lifecycle and phase C (VAL_ARCH 2-3, VAL_SEC N2-N4, VAL_CODE 3, 4, 8-11),
each reproduced on a scratch individual: a stored report entry the strict writer refuses, who may ask, the task
counts each intensity advertises, paid research, a cancel that fails, a re-check the crash left unlinked, items whose
task finished before a cancel, a pick that cannot be submitted, and the refusal a yielding cycle reports."""

import json

import pytest

from neuroscifi.instance import store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.sleep import admit, agenda, config, cycle, phases
from neuroscifi.webcortex import autonomy, orchestrator, state
from sleep_testkit import (
    BY,
    T0,
    create,
    finish,
    noop,
    open_gate,
    research_on,
    sleep_on,
    steps,
    tasks,
)
from test_sleep_race import Crash

MB = 1_000_000
ITEM = "sla_" + "b" * 32


@pytest.fixture
def db(tmp_path):
    conn = create(tmp_path / "i.sqlite")
    sleep_on(conn)
    yield conn
    conn.close()


def budgets(db):
    return [
        json.loads(b)
        for (b,) in db.execute(
            "SELECT budget FROM web_tasks ORDER BY created_at, rowid"
        )
    ]


def submitted_words(db, cycle_id):
    out = []
    for (result,) in db.execute(
        "SELECT result FROM sleep_steps WHERE cycle_id=? AND phase='discover' AND step LIKE 'submit.%'",
        (cycle_id,),
    ):
        out += [x.get("word") for x in json.loads(result).get("lines", [])]
    return out


def with_bad_entry(db, cycle_id):
    """The stored report with an entry the strict writer refuses now (free text an earlier build wrote)."""
    stored = cycle.get(db, cycle_id)["report"] | {
        "note": "Free text an earlier build wrote"
    }
    with store.write(db):
        db.execute(
            "UPDATE sleep_cycles SET report=? WHERE id=?",
            (json.dumps(stored), cycle_id),
        )


# ---- VAL_ARCH 2: a stored entry the strict writer refuses never stops a cycle ----------------------------------------


def test_a_stored_report_entry_the_strict_writer_refuses_never_stops_the_cycle_from_closing(
    db, monkeypatch
):
    """The entry is written while a step runs (as another process's write would be), so the next step boundary is the
    first to read it."""
    open_gate(monkeypatch)

    def meanwhile(ctx):
        with_bad_entry(ctx.db, ctx.cycle["id"])
        return {"n": 1}

    steps(monkeypatch, noop("reflect", "meanwhile", "safe", run=meanwhile), noop())
    out = cycle.advance(db, T0 + 60)
    assert out["state"] == "completed"
    assert "note" not in cycle.get(db, out["cycle"])["report"]


def test_a_submission_mark_is_written_over_a_stored_entry_the_strict_writer_refuses(
    db, monkeypatch
):
    open_gate(monkeypatch)
    cycle_id = cycle.start_now(db, T0, by=BY)["cycle"]
    with_bad_entry(db, cycle_id)
    with store.write(db):
        phases._mark(db, cycle_id, "", "submit", 1, ITEM)
    report = cycle.get(db, cycle_id)["report"]
    assert report["submissions"] == [["submit", 1, ITEM]] and "note" not in report


# ---- VAL_ARCH 3: no request is written that could never be applied ---------------------------------------------------


def test_a_request_by_a_name_the_report_cannot_store_is_refused_before_anything_is_written(
    db, monkeypatch
):
    open_gate(monkeypatch)
    cycle_id = cycle.start_now(db, T0, by=BY)["cycle"]
    with pytest.raises(ValueError, match="bad_by"):
        cycle.request(db, T0 + 10, "cancel", by="owner:pocket2")
    with pytest.raises(ValueError, match="bad_by"):
        cycle.start_now(db, T0 + 10, by="owner:pocket2")
    assert cycle.get(db, cycle_id)["request"] == ""
    callers = (
        "owner:console",
        "owner:cli",
        "owner:harness",
        "owner:test",
        cycle.SETTING_OFF_BY,
    )
    assert all(cycle._BY.fullmatch(by) for by in callers)
    assert (
        cycle.request(db, T0 + 20, "cancel", by="owner:console")["state"] == "cancelled"
    )
    assert cycle.get(db, cycle_id)["report"]["cancelled_by"] == "owner:console"


# ---- VAL_CODE 3: each intensity queues the task count it advertises -------------------------------------------------


@pytest.mark.parametrize("intensity", ["light", "standard", "deep"])
def test_a_cycle_queues_its_advertised_task_count_and_the_tasks_caps_fit_its_own(
    db, monkeypatch, intensity
):
    research_on(db, monkeypatch, kids=tuple(range(3, 17)))
    sleep_on(db, intensity=intensity)
    state.set_config(
        db, {"daily_autonomous": {"tasks": 20, "requests": 400, "bytes": 80 * MB}}, T0
    )
    out = cycle.advance(db, T0 + 60)
    cap = cycle.get(db, out["cycle"])["budget"]
    held = budgets(db)
    assert (
        len(held)
        == cap["tasks"]
        == config.budget(config.SleepConfig(intensity=intensity))["tasks"]
    )
    assert sum(b["max_bytes"] for b in held) <= cap["bytes"]
    assert sum(b["max_requests"] for b in held) <= cap["requests"]
    assert all(b["max_bytes"] > 0 and b["max_requests"] > 0 for b in held)


# ---- VAL_SEC N2 / VAL_CODE 8: paid research stays within the cycle's money -------------------------------------------


def paid(db, search=0.01):
    autonomy.set_policy(
        db,
        {"prices_usd": {"search": search}, "autonomous_daily": {"spend_usd": 10.0}},
        T0,
    )


@pytest.mark.parametrize("intensity", ["light", "standard"])
def test_a_cycle_with_no_money_queues_no_paid_task(db, monkeypatch, intensity):
    research_on(db, monkeypatch, kids=(3, 4, 5))
    sleep_on(db, intensity=intensity)
    paid(db)
    out = cycle.advance(db, T0 + 60)
    assert tasks(db) == []
    assert set(submitted_words(db, out["cycle"])) == {"cycle_budget_spent"}


def test_a_deep_cycle_queues_paid_tasks_only_within_its_money_cap(db, monkeypatch):
    research_on(db, monkeypatch, kids=(3, 4, 5))
    sleep_on(db, intensity="deep", money_cap=0.05)
    paid(db)
    out = cycle.advance(db, T0 + 60)
    (only,) = budgets(db)
    assert only["max_queries"] == 5 and only["max_queries"] * 0.01 <= 0.05
    assert cycle.committed(db, cycle.get(db, out["cycle"]))["money"] == 0.05
    assert "cycle_budget_spent" in submitted_words(db, out["cycle"])


def test_with_research_free_the_task_budget_names_no_money(db, monkeypatch):
    research_on(db, monkeypatch)
    cycle.advance(db, T0 + 60)
    assert budgets(db) and all(
        b["max_queries"] == 6 and b["max_pages"] == 8 for b in budgets(db)
    )


# ---- VAL_SEC N3: a cancel that fails at closing sets the task's stop flag ---------------------------------------------


def test_a_cancel_that_fails_sets_the_tasks_stop_flag(db, monkeypatch):
    research_on(db, monkeypatch)
    cycle.advance(db, T0 + 60)
    assert tasks(db)

    def fails(*args, **kwargs):
        raise ValueError("a usage the settlement cannot read")

    monkeypatch.setattr(orchestrator, "cancel", fails)
    assert cycle.request(db, T0 + 120, "cancel", by=BY)["state"] == "cancelled"
    flags = db.execute("SELECT cancel_requested FROM web_tasks").fetchall()
    assert flags and {f for (f,) in flags} == {1}


# ---- VAL_SEC N4: a re-check left unlinked by a crash is cancelled with its cycle --------------------------------------


def test_a_recheck_the_crash_left_unlinked_is_cancelled_with_its_cycle(db, monkeypatch):
    research_on(db, monkeypatch, kids=(3, 4, 7))
    state.set_config(db, {"idle_recheck": True}, T0)
    monkeypatch.setattr(
        phases,
        "_link_recheck",
        lambda ctx, item, task_id: (_ for _ in ()).throw(Crash()),
    )
    monkeypatch.setattr(cycle, "_holder", lambda: "first-process")
    with pytest.raises(Crash):
        cycle.advance(db, T0 + 60)
    ((first, status, origin, _),) = tasks(db)
    assert status == "queued" and origin.startswith("refresh:")
    assert (
        db.execute(
            "SELECT count(*) FROM sleep_agenda WHERE task_id=?", (first,)
        ).fetchone()[0]
        == 0
    )
    monkeypatch.setattr(cycle, "_holder", lambda: "second-process")
    out = cycle.request(db, T0 + 60 + cycle.LEASE_SECONDS + 1, "cancel", by=BY)
    assert out["state"] == "cancelled"
    assert tasks(db)[0][1] == "cancelled"


# ---- VAL_CODE 9: a cancel settles the items whose task already finished -----------------------------------------------


@pytest.mark.parametrize("readable", [True, False])
def test_a_cancel_settles_the_items_whose_task_already_finished(
    db, monkeypatch, readable
):
    research_on(db, monkeypatch)
    cycle.advance(db, T0 + 60)
    (t3, *_), (t4, *_) = tasks(db)
    finish(db, t3, consolidation={"contested": [3]})
    if not readable:
        with store.write(db):
            db.execute("UPDATE web_tasks SET result='[' WHERE id=?", (t3,))
    assert cycle.request(db, T0 + 120, "cancel", by=BY)["state"] == "cancelled"
    statuses = {i["ref"]: i["status"] for i in agenda.listing(db)}
    assert statuses == {
        "knowledge:3": "disputed" if readable else "deferred",
        "knowledge:4": "deferred",
    }
    assert "submitted" not in statuses.values()


# ---- VAL_CODE 10: a pick that cannot be submitted never blocks the rest ------------------------------------------------


def test_a_pick_refused_at_submit_is_skipped_and_the_next_one_queued(db, monkeypatch):
    research_on(db, monkeypatch, kids=(3, 4, 5))
    real = orchestrator.prepare

    def prepare(db, objective, now, **kwargs):
        if "basin 3 " in objective:
            raise ValidationError("refused for a reason that is not privacy")
        return real(db, objective, now, **kwargs)

    monkeypatch.setattr(orchestrator, "prepare", prepare)
    out = cycle.advance(db, T0 + 60)
    queued = {
        json.loads(d)["autonomy"]["knowledge_id"]
        for (d,) in db.execute(
            "SELECT detail FROM web_events WHERE kind='decision' AND task_id IS NOT NULL"
        )
    }
    assert queued == {4, 5}
    assert "knowledge:3" not in {i["ref"] for i in agenda.listing(db)}
    per_step = [
        json.loads(r).get("task")
        for (r,) in db.execute(
            "SELECT result FROM sleep_steps WHERE cycle_id=? AND step LIKE 'submit.%'",
            (out["cycle"],),
        )
    ]
    assert (
        len([t for t in per_step if t]) == len(tasks(db)) == 2
    )  # at most one task a step
    assert "refused_at_submit" in submitted_words(db, out["cycle"])


# ---- VAL_CODE 11: a yielding cycle reports the refusal true now --------------------------------------------------------


def test_a_yielding_cycle_reports_the_current_refusal_not_the_first(db, monkeypatch):
    open_gate(monkeypatch)
    steps(monkeypatch, noop())
    answer = {"word": "quiet"}
    monkeypatch.setattr(
        admit,
        "admit",
        lambda db, now, *, need, record=True: (
            None if need == "window" else answer["word"]
        ),
    )
    out = cycle.advance(db, T0 + 60)
    assert (
        out["state"] == "yielding"
        and cycle.get(db, out["cycle"])["report"]["yielding"] == "quiet"
    )
    answer["word"] = "owner_task"
    assert cycle.advance(db, T0 + 120)["reason"] == "owner_task"
    assert cycle.get(db, out["cycle"])["report"]["yielding"] == "owner_task"
