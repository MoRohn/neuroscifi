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

What it can and cannot find at the default night budget (config NIGHT decisions, 2,500): one evaluation runs the
training set once (TRAIN_VARIANTS variants of 10 to 15 days, about 100 simulated decisions), so a night holds about
25 evaluations: the three starts and about twenty steps, after the training and test sets are drawn. That finds "defer
everything" (a start), rules-v1's behaviour (a start), and a threshold on one or two features (a bias and a weight,
e.g. "act unless the best change hypothesis's gain is above t"): what lies a few coordinate steps from a start. It
cannot tune many weights together, cannot find a policy whose gain appears only in states the training variants
never reach, and on eight variants it can overfit them (the test on unseen variants is there for that).

"Defer everything" is a legitimate candidate when it beats its parent; the search labels it so (`arm`
`defer_everything` in the experiment's result and the candidate's training record), because the evaluator separately
requires a learned arm to beat "always defer".

test(params, parent, spec) runs in a FRESH PROCESS: the interpreter started isolated (-I) on this package's own
directory (the copy the parent runs, which a bare `-m` could not guarantee in a checkout or worktree), in a new empty
`learning-scratch-*` directory as its working directory and home, handed on stdin the candidate's numbers, the
parent's numbers (or null: rules-v1), the name of the cost vector and the test sets' seeds with the numbers and fixed
words that shape their variants, and nothing else: no database path, no teacher, no training score, no retry. It
returns paired per-variant utilities of candidate and parent on unseen variants, and separately on the kept test sets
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

from . import config, features, policy, practice, record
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
}
WORDS = {"eligible": "passed its own practice test", "rejected": "did not pass its own practice test",
         "abstained": "did not pass its own practice test (the test did not complete)"}
# ---- the search ------------------------------------------------------------------------------------------------------
TRAIN_VARIANTS = 8
TEST_VARIANTS = 12
POOL = 2                        # nearest-state seeding draws POOL x n variants and keeps n
SEARCH_STEP = 1.0
SEARCH_MIN_STEP = 0.125
RANDOM_EVERY = 3
TEST_TIMEOUT = 900.0            # seconds of the fresh process (spec 15.4: the learning harness's own cap)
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
SEARCH_ORDER = tuple([_BIAS + policy.ACTIONS.index(a) for a in _MOVED]
                     + [policy.ACTIONS.index(a) * _N + f for a in _MOVED for f in range(_N)])


# ---- evaluation -------------------------------------------------------------------------------------------------------

def _short(digest) -> str:
    """A variant's digest as a design records it: its first 16 hex characters (the record takes 16 or 64; a run of
    more than 20 digits, which 64 random hex characters can hold, is refused by the schema's canonical JSON check,
    and 16 cannot hold one). The checks of disjointness use the whole digest, in memory."""
    return digest[:16]


def _cost(envs) -> int:
    return sum(env["design"]["horizon"] for env in envs)


def _episodes(envs, params, costs):
    """[(utility, interruptions, decisions, (decisions the candidate scored, those it deferred))] of `params` (None:
    rules-v1) on each variant."""
    out = []
    for env in envs:
        lived = practice.run(env, params)
        scored = [r for r in lived["records"] if r["scored"]]
        out.append((practice.reward(lived["records"], env, costs)["utility"], lived["counters"]["interruptions"],
                    lived["counters"]["decisions"], (len(scored), sum(r["decision"] == "defer" for r in scored))))
    return out


def _merely_defers(runs) -> bool:
    """Whether a policy deferred at every decision it scored, having scored at least one."""
    scored = sum(s for *_, (s, _) in runs)
    return scored > 0 and scored == sum(d for *_, (_, d) in runs)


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
    """The feature vectors of the gap's traces with a `wrong` scope outcome, newest first (at most 64)."""
    rows = conn.execute(
        "SELECT t.features FROM learning_refs r JOIN learning_traces t ON t.id = r.ref WHERE r.gap_id=? "
        "AND r.kind='trace' AND EXISTS (SELECT 1 FROM learning_trace_scopes s WHERE s.trace_id = t.id "
        "AND s.outcome='wrong') ORDER BY t.issued_at DESC, t.id LIMIT 64", (gap,)).fetchall()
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


