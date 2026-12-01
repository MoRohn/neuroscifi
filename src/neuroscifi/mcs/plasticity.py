"""M1: per-scope selection of the reading error by predictive score, with the sparse route (ARCHITECTURE 7).

Two parts. The arithmetic (everything above "the readers"): pure functions that take counts and grid indices and
return numbers or a frozen record; they read and write nothing and call no model. The readers (`table`, `candidate`
and their helpers, the last section): they read the individual's file, never write it, and hand what they read to the
arithmetic. tests/mcs/test_boundaries.py holds the arithmetic to the purity rules by name, the readers excepted.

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

table(db, variant_name=...)        every scope's counts, score table, pooled prior and posterior (read only).
candidate(db, scope, variant_name=...)
                                   the named candidate of one scope (7.5), or None (read only).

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

For the lane that wires the belief path's hook (ARCHITECTURE 7.8): this module imports instance/beliefs at module
level, so beliefs must import it as a module (`from ..mcs import plasticity`, the function read as an attribute at call
time) or lazily inside _assess. `from ..mcs.plasticity import profiles` at the top of beliefs fails with ImportError
whenever this module is imported first. tests/mcs/test_plasticity_table.py imports each of the two first in a fresh
interpreter.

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
from fractions import Fraction
import math
import numbers

from ..instance import beliefs
from . import lineage, registry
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
        pooled = tuple(math.fsum(s[i] for s in per_scope) for i in range(len(GRID)))
    else:
        shares = [_share(chosen, len(counts), a + b) for a, b in counts]
        pooled = tuple(math.fsum(share * s[i] for share, s in zip(shares, per_scope)) for i in range(len(GRID)))
    return _moved(c, chosen, pooled, len(counts), readings)


def _share(chosen, size, n):
    """The weight of one pool scope of n readings in an equal-weight pool of `size` scopes: min(1, m0 / (|O| n))."""
    return min(1.0, chosen.pool_strength / (size * n))


def _moved(c, chosen, pooled, size, readings):
    """The prior of 7.4 from the pool's summed scores `pooled` (Lambda), its size |O| and its readings N (both > 0)."""
    weight = min(1.0, chosen.pool_strength / readings) if chosen.weighting == "readings" else 1.0
    mass = registry.ENVELOPE.prior_in_force
    base = [math.log(mass) if i == c else math.log((1 - mass) / (len(GRID) - 1)) for i in range(len(GRID))]
    top = max(pooled)
    moved = [base[i] + weight * (pooled[i] - top) for i in range(len(GRID))]
    total = _lse(moved)
    return Prior(c, chosen.name, tuple(v - total for v in moved), pooled, weight, size, readings)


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


# ---- the readers (ARCHITECTURE 2: table, candidate) -------------------------------------------------------------------
#
# Read only: one read of the owner's open questions, and per epoch the belief path's own tallies and change detection
# (beliefs.changes, beliefs._aggregate, beliefs._detect, as beliefs._assess calls them). Nothing is written, no table
# is created and the state version does not move, so they run on a read-only connection. Every read of one call is
# made in one snapshot (_read): a reading or a confirmed change another connection commits meanwhile is either wholly
# in the table or wholly out of it.


@dataclass(frozen=True)
class ScopeScore:
    """One scope of table(): its epoch's digest, its kind (`camera` or `word`), the ones `a` and zeros `b` of its
    current segment, whether a change is suspected in it, whether it has an open question, the score table
    l(i) of 7.2 (`scores`), and the posterior of 7.4 (`posterior`, which carries its pooled prior)."""
    epoch: str
    kind: str
    a: int
    b: int
    suspected: bool
    open_question: bool
    scores: tuple[float, ...]
    posterior: Posterior


