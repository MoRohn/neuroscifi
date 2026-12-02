"""M1's lifecycle (mcs/lifecycle.py, homeostasis.py, sentinel.py; ARCHITECTURE 7.5 to 7.12, 11, 12; PREREGISTRATION 1,
Corrections 46 to 48): the state machine as 12.2 has it, every stored figure recomputed here from the raw tables, the
limits, the sentinel, the resets, Correction 47's rule, forgets racing a step, and promotion."""
from contextlib import closing
import json
import re
import sqlite3
import threading
import time

import pytest

from neuroscifi.instance import beliefs, evidence, executive, governance, store
from neuroscifi.mcs import contracts, homeostasis, lifecycle, lineage, plasticity, registry, sentinel
from neuroscifi.mcs import session as mcs_session
from neuroscifi.webcortex import strategies
from _ledger_world import T0, World, create

CAP = contracts.PLASTICITY_CAPABILITY
PARAM = registry.READING_ERROR
DEFAULT = registry.PARAMETERS[PARAM].default
NOISY = ("cam-a", "cam-b")


def promote_row(db, decision="retain", at=T0 + 1):
    strategies.record(db, capability=CAP, level=2, change="M1", evidence={}, generalisation={}, regressions={},
                      cost={}, reproducibility={}, decision=decision, decided_by="owner", now=at)


def world(tmp_path, *, mode="propose", promoted=True, **config):
    db = create(tmp_path / "individual.sqlite", observe=False, **config)
    store.set_config(db, {"mcs_plasticity": mode}, T0)
    if promoted:
        promote_row(db)
    w = World(db)
    evidence.start_epoch(db, "room", T0)
    feed(w, 60)
    return db, w


def feed(w, k, roots=NOISY, share=3):
    """k rounds: each root gets one reading, `share` in 10 disagreeing (a true error near 0.30)."""
    for i in range(k):
        for root in roots:
            w.add("room", "camera", root, int(i % 10 < share))


def session(db, now):
    return mcs_session.once(db, now, variant_name=registry.DEFAULT_VARIANT)


def proposals(db):
    names = [c[1] for c in db.execute("PRAGMA table_info(mcs_proposals)")]
    out = []
    for r in db.execute("SELECT * FROM mcs_proposals ORDER BY created_at, id"):
        d = dict(zip(names, r))
        d["basis"], d["history"] = json.loads(d["basis"]), json.loads(d["history"])
        out.append(d)
    return out


def counts_now(db, scope):
    """(ones, zeros) of the scope's current segment, counted here from the journal (no confirmed change is staged)."""
    for epoch, channel, root in [("room", "camera", r) for r in NOISY]:
        if lineage.digest(db, epoch, channel, root) == scope:
            rows = db.execute("SELECT bit != action FROM evidence WHERE epoch=? AND channel=? AND root=? AND "
                              "consent='learn'", (epoch, channel, root)).fetchall()
            return sum(v for (v,) in rows), sum(1 - v for (v,) in rows)
    raise AssertionError("unknown scope")


def run_until(db, w, state, *, rounds=20, limit=12, t=T0 + 1000):
    for _ in range(limit):
        session(db, t)
        if any(p["state"] == state for p in proposals(db)):
            return t
        feed(w, rounds)
        t += 100
    raise AssertionError(f"no proposal reached {state}: {[p['state'] for p in proposals(db)]}")


# ---- the state machine and the forward test (12.2, 7.6) ---------------------------------------------------------------

def test_drafted_from_the_deficiency_with_the_naming_counts_and_moved_to_experimenting(tmp_path):
    db, _ = world(tmp_path)
    out = session(db, T0 + 1000)
    assert out["step"]["drafted"] == 2 and out["step"]["active"]
    for p in proposals(db):
        d = db.execute("SELECT measure FROM mcs_deficiencies WHERE id=?", (p["deficiency_id"],)).fetchone()[0]
        a, b = counts_now(db, p["scope_digest"])
        assert p["state"] == "experimenting" and p["to_index"] == json.loads(d)["to_index"]
        assert p["from_index"] == DEFAULT and p["rule_version"] == registry.DEFAULT_VARIANT
        assert p["basis"] == {"a": a, "b": b, "segment_start": 0, "forward_score": 0.0, "last_a": a, "last_b": b}
        assert [h["state"] for h in p["history"]] == ["drafted", "experimenting"]
        assert p["content_key"] == lineage.content_key(db, p["scope_digest"], PARAM, DEFAULT, p["to_index"],
                                                       p["deficiency_id"])
    assert dict(db.execute("SELECT event, n FROM mcs_counts")) == {"drafted": 2}
    again = session(db, T0 + 1001)                    # idempotent: nothing new, no reading came
    assert again["step"]["drafted"] == 0 and len(proposals(db)) == 2


