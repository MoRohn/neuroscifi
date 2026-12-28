"""Schema 32, NERVOUS wave W5 (SPEC 4.5 with AMENDMENTS B1-B4, D3, F2): the migration is a named constant after 31's,
a populated file at 31 takes one safety copy and keeps every row, the SQL words mirror nervous/vocab.py and
webcortex/signing.py, and what the database itself refuses in the three new tables: a device moves only along
vocab.DEVICE_TRANSITIONS and a revoked one never returns (its grants and open requests are revoked with it); a request
names an enrolled device, moves only along vocab.REQUEST_TRANSITIONS and an operation that changes something is never
sent twice; a nonce is a random word written once; an episode performed on a device is never a skill's source."""
from contextlib import closing
import json
import re
import sqlite3

import pytest

from neuroscifi.instance import checkpoints, schema, store
from neuroscifi.nervous import vocab
from neuroscifi.webcortex import signing

from nervous_testkit import T0, individual
from test_nervous_schema_30 import EPISODE, TASK, episode_row, task_row

DEVICE, OTHER_DEVICE = "0123456789abcdef", "fedcba9876543210"
REQUEST = "nq_" + "c" * 32
GRANT = "ng_" + "d" * 32
FINGERPRINT = "ABCD-EF01-2345-6789-ABCD-EF01-2345-6789"
KEY = bytes(range(1, 33))


@pytest.fixture
def db(tmp_path):
    db, _ = individual(tmp_path)
    yield db
    db.close()


def _write(db, sql, params=()):
    with store.write(db):
        db.execute(sql, params)


def _refused(db, sql, params=()):
    with pytest.raises(sqlite3.IntegrityError):
        _write(db, sql, params)


def _row(table, **values):
    return f"INSERT INTO {table}({', '.join(values)}) VALUES({', '.join('?' * len(values))})", tuple(values.values())


def device_row(device=DEVICE, **kw):
    row = {"id": device, "label": "laptop", "role": "embodiment", "state": "pending", "alg": "Ed25519",
           "public_key": KEY, "key_fingerprint": FINGERPRINT, "created_at": T0}
    row.update(kw)
    return _row("nervous_devices", **row)


def enrolled(db, device=DEVICE, **kw):
    _write(db, *device_row(device, state="enrolled", enrolled_at=T0 + 1, **kw))


def request_row(request=REQUEST, device=DEVICE, attempt=1, **kw):
    body = json.dumps({"op": {"kind": "write_file"}})
    row = {"id": request, "task_id": TASK, "episode_id": EPISODE, "n": 1, "device": device, "kind": "perform",
           "idem": f"{request}:{attempt}", "risk": "persistent", "body_digest": "e" * 64, "body": body,
           "state": "sent", "created_at": T0 + 2, "updated_at": T0 + 2}
    row.update(kw)
    return _row("nervous_requests", **row)


def grant_row(grant=GRANT, device=DEVICE, **kw):
    row = {"id": grant, "device": device, "environment": "files", "scope_kind": "path_prefix",
           "scope_value": "/srv/work", "risk_max": "persistent", "origins": json.dumps(["cli"]), "network": 0,
           "live_session": 0, "budget": json.dumps({"tasks_per_day": 5, "operations_per_day": 10,
                                                     "outward_per_day": 0}),
           "created_at": T0 + 1, "created_by": "owner_cli"}
    row.update(kw)
    return _row("nervous_grants", **row)


# ---- the migration ---------------------------------------------------------------------------------------------------

