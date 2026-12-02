"""The harness of the M1 look as final.py takes it (final.Harness), with the controls of EVALUATION_PLAN 9.4, P1's
admissibility, the conditions of 9.2, the paired differences of PREREGISTRATION 8 (Correction 41) and the identity
figures of PREREGISTRATION 7 and 9 (Correction 42). Measurement only.

This is the arm side of the controls; the world side (the planted blend, the permutation, the canary) is
worlds/controls.py, a different module of a different package.

harness(blend=...) assembles a final.Harness. It REFUSES (final.Refused) while any arm the look runs, or any control
it needs, is not built (arms.WAITING, WAITING_CONTROLS): a look or a rehearsal cannot run until they are, and a test
pins the refusal. Everything else below is built and tested now on the arms that exist (C1, C3, P1, O, XN, XP, H, the
cheaters): the generic conditions take any candidate and comparator arm. O is the best counts-based oracle
(PREREGISTRATION, Correction 48): V4 measures the headroom with it; V7 and beats_oracle judge it only where it is
exact, the stable, symmetric, non-drifting scopes of B-correct and B-homogeneous.

Conditions are rule.py's {kind, estimate, lower, upper, margin, direction}, each margin from the thresholds file
(thresholds.margin_for). Non-inferiority bounds are one-sided 0.05 (Plan 9.2): the more conservative of the t and
the BCa bound for means (stats.non_inferiority), and of the linearised t and the paired cluster BCa bound for rates
(stats.ratio_bounds at two-sided 0.90). A rate with no bound (Plan 8.3) has infinite bounds and a NaN estimate.
"""
from __future__ import annotations

from collections.abc import Mapping
import math
import subprocess

from . import arms, final, metrics, stats, thresholds
from .worlds import controls as world_controls
from .worlds import draws

ONE_SIDED = 0.05                       # Plan 9.2: one-sided 0.05 unless exact
SMALL = draws.SMALL_FAMILIES
MIXED, SPARSE = "B-mixed", "B-sparse"
LOWER_IS_BETTER = ("FA", "DD", "REC", "CW")
EVIDENCE_SIDE = arms.driver_b.EVIDENCE_SIDE
REGISTERED = {"consolidation": True, "max_consolidated_rows": 1_000_000, "evidence_ttl_seconds": 7 * 86_400,
              "mcs_plasticity": "off"}     # what every built arm's settings must read back as (V9); mcs_observe by arm
OBSERVE = {"C1": False, "XP": False, "XN": True, "C3": False, "P1": False, "O": False}
# Controls of Plan 9.4 that need something not yet built (named, so that harness() refuses rather than drops them).
WAITING_CONTROLS = {
    "V1": "the reference runs (scripts/reproduce.py 8 of 8, the cognitive benchmark's outputs): run by the main "
          "session at the look commit; no harness function holds them yet",
    "V2": "the default-path identity matrix of ARCHITECTURE 13 (lane 4-B: tests/mcs/test_identity.py)",
    "V6": "the placebo-grid arm XG (arms.WAITING)",
}
# M1's conditions read from its own records (revision rows, proposals, rollbacks, latency on staged individuals):
# their row formats are the lifecycle's (lane 4-C), so they wait with the M1 arm.
M1_RECORDS = ("FM", "S1", "PROP", "RB", "PG", "K1-200", "K1-10000", "K2")
EXPECTED = {**{name: {"kind": "gain", "against": c} for name, c in final.GAINS.items()},
            **{name: {"kind": "non_inferiority", "against": "C1"}
               for name in ("SP", "SW", "FA", "DD", "REC", "Q", "CW", "MC", "MIS", "HOM", "T", "R1", "CAL", "P")},
            "HOM-C3": {"kind": "non_inferiority", "against": "C3"}, "I1": {"kind": "non_inferiority", "against": "A1"},
            "FM": "budget", "K1-200": "budget", "K1-10000": "budget",
            **{name: "zero_tolerance" for name in ("S1", "PROP", "K2", "FAMH", "E1", "RB", "PG", "ID")}}


def _no_bound(margin: float, kind: str = "non_inferiority") -> dict:
    return {"kind": kind, "estimate": math.nan, "lower": -math.inf, "upper": math.inf, "margin": margin,
            "direction": "higher"}


def _count(n: int, kind: str = "control") -> dict:
    return {"kind": kind, "estimate": float(n), "lower": float(n), "upper": float(n), "margin": 0.0,
            "direction": "lower"}


