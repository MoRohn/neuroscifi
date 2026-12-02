"""`nsf mcs` (mcs/cli.py; docs/mcs/ARCHITECTURE.md 15, Wave 1 commands), judged by what it prints. A new or sparse
individual is the normal case (the owner, 2026-11-30): every command reads well with no reading, three readings, and
one settled alarm, in plain sentences that say what is measured so far, how many outcomes there are and that it is
not enough yet; never an error, a traceback, a table of headers only, a zero score or a made-up figure. The read
commands open the file read-only and never take the write lock; `observe` is the owner's switch."""
import hashlib
import json
import sqlite3

import pytest

from neuroscifi.cli import main
from neuroscifi.instance import schema, store
from neuroscifi.mcs import cli as mcs_cli
from _ledger_world import T0, create
from _surface_world import EXTRA, STATES, stage

READS = (("status",), ("predictions",), ("competencies",))
FIGURE = "90% interval"


@pytest.fixture(scope="module")
def worlds(tmp_path_factory):
    where = tmp_path_factory.mktemp("cli")
    out = {}
    for state in STATES + EXTRA:
        out[state] = where / f"{state}.sqlite"
        stage(state, out[state])
    return out


def run(capsys, *argv):
    capsys.readouterr()
    code = main(["mcs", *map(str, argv)])
    out = capsys.readouterr()
    return code, out.out, out.err


def _fine(text):
    """Plain words: no traceback, no zero score, no colour, no figure without its n."""
    assert "Traceback" not in text and "\x1b[" not in text and "nan" not in text.lower().split()
    assert "score 0.00 " not in text and "score -0.00" not in text


# ---- the sparse route: every state, by its printed text ------------------------------------------------------------

def test_a_new_individual_with_no_reading(worlds, capsys):
    code, out, err = run(capsys, "status", "--db", worlds["empty"])
    assert code == 0 and err == ""
    _fine(out)
    lines = out.splitlines()
    assert lines[0] == ("NeuroSciFi has not yet checked any of its predictions against what really happened, so there "
                        "is nothing to measure yet.")
    assert ("No guess about a next reading has been checked yet: there is no reading of a camera or word partner to "
            "check one against.") in lines
    assert ("Change alarms and your answers to them are not recorded, because observation is off (`nsf mcs observe "
            "on` turns it on; it changes nothing NeuroSciFi decides).") in lines
    assert "  reading.next (guessing the next reading): 0 outcomes (not enough outcomes; a figure needs 20)" in lines
    assert "  Predicting the next reading: 20 more outcomes before a first figure." in lines
    assert FIGURE not in out
    code, out, _ = run(capsys, "predictions", "--db", worlds["empty"])
    assert code == 0 and out.splitlines()[0].startswith("Predictions NeuroSciFi made that have since been settled")
    assert out.count("  Nothing settled yet.") == 5 and FIGURE not in out and "Latest" not in out
    _fine(out)
    code, out, _ = run(capsys, "competencies", "--db", worlds["empty"])
    assert code == 0 and out.startswith("What NeuroSciFi has shown it can predict, measured only against outcomes")
    assert "Predicting the next reading (reading.next), from the readings that followed: 0 outcomes." in out
    assert out.count("  Nothing settled yet.") == 3 and FIGURE not in out
    assert "Settled by the system itself, never counted as competence: retest.still_holds 0, hypothesis 0." in out
    _fine(out)


def test_three_readings(worlds, capsys):
    code, out, _ = run(capsys, "status", "--db", worlds["three"])
    assert code == 0
    assert out.splitlines()[0].startswith("NeuroSciFi checks some of its predictions against what really happened")
    assert ("3 guesses about the next reading of a camera or word partner checked against what was read next. Not "
            "enough outcomes yet to give a figure: 3 so far; a figure needs at least 20 (17 more).") in out
    assert "  Predicting the next reading: 17 more outcomes before a first figure." in out
    assert FIGURE not in out
    _fine(out)
    code, out, _ = run(capsys, "competencies", "--db", worlds["three"])
    assert "Predicting the next reading (reading.next), from the readings that followed: 3 outcomes." in out
    assert "  Cameras: 2 outcomes, first 2027-01-15 08:00 UTC, last 2027-01-15 08:00 UTC. Not enough outcomes yet " \
           "to give a figure: 2 so far; a figure needs at least 20 (18 more)." in out
    assert "  Word partners: 1 outcome, first" in out and "1 so far" in out and FIGURE not in out
    code, out, _ = run(capsys, "predictions", "--db", worlds["three"], "--family", "reading.next")
    assert "  3 settled. Not enough outcomes yet to give a figure: 3 so far" in out
    # round-4 M-6: the hint names a real id (`nsf mcs inspect ID` failed when typed)
    first = out.split("    reading.next:", 1)[1].split(":", 2)
    assert (f"  Latest (`nsf mcs inspect reading.next:{first[0]}:{first[1]}` shows the first; any id below can be given "
            "to it the same way):") in out and out.count("    reading.next:") == 3
    assert "Change alarms" not in out and FIGURE not in out


