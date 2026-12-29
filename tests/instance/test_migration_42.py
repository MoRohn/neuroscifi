"""CONTINUAL S1, migration 42: nervous_skills is rebuilt with the state `quarantined`, its reasons and its moves,
sleep_agenda is rebuilt so that an item may stand on an opportunity, and the tables of growth, Rest, the daily total of sandbox operations and the skill reviews are added, empty. Every skill
row stays byte for byte, every trigger and index the table had is there afterwards, and a migration stopped part-way
leaves version 41 untouched and runs again from there."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import pytest

from neuroscifi.instance import checkpoints, schema, store
from neuroscifi.instance.errors import Conflict

T0 = 1_800_000_000.0
NEW = schema.GROWTH_TABLES + schema.REST_TABLES + schema.NERVOUS_GROWTH_TABLES
ROWS = "SELECT rowid, * FROM nervous_skills ORDER BY rowid"
ON_SKILLS = ("SELECT type, name, sql FROM sqlite_master "
             "WHERE tbl_name='nervous_skills' AND type != 'table' AND sql IS NOT NULL")
ELSEWHERE = ("nervous_skills_lose_source", "nervous_trials_name_a_skill", "nervous_refs_no_device_source")
OLD_HOLDS = schema._W3_SKILL_HOLDS
INSERT = ("INSERT INTO nervous_skills(rowid, id, lineage, version, state, reason, environment, env_class, intent_class, "
          "verbs, body, body_digest, support, trials_passed, lower, evidence, origin_device, created_at, state_at, "
          "updated_at) VALUES(?,?,?,?,?,?,'files',?,?,?,?,?,?,?,?,?,?,?,?,?)")


def sid(n):
    return "nk_" + f"{n:032x}"


def skill(n, state="proposed", reason="induced", device="home"):
    body = None if reason == "source_forgotten" else json.dumps({"name": f"r\u00e9sum\u00e9 {n}", "steps": [1, 2.5]})
    return (INSERT, (2 * n, sid(n), f"{n:016x}", n, state, reason, "a" * 16, "b" * 16, '["create", "edit"]', body,
                     f"{n:064x}", 3, n, n / 100, '{"n": 4, "lower": 0.61}', device, T0 + n, T0 + n + 0.25,
                     T0 + n + 0.5))


def at_41(path):
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("PRAGMA foreign_keys=ON")
    assert schema.migrate(db, until=41) == 41
    return db


def written(db):
    """A skill in every state and reason version 41 can hold, one of them made on a device, with a trial each."""
    for n, (state, reason) in enumerate(OLD_HOLDS, 1):
        db.execute(*skill(n, state, reason))
        db.execute("INSERT INTO nervous_trials(id, skill_id, kind, subject, passed, detail, at) "
                   "VALUES(?,?,'sandbox','sandbox',1,'{}',?)", ("nt_" + f"{n:032x}", sid(n), T0))
    db.execute(*skill(90, "eligible", "trials_passed", device="c" * 16))


def refused(db, sql, params=()):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(sql, params)


def names(db, sql=ON_SKILLS):
    return {(kind, name) for kind, name, _ in db.execute(sql)}


def test_every_skill_row_and_every_trigger_stays_and_the_new_tables_are_empty(tmp_path):
    db = at_41(tmp_path / "i.sqlite")
    written(db)
    before, objects = db.execute(ROWS).fetchall(), {n: s for _, n, s in db.execute(ON_SKILLS)}
    trials = db.execute("SELECT * FROM nervous_trials ORDER BY id").fetchall()
    assert "nervous_skills_device_origin_by_owner" in objects and len(before) == len(OLD_HOLDS) + 1
    assert schema.migrate(db) == schema.SCHEMA_VERSION == 42
    assert db.execute(ROWS).fetchall() == before
    assert db.execute("SELECT * FROM nervous_trials ORDER BY id").fetchall() == trials
    after = {n: s for _, n, s in db.execute(ON_SKILLS)}
    assert set(objects) <= set(after)
    assert {n for n in objects if after[n] != objects[n]} == {"nervous_skills_moves"}    # every other word for word
    held = {n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
    assert set(ELSEWHERE) <= held
    assert {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in NEW} == dict.fromkeys(NEW, 0)
    assert len(NEW) == 14
    assert db.execute("SELECT 1 FROM meta WHERE key='rest'").fetchone() is None                  # no seeded row
    refused(db, "UPDATE nervous_skills SET state='active', reason='validated' WHERE id=?", (sid(90),))
    db.execute("UPDATE nervous_skills SET state='active', reason='owner' WHERE id=?", (sid(90),))
    db.close()


def test_a_new_file_holds_the_same_objects_as_an_upgraded_one(tmp_path):
    db = at_41(tmp_path / "old.sqlite")
    schema.migrate(db)
    with closing(store.create(tmp_path / "new.sqlite", T0)) as new:
        every = "SELECT type, name, sql FROM sqlite_master ORDER BY type, name"
        assert new.execute(every).fetchall() == db.execute(every).fetchall()
    db.close()


def test_the_new_state_and_reasons_are_accepted_and_unknown_ones_refused(tmp_path):
    db = at_41(tmp_path / "i.sqlite")
    refused(db, *skill(1, "quarantined", "review"))                      # version 41 does not know the word
    schema.migrate(db)
    added = [h for h in schema.NERVOUS_SKILL_HOLDS if h not in OLD_HOLDS]
    assert set(added) == {("quarantined", "dependency"), ("quarantined", "review"), ("quarantined", "restore"),
                          ("active", "revalidated"), ("retired", "review"), ("retired", "consolidated"),
                          ("retired", "obsolete"), ("proposed", "recovered")}
    for n, (state, reason) in enumerate(added, 1):
        db.execute(*skill(n, state, reason))
    for state, reason in (("quarantined", "owner"), ("asleep", "review"), ("proposed", "because")):
        refused(db, *skill(50, state, reason))
    db.close()


def test_the_body_run_twice_is_harmless(tmp_path):
    db = at_41(tmp_path / "i.sqlite")
    written(db)
    schema.migrate(db)
    db.execute(*skill(91, "quarantined", "restore"))
    db.execute("INSERT INTO nervous_trial_days(day, used, method_used) VALUES('2027-01-15', 7, 2)")
    db.execute("INSERT INTO nervous_reviews(id, skill_id, trigger_word, state, opened_at) "
               "VALUES(?,?,'restore','due',?)", ("nv_" + "1" * 32, sid(91), T0))
    every = "SELECT type, name, sql FROM sqlite_master ORDER BY type, name"
    rows, objects = db.execute(ROWS).fetchall(), db.execute(every).fetchall()
    side = [db.execute(f"SELECT * FROM {t}").fetchall() for t in NEW]
    db.executescript(schema.MIGRATIONS[41])
    assert db.execute(ROWS).fetchall() == rows and db.execute(every).fetchall() == objects
    assert [db.execute(f"SELECT * FROM {t}").fetchall() for t in NEW] == side
    db.close()


def test_a_migration_stopped_part_way_leaves_version_41_and_runs_again(tmp_path, monkeypatch):
    db = at_41(tmp_path / "i.sqlite")
    written(db)
    every = "SELECT type, name, sql FROM sqlite_master ORDER BY type, name"
    before, objects = db.execute(ROWS).fetchall(), db.execute(every).fetchall()
    cuts = ["DROP TABLE main.nervous_skills;\n", "DROP TABLE temp.nervous_skills_42;\n",
            "DROP TABLE main.sleep_agenda;\n", "DROP TABLE temp.sleep_agenda_42;\n",
            *(f"    CREATE TABLE IF NOT EXISTS {t}(" for t in NEW)]
    for cut in cuts:
        assert schema._MIGRATION_42.count(cut) == 1, cut
        broken = schema._MIGRATION_42.replace(cut, "SELECT no_such_function();\n" + cut)
        monkeypatch.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:41] + [broken])
        with pytest.raises(sqlite3.OperationalError):
            schema.migrate(db)
        monkeypatch.undo()
        assert db.execute("PRAGMA user_version").fetchone()[0] == 41 and not db.in_transaction
        assert db.execute(ROWS).fetchall() == before and db.execute(every).fetchall() == objects
    assert schema.migrate(db) == 42 and db.execute(ROWS).fetchall() == before
    db.close()


@pytest.mark.parametrize("extra", [
    "CREATE TRIGGER nervous_skills_later AFTER UPDATE ON nervous_skills BEGIN SELECT 1; END",
    "CREATE INDEX nervous_skills_later ON nervous_skills(support)"])
def test_a_trigger_or_index_the_rebuild_would_lose_stops_the_migration(tmp_path, extra):
    """(the rebuild makes the table's triggers from the versions' own texts; one it does not know is never dropped in
    silence: the migration is rolled back)"""
    db = at_41(tmp_path / "i.sqlite")
    written(db)
    db.execute(extra)
    before, objects = db.execute(ROWS).fetchall(), names(db)
    with pytest.raises(sqlite3.IntegrityError, match="nervous_skills_keeps_every_trigger_and_index"):
        schema.migrate(db)
    assert db.execute("PRAGMA user_version").fetchone()[0] == 41
    assert db.execute(ROWS).fetchall() == before and names(db) == objects
    db.close()


AGENDA = "SELECT rowid, * FROM sleep_agenda ORDER BY rowid"
ON_AGENDA = ON_SKILLS.replace("nervous_skills", "sleep_agenda")


def agenda_at_41(db):
    """Items with gaps between their rowids, one led to by an item written after it, in a cycle that is there."""
    cycle = "slc_" + "1" * 32
    for n, parent in ((9, None), (4, 9), (12, 4)):
        db.execute("INSERT INTO sleep_agenda(rowid, id, kind, ref, subject_digest, status, attempts, created_cycle, last_cycle, "
                   "parent, task_id, created_at, updated_at) VALUES(?,?,'question',?,?,'submitted',?,?,?,?,?,?,?)",
                   (n, f"sla_{n:032x}", f"knowledge:{n}", f"{n:016x}", n, cycle, cycle,
                    None if parent is None else f"sla_{parent:032x}", f"t-{n}", T0 + n / 8, T0 + n))


def test_the_agenda_keeps_every_row_link_index_and_trigger_and_takes_an_opportunity(tmp_path):
    db = at_41(tmp_path / "i.sqlite")
    agenda_at_41(db)
    before, held = db.execute(AGENDA).fetchall(), names(db, ON_AGENDA)
    new = ("INSERT INTO sleep_agenda(id, kind, ref, subject_digest, status, created_cycle, last_cycle, created_at, updated_at) "
           "VALUES(?,'question',?,?,'submitted',?,?,1,1)")
    look = ("sla_" + "a" * 32, "opportunity:go_" + "b" * 32, "c" * 16, "slc_" + "1" * 32, "slc_" + "1" * 32)
    refused(db, new, look)
    for _ in range(2):                                              # (and run again, it changes nothing)
        db.executescript(schema.MIGRATIONS[41])
        assert db.execute(AGENDA).fetchall() == before and len(before) == 3
        assert names(db, ON_AGENDA) == held and len(held) == 5
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    db.execute(new, look)
    refused(db, "INSERT OR REPLACE INTO sleep_agenda SELECT * FROM sleep_agenda LIMIT 1")
    db.execute("DELETE FROM sleep_agenda WHERE rowid=9")
    assert db.execute("SELECT parent FROM sleep_agenda WHERE rowid=4").fetchone() == (None,)
    db.close()


def test_a_trigger_the_agenda_would_lose_stops_the_migration(tmp_path):
    db = at_41(tmp_path / "i.sqlite")
    agenda_at_41(db)
    db.execute("CREATE TRIGGER sleep_agenda_later AFTER UPDATE ON sleep_agenda BEGIN SELECT 1; END")
    before = db.execute(AGENDA).fetchall()
    with pytest.raises(sqlite3.IntegrityError, match="sleep_agenda_keeps_every_trigger_and_index"):
        schema.migrate(db)
    assert db.execute("PRAGMA user_version").fetchone()[0] == 41 and db.execute(AGENDA).fetchall() == before
    db.close()


def test_an_old_individual_upgrades_with_a_safety_copy(tmp_path, monkeypatch):
    path = tmp_path / "i.sqlite"
    monkeypatch.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:41])
    monkeypatch.setattr(schema, "SCHEMA_VERSION", 41)
    with closing(store.create(path, T0)) as db:
        written(db)
        db.execute("INSERT INTO epochs(name, created_at) VALUES('one', ?)", (T0,))
        rows = db.execute(ROWS).fetchall()
    monkeypatch.undo()
    assert store.SAFETY_COPY_LAST == 42
    with closing(store.open_existing(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 42
        assert db.execute(ROWS).fetchall() == rows
        (copy,) = [Path(p) for (p,) in db.execute("SELECT path FROM checkpoints")]
    assert copy.parent == Path(checkpoints.default_dir(path)) and copy.is_file()


def test_older_software_refuses_the_newer_file(tmp_path, monkeypatch):
    path = tmp_path / "i.sqlite"
    store.create(path, T0).close()
    monkeypatch.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:41])
    monkeypatch.setattr(schema, "SCHEMA_VERSION", 41)
    with pytest.raises(Conflict, match="newer than this software"):
        store.open_existing(path)


def test_no_column_of_the_new_tables_is_added_by_alter_and_none_holds_free_text(tmp_path):
    """Every text column of the new tables refuses a sentence: ids, digests, fixed words, days and the public address
    of a source only."""
    assert "ALTER TABLE" not in schema._MIGRATION_42.upper()
    with closing(store.create(tmp_path / "i.sqlite", T0)) as db:
        for table in NEW:
            sql = db.execute("SELECT sql FROM sqlite_master WHERE name=?", (table,)).fetchone()[0]
            for _, column, kind, *_ in db.execute(f"PRAGMA table_info({table})"):
                if kind == "TEXT":
                    assert f"typeof({column}) = 'text'" in sql, (table, column)
