"""A candidate for `learned-v1` by plain search, its test in a fresh process, and the one keep rule (spec RECURSIVE 6,
7 items 5 and 6, 15.2, 15.4, 16.1; ADR-122 items 3 and 4).

search(conn, gap, budget, seed) is the first, plain proposer: coordinate and random search over the policy's numbers
(learning/policy.py), scored by the mean utility (practice.reward) on a training set of practice variants
(learning/practice.py) drawn for the gap, within a budget of simulated decisions that it never exceeds. Its starting
points are the parent (the active candidate; with none, rules-v1 itself), DEFER_EVERYTHING (the policy that defers
wherever learned-v1 may decide) and RULES_LIKE (numbers that reproduce rules-v1's choice in every region: act over
test_reference over defer, ask where rules-v1 asks; the one difference is region a after an answered question, where
rules-v1 defers and these numbers request a reference). The best start is the incumbent; each step changes it and
keeps the change when the training utility rises. Steps go through the coordinates in SEARCH_ORDER (the biases, then
the weights of act, test_reference and ask on each feature; the defer row is never moved, since only differences of
scores choose), trying +step then -step on each, halving the step after a sweep without a gain, and every third step
is a random move of all of them. Each step's randomness comes from (seed, step), so a search is the same from its
seed and its state, and can be run in slices (`slice_budget`, `resume`).

The budget is the night's, test included (the split's constants are in one place, below): the search first
reserves what the fresh-process test will spend (candidate and parent on each of TEST_VARIANTS unseen variants, and
on RETENTION_VARIANTS of each earlier kept set; about 900 simulated decisions at 10 to 15 days a variant), and the
nearest-state probes when they fit; the rest holds at most SEARCH_EVALUATIONS evaluations, each running the
training set once (TRAIN_VARIANTS variants, about 100 decisions). At the default night budget (config NIGHT
decisions, 2,500) that is about ten to fifteen evaluations: the three starts and up to a dozen steps. The search
never spends the reserve; trial() spends it and records it as the test experiment's cost. That finds "defer
everything" (a start), rules-v1's behaviour (a start), and a threshold on one or two features (a bias and a weight,
e.g. "act where it may, defer elsewhere", one step from a start): what lies a few coordinate steps from a start. It
cannot tune many weights together, cannot find a policy whose gain appears only in states the training variants
never reach, and on eight variants it can overfit them (the test on 36 unseen variants is there for that).

"Defer everything" is a legitimate candidate when it beats its parent; the search labels it so (`arm`
`defer_everything` in the experiment's result and the candidate's training record), because the evaluator separately
requires a learned arm to beat "always defer".

Unnecessary deferral is REPORTED, never judged (spec v1 L2; D-V6 keeps any keep-rule check against it for a registered
amendment): the search's result and the candidate's training record carry it for the best the search found on the
training variants, and the test's figures for the unseen variants, under the key "defer", in the record's existing
fixed words: {"share": the candidate's deferrals over its decisions, "baseline": the parent's share, "act": the right
acts given up, i.e. the days the candidate deferred where its parent, on the same day of the same variant, acted and
was right (practice.reward's right act)}. keep() reads none of it.

test(params, parent, spec) runs in a FRESH PROCESS: the interpreter started isolated (-I) with this package's own
directory placed just before the first site-packages entry of its path (the copy the parent runs, which a bare `-m`
could not guarantee in a checkout or worktree; the child refuses to run when `neuroscifi` is imported from anywhere
else), in a new empty
`learning-scratch-*` directory as its working directory and home, handed on stdin the candidate's numbers, the
parent's numbers (or null: rules-v1), the name of the cost vector and the test sets' seeds with the numbers and fixed
words that shape their variants, and nothing else: no database path, no teacher, no training score, no retry. A
scratch directory older than TEST_TIMEOUT left by a test this user's process could not clean (a killed one) is swept
when the next test starts. The child runs in its own process group, killed on its timeout, on the caller's stop()
and when the call ends any other way; on Linux it also dies with its parent (the parent-death signal). It returns paired per-variant utilities of candidate and parent on unseen variants, and separately on the kept test sets
of earlier gaps (the retention check). The child's variants are checked against the digests the parent drew.

keep(result) is the ONE rule (spec 7 item 6): `eligible` only when the paired gain's lower bound
(one-sided KEEP_CONFIDENCE, Student's t) is above zero, the estimate is at least KEEP_MIN_GAIN, no earlier set loses
more than KEEP_RETENTION_TOLERANCE, and the interruptions per decision stay within their bound (the parent's, or
KEEP_INTERRUPTION_RATE when that is higher); otherwise `rejected` with the fixed-word observation that would justify
another look (REJECTION_OBSERVATIONS); `abstained` when the test did not complete. The KEEP_* constants are named here
only, read by the harness and set by no learner. To the owner the words are "passed its own practice test" and "did
not pass its own practice test".

Writes go through learning/record.py only: a `learning_experiments` row per search and per test (the design with the
prediction written before it ran, the budget, the cost actually spent, the result), a `learning_candidates` row
(`proposed`, then `eligible` or `rejected` by trial()), with its lineage to the gap and the parent.
"""

from __future__ import annotations

import contextlib
import json
import math
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from ..instance import store
from . import config, estimate, features, policy, practice, record
from . import rule as seam

# ---- the keep rule's constants (read by the harness; set by no learner) -------------------------------------------------
KEEP_CONFIDENCE = 0.95          # one-sided: the lower bound of the paired gain
KEEP_MIN_GAIN = 0.05            # utility per decision: the minimum useful size of a gain
KEEP_RETENTION_TOLERANCE = 0.05     # utility per decision an earlier gap's kept set may lose
KEEP_INTERRUPTION_RATE = 3 / 7      # interruptions per decision a candidate may cause where its parent causes fewer
KEEP_RETENTION_SETS = 3         # the most recent earlier gaps' kept sets that are tested again
REJECTION_OBSERVATIONS = {
    "test_completes": "the test did not complete; another test that completes",
    "fewer_interruptions": "it interrupted the owner more than its bound; a candidate that interrupts less",
    "earlier_sets_kept": "an earlier gap's kept set got worse beyond the tolerance; a candidate that keeps it",
    "new_outcomes": "it was no better than its parent; new settled outcomes in this stratum",
    "larger_gain": "its gain was under the minimum useful size; a larger gain",
    "more_variants": "its gain's lower bound was not above zero; more test variants",
    "not_local": "it changed decisions mostly outside the situations of its gap; a candidate that changes those only",
}
LOCAL_SHARE = 0.8               # spec 20.3: of the test's decisions where candidate and parent differ, the share BY
                                # WEIGHT (the reward's table; an untraced day 1) that must lie in the gap's cell
WORDS = {"eligible": "passed its own practice test", "rejected": "did not pass its own practice test",
         "abstained": "did not pass its own practice test (the test did not complete)"}
