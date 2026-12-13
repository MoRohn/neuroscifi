"""Migration 25 (lane 4-C fixes; docs/mcs/ARCHITECTURE.md 7.6, 12.2, 14): a proposal's basis may say whether the last
pass of its forward test was clear (`paused`, 0 or 1, in every state but `ended`; nothing else rides in under it, and
no basis key may be written twice or as -0); which states take a basis update (every open state, at 24 and at 25);
the uncleared holds have their own index, so the holds lookup does not grow with the cleared ones; a proposal whose
history is at the cap is still ended or deleted by every forgetting path; and a file at 22, 23 or 24 is copied, then
upgraded with every stored row as it was, the statements run again change nothing, a checkpoint taken at 24 restores
at 25, and the software of schema 24 refuses a file at 25."""
from contextlib import closing
import io
import json
import secrets
import sqlite3
import subprocess
import tarfile

import pytest

from neuroscifi.instance import checkpoints, evidence, governance, schema, store
from neuroscifi.mcs import contracts, lineage
import _before
import _identity_script as script
import _w4_rows as w4
from test_identity_w4 import ADDED_26, ADDED_27, ADDED_28, ADDED_29, CHANGED_26, CHANGED_28, HERE, \
    _objects as _objects_by_name, _rows
from test_schema import LEARNING_TABLES, NERVOUS_TABLES, SLEEP_TABLES, V1_TABLES
from test_schema_23 import COLUMNS, SOUND, T0, _at, _dump, _objects, insert, move, refused, refused_row

HEAD_24 = "d91e700"           # the tree this lane started from: schema 24
PID = SOUND["mcs_proposals"]["id"]
BASIS = json.loads(SOUND["mcs_proposals"]["basis"])
OPEN = contracts.PROPOSAL_OPEN_STATES
PATH = {"drafted": (), "experimenting": ("experimenting",), "supported": ("experimenting", "supported"),
        "approved": ("experimenting", "supported", "approved"),
        "applied": ("experimenting", "supported", "approved", "applied"),
        "unsupported": ("experimenting", "unsupported"), "inconclusive": ("experimenting", "inconclusive"),
        "rejected": ("experimenting", "supported", "rejected"), "expired": ("experimenting", "supported", "expired"),
        "retained": ("experimenting", "supported", "approved", "applied", "retained"),
        "rolled_back": ("experimenting", "supported", "approved", "applied", "rolled_back"),
        "withdrawn": ("experimenting", "withdrawn"), "ended": ("experimenting",)}
# homeostasis.holds' statement, word for word (with a scope; without one the last OR term is left out)
HOLDS = ("SELECT id, target, scope_digest, at, by, reason FROM mcs_holds WHERE cleared_at IS NULL AND ({where}) "
         "ORDER BY at, id")
HOLDS_SCOPE = "target='all' OR (target='capability' AND capability=?1) OR (target='scope' AND scope_digest=?2)"
HOLDS_ALL = "target='all' OR (target='capability' AND capability=?1)"


def dumps(value):
    return json.dumps(value, separators=(",", ":"))


def _with(value):
    """The sound basis with `"paused":<value>` (raw JSON text) appended as its last key."""
    return SOUND["mcs_proposals"]["basis"][:-1] + ',"paused":' + value + "}"


@pytest.fixture
def db(tmp_path):
    conn = store.create(tmp_path / "individual.sqlite", T0)
    evidence.start_epoch(conn, "desk", T0)
    try:
        yield conn
    finally:
        conn.close()


def _proposal_in(db, state):
    """The sound proposal on its deficiency, moved to `state` as the writers move it."""
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for step in PATH[state]:
        move(db, step)
    if state == "ended":
        lineage.end_proposals(db, {w4.CAP: [PID]})
    assert db.execute("SELECT state FROM mcs_proposals").fetchone()[0] == state


# ---- the words and the place of the migration -------------------------------------------------------------------

def test_the_words_of_migration_25_are_the_contracts_words():
    assert schema.MCS_PAUSED_VERSION == 25 < schema.MCS_LAST_VERSION == 26 < schema.SCHEMA_VERSION \
        == len(schema.MIGRATIONS)                                # 26: test_schema_26; 27: tests/sleep; 28: tests/learning
    assert schema._MCS6_BASIS_OPTIONAL == contracts.PROPOSAL_BASIS_OPTIONAL_KEYS[:1] == ("paused",)
    assert schema._W6_KINDS == {k: v for k, v in contracts.JSON_KINDS.items() if k in contracts.W4_JSON_KEYS
                                and k not in contracts.PROPOSAL_BASIS_OPTIONAL_KEYS[1:]}     # (26's: test_schema_26)
    assert contracts.JSON_KINDS["paused"] == "bit" and contracts.JSON_BOUNDS["bit"] == (0, 1)
    assert not set(contracts.PROPOSAL_BASIS_OPTIONAL_KEYS) & set(contracts.PROPOSAL_BASIS_KEYS
                                                                 + contracts.ENDED_BASIS_KEYS)
    assert set(schema._TRIGGERS_25) == {"mcs_proposals_bounded_json_i", "mcs_proposals_bounded_json_u",
                                        "mcs_proposals_moved_by_the_rules", "mcs_deficiencies_closed_once",
                                        "mcs_deficiencies_bounded_json_i", "mcs_deficiencies_bounded_json_u"}
    # Correction 48's words, each appended at the end (readers index the tuples by position)
    assert schema._MCS6_TRANSITIONS == contracts.PROPOSAL_TRANSITIONS == schema._MCS4_TRANSITIONS + (
        ("approved", "expired"),)
    assert schema._MCS6_CLOSE_REASONS == contracts.DEFICIENCY_CLOSE_REASONS[:6] == (
        "no_longer_holds", "segment_ended", "mechanism_reverted", "setting_off", "no_candidate", "rolled_back")
    assert schema._MCS6_PROFILE_BY == contracts.PROFILE_BY == ("owner", "sentinel", "lifecycle", "integrity")
    assert contracts.ACTORS == schema._MCS4_ACTORS == ("system", "owner", "sentinel")      # a history's `by`: as it was
    assert contracts.JSON_KINDS["reason"] == schema._W6_KINDS["reason"] == schema._W5_KINDS["reason"]
    assert "rolled_back" not in contracts.JSON_KINDS["reason"]          # a close reason, not a history reason
    assert not any("mcs_holds_uncleared" in s or "'paused'" in s and "mcs_" in s for s in schema.MIGRATIONS[:24])


