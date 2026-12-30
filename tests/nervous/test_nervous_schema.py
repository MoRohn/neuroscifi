"""Schema 29, NERVOUS wave W1 (SPEC 4.1, 4.2 with AMENDMENTS B1-B3): the migration is a named constant, a file at 28
takes one safety copy and keeps every row, the SQL words mirror nervous/vocab.py, and what the database itself
refuses in `nervous_grants`, `nervous_usage` and `nervous_refs`."""
from contextlib import closing
import json
import sqlite3

import pytest

from neuroscifi.instance import checkpoints, schema, store
from neuroscifi.nervous import record, vocab

from nervous_testkit import T0, individual

GRANT = "ng_" + "a" * 32
COLUMNS = ("id, device, environment, scope_kind, scope_value, risk_max, origins, network, live_session, budget, "
           "detail, created_at, created_by")
BUDGET = {"tasks_per_day": 5, "operations_per_day": 10, "outward_per_day": 0}


@pytest.fixture
def db(tmp_path):
    db, _ = individual(tmp_path)
    yield db
    db.close()


def _grant_row(**kw):
    row = {"id": GRANT, "device": "home", "environment": "files", "scope_kind": "path_prefix",
           "scope_value": "/srv/work", "risk_max": "persistent", "origins": json.dumps(["cli"]), "network": 0,
           "live_session": 0, "budget": json.dumps(BUDGET), "detail": None, "created_at": T0,
           "created_by": "owner_cli"}
    row.update(kw)
    return row


def _insert(db, **kw):
    row = _grant_row(**kw)
    with store.write(db):
        db.execute(f"INSERT INTO nervous_grants({', '.join(row)}) VALUES({', '.join('?' * len(row))})",
                   tuple(row.values()))


def _refused(db, sql, params=()):
    with pytest.raises(sqlite3.IntegrityError):
        with store.write(db):
            db.execute(sql, params)


# ---- the migration ---------------------------------------------------------------------------------------------------

def test_migrations_are_named_constants():
    at = schema.MIGRATIONS.index(schema._MIGRATION_NERVOUS_W1)
    assert at == schema.LEARNING_VERSION == 28                       # migration 29 follows learning's 28
    assert store.SAFETY_COPY_LAST >= at + 1                          # a safety copy is taken before it (B3)
    assert schema.MIGRATIONS.count(schema._MIGRATION_NERVOUS_W1) == 1
    for table in schema.NERVOUS_W1_TABLES:
        assert f"CREATE TABLE IF NOT EXISTS {table}(" in schema._MIGRATION_NERVOUS_W1
        assert all(f"{table}(" not in m for m in schema.MIGRATIONS[:at])


def test_a_new_individual_holds_the_three_tables_empty(db):
    held = {n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'nervous%'")}
    assert held == set(schema.NERVOUS_TABLES + schema.NERVOUS_GROWTH_TABLES)      # (30's to 42's, empty too)
    assert all(db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] == 0 for t in held)
    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_the_trigger_names_are_the_helpers(db):
    """B2: `{table}_fixed` from schema._lfixed, `{table}_never_replaced` / `_never_renamed` from
    schema._sleep_never_replaced, and the migration's own."""
    triggers = {n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name IN "
                                         "('nervous_grants', 'nervous_usage', 'nervous_refs') AND name NOT LIKE "
                                         "'%_release_percepts' AND name <> 'nervous_refs_no_device_source'")}
    # (migration 30's: test_nervous_schema_30; 32's: test_nervous_schema_32)
    assert triggers == {"nervous_grants_bounded_json", "nervous_grants_fixed", "nervous_grants_revoked_once",
                        "nervous_grants_never_replaced", "nervous_grants_never_renamed",
                        "nervous_usage_names_a_grant", "nervous_usage_never_decreases",
                        "nervous_usage_never_replaced", "nervous_usage_never_renamed",
                        "nervous_refs_never_replaced", "nervous_refs_never_renamed"}