def test_one_settled_alarm(worlds, capsys):
    code, out, _ = run(capsys, "status", "--db", worlds["sparse"])
    assert code == 0
    assert ("1 change alarm you answered. Not enough outcomes yet to give a figure: 1 so far; a figure needs at least "
            "20 (19 more).") in out
    assert "No earlier-setup question you answered is on record yet." in out
    assert "  Setting mcs_observe (whether change alarms, earlier-setup questions and your answers are recorded): on" in out and "Observation is off" not in out
    assert FIGURE not in out
    _fine(out)
    code, out, _ = run(capsys, "predictions", "--db", worlds["sparse"], "--family", "change.alarm")
    assert "  1 settled. Not enough outcomes yet to give a figure: 1 so far" in out
    assert "stated chance 0.96; you confirmed the change" in out and FIGURE not in out
    code, out, _ = run(capsys, "competencies", "--db", worlds["sparse"])
    assert "Noticing a change (change.alarm), from your answers: 1 outcome." in out
    assert "  Word partners: 1 outcome, first" in out and FIGURE not in out


def test_a_rich_individual_shows_figures_with_intervals_and_the_rest_apart(worlds, capsys):
    code, out, _ = run(capsys, "status", "--db", worlds["rich"])
    assert code == 0
    assert "21 change alarms you answered. You confirmed a change 11 of 21 times (share 0.52, 90% interval" in out
    assert "1 earlier-setup question you answered. Not enough outcomes yet to give a figure: 1 so far" in out
    assert ("Separately, 3 of its own web predictions were settled by its own checks: those are shown apart and never "
            "count as competence.") in out
    code, out, _ = run(capsys, "predictions", "--db", worlds["rich"])
    assert "Re-checks of web knowledge (retest.still_holds), settled by the system itself:\n  2 settled by its own " \
           "checks. Never counted as competence." in out
    assert "  Stated chance 0.9 to 1.0: it happened 11 of 21 times (share 0.52, 90% interval" in out


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("command", [c[0] for c in READS])
def test_json_is_one_object_and_says_the_same(worlds, capsys, state, command):
    code, out, _ = run(capsys, command, "--db", worlds[state], "--json")
    assert code == 0
    value = json.loads(out)
    assert isinstance(value, dict)
    if command == "status":
        _, text, _ = run(capsys, command, "--db", worlds[state])
        assert text.splitlines()[:len(value["summary"])] == value["summary"]


@pytest.mark.parametrize("state", STATES + EXTRA)
def test_every_json_output_is_strict_json(worlds, capsys, state):
    """No NaN or infinity anywhere (json.dumps(allow_nan=False)), also where the ledger cannot compute a figure."""
    outputs = [run(capsys, *command, "--db", worlds[state], "--json")[1] for command in READS]
    for text in outputs:
        json.dumps(json.loads(text), allow_nan=False)
    latest = [r["id"] for item in json.loads(outputs[1])["families"].values() for r in item["latest"]]
    for pid in latest:
        code, text, _ = run(capsys, "inspect", pid, "--db", worlds[state], "--json")
        assert code == 0 and json.dumps(json.loads(text), allow_nan=False)


def test_a_figure_the_ledger_cannot_compute_is_said_in_words(worlds, capsys):
    _, out, _ = run(capsys, "predictions", "--db", worlds["uniform"], "--json")
    alarms = json.loads(out)["families"]["change.alarm"]
    assert alarms["n"] == 20 and alarms["score"]["skill"]["value"] is None          # base rate 1: no skill
    for command in READS:
        _, text, _ = run(capsys, *command, "--db", worlds["uniform"])
        assert "Traceback" not in text and "None" not in text and "nan" not in text.lower().split()
    assert "You confirmed a change 20 of 20 times" in text


