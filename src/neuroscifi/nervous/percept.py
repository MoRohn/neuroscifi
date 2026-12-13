"""The percept normal form (NERVOUS SPEC section 7.1-7.3, 7.6): `Percept`, `Entity`, `Affordance`, `TextBlock`,
`Change`; canonical JSON, the digest, the caps, `diff`, salience and `summary`. Pure.

Whatever a level perceives (a DOM, an accessibility tree, a terminal, a folder, an API result, a phone screen) becomes
one `Percept`. A provider fills a `Builder`, which passes every string through `hygiene.clean` (control characters,
NFC, secret redaction, the injection scan), applies the caps and marks every cut in `flags.truncated`; `Percept`
itself refuses a value that breaks a rule, so a percept that exists is within caps and carries its true digest.

Rules (each pinned by tests/nervous/test_percept.py):
- A handle is `sha256(env_kind + "\\x1f" + path)[:12]`. `path` is a string (a file's relative path, or the fixed
  terminal handles `stdout`, `stderr`, `status`) or the sequence of `(role, name, index among siblings with the same
  role and name)` from the root, each step written as canonical JSON and joined with `\\x1e` (every string of the
  path in NFC first, as `hygiene.clean` puts the stored names, so one name read composed or decomposed has one
  handle); the web prepends the
  frame path.
- `digest = sha256(canonical_json({"env": [env_kind, env_id], "entities": [[h, role, name, value, states, parent]
  ...], "text": [[h, sha256(text)] ...], "facts": facts}))`: it ignores `at`, `cost`, `flags`, `box`, `device` and
  `env_class`.
- Caps: at most 400 entities and 100 text blocks, values and texts at most 2000 characters, `facts.files` at most 5000
  entries, `facts.result` at most 16 KiB (above that it is left out), and the canonical JSON of the whole percept at
  most 262144 bytes (above that text blocks are dropped from the end, then entities, then the last paths of
  `facts.files`, which at 5000 entries can exceed the cap alone). Every cut sets `flags.truncated`.
- `diff(before, after)` lists the changes by entity handle, fact key and text handle; a box is never a change.
  `salience(change)` weighs one: 1.0 for an added, removed or value/state-changed entity whose role is salient and for
  a fact, 0.3 for a text block, 0 for anything else; a change is salient from 0.5.
- `summary(p)` is what SQLite stores (no text blocks, no boxes, names and values cut to 200, facts to 4 KiB, at most
  64 KiB); `summary(p, for_model=True)` adds at most 20 text blocks of 300 characters, and withholds every entity name,
  value, text block or fact string the injection scan flagged: the flagged text is replaced, never concatenated into
  anything. `model_summary(p, budget, focus=...)` is the step prompt's view, as JSON text within a character budget:
  what the last operation returned first, in a reserved share; a compact listing; nothing cut without a count.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import math
import re
import unicodedata

from . import hygiene
from .vocab import ENVIRONMENT_KINDS, LEVELS, VERBS

SCHEMA = "nsf.nervous.percept/1"
SUMMARY_SCHEMA = "nsf.nervous.summary/1"
ENTITY_STATES = ("checked", "disabled", "editable", "expanded", "focused", "hidden", "invalid", "required",
                 "secret", "selected")
SALIENT_ROLES = ("alert", "alertdialog", "dialog", "status", "textbox", "searchbox", "combobox", "checkbox", "radio",
                 "button", "link", "row", "cell", "listitem", "heading", "file", "stdout", "stderr", "field",
                 "menuitem", "tab", "option")
# web `controls`: per interactive entity (handle -> {tag, href, form, submit, expanded, disclosure, type}), what
# `authority.classify` reads to tell a reversible click from one that submits or leaves (AMENDMENTS A9; lane N4)
FACT_KEYS = {"web": ("url", "title", "status", "controls"), "terminal": ("exit_status", "cwd"), "files": ("files",),
             "service": ("server", "tool", "result"), "desktop": ("application", "window"),
             "mobile": ("package", "activity", "screen")}     # screen: [w, h] in pixels (lane N4m)
TERMINAL_PATHS = ("stdout", "stderr", "status")
CHANGE_KINDS = ("entity", "fact", "text")
CHANGE_OPS = ("added", "removed", "changed")
ENTITY_FIELDS = ("name", "parent", "states", "value")      # what `diff` compares; the box never

MAX_ENTITIES = 400
MAX_TEXT = 100
MAX_VALUE = 2000
MAX_FILES = 5000
MAX_RESULT_BYTES = 16384
MAX_PERCEPT_BYTES = 262144
MAX_CAPTURE_BYTES = 8 * 2 ** 20
SUMMARY_FIELD = 200
SUMMARY_FACTS_BYTES = 4096
SUMMARY_TEXT_BLOCKS = 20
SUMMARY_TEXT_CHARS = 300
MAX_SUMMARY_BYTES = 65536
SALIENT = 0.5

_HEX12 = re.compile(r"[0-9a-f]{12}")
_HEX16 = re.compile(r"[0-9a-f]{16}")
_HEX64 = re.compile(r"[0-9a-f]{64}")
_ROLE = re.compile(r"[a-z0-9][a-z0-9_.\-]{0,63}")
_CAPTURE = re.compile(r"nc_[0-9a-f]{32}")


def canonical_json(value) -> str:
    """`json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`; NaN and the infinities refused."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def canonical_bytes(value) -> bytes:
    return canonical_json(value).encode("utf-8")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _nfc(value):
    return unicodedata.normalize("NFC", value) if isinstance(value, str) else value


