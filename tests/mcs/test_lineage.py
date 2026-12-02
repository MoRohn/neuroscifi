"""What a forget and a restore do to MCS rows (mcs/lineage.py; docs/mcs/ARCHITECTURE.md 3.3, EVALUATION_PLAN 12): after
every forget that can touch a scope, an epoch or a partner, no MCS row of the forgotten thing remains, by name or by
digest (the recomputed key of a Wave 1 row), in the live file or in a copy restored from an archive taken before,
between or after the forgets, nor in a copy of a copy; a forget inside the same transaction as an MCS write leaves
nothing either; the rows of what was not forgotten stay."""
from contextlib import closing
import hashlib
import json
import re
import secrets
import sqlite3

import pytest

from neuroscifi.instance import checkpoints, evidence, governance, store
from neuroscifi.instance.errors import NotFound, WritesPaused
from neuroscifi.mcs import contracts, lineage
import _before

T0 = 1_800_000_000.0
DAY = 86_400.0
PARTNER = "Quokka-Zed"          # a private name: it must leave no trace in any MCS row
CAMERA = "cam-okapi"
MCS = ("mcs_predictions", "mcs_refs")


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "individual.sqlite"
    db = store.create(path, T0)
    try:
        yield db, path
    finally:
        db.close()


def teach(db, epochs=("desk", "lab"), rounds=6):
    """Each epoch: a camera, the partner and a reference root, `rounds` readings each. {(epoch, root): [seqs]}."""
    seqs, n = {}, 0
    for epoch in epochs:
        evidence.start_epoch(db, epoch, T0)
        for _ in range(rounds):
            for channel, root in (("camera", CAMERA), ("word", PARTNER), ("reference", "ref-1")):
                n += 1
                out = evidence.observe(db, {"id": f"{epoch}-{n:03d}", "epoch": epoch, "channel": channel,
                                            "action": 0, "bit": n % 2, "root": root}, T0 + n)
                seqs.setdefault((epoch, root), []).append(out["seq"])
    return seqs


def question(db, epoch, scope):
    return db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(?,?,?,?,?)",
                      (epoch, "ask", scope, "q", T0)).lastrowid


def predict(db, epoch, channel=None, root=None, *, readings=(), epochs=(), family=None):
    """A prediction as the ledger writes it: about the scope (or, without one, the epoch), on a question of its own,
    naming `readings` (seqs) and `epochs` (names) besides. Returns its id."""
    pid = contracts.PREDICTION_ID_PREFIX + secrets.token_hex(16)
    scope = f"{'partner' if channel == 'word' else 'camera'}:{root}" if root else f"epoch:{epoch}"
    pending = question(db, epoch, scope)
    db.execute("INSERT INTO mcs_predictions(id,family,target_kind,target_ref,scope_digest,epoch_digest,issued_at,"
               "issued_state_version,distribution,mechanism,mechanism_version,settlement_rule,status) "
               "VALUES(?,?,'question',?,?,?,?,1,'{\"p\":0.6}','beliefs.detect_change','v1','owner_answer','open')",
               (pid, family or ("change.alarm" if root else "epoch.match"), pending,
                lineage.digest(db, epoch, channel, root) if root else None, lineage.digest(db, epoch), T0))
    refs = [("question", pending)] + [("reading", s) for s in readings] + \
        [("epoch", lineage.digest(db, e)) for e in epochs]
    db.executemany("INSERT INTO mcs_refs VALUES('prediction',?,?,?)", [(pid, k, str(v)) for k, v in refs])
    return pid


def world(db):
    """Teach two epochs and write a prediction on every scope, an epoch match of lab against desk, and one naming a
    reading. {name: prediction id}."""
    seqs = teach(db)
    out = {f"{epoch}/{root}": predict(db, epoch, channel, root)
           for epoch in ("desk", "lab") for channel, root in (("camera", CAMERA), ("word", PARTNER))}
    out["lab<-desk"] = predict(db, "lab", epochs=("desk",))
    out["desk/partner@reading"] = predict(db, "desk", "word", PARTNER, readings=(seqs[("desk", PARTNER)][2],))
    return out, seqs


def held(db):
    return {pid for (pid,) in db.execute("SELECT id FROM mcs_predictions")}


def texts(db):
    """Every value of every MCS row, as text."""
    return [str(v) for table in MCS for r in db.execute(f"SELECT * FROM {table}") for v in r]


def traces(db, digests, names=(PARTNER,)):
    """The values of MCS rows that hold a forgotten name (in any case) or digest."""
    return [t for t in texts(db) if any(n.lower() in t.lower() for n in names) or t in digests]


def digests_of(db, *scopes):
    return {lineage.digest(db, *scope) for scope in scopes}


def restored(db, checkpoint, dest, now):
    checkpoints.restore(db, checkpoint["id"], dest, now)
    return closing(sqlite3.connect(dest))


# ---- the digest ---------------------------------------------------------------------------------------------------

