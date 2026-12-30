"""Migration 22 (docs/mcs/ARCHITECTURE.md 3.1, 14): the Wave 1 tables, every key, CHECK and trigger proven by a
statement that must fail; the fixed words are the contracts' words; the checkpoint taken before the first MCS migration
exists, holds the file at schema 21 and restores; a second open changes nothing."""
from contextlib import closing
import io
import json
from pathlib import Path
import shutil
import sqlite3

import pytest

from neuroscifi import archive
from neuroscifi.instance import checkpoints, evidence, schema, store
from neuroscifi.instance.errors import WritesPaused
from neuroscifi.mcs import contracts, lineage

T0 = 1_800_000_000.0
PID = contracts.PREDICTION_ID_PREFIX + "0" * contracts.PREDICTION_ID_HEX
HEX = "0123456789abcdef"
IMAGINED = "imagined:" + HEX * 2
ARTIFACT = "artifact-" + HEX * 2
W4_TABLES = ("mcs_deficiencies", "mcs_proposals", "mcs_profiles", "mcs_holds", "mcs_counts")    # migration 23
SLEEP_TABLES = ("sleep_cycles", "sleep_steps", "sleep_agenda", "sleep_snapshots")  # 27 (tests/sleep/test_sleep_schema)
LEARNING_TABLES = schema.LEARNING_TABLES                    # 28 (tests/learning/test_learning_schema.py)
NERVOUS_TABLES = schema.NERVOUS_TABLES                      # 29 and 30 (tests/nervous/test_nervous_schema*.py)
# 34, 36, 37 (tests/instance/test_knowledge_ids_migration.py, webcortex/test_projects_resume, instance/test_approvals)
V1_TABLES = schema.WEB_TASK_PREMISES_TABLES + schema.PROJECT_TABLES + schema.APPROVAL_TABLES
V1_TABLES += schema.FORESIGHT_TABLES                                    # and 38 (tests/foresight/test_foresight_store)
V1_TABLES += schema.DIALOGUE_TABLES                                     # and 39 (tests/dialogue/test_storage.py)
V1_TABLES += schema.GROWTH_TABLES + schema.REST_TABLES + schema.NERVOUS_GROWTH_TABLES    # and 42 (tests/instance/test_migration_42)
COLUMNS = ("id", "family", "target_kind", "target_ref", "scope_digest", "epoch_digest", "issued_at",
           "issued_state_version", "due_at", "distribution", "mechanism", "mechanism_version", "settlement_rule",
           "outcome_source", "outcome", "settled_at", "status")


def dumps(value):
    """JSON as the ledger writes it: canonical (migration 23 refuses any other text, so that no JSON5 or spacing can
    carry anything)."""
    return json.dumps(value, separators=(",", ":"))


def row(**changes):
    """A sound open prediction, with `changes`."""
    base = {"id": PID, "family": "change.alarm", "target_kind": "question", "target_ref": "7",
            "scope_digest": HEX, "epoch_digest": HEX[::-1], "issued_at": T0, "issued_state_version": 3,
            "due_at": None, "distribution": dumps({"p": 0.7, "llr": 1.25}),
            "mechanism": "beliefs.detect_change", "mechanism_version": "v1", "settlement_rule": "owner_answer",
            "outcome_source": None, "outcome": None, "settled_at": None, "status": "open"}
    return base | changes


def insert(db, **changes):
    values = row(**changes)
    db.execute(f"INSERT INTO mcs_predictions({','.join(COLUMNS)}) VALUES({','.join('?' * len(COLUMNS))})",
               [values[c] for c in COLUMNS])
    return values["id"]


@pytest.fixture
def db(tmp_path):
    """A new individual holding 20 questions (ids 1 to 20) and 20 readings (seqs 1 to 20): what rows here name."""
    conn = store.create(tmp_path / "individual.sqlite", T0)
    evidence.start_epoch(conn, "desk", T0)
    for n in range(1, 21):
        conn.execute("INSERT INTO pending(id,epoch,kind,scope,question,created_at) VALUES(?,'desk','ask','x','q',?)",
                     (n, T0))
        evidence.observe(conn, {"id": f"e{n}", "epoch": "desk", "channel": "word", "action": 0, "bit": 0,
                                "root": "ana"}, T0 + n)
    try:
        yield conn
    finally:
        conn.close()


def refused(db, sql, params=(), match=None):
    with pytest.raises(sqlite3.IntegrityError, match=match):
        db.execute(sql, params)


# ---- the migration and its place ----------------------------------------------------------------------------------

def test_version_22_is_the_mcs_tables_appended_last():
    number = next(i for i, s in enumerate(schema.MIGRATIONS) if "CREATE TABLE IF NOT EXISTS mcs_predictions(" in s)
    assert number + 1 == schema.MCS_FIRST_VERSION == 22
    assert schema.SCHEMA_VERSION == len(schema.MIGRATIONS) > 28       # Wave 4's (tests/mcs/test_schema_2[3456].py),
    assert schema.MCS_LAST_VERSION == 26                       # then Sleep's (tests/sleep), learning's, nervous'
    assert all("mcs_" not in script for script in schema.MIGRATIONS[:number])


