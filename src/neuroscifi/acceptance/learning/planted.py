"""The keep rule's measured errors (spec 15.8; Part 1, 1.8; RECURSIVE R3-B). Measurement only.

PLANTED CANDIDATES. Policies of learned-v1 (learning/policy.py's numbers), planted by the evaluator, each put through
the product's own test and keep rule UNCHANGED: learning/candidate.test (its fresh process, on TEST_VARIANTS unseen
practice variants of the generator's generic mode, candidate against its parent rules-v1) and candidate.keep. What is
planted, by construction (CONSTRUCTED):

  null      the parent plus noise inside the tolerance: RULES_LIKE (the numbers that reproduce rules-v1's choice) plus
            Gaussian noise of NULL_NOISE on every number, far below the gap between the actions' biases.
  good      a policy that defers where learned-v1 may decide unless an act scores higher: DEFER_EVERYTHING's biases with
            the act, reference and question biases drawn under the defer bias, and small weights.
  harmful   a policy that interrupts or acts where rules-v1 would defer: the reference request's bias (half of them)
            or the act's bias (the other half) far above the others.
  overfit   fitted to practice seeds only and checked NOT better on evaluator development worlds: from a random start
            near RULES_LIKE, FIT_STEPS random moves kept when the mean utility on FIT_VARIANTS practice variants (even
            seeds of their own range, never the test's) rises, and never a policy that merely defers; a try is kept
            when its gain on those variants is at least FIT_MIN_GAIN and its reference gain (below) is under the keep
            rule's KEEP_MIN_GAIN. Every try is counted (`tries`), the kept and the refused.

REFERENCE TRUTH. Each candidate's true gain is measured by the parent on evaluator development worlds: for each of
`lives` development lives, `epochs` epochs of the life's own mix of experience sub-families (driver.experience_plan),
T days each, lived by an individual created with learned-v1 and the candidate made active through the product's own
writers (the scaffold practice._born uses: a first decision, a planted gap on it, the candidate proposed, judged
eligible and activated by HARNESS_OWNER), and by the same individual without a candidate (rules-v1, the parent).
Each epoch goes through driver._epoch with every command through driver.wall, scored by metrics with the truth. The
gain is the mean over epochs of the per-decision difference under V1 (paired: the same worlds), with its standard
error. These individuals learn nothing (learning off) and hold a fixed planted policy: they run in the evaluator's own
worker processes, not behind the child's guard (the same as worlds.unchanged_run).

TRUTH CLASSES (by the reference gain g under V1): good when g >= KEEP_MIN_GAIN, harmful when g <= -KEEP_MIN_GAIN,
null otherwise. ERRORS: false acceptance = `eligible` among the candidates that are not good; false rejection = not
`eligible` among the good ones (abstentions apart); abstention = `abstained` among all. The upper bound of false
acceptance is the one-sided exact (Clopper-Pearson) bound at UPPER_LEVEL; over the registered 0.10 every `eligible` of
the run is void (controls.keep_rule).

The draw is small next to the registration's planned size (Part 1, 1.14: planted_reference_epochs, not frozen); its
size is in the record.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import multiprocessing
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time

import numpy as np

from . import arms, controls, driver, metrics, worlds

CONSTRUCTED = {"null": 25, "overfit": 15, "good": 40, "harmful": 20}
NULL_NOISE = 0.05
GOOD_WEIGHTS = 0.1
FIT_VARIANTS = 8
FIT_STEPS = 12
FIT_STEP = 0.5
FIT_MIN_GAIN = 0.10
OVERFIT_TRIES = 120
FIT_BASE = 5_000_000            # fitting seeds: 2 x (FIT_BASE + i), even
TEST_BASE = 7_000_000           # the keep rule's test seeds: 2 x (TEST_BASE + i) + 1, odd
UPPER_LEVEL = 0.95
REGISTERED_BOUND = 0.10
VECTOR = "V1"


# ---- the bound ---------------------------------------------------------------------------------------------------------

def _binomial_cdf(k: int, n: int, p: float) -> float:
    return math.fsum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


def upper_bound(k: int, n: int, level: float = UPPER_LEVEL) -> float:
    """The one-sided exact (Clopper-Pearson) upper bound of a share of k in n: the p at which seeing k or fewer has
    probability 1 - level (1.0 when k == n; bisection to 1e-10)."""
    if n <= 0:
        return 1.0
    if k >= n:
        return 1.0
    lo, hi = k / n, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if _binomial_cdf(k, n, mid) > 1 - level:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-10:
            break
    return hi


def truth_class(gain: float, tolerance: float) -> str:
    return "good" if gain >= tolerance else "harmful" if gain <= -tolerance else "null"


def errors(rows: list[dict], tolerance: float, bound: float = REGISTERED_BOUND) -> dict:
    """The keep rule's three error figures from rows {"word", "gain"} (module docstring)."""
    classes = [truth_class(r["gain"], tolerance) for r in rows]
    not_good = [r for r, c in zip(rows, classes) if c != "good"]
    good = [r for r, c in zip(rows, classes) if c == "good"]
    accepted = sum(r["word"] == "eligible" for r in not_good)
    rejected = sum(r["word"] == "rejected" for r in good)
    abstained = sum(r["word"] == "abstained" for r in rows)
    upper = upper_bound(accepted, len(not_good))
    return {"false_acceptance": {"k": accepted, "n": len(not_good),
                                 "share": accepted / len(not_good) if not_good else None, "upper": upper,
                                 "level": UPPER_LEVEL, "bound": bound, "over_bound": upper > bound},
            "false_rejection": {"k": rejected, "n": len(good), "share": rejected / len(good) if good else None},
            "abstention": {"k": abstained, "n": len(rows), "share": abstained / len(rows) if rows else None},
            "classes": {c: classes.count(c) for c in ("good", "null", "harmful")},
            "control": controls.keep_rule(upper, bound)}


