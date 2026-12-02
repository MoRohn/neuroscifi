"""The change limits of M1 (docs/mcs/ARCHITECTURE.md 7.9, 7.10, 11; PREREGISTRATION 7 "Envelope constants",
Corrections 46 and 47): the Wave 4 rows of section 11 only. Read only: nothing here writes.

change_allowed(db, scope, now, ...)   whether a proposed revision of the scope may be drafted or applied now, and
                                      if not, the one reason (the first refusal, in the order below), with the
                                      figures it was decided on.
attention(db, now)                    the proposals awaiting the owner and the showings of the last 30 days (7.9),
                                      and whether one more may be shown.
holds(db, scope=None)                 the uncleared holds that cover a scope (on everything, on the capability, on
                                      the scope), or with no scope those on everything and on the capability.
in_force(db, scope)                   the value in force of the scope's reading error: the index of its latest
                                      profile revision, whatever its state, or the default (3.1, Correction 47 3b).

"Readings" are the learning readings of the scope's own current segment (7.9), as the belief path tallies them
(plasticity.table): a proposal's position is the scope's reading count when it was named (`basis` a + b, or an
`ended` row's `readings`), a revision's the count at the revision (`basis` a + b). Every proposal row of the segment
counts, the `ended` rows included (Correction 47); a loss of one of the scope's own readings deleted its rows, so the
limits count again from nothing. The checks, in order (the first refusal is returned):

  held       an uncleared hold on everything, on the capability, or on the scope (section 11; cleared only by the
             owner's `nsf mcs resume`)
  dwell      fewer than ENVELOPE.dwell readings since the scope's latest revision of any state (7.9)
  cooldown   fewer than ENVELOPE.cooldown readings since its latest `rolled_back` revision (7.10)
  budget     the proposal would be more than ENVELOPE.revisions proposed revisions among the last
             ENVELOPE.revision_window readings (7.9)
  reversals  it would be more than ENVELOPE.reversals changes of direction between proposed revisions among the
             last ENVELOPE.reversal_window readings (7.10); the sentinel holds such a scope (sentinel.check)

Dwell and cooldown are the deficiency sweep's own rule (diagnose._resting; a test holds the two verdicts equal), so
drafting and applying never disagree with the sweep about whether a scope is cooling: only revisions of the scope's
current segment count (one of an earlier or a later segment holds nothing back), the readings since a revision being
the counts now less the counts it stored. Dwell: the latest revision, whoever wrote it, has fewer than ENVELOPE.dwell.
Cooldown: ANY `rolled_back` revision of the current segment by the regret check (`by` 'sentinel', 7.10) or by the
owner (`by` 'owner': not in 7.10, which names the sentinel's; kept because it only refuses more, and the owner's
rollback excludes its value besides, 7.5) has fewer than ENVELOPE.cooldown (a later revision, a reset say, never cuts
it short), read from the revision's own `by` (migration 24; a revision written before it has none and counts as the
owner's, as plasticity.exclusions reads it). A rollback for registry integrity (`by` 'integrity', Correction 48 Q5)
or by the lifecycle starts none: it is not a judgement on the value.

Not here: change rate and registry integrity (the sentinel's, section 11: they hold, they do not refuse one revision),
and admission of background work (`admit`, Wave 5: there is no background MCS activity in Wave 4).
"""
from __future__ import annotations

import json
import math

from . import contracts, plasticity, registry

CAPABILITY = contracts.PLASTICITY_CAPABILITY
PARAMETER = registry.READING_ERROR
DEFAULT = registry.PARAMETERS[PARAMETER].default
ENVELOPE = registry.ENVELOPE
DAY = 86_400.0
INTEGRITY = contracts.PROFILE_BY[3]        # a rollback for registry integrity (Correction 48, Q5)
COOLING = contracts.PROFILE_BY[:2]         # the writers whose rollback starts the cooldown: owner, sentinel
REFUSALS = ("held", "dwell", "cooldown", "budget", "reversals")


