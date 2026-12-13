"""Migration 23 (docs/mcs/ARCHITECTURE.md 3.1, 3.2, 12.2, 14, 15; PREREGISTRATION Correction 46): the five Wave 4
tables, every key, CHECK and trigger proven by a planted violation the database refuses, and the Wave 1 tables' repaired
text and JSON checks; the fixed words the database holds them to are the contracts' words; the owner's setting
`mcs_plasticity`; and an individual at schema 21 or 22 is copied, then upgraded to the same schema as a new one."""
from contextlib import closing
from pathlib import Path
import inspect
import json
import secrets
import sqlite3

import pytest

from neuroscifi import setup_cli
from neuroscifi.instance import checkpoints, evidence, schema, store
from neuroscifi.instance.errors import ValidationError, WritesPaused
from neuroscifi.mcs import contracts, registry
from test_schema import LEARNING_TABLES, NERVOUS_TABLES, SLEEP_TABLES, V1_TABLES

T0 = 1_800_000_000.0
HEX = "0123456789abcdef"
SCOPE, EPOCH, OTHER = HEX, HEX[::-1], "f" * 16
CAP = contracts.PLASTICITY_CAPABILITY
PARAM = registry.READING_ERROR
DID = "md_" + "1" * 32
PID = "mp_" + "2" * 32
HID = "mh_" + "3" * 32
KEY = "a" * 32
IMAGINED = "imagined:" + HEX * 2
ARTIFACT = "artifact-" + HEX * 2
W4 = ("mcs_deficiencies", "mcs_proposals", "mcs_profiles", "mcs_holds", "mcs_counts")
COLUMNS = {
    "mcs_deficiencies": ("id", "capability", "scope_digest", "epoch_digest", "criterion", "measure", "opened_at",
                         "opened_state_version", "status", "closed_at", "close_reason"),
    "mcs_proposals": ("id", "content_key", "capability", "parameter", "scope_digest", "epoch_digest", "deficiency_id",
                      "from_index", "to_index", "rule_version", "basis", "state", "outcome", "history", "created_at",
                      "updated_at"),
    "mcs_profiles": ("scope_digest", "epoch_digest", "parameter", "revision", "value_index", "state", "proposal_id",
                     "applied_at", "applied_state_version", "basis", "by"),
    "mcs_holds": ("id", "target", "capability", "scope_digest", "at", "by", "reason", "cleared_at", "cleared_by"),
    "mcs_counts": ("capability", "event", "n"),
}


def dumps(value):
    """JSON as the writers store it: canonical, as json() writes it (the database refuses any other text)."""
    return json.dumps(value, separators=(",", ":"))


ENTRY = {"state": "drafted", "at": T0, "by": "system", "state_version": 4}
SOUND = {
    "mcs_deficiencies": {"id": DID, "capability": CAP, "scope_digest": SCOPE, "epoch_digest": EPOCH,
                         "criterion": "score_gap",
                         "measure": dumps({"a": 9, "b": 2, "segment_start": 3, "to_index": 3, "variant": "V1"}),
                         "opened_at": T0, "opened_state_version": 4, "status": "open", "closed_at": None,
                         "close_reason": None},
    "mcs_proposals": {"id": PID, "content_key": KEY, "capability": CAP, "parameter": PARAM, "scope_digest": SCOPE,
                      "epoch_digest": EPOCH, "deficiency_id": DID, "from_index": 1, "to_index": 3,
                      "rule_version": "V1",
                      "basis": dumps({"a": 9, "b": 2, "segment_start": 3, "forward_score": 0.0, "last_a": 9,
                                      "last_b": 2}),
                      "state": "drafted", "outcome": None, "history": dumps([ENTRY]), "created_at": T0,
                      "updated_at": T0},
    "mcs_profiles": {"scope_digest": SCOPE, "epoch_digest": EPOCH, "parameter": PARAM, "revision": 1,
                     "value_index": 3, "state": "applied", "proposal_id": PID, "applied_at": T0,
                     "applied_state_version": 6, "basis": dumps({"a": 12, "b": 3, "segment_start": 3}),
                     "by": "lifecycle"},
    "mcs_holds": {"id": HID, "target": "scope", "capability": CAP, "scope_digest": SCOPE, "at": T0, "by": "sentinel",
                  "reason": "reversals", "cleared_at": None, "cleared_by": None},
    "mcs_counts": {"capability": CAP, "event": "drafted", "n": 1},
}
# The outcome a state carries (the CHECK of migration 23): what a writer sets in the same UPDATE as the state.
OUTCOME = {"drafted": None, "experimenting": None, "unsupported": "unsupported", "inconclusive": "inconclusive"}


def insert(db, table, **changes):
    values = SOUND[table] | changes
    db.execute(f"INSERT INTO {table}({','.join(COLUMNS[table])}) VALUES({','.join('?' * len(COLUMNS[table]))})",
               [values[c] for c in COLUMNS[table]])


def move(db, state, pid=PID):
    """Move a proposal as the lifecycle will: the outcome with the state; an apply after its revision is written; an
    applied proposal rolled back after a rolled_back revision is written."""
    old = db.execute("SELECT state FROM mcs_proposals WHERE id=?", (pid,)).fetchone()[0]
    if state == "applied":
        revision = db.execute("SELECT coalesce(max(revision), 0) + 1 FROM mcs_profiles WHERE scope_digest=? "
                              "AND parameter=?", (SCOPE, PARAM)).fetchone()[0]
        insert(db, "mcs_profiles", revision=revision, proposal_id=pid)
    if old == "applied" and state in ("withdrawn", "rolled_back"):
        revision = db.execute("SELECT max(revision) + 1 FROM mcs_profiles WHERE scope_digest=? AND parameter=?",
                              (SCOPE, PARAM)).fetchone()[0]
        insert(db, "mcs_profiles", revision=revision, value_index=1, state="rolled_back", proposal_id=pid)
    if state in ("withdrawn", "ended"):
        db.execute("UPDATE mcs_proposals SET state=? WHERE id=?", (state, pid))
    else:
        db.execute("UPDATE mcs_proposals SET state=?, outcome=? WHERE id=?",
                   (state, OUTCOME.get(state, "supported"), pid))


def refused(db, sql, params=(), match=None):
    with pytest.raises(sqlite3.IntegrityError, match=match):
        db.execute(sql, params)


def refused_row(db, table, match=None, **changes):
    with pytest.raises(sqlite3.IntegrityError, match=match):
        insert(db, table, **changes)


@pytest.fixture
def db(tmp_path):
    conn = store.create(tmp_path / "individual.sqlite", T0)
    evidence.start_epoch(conn, "desk", T0)
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture
def full(db):
    """One sound row of every table: a proposal resting on its deficiency, approved, and a profile revision of it."""
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for state in ("experimenting", "supported", "approved"):
        move(db, state)
    for table in ("mcs_profiles", "mcs_holds", "mcs_counts"):
        insert(db, table)
    return db


# ---- the migration and its place --------------------------------------------------------------------------------

def test_version_23_is_the_wave_4_tables_appended_last():
    number = next(i for i, s in enumerate(schema.MIGRATIONS) if "CREATE TABLE IF NOT EXISTS mcs_deficiencies(" in s)
    assert number + 1 == schema.MCS_W4_VERSION == 23 and schema.SCHEMA_VERSION == len(schema.MIGRATIONS) > 28
    assert all(not any(t + "(" in script for t in W4) for script in schema.MIGRATIONS[:number])


