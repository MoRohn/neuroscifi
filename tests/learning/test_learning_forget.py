"""What a forget does to the learning record (schema 28; forget_rules: learning_*), live and in a restored copy: a
forgotten epoch takes its decisions' traces, uses and references and invalidates the gaps resting on them; a
forgotten camera or partner takes the scope rows of its root and the gaps standing on it lose their scope; an
invalidated gap invalidates every candidate of its lineage, the active one included, which leaves none active; a
restore keeps only the learning rows the live file holds, in the state the live file holds them."""
from contextlib import closing
import json
import sqlite3

from learning_testkit import (CAMERA, DAY, EPOCH, PARTNER, T0, count, decide, eligible, gap, individual, question,
                              scope, state, teach, trace)
import pytest

from neuroscifi.instance import checkpoints, governance, store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.learning import record
from neuroscifi.mcs import lineage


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


FIGURES = {"rates": [1.8, 1.1], "noises": [0.11, 0.17], "weights": [0.0, 1.2, 0.0, 1.1, 0.0, 0.5, 0.0, 5.0]}


def _figured(db, gid):
    """A search's design and a night's cursor holding each camera root's rate and noise and the weights table (spec
    20.2), as a night at practice `own` writes them."""
    eid = record.add_experiment(db, gid, kind="search", execution="search", verifier="verify-v1",
                                design={"seed": 3, "worlds": 2, "noise": 0.1, "warmup_days": [4.0]} | FIGURES,
                                budget={"decisions": 100}, now=T0 + 300)
    record.start_experiment(db, eid, T0 + 301)
    record.finish_experiment(db, eid, cost={"decisions": 10, "updates": 0}, now=T0 + 302, result_word="not_run",
                             result={"reserve": 40, "seed": 3, "frames": [[3, -1]]} | FIGURES)
    return eid


def _stripped(db, eid):
    design, result = (json.loads(t) for t in db.execute("SELECT design, result FROM learning_experiments WHERE id=?",
                                                        (eid,)).fetchone())
    assert design == {"seed": 3, "worlds": 2, "noise": 0.1, "warmup_days": [4.0]}
    assert result == {"reserve": 40, "seed": 3, "missing": ["camera"]}        # the search does not go on from it


@pytest.mark.parametrize("what", ["camera", "partner", "epoch"])
def test_a_forget_strips_each_camera_s_rate_noise_and_weights_from_designs_live_and_restored(tmp_path, what):
    """RECURSIVE R4-B review: a camera, partner or epoch forget leaves no camera's own rate or error behind: every
    stored design and night cursor loses its rates, noises and the weights table (and a cursor's frames; it is marked
    missing `camera`, so its search does not go on); the next night draws them afresh from what remains."""
    db, path = individual(tmp_path)
    teach(db)
    teach(db, "kitchen", start=T0 + 10)
    decide(db)                                                      # a decision of the epoch an epoch forget takes
    elsewhere = gap(db, [("decision", decide(db, "kitchen", T0 + 101))])
    eid = _figured(db, elsewhere)
    with pytest.raises(sqlite3.IntegrityError):                    # otherwise a design is only ever dropped
        db.execute("UPDATE learning_experiments SET design = json_remove(design, '$.rates') WHERE id=?", (eid,))
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 400)
    if what == "camera":
        governance.forget_camera(db, CAMERA, T0 + 500)
    elif what == "partner":
        governance.forget_partner(db, PARTNER, T0 + 500)
    else:
        governance.forget_epoch(db, EPOCH, T0 + 500)
    _stripped(db, eid)
    with restored(db, path, tmp_path, archive, T0 + 600) as copy:
        _stripped(copy, eid)


def _references(db, epoch, inverted, at):
    from neuroscifi.instance import evidence

    for i, root in enumerate(("ref-1", "ref-2", "ref-3", "ref-4", "ref-5")):
        for k in range(3):
            evidence.observe(db, {"id": f"{epoch}-{root}-{k}", "epoch": epoch, "channel": "reference", "action": 0,
                                  "bit": int(root in inverted), "root": root}, at + 10 * i + k)