# ---- the night's budget, split between the search and its test (module doc) ---------------------------------------------
TRAIN_VARIANTS = 8              # variants of the training set: one evaluation runs each once
TEST_VARIANTS = 36              # unseen variants of the fresh-process test, candidate and parent on each
SEARCH_EVALUATIONS = 15         # the most evaluations of one search, its starts included
RETENTION_VARIANTS = 6          # variants of each earlier kept set the test runs again
# ---- the search ------------------------------------------------------------------------------------------------------
POOL = 2                        # nearest-state seeding draws POOL x n variants and keeps n
SEARCH_STEP = 1.0
SEARCH_MIN_STEP = 0.125
RANDOM_EVERY = 3
TEST_TIMEOUT = 900.0            # seconds of the fresh process (spec 15.4: the learning harness's own cap)
STOP_POLL = 0.5                 # seconds between two asks of the test's stop() while the fresh process runs
# The launch seam of the fresh-process test (test()'s doc has the contract): None, the product's own launch
# (subprocess.Popen in its own session); else a launcher an embedding program puts here, e.g. one that hands the
# start to a process that is allowed to start one.
LAUNCHER = None
SEED_SPACE = 100_000            # variant seeds of one search: 2 x (seed x SEED_SPACE + i) train, + 1 test
_N = features.SIZE
_BIAS = len(policy.ACTIONS) * _N


def _biases(act, test_reference, ask, defer) -> tuple:
    p = [0.0] * policy.SIZE
    p[_BIAS:] = [act, test_reference, ask, defer]
    return policy.check(p)


DEFER_EVERYTHING = _biases(0.0, 0.0, 0.0, 1.0)
RULES_LIKE = _biases(2.0, 1.0, 3.0, 0.0)
_MOVED = [a for a in policy.ACTIONS if a != "defer"]
# spec 20.3: the weights on features that describe a history an in-memory episode cannot reproduce are never moved
# (the start's values, the parent's when it starts from the parent, stay)
FROZEN = ("change_rate", "confident_errors", "continues_setup", "budget_left")
SEARCH_ORDER = tuple([_BIAS + policy.ACTIONS.index(a) for a in _MOVED]
                     + [policy.ACTIONS.index(a) * _N + f for a in _MOVED for f in range(_N)
                        if features.NAMES[f] not in FROZEN])
_FROZEN_AT = tuple(policy.ACTIONS.index(a) * _N + features.NAMES.index(f) for a in policy.ACTIONS for f in FROZEN)


def starts(parent, shapes=(), generic=False) -> list:
    """The search's starts [(label, numbers)]: the parent, DEFER_EVERYTHING, RULES_LIKE, then `shapes` (the gap's
    explanations'). At practice `own` with a learned parent every start but the parent carries the parent's values on
    the frozen coordinates (FROZEN, every action: spec 20.3, "the parent's values stay"), which the search never
    moves; at generic, or from rules-v1, the starts are as written."""
    out = [("parent", None if parent is None else list(parent)), ("defer_everything", list(DEFER_EVERYTHING)),
           ("rules-v1", list(RULES_LIKE))] + [(label, list(numbers)) for label, numbers in shapes]
    if not generic and parent is not None:
        for _, numbers in out[1:]:
            for i in _FROZEN_AT:
                numbers[i] = float(parent[i])
    return out


# ---- evaluation -------------------------------------------------------------------------------------------------------

def _cost(envs) -> int:
    return sum(env["design"]["horizon"] for env in envs)


def _scores(envs, lives, costs, weights=None, frames=None):
    """[(utility, interruptions, decisions, (decisions the candidate scored, those it deferred))] of the lives
    (practice.run's results) on each variant, the utility weighted by `weights` (spec 20.2) when given, each day by
    its cell in `frames` (the parent's cells on each variant, day by day) when given."""
    out = []
    for i, (env, lived) in enumerate(zip(envs, lives)):
        scored = [r for r in lived["records"] if r["scored"]]
        cells = None if frames is None else frames[i]
        out.append((practice.reward(lived["records"], env, costs, weights, cells)["utility"],
                    lived["counters"]["interruptions"], lived["counters"]["decisions"],
                    (len(scored), sum(r["decision"] == "defer" for r in scored))))
    return out


def _episodes(envs, params, costs, weights=None, frames=None):
    """_scores of `params` (None: rules-v1) lived on each variant, and the lives (the deferral reported, spec v1 L2)."""
    lives = [practice.run(env, params) for env in envs]
    return _scores(envs, lives, costs, weights, frames), lives


def frame(life) -> list:
    """A life's cells day by day (practice.run's records): what the other side of a comparison is weighed by."""
    return [r["cell"] for r in life]


def local_of(conn, gap) -> str:
    """The gap's cell as the locality rule reads it (spec 20.3): its cause when that is a cell of estimate.CELLS
    (change_building, few_readings), else its stratum."""
    stratum, cause = conn.execute("SELECT stratum, cause FROM learning_gaps WHERE id=?", (gap,)).fetchone()
    return cause if cause in estimate.CELLS else stratum


def _inside(record_, local) -> bool:
    """Whether a day's record (practice.run) lies in the cell `local` (local_of)."""
    if record_.get("x") is None:
        return False
    if local in estimate.CELLS:
        return estimate.CELLS[local](dict(zip(features.NAMES, record_["x"])))
    return record_["stratum"] == local


def _locality(mine, theirs, local, table) -> tuple:
    """(differ, inside, differ_weight, inside_weight): the days where the candidate's and the parent's decisions
    differ, over paired lives of the same variants, and of those the days the PARENT's decision lies in the cell
    `local`; then the same two by weight, each day weighing its cell's figure of `table` (the parent's day, as the
    reward weighs both sides; an untraced day 1). Spec 20.3 judges by weight: a day in a cell the individual never
    visits weighs 0 and cannot cost it anything."""
    differ = inside = 0
    differ_weight = inside_weight = 0.0
    for a, b in zip(mine, theirs):
        for r, q in zip(a["records"], b["records"]):
            if r["decision"] != q["decision"]:
                w = 1.0 if q.get("cell") is None else float(table[q["cell"]])
                here = _inside(q, local)
                differ += 1
                inside += here
                differ_weight += w
                inside_weight += w * here
    return differ, inside, differ_weight, inside_weight


def _merely_defers(runs) -> bool:
    """Whether a policy deferred at every decision it scored, having scored at least one."""
    scored = sum(s for *_, (s, _) in runs)
    return scored > 0 and scored == sum(d for *_, (_, d) in runs)


def _right_days(lives, envs) -> list:
    """[[the days (0-based) the life acted and was right]] of each life on its variant (practice.reward's right act)."""
    return [[i for i, r in enumerate(life["records"]) if practice.reward([r], env, "V1")["acts_right"]]
            for life, env in zip(lives, envs)]


