"""Day 1 package 5, migration 41: nervous_grants is rebuilt with "owner_console" among the writers and revokers (the
console's Allowed places page). Every grant and its history stay as they were, the table's index and triggers are
made again, and a migration stopped part-way leaves version 40 untouched and runs again from there."""
import sqlite3

import pytest

from nervous_loopkit import T0
from neuroscifi.instance import schema
from neuroscifi.nervous import grants

ROWS = "SELECT * FROM nervous_grants ORDER BY id"
OBJECTS = "SELECT type, name, tbl_name FROM sqlite_master WHERE tbl_name='nervous_grants' ORDER BY type, name"


def at_40(path):
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("PRAGMA foreign_keys=ON")
    assert schema.migrate(db, until=40) == 40
    return db


def written(db, tmp_path):
    """Grants in every state a version-40 file can hold: live, expiring, with a note and secrets, revoked by the
    owner, revoked by the kill switch."""
    a = tmp_path / "a"
    a.mkdir()
    db.execute("BEGIN IMMEDIATE")
    ids = [grants.grant(db, {"environment": "files", "scope_value": str(a), "risk_max": "persistent"}, T0,
                        by="owner_cli"),
           grants.grant(db, {"environment": "files", "scope_value": str(a), "risk_max": "observe",
                             "expires_at": T0 + 3600, "note": "for a week", "origins": ["console"]}, T0 + 1,
                        by="owner_setup"),
           grants.grant(db, {"environment": "web", "scope_value": "example.org", "risk_max": "reversible"}, T0 + 2,
                        by="owner_cli"),
           grants.grant(db, {"environment": "files", "scope_value": str(a), "risk_max": "reversible"}, T0 + 3,
                        by="owner_cli")]
    db.execute("COMMIT")
    db.execute("BEGIN IMMEDIATE")
    grants.revoke(db, ids[2], T0 + 10, by="owner_cli")
    grants.revoke(db, ids[3], T0 + 11, by="kill_switch")
    db.execute("COMMIT")
    return ids


def test_every_grant_and_its_history_stay_and_the_console_may_write_and_revoke(tmp_path):
    db = at_40(tmp_path / "i.sqlite")
    ids = written(db, tmp_path)
    before, objects = db.execute(ROWS).fetchall(), db.execute(OBJECTS).fetchall()
    with pytest.raises(sqlite3.IntegrityError):         # version 40 does not know the console's word
        db.execute("UPDATE nervous_grants SET revoked_at=?, revoked_by='owner_console' WHERE id=?", (T0 + 20, ids[0]))
    assert schema.migrate(db) == schema.SCHEMA_VERSION == 41
    assert db.execute(ROWS).fetchall() == before
    assert db.execute(OBJECTS).fetchall() == objects       # the same index and triggers, made again
    db.execute("BEGIN IMMEDIATE")
    new = grants.grant(db, {"environment": "files", "scope_value": str(tmp_path / "a"), "risk_max": "observe"},
                       T0 + 30, by="owner_console")
    grants.revoke(db, ids[0], T0 + 31, by="owner_console")
    db.execute("COMMIT")
    assert db.execute("SELECT created_by FROM nervous_grants WHERE id=?", (new,)).fetchone() == ("owner_console",)
    for bad in ("UPDATE nervous_grants SET revoked_at=?, revoked_by='pocket' WHERE id=?",
                "UPDATE nervous_grants SET revoked_at=?, revoked_by='owner_cli' WHERE id=?"):   # once, never again
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(bad, (T0 + 40, ids[0] if "owner_cli" in bad else new))
    with pytest.raises(sqlite3.IntegrityError):         # the fixed columns stay fixed
        db.execute("UPDATE nervous_grants SET risk_max='irreversible' WHERE id=?", (new,))
    db.execute("BEGIN IMMEDIATE")
    with pytest.raises(Exception):
        grants.grant(db, {"environment": "files", "scope_value": str(tmp_path / "a"), "risk_max": "observe"},
                     T0 + 50, by="pocket")
    db.execute("ROLLBACK")
    db.close()


def test_a_migration_stopped_part_way_leaves_version_40_and_runs_again(tmp_path, monkeypatch):
    db = at_40(tmp_path / "i.sqlite")
    written(db, tmp_path)
    before, objects = db.execute(ROWS).fetchall(), db.execute(OBJECTS).fetchall()
    for cut in ("DROP TABLE main.nervous_grants;\n", "DROP TABLE temp.nervous_grants_41;\n"):
        broken = schema._MIGRATION_41.replace(cut, cut + "SELECT no_such_function();\n")
        assert broken != schema._MIGRATION_41
        monkeypatch.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:40] + [broken])
        with pytest.raises(sqlite3.OperationalError):
            schema.migrate(db)
        assert db.execute("PRAGMA user_version").fetchone()[0] == 40 and not db.in_transaction
        assert db.execute(ROWS).fetchall() == before and db.execute(OBJECTS).fetchall() == objects
    monkeypatch.undo()
    assert schema.migrate(db) == 41 and db.execute(ROWS).fetchall() == before
    db.close()


def test_a_new_file_has_the_console_words_once():
    assert schema.NERVOUS_GRANT_WRITERS[-1] == schema.NERVOUS_GRANT_REVOKERS[-1] == "owner_console"
    assert schema._MIGRATION_41.count("owner_console") == 2