def test_a_new_individual_has_the_five_tables_with_exactly_these_columns_and_keys(db):
    for table, columns in COLUMNS.items():
        info = list(db.execute(f"PRAGMA table_info({table})"))
        assert tuple(r[1] for r in info) == columns, table
    keys = {t: [r[1] for r in sorted(db.execute(f"PRAGMA table_info({t})"), key=lambda r: r[5]) if r[5]] for t in W4}
    assert keys == {"mcs_deficiencies": ["id"], "mcs_proposals": ["id"],
                    "mcs_profiles": ["scope_digest", "parameter", "revision"], "mcs_holds": ["id"],
                    "mcs_counts": ["capability", "event"]}
    triggers = {name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
    assert set(schema._TRIGGERS_23) <= triggers
    for table in W4:
        assert {f"{table}_no_imagined_i", f"{table}_no_imagined_u", f"{table}_no_artifact_i",
                f"{table}_no_artifact_u"} <= triggers
    for table in W4:
        assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0


def test_sound_rows_of_every_table_are_accepted(full):
    for table in W4:
        assert full.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 1


# ---- the contracts' words are the database's -------------------------------------------------------------------

def _quoted(text):
    return tuple(w.strip("'") for w in text.split(","))


def test_the_fixed_words_of_the_schema_are_the_contracts_words():
    assert _quoted(schema._MCS4_CAPABILITIES) == contracts.CAPABILITIES
    assert schema._MCS4_PARAMETERS == tuple((p, size, d) for p, _, size, d in contracts.ADAPTED_PARAMETERS)
    assert schema._MCS4_PROPOSAL_STATES == contracts.PROPOSAL_STATES
    assert schema._MCS4_OPEN_STATES == contracts.PROPOSAL_OPEN_STATES
    assert schema._MCS4_REACHED_SUPPORTED == contracts.PROPOSAL_REACHED_SUPPORTED
    assert contracts.PROPOSAL_TRANSITIONS[:len(schema._MCS4_TRANSITIONS)] == schema._MCS4_TRANSITIONS   # 25: +1
    assert _quoted(schema._MCS4_OUTCOMES) == contracts.PROPOSAL_OUTCOMES
    assert schema._MCS4_RULE_VERSIONS == contracts.PROPOSAL_RULE_VERSIONS
    assert _quoted(schema._MCS4_PROFILE_STATES) == contracts.PROFILE_STATES
    assert _quoted(schema._MCS4_DEFICIENCY_STATUSES) == contracts.DEFICIENCY_STATUSES
    assert _quoted(schema._MCS4_CRITERIA) == contracts.DEFICIENCY_CRITERIA
    assert contracts.DEFICIENCY_CLOSE_REASONS[:len(schema._MCS5_CLOSE_REASONS)] == schema._MCS5_CLOSE_REASONS
    assert schema._MCS4_REASONS == contracts.REASONS and schema._MCS4_ACTORS == contracts.ACTORS
    assert _quoted(schema._MCS4_HOLD_TARGETS) == contracts.HOLD_TARGETS
    assert _quoted(schema._MCS4_HOLD_BY) == contracts.HOLD_BY
    assert _quoted(schema._MCS4_HOLD_REASONS) == contracts.HOLD_REASONS
    assert schema._MCS4_COUNT_EVENTS == contracts.COUNT_EVENTS
    assert schema._MCS4_MEASURE_KEYS == contracts.DEFICIENCY_MEASURE_KEYS
    assert schema._MCS4_BASIS_KEYS == contracts.PROPOSAL_BASIS_KEYS
    assert schema._MCS4_ENDED_KEYS == contracts.ENDED_BASIS_KEYS
    assert schema._MCS4_HISTORY_KEYS == contracts.PROPOSAL_HISTORY_KEYS
    assert schema._MCS4_HISTORY_REQUIRED == contracts.PROPOSAL_HISTORY_REQUIRED
    assert schema._MCS4_PROFILE_KEYS == contracts.PROFILE_BASIS_KEYS
    assert schema._W5_KINDS == {k: v for k, v in contracts.JSON_KINDS.items() if k in contracts.W4_JSON_KEYS
                                and k not in contracts.PROPOSAL_BASIS_OPTIONAL_KEYS}      # (25's: test_schema_25)
    assert set(contracts.JSON_KINDS) - set(contracts.W4_JSON_KEYS) == set(contracts.JSON_KEYS)
    bounds = contracts.JSON_BOUNDS
    assert (schema._MCS_COUNT_MAX, schema._MCS_SCORE_MAX, schema._MCS_TIME_MAX, schema._MCS_DIGITS) == \
        (bounds["count"][1], bounds["score"][1], bounds["time"][1], contracts.JSON_DIGITS_MAX)
    assert bounds["index"][1] == max(g for _, _, g, _ in contracts.ADAPTED_PARAMETERS) - 1
    assert schema._mcs4_id("") == "[0-9a-f]" * contracts.PROPOSAL_ID_HEX
    assert (contracts.PROPOSAL_ID_PREFIX, contracts.DEFICIENCY_ID_PREFIX, contracts.HOLD_ID_PREFIX) == \
        ("mp_", "md_", "mh_")
    assert contracts.DEFICIENCY_ID_HEX == contracts.HOLD_ID_HEX == contracts.PROPOSAL_ID_HEX == \
        contracts.CONTENT_KEY_HEX == 32
    assert store.MCS_PLASTICITY == contracts.SETTABLE_PLASTICITY_MODES
    assert set(contracts.SETTABLE_PLASTICITY_MODES) == set(contracts.PLASTICITY_MODES) - {"apply"}


def test_the_adapted_parameters_and_variants_are_the_registrys():
    adapted = {p.name: p for p in registry.PARAMETERS.values() if p.capability is not None}
    assert contracts.ADAPTED_PARAMETERS == tuple((n, p.capability, len(p.grid), p.default)
                                                 for n, p in adapted.items())
    assert contracts.CAPABILITIES == tuple(dict.fromkeys(p.capability for p in adapted.values()))
    assert contracts.PROPOSAL_RULE_VERSIONS == tuple(registry.VARIANTS)


def test_the_transitions_are_those_of_section_12_2():
    terminal = set(contracts.PROPOSAL_STATES) - set(contracts.PROPOSAL_OPEN_STATES)
    assert terminal == {"unsupported", "inconclusive", "rejected", "expired", "retained", "rolled_back", "withdrawn",
                        "ended"}
    assert all(a in contracts.PROPOSAL_OPEN_STATES for a, _ in contracts.PROPOSAL_TRANSITIONS)
    assert {b for a, b in contracts.PROPOSAL_TRANSITIONS if a == "experimenting"} == \
        {"supported", "unsupported", "inconclusive", "withdrawn", "ended"}
    assert {a for a, b in contracts.PROPOSAL_TRANSITIONS if b == "ended"} == set(contracts.PROPOSAL_OPEN_STATES)


# ---- a NUL byte or a BLOB in any text column of the seven MCS tables (review A1) ----------------------------------

def _w1_rows(db):
    """A sound prediction and reference (Wave 1), on a question and a reading this individual holds."""
    q = db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES('desk','ask','x','q',?)",
                   (T0,)).lastrowid
    seq = evidence.observe(db, {"id": "e1", "epoch": "desk", "channel": "word", "action": 0, "bit": 0,
                                "root": "ana"}, T0)["seq"]
    prediction = {"id": "mpr_" + "4" * 32, "family": "change.alarm", "target_kind": "question",
                  "target_ref": str(q), "scope_digest": SCOPE, "epoch_digest": EPOCH, "issued_at": T0,
                  "issued_state_version": 1, "due_at": None, "distribution": dumps({"p": 0.7, "llr": 1.25}),
                  "mechanism": "beliefs.detect_change", "mechanism_version": "v1", "settlement_rule": "owner_answer",
                  "outcome_source": None, "outcome": None, "settled_at": None, "status": "open"}
    ref = {"owner_kind": "prediction", "owner_id": prediction["id"], "ref_kind": "reading", "ref_id": str(seq)}
    return prediction, ref


def _put(db, table, values):
    db.execute(f"INSERT INTO {table}({','.join(values)}) VALUES({','.join('?' * len(values))})", list(values.values()))


TEXT = {
    "mcs_predictions": ("id", "family", "target_kind", "target_ref", "scope_digest", "epoch_digest", "distribution",
                        "mechanism", "mechanism_version", "settlement_rule", "status"),
    "mcs_refs": ("owner_kind", "owner_id", "ref_kind", "ref_id"),
    "mcs_deficiencies": ("id", "capability", "scope_digest", "epoch_digest", "criterion", "measure", "status"),
    "mcs_proposals": ("id", "content_key", "capability", "parameter", "scope_digest", "epoch_digest", "deficiency_id",
                      "rule_version", "basis", "state", "history"),
    "mcs_profiles": ("scope_digest", "epoch_digest", "parameter", "state", "proposal_id", "basis"),
    "mcs_holds": ("id", "target", "capability", "scope_digest", "by", "reason"),
    "mcs_counts": ("capability", "event"),
}