# ---- A: `paused` -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("state", OPEN)
def test_paused_is_taken_at_every_pass_in_every_open_state_and_a_basis_without_it_stays_valid(db, state):
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals", basis=_with("1"))                     # drafted with it
    db.execute("UPDATE mcs_proposals SET basis=?", (SOUND["mcs_proposals"]["basis"],))     # and without it
    for step in PATH[state]:
        move(db, step)
    for n, paused in enumerate((1, 0, 1)):
        basis = BASIS | {"forward_score": -0.25 * n, "last_a": 9 + n, "last_b": 2 + n, "paused": paused}
        db.execute("UPDATE mcs_proposals SET basis=?", (dumps(basis),))
        assert json.loads(db.execute("SELECT basis FROM mcs_proposals").fetchone()[0]) == basis
    db.execute("UPDATE mcs_proposals SET basis=?", (SOUND["mcs_proposals"]["basis"],))      # the form before 25
    assert json.loads(db.execute("SELECT basis FROM mcs_proposals").fetchone()[0]).get("paused", 0) == 0


@pytest.mark.parametrize("value", [
    "true", "false", '"1"', '"0"', '"paused"', "2", "-1", "0.5", "1.0", "1e0", "0e0", "-0", "null", "{}", "[]", "[1]",
    '{"paused":1}', '"\\u0000"', "9007199254740991", "0,\"paused\":1", "1,\"paused\":1", "0,\"p\\u0061used\":1",
    " 1", "1 ", "1/*x*/"])
def test_nothing_else_rides_in_under_paused(db, value):
    """Wrong type, a string, a number other than 0 and 1 (-0 included), a nested value, non-canonical JSON and a key
    written twice (spelled the same or escaped) are refused at insert and at update; 0 and 1 are taken."""
    insert(db, "mcs_deficiencies")
    refused_row(db, "mcs_proposals", basis=_with(value))
    insert(db, "mcs_proposals", basis=_with("0"))
    move(db, "experimenting")
    refused(db, "UPDATE mcs_proposals SET basis=?", (_with(value),))
    db.execute("UPDATE mcs_proposals SET basis=?", (_with("1"),))


@pytest.mark.parametrize("planted", [_with("1") + "\x00", _with("1").replace('"paused"', '"pau\x00sed"'),
                                     _with("1").encode(), 1])
def test_a_nul_or_a_blob_in_a_basis_with_paused_is_refused(db, planted):
    insert(db, "mcs_deficiencies")
    refused_row(db, "mcs_proposals", basis=planted)
    insert(db, "mcs_proposals")
    refused(db, "UPDATE mcs_proposals SET basis=?", (planted,))


@pytest.mark.parametrize("key, value", [("a", "9"), ("last_a", "9"), ("forward_score", "0.0"), ("segment_start", "3")])
def test_no_basis_key_is_written_twice(db, key, value):
    insert(db, "mcs_deficiencies")
    twice = SOUND["mcs_proposals"]["basis"][:-1] + f',"{key}":{value}}}'
    refused_row(db, "mcs_proposals", basis=twice)
    insert(db, "mcs_proposals")
    refused(db, "UPDATE mcs_proposals SET basis=?", (twice,))


@pytest.mark.parametrize("key", ["a", "b", "segment_start", "last_a", "last_b", "forward_score"])
def test_minus_zero_is_not_a_second_spelling_of_a_basis_number(db, key):
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    text = dumps(BASIS | {key: 123456789}).replace("123456789", "-0")
    refused(db, "UPDATE mcs_proposals SET basis=?", (text,))
    db.execute("UPDATE mcs_proposals SET basis=?", (dumps(BASIS | {key: 0, "forward_score": -0.0}),))


@pytest.mark.parametrize("before", OPEN)
def test_an_ended_basis_never_holds_paused(db, before):
    """A forget ends a proposal whose basis holds `paused` in the registered shape (segment start and readings only);
    an ended basis with `paused`, at the conversion or after it, is refused."""
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals", basis=_with("1"))
    for step in PATH[before]:
        move(db, step)
    outcome = "supported" if before in contracts.PROPOSAL_REACHED_SUPPORTED else None
    ended = {"segment_start": 3, "readings": 11}
    refused(db, "UPDATE mcs_proposals SET state='ended', basis=?, history='[]', content_key=NULL, outcome=?",
            (dumps(ended | {"paused": 1}), outcome))
    assert lineage.end_proposals(db, {w4.CAP: [PID]}) == {"mcs_proposals_ended": 1}
    assert db.execute("SELECT state, basis FROM mcs_proposals").fetchone() == ("ended", dumps(ended))
    refused(db, "UPDATE mcs_proposals SET basis=?", (dumps(ended | {"paused": 0}),))


# ---- which states take a basis update, before migration 25 and after it ------------------------------------------

@pytest.mark.parametrize("version", [24, 25])
@pytest.mark.parametrize("state", list(PATH))
def test_the_open_states_take_a_basis_update_and_the_terminal_ones_do_not(tmp_path, monkeypatch, version, state):
    """The lifecycle updates last_a, last_b and forward_score (and from 25 paused) at every pass while a proposal is
    experimenting, supported or approved. Every open state takes it, at 24 already; every terminal state refuses it."""
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:version])
        m.setattr(schema, "SCHEMA_VERSION", version)
        m.setattr(store, "SCHEMA_VERSION", version)
        m.setattr(store, "SAFETY_COPY_LAST", version)  # (the safety copy as that software took it)
        db = store.create(tmp_path / "individual.sqlite", T0)
        try:
            assert db.execute("PRAGMA user_version").fetchone()[0] == version
            _proposal_in(db, state)
            basis = BASIS | {"forward_score": 0.75, "last_a": 12, "last_b": 4}
            if version == 25:
                basis["paused"] = 1
            sql = "UPDATE mcs_proposals SET basis=?, updated_at=updated_at"
            if state in OPEN:
                db.execute(sql, (dumps(basis),))
                assert json.loads(db.execute("SELECT basis FROM mcs_proposals").fetchone()[0]) == basis
            else:
                refused(db, sql, (dumps(basis),), match="never changed" if state != "ended" else "keys of its column")
                if state == "ended":            # (its own keys: still never changed)
                    refused(db, sql, (dumps({"segment_start": 3, "readings": 12}),), match="never changed")
        finally:
            db.close()


# ---- B: the holds lookup -------------------------------------------------------------------------------------------

SCOPE = "0123456789abcdef"