def test_the_digest_is_never_a_name_and_differs_between_individuals(tmp_path):
    one, two = (store.create(tmp_path / f"{n}.sqlite", T0) for n in ("one", "two"))
    try:
        for db in (one, two):
            evidence.start_epoch(db, "desk", T0)
        for scope in [("desk", "word", PARTNER), ("desk", "camera", CAMERA), ("desk",)]:
            a, b = lineage.digest(one, *scope), lineage.digest(two, *scope)
            assert a != b and len(a) == len(b) == contracts.DIGEST_HEX and not a.strip("0123456789abcdef")
            assert all(part.lower() not in a for part in scope)
            salt = store.birth(one)["instance_id"]
            expected = json.dumps([salt, *scope, *([None, None] if len(scope) == 1 else [])], separators=(",", ":"))
            assert a == hashlib.sha256(expected.encode()).hexdigest()[:16]
            assert a == lineage.digest(one, *scope)                       # the same scope, the same digest
        kinds = {lineage.digest(one, "desk", "word", "ana"), lineage.digest(one, "desk", "camera", "ana"),
                 lineage.digest(one, "lab", "word", "ana"), lineage.digest(one, "desk"),
                 lineage.digest(one, "desk:word", "word", "ana"), lineage.digest(one, "desk", "word", "ana ")}
        assert len(kinds) == 6
        for bad in [("desk", "reference", "r"), ("desk", "word", None), ("desk", None, "ana")]:
            with pytest.raises(ValueError):
                lineage.digest(one, *bad)
    finally:
        one.close()
        two.close()


# ---- every forget of a scope, an epoch or a partner, live and restored -------------------------------------------

def _forget_events(db, seqs, now):
    for epoch in ("desk", "lab"):
        for seq in seqs[(epoch, PARTNER)]:
            event = db.execute("SELECT id FROM evidence WHERE seq=?", (seq,)).fetchone()[0]
            governance.forget_evidence(db, event, now)


def _forget_readings(db, seqs, now):
    governance.sweep(db, T0 + 8 * DAY)                    # every event becomes a consolidated reading
    assert db.execute("SELECT count(*) FROM evidence").fetchone()[0] == 0
    for epoch in ("desk", "lab"):
        for seq in seqs[(epoch, PARTNER)]:
            assert governance.forget_consolidated(db, seq, now)["status"] == "forgotten"


FORGETS = {
    # kind: (forget, the scopes it removes, the epochs it removes, the predictions that must stay). A learning reading
    # leaving an epoch takes every row of that epoch and every epoch match (ADR-091 decision 3; lineage's docstring):
    # the forgets of a partner or a camera in both epochs leave nothing; forgetting lab leaves desk's rows.
    "partner": (lambda db, seqs, now: governance.forget_partner(db, PARTNER, now),
                [("desk", "word", PARTNER), ("lab", "word", PARTNER)], [], set()),
    "camera": (lambda db, seqs, now: governance.forget_camera(db, CAMERA, now),
               [("desk", "camera", CAMERA), ("lab", "camera", CAMERA)], [], set()),
    "epoch": (lambda db, seqs, now: governance.forget_epoch(db, "lab", now),
              [("lab", "word", PARTNER), ("lab", "camera", CAMERA)], ["lab"],
              {"desk/" + CAMERA, "desk/" + PARTNER, "desk/partner@reading"}),
    "events": (_forget_events, [("desk", "word", PARTNER), ("lab", "word", PARTNER)], [], set()),
    "readings": (_forget_readings, [("desk", "word", PARTNER), ("lab", "word", PARTNER)], [], set()),
}


@pytest.mark.parametrize("kind", sorted(FORGETS))
def test_every_forget_of_a_scope_leaves_no_mcs_row_of_it_by_name_or_digest(individual, tmp_path, kind):
    db, path = individual
    made, seqs = world(db)
    forget, scopes, epochs, kept = FORGETS[kind]
    gone = digests_of(db, *scopes) | {lineage.digest(db, e) for e in epochs}
    assert traces(db, gone)                                          # the needles are there before the forget
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 50)
    version = store.state_version(db)

    forget(db, seqs, T0 + 100)
    assert held(db) == {made[name] for name in kept}
    assert traces(db, gone) == []
    assert store.state_version(db) > version
    assert db.execute("SELECT status FROM checkpoints WHERE id=?", (archive["id"],)).fetchone()[0] == "stale"
    logged = [json.loads(e) for (e,) in db.execute("SELECT effects FROM deletion_log")]
    assert any(e.get("mcs_removed") for e in logged)                 # the forget's own record counts them

    with restored(db, archive, tmp_path / "restored.sqlite", T0 + 200) as copy:
        assert held(copy) == {made[name] for name in kept}
        assert traces(copy, gone) == []


def test_the_sweeps_expiry_without_consolidation_takes_every_row_of_the_scopes_it_empties(individual, tmp_path):
    db, path = individual
    made, _ = world(db)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 50)
    store.set_config(db, {"consolidation": False}, T0 + 60)
    out = governance.sweep(db, T0 + 8 * DAY)
    assert out["expired"] == 36 and held(db) == set() and texts(db) == []
    with restored(db, archive, tmp_path / "restored.sqlite", T0 + 8 * DAY + 1) as copy:
        assert held(copy) == set()


def test_the_sweeps_expiry_with_consolidation_keeps_every_row(individual):
    db, _ = individual
    made, _ = world(db)
    governance.sweep(db, T0 + 8 * DAY)
    assert db.execute("SELECT count(*) FROM evidence").fetchone()[0] == 0
    assert held(db) == set(made.values())       # a reading consolidated keeps its seq: nothing a row names went