def _sets(sig, seed, n_train, n_test, horizon, generic, remaining):
    """The training and test sets: seeds even and odd by construction, digests and patterns refused once used (so the
    two are disjoint by digest too), each chosen by nearest-state seeding when the signature holds recorded states
    and the remaining budget covers the probes. Returns (train, test, decisions spent on probes, seeded)."""
    used = set()
    base = int(seed) * SEED_SPACE
    even = (2 * (base + i) for i in range(SEED_SPACE))
    odd = (2 * (base + i) + 1 for i in range(SEED_SPACE))
    states = sig["states"] if not generic else ()
    pool = POOL if states else 1
    train, train_seeds = practice.variants(sig, even, pool * n_train, generic=generic, horizon=horizon, used=used)
    test, test_seeds = practice.variants(sig, odd, pool * n_test, generic=generic, horizon=horizon, used=used)
    probes = sum(practice.probe_day(e) for e in train + test) if states else 0
    if states and probes <= remaining:
        train, train_seeds = practice.nearest(train, train_seeds, n_train, states)
        test, test_seeds = practice.nearest(test, test_seeds, n_test, states)
        return (train, train_seeds), (test, test_seeds), probes, True
    return (train[:n_train], train_seeds[:n_train]), (test[:n_test], test_seeds[:n_test]), 0, False


# ---- the search -------------------------------------------------------------------------------------------------------

def search(conn, gap, budget, seed, *, signature=None, now=None, n_train=TRAIN_VARIANTS, n_test=TEST_VARIANTS,
           horizon=None, generic=False, slice_budget=None, resume=None) -> dict:
    """The plain search for `gap` (module doc) within `budget` simulated decisions, from `seed`. `signature`: the
    gap's signature (practice.signature; from learning/estimate.py once it lands); without one, the gap's stratum and
    the recorded feature vectors of its failing traces. `generic`: the ablation arm (no signature, no recorded
    state). `slice_budget`: at most this many decisions in this call; then `resume` with the returned "state"
    continues it. Writes the experiment (planned with its prediction, then running) on the first call and, when the
    search ends, its result and the candidate (`proposed`) when one beats the parent. Returns the result with "done"."""
    now = time.time() if now is None else now
    if resume is None:
        state = _begin(conn, gap, budget, seed, signature, now, n_train, n_test, horizon, generic)
    else:
        state = json.loads(json.dumps(resume))
    train = [practice.environment(state["signature"], s, generic=state["generic"], horizon=state["horizon"])
             for s in state["train"]["seeds"]]
    if [e["digest"] for e in train] != state["train"]["digests"]:
        raise ValueError("the training variants are not the ones the search drew")
    cost = _cost(train)
    spent_here = 0
    allowance = state["budget"] if slice_budget is None else min(state["budget"], state["spent"] + slice_budget)
    started = time.process_time()
    while not state["done"]:
        if state["spent"] + cost > allowance:
            if state["spent"] + cost > state["budget"]:
                state["done"] = True            # the budget cannot hold another evaluation
            break
        if state["starts"]:
            label, params = state["starts"].pop(0)
            proposal = None if params is None else tuple(params)
        else:
            label, proposal = None, _step(state, state["seed"])
            state["steps"] += 1
        runs = _episodes(train, proposal, state["costs"])
        state["spent"] += cost
        spent_here += cost
        state["evaluations"] += 1
        score = _mean([u for u, *_ in runs])
        if label == "parent":
            state["parent_utility"] = score
            if proposal is None:            # rules-v1 itself: RULES_LIKE stands for it among the starts
                continue
            label = "learned-v1"
        if state["utility"] is None or score > state["utility"] + 1e-12:
            state["utility"], state["parameters"] = score, list(proposal)
            state["start"] = label or state["start"]
            state["deferred"] = _merely_defers(runs)
            state["gained"] = True
    state["cpu_seconds"] += time.process_time() - started
    if state["done"]:
        _finish(conn, state, now)
    return {"done": state["done"], "spent": state["spent"], "spent_here": spent_here, "state": state,
            "candidate": state.get("candidate"), "experiment": state["experiment"],
            "utility": state["utility"], "parent_utility": state["parent_utility"],
            "gain": None if state["utility"] is None or state["parent_utility"] is None
            else state["utility"] - state["parent_utility"],
            "parameters": state["parameters"], "start": state["start"],
            "label": "defer_everything" if state["deferred"] else None}