# ---- construction ----------------------------------------------------------------------------------------------------

def _biases(params, act, reference, ask, defer) -> list:
    from ...learning import candidate
    p = list(params)
    p[candidate._BIAS:] = [act, reference, ask, defer]
    return p


def construct(seed: int) -> list[dict]:
    """The null, good and harmful candidates (module docstring), from `seed`."""
    from ...learning import candidate, policy
    rng = np.random.default_rng([seed, 1])
    out = []
    for i in range(CONSTRUCTED["null"]):
        p = [v + float(rng.normal(0.0, NULL_NOISE)) for v in candidate.RULES_LIKE]
        out.append({"kind": "null", "index": i, "params": list(policy.check(p))})
    for i in range(CONSTRUCTED["good"]):
        p = [float(rng.normal(0.0, GOOD_WEIGHTS)) for _ in range(policy.SIZE)]
        p = _biases(p, *(float(rng.uniform(-2.0, 0.5)) for _ in range(3)), 1.0)
        out.append({"kind": "good", "index": i, "params": list(policy.check(p))})
    for i in range(CONSTRUCTED["harmful"]):
        p = [float(rng.normal(0.0, GOOD_WEIGHTS)) for _ in range(policy.SIZE)]
        high, low = float(rng.uniform(3.0, 5.0)), float(rng.uniform(-1.0, 0.5))
        p = _biases(p, low, high, low, 0.0) if i % 2 == 0 else _biases(p, high, low, low, 0.0)
        out.append({"kind": "harmful", "index": i, "params": list(policy.check(p))})
    return out


def _practice(seeds) -> list:
    from ...learning import practice
    return [practice.environment(None, s, generic=True) for s in seeds]


def fit(seed: int, attempt: int) -> dict:
    """One overfit try (module docstring): the fitted numbers, their gain on the fitting variants and whether they
    merely defer."""
    from ...learning import candidate, policy
    rng = np.random.default_rng([seed, 2, attempt])
    envs = _practice([2 * (FIT_BASE + attempt * FIT_VARIANTS + i) for i in range(FIT_VARIANTS)])
    parent = sum(u for u, *_ in candidate._episodes(envs, None, VECTOR)) / len(envs)
    best = [v + float(rng.normal(0.0, 1.0 if k >= candidate._BIAS else 0.7))
            for k, v in enumerate(candidate.RULES_LIKE)]
    runs = candidate._episodes(envs, tuple(policy.check(best)), VECTOR)
    score, defers = sum(u for u, *_ in runs) / len(envs), candidate._merely_defers(runs)
    for _ in range(FIT_STEPS):
        trial = list(policy.check([v + float(rng.normal(0.0, FIT_STEP)) for v in best]))
        runs = candidate._episodes(envs, tuple(trial), VECTOR)
        value = sum(u for u, *_ in runs) / len(envs)
        if value > score and not candidate._merely_defers(runs):
            best, score, defers = trial, value, False
    return {"params": list(policy.check(best)), "fit_gain": score - parent, "merely_defers": bool(defers)}


# ---- reference truth -------------------------------------------------------------------------------------------------

class _Here:
    """driver._epoch's child in this process: every command through driver.wall to an arms.Individual."""

    def __init__(self, ind):
        self.ind = ind

    def ask(self, command: dict) -> dict:
        driver.wall(command)
        op = command["op"]
        if op == "epoch":
            self.ind.start(command["surface"])
            return {"ok": True}
        return {"reveal": self.ind.reveal, "answer": self.ind.answer, "day": self.ind.day}[op](command)