def handle(env_kind: str, path) -> str:
    """The 12-hex handle of an element: `path` is a string or a sequence of (role, name, index) steps."""
    if env_kind not in ENVIRONMENT_KINDS:
        raise ValueError(f"unknown environment kind {env_kind!r}")
    if not isinstance(path, str):
        steps = []
        for step in path:
            role, name, index = step
            if not isinstance(index, int) or isinstance(index, bool) or index < 0:
                raise ValueError("a path step's index is an integer >= 0")
            steps.append(canonical_json([_nfc(role), _nfc(name), index]))
        path = "\x1e".join(steps)
    path = unicodedata.normalize("NFC", path)
    if not path:
        raise ValueError("an empty path has no handle")
    return sha256(env_kind + "\x1f" + path)[:12]


def _word_tuple(values, allowed, what) -> tuple[str, ...]:
    if not isinstance(values, tuple) or any(v not in allowed for v in values):
        raise ValueError(f"{what} must be a tuple of {', '.join(allowed)}")
    if list(values) != sorted(set(values)):
        raise ValueError(f"{what} must be sorted with no repeats")
    return values


@dataclass(frozen=True)
class Entity:
    h: str                       # handle: 12 lowercase hex, stable for the same element
    role: str                    # lowercase role word
    name: str | None             # accessible name / label / relative file path / JSON path
    value: str | None            # current value, redacted, <= 2000 chars; None for secret fields
    states: tuple[str, ...] = ()            # sorted subset of ENTITY_STATES
    parent: str | None = None    # parent handle
    box: tuple[int, int, int, int] | None = None   # x, y, w, h; never part of the digest

    def __post_init__(self):
        if not isinstance(self.h, str) or not _HEX12.fullmatch(self.h):
            raise ValueError("an entity handle is 12 lowercase hex")
        if not isinstance(self.role, str) or not _ROLE.fullmatch(self.role):
            raise ValueError("an entity role is one lowercase word of at most 64 characters")
        if self.name is not None and not isinstance(self.name, str):
            raise ValueError("an entity name is a string or None")
        if self.value is not None and (not isinstance(self.value, str) or len(self.value) > MAX_VALUE):
            raise ValueError(f"an entity value is a string of at most {MAX_VALUE} characters, or None")
        _word_tuple(self.states, ENTITY_STATES, "states")
        if "secret" in self.states and self.value is not None:
            raise ValueError("a secret field's value is never read")
        if self.parent is not None and (not isinstance(self.parent, str) or not _HEX12.fullmatch(self.parent)):
            raise ValueError("a parent is a handle")
        if self.box is not None:
            if (not isinstance(self.box, tuple) or len(self.box) != 4
                    or any(not isinstance(v, int) or isinstance(v, bool) for v in self.box)):
                raise ValueError("a box is a tuple of four integers")

    def to_json(self) -> dict:
        return {"h": self.h, "role": self.role, "name": self.name, "value": self.value, "states": list(self.states),
                "parent": self.parent, "box": list(self.box) if self.box is not None else None}


@dataclass(frozen=True)
class Affordance:
    h: str
    verbs: tuple[str, ...]       # sorted subset of VERBS
    levels: tuple[str, ...]      # sorted subset of LEVELS able to act on it

    def __post_init__(self):
        if not isinstance(self.h, str) or not _HEX12.fullmatch(self.h):
            raise ValueError("an affordance handle is 12 lowercase hex")
        _word_tuple(self.verbs, VERBS, "verbs")
        _word_tuple(self.levels, LEVELS, "levels")

    def to_json(self) -> dict:
        return {"h": self.h, "verbs": list(self.verbs), "levels": list(self.levels)}


@dataclass(frozen=True)
class TextBlock:
    h: str
    text: str                    # <= 2000 chars, redacted
    flagged: bool                # injection scan matched

    def __post_init__(self):
        if not isinstance(self.h, str) or not _HEX12.fullmatch(self.h):
            raise ValueError("a text handle is 12 lowercase hex")
        if not isinstance(self.text, str) or len(self.text) > MAX_VALUE:
            raise ValueError(f"a text block is a string of at most {MAX_VALUE} characters")
        if not isinstance(self.flagged, bool):
            raise ValueError("flagged is a bool")

    def to_json(self) -> dict:
        return {"h": self.h, "text": self.text, "flagged": self.flagged}


@dataclass(frozen=True)
class Change:
    """One element of `diff(before, after)`."""
    kind: str                    # CHANGE_KINDS
    op: str                      # CHANGE_OPS
    ref: str                     # the entity or text handle, or the fact key
    role: str | None = None      # the entity's role (after when present, else before); None for facts and text
    fields: tuple[str, ...] = ()            # a changed entity's fields, a sorted subset of ENTITY_FIELDS

    def __post_init__(self):
        if self.kind not in CHANGE_KINDS or self.op not in CHANGE_OPS:
            raise ValueError("a change is one of CHANGE_KINDS and CHANGE_OPS")
        _word_tuple(self.fields, ENTITY_FIELDS, "fields")


