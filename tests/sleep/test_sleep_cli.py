"""`nsf sleep` (sleep/cli.py, S1-B2): the plain words for every state of a cycle, a missing scheduler, a damaged
setting and each time-zone warning; the commands and their exit status."""
from datetime import timezone
import json
import os
import subprocess

import pytest

from neuroscifi import cli
from neuroscifi.instance import store
from neuroscifi.sleep import cli as sleep_cli, config, cycle, window
from neuroscifi.webcortex import services
from sleep_testkit import BY, T0, W_END, create, noop, open_gate, sleep_on, steps


@pytest.fixture
def individual(tmp_path, monkeypatch):
    path = tmp_path / "individual.sqlite"
    db = create(path)
    open_gate(monkeypatch)
    clock = [T0 + 60]
    monkeypatch.setattr(sleep_cli, "_now", lambda: clock[0])
    monkeypatch.setattr(sleep_cli, "scheduler_running", lambda: True)
    steps(monkeypatch, noop(), noop("consolidate", "b"))
    try:
        yield db, path, clock
    finally:
        db.close()


def nsf(path, *args, json_=False):
    return cli.main(["sleep", *args, "--db", str(path)] + (["--json"] if json_ else []))


def said(capsys):
    out = capsys.readouterr()
    return out.out, out.err


def _open(db, monkeypatch):
    monkeypatch.setattr(cycle, "_resident", lambda: cycle.RESIDENT_LIMIT + 1)
    sleep_on(db)
    cid = cycle.advance(db, T0 + 60)["cycle"]
    monkeypatch.setattr(cycle, "_resident", lambda: 0)
    return cid


def test_status_of_a_new_individual_says_sleep_is_off(individual, capsys):
    db, path, _ = individual
    assert nsf(path, "status") == 0
    out, _ = said(capsys)
    lines = out.splitlines()
    assert lines[0] == sleep_cli.OFF_WORDS and "No cycle is open." in lines
    assert any(line.startswith("Intensity standard: each cycle lasts at most 90 minutes") for line in lines)


@pytest.mark.parametrize("state, words", [
    ("running", "A cycle is open (schedule): working; step phase reflect."),
    ("paused", "A cycle is open (schedule): paused by you; step phase reflect."),
    ("yielding", "A cycle is open (schedule): waiting, because quiet is on; step phase reflect."),
    ("closing", "A cycle is open (schedule): closing; step phase close."),
])
def test_status_says_each_open_state_in_plain_words(individual, capsys, monkeypatch, state, words):
    db, path, _ = individual
    _open(db, monkeypatch)
    if state == "paused":
        cycle.request(db, T0 + 61, "pause", by=BY)
    elif state == "yielding":
        store.set_config(db, {"quiet": True}, T0 + 61)
        cycle.advance(db, T0 + 62)
    elif state == "closing":
        cycle.request(db, T0 + 61, "wake", by=BY)
    assert nsf(path, "status") == 0
    out, _ = said(capsys)
    lines = out.splitlines()
    assert lines[0] == sleep_cli.ON_WORDS
    assert any(line.startswith(words[:-1]) for line in lines), lines
    assert lines[-1].endswith("It ends by Fri 15 Jan 09:31 at the latest.") or "Your request" in lines[-1]
    assert "Next window: Sat 16 Jan 08:00 to Sat 16 Jan 10:00 (UTC)." in lines


def test_status_says_a_window_is_open_when_no_cycle_is(individual, capsys):
    db, path, _ = individual
    sleep_on(db)
    nsf(path, "status")
    lines = said(capsys)[0].splitlines()
    assert "A window is open now, until Fri 15 Jan 10:00 (UTC)." in lines and "No cycle is open." in lines


def test_status_shows_a_waiting_request(individual, capsys, monkeypatch):
    db, path, _ = individual
    cid = _open(db, monkeypatch)
    with store.write(db):
        db.execute("UPDATE sleep_cycles SET holder='a-slice', lease_until=? WHERE id=?", (T0 + 9999, cid))
    nsf(path, "pause")
    out, _ = said(capsys)
    assert out.strip() == ("Your request to pause is recorded; it applies when it can: a pass is working on it; it "
                           "applies at the pass's next step, or when the pass ends.")
    nsf(path, "status")
    assert "Your request to pause is waiting for the pass that works on it." in said(capsys)[0].splitlines()


