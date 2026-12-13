"""learning/record.py, the one writer of the learning tables: ids, typed references, the compare-and-set moves of
gaps, candidates, hypotheses, experiments and learning policies, adoption and rollback with their ledger rows (the
harness owner only with the harness's marker), at most one active candidate, the settlement of traces and scopes,
the storage caps of spec 15.12 (prune), and the executive's `learned-v1` before any candidate exists."""
import json
import re
import sqlite3

import pytest

from learning_testkit import DAY, T0, count, decide, eligible, gap, individual, question, state, teach, trace
from neuroscifi.instance import executive, schema, store
from neuroscifi.instance.errors import Conflict, NotFound, ValidationError
from neuroscifi.learning import config, record


@pytest.fixture
def db(tmp_path):
    db, _ = individual(tmp_path)
    teach(db)
    yield db
    db.close()


def test_ids_are_a_prefix_and_32_random_hex_characters():
    made = {record.new_id(kind) for kind in schema.LEARNING_ID_PREFIXES for _ in range(20)}
    assert len(made) == 20 * len(schema.LEARNING_ID_PREFIXES)
    assert all(re.fullmatch(r"l[tghecp]_[0-9a-f]{32}", i) for i in made)
    with pytest.raises(ValidationError):
        record.new_id("scope")


def test_a_reference_is_one_of_the_fixed_kinds_and_names_what_is_held(db):
    did, pid = decide(db), question(db)
    gid = gap(db, [("decision", did), ("pending", pid)])
    with pytest.raises(ValidationError):
        record.add_ref(db, gid, "evidence", 1)
    with pytest.raises(ValidationError):
        record.add_ref(db, gid, "decision", 1.5)
    with pytest.raises(Exception, match="names only what this individual holds"):
        record.add_ref(db, gid, "decision", 999)
    assert set(db.execute("SELECT kind, ref FROM learning_refs")) == {("decision", str(did)), ("pending", str(pid))}


def test_a_gap_moves_by_compare_and_set_along_its_table(db):
    gid = gap(db, [("decision", decide(db))])
    record.move_gap(db, gid, "open", "investigating", T0 + 210, next_word="replay", next_values=[3, 0.5])
    with pytest.raises(Conflict, match="is investigating, not open"):
        record.move_gap(db, gid, "open", "no_change", T0 + 220)
    with pytest.raises(ValidationError, match="does not move from investigating to adopted"):
        record.move_gap(db, gid, "investigating", "adopted", T0 + 220)
    with pytest.raises(ValidationError, match="by a forget only"):
        record.move_gap(db, gid, "investigating", "invalidated", T0 + 220)
    with pytest.raises(NotFound):
        record.move_gap(db, "lg_" + "0" * 32, "open", "closed", T0)
    record.move_gap(db, gid, "investigating", "candidate", T0 + 230)
    assert db.execute("SELECT status, next_word, next_values, updated_at FROM learning_gaps").fetchone() == \
        ("candidate", "replay", "[3,0.5]", T0 + 230)
    for old, new in schema.LEARNING_GAP_TRANSITIONS:          # the table: no move from invalidated, none to itself
        assert old != "invalidated" and old != new


def test_a_candidate_is_adopted_and_rolled_back_with_one_ledger_row_each(db):
    gid = gap(db, [("decision", decide(db))])
    record.move_gap(db, gid, "open", "investigating", T0 + 210)
    record.move_gap(db, gid, "investigating", "candidate", T0 + 220)
    record.move_gap(db, gid, "candidate", "eligible", T0 + 230)
    first = eligible(db, gid)
    second = eligible(db, gid, now=T0 + 310, destination="semantic")
    version = store.state_version(db)
    assert record.activate(db, first, T0 + 400) == {"active": first, "superseded": None}
    assert state(db, "learning_gaps", gid) == "adopted" and store.state_version(db) == version + 1
    assert record.activate(db, second, T0 + 410) == {"active": second, "superseded": first}
    assert (state(db, "learning_candidates", first), record.active(db)) == ("superseded", second)
    with pytest.raises(Conflict, match="active already"):
        record.activate(db, second, T0 + 415)
    assert record.rollback(db, second, T0 + 420) == {"rolled_back": second, "closed": []}
    assert record.active(db) is None
    with pytest.raises(Conflict):
        record.rollback(db, second, T0 + 430)
    rows = db.execute("SELECT capability, level, change, decision, decided_by, created_at, evidence "
                      "FROM improvement_ledger ORDER BY id").fetchall()
    assert [r[:6] for r in rows] == [
        (record.LEDGER_CAPABILITY, 3, f"candidate {first} (procedural): adopted by you", "retain", "owner", T0 + 400),
        (record.LEDGER_CAPABILITY, 2, f"candidate {second} (semantic): adopted by you", "retain", "owner", T0 + 410),
        (record.LEDGER_CAPABILITY, 2, f"candidate {second} (semantic): rolled back", "revert", "owner", T0 + 420)]
    assert json.loads(rows[0][6]) == {"candidate": first, "gap": gid, "test": {"gain": 0.2}}
    assert record.activate(db, first, T0 + 440)["active"] == first           # a superseded one can come back


