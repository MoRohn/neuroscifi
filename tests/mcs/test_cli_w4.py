"""The owner's Wave 4 commands (`nsf mcs mode|plasticity|deficiencies|proposals|history|session|approve|reject|cancel|
rollback|pause|resume|promote|revert`, ARCHITECTURE 7.14, 15) on an empty, a sparse and a rich individual: plain
sentences first, never a traceback, "None", "nan" or an empty structure, `--json` where the other commands offer it,
and every figure shown recomputed here from the raw tables."""
import contextlib
import json
import math
import re
import sqlite3
import time
import types

import pytest

from neuroscifi.cli import main
from neuroscifi.instance import beliefs, evidence, store
from neuroscifi.mcs import cli as mcs_cli, contracts, homeostasis, lifecycle, lineage, plasticity, registry, sentinel
from neuroscifi.mcs import session as mcs_session
from neuroscifi.webcortex import strategies
from _ledger_world import T0, World, create
from test_lifecycle import CAP, applied_world, feed, promote_row, proposals, run_until, session, world

BAD = re.compile(r"Traceback|\bNone\b|\bnan\b|\binf\b|\{\}|\[\]")


def run(capsys, *argv):
    capsys.readouterr()
    code = main(["mcs", *map(str, argv)])
    out = capsys.readouterr()
    return code, out.out, out.err


def staged(tmp_path, kind):
    path = tmp_path / f"{kind}.sqlite"
    db = create(path, observe=False)
    if kind == "empty":
        db.close()
        return path
    evidence.start_epoch(db, "room", T0)
    w = World(db)
    if kind in ("three", "twentyfive"):         # a first, sparse use with the tuning promoted and proposing
        store.set_config(db, {"mcs_plasticity": "propose"}, T0)
        promote_row(db)
        for i in range(3 if kind == "three" else 25):
            w.add("room", "camera", "cam-a", int(i % 10 < 3))
        session(db, T0 + 500)
        db.close()
        return path
    if kind == "sparse":
        for i in range(5):
            w.add("room", "camera", "cam-a", int(i == 0))
        w.add("room", "word", "Pal", 1)
        db.close()
        return path
    store.set_config(db, {"mcs_plasticity": "propose"}, T0)
    promote_row(db)
    feed(w, 60)
    t = T0 + 1000
    for _ in range(4):
        session(db, t)
        feed(w, 20)
        t += 100
    db.close()
    return path


@pytest.fixture(scope="module")
def worlds(tmp_path_factory):
    base = tmp_path_factory.mktemp("w4")
    return {k: staged(base, k) for k in KINDS}


KINDS = ("empty", "three", "sparse", "twentyfive", "rich")
READS = (("plasticity",), ("deficiencies",), ("proposals",), ("history",), ("status",))


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("command", READS)
def test_every_read_command_speaks_plainly_on_every_individual(capsys, worlds, kind, command):
    code, out, err = run(capsys, *command, "--db", worlds[kind])
    assert code == 0 and err == "" and out.strip()
    assert (out[0].isupper() or out[0].isdigit()) and not BAD.search(out), out
    code, raw, _ = run(capsys, *command, "--db", worlds[kind], "--json")
    assert code == 0 and isinstance(json.loads(raw), dict)


def test_the_sparse_sentences_of_7_14(capsys, worlds):
    _, out, _ = run(capsys, "plasticity", "--db", worlds["empty"])
    assert out.startswith("There are no readings from cameras or word partners yet")
    _, out, _ = run(capsys, "plasticity", "--db", worlds["sparse"])
    assert out.startswith("No source has enough readings yet to tune.")
    assert "Not enough readings yet to tune this one" in out and "(5 readings so far;" in out
    assert "(1 reading so far;" in out
    for kind in ("empty", "sparse", "rich"):                 # each sentence once
        _, out, _ = run(capsys, "plasticity", "--db", worlds[kind])
        lines = [line for line in out.splitlines() if line.strip() and not line.startswith(" ")]
        assert len(lines) == len(set(lines)), out


def test_the_rich_figures_are_the_raw_tables(capsys, worlds):
    path = worlds["rich"]
    _, raw, _ = run(capsys, "proposals", "--db", path, "--json")
    shown = json.loads(raw)
    with store.connect(path) as db:
        stored = proposals(db)
        by_state = dict(db.execute("SELECT state, count(*) FROM mcs_proposals GROUP BY state"))
        deficiencies = db.execute("SELECT count(*) FROM mcs_deficiencies WHERE status='open'").fetchone()[0]
    assert [p["id"] for p in shown["proposals"]] == [p["id"] for p in sorted(stored, key=lambda p: (-p["created_at"],
                                                                                                     p["id"]))]
    assert shown["plasticity"]["proposals"] == by_state and shown["plasticity"]["deficiencies"] == deficiencies
    _, out, _ = run(capsys, "proposals", "--db", path)
    waiting = by_state.get(contracts.SUPPORTED, 0)
    assert out.startswith(f"{waiting} proposal{'' if waiting == 1 else 's'} wait")
    for p in stored:
        grid = registry.PARAMETERS[registry.READING_ERROR].grid
        assert f"from {grid[p['from_index']] * 100:g} %" in out and f"to {grid[p['to_index']] * 100:g} %" in out
    _, raw, _ = run(capsys, "plasticity", "--db", path, "--json")
    scopes = json.loads(raw)["scopes"]
    with store.connect(path) as db:
        for s in scopes:
            root = s["name"].split("'")[1]
            n = db.execute("SELECT count(*), sum(bit != action) FROM evidence WHERE root=?", (root,)).fetchone()
            assert (s["readings"], s["ones"]) == n and s["scope"] == lineage.digest(db, "room", "camera", root)


def test_the_owner_s_decisions_through_the_commands(capsys, tmp_path):
    path = staged(tmp_path, "rich")
    with store.connect(path) as db:
        waiting = [p["id"] for p in proposals(db) if p["state"] == contracts.SUPPORTED]
    assert len(waiting) == 2
    code, out, err = run(capsys, "approve", waiting[0], "--db", path)
    # was: "If applied, " right after "Approved and applied." (the preview in the wrong tense, review LOW)
    assert code == 0 and out.startswith("Approved and applied: the camera '") and not BAD.search(out)
    assert "With it, " in out and "If applied, " not in out
    code, out, _ = run(capsys, "proposals", "--db", path)
    assert "If applied, " in out and "it decides nothing." in out
    code, out, _ = run(capsys, "reject", waiting[1], "--reason", "not_now", "--db", path)
    # was: "the standard setting stays ... Your reason: not now." (review LOW)
    assert code == 0 and out.startswith("Rejected: the setting in use stays at 10 % (the standard), and this value")
    assert "You said now is not the time for this change." in out
    code, _, err = run(capsys, "reject", waiting[1], "--reason", "not_now", "--db", path)
    assert code == 2 and "not waiting for your decision" in err and "Traceback" not in err
    code, out, _ = run(capsys, "history", "--db", path)
    assert "changed to 20 %" in out or "changed to 30 %" in out or "changed to 5 %" in out
    done = sorted((run(capsys, "rollback", "--epoch", "room", "--camera", root, "--db", path)) for root in ("cam-a",
                                                                                                         "cam-b"))
    assert done[0][0] == 0 and done[0][1].startswith("Rolled back: that source now uses 10 % (the standard) again.")
    # was: "holds no profile for that source" (lifecycle jargon, round-3 LOW)
    assert done[1][0] == 2 and "That source's setting has never been changed, so there is nothing to roll back" in done[1][2]
    code, out, _ = run(capsys, "pause", "--db", path)
    assert code == 0 and out.startswith("Paused")
    _, out, _ = run(capsys, "status", "--db", path)
    assert "Changes are paused" in out
    code, out, _ = run(capsys, "resume", "--db", path)
    assert code == 0 and out.startswith("Resumed. Lifted 1 pause: your pause.")
    code, out, _ = run(capsys, "session", "--once", "--db", path)
    assert code == 0 and "Done:" in out and not BAD.search(out)
    code, out, _ = run(capsys, "mode", "off", "--db", path)
    assert code == 0 and out.startswith("The setting mcs_plasticity is now off.")
    with store.connect(path) as db:
        assert db.execute("SELECT count(*) FROM mcs_proposals WHERE state IN ('drafted','experimenting','supported',"
                          "'approved','applied')").fetchone()[0] == 0
    code, out, _ = run(capsys, "revert", contracts.PLASTICITY_CAPABILITY, "--reason", "testing", "--db", path)
    assert code == 0 and out.startswith("Reverted")


def test_wrong_input_is_one_plain_line(capsys, worlds, tmp_path):
    for argv in (("approve", "mp_" + "0" * 32), ("cancel", "nope"), ("rollback", "--epoch", "room", "--partner", "X"),
                 ("promote", "--ledger", tmp_path / "missing.jsonl", "--result", "0" * 64)):
        code, out, err = run(capsys, *argv, "--db", worlds["sparse"])
        assert code == 2 and out == "" and err.startswith("nsf: ") and err.count("\n") == 1 and "Traceback" not in err
    with pytest.raises(SystemExit):                                     # argparse refuses "apply" (12.3)
        main(["mcs", "mode", "apply", "--db", str(worlds["sparse"])])
    assert "invalid choice: 'apply'" in capsys.readouterr().err


# ---- the review's findings M5, M6 and the LOW items of cli.py (rv_4c/VERDICT.md), each from its probe -----------------

DEFAULT = registry.PARAMETERS[registry.READING_ERROR].default


def path_of(db):
    return db.execute("PRAGMA database_list").fetchone()[2]


def block_of(out, pid):
    """The lines `nsf mcs proposals` prints for one proposal."""
    return out.split(pid + ":", 1)[1].split("\n\n", 1)[0]


def supported_world(tmp_path):
    db, w = world(tmp_path)
    run_until(db, w, contracts.SUPPORTED)
    pid = next(p["id"] for p in proposals(db) if p["state"] == contracts.SUPPORTED)
    path = path_of(db)
    db.close()
    return path, pid


@pytest.mark.parametrize("ahead", (0, 3600))
def test_resume_lifts_a_pause_set_ahead_of_the_clock(capsys, tmp_path, ahead):
    """rv_4c C/p5b_resume_clock.py and E/p8_resume_clock.py (M5): a hold set at a time later than the clock now (the
    clock was set back) is lifted at its own time and the owner is told; it was exit 2 with a raw CHECK text."""
    db, w, t = applied_world(tmp_path)
    wall = time.time()
    sentinel.enforce(db, [sentinel.Finding("change_rate", "capability", None, 1.0, 3.0)], wall - 100)
    sentinel.enforce(db, [sentinel.Finding("registry_integrity", "all", None, 1.0, 0.0)], wall + ahead)
    path = path_of(db)
    db.close()
    code, out, err = run(capsys, "resume", "--db", path)
    assert code == 0 and err == "" and out.startswith("Resumed. Lifted 2 pauses: ") and not BAD.search(out)
    assert ("set at a time later than this computer's clock shows now" in out) == bool(ahead)
    # was: "A result that fell due ... is given" printed whether or not one fell due (round-3 LOW)
    assert "If a result fell due while changes were paused, it is given at the next `nsf mcs session --once`." in out
    with store.connect(path) as db:
        rows = db.execute("SELECT at, cleared_at, cleared_by FROM mcs_holds").fetchall()
    assert len(rows) == 2 and all(c is not None and c >= at and by == "owner" for at, c, by in rows)
    _, out, _ = run(capsys, "status", "--db", path)
    assert "Changes are paused" not in out


def coded(kind, text, name):
    """A database error as sqlite raises it: its text, and its error code name (what the CLI classifies by)."""
    error = kind(text)
    error.sqlite_errorname = name
    return error


@pytest.mark.parametrize("error, said", [
    (coded(sqlite3.IntegrityError, "CHECK constraint failed: cleared_at >= at", "SQLITE_CONSTRAINT_CHECK"),
     mcs_cli.REFUSED_WRITE),
    (coded(sqlite3.OperationalError, "database is locked", "SQLITE_BUSY"), mcs_cli.BUSY),
    (coded(sqlite3.OperationalError, "no such column: busy", "SQLITE_LOCKED_SHAREDCACHE"), mcs_cli.BUSY),
    (coded(sqlite3.DatabaseError, "database disk image is malformed", "SQLITE_CORRUPT"),
     "This individual's file is damaged and cannot be read as a database")])
def test_a_database_refusal_is_a_fixed_sentence_never_its_own_text(capsys, tmp_path, monkeypatch, error, said):
    path = staged(tmp_path, "sparse")

    def refuse(*args, **kwargs):
        raise error
    monkeypatch.setattr(mcs_session, "once", refuse)
    monkeypatch.setattr(lifecycle, "decide", refuse)
    for argv in (("session", "--once"), ("approve", "mp_" + "0" * 32)):
        code, out, err = run(capsys, *argv, "--db", path)
        assert code == 2 and out == "" and err.startswith("nsf: " + said) and err.count("\n") == 1
        assert str(error) not in err and "constraint" not in err


@pytest.mark.parametrize("error", (sqlite3.ProgrammingError("Cannot operate on a closed database."),
                                   coded(sqlite3.OperationalError, "no such table: mcs_nothing", "SQLITE_ERROR"),
                                   # round-3 M11: text alone decides nothing (it matched "busy" and "read-only")
                                   sqlite3.OperationalError("no such column: busy"),
                                   sqlite3.OperationalError("attempt to write a readonly database")))