def _entities_json(entities):
    return [[e.h, e.role, e.name, e.value, list(e.states), e.parent] for e in entities]


def digest_of(env_kind: str, env_id: str, entities, text, facts) -> str:
    """Section 7.3: the digest ignores at, cost, flags, boxes, device and env_class."""
    return sha256(canonical_json({"env": [env_kind, env_id], "entities": _entities_json(entities),
                                  "text": [[b.h, sha256(b.text)] for b in text], "facts": facts}))


def _check_cost(cost):
    if (not isinstance(cost, dict) or set(cost) != {"ms", "bytes", "tokens"}
            or any(not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in cost.values())):
        raise ValueError('cost is {"ms": int, "bytes": int, "tokens": int}, each >= 0')


def _check_flags(flags, handles):
    if not isinstance(flags, dict) or set(flags) != {"injection", "redacted", "truncated", "capture"}:
        raise ValueError('flags are {"injection", "redacted", "truncated", "capture"}')
    injection = flags["injection"]
    if not isinstance(injection, list) or any(h not in handles for h in injection) \
            or injection != sorted(set(injection)):
        raise ValueError("flags.injection is the sorted list of flagged handles of this percept")
    if not isinstance(flags["redacted"], int) or isinstance(flags["redacted"], bool) or flags["redacted"] < 0:
        raise ValueError("flags.redacted is a count")
    if not isinstance(flags["truncated"], bool):
        raise ValueError("flags.truncated is a bool")
    if flags["capture"] is not None and (not isinstance(flags["capture"], str)
                                         or not _CAPTURE.fullmatch(flags["capture"])):
        raise ValueError("flags.capture is a capture id or None")


def _check_facts(env_kind, facts):
    if not isinstance(facts, dict) or not set(facts) <= set(FACT_KEYS[env_kind]):
        raise ValueError(f"facts of a {env_kind} percept are among {', '.join(FACT_KEYS[env_kind])}")
    canonical_json(facts)                                    # JSON values only, no NaN
    files = facts.get("files")
    if files is not None and (not isinstance(files, dict) or len(files) > MAX_FILES
                              or any(not isinstance(v, str) for v in files.values())):
        raise ValueError(f"facts.files maps at most {MAX_FILES} relative paths to digests")
    if "result" in facts and len(canonical_bytes(facts["result"])) > MAX_RESULT_BYTES:
        raise ValueError(f"facts.result is at most {MAX_RESULT_BYTES} bytes")


@dataclass(frozen=True)
class Percept:
    env_kind: str
    env_id: str
    device: str
    env_class: str
    at: float
    entities: tuple[Entity, ...]          # <= 400, document order
    affordances: tuple[Affordance, ...]
    text: tuple[TextBlock, ...]           # <= 100
    facts: dict = field(hash=False)
    cost: dict = field(hash=False)        # {"ms": int, "bytes": int, "tokens": int}
    flags: dict = field(hash=False)       # {"injection": [h...], "redacted": int, "truncated": bool, "capture": id}
    digest: str = ""                      # section 7.3; checked against the content

    def __post_init__(self):
        if self.env_kind not in ENVIRONMENT_KINDS:
            raise ValueError(f"unknown environment kind {self.env_kind!r}")
        if not isinstance(self.env_id, str) or not self.env_id or not isinstance(self.device, str) or not self.device:
            raise ValueError("a percept names its environment id and device")
        if not isinstance(self.env_class, str) or not _HEX16.fullmatch(self.env_class):
            raise ValueError("env_class is 16 lowercase hex")
        if isinstance(self.at, bool) or not isinstance(self.at, (int, float)) or not math.isfinite(self.at):
            raise ValueError("at is an instant")
        if not isinstance(self.entities, tuple) or any(not isinstance(e, Entity) for e in self.entities):
            raise ValueError("entities is a tuple of Entity")
        if not isinstance(self.affordances, tuple) or any(not isinstance(a, Affordance) for a in self.affordances):
            raise ValueError("affordances is a tuple of Affordance")
        if not isinstance(self.text, tuple) or any(not isinstance(b, TextBlock) for b in self.text):
            raise ValueError("text is a tuple of TextBlock")
        if len(self.entities) > MAX_ENTITIES or len(self.text) > MAX_TEXT:
            raise ValueError(f"a percept holds at most {MAX_ENTITIES} entities and {MAX_TEXT} text blocks")
        entity_handles = [e.h for e in self.entities]
        if len(set(entity_handles)) != len(entity_handles):
            raise ValueError("entity handles are unique in a percept")
        text_handles = [b.h for b in self.text]
        if len(set(text_handles)) != len(text_handles):
            raise ValueError("text handles are unique in a percept")
        afforded = [a.h for a in self.affordances]
        if len(set(afforded)) != len(afforded) or not set(afforded) <= set(entity_handles):
            raise ValueError("each affordance names one entity of the percept, once")
        _check_facts(self.env_kind, self.facts)
        _check_cost(self.cost)
        _check_flags(self.flags, set(entity_handles) | set(text_handles))
        if self.digest != digest_of(self.env_kind, self.env_id, self.entities, self.text, self.facts):
            raise ValueError("the digest does not match the percept")
        if len(canonical_bytes(self.to_json())) > MAX_PERCEPT_BYTES:
            raise ValueError(f"a percept is at most {MAX_PERCEPT_BYTES} bytes of canonical JSON")

    def entity(self, h: str) -> Entity | None:
        return next((e for e in self.entities if e.h == h), None)

    def to_json(self) -> dict:
        return {"schema": SCHEMA,
                "env": {"kind": self.env_kind, "id": self.env_id, "device": self.device, "class": self.env_class},
                "at": self.at, "entities": [e.to_json() for e in self.entities],
                "affordances": [a.to_json() for a in self.affordances], "text": [b.to_json() for b in self.text],
                "facts": self.facts, "cost": self.cost, "flags": self.flags, "digest": self.digest}

    @classmethod
    def from_json(cls, data: dict) -> Percept:
        """The percept of `to_json()`; refuses another schema, and (through the constructor) a wrong digest."""
        if not isinstance(data, dict) or data.get("schema") != SCHEMA:
            raise ValueError(f"not a {SCHEMA} percept")
        env = data["env"]
        entities = tuple(Entity(e["h"], e["role"], e["name"], e["value"], tuple(e["states"]), e["parent"],
                                tuple(e["box"]) if e["box"] is not None else None) for e in data["entities"])
        affordances = tuple(Affordance(a["h"], tuple(a["verbs"]), tuple(a["levels"])) for a in data["affordances"])
        text = tuple(TextBlock(b["h"], b["text"], b["flagged"]) for b in data["text"])
        return cls(env["kind"], env["id"], env["device"], env["class"], data["at"], entities, affordances, text,
                   data["facts"], data["cost"], data["flags"], data["digest"])