def test_a_forgotten_epoch_s_consolidated_reference_readings_no_longer_feed_the_figures_live_and_restored(tmp_path):
    """RECURSIVE R4-B reference figures: estimate.world reads consolidated readings too; an epoch's forget deletes
    its consolidated readings (governance.drop_epoch_rows, tombstoned `epoch_forgotten`), so they no longer feed
    reference_flip or reference_rate, live and in a restored copy (the restore replays the forget). A partner's or a
    camera's forget takes its own channel's readings (word, camera) and leaves the reference readings."""
    from neuroscifi.learning import estimate

    db, path = individual(tmp_path)
    teach(db)
    teach(db, "kitchen", start=T0 + 10)
    _references(db, EPOCH, ("ref-2",), T0 + 20)
    _references(db, "kitchen", (), T0 + 100)
    decide(db)
    decide(db, "kitchen", T0 + 101)
    assert governance.sweep(db, T0 + 20 * DAY)["consolidated"] > 0
    assert db.execute("SELECT count(*) FROM evidence WHERE channel='reference'").fetchone()[0] == 0
    both = estimate.world(db)
    assert both["reference_flip"] == pytest.approx(1 / 10)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 20 * DAY + 1)
    governance.forget_partner(db, PARTNER, T0 + 20 * DAY + 2)
    assert estimate.world(db)["reference_flip"] == pytest.approx(1 / 10)
    governance.forget_epoch(db, EPOCH, T0 + 20 * DAY + 3)
    assert db.execute("SELECT count(*) FROM evidence_consolidated WHERE epoch=?", (EPOCH,)).fetchone()[0] == 0
    left = estimate.world(db)
    assert left["reference_flip"] == 0.0 and left["reference_rate"] < both["reference_rate"]
    with restored(db, path, tmp_path, archive, T0 + 21 * DAY) as copy:
        again = estimate.world(copy)
        assert (again["reference_flip"], again["reference_rate"]) == (0.0, left["reference_rate"])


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
    on_scope = gap(db, [("decision", decide(db, now=T0 + 102))],
                   scope={k: v for k, v in scope(db, "word", PARTNER).items() if k in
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
    for gid in (on_scope, camera_gap):              # every gap a forget invalidates loses its scope
        assert db.execute("SELECT scope_digest, scope_kind, root_digest FROM learning_gaps WHERE id=?",
                          (gid,)).fetchone() == (None, None, None)
    assert state(db, "learning_candidates", active) == "invalidated"
    assert record.active(db) is None
    assert db.execute("SELECT decision, decided_by, created_at FROM improvement_ledger WHERE capability=? "
                      "ORDER BY id DESC LIMIT 1", (record.LEDGER_CAPABILITY,)).fetchone() == \
        ("revert", "forget", T0 + 500)              # the forget's own time, not the host's clock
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


def test_a_camera_forget_takes_its_labels_and_invalidates_its_evidence_gap_live_and_restored(tmp_path):
    """Spec 19.2 and 19.4: a camera scope labelled suspect supports an evidence gap; the camera's forget takes the
    scope row with its label and invalidates the gap; the partner's label stays; a restored copy holds the same."""
    db, path = individual(tmp_path)
    teach(db)
    tid = trace(db, decide(db), scopes=[scope(db, "word", PARTNER), scope(db, "camera", CAMERA)])
    for kind, root, label in (("camera", CAMERA, "suspect"), ("word", PARTNER, "unsuspected")):
        record.label_scope(db, tid, scope(db, kind, root)["scope_digest"], label, T0 + 300)
    gid = gap(db, [("trace", tid)], cause="change_building")
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 400)
    assert governance.forget_camera(db, CAMERA, T0 + 500)["status"] == "forgotten"
    assert db.execute("SELECT scope_kind, label FROM learning_trace_scopes WHERE trace_id=?",
                      (tid,)).fetchall() == [("word", "unsuspected")]
    assert state(db, "learning_gaps", gid) == "invalidated"
    with restored(db, path, tmp_path, archive, T0 + 600) as copy:
        assert copy.execute("SELECT scope_kind, label FROM learning_trace_scopes WHERE trace_id=?",
                            (tid,)).fetchall() == [("word", "unsuspected")]
        assert copy.execute("SELECT status FROM learning_gaps WHERE id=?", (gid,)).fetchone() == ("invalidated",)


def test_a_forgotten_change_clears_the_judgement_that_names_it_live_and_restored(tmp_path):
    """A scope judged against a confirmed change (spec 18, judged_change and judgement): the change's forget clears
    both, by trigger; a scope cannot name a change this individual does not hold; a camera forget takes the camera's
    changes and its scope rows, and a restored copy holds no judgement naming a change it lacks."""
    db, path = individual(tmp_path)
    teach(db)
    tid = trace(db, decide(db), scopes=[scope(db, "word", PARTNER), scope(db, "camera", CAMERA)])
    camera, word = scope(db, "camera", CAMERA)["scope_digest"], scope(db, "word", PARTNER)["scope_digest"]
    with store.write(db):
        changes = [db.execute("INSERT INTO changepoints(epoch,scope,since_seq,created_at,confirmed) VALUES(?,?,3,?,1)",
                              (EPOCH, name, T0 + 120)).lastrowid for name in (f"camera:{CAMERA}", f"partner:{PARTNER}",
                                                                              f"camera:{CAMERA}")]
    record.judge_scope(db, tid, camera, changes[0], "held_new_relation")
    record.judge_scope(db, tid, word, changes[1], None)
    with pytest.raises(sqlite3.IntegrityError, match="names only what this individual holds"):
        db.execute("UPDATE learning_trace_scopes SET judged_change=? WHERE trace_id=?", (changes[2] + 9, tid))
    with pytest.raises(ValidationError):
        record.judge_scope(db, tid, camera, changes[0], "ana")
    with store.write(db):
        db.execute("DELETE FROM changepoints WHERE id=?", (changes[1],))
    assert db.execute("SELECT judged_change, judgement FROM learning_trace_scopes WHERE scope_digest=?",
                      (word,)).fetchone() == (None, None)
    record.judge_scope(db, tid, camera, changes[2], "too_few_readings")
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 400)
    assert governance.forget_camera(db, CAMERA, T0 + 500)["status"] == "forgotten"
    assert db.execute("SELECT count(*) FROM learning_trace_scopes WHERE judged_change IS NOT NULL").fetchone() == (0,)
    with restored(db, path, tmp_path, archive, T0 + 600) as copy:
        assert copy.execute("SELECT count(*) FROM learning_trace_scopes s WHERE judged_change IS NOT NULL AND NOT "
                            "EXISTS (SELECT 1 FROM changepoints c WHERE c.id = s.judged_change)").fetchone() == (0,)
        assert copy.execute("SELECT count(*) FROM learning_trace_scopes WHERE scope_digest=?",
                            (camera,)).fetchone() == (0,)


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
    ledger = db.execute("SELECT level, decision, decided_by, created_at FROM improvement_ledger WHERE capability=? "
                        "ORDER BY id", (record.LEDGER_CAPABILITY,)).fetchall()
    assert ledger == [(3, "retain", "owner", T0 + 400), (3, "revert", "forget", T0 + 500)]   # none is in force