def test_only_the_harness_marker_writes_the_harness_owner(db):
    cid = eligible(db, gap(db, [("decision", decide(db))]))
    with pytest.raises(ValidationError):
        record.activate(db, cid, T0 + 400, harness="harness_owner")
    record.activate(db, cid, T0 + 400, harness=record.HARNESS_OWNER)
    record.rollback(db, cid, T0 + 410, harness=record.HARNESS_OWNER)
    assert db.execute("SELECT decided_by, change FROM improvement_ledger").fetchall() == [
        ("harness_owner", f"candidate {cid} (procedural): adopted by you (a harness world's simulated owner)"),
        ("harness_owner", f"candidate {cid} (procedural): rolled back (a harness world's simulated owner)")]
    assert db.execute("SELECT decided_by FROM learning_candidates").fetchone()[0] == "harness_owner"


def test_an_adapter_is_adopted_by_the_harness_only(db):
    """The owner's adoption refuses an adapter with a plain sentence; a harness world's simulated owner adopts it,
    and the ledger says so at level 4 (a change of weights)."""
    cid = eligible(db, gap(db, [("decision", decide(db))]), destination="adapter")
    with pytest.raises(Conflict, match="an adapter candidate is tried in the practice harness only"):
        record.activate(db, cid, T0 + 400)
    assert record.active(db) is None and count(db, "improvement_ledger") == 0
    with pytest.raises(sqlite3.IntegrityError):                       # nor straight through SQL
        db.execute("UPDATE learning_candidates SET state='active', decided_by='owner', decided_at=? WHERE id=?",
                   (T0 + 400, cid))
    record.activate(db, cid, T0 + 410, harness=record.HARNESS_OWNER)
    assert db.execute("SELECT level, decision, decided_by FROM improvement_ledger").fetchall() == \
        [(4, "retain", "harness_owner")]


def test_what_is_not_eligible_or_changes_no_response_is_never_adopted(db):
    gid = gap(db, [("decision", decide(db))])
    proposed = record.propose(db, gid, destination="procedural", payload={}, now=T0 + 300)
    with pytest.raises(Conflict):
        record.activate(db, proposed, T0 + 400)
    rejected = record.propose(db, gid, destination="procedural", payload={}, now=T0 + 300)
    record.judge(db, rejected, training={}, divergence=0, test={}, rule_word="abstained", now=T0 + 301,
                 reconsider={"settled": 40})
    assert state(db, "learning_candidates", rejected) == "rejected"
    with pytest.raises(Conflict):
        record.activate(db, rejected, T0 + 400)
    for destination in ("episodic", "none"):
        cid = eligible(db, gid, destination=destination)
        with pytest.raises(Conflict, match="not adopted by this version"):
            record.activate(db, cid, T0 + 400)
    assert record.active(db) is None and count(db, "improvement_ledger") == 0
    with pytest.raises(Conflict):                                    # its test is written once
        record.judge(db, rejected, training={}, divergence=0, test={}, rule_word="eligible", now=T0 + 500)


