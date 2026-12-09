"""What a forget does to the learning record (schema 28; forget_rules: learning_*), live and in a restored copy: a
forgotten epoch takes its decisions' traces, uses and references and invalidates the gaps resting on them; a
forgotten camera or partner takes the scope rows of its root and the gaps standing on it lose their scope; an
invalidated gap invalidates every candidate of its lineage, the active one included, which leaves none active; a
restore keeps only the learning rows the live file holds, in the state the live file holds them."""
from contextlib import closing
import sqlite3

from learning_testkit import (CAMERA, DAY, EPOCH, PARTNER, T0, count, decide, eligible, gap, individual, question,
                              scope, state, teach, trace)
from neuroscifi.instance import checkpoints, governance, store
from neuroscifi.learning import record


def restored(db, path, tmp_path, archive, now):
    target = tmp_path / "restored.sqlite"
    checkpoints.restore(db, archive["id"], target, now)
    return closing(store.connect(target))


def test_an_epoch_forget_takes_its_traces_and_invalidates_their_gaps_live_and_restored(tmp_path):
    db, path = individual(tmp_path)
    teach(db)
    teach(db, "kitchen", start=T0 + 10)
    gone, kept = decide(db), decide(db, "kitchen", T0 + 101)
    lost = trace(db, gone, scopes=[scope(db, "camera", CAMERA)])
    stays = trace(db, kept, scopes=[scope(db, "camera", CAMERA, epoch="kitchen")])
    on_trace, on_decision, elsewhere = gap(db, [("trace", lost)]), gap(db, [("decision", gone)], cause="tool_failure"), \
        gap(db, [("trace", stays)], cause="mistaken_belief")
    cid = eligible(db, on_trace)
    record.record_use(db, decision_id=gone, candidate_id=cid, trace_id=lost, rules_action="defer",
                      taken_action="act", at=T0 + 100)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 400)

    governance.forget_epoch(db, EPOCH, T0 + 500)
    _after_epoch(db, lost, stays, on_trace, on_decision, elsewhere, cid)
    with restored(db, path, tmp_path, archive, T0 + 600) as copy:
        _after_epoch(copy, lost, stays, on_trace, on_decision, elsewhere, cid)


def _after_epoch(db, lost, stays, on_trace, on_decision, elsewhere, cid):
    traces = {r[0] for r in db.execute("SELECT id FROM learning_traces")}
    assert traces == {stays}
    assert db.execute("SELECT count(*) FROM learning_trace_scopes WHERE trace_id=?", (lost,)).fetchone()[0] == 0
    assert count(db, "learning_uses") == 0
    assert {r[0] for r in db.execute("SELECT gap_id FROM learning_refs")} == {elsewhere}
    assert (state(db, "learning_gaps", on_trace), state(db, "learning_gaps", on_decision),
            state(db, "learning_gaps", elsewhere)) == ("invalidated", "invalidated", "open")
    assert state(db, "learning_candidates", cid) == "invalidated"


def test_a_partner_forget_takes_its_scopes_and_clears_its_gaps_live_and_restored(tmp_path):
    """`ana` is a partner only: forgetting it leaves no root (forgotten_roots). `bo` is a partner and a camera:
    forgetting the partner leaves the camera (forgotten_scopes, kind partner), so its camera scope stays."""
    db, path = individual(tmp_path)
    teach(db)
    teach(db, "hall", start=T0 + 20, camera="bo", partner="bo")
    tid = trace(db, decide(db), scopes=[scope(db, "word", PARTNER), scope(db, "camera", CAMERA)])
    shared = trace(db, decide(db, "hall", T0 + 101), scopes=[scope(db, "word", "bo", epoch="hall"),
                                                            scope(db, "camera", "bo", epoch="hall")])
    on_scope = gap(db, scope={k: v for k, v in scope(db, "word", PARTNER).items() if k in
                              ("scope_digest", "scope_kind", "root_digest")})
    on_trace = gap(db, [("trace", tid)], cause="mistaken_belief")
    camera_gap = gap(db, [("trace", shared)], cause="retrieval_failure",
                     scope={k: v for k, v in scope(db, "camera", "bo", epoch="hall").items()
                            if k in ("scope_digest", "scope_kind", "root_digest")})
    active = eligible(db, on_scope)
    record.activate(db, active, T0 + 350)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 400)

    assert governance.forget_partner(db, PARTNER, T0 + 500)["status"] == "forgotten"
    assert governance.forget_partner(db, "bo", T0 + 510)["status"] == "forgotten"
    _after_partner(db, tid, shared, on_scope, on_trace, camera_gap, active)
    with restored(db, path, tmp_path, archive, T0 + 600) as copy:
        _after_partner(copy, tid, shared, on_scope, on_trace, camera_gap, active)