def in_force(db, scope) -> int:
    """The value in force of the scope's reading error (3.1): its latest profile revision's index, or the default."""
    row = db.execute("SELECT value_index FROM mcs_profiles WHERE scope_digest=? AND parameter=? ORDER BY revision DESC "
                     "LIMIT 1", (scope, PARAMETER)).fetchone()
    return DEFAULT if row is None else row[0]


def holds(db, scope=None) -> list[dict]:
    """The uncleared holds covering `scope` (on everything, on the capability, on that scope), oldest first; without
    a scope, those on everything and on the capability. Each {id, target, scope, at, by, reason}."""
    where = "target='all' OR (target='capability' AND capability=?1)"
    params = [CAPABILITY]
    if scope is not None:
        where += " OR (target='scope' AND scope_digest=?2)"
        params.append(scope)
    return [{"id": i, "target": t, "scope": s, "at": at, "by": by, "reason": reason}
            for i, t, s, at, by, reason in db.execute(
                f"SELECT id, target, scope_digest, at, by, reason FROM mcs_holds WHERE cleared_at IS NULL AND ({where}) "
                "ORDER BY at, id", params)]


def revisions(db, scope) -> list[dict]:
    """The scope's profile revisions, first to last: {revision, value, state, proposal, at, a, b, segment_start, by
    (who wrote it: owner, sentinel, lifecycle or integrity; 'owner' for a revision written before migration 24)}."""
    out = []
    for rev, value, state, proposal, at, basis, by in db.execute(
            "SELECT revision, value_index, state, proposal_id, applied_at, basis, coalesce(by, 'owner') FROM mcs_profiles "
            "WHERE scope_digest=? AND parameter=? ORDER BY revision", (scope, PARAMETER)):
        b = json.loads(basis)
        out.append({"revision": rev, "value": value, "state": state, "proposal": proposal, "at": at, "a": b["a"],
                    "b": b["b"], "segment_start": b["segment_start"], "by": by})
    return out


def proposals(db, scope, segment_start) -> list[dict]:
    """Every proposal row of the scope's segment that starts at `segment_start`, `ended` rows included, in the order
    they were named: {id, state, from, to, position (the scope's reading count at naming)}."""
    out = []
    for pid, state, frm, to, basis, created in db.execute(
            "SELECT id, state, from_index, to_index, basis, created_at FROM mcs_proposals WHERE scope_digest=? "
            "AND parameter=? AND json_extract(basis, '$.segment_start')=?", (scope, PARAMETER, segment_start)):
        b = json.loads(basis)
        position = b["readings"] if state == "ended" else b["a"] + b["b"]
        out.append({"id": pid, "state": state, "from": frm, "to": to, "position": position, "created": created})
    out.sort(key=lambda p: (p["position"], p["created"], p["id"]))
    return out


def since(revision, n, segment_start) -> int:
    """Readings of the current segment (n readings, starting at `segment_start`) since a revision (module docstring)."""
    if revision["segment_start"] == segment_start:
        return max(0, n - revision["a"] - revision["b"])
    return n if revision["segment_start"] < segment_start else 0


def _direction(frm, to):
    return (to > frm) - (to < frm)


def reversal_count(directions) -> int:
    """Changes of direction between consecutive proposed revisions."""
    return sum(1 for x, y in zip(directions, directions[1:]) if x != y)


