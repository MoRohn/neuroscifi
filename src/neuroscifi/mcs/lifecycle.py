"""M1's lifecycle: the proposal state machine with its forward test, the apply, the owner's rollback, the resets, and
the promotion (docs/mcs/ARCHITECTURE.md 7.5, 7.6, 7.9 to 7.12, 12; PREREGISTRATION 1, Corrections 46 to 48).

closed_to_opening(db, now)                 the deficiency sweep's `closed`: whether a scope is closed to opening a
                                           deficiency (held, or change_allowed refusing its candidate; Q2).
draft(db, deficiency, now, *, table)       a proposal from an open score-gap deficiency: `drafted`, then at once
                                           `experimenting` with the naming counts stored (12.2); None when refused.
advance(db, proposal, now, *, table)       one pass of one non-terminal proposal: its forward test (7.6), its expiry,
                                           its withdrawal when its basis went, `retained` (12.2).
decide(db, proposal, decision, now, ...)   the owner's approve, reject or cancel (12.2), in one transaction.
apply(db, proposal, now)                   approved -> applied, after the apply-time checks (12.2, 7.12), in one
                                           transaction; or approved -> experimenting when the forward score fell.
rollback(db, scope, now)                   the owner's rollback of a scope's profile, by its scope (Correction 46 B8).
stand_down(db, now, reason)                every profile in force reset, every open proposal withdrawn and every open
                                           deficiency closed (7.11: the setting off or shadow; the mechanism reverted).
resets_pending(db) / pending_resets(...)   what a stand-down must still put right, read from the file / written.
step(db, now)                              one pass over every non-terminal proposal and open deficiency (12.2).
promote(db, capability, ledger_path, result, now, *, report=None)
                                           the owner's promotion, only when promotion.verify holds (12.4).
revert(db, capability, now, *, reason)     the owner's revert of the mechanism, then the resets (12.4).
waiting(db)                                the proposals as stored, newest first, for the owner's view.

Nothing self-approves (12.3): `supported` -> `approved` is only `decide(..., "approve")`, which only the owner's command
calls; nothing is drafted or applied unless plasticity.active (the owner's `mcs_plasticity` is `propose` and the latest
improvement-ledger row is `retain`); and this module never changes a setting. What the owner approves is the change of
value (scope, parameter, from, to); what decides the apply are the checks made at apply time, never a stored figure.

Writes: mcs_proposals, mcs_profiles, mcs_counts (each transition's count word, inserted once at 0 and then raised), and
through strategies.record the improvement ledger (promote, revert). It never writes `ended`: that is lineage's, and
where Correction 47 asks the lifecycle to end every open proposal, lineage's own statement is called (_end_all). It
never names the holds' table: holds are read through homeostasis.

The forward test is accumulated pass by pass (7.6). `basis` holds the forward score F, the counts at the last pass
(`last_a`, `last_b`) and the pause mark (`paused`, migration 25: the last pass found the scope not clear; a basis
without the key reads as not paused). A pass is every advance of an `experimenting`, `supported` or `approved`
proposal and every apply of an approved one, refused or not. At each pass the scope is clear when it is not suspected
of a change and has no open question of its own (a hold is not a reason: below). The stretch from the last pass to
this one is added to F only when the scope was clear at both (the last pass not paused, this one clear); then,
whatever was added, the counts at the last pass become the counts now and the mark is set to "not clear now". So no
reading that came while the scope was suspected or questioned is ever counted, a stretch is never counted twice, and
`supported` and `approved` proposals keep counting while they wait, so an apply adds only the stretch since the last
pass. Only an `experimenting` proposal takes an outcome, at a pass that is not held (below).

A hold stops a test's moves, never its counting, and never decides it (PREREGISTRATION, Correction 48; the critic's
Q1 of RULINGS_2): while a hold (the owner's pause or the sentinel's) covers a scope, its proposals keep their state and
their place in the limits, F keeps accumulating by the rule above at every pass, held or not (skipping the readings
during a hold would let a pause leave out readings that go against the candidate), and nothing is drafted, given an
outcome, expired or applied there. The outcome is fixed at the pass where F first crosses a bound (stage_two), held or
not: that pass stores it in the basis apart from F (`due`, the outcome, and `due_f`, F then; migration 26 keeps both
only while `experimenting` and refuses to change them, so a decided test is never decided again), and from then on
`due` alone decides the outcome while F goes on by the ordinary rule. It is written at the first pass that is not held
and, for `supported`, at which the owner's attention (7.9) has room; the move removes both keys, and F at that moment
is the F the same readings and passes give without the hold or the wait, so the apply re-checks exactly the F it would
have re-checked. A hold or a full attention limit can delay an outcome, never change it, and never leave out a
reading the ordinary rule counts. A proposal whose basis goes is ended at the pass that finds it, held or not (Q3, not
an outcome a hold defers): `unsupported` when `due` is unsupported, `withdrawn` when it is supported or the proposal is
supported or approved, `inconclusive` when its test reached neither bound. The registry-integrity hold also
rolls every profile in force back (sentinel), which moves the value in force, and that ends the proposals drawn from
it as any rollback does. An `approved` proposal not applied within ENVELOPE.expiry_days of its approval expires
(Correction 48, Q2), as a `supported` one not decided within them does. An apply closes the deficiency its proposal
rested on, `applied`, in its own transaction (Q10); an applied proposal not yet `retained` whose segment ended is
reset (a `reset` revision by `lifecycle`) and withdrawn `segment_ended` by the pass, in its transaction (Q18,
_segment_end); and nothing is drafted from a deficiency opened before a regret rollback of its scope (Q5).

A proposal's history is capped by the schema (HISTORY_MAX bytes). Every terminal move (rolled_back, withdrawn,
rejected, unsupported, inconclusive, expired; lineage's `ended` empties the history) must always fit, so a move that is
not terminal is made only when the history then still leaves TERMINAL_ROOM bytes (the owner's approve: twice that, for
the apply that follows it). The owner's approve that would not leave it is refused in plain words (TOO_MANY); a move of
the system's that would not is replaced by `withdrawn`, so a pass never fails on one proposal.

Every function that reads a table takes the variant as a required keyword (`variant_name`, Correction 36): the
commands pass the product's registered variant, registry.DEFAULT_VARIANT, the arms theirs. Only step's naming
depends on it; the others read counts, suspicion and questions, which do not.

Transactions: step, decide, apply, rollback and stand_down each run in one store.write, inside which every read and
every write is made, so a forget in another connection waits for them or they for it; a transition is a
compare-and-set on `state` (UPDATE ... WHERE state = the state read), and the database refuses every move 12.2 does not
allow. store.write does not nest, and strategies.record and store.set_config open their own, so the revert and the
setting are written first and the resets after them in a second transaction; a reset left undone by a crash is done
by the next step (the resolver already gives today's arithmetic in both states, 7.8).
"""
from __future__ import annotations

import json
import math
import secrets

from ..instance import beliefs, executive, store
from ..instance.errors import Conflict, NotFound, ValidationError
from ..webcortex import strategies
from . import contracts, diagnose, homeostasis, lineage, plasticity, promotion, registry

CAPABILITY = contracts.PLASTICITY_CAPABILITY
PARAMETER = registry.READING_ERROR
DEFAULT = registry.PARAMETERS[PARAMETER].default
ENVELOPE = registry.ENVELOPE
DAY = 86_400.0
SYSTEM, OWNER, SENTINEL = contracts.ACTORS
_BY_LIFECYCLE = contracts.PROFILE_BY[2]
OPEN = contracts.PROPOSAL_OPEN_STATES
_OFF, _SHADOW, _PROPOSE = contracts.SETTABLE_PLASTICITY_MODES
_NO_LONGER_HOLDS, _SEGMENT_ENDED, _REVERTED, _SETTING_OFF = contracts.DEFICIENCY_CLOSE_REASONS[:4]
_APPLIED = contracts.DEFICIENCY_CLOSE_REASONS[6]     # migration 26 (Q10): the apply closed it
DECISIONS = ("approve", "reject", "cancel")
REJECT_CODES = contracts.REJECT_REASONS     # the owner's reasons for a rejection, stored in its history (migration 24)
REVERT_CODES = strategies.REVERT_REASONS
_LEVEL = 2                             # the capability's improvement-ledger level (12.1)