def test_a_child_candidates_lineage_is_its_parents_gaps_and_its_own(db):
    first, second = gap(db, [("decision", decide(db))]), gap(db, [("decision", decide(db))], cause="tool_failure")
    parent = eligible(db, first)
    child = record.propose(db, second, destination="procedural", payload={}, now=T0 + 400, parent_id=parent)
    grandchild = record.propose(db, second, destination="procedural", payload={}, now=T0 + 410, parent_id=child)
    rows = dict((r[0], (r[1], json.loads(r[2]))) for r in db.execute(
        "SELECT id, generation, lineage FROM learning_candidates"))
    assert rows[parent] == (0, [first])
    assert rows[child] == (1, sorted([first, second]))
    assert rows[grandchild] == (2, sorted([first, second]))


def test_hypotheses_experiments_and_policies_move_along_their_tables(db):
    gid = gap(db, [("decision", decide(db))])
    hid = record.add_hypothesis(db, gid, label="reference_late", prior=0.4, predictions={"replay": 0.2},
                                refutation={"replay": 0.0}, now=T0 + 300)
    record.move_hypothesis(db, hid, "open", "held", T0 + 310, posterior=0.7)
    with pytest.raises(ValidationError):
        record.move_hypothesis(db, hid, "held", "open", T0 + 320)
    eid = record.add_experiment(db, gid, kind="local_rl", execution="test_time_rl", design={"seed": 1},
                                verifier="verify-v1", budget={"decisions": 100}, now=T0 + 300)
    record.start_experiment(db, eid, T0 + 301)
    with pytest.raises(Conflict):
        record.start_experiment(db, eid, T0 + 302)
    record.finish_experiment(db, eid, cost={"decisions": 80}, result={"gain": 0.1}, result_word="no_difference",
                             now=T0 + 310)
    assert db.execute("SELECT state, result_word, finished_at FROM learning_experiments").fetchone() == \
        ("done", "no_difference", T0 + 310)
    root = record.add_policy(db, parameters=[0.5] * 8, origin="fixed", now=T0, prediction={"gain": 0},
                             rejection={"gain": -1})
    with pytest.raises(Exception, match="prediction is recorded before its trial"):
        record.try_policy(db, record.add_policy(db, parameters=[1], origin="bandit", now=T0), trial={"gain": 0},
                          passed=True, now=T0 + 1)
    edit = record.add_policy(db, parameters=[0.6] * 8, origin="evolved", now=T0 + 1, parent_id=root,
                             prediction={"gain": 0.05}, rejection={"gain": 0})
    record.try_policy(db, root, trial={"gain": 0}, passed=True, now=T0 + 2)
    record.move_policy(db, root, "eligible", "active", T0 + 3, decided_by="owner")
    record.try_policy(db, edit, trial={"gain": 0.06}, passed=True, now=T0 + 4)
    record.move_policy(db, edit, "eligible", "active", T0 + 5, decided_by="trial")
    assert (state(db, "learning_policies", root), state(db, "learning_policies", edit)) == ("retired", "active")
    with pytest.raises(ValidationError):
        record.move_policy(db, root, "retired", "active", T0 + 6, decided_by="someone")
    record.move_policy(db, root, "retired", "active", T0 + 6, decided_by="owner")      # the owner's revert
    assert (state(db, "learning_policies", root), state(db, "learning_policies", edit)) == ("active", "retired")


def test_a_trace_is_settled_once_and_an_acts_scope_by_its_own_words(db):
    did = decide(db)
    asked = trace(db, did, action="ask")
    with pytest.raises(ValidationError):
        record.settle_trace(db, asked, outcome="confirmed", source="window", settled_at=T0 + 200, elapsed=100,
                            references_requested=0, questions_asked=1)
    record.settle_trace(db, asked, outcome="confirmed", source="owner", settled_at=T0 + 200, elapsed=100,
                        references_requested=0, questions_asked=1)
    with pytest.raises(Conflict, match="settled already"):
        record.settle_trace(db, asked, outcome="void", source="owner", settled_at=T0 + 300, elapsed=200,
                            references_requested=0, questions_asked=1)
    acted = trace(db, decide(db, now=T0 + 110), scopes=[{"scope_digest": "a" * 16, "scope_kind": "mechanism",
                                                         "root_digest": None, "stratum": "d.mechanism", "probability": 0.9,
                                                         "held": 1}])
    record.close_trace(db, acted, settled_at=T0 + 200, elapsed=90, references_requested=1, questions_asked=0)
    with pytest.raises(ValidationError):
        record.settle_scope(db, acted, "a" * 16, outcome="right", at=T0 + 200)
    record.settle_scope(db, acted, "a" * 16, outcome="unrefuted", at=T0 + 200)
    record.settle_scope(db, acted, "a" * 16, outcome="wrong", at=T0 + 250)
    with pytest.raises(Conflict):
        record.settle_scope(db, acted, "a" * 16, outcome="wrong", at=T0 + 260)
    deferred = trace(db, decide(db, now=T0 + 120), action="defer")
    with pytest.raises(Exception):
        record.settle_trace(db, deferred, outcome="unanswered", source="window", settled_at=T0 + 200, elapsed=80,
                            references_requested=0, questions_asked=0)


