"""The world side of the controls of EVALUATION_PLAN 9.4 (V3 planted gain, V5 no-op, V6 placebo grid) and of the
control material of ARCHITECTURE 16.4. Nothing here runs an arm or scores a mechanism.

  V3 planted gain   the planted arm's prediction for a reading is C1's prediction blended toward the generator's true
                    probability: q' = (1 - f) q + f theta. planted(world, q, f) gives q' for every reading;
                    planted_factor(q, theta, gain) gives the f whose expected gain (the drop in mean excess log loss,
                    KL(Bern(theta) || Bern(q)) with q clipped to [CLIP, 1 - CLIP] as PREREGISTRATION 3) is `gain`, the
                    procedure PREREGISTRATION 6 fixes on development ("the value giving an expected gain of 2 delta
                    over C1"). The gain is increasing in f on [0, 1], so bisection finds it.
  V5 / V6 no-op     the world side of a no-op is identity: every arm of an instance is handed the same readings, shown
                    by draws.evidence_digest; planted(world, q, 0) is q exactly.
  control material  the wrong-scope permutation (a derangement of the profiled scopes) and the canary of each instance
                    are drawn with the instance (draws.draw, truth["control"]); wrong_scope(world) and canary(world)
                    read them.
"""
from __future__ import annotations

import math

from .draws import World, true_probabilities

CLIP = 1e-3            # PREREGISTRATION 3: the arm's probability is clipped to [0.001, 0.999]
BISECTION_STEPS = 80


def _clip(q: float) -> float:
    return min(1 - CLIP, max(CLIP, q))


def excess(theta: float, q: float) -> float:
    """KL(Bern(theta) || Bern(q)) in nats, q clipped."""
    q = _clip(q)
    out = 0.0
    if theta > 0:
        out += theta * math.log(theta / q)
    if theta < 1:
        out += (1 - theta) * math.log((1 - theta) / (1 - q))
    return out


def blend(q, theta, factor: float) -> list[float]:
    """(1 - factor) q + factor theta, reading by reading; factor 0 returns q exactly."""
    if not 0 <= factor <= 1:
        raise ValueError("the blend factor lies in [0, 1]")
    q, theta = list(q), list(theta)
    if len(q) != len(theta):
        raise ValueError("one prediction per reading")
    if factor == 0:
        return [float(v) for v in q]
    return [(1 - factor) * a + factor * b for a, b in zip(q, theta)]


def planted(world: World, q, factor: float) -> list[float]:
    """The planted-gain arm's predictions on a world, from C1's predictions q (one per reading)."""
    return blend(q, true_probabilities(world), factor)


def expected_gain(q, theta, factor: float) -> float:
    """Mean excess log loss of q minus that of the blend: the expected gain of the planted arm over C1."""
    q, theta = list(q), list(theta)
    b = blend(q, theta, factor)
    return math.fsum(excess(t, a) - excess(t, c) for t, a, c in zip(theta, q, b)) / len(q)


def planted_factor(q, theta, gain: float) -> float:
    """The blend factor in (0, 1] whose expected gain is `gain` (ValueError when even factor 1 gives less)."""
    q, theta = list(q), list(theta)
    if not q or gain <= 0:
        raise ValueError("a planted gain is positive and needs predictions")
    if expected_gain(q, theta, 1.0) < gain:
        raise ValueError("even the truth itself gains less than that over these predictions")
    lo, hi = 0.0, 1.0
    for _ in range(BISECTION_STEPS):
        mid = (lo + hi) / 2
        if expected_gain(q, theta, mid) < gain:
            lo = mid
        else:
            hi = mid
    return hi


def wrong_scope(world: World) -> dict:
    """The W arm's permutation: each profiled scope's root mapped to the root whose counts it is fed (no fixed point)."""
    return dict(world.truth["control"]["permutation"])


def canary(world: World) -> str:
    return world.truth["control"]["canary"]


__all__ = ["CLIP", "blend", "canary", "excess", "expected_gain", "planted", "planted_factor", "wrong_scope"]