def test_migration_32_is_a_named_constant_after_31():
    at = schema.MIGRATIONS.index(schema._MIGRATION_NERVOUS_W5)
    assert at == schema.MIGRATIONS.index(schema._MIGRATION_NERVOUS_W3) + 1 == 31
    assert store.SAFETY_COPY_LAST >= at + 1 == 32 <= schema.SCHEMA_VERSION         # B3: a safety copy before it
    assert schema.MIGRATIONS.count(schema._MIGRATION_NERVOUS_W5) == 1
    for table in schema.NERVOUS_W5_TABLES:
        assert f"CREATE TABLE IF NOT EXISTS {table}(" in schema._MIGRATION_NERVOUS_W5
        assert all(f"{table}(" not in m for m in schema.MIGRATIONS[:at])
    assert schema.NERVOUS_TABLES == (schema.NERVOUS_W1_TABLES + schema.NERVOUS_W2_TABLES + schema.NERVOUS_W3_TABLES
                                     + schema.NERVOUS_W5_TABLES + schema.NERVOUS_S2B_TABLES)       # 33: names


def test_sql_mirrors_python():
    assert schema.NERVOUS_DEVICE_ROLES == vocab.DEVICE_ROLES
    assert schema.NERVOUS_DEVICE_STATES == vocab.DEVICE_STATES
    assert schema.NERVOUS_DEVICE_TRANSITIONS == vocab.DEVICE_TRANSITIONS
    assert schema.NERVOUS_REQUEST_KINDS == vocab.REQUEST_KINDS
    assert schema.NERVOUS_REQUEST_STATES == vocab.REQUEST_STATES
    assert schema.NERVOUS_REQUEST_TRANSITIONS == vocab.REQUEST_TRANSITIONS
    assert schema.NERVOUS_KEY_ALGORITHMS == signing.ALGORITHMS
    assert schema.NERVOUS_ID_PREFIXES["request"] == vocab.ID_PREFIXES["request"]
    with closing(sqlite3.connect(":memory:")) as raw:
        schema.migrate(raw)
        for table, column, words in [("nervous_devices", "role", vocab.DEVICE_ROLES),
                                     ("nervous_devices", "state", vocab.DEVICE_STATES),
                                     ("nervous_devices", "alg", signing.ALGORITHMS),
                                     ("nervous_requests", "kind", vocab.REQUEST_KINDS),
                                     ("nervous_requests", "state", vocab.REQUEST_STATES),
                                     ("nervous_requests", "risk", vocab.RISK_CLASSES)]:
            sql = " ".join(raw.execute("SELECT sql FROM sqlite_master WHERE name=?", (table,)).fetchone()[0].split())
            match = re.search(rf"\b{column} IN \(([^)]*)\)", sql)
            assert tuple(w.strip().strip("'") for w in match.group(1).split(",")) == words, (table, column)


def _rows(path):
    with closing(sqlite3.connect(path)) as raw:
        tables = [n for (n,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {t: raw.execute(f"SELECT rowid, * FROM {t} ORDER BY rowid").fetchall() for t in tables}


def test_a_populated_31_file_migrates_with_one_safety_copy_and_keeps_every_row(tmp_path, monkeypatch):
    path = tmp_path / "at31.sqlite"
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:31])
        m.setattr(schema, "SCHEMA_VERSION", 31)
        m.setattr(store, "SCHEMA_VERSION", 31)
        m.setattr(store, "SAFETY_COPY_LAST", 31)
        db = store.create(path, T0)
        _write(db, *task_row())
        _write(db, *episode_row())
        _write(db, *grant_row(device="home"))
        db.close()
    before = _rows(path)
    taken, create = [], checkpoints.create

    def watched(db, *args, **kwargs):
        taken.append(db.execute("PRAGMA user_version").fetchone()[0])
        return create(db, *args, **kwargs)
    monkeypatch.setattr(checkpoints, "create", watched)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION >= 32
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert taken == [31] and len(checkpoints.listing(db)) == 1             # B3: one safety copy, at 31
    finally:
        db.close()
    after = _rows(path)
    assert set(after) - set(before) == set(schema.NERVOUS_W5_TABLES + schema.NERVOUS_S2B_TABLES
                                           + (schema.WEB_TASK_PREMISES_TABLES + schema.PROJECT_TABLES + schema.APPROVAL_TABLES + schema.FORESIGHT_TABLES + schema.DIALOGUE_TABLES
        + schema.GROWTH_TABLES + schema.REST_TABLES + schema.NERVOUS_GROWTH_TABLES))                   # 32, 33, 34
    assert all(after[t] == [] for t in schema.NERVOUS_W5_TABLES + schema.NERVOUS_S2B_TABLES)
    same = set(before) - {"checkpoints", "counters"}
    assert {t: after[t] for t in same} == {t: before[t] for t in same} and before["nervous_grants"]
    store.open_existing(path).close()
    assert taken == [31]


