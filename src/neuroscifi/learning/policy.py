"""The small linear policy of `learned-v1` (spec RECURSIVE section 4): scores = W x + b over four actions, pure
arithmetic.

Its parameters are one flat tuple of SIZE = 4 x 14 + 4 = 60 finite numbers: the weights of each action over the
features (learning/features.py FEATURES, in that order), action by action in ACTIONS' order, then one bias per action
in the same order. serialise() writes them as canonical JSON (a list of numbers, the shortest text that reads back
as the same double), and digest() is the sha256 of that text, so two parameter sets are the same exactly when their
digests are.

choose() is greedy and deterministic: the highest score among the actions allowed in the decision's region; on a tie
the earlier action of TIE_ORDER wins, so neither the order in which the allowed actions are given nor the order of a
feature mapping can change a choice. A feature vector may be given as a sequence in FEATURES' order or as a mapping
from feature names to values (every name, nothing else).

threshold() builds the parameters of a one-feature threshold rule ("this action when the feature exceeds a value,
that one otherwise"): the shape of a rule written by hand, for tests and for the search of later packages. zero() is
the policy whose every score is 0 (the tie order decides).

Nothing here reads a database, a clock, randomness or the file system.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping

from . import features

ACTIONS = ("act", "test_reference", "ask", "defer")
TIE_ORDER = ACTIONS
SIZE = len(ACTIONS) * features.SIZE + len(ACTIONS)
NEVER = -1e6        # the bias threshold() gives the actions it leaves out: below any score the features can reach
# The one bound on a policy's numbers, derived here and nowhere else. A trace holds each allowed action's score, and
# a learning record holds no number beyond SCORE_CAP (schema._LEARNING_NUMBER_MAX, which record.py checks too; a test
# holds the three equal). A score is a bias plus a weight times each feature, and REACH is the largest the features'
# magnitudes can sum to (each feature's own range, features.FEATURES: 3 + 4 + 12 x 1 = 19), so with every number
# within PARAMETER_BOUND a score stays within (REACH + 1) x PARAMETER_BOUND, half the cap: rounding cannot reach it.
SCORE_CAP = 1e12
REACH = sum(max(abs(low), abs(high)) for _, _, low, high in features.FEATURES)
PARAMETER_BOUND = SCORE_CAP / (2 * (REACH + 1))


def check(params) -> tuple:
    """`params` as a tuple of SIZE floats; ValueError when it is not SIZE finite numbers each within
    +-PARAMETER_BOUND."""
    if isinstance(params, (str, bytes, Mapping)) or not hasattr(params, "__len__") or len(params) != SIZE:
        raise ValueError(f"a policy is {SIZE} numbers")
    out = []
    for value in params:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError("a policy holds finite numbers only")
        if abs(value) > PARAMETER_BOUND:
            raise ValueError(f"a policy's numbers lie within +-{PARAMETER_BOUND:g}")
        out.append(float(value))
    return tuple(out)


def serialise(params) -> str:
    return json.dumps(list(check(params)), separators=(",", ":"), allow_nan=False)


def parse(text: str) -> tuple:
    """The parameters a serialise() text holds; ValueError for anything else."""
    try:
        values = json.loads(text)
    except (TypeError, ValueError):
        raise ValueError("not a policy's text") from None
    return check(values)


def digest(params) -> str:
    return hashlib.sha256(serialise(params).encode("ascii")).hexdigest()


def zero() -> tuple:
    return (0.0,) * SIZE


def _x(x) -> tuple:
    if isinstance(x, Mapping):
        if set(x) != set(features.NAMES):
            raise ValueError("a feature mapping names every feature and nothing else")
        x = [x[name] for name in features.NAMES]
    if len(x) != features.SIZE:
        raise ValueError(f"a feature vector has {features.SIZE} entries")
    return tuple(float(v) for v in x)


def scores(params, x) -> dict:
    """{action: score} for every action of ACTIONS."""
    p, x = check(params), _x(x)
    n = features.SIZE
    out = {}
    for a, action in enumerate(ACTIONS):
        total = p[len(ACTIONS) * n + a]
        for w, v in zip(p[a * n:(a + 1) * n], x):
            total += w * v
        out[action] = total
    return out


def choose(params, x, allowed) -> str:
    """The allowed action with the highest score (ties: TIE_ORDER). ValueError when nothing is allowed or an allowed
    action is not one of ACTIONS."""
    allowed = set(allowed)
    if not allowed or not allowed <= set(ACTIONS):
        raise ValueError(f"the allowed actions are a non-empty subset of {', '.join(ACTIONS)}")
    s = scores(params, x)
    return max((a for a in TIE_ORDER if a in allowed), key=lambda a: (s[a], -TIE_ORDER.index(a)))


def contributions(params, x, action) -> list:
    """[(feature name, weight x value)] of `action`'s score, largest magnitude first (ties: FEATURES' order)."""
    p, x = check(params), _x(x)
    n, a = features.SIZE, ACTIONS.index(action)
    parts = [(name, w * v) for name, w, v in zip(features.NAMES, p[a * n:(a + 1) * n], x)]
    return sorted(parts, key=lambda item: -abs(item[1]))


def threshold(feature: str, at: float, above: str, below: str) -> tuple:
    """Parameters choosing `above` when `feature` exceeds `at` and `below` when it is under it (at `at` exactly the
    tie order decides); every other action scores NEVER."""
    if feature not in features.NAMES or above not in ACTIONS or below not in ACTIONS or above == below:
        raise ValueError("a threshold rule names one feature and two different actions")
    n = features.SIZE
    params = [0.0] * SIZE
    for a, action in enumerate(ACTIONS):
        params[len(ACTIONS) * n + a] = NEVER
    params[ACTIONS.index(above) * n + features.NAMES.index(feature)] = 1.0
    params[len(ACTIONS) * n + ACTIONS.index(above)] = -float(at)
    params[len(ACTIONS) * n + ACTIONS.index(below)] = 0.0
    return check(params)


__all__ = ["ACTIONS", "PARAMETER_BOUND", "REACH", "SCORE_CAP", "SIZE", "TIE_ORDER", "check", "choose", "contributions", "digest", "parse", "scores",
           "serialise", "threshold", "zero"]