def test_a_use_names_its_decision_its_trace_and_the_rules_own_action(db):
    did = decide(db)
    tid = trace(db, did)
    cid = eligible(db, gap(db, [("trace", tid)]))
    record.record_use(db, decision_id=did, candidate_id=cid, trace_id=tid, rules_action="defer", taken_action="act",
                      at=T0 + 100)
    with pytest.raises(Exception):
        record.record_use(db, decision_id=did, candidate_id=cid, trace_id=tid, rules_action="defer",
                          taken_action="act", at=T0 + 100)
    with pytest.raises(Exception, match="never rewritten"):
        db.execute("UPDATE learning_uses SET taken_action='ask'")


# ---- the caps (spec 15.12) ------------------------------------------------------------------------------------------

def _small(**over):
    return dict(config.LearningConfig().caps) | {"traces": 3, "gaps": 2, "experiments": 2, "candidates": 2,
                                                 "uses": 2, "policies": 2} | over


def test_prune_keeps_traces_an_open_gap_rests_on_and_removes_the_rest_beyond_the_caps(db):
    did = decide(db)
    traces = [trace(db, did, issued_at=T0 + i) for i in range(6)]
    gid = gap(db, [("trace", traces[0])])
    out = record.prune(db, T0 + 10, _small())
    assert out["traces"] == 3
    assert {r[0] for r in db.execute("SELECT id FROM learning_traces")} == {traces[0], *traces[4:]}
    late = T0 + (config.CAPS["trace_days"][0] + 1) * DAY
    assert record.prune(db, late, _small())["traces"] == 2                      # past the retention window
    assert {r[0] for r in db.execute("SELECT id FROM learning_traces")} == {traces[0]}
    record.move_gap(db, gid, "open", "closed", late)
    assert record.prune(db, late + 1, _small())["traces"] == 1 and count(db, "learning_traces") == 0


def test_prune_reduces_settled_gaps_and_drops_designs_payloads_and_failed_predictions(db):
    gaps = [gap(db, [("decision", decide(db))], cause=c) for c in schema.LEARNING_CAUSES[:4]]
    for gid in gaps[:3]:
        record.add_hypothesis(db, gid, label="readings_too_noisy", prior=0.5, predictions={}, refutation={}, now=T0 + 300)
        record.add_experiment(db, gid, kind="replay", execution="search", design={"seed": 1}, verifier="verify-v1",
                              budget={}, now=T0 + 300)
        record.move_gap(db, gid, "open", "closed", T0 + 310 + gaps.index(gid))
    rejected = record.propose(db, gaps[3], destination="procedural", payload={"threshold": 1}, now=T0 + 300)
    record.judge(db, rejected, training={}, divergence=0, test={"gain": -1}, rule_word="rejected", now=T0 + 301)
    failed = record.add_policy(db, parameters=[1], origin="bandit", now=T0, prediction={"gain": 1},
                               rejection={"gain": 0})
    record.try_policy(db, failed, trial={"gain": -1}, passed=False, now=T0 + 1)
    out = record.prune(db, T0 + 400, _small())
    assert out["gaps_reduced"] == 2 and out["designs_dropped"] == 1 and out["policy_predictions_dropped"] == 1
    reduced = {r[0] for r in db.execute("SELECT id FROM learning_gaps WHERE reduced=1")}
    assert reduced == set(gaps[:2])
    assert db.execute("SELECT count(*) FROM learning_refs WHERE gap_id IN (?,?)", gaps[:2]).fetchone()[0] == 0
    assert {r[0] for r in db.execute("SELECT gap_id FROM learning_hypotheses")} == {gaps[2]}
    assert db.execute("SELECT design FROM learning_experiments").fetchall() == [(None,)]
    assert db.execute("SELECT parameters, trial, prediction FROM learning_policies").fetchone() == \
        ("[1]", '{"gain":-1}', None)
    assert db.execute("SELECT payload FROM learning_candidates").fetchone()[0] is not None
    later = T0 + 301 + (config.CAPS["rejected_payload_days"][0] + 1) * DAY
    assert record.prune(db, later, _small())["payloads_dropped"] == 1
    assert db.execute("SELECT payload, test FROM learning_candidates").fetchone() == (None, '{"gain":-1}')
    with pytest.raises(Exception, match="reduced to its summary stays so"):
        db.execute("UPDATE learning_gaps SET reduced=0 WHERE id=?", (gaps[0],))


