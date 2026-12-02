"""Statistics of the MCS looks (.omc/research/mcs/evaluation.md sections 5 and 6; critique.md section C). Standard
library and numpy only: no scipy. Every function checks its inputs and raises ValueError (TypeError for a wrong kind
of argument) with a plain sentence; tests/acceptance/test_mcs_stats.py has a hand-computed case for each.

Paired design. The unit is one world instance; an arm's figure on an instance is compared with another arm's figure
on the SAME instance (paired_differences), and only the per-instance differences d_i are analysed. Sums use
math.fsum, so a result does not depend on the order the instances came in, and a no-op arm gives exactly 0.

  summary                   n, mean, sd (n - 1), standard error
  t_cdf, t_quantile         Student t, computed here (regularized incomplete beta by continued fraction, inverted by
                            bisection to double precision); checked against tabulated values for df 2..200
  t_bounds                  mean -/+ t * se; side "two", "lower" or "upper" (an open side is -inf / +inf)
  bootstrap_bounds          percentile or BCa bound of the mean, resampling instances with a seeded generator
  conservative_bounds       the more conservative of t and BCa in each direction (evaluation.md 6.3: fixed here,
                            not chosen after seeing which is wider)
  paired_power              exact power of the paired t test (non-central t, both tails when two-sided)
  minimum_detectable_effect the effect, in within-pair sd, detected with the given power: MDE = k * sigma_d
  instances_needed          the inverse: the fewest instances for a given effect / sigma_d
  gain_power                the probability a gain is shown as the verdict needs it: lower bound above 0 AND
                            estimate at least the minimum useful size
  instances_for_gain        n of one gain comparison: powered at 2 delta, spread 1.2 sd (critique2.md CRITICAL 3)
  superiority, non_inferiority   one-sided tests against an absolute margin
  split_alpha, look_alphas, next_look_alpha   Bonferroni across confirmatory comparisons; first look and one re-look;
                            every open line of the ledger spends a look's level
  excess_log_loss           the primary outcome: mean KL(Bern(theta) || Bern(q)), reading- or stream-weighted
  bootstrap_seed            a look's bootstrap seed from its 32-byte seed
  ratio_of_sums, ratio_bounds   rates from counts: ratio of sums; the more conservative of the linearised t bound
                            and the paired cluster bootstrap over instances; "no bound" when too few instances carry
                            the rate or too many resamples had to be drawn again
  fm_bound                  the false-move share's Clopper-Pearson bound on effective counts
  p1_instances, projected_bound, projected_holm, projected_admissibility
                            P1's admissibility projected from the confirmation split to the look's sizes
  holm_lower_bounds         Holm's step-down on one-sided lower bounds (the per-family harm condition)
  log_loss, clipped_count, brier, murphy, calibration_error, risk_coverage   proper scores and calibration
  average_incremental_accuracy, backward_transfer, forward_transfer, forgetting, recovery_time, restricted_mean
                            continual learning from a task-by-time accuracy matrix

The minimum detectable effect (two-sided 0.05, power 0.8) is k = 3.2640, 1.6820, 0.9960, 0.6604, 0.4543 within-pair
sd at n = 3, 5, 10, 20, 40: the draft's 3.26 / 1.68 / 1.00 / 0.66 / 0.45 are right to the two decimals they give
(the tests reproduce them).
"""
from __future__ import annotations

from collections.abc import Mapping
import hashlib
import math
import re
from statistics import NormalDist

import numpy as np

CLIP = 1e-3                    # log loss: forecasts clipped to [CLIP, 1 - CLIP] (evaluation.md 5.4)
FAMILY_ALPHA = 0.05            # the family-wise level across confirmatory comparisons (evaluation.md 6.4)
CONFIRMATORY = 4               # confirmatory primaries (mechanisms b, c, d, f)
PER_COMPARISON = 0.0125        # FAMILY_ALPHA / CONFIRMATORY
FIRST_LOOK = 0.01              # a first sealed look at one mechanism
RELOOK = 0.0025                # the single re-look: PER_COMPARISON - FIRST_LOOK
RESAMPLES = 10_000             # bootstrap resamples of instances (evaluation.md 6.3)
SPREAD_FACTOR = 1.2            # n is computed for a spread 1.2 times the development estimate (PREREGISTRATION 7)
POWERED_AT = 2.0               # gains are powered at 2 delta (critique2.md CRITICAL 3)
REDRAW_LIMIT = 0.05            # PREREGISTRATION 9, Correction 13: more resamples drawn again than this share: no bound
MIN_POSITIVE = 2               # PREREGISTRATION 9, Correction 13: instances with a positive denominator, per arm
FM_ALPHA = 0.05                # PREREGISTRATION 7: FM's bound is one-sided 0.95
PROJECTED_ALPHA = 0.05         # PREREGISTRATION 8, Correction 30: P1's projected bounds are one-sided 0.05
REPLICATION = re.compile(r"-R[0-9]+$")     # a replication look's name ends in -R1, -R2, ...

_NORMAL = NormalDist()
_SIDES = ("two", "lower", "upper")
_ERFC = np.frompyfunc(math.erfc, 1, 1)
_GL_X, _GL_W = np.polynomial.legendre.leggauss(16)


# ---- input checks ----------------------------------------------------------------------------------------------------

def _values(x, name: str, *, min_n: int = 1) -> np.ndarray:
    if isinstance(x, (str, bytes, Mapping)):
        raise TypeError(f"{name} must be a sequence of numbers, not a {type(x).__name__}")
    try:
        a = np.asarray(x, dtype=float)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be numbers") from None
    if a.ndim != 1:
        raise ValueError(f"{name} must be a flat sequence of numbers")
    if a.size < min_n:
        raise ValueError(f"{name} needs at least {min_n} value{'' if min_n == 1 else 's'}, got {a.size}")
    if not np.all(np.isfinite(a)):
        raise ValueError(f"{name} has a value that is not a finite number")
    return a


def _probabilities(p, name: str = "p") -> np.ndarray:
    a = _values(p, name)
    if np.any((a < 0) | (a > 1)):
        raise ValueError(f"{name} must lie between 0 and 1")
    return a


def _outcomes(y, n: int, name: str = "y") -> np.ndarray:
    a = _values(y, name)
    if a.size != n:
        raise ValueError(f"{name} has {a.size} values for {n} forecasts")
    if np.any((a != 0) & (a != 1)):
        raise ValueError(f"{name} must be 0 or 1")
    return a


def _fraction(x, name: str) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise TypeError(f"{name} must be a number")
    x = float(x)
    if not 0.0 < x < 1.0:
        raise ValueError(f"{name} must lie strictly between 0 and 1, got {x}")
    return x


def _count(x, name: str, minimum: int) -> int:
    if isinstance(x, bool) or not isinstance(x, (int, np.integer)):
        raise TypeError(f"{name} must be a whole number")
    if x < minimum:
        raise ValueError(f"{name} must be at least {minimum}, got {x}")
    return int(x)


def _side(side: str) -> str:
    if side not in _SIDES:
        raise ValueError(f"side must be one of {', '.join(_SIDES)}, got {side!r}")
    return side


def _sides(sides) -> int:
    if sides not in (1, 2) or isinstance(sides, bool):
        raise ValueError(f"sides must be 1 or 2, got {sides!r}")
    return int(sides)


def _mean(a: np.ndarray) -> float:
    return math.fsum(a.tolist()) / a.size


# ---- paired differences ----------------------------------------------------------------------------------------------

def paired_differences(candidate: Mapping, comparator: Mapping) -> np.ndarray:
    """candidate[i] - comparator[i] for every instance i, in sorted instance order. Both mappings are {instance id:
    the arm's figure on that instance}. An instance present in one arm only is refused: dropping it would be a
    selection the verdict cannot see."""
    if not isinstance(candidate, Mapping) or not isinstance(comparator, Mapping):
        raise TypeError("both arms must be mappings of instance id to the arm's figure on that instance")
    one_side = sorted(map(str, set(candidate) ^ set(comparator)))
    if one_side:
        raise ValueError(f"instances present in one arm only: {', '.join(one_side[:5])}"
                         f"{' ...' if len(one_side) > 5 else ''}; the comparison is on common instances")
    if not candidate:
        raise ValueError("no instances")
    try:
        keys = sorted(candidate)
    except TypeError:
        raise ValueError("instance ids must be of one sortable kind") from None
    return _values([candidate[k] for k in keys], "the candidate's figures") - _values([comparator[k] for k in keys],
                                                                                   "the comparator's figures")