def _deferral(mine, right=None) -> dict:
    """{"defers", "decisions", "given_up"} of the lives `mine` against the parent's right days on the same variants
    (`right`, _right_days; None: none known): its deferrals, its decisions, and the deferrals on a day its parent acted
    right."""
    defers = decisions = given_up = 0
    for i, life in enumerate(mine):
        records, days = life["records"], right[i] if right else ()
        defers += sum(r["decision"] == "defer" for r in records)
        decisions += len(records)
        given_up += sum(1 for i in days if i < len(records) and records[i]["decision"] == "defer")
    return {"defers": defers, "decisions": decisions, "given_up": given_up}


def _mean(values) -> float:
    return sum(values) / len(values) if values else 0.0


def _step(state, seed):
    """The next proposal from the incumbent (module doc), and the state's cursor moved."""
    k = state["steps"]
    p = list(state["parameters"])
    if k % RANDOM_EVERY == RANDOM_EVERY - 1:
        rng = np.random.default_rng([int(seed), int(k)])
        for i in SEARCH_ORDER:
            p[i] += float(rng.normal(0.0, state["step"] / 2))
    else:
        i = SEARCH_ORDER[state["cursor"] % len(SEARCH_ORDER)]
        p[i] += state["step"] * state["sign"]
        if state["sign"] > 0:
            state["sign"] = -1
        else:
            state["sign"] = 1
            state["cursor"] += 1
            if state["cursor"] % len(SEARCH_ORDER) == 0:
                if not state["gained"]:
                    state["step"] = max(SEARCH_MIN_STEP, state["step"] / 2)
                state["gained"] = False
    bound = policy.PARAMETER_BOUND
    return policy.check([min(bound, max(-bound, v)) for v in p])


# ---- reading the gap --------------------------------------------------------------------------------------------------

def _failing_states(conn, gap):
    """The feature vectors of the gap's traces with a `wrong` scope outcome, or for an evidence gap (spec 19.6: its
    cause a cell, estimate.CELLS) a scope labelled `suspect`, newest first (at most 64)."""
    cells = tuple(estimate.CELLS)
    rows = conn.execute(
        "SELECT t.features FROM learning_refs r JOIN learning_traces t ON t.id = r.ref JOIN learning_gaps g ON "
        "g.id = r.gap_id WHERE r.gap_id=? AND r.kind='trace' AND EXISTS (SELECT 1 FROM learning_trace_scopes s "
        "WHERE s.trace_id = t.id AND (s.outcome='wrong' OR (s.label='suspect' AND g.cause IN "
        f"({','.join('?' * len(cells))})))) ORDER BY t.issued_at DESC, t.id LIMIT 64", (gap, *cells)).fetchall()
    out = []
    for (text,) in rows:
        values = json.loads(text)
        if len(values) == features.SIZE:
            out.append(values)
    return out


def _parent(conn):
    """(the active candidate's id, its numbers), or (None, None) when none is active or it cannot be used (then
    learned-v1 decides by rules-v1, and so does the parent)."""
    active = record.active(conn)
    if active is None:
        return None, None
    try:
        return active, seam.candidate_policy(conn, active)
    except seam.Damaged:
        return None, None


def _seeds(seed, odd) -> object:
    base = int(seed) * SEED_SPACE
    return (2 * (base + i) + int(odd) for i in range(SEED_SPACE))


def _signature(conn, gap, signature, generic) -> dict:
    """The search's practice signature (practice.signature): `signature` with the gap's stratum and the recorded
    feature vectors of its failing traces when it has none, and the individual's recorded patterns refused."""
    row = conn.execute("SELECT stratum FROM learning_gaps WHERE id=?", (gap,)).fetchone()
    if row is None:
        raise ValueError(f"no gap {gap}")
    raw = dict(signature or {})
    if not generic:
        raw.setdefault("stratum", row[0])
        if not raw.get("states"):
            raw["states"] = _failing_states(conn, gap)
    raw["patterns"] = set(raw.get("patterns") or ()) | practice.recorded_patterns(conn)
    return practice.signature(raw)


class Interrupted(Exception):
    """A stage's `stop()` seen between two variants (spec v1 L3): `decisions` the simulated decisions lived before."""

    def __init__(self, decisions):
        super().__init__(int(decisions))
        self.decisions = int(decisions)


def pool_lives(conn, gap, signature, seed, parent, *, n_train=TRAIN_VARIANTS, horizon=None, stop=None) -> dict:
    """The parent's pool lives (spec 20.2, 20.4): the POOL x n_train training-pool variants a search of `gap` from
    `seed` draws (the even seeds), each lived by `parent` (None: rules-v1) with the readings-only tail and its final
    settlement. They give the night its weights, its fidelity check and the early states of nearest-state seeding
    (practice.life_state), in place of the probes. Writes nothing. {"seeds", "digests", "lives": [the records of each
    life], "states": [each variant's early state or None], "decisions", "cpu_seconds", "n_train", "horizon"}.
    `stop()`, asked before each variant is lived, raises Interrupted when true (spec v1 L3)."""
    started = time.process_time()
    sig = _signature(conn, gap, signature, False)
    envs, seeds = practice.variants(sig, _seeds(seed, False), POOL * n_train, horizon=horizon)
    lives = []
    for env in envs:
        if stop is not None and stop():
            raise Interrupted(sum(len(life) for life in lives))
        lives.append(practice.run(env, parent, tail=True)["records"])
    return {"seeds": seeds, "digests": [e["digest"] for e in envs], "lives": lives, "n_train": n_train,
            "horizon": horizon,
            "states": [practice.life_state(env, life) for env, life in zip(envs, lives)],
            "decisions": sum(len(life) for life in lives), "cpu_seconds": time.process_time() - started}


def _sets(sig, seed, n_train, n_test, horizon, generic, room, pool=None):
    """The training and test sets: seeds even and odd by construction, digests and patterns refused once used (so the
    two are disjoint by digest too), each chosen by nearest-state seeding when the signature holds recorded states
    and `room` (the budget left after the test's reserve and the three starts) covers the probes. With the parent's
    `pool` lives (pool_lives(); spec 20.2) the training set is chosen among the pool's variants by the lives' early
    states (no probe; the lives' decisions are what the sets spent) and the test set is the first n_test sound
    variants of the odd seeds. Returns (train, test, decisions spent on probes or pool lives, seeded)."""
    used = set()
    even, odd = _seeds(seed, False), _seeds(seed, True)
    states = sig["states"] if not generic else ()
    if pool is not None:
        if (pool["n_train"], pool["horizon"]) != (n_train, horizon):
            raise ValueError("the pool lives were drawn for another training set's size or horizon")
        envs = [practice.environment(sig, s, horizon=horizon) for s in pool["seeds"]]
        if [e["digest"] for e in envs] != pool["digests"]:
            raise ValueError("the pool's variants are not the ones its lives lived")
        used.update(x for e in envs for x in (e["digest"], e["pattern"]))
        seeded = bool(states)
        train, train_seeds = (practice.nearest(envs, pool["seeds"], n_train, states, early=pool["states"])
                              if seeded else (envs[:n_train], pool["seeds"][:n_train]))
        test, test_seeds = practice.variants(sig, odd, n_test, horizon=horizon, used=used)
        return (train, train_seeds), (test, test_seeds), pool["decisions"], seeded
    pool = POOL if states else 1
    train, train_seeds = practice.variants(sig, even, pool * n_train, generic=generic, horizon=horizon, used=used)
    test, test_seeds = practice.variants(sig, odd, pool * n_test, generic=generic, horizon=horizon, used=used)
    probes = sum(practice.probe_day(e) for e in train + test) if states else 0
    if states and probes <= room:
        train, train_seeds = practice.nearest(train, train_seeds, n_train, states)
        test, test_seeds = practice.nearest(test, test_seeds, n_test, states)
        return (train, train_seeds), (test, test_seeds), probes, True
    return (train[:n_train], train_seeds[:n_train]), (test[:n_test], test_seeds[:n_test]), 0, False


