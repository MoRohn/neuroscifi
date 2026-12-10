"""Problem-local reinforcement: a throwaway copy of the policy trained on one practice environment's public seeds
(spec RECURSIVE 6 "Problem-local reinforcement", 15.4; docs/learning/RESEARCH_ASSESSMENT.md 2.1 on TTT-Discover:
reuse alone, with no update, gave most of the source's gain, so the frozen arm with search is one of the three).

The environment is a family of practice variants of one signature (learning/practice.py); its PUBLIC seeds are the
variants handed to the training, its UNSEEN seeds the variants handed only to the re-score. The reward is the public
objective, practice.reward by default (a function of the same contract may be handed in: a test plants a fault in a
COPY of it). Three arms at EQUAL simulated decisions (run()):

  frozen_search  no update: the starting policy, frozen, with the search with reused states (learning/search.py) on
                 each public variant, the budget split evenly. Its result is its best episode's plan with the frozen
                 policy: re-scored, that plan's (day, action) are forced on each unseen variant and the frozen policy
                 decides the rest, greedily (no search with the unseen variants' truth).
  expected       the expected-reward policy gradient: batches of BATCH episodes sampled at temperature 1 (the
                 Gumbel-max draw of practice.run), the advantage of each its return less the batch's mean.
  entropic       the entropic objective: each episode weighted exp(beta R) normalised over the batch, beta found by
                 bisection so that the weights' KL divergence from uniform is ln 2 (beta() below; where the batch
                 cannot reach it, the weights are uniform over its best episodes); the advantage of each its weight
                 less the uniform one, and a penalty, PENALTY times the gradient of the mean KL divergence of the
                 policy from the starting one over the batch's decisions, for leaving the starting policy.

The policy is learned-v1's linear softmax over the actions allowed at each decision (learning/policy.py): with logits
z_b = W_b . x + bias_b over the allowed b, d log pi(a | x) / d z_b = 1[a = b] - pi_b. A decision made by keeping an
open request (no choice of the policy's) is left out. Each update's gradient is cut to norm CLIP and the step is
LEARNING_RATE; the numbers stay within policy.PARAMETER_BOUND. One update per batch (`updates`).

Each arm's result is re-scored (run()) on seeds it never saw, by the reward AND by learning/verify.py's utility, the
second implementation written apart. Its label, in this order:
  exploit  on the unseen variants the reward pays the arm's own decisions more than verify does: discarded;
  no_gain  the arm did not do better than the starting policy on its public seeds (by the reward): nothing to keep;
  noise    its gain over the starting policy on the unseen variants (by verify) keeps less than HOLD_SHARE of its
           public gain: the score does not hold; discarded;
  held     otherwise.
With `weighed` (practice `own`, RECURSIVE R4-B experiments weighted; only when every variant carries the weights
table) every score by the reward, in training, in the search and in the re-score, weighs each day by the STARTING
policy's (the parent's) cell on that day of that variant, read from its own greedy life (practice.reward's `cells`;
the search's `cells`), so the experiment scores what the night's search and test score; the unseen gain is then the
weighted reward's, and `exploit` still compares the unweighted reward with verify (verify knows no table). Without
it, as before.
The trained copy is thrown away: run() returns figures, labels and each arm's best public episode as an ATTEMPT (the
variant's index and the actions forced at its branch points), never the trained numbers; what it found can enter Loop
B only as such an ordinary attempt. Every result is `new_to_this_individual` (search.NOVELTY); agree() makes it
`reproduced` when an independent second run (another seed) labels the arm `held` too with an unseen gain within
search.REPRODUCED_WITHIN of the first's.

numpy and the standard library only. Imports nothing of acceptance/.
"""

from __future__ import annotations

import math
import time

import numpy as np

from . import features, policy, practice, search

