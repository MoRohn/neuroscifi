"""V1 schema 34 (K1: web_task_premises) and 35 (K6: knowledge and hypothesis ids are never given again): each is a named
constant appended after the last, an individual at the previous version with rows, forgotten rows and references
migrates with one safety copy and every row and id intact, the rebuild keeps every index and trigger, and after it a
forgotten id is not given again (a question's scope still names it)."""
from contextlib import closing
import json
import re
import sqlite3

import pytest

from neuroscifi.instance import checkpoints, governance, schema, store

T0 = 1_795_200_000.0
TASK, OTHER, PRODUCER = ("11111111-2222-3333-4444-555555555555", "22222222-2222-3333-4444-555555555555",
                         "33333333-2222-3333-4444-555555555555")


def _write(db, sql, params=()):
    with store.write(db):
        db.execute(sql, params)


def _task(db, task_id, *, result=None, finished=T0 + 10, status="completed"):
    _write(db, "INSERT INTO web_tasks(id, objective, mode, status, origin, result, created_at, updated_at, "
               "finished_at) VALUES(?, 'what is it?', 'quick_lookup', ?, 'cli', ?, ?, ?, ?)",
           (task_id, status, json.dumps(result) if result is not None else None, T0, finished, finished))


def _knowledge(db, kid, *, created=T0, task_id=None, key=None):
    _write(db, "INSERT INTO web_knowledge(id, key, version, statement, status, confidence, uncertainty, "
               "freshness_class, first_verified_at, last_verified_at, task_id, created_at, updated_at) "
               "VALUES(?, ?, 1, ?, 'accepted', 0.8, 0.1, 'stable', ?, ?, ?, ?, ?)",
           (kid, key or f"plover key {kid}", f"Plover {kid}.0 exists.", created, created, task_id, created, created))


def _hypothesis(db, hid, *, parent=None):
    _write(db, "INSERT INTO web_hypotheses(id, key, statement, origin, status, parent_id, created_at, updated_at) "
               "VALUES(?, ?, 'Plover may exist.', 'insufficient', 'open', ?, ?, ?)", (hid, f"h {hid}", parent, T0, T0))


def _at(version, path, monkeypatch, fill):
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:version])
        m.setattr(schema, "SCHEMA_VERSION", version)
        m.setattr(store, "SCHEMA_VERSION", version)
        m.setattr(store, "SAFETY_COPY_LAST", version)
        db = store.create(path, T0)
        fill(db)
        db.close()