def summary(d) -> dict:
    """n, mean, sd (divisor n - 1) and standard error (sd / sqrt(n)) of the paired differences."""
    a = _values(d, "differences", min_n=2)
    mean = _mean(a)
    sd = math.sqrt(math.fsum(((a - mean) ** 2).tolist()) / (a.size - 1))
    return {"n": int(a.size), "mean": mean, "sd": sd, "se": sd / math.sqrt(a.size)}


# ---- Student t -------------------------------------------------------------------------------------------------------

def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction of the incomplete beta function (modified Lentz; Numerical Recipes 6.4)."""
    tiny, eps = 1e-300, 1e-16
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 100_000):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        step = d * c
        h *= step
        if abs(step - 1.0) < eps:
            return h
    raise ArithmeticError("the incomplete beta continued fraction did not converge")


def _betainc(a: float, b: float, x: float, y: float) -> float:
    """Regularized incomplete beta I_x(a, b); y = 1 - x is passed separately so that neither loses digits."""
    if x <= 0.0:
        return 0.0
    if y <= 0.0:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(y))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, y) / b


def _t_tail(x: float, df: float) -> float:
    """P(T > x) for x >= 0."""
    if x > 1e150:
        return 0.0
    xx = x * x
    return 0.5 * _betainc(df / 2.0, 0.5, df / (df + xx), xx / (df + xx))


def _df(df) -> float:
    if isinstance(df, bool) or not isinstance(df, (int, float, np.integer, np.floating)):
        raise TypeError("df must be a number")
    df = float(df)
    if not (math.isfinite(df) and df > 0):
        raise ValueError(f"df must be a positive finite number, got {df}")
    return df


def t_cdf(x: float, df: float) -> float:
    """P(T <= x) for Student's t with df degrees of freedom."""
    df = _df(df)
    x = float(x)
    if not math.isfinite(x):
        raise ValueError("x must be a finite number")
    tail = _t_tail(abs(x), df)
    return 1.0 - tail if x >= 0 else tail


def t_quantile(p: float, df: float) -> float:
    """The x with P(T <= x) = p (Student's t, df degrees of freedom), to double precision by bisection on the
    upper tail, which is computed directly (so p close to 1 keeps its digits)."""
    p = _fraction(p, "p")
    df = _df(df)
    if p == 0.5:
        return 0.0
    tail = p if p < 0.5 else 1.0 - p
    lo, hi = 0.0, 1.0
    while _t_tail(hi, df) > tail:
        lo, hi = hi, hi * 2.0
    for _ in range(400):
        mid = 0.5 * (lo + hi)
        if mid in (lo, hi):
            break
        if _t_tail(mid, df) > tail:
            lo = mid
        else:
            hi = mid
    x = 0.5 * (lo + hi)
    return x if p > 0.5 else -x


def _levels(level: float, side: str) -> tuple[float | None, float | None]:
    """The probabilities of the lower and upper bound (None = open side)."""
    level = _fraction(level, "level")
    side = _side(side)
    if side == "two":
        return (1.0 - level) / 2.0, (1.0 + level) / 2.0
    return (1.0 - level, None) if side == "lower" else (None, level)


def t_bounds(d, level: float = 0.95, side: str = "two") -> tuple[float, float]:
    """Student-t bounds of the mean paired difference: (lower, upper). side "two" gives the central interval at
    `level`; "lower" (or "upper") gives a one-sided bound at confidence `level`, the other side open (-inf / +inf)."""
    s = summary(d)
    low_p, high_p = _levels(level, side)
    df = s["n"] - 1
    lower = s["mean"] - t_quantile(1.0 - low_p, df) * s["se"] if low_p is not None else -math.inf
    upper = s["mean"] + t_quantile(high_p, df) * s["se"] if high_p is not None else math.inf
    return lower, upper


