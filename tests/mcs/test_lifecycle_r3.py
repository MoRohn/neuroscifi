"""M1's lifecycle, round 3 of lane 4-C: the review's findings each as a test (R7 at apply and approve; the forward score
counted at every pass and never across an unclear one; the history reserve; a hold stops moves, never counting;
expiry of an approval; the limits counting every row; the owner's attention by showings; the holds' index; resets
derived from the file; the cooldown after a rollback; the sentinel's inputs and segment; what the owner's views read),
and one test for each mutant of the review that survived (rv_4c/F/mut)."""
from contextlib import closing
import dataclasses
import json
import math
import random
import secrets
import sqlite3
from types import SimpleNamespace

import pytest

from neuroscifi.instance import checkpoints, governance, schema, store
from neuroscifi.instance.errors import Conflict
from neuroscifi.mcs import contracts, homeostasis, lifecycle, lineage, plasticity, registry, sentinel
from _ledger_world import T0
from test_lifecycle import (CAP, DEFAULT, NOISY, applied_world, approve_first, counts_now, feed, promote_row,
                            proposals, run_until, session, world)

SUPPORTED = contracts.SUPPORTED
DAY = 86_400.0
V = "V1"


def one(db, pid):
    return next(p for p in proposals(db) if p["id"] == pid)


def table_with(db, scope, **changes):
    """plasticity.table() with the scope's row changed (a, b, suspected, open_question, segment_start)."""
    real = plasticity.table(db, variant_name=V)
    row = real["scopes"][scope]
    return {**real, "scopes": {**real["scopes"], scope: dataclasses.replace(row, **changes)}}


def advance(db, pid, now, table):
    with store.write(db):
        return lifecycle.advance(db, pid, now, table=table, variant_name=V)


def apply_with(db, pid, now, table):
    with store.write(db):
        return lifecycle._apply(db, lifecycle._proposal(db, pid), now, table)