def test_the_trigger_names_are_the_helpers(db):
    names = {n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND (tbl_name IN "
                                      "('nervous_devices','nervous_requests','nervous_nonces') "
                                      "OR name IN ('nervous_requests_follow_task', 'nervous_refs_no_device_source', "
                                      "'nervous_skills_device_origin_by_owner'))")}
    assert names == {
        "nervous_devices_moves", "nervous_devices_fixed", "nervous_devices_written_once",
        "nervous_devices_counter_rises", "nervous_devices_revoked_stays", "nervous_devices_never_replaced",
        "nervous_devices_never_renamed", "nervous_devices_revoke_grants",
        "nervous_requests_name_an_enrolled_device", "nervous_requests_at_most_once", "nervous_requests_moves",
        "nervous_requests_fixed", "nervous_requests_written_once", "nervous_requests_never_replaced",
        "nervous_requests_never_renamed", "nervous_requests_cascade", "nervous_requests_follow_task",
        "nervous_nonces_fixed", "nervous_nonces_never_replaced", "nervous_nonces_never_renamed",
        "nervous_refs_no_device_source", "nervous_skills_device_origin_by_owner",
        "nervous_devices_approved_named"}                                   # migration 33's on this table


# ---- devices ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("change", [
    {"id": "home"}, {"id": "0" * 15}, {"id": "0123456789ABCDEF"}, {"label": ""}, {"label": "x" * 41},
    {"role": "home"}, {"role": "phone"}, {"state": "approved"}, {"alg": "RSA"}, {"public_key": "k" * 32},
    {"public_key": KEY[:31]}, {"alg": "ECDSA-P256"}, {"key_fingerprint": FINGERPRINT.lower()},
    {"key_fingerprint": FINGERPRINT[:-1]}, {"advert": "[]"}, {"advert": json.dumps({"a": "x" * 9000}),
                                                               "advert_at": T0},
    {"advert": "{}"}, {"skill_vector": "[]"}, {"counter": -1}, {"state": "enrolled"},
    {"enrolled_at": T0 + 1}, {"state": "revoked"}, {"revoked_at": T0 - 1, "state": "revoked"},
    {"enrolled_at": T0 - 1, "state": "enrolled"},
])
def test_a_device_outside_its_checks_is_refused(db, change):
    _refused(db, *device_row(**change))


def test_device_states_move_only_along_the_table(db):
    """Every (from, to) of vocab.DEVICE_TRANSITIONS is accepted by nervous_devices_moves; every other pair, revoked to
    anything above all, is refused."""
    start = {"pending": {}, "enrolled": {"enrolled_at": T0 + 1}, "revoked": {"revoked_at": T0 + 1}}
    finish = {"pending": "enrolled_at=NULL, revoked_at=NULL", "enrolled": "enrolled_at=coalesce(enrolled_at, ?)",
              "revoked": "revoked_at=?"}
    n = 0
    for a in vocab.DEVICE_STATES:
        for b in vocab.DEVICE_STATES:
            if a == b:
                continue
            n += 1
            device, fingerprint = f"{n:016x}", "-".join([f"{n:04X}"] * 8)
            _write(db, *device_row(device, state=a, key_fingerprint=fingerprint, label=f"d{n}", **start[a]))
            _write(db, "INSERT INTO nervous_device_names VALUES(?, ?, ?)", (device, f"dev{n}", T0))   # 33: named
            sql = f"UPDATE nervous_devices SET state=?, {finish[b]} WHERE id=?"
            params = (b, device) if b == "pending" else (b, T0 + 2, device)
            if (a, b) in vocab.DEVICE_TRANSITIONS:
                _write(db, sql, params)
            else:
                _refused(db, sql, params)
    assert n == 6