def test_a_new_individual_has_the_two_tables_with_exactly_these_columns(db):
    assert [r[1] for r in db.execute("PRAGMA table_info(mcs_predictions)")] == list(COLUMNS)
    assert [r[1] for r in db.execute("PRAGMA table_info(mcs_refs)")] == ["owner_kind", "owner_id", "ref_kind", "ref_id"]
    assert [r[1] for r in db.execute("PRAGMA table_info(mcs_predictions)") if r[5]] == ["id"]
    assert [r[1] for r in sorted(db.execute("PRAGMA table_info(mcs_refs)"), key=lambda r: r[5]) if r[5]] == \
        ["owner_kind", "owner_id", "ref_kind", "ref_id"]
    indexes = {name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='index' "
                                              "AND tbl_name IN ('mcs_predictions','mcs_refs') AND sql IS NOT NULL")}
    assert indexes == {"mcs_predictions_target", "mcs_predictions_scope", "mcs_predictions_epoch",
                       "mcs_predictions_family", "mcs_predictions_due", "mcs_refs_target"}
    assert [r[2] for r in db.execute("PRAGMA index_info(mcs_refs_target)")] == ["ref_kind", "ref_id"]
    triggers = {name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
    assert set(schema._TRIGGERS_22) <= triggers
    for table in ("mcs_predictions", "mcs_refs"):
        assert {f"{table}_no_imagined_i", f"{table}_no_imagined_u", f"{table}_no_artifact_i",
                f"{table}_no_artifact_u"} <= triggers


def test_no_column_holds_a_name():
    """Every text column of the two tables is a fixed word, a digest, an id or bounded JSON (ARCHITECTURE 3.1)."""
    script = schema.MIGRATIONS[schema.MCS_FIRST_VERSION - 1]
    for column in ("target_kind", "mechanism", "mechanism_version", "settlement_rule", "owner_kind", "ref_kind"):
        assert f"{column} TEXT NOT NULL CHECK(length({column}) BETWEEN 1 AND 64 AND {column} NOT GLOB " \
               "'*[^a-z0-9_.-]*')" in script, column
    for column in ("scope_digest", "epoch_digest"):
        assert f"{column} IS NULL OR length({column}) = 16 AND {column} NOT GLOB '*[^0-9a-f]*'" in script


def test_the_words_of_the_database_are_the_contracts_words():
    def listed(text):
        return tuple(w.strip("'") for w in text.split(","))
    assert listed(schema._MCS_FAMILIES) == contracts.FAMILIES
    assert listed(schema._MCS_STORED) == contracts.STORED_FAMILIES
    assert listed(schema._MCS_SOURCES) == contracts.OUTCOME_SOURCES
    assert listed(schema._MCS_STATUSES) == contracts.PREDICTION_STATUSES
    assert listed(schema._MCS_TARGETS) == contracts.TARGET_KINDS
    assert listed(schema._MCS_OWNERS) == contracts.REF_OWNER_KINDS
    assert listed(schema._MCS_PREDICTORS) == contracts.PREDICTORS
    assert listed(schema._MCS_VERSIONS) == contracts.PREDICTOR_VERSIONS
    assert listed(schema._MCS_RULES) == contracts.SETTLEMENT_RULES
    assert listed(schema._MCS_KEYS) == contracts.JSON_KEYS
    assert (listed(schema._MCS_WORDS) if schema._MCS_WORDS else ()) == contracts.JSON_WORDS
    assert contracts.PLASTICITY_MECHANISM not in contracts.PREDICTORS     # the look files' name is never stored
    assert schema._MCS_PREDICTION_ID == contracts.PREDICTION_ID_PREFIX + "[0-9a-f]" * contracts.PREDICTION_ID_HEX
    assert set(contracts.REF_KINDS) == {"epoch", "question", "reading"}
    assert "NEW.ref_kind = 'epoch'" in schema._TRIGGERS_22["mcs_refs_fixed_words"]
    assert "NEW.ref_kind IN ('question','reading')" in schema._TRIGGERS_22["mcs_refs_fixed_words"]


def test_every_word_the_contracts_allow_is_accepted(db):
    for n, (predictor, version, rule) in enumerate(
            (p, v, r) for p in contracts.PREDICTORS for v in contracts.PREDICTOR_VERSIONS
            for r in contracts.SETTLEMENT_RULES):
        insert(db, id=contracts.PREDICTION_ID_PREFIX + f"{n + 200:032x}", mechanism=predictor,
               mechanism_version=version, settlement_rule=rule,
               distribution=dumps({key: 0.5 for key in contracts.JSON_KEYS}))
    for n, (family, source) in enumerate(zip(contracts.STORED_FAMILIES * 3, contracts.OUTCOME_SOURCES)):
        insert(db, id=contracts.PREDICTION_ID_PREFIX + f"{n + 1:032x}", family=family, status="settled",
               outcome_source=source, outcome=dumps({"value": 1}), settled_at=T0 + 1)
    for n, status in enumerate(("void", "expired")):
        insert(db, id=contracts.PREDICTION_ID_PREFIX + f"{n + 100:032x}", status=status, settled_at=T0 + 1)
    insert(db, scope_digest=None, epoch_digest=None)
    db.executemany("INSERT INTO mcs_refs VALUES('prediction',?,?,?)",
                   [(PID, "epoch", HEX), (PID, "question", "12"), (PID, "reading", "20")])


# ---- every constraint, by a statement that must fail -----------------------------------------------------------

@pytest.mark.parametrize("changes", [
    {"id": "mp_" + "0" * 32}, {"id": PID[:-1]}, {"id": PID.upper()}, {"id": PID + "0"},
    {"family": None},
    {"scope_digest": HEX[:-1]}, {"scope_digest": HEX.upper()}, {"scope_digest": "partner:ana"},
    {"epoch_digest": HEX + "0"}, {"epoch_digest": None},
    {"issued_at": "yesterday"}, {"issued_at": None}, {"issued_state_version": -1}, {"issued_state_version": 1.5},
    {"issued_state_version": "3x"}, {"due_at": "soon"},
    {"distribution": "not json"}, {"distribution": "[0.5]"}, {"distribution": "0.5"},
    {"distribution": dumps({"p": 0.5, "value": list(range(2000))})},
    {"outcome_source": "the owner"}, {"status": "settled"}, {"status": "closed"},
    {"status": "open", "outcome": dumps({"value": 1}), "outcome_source": "owner"},
    {"status": "settled", "outcome": dumps({"value": 1}), "settled_at": T0},
    {"status": "settled", "outcome_source": "owner", "settled_at": T0},
    {"status": "void", "outcome": dumps({"value": 1}), "outcome_source": "owner", "settled_at": T0},
    {"status": "void"}, {"status": "open", "settled_at": T0},
    {"status": "settled", "outcome": "[1]", "outcome_source": "owner", "settled_at": T0},
])
def test_a_prediction_that_breaks_a_check_is_refused(db, changes):
    with pytest.raises(sqlite3.IntegrityError, match="(CHECK|NOT NULL) constraint failed|text without a NUL"):
        insert(db, **changes)


@pytest.mark.parametrize("changes", [
    {"family": "reading.next"}, {"family": "knowledge.review"}, {"family": "hypothesis"},   # read through adapters
    {"target_kind": "scope"}, {"target_ref": "0"}, {"target_ref": "07"}, {"target_ref": "x7"}, {"target_ref": "-7"},
    {"target_ref": "1" * 20}, {"target_ref": ""}, {"target_ref": "x" * 65},
    {"mechanism": "alice"}, {"mechanism": "beliefs.detect"}, {"mechanism": "M1"}, {"mechanism": "Beliefs"},
    {"mechanism_version": "v2"}, {"mechanism_version": "rules-v1"}, {"settlement_rule": "owner"},
    {"settlement_rule": "owner_answer "},
])
def test_only_a_stored_family_about_an_owner_question_in_the_contracts_words_is_written(db, changes):
    with pytest.raises(sqlite3.IntegrityError, match="names a stored family, an owner question and the fixed words"):
        insert(db, **changes)


@pytest.mark.parametrize("changes", [{"family": "reading.nextx"}, {"family": "Change.alarm"},
                                     {"target_kind": "Question"}, {"target_kind": "a question"},
                                     {"target_ref": ""}, {"target_ref": "x" * 65},
                                     {"mechanism": "Beliefs"}, {"mechanism": "beliefs detect"},
                                     {"mechanism": "x" * 65}, {"mechanism": ""}, {"mechanism_version": "v 1"},
                                     {"settlement_rule": "owner/answer"}])
def test_the_closed_checks_stand_without_the_trigger_a_later_migration_may_replace(db, changes):
    """The words a later wave may extend are a trigger (mcs_predictions_fixed_words); under it the CHECKs keep every
    family a contracts' family, every target kind and predictor's word of the right shape and every target reference
    bounded."""
    db.execute("DROP TRIGGER mcs_predictions_fixed_words")
    db.execute("DROP TRIGGER mcs_predictions_shape_i")         # (migration 23's; this proves version 22's CHECKs)
    with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed"):
        insert(db, **changes)


FREE_TEXT = [{"p": 0.5, "why": "the camera moved"}, {"p": 0.5, "why": "Camera"}, {"p": None},
             {"p": 0.5, "Key": 1}, {"p": 0.5, "a key": 1}, {"p": 0.5, "a.b": 1},
             {"a": {"b": {"c": {"d": 1}}}}, {"a": [[[1]]]}, {"p": 0.5, "w": ""}, {"p": 0.5, "w": "x" * 65},
             {"p": 0.5, "w": ["ok", "not ok"]}, {"p": 0.5, "name": "ana"[:0] + "Ana"},
             {"alice": 1}, {"p": "kitchen-camera"}, {"p": "change.alarm"}, {"value": ["owner"]},
             {"p": 0.5, "llr": {"kind": 1}}]


@pytest.mark.parametrize("value", FREE_TEXT)
def test_mcs_json_columns_refuse_free_text(db, value):
    """ARCHITECTURE 17 (prompt injection: no MCS column holds free text): numbers, booleans and fixed words in
    objects and lists three levels deep, nothing else, in what is issued and in the outcome."""
    text = dumps(value)
    with pytest.raises(sqlite3.IntegrityError, match="numbers, booleans and fixed words only"):
        insert(db, distribution=text)
    insert(db)
    with pytest.raises(sqlite3.IntegrityError, match="numbers, booleans and fixed words only"):
        db.execute("UPDATE mcs_predictions SET status='settled', outcome=?, outcome_source='owner', settled_at=? "
                   "WHERE id=?", (text, T0, PID))


def test_an_escape_does_not_hide_free_text(db):
    with pytest.raises(sqlite3.IntegrityError, match="fixed words only"):
        insert(db, distribution='{"p":0.5,"w":"\\u0041na"}')
    with pytest.raises(sqlite3.IntegrityError):
        insert(db, distribution='{"p": NaN}')
    insert(db, distribution=dumps({"p": 0.5, "llr": -1.25, "value": [1, 2.5, True, [False]]}))


def test_a_row_names_only_what_is_held_when_it_is_written(db):
    """A forget finds the rows resting on what it removes (lineage.readings_forgotten); a row naming a question or a
    reading already gone would never be found, so the database refuses it, and a value that is not text."""
    with pytest.raises(sqlite3.IntegrityError, match="names what this individual holds"):
        insert(db, target_ref="21")
    insert(db)
    for kind, ref in (("question", "21"), ("reading", "21")):
        with pytest.raises(sqlite3.IntegrityError, match="names what this individual holds"):
            db.execute("INSERT INTO mcs_refs VALUES('prediction',?,?,?)", (PID, kind, ref))
    db.execute("DELETE FROM evidence WHERE seq=5")
    with pytest.raises(sqlite3.IntegrityError, match="names what this individual holds"):
        db.execute("INSERT INTO mcs_refs VALUES('prediction',?,'reading','5')", (PID,))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed|text without a NUL"):
        insert(db, id=PID[:-1] + "1", distribution=b'{"p":0.5}')


def test_what_is_issued_is_never_rewritten(db):
    insert(db)
    for column, value in [("id", PID[:-1] + "1"), ("family", "epoch.match"), ("target_kind", "question"),
                          ("target_ref", "8"), ("scope_digest", HEX), ("epoch_digest", HEX), ("issued_at", T0 + 1),
                          ("issued_state_version", 4), ("due_at", T0 + 9), ("distribution", '{"p":0.1}'),
                          ("mechanism", "x"), ("mechanism_version", "x"), ("settlement_rule", "x")]:
        refused(db, f"UPDATE mcs_predictions SET {column}=? WHERE id=?", (value, PID), "never rewritten")
    refused(db, f"INSERT OR REPLACE INTO mcs_predictions({','.join(COLUMNS)}) VALUES({','.join('?' * len(COLUMNS))})",
            [row(target_ref="9")[c] for c in COLUMNS], "never rewritten")
    assert db.execute("SELECT target_ref FROM mcs_predictions").fetchall() == [("7",)]


def test_the_outcome_is_filled_once(db):
    insert(db)
    db.execute("UPDATE mcs_predictions SET status='settled', outcome=?, outcome_source='owner', settled_at=? "
               "WHERE id=?", ('{"value":1}', T0 + 5, PID))
    for sql, params in [("UPDATE mcs_predictions SET outcome=? WHERE id=?", ('{"value":0}', PID)),
                        ("UPDATE mcs_predictions SET outcome_source='later_reading' WHERE id=?", (PID,)),
                        ("UPDATE mcs_predictions SET settled_at=? WHERE id=?", (T0 + 6, PID)),
                        ("UPDATE mcs_predictions SET status='open', outcome=NULL, outcome_source=NULL, "
                         "settled_at=NULL WHERE id=?", (PID,)),
                        ("UPDATE mcs_predictions SET status='void', outcome=NULL, outcome_source=NULL WHERE id=?",
                         (PID,))]:
        refused(db, sql, params, "settled once")
    other = insert(db, id=PID[:-1] + "1")
    db.execute("UPDATE mcs_predictions SET status='void', settled_at=? WHERE id=?", (T0 + 5, other))
    refused(db, "UPDATE mcs_predictions SET status='settled', outcome='{}', outcome_source='owner' WHERE id=?",
            (other,), "settled once")
    assert db.execute("SELECT status, outcome FROM mcs_predictions ORDER BY id").fetchall() == \
        [("settled", '{"value":1}'), ("void", None)]


def test_a_reference_names_a_held_record_and_goes_with_it(db):
    insert(db)
    good = [("prediction", PID, "epoch", HEX), ("prediction", PID, "question", "7"),
            ("prediction", PID, "reading", "3")]
    db.executemany("INSERT INTO mcs_refs VALUES(?,?,?,?)", good)
    for bad in [("prediction", PID[:-1] + "9", "question", "7"),            # no such record
                ("proposal", PID, "question", "7"), ("prediction", PID, "task", "7"),
                ("prediction", PID, "scope", HEX), ("prediction", PID, "epoch", "desk"),
                ("prediction", PID, "epoch", HEX.upper()), ("prediction", PID, "question", "q7"),
                ("prediction", PID, "reading", "0"), ("prediction", PID, "reading", "1" * 20),
                ("prediction", PID, "knowledge", "3"), ("prediction", PID, "source", "3"),
                ("prediction", PID, "partner", HEX)]:
        refused(db, "INSERT INTO mcs_refs VALUES(?,?,?,?)", bad)
    refused(db, "INSERT INTO mcs_refs VALUES(?,?,?,?)", good[0])                 # the key: all four columns
    refused(db, "UPDATE mcs_refs SET ref_id='8' WHERE ref_kind='question'", (), "never rewritten")
    db.execute("DELETE FROM mcs_predictions WHERE id=?", (PID,))
    assert db.execute("SELECT count(*) FROM mcs_refs").fetchone()[0] == 0


@pytest.mark.parametrize("bad", [("Prediction", PID, "question", "7"), ("a b", PID, "question", "7"),
                                 ("prediction", PID, "", "7"), ("prediction", PID, "Epoch", "7"),
                                 ("prediction", PID, "question", ""), ("prediction", PID, "question", "1" * 65),
                                 ("prediction", "", "question", "7"), ("prediction", "x" * 65, "question", "7")])
def test_the_reference_checks_stand_without_the_triggers(db, bad):
    db.execute("DROP TRIGGER mcs_refs_fixed_words")
    db.execute("DROP TRIGGER mcs_refs_name_a_held_record")
    db.execute("DROP TRIGGER mcs_refs_shape")                  # (migration 23's; this proves version 22's CHECKs)
    with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed"):
        db.execute("INSERT INTO mcs_refs VALUES(?,?,?,?)", bad)


@pytest.mark.parametrize("value", [IMAGINED, IMAGINED.upper(), f" {IMAGINED}\n", ARTIFACT, f"\t{ARTIFACT.upper()} "])
def test_no_reference_column_may_name_an_imagined_record_or_an_artifact(db, value):
    message = "an imagined record is never evidence" if "imagined" in value.lower() else "an artifact is never evidence"
    with pytest.raises(sqlite3.IntegrityError, match=message):
        insert(db, id=value)
    for column in ("target_ref", "mechanism", "mechanism_version", "settlement_rule"):
        with pytest.raises(sqlite3.IntegrityError, match=message):
            insert(db, **{column: value})
    with pytest.raises(sqlite3.IntegrityError, match=message):          # a string of the JSON, as stored
        insert(db, distribution=dumps({"p": value}))
    insert(db)
    with pytest.raises(sqlite3.IntegrityError, match=message):
        db.execute("UPDATE mcs_predictions SET status='settled', outcome=?, outcome_source='owner', settled_at=? "
                   "WHERE id=?", (dumps({"value": value}), T0, PID))
    for column in ("owner_id", "ref_id"):
        values = {"owner_kind": "prediction", "owner_id": PID, "ref_kind": "question", "ref_id": "7"} | {column: value}
        with pytest.raises(sqlite3.IntegrityError, match=message):
            db.execute("INSERT INTO mcs_refs VALUES(:owner_kind,:owner_id,:ref_kind,:ref_id)", values)


def test_the_reference_triggers_are_the_evidence_sides_own(db):
    """Built by the generators of versions 17 and 20 over the MCS reference columns, the same statements."""
    stored = {name: sql for name, sql in db.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger'")}
    tables = schema._NO_IMAGINED_MCS
    wanted = schema._no_imagined_triggers(tables) | schema._no_artifact_triggers(tables)
    assert len(wanted) == 8 and "json_each(CASE WHEN json_valid(NEW.distribution)" in \
        wanted["mcs_predictions_no_imagined_i"]
    for name, sql in wanted.items():
        assert schema._as_stored(stored[name]) == schema._as_stored(sql)
    assert not set(schema._NO_IMAGINED_MCS) & set(schema._NO_IMAGINED)       # version 17's statements unchanged


# ---- the individual created at the previous schema, and the checkpoint before the first MCS migration ------------

def _at_21(monkeypatch, path, *, teach=True):
    """An individual created and taught by this software with its migrations stopped at 21."""
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:21])
        m.setattr(schema, "SCHEMA_VERSION", 21)
        m.setattr(store, "SCHEMA_VERSION", 21)
        db = store.create(path, T0)
        if teach:
            evidence.start_epoch(db, "desk", T0)
            for i in range(6):
                evidence.observe(db, {"id": f"e{i}", "epoch": "desk", "channel": ("camera", "word")[i % 2],
                                      "action": 0, "bit": i % 2, "root": ("cam-a", "ana")[i % 2]}, T0 + i)
        db.close()
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == 21
        assert raw.execute("SELECT 1 FROM sqlite_master WHERE name='mcs_predictions'").fetchone() is None


