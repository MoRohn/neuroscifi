"""M1's lifecycle, round 5 of lane 4-C: what the critic's second rulings (Correction 48, c48 RULINGS_2) require of it:
the owner's interface (waiting's lapsed / room / overdue, the refusal sentences true as the owner reads them), the
draft-time guard after a regret rollback (Q5), an applied proposal at a segment end (Q18), the deficiency closed at
the apply (Q10), the decided outcome stored apart from the running score (Q1), the regression tests Q3, Q4, Q9
and Q17 name, and no deficiency opened where the scope is held or change_allowed refuses (Q2) or while the mechanism
is not active (Q11)."""
import json
import secrets
import sqlite3

import pytest

from neuroscifi.instance import beliefs, evidence, store
from neuroscifi.instance.errors import Conflict
from neuroscifi.mcs import contracts, diagnose, homeostasis, lifecycle, lineage, plasticity, registry, sentinel
from _ledger_world import T0, World, create
from test_lifecycle import CAP, applied_world, approve_first, feed, promote_row, proposals, run_until, session, world
from test_lifecycle_r3 import apply_with, copy_of, fill, hold, resume, scope_root, table_with
from test_lifecycle_r3 import advance as advance_with
from test_lifecycle_r4 import clear_hold, put_hold, tuned_desk

V = "V1"
DAY = 86_400.0
SUPPORTED = contracts.SUPPORTED


def one(db, pid):
    return next(p for p in proposals(db) if p["id"] == pid)


def row_of(db, pid, now=None):
    return next(r for r in lifecycle.waiting(db, now) if r["id"] == pid)


def shown_at(db, pid):
    return [h["at"] for h in one(db, pid)["history"] if h["state"] == SUPPORTED][-1]


# ---- item 0: the owner's interface ------------------------------------------------------------------------------------

def test_waiting_says_lapsed_room_and_overdue_as_approve_and_the_pass_read_them(tmp_path):
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = next(p["id"] for p in proposals(db) if p["state"] == SUPPORTED)
    at = shown_at(db, pid)
    row = row_of(db, pid)
    assert (row["lapsed"], row["room"], row["overdue"]) == (False, True, None)
    assert row_of(db, pid, at + 30 * DAY - 0.001)["overdue"] is False
    assert row_of(db, pid, at + 30 * DAY)["overdue"] is True          # approve refuses from exactly then
    with pytest.raises(Conflict):
        lifecycle.decide(db, pid, "approve", at + 30 * DAY, variant_name=V)
    # an approval: overdue counts from the approval, not from the showing
    approved = approve_first(db, t + 10)
    assert row_of(db, approved, t + 10 + 30 * DAY - 0.001)["overdue"] is False
    assert row_of(db, approved, t + 10 + 30 * DAY)["overdue"] is True
    # lapsed: consolidation off and on again after it was drafted, as approve and apply read it
    store.set_config(db, {"consolidation": False}, t + 11)
    store.set_config(db, {"consolidation": True}, t + 12)
    assert row_of(db, approved)["lapsed"] is True
    assert lifecycle.apply(db, approved, t + 13, variant_name=V)["why"] == lifecycle.LAPSED


def test_room_is_the_test_approve_makes_before_it_refuses(tmp_path):
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = next(p["id"] for p in proposals(db) if p["state"] == SUPPORTED)
    fill(db, pid, 3 * lifecycle.TERMINAL_ROOM + 10)
    assert row_of(db, pid)["room"] is True
    fill(db, pid, 2 * lifecycle.TERMINAL_ROOM + 10)
    assert row_of(db, pid)["room"] is False
    with pytest.raises(Conflict) as refused:
        lifecycle.decide(db, pid, "approve", t, variant_name=V)
    assert str(refused.value) == lifecycle.TOO_MANY.format(pid=pid)
    assert f"`nsf mcs cancel {pid}`" in str(refused.value) and "ID`" not in str(refused.value)
    assert lifecycle.decide(db, pid, "cancel", t, variant_name=V)["state"] == "withdrawn"   # the command it names works


def test_the_refusal_sentences_are_true_as_the_owner_reads_them(tmp_path):
    for why in diagnose.KEEPS_NOT.values():          # one colon, the reason's own: no "now: ...: ..."
        said = lifecycle.NOT_KEPT.format(why=why)
        assert why in said and said.count(":") == why.count(":")
    assert "`nsf mcs session --once`" in lifecycle.NOT_ACTIVE
    assert lifecycle.NOT_ACTIVE.replace("cannot be approved", "").count("approved") == 0   # never approved
    assert "has expired" not in lifecycle.EXPIRED_UNDECIDED and "`nsf mcs session --once`" in lifecycle.EXPIRED_UNDECIDED
    assert "{pid}" in lifecycle.TOO_MANY and "ID`" not in lifecycle.TOO_MANY