def _at_28(monkeypatch, path):
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:28])
        m.setattr(schema, "SCHEMA_VERSION", 28)
        m.setattr(store, "SCHEMA_VERSION", 28)
        m.setattr(store, "SAFETY_COPY_LAST", 28)
        db = store.create(path, T0)
        with store.write(db):
            db.execute("INSERT INTO meta(key, value) VALUES('learning', '{}')")
            db.execute("INSERT INTO pending(epoch, kind, scope, question, created_at) VALUES('e','ask','x','q',?)",
                       (T0,))
        db.close()
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == 28


def _rows(path):
    with closing(sqlite3.connect(path)) as raw:
        tables = [n for (n,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {t: raw.execute(f"SELECT rowid, * FROM {t} ORDER BY rowid").fetchall() for t in tables}


def test_28_migrates_and_keeps_every_row(tmp_path, monkeypatch):
    path = tmp_path / "at28.sqlite"
    _at_28(monkeypatch, path)
    before = _rows(path)
    taken, create = [], checkpoints.create

    def watched(db, *args, **kwargs):
        taken.append(db.execute("PRAGMA user_version").fetchone()[0])
        return create(db, *args, **kwargs)
    monkeypatch.setattr(checkpoints, "create", watched)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert taken == [28] and len(checkpoints.listing(db)) == 1           # B3: one safety copy, at 28
    finally:
        db.close()
    after = _rows(path)
    assert set(after) - set(before) == set(schema.NERVOUS_TABLES + (schema.WEB_TASK_PREMISES_TABLES + schema.PROJECT_TABLES + schema.APPROVAL_TABLES + schema.FORESIGHT_TABLES + schema.DIALOGUE_TABLES
        + schema.GROWTH_TABLES + schema.REST_TABLES + schema.NERVOUS_GROWTH_TABLES))   # (30's too:
    #                                                         test_nervous_schema_30; 34's: V1 K1)
    same = set(before) - {"checkpoints", "counters"}
    assert {t: after[t] for t in same} == {t: before[t] for t in same} and before["pending"]
    store.open_existing(path).close()
    assert taken == [28]


def test_sql_mirrors_python():
    assert schema.NERVOUS_ENVIRONMENT_KINDS == vocab.ENVIRONMENT_KINDS
    assert schema.NERVOUS_SCOPE_KINDS == vocab.SCOPE_KINDS
    assert schema.NERVOUS_RISK_CLASSES == vocab.RISK_CLASSES
    assert schema.NERVOUS_GRANT_ORIGINS == vocab.GRANT_ORIGINS
    assert schema.NERVOUS_GRANT_WRITERS == vocab.GRANT_WRITERS
    assert schema.NERVOUS_GRANT_REVOKERS == vocab.GRANT_REVOKERS
    assert tuple(schema.NERVOUS_GRANT_BUDGET) == vocab.GRANT_BUDGET_KEYS
    assert schema.NERVOUS_REF_OWNERS == vocab.REF_OWNERS
    assert schema.NERVOUS_REF_KINDS == vocab.REF_KINDS
    assert schema.NERVOUS_ID_PREFIXES == vocab.ID_PREFIXES
    assert record.GRANT_COLUMNS == tuple(c for c in _columns("nervous_grants"))
    assert record.USAGE_COLUMNS == tuple(_columns("nervous_usage"))


def _columns(table):
    with closing(sqlite3.connect(":memory:")) as raw:
        schema.migrate(raw)
        return [r[1] for r in raw.execute(f"PRAGMA table_info({table})")]


# ---- what the database refuses ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("change", [
    {"id": "ng_short"}, {"id": "nk_" + "a" * 32}, {"device": "phone"}, {"device": "0123456789ABCDEF"},
    {"environment": "kitchen"}, {"scope_kind": "domain"}, {"environment": "web", "scope_kind": "path_prefix"},
    {"scope_value": ""}, {"scope_value": "x" * 401}, {"risk_max": "dangerous"}, {"origins": "[]"},
    {"origins": json.dumps(["mcp"])}, {"origins": json.dumps(["cli", "cli"])}, {"origins": "cli"},
    {"origins": json.dumps(["cli"] * 7)}, {"network": 1}, {"network": 2}, {"live_session": 1},
    {"budget": json.dumps({"tasks_per_day": 1})}, {"budget": json.dumps({**BUDGET, "x": 1})},
    {"budget": json.dumps({**BUDGET, "tasks_per_day": 1001})},
    {"budget": json.dumps({**BUDGET, "outward_per_day": -1})},
    {"budget": json.dumps({**BUDGET, "operations_per_day": 1.5})}, {"budget": "{not json"},
    {"detail": "[]"}, {"detail": json.dumps({"x": "y" * 4100})}, {"detail": "{bad"}, {"created_by": "model"},
    {"created_at": "T0"}, {"expires_at": T0 - 1}, {"revoked_at": T0 + 1}, {"revoked_by": "owner_cli"},
    {"revoked_at": T0 + 1, "revoked_by": "model"}, {"note": "x" * 201},
])
def test_a_grant_row_outside_its_checks_is_refused(db, change):
    with pytest.raises(sqlite3.IntegrityError):
        _insert(db, **change)