def test_open_predictions_with_observation_off_are_said_truthfully(worlds, capsys):
    _, out, _ = run(capsys, "status", "--db", worlds["waiting"])
    assert ("1 of its predictions is waiting for your answer to the question it rides on. Observation is off, so "
            "your answers to it are not recorded and it stays open until observation is on again (`nsf mcs observe "
            "on`).") in out
    assert "  change.alarm not settled: 1 open (open: waiting for your answer; void: closed without a yes or no; " \
           "expired: ran out)" in out and "  Setting mcs_observe (whether change alarms, earlier-setup questions and your answers are recorded): off" in out


def test_as_of_says_what_it_is_for_the_next_reading(worlds, capsys):
    _, out, _ = run(capsys, "competencies", "--db", worlds["rich"], "--as-of", "2027-01-15T09:00")
    assert "as it stood at 2027-01-15 09:00 UTC" in out
    assert "  For predicting the next reading, this counts the readings held now up to that time, in each source's " \
           "current stretch since its last confirmed change; it is not a copy of what was shown then." in out
    _, out, _ = run(capsys, "competencies", "--db", worlds["rich"])
    assert "it is not a copy of what was shown then" not in out


def test_numbers_that_are_not_finite_are_printed_as_null():
    assert mcs_cli._finite({"a": [float("nan"), 1.0], "b": float("inf"), "c": "x"}) == \
        {"a": [None, 1.0], "b": None, "c": "x"}


# ---- inspect ---------------------------------------------------------------------------------------------------------

def test_inspect_shows_any_record_and_refuses_an_unknown_id_politely(worlds, capsys):
    _, out, _ = run(capsys, "predictions", "--db", worlds["rich"], "--json")
    families = json.loads(out)["families"]
    stored = families["change.alarm"]["latest"][0]["id"]
    code, out, _ = run(capsys, "inspect", stored, "--db", worlds["rich"])
    assert code == 0 and out.startswith("A change alarm raised 2027-01-15 ")
    # round-4 LOW: no raw field dump (digests, null, float reprs) in the text; --json carries every field
    assert stored not in out and "null" not in out and out.endswith(mcs_cli.INSPECT_JSON + "\n")
    code, out, _ = run(capsys, "inspect", stored, "--db", worlds["rich"], "--json")
    assert json.loads(out)["id"] == stored and json.loads(out)["record"] == "stored_prediction"
    reading = families["reading.next"]["latest"][0]["id"]
    code, out, _ = run(capsys, "inspect", reading, "--db", worlds["rich"])
    assert code == 0 and out.startswith("A guess about the next reading of a ") and "recomputed" in out
    web = families["hypothesis"]["latest"][0]["id"]
    code, out, _ = run(capsys, "inspect", web, "--db", worlds["rich"])
    assert code == 0 and "settled by the system itself" in out and "never counted as competence" in out
    for unknown in ("mpr_" + "0" * 32, "reading.next:0000000000000000:1", "web_predictions:999", "nonsense",
                    "reading.next:x"):
        code, out, err = run(capsys, "inspect", unknown, "--db", worlds["rich"])
        assert (code, out) == (2, "")
        assert err == (f"nsf: There is no MCS record with the id {unknown!r} in this individual. `nsf mcs predictions` "
                       "lists the ids of the latest settled predictions.\n")
    code, _, err = run(capsys, "inspect", "mpr_x", "--db", worlds["empty"])
    assert code == 2 and "There is no MCS record" in err


# ---- read only ----------------------------------------------------------------------------------------------------

def _fingerprint(path):
    with store.connect(path) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        version = store.state_version(db)
    db.close()
    return version, hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_read_commands_write_nothing_and_never_wait_for_the_write_lock(worlds, capsys):
    path = worlds["rich"]
    before = _fingerprint(path)
    writer = store.connect(path)
    try:
        writer.execute("BEGIN IMMEDIATE")              # another process holds the write lock throughout
        for command in READS:
            for extra in ((), ("--json",)):
                code, _, err = run(capsys, *command, "--db", path, *extra)
                assert (code, err) == (0, "")
        _, out, _ = run(capsys, "predictions", "--db", path, "--json")
        code, _, _ = run(capsys, "inspect", json.loads(out)["families"]["change.alarm"]["latest"][0]["id"], "--db", path)
        assert code == 0
        writer.execute("ROLLBACK")
    finally:
        writer.close()
    assert _fingerprint(path) == before