def test_an_epoch_forget_clears_the_scope_of_the_gaps_it_invalidates(tmp_path):
    """A gap with a scope, on a decision of the forgotten epoch: invalidated, and no digest of its scope stays."""
    db, _ = individual(tmp_path)
    teach(db)
    did = decide(db)
    tid = trace(db, did, scopes=[scope(db, "camera", CAMERA)])
    on_scope = gap(db, [("trace", tid)], scope={k: v for k, v in scope(db, "camera", CAMERA).items()
                                                if k in ("scope_digest", "scope_kind", "root_digest")})
    assert db.execute("SELECT root_digest FROM learning_gaps WHERE id=?", (on_scope,)).fetchone()[0] is not None
    governance.forget_epoch(db, EPOCH, T0 + 500)
    assert db.execute("SELECT status, scope_digest, scope_kind, root_digest FROM learning_gaps WHERE id=?",
                      (on_scope,)).fetchone() == ("invalidated", None, None, None)


def _scoped(db):
    """A trace scoring PARTNER's word and CAMERA, and a gap on each of the two scopes."""
    teach(db)
    tid = trace(db, decide(db), scopes=[scope(db, "word", PARTNER), scope(db, "camera", CAMERA)])
    on = {kind: gap(db, [("trace", tid)], cause=cause, scope={k: v for k, v in scope(db, kind, root).items()
                                                              if k in ("scope_digest", "scope_kind", "root_digest")})
          for kind, root, cause in (("word", PARTNER, "poor_decision"), ("camera", CAMERA, "tool_failure"))}
    return tid, on


def _cleared(db, gid):
    return db.execute("SELECT status, invalidated_at, scope_digest, root_digest FROM learning_gaps WHERE id=?",
                      (gid,)).fetchone()