# ---- small helpers ----------------------------------------------------------------------------------------------------

def _clock(now):
    if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now) or now < 0:
        raise ValueError(f"now must be a finite, non-negative number of Unix seconds; got {now!r}")
    return float(now)


def _dumps(value) -> str:
    return json.dumps(value, separators=(",", ":"), allow_nan=False)


def _count(db, event, capability=CAPABILITY):
    """Raise (capability, event) by one: inserted once at 0, then raised (contracts.COUNT_EVENTS)."""
    db.execute("INSERT INTO mcs_counts(capability,event,n) SELECT ?1, ?2, 0 WHERE NOT EXISTS (SELECT 1 FROM mcs_counts "
               "WHERE capability=?1 AND event=?2)", (capability, event))
    db.execute("UPDATE mcs_counts SET n=n+1 WHERE capability=? AND event=?", (capability, event))


def _epochs(db) -> dict:
    """{epoch digest: epoch name}."""
    return {lineage.digest(db, name): name for (name,) in db.execute("SELECT name FROM epochs")}


_COLUMNS = ("id", "capability", "parameter", "scope_digest", "epoch_digest", "deficiency_id", "from_index", "to_index",
            "rule_version", "basis", "state", "outcome", "history", "created_at", "updated_at")


def _proposal(db, pid) -> dict | None:
    row = db.execute(f"SELECT {','.join(_COLUMNS)} FROM mcs_proposals WHERE id=?", (pid,)).fetchone()
    if row is None:
        return None
    out = dict(zip(_COLUMNS, row))
    out["basis"], out["history_text"], out["history"] = json.loads(out["basis"]), out["history"], json.loads(
        out["history"])
    return out


def _open_proposals(db) -> list[dict]:
    return [_proposal(db, pid) for (pid,) in db.execute(
        f"SELECT id FROM mcs_proposals WHERE state IN ({','.join('?' * len(OPEN))}) ORDER BY created_at, id", OPEN)]


def _entry(state, now, by, *, reason=None, outcome=None, db) -> dict:
    out = {"state": state, "at": now, "by": by, "state_version": store.state_version(db)}
    if reason is not None:
        out["reason"] = reason
    if outcome is not None:
        out["outcome"] = outcome
    return out


_OUTCOME_OF = {contracts.SUPPORTED: contracts.SUPPORTED, contracts.UNSUPPORTED: contracts.UNSUPPORTED,
               contracts.INCONCLUSIVE: contracts.INCONCLUSIVE}
_COUNTED = set(contracts.COUNT_EVENTS)

HISTORY_MAX = 4096          # bytes of a proposal's history: the schema's cap on an MCS JSON value (a test holds them equal)
_TERMINAL = tuple(s for s in contracts.PROPOSAL_STATES if s not in OPEN and s != "ended")
# The room one history entry may take, and so the room kept for the terminal entry every proposal must still be able to
# take (module docstring): the longest entry _move or the sentinel writes (the longest terminal state, actor, reason and
# outcome words; a time of the longest float form; a 20-digit state version, more than SQLite's integers hold), its
# comma, and a margin of 64 bytes.
TERMINAL_ROOM = len(_dumps({"state": max(_TERMINAL, key=len), "at": 1.2345678901234567e-308,
                            "by": max(contracts.ACTORS, key=len), "state_version": 10 ** 20 - 1,
                            "reason": max(contracts.REASONS + contracts.DEFICIENCY_CLOSE_REASONS
                                          + contracts.REJECT_REASONS, key=len),
                            "outcome": max(contracts.PROPOSAL_OUTCOMES, key=len)})) + 1 + 64
# The owner's approve refused for want of room in the proposal's history; `{pid}` is the proposal's id (decide and
# _move raise it with the id filled in).
TOO_MANY = ("This suggestion's record has no room left for an approval and what follows it, so it cannot be approved; "
            "`nsf mcs cancel {pid}` withdraws it, and a new one will be made if later readings still support the "
            "change.")


def _fits(p, reserved=1) -> bool:
    """Whether one more entry fits p's history and still leaves room for `reserved` more (module docstring)."""
    return len(p["history_text"].encode()) + TERMINAL_ROOM * (1 + reserved) <= HISTORY_MAX


def _system_move(db, p, state, now, **kw) -> str:
    """A move of the system's to `state`, or to `withdrawn` when `state` is not terminal and would not leave room for
    a terminal entry (module docstring): a pass never fails on one proposal. The state it moved to."""
    if state in OPEN and not _fits(p):
        _move(db, p, "withdrawn", now)
        return "withdrawn"
    _move(db, p, state, now, **kw)
    return state


def _move(db, p, state, now, *, by=SYSTEM, reason=None, basis=None) -> bool:
    """Compare-and-set p from the state it was read in to `state`, with one history entry appended (and, for a
    terminal state, its content_key cleared: Correction 48); the outcome as 12.2 gives it (a forward test's outcome;
    kept through approved, applied, retained, rolled back and withdrawn; cleared when an approval goes unused). Raises
    the count of the new state's word. False when the row moved meanwhile (nothing written). A move to a state that
    is not terminal that would not leave room for a terminal entry raises Conflict(TOO_MANY), nothing written."""
    if state in OPEN and not _fits(p):
        raise Conflict(TOO_MANY.format(pid=p["id"]))
    outcome = _OUTCOME_OF.get(state, p["outcome"])
    if state == "experimenting":
        outcome = None
    entry = _dumps(_entry(state, now, by, reason=reason, outcome=_OUTCOME_OF.get(state), db=db))
    old = p["history_text"]
    history = f"[{entry}]" if old == "[]" else f"{old[:-1]},{entry}]"
    terminal = state not in OPEN       # a terminal row gives up its content_key, so an allowed re-proposal is not refused
    basis = dict(p["basis"] if basis is None else basis)
    if state != "experimenting":       # a decided test's keys live only while experimenting (migration 26)
        basis.pop("due", None)
        basis.pop("due_f", None)
    n = db.execute("UPDATE mcs_proposals SET state=?, outcome=?, history=?, basis=?, updated_at=?, content_key=CASE WHEN ? "
                   "THEN NULL ELSE content_key END WHERE id=? AND state=?",
                   (state, outcome, history, _dumps(basis), max(now, p["updated_at"]),
                    terminal, p["id"], p["state"])).rowcount
    if n and state in _COUNTED:
        _count(db, state)
    return bool(n)


def _not_kept(db, cfg) -> str | None:
    """Why this individual's expired readings are not kept (Correction 47 item 2), or None: diagnose's own test."""
    return diagnose._not_kept(db, cfg)


def _lapsed(db, p) -> bool:
    """Whether expired readings stopped being kept after p was drafted (Correction 47 item 2: open proposals end "from
    the moment that becomes true"), so that p must be treated as ended even when they are kept again and no pass ran
    in between: the owner's setting of consolidation from on to off, as the file records it (store.set_config's
    deletion-log row), with a state version later than p's first history entry. Known limit: the moment room ran out
    under max_consolidated_rows (`no_room`) is not recorded in the file, so a proposal that outlives such a spell with
    no pass in it is not caught here; nothing is lost then, because a reading lost meanwhile deleted or ended its row
    (lineage), and with none lost the readings it was tested on are all still there."""
    row = db.execute("SELECT max(json_extract(effects, '$.state_version')) FROM deletion_log WHERE target_kind=? AND "
                     "target_id='consolidation' AND json_extract(effects, '$.from')=1 AND json_extract(effects, '$.to')=0",
                     (store.SETTING_KIND,)).fetchone()[0]
    return row is not None and bool(p["history"]) and row > p["history"][0]["state_version"]


