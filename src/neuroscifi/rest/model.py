"""How long until a person returns, from the lengths of their own earlier gaps. Pure: every row, time and zone is given,
and the same rows give the same answer.

The estimate is a discrete-time Kaplan-Meier curve on bins of five minutes, conditional on the time already waited. A
gap that ended for another reason than the person's return (suspend, restart, a watch that stopped) is censored: it
counts for the bins it was surely seen in and never as a return. Buckets leave a gap's length open by up to a bin at each
end; whichever reading makes the time shorter is used (`_last`).

An earlier gap counts less the older it is (HALF_LIFE_DAYS) and the less its circumstances resemble today's (MISMATCH per
factor: time of day, weekend, how long the session before was, how the person was speaking, how often they came that
day). A rare circumstance thus leans on the person's whole history. `lower` is Wilson's one-sided bound at the effective
number of gaps whose outcome is known.

An estimate is used only after `failing` finds nothing in the person's own forecasts, each written before its outcome.
The numbers below are fixed before any real history was seen and are changed with the model's VERSION only.
"""
from __future__ import annotations

from bisect import bisect_right
from datetime import datetime, timedelta
from typing import NamedTuple

VERSION = "rest_time_v1"
BIN = 300                                           # seconds: a bucket of rest_gaps
GRID = 144                                          # bins: nothing is said past 12 hours
HORIZONS = (5, 15, 30, 60)                          # minutes
ENTRY = 15                                          # minutes that must be likely for a period to open
SURE = 0.90                                         # calibrated survival a horizon needs
HALF_LIFE_DAYS = 30.0
MISMATCH = 0.25
Z = 1.6449                                          # one-sided 95 %

MIN_GAPS, MIN_DAYS = 60, 14                         # check 1: gaps that ended in a return, local days they lie on,
RECENT_DAYS, MIN_RECENT = 14, 10                    # and how many of those days are among the last fourteen
BRIER_AT, BRIER_MARGIN = 30, 0.01                   # check 2: better than the same curve without circumstances
PROOF_AT, MIN_RESOLVED, MIN_TRUE = (15, 30), 20, 0.85               # check 3: forecasts of at least SURE that came true
ENTRIES, MAX_EARLY = 30, 0.15                       # check 4: the model's own entries, and returns within ENTRY
DRIFT_WINDOW, DRIFT_TRUE, DRIFT_WEIGHT = 20, 0.75, 0.25             # check 5
SCALE_FROM = 0.80                                   # forecasts from here on show how far survival is overstated

CHECKS = ("thin_history", "drift", "no_better_than_base", "unreliable", "early_returns")


class Spell(NamedTuple):
    start: int                                      # bucket
    length: int                                     # buckets from start to end
    returned: bool                                  # False: censored
    context: tuple = ()
    weight: float = 1.0


class Estimate(NamedTuple):
    p: float
    base: float                                     # the same without regard to circumstances
    lower: float


class Scored(NamedTuple):
    """An answered forecast."""
    at: float
    horizon: int                                    # minutes
    p: float
    base: float
    hit: bool
    shadow: bool = False                            # the model's own entry


# ---- the history -----------------------------------------------------------------------------------------------------

def spells(gaps, tz, now: float, *, since: float = 0.0, flagged: float | None = None) -> list[Spell]:
    """The closed gaps from `since` on, none that was scripted. Those before `flagged` (a drift) weigh a quarter."""
    real = [g for g in gaps if not g["scripted"]]
    starts = sorted(g["start_bucket"] for g in real)
    out = []
    for g in real:
        at = g["start_bucket"] * BIN
        if g["ended"] != "open" and at >= since:
            weight = 0.5 ** (max(now - at, 0.0) / 86400 / HALF_LIFE_DAYS)
            out.append(Spell(g["start_bucket"], g["end_bucket"] - g["start_bucket"], g["ended"] == "returned",
                             context(g, starts, tz), weight * (DRIFT_WEIGHT if flagged and at < flagged else 1.0)))
    return out