# ---- the search -------------------------------------------------------------------------------------------------------

def search(conn, gap, budget, seed, *, signature=None, now=None, n_train=TRAIN_VARIANTS, n_test=TEST_VARIANTS,
           evaluations=SEARCH_EVALUATIONS, horizon=None, generic=False, slice_budget=None, resume=None,
           pool=None) -> dict:
    """The plain search for `gap` (module doc) within `budget` simulated decisions, its test's reserve included, from
    `seed`, in at most `evaluations` evaluations. `signature`: the
    gap's signature (practice.signature; from learning/estimate.py once it lands); without one, the gap's stratum and
    the recorded feature vectors of its failing traces. `generic`: the ablation arm (no signature, no recorded
    state). `slice_budget`: at most this many decisions in this call; then `resume` with the returned "state"
    continues it. `pool`: the parent's pool lives (pool_lives(), spec 20.2), whose decisions the search counts as spent
    and whose early states replace the probes. A signature with `weights` (spec 20.2) scores every evaluation, and
    the test, by that table, and the test judges locality (spec 20.3) against the gap's cell (local_of). Writes the
    experiment (planned with its prediction, then running) on the first call and, when the search ends, its result
    and the candidate (`proposed`) when one beats the parent. Returns the result with "done"."""
    now = time.time() if now is None else now
    if resume is None:
        state = _begin(conn, gap, budget, seed, signature, now, n_train, n_test, horizon, generic, evaluations, pool)
    else:
        state = json.loads(json.dumps(resume))
    train = [practice.environment(state["signature"], s, generic=state["generic"], horizon=state["horizon"])
             for s in state["train"]["seeds"]]
    if [e["digest"] for e in train] != state["train"]["digests"]:
        raise ValueError("the training variants are not the ones the search drew")
    cost = _cost(train)
    spent_here = 0
    search_budget = state["budget"] - state["reserve"]
    allowance = search_budget if slice_budget is None else min(search_budget, state["spent"] + slice_budget)
    started = time.process_time()
    while not state["done"]:
        if state["evaluations"] >= state["most"] or state["spent"] + cost > search_budget:
            state["done"] = True                # no evaluation left, or the budget cannot hold another
            break
        if state["spent"] + cost > allowance:
            break
        if state["starts"]:
            label, params = state["starts"].pop(0)
            proposal = None if params is None else tuple(params)
        else:
            label, proposal = None, _step(state, state["seed"])
            state["steps"] += 1
        runs, lives = _episodes(train, proposal, state["costs"], state.get("weights"), state.get("frames"))
        state["spent"] += cost
        spent_here += cost
        state["evaluations"] += 1
        score = _mean([u for u, *_ in runs])
        if label == "parent":
            state["parent_utility"] = score
            state["parent_right"] = _right_days(lives, train)       # reported only (spec v1 L2)
            state["parent_deferral"] = _deferral(lives)
            if proposal is None:            # rules-v1 itself: RULES_LIKE stands for it among the starts
                continue
            label = "learned-v1"
        if state["utility"] is None or score > state["utility"] + 1e-12:
            state["utility"], state["parameters"] = score, list(proposal)
            state["start"] = label or state["start"]
            state["deferred"] = _merely_defers(runs)
            state["deferral"] = _deferral(lives, state.get("parent_right"))
            state["gained"] = True
    state["cpu_seconds"] += time.process_time() - started
    if state["done"]:
        _finish(conn, state, now)
    return {"done": state["done"], "spent": state["spent"], "spent_here": spent_here, "reserve": state["reserve"],
            "state": state,
            "candidate": state.get("candidate"), "experiment": state["experiment"],
            "utility": state["utility"], "parent_utility": state["parent_utility"],
            "gain": None if state["utility"] is None or state["parent_utility"] is None
            else state["utility"] - state["parent_utility"],
            "parameters": state["parameters"], "start": state["start"],
            "label": "defer_everything" if state["deferred"] else None}


def least(conn, gap, *, n_train=TRAIN_VARIANTS, n_test=TEST_VARIANTS, horizon=None) -> int:
    """The most a search's test reserve and its first evaluation can take, before its sets are drawn (the bound
    _begin's room uses: every variant at its longest): what a night must still hold after the pool lives and the
    explanations' experiments for its search to evaluate once (RECURSIVE R4-B third)."""
    kept = kept_sets(conn, gap, config.load(conn).config.cost_vector)
    top = practice.MAX_HORIZON if horizon is None else horizon
    return _test_cost({"seeds": (), "kept": kept}) + (2 * n_test + n_train) * top