def _dump(path):
    with closing(sqlite3.connect(path)) as raw:
        tables = [n for (n,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE "
                                            "'sqlite_%' ORDER BY name")]
        return {t: raw.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in tables}


def test_an_individual_of_schema_21_is_checkpointed_then_migrated_and_nothing_else_changes(tmp_path, monkeypatch):
    path = tmp_path / "old.sqlite"
    _at_21(monkeypatch, path)
    before = _dump(path)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        taken = checkpoints.listing(db)
        assert len(taken) == 1 and taken[0]["status"] == "valid"
        assert taken[0]["state_version"] == dict(before["counters"])["state_version"]
        assert taken[0]["path"].startswith(str(checkpoints.default_dir(path)))
    finally:
        db.close()
    after = _dump(path)
    assert set(after) - set(before) == {"mcs_predictions", "mcs_refs", *W4_TABLES, *SLEEP_TABLES, *LEARNING_TABLES,
                                             *NERVOUS_TABLES, *V1_TABLES}
    assert all(after[t] == [] for t in set(after) - set(before))
    assert after["checkpoints"][:len(before["checkpoints"])] == before["checkpoints"]
    assert dict(after["counters"]) == dict(before["counters"]) | {
        "state_version": dict(before["counters"])["state_version"] + 1}
    same = set(before) - {"checkpoints", "counters"}
    assert {t: after[t] for t in same} == {t: before[t] for t in same}

    # The archive holds the file as it was (schema 21): what the software before MCS can unpack and open.
    out = io.BytesIO()
    with open(taken[0]["path"], "rb") as source:
        archive.unpack(source, out)
    (tmp_path / "unpacked.sqlite").write_bytes(out.getvalue())
    with closing(sqlite3.connect(tmp_path / "unpacked.sqlite")) as raw:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == 21
        assert raw.execute("SELECT count(*) FROM evidence").fetchone()[0] == 6
        assert raw.execute("SELECT 1 FROM sqlite_master WHERE name LIKE 'mcs%'").fetchone() is None

    # It restores with this software (the copy is migrated as it is restored) and verifies.
    db = store.open_existing(path)
    try:
        assert checkpoints.verify(db, taken[0]["id"], T0 + 10)["ok"]
        checkpoints.restore(db, taken[0]["id"], tmp_path / "restored.sqlite", T0 + 11)
    finally:
        db.close()
    with closing(store.open_existing(tmp_path / "restored.sqlite")) as copy:
        assert copy.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert copy.execute("SELECT id FROM evidence ORDER BY seq").fetchall() == [(f"e{i}",) for i in range(6)]
        assert copy.execute("SELECT count(*) FROM checkpoints").fetchone()[0] == 0    # (no second checkpoint)