def test_the_scope_forget_trigger_alone_takes_a_scope_at_the_forget_s_time(tmp_path):
    """A forgotten_scopes row, written straight through SQL, with nothing else of a forget: the word scope goes,
    its gap is invalidated at the row's own time and loses its scope; the camera stays."""
    db, _ = individual(tmp_path)
    tid, on = _scoped(db)
    with store.write(db):
        db.execute("INSERT INTO forgotten_scopes(digest,kind,forgotten_at) VALUES(?,'partner',?)",
                   (governance.root_digest(store.birth(db)["instance_id"], PARTNER), T0 + 777))
    assert [k for (k,) in db.execute("SELECT scope_kind FROM learning_trace_scopes WHERE trace_id=?", (tid,))] == \
        ["camera"]
    assert _cleared(db, on["word"]) == ("invalidated", T0 + 777, None, None)
    assert state(db, "learning_gaps", on["camera"]) == "invalidated"       # it rests on the same trace's word scope
    assert db.execute("SELECT count(*) FROM learning_trace_scopes WHERE scope_kind='camera'").fetchone()[0] == 1


def test_the_name_forget_trigger_alone_takes_a_scope_at_the_forget_s_time(tmp_path):
    """A deletion_log row of a forget by name, written straight through SQL, with nothing else of a forget: the
    camera's scope goes and its gap is invalidated at the row's own time, losing its scope."""
    db, _ = individual(tmp_path)
    tid, on = _scoped(db)
    digest = governance.root_digest(store.birth(db)["instance_id"], CAMERA)
    with store.write(db):
        db.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES('camera',?,?,'{}')",
                   (f"camera:#{digest}", T0 + 888))
    assert [k for (k,) in db.execute("SELECT scope_kind FROM learning_trace_scopes WHERE trace_id=?", (tid,))] == \
        ["word"]
    assert _cleared(db, on["camera"]) == ("invalidated", T0 + 888, None, None)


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


def test_a_reference_to_a_derived_record_goes_with_it(tmp_path):
    """A derived record that goes (an MCS prediction, a sleep step, a sleep cycle, its steps by cascade) takes the
    references naming it, by trigger, and leaves the gap as it was."""
    db, _ = individual(tmp_path)
    teach(db)
    cycle = "slc_" + "1" * 32
    prediction, asked = "mpr_" + "2" * 32, question(db)
    with store.write(db):
        db.execute("INSERT INTO sleep_cycles(id,opened_at,window_start,window_end,trigger,state,intensity,budget,"
                   "closed_at,close_reason) VALUES(?,?,?,?,'manual','completed','standard','{}',?,'work_done')",
                   (cycle, T0, T0, T0 + 3600, T0 + 60))
        for step in ("first", "second"):
            db.execute("INSERT INTO sleep_steps(cycle_id,phase,step,state,started_at,finished_at) "
                       "VALUES(?,'learn',?,'done',?,?)", (cycle, step, T0 + 1, T0 + 2))
        db.execute("INSERT INTO mcs_predictions(id,family,target_kind,target_ref,epoch_digest,issued_at,"
                   "issued_state_version,distribution,mechanism,mechanism_version,settlement_rule,status) "
                   "VALUES(?,'epoch.match','question',?,?,?,1,'{\"p\":0.6}','beliefs.detect_change','v1',"
                   "'owner_answer','open')", (prediction, str(asked), lineage.digest(db, EPOCH), T0))
    gid = gap(db, [("decision", decide(db)), ("sleep_cycle", cycle), ("sleep_step", f"{cycle}:learn:first"),
                   ("sleep_step", f"{cycle}:learn:second"), ("mcs_prediction", prediction)])

    def kinds():
        return sorted(k for (k,) in db.execute("SELECT kind FROM learning_refs WHERE gap_id=?", (gid,)))

    with store.write(db):
        db.execute("DELETE FROM mcs_predictions WHERE id=?", (prediction,))
    assert kinds() == ["decision", "sleep_cycle", "sleep_step", "sleep_step"]
    with store.write(db):
        db.execute("DELETE FROM sleep_steps WHERE cycle_id=? AND step='first'", (cycle,))
    assert kinds() == ["decision", "sleep_cycle", "sleep_step"]
    with store.write(db):
        db.execute("DELETE FROM sleep_cycles WHERE id=?", (cycle,))         # its last step goes by cascade
    assert kinds() == ["decision"]
    assert state(db, "learning_gaps", gid) == "open"


def test_a_gap_rests_on_something_a_forget_can_reach(tmp_path):
    """record.open_gap refuses a gap with no trace, decision, question or change point among its references."""
    db, _ = individual(tmp_path)
    teach(db)
    with pytest.raises(ValidationError, match="at least one trace, decision, question or change point"):
        gap(db, scope={k: v for k, v in scope(db, "camera", CAMERA).items()
                       if k in ("scope_digest", "scope_kind", "root_digest")})
    assert count(db, "learning_gaps") == 0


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