def test_a_forgotten_reading_takes_the_predictions_that_name_it(individual, tmp_path):
    db, path = individual
    made, seqs = world(db)
    named = seqs[("desk", PARTNER)][2]
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 50)
    event = db.execute("SELECT id FROM evidence WHERE seq=?", (named,)).fetchone()[0]
    out = governance.forget_evidence(db, event, T0 + 100)
    # the reading left desk: every row of desk, and the epoch match (lab's, naming desk) go; lab's own rows stay
    assert out["effects"]["mcs_removed"] == {"mcs_predictions": 4, "mcs_refs": 6}
    assert held(db) == {made["lab/" + CAMERA], made["lab/" + PARTNER]}
    assert str(named) not in [r for (r,) in db.execute("SELECT ref_id FROM mcs_refs WHERE ref_kind='reading'")]
    with restored(db, archive, tmp_path / "restored.sqlite", T0 + 200) as copy:
        assert held(copy) == held(db)
        assert copy.execute("SELECT count(*) FROM mcs_refs WHERE owner_id=?",
                            (made["desk/partner@reading"],)).fetchone()[0] == 0


def test_a_forgotten_consolidated_reading_takes_the_predictions_that_name_it(individual, tmp_path):
    db, path = individual
    made, seqs = world(db)
    governance.sweep(db, T0 + 8 * DAY)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 8 * DAY + 1)
    governance.forget_consolidated(db, seqs[("desk", PARTNER)][2], T0 + 8 * DAY + 2)
    assert held(db) == {made["lab/" + CAMERA], made["lab/" + PARTNER]}
    with restored(db, archive, tmp_path / "restored.sqlite", T0 + 8 * DAY + 3) as copy:
        assert held(copy) == held(db)


def test_a_restore_from_before_between_or_after_the_forgets_holds_no_row_of_them(individual, tmp_path):
    db, path = individual
    made, _ = world(db)
    gone = digests_of(db, ("desk", "word", PARTNER), ("lab", "word", PARTNER), ("lab", "camera", CAMERA)) | \
        {lineage.digest(db, "lab")}
    oldest = checkpoints.create(db, path, tmp_path / "cps", T0 + 40)
    first = checkpoints.create(db, path, tmp_path / "cps", T0 + 50)
    governance.forget_partner(db, PARTNER, T0 + 60)
    between = checkpoints.create(db, path, tmp_path / "cps", T0 + 70)
    governance.forget_epoch(db, "lab", T0 + 80)
    after = checkpoints.create(db, path, tmp_path / "cps", T0 + 90)
    live = held(db)
    assert live == set() and traces(db, gone) == []                # (the partner left both epochs)
    for n, archive in enumerate((oldest, first, between, after)):
        with restored(db, archive, tmp_path / f"r{n}.sqlite", T0 + 100 + n) as copy:
            assert held(copy) == live and traces(copy, gone) == [], n

    # A copy of a copy: the copy restored from `first` carries the forgets, and restoring through it the archive
    # it lists from before (`oldest`) removes the rows again.
    with closing(store.open_existing(tmp_path / "r1.sqlite")) as copy:
        assert [r["id"] for r in checkpoints.listing(copy)] == [oldest["id"]]
        checkpoints.restore(copy, oldest["id"], tmp_path / "second.sqlite", T0 + 300)
    with closing(sqlite3.connect(tmp_path / "second.sqlite")) as second:
        assert held(second) == live and traces(second, gone) == []


def test_a_forget_in_the_same_transaction_as_an_mcs_write_leaves_nothing(individual):
    db, _ = individual
    teach(db)
    label = "partner:#" + governance.root_digest(store.birth(db)["instance_id"], PARTNER)
    with store.write(db):
        pid = predict(db, "desk", "word", PARTNER)
        other = predict(db, "desk", "camera", CAMERA)
        governance._remove(db, "channel='word' AND root=?", (PARTNER,), T0 + 100, reason="partner_forgotten",
                           cause=f"forget:{label}", kind="partner", target=label,
                           consolidated=("channel='word' AND root=?", (PARTNER,)), scopes=(f"partner:{PARTNER}",))
        assert pid not in held(db) and other not in held(db)        # desk lost readings: both its rows go
        # the ledger writing a reference for the removed row afterwards, in the same transaction, is refused
        with pytest.raises(sqlite3.IntegrityError, match="belongs to a record this individual holds"):
            db.execute("INSERT INTO mcs_refs VALUES('prediction',?,'question','1')", (pid,))
    assert held(db) == set()
    assert traces(db, digests_of(db, ("desk", "word", PARTNER))) == []


def traced(db):
    """The statements `db` runs from now on (expanded), in a list."""
    statements = []
    db.set_trace_callback(statements.append)
    return statements


def test_a_forget_of_web_memory_or_a_conversation_does_no_mcs_work(individual):
    """No Wave 1 row can name research, knowledge or a source (contracts.REF_KINDS; the schema refuses any other
    kind), and these forgets remove no reading and no owner question: they run no MCS statement at all and leave
    every MCS row as it was, even one a write outside every forget left without readings."""
    from neuroscifi.voice import transcripts
    from neuroscifi.webcortex import orchestrator, state
    db, _ = individual
    teach(db, epochs=("desk",))
    rows = {predict(db, "desk", "camera", CAMERA), predict(db, "desk", "word", PARTNER)}
    db.execute("UPDATE evidence SET consent='memory_only' WHERE root=?", (PARTNER,))   # no learning reading left
    state.set_config(db, {"enabled": True}, T0)
    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0 + 1)
    sid = transcripts.start_session(db, "owner", "console:x", "voice_text", T0 + 6)
    transcripts.upsert(db, sid, "u1", speaker="user", source="asr", status="final", text="hello", now=T0 + 7)
    statements = traced(db)
    governance.forget_research(db, task["id"], T0 + 5)
    governance.forget_voice_session(db, sid, T0 + 8)
    db.set_trace_callback(None)
    assert statements and [s for s in statements if "mcs_" in s] == []
    assert held(db) == rows
    assert all("mcs_removed" not in e for (e,) in db.execute("SELECT effects FROM deletion_log"))