def test_history_says_completed_cancelled_and_missed(individual, capsys, monkeypatch):
    db, path, clock = individual
    sleep_on(db, at=T0 - 3 * 86400 - 3600)
    cycle.advance(db, T0 + 60)                                                   # two missed, one completed
    clock[0] = T0 + 86400 + 60
    _ = cycle.start_now(db, T0 - 5 * 3600, by=BY)
    assert nsf(path, "history") == 0
    lines = said(capsys)[0].splitlines()
    assert lines[0] == "Fri 15 Jan 08:00 to Fri 15 Jan 10:00 (schedule): completed, nothing was left to do; 0.0 " \
                       "minutes of work, 0 research tasks"
    assert lines[1] == "Fri 15 Jan 03:00 to Fri 15 Jan 04:30 (manual): working; 0.0 minutes of work, 0 research " \
                       "tasks"
    assert lines[2:] == [f"{d} Jan 08:00 to {d} Jan 10:00: missed (no cycle ran in this window)"
                         for d in ("Thu 14", "Wed 13", "Tue 12")]
    nsf(path, "cancel")
    assert said(capsys)[0].strip() == "The cycle is cancelled."
    nsf(path, "history", "--limit", "1")
    assert said(capsys)[0].strip() == "Fri 15 Jan 08:00 to Fri 15 Jan 10:00 (schedule): completed, nothing was " \
                                      "left to do; 0.0 minutes of work, 0 research tasks"


def test_every_close_reason_and_state_has_its_words():
    assert set(sleep_cli.CLOSE_WORDS) == set(cycle.CLOSE_REASONS)
    assert set(sleep_cli.STATE_WORDS) == set(cycle.STATES)
    from neuroscifi.sleep import admit
    assert set(admit.REFUSALS) <= set(sleep_cli.WHY_WORDS)


def test_status_says_when_nothing_runs_sleep_on_its_own(individual, capsys, monkeypatch):
    db, path, _ = individual
    monkeypatch.setattr(sleep_cli, "scheduler_running", lambda: False)
    nsf(path, "status")
    assert sleep_cli.NO_SCHEDULER in said(capsys)[0].splitlines()
    assert sleep_cli.status(db, T0, schedulers=lambda: True)["scheduler"] is True


def test_status_says_it_cannot_tell_when_the_machine_does_not_let_it(individual, capsys, monkeypatch):
    """Item 7: neither /proc nor systemctl: never "nothing is running"."""
    db, path, _ = individual
    monkeypatch.setattr(sleep_cli, "scheduler_running", lambda: None)
    assert nsf(path, "status") == 0
    lines = said(capsys)[0].splitlines()
    assert sleep_cli.SCHEDULER_UNKNOWN in lines and sleep_cli.NO_SCHEDULER not in lines


def test_scheduler_running_is_none_without_proc_and_systemctl(monkeypatch):
    def no_proc(path):
        raise FileNotFoundError(path)

    def no_program(*args, **kwargs):
        raise FileNotFoundError("systemctl")
    monkeypatch.setattr(sleep_cli.os, "listdir", no_proc)
    monkeypatch.setattr(sleep_cli.subprocess, "run", no_program)
    monkeypatch.setattr(sleep_cli.sys, "platform", "freebsd14")
    assert (sleep_cli._timer_enabled(), sleep_cli._start_running(), sleep_cli.scheduler_running()) == \
        (None, None, None)
    monkeypatch.setattr(sleep_cli.sys, "platform", "darwin")             # macOS: ps lists the processes
    listing = "COMMAND\n/sbin/launchd\n/usr/local/bin/python3 /Users/me/.venv/bin/nsf start\n"
    monkeypatch.setattr(sleep_cli.subprocess, "run", lambda argv, **kw: subprocess.CompletedProcess(
        argv, 0 if argv[0] == "ps" else 1, listing, ""))
    assert sleep_cli._start_running() is True and sleep_cli.scheduler_running() is True
    listing = "COMMAND\n/sbin/launchd\n"
    assert sleep_cli._start_running() is False and sleep_cli.scheduler_running() is False