def _counts(db):
    """([(epoch, channel, root, ones, zeros, suspected, open question)], [epochs that could not be read]) for every
    camera and word scope that holds a counted reading in its epoch's own journal or consolidated readings, with the
    counts of its current segment.

    The counts are the belief path's: beliefs._aggregate over the epoch's confirmed changes as bounds (copies of one
    sample once, the earliest copy among the journal and the consolidated readings; memory-only readings and
    references not counted), the buckets at or after the scope's latest confirmed change or the mechanism's (7.2,
    "its current segment"). The readings beliefs pools from a linked earlier epoch are read by beliefs._linked_tallies,
    which is not called: they are not part of the score (7.2). A scope whose current segment is empty (every reading
    before a confirmed change) is listed with (0, 0).

    `suspected`: beliefs' change detector names the scope (a suspected change of the mechanism names no scope).
    `open question`: the executive's `pending` row with the scope's epoch and scope (`camera:<root>` or
    `partner:<root>`) has `resolved_at IS NULL`, as executive.pending() counts a question open: a question left
    unanswered past its lifetime is still open until the next recorded decision expires it.

    An epoch the belief path refuses (beliefs.ValidationError: more confirmed mechanism changes than
    beliefs.MAX_MECHANISM_SEGMENTS allows, which only a hand-edited file holds) is listed as not read, and none of its
    scopes is: nothing is named there and the shipped value stays in force. Any other error is raised."""
    asked = {(epoch, scope) for epoch, scope in db.execute(
        "SELECT DISTINCT epoch, scope FROM pending WHERE resolved_at IS NULL AND epoch IS NOT NULL")}
    out, unreadable = [], []
    for (epoch,) in db.execute("SELECT name FROM epochs ORDER BY name"):
        try:
            known = beliefs.changes(db, epoch)
        except beliefs.ValidationError:
            unreadable.append(epoch)
            continue
        confirmed = known["confirmed"]
        bounds = sorted({seq for seqs in confirmed.values() for seq in seqs})
        preceded = beliefs._preceded(db, epoch)
        _, raw = beliefs._aggregate(db, epoch, bounds, preceded)
        mechanism = confirmed.get("mechanism", [])[-1:]
        tallies = {}
        for (channel, root, bucket), (n0, n1, _) in raw.items():
            if channel not in SCOPE_KINDS:
                continue
            entry = tallies.setdefault((channel, root), [0, 0])
            start = max([*confirmed.get(beliefs.scope_of(channel, root), [])[-1:], *mechanism], default=0)
            # every confirmed change is a bound, so a bucket lies wholly in the current segment or wholly before it
            if start == 0 or (bucket and bounds[bucket - 1] >= start):
                entry[0] += n1
                entry[1] += n0
        if not tallies:
            continue
        change = beliefs._detect(db, epoch, known, preceded)
        suspected = change["scope"] if change["suspected"] else None
        for (channel, root), (ones, zeros) in sorted(tallies.items()):
            scope = beliefs.scope_of(channel, root)
            out.append((epoch, channel, root, ones, zeros, scope == suspected, (epoch, scope) in asked))
    return out, unreadable


def _scored(db, variant_name):
    """table()'s result from _counts, with the pool of 7.4 for each scope: the other scopes of the individual, in
    any epoch, with a reading in their current segment, not suspected of a change and with no open question (with
    variant V5, of the scope's own kind). Each scope's pooled sums are the exact sum over its pool, rounded once,
    which is what pooled_prior's math.fsum gives on the same pool: the sum over the whole pool is held exactly
    (fractions) and the scope's own term taken off, so the table costs one pass, not one per pair of scopes."""
    chosen = registry.variant(variant_name)
    counted, unreadable = _counts(db)
    rows = [(lineage.digest(db, epoch, channel, root), lineage.digest(db, epoch), channel, ones, zeros, suspected,
             asked, scores(ones, zeros)) for epoch, channel, root, ones, zeros, suspected, asked in counted]
    pools = {}          # (group, pool size) -> (exact sums of the members' terms, their readings)

    def group_of(kind):
        return kind if chosen.pool == "kind" else None

    def member(row):
        return row[3] + row[4] > 0 and not row[5] and not row[6]

    members = {}
    for row in rows:
        if member(row):
            members.setdefault(group_of(row[2]), []).append(row)

    def terms(row, size):
        values = row[7]
        if chosen.weighting == "readings":
            return values
        share = _share(chosen, size, row[3] + row[4])
        return tuple(share * v for v in values)

    def sums(group, size):
        if (group, size) not in pools:
            exact = [Fraction(0)] * len(GRID)
            for row in members[group]:
                exact = [x + Fraction(t) for x, t in zip(exact, terms(row, size))]
            pools[(group, size)] = (exact, sum(row[3] + row[4] for row in members[group]))
        return pools[(group, size)]

    out = {}
    for row in rows:
        digest, epoch_digest, kind, ones, zeros, suspected, asked, values = row
        group = group_of(kind)
        inside = member(row)
        size = len(members.get(group, ())) - inside
        if size == 0:
            prior = pooled_prior((), in_force=DEFAULT, kind=kind, variant_name=variant_name)
        else:
            exact, readings = sums(group, size)
            if inside:
                exact = [x - Fraction(t) for x, t in zip(exact, terms(row, size))]
                readings -= ones + zeros
            prior = _moved(DEFAULT, chosen, tuple(float(x) for x in exact), size, readings)
        out[digest] = ScopeScore(epoch_digest, kind, ones, zeros, suspected, asked, values,
                                 posterior(ones, zeros, prior))
    return {"variant": chosen.name, "scopes": dict(sorted(out.items())),
            "unreadable": tuple(sorted(lineage.digest(db, epoch) for epoch in unreadable))}


