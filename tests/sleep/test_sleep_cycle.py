"""The sleep cycle's lifecycle (spec section 5 with section 16, package S1-B2): the moves, the slice, the step
engine, the lease, requests, budgets, closing and missed windows. Scratch individuals only; the background gate is
a fixed verdict."""
import json
import os
import sqlite3
import time

import pytest

from neuroscifi import background
from neuroscifi.instance import store
from neuroscifi.sleep import admit, config, cycle
from neuroscifi.webcortex import orchestrator, services, state
from sleep_testkit import BY, T0, W_END, create, dump, link_task, noop, open_gate, rows, sleep_on, steps

# Spec section 5, written out here rather than read from cycle.MOVES.
LEGAL = {(None, "running"), (None, "missed"), ("running", "paused"), ("paused", "running"), ("running", "yielding"),
         ("yielding", "running"), ("running", "closing"), ("paused", "closing"), ("yielding", "closing"),
         ("closing", "completed"), ("running", "cancelled"), ("paused", "cancelled"), ("yielding", "cancelled"),
         ("closing", "cancelled")}
STATES = ("running", "paused", "yielding", "closing", "completed", "cancelled", "missed")
OPEN = ("running", "paused", "yielding", "closing")
HOLDER = "test-holder"


@pytest.fixture
def db(tmp_path, monkeypatch):
    conn = create(tmp_path / "individual.sqlite")
    open_gate(monkeypatch)
    try:
        yield conn
    finally:
        conn.close()


def put(db, state_, *, id="slc_" + "1" * 32, holder=HOLDER, lease=None, **over):
    row = {"id": id, "opened_at": T0, "window_start": T0, "window_end": W_END, "trigger": "schedule",
           "state": state_, "intensity": "standard",
           "budget": json.dumps(config.budget(config.SleepConfig()) | {"duration_minutes": 90}),
           "holder": "" if state_ not in OPEN else holder,
           "lease_until": None if state_ not in OPEN or not holder else (lease or T0 + 600)}
    if state_ not in OPEN:
        row |= {"closed_at": T0 + 1, "close_reason": "missed" if state_ == "missed" else "work_done"}
    row |= over
    with store.write(db):
        db.execute(f"INSERT INTO sleep_cycles({','.join(row)}) VALUES({','.join('?' * len(row))})",
                   tuple(row.values()))
    return cycle.get(db, id)


# ---- the moves ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("frm", (None,) + STATES)
@pytest.mark.parametrize("to", STATES)
def test_every_move_is_legal_exactly_when_the_spec_lists_it(frm, to):
    assert cycle.legal(frm, to) == ((frm, to) in LEGAL)


@pytest.mark.parametrize("frm", STATES)
@pytest.mark.parametrize("to", STATES)
def test_move_makes_each_legal_move_and_refuses_every_other(db, frm, to):
    row = put(db, frm)
    if (frm, to) not in LEGAL:
        with pytest.raises(cycle.IllegalMove):
            cycle.move(db, row, to, T0 + 5, holder=HOLDER)
        assert cycle.get(db, row["id"])["state"] == frm
        return
    assert cycle.move(db, row, to, T0 + 5, holder=HOLDER, reason="wake" if to == "closing" else None)
    after = cycle.get(db, row["id"])
    assert after["state"] == to
    if to in ("completed", "cancelled"):
        assert after["closed_at"] == T0 + 5 and after["holder"] == "" and after["close_reason"]


def test_a_move_is_compare_and_set_on_the_state_read_and_on_the_holder(db):
    row = put(db, "running")
    assert cycle.move(db, row, "paused", T0, holder=HOLDER)
    assert not cycle.move(db, row, "yielding", T0, holder=HOLDER)        # the row is paused now, not running
    assert not cycle.move(db, cycle.get(db, row["id"]), "running", T0, holder="someone-else")
    assert cycle.get(db, row["id"])["state"] == "paused"


def test_a_step_is_validated_and_registered_once(monkeypatch):
    steps(monkeypatch)
    for bad in (dict(phase="dream"), dict(step="Bad Step"), dict(kind="magic"), dict(kind="probed"),
                dict(tries=0), dict(tries=True)):
        with pytest.raises(ValueError):
            noop(**bad)
    with pytest.raises(ValueError, match="bad_probe"):
        cycle.Step("reflect", "x", "pure", lambda ctx: {}, probe=lambda ctx: None)
    cycle.register(noop())
    with pytest.raises(ValueError, match="step_twice"):
        cycle.register(noop())
    cycle.register(noop(phase="close", step="extra", kind="own"))
    assert [s.step for s in cycle.CLOSING] == ["cancel_tasks", "defer_items", "spent", "extra"]
    assert [s.step for s in cycle.plan()] == ["count"]


# ---- off: one read, nothing written -----------------------------------------------------------------------------------

@pytest.mark.parametrize("setting", ["none", "off", "damaged"])
def test_with_sleep_off_advance_makes_one_read_and_writes_nothing(db, setting):
    if setting == "off":
        sleep_on(db, enabled=False)
    elif setting == "damaged":
        with store.write(db):
            db.execute("INSERT INTO meta(key, value) VALUES('sleep', '{not json')")
    before, statements = db.total_changes, []
    db.set_trace_callback(statements.append)
    try:
        assert cycle.advance(db, T0 + 60) == {"action": "off"}
    finally:
        db.set_trace_callback(None)
    assert len(statements) == 1 and statements[0].startswith("SELECT")
    assert db.total_changes == before and rows(db) == 0


# ---- a cycle from open to close ---------------------------------------------------------------------------------------