def _begin(conn, gap, budget, seed, signature, now, n_train, n_test, horizon, generic, evaluations, pool=None):
    if isinstance(budget, bool) or not isinstance(budget, int) or budget < 1:
        raise ValueError("a search's budget is a whole number of simulated decisions from 1")
    sig = _signature(conn, gap, signature, generic)
    costs = sig["cost_vector"] or config.load(conn).config.cost_vector
    kept = kept_sets(conn, gap, costs)
    top = practice.MAX_HORIZON if horizon is None else horizon
    room = budget - _test_cost({"seeds": (), "kept": kept}) - 2 * n_test * top - 3 * n_train * top
    (train, train_seeds), (test, test_seeds), probes, seeded = _sets(sig, seed, n_train, n_test, horizon, generic,
                                                                     room, None if generic else pool)
    table = None if generic or sig["weights"] is None else [round(v, 6) for v in sig["weights"]]
    if {e["digest"] for e in train} & {e["digest"] for e in test}:
        raise ValueError("the training and test variants share a digest")
    parent_id, parent = _parent(conn)
    part = {} if generic else practice.generator_part(sig)
    design = {"seed": int(seed), "variants": [e["digest"] for e in train], "worlds": len(train),
              "generic": bool(generic), "cost_vector": costs.lower(), "seeded": bool(seeded),
              "states": len(sig["states"]) if seeded else 0, "prediction": {"gain": KEEP_MIN_GAIN}} | part
    if horizon is not None:
        design["horizon"] = horizon
    if table is not None:
        design["weights"] = table
    experiment = record.add_experiment(conn, gap, kind="search", execution="search", design=design,
                                       verifier="verify-v1", budget={"decisions": budget}, now=now)
    record.start_experiment(conn, experiment, now)
    starts_ = starts(parent, generic=generic)
    frames = None               # the parent's cells on each training variant, day by day: both sides weigh by them
    if table is not None:
        lived = {} if pool is None else dict(zip(pool["digests"], pool["lives"]))
        frames = []
        for env in train:
            life = lived.get(env["digest"])
            if life is None:                    # no pool life of it: the parent lives it now, counted as spent
                life = practice.run(env, parent)["records"]
                probes += len(life)
            frames.append(frame(life))
    reserve = _test_cost({"seeds": test_seeds, "signature": part, "generic": bool(generic), "horizon": horizon,
                          "kept": kept})
    return {"gap": gap, "seed": int(seed), "budget": budget, "costs": costs, "generic": bool(generic),
            "horizon": horizon, "signature": part, "seeded": seeded, "experiment": experiment,
            "reserve": reserve, "kept": kept, "most": int(evaluations), "weights": table, "frames": frames,
            "local": None if table is None else local_of(conn, gap),
            "parent_id": parent_id, "parent": None if parent is None else list(parent),
            "train": {"seeds": train_seeds, "digests": [e["digest"] for e in train]},
            "test": {"seeds": test_seeds, "digests": [e["digest"] for e in test]},
            "starts": starts_, "spent": probes, "evaluations": 0, "cpu_seconds": 0.0, "wall_started": time.time(),
            "steps": 0, "cursor": 0, "sign": 1, "step": SEARCH_STEP, "gained": False,
            "utility": None, "parameters": None, "start": None, "deferred": False, "parent_utility": None,
            "done": False}


def _divergence(params, parent):
    base = RULES_LIKE if parent is None else parent
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(params, base)))


def _reported(mine, parent) -> dict | None:
    """What a record carries under "defer" (module doc) from _deferral's counts of the candidate and of its parent."""
    if not mine or not parent or not mine["decisions"] or not parent["decisions"]:
        return None
    return {"share": round(mine["defers"] / mine["decisions"], 6),
            "baseline": round(parent["defers"] / parent["decisions"], 6), "act": mine["given_up"]}


def _finish(conn, state, now):
    """The search's result and, when its best beats the parent, the candidate (`proposed`)."""
    gain = None if state["utility"] is None or state["parent_utility"] is None \
        else state["utility"] - state["parent_utility"]
    result = {"n": len(state["train"]["seeds"]), "steps": state["evaluations"]}
    if state["utility"] is not None:
        result |= {"utility": round(state["utility"], 6), "control": state["start"]}
    if gain is not None:
        result["gain"] = round(gain, 6)
    if state["deferred"]:
        result["arm"] = "defer_everything"
    deferral = _reported(state.get("deferral"), state.get("parent_deferral"))
    if deferral is not None:
        result["defer"] = deferral
    cost = {"decisions": state["spent"], "updates": 0, "cpu_seconds": round(state["cpu_seconds"], 3),
            "wall_seconds": round(max(0.0, time.time() - state["wall_started"]), 3)}
    better = gain is not None and gain > 0 and (state["parent"] is None or
                                                 policy.digest(state["parameters"]) != policy.digest(state["parent"]))
    word = "no_difference" if not better else ("as_predicted" if gain >= KEEP_MIN_GAIN else "not_as_predicted")
    record.finish_experiment(conn, state["experiment"], cost=cost, result=result, result_word=word, now=now)
    if better:
        training = {"utility": round(state["utility"], 6), "gain": round(gain, 6), "steps": state["evaluations"],
                    "decisions": state["spent"], "n": len(state["train"]["seeds"]), "control": state["start"]}
        if state["deferred"]:
            training["arm"] = "defer_everything"
        if deferral is not None:
            training["defer"] = deferral
        state["candidate"] = record.propose(conn, state["gap"], destination="procedural",
                                            payload=seam.payload(state["parameters"]), now=now,
                                            parent_id=state["parent_id"])
        state["training"] = training
        state["divergence"] = _divergence(state["parameters"], state["parent"])


# ---- the fresh-process test -------------------------------------------------------------------------------------------

PACKAGE_PARENT = Path(__file__).resolve().parents[2]       # the directory holding this copy of `neuroscifi`
# The child's path: this copy's directory just before the first site-packages entry (never at position 0, never
# after an installed copy), and `neuroscifi` imported from under it or the child refuses to run.
_PLACE = ("import os, sys; root = os.path.realpath(sys.argv.pop(1)); "
          "at = next((i for i, p in enumerate(sys.path) if os.path.basename(p) in ('site-packages', "
          "'dist-packages')), len(sys.path)); sys.path.insert(max(1, at), root); import neuroscifi; "
          "os.path.realpath(neuroscifi.__file__).startswith(root + os.sep) or sys.exit('the test runs only this "
          "copy of neuroscifi'); ")
# The child's first act, on Linux: the parent-death signal (prctl PR_SET_PDEATHSIG = 1, SIGKILL = 9), so a parent
# that dies alone leaves no orphan; then, the parent being the pid it was handed (LEARNING_PARENT), or it ends at once
# (the parent died before the call). The child does it itself: no preexec_fn, unsafe in a parent with threads.
_GUARD = ("import os, sys; p = os.environ.get('LEARNING_PARENT'); "
          "sys.platform.startswith('linux') and p and __import__('ctypes').CDLL(None).prctl(1, 9); "
          "p and os.getppid() != int(p) and os._exit(1); ")
_BOOT = _GUARD + _PLACE + "import runpy; runpy.run_module('neuroscifi.learning.candidate', run_name='__main__', alter_sys=True)"
_SET_KEYS = {"seeds", "signature", "generic", "horizon"}
_PAYLOAD_KEYS = {"candidate", "parent", "costs", "sets"}
_MATCHED_KEYS = _PAYLOAD_KEYS | {"weights", "local"}       # spec 20.2, 20.3: a night at practice `own`
_MAX_PAYLOAD = 1 << 20


def test_set(state) -> dict:
    """The spec of a finished search's test: its test set, the training digests it must not meet, and the kept sets
    are added by trial()."""
    return {"seeds": state["test"]["seeds"], "digests": state["test"]["digests"], "signature": state["signature"],
            "generic": state["generic"], "horizon": state["horizon"], "costs": state["costs"],
            "train": state["train"]["digests"], "kept": [], "weights": state.get("weights"),
            "local": state.get("local")}