def _cut(text: str, limit: int) -> tuple[str, bool]:
    return (text, False) if len(text) <= limit else (text[:limit], True)


class Builder:
    """Collects one percept. Every string passes `hygiene.clean` (with the owner's secret values) before any cut."""

    def __init__(self, env_kind: str, env_id: str, device: str = "home", *, secrets=()):
        if env_kind not in ENVIRONMENT_KINDS:
            raise ValueError(f"unknown environment kind {env_kind!r}")
        self.env_kind, self.env_id, self.device = env_kind, env_id, device
        self._secrets = secrets
        self.entities: list[Entity] = []
        self.affordances: list[Affordance] = []
        self.text: list[TextBlock] = []
        self.facts: dict = {}
        self.flagged: set[str] = set()
        self.redacted = 0
        self.truncated = False

    def _clean(self, value: str | None, limit: int | None = MAX_VALUE) -> tuple[str | None, bool]:
        if value is None:
            return None, False
        cleaned, redactions, flagged = hygiene.clean(value, secrets=self._secrets)
        self.redacted += redactions
        if limit is not None:
            cleaned, cut = _cut(cleaned, limit)
            self.truncated = self.truncated or cut
        return cleaned, flagged

    def _clean_json(self, value):
        if isinstance(value, str):
            return self._clean(value, None)
        if isinstance(value, list):
            out = [self._clean_json(v) for v in value]
            return [v for v, _ in out], any(f for _, f in out)
        if isinstance(value, dict):
            items, flagged = {}, False
            for k in sorted(value):
                key, f1 = self._clean(str(k), None)
                item, f2 = self._clean_json(value[k])
                items[key], flagged = item, flagged or f1 or f2
            return items, flagged
        return value, False

    def entity(self, path, role: str, name: str | None = None, value: str | None = None, *, states=(),
               parent: str | None = None, box=None, secret: bool = False) -> str | None:
        """Adds an entity in document order and returns its handle; None (and `truncated`) past 400 entities. A
        secret field (`secret=True`, or a role of hygiene.SECRET_ROLES) keeps no value and gets the state `secret`."""
        if len(self.entities) >= MAX_ENTITIES:
            self.truncated = True
            return None
        h = handle(self.env_kind, path)
        states = set(states)
        if secret or hygiene.secret_field(role):
            states.add("secret")
        if "secret" in states:
            value = None
        name, name_flagged = self._clean(name, None)
        value, value_flagged = self._clean(value)
        if name_flagged or value_flagged:
            self.flagged.add(h)
        self.entities.append(Entity(h, role, name, value, tuple(sorted(states)), parent,
                                    tuple(box) if box is not None else None))
        return h

    def affordance(self, h: str | None, verbs, levels) -> None:
        if h is None:
            return
        self.affordances.append(Affordance(h, tuple(sorted(set(verbs))), tuple(sorted(set(levels)))))

    def block(self, path, text: str) -> str | None:
        """Adds a text block; None (and `truncated`) past 100 blocks."""
        if len(self.text) >= MAX_TEXT:
            self.truncated = True
            return None
        h = handle(self.env_kind, path)
        cleaned, flagged = self._clean(text)
        if flagged:
            self.flagged.add(h)
        self.text.append(TextBlock(h, cleaned, flagged))
        return h

    def fact(self, key: str, value) -> None:
        if key not in FACT_KEYS[self.env_kind]:
            raise ValueError(f"facts of a {self.env_kind} percept are among {', '.join(FACT_KEYS[self.env_kind])}")
        if key == "files":
            # paths are the environment's text and are cleaned; the digests are the provider's own hex and are not
            # (a digit run inside a digest may pass the Luhn check)
            value = {self._clean(str(k), None)[0]: v for k, v in sorted(value.items())}
            if len(value) > MAX_FILES:
                value = {k: value[k] for k in sorted(value)[:MAX_FILES]}
                self.truncated = True
        else:
            value, _flagged = self._clean_json(value)
        if key == "result" and len(canonical_bytes(value)) > MAX_RESULT_BYTES:
            self.truncated = True
            self.facts.pop(key, None)
            return
        self.facts[key] = value

    def build(self, *, env_class: str, at: float, cost: dict | None = None, capture: str | None = None,
              truncated: bool = False) -> Percept:
        """The percept, within the byte cap: text blocks are dropped from the end, then entities. `truncated` marks a
        cut the provider made itself (a raw capture above 8 MiB)."""
        cost = dict(cost or {"ms": 0, "bytes": 0, "tokens": 0})
        entities, text = list(self.entities), list(self.text)
        facts = dict(self.facts)
        cut = self.truncated or truncated

        def make(ents, blocks, cut_now, digest):
            kept = {e.h for e in ents} | {b.h for b in blocks}
            handles = {e.h for e in ents}
            flags = {"injection": sorted(self.flagged & kept), "redacted": self.redacted, "truncated": cut_now,
                     "capture": capture}
            return (tuple(ents), tuple(a for a in self.affordances if a.h in handles), tuple(blocks), flags, digest)

        def size(ents, blocks, facts_now=None):
            e, a, t, flags, _ = make(ents, blocks, True, "0" * 64)
            data = {"schema": SCHEMA, "env": {"kind": self.env_kind, "id": self.env_id, "device": self.device,
                                              "class": env_class},
                    "at": at, "entities": [x.to_json() for x in e], "affordances": [x.to_json() for x in a],
                    "text": [x.to_json() for x in t], "facts": facts if facts_now is None else facts_now,
                    "cost": cost, "flags": flags, "digest": "0" * 64}
            return len(canonical_bytes(data))

        def largest(count, fits):
            lo, hi = 0, count                    # the largest n in [0, count] with fits(n); fits(0) is not assumed
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if fits(mid):
                    lo = mid
                else:
                    hi = mid - 1
            return lo

        if size(entities, text) > MAX_PERCEPT_BYTES:
            cut = True
            text = text[:largest(len(text), lambda n: size(entities, text[:n]) <= MAX_PERCEPT_BYTES)]
            if size(entities, text) > MAX_PERCEPT_BYTES:
                entities = entities[:largest(len(entities),
                                             lambda n: size(entities[:n], text) <= MAX_PERCEPT_BYTES)]
            if size(entities, text) > MAX_PERCEPT_BYTES and "files" in facts:
                # 5000 files with their digests can exceed the byte cap alone: the last paths (sorted) go last
                paths = sorted(facts["files"])

                def files_fit(n):
                    return size(entities, text, {**facts, "files": {k: facts["files"][k] for k in paths[:n]}}) \
                        <= MAX_PERCEPT_BYTES
                facts["files"] = {k: facts["files"][k] for k in paths[:largest(len(paths), files_fit)]}
        digest = digest_of(self.env_kind, self.env_id, entities, text, facts)
        ents, affs, blocks, flags, digest = make(entities, text, cut, digest)
        return Percept(self.env_kind, self.env_id, self.device, env_class, at, ents, affs, blocks,
                       facts, cost, flags, digest)