def test_nothing_to_do_is_one_read_and_a_file_without_the_tables_is_left_alone(individual, tmp_path):
    db, _ = individual
    seqs = teach(db, epochs=("desk",))
    assert lineage.purge_orphans(db) == {} and lineage.replay(db) == {}
    statements = traced(db)
    assert lineage.readings_forgotten(db, [(seqs[("desk", PARTNER)][0], "desk", "word", PARTNER)]) == {}
    db.set_trace_callback(None)
    # whether the tables exist, whether they hold a row: Wave 1's two, then Wave 4's (lane 4-C0) one and four
    assert len(statements) == 7
    with closing(sqlite3.connect(tmp_path / "bare.sqlite")) as bare:
        assert not lineage.present(bare)
        assert lineage.purge_orphans(bare) == {} and lineage.readings_forgotten(bare, [(1, "e", "word", "r")]) == {}


def test_readings_forgotten_tests_only_what_was_removed(individual):
    db, _ = individual
    made, seqs = world(db)
    one = seqs[("desk", PARTNER)][2]
    with store.write(db):     # reference readings are no scope; a camera reading still held takes nothing
        assert lineage.readings_forgotten(db, [(seqs[("desk", "ref-1")][0], "desk", "reference", "ref-1"),
                                               (seqs[("desk", CAMERA)][0], "desk", "camera", CAMERA)]) == {}
    assert held(db) == set(made.values())
    with store.write(db):
        db.execute("DELETE FROM evidence WHERE seq=?", (one,))
        # not a learning reading (the caller says): nothing; a learning reading: every row of desk and every match
        # (the row naming the reading goes either way)
        assert lineage.readings_forgotten(db, [(one, "desk", "word", PARTNER)], learning=()) == {
            "mcs_predictions": 1, "mcs_refs": 2}
        assert lineage.readings_forgotten(db, [(one, "desk", "word", PARTNER)]) == {"mcs_predictions": 3,
                                                                                     "mcs_refs": 4}
    assert held(db) == {made["lab/" + CAMERA], made["lab/" + PARTNER]}
    with store.write(db):     # a whole scope gone: its rows; a whole epoch gone: its rows and those naming it
        gone = db.execute("SELECT seq, epoch, channel, root FROM evidence WHERE epoch='desk'").fetchall()
        db.execute("DELETE FROM evidence WHERE epoch='desk'")
        question_ids = [i for (i,) in db.execute("SELECT id FROM pending WHERE epoch='desk'")]
        db.execute("DELETE FROM pending WHERE epoch='desk'")
        lineage.readings_forgotten(db, gone, questions=question_ids)
    assert held(db) == {made["lab/" + CAMERA], made["lab/" + PARTNER]}


def _no_scan_of_mcs(db, statements):
    """The query plans of the MCS statements among `statements`: none may scan an MCS table or a journal (but the
    probe for any row at all, which stops at the first)."""
    scans = []
    for sql in statements:
        if "mcs_" not in sql or sql.lstrip().startswith("--") or sql == "SELECT 1 FROM mcs_predictions LIMIT 1":
            continue
        for row in db.execute("EXPLAIN QUERY PLAN " + sql):
            if re.match(r"SCAN (mcs_predictions|mcs_refs|evidence|evidence_consolidated)\b", row[3]) or \
                    re.match(r"SCAN (p|r|e|c)\b", row[3]) or re.search(r"\(owner_kind=\?\)$", row[3]):
                # (a search by owner_kind alone reads every reference: as slow as a scan)
                scans.append((sql[:120], row[3]))
    return scans


def test_no_forget_and_no_sweep_scans_the_mcs_tables_or_the_journal(individual):
    """ARCHITECTURE 3.3 at the size the ledger may reach: a forget of one event, of a partner, of an epoch and the
    sweep's expiry look at MCS rows only through their indexes, whatever the number of rows and readings."""
    db, _ = individual
    made, seqs = world(db)
    salt = store.birth(db)["instance_id"]
    held_seqs = sorted(seq for many in seqs.values() for seq in many)
    with store.write(db):       # 3,000 more predictions of other scopes, each naming a reading
        for n in range(3000):
            pid = contracts.PREDICTION_ID_PREFIX + f"{n:032x}"
            scope = lineage._digest(salt, "desk", "word", f"other-{n}")
            db.execute("INSERT INTO mcs_predictions(id,family,target_kind,target_ref,scope_digest,epoch_digest,"
                       "issued_at,issued_state_version,distribution,mechanism,mechanism_version,settlement_rule,status)"
                       " VALUES(?,'change.alarm','question','1',?,?,?,1,'{\"p\":0.5}','beliefs.detect_change','v1',"
                       "'owner_answer','open')", (pid, scope, lineage.digest(db, "desk"), T0))
            db.execute("INSERT INTO mcs_refs VALUES('prediction',?,'reading',?)", (pid, str(held_seqs[n % 36])))
    db.execute("ANALYZE")
    statements = traced(db)
    event = db.execute("SELECT id FROM evidence WHERE seq=?", (seqs[("desk", CAMERA)][0],)).fetchone()[0]
    governance.forget_evidence(db, event, T0 + 100)
    governance.forget_partner(db, PARTNER, T0 + 101)
    governance.forget_epoch(db, "lab", T0 + 102)
    governance.sweep(db, T0 + 8 * DAY)
    db.set_trace_callback(None)
    assert [s for s in statements if "mcs_predictions" in s]          # the forgets did reach the MCS rows
    assert _no_scan_of_mcs(db, statements) == []
    assert held(db) == set()        # desk lost a reading at the first forget, lab with its own forget


