"""`nsf rest`: the owner's switch, and why Rest is not resting now, in plain words."""
import json

import pytest

from neuroscifi import cli
from neuroscifi.growth import budgets
from neuroscifi.inference import gateway
from neuroscifi.instance import store
from neuroscifi.nervous import record
from neuroscifi.rest import admit, config, observe, run, timing
from restkit import HOLDER, MINUTE, OTHER, more


@pytest.fixture
def nsf(rest, machine, monkeypatch, capsys):
    """`nsf rest ...` on the machine's clocks: (exit status, what it printed; an object with --json)."""
    from neuroscifi.rest import cli as rest_cli
    monkeypatch.setattr(rest_cli, "_now", lambda: machine.now)
    monkeypatch.setattr(gateway.Gateway, "__init__", lambda *a, **k: pytest.fail("a gateway was made"))

    def nsf(*argv):
        code = cli.main(["rest", *argv, "--db", rest.path])
        said = capsys.readouterr()
        return code, json.loads(said.out) if "--json" in argv else said.out + said.err
    return nsf


def status(nsf):
    code, out = nsf("status", "--json")
    assert code == 0
    return out


def rows(db):
    return {name: db.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0] for (name,) in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE '%fts%'").fetchall()}


# ---- the switch ------------------------------------------------------------------------------------------------------

def test_on_writes_the_settings_row_and_nothing_else(rest, nsf):
    before = rows(rest.db)
    code, said = nsf("on")
    loaded = config.load(rest.db)
    assert code == 0 and "Rest is on." in said
    assert (loaded.config, loaded.set_by, loaded.set_at) == (config.RestConfig(enabled=True), "owner:cli", rest.machine.now)
    after = rows(rest.db)
    assert {name for name in after if after[name] != before[name]} == {"meta"}
    assert after["meta"] == before["meta"] + 1


def test_the_switch_keeps_the_other_settings_and_writes_nothing_when_it_stands_already(rest, nsf):
    rest.on(enabled=False, gap_minutes=45, trial_operations=7)
    nsf("on")
    assert config.load(rest.db).config == config.RestConfig(enabled=True, gap_minutes=45, trial_operations=7)
    before = rest.db.execute("SELECT value FROM meta WHERE key='rest'").fetchone()
    rest.machine.awake(60)
    assert "already on" in nsf("on")[1]
    assert rest.db.execute("SELECT value FROM meta WHERE key='rest'").fetchone() == before
    nsf("off")
    assert config.load(rest.db).config == config.RestConfig(enabled=False, gap_minutes=45, trial_operations=7)


def test_off_without_a_row_leaves_no_row(rest, nsf):
    assert nsf("off")[0] == 0
    assert rest.db.execute("SELECT 1 FROM meta WHERE key='rest'").fetchone() is None


def test_on_gives_learning_its_gaps_back_and_replaces_damaged_settings(rest, nsf):
    rest.on(idle=False)
    nsf("on")
    assert config.load(rest.db).config.idle
    rest.write("UPDATE meta SET value='{' WHERE key='rest'")
    assert "cannot be read" in nsf("status")[1]
    assert "defaults" in nsf("on")[1]
    assert config.load(rest.db).config == config.RestConfig(enabled=True)


def test_learning_only_during_sleep_is_chosen_said_and_undone(rest, nsf):
    rest.on(gap_minutes=45)
    code, said = nsf("on", "--sleep-only")
    assert code == 0 and "It learns only during Sleep, not while you are away." in said and "minutes" not in said
    assert config.load(rest.db).config == config.RestConfig(enabled=True, idle=False, gap_minutes=45)
    out, said = status(nsf), nsf("status")[1]
    assert (out["on"], out["sleep_only"], out["resting"], out["why"]) == (True, True, False, "idle_off")
    assert "It learns only during Sleep, not while you are away." in said and "Timing: it waits" not in said
    assert "already on" in nsf("on", "--sleep-only")[1]
    nsf("off")
    assert config.load(rest.db).config.idle is False and status(nsf)["sleep_only"] is False
    assert "away for 45 minutes" in nsf("on")[1]
    assert config.load(rest.db).config.idle and status(nsf)["sleep_only"] is False


def test_choosing_sleep_only_ends_an_open_period(rest, nsf):
    rest.on()
    rest.tick()
    rest.rested(work=more)
    assert "next turn" in nsf("on", "--sleep-only")[1]
    assert rest.tick()["action"] == "off" and rest.closed == ["sleep_only"]
    from neuroscifi.rest import cli as rest_cli
    assert rest_cli._because("sleep_only") == "you chose learning during Sleep only"


def test_off_ends_the_open_period_at_the_workers_next_turn(rest, nsf):
    rest.on()
    rest.tick()
    rest.rested(work=more)
    assert "next turn" in nsf("off")[1]
    assert rest.tick()["action"] == "off" and rest.closed == ["rest_off"]


# ---- status ----------------------------------------------------------------------------------------------------------