def diff(before: Percept, after: Percept) -> tuple[Change, ...]:
    """The changes from `before` to `after`: entities (after's document order, then the removed in before's), facts by
    key, then text blocks. Boxes are never compared. `diff(b, a)` is `diff(a, b)` with added and removed swapped."""
    out = []
    old = {e.h: e for e in before.entities}
    new = {e.h: e for e in after.entities}
    for e in after.entities:
        o = old.get(e.h)
        if o is None:
            out.append(Change("entity", "added", e.h, e.role))
            continue
        fields = tuple(f for f in ENTITY_FIELDS if getattr(o, f) != getattr(e, f))
        if fields:
            out.append(Change("entity", "changed", e.h, e.role, fields))
    out.extend(Change("entity", "removed", e.h, e.role) for e in before.entities if e.h not in new)
    for key in sorted(set(before.facts) | set(after.facts)):
        if key not in after.facts:
            out.append(Change("fact", "removed", key))
        elif key not in before.facts:
            out.append(Change("fact", "added", key))
        elif canonical_json(before.facts[key]) != canonical_json(after.facts[key]):
            out.append(Change("fact", "changed", key))
    old_text = {b.h: b for b in before.text}
    new_text = {b.h: b for b in after.text}
    for b in after.text:
        o = old_text.get(b.h)
        if o is None:
            out.append(Change("text", "added", b.h))
        elif o.text != b.text:
            out.append(Change("text", "changed", b.h))
    out.extend(Change("text", "removed", b.h) for b in before.text if b.h not in new_text)
    return tuple(out)