def test_a_database_fault_of_the_program_surfaces_as_one(capsys, tmp_path, monkeypatch, error):
    path = staged(tmp_path, "sparse")

    def fault(*args, **kwargs):
        raise error
    monkeypatch.setattr(mcs_session, "once", fault)
    with pytest.raises(type(error)):
        main(["mcs", "session", "--once", "--db", str(path)])


def test_an_applied_change_whose_record_ended_reads_as_in_use_and_its_rollback_works(capsys, tmp_path):
    """rv_4c E/p8_reads.py (M6): an applied proposal ended by a reading leaving its setup still has its value in force;
    it said "before it was decided ... will be checked again"."""
    db, w, t = applied_world(tmp_path)
    pid = next(p["id"] for p in proposals(db) if p["state"] == "applied")
    with store.write(db):
        lineage.end_proposals(db, {CAP: [pid]})
    path = path_of(db)
    db.close()
    _, out, _ = run(capsys, "proposals", "--db", path)
    block = block_of(out, pid)
    assert "Now in use: you approved it and it was applied." in block and not BAD.search(out)
    assert ("The record of how this change was tested has since been removed (a reading of its setup left, or expired "
            "readings stopped being kept); the change itself stays in use.") in block
    assert "before it was decided" not in block and "checked again" not in block
    command = re.search(r"`nsf mcs (rollback [^`]+)` goes back to 10 % \(the standard\)\.", block).group(1)
    code, out, _ = run(capsys, *command.split(), "--db", path)
    assert code == 0 and out.startswith("Rolled back: that source now uses 10 % (the standard) again.")
    _, out, _ = run(capsys, "proposals", "--db", path)
    assert ("Now undone: you approved it and it was applied, and it is no longer in use (`nsf mcs history` says "
            "when).") in block_of(out, pid)
    assert "checked again" not in block_of(out, pid) and mcs_cli.ENDED_NOTE not in out       # mutant M11


def test_a_session_that_reset_settings_says_what_it_did(capsys, tmp_path):
    """rv_4c E/p9_crash_resets.py (M6, LOW): after a revert whose resets are not yet written, nothing reads as in use,
    and the session that writes them says so; it said "Done: nothing needed to change"."""
    db, w, t = applied_world(tmp_path)
    strategies.record(db, capability=CAP, level=2, change="reverted", evidence={}, generalisation={}, regressions={},
                      cost={}, reproducibility={}, decision="revert", decided_by="owner", now=t + 1)
    path = path_of(db)
    db.close()
    _, out, _ = run(capsys, "plasticity", "--db", path)
    assert "uses a tuned setting" not in out and "is no longer used. The record of it is reset at the next" in out
    _, out, _ = run(capsys, "status", "--db", path)
    assert "use a tuned setting" not in out and "uses a tuned setting" not in out
    assert ("Every source uses the standard setting, because the tuning is not in use on this individual; 1 tuned "
            "setting on record is reset at the next `nsf mcs session --once`.") in out
    code, out, _ = run(capsys, "session", "--once", "--db", path)
    assert code == 0 and "nothing needed to change" not in out and not BAD.search(out)
    # was: "...(`nsf mcs revert`)": a bare `nsf mcs revert` fails when typed (round-3 M6)
    assert "1 tuned setting went back to the standard, because you stopped the tuning on this individual." in out
    # round-4 LOW: an applied proposal was counted as "open"; the sentence now says how many had been applied
    assert "2 proposals were withdrawn (1 of them had been applied), because you stopped the tuning" in out
    code, out, _ = run(capsys, "session", "--once", "--db", path)
    assert out.rstrip().endswith("Done: nothing needed to change.")


def test_mode_propose_says_what_an_earlier_switch_off_left_to_reset(capsys, tmp_path):
    db, w, t = applied_world(tmp_path)
    store.set_config(db, {"mcs_plasticity": "off"}, t + 1)          # off written, its resets not (a crash)
    path = path_of(db)
    db.close()
    code, out, _ = run(capsys, "mode", "propose", "--db", path)
    assert code == 0 and ("1 tuned setting went back to the standard, because an earlier switch-off or stop of the "
                          "tuning had left this still to be done.") in out


def scopes_of(capsys, path):
    _, raw, _ = run(capsys, "plasticity", "--db", path, "--json")
    return json.loads(raw)["scopes"]


def test_fits_never_stands_beside_odds_that_another_setting_fits_better(capsys, worlds, tmp_path):
    """M6: the sentence of a source follows from the figures of its odds line."""
    for kind in KINDS:
        for s in scopes_of(capsys, worlds[kind]):
            if s["sentence"] == mcs_cli.FITS:
                assert s["log_odds_against"] <= 0, s
            if s["in_force"] == DEFAULT and s["readings"] >= mcs_cli.SPARSE_READINGS and \
                    s["log_odds_against"] > plasticity.OPENS_ABOVE:
                assert s["sentence"] in mcs_cli.STAGE_SENTENCE.values() or s["sentence"].startswith(
                    "Another setting fits this one better on its readings so far, but no change is suggested yet: "), s
    assert [s["sentence"] for s in scopes_of(capsys, worlds["three"])][0].startswith(
        "Not enough readings yet to tune this one: NeuroSciFi uses its standard setting until it has seen more. "
        "(3 readings so far; as a rough guide, a change is rarely suggested before about 20")


def test_the_standard_fits_when_the_readings_say_so(capsys, tmp_path):
    db = create(tmp_path / "fits.sqlite", observe=False)
    evidence.start_epoch(db, "room", T0)
    feed(World(db), 60, share=1)                    # one in ten disagreeing: the standard setting itself
    path = path_of(db)
    db.close()
    for s in scopes_of(capsys, path):
        assert s["sentence"] == mcs_cli.FITS and s["log_odds_against"] <= 0


@pytest.mark.parametrize("why, said", [
    ("shadow", "the setting mcs_plasticity is shadow, so nothing is suggested"),
    ("paused", "changes are paused (`nsf mcs resume` lifts the pause)")])
def test_another_setting_fits_better_and_the_reason_nothing_is_suggested_is_given(capsys, tmp_path, why, said):
    db, w = world(tmp_path, mode="shadow" if why == "shadow" else "propose")
    path = path_of(db)
    db.close()
    if why == "paused":
        run(capsys, "pause", "--db", path)
    for s in scopes_of(capsys, path):
        assert s["log_odds_against"] > plasticity.OPENS_ABOVE
        assert s["sentence"] == ("Another setting fits this one better on its readings so far, but no change is "
                                 f"suggested yet: {said}" + ("." if why == "paused" else
                                                             " (`nsf mcs mode propose` lets it suggest changes for "
                                                             "your approval)."))


def test_names_are_shown_as_stored_and_rollback_takes_them_as_shown(capsys, tmp_path):
    """rv_4c E/p8_figures.py (LOW): `plasticity` lowercased names, so a rollback by the name shown failed."""
    db = create(tmp_path / "names.sqlite", observe=False)
    store.set_config(db, {"mcs_plasticity": "propose"}, T0)
    promote_row(db)
    evidence.start_epoch(db, "Living Room", T0)
    w = World(db)

    def rounds(k):
        for i in range(k):
            w.add("Living Room", "camera", "Cam A", int(i % 10 < 3))
            w.add("Living Room", "word", "Quokka-Zed", int(i % 10 < 3))
    rounds(60)
    t = T0 + 1000
    for _ in range(12):
        session(db, t)
        if any(p["state"] == contracts.SUPPORTED for p in proposals(db)):
            break
        rounds(20)
        t += 100
    pid = next(p["id"] for p in proposals(db) if p["state"] == contracts.SUPPORTED)
    path = path_of(db)
    db.close()
    assert run(capsys, "approve", pid, "--db", path)[0] == 0
    _, out, _ = run(capsys, "plasticity", "--db", path)
    assert "The camera 'Cam A' in setup 'Living Room': " in out
    assert "The word partner 'Quokka-Zed' in setup 'Living Room': " in out
    tuned = re.search(r"uses a tuned setting for this one: .*?`nsf mcs rollback --epoch 'Living Room' --(camera|partner)"
                      r" ('Cam A'|Quokka-Zed)` undoes it\.", out)
    assert tuned, out
    root = tuned.group(2).strip("'")
    flag = "--" + tuned.group(1)
    said = [run(capsys, "rollback", "--epoch", epoch, flag, typed, "--db", path)
            for epoch, typed in (("Living Room", root), ("living room", root.lower()), ("'Living Room'", f"'{root}'"))]
    assert [code for code, _, _ in said] == [0, 0, 0]
    assert said[0][1].startswith("Rolled back: that source now uses 10 % (the standard) again.")
    assert all(out.startswith("Nothing to roll back") for _, out, _ in said[1:])


def test_the_preview_at_approve_is_shown_once_in_the_tense_of_what_happened(capsys, tmp_path):
    """rv_4c G/p_preview.py (LOW): after a plain apply, "after" is what is then in force, said as what happened."""
    path, pid = supported_world(tmp_path)
    code, raw, _ = run(capsys, "approve", pid, "--db", path, "--json")
    shown = json.loads(raw)
    assert code == 0 and shown["apply"]["applied"]
    with store.connect(path) as db:
        current = plasticity.profiles(db, "room")
        view = beliefs.preview(db, "room", time.time(), current=current, change={next(iter(current)): None})
    assert json.dumps(shown["preview"]["after"], sort_keys=True) == json.dumps(view["before"], sort_keys=True)


def test_an_approval_the_apply_refuses_says_why_and_the_session_that_applies_it_says_so(capsys, tmp_path):
    path, pid = supported_world(tmp_path)
    _, out, _ = run(capsys, "pause", "--db", path)
    assert out.startswith("Paused: NeuroSciFi suggests nothing new, gives no result and applies no change until you "
                          "run `nsf mcs resume`. " + mcs_cli.STILL_COUNTING)
    code, out, _ = run(capsys, "approve", pid, "--db", path)
    assert code == 0 and out.startswith("Approved: your approval is recorded. It is not in use yet: changes are "
                                        "paused. `nsf mcs resume` lifts the pause, and the next `nsf mcs session "
                                        "--once` then applies it, if that is within 30 days of your approval.")
    assert "If applied, " in out and "With it, " not in out and not BAD.search(out)
    _, out, _ = run(capsys, "proposals", "--db", path)
    # round-6 M3: paused, the next session does not apply it; after a resume it does
    assert ("It is not in use because changes are paused; after `nsf mcs resume`, the next `nsf mcs session --once` "
            "applies it when the checks made before any change allow it") in block_of(out, pid)
    assert "You approved it; the next" not in block_of(out, pid)
    assert "Changes are paused (1 pause: your pause): nothing new is suggested, no result is given and no change is " \
           "applied until you run `nsf mcs resume`. " + mcs_cli.STILL_COUNTING in out
    run(capsys, "resume", "--db", path)
    code, out, _ = run(capsys, "session", "--once", "--db", path)
    assert code == 0 and re.search(r"The change you approved for the camera '[^']+' in setup 'room' is now in use: "
                                   r"from 10 % \(the standard\) to \d+ %\.", out), out
    assert "With it, " in out and "If applied, " not in out


@pytest.mark.parametrize("reason", homeostasis.REFUSALS + (
    "not_approved", "not_promoted", "not_held", "projection", "segment", "suspected", "open_question",
    "forward_score_fell", "not_kept", "history_full", "expired", "a_reason_from_a_later_version"))
def test_every_refusal_of_the_apply_is_one_plain_sentence(reason):
    said = mcs_cli._refused_words(reason, "mp_x", "expired readings are not kept: consolidation is off")
    assert said[0].isupper() and said.endswith(".") and "{" not in said and not BAD.search(said)
    assert "_" not in reason or reason not in said                      # never a stored key as it is
    if reason == "a_reason_from_a_later_version":
        assert said.startswith("It is not in use yet: a check made before any change is applied does not allow it")


def test_a_word_not_known_here_is_said_neutrally():
    assert "_" not in mcs_cli._state_words("a_state_from_a_later_version")
    assert "integrity check" in mcs_cli._history_why({"state": "rolled_back", "by": "integrity"})
    assert "fitted this source's readings worse" in mcs_cli._history_why({"state": "rolled_back", "by": "sentinel"})
    assert mcs_cli._history_why({"state": "rolled_back", "by": "someone_new"}) == ""
    assert "Nothing new is suggested for those sources until each has had" in " ".join(
        mcs_cli._sentinel_sentences({"rolled_back": 1, "holds": 0}, ["regret"]))
    assert "failed its integrity check" in " ".join(
        mcs_cli._sentinel_sentences({"rolled_back": 2, "holds": 1}, ["registry_integrity"]))


@pytest.mark.parametrize("reason, said", [
    ("wrong_value", "You said the value suggested is wrong for this source."),
    ("do_not_change_this", "You said this source's setting should not be changed."),
    ("other", "Your reason is recorded as another reason than these.")])     # was: recorded as "other reason" (LOW)
def test_each_reject_reason_is_a_sentence(capsys, tmp_path, reason, said):
    path, pid = supported_world(tmp_path)
    code, out, _ = run(capsys, "reject", pid, "--reason", reason, "--db", path)
    assert code == 0 and out.startswith("Rejected: the setting in use stays at 10 % (the standard), and this value is "
                                        "not suggested again for this source until its readings start a new stretch. "
                                        + said)