def _begin(conn, gap, budget, seed, signature, now, n_train, n_test, horizon, generic):
    if isinstance(budget, bool) or not isinstance(budget, int) or budget < 1:
        raise ValueError("a search's budget is a whole number of simulated decisions from 1")
    row = conn.execute("SELECT stratum FROM learning_gaps WHERE id=?", (gap,)).fetchone()
    if row is None:
        raise ValueError(f"no gap {gap}")
    raw = dict(signature or {})
    if not generic:
        raw.setdefault("stratum", row[0])
        if not raw.get("states"):
            raw["states"] = _failing_states(conn, gap)
    raw["patterns"] = set(raw.get("patterns") or ()) | practice.recorded_patterns(conn)
    sig = practice.signature(raw)
    costs = sig["cost_vector"] or config.load(conn).config.cost_vector
    (train, train_seeds), (test, test_seeds), probes, seeded = _sets(sig, seed, n_train, n_test, horizon, generic,
                                                                     budget)
    if {e["digest"] for e in train} & {e["digest"] for e in test}:
        raise ValueError("the training and test variants share a digest")
    parent_id, parent = _parent(conn)
    part = {} if generic else practice.generator_part(sig)
    design = {"seed": int(seed), "variants": [_short(e["digest"]) for e in train], "worlds": len(train),
              "generic": bool(generic), "cost_vector": costs.lower(),
              "prediction": {"gain": KEEP_MIN_GAIN}} | part
    if horizon is not None:
        design["horizon"] = horizon
    experiment = record.add_experiment(conn, gap, kind="search", execution="search", design=design,
                                       verifier="verify-v1", budget={"decisions": budget}, now=now)
    record.start_experiment(conn, experiment, now)
    starts = [("parent", None if parent is None else list(parent)),
              ("defer_everything", list(DEFER_EVERYTHING)), ("rules-v1", list(RULES_LIKE))]
    return {"gap": gap, "seed": int(seed), "budget": budget, "costs": costs, "generic": bool(generic),
            "horizon": horizon, "signature": part, "seeded": seeded, "experiment": experiment,
            "parent_id": parent_id, "parent": None if parent is None else list(parent),
            "train": {"seeds": train_seeds, "digests": [e["digest"] for e in train]},
            "test": {"seeds": test_seeds, "digests": [e["digest"] for e in test]},
            "starts": starts, "spent": probes, "evaluations": 0, "cpu_seconds": 0.0, "wall_started": time.time(),
            "steps": 0, "cursor": 0, "sign": 1, "step": SEARCH_STEP, "gained": False,
            "utility": None, "parameters": None, "start": None, "deferred": False, "parent_utility": None,
            "done": False}


def _divergence(params, parent):
    base = RULES_LIKE if parent is None else parent
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(params, base)))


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
        state["candidate"] = record.propose(conn, state["gap"], destination="procedural",
                                            payload=seam.payload(state["parameters"]), now=now,
                                            parent_id=state["parent_id"])
        state["training"] = training
        state["divergence"] = _divergence(state["parameters"], state["parent"])


# ---- the fresh-process test -------------------------------------------------------------------------------------------

PACKAGE_PARENT = Path(__file__).resolve().parents[2]       # the directory holding this copy of `neuroscifi`
_BOOT = ("import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); "
         "runpy.run_module('neuroscifi.learning.candidate', run_name='__main__', alter_sys=True)")
_SET_KEYS = {"seeds", "signature", "generic", "horizon"}
_PAYLOAD_KEYS = {"candidate", "parent", "costs", "sets"}
_MAX_PAYLOAD = 1 << 20