def context(gap, starts, tz) -> tuple:
    """The circumstances in which a gap began. `starts`: the sorted start buckets of the person's gaps."""
    begun = gap["start_bucket"]
    local = datetime.fromtimestamp(begun * BIN, tz)
    sessions = bisect_right(starts, begun) - bisect_right(starts, begun - 86400 // BIN)
    return (local.hour // 6, local.weekday() >= 5, gap["prev_session"], gap["modality"] in ("voice", "pocket"),
            sessions > 3)


# ---- the curve -------------------------------------------------------------------------------------------------------

def _last(s: Spell, e: int) -> int | None:
    """The bin a spell leaves the count in, seen from `e` bins on, or None when it is no longer there. Its true length is
    between length-1 and length+1 bins: a return counts as possibly still away at `e`, and as back at the earliest."""
    if s.returned:
        return max(s.length - 1, e) if s.length >= e else None
    return s.length - 1 if s.length - 1 > e else None


def curve(weighted, e: int, t: int) -> tuple[float, float]:
    """(the probability of `t` more bins after `e`, the effective number of gaps whose outcome is known). `weighted`:
    [(spell, weight)]. (0, 0) where nobody was seen."""
    seen = [(s.returned, last, w) for s, w in weighted if (last := _last(s, e)) is not None]
    p = 1.0
    for j in range(e, e + t):
        risk = sum(w for returned, last, w in seen if last > j or (returned and last == j))
        if j >= GRID or risk <= 0:
            return 0.0, 0.0
        p *= 1 - sum(w for returned, last, w in seen if returned and last == j) / risk
    known = [w for returned, last, w in seen if returned or last >= e + t]
    return max(p, 0.0), sum(known) ** 2 / sum(w * w for w in known) if known else 0.0


def wilson(p: float, n: float) -> float:
    """The lower end of Wilson's interval for a share `p` of `n`."""
    if n <= 0:
        return 0.0
    z2 = Z * Z
    return max(0.0, (p + z2 / (2 * n) - Z * (p * (1 - p) / n + z2 / (4 * n * n)) ** 0.5) / (1 + z2 / n))


def _likened(history, now_context):
    return [(s, s.weight * MISMATCH ** sum(a != b for a, b in zip(s.context, now_context))) for s in history]


def estimate(history, now_context, elapsed: float, horizons=HORIZONS) -> dict[int, Estimate]:
    """{minutes: Estimate} after `elapsed` seconds. A longer horizon is never the likelier one."""
    e, out, least = int(elapsed // BIN), {}, 1.0
    likened, plain = _likened(history, now_context), [(s, s.weight) for s in history]
    for minutes in horizons:
        bins = minutes * 60 // BIN
        p, n = curve(likened, e, bins)
        least = min(least, wilson(p, n))
        out[minutes] = Estimate(p, curve(plain, e, bins)[0], least)
    return out


def median(history, now_context, elapsed: float) -> int:
    """Minutes until the curve is at one half or lower, at most to the end of the grid."""
    e, likened = int(elapsed // BIN), _likened(history, now_context)
    t = next((t for t in range(1, GRID - e) if curve(likened, e, t)[0] <= 0.5), max(GRID - e, 0))
    return t * BIN // 60


# ---- may it be used? -------------------------------------------------------------------------------------------------

def thin(history, tz, now: float) -> bool:
    """Check 1 fails: too few returns, on too few days, or too few of late."""
    days = {datetime.fromtimestamp(s.start * BIN, tz).date() for s in history if s.returned}
    first = datetime.fromtimestamp(now, tz).date() - timedelta(days=RECENT_DAYS - 1)
    return (sum(s.returned for s in history) < MIN_GAPS or len(days) < MIN_DAYS
            or sum(d >= first for d in days) < MIN_RECENT)


def _sure(scored, horizons):
    return [s for s in scored if not s.shadow and s.horizon in horizons and s.p >= SURE]


def reliability(scored, horizons) -> tuple[int, int]:
    """(how many forecasts of at least SURE were answered, how many came true)."""
    sure = _sure(scored, horizons)
    return len(sure), sum(s.hit for s in sure)


def proven(scored, *horizons) -> bool:
    n, hits = reliability(scored, horizons)
    return n >= MIN_RESOLVED and hits >= MIN_TRUE * n


def scale(scored, horizon: int) -> float:
    """What survival at a horizon is multiplied by: how much less often forecasts came true than they said."""
    said = [s for s in scored if not s.shadow and s.horizon == horizon and s.p >= SCALE_FROM]
    return min(1.0, sum(s.hit for s in said) / sum(s.p for s in said)) if said else 1.0


def drift(scored) -> tuple[bool, float | None]:
    """(whether the latest sure forecasts fail too often, since when the latest such run lasts or lasted)."""
    sure = _sure(scored, PROOF_AT)
    bad = [sum(s.hit for s in sure[i - DRIFT_WINDOW:i]) < DRIFT_TRUE * DRIFT_WINDOW
           for i in range(DRIFT_WINDOW, len(sure) + 1)]
    if True not in bad:
        return False, None
    i = len(bad) - 1 - bad[::-1].index(True)
    while i and bad[i - 1]:
        i -= 1
    return bad[-1], sure[i + DRIFT_WINDOW - 1].at


def failing(history, scored, tz, now: float) -> str | None:
    """The first of CHECKS that does not hold, or None: the person's own timing may be used. `scored` in time order."""
    if thin(history, tz, now):
        return "thin_history"
    if drift(scored)[0]:
        return "drift"
    at = [s for s in scored if not s.shadow and s.horizon == BRIER_AT]
    gain = sum((s.base - s.hit) ** 2 - (s.p - s.hit) ** 2 for s in at)
    if len(at) < MIN_RESOLVED or gain < BRIER_MARGIN * len(at):
        return "no_better_than_base"
    if not proven(scored, *PROOF_AT):
        return "unreliable"
    entries = [s for s in scored if s.shadow][-ENTRIES:]
    if len(entries) < ENTRIES or sum(not s.hit for s in entries) > MAX_EARLY * ENTRIES:
        return "early_returns"
    return None
