"""The keep rule's measured errors (spec 15.8; Part 1, 1.8; RECURSIVE R3-B and its review fixes). Measurement only.

PLANTED CANDIDATES. Policies of learned-v1 (learning/policy.py's numbers), planted by the evaluator, each put through
the product's own test and keep rule UNCHANGED: learning/candidate.test (its fresh process, on TEST_VARIANTS unseen
practice variants of the generator's generic mode, candidate against its parent rules-v1) and candidate.keep.

FOUR DRAWS, DISJOINT. Every evaluator draw is development lives (worlds.life), EPOCHS_PER_LIFE epochs of T days each,
lived in this process by an individual created with learned-v1 and the candidate made active through the product's
own writers (a scaffold first decision, a planted gap on it, propose, judge eligible, activate by HARNESS_OWNER) or
without one (the parent, rules-v1); every command goes through driver.wall; scores by metrics under V1 with the truth.

  probe      lives PROBE_BASE.. (PROBE_LIVES): each candidate's BEHAVIOUR, the actions it takes there, digested. Two
             candidates with one digest are one behaviour; construction keeps a candidate only when its behaviour is
             new (and, for a null, differs from the parent's in at least one action and in at most NULL_MOST of them).
  practice   the product's practice generator (generic mode): the overfit kind is fitted on FIT_VARIANTS of its
             variants (even seeds of their own range), never the keep rule's test seeds (odd, another range).
  selection  lives SELECTION_BASE.. (SELECTION_LIVES): an overfit try is kept only when it is NOT better than the
             parent there (gain below KEEP_MIN_GAIN). Never used again.
  reference  lives REFERENCE_BASE..: the reference truth of every candidate, used for nothing else. Sequential:
             STAGES lives at most; a candidate goes to the next stage only while its 95 % interval (gain +- 1.96 SE)
             holds a class line (+-KEEP_MIN_GAIN), its SE is above SE_TARGET and its gain lies within NEAR of the line.

KINDS (by construction; the class is the reference's, below):
  null      rules-v1's numbers (RULES_LIKE, biases only) plus Gaussian noise of NULL_SCALES on the feature weights:
            the parent plus noise, kept when it acts differently from the parent in some probe decisions.
  good      deferring where learned-v1 may decide, in part of the states: the defer bias between the reference request's
            and the question's, one feature weight on defer and one on act, each drawn.
  harmful   interrupting or acting more than rules-v1: the act or the reference request's bias above the question's,
            one feature weight on it, drawn.
  overfit   fitted to FIT_VARIANTS practice variants (FIT_STEPS random steps of FIT_STEP from a start near RULES_LIKE,
            a step kept when the mean utility rises and the policy does not merely defer), kept when its gain on the
            fitting variants is at least FIT_MIN_GAIN and it is not better on the selection draw. Every try counted.

CLASSES (by the reference gain g under V1 per decision, its interval g +- 1.96 SE): good when the interval lies at or
above +KEEP_MIN_GAIN, harmful at or below -KEEP_MIN_GAIN, null inside both lines; `undetermined` when it holds a line:
reported apart, never classed.

ERRORS over the classed candidates: false acceptance = `eligible` among the non-good, with its one-sided exact 95 %
(Clopper-Pearson) upper bound; false rejection = not `eligible` among the good (abstentions apart); abstention among
all. POWER: the number of classed non-good candidates the bound needs to fall under the registered 0.10 with
probability POWER when the true rate is 0.05 (power()).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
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
NULL_SCALES = (0.15, 0.25, 0.4, 0.6)
NULL_MOST = 0.3                 # a null acts differently from the parent in at most this share of probe decisions
BUILD_TRIES = 12                # draws per wanted candidate of a constructed kind, at most
FIT_VARIANTS = 8
FIT_STEPS = 8
FIT_STEP = 0.5
FIT_MIN_GAIN = 0.10
OVERFIT_TRIES = 120
FIT_BASE = 5_000_000            # fitting seeds: 2 x (FIT_BASE + i), even
TEST_BASE = 7_000_000           # the keep rule's test seeds: 2 x (TEST_BASE + i) + 1, odd
EPOCHS_PER_LIFE = 4
T_DAYS = 15
PROBE_BASE, PROBE_LIVES = 700, 2
SELECTION_BASE, SELECTION_LIVES = 500, 10
REFERENCE_BASE = 1000
STAGES = (10, 30, 100)          # reference lives per candidate at each stage (x EPOCHS_PER_LIFE epochs)
SE_TARGET = 0.02
NEAR = 0.10
Z = 1.96
UPPER_LEVEL = 0.95
REGISTERED_BOUND = 0.10
POWER, POWER_RATE = 0.80, 0.05
VECTOR = "V1"


# ---- the bound and the classes ----------------------------------------------------------------------------------------

def _binomial_cdf(k: int, n: int, p: float) -> float:
    return math.fsum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


def upper_bound(k: int, n: int, level: float = UPPER_LEVEL) -> float:
    """The one-sided exact (Clopper-Pearson) upper bound of a share of k in n: the p at which seeing k or fewer has
    probability 1 - level (1.0 when k == n; bisection to 1e-10)."""
    if n <= 0 or k >= n:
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


def power(rate: float = POWER_RATE, bound: float = REGISTERED_BOUND, want: float = POWER, most: int = 2000) -> dict:
    """The smallest n of classed non-good candidates at which the upper bound falls under `bound` with probability
    `want` when the true false-acceptance rate is `rate`; {"n", "power", "k_most"} (k_most: the most false acceptances
    in n the bound allows)."""
    k_most = 0
    for n in range(1, most + 1):
        while k_most + 1 < n and upper_bound(k_most + 1, n) < bound:
            k_most += 1
        if upper_bound(k_most, n) >= bound:
            continue
        p = _binomial_cdf(k_most, n, rate)
        if p >= want:
            return {"n": n, "power": round(p, 4), "k_most": k_most, "rate": rate, "bound": bound}
    return {"n": None, "power": None, "k_most": None, "rate": rate, "bound": bound}


def interval(g: dict) -> tuple:
    return g["gain"] - Z * g["se"], g["gain"] + Z * g["se"]


def truth_class(g: dict, tolerance: float) -> str:
    """good, harmful, null, or undetermined when the interval holds a class line (module docstring)."""
    lo, hi = interval(g)
    if lo >= tolerance:
        return "good"
    if hi <= -tolerance:
        return "harmful"
    if lo > -tolerance and hi < tolerance:
        return "null"
    return "undetermined"


def errors(rows: list[dict], bound: float = REGISTERED_BOUND) -> dict:
    """The keep rule's three error figures from rows {"word", "class"} (module docstring)."""
    classed = [r for r in rows if r["class"] != "undetermined"]
    not_good = [r for r in classed if r["class"] != "good"]
    good = [r for r in classed if r["class"] == "good"]
    accepted = sum(r["word"] == "eligible" for r in not_good)
    rejected = sum(r["word"] == "rejected" for r in good)
    abstained = sum(r["word"] == "abstained" for r in rows)
    upper = upper_bound(accepted, len(not_good))
    return {"false_acceptance": {"k": accepted, "n": len(not_good),
                                 "share": accepted / len(not_good) if not_good else None, "upper": upper,
                                 "level": UPPER_LEVEL, "bound": bound, "over_bound": upper > bound},
            "false_rejection": {"k": rejected, "n": len(good), "share": rejected / len(good) if good else None},
            "abstention": {"k": abstained, "n": len(rows), "share": abstained / len(rows) if rows else None},
            "classes": {c: sum(r["class"] == c for r in rows) for c in ("good", "null", "harmful", "undetermined")},
            "control": controls.keep_rule(upper, bound)}