@pytest.mark.parametrize("planted", ["nul", "blob"])
@pytest.mark.parametrize("table, column", [(t, c) for t, cs in TEXT.items() for c in cs])
def test_no_text_column_takes_a_nul_or_a_blob(db, table, column, planted):
    """SQLite's length(), GLOB and JSON parser stop at the first NUL: '0123456789abcdef\\x00cam-alice-secret' passed
    every shape check of a digest. Every text column of the seven MCS tables refuses it, and a BLOB."""
    prediction, ref = _w1_rows(db)
    if table in ("mcs_profiles",):
        insert(db, "mcs_deficiencies")
        insert(db, "mcs_proposals")
        for state in ("experimenting", "supported", "approved"):
            move(db, state)
    if table == "mcs_proposals":
        insert(db, "mcs_deficiencies")
    if table == "mcs_refs":
        _put(db, "mcs_predictions", prediction)
    values = {"mcs_predictions": prediction, "mcs_refs": ref}.get(table) or dict(SOUND[table])
    good = values[column]
    bad = good + "\x00cam-alice-secret" if planted == "nul" else good.encode()
    with pytest.raises(sqlite3.IntegrityError):
        _put(db, table, values | {column: bad})
    _put(db, table, values)                                       # the same row, as it should be, is accepted


def test_a_nul_cannot_come_in_by_an_update_of_the_columns_that_change(full):
    db = full
    refused(db, "UPDATE mcs_deficiencies SET measure=?",
            (dumps({"a": 9, "b": 2, "segment_start": 3, "to_index": 3, "variant": "V1"}) + "\x00x",))
    refused(db, "UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason=?",
            (T0 + 1, "no_longer_holds\x00x"))
    refused(db, "UPDATE mcs_proposals SET history=?", (dumps([ENTRY]) + "\x00x",))
    refused(db, "UPDATE mcs_holds SET cleared_at=?, cleared_by=?", (T0 + 1, "owner\x00x"))
    prediction, _ = _w1_rows(db)
    _put(db, "mcs_predictions", prediction)
    refused(db, "UPDATE mcs_predictions SET status='settled', outcome=?, outcome_source='owner', settled_at=?",
            (dumps({"value": 1}) + "\x00x", T0 + 1))
    refused(db, "UPDATE mcs_predictions SET status='settled', outcome=?, outcome_source=?, settled_at=?",
            (dumps({"value": 1}), "owner\x00x", T0 + 1))


# ---- JSON: canonical, bounded by meaning, a word list per key (review A7) -----------------------------------------

@pytest.mark.parametrize("measure", [
    '{"a":9, "b":2,"segment_start":3,"to_index":3,"variant":"V1"}',                 # not as json() writes it
    '{"a":9,"b":2,"segment_start":3,"to_index":3,"variant":"V1"/*Ana*/}',           # JSON5
    '{"a":9,"b":2,"segment_start":3,"to_index":3,"variant":"V1",}',
    dumps({"a": int("9" * 3000), "b": 2, "segment_start": 3, "to_index": 3, "variant": "V1"}),
    '{"a":9,"b":2,"segment_start":1e400,"to_index":3,"variant":"V1"}',
    dumps({"a": 9.5, "b": 2, "segment_start": 3, "to_index": 3, "variant": "V1"}),     # a count is whole
    dumps({"a": -1, "b": 2, "segment_start": 3, "to_index": 3, "variant": "V1"}),
    dumps({"a": 2 ** 53, "b": 2, "segment_start": 3, "to_index": 3, "variant": "V1"}),
    dumps({"a": 9, "b": 2, "segment_start": 3, "to_index": 5, "variant": "V1"}),
    dumps({"a": 9, "b": 2, "segment_start": 3, "to_index": 3, "variant": "rolled_back"}),   # a word of another key
    dumps({"a": 9, "b": 2, "segment_start": 3, "to_index": 3, "variant": True}),
    dumps({"a": 9, "b": 2, "segment_start": 3, "to_index": 3}),                    # a key missing
    dumps({"a": 9, "b": 2, "segment_start": 3, "to_index": 3, "variant": "V1", "c": 1}),
    dumps({"a": 9, "b": 2, "segment_start": 3, "to_index": 3, "variant": "V1\u0000Ana"}),
    dumps({"a": 9, "b": 2, "segment_start": 3, "to_index": 3, "variant": {}}),
    dumps({"a": 1.0000000000000000000001, "b": 2, "segment_start": 3, "to_index": 3, "variant": "V1"}),
    '{"a":0.000000000000000000001234,"b":2,"segment_start":3,"to_index":3,"variant":"V1"}',
])
def test_a_measure_is_canonical_json_of_its_keys_each_within_its_bounds(db, measure):
    refused_row(db, "mcs_deficiencies", measure=measure)


@pytest.mark.parametrize("basis", [
    {"forward_score": 1e9 + 1}, {"forward_score": -1e10}, {"last_a": 0.5}, {"last_b": None}, {"segment_start": "3"},
])
def test_a_basis_is_bounded_by_meaning(db, basis):
    insert(db, "mcs_deficiencies")
    refused_row(db, "mcs_proposals", basis=dumps(json.loads(SOUND["mcs_proposals"]["basis"]) | basis))


@pytest.mark.parametrize("entry", [
    {}, {"state": "drafted"}, ENTRY | {"at": -1}, ENTRY | {"at": 2e10}, ENTRY | {"by": "drafted"},
    ENTRY | {"reason": "V1"}, ENTRY | {"outcome": "applied"}, ENTRY | {"state": "system"}, ENTRY | {"x": 1},
    ENTRY | {"state_version": 1.5},
])
def test_a_history_entry_holds_its_keys_each_with_its_own_words(db, entry):
    insert(db, "mcs_deficiencies")
    refused_row(db, "mcs_proposals", history=dumps([ENTRY, entry]))
    insert(db, "mcs_proposals", history=dumps([ENTRY, ENTRY | {"reason": "no_longer_holds", "outcome": "supported"}]))


def test_wave_1_json_is_canonical_and_bounded(db):
    prediction, _ = _w1_rows(db)
    for bad in ('{"p": 0.7}', '{"p":0.7/*x*/}', '{"p":1.5}', '{"p":0.7,"llr":1e400}',
                dumps({"p": 0.7, "llr": int("1" * 400)})):
        with pytest.raises(sqlite3.IntegrityError):
            _put(db, "mcs_predictions", prediction | {"distribution": bad})
    _put(db, "mcs_predictions", prediction)
    refused(db, "UPDATE mcs_predictions SET status='settled', outcome=?, outcome_source='owner', settled_at=?",
            ('{"value": 1}', T0 + 1))
    db.execute("UPDATE mcs_predictions SET status='settled', outcome=?, outcome_source='owner', settled_at=?",
               (dumps({"value": 1}), T0 + 1))


def test_this_machines_sqlite_and_the_projects_floor():
    """Recorded, not required: canonical text (= json()) refuses JSON5 whatever json_valid accepts on the SQLite in
    use (json_valid is strict only from 3.45)."""
    from neuroscifi.acceptance import doctor
    assert doctor.MIN_SQLITE == (3, 24, 0)
    assert tuple(map(int, sqlite3.sqlite_version.split("."))) >= (3, 38, 0)      # json() and json_each built in


