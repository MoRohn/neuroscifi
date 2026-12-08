"""Migration 24 (lane 4-C1; PREREGISTRATION Correction 48): `mcs_profiles.by` (owner, sentinel, lifecycle; required of a
new revision; revisions written before it read as 'owner'), the owner's reject reasons in a proposal's history, and the
deficiency close reason `no_candidate`; the word lists are the contracts'; a new file and files at 21, 22 and 23 end
with the same schema; one safety copy for a file going to 24; the software of schema 23 refuses a file at 24; and
`lineage.end_proposals` ends what it is given in the registered shape, counted once."""
from contextlib import closing
import io
import json
import sqlite3
import subprocess
import tarfile

import pytest

from neuroscifi.instance import checkpoints, evidence, schema, store
from neuroscifi.mcs import contracts, lineage
import _before
import _w4_rows as w4
from test_schema_23 import COLUMNS, SOUND, T0, _at, _objects, insert, move, refused, refused_row

HEAD_23 = "f663db7"           # the tree lane 4-C1 started from: schema 23


@pytest.fixture
def db(tmp_path):
    conn = store.create(tmp_path / "individual.sqlite", T0)
    evidence.start_epoch(conn, "desk", T0)
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture
def proposed(db):
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for state in ("experimenting", "supported", "approved"):
        move(db, state)
    return db


def test_the_words_of_migration_24_are_the_contracts_words():
    assert schema.MCS_BY_VERSION == 24 < schema.MCS_LAST_VERSION == 26 < schema.SCHEMA_VERSION  # 25: test_schema_25
    assert schema._MCS5_PROFILE_BY == contracts.PROFILE_BY[:3] == ("owner", "sentinel", "lifecycle")
    assert schema._MCS5_REJECT_REASONS == contracts.REJECT_REASONS
    assert schema._MCS5_CLOSE_REASONS == contracts.DEFICIENCY_CLOSE_REASONS[:5]
    assert contracts.DEFICIENCY_CLOSE_REASONS[:4] == schema._MCS4_CLOSE_REASONS       # no word of 23 changed
    assert schema._W5_KINDS["reason"] == contracts.JSON_KINDS["reason"]
    assert set(contracts.REJECT_REASONS) <= set(contracts.JSON_KINDS["reason"])


@pytest.mark.parametrize("by", [None, "system", "Owner", "owner\x00alice", b"owner", 1])
def test_a_profile_revision_says_who_wrote_it_in_a_fixed_word(proposed, by):
    refused_row(proposed, "mcs_profiles", by=by)


@pytest.mark.parametrize("by", ["owner", "sentinel", "lifecycle"])
def test_each_writer_is_accepted(proposed, by):
    insert(proposed, "mcs_profiles", by=by)
    refused(proposed, "UPDATE mcs_profiles SET by='owner'", match="append-only")


@pytest.mark.parametrize("reason", ["not_now", "wrong_value", "do_not_change_this", "other"])
def test_the_owners_reject_reasons_are_accepted_in_a_history_and_nothing_else(db, reason):
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for state in ("experimenting", "supported"):
        move(db, state)
    proposed = db
    entry = {"state": "rejected", "at": T0 + 1, "by": "owner", "state_version": 5, "reason": reason,
             "outcome": "supported"}
    history = json.loads(SOUND["mcs_proposals"]["history"])
    proposed.execute("UPDATE mcs_proposals SET state='rejected', history=?", (w4.dumps(history + [entry]),))
    insert(proposed, "mcs_proposals", id="mp_" + "7" * 32, content_key=None,
           history=w4.dumps(history + [entry | {"state": "drafted"}]))       # (a drafted row's history, for the check)
    for bad in ("because", "Not_now", "no_candidate"):
        refused_row(proposed, "mcs_proposals", id="mp_" + "8" * 32, content_key=None,
                    history=w4.dumps(history + [entry | {"reason": bad}]))


def test_a_deficiency_closes_with_no_candidate(db):
    insert(db, "mcs_deficiencies")
    refused(db, "UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason='no_candidates'", (T0,))
    db.execute("UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason='no_candidate'", (T0,))


def test_a_file_at_23_is_copied_and_its_revisions_read_as_owner(tmp_path, monkeypatch):
    """A file at schema 23 holding a profile revision: the safety copy is taken (one, at 23), the revision reads
    'owner' after the upgrade, and a new revision must name its writer."""
    path = tmp_path / "at23.sqlite"
    _at(monkeypatch, path, 23)
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:23])
        m.setattr(schema, "SCHEMA_VERSION", 23)
        m.setattr(store, "SCHEMA_VERSION", 23)
        old = store.open_existing(path)
        with store.write(old):
            for table in ("mcs_deficiencies", "mcs_proposals"):
                old.execute(f"INSERT INTO {table}({','.join(COLUMNS[table])}) VALUES({','.join('?' * len(COLUMNS[table]))})",
                            [SOUND[table][c] for c in COLUMNS[table]])
            for state, outcome in (("experimenting", None), ("supported", "supported"), ("approved", "supported")):
                old.execute("UPDATE mcs_proposals SET state=?, outcome=?", (state, outcome))
            cols = COLUMNS["mcs_profiles"][:-1]
            old.execute(f"INSERT INTO mcs_profiles({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                        [SOUND["mcs_profiles"][c] for c in cols])
        old.close()
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert len(checkpoints.listing(db)) == 1
        assert db.execute("SELECT by FROM mcs_profiles").fetchall() == [("owner",)]
        cols = COLUMNS["mcs_profiles"][:-1]
        with pytest.raises(sqlite3.IntegrityError, match="says who wrote it"):
            db.execute(f"INSERT INTO mcs_profiles({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                       [(SOUND["mcs_profiles"] | {"revision": 2, "state": "rolled_back", "value_index": 1})[c]
                        for c in cols])
    finally:
        db.close()


