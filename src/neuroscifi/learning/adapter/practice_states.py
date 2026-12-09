"""Decision states drawn for the adapter's own run: test material of `learning/adapter/`, NOT the product's practice.

The product's practice generator (`learning/practice.py`, package R2-B) had not landed when the adapter was built,
so the adapter's run draws its decisions here. Nothing else imports this module, and it imports nothing of the
product's decision path: it is material to show that weights change, reload, are selected and roll back, and how
the trained forms compare on decisions whose best action is known. It says nothing about the product's worlds.

One state is one decision on a binary panel. The individual holds a mapping (a camera's or a word's) and has seen
WINDOW readings since it was set; with probability `change_rate` the mapping changed at an onset drawn uniformly in
the window, after which a reading disagrees with the mapping with probability 1 - noise (before it, or with no change,
with probability noise). The state shows the readings, the exact posterior that a change happened (`suspicion`,
from the readings, the noise and the rate), the confidence the individual holds for its mapping (which decides
whether a wrong act is a confident one), the reliability of a reference reading and of the owner's answer, and the
cost vector in force (learning/config.COST_VECTORS). The region (spec 15.9) decides which actions are allowed.

The state also says how many decisions are left on this mapping (h, one of LEFT): what a reference reading or an
answer tells serves all of them, while an act or a defer is taken for each. Each allowed action's expected reward
under the state's own parameters is exact (expected), and the best action is the one with the highest (ties: the
order of TIE_ORDER, the least interrupting first). With q = 1 - suspicion:
    act        h * (q * right + (1 - q) * penalty)  (penalty: wrong_confident at confidence >= confident_at, else wrong)
    defer      h * defer
    reference  reference + r * h * right + (1 - r) * max(act, defer)   (r: the reference's reliability)
    ask        question + h * (o * right + (1 - o) * wrong)            (o: the owner's reliability)
The episode behind the state is drawn too (changed, the reference informative, the owner right), so each action has
a realised reward, which is what the feedback line of self-distillation and the reward of test-time RL report.

Deterministic for a seed (numpy's PCG64).
"""
from __future__ import annotations

import numpy as np

from ..config import COST_VECTORS
from . import render

WINDOW = 6
NOISE = (0.05, 0.15, 0.3)
CHANGE_RATE = (0.1, 0.3, 0.6)
REFERENCE_RELIABILITY = (0.5, 0.8, 0.95)
OWNER_RELIABILITY = (0.6, 0.9)
CONFIDENCE = (0.6, 0.75, 0.9, 0.97)
LEFT = (1, 2, 4)
REGIONS = tuple(render.ALLOWED)
TIE_ORDER = ("defer", "reference", "ask", "act")


def suspicion(readings, noise: float, rate: float) -> float:
    """The posterior probability that the mapping changed within the window, given the readings (1 = disagrees)."""
    r = np.asarray(readings, dtype=float)
    n = len(r)

    def likelihood(flip):        # flip[i]: the probability that reading i disagrees
        return float(np.prod(np.where(r == 1, flip, 1 - flip)))

    held = likelihood(np.full(n, noise))
    changed = np.mean([likelihood(np.where(np.arange(n) >= onset, 1 - noise, noise)) for onset in range(n)])
    return float(rate * changed / (rate * changed + (1 - rate) * held))


def expected(state: dict) -> dict:
    """Each allowed action's expected reward under the state's parameters."""
    c = COST_VECTORS[state["cost_vector"]]
    q, h = 1.0 - state["suspicion"], state["left"]
    penalty = c["wrong_confident"] if state["confidence"] >= c["confident_at"] else c["wrong"]
    act, defer = h * (q * c["right_act"] + (1 - q) * penalty), h * c["defer"]
    r, o = state["reference_reliability"], state["owner_reliability"]
    every = {"act": act, "reference": c["reference"] + r * h * c["right_act"] + (1 - r) * max(act, defer),
             "ask": c["question"] + h * (o * c["right_act"] + (1 - o) * c["wrong"]), "defer": defer}
    return {a: every[a] for a in render.allowed(state)}


def best(state: dict) -> str:
    values = expected(state)
    top = max(values.values())
    return next(a for a in TIE_ORDER if a in values and values[a] >= top - 1e-12)