def test_the_scan_check_catches_a_full_purge(individual):
    db, _ = individual
    world(db)
    statements = traced(db)
    with store.write(db):
        lineage.purge_orphans(db)
    db.set_trace_callback(None)
    assert _no_scan_of_mcs(db, statements)


def test_an_epoch_forgotten_and_its_name_used_again_keeps_no_row_of_the_old_one(individual, tmp_path):
    db, path = individual
    made, _ = world(db)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 50)
    governance.forget_epoch(db, "lab", T0 + 60)
    with pytest.raises(NotFound):
        governance.forget_epoch(db, "nowhere", T0 + 61)
    n = 0
    for channel, root in (("camera", CAMERA), ("word", PARTNER)):          # the name taught again: a new epoch
        n += 1
        evidence.observe(db, {"id": f"again-{n}", "epoch": "lab", "channel": channel, "action": 0, "bit": 0,
                              "root": root}, T0 + 70 + n)
    assert {made["lab/" + CAMERA], made["lab/" + PARTNER], made["lab<-desk"]} & held(db) == set()
    with restored(db, archive, tmp_path / "restored.sqlite", T0 + 100) as copy:
        assert {made["lab/" + CAMERA], made["lab/" + PARTNER], made["lab<-desk"]} & held(copy) == set()


def _support(db, seqs, made, what):
    """Take away one thing a prediction of world() rests on, outside every forget (as a file damaged by hand, or a
    store a later wave adds, could), so the purge alone must notice it."""
    if what == "scope":                     # desk's partner keeps its events, but none is a learning reading
        db.execute("UPDATE evidence SET consent='memory_only' WHERE epoch='desk' AND root=?", (PARTNER,))
    elif what == "epoch":                   # every reading of lab is memory-only: the epoch holds no learning reading
        db.execute("UPDATE evidence SET consent='memory_only' WHERE epoch='lab'")
    elif what == "target":                  # the question a prediction is about is gone (not named as a reference)
        pid = made["desk/" + CAMERA]
        target = db.execute("SELECT target_ref FROM mcs_predictions WHERE id=?", (pid,)).fetchone()[0]
        db.execute("DELETE FROM mcs_refs WHERE owner_id=? AND ref_kind='question' AND ref_id=?", (pid, target))
        db.execute("DELETE FROM pending WHERE id=?", (int(target),))
    elif what == "question":                # a question a prediction names besides its own
        pid = made["desk/" + CAMERA]
        other = question(db, "desk", "camera:" + CAMERA)
        db.execute("INSERT INTO mcs_refs VALUES('prediction',?,'question',?)", (pid, str(other)))
        db.execute("DELETE FROM pending WHERE id=?", (other,))
    elif what == "reading":
        db.execute("DELETE FROM evidence WHERE seq=?", (seqs[("desk", PARTNER)][2],))
    elif what == "named epoch":             # the epoch an epoch match names holds no learning reading
        db.execute("UPDATE evidence SET consent='memory_only' WHERE epoch='desk'")


SUPPORT = {"scope": {"desk/" + PARTNER, "desk/partner@reading"}, "epoch": {"lab/" + CAMERA, "lab/" + PARTNER,
                                                                         "lab<-desk"},
           "target": {"desk/" + CAMERA}, "question": {"desk/" + CAMERA}, "reading": {"desk/partner@reading"},
           "named epoch": {"desk/" + CAMERA, "desk/" + PARTNER, "desk/partner@reading", "lab<-desk"}}


@pytest.mark.parametrize("what", sorted(SUPPORT))
def test_each_thing_a_row_rests_on_taken_alone_takes_the_row(individual, what):
    db, _ = individual
    made, seqs = world(db)
    with store.write(db):
        _support(db, seqs, made, what)
        assert lineage.purge_orphans(db)["mcs_predictions"] == len(SUPPORT[what])
    assert held(db) == set(made.values()) - {made[name] for name in SUPPORT[what]}


def test_a_file_this_process_cannot_write_is_not_checkpointed(tmp_path, monkeypatch):
    """A read-only file older than the first MCS migration: no archive is written (the migration then fails as it
    always did for a file that cannot be written)."""
    import os
    from neuroscifi.instance import schema
    path = tmp_path / "old.sqlite"
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:schema.MCS_FIRST_VERSION - 1])
        m.setattr(schema, "SCHEMA_VERSION", schema.MCS_FIRST_VERSION - 1)
        m.setattr(store, "SCHEMA_VERSION", schema.MCS_FIRST_VERSION - 1)
        db = store.create(path, T0)
        teach(db, epochs=("desk",), rounds=1)
        db.close()
    os.chmod(path, 0o444)
    with pytest.raises(WritesPaused, match="cannot be upgraded .* because its file .* cannot be written"):
        store.open_existing(path)
    assert not checkpoints.default_dir(path).exists() or list(checkpoints.default_dir(path).iterdir()) == []


OLD_FORGET = '''import sys
from neuroscifi.instance import governance, store
db = store.connect(sys.argv[1])
governance.forget_partner(db, sys.argv[2], float(sys.argv[3]))
db.close()
'''