# ---- mcs_deficiencies -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("changes", [
    {"id": "md_" + "1" * 31}, {"id": "mp_" + "1" * 32}, {"id": "md_" + "G" * 32}, {"capability": "Mcs"},
    {"capability": "mcs.plasticity.other"}, {"scope_digest": "Quokka-Zed"}, {"scope_digest": HEX[:15]},
    {"epoch_digest": None}, {"criterion": "odds"}, {"measure": "[1]"}, {"measure": "{"},
    {"measure": dumps({"partner": 1})}, {"measure": dumps({"a": "Quokka"})}, {"measure": dumps({"a": None})},
    {"measure": dumps({"a": 1, "x": "y" * 5000})}, {"opened_at": "now"}, {"opened_state_version": -1},
    {"opened_state_version": 1.5}, {"status": "closed"}, {"status": "shut"}, {"closed_at": T0},
    {"close_reason": "no_longer_holds"}, {"capability": IMAGINED}, {"id": ARTIFACT},
])
def test_a_deficiency_the_database_refuses(db, changes):
    refused_row(db, "mcs_deficiencies", **changes)


def test_one_open_deficiency_per_capability_and_scope_and_a_replace_cannot_take_it(db):
    insert(db, "mcs_deficiencies")
    refused_row(db, "mcs_deficiencies", id="md_" + "4" * 32)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(f"INSERT OR REPLACE INTO mcs_deficiencies({','.join(COLUMNS['mcs_deficiencies'])}) "
                   f"VALUES({','.join('?' * 11)})", [(SOUND["mcs_deficiencies"] | {"id": "md_" + "4" * 32})[c]
                                                     for c in COLUMNS["mcs_deficiencies"]])
    refused_row(db, "mcs_deficiencies")                                     # the same id again
    insert(db, "mcs_deficiencies", id="md_" + "5" * 32, scope_digest=OTHER)  # another scope
    db.execute("UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason='no_longer_holds' WHERE id=?",
               (T0 + 1, DID))
    insert(db, "mcs_deficiencies", id="md_" + "4" * 32)                     # closed: a new one may open
    db.execute("DROP TRIGGER mcs_deficiencies_one_open")                    # the unique index alone still refuses
    refused_row(db, "mcs_deficiencies", id="md_" + "6" * 32)


def test_a_deficiency_is_never_rewritten_and_closed_once_for_a_fixed_reason(db):
    insert(db, "mcs_deficiencies")
    for column, value in (("id", "md_" + "9" * 32), ("capability", CAP), ("scope_digest", OTHER),
                          ("epoch_digest", OTHER), ("criterion", "score_gap"), ("opened_at", T0 + 1),
                          ("opened_state_version", 5)):
        refused(db, f"UPDATE mcs_deficiencies SET {column}=?", (value,))
    refused(db, "UPDATE mcs_deficiencies SET measure=?", (dumps({"name": 1}),))
    db.execute("UPDATE mcs_deficiencies SET measure=?",
               (dumps({"a": 10, "b": 2, "segment_start": 3, "to_index": 3, "variant": "V1"}),))
    refused(db, "UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason='bored'", (T0,))
    refused(db, "UPDATE mcs_deficiencies SET status='closed'")               # a time and a reason with it
    refused(db, "UPDATE mcs_deficiencies SET closed_at=?, close_reason='no_longer_holds'", (T0,))
    refused(db, "UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason='segment_ended'", (T0 - 1,))
    db.execute("UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason='segment_ended'", (T0,))
    for sql in ("UPDATE mcs_deficiencies SET status='open', closed_at=NULL, close_reason=NULL",
                "UPDATE mcs_deficiencies SET close_reason='no_longer_holds'",
                "UPDATE mcs_deficiencies SET measure='{}'"):
        refused(db, sql)


# ---- mcs_proposals --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("changes", [
    {"id": "mp_" + "2" * 31}, {"id": "md_" + "2" * 32}, {"id": "mp_" + "Z" * 32}, {"content_key": "a" * 31},
    {"content_key": "A" * 32}, {"capability": "mcs.plasticity.other"}, {"parameter": "learner.window"},
    {"parameter": "beliefs.nothing"}, {"scope_digest": OTHER}, {"epoch_digest": OTHER},
    {"deficiency_id": "md_" + "7" * 32}, {"from_index": -1}, {"to_index": 5}, {"from_index": 1.5},
    {"to_index": 1}, {"rule_version": "V9"}, {"rule_version": "v1"}, {"basis": "[]"},
    {"basis": dumps({"segment_start": "Quokka"})}, {"basis": dumps({"a": [1]})},
    {"basis": dumps({"a": {"b": 1}})}, {"history": "{}"}, {"history": dumps([[ENTRY]])},
    {"history": dumps([ENTRY | {"by": "Quokka"}])}, {"state": "experimenting"},
    {"state": "applied"}, {"state": "done"}, {"state": "ended"}, {"outcome": "supported"}, {"outcome": "harmful"},
    {"created_at": None}, {"updated_at": "x"}, {"updated_at": T0 - 1}, {"parameter": IMAGINED},
    {"content_key": None, "id": ARTIFACT}, {"from_index": 2, "to_index": 3},
])
def test_a_proposal_the_database_refuses(db, changes):
    insert(db, "mcs_deficiencies")
    refused_row(db, "mcs_proposals", **changes)


def test_a_proposal_rests_on_an_open_deficiency_of_its_own_scope(db):
    refused_row(db, "mcs_proposals")                                          # no deficiency at all
    insert(db, "mcs_deficiencies")
    db.execute("UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason='no_longer_holds'", (T0,))
    refused_row(db, "mcs_proposals")                                          # closed
    insert(db, "mcs_deficiencies", id="md_" + "8" * 32)
    insert(db, "mcs_proposals", deficiency_id="md_" + "8" * 32)


def test_a_proposal_is_drafted_from_the_value_in_force(db):
    """Review A3: from_index is the scope's value in force: the latest revision's value_index (an apply, or the index a
    rollback or a reset returns to), or the default with no revision."""
    insert(db, "mcs_deficiencies")
    refused_row(db, "mcs_proposals", match="value in force", from_index=2, to_index=4)
    insert(db, "mcs_proposals")                                              # from 1, the default
    for state in ("experimenting", "supported", "approved", "applied"):
        move(db, state)                                                      # revision 1: index 3 in force
    db.execute("UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason='no_longer_holds'", (T0,))
    move(db, "retained")
    insert(db, "mcs_deficiencies", id="md_" + "5" * 32)
    refused_row(db, "mcs_proposals", match="value in force", id="mp_" + "5" * 32, content_key=None,
                deficiency_id="md_" + "5" * 32, from_index=1, to_index=2)
    insert(db, "mcs_proposals", id="mp_" + "5" * 32, content_key=None, deficiency_id="md_" + "5" * 32,
           from_index=3, to_index=4)


def test_a_proposals_content_key_is_unique_and_one_is_open_per_scope_and_parameter(db):
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    refused_row(db, "mcs_proposals", id="mp_" + "5" * 32)                     # an open one exists
    refused_row(db, "mcs_proposals", id="mp_" + "5" * 32, content_key=None)
    with pytest.raises(sqlite3.IntegrityError):                              # nor by a REPLACE of its id
        db.execute(f"INSERT OR REPLACE INTO mcs_proposals({','.join(COLUMNS['mcs_proposals'])}) "
                   f"VALUES({','.join('?' * 16)})", [SOUND["mcs_proposals"][c] for c in COLUMNS["mcs_proposals"]])
    move(db, "withdrawn")
    refused_row(db, "mcs_proposals", id="mp_" + "5" * 32)                     # the same content key
    insert(db, "mcs_proposals", id="mp_" + "5" * 32, content_key=None)
    insert(db, "mcs_deficiencies", id="md_" + "6" * 32, scope_digest=OTHER)
    insert(db, "mcs_proposals", id="mp_" + "6" * 32, content_key=None, scope_digest=OTHER,
           deficiency_id="md_" + "6" * 32)                                     # NULL keys do not collide
    db.execute("DROP TRIGGER mcs_proposals_never_replaced")                 # the unique indexes alone still refuse
    move(db, "withdrawn", "mp_" + "5" * 32)
    refused_row(db, "mcs_proposals", id="mp_" + "7" * 32)                     # the content key
    insert(db, "mcs_proposals", id="mp_" + "8" * 32, content_key=None)
    refused_row(db, "mcs_proposals", id="mp_" + "9" * 32, content_key=None)   # a second open one