def bootstrap_bounds(d, level: float = 0.95, side: str = "two", *, method: str = "bca",
                     resamples: int = RESAMPLES, seed: int = 0) -> tuple[float, float]:
    """Bootstrap bounds of the mean paired difference, resampling instances with numpy's default generator seeded
    with `seed`. The values are sorted first, so the result does not depend on the instances' order.

    method "percentile": the bounds are quantiles (numpy's linear rule) of the resampled means at the levels of
    t_bounds. method "bca" (Efron 1987): each level a is moved to Phi(z0 + (z0 + z_a) / (1 - acc (z0 + z_a))), with
    z0 = Phi^-1(share of resampled means below the observed mean, ties counting one half; kept inside [0.5/B,
    1 - 0.5/B]) and acc the jackknife acceleration sum(u^3) / (6 sum(u^2)^1.5), u_i = mean of the leave-one-out
    means minus the i-th. All differences equal: both bounds are that value."""
    if method not in ("bca", "percentile"):
        raise ValueError(f"method must be 'bca' or 'percentile', got {method!r}")
    resamples = _count(resamples, "resamples", 100)
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)):
        raise TypeError("seed must be a whole number")
    a = np.sort(_values(d, "differences", min_n=2))
    low_p, high_p = _levels(level, side)
    n, mean = a.size, _mean(a)
    if np.all(a == a[0]):
        return (mean if low_p is not None else -math.inf), (mean if high_p is not None else math.inf)
    rng = np.random.default_rng(seed)
    means = np.empty(resamples)
    chunk = max(1, 2_000_000 // n)
    for start in range(0, resamples, chunk):
        m = min(chunk, resamples - start)
        means[start:start + m] = a[rng.integers(0, n, size=(m, n))].mean(axis=1)
    means.sort()

    def at(p):
        if method == "bca":
            below = (np.count_nonzero(means < mean) + 0.5 * np.count_nonzero(means == mean)) / resamples
            z0 = _NORMAL.inv_cdf(min(max(below, 0.5 / resamples), 1.0 - 0.5 / resamples))
            loo = (math.fsum(a.tolist()) - a) / (n - 1)
            u = _mean(loo) - loo
            den = 6.0 * math.fsum((u ** 2).tolist()) ** 1.5
            acc = math.fsum((u ** 3).tolist()) / den if den > 0 else 0.0
            z = _NORMAL.inv_cdf(p)
            p = _NORMAL.cdf(z0 + (z0 + z) / (1.0 - acc * (z0 + z)))
        return float(np.quantile(means, p))

    return (at(low_p) if low_p is not None else -math.inf), (at(high_p) if high_p is not None else math.inf)


def conservative_bounds(d, level: float = 0.95, side: str = "two", *, resamples: int = RESAMPLES,
                        seed: int = 0) -> tuple[float, float]:
    """The lower of the t and BCa lower bounds and the higher of their upper bounds (evaluation.md 6.3). Always
    contains the mean, because the t bounds do."""
    t_low, t_high = t_bounds(d, level, side)
    b_low, b_high = bootstrap_bounds(d, level, side, method="bca", resamples=resamples, seed=seed)
    return min(t_low, b_low), max(t_high, b_high)


def _bounds(d, level: float, side: str, method: str, resamples: int, seed: int) -> tuple[float, float]:
    if method == "t":
        return t_bounds(d, level, side)
    if method in ("bca", "percentile"):
        return bootstrap_bounds(d, level, side, method=method, resamples=resamples, seed=seed)
    if method == "conservative":
        return conservative_bounds(d, level, side, resamples=resamples, seed=seed)
    raise ValueError(f"method must be 't', 'bca', 'percentile' or 'conservative', got {method!r}")


# ---- power and minimum detectable effect -----------------------------------------------------------------------------

def _chi_nodes(df: int) -> tuple[np.ndarray, np.ndarray]:
    """Quadrature nodes s and weights (density included) for s = sqrt(chi2_df / df): 64 panels of 16-point
    Gauss-Legendre over mean -/+ 10 / sqrt(df) (cut at 0), where the density is f(s) = 2 (df/2)^(df/2) /
    Gamma(df/2) s^(df-1) exp(-df s^2 / 2). The mass left out is below 1e-20 for every df >= 1."""
    half = 10.0 / math.sqrt(df)
    edges = np.linspace(max(0.0, 1.0 - half), 1.0 + half, 65)
    mid, width = (edges[:-1] + edges[1:]) / 2.0, (edges[1:] - edges[:-1]) / 2.0
    s = (mid[:, None] + width[:, None] * _GL_X[None, :]).ravel()
    w = (width[:, None] * _GL_W[None, :]).ravel()
    log_f = (math.log(2.0) + (df / 2.0) * math.log(df / 2.0) - math.lgamma(df / 2.0) + (df - 1) * np.log(s)
             - df * s * s / 2.0)
    return s, w * np.exp(log_f)


def _phi(x: np.ndarray) -> np.ndarray:
    return 0.5 * _ERFC(-x / math.sqrt(2.0)).astype(float)


def paired_power(effect: float, n: int, alpha: float, sides: int = 2) -> float:
    """Power of the paired t test on n instances at level alpha when the true mean difference is `effect` within-pair
    standard deviations. Exact: the statistic is non-central t with n - 1 degrees of freedom and non-centrality
    effect * sqrt(n), and P(T' > c) = E[Phi(effect sqrt(n) - c S)], S = sqrt(chi2 / df), integrated numerically
    (_chi_nodes). Two-sided counts both rejection tails (R's power.t.test(strict = TRUE)); one-sided, the upper."""
    if isinstance(effect, bool) or not isinstance(effect, (int, float)) or not math.isfinite(effect):
        raise ValueError("effect must be a finite number (the mean difference over the within-pair sd)")
    n = _count(n, "n", 2)
    alpha = _fraction(alpha, "alpha")
    sides = _sides(sides)
    df = n - 1
    ncp = float(effect) * math.sqrt(n)
    c = t_quantile(1.0 - alpha / sides, df)
    s, w = _chi_nodes(df)
    value = float(np.sum(w * _phi(ncp - c * s)))
    if sides == 2:
        value += float(np.sum(w * _phi(-ncp - c * s)))
    return min(1.0, max(0.0, value))


def _target_power(power: float, alpha: float) -> float:
    power = _fraction(power, "power")
    if power <= alpha:
        raise ValueError(f"power must exceed alpha ({alpha}): at effect 0 the test already rejects that often")
    return power


def minimum_detectable_effect(n: int, alpha: float, power: float = 0.8, sides: int = 2) -> float:
    """k such that a true effect of k within-pair sd is detected with probability `power` by the paired t test on n
    instances at level alpha (MDE = k * sigma_d). Solved by bisection on paired_power, which rises with the
    effect; exact to about 1e-9."""
    alpha = _fraction(alpha, "alpha")
    power = _target_power(power, alpha)
    n = _count(n, "n", 2)
    sides = _sides(sides)
    lo, hi = 0.0, 1.0
    while paired_power(hi, n, alpha, sides) < power:
        lo, hi = hi, hi * 2.0
        if hi > 1e6:
            raise ArithmeticError("no effect reaches that power")
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if paired_power(mid, n, alpha, sides) < power:
            lo = mid
        else:
            hi = mid
    return hi


def instances_needed(effect: float, alpha: float, power: float = 0.8, sides: int = 2, *,
                     n_max: int = 1_000_000) -> int:
    """The fewest instances (at least 2) at which the paired t test detects `effect` within-pair sd with
    probability at least `power` (the inverse of minimum_detectable_effect)."""
    if isinstance(effect, bool) or not isinstance(effect, (int, float)) or not (math.isfinite(effect) and effect > 0):
        raise ValueError("effect must be a positive finite number (the mean difference over the within-pair sd)")
    alpha = _fraction(alpha, "alpha")
    power = _target_power(power, alpha)
    sides = _sides(sides)
    n_max = _count(n_max, "n_max", 2)
    if paired_power(effect, 2, alpha, sides) >= power:
        return 2
    lo, hi = 2, 4
    while paired_power(effect, hi, alpha, sides) < power:
        if hi >= n_max:
            raise ValueError(f"more than n_max = {n_max} instances would be needed")
        lo, hi = hi, min(hi * 2, n_max)
    while hi - lo > 1:                       # power at lo is short, at hi enough
        mid = (lo + hi) // 2
        if paired_power(effect, mid, alpha, sides) < power:
            lo = mid
        else:
            hi = mid
    return hi


def gain_power(effect: float, minimum: float, n: int, alpha: float, sides: int = 2) -> float:
    """The probability that a gain is SHOWN as the verdict requires it: the lower bound of the paired t test is above
    0 (level alpha; two-sided alpha means the one-sided bound at alpha / 2) AND the estimate is at least the minimum
    useful size. `effect` is the true mean difference and `minimum` the minimum useful size, both in within-pair
    standard deviations. With the mean d = sigma (effect + Z / sqrt(n)) and the sd s = sigma S, S = sqrt(chi2 / df)
    independent of Z, the two events are Z > c S - effect sqrt(n) and Z >= (minimum - effect) sqrt(n), so

        P = E_S[ Phi( effect sqrt(n) - max(c S, minimum sqrt(n)) ) ],   c = t quantile at 1 - alpha / sides,

    integrated as paired_power is. At effect = minimum the second event alone has probability exactly 1/2, so a
    test powered at the minimum useful size shows the gain at most half the time (critique2.md CRITICAL 3)."""
    for value, what in ((effect, "effect"), (minimum, "minimum")):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{what} must be a finite number (in within-pair sd)")
    if minimum < 0:
        raise ValueError("the minimum useful size cannot be negative")
    n = _count(n, "n", 2)
    alpha = _fraction(alpha, "alpha")
    c = t_quantile(1.0 - alpha / _sides(sides), n - 1)
    s, w = _chi_nodes(n - 1)
    root = math.sqrt(n)
    value = float(np.sum(w * _phi(effect * root - np.maximum(c * s, minimum * root))))
    return min(1.0, max(0.0, value))


def instances_for_gain(delta: float, sd: float, alpha: float = FIRST_LOOK, power: float = 0.8, *,
                       factor: float = SPREAD_FACTOR, powered_at: float = POWERED_AT) -> int:
    """n for one gain comparison of a look: the fewest instances at which the paired t test (two-sided `alpha`)
    detects a true gain of powered_at x delta with probability `power`, the spread taken as factor x sd (sd: the
    development estimate of the per-instance paired differences' standard deviation). That is
    instances_needed(powered_at delta / (factor sd), alpha, power); it uses the variance only, never a mean.

    Why 2 delta: the verdict also needs the estimate to reach delta, and gain_power shows that powering at delta
    gives at most 1/2. At sd = 0.02 and delta = 0.005: powered at delta, n = 273 and the gain is shown with
    probability below 1/2 at a true gain of delta; powered at 2 delta, n = 71 and gain_power(2 m, m, 71, 0.01) =
    0.80 at a true gain of 2 delta (m = delta / (1.2 sd)): the estimate reaches delta with probability
    Phi(sqrt(71) m) = 0.96, and the conjunction loses almost nothing because a lower bound above 0 at this n
    already needs an estimate above delta unless the sample sd is unusually small."""
    for value, what in ((delta, "delta"), (sd, "sd"), (factor, "factor"), (powered_at, "powered_at")):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not (math.isfinite(value) and value > 0):
            raise ValueError(f"{what} must be a positive finite number")
    return instances_needed(powered_at * delta / (factor * sd), alpha, power)


# ---- tests against an absolute margin --------------------------------------------------------------------------------

def _test(d, alpha: float, margin: float, threshold: float, method: str, resamples: int, seed: int) -> dict:
    alpha = _fraction(alpha, "alpha")
    if alpha >= 0.5:
        raise ValueError("alpha of a one-sided test must be below 0.5")
    lower, _ = _bounds(d, 1.0 - alpha, "lower", method, resamples, seed)
    _, upper = _bounds(d, 1.0 - alpha, "upper", method, resamples, seed)
    a = _values(d, "differences", min_n=2)
    return {"estimate": _mean(a), "lower": lower, "upper": upper, "margin": margin, "alpha": alpha,
            "n": int(a.size), "method": method, "passed": bool(lower > threshold)}


def _margin(margin, *, positive: bool) -> float:
    if isinstance(margin, bool) or not isinstance(margin, (int, float)) or not math.isfinite(margin):
        raise ValueError("margin must be a finite number")
    if positive and margin <= 0:
        raise ValueError("a non-inferiority margin must be positive (the largest loss tolerated)")
    if not positive and margin < 0:
        raise ValueError("a superiority margin must be 0 or positive")
    return float(margin)


def superiority(d, alpha: float, margin: float = 0.0, *, method: str = "conservative", resamples: int = RESAMPLES,
                seed: int = 0) -> dict:
    """H0: mean difference <= margin against H1: above it. `d` is oriented so that positive is better for the
    candidate. Passed when the one-sided lower bound at 1 - alpha is above the margin. lower and upper are the two
    one-sided bounds at 1 - alpha; method "conservative" (the default), "t", "bca" or "percentile"."""
    margin = _margin(margin, positive=False)
    return _test(d, alpha, margin, margin, method, resamples, seed)


def non_inferiority(d, alpha: float, margin: float, *, method: str = "conservative", resamples: int = RESAMPLES,
                    seed: int = 0) -> dict:
    """H0: mean difference <= -margin (the candidate loses more than the margin) against H1: it loses less. `d`
    oriented positive-is-better; margin > 0 in the metric's own units. Passed when the one-sided lower bound at
    1 - alpha is above -margin."""
    margin = _margin(margin, positive=True)
    return _test(d, alpha, margin, -margin, method, resamples, seed)


# ---- the look's own statistics (PREREGISTRATION 3, 9; EVALUATION_PLAN 7.1, 8.3, 8.4) ------------------------------

def excess_log_loss(theta, q, streams=None, eps: float = CLIP) -> float:
    """The primary outcome (PREREGISTRATION 3, EVALUATION_PLAN 7.1), in nats per reading: the mean over readings of
    KL(Bern(theta_t) || Bern(q_t)) = theta ln(theta / q) + (1 - theta) ln((1 - theta) / (1 - q)), with theta_t the
    generator's true probability that the corrected reading is 1 and q_t the arm's predictive probability clipped
    to [eps, 1 - eps] (eps = CLIP = 0.001; clipped_count says how many were moved). A term with theta exactly 0 or 1
    keeps only its other half (0 ln 0 = 0). theta is never clipped.

    Reading-weighted by default: every reading passed counts once (the caller passes an instance's scored readings
    in cycles 1 to 100). `streams` (one label per reading, e.g. the scope's root) gives the stream-weighted variant
    instead: the mean over streams of each stream's own mean."""
    t = _probabilities(theta, "theta")
    a = _probabilities(q, "q")
    if a.size != t.size:
        raise ValueError(f"q has {a.size} values for {t.size} true probabilities")
    if isinstance(eps, bool) or not isinstance(eps, (int, float)) or not 0 < eps < 0.5:
        raise ValueError("eps must lie strictly between 0 and 0.5")
    c = np.clip(a, eps, 1.0 - eps)
    with np.errstate(divide="ignore", invalid="ignore"):
        one = np.where(t > 0, t * np.log(t / c), 0.0)
        zero = np.where(t < 1, (1.0 - t) * np.log((1.0 - t) / (1.0 - c)), 0.0)
    kl = one + zero
    if streams is None:
        return _mean(kl)
    if isinstance(streams, (str, bytes, Mapping)):
        raise TypeError("streams must be a sequence of labels, one per reading")
    labels = list(streams)
    if len(labels) != t.size:
        raise ValueError(f"streams has {len(labels)} labels for {t.size} readings")
    by: dict = {}
    for label, value in zip(labels, kl.tolist()):
        by.setdefault(label, []).append(value)
    return math.fsum(math.fsum(v) / len(v) for v in by.values()) / len(by)


def bootstrap_seed(look_seed: bytes) -> int:
    """The bootstrap seed of a look (PREREGISTRATION 9, EVALUATION_PLAN 8.3): the first 8 bytes, big-endian, of
    SHA-256(look seed || 'bootstrap'), the look seed being the 32 bytes of seal.derive_seed."""
    if not isinstance(look_seed, bytes) or len(look_seed) != 32:
        raise ValueError("a look's seed is 32 bytes")
    return int.from_bytes(hashlib.sha256(look_seed + b"bootstrap").digest()[:8], "big")


def _counts(arm, name: str, width: int = 2) -> dict:
    if not isinstance(arm, Mapping) or not arm:
        raise TypeError(f"{name} must be a non-empty mapping of instance id to a pair of counts")
    out = {}
    for key, pair in arm.items():
        if isinstance(pair, (str, bytes, Mapping)) or not hasattr(pair, "__len__") or len(pair) != width:
            raise ValueError(f"{name}: instance {key} is not a pair of counts")
        n, d = _values(list(pair), f"{name}: instance {key}")
        if n < 0 or d < 0:
            raise ValueError(f"{name}: instance {key} has a negative count")
        out[key] = (float(n), float(d))
    return out


def _paired_counts(candidate, comparator) -> tuple[np.ndarray, np.ndarray | None]:
    """(candidate counts as an n x 2 array, the comparator's or None), in sorted instance order."""
    cand = _counts(candidate, "the candidate's counts")
    comp = None if comparator is None else _counts(comparator, "the comparator's counts")
    if comp is not None:
        one_side = sorted(map(str, set(cand) ^ set(comp)))
        if one_side:
            raise ValueError(f"instances present in one arm only: {', '.join(one_side[:5])}"
                             f"{' ...' if len(one_side) > 5 else ''}; the comparison is on common instances")
    try:
        keys = sorted(cand)
    except TypeError:
        raise ValueError("instance ids must be of one sortable kind") from None
    return np.array([cand[k] for k in keys]), (None if comp is None else np.array([comp[k] for k in keys]))


def _ratio(a: np.ndarray) -> float:
    den = math.fsum(a[:, 1].tolist())
    return math.fsum(a[:, 0].tolist()) / den if den > 0 else math.nan


def ratio_of_sums(candidate: Mapping, comparator: Mapping | None = None) -> float:
    """A rate from counts (PREREGISTRATION 9): sum of numerators / sum of denominators over instances; with a
    comparator, the candidate's ratio minus the comparator's on the same instances. Each arm maps instance id to
    (numerator, denominator); an instance with (0, 0) contributes nothing (e.g. no abrupt change, Plan 7.2). NaN when
    an arm's denominators sum to 0."""
    a, b = _paired_counts(candidate, comparator)
    return _ratio(a) - (0.0 if b is None else _ratio(b))


def _linearised(arm: np.ndarray) -> np.ndarray:
    """z_i = (a_i - R b_i) / mean(b), R = sum(a) / sum(b) (PREREGISTRATION 9, Correction 12)."""
    return (arm[:, 0] - _ratio(arm) * arm[:, 1]) / (math.fsum(arm[:, 1].tolist()) / arm.shape[0])


def _linearised_bounds(pairs: list, estimate: float, level: float, side: str) -> tuple[float, float]:
    """estimate -/+ t[n - 1] sd(z) / sqrt(n), z the linearised values (for two arms, the difference of theirs)."""
    z = _linearised(pairs[0]) - (_linearised(pairs[1]) if len(pairs) > 1 else 0.0)
    se = summary(z)["se"]
    low_p, high_p = _levels(level, side)
    df = z.size - 1
    lower = estimate - t_quantile(1.0 - low_p, df) * se if low_p is not None else -math.inf
    upper = estimate + t_quantile(high_p, df) * se if high_p is not None else math.inf
    return lower, upper


def _ratio_bootstrap(pairs: list, estimate: float, level: float, side: str, method: str, resamples: int, seed: int,
                     redraw_limit: float) -> tuple[float, float, int]:
    """(lower, upper, resamples drawn again); (nan, nan, r) once more than redraw_limit of the draws would be redrawn."""
    low_p, high_p = _levels(level, side)
    n = pairs[0].shape[0]
    rng = np.random.default_rng(seed)
    values: list[np.ndarray] = []
    have = redrawn = 0
    most = redraw_limit / (1.0 - redraw_limit) * resamples     # above it, redrawn / (B + redrawn) > redraw_limit
    chunk = max(1, 2_000_000 // n)
    while have < resamples:
        idx = rng.integers(0, n, size=(min(chunk, resamples - have), n))
        sums = [(arm[idx, 0].sum(axis=1), arm[idx, 1].sum(axis=1)) for arm in pairs]
        ok = np.all([den > 0 for _, den in sums], axis=0)
        with np.errstate(divide="ignore", invalid="ignore"):
            stat = sums[0][0] / sums[0][1] - (sums[1][0] / sums[1][1] if len(pairs) > 1 else 0.0)
        values.append(stat[ok])
        have += int(np.count_nonzero(ok))
        redrawn += int(ok.size - np.count_nonzero(ok))
        if redrawn > most:
            return math.nan, math.nan, redrawn
    stats_ = np.sort(np.concatenate(values)[:resamples])
    if np.all(stats_ == stats_[0]):
        return ((float(stats_[0]) if low_p is not None else -math.inf),
                (float(stats_[0]) if high_p is not None else math.inf), redrawn)
    if method == "bca":
        below = (np.count_nonzero(stats_ < estimate) + 0.5 * np.count_nonzero(stats_ == estimate)) / resamples
        z0 = _NORMAL.inv_cdf(min(max(below, 0.5 / resamples), 1.0 - 0.5 / resamples))
        loo = np.array([_ratio(np.delete(pairs[0], i, axis=0))
                        - (_ratio(np.delete(pairs[1], i, axis=0)) if len(pairs) > 1 else 0.0) for i in range(n)])
        u = _mean(loo) - loo
        den = 6.0 * math.fsum((u ** 2).tolist()) ** 1.5
        acc = math.fsum((u ** 3).tolist()) / den if den > 0 else 0.0

    def at(p):
        if method == "bca":
            z = _NORMAL.inv_cdf(p)
            p = _NORMAL.cdf(z0 + (z0 + z) / (1.0 - acc * (z0 + z)))
        return float(np.quantile(stats_, p))

    return (at(low_p) if low_p is not None else -math.inf), (at(high_p) if high_p is not None else math.inf), redrawn


def ratio_bounds(candidate: Mapping, comparator: Mapping | None = None, level: float = 0.95, side: str = "two", *,
                 method: str = "conservative", resamples: int = RESAMPLES, seed: int = 0,
                 redraw_limit: float = REDRAW_LIMIT, min_positive: int = MIN_POSITIVE) -> dict:
    """Bounds of ratio_of_sums (PREREGISTRATION 9, Corrections 12 and 13; EVALUATION_PLAN 8.3). Returns {"estimate",
    "lower", "upper", "bounded", "why", "redrawn", "drawn", "method"}.

    Two bounds, and by default ("conservative") the more conservative of them in each direction:
      t     the linearised t bound: estimate -/+ t[n - 1] sd(z) / sqrt(n), z_i = (a_i - R b_i) / mean(b) for one
            arm's rate R = sum(a) / sum(b), and for a difference of two arms the difference of their z_i;
      bca   the paired cluster bootstrap over instances: each resample draws instances with replacement (numpy's
            default generator seeded with `seed`), the SAME draw serves both arms, and the ratio is recomputed from
            the resampled sums; BCa as bootstrap_bounds (z0 from the share below the estimate, the jackknife
            acceleration of the leave-one-instance-out ratios). "percentile" is available for reports and tests.
    Instances are taken in sorted id order, so the result does not depend on the mappings' order.

    A resample in which an arm's denominators sum to 0 has no ratio; it is drawn again and counted ("redrawn"; "drawn"
    is resamples + redrawn). NO BOUND ("bounded": False, both bounds infinite, "why" saying which): the denominator is
    positive in fewer than `min_positive` instances of either arm, or more than `redraw_limit` of the resamples drawn
    had to be drawn again. Such a condition is neither met nor failed (rule.py); it is never a refusal."""
    if method not in ("conservative", "t", "bca", "percentile"):
        raise ValueError(f"method must be 'conservative', 't', 'bca' or 'percentile', got {method!r}")
    resamples = _count(resamples, "resamples", 100)
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)):
        raise TypeError("seed must be a whole number")
    redraw_limit = _fraction(redraw_limit, "redraw_limit")
    min_positive = _count(min_positive, "min_positive", 2)
    _levels(level, side)
    a, b = _paired_counts(candidate, comparator)
    pairs = [a] if b is None else [a, b]
    estimate = _ratio(a) - (0.0 if b is None else _ratio(b))
    out = {"estimate": estimate, "lower": -math.inf, "upper": math.inf, "bounded": False, "why": None,
           "redrawn": 0, "drawn": 0, "method": method}
    few = [what for arm, what in zip(pairs, ("the candidate", "the comparator"))
           if np.count_nonzero(arm[:, 1] > 0) < min_positive]
    if few:
        out["why"] = (f"{' and '.join(few)}'s denominator is positive in fewer than {min_positive} instances: no "
                      "bound (Correction 13)")
        return out
    bounds = []
    if method in ("conservative", "t"):
        bounds.append(_linearised_bounds(pairs, estimate, level, side))
    if method != "t":
        low, high, redrawn = _ratio_bootstrap(pairs, estimate, level, side, "percentile" if method == "percentile"
                                              else "bca", resamples, seed, redraw_limit)
        out["redrawn"], out["drawn"] = redrawn, resamples + redrawn
        if math.isnan(low):
            out["why"] = (f"more than {redraw_limit:g} of the resamples drawn had no ratio and were drawn again: no "
                          "bound (Correction 13)")
            return out
        bounds.append((low, high))
    out.update(lower=min(lo for lo, _ in bounds), upper=max(hi for _, hi in bounds), bounded=True)
    return out