@pytest.mark.parametrize("next_step", ["sweep", "forget"])
def test_a_forget_by_older_software_still_running_is_caught_up_by_the_next_sweep_or_forget(individual, tmp_path,
                                                                                          next_step):
    """A process of the software before MCS that kept running across the upgrade (MIGRATIONS.md section 2 says to stop
    every service first) forgets a partner on the upgraded file: its forget does not know the MCS tables. The new
    software's next sweep, even one that expires nothing, or its next forget of anything, removes what that forget
    left unsupported, and says so."""
    db, path = individual
    made, seqs = world(db)
    where = tmp_path / "before"
    where.mkdir()
    src = _before.extract(where)
    (where / "old_forget.py").write_text(OLD_FORGET)
    _before.run(src, where, where / "old_forget.py", path, PARTNER, T0 + 100)
    gone = set(made.values())                    # the partner's readings left both epochs: every row goes
    assert gone <= held(db)                                  # the older software's forget did not reach them
    before = store.state_version(db)
    if next_step == "sweep":
        out = governance.sweep(db, T0 + 101)
        assert out["expired"] == 0 and out["mcs_removed"]["mcs_predictions"] == len(gone)
    else:
        event = db.execute("SELECT id FROM evidence WHERE seq=?", (seqs[("desk", CAMERA)][0],)).fetchone()[0]
        out = governance.forget_evidence(db, event, T0 + 101)
        assert out["effects"]["mcs_removed"]["mcs_predictions"] == len(gone)
    assert held(db) == set(made.values()) - gone
    assert traces(db, digests_of(db, ("desk", "word", PARTNER), ("lab", "word", PARTNER))) == []
    version = store.state_version(db)
    assert version > before
    assert governance.sweep(db, T0 + 102).get("mcs_removed") is None     # caught up once, then one read again
    assert store.state_version(db) == version


def test_the_sweeps_result_and_its_log_row_agree_on_the_mcs_rows_removed(individual):
    db, _ = individual
    made, _ = world(db)
    refs = db.execute("SELECT count(*) FROM mcs_refs").fetchone()[0]
    store.set_config(db, {"consolidation": False}, T0 + 60)
    out = governance.sweep(db, T0 + 8 * DAY)
    logged = json.loads(db.execute("SELECT effects FROM deletion_log WHERE target_kind='sweep' ORDER BY id DESC "
                                   "LIMIT 1").fetchone()[0])
    assert out["mcs_removed"] == logged["mcs_removed"] == {"mcs_predictions": len(made), "mcs_refs": refs}


def test_a_restored_copy_is_caught_up_and_its_next_forget_tests_only_what_it_removed(individual, tmp_path):
    db, path = individual
    made, seqs = world(db)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 50)
    governance.forget_epoch(db, "lab", T0 + 60)
    checkpoints.restore(db, archive["id"], tmp_path / "r.sqlite", T0 + 70)
    with closing(store.connect(tmp_path / "r.sqlite")) as copy:
        assert held(copy) == held(db) and held(db)
        assert not governance._mcs_missed(copy)          # the replay tested every row: nothing left to catch up
        statements = traced(copy)
        event = copy.execute("SELECT id FROM evidence WHERE seq=?", (seqs[("desk", CAMERA)][0],)).fetchone()[0]
        governance.forget_evidence(copy, event, T0 + 80)
        copy.set_trace_callback(None)
        assert _no_scan_of_mcs(copy, statements) == []


def test_a_scope_held_only_by_copied_samples_keeps_its_rows(individual):
    """Readings with a sample id (copies of one sample) are learning readings too: a scope left only those still
    holds a learning reading, and the full test keeps its rows. (A forget of the plain reading takes both rows: a
    reading left the epoch.)"""
    db, _ = individual
    evidence.start_epoch(db, "desk", T0)
    for n in range(4):
        evidence.observe(db, {"id": f"s{n}", "epoch": "desk", "channel": "word", "action": 0, "bit": 0,
                              "root": PARTNER, "sample_id": f"sample-{n}"}, T0 + n)
    plain = evidence.observe(db, {"id": "plain", "epoch": "desk", "channel": "word", "action": 0, "bit": 0,
                                  "root": PARTNER}, T0 + 10)["seq"]
    kept = predict(db, "desk", "word", PARTNER)
    gone = predict(db, "desk", "word", PARTNER, readings=(plain,))
    with store.write(db):
        db.execute("DELETE FROM evidence WHERE seq=?", (plain,))
        assert lineage.scope_live(db, "desk", "word", PARTNER)
        lineage.purge_orphans(db)
    assert held(db) == {kept} and gone not in held(db)
    governance.forget_evidence(db, "s0", T0 + 20)
    assert held(db) == set()


def test_a_question_of_another_epoch_takes_the_rows_that_name_it(individual):
    """A forgotten epoch's questions go with it, and with them every row about one or naming one, whichever epoch
    the row is of."""
    db, _ = individual
    teach(db)
    lab_question = question(db, "lab", "epoch:desk")
    about = predict(db, "desk", "camera", CAMERA)
    db.execute("UPDATE pending SET epoch='lab' WHERE id=(SELECT CAST(target_ref AS INTEGER) FROM mcs_predictions "
               "WHERE id=?)", (about,))                          # its own question is lab's (named as its target only)
    db.execute("DELETE FROM mcs_refs WHERE owner_id=? AND ref_kind='question'", (about,))
    naming = predict(db, "desk", "word", PARTNER)
    db.execute("INSERT INTO mcs_refs VALUES('prediction',?,'question',?)", (naming, str(lab_question)))
    kept = predict(db, "desk", "word", PARTNER)
    governance.forget_epoch(db, "lab", T0 + 100)
    assert held(db) == {kept}


# ---- a targeted forget against the full test, on random individuals --------------------------------------------

def _copy(db, path):
    with closing(sqlite3.connect(path)) as out:
        db.backup(out)
    return store.connect(path)