def test_a_proposal_is_never_rewritten_and_moves_only_as_section_12_2_allows(db):
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for column, value in (("id", "mp_" + "9" * 32), ("capability", CAP), ("parameter", PARAM),
                          ("scope_digest", OTHER), ("epoch_digest", OTHER), ("deficiency_id", DID),
                          ("from_index", 2), ("to_index", 4), ("rule_version", "V2"), ("created_at", T0 + 1),
                          ("content_key", "b" * 32)):
        refused(db, f"UPDATE mcs_proposals SET {column}=?", (value,))
    db.execute("UPDATE mcs_proposals SET content_key=NULL")                 # a key may only be cleared
    refused(db, "UPDATE mcs_proposals SET content_key=?", (KEY,))
    refused(db, "UPDATE mcs_proposals SET basis=?", (dumps({"name": "x"}),))
    refused(db, "UPDATE mcs_proposals SET history=?", (dumps([ENTRY | {"by": "Quokka"}]),))
    refused(db, "UPDATE mcs_proposals SET outcome='harmful'")
    refused(db, "UPDATE mcs_proposals SET outcome='supported'")             # not before the test ends
    for skipped in ("supported", "approved", "applied", "retained", "rolled_back", "expired", "rejected"):
        refused(db, "UPDATE mcs_proposals SET state=?, outcome='supported'", (skipped,))
    refused(db, "UPDATE mcs_proposals SET state='experimenting', updated_at=?", (T0 - 1,))   # never dated back
    for step in ("experimenting", "supported", "approved", "experimenting", "supported", "approved"):
        move(db, step)
    refused(db, "UPDATE mcs_proposals SET state='applied', outcome='supported'", match="profile revision")
    move(db, "applied")                                                      # its revision first
    db.execute("UPDATE mcs_proposals SET state='applied'")                  # staying is no move
    refused(db, "UPDATE mcs_proposals SET state='experimenting', outcome=NULL")
    move(db, "rolled_back")
    for state in contracts.PROPOSAL_STATES:                                  # terminal: nowhere else
        if state != "rolled_back":
            refused(db, "UPDATE mcs_proposals SET state=?", (state,))


@pytest.mark.parametrize("path", [("experimenting", "unsupported"), ("experimenting", "inconclusive"),
                                  ("experimenting", "supported", "rejected"), ("experimenting", "supported", "expired"),
                                  ("experimenting", "supported", "approved", "applied", "retained"),
                                  ("withdrawn",), ("experimenting", "withdrawn"),
                                  ("experimenting", "supported", "approved", "applied", "withdrawn"),
                                  ("experimenting", "supported", "approved", "applied", "rolled_back")])
def test_every_path_of_section_12_2_is_accepted(db, path):
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for state in path:
        move(db, state)
    assert db.execute("SELECT state FROM mcs_proposals").fetchone()[0] == path[-1]


def test_a_terminal_proposal_is_never_changed_and_its_history_only_grows(db):
    """Review A6: the outcome follows the state, a terminal row never changes (but its content key may be cleared),
    the history is only ever appended to and updated_at never goes back."""
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    later = dumps([ENTRY, ENTRY | {"state": "experimenting", "at": T0 + 1}])
    refused(db, "UPDATE mcs_proposals SET history='[]'", match="appended")
    refused(db, "UPDATE mcs_proposals SET history=?", (dumps([ENTRY | {"at": T0 + 9}]),), match="appended")
    db.execute("UPDATE mcs_proposals SET history=?", (later,))
    refused(db, "UPDATE mcs_proposals SET history=?", (dumps([ENTRY]),), match="appended")
    move(db, "experimenting")
    db.execute("UPDATE mcs_proposals SET state='unsupported', outcome='unsupported', updated_at=?", (T0 + 2,))
    for sql, params in (("UPDATE mcs_proposals SET outcome=NULL", ()), ("UPDATE mcs_proposals SET basis=?",
                        (json.dumps({"a": 9, "b": 2, "segment_start": 3, "forward_score": 2.0, "last_a": 9,
                                     "last_b": 2}, separators=(",", ":")),)),
                        ("UPDATE mcs_proposals SET history=?", (dumps(json.loads(later) + [ENTRY]),)),
                        ("UPDATE mcs_proposals SET updated_at=?", (T0 + 3,))):
        refused(db, sql, params, match="never changed")
    db.execute("UPDATE mcs_proposals SET content_key=NULL")


@pytest.mark.parametrize("before", ["drafted", "experimenting", "supported", "approved", "applied"])
def test_a_proposal_is_ended_only_in_the_shape_correction_46_lists(db, before):
    """B1, B2: an ended row keeps its ids, digests, indexes, rule version and created_at; its basis is exactly the
    segment start and the reading count at naming (a + b); content key and history cleared; outcome 'supported' if it
    had reached supported, else NULL. Any other shape at that transition is refused."""
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for state in ("experimenting", "supported", "approved", "applied")[:
                  ("drafted", "experimenting", "supported", "approved", "applied").index(before)]:
        move(db, state)
    outcome = "supported" if before in contracts.PROPOSAL_REACHED_SUPPORTED else None
    good = {"basis": dumps({"segment_start": 3, "readings": 11}), "history": "[]", "content_key": None,
            "outcome": outcome}
    for wrong in ({"basis": dumps({"segment_start": 3, "readings": 12})}, {"basis": SOUND["mcs_proposals"]["basis"]},
                  {"history": dumps([ENTRY])}, {"content_key": KEY}, {"outcome": "unsupported"},
                  {"outcome": None if outcome else "supported"}):
        values = good | wrong
        refused(db, "UPDATE mcs_proposals SET state='ended', basis=:basis, history=:history, "
                    "content_key=:content_key, outcome=:outcome", values)
    db.execute("UPDATE mcs_proposals SET state='ended', basis=:basis, history=:history, content_key=:content_key, "
               "outcome=:outcome", good)
    row = dict(zip(COLUMNS["mcs_proposals"], db.execute("SELECT * FROM mcs_proposals").fetchone()))
    assert row == SOUND["mcs_proposals"] | good | {"state": "ended"}
    refused(db, "UPDATE mcs_proposals SET basis=?", (SOUND["mcs_proposals"]["basis"],))
    refused(db, "UPDATE mcs_proposals SET state='withdrawn'")


# ---- mcs_profiles -----------------------------------------------------------------------------------------------------

@pytest.fixture
def proposed(db):
    """A deficiency and its proposal, approved: what a profile revision of the apply names."""
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for state in ("experimenting", "supported", "approved"):
        move(db, state)
    return db


@pytest.mark.parametrize("changes", [
    {"scope_digest": "Quokka-Zed"}, {"epoch_digest": "x"}, {"parameter": "learner.window"}, {"revision": 0},
    {"revision": 2}, {"value_index": 5}, {"value_index": -1}, {"value_index": 2.5}, {"state": "retained"},
    {"proposal_id": "mp_" + "0" * 32}, {"proposal_id": "md_" + "1" * 32}, {"applied_at": None},
    {"applied_state_version": -2}, {"basis": dumps({"root": "cam"})}, {"basis": dumps({"a": True, "b": None})},
    {"parameter": IMAGINED}, {"proposal_id": ARTIFACT}, {"state": "rolled_back"}, {"state": "reset"},
    {"value_index": 2}, {"proposal_id": None},
])
def test_a_profile_the_database_refuses(proposed, changes):
    refused_row(proposed, "mcs_profiles", **changes)


def test_value_index_is_held_inside_the_grid_by_a_check_too(proposed):
    proposed.execute("DROP TRIGGER mcs_profiles_fixed_words")
    for index in (5, 9, -1):
        refused_row(proposed, "mcs_profiles", value_index=index)
    for index in range(len(registry.PARAMETERS[PARAM].grid)):
        insert(proposed, "mcs_profiles", revision=index + 1, value_index=index)


