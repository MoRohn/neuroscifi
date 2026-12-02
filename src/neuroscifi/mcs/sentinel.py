"""The sentinel: read-only stability checks with fixed thresholds, and the only two things it may do about them
(docs/mcs/ARCHITECTURE.md 7.10, 11; the Wave 4 rows: regret, reversals, change rate, registry integrity).

check(db, now) -> list[Finding]    reads; writes nothing.
enforce(db, findings, now)         one transaction: an uncleared hold inserted (reversals: on the scope; change rate:
                                   on the capability; registry integrity: on everything, and every profile in force
                                   rolled back to the default as for regret, without the reason, the revision written
                                   by 'integrity': no cooldown follows it and it is not counted as a regret rollback,
                                   Correction 48 Q5; the proposal's history entry is still by the sentinel), or, for
                                   regret, a
                                   `rolled_back` revision carrying the default appended to the scope's profile, with
                                   the applied proposal it names moved to `rolled_back` (by the sentinel, reason
                                   `regret`) when it is still `applied`. It never clears a hold, never applies, never
                                   drafts, and never refuses a rollback.

| Check | Threshold (THRESHOLDS) | Action |
| regret of a profile in force (7.10) | R >= ln 8 - beta, R the forward log score of the default against the value in
  force on the readings since that value came into force (a new segment counts from zero) | roll back to the
  default; no hold |
| reversals (7.10) | an open deficiency whose candidate would be the scope's second change of direction between proposed
  revisions within 128 readings | hold on the scope |
| change rate (7.9) | more than 3 applied revisions of a scope within 64 readings (a defect: apply enforces it) | hold
  on the capability |
| registry integrity | registry.digest() differs from PIN, compiled here | hold on everything |

Why the learner cannot alter it: this module imports none of the learner's modules (plasticity, diagnose, homeostasis,
lifecycle), and they may not import it or name its table (tests/mcs/test_boundaries.py). It reads the counts through
the ledger (ledger.prequential: the belief path's own segment counts, Correction 45) and computes the regret with its
own copy of the closed form of 7.2, which a test holds equal bit for bit to plasticity.regret_score; its thresholds
are the frozen record THRESHOLDS, pinned by tests/mcs/test_sentinel_pin.py and derived from registry.ENVELOPE, whose
digest is PIN. Its one import beyond section 2's list is lineage.digest (a scope's digest, to find the segment of a
scope by its name): lineage is the forget module, not the learner.

The value in force is the latest revision's index (3.1). A profile is in force when that index is not the default;
its counts "at apply" are the counts stored in that revision (an owner's rollback to a non-default value is watched
from its own revision on). The regret check and the integrity rollbacks act only while the belief path uses the
profiles (_in_use: the mechanism active); in the window after the owner's setting or revert row and before the
lifecycle's stand-down they do nothing, and the stand-down resets those profiles.

Known limit (registered, round-3 review p9b_anchor.py): after a confirmed change that came after an apply is
forgotten, the segment starts earlier and the revision's own counts anchor the check, so the readings beyond them
include some taken before the apply; R can then differ either way from R on the readings since the apply alone.
No product path to this state was found: governance deletes changepoints only together with the scope's own
forget, which also deletes the scope's profiles.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal, localcontext
import hashlib
import json
import math
import numbers
import secrets

from ..instance import beliefs, executive, store
from . import contracts, ledger, lineage, registry

CAPABILITY = contracts.PLASTICITY_CAPABILITY
PARAMETER = registry.READING_ERROR
GRID = registry.PARAMETERS[PARAMETER].grid
DEFAULT = registry.PARAMETERS[PARAMETER].default
# The registry's digest as pinned (tests/mcs/test_registry_pin.py): a registry that differs holds everything.
PIN = "c73661ebab7739e43155c5359b1512911bae22f5d1637bd745917e429abf5de9"
_LOG_HALF = math.log(.5)
_MAX_COUNT = 10 ** 12          # plasticity.MAX_COUNT (tests/mcs/test_lifecycle_r3.py holds them equal)
_BY_REGRET, _BY_INTEGRITY = contracts.PROFILE_BY[1], contracts.PROFILE_BY[3]


def _at_or_above(odds, band) -> float:
    """The smallest float at or above ln(odds) - band, from 120-digit decimal arithmetic (a computed R compared
    with it by >= gives the answer of the exact comparison)."""
    with localcontext() as ctx:
        ctx.prec = 120
        exact = Decimal(odds).ln() - Decimal(band)
    value = float(exact)
    return math.nextafter(value, math.inf) if Decimal(value) < exact else value


@dataclass(frozen=True)
class Thresholds:
    regret_odds: int
    band: float
    rollback_at_or_above: float
    revisions: int
    revision_window: int
    reversals: int
    reversal_window: int


THRESHOLDS = Thresholds(regret_odds=registry.ENVELOPE.regret_odds, band=registry.ENVELOPE.band,
                        rollback_at_or_above=_at_or_above(registry.ENVELOPE.regret_odds, registry.ENVELOPE.band),
                        revisions=registry.ENVELOPE.revisions, revision_window=registry.ENVELOPE.revision_window,
                        reversals=registry.ENVELOPE.reversals, reversal_window=registry.ENVELOPE.reversal_window)
CHECKS = ("regret", "reversals", "change_rate", "registry_integrity")


@dataclass(frozen=True)
class Finding:
    """One finding: `check` (CHECKS), the hold `target` it calls for (all, capability, scope; None for regret), the
    scope's digest (None for all and capability), the figure and its threshold, and for regret the revision it
    concerns and the value in force it would roll back."""
    check: str
    target: str | None
    scope: str | None
    value: float
    threshold: float
    revision: int | None = None
    value_index: int | None = None


# ---- the regret statistic, the sentinel's own copy of the closed form (7.2, 7.10) ------------------------------------

def _lse2(x, y):
    high = max(x, y)
    return high + math.log1p(math.exp(-abs(x - y)))


def _score(a, b, index):
    e = GRID[index]
    hit, miss = math.log1p(-e), math.log(e)
    return _LOG_HALF + _lse2(b * hit + a * miss, a * hit + b * miss)


def _whole(value, what) -> int:
    if isinstance(value, bool) or not isinstance(value, numbers.Integral) or not 0 <= value <= _MAX_COUNT:
        raise ValueError(f"The {what} must be a whole number from 0 to {_MAX_COUNT}; got {value!r}")
    return int(value)


def _pair(value, what) -> tuple[int, int]:
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise ValueError(f"The {what} must be a pair of counts (ones, zeros); got {value!r}")
    return _whole(value[0], f"count of ones of the {what}"), _whole(value[1], f"count of zeros of the {what}")


def regret_score(applied_index, at_apply, now) -> float:
    """R = [l_now(default) - l_apply(default)] - [l_now(applied) - l_apply(applied)] in one shot (7.10). Its inputs
    are refused as plasticity.regret_score refuses them (ValueError): a grid index, two pairs of whole counts from 0 to
    _MAX_COUNT (plasticity.MAX_COUNT, a test holds them equal), the counts now at least those at apply."""
    if isinstance(applied_index, bool) or not isinstance(applied_index, numbers.Integral) or not \
            0 <= applied_index < len(GRID):
        raise ValueError(f"The value in force must be a grid index of {PARAMETER}, from 0 to {len(GRID) - 1}; got "
                         f"{applied_index!r}")
    applied_index = int(applied_index)
    (a0, b0), (a1, b1) = _pair(at_apply, "counts before"), _pair(now, "counts after")
    if a1 < a0 or b1 < b0:
        raise ValueError(f"The counts after {(a1, b1)} must be at least the counts before {(a0, b0)}: one segment's "
                         "counts only grow")
    return (_score(a1, b1, DEFAULT) - _score(a0, b0, DEFAULT)) - (_score(a1, b1, applied_index)
                                                                  - _score(a0, b0, applied_index))


# ---- reading the file -------------------------------------------------------------------------------------------------

def _segments(db, epoch) -> dict:
    """{scope digest: (ones, zeros, segment start)} of the epoch's camera and word scopes: the counts of
    ledger.prequential (the belief path's segment) and the start of each scope's current segment (its latest
    confirmed change or the mechanism's, as beliefs counts it)."""
    counted = ledger.prequential(db, epoch)
    confirmed = beliefs.changes(db, epoch)["confirmed"]
    mechanism = confirmed.get("mechanism", [])[-1:]
    out = {}
    for channel, root in db.execute(
            "SELECT channel, root FROM evidence WHERE epoch=?1 AND consent='learn' AND channel IN ('camera','word') "
            "UNION SELECT channel, root FROM evidence_consolidated WHERE epoch=?1 AND channel IN ('camera','word')",
            (epoch,)):
        digest = lineage.digest(db, epoch, channel, root)
        start = max([*confirmed.get(beliefs.scope_of(channel, root), [])[-1:], *mechanism], default=0)
        c = counted.get(digest, {"ones": 0, "zeros": 0})
        out[digest] = (c["ones"], c["zeros"], start)
    return out


def _in_use(db) -> bool:
    """Whether the belief path uses the profiles in force now: plasticity.active's reading, made here because this
    module may not import the learner (a test holds the two equal): the owner's `mcs_plasticity` one of
    contracts.ACTIVE_MODES and the capability's latest improvement-ledger row `retain`. While it is false (the setting
    off or shadow, or the revert row written, and the lifecycle's stand-down not yet run) the regret check reads no
    profile and the integrity check rolls none back: no tuned value is in use, the stand-down resets each, and a
    rollback by 'sentinel' there would start a cooldown and count toward "rolled back twice" for a value never used
    since."""
    if store.plasticity_mode(db) not in contracts.ACTIVE_MODES or db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='improvement_ledger'").fetchone() is None:
        return False
    latest = db.execute("SELECT decision FROM main.improvement_ledger WHERE capability=? ORDER BY id DESC LIMIT 1",
                        (CAPABILITY,)).fetchone()
    return latest is not None and latest[0] == "retain"


def _latest(db) -> list[tuple]:
    """(scope, epoch digest, revision, value, state, proposal, basis) of each scope's latest revision."""
    return [(s, e, r, v, st, p, json.loads(b)) for s, e, r, v, st, p, b in db.execute(
        "SELECT p.scope_digest, p.epoch_digest, p.revision, p.value_index, p.state, p.proposal_id, p.basis FROM "
        "mcs_profiles p WHERE p.parameter=? AND p.revision=(SELECT max(q.revision) FROM mcs_profiles q WHERE "
        "q.scope_digest=p.scope_digest AND q.parameter=p.parameter) ORDER BY p.scope_digest", (PARAMETER,))]


def _since_position(basis_start, position, n, start):
    """Where a row named or revised at `position` (a reading count of the segment that began at `basis_start`) lies in
    the current segment (n readings, starting at `start`): its own position when the segment is the same; else 0
    when the row is of an earlier segment (every reading of this one came after it) and n (none came after) when of a
    later one."""
    if basis_start == start:
        return position
    return 0 if basis_start < start else n


def _too_fast(positions) -> bool:
    """More than THRESHOLDS.revisions applied revisions within THRESHOLDS.revision_window readings: some
    revisions + 1 of the positions (reading counts) lie fewer than revision_window readings apart."""
    positions = sorted(positions)
    return any(positions[i + THRESHOLDS.revisions] - positions[i] < THRESHOLDS.revision_window
               for i in range(len(positions) - THRESHOLDS.revisions))


def check(db, now) -> list[Finding]:
    """Every finding of the Wave 4 checks (the module's docstring), in a fixed order: registry integrity, change
    rate, reversals, regret (scopes in digest order). Read only."""
    if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now):
        raise ValueError(f"now must be a finite number of Unix seconds; got {now!r}")
    found = []
    if registry.digest() != PIN:
        found.append(Finding("registry_integrity", "all", None, 1.0, 0.0))
    if not lineage.present_w4(db):
        return found
    latest = _latest(db)
    deficiencies = [(s, e, json.loads(m)) for s, e, m in db.execute(
        "SELECT scope_digest, epoch_digest, measure FROM mcs_deficiencies WHERE status='open' AND capability=? "
        "ORDER BY scope_digest", (CAPABILITY,))]
    applied = {}
    for s, e, b in db.execute("SELECT scope_digest, epoch_digest, basis FROM mcs_profiles WHERE parameter=? AND "
                              "state='applied'", (PARAMETER,)):
        applied.setdefault((s, e), []).append(json.loads(b))
    wanted = {e for s, e, *_ in latest} | {e for _, e, _ in deficiencies} | {e for _, e in applied}
    if not wanted:
        return found
    names = {lineage.digest(db, name): name for (name,) in db.execute("SELECT name FROM epochs")}
    counts = {}
    for e in sorted(wanted):
        if e in names:
            try:
                counts.update(_segments(db, names[e]))
            except beliefs.ValidationError:      # an epoch the belief path refuses: nothing is read there
                continue
    rate = []
    for (s, _), revs in sorted(applied.items()):
        if s not in counts:
            continue
        a, b, start = counts[s]
        if _too_fast([_since_position(r["segment_start"], r["a"] + r["b"], a + b, start) for r in revs
                      if r["segment_start"] >= start]):
            rate.append(s)
    if rate:
        found.append(Finding("change_rate", "capability", None, float(len(rate)), float(THRESHOLDS.revisions)))
    in_force = {s: v for s, _, _, v, *_ in latest}
    held = {s for (s,) in db.execute("SELECT scope_digest FROM mcs_holds WHERE target='scope' AND cleared_at IS NULL "
                                     "AND reason='reversals'")}
    for s, _, measure in deficiencies:
        if s not in counts or s in held:
            continue
        a, b, start = counts[s]
        c, to = in_force.get(s, DEFAULT), measure["to_index"]
        if to == c:
            continue
        rows = []
        for pid, frm, dest, state, basis, created in db.execute(
                "SELECT id, from_index, to_index, state, basis, created_at FROM mcs_proposals WHERE scope_digest=? "
                "AND parameter=? AND json_extract(basis, '$.segment_start')=?", (s, PARAMETER, start)):
            basis = json.loads(basis)
            rows.append((basis["readings"] if state == "ended" else basis["a"] + basis["b"], created, pid,
                         (dest > frm) - (dest < frm)))
        rows = [d for p, _, _, d in sorted(rows) if p > a + b - THRESHOLDS.reversal_window] + [(to > c) - (to < c)]
        changes = sum(1 for x, y in zip(rows, rows[1:]) if x != y)
        if changes > THRESHOLDS.reversals:
            found.append(Finding("reversals", "scope", s, float(changes), float(THRESHOLDS.reversals)))
    for s, _, revision, value, state, proposal, basis in (latest if _in_use(db) else ()):
        if value == DEFAULT or s not in counts:
            continue
        a, b, start = counts[s]
        if state == "applied" and basis["segment_start"] < start and proposal is not None and db.execute(
                "SELECT 1 FROM mcs_proposals WHERE id=? AND state='applied'", (proposal,)).fetchone():
            # an applied proposal, not yet retained, whose segment ended (a later one began): the lifecycle's pass
            # resets it and withdraws it before this check in every session (Correction 48 Q18), so a check run
            # outside a session (a command's) does not take it first; a segment that now starts EARLIER (a confirmed
            # change forgotten) is not an end, and stays under the check below
            continue
        # The revision's own counts anchor the check when its segment is the current one, and also when the current
        # segment starts earlier (a confirmed change after the apply was forgotten, so the readings before it joined
        # the segment): the readings beyond those counts are then the ones since the apply and some taken before it,
        # and R is the default's score against the value in force on all of them, never silenced. A revision of an
        # earlier segment (a confirmed change came after it) is checked on the new segment from zero (7.10).
        at = (basis["a"], basis["b"]) if basis["segment_start"] >= start and basis["a"] <= a and basis["b"] <= b \
            else (0, 0)
        r = regret_score(value, at, (a, b))
        if r >= THRESHOLDS.rollback_at_or_above:
            found.append(Finding("regret", None, s, r, THRESHOLDS.rollback_at_or_above, revision, value))
    return found


# ---- acting on the findings --------------------------------------------------------------------------------------------

_REASON = {"reversals": "reversals", "change_rate": "change_rate", "registry_integrity": "registry_integrity"}


def _hold(db, finding, now) -> bool:
    reason = _REASON[finding.check]
    capability = None if finding.target == "all" else CAPABILITY
    if db.execute("SELECT 1 FROM mcs_holds WHERE cleared_at IS NULL AND target=? AND reason=? AND scope_digest IS ? "
                  "LIMIT 1", (finding.target, reason, finding.scope)).fetchone():
        return False
    db.execute("INSERT INTO mcs_holds(id, target, capability, scope_digest, at, by, reason, cleared_at, cleared_by) "
               "VALUES(?,?,?,?,?,?,?,NULL,NULL)",
               (contracts.HOLD_ID_PREFIX + secrets.token_hex(contracts.HOLD_ID_HEX // 2), finding.target, capability,
                finding.scope, now, "sentinel", reason))
    return True


def _count(db, event):
    db.execute("INSERT INTO mcs_counts(capability,event,n) SELECT ?1, ?2, 0 WHERE NOT EXISTS (SELECT 1 FROM mcs_counts "
               "WHERE capability=?1 AND event=?2)", (CAPABILITY, event))
    db.execute("UPDATE mcs_counts SET n=n+1 WHERE capability=? AND event=?", (CAPABILITY, event))


def _roll_back(db, finding, now) -> bool:
    """The regret rollback of 7.10 (or the integrity one), only while the scope's latest revision is still the one
    the finding read and its profile is in use (_in_use, read in this transaction: the setting cannot change before
    the revision is written, so the terms executive.wanted reads below are the ones in force)."""
    if not _in_use(db):
        return False
    latest = db.execute("SELECT revision, value_index, epoch_digest, proposal_id FROM mcs_profiles WHERE scope_digest=? "
                        "AND parameter=? ORDER BY revision DESC LIMIT 1", (finding.scope, PARAMETER)).fetchone()
    if latest is None or (latest[0], latest[1]) != (finding.revision, finding.value_index):
        return False
    revision, _, epoch_digest, proposal = latest
    names = {lineage.digest(db, name): name for (name,) in db.execute("SELECT name FROM epochs")}
    epoch = names.get(epoch_digest)
    counts = (0, 0, 0)
    if epoch is not None:
        counts = _segments(db, epoch).get(finding.scope, counts)
    if proposal is not None and db.execute("SELECT 1 FROM mcs_proposals WHERE id=?", (proposal,)).fetchone() is None:
        proposal = None
    version = store.state_version(db)
    before = executive.wanted(db, epoch) if epoch is not None else None   # 7.12 repair 1: read before the revision
    db.execute("INSERT INTO mcs_profiles(scope_digest, epoch_digest, parameter, revision, value_index, state, "
               "proposal_id, applied_at, applied_state_version, basis, by) VALUES(?,?,?,?,?,'rolled_back',?,?,?,?,?)",
               (finding.scope, epoch_digest, PARAMETER, revision + 1, DEFAULT, proposal, now, version,
                json.dumps({"a": counts[0], "b": counts[1], "segment_start": counts[2]}, separators=(",", ":")),
                _BY_REGRET if finding.check == "regret" else _BY_INTEGRITY))
    _count(db, "rolled_back")
    row = db.execute("SELECT state, history, updated_at FROM mcs_proposals WHERE id=?", (proposal,)).fetchone() \
        if proposal is not None else None
    if row is not None and row[0] == "applied":
        entry = {"state": "rolled_back", "at": now, "by": "sentinel", "state_version": version}
        if finding.check == "regret":
            entry["reason"] = contracts.REASON_REGRET
        entry = json.dumps(entry, separators=(",", ":"))
        history = f"[{entry}]" if row[1] == "[]" else f"{row[1][:-1]},{entry}]"
        db.execute("UPDATE mcs_proposals SET state='rolled_back', history=?, updated_at=?, content_key=NULL WHERE id=? "
                   "AND state='applied'", (history, max(now, row[2]), proposal))
    if epoch is not None:
        beliefs.record_revision(db, epoch, now, f"{contracts.REVISION_CAUSE_PREFIX}{revision + 1}", always=True)
        executive.close_superseded(db, epoch, now, (revision + 1, "rolled back"), before)
    store.bump_state_version(db)
    return True


def enforce(db, findings, now) -> dict:
    """Act on `findings` (from check) in one transaction: {"holds": holds inserted, "rolled_back": profiles rolled
    back}. A hold already standing for the same target and reason is not inserted twice; a regret finding whose
    revision is no longer the scope's latest (the owner or a forget acted meanwhile) does nothing."""
    if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now):
        raise ValueError(f"now must be a finite number of Unix seconds; got {now!r}")
    out = {"holds": 0, "rolled_back": 0}
    if not findings or not lineage.present_w4(db):
        return out
    with store.write(db):
        for finding in findings:
            if finding.check == "regret":
                out["rolled_back"] += _roll_back(db, finding, now)
                continue
            out["holds"] += _hold(db, finding, now)
            if finding.check == "registry_integrity":
                # a hold suspends changes, not a profile in force (plasticity.profiles reads no hold), so no value of a
                # registry that is not the pinned one keeps acting: every profile in force goes back to the default
                for scope, _, revision, value, *_ in _latest(db):
                    if value != DEFAULT:
                        out["rolled_back"] += _roll_back(db, Finding("registry_integrity", None, scope, 0.0, 0.0,
                                                                     revision, value), now)
    return out


def pinned() -> str:
    """The SHA-256 of the canonical JSON of THRESHOLDS (tests/mcs/test_sentinel_pin.py pins it)."""
    text = json.dumps(asdict(THRESHOLDS), sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode("ascii")).hexdigest()


__all__ = ["CHECKS", "PIN", "THRESHOLDS", "Finding", "check", "enforce", "pinned", "regret_score"]