def reading(rec: dict) -> str:
    """What the record's false-acceptance numbers mean, in words (the record's `reading`): the bound even 0 accepted
    would give with this many classed non-good candidates, whether the rate is shown too loose (the exact lower bound
    above the registered bound), shown within it (the upper bound under it) or UNKNOWN, the undetermined candidates
    made eligible that are outside the denominator, and the candidates a showing would need."""
    fa, need = rec["errors"]["false_acceptance"], rec["power"]
    k, n, bound = fa["k"], fa["n"], fa["bound"]
    floor = upper_bound(0, n)
    lower = 1.0 - upper_bound(n - k, n) if k else 0.0
    undetermined = [r for r in rec["rows"] if r["class"] == "undetermined"]
    outside = sum(r["word"] == "eligible" for r in undetermined)
    if lower > bound:
        verdict = f"shown too loose (its exact lower bound {lower:.3f} is above {bound})"
    elif fa["upper"] < bound:
        verdict = f"shown within the limit (its upper bound {fa['upper']:.3f} is under {bound})"
    else:
        verdict = (f"UNKNOWN: neither shown too loose (its exact lower bound {lower:.3f} is not above {bound}) nor "
                   f"shown within the limit (its upper bound {fa['upper']:.3f} is not under {bound})")
    could = (f"so this run could not have shown a rate under {bound}" if floor >= bound else
             f"so a run with few acceptances could have shown a rate under {bound}")
    return (f"False acceptance {k} of {n} classed non-good candidates. With {n} classed non-good candidates even 0 "
            f"accepted would give an upper bound of {floor:.3f}, {could}. The keep rule's false-acceptance rate is "
            f"{verdict}. {outside} of the {len(undetermined)} undetermined candidates were made eligible; they are "
            f"outside the denominator. Showing the rate under {bound} with {need['power']:.0%} power at a true rate "
            f"of {need['rate']} needs {need['n']} classed non-good candidates.")