def _cleared(db, n):
    """`n` holds, on the scope and on everything by turns, set and then cleared by the owner."""
    rows = [("mh_" + secrets.token_hex(16), *(("scope", w4.CAP, SCOPE), ("all", None, None))[i % 2], T0 + i,
             "sentinel", "reversals", None, None) for i in range(n)]
    db.executemany("INSERT INTO mcs_holds VALUES(?,?,?,?,?,?,?,?,?)", rows)
    db.executemany("UPDATE mcs_holds SET cleared_at=?, cleared_by='owner' WHERE id=?", [(T0 + 10 ** 6, r[0])
                                                                                        for r in rows])


def _held(db):
    """Two holds in force: one on the scope, one on everything."""
    for target, capability, scope in (("scope", w4.CAP, SCOPE), ("all", None, None)):
        db.execute("INSERT INTO mcs_holds VALUES(?,?,?,?,?,'owner','owner_pause',NULL,NULL)",
                   ("mh_" + secrets.token_hex(16), target, capability, scope, T0 + 5))


@pytest.mark.parametrize("where, params", [(HOLDS_SCOPE, (w4.CAP, SCOPE)), (HOLDS_ALL, (w4.CAP,))])
def test_the_holds_lookup_reads_the_index_of_uncleared_holds_in_its_order(db, where, params):
    _cleared(db, 50)
    _held(db)
    plan = [r[3] for r in db.execute("EXPLAIN QUERY PLAN " + HOLDS.format(where=where), params)]
    assert plan == ["SCAN mcs_holds USING INDEX mcs_holds_uncleared"]
    db.execute("ANALYZE")                                       # with statistics too
    plan = [r[3] for r in db.execute("EXPLAIN QUERY PLAN " + HOLDS.format(where=where), params)]
    assert plan == ["SCAN mcs_holds USING INDEX mcs_holds_uncleared"]


def test_the_holds_lookup_does_not_grow_with_the_cleared_holds(db):
    """The number of virtual-machine steps of the lookup (SQLite's own progress counter) is the same at 10 and at
    5,010 cleared holds: it reads the uncleared ones only."""
    steps = []

    def counted():
        n = [0]
        db.set_progress_handler(lambda: n.__setitem__(0, n[0] + 1), 1)
        try:
            found = db.execute(HOLDS.format(where=HOLDS_SCOPE), (w4.CAP, SCOPE)).fetchall()
        finally:
            db.set_progress_handler(None, 1)
        steps.append(n[0])
        return found

    _cleared(db, 10)
    _held(db)
    counted()                                   # (the first run also prepares the statement)
    first = counted()
    _cleared(db, 5000)
    assert counted() == first and len(first) == 2
    assert steps[1] == steps[2] > 0
    db.execute("DROP INDEX mcs_holds_uncleared")     # the control: without it, the lookup reads every hold
    assert counted() == first and steps[3] > 100 * steps[2]


# ---- C: a history at the cap never blocks a forget ------------------------------------------------------------------

def _at_cap(db, pid, size=schema._MCS_JSON_MAX):
    """Append history entries to the proposal (as a writer may) until its history is exactly `size` bytes."""
    old = db.execute("SELECT history FROM mcs_proposals WHERE id=?", (pid,)).fetchone()[0]
    base = dumps(w4.entry("experimenting", version=1))
    for n in range(200):
        extra = size - len(old) - (n + 5) * (len(base) + 1)
        if 0 <= extra <= 5 * 15:
            digits = [min(15, extra - 15 * i) if extra > 15 * i else 0 for i in range(5)]
            entries = [w4.entry("experimenting", version=1)] * n + [
                w4.entry("experimenting", version=10 ** d) for d in digits]
            text = old[:-1] + "," + ",".join(dumps(e) for e in entries) + "]"
            assert len(text.encode()) == size
            db.execute("UPDATE mcs_proposals SET history=? WHERE id=?", (text, pid))
            return text
    raise AssertionError("no history of that size")


def test_the_cap_is_4096_bytes_of_history(db):
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    text = _at_cap(db, PID)
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        db.execute("UPDATE mcs_proposals SET history=?", (text[:-1] + "," + dumps(w4.entry("supported")) + "]",))
    assert len(db.execute("SELECT history FROM mcs_proposals").fetchone()[0]) == 4096


@pytest.mark.parametrize("before", OPEN)
def test_end_proposals_ends_a_proposal_whose_history_is_at_the_cap(db, before):
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    _at_cap(db, PID)
    for step in PATH[before]:
        move(db, step)
    with store.write(db):
        assert lineage.end_proposals(db, {w4.CAP: [PID]}) == {"mcs_proposals_ended": 1}
    assert db.execute("SELECT state, history FROM mcs_proposals").fetchone() == ("ended", "[]")


def _taught(db):
    """desk: cameras cam-b and cam-d, four readings each. {root: [event ids]}."""
    evidence.start_epoch(db, "desk", T0)
    out = {}
    for i in range(8):
        root = ("cam-b", "cam-d")[i % 2]
        evidence.observe(db, {"id": f"e{i}", "epoch": "desk", "channel": "camera", "action": 0, "bit": i % 2,
                              "root": root}, T0 + i)
        out.setdefault(root, []).append(f"e{i}")
    return out


@pytest.mark.parametrize("before", OPEN)
def test_a_forget_ends_and_deletes_proposals_whose_history_is_at_the_cap_and_so_does_a_restore(tmp_path, before):
    """cam-d's own reading is forgotten: cam-d's proposal (history at the cap) is deleted with its scope's rows, and
    cam-b's (history at the cap, same epoch) is ended in place by governance -> lineage.readings_forgotten. A copy
    restored from an archive taken before ends and deletes them alike (lineage.replay)."""
    path = tmp_path / "individual.sqlite"
    db = store.create(path, T0)
    try:
        events = _taught(db)
        made = {}
        with store.write(db):
            for root in ("cam-b", "cam-d"):
                scope, epoch = lineage.digest(db, "desk", "camera", root), lineage.digest(db, "desk")
                did = w4.deficiency(db, scope, epoch)
                made[root] = w4.draft(db, scope, epoch, did)
                _at_cap(db, made[root])
                w4.advance(db, made[root], *PATH[before])
        assert {len(h) for (h,) in db.execute("SELECT history FROM mcs_proposals")} == {4096}
        archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 50)
        governance.forget_evidence(db, events["cam-d"][0], T0 + 100)
        rows = {i: (s, h) for i, s, h in db.execute("SELECT id, state, history FROM mcs_proposals")}
        assert rows == {made["cam-b"]: ("ended", "[]")}
        checkpoints.restore(db, archive["id"], tmp_path / "copy.sqlite", T0 + 200)
        with closing(sqlite3.connect(tmp_path / "copy.sqlite")) as copy:
            assert {i: (s, h) for i, s, h in copy.execute("SELECT id, state, history FROM mcs_proposals")} == rows
    finally:
        db.close()