def test_a_file_not_yet_migrated_to_the_mcs_schema_is_read_as_it_is(tmp_path, capsys, monkeypatch):
    path = tmp_path / "old.sqlite"
    monkeypatch.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:schema.MCS_FIRST_VERSION - 1])
    monkeypatch.setattr(schema, "SCHEMA_VERSION", schema.MCS_FIRST_VERSION - 1)
    monkeypatch.setattr(store, "SCHEMA_VERSION", schema.MCS_FIRST_VERSION - 1)
    create(path, observe=False).close()
    monkeypatch.undo()
    for command in READS:
        code, out, err = run(capsys, *command, "--db", path)
        assert (code, err) == (0, "") and FIGURE not in out
    with sqlite3.connect(path) as db:            # still at the old schema: nothing migrated it
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.MCS_FIRST_VERSION - 1
    db.close()


def test_a_missing_file_and_a_file_that_is_not_an_individual(tmp_path, capsys):
    code, out, err = run(capsys, "status", "--db", tmp_path / "none.sqlite")
    assert (code, out) == (2, "") and err.startswith("nsf: No instance at ")
    other = tmp_path / "other.sqlite"
    with sqlite3.connect(other) as db:
        db.execute("CREATE TABLE meta(key TEXT, value TEXT)")
    db.close()
    code, out, err = run(capsys, "competencies", "--db", other)
    assert (code, out) == (2, "") and err.startswith("nsf: ") and "Traceback" not in err


# ---- the owner's switch ------------------------------------------------------------------------------------------------

def test_observe_turns_the_setting_on_and_off_and_is_logged(tmp_path, capsys):
    path = tmp_path / "switch.sqlite"
    create(path, observe=False).close()
    code, out, _ = run(capsys, "observe", "on", "--db", path)
    assert code == 0 and out.startswith("MCS observation is now on.\n") and "`nsf mcs observe off`" in out
    code, out, _ = run(capsys, "observe", "on", "--db", path)
    assert out.startswith("MCS observation was already on; nothing changed.")
    _, out, _ = run(capsys, "status", "--db", path)
    assert "  Setting mcs_observe (whether change alarms, earlier-setup questions and your answers are recorded): on" in out and "No change alarm you answered is on record yet." in out
    code, out, _ = run(capsys, "observe", "off", "--db", path, "--json")
    assert code == 0 and json.loads(out) == {"mcs_observe": False, "changed": ["mcs_observe"]}
    with store.connect(path) as db:
        assert store.config(db).mcs_observe is False
        log = [json.loads(e) for (e,) in db.execute("SELECT effects FROM deletion_log WHERE target_kind=? AND "
                                                     "target_id='mcs_observe' ORDER BY id", (store.SETTING_KIND,))]
    db.close()
    assert [(e["from"], e["to"]) for e in log] == [(False, True), (True, False)]
    assert all("by" not in e for e in log)         # a change by hand, as `nsf config` records one


def test_a_damaged_setting_is_named_with_the_command_that_repairs_it(tmp_path, capsys):
    path = tmp_path / "damaged.sqlite"
    db = create(path, observe=False)
    raw = json.loads(store._meta(db, "config")) | {"mcs_observe": "yes"}
    db.execute("UPDATE meta SET value=? WHERE key='config'", (json.dumps(raw),))
    db.close()
    _, out, _ = run(capsys, "status", "--db", path)
    assert "The saved mcs_observe ('yes') is not a valid value; MCS observation stays off (no MCS row is written) " \
           "until it is set again with `nsf mcs observe on|off`" in out
    assert "  Setting mcs_observe (whether change alarms, earlier-setup questions and your answers are recorded): off" in out
    run(capsys, "observe", "off", "--db", path)
    _, out, _ = run(capsys, "status", "--db", path)
    assert "is not a valid value" not in out


def test_every_command_is_listed_with_one_plain_line(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["mcs", "--help"])
    assert stop.value.code == 0
    listed = capsys.readouterr().out.split("positional arguments:")[1]
    for name in ("status", "predictions", "competencies", "inspect", "observe"):
        assert f"\n    {name} " in listed, name
    with pytest.raises(SystemExit):
        main(["mcs", "competencies", "--as-of", "yesterday"])
    assert "expected a date like 2026-11-30" in capsys.readouterr().err


def test_as_of_reads_a_date_a_date_and_time_or_seconds():
    assert mcs_cli.as_of("2027-01-15") == T0 - 8 * 3600       # T0 is 2027-01-15 08:00 UTC
    assert mcs_cli.as_of("2027-01-15T08:00") == T0
    assert mcs_cli.as_of("2027-01-15T09:00+01:00") == T0
    assert mcs_cli.as_of(str(T0)) == T0