def test_a_cycle_opens_in_its_window_runs_its_steps_and_completes(db, monkeypatch):
    ran = []
    steps(monkeypatch, noop(run=lambda ctx: ran.append("count") or {"n": 1}),
          noop("consolidate", "note", "own", run=lambda ctx: ran.append("note") or {"n": 2}))
    sleep_on(db)
    assert cycle.advance(db, T0 - 60)["action"] == "no_window"
    out = cycle.advance(db, T0 + 60)
    assert out["action"] == "worked" and out["state"] == "completed" and out["reason"] == "work_done"
    assert ran == ["count", "note"]
    done = db.execute("SELECT phase||'.'||step, state, tries FROM sleep_steps ORDER BY rowid").fetchall()
    assert done == [("reflect.count", "done", 1), ("consolidate.note", "done", 1), ("close.cancel_tasks", "done", 1),
                    ("close.defer_items", "done", 1), ("close.spent", "done", 1)]
    row = cycle.history(db)[0]
    assert row["trigger"] == "schedule" and row["window_start"] == T0 and row["window_end"] == W_END
    assert row["holder"] == "" and row["lease_until"] is None and row["phase"] == ""
    assert row["budget"] == config.budget(config.SleepConfig()) | {"duration_minutes": 90}
    assert cycle.advance(db, T0 + 120)["action"] == "no_window"          # one cycle per window
    assert rows(db) == 1


def test_no_working_step_closes_with_work_done(db, monkeypatch):
    steps(monkeypatch)
    sleep_on(db)
    out = cycle.advance(db, T0 + 60)
    assert (out["state"], out["reason"]) == ("completed", "work_done")


def test_the_slice_releases_the_lease_when_it_returns(db, monkeypatch):
    steps(monkeypatch, noop(), noop("consolidate", "b"))
    monkeypatch.setattr(cycle, "_resident", lambda: cycle.RESIDENT_LIMIT + 1)
    sleep_on(db)
    out = cycle.advance(db, T0 + 60)
    assert out["reason"] == "resident_size" and len(out["steps"]) == 1
    row = cycle.current(db)
    assert row["state"] == "running" and row["holder"] == "" and row["lease_until"] is None