# ---- D: the upgrade path -------------------------------------------------------------------------------------------

def _w4_rows_at(path, version, monkeypatch):
    """A file at `version` (23 or 24) holding a row of every Wave 4 table, written by that version's software: a
    deficiency, its proposal approved, its profile revision, holds (one cleared) and a count."""
    _at(monkeypatch, path, version)
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:version])
        m.setattr(schema, "SCHEMA_VERSION", version)
        m.setattr(store, "SCHEMA_VERSION", version)
        m.setattr(store, "SAFETY_COPY_LAST", version)  # (the safety copy as that software took it)
        old = store.open_existing(path)
        live = {"scope_digest": lineage.digest(old, "desk", "camera", "cam-a"),     # a scope that holds readings,
                "epoch_digest": lineage.digest(old, "desk")}                       # so a restore keeps its rows

        def put(table, cols):
            values = SOUND[table] | {k: v for k, v in live.items() if k in COLUMNS[table]}
            old.execute(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                        [values[c] for c in cols])

        with store.write(old):
            for table in ("mcs_deficiencies", "mcs_proposals"):
                put(table, COLUMNS[table])
            for state in ("experimenting", "supported", "approved"):
                old.execute("UPDATE mcs_proposals SET state=?, outcome=?",
                            (state, None if state == "experimenting" else "supported"))
            put("mcs_profiles", COLUMNS["mcs_profiles"] if version >= 24 else COLUMNS["mcs_profiles"][:-1])
            for table in ("mcs_holds", "mcs_counts"):
                put(table, COLUMNS[table])
            old.execute("INSERT INTO mcs_holds VALUES(?, 'all', NULL, NULL, ?, 'owner', 'owner_pause', NULL, NULL)",
                        ("mh_" + "9" * 32, T0))
            old.execute("UPDATE mcs_holds SET cleared_at=?, cleared_by='owner' WHERE target='all'", (T0 + 1,))
        old.close()


def _bytes(path):
    """Every row of every table, each value as its storage class and its bytes."""
    with closing(sqlite3.connect(path)) as raw:
        tables = [n for (n,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE "
                                            "'sqlite_%' ORDER BY name")]
        return {t: [tuple((type(v).__name__, v.encode() if isinstance(v, str) else v) for v in row)
                    for row in raw.execute(f"SELECT * FROM {t} ORDER BY rowid")] for t in tables}


@pytest.mark.parametrize("version", [23, 24])
def test_a_file_holding_wave_4_rows_is_copied_and_upgraded_with_every_row_byte_identical(tmp_path, monkeypatch,
                                                                                         version):
    path = tmp_path / f"at{version}.sqlite"
    _w4_rows_at(path, version, monkeypatch)
    before = _bytes(path)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        taken = checkpoints.listing(db)
        assert len(taken) == 1 and taken[0]["status"] == "valid"
        assert taken[0]["state_version"] == dict(_dump(path)["counters"])["state_version"] - 1
    finally:
        db.close()
    after = _bytes(path)
    same = set(before) - {"checkpoints", "counters"}
    changed = {t for t in same if after[t] != before[t]}
    assert changed == ({"mcs_profiles"} if version == 23 else set())        # 24's column `by`, read as owner
    assert set(after) == set(before) | set(SLEEP_TABLES) | set(LEARNING_TABLES) | set(NERVOUS_TABLES) \
        | set(V1_TABLES)                                                                    # 27-29, 34: empty
    with closing(sqlite3.connect(path)) as raw:                 # the statements of 25 (and on) run again: nothing
        objects = _objects(path)
        raw.executescript("BEGIN IMMEDIATE;" + ";\n".join(schema.MIGRATIONS[24:]) + ";COMMIT;")
        assert raw.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
    assert _bytes(path) == after and _objects(path) == objects
    db = store.open_existing(path)                                      # a second open changes nothing
    db.close()
    assert _bytes(path) == after


@pytest.mark.parametrize("version", [21, 22, 23, 24])
def test_one_safety_copy_for_a_file_going_to_25(tmp_path, monkeypatch, version):
    path = tmp_path / f"at{version}.sqlite"
    _at(monkeypatch, path, version)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION and len(checkpoints.listing(db)) == 1
    finally:
        db.close()


def test_new_and_upgraded_files_hold_the_same_schema_objects(tmp_path, monkeypatch):
    store.create(tmp_path / "new.sqlite", T0).close()
    objects = {"new": _objects(tmp_path / "new.sqlite")}
    for version in (21, 22, 23, 24):
        path = tmp_path / f"from{version}.sqlite"
        _at(monkeypatch, path, version)
        store.open_existing(path).close()
        objects[version] = _objects(path)
    assert objects["new"] == objects[21] == objects[22] == objects[23] == objects[24]
    names = {(t, n) for t, n, _, _ in objects["new"]}
    assert {("index", "mcs_holds_uncleared"), ("trigger", "mcs_proposals_bounded_json_i"),
            ("trigger", "mcs_proposals_bounded_json_u")} <= names


def test_a_checkpoint_taken_at_24_verifies_and_restores_at_25_with_its_rows(tmp_path, monkeypatch):
    path = tmp_path / "at24.sqlite"
    _w4_rows_at(path, 24, monkeypatch)
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:24])
        m.setattr(schema, "SCHEMA_VERSION", 24)
        m.setattr(store, "SCHEMA_VERSION", 24)
        m.setattr(store, "SAFETY_COPY_LAST", 24)  # (the safety copy as that software took it)
        old = store.open_existing(path)
        made = checkpoints.create(old, path, checkpoints.default_dir(path), T0 + 10)
        old.close()
    kept = _bytes(path)
    db = store.open_existing(path)          # the upgrade: nothing changed since that checkpoint, so it is the copy
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert [r["id"] for r in checkpoints.listing(db)] == [made["id"]]
        assert checkpoints.verify(db, made["id"], T0 + 20)["ok"]
        checkpoints.restore(db, made["id"], tmp_path / "copy.sqlite", T0 + 30)
    finally:
        db.close()
    with closing(sqlite3.connect(tmp_path / "copy.sqlite")) as copy:
        assert copy.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert copy.execute("SELECT 1 FROM sqlite_master WHERE name='mcs_holds_uncleared'").fetchone() == (1,)
    restored = _bytes(tmp_path / "copy.sqlite")
    for table in ("mcs_deficiencies", "mcs_proposals", "mcs_profiles", "mcs_holds", "mcs_counts"):
        assert restored[table] == kept[table], table