def test_the_forward_score_is_the_scope_s_own_readings_after_naming_and_supported_is_shown_not_approved(tmp_path):
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    named = {p["id"]: p["basis"] for p in proposals(db)}
    feed(w, 20)
    session(db, T0 + 1100)
    for p in proposals(db):
        a, b = counts_now(db, p["scope_digest"])
        before = named[p["id"]]
        want = plasticity.forward_score(p["to_index"], p["from_index"], (before["a"], before["b"]), (a, b))
        assert p["basis"]["forward_score"] == want and (p["basis"]["last_a"], p["basis"]["last_b"]) == (a, b)
        assert p["basis"]["paused"] == 0
        assert p["state"] == plasticity.stage_two(want) == contracts.SUPPORTED and p["outcome"] == contracts.SUPPORTED
    for t in range(5):                                # nothing self-approves (12.3)
        feed(w, 10)
        session(db, T0 + 1200 + t)
    assert {p["state"] for p in proposals(db)} == {contracts.SUPPORTED}
    assert db.execute("SELECT count(*) FROM mcs_profiles").fetchone()[0] == 0


def test_a_stretch_is_counted_only_when_the_scope_was_clear_at_both_passes(tmp_path):
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    p = proposals(db)[0]
    table = plasticity.table(db, variant_name="V1")
    row = table["scopes"][p["scope_digest"]]
    unclear = type(row)(**{**row.__dict__, "suspected": True})
    with store.write(db):
        lifecycle.advance(db, p["id"], T0 + 1001, variant_name="V1", table={**table, "scopes": {**table["scopes"],
                                                                                 p["scope_digest"]: unclear}})
    paused = proposals(db)[0]["basis"]
    assert paused["paused"] == 1 and (paused["last_a"], paused["last_b"]) == (row.a, row.b)
    assert paused["forward_score"] == 0.0
    feed(w, 20)
    with store.write(db):
        lifecycle.advance(db, p["id"], T0 + 1002, variant_name="V1", table=plasticity.table(db, variant_name="V1"))
    after = proposals(db)[0]
    a, b = counts_now(db, p["scope_digest"])
    assert after["state"] == "experimenting" and after["basis"]["forward_score"] == 0.0     # not counted: unclear start
    assert (after["basis"]["last_a"], after["basis"]["last_b"]) == (a, b) and after["basis"]["paused"] == 0


def approve_first(db, t):
    pid = next(p["id"] for p in proposals(db) if p["state"] == contracts.SUPPORTED)
    assert lifecycle.decide(db, pid, "approve", t, variant_name="V1")["state"] == "approved"
    return pid


def test_apply_writes_the_revision_first_and_rechecks_everything(tmp_path):
    db, w = world(tmp_path)
    t = run_until(db, w, contracts.SUPPORTED)
    pid = approve_first(db, t)
    version = store.state_version(db)
    out = lifecycle.apply(db, pid, t, variant_name="V1")
    assert out["applied"] and out["revision"] == 1
    p = next(p for p in proposals(db) if p["id"] == pid)
    rev = db.execute("SELECT value_index, state, proposal_id, by, basis FROM mcs_profiles WHERE scope_digest=?",
                     (p["scope_digest"],)).fetchall()
    a, b = counts_now(db, p["scope_digest"])
    assert rev == [(p["to_index"], "applied", pid, "lifecycle", json.dumps({"a": a, "b": b, "segment_start": 0},
                                                                         separators=(",", ":")))]
    assert p["state"] == "applied" and store.state_version(db) > version
    assert homeostasis.in_force(db, p["scope_digest"]) == p["to_index"]
    terms = plasticity.profiles(db, "room")
    assert terms and {(t.hit, t.miss) for t in terms.values()} == {plasticity.terms(p["to_index"])}


def test_apply_is_refused_while_a_question_is_open_and_when_the_forward_score_fell(tmp_path):
    db, w = world(tmp_path)
    t = run_until(db, w, contracts.SUPPORTED)
    pid = approve_first(db, t)
    db.execute("INSERT INTO pending(epoch, kind, scope, question, created_at) VALUES('room','ask','mechanism','q?',?)",
               (t,))
    db.commit()
    assert lifecycle.apply(db, pid, t, variant_name="V1") == {"applied": False, "reason": "open_question", "state": "approved"}
    db.execute("UPDATE pending SET resolved_at=?, resolution='answered'", (t,))
    db.commit()
    feed(w, 120, share=0)                            # agreeing readings: the candidate (a higher error) loses
    out = lifecycle.apply(db, pid, t + 1, variant_name="V1")
    p = next(p for p in proposals(db) if p["id"] == pid)
    assert out == {"applied": False, "reason": "forward_score_fell", "state": "experimenting"}
    assert p["state"] == "experimenting" and p["outcome"] is None and p["history"][-1]["state"] == "experimenting"