def test_set(state) -> dict:
    """The spec of a finished search's test: its test set, the training digests it must not meet, and the kept sets
    are added by trial()."""
    return {"seeds": state["test"]["seeds"], "digests": state["test"]["digests"], "signature": state["signature"],
            "generic": state["generic"], "horizon": state["horizon"], "costs": state["costs"],
            "train": state["train"]["digests"], "kept": []}


def payload(params, parent, spec) -> dict:
    """What the fresh process is handed: numbers, the cost vector's name, and each set's seeds with what shapes its
    variants. Nothing else."""
    sets = [spec] + list(spec.get("kept") or ())
    return {"candidate": list(policy.check(params)), "parent": None if parent is None else list(policy.check(parent)),
            "costs": spec["costs"],
            "sets": [{"seeds": [int(s) for s in one["seeds"]], "signature": dict(one["signature"]),
                      "generic": bool(one["generic"]), "horizon": one["horizon"]} for one in sets]}


def test(params, parent, spec, *, timeout=TEST_TIMEOUT) -> dict:
    """The candidate `params` against `parent` (None: rules-v1) on the unseen test set of `spec` and its kept sets, in
    a fresh process (module doc). Returns {"sets": [{"candidate": [utility per variant], "parent": [...],
    "candidate_interruptions", "parent_interruptions", "decisions"}], "failed": None or a fixed word}."""
    if set(spec.get("digests") or ()) & set(spec.get("train") or ()):
        return {"sets": [], "failed": "overlap"}
    body = json.dumps(payload(params, parent, spec), separators=(",", ":"))
    with tempfile.TemporaryDirectory(prefix="learning-scratch-") as fresh:
        env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "TZ": "UTC", "HOME": fresh,
               "TMPDIR": fresh}
        try:
            run = subprocess.run([sys.executable, "-I", "-c", _BOOT, str(PACKAGE_PARENT), "--test"], input=body,
                                 env=env, cwd=fresh, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"sets": [], "failed": "timeout"}
        except OSError:
            return {"sets": [], "failed": "start"}
    try:
        out = json.loads(run.stdout) if run.returncode == 0 else None
    except ValueError:
        out = None
    if not isinstance(out, dict) or not isinstance(out.get("sets"), list):
        return {"sets": [], "failed": "child"}
    if [s.get("digests") for s in out["sets"][:1]] != [list(spec.get("digests") or [])]:
        return {"sets": [], "failed": "digests"}
    return {"sets": out["sets"], "failed": None}


def _child(raw: str) -> dict:
    """The fresh process's work: the payload's sets, candidate and parent on each variant."""
    data = json.loads(raw)
    if not isinstance(data, dict) or set(data) != _PAYLOAD_KEYS:
        raise ValueError("the test is handed numbers and seeds only")
    candidate = policy.check(data["candidate"])
    parent = None if data["parent"] is None else policy.check(data["parent"])
    costs = data["costs"]
    if costs not in config.COST_VECTORS:
        raise ValueError("unknown cost vector")
    out = []
    for one in data["sets"]:
        if not isinstance(one, dict) or set(one) != _SET_KEYS:
            raise ValueError("a test set is its seeds and what shapes its variants")
        envs = [practice.environment(one["signature"], int(s), generic=bool(one["generic"]), horizon=one["horizon"])
                for s in one["seeds"]]
        mine, theirs = _episodes(envs, candidate, costs), _episodes(envs, parent, costs)
        out.append({"candidate": [u for u, *_ in mine], "parent": [u for u, *_ in theirs],
                    "candidate_interruptions": sum(i for _, i, *_ in mine),
                    "parent_interruptions": sum(i for _, i, *_ in theirs),
                    "decisions": sum(d for *_, d, _ in mine), "digests": [e["digest"] for e in envs]})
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
                "gain_low": None, "n": 0, "retention": [], "interruptions": None, "bound": None}
    gain, low, n = _paired(sets[0])
    retention = [_mean([c - p for c, p in zip(s["candidate"], s["parent"])]) for s in sets[1:]]
    decisions = sum(s["decisions"] for s in sets) or 1
    mine = sum(s["candidate_interruptions"] for s in sets) / decisions
    bound = max(sum(s["parent_interruptions"] for s in sets) / decisions, KEEP_INTERRUPTION_RATE)
    if mine > bound + 1e-12:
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
            "retention": retention, "interruptions": mine, "bound": bound}


