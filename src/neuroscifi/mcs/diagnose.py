"""The score-gap deficiency, the only deficiency MCS stores, and the directive's failure classes as a mapping onto
records (docs/mcs/ARCHITECTURE.md 2, 5, 7.5; PREREGISTRATION Corrections 46 and 47).

sweep(db, now, variant_name=..., closed=...)
                 One pass over every scope: computes plasticity.table() once and names each scope's candidate from it.
                 Opens a deficiency (criterion `score_gap`) for a scope whose gate opens (ln Omega > ln 4 + beta, not
                 suspected of a change, no open question, a candidate not excluded for its segment and not the value
                 in force) at a sweep where the mechanism is active and the scope is not closed to opening (`closed`,
                 below); while one is open, follows the scope's own counts in its `measure`, names its next candidate
                 when the one it holds is excluded or rests on a terminal proposal, and never closes it nor changes
                 its candidate while a proposal resting on it is not terminal (Correction 48); closes it with a fixed
                 reason: `no_longer_holds` (ln Omega <= beta; or, while the mechanism is active, its candidate is the
                 value in force: the coordinator's rule, below), `segment_ended` (a confirmed change started a new
                 segment), `mechanism_reverted` (the capability's latest improvement-ledger row is `revert`),
                 `no_candidate` (every projection excluded), `rolled_back` (a profile revision of the scope is a
                 regret rollback the sentinel wrote after the deficiency opened: the sentinel may not write this
                 table, so the closing is derived here at the next sweep). The only writer of mcs_deficiencies.
                 Nothing opens for a scope within a cooldown or its dwell (Correction 48): while any rollback by the
                 sentinel or the owner of its current segment has fewer than ENVELOPE.cooldown readings of the segment
                 since it, or its latest revision (anyone's) fewer than ENVELOPE.dwell. An open deficiency is not
                 affected by either.
close_open(db, now, reason, scope=None)
                 Closes every open deficiency of the capability, or of one scope, with `reason` (`setting_off` or
                 `mechanism_reverted` from lifecycle.stand_down, `rolled_back` from the sentinel's regret rollback),
                 inside the caller's transaction; how many it closed. The other writer of mcs_deficiencies here.
open(db)         The open deficiencies, as stored.
classes(db)      The failure classes of section 5 that this version decides, each with its count and the record that
                 decides it, and the classes section 5 calls undetermined. Computed; nothing is stored.

What each setting does (`mcs_plasticity`, section 15):
- "off" (and a damaged value, which reads as "off"): the sweep reads nothing but the setting and writes nothing.
  Deficiencies left open from before stay as they are; closing them with `setting_off` belongs to the change of the
  setting, in its own transaction (the command that sets it is the lifecycle lane's).
- "shadow": "the score table and what would be proposed, nothing drafted". The sweep computes everything and writes
  nothing: its result says what it would update and close. Section 15 does not say whether a deficiency row is
  "drafted"; it is not written in shadow (the side that writes less). It would open none: shadow is not `propose`
  (Correction 48, Q11, below).
- "propose": the sweep writes, in one transaction (store.write). A deficiency opens, and a candidate is named, only
  while the mechanism is active: the setting `propose` and the capability's latest improvement-ledger row `retain`
  (plasticity.active; Correction 48, Q11: "while the mechanism is not active ... the sweep opens no deficiency and
  names no candidate", as 7.5's "change_allowed permits" and 12.2's refusal of every draft on an unpromoted mechanism
  say). Never promoted, reverted (every open one then closes `mechanism_reverted` here), off or shadow: nothing opens
  and nothing is re-named. Deficiencies already open when it stops being active are the stand-down's (lifecycle:
  closed `setting_off` or `mechanism_reverted`); until it runs the sweep still follows their counts and closes them by
  the rules above.
Whatever the setting, on an individual whose expired readings are not kept (consolidation off, or no room left under
`max_consolidated_rows`) the sweep opens nothing and names no candidate (Correction 47, item 2), and its result says
so ("adapts": False, with the reason). Open deficiencies there are still followed and closed by the rules above.

What a row holds (Correction 46, R1): `measure` has exactly a, b (the scope's own counts), segment_start, to_index
(the candidate named at opening, fixed) and variant. No odds, no pooled prior, no preview: they are computed on read.
Times: a deficiency is closed (by the sweep or close_open) at the later of `now` and its own opened_at, so a clock
that runs behind a stored time never makes a close raise and a stored time is never moved backwards; an opening and
an update of a measure compare no stored time.
Ids are `md_` and 32 random hex characters (secrets); the scope and its epoch are digests. Nothing here moves the
state version: a deficiency changes no belief.

Closed to opening (Correction 48, Q2: 7.5 literal, "is not held, and change_allowed permits"). This module may not read
holds (section 2), so the caller passes `closed`, a required callable closed(scope, row, to_index) -> bool, built by a
module that may (lifecycle.closed_to_opening, which session.once passes): true when the scope (its digest; `row` its
plasticity.ScopeScore from this sweep's table) is held (the sentinel's hold or the owner's pause) or when
homeostasis.change_allowed refuses a proposed revision to `to_index`, the candidate this sweep would name (dwell,
cooldown, the budget of 3 in 64, the reversal rule). It is asked only for a scope whose gate opens, inside the sweep's
store.write in `propose`, and no deficiency opens where it is true. It closes nothing that is open: a deficiency
already open stays open through a hold or a refusal, follows its counts and may be re-named, and closes only by the
rules above (so a draft after a hold rests on a deficiency that opened above ln 4 + beta at a sweep that allowed the
change). The dwell and the cooldown are also applied here without it (_resting), from the profile revisions (as
exclusions reads them); a test holds the two verdicts equal.

A candidate equal to the value in force (not ruled by the critic: the coordinator's decision under Correction 48): a
deficiency names a change, so none opens whose candidate would be the value in force, and an open one whose candidate
has become it (an owner's rollback to that value, say) with no non-terminal proposal resting on it closes
`no_longer_holds` (the gap it named against the old value no longer holds; never while a proposal runs, Q17); a new
one may then open by the opening rule above, against the value now in force.
"""
from __future__ import annotations