def test_reject_and_cancel_are_the_owner_s_and_reject_stores_its_reason(tmp_path):
    db, w = world(tmp_path)
    t = run_until(db, w, contracts.SUPPORTED)
    first, second = [p["id"] for p in proposals(db)]
    with pytest.raises(Exception):
        lifecycle.decide(db, first, "reject", t, reason="free text", variant_name="V1")
    lifecycle.decide(db, first, "reject", t, reason="wrong_value", variant_name="V1")
    lifecycle.decide(db, second, "cancel", t, variant_name="V1")
    states = {p["id"]: p for p in proposals(db)}
    assert states[first]["state"] == "rejected" and states[first]["history"][-1] == {
        "state": "rejected", "at": t, "by": "owner", "state_version": states[first]["history"][-1]["state_version"],
        "reason": "wrong_value"}
    assert states[second]["state"] == "withdrawn" and states[second]["outcome"] == contracts.SUPPORTED
    assert states[first]["to_index"] in plasticity.exclusions(db, states[first]["scope_digest"], 0)
    with pytest.raises(Exception, match="already"):
        lifecycle.decide(db, second, "cancel", t, variant_name="V1")


def test_the_owner_s_rollback_names_the_scope_and_excludes_the_value(tmp_path):
    db, w = world(tmp_path)
    t = run_until(db, w, contracts.SUPPORTED)
    pid = approve_first(db, t)
    lifecycle.apply(db, pid, t, variant_name="V1")
    scope = next(p["scope_digest"] for p in proposals(db) if p["id"] == pid)
    out = lifecycle.rollback(db, scope, t + 1, variant_name="V1")
    assert out["rolled_back"] and out["to"] == DEFAULT
    assert db.execute("SELECT state, by, value_index FROM mcs_profiles WHERE scope_digest=? ORDER BY revision",
                      (scope,)).fetchall() == [("applied", "lifecycle", out["from"]), ("rolled_back", "owner", DEFAULT)]
    p = next(p for p in proposals(db) if p["id"] == pid)
    assert p["state"] == "rolled_back" and p["history"][-1]["by"] == "owner"
    assert out["from"] in plasticity.exclusions(db, scope, 0)
    assert lifecycle.rollback(db, scope, t + 2, variant_name="V1")["rolled_back"] is False
    assert plasticity.profiles(db, "room") is None


# ---- the sentinel (7.10, 11) ------------------------------------------------------------------------------------------

def test_the_sentinel_s_regret_is_plasticity_s_bit_for_bit():
    for applied in range(len(plasticity.GRID)):
        for a0, b0, a1, b1 in [(0, 0, 3, 17), (9, 3, 12, 30), (40, 2, 43, 2), (5, 5, 50, 80), (0, 1, 0, 30)]:
            assert sentinel.regret_score(applied, (a0, b0), (a1, b1)) == plasticity.regret_score(
                applied, (a0, b0), (a1, b1))
    assert sentinel.THRESHOLDS.rollback_at_or_above == plasticity.ROLLBACK_AT_OR_ABOVE
    assert sentinel.PIN == registry.digest()


def test_the_regret_check_rolls_a_wrong_value_back_and_the_cooldown_follows(tmp_path):
    db, w = world(tmp_path)
    t = run_until(db, w, contracts.SUPPORTED)
    pid = approve_first(db, t)
    lifecycle.apply(db, pid, t, variant_name="V1")
    p = next(p for p in proposals(db) if p["id"] == pid)
    scope = p["scope_digest"]
    assert [f for f in sentinel.check(db, t) if f.check == "regret"] == []
    root = next(r for r in NOISY if lineage.digest(db, "room", "camera", r) == scope)
    for i in range(400):                               # the standard is right from now on
        w.add("room", "camera", root, int(i % 10 == 0))
        if i % 25 == 24:
            out = session(db, t + i)
            if out["sentinel"]["rolled_back"]:
                break
    assert out["sentinel"]["rolled_back"] == 1
    revs = homeostasis.revisions(db, scope)
    assert [r["state"] for r in revs] == ["applied", "rolled_back"] and revs[-1]["value"] == DEFAULT
    assert db.execute("SELECT by FROM mcs_profiles WHERE scope_digest=? AND revision=2", (scope,)).fetchone() == (
        "sentinel",)
    a, b = counts_now(db, scope)
    r = plasticity.regret_score(revs[0]["value"], (revs[0]["a"], revs[0]["b"]), (revs[1]["a"], revs[1]["b"]))
    assert r >= plasticity.ROLLBACK_AT_OR_ABOVE and (revs[1]["a"], revs[1]["b"]) == (a, b)
    p = next(p for p in proposals(db) if p["id"] == pid)
    if p["state"] == "rolled_back":                   # rolled back before its 64 readings: the history says who
        assert p["history"][-1]["by"] == "sentinel" and p["history"][-1]["reason"] == "regret"
    else:                                             # already retained (terminal): the revision alone says who
        assert p["state"] == "retained" and revs[0]["a"] + revs[0]["b"] + registry.ENVELOPE.retained <= a + b
    assert homeostasis.change_allowed(db, scope, t)["reason"] == "dwell"            # dwell first, then the cooldown
    for i in range(registry.ENVELOPE.dwell):
        w.add("room", "camera", root, 0)
    assert homeostasis.change_allowed(db, scope, t)["reason"] == "cooldown"
    for i in range(registry.ENVELOPE.cooldown - registry.ENVELOPE.dwell):
        w.add("room", "camera", root, 0)
    assert homeostasis.change_allowed(db, scope, t)["reason"] is None
    assert db.execute("SELECT count(*) FROM mcs_holds").fetchone()[0] == 0          # never a hold (7.10)