def _head_24(where):
    packed = subprocess.run(["git", "-C", str(_before.ROOT), "archive", "--format=tar", HEAD_24, "src/neuroscifi"],
                            capture_output=True, check=True, timeout=120).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
        tar.extractall(where, filter="data")
    return where / "src"


def test_the_software_of_schema_24_refuses_a_file_at_25(tmp_path):
    where = tmp_path / "head"
    where.mkdir()
    src = _head_24(where)
    path = tmp_path / "at25.sqlite"
    store.create(path, T0).close()
    (where / "open.py").write_text("import sys\nfrom neuroscifi.instance import store\n"
                                   "try:\n    store.open_existing(sys.argv[1])\nexcept Exception as e:\n    print(e)\n")
    said = _before.run(src, where, where / "open.py", path).stdout
    assert said.startswith(f"Instance schema {schema.SCHEMA_VERSION} is newer than this software (24)")
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION


def test_s1_against_schema_24_differs_by_migration_25_only(tmp_path):
    """Against the tree this lane started from (schema 24), with every MCS setting off: the same outputs; the file
    differs by the triggers created again with 25's words or its JSON terms (no key twice, no -0), mcs_profiles' own
    statement, its trigger holding the words of `by` and its JSON trigger (the one exception to its other indexes and
    triggers being word for word 24's), the new index and the schema version."""
    where = tmp_path / "head"
    where.mkdir()
    src = _head_24(where)
    _before.run(src, where, HERE / "_identity_script.py", where / "head.sqlite", where / "head.json")
    expected = json.loads((where / "head.json").read_text(encoding="utf-8"))
    assert script.run(tmp_path / "s1.sqlite") == expected
    before, after = _objects_by_name(where / "head.sqlite"), _objects_by_name(tmp_path / "s1.sqlite")
    assert {k for k in before if k in after and before[k] != after[k]} == {
        ("trigger", "mcs_proposals_bounded_json_i"), ("trigger", "mcs_proposals_bounded_json_u"),
        ("trigger", "mcs_proposals_moved_by_the_rules"), ("trigger", "mcs_deficiencies_closed_once"),
        ("table", "mcs_profiles"), ("trigger", "mcs_profiles_by_given"),
        ("trigger", "mcs_deficiencies_bounded_json_i"), ("trigger", "mcs_deficiencies_bounded_json_u"),
        ("trigger", "mcs_profiles_bounded_json")} | CHANGED_26 | CHANGED_28
    assert set(after) - set(before) == {("index", "mcs_holds_uncleared")} | ADDED_26 | ADDED_27 | ADDED_28 \
        | ADDED_29 \
        and not set(before) - set(after)
    old, new = _rows(where / "head.sqlite"), _rows(tmp_path / "s1.sqlite")
    assert {t: new[t] for t in old if t != "meta"} == {t: old[t] for t in old if t != "meta"}
    old_meta, new_meta = dict(old["meta"]), dict(new["meta"])
    born, born_before = json.loads(new_meta.pop("birth")), json.loads(old_meta.pop("birth"))
    assert (born.pop("schema_version"), born_before.pop("schema_version")) == (schema.SCHEMA_VERSION, 24)
    born.pop("software_version"), born_before.pop("software_version")     # each tree's own version
    for m in (new_meta, old_meta):                                        # and the same field of the migration note
        if "graph_rule_migration" in m:
            note = json.loads(m["graph_rule_migration"])
            note.pop("software_version", None)
            m["graph_rule_migration"] = json.dumps(note, sort_keys=True)
    assert born == born_before and new_meta == old_meta


# ---- E, F, G: Correction 48's words ------------------------------------------------------------------------------

def _at_24(tmp_path, monkeypatch):
    """A new individual made by the software of schema 24 (the context stays open for the test)."""
    m = monkeypatch
    m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:24])
    m.setattr(schema, "SCHEMA_VERSION", 24)
    m.setattr(store, "SCHEMA_VERSION", 24)
    m.setattr(store, "SAFETY_COPY_LAST", 24)  # (the safety copy as that software took it)
    return store.create(tmp_path / "at24.sqlite", T0)


def test_an_approved_proposal_expires_and_stays_expired(db):
    _proposal_in(db, "approved")
    history = json.loads(SOUND["mcs_proposals"]["history"]) + [w4.entry("expired", at=T0 + 30 * 86_400, version=9)]
    db.execute("UPDATE mcs_proposals SET state='expired', history=?, content_key=NULL, updated_at=?",
               (dumps(history), T0 + 30 * 86_400))
    assert db.execute("SELECT state, outcome FROM mcs_proposals").fetchone() == ("expired", "supported")
    for sql in ("UPDATE mcs_proposals SET state='approved'", "UPDATE mcs_proposals SET state='applied'",
                "UPDATE mcs_proposals SET basis=?"):
        refused(db, sql, (_with("1"),) if "?" in sql else ())


@pytest.mark.parametrize("state", ["drafted", "experimenting", "applied"])
def test_no_other_open_state_expires(db, state):
    _proposal_in(db, state)
    refused(db, "UPDATE mcs_proposals SET state='expired', outcome='supported'", match="12.2")


def test_supported_still_expires(db):
    _proposal_in(db, "supported")
    db.execute("UPDATE mcs_proposals SET state='expired'")


def test_a_deficiency_closes_rolled_back_and_with_no_other_new_word(db):
    insert(db, "mcs_deficiencies")
    for bad in ("rolled_bac", "Rolled_back", "rolled_back\x00", "regret", "integrity"):
        refused(db, "UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason=?", (T0, bad))
    db.execute("UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason='rolled_back'", (T0,))
    refused(db, "UPDATE mcs_deficiencies SET close_reason='no_candidate'", match="closed once")


@pytest.mark.parametrize("by", [None, "system", "Integrity", "integrity\x00x", b"integrity", 1, "integrity "])
def test_a_profile_revision_by_integrity_and_no_other_new_word(db, by):
    _proposal_in(db, "approved")
    refused_row(db, "mcs_profiles", by=by)
    insert(db, "mcs_profiles", by="integrity")
    refused(db, "UPDATE mcs_profiles SET by='owner'", match="append-only")