def test_an_undecided_suggestion_past_its_days_stays_supported_until_a_pass_not_held_ends_it_as_said(tmp_path):
    db, w = world(tmp_path)
    run_until(db, w, SUPPORTED)
    pid = next(p["id"] for p in proposals(db) if p["state"] == SUPPORTED)
    at = shown_at(db, pid)
    hold(db, at + 1)
    with pytest.raises(Conflict) as refused:
        lifecycle.decide(db, pid, "approve", at + 31 * DAY, variant_name=V)
    assert str(refused.value) == lifecycle.EXPIRED_UNDECIDED and one(db, pid)["state"] == SUPPORTED
    session(db, at + 31 * DAY)                        # on hold: not ended
    assert one(db, pid)["state"] == SUPPORTED
    resume(db, at + 32 * DAY)
    session(db, at + 32 * DAY)                        # the first pass not on hold ends it, as expired
    assert one(db, pid)["state"] == "expired" and row_of(db, pid, at + 99 * DAY)["overdue"] is False


def test_the_state_words_for_expired_and_ended_are_true_of_every_way_there(tmp_path):
    expired, ended = lifecycle.STATE_WORDS["expired"], lifecycle.STATE_WORDS["ended"]
    assert "approved" in expired and "decided" in expired          # an approval not used expires too (Q2)
    assert "removed" in ended and "stopped being kept" in ended     # a forget or an expiry; consolidation off
    assert "before it was decided" not in ended                      # an applied proposal can end too
    # consolidation off: the pass ends every open proposal although no reading left
    db, w = world(tmp_path)
    run_until(db, w, SUPPORTED)
    store.set_config(db, {"consolidation": False}, T0 + 5000)
    session(db, T0 + 5001)
    assert {p["state"] for p in proposals(db)} == {"ended"}


# ---- item 1: no draft from a deficiency opened before a regret rollback of its scope (Q5) ------------------------------