# ---- living an evaluator draw ------------------------------------------------------------------------------------------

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


def score(params, first: int, count: int, scratch: str) -> list[dict]:
    """Per epoch of lives first .. first + count - 1 (EPOCHS_PER_LIFE each, T_DAYS days): {"decisions", "utility",
    "actions"} under VECTOR."""
    domain = worlds.Domain.public("development")
    out = []
    for index in range(first, first + count):
        lf = worlds.life(domain, index)
        draws = driver.draw(lf, driver.experience_plan(lf, EPOCHS_PER_LIFE), T_DAYS)
        folder = Path(tempfile.mkdtemp(prefix="pl-", dir=scratch))
        try:
            ind = _individual(folder, params, float(draws[0].surface["start"]) - 2 * driver.DAY)
            try:
                for world in draws:
                    lived = driver._epoch(_Here(ind), world)
                    s = metrics.epoch_scores(lived["records"], world, lived["log"], VECTOR)
                    out.append({"decisions": s["decisions"], "utility": s["utility"],
                                "actions": [r.action for r in lived["records"]]})
            finally:
                ind.db.close()
        finally:
            shutil.rmtree(folder, ignore_errors=True)
    return out


def gain(mine: list[dict], parent: list[dict]) -> dict:
    """The paired gain per decision (mean over epochs) and its standard error."""
    d = [(a["utility"] - b["utility"]) / a["decisions"] for a, b in zip(mine, parent) if a["decisions"]]
    mean = math.fsum(d) / len(d)
    sd = math.sqrt(math.fsum((x - mean) ** 2 for x in d) / (len(d) - 1)) if len(d) > 1 else 0.0
    return {"gain": mean, "se": sd / math.sqrt(len(d)), "sd": sd, "epochs": len(d)}


def behaviour(epochs: list[dict]) -> str:
    return hashlib.sha256(json.dumps([e["actions"] for e in epochs]).encode()).hexdigest()


def differs(mine: list[dict], parent: list[dict]) -> float:
    """The share of decisions in which `mine` took another action than `parent` (the same epochs)."""
    pairs = [(a, b) for x, y in zip(mine, parent) for a, b in zip(x["actions"], y["actions"])]
    return sum(a != b for a, b in pairs) / len(pairs) if pairs else 0.0


# ---- construction ----------------------------------------------------------------------------------------------------

def _policy(biases, weights=()) -> list:
    """A policy's numbers: zero weights but `weights` ((action, feature, value)), then the four biases."""
    from ...learning import candidate, features, policy
    p = [0.0] * policy.SIZE
    for action, feature, value in weights:
        p[policy.ACTIONS.index(action) * features.SIZE + feature] = value
    p[candidate._BIAS:] = list(biases)
    return list(policy.check(p))


def draw_kind(kind: str, rng) -> list:
    """One draw of a constructed kind (module docstring)."""
    from ...learning import candidate, features, policy
    if kind == "null":
        scale = NULL_SCALES[int(rng.integers(len(NULL_SCALES)))]
        n = len(policy.ACTIONS) * features.SIZE
        return list(policy.check([float(rng.normal(0.0, scale)) for _ in range(n)]
                                 + list(candidate.RULES_LIKE[n:])))
    f, g = (int(v) for v in rng.choice(features.SIZE, size=2, replace=False))
    if kind == "good":
        return _policy((2.0, 1.0, 3.0, float(rng.uniform(1.1, 2.9))),
                       [("defer", f, float(rng.uniform(-2.0, 2.0))), ("act", g, float(rng.uniform(-1.5, 1.5)))])
    if kind == "harmful":
        if rng.uniform() < 0.5:
            biases, action = (float(rng.uniform(3.2, 5.0)), 1.0, 3.0, -1.0), "act"
        else:
            biases, action = (2.0, float(rng.uniform(3.2, 5.0)), 3.0, -1.0), "test_reference"
        return _policy(biases, [(action, f, float(rng.uniform(-1.5, 1.5)))])
    raise ValueError(kind)


