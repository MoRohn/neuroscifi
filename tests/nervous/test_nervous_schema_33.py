"""Schema 33, lane S2b (ruling R-14, second security review finding 2): the owner names a device when approving it.

nervous_device_names holds the name the owner gave a device at approval (`nsf nervous approve FINGERPRINT
[--label NAME]`); nervous_devices.label stays what the device asked with, a suggestion. The migration is a named
constant after 32's and runs again without changing anything; a populated file at 32 takes one safety copy and keeps
every row (an enrolled device whose label already has the form is named after it; a pending or revoked one is not).
What the database refuses: a name outside the form, for no device, rewritten or replaced, an approval without one, and
a name another device that is not revoked holds or asked with (case-folded). A restore carries the names verbatim."""
from contextlib import closing
import sqlite3

import pytest

from neuroscifi.instance import checkpoints, schema, store

from nervous_testkit import T0, individual
from test_nervous_schema_32 import DEVICE, OTHER_DEVICE, _refused, _rows, _write, device_row

THIRD = "00112233445566ff"
NAME = "INSERT INTO nervous_device_names(device, name, named_at) VALUES(?, ?, ?)"
ENROL = "UPDATE nervous_devices SET state='enrolled', enrolled_at=? WHERE id=?"


def _key(n):
    return "-".join([f"{n:04X}"] * 8)


@pytest.fixture
def db(tmp_path):
    db, _ = individual(tmp_path)
    yield db
    db.close()


def _approve(db, device, name):
    """record.approve_device's two statements, in one transaction."""
    with store.write(db):
        db.execute(NAME, (device, name, T0 + 1))
        db.execute(ENROL, (T0 + 1, device))


def _names(db):
    return dict(db.execute("SELECT device, name FROM nervous_device_names"))


# ---- the migration ---------------------------------------------------------------------------------------------------

def test_migration_33_is_a_named_constant_after_32():
    at = schema.MIGRATIONS.index(schema._MIGRATION_33)
    assert at == schema.MIGRATIONS.index(schema._MIGRATION_NERVOUS_W5) + 1 == 32
    assert store.SAFETY_COPY_LAST >= at + 1 == 33 <= schema.SCHEMA_VERSION          # B3: a safety copy before it
    assert schema.MIGRATIONS.count(schema._MIGRATION_33) == 1
    assert schema.NERVOUS_TABLES[-1:] == schema.NERVOUS_S2B_TABLES == ("nervous_device_names",)
    assert "CREATE TABLE IF NOT EXISTS nervous_device_names(" in schema._MIGRATION_33
    assert all("nervous_device_names(" not in m for m in schema.MIGRATIONS[:at])
    assert "ALTER TABLE" not in schema._MIGRATION_33                     # it can run again (from 25 on, every one can)


def _at32(path, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:32])
        m.setattr(schema, "SCHEMA_VERSION", 32)
        m.setattr(store, "SCHEMA_VERSION", 32)
        m.setattr(store, "SAFETY_COPY_LAST", 32)
        db = store.create(path, T0)
        _write(db, *device_row("0000000000000001", label="pending-one", key_fingerprint=_key(1)))
        _write(db, *device_row("0000000000000002", label="laptop", key_fingerprint=_key(2), state="enrolled",
                               enrolled_at=T0 + 1))
        _write(db, *device_row("0000000000000003", label="my", key_fingerprint=_key(3), state="enrolled",
                               enrolled_at=T0 + 1))                     # written before the rules: not named
        _write(db, *device_row("0000000000000004", label="old-tablet", key_fingerprint=_key(4), state="revoked",
                               revoked_at=T0 + 2))
        db.close()


def test_a_populated_32_file_migrates_with_one_safety_copy_and_keeps_every_row(tmp_path, monkeypatch):
    path = tmp_path / "at32.sqlite"
    _at32(path, monkeypatch)
    before = _rows(path)
    taken, create = [], checkpoints.create

    def watched(db, *args, **kwargs):
        taken.append(db.execute("PRAGMA user_version").fetchone()[0])
        return create(db, *args, **kwargs)
    monkeypatch.setattr(checkpoints, "create", watched)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION >= 33
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert taken == [32] and len(checkpoints.listing(db)) == 1             # B3: one safety copy, at 32
        assert _names(db) == {"0000000000000002": "laptop"}
        assert db.execute("SELECT named_at FROM nervous_device_names").fetchone()[0] == T0 + 1    # its enrolment
    finally:
        db.close()
    after = _rows(path)
    assert set(after) - set(before) == {"nervous_device_names", *(schema.WEB_TASK_PREMISES_TABLES + schema.PROJECT_TABLES + schema.APPROVAL_TABLES + schema.FORESIGHT_TABLES + schema.DIALOGUE_TABLES
        + schema.GROWTH_TABLES + schema.REST_TABLES + schema.NERVOUS_GROWTH_TABLES)}    # (and 34's)
    same = set(before) - {"checkpoints", "counters"}
    assert {t: after[t] for t in same} == {t: before[t] for t in same}           # every device row as it was
    with closing(sqlite3.connect(path)) as raw:                                   # 33 again: nothing changes
        raw.executescript("BEGIN IMMEDIATE;" + schema._MIGRATION_33 + ";COMMIT;")
    assert _rows(path) == after
    store.open_existing(path).close()
    assert taken == [32]