def _rows(path):
    with closing(sqlite3.connect(path)) as raw:
        tables = [n for (n,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {t: raw.execute(f"SELECT rowid, * FROM {t} ORDER BY rowid").fetchall() for t in tables}


def _opened(path, monkeypatch):
    """Open (and so upgrade) the file; the schema versions a safety copy was taken at."""
    taken, create = [], checkpoints.create

    def watched(db, *args, **kwargs):
        taken.append(db.execute("PRAGMA user_version").fetchone()[0])
        return create(db, *args, **kwargs)
    monkeypatch.setattr(checkpoints, "create", watched)
    db = store.open_existing(path)
    assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    return db, taken


def test_34_and_35_are_named_constants_appended_after_33_with_a_safety_copy_before_them():
    at = schema.MIGRATIONS.index(schema._MIGRATION_34)
    assert at + 1 == schema.WEB_TASK_PREMISES_VERSION == 34 and at == schema.MIGRATIONS.index(schema._MIGRATION_33) + 1
    assert schema.MIGRATIONS.index(schema._MIGRATION_35) + 1 == schema.KNOWLEDGE_IDS_VERSION == 35
    assert store.SAFETY_COPY_LAST >= 35
    assert "ALTER TABLE" not in schema._MIGRATION_34 + schema._MIGRATION_35


def test_a_33_file_gains_the_task_premises_its_own_records_state(tmp_path, monkeypatch):
    """`produced` from web_knowledge.task_id; `used` from a finished report's ids that name an item created before the
    task finished (an id given again after a forget names a later item: left out); a failed task's ids are not."""
    path = tmp_path / "at33.sqlite"

    def fill(db):
        _task(db, PRODUCER)
        _knowledge(db, 1, task_id=PRODUCER)
        _knowledge(db, 2)
        _knowledge(db, 3, created=T0 + 99)                    # made after TASK finished: its id was reused
        _task(db, TASK, result={"memory": {"answered_from_memory": True, "knowledge_ids": [1, 2, 3, 77]}})
        _task(db, OTHER, result={"memory": {"knowledge_ids": [2]}}, status="failed")
    _at(33, path, monkeypatch, fill)
    before = _rows(path)
    db, taken = _opened(path, monkeypatch)
    try:
        assert taken == [33]
        assert set(db.execute("SELECT task_id, knowledge_id, relation FROM web_task_premises")) == {
            (PRODUCER, 1, "produced"), (TASK, 1, "used"), (TASK, 2, "used")}
    finally:
        db.close()
    after = _rows(path)
    assert set(after) - set(before) == {"web_task_premises", *schema.PROJECT_TABLES, *schema.APPROVAL_TABLES,
                                        *schema.FORESIGHT_TABLES, *schema.DIALOGUE_TABLES, *schema.GROWTH_TABLES,
                                        *schema.REST_TABLES, *schema.NERVOUS_GROWTH_TABLES}   # (36 to 42: empty)
    same = set(before) - {"checkpoints", "counters", "sqlite_sequence"}
    assert {t: after[t] for t in same} == {t: before[t] for t in same}


def test_a_34_file_with_forgotten_rows_keeps_every_row_and_id_and_never_gives_a_forgotten_id_again(tmp_path,
                                                                                                    monkeypatch):
    path = tmp_path / "at34.sqlite"

    def fill(db):
        _task(db, TASK, result={"memory": {"knowledge_ids": [1, 2]}})
        for kid in (1, 2, 5):
            _knowledge(db, kid)
        _write(db, "UPDATE web_knowledge SET status='superseded', superseded_by=2 WHERE id=1")
        _write(db, "INSERT INTO pending(epoch, kind, scope, question, created_at) VALUES(NULL, 'ask', "
                   "'web:knowledge:5', 'Accept as knowledge: «Plover 5.0 exists.»?', ?)", (T0,))
        _hypothesis(db, 1)
        _hypothesis(db, 2, parent=1)
        _write(db, "INSERT INTO web_task_premises(task_id, knowledge_id, relation) VALUES(?, 2, 'used')", (TASK,))
        assert governance.forget_knowledge(db, 5, T0 + 20)["status"] == "forgotten"     # the newest: 5 is gone
    _at(34, path, monkeypatch, fill)
    before = _rows(path)
    assert [r[1] for r in before["web_knowledge"]] == [1, 2] and [r[1] for r in before["web_hypotheses"]] == [1, 2]
    db, taken = _opened(path, monkeypatch)
    try:
        assert taken == [34]
        _write(db, "INSERT INTO web_knowledge(key, version, statement, status, confidence, uncertainty, "
                   "freshness_class, first_verified_at, last_verified_at, created_at, updated_at) "
                   "VALUES('zlib', 1, 'Zlib 1.3.1.', 'accepted', 0.5, 0.5, 'stable', ?, ?, ?, ?)", (T0, T0, T0, T0))
        assert db.execute("SELECT max(id) FROM web_knowledge").fetchone()[0] == 6       # not 3, not 5: fresh
        _hypothesis(db, None)
        assert db.execute("SELECT max(id) FROM web_hypotheses").fetchone()[0] == 3
    finally:
        db.close()
    after = _rows(path)
    assert set(after) - set(before) == {*schema.PROJECT_TABLES, *schema.APPROVAL_TABLES,
                                        *schema.FORESIGHT_TABLES, *schema.DIALOGUE_TABLES, *schema.GROWTH_TABLES,
                                        *schema.REST_TABLES, *schema.NERVOUS_GROWTH_TABLES}   # 36's to 42's, empty
    assert after["web_knowledge"][:2] == before["web_knowledge"]                        # every row and id as it was
    assert after["web_hypotheses"][:2] == before["web_hypotheses"]
    same = set(before) - {"checkpoints", "counters", "sqlite_sequence", "web_knowledge", "web_hypotheses"}
    assert {t: after[t] for t in same} == {t: before[t] for t in same}


def _master(raw, table):
    return sorted(raw.execute("SELECT type, name, tbl_name, sql FROM sqlite_master WHERE tbl_name=? ORDER BY name",
                              (table,)).fetchall())


@pytest.mark.parametrize("table", ["web_knowledge", "web_hypotheses"])
def test_the_rebuild_keeps_every_index_and_trigger(tmp_path, table):
    """sqlite_master's rows of the table before and after 35 are equal but for AUTOINCREMENT in its statement."""
    with closing(sqlite3.connect(tmp_path / "f.sqlite")) as raw:
        schema.migrate(raw, until=34)
        before = _master(raw, table)
        schema.migrate(raw, until=35)
        after = _master(raw, table)
        assert schema.ensure_triggers(raw) == []                    # the triggers are the current statements
    assert [r[:3] for r in before] == [r[:3] for r in after] and len(before) >= 6
    old, new = dict((r[1], r[3]) for r in before), dict((r[1], r[3]) for r in after)
    for name in old:
        if name == table:
            flat = " ".join(new[name].split())
            assert "id INTEGER PRIMARY KEY AUTOINCREMENT" in flat
            assert flat.replace(" AUTOINCREMENT", "") == " ".join(old[name].split())
        else:
            assert new[name] == old[name], name
    with closing(sqlite3.connect(tmp_path / "f.sqlite")) as raw:
        with pytest.raises(sqlite3.IntegrityError, match="imagined record is never evidence"):
            raw.execute(f"INSERT INTO {table}(key, {'version, ' if table == 'web_knowledge' else ''}statement, status, "
                        + ("confidence, uncertainty, freshness_class, first_verified_at, last_verified_at, "
                           if table == "web_knowledge" else "origin, ") + "task_id, created_at, updated_at) VALUES("
                        + ("'k', 1, 's', 'accepted', 0.5, 0.5, 'stable', 0, 0, " if table == "web_knowledge" else
                           "'k', 's', 'open', 'owner', ") + "'imagined:" + "a" * 32 + "', 0, 0)")


def test_a_task_premise_refuses_an_imagined_or_artifact_task_and_a_word_outside_the_two(tmp_path):
    with closing(sqlite3.connect(tmp_path / "f.sqlite")) as raw:
        schema.migrate(raw)
        for task_id, relation in (("imagined:" + "a" * 32, "used"), ("artifact-" + "b" * 32, "used"),
                                  (TASK, "cited")):
            with pytest.raises(sqlite3.IntegrityError):
                raw.execute("INSERT INTO web_task_premises VALUES(?, 1, ?)", (task_id, relation))
        raw.execute("INSERT INTO web_task_premises VALUES(?, 1, 'used')", (TASK,))
        assert re.search(r"relation IN \('used','produced'\)", schema._MIGRATION_34)