def test_promote_says_the_refusal_for_any_key_and_nothing_from_the_ledger(capsys, tmp_path, monkeypatch):
    """Item 7: whatever key verify refuses with, its sentence in lifecycle.REFUSED (a key not there: one fixed
    sentence, never a KeyError); on success nothing read from the ledger (look name, line numbers) is printed."""
    path = staged(tmp_path, "sparse")
    ledger, digest = tmp_path / "ledger.jsonl", "ab" * 32
    for key in (*lifecycle.REFUSED, "a_key_not_known_yet"):
        monkeypatch.setattr(lifecycle, "verify", lambda *args, key=key, **kwargs: {"ok": False, "refused": key})
        code, out, err = run(capsys, "promote", "--ledger", ledger, "--result", digest, "--db", path)
        assert code == 2 and out == "" and err == f"nsf: {lifecycle.REFUSED.get(key, mcs_cli.NOT_PROMOTED_FALLBACK)}\n"
    checked = {"ok": True, "refused": None, "look": "M1-L1-secret-name", "result_line": 4, "replication_line": 8,
               "pinned_files": 3}
    monkeypatch.setattr(lifecycle, "verify", lambda *args, **kwargs: checked)
    monkeypatch.setattr(lifecycle, "promote", lambda *args, **kwargs: {"promoted": True, "already": False} | checked)
    code, out, err = run(capsys, "promote", "--ledger", ledger, "--result", digest, "--db", path)
    assert code == 0 and out.startswith("Promoted: the tuning may now be used on this individual, and every change "
                                        "waits for your approval.")
    assert "M1-L1" not in out and digest not in out and not BAD.search(out)
    trust = getattr(getattr(lifecycle, "promotion", None), "TRUST", None) or f"`{mcs_cli.SEAL_VERIFY}`"
    assert out.splitlines()[1].count(trust) == 1                     # what the check proves, said once, second
    code, raw, _ = run(capsys, "promote", "--ledger", ledger, "--result", digest, "--db", path, "--json")
    shown = json.loads(raw)
    assert shown["promoted"] and not set(shown) & {"look", "result_line", "replication_line", "pinned_files", "ok"}


@pytest.mark.parametrize("kind", ("empty", "three"))
def test_the_writing_commands_say_something_true_on_a_first_sparse_use(capsys, tmp_path, kind):
    path = staged(tmp_path, kind)
    for argv, first in ((("session", "--once"), None), (("pause",), "Paused: "),
                        (("resume",), "Resumed. Lifted 1 pause: your pause."), (("session", "--once"), None)):
        code, out, err = run(capsys, *argv, "--db", path)
        assert code == 0 and err == "" and not BAD.search(out), out
        if first:
            assert out.startswith(first)
        else:
            assert out.rstrip().endswith("Done: nothing needed to change.") or "Done:\n" in out


# ---- round 4: every lifecycle situation of the round-3 transcripts, one fact said one way (rv_cli_r3/VERDICT_R3.md) ----

DAY = 86_400.0


def _ids(db, state):
    return [p["id"] for p in proposals(db) if p["state"] == state]


def _stage(base, name):
    """One staged individual per situation of the round-3 reviewer's transcripts (t/s1, s2a-e, s_clock): its path, and
    for "regret" the sentence the session prints after the safety check's rollback."""
    where = base / name
    where.mkdir()
    if name in ("empty", "three", "twentyfive"):
        return staged(where, name), None
    if name == "shared":                                  # round 6: two sources of 12 readings each, 2 and 5 ones
        db = create(where / "individual.sqlite", observe=False)
        evidence.start_epoch(db, "room", T0)
        w = World(db)
        for cam, ones in (("cam-a", 2), ("cam-b", 5)):
            for i in range(12):
                w.add("room", "camera", cam, int(i < ones))
        path = path_of(db)
        db.close()
        return path, None
    if name == "twelve":                                  # M1: a check runs on 12 readings
        db = create(where / "individual.sqlite", observe=False)
        store.set_config(db, {"mcs_plasticity": "propose"}, T0)
        promote_row(db)
        evidence.start_epoch(db, "room", T0)
        w = World(db)
        for i in range(12):
            w.add("room", "camera", "cam-a", int(i % 10 < 3) if i < 10 else 1)
        session(db, T0 + 500)
        path = path_of(db)
        db.close()
        return path, None
    if name in ("not_promoted", "shadow", "off", "leaning"):   # H2, H3: readings that favour another setting
        db, w = world(where, mode={"not_promoted": "propose", "leaning": "shadow"}.get(name, name),
                      promoted=name != "not_promoted")
        if name == "leaning":                             # round-4 M-5 C3: one source leans, not enough to note it
            for i in range(200):
                w.add("room", "camera", "cam-q", int(i % 100 < 13))
        session(db, T0 + 1000)
        path = path_of(db)
        db.close()
        return path, None
    db, w = world(where)
    if name == "two_setups":                              # a second setup, whose word partner gets a tuned setting
        evidence.start_epoch(db, "Kitchen", T0 + 5)
        for i in range(60):
            w.add("Kitchen", "word", "Pal", int(i % 10 < 3))
    t = run_until(db, w, contracts.SUPPORTED)
    note = None
    if name in ("cons_off", "limit_reached", "cons_on_again"):   # round-4 H-A: one waiting, one approved, not kept
        lifecycle.decide(db, _ids(db, contracts.SUPPORTED)[0], "approve", t + 1, variant_name="V1")
        store.set_config(db, {"max_consolidated_rows": 1} if name == "limit_reached" else {"consolidation": False}, t + 2)
        if name == "cons_on_again":                        # round-5 H1: kept again before any session: still ended
            store.set_config(db, {"consolidation": True}, t + 3)
    elif name == "full_history":                          # round-4 M-3: no room left for an approval
        pid = _ids(db, contracts.SUPPORTED)[0]
        history = json.loads(db.execute("SELECT history FROM mcs_proposals WHERE id=?", (pid,)).fetchone()[0])
        size = lifecycle.HISTORY_MAX - 2 * lifecycle.TERMINAL_ROOM - 40
        while len(json.dumps(history + history[-1:], separators=(",", ":"))) < size:  # its last entry, again
            history = history + history[-1:]
        _raw(path_of(db), ("UPDATE mcs_proposals SET history='" + json.dumps(history, separators=(",", ":"))
                           + f"' WHERE id='{pid}'"), keep_triggers=True)
    elif name == "two_setups":                            # every waiting change approved, the word partner's too
        pal = lineage.digest(db, "Kitchen", "word", "Pal")
        for _ in range(12):
            for pid in _ids(db, contracts.SUPPORTED):
                lifecycle.decide(db, pid, "approve", t + 1, variant_name="V1")
                lifecycle.apply(db, pid, t + 2, variant_name="V1")
            if homeostasis.in_force(db, pal) != DEFAULT:
                break
            for i in range(20):
                w.add("Kitchen", "word", "Pal", int(i % 10 < 3))
            t += 100
            session(db, t)
        assert homeostasis.in_force(db, pal) != DEFAULT
    elif name in ("integrity", "hold_all", "clock_back"):
        pid = _ids(db, contracts.SUPPORTED)[0]
        lifecycle.decide(db, pid, "approve", t + 1, variant_name="V1")
        lifecycle.apply(db, pid, t + 2, variant_name="V1")
        finding = {"integrity": sentinel.Finding("registry_integrity", "all", None, 1.0, 0.0),
                   "hold_all": sentinel.Finding("change_rate", "capability", None, 1.0, 3.0)}.get(name)
        if finding:
            note = " ".join(mcs_cli._sentinel_sentences(sentinel.enforce(db, [finding], t + 50), [finding.check]))
    elif name == "approved_paused":                         # M3, M5: one waiting, one approved and held
        sentinel_pause(db, t)
        lifecycle.decide(db, _ids(db, contracts.SUPPORTED)[0], "approve", t + 1, variant_name="V1")
    elif name.startswith("expired"):                      # M4: one undecided and one approved (read at day 31, 38)
        lifecycle.decide(db, _ids(db, contracts.SUPPORTED)[0], "approve", t + 1, variant_name="V1")
    elif name != "supported":
        pid = _ids(db, contracts.SUPPORTED)[0]
        lifecycle.decide(db, pid, "approve", t + 1, variant_name="V1")
        lifecycle.apply(db, pid, t + 2, variant_name="V1")
        scope = next(p["scope"] for p in lifecycle.waiting(db) if p["id"] == pid)
        if name == "retained_rolled_back":                # H1: kept, then rolled back by the owner
            feed(w, registry.ENVELOPE.retained + 8)
            session(db, t + 100)
            assert next(p["state"] for p in proposals(db) if p["id"] == pid) == "retained"
            lifecycle.rollback(db, scope, t + 200, variant_name="V1")
        elif name == "regret":                            # M10: the safety check's rollback, then its cooldown
            latest = homeostasis.revisions(db, scope)[-1]
            done = sentinel.enforce(db, [sentinel.Finding("regret", None, scope, 9.0, 1.0, latest["revision"],
                                                          latest["value"])], t + 100)
            note = " ".join(mcs_cli._sentinel_sentences(done, ["regret"]))
        elif name in ("reverted_pending", "reverted_not_kept"):     # a revert row whose resets a crash left unwritten
            promote_row(db, "revert", t + 100)
            if name == "reverted_not_kept":               # round 6 (M4): not in use and not kept together
                store.set_config(db, {"consolidation": False}, t + 101)
        elif name == "ended_applied":
            with store.write(db):
                lineage.end_proposals(db, {CAP: [pid]})
        elif name == "scope_hold":                        # M7: the sentinel's reversals hold on one source
            sentinel.enforce(db, [sentinel.Finding("reversals", "scope", scope, 2.0, 1.0)], t + 100)
    path = path_of(db)
    db.close()
    if name in ("off_applied", "shadow_applied", "revert_applied"):
        argv = {"off_applied": ("mode", "off"), "shadow_applied": ("mode", "shadow"),
                "revert_applied": ("revert", CAP, "--reason", "testing")}[name]
        assert main(["mcs", *argv, "--db", str(path)]) == 0
    return path, note