def payload(params, parent, spec) -> dict:
    """What the fresh process is handed: numbers, the cost vector's name, and each set's seeds with what shapes its
    variants. Nothing else. With a weights table (spec 20.2: a night at practice `own`) two keys more, and only then:
    "weights", the table's CELLS_N numbers, and "local", the gap's cell (local_of: a cell word of estimate.CELLS or a
    stratum); the child then scores by the table and returns, per set, "differ" and "local" (counts) and
    "differ_weight" and "local_weight" (the same by weight: numbers) (_locality)."""
    sets = [spec] + list(spec.get("kept") or ())
    out = {"candidate": list(policy.check(params)), "parent": None if parent is None else list(policy.check(parent)),
           "costs": spec["costs"],
           "sets": [{"seeds": [int(s) for s in one["seeds"]], "signature": dict(one["signature"]),
                     "generic": bool(one["generic"]), "horizon": one["horizon"]} for one in sets]}
    if spec.get("weights") is not None:
        out |= {"weights": [float(v) for v in spec["weights"]], "local": spec["local"]}
    return out


def _end(child):
    """End the child: a launcher's handle by its own end() (it may have no pid), else kill the child's process group
    (its own session) and reap it."""
    import signal

    end = getattr(child, "end", None)
    if end is not None:
        end()
        return
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except OSError:
        pass
    child.communicate()


def test(params, parent, spec, *, timeout=TEST_TIMEOUT, stop=None, started=None) -> dict:
    """The candidate `params` against `parent` (None: rules-v1) on the unseen test set of `spec` and its kept sets, in
    a fresh process (module doc) started in its own process group, which is killed when `timeout` seconds pass, when
    `stop()` (asked every STOP_POLL seconds) is true, or when this call ends any other way; on Linux the child also
    dies with its parent (_GUARD, its own first act). `started()` is called once the child runs. Returns {"sets":
    [{"candidate": [utility per variant], "parent": [...], "candidate_interruptions", "parent_interruptions",
    "decisions", "candidate_defers", "parent_defers", "given_up" (the deferral counts, module doc)}], "failed": None or
    a fixed word (overlap, start, timeout, stopped, child, digests)}.

    The launch seam: with LAUNCHER set, the child is started by LAUNCHER(argv, env=env, cwd=folder, stdin=text,
    timeout=seconds) instead of subprocess.Popen, handed exactly what the product's own launch uses: the argv
    ([python, "-I", "-c", _BOOT, package parent, "--test"]), the environment (PATH, LANG, LC_ALL, TZ, HOME, TMPDIR,
    LEARNING_PARENT: this process's pid), the scratch folder as working directory, the payload's JSON text for stdin
    and the seconds this test may run. It raises OSError when it cannot start one (read as `start`), else returns a
    handle with
      communicate(input=None, timeout=None) -> (stdout, stderr): waits at most `timeout` seconds; raises
          subprocess.TimeoutExpired while the process runs; once it has exited, its whole stdout as text (stderr may
          be None) and `returncode` set. `input` is the stdin handed at the start, or None; it may be ignored.
      returncode: None while the process runs, then its exit code (0: the child's JSON is on stdout).
      end(): end the process now and wait for it; never raises. No pid is needed: os.killpg is never called.
    The product keeps the clock and the stop signal either way: it asks communicate every STOP_POLL seconds and calls
    end() at `timeout`, at stop() and when this call ends any other way, so a launcher's test that is ended reads
    `timeout` or `stopped` exactly as the product's own does; a launcher may bound its process by `timeout` too, and
    one that runs it elsewhere ends it there on end(). The scratch folder is removed by path afterwards (_remove)."""
    _sweep()
    if set(spec.get("digests") or ()) & set(spec.get("train") or ()):
        return {"sets": [], "failed": "overlap"}
    body = json.dumps(payload(params, parent, spec), separators=(",", ":"))
    fresh = tempfile.mkdtemp(prefix="learning-scratch-")
    try:
        env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "TZ": "UTC", "HOME": fresh,
               "TMPDIR": fresh, "LEARNING_PARENT": str(os.getpid())}
        argv = [sys.executable, "-I", "-c", _BOOT, str(PACKAGE_PARENT), "--test"]
        try:
            if LAUNCHER is None:
                child = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         env=env, cwd=fresh, text=True, start_new_session=True)
            else:
                child = LAUNCHER(argv, env=env, cwd=fresh, stdin=body, timeout=timeout)
        except OSError:
            return {"sets": [], "failed": "start"}
        deadline, given, stdout = time.monotonic() + timeout, body, None
        try:
            if started is not None:
                started()
            while stdout is None:
                try:
                    stdout, _ = child.communicate(given, timeout=max(0.0, min(STOP_POLL,
                                                                               deadline - time.monotonic())))
                except subprocess.TimeoutExpired:
                    given = None
                    if time.monotonic() >= deadline:
                        return {"sets": [], "failed": "timeout"}
                    if stop is not None and stop():
                        return {"sets": [], "failed": "stopped"}
        finally:
            if child.returncode is None:
                _end(child)
    finally:
        _remove(fresh)
    try:
        out = json.loads(stdout) if child.returncode == 0 else None
    except ValueError:
        out = None
    if not isinstance(out, dict) or not isinstance(out.get("sets"), list):
        return {"sets": [], "failed": "child"}
    if [s.get("digests") for s in out["sets"][:1]] != [list(spec.get("digests") or [])]:
        return {"sets": [], "failed": "digests"}
    return {"sets": out["sets"], "failed": None}


def _sweep(now=None) -> int:
    """Remove this user's `learning-scratch-*` directories older than TEST_TIMEOUT in the temporary directory (left
    by a test whose process was killed before it could clean). Returns how many went."""
    now = time.time() if now is None else now
    root, gone = Path(tempfile.gettempdir()), 0
    try:
        entries = list(root.iterdir())
    except OSError:
        return 0
    for path in entries:
        if not path.name.startswith("learning-scratch-"):
            continue
        try:
            info = path.lstat()
        except OSError:
            continue
        if (path.is_symlink() or not path.is_dir() or info.st_uid != os.getuid()
                or now - info.st_mtime <= TEST_TIMEOUT):
            continue
        _remove(path)
        gone += not path.exists()
    return gone


def _remove(path) -> None:
    """Remove the folder `path` and what is in it, by path (os.listdir, os.unlink, os.rmdir; a link is removed, never
    followed), leaving what cannot be removed. Not shutil.rmtree: it lists folders through file descriptors, which a
    fenced process may be refused (and rmtree's ignore_errors would then keep the whole folder without a word)."""
    try:
        names = os.listdir(path)
    except OSError:
        names = []
    for name in names:
        inner = os.path.join(path, name)
        if os.path.isdir(inner) and not os.path.islink(inner):
            _remove(inner)
        else:
            with contextlib.suppress(OSError):
                os.unlink(inner)
    with contextlib.suppress(OSError):
        os.rmdir(path)


