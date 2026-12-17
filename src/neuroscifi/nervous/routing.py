"""Routing: which level (and device) carries out the next operation (NERVOUS SPEC section 12).

- The statistic (12.1): one `nervous_routes` row per (env_class, environment, verb, level, device), plus the aggregate
  row with env_class `'*'` per (environment, verb, level, device). After every allowed, performed step `update`
  decays both counts by `0.5 ** (age / half life)`, adds 1 to `s` on a pass and to `f` on a fail (0.5 to each on
  `unknown`), counts `n`, and moves the running means of latency and tokens with weight 1/min(n, 50). Refused steps
  never update a route; a level that is not available is not an arm.
- The selection rule (12.2), `choose`: the arms are the (level, device) pairs whose device holds a grant for the
  environment, whose provider is available, and whose level the policy allows. Each arm's prior is
  Beta(1 + m * PRIOR, 1 + m * (1 - PRIOR)) with m = 2; the aggregate row adds pseudo-counts with weight
  min(4, s + f); rows of other classes whose affordance signature has a Jaccard similarity of at least 0.6 add their
  counts scaled by the similarity, capped at weight 4. The posterior adds the class's own counts. With the learned
  policy an arm is explored uniformly with probability `exploration_share`, else theta is sampled from each
  posterior with `random.Random(seed)` (seed: the first 16 hex of sha256(task id + ":" + step)) and the largest wins;
  when the two best differ by less than 0.02 the cheaper arm (latency_ms/1000 + tokens/1000) wins, then the hierarchy
  order, then `home`. With the fixed policy the first available level in LEVELS order on `home` is chosen.
- Cold start (12.3): with no rows the prior decides, so a cold choice prefers api > cli > structure > vision > input.
"""

from __future__ import annotations

import hashlib
import json
import random

from . import record
from .vocab import LEVELS

PRIOR = {"api": 0.80, "cli": 0.75, "structure": 0.65, "vision": 0.40, "input": 0.30}
M = 2
HIERARCHY_WEIGHT = 4.0
TRANSFER_WEIGHT = 4.0
TRANSFER_SIMILARITY = 0.6
TIE = 0.02
MEAN_WINDOW = 50
DAY = 86400.0
POINTS = {"pass": (1.0, 0.0), "fail": (0.0, 1.0), "unknown": (0.5, 0.5)}


def seed(task_id: str, step: int) -> int:
    """The step's sampling seed: the first 16 hex of sha256(task id + ":" + step), as an integer."""
    return int(hashlib.sha256(f"{task_id}:{step}".encode("utf-8")).hexdigest()[:16], 16)


def _decayed(row: dict | None, now: float, half_life_days: float) -> dict:
    if row is None:
        return {"s": 0.0, "f": 0.0, "n": 0, "latency_ms": 0.0, "tokens": 0.0}
    age = max(0.0, now - row["updated_at"])
    factor = 0.5 ** (age / (half_life_days * DAY)) if half_life_days > 0 else 1.0
    return {"s": row["s"] * factor, "f": row["f"] * factor, "n": row["n"], "latency_ms": row["latency_ms"],
            "tokens": row["tokens"]}


def update(db, step: dict, now: float, *, half_life_days: float = 60) -> None:
    """Move the class row and the aggregate row of one allowed, performed step. `step` holds env_class, environment,
    verb, level, device, verdict, latency_ms and tokens. Inside the caller's transaction or one of its own."""
    ds, df = POINTS[step["verdict"]]
    with record.transaction(db):
        for env_class in (step["env_class"], "*"):
            key = (env_class, step["environment"], step["verb"], step["level"], step["device"])
            row = _decayed(record.route(db, key), now, half_life_days)
            n = row["n"] + 1
            weight = 1.0 / min(n, MEAN_WINDOW)
            record.put_route(db, key, {
                "s": row["s"] + ds, "f": row["f"] + df, "n": n,
                "latency_ms": row["latency_ms"] + weight * (max(0, step.get("latency_ms") or 0) - row["latency_ms"]),
                "tokens": row["tokens"] + weight * (max(0, step.get("tokens") or 0) - row["tokens"]),
                "updated_at": now})