def test_registry_integrity_holds_everything_and_only_the_owner_resumes(tmp_path, monkeypatch):
    db, _ = world(tmp_path)
    monkeypatch.setattr(registry, "digest", lambda: "0" * 64)
    found = sentinel.check(db, T0 + 1000)
    assert [f.check for f in found] == ["registry_integrity"]
    assert sentinel.enforce(db, found, T0 + 1000) == {"holds": 1, "rolled_back": 0}
    assert sentinel.enforce(db, found, T0 + 1001) == {"holds": 0, "rolled_back": 0}     # not twice
    monkeypatch.undo()
    out = session(db, T0 + 1002)
    assert out["step"]["drafted"] == 0 and homeostasis.holds(db)[0]["reason"] == "registry_integrity"
    with pytest.raises(sqlite3.IntegrityError):
        with store.write(db):
            db.execute("UPDATE mcs_holds SET cleared_at=1, cleared_by='sentinel'")
    with pytest.raises(sqlite3.IntegrityError):
        with store.write(db):
            db.execute("DELETE FROM mcs_holds")


def test_a_second_reversal_is_refused_and_the_sentinel_holds_the_scope(tmp_path):
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    p = proposals(db)[0]
    scope, to = p["scope_digest"], p["to_index"]
    up = (to > DEFAULT) - (to < DEFAULT)
    allowed = homeostasis.change_allowed(db, scope, T0, to_index=DEFAULT - up)      # down after up: one change
    assert allowed["reversals"] == 1
    with store.write(db):                                # an ended row of the other direction, then the same again
        db.execute("UPDATE mcs_deficiencies SET measure=json_set(measure, '$.to_index', ?) WHERE scope_digest=?",
                   (DEFAULT - up, scope))
    lifecycle.decide(db, p["id"], "cancel", T0 + 1001, variant_name="V1")
    with store.write(db):
        db.execute("INSERT INTO mcs_proposals(id, content_key, capability, parameter, scope_digest, epoch_digest, "
                   "deficiency_id, from_index, to_index, rule_version, basis, state, outcome, history, created_at, "
                   "updated_at) SELECT 'mp_' || lower(hex(randomblob(16))), NULL, capability, parameter, scope_digest, "
                   "epoch_digest, deficiency_id, from_index, ?, rule_version, basis, 'drafted', NULL, '[]', ?, ? FROM "
                   "mcs_proposals WHERE id=?", (DEFAULT - up, T0 + 1002, T0 + 1002, p["id"]))
        last = db.execute("SELECT id FROM mcs_proposals WHERE state='drafted'").fetchone()[0]
        db.execute("UPDATE mcs_proposals SET state='withdrawn' WHERE id=?", (last,))
        db.execute("UPDATE mcs_deficiencies SET measure=json_set(measure, '$.to_index', ?) WHERE scope_digest=?",
                   (to, scope))
    refused = homeostasis.change_allowed(db, scope, T0, to_index=to)
    assert refused == refused | {"allowed": False, "reason": "reversals", "reversals": 2}
    found = [f for f in sentinel.check(db, T0 + 1003) if f.check == "reversals"]
    assert [f.scope for f in found] == [scope]
    sentinel.enforce(db, found, T0 + 1003)
    assert homeostasis.holds(db, scope)[0]["reason"] == "reversals"


# ---- the limits (7.9) -------------------------------------------------------------------------------------------------

def test_dwell_and_budget_count_every_proposal_row_of_the_segment(tmp_path):
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    p = proposals(db)[0]
    scope = p["scope_digest"]
    n = sum(counts_now(db, scope))
    rows = homeostasis.proposals(db, scope, 0)
    assert [r["position"] for r in rows] == [n]
    allowed = homeostasis.change_allowed(db, scope, T0, to_index=p["to_index"])
    assert allowed["in_window"] == 2 and allowed["allowed"]
    with store.write(db):
        lineage.end_proposals(db, {CAP: [p["id"]]})
    ended = homeostasis.proposals(db, scope, 0)
    assert [(r["state"], r["position"]) for r in ended] == [("ended", n)]
    assert homeostasis.change_allowed(db, scope, T0, to_index=p["to_index"])["in_window"] == 2


def test_the_owner_s_attention_caps_what_is_shown(tmp_path):
    db, w = world(tmp_path)
    assert homeostasis.attention(db, T0) == {"awaiting": 0, "shown": 0, "allowed": True}
    t = run_until(db, w, contracts.SUPPORTED)
    att = homeostasis.attention(db, t)
    raw = db.execute("SELECT count(*) FROM mcs_proposals WHERE state='supported'").fetchone()[0]
    assert att["awaiting"] == raw == att["shown"] and att["allowed"] == (raw < registry.ENVELOPE.awaiting)