def _child(raw: str) -> dict:
    """The fresh process's work: the payload's sets, candidate and parent on each variant."""
    data = json.loads(raw)
    if not isinstance(data, dict) or set(data) not in (_PAYLOAD_KEYS, _MATCHED_KEYS):
        raise ValueError("the test is handed numbers and seeds only")
    candidate = policy.check(data["candidate"])
    parent = None if data["parent"] is None else policy.check(data["parent"])
    costs = data["costs"]
    if costs not in config.COST_VECTORS:
        raise ValueError("unknown cost vector")
    table, local = None, None
    if "weights" in data:
        table = practice.signature({"weights": data["weights"]})["weights"]
        local = data["local"]
        if local not in estimate.CELLS and local not in record.STRATA:
            raise ValueError("the gap's cell is a cell word or a stratum")
    out = []
    for one in data["sets"]:
        if not isinstance(one, dict) or set(one) != _SET_KEYS:
            raise ValueError("a test set is its seeds and what shapes its variants")
        envs = [practice.environment(one["signature"], int(s), generic=bool(one["generic"]), horizon=one["horizon"])
                for s in one["seeds"]]
        lives = [practice.run(env, candidate) for env in envs], [practice.run(env, parent) for env in envs]
        frames = None if table is None else [frame(life["records"]) for life in lives[1]]     # the parent's cells
        mine, theirs = (_scores(envs, side, costs, table, frames) for side in lives)
        deferral = _deferral(lives[0], _right_days(lives[1], envs))       # reported only (spec v1 L2)
        item = {"candidate": [u for u, *_ in mine], "parent": [u for u, *_ in theirs],
                "candidate_interruptions": sum(i for _, i, *_ in mine),
                "parent_interruptions": sum(i for _, i, *_ in theirs),
                "decisions": sum(d for *_, d, _ in mine), "digests": [e["digest"] for e in envs],
                "candidate_defers": deferral["defers"], "parent_defers": _deferral(lives[1])["defers"],
                "given_up": deferral["given_up"]}
        if local is not None:
            item["differ"], item["local"], item["differ_weight"], item["local_weight"] = _locality(*lives, local, table)
        out.append(item)
    return {"sets": out}


# ---- the keep rule ----------------------------------------------------------------------------------------------------

def t_quantile(p, df) -> float:
    """Student's t quantile (Cornish-Fisher expansion about the normal; within 1e-3 from 3 degrees of freedom)."""
    z = statistics.NormalDist().inv_cdf(p)
    v = float(df)
    return (z + (z ** 3 + z) / (4 * v) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * v ** 2)
            + (3 * z ** 7 + 19 * z ** 5 + 17 * z ** 3 - 15 * z) / (384 * v ** 3))


def _paired(one):
    diffs = [c - p for c, p in zip(one["candidate"], one["parent"])]
    n = len(diffs)
    mean = _mean(diffs)
    if n < 2:
        return mean, -math.inf, n
    sd = statistics.stdev(diffs)
    return mean, mean - t_quantile(KEEP_CONFIDENCE, n - 1) * sd / math.sqrt(n), n


def keep(result) -> dict:
    """The one rule (module doc). Returns {"word": eligible | rejected | abstained, "words": what the owner reads,
    "observation": None or a word of REJECTION_OBSERVATIONS, "gain", "gain_low", "n", "retention": [the mean change
    on each kept set], "interruptions": the candidate's per decision, "bound": its bound}."""
    sets = result.get("sets") or []
    if result.get("failed") or not sets or not sets[0]["candidate"]:
        return {"word": "abstained", "words": WORDS["abstained"], "observation": "test_completes", "gain": None,
                "gain_low": None, "n": 0, "retention": [], "interruptions": None, "bound": None, "local": None}
    gain, low, n = _paired(sets[0])
    retention = [_mean([c - p for c, p in zip(s["candidate"], s["parent"])]) for s in sets[1:]]
    decisions = sum(s["decisions"] for s in sets) or 1
    mine = sum(s["candidate_interruptions"] for s in sets) / decisions
    bound = max(sum(s["parent_interruptions"] for s in sets) / decisions, KEEP_INTERRUPTION_RATE)
    differ = sets[0].get("differ") or 0
    by_weight = (sets[0].get("local_weight", 0.0), sets[0].get("differ_weight", 0.0))
    if differ and (by_weight[1] <= 0 or by_weight[0] < LOCAL_SHARE * by_weight[1]):
        observation = "not_local"               # spec 20.3: by weight, its changes lie outside its gap's cell, or
                                                # only where the individual never is (it changes nothing it meets)
    elif mine > bound + 1e-12:
        observation = "fewer_interruptions"
    elif any(loss < -KEEP_RETENTION_TOLERANCE for loss in retention):
        observation = "earlier_sets_kept"
    elif gain <= 0:
        observation = "new_outcomes"
    elif gain < KEEP_MIN_GAIN:
        observation = "larger_gain"
    elif not low > 0:
        observation = "more_variants"
    else:
        observation = None
    word = "eligible" if observation is None else "rejected"
    return {"word": word, "words": WORDS[word], "observation": observation, "gain": gain, "gain_low": low, "n": n,
            "retention": retention, "interruptions": mine, "bound": bound,
            "local": None if "differ" not in sets[0] else [sets[0]["local"], differ, round(by_weight[0], 6),
                                                           round(by_weight[1], 6)]}


# ---- the trial: test and keep, written ----------------------------------------------------------------------------------

def kept_sets(conn, gap, costs) -> list:
    """The test sets of earlier gaps whose candidate passed its own practice test, newest first (at most
    KEEP_RETENTION_SETS, the first RETENTION_VARIANTS seeds of each), as specs of test()."""
    out = []
    for (text,) in conn.execute(
            "SELECT e.design FROM learning_experiments e WHERE e.kind='test' AND e.gap_id != ? AND e.state='done' "
            "AND e.design IS NOT NULL AND EXISTS (SELECT 1 FROM learning_candidates c WHERE c.gap_id = e.gap_id "
            "AND c.rule_word='eligible') ORDER BY e.created_at DESC, e.id LIMIT ?", (gap, KEEP_RETENTION_SETS)):
        design = json.loads(text)
        part = {k: design[k] for k in practice.GENERATOR_KEYS if k in design}
        out.append({"seeds": design["seed"][:RETENTION_VARIANTS], "signature": part,
                    "generic": bool(design.get("generic")),
                    "horizon": design.get("horizon"), "costs": costs})
    return out


