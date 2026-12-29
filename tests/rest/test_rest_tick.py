"""rest/run.py: Rest starts at the pace of its real caller, and a period's life: one holder, renewed, yielded, lost."""
import sqlite3

import pytest

from neuroscifi.growth import store as growth
from neuroscifi.instance import store
from neuroscifi.rest import config, observe, period, run
from restkit import HOLDER, MINUTE, OTHER, more


# ---- off, and on -----------------------------------------------------------------------------------------------------

def test_without_a_settings_row_one_row_is_read_and_nothing_written(rest, monkeypatch):
    monkeypatch.setattr(run, "moment", lambda clock=None: pytest.fail("the clocks were read"))
    before, asked = rest.db.total_changes, []
    rest.db.set_trace_callback(asked.append)
    assert rest.tick(work=more) == {"action": "off", "reason": "rest_off"}
    rest.db.set_trace_callback(None)
    assert len(asked) == 1 and "FROM meta" in asked[0]
    assert rest.db.total_changes == before and set(rest.rows().values()) == {0}


@pytest.mark.parametrize("fields, word, closed", [({"enabled": False}, "rest_off", "rest_off"),
                                                  ({"idle": False}, "idle_off", "sleep_only")])
def test_turning_it_off_ends_the_open_period_and_then_nothing_is_written(rest, fields, word, closed):
    rest.on()
    rest.tick()
    rest.rested(work=more)
    rest.on(**fields)
    assert rest.tick(OTHER) == {"action": "off", "reason": word} and rest.closed == [closed]
    before = rest.db.total_changes
    rest.rested(40, work=more)
    assert rest.db.total_changes == before


def test_damaged_settings_end_the_period(rest):
    rest.on()
    rest.tick()
    rest.rested(work=more)
    rest.write("UPDATE meta SET value='{' WHERE key='rest'")
    assert rest.tick() == {"action": "off", "reason": "settings_unreadable"} and rest.closed == ["rest_off"]


def test_a_31_minute_gap_at_the_real_cadence_opens_a_period(rest):
    """Critic, must-fix 1: the worker's loop ticks every five seconds and most ticks find that the next check is not
    due; each of them must still keep the watch."""
    rest.on()
    rest.tick()
    rest.finish(rest.task())
    said = rest.through(29 * MINUTE)
    assert rest.period is None and rest.closed == []
    assert len(said) < 40 and {o["reason"] for o in said} <= {"owner_task_recent", "gap_short"}
    rest.through(2 * MINUTE, work=more)
    assert rest.period["gap_seconds"] == pytest.approx(30 * MINUTE, abs=10) and rest.watch["uncertain"] == ""


def test_with_nothing_to_do_a_period_closes_and_the_next_one_waits_longer(rest):
    rest.on()
    rest.tick()
    rest.rested(6 * 60)
    opened = [p["opened_at"] for p in reversed(period.periods(rest.db))]
    assert set(rest.closed) == {"no_work"}
    waits = [round((b - a) / MINUTE) for a, b in zip(opened, opened[1:])]
    assert waits[:4] == [5, 10, 20, 40] and len(waits) > 5 and set(waits[4:]) == {60}
    rest.finish(rest.task())
    rest.rested(32)
    rest.rested(6)
    assert len(rest.closed) == len(opened) + 2              # a new gap begins without the wait


# ---- a period's life -------------------------------------------------------------------------------------------------

def test_a_period_is_kept_by_its_holder_and_given_up_in_the_tick_that_sees_the_person(rest):
    rest.on()
    rest.tick()
    rest.rested(work=more)
    held = rest.period
    assert {o["action"] for o in rest.through(20 * MINUTE, work=more)} == {"resting"}
    assert rest.period["id"] == held["id"] and rest.period["lease_mono"] > held["lease_mono"] + 1000
    rest.task()
    rest.machine.awake(5)
    assert rest.tick(work=more) == {"action": "closed", "reason": "user_returned", "period": held["id"]}
    ended = period.periods(rest.db)[0]
    assert (ended["holder"], ended["lease_mono"], ended["lease_boot"]) == ("", None, None)
    assert rest.tick(work=more)["action"] in ("waiting", "refused")


def test_a_request_during_a_slice_stops_it_and_the_lease_goes_in_the_same_tick(rest):
    rest.on()
    rest.tick()
    rest.rested(29)
    pieces = []

    def work(db, period_id, stop):
        for n in range(10):
            if stop():
                return True
            pieces.append(n)
            rest.machine.awake(2)
            if n == 2:
                rest.task()
        return True
    rest.machine.awake(60)
    out = rest.tick(work=work)
    assert (out["action"], out["reason"]) == ("closed", "user_returned") and pieces == [0, 1, 2]
    assert rest.period is None


def test_the_callers_stop_ends_the_slice_and_keeps_the_period(rest):
    rest.on()
    rest.tick()
    rest.rested(work=more)
    rest.machine.awake(5)
    assert rest.tick(stop=lambda: True, work=lambda *a: pytest.fail("work began"))["action"] == "resting"