def test_a_supported_proposal_expires_after_thirty_days(tmp_path):
    db, w = world(tmp_path)
    t = run_until(db, w, contracts.SUPPORTED)
    session(db, t + registry.ENVELOPE.expiry_days * 86_400 - 1)
    assert contracts.SUPPORTED in {p["state"] for p in proposals(db)}
    session(db, t + registry.ENVELOPE.expiry_days * 86_400 + 200)
    expired = [p for p in proposals(db) if p["state"] == "expired"]
    assert len(expired) == 2 and all(p["content_key"] is None for p in expired)
    # the key given up, the same value may be drafted again from the deficiency, with a new naming point (Correction 48)
    again = [p for p in proposals(db) if p["state"] != "expired"]
    assert all(p["state"] == "experimenting" and p["basis"]["forward_score"] == 0.0 for p in again)


# ---- the setting, the revert, Correction 47 ---------------------------------------------------------------------------

def applied_world(tmp_path):
    db, w = world(tmp_path)
    t = run_until(db, w, contracts.SUPPORTED)
    lifecycle.apply(db, approve_first(db, t), t, variant_name="V1")
    return db, w, t


def compute(db):
    out = beliefs.compute(db, "room")
    out.pop("state_version", None)
    return json.dumps(out, sort_keys=True)


def test_mode_off_resets_every_profile_and_withdraws_every_open_proposal(tmp_path):
    db, w, t = applied_world(tmp_path)
    before_apply = None
    store.set_config(db, {"mcs_plasticity": "off"}, t + 1)
    out = lifecycle.stand_down(db, t + 1, "setting_off", variant_name="V1")
    assert out == {"reset": 1, "withdrawn": 2, "closed": 1}   # at once (item H); the applied one's at its apply (Q10)
    assert sorted(db.execute("SELECT DISTINCT status, close_reason FROM mcs_deficiencies").fetchall()) == [
        ("closed", "applied"), ("closed", "setting_off")]
    assert {p["state"] for p in proposals(db)} == {"withdrawn"}
    assert {p["history"][-1]["reason"] for p in proposals(db)} == {"setting_off"}
    last = db.execute("SELECT state, value_index, by FROM mcs_profiles ORDER BY revision DESC LIMIT 1").fetchone()
    assert last == ("reset", DEFAULT, "lifecycle") and plasticity.profiles(db, "room") is before_apply
    assert lifecycle.stand_down(db, t + 2, "setting_off", variant_name="V1") == {"reset": 0, "withdrawn": 0,
                                                                                "closed": 0}


def test_a_reset_left_undone_is_done_by_the_next_step(tmp_path):
    db, w, t = applied_world(tmp_path)
    store.set_config(db, {"mcs_plasticity": "shadow"}, t + 1)       # a crash before the resets
    out = lifecycle.step(db, t + 2, variant_name="V1")
    assert out["reset"] == 1 and out["withdrawn"] == 2 and out["drafted"] == 0


def test_the_revert_resets_and_nothing_is_drafted_after_it(tmp_path):
    db, w, t = applied_world(tmp_path)
    out = lifecycle.revert(db, CAP, t + 1, reason="not_wanted", variant_name="V1")
    assert out["reset"] == 1 and not plasticity.active(db, CAP)
    feed(w, 30)
    assert session(db, t + 2)["step"]["drafted"] == 0
    with pytest.raises(Exception):
        lifecycle.revert(db, CAP, t + 3, reason="because", variant_name="V1")


def test_where_expired_readings_are_not_kept_open_proposals_end_and_nothing_is_drafted(tmp_path):
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    assert {p["state"] for p in proposals(db)} == {"experimenting"}
    store.set_config(db, {"consolidation": False}, T0 + 1001)
    out = session(db, T0 + 1002)["step"]
    assert not out["adapts"] and out["ended"] == 2 and "consolidation is off" in out["why"]
    assert {(p["state"], p["outcome"]) for p in proposals(db)} == {("ended", None)}
    assert dict(db.execute("SELECT event, n FROM mcs_counts"))["removed_by_expiry"] == 1
    feed(w, 40)
    assert session(db, T0 + 1003)["step"]["drafted"] == 0
    with closing(store.connect(db.execute("PRAGMA database_list").fetchone()[2])) as again:
        from neuroscifi.mcs import status
        view = status.plasticity_view(again, T0)
    assert view["adapts"] is False and any("does not run on this individual" in s for s in view["sentences"])


def test_nothing_is_drafted_unpromoted_or_in_shadow(tmp_path):
    for mode, promoted in (("propose", False), ("shadow", True), ("off", True)):
        (tmp_path / mode).mkdir()
        db, w = world(tmp_path / mode, mode=mode, promoted=promoted)
        out = session(db, T0 + 1000)
        assert out["step"]["drafted"] == 0 and proposals(db) == []


# ---- forgetting (3.3, Correction 46/47) ---------------------------------------------------------------------------------