def sentinel_pause(db, t):
    with store.write(db):
        db.execute("INSERT INTO mcs_holds(id, target, capability, scope_digest, at, by, reason, cleared_at, cleared_by) "
                   "VALUES(?, 'all', NULL, NULL, ?, 'owner', 'owner_pause', NULL, NULL)",
                   (contracts.HOLD_ID_PREFIX + "ab" * (contracts.HOLD_ID_HEX // 2), t))


SITUATIONS = ("empty", "three", "twelve", "twentyfive", "not_promoted", "shadow", "off", "supported", "approved_paused",
              "expired", "applied", "retained_rolled_back", "regret", "reverted_pending", "ended_applied", "scope_hold",
              "off_applied", "shadow_applied", "revert_applied",
              # round 5 (the round-4 review's M-5): readings not kept (H-A), the integrity rollback, a hold on the
              # tuning, the expiry at day 31 and 38, a tuned word partner in a second setup, a clock set back, a
              # history with no room for an approval
              "cons_off", "limit_reached", "integrity", "hold_all", "expired_day31", "expired_day38", "two_setups",
              "clock_back", "full_history", "leaning",
              # round 6 (the round-5 review's H1): consolidation off, then on again, with no session in between
              "cons_on_again", "reverted_not_kept", "shared")
# Where each situation's commands run, from its latest stored time (a real clock after every stored time, as the
# owner's is): days later, or before it (a clock set back). Default: an hour later.
LATER_BY = {"expired": 38, "expired_day31": 31, "expired_day38": 38, "clock_back": -2}


@pytest.fixture(scope="module")
def situations(tmp_path_factory):
    base = tmp_path_factory.mktemp("situations")
    return {name: _stage(base, name) for name in SITUATIONS}


def _latest(path) -> float:
    with sqlite3.connect(path) as c:
        times = [T0 + 1000]
        for sql in ("SELECT max(updated_at) FROM mcs_proposals", "SELECT max(at) FROM mcs_holds",
                    "SELECT max(applied_at) FROM mcs_profiles"):
            try:
                times.append(c.execute(sql).fetchone()[0] or T0)
            except sqlite3.OperationalError:          # an individual without the Wave 4 tables
                pass
    return max(times)


@contextlib.contextmanager
def at(name, path):
    """The commands of situation `name` at its own time (LATER_BY), and with the kept-readings limit reached where
    the situation says so (consolidation_room 0: the file cannot hold a consolidated row and a check at once)."""
    now = _latest(path) + LATER_BY.get(name.split("/")[0], 1 / 24) * DAY
    saved_time, saved_room = mcs_cli.time, store.consolidation_room
    mcs_cli.time = types.SimpleNamespace(time=lambda: now, gmtime=time.gmtime, strftime=time.strftime)
    if name == "limit_reached":
        store.consolidation_room = lambda *a, **k: 0
    try:
        yield now
    finally:
        mcs_cli.time, store.consolidation_room = saved_time, saved_room


def _copy(tmp_path, path, name):
    import pathlib
    import shutil
    path = pathlib.Path(path)
    target = tmp_path / f"{name}.sqlite"
    for suffix in ("", "-wal", "-shm"):
        if (path.parent / (path.name + suffix)).exists():
            shutil.copy(path.parent / (path.name + suffix), tmp_path / (target.name + suffix))
    return target


def _reads(capsys, path):
    said = {}
    for command in ("status", "plasticity", "deficiencies", "proposals", "history"):
        code, out, err = run(capsys, command, "--db", path)
        assert code == 0 and err == "", (command, err)
        said[command] = out
        code, raw, _ = run(capsys, command, "--db", path, "--json")
        said[command + "_json"] = json.loads(raw)
    return said


WAIT = re.compile(r"until (?:it|each) has had (\d+) (?:more )?readings?")


def _scope_lines(out):
    """{name as printed: its sentence} of `nsf mcs plasticity`."""
    return {line.split(": ", 1)[0]: line.split(": ", 1)[1] for line in out.splitlines()
            if line.startswith("The ") and ": " in line and "' in setup '" in line}


def _block(text, pid):
    """The lines of one proposal in `nsf mcs proposals`."""
    return text.split(pid + ":", 1)[1].split("\n\n", 1)[0] if pid + ":" in text else ""


def contradictions(said, path, now):
    """Where two read commands disagree on one fact: in use or not; how many readings a source still waits; whether the
    standard setting fits; the stage of every open proposal; the pauses; whether any source has a check."""
    found = []
    scopes = {s["scope"]: s for s in said["plasticity_json"]["scopes"]}
    rows = said["proposals_json"]["proposals"]
    text = said["proposals"]
    # in use: a proposal said to be in use is the value the source uses, and the other way round
    for p in rows:
        block = _block(text, p["id"])
        claims = bool(re.search(r"Now (in use|applied and kept|applied)\b", block))
        s = scopes.get(p["scope"])
        actual = bool(p.get("in_force")) and s is not None and s["in_force"] == p["to"] != DEFAULT
        if claims != actual:
            found.append(f"in use: proposals says {claims}, plasticity uses {s and s['in_force']} ({p['state']})")
    tuned = sum(1 for s in scopes.values() if s["in_force"] != DEFAULT)
    said_tuned = re.search(r"(\d+) sources? uses? a tuned setting", said["status"])
    if (int(said_tuned.group(1)) if said_tuned else 0) != tuned:
        found.append(f"in use: status says {said_tuned and said_tuned.group(0)}, plasticity has {tuned}")
    # waiting figure: every figure a source is given is the longest limit change_allowed reports for it
    with store.connect(path) as db:
        for digest, s in scopes.items():
            line = next((v for k, v in _scope_lines(said["plasticity"]).items() if k.lower() == s["name"].lower()), "")
            for n in WAIT.findall(line):
                allowed = homeostasis.change_allowed(db, digest, now)
                left = max([registry.ENVELOPE.dwell - allowed["since_revision"]] * (allowed["since_revision"] is not
                           None and allowed["since_revision"] < registry.ENVELOPE.dwell) +
                           [registry.ENVELOPE.cooldown - allowed["since_rollback"]] * (allowed["since_rollback"] is not
                           None and allowed["since_rollback"] < registry.ENVELOPE.cooldown) + [0])
                if int(n) != left:
                    found.append(f"waiting: plasticity says {n} readings, the limits leave {left}")
    # fits: a shortcoming is never on record where plasticity says the standard fits, and the count of sources whose
    # readings favour another setting is the count plasticity says so of
    for d in said["deficiencies_json"]["deficiencies"]:
        if scopes.get(d["scope"], {}).get("sentence") == mcs_cli.FITS:
            found.append("fits: a shortcoming is on record where plasticity says the standard fits")
    better = sum(1 for s in scopes.values() if s["sentence"].startswith("Another setting fits this one better"))
    favour = re.search(r"The readings of (\d+) sources? favour another setting", said["deficiencies"])
    if favour and int(favour.group(1)) != better:
        found.append(f"fits: deficiencies says {favour.group(0)}; plasticity says so of {better}")
    # stage: every open proposal is given one stage by plasticity, proposals and status: checked, waiting for the
    # owner, approved, or (the tuning not in use, or expired readings not kept: decided here from the file itself)
    # stopped, said with no approve or reject offered
    # The expected stage is decided here from the file alone, by hand, never from the code it checks (round-5 review):
    # the lifecycle's own rules (the pass that acts on the proposal), the history's room in bytes, and per stage the
    # words written out below.
    with store.connect(path) as db:
        cfg = store.config(db)
        live = plasticity.active(db, CAP) and cfg.consolidation and store.consolidation_room(db, cfg) != 0
        raw = {pid: (len(h.encode()), json.loads(h)) for pid, h in db.execute("SELECT id, history FROM mcs_proposals")}
        off_at = db.execute("SELECT max(json_extract(effects, '$.state_version')) FROM deletion_log WHERE "
                            "target_kind='setting' AND target_id='consolidation' AND json_extract(effects, '$.from')=1 "
                            "AND json_extract(effects, '$.to')=0").fetchone()[0]
        held_now = bool(db.execute("SELECT 1 FROM mcs_holds WHERE cleared_at IS NULL").fetchone()) \
            if lineage.present_w4(db) else False
    room = {pid: size + 3 * lifecycle.TERMINAL_ROOM <= lifecycle.HISTORY_MAX for pid, (size, _) in raw.items()}
    day30 = registry.ENVELOPE.expiry_days * DAY

    def hand_stage(p):
        history = raw[p["id"]][1]
        if not live:
            return "stopped"
        if off_at is not None and history and history[0]["state_version"] < off_at:
            return "lapsed"
        moves = [h["at"] for h in history if h["state"] == p["state"]]
        if p["state"] in ("supported", "approved") and moves and now - moves[-1] >= day30:
            return "expiring"
        if p["state"] == "supported" and not room[p["id"]]:
            return "full"
        return {"drafted": "checking", "experimenting": "checking", "supported": "waiting",
                "approved": "approved"}[p["state"]]
    expect = {p["id"]: hand_stage(p) for p in rows
              if p["state"] in ("drafted", "experimenting", "supported", "approved")}
    plasticity_says = {"checking": "NeuroSciFi is checking whether a different setting would fit this one better.",
                       "waiting": "A change for this one waits for your decision (`nsf mcs proposals`).",
                       "approved": "You approved a change for this one; it is not in use yet",
                       "expiring": "A change suggested for this one is past 30 days without your decision",
                       "lapsed": "A change suggested for this one was made before expired readings stopped being kept",
                       "stopped": "A change suggested for this one is ",
                       "full": "A change for this one was shown to you, but its record has no room left"}
    proposals_says = {"checking": "Now being ", "waiting": "Now waiting for your decision",
                      "full": "record has no room left for an approval",
                      "approved": "Now approved, not yet applied", "expiring": "so it can no longer be ",
                      "lapsed": "Now ending: it was made before expired readings stopped being kept on this individual, "
                                "so it can no longer be approved or applied, and it ends at the next"}
    stopped_says = {"drafted": "Now being checked, but the check cannot finish",
                    "experimenting": "Now being checked, but the check cannot finish",
                    "supported": "Now shown to you, but it can no longer be approved",
                    "approved": "Now approved by you, but it will not be put into use"}
    for p in rows:
        stage, block = expect.get(p["id"]), _block(text, p["id"])
        if stage is None:
            continue
        sentence = scopes.get(p["scope"], {}).get("sentence") or ""
        if p["scope"] in scopes and not sentence.startswith(plasticity_says[stage]):
            found.append(f"stage: plasticity says {sentence!r} of a {stage} proposal")
        if stage != "stopped" and proposals_says[stage] not in block:
            found.append(f"stage: proposals does not say {proposals_says[stage]!r} of a {stage} proposal")
        if stage == "stopped" and stopped_says[p["state"]] not in block:
            found.append(f"stage: proposals does not say a {p['state']} proposal cannot go on")
        offered = f"`nsf mcs approve {p['id']}`" in block or f"`nsf mcs reject {p['id']}" in block
        if offered != (stage == "waiting"):
            found.append(f"stage: proposals {'offers' if offered else 'does not offer'} approve or reject ({stage})")
        applies = "the next `nsf mcs session --once` applies it" in block
        if applies != (stage == "approved"):
            found.append(f"stage: proposals {'says' if applies else 'does not say'} the next session applies a {stage} "
                         "proposal")
        if stage == "approved" and held_now and "because changes are paused" not in block:
            found.append("stage: proposals does not say an approved change waits for the pause to be lifted")
        if stage in ("stopped", "lapsed", "expiring") and "If applied" in block:
            found.append(f"stage: proposals previews a {stage} proposal as if it could be applied")
    # where open proposals cannot go on, the applied ones are ended or withdrawn by the same pass (round-5 M7)
    stages = list(expect.values()) + ["stopped"] * (0 if live else sum(p["state"] == "applied" for p in rows))
    for words, stage in ((r"(\d+) suggested changes? waits? for your decision", "waiting"),
                         (r"(\d+) suggested changes? shown to you cannot be approved, because", "full"),
                         (r"(\d+) changes? you approved (?:is|are) not in use yet", "approved"),
                         (r"(\d+) suggested changes? (?:is|are) being checked", "checking"),
                         (r"(\d+) suggested changes? (?:is|are) past 30 days", "expiring"),
                         (r"(\d+) suggested changes? ends? at the next `nsf mcs session --once` and can no "
                          r"longer be approved", "lapsed"),
                         (r"(\d+) suggested changes? on record (?:is|are) (?:withdrawn|ended) at the next", "stopped")):
        figure = re.search(words, said["status"])
        if (int(figure.group(1)) if figure else 0) != stages.count(stage):
            found.append(f"stage: status says {figure and figure.group(0)}; {stages.count(stage)} are {stage}")
    lead = re.match(r"(\d+) proposals? waits? for your decision", text)
    if lead and int(lead.group(1)) != stages.count("waiting"):
        found.append(f"stage: proposals says {lead.group(0)}; {stages.count('waiting')} wait")
    # pauses: a source paused on its own is named by status, and marked by plasticity; a pause in the file is said
    with store.connect(path) as db:
        held = db.execute("SELECT target, scope_digest FROM mcs_holds WHERE cleared_at IS NULL").fetchall() \
            if lineage.present_w4(db) else []
    wide = any(target != "scope" for target, _ in held)
    for target, scope in held:
        s = scopes.get(scope)
        if target == "scope" and not wide and s and (not s["paused"] or f"Changes are paused for {s['name']}"
                                                     not in said["status"]):
            found.append(f"pause: {s['name']} is paused, and status or plasticity does not say so")
    if bool(held) != ("Changes are paused" in said["status"]):
        found.append(f"pause: {len(held)} pauses in the file; status says otherwise")
    if any(s["paused"] for s in scopes.values()) and (wide or not held):
        found.append("pause: plasticity marks a source paused that is not paused on its own")
    # sparse: "no source has enough readings" never stands above a source with a check or a lean
    if said["plasticity"].startswith(mcs_cli.ALL_SPARSE) and any(
            s["sentence"] == mcs_cli.CHECKING or s["sentence"].startswith("Another setting") for s in scopes.values()):
        found.append("sparse: 'No source has enough readings yet' above a source being checked")
    return found


@pytest.mark.parametrize("name", SITUATIONS)
def test_no_two_commands_contradict_each_other(capsys, situations, name):
    """The main check of round 4 (H1, H3, M1, M3, M10): over every situation, the read commands agree on each fact.
    On the round-3 code it found: H1 (retained_rolled_back, off_applied, revert_applied), H3 (not_promoted, shadow),
    M1 (twelve), M3 (supported, approved_paused), M10 (regret)."""
    path, _ = situations[name]
    with at(name, path) as now:
        said = _reads(capsys, path)
        assert contradictions(said, path, now) == [], said["status"] + said["plasticity"] + said["proposals"]
    for command in ("status", "plasticity", "deficiencies", "proposals", "history"):
        assert not BAD.search(said[command]), (command, said[command])


def test_the_safety_check_s_wait_is_the_figure_plasticity_gives(capsys, situations):
    """M10: after the regret rollback the session says 32 more readings, and plasticity said 8."""
    path, note = situations["regret"]
    figure = WAIT.findall(note)
    assert figure == [str(registry.ENVELOPE.cooldown)]
    _, out, _ = run(capsys, "plasticity", "--db", path)
    assert set(WAIT.findall(out)) <= set(figure) and WAIT.findall(out), out


HINT = re.compile(r"`(nsf (?:mcs|config|sweep)\b[^`]*)`")


def _hints(text):
    return {m.group(1) for m in HINT.finditer(text)}


def _typed(capsys, tmp_path, path, hint):
    """`hint` typed exactly as printed (shell words), on a copy: (exit status, stderr)."""
    import shlex
    words = shlex.split(hint)[1:]
    target = _copy(tmp_path, path, "typed")
    try:
        code = main([*words, "--db", str(target)])
    except SystemExit as stop:               # argparse: 0 for --help, 2 for a usage error
        code = stop.code
    err = capsys.readouterr().err
    if code == 0:                            # round 6: the hint did what its sentence says, to what it names
        assert _did(words, target), (hint, "did not do what it says")
    return code, err


def _did(words, target) -> bool:
    """Whether a typed hint did what the product says it does: a cancel withdraws THAT proposal; a rollback rolls back
    THAT source's setting; `nsf config --consolidation` keeps readings again; `--max-consolidated-rows 0` removes the
    limit; anything else (a read, a session, a resume) is held to its exit status."""
    with store.connect(target) as db:
        if words[:2] == ["mcs", "cancel"]:
            return db.execute("SELECT state FROM mcs_proposals WHERE id=?", (words[2],)).fetchone()[0] == "withdrawn"
        if words[:2] == ["mcs", "rollback"]:
            flags = dict(w.split("=", 1) if "=" in w else (w, None) for w in words[2:] if w.startswith("--"))
            rest = [w for w in words[2:] if not w.startswith("--")]
            epoch = flags.get("--epoch") or rest[0]
            root = flags.get("--camera") or flags.get("--partner") or rest[-1]
            channel = "camera" if any(w.startswith("--camera") for w in words) else "word"
            latest = homeostasis.revisions(db, lineage.digest(db, epoch, channel, root))[-1]
            return latest["state"] == "rolled_back"
        if words[:2] == ["config", "--consolidation"]:
            return store.config(db).consolidation is True
        if words[:3] == ["config", "--max-consolidated-rows", "0"]:
            return store.config(db).max_consolidated_rows in (0, None)
    return True


# The hints that may be refused when typed, each with why the refusal is right; every other hint must work (exit 0).
REFUSED_ALLOWED = {
    # none: a hint whose command is refused in the situation it is printed in is a defect of the hint
}


def test_every_command_the_product_prints_works_when_typed(capsys, situations, tmp_path):
    """M6, round-4 M-5: each `nsf mcs ...` the commands print, in every situation, typed exactly as printed, exits 0
    (on round-3 code: the literal ID, --reason CODE, a bare rollback, a name with a leading dash; on round-4 code: an
    approve refused where readings are not kept, a cancel of an ended proposal, a word partner's rollback)."""
    tried = set()
    for name, (path, _) in situations.items():
        with at(name, path):
            texts = list(_reads(capsys, path).values()) + [run(capsys, "predictions", "--db", path)[1]]
            texts.append(run(capsys, "session", "--once", "--db", _copy(tmp_path, path, "session"))[1])
            with store.connect(path) as db:
                for p in proposals(db):
                    if p["state"] == contracts.SUPPORTED:
                        texts += run(capsys, "approve", p["id"], "--db", _copy(tmp_path, path, "approve"))[1:]
            for reason in homeostasis.REFUSALS + ("not_promoted", "not_held", "projection", "segment", "suspected",
                                                  "open_question", "forward_score_fell", "not_kept", "history_full",
                                                  "expired", None):
                texts.append(mcs_cli._refused_words(reason))      # no id known: never a placeholder for one
            for hint in sorted(set().union(*(_hints(t) for t in texts if isinstance(t, str)))):
                code, err = _typed(capsys, tmp_path, path, hint)
                tried.add(" ".join(hint.split()[1:3]))
                assert code == 0 or (code == 2 and hint in REFUSED_ALLOWED), (name, hint, err)
    assert {"mcs " + c for c in ("proposals", "history", "plasticity", "resume", "approve", "reject", "rollback",
                                 "session", "cancel", "inspect")} | {"config --consolidation",
                                                                     "config --max-consolidated-rows"} <= tried, tried


def test_a_name_with_a_leading_dash_is_printed_as_it_can_be_typed(capsys, tmp_path):
    """M6: `--partner -x` failed as typed ("expected one argument"); it is printed `--partner=-x`."""
    said = mcs_cli._rollback_command(("-room", "word", "-x"))
    assert said == "`nsf mcs rollback --epoch=-room --partner=-x`"
    db = create(tmp_path / "dash.sqlite", observe=False)
    evidence.start_epoch(db, "-room", T0)
    World(db).add("-room", "word", "-x", 1)
    path = path_of(db)
    db.close()
    code, err = _typed(capsys, tmp_path, path, said.strip("`"))
    assert code == 2 and "never been changed" in err and "usage:" not in err


def _pass(path, days=0.0):
    """mcs_cli._session (what `nsf mcs session --once` prints) at the latest stored time plus `days`."""
    db = store.open_existing(str(path), graph_migration=False)
    try:
        now = db.execute("SELECT max(updated_at) FROM mcs_proposals").fetchone()[0] or T0 + 1000
        value, lines = mcs_cli._session(db, None, now + days * DAY)
    finally:
        db.close()
    return value, "\n".join(lines)


def test_the_session_does_not_report_a_check_that_never_happens(capsys, situations, tmp_path):
    """H2: propose, not promoted: the sweep opens notes and the same pass closes them; it said every pass "2 sources
    newly noted ...; each is checked on its own new readings"."""
    path = _copy(tmp_path, situations["not_promoted"][0], "np")
    value, out = _pass(path)
    # the sweep opens nothing on an unpromoted tuning (diagnose.sweep, round 6); before, it opened and closed them
    assert value["step"]["closed"] == value["sweep"]["opened"]
    assert "newly noted" not in out and "is checked on its own new readings" not in out
    assert mcs_cli.status.NOT_PROMOTED in out
    _, said, _ = run(capsys, "deficiencies", "--db", path)
    assert said.startswith("No shortcoming is on record.\nShortcomings are kept only while the setting mcs_plasticity "
                           "is propose and the tuning is promoted")


def test_the_session_counts_expiries_by_what_expired(tmp_path, situations):
    """M4: one undecided suggestion and one approval, both 38 days old: it said "2 proposals now expired: not decided
    within 30 days. One you approved ... also expires this way"."""
    _, out = _pass(_copy(tmp_path, situations["expired"][0], "ex"), days=38)
    assert "1 suggestion you had not decided expired after 30 days." in out
    assert ("1 change you approved expired: it could not be put into use within 30 days of your approval." in out)
    assert "not decided within 30 days" not in out and "also expires this way" not in out


def test_the_session_counts_held_checks_only(tmp_path, situations):
    """M5: paused, one waiting and one approved, none being checked: it said "2 suggestions being checked are in
    sources where changes are paused" and counted the approved one again."""
    value, out = _pass(_copy(tmp_path, situations["approved_paused"][0], "ap"))
    assert value["step"]["held"] >= 1
    # the pause's own sentence (round 5: the session names the pauses) says checks keep counting; no check is counted
    assert not re.search(r"\d+ suggestions? being checked", out) and mcs_cli.STILL_COUNTING in out
    assert ("1 change you approved not applied in this pass. It is not in use yet: changes are paused. `nsf mcs "
            "resume` lifts the pause, and the next `nsf mcs session --once` then applies it, if that is within 30 days "
            "of your approval.") in out


# ---- round 4: the error boundary (M11) ----------------------------------------------------------------------------------

def _raw(path, *sql, keep_triggers=False):
    """Damage the file as a fault would, past its checks (its triggers too, unless `keep_triggers`)."""
    with sqlite3.connect(path) as c:
        c.execute("PRAGMA ignore_check_constraints=1")
        for (name,) in c.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall():
            if not keep_triggers:
                c.execute(f'DROP TRIGGER "{name}"')
        for statement in sql:
            c.execute(statement)


@pytest.mark.parametrize("damage, record", [
    ("UPDATE mcs_proposals SET history='[{' WHERE rowid=1", "a suggested change"),
    ("UPDATE meta SET value='\"x\"' WHERE key='birth'", "the birth record"),
    ("UPDATE meta SET value='[1,2]' WHERE key='config'", "the settings")])
def test_a_damaged_record_is_named_never_the_parser_s_text(capsys, situations, tmp_path, damage, record):
    """M11: "nsf: invalid JSON: Expecting property name ..." (a proposal's history) and a traceback (a birth record
    of the wrong shape)."""
    path = _copy(tmp_path, situations["supported"][0], "damaged")
    _raw(path, damage)
    for argv in (("proposals",), ("session", "--once"), ("status",)):
        code, out, err = run(capsys, *argv, "--db", path)
        if code == 0:                  # a command that does not read the damaged record
            continue
        assert (code, out) == (2, "") and err == (f"nsf: This individual's file holds a damaged record ({record}) that "
                                                  "cannot be read; nothing was shown and nothing was changed.\n"), argv
    assert run(capsys, "proposals", "--db", path)[0] == 2


@pytest.mark.parametrize("command", ("proposals", "plasticity"))
def test_a_read_command_that_writes_is_a_fault_of_the_program(capsys, situations, monkeypatch, command):
    """M11: a read command writing by mistake printed "cannot be written (it is read-only)"; a constraint refused on a
    read command printed "refused a change this command tried to write"."""
    real = lifecycle.waiting

    def writes(db, now=None):
        db.execute("UPDATE mcs_holds SET cleared_at=cleared_at")
        return real(db, now)
    monkeypatch.setattr(lifecycle, "waiting", writes)
    with pytest.raises(sqlite3.OperationalError) as raised:
        main(["mcs", command, "--db", str(situations["supported"][0])])
    assert raised.value.sqlite_errorname.startswith("SQLITE_READONLY")
    monkeypatch.setattr(lifecycle, "waiting", lambda db, now=None: (_ for _ in ()).throw(
        coded(sqlite3.IntegrityError, "CHECK constraint failed", "SQLITE_CONSTRAINT_CHECK")))
    with pytest.raises(sqlite3.IntegrityError):
        main(["mcs", command, "--db", str(situations["supported"][0])])


def test_a_refused_promotion_says_the_resets_it_wrote_first(capsys, situations, tmp_path, monkeypatch):
    """M11: pending resets were written, then promote refused, and the owner was told only the refusal."""
    path = _copy(tmp_path, situations["reverted_pending"][0], "promote")
    monkeypatch.setattr(lifecycle, "verify", lambda *a, **k: {"ok": True, "refused": None})

    def refuse(*a, **k):
        raise mcs_cli.ValidationError("That look result cannot promote the tuning.")
    monkeypatch.setattr(lifecycle, "promote", refuse)
    code, out, err = run(capsys, "promote", "--ledger", tmp_path / "l.jsonl", "--result", "ab" * 32, "--db", path)
    assert code == 2 and out == ""
    assert err.startswith("nsf: That look result cannot promote the tuning. Before that, 1 tuned setting went back to "
                          "the standard, because an earlier switch-off or stop of the tuning had left this still to be "
                          "done."), err


def test_promote_passes_the_report_to_both_checks(capsys, tmp_path, monkeypatch):
    """Mutants M32, M33: --report reached neither check end to end in a test."""
    path = staged(tmp_path, "sparse")
    seen = []
    monkeypatch.setattr(lifecycle, "verify", lambda *a, **k: seen.append(("verify", k)) or {"ok": True})
    monkeypatch.setattr(lifecycle, "promote", lambda *a, **k: seen.append(("promote", k)) or
                        {"promoted": True, "already": False})
    code, _, _ = run(capsys, "promote", "--ledger", tmp_path / "l", "--result", "ab" * 32, "--report", tmp_path / "r",
                     "--db", path)
    assert code == 0 and [k.get("report") for _, k in seen] == [str(tmp_path / "r")] * 2


# ---- round 4: the other wording findings, each on the printed output --------------------------------------------------

def test_status_names_each_pause_and_whom_it_covers(capsys, situations):
    """M7: "`nsf mcs status` says why" and status printed only "Changes are paused (1 pause)"."""
    _, out, _ = run(capsys, "status", "--db", situations["scope_hold"][0])
    # round-4 M-1: the source is named
    assert ("Changes are paused for the camera 'cam-a' in setup 'room' only (its suggested changes went back and "
            "forth): nothing new is suggested for it") in out or ("Changes are paused for the camera 'cam-b' in setup "
                                                                  "'room' only (its suggested") in out, out
    _, said, _ = run(capsys, "plasticity", "--db", situations["scope_hold"][0])
    assert said.count("; changes paused for this one (`nsf mcs resume` lifts it)") == 1, said
    _, out, _ = run(capsys, "status", "--db", situations["approved_paused"][0])
    assert "Changes are paused (1 pause: your pause): nothing new is suggested" in out
    assert "changes paused for this one" not in run(capsys, "plasticity", "--db", situations["approved_paused"][0])[1]
    assert "1 change you approved is not in use yet (`nsf mcs proposals`)." in out
    assert "1 suggested change waits for your decision (`nsf mcs proposals`)." in out


def test_a_reverted_tuning_is_not_said_to_be_unapproved(capsys, situations):
    """M9: after a revert, status said "has not been approved for use ... yet"."""
    _, out, _ = run(capsys, "status", "--db", situations["revert_applied"][0])
    assert mcs_cli.status.REVERTED in out and mcs_cli.status.NOT_PROMOTED not in out
    path = situations["reverted_pending"][0]
    _, out, _ = run(capsys, "status", "--db", path)
    assert mcs_cli.status.REVERTED in out and mcs_cli.status.NOT_PROMOTED not in out
    _, out, _ = run(capsys, "status", "--db", situations["not_promoted"][0])
    assert mcs_cli.status.NOT_PROMOTED in out and mcs_cli.status.REVERTED not in out
    _, out, _ = run(capsys, "status", "--db", situations["empty"][0])     # off, never promoted (mutant M39)
    assert mcs_cli.status.NOT_PROMOTED not in out


def test_proposals_ended_where_readings_are_not_kept_say_so(capsys, tmp_path):
    """M8: consolidation off: "ended: a reading left its setup ... it will be checked again" although no reading left."""
    db, w = world(tmp_path)
    t = run_until(db, w, contracts.SUPPORTED)
    store.set_config(db, {"consolidation": False}, t + 1)
    session(db, t + 2)
    path = path_of(db)
    db.close()
    _, out, _ = run(capsys, "proposals", "--db", path)
    assert "Now ended before it could be used, when a reading of its setup left this individual or the individual " \
           "stopped keeping its expired readings; it does not keep them now (consolidation is off), so no change is " \
           "tested or used here while that lasts" in out
    assert "will be checked again" not in out and "Now ended: a reading left its setup" not in out


def test_the_7_14_boundaries_and_the_sparse_lead(monkeypatch):
    """Mutants M01-M04, M07: _fit decides every source's sentence; under 20 readings the odds still decide."""
    import types
    row = lambda n, odds: types.SimpleNamespace(a=n, b=0, posterior=types.SimpleNamespace(log_odds=odds))   # noqa: E731
    assert [mcs_cli._fit(row(n, o)) for n, o in ((19, -1), (20, -1), (20, 0.0), (20, 0.01), (5, 9.0), (19, 0.01))] \
        == ["sparse", "fits", "fits", "leans", "better", "sparse"]
    view = {"mode": "shadow"}
    said = mcs_cli._untuned(None, "d", row(5, 9.0), view, None, 0)
    assert said.startswith("Another setting fits this one better on its readings so far, but no change is suggested "
                           "yet: the setting mcs_plasticity is shadow") and "Its readings are still few (5 readings)" in said
    assert mcs_cli._untuned(None, "d", row(20, 0.01), view, None, 0) == mcs_cli.LEANS


def test_the_in_use_fact(situations):
    """Mutants M08, M09: in use only while its revision is the latest and the belief path uses its value."""
    assert mcs_cli._in_use({"to": 3, "in_force": True, "value_in_force": 3, "value_in_use": 3})
    assert not mcs_cli._in_use({"to": 3, "in_force": True, "value_in_force": 3, "value_in_use": DEFAULT})
    assert not mcs_cli._in_use({"to": 3, "in_force": False, "value_in_force": DEFAULT, "value_in_use": DEFAULT})
    p = {"state": "expired", "history": [{"state": "supported", "at": 1}], "id": "x"}
    assert mcs_cli._where(None, p, {"adapts": True, "active": True}) == \
        "expired: you did not decide it within 30 days"     # M10


def test_the_session_sentences_from_the_pass_s_own_result():
    """Mutants M12, M13, M48: a shadow sweep writes nothing; an applied change is said once; regret words only for
    a regret."""
    base = {"sweep": {"opened": 2, "written": False}, "step": {"active": True}, "sentinel": {}}
    assert mcs_cli._session_sentences(None, base, {}, {}, {}, {}, 0) == []
    p = {"id": "mp_a", "scope": "s", "from": DEFAULT, "to": DEFAULT + 1}
    out = {"sweep": {}, "step": {"active": True, "applied": 1}, "sentinel": {}}
    said = mcs_cli._session_sentences(None, out, {"mp_a": "approved"}, {"mp_a": "applied"}, {"mp_a": (p, None)}, {}, 0)
    assert len(said) == 1 and said[0].startswith("The change you approved for a source is now in use")
    assert "fitted" not in " ".join(mcs_cli._sentinel_sentences({"rolled_back": 1}, []))


def test_a_check_under_a_pause_is_said_to_keep_counting(tmp_path, situations):
    """Mutant M14 (the Q1 sentence): an experimenting proposal under the owner's pause."""
    path = _copy(tmp_path, situations["twelve"][0], "held")
    with store.connect(path) as db:
        sentinel_pause(db, T0 + 600)
    _, out = _pass(path)
    assert ("1 suggestion being checked is in a source where changes are paused: its test kept counting readings, and "
            "a result that falls due is given at the first `nsf mcs session --once` after you resume.") in out


def test_the_preview_says_what_moves():
    """Mutants M18, M19: the next step and the alarm, before and after."""
    def view(decision, suspected):
        return {"factors": {}, "decision": {"decision": decision}, "alarm": {"suspected": suspected}}
    said = mcs_cli._preview_lines({"before": view("act", False), "after": view("ask", True)}, done=True)[0]
    assert "is now to ask you a question (before: act on what it believes)" in said and "alarm in its setup started" in said
    said = mcs_cli._preview_lines({"before": view("act", True), "after": view("act", False)})[0]
    assert "would still be to act on what it believes" in said and "would stop" in said


def test_odds_words_at_their_edges():
    """Mutants M42, M43."""
    import math
    assert mcs_cli._odds(math.log(1000) + 1e-9) == "more than 1000 to 1" and mcs_cli._odds(math.log(999)) == "999.0 to 1"
    assert mcs_cli._odds(0.0) == "1.0 to 1" and mcs_cli._odds(-0.5) == "1 to 1.6"


def test_small_rules_of_the_commands(capsys, tmp_path, situations, monkeypatch):
    """Mutants M23, M27, M31, M35, M45, M50 and the LOW items: each the printed words."""
    assert mcs_cli._one("ROOM", {"Room", "room"}) == "ROOM" and mcs_cli._one("ROOM", {"Room"}) == "Room"
    path = _copy(tmp_path, situations["three"][0], "small")
    run(capsys, "pause", "--db", path)
    code, out, _ = run(capsys, "pause", "--db", path)
    with store.connect(path) as db:
        assert db.execute("SELECT count(*) FROM mcs_holds WHERE cleared_at IS NULL").fetchone()[0] == 1
    assert out.startswith("Already paused.")
    code, out, _ = run(capsys, "resume", "--db", path)
    assert "If a result fell due while changes were paused, it is given" in out
    view = {"mode": "propose", "promoted": True, "reverted": False, "adapts": False, "why": "consolidation is off"}
    assert mcs_cli._not_suggested(None, "d", None, view, None, 0) == ("expired readings are not kept on this "
                                                                      "individual (consolidation is off)")
    assert "Tuning does not run" not in run(capsys, "status", "--db", staged(tmp_path, "empty"))[1]
    rev = _copy(tmp_path, situations["revert_applied"][0], "rev")
    code, out, _ = run(capsys, "revert", CAP, "--reason", "testing", "--db", rev)
    assert code == 0 and out.startswith("Already switched back: the tuning was stopped before, so there is nothing "
                                        "further to do.")
    monkeypatch.setattr(store, "config", lambda db: (_ for _ in ()).throw(RuntimeError("a fault")))
    with pytest.raises(RuntimeError):
        main(["mcs", "status", "--db", str(path)])


def test_mode_never_says_nothing_changed_beside_what_it_changed(capsys, tmp_path, situations):
    """LOW: "...was already propose; nothing changed." then "1 tuned setting went back ..." (a revert's resets left)."""
    path = _copy(tmp_path, situations["reverted_pending"][0], "mode")
    code, out, _ = run(capsys, "mode", "propose", "--db", path)
    assert out.startswith("The setting mcs_plasticity was already propose.\n") and "nothing changed" not in out
    assert "1 tuned setting went back to the standard" in out


def test_rollback_says_what_follows_and_plasticity_takes_names_as_shown(capsys, situations, tmp_path):
    path = _copy(tmp_path, situations["applied"][0], "rb")
    _, out, _ = run(capsys, "plasticity", "--db", path)
    command = re.search(r"`nsf mcs (rollback [^`]+)` undoes it", out).group(1)
    code, out, _ = run(capsys, *command.split(), "--db", path)
    assert code == 0 and re.match(r"Rolled back: that source now uses 10 % \(the standard\) again\. \d+ % is not "
                                  r"suggested again for it until its readings start a new stretch, and nothing new is "
                                  r"suggested for it until it has had 32 more readings\.", out), out
    code, out, _ = run(capsys, "history", "--db", path)
    lines = out.splitlines()
    assert lines[0].endswith("in the order they were made:") and "changed to" in lines[1] and "rolled back" in lines[2]
    assert run(capsys, "plasticity", "--epoch", "ROOM", "--db", path)[0] == 0
    code, _, err = run(capsys, "plasticity", "--epoch", "LIVING ROOM'S $X", "--db", path)
    assert code == 2 and err.startswith("nsf: There is no setup called 'LIVING ROOM'S $X' in this individual;")


def test_deficiencies_never_claim_the_standard_fits(capsys, situations):
    """H3 and the LOW item on a candidate equal to the value in force."""
    for name, (path, _) in situations.items():
        _, out, _ = run(capsys, "deficiencies", "--db", path)
        assert "the standard setting fits" not in out and not BAD.search(out), name
    # round 6 (the critic's ruling Q10): the apply closes its note, which is said with why
    _, out, _ = run(capsys, "deficiencies", "--db", situations["applied"][0])
    assert re.search(r"Earlier notes, now closed: [^\n]*1 because the change it led to was put into use", out), out
    _, out, _ = run(capsys, "deficiencies", "--db", situations["reverted_pending"][0])    # round-5 M7: 10 % in use
    assert "that is now its setting on record" not in out and "that is the setting it uses now" not in out
    assert mcs_cli.CLOSE_WORDS.keys() == set(contracts.DEFICIENCY_CLOSE_REASONS)


def test_every_help_explains_its_arguments_and_the_exit_codes(capsys):
    """LOW: --help had no argument help, raw reason codes, no exit codes, and `approve` promised an apply."""
    for command in ("status", "plasticity", "proposals", "approve", "reject", "cancel", "rollback", "promote", "revert",
                    "mode", "session", "pause", "resume"):
        with pytest.raises(SystemExit):
            main(["mcs", command, "--help"])
        out = " ".join(capsys.readouterr().out.split())
        assert "exit status: 0 done; 2 refused" in out and "1 an internal error" in out, command
        if command == "reject":
            assert "not_now: now is not the time for this change" in out
        if command == "revert":
            assert "worse_results: the results got worse" in out
        if command == "approve":
            assert "and apply it" not in out and "if the checks made before any change allow it" in out


def test_a_tuned_value_is_not_in_use_in_shadow_and_off_says_nothing_of_kept_readings(capsys, tmp_path):
    """Mutants M37 (in use read from the promotion alone) and M45 (the not-kept sentence with the setting off)."""
    db, w, t = applied_world(tmp_path)
    store.set_config(db, {"mcs_plasticity": "shadow"}, t + 1)       # its resets not yet written (a crash)
    path = path_of(db)
    db.close()
    _, out, _ = run(capsys, "status", "--db", path)
    assert "uses a tuned setting" not in out and "1 tuned setting on record is reset at the next" in out
    db = create(tmp_path / "off.sqlite", observe=False)
    store.set_config(db, {"consolidation": False}, T0)
    path = path_of(db)
    db.close()
    _, out, _ = run(capsys, "status", "--db", path)
    assert "MCS only measures now" in out and "Tuning does not run" not in out


# ---- round 5: the round-4 review's H-B, M-2, M-3, M-4, M-7, M-8, M-9 ---------------------------------------------------

def _dump(path):
    with sqlite3.connect(path) as c:
        return "\n".join(c.iterdump())


def _states(path):
    with store.connect(path) as db:
        return {p["id"]: p["state"] for p in proposals(db)}


def _later_step(monkeypatch, command):
    """A failure injected in a step after the command's first commit: (situation, argv, failure, check of the part
    done on the file)."""
    busy = coded(sqlite3.OperationalError, "database is locked", "SQLITE_BUSY")
    full = coded(sqlite3.OperationalError, "database or disk is full", "SQLITE_FULL")

    def raising(error):
        def fail(*a, **k):
            raise error
        return fail
    if command == "approve":             # decide commits; the apply fails
        monkeypatch.setattr(lifecycle, "apply", raising(busy))
        return "supported", busy, lambda path, before: "approved" in set(_states(path).values()) - set(before.values())
    if command == "mode":                # the setting is written; the resets fail
        monkeypatch.setattr(lifecycle, "stand_down", raising(full))
        return "applied", full, lambda path, before: store.config(store.connect(path)).mcs_plasticity == "off"
    if command == "revert":              # the revert row is written; the resets fail
        monkeypatch.setattr(lifecycle, "stand_down", raising(busy))
        return "applied", busy, lambda path, before: store.connect(path).execute(
            "SELECT decision FROM improvement_ledger ORDER BY id DESC LIMIT 1").fetchone()[0] == "revert"
    if command == "promote":             # the resets an earlier revert left are written; the promotion fails
        monkeypatch.setattr(lifecycle, "verify", lambda *a, **k: {"ok": True})
        monkeypatch.setattr(lifecycle, "promote", raising(full))
        return "reverted_pending", full, lambda path, before: not any(lifecycle.resets_pending(store.connect(path))
                                                                      .values())
    monkeypatch.setattr(lifecycle, "step", raising(busy))   # session: the sweep writes its notes; the step fails
    # (an unpromoted tuning opens no note since the lifecycle lane's round 6, so a promoted one with its notes gone)
    return "twentyfive", busy, lambda path, before: store.connect(path).execute(
        "SELECT count(*) FROM mcs_deficiencies").fetchone()[0] > 0


ARGV = {"approve": None, "mode": ("mode", "off"), "revert": ("revert", CAP, "--reason", "testing"),
        "promote": ("promote", "--ledger", "x", "--result", "0" * 64), "session": ("session", "--once")}


@pytest.mark.parametrize("command", ARGV)
def test_a_command_that_fails_after_part_of_it_was_written_says_so(capsys, situations, tmp_path, monkeypatch,
                                                                    command):
    """H-B: approve, mode, promote, revert and session --once commit in several transactions; a failure after the first
    said "nothing was changed" when the setting, the approval or the revert row was already written."""
    name, error, part = _later_step(monkeypatch, command)
    path = _copy(tmp_path, situations[name][0], "partial")
    before = _states(path)
    if command == "session":
        _raw(path, "DELETE FROM mcs_deficiencies")
    argv = ARGV[command] or ("approve", next(pid for pid, s in before.items() if s == contracts.SUPPORTED))
    with at(name, path):
        code, out, err = run(capsys, *argv, "--db", path)
    head = mcs_cli.DATABASE_WORDS[error.sqlite_errorname[len("SQLITE_"):]].split("; nothing", 1)[0]
    assert (code, out) == (2, "") and err == f"nsf: {head}. {mcs_cli.PART_DONE}\n", err
    assert "nothing was changed" not in err and part(path, before)


@pytest.mark.parametrize("command", ARGV)
def test_a_command_that_fails_before_writing_anything_still_says_nothing_changed(capsys, situations, tmp_path,
                                                                                  monkeypatch, command):
    """H-B, the other side: the first write fails, so nothing changed, and the file is as it was."""
    busy = coded(sqlite3.OperationalError, "database is locked", "SQLITE_BUSY")

    def fail(*a, **k):
        raise busy
    name = {"approve": "supported", "mode": "applied", "revert": "applied", "promote": "reverted_pending",
            "session": "supported"}[command]
    monkeypatch.setattr(store, "write", fail)
    monkeypatch.setattr(lifecycle, "verify", lambda *a, **k: {"ok": True})
    path = _copy(tmp_path, situations[name][0], "first")
    before = _dump(path)
    argv = ARGV[command] or ("approve", next(pid for pid, s in _states(path).items() if s == contracts.SUPPORTED))
    with at(name, path):
        code, out, err = run(capsys, *argv, "--db", path)
    assert (code, out, err) == (2, "", "nsf: " + mcs_cli.BUSY + "\n") and _dump(path) == before


def test_refusals_say_where_a_proposal_stands_as_proposals_does(capsys, situations, tmp_path):
    """M-2: an approved change that expired, then approve or cancel, said "That proposal is expired: not decided within
    30 days" (lifecycle's state words) where `proposals` says "you approved it"."""
    path = _copy(tmp_path, situations["expired"][0], "m2")
    with at("expired", path):
        assert run(capsys, "session", "--once", "--db", path)[0] == 0
        approved = next(pid for pid, s in _states(path).items() if s == "expired" and pid not in
                        [p["id"] for p in proposals(store.connect(path)) if not _was_approved_row(p)])
        _, said, _ = run(capsys, "proposals", "--db", path)
        where = re.search(rf"{approved}: [^\n]*Now (expired: you approved it[^\n]*?)\.\n", said).group(1)
        for decision in ("approve", "cancel"):
            code, out, err = run(capsys, decision, approved, "--db", path)
            assert code == 2 and where in err and "not decided within 30 days" not in err, err


def _was_approved_row(p):
    return any(h.get("state") == "approved" for h in p["history"])


def test_an_approval_with_no_room_left_gives_the_real_id_and_proposals_offers_none(capsys, situations, tmp_path):
    """M-3: "cancel it (`nsf mcs cancel ID`)" reached the owner, and `proposals` still offered the approve."""
    path = _copy(tmp_path, situations["full_history"][0], "m3")
    pid = next(p["id"] for p in lifecycle.waiting(store.connect(path)) if p["state"] == contracts.SUPPORTED
               and not p["room"])
    with at("full_history", path):
        _, said, _ = run(capsys, "proposals", "--db", path)
        assert f"`nsf mcs approve {pid}`" not in said and mcs_cli.NO_ROOM.format(pid=pid) in said
        code, out, err = run(capsys, "approve", pid, "--db", path)
    assert code == 2 and err == f"nsf: {mcs_cli.NO_ROOM.format(pid=pid)} Nothing was changed.\n"
    assert "ID`" not in err and "decided too many times" not in err


def test_a_setup_the_belief_path_cannot_read_is_said_so(capsys, situations, monkeypatch):
    """M-4: plasticity said "There are no readings ... yet" and dropped the tuned source's rollback command; status
    exited with the belief path's own words."""
    path = situations["applied"][0]

    def refuse(*a, **k):
        raise beliefs.ValidationError("a damaged change record")
    monkeypatch.setattr(beliefs, "changes", refuse)
    with at("applied", path):
        code, out, err = run(capsys, "plasticity", "--db", path)
        assert code == 0 and mcs_cli.NOTHING_YET not in out and "setup 'room' cannot be read" in out, out + err
        # round-5 M6: the rollback it printed failed when typed ("nsf: injected"), and ALL_SPARSE opened it
        assert "`nsf mcs rollback" not in out and "uses a tuned setting, 20 %; it can be undone once" in out
        assert mcs_cli.ALL_SPARSE not in out
        said = [run(capsys, "rollback", "--epoch", "room", "--camera", cam, "--db", path)[2] for cam in ("cam-a", "cam-b")]
        assert f"nsf: {mcs_cli.UNREADABLE_SETUP}\n" in said and all(
            e == f"nsf: {mcs_cli.UNREADABLE_SETUP}\n" or "never been changed" in e for e in said), said
        code, out, err = run(capsys, "proposals", "--db", path)
        assert code == 0 and err == "" and "damaged change record" not in out, err
        code, out, err = run(capsys, "status", "--db", path)
    assert code == 2 and err == f"nsf: {mcs_cli.UNREADABLE_STATUS}\n" and "damaged change record" not in err


def test_operating_system_errors_are_plain_only_at_the_open(capsys, situations, tmp_path, monkeypatch):
    """M-8: a FileNotFoundError inside a command printed "No instance at <the existing file>"; `--as-of 1e30` printed
    "number out of range: timestamp out of range for platform time_t"."""
    with pytest.raises(SystemExit) as stop:
        main(["mcs", "competencies", "--as-of", "1e30", "--db", str(situations["applied"][0])])
    assert stop.value.code == 2 and "expected a date between the years 1 and 9999, got '1e30'" in \
        capsys.readouterr().err
    code, _, err = run(capsys, "status", "--db", tmp_path / "none.sqlite")
    assert code == 2 and err.startswith(f"nsf: No instance at {tmp_path / 'none.sqlite'}")

    def missing(*a, **k):
        raise FileNotFoundError(2, "No such file or directory", "x")
    monkeypatch.setattr(lifecycle, "waiting", missing)
    with pytest.raises(FileNotFoundError):
        main(["mcs", "proposals", "--db", str(situations["applied"][0])])


# Valid JSON of a wrong shape for each record: not its own shape (an object whose keys are optional, `{}`; an empty
# history, `[]`, which an ended row has).
WRONG_SHAPES = [(table, column, record, commands, value) for table, column, record, commands in (
    ("mcs_proposals", "basis", "a suggested change", ("proposals", "plasticity", "approve")),
    ("mcs_proposals", "history", "a suggested change", ("proposals", "plasticity", "approve")),
    ("mcs_deficiencies", "measure", "a note that another setting may fit better", ("deficiencies", "approve")),
    ("mcs_profiles", "basis", "a change of setting", ("approve",))) for value in ("[]", '"x"', "1", "{}", "[1]")
    if not (value == "{}" and column == "basis") and not (value == "[]" and column == "history")]


@pytest.mark.parametrize("table, column, record, commands, value", WRONG_SHAPES)
def test_a_record_of_the_wrong_shape_is_named_as_damaged(capsys, situations, tmp_path, table, column, record,
                                                         commands, value):
    """M-9: valid JSON of the wrong shape gave a traceback (deficiencies: KeyError 'to_index') or a false "refused
    write", sometimes after a commit."""
    path = _copy(tmp_path, situations["applied"][0], "shape")
    _raw(path, f"UPDATE {table} SET {column}='{value}' WHERE rowid=(SELECT min(rowid) FROM {table})")
    before = _dump(path)
    for command in commands:
        argv = (command,) if command != "approve" else ("approve", "mp_" + "0" * 32)
        with at("applied", path):
            code, out, err = run(capsys, *argv, "--db", path)
        said = f"nsf: This individual's file holds a damaged record ({record}) that cannot be read; nothing was shown " \
               "and nothing was changed.\n"
        assert (code, out, err) == (2, "", said), (command, err)
    assert _dump(path) == before


def test_mode_propose_says_nothing_is_suggested_before_promotion_and_revert_says_what_it_stopped(capsys, situations,
                                                                                               tmp_path):
    """M-7, and the LOW on `revert` of a tuning never promoted ("Reverted: the tuning is no longer used")."""
    path = _copy(tmp_path, situations["not_promoted"][0], "m7")
    _, out, _ = run(capsys, "mode", "propose", "--db", path)
    assert mcs_cli.status.NOT_PROMOTED in out
    _, out, _ = run(capsys, "revert", CAP, "--reason", "testing", "--db", path)
    assert out.startswith("Recorded: the tuning is stopped on this individual. It had not been promoted, so nothing "
                          "of it was in use.") and "no longer used" not in out
    _, out, _ = run(capsys, "mode", "propose", "--db", path)
    assert mcs_cli.status.REVERTED in out


def test_a_refusal_after_part_of_a_command_was_written_says_so(capsys, situations, tmp_path, monkeypatch):
    """H-B for a refusal (not a database error): the approval is recorded, then the apply refuses."""
    def refuse(*a, **k):
        raise lifecycle.Conflict("the proposal changed while it was applied; nothing was applied")
    monkeypatch.setattr(lifecycle, "apply", refuse)
    path = _copy(tmp_path, situations["supported"][0], "refused")
    pid = next(p for p, s in _states(path).items() if s == contracts.SUPPORTED)
    with at("supported", path):
        code, _, err = run(capsys, "approve", pid, "--db", path)
    assert code == 2 and err == ("nsf: the proposal changed while it was applied; nothing was applied. "
                                 + mcs_cli.PART_DONE + "\n")
    assert _states(path)[pid] == "approved"


def test_readings_not_kept_leave_no_preview_and_the_approve_refusal_has_one_colon(capsys, situations, tmp_path):
    """H-A and the LOW double colon: "cannot be approved now: expired readings are not kept: consolidation is off"; a
    preview ("If applied ...") of a change that can no longer be applied."""
    path = _copy(tmp_path, situations["cons_off"][0], "colon")
    pid = next(p for p, s in _states(path).items() if s == contracts.SUPPORTED)
    with at("cons_off", path):
        assert "If applied" not in run(capsys, "proposals", "--db", path)[1]
        code, _, err = run(capsys, "approve", pid, "--db", path)
    assert code == 2 and "(consolidation is off)" in err and ": consolidation is off" not in err


def test_odds_of_about_one_to_one_favour_nothing_and_one_setup_shows_its_own_lead(capsys, situations):
    """LOW: "favour the change by odds of 1.0 to 1"; `plasticity --epoch Kitchen` kept the whole individual's counts."""
    assert mcs_cli._forward_words(0.0) == mcs_cli._forward_words(0.04) == \
        "do not favour the change or go against it yet (odds about 1 to 1)"
    assert mcs_cli._forward_words(math.log(2)).startswith("favour the change by odds of 2.0 to 1")
    assert mcs_cli._forward_words(-math.log(2)).startswith("go against the change so far (odds of 1 to 2.0)")
    path = situations["two_setups"][0]
    with at("two_setups", path):
        whole = run(capsys, "plasticity", "--db", path)[1]
        one = run(capsys, "plasticity", "--epoch", "Kitchen", "--db", path)[1]
    assert re.search(r"\d sources use a tuned setting", whole) and not re.search(r"sources? uses? a tuned setting", one)
    assert "Only setup 'Kitchen' is shown" in one and "cam-a" not in one


# ---- round 6: the round-5 review's H1, M4, M5 ---------------------------------------------------------------------------

def test_suggestions_made_before_consolidation_went_off_stay_ended_when_it_is_on_again(capsys, situations, tmp_path):
    """H1: consolidation off, then on again with no session between: status said "1 suggested change waits for your
    decision", proposals offered the approve that lifecycle then refused (LAPSED), and the hint promised "`nsf config
    --consolidation` keeps them again"."""
    path = _copy(tmp_path, situations["cons_on_again"][0], "h1")
    pid = next(p for p, s in _states(path).items() if s == contracts.SUPPORTED)
    with at("cons_on_again", path):
        said = _reads(capsys, path)
        assert "waits for your decision" not in said["status"] and "keeps them again" not in said["status"]
        assert re.search(r"\d suggested changes? ends? at the next `nsf mcs session --once` and can no "
                         r"longer be approved, because (?:it was|they were) made before expired readings stopped being "
                         r"kept", said["status"]), said["status"]
        assert f"`nsf mcs approve {pid}`" not in said["proposals"] and "If applied" not in said["proposals"]
        assert said["proposals"].startswith("0 proposals wait for your decision")
        before = _dump(path)
        code, out, err = run(capsys, "approve", pid, "--db", path)
        assert (code, out) == (2, "") and err.startswith("nsf: This suggestion cannot be approved now: it is ending: it was made "
                                                         "before expired readings stopped being kept") and "\n" == err[-1]
        assert _dump(path) == before and lifecycle.LAPSED not in err
        code, out, _ = run(capsys, "session", "--once", "--db", path)
    assert code == 0 and re.search(r"\d suggestions? still open ended, because (?:it was|they were) made before "
                                   r"expired readings stopped being kept on this individual", out), out
    assert "(consolidation is off)" not in out and "or used" not in out
    assert _states(path)[pid] == "ended"


def test_the_hint_on_turning_consolidation_on_again_says_what_it_does(capsys, situations):
    """H1: "(`nsf config --consolidation` keeps them again)" promised a rescue that does not happen."""
    out = run(capsys, "status", "--db", situations["cons_off"][0])[1]
    assert "`nsf config --consolidation` keeps readings again from now on; new suggestions are then checked on new " \
           "readings" in out and "turning consolidation on again does not keep them" in out
    assert "keeps them again" not in out


# The commands that read the Wave 4 tables: each refuses a damaged record of them by its kind, and writes nothing.
W4_COMMANDS = (("status",), ("plasticity",), ("deficiencies",), ("proposals",), ("history",), ("session", "--once"),
               ("approve", "mp_" + "0" * 32), ("mode", "off"), ("pause",), ("resume",))
HOLD = ("INSERT INTO mcs_holds(id, target, capability, scope_digest, at, by, reason, cleared_at, cleared_by) VALUES('"
        + contracts.HOLD_ID_PREFIX + "cd" * (contracts.HOLD_ID_HEX // 2) + "', 'all', NULL, NULL, {at}, 'owner', "
        "'owner_pause', {cleared}, NULL)")
NESTED_DAMAGE = [
    # the reviewer's cases (rv_cli_r5/hb/a4_damage.out, a4b_approve.out, a6_approve_partial.out)
    ("UPDATE mcs_profiles SET basis=json_set(basis, '$.a', json('null'))", "a change of setting"),
    ("UPDATE mcs_proposals SET history=json_remove(history, '$[0].state') WHERE history != '[]'", "a suggested change"),
    ("UPDATE mcs_proposals SET history=json_set(history, '$[0].at', 'yesterday') WHERE history != '[]'",
     "a suggested change"),
    ("UPDATE mcs_proposals SET history=json_set(history, '$[0].state', 5) WHERE history != '[]'", "a suggested change"),
    ("UPDATE mcs_proposals SET basis=json_remove(basis, '$.segment_start')", "a suggested change"),
    ("UPDATE mcs_deficiencies SET measure=json_set(measure, '$.to_index', 999)",
     "a note that another setting may fit better"),
    ("UPDATE mcs_deficiencies SET measure=json_set(measure, '$.to_index', -1)",
     "a note that another setting may fit better"),
    # this round's own
    ("UPDATE mcs_profiles SET basis=json_remove(basis, '$.segment_start')", "a change of setting"),
    ("UPDATE mcs_profiles SET basis=json_set(basis, '$.b', -1)", "a change of setting"),
    ("UPDATE mcs_profiles SET basis=json_set(basis, '$.a', 1.5)", "a change of setting"),
    ("UPDATE mcs_profiles SET value_index=99", "a change of setting"),
    ("UPDATE mcs_profiles SET applied_at='x'", "a change of setting"),
    ("UPDATE mcs_profiles SET revision='x'", "a change of setting"),
    ("UPDATE mcs_proposals SET history=json_remove(history, '$[0].state_version') WHERE history != '[]'",
     "a suggested change"),
    ("UPDATE mcs_proposals SET history=json_set(history, '$[0].outcome', 5) WHERE history != '[]'",
     "a suggested change"),
    ("UPDATE mcs_proposals SET history=json_set(history, '$[0].at', -5) WHERE history != '[]'", "a suggested change"),
    ("UPDATE mcs_proposals SET basis=json_set(basis, '$.forward_score', 'x') WHERE state != 'ended'",
     "a suggested change"),
    ("UPDATE mcs_proposals SET basis=json_set(basis, '$.last_a', json('null')) WHERE state != 'ended'",
     "a suggested change"),
    ("UPDATE mcs_proposals SET basis=json_set(basis, '$.paused', 7) WHERE state != 'ended'", "a suggested change"),
    ("UPDATE mcs_proposals SET basis=json_set(basis, '$.due', 5) WHERE state != 'ended'", "a suggested change"),
    ("UPDATE mcs_proposals SET basis=json_set(basis, '$.due_f', 'x') WHERE state != 'ended'", "a suggested change"),
    ("UPDATE mcs_proposals SET to_index=99", "a suggested change"),
    ("UPDATE mcs_proposals SET from_index='x'", "a suggested change"),
    ("UPDATE mcs_proposals SET updated_at='x'", "a suggested change"),
    ("UPDATE mcs_deficiencies SET measure=json_set(measure, '$.variant', 5)", "a note that another setting may fit better"),
    ("UPDATE mcs_deficiencies SET measure=json_remove(measure, '$.a')", "a note that another setting may fit better"),
    ("UPDATE mcs_deficiencies SET opened_at='x'", "a note that another setting may fit better"),
    (HOLD.format(at="'x'", cleared="NULL"), "a pause"),
    (HOLD.format(at=T0, cleared="'later'"), "a pause")]


@pytest.mark.parametrize("damage, record", NESTED_DAMAGE)
def test_a_damaged_record_below_the_top_level_is_named_and_nothing_is_written(capsys, situations, tmp_path, damage,
                                                                               record):
    """M5: below the top level of a record nothing was checked: `approve` committed the decision and the apply, then
    the safety check raised (exit 1, a traceback, no part-done sentence); `session --once` and `deficiencies` exited 1;
    `deficiencies` printed "30 % may fit better" for an index of -1; a history state of 5 was called a refused write."""
    path = _copy(tmp_path, situations["applied"][0], "nested")
    said = f"nsf: This individual's file holds a damaged record ({record}) that cannot be read; nothing was shown " \
           "and nothing was changed.\n"
    with at("applied", path):            # its time read before the damage (a time in words has no order)
        _raw(path, damage)
        before = _dump(path)
        for argv in W4_COMMANDS:
            code, out, err = run(capsys, *argv, "--db", path)
            assert (code, out, err) == (2, "", said), (argv, err)
    assert _dump(path) == before


def test_a_stored_prediction_s_chance_is_checked_below_the_top_level(tmp_path):
    """M5: `inspect` raised TypeError on {"p": "x"} and printed "chance 2.00" for {"p": 2}."""
    with sqlite3.connect(tmp_path / "p.sqlite") as c:
        c.execute("CREATE TABLE mcs_predictions(distribution TEXT, outcome TEXT)")
        for distribution, outcome, bad in (('{"p": 0.3}', '{"value": 1}', False), ('{"p": 1}', None, False),
                                           ('{"p": "x"}', None, True), ('{"p": 2}', None, True),
                                           ('{"p": 0.3}', '{"value": 3}', True), ('{"llr": "x"}', None, True)):
            c.execute("DELETE FROM mcs_predictions")
            c.execute("INSERT INTO mcs_predictions VALUES(?, ?)", (distribution, outcome))
            assert mcs_cli._misshapen(c, "mcs_predictions") is bad, (distribution, outcome)


def test_a_new_word_in_a_record_is_not_called_damage(capsys, situations, tmp_path):
    """M5, the other side: a word a later version writes (a history reason, a `due` outcome) is read neutrally, and a
    key no command reads is left alone."""
    path = _copy(tmp_path, situations["applied"][0], "words")
    _raw(path, "UPDATE mcs_proposals SET history=json_set(history, '$[0].reason', 'a_later_word') WHERE history != '[]'",
         "UPDATE mcs_proposals SET basis=json_set(basis, '$.due', 'supported', '$.due_f', 2.5, '$.later', 'x') WHERE "
         "state != 'ended'")
    with at("applied", path):
        for argv in (("status",), ("plasticity",), ("proposals",), ("deficiencies",), ("history",)):
            code, out, err = run(capsys, *argv, "--db", path)
            assert code == 0 and err == "" and not BAD.search(out), (argv, err)


# The lifecycle's own refusal sentences: the owner never meets one, because the command decides every refusal first.
def _lifecycle_words():
    return [lifecycle.LAPSED, lifecycle.NOT_ACTIVE, lifecycle.EXPIRED_UNDECIDED, "not waiting for your decision; only",
            "there is nothing to cancel.", lifecycle.NOT_KEPT.split("{")[0], lifecycle.TOO_MANY.split("{")[0]]


def decision_table(capsys, situations, tmp_path):
    """Every staged situation x every proposal x every decision: (situation, state, stage words, decision, what the
    command did (exit status), what lifecycle.decide does on a copy (accepted or its refusal), the command's line)."""
    table = []
    for name, (path, _) in situations.items():
        with at(name, path) as now:
            with store.connect(path) as db:
                rows = [(p["id"], p["state"]) for p in proposals(db)]
            for pid, state in rows:
                for decision in ("approve", "reject", "cancel"):
                    argv = (decision, pid) + (("--reason", "not_now") if decision == "reject" else ())
                    code, _, err = run(capsys, *argv, "--db", _copy(tmp_path, path, "by_command"))
                    other = _copy(tmp_path, path, "by_lifecycle")
                    db = store.open_existing(str(other), graph_migration=False)
                    try:
                        lifecycle.decide(db, pid, decision, now, variant_name=mcs_cli.VARIANT,
                                         reason="not_now" if decision == "reject" else None)
                        verdict = "accepted"
                    except (mcs_cli.Conflict, mcs_cli.NotFound) as error:
                        verdict = f"refused: {error}"
                    finally:
                        db.close()
                    table.append((name, state, decision, code, verdict, err.strip()))
    return table


def test_every_refusal_of_a_decision_is_the_command_s_own_and_agrees_with_the_lifecycle(capsys, situations, tmp_path):
    """M4: `_refusal` let four cases through to lifecycle.decide's own words (lapsed, not active, not active and not
    kept, 30 days or more). Over every state of every staged situation and every decision, the command refuses exactly
    when lifecycle.decide would, and always in its own words."""
    table = decision_table(capsys, situations, tmp_path)
    assert {d for _, _, d, _, _, _ in table} == {"approve", "reject", "cancel"} and len(table) > 100
    for name, state, decision, code, verdict, err in table:
        assert (code == 0) == (verdict == "accepted"), (name, state, decision, code, verdict, err)
        assert code in (0, 2) and not any(words in err for words in _lifecycle_words()), (name, state, decision, err)


def test_the_words_for_what_migration_26_and_the_rulings_add(capsys, situations, tmp_path):
    """Item 6: a decided outcome waiting to be recorded (`due`), an applied change withdrawn at a segment end
    (`segment_ended`, the reset it wrote), each said in plain words, never the stored word."""
    path = _copy(tmp_path, situations["twelve"][0], "due")
    pid = next(p for p, s in _states(path).items() if s == "experimenting")
    _raw(path, f"UPDATE mcs_proposals SET basis=json_set(basis, '$.due', 'supported', '$.due_f', 2.5) WHERE id='{pid}'")
    with at("twelve", path):
        out = run(capsys, "proposals", "--db", path)[1]
    assert "Its check is finished: its new readings support the change, so it will be shown to you for your " \
           "decision. That result is fixed; it is recorded at the next `nsf mcs session --once` that has room" in out
    p = {"id": "mp_x", "state": "withdrawn", "scope": "s", "history": [{"state": "applied", "at": 1},
                                                                         {"state": "withdrawn", "at": 2,
                                                                          "reason": "segment_ended"}]}
    assert mcs_cli._where(None, p, {"active": True, "adapts": True}).startswith(
        "undone: you approved it and it was applied, but a change in its source was confirmed")
    assert "confirmed" in mcs_cli._history_why({"state": "reset", "by": "lifecycle", "why": "segment_ended"})
    assert mcs_cli._history_why({"state": "reset", "by": "lifecycle", "why": None}) == \
        " when tuning was turned off or stopped"
    assert set(mcs_cli.DUE_WORDS) == set(contracts.DUE_OUTCOMES)


SHARED_WORDS = "have too few readings each to be judged on their own yet, so they share one estimate"


def test_sources_that_share_one_estimate_are_said_to(capsys, situations, monkeypatch):
    """The coordinator's added LOW item (q39): two sources of 12 readings, 2 and 5 ones, printed the same estimate and
    odds with nothing saying why. Said once, exactly when the pool has full weight (the prior's own `weight`) for more
    than one source with the same setting in force; each such source also shows its own readings' figure."""
    path = situations["shared"][0]
    with at("shared", path):
        out = run(capsys, "plasticity", "--db", path)[1]
        value = json.loads(run(capsys, "plasticity", "--db", path, "--json")[1])
    assert out.count(SHARED_WORDS) == 1 and out.count("(from its own readings alone: ") == 2, out
    line = next(x for x in out.splitlines() if SHARED_WORDS in x)
    assert re.match(r"The camera 'cam-[ab]' in setup 'room' and the camera 'cam-[ab]' in setup 'room' have", line), line
    assert "cam-a" in line and "cam-b" in line
    a, b = value["scopes"]
    assert a["estimate"] == pytest.approx(b["estimate"]) and a["own_estimate"] != pytest.approx(b["own_estimate"])
    for name in SITUATIONS:          # said exactly where two sources with the same setting have the pool at full weight
        p = situations[name][0]
        with at(name, p):
            said = run(capsys, "plasticity", "--db", p)[1]
            rows = json.loads(run(capsys, "plasticity", "--db", p, "--json")[1])["scopes"]
        with store.connect(p) as db:
            table = plasticity.table(db, variant_name=mcs_cli.VARIANT)["scopes"]
        full = [s for s in rows if table[s["scope"]].posterior.prior.weight == 1.0
                and table[s["scope"]].posterior.prior.scopes > 0]
        assert (SHARED_WORDS in said) == (len(full) > len({s["in_force"] for s in full})), name