def hold(db, now):
    """The owner's pause: an uncleared hold on the capability."""
    with store.write(db):
        db.execute("INSERT INTO mcs_holds(id, target, capability, scope_digest, at, by, reason, cleared_at, cleared_by) "
                   "VALUES(?, 'capability', ?, NULL, ?, 'owner', 'owner_pause', NULL, NULL)",
                   (contracts.HOLD_ID_PREFIX + secrets.token_hex(contracts.HOLD_ID_HEX // 2), CAP, now))


def resume(db, now):
    with store.write(db):
        db.execute("UPDATE mcs_holds SET cleared_at=?, cleared_by='owner' WHERE cleared_at IS NULL", (now,))


def copy_of(db, path):
    out = store.connect(path)
    db.backup(out)
    return out


def snapshot(db):
    return [db.execute(f"SELECT * FROM {t} ORDER BY 1").fetchall() for t in ("mcs_proposals", "mcs_profiles",
                                                                             "mcs_deficiencies", "mcs_counts")]


# ---- B: R7, at approve and at apply (Correction 47 item 2) -----------------------------------------------------------

def test_approve_is_refused_and_writes_nothing_while_expired_readings_are_not_kept(tmp_path):
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = next(p["id"] for p in proposals(db) if p["state"] == SUPPORTED)
    store.set_config(db, {"consolidation": False}, t)
    before = snapshot(db)
    with pytest.raises(Conflict) as refused:
        lifecycle.decide(db, pid, "approve", t, variant_name=V)
    assert str(refused.value) == lifecycle.NOT_KEPT.format(why="expired readings are not kept: consolidation is off")
    assert snapshot(db) == before


def test_an_approval_made_before_consolidation_went_off_is_never_applied_while_it_is_off(tmp_path):
    # rv_4c/A/p1_notkept_apply.py: decide then apply with consolidation off applied revision 1
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = approve_first(db, t)
    store.set_config(db, {"consolidation": False}, t + 1)
    out = lifecycle.apply(db, pid, t + 1, variant_name=V)
    assert out["applied"] is False and out["reason"] == "not_kept" and "consolidation is off" in out["why"]
    assert one(db, pid)["state"] == "approved"
    assert db.execute("SELECT count(*) FROM mcs_profiles").fetchone() == (0,)
    session(db, t + 2)                                       # the pass ends it (lineage), never applies it
    assert one(db, pid)["state"] == "ended" and db.execute("SELECT count(*) FROM mcs_profiles").fetchone() == (0,)
    assert plasticity.profiles(db, "room") is None


# ---- C: the forward score is brought up to date at every pass, and never across an unclear one (7.6) ----------------

def scope_root(db, scope):
    return next(r for r in NOISY if lineage.digest(db, "room", "camera", r) == scope)


def test_an_approval_is_not_thrown_away_by_readings_taken_while_its_scope_had_a_question(tmp_path):
    # rv_4c/B/probe_fwd.py (1): the apply added one stretch since `supported`, the questioned readings in it
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = approve_first(db, t)
    p = one(db, pid)
    scope, f_at_approval = p["scope_digest"], p["basis"]["forward_score"]
    root = scope_root(db, scope)
    db.execute("INSERT INTO pending(epoch, kind, scope, question, created_at) VALUES('room','ask',?,'q?',?)",
               (f"camera:{root}", t))
    db.commit()
    for _ in range(30):                                       # agreeing: they go against the candidate
        w.add("room", "camera", root, 0)
    out = session(db, t + 10)["step"]
    mid = counts_now(db, scope)
    paused = one(db, pid)["basis"]
    assert out["refused"] == {"open_question": 1} and paused["paused"] == 1
    assert (paused["last_a"], paused["last_b"]) == mid and paused["forward_score"] == f_at_approval
    db.execute("UPDATE pending SET resolved_at=?, resolution='answered'", (t + 20,))
    db.commit()
    for i in range(3):
        w.add("room", "camera", root, int(i == 0))
    res = lifecycle.apply(db, pid, t + 30, variant_name=V)
    after = one(db, pid)["basis"]
    # the stretch from the questioned pass to the apply has one unclear end: not counted (7.6)
    assert after["forward_score"] == f_at_approval and res["applied"]
    assert (after["last_a"], after["last_b"]) == counts_now(db, scope) and after["paused"] == 0


def test_an_apply_is_not_carried_by_readings_taken_while_the_scope_was_suspected(tmp_path, monkeypatch):
    # rv_4c/A/p2_approved_no_pause.py: 2.51 at approval became 6.27 at apply, from suspected readings
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = approve_first(db, t)
    scope = one(db, pid)["scope_digest"]
    db.execute("INSERT INTO pending(epoch, kind, scope, question, created_at) VALUES('room','ask','mechanism','q?',?)",
               (t,))
    db.commit()
    before = one(db, pid)["basis"]
    real = plasticity.table
    monkeypatch.setattr(plasticity, "table", lambda db_, *, variant_name: {
        **real(db_, variant_name=variant_name), "scopes": {
            **real(db_, variant_name=variant_name)["scopes"],
            scope: dataclasses.replace(real(db_, variant_name=variant_name)["scopes"][scope], suspected=True)}})
    feed(w, 30)
    lifecycle.step(db, t + 2, variant_name=V)
    monkeypatch.undo()
    during = one(db, pid)["basis"]
    assert during["paused"] == 1 and during["forward_score"] == before["forward_score"]
    db.execute("UPDATE pending SET resolved_at=?, resolution='answered'", (t + 3,))
    db.commit()
    res = lifecycle.apply(db, pid, t + 4, variant_name=V)
    assert res["applied"] and one(db, pid)["basis"]["forward_score"] == before["forward_score"]


def test_the_stored_forward_score_is_the_recount_of_clear_to_clear_stretches_over_random_passes(tmp_path):
    """2,000 random sequences of passes over experimenting, supported and approved: the counts grow, suspicion,
    questions and holds come and go, approvals are given, applies are refused or made. After every pass the stored
    score, counts and mark equal a recount that adds a stretch only when the scope was clear at both of its passes."""
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    pid = proposals(db)[0]["id"]
    scope = one(db, pid)["scope_digest"]
    base = plasticity.table(db, variant_name=V)
    rng = random.Random(4004)
    seen_states, sequences = set(), 0
    for _ in range(2000):
        mem = sqlite3.connect(":memory:", isolation_level=None)
        db.backup(mem)
        mem.execute("PRAGMA foreign_keys=ON")
        p = one(mem, pid)
        F, last, paused = p["basis"]["forward_score"], (p["basis"]["last_a"], p["basis"]["last_b"]), False
        a, b = last
        share = rng.choice((0.0, 0.1, 0.3, 0.5))
        held, now = False, T0 + 2000.0
        for _ in range(rng.randrange(4, 14)):
            now += 1
            for _ in range(rng.randrange(0, 12)):
                if rng.random() < share:
                    a += 1
                else:
                    b += 1
            suspected, question = rng.random() < 0.2, rng.random() < 0.2
            if rng.random() < 0.25:
                (resume if held else hold)(mem, now)
                held = not held
            table = {**base, "scopes": {**base["scopes"], scope: dataclasses.replace(
                base["scopes"][scope], a=a, b=b, suspected=suspected, open_question=question)}}
            state = one(mem, pid)["state"]
            if state == SUPPORTED and rng.random() < 0.5:
                try:
                    lifecycle.decide(mem, pid, "approve", now, variant_name=V)
                except Conflict:
                    pass
                state = one(mem, pid)["state"]
            if state not in ("experimenting", SUPPORTED, "approved"):
                break
            seen_states.add(state)
            if state == "approved" and rng.random() < 0.5:
                apply_with(mem, pid, now, table)
            else:
                advance(mem, pid, now, table)
            clear = not suspected and not question     # r5 (Q1): every pass by this rule, decided or not
            if clear and not paused and a >= last[0] and b >= last[1]:
                F += plasticity.forward_score(p["to_index"], p["from_index"], last, (a, b))
            last, paused = (a, b), not clear
            got = one(mem, pid)["basis"]
            assert (got["forward_score"], got["last_a"], got["last_b"], got["paused"]) == (F, *last, int(paused))
        sequences += 1
        mem.close()
    assert sequences == 2000 and seen_states == {"experimenting", SUPPORTED, "approved"}


# ---- D: the history reserve -------------------------------------------------------------------------------------------

def test_the_history_cap_is_the_schema_s_and_the_reserve_holds_the_longest_terminal_entry():
    assert lifecycle.HISTORY_MAX == schema._MCS_JSON_MAX
    longest = max(len(json.dumps({"state": s, "at": 1800000000.123456, "by": by, "state_version": 2 ** 63 - 1,
                                  "reason": r, "outcome": o}, separators=(",", ":")))
                  for s in ("rolled_back", "withdrawn", "rejected", "unsupported", "inconclusive", "expired")
                  for by in contracts.ACTORS for r in contracts.REASONS + contracts.REJECT_REASONS
                  + contracts.DEFICIENCY_CLOSE_REASONS for o in contracts.PROPOSAL_OUTCOMES)
    assert lifecycle.TERMINAL_ROOM >= longest + 1 + 64


def fill(db, pid, leave):
    """Append system entries to the proposal's history until fewer than `leave` + one entry's bytes are left."""
    entry = json.dumps({"state": "experimenting", "at": 1.0, "by": "system", "state_version": 1},
                       separators=(",", ":"))
    text = db.execute("SELECT history FROM mcs_proposals WHERE id=?", (pid,)).fetchone()[0]
    while len(text) + len(entry) + 1 <= lifecycle.HISTORY_MAX - leave:
        text = f"[{entry}]" if text == "[]" else f"{text[:-1]},{entry}]"
    with store.write(db):
        db.execute("UPDATE mcs_proposals SET history=? WHERE id=?", (text, pid))
    return lifecycle.HISTORY_MAX - len(text)


def test_repeated_approvals_end_in_a_plain_refusal_and_cancel_still_works(tmp_path):
    # rv_4c/F/probe_history_cap.py: about 15 approve -> fell -> supported cycles filled the history
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = next(p["id"] for p in proposals(db) if p["state"] == SUPPORTED)
    cycles = 0
    while True:
        try:
            lifecycle.decide(db, pid, "approve", t, variant_name=V)
        except Conflict as refused:
            assert str(refused) == lifecycle.TOO_MANY.format(pid=pid) and f"`nsf mcs cancel {pid}`" in str(refused)
            assert next(r for r in lifecycle.waiting(db) if r["id"] == pid)["room"] is False
            break
        with store.write(db):
            for state in ("experimenting", SUPPORTED):
                assert lifecycle._system_move(db, lifecycle._proposal(db, pid), state, t) == state
        cycles += 1
    p = one(db, pid)
    assert cycles >= 10 and p["state"] == SUPPORTED
    assert lifecycle.HISTORY_MAX - len(json.dumps(p["history"], separators=(",", ":"))) >= lifecycle.TERMINAL_ROOM
    assert lifecycle.decide(db, pid, "cancel", t, variant_name=V)["state"] == "withdrawn"


def test_an_approval_keeps_room_for_its_apply_and_a_terminal_move_after_it(tmp_path):
    # mutant D3: room for one more entry and a terminal one is not enough for an approval, whose apply follows
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = next(p["id"] for p in proposals(db) if p["state"] == SUPPORTED)
    room = fill(db, pid, 2 * lifecycle.TERMINAL_ROOM + 10)
    assert 2 * lifecycle.TERMINAL_ROOM <= room < 3 * lifecycle.TERMINAL_ROOM
    with pytest.raises(Conflict, match="no room left for an approval"):
        lifecycle.decide(db, pid, "approve", t, variant_name=V)
    assert one(db, pid)["state"] == SUPPORTED


def full_applied(tmp_path):
    """An applied proposal whose history leaves exactly the room the reserve keeps, and nothing more."""
    db, w, t = applied_world(tmp_path)
    pid = next(p["id"] for p in proposals(db) if p["state"] == "applied")
    left = fill(db, pid, lifecycle.TERMINAL_ROOM)
    assert lifecycle.TERMINAL_ROOM <= left < lifecycle.TERMINAL_ROOM + 80
    return db, w, t, pid


def test_every_terminal_move_of_a_full_history_succeeds(tmp_path):
    db, w, t, pid = full_applied(tmp_path)
    scope = one(db, pid)["scope_digest"]
    rev = homeostasis.revisions(db, scope)[-1]
    regret = sentinel.Finding("regret", None, scope, 9.0, 1.0, rev["revision"], rev["value"])
    rate = sentinel.Finding("change_rate", "capability", None, 1.0, 3.0)
    cases = {"owner": lambda c: lifecycle.rollback(c, scope, t + 1, variant_name=V),
             "sentinel": lambda c: sentinel.enforce(c, [rate, regret], t + 1),
             "cancel": lambda c: lifecycle.decide(c, pid, "cancel", t + 1, variant_name=V),
             "forget": lambda c: lineage.end_proposals(c, {CAP: [pid]}) if c.execute("BEGIN IMMEDIATE") else None}
    want = {"owner": "rolled_back", "sentinel": "rolled_back", "cancel": "withdrawn", "forget": "ended"}
    for name, act in cases.items():
        with closing(copy_of(db, tmp_path / f"{name}.sqlite")) as c:
            out = act(c)
            if name == "forget":
                c.execute("COMMIT")
            if name == "sentinel":
                assert out == {"holds": 1, "rolled_back": 1}
            assert one(c, pid)["state"] == want[name]
            assert homeostasis.in_force(c, scope) == DEFAULT or name == "forget"


def test_a_full_history_never_blocks_a_pass_or_the_sentinel(tmp_path):
    db, w, t, pid = full_applied(tmp_path)
    feed(w, 30, share=0)
    out = session(db, t + 5)                            # the whole pass runs: sweep, step, sentinel
    assert out["step"]["written"] is not None and "sentinel" in out
    # a system move that does not fit withdraws instead of failing the pass
    (tmp_path / "two").mkdir()
    db2, w2 = world(tmp_path / "two")
    session(db2, T0 + 1000)
    pid2 = proposals(db2)[0]["id"]
    fill(db2, pid2, 2 * lifecycle.TERMINAL_ROOM - 100)
    feed(w2, 20)
    assert advance(db2, pid2, T0 + 1100, plasticity.table(db2, variant_name=V)) == "withdrawn"


# ---- E (Correction 48, Q1): a hold stops a test's moves, never its counting ----------------------------------------------

def test_a_pause_while_readings_go_against_the_candidate_changes_nothing_in_the_score(tmp_path):
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    pid = proposals(db)[0]["id"]
    p = one(db, pid)
    scope, (a, b) = p["scope_digest"], (p["basis"]["a"], p["basis"]["b"])
    paused_db, plain_db = copy_of(db, tmp_path / "paused.sqlite"), copy_of(db, tmp_path / "plain.sqlite")
    hold(paused_db, T0 + 1001)
    model, last, crossed = 0.0, (a, b), None
    for k in range(1, 9):
        now, b = T0 + 1001 + k, b + 15                  # agreeing readings: the candidate (a higher error) loses
        if k == 7:
            resume(paused_db, now - 0.5)
        tables = {x: table_with(x, scope, a=a, b=b) for x in (paused_db, plain_db)}
        model += plasticity.forward_score(p["to_index"], p["from_index"], last, (a, b))   # every pass counts (r5, Q1)
        last = (a, b)
        held_state = advance(paused_db, pid, now, tables[paused_db])
        if one(plain_db, pid)["state"] == "experimenting":
            plain_state = advance(plain_db, pid, now, tables[plain_db])
            if plain_state != "experimenting" and crossed is None:
                crossed = k
                assert plain_state == contracts.UNSUPPORTED
        if k < 7:
            assert held_state == "experimenting"                         # no outcome while held
        assert one(paused_db, pid)["basis"]["forward_score"] == model
        if k == 7:
            assert held_state == contracts.UNSUPPORTED                   # due during the hold: at the first pass after
            break
    assert crossed is not None and crossed < 7
    assert plasticity.stage_two(model) == contracts.UNSUPPORTED
    assert one(paused_db, pid)["basis"]["forward_score"] == model and "due" not in one(paused_db, pid)["basis"]
    assert one(paused_db, pid)["outcome"] == one(plain_db, pid)["outcome"] == contracts.UNSUPPORTED


def test_a_pause_and_resume_neither_uses_the_budget_nor_restarts_the_test(tmp_path):
    # rv_4c/E/p8_pause_cycles.py: each pause made every running test inconclusive, the rows used up the budget
    db, w = world(tmp_path)
    t = T0 + 1000
    session(db, t)
    named = {p["id"]: p["basis"]["forward_score"] for p in proposals(db)}
    for cycle in range(4):
        hold(db, t + 10 * cycle + 1)
        feed(w, 3)
        out = session(db, t + 10 * cycle + 2)["step"]
        assert out["held"] == 2 and out["moved"] == {} and out["drafted"] == 0
        resume(db, t + 10 * cycle + 3)
    rows = proposals(db)
    assert {p["id"] for p in rows} == set(named) and {p["state"] for p in rows} == {"experimenting"}
    assert all(p["basis"]["forward_score"] != 0.0 for p in rows)           # counted on, not restarted
    for p in rows:
        assert homeostasis.change_allowed(db, p["scope_digest"], t, to_index=p["to_index"])["reason"] is None


# ---- Q2: an approval expires ------------------------------------------------------------------------------------------

def test_an_approval_not_applied_within_thirty_days_expires_and_its_value_is_not_excluded(tmp_path):
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = approve_first(db, t)
    approved_at = one(db, pid)["history"][-1]["at"]
    scope = one(db, pid)["scope_digest"]
    table = table_with(db, scope, suspected=True)                     # it cannot be applied meanwhile
    assert advance(db, pid, approved_at + 30 * DAY - 1, table) == "approved"
    hold(db, approved_at + 30 * DAY)
    assert advance(db, pid, approved_at + 30 * DAY, table) == "approved"     # no move while held
    held = apply_with(db, pid, approved_at + 30 * DAY, table)                 # nor at an apply (mutant L1)
    assert held["reason"] == "held" and one(db, pid)["state"] == "approved"
    resume(db, approved_at + 30 * DAY + 1)
    assert advance(db, pid, approved_at + 30 * DAY + 2, table) == "expired"  # the first pass after the hold
    p = one(db, pid)
    assert p["content_key"] is None and p["to_index"] not in plasticity.exclusions(db, scope, 0)


# ---- Q3: the budget counts every proposal of the window ----------------------------------------------------------------

def plant(db, model, path, *, position, to=None, at=T0 + 5000):
    """A proposal row of `model`'s scope and deficiency named at reading count `position`, moved along `path`."""
    with store.write(db):
        db.execute("INSERT INTO mcs_proposals(id, content_key, capability, parameter, scope_digest, epoch_digest, "
                   "deficiency_id, from_index, to_index, rule_version, basis, state, outcome, history, created_at, "
                   "updated_at) SELECT 'mp_' || lower(hex(randomblob(16))), NULL, capability, parameter, scope_digest, "
                   "epoch_digest, deficiency_id, from_index, coalesce(?, to_index), rule_version, "
                   "json_set(basis, '$.a', ?, '$.b', 0, '$.last_a', ?, '$.last_b', 0), 'drafted', NULL, '[]', ?, ? "
                   "FROM mcs_proposals WHERE id=?", (to, position, position, at, at, model))
        pid = db.execute("SELECT id FROM mcs_proposals WHERE state='drafted'").fetchone()[0]
        for state in path:
            if state == "ended":
                lineage.end_proposals(db, {CAP: [pid]})
            else:
                outcome = {SUPPORTED: SUPPORTED, "expired": SUPPORTED, "rejected": SUPPORTED, "unsupported": state,
                           "inconclusive": state}.get(state)
                db.execute("UPDATE mcs_proposals SET state=?, outcome=? WHERE id=?", (state, outcome, pid))
    return pid


PATHS = {"withdrawn": ["withdrawn"], "inconclusive": ["experimenting", "inconclusive"],
         "unsupported": ["experimenting", "unsupported"], "expired": ["experimenting", SUPPORTED, "expired"],
         "rejected": ["experimenting", SUPPORTED, "rejected"], "ended": ["experimenting", "ended"]}


@pytest.mark.parametrize("kind", sorted(PATHS))
def test_the_budget_counts_every_terminal_kind_of_proposal_in_its_window(tmp_path, kind):
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    p = proposals(db)[0]
    lifecycle.decide(db, p["id"], "cancel", T0 + 1001, variant_name=V)
    row = SimpleNamespace(a=1000, b=0, segment_start=0)
    for i in range(3):
        plant(db, p["id"], PATHS[kind], position=990 + i, at=T0 + 5000 + i)
    out = homeostasis.change_allowed(db, p["scope_digest"], T0, row=row, to_index=p["to_index"])
    assert out["in_window"] == 4 and out["reason"] == "budget"


def test_the_budget_window_edge_and_the_reversal_window_edge(tmp_path):
    # mutants H4, H5, H6: a row exactly a window's width back is outside it; one reversal is allowed
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    p = proposals(db)[0]
    scope, up, down = p["scope_digest"], DEFAULT + 1, DEFAULT - 1
    lifecycle.decide(db, p["id"], "cancel", T0 + 1001, variant_name=V)
    n = 1000
    row = SimpleNamespace(a=n, b=0, segment_start=0)
    plant(db, p["id"], ["withdrawn"], position=n - registry.ENVELOPE.reversal_window, to=up, at=T0 + 5000)
    plant(db, p["id"], ["withdrawn"], position=n - registry.ENVELOPE.revision_window, to=down, at=T0 + 5001)
    plant(db, p["id"], ["withdrawn"], position=n - 10, to=down, at=T0 + 5002)
    plant(db, p["id"], ["withdrawn"], position=n - 9, to=down, at=T0 + 5003)
    out = homeostasis.change_allowed(db, scope, T0, row=row, to_index=up)
    # in the budget window: n-10, n-9 and the new one (n-64 is out); reversal window: down, down, down, up (n-128 out)
    assert out["in_window"] == 3 and out["reversals"] == 1 and out["allowed"]
    plant(db, p["id"], ["withdrawn"], position=n - registry.ENVELOPE.revision_window + 1, to=down, at=T0 + 5004)
    assert homeostasis.change_allowed(db, scope, T0, row=row, to_index=up)["reason"] == "budget"


# ---- F: the owner's attention counts showings, and never falls when a proposal ends ----------------------------------

def test_a_proposal_shown_twice_counts_twice_and_still_counts_after_it_ends(tmp_path):
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = next(p["id"] for p in proposals(db) if p["state"] == SUPPORTED)
    first = homeostasis.attention(db, t)["shown"]
    lifecycle.decide(db, pid, "approve", t, variant_name=V)
    with store.write(db):                                # the forward score fell at apply, then it was shown again
        lifecycle._move(db, lifecycle._proposal(db, pid), "experimenting", t)
        lifecycle._move(db, lifecycle._proposal(db, pid), SUPPORTED, t)
    assert homeostasis.attention(db, t)["shown"] == first + 1
    lifecycle.decide(db, pid, "cancel", t, variant_name=V)
    assert homeostasis.attention(db, t)["shown"] == first + 1
    raw = sum(1 for p in proposals(db) for h in p["history"] if h["state"] == SUPPORTED)
    assert raw == first + 1
    assert homeostasis.attention(db, t + 31 * DAY)["shown"] == 0                 # out of the 30 days


# ---- G: the holds' lookup reads only uncleared holds ------------------------------------------------------------------

def test_the_holds_lookup_uses_the_index_of_uncleared_holds_and_finds_the_same(tmp_path):
    db, w = world(tmp_path)
    scope = proposals(db)[0]["scope_digest"] if proposals(db) else lineage.digest(db, "room", "camera", NOISY[0])
    for i in range(30):                                   # holds the owner cleared long ago: never visited
        hold(db, T0 + i)
        resume(db, T0 + i + 0.5)
    hold(db, T0 + 40)
    statements = []
    db.set_trace_callback(statements.append)
    found = homeostasis.holds(db, scope)
    db.set_trace_callback(None)
    query = next(s for s in statements if "FROM mcs_holds" in s)
    plan = " ".join(r[3] for r in db.execute("EXPLAIN QUERY PLAN " + query))
    assert "USING INDEX mcs_holds_uncleared" in plan and "SCAN mcs_holds\b" not in plan
    full = [r[0] for r in db.execute("SELECT id FROM mcs_holds NOT INDEXED WHERE cleared_at IS NULL AND (target='all' "
                                     "OR (target='capability' AND capability=?)) ORDER BY at, id", (CAP,))]
    assert [h["id"] for h in found] == full and len(full) == 1


# ---- I: pending resets are read from the file -------------------------------------------------------------------------

def test_a_file_staged_reverted_with_a_profile_in_force_is_put_right_by_the_next_pass(tmp_path):
    db, w, t = applied_world(tmp_path)
    promote_row(db, "revert", t + 1)                              # as a restore of a reverted copy leaves it
    assert lifecycle.resets_pending(db) == {"reset": 1, "open": 2, "deficiencies": 1}   # the applied one's closed at its apply (Q10)
    assert plasticity.profiles(db, "room") is None                # nothing tuned is in use meanwhile
    out = session(db, t + 2)["step"]
    assert (out["reset"], out["withdrawn"]) == (1, 2)
    assert lifecycle.resets_pending(db) == {"reset": 0, "open": 0, "deficiencies": 0}
    assert {p["history"][-1].get("reason") for p in proposals(db)} == {"mechanism_reverted"}


def test_a_restored_checkpoint_carrying_the_revert_is_put_right_by_the_next_pass(tmp_path):
    db, w, t = applied_world(tmp_path)
    path = db.execute("PRAGMA database_list").fetchone()[2]
    archive = checkpoints.create(db, path, tmp_path / "cps", t + 1)
    lifecycle.revert(db, CAP, t + 2, reason="not_wanted", variant_name=V)
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", t + 3)
    with closing(store.open_existing(tmp_path / "restored.sqlite", graph_migration=False)) as copy:
        assert plasticity.profiles(copy, "room") is None
        session(copy, t + 4)
        assert lifecycle.resets_pending(copy) == {"reset": 0, "open": 0, "deficiencies": 0}
        last = copy.execute("SELECT state, value_index FROM mcs_profiles ORDER BY revision DESC LIMIT 1").fetchone()
        assert last == ("reset", DEFAULT) and plasticity.profiles(copy, "room") is None


# ---- J: after a rollback (7.10) ---------------------------------------------------------------------------------------

def regret_rolled_back(tmp_path):
    db, w, t = applied_world(tmp_path)
    pid = next(p["id"] for p in proposals(db) if p["state"] == "applied")
    scope = one(db, pid)["scope_digest"]
    rev = homeostasis.revisions(db, scope)[-1]
    assert sentinel.enforce(db, [sentinel.Finding("regret", None, scope, 9.0, 1.0, rev["revision"], rev["value"])],
                            t + 1) == {"holds": 0, "rolled_back": 1}
    return db, w, t, scope


def test_nothing_is_drafted_for_the_scope_right_after_a_regret_rollback_even_without_a_sweep(tmp_path):
    db, w, t, scope = regret_rolled_back(tmp_path)
    root = scope_root(db, scope)
    for k in range(registry.ENVELOPE.cooldown - 1):
        w.add("room", "camera", root, int(k % 3 == 0))
        lifecycle.step(db, t + 2 + k, variant_name=V)             # no sweep before it
        assert homeostasis.change_allowed(db, scope, t)["reason"] in ("dwell", "cooldown")
        assert [p for p in proposals(db) if p["scope_digest"] == scope and p["state"] in lifecycle.OPEN] == []


def test_the_next_two_passes_after_a_regret_rollback_close_the_scope_s_deficiency(tmp_path):
    # Correction 48, Q4: the sweep closes it `rolled_back` (diagnose, migration 25); a new one opens after the cooldown
    db, w, t, scope = regret_rolled_back(tmp_path)
    session(db, t + 2)
    session(db, t + 3)
    rows = db.execute("SELECT status, close_reason FROM mcs_deficiencies WHERE scope_digest=? ORDER BY opened_at",
                      (scope,)).fetchall()
    # round 5 (Q10): the applied proposal's own deficiency closed `applied` at its apply; one open at the rollback
    # closes `rolled_back` (test_lifecycle_r5)
    assert rows and rows[0] == ("closed", "applied") and all(s == "closed" for s, _ in rows)


def test_after_a_rollback_the_next_proposal_waits_out_the_cooldown_and_is_named_on_its_own_counts(tmp_path):
    db, w, t = applied_world(tmp_path)
    pid = next(p["id"] for p in proposals(db) if p["state"] == "applied")
    scope = one(db, pid)["scope_digest"]
    lifecycle.rollback(db, scope, t + 1, variant_name=V)                   # the owner's: the deficiency stays
    root = scope_root(db, scope)
    k = 0
    while True:
        w.add("room", "camera", root, int(k % 3 == 0))
        k += 1
        out = session(db, t + 2 + k)["step"]
        new = [p for p in proposals(db) if p["scope_digest"] == scope and p["state"] == "experimenting"]
        if new:
            break
        assert k < 400
    assert k >= registry.ENVELOPE.cooldown                                 # not before the cooldown ran out
    a, b = counts_now(db, scope)
    assert (new[0]["basis"]["a"], new[0]["basis"]["b"]) == (a, b)        # its own naming point
    assert out["drafted"] >= 1


# ---- L: the sentinel's own statistic and its segment ------------------------------------------------------------------

BAD = [(True, (0, 0), (1, 1)), (-1, (0, 0), (1, 1)), (len(plasticity.GRID), (0, 0), (1, 1)), (1.5, (0, 0), (1, 1)),
       (1, (0,), (1, 1)), (1, (-1, 0), (1, 1)), (1, (0, 0), (1, 2.0)), (1, (3, 3), (2, 9)),
       (1, (0, 0), (plasticity.MAX_COUNT + 1, 0)), (1, "ab", (1, 1)), (1, (True, 0), (1, 1))]


def test_the_sentinel_s_regret_refuses_what_plasticity_refuses_in_the_same_words():
    assert sentinel._MAX_COUNT == plasticity.MAX_COUNT
    for args in BAD:
        with pytest.raises(ValueError) as theirs:
            plasticity.regret_score(*args)
        with pytest.raises(ValueError) as mine:
            sentinel.regret_score(*args)
        assert str(mine.value) == str(theirs.value)
    rng = random.Random(7)
    for _ in range(5000):
        a0, b0 = rng.randrange(10 ** 9), rng.randrange(10 ** 9)
        at, now = (a0, b0), (a0 + rng.randrange(10 ** 5), b0 + rng.randrange(10 ** 5))
        applied = rng.randrange(len(plasticity.GRID))
        assert sentinel.regret_score(applied, at, now) == plasticity.regret_score(applied, at, now)


def test_a_segment_that_now_starts_earlier_does_not_silence_the_regret_check(tmp_path, monkeypatch):
    # rv_4c/C/p4_segment.py: the revision's segment started at 121, the current one at 0; the check went silent
    db, w, t = applied_world(tmp_path)
    latest = sentinel._latest(db)
    scope, e, revision, value = latest[0][0], latest[0][1], latest[0][2], latest[0][3]
    staged = [(scope, e, revision, value, "applied", None, {"a": 31, "b": 70, "segment_start": 121})]
    monkeypatch.setattr(sentinel, "_latest", lambda db_: staged)
    for b in range(112, 400, 4):
        monkeypatch.setattr(sentinel, "_segments", lambda db_, epoch, b=b: {scope: (49, b, 0)})
        found = [f for f in sentinel.check(db, t) if f.check == "regret"]
        want = sentinel.regret_score(value, (31, 70), (49, b))
        assert bool(found) == (want >= sentinel.THRESHOLDS.rollback_at_or_above)
        if found:
            assert found[0].value == want
            break
    else:
        raise AssertionError("the check never fired on agreeing readings")


# ---- M: what the owner's views read -----------------------------------------------------------------------------------

def test_waiting_tells_a_value_in_force_from_one_never_applied_and_a_tuned_setting_from_resets_to_write(tmp_path):
    db, w, t = applied_world(tmp_path)
    rows = {r["id"]: r for r in lifecycle.waiting(db)}
    applied = next(r for r in rows.values() if r["state"] == "applied")
    other = next(r for r in rows.values() if r["state"] != "applied")
    assert (applied["in_force"], applied["value_in_force"], applied["value_in_use"]) == (True, applied["to"],
                                                                                          applied["to"])
    assert (other["in_force"], other["value_in_force"], other["value_in_use"]) == (False, DEFAULT, DEFAULT)
    gone = scope_root(db, other["scope"])
    governance.forget_camera(db, gone, t + 1)                        # the applied one ends; its value stays
    ended = {r["id"]: r for r in lifecycle.waiting(db)}[applied["id"]]
    assert ended["state"] == "ended" and ended["in_force"] and ended["value_in_use"] == applied["to"]
    promote_row(db, "revert", t + 2)                                 # a revert whose resets are not written yet
    row = {r["id"]: r for r in lifecycle.waiting(db)}[applied["id"]]
    assert row["in_force"] and row["value_in_force"] == applied["to"] and row["value_in_use"] == DEFAULT
    assert lifecycle.resets_pending(db)["reset"] == 1
    session(db, t + 3)
    row = {r["id"]: r for r in lifecycle.waiting(db)}[applied["id"]]
    assert not row["in_force"] and row["value_in_force"] == DEFAULT and lifecycle.resets_pending(db)["reset"] == 0


# ---- N: the mutants that survived the review --------------------------------------------------------------------------

def test_apply_refuses_a_held_scope_a_changed_segment_a_suspected_scope_and_a_limit(tmp_path, monkeypatch):
    # mutants L1, L2, L3, L5
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    pid = approve_first(db, t)
    scope = one(db, pid)["scope_digest"]
    real = plasticity.table(db, variant_name=V)
    assert apply_with(db, pid, t, table_with(db, scope, segment_start=999))["reason"] == "segment"
    assert apply_with(db, pid, t, table_with(db, scope, suspected=True))["reason"] == "suspected"
    hold(db, t)
    assert apply_with(db, pid, t, real)["reason"] == "held"
    resume(db, t)
    monkeypatch.setattr(homeostasis, "change_allowed", lambda *a, **k: {"allowed": False, "reason": "budget"})
    assert apply_with(db, pid, t, real)["reason"] == "budget"
    assert one(db, pid)["state"] == "approved" and db.execute("SELECT count(*) FROM mcs_profiles").fetchone() == (0,)


def test_a_move_from_a_stale_read_writes_nothing(tmp_path):
    # mutant L8
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    pid = proposals(db)[0]["id"]
    stale = lifecycle._proposal(db, pid)
    with store.write(db):
        assert lifecycle._move(db, lifecycle._proposal(db, pid), "withdrawn", T0 + 1001)
        assert lifecycle._move(db, stale, "inconclusive", T0 + 1002) is False
    assert one(db, pid)["state"] == "withdrawn" and len(one(db, pid)["history"]) == 3


def test_only_a_supported_proposal_can_be_approved(tmp_path):
    # mutant L9
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    pid = proposals(db)[0]["id"]
    with pytest.raises(Conflict, match="not waiting for your decision"):
        lifecycle.decide(db, pid, "approve", T0 + 1001, variant_name=V)
    assert one(db, pid)["state"] == "experimenting"


def test_a_supported_proposal_expires_exactly_at_thirty_days(tmp_path):
    # mutant L10
    db, w = world(tmp_path)
    run_until(db, w, SUPPORTED)
    pid = next(p["id"] for p in proposals(db) if p["state"] == SUPPORTED)
    shown = one(db, pid)["history"][-1]["at"]
    table = plasticity.table(db, variant_name=V)
    assert advance(db, pid, shown + 30 * DAY - 0.001, table) == SUPPORTED
    assert advance(db, pid, shown + 30 * DAY, table) == "expired"


def test_retained_exactly_at_sixty_four_readings_and_never_while_held(tmp_path):
    # mutants L12, L13
    db, w, t = applied_world(tmp_path)
    pid = next(p["id"] for p in proposals(db) if p["state"] == "applied")
    scope = one(db, pid)["scope_digest"]
    rev = homeostasis.revisions(db, scope)[-1]
    short = table_with(db, scope, a=rev["a"], b=rev["b"] + registry.ENVELOPE.retained - 1)
    enough = table_with(db, scope, a=rev["a"], b=rev["b"] + registry.ENVELOPE.retained)
    assert advance(db, pid, t + 1, short) == "applied"
    hold(db, t + 2)
    assert advance(db, pid, t + 3, enough) == "applied"
    resume(db, t + 4)
    assert advance(db, pid, t + 5, enough) == "retained"


def test_draft_refuses_an_excluded_candidate_and_a_scope_with_an_open_proposal(tmp_path):
    # mutants D1, D2
    db, w = world(tmp_path)
    t = run_until(db, w, SUPPORTED)
    first, second = [p for p in proposals(db)]
    table = plasticity.table(db, variant_name=V)
    with store.write(db):           # D2: another candidate for a scope whose proposal is open (a new content key)
        db.execute("UPDATE mcs_deficiencies SET measure=json_set(measure, '$.to_index', ?) WHERE id=?",
                   (DEFAULT - 1, second["deficiency_id"]))
        assert lifecycle.draft(db, second["deficiency_id"], t, table=table, variant_name=V) is None
        db.execute("UPDATE mcs_deficiencies SET measure=json_set(measure, '$.to_index', ?) WHERE id=?",
                   (second["to_index"], second["deficiency_id"]))
    lifecycle.decide(db, first["id"], "reject", t, reason="wrong_value", variant_name=V)
    assert first["to_index"] in plasticity.exclusions(db, first["scope_digest"], 0)
    with store.write(db):           # D1: the rejected value, its key given up, is still excluded
        assert lifecycle.draft(db, first["deficiency_id"], t, table=table, variant_name=V) is None
    assert len(proposals(db)) == 2


def test_the_sentinel_rolls_back_at_the_threshold_itself(tmp_path, monkeypatch):
    # mutant S1: R equal to the threshold rolls back (the side that moves less, 7.5)
    db, w, t = applied_world(tmp_path)
    monkeypatch.setattr(sentinel, "regret_score", lambda *a: sentinel.THRESHOLDS.rollback_at_or_above)
    assert [f.check for f in sentinel.check(db, t) if f.check == "regret"] == ["regret"]
    monkeypatch.setattr(sentinel, "regret_score",
                        lambda *a: math.nextafter(sentinel.THRESHOLDS.rollback_at_or_above, -math.inf))
    assert [f.check for f in sentinel.check(db, t) if f.check == "regret"] == []


def test_one_change_of_direction_is_no_sentinel_finding(tmp_path):
    # mutant S4
    db, w = world(tmp_path)
    session(db, T0 + 1000)
    p = proposals(db)[0]
    lifecycle.decide(db, p["id"], "cancel", T0 + 1001, variant_name=V)
    a, b = counts_now(db, p["scope_digest"])
    opposite = DEFAULT - 1 if p["to_index"] > DEFAULT else DEFAULT + 1
    plant(db, p["id"], ["withdrawn"], position=a + b - 1, to=opposite)
    assert [f for f in sentinel.check(db, T0 + 1002) if f.check == "reversals"] == []


def test_the_change_rate_window_edge():
    # mutant S5: four applies exactly 64 readings apart from first to last are within the limit
    window, n = sentinel.THRESHOLDS.revision_window, sentinel.THRESHOLDS.revisions
    assert not sentinel._too_fast([0, 1, 2, window][: n + 1])
    assert sentinel._too_fast([0, 1, 2, window - 1][: n + 1])
    assert not sentinel._too_fast([0, 1, 2])