def test_a_second_open_changes_nothing_and_the_migration_can_run_again(tmp_path, monkeypatch):
    path = tmp_path / "old.sqlite"
    _at_21(monkeypatch, path)
    store.open_existing(path).close()
    first = _dump(path)
    store.open_existing(path).close()
    assert _dump(path) == first
    assert len(first["checkpoints"]) == 1
    with closing(sqlite3.connect(path, isolation_level=None)) as raw:      # IF NOT EXISTS throughout
        raw.executescript(schema.MIGRATIONS[schema.MCS_FIRST_VERSION - 1])
    assert _dump(path) == first


def test_a_file_holding_only_what_init_wrote_needs_no_checkpoint(tmp_path, monkeypatch, capsys):
    path = tmp_path / "empty.sqlite"
    _at_21(monkeypatch, path, teach=False)
    with closing(store.open_existing(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert checkpoints.listing(db) == []
    assert not checkpoints.default_dir(path).exists() and capsys.readouterr().err == ""


def _content(kind, db):
    """One thing of the owner's, of each kind an individual can hold without a reading."""
    from neuroscifi.artifacts import store as artifact_store
    from neuroscifi.voice import transcripts
    from neuroscifi.webcortex import orchestrator, state
    if kind == "an epoch and its note":
        evidence.start_epoch(db, "kitchen", T0, note="the owner's own words about this place")
    elif kind == "a conversation":
        sid = transcripts.start_session(db, "owner", "console:x", "voice_text", T0)
        transcripts.upsert(db, sid, "u1", speaker="user", source="asr", status="final", text="hello", now=T0)
    elif kind == "research":
        state.set_config(db, {"enabled": True}, T0)
        orchestrator.submit(db, "Who maintains the okapi registry?", T0)
    elif kind == "a changed setting":
        store.set_config(db, {"quiet": True}, T0)
    elif kind == "a web setting":
        state.set_config(db, {"private_terms": ["okapi"]}, T0)
    elif kind == "an artifact":
        artifact_store.add(db, b"a,b\n1,2\n", name="x.csv", now=T0)
    elif kind == "a scoring rule the owner added":
        from neuroscifi.instance import rules
        rules.register(db, store.GATE_V1 | {"version": "owner-v1", "validation_tolerance": 0.03}, T0,
                       created_by="owner")
    elif kind == "voice settings":
        from neuroscifi.voice import config as vconfig
        vconfig.update(db, {"retain_audio": True})


@pytest.mark.parametrize("kind", ["an epoch and its note", "a conversation", "research", "a changed setting",
                                  "a web setting", "an artifact", "voice settings", "a scoring rule the owner added"])
def test_anything_of_the_owners_gets_a_safety_copy(tmp_path, monkeypatch, kind):
    path = tmp_path / "old.sqlite"
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:21])
        m.setattr(schema, "SCHEMA_VERSION", 21)
        m.setattr(store, "SCHEMA_VERSION", 21)
        db = store.create(path, T0)
        _content(kind, db)
        db.close()
    with closing(store.open_existing(path)) as db:
        assert len(checkpoints.listing(db)) == 1, kind