def test_a_slice_is_bounded_in_wall_time_and_the_next_one_goes_on(db, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(cycle, "_monotonic", lambda: clock[0])

    def slow(ctx):
        clock[0] += cycle.SLICE_SECONDS
        return {}
    steps(monkeypatch, noop(run=slow, local=False), noop("consolidate", "b", local=False, run=slow))
    sleep_on(db)
    first = cycle.advance(db, T0 + 60)
    assert first["reason"] == "slice_time" and [s["step"] for s in first["steps"]] == ["reflect.count"]
    second = cycle.advance(db, T0 + 200)
    assert [s["step"] for s in second["steps"]][0] == "consolidate.b"
    assert cycle.history(db)[0]["spent"]["seconds"] == pytest.approx(2 * cycle.SLICE_SECONDS)


# ---- the step engine ----------------------------------------------------------------------------------------------------

def test_a_pure_step_that_writes_fails_its_try_and_out_of_tries_closes_the_cycle(db, monkeypatch):
    def writes(ctx):
        ctx.db.execute("UPDATE meta SET value=value WHERE key='sleep'")
        return {}
    steps(monkeypatch, noop(run=writes, tries=2), noop("consolidate", "never"))
    sleep_on(db)
    out = cycle.advance(db, T0 + 60)
    assert [s["try"] for s in out["steps"]][:3] == ["retry", "retry", "failed"]
    assert (out["state"], out["reason"]) == ("completed", "step_failed")
    assert db.execute("SELECT state, reason, tries FROM sleep_steps WHERE step='count'").fetchone() == \
        ("failed", "out_of_tries", 2)
    assert db.execute("SELECT count(*) FROM sleep_steps WHERE step='never'").fetchone()[0] == 0


def test_an_own_step_commits_its_writes_with_its_done_row_and_rolls_them_back_with_a_failed_try(db, monkeypatch):
    tries = []

    def own(ctx):
        tries.append(1)
        ctx.db.execute("UPDATE sleep_cycles SET report=? WHERE id=?", ('{"marked":1}', ctx.cycle["id"]))
        if len(tries) == 1:
            raise RuntimeError("first try fails after its write")
        return {"marked": 1}
    steps(monkeypatch, noop("reflect", "mark", "own", run=own))
    monkeypatch.setattr(cycle, "_resident", lambda: cycle.RESIDENT_LIMIT + 1)
    sleep_on(db)
    out = cycle.advance(db, T0 + 60)
    assert out["steps"] == [{"step": "reflect.mark", "try": "retry"}]
    assert "marked" not in cycle.current(db)["report"]                     # the failed try's write rolled back
    assert db.execute("SELECT state, reason, tries FROM sleep_steps").fetchone() == ("started", "error", 1)
    cycle.advance(db, T0 + 70)
    assert db.execute("SELECT state, tries FROM sleep_steps WHERE step='mark'").fetchone() == ("done", 2)


def test_a_local_step_over_its_deadline_fails_the_try_and_a_probed_one_says_so(db, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(cycle, "_monotonic", lambda: clock[0])

    def slow(ctx):
        clock[0] += cycle.STEP_DEADLINE + 1
        return {}
    steps(monkeypatch, noop(run=slow, tries=1), noop("consolidate", "p", "probed", run=slow, probe=lambda c: None))
    monkeypatch.setattr(cycle, "SLICE_SECONDS", 10_000.0)
    sleep_on(db)
    out = cycle.advance(db, T0 + 60)
    assert (out["steps"], out["reason"]) == ([{"step": "reflect.count", "try": "deadline"}], "step_deadline")
    assert db.execute("SELECT state, reason FROM sleep_steps").fetchone() == ("started", "deadline")
    cycle.advance(db, T0 + 120)                                               # the next slice: out of tries
    found = dict(((s, (st, r)) for s, st, r in db.execute("SELECT step, state, reason FROM sleep_steps")))
    assert found["count"] == ("failed", "out_of_tries")
    assert db.execute("SELECT close_reason FROM sleep_cycles").fetchone()[0] == "step_failed"


def test_a_probed_step_over_its_deadline_is_done_and_says_over_deadline(db, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(cycle, "_monotonic", lambda: clock[0])

    def slow(ctx):
        clock[0] += cycle.STEP_DEADLINE + 1
        return {"made": 1}
    steps(monkeypatch, noop("consolidate", "p", "probed", run=slow, probe=lambda c: None))
    monkeypatch.setattr(cycle, "SLICE_SECONDS", 10_000.0)
    sleep_on(db)
    cycle.advance(db, T0 + 60)
    assert db.execute("SELECT state, reason, result FROM sleep_steps WHERE step='p'").fetchone() == \
        ("done", "over_deadline", '{"made":1}')


def test_a_step_result_must_be_an_object_safe_for_a_forget(db, monkeypatch):
    steps(monkeypatch, noop(run=lambda ctx: ["a list"], tries=1))
    sleep_on(db)
    assert cycle.advance(db, T0 + 60)["reason"] == "step_failed"
    assert db.execute("SELECT reason FROM sleep_steps WHERE step='count'").fetchone()[0] == "out_of_tries"
    with pytest.raises(ValueError, match="embedded_ref"):
        cycle._dumps({"note": "submitted task:abc"})


def test_a_pure_step_runs_under_a_read_snapshot_that_never_holds_the_write_lock(db, tmp_path, monkeypatch):
    """16.17 item 1: while a pure step runs, another connection takes the write lock at once (no busy wait)."""
    seen = {}

    def reads(ctx):
        other = sqlite3.connect(tmp_path / "individual.sqlite", timeout=0, isolation_level=None)
        try:
            other.execute("BEGIN IMMEDIATE")                                  # would be SQLITE_BUSY under a write
            other.execute("UPDATE meta SET value=value WHERE key='sleep'")
            other.execute("COMMIT")
        finally:
            other.close()
        seen["in_transaction"] = ctx.db.in_transaction
        return {"n": 1}
    steps(monkeypatch, noop(run=reads))
    sleep_on(db)
    out = cycle.advance(db, T0 + 60)
    assert out["steps"][0] == {"step": "reflect.count", "try": "done"} and seen == {"in_transaction": True}
    assert db.execute("SELECT state, result FROM sleep_steps").fetchone() == ("done", '{"n":1}')


def test_an_own_step_is_interrupted_at_its_deadline_rolls_back_and_ends_the_slice(db, monkeypatch):
    """16.17 item 1: an own step holds the write lock, so a long statement is interrupted at STEP_DEADLINE; the try
    records `deadline`, its write is rolled back, it is not tried again in the same slice, and the progress handler
    is removed afterwards."""
    monkeypatch.setattr(cycle, "STEP_DEADLINE", 0.2)

    def long(ctx):
        ctx.db.execute("UPDATE sleep_cycles SET report=? WHERE id=?", ('{"marked":1}', ctx.cycle["id"]))
        ctx.db.execute("WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n LIMIT 100000000) "
                       "SELECT count(*) FROM n")                          # seconds, uninterrupted
        return {}
    steps(monkeypatch, noop(run=long, kind="own"), noop("consolidate", "b"))
    sleep_on(db)
    began = time.monotonic()
    out = cycle.advance(db, T0 + 60)
    assert time.monotonic() - began < 5
    assert (out["steps"], out["reason"]) == ([{"step": "reflect.count", "try": "deadline"}], "step_deadline")
    assert db.execute("SELECT state, reason, tries FROM sleep_steps").fetchone() == ("started", "deadline", 1)
    assert "marked" not in cycle.current(db)["report"] and cycle.current(db)["holder"] == ""
    monkeypatch.setattr(cycle, "_monotonic", lambda: 1e12)                     # a handler left behind would fire
    assert db.execute("WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n LIMIT 100000) "
                      "SELECT count(*) FROM n").fetchone() == (100000,)


def test_the_slice_bound_is_read_before_every_try(db, monkeypatch):
    """16.17 item 1: time spent at a boundary (here applying a request) counts before the next try starts."""
    _open_and_stop(db, monkeypatch)
    clock = [0.0]
    monkeypatch.setattr(cycle, "_monotonic", lambda: clock[0])
    real = cycle._apply_request

    def slow_request(*args, **kwargs):
        clock[0] += cycle.SLICE_SECONDS
        return real(*args, **kwargs)
    monkeypatch.setattr(cycle, "_apply_request", slow_request)
    with store.write(db):
        cycle.write_request(db, T0 + 61, "resume", by=BY)
    out = cycle.advance(db, T0 + 62)
    assert (out["reason"], out["steps"]) == ("slice_time", [])


def test_strings_in_results_spent_and_reports_are_fixed_words_or_references(db, monkeypatch):
    """16.15 item 3: the reviewer's probe text is refused with a fixed word; numbers, booleans and null pass."""
    probe = {"subject": "Is my divorce lawyer cheating me? see knowledge 12"}
    with pytest.raises(ValueError, match="free_text"):
        cycle._dumps(probe)
    with pytest.raises(ValueError, match="free_text"):
        cycle._dumps({"Subject Line": 1})                                     # keys too
    assert cycle._dumps({"n": 1, "money": 0.5, "exceeded": True, "stop": None, "word": "work_done",
                         "phase": "close", "ref": "knowledge:12", "item": "sla_" + "a" * 32}) == \
        '{"exceeded":true,"item":"sla_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","money":0.5,"n":1,"phase":"close",' \
        '"ref":"knowledge:12","stop":null,"word":"work_done"}'
    steps(monkeypatch, noop(run=lambda ctx: dict(probe), tries=1))
    sleep_on(db)
    assert cycle.advance(db, T0 + 60)["reason"] == "step_failed"
    assert "divorce" not in json.dumps(dump(db))


def test_the_lease_is_released_on_keyboard_interrupt_and_a_failing_release_never_hides_the_error(db, monkeypatch):
    def interrupted(ctx):
        raise KeyboardInterrupt
    steps(monkeypatch, noop(run=interrupted, kind="own"))
    sleep_on(db)
    with pytest.raises(KeyboardInterrupt):
        cycle.advance(db, T0 + 60)
    row = cycle.current(db)
    assert row["holder"] == "" and row["lease_until"] is None and not db.in_transaction

    def broken(*args):
        raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(cycle, "_release", broken)
    with pytest.raises(KeyboardInterrupt):                                    # not the release's OperationalError
        cycle.advance(db, T0 + 120)


# ---- the lease --------------------------------------------------------------------------------------------------------

def test_a_live_holder_keeps_the_cycle_and_an_expired_or_dead_one_is_taken_over(db, monkeypatch):
    steps(monkeypatch, noop())
    sleep_on(db)
    live = f"{services.host_digest()}:{os.getpid()}:1:0"                  # this process: alive
    row = put(db, "running", holder=live, lease=T0 + 600)
    out = cycle.advance(db, T0 + 60)
    assert out["action"] == "busy" and cycle.get(db, row["id"])["holder"] == live
    out = cycle.advance(db, T0 + 601)                                      # the lease expired: taken over
    assert out["action"] == "worked" and out["state"] == "completed"
    dead = f"{services.host_digest()}:999999999:1:0"
    other = put(db, "running", id="slc_" + "2" * 32, holder=dead, lease=T0 + 7000, window_start=T0 + 86400,
                window_end=W_END + 86400, opened_at=T0 + 86400)
    out = cycle.advance(db, T0 + 86400 + 60)
    assert out["cycle"] == other["id"] and out["action"] == "worked"


def test_a_slice_whose_lease_was_taken_ends_without_writing(db, monkeypatch):
    def thief(ctx):
        with store.write(ctx.db):
            ctx.db.execute("UPDATE sleep_cycles SET holder='thief', lease_until=? WHERE id=?",
                           (T0 + 9999, ctx.cycle["id"]))
        return {}
    steps(monkeypatch, noop("reflect", "steal", "safe", run=thief), noop("consolidate", "after"))
    sleep_on(db)
    out = cycle.advance(db, T0 + 60)
    assert out["action"] == "lost"
    assert db.execute("SELECT count(*) FROM sleep_steps WHERE step='after'").fetchone()[0] == 0
    assert db.execute("SELECT state FROM sleep_steps WHERE step='steal'").fetchone()[0] == "started"
    assert cycle.current(db)["holder"] == "thief"


def test_a_window_that_passed_under_a_stopped_slices_lease_closes_as_interrupted(db, monkeypatch):
    steps(monkeypatch, noop())
    sleep_on(db)
    put(db, "running", holder=f"{services.host_digest()}:999999999:1:0", lease=T0 + 600)
    out = cycle.advance(db, W_END + 60)
    assert (out["state"], out["reason"]) == ("completed", "interrupted")


# ---- requests -----------------------------------------------------------------------------------------------------------

def _open_and_stop(db, monkeypatch, *work):
    steps(monkeypatch, *(work or (noop(), noop("consolidate", "b"))))
    monkeypatch.setattr(cycle, "_resident", lambda: cycle.RESIDENT_LIMIT + 1)
    sleep_on(db)
    out = cycle.advance(db, T0 + 60)
    monkeypatch.setattr(cycle, "_resident", lambda: 0)
    return out["cycle"]


def test_requests_with_no_live_holder_apply_at_once(db, monkeypatch):
    cid = _open_and_stop(db, monkeypatch)
    assert cycle.request(db, T0 + 61, "pause", by=BY) == {"cycle": cid, "applied": True, "state": "paused",
                                                          "reason": None}
    assert cycle.request(db, T0 + 62, "pause", by=BY)["state"] == "paused"   # cleared: nothing to do
    assert cycle.request(db, T0 + 63, "resume", by=BY)["state"] == "running"
    assert cycle.request(db, T0 + 64, "resume", by=BY)["applied"]           # a resume of a running cycle: cleared
    assert cycle.current(db)["request"] == ""
    out = cycle.request(db, T0 + 65, "wake", by=BY)
    assert out["state"] == "closing" and cycle.current(db)["report"]["closing"] == "wake"
    assert cycle.advance(db, T0 + 66)["reason"] == "wake"


def test_a_resume_that_admit_refuses_waits_and_a_pause_of_a_yielding_cycle_waits(db, monkeypatch):
    cid = _open_and_stop(db, monkeypatch)
    cycle.request(db, T0 + 61, "pause", by=BY)
    store.set_config(db, {"quiet": True}, T0 + 62)
    out = cycle.request(db, T0 + 63, "resume", by=BY)
    assert out == {"cycle": cid, "applied": False, "state": "paused", "reason": "quiet"}
    assert cycle.current(db)["request"] == "resume"                          # kept until it can apply
    store.set_config(db, {"quiet": False}, T0 + 64)
    assert cycle.advance(db, T0 + 65)["steps"]                                # the slice applied it, then worked
    cid2 = cycle.history(db)[0]["id"]
    assert cid2 == cid


def test_a_pause_of_a_yielding_cycle_applies_when_it_runs_again(db, monkeypatch):
    _open_and_stop(db, monkeypatch, noop(), noop("consolidate", "b"), noop("discover", "c"))
    store.set_config(db, {"quiet": True}, T0 + 61)
    assert cycle.advance(db, T0 + 62)["state"] == "yielding"
    assert cycle.request(db, T0 + 63, "pause", by=BY)["applied"] is False
    assert cycle.current(db)["request"] == "pause"
    store.set_config(db, {"quiet": False}, T0 + 64)
    out = cycle.advance(db, T0 + 65)
    assert out["state"] == "paused" and cycle.current(db)["request"] == ""


def test_cancel_requests_the_cancel_of_unfinished_linked_tasks_and_runs_no_other_closing_step(db, monkeypatch):
    cid = _open_and_stop(db, monkeypatch)
    state.set_config(db, {"enabled": True}, T0)
    task = orchestrator.submit(db, "What is the area of the Ostra basin?", T0 + 61, mode="quick_lookup",
                               origin="curiosity")["id"]
    link_task(db, cid, task)
    out = cycle.request(db, T0 + 62, "cancel", by=BY)
    assert out["state"] == "cancelled" and out["applied"]
    row = cycle.history(db)[0]
    assert row["close_reason"] == "cancelled" and row["holder"] == "" and row["spent"]["tasks"] == 1
    assert db.execute("SELECT status FROM web_tasks WHERE id=?", (task,)).fetchone()[0] == "cancelled"
    assert db.execute("SELECT count(*) FROM sleep_steps WHERE phase='close'").fetchone()[0] == 0


def test_a_request_needs_an_open_cycle_and_a_known_word(db):
    assert cycle.request(db, T0, "pause", by=BY)["reason"] == "no_cycle"
    with pytest.raises(ValueError):
        with store.write(db):
            cycle.write_request(db, T0, "sleepwalk", by=BY)
    with pytest.raises(RuntimeError):
        cycle.write_request(db, T0, "pause", by=BY)
    with pytest.raises(ValueError, match="bad_by"):
        cycle.start_now(db, T0, by="Owner With Spaces")


def test_a_request_written_while_a_request_is_applied_is_never_overwritten(db, monkeypatch):
    """The clearing of a request is compare-and-set on the request it read: one written in between stays."""
    cid = _open_and_stop(db, monkeypatch)
    row = cycle.current(db)
    with store.write(db):
        cycle.write_request(db, T0 + 61, "resume", by=BY)                     # read by a slice ...
    seen = cycle.get(db, cid)
    with store.write(db):
        cycle.write_request(db, T0 + 62, "wake", by=BY)                       # ... then the owner wakes it
    holder = "me"
    with store.write(db):
        db.execute("UPDATE sleep_cycles SET holder=?, lease_until=? WHERE id=?", (holder, T0 + 600, cid))
    seen["holder"] = holder
    cycle._apply_request(db, seen, holder, T0 + 63)                           # the resume: a no-op to clear
    after = cycle.get(db, cid)
    assert after["request"] == "wake" and row["state"] == "running"


def test_a_pending_cancel_is_never_replaced_by_a_later_request(db, monkeypatch):
    """16.15 item 2, the reviewer's sequence: sleep turned off while a slice holds the cycle, then pause, resume and
    wake; the cancel stays pending and is what applies."""
    cid = _open_and_stop(db, monkeypatch)
    live = f"{services.host_digest()}:{os.getpid()}:1:0"
    with store.write(db):
        db.execute("UPDATE sleep_cycles SET holder=?, lease_until=? WHERE id=?", (live, T0 + 600, cid))
    cycle.save_settings(db, config.SleepConfig(enabled=False, timezone="UTC"), T0 + 70, by=BY)
    for at, word in ((T0 + 71, "pause"), (T0 + 72, "resume"), (T0 + 73, "wake")):
        out = cycle.request(db, at, word, by=BY)
        assert (out["applied"], out["reason"]) == (False, "cancel_pending")
        assert (cycle.get(db, cid)["request"], cycle.get(db, cid)["request_by"]) == ("cancel", BY)
    assert cycle.advance(db, T0 + 700)["state"] == "cancelled"


@pytest.mark.parametrize("setting", ["off", "damaged"])
def test_a_setting_that_reads_off_or_damaged_at_a_step_boundary_cancels_the_cycle(db, monkeypatch, setting):
    """16.15 item 2: written without the cancel (another writer, a damaged row), the setting still stops the cycle
    at the slice's first boundary."""
    cid = _open_and_stop(db, monkeypatch)
    with store.write(db):
        if setting == "off":
            config.write_row(db, config.SleepConfig(enabled=False, timezone="UTC"), T0 + 70, by=BY)
        else:
            db.execute("UPDATE meta SET value='{not json' WHERE key=?", (config.META_KEY,))
    out = cycle.advance(db, T0 + 80)
    assert (out["state"], out["steps"]) == ("cancelled", [])
    row = cycle.get(db, cid)
    assert (row["close_reason"], row["report"]["cancelled_by"]) == ("cancelled", cycle.SETTING_OFF_BY)
    assert cycle.advance(db, T0 + 90) == {"action": "off"}


def test_cancel_defers_the_cycles_open_agenda_items_and_runs_nothing_else_of_closing(db, monkeypatch):
    """16.14 item 5."""
    cid = _open_and_stop(db, monkeypatch)
    link_task(db, cid, None, item="sla_" + "b" * 32, status="intent")
    out = cycle.request(db, T0 + 62, "cancel", by=BY)
    assert out["state"] == "cancelled" and cycle.get(db, cid)["report"]["cancelled_by"] == BY
    assert db.execute("SELECT status, updated_at FROM sleep_agenda").fetchone() == ("deferred", T0 + 62)
    assert db.execute("SELECT count(*) FROM sleep_steps WHERE phase='close'").fetchone()[0] == 0


# ---- turning sleep off, starting now ----------------------------------------------------------------------------------

def test_turning_sleep_off_cancels_the_open_cycle_in_the_same_transaction(db, monkeypatch):
    cid = _open_and_stop(db, monkeypatch)
    out = cycle.save_settings(db, config.SleepConfig(enabled=False, timezone="UTC"), T0 + 70, by=BY)
    assert out["cancel"]["state"] == "cancelled" and not out["loaded"].config.enabled
    assert cycle.get(db, cid)["close_reason"] == "cancelled"
    assert cycle.advance(db, T0 + 80) == {"action": "off"}


def test_turning_sleep_off_while_a_slice_holds_the_cycle_leaves_the_cancel_for_that_slice(db, monkeypatch):
    cid = _open_and_stop(db, monkeypatch)
    live = f"{services.host_digest()}:{os.getpid()}:1:0"
    with store.write(db):
        db.execute("UPDATE sleep_cycles SET holder=?, lease_until=? WHERE id=?", (live, T0 + 600, cid))
    out = cycle.save_settings(db, config.SleepConfig(enabled=False, timezone="UTC"), T0 + 70, by=BY)
    assert out["cancel"]["applied"] is False and out["cancel"]["reason"] == "slice_running"
    assert cycle.get(db, cid)["request"] == "cancel"
    assert cycle.advance(db, T0 + 700)["state"] == "cancelled"               # the lease expired: applied


def test_turning_sleep_off_with_no_cycle_open_writes_only_the_setting(db):
    sleep_on(db)
    out = cycle.save_settings(db, config.SleepConfig(enabled=False), T0, by=BY)
    assert out["cancel"] is None and rows(db) == 0


def test_sleep_now_opens_a_manual_cycle_for_the_duration_cap(db, monkeypatch):
    steps(monkeypatch, noop())
    sleep_on(db, duration_minutes=20)
    out = cycle.start_now(db, T0 - 4 * 3600, by=BY)                          # outside every window
    row = cycle.get(db, out["cycle"])
    assert row["trigger"] == "manual" and row["window_end"] - row["window_start"] == 20 * 60
    assert row["holder"] == "" and row["report"] == {"opened_by": BY}
    assert cycle.start_now(db, T0 - 4 * 3600 + 1, by=BY) == {"action": "taken", "reason": "cycle_open"}
    assert cycle.advance(db, T0 - 4 * 3600 + 2)["state"] == "completed"
    sleep_on(db, enabled=False, at=T0 - 3600)
    assert cycle.start_now(db, T0 - 3500, by=BY) == {"action": "refused", "reason": "sleep_off"}


# ---- closing ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("when, reason", [(W_END, "window_end"), (W_END + 3600, "window_end")])
def test_window_end_closes_the_cycle(db, monkeypatch, when, reason):
    """Worked near its end (a boundary within CLEAN_GAP of it, as the 15-minute schedulers give): a clean close,
    however late the slice that closes it comes."""
    _open_and_stop(db, monkeypatch)
    end = cycle.ends(cycle.current(db))                                       # its duration cap, before W_END
    monkeypatch.setattr(admit, "admit", lambda *a, **k: "pressure")
    assert cycle.advance(db, end - 900)["state"] == "yielding"                # the last boundary before the end
    out = cycle.advance(db, when)
    assert (out["state"], out["reason"]) == ("completed", reason)


@pytest.mark.parametrize("released", [True, False])
def test_a_cycle_not_worked_near_its_end_closes_interrupted_whether_or_not_its_lease_was_released(
        db, monkeypatch, released):
    """16.12 item 9: the slice before the end stopped cleanly (lease released) or died holding it; either way a
    cycle last seen more than CLEAN_GAP before its end was cut, and says so."""
    cid = _open_and_stop(db, monkeypatch)                                     # last boundary: T0 + 60
    if not released:
        with store.write(db):
            db.execute("UPDATE sleep_cycles SET holder=?, lease_until=? WHERE id=?",
                       (f"{services.host_digest()}:999999999:1:0", T0 + 660, cid))
    out = cycle.advance(db, W_END + 60)
    assert (out["state"], out["reason"]) == ("completed", "interrupted")
    assert cycle.get(db, cid)["close_reason"] == "interrupted"


def test_a_command_taking_over_a_dead_slice_after_the_end_keeps_the_interruption(db, monkeypatch):
    """apply_now takes a dead holder's lease and releases it; that release must not make the cut look clean."""
    cid = _open_and_stop(db, monkeypatch)
    end = cycle.ends(cycle.current(db))
    monkeypatch.setattr(admit, "admit", lambda *a, **k: "pressure")
    assert cycle.advance(db, end - 600)["state"] == "yielding"               # seen near the end ...
    with store.write(db):                                                     # ... then a slice died holding it
        db.execute("UPDATE sleep_cycles SET holder=?, lease_until=? WHERE id=?",
                   (f"{services.host_digest()}:999999999:1:0", end + 1, cid))
    assert cycle.request(db, end + 30, "pause", by=BY)["state"] == "yielding"  # the command took it over, released
    assert cycle.get(db, cid)["report"]["taken_over_at"] == end + 30 and cycle.get(db, cid)["holder"] == ""
    out = cycle.advance(db, end + 60)
    assert (out["state"], out["reason"]) == ("completed", "interrupted")


def test_a_pause_ends_at_window_end(db, monkeypatch):
    _open_and_stop(db, monkeypatch)
    cycle.request(db, T0 + 61, "pause", by=BY)
    assert cycle.advance(db, T0 + 600)["state"] == "paused"
    assert db.execute("SELECT count(*) FROM sleep_steps").fetchone()[0] == 1        # a paused cycle does nothing
    end = cycle.ends(cycle.current(db))
    assert cycle.advance(db, end - 900)["state"] == "paused"                          # still seen near its end
    out = cycle.advance(db, W_END)
    assert (out["state"], out["reason"]) == ("completed", "pause_ended")


def test_closing_completes_under_quiet(db, monkeypatch):
    _open_and_stop(db, monkeypatch)
    store.set_config(db, {"quiet": True}, T0 + 61)
    assert background.allowed(db, "sleep.cycle") == (False, background.QUIET_REASON)
    assert background.allowed(db, "sleep.close") == (True, None)
    out = cycle.advance(db, T0 + 62)
    assert (out["state"], out["reason"]) == ("yielding", "quiet")              # quiet holds the work ...
    cycle.request(db, T0 + 63, "wake", by=BY)
    out = cycle.advance(db, T0 + 64)
    assert (out["state"], out["reason"]) == ("completed", "wake")              # ... and not the closing


def test_closing_completes_when_admission_refuses_everything(db, monkeypatch):
    _open_and_stop(db, monkeypatch)
    monkeypatch.setattr(admit, "admit", lambda *a, **k: "pressure")
    assert cycle.advance(db, T0 + 120)["state"] == "yielding"
    assert cycle.advance(db, cycle.ends(cycle.current(db)) - 900)["state"] == "yielding"
    out = cycle.advance(db, W_END + 1)
    assert (out["state"], out["reason"]) == ("completed", "window_end")
    assert db.execute("SELECT count(*) FROM sleep_steps WHERE phase='close' AND state='done'").fetchone()[0] == 3


def test_a_closing_step_out_of_tries_does_not_stop_closing(db, monkeypatch):
    cid = _open_and_stop(db, monkeypatch)
    monkeypatch.setattr(cycle, "CLOSING", [cycle.Step("close", "breaks", "own", lambda ctx: 1 / 0, tries=1),
                                           *cycle.CLOSING])
    cycle.request(db, T0 + 61, "wake", by=BY)
    out = cycle.advance(db, T0 + 62)
    assert out["state"] == "completed" and cycle.get(db, cid)["close_reason"] == "wake"
    assert db.execute("SELECT state FROM sleep_steps WHERE step='breaks'").fetchone()[0] == "failed"


def test_closing_defers_the_cycles_unfinished_agenda_items_and_totals_its_spending(db, monkeypatch):
    cid = _open_and_stop(db, monkeypatch)
    state.set_config(db, {"enabled": True}, T0)
    task = orchestrator.submit(db, "What is the area of the Ostra basin?", T0 + 61, mode="quick_lookup",
                               origin="curiosity")["id"]
    with store.write(db):
        db.execute("UPDATE web_tasks SET usage=? WHERE id=?", (json.dumps({"requests": 7, "bytes": 5000}), task))
    link_task(db, cid, task)
    link_task(db, cid, None, item="sla_" + "b" * 32, status="intent")
    cycle.request(db, T0 + 62, "wake", by=BY)
    cycle.advance(db, T0 + 63)
    assert sorted(r[0] for r in db.execute("SELECT status FROM sleep_agenda")) == ["deferred", "deferred"]
    assert db.execute("SELECT status FROM web_tasks WHERE id=?", (task,)).fetchone()[0] == "cancelled"
    spent = cycle.get(db, cid)["spent"]
    assert (spent["tasks"], spent["requests"], spent["bytes"], spent["model_calls"]) == (1, 7, 5000, 0)
    result = json.loads(db.execute("SELECT result FROM sleep_steps WHERE step='cancel_tasks'").fetchone()[0])
    assert result == {"tasks": [f"task:{task}"]}


# ---- budgets ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("usage", [{"requests": 400}, {"bytes": 40_000_000}, {"prefetch_unused_requests": 400}])
def test_a_spent_budget_ends_the_work(db, monkeypatch, usage):
    cid = _open_and_stop(db, monkeypatch)
    state.set_config(db, {"enabled": True}, T0)
    task = orchestrator.submit(db, "What is the area of the Ostra basin?", T0 + 61, mode="quick_lookup",
                               origin="curiosity")["id"]
    with store.write(db):
        db.execute("UPDATE web_tasks SET usage=? WHERE id=?", (json.dumps(usage), task))
    link_task(db, cid, task)
    out = cycle.advance(db, T0 + 62)
    assert (out["state"], out["reason"]) == ("completed", "budget_spent")
    assert [s["step"] for s in out["steps"]] == ["close.cancel_tasks", "close.defer_items", "close.spent"]


def test_minutes_of_work_spent_end_the_work(db, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(cycle, "_monotonic", lambda: clock[0])

    def long(ctx):
        clock[0] += 30 * 60
        return {}
    steps(monkeypatch, noop(run=long, local=False), noop("consolidate", "b", run=long, local=False))
    monkeypatch.setattr(cycle, "SLICE_SECONDS", 10 ** 6)
    sleep_on(db, intensity="light", duration_minutes=100)                     # 30 minutes of work, 100 at most
    out = cycle.advance(db, T0 + 60)
    assert (out["state"], out["reason"]) == ("completed", "budget_spent")
    assert [s["step"] for s in out["steps"]][0] == "reflect.count" and "consolidate.b" not in \
        [s["step"] for s in out["steps"]]


def test_the_duration_cap_ends_the_work(db, monkeypatch):
    steps(monkeypatch, noop(), noop("consolidate", "b"))
    monkeypatch.setattr(cycle, "_resident", lambda: cycle.RESIDENT_LIMIT + 1)
    sleep_on(db, duration_minutes=5)
    cid = cycle.advance(db, T0 + 60)["cycle"]
    assert cycle.ends(cycle.get(db, cid)) == T0 + 60 + 300
    monkeypatch.setattr(cycle, "_resident", lambda: 0)
    out = cycle.advance(db, T0 + 60 + 300)
    assert (out["state"], out["reason"]) == ("completed", "duration_cap")


def test_over_and_left_read_each_budget():
    budget = config.budget(config.SleepConfig())
    zero = {k: 0 for k in cycle.SPENT_KEYS}
    assert not cycle.over(budget, zero)
    assert cycle.over(budget, zero | {"seconds": 90 * 60})
    assert not cycle.over(budget, zero | {"tasks": 8}) and cycle.over(budget, zero | {"tasks": 9})
    assert cycle.over(budget, zero | {"model_calls": 1}) and cycle.over(budget, zero | {"money": 0.01})
    left = cycle.left({"budget": budget, "spent": zero | {"seconds": 60.0, "requests": 500}})
    assert left["seconds"] == 89 * 60 and left["requests"] == 0 and left["tasks"] == 8


# ---- missed windows ---------------------------------------------------------------------------------------------------------

def test_missed_windows_are_recorded_only_while_on_at_most_seven_one_row_each(db, monkeypatch):
    steps(monkeypatch)
    sleep_on(db, at=T0 - 20 * 86400)
    out = cycle.advance(db, T0 - 60)
    assert out["action"] == "no_window" and out["missed"] == 7
    missed = cycle.history(db)
    assert [r["window_start"] for r in missed] == [T0 - d * 86400 for d in range(1, 8)]
    for r in missed:
        assert (r["state"], r["close_reason"], r["phase"], r["report"], r["spent"]) == \
            ("missed", "missed", "", {}, {})
        assert r["opened_at"] == r["closed_at"] == T0 - 60 and r["holder"] == ""
        assert r["intensity"] == "standard" and r["budget"]["minutes"] == 90
    assert cycle.advance(db, T0 - 30)["missed"] == 0 and rows(db) == 7       # one row per window
    other = store.connect(db.execute("PRAGMA database_list").fetchone()[2])
    try:
        assert cycle._record_missed(other, config.load(other).config, config.load(other), T0 - 10) == 0
    finally:
        other.close()


def test_no_missed_window_is_recorded_while_off_or_before_sleep_was_turned_on(db, monkeypatch):
    steps(monkeypatch)
    sleep_on(db, at=T0 - 20 * 86400, enabled=False)
    assert cycle.advance(db, T0 - 60) == {"action": "off"} and rows(db) == 0
    sleep_on(db, at=T0 - 2 * 86400 - 3600 * 9)                               # on again two days ago, before 08:00
    out = cycle.advance(db, T0 - 60)
    assert out["missed"] == 2 and rows(db) == 2


def test_a_window_refused_from_start_to_end_is_recorded_missed_once_it_ends(db, monkeypatch):
    steps(monkeypatch)
    sleep_on(db)
    store.set_config(db, {"quiet": True}, T0)
    assert cycle.advance(db, T0 + 60) | {"steps": []} == {"action": "refused", "cycle": None, "state": None,
                                                          "reason": "quiet", "steps": [], "missed": 0}
    out = cycle.advance(db, W_END + 60)
    assert out["missed"] == 1 and cycle.history(db)[0]["state"] == "missed"



# ---- a clock that steps back -------------------------------------------------------------------------------------------

def test_a_clock_that_stepped_back_never_writes_an_end_before_its_start(db, monkeypatch):
    def broken(ctx):
        raise RuntimeError("fails")
    cid = _open_and_stop(db, monkeypatch, noop(run=broken, tries=1), noop("consolidate", "b"))   # opened at T0 + 60
    state_, started = db.execute("SELECT state, started_at FROM sleep_steps").fetchone()
    assert state_ == "started" and started == pytest.approx(T0 + 60, abs=1)
    back = T0 + 10
    assert cycle.request(db, back, "pause", by=BY)["state"] == "paused"
    cycle.request(db, back, "resume", by=BY)
    with store.write(db):
        cycle.write_request(db, back, "wake", by=BY)
    assert cycle.get(db, cid)["request_at"] == T0 + 60                        # never before the opening
    cycle.request(db, back, "resume", by=BY)                                   # (a no-op: cleared)
    out = cycle.advance(db, back)
    assert out["state"] == "completed" and out["reason"] == "step_failed"
    assert cycle.get(db, cid)["closed_at"] == T0 + 60
    assert db.execute("SELECT state, finished_at FROM sleep_steps WHERE step='count'").fetchone() == \
        ("failed", started)                                                    # ends at its start, not before