def _beta_quantile(a: float, b: float, p: float) -> float:
    """The p quantile of Beta(a, b), a and b > 0, by bisection on the regularized incomplete beta."""
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if mid in (lo, hi):
            break
        if _betainc(a, b, mid, 1.0 - mid) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def fm_bound(counts: Mapping, alpha: float = FM_ALPHA) -> dict:
    """The bounds of the false-move share FM (PREREGISTRATION 7, Correction 1; EVALUATION_PLAN 8.3). `counts`:
    {B-correct instance: (k_i, m_i)}, m_i its scored scopes with at least one reading by cycle 100 and k_i of them
    ever revised. N = sum m_i, k = sum k_i; the worst-case design effect for scopes moving together with their
    instance gives N_eff = N^2 / sum m_i^2 (never more than the number of instances) and k_eff = k N_eff / N.
    Clopper-Pearson on the effective counts, one-sided at alpha:
      upper  the 1 - alpha quantile of Beta(k_eff + 1, N_eff - k_eff); 1 when k_eff >= N_eff; with k = 0 it is
             1 - alpha^(1 / N_eff) exactly
      lower  the alpha quantile of Beta(k_eff, N_eff - k_eff + 1); 0 when k = 0
    Returns {"estimate": k / N, "lower", "upper", "n_eff", "k_eff", "units": N, "revised": k}. FM holds when upper is
    at most the margin and is breached when lower is above it (a budget condition of rule.py, direction "lower")."""
    alpha = _fraction(alpha, "alpha")
    if not isinstance(counts, Mapping) or not counts:
        raise TypeError("counts must be a non-empty mapping of instance to (revised scopes, scopes)")
    k_i, m_i = [], []
    for key, pair in counts.items():
        if isinstance(pair, (str, bytes, Mapping)) or not hasattr(pair, "__len__") or len(pair) != 2:
            raise ValueError(f"instance {key}: (revised scopes, scopes) is a pair of whole numbers")
        k, m = (_count(x, f"instance {key}: a count", 0) for x in pair)
        if k > m:
            raise ValueError(f"instance {key}: {k} revised scopes of {m}")
        k_i.append(k)
        m_i.append(m)
    n, k = sum(m_i), sum(k_i)
    if n == 0:
        raise ValueError("no scope with a reading: the share has no unit")
    n_eff = n * n / sum(m * m for m in m_i)
    k_eff = k * n_eff / n
    if k_eff >= n_eff:
        upper = 1.0
    elif k == 0:
        upper = 1.0 - alpha ** (1.0 / n_eff)
    else:
        upper = _beta_quantile(k_eff + 1.0, n_eff - k_eff, 1.0 - alpha)
    lower = 0.0 if k == 0 else _beta_quantile(k_eff, n_eff - k_eff + 1.0, alpha)
    return {"estimate": k / n, "lower": lower, "upper": upper, "n_eff": n_eff, "k_eff": k_eff, "units": n,
            "revised": k}


