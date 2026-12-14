"""Intuition's fast, fallible estimates (PREDICTIVE spec 1.1; directive section 3): one smoothed-count machinery and
three estimators that never read each other's counts.

The machinery. A `Table` holds, per key (relations.key: fixed words only), a `Cell` of decayed counts: `n` (outcomes
observed, each weighted 0.5 ** (age / half-life)), `s` (the sum of the outcome values, 0..1), `ss` (their squares),
`hi` (how many were above one half), plus counts that are never outcomes: `missing` (the outcome was not observed:
counted and reported, never a failure) and `internal` (an outcome whose source is internal: a self-generated example
or a replay is kept apart and never an outcome; the loop's own read-back, `own`, is counted as an outcome of its own
scope AND marked here, so the cell says how much of its support is the loop's own reading, never competence evidence). An estimate is smoothed by Beta(1, 1): two
pseudo-outcomes 0 and 1, so forecast = (s + 1) / (n + 2). For an outcome that is 0 or 1 (the world and ego models) the
90 % interval is the 5 % and 95 % quantiles of Beta(1 + s, 1 + n - s); for a cost in 0..1 (the critic) it is the
normal interval of the smoothed mean, mean +- 1.645 * sqrt(var / (n + 2)), clipped to 0..1. An estimate ABSTAINS (it
still says its figures, with reason words) when its support n is below MIN_SUPPORT (5: `thin_support`) or its
interval is wider than MAX_WIDTH (0.5: `wide_interval`). A key never observed has NO estimate (None): an untried
choice is never reported as failed. `counterexamples` is the decayed count of outcomes on the other side of one half
from the forecast, rounded; `age_days` is the time since the last observed outcome.

The three estimators (LeCun's world model, critic, and the ego model of section 4.8):
- `World`: P(effect | cues, choice) for each observable effect of relations.EFFECTS (target_changed,
  contradiction_appeared, goal_unresolved) - what may happen.
- `Critic`: the later measured cost of a choice at a decision point in a situation, trained only from observed later
  consequences (the point is part of the key: after_write and before_retry consequences never mix):
  cost = (unresolved + min(retries, RETRY_CAP) / RETRY_CAP + min(wasted seconds, SECONDS_CAP) / SECONDS_CAP) / 3,
  in 0..1, per (point, cues, choice).
- `Ego`: P(a channel's reading agreed with the later authoritative reading | environment class, channel) - "can I
  reliably establish it with the tools here", apart from "did it probably change".

`brier`, `log_loss` and `reliability` score forecasts against outcomes for evaluation.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import math

from . import relations

MIN_SUPPORT = 5
MAX_WIDTH = 0.5
HALF_LIFE_DAYS = 30.0
DAY = 86400.0
Z90 = 1.6448536269514722
RETRY_CAP = 3
SECONDS_CAP = 300.0
ABSTAIN_REASONS = ("thin_support", "wide_interval")


@dataclass(frozen=True)
class Estimate:
    """A forecast with what it rests on: support (decayed outcomes), the 90 % interval, the age of the newest outcome in
    days (None: none observed), the decayed count of counterexamples, the reasons it abstains (empty: it may be used),
    and the outcomes that were not observed (`missing`, never counted as failures)."""
    forecast: float
    support: float
    interval90: tuple
    age_days: float | None
    counterexamples: int
    abstain_reasons: tuple
    missing: int = 0

    @property
    def abstained(self) -> bool:
        return bool(self.abstain_reasons)


@dataclass(frozen=True)
class Cell:
    """The decayed counts of one key, as of `at` (the time they were decayed to; None: nothing observed yet)."""
    n: float = 0.0
    s: float = 0.0
    ss: float = 0.0
    hi: float = 0.0
    missing: int = 0
    internal: int = 0
    at: float | None = None
    last_at: float | None = None


def decay(half_life_days: float, seconds: float) -> float:
    """The weight of an outcome `seconds` old: 0.5 ** (age / half-life)."""
    return 0.5 ** (max(seconds, 0.0) / (half_life_days * DAY))


def _number(value, what, low=None, high=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{what} must be a finite number")
    if (low is not None and value < low) or (high is not None and value > high):
        raise ValueError(f"{what} must be within {low}..{high}")
    return float(value)


def merge(a: Cell, b: Cell, half_life_days: float = HALF_LIFE_DAYS) -> Cell:
    """The cell holding the outcomes of both `a` and `b` (each decayed to the later of their times, then summed)."""
    times = [c.at for c in (a, b) if c.at is not None]
    if not times:
        return Cell(missing=a.missing + b.missing, internal=a.internal + b.internal)
    ref = max(times)
    out = Cell(missing=a.missing + b.missing, internal=a.internal + b.internal, at=ref,
               last_at=max(c.last_at for c in (a, b) if c.last_at is not None))
    for c in (a, b):
        if c.at is not None:
            k = decay(half_life_days, ref - c.at)
            out = replace(out, n=out.n + c.n * k, s=out.s + c.s * k, ss=out.ss + c.ss * k, hi=out.hi + c.hi * k)
    return out


class Table:
    """Decayed counts per key (module docstring). `add` is incremental; `cell(key, now)` reads a key decayed to now."""

    def __init__(self, half_life_days: float = HALF_LIFE_DAYS):
        self.half_life_days = _number(half_life_days, "half-life", 1e-9)
        self._cells: dict = {}

    def add(self, key: str, value, at: float, *, internal: bool = False, own: bool = False) -> None:
        """Count one outcome of `key` at time `at`: `value` in 0..1, or None when it was not observed (missing).
        `internal`: its source is internal (kept apart, never an outcome). `own`: the loop's own reading settled it:
        counted as an outcome like any other AND marked in `internal` (a missing own reading is only missing)."""
        relations.parse_key(key)
        at = _number(at, "at", 0)
        cell = self._cells.get(key, Cell())
        if internal and not own:
            self._cells[key] = replace(cell, internal=cell.internal + 1)
            return
        if own and value is not None:
            cell = replace(cell, internal=cell.internal + 1)
            self._cells[key] = cell
        if value is None:
            self._cells[key] = replace(cell, missing=cell.missing + 1)
            return
        value = _number(value, "an outcome", 0, 1)
        if cell.at is None or at >= cell.at:
            k = 1.0 if cell.at is None else decay(self.half_life_days, at - cell.at)
            w, ref = 1.0, at
        else:                                    # an older outcome arriving late: weighted by its own age
            k, w, ref = 1.0, decay(self.half_life_days, cell.at - at), cell.at
        self._cells[key] = replace(cell, n=cell.n * k + w, s=cell.s * k + w * value, ss=cell.ss * k + w * value * value,
                                   hi=cell.hi * k + (w if value > 0.5 else 0.0), at=ref,
                                   last_at=at if cell.last_at is None else max(cell.last_at, at))

    def load(self, key: str, cell: Cell) -> None:
        """Put a stored cell back (store.py reads them from foresight_assoc)."""
        relations.parse_key(key)
        self._cells[key] = cell

    def keys(self):
        return sorted(self._cells)

    def raw(self, key: str) -> Cell | None:
        """The cell as stored (not decayed), or None."""
        return self._cells.get(key)

    def cell(self, key: str, now: float) -> Cell | None:
        """The cell of `key` decayed to `now` (None: never counted)."""
        cell = self._cells.get(key)
        if cell is None or cell.at is None:
            return cell
        k = decay(self.half_life_days, now - cell.at)
        return replace(cell, n=cell.n * k, s=cell.s * k, ss=cell.ss * k, hi=cell.hi * k, at=max(now, cell.at))


# ---- the arithmetic ---------------------------------------------------------------------------------------------------

def _betacf(a, b, x):
    """Continued fraction of the incomplete beta function (modified Lentz)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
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
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return h