import json
import math
import secrets

from ..instance import store
from . import contracts, ledger, lineage, plasticity, registry

CAPABILITY = contracts.PLASTICITY_CAPABILITY
CRITERION = contracts.DEFICIENCY_CRITERIA[0]
_NO_LONGER_HOLDS, _SEGMENT_ENDED, _REVERTED, _SETTING_OFF, _NO_CANDIDATE = contracts.DEFICIENCY_CLOSE_REASONS[:5]
_ROLLED_BACK = contracts.DEFICIENCY_CLOSE_REASONS[5]          # migration 25: the sentinel's regret rollback
_PROFILE_ROLLED_BACK = contracts.PROFILE_STATES[1]
_OPEN, _CLOSED = contracts.DEFICIENCY_STATUSES
_OFF, _SHADOW, _PROPOSE = contracts.SETTABLE_PLASTICITY_MODES
KEEPS_NOT = {"consolidation_off": "expired readings are not kept: consolidation is off",
             "no_room": "expired readings are not kept: no room is left under max_consolidated_rows"}
# Closed at the later of `now` and the row's own opened_at: a clock behind a stored time never makes a close raise
# (the schema refuses closed_at < opened_at), and a stored time is never moved backwards.
_CLOSE = "UPDATE main.mcs_deficiencies SET status=?, closed_at=max(?, opened_at), close_reason=? WHERE id=? AND status=?"


def _measure(row, to_index, variant):
    return json.dumps({"a": row.a, "b": row.b, "segment_start": row.segment_start, "to_index": to_index,
                       "variant": variant}, separators=(",", ":"))


def _not_kept(db, cfg):
    """Why this individual's expired readings are not kept (Correction 47, item 2), or None when they are."""
    if not cfg.consolidation:
        return "consolidation_off"
    room = store.consolidation_room(db, cfg)
    return "no_room" if room == 0 else None