@pytest.mark.parametrize("version", [21, 22, 23])
def test_one_safety_copy_for_a_file_going_to_24(tmp_path, monkeypatch, version):
    path = tmp_path / f"at{version}.sqlite"
    _at(monkeypatch, path, version)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert len(checkpoints.listing(db)) == 1
    finally:
        db.close()


def test_new_and_upgraded_files_hold_the_same_schema_objects(tmp_path, monkeypatch):
    store.create(tmp_path / "new.sqlite", T0).close()
    objects = {"new": _objects(tmp_path / "new.sqlite")}
    for version in (21, 22, 23):
        path = tmp_path / f"from{version}.sqlite"
        _at(monkeypatch, path, version)
        store.open_existing(path).close()
        objects[version] = _objects(path)
    assert objects["new"] == objects[21] == objects[22] == objects[23]
    assert ("trigger", "mcs_profiles_by_given") in {(t, n) for t, n, _, _ in objects["new"]}


def test_the_software_of_schema_23_refuses_a_file_at_24(tmp_path):
    where = tmp_path / "head"
    where.mkdir()
    packed = subprocess.run(["git", "-C", str(_before.ROOT), "archive", "--format=tar", HEAD_23, "src/neuroscifi"],
                            capture_output=True, check=True, timeout=120).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
        tar.extractall(where, filter="data")
    path = tmp_path / "at24.sqlite"
    store.create(path, T0).close()
    (where / "open.py").write_text("import sys\nfrom neuroscifi.instance import store\n"
                                   "try:\n    store.open_existing(sys.argv[1])\nexcept Exception as e:\n    print(e)\n")
    said = _before.run(where / "src", where, where / "open.py", path).stdout
    assert said.startswith(f"Instance schema {schema.SCHEMA_VERSION} is newer than this software (23)")
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION


# ---- lineage.end_proposals (Correction 47, item 2) -------------------------------------------------------------------

def _two_scopes(db):
    """Two scopes of desk, each with an open deficiency: one proposal experimenting, one supported; one terminal."""
    out = {}
    with store.write(db):
        for n, root in enumerate(("cam-a", "cam-b")):
            scope = lineage.digest(db, "desk", "camera", root)
            did = w4.deficiency(db, scope, lineage.digest(db, "desk"))
            done = w4.draft(db, scope, lineage.digest(db, "desk"), did, to_index=2)
            w4.advance(db, done, "experimenting", "unsupported")
            pid = w4.draft(db, scope, lineage.digest(db, "desk"), did, to_index=3, key=False)
            w4.advance(db, pid, *(("experimenting",), ("experimenting", "supported"))[n])
            out[root] = (pid, done)
    return out


def test_end_proposals_ends_what_it_is_given_in_the_registered_shape_counted_once(db):
    made = _two_scopes(db)
    (a, a_done), (b, _) = made["cam-a"], made["cam-b"]
    with store.write(db):
        assert lineage.end_proposals(db, {"other.capability": [a, b]}) == {}       # not that capability's: left
        out = lineage.end_proposals(db, {w4.CAP: [a, b, a_done, "mp_" + "0" * 32]})
    assert out == {"mcs_proposals_ended": 2}
    rows = dict(db.execute("SELECT id, state || ':' || coalesce(outcome, '-') FROM mcs_proposals"))
    assert rows[a] == "ended:-" and rows[b] == "ended:supported" and rows[a_done] == "unsupported:unsupported"
    assert db.execute("SELECT basis, history, content_key FROM mcs_proposals WHERE id=?", (a,)).fetchone() == \
        (w4.dumps({"segment_start": 2, "readings": 12}), "[]", None)
    assert dict(db.execute("SELECT event, n FROM mcs_counts")) == {"removed_by_expiry": 1}
    with store.write(db):
        assert lineage.end_proposals(db, {w4.CAP: [a, b]}) == {}              # nothing left to end: no count
    assert dict(db.execute("SELECT event, n FROM mcs_counts")) == {"removed_by_expiry": 1}


def test_end_proposals_counts_under_the_word_given_and_no_other(db):
    made = _two_scopes(db)
    with store.write(db):
        lineage.end_proposals(db, {w4.CAP: [made["cam-a"][0]]}, word="removed_by_forget")
    assert dict(db.execute("SELECT event, n FROM mcs_counts")) == {"removed_by_forget": 1}
    with pytest.raises(ValueError):
        lineage.end_proposals(db, {w4.CAP: [made["cam-b"][0]]}, word="withdrawn")
