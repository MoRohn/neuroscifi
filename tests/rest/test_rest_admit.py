"""rest/admit.py: each refusal by its fixed word, in the stated order, and what an answer grants."""
import pytest

from neuroscifi.inference.ledger import Ledger, ledger_path
from neuroscifi.instance import store
from neuroscifi.growth import forecasts
from neuroscifi.nervous import record
from neuroscifi.presence import activity
from neuroscifi.rest import admit, config, observe, period, run, signals
from neuroscifi.sleep import cycle
from restkit import HOLDER, NOON, OTHER, more
from sleep_testkit import DAY0, sleep_on


def asked(rest, need="entry"):
    return admit.admit(rest.db, rest.path, rest.machine(), need=need).refusal


def voice(rest, at, status="active"):
    rest.write("INSERT INTO voice_sessions(id, principal, device, mode, status, started_at, updated_at) "
               "VALUES('v1', 'owner', 'phone', 'voice_text', ?, ?, ?)", (status, at, at))


def question(rest, at, scope="web:action:task-9"):
    rest.write("INSERT INTO pending(kind, scope, question, created_at) VALUES('ask', ?, 'May I?', ?)", (scope, at))


def cycled(rest, reason=None, opened=NOON - 7200.0, end=NOON + 7200.0):
    """A Sleep cycle's row: open, or closed for `reason`."""
    rest.write("INSERT INTO sleep_cycles(id, opened_at, window_start, window_end, trigger, state, intensity, budget, "
               "closed_at, close_reason) VALUES(?, ?, ?, ?, 'schedule', ?, 'light', '{}', ?, ?)",
               ("slc_" + "3" * 32, opened, opened, end, "completed" if reason else "paused",
                NOON - 60.0 if reason else None, reason or ""))


def test_every_refusal_is_reached_and_the_first_one_in_order_is_given(rest, gate, monkeypatch):
    """Everything refuses at once; each reason is lifted when it was given, and the next in the list shows."""
    rest.on(gap_minutes=60)
    rest.tick()
    rest.rested(20)
    now = rest.machine.now
    rest.write("DELETE FROM meta WHERE key='rest'")
    held = {"forecast_id": "gf_" + "1" * 32, "entry": "fixed", "gap_seconds": 1, "horizon_seconds": 1, "now": now,
            "mono": rest.machine.mono, "boot": rest.machine.boot}
    opened = period.open(rest.db, OTHER, **held)
    cycled(rest)
    store.set_config(rest.db, {"quiet": True}, now)
    observe.put_watch(rest.db, uncertain="suspend")
    task = rest.task(at=now - 1000)
    voice(rest, now)
    Ledger(ledger_path(rest.path)).record({"at": now - 30, "purpose": "cli_ask", "status": "ok"})
    question(rest, now)
    running = [{"priority": "tool", "purpose": "cli_ask", "task_id": None}]
    monkeypatch.setattr(activity, "snapshot", lambda: running)
    gate.update(allowed=False, why="audio")
    monkeypatch.setattr(store, "write_allowed", lambda db, path=None: (False, "the disk is full"))
    day = "2027-01-15"

    def settings(**fields):
        with store.write(rest.db):
            config.write_row(rest.db, config.RestConfig(**{"enabled": True, "gap_minutes": 60, "trial_operations": 5,
                                                           "research_tasks": 0} | fields), now, by="owner:cli")
        observe.put_watch(rest.db, boot="boot-1", mono=rest.machine.mono, boottime=rest.machine.boottime,
                          gap_mono=rest.machine.mono - 1200, uncertain="suspend", next_mono=0.0, utc_offset=0)
    lift = {
        "rest_off": lambda: rest.write("INSERT INTO meta(key, value) VALUES('rest', 'not JSON')"),
        "settings_unreadable": lambda: settings(idle=False),
        "idle_off": lambda: settings(),
        "period_open": lambda: period.close(rest.db, opened, OTHER, "no_work", now),
        "sleep_open": lambda: (rest.write("DELETE FROM sleep_cycles"),
                               sleep_on(rest.db, schedule=cycle.window.Schedule.daily(12 * 60, 14 * 60))),
        "sleep_due": lambda: (sleep_on(rest.db, enabled=False), cycled(rest, "wake")),
        "sleep_stopped": lambda: rest.write("DELETE FROM sleep_cycles"),
        "quiet": lambda: store.set_config(rest.db, {"quiet": False}, now),
        "uncertain": lambda: observe.put_watch(rest.db, uncertain=""),
        "owner_task": lambda: rest.write("UPDATE web_tasks SET status='completed', created_at=? WHERE id=?",
                                         (now - 60, task)),
        "owner_task_recent": lambda: rest.write("UPDATE web_tasks SET created_at=?", (now - 1000,)),
        "voice_session": lambda: rest.write("UPDATE voice_sessions SET status='ended', ended_at=updated_at"),
        "model_call": lambda: ledger_path(rest.path).unlink(),
        "in_flight": running.clear,
        "waiting_input": lambda: rest.write("UPDATE pending SET resolved_at=?", (now,)),
        "gap_short": lambda: observe.put_watch(rest.db, gap_mono=rest.machine.mono - 3600),
        "audio": lambda: gate.update(why="memory"),
        "pressure": lambda: gate.update(allowed=True, why=None),
        "writes_paused": lambda: monkeypatch.setattr(store, "write_allowed", lambda db, path=None: (True, None)),
        "budget_spent": lambda: (rest.write("DELETE FROM meta WHERE key='sleep'"),
                                 settings(trial_operations=6),
                                 observe.put_watch(rest.db, uncertain="", gap_mono=rest.machine.mono - 3600),
                                 sleep_on(rest.db, schedule=cycle.window.Schedule.daily(12 * 60 + 21, 14 * 60))),
        "no_time": lambda: (sleep_on(rest.db, enabled=False),
                            monkeypatch.setattr(signals, "busy", lambda *a: 1 / 0)),
    }
    assert record.charge_trial_day(rest.db, day, 5, 5)
    assert tuple(lift) == admit.REFUSALS[:-1]
    for word, undo in lift.items():
        assert asked(rest) == word
        undo()
    assert asked(rest) == admit.REFUSALS[-1] == "admit_error"


