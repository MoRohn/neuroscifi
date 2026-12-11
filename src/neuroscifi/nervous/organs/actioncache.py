"""An action cache for one task, in memory: an action that once verified is found again without inference, checked by
predicate before and after it is used, and healed from its descriptor when the page changed under it (Stagehand's
action caching and self-healing, tech-research section 4, realised natively; Stagehand keys its cache by instruction
and page and re-runs inference when a cached selector fails).

- The key is (origin, intention key, target-descriptor digest):
  - origin: the page's scheme://host[:port] for a web percept (its `url` fact), else the environment id;
  - intention key: a digest of (verb, how, the casefolded and whitespace-collapsed object);
  - descriptor: {"role", "name", "nth", "anchors"} of the target entity, `anchors` being up to MAX_ANCHORS named
    ancestors (innermost first) and the nearest heading before it; its digest is sha256 over the canonical JSON.
- `store(origin, intention, how, handle, p, predicates=())` after a step verified (`pass`): the entry holds the
  descriptor, the resolved handle and the predicates that verified it. An entity the injection scan flagged, or one
  without a role, is never stored.
- `replay(origin, intention, how, p)` -> Replay(word, handle, key, predicates) or None:
  - `hit`: the one entry of (origin, intention key) whose handle still names an entity that passes the descriptor's
    `exists` predicate (role, name, nth among equals) on `p`;
  - `healed`: the handle is gone; the descriptor's role and name select exactly one entity of `p`, not flagged
    (two or more, flagged ones counted, is a miss: lane S2b, review 2 note N2); the entry now holds the new handle;
  - None (a miss): no entry, more than one entry for the intention, or no single entity re-resolved. The caller
    grounds by inference as usual.
  The caller passes the handle as `target` to the provider's `ground` (deterministic, no model call), adds the
  entry's `predicates` to the step's own, and after verification calls `confirm(key, verdict)`: `fail` evicts the
  entry (a cached action is never replayed past a failure), `pass` counts a use.
- Nothing is written to the record: no new table, nothing kept after the task (the loop drops the cache with it).

Call site proposed for the loop lane (loop.py is that lane's): `self.cache = actioncache.ActionCache()` in the loop's
constructor; in `attempt()`, before `provider.ground` at the structure level and only when the model named no target,
`hit = self.cache.replay(actioncache.origin(self.percept), intention, how, self.percept)` and, when `hit` is not None,
`target = hit.handle`; in `conclude()`, after `verify.verify`, `self.cache.confirm(hit.key, verdict.verdict)` for a
replayed step and `self.cache.store(actioncache.origin(pending.before), pending.intention, op.how, op.target,
pending.before, pending.predicates)` for a verified one.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from urllib.parse import urlsplit

from .. import hygiene, percept, predicates, verify

MAX_ANCHORS = 3
MAX_ENTRIES = 256
REPLAY_WORDS = ("hit", "healed")


@dataclass(frozen=True)
class Replay:
    word: str                    # REPLAY_WORDS
    handle: str
    key: tuple
    predicates: tuple = ()


@dataclass
class _Entry:
    descriptor: dict
    handle: str
    predicates: tuple
    uses: int = 0
    heals: int = 0
    how: str = ""


def origin(p: percept.Percept) -> str:
    """The origin of a web percept (scheme://host[:port]), else its environment id."""
    url = p.facts.get("url") if p.env_kind == "web" else None
    try:
        parts = urlsplit(url) if isinstance(url, str) else None
    except ValueError:
        parts = None
    if parts is not None and parts.scheme in ("http", "https") and parts.hostname:
        port = f":{parts.port}" if parts.port else ""
        return f"{parts.scheme}://{parts.hostname}{port}"
    return p.env_id


def intention_key(intention, how: str) -> str:
    obj = " ".join(str(getattr(intention, "object", "") or "").casefold().split())
    body = json.dumps([getattr(intention, "verb", None), how, obj], separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()[:16]


def _ancestors(p: percept.Percept, e: percept.Entity) -> list:
    out, seen, h = [], set(), e.parent
    while h is not None and h not in seen:
        seen.add(h)
        parent = p.entity(h)
        if parent is None:
            break
        if parent.name:
            out.append([parent.role, parent.name])
        h = parent.parent
    return out


def anchors(p: percept.Percept, e: percept.Entity) -> list:
    """Named ancestors (innermost first), then the nearest heading before the entity in document order."""
    out = _ancestors(p, e)[:MAX_ANCHORS - 1]
    index = next(i for i, x in enumerate(p.entities) if x.h == e.h)
    heading = next((x for x in reversed(p.entities[:index]) if x.role == "heading" and x.name), None)
    if heading is not None and [heading.role, heading.name] not in out:
        out.append([heading.role, heading.name])
    return out[:MAX_ANCHORS]


def _nth(p: percept.Percept, e: percept.Entity) -> int:
    same = [x.h for x in p.entities if x.role == e.role and x.name == e.name]
    return same.index(e.h)


def descriptor(p: percept.Percept, handle: str) -> dict | None:
    """The descriptor of the entity `handle` names in `p`, or None (absent, flagged, unnamed role)."""
    e = p.entity(handle)
    if e is None or not e.role or handle in (p.flags.get("injection") or ()):
        return None
    if e.name is not None and hygiene.flagged(e.name):
        return None
    return {"role": e.role, "name": e.name, "nth": _nth(p, e), "anchors": anchors(p, e)}


def digest(desc: dict) -> str:
    return hashlib.sha256(json.dumps(desc, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def _selector(desc: dict, *, nth: bool) -> dict:
    out = {"role": desc["role"]}
    if desc["name"] is not None:
        out["name"] = desc["name"]
    if nth and desc["name"] is not None:
        out["nth"] = desc["nth"]
    return out


class ActionCache:
    """The action cache of one task (module docstring)."""

    def __init__(self, limit: int = MAX_ENTRIES):
        self.limit = limit
        self.entries: dict[tuple, _Entry] = {}
        self.evicted = 0

    def store(self, origin_: str, intention, how: str, handle: str | None, p: percept.Percept,
              preds=()) -> tuple | None:
        """Keeps a verified action; returns its key, or None when it cannot be kept."""
        if handle is None:
            return None
        desc = descriptor(p, handle)
        if desc is None:
            return None
        kept = []
        for pred in preds or ():
            try:
                kept.append(predicates.parse(pred, literal=True))
            except predicates.PredicateError:
                continue
        key = (origin_, intention_key(intention, how), digest(desc))
        for other in [k for k in self.entries if k[:2] == key[:2] and k != key]:
            del self.entries[other]                   # one target per intention: the newest verified one
        if key not in self.entries and len(self.entries) >= self.limit:
            del self.entries[next(iter(self.entries))]
        self.entries[key] = _Entry(desc, handle, tuple(kept), how=how)
        return key

    def replay(self, origin_: str, intention, how: str, p: percept.Percept) -> Replay | None:
        prefix = (origin_, intention_key(intention, how))
        found = [(k, e) for k, e in self.entries.items() if k[:2] == prefix]
        if len(found) != 1:
            return None
        key, entry = found[0]
        flagged = set(p.flags.get("injection") or ())
        here = {"p": "exists", "target": {"h": entry.handle}}
        same = {"p": "exists", "target": _selector(entry.descriptor, nth=True)}
        if entry.handle not in flagged and verify.evaluate(here, None, p) == "pass" \
                and verify.evaluate(same, None, p) == "pass" and descriptor(p, entry.handle) is not None \
                and p.entity(entry.handle).role == entry.descriptor["role"] \
                and p.entity(entry.handle).name == entry.descriptor["name"]:
            return Replay("hit", entry.handle, key, entry.predicates)
        # lane S2b (review 2 note N2): a heal never retargets when the role and name appear more than once, flagged
        # entities counted (a planted lookalike sharing an anchor is never chosen by the anchors); inference grounds
        candidates = verify.select(_selector(entry.descriptor, nth=False), p)
        if len(candidates) != 1 or candidates[0].h in flagged or entry.descriptor["name"] is None:
            return None
        entry.handle = candidates[0].h
        entry.heals += 1
        return Replay("healed", entry.handle, key, entry.predicates)

    def confirm(self, key: tuple, verdict: str) -> None:
        """After a replayed step was verified: `fail` evicts the entry, `pass` counts a use."""
        entry = self.entries.get(key)
        if entry is None:
            return
        if verdict == "fail":
            del self.entries[key]
            self.evicted += 1
        elif verdict == "pass":
            entry.uses += 1


__all__ = ["ActionCache", "MAX_ANCHORS", "MAX_ENTRIES", "REPLAY_WORDS", "Replay", "anchors", "descriptor", "digest",
           "intention_key", "origin"]