def test_a_forget_of_a_scope_deletes_its_rows_and_ends_the_epoch_s_other_proposals(tmp_path):
    db, w, t = applied_world(tmp_path)
    p = next(p for p in proposals(db) if p["state"] == "applied")
    other = next(p for p in proposals(db) if p["state"] != "applied")
    gone = next(r for r in NOISY if lineage.digest(db, "room", "camera", r) == other["scope_digest"])
    governance.forget_camera(db, gone, t + 1)
    left = {q["id"]: q for q in proposals(db)}
    assert other["id"] not in left and left[p["id"]]["state"] == "ended" and left[p["id"]]["outcome"] == "supported"
    for table in ("mcs_deficiencies", "mcs_proposals", "mcs_profiles", "mcs_holds"):
        assert db.execute(f"SELECT count(*) FROM {table} WHERE scope_digest=?", (other["scope_digest"],)).fetchone() \
            == (0,)
    assert homeostasis.in_force(db, p["scope_digest"]) == p["to_index"]               # the profile stays
    assert lifecycle.rollback(db, p["scope_digest"], t + 2, variant_name="V1")["rolled_back"]             # by its scope (Correction 46)
    assert raw_bytes_free_of(db, gone.encode())


def raw_bytes_free_of(db, needle):
    rows = [r for table in ("mcs_deficiencies", "mcs_proposals", "mcs_profiles", "mcs_holds", "mcs_counts")
            for r in db.execute(f"SELECT * FROM {table}")]
    return needle not in json.dumps(rows).encode()


def test_a_forget_racing_a_step_loses_nothing_and_corrupts_nothing(tmp_path, monkeypatch):
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    path = db.execute("PRAGMA database_list").fetchone()[2]
    real = plasticity.table
    started = threading.Event()

    def slow(db_, *, variant_name):
        started.set()
        time.sleep(0.4)
        return real(db_, variant_name=variant_name)
    monkeypatch.setattr(plasticity, "table", slow)
    errors = []

    def forget():
        started.wait(5)
        with closing(store.open_existing(path, graph_migration=False)) as other:
            try:
                governance.forget_camera(other, NOISY[0], T0 + 1001)
            except Exception as exc:                                      # noqa: BLE001 - reported below
                errors.append(exc)
    thread = threading.Thread(target=forget)
    thread.start()
    feed(w, 20)
    lifecycle.step(db, T0 + 1002, variant_name="V1")
    thread.join()
    monkeypatch.setattr(plasticity, "table", real)
    assert errors == []
    gone = lineage.digest(db, "room", "camera", NOISY[0])
    assert all(p["scope_digest"] != gone for p in proposals(db))
    assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    session(db, T0 + 1003)                                                # and the next pass runs cleanly


# ---- promotion (12.4) -------------------------------------------------------------------------------------------------

def verified(seen, ok=True, refused=None):
    """A stand-in for promotion.verify (the promotion agent tests the ledger checks in tests/mcs/test_promotion.py):
    records its arguments and returns its documented shape."""
    def verify(ledger_path, result, *, report=None, package=None):
        seen.append((ledger_path, result, report, package))
        return {"ok": ok, "refused": refused, "look": "M1-L1", "result_line": 4, "replication_line": 8,
                "pinned_files": 18, "report": report}
    return verify


def test_promote_takes_promotion_s_verdict_and_writes_no_digest(tmp_path, monkeypatch):
    from neuroscifi.mcs import promotion
    db = create(tmp_path / "p.sqlite", observe=False)
    assert lifecycle.verify is promotion.verify and lifecycle.REFUSED is promotion.REFUSED
    seen = []
    monkeypatch.setattr(promotion, "verify", verified(seen, ok=False, refused="result"))
    with pytest.raises(Exception, match=re.escape(promotion.REFUSED["result"][:40])):
        lifecycle.promote(db, CAP, tmp_path / "ledger.jsonl", "d" * 64, T0, variant_name="V1", report="r.json")
    assert seen == [(tmp_path / "ledger.jsonl", "d" * 64, "r.json", None)] and strategies.ledger(db, capability=CAP) == []
    with pytest.raises(Exception, match=re.escape(promotion.REFUSED["capability"][:40])):
        lifecycle.promote(db, "other", tmp_path / "ledger.jsonl", "d" * 64, T0, variant_name="V1")
    monkeypatch.setattr(promotion, "verify", verified(seen))
    out = lifecycle.promote(db, CAP, tmp_path / "ledger.jsonl", "d" * 64, T0, variant_name="V1")
    assert out["promoted"] and out["result_line"] == 4 and out["replication_line"] == 8
    row = strategies.ledger(db, capability=CAP, limit=1)[0]
    assert row["decision"] == "retain" and row["level"] == 2 and "d" * 64 not in json.dumps(row)
    assert store.config(db).mcs_plasticity == "off"                  # a promotion changes no setting (12.3)
    assert lifecycle.promote(db, CAP, tmp_path / "ledger.jsonl", "d" * 64, T0, variant_name="V1")["already"]