# ---- the names -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["ab", "x" * 41, "lap top", "-lap", "lap-", "lapétop", "lap_top", "lap\x00top", 7])
def test_a_name_outside_the_form_is_refused(db, name):
    _write(db, *device_row())
    _refused(db, NAME, (DEVICE, name, T0 + 1))
    _approve(db, DEVICE, "study-Laptop-2")


def test_a_device_is_approved_only_with_a_name_written_once(db):
    _refused(db, NAME, (DEVICE, "study", T0 + 1))                                 # no such device
    _write(db, *device_row())
    _refused(db, ENROL, (T0 + 1, DEVICE))                                          # no name: not approved
    _approve(db, DEVICE, "study")                                                  # another name than it asked with
    assert _names(db) == {DEVICE: "study"}
    assert db.execute("SELECT label FROM nervous_devices").fetchone()[0] == "laptop"     # its suggestion is kept
    _refused(db, "UPDATE nervous_device_names SET name='kitchen' WHERE device=?", (DEVICE,))
    _refused(db, "UPDATE nervous_device_names SET named_at=? WHERE device=?", (T0 + 9, DEVICE))
    _refused(db, NAME, (DEVICE, "kitchen", T0 + 2))
    _refused(db, "INSERT OR REPLACE INTO nervous_device_names VALUES(?, 'kitchen', ?)", (DEVICE, T0 + 2))
    assert _names(db) == {DEVICE: "study"}


def test_a_name_is_unique_case_folded_among_the_devices_not_revoked(db):
    _write(db, *device_row())                                                           # asks as "laptop"
    _write(db, *device_row(OTHER_DEVICE, key_fingerprint=_key(9), label="tablet"))
    _refused(db, NAME, (OTHER_DEVICE, "LAPTOP", T0 + 1))                # a pending device's suggestion counts
    _approve(db, DEVICE, "study")
    _refused(db, NAME, (OTHER_DEVICE, "Study", T0 + 1))
    _approve(db, OTHER_DEVICE, "laptop")                       # the first device's suggestion names nothing now
    _write(db, "UPDATE nervous_devices SET state='revoked', revoked_at=? WHERE id=?", (T0 + 2, DEVICE))
    _write(db, *device_row(THIRD, key_fingerprint=_key(8), label="third"))
    _approve(db, THIRD, "study")                                # a revoked device's name may be given again
    assert _names(db) == {DEVICE: "study", OTHER_DEVICE: "laptop", THIRD: "study"}


def test_a_refusal_says_why_and_a_new_file_is_at_33(db):
    _write(db, *device_row())
    with pytest.raises(sqlite3.IntegrityError, match="names a device when approving it"):
        with store.write(db):
            db.execute(ENROL, (T0 + 1, DEVICE))
    with closing(sqlite3.connect(":memory:")) as raw:
        assert schema.migrate(raw) == schema.SCHEMA_VERSION >= 33


def test_a_restore_carries_the_owners_names_as_the_live_file_holds_them(tmp_path):
    """AMENDMENTS B4: the copy gets the live file's device and name rows verbatim (record.carry, the names after the
    devices they name), whatever the copy held."""
    db, where = individual(tmp_path)
    try:
        _write(db, *device_row())
        row = checkpoints.create(db, where, checkpoints.default_dir(where), T0 + 1)       # the device asks after it
        _approve(db, DEVICE, "study")
        _write(db, *device_row(OTHER_DEVICE, key_fingerprint=_key(9), label="tablet"))
        dest = where.parent / "copy.sqlite"
        counts = checkpoints.restore(db, row["id"], dest, T0 + 100)
        assert counts["nervous_carried"]["nervous_devices_carried"] == 2
        assert counts["nervous_carried"]["nervous_device_names_carried"] == 1
        with closing(store.connect(dest)) as copy:
            assert _names(copy) == {DEVICE: "study"}
        restored, live = _rows(dest), _rows(where)
        assert all(restored[t] == live[t] for t in ("nervous_devices", "nervous_device_names"))
    finally:
        db.close()