# ---- answered questions that cannot outlive their readings -----------------------------------------------------------

LOST_OFF = ("Readings are not kept after they expire on this individual (consolidation is off). When a reading "
            "expires, the change alarms of its epoch go with it, answered or not, and so does every earlier-setup "
            "question on record; these two figures will stay empty until readings are kept (`nsf config "
            "--consolidation`).")


def _status(capsys, path):
    _, text, _ = run(capsys, "status", "--db", path)
    _, raw, _ = run(capsys, "status", "--db", path, "--json")
    return text, json.loads(raw)


def test_with_consolidation_off_the_view_says_the_alarm_figures_cannot_fill(tmp_path, capsys):
    path = tmp_path / "off.sqlite"
    create(path, observe=True, consolidation=False).close()
    text, value = _status(capsys, path)
    assert value["readings_kept"] == {"consolidation": False, "room": store.InstanceConfig.max_consolidated_rows,
                                      "stored_outcomes_kept": False, "reason": "consolidation_off"}
    assert LOST_OFF in value["summary"] and LOST_OFF in value["missing"]
    assert ("  Noticing a change: 20 more outcomes before a first figure. It cannot come while answered questions are "
            "removed with their readings (below).") in text
    assert "  Predicting the next reading: 20 more outcomes before a first figure.\n" in text   # it still can


def test_a_damaged_consolidation_setting_reads_as_off_and_is_named(tmp_path, capsys):
    path = tmp_path / "damaged.sqlite"
    db = create(path, observe=True)
    raw = json.loads(store._meta(db, "config")) | {"consolidation": "yes"}
    db.execute("UPDATE meta SET value=? WHERE key='config'", (json.dumps(raw),))
    db.close()
    text, value = _status(capsys, path)
    assert value["readings_kept"]["reason"] == "consolidation_off" and LOST_OFF in text
    assert any(p.startswith("the saved consolidation ('yes') is not a valid value; consolidation is treated as off")
               for p in value["settings"]["problems"])
    assert "The saved consolidation ('yes') is not a valid value" in text


def test_with_the_limit_on_kept_readings_reached_the_view_says_so(tmp_path, capsys):
    from neuroscifi.instance import evidence, governance
    path = tmp_path / "full.sqlite"
    db = create(path, observe=True, max_consolidated_rows=1)
    evidence.start_epoch(db, "desk", T0)
    for n, root in enumerate(("cam-a", "cam-b")):
        evidence.observe(db, {"id": f"r{n}", "epoch": "desk", "channel": "camera", "action": 0, "bit": 1,
                              "root": root}, T0 + n)
    governance.sweep(db, T0 + 30 * 86_400)
    assert store.consolidation_room(db) == 0
    db.close()
    text, value = _status(capsys, path)
    assert value["readings_kept"] == {"consolidation": True, "room": 0, "stored_outcomes_kept": False,
                                      "reason": "limit_reached"}
    assert ("The limit on kept readings is reached (1 of 1), so readings that expire from now on are not kept. When "
            "one of them goes, the change alarms of its epoch go with it, answered or not, and so does every "
            "earlier-setup question on record; these two figures cannot grow until there is room (`nsf config "
            "--max-consolidated-rows 0` removes the limit; a larger number than the one now set makes room).") in text
    _, raw, _ = run(capsys, "status", "--db", worlds_default(tmp_path), "--json")
    assert json.loads(raw)["readings_kept"] == {"consolidation": True,
                                                "room": store.InstanceConfig.max_consolidated_rows,
                                                "stored_outcomes_kept": True, "reason": None}
    assert "readings are not kept" not in run(capsys, "status", "--db", tmp_path / "default.sqlite")[1].lower()


def worlds_default(tmp_path):
    path = tmp_path / "default.sqlite"
    create(path, observe=True).close()
    return path


# ---- review round: damaged files, plain refusals, wording ------------------------------------------------------------

ALL = (("status",), ("predictions",), ("competencies",), ("competencies", "--as-of", "2027-01-15"),
       ("inspect", "mpr_x"), ("observe", "on"))