def _reverted(db) -> bool:
    return diagnose._reverted(db)


def _deficiency(db, did) -> dict | None:
    row = db.execute("SELECT status, close_reason, measure FROM mcs_deficiencies WHERE id=?", (did,)).fetchone()
    return None if row is None else {"status": row[0], "close_reason": row[1], "measure": json.loads(row[2])}


def _open_question(db, epoch) -> bool:
    """An open question in the epoch (7.12 repair 2): an `ask`, `test_reference` or `calibrate` question unresolved."""
    return epoch is not None and db.execute(
        "SELECT 1 FROM pending WHERE epoch=? AND resolved_at IS NULL AND kind IN ('ask','test_reference','calibrate') "
        "LIMIT 1", (epoch,)).fetchone() is not None


def _old_terms(db, epoch) -> dict:
    """The terms the epoch's profiles held for the belief path while the mechanism was active, read from the latest
    revision of each of its scopes now (so a scope reset earlier in the same loop is no longer among them): {(channel,
    root): plasticity.Profile} for each scope whose latest revision holds a value other than the default, in the shape
    plasticity.profiles gives (lane 4-B's recipe for executive.wanted's `terms`)."""
    named = lineage.digester(db)
    latest = {s: (i, r) for s, i, r in db.execute(
        "SELECT p.scope_digest, p.value_index, p.revision FROM mcs_profiles p WHERE p.parameter=? AND p.epoch_digest=? "
        "AND p.revision=(SELECT max(q.revision) FROM mcs_profiles q WHERE q.scope_digest=p.scope_digest AND "
        "q.parameter=p.parameter)", (PARAMETER, named(epoch))) if i != DEFAULT}
    out = {}
    if latest:
        for channel, root in db.execute(
                "SELECT channel, root FROM evidence WHERE epoch=?1 AND consent='learn' AND channel IN ('camera','word') "
                "UNION SELECT channel, root FROM evidence_consolidated WHERE epoch=?1 AND channel IN ('camera','word')",
                (epoch,)):
            found = latest.get(named(epoch, channel, root))
            if found is not None:
                out[(channel, root)] = plasticity.Profile(*plasticity.terms(found[0]), found[0], found[1])
    return out


def _wanted(db, epoch):
    """Step 1 of a profile transition (7.12 repair 1): the question the policy wants under the terms the belief path
    used until this transition, read BEFORE the revision is written; None for no epoch. While the mechanism is active
    those are the profiles in force (executive.wanted reads them: the apply, the owner's rollback); when it is not (the
    setting already off or shadow, the revert row already written, a recovery after a crash or a restore: the
    stand-down's resets, and an owner's rollback in the window before them) the resolver already reads the shipped
    arithmetic, so the old terms are passed (executive.wanted's `terms`, _old_terms), and a question opened under them
    is closed by model change, not as resolved by evidence (7.12). Each is read inside the transaction that writes the
    revision, so the setting cannot change between this read and the write."""
    if epoch is None:
        return None
    if plasticity.active(db, CAPABILITY):
        return executive.wanted(db, epoch)
    return executive.wanted(db, epoch, terms=_old_terms(db, epoch) or None)


def _model_changed(db, epoch, now, revision, transition, before):
    """What every profile transition does beside its revision (7.11, 7.12 repair 1), in the caller's transaction,
    after the revision is written: the epoch's belief revision row with the cause `mcs:profile:r<N>` (always), the
    epoch's open questions that the change supersedes closed (executive.close_superseded, `before` being _wanted read
    before the revision; `transition`: "applied", "rolled back" or "reset"), and the state version moved once."""
    if epoch is not None:
        beliefs.record_revision(db, epoch, now, f"{contracts.REVISION_CAUSE_PREFIX}{revision}", always=True)
        executive.close_superseded(db, epoch, now, (revision, transition), before)
    store.bump_state_version(db)


def _revise(db, scope, epoch_digest, value, state, proposal, row, now, *, by) -> int:
    """Append the scope's next profile revision, written by `by` (contracts.PROFILE_BY); its number."""
    revision = db.execute("SELECT coalesce(max(revision), 0) + 1 FROM mcs_profiles WHERE scope_digest=? AND parameter=?",
                          (scope, PARAMETER)).fetchone()[0]
    if proposal is not None and db.execute("SELECT 1 FROM mcs_proposals WHERE id=? AND scope_digest=?",
                                           (proposal, scope)).fetchone() is None:
        proposal = None
    a, b, start = (row.a, row.b, row.segment_start) if row is not None else (0, 0, 0)
    db.execute("INSERT INTO mcs_profiles(scope_digest, epoch_digest, parameter, revision, value_index, state, "
               "proposal_id, applied_at, applied_state_version, basis, by) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
               (scope, epoch_digest, PARAMETER, revision, value, state, proposal, now, store.state_version(db),
                _dumps({"a": a, "b": b, "segment_start": start}), by))
    return revision


def _same_variant(table, variant_name):
    """The table was read under the variant the caller runs (no default: Correction 36)."""
    if table.get("variant") != registry.variant(variant_name).name:
        raise ValueError(f"the table was read under {table.get('variant')}, not {variant_name}")


# ---- the forward test and the passes (7.6, 12.2) ---------------------------------------------------------------------

def _is_paused(basis) -> bool:
    """Whether the last pass found the scope not clear (`paused`, migration 25: 0 or 1; absent reads as 0)."""
    return basis.get("paused", 0) == 1


def _set_paused(basis, flag) -> None:
    basis["paused"] = 1 if flag else 0


def _clear(row) -> bool:
    """The scope is clear for the forward test (7.6): not suspected of a change, no open question of its own."""
    return not row.suspected and not row.open_question


def _forward(p, row) -> tuple[float, dict]:
    """(F after this pass, the basis to store) for an experimenting, supported or approved proposal p and its scope's
    row now (module docstring: a stretch is added only when the scope was clear at both passes)."""
    basis = dict(p["basis"])
    clear = _clear(row)
    last = (basis["last_a"], basis["last_b"])
    if clear and not _is_paused(basis) and row.a >= last[0] and row.b >= last[1]:
        basis["forward_score"] += plasticity.forward_score(p["to_index"], p["from_index"], last, (row.a, row.b))
    basis["last_a"], basis["last_b"] = row.a, row.b
    _set_paused(basis, not clear)
    return basis["forward_score"], basis


def _store_basis(db, p, basis) -> None:
    """The basis of a pass that moves nothing, written only when it changed."""
    if basis != p["basis"]:
        db.execute("UPDATE mcs_proposals SET basis=? WHERE id=? AND state=?", (_dumps(basis), p["id"], p["state"]))
        p["basis"] = basis


_HISTORY_REASONS = set(contracts.REASONS + contracts.DEFICIENCY_CLOSE_REASONS[1:4] + contracts.REJECT_REASONS)


def _basis_gone(db, p, row) -> tuple[str, str | None] | None:
    """Why an open (not applied) proposal can no longer stand, as (what, the reason its history may carry): the value
    in force moved (a rollback or another apply), its segment ended, or its deficiency closed. None while it stands.
    A hold is not one: it stops a test's moves, not the test (module docstring)."""
    if p["from_index"] != homeostasis.in_force(db, p["scope_digest"]):
        return "moved", None
    if row is not None and row.segment_start != p["basis"]["segment_start"]:
        return "segment", _SEGMENT_ENDED
    d = _deficiency(db, p["deficiency_id"])
    if d is None or d["status"] != contracts.DEFICIENCY_OPEN:
        reason = (d or {}).get("close_reason")
        return "closed", reason if reason in _HISTORY_REASONS else None
    return None


def _due(p, state, now) -> bool:
    """A `supported` proposal not decided, or an `approved` one not applied, within ENVELOPE.expiry_days of the
    latest move into that state (12.2; Correction 48, Q2)."""
    at = [h["at"] for h in p["history"] if h["state"] == state]
    return bool(at) and now - at[-1] >= ENVELOPE.expiry_days * DAY