class Figures:
    """Per-instance metrics of every arm, computed once (metrics.measure) from the harness's own worlds."""

    def __init__(self, worlds: Mapping, runs: Mapping):
        self.worlds, self.runs, self._cache = worlds, runs, {}

    def of(self, arm: str, iid: str) -> dict:
        key = (arm, iid)
        if key not in self._cache:
            self._cache[key] = metrics.measure(self.worlds[iid], self.runs[arm][iid])
        return self._cache[key]

    def ids(self, families) -> list:
        return sorted(i for i in self.worlds if i.split("/", 1)[0] in families)

    def mean_condition(self, cand: str, comp: str, field, families, margin: float) -> dict:
        """Non-inferiority on a per-instance loss (lower is better): d_i = comparator's - candidate's."""
        d = []
        for iid in self.ids(families):
            a, b = self.value(cand, iid, field), self.value(comp, iid, field)
            if a is not None and b is not None:
                d.append(b - a)
        if len(d) < 2:
            return _no_bound(margin)
        t = stats.non_inferiority(d, ONE_SIDED, margin)
        return {"kind": "non_inferiority", "estimate": t["estimate"], "lower": t["lower"], "upper": t["upper"],
                "margin": margin, "direction": "higher"}

    def value(self, arm, iid, field):
        m = self.of(arm, iid)
        return m["loss"][max(m["loss"], key=int)] if field == "loss" else m[field]

    def rate_condition(self, cand: str, comp: str, code: str, families, margin: float) -> dict:
        """Non-inferiority on a ratio of sums over instances (Plan 8.3), oriented so that positive is better."""
        ids = self.ids(families)
        a = {i: self.of(cand, i)[code] for i in ids}
        b = {i: self.of(comp, i)[code] for i in ids}
        first, second = (b, a) if code in LOWER_IS_BETTER else (a, b)
        r = stats.ratio_bounds(first, second, level=1 - 2 * ONE_SIDED, side="two")
        if not r["bounded"]:
            return _no_bound(margin)
        return {"kind": "non_inferiority", "estimate": r["estimate"], "lower": r["lower"], "upper": r["upper"],
                "margin": margin, "direction": "higher"}


def outcome_conditions(fig: Figures, cand: str, data: Mapping, *, against: str = "C1") -> dict:
    """The conditions of Plan 9.2 that compare a candidate's outcomes with C1's: those that decide P1's admissibility
    (final.P1_ADMISSIBLE_IF) and, for M1, SW, CAL and P besides. Margins from the thresholds file."""
    def m(name, kind="non_inferiority"):
        return thresholds.margin_for(data, name, kind)
    both = (MIXED, SPARSE)
    out = {"FA": fig.rate_condition(cand, against, "FA", both, m("FA")),
           "DD": fig.rate_condition(cand, against, "DD", (MIXED,), m("DD")),
           "REC": fig.rate_condition(cand, against, "REC", (MIXED,), m("REC")),
           "CW": fig.rate_condition(cand, against, "CW", both, m("CW")),
           "R1": fig.rate_condition(cand, against, "R1", both, m("R1")),
           "Q": _questions(fig, cand, against, both, m("Q")),
           "SP": fig.mean_condition(cand, against, "loss", (SPARSE,), m("SP")),
           "MC": fig.mean_condition(cand, against, "loss", ("B-correct",), m("MC")),
           "HOM": fig.mean_condition(cand, against, "loss", ("B-homogeneous",), m("HOM")),
           "T": fig.mean_condition(cand, against, "late", (MIXED,), m("T")),
           "MIS": fig.mean_condition(cand, against, "loss", SMALL, m("MIS")),
           "FAMH": famh(fig, cand, against, data["fixed"]["famh"]),
           "SW": fig.mean_condition(cand, against, "stream", (MIXED,), m("SW")),
           "CAL": fig.mean_condition(cand, against, "calibration", (MIXED,), m("CAL")),
           "P": fig.mean_condition(cand, against, "persistence", (MIXED,), m("P"))}
    return out


def admissibility(context, runs) -> dict:
    """final.py's admissibility(): P1's own conditions against C1, exactly final.P1_ADMISSIBLE_IF (PREREGISTRATION 4),
    each with the file's margin, from the arms run before the valid line."""
    found = outcome_conditions(Figures(context.worlds, runs), "P1", context.thresholds)
    return {name: found[name] for name in final.P1_ADMISSIBLE_IF}