def test_the_same_look_promotes_again_after_a_revert_and_a_second_revert_writes_no_row(tmp_path, monkeypatch):
    from neuroscifi.mcs import promotion
    db, w, t = applied_world(tmp_path)
    monkeypatch.setattr(promotion, "verify", verified([]))
    first = lifecycle.revert(db, CAP, t + 1, reason="not_wanted", variant_name="V1")
    assert first["already"] is False and first["ledger_id"] and first["reset"] == 1
    again = lifecycle.revert(db, CAP, t + 2, reason="not_wanted", variant_name="V1")
    assert again == {"ledger_id": None, "already": True, "reset": 0, "withdrawn": 0, "closed": 0}
    assert [r["decision"] for r in strategies.ledger(db, capability=CAP)].count("revert") == 1
    # Correction 48 Q6: the same look may promote again on the owner's command; both rows stay
    assert lifecycle.promote(db, CAP, "ledger", "d" * 64, t + 3, variant_name="V1")["promoted"]
    decisions = [r["decision"] for r in strategies.ledger(db, capability=CAP)]
    assert decisions.count("retain") == 2 and decisions.count("revert") == 1
    assert plasticity.profiles(db, "room") is None                    # the reset stays: nothing comes back into force


def test_a_promotion_writes_the_resets_a_restore_left_pending_first(tmp_path, monkeypatch):
    from neuroscifi.mcs import promotion
    db, w, t = applied_world(tmp_path)
    monkeypatch.setattr(promotion, "verify", verified([]))
    promote_row(db, "revert", t + 1)                              # killed here: the resets never ran
    order = []
    real = lifecycle._stand_down
    monkeypatch.setattr(lifecycle, "_stand_down", lambda *a, **k: order.append("resets") or real(*a, **k))
    real_record = strategies.record
    monkeypatch.setattr(strategies, "record", lambda *a, **k: order.append(k["decision"]) or real_record(*a, **k))
    assert lifecycle.promote(db, CAP, "ledger", "d" * 64, t + 2, variant_name="V1")["promoted"]
    assert order == ["resets", "retain"] and plasticity.profiles(db, "room") is None