def beta_cdf(a: float, b: float, x: float) -> float:
    """The regularised incomplete beta function I_x(a, b) (a, b > 0)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def beta_quantile(a: float, b: float, p: float) -> float:
    """The p-quantile of Beta(a, b), by bisection (deterministic, 1e-12)."""
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if beta_cdf(a, b, mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _age(cell, now):
    return None if cell.last_at is None else max(now - cell.last_at, 0.0) / DAY


def _reasons(n, lo, hi, min_support, max_width):
    out = []
    if n < min_support:
        out.append("thin_support")
    if hi - lo > max_width:
        out.append("wide_interval")
    return tuple(out)


def binary_estimate(cell: Cell, now: float, *, min_support: float = MIN_SUPPORT,
                    max_width: float = MAX_WIDTH) -> Estimate:
    """The Beta(1, 1)-smoothed estimate of a 0/1 outcome from a cell decayed to now."""
    a, b = 1.0 + cell.s, 1.0 + cell.n - cell.s
    forecast = a / (a + b)
    lo, hi = beta_quantile(a, b, 0.05), beta_quantile(a, b, 0.95)
    against = cell.n - cell.s if forecast >= 0.5 else cell.s
    return Estimate(forecast, cell.n, (lo, hi), _age(cell, now), int(round(against)),
                    _reasons(cell.n, lo, hi, min_support, max_width), cell.missing)


def mean_estimate(cell: Cell, now: float, *, min_support: float = MIN_SUPPORT,
                  max_width: float = MAX_WIDTH) -> Estimate:
    """The smoothed mean of an outcome in 0..1 (two pseudo-outcomes 0 and 1) with its normal 90 % interval."""
    n, s, ss = cell.n + 2.0, cell.s + 1.0, cell.ss + 1.0
    mean = s / n
    sd = math.sqrt(max(ss / n - mean * mean, 0.0) / n)
    lo, hi = max(mean - Z90 * sd, 0.0), min(mean + Z90 * sd, 1.0)
    against = cell.n - cell.hi if mean >= 0.5 else cell.hi
    return Estimate(mean, cell.n, (lo, hi), _age(cell, now), int(round(against)),
                    _reasons(cell.n, lo, hi, min_support, max_width), cell.missing)


class _Estimator:
    kind = ""

    def __init__(self, half_life_days: float = HALF_LIFE_DAYS, *, min_support: float = MIN_SUPPORT,
                 max_width: float = MAX_WIDTH):
        self.table = Table(half_life_days)
        self.min_support, self.max_width = min_support, max_width

    def _read(self, key, now, how):
        cell = self.table.cell(key, now)
        if cell is None:
            return None                                  # untried: no estimate, never "failed"
        return how(cell, now, min_support=self.min_support, max_width=self.max_width)

    def internal(self, key: str) -> int:
        """How many internal-source outcomes were kept apart for `key`."""
        cell = self.table.raw(key)
        return 0 if cell is None else cell.internal


class World(_Estimator):
    """P(effect | cues, choice) for each word of relations.EFFECTS."""
    kind = "world"

    @staticmethod
    def key(cues, choice: str, effect: str) -> str:
        relations.check_word(choice, relations.CHOICES, "choice")
        relations.check_word(effect, relations.EFFECTS, "effect")
        return relations.key(cues, choice, effect)

    def observe(self, cues, choice: str, effects, at: float, *, internal: bool = False, own: bool = False) -> None:
        """Count what followed `choice` in `cues`: `effects` the effect words observed (the others did not happen), or
        None when the outcome was not observed (every effect counted missing)."""
        seen = None if effects is None else set(effects)
        if seen is not None and not seen <= set(relations.EFFECTS):
            raise ValueError("effects are words of relations.EFFECTS")
        for effect in relations.EFFECTS:
            self.table.add(self.key(cues, choice, effect), None if seen is None else float(effect in seen), at,
                           internal=internal, own=own)

    def estimate(self, cues, choice: str, effect: str, now: float) -> Estimate | None:
        return self._read(self.key(cues, choice, effect), now, binary_estimate)


def critic_cost(unresolved: bool, retries: int, wasted_seconds: float) -> float:
    """The later measured cost of one decision in 0..1 (module docstring)."""
    if not isinstance(unresolved, bool):
        raise ValueError("unresolved is True or False")
    if isinstance(retries, bool) or not isinstance(retries, int) or retries < 0:
        raise ValueError("retries is a whole number >= 0")
    seconds = _number(wasted_seconds, "wasted seconds", 0)
    return (float(unresolved) + min(retries, RETRY_CAP) / RETRY_CAP + min(seconds, SECONDS_CAP) / SECONDS_CAP) / 3


class Critic(_Estimator):
    """The later measured cost of a choice in a situation, per (cues, choice), from observed consequences only."""
    kind = "critic"

    @staticmethod
    def key(point: str, cues, choice: str) -> str:
        relations.check_word(point, relations.DECISION_POINTS, "decision point")
        relations.check_word(choice, relations.CHOICES, "choice")
        return relations.key(point, cues, choice)

    def observe(self, point: str, cues, choice: str, at: float, *, unresolved: bool | None, retries: int = 0,
                wasted_seconds: float = 0.0, internal: bool = False, own: bool = False) -> None:
        """Count the measured consequence of `choice` at `point` in `cues`; `unresolved` None: the later consequence
        was not observed (missing)."""
        value = None if unresolved is None else critic_cost(unresolved, retries, wasted_seconds)
        self.table.add(self.key(point, cues, choice), value, at, internal=internal, own=own)

    def estimate(self, point: str, cues, choice: str, now: float) -> Estimate | None:
        return self._read(self.key(point, cues, choice), now, mean_estimate)


class Ego(_Estimator):
    """P(a channel's reading agreed with the later authoritative reading | environment class, channel)."""
    kind = "ego"

    @staticmethod
    def key(env_class: str, channel: str) -> str:
        relations.check_word(channel, relations.CHANNELS, "channel")
        if env_class in relations.KEY_WORDS and env_class != relations.ANY_CLASS:
            raise ValueError("an environment class is a 16-hex digest or 'any'")
        return relations.key(env_class, channel)

    def observe(self, env_class: str, channel: str, agreed: bool | None, at: float, *,
                internal: bool = False, own: bool = False) -> None:
        """Count whether the channel's reading agreed with the later authoritative one (None: no authoritative reading
        came)."""
        if agreed is not None and not isinstance(agreed, bool):
            raise ValueError("agreed is True, False or None")
        self.table.add(self.key(env_class, channel), None if agreed is None else float(agreed), at, internal=internal,
                       own=own)

    def estimate(self, env_class: str, channel: str, now: float) -> Estimate | None:
        return self._read(self.key(env_class, channel), now, binary_estimate)


class CueWarning(_Estimator):
    """The acquired warning (PREDICTIVE A1): P(the later cost was above COSTLY | one cue word present), per word of
    relations.CUE_WORDS, from the cue associations learn._count writes. It only recommends attention (a check)."""
    kind = "cue"

    @staticmethod
    def key(word: str) -> str:
        relations.check_word(word, relations.CUE_WORDS, "cue word")
        return relations.key(word)

    def estimate(self, word: str, now: float) -> Estimate | None:
        return self._read(self.key(word), now, binary_estimate)

    def fired(self, cues, now: float, threshold: float = 0.5) -> tuple:
        """The words of `cues` whose estimate is supported (not abstaining) and at or above `threshold`: a cue set
        learned to precede a costly outcome. A word learned harmless (supported, below it) or without support adds
        nothing."""
        out = []
        for word in cues.words:
            e = self.estimate(word, now)
            if e is not None and not e.abstained and e.forecast >= threshold:
                out.append(word)
        return tuple(out)


# ---- evaluation -------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Bin:
    """One bin of a reliability table: the forecast range [lo, hi), how many forecasts fell in it, their mean, and the
    observed rate of the event among them (None when empty)."""
    lo: float
    hi: float
    n: int
    mean_forecast: float | None
    observed: float | None


def _pairs(forecasts, outcomes):
    f = [_number(x, "a forecast", 0, 1) for x in forecasts]
    o = [float(bool(x)) for x in outcomes]
    if len(f) != len(o) or not f:
        raise ValueError("as many outcomes as forecasts, at least one")
    return f, o


def brier(forecasts, outcomes) -> float:
    """The mean squared difference between forecasts (0..1) and outcomes (0/1)."""
    f, o = _pairs(forecasts, outcomes)
    return math.fsum((a - b) ** 2 for a, b in zip(f, o)) / len(f)


def log_loss(forecasts, outcomes, eps: float = 1e-6) -> float:
    """The mean negative log-likelihood of the outcomes, forecasts clipped to [eps, 1 - eps]."""
    f, o = _pairs(forecasts, outcomes)
    return -math.fsum(math.log(min(max(a, eps), 1 - eps)) if b else math.log(1 - min(max(a, eps), 1 - eps))
                      for a, b in zip(f, o)) / len(f)


def reliability(forecasts, outcomes, bins: int = 10) -> tuple:
    """The reliability table: `bins` equal forecast ranges (the last includes 1), each a Bin."""
    f, o = _pairs(forecasts, outcomes)
    out = []
    for i in range(bins):
        lo, hi = i / bins, (i + 1) / bins
        members = [(a, b) for a, b in zip(f, o) if lo <= a < hi or (i == bins - 1 and a == 1.0)]
        out.append(Bin(lo, hi, len(members),
                       math.fsum(a for a, _ in members) / len(members) if members else None,
                       math.fsum(b for _, b in members) / len(members) if members else None))
    return tuple(out)