def test_every_refusal_has_a_plain_sentence():
    from neuroscifi.rest import cli as rest_cli
    assert set(admit.REFUSALS) <= set(rest_cli.WHY)
    assert {*timing.REASONS, ""} <= set(rest_cli.TIMING)
    assert all(said and "_" not in said for said in (*rest_cli.WHY.values(), *rest_cli.TIMING.values()))


def test_status_says_off_and_writes_nothing(rest, nsf):
    before = rest.db.execute("PRAGMA data_version").fetchone()
    out = status(nsf)
    assert (out["on"], out["resting"], out["why"], out["period"]) == (False, False, "rest_off", None)
    assert out["trial_operations"]["used"] == 0 and out["trial_operations"]["limit"] == 400
    assert "Rest is off." in nsf("status")[1]
    assert rest.db.execute("PRAGMA data_version").fetchone() == before


def test_status_gives_the_refusal_in_words_and_as_a_word(rest, nsf, gate):
    rest.on()
    assert status(nsf)["why"] == "uncertain"                        # nothing has watched the machine yet
    rest.tick()
    assert status(nsf)["why"] == "gap_short"
    task = rest.task()
    assert status(nsf)["why"] == "owner_task"
    code, said = nsf("status")
    assert code == 0 and "a task you asked for is running." in said and "owner_task" not in said
    rest.finish(task)
    rest.rested(29)
    gate.update(allowed=False, why="audio")
    rest.rested(1.5)
    assert status(nsf)["why"] == "audio"


def test_status_does_not_trust_a_watch_that_stopped(rest, nsf):
    rest.on()
    rest.tick()
    rest.rested(20)
    rest.machine.awake(20 * MINUTE)                                 # no worker: nobody looked
    before = rest.watch
    assert status(nsf)["why"] == "uncertain" and rest.watch == before


def test_status_names_the_open_period_the_days_allowance_and_the_timing(rest, nsf, machine):
    rest.on(trial_operations=50)
    rest.tick()
    rest.rested(work=more)
    with store.write(rest.db):
        record.charge_trial_day(rest.db, _day(machine), 12, 50)
    held = rest.period
    out = status(nsf)
    assert (out["resting"], out["why"], out["period"]["id"]) == (True, None, held["id"])
    assert out["trial_operations"] == {"day": _day(machine), "used": 12, "limit": 50}
    assert (out["timing"]["status"], out["timing"]["reason"]) == ("fallback", "thin_history")
    said = nsf("status")[1]
    assert "It is resting now" in said and "12 of 50" in said and "too few of your own gaps are known yet." in said
    assert "thin_history" not in said


def _day(machine):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(machine.now, timezone.utc).date().isoformat()


def test_status_says_when_it_looks_again_after_a_period_with_nothing_to_do(rest, nsf):
    rest.on()
    rest.tick()
    rest.rested(31)
    assert rest.closed == ["no_work"]
    out = status(nsf)
    assert out["why"] == "nothing_to_do" and out["next_check_seconds"] > 0
    assert "nothing useful to do" in nsf("status")[1]


def test_status_with_the_days_allowance_spent(rest, nsf, machine):
    rest.on(trial_operations=5, research_tasks=0)
    rest.tick()
    with store.write(rest.db):
        record.charge_trial_day(rest.db, _day(machine), 5, 5)
    rest.rested(31)
    assert budgets.day(rest.db, _day(machine))[0] == 0 and status(nsf)["why"] == "budget_spent"


# ---- one pass --------------------------------------------------------------------------------------------------------

def test_tick_is_one_pass_that_leaves_no_period_open(rest, nsf, monkeypatch):
    assert "Rest is off" in nsf("tick")[1] and observe.watch(rest.db) is None
    rest.on()
    assert nsf("tick", "--json")[1]["reason"] == "gap_short"
    rest.rested(29)
    rest.machine.awake(90)
    assert nsf("tick", "--json")[1]["action"] == "closed" and rest.period is None
    monkeypatch.setattr(run, "tick", lambda *a, **k: 1 / 0)
    code, said = nsf("tick")
    assert code == 2 and "ZeroDivisionError" in said and "Traceback" not in said


def test_tick_leaves_the_workers_period_alone(rest, nsf):
    rest.on()
    rest.tick(OTHER)
    rest.through(31 * MINUTE, 60.0, work=more, holder=OTHER)
    held = rest.period
    assert held["holder"] == OTHER != HOLDER
    assert nsf("tick", "--json")[1] == {"action": "refused", "reason": "period_open"}
    assert rest.period["id"] == held["id"]


def test_a_missing_individual_is_one_plain_line(tmp_path, capsys):
    assert cli.main(["rest", "status", "--db", str(tmp_path / "none.sqlite")]) == 2
    said = capsys.readouterr()
    assert said.out == "" and said.err.startswith("nsf rest: ") and not (tmp_path / "none.sqlite").exists()