def salience(change: Change) -> float:
    """1.0 for an added, removed or value/state-changed entity of a salient role and for a fact; 0.3 for a text block;
    0 for anything else."""
    if change.kind == "fact":
        return 1.0
    if change.kind == "text":
        return 0.3
    if change.role not in SALIENT_ROLES:
        return 0.0
    if change.op in ("added", "removed") or {"value", "states"} & set(change.fields):
        return 1.0
    return 0.0


def salient(changes) -> tuple[Change, ...]:
    return tuple(c for c in changes if salience(c) >= SALIENT)


def _cut_facts(facts: dict, limit: int) -> tuple[dict, bool]:
    """Facts within `limit` bytes of canonical JSON: keys in sorted order while they fit; a string is cut and a dict
    keeps its first entries (sorted keys) when it alone does not fit; anything else that does not fit is left out."""
    if len(canonical_bytes(facts)) <= limit:
        return dict(facts), False
    out = {}

    def fits(candidate):
        return len(canonical_bytes(candidate)) <= limit

    for key in sorted(facts):
        value = facts[key]
        if fits({**out, key: value}):
            out[key] = value
            continue
        if isinstance(value, str):
            lo, hi = 0, len(value)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                lo, hi = (mid, hi) if fits({**out, key: value[:mid]}) else (lo, mid - 1)
            out[key] = value[:lo]
        elif isinstance(value, dict):
            keys = sorted(value)
            lo, hi = 0, len(keys)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                ok = fits({**out, key: {k: value[k] for k in keys[:mid]}})
                lo, hi = (mid, hi) if ok else (lo, mid - 1)
            out[key] = {k: value[k] for k in keys[:lo]}
        if key in out and not fits(out):
            del out[key]
    return out, True


def _withhold_flagged(value):
    """A facts value for a model: every string the injection scan flags is replaced by the withheld marker; a flagged
    key of an object becomes `withheld#<its position>` and its value the marker (a key is text too: review L3)."""
    if isinstance(value, str):
        return {"withheld": hygiene.WITHHELD} if hygiene.flagged(value) else value
    if isinstance(value, list):
        return [_withhold_flagged(v) for v in value]
    if isinstance(value, dict):
        out = {}
        for i, (k, v) in enumerate(value.items()):
            if isinstance(k, str) and hygiene.flagged(k):
                out[f"withheld#{i}"] = {"withheld": hygiene.WITHHELD}
            else:
                out[k] = _withhold_flagged(v)
        return out
    return value


def summary(p: Percept, *, for_model: bool = False) -> dict:
    """What SQLite stores (`for_model=False`) or what the model sees (`for_model=True`); see the module docstring."""
    withheld = set(p.flags["injection"]) if for_model else set()
    cut = False
    entities = []
    for e in p.entities:
        item = {"h": e.h, "role": e.role, "states": list(e.states), "parent": e.parent}
        if e.h in withheld:
            item.update(name=None, value=None, withheld=hygiene.WITHHELD)
        else:
            name, c1 = _cut(e.name, SUMMARY_FIELD) if e.name is not None else (None, False)
            value, c2 = _cut(e.value, SUMMARY_FIELD) if e.value is not None else (None, False)
            item.update(name=name, value=value)
            cut = cut or c1 or c2
        entities.append(item)
    facts, facts_cut = _cut_facts(_withhold_flagged(p.facts) if for_model else p.facts, SUMMARY_FACTS_BYTES)
    out = {"schema": SUMMARY_SCHEMA, "env": {"kind": p.env_kind, "id": p.env_id, "class": p.env_class},
           "digest": p.digest, "entities": entities, "affordances": [a.to_json() for a in p.affordances],
           "facts": facts, "truncated": p.flags["truncated"]}
    cut = cut or facts_cut
    if for_model:
        blocks = []
        for b in p.text[:SUMMARY_TEXT_BLOCKS]:
            if b.flagged or b.h in withheld:
                blocks.append({"h": b.h, "withheld": hygiene.WITHHELD})
            else:
                text, c = _cut(b.text, SUMMARY_TEXT_CHARS)
                blocks.append({"h": b.h, "text": text})
                cut = cut or c
        out["text"] = blocks
        cut = cut or len(p.text) > SUMMARY_TEXT_BLOCKS
    out["cut"] = cut
    if len(canonical_bytes(out)) > MAX_SUMMARY_BYTES:
        out["cut"] = True
        if for_model:
            while out["text"] and len(canonical_bytes(out)) > MAX_SUMMARY_BYTES:
                out["text"].pop()
        while out["entities"] and len(canonical_bytes(out)) > MAX_SUMMARY_BYTES:
            gone = out["entities"].pop()["h"]
            out["affordances"] = [a for a in out["affordances"] if a["h"] != gone]
    return out


MODEL_BUDGET = 5500
ANSWER_SHARE = 0.7                         # of a model summary's budget, kept for what the last operation returned
CONTRACT_SHARE = 0.5                       # v1 N1: over this share of the budget the contracts lose their descriptions
LISTING_ROLES = ("file", "folder", "link")  # a files or terminal place's listing: shown compactly (handle, role, name)