def open_deficiency(db, scope, to_index, now):
    """The scope's open deficiency, or one inserted as the sweep writes it (counts now, the current state version)."""
    found = db.execute("SELECT id FROM mcs_deficiencies WHERE scope_digest=? AND status='open'", (scope,)).fetchone()
    if found:
        return found[0]
    row = plasticity.table(db, variant_name=V)["scopes"][scope]
    ident = contracts.DEFICIENCY_ID_PREFIX + secrets.token_hex(contracts.DEFICIENCY_ID_HEX // 2)
    with store.write(db):
        db.execute("INSERT INTO mcs_deficiencies(id, capability, scope_digest, epoch_digest, criterion, measure, "
                   "opened_at, opened_state_version, status) VALUES(?,?,?,?,?,?,?,?,'open')",
                   (ident, CAP, scope, row.epoch, contracts.DEFICIENCY_CRITERIA[0],
                    json.dumps({"a": row.a, "b": row.b, "segment_start": row.segment_start, "to_index": to_index,
                                "variant": V}, separators=(",", ":")), now, store.state_version(db)))
    return ident


def test_a_step_without_a_sweep_past_the_cooldown_drafts_nothing_from_a_deficiency_older_than_a_regret_rollback(
        tmp_path):
    db, w, t = applied_world(tmp_path)
    pid = next(p["id"] for p in proposals(db) if p["state"] == "applied")
    scope, to = one(db, pid)["scope_digest"], one(db, pid)["to_index"]
    old = open_deficiency(db, scope, to, t + 1)
    rev = homeostasis.revisions(db, scope)[-1]
    assert sentinel.enforce(db, [sentinel.Finding("regret", None, scope, 9.0, 1.0, rev["revision"], rev["value"])],
                            t + 2) == {"holds": 0, "rolled_back": 1}
    assert to not in plasticity.exclusions(db, scope, 0)          # one regret rollback does not exclude the value
    root = scope_root(db, scope)
    for k in range(registry.ENVELOPE.cooldown + 8):
        w.add("room", "camera", root, int(k % 3 == 0))
        lifecycle.step(db, t + 3 + k, variant_name=V)             # no sweep: the old deficiency stays open
    assert homeostasis.change_allowed(db, scope, t + 99)["allowed"]
    assert db.execute("SELECT status FROM mcs_deficiencies WHERE id=?", (old,)).fetchone() == ("open",)
    assert [p for p in proposals(db) if p["deficiency_id"] == old and p["id"] != pid] == []
    with store.write(db):
        assert lifecycle.draft(db, old, t + 99, table=plasticity.table(db, variant_name=V), variant_name=V) is None
    diagnose.sweep(db, t + 99, variant_name=V,                    # the sweep closes it `rolled_back` (Q4, Q5)
                   closed=lifecycle.closed_to_opening(db, t + 99))
    assert db.execute("SELECT status, close_reason FROM mcs_deficiencies WHERE id=?", (old,)).fetchone() == (
        "closed", "rolled_back")
    # a deficiency opened after the rollback is drafted from (the guard reads the opening, not the scope's past)
    db.execute("DELETE FROM mcs_deficiencies WHERE scope_digest=? AND status='open'", (scope,))
    new = open_deficiency(db, scope, to, t + 100)
    with store.write(db):
        assert lifecycle.draft(db, new, t + 100, table=plasticity.table(db, variant_name=V), variant_name=V)


# ---- item 2: an applied proposal at the end of its segment is reset and withdrawn (Q18) --------------------------------

def confirm_change(db, w, root, t, *, channel="camera", epoch="room"):
    """A confirmed change of the scope (its segment starts again), as the owner's confirmation writes it."""
    seq = w.add(epoch, channel, root, 0)
    with store.write(db):
        db.execute("INSERT INTO changepoints(epoch, scope, since_seq, pending_id, created_at, confirmed) "
                   "VALUES(?, ?, ?, NULL, ?, 1)", (epoch, beliefs.scope_of(channel, root), seq - 40, t))


def applied_scope(tmp_path):
    db, w, t = applied_world(tmp_path)
    pid = next(p["id"] for p in proposals(db) if p["state"] == "applied")
    scope = one(db, pid)["scope_digest"]
    return db, w, t, pid, scope, scope_root(db, scope)


def latest_revision(db, scope):
    return db.execute("SELECT revision, value_index, state, by, proposal_id FROM mcs_profiles WHERE scope_digest=? "
                      "ORDER BY revision DESC LIMIT 1", (scope,)).fetchone()


@pytest.mark.parametrize("order", ["change_then_session", "sentinel_alone_then_session", "session_then_change"])
def test_an_applied_proposal_whose_segment_ended_is_reset_by_the_lifecycle_and_withdrawn_never_retained(
        tmp_path, order):
    db, w, t, pid, scope, root = applied_scope(tmp_path)
    assert plasticity.profiles(db, "room")
    if order == "session_then_change":
        session(db, t + 1)
        assert one(db, pid)["state"] == "applied"
    confirm_change(db, w, root, t + 2)
    for k in range(registry.ENVELOPE.retained + 6):     # enough readings of the new segment to retain it, as was
        w.add("room", "camera", root, int(k % 20 == 0))  # the readings favour the default (a regret would follow)
    if order == "sentinel_alone_then_session":            # a command's check outside a session does not take it first
        now_row = plasticity.table(db, variant_name=V)["scopes"][scope]
        assert sentinel.regret_score(one(db, pid)["to_index"], (0, 0), (now_row.a, now_row.b)) >= \
            sentinel.THRESHOLDS.rollback_at_or_above
        sentinel.enforce(db, sentinel.check(db, t + 3), t + 3)
        assert latest_revision(db, scope)[2] == "applied"
    version = store.state_version(db)
    out = session(db, t + 4)
    p = one(db, pid)
    assert p["state"] == "withdrawn" and p["history"][-1]["reason"] == "segment_ended"
    assert p["history"][-1]["by"] == "system" and out["step"]["moved"].get("withdrawn", 0) >= 1
    revision, value, state, by, named = latest_revision(db, scope)
    assert (value, state, by, named) == (lifecycle.DEFAULT, "reset", "lifecycle", pid)
    assert [r["state"] for r in homeostasis.revisions(db, scope)] == ["applied", "reset"]   # no regret rollback
    row = plasticity.table(db, variant_name=V)["scopes"][scope]
    assert homeostasis.revisions(db, scope)[-1]["segment_start"] == row.segment_start > 0
    assert scope not in {lineage.digest(db, "room", c, r) for c, r in (plasticity.profiles(db, "room") or {})}
    assert store.state_version(db) > version
    allowed = homeostasis.change_allowed(db, scope, t + 5, row=row)
    assert allowed["since_rollback"] is None and allowed["since_revision"] == 0 and allowed["reason"] == "dwell"
    assert "retained" not in {h["state"] for h in p["history"]}


def test_a_question_opened_under_the_ended_profile_closes_by_model_change(tmp_path):
    db, scope, asked, stray = tuned_desk(tmp_path, False)
    from _ledger_world import PARTNER
    # a change confirmed early in the partner's readings: under the profile in force the policy still wants the
    # question then (a later one leaves too few readings to want it, and the question is resolved by evidence)
    seq = [s for (s,) in db.execute("SELECT seq FROM evidence WHERE epoch='desk' AND channel='word' AND root=? "
                                    "ORDER BY seq", (PARTNER,))][3] + 1
    with store.write(db):
        db.execute("INSERT INTO changepoints(epoch, scope, since_seq, pending_id, created_at, confirmed) "
                   "VALUES('desk', ?, ?, NULL, ?, 1)", (beliefs.scope_of("word", PARTNER), seq - 1, T0 + 200))
    lifecycle.step(db, T0 + 300, variant_name=V)
    revision, value, state, by, _ = latest_revision(db, scope)
    assert (state, by) == ("reset", "lifecycle")
    got = dict(db.execute("SELECT id, resolution FROM pending WHERE id IN (?,?)", (asked, stray)).fetchall())
    assert got[asked] == f"closed by model change: noise profile revision {revision} reset (reversible)"


def test_reset_and_withdrawal_are_one_transaction(tmp_path, monkeypatch):
    db, w, t, pid, scope, root = applied_scope(tmp_path)
    confirm_change(db, w, root, t + 2)
    real = lifecycle._move

    def crash(db_, p, state, now, **kw):
        if state == "withdrawn":
            raise RuntimeError("killed between the reset and the withdrawal")
        return real(db_, p, state, now, **kw)
    monkeypatch.setattr(lifecycle, "_move", crash)
    with pytest.raises(RuntimeError):
        lifecycle.step(db, t + 3, variant_name=V)
    assert one(db, pid)["state"] == "applied" and latest_revision(db, scope)[2] == "applied"   # nothing of it kept
    monkeypatch.setattr(lifecycle, "_move", real)
    lifecycle.step(db, t + 4, variant_name=V)
    assert one(db, pid)["state"] == "withdrawn" and latest_revision(db, scope)[2] == "reset"


def staged(tmp_path, state):
    """A proposal in `state` (an experimenting one with F 0, one past the lower bound, supported, approved, applied)."""
    db, w = world(tmp_path)
    if state.startswith("experimenting"):
        session(db, T0 + 1000)
        pid = proposals(db)[0]["id"]
        if state == "experimenting_refuted":
            with store.write(db):
                db.execute("UPDATE mcs_proposals SET basis=json_set(basis, '$.forward_score', -5.0, '$.due', "
                           "'unsupported', '$.due_f', -5.0) WHERE id=?", (pid,))
        return db, pid, T0 + 1000
    t = run_until(db, w, SUPPORTED)
    pid = next(p["id"] for p in proposals(db) if p["state"] == SUPPORTED)
    if state in ("approved", "applied"):
        lifecycle.decide(db, pid, "approve", t, variant_name=V)
    if state == "applied":
        assert lifecycle.apply(db, pid, t, variant_name=V)["applied"]
    return db, pid, t


WHEN_CLOSED = {"experimenting": "inconclusive", "experimenting_refuted": "unsupported", "supported": "withdrawn",
               "approved": "withdrawn", "applied": "applied"}


@pytest.mark.parametrize("state", sorted(WHEN_CLOSED))
@pytest.mark.parametrize("reason", [r for r in contracts.DEFICIENCY_CLOSE_REASONS if r != "applied"])   # Q10: the apply's own
def test_a_closed_deficiency_ends_its_proposal_as_the_ruling_s_table_says(tmp_path, state, reason):
    db, pid, t = staged(tmp_path, state)
    with store.write(db):
        db.execute("UPDATE mcs_deficiencies SET status='closed', close_reason=?, closed_at=max(?, opened_at) "
                   "WHERE id=? AND status='open'", (reason, t + 1, one(db, pid)["deficiency_id"]))
    lifecycle.step(db, t + 2, variant_name=V)
    assert one(db, pid)["state"] == WHEN_CLOSED[state]


# ---- item 3: the apply closes its deficiency `applied` (Q10) -----------------------------------------------------------

def test_the_apply_closes_its_deficiency_in_its_own_transaction(tmp_path, monkeypatch):
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = approve_first(db, t)
    did = one(db, pid)["deficiency_id"]
    real = lifecycle._model_changed

    def crash(*a, **k):
        raise RuntimeError("killed after the close, before the model change")
    monkeypatch.setattr(lifecycle, "_model_changed", crash)
    with pytest.raises(RuntimeError):
        lifecycle.apply(db, pid, t + 1, variant_name=V)
    assert db.execute("SELECT status FROM mcs_deficiencies WHERE id=?", (did,)).fetchone() == ("open",)
    assert one(db, pid)["state"] == "approved" and db.execute("SELECT count(*) FROM mcs_profiles").fetchone() == (0,)
    monkeypatch.setattr(lifecycle, "_model_changed", real)
    assert lifecycle.apply(db, pid, t + 2, variant_name=V)["applied"]
    assert db.execute("SELECT status, close_reason, closed_at FROM mcs_deficiencies WHERE id=?", (did,)).fetchone() \
        == ("closed", "applied", t + 2)
    assert one(db, pid)["state"] == "applied"                   # the closing does not touch the applied proposal


def test_after_retained_odds_between_the_gates_draft_nothing_and_a_new_deficiency_opens_only_above_ln4(tmp_path):
    """The looser gate Q10 closes: as built before it, the old deficiency stayed open, was re-named once its proposal
    was retained, and a further move was drafted from odds anywhere above beta against the new value."""
    db, w, t, pid, scope, root = applied_scope(tmp_path)
    old = one(db, pid)["deficiency_id"]
    assert db.execute("SELECT close_reason FROM mcs_deficiencies WHERE id=?", (old,)).fetchone() == ("applied",)

    def odds():
        return plasticity.table(db, variant_name=V)["scopes"][scope].posterior.log_odds

    def feed_in_band():        # none of 4 disagreeing lowers the odds by about 0.53, 2 of 4 raises them about as much
        lower = odds() > 0.7
        for i in range(4):
            w.add("room", "camera", root, 0 if lower else int(i < 2))

    def others():
        return db.execute("SELECT count(*) FROM mcs_deficiencies WHERE scope_digest=? AND id != ?",
                          (scope, old)).fetchone()[0]

    in_band = k = 0
    while k < 30 or one(db, pid)["state"] != "retained":       # through the retained move and well past it
        feed_in_band()
        k += 1
        t += 10
        before, opened = odds(), others()
        session(db, t)
        assert k < 80 and (k <= 2 or before <= plasticity.OPENS_ABOVE)     # the first two within the dwell
        if before > plasticity.CLOSES_AT_OR_BELOW:
            in_band += one(db, pid)["state"] == "retained"
            assert others() == opened == 0                          # nothing opens between the gates
        assert [p["id"] for p in proposals(db) if p["scope_digest"] == scope] == [pid]   # nothing drafted
    assert in_band >= 6
    while True:                                                 # now well above ln 4 + beta: a new one, its own id
        for i in range(4):
            w.add("room", "camera", root, 1)
        t += 10
        before = odds()
        session(db, t)
        new = db.execute("SELECT id FROM mcs_deficiencies WHERE scope_digest=? AND id != ?", (scope, old)).fetchall()
        if new:
            assert before > plasticity.OPENS_ABOVE and len(new) == 1
            break


# ---- item 4: the decided outcome stored apart from the running score (Q1) ---------------------------------------------

def test_a_pause_or_a_full_attention_with_an_unclear_pass_inside_leaves_the_apply_s_f_as_without_the_wait(tmp_path):
    """The ruling's test (p4_steer extended): the same readings and passes with no wait, with the owner's pause, and
    with the owner's attention full, one pass in the middle of the wait not clear (suspected). The outcome is the same
    in all three, and the F the apply re-checks, and its verdict, equal the no-wait run's; the wait's clear readings
    are in it (round 4 dropped every reading of the wait after one unclear pass)."""
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    pid = proposals(db)[0]["id"]
    p = one(db, pid)
    scope = p["scope_digest"]
    runs = {name: copy_of(db, tmp_path / f"{name}.sqlite") for name in ("plain", "paused", "attention")}
    hold(runs["paused"], T0 + 1001)
    full = {"awaiting": 2, "shown": 0, "allowed": False}
    a, b = p["basis"]["a"], p["basis"]["b"]
    written, crossed_f = {}, {}
    for k in range(1, 12):
        now = T0 + 1001 + k
        a, b = a + 6, b + 6                               # half disagreeing: the candidate's higher error wins
        if k == 8:
            resume(runs["paused"], now - 0.5)
        table = table_with(db, scope, a=a, b=b, suspected=(k == 5))
        for name, run in runs.items():
            if one(run, pid)["state"] not in ("experimenting", SUPPORTED):
                continue
            with store.write(run):
                state = lifecycle.advance(run, pid, now, table=table, variant_name=V,
                                          attention=full if name == "attention" and k < 9 else None)
            basis = one(run, pid)["basis"]
            if "due" in basis:
                crossed_f.setdefault(name, basis["due_f"])
            if state == SUPPORTED and name not in written:
                written[name] = k
    assert written["plain"] < 5 < written["paused"] == 8 and written["attention"] == 9
    assert crossed_f["paused"] == crossed_f["attention"]          # decided at the same pass, with the same F
    final = table_with(db, scope, a=a + 6, b=b + 6)
    verdicts = {}
    for name, run in runs.items():
        lifecycle.decide(run, pid, "approve", T0 + 1100, variant_name=V)
        verdicts[name] = (apply_with(run, pid, T0 + 1101, final), one(run, pid)["basis"]["forward_score"])
    assert verdicts["paused"] == verdicts["attention"] == verdicts["plain"]
    assert verdicts["plain"][1] > crossed_f["paused"]               # the wait's clear readings are counted


def test_a_decided_test_cannot_be_decided_again(tmp_path):
    """Q1 refuses re-deciding: once `due` is set it alone decides, whatever F does after, and the file refuses a
    change of it (migration 26)."""
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    pid = proposals(db)[0]["id"]
    scope = one(db, pid)["scope_digest"]
    hold(db, T0 + 1001)
    a, b = one(db, pid)["basis"]["a"], one(db, pid)["basis"]["b"]
    advance_with(db, pid, T0 + 1002, table_with(db, scope, a=a + 60, b=b + 60))   # crosses ln 5 + beta, held
    basis = one(db, pid)["basis"]
    assert basis["due"] == SUPPORTED and basis["due_f"] == basis["forward_score"] > 0
    advance_with(db, pid, T0 + 1003, table_with(db, scope, a=a + 60, b=b + 2000))  # F falls far below, held
    basis = one(db, pid)["basis"]
    assert basis["forward_score"] < plasticity.UNSUPPORTED_AT_OR_BELOW and basis["due"] == SUPPORTED
    for change in ("json_set(basis, '$.due', 'unsupported', '$.due_f', -9.0)", "json_remove(basis, '$.due', '$.due_f')"):
        with pytest.raises(sqlite3.IntegrityError), store.write(db):
            db.execute(f"UPDATE mcs_proposals SET basis={change} WHERE id=?", (pid,))
    resume(db, T0 + 1004)
    assert advance_with(db, pid, T0 + 1005, table_with(db, scope, a=a + 60, b=b + 2000)) == SUPPORTED
    assert "due" not in one(db, pid)["basis"] and "due_f" not in one(db, pid)["basis"]
    # and the apply re-checks the F the readings give: it fell, so the approval is not used
    lifecycle.decide(db, pid, "approve", T0 + 1006, variant_name=V)
    assert apply_with(db, pid, T0 + 1007, table_with(db, scope, a=a + 60, b=b + 2000))["reason"] == "forward_score_fell"


# ---- item 5: the regression tests the rulings name as ACCEPT conditions (Q3, Q9, Q17; Q4: test_lifecycle_r4's
# COOL_CASES: cooldown after a sentinel-regret or owner rollback, never shortened by a later reset; dwell after any
# revision, an integrity rollback included) ----------------------------------------------------------------------------

@pytest.mark.parametrize("due,ends", [(None, "inconclusive"), ("unsupported", "unsupported"), ("supported", "withdrawn")])
def test_a_proposal_whose_basis_went_is_ended_during_a_hold_and_that_is_no_outcome(tmp_path, due, ends):
    """Q3: ended at the pass that finds it, held or not; a decided `supported` is never shown (no showing counted)."""
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    pid = proposals(db)[0]["id"]
    if due is not None:
        f = 5.0 if due == SUPPORTED else -5.0
        with store.write(db):
            db.execute("UPDATE mcs_proposals SET basis=json_set(basis, '$.forward_score', ?, '$.due', ?, '$.due_f', ?) "
                       "WHERE id=?", (f, due, f, pid))
    hold(db, T0 + 1001)
    with store.write(db):
        db.execute("UPDATE mcs_deficiencies SET status='closed', close_reason='segment_ended', closed_at=? WHERE id=?",
                   (T0 + 1002, one(db, pid)["deficiency_id"]))
    shown = lifecycle.homeostasis.attention(db, T0 + 1003)["shown"]
    assert advance_with(db, pid, T0 + 1003, plasticity.table(db, variant_name=V)) == ends
    p = one(db, pid)
    assert p["state"] == ends and "due" not in p["basis"] and SUPPORTED not in {h["state"] for h in p["history"]}
    assert lifecycle.homeostasis.attention(db, T0 + 1004)["shown"] == shown


def test_an_approval_whose_days_ran_out_under_a_hold_expires_at_the_first_pass_after_it_never_applied(tmp_path):
    """Q9: the 30 days run through holds from the latest move into `approved`; the expiry is written at the first
    pass not held, before any apply."""
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = approve_first(db, t)
    at = [h["at"] for h in one(db, pid)["history"] if h["state"] == "approved"][-1]
    hold(db, at + DAY)
    session(db, at + 31 * DAY)
    assert one(db, pid)["state"] == "approved" and row_of(db, pid, at + 31 * DAY)["overdue"] is True
    resume(db, at + 32 * DAY)
    out = session(db, at + 32 * DAY)["step"]
    assert one(db, pid)["state"] == "expired" and out["applied"] == 0
    assert db.execute("SELECT count(*) FROM mcs_profiles").fetchone() == (0,)


def test_no_deficiency_closes_no_longer_holds_while_a_proposal_resting_on_it_runs(tmp_path):
    """Q17: the odds against the value in force fall to beta or below while the proposal is experimenting: the sweep
    keeps its deficiency open (and its candidate), so the one test runs to a bound."""
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    p = proposals(db)[0]
    scope, root = p["scope_digest"], scope_root(db, p["scope_digest"])
    measure = db.execute("SELECT measure FROM mcs_deficiencies WHERE id=?", (p["deficiency_id"],)).fetchone()[0]
    for k in range(400):
        if plasticity.closes(plasticity.table(db, variant_name=V)["scopes"][scope].posterior):
            break
        w.add("room", "camera", root, int(k % 25 == 0))           # below the default's error: the gap closes
    assert plasticity.closes(plasticity.table(db, variant_name=V)["scopes"][scope].posterior)
    diagnose.sweep(db, T0 + 1001, variant_name=V, closed=lifecycle.closed_to_opening(db, T0 + 1001))
    status, now_measure = db.execute("SELECT status, measure FROM mcs_deficiencies WHERE id=?",
                                     (p["deficiency_id"],)).fetchone()
    assert status == "open" and json.loads(now_measure)["to_index"] == json.loads(measure)["to_index"]
    assert one(db, p["id"])["state"] == "experimenting"


def test_a_segment_that_now_starts_earlier_still_resets_the_applied_proposal_and_stays_under_the_regret_check(
        tmp_path):
    """The ruling's rule is "differs": a revision naming a segment that began after the scope's current one (a
    confirmed change forgotten, sentinel's known limit) is not of the current segment either, so the pass resets and
    withdraws it; the sentinel does not skip it meanwhile (only a segment that ENDED, an earlier one, is left to the
    lifecycle's pass)."""
    db, w, t, pid, scope, root = applied_scope(tmp_path)
    start = plasticity.table(db, variant_name=V)["scopes"][scope].segment_start
    with store.write(db):                      # staged: the apply's revision names a segment that began later
        db.execute("DROP TRIGGER mcs_profiles_append_only")
        db.execute("UPDATE mcs_profiles SET basis=json_set(basis, '$.segment_start', ?) WHERE scope_digest=?",
                   (start + 5, scope))
    for _ in range(120):
        w.add("room", "camera", root, 0)          # the default fits far better: a regret
    assert "regret" in {f.check for f in sentinel.check(db, t + 1) if f.scope == scope}
    lifecycle.step(db, t + 2, variant_name=V)
    assert one(db, pid)["state"] == "withdrawn" and latest_revision(db, scope)[2:4] == ("reset", "lifecycle")


def test_an_applied_proposal_whose_segment_ended_is_reset_and_withdrawn_under_a_hold_too(tmp_path):
    """A hold stops changes towards a candidate, not the end of one whose basis went (Q3, Q18): the pass that finds
    the segment's end writes it, held or not."""
    db, w, t, pid, scope, root = applied_scope(tmp_path)
    confirm_change(db, w, root, t + 1)
    hold(db, t + 2)
    lifecycle.step(db, t + 3, variant_name=V)
    assert one(db, pid)["state"] == "withdrawn" and latest_revision(db, scope)[2:4] == ("reset", "lifecycle")


# ---- item 6: the sweep opens nothing where the scope is held or change_allowed refuses (Q2), nor while the mechanism
# is not active (Q11) ---------------------------------------------------------------------------------------------------

def lone_camera(tmp_path, n, share):
    """A promoted individual in `propose` with one camera, cam-a, and `n` readings, `share` in 10 disagreeing; no
    pass run."""
    db = create(tmp_path / "lone.sqlite", observe=False)
    store.set_config(db, {"mcs_plasticity": "propose"}, T0)
    promote_row(db)
    w = World(db)
    evidence.start_epoch(db, "room", T0)
    for i in range(n):
        w.add("room", "camera", "cam-a", int(i % 10 < share))
    return db, w, lineage.digest(db, "room", "camera", "cam-a")


def stage_budget(db, scope):
    """The 3-in-64 budget exhausted: three terminal (`inconclusive`) proposals of the scope's segment, upwards, named at
    its last three readings, each on its own closed deficiency (rows as _w4_rows writes them). The first's position."""
    from _w4_rows import advance as row_advance, close, deficiency, draft
    row = plasticity.table(db, variant_name=V)["scopes"][scope]
    epoch = lineage.digest(db, "room")
    with store.write(db):
        for k in range(3):
            a = row.a - 2 + k
            did = deficiency(db, scope, epoch, a=a, b=row.b, segment_start=row.segment_start, to_index=3)
            row_advance(db, draft(db, scope, epoch, did, to_index=3, key=False, a=a, b=row.b,
                                  segment_start=row.segment_start), "experimenting", "inconclusive")
            close(db, did)
    return row.a + row.b - 2


@pytest.mark.parametrize("refusal", ["sentinel_hold", "owner_pause", "budget"])
def test_crossed_the_gate_while_refused_and_below_it_when_the_refusal_ends_no_deficiency_and_no_draft(tmp_path,
                                                                                                         refusal):
    """The ruling's test (Q2): the scope crosses ln 4 + beta while a change is refused (the sentinel's hold on the
    scope, the owner's pause, the budget of 3 in 64 exhausted) and sits at beta < ln Omega <= ln 4 + beta when the
    refusal ends: no deficiency, and nothing is drafted. As built before, the deficiency opened at the first pass of the
    refusal, stayed open down to odds of 1, and the first pass after the refusal drafted from odds below the gate."""
    db, w, scope = lone_camera(tmp_path, 150, 1)                # at the default's error: no gap yet, small steps
    ident = put_hold(db, "reversals" if refusal == "sentinel_hold" else "owner", scope, T0 + 10) \
        if refusal != "budget" else None
    t = T0 + 1000
    assert session(db, t)["sweep"]["opened"] == 0

    def odds():
        return plasticity.table(db, variant_name=V)["scopes"][scope].posterior.log_odds

    staged = {"deficiencies": 0, "proposals": 0}

    def nothing():              # no deficiency ever opened by a pass, none drafted from (beyond the staged rows)
        assert db.execute("SELECT count(*) FROM mcs_deficiencies WHERE scope_digest=?", (scope,)).fetchone() == (
            staged["deficiencies"],)
        assert len(proposals(db)) == staged["proposals"]

    def refused():              # the refusal still in force, for the candidate the crossing named (`up`)
        return homeostasis.change_allowed(db, scope, t, to_index=up)["reason"] == ("budget" if ident is None else "held")

    for _ in range(200):                                        # up to the gate, a pass at each reading under a hold
        if odds() > plasticity.OPENS_ABOVE:
            break
        w.add("room", "camera", "cam-a", 1)
        t += 1
        if ident is not None or odds() <= plasticity.OPENS_ABOVE:
            session(db, t)
            nothing()
    up = plasticity.candidate(db, scope, variant_name=V).to_index
    assert up > registry.PARAMETERS[registry.READING_ERROR].default
    first = stage_budget(db, scope) if refusal == "budget" else None
    staged.update(deficiencies=3 if first else 0, proposals=3 if first else 0)
    crossed = 0
    while odds() > plasticity.OPENS_ABOVE - 0.3:                # down into the band, a pass at each reading, refused
        assert refused()
        crossed += 1
        session(db, t)
        nothing()
        w.add("room", "camera", "cam-a", 0)
        t += 1
    assert crossed >= 1 and plasticity.CLOSES_AT_OR_BELOW < odds() <= plasticity.OPENS_ABOVE

    def steer():                # one reading that keeps the odds well inside the band
        w.add("room", "camera", "cam-a", 0 if odds() > 0.7 else 1)

    def readings():
        row = plasticity.table(db, variant_name=V)["scopes"][scope]
        return row.a + row.b

    if refusal == "budget":
        while readings() < first + registry.ENVELOPE.revision_window:     # in the band until the budget has room
            assert refused() and plasticity.CLOSES_AT_OR_BELOW < odds() <= plasticity.OPENS_ABOVE
            t += 1
            session(db, t)
            nothing()
            steer()
    else:
        clear_hold(db, ident, t)
    for _ in range(30):                                         # the refusal has ended: the band is not the gate
        before = odds()
        assert plasticity.CLOSES_AT_OR_BELOW < before <= plasticity.OPENS_ABOVE
        named = plasticity.candidate(db, scope, variant_name=V)
        assert named is None                                    # the gate is closed ...
        t += 1
        out = session(db, t)
        nothing()                                               # ... and nothing opens or is drafted
        assert out["step"]["drafted"] == 0
        steer()
    while odds() <= plasticity.OPENS_ABOVE:                     # above the gate again, with the change allowed: it opens
        w.add("room", "camera", "cam-a", 1)
    t += 1
    session(db, t)
    assert db.execute("SELECT count(*) FROM mcs_deficiencies WHERE scope_digest=? AND status='open'",
                      (scope,)).fetchone() == (1,)


def test_session_passes_the_scopes_closed_to_opening_and_a_hold_in_one_epoch_closes_no_other_scope(tmp_path):
    db, w = world(tmp_path)
    evidence.start_epoch(db, "hall", T0)
    for i in range(60):
        w.add("hall", "camera", "cam-a", int(i % 10 < 3))
    held = lineage.digest(db, "room", "camera", "cam-a")
    others = {lineage.digest(db, "room", "camera", "cam-b"), lineage.digest(db, "hall", "camera", "cam-a")}
    table = plasticity.table(db, variant_name=V)["scopes"]
    assert all(plasticity.candidate(db, s, variant_name=V) is not None for s in others | {held})
    put_hold(db, "reversals", held, T0 + 10)
    closed = lifecycle.closed_to_opening(db, T0 + 1000)
    assert closed(held, table[held], 3) and not any(closed(s, table[s], 3) for s in others)
    out = session(db, T0 + 1000)
    assert out["sweep"]["opened"] == 2 and out["step"]["drafted"] == 2
    assert {s for (s,) in db.execute("SELECT scope_digest FROM mcs_deficiencies WHERE status='open'")} == others
    assert {p["scope_digest"] for p in proposals(db)} == others


def test_closed_to_opening_is_change_allowed_refusing_at_its_clock(tmp_path, monkeypatch):
    db, w = world(tmp_path)
    scope = lineage.digest(db, "room", "camera", "cam-a")
    row = plasticity.table(db, variant_name=V)["scopes"][scope]
    for bad in (-1, float("nan"), True, "now"):
        with pytest.raises(ValueError, match="now must be"):
            lifecycle.closed_to_opening(db, bad)
    closed = lifecycle.closed_to_opening(db, T0 + 5)
    assert not closed(scope, row, 3)
    ident = put_hold(db, "owner", None, T0 + 10)                # read at the call, not when it was built
    assert closed(scope, row, 3) and homeostasis.change_allowed(db, scope, T0 + 5, row=row, to_index=3)["reason"] == \
        "held"
    clear_hold(db, ident, T0 + 11)
    assert not closed(scope, row, 3)
    seen, real = [], homeostasis.change_allowed
    monkeypatch.setattr(homeostasis, "change_allowed", lambda *a, **k: seen.append((a, k)) or real(*a, **k))
    closed(scope, row, 0)
    assert seen == [((db, scope, T0 + 5), {"row": row, "to_index": 0})]


@pytest.mark.parametrize("how, reason", [("off", "setting_off"), ("shadow", "setting_off"),
                                         ("reverted", "mechanism_reverted")])
def test_deficiencies_open_when_the_mechanism_stops_being_active_close_by_the_stand_down_and_none_opens(tmp_path, how,
                                                                                                         reason):
    """Q11 changes nothing of the stand-down: what is open closes with its word at the next pass (the step; the sweep
    before it opens and re-names nothing), and no pass opens one while the mechanism is not active."""
    db, w = world(tmp_path)
    assert session(db, T0 + 1000)["sweep"]["opened"] == 2
    if how == "reverted":
        promote_row(db, "revert", T0 + 1100)
    else:
        store.set_config(db, {"mcs_plasticity": how}, T0 + 1100)
    out = session(db, T0 + 1200)
    assert out["sweep"]["opened"] == 0 and out["step"]["closed"] == (2 if how != "reverted" else 0)
    assert {r for (r,) in db.execute("SELECT close_reason FROM mcs_deficiencies")} == {reason}
    feed(w, 40)
    assert all(plasticity.candidate(db, s, variant_name=V) is not None
               for (s,) in db.execute("SELECT scope_digest FROM mcs_deficiencies"))
    out = session(db, T0 + 1300)
    assert out["sweep"]["opened"] == 0 and diagnose.open(db) == []