def _after_partner(db, tid, shared, on_scope, on_trace, camera_gap, active):
    kinds = {(t, k) for t, k in db.execute("SELECT trace_id, scope_kind FROM learning_trace_scopes")}
    assert kinds == {(tid, "camera"), (shared, "camera")}
    assert state(db, "learning_gaps", on_scope) == state(db, "learning_gaps", on_trace) == "invalidated"
    assert state(db, "learning_gaps", camera_gap) == "invalidated"            # it rests on the trace of `bo`'s word
    cleared = db.execute("SELECT scope_digest, scope_kind, root_digest FROM learning_gaps WHERE id=?",
                         (on_scope,)).fetchone()
    assert cleared == (None, None, None)
    assert db.execute("SELECT root_digest FROM learning_gaps WHERE id=?", (camera_gap,)).fetchone()[0] is not None
    assert state(db, "learning_candidates", active) == "invalidated"
    assert record.active(db) is None
    digests = {governance.root_digest(store.birth(db)["instance_id"], r) for r in (PARTNER, "bo")}
    held = {r[0] for r in db.execute("SELECT root_digest FROM learning_trace_scopes WHERE scope_kind='word' "
                                     "UNION SELECT root_digest FROM learning_gaps WHERE scope_kind='word'")}
    assert not held & digests


def test_a_camera_forgotten_by_name_takes_its_scopes_live_and_restored(tmp_path):
    db, path = individual(tmp_path)
    teach(db)
    tid = trace(db, decide(db), scopes=[scope(db, "word", PARTNER), scope(db, "camera", CAMERA)])
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 400)
    assert governance.forget_camera(db, CAMERA, T0 + 500)["status"] == "forgotten"
    assert {k for (k,) in db.execute("SELECT scope_kind FROM learning_trace_scopes WHERE trace_id=?",
                                     (tid,))} == {"word"}
    with restored(db, path, tmp_path, archive, T0 + 600) as copy:
        assert {k for (k,) in copy.execute("SELECT scope_kind FROM learning_trace_scopes WHERE trace_id=?",
                                           (tid,))} == {"word"}


def test_a_root_taught_again_after_its_forget_keeps_what_was_learned_since(tmp_path):
    db, _ = individual(tmp_path)
    teach(db)
    governance.forget_partner(db, PARTNER, T0 + 200)
    teach(db, "again", start=T0 + 300)
    tid = trace(db, decide(db, "again", T0 + 400), scopes=[scope(db, "word", PARTNER, epoch="again")],
                issued_at=T0 + 400)
    governance.forget_camera(db, CAMERA, T0 + 500)                      # another root's forget fires the triggers
    assert count(db, "learning_trace_scopes") == 1
    with store.write(db):                                               # the first forget's record, met again
        db.execute("INSERT OR IGNORE INTO forgotten_roots(digest,kind,forgotten_at) SELECT digest,kind,forgotten_at "
                   "FROM forgotten_roots")
    assert db.execute("SELECT trace_id FROM learning_trace_scopes").fetchall() == [(tid,)]


def test_an_invalidated_gap_leaves_no_active_candidate_in_its_lineage(tmp_path):
    """The gap of a parent is in its child's lineage: invalidating it invalidates both, the active child included;
    a candidate of another lineage stays, and nothing is active until the owner adopts again."""
    db, _ = individual(tmp_path)
    teach(db)
    first, second, other = (gap(db, [("decision", decide(db))], cause=c)
                            for c in ("poor_decision", "missing_information", "tool_failure"))
    parent = eligible(db, first)
    child = eligible(db, second, parent_id=parent, now=T0 + 320)
    elsewhere = eligible(db, other, now=T0 + 330)
    assert record.activate(db, child, T0 + 400) == {"active": child, "superseded": None}
    assert record.invalidate_for_forget(db, [first], T0 + 500) == 1
    assert [state(db, "learning_candidates", c) for c in (parent, child, elsewhere)] == \
        ["invalidated", "invalidated", "eligible"]
    assert record.active(db) is None
    assert state(db, "learning_gaps", second) == "open"
    ledger = db.execute("SELECT decision, decided_by FROM improvement_ledger WHERE capability=?",
                        (record.LEDGER_CAPABILITY,)).fetchall()
    assert ledger == [("retain", "owner")]          # the forget writes no ledger row: the change simply ends