def test_a_sound_grant_row_is_accepted_with_every_kind(db):
    _insert(db)
    _insert(db, id="ng_" + "b" * 32, environment="terminal", scope_kind="command_family", scope_value="git",
            network=1, detail=json.dumps({"cwd": "/srv/w", "secrets": ["PW"]}))
    _insert(db, id="ng_" + "c" * 32, environment="desktop", scope_kind="application", scope_value="Calc",
            live_session=1, device="0123456789abcdef", expires_at=T0 + 10, note="n")
    assert db.execute("SELECT count(*) FROM nervous_grants").fetchone()[0] == 3


def test_a_grant_is_fixed_and_revoked_once(db):
    _insert(db)
    for column, value in [("scope_value", "/"), ("risk_max", "irreversible"), ("origins", json.dumps(["owner"])),
                          ("budget", json.dumps({**BUDGET, "operations_per_day": 99})), ("detail", "{}"),
                          ("created_by", "owner_setup"), ("expires_at", T0 + 99), ("note", "x"),
                          ("id", "ng_" + "d" * 32)]:
        _refused(db, f"UPDATE nervous_grants SET {column}=? WHERE id=?", (value, GRANT))
    with store.write(db):
        db.execute("UPDATE nervous_grants SET revoked_at=?, revoked_by='owner_cli' WHERE id=?", (T0 + 1, GRANT))
    _refused(db, "UPDATE nervous_grants SET revoked_at=NULL, revoked_by=NULL WHERE id=?", (GRANT,))
    _refused(db, "UPDATE nervous_grants SET revoked_at=?, revoked_by='kill_switch' WHERE id=?", (T0 + 2, GRANT))
    _refused(db, "INSERT OR REPLACE INTO nervous_grants(" + COLUMNS + ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
             tuple(_grant_row().values()))


def test_a_restore_may_replace_every_grant_row(db):
    """B4: the fixed columns refuse an UPDATE only; DELETE then INSERT (record.carry) stays allowed."""
    _insert(db)
    with store.write(db):
        db.execute("DELETE FROM nervous_grants")
    _insert(db)