def every_value(db):
    names = [n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    return [str(v) for t in names for r in db.execute(f"SELECT * FROM {t}") for v in r if v is not None]


def test_the_lifecycle_s_rows_go_with_a_forget_and_stay_gone_after_a_restore(tmp_path):
    from neuroscifi.instance import checkpoints
    db, w, t = applied_world(tmp_path)
    path = db.execute("PRAGMA database_list").fetchone()[2]
    archive = checkpoints.create(db, path, tmp_path / "cps", t + 1)
    p = next(p for p in proposals(db) if p["state"] == "applied")
    root = next(r for r in NOISY if lineage.digest(db, "room", "camera", r) == p["scope_digest"])
    planted = {p["scope_digest"], p["id"], p["deficiency_id"]}
    governance.forget_camera(db, root, t + 2)
    assert not [v for v in every_value(db) if any(n in v for n in planted) or root in v]
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", t + 3)
    with closing(store.connect(tmp_path / "restored.sqlite")) as copy:
        assert not [v for v in every_value(copy) if any(n in v for n in planted) or root in v]
        assert plasticity.profiles(copy, "room") is None


def test_where_nothing_is_applied_every_belief_and_decision_is_the_twin_s_without_mcs(tmp_path):
    from neuroscifi.instance import executive
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    db, w = world(tmp_path / "a")
    twin = create(tmp_path / "b" / "individual.sqlite", observe=False)
    tw = World(twin)
    evidence.start_epoch(twin, "room", T0)
    feed(tw, 60)
    t = T0 + 1000
    for _ in range(4):
        session(db, t)
        feed(w, 20)
        feed(tw, 20)
        t += 100
    assert {p["state"] for p in proposals(db)} == {contracts.SUPPORTED}           # shown, nothing applied
    assert compute(db) == compute(twin)
    for record in (False,):
        mine, theirs = (executive.decide(x, "room", t, record=record) for x in (db, twin))
        mine.pop("state_version", None)
        theirs.pop("state_version", None)
        assert mine == theirs


def test_every_profile_transition_records_its_belief_revision_and_closes_what_it_supersedes(tmp_path):
    db, w, t = applied_world(tmp_path)
    causes = [c for (c,) in db.execute("SELECT cause FROM belief_revisions WHERE cause LIKE 'mcs:profile:%'")]
    assert causes == ["mcs:profile:r1"]
    scope = next(p["scope_digest"] for p in proposals(db) if p["state"] == "applied")
    with store.write(db):
        db.execute("INSERT INTO pending(epoch, kind, scope, question, created_at) VALUES('room','ask','camera:nowhere',"
                   "'q?',?)", (t,))
    seen, real = [], executive.close_superseded
    wanted_before = executive.wanted(db, "room")

    def spy(db_, epoch, now, cause, before):
        seen.append((cause, before))
        return real(db_, epoch, now, cause, before)
    executive.close_superseded = spy
    try:
        lifecycle.rollback(db, scope, t + 1, variant_name="V1")
    finally:
        executive.close_superseded = real
    assert seen == [((2, "rolled back"), wanted_before)]     # `before` read under the old terms (7.12 repair 1)
    # not wanted before either: closed as the policy would close it, not as a model change
    assert db.execute("SELECT resolution FROM pending").fetchone()[0].startswith("resolved by evidence:")
    assert [c for (c,) in db.execute("SELECT cause FROM belief_revisions WHERE cause LIKE 'mcs:profile:%' ORDER BY id")
            ] == ["mcs:profile:r1", "mcs:profile:r2"]


# ---- Correction 48 ----------------------------------------------------------------------------------------------------

def test_every_terminal_transition_gives_up_its_content_key(tmp_path):
    db, w = world(tmp_path)
    t = run_until(db, w, contracts.SUPPORTED)
    first, second = [p["id"] for p in proposals(db)]
    lifecycle.decide(db, first, "reject", t, reason="not_now", variant_name="V1")
    lifecycle.decide(db, second, "cancel", t, variant_name="V1")
    assert [p["content_key"] for p in proposals(db)] == [None, None]


def test_the_sentinel_decides_regret_exactly_as_the_reference_over_the_exact_sweeps():
    """Every value applied, counts at apply up to 24 and up to 24 + 4 readings since (the review's exact sweep of the
    regret check), the band's limit family (0.05 applied, an agreeing run of 13 to 40, then three disagreements), and
    a random wide set: the statistic equal to the last bit, and so the decision."""
    import random
    cases = [(i, (a0, b0), (a0 + x, b0 + y)) for i in range(len(plasticity.GRID)) for a0 in range(0, 25, 3)
             for b0 in range(0, 25, 4) for x in range(5) for y in range(5)]
    cases += [(0, (0, run), (3, run)) for run in range(13, 41)]
    rng = random.Random(48)
    for _ in range(20000):
        a0, b0 = rng.randrange(10**6), rng.randrange(10**6)
        cases.append((rng.randrange(5), (a0, b0), (a0 + rng.randrange(10**4), b0 + rng.randrange(10**4))))
    for applied, at, now in cases:
        r = sentinel.regret_score(applied, at, now)
        assert r == plasticity.regret_score(applied, at, now)
        assert (r >= sentinel.THRESHOLDS.rollback_at_or_above) == plasticity.regret(applied, at, now)
    assert all(plasticity.regret(0, (0, run), (3, run)) for run in range(13, 41))      # the limit family rolls back


def test_a_registry_integrity_hold_also_rolls_back_every_profile_in_force(tmp_path, monkeypatch):
    db, w, t = applied_world(tmp_path)
    scope = next(p["scope_digest"] for p in proposals(db) if p["state"] == "applied")
    monkeypatch.setattr(registry, "digest", lambda: "0" * 64)
    out = sentinel.enforce(db, sentinel.check(db, t), t + 1)
    assert out == {"holds": 1, "rolled_back": 1}
    assert db.execute("SELECT state, value_index, by FROM mcs_profiles WHERE scope_digest=? ORDER BY revision DESC "
                      "LIMIT 1", (scope,)).fetchone() == ("rolled_back", DEFAULT, "integrity")      # Correction 48 Q5
    assert plasticity.profiles(db, "room") is None
    p = next(p for p in proposals(db) if p["scope_digest"] == scope and p["state"] == "rolled_back")
    assert p["history"][-1]["by"] == "sentinel" and "reason" not in p["history"][-1]
    # not a regret: no cooldown follows it, and it is not counted toward the regret exclusion
    allowed = homeostasis.change_allowed(db, scope, t + 2)
    assert allowed["since_rollback"] is None and allowed["reason"] != "cooldown"
    assert p["to_index"] not in plasticity.exclusions(db, scope, 0)


def test_a_crash_between_off_and_its_resets_never_brings_a_stale_profile_back(tmp_path, capsys):
    from neuroscifi.cli import main
    db, w, t = applied_world(tmp_path)
    path = db.execute("PRAGMA database_list").fetchone()[2]
    store.set_config(db, {"mcs_plasticity": "off"}, t + 1)        # killed here: the resets never ran
    db.close()
    assert main(["mcs", "mode", "propose", "--db", path]) == 0
    with closing(store.connect(path)) as again:
        assert again.execute("SELECT state, value_index FROM mcs_profiles ORDER BY revision DESC LIMIT 1").fetchone() \
            == ("reset", DEFAULT)
        assert plasticity.profiles(again, "room") is None
        assert again.execute("SELECT count(*) FROM mcs_proposals WHERE state IN ('drafted','experimenting',"
                             "'supported','approved','applied')").fetchone() == (0,)


def test_a_crash_between_a_revert_and_its_resets_is_caught_before_a_promotion(tmp_path):
    db, w, t = applied_world(tmp_path)
    promote_row(db, "revert", t + 1)                              # killed here: the resets never ran
    assert lifecycle.pending_resets(db, t + 2, variant_name="V1") == {"reset": 1, "withdrawn": 2, "closed": 1}   # Q10
    promote_row(db, "retain", t + 3)
    assert plasticity.profiles(db, "room") is None