def test_scheduler_running_asks_the_timer_then_the_processes(monkeypatch):
    monkeypatch.setattr(sleep_cli, "_timer_enabled", lambda: False)
    monkeypatch.setattr(sleep_cli, "_start_running", lambda: True)
    assert sleep_cli.scheduler_running() is True
    monkeypatch.setattr(sleep_cli, "_start_running", lambda: False)
    assert sleep_cli.scheduler_running() is False


def test_status_says_a_damaged_setting_reads_as_off(individual, capsys):
    db, path, _ = individual
    with store.write(db):
        db.execute("INSERT INTO meta(key, value) VALUES('sleep', '{\"enabled\": \"yes\"')")
    nsf(path, "status")
    lines = said(capsys)[0].splitlines()
    assert lines[0] == sleep_cli.OFF_WORDS
    problem = config.load(db).problem
    assert f"The sleep settings could not be read ({problem}), so sleep is off. Save them again: nsf sleep config " \
           "--on" in lines


@pytest.mark.parametrize("warning", window.WARNINGS)
def test_status_says_each_zone_warning(individual, capsys, monkeypatch, warning):
    db, path, _ = individual
    sleep_on(db, timezone="Mars/Olympus")
    monkeypatch.setattr(window, "zone", lambda name: (timezone.utc, warning))
    nsf(path, "status")
    lines = said(capsys)[0].splitlines()
    expected = sleep_cli.ZONE_WORDS[warning].replace("{zone}", "Mars/Olympus")
    assert expected in lines and "23:00 UTC" in expected


def test_an_unknown_zone_is_said_without_patching(individual, capsys):
    db, path, _ = individual
    sleep_on(db, timezone="Mars/Olympus")
    nsf(path, "status", json_=True)
    out = json.loads(said(capsys)[0])
    assert out["zone_warning"] == window.ZONE_UNKNOWN
    assert "The time zone Mars/Olympus is not known on your machine" in " ".join(out["lines"])


def test_tick_says_off_and_changes_nothing(individual, capsys):
    db, path, _ = individual
    before = db.execute("PRAGMA data_version").fetchone()[0], db.total_changes
    assert nsf(path, "tick") == 0
    assert said(capsys)[0].strip() == "Sleep is off: nothing was done."
    assert db.execute("SELECT count(*) FROM meta WHERE key='sleep'").fetchone()[0] == 0
    assert db.total_changes == before[1]


def test_tick_works_a_cycle_and_says_so(individual, capsys):
    db, path, _ = individual
    sleep_on(db)
    assert nsf(path, "tick") == 0
    assert said(capsys)[0].strip() == "The cycle is completed: nothing was left to do. Steps this pass: 5."


def test_config_and_schedule_set_and_show_the_settings(individual, capsys):
    db, path, _ = individual
    assert nsf(path, "config", "--on", "--zone", "UTC", "--intensity", "light", "--duration", "20") == 0
    lines = said(capsys)[0].splitlines()
    assert lines[0] == "Sleep is on." and "Intensity light; longest cycle 20 minutes; money cap $0.00." in lines
    assert nsf(path, "schedule", "--daily", "22:00-05:00", "--day", "sat=off") == 0
    lines = said(capsys)[0].splitlines()
    assert lines[1] == ("Windows (UTC): mon 22:00-05:00, tue 22:00-05:00, wed 22:00-05:00, thu 22:00-05:00, fri "
                        "22:00-05:00, sat none, sun 22:00-05:00.")
    loaded = config.load(db)
    assert loaded.set_by == "owner:cli" and loaded.config.intensity == "light"
    assert nsf(path, "config", "--duration", "zero") == 2
    assert said(capsys)[1].startswith("nsf sleep config: --duration is a whole number of minutes")
    assert nsf(path, "schedule", "--day", "someday=01:00-02:00") == 2
    assert said(capsys)[1].strip().endswith("with DAY one of mon, tue, wed, thu, fri, sat, sun.")
    assert nsf(path, "config", "--zone", "not a zone") == 2
    assert said(capsys)[1].strip() == ("nsf sleep config: The setting is refused: a time zone is a name like "
                                       "Europe/Berlin, or system (bad_timezone).")
    assert nsf(path, "schedule", "--day", "mon=25:00-02:00") == 2
    assert said(capsys)[1].strip() == ("nsf sleep schedule: The schedule is refused: a time is a 24-hour HH:MM, "
                                       "like 23:00 (bad_time).")