def test_a_profile_is_append_only_each_revision_the_next_of_its_scope(proposed):
    insert(proposed, "mcs_profiles")
    for column, value in (("state", "rolled_back"), ("value_index", 1), ("revision", 7), ("basis", "{}"),
                          ("applied_at", T0 + 1), ("proposal_id", None)):
        refused(proposed, f"UPDATE mcs_profiles SET {column}=?", (value,))
    refused_row(proposed, "mcs_profiles")                                      # the same revision again
    with pytest.raises(sqlite3.IntegrityError):                               # nor by a REPLACE of it
        proposed.execute(f"INSERT OR REPLACE INTO mcs_profiles({','.join(COLUMNS['mcs_profiles'])}) "
                         f"VALUES({','.join('?' * len(COLUMNS['mcs_profiles']))})",
                         [(SOUND["mcs_profiles"] | {"state": "reset", "value_index": 1})[c]
                          for c in COLUMNS["mcs_profiles"]])
    refused_row(proposed, "mcs_profiles", revision=3)                         # a gap
    refused_row(proposed, "mcs_profiles", revision=2, epoch_digest=OTHER)     # another epoch for the scope
    refused_row(proposed, "mcs_profiles", revision=2, value_index=3, state="reset", proposal_id=None)
    insert(proposed, "mcs_profiles", revision=2, value_index=1, state="rolled_back", proposal_id=None)
    insert(proposed, "mcs_profiles", revision=3, value_index=1, state="reset", proposal_id=None)
    assert [r[0] for r in proposed.execute("SELECT state FROM mcs_profiles ORDER BY revision")] == \
        ["applied", "rolled_back", "reset"]


def test_a_profile_history_goes_from_its_first_revision_up_never_from_its_last(proposed):
    """Review A2: plain SQL could delete the latest, rolled_back, revision (erasing a rollback), or delete revision 1
    and write a new one. Only a prefix can go, so a forget takes the whole history from the first revision up."""
    db = proposed
    insert(db, "mcs_profiles")
    insert(db, "mcs_profiles", revision=2, value_index=1, state="rolled_back")
    insert(db, "mcs_profiles", revision=3, value_index=1, state="reset", proposal_id=None)
    for revision in (3, 2):
        refused(db, "DELETE FROM mcs_profiles WHERE revision=?", (revision,), match="first revision up")
    db.execute("DELETE FROM mcs_profiles WHERE revision=1")
    refused_row(db, "mcs_profiles")                                       # not a new revision 1 under 2 and 3
    db.execute("DELETE FROM mcs_profiles WHERE revision=2")
    db.execute("DELETE FROM mcs_profiles WHERE revision=3")


# ---- mcs_holds ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("changes", [
    {"id": "mh_" + "3" * 30}, {"target": "epoch"}, {"target": "all"}, {"target": "capability"},
    {"target": "scope", "capability": None}, {"target": "scope", "scope_digest": None},
    {"target": "all", "capability": None, "scope_digest": OTHER}, {"capability": "x.y"}, {"by": "system"},
    {"by": "Owner"}, {"reason": "bored"}, {"reason": "Reversals"}, {"cleared_at": T0, "cleared_by": "owner"},
    {"cleared_by": "owner"}, {"at": None}, {"capability": IMAGINED}, {"id": ARTIFACT},
])
def test_a_hold_the_database_refuses(db, changes):
    refused_row(db, "mcs_holds", **changes)


def test_holds_on_everything_and_on_a_capability_hold_no_scope_and_are_never_deleted(db):
    insert(db, "mcs_holds", id="mh_" + "a" * 32, target="all", capability=None, scope_digest=None, by="owner",
           reason="owner_pause")
    insert(db, "mcs_holds", id="mh_" + "b" * 32, target="capability", scope_digest=None, reason="change_rate")
    refused_row(db, "mcs_holds", id="mh_" + "c" * 32, target="capability", capability=None, scope_digest=None)
    insert(db, "mcs_holds")
    for hold in ("mh_" + "a" * 32, "mh_" + "b" * 32):                        # review A2
        refused(db, "DELETE FROM mcs_holds WHERE id=?", (hold,), match="never deleted")
    db.execute("DELETE FROM mcs_holds WHERE target='scope'")                 # a forget of the scope takes it


def test_only_the_clearing_of_a_hold_changes_once_and_only_by_the_owner(db):
    insert(db, "mcs_holds")
    for column, value in (("id", "mh_" + "9" * 32), ("target", "all"), ("capability", CAP), ("scope_digest", OTHER),
                          ("at", T0 + 1), ("by", "owner"), ("reason", "owner_pause")):
        refused(db, f"UPDATE mcs_holds SET {column}=?", (value,))
    refused(db, "UPDATE mcs_holds SET cleared_at=?, cleared_by='sentinel'", (T0,))
    refused(db, "UPDATE mcs_holds SET cleared_at=?", (T0,))
    refused(db, "UPDATE mcs_holds SET cleared_by='owner'")
    refused(db, "UPDATE mcs_holds SET cleared_at=?, cleared_by='owner'", (T0 - 1,))     # not before it was set
    db.execute("UPDATE mcs_holds SET cleared_at=?, cleared_by='owner'", (T0 + 5,))
    refused(db, "UPDATE mcs_holds SET cleared_at=?, cleared_by='owner'", (T0 + 6,))
    refused(db, "UPDATE mcs_holds SET cleared_at=NULL, cleared_by=NULL")
    refused_row(db, "mcs_holds")                                              # the same id again
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(f"INSERT OR REPLACE INTO mcs_holds({','.join(COLUMNS['mcs_holds'])}) VALUES({','.join('?' * 9)})",
                   [SOUND["mcs_holds"][c] for c in COLUMNS["mcs_holds"]])


# ---- mcs_counts -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("changes", [{"event": "forgotten"}, {"event": "Drafted"}, {"capability": "x.y"},
                                    {"n": -1}, {"n": 1.5}, {"n": "x"}, {"capability": IMAGINED}])
def test_a_count_the_database_refuses(db, changes):
    refused_row(db, "mcs_counts", **changes)


def test_a_count_is_only_ever_raised_and_kept(db):
    insert(db, "mcs_counts")
    db.execute("UPDATE mcs_counts SET n=n+1")
    for sql in ("UPDATE mcs_counts SET n=0", "UPDATE mcs_counts SET event='applied'", "DELETE FROM mcs_counts",
                "INSERT OR REPLACE INTO mcs_counts VALUES('mcs.plasticity.reading_error','drafted',0)",
                "INSERT INTO mcs_counts VALUES('mcs.plasticity.reading_error','drafted',9) "
                "ON CONFLICT DO UPDATE SET n=0"):
        refused(db, sql)
    # an UPSERT is refused even when it would raise the count, and the refusal says what to do instead (review A9)
    refused(db, "INSERT INTO mcs_counts VALUES('mcs.plasticity.reading_error','drafted',0) "
                "ON CONFLICT DO UPDATE SET n=n+1", match="inserted once when it is missing and then raised with UPDATE")
    assert db.execute("SELECT n FROM mcs_counts").fetchone()[0] == 2
    for event in contracts.COUNT_EVENTS[1:]:
        insert(db, "mcs_counts", event=event, n=0)


def test_a_tool_opening_the_file_directly_cannot_lower_a_count_by_a_replace(db, tmp_path):
    """Review A8: on a raw connection (recursive_triggers off, so a REPLACE deletes the row it collides with without
    firing the delete trigger) the count is still only raised."""
    insert(db, "mcs_counts", n=5)
    db.close()
    with closing(sqlite3.connect(tmp_path / "individual.sqlite")) as raw:
        assert raw.execute("PRAGMA recursive_triggers").fetchone()[0] == 0
        for sql in ("INSERT OR REPLACE INTO mcs_counts VALUES('mcs.plasticity.reading_error','drafted',0)",
                    "REPLACE INTO mcs_counts VALUES('mcs.plasticity.reading_error','drafted',1)"):
            with pytest.raises(sqlite3.IntegrityError):
                raw.execute(sql)
        assert raw.execute("SELECT n FROM mcs_counts").fetchone()[0] == 5