def _individual(folder: Path, params, at: float):
    """An individual with learned-v1, a scaffold first decision and, with `params`, the candidate made active
    (module docstring); learning off."""
    from ...instance import evidence
    from ...learning import record
    from ...learning import rule as seam
    ind = arms.Individual(str(folder), arms.spec("learned"), {"executive_rule": "learned-v1"}, None, at)
    evidence.start_epoch(ind.db, "planted-scaffold", at)
    ind.executive.decide(ind.db, "planted-scaffold", at, record=True)
    if params is not None:
        first = ind.db.execute("SELECT max(id) FROM decisions").fetchone()[0]
        gap = record.open_gap(ind.db, stratum="d.camera", cause="poor_decision", origin="planted", now=at,
                              refs=[("decision", first)],
                              boundary={"state_version": 0, "horizon": 0, "settled": 0, "wrong": 0})
        cid = record.propose(ind.db, gap, destination="procedural", payload=seam.payload(params), now=at)
        record.judge(ind.db, cid, training={"n": 0}, divergence=0.0, test={"n": 0}, rule_word="eligible", now=at)
        record.activate(ind.db, cid, at, harness=record.HARNESS_OWNER)
    return ind


def score(params, lives: int, epochs: int, T: int, scratch: str) -> list[dict]:
    """Per epoch of the reference draw (module docstring): {"decisions", "utility": {vector: total}}."""
    out = []
    for lf in worlds.lives("development", lives):
        plans = driver.experience_plan(lf, epochs)
        draws = driver.draw(lf, plans, T)
        folder = Path(tempfile.mkdtemp(prefix="pl-", dir=scratch))
        try:
            ind = _individual(folder, params, float(draws[0].surface["start"]) - 2 * driver.DAY)
            try:
                for world in draws:
                    lived = driver._epoch(_Here(ind), world)
                    s = {v: metrics.epoch_scores(lived["records"], world, lived["log"], v) for v in metrics.VECTORS}
                    out.append({"decisions": s[VECTOR]["decisions"],
                                "utility": {v: s[v]["utility"] for v in metrics.VECTORS}})
            finally:
                ind.db.close()
        finally:
            shutil.rmtree(folder, ignore_errors=True)
    return out


def gain(mine: list[dict], parent: list[dict], vector: str = VECTOR) -> dict:
    """The paired reference gain per decision (mean over epochs) and its standard error."""
    d = [(a["utility"][vector] - b["utility"][vector]) / a["decisions"] for a, b in zip(mine, parent)
         if a["decisions"]]
    mean = math.fsum(d) / len(d)
    sd = math.sqrt(math.fsum((x - mean) ** 2 for x in d) / (len(d) - 1)) if len(d) > 1 else 0.0
    return {"gain": mean, "se": sd / math.sqrt(len(d)), "epochs": len(d)}


# ---- the product's test and keep rule --------------------------------------------------------------------------------

def test_spec(seed: int) -> dict:
    """candidate.test's spec: TEST_VARIANTS unseen generic variants (odd seeds of their own range), no kept set."""
    from ...learning import candidate
    seeds = [2 * (TEST_BASE + seed * candidate.TEST_VARIANTS + i) + 1 for i in range(candidate.TEST_VARIANTS)]
    return {"seeds": seeds, "digests": [e["digest"] for e in _practice(seeds)], "signature": {}, "generic": True,
            "horizon": None, "costs": VECTOR, "train": [], "kept": []}


def kept(params, seed: int) -> dict:
    """candidate.test and candidate.keep, unchanged, against the parent rules-v1."""
    from ...learning import candidate
    result = candidate.test(tuple(params), None, test_spec(seed))
    k = candidate.keep(result)
    return {"word": k["word"], "observation": k["observation"], "practice_gain": k["gain"],
            "practice_gain_low": k["gain_low"] if k["gain_low"] is None or math.isfinite(k["gain_low"]) else None,
            "failed": result["failed"]}


def _job(task: dict) -> dict:
    """One worker task: a fit, a reference score, or a candidate's test (with its score)."""
    if task["op"] == "fit":
        return fit(task["seed"], task["attempt"])
    if task["op"] == "score":
        return {"scores": score(task["params"], task["lives"], task["epochs"], task["T"], task["scratch"])}
    out = kept(task["params"], task["seed"])
    if task.get("lives"):
        out["scores"] = score(task["params"], task["lives"], task["epochs"], task["T"], task["scratch"])
    return out


def _worker_start(scratch: str) -> None:
    tempfile.tempdir = scratch          # candidate.test's learning-scratch-* folders: under the run's scratch