def holm_lower_bounds(differences: Mapping, threshold: float, alpha: float, *, method: str = "conservative",
                      resamples: int = RESAMPLES, seed: int = 0) -> dict:
    """Holm's step-down (EVALUATION_PLAN 8.4, the per-family harm condition FAMH of 9.2) on one-sided lower bounds.
    `differences`: {family: paired differences}, oriented so that a larger value is the harm tested for (FAMH: M1's
    loss minus C1's per instance); the hypothesis of family j is "its mean is at most `threshold`".

    With m families: every family not yet shown is judged by its lower bound at confidence 1 - alpha / k, k the
    number of families not yet shown (k = m at the first step); every family whose bound is above `threshold` is
    shown; repeat with the new k until a step shows none. This is Holm's procedure for any bound that widens as its
    level rises. Returns {family: {"lower": its Holm-adjusted lower bound (the bound at the last level it was judged
    at), "alpha": that level, "above": shown}}. method as superiority ("conservative" by default)."""
    if not isinstance(differences, Mapping) or not differences:
        raise TypeError("differences must be a non-empty mapping of family to paired differences")
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not math.isfinite(threshold):
        raise ValueError("threshold must be a finite number")
    alpha = _fraction(alpha, "alpha")
    if alpha >= 0.5:
        raise ValueError("alpha of a one-sided bound must be below 0.5")
    out: dict = {}
    left = list(differences)
    while left:
        level = alpha / len(left)
        shown = []
        for name in left:
            lower, _ = _bounds(differences[name], 1.0 - level, "lower", method, resamples, seed)
            out[name] = {"lower": lower, "alpha": level, "above": bool(lower > threshold)}
            if out[name]["above"]:
                shown.append(name)
        if not shown:
            break
        left = [name for name in left if name not in shown]
    return out


