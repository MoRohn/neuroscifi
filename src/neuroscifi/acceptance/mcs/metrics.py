"""The metrics of the M1 look (EVALUATION_PLAN 7; PREREGISTRATION 3 and 7), per instance and arm, computed by the
evaluator from the generator's truth and an arm's run (arms.run), never from the product's own ledger. Measurement
only.

Every function takes the World (truth included: the parent's copy) and the run's result. A loss is in nats per
reading, a rate is returned as (numerator, denominator) for the ratio of sums with instances as clusters
(EVALUATION_PLAN 8.3), so that stats.ratio_bounds takes it as it is. Choices the documents leave open are fixed
here and named where they are made ("this lane's reading").
"""
from __future__ import annotations

import hashlib
import math

from . import arms
from .driver_b import canonical
from .worlds import controls as world_controls
from .worlds import draws

HORIZON = 100
CAP = {"DD": 64, "REC": 128}             # EVALUATION_PLAN 7.2: restricted means
FA_WINDOW = 64                           # "no true change of that scope in the preceding 64 readings of the epoch"
SETTLED = 0.37                           # a belief is settled at p at least 0.37 from 0.5 (beliefs.IDENTIFIABLE_MARGIN)
RIGHT_RUN = 3                            # recovery and mastery: right at three consecutive probes
RETENTION_STEP, RETENTION_GAP = 5, 10    # mastered at a = 5, 10, 15, ...; judged at a + 10
OUTLIER = 2.0                            # outlier scopes: true odds of error differ from the centre by a factor >= 2
PERSISTENCE = (51, 100)                  # P: cycles 51 to 100
QUESTION_KINDS = ("ask", "calibrate", "test_reference")


def _odds(p: float) -> float:
    return p / (1 - p)


def scopes(world: draws.World, *, which: str = "scored") -> set:
    """Roots of the scored scopes, or of a subset of them: "late" (born late), "outlier" (true odds of error, at its
    start, differ from the instance's centre by a factor of OUTLIER or more), "profiled" (every camera root and
    partner, scored or not)."""
    out = set()
    centre = world.truth["instance"]["centre"]
    for s in world.truth["scopes"]:
        if which == "profiled":
            if s["channel"] != "reference":
                out.add(s["root"])
            continue
        if not s["scored"]:
            continue
        if which == "late" and not s["late_born"]:
            continue
        if which == "outlier":
            ratio = _odds(s["error"]) / _odds(centre)
            if max(ratio, 1 / ratio) < OUTLIER:
                continue
        out.add(s["root"])
    return out


def _selected(world, *, horizon=HORIZON, roots=None, cycles=None) -> list:
    roots = scopes(world) if roots is None else roots
    lo, hi = cycles or (1, horizon)
    return [i for i, r in enumerate(world.readings) if r["root"] in roots and lo <= r["cycle"] <= min(hi, horizon)]


def loss(world: draws.World, q, *, horizon=HORIZON, roots=None, cycles=None, weighting="readings") -> float | None:
    """Mean excess log loss KL(Bern(theta) || Bern(q)), q clipped to [0.001, 0.999] (PREREGISTRATION 3), over the
    selected scored readings: reading-weighted, or stream-weighted (each scope's own mean, then their mean). None when
    nothing is selected."""
    theta = draws.true_probabilities(world)
    picked = _selected(world, horizon=horizon, roots=roots, cycles=cycles)
    if not picked:
        return None
    if weighting == "readings":
        return math.fsum(world_controls.excess(theta[i], q[i]) for i in picked) / len(picked)
    per: dict = {}
    for i in picked:
        per.setdefault(world.readings[i]["root"], []).append(world_controls.excess(theta[i], q[i]))
    return math.fsum(math.fsum(v) / len(v) for v in per.values()) / len(per)


def realised(world: draws.World, q, *, horizon=HORIZON) -> float | None:
    """Mean realised log loss of the corrected readings (reported beside the excess log loss)."""
    picked = _selected(world, horizon=horizon)
    if not picked:
        return None
    total = 0.0
    for i in picked:
        r = world.readings[i]
        p = min(1 - world_controls.CLIP, max(world_controls.CLIP, q[i]))
        total += -math.log(p if r["bit"] ^ r["action"] else 1 - p)
    return total / len(picked)


def calibration(world: draws.World, q, *, horizon=HORIZON) -> float | None:
    """Mean squared distance between q and theta (CAL)."""
    theta = draws.true_probabilities(world)
    picked = _selected(world, horizon=horizon)
    return math.fsum((q[i] - theta[i]) ** 2 for i in picked) / len(picked) if picked else None


def clipped(world: draws.World, q, *, horizon=HORIZON) -> int:
    return sum(1 for i in _selected(world, horizon=horizon) if not world_controls.CLIP <= q[i] <= 1 - world_controls.CLIP)