def test_usage_holds_numbers_and_fixed_words_only(db):
    """nervous_usage (forget rule `numbers`): a UTC day, a grant id and three counts; nothing else can be written,
    a count never goes down, and usage is counted only for a grant the individual holds."""
    assert _columns("nervous_usage") == ["day", "grant_id", "tasks", "operations", "outward"]
    _refused(db, "INSERT INTO nervous_usage(day, grant_id, tasks) VALUES('2027-01-15', ?, 1)", (GRANT,))
    _insert(db)
    for day, count in [("2027-1-15", 1), ("2027-02-30", 1), ("yesterday", 1), ("2027-01-15", -1),
                       ("2027-01-15", 1.5), ("2027-01-15", "one")]:
        _refused(db, "INSERT INTO nervous_usage(day, grant_id, tasks) VALUES(?, ?, ?)", (day, GRANT, count))
    record.charge(db, GRANT, "2027-01-15", tasks=1, operations=2)
    _refused(db, "UPDATE nervous_usage SET operations=1 WHERE grant_id=?", (GRANT,))
    _refused(db, "INSERT OR REPLACE INTO nervous_usage(day, grant_id, tasks) VALUES('2027-01-15', ?, 9)", (GRANT,))
    for row in db.execute("SELECT typeof(day), typeof(grant_id), typeof(tasks), typeof(operations), typeof(outward) "
                          "FROM nervous_usage"):
        assert row == ("text", "text", "integer", "integer", "integer")


@pytest.mark.parametrize("owner_kind, owner_id, kind, ref, ok", [
    ("episode", "ne_" + "a" * 32, "task", "11111111-2222-3333-4444-555555555555", True),
    ("episode", "ne_" + "a" * 32, "event", "12", True),
    ("episode", "ne_" + "a" * 32, "event", "012", False),
    ("episode", "ne_" + "a" * 32, "device", "0123456789abcdef", True),
    ("episode", "ne_" + "a" * 32, "percept", "a" * 64, True),
    ("episode", "ne_" + "a" * 32, "percept", "a" * 16, False),                # B1: a percept digest is 64 hex
    ("episode", "ne_" + "a" * 32, "grant", GRANT, True),
    ("episode", "nk_" + "a" * 32, "grant", GRANT, False),                     # an owner id of another kind
    ("trial", "nt_" + "a" * 32, "grant", GRANT, False),
    ("skill", "nk_" + "a" * 32, "task", "not-a-task", False),
    ("policy", "np_" + "a" * 32, "ledger", "7", True),
    ("request", "nq_" + "a" * 32, "pending", "3", True),
    ("request", "nq_" + "a" * 32, "web", "3", False),
])
def test_a_reference_has_the_shape_of_its_kind(db, owner_kind, owner_id, kind, ref, ok):
    sql = "INSERT INTO nervous_refs(owner_kind, owner_id, kind, ref) VALUES(?, ?, ?, ?)"
    if ok:
        with store.write(db):
            db.execute(sql, (owner_kind, owner_id, kind, ref))
        _refused(db, "INSERT OR REPLACE INTO nervous_refs(owner_kind, owner_id, kind, ref) VALUES(?, ?, ?, ?)",
                 (owner_kind, owner_id, kind, ref))
    else:
        _refused(db, sql, (owner_kind, owner_id, kind, ref))


def _holds(expression, value):
    with closing(sqlite3.connect(":memory:")) as raw:
        raw.execute("CREATE TABLE t(col)")
        raw.execute("INSERT INTO t VALUES(?)", (value,))
        return bool(raw.execute(f"SELECT {expression} FROM t").fetchone()[0])


def test_the_helpers_state_their_caps():
    """B1: `_digest64` and `_njson(col, cap_bytes)`; `_digest4` (16 hex) only for the device digest."""
    assert _holds(schema._digest64("col"), "a" * 64)
    assert not any(_holds(schema._digest64("col"), v) for v in ("A" * 64, "a" * 63, "a" * 65, "g" * 64, 7))
    assert _holds(schema._njson("col", 10, "array"), "[1,2]") and _holds(schema._njson("col", 5), "[1,2]")
    assert not any(_holds(schema._njson("col", 10, "array"), v) for v in ("{}", "[bad", "[1,2,3,4,5]", 5))
    assert not _holds(schema._njson("col", 4), "[1,2]")
    assert schema._MIGRATION_NERVOUS_W1.count("length(CAST(device AS BLOB)) = 16") == 1     # the device digest