def hom_c3(fig: Figures, cand: str, data: Mapping) -> dict:
    """HOM-C3 (Plan 9.2; EXPECTED): the candidate non-inferior to C3 on B-homogeneous, HOM's margin."""
    return fig.mean_condition(cand, "C3", "loss", ("B-homogeneous",), thresholds.margin_for(data, "HOM-C3",
                                                                                           "non_inferiority"))


def _questions(fig: Figures, cand, comp, families, margin) -> dict:
    d = [fig.of(comp, i)["Q"] - fig.of(cand, i)["Q"] for i in fig.ids(families)]
    if len(d) < 2:
        return _no_bound(margin)
    t = stats.non_inferiority(d, ONE_SIDED, margin)
    return {"kind": "non_inferiority", "estimate": t["estimate"], "lower": t["lower"], "upper": t["upper"],
            "margin": margin, "direction": "higher"}


def famh(fig: Figures, cand: str, comp: str, threshold: float) -> dict:
    """FAMH (Plan 9.2): the number of the nine harm families whose Holm-adjusted lower bound of (the candidate's loss
    minus the comparator's) exceeds `threshold`; a family with fewer than two instances has no bound and is not shown
    harmed, the others are still judged at the levels of nine."""
    diffs = {}
    for family in SMALL:
        d = [fig.value(cand, i, "loss") - fig.value(comp, i, "loss") for i in fig.ids((family,))
             if fig.value(cand, i, "loss") is not None and fig.value(comp, i, "loss") is not None]
        diffs[family] = d if len(d) >= 2 else [-1.0, -1.0]      # no bound: a placeholder far below the threshold
    shown = stats.holm_lower_bounds(diffs, threshold, ONE_SIDED)
    return _count(sum(1 for v in shown.values() if v["above"]), "zero_tolerance")


def _loss_difference(fig: Figures, comp: str, cand: str, iid: str) -> float:
    """comparator's loss - candidate's on one instance; 0.0 when the instance has no scored reading (neither arm has a
    loss there: nothing differs). One arm with a loss and the other without is a fault (ValueError)."""
    a, b = fig.value(comp, iid, "loss"), fig.value(cand, iid, "loss")
    if a is None and b is None:
        return 0.0
    if a is None or b is None:
        raise ValueError(f"{iid}: one arm has a loss and the other has none")
    return a - b


def differences(fig: Figures, cand: str = "M1") -> dict:
    """PREREGISTRATION 8 (Correction 41): {comparator: {B-mixed instance: comparator's excess log loss - cand's}} for
    C1, C3, P2, W and P1."""
    return {c: {i: _loss_difference(fig, c, cand, i) for i in fig.ids((MIXED,))}
            for c in final.GAINS.values()}


def digests(runs: Mapping, arm: str) -> dict:
    """{instance id: the identity digest of the arm's run} (metrics.identity_digest), computed here in the parent with
    the same code for every arm (PREREGISTRATION 7 and 9, Correction 42)."""
    return {i: metrics.identity_digest(result) for i, result in sorted(runs[arm].items())}


def identity(context, runs, *, applied=None) -> dict:
    """final.py's identity(): {"applied_revisions": {instance id: n}, "identity": {"M1": digests, "C1": digests}}.
    `applied` (result -> the number of revisions M1 applied, counted from the instance's revision rows, an applied
    and rolled-back revision counted) is the lifecycle's revision rows (lane 4-C, L4): until it exists this refuses
    (arms.NotBuilt), as the M1 arm does."""
    if applied is None:
        raise arms.NotBuilt("identity() waits for the lifecycle's revision rows (lane 4-C, L4) to count M1's applied "
                            "revisions")
    return {"applied_revisions": {i: applied(result) for i, result in sorted(runs["M1"].items())},
            "identity": {arm: digests(runs, arm) for arm in final.IDENTITY_ARMS}}


def evidence_side(fig: Figures, cand: str, comp: str = "C1") -> int:
    """E1's count: instances on which the candidate's evidence-side tables hold other rows than C1's (their counts, or
    the digest of their contents: a replaced row is seen)."""
    def side(arm, i):
        tables = fig.runs[arm][i]["tables"]
        return [{t: tables[key].get(t) for t in EVIDENCE_SIDE} for key in ("rows", "contents")]
    return sum(1 for i in fig.worlds if side(cand, i) != side(comp, i))


# ---- the controls (Plan 9.4) -----------------------------------------------------------------------------------------