def test_a_revoked_device_never_returns_and_its_key_never_enrols_again(db):
    enrolled(db)
    _refused(db, *device_row(OTHER_DEVICE))                                 # the same key on another row
    _write(db, "UPDATE nervous_devices SET state='revoked', revoked_at=? WHERE id=?", (T0 + 5, DEVICE))
    _refused(db, "UPDATE nervous_devices SET state='enrolled' WHERE id=?", (DEVICE,))
    _refused(db, "UPDATE nervous_devices SET counter=9 WHERE id=?", (DEVICE,))
    _refused(db, "UPDATE nervous_devices SET advert='{\"a\":1}', advert_at=? WHERE id=?", (T0, DEVICE))
    _refused(db, "UPDATE nervous_devices SET revoked_at=? WHERE id=?", (T0 + 9, DEVICE))
    _refused(db, *device_row(OTHER_DEVICE))                                 # a revoked key stays taken
    _write(db, "UPDATE nervous_devices SET last_seen=? WHERE id=?", (T0 + 6, DEVICE))
    for column, value in [("label", "other"), ("alg", "ECDSA-P256"), ("public_key", bytes(32)),
                          ("key_fingerprint", "0" * 4 + FINGERPRINT[4:]), ("created_at", T0 + 1)]:
        _refused(db, f"UPDATE nervous_devices SET {column}=? WHERE id=?", (value, DEVICE))
    # a new key, a new device, may take the label again (still a request the owner approves)
    _write(db, *device_row(OTHER_DEVICE, key_fingerprint="1111-" + FINGERPRINT[5:]))


def test_the_counter_never_goes_down(db):
    enrolled(db)
    _write(db, "UPDATE nervous_devices SET counter=5 WHERE id=?", (DEVICE,))
    _refused(db, "UPDATE nervous_devices SET counter=4 WHERE id=?", (DEVICE,))


def test_revoking_a_device_revokes_its_grants_and_open_requests(db):
    _write(db, *task_row())
    _write(db, *episode_row())
    enrolled(db)
    _write(db, *grant_row())
    _write(db, *grant_row("ng_" + "e" * 32, device="home"))
    _write(db, *request_row())
    _write(db, *request_row("nq_" + "f" * 32, n=2, state="sent"))
    _write(db, "UPDATE nervous_requests SET state='accepted', lease_holder='d', lease_expires_at=? WHERE id=?",
           (T0 + 60, REQUEST))
    _write(db, "UPDATE nervous_devices SET state='revoked', revoked_at=? WHERE id=?", (T0 + 10, DEVICE))
    grants = dict(db.execute("SELECT device, revoked_by FROM nervous_grants"))
    assert grants == {DEVICE: "owner_cli", "home": None}
    assert {s for (s,) in db.execute("SELECT state FROM nervous_requests")} == {"revoked"}
    _refused(db, *request_row("nq_" + "1" * 32, n=3))                      # nothing is sent to it again


# ---- requests --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("change", [
    {"id": "nq_short"}, {"idem": "nq_x:1"}, {"idem": REQUEST + ":0"}, {"idem": REQUEST + ":1a"},
    {"idem": "nq_" + "1" * 32 + ":1"}, {"task_id": "not-a-task"}, {"episode_id": None}, {"n": 0},
    {"device": "home"}, {"kind": "shell"}, {"risk": "huge"}, {"body_digest": "e" * 16}, {"body": "[]"},
    {"body": json.dumps({"x": "y" * 17000})}, {"state": "done"}, {"result": "{}"}, {"state": "accepted"},
    {"updated_at": T0 - 5},
])
def test_a_request_outside_its_checks_is_refused(db, change):
    enrolled(db)
    _refused(db, *request_row(**change))