def p1_instances(n_mixed: int, n_sparse: int, *, b_correct: int = 120, b_homogeneous: int = 20,
                 small: int = 10, small_families: int = 9) -> dict:
    """The number of instances each condition of P1's admissibility has in the look (PREREGISTRATION 8, the table of
    Correction 30; EVALUATION_PLAN 10.2): FA, Q, CW, R1 on B-mixed and B-sparse; DD, REC, T on B-mixed; SP on
    B-sparse; MC on B-correct (120, Correction 2); HOM on B-homogeneous (20); MIS on the nine small families pooled
    (90); FAMH per small family (10, with Holm over the nine)."""
    n_mixed, n_sparse = _count(n_mixed, "n_mixed", 2), _count(n_sparse, "n_sparse", 2)
    return {**{c: n_mixed + n_sparse for c in ("FA", "Q", "CW", "R1")}, **{c: n_mixed for c in ("DD", "REC", "T")},
            "SP": n_sparse, "MC": b_correct, "HOM": b_homogeneous, "MIS": small * small_families, "FAMH": small}


def projected_bound(estimate: float, sd: float, instances: int, alpha: float = PROJECTED_ALPHA) -> float:
    """P1's one-sided bound projected to the look (Correction 30): the confirmation estimate less t x sd / sqrt(n),
    t the 1 - alpha quantile of Student's t at n - 1 degrees of freedom and n the instances the condition has in the
    look; sd is the confirmation standard deviation of the per-instance values (linearised for a rate). The
    estimate is oriented so that a larger value is better for P1 (rule.py's direction "higher"), so this is the side
    on which P1 could fail; FAMH's estimates are losses, and its bound is the same expression read as harm."""
    for value, what in ((estimate, "estimate"), (sd, "sd")):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{what} must be a finite number")
    if sd < 0:
        raise ValueError("sd cannot be negative")
    n = _count(instances, "instances", 2)
    alpha = _fraction(alpha, "alpha")
    return float(estimate) - t_quantile(1.0 - alpha, n - 1) * float(sd) / math.sqrt(n)


def projected_holm(families: Mapping, instances: int, threshold: float, alpha: float = PROJECTED_ALPHA) -> dict:
    """Holm's step-down over families (as holm_lower_bounds) on projected bounds: {family: (estimate, sd)} of a loss
    (larger is harm) at `instances` per family. A family whose estimate or sd is None stays among the families Holm
    counts but has no bound (lower None) and is never shown above (PREREGISTRATION, Correction 40 item 5: Holm stays
    over the nine). Returns {family: {"lower", "alpha", "above"}}."""
    if not isinstance(families, Mapping) or not families:
        raise TypeError("families must be a non-empty mapping of family to (estimate, sd)")
    out: dict = {}
    left = list(families)
    while left:
        level = alpha / len(left)
        shown = []
        for name in left:
            estimate, sd = families[name]
            lower = None if estimate is None or sd is None else projected_bound(estimate, sd, instances, level)
            out[name] = {"lower": lower, "alpha": level, "above": bool(lower is not None and lower > threshold)}
            if out[name]["above"]:
                shown.append(name)
        if not shown:
            break
        left = [name for name in left if name not in shown]
    return out


def projected_admissibility(p1: Mapping, margins: Mapping, instances: Mapping, famh: float,
                            alpha: float = PROJECTED_ALPHA) -> dict:
    """Whether P1 counts in the go or no-go (PREREGISTRATION 8, Correction 30; EVALUATION_PLAN 10.2). `p1`:
    {condition: {"estimate", "sd"}} for each of FA, DD, REC, Q, CW, R1, SP, MC, HOM, T, MIS (P1 against C1 on the
    confirmation split, oriented so that larger is better for P1; estimate and sd None when the split has none),
    and "FAMH": {"families": {family: {"estimate", "sd"}}} (P1's loss minus C1's). `margins`: each condition's
    margin; `instances`: p1_instances(...); `famh`: the per-family harm threshold (0.01).

    A condition is met when its projected bound is above -margin, and also when it has no estimate or no spread on the
    confirmation split (estimate or sd None, Correction 39); FAMH is met when no family's Holm-adjusted projected
    bound exceeds `famh`; Holm is over every family, and one with no estimate or no spread has no bound and is never
    shown harmed (Correction 40 item 5). Every estimate is oriented so that larger is better for P1, FAMH's are losses
    (EVALUATION_PLAN 10.2, Signs). Returns {condition: {"estimate",
    "sd", "instances", "bound", "margin", "met"}, "FAMH": {"families": {f: {"estimate", "sd", "bound"}}, "margin",
    "met"}, "counts": every condition met}."""
    out: dict = {}
    for name, entry in p1.items():
        if name == "FAMH":
            continue
        estimate, sd = entry.get("estimate"), entry.get("sd")
        bound = None if estimate is None or sd is None else projected_bound(estimate, sd, instances[name], alpha)
        out[name] = {"estimate": estimate, "sd": sd, "instances": instances[name], "bound": bound,
                     "margin": margins[name], "met": bool(bound is None or bound > -margins[name])}
    families = (p1.get("FAMH") or {}).get("families") or {}
    holm = projected_holm({f: (e.get("estimate"), e.get("sd")) for f, e in families.items()}, instances["FAMH"],
                          famh, alpha) if families else {}
    out["FAMH"] = {"families": {f: {"estimate": e.get("estimate"), "sd": e.get("sd"),
                                    "bound": holm[f]["lower"] if f in holm else None} for f, e in families.items()},
                   "margin": famh, "met": not any(h["above"] for h in holm.values())}
    out["counts"] = all(v["met"] for k, v in out.items() if k != "counts")
    return out


