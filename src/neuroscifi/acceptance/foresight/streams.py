"""Decision streams for the PREDICTIVE experiments (replay_exp, predictor_exp, jepa): seeded synthetic records written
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


def fresh_from(path, folder) -> Path:
    """A new scratch individual in `folder` holding the resolved action decision records of the individual at `path`
    (read only), written through foresight's store (store.commit, store.resolve) and all pending: the whole experience
    with no version made from it yet. Only the words, numbers and digests a record is made of come along
    (research_transfer.load_source)."""
    from ...instance import store as instance_store
    from .research_transfer import load_source
    records = load_source(path)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "fresh.sqlite"
    if target.exists():
        target.unlink()
    db = instance_store.create(target, min((r["commit"]["now"] for r in records), default=T0))
    try:
        for r in records:
            decision_id = store.commit(db, **r["commit"])
            store.resolve(db, decision_id, **r["resolve"])
        db.commit()
    finally:
        db.close()
    return target


# ---- episodes (predictor_exp, jepa) -----------------------------------------------------------------------------------
#
# A synthetic episode is a short sequence of decisions after an acknowledged write, in one of three worlds (KINDS):
# `fine` (the write happened: a fresh read shows it), `echo` (the write was dropped while acknowledged: a read shows the
# old value, a retry succeeds half the time) and `stale` (the usual read lags: it shows the old value; the other view
# shows the truth). Each step's choice is drawn from ACTIONS by a seeded behaviour policy; what follows depends on the
# world and the choice. The cues of the next step are the relation words of what was seen; the observed effects are
# the three relational targets; a `finish` ends the episode (at most MAX_STEPS steps). A TEMPLATES template fixes the
# world and one cue that does not matter (`reversible` or not), and is the group of the held-out splits: its digest
# stands in the subgoal digest of every record of its episodes (`template_of` reads it back); each episode's digest is
# its goal digest. Refused steps (the act not performed) and missing results occur at small seeded rates, marked as
# streams.record does.

KINDS = ("fine", "echo", "stale")
ACTIONS = ("fresh_read", "other_view", "retry", "finish")
MAX_STEPS = 5
TEMPLATES = 24


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def template_digest(template: int) -> str:
    return _digest(f"template:{template}")


def _step(kind, choice, state, rng):
    """(next cue words, observed effects, goal resolved) of one step in a world (comment above)."""
    if choice == "finish":
        return set(), set() if state["done"] else {"goal_unresolved"}, state["done"]
    if choice == "retry":
        if kind == "echo" and not state["done"] and rng.random() < 0.5:
            state["written"] = True
        return {"acknowledged_only"}, {"goal_unresolved"} if not state["done"] else set(), state["done"]
    shows_truth = choice == "other_view" or (kind != "stale" and choice == "fresh_read")
    changed = kind != "echo" or state["written"]
    if shows_truth and changed:
        state["done"] = True
        return {"information_gained", "independent_observation"}, {"target_changed"}, True
    if shows_truth:
        return {"contradiction"}, {"contradiction_appeared", "goal_unresolved"}, False
    return {"stale", "contradiction"}, {"contradiction_appeared", "goal_unresolved"}, False


def episodes(seed: int, n: int, *, scope_key: str, start: float = T0, refused: float = 0.04,
             missing: float = 0.04) -> list:
    """n synthetic episodes (comment above) as lists of streams.record dicts (commit and resolve halves)."""
    rng = random.Random(f"episodes:{seed}")
    out, at = [], start
    for e in range(n):
        template = rng.randrange(TEMPLATES)
        kind = KINDS[template % len(KINDS)]
        extra = {"reversible"} if template % 2 else set()
        state = {"done": False, "written": False}
        words = {"acknowledged_only"} | ({"stale"} if kind == "stale" else set()) | extra
        goal, sub = _digest(f"episode:{seed}:{e}"), template_digest(template)
        steps = []
        for t in range(MAX_STEPS):
            choice = rng.choice(ACTIONS if t else ACTIONS[:3])
            cue_set = relations.cues(*words)
            status = "refused" if rng.random() < refused else "missing" if rng.random() < missing else "observed"
            if status == "refused":
                nxt, effects, done = set(words), {"goal_unresolved"}, state["done"]
            else:
                nxt, effects, done = _step(kind, choice, state, rng)
            s = Situation(cue_set, choice, allowed=ACTIONS, status=status,
                          context={"goal_digest": goal, "subgoal_digest": sub, "step": t})
            steps.append(record(s, scope_key=scope_key, at=at, unresolved=not done,
                                observed=tuple(sorted(effects))))
            at += 60.0
            if status != "refused" and choice == "finish":
                break
            words = (nxt | extra) if status != "refused" else words
        out.append(steps)
    return out


def template_of(d: dict) -> str:
    """The held-out group of a decision record: its subgoal digest (the synthetic template), else its goal digest,
    else its own id."""
    return d.get("subgoal_digest") or d.get("goal_digest") or d["id"]


def read_episodes(db) -> list:
    """The resolved decision records of `db` grouped by goal digest (else each alone), each group in step and commit
    order: [[record, ...], ...]. Records with an internal outcome source are left out (never external evidence)."""
    groups: dict = {}
    for d in store.decisions(db, resolved=True):
        if d["outcome_source"] in relations.INTERNAL_SOURCES:
            continue
        groups.setdefault(d["goal_digest"] or d["id"], []).append(d)
    return [sorted(g, key=lambda d: (d["step"], d["committed_at"], d["id"])) for g in groups.values()]


def status_of(d: dict) -> str:
    """observed, refused or missing: the reading of a record's resolution these experiments use (refused: nothing
    observed and the attribution `action_failure`, the act not performed; missing: nothing observed otherwise)."""
    if d["observed"] is not None and d["attribution"] != "observation_error":
        return "observed"
    return "refused" if d["attribution"] == "action_failure" else "missing"
