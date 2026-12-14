"""Decision streams for the PREDICTIVE experiments (replay_exp): seeded synthetic records written
through foresight's store, or a real individual's records read from a scratch copy of its file. Development only.

The synthetic generator follows tests/foresight/synthetic.py (which nothing under src/ may import): a `Situation` is
the cues, the choice, the allowed alternatives and what follows (the probability that the goal stays unresolved, the
probability of each effect, the retries and wasted seconds when it does, the outcome source); `stream` draws n
records from situations with one seeded generator, one minute apart; `write` commits and resolves them. Every value
is a fixed word, a number or a digest: no content.

`seeded_ids(seed)` makes foresight's ids come from a seeded generator while it is active, so the uniform replay order
(the SHA-256 of each record's id) is the same on every run of an experiment (the product's ids are random).
`scratch_copy(path, folder)` copies an individual's file with SQLite's backup API (the original is opened read-only
and never written) and returns the copy's path: experiments run only on copies.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import random
import sqlite3

from ...foresight import relations, store

T0 = 1_800_000_000.0
DAY = 86_400.0
ACTION_ALLOWED = ("fresh_read", "other_view", "retry", "ask", "defer", "finish")
LABEL = "development, exploratory, not evidence"


def scope(name: str) -> str:
    """A fixed 64-hex scope key (the product makes them with config.scope_key)."""
    return hashlib.sha256(f"scope:{name}".encode()).hexdigest()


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
    existing: str | None = None
    status: str = "observed"                             # observed, refused (not performed) or missing (not seen)
    context: dict = field(default_factory=dict)


def record(s: Situation, *, scope_key: str, at: float, unresolved: bool, observed: tuple, delay: float = 30.0) -> dict:
    """One decision as the two halves the store takes: {"commit": ..., "resolve": ...}."""
    allowed = tuple(dict.fromkeys((*s.allowed, s.chosen)))
    commit = {"domain": "action" if s.point != "reading_order" else "research", "scope": scope_key, "point": s.point,
              "cues": s.cues, "allowed": allowed, "chosen": s.chosen, "existing": s.existing or s.chosen, "now": at,
              "mode": "observe", "budget_remaining": 10.0, "verify_reserve": 1.0} | s.context
    if s.source == relations.MISSING_SOURCE or s.status == "missing":
        resolve = {"resolution": "unknown", "source": relations.MISSING_SOURCE, "attribution": "none",
                   "observed": None, "unresolved": None, "now": at + delay}
    elif s.status == "refused":
        resolve = {"resolution": "unknown", "source": s.source, "attribution": "action_failure", "observed": None,
                   "unresolved": True, "retries": 0, "seconds": 0.0, "now": at + delay}
    else:
        resolve = {"resolution": "contradicted" if unresolved else "supported", "source": s.source,
                   "attribution": "none", "observed": observed, "unresolved": unresolved,
                   "retries": s.retries if unresolved else 0, "seconds": s.seconds if unresolved else 0.0,
                   "now": at + delay}
    return {"commit": commit, "resolve": resolve, "status": s.status}


def stream(seed: int, n: int, situations, *, scope_key: str, start: float = T0, step: float = 60.0,
           weights=None) -> list:
    """n records drawn from `situations` (by `weights`, else in turn), outcomes drawn by each situation's
    probabilities, from one seeded generator."""
    rng = random.Random(seed)
    situations = list(situations)
    out = []
    for i in range(n):
        s = rng.choices(situations, weights=weights)[0] if weights else situations[i % len(situations)]
        unresolved = rng.random() < s.p_unresolved
        observed = tuple(e for e in relations.EFFECTS if rng.random() < s.effects.get(e, 0.0))
        out.append(record(s, scope_key=scope_key, at=start + i * step, unresolved=unresolved, observed=observed))
    return out


def write(db, records) -> list:
    """Commit and resolve each record in order; returns the decision ids."""
    ids = []
    for r in records:
        decision_id = store.commit(db, **r["commit"])
        store.resolve(db, decision_id, **r["resolve"])
        ids.append(decision_id)
    return ids


@contextmanager
def seeded_ids(seed: int):
    """foresight's ids from a seeded generator while active (module docstring)."""
    rng = random.Random(f"ids:{seed}")
    held = store.new_id
    store.new_id = lambda kind: store.PREFIXES[kind] + f"{rng.getrandbits(128):032x}"
    try:
        yield
    finally:
        store.new_id = held


def scratch_copy(path, folder) -> Path:
    """A copy of the individual's file at `path` in `folder` (module docstring)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "copy.sqlite"
    if target.exists():
        target.unlink()
    source = sqlite3.connect(f"file:{Path(path).resolve()}?mode=ro", uri=True)
    try:
        copy = sqlite3.connect(target)
        try:
            source.backup(copy)
        finally:
            copy.close()
    finally:
        source.close()
    return target