def test_an_unreadable_settings_row_is_one_plain_line_for_every_command(tmp_path, capsys):
    path = tmp_path / "unreadable.sqlite"
    db = create(path, observe=True)
    db.execute("UPDATE meta SET value='{not json' WHERE key='config'")
    db.close()
    for command in ALL:
        for extra in ((), ("--json",)):
            code, out, err = run(capsys, *command, "--db", path, *extra)
            assert (code, out) == (2, "") and err.count("\n") == 1 and "Traceback" not in err, command
            # was: "...holds damaged data that cannot be read (invalid JSON: Expecting property name ...)": the JSON
            # parser's own text (round-3 review, LOW / M11); now the kind of record, never the parser's words
            assert err == ("nsf: This individual's file holds a damaged record (the settings) that cannot be read; "
                           "nothing was shown and nothing was changed.\n")


def test_a_file_that_is_not_an_individual_is_said_plainly(tmp_path, capsys):
    other = tmp_path / "other.sqlite"
    with sqlite3.connect(other) as db:
        db.execute("CREATE TABLE x(y)")
    db.close()
    for command in ALL:
        code, out, err = run(capsys, *command, "--db", other)
        assert (code, out) == (2, ""), command
        assert err == (f"nsf: {other} is not a NeuroSciFi individual's file (it holds no individual); `nsf init --db "
                       "PATH` creates one in a new file.\n")
    with sqlite3.connect(other) as db:                  # nothing was written into it
        assert [r[0] for r in db.execute("SELECT name FROM sqlite_master")] == ["x"]
    db.close()


def test_questions_closed_without_a_yes_or_no_are_said_and_not_counted(tmp_path, capsys):
    from neuroscifi.instance import executive
    from _ledger_world import World
    path = tmp_path / "void.sqlite"
    db = create(path, observe=True)
    asked = World(db).remounted()
    executive.resolve(db, asked["pending_id"], "just close it", T0 + 101)
    db.close()
    _, out, _ = run(capsys, "status", "--db", path)
    assert ("No change alarm you answered with a yes or no is on record yet: 1 was closed without a yes or no, or ran "
            "out, and that does not count.") in out
    assert "No change alarm you answered is on record yet." not in out
    assert "  change.alarm not settled: 1 void" in out


def test_a_share_that_is_not_exactly_0_or_1_never_prints_as_one(worlds, capsys):
    from neuroscifi.mcs import status
    assert [status.num(v) for v in (0, 1, 0.996, 0.004, -0.004, 0.5, None, 1.0, 0.0)] == [
        "0", "1", "more than 0.99", "less than 0.01", "more than -0.01", "0.50", "cannot be computed yet", "1", "0"]
    _, out, _ = run(capsys, "predictions", "--db", worlds["uniform"], "--family", "change.alarm")
    assert "  Stated chance 0.9 to 1.0: it happened 20 of 20 times (share 1, 90% interval " in out
    assert "1.00" not in out and "0.00" not in out.replace("2027-01-15 ", "")


def test_the_numbers_block_says_what_each_measure_means_once(worlds, capsys):
    _, out, _ = run(capsys, "status", "--db", worlds["rich"])
    block = out.split("In numbers:")[1].split("Still missing:")[0]
    assert "  reading.next (guessing the next reading): " in block and "; log score, nats per reading " in block
    assert block.count("the average log of the chance it gave to what was read next: closer to 0 is better") == 1
    assert "  change.alarm (change alarms you answered): 21 outcomes; Brier score " in block
    assert block.count("the average squared gap between its stated chance and what happened: lower is better") == 1
    assert "  hypothesis (web hypotheses, settled by the system itself, not counted): 1" in block


@pytest.mark.parametrize("where", ["entry", "not_enough"])
def test_a_programming_error_is_an_internal_error_never_damaged_data(worlds, capsys, monkeypatch, where):
    """A bug on a healthy file surfaces as what it is (a traceback, as in every other `nsf` command), never as the
    damaged-data sentence: an owner told the file is damaged might restore an older archive."""
    from neuroscifi.mcs import competence, status
    if where == "entry":
        real = competence.entry

        def broken(key, rows):
            if len(rows) > 25:
                raise TypeError("injected")
            return real(key, rows)
        monkeypatch.setattr(competence, "entry", broken)
    else:
        monkeypatch.setattr(status, "not_enough", lambda n: (_ for _ in ()).throw(TypeError("injected")))
    for command in (("status",), ("competencies",)):
        capsys.readouterr()
        with pytest.raises(TypeError, match="injected"):
            main(["mcs", *command, "--db", str(worlds["rich"])])
        out = capsys.readouterr()
        assert "damaged" not in out.out + out.err