def test_config_refuses_a_zone_the_machine_does_not_know(individual, capsys):
    """Item 8: never saved to be read as UTC; window.zone's warning says why."""
    db, path, _ = individual
    sleep_on(db)
    before = config.load(db)
    assert nsf(path, "config", "--zone", "Mars/Olympus_Mons") == 2
    assert said(capsys)[1].strip() == ("nsf sleep config: The time zone Mars/Olympus_Mons is not known on your "
                                       "machine, so it was not saved. Name another, like Europe/Berlin, or system "
                                       "(zone_unknown).")
    assert config.load(db) == before
    assert nsf(path, "config", "--zone", "Europe/Berlin") == 0 and config.load(db).config.timezone == "Europe/Berlin"


def test_every_refusal_word_has_plain_words():
    from neuroscifi.sleep import admit
    assert set(admit.REFUSALS) | {"cycle_open", "window_used", "no_cycle", "cancel_pending"} <= set(sleep_cli.WHY_WORDS)
    assert set(config.ERRORS) == set(sleep_cli.SETTING_WORDS)


def test_config_off_cancels_the_open_cycle(individual, capsys, monkeypatch):
    db, path, _ = individual
    cid = _open(db, monkeypatch)
    assert nsf(path, "config", "--off") == 0
    assert said(capsys)[0].splitlines()[-1] == "The open cycle is cancelled."
    assert cycle.get(db, cid)["close_reason"] == "cancelled"


def test_now_states_the_budget_asks_and_starts(individual, capsys, monkeypatch):
    db, path, clock = individual
    monkeypatch.setattr(sleep_cli, "_terminal", lambda: True)                # somebody can answer (OPS-31)
    sleep_on(db)
    clock[0] = T0 - 4 * 3600
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    assert nsf(path, "now") == 2
    out, err = said(capsys)
    assert out.startswith("A cycle started now lasts at most 90 minutes, with at most 90 minutes of work, 8 research "
                          "tasks, 400 requests and 40 MB, no model call and no money.")
    assert err.strip() == "nsf sleep now: Nothing was started."
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    assert nsf(path, "now") == 0
    assert said(capsys)[0].splitlines()[-2:] == ["A cycle was started.", "The cycle is completed: nothing was left "
                                                 "to do. Steps this pass: 5."]
    assert cycle.history(db)[0]["trigger"] == "manual"


def test_now_offers_skipping_its_approval_and_once_skipped_starts_without_asking_and_says_so(individual, capsys,
                                                                                            monkeypatch):
    """The owner's standing choice about approvals (instance/approvals.py, type sleep.start): the prompt offers it;
    answering skip saves it and starts; the next `nsf sleep now` asks nothing (and so needs no --yes with --json) and
    says it was allowed by the standing choice; a choice about another type changes nothing; asking again works."""
    from neuroscifi.instance import approvals
    db, path, clock = individual
    monkeypatch.setattr(sleep_cli, "_terminal", lambda: True)                # somebody can answer (OPS-31)
    sleep_on(db)
    clock[0] = T0 - 4 * 3600
    approvals.choose(db, "sleep.on", True, "console", T0)                    # control: another type
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    assert nsf(path, "now") == 2
    assert "Skip the approval on these going forward: answer skip." in said(capsys)[0]
    monkeypatch.setattr("builtins.input", lambda prompt: "skip")
    assert nsf(path, "now") == 0
    assert said(capsys)[0].splitlines()[-2] == "A cycle was started."
    assert approvals.skipped(db, "sleep.start")["surface"] == "cli"
    cycle.request(db, T0 - 4 * 3600, "cancel", by=BY)
    cycle.advance(db, T0 - 4 * 3600)

    def asked(prompt):
        raise AssertionError("asked")
    monkeypatch.setattr("builtins.input", asked)
    assert nsf(path, "now", json_=True) == 0
    assert json.loads(said(capsys)[0])["allowed"] == "allowed by your standing choice"
    assert nsf(path, "now") == 0
    assert said(capsys)[0].splitlines()[:2] == ["A cycle was started.", "Not asked: allowed by your standing choice "
                                                "(start a sleep cycle now)."]
    assert len(cycle.history(db)) == 3
    approvals.choose(db, "sleep.start", False, "cli", T0)
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    assert nsf(path, "now") == 2 and len(cycle.history(db)) == 3