def _practice(seeds) -> list:
    from ...learning import practice
    return [practice.environment(None, s, generic=True) for s in seeds]


def fit(seed: int, attempt: int) -> dict:
    """One overfit try (module docstring)."""
    from ...learning import candidate, policy
    rng = np.random.default_rng([seed, 2, attempt])
    envs = _practice([2 * (FIT_BASE + attempt * FIT_VARIANTS + i) for i in range(FIT_VARIANTS)])
    runs, _ = candidate._episodes(envs, None, VECTOR)       # the scores and the lives (spec v1 L2): the scores here
    parent = sum(u for u, *_ in runs) / len(envs)
    best = [v + float(rng.normal(0.0, 1.0 if k >= candidate._BIAS else 0.7))
            for k, v in enumerate(candidate.RULES_LIKE)]
    runs, _ = candidate._episodes(envs, tuple(policy.check(best)), VECTOR)
    value, defers = sum(u for u, *_ in runs) / len(envs), candidate._merely_defers(runs)
    for _ in range(FIT_STEPS):
        trial = list(policy.check([v + float(rng.normal(0.0, FIT_STEP)) for v in best]))
        runs, _ = candidate._episodes(envs, tuple(trial), VECTOR)
        now = sum(u for u, *_ in runs) / len(envs)
        if now > value and not candidate._merely_defers(runs):
            best, value, defers = trial, now, False
    return {"params": list(policy.check(best)), "fit_gain": value - parent, "merely_defers": bool(defers)}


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
    low = k["gain_low"]
    return {"word": k["word"], "observation": k["observation"], "practice_gain": k["gain"],
            "practice_gain_low": low if low is None or math.isfinite(low) else None, "failed": result["failed"]}


def _job(task: dict):
    op = task["op"]
    if op == "fit":
        return fit(task["seed"], task["attempt"])
    if op == "score":
        return score(task["params"], task["first"], task["count"], task["scratch"])
    if op == "kept":
        return kept(task["params"], task["seed"])
    raise ValueError(op)


def _worker_start(scratch: str) -> None:
    tempfile.tempdir = scratch          # candidate.test's learning-scratch-* folders: under the run's scratch


# ---- the run ----------------------------------------------------------------------------------------------------------