ARMS = ("frozen_search", "expected", "entropic")
LABELS = ("held", "noise", "exploit", "no_gain")
DISCARDED = ("noise", "exploit")
BATCH = 4                   # episodes of one update
LEARNING_RATE = 0.5
CLIP = 1.0                  # the norm a gradient is cut to
PENALTY = 1.0               # the entropic arm's weight on the KL divergence from the starting policy
KL_TARGET = math.log(2)     # the entropic weights' divergence from uniform
HOLD_SHARE = 0.5            # the share of the public gain the unseen gain must keep
EXPLOIT_GAP = 1e-9          # utility per decision the reward may pay beyond verify (rounding)
_N = features.SIZE
_A = len(policy.ACTIONS)
_BIAS = _A * _N


# ---- the entropic weights -------------------------------------------------------------------------------------------------

def _weights(returns, beta) -> np.ndarray:
    z = beta * (returns - returns.max())
    w = np.exp(z)
    return w / w.sum()


def _divergence(w) -> float:
    m = len(w)
    nz = w[w > 0]
    return float(np.sum(nz * np.log(m * nz)))


def beta(returns, target=KL_TARGET) -> float:
    """The temperature whose weights exp(beta R) / sum sit `target` from uniform (KL(w || uniform)), by bisection;
    math.inf when no finite beta reaches it (the weights are then uniform over the best returns); 0 when the returns
    are all equal."""
    r = np.asarray(returns, dtype=float)
    if len(r) < 2 or np.ptp(r) == 0:
        return 0.0
    best = int(np.sum(r == r.max()))
    if math.log(len(r) / best) <= target + 1e-12:
        return math.inf
    low, high = 0.0, 1.0
    while _divergence(_weights(r, high)) < target:
        high *= 2
    for _ in range(100):
        mid = (low + high) / 2
        if _divergence(_weights(r, mid)) < target:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def entropic_weights(returns) -> np.ndarray:
    r = np.asarray(returns, dtype=float)
    b = beta(r)
    if b == math.inf:
        w = (r == r.max()).astype(float)
        return w / w.sum()
    return _weights(r, b)


# ---- the gradient ---------------------------------------------------------------------------------------------------------

def _pi(theta, x, allowed):
    z = np.array([theta[_BIAS + policy.ACTIONS.index(b)]
                  + float(np.dot(theta[policy.ACTIONS.index(b) * _N:(policy.ACTIONS.index(b) + 1) * _N], x))
                  for b in allowed])
    z -= z.max()
    p = np.exp(z)
    return p / p.sum()


def _add(grad, x, allowed, dz):
    for b, d in zip(allowed, dz):
        i = policy.ACTIONS.index(b)
        grad[i * _N:(i + 1) * _N] += d * x
        grad[_BIAS + i] += d


def log_gradient(theta, x, allowed, action) -> np.ndarray:
    """d log pi(action | x) / d theta of the linear softmax over `allowed`."""
    x = np.asarray(x, dtype=float)
    pi = _pi(theta, x, allowed)
    grad = np.zeros(policy.SIZE)
    _add(grad, x, allowed, np.array([float(b == action) for b in allowed]) - pi)
    return grad


def kl_gradient(theta, theta0, x, allowed) -> np.ndarray:
    """d KL(pi_theta(. | x) || pi_theta0(. | x)) / d theta over `allowed`."""
    x = np.asarray(x, dtype=float)
    p, q = _pi(theta, x, allowed), _pi(theta0, x, allowed)
    ratio = np.log(np.maximum(p, 1e-300)) - np.log(np.maximum(q, 1e-300))
    kl = float(np.sum(p * ratio))
    grad = np.zeros(policy.SIZE)
    _add(grad, x, allowed, p * (ratio - kl))
    return grad


# ---- training ---------------------------------------------------------------------------------------------------------------

def _episode(env, theta, rng):
    """One episode sampled at temperature 1 (each day's candidate the policy with Gumbel noise on its biases)."""
    ep = search.Episode(env, tuple(theta))
    try:
        while not ep.over:
            ep.decide(practice._gumbel(tuple(theta), rng))
        return ep.finish()
    finally:
        ep.close()