def test_a_request_names_an_enrolled_device(db):
    _refused(db, *request_row())                                           # no such device
    _write(db, *device_row())
    _refused(db, *request_row())                                           # pending: not yet
    _write(db, "INSERT INTO nervous_device_names VALUES(?, 'laptop', ?)", (DEVICE, T0 + 1))      # schema 33
    _write(db, "UPDATE nervous_devices SET state='enrolled', enrolled_at=? WHERE id=?", (T0 + 1, DEVICE))
    _write(db, *request_row())


def test_request_states_move_only_along_the_table(db):
    enrolled(db)
    result = json.dumps({"result": "performed"})
    fill = {"accepted": ", lease_holder='d', lease_expires_at=1", "done": ", result=?", "failed": ", result=?"}
    n = 0
    for a in vocab.REQUEST_STATES:
        for b in vocab.REQUEST_STATES:
            if a == b:
                continue
            n += 1
            rid = "nq_" + f"{n:032x}"
            _write(db, *request_row(rid, task_id=None, episode_id=None, n=None))
            path = {"sent": [], "accepted": ["accepted"], "done": ["accepted", "done"],
                    "failed": ["accepted", "failed"], "expired": ["expired"], "revoked": ["revoked"]}[a]
            for state in path:
                _write(db, f"UPDATE nervous_requests SET state=?{fill.get(state, '')} WHERE id=?",
                       (state, result, rid) if state in ("done", "failed") else (state, rid))
            sql = f"UPDATE nervous_requests SET state=?{fill.get(b, '')} WHERE id=?"
            params = (b, result, rid) if b in ("done", "failed") else (b, rid)
            if (a, b) in vocab.REQUEST_TRANSITIONS:
                _write(db, sql, params)
            else:
                _refused(db, sql, params)
    assert n == 30
    _refused(db, "UPDATE nervous_requests SET result='{\"other\":1}' WHERE state='done'")        # written once


def test_a_changing_operation_is_never_sent_twice(db):
    """AMENDMENTS D3 across devices: a second attempt of the same step's perform is refused unless it only looks;
    a verify_read of the step is another kind and may follow."""
    _write(db, *task_row())
    _write(db, *episode_row())
    enrolled(db)
    _write(db, *request_row())
    _refused(db, *request_row("nq_" + "1" * 32))
    _refused(db, *request_row("nq_" + "1" * 32, risk="reversible"))
    _write(db, *request_row("nq_" + "2" * 32, kind="verify_read", risk="observe"))
    _write(db, *request_row("nq_" + "3" * 32, n=2, kind="perceive", risk="observe"))
    _write(db, *request_row("nq_" + "4" * 32, n=2, kind="perceive", risk="observe", attempt=2))
    for column, value in [("body", "{}"), ("risk", "observe"), ("device", OTHER_DEVICE), ("idem", REQUEST + ":2")]:
        _refused(db, f"UPDATE nervous_requests SET {column}=? WHERE id=?", (value, REQUEST))