@pytest.mark.parametrize("word", ["expired", "rolled_back", "integrity"])
def test_each_word_was_refused_at_24(tmp_path, monkeypatch, word):
    db = _at_24(tmp_path, monkeypatch)
    try:
        _proposal_in(db, "approved")
        if word == "expired":
            refused(db, "UPDATE mcs_proposals SET state='expired'", match="12.2")
        elif word == "rolled_back":
            refused(db, "UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason='rolled_back'", (T0,))
        else:
            refused_row(db, "mcs_profiles", by="integrity")
    finally:
        db.close()


def test_a_forget_treats_an_expired_proposal_and_the_new_words_as_before(tmp_path):
    """An expired proposal is terminal: another scope's forget in its epoch leaves it as it is; its own scope's
    forget deletes it, with the deficiency closed rolled_back and a revision written by integrity."""
    path = tmp_path / "individual.sqlite"
    db = store.create(path, T0)
    try:
        events = _taught(db)
        made = {}
        with store.write(db):
            for root in ("cam-b", "cam-d"):
                scope, epoch = lineage.digest(db, "desk", "camera", root), lineage.digest(db, "desk")
                did = w4.deficiency(db, scope, epoch)
                made[root] = w4.draft(db, scope, epoch, did)
                w4.advance(db, made[root], "experimenting", "supported", "approved", "expired")
                other = w4.draft(db, scope, epoch, did, to_index=2, key=False)
                w4.advance(db, other, "experimenting", "supported", "approved", "applied", "rolled_back",
                           by="integrity")
                w4.close(db, did, "rolled_back")
        rows = sorted(db.execute("SELECT id, state, outcome, basis, history, content_key FROM mcs_proposals"))
        governance.forget_evidence(db, events["cam-b"][0], T0 + 100)
        scope_d = lineage.digest(db, "desk", "camera", "cam-d")
        left = sorted(db.execute("SELECT id, state, outcome, basis, history, content_key FROM mcs_proposals"))
        assert left == [r for r in rows if db.execute("SELECT scope_digest FROM mcs_proposals WHERE id=?",
                                                      (r[0],)).fetchone() == (scope_d,)]
        assert {s for (s,) in db.execute("SELECT DISTINCT scope_digest FROM mcs_profiles")} == {scope_d}
        assert db.execute("SELECT count(*) FROM mcs_profiles WHERE by='integrity'").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM mcs_deficiencies WHERE close_reason='rolled_back'").fetchone()[0] == 1
        assert dict(db.execute("SELECT event, n FROM mcs_counts")) == {"removed_by_forget": 1}
    finally:
        db.close()


# ---- the rebuild of mcs_profiles (the coordinator's conditions a to f) -------------------------------------------

def _populated_24(path, monkeypatch):
    """A file at 24 whose mcs_profiles holds revisions of three scopes in two epochs: applied, rolled_back and reset,
    written by owner, sentinel and lifecycle, one with `by` NULL (planted past the trigger, as no writer can), rowids
    with a gap (a scope's first revision forgotten), each applied revision naming its proposal."""
    _at(monkeypatch, path, 24)
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:24])
        m.setattr(schema, "SCHEMA_VERSION", 24)
        m.setattr(store, "SCHEMA_VERSION", 24)
        m.setattr(store, "SAFETY_COPY_LAST", 24)  # (the safety copy as that software took it)
        old = store.open_existing(path)
        evidence.start_epoch(old, "lab", T0)
        with store.write(old):
            for n, (epoch, channel, root) in enumerate((("desk", "camera", "cam-a"), ("desk", "word", "ana"),
                                                         ("lab", "camera", "cam-x"))):
                scope, e = lineage.digest(old, epoch, channel, root), lineage.digest(old, epoch)
                did = w4.deficiency(old, scope, e)
                pid = w4.draft(old, scope, e, did)
                w4.advance(old, pid, "experimenting", "supported", "approved", "applied", "rolled_back",
                           by=("sentinel", "owner", "lifecycle")[n])
                old.execute(w4._PROFILE, (scope, e, w4.PARAM, 3, w4.DEFAULT, "reset", None, T0 + 9, 7,
                                          dumps({"a": 1, "b": 2, "segment_start": 0}), "lifecycle"))
            old.execute("DELETE FROM mcs_profiles WHERE rowid=1")                     # a gap in the rowids
            old.execute("DROP TRIGGER mcs_profiles_by_given")
            old.execute(w4._PROFILE, (lineage.digest(old, "lab", "camera", "cam-x"), lineage.digest(old, "lab"),
                                      w4.PARAM, 4, w4.DEFAULT, "reset", None, T0 + 10, 8,
                                      dumps({"a": 1, "b": 2, "segment_start": 0}), None))
            old.execute(schema._TRIGGERS_24["mcs_profiles_by_given"])
        old.close()
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("SELECT count(*), count(by), count(DISTINCT by) FROM mcs_profiles").fetchone() == (9, 8, 3)


def _state(path):
    """user_version, every sqlite_master row, every row of every table with its rowid and storage classes."""
    with closing(sqlite3.connect(path)) as raw:
        tables = [n for (n,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE "
                                            "'sqlite_%' ORDER BY name")]
        return (raw.execute("PRAGMA user_version").fetchone()[0],
                sorted(raw.execute("SELECT type, name, tbl_name, sql FROM sqlite_master")),
                {t: [tuple((type(v).__name__, v.encode() if isinstance(v, str) else v) for v in row)
                     for row in raw.execute(f"SELECT rowid, * FROM {t} ORDER BY rowid")] for t in tables})


def _statements(text):
    out, pending = [], ""
    for piece in text.split(";"):
        pending += piece + ";"
        if sqlite3.complete_statement(pending):
            if pending.strip(" \n;"):
                out.append(pending)
            pending = ""
    assert "".join(out).replace(";", "").split() == text.replace(";", "").split()
    return out