def unlearn(db, step: dict, at: float, now: float, *, half_life_days: float = 60) -> None:
    """Take back what `update` added for one step performed at `at` (a retired skill's reflex step, spec v1 N-f): the
    count, and the step's points as decayed to `now` (the decay is a product of factors, so this is what is left of
    them). The latency and token means stay as they are: a running mean cannot be taken back. Caller's transaction."""
    ds, df = POINTS[step["verdict"]]
    factor = 0.5 ** (max(0.0, now - at) / (half_life_days * DAY)) if half_life_days > 0 else 1.0
    for env_class in (step["env_class"], "*"):
        key = (env_class, step["environment"], step["verb"], step["level"], step["device"])
        found = record.route(db, key)
        if found is None or found["n"] <= 0:
            continue
        row = _decayed(found, now, half_life_days)
        record.put_route(db, key, {"s": max(0.0, row["s"] - ds * factor), "f": max(0.0, row["f"] - df * factor),
                                   "n": row["n"] - 1, "latency_ms": row["latency_ms"], "tokens": row["tokens"],
                                   "updated_at": now})


def jaccard(a, b) -> float:
    left = {json.dumps(x, sort_keys=True) for x in a or ()}
    right = {json.dumps(x, sort_keys=True) for x in b or ()}
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def _posterior(db, environment: str, env_class: str, verb: str, level: str, device: str, rows: list,
               signatures: dict) -> tuple[float, float, float]:
    """(alpha, beta, cost) of one arm."""
    alpha = 1 + M * PRIOR[level]
    beta = 1 + M * (1 - PRIOR[level])
    own = record.route(db, (env_class, environment, verb, level, device))
    agg = record.route(db, ("*", environment, verb, level, device))
    if agg is not None and agg["s"] + agg["f"] > 0:
        total = agg["s"] + agg["f"]
        w = min(HIERARCHY_WEIGHT, total)
        alpha += w * agg["s"] / total
        beta += w * agg["f"] / total
    mine = signatures.get(env_class)
    ts = tf = 0.0
    for row in rows:
        if row["env_class"] in ("*", env_class) or row["level"] != level or row["device"] != device:
            continue
        similarity = jaccard(mine, signatures.get(row["env_class"])) if mine is not None else 0.0
        if similarity >= TRANSFER_SIMILARITY:
            ts += similarity * row["s"]
            tf += similarity * row["f"]
    if ts + tf > TRANSFER_WEIGHT:
        scale = TRANSFER_WEIGHT / (ts + tf)
        ts, tf = ts * scale, tf * scale
    alpha += ts
    beta += tf
    cost = 0.0
    if own is not None:
        alpha += own["s"]
        beta += own["f"]
        cost = own["latency_ms"] / 1000 + own["tokens"] / 1000
    return alpha, beta, cost


def choose(db, env, verb: str, levels_available, devices, seed_value: int, policy, *, env_class: str,
           exploration_share: float = 0.10, exclude=()) -> tuple[str, str, float | None, bool] | None:
    """(level, device, theta, explored) for the next operation of `verb` in `env` (anything with `kind`), or None when
    no arm is left. `levels_available` are the levels whose provider is available; `devices` hold a grant for the
    environment; `exclude` are (level, device) pairs already tried for this step (the ladder's switch_level)."""
    allowed = [lv for lv in LEVELS if lv in set(levels_available) and lv in policy.levels]
    order = sorted(devices, key=lambda d: (d != "home", d))
    arms = [(lv, d) for lv in allowed for d in order if (lv, d) not in set(exclude)]
    if not arms:
        return None
    if policy.routing == "fixed" or not _learned_applies(db, env.kind):
        home = [a for a in arms if a[1] == "home"] or arms
        return home[0][0], home[0][1], None, False
    rng = random.Random(seed_value)
    explore = rng.random() < exploration_share
    rows = record.routes(db, env.kind, verb)
    signatures = record.signatures(db, env.kind)
    scored = []
    for level, device in arms:
        alpha, beta, cost = _posterior(db, env.kind, env_class, verb, level, device, rows, signatures)
        scored.append((rng.betavariate(alpha, beta), cost, level, device))
    if explore:
        theta, _cost, level, device = scored[rng.randrange(len(scored))]
        return level, device, round(theta, 4), True
    best = max(s[0] for s in scored)
    close = [s for s in scored if best - s[0] < TIE]
    close.sort(key=lambda s: (s[1], LEVELS.index(s[2]), s[3] != "home", s[3]))
    theta, _cost, level, device = close[0]
    return level, device, round(theta, 4), False


def _learned_applies(db, kind) -> bool:
    """Day 1 package 8: what routing learned is used unless the owner has undone it
    for this kind of place (instance/learning_gate.py); otherwise the fixed choice, as `routing="fixed"`."""
    from ..instance import learning_gate
    return learning_gate.applies(db, "routing", kind)


__all__ = ["DAY", "M", "MEAN_WINDOW", "POINTS", "PRIOR", "TIE", "TRANSFER_SIMILARITY", "choose", "jaccard", "seed",
           "update"]