def _reverted(db):
    """Whether the capability's latest improvement-ledger row is `revert`."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='improvement_ledger'").fetchone() is None:
        return False
    latest = db.execute("SELECT decision FROM main.improvement_ledger WHERE capability=? ORDER BY id DESC LIMIT 1",
                        (CAPABILITY,)).fetchone()
    return latest is not None and latest[0] == "revert"


def open(db) -> list[dict]:     # noqa: A001 - ARCHITECTURE 2 names it so
    """The open deficiencies, oldest first: {id, capability, scope, epoch (digests), criterion, measure (parsed),
    opened_at, opened_state_version}. Empty on a file without the Wave 4 tables."""
    if not lineage.present_w4(db):
        return []
    return [{"id": i, "capability": c, "scope": s, "epoch": e, "criterion": k, "measure": json.loads(m),
             "opened_at": at, "opened_state_version": v}
            for i, c, s, e, k, m, at, v in db.execute(
                "SELECT id, capability, scope_digest, epoch_digest, criterion, measure, opened_at, opened_state_version "
                "FROM main.mcs_deficiencies WHERE status=? ORDER BY opened_at, id", (_OPEN,))]


def _running(db, deficiency):
    """(whether a proposal resting on the deficiency is non-terminal, whether one is terminal)."""
    states = {state for (state,) in db.execute("SELECT state FROM main.mcs_proposals INDEXED BY mcs_proposals_deficiency "
                                               "WHERE deficiency_id=?", (deficiency,))}
    running = bool(states & set(contracts.PROPOSAL_OPEN_STATES))
    return running, bool(states - set(contracts.PROPOSAL_OPEN_STATES))


def _revisions(db):
    """{scope digest: [(state, by, applied_state_version, basis)]} of every profile revision of each scope, oldest
    first. A revision written before migration 24 has no `by` and reads as the owner's (as plasticity.exclusions reads
    it)."""
    out = {}
    for scope, state, by, version, basis in db.execute(
            "SELECT scope_digest, state, coalesce(by, 'owner'), applied_state_version, basis FROM main.mcs_profiles "
            "WHERE parameter=? ORDER BY scope_digest, revision", (plasticity.PARAMETER,)):
        out.setdefault(scope, []).append((state, by, version, json.loads(basis)))
    return out


def _rolled_back_since(revisions, deficiency):
    """Whether any of the scope's revisions is a regret rollback by the sentinel written at or after the moment
    `deficiency` opened, whatever was written after it (an owner's reset, a stand-down). Compared: the revision's
    applied_state_version (the state version the sentinel read before writing it, which it then bumps in the same
    transaction, sentinel._roll_back) against the deficiency's opened_state_version. A deficiency open before the
    rollback opened at that version or an earlier one (the sweep moves no version); one opened after it opened at the
    bumped version or a later one, so it is never taken for the first."""
    return any(state == _PROFILE_ROLLED_BACK and by == "sentinel" and version >= deficiency["opened_state_version"]
               for state, by, version, _ in revisions)


def _resting(revisions, row):
    """Whether no deficiency may open for the scope yet (7.9, 7.10, Correction 48), counting the readings of its current
    segment since a revision as the counts now against the counts the revision stored: while ANY rollback by the
    sentinel or the owner of the current segment has fewer than ENVELOPE.cooldown since it (a later revision, an
    owner's reset say, never cuts a cooldown short), or while the latest revision, whoever wrote it (an apply, a
    reset, a rollback by `integrity` or `lifecycle`), has fewer than ENVELOPE.dwell. A revision of an earlier segment
    holds nothing back."""
    def since(basis):
        return row.a + row.b - basis["a"] - basis["b"]

    current = [(state, by, basis) for state, by, _, basis in revisions
               if basis.get("segment_start") == row.segment_start]
    if any(state == _PROFILE_ROLLED_BACK and by in ("sentinel", "owner") and since(basis) < registry.ENVELOPE.cooldown
           for state, by, basis in current):
        return True
    latest = revisions[-1][3] if revisions else None
    return latest is not None and latest.get("segment_start") == row.segment_start \
        and since(latest) < registry.ENVELOPE.dwell


def _plan(db, variant, reverted, adapts, closed):
    """(table, [what to open], [(id, new measure)], [(id, reason)]) from the readings held now; nothing written.
    The mechanism is active when plasticity.active holds (Q11): its setting is `propose` (the plan runs only in shadow
    and propose, and shadow is not active) and the latest ledger row `retain`.

    An open deficiency (Correction 48):
    - closes `mechanism_reverted` while the capability's latest ledger row is `revert`; `rolled_back` when any of the
      scope's profile revisions is a regret rollback by the sentinel written after the deficiency opened
      (_rolled_back_since; the sentinel may not write this table, so the closing is derived here, at the next sweep);
      and `segment_ended` when a confirmed change started a new segment of its scope, whatever its proposals;
    - while a proposal resting on it is non-terminal (drafted to applied: its forward test runs, or its value is in
      force), it neither closes `no_longer_holds` nor changes its candidate; it follows the scope's own counts;
    - otherwise it closes `no_longer_holds` when ln Omega <= beta; and, only while the mechanism is active (Q11: no
      candidate is named otherwise), it closes `no_longer_holds` when its candidate is the value in force (the
      coordinator's rule, module docstring), and when its candidate is excluded or rests on a terminal proposal it
      takes the next candidate by 7.5's order from the live counts and the pool (plasticity.next_candidate), or closes
      `no_candidate` when every projection is excluded. Neither a hold nor `closed` stops this (Q2).
    Nothing opens unless the mechanism is active (Q11); and then not for a scope within its dwell or cooldown
    (_resting), nor one whose candidate is the value in force, nor one `closed` gives as closed to opening (Q2)."""
    active = plasticity.active(db, CAPABILITY)
    table = plasticity.table(db, variant_name=variant)
    scopes = table["scopes"]
    opened = {d["scope"]: d for d in open(db) if d["capability"] == CAPABILITY}
    revisions = _revisions(db)
    to_open, to_update, to_close = [], [], []
    for scope, d in opened.items():
        row = scopes.get(scope)
        if row is None:            # the scope's epoch was refused, or the scope is gone: left as it is
            continue
        measure = d["measure"]
        if reverted:
            to_close.append((d["id"], _REVERTED))
            continue
        if _rolled_back_since(revisions.get(scope, ()), d):
            to_close.append((d["id"], _ROLLED_BACK))
            continue
        if row.segment_start != measure["segment_start"]:
            to_close.append((d["id"], _SEGMENT_ENDED))
            continue
        running, ended = _running(db, d["id"])
        to_index = measure["to_index"]
        if not running:
            if plasticity.closes(row.posterior) or active and to_index == row.posterior.in_force:
                to_close.append((d["id"], _NO_LONGER_HOLDS))
                continue
            excluded = plasticity.exclusions(db, scope, row.segment_start) if active else None
            if excluded is not None and (ended or to_index in excluded):
                named = plasticity.next_candidate(row.posterior, excluded=excluded)
                if named is None:
                    to_close.append((d["id"], _NO_CANDIDATE))
                    continue
                to_index = named.to_index
        if (row.a, row.b, to_index) != (measure["a"], measure["b"], measure["to_index"]):
            to_update.append((d["id"], _measure(row, to_index, measure["variant"])))
    if adapts and active:
        closing = {i for i, _ in to_close}
        for scope, row in scopes.items():
            if scope in opened and opened[scope]["id"] not in closing or _resting(revisions.get(scope, []), row):
                continue
            excluded = plasticity.exclusions(db, scope, row.segment_start)
            named = plasticity.candidate(db, scope, variant_name=variant, table=table, excluded=excluded)
            if named is not None and named.to_index != row.posterior.in_force \
                    and not closed(scope, row, named.to_index):
                to_open.append((scope, row, named))
    return table, to_open, to_update, to_close


def sweep(db, now, *, variant_name, closed) -> dict:
    """One pass of the score-gap deficiency over every scope (see the module's docstring), under the registered
    variant `variant_name` (a required argument: Correction 36). `closed` (required, Correction 48 Q2): the callable
    closed(scope, row, to_index) -> bool that says a scope is closed to opening (held, or change_allowed refusing the
    candidate `to_index`); the product's is lifecycle.closed_to_opening(db, now). Returns {"mode", "adapts" (False with
    "why" where expired readings are not kept), "variant", "opened", "updated", "closed" (counts; in shadow what would
    be done, with "written": False), "unreadable" (epoch digests the belief path refused)}. A sparse or empty
    individual is the ordinary case: nothing opens, and the result says so with zeros."""
    if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now) or now < 0:
        raise ValueError(f"now must be a finite, non-negative number of Unix seconds; got {now!r}")
    if not callable(closed):
        raise ValueError("closed must be a callable closed(scope, row, to_index) -> bool, as "
                         f"lifecycle.closed_to_opening gives it; got {type(closed).__name__}")
    variant = registry.variant(variant_name).name
    cfg = store.config(db)
    mode = cfg.mcs_plasticity if cfg.mcs_plasticity in (_SHADOW, _PROPOSE) else _OFF
    out = {"mode": mode, "written": False, "opened": 0, "updated": 0, "closed": 0}
    if mode == _OFF or not lineage.present_w4(db):
        return out
    why = _not_kept(db, cfg)
    out.update(adapts=why is None, variant=variant)
    if why is not None:
        out["why"] = KEEPS_NOT[why]
    reverted = _reverted(db)
    if mode == _SHADOW:
        table, to_open, to_update, to_close = _plan(db, variant, reverted, why is None, closed)
        out.update(opened=len(to_open), updated=len(to_update), closed=len(to_close), unreadable=table["unreadable"])
        return out
    with store.write(db):
        table, to_open, to_update, to_close = _plan(db, variant, reverted, why is None, closed)
        for ident, reason in to_close:
            db.execute(_CLOSE, (_CLOSED, now, reason, ident, _OPEN))
        for ident, measure in to_update:
            db.execute("UPDATE main.mcs_deficiencies SET measure=? WHERE id=? AND status=?", (measure, ident, _OPEN))
        version = store.state_version(db)
        for scope, row, named in to_open:
            db.execute("INSERT INTO main.mcs_deficiencies(id, capability, scope_digest, epoch_digest, criterion, measure, "
                       "opened_at, opened_state_version, status) VALUES(?,?,?,?,?,?,?,?,?)",
                       (contracts.DEFICIENCY_ID_PREFIX + secrets.token_hex(contracts.DEFICIENCY_ID_HEX // 2),
                        CAPABILITY, scope, row.epoch, CRITERION, _measure(row, named.to_index, named.variant), now,
                        version, _OPEN))
    out.update(written=True, opened=len(to_open), updated=len(to_update), closed=len(to_close),
               unreadable=table["unreadable"])
    return out


def close_open(db, now, reason, *, scope=None) -> int:
    """Close every open deficiency of the capability, or with `scope` (a scope digest) only that scope's, with close
    reason `reason` at `now`, and return how many it closed. `reason` is one of contracts.DEFICIENCY_CLOSE_REASONS as
    it stands at the call: lifecycle.stand_down passes `setting_off` or `mechanism_reverted`, the sentinel's regret
    rollback `rolled_back`. It runs inside the caller's store.write (which does not nest): it opens no transaction and
    raises RuntimeError outside one. Each is closed at the later of `now` and its own opened_at: a stored time is
    never moved backwards. Proposals are not touched. 0 on a file without the Wave 4 tables."""
    if reason not in contracts.DEFICIENCY_CLOSE_REASONS:
        raise ValueError(f"a deficiency's close reason is one of {contracts.DEFICIENCY_CLOSE_REASONS}; got {reason!r}")
    if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now) or now < 0:
        raise ValueError(f"now must be a finite, non-negative number of Unix seconds; got {now!r}")
    if scope is not None and not isinstance(scope, str):
        raise ValueError(f"A scope is named by its digest (lineage.digest), a string; got {type(scope).__name__}")
    if not db.in_transaction:
        raise RuntimeError("close_open runs inside the caller's store.write; no transaction is open")
    if not lineage.present_w4(db):
        return 0
    return sum(db.execute(_CLOSE, (_CLOSED, now, reason, d["id"], _OPEN)).rowcount
               for d in open(db) if d["capability"] == CAPABILITY and scope in (None, d["scope"]))


# The classes of section 5 that cannot be decided from records in the product.
UNDETERMINED = ("retrieval_failure", "reasoning_error", "incorrect_causal_assumption", "poor_strategy_selection",
                "intrinsic_unpredictability")


def classes(db) -> dict:
    """The directive's failure classes that this version decides from records (section 5), each {"count", "record"}:
    environmental change (changes the owner confirmed: `changepoints`), contextual misinterpretation (an
    `epoch.match` prediction settled against the side it gave, p >= 0.5 read as "continues": the ledger), and the
    learning-mechanism setting (open score-gap deficiencies: `mcs_deficiencies`, the only class stored by MCS); and
    "undetermined": the five classes section 5 says the product cannot decide. Computed on read; nothing stored."""
    confirmed = db.execute("SELECT count(*) FROM changepoints WHERE confirmed=1").fetchone()[0] \
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='changepoints'").fetchone() else 0
    wrong = sum(1 for r in ledger.settled(db, "epoch.match")
                if (r.distribution["p"] >= 0.5) != bool(r.outcome["value"]))
    gaps = sum(1 for d in open(db) if d["criterion"] == CRITERION)
    return {"environmental_change": {"count": confirmed, "record": "changepoints"},
            "contextual_misinterpretation": {"count": wrong, "record": "epoch.match"},
            "learning_mechanism_setting": {"count": gaps, "record": "mcs_deficiencies"},
            "undetermined": UNDETERMINED}