def _random_individual(rng, path):
    """Four epochs (e3 holds nothing, e2 memory-only readings), cameras and partners of which some are never
    taught, readings of which half are consolidated, questions in every epoch, and MCS rows naming all of it:
    empty epochs, empty scopes, readings, questions, and digests that name nothing."""
    db = store.create(path, T0)
    epochs = ["e0", "e1", "e2", "e3"]
    for e in epochs:
        evidence.start_epoch(db, e, T0)
    roots = [("camera", "c0"), ("camera", "c1"), ("word", "p0"), ("word", "p1"), ("word", "p2")]
    for n in range(rng.randrange(20, 60)):
        e = rng.choice(epochs[:3])
        channel, root = rng.choice(roots[:4])
        evidence.observe(db, {"id": f"r{n}", "epoch": e, "channel": channel, "action": 0, "bit": rng.randrange(2),
                              "root": root, "consent": "memory_only" if e == "e2" else "learn"},
                         T0 + n if rng.random() < 0.5 else T0 + 30 * DAY + n)
    governance.sweep(db, T0 + 8 * DAY)          # the early half becomes consolidated readings
    questions = {e: question(db, e, "x") for e in epochs}
    seqs = [s for (s,) in db.execute("SELECT seq FROM evidence UNION SELECT seq FROM evidence_consolidated")]
    salt = store.birth(db)["instance_id"]
    for n in range(rng.randrange(10, 40)):
        pid = contracts.PREDICTION_ID_PREFIX + f"{rng.getrandbits(128):032x}"
        e = rng.choice(epochs)
        kind = rng.choice(("scope", "scope", "epoch", "debris"))
        if kind == "scope":
            channel, root = rng.choice(roots)
            scope, family = lineage._digest(salt, e, channel, root), "change.alarm"
        else:
            scope, family = None, "epoch.match"
        epoch = lineage._digest(salt, e, None, None) if kind != "debris" else f"{rng.getrandbits(64):016x}"
        db.execute("INSERT INTO mcs_predictions(id,family,target_kind,target_ref,scope_digest,epoch_digest,issued_at,"
                   "issued_state_version,distribution,mechanism,mechanism_version,settlement_rule,status) "
                   "VALUES(?,?,'question',?,?,?,?,1,'{\"p\":0.5}','beliefs.detect_change','v1','owner_answer','open')",
                   (pid, family, str(questions[rng.choice(epochs)]), scope, epoch, T0))
        if seqs and rng.random() < 0.4:
            db.execute("INSERT INTO mcs_refs VALUES('prediction',?,'reading',?)", (pid, str(rng.choice(seqs))))
        if rng.random() < 0.4:
            db.execute("INSERT INTO mcs_refs VALUES('prediction',?,'epoch',?)",
                       (pid, lineage._digest(salt, rng.choice(epochs), None, None)))
    return db, epochs, roots


def _forget(rng, db, epochs, roots, now):
    """One random forget; returns (what it names: digests and ids no row may name after it, its call)."""
    salt = store.birth(db)["instance_id"]
    kind = rng.choice(("event", "reading", "partner", "camera", "epoch", "sweep"))
    if kind == "event":
        ids = [i for (i,) in db.execute("SELECT id FROM evidence")] or ["none"]
        target = rng.choice(ids)
        seq = db.execute("SELECT seq FROM evidence WHERE id=?", (target,)).fetchone()
        return {"readings": {str(seq[0])} if seq else set()}, lambda d: governance.forget_evidence(d, target, now)
    if kind == "reading":
        held_seqs = [s for (s,) in db.execute("SELECT seq FROM evidence_consolidated")] or [1]
        target = rng.choice(held_seqs)
        return {"readings": {str(target)}}, lambda d: governance.forget_consolidated(d, target, now)
    if kind in ("partner", "camera"):
        channel = "word" if kind == "partner" else "camera"
        root = rng.choice([r for c, r in roots if c == channel])
        scopes = {lineage._digest(salt, e, channel, root) for e in epochs}
        forget = governance.forget_partner if kind == "partner" else governance.forget_camera
        return {"scopes": scopes}, lambda d: forget(d, root, now)
    if kind == "epoch":
        e = rng.choice(epochs)
        asked = {str(q) for (q,) in db.execute("SELECT id FROM pending WHERE epoch=?", (e,))}
        return {"epochs": {lineage._digest(salt, e, None, None)}, "questions": asked}, \
            lambda d: governance.forget_epoch(d, e, now)
    consolidation = rng.random() < 0.5
    store.set_config(db, {"consolidation": consolidation}, now)
    return {}, lambda d: (store.set_config(d, {"consolidation": consolidation}, now),
                          governance.sweep(d, now + 60 * DAY))


def _naming(db, named):
    """The rows that still name what a forget named."""
    rows = set()
    for d in named.get("epochs", ()):
        rows |= {i for (i,) in db.execute("SELECT id FROM mcs_predictions WHERE epoch_digest=?", (d,))}
        rows |= {i for (i,) in db.execute("SELECT owner_id FROM mcs_refs WHERE ref_kind='epoch' AND ref_id=?", (d,))}
    for d in named.get("scopes", ()):
        rows |= {i for (i,) in db.execute("SELECT id FROM mcs_predictions WHERE scope_digest=?", (d,))}
    for s in named.get("readings", ()):
        rows |= {i for (i,) in db.execute("SELECT owner_id FROM mcs_refs WHERE ref_kind='reading' AND ref_id=?", (s,))}
    for q in named.get("questions", ()):
        rows |= {i for (i,) in db.execute("SELECT id FROM mcs_predictions WHERE target_ref=?", (q,))}
        rows |= {i for (i,) in db.execute("SELECT owner_id FROM mcs_refs WHERE ref_kind='question' AND ref_id=?",
                                          (q,))}
    return rows