def test_forgetting_an_action_task_takes_its_requests(tmp_path):
    """The forget of an action task deletes its row, and its requests and their references by trigger, live and in a
    copy restored from an archive taken before the forget; another task's request stays."""
    from neuroscifi.instance import governance
    db, where = individual(tmp_path)
    try:
        other_task, other_episode = "22222222-3333-4444-5555-666666666666", "ne_" + "b" * 32
        _write(db, *task_row())
        _write(db, *episode_row())
        _write(db, *task_row(other_task))
        _write(db, *episode_row(other_episode, task_id=other_task))
        enrolled(db)
        _write(db, *request_row())
        _write(db, *request_row("nq_" + "1" * 32, task_id=other_task, episode_id=other_episode))
        _write(db, "INSERT INTO nervous_refs(owner_kind, owner_id, kind, ref) VALUES('request', ?, 'task', ?)",
               (REQUEST, TASK))
        row = checkpoints.create(db, where, checkpoints.default_dir(where), T0 + 3)
        governance.forget_research(db, TASK, T0 + 4)
        expected = [("nq_" + "1" * 32,)]
        assert db.execute("SELECT id FROM nervous_requests").fetchall() == expected
        assert db.execute("SELECT count(*) FROM nervous_refs WHERE owner_kind='request'").fetchone() == (0,)
        copy_path = tmp_path / "copy.sqlite"
        checkpoints.restore(db, row["id"], copy_path, T0 + 5)
        copy = store.connect(copy_path)
        try:
            assert copy.execute("SELECT id FROM nervous_requests WHERE task_id=?", (TASK,)).fetchall() == []
            assert copy.execute("SELECT count(*) FROM nervous_refs WHERE owner_kind='request'").fetchone() == (0,)
        finally:
            copy.close()
    finally:
        db.close()


# ---- nonces ----------------------------------------------------------------------------------------------------------

def test_a_nonce_is_a_random_word_written_once(db):
    _write(db, *_row("nervous_nonces", device=DEVICE, nonce="a" * 16, seen_at=T0))
    _write(db, *_row("nervous_nonces", device="home", nonce="A_b-" * 8, seen_at=T0))
    _refused(db, *_row("nervous_nonces", device=DEVICE, nonce="a" * 16, seen_at=T0 + 1))      # seen already
    for bad in [{"nonce": "short"}, {"nonce": "a" * 65}, {"nonce": "a" * 15 + "!"}, {"device": "phone"},
                {"nonce": "b" * 16, "seen_at": "now"}]:
        _refused(db, *_row("nervous_nonces", **{"device": DEVICE, "nonce": "c" * 16, "seen_at": T0, **bad}))
    _refused(db, "UPDATE nervous_nonces SET seen_at=? WHERE device=?", (T0 + 9, DEVICE))
    assert signing.NONCE.fullmatch("A_b-" * 8)


# ---- AMENDMENTS F2 ---------------------------------------------------------------------------------------------------

def test_an_episode_performed_on_a_device_is_never_a_skill_source(db):
    from test_nervous_schema_31 import skill_row
    _write(db, *task_row())
    _write(db, *episode_row(device=DEVICE))
    _write(db, *task_row("22222222-3333-4444-5555-666666666666"))
    _write(db, *episode_row("ne_" + "b" * 32, task_id="22222222-3333-4444-5555-666666666666"))
    _write(db, *skill_row("nk_" + "1" * 32))
    _refused(db, "INSERT INTO nervous_refs(owner_kind, owner_id, kind, ref) VALUES('skill', ?, 'episode', ?)",
             ("nk_" + "1" * 32, EPISODE))
    _write(db, "INSERT INTO nervous_refs(owner_kind, owner_id, kind, ref) VALUES('skill', ?, 'episode', ?)",
           ("nk_" + "1" * 32, "ne_" + "b" * 32))


def test_a_skill_from_a_device_is_made_active_by_the_owner_only(db):
    from test_nervous_schema_31 import skill_row
    _write(db, *skill_row("nk_" + "1" * 32, lineage="1" * 16, state="eligible", reason="trials_passed",
                          origin_device=DEVICE))
    _write(db, *skill_row("nk_" + "2" * 32, lineage="2" * 16, state="eligible", reason="trials_passed"))
    _refused(db, "UPDATE nervous_skills SET state='active', reason='validated' WHERE id=?", ("nk_" + "1" * 32,))
    _write(db, "UPDATE nervous_skills SET state='active', reason='validated' WHERE id=?", ("nk_" + "2" * 32,))
    _write(db, "UPDATE nervous_skills SET state='active', reason='owner' WHERE id=?", ("nk_" + "1" * 32,))