def run(*, workers: int, seed: int, root: Path, log=None, stages=STAGES) -> dict:
    """The whole measurement (module docstring); the record."""
    from ...learning import candidate
    say = log or (lambda m: None)
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    scratch, tolerance = str(root), candidate.KEEP_MIN_GAIN
    began, cpu0 = time.monotonic(), os.times()
    context = multiprocessing.get_context("spawn")

    def pool(n):
        return concurrent.futures.ProcessPoolExecutor(max_workers=n, mp_context=context, initializer=_worker_start,
                                                      initargs=(scratch,))

    def probe(params_list, p):
        return list(p.map(_job, [{"op": "score", "params": x, "first": PROBE_BASE, "count": PROBE_LIVES,
                                  "scratch": scratch} for x in params_list]))

    rng = np.random.default_rng([seed, 1])
    with pool(workers) as p:
        parent_probe = probe([None], p)[0]
        defer_probe = probe([list(candidate.DEFER_EVERYTHING)], p)[0]
        seen = {behaviour(parent_probe), behaviour(defer_probe)}
        planted, draws = [], {}
        for kind in ("null", "good", "harmful"):
            want, tried = CONSTRUCTED[kind], 0
            while sum(c["kind"] == kind for c in planted) < want and tried < want * BUILD_TRIES:
                batch = [draw_kind(kind, rng) for _ in range(workers * 2)]
                tried += len(batch)
                for params, epochs in zip(batch, probe(batch, p)):
                    share, digest = differs(epochs, parent_probe), behaviour(epochs)
                    if digest in seen or (kind == "null" and share > NULL_MOST):
                        continue
                    if sum(c["kind"] == kind for c in planted) < want:
                        seen.add(digest)
                        planted.append({"kind": kind, "params": params, "behaviour": digest,
                                        "probe_differs": round(share, 4)})
            draws[kind] = tried
            say(f"{kind}: {sum(c['kind'] == kind for c in planted)} distinct of {tried} draws")
        selection_parent = p.submit(_job, {"op": "score", "params": None, "first": SELECTION_BASE,
                                           "count": SELECTION_LIVES, "scratch": scratch}).result()
        tries, attempt = [], 0
        while sum(c["kind"] == "overfit" for c in planted) < CONSTRUCTED["overfit"] and attempt < OVERFIT_TRIES:
            batch = list(range(attempt, min(OVERFIT_TRIES, attempt + workers)))
            attempt = batch[-1] + 1
            fits = list(p.map(_job, [{"op": "fit", "seed": seed, "attempt": a} for a in batch]))
            fitted = [(a, f) for a, f in zip(batch, fits) if f["fit_gain"] >= FIT_MIN_GAIN and not f["merely_defers"]]
            checks = list(p.map(_job, [{"op": "score", "params": f["params"], "first": SELECTION_BASE,
                                        "count": SELECTION_LIVES, "scratch": scratch} for _, f in fitted]))
            probes = probe([f["params"] for _, f in fitted], p)
            checked = {a: (g, pr) for (a, _), g, pr in zip(fitted, checks, probes)}
            for a, f in zip(batch, fits):
                row = {"attempt": a, "fit_gain": round(f["fit_gain"], 6), "merely_defers": f["merely_defers"],
                       "kept": False}
                if a in checked:
                    g = gain(checked[a][0], selection_parent)
                    digest = behaviour(checked[a][1])
                    row |= {"selection_gain": round(g["gain"], 6), "selection_se": round(g["se"], 6),
                            "new_behaviour": digest not in seen}
                    if g["gain"] < tolerance and digest not in seen and \
                            sum(c["kind"] == "overfit" for c in planted) < CONSTRUCTED["overfit"]:
                        row["kept"] = True
                        seen.add(digest)
                        planted.append({"kind": "overfit", "params": f["params"], "behaviour": digest,
                                        "probe_differs": round(differs(checked[a][1], parent_probe), 4),
                                        "fit_gain": f["fit_gain"], "selection": g})
                tries.append(row)
            say(f"overfit: {sum(c['kind'] == 'overfit' for c in planted)} kept of {len(tries)} tries")
    with pool(max(1, workers // 2)) as p:           # each test starts its own process: half the workers
        words = list(p.map(_job, [{"op": "kept", "params": c["params"], "seed": seed * 1000 + i}
                                  for i, c in enumerate(planted)]))
    say("tests done")
    with pool(workers) as p:
        parent_ref = p.submit(_job, {"op": "score", "params": None, "first": REFERENCE_BASE, "count": stages[0],
                                     "scratch": scratch}).result()
        refs = [[] for _ in planted]
        live = list(range(len(planted)))
        done_lives = 0
        for stage in stages:
            todo = stage - done_lives
            if len(parent_ref) < stage * EPOCHS_PER_LIFE:
                parent_ref += p.submit(_job, {"op": "score", "params": None, "first": REFERENCE_BASE + done_lives,
                                              "count": todo, "scratch": scratch}).result()
            got = list(p.map(_job, [{"op": "score", "params": planted[i]["params"],
                                     "first": REFERENCE_BASE + done_lives, "count": todo, "scratch": scratch}
                                    for i in live]))
            for i, more in zip(live, got):
                refs[i] += more
            done_lives = stage
            nxt = []
            for i in live:
                g = gain(refs[i], parent_ref)
                line = min((tolerance, -tolerance), key=lambda x: abs(g["gain"] - x))
                if truth_class(g, tolerance) == "undetermined" and g["se"] > SE_TARGET and \
                        abs(g["gain"] - line) <= NEAR:
                    nxt.append(i)
            say(f"reference stage {stage} lives: {len(live)} candidates scored, {len(nxt)} go on")
            live = nxt
            if not live:
                break
    rows = []
    for c, w, ref in zip(planted, words, refs):
        g = gain(ref, parent_ref)
        rows.append({"kind": c["kind"], "word": w["word"], "observation": w["observation"], "failed": w["failed"],
                     "practice_gain": w["practice_gain"], "practice_gain_low": w["practice_gain_low"],
                     "gain": g["gain"], "se": g["se"], "sd": g["sd"], "epochs": g["epochs"],
                     "class": truth_class(g, tolerance), "behaviour": c["behaviour"][:16],
                     "reference_behaviour": behaviour(ref)[:16], "probe_differs": c["probe_differs"],
                     "reference_differs": round(differs(ref, parent_ref), 4)})
    by_kind = {}
    for kind in CONSTRUCTED:
        mine = [r for r in rows if r["kind"] == kind]
        by_kind[kind] = {"n": len(mine), "draws": draws.get(kind),
                         "distinct_behaviours": len({r["reference_behaviour"] for r in mine}),
                         "words": {w: sum(r["word"] == w for r in mine) for w in ("eligible", "rejected", "abstained")},
                         "classes": {c: sum(r["class"] == c for r in mine)
                                     for c in ("good", "null", "harmful", "undetermined")}}
    near = [r for r in rows if min(abs(r["gain"] - tolerance), abs(r["gain"] + tolerance)) <= NEAR]
    cpu1 = os.times()
    return {"split": "development", "seed": seed, "tolerance": tolerance, "vector": VECTOR,
            "draws": {"probe_lives": [PROBE_BASE, PROBE_BASE + PROBE_LIVES - 1],
                      "selection_lives": [SELECTION_BASE, SELECTION_BASE + SELECTION_LIVES - 1],
                      "reference_lives": [REFERENCE_BASE, REFERENCE_BASE + max(stages) - 1],
                      "epochs_per_life": EPOCHS_PER_LIFE, "T": T_DAYS, "stages": list(stages),
                      "se_target": SE_TARGET, "near": NEAR, "z": Z,
                      "fitting_seeds": "practice generic, 2 x (FIT_BASE + i)",
                      "test_seeds": "practice generic, 2 x (TEST_BASE + i) + 1"},
            "constructed": dict(CONSTRUCTED),
            "distinct_behaviours": len({r["reference_behaviour"] for r in rows}),
            "parent_is_always_defer": behaviour(parent_probe) == behaviour(defer_probe),
            "overfit_tries": {"tries": len(tries), "kept": sum(r["kind"] == "overfit" for r in rows), "rows": tries},
            "keep_rule": {k: getattr(candidate, k) for k in ("KEEP_CONFIDENCE", "KEEP_MIN_GAIN",
                                                             "KEEP_RETENTION_TOLERANCE", "KEEP_INTERRUPTION_RATE",
                                                             "TEST_VARIANTS")},
            "errors": errors(rows), "power": power(), "by_kind": by_kind,
            "reference_se": {"near_line": len(near), "near_line_at_target": sum(r["se"] <= SE_TARGET for r in near),
                             "max_se_near_line": round(max((r["se"] for r in near), default=0.0), 4),
                             "sd_median": round(float(np.median([r["sd"] for r in rows])), 4) if rows else None},
            "rows": rows, "wall_seconds": round(time.monotonic() - began, 1),
            "cpu_seconds": round(sum(cpu1[i] - cpu0[i] for i in range(4)), 1)}


def source() -> dict:
    """The tree measured: HEAD, whether it is dirty, and a digest of src/ (driver.source_block)."""
    return driver.source_block()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.learning.planted",
                                description="the keep rule's errors on planted candidates (RECURSIVE R3-B)")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--stages", default=",".join(map(str, STAGES)), help="reference lives per stage, rising")
    p.add_argument("--scratch", required=True)
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)
    driver.scratch_root(Path(args.scratch))         # never a folder of the user's home outside the checkouts
    stages = tuple(int(s) for s in args.stages.split(","))
    out = {"source": source()} | run(workers=max(1, min(args.workers, 4)), seed=args.seed, root=Path(args.scratch),
                                     log=lambda m: print(m, file=sys.stderr, flush=True), stages=stages)
    out["reading"] = reading(out)
    Path(args.out).write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(json.dumps(out["errors"], indent=1, sort_keys=True))
    return 0


__all__ = ["CONSTRUCTED", "REGISTERED_BOUND", "behaviour", "differs", "draw_kind", "errors", "fit", "gain", "kept",
           "main", "power", "reading", "run", "score", "source", "test_spec", "truth_class", "upper_bound"]

if __name__ == "__main__":
    os.umask(0o077)
    raise SystemExit(main())