def test_every_refusal_closes_a_period_with_a_word_of_the_schema():
    assert set(run.CLOSES) == set(admit.REFUSALS) - {"period_open"}         # (asked for an entry only)
    assert set(run.CLOSES.values()) <= set(period.CLOSE_REASONS)


# ---- Sleep's priority ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("reason, word", [("cancelled", "sleep_stopped"), ("wake", "sleep_stopped"),
                                          ("budget_spent", "sleep_stopped"), ("work_done", None)])
def test_a_stopped_or_spent_cycle_is_not_routed_around_and_a_finished_one_lets_rest_reassess(rest, reason, word):
    rest.on()
    sleep_on(rest.db, schedule=cycle.window.Schedule.daily(10 * 60, 14 * 60))
    cycled(rest, reason)
    rest.tick()
    said = rest.rested()[-1]["reason"]
    assert (said, rest.closed) == ((word, []) if word else ("no_work", ["no_work"]))


def test_sleep_off_does_not_keep_its_nominal_window(rest):
    rest.on()
    sleep_on(rest.db, enabled=False, schedule=cycle.window.Schedule.daily(0, 1439))
    rest.tick()
    rest.rested()
    assert rest.closed == ["no_work"]


def test_the_time_counted_on_ends_a_reserve_before_sleeps_window(rest):
    rest.on()
    sleep_on(rest.db, schedule=cycle.window.Schedule.daily(12 * 60 + 40, 14 * 60))
    rest.tick()
    rest.rested(work=more)
    held = rest.period
    opened = held["opened_at"]
    assert held["horizon_seconds"] == int(DAY0 + (12 * 60 + 40) * 60 - opened - admit.RESERVE)
    assert {o["action"] for o in rest.rested(7, work=more)} == {"resting"}
    said = rest.rested(4, work=more)
    assert said[0] == {"action": "closed", "reason": "no_time", "period": held["id"]}
    assert {o["reason"] for o in said[1:]} <= {"sleep_due", "no_time"}


def test_a_period_gives_way_at_sleeps_boundary_and_says_that_it_left_work(rest):
    rest.on()
    rest.tick()
    rest.rested(work=more)
    sleep_on(rest.db, schedule=cycle.window.Schedule.daily(12 * 60, 14 * 60))
    rest.machine.awake(5)
    assert rest.tick(work=more)["reason"] == "sleep_boundary"
    ended = period.periods(rest.db)[0]
    assert (ended["handoff"], ended["holder"], ended["lease_mono"]) == ("to_sleep", "", None)
    assert rest.db.execute("SELECT count(*) FROM sleep_cycles").fetchone()[0] == 0      # Rest makes no cycle


# ---- what an answer grants -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("fields, minutes, entry", [
    ({}, 30, "fallback"), ({"mode": "fixed"}, 30, "fixed"), ({"observe": False}, 30, "fixed"),
    ({"gap_minutes": 15}, 15, "fallback"), ({"mode": "fixed", "gap_minutes": 45, "min_gap_minutes": 45}, 45, "fixed")])
def test_the_owners_delay_is_kept(rest, fields, minutes, entry):
    rest.on(**fields)
    rest.tick()
    assert {o["reason"] for o in rest.rested(minutes - 1, work=more)} == {"gap_short"}
    rest.rested(2, work=more)
    assert rest.period["entry"] == entry and minutes * 60 <= rest.period["gap_seconds"] <= (minutes + 1) * 60


def test_a_period_predicts_nothing_and_its_row_is_settled_with_it(rest):
    rest.on()
    rest.tick()
    rest.rested(work=more)
    made = forecasts.get(rest.db, rest.period["forecast_id"])
    assert (made["kind"], made["probability"], made["state"]) == ("abstain", None, "open")
    assert made["committed_at"] <= rest.period["opened_at"]
    rest.task()
    rest.tick(work=more)
    assert forecasts.get(rest.db, made["id"])["outcome"] == "unknown"


def test_rest_never_loosens_the_night_exploration_limit_or_sleeps_model_calls(rest):
    from neuroscifi.nervous import config as nervous
    from neuroscifi.sleep import config as sleep

    def others():
        return rest.db.execute("SELECT key, value FROM meta WHERE key NOT IN ('rest', 'state_version') "
                               "ORDER BY key").fetchall()
    before = others()
    rest.on(trial_operations=2000, research_tasks=6)
    rest.tick()
    rest.rested(work=more)
    assert rest.period is not None and rest.period["holder"] == HOLDER
    assert nervous.load(rest.db).config.night_operations == 0
    assert all(b["model_calls"] == 0 for b in sleep.BUDGETS.values())
    assert before == others()