def answer_blocks(p: Percept) -> tuple[TextBlock, ...]:
    """The text blocks that are what the last operation returned (lane N18): in a files or terminal percept every
    block (the last file read, the command's output); in a service percept every block but the tools' descriptions
    (the call's result); in a web, desktop or phone percept none (their text is the place itself, a fresh look)."""
    if p.env_kind in ("files", "terminal"):
        return p.text
    if p.env_kind != "service":
        return ()
    server = p.facts.get("server") or ""
    described = {handle("service", f"tool:{e.name[len(server) + 1:]}#description") for e in p.entities
                 if e.role == "tool" and e.name and e.name.startswith(server + ".") and len(e.name) > len(server) + 1}
    return tuple(b for b in p.text if b.h not in described)


def schema_without_words(schema, depth: int = 0):
    """v1 lane N1: a JSON Schema without its `description` and `title` keywords (a property so NAMED stays)."""
    if not isinstance(schema, dict) or depth > 32:
        return schema
    out = {k: v for k, v in schema.items() if k not in ("description", "title")}
    if isinstance(out.get("properties"), dict):
        out["properties"] = {name: schema_without_words(sub, depth + 1) for name, sub in out["properties"].items()}
    if isinstance(out.get("items"), dict):
        out["items"] = schema_without_words(out["items"], depth + 1)
    if isinstance(out.get("anyOf"), list):
        out["anyOf"] = [schema_without_words(sub, depth + 1) for sub in out["anyOf"]]
    return out


def _contract(e: Entity) -> dict | None:
    """v1 lane N1: the input schema a service tool's entity carries as its value (JSON text of an object), or None."""
    if e.role != "tool" or not e.value:
        return None
    try:
        found = json.loads(e.value)
    except ValueError:
        return None
    return found if isinstance(found, dict) else None


def _in_focus(name: str | None, focus) -> bool:
    return bool(name) and any(name == f or name.startswith(f.rstrip("/") + "/") for f in focus if f)