# ---- the owner's setting mcs_plasticity (ARCHITECTURE 15) ------------------------------------------------------------

def test_mcs_plasticity_is_off_by_default_and_never_turned_on_by_setup():
    assert contracts.PLASTICITY_SETTING == "mcs_plasticity"
    assert store.InstanceConfig().mcs_plasticity == "off"
    assert "mcs_plasticity" in checkpoints.CARRIED_SETTINGS
    assert "mcs_plasticity" not in inspect.getsource(setup_cli)


@pytest.mark.parametrize("value", ["off", "shadow", "propose"])
def test_mcs_plasticity_takes_off_shadow_and_propose(db, value):
    out = store.set_config(db, {"mcs_plasticity": value}, T0 + 1)
    assert store.config(db).mcs_plasticity == value
    assert out["changed"] == ([] if value == "off" else ["mcs_plasticity"])


def test_apply_is_refused_in_a_plain_sentence_and_nothing_is_written(db):
    version = store.state_version(db)
    with pytest.raises(ValidationError) as refusal:
        store.set_config(db, {"mcs_plasticity": "apply"}, T0 + 1)
    assert str(refusal.value).startswith("mcs_plasticity cannot be set to 'apply' yet: ")
    assert "off, shadow and propose" in str(refusal.value)
    assert store.state_version(db) == version and store.config(db).mcs_plasticity == "off"
    for value in ("on", True, None, 1, "Propose"):
        with pytest.raises(ValidationError, match="mcs_plasticity"):
            store.set_config(db, {"mcs_plasticity": value}, T0 + 1)


@pytest.mark.parametrize("damaged", ["apply", "on", True, None, 3, ["propose"]])
def test_a_damaged_value_reads_off_with_a_note_that_names_no_command(db, damaged):
    raw = json.loads(store._meta(db, "config")) | {"mcs_plasticity": damaged}
    db.execute("UPDATE meta SET value=? WHERE key='config'", (json.dumps(raw),))
    assert store.config(db).mcs_plasticity == "off"
    problems = [p for p in store.setting_problems(db) if "mcs_plasticity" in p]
    assert len(problems) == 1 and "reads as off" in problems[0] and "no command" in problems[0]
    assert "`nsf" not in problems[0]
    carried, warnings = checkpoints._live_settings(db)
    assert carried["mcs_plasticity"] == "off"
    assert any("mcs_plasticity" in w and "off was carried" in w for w in warnings)


# ---- an individual at schema 22, or at 21, is upgraded to 23: a safety copy first, the same schema after ------------

def _at(monkeypatch, path, version):
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:version])
        m.setattr(schema, "SCHEMA_VERSION", version)
        m.setattr(store, "SCHEMA_VERSION", version)
        db = store.create(path, T0)
        evidence.start_epoch(db, "desk", T0)
        for i in range(6):
            evidence.observe(db, {"id": f"e{i}", "epoch": "desk", "channel": ("camera", "word")[i % 2], "action": 0,
                                  "bit": i % 2, "root": ("cam-a", "ana")[i % 2]}, T0 + i)
        db.close()
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == version
        assert version >= 23 or raw.execute("SELECT 1 FROM sqlite_master WHERE name='mcs_profiles'").fetchone() is None


def _dump(path):
    with closing(sqlite3.connect(path)) as raw:
        tables = [n for (n,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE "
                                            "'sqlite_%' ORDER BY name")]
        return {t: raw.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in tables}


def _objects(path):
    with closing(sqlite3.connect(path)) as raw:
        return sorted(raw.execute("SELECT type, name, tbl_name, sql FROM sqlite_master"))


def test_an_individual_of_schema_22_is_copied_then_gains_the_five_empty_tables_and_nothing_else(tmp_path,
                                                                                               monkeypatch):
    """ARCHITECTURE 14 (Correction 46, B7): the same safety copy is taken before version 23 for a file at 22 (one
    checkpoint, at 22, so the state version rises by one), and nothing else changes but the new schema objects."""
    path = tmp_path / "at22.sqlite"
    _at(monkeypatch, path, 22)
    before = _dump(path)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        taken = checkpoints.listing(db)
        assert len(taken) == 1 and taken[0]["status"] == "valid"
        assert taken[0]["state_version"] == dict(before["counters"])["state_version"]
    finally:
        db.close()
    after = _dump(path)
    added = (*W4, *SLEEP_TABLES, *LEARNING_TABLES, *NERVOUS_TABLES, *V1_TABLES)  # and Sleep's, 27; learning's, 28;
    #                                                                               nervous', 29; V1's, 34
    assert set(after) - set(before) == set(added) and all(after[t] == [] for t in added)
    assert dict(after["counters"]) == dict(before["counters"]) | {
        "state_version": dict(before["counters"])["state_version"] + 1}
    same = set(before) - {"checkpoints", "counters"}
    assert {t: after[t] for t in same} == {t: before[t] for t in same}
    db = store.open_existing(path)                                           # a second open changes nothing
    db.close()
    assert _dump(path) == after


def test_a_file_going_from_21_to_23_gets_one_copy(tmp_path, monkeypatch):
    path = tmp_path / "at21.sqlite"
    _at(monkeypatch, path, 21)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert len(checkpoints.listing(db)) == 1
    finally:
        db.close()


def test_a_new_file_and_files_upgraded_from_21_and_from_22_hold_the_same_schema_objects(tmp_path, monkeypatch):
    """Review A1: migration 22's statements are untouched and version 23 brings the Wave 1 tables' repaired checks
    (mcs_predictions_shape_*, mcs_refs_shape) to every file, so whichever path a file took to 23, its sqlite_master is
    the same, object for object and statement for statement."""
    fresh = tmp_path / "new.sqlite"
    store.create(fresh, T0).close()
    paths = {"new": fresh}
    for version in (21, 22, 23):
        paths[version] = tmp_path / f"from{version}.sqlite"
        _at(monkeypatch, paths[version], version)
        store.open_existing(paths[version]).close()
    objects = {name: _objects(path) for name, path in paths.items()}
    assert objects["new"] == objects[21] == objects[22] == objects[23]
    names = {name for _, name, _, _ in objects["new"]}
    assert {"mcs_predictions_shape_i", "mcs_predictions_shape_u", "mcs_refs_shape"} <= names


# ---- no stored number outlives another scope's readings (ruling R1, Correction 46 item 6) --------------------------

POOLED = ("log_odds", "odds", "leader", "posterior", "prior", "pool", "weight", "p", "preview", "factors", "p_before",
          "p_after", "settled_before", "settled_after", "alarm_before", "alarm_after", "decision", "llr", "mean")
VALID = {"a": 9, "b": 2, "segment_start": 3, "to_index": 3, "variant": "V1", "forward_score": 0.5, "last_a": 9,
         "last_b": 2, "readings": 11}


@pytest.mark.parametrize("key", POOLED)
def test_no_pooled_or_preview_number_can_be_stored_in_any_json_column(proposed, key):
    """What depends on other scopes' readings (odds, the pooled prior, the posterior and its leader, the preview of
    7.11) is computed on read: every JSON column refuses it, at insert and at update."""
    db = proposed
    measure = {k: VALID[k] for k in contracts.DEFICIENCY_MEASURE_KEYS}
    basis = {k: VALID[k] for k in contracts.PROPOSAL_BASIS_KEYS}
    refused_row(db, "mcs_deficiencies", id="md_" + "e" * 32, scope_digest=OTHER, measure=dumps(measure | {key: 0.5}))
    refused(db, "UPDATE mcs_deficiencies SET measure=?", (dumps(measure | {key: 0.5}),))
    refused(db, "UPDATE mcs_proposals SET basis=?", (dumps(basis | {key: 0.5}),))
    refused(db, "UPDATE mcs_proposals SET history=?", (dumps([ENTRY, ENTRY | {key: 0.5}]),))
    refused_row(db, "mcs_profiles", basis=dumps({"a": 9, "b": 2, "segment_start": 3, key: 0.5}))
    insert(db, "mcs_profiles")