# ---- alpha -----------------------------------------------------------------------------------------------------------

def split_alpha(total: float = FAMILY_ALPHA, comparisons: int = CONFIRMATORY) -> float:
    """Bonferroni: each of `comparisons` confirmatory comparisons is tested at total / comparisons (0.05 / 4 =
    0.0125). The looks happen at different times, so a step-down method that needs every result at once does not
    fit (evaluation.md 6.4)."""
    total = _fraction(total, "total")
    return total / _count(comparisons, "comparisons", 1)


def look_alphas(per_comparison: float = PER_COMPARISON, first: float = FIRST_LOOK) -> tuple[float, float]:
    """(first look, re-look): a mechanism's alpha split over at most two looks, the re-look getting what is left
    (0.0125 -> 0.01 and 0.0025). Rounded to 12 decimals so that 0.0125 - 0.01 is 0.0025."""
    per_comparison = _fraction(per_comparison, "per_comparison")
    first = _fraction(first, "first")
    if first >= per_comparison:
        raise ValueError("the first look must leave some alpha for the re-look")
    return first, round(per_comparison - first, 12)


def next_look_alpha(ledger_lines, mechanism: str, *, per_comparison: float = PER_COMPARISON,
                    first: float = FIRST_LOOK) -> float:
    """The level of a mechanism's next look, from the ledger's lines (seal.read_ledger). EVERY open line of the
    mechanism spends a look's level, whatever followed it: completed, scored, void, abandoned or never closed
    (critique2.md MAJOR 7; PREREGISTRATION 9 and 11). A replication look (its name ends in -R and a number,
    REPLICATION) has its own level and spends none of the mechanism's. No open line so far -> the first-look level;
    one -> the re-look level; two or more -> refused (no alpha is left)."""
    first_alpha, relook = look_alphas(per_comparison, first)
    if isinstance(ledger_lines, (str, bytes, Mapping)):
        raise TypeError("ledger_lines must be a sequence of ledger lines")
    if not isinstance(mechanism, str) or not mechanism.strip():
        raise ValueError("the mechanism's name may not be blank")
    opened = 0
    for line in ledger_lines:
        if not isinstance(line, Mapping) or not isinstance(line.get("event"), str):
            raise ValueError("each ledger line must be a mapping with an 'event'")
        if line["event"] != "open":
            continue
        if not isinstance(line.get("look"), str) or not isinstance(line.get("mechanism"), str):
            raise ValueError("an open line must name its look and its mechanism")
        if line["mechanism"] == mechanism and not REPLICATION.search(line["look"]):
            opened += 1
    if opened == 0:
        return first_alpha
    if opened == 1:
        return relook
    raise ValueError(f"{opened} looks already opened: the mechanism's alpha ({per_comparison}) is spent")


# ---- proper scores and calibration -----------------------------------------------------------------------------------

def log_loss(p, y, eps: float = CLIP) -> float:
    """-mean(y log q + (1 - y) log(1 - q)) in nats, with q = p clipped to [eps, 1 - eps] (eps = CLIP = 1e-3 by
    default; clipped_count says how many forecasts were moved). eps = 0 is refused: one confident miss would be
    infinite."""
    a = _probabilities(p)
    o = _outcomes(y, a.size)
    if isinstance(eps, bool) or not isinstance(eps, (int, float)) or not 0 < eps < 0.5:
        raise ValueError("eps must lie strictly between 0 and 0.5")
    q = np.clip(a, eps, 1.0 - eps)
    return -math.fsum(np.where(o == 1, np.log(q), np.log1p(-q)).tolist()) / a.size


def clipped_count(p, eps: float = CLIP) -> int:
    """How many forecasts log_loss moves (below eps or above 1 - eps)."""
    a = _probabilities(p)
    return int(np.count_nonzero((a < eps) | (a > 1.0 - eps)))


def brier(p, y) -> float:
    """mean((p - y)^2)."""
    a = _probabilities(p)
    o = _outcomes(y, a.size)
    return math.fsum(((a - o) ** 2).tolist()) / a.size


def _groups(a: np.ndarray, o: np.ndarray, bins) -> list[np.ndarray]:
    if bins is None:                          # one group per distinct forecast value
        _, inverse = np.unique(a, return_inverse=True)
        return [np.flatnonzero(inverse == k) for k in range(inverse.max() + 1)]
    bins = _count(bins, "bins", 1)
    if bins > a.size:
        raise ValueError(f"{bins} bins for {a.size} forecasts: at most one bin per forecast")
    return np.array_split(np.lexsort((o, a)), bins)      # equal mass, by forecast then outcome (order invariant)


def murphy(p, y, bins: int | None = None) -> dict:
    """Murphy's (1973) decomposition of the Brier score: reliability sum_k w_k (f_k - o_k)^2, resolution
    sum_k w_k (o_k - o)^2, uncertainty o (1 - o), with w_k the share of forecasts in group k, f_k and o_k their mean
    forecast and outcome, o the overall outcome rate. bins None groups by distinct forecast value, where
    brier = reliability - resolution + uncertainty exactly (with continuous forecasts each group holds one item and
    the split says nothing: evaluation.md 5.4). bins = k uses k equal-mass bins; "within_bin" is brier minus the
    three terms (the within-bin variance and covariance of Stephenson et al. 2008), 0 without bins."""
    a = _probabilities(p)
    o = _outcomes(y, a.size)
    rate = _mean(o)
    rel, res = [], []
    for g in _groups(a, o, bins):
        f_k, o_k, w = _mean(a[g]), _mean(o[g]), g.size / a.size
        rel.append(w * (f_k - o_k) ** 2)
        res.append(w * (o_k - rate) ** 2)
    out = {"reliability": math.fsum(rel), "resolution": math.fsum(res), "uncertainty": rate * (1.0 - rate),
           "brier": brier(a, o)}
    out["within_bin"] = out["brier"] - (out["reliability"] - out["resolution"] + out["uncertainty"])
    return out


def calibration_error(p, y, bins: int = 10, *, debiased: bool = False) -> float:
    """Root-mean-square calibration error over `bins` equal-mass bins: sqrt(sum_k w_k (f_k - o_k)^2). debiased:
    each bin's squared gap is reduced by o_k (1 - o_k) / (n_k - 1), the unbiased estimate of the sampling variance
    of o_k (Kumar, Liang and Ma 2019), and the total is cut at 0 before the root (so the debiased figure is still
    biased upward near 0). Needs at least 2 forecasts per bin when debiased."""
    a = _probabilities(p)
    o = _outcomes(y, a.size)
    groups = _groups(a, o, bins)
    if debiased and min(g.size for g in groups) < 2:
        raise ValueError("the debiased error needs at least 2 forecasts in every bin")
    terms = []
    for g in groups:
        f_k, o_k = _mean(a[g]), _mean(o[g])
        gap = (f_k - o_k) ** 2 - (o_k * (1.0 - o_k) / (g.size - 1) if debiased else 0.0)
        terms.append(g.size / a.size * gap)
    return math.sqrt(max(0.0, math.fsum(terms)))