def test_a_failure_at_any_statement_of_25_leaves_the_file_at_24_byte_for_byte(tmp_path, monkeypatch):
    """(a) The migration is one transaction: a statement that fails, injected before each of its statements and
    after the last, rolls all of it back; the file is the same bytes as before, and opens at 24."""
    source = tmp_path / "at24.sqlite"
    _populated_24(source, monkeypatch)
    before = source.read_bytes()
    statements = _statements(schema.MIGRATIONS[24])
    assert any("DROP TABLE main.mcs_profiles" in s for s in statements) and len(statements) > 20
    for k in range(len(statements) + 1):
        path = tmp_path / f"fail{k}.sqlite"
        path.write_bytes(before)
        failing = "".join(statements[:k]) + "\nSELECT * FROM no_such_table_25;" + "".join(statements[k:])
        with monkeypatch.context() as m:
            m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:24] + [failing])
            with closing(sqlite3.connect(path)) as raw:
                with pytest.raises(sqlite3.OperationalError, match="no_such_table_25"):
                    schema.migrate(raw)
                assert not raw.in_transaction and raw.execute("PRAGMA user_version").fetchone()[0] == 24
        assert path.read_bytes() == before, k
        assert not (tmp_path / f"fail{k}.sqlite-wal").exists() or not (tmp_path / f"fail{k}.sqlite-wal").stat().st_size


def test_a_failure_in_the_rebuild_comes_after_the_safety_copy_and_leaves_24(tmp_path, monkeypatch):
    path = tmp_path / "at24.sqlite"
    _populated_24(path, monkeypatch)
    before = _state(path)
    statements = _statements(schema.MIGRATIONS[24])
    k = next(i for i, s in enumerate(statements) if "INSERT INTO main.mcs_profiles" in s)
    failing = "".join(statements[:k]) + "\nSELECT * FROM no_such_table_25;" + "".join(statements[k:])
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:24] + [failing])
        with pytest.raises(sqlite3.OperationalError):
            store.open_existing(path)
    after = _state(path)
    assert after[0] == 24 and after[1] == before[1]
    assert {t: r for t, r in after[2].items() if t not in ("checkpoints", "counters")} == \
        {t: r for t, r in before[2].items() if t not in ("checkpoints", "counters")}
    assert len(after[2]["checkpoints"]) == 1                    # the safety copy was taken first, and stays
    db = store.open_existing(path)                              # the next open finishes the upgrade, no second copy
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION and len(checkpoints.listing(db)) == 1
    finally:
        db.close()


def test_a_populated_table_is_rebuilt_row_for_row_and_refuses_what_it_refused(tmp_path, monkeypatch):
    """(b) every row the same, column for column, with its rowid and storage classes; every MCS object of the
    upgraded file word for word a new file's. (c) the rules of 23 and 24 hold on the rebuilt table. (e) the
    connection's pragmas as they were; integrity and foreign-key checks clean."""
    path = tmp_path / "at24.sqlite"
    _populated_24(path, monkeypatch)
    before = _state(path)
    with closing(sqlite3.connect(path)) as raw:
        raw.execute("PRAGMA foreign_keys=ON")                   # as store.connect sets it
        pragmas = [raw.execute(f"PRAGMA {p}").fetchone() for p in ("foreign_keys", "legacy_alter_table")]
        assert schema.migrate(raw) == schema.SCHEMA_VERSION
        assert [raw.execute(f"PRAGMA {p}").fetchone() for p in ("foreign_keys", "legacy_alter_table")] == pragmas
        assert raw.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert raw.execute("PRAGMA foreign_key_check").fetchall() == []
        assert raw.execute("SELECT name FROM sqlite_temp_master").fetchall() == []
    after = _state(path)
    assert after[2] == before[2] | dict.fromkeys((*SLEEP_TABLES, *LEARNING_TABLES, *NERVOUS_TABLES, *V1_TABLES), [])
    # every table, mcs_profiles included, row for row (and 27's, 28's and 29's, empty)
    store.create(tmp_path / "new.sqlite", T0).close()
    fresh = _state(tmp_path / "new.sqlite")
    mcs = [r for r in after[1] if "mcs_" in r[2]]
    assert mcs == [r for r in fresh[1] if "mcs_" in r[2]] and len(mcs) > 60
    assert ("index", "sqlite_autoindex_mcs_profiles_1", "mcs_profiles", None) in mcs      # lineage's INDEXED BY
    with closing(sqlite3.connect(path)) as db:
        scope, e, rev, value, state, pid = db.execute(
            "SELECT scope_digest, epoch_digest, revision, value_index, state, proposal_id FROM mcs_profiles "
            "ORDER BY rowid DESC LIMIT 1").fetchone()
        refused(db, "UPDATE mcs_profiles SET by='integrity' WHERE rowid=2", match="append-only")
        refused(db, "UPDATE mcs_profiles SET value_index=0", match="append-only")
        refused(db, "DELETE FROM mcs_profiles WHERE scope_digest=? AND revision=?", (scope, rev),
                match="first revision up")
        refused(db, "INSERT OR REPLACE INTO mcs_profiles SELECT * FROM mcs_profiles WHERE rowid=2")
        row = (scope, e, w4.PARAM, rev + 1, w4.DEFAULT, "reset", None, T0 + 11, 9,
               dumps({"a": 1, "b": 2, "segment_start": 0}))
        for by in (None, "system", "integrity\x00", b"integrity", 1, 1.5):
            refused(db, w4._PROFILE, (*row, by))
        for bad in ({"value_index": 9}, {"revision": rev + 2}, {"state": "applied"}, {"basis": '{"a":1}'},
                    {"scope_digest": "imagined:" + "0" * 32}):
            changed = dict(zip(_PROFILE_COLUMNS_NO_BY, row)) | bad
            refused(db, w4._PROFILE, (*changed.values(), "integrity"))
        db.execute(w4._PROFILE, (*row, "integrity"))
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]


_PROFILE_COLUMNS_NO_BY = COLUMNS["mcs_profiles"][:-1]


# ---- no key twice and no -0 in any Wave 4 JSON column ----------------------------------------------------------------

MEASURE = SOUND["mcs_deficiencies"]["measure"]
ENTRY_TEXT = dumps(json.loads(SOUND["mcs_proposals"]["history"])[0])
PROFILE_BASIS = SOUND["mcs_profiles"]["basis"]


def _twice(text, key, value):
    return text[:-1] + f',"{key}":{value}}}'


@pytest.mark.parametrize("bad", [_twice(MEASURE, "a", "9"), _twice(MEASURE, "variant", '"V1"'),
                                 MEASURE[:-1] + ',"\\u0061":9}', MEASURE.replace('"b":2', '"b":-0'),
                                 MEASURE.replace('"to_index":3', '"to_index":-0')])
def test_a_measure_has_no_key_twice_and_no_minus_zero(db, bad):
    refused_row(db, "mcs_deficiencies", measure=bad)
    insert(db, "mcs_deficiencies")
    refused(db, "UPDATE mcs_deficiencies SET measure=?", (bad,))
    db.execute("UPDATE mcs_deficiencies SET measure=?", (MEASURE.replace('"b":2', '"b":0'),))