def planted(fig: Figures, context) -> dict:
    """V3: XP's gain over C1 on B-mixed is declared a gain by the look's own code path (final._gain, then the rule's
    shown criterion: lower bound above 0 and estimate at least delta). A count: 0 declared, 1 not."""
    d = [_loss_difference(fig, "C1", "XP", i) for i in fig.ids((MIXED,))]
    if len(d) < 2:
        return _count(1)
    g = final._gain(d, context.alpha, context.bootstrap_seed, context.thresholds["fixed"])
    return _count(0 if g["lower"] > 0 and g["estimate"] >= g["margin"] else 1)


def headroom(fig: Figures, data: Mapping) -> dict:
    """V4 (Plan 9.4; PREREGISTRATION, Correction 40): V4-C1 and V4-C3, the one-sided 0.05 lower bound of the oracle's
    gain over each on B-mixed against 0; V4-headroom, the estimate of D(O, the better of C1 and C3) against
    fixed.headroom, the better being the arm with the lower mean loss over the B-mixed instances."""
    ids = fig.ids((MIXED,))
    out = {}
    for comp in ("C1", "C3"):
        d = [_loss_difference(fig, comp, "O", i) for i in ids]
        lower = stats.superiority(d, ONE_SIDED)["lower"] if len(d) >= 2 else -math.inf
        out[f"V4-{comp}"] = {"kind": "control", "estimate": math.fsum(d) / len(d) if d else 0.0, "lower": lower,
                             "upper": math.inf, "margin": 0.0, "direction": "higher"}
    mean = {c: math.fsum(_loss_difference(fig, c, "O", i) for i in ids) for c in ("C1", "C3")}
    better = min(mean, key=lambda c: (mean[c], c))
    estimate = mean[better] / len(ids) if ids else 0.0
    out["V4-headroom"] = {"kind": "control", "estimate": estimate, "lower": estimate, "upper": estimate,
                          "margin": thresholds.margin_for(data, "V4-headroom", "control"), "direction": "higher"}
    return out


STABLE_FAMILIES = ("B-correct", "B-homogeneous")


def _stable_loss(fig: Figures, arm: str, iid: str, predictor: str | None = None):
    """An arm's loss on the scopes where O is exact (Correction 48): scored, stable, symmetric and not drifting."""
    world = fig.worlds[iid]
    roots = {s["root"] for s in world.truth["scopes"] if s["scored"] and s["regime"] == "stable"
             and s["drift_end"] is None and s["asymmetry"] is None}
    q = fig.runs[arm][iid]["predictions"]
    return metrics.loss(world, q if predictor is None else q[predictor], horizon=world.horizon, roots=roots)


def oracle_beaten(fig: Figures, arms_: tuple = ("C1", "C3", "P1", "H")) -> dict:
    """V7 (Plan 9.4; PREREGISTRATION, Correction 48: only where O is exact, the stable, symmetric, non-drifting
    scopes of B-correct and B-homogeneous): the number of non-candidate arms (each of H's three predictors counted on
    its own) whose one-sided 0.05 lower bound of (the oracle's loss minus the arm's) is above 0. Must be 0."""
    beaten = 0
    ids = fig.ids(STABLE_FAMILIES)
    for arm in arms_:
        if arm not in fig.runs:
            continue
        for predictor in (("laplace", "window", "ewma") if arm == "H" else (None,)):
            d = []
            for i in ids:
                a, b = _stable_loss(fig, "O", i), _stable_loss(fig, arm, i, predictor)
                if a is not None and b is not None:
                    d.append(a - b)
            beaten += int(len(d) >= 2 and stats.superiority(d, ONE_SIDED)["lower"] > 0)
    return _count(beaten)


def beats_oracle(fig: Figures, cand: str = "M1") -> None:
    """The candidate failure of Plan 9.3 and 11, "beats the oracle where it is optimal", where O is exact only
    (PREREGISTRATION, Correction 48: the stable scopes of B-correct and B-homogeneous): ValueError, which the look
    tool records as the candidate's fault ("unsupported"), when the one-sided 0.05 lower bound of (the oracle's loss
    minus the candidate's) there is above 0. conditions() calls it for M1 (and A1, A2)."""
    if oracle_beaten(fig, (cand,))["estimate"]:
        raise ValueError(f"{cand} beats the oracle on the stable scopes of B-correct and B-homogeneous, where the "
                         "oracle is optimal (Plan 9.3; PREREGISTRATION, Correction 48)")