def risk_coverage(confidence, correct) -> dict:
    """The risk-coverage curve: answer the k most confident items, k = 1..N; risk(k) = errors among them / k,
    coverage(k) = k / N; aurc = mean of risk(k). Items of equal confidence are answered together: inside such a
    block the errors are counted at the block's error rate (the mean over every order of the tie), so the curve
    does not depend on input order."""
    c = _values(confidence, "confidence")
    ok = _outcomes(correct, c.size, "correct")
    order = np.argsort(-c, kind="stable")
    c, err = c[order], 1.0 - ok[order]
    n = c.size
    expected = np.empty(n)
    before, start = 0.0, 0
    while start < n:
        stop = start + 1
        while stop < n and c[stop] == c[start]:
            stop += 1
        rate = _mean(err[start:stop])
        expected[start:stop] = before + rate * np.arange(1, stop - start + 1)
        before += math.fsum(err[start:stop].tolist())
        start = stop
    k = np.arange(1, n + 1)
    risk = expected / k
    return {"coverage": k / n, "risk": risk, "aurc": math.fsum(risk.tolist()) / n}


# ---- continual learning ----------------------------------------------------------------------------------------------
# R is the task-by-time accuracy matrix of Lopez-Paz and Ranzato (2017): R[i, j] = accuracy on task j after the
# learner has finished task i (rows: time, tasks learnt in order 0..T-1; columns: tasks). Only the lower triangle
# with the diagonal is read, plus the superdiagonal by forward_transfer; other entries may be NaN.

def _matrix(R, *, min_tasks: int) -> np.ndarray:
    try:
        a = np.asarray(R, dtype=float)
    except (TypeError, ValueError):
        raise ValueError("the accuracy matrix must be numbers") from None
    if a.ndim != 2 or a.shape[0] != a.shape[1]:
        raise ValueError("the accuracy matrix must be square: one row per time step, one column per task")
    if a.shape[0] < min_tasks:
        raise ValueError(f"the accuracy matrix needs at least {min_tasks} tasks")
    seen = a[np.tril_indices(a.shape[0])]
    if not np.all(np.isfinite(seen)) or np.any((seen < 0) | (seen > 1)):
        raise ValueError("every accuracy on a task already learnt (the lower triangle) must lie between 0 and 1")
    return a


def average_incremental_accuracy(R, weighting: str = "step") -> float:
    """weighting "step" (Rebuffi et al. 2017; evaluation.md 5.2 AIA): (1/T) sum_i mean_{j <= i} R[i, j], each time
    step weighted equally. weighting "cell" (Diaz-Rodriguez et al. 2018, their A): sum_{i >= j} R[i, j] /
    (T (T + 1) / 2), every learnt (time, task) cell weighted equally."""
    a = _matrix(R, min_tasks=1)
    T = a.shape[0]
    if weighting == "step":
        return math.fsum(_mean(a[i, :i + 1]) for i in range(T)) / T
    if weighting == "cell":
        return math.fsum(a[np.tril_indices(T)].tolist()) / (T * (T + 1) / 2)
    raise ValueError(f"weighting must be 'step' or 'cell', got {weighting!r}")


def backward_transfer(R) -> float:
    """Lopez-Paz and Ranzato (2017): BWT = (1/(T-1)) sum_{j < T-1} (R[T-1, j] - R[j, j]). Negative = forgetting."""
    a = _matrix(R, min_tasks=2)
    T = a.shape[0]
    return math.fsum(a[T - 1, j] - a[j, j] for j in range(T - 1)) / (T - 1)


def forward_transfer(R, baseline) -> float:
    """Lopez-Paz and Ranzato (2017): FWT = (1/(T-1)) sum_{j >= 1} (R[j-1, j] - b[j]), with b[j] the accuracy on
    task j of the same learner trained on nothing (their random initialisation; evaluation.md's "fresh" arm). b has
    one entry per task; b[0] is not read. Needs the superdiagonal R[j-1, j]."""
    a = _matrix(R, min_tasks=2)
    T = a.shape[0]
    b = _probabilities(baseline, "baseline")
    if b.size != T:
        raise ValueError(f"the baseline has {b.size} entries for {T} tasks")
    ahead = np.array([a[j - 1, j] for j in range(1, T)])
    if not np.all(np.isfinite(ahead)) or np.any((ahead < 0) | (ahead > 1)):
        raise ValueError("forward transfer needs R[j-1, j] (accuracy on a task before it is learnt) for every j >= 1")
    return math.fsum((ahead - b[1:]).tolist()) / (T - 1)


def forgetting(R) -> float:
    """Chaudhry et al. (2018), average forgetting after the last task: (1/(T-1)) sum_{j < T-1} f_j with
    f_j = max_{j <= l <= T-2} R[l, j] - R[T-1, j]: the best accuracy task j ever had once learnt, minus its accuracy
    now. Their max runs over every earlier step l < T-1; steps before task j was learnt (l < j) are left out here,
    because those cells are undefined in a task-by-time matrix with births. Lower is better; never below the
    negative of any later gain."""
    a = _matrix(R, min_tasks=2)
    T = a.shape[0]
    return math.fsum(float(np.max(a[j:T - 1, j])) - a[T - 1, j] for j in range(T - 1)) / (T - 1)


def recovery_time(series, change_at: int, threshold: float, hold: int = 1) -> tuple[int, bool]:
    """Steps from a marked change to recovery: the first index r >= change_at such that series[r], ...,
    series[r + hold - 1] are all at least `threshold`, returned as (r - change_at, False). change_at is the index of
    the first step after the change. Not recovered before the series ends (a run of `hold` cut by the end does not
    count): (len(series) - change_at, True), censored. To censor at the item's next change, pass the series cut
    there. evaluation.md 5.5 uses hold = 3 consecutive right probes."""
    s = _values(series, "series")
    change_at = _count(change_at, "change_at", 0)
    if change_at >= s.size:
        raise ValueError("change_at must index a step of the series")
    hold = _count(hold, "hold", 1)
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not math.isfinite(threshold):
        raise ValueError("threshold must be a finite number")
    ok = s >= threshold
    for r in range(change_at, s.size - hold + 1):
        if ok[r:r + hold].all():
            return r - change_at, False
    return s.size - change_at, True


def restricted_mean(times, censored, cap: float) -> float:
    """Restricted mean time to recovery: the area up to `cap` under the Kaplan-Meier curve of "not yet recovered"
    (events before censorings at equal times), so a censored item counts for the time it was seen and no more."""
    t = _values(times, "times")
    if np.any(t < 0):
        raise ValueError("times must be 0 or more")
    c = _values(censored, "censored")
    if c.size != t.size or np.any((c != 0) & (c != 1)):
        raise ValueError("censored must be one 0 / 1 (or bool) per time")
    if isinstance(cap, bool) or not isinstance(cap, (int, float)) or not (math.isfinite(cap) and cap > 0):
        raise ValueError("cap must be a positive finite number")
    survive, area, previous = 1.0, 0.0, 0.0
    for u in np.unique(t):
        if u > cap:
            break
        area += survive * (u - previous)
        previous = u
        events = np.count_nonzero((t == u) & (c == 0))
        survive *= 1.0 - events / np.count_nonzero(t >= u)
    return area + survive * (cap - previous)


__all__ = ["CLIP", "CONFIRMATORY", "FAMILY_ALPHA", "FIRST_LOOK", "PER_COMPARISON", "POWERED_AT", "RELOOK",
           "REPLICATION", "RESAMPLES", "SPREAD_FACTOR", "average_incremental_accuracy", "backward_transfer",
           "bootstrap_bounds", "bootstrap_seed", "brier", "calibration_error", "clipped_count", "conservative_bounds",
           "excess_log_loss", "fm_bound", "PROJECTED_ALPHA", "p1_instances", "projected_admissibility",
           "projected_bound", "projected_holm", "FM_ALPHA", "MIN_POSITIVE", "REDRAW_LIMIT", "forgetting", "forward_transfer", "gain_power", "holm_lower_bounds",
           "instances_for_gain", "instances_needed", "log_loss", "look_alphas", "minimum_detectable_effect", "murphy",
           "next_look_alpha", "non_inferiority", "paired_differences", "paired_power", "ratio_bounds",
           "ratio_of_sums", "recovery_time", "restricted_mean", "risk_coverage", "split_alpha", "summary",
           "superiority", "t_bounds", "t_cdf", "t_quantile"]