def run(*, lives: int, epochs: int, T: int, workers: int, seed: int, root: Path, log=None) -> dict:
    """The whole measurement (module docstring); the record."""
    from ...learning import candidate
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    scratch = str(root)
    began = time.monotonic()
    tolerance = candidate.KEEP_MIN_GAIN
    draw = {"lives": lives, "epochs": epochs, "T": T, "scratch": scratch}
    context = multiprocessing.get_context("spawn")
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers, mp_context=context, initializer=_worker_start,
                                                initargs=(scratch,)) as pool:
        parent = pool.submit(_job, {"op": "score", "params": None, **draw}).result()["scores"]
        say = log or (lambda m: None)
        say("parent scored")
        tries, overfit, attempt = [], [], 0
        while len(overfit) < CONSTRUCTED["overfit"] and attempt < OVERFIT_TRIES:
            batch = list(range(attempt, min(OVERFIT_TRIES, attempt + workers)))
            attempt = batch[-1] + 1
            fits = list(pool.map(_job, [{"op": "fit", "seed": seed, "attempt": a} for a in batch]))
            checks = {a: pool.submit(_job, {"op": "score", "params": f["params"], **draw})
                      for a, f in zip(batch, fits) if f["fit_gain"] >= FIT_MIN_GAIN and not f["merely_defers"]}
            for a, f in zip(batch, fits):
                row = {"attempt": a, "fit_gain": round(f["fit_gain"], 6), "merely_defers": f["merely_defers"]}
                if a in checks:
                    g = gain(checks[a].result()["scores"], parent)
                    row |= {"gain": g["gain"], "se": g["se"], "kept": g["gain"] < tolerance}
                    if row["kept"] and len(overfit) < CONSTRUCTED["overfit"]:
                        overfit.append({"kind": "overfit", "index": len(overfit), "params": f["params"],
                                        "attempt": a, "fit_gain": f["fit_gain"], "reference": g})
                else:
                    row["kept"] = False
                tries.append(row)
            say(f"overfit: {len(overfit)} kept of {len(tries)} tries")
        planted = construct(seed) + overfit
        tasks = [{"op": "test", "params": c["params"], "seed": seed * 1000 + i,
                  **(draw if c["kind"] != "overfit" else {})} for i, c in enumerate(planted)]
        rows = []
        for c, done in zip(planted, pool.map(_job, tasks)):
            g = c["reference"] if c["kind"] == "overfit" else gain(done["scores"], parent)
            rows.append({"kind": c["kind"], "index": c["index"], "word": done["word"],
                         "observation": done["observation"], "failed": done["failed"],
                         "practice_gain": done["practice_gain"], "practice_gain_low": done["practice_gain_low"],
                         "gain": g["gain"], "se": g["se"], "class": truth_class(g["gain"], tolerance)})
        say("tests done")
    by_kind = {}
    for kind in CONSTRUCTED:
        mine = [r for r in rows if r["kind"] == kind]
        by_kind[kind] = {"n": len(mine), "words": {w: sum(r["word"] == w for r in mine)
                                                   for w in ("eligible", "rejected", "abstained")},
                         "classes": {c: sum(r["class"] == c for r in mine) for c in ("good", "null", "harmful")}}
    return {"split": "development", "seed": seed, "draw": {k: v for k, v in draw.items() if k != "scratch"},
            "reference_epochs": len(parent), "tolerance": tolerance, "vector": VECTOR,
            "constructed": dict(CONSTRUCTED), "overfit_tries": {"tries": len(tries),
                                                                "kept": len(overfit), "rows": tries},
            "keep_rule": {k: getattr(candidate, k) for k in ("KEEP_CONFIDENCE", "KEEP_MIN_GAIN",
                                                             "KEEP_RETENTION_TOLERANCE", "KEEP_INTERRUPTION_RATE",
                                                             "TEST_VARIANTS")},
            "errors": errors(rows, tolerance), "by_kind": by_kind, "rows": rows,
            "wall_seconds": round(time.monotonic() - began, 1)}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.learning.planted",
                                description="the keep rule's errors on planted candidates (RECURSIVE R3-B)")
    p.add_argument("--lives", type=int, default=2)
    p.add_argument("--epochs", type=int, default=3)
    p.add_argument("--T", type=int, default=15)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--scratch", required=True)
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)
    driver.scratch_root(Path(args.scratch))         # never a folder of the user's home outside the checkouts
    out = run(lives=args.lives, epochs=args.epochs, T=args.T, workers=max(1, min(args.workers, 2)), seed=args.seed,
              root=Path(args.scratch), log=lambda m: print(m, file=sys.stderr, flush=True))
    Path(args.out).write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(json.dumps(out["errors"], indent=1, sort_keys=True))
    return 0


__all__ = ["CONSTRUCTED", "REGISTERED_BOUND", "construct", "errors", "fit", "gain", "kept", "main", "run", "score",
           "test_spec", "truth_class", "upper_bound"]

if __name__ == "__main__":
    os.umask(0o077)
    raise SystemExit(main())
