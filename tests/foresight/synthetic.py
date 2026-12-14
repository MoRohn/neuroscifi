"""Synthetic decision records for the foresight tests and for the next lanes (PREDICTIVE AM11: lane learn does not
wait for lane action). Not product code: nothing under src/ imports it.

`record(...)` is one decision as the two halves the store takes: the keyword arguments of store.commit (before the
result) and of store.resolve (after it). `stream(seed, n, situations, ...)` draws n of them from seeded situations
(Situation: the cues, the choice, the allowed alternatives, the probability that the goal stays unresolved, the
probability of each effect, the retries and wasted seconds when it does, the outcome source), one minute apart.
`write(db, records)` commits and resolves them in order and returns their ids. Every value is a fixed word, a number
or a digest: the records carry no content.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import random

from neuroscifi.foresight import relations, store

T0 = 1_800_000_000.0
DAY = 86_400.0
ACTION_ALLOWED = ("fresh_read", "other_view", "retry", "ask", "defer", "finish")


def scope(name: str) -> str:
    """A fixed 64-hex scope key for a test (the product makes them with config.scope_key)."""
    return hashlib.sha256(f"scope:{name}".encode()).hexdigest()


def record(*, scope: str, cues: relations.Cues, chosen: str, at: float, allowed=ACTION_ALLOWED,
           point: str = "after_write", domain: str = "action", existing: str | None = None, mode: str = "observe",
           resolution: str = "supported", source: str = "authoritative_read", attribution: str = "none",
           observed=(), unresolved: bool | None = False, retries: int = 0, seconds: float = 0.0, delay: float = 30.0,
           **context) -> dict:
    """One synthetic decision: {"commit": store.commit kwargs, "resolve": store.resolve kwargs}. `context`: more
    commit keywords (channel, env_class, skill, reflex_applies, reflex_state, write_uncertain, budget_remaining, ...)."""
    allowed = tuple(dict.fromkeys((*allowed, chosen)))
    commit = {"domain": domain, "scope": scope, "point": point, "cues": cues, "allowed": allowed, "chosen": chosen,
              "existing": existing or chosen, "now": at, "mode": mode, "budget_remaining": 10.0,
              "verify_reserve": 1.0} | context
    if source == relations.MISSING_SOURCE:
        resolve = {"resolution": "unknown", "source": source, "attribution": "none", "observed": None,
                   "unresolved": None, "now": at + delay}
    else:
        resolve = {"resolution": resolution, "source": source, "attribution": attribution,
                   "observed": None if observed is None else tuple(observed), "unresolved": unresolved,
                   "retries": retries, "seconds": seconds, "now": at + delay}
    return {"commit": commit, "resolve": resolve}


@dataclass(frozen=True)
class Situation:
    """A seeded situation: what is chosen in which cues, and what follows (probabilities)."""
    cues: relations.Cues
    chosen: str
    p_unresolved: float = 0.0
    effects: dict = field(default_factory=dict)          # {effect word: probability}
    retries: int = 0
    seconds: float = 0.0
    source: str = "authoritative_read"
    allowed: tuple = ACTION_ALLOWED
    point: str = "after_write"
    context: dict = field(default_factory=dict)


def stream(seed: int, n: int, situations, *, scope: str, start: float = T0, step: float = 60.0,
           weights=None) -> list:
    """n records drawn from `situations` (by `weights`, else evenly), outcomes drawn by each situation's
    probabilities, from one seeded generator."""
    rng = random.Random(seed)
    situations = list(situations)
    out = []
    for i in range(n):
        s = rng.choices(situations, weights=weights)[0] if weights else situations[i % len(situations)]
        unresolved = rng.random() < s.p_unresolved
        observed = tuple(e for e in relations.EFFECTS if rng.random() < s.effects.get(e, 0.0))
        out.append(record(scope=scope, cues=s.cues, chosen=s.chosen, at=start + i * step, allowed=s.allowed,
                          point=s.point, resolution="contradicted" if unresolved else "supported", source=s.source,
                          observed=observed, unresolved=unresolved, retries=s.retries if unresolved else 0,
                          seconds=s.seconds if unresolved else 0.0, **s.context))
    return out


def write(db, records) -> list:
    """Commit and resolve each record in order; returns the decision ids."""
    ids = []
    for r in records:
        decision_id = store.commit(db, **r["commit"])
        store.resolve(db, decision_id, **r["resolve"])
        ids.append(decision_id)
    return ids