def advance(db, proposal, now, *, table, variant_name, attention=None) -> str | None:
    """One pass of one non-terminal proposal (an id), inside the caller's transaction; its state afterwards, or None
    when it is not held or not open. `table`: plasticity.table() read in the same transaction. `attention`: a dict
    homeostasis.attention() gave, updated here when a proposal is shown. While a hold covers the scope the forward
    score is still counted and nothing moves but a proposal whose basis went (module docstring)."""
    now = _clock(now)
    _same_variant(table, variant_name)
    p = _proposal(db, proposal)
    if p is None or p["state"] not in OPEN:
        return None
    scope = p["scope_digest"]
    row = table["scopes"].get(scope)
    held = homeostasis.holds(db, scope)
    state = p["state"]
    if state == "drafted":
        return state if held else _system_move(db, p, "experimenting", now)
    if state == "applied":
        ended = _segment_end(db, p, row, now)
        return ended if ended is not None else _retain(db, p, row, now, held)
    due = p["basis"].get("due") if state == "experimenting" else None      # a decided test (Q1): migration 26
    gone = _basis_gone(db, p, row)
    if gone is not None:
        if due == contracts.UNSUPPORTED:     # a bound was reached before the basis went: the result stands
            _move(db, p, contracts.UNSUPPORTED, now)
            return contracts.UNSUPPORTED
        ended = contracts.INCONCLUSIVE if state == "experimenting" and due is None else "withdrawn"
        _move(db, p, ended, now, reason=gone[1])
        return ended
    if row is None:              # the scope's epoch was refused by the belief path: nothing is counted
        return state
    score, basis = _forward(p, row)          # the ordinary pass-by-pass rule, held or not, decided or not
    if state == "experimenting" and due is None:
        due = plasticity.stage_two(score)    # the test is decided at the pass where F first crosses a bound
        if due is not None:
            basis["due"], basis["due_f"] = due, score
    if held:
        _store_basis(db, p, basis)
        return state
    if state == "experimenting":
        # the decided outcome, never F now: written at the first pass not held (and, for `supported`, with room)
        outcome = due
        if outcome == contracts.SUPPORTED:
            attention = homeostasis.attention(db, now) if attention is None else attention
            if not attention["allowed"]:
                outcome = None      # the owner's attention is full: the decided outcome waits for room (7.9)
            else:
                attention["awaiting"] += 1
                attention["shown"] += 1
                attention["allowed"] = (attention["awaiting"] < ENVELOPE.awaiting
                                        and attention["shown"] < ENVELOPE.shown)
        if outcome is None:
            _store_basis(db, p, basis)
            return state
        return _system_move(db, p, outcome, now, basis=basis)
    if _due(p, state, now):                      # supported or approved
        _move(db, p, "expired", now, basis=basis)
        return "expired"
    _store_basis(db, p, basis)
    return state


def _segment_end(db, p, row, now) -> str | None:
    """Correction 48 Q18 (12.2: "an applied proposal is rolled back first"): an `applied` proposal whose revision is
    of a segment other than the scope's current one is rolled back by the system, a `reset` revision to the default
    written by `lifecycle` (no cooldown follows it; the dwell does, as after any revision), and moved to `withdrawn`
    with reason `segment_ended`, in the caller's transaction, at the pass that finds it, held or not (a hold stops
    changes towards a candidate, not the end of one whose basis went: Q3), before _retain can retain it and before
    the sentinel's regret check of the same pass reads it. The reset is written only while its apply is still the
    scope's latest revision (the value in force). None when the proposal stands (or the scope is not read)."""
    if row is None:
        return None
    revs = homeostasis.revisions(db, p["scope_digest"])
    mine = [r for r in revs if r["proposal"] == p["id"] and r["state"] == "applied"]
    if not mine or mine[-1]["segment_start"] == row.segment_start:
        return None
    epoch = _epochs(db).get(p["epoch_digest"])
    revision = None
    if revs[-1] is mine[-1]:
        before = _wanted(db, epoch)
        revision = _revise(db, p["scope_digest"], p["epoch_digest"], DEFAULT, "reset", p["id"], row, now,
                           by=_BY_LIFECYCLE)
    if not _move(db, p, "withdrawn", now, reason=_SEGMENT_ENDED):
        raise Conflict("the proposal changed while its segment's end was written; nothing was written")
    if revision is not None:
        _model_changed(db, epoch, now, revision, "reset", before)
    return "withdrawn"


def _retain(db, p, row, now, held) -> str:
    """applied -> retained: ENVELOPE.retained readings since its apply with no finding (no hold on the scope; a
    regret rollback would have moved it already)."""
    revs = [r for r in homeostasis.revisions(db, p["scope_digest"]) if r["proposal"] == p["id"] and r["state"] ==
            "applied"]
    if not revs or row is None or held:
        return p["state"]
    if homeostasis.since(revs[-1], row.a + row.b, row.segment_start) >= ENVELOPE.retained:
        _move(db, p, "retained", now)
        return "retained"
    return p["state"]


# ---- drafting (12.2, 7.5) ---------------------------------------------------------------------------------------------

def closed_to_opening(db, now):
    """The deficiency sweep's `closed` (Correction 48, Q2; ARCHITECTURE 7.5, "is not held, and change_allowed
    permits"): a callable closed(scope, row, to_index) -> bool, true when homeostasis.change_allowed refuses, at `now`,
    a proposed revision of `scope` (its digest; `row` its plasticity.ScopeScore from the sweep's table) to `to_index`
    (the candidate the sweep would name), whatever the reason: held (the sentinel's hold or the owner's pause, on the
    scope, the capability or everything), dwell, cooldown, budget, reversals. The ruling counts every refusal. It reads
    when it is called, so inside the sweep's store.write it reads what the sweep reads; diagnose may not read holds
    (section 2), so this module builds it, and session.once passes it."""
    now = _clock(now)
    return lambda scope, row, to_index: not homeostasis.change_allowed(db, scope, now, row=row,
                                                                       to_index=to_index)["allowed"]


