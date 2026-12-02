"""M1's lifecycle, round 4 of lane 4-C: a hold delays a forward test's outcome and never changes it (the freeze); the
old terms passed to executive.wanted where the mechanism is already inactive when a revision is written; approve
refused past its 30 days and while the mechanism is not active; and the tests that kill the review's surviving
mutants (rv_4c_r3/mut)."""
from contextlib import closing
import dataclasses
import json
import random
import secrets
import sqlite3

import pytest

from neuroscifi.instance import executive, store
from neuroscifi.instance.errors import Conflict
from neuroscifi.mcs import contracts, lifecycle, lineage, plasticity
from neuroscifi.webcortex import strategies
from _ledger_world import T0
from test_identity_hook import _in_force, _sharp_partner_world
from test_lifecycle import CAP, approve_first, proposals, run_until, session, world
from test_lifecycle_r3 import copy_of, hold, snapshot

V = "V1"
DAY = 86_400.0
SUPPORTED, UNSUPPORTED = contracts.SUPPORTED, contracts.UNSUPPORTED


def one(db, pid):
    return next(p for p in proposals(db) if p["id"] == pid)


def advance(db, pid, now, table):
    with store.write(db):
        return lifecycle.advance(db, pid, now, table=table, variant_name=V)


# the three holds of Q1: the owner's pause (on the capability), the sentinel's reversal hold (on the scope) and its
# change-rate hold (on the capability)
HOLDS = {"owner": ("capability", "owner", "owner_pause"), "reversals": ("scope", "sentinel", "reversals"),
         "change_rate": ("capability", "sentinel", "change_rate")}


