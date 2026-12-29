"""Which step next, and what is expected of it: a fixed ranking over figures the caller read (pure; no table, no clock).

Three estimates, each from its own records, none reading another's answer:

- `demand(asked, now)`: how often a request of the class comes, from when its requests came. With n requests in the last
  90 days, the first `days` ago: (n + 0.5) / (days + 1) * 30 in 30 days.
- `timing(kind, runs)`: seconds to the step's first durable checkpoint (one sandbox trial of a `trial`; else the step) and
  to its end, from what finished steps of the kind took: the 90th percentile of the last 50, or COLD below MIN_RUNS.
- `worth(asked)`: seconds one use of a skill saves: what a request costs now less what one served by a skill costs, plus
  FAILED for the share of requests that did not end verified. A request costs its measured time, at least CALL seconds for
  each model call.

`score(...)` = P * uses in 30 days * seconds saved - COMPUTE * seconds the remaining steps take: seconds of the person's
time over 30 days. P is the product of how often each remaining kind of step succeeded (Beta, prior PRIOR). Waiting is 0.

`rank`: only a step whose checkpoint fits the time left, only a score above 0 (or a step OWED: a check of what is in
use already, which saves nothing by itself), the highest first, the older on a tie.
Nothing here is learned; the version recorded with each choice is VERSION.
"""
from __future__ import annotations

import math

OWED = ("settle", "lifecycle")
VERSION = "fixed_value"                             # vocab.SLOTS["selection", "rank"], the baseline
DAY = 86400.0
DEMAND_DAYS = 90
# (seconds to a checkpoint, to the end) before a kind has MIN_RUNS runs of its own
COLD = {"plan": (2.0, 2.0), "induce": (10.0, 10.0), "compose": (10.0, 10.0), "trial": (6.0, 90.0), "gate": (2.0, 2.0),
        "settle": (30.0, 30.0), "research": (2.0, 2.0), "harvest": (2.0, 2.0), "lifecycle": (6.0, 60.0)}
MIN_RUNS, RUNS = 5, 50
CALL = 2.0                                          # seconds a model call takes at least
FAILED = 300.0                                      # seconds a request that did not end verified stands for
COMPUTE = 0.02                                      # what a second of the machine's time counts, in the person's
PRIOR = (9.0, 1.0)                                  # a step kind nobody ran yet: nine in ten end as expected
REMAINING = {"plan": ("plan", "induce", "trial", "gate"), "induce": ("induce", "trial", "gate"),
             "compose": ("compose", "trial", "gate"),
             "trial": ("trial", "gate"), "gate": ("gate",), "settle": ("settle",),
             "research": ("research", "harvest"), "harvest": ("harvest",),
             "lifecycle": ("lifecycle",)}


def demand(asked: list[float], now: float) -> dict:
    asked = [at for at in asked if now - DEMAND_DAYS * DAY <= at <= now]
    days = (now - min(asked)) / DAY if asked else float(DEMAND_DAYS)
    return {"requests": len(asked), "days": round(days, 3), "uses_30d": round((len(asked) + 0.5) / (days + 1) * 30, 3)}


def _p90(values: list[float]) -> float:
    return sorted(values)[math.ceil(0.9 * len(values)) - 1]


def timing(kind: str, runs: list[tuple[float, float]]) -> dict:
    """`runs`: (seconds to the first checkpoint, seconds) of the finished steps of the kind, oldest first."""
    runs = runs[-RUNS:]
    check, done = COLD[kind] if len(runs) < MIN_RUNS else (_p90([c for c, _ in runs]), _p90([d for _, d in runs]))
    return {"runs": len(runs), "check_s": round(check, 3), "done_s": round(done, 3)}


def _cost(requests) -> float:
    return sum(max(r["seconds"], CALL * r["calls"]) for r in requests) / len(requests)


def worth(asked: list[dict]) -> dict:
    """`asked`: the class's requests (seconds, calls, reflex, verified)."""
    ordinary, served = [[r for r in asked if bool(r["reflex"]) == by] for by in (False, True)]
    now, served = _cost(ordinary) if ordinary else 0.0, _cost(served) if served else CALL
    failed = sum(not r["verified"] for r in ordinary) / len(ordinary) if ordinary else 0.0
    return {"now_s": round(now, 3), "with_s": round(served, 3), "failed_share": round(failed, 4),
            "saved_s": round(max(now - served, 0.0) + failed * FAILED, 3)}


def success(kind: str, outcomes: dict) -> float:
    """`outcomes`: {kind: (ended as expected, failed)}."""
    good, bad = outcomes.get(kind, (0, 0))
    return (PRIOR[0] + good) / (sum(PRIOR) + good + bad)


def score(kind: str, wanted: dict, value: dict, times: dict, outcomes: dict) -> float:
    """`times`: {kind: timing}."""
    p = math.prod(success(k, outcomes) for k in REMAINING[kind])
    return round(p * wanted["uses_30d"] * value["saved_s"] - COMPUTE * sum(times[k]["done_s"] for k in REMAINING[kind]), 3)


def rank(steps: list[dict], left: float) -> list[dict]:
    """The steps worth doing now, best first. Each has `kind`, `score`, `check_s` and `since` (when its need was noticed)."""
    return sorted((s for s in steps if s["check_s"] <= left and (s["score"] > 0 or s["kind"] in OWED)),
                  key=lambda s: (-s["score"], s["since"]))