def _read(db, variant_name):
    """_scored in one read snapshot: a transaction begun here when the caller has none, and rolled back (nothing is
    written, so nothing is lost; on a read-only connection too). Inside a caller's transaction, the caller's own."""
    own = not db.in_transaction
    if own:
        db.execute("BEGIN")
    try:
        return _scored(db, variant_name)
    finally:
        if own and db.in_transaction:
            db.execute("ROLLBACK")


def table(db, *, variant_name) -> dict:
    """{"variant": the variant's name, "scopes": {scope digest (lineage.digest): ScopeScore}, "unreadable": (epoch
    digests)}, read in one snapshot.

    "scopes" holds every camera root and word partner of every epoch that holds a counted reading, in digest order:
    never a name, never a name's order. "unreadable" names, by digest, each epoch the belief path refused (see
    _counts); its scopes are absent, so nothing is named there and the shipped value stays in force, and the owner can
    be told which epoch it was. Computed on read from the readings the file holds now, so after a forget, an expiry
    or a restore it shows exactly what the surviving readings support.

    The value in force of every scope is the shipped default (grid index 1): no profile can exist before the profile
    table does (migration 23). `variant_name` is one of registry.VARIANTS, named by the caller (no default). A sweep
    over many scopes computes this once and names each scope's candidate from it (candidate's `table`)."""
    return _read(db, variant_name)


def candidate(db, scope, *, variant_name, table=None) -> Delta | None:
    """The named candidate of one scope (7.5), by its digest, or None.

    None when the file holds no such scope (an unknown digest, a forgotten scope, a scope with no reading, a scope of
    an epoch the belief path refused), when a change is suspected in it or it has an open question (a deficiency
    does not open there, 7.5), and when its odds do not open a deficiency (ln Omega > ln 4 + beta) or every
    projection is excluded. That is the sparse route of 7.4 for a scope with few readings or none: it keeps the
    shipped value, today's arithmetic, and is never an error; its pool can still name a candidate, which then needs
    the scope's own later readings (7.6). No proposal row exists before the proposal table does (migration 23), so no
    to-index is excluded. Whether the scope is held, and whether homeostasis.change_allowed permits, are the
    deficiency sweep's conditions, not this reader's.

    `table`: a result of table(db, variant_name=...) for the same variant. Given, nothing is read (a sweep computes
    the table once and names every scope's candidate from it); not given, the table is read here."""
    if not isinstance(scope, str):
        raise ValueError(f"A scope is named by its digest (lineage.digest), a string; got {type(scope).__name__}")
    if table is None:
        table = _read(db, variant_name)
    elif not isinstance(table, dict) or set(table) != {"variant", "scopes", "unreadable"}:
        raise ValueError("table must be a result of plasticity.table()")
    if table["variant"] != registry.variant(variant_name).name:
        raise ValueError(f"the table was computed under variant {table['variant']}, not {variant_name}")
    row = table["scopes"].get(scope)
    if row is None or row.suspected or row.open_question:
        return None
    return stage_one(row.posterior)