def test_a_forgotten_question_or_change_invalidates_the_gaps_that_named_it(tmp_path):
    db, _ = individual(tmp_path)
    teach(db)
    asked = question(db)
    with store.write(db):
        change = db.execute("INSERT INTO changepoints(epoch,scope,since_seq,created_at,confirmed) "
                            "VALUES(?,'camera:cam-a',3,?,1)", (EPOCH, T0 + 120)).lastrowid
    on_question, on_change = gap(db, [("pending", asked)]), gap(db, [("changepoint", change)], cause="tool_failure")
    with store.write(db):
        db.execute("DELETE FROM pending WHERE id=?", (asked,))
    assert (state(db, "learning_gaps", on_question), state(db, "learning_gaps", on_change)) == ("invalidated", "open")
    with store.write(db):
        db.execute("DELETE FROM changepoints WHERE id=?", (change,))
    assert state(db, "learning_gaps", on_change) == "invalidated" and count(db, "learning_refs") == 0


def test_a_reference_to_a_record_that_is_gone_is_pruned(tmp_path):
    """A derived record (here a sleep cycle) that goes does not invalidate the gap; prune removes the reference."""
    db, _ = individual(tmp_path)
    teach(db)
    cycle = "slc_" + "1" * 32
    with store.write(db):
        db.execute("INSERT INTO sleep_cycles(id,opened_at,window_start,window_end,trigger,state,intensity,budget,"
                   "closed_at,close_reason) VALUES(?,?,?,?,'manual','completed','standard','{}',?,'work_done')",
                   (cycle, T0, T0, T0 + 3600, T0 + 60))
    gid = gap(db, [("sleep_cycle", cycle), ("decision", decide(db))])
    assert record.prune(db, T0 + 300)["refs_orphaned"] == 0
    with store.write(db):
        db.execute("DELETE FROM sleep_cycles WHERE id=?", (cycle,))
    assert record.prune(db, T0 + 400)["refs_orphaned"] == 1
    assert [k for (k,) in db.execute("SELECT kind FROM learning_refs WHERE gap_id=?", (gid,))] == ["decision"]
    assert state(db, "learning_gaps", gid) == "open"


def test_a_restore_keeps_only_the_learning_rows_the_live_file_holds(tmp_path):
    """Rows pruned since the archive was taken stay gone; a candidate the owner rolled back since stays rolled back
    (the live file's state, and the owner's revert carried into the copy's ledger)."""
    db, path = individual(tmp_path)
    teach(db)
    old = trace(db, decide(db), issued_at=T0 + 100)
    gid = gap(db, [("decision", decide(db, now=T0 + 150))])
    cid = eligible(db, gid)
    record.activate(db, cid, T0 + 350)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 400)
    caps = dict(record.config.load(db).config.caps)
    assert record.prune(db, T0 + 100 + (caps["trace_days"] + 1) * DAY)["traces"] == 1
    record.rollback(db, cid, T0 + 500)
    with restored(db, path, tmp_path, archive, T0 + 600) as copy:
        assert copy.execute("SELECT 1 FROM learning_traces WHERE id=?", (old,)).fetchone() is None
        assert state(copy, "learning_candidates", cid) == "rolled_back" and record.active(copy) is None
        assert copy.execute("SELECT decision, decided_by FROM improvement_ledger WHERE capability=? ORDER BY id DESC "
                            "LIMIT 1", (record.LEDGER_CAPABILITY,)).fetchone() == ("revert", "owner")


def test_a_restore_from_a_file_with_no_learning_rows_adds_none(tmp_path):
    db, path = individual(tmp_path)
    teach(db)
    decide(db)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 400)
    with restored(db, path, tmp_path, archive, T0 + 600) as copy:
        assert all(count(copy, t) == 0 for t in ("learning_traces", "learning_gaps", "learning_candidates"))
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("SELECT count(*) FROM learning_traces").fetchone()[0] == 0