def _learning(db):
    """{epoch: the seqs of its learning readings} (journal events with consent 'learn', consolidated readings)."""
    out = {}
    for e, seq in db.execute("SELECT epoch, seq FROM evidence WHERE consent='learn' UNION "
                             "SELECT epoch, seq FROM evidence_consolidated"):
        out.setdefault(e, set()).add(seq)
    return out


def _resting_on(db, epochs):
    """The rows a reading leaving one of `epochs` must take (lineage's docstring), by a plain reading of the tables:
    rows of those epochs or naming one, and every epoch match when any epoch lost one."""
    if not epochs:
        return set()
    digests = {lineage.digest(db, e) for e in epochs}
    rows = {i for i, d in db.execute("SELECT id, epoch_digest FROM mcs_predictions") if d in digests}
    rows |= {i for i, d in db.execute("SELECT owner_id, ref_id FROM mcs_refs WHERE ref_kind='epoch'") if d in digests}
    return rows | {i for (i,) in db.execute("SELECT id FROM mcs_predictions WHERE family='epoch.match'")}


@pytest.mark.parametrize("seed", range(8))
def test_a_targeted_forget_removes_what_the_full_test_removes_of_what_it_forgot(tmp_path, monkeypatch, seed):
    """After each random forget: no row names what it forgot (even an epoch, a camera or a partner that held no
    reading); no row survives whose epoch, or an epoch it names, lost a learning reading (and no epoch match, when any
    did); everything else the forget removed the full test (purge_orphans, run instead of the targeted test on a copy
    of the file before the forget) removes too; and whatever the full test removes that it left was already
    unsupported before it (rows naming nothing that exists, which no forget is about)."""
    import random
    rng = random.Random(seed)
    db, epochs, roots = _random_individual(rng, tmp_path / "live.sqlite")
    try:
        for step in range(8):
            now = T0 + 100 * DAY + step * 10
            before = _copy(db, tmp_path / f"b{step}.sqlite")
            unsupported = held(before)
            with store.write(before):
                lineage.purge_orphans(before)
            unsupported -= held(before)
            before.close()
            named, act = _forget(rng, db, epochs, roots, now)
            full = _copy(db, tmp_path / f"f{step}.sqlite")
            had, learning = held(db), _learning(db)
            act(db)
            after = _learning(db)
            lost = {e for e, seqs in learning.items() if seqs - after.get(e, set())}
            lost |= {e for e in epochs if lineage.digest(db, e) in named.get("epochs", ())}
            explained = _resting_on(full, lost)             # of the rows held before the forget
            with monkeypatch.context() as m:
                m.setattr(lineage, "readings_forgotten", lambda d, readings, lost=None, lost_linked=(), **kw: lineage.purge_orphans(
                    d, lost=lost or (), linked=lost_linked))
                act(full)
            live, kept = held(db), held(full)
            full.close()
            assert live <= had and live & explained == set(), (seed, step)
            assert kept - live <= explained, (seed, step)
            assert live - kept <= unsupported, (seed, step)
            assert _naming(db, named) == set(), (seed, step, named)
    finally:
        db.close()


@pytest.mark.parametrize("holds", ["nothing", "a memory-only event"])
def test_forgetting_an_epoch_that_holds_no_reading_takes_the_rows_naming_it(individual, holds):
    """The reviewer's case (rv_1a2/bin/emptyepoch.py): an epoch match in desk naming garage, which holds no learning
    reading; forget_epoch(garage) removes it, though no reading goes with the forget."""
    db, _ = individual
    teach(db, epochs=("desk",))
    evidence.start_epoch(db, "garage", T0)
    if holds != "nothing":
        evidence.observe(db, {"id": "g0", "epoch": "garage", "channel": "word", "action": 0, "bit": 0, "root": "ana",
                              "consent": "memory_only"}, T0 + 9)
    naming = predict(db, "desk", epochs=("garage",))
    kept = predict(db, "desk", "camera", CAMERA)
    out = governance.forget_epoch(db, "garage", T0 + 100)
    assert out["effects"]["mcs_removed"]["mcs_predictions"] == 1
    assert held(db) == {kept} and naming not in held(db)
    assert traces(db, {lineage.digest(db, "garage")}) == []


@pytest.mark.parametrize("kind, holds", [(k, h) for k in ("partner", "camera") for h in ("nothing", "memory-only")])
def test_forgetting_a_root_that_holds_no_reading_takes_the_rows_of_its_scopes(individual, kind, holds):
    db, _ = individual
    teach(db, epochs=("desk", "lab"))
    channel = "word" if kind == "partner" else "camera"
    if holds != "nothing":
        evidence.observe(db, {"id": "m0", "epoch": "lab", "channel": channel, "action": 0, "bit": 0, "root": "ghost",
                              "consent": "memory_only"}, T0 + 9)
    gone = {predict(db, e, channel, "ghost") for e in ("desk", "lab")}
    kept = predict(db, "desk", channel, PARTNER if kind == "partner" else CAMERA)
    forget = governance.forget_partner if kind == "partner" else governance.forget_camera
    out = forget(db, "ghost", T0 + 100)
    assert out["effects"]["mcs_removed"]["mcs_predictions"] == 2
    assert held(db) == {kept} and not gone & held(db)
    assert traces(db, digests_of(db, ("desk", channel, "ghost"), ("lab", channel, "ghost"))) == []