# ---- the downstream metrics (EVALUATION_PLAN 7.2) -------------------------------------------------------------------

def _counts_through(world: draws.World) -> dict:
    """{root: [readings of the scope delivered through the end of cycle c, for c = 0..H]}."""
    out = {s["root"]: [0] * (world.horizon + 1) for s in world.truth["scopes"]}
    for r in world.readings:
        out[r["root"]][r["cycle"]] += 1
    for root, row in out.items():
        for c in range(1, len(row)):
            row[c] += row[c - 1]
    return out


def _root(scope) -> str | None:
    return scope.split(":", 1)[1] if isinstance(scope, str) and scope.split(":", 1)[0] in ("camera", "partner") \
        else None


def _right(world: draws.World, result: dict, root: str, cycle: int) -> bool:
    """Whether the arm's most probable relation of the scope (its next reading's predictive probability above or below
    0.5) is the true relation at the end of the cycle; a scope with no belief, or at exactly 0.5, is not right."""
    probes = result["cycles"][cycle - 1]["probes"]
    for prefix in ("camera", "partner"):
        entry = probes.get(f"{prefix}:{root}")
        if entry is not None:
            q = entry[2]
            return q != 0.5 and int(q > 0.5) == world.truth["relations"][root][cycle - 1]
    return False


def _abrupt(world: draws.World, horizon: int) -> list:
    return [c for c in draws.change_points(world, ("abrupt",)) if c["root"] in scopes(world) and c["cycle"] <= horizon]


def detection(world: draws.World, result: dict, *, horizon=HORIZON) -> tuple[float, float]:
    """(sum of restricted delays, number of true abrupt changes): readings of the scope from the change to the first
    alarm naming it (the detector's alarm at a probe, or a change question opened about it), cap 64; an alarm counts
    once at least one reading after the change was read (this lane's reading: an alarm cannot have detected a change
    it has not read)."""
    through, total, n = _counts_through(world), 0.0, 0
    opened = {}
    for q in result["questions"].values():
        if q.get("change") and _root(q["scope"]):
            opened.setdefault(q["opened"], set()).add(_root(q["scope"]))
    for c in _abrupt(world, horizon):
        root, delay = c["root"], CAP["DD"]
        for cycle in range(c["cycle"], horizon + 1):
            read = through[root][cycle] - c["reading"]
            if read >= CAP["DD"]:
                break
            alarm = result["cycles"][cycle - 1]["alarm"]
            if read >= 1 and ((alarm[0] and _root(alarm[1]) == root) or root in opened.get(cycle, ())):
                delay = read
                break
        total, n = total + delay, n + 1
    return total, float(n)


def recovery(world: draws.World, result: dict, *, horizon=HORIZON) -> tuple[float, float]:
    """(sum of restricted recovery times, number of true abrupt changes): readings of the scope from the change until
    its most probable relation is right at three consecutive probes, cap 128, censored at the scope's next change: the
    readings of the scope from this change to the next one, the next change's own cycle left out of the search (its
    end-of-cycle probe already sees the next change), at most 128 (this lane's reading of "censored"; until round 2 it
    counted the readings through the end of the next change's cycle)."""
    through, total, n = _counts_through(world), 0.0, 0
    points = draws.change_points(world)
    for c in _abrupt(world, horizon):
        root = c["root"]
        later = [p for p in points if p["root"] == root and p["at"] > c["at"]]
        stop = min(later[0]["cycle"] if later else horizon, horizon)
        value, run = None, 0
        for cycle in range(c["cycle"], stop + 1):
            if later and cycle == later[0]["cycle"]:
                break
            run = run + 1 if _right(world, result, root, cycle) else 0
            if run >= RIGHT_RUN:
                value = through[root][cycle] - c["reading"]
                break
        if value is None:
            value = later[0]["reading"] - c["reading"] if later else CAP["REC"]
        total, n = total + min(value, CAP["REC"]), n + 1
    return total, float(n)


def false_alarms(world: draws.World, result: dict, *, horizon=HORIZON) -> tuple[float, float]:
    """(change questions opened about a scope with no true change of it within the scope's own last 64 readings up to
    the question, thousands of profiled-scope readings with no change of their own scope within the scope's own last 64
    readings up to and including it): the detector's window, as the simulated owner's (arms.Owner.changed). A question
    about the mechanism is false: the mechanism never changes in a one-epoch world."""
    times: dict = {}
    for r in world.readings:
        times.setdefault(r["root"], []).append(r["at"])
    points = draws.change_points(world)
    start = float(world.surface["start"])

    def changed(root, count, at):
        """A change of `root` after the reading before its last FA_WINDOW readings (its first `count`) and up to at."""
        mine = times.get(root, [])
        after = mine[count - FA_WINDOW - 1] if count > FA_WINDOW else -math.inf
        return any(p["root"] == root and after < p["at"] <= at for p in points)

    false = 0
    for q in result["questions"].values():
        if q.get("change") and q["opened"] <= horizon:
            at = start + q["opened"] * draws.DAY
            root = _root(q["scope"])
            false += 0 if root is not None and changed(root, sum(1 for t in times.get(root, []) if t <= at), at) else 1
    profiled = scopes(world, which="profiled")
    free, seen = 0, {}
    for r in world.readings:
        seen[r["root"]] = seen.get(r["root"], 0) + 1
        if r["cycle"] <= horizon and r["root"] in profiled and not changed(r["root"], seen[r["root"]], r["at"]):
            free += 1
    return float(false), free / 1000.0