def trial(conn, found, *, now=None, timeout=TEST_TIMEOUT, stop=None, then=None, rate=None) -> dict:
    """Test a finished search's candidate (search()'s result with a candidate) in a fresh process and keep it or not:
    the test's experiment row (its prediction written before it runs: the training gain) `planned`, moved to
    `running` once the child runs; then, in ONE write transaction after the child, the experiment finished with its
    cost and figures (and the rule's observation), the candidate judged `eligible`, `rejected` or `abstained`, and
    `then(kept)` when given (the caller's own writes: the gap's state, the spending). A crash leaves the experiment
    `planned` (no child ran) or `running` (a child ran; its result was never written), never half judged. A test
    that ran out its own TEST_TIMEOUT did not complete: `abstained`, charged the reserve it could have spent. A test
    INTERRUPTED from outside (`stop()`, or a `timeout` the caller set below TEST_TIMEOUT: its lease or its night's
    seconds) saw nothing: its experiment `stopped` with the word `interrupted`, charged the elapsed share of the
    reserve at `rate` seconds per simulated decision (an estimate; the whole reserve without a rate), and the
    candidate left `proposed`, to be tested on the same variants again ("word" None, "interrupted" True). The test
    spends the search's reserve, recorded as its experiment's cost. Returns keep()'s result with "experiment",
    "decisions" (the test's), "spent" (the night's: search, probes and test), "interrupted" and "then" (what then
    returned)."""
    now = time.time() if now is None else now
    state = found["state"]
    if not found["done"] or state.get("candidate") is None:
        raise ValueError("only a finished search's candidate is tested")
    spec = test_set(state)
    spec["kept"] = state["kept"]                # fixed when the search began: its cost is the reserve
    design = {"seed": spec["seeds"], "variants": list(spec["digests"]), "worlds": len(spec["seeds"]),
              "generic": spec["generic"], "cost_vector": spec["costs"].lower(),
              "prediction": {"gain": round(state["training"]["gain"], 6)}} | spec["signature"]
    if spec["horizon"] is not None:
        design["horizon"] = spec["horizon"]
    if spec["weights"] is not None:
        design["weights"] = list(spec["weights"])
    experiment = record.add_experiment(conn, state["gap"], kind="test", execution="search", design=design,
                                       verifier="verify-v1", budget={"decisions": state["reserve"]}, now=now)
    before, wall = os.times(), time.time()
    result = test(state["parameters"], state["parent"], spec, timeout=timeout, stop=stop,
                  started=lambda: record.start_experiment(conn, experiment, now))
    after = os.times()          # the fresh process's CPU time with this process's own
    cpu = sum(after[i] - before[i] for i in range(4))
    kept = keep(result)
    figures = {"n": kept["n"]}
    for key in ("gain", "gain_low"):
        if kept[key] is not None and math.isfinite(kept[key]):
            figures[key] = round(kept[key], 6)
    if kept["retention"]:
        figures["retention"] = [round(v, 6) for v in kept["retention"]]
    if kept["interruptions"] is not None:
        figures["interruptions"] = round(kept["interruptions"], 6)
    if kept["local"] is not None:               # spec 20.3: [differing decisions in the gap's cell, all differing,
                                                # the same two by weight]
        figures["local"] = list(kept["local"])
    first = result["sets"][0] if result["sets"] else {}
    if "given_up" in first:                     # reported only (spec v1 L2): keep() above read none of it
        deferral = _reported({"defers": first["candidate_defers"], "decisions": first["decisions"],
                              "given_up": first["given_up"]},
                             {"defers": first["parent_defers"], "decisions": first["decisions"]})
        if deferral is not None:
            figures["defer"] = deferral
    decisions = 2 * sum(s["decisions"] for s in result["sets"])
    interrupted = result["failed"] == "stopped" or (result["failed"] == "timeout" and timeout < TEST_TIMEOUT)
    elapsed = time.time() - wall
    if interrupted:             # reports nothing: the elapsed share of the reserve at `rate`, an estimate
        decisions = state["reserve"] if not rate else min(state["reserve"], int(elapsed / rate))
    elif result["failed"] == "timeout":
        decisions = state["reserve"]            # ran out its own cap and reported nothing: what it could spend
    reconsider = None if kept["observation"] is None else {"observation": kept["observation"]} | {
        k: v for k, v in figures.items() if k in ("gain", "gain_low", "n")}
    out = kept | {"experiment": experiment, "decisions": decisions, "spent": state["spent"] + decisions,
                  "interrupted": interrupted}
    with (contextlib.nullcontext() if conn.in_transaction else store.write(conn)):
        if conn.execute("SELECT state FROM learning_experiments WHERE id=?", (experiment,)).fetchone()[0] == "planned":
            record.start_experiment(conn, experiment, now)      # the child could not start
        if interrupted:         # nothing was seen: the candidate stays unjudged, to be tested on these variants again
            record.finish_experiment(conn, experiment, cost={"decisions": decisions, "updates": 0,
                                                             "cpu_seconds": round(cpu, 3),
                                                             "wall_seconds": round(elapsed, 3)},
                                     result={"stopped": "interrupted"}, result_word="not_run", now=now, stopped=True)
            out |= {"word": None, "observation": None}
            out["then"] = None if then is None else then(out)
            return out
        record.finish_experiment(conn, experiment, cost={"decisions": decisions, "updates": 0,
                                                         "cpu_seconds": round(cpu, 3),
                                                         "wall_seconds": round(time.time() - wall, 3)},
                                 result=figures | ({} if kept["observation"] is None
                                                   else {"observation": kept["observation"]}), now=now,
                                 result_word={"eligible": "as_predicted", "rejected": "not_as_predicted",
                                              "abstained": "not_run"}[kept["word"]],
                                 stopped=result["failed"] == "stopped")
        record.judge(conn, state["candidate"], training=state["training"], divergence=state["divergence"],
                     test=figures, rule_word=kept["word"], now=now, reconsider=reconsider)
        out["then"] = None if then is None else then(out)
    return out


def _test_cost(spec) -> int:
    """The simulated decisions the test will spend: candidate and parent on every variant of every set."""
    total = 0
    for one in [spec] + list(spec.get("kept") or ()):
        total += 2 * sum(practice.environment(one["signature"], int(s), generic=bool(one["generic"]),
                                              horizon=one["horizon"])["design"]["horizon"] for s in one["seeds"])
    return total


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv != ["--test"]:
        print("usage: python -I -m neuroscifi.learning.candidate --test  (numbers and seeds on stdin)",
              file=sys.stderr)
        return 2
    raw = sys.stdin.read(_MAX_PAYLOAD + 1)
    if len(raw) > _MAX_PAYLOAD:
        return 2
    print(json.dumps(_child(raw), separators=(",", ":")))
    return 0


__all__ = ["DEFER_EVERYTHING", "Interrupted", "KEEP_CONFIDENCE", "KEEP_INTERRUPTION_RATE", "KEEP_MIN_GAIN", "KEEP_RETENTION_SETS",
           "KEEP_RETENTION_TOLERANCE", "REJECTION_OBSERVATIONS", "RULES_LIKE", "SEARCH_ORDER", "WORDS", "keep",
           "frame", "kept_sets", "least", "payload", "search", "starts", "t_quantile", "test", "test_set", "trial"]

if __name__ == "__main__":
    os.umask(0o077)
    raise SystemExit(main())