def change_allowed(db, scope, now, *, row=None, to_index=None, proposal=None) -> dict:
    """Whether a proposed revision of `scope` (its digest) may be drafted, or, with `proposal` (an id), applied now.

    `row`: the scope's plasticity.ScopeScore (read here when not given: one plasticity.table()); `to_index`: the index
    a new proposal would move to (for the reversal rule; with `proposal`, the proposal's own). `now` is the caller's
    clock; every limit here is in readings, none in time. Returns {"allowed", "reason" (None or one of REFUSALS),
    "readings" (the segment's), "since_revision", "since_rollback", "in_window", "reversals", "holds" (their
    reasons)}. A scope the belief path does not hold (forgotten, or of an epoch it refused) is refused as held:
    nothing may move there."""
    if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now):
        raise ValueError(f"now must be a finite number of Unix seconds; got {now!r}")
    if row is None:
        row = plasticity.table(db, variant_name=registry.DEFAULT_VARIANT)["scopes"].get(scope)
    held = [h["reason"] for h in holds(db, scope)]
    out = {"allowed": False, "reason": None, "readings": None, "since_revision": None, "since_rollback": None,
           "in_window": None, "reversals": None, "holds": held}
    if row is None:
        out["reason"] = "held"
        return out
    n, start = row.a + row.b, row.segment_start
    out["readings"] = n
    revs = revisions(db, scope)
    if revs and revs[-1]["segment_start"] == start:
        out["since_revision"] = since(revs[-1], n, start)
    cooling = [since(r, n, start) for r in revs if r["segment_start"] == start and r["state"] == "rolled_back"
               and r["by"] in COOLING]
    if cooling:
        out["since_rollback"] = min(cooling)
    rows = proposals(db, scope, start)
    if proposal is not None:
        mine = [p for p in rows if p["id"] == proposal]
        if not mine:
            raise ValueError("the proposal is not one of the scope's current segment")
        to_index, frm, position = mine[0]["to"], mine[0]["from"], mine[0]["position"]
        rows = [p for p in rows if p["id"] != proposal]
    else:
        frm, position = in_force(db, scope), n
    budget = [p for p in rows if p["position"] > position - ENVELOPE.revision_window]
    out["in_window"] = len(budget) + 1
    window = [p for p in rows if p["position"] > position - ENVELOPE.reversal_window]
    directions = [_direction(p["from"], p["to"]) for p in window]
    if to_index is not None:
        directions.append(_direction(frm, to_index))
    out["reversals"] = reversal_count(directions)
    if held:
        out["reason"] = "held"
    elif out["since_revision"] is not None and out["since_revision"] < ENVELOPE.dwell:
        out["reason"] = "dwell"
    elif out["since_rollback"] is not None and out["since_rollback"] < ENVELOPE.cooldown:
        out["reason"] = "cooldown"
    elif out["in_window"] > ENVELOPE.revisions:
        out["reason"] = "budget"
    elif out["reversals"] > ENVELOPE.reversals:
        out["reason"] = "reversals"
    out["allowed"] = out["reason"] is None
    return out


def attention(db, now) -> dict:
    """The owner's attention (7.9): {"awaiting": proposals `supported` now, "shown": showings to the owner in the last
    ENVELOPE.shown_days days, "allowed": whether one more may be shown}. 7.9 registers the limit as "at most 6 shown
    per individual per 30 days" and 7.6 says a proposal is shown when it is `supported`, so the unit is a showing:
    every move into `supported` within the window counts once, whatever became of the proposal later (read from its
    history: a proposal shown, approved, sent back to `experimenting` and shown again counts twice). An `ended` row
    keeps no history (Correction 46), so one that had reached `supported` counts once, by its last update before it
    was ended (at or after it was last shown)."""
    cutoff = now - ENVELOPE.shown_days * DAY
    awaiting = db.execute("SELECT count(*) FROM mcs_proposals WHERE state=?", (contracts.SUPPORTED,)).fetchone()[0]
    shown = db.execute(
        "SELECT count(*) FROM mcs_proposals p, json_each(p.history) h WHERE p.state != 'ended' "
        "AND json_extract(h.value, '$.state')=?1 AND json_extract(h.value, '$.at') >= ?2", (contracts.SUPPORTED, cutoff)
    ).fetchone()[0] + db.execute(
        "SELECT count(*) FROM mcs_proposals WHERE state = 'ended' AND outcome=?1 AND updated_at >= ?2",
        (contracts.SUPPORTED, cutoff)).fetchone()[0]
    return {"awaiting": awaiting, "shown": shown,
            "allowed": awaiting < ENVELOPE.awaiting and shown < ENVELOPE.shown}


__all__ = ["COOLING", "REFUSALS", "attention", "change_allowed", "holds", "in_force", "proposals", "revisions", "since"]