@pytest.mark.parametrize("table, column, keys", [
    ("mcs_deficiencies", "measure", contracts.DEFICIENCY_MEASURE_KEYS),
    ("mcs_proposals", "basis", contracts.PROPOSAL_BASIS_KEYS),
    ("mcs_profiles", "basis", contracts.PROFILE_BASIS_KEYS)])
def test_each_json_column_holds_exactly_its_own_keys(proposed, table, column, keys):
    db = proposed
    own = {k: VALID[k] for k in keys}
    if table == "mcs_profiles":
        insert(db, "mcs_profiles")
        insert(db, "mcs_profiles", revision=2, value_index=1, state="rolled_back")
        for other in set(contracts.W4_JSON_KEYS) - set(keys):
            refused_row(db, "mcs_profiles", revision=3, value_index=1, state="reset", proposal_id=None,
                        basis=dumps(own | {other: VALID.get(other, 1)}))
        insert(db, "mcs_profiles", revision=3, value_index=1, state="reset", proposal_id=None, basis=dumps(own))
        return
    db.execute(f"UPDATE {table} SET {column}=?", (dumps(own),))
    optional = contracts.PROPOSAL_BASIS_OPTIONAL_KEYS if table == "mcs_proposals" else ()    # migration 25: paused
    for other in set(contracts.W4_JSON_KEYS) - set(keys) - set(optional):
        refused(db, f"UPDATE {table} SET {column}=?", (dumps(own | {other: VALID.get(other, 1)}),))
    for missing in keys:
        refused(db, f"UPDATE {table} SET {column}=?", (dumps({k: v for k, v in own.items() if k != missing}),))


def test_an_applied_proposal_is_rolled_back_first_then_withdrawn(proposed):
    """12.2 "an applied proposal is rolled back first", in rows: the apply's revision (applied, the proposal's id),
    written before the proposal becomes applied; then a rolled_back revision (the index it returns to) appended; then
    the proposal moves to withdrawn. The database refuses each move out of order."""
    db = proposed
    refused(db, "UPDATE mcs_proposals SET state='applied'", match="profile revision is written")
    insert(db, "mcs_profiles")                                                 # revision 1: applied, index 3
    db.execute("UPDATE mcs_proposals SET state='applied'")
    refused(db, "UPDATE mcs_proposals SET state='withdrawn'", match="rolled back first")
    refused(db, "UPDATE mcs_proposals SET state='rolled_back'", match="rolled back first")
    insert(db, "mcs_profiles", revision=2, value_index=1, state="rolled_back")    # back to the default
    db.execute("UPDATE mcs_proposals SET state='withdrawn'")
    assert [r for r in db.execute("SELECT revision, value_index, state, proposal_id FROM mcs_profiles "
                                  "ORDER BY revision")] == [(1, 3, "applied", PID), (2, 1, "rolled_back", PID)]


def test_a_reset_revision_also_takes_an_applied_proposal_out_of_force(proposed):
    db = proposed
    move(db, "applied")
    insert(db, "mcs_profiles", revision=2, value_index=1, state="reset", proposal_id=None)   # the setting set off
    db.execute("UPDATE mcs_proposals SET state='withdrawn'")


def test_an_apply_names_the_approved_proposal_and_its_index(proposed):
    db = proposed
    refused_row(db, "mcs_profiles", value_index=2)                             # not the proposal's to_index
    move(db, "experimenting")
    refused_row(db, "mcs_profiles")                                            # the proposal is not approved
    move(db, "supported")
    move(db, "approved")
    insert(db, "mcs_profiles")


def test_the_lifecycle_can_close_an_open_deficiency_the_pool_no_longer_names_and_withdraw_its_proposal(db):
    """The residue of the ruling: an open deficiency and its to_index were chosen with the pool. The schema lets the
    lifecycle's next pass close it with no_longer_holds and withdraw the proposal resting on it from any open state
    but applied (which is rolled back first, above)."""
    for state_path in ((), ("experimenting",), ("experimenting", "supported"),
                       ("experimenting", "supported", "approved")):
        did, pid = "md_" + secrets.token_hex(16), "mp_" + secrets.token_hex(16)
        insert(db, "mcs_deficiencies", id=did)
        insert(db, "mcs_proposals", id=pid, deficiency_id=did, content_key=None)
        for state in state_path:
            move(db, state, pid)
        db.execute("UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason='no_longer_holds' "
                   "WHERE id=?", (T0 + 9, did))
        move(db, "withdrawn", pid)
    assert [r[0] for r in db.execute("SELECT DISTINCT state FROM mcs_proposals")] == ["withdrawn"]


# ---- round 3 of the review -----------------------------------------------------------------------------------------

def test_an_apply_is_refused_over_a_value_in_force_that_changed_since_the_draft(db):
    """The reviewer's sequence (p4_inforce.py): a proposal 3 -> 4 is approved while 3 is in force; the sentinel rolls
    the profile back to the default; the apply would then write 4 over 1, a step of 3. An applied revision requires
    its proposal's from_index to be the value in force at that moment."""
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for state in ("experimenting", "supported", "approved", "applied", "retained"):
        move(db, state)                                                      # revision 1: 3 in force
    p2 = "mp_" + "5" * 32
    insert(db, "mcs_proposals", id=p2, content_key=None, from_index=3, to_index=4)
    for state in ("experimenting", "supported", "approved"):
        move(db, state, p2)
    insert(db, "mcs_profiles", revision=2, value_index=1, state="rolled_back")          # the sentinel: back to 1
    refused_row(db, "mcs_profiles", match="next revision", revision=3, value_index=4, proposal_id=p2)
    move(db, "experimenting", p2)                                         # the lifecycle tests it again instead


def test_a_withdrawn_proposal_keeps_the_outcome_it_had(db):
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    move(db, "experimenting")
    refused(db, "UPDATE mcs_proposals SET state='withdrawn', outcome='supported'", match="keeps the outcome")
    db.execute("UPDATE mcs_proposals SET state='withdrawn'")
    assert db.execute("SELECT outcome FROM mcs_proposals").fetchone()[0] is None


def test_updated_at_never_goes_back_even_while_after_created_at(db):
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    db.execute("UPDATE mcs_proposals SET updated_at=?", (T0 + 10,))
    refused(db, "UPDATE mcs_proposals SET updated_at=?", (T0 + 5,), match="never dated back")
    db.execute("UPDATE mcs_proposals SET updated_at=?", (T0 + 10,))


@pytest.mark.parametrize("version", [21, 22])
def test_a_refused_safety_copy_names_the_files_real_version_and_the_next_migration(tmp_path, monkeypatch, version):
    path = tmp_path / f"at{version}.sqlite"
    _at(monkeypatch, path, version)
    (tmp_path / f"at{version}.checkpoints").write_text("a file where the folder should be")
    with pytest.raises(WritesPaused) as refusal:
        store.open_existing(path)
    assert f"Detail: the checkpoint at schema {version} before migration {version + 1}" in str(refusal.value)


def test_a_kill_between_the_commit_and_the_unmark_leaves_a_registered_archive_the_next_open_keeps(db, tmp_path,
                                                                                               monkeypatch):
    """Review round 3, item 5: the marker goes only after the COMMIT that registers the archive. Killed in between,
    the archive is registered and still marked; remove_unfinished drops the marker and never the archive."""
    path = tmp_path / "individual.sqlite"
    with monkeypatch.context() as m:
        m.setattr(checkpoints, "_unmark", lambda folder, db_path: (_ for _ in ()).throw(SystemExit("killed")))
        with pytest.raises(SystemExit):
            checkpoints.create(db, path, checkpoints.default_dir(path), T0 + 1)
    folder = checkpoints.default_dir(path)
    archives = sorted(folder.glob("*.nsfa"))
    assert len(archives) == 1 and checkpoints._marker(folder, path).exists()
    assert [Path(r["path"]).name for r in checkpoints.listing(db)] == [archives[0].name]
    assert checkpoints.remove_unfinished(db, path) == {}
    assert archives[0].is_file() and not checkpoints._marker(folder, path).exists()
    assert checkpoints.unknown_archives(db, path) == []