def draft(db, deficiency, now, *, table, variant_name) -> str | None:
    """A proposal from an open score-gap deficiency (an id), inside the caller's transaction: its id, or None when
    12.2 refuses it. Refused: a deficiency opened before a regret rollback of its scope (Correction 48 Q5); the
    mechanism not active (not promoted, or the setting not `propose`); an individual
    whose expired readings are not kept (Correction 47); a parameter not registered as an experiment; a scope the
    belief path does not hold, suspected of a change, with an open question, or whose segment is not the
    deficiency's; a scope with a non-terminal proposal; a candidate that is the value in force, outside the step or
    the bounds, or excluded for the segment (plasticity.exclusions); homeostasis.change_allowed refusing (holds,
    dwell, cooldown, budget, reversals); and a (scope, from, to, deficiency) already drafted (its content_key, 3.2:
    drafting is idempotent). The candidate is the deficiency's, fixed when it opened (7.5); the naming counts are the
    scope's counts now, so the forward test counts only readings after them (7.6)."""
    now = _clock(now)
    _same_variant(table, variant_name)
    d = db.execute("SELECT capability, scope_digest, epoch_digest, measure, status, opened_state_version FROM "
                   "mcs_deficiencies WHERE id=?", (deficiency,)).fetchone()
    if d is None or d[4] != contracts.DEFICIENCY_OPEN or d[0] != CAPABILITY or json.loads(d[3])["variant"] != variant_name:
        return None
    capability, scope, epoch, measure = d[0], d[1], d[2], json.loads(d[3])
    # Correction 48 Q5: never from a deficiency opened before a regret rollback of its scope (the sweep closes it
    # `rolled_back` at its next pass; this makes the rule hold for a step run without a sweep), by the sweep's own test
    if diagnose._rolled_back_since(diagnose._revisions(db).get(scope, ()), {"opened_state_version": d[5]}):
        return None
    cfg = store.config(db)
    if cfg.mcs_plasticity != _PROPOSE or not plasticity.active(db, CAPABILITY) or _not_kept(db, cfg) is not None:
        return None
    if registry.PARAMETERS[PARAMETER].status != "experiment":
        return None
    row = table["scopes"].get(scope)
    if row is None or row.suspected or row.open_question or row.segment_start != measure["segment_start"]:
        return None
    if db.execute(f"SELECT 1 FROM mcs_proposals WHERE scope_digest=? AND parameter=? AND state IN "
                  f"({','.join('?' * len(OPEN))}) LIMIT 1", (scope, PARAMETER, *OPEN)).fetchone():
        return None
    c, to = homeostasis.in_force(db, scope), measure["to_index"]
    if to == c or registry.project(PARAMETER, to) != to or not registry.step_allowed(
            PARAMETER, c, to, variant_name=measure["variant"]):
        return None
    if to in plasticity.exclusions(db, scope, row.segment_start):
        return None
    if not homeostasis.change_allowed(db, scope, now, row=row, to_index=to)["allowed"]:
        return None
    key = lineage.content_key(db, scope, PARAMETER, c, to, deficiency)
    if db.execute("SELECT 1 FROM mcs_proposals WHERE content_key=?", (key,)).fetchone():
        return None
    pid = contracts.PROPOSAL_ID_PREFIX + secrets.token_hex(contracts.PROPOSAL_ID_HEX // 2)
    basis = {"a": row.a, "b": row.b, "segment_start": row.segment_start, "forward_score": 0.0, "last_a": row.a,
             "last_b": row.b}
    db.execute("INSERT INTO mcs_proposals(id, content_key, capability, parameter, scope_digest, epoch_digest, "
               "deficiency_id, from_index, to_index, rule_version, basis, state, outcome, history, created_at, "
               "updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,NULL,?,?,?)",
               (pid, key, capability, PARAMETER, scope, epoch, deficiency, c, to, measure["variant"], _dumps(basis),
                contracts.PROPOSAL_FIRST_STATE, _dumps([_entry(contracts.PROPOSAL_FIRST_STATE, now, SYSTEM, db=db)]),
                now, now))
    _count(db, contracts.PROPOSAL_FIRST_STATE)
    _move(db, _proposal(db, pid), "experimenting", now)
    return pid


# ---- apply (12.2, 7.12) -----------------------------------------------------------------------------------------------

def _apply(db, p, now, table) -> dict:
    """approved -> applied inside the caller's transaction, or the reason it is not: {"applied", "reason", "state"}
    (and "why", a plain sentence, for `not_kept`). The apply is a pass of the forward test (module docstring): unless
    the scope's segment is not the proposal's, its basis is brought to the counts now whether it applies or not; a
    refusal writes nothing else. An approval not used within ENVELOPE.expiry_days expires (Correction 48, Q2). A clock
    behind the proposal's last history entry is read as that entry's time, so neither `applied_at` nor a history
    entry is ever written earlier than the approval."""
    now = max(now, p["history"][-1]["at"])  # a clock behind the approval never writes a time before it
    scope, epochs = p["scope_digest"], _epochs(db)
    epoch = epochs.get(p["epoch_digest"])
    row = table["scopes"].get(scope)
    held = homeostasis.holds(db, scope)
    score = None
    if row is not None and row.segment_start == p["basis"]["segment_start"]:
        score, basis = _forward(p, row)

    def refused(reason, **extra):
        if score is not None:
            _store_basis(db, p, basis)
        return {"applied": False, "reason": reason, "state": p["state"], **extra}
    why = _not_kept(db, store.config(db))
    if why is not None:                     # R7 (Correction 47 item 2): M1 changes nothing here
        return refused("not_kept", why=diagnose.KEEPS_NOT[why])
    if _lapsed(db, p):                      # ended from the moment they were not kept; the next pass writes it
        return refused("not_kept", why=LAPSED)
    if not plasticity.active(db, CAPABILITY):
        return refused("not_promoted")
    if row is None:
        return refused("not_held")
    if held:
        return refused("held")
    if _due(p, "approved", now):
        _move(db, p, "expired", now, basis=basis if score is not None else None)
        return {"applied": False, "reason": "expired", "state": "expired"}
    c, to = homeostasis.in_force(db, scope), p["to_index"]
    if p["from_index"] != c or registry.project(PARAMETER, to) != to or not registry.step_allowed(
            PARAMETER, c, to, variant_name=p["rule_version"]):
        return refused("projection")
    if score is None:
        return refused("segment")
    if row.suspected:
        return refused("suspected")
    if _open_question(db, epoch):
        return refused(contracts.REASON_OPEN_QUESTION)
    allowed = homeostasis.change_allowed(db, scope, now, row=row, proposal=p["id"])
    if not allowed["allowed"]:
        return refused(allowed["reason"])
    if plasticity.stage_two(score) != contracts.SUPPORTED:
        state = _system_move(db, p, "experimenting", now, basis=basis)
        return {"applied": False, "reason": "forward_score_fell", "state": state}
    _store_basis(db, p, basis)
    p = _proposal(db, p["id"])
    if not _fits(p):
        _move(db, p, "withdrawn", now)
        return {"applied": False, "reason": "history_full", "state": "withdrawn"}
    before = _wanted(db, epoch)
    revision = _revise(db, scope, p["epoch_digest"], to, "applied", p["id"], row, now, by=_BY_LIFECYCLE)
    if not _move(db, p, "applied", now):
        raise Conflict("the proposal changed while it was applied; nothing was applied")
    # Correction 48 Q10: the apply closes the deficiency its proposal rested on, `applied`, in this transaction (by
    # diagnose's own close statement: at the later of now and its opening); a further move needs a new deficiency
    db.execute(diagnose._CLOSE, (contracts.DEFICIENCY_STATUSES[1], now, _APPLIED, p["deficiency_id"],
                                 contracts.DEFICIENCY_OPEN))
    _model_changed(db, epoch, now, revision, "applied", before)
    return {"applied": True, "reason": None, "state": "applied", "revision": revision}


def apply(db, proposal, now, *, variant_name) -> dict:
    """approved -> applied in one transaction (12.2): the individual keeps its expired readings (Correction 47 item 2;
    else reason `not_kept`, with "why" in plain words); the mechanism still promoted; no hold; not expired; the
    projection repeated; the segment unchanged; homeostasis.change_allowed; the scope not suspected and no open
    question in its epoch (7.12); the forward score recomputed on the live counts and still above ln 5 + beta, else the
    approval is not used and it returns to `experimenting`; then the profile revision, the belief revision row, the
    state version. {"applied", "reason", "state"}; NotFound for an unknown id."""
    now = _clock(now)
    with store.write(db):
        p = _proposal(db, proposal)
        if p is None:
            raise NotFound(f"There is no proposal {proposal!r} in this individual.")
        if p["state"] != "approved":
            return {"applied": False, "reason": "not_approved", "state": p["state"]}
        return _apply(db, p, now, plasticity.table(db, variant_name=variant_name))


# ---- the owner's decisions and rollback (12.2, 7.11) -------------------------------------------------------------------

def _stale(db, scope, now):
    """After the value in force of a scope moved: its open proposals drawn from the old value end (an experimenting
    one `inconclusive`, the others but `applied` `withdrawn`)."""
    c = homeostasis.in_force(db, scope)
    for (pid,) in db.execute("SELECT id FROM mcs_proposals WHERE scope_digest=? AND parameter=? AND from_index != ? "
                             "AND state IN ('drafted','experimenting','supported','approved')",
                             (scope, PARAMETER, c)).fetchall():
        p = _proposal(db, pid)
        _move(db, p, contracts.INCONCLUSIVE if p["state"] == "experimenting" else "withdrawn", now)


def _roll_back(db, scope, now, *, by, variant_name, then="rolled_back") -> dict | None:
    """Append a `rolled_back` revision carrying the earlier index (the value before the latest apply) for the scope;
    the applied proposal it names, when it is still `applied`, moves to `then` with `by`. None when the scope's
    latest revision is not an apply."""
    revs = homeostasis.revisions(db, scope)
    if not revs or revs[-1]["state"] != "applied":
        return None
    latest = revs[-1]
    earlier = revs[-2]["value"] if len(revs) > 1 else DEFAULT
    epoch_digest = db.execute("SELECT epoch_digest FROM mcs_profiles WHERE scope_digest=? AND parameter=? AND "
                              "revision=?", (scope, PARAMETER, latest["revision"])).fetchone()[0]
    table = plasticity.table(db, variant_name=variant_name)
    epoch = _epochs(db).get(epoch_digest)
    before = _wanted(db, epoch)
    revision = _revise(db, scope, epoch_digest, earlier, "rolled_back", latest["proposal"],
                       table["scopes"].get(scope), now, by=by)
    _count(db, "rolled_back")
    p = _proposal(db, latest["proposal"]) if latest["proposal"] else None
    if p is not None and p["state"] == "applied":
        _move(db, p, then, now, by=by)
    _stale(db, scope, now)
    _model_changed(db, epoch, now, revision, "rolled back", before)
    return {"scope": scope, "revision": revision, "from": latest["value"], "to": earlier}


def rollback(db, scope, now, *, variant_name) -> dict:
    """The owner's rollback of the scope's profile (7.11; `nsf mcs rollback`), named by its scope digest and the
    parameter, never by a proposal, whose row may be gone (Correction 46 B8). One transaction. {"rolled_back": bool,
    "from", "to", "revision"}; NotFound when the scope has no profile."""
    now = _clock(now)
    with store.write(db):
        if not homeostasis.revisions(db, scope):
            raise NotFound("This individual holds no profile for that source; `nsf mcs history` lists the ones it "
                           "holds.")
        done = _roll_back(db, scope, now, by=OWNER, variant_name=variant_name)
    return {"rolled_back": done is not None, **(done or {})}


def decide(db, proposal, decision, now, *, variant_name, reason=None) -> dict:
    """The owner's decision on a proposal (an id), in one transaction (12.2): "approve" (supported -> approved; refused
    with Conflict(NOT_KEPT) while expired readings are not kept, Correction 47 item 2; with Conflict(NOT_ACTIVE) while
    the mechanism is not active, the window after the owner's setting or revert row before the stand-down withdraws
    it; with Conflict(EXPIRED_UNDECIDED) once ENVELOPE.expiry_days have passed since it became `supported`, at exactly
    that time too, as the next pass expires it, and under a hold as well: a hold delays the writing of the expiry,
    not the owner's 30 days, which count the held time; and with Conflict(TOO_MANY) when its history would not leave
    room for the apply and a terminal move after it; a refusal writes nothing),
    "reject" (supported -> rejected; `reason`, one of REJECT_CODES, is required and stored in its history), "cancel"
    (any non-terminal -> withdrawn; an applied one is rolled back first, by its scope). Returns {"done", "state",
    "was"}; NotFound for an unknown id, Conflict when its state does not allow the decision."""
    now = _clock(now)
    if decision not in DECISIONS:
        raise ValidationError(f"decision must be one of {', '.join(DECISIONS)}")
    if decision == "reject" and reason not in REJECT_CODES:
        raise ValidationError("the reason must be one of " + ", ".join(REJECT_CODES))
    with store.write(db):
        p = _proposal(db, proposal)
        if p is None:
            raise NotFound(f"There is no proposal {proposal!r} in this individual; `nsf mcs proposals` lists them.")
        was = p["state"]
        if decision in ("approve", "reject"):
            if was != contracts.SUPPORTED:
                raise Conflict(_NOT_WAITING.format(state=STATE_WORDS.get(was, was)))
            if decision == "approve":
                why = _not_kept(db, store.config(db))
                if why is not None:
                    raise Conflict(NOT_KEPT.format(why=diagnose.KEEPS_NOT[why]))
                if _lapsed(db, p):
                    raise Conflict(LAPSED)
                if not plasticity.active(db, CAPABILITY):
                    raise Conflict(NOT_ACTIVE)
                if _due(p, contracts.SUPPORTED, now):
                    raise Conflict(EXPIRED_UNDECIDED)
                if not _fits(p, reserved=2):     # room for the apply's entry and a terminal one after it
                    raise Conflict(TOO_MANY.format(pid=p["id"]))
            _move(db, p, "approved" if decision == "approve" else "rejected", now, by=OWNER,
                  reason=reason if decision == "reject" else None)
        else:
            if was not in OPEN:
                raise Conflict(f"That proposal is already {STATE_WORDS.get(was, was)}; there is nothing to cancel.")
            if was == "applied":
                _roll_back(db, p["scope_digest"], now, by=OWNER, variant_name=variant_name, then="withdrawn")
                if _proposal(db, proposal)["state"] == "applied":
                    _move(db, _proposal(db, proposal), "withdrawn", now, by=OWNER)
            else:
                _move(db, p, "withdrawn", now, by=OWNER)
        state = _proposal(db, proposal)["state"]
    return {"done": True, "was": was, "state": state, "reason": reason}


# `{why}` is one of diagnose.KEEPS_NOT's phrases, which carry a colon of their own.
NOT_KEPT = ("This suggestion cannot be approved now, because {why}; NeuroSciFi changes no setting on an individual "
            "that does not keep its expired readings.")
LAPSED = ("This suggestion was made before expired readings stopped being kept (consolidation was turned off), "
          "which ends it; the next session records that, and a new one will be made if later readings still support "
          "the change.")
NOT_ACTIVE = ("This suggestion cannot be approved now: suggested changes are not in use on this individual (the "
              "setting is off or shadow, or the tuning was reverted or never promoted), so it is withdrawn at the "
              "next `nsf mcs session --once`.")
EXPIRED_UNDECIDED = (f"This suggestion was not decided within {ENVELOPE.expiry_days} days of being shown to you, so it "
                     "can no longer be approved; it is ended by the first `nsf mcs session --once` that is not on "
                     "hold (as expired, or as withdrawn if what it rested on changed first), and a new one will be "
                     "made if later readings still support the change.")
_NOT_WAITING = ("That proposal is {state}, not waiting for your decision; only a proposal NeuroSciFi has shown you "
                "can be approved or rejected.")


# ---- resets: the setting off or shadow, the mechanism reverted (7.11, 12.4) -------------------------------------------

def _to_reset(db) -> list[str]:
    """The scopes whose latest revision is not a reset and is an apply or holds a value other than the default."""
    return [s for (s,) in db.execute(
        "SELECT p.scope_digest FROM mcs_profiles p WHERE p.parameter=? AND p.revision=(SELECT max(q.revision) FROM "
        "mcs_profiles q WHERE q.scope_digest=p.scope_digest AND q.parameter=p.parameter) AND p.state != 'reset' AND "
        "(p.state = 'applied' OR p.value_index != ?)", (PARAMETER, DEFAULT))]


def resets_pending(db) -> dict:
    """What the file holds now that a stand-down must still put right (read only): while the mechanism is not active
    (plasticity.active: the setting not `propose`, or the latest ledger row not `retain`), {"reset": scopes that still
    hold an apply or a value other than the default, "open": non-terminal proposals, "deficiencies": open deficiencies
    of the capability}; all 0 while it is active (its profiles are then in force by right) or on a file without the
    Wave 4 tables. Whatever they are, no tuned setting is in use while the mechanism is not active
    (plasticity.profiles reads none then): "reset" not 0 means the resets are still to be written."""
    if not lineage.present_w4(db) or plasticity.active(db, CAPABILITY):
        return {"reset": 0, "open": 0, "deficiencies": 0}
    return {"reset": len(_to_reset(db)), "open": db.execute(
        f"SELECT count(*) FROM mcs_proposals WHERE state IN ({','.join('?' * len(OPEN))})", OPEN).fetchone()[0],
            "deficiencies": sum(d["capability"] == CAPABILITY for d in diagnose.open(db))}


def _stand_down_reason(db, mode) -> str:
    """Why the mechanism is not active: reverted (its latest ledger row is `revert`), the setting not `propose`, or,
    with the setting `propose`, no `retain` row at all (a restored copy from before the promotion): counted as the
    mechanism not being in force, `mechanism_reverted`. Of the registered close reasons (contracts.
    DEFICIENCY_CLOSE_REASONS: no_longer_holds, segment_ended, mechanism_reverted, setting_off, no_candidate,
    rolled_back) none says "never promoted"; `setting_off` would be false (the setting is `propose`) and the other four
    name the evidence or the sentinel, so `mechanism_reverted`, read as "the mechanism is not in force", is the truest;
    a reason of its own would need a schema key (not this module's)."""
    if _reverted(db) or mode == _PROPOSE:
        return _REVERTED
    return _SETTING_OFF


def _stand_down(db, now, reason, *, variant_name) -> dict:
    """Inside the caller's transaction: a `reset` revision for every scope whose latest revision is not a reset and is
    an apply or holds a value other than the default; then every non-terminal proposal withdrawn with `reason`, and
    every open deficiency of the capability closed with it (diagnose.close_open), so none waits for a later sweep."""
    reset = 0
    scopes = _to_reset(db)
    table = plasticity.table(db, variant_name=variant_name) if scopes else None
    epochs = _epochs(db) if scopes else {}
    for scope in scopes:
        latest = homeostasis.revisions(db, scope)[-1]
        epoch_digest = db.execute("SELECT epoch_digest FROM mcs_profiles WHERE scope_digest=? AND parameter=? AND "
                                  "revision=?", (scope, PARAMETER, latest["revision"])).fetchone()[0]
        before = _wanted(db, epochs.get(epoch_digest))
        revision = _revise(db, scope, epoch_digest, DEFAULT, "reset", latest["proposal"], table["scopes"].get(scope),
                           now, by=_BY_LIFECYCLE)
        _model_changed(db, epochs.get(epoch_digest), now, revision, "reset", before)
        reset += 1
    withdrawn = 0
    for p in _open_proposals(db):
        withdrawn += _move(db, p, "withdrawn", now, reason=reason)
    return {"reset": reset, "withdrawn": withdrawn, "closed": diagnose.close_open(db, now, reason)}


def stand_down(db, now, reason, *, variant_name) -> dict:
    """The resets of 7.11 in one transaction: `reason` is "setting_off" (the owner set `mcs_plasticity` to off or
    shadow) or "mechanism_reverted" (the owner's revert). {"reset": profiles reset, "withdrawn": proposals, "closed":
    open deficiencies closed with `reason`}."""
    now = _clock(now)
    if reason not in (_SETTING_OFF, _REVERTED):
        raise ValueError(f"reason must be {_SETTING_OFF} or {_REVERTED}")
    if not lineage.present_w4(db):
        return {"reset": 0, "withdrawn": 0, "closed": 0}
    with store.write(db):
        return _stand_down(db, now, reason, variant_name=variant_name)


def pending_resets(db, now, *, variant_name) -> dict:
    """Correction 48 (Q9): the resets the file still needs, decided from what it holds now (resets_pending: the
    mechanism not active, and a scope still holding an apply or a value other than the default, or a proposal still
    open), whatever left them (a crash between the setting or the ledger row and its resets, a restored checkpoint or
    archive). Written in their own transaction, with the reason _stand_down_reason gives, before the mode is turned to
    shadow or propose or the mechanism is promoted; step does the same at every pass. Nothing while the mechanism is
    active (its profiles are in force by right). {"reset", "withdrawn", "closed"}."""
    now = _clock(now)
    if not lineage.present_w4(db):
        return {"reset": 0, "withdrawn": 0, "closed": 0}
    with store.write(db):
        if not any(resets_pending(db).values()):
            return {"reset": 0, "withdrawn": 0, "closed": 0}
        return _stand_down(db, now, _stand_down_reason(db, store.config(db).mcs_plasticity), variant_name=variant_name)


def _end_all(db) -> int:
    """Correction 47 item 2: every non-terminal proposal of the individual ended, by lineage (only lineage writes
    `ended`, tests/mcs/test_boundaries.py), which counts it once under removed_by_expiry."""
    found = {}
    for pid, cap in db.execute(f"SELECT id, capability FROM mcs_proposals WHERE state IN ({','.join('?' * len(OPEN))})",
                               OPEN):
        found.setdefault(cap, []).append(pid)
    return lineage.end_proposals(db, found).get("mcs_proposals_ended", 0) if found else 0


# ---- one pass (12.2) --------------------------------------------------------------------------------------------------

def step(db, now, *, variant_name) -> dict:
    """One bounded pass of the lifecycle, in one transaction (`nsf mcs session --once` runs it between the
    deficiency sweep and the sentinel).
    - The mechanism not active (the setting "off" or "shadow", a damaged value reading as "off"; or the latest ledger
      row not `retain`): nothing is drafted or moved, and whatever the file still holds of it (resets_pending: a
      profile in force, a proposal or a deficiency still open, left by a crash or brought back by a restore) is reset,
      withdrawn and closed with _stand_down_reason's word.
    - Active, where expired readings are not kept (Correction 47): every open proposal is ended (lineage) and nothing
      is drafted; profiles in force stay under the sentinel's regret check.
    - Otherwise every open proposal drafted before consolidation was last turned off is ended (lineage; _lapsed),
      then each open proposal advances (forward test, expiry, withdrawal, retained), each approved one is applied
      or refused, and each open deficiency of a scope without an open proposal is drafted from where 12.2 allows.
    `variant_name`: the registered variant the pass runs (no default, Correction 36); the table it reads is computed
    under it (its counts, suspicion and questions do not depend on it; the candidate is the deficiency's, named by the
    sweep under the same variant). Returns {"mode", "written", "adapts", "why" (when not), "active", "drafted",
    "moved" ({state: n}, expiries under "expired"), "applied", "refused" ({reason: n}), "ended", "reset", "withdrawn",
    "closed" (deficiencies closed by a stand-down), "held" (open proposals a hold kept from moving; their forward
    score was still counted)}."""
    now = _clock(now)
    registry.variant(variant_name)
    cfg = store.config(db)
    mode = cfg.mcs_plasticity if cfg.mcs_plasticity in (_SHADOW, _PROPOSE) else _OFF
    out = {"mode": mode, "written": False, "adapts": True, "active": False, "drafted": 0, "moved": {}, "applied": 0,
           "refused": {}, "ended": 0, "reset": 0, "withdrawn": 0, "closed": 0, "held": 0}
    if not lineage.present_w4(db):
        return out
    with store.write(db):
        changes = db.total_changes
        why = _not_kept(db, cfg)
        if why is not None:
            out.update(adapts=False, why=diagnose.KEEPS_NOT[why])
        if not plasticity.active(db, CAPABILITY):
            if any(resets_pending(db).values()):
                out.update(_stand_down(db, now, _stand_down_reason(db, cfg.mcs_plasticity), variant_name=variant_name))
        elif why is not None:
            out["ended"] = _end_all(db)
        else:
            out["active"] = True
            lapsed = [p["id"] for p in _open_proposals(db) if _lapsed(db, p)]
            if lapsed:
                out["ended"] = lineage.end_proposals(db, {CAPABILITY: lapsed}).get("mcs_proposals_ended", 0)
            table = plasticity.table(db, variant_name=variant_name)
            attention = homeostasis.attention(db, now)
            for p in _open_proposals(db):
                state = advance(db, p["id"], now, table=table, variant_name=variant_name, attention=attention)
                if state is not None and state != p["state"]:
                    out["moved"][state] = out["moved"].get(state, 0) + 1
                elif state is not None and state != "applied" and homeostasis.holds(db, p["scope_digest"]):
                    out["held"] += 1
            for p in _open_proposals(db):
                if p["state"] == "approved":
                    result = _apply(db, p, now, table)
                    if result["applied"]:
                        out["applied"] += 1
                    else:
                        out["refused"][result["reason"]] = out["refused"].get(result["reason"], 0) + 1
            for d in diagnose.open(db):
                if d["capability"] == CAPABILITY and draft(db, d["id"], now, table=table,
                                                           variant_name=variant_name) is not None:
                    out["drafted"] += 1
        out["written"] = db.total_changes != changes
    return out


# ---- what the owner sees ----------------------------------------------------------------------------------------------

STATE_WORDS = {"drafted": "being prepared", "experimenting": "being checked on new readings",
               "supported": "waiting for your decision", "unsupported": "not supported by the new readings",
               "inconclusive": "stopped before the new readings decided it", "approved": "approved, not yet applied",
               "rejected": "rejected by you",
               "expired": f"expired: {ENVELOPE.expiry_days} days passed before it was decided or, once approved, "
                          "put into use",
               "applied": "applied", "retained": "applied and kept", "rolled_back": "rolled back",
               "withdrawn": "withdrawn",
               "ended": "ended: a reading of its setup was removed, or expired readings stopped being kept"}


def waiting(db, now=None) -> list[dict]:
    """Every proposal as stored, newest first: {id, scope, epoch, state, from, to (indexes), from_value, to_value
    (reading errors), outcome, created_at, updated_at, history, forward_score (None for an ended row), in_force (the
    scope's latest profile revision is this proposal's own apply, whatever the proposal's state now: an
    applied-then-ended or retained proposal reads True, one ended before it was decided False), value_in_force (the
    index the scope's latest revision holds, or the default), value_in_use (the index the belief path uses now:
    value_in_force while the mechanism is active, else the default; see resets_pending), lapsed (expired readings
    stopped being kept after it was drafted, _lapsed: approve and apply refuse it and the next pass ends it; False for
    a row with no history, an `ended` one), room (its history still has room for the owner's approval: the entry, the
    apply's and a terminal one after it, the test decide makes before it raises TOO_MANY), overdue (at `now`: a
    `supported` row not decided, or an `approved` one not applied, within ENVELOPE.expiry_days of its latest move into
    that state, _due: approve refuses it and the next pass not held expires it; False for any other state; None when
    `now` is not given)}."""
    if not lineage.present_w4(db):
        return []
    if now is not None:
        now = _clock(now)
    grid = registry.PARAMETERS[PARAMETER].grid
    active = plasticity.active(db, CAPABILITY)
    out = []
    for (pid,) in db.execute("SELECT id FROM mcs_proposals ORDER BY created_at DESC, id"):
        p = _proposal(db, pid)
        latest = db.execute("SELECT value_index, state, proposal_id FROM mcs_profiles WHERE scope_digest=? AND "
                            "parameter=? ORDER BY revision DESC LIMIT 1", (p["scope_digest"], PARAMETER)).fetchone()
        value = DEFAULT if latest is None else latest[0]
        out.append({"id": pid, "scope": p["scope_digest"], "epoch": p["epoch_digest"], "state": p["state"],
                    "from": p["from_index"], "to": p["to_index"], "from_value": grid[p["from_index"]],
                    "to_value": grid[p["to_index"]], "outcome": p["outcome"], "created_at": p["created_at"],
                    "updated_at": p["updated_at"], "history": p["history"],
                    "forward_score": p["basis"].get("forward_score"),
                    "in_force": latest is not None and latest[1] == "applied" and latest[2] == pid,
                    "value_in_force": value, "value_in_use": value if active else DEFAULT,
                    "lapsed": _lapsed(db, p), "room": _fits(p, reserved=2),
                    "overdue": None if now is None else p["state"] in ("supported", "approved") and _due(
                        p, p["state"], now)})
    return out


# ---- promotion and revert (12.4) --------------------------------------------------------------------------------------

# The checks of 12.4 on the look ledger are promotion.verify's (one reading of the ledger, the look tool's own);
# these two names stay for the commands that import them from here.
verify = promotion.verify
REFUSED = promotion.REFUSED


def _latest(db) -> str | None:
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='improvement_ledger'").fetchone() is None:
        return None
    row = db.execute("SELECT decision FROM improvement_ledger WHERE capability=? ORDER BY id DESC LIMIT 1",
                     (CAPABILITY,)).fetchone()
    return None if row is None else row[0]


def promote(db, capability, ledger_path, result, now, *, variant_name, report=None) -> dict:
    """The owner's promotion (12.4; `nsf mcs promote`): a `retain` row through strategies.record only when
    promotion.verify(ledger_path, result, report=report) holds (`report`: the look tool's verify report; None reads it
    at its committed place beside the ledger). Each refusal is a fixed sentence (ValidationError, promotion.REFUSED);
    the ledger row holds the look's name, line numbers and counts, never a digest. A mechanism already promoted is not
    promoted twice; after a revert the same look may promote again (Correction 48, Q6), the resets left pending being
    written first, and both rows stay. Changes no setting (12.3)."""
    now = _clock(now)
    if capability != CAPABILITY:
        raise ValidationError(REFUSED["capability"])
    checked = promotion.verify(ledger_path, result, report=report)
    if not checked["ok"]:
        raise ValidationError(REFUSED[checked["refused"]])
    if _latest(db) == "retain":
        return {"promoted": False, "already": True} | checked
    pending_resets(db, now, variant_name=variant_name)       # a revert's resets left undone are written before the new row (Correction 48)
    if _latest(db) == "retain":
        return {"promoted": False, "already": True} | checked
    rid = strategies.record(db, capability=CAPABILITY, level=_LEVEL,
                            change="M1 promoted by the owner on a supported look and its supported replication",
                            evidence={"look": checked["look"], "result_line": checked["result_line"],
                                      "replication_line": checked["replication_line"]},
                            generalisation={"replicated": True}, regressions={"harmful_after": False},
                            cost={}, reproducibility={"pinned_files": checked["pinned_files"]},
                            decision="retain", decided_by="owner", now=now)
    return {"promoted": True, "already": False, "ledger_id": rid} | checked


def revert(db, capability, now, *, reason, variant_name) -> dict:
    """The owner's revert (12.4; `nsf mcs revert`): a `revert` row through strategies.record, then, in the next
    transaction, every profile of the capability reset, every open proposal withdrawn and every open deficiency closed,
    all with `mechanism_reverted` (stand_down). `reason`: one of REVERT_CODES. When the latest row is already
    `revert`, no second row is written ("already": True, "ledger_id": None) and only the resets still pending are
    written. {"ledger_id", "already", "reset", "withdrawn", "closed"}."""
    now = _clock(now)
    if capability != CAPABILITY:
        raise ValidationError(REFUSED["capability"])
    if reason not in REVERT_CODES:
        raise ValidationError("the reason must be one of " + ", ".join(REVERT_CODES))
    if _latest(db) == "revert":
        return {"ledger_id": None, "already": True} | pending_resets(db, now, variant_name=variant_name)
    rid = strategies.record(db, capability=CAPABILITY, level=_LEVEL, change=f"reverted by the owner ({reason})",
                            evidence={}, generalisation={}, regressions={}, cost={}, reproducibility={},
                            decision="revert", decided_by="owner", now=now)
    return {"ledger_id": rid, "already": False} | stand_down(db, now, _REVERTED, variant_name=variant_name)


__all__ = ["DECISIONS", "EXPIRED_UNDECIDED", "HISTORY_MAX", "LAPSED", "NOT_ACTIVE", "NOT_KEPT", "REFUSED",
           "REJECT_CODES", "REVERT_CODES", "STATE_WORDS", "TERMINAL_ROOM", "TOO_MANY", "advance", "apply",
           "closed_to_opening", "decide",
           "draft", "pending_resets", "promote", "resets_pending", "revert", "rollback", "stand_down", "step", "verify",
           "waiting"]