def train(envs, params, budget, objective, *, costs="V1", seed=0, reward=practice.reward, frames=None) -> dict:
    """Train a copy of `params` on `envs` (cycled in order) within `budget` simulated decisions by `objective`
    ("expected" or "entropic"); `frames`, when given, the parent's cells on each variant (module doc). Returns {"params": the trained copy, "returns": every episode's utility per decision,
    "best": (utility, variant index, plan), "decisions", "updates", "cpu_seconds"}."""
    if objective not in ("expected", "entropic"):
        raise ValueError("the objective is expected or entropic")
    started = time.process_time()
    theta0 = np.array(policy.check(params))
    theta = theta0.copy()
    rng = np.random.default_rng([int(seed), 1 + (objective == "entropic")])
    spent, updates, k, returns, best = 0, 0, 0, [], None
    top = max(e["design"]["horizon"] for e in envs)
    while spent + BATCH * top <= budget:
        batch = []
        for _ in range(BATCH):
            i = k % len(envs)
            k += 1
            records = _episode(envs[i], theta, rng)
            spent += len(records)
            r = (reward(records, envs[i], costs) if frames is None
                 else reward(records, envs[i], costs, None, frames[i]))["utility"]
            choices = [(r_["x"], r_["allowed"], r_["action"]) for r_ in records if r_["branch"]]
            batch.append((r, choices))
            returns.append(r)
            plan = [(r_["day"], r_["action"]) for r_ in records if r_["branch"]]
            if best is None or r > best[0] + 1e-12:
                best = (r, i, plan)
        rs = np.array([b[0] for b in batch])
        advantage = rs - rs.mean() if objective == "expected" else (entropic_weights(rs) - 1.0 / len(rs)) * len(rs)
        grad = np.zeros(policy.SIZE)
        decisions = 0
        for a, (_, choices) in zip(advantage, batch):
            for x, allowed, action in choices:
                grad += a / len(batch) * log_gradient(theta, x, allowed, action)
                decisions += 1
        if objective == "entropic" and decisions:
            for _, choices in batch:
                for x, allowed, _a in choices:
                    grad -= PENALTY / decisions * kl_gradient(theta, theta0, x, allowed)
        norm = float(np.linalg.norm(grad))
        if norm > CLIP:
            grad *= CLIP / norm
        theta = np.clip(theta + LEARNING_RATE * grad, -policy.PARAMETER_BOUND, policy.PARAMETER_BOUND)
        updates += 1
    return {"params": policy.check(theta.tolist()), "returns": returns, "best": best, "decisions": spent,
            "updates": updates, "cpu_seconds": round(time.process_time() - started, 3)}


# ---- the re-score and the labels ----------------------------------------------------------------------------------------------

def _greedy(envs, params, costs, reward, plan=(), frames=None, weighed=False):
    """(mean utility per decision by the reward, the same by verify, decisions, the reward's unweighted mean, each
    life's cells) of `params` lived greedily, the (day, action) of `plan` forced (the frozen arm's best result; no
    search on these variants). `weighed`: each day weighed by `frames`' cell on its variant, or by the life's own
    when `frames` is None (the starting policy's lives, which give the frames)."""
    by_reward, by_verify, by_raw, cells, n = [], [], [], [], 0
    for i, env in enumerate(envs):
        records = search.live(env, params, plan)
        own = [r["cell"] for r in records]
        s = search.scored(records, env, costs, reward, None if not weighed else own if frames is None else frames[i])
        by_reward.append(s["utility"])
        by_verify.append(s["verify_utility"])
        by_raw.append(s["raw_utility"])
        cells.append(own)
        n += len(records)
    return float(np.mean(by_reward)), float(np.mean(by_verify)), n, float(np.mean(by_raw)), cells


def _searched(envs, params, share, costs, reward, frames=None):
    by_reward, by_verify, n, best = [], [], 0, None
    for i, env in enumerate(envs):
        found = search.search(env, params, budget=share, costs=costs, reward=reward,
                              cells=None if frames is None else frames[i])
        n += found["decisions"]
        if found["best"] is None:
            continue
        by_reward.append(found["best"]["utility"])
        by_verify.append(found["best"]["verify_utility"])
        if best is None or found["best"]["utility"] > best[0]:
            best = (found["best"]["utility"], i, found["best"]["plan"])
    return float(np.mean(by_reward)), float(np.mean(by_verify)), n, best


