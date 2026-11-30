"""M1: per-scope selection of the reading error by predictive score, with the sparse route (ARCHITECTURE 7).

The arithmetic only. Every function here is pure: it takes counts and grid indices and returns numbers or a frozen
record; nothing reads or writes a database, a file or a setting, and no model is called. The readers that will
fetch the counts (the score table, a scope's candidate, the profiles the belief path reads, whether the mechanism is
active) are thin wrappers over these functions and are added with the schema.

Model (7.2). A scope's current segment has a ones and b zeros among its corrected readings. The hidden bit is
uniform; each reading disagrees with it with probability e, independently. For grid value e_i

    l(i) = ln 1/2 + ln[(1 - e_i)^a e_i^b + (1 - e_i)^b e_i^a]

which is the cumulative one-step-ahead log score of e_i on the readings in any order, and at e = 0.10 is
beliefs._fresh(b, a) computed with the same operations.

scores(a, b)                       l(i) for each grid value.
terms(index)                       (ln(1 - e), ln e) of a grid value, the pair the belief path multiplies by.
pooled_prior(pool, ...)            the prior over the grid: 1/2 on the value in force, the rest shared equally,
                                   moved by the other scopes' scores discounted to at most m0 readings (7.3, 7.4).
posterior(a, b, prior)             the posterior over the grid, its mean, and ln of the odds against the value in
                                   force (7.3, 7.5).
estimate(a, b, ...)                pooled_prior then posterior; with no pool, the scope alone (7.3).
opens(post), closes(post)          the deficiency's open and close tests (7.5).
stage_one(post, excluded=...)      the named candidate (7.5) as a contracts.Delta, or None.
forward_score(to, from, b0, b1)    the forward log score of `to` against `from` on the readings between two
                                   count pairs of one segment (7.6); the pool never enters it.
stage_two(f)                       "supported", "unsupported" or None (no bound reached yet) (7.6).
regret_score(applied, b0, b1)      the forward score of the shipped default against an applied value since apply.
regret(applied, b0, b1)            whether the sentinel rolls the profile back (7.10).

Every function that depends on the pool or the step takes the variant by name (`variant_name`, one of
registry.VARIANTS) and has no default for it: the caller names the variant it runs.

The gates, with beta = registry.BAND = 1e-9 nats (ARCHITECTURE 7.5, 7.6, 7.10; PREREGISTRATION Correction 35):
a gate statistic within beta of its threshold is decided on the side that moves less.
    a deficiency opens        ln Omega >  ln 4 + beta
    a deficiency closes       ln Omega <= beta              (ln 1 = 0)
    a forward test supported  F        >  ln 5 + beta
    a forward test unsupported F       <= -ln 5 + beta
    a profile rolled back     R        >= ln 8 - beta
Each threshold is the exact real number on the right, held as the float that makes the comparison of a computed
float with it give the same answer as the comparison with the exact number (rounded down for > and <=, up for >=,
from 120-digit decimal arithmetic); beta is the registered float 1e-9 taken exactly.

Rules fixed here that the documents leave open (PREREGISTRATION Correction 36, listed in part 2):
- The pool of the equal-weight variant (V6) counts in |O| only the scopes with at least one reading in their
  current segment; scopes with none are dropped from every pool.
- The "kind" of the within-kind variant (V5) is the scope's beliefs channel, contracts.SCOPE_KINDS.
- The regret check is computed in one shot from the counts stored at apply and the counts now, never accumulated
  pass by pass: regret() takes the two count pairs, not a running score.

Numerical tolerance. Everything is in natural logs; the only exponentials are of differences that are at most 0
(log-sum-exp), so nothing overflows or underflows to a wrong answer. Each l(i) carries a rounding error of a few
units in the last place of |l(i)|, which is at most about 3 n nats (n readings; ln(1/0.05) < 3); so at the default
row limit of a million readings a score, a difference of scores, or ln of an odds is good to about 1e-9 nats (measured
against 60 to 80 digit arithmetic: about 4e-13 at 10^3 readings, 3.5e-10 at 10^6, 3.9e-7 at 10^9, 4.8e-4 at 10^12), and at
MAX_COUNT to about 1e-3 (the tests bound it against 60-digit arithmetic). A value nearer a threshold than that may
round to either side; the band above decides it the same way on every machine whenever the error is below BAND.
The tests hold the closed form to the one-step-ahead sum to 1e-12 and to beliefs._fresh bit for bit at the default.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext
import math
import numbers

from . import registry
from .contracts import SCOPE_KINDS, SUPPORTED, UNSUPPORTED, Delta

PARAMETER = registry.READING_ERROR
GRID = registry.PARAMETERS[PARAMETER].grid
DEFAULT = registry.PARAMETERS[PARAMETER].default
# The largest count accepted, of ones or of zeros of one scope: the largest row limit the store accepts
# (store.MAX_ROW_LIMIT). A count above it is refused rather than computed with an error past the stated tolerance.
MAX_COUNT = 10**12

BAND = registry.BAND
_LOG_HALF = math.log(.5)


def _threshold(log_of, band_sign, rounding_up):
    """The float for the exact threshold ln(log_of) + band_sign * BAND: the largest float at or below it (for a
    comparison by > or <=), or the smallest at or above it (for >=). 120 digits hold BAND's binary value exactly
    and the logarithm far past the 17 digits that decide a float."""
    with localcontext() as ctx:
        ctx.prec = 120
        exact = Decimal(log_of).ln() + band_sign * Decimal(BAND)
    value = float(exact)
    if rounding_up and Decimal(value) < exact:
        value = math.nextafter(value, math.inf)
    elif not rounding_up and Decimal(value) > exact:
        value = math.nextafter(value, -math.inf)
    return value


OPENS_ABOVE = _threshold(registry.ENVELOPE.open_odds, 1, False)                 # ln Omega > ln 4 + beta
CLOSES_AT_OR_BELOW = _threshold(registry.ENVELOPE.close_odds, 1, False)         # ln Omega <= beta
SUPPORTED_ABOVE = _threshold(registry.ENVELOPE.forward_odds, 1, False)          # F > ln 5 + beta
UNSUPPORTED_AT_OR_BELOW = _threshold(Decimal(1) / registry.ENVELOPE.forward_odds, 1, False)   # F <= -ln 5 + beta
ROLLBACK_AT_OR_ABOVE = _threshold(registry.ENVELOPE.regret_odds, -1, True)      # R >= ln 8 - beta


@dataclass(frozen=True)
class Prior:
    """The prior over the grid for one scope (7.3, 7.4). `log_prior[i]` is ln pi(i), normalised. `pool_scores` is
    Lambda(i), the (weighted) sum of the pool scopes' l(i), all zero with an empty pool; `weight` is w; `scopes` and
    `readings` are |O| and N of the pool after its membership rule. `variant` is the registered variant used."""
    in_force: int
    variant: str
    log_prior: tuple[float, ...]
    pool_scores: tuple[float, ...]
    weight: float
    scopes: int
    readings: int


@dataclass(frozen=True)
class Posterior:
    """The posterior over the grid for one scope with `a` ones and `b` zeros (7.3, 7.4). `log_odds` is ln of the
    odds against the value in force, ln((1 - P(c)) / P(c)); `mean` is the estimate shown to the owner."""
    in_force: int
    a: int
    b: int
    log_posterior: tuple[float, ...]
    probabilities: tuple[float, ...]
    log_odds: float
    mean: float
    prior: Prior

    @property
    def n(self) -> int:
        return self.a + self.b


# ---- checks ---------------------------------------------------------------------------------------------------------

def _count(value, what) -> int:
    if isinstance(value, bool) or not isinstance(value, numbers.Integral) or not 0 <= value <= MAX_COUNT:
        raise ValueError(f"The {what} must be a whole number from 0 to {MAX_COUNT}; got {value!r}")
    return int(value)


def _pair(value, what) -> tuple[int, int]:
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise ValueError(f"The {what} must be a pair of counts (ones, zeros); got {value!r}")
    return _count(value[0], f"count of ones of the {what}"), _count(value[1], f"count of zeros of the {what}")


def _index(value, what) -> int:
    if isinstance(value, bool) or not isinstance(value, numbers.Integral) or not 0 <= value < len(GRID):
        raise ValueError(f"The {what} must be a grid index of {PARAMETER}, from 0 to {len(GRID) - 1}; got {value!r}")
    return int(value)


def _score_value(value, what) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(value):
        raise ValueError(f"The {what} must be a finite number of nats; got {value!r}")
    return float(value)


# ---- the score (7.2) ------------------------------------------------------------------------------------------------

def _lse2(x, y):
    """ln(e^x + e^y); the operations of beliefs._lse."""
    high = max(x, y)
    return high + math.log1p(math.exp(-abs(x - y)))


def _lse(values):
    """ln of the sum of e^v over values, the largest factored out (the grid's five values, in grid order)."""
    high = max(values)
    return high + math.log(sum(math.exp(v - high) for v in values))


def terms(index) -> tuple[float, float]:
    """(ln(1 - e), ln e) of grid value `index`; at the default these are beliefs._LOG_HIT and _LOG_MISS."""
    e = GRID[_index(index, "grid index")]
    return math.log1p(-e), math.log(e)


def _score(a, b, index):
    hit, miss = terms(index)
    # beliefs._fresh(n0=b, n1=a): _bernoulli predicting 0 gives b hits, a misses; predicting 1, a hits, b misses.
    return _LOG_HALF + _lse2(b * hit + a * miss, a * hit + b * miss)


def scores(a, b) -> tuple[float, ...]:
    """l(i) for each grid value, for a scope with `a` ones and `b` zeros in its current segment (7.2)."""
    a, b = _count(a, "count of ones"), _count(b, "count of zeros")
    return tuple(_score(a, b, i) for i in range(len(GRID)))


# ---- the prior, the pool and the posterior (7.3, 7.4) ---------------------------------------------------------------

def _pool_entry(entry):
    if not isinstance(entry, (tuple, list)) or len(entry) != 3 or entry[0] not in SCOPE_KINDS:
        raise ValueError(f"A pool scope must be (kind, ones, zeros) with kind one of {', '.join(SCOPE_KINDS)}; "
                         f"got {entry!r}")
    return entry[0], _count(entry[1], "pool scope's count of ones"), _count(entry[2], "pool scope's count of zeros")


def pooled_prior(pool=(), *, in_force=DEFAULT, kind=None, variant_name) -> Prior:
    """The prior of a scope whose value in force is grid index `in_force` (7.3, 7.4).

    `pool` holds (kind, ones, zeros) of the scope's pool: the other camera-root or partner scopes of the individual,
    in any epoch, that are not suspected of a change and have no open question; the caller applies those two
    conditions, and this function drops the scopes with no reading in their segment (the third). `kind` is the
    scope's own kind, needed only by a variant whose pool is "kind".

    pi0 is 1/2 on the value in force and an equal share of the rest on each other value. With the pool:
    ln pi(i) = ln pi0(i) + w [Lambda(i) - max_k Lambda(k)], normalised, where for the reading-weighted pool
    Lambda(i) is the sum of the pool scopes' l(i) and w = min(1, m0 / N), and for the equal-weight pool each scope's
    l(i) is weighted by min(1, m0 / (|O| n_j)) and w = 1. An empty pool gives w = 0 and pi = pi0. Sums over the pool
    are exactly rounded (math.fsum), so the order of the pool does not matter."""
    c = _index(in_force, "value in force")
    chosen = registry.variant(variant_name)
    entries = [_pool_entry(entry) for entry in pool]
    if kind is not None or chosen.pool == "kind":
        if kind not in SCOPE_KINDS:
            raise ValueError(f"The scope's kind must be one of {', '.join(SCOPE_KINDS)}; got {kind!r}")
    if chosen.pool == "kind":
        entries = [entry for entry in entries if entry[0] == kind]
    counts = [(a, b) for _, a, b in entries if a + b > 0]
    mass = registry.ENVELOPE.prior_in_force
    base = [math.log(mass) if i == c else math.log((1 - mass) / (len(GRID) - 1)) for i in range(len(GRID))]
    if not counts:
        total = _lse(base)
        return Prior(c, chosen.name, tuple(v - total for v in base), (0.0,) * len(GRID), 0.0, 0, 0)
    readings = sum(a + b for a, b in counts)
    per_scope = [scores(a, b) for a, b in counts]
    if chosen.weighting == "readings":
        weight = min(1.0, chosen.pool_strength / readings)
        pooled = tuple(math.fsum(s[i] for s in per_scope) for i in range(len(GRID)))
    else:
        weight = 1.0
        shares = [min(1.0, chosen.pool_strength / (len(counts) * (a + b))) for a, b in counts]
        pooled = tuple(math.fsum(share * s[i] for share, s in zip(shares, per_scope)) for i in range(len(GRID)))
    top = max(pooled)
    moved = [base[i] + weight * (pooled[i] - top) for i in range(len(GRID))]
    total = _lse(moved)
    return Prior(c, chosen.name, tuple(v - total for v in moved), pooled, weight, len(counts), readings)


def posterior(a, b, prior) -> Posterior:
    """P(i) proportional to pi(i) L(i) for a scope with `a` ones and `b` zeros, under `prior` (a Prior)."""
    if not isinstance(prior, Prior):
        raise ValueError(f"The prior must be a plasticity.Prior; got {type(prior).__name__}")
    a, b = _count(a, "count of ones"), _count(b, "count of zeros")
    joint = [p + s for p, s in zip(prior.log_prior, scores(a, b))]
    total = _lse(joint)
    log_posterior = tuple(v - total for v in joint)
    probabilities = tuple(math.exp(v) for v in log_posterior)
    c = prior.in_force
    # ln((1 - P(c)) / P(c)) from the joint terms themselves: no subtraction from 1, so no cancellation near P(c) = 1.
    log_odds = _lse([v for i, v in enumerate(joint) if i != c]) - joint[c]
    mean = math.fsum(p * e for p, e in zip(probabilities, GRID))
    return Posterior(c, a, b, log_posterior, probabilities, log_odds, mean, prior)


def estimate(a, b, *, in_force=DEFAULT, pool=(), kind=None, variant_name) -> Posterior:
    """The estimate of a scope (7.3, 7.4): its posterior under its pooled prior. With no pool, the scope alone."""
    return posterior(a, b, pooled_prior(pool, in_force=in_force, kind=kind, variant_name=variant_name))


# ---- stage 1: the score gap and the named candidate (7.5) -----------------------------------------------------------

def opens(post) -> bool:
    """A deficiency may open: ln Omega > ln 4 + beta (7.5; the other conditions, no suspected change, no open
    question, no hold, change_allowed, are the caller's)."""
    return post.log_odds > OPENS_ABOVE


def closes(post) -> bool:
    """An open deficiency closes (reason `no_longer_holds`): ln Omega <= beta (7.5)."""
    return post.log_odds <= CLOSES_AT_OR_BELOW


def stage_one(post, *, excluded=()) -> Delta | None:
    """The named candidate of a scope whose odds open a deficiency, or None (7.5).

    The grid values other than the value in force c are taken in order of posterior probability, highest first;
    ties go to the one nearer to c, then nearer to the default, then the lower index. The candidate is the first
    whose projection project(c + clip(i - c, -step, +step)) is not in `excluded` (the to-indices refuted, rejected,
    rolled back by the owner, or twice rolled back by the regret check in this segment); the step is that of the
    variant the posterior was computed under, and the Delta records that variant. None when opens() is false or
    every projection is excluded."""
    if not isinstance(post, Posterior):
        raise ValueError(f"stage_one needs a plasticity.Posterior; got {type(post).__name__}")
    blocked = {_index(index, "excluded index") for index in excluded}
    if not opens(post):
        return None
    c = post.in_force
    step = registry.step_of(PARAMETER, variant_name=post.prior.variant)
    order = sorted((i for i in range(len(GRID)) if i != c),
                   key=lambda i: (-post.log_posterior[i], abs(i - c), abs(i - DEFAULT), i))
    for leader in order:
        to_index = registry.project(PARAMETER, c + max(-step, min(step, leader - c)))
        if to_index not in blocked:
            return Delta(PARAMETER, c, to_index, leader, post.log_odds, post.a, post.b, post.prior.variant)
    return None


# ---- stage 2: the forward test (7.6) and the regret check (7.10) ----------------------------------------------------

def forward_score(to_index, from_index, before, after) -> float:
    """[l_after(to) - l_before(to)] - [l_after(from) - l_before(from)]: the summed one-step-ahead log score of
    grid value `to_index` minus that of `from_index` on the readings that took the scope's counts from `before` to
    `after`, both (ones, zeros) of one segment. Exact for any stretch, in any order of its readings. Only the
    scope's own counts enter: there is no pool argument."""
    to_index, from_index = _index(to_index, "candidate index"), _index(from_index, "value in force")
    a0, b0 = _pair(before, "counts before")
    a1, b1 = _pair(after, "counts after")
    if a1 < a0 or b1 < b0:
        raise ValueError(f"The counts after {(a1, b1)} must be at least the counts before {(a0, b0)}: one segment's "
                         "counts only grow")
    return (_score(a1, b1, to_index) - _score(a0, b0, to_index)) - (_score(a1, b1, from_index)
                                                                    - _score(a0, b0, from_index))


def stage_two(forward) -> str | None:
    """The outcome of a forward test whose score, accumulated over the counted stretches (7.6), is `forward`:
    "supported" when F > ln 5 + beta, "unsupported" when F <= -ln 5 + beta, None while neither holds.
    ("inconclusive" comes from the lifecycle: the basis went away before a bound.)"""
    forward = _score_value(forward, "forward score")
    if forward > SUPPORTED_ABOVE:
        return SUPPORTED
    if forward <= UNSUPPORTED_AT_OR_BELOW:
        return UNSUPPORTED
    return None


def regret_score(applied_index, at_apply, now) -> float:
    """R = [l_now(default) - l_apply(default)] - [l_now(applied) - l_apply(applied)] (7.10): the forward score of
    the shipped default against the applied value on all the readings since the apply, in one shot from the counts
    stored at apply (`at_apply`) and the counts now (`now`), both (ones, zeros) of one segment. The reference is
    always the default, never the previous profile."""
    return forward_score(DEFAULT, applied_index, at_apply, now)


def regret(applied_index, at_apply, now) -> bool:
    """Whether the sentinel rolls the profile back (7.10): R >= ln 8 - beta, with R computed in one shot by
    regret_score from the counts at apply and the counts now. There is deliberately no form that takes a running
    score: a sum of per-pass pieces rounds differently from the one-shot value."""
    return regret_score(applied_index, at_apply, now) >= ROLLBACK_AT_OR_ABOVE