def test_prune_removes_the_oldest_uses_candidates_policies_and_experiments_beyond_their_caps(db):
    gid = gap(db, [("decision", decide(db))])
    cid = eligible(db, gid)
    for i in range(4):
        did = decide(db, now=T0 + 400 + i)
        record.record_use(db, decision_id=did, candidate_id=cid, trace_id=trace(db, did, issued_at=T0 + 400 + i),
                          rules_action="defer", taken_action="act", at=T0 + 400 + i)
    rejected = []
    for i in range(3):
        c = record.propose(db, gid, destination="procedural", payload={}, now=T0 + 500 + i)
        record.judge(db, c, training={}, divergence=0, test={}, rule_word="rejected", now=T0 + 500 + i)
        rejected.append(c)
    policies = [record.add_policy(db, parameters=[i], origin="bandit", now=T0 + i, prediction={"gain": 1},
                                  rejection={"gain": 0}) for i in range(3)]
    for p in policies:
        record.try_policy(db, p, trial={"gain": 0}, passed=False, now=T0 + 10)
    record.move_gap(db, gid, "open", "closed", T0 + 600)
    for i in range(3):
        eid = record.add_experiment(db, gid, kind="test", execution="search", design={}, verifier="verify-v1", budget={},
                                    now=T0 + 600 + i)
        record.start_experiment(db, eid, T0 + 601 + i)
        record.finish_experiment(db, eid, cost={}, result={}, result_word="not_run", now=T0 + 602 + i)
    out = record.prune(db, T0 + 700, _small(traces=100, gaps=100))
    assert (out["uses"], out["candidates"], out["policies"], out["experiments"]) == (2, 2, 1, 1)
    assert count(db, "learning_uses") == 2 and count(db, "learning_candidates") == 2
    assert {r[0] for r in db.execute("SELECT id FROM learning_candidates")} == {cid, rejected[2]}
    assert count(db, "learning_policies") == 2 and count(db, "learning_experiments") == 2


def test_prune_reads_the_saved_caps_and_does_nothing_on_an_empty_record(db):
    assert not any(record.prune(db, T0).values())
    config.save(db, config.LearningConfig(caps=_small(traces=1)), T0, by="owner:cli")
    did = decide(db)
    for i in range(3):
        trace(db, did, issued_at=T0 + i)
    assert record.prune(db, T0 + 10)["traces"] == 2


# ---- the executive's learned-v1, before any candidate exists ---------------------------------------------------------

def test_learned_v1_decides_by_rules_v1_and_says_no_candidate_is_active(db):
    plain = executive.decide(db, "desk", T0 + 100)
    store.set_config(db, {"executive_rule": "learned-v1"}, T0 + 101)
    chosen = executive.decide(db, "desk", T0 + 100)
    assert chosen["rule"] == "learned-v1"
    assert chosen["rule_error"] == "learned-v1: no candidate is active; decided by rules-v1"
    assert {k: v for k, v in chosen.items() if k not in ("rule", "rule_error", "reason")} == \
        {k: v for k, v in plain.items() if k != "reason"}
    executive.decide(db, "desk", T0 + 102, record=True)
    reason = db.execute("SELECT reason FROM decisions ORDER BY id DESC LIMIT 1").fetchone()[0]
    assert reason.endswith("[learned-v1: no candidate is active; decided by rules-v1]")
