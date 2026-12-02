"""UAT, faults injected into M1's lifecycle (ARCHITECTURE 7.11, 11, 12.2, 12.4): each fault leaves the individual as
it was or in a state the database allows, and the owner reads one plain line, never a traceback."""
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcs"))

from neuroscifi.cli import main  # noqa: E402
from neuroscifi.instance import beliefs, store  # noqa: E402
from neuroscifi.mcs import lifecycle, sentinel  # noqa: E402
from test_lifecycle import approve_first, proposals, run_until, world  # noqa: E402


def run(capsys, *argv):
    capsys.readouterr()
    code = main(["mcs", *map(str, argv)])
    out = capsys.readouterr()
    return code, out.out, out.err


def test_a_crash_inside_an_apply_leaves_nothing_applied(tmp_path, monkeypatch):
    db, w = world(tmp_path)
    t = run_until(db, w, "supported")
    pid = approve_first(db, t)

    def boom(*args, **kwargs):
        raise OSError("disk went away")
    monkeypatch.setattr(beliefs, "record_revision", boom)
    with pytest.raises(OSError):
        lifecycle.apply(db, pid, t, variant_name="V1")
    assert db.execute("SELECT count(*) FROM mcs_profiles").fetchone() == (0,)
    assert next(p for p in proposals(db) if p["id"] == pid)["state"] == "approved"
    monkeypatch.undo()
    assert lifecycle.apply(db, pid, t, variant_name="V1")["applied"]


def test_a_hand_made_jump_past_the_owner_is_refused_by_the_database(tmp_path):
    db, w = world(tmp_path)
    run_until(db, w, "supported")
    pid = next(p["id"] for p in proposals(db) if p["state"] == "supported")
    with pytest.raises(sqlite3.IntegrityError):
        with store.write(db):
            db.execute("UPDATE mcs_proposals SET state='applied' WHERE id=?", (pid,))
    with pytest.raises(sqlite3.IntegrityError):
        with store.write(db):
            db.execute("UPDATE mcs_proposals SET state='approved', history='[]' WHERE id=?", (pid,))


def test_a_stale_sentinel_finding_does_nothing(tmp_path):
    db, w = world(tmp_path)
    t = run_until(db, w, "supported")
    pid = approve_first(db, t)
    lifecycle.apply(db, pid, t, variant_name="V1")
    scope = next(p["scope_digest"] for p in proposals(db) if p["id"] == pid)
    stale = sentinel.Finding("regret", None, scope, 9.0, 2.0, 1, 3)
    lifecycle.rollback(db, scope, t + 1, variant_name="V1")                        # the owner acted first
    assert sentinel.enforce(db, [stale], t + 2) == {"holds": 0, "rolled_back": 0}
    assert db.execute("SELECT count(*) FROM mcs_profiles").fetchone() == (2,)


def test_a_damaged_setting_reads_as_off_and_the_session_changes_nothing(tmp_path, capsys):
    db, w = world(tmp_path)
    path = db.execute("PRAGMA database_list").fetchone()[2]
    raw = json.loads(db.execute("SELECT value FROM meta WHERE key='config'").fetchone()[0])
    raw["mcs_plasticity"] = "turbo"
    db.execute("UPDATE meta SET value=? WHERE key='config'", (json.dumps(raw),))
    db.commit()
    db.close()
    code, out, err = run(capsys, "session", "--once", "--db", path)
    assert code == 0 and out.startswith("MCS only measures now") and err == ""
    with store.connect(path) as again:
        assert again.execute("SELECT count(*) FROM mcs_proposals").fetchone() == (0,)


def test_a_file_that_is_not_an_individual_and_a_garbled_ledger_are_one_line(tmp_path, capsys):
    other = tmp_path / "not.sqlite"
    sqlite3.connect(other).close()
    code, out, err = run(capsys, "session", "--once", "--db", other)
    assert code == 2 and out == "" and "is not a NeuroSciFi individual's file" in err
    db, _ = world(tmp_path)
    path = db.execute("PRAGMA database_list").fetchone()[2]
    db.close()
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_bytes(b"\xff\xfe not json\n{\"event\": \"result\", \"digest\": 1}\n{\"a\": NaN}\n")
    code, out, err = run(capsys, "promote", "--ledger", ledger, "--result", "1", "--db", path)
    assert code == 2 and err.startswith("nsf: ") and err.count("\n") == 1
    assert err[len("nsf: "):-1] in lifecycle.REFUSED.values()              # promotion.verify's fixed sentence