def test_a_consolidated_reading_alone_is_evidence_to_checkpoint(tmp_path, monkeypatch):
    path = tmp_path / "old.sqlite"
    _at_21(monkeypatch, path)
    with closing(sqlite3.connect(path)) as raw:
        raw.execute("INSERT INTO evidence_consolidated(seq,epoch,channel,root,value,consolidated_at) "
                    "SELECT seq,epoch,channel,root,0,1 FROM evidence")
        raw.execute("DELETE FROM evidence")
        raw.commit()
    with closing(store.open_existing(path)) as db:
        assert len(checkpoints.listing(db)) == 1


FAILURES = {
    "no room": ("make room there", "free in"),
    "a file where the folder should be": ("move that file away", "is a file where its folder should be"),
    "the checkpoint folder cannot be written": ("let the user that runs NeuroSciFi write there", "cannot be written"),
    "the individual's folder cannot be written": ("let the user that runs NeuroSciFi write there", "cannot be made"),
    "a disk error while copying": ("make sure the disk has room and works", "OperationalError"),
    "a failure while registering": ("make sure the disk has room and works", "saving it failed"),
}


@pytest.mark.parametrize("why", sorted(FAILURES))
def test_when_the_safety_copy_cannot_be_saved_nothing_is_migrated_and_both_ways_are_named(tmp_path, monkeypatch,
                                                                                         capsys, why):
    import os
    path = tmp_path / "ind" / "old.sqlite"
    path.parent.mkdir()
    _at_21(monkeypatch, path)
    folder = checkpoints.default_dir(path)
    keep = None
    if why == "no room":
        monkeypatch.setattr(checkpoints.shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(1, 1, 0))
    elif why == "a file where the folder should be":
        folder.write_text("a file where the folder would be")
    elif why == "the checkpoint folder cannot be written":
        folder.mkdir(mode=0o500)                       # (one it cannot make writable: the chmod fails)
        real_chmod = os.chmod

        def no_chmod(target, mode, *a, **k):
            if Path(target) == folder:
                raise PermissionError(1, "Operation not permitted")
            return real_chmod(target, mode, *a, **k)
        monkeypatch.setattr(store.os, "chmod", no_chmod)
    elif why == "the individual's folder cannot be written":
        keep = sqlite3.connect(path)                   # its -wal and -shm exist, so the file itself opens
        keep.execute("SELECT count(*) FROM evidence").fetchone()
        os.chmod(path.parent, 0o500)
    elif why == "a disk error while copying":
        def broken(*a, **k):
            raise sqlite3.OperationalError("disk I/O error")
        monkeypatch.setattr(checkpoints.archive, "convert", broken)
    else:
        def broken(p):
            raise OSError(28, "No space left on device")
        monkeypatch.setattr(checkpoints, "_sha256", broken)
    try:
        with pytest.raises(WritesPaused) as caught:
            store.open_existing(path)
    finally:
        monkeypatch.undo()
        os.chmod(path.parent, 0o700)
        if folder.is_dir():
            os.chmod(folder, 0o700)
        if keep is not None:
            keep.close()
    message = str(caught.value)
    fix, what = FAILURES[why]
    assert fix in message and what in message and "NSF_MIGRATE_WITHOUT_CHECKPOINT=1" in message
    assert message.startswith("The upgrade of this individual to this version of NeuroSciFi stopped")
    assert "\n" not in message and "(" not in message and "schema" not in message.split("Detail:")[0]
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == 21
        assert raw.execute("SELECT count(*) FROM checkpoints").fetchone()[0] == 0
    assert not folder.is_dir() or list(folder.glob("*.nsfa")) == []          # no partial or unregistered archive
    monkeypatch.undo()
    monkeypatch.setenv(store.MIGRATE_WITHOUT_CHECKPOINT, "1")
    if folder.is_file():
        folder.unlink()
    capsys.readouterr()
    with closing(store.open_existing(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert checkpoints.listing(db) == []
    said = capsys.readouterr().err
    assert "NSF_MIGRATE_WITHOUT_CHECKPOINT=1" in said and "without a safety copy" in said


def test_a_checkpoint_folder_of_its_own_at_0500_is_made_writable_as_before(tmp_path, monkeypatch):
    path = tmp_path / "old.sqlite"
    _at_21(monkeypatch, path)
    checkpoints.default_dir(path).mkdir(mode=0o500)
    with closing(store.open_existing(path)) as db:
        assert len(checkpoints.listing(db)) == 1
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION


@pytest.mark.parametrize("value", ["yes", "true", "0", " 1", "1 ", ""])
def test_the_variable_counts_only_when_it_is_exactly_1(tmp_path, monkeypatch, value):
    path = tmp_path / "old.sqlite"
    _at_21(monkeypatch, path)
    monkeypatch.setenv(store.MIGRATE_WITHOUT_CHECKPOINT, value)
    with closing(store.open_existing(path)) as db:
        assert len(checkpoints.listing(db)) == 1


def test_an_older_file_reaches_21_first_and_is_checkpointed_there(tmp_path):
    """A file several versions behind is brought to 21, checkpointed as it is then, and migrated."""
    path = tmp_path / "v13.sqlite"
    with closing(sqlite3.connect(path, isolation_level=None)) as raw:
        for version, script in enumerate(schema.MIGRATIONS[:13], start=1):
            raw.executescript("BEGIN;" + script + f";PRAGMA user_version={version};COMMIT;")
    source = store.create(tmp_path / "src.sqlite", T0)
    evidence.start_epoch(source, "desk", T0)
    evidence.observe(source, {"id": "e1", "epoch": "desk", "channel": "word", "action": 0, "bit": 0, "root": "ana"},
                     T0)
    source.close()
    with closing(sqlite3.connect(path)) as raw:
        raw.execute("ATTACH DATABASE ? AS src", (str(tmp_path / "src.sqlite"),))
        for table in ("meta", "counters", "epochs", "evidence", "scoring_rules"):
            raw.execute(f"INSERT INTO main.{table} SELECT * FROM src.{table}")
        raw.commit()
    with closing(store.open_existing(path, graph_migration=False)) as db:
        taken = checkpoints.listing(db)
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION and len(taken) == 1
    out = io.BytesIO()
    with open(taken[0]["path"], "rb") as handle:
        archive.unpack(handle, out)
    (tmp_path / "unpacked.sqlite").write_bytes(out.getvalue())
    with closing(sqlite3.connect(tmp_path / "unpacked.sqlite")) as raw:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == 21


def test_a_newer_file_is_refused_in_plain_words(tmp_path):
    path = tmp_path / "new.sqlite"
    store.create(path, T0).close()
    with closing(sqlite3.connect(path)) as raw:
        raw.execute(f"PRAGMA user_version={schema.SCHEMA_VERSION + 1}")
    with pytest.raises(Exception) as caught:
        store.open_existing(path)
    message = str(caught.value)
    assert message.startswith(f"Instance schema {schema.SCHEMA_VERSION + 1} is newer than this software "
                              f"({schema.SCHEMA_VERSION})")
    assert "cannot read it" in message and "your own copy" in message and "Rollback" in message
    assert "\n" not in message


def test_a_migration_bumps_no_state_version_and_writes_no_mcs_row(tmp_path, monkeypatch):
    path = tmp_path / "old.sqlite"
    _at_21(monkeypatch, path)
    monkeypatch.setenv(store.MIGRATE_WITHOUT_CHECKPOINT, "1")
    before = _dump(path)
    with closing(store.open_existing(path)) as db:
        assert lineage.present(db)
    after = _dump(path)
    assert {t: rows for t, rows in after.items() if t in before} == before
