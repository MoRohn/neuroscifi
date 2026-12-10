"""The discovery comparison and the night's search measured on the product's own practice worlds (RECURSIVE R4-A).
Measurement only: every world is drawn by learning/practice.py's generator from seeds of this script; nothing of
acceptance/ is read.

Four tables, written to docs/quality/evidence/learning_discovery_dev.json:

  discovery  per practice environment, five methods at EQUAL simulated decisions (--budget), paired by environment,
             from rules-v1's own numbers (candidate.RULES_LIKE): best_of_n (independent episodes sampled at
             temperature 1), search (learning/search.py, reused states), rl_expected and rl_entropic (learning/
             local_rl.train on that one environment: its best episode, lived again by its forced actions), and
             search_rl (half the budget to rl_entropic, then the search from the trained numbers). Per method: the
             best verified result and the typical success (utility per decision), the paired difference of the best
             from best_of_n with a 90 % interval (Student's t), the share verified, and the cost (simulated
             decisions, updates, CPU seconds).
  local_rl   per signature, learning/local_rl.run's three arms from RULES_LIKE on public variants chosen by the
             curriculum (learning/hypotheses.curriculum, from a pool lived by the start) and re-scored greedily on
             unseen ones (the frozen arm: its best public plan forced, the frozen policy elsewhere; no search on the
             unseen variants): labels and gains.
  cells      whether the evidence cells (learning/estimate.py CELLS) occur on practice worlds: (a) the gain share
             and readings since of rules-v1's branch decisions on generic variants (the generator's whole declared
             range) and on variants of the night's signatures, percentiles, the cells' shares, the strata's shares
             of decisions (those under hypotheses.WEIGHT_MIN get no experiment), the share above 0.5 by design
             factor; (b) the product's path for a real gap (candidate._sets: practice.nearest over candidate.POOL x n
             variants) seeded from recorded states whose gain share lies above 0.5 (_recorded says how they were
             made): the kept variants' early states and the decisions on and after the probe day.
  night      the question of RECURSIVE's additions of 2026-12-09, item 2: per cause, practice individuals whose
             experience is generated (rules-v1's numbers lived on --experience variants of a drawn signature; every
             branch decision written as a trace of its own stratum, each act with one camera scope; for an evidence
             cause, the acts in the cause's cell (estimate.CELLS, or where no wrong act lies in it, the stand-in
             cell_of() names) labelled `suspect` when practice truth says they were wrong, `unsuspected` otherwise
             (NOT the product's label, learning/trace.later_reading_label, which needs 12 later readings of the scope
             that these episodes mostly do not hold: precision 1.0 here against about 0.80 for the product's, so the
             night's figures are optimistic), for poor_decision every wrong act settled `wrong`; the gap planted in
             the signature's stratum on the failing ones), and the night's search run twice from the same seed:
             `plain` (candidate.search as it was) and `hypotheses` (learning/hypotheses.plan before it, the shapes of
             the explanations still open among its starts, hypotheses.starts as learning/cycle.py's _decode adds
             them). For each: how often the search's best is NOT labelled defer_everything (Wilson 90 % interval), the
             start it came from, and its utility against "defer everything" on --eval fresh variants of the same
             signature (the paired mean per individual, then a 90 % interval over individuals), the paired difference
             of the two arms, and the night's cost (simulated decisions of the experiments and the search, the test's
             reserve apart; CPU seconds of this process; the fresh-process test is not run here).

The record names its source (HEAD, whether the tree differed from it, a digest of src/), the constants it ran with,
and `reading`: the fair reading of the night table, written from its intervals.

Every individual or environment runs in a worker process of its own (at most --workers at a time).

Usage:
  python scripts/bench_learning_discovery.py [--envs 12] [--budget 600] [--families 6] [--individuals 10]
                                             [--experience 8] [--eval 24] [--workers 4] [--out PATH]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import multiprocessing
import statistics
import subprocess
import time
from pathlib import Path

import numpy as np

from neuroscifi.instance import evidence, executive, store
from neuroscifi.learning import (candidate, config, estimate, features, hypotheses, local_rl, policy, practice, record,
                                 search)
from neuroscifi.learning import cycle as learning_cycle

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "quality" / "evidence" / "learning_discovery_dev.json"
STRATA = ("d.camera", "d.mechanism")
NIGHT_STRATA = ("d.mechanism", "d.camera")
NIGHT_ROWS = (("change_building", "estimate"), ("few_readings", "estimate"), ("poor_decision", "estimate"),
              ("change_building", "stand_in"), ("few_readings", "stand_in"))
CAUSES = ("change_building", "few_readings", "poor_decision")
COSTS = "V1"
T0 = practice.START
SEEDS = {"discovery": 7_000_000, "local_rl": 8_000_000, "night": 9_000_000, "eval": 950_000_000_000,
         "cells": 20_000_000, "seeded": 30_000_000}
G, R = features.NAMES.index("gain_share"), features.NAMES.index("readings_since")


def t_interval(values, level=0.90):
    n = len(values)
    if n < 2:
        return None
    m, sd = statistics.mean(values), statistics.stdev(values)
    half = candidate.t_quantile(0.5 + level / 2, n - 1) * sd / math.sqrt(n)
    return [round(m - half, 4), round(m + half, 4)]


def wilson(k, n, z=1.6448536269514722):
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 4), round(c + h, 4)]


def signature_of(i, base):
    rng = np.random.default_rng([base, i])
    return {"stratum": STRATA[i % len(STRATA)], "noise": float(rng.uniform(0.05, 0.25)),
            "change_rate": float(rng.uniform(0.5, 3.0)), "reference_reliability": float(rng.uniform(0.3, 0.9)),
            "cost_vector": COSTS}


def draw(sig, base, n):
    return practice.variants(sig, (base + k for k in range(100 * n + 100)), n)[0]


# ---- discovery --------------------------------------------------------------------------------------------------------

def discovery_one(args):
    i, budget = args
    sig = signature_of(i, SEEDS["discovery"])
    env = draw(sig, SEEDS["discovery"] + 1000 * i, 1)[0]
    start = candidate.RULES_LIKE
    out = {"environment": env["digest"][:16]}
    began = time.process_time()
    out["best_of_n"] = search.best_of_n(env, start, budget=budget, costs=COSTS, seed=i)
    out["search"] = search.search(env, start, budget=budget, costs=COSTS)
    for objective in ("expected", "entropic"):
        began = time.process_time()
        trained = local_rl.train([env], start, budget, objective, costs=COSTS, seed=i)
        out[f"rl_{objective}"] = _rl_result(env, start, trained, began)
    began = time.process_time()
    trained = local_rl.train([env], start, budget // 2, "entropic", costs=COSTS, seed=i)
    found = search.search(env, trained["params"], budget=budget - trained["decisions"], costs=COSTS)
    rl = _rl_result(env, start, trained, began)
    pick = found if found["best"] and found["best"]["utility"] >= rl["best"]["utility"] else rl
    out["search_rl"] = {"best": pick["best"], "typical": statistics.mean(
        [rl["typical"]] * len(trained["returns"]) + [found["typical"]] * found["episodes"]),
        "decisions": trained["decisions"] + found["decisions"], "updates": trained["updates"],
        "cpu_seconds": round(time.process_time() - began, 3)}
    return out


def _rl_result(env, start, trained, began):
    utility, _, plan = trained["best"]
    again = search.scored(search.live(env, start, plan), env, COSTS)
    return {"best": {"utility": utility, "verify_utility": again["verify_utility"],
                     "verified": math.isclose(again["utility"], utility, abs_tol=1e-9) and again["agree"]},
            "typical": statistics.mean(trained["returns"]), "decisions": trained["decisions"],
            "updates": trained["updates"], "cpu_seconds": round(time.process_time() - began, 3)}


METHODS = ("best_of_n", "search", "rl_expected", "rl_entropic", "search_rl")


def discovery_table(rows):
    out = {"n": len(rows)}
    for m in METHODS:
        best = [r[m]["best"]["utility"] for r in rows]
        diff = [r[m]["best"]["utility"] - r["best_of_n"]["best"]["utility"] for r in rows]
        out[m] = {"best": round(statistics.mean(best), 4), "typical": round(statistics.mean(r[m]["typical"]
                                                                                            for r in rows), 4),
                  "best_minus_best_of_n": round(statistics.mean(diff), 4), "interval": t_interval(diff),
                  "verified": sum(bool(r[m]["best"]["verified"]) for r in rows),
                  "decisions": round(statistics.mean(r[m]["decisions"] for r in rows), 1),
                  "updates": round(statistics.mean(r[m]["updates"] for r in rows), 1),
                  "cpu_seconds": round(statistics.mean(r[m]["cpu_seconds"] for r in rows), 3)}
    out["search"]["reused"] = round(statistics.mean(r["search"]["reused"] for r in rows), 1)
    out["search"]["transpositions"] = round(statistics.mean(r["search"]["transpositions"] for r in rows), 1)
    return out


# ---- local reinforcement on families ------------------------------------------------------------------------------------

def local_one(args):
    i, budget = args
    sig = signature_of(i, SEEDS["local_rl"])
    pool = draw(sig, SEEDS["local_rl"] + 1000 * i, 12)
    unseen = draw(sig, SEEDS["local_rl"] + 1000 * i + 500_000, 4)
    results = [search.scored(search.live(e, candidate.RULES_LIKE), e, COSTS)["utility"] for e in pool]
    public = [env for env, _, _ in hypotheses.curriculum(pool, results, 4, seed=i)]
    out = local_rl.run(public, unseen, candidate.RULES_LIKE, budget, costs=COSTS, seed=i)
    out["pool_decisions"] = sum(e["design"]["horizon"] for e in pool)
    return out


def local_table(rows):
    out = {"n": len(rows)}
    for arm in local_rl.ARMS:
        words = [r["arms"][arm]["label"] for r in rows]
        out[arm] = {"labels": {w: words.count(w) for w in local_rl.LABELS},
                    "public_gain": round(statistics.mean(r["arms"][arm]["public_gain"] for r in rows), 4),
                    "unseen_gain": round(statistics.mean(r["arms"][arm]["unseen_gain"] for r in rows), 4),
                    "unseen_interval": t_interval([r["arms"][arm]["unseen_gain"] for r in rows]),
                    "decisions": round(statistics.mean(r["arms"][arm]["decisions"] for r in rows), 1),
                    "updates": round(statistics.mean(r["arms"][arm]["updates"] for r in rows), 1),
                    "cpu_seconds": round(statistics.mean(r["arms"][arm]["cpu_seconds"] for r in rows), 3)}
    return out


# ---- the evidence cells on practice worlds ------------------------------------------------------------------------

def _branches(env, params=candidate.RULES_LIKE):
    """Every branch decision of `params` lived on `env`: (action, gain_share, readings_since, stratum, day,
    features)."""
    out = []
    for r in search.live(env, params):
        if r.get("branch"):
            out.append((r["decision"], r["x"][G], r["x"][R], r["stratum"], r["day"], list(r["x"])))
    return out


def _design(env):
    d = env["design"]
    return {"noise": d["noise"], "cameras": d["cameras"], "rate": statistics.mean(d["rates"]),
            "structure": d["structure"], "factor": d["factor"], "reference": d["reference"], "onset": d["onset"],
            "horizon": d["horizon"]}


def cells_one(args):
    """(a): generic practice variants (the generator's whole declared range: practice.environment(generic=True)), or
    (`signed`) variants of the night's drawn signatures (signature_of, its strata NIGHT_STRATA), rules-v1's numbers
    lived on each; every branch decision with its variant's design."""
    i, n, signed = args
    seeds = range(SEEDS["cells"] + 1000 * i, SEEDS["cells"] + 1000 * i + 1000)
    if signed:
        sig = signature_of(i, SEEDS["night"]) | {"stratum": NIGHT_STRATA[i % len(NIGHT_STRATA)]}
        envs = practice.variants(sig, seeds, n)[0]
    else:
        envs = practice.variants(None, seeds, n, generic=True)[0]
    return [(_design(env), _branches(env)) for env in envs]


def seeded_one(args):
    """(b): the product's path for a real gap: candidate._sets draws candidate.POOL x n variants of the signature and
    practice.nearest keeps the n whose early state lies nearest the recorded states. Lived by rules-v1's numbers:
    the early state's gain share of each kept variant, and the gain share of every branch decision on the probe
    day and on the days after it."""
    i, states, pool_factor = args
    sig = signature_of(i, SEEDS["seeded"])
    n = candidate.TRAIN_VARIANTS
    pool, seeds = practice.variants(sig, range(SEEDS["seeded"] + 10_000 * i, SEEDS["seeded"] + 10_000 * (i + 1)),
                                    pool_factor * n)
    kept, _ = practice.nearest(pool, seeds, n, states)
    out = []
    for env in kept:
        early = practice.early_state(env)
        probe = practice.probe_day(env)
        out.append({"early_gain": None if early is None else early[G], "probe_day": probe,
                    "decisions": [(a, g, d - probe) for a, g, _, _, d, _ in _branches(env)]})
    return out


def _percentiles(values):
    if not values:
        return None
    return {f"p{q}": round(float(v), 4) for q, v in zip((1, 10, 25, 50, 75, 90, 99, 100),
                                                         np.percentile(values, (1, 10, 25, 50, 75, 90, 99, 100)))}


def _share(values, test):
    return {"n": len(values), "share": round(sum(map(test, values)) / len(values), 4) if values else None,
            "count": sum(map(test, values))}


def _recorded(cells):
    """The recorded states (b) seeds from: branch decisions of (a) whose gain share lies above 0.5, by the product's
    own rule and features (acts first, then any action), at most 8; when (a) holds none, states made by
    construction: the median act vector of (a) with its gain share set to 0.8 (the product's writers are not used
    for these: they would only store the same 14 numbers)."""
    for want, source in (("act", "product_rule_acts"), (None, "product_rule_any_action")):
        vectors = [x for _, branches in cells for a, g, _, _, _, x in branches if g > 0.5 and want in (None, a)]
        if vectors:
            return {"source": source, "available": len(vectors), "vectors": vectors[:8]}
    acts = np.array([x for _, branches in cells for a, _, _, _, _, x in branches if a == "act"])
    x = [float(v) for v in np.median(acts, axis=0)]
    x[G] = 0.8
    return {"source": "constructed", "available": 0, "vectors": [x]}


def _spread(cells):
    """The gain share and readings since of the branch decisions of `cells` [(design, branches)]."""
    acts = [(g, r) for _, branches in cells for a, g, r, _, _, _ in branches if a == "act"]
    every = [(g, r) for _, branches in cells for a, g, r, _, _, _ in branches]
    above = estimate.CELLS["change_building"]
    few = estimate.CELLS["few_readings"]
    strata = {}
    for _, branches in cells:
        for _, _, _, stratum, _, _ in branches:
            strata[stratum] = strata.get(stratum, 0) + 1
    total = sum(strata.values())
    by = {}
    for key, bins in (("noise", (0.0, 0.08, 0.15, 0.25, 1.0)), ("rate", (0.0, 0.9, 1.2, 2.0)),
                      ("cameras", (0.5, 1.5, 2.5, 3.5)), ("horizon", (0, 11.5, 13.5, 16))):
        rows = {}
        for design, branches in cells:
            v = design[key]
            label = next(f"{lo}-{hi}" for lo, hi in zip(bins, bins[1:]) if lo <= v < hi)
            rows.setdefault(label, []).extend(g for _, g, _, _, _, _ in branches)
        by[key] = {k: {"n": len(v), "above_half": round(sum(g > 0.5 for g in v) / len(v), 4), "max": round(max(v), 4)}
                   for k, v in sorted(rows.items()) if v}
    for key in ("structure", "factor", "reference"):
        rows = {}
        for design, branches in cells:
            rows.setdefault(str(design[key]), []).extend(g for _, g, _, _, _, _ in branches)
        by[key] = {k: {"n": len(v), "above_half": round(sum(g > 0.5 for g in v) / len(v), 4), "max": round(max(v), 4)}
                   for k, v in sorted(rows.items()) if v}
    after = {}
    for design, branches in cells:
        if design["onset"] is None:
            continue
        for _, g, _, _, day, _ in branches:
            after.setdefault(min(day - design["onset"], 6), []).append(g)
    by["days_after_onset"] = {str(k): {"n": len(v), "above_half": round(sum(g > 0.5 for g in v) / len(v), 4),
                                       "max": round(max(v), 4)} for k, v in sorted(after.items())}
    return {
        "variants": len(cells), "act_decisions": len(acts), "branch_decisions": len(every),
        "acts_gain_share": _percentiles([g for g, _ in acts]),
        "acts_readings_since": _percentiles([r for _, r in acts]),
        "acts_change_building_cell": _share([g for g, _ in acts], lambda g: above({"gain_share": g})),
        "acts_few_readings_cell": _share([r for _, r in acts], lambda r: few({"readings_since": r})),
        "all_branch_change_building_cell": _share([g for g, _ in every], lambda g: above({"gain_share": g})),
        "all_branch_gain_share": _percentiles([g for g, _ in every]),
        "strata_share_of_branch_decisions": {k: round(v / total, 4) for k, v in sorted(strata.items())},
        "strata_under_weight_min": sorted(k for k, v in strata.items() if v / total < hypotheses.WEIGHT_MIN),
        "gain_share_by_design": by,
    }


def cells_table(cells, signed, seeded, recorded):
    probe = [g for row in seeded for v in row for a, g, d in v["decisions"] if d == 0]
    later = [g for row in seeded for v in row for a, g, d in v["decisions"] if d > 0]
    later_acts = [g for row in seeded for v in row for a, g, d in v["decisions"] if d > 0 and a == "act"]
    early = [v["early_gain"] for row in seeded for v in row if v["early_gain"] is not None]
    return {
        "a_generic": _spread(cells),
        "a_signature": _spread(signed),
        "b_seeded": {
            "states": recorded,
            "variants": sum(len(row) for row in seeded),
            "early_state_gain_share": _percentiles(early),
            "early_state_above_half": _share(early, lambda g: g > 0.5),
            "probe_day_decisions_above_half": _share(probe, lambda g: g > 0.5),
            "later_decisions_above_half": _share(later, lambda g: g > 0.5),
            "later_acts_above_half": _share(later_acts, lambda g: g > 0.5),
        },
    }


# ---- the night ---------------------------------------------------------------------------------------------------------

def _experience(sig, base, n):
    """Branch decisions of rules-v1's numbers lived on `n` variants: (features, allowed, stratum, wrong by practice
    truth, action)."""
    out = []
    for env in draw(sig, base, n):
        ep = search.Episode(env, candidate.RULES_LIKE)
        try:
            while not ep.over:
                ep.decide()
            records = ep.finish()
        finally:
            ep.close()
        for r in records:
            if r.get("branch"):
                wrong = practice.reward([r], env, COSTS)["acts_wrong"] > 0
                out.append((r["x"], r["allowed"], r["stratum"], wrong, r["decision"]))
    return out


def cell_of(cause, experience, mode="estimate"):
    """(the test of an act's features for the cause's cell, its name). `mode` "estimate": estimate.CELLS' own cell
    (the real one). "stand_in", a labelled extra row only: the third of the acts furthest on the cell's side of the
    same feature (the highest gain shares; the fewest readings since a settled outcome). None for poor_decision
    (every wrong act)."""
    if cause not in estimate.CELLS:
        return None, "wrong_acts"
    if mode == "estimate":
        return estimate.CELLS[cause], "estimate_cell"
    key, sign = ("gain_share", 1.0) if cause == "change_building" else ("readings_since", -1.0)
    values = sorted(sign * dict(zip(features.NAMES, x))[key] for x, _, _, _, action in experience if action == "act")
    if not values:
        return estimate.CELLS[cause], "estimate_cell"
    cut = values[(2 * len(values)) // 3]
    return (lambda x: sign * x[key] >= cut), "stand_in_third"


def individual(cause, sig, experience, now, mode="estimate"):
    """An in-memory individual at `propose` holding the experience as traces (rules-v1's, each act with one camera
    scope of its region) and a planted gap of `cause` in the signature's stratum on the failing acts: for an evidence
    cause the acts in its cell (cell_of), each scope labelled `suspect` when practice truth says the act was wrong,
    `unsuspected` otherwise; for poor_decision every wrong act settled `wrong`. (None, None, cell name) when nothing
    fails."""
    db = store.create(":memory:", T0)
    config.save(db, config.LearningConfig(mode="propose", cost_vector=COSTS), T0, by="practice")
    evidence.start_epoch(db, "experience", T0)
    executive.decide(db, "experience", T0 + 1, record=True)
    decision = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
    cell, cell_name = cell_of(cause, experience, mode)
    names = features.NAMES
    failing = []
    for k, (x, allowed, stratum, wrong, action) in enumerate(experience):
        digest = f"{k:016x}"
        scopes = [{"scope_digest": digest, "scope_kind": "camera", "root_digest": f"{k + 1:016x}",
                   "stratum": stratum.split(".")[0] + ".camera", "probability": 0.9, "held": 1}] \
            if action == "act" else []
        tid = record.write_trace(db, epoch_digest="0" * 16, decision_id=decision, state_version=1, horizon=k + 1,
                                 stratum=stratum, rule="learned-v1", features=list(x),
                                 allowed={a: 0.0 for a in allowed}, action=action, confidence=0.9,
                                 issued_at=T0 + 10 + k, scopes=scopes)
        if action != "act":
            continue
        if cell is not None and cell(dict(zip(names, x))):
            record.label_scope(db, tid, digest, "suspect" if wrong else "unsuspected", T0 + 50_000 + k)
            if wrong:
                failing.append(tid)
        elif cell is None and wrong:
            record.settle_scope(db, tid, digest, outcome="wrong", at=T0 + 50_000 + k)
            failing.append(tid)
    if not failing:
        db.close()
        return None, None, cell_name
    gap = record.open_gap(db, stratum=sig["stratum"], cause=cause, origin="planted", now=now,
                          refs=[("trace", t) for t in failing],
                          boundary={"state_version": 1, "horizon": 1, "settled": len(failing), "wrong": len(failing)})
    record.move_gap(db, gap, "open", "investigating", now, next_word="search", next_values=[0.0])
    return db, gap, cell_name


def night_one(args):
    cause, mode, i, n_experience, n_eval = args
    sig = signature_of(i, SEEDS["night"] + CAUSES.index(cause)) | {"stratum": NIGHT_STRATA[i % len(NIGHT_STRATA)]}
    base = SEEDS["night"] + 100_000 * CAUSES.index(cause) + 1000 * i
    experience = _experience(sig, base, n_experience)
    evals = draw(sig, SEEDS["eval"] + base, n_eval)
    left = dict(config.NIGHT)["decisions"][0]
    out = {"cause": cause, "mode": mode, "stratum": sig["stratum"], "experience_acts": sum(
        a == "act" for *_, a in experience)}
    defer = [search.scored(search.live(e, candidate.DEFER_EVERYTHING), e, COSTS)["utility"] for e in evals]
    for arm in ("plain", "hypotheses"):
        now = T0 + 100_000
        db, gap, out["cell"] = individual(cause, sig, experience, now, mode)
        if db is None:
            return out | {"empty": True}
        try:
            began = time.process_time()
            planned = {"spent": 0, "starts": [], "no_change": None, "experiments": [], "odds": {}}
            if arm == "hypotheses":
                hypotheses.ensure(db, gap, now)
                planned = hypotheses.plan(db, gap, left, i, now, signature=sig)
                hypotheses.write(db, gap, planned, now)
            if planned["no_change"]:
                out[arm] = {"no_change": planned["no_change"], "decisions": planned["spent"],
                            "experiments": [k for k, *_ in planned["experiments"]],
                            "cpu_seconds": round(time.process_time() - began, 3)}
                continue
            found = candidate.search(db, gap, left - planned["spent"], i, signature=sig, now=now, slice_budget=0)
            probes = found["spent"]
            if arm == "hypotheses":         # as learning/cycle.py's _decode rebuilds the starts for the slices
                found["state"]["starts"] += hypotheses.starts(db, gap)
            state = found["state"]
            found = candidate.search(db, gap, state["budget"], state["seed"], now=now, resume=state)
            cpu = time.process_time() - began
            params = found["parameters"]
            mine = [search.scored(search.live(e, params), e, COSTS)["utility"] for e in evals]
            diffs = [a - b for a, b in zip(mine, defer)]
            out[arm] = {"label": found["label"], "start": found["start"], "proposed": found["candidate"] is not None,
                        "training_utility": found["utility"], "parent_utility": found["parent_utility"],
                        "practice_utility": statistics.mean(mine), "defer_utility": statistics.mean(defer),
                        "gain_over_defer": statistics.mean(diffs),
                        "decisions": found["spent"] + planned["spent"], "reserve": found["reserve"],
                        # the night's split (simulated decisions): the experiments before the search, the sets'
                        # nearest-state probes, the search's evaluations, the fresh-process test's reserve
                        "split": {"experiments": planned["spent"], "sets": probes,
                                  "search": found["spent"] - probes, "test": found["reserve"]},
                        "seeded": bool(state["seeded"]), "evaluations": found["state"]["evaluations"],
                        "experiments": [k for k, *_ in planned["experiments"]],
                        "odds": {k: round(v, 3) for k, v in planned["odds"].items()},
                        "cpu_seconds": round(cpu, 3)}
        finally:
            db.close()
    return out


def night_table(rows):
    out = {}
    for cause, mode in NIGHT_ROWS:
        every = [r for r in rows if r["cause"] == cause and r["mode"] == mode]
        mine = [r for r in every if not r.get("empty")]
        key = cause if mode == "estimate" else f"{cause} (stand-in cell, not the product's)"
        entry = {"individuals": len(mine), "empty": len(every) - len(mine),
                 "note": "empty: n = 0" if every and not mine else None}
        if not mine:
            out[key] = entry
            continue
        for arm in ("plain", "hypotheses"):
            searched = [r[arm] for r in mine if "label" in r[arm]]
            not_defer = sum(r["label"] != "defer_everything" for r in searched)
            gains = [r["gain_over_defer"] for r in searched]
            starts = [r["start"] for r in searched]
            entry[arm] = {
                "searched": len(searched), "no_change": len(mine) - len(searched),
                "not_defer_everything": not_defer, "not_defer_share_interval": wilson(not_defer, len(searched)),
                "starts": {s: starts.count(s) for s in sorted(set(starts), key=str)},
                "proposed": sum(r["proposed"] for r in searched),
                "practice_utility": round(statistics.mean(r["practice_utility"] for r in searched), 4)
                if searched else None,
                "defer_utility": round(statistics.mean(r["defer_utility"] for r in searched), 4) if searched else None,
                "gain_over_defer": round(statistics.mean(gains), 4) if gains else None,
                "gain_interval": t_interval(gains),
                "decisions": round(statistics.mean(r[arm]["decisions"] for r in mine), 1) if mine else None,
                "reserve": round(statistics.mean(r["reserve"] for r in searched), 1) if searched else None,
                "cpu_seconds": round(statistics.mean(r[arm]["cpu_seconds"] for r in mine), 3) if mine else None,
                "experiments": {k: sum(e.count(k) for e in (r[arm]["experiments"] for r in mine))
                                for k in hypotheses.KINDS},
                "no_change_labels": sorted(r[arm]["no_change"] for r in mine if "no_change" in r[arm]),
                "split": {k: round(statistics.mean(r["split"][k] for r in searched), 1)
                          for k in ("experiments", "sets", "search", "test")} if searched else None,
                "split_min_search": min((r["split"]["search"] for r in searched), default=None),
                "seeded": sum(r["seeded"] for r in searched),
                "evaluations": round(statistics.mean(r["evaluations"] for r in searched), 1) if searched else None,
            }
        both = [r["hypotheses"]["gain_over_defer"] - r["plain"]["gain_over_defer"] for r in mine
                if "label" in r["plain"] and "label" in r["hypotheses"]]
        entry["hypotheses_minus_plain"] = {"n": len(both), "mean": round(statistics.mean(both), 4) if both else None,
                                           "interval": t_interval(both)}
        out[key] = entry
    return out


def _side(interval):
    if interval is None:
        return "not measured"
    return "above zero" if interval[0] > 0 else "below zero" if interval[1] < 0 else "crosses zero"


def reading(night):
    """The fair reading of the night table, from its 90 % intervals only."""
    lines, above = [], []
    for key, entry in night.items():
        mine = entry.get("hypotheses")
        if mine is None:
            continue
        side = _side(mine["gain_interval"])
        if side == "above zero":
            above.append(key)
        if key not in CAUSES:
            continue
        verdict = {"above zero": "shown better than defer everything",
                   "below zero": "shown worse than defer everything (interval wholly below zero)",
                   "crosses zero": "not shown to differ from defer everything"}.get(side, side)
        lines.append(f"{key}: with the explanations, {verdict}; against the plain search the paired difference "
                     f"{_side(entry['hypotheses_minus_plain']['interval'])}.")
    shown = [k for k in CAUSES if k in night and night[k].get("hypotheses")
             and _side(night[k]["hypotheses"]["gain_interval"]) == "above zero"]
    head = ("No cause is shown to beat defer everything on practice. " if not shown else
            "Shown to beat defer everything on practice: " + ", ".join(shown) + ". ")
    tail = (" The intervals wholly above zero: " + ", ".join(above) + "." if above else
            " No interval lies wholly above zero.")
    return head + " ".join(lines) + tail + (
        " The suspect labels of the evidence causes come from practice truth (precision 1.0), not from the "
        "product's later-reading label (about 0.80), so these night figures are optimistic.")


def source():
    """HEAD, whether the working tree differed from it, and a digest of src/ (every file's path and bytes, sorted)."""
    def git(*a):
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    h = hashlib.sha256()
    for path in sorted(p for p in (ROOT / "src").rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        h.update(str(path.relative_to(ROOT)).encode() + b"\0" + path.read_bytes() + b"\0")
    return {"head": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain")), "src_digest": h.hexdigest()}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--envs", type=int, default=12)
    p.add_argument("--budget", type=int, default=600)
    p.add_argument("--families", type=int, default=6)
    p.add_argument("--individuals", type=int, default=10)
    p.add_argument("--experience", type=int, default=8)
    p.add_argument("--eval", type=int, default=24)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--cell-variants", type=int, default=600)
    p.add_argument("--seeded", type=int, default=12)
    p.add_argument("--out", type=Path, default=OUT)
    args = p.parse_args(argv)
    began = time.time()
    origin = source()
    with multiprocessing.get_context("spawn").Pool(min(4, args.workers), maxtasksperchild=1) as pool:
        discovery = pool.map(discovery_one, [(i, args.budget) for i in range(args.envs)])
        families = pool.map(local_one, [(i, args.budget) for i in range(args.families)])
        cells = [v for part in pool.map(cells_one, [(i, args.cell_variants // 24, False) for i in range(24)])
                 for v in part]
        signed = [v for part in pool.map(cells_one, [(i, args.cell_variants // 24, True) for i in range(24)])
                  for v in part]
        recorded = _recorded(cells)
        seeded = pool.map(seeded_one, [(i, recorded["vectors"], candidate.POOL) for i in range(args.seeded)])
        nights = pool.map(night_one, [(c, mode, i, args.experience, args.eval) for c, mode in NIGHT_ROWS
                                      for i in range(args.individuals)])
    result = {
        "what": "RECURSIVE R4-A: discovery on the product's own practice worlds (development seeds of this script); "
                "utility per decision under " + COSTS,
        "generator": practice.GENERATOR, "capabilities": practice.CAPABILITIES_DIGEST,
        "source": origin,
        "constants": {"budget": args.budget, "search_nodes": search.NODES, "search_depth": search.DEPTH,
                      "puct": search.PUCT, "batch": local_rl.BATCH, "learning_rate": local_rl.LEARNING_RATE,
                      "penalty": local_rl.PENALTY, "night_decisions": dict(config.NIGHT)["decisions"][0],
                      "floor": hypotheses.FLOOR, "hold": hypotheses.HOLD, "pre_share": hypotheses.PRE_SHARE,
                      "plan_most": hypotheses.PLAN_MOST, "most": hypotheses.MOST,
                      "env_variants": hypotheses.ENV_VARIANTS, "building": hypotheses.BUILDING, "few": hypotheses.FEW,
                      "local_rl_budget": hypotheses.LOCAL_RL_BUDGET, "lost": dict(learning_cycle.LOST),
                      "args": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()}},
        "labels": "the night's suspect labels from practice truth (precision 1.0), not trace.later_reading_label "
                  "(about 0.80): its figures are optimistic",
        "discovery": discovery_table(discovery),
        "local_rl": local_table(families),
        "cells": cells_table(cells, signed, seeded, {k: v for k, v in recorded.items() if k != "vectors"}),
        "night": night_table(nights),
        "night_rows": nights,
        "reading": None,
        "wall_seconds": round(time.time() - began, 1),
        "parameters_digest_of_start": policy.digest(candidate.RULES_LIKE),
    }
    result["reading"] = reading(result["night"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    print(json.dumps({k: result[k] for k in ("discovery", "local_rl", "cells", "night", "reading", "wall_seconds")},
                     indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