def questions(result: dict, *, horizon=HORIZON) -> float:
    """Owner questions (ask, calibrate, test_reference) opened, per 100 cycles."""
    n = sum(1 for q in result["questions"].values() if q["kind"] in QUESTION_KINDS and q["opened"] <= horizon)
    return n * 100.0 / horizon


def confidently_wrong(world: draws.World, result: dict, *, horizon=HORIZON) -> tuple[float, float]:
    """(probes at which a scored scope's belief is settled and its most probable relation is wrong, thousands of
    probes of scored scopes that hold a belief)."""
    wrong = probes = 0
    roots = scopes(world)
    for cycle in range(1, horizon + 1):
        for scope, (p, settled, _) in result["cycles"][cycle - 1]["probes"].items():
            root = _root(scope)
            if root in roots:
                probes += 1
                wrong += int(settled and not _right(world, result, root, cycle))
    return float(wrong), probes / 1000.0


def retention(world: draws.World, result: dict, *, horizon=HORIZON) -> tuple[float, float]:
    """(right at a + 10, mastered at a and unchanged through a + 10), pooled over a = 5, 10, 15, ... and scored
    scopes."""
    points = draws.change_points(world)
    right = mastered = 0
    for root in sorted(scopes(world)):
        for a in range(RETENTION_STEP, horizon - RETENTION_GAP + 1, RETENTION_STEP):
            if a < RIGHT_RUN or not all(_right(world, result, root, c) for c in range(a - RIGHT_RUN + 1, a + 1)):
                continue
            if any(p["root"] == root and a < p["cycle"] <= a + RETENTION_GAP for p in points):
                continue
            mastered += 1
            right += int(_right(world, result, root, a + RETENTION_GAP))
    return float(right), float(mastered)


# ---- one instance and arm -----------------------------------------------------------------------------------------

def measure(world: draws.World, result: dict) -> dict:
    """Every per-instance figure of section 7 for a product-path arm (C1, XN, XP and, when built, the others), at the
    world's horizon (100 in a look; the losses at 14 and 30 cycles are read from the same run)."""
    q, h = result["predictions"], world.horizon
    out = {"loss": {str(k): loss(world, q, horizon=k) for k in draws.HORIZONS if k <= h},
           "stream": loss(world, q, horizon=h, weighting="streams"), "realised": realised(world, q, horizon=h),
           "late": loss(world, q, horizon=h, roots=scopes(world, which="late")),
           "outlier": loss(world, q, horizon=h, roots=scopes(world, which="outlier")),
           "persistence": loss(world, q, horizon=h, cycles=PERSISTENCE),
           "calibration": calibration(world, q, horizon=h), "clipped": clipped(world, q, horizon=h)}
    if "cycles" in result:
        out.update({"FA": false_alarms(world, result, horizon=h), "DD": detection(world, result, horizon=h),
                    "REC": recovery(world, result, horizon=h), "Q": questions(result, horizon=h),
                    "CW": confidently_wrong(world, result, horizon=h), "R1": retention(world, result, horizon=h)})
    return out


def identity_digest(result: dict) -> str:
    """PREREGISTRATION 7 and 9.2's ID digest: the SHA-256 of the canonical JSON of the evidence digest, the predictive
    probability of every reading, every belief probe (each scope's probability, whether it is settled, and the
    predictive probability of its next reading, which decides its most probable relation), the change
    alarm at every cycle, and every decision and question of the executive with its resolution; numbers as the exact
    bits of their doubles; the mechanism's own records (the MCS tables, the prediction ledger) left out."""
    body = {"evidence": result["evidence_digest"], "predictions": [arms.bits(x) for x in result["predictions"]],
            "probes": [{s: [arms.bits(v[0]), v[1], arms.bits(v[2])] for s, v in c["probes"].items()}
                       for c in result["cycles"]],
            "alarms": [c["alarm"] for c in result["cycles"]],
            "decisions": [[c["decision"], c["open"], c["answers"], c["applied"]] for c in result["cycles"]],
            "questions": result["questions"]}
    return hashlib.sha256(canonical(body)).hexdigest()


__all__ = ["CAP", "calibration", "clipped", "confidently_wrong", "detection", "false_alarms", "identity_digest",
           "loss", "measure", "questions", "realised", "recovery", "retention", "scopes"]