def realised(state: dict, action: str) -> float:
    """The reward `action` earned in the state's drawn episode."""
    c = COST_VECTORS[state["cost_vector"]]
    h = state["left"]
    penalty = c["wrong_confident"] if state["confidence"] >= c["confident_at"] else c["wrong"]
    act, defer = h * (penalty if state["changed"] else c["right_act"]), h * c["defer"]
    if action == "act":
        return act
    if action == "defer":
        return defer
    if action == "reference":
        q = 1.0 - state["suspicion"]
        acts = h * (q * c["right_act"] + (1 - q) * penalty) > defer       # what the fallback would do
        return c["reference"] + (h * c["right_act"] if state["reference_informative"] else act if acts else defer)
    if action == "ask":
        return c["question"] + h * (c["right_act"] if state["owner_right"] else c["wrong"])
    raise ValueError(f"no action {action!r}")


def draw(rng: np.random.Generator, *, regions=REGIONS, fixed: dict | None = None) -> dict:
    """One decision state with its episode, its expected rewards and its best action. `fixed`: parameters held
    (region, noise, change_rate, reference_reliability, owner_reliability, confidence, cost_vector, left), as test-time
    RL's one environment does."""
    fixed = fixed or {}

    def pick(name, values):
        return fixed[name] if name in fixed else values[int(rng.integers(len(values)))]

    region = pick("region", tuple(regions))
    noise, rate = pick("noise", NOISE), pick("change_rate", CHANGE_RATE)
    changed = bool(rng.random() < rate)
    onset = int(rng.integers(WINDOW)) if changed else WINDOW
    flips = np.where(np.arange(WINDOW) >= onset, 1 - noise, noise)
    readings = [int(v) for v in (rng.random(WINDOW) < flips)]
    state = {"region": region, "readings": readings, "noise": noise, "change_rate": rate,
             "suspicion": suspicion(readings, noise, rate), "confidence": pick("confidence", CONFIDENCE),
             "reference_reliability": pick("reference_reliability", REFERENCE_RELIABILITY),
             "owner_reliability": pick("owner_reliability", OWNER_RELIABILITY),
             "cost_vector": pick("cost_vector", tuple(COST_VECTORS)), "left": pick("left", LEFT),
             "changed": changed}
    state["reference_informative"] = bool(rng.random() < state["reference_reliability"])
    state["owner_right"] = bool(rng.random() < state["owner_reliability"])
    state["expected"] = expected(state)
    state["best"] = best(state)
    state["realised"] = {a: realised(state, a) for a in render.allowed(state)}
    return state


def batch(seed: int, n: int, *, regions=REGIONS, fixed: dict | None = None) -> list:
    rng = np.random.default_rng(seed)
    return [draw(rng, regions=regions, fixed=fixed) for _ in range(n)]


# The run's material: each part from its own seed, so no state of one part is drawn from another's stream.
ENVIRONMENT = {"region": "d", "noise": 0.15, "change_rate": 0.3, "reference_reliability": 0.8,
               "owner_reliability": 0.9, "confidence": 0.9, "cost_vector": "V1", "left": 2}
ROUND_REGIONS = (("a", "b"), ("c", "d"), ("d_prime", "b"))


def material(seed: int = 20261209, *, train: int = 3000, held_out: int = 400, probe: int = 32,
             round_size: int = 800, environment: int = 256) -> dict:
    """Everything one run needs, as JSON-ready data: the training and held-out decisions, a fixed probe set, three
    rounds of new decisions (each from other regions) and one environment for test-time RL (its training and its
    held-out episodes)."""
    return {"generator": "learning.adapter.practice_states", "seed": seed, "window": WINDOW,
            "train": batch(seed + 1, train), "held_out": batch(seed + 2, held_out), "probe": batch(seed + 3, probe),
            "rounds": [batch(seed + 10 + k, round_size, regions=regions) for k, regions in enumerate(ROUND_REGIONS)],
            "round_regions": [list(r) for r in ROUND_REGIONS], "environment": dict(ENVIRONMENT),
            "environment_train": batch(seed + 20, environment, fixed=ENVIRONMENT),
            "environment_held_out": batch(seed + 21, 200, fixed=ENVIRONMENT)}