@pytest.mark.parametrize("bad", [_twice(ENTRY_TEXT, "state", '"drafted"'), _twice(ENTRY_TEXT, "by", '"owner"'),
                                 ENTRY_TEXT.replace('"state_version":4', '"state_version":-0'),
                                 _twice(ENTRY_TEXT, "reason", '"regret"')[:-1] + ',"reason":"regret"}'])
def test_a_history_entry_has_no_key_twice_and_no_minus_zero(db, bad):
    insert(db, "mcs_deficiencies")
    refused_row(db, "mcs_proposals", history="[" + ENTRY_TEXT + "," + bad + "]")
    insert(db, "mcs_proposals")
    refused(db, "UPDATE mcs_proposals SET history=?", ("[" + ENTRY_TEXT + "," + bad + "]",))
    db.execute("UPDATE mcs_proposals SET history=?",
               ("[" + ENTRY_TEXT + "," + ENTRY_TEXT.replace('"state_version":4', '"state_version":0') + "]",))


@pytest.mark.parametrize("bad", [_twice(PROFILE_BASIS, "a", "12"), _twice(PROFILE_BASIS, "segment_start", "3"),
                                 PROFILE_BASIS.replace('"b":3', '"b":-0')])
def test_a_profile_basis_has_no_key_twice_and_no_minus_zero(db, bad):
    _proposal_in(db, "approved")
    refused_row(db, "mcs_profiles", basis=bad)
    insert(db, "mcs_profiles", basis=PROFILE_BASIS.replace('"b":3', '"b":0'))


def test_stored_rows_with_no_key_twice_stay_valid_after_the_upgrade(tmp_path, monkeypatch):
    """Rows written at 24 pass every check of 25 when written again as they are: a measure, a basis and a history
    rewritten with their own text, and a profile basis taken by the next revision."""
    path = tmp_path / "at24.sqlite"
    _w4_rows_at(path, 24, monkeypatch)
    store.open_existing(path).close()
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        db.execute("UPDATE mcs_deficiencies SET measure=measure")
        db.execute("UPDATE mcs_proposals SET basis=basis, history=history")
        scope, e, basis = db.execute("SELECT scope_digest, epoch_digest, basis FROM mcs_profiles").fetchone()
        db.execute(w4._PROFILE, (scope, e, w4.PARAM, 2, w4.DEFAULT, "rolled_back", PID, T0 + 5, 9, basis, "integrity"))


# ---- the database's own lists, read from the triggers a file at 25 holds (review of 25, item 1) ---------------------

def _stored(db, name):
    return db.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)).fetchone()[0]


def _words_of_contracts():
    """Every word contracts.py fixes, from every tuple of words (nested ones too) and JSON_KINDS."""
    out = set()

    def take(value):
        if isinstance(value, str):
            out.add(value)
        elif isinstance(value, (tuple, list)):
            for v in value:
                take(v)
    for name in dir(contracts):
        if name.isupper():
            take(getattr(contracts, name))
    for v in contracts.JSON_KINDS.values():
        take(v)
    return out


def _candidates(words):
    """The contracts' words and, for each of `words`, its near misses."""
    near = {f(w) for w in words for f in (str.upper, str.title, lambda w: w + " ", lambda w: " " + w,
                                          lambda w: w[:-1], lambda w: w + "s", lambda w: w + "\x00x",
                                          lambda w: w.replace("_", "-"), lambda w: w.replace("_", ""))}
    return sorted(_words_of_contracts() | near | {"", "system", "regret", "rejected"})


def test_the_moves_the_database_allows_are_exactly_the_contracts(db):
    """Every ordered pair of the 13 states against the trigger the file holds (mcs_proposals_moved_by_the_rules, as
    sqlite_master keeps it, run on a table of the state alone): the moves it lets through are PROPOSAL_TRANSITIONS,
    no more and no fewer, and staying in a state is never refused by it."""
    probe = sqlite3.connect(":memory:")
    probe.execute("CREATE TABLE mcs_proposals(state TEXT)")
    probe.execute(_stored(db, "mcs_proposals_moved_by_the_rules"))
    allowed = set()
    for a in contracts.PROPOSAL_STATES:
        for b in contracts.PROPOSAL_STATES:
            probe.execute("DELETE FROM mcs_proposals")
            probe.execute("INSERT INTO mcs_proposals VALUES(?)", (a,))
            try:
                probe.execute("UPDATE mcs_proposals SET state=?", (b,))
                allowed.add((a, b))
            except sqlite3.IntegrityError as refusal:
                assert "12.2" in str(refusal)
    assert len(contracts.PROPOSAL_STATES) == 13
    assert allowed == set(contracts.PROPOSAL_TRANSITIONS) | {(s, s) for s in contracts.PROPOSAL_STATES}
    assert len(set(contracts.PROPOSAL_TRANSITIONS)) == len(contracts.PROPOSAL_TRANSITIONS)


def test_the_close_reasons_the_database_allows_are_exactly_the_contracts(db):
    probe = sqlite3.connect(":memory:")
    probe.execute("CREATE TABLE mcs_deficiencies(status, closed_at, close_reason, measure, opened_at)")
    probe.execute(_stored(db, "mcs_deficiencies_closed_once"))
    allowed = set()
    for word in _candidates(contracts.DEFICIENCY_CLOSE_REASONS):
        probe.execute("DELETE FROM mcs_deficiencies")
        probe.execute("INSERT INTO mcs_deficiencies VALUES('open', NULL, NULL, '{}', 0)")
        try:
            probe.execute("UPDATE mcs_deficiencies SET status='closed', closed_at=1, close_reason=?", (word,))
            allowed.add(word)
        except sqlite3.IntegrityError as refusal:
            assert "closed once" in str(refusal)
    assert allowed == set(contracts.DEFICIENCY_CLOSE_REASONS)


def test_the_writers_the_database_allows_are_exactly_the_contracts(db):
    probe = sqlite3.connect(":memory:")
    probe.execute("CREATE TABLE mcs_profiles(by)")
    probe.execute(_stored(db, "mcs_profiles_by_given"))
    allowed = set()
    for word in [None, *_candidates(contracts.PROFILE_BY)]:
        try:
            probe.execute("INSERT INTO mcs_profiles VALUES(?)", (word,))
            allowed.add(word)
        except sqlite3.IntegrityError as refusal:
            assert "says who wrote it" in str(refusal)
    assert allowed == set(contracts.PROFILE_BY)