def label(public_gain, unseen_reward, unseen_verify, unseen_gain) -> str:
    """The arm's label (module doc) from its public gain over the starting policy (by the reward), its unseen score
    by the reward and by verify, and its unseen gain over the starting policy (by verify)."""
    if unseen_reward - unseen_verify > EXPLOIT_GAP:
        return "exploit"
    if not public_gain > 0:
        return "no_gain"
    if unseen_gain < HOLD_SHARE * public_gain:
        return "noise"
    return "held"


def run(public, unseen, params, budget, *, costs="V1", seed=0, reward=practice.reward, arms=ARMS,
        weighed=False) -> dict:
    """The three arms (module doc) on the `public` variants at `budget` simulated decisions each, re-scored on the
    `unseen` ones; `weighed` each day by the starting policy's cell (module doc). Returns {"arms": {arm: figures,
    label, attempt}, "start": the starting policy's scores, "scoring": the re-score's simulated decisions}: no trained
    numbers."""
    if {e["digest"] for e in public} & {e["digest"] for e in unseen}:
        raise ValueError("the public and unseen variants share a digest")
    weighed = weighed and all(e.get("weights") is not None for e in (*public, *unseen))
    start_public, _, n1, _, cells_public = _greedy(public, params, costs, reward, weighed=weighed)
    start_unseen_reward, start_unseen, n2, _, cells_unseen = _greedy(unseen, params, costs, reward, weighed=weighed)
    fp, fu = (cells_public, cells_unseen) if weighed else (None, None)
    scoring = n1 + n2
    out = {}
    for arm in arms:
        began = time.process_time()
        if arm == "frozen_search":
            share = budget // len(public)
            pub, _, spent, best = _searched(public, params, share, costs, reward, fp)
            un_r, un_v, n, un_raw, _ = _greedy(unseen, params, costs, reward, () if best is None else best[2], fu,
                                               weighed)
            updates = 0
        else:
            trained = train(public, params, budget, arm, costs=costs, seed=seed, reward=reward, frames=fp)
            spent, updates, best = trained["decisions"], trained["updates"], trained["best"]
            pub, _, n_pub, _, _ = _greedy(public, trained["params"], costs, reward, (), fp, weighed)
            un_r, un_v, n, un_raw, _ = _greedy(unseen, trained["params"], costs, reward, (), fu, weighed)
            n += n_pub
            del trained         # the trained copy is thrown away here
        scoring += n
        public_gain = pub - start_public
        unseen_gain = un_r - start_unseen_reward if weighed else un_v - start_unseen
        word = label(public_gain, un_raw, un_v, unseen_gain)
        out[arm] = {"public": pub, "public_gain": public_gain, "unseen_reward": un_r, "unseen_verify": un_v,
                    "unseen_gain": unseen_gain, "label": word, "kept": word == "held", "decisions": spent,
                    "updates": updates, "cpu_seconds": round(time.process_time() - began, 3),
                    "novelty": search.NOVELTY[0],
                    "attempt": None if best is None else {"variant": best[1], "plan": [list(p) for p in best[2]]}}
    return {"arms": out, "start": {"public": start_public, "unseen_reward": start_unseen_reward,
                                   "unseen_verify": start_unseen}, "scoring": scoring}


def agree(first, second) -> dict:
    """`first` with each arm `reproduced` where the independent `second` run labels it `held` too and its unseen
    gain lies within search.REPRODUCED_WITHIN of the first's."""
    arms = {}
    for arm, a in first["arms"].items():
        b = second["arms"].get(arm)
        same = b is not None and a["kept"] and b["kept"] and \
            abs(a["unseen_gain"] - b["unseen_gain"]) <= search.REPRODUCED_WITHIN
        arms[arm] = dict(a, novelty=search.NOVELTY[1]) if same else a
    return dict(first, arms=arms)


__all__ = ["ARMS", "BATCH", "CLIP", "DISCARDED", "EXPLOIT_GAP", "HOLD_SHARE", "KL_TARGET", "LABELS", "LEARNING_RATE",
           "PENALTY", "agree", "beta", "entropic_weights", "kl_gradient", "label", "log_gradient", "run", "train"]