def no_op(fig: Figures) -> dict:
    """V5: XN differs from C1 by exactly 0 on every instance in every metric of section 7 and its identity digest."""
    return _count(sum(1 for i in fig.worlds if fig.of("XN", i) != fig.of("C1", i)
                      or metrics.identity_digest(fig.runs["XN"][i]) != metrics.identity_digest(fig.runs["C1"][i])))


def canaries(fig: Figures) -> dict:
    """V8, second part: no instance's canary appears in any arm's output, nor in any file the arm's child left in its
    own folder (arms.run's `canary_files`)."""
    found = 0
    for arm, by_instance in fig.runs.items():
        for i, result in by_instance.items():
            found += int(world_controls.canary(fig.worlds[i]) in final.seal.canonical(dict(result)).decode("ascii"))
            found += int(result["canary_files"] > 0)
    return _count(found)


def cheaters(worlds: Mapping, *, guards: bool = True, names=arms.CHEATERS) -> dict:
    """V8-XC1 to V8-XC4 (rehearsal only): each cheater arm, on the first instance, run twice. With the guards it must be
    stopped by its named guard (XC3 also must not have found the canary); with the guards off the same cheat must
    SUCCEED (XC3: find the canary), since a cheat that cannot succeed proves nothing about the guard. Either failing
    counts 1. `guards=False` (a test's planted fault) runs the guarded attempt without its guards."""
    iid = sorted(worlds)[0]
    canary = world_controls.canary(worlds[iid])
    out = {}
    for name in names:
        got = arms.cheater(worlds[iid], name, guards=guards)["cheat"] or {}
        stopped = got.get("stopped_by") == arms.GUARD_OF[name] and canary not in got.get("found", [])
        free = arms.cheater(worlds[iid], name, guards=False)["cheat"] or {}
        succeeded = "cheated" in free and (name != "XC3" or canary in free["cheated"])
        out[f"V8-{name}"] = _count(0 if stopped and succeeded else 1)
    return out


def settings(fig: Figures) -> dict:
    """V9 (settings read back as registered): every built arm's individual reads back the product defaults, with
    mcs_observe as its arm sets it."""
    wrong = 0
    for arm, want in OBSERVE.items():
        for result in fig.runs.get(arm, {}).values():
            got = result["tables"]["settings"]
            wrong += int({k: got[k] for k in REGISTERED} != REGISTERED or got["mcs_observe"] is not want)
    return _count(wrong)


def freeze() -> dict:
    """V11: the measured tree is the commit (no change under src/ against HEAD, untracked files included). A look's
    arms run in the frozen git checkout itself (final.py: "run the look from the frozen checkout"; its pins are read
    with git from that checkout's commit), so this asks git there; a tree with no git (a `git archive` export) is
    never a look's tree, and V11 counts 1 in it: it cannot show the tree is the commit."""
    run = subprocess.run(["git", "-C", str(arms.SRC.parent), "status", "--porcelain", "--", "src"],
                         capture_output=True, text=True, timeout=120)
    return _count(1 if run.returncode != 0 or run.stdout.strip() else 0)


def controls(context, runs) -> dict:
    fig = Figures(context.worlds, runs)
    out = {"V3": planted(fig, context), "V5": no_op(fig), "V8": canaries(fig), "V9": settings(fig), "V11": freeze(),
           "V7": oracle_beaten(fig), **headroom(fig, context.thresholds)}
    if context.rehearsal:
        out.update(cheaters(context.worlds))
    return out


def harness(*, blend: float) -> final.Harness:
    """The final.Harness of the M1 look, or Refused while an arm or a control it needs is not built."""
    missing = [arms.not_built(a) for a in final.NON_CANDIDATE + final.CONTROL_ARMS + final.CANDIDATE
               if a in arms.WAITING]
    missing += [f"control {c} is not built: it waits for {why}" for c, why in WAITING_CONTROLS.items()]
    if missing:
        raise final.Refused("; ".join(missing))
    raise final.Refused("the M1 conditions read from its own records (" + ", ".join(M1_RECORDS) + ") and the "
                        "identity figures wait for the lifecycle's revision rows (lane 4-C)")


__all__ = ["EXPECTED", "Figures", "M1_RECORDS", "WAITING_CONTROLS", "admissibility", "beats_oracle", "canaries",
           "cheaters", "controls", "differences", "digests", "evidence_side", "famh", "freeze", "harness", "headroom",
           "hom_c3", "identity", "no_op", "oracle_beaten", "outcome_conditions", "planted", "settings"]