def put_hold(db, kind, scope, now):
    target, by, reason = HOLDS[kind]
    ident = contracts.HOLD_ID_PREFIX + secrets.token_hex(contracts.HOLD_ID_HEX // 2)
    with store.write(db):
        db.execute("INSERT INTO mcs_holds(id, target, capability, scope_digest, at, by, reason, cleared_at, cleared_by) "
                   "VALUES(?,?,?,?,?,?,?,NULL,NULL)",
                   (ident, target, CAP, scope if target == "scope" else None, now, by, reason))
    return ident


def clear_hold(db, ident, now):
    with store.write(db):
        db.execute("UPDATE mcs_holds SET cleared_at=?, cleared_by='owner' WHERE id=?", (now, ident))


# ---- item 1: a hold never changes the outcome of a forward test (Correction 48, Q1) ----------------------------------

def test_a_hold_delays_a_forward_test_s_outcome_and_never_changes_it_or_its_score(tmp_path):
    """2,000 random sequences of readings and passes, with suspicion, questions, the owner's pause and the sentinel's
    reversal and change-rate holds coming and going. A twin runs the same readings and passes with no hold. Each
    outcome equals the twin's and is written at the first pass not held at or after the pass where the twin wrote it
    (rv_4c_r3/me/p4_steer.py: a pause turned `unsupported` into `supported`); and (round 5, Q1) the F a `supported`
    proposal holds after the same passes, which the apply re-checks, and the apply's own verdict, equal the twin's."""
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    pid = proposals(db)[0]["id"]
    p = one(db, pid)
    scope = p["scope_digest"]
    base = plasticity.table(db, variant_name=V)
    rng = random.Random(4848)
    delayed = decided = applies = 0
    outcomes, kinds = set(), set()
    for _ in range(2000):
        runs = {}
        for name in ("held", "twin"):
            runs[name] = sqlite3.connect(":memory:", isolation_level=None)
            db.backup(runs[name])
            runs[name].execute("PRAGMA foreign_keys=ON")
        a, b = p["basis"]["last_a"], p["basis"]["last_b"]
        share = rng.choice((0.0, 0.05, 0.2, 0.35, 0.5))
        standing, held_at, now = {}, [], T0 + 2000.0
        got = {"held": None, "twin": None}
        for k in range(60):
            now += 1
            for _ in range(rng.randrange(0, 10)):
                a, b = (a + 1, b) if rng.random() < share else (a, b + 1)
            for kind in HOLDS:
                if rng.random() < 0.2:
                    if kind in standing:
                        clear_hold(runs["held"], standing.pop(kind), now)
                    else:
                        standing[kind] = put_hold(runs["held"], kind, scope, now)
            held_at.append(frozenset(standing))
            table = {**base, "scopes": {**base["scopes"], scope: dataclasses.replace(
                base["scopes"][scope], a=a, b=b, suspected=rng.random() < 0.15, open_question=rng.random() < 0.15)}}
            for name, run in runs.items():
                if one(run, pid)["state"] in ("experimenting", SUPPORTED):     # every pass, after the outcome too
                    state = advance(run, pid, now, table)
                    if got[name] is None and state != "experimenting":
                        got[name] = (k, state)
        if got["twin"] is None:
            assert got["held"] is None
        else:
            k_twin, outcome = got["twin"]
            due = next((i for i in range(k_twin, len(held_at)) if not held_at[i]), None)
            assert got["held"] == (None if due is None else (due, outcome))
            if due is not None:
                decided += 1
                delayed += due > k_twin
                kinds |= held_at[k_twin] if due > k_twin else set()
                outcomes.add(outcome)
                if outcome == SUPPORTED:      # the F the apply re-checks, and the apply's verdict, are the twin's
                    held, twin = one(runs["held"], pid)["basis"], one(runs["twin"], pid)["basis"]
                    assert (held["forward_score"], held["last_a"], held["last_b"], held.get("paused")) == (
                        twin["forward_score"], twin["last_a"], twin["last_b"], twin.get("paused"))
                    for ident in standing.values():
                        clear_hold(runs["held"], ident, now + 1)
                    verdicts = []
                    for run in runs.values():
                        lifecycle.decide(run, pid, "approve", now + 2, variant_name=V)
                        with store.write(run):
                            verdicts.append(lifecycle._apply(run, lifecycle._proposal(run, pid), now + 3, table))
                        verdicts[-1]["F"] = one(run, pid)["basis"]["forward_score"]
                    assert verdicts[0] == verdicts[1]
                    applies += 1
        for run in runs.values():
            run.close()
    assert decided > 1500 and delayed > 300 and outcomes == {SUPPORTED, UNSUPPORTED} and kinds == set(HOLDS)
    assert applies > 300


# ---- item 2: the old terms where the mechanism is already inactive when the revision is written (7.12 repair 1) -------

def tuned_desk(tmp_path, second):
    """The hook's world: a question asked only because e = 0.05 is in force for a partner (test_identity_hook); with
    `second`, a camera root of the same epoch tuned too. Plus a question the policy never wanted."""
    db, partner = _sharp_partner_world(tmp_path / "desk.sqlite")
    if second:
        (root,) = db.execute("SELECT root FROM evidence WHERE epoch='desk' AND channel='camera' LIMIT 1").fetchone()
        _in_force(db, "desk", "camera", root, 2)
    asked = executive.decide(db, "desk", T0 + 100, record=True)
    assert (asked["decision"], asked["scope"]) == ("test_reference", "mechanism") and asked["pending_id"]
    with store.write(db):
        stray = db.execute("INSERT INTO pending(epoch, kind, scope, question, created_at) VALUES('desk','ask',"
                           "'camera:nowhere','q?',?)", (T0 + 101,)).lastrowid
    return db, lineage.digest(db, "desk", "word", partner), asked["pending_id"], stray


ROUTES = {
    "setting_off": lambda db, scope, t: (store.set_config(db, {"mcs_plasticity": "off"}, t),
                                         lifecycle.stand_down(db, t, "setting_off", variant_name=V)),
    "shadow_then_step": lambda db, scope, t: (store.set_config(db, {"mcs_plasticity": "shadow"}, t),
                                              lifecycle.step(db, t, variant_name=V)),
    "revert": lambda db, scope, t: lifecycle.revert(db, CAP, t, reason=lifecycle.REVERT_CODES[0], variant_name=V),
    "crash_then_pending_resets": lambda db, scope, t: (
        strategies.record(db, capability=CAP, level=2, change="reverted", evidence={}, generalisation={},
                          regressions={}, cost={}, reproducibility={}, decision="revert", decided_by="owner", now=t),
        lifecycle.pending_resets(db, t, variant_name=V)),
    "rollback_in_the_window": lambda db, scope, t: (store.set_config(db, {"mcs_plasticity": "off"}, t),
                                                    lifecycle.rollback(db, scope, t, variant_name=V)),
}


@pytest.mark.parametrize("route,second", [(r, s) for r in sorted(ROUTES) for s in (False, True)
                                          if not (s and r == "rollback_in_the_window")])     # a rollback names one scope
def test_a_question_opened_under_a_profile_closes_by_model_change_when_the_setting_was_written_first(
        tmp_path, route, second):
    db, scope, asked, stray = tuned_desk(tmp_path, second)
    ROUTES[route](db, scope, T0 + 300)
    first = db.execute("SELECT revision, state FROM mcs_profiles WHERE rowid=(SELECT min(rowid) FROM mcs_profiles "
                       "WHERE state IN ('reset','rolled_back'))").fetchone()
    word = "reset" if first[1] == "reset" else "rolled back"
    got = dict(db.execute("SELECT id, resolution FROM pending WHERE id IN (?,?)", (asked, stray)).fetchall())
    assert got[asked] == f"closed by model change: noise profile revision {first[0]} {word} (reversible)"
    assert got[stray].startswith("resolved by evidence")
    if second:      # both scopes reset, each from the terms still in force at its own reset
        assert db.execute("SELECT count(*) FROM mcs_profiles WHERE state='reset'").fetchone() == (2,)


# ---- item 3: approve refused past its 30 days and while the mechanism is not active ----------------------------------

def shown(tmp_path):
    db, w = world(tmp_path)
    run_until(db, w, SUPPORTED)
    pid = next(p["id"] for p in proposals(db) if p["state"] == SUPPORTED)
    at = [h["at"] for h in one(db, pid)["history"] if h["state"] == SUPPORTED][-1]
    return db, w, pid, at


def test_approve_is_refused_from_exactly_thirty_days_after_the_showing_and_writes_nothing(tmp_path):
    db, w, pid, at = shown(tmp_path)
    with closing(copy_of(db, tmp_path / "in_time.sqlite")) as early:
        assert lifecycle.decide(early, pid, "approve", at + 30 * DAY - 0.001, variant_name=V)["state"] == "approved"
    before = snapshot(db)
    for when in (at + 30 * DAY, at + 38 * DAY):
        with pytest.raises(Conflict) as refused:
            lifecycle.decide(db, pid, "approve", when, variant_name=V)
        assert str(refused.value) == lifecycle.EXPIRED_UNDECIDED
        assert snapshot(db) == before
    hold(db, at + DAY)                      # a hold delays the writing of the expiry, not the owner's 30 days
    with pytest.raises(Conflict, match="not decided within 30 days"):
        lifecycle.decide(db, pid, "approve", at + 38 * DAY, variant_name=V)
    assert snapshot(db) == before and one(db, pid)["state"] == SUPPORTED
    # the sentence's truth (round 5, item 0): it still reads `supported` and is not said to have expired yet
    assert "has expired" not in lifecycle.EXPIRED_UNDECIDED and "can no longer be approved" in lifecycle.EXPIRED_UNDECIDED


@pytest.mark.parametrize("how", ["off", "shadow", "revert"])
def test_approve_is_refused_in_plain_words_while_the_mechanism_is_not_active(tmp_path, how):
    db, w, pid, at = shown(tmp_path)
    if how == "revert":
        strategies.record(db, capability=CAP, level=2, change="reverted", evidence={}, generalisation={},
                          regressions={}, cost={}, reproducibility={}, decision="revert", decided_by="owner", now=at)
    else:
        store.set_config(db, {"mcs_plasticity": how}, at)
    before = snapshot(db)
    with pytest.raises(Conflict) as refused:
        lifecycle.decide(db, pid, "approve", at + 1, variant_name=V)
    assert str(refused.value) == lifecycle.NOT_ACTIVE and "`nsf mcs session --once`" in lifecycle.NOT_ACTIVE
    assert snapshot(db) == before
    session(db, at + 2)
    assert one(db, pid)["state"] == "withdrawn"


def test_an_apply_with_a_clock_behind_the_approval_writes_no_time_before_it(tmp_path):
    # rv_4c_r3/me/p6_expiry.py: applied two days before the approval, applied_at earlier than the approval
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = approve_first(db, t + 500)
    out = lifecycle.apply(db, pid, t + 500 - 2 * DAY, variant_name=V)
    assert out["applied"]
    times = [h["at"] for h in one(db, pid)["history"]]
    assert times == sorted(times) and times[-1] == t + 500
    assert db.execute("SELECT applied_at FROM mcs_profiles WHERE proposal_id=?", (pid,)).fetchone() == (t + 500,)


# ---- item 5 (LOW) ------------------------------------------------------------------------------------------------------

def test_an_approval_from_before_consolidation_went_off_and_on_again_is_ended_never_applied(tmp_path):
    # rv_4c_r3/me/p1_r7.py case (c): off and on again with no pass in between, and the stale approval applied
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = approve_first(db, t)
    store.set_config(db, {"consolidation": False}, t + 1)
    store.set_config(db, {"consolidation": True}, t + 2)
    out = lifecycle.apply(db, pid, t + 3, variant_name=V)
    assert (out["applied"], out["reason"], out["why"]) == (False, "not_kept", lifecycle.LAPSED)
    assert db.execute("SELECT count(*) FROM mcs_profiles").fetchone() == (0,)
    others = [p["id"] for p in proposals(db) if p["state"] == SUPPORTED]
    for other in others:
        with pytest.raises(Conflict) as refused:
            lifecycle.decide(db, other, "approve", t + 3, variant_name=V)
        assert str(refused.value) == lifecycle.LAPSED
    stepped = session(db, t + 4)["step"]
    assert stepped["ended"] >= 1 + len(others) and one(db, pid)["state"] == "ended"
    assert db.execute("SELECT count(*) FROM mcs_profiles").fetchone() == (0,)


def test_a_proposal_drafted_after_consolidation_came_back_is_not_ended(tmp_path):
    db, w = world(tmp_path)
    store.set_config(db, {"consolidation": False}, T0 + 2)
    store.set_config(db, {"consolidation": True}, T0 + 3)
    t = run_until(db, w, SUPPORTED)
    assert lifecycle.apply(db, approve_first(db, t), t, variant_name=V)["applied"]


@pytest.mark.parametrize("how", ["off", "shadow", "revert", "propose"])
def test_the_sentinel_s_reading_of_in_use_is_plasticity_s_and_nothing_is_rolled_back_in_the_window(tmp_path, how):
    # the window between the owner's setting (or revert row) and the stand-down: no rollback by 'sentinel' there
    from test_lifecycle import applied_world
    from neuroscifi.mcs import homeostasis, sentinel
    db, w, t = applied_world(tmp_path)
    scope = next(p["scope_digest"] for p in proposals(db) if p["state"] == "applied")
    if how == "revert":
        strategies.record(db, capability=CAP, level=2, change="reverted", evidence={}, generalisation={},
                          regressions={}, cost={}, reproducibility={}, decision="revert", decided_by="owner", now=t)
    elif how != "propose":
        store.set_config(db, {"mcs_plasticity": how}, t)
    assert sentinel._in_use(db) is plasticity.active(db, CAP) is (how == "propose")
    for _ in range(40):                                     # readings that favour the default: a regret finding
        w.add("room", "camera", "cam-a", 0)
        w.add("room", "camera", "cam-b", 0)
    rev = homeostasis.revisions(db, scope)[-1]
    staged = sentinel.Finding("regret", None, scope, 9.0, 1.0, rev["revision"], rev["value"])
    found = [f.check for f in sentinel.check(db, t + 1)]
    out = sentinel.enforce(db, [staged, sentinel.Finding("registry_integrity", "all", None, 1.0, 0.0)], t + 1)
    if how == "propose":
        assert out["rolled_back"] == 1
    else:
        assert "regret" not in found and out["rolled_back"] == 0
        assert homeostasis.revisions(db, scope)[-1] == rev
        assert session(db, t + 2)["step"]["reset"] == 1           # the stand-down resets it, by the lifecycle
        assert homeostasis.revisions(db, scope)[-1]["by"] == "lifecycle"


# ---- item 7: dwell and cooldown are the sweep's own rule (diagnose._resting) --------------------------------------------

COOL_CASES = {           # name: (revisions as (state, by, readings since it, its segment: 0 current, -1 earlier, 1 later))
    **{f"{by}_rollback_{k}": [("applied", "lifecycle", 40, 0), ("rolled_back", by, k, 0)]
       for by in ("sentinel", "owner", None, "integrity", "lifecycle") for k in (31, 32)},
    "reset_after_sentinel_rollback": [("applied", "lifecycle", 60, 0), ("rolled_back", "sentinel", 31, 0),
                                      ("reset", "lifecycle", 20, 0)],
    "reset_after_cooled_rollback": [("applied", "lifecycle", 60, 0), ("rolled_back", "sentinel", 32, 0),
                                    ("reset", "lifecycle", 20, 0)],
    "earlier_segment_rollback": [("applied", "lifecycle", 3, -1), ("rolled_back", "sentinel", 3, -1)],
    "later_segment_rollback": [("applied", "lifecycle", 3, 1), ("rolled_back", "sentinel", 3, 1)],
    "earlier_segment_apply": [("applied", "lifecycle", 2, -1)],
    **{f"dwell_{k}": [("applied", "lifecycle", k, 0)] for k in (7, 8)},
    **{f"dwell_after_integrity_{k}": [("applied", "lifecycle", 50, 0), ("rolled_back", "integrity", k, 0)]
       for k in (7, 8)},
}


@pytest.mark.parametrize("case", sorted(COOL_CASES))
def test_change_allowed_and_the_sweep_agree_on_dwell_and_cooldown(tmp_path, case):
    from neuroscifi.mcs import diagnose, homeostasis
    db, w = world(tmp_path)
    scope = sorted(plasticity.table(db, variant_name=V)["scopes"])[0]
    row = dataclasses.replace(plasticity.table(db, variant_name=V)["scopes"][scope], a=10, b=90, segment_start=500)
    with store.write(db):
        # staged revisions with no proposals, and a NULL `by` as a row from before migration 24 has: the reads are tested
        db.execute("DROP TRIGGER mcs_profiles_fixed_words")
        db.execute("DROP TRIGGER mcs_profiles_by_given")
        for revision, (state, by, since, segment) in enumerate(COOL_CASES[case], start=1):
            start = row.segment_start + 100 * segment
            basis = {"a": 10, "b": 90 - since, "segment_start": start}
            db.execute("INSERT INTO mcs_profiles(scope_digest, epoch_digest, parameter, revision, value_index, state, "
                       "proposal_id, applied_at, applied_state_version, basis, by) VALUES(?,?,?,?,?,?,NULL,?,?,?,?)",
                       (scope, row.epoch, lifecycle.PARAMETER, revision, 2 if state == "applied" else 1, state,
                        T0 + revision, revision, json.dumps(basis, separators=(",", ":")), by))
    allowed = homeostasis.change_allowed(db, scope, T0 + 50, row=row)
    resting = diagnose._resting(diagnose._revisions(db).get(scope, []), row)
    assert (allowed["reason"] in ("dwell", "cooldown")) is resting
    expect = {"sentinel_rollback_31", "owner_rollback_31", "None_rollback_31", "reset_after_sentinel_rollback",
              "dwell_7", "dwell_after_integrity_7"}
    assert resting is (case in expect)


# ---- item 4: the review's surviving mutants (rv_4c_r3/mut: N9 N10 N14 N18 N22 N23 N24 N25 N30 N31 N36 N38 N39 N40 N45
# N46) ------------------------------------------------------------------------------------------------------------------

from types import SimpleNamespace

from neuroscifi.mcs import homeostasis, registry, sentinel
from test_lifecycle import DEFAULT, NOISY, applied_world, feed, promote_row
from test_lifecycle_r3 import fill, table_with


def tuned_twice(tmp_path, *, apply):
    """The product route to a second value on one scope: the first apply (retained at once), then readings that go
    the other way until a second proposal from its value is shown, approved and, with `apply`, applied.
    (db, world, now, scope, first proposal, second proposal's id)."""
    db, w, t = applied_world(tmp_path)
    first = next(p for p in proposals(db) if p["state"] == "applied")
    scope = first["scope_digest"]
    root = next(r for r in NOISY if lineage.digest(db, "room", "camera", r) == scope)
    for _ in range(25):
        for j in range(30):
            w.add("room", "camera", root, int(j % 2 == 0))
        t += 100
        session(db, t)
        shown = [p for p in proposals(db) if p["scope_digest"] == scope and p["id"] != first["id"]
                 and p["state"] == SUPPORTED]
        if shown:
            break
    assert shown and shown[0]["from_index"] == first["to_index"]
    pid = shown[0]["id"]
    assert lifecycle.decide(db, pid, "approve", t, variant_name=V)["state"] == "approved"
    if apply:
        assert lifecycle.apply(db, pid, t, variant_name=V)["applied"]
    return db, w, t, scope, first, pid


def test_a_revert_resets_a_scope_whose_latest_revision_is_a_rollback_to_a_tuned_value(tmp_path):
    """N25: two applies on one scope, the owner's rollback of the second leaves a `rolled_back` revision that holds the
    FIRST tuned value; the revert must still reset it, and a later promotion must not bring the value back."""
    db, w, t, scope, first, second = tuned_twice(tmp_path, apply=True)
    tuned = first["to_index"]
    assert tuned != DEFAULT and homeostasis.in_force(db, scope) == one(db, second)["to_index"] != tuned
    assert lifecycle.rollback(db, scope, t + 1, variant_name=V)["to"] == tuned
    latest = homeostasis.revisions(db, scope)[-1]
    assert (latest["state"], latest["value"], latest["by"]) == ("rolled_back", tuned, "owner")
    assert {tuned} == {term.index for term in plasticity.profiles(db, "room").values()}
    lifecycle.revert(db, CAP, t + 2, reason="not_wanted", variant_name=V)
    latest = homeostasis.revisions(db, scope)[-1]
    assert (latest["state"], latest["value"]) == ("reset", DEFAULT)
    assert homeostasis.in_force(db, scope) == DEFAULT
    promote_row(db, "retain", t + 3)
    assert plasticity.profiles(db, "room") is None
    assert lifecycle.resets_pending(db) == {"reset": 0, "open": 0, "deficiencies": 0}


def test_an_approved_proposal_drawn_from_a_value_the_owner_rolled_back_is_withdrawn(tmp_path):
    """N22: a second proposal approved (not yet applied) from the first's value; the owner rolls the first back, so the
    value in force is no longer the one it was drawn from: it is withdrawn, and its apply says it is not approved."""
    db, w, t, scope, first, second = tuned_twice(tmp_path, apply=False)
    assert one(db, first["id"])["state"] in ("applied", "retained")
    assert lifecycle.rollback(db, scope, t + 1, variant_name=V)["rolled_back"]
    assert one(db, second)["state"] == "withdrawn"
    assert lifecycle.apply(db, second, t + 2, variant_name=V) == {"applied": False, "reason": "not_approved",
                                                                  "state": "withdrawn"}
    assert homeostasis.in_force(db, scope) == DEFAULT


def test_an_approved_proposal_whose_deficiency_closed_is_withdrawn_by_the_pass_not_applied(tmp_path):
    """N23: within one pass every proposal advances (its basis may have gone) before any approved one is applied."""
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = approve_first(db, t)
    with store.write(db):
        db.execute("UPDATE mcs_deficiencies SET status='closed', close_reason='no_longer_holds', closed_at=? WHERE id=?",
                   (t, one(db, pid)["deficiency_id"]))
    out = lifecycle.step(db, t + 1, variant_name=V)
    assert out["applied"] == 0 and out["moved"].get("withdrawn") == 1 and "applied" not in out["moved"]
    assert one(db, pid)["state"] == "withdrawn" and one(db, pid)["history"][-1]["reason"] == "no_longer_holds"
    assert db.execute("SELECT count(*) FROM mcs_profiles").fetchone()[0] == 0


def test_a_pass_with_the_mechanism_off_withdraws_and_closes_what_is_open_though_no_profile_is_to_reset(tmp_path):
    """N24: the stand-down is made when anything is pending, not only a reset."""
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    assert {p["state"] for p in proposals(db)} == {"experimenting"}
    store.set_config(db, {"mcs_plasticity": "off"}, T0 + 1001)
    assert lifecycle.resets_pending(db) == {"reset": 0, "open": 2, "deficiencies": 2}
    out = lifecycle.step(db, T0 + 1002, variant_name=V)
    assert (out["reset"], out["withdrawn"], out["closed"]) == (0, 2, 2)
    assert {p["state"] for p in proposals(db)} == {"withdrawn"}
    assert db.execute("SELECT DISTINCT status, close_reason FROM mcs_deficiencies").fetchall() == [
        ("closed", "setting_off")]
    assert lifecycle.resets_pending(db) == {"reset": 0, "open": 0, "deficiencies": 0}


def test_since_counts_every_reading_of_a_later_segment_and_none_of_an_earlier_one(tmp_path):
    """N36: a revision of an earlier segment (a confirmed change came after it) has every reading of the current
    segment after it; one of a later segment has none; one of the same segment, those past its own counts."""
    rev = {"a": 30, "b": 20, "segment_start": 10}
    assert homeostasis.since(rev, 200, 10) == 150
    assert homeostasis.since(rev, 40, 10) == 0                       # never below zero
    assert homeostasis.since(rev, 200, 50) == 200                    # the current segment began after the revision
    assert homeostasis.since(rev, 200, 5) == 0                       # the revision is of a segment that began later
    db, w, t = applied_world(tmp_path)
    scope = next(p["scope_digest"] for p in proposals(db) if p["state"] == "applied")
    start = homeostasis.revisions(db, scope)[-1]["segment_start"]
    row = SimpleNamespace(a=100, b=100, segment_start=start + 1)
    out = homeostasis.change_allowed(db, scope, t, row=row)
    assert out["since_revision"] is None and out["reason"] != "dwell"    # a revision of another segment holds nothing
    # the retained rule reads the same: the applied proposal of an earlier segment has all 64 readings of the new one
    pid = next(p["id"] for p in proposals(db) if p["state"] == "applied")
    later = table_with(db, scope, a=64, b=0, segment_start=start + 1)["scopes"][scope]
    with store.write(db):          # _retain itself; a pass first resets and withdraws it (round 5, Q18)
        assert lifecycle._retain(db, lifecycle._proposal(db, pid), later, t + 1, False) == "retained"


def test_a_later_segment_s_revision_is_not_retained_by_readings_of_the_earlier_one(tmp_path):
    """N36, the other direction, through _retain: the apply's revision names a segment that began after the scope's
    current one, so no reading of the current one came after it."""
    db, w, t = applied_world(tmp_path)
    pid = next(p["id"] for p in proposals(db) if p["state"] == "applied")
    scope = one(db, pid)["scope_digest"]
    row = plasticity.table(db, variant_name=V)["scopes"][scope]
    with store.write(db):                      # staged: the revision names a segment that began later
        db.execute("DROP TRIGGER mcs_profiles_append_only")
        db.execute("UPDATE mcs_profiles SET basis=json_set(basis, '$.segment_start', ?) WHERE scope_digest=?",
                   (row.segment_start + 5, scope))
    with store.write(db):          # _retain itself; a pass resets and withdraws it, its segment not the scope's (Q18)
        later = table_with(db, scope, a=500, b=0)["scopes"][scope]
        assert lifecycle._retain(db, lifecycle._proposal(db, pid), later, t + 1, False) == "applied"
    assert homeostasis.change_allowed(db, scope, t, row=SimpleNamespace(a=500, b=0, segment_start=row.segment_start)
                                      )["since_revision"] is None


def test_a_proposal_is_due_thirty_days_after_the_latest_move_into_its_state(tmp_path):
    """N9: shown, approved, sent back to `experimenting` and shown again 20 days later: its 30 days run from the
    latest showing."""
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = next(p["id"] for p in proposals(db) if p["state"] == SUPPORTED)
    lifecycle.decide(db, pid, "approve", t, variant_name=V)
    with store.write(db):
        lifecycle._move(db, lifecycle._proposal(db, pid), "experimenting", t + 20 * DAY)
        lifecycle._move(db, lifecycle._proposal(db, pid), SUPPORTED, t + 20 * DAY)
    table = plasticity.table(db, variant_name=V)
    assert advance(db, pid, t + 31 * DAY, table) == SUPPORTED
    assert advance(db, pid, t + 50 * DAY - 1, table) == SUPPORTED
    assert advance(db, pid, t + 50 * DAY, table) == "expired"


def test_an_approval_not_applied_expires_thirty_days_after_the_approval_not_after_the_showing(tmp_path):
    """N10: an approval given 10 days after the proposal was shown is due 30 days after the approval."""
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = next(p["id"] for p in proposals(db) if p["state"] == SUPPORTED)
    lifecycle.decide(db, pid, "approve", t + 10 * DAY, variant_name=V)
    table = table_with(db, one(db, pid)["scope_digest"], suspected=True)
    assert advance(db, pid, t + 30 * DAY + 1, table) == "approved"
    assert advance(db, pid, t + 40 * DAY - 1, table) == "approved"
    assert advance(db, pid, t + 40 * DAY, table) == "expired"


def test_the_third_proposal_of_one_pass_is_not_shown_while_two_wait(tmp_path):
    """N30: the owner's attention is checked as each proposal is shown in the same pass: with ENVELOPE.awaiting
    proposals waiting no more is shown, and the one whose test is decided waits, frozen, for room."""
    roots = NOISY + ("cam-c",)
    db, w = world(tmp_path)
    feed(w, 60, roots=("cam-c",))
    t = T0 + 1000
    for _ in range(12):
        session(db, t)
        if any(p["state"] == SUPPORTED for p in proposals(db)):
            break
        feed(w, 20, roots=roots)
        t += 100
    states = [p["state"] for p in proposals(db)]
    assert len(states) == 3 and states.count(SUPPORTED) == registry.ENVELOPE.awaiting == 2
    assert states.count("experimenting") == 1
    waiting = next(p for p in proposals(db) if p["state"] == "experimenting")
    assert plasticity.stage_two(waiting["basis"]["forward_score"]) == SUPPORTED          # decided, not shown
    assert homeostasis.attention(db, t) == {"awaiting": 2, "shown": 2, "allowed": False}


def test_a_showing_counts_from_exactly_the_cutoff_and_an_ended_row_too(tmp_path):
    """N38, N39, N40: the 30-day window of the showings holds its edge (a showing exactly 30 days old counts, one a
    second older does not) for a history entry and for an `ended` row, and an `ended` row counts at all."""
    db, w = world(tmp_path)
    run_until(db, w, SUPPORTED)
    shown = [p for p in proposals(db) if p["state"] == SUPPORTED]
    at = max(p["history"][-1]["at"] for p in shown)
    assert min(p["history"][-1]["at"] for p in shown) == at
    window = registry.ENVELOPE.shown_days * DAY
    assert homeostasis.attention(db, at + window)["shown"] == len(shown)             # N38: >= at the cutoff
    assert homeostasis.attention(db, at + window + 1)["shown"] == 0
    with store.write(db):
        lineage.end_proposals(db, {CAP: [p["id"] for p in proposals(db) if p["state"] in lifecycle.OPEN]})
    ended = [p for p in proposals(db) if p["state"] == "ended" and p["outcome"] == SUPPORTED]
    assert len(ended) == len(shown)
    up = max(p["updated_at"] for p in ended)
    assert homeostasis.attention(db, up)["shown"] == len(shown)                      # N40: ended rows are counted
    assert homeostasis.attention(db, up + window)["shown"] == len(shown)             # N39: >= at the cutoff
    assert homeostasis.attention(db, up + window + 1)["shown"] == 0
    assert homeostasis.attention(db, up)["awaiting"] == 0


def test_a_history_leaving_exactly_the_room_fits_and_one_byte_less_does_not():
    """N18: _fits is `<=`: the room for the entry and the reserved ones, exactly."""
    exact = {"history_text": "x" * (lifecycle.HISTORY_MAX - 2 * lifecycle.TERMINAL_ROOM)}
    assert lifecycle._fits(exact) and not lifecycle._fits({"history_text": exact["history_text"] + "x"})
    deeper = {"history_text": "x" * (lifecycle.HISTORY_MAX - 3 * lifecycle.TERMINAL_ROOM)}
    assert lifecycle._fits(deeper, reserved=2) and not lifecycle._fits({"history_text": deeper["history_text"] + "x"},
                                                                       reserved=2)
    assert lifecycle._fits({"history_text": "é" * 3}) and not lifecycle._fits(
        {"history_text": "é" * ((lifecycle.HISTORY_MAX - 2 * lifecycle.TERMINAL_ROOM) // 2 + 1)})    # bytes, not characters


def test_an_approved_proposal_whose_history_leaves_no_room_is_withdrawn_at_the_apply_and_never_fails_a_pass(tmp_path):
    """N14: the apply's own check of the room: the approval is withdrawn with reason history_full, nothing applied."""
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = approve_first(db, t)
    fill(db, pid, lifecycle.TERMINAL_ROOM + 10)
    twin = copy_of(db, tmp_path / "twin.sqlite")
    assert lifecycle.apply(db, pid, t + 1, variant_name=V) == {"applied": False, "reason": "history_full",
                                                               "state": "withdrawn"}
    assert one(db, pid)["state"] == "withdrawn" and db.execute("SELECT count(*) FROM mcs_profiles").fetchone()[0] == 0
    out = lifecycle.step(twin, t + 1, variant_name=V)                  # a pass over the same file does not fail either
    assert out["applied"] == 0 and one(twin, pid)["state"] == "withdrawn"
    assert twin.execute("SELECT count(*) FROM mcs_profiles").fetchone()[0] == 0
    twin.close()


def test_counts_lower_than_the_last_pass_s_are_not_added_to_the_forward_score(tmp_path):
    """N31: one segment's counts only grow, but a table row staged below the last pass's adds nothing and the pass
    goes on from the counts it read (a stretch is never negative)."""
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    pid = proposals(db)[0]["id"]
    p = one(db, pid)
    a, b = p["basis"]["last_a"], p["basis"]["last_b"]
    assert a > 0 and b > 0
    for lower in ({"a": a - 1}, {"b": b - 1}):
        before = one(db, pid)
        assert before["state"] == "experimenting"
        advance(db, pid, T0 + 1200, table_with(db, p["scope_digest"], **lower))
        after = one(db, pid)
        assert after["basis"]["forward_score"] == before["basis"]["forward_score"]
        assert (after["basis"]["last_a"], after["basis"]["last_b"]) == (lower.get("a", a), lower.get("b", b))
        with store.write(db):
            db.execute("UPDATE mcs_proposals SET basis=? WHERE id=?", (json.dumps(p["basis"], separators=(",", ":")), pid))


def test_the_regret_check_reads_a_scope_whose_counts_fell_below_the_revision_s_from_zero(tmp_path, monkeypatch):
    """N45: the revision's own counts anchor the check only while the counts now are at least those; below them (staged
    here) the check reads the segment from zero and does not raise."""
    db, w, t = applied_world(tmp_path)
    scope, epoch, revision, value, _, _, basis = next(row for row in sentinel._latest(db))
    for lower in ((basis["a"] - 1, basis["b"]), (basis["a"], basis["b"] - 1)):
        monkeypatch.setattr(sentinel, "_segments", lambda db_, name, lower=lower: {scope: (*lower, basis["segment_start"])})
        expect = sentinel.regret_score(value, (0, 0), lower)
        found = [f for f in sentinel.check(db, t) if f.check == "regret"]
        assert [(f.scope, f.value, f.revision) for f in found] == (
            [(scope, expect, revision)] if expect >= sentinel.THRESHOLDS.rollback_at_or_above else [])


def test_the_sentinel_checks_what_the_step_of_the_same_pass_left(tmp_path, monkeypatch):
    """N46: a pass is the sweep, the step, then the sentinel's check: the check sees the proposals the step drafted
    (and the stand-down's resets), and its findings are acted on after it."""
    db, w = world(tmp_path)
    order, seen = [], {}
    real_step, real_check, real_enforce = lifecycle.step, sentinel.check, sentinel.enforce

    def step(*a, **k):
        order.append("step")
        return real_step(*a, **k)

    def check(db_, now):
        order.append("check")
        seen["proposals"] = db_.execute("SELECT count(*) FROM mcs_proposals").fetchone()[0]
        return real_check(db_, now)

    def enforce(*a, **k):
        order.append("enforce")
        return real_enforce(*a, **k)
    monkeypatch.setattr(lifecycle, "step", step)
    monkeypatch.setattr(sentinel, "check", check)
    monkeypatch.setattr(sentinel, "enforce", enforce)
    out = session(db, T0 + 1000)
    assert out["step"]["drafted"] == 2 and seen["proposals"] == 2 and order == ["step", "check", "enforce"]


# ---- item 5c: every writer of a profile revision stores the counts the belief path tallies --------------------------------

from neuroscifi.instance import evidence as evidence_log, governance


def _plain(db, w, t, root):
    return t


def _confirmed(db, w, t, root):
    seq = w.add("room", "camera", root, 0)
    with store.write(db):
        db.execute("INSERT INTO changepoints(epoch, scope, since_seq, pending_id, created_at, confirmed) "
                   "VALUES('room', ?, ?, NULL, ?, 1)", (f"camera:{root}", seq - 40, t))
    return t


def _after_another_scope_forgot(db, w, t, root):
    other = next(r for r in NOISY if r != root)
    first = db.execute("SELECT id FROM evidence WHERE root=? ORDER BY seq LIMIT 1", (other,)).fetchone()[0]
    governance.forget_evidence(db, first, t)
    return t


def _consolidated(db, w, t, root):
    with store.write(db):
        db.execute("UPDATE evidence SET expires_at=? WHERE seq IN (SELECT seq FROM evidence ORDER BY seq LIMIT 30)",
                   (t + 0.5,))
    governance.sweep(db, t + 0.6)
    return t + 1


def _second_epoch(db, w, t, root):
    evidence_log.start_epoch(db, "hall", t)
    for i in range(20):
        w.add("hall", "camera", root, int(i % 4 == 0))
        w.add("hall", "camera", "cam-z", 0)
    return t


STAGES = {"plain": _plain, "confirmed_change": _confirmed, "another_scope_forgot": _after_another_scope_forgot,
          "consolidated": _consolidated, "second_epoch": _second_epoch}
WRITERS = ("apply", "owner_rollback", "regret_rollback", "integrity_rollback", "reset")


def stored_basis_is_the_table(db, scope, writer, stage):
    """The scope's latest revision holds (a, b, segment_start) equal to the table's row for it read now."""
    row = plasticity.table(db, variant_name=V)["scopes"][scope]
    state, by, basis = db.execute("SELECT state, by, basis FROM mcs_profiles WHERE scope_digest=? "
                                  "ORDER BY revision DESC LIMIT 1", (scope,)).fetchone()
    assert json.loads(basis) == {"a": row.a, "b": row.b, "segment_start": row.segment_start}, (stage, writer, state, by)


@pytest.mark.parametrize("stage", sorted(STAGES))
def test_every_writer_of_a_revision_stores_the_counts_the_belief_path_tallies(tmp_path, stage):
    """The apply, the owner's rollback, the sentinel's regret and integrity rollbacks and the stand-down's reset each
    store (a, b, segment_start) equal to plasticity.table's for the scope at the moment of writing: the dwell, the
    cooldown, the retained count and the regret anchor all read these (rv_4c_r3/me/p8_basis.py: 215 checks)."""
    for writer in WRITERS:
        (tmp_path / writer).mkdir()
        db, w = world(tmp_path / writer)
        t = run_until(db, w, SUPPORTED)
        pid = approve_first(db, t)
        scope = lifecycle._proposal(db, pid)["scope_digest"]
        root = next(r for r in NOISY if lineage.digest(db, "room", "camera", r) == scope)
        assert lifecycle.apply(db, pid, t + 1, variant_name=V)["applied"]
        stored_basis_is_the_table(db, scope, "apply", stage)
        for _ in range(5):
            w.add("room", "camera", root, 0)
        t = STAGES[stage](db, w, t + 1, root)
        revision = homeostasis.revisions(db, scope)[-1]
        if writer == "owner_rollback":
            assert lifecycle.rollback(db, scope, t + 2, variant_name=V)["rolled_back"]
        elif writer == "regret_rollback":
            found = sentinel.Finding("regret", None, scope, 9.0, 2.0, revision["revision"], revision["value"])
            assert sentinel.enforce(db, [found], t + 2)["rolled_back"] == 1
        elif writer == "integrity_rollback":
            assert sentinel.enforce(db, [sentinel.Finding("registry_integrity", "all", None, 1.0, 0.0)], t + 2)[
                "rolled_back"] == 1
        elif writer == "reset":
            store.set_config(db, {"mcs_plasticity": "off"}, t + 2)
            assert lifecycle.stand_down(db, t + 2, "setting_off", variant_name=V)["reset"] == 1
        if writer != "apply":
            assert homeostasis.revisions(db, scope)[-1]["state"] == {
                "owner_rollback": "rolled_back", "regret_rollback": "rolled_back", "integrity_rollback": "rolled_back",
                "reset": "reset"}[writer]
            stored_basis_is_the_table(db, scope, writer, stage)
        db.close()


# ---- item 4b: the round-4 sweep's survivors (lane4c_r4/mut: R5 R6 R19 R23 R28) ----------------------------------------

def decided_then_basis_gone(tmp_path, score):
    """An experimenting proposal whose F is `score` (past a bound), its deficiency then closed: one pass of it."""
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    pid = proposals(db)[0]["id"]
    with store.write(db):
        db.execute("UPDATE mcs_proposals SET basis=json_set(basis, '$.forward_score', ?) WHERE id=?", (score, pid))
        if plasticity.stage_two(score) is not None:     # decided at that pass (round 5, Q1: the stored outcome)
            db.execute("UPDATE mcs_proposals SET basis=json_set(basis, '$.due', ?, '$.due_f', ?) WHERE id=?",
                       (plasticity.stage_two(score), score, pid))
        db.execute("UPDATE mcs_deficiencies SET status='closed', close_reason='no_longer_holds', closed_at=? WHERE id=?",
                   (T0 + 1001, one(db, pid)["deficiency_id"]))
    table = plasticity.table(db, variant_name=V)
    return db, pid, table


def test_a_due_unsupported_whose_basis_goes_ends_unsupported_not_withdrawn(tmp_path):
    """R5: a bound was reached first, so the result stands."""
    db, pid, table = decided_then_basis_gone(tmp_path, -50.0)
    assert plasticity.stage_two(-50.0) == UNSUPPORTED
    assert advance(db, pid, T0 + 1002, table) == UNSUPPORTED
    assert one(db, pid)["outcome"] == UNSUPPORTED


def test_a_due_supported_whose_basis_goes_is_withdrawn_never_shown_and_one_between_the_bounds_is_inconclusive(tmp_path):
    """R6: the one decided for the candidate is withdrawn (it is never shown with its basis gone); an undecided one is
    a test cut short."""
    db, pid, table = decided_then_basis_gone(tmp_path, 50.0)
    assert plasticity.stage_two(50.0) == SUPPORTED
    assert advance(db, pid, T0 + 1002, table) == "withdrawn"
    assert one(db, pid)["history"][-1]["reason"] == "no_longer_holds"
    (tmp_path / "between").mkdir()
    db, pid, table = decided_then_basis_gone(tmp_path / "between", 0.0)
    assert plasticity.stage_two(0.0) is None
    assert advance(db, pid, T0 + 1002, table) == "inconclusive"


def test_apply_itself_expires_an_approval_thirty_days_old(tmp_path):
    """R19: the apply's own check of the approval's age (the pass's advance is not the only one)."""
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = approve_first(db, t)
    approved = one(db, pid)["history"][-1]["at"]
    late = copy_of(db, tmp_path / "late.sqlite")
    assert lifecycle.apply(late, pid, approved + 30 * DAY, variant_name=V) == {"applied": False, "reason": "expired",
                                                                              "state": "expired"}
    assert one(late, pid)["state"] == "expired" and late.execute("SELECT count(*) FROM mcs_profiles").fetchone()[0] == 0
    late.close()
    assert lifecycle.apply(db, pid, approved + 30 * DAY - 1, variant_name=V)["applied"]


def test_the_cooldown_runs_from_the_latest_rollback_of_the_segment(tmp_path):
    """R23: two rollbacks in the segment (one 100 readings ago, one 10): the scope still cools, for the later one."""
    db, w = world(tmp_path)
    scope = sorted(plasticity.table(db, variant_name=V)["scopes"])[0]
    row = dataclasses.replace(plasticity.table(db, variant_name=V)["scopes"][scope], a=10, b=190, segment_start=0)
    with store.write(db):
        db.execute("DROP TRIGGER mcs_profiles_fixed_words")
        for revision, (state, by, since) in enumerate((("applied", "lifecycle", 150), ("rolled_back", "sentinel", 100),
                                                       ("rolled_back", "owner", 10)), start=1):
            basis = {"a": 10, "b": 190 - since, "segment_start": 0}
            db.execute("INSERT INTO mcs_profiles(scope_digest, epoch_digest, parameter, revision, value_index, state, "
                       "proposal_id, applied_at, applied_state_version, basis, by) VALUES(?,?,?,?,?,?,NULL,?,?,?,?)",
                       (scope, row.epoch, lifecycle.PARAMETER, revision, 1, state, T0 + revision, revision,
                        json.dumps(basis, separators=(",", ":")), by))
    allowed = homeostasis.change_allowed(db, scope, T0 + 50, row=row)
    assert (allowed["since_revision"], allowed["since_rollback"], allowed["reason"]) == (10, 10, "cooldown")


def test_the_regret_check_reads_no_profile_where_the_ledger_has_no_row_of_the_capability(tmp_path):
    """R28: a ledger with rows of other capabilities only (the mechanism never promoted) is not `retain`: no profile
    is in use, so no regret finding; the same file once promoted does find it."""
    db, w = world(tmp_path, promoted=False)
    strategies.record(db, capability="something_else", level=2, change="x", evidence={}, generalisation={},
                      regressions={}, cost={}, reproducibility={}, decision="retain", decided_by="owner", now=T0 + 1)
    feed(w, 200, share=0)
    scope = sorted(plasticity.table(db, variant_name=V)["scopes"])[0]
    with store.write(db):                            # staged: a tuned value that the readings now say is wrong
        db.execute("DROP TRIGGER mcs_profiles_fixed_words")
        db.execute("INSERT INTO mcs_profiles(scope_digest, epoch_digest, parameter, revision, value_index, state, "
                   "proposal_id, applied_at, applied_state_version, basis, by) VALUES(?,?,?,1,4,'applied',NULL,?,1,"
                   "'{\"a\":0,\"b\":0,\"segment_start\":0}','lifecycle')",
                   (scope, lineage.digest(db, "room"), lifecycle.PARAMETER, T0 + 2))
    assert [f for f in sentinel.check(db, T0 + 3) if f.check == "regret"] == []
    promote_row(db, "retain", T0 + 4)
    assert [f.scope for f in sentinel.check(db, T0 + 5) if f.check == "regret"] == [scope]