def test_now_refused_says_why(individual, capsys):
    db, path, _ = individual
    assert nsf(path, "now", "--yes") == 2
    assert said(capsys)[1].strip() == "nsf sleep now: No cycle was started: sleep is off (sleep_off)."


def test_now_json_without_yes_never_prompts_into_the_json(individual, capsys, monkeypatch):
    db, path, _ = individual
    sleep_on(db)

    def asked(prompt):
        raise AssertionError("asked")
    monkeypatch.setattr("builtins.input", asked)
    assert nsf(path, "now", json_=True) == 2
    out, err = said(capsys)
    assert out == "" and err.strip() == ("nsf sleep now: Starting a cycle asks first, and --json prints only JSON: "
                                         "add --yes to start it.")
    assert cycle.current(db) is None
    assert nsf(path, "now", "--yes", json_=True) == 0 and json.loads(said(capsys)[0])["opened"]


@pytest.mark.parametrize("word", ["wake", "pause", "resume", "cancel"])
def test_a_request_with_no_cycle_open_is_refused(individual, capsys, word):
    _, path, _ = individual
    assert nsf(path, word) == 2
    assert said(capsys)[1].strip() == f"nsf sleep {word}: No cycle is open."


def test_a_request_after_a_pending_cancel_is_refused_in_plain_words(individual, capsys, monkeypatch):
    db, path, _ = individual
    cid = _open(db, monkeypatch)
    with store.write(db):
        db.execute("UPDATE sleep_cycles SET holder=?, lease_until=? WHERE id=?",
                   (f"{services.host_digest()}:{os.getpid()}:1:0", T0 + 600, cid))
        cycle.write_request(db, T0 + 61, "cancel", by=BY)
    assert nsf(path, "pause") == 2
    assert said(capsys)[1].strip() == ("nsf sleep pause: Your request to pause was not recorded: the cycle is being "
                                       "cancelled, and nothing replaces a cancel (cancel_pending).")
    assert cycle.get(db, cid)["request"] == "cancel"


def test_wake_closes_the_cycle_and_says_why(individual, capsys, monkeypatch):
    db, path, _ = individual
    _open(db, monkeypatch)
    assert nsf(path, "wake") == 0
    assert said(capsys)[0].strip() == "The cycle is completed: you woke it. Steps this pass: 3."


def test_a_missing_individual_is_refused(tmp_path, capsys):
    assert cli.main(["sleep", "status", "--db", str(tmp_path / "none.sqlite")]) == 2
    assert said(capsys)[1].startswith("nsf sleep: No instance at")


def test_status_json_holds_the_facts(individual, capsys, monkeypatch):
    db, path, _ = individual
    cid = _open(db, monkeypatch)
    nsf(path, "status", json_=True)
    out = json.loads(said(capsys)[0])
    assert out["enabled"] is True and out["cycle"]["id"] == cid and out["cycle"]["state"] == "running"
    assert out["open_window"] is None and out["next_window"] == [T0 + 86400, W_END + 86400]
    assert out["scheduler"] is True


def test_now_without_a_terminal_refuses_at_once_in_one_line(individual, capsys, monkeypatch):
    """OPS-31: `nsf sleep now > log` waited without limit at a question nobody saw; a command that cannot ask now
    refuses at once, as it already did for --json, and a stop at the question is one line, not a traceback."""
    db, path, _ = individual
    sleep_on(db)

    def asked(prompt):
        raise AssertionError("asked")
    monkeypatch.setattr("builtins.input", asked)
    monkeypatch.setattr(sleep_cli, "_terminal", lambda: False)
    assert nsf(path, "now") == 2
    out, err = said(capsys)
    assert out == "" and err.strip() == ("nsf sleep now: Starting a cycle asks first, and nobody can answer here: "
                                         "run it at a terminal, or add --yes to start it.")
    assert cycle.current(db) is None

    def stopped(prompt):
        raise KeyboardInterrupt
    monkeypatch.setattr("builtins.input", stopped)
    monkeypatch.setattr(sleep_cli, "_terminal", lambda: True)
    assert nsf(path, "now") == 130
    assert said(capsys)[1].strip() == "nsf sleep now: Stopped. Nothing was started."
    assert cycle.current(db) is None