# ---- the trial: test and keep, written ----------------------------------------------------------------------------------

def kept_sets(conn, gap, costs) -> list:
    """The test sets of earlier gaps whose candidate passed its own practice test, newest first (at most
    KEEP_RETENTION_SETS), as specs of test()."""
    out = []
    for (text,) in conn.execute(
            "SELECT e.design FROM learning_experiments e WHERE e.kind='test' AND e.gap_id != ? AND e.state='done' "
            "AND e.design IS NOT NULL AND EXISTS (SELECT 1 FROM learning_candidates c WHERE c.gap_id = e.gap_id "
            "AND c.rule_word='eligible') ORDER BY e.created_at DESC, e.id LIMIT ?", (gap, KEEP_RETENTION_SETS)):
        design = json.loads(text)
        part = {k: design[k] for k in ("stratum", "noise", "change_rate", "reference_reliability") if k in design}
        out.append({"seeds": design["seed"], "signature": part, "generic": bool(design.get("generic")),
                    "horizon": design.get("horizon"), "costs": costs})
    return out


def trial(conn, found, *, now=None, timeout=TEST_TIMEOUT) -> dict:
    """Test a finished search's candidate (search()'s result with a candidate) in a fresh process and keep it or not:
    the test's experiment row (its prediction written before it runs: the training gain), then the candidate judged
    `eligible` or `rejected` with the figures. Returns keep()'s result with "experiment"."""
    now = time.time() if now is None else now
    state = found["state"]
    if not found["done"] or state.get("candidate") is None:
        raise ValueError("only a finished search's candidate is tested")
    spec = test_set(state)
    spec["kept"] = kept_sets(conn, state["gap"], state["costs"])
    design = {"seed": spec["seeds"], "variants": [_short(d) for d in spec["digests"]], "worlds": len(spec["seeds"]),
              "generic": spec["generic"], "cost_vector": spec["costs"].lower(),
              "prediction": {"gain": round(state["training"]["gain"], 6)}} | spec["signature"]
    if spec["horizon"] is not None:
        design["horizon"] = spec["horizon"]
    experiment = record.add_experiment(conn, state["gap"], kind="test", execution="search", design=design,
                                       verifier="verify-v1", budget={"decisions": _test_cost(spec)}, now=now)
    record.start_experiment(conn, experiment, now)
    before, wall = os.times(), time.time()
    result = test(state["parameters"], state["parent"], spec, timeout=timeout)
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
    decisions = 2 * sum(s["decisions"] for s in result["sets"])
    record.finish_experiment(conn, experiment, cost={"decisions": decisions, "updates": 0,
                                                     "cpu_seconds": round(cpu, 3),
                                                     "wall_seconds": round(time.time() - wall, 3)},
                             result=figures, now=now,
                             result_word={"eligible": "as_predicted", "rejected": "not_as_predicted",
                                          "abstained": "not_run"}[kept["word"]])
    reconsider = None if kept["observation"] is None else {"observation": kept["observation"]} | {
        k: v for k, v in figures.items() if k in ("gain", "gain_low", "n")}
    record.judge(conn, state["candidate"], training=state["training"], divergence=state["divergence"],
                 test=figures, rule_word=kept["word"], now=now, reconsider=reconsider)
    return kept | {"experiment": experiment, "decisions": decisions}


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


__all__ = ["DEFER_EVERYTHING", "KEEP_CONFIDENCE", "KEEP_INTERRUPTION_RATE", "KEEP_MIN_GAIN", "KEEP_RETENTION_SETS",
           "KEEP_RETENTION_TOLERANCE", "REJECTION_OBSERVATIONS", "RULES_LIKE", "SEARCH_ORDER", "WORDS", "keep",
           "kept_sets", "payload", "search", "t_quantile", "test", "test_set", "trial"]

if __name__ == "__main__":
    os.umask(0o077)
    raise SystemExit(main())