def test_quiet_and_a_full_machine_end_a_period_with_their_own_words(rest, gate):
    rest.on()
    rest.tick()
    rest.rested(work=more)
    gate.update(allowed=False, why="audio")
    rest.machine.awake(5)
    assert rest.tick(work=more)["reason"] == "audio"
    gate.update(allowed=True, why=None)
    rest.rested(1, work=more)
    store.set_config(rest.db, {"quiet": True}, rest.machine.now)
    rest.machine.awake(5)
    assert rest.tick(work=more)["reason"] == "quiet" and rest.closed == ["audio", "quiet"]


def test_two_timers_never_hold_one_period(rest):
    rest.on()
    rest.tick()
    rest.rested(work=more)
    held = rest.period
    assert rest.tick(OTHER, work=lambda *a: pytest.fail("not its period")) == {"action": "refused",
                                                                             "reason": "period_open"}
    assert rest.period == held
    with pytest.raises(sqlite3.IntegrityError):
        rest.write("INSERT INTO rest_periods SELECT 'rp_' || ?, state, opened_at, closed_at, close_reason, entry, "
                   "gap_seconds, horizon_seconds, forecast_id, holder, lease_mono, lease_boot, spent, handoff "
                   "FROM rest_periods", ("9" * 32,))


def test_two_timers_that_both_were_admitted_open_one_period(rest, monkeypatch):
    rest.on()
    rest.tick()
    rest.rested(29)
    real, raced = run.admit, []

    def admitted(db, db_path, m, *, need):
        answer = real(db, db_path, m, need=need)
        if need == "entry" and answer.refusal is None and not raced:
            raced.append(True)
            assert run.tick(db, db_path, holder=OTHER, work=more)["action"] == "resting"
        return answer
    monkeypatch.setattr(run, "admit", admitted)
    assert rest.rested(2, work=more)[-1] == {"action": "refused", "reason": "period_open"}
    assert raced and rest.period["holder"] == OTHER
    assert rest.rows()["rest_periods"] == rest.rows()["growth_forecasts"] == 1


def test_after_a_crash_the_period_is_expired_and_never_taken_up(rest):
    rest.on()
    rest.tick()
    rest.rested(work=more)
    held = rest.period["id"]
    rest.machine.awake(60)                                  # the worker is gone; another starts within its lease
    assert rest.tick(OTHER, work=more)["reason"] == "period_open"
    rest.machine.awake(61)                                  # nobody renewed it
    assert rest.tick(OTHER, work=more) == {"action": "closed", "reason": "lost", "period": held}
    rest.machine.awake(5)
    rest.tick(OTHER, work=more)
    assert rest.period["id"] != held and rest.closed == ["lost"]
    assert [f[0] for f in rest.db.execute("SELECT outcome FROM growth_forecasts ORDER BY rowid")] == ["unknown", ""]


def test_a_worker_that_lost_its_period_writes_nothing_more(rest):
    rest.on()
    rest.tick()
    rest.rested(29)

    def work(db, period_id, stop):
        period.close(db, period_id, HOLDER, "lost", rest.machine.now)
        period.spend(db, period_id, HOLDER, steps=1)
    assert rest.rested(1, work=work)[-1] == {"action": "lost"}
    assert period.periods(rest.db)[0]["spent"] == {}


def test_failing_work_closes_the_period_and_is_told(rest):
    rest.on()
    rest.tick()
    rest.rested(29)

    def work(db, period_id, stop):
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM rest_periods")
        raise RuntimeError("planted")
    with pytest.raises(RuntimeError):
        rest.rested(2, work=work)
    assert rest.closed == ["error"] and rest.watch["next_mono"] == rest.machine.mono + 300


def test_a_caller_that_ends_leaves_no_period_open(rest):
    rest.on()
    rest.tick()
    out = rest.rested(work=more, once=True)[-1]
    assert (out["action"], out["reason"]) == ("closed", "no_time") and rest.period is None


def test_a_restored_copy_starts_over(rest):
    rest.on()
    rest.tick()
    rest.rested(work=more)
    with store.write(rest.db):
        live = observe.held(rest.db)
        observe.carry(live, rest.db, rest.machine.now)
    assert rest.closed == ["restored"]
    rest.machine.awake(5)
    assert rest.tick(work=more)["reason"] == "gap_short" and rest.gap == 0


def test_a_tick_calls_no_model_and_touches_no_sleep_table(rest, monkeypatch):
    from neuroscifi.inference import gateway
    monkeypatch.setattr(gateway.Gateway, "__init__", lambda *a, **k: pytest.fail("a gateway was made"))
    written = []
    rest.on()
    rest.db.set_trace_callback(lambda sql: written.append(sql) if sql.split()[0] in ("INSERT", "UPDATE", "DELETE")
                               else None)
    rest.tick()
    rest.rested(work=more)
    rest.task()
    rest.tick(work=more)
    rest.db.set_trace_callback(None)
    assert written and not [s for s in written if "sleep_" in s or "nervous_" in s]
    assert config.load(rest.db).config.enabled and growth.opportunities(rest.db) == []