def model_summary(p: Percept, budget: int = MODEL_BUDGET, *, focus=()) -> str:
    """The percept as the step prompt sees it (AMENDMENTS C3; lane N18): JSON text never longer than `budget`
    characters, whatever the injection scan flagged withheld, never quoted.

    0. A service's tools with their contracts (v1 lane N1): each tool entity whose value is its input schema
       (levels/api_mcp.py `contract`) shows it whole as `inputSchema`; when the contracts together take more than
       CONTRACT_SHARE of the budget they are shown without their `description` and `title` keywords; a tool that
       still does not fit is counted in `"more"`. The verbs they all share are said once in `verbs_of_role`; each
       tool's own description (its text block) comes with it.
    1. What the last operation returned (`answer_blocks`: the read text, the command's output, the tool's answer)
       comes first, whole (up to the 2000 characters of a block), within ANSWER_SHARE of the budget: nothing else can
       crowd it out. A block cut there says how many characters were left out (`"cut": n`).
    2. Facts, within what fits of 4 KiB. A files percept's `files` fact (path -> content digest) shows the digests of
       the paths in `focus` only (the paths the step concerns: the plan's objects and parameters, the objective's
       words, the last operation's paths; reading a folder puts it in focus: digests on request), and
       `"digests_not_shown": n` counts the others honestly.
    3. Entities and the other text blocks while they fit: the focused listing entities, the interactive entities,
       those of a salient role, the place's listing (files, folders and links in compact form: handle, role, name;
       the verbs a role's entities all share are said once in `verbs_of_role`), text blocks that are not the answer
       (cut to 300 characters), then the rest. The first that does not fit ends the list and `"more": n` counts
       every item left out; nothing is dropped silently."""
    withheld = set(p.flags["injection"])
    verbs = {a.h: a.verbs for a in p.affordances}
    listing = [e for e in p.entities if p.env_kind in ("files", "terminal") and e.role in LISTING_ROLES]
    listed = {e.h for e in listing}
    shared = {}
    for role in sorted({e.role for e in listing}):
        found = {verbs.get(e.h, ()) for e in listing if e.role == role}
        if len(found) == 1 and next(iter(found)):
            shared[role] = list(next(iter(found)))

    # v1 N1: a service's tools with a contract say the verbs they all share once, as a listing does
    contracted = {e.h for e in p.entities if verbs.get(e.h) and e.h not in withheld and _contract(e) is not None}
    tool_verbs = {verbs[h] for h in contracted}
    if len(tool_verbs) == 1 and "tool" not in shared:
        shared["tool"] = list(next(iter(tool_verbs)))

    def entity_item(e):
        item = {"h": e.h, "role": e.role}
        if e.h in withheld:
            item["withheld"] = hygiene.WITHHELD
        else:
            if e.name is not None:
                item["name"] = _cut(e.name, SUMMARY_FIELD)[0]
            contract = _contract(e)
            if contract is not None:                  # v1 N1: a tool's input schema, whole (levels/api_mcp.py)
                item["inputSchema"] = contract
            elif e.value is not None:
                item["value"] = _cut(e.value, SUMMARY_FIELD)[0]
        if e.states:
            item["states"] = list(e.states)
        if verbs.get(e.h) and not ((e.h in listed or e.h in contracted) and e.role in shared):
            item["verbs"] = list(verbs[e.h])
        return item

    def text_item(b, limit=SUMMARY_TEXT_CHARS):
        if b.flagged or b.h in withheld:
            return {"h": b.h, "withheld": hygiene.WITHHELD}
        return {"h": b.h, "text": _cut(b.text, limit)[0]}

    answer = answer_blocks(p)
    answer_h = {b.h for b in answer}
    focused = [e for e in listing if e.h not in withheld and _in_focus(e.name, focus)]
    taken = {e.h for e in focused}
    interactive = [e for e in p.entities if verbs.get(e.h) and e.h not in listed]
    salient_ = [e for e in p.entities if not verbs.get(e.h) and e.role in SALIENT_ROLES and e.h not in listed]
    placed = listed | {e.h for e in interactive + salient_}
    rest = [e for e in p.entities if e.h not in placed]
    contracts = [e for e in interactive if e.h in contracted]
    # each contract's tool comes with its own description (its text block), as the server describes it
    server = p.facts.get("server") or ""
    blocks = {b.h: b for b in p.text}
    described = {e.h: blocks.get(handle("service", f"tool:{e.name[len(server) + 1:]}#description"))
                 for e in contracts if p.env_kind == "service" and e.name and e.name.startswith(server + ".")}
    with_contract = {b.h for b in described.values() if b is not None}
    queue = ([("entities", entity_item(e)) for e in focused + interactive + salient_ if e not in contracts]
             + [("entities", entity_item(e)) for e in listing if e.h not in taken]
             + [("text", text_item(b)) for b in p.text if b.h not in answer_h and b.h not in with_contract]
             + [("entities", entity_item(e)) for e in rest])
    out = {"env": {"kind": p.env_kind, "class": p.env_class}, "digest": p.digest, "facts": {}, "entities": [],
           "text": [], "more": len(queue) + len(answer) + len(contracts) + len(with_contract)}
    if shared:
        out["verbs_of_role"] = shared

    def render(data):
        return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

    if len(render(out)) > budget:
        raise ValueError(f"a budget of {budget} characters cannot hold the summary's frame")
    if contracts:                         # 0. v1 N1: the tools' contracts, before the answer (what an act may send)
        items = [entity_item(e) for e in contracts]
        if len(render(out | {"entities": items})) > budget * CONTRACT_SHARE:
            items = [dict(i, inputSchema=schema_without_words(i["inputSchema"])) for i in items]
        for e, item in zip(contracts, items):
            said = described.get(e.h)
            out["entities"].append(item)
            if said is not None:
                out["text"].append(text_item(said))
            out["more"] -= 1 + (said is not None)
            if len(render(out)) > budget:
                out["entities"].pop()
                if said is not None:
                    out["text"].pop()
                out["more"] += 1 + (said is not None)
                break
    room = len(render(out)) + int(budget * ANSWER_SHARE)
    for b in answer:                      # 1. the last operation's answer, first and whole while its share lasts
        item = text_item(b, MAX_VALUE)
        out["text"].append(item)
        out["more"] -= 1
        if len(render(out)) <= min(room, budget):
            continue
        out["text"].pop()
        out["more"] += 1
        if "text" in item:
            lo, hi = 0, len(item["text"])
            while lo < hi:
                mid = (lo + hi + 1) // 2
                trial = dict(item, text=item["text"][:mid], cut=len(item["text"]) - mid)
                lo, hi = (mid, hi) if len(render(out | {"text": out["text"] + [trial]})) <= min(room, budget) \
                    else (lo, mid - 1)
            if lo:
                out["text"].append(dict(item, text=item["text"][:lo], cut=len(item["text"]) - lo))
                out["more"] -= 1
        break
    facts = _withhold_flagged(p.facts)
    if isinstance(facts.get("files"), dict):      # 2. digests of the focused paths only, the rest counted
        files = facts["files"]
        facts = dict(facts, files={k: v for k, v in files.items() if _in_focus(k, focus)})
        if len(facts["files"]) < len(files):
            out["digests_not_shown"] = len(files) - len(facts["files"])
    facts, _ = _cut_facts(facts, SUMMARY_FACTS_BYTES)
    while facts:
        if len(render(out | {"facts": facts})) <= budget:
            out["facts"] = facts
            break
        facts, _ = _cut_facts(facts, len(canonical_bytes(facts)) // 2)
    for place, item in queue:                     # 3. the rest while it fits
        out[place].append(item)
        out["more"] -= 1
        if len(render(out)) > budget:
            out[place].pop()
            out["more"] += 1
            break
    return render(out)


__all__ = ["ANSWER_SHARE", "Affordance", "Builder", "CHANGE_KINDS", "CHANGE_OPS", "Change", "ENTITY_FIELDS",
           "ENTITY_STATES", "LISTING_ROLES", "answer_blocks",
           "Entity", "FACT_KEYS", "MAX_CAPTURE_BYTES", "MAX_ENTITIES", "MAX_FILES", "MAX_PERCEPT_BYTES",
           "MAX_RESULT_BYTES", "MAX_SUMMARY_BYTES", "MAX_TEXT", "MAX_VALUE", "Percept", "SALIENT", "SALIENT_ROLES",
           "SCHEMA", "SUMMARY_SCHEMA", "TERMINAL_PATHS", "TextBlock", "canonical_bytes", "canonical_json", "diff",
           "digest_of", "handle", "MODEL_BUDGET", "model_summary", "salience", "salient", "schema_without_words", "sha256",
           "summary"]
