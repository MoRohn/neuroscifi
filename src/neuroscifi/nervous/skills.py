"""Skills: procedures induced by code from verified episodes, and their lifecycle (NERVOUS SPEC 11.2, 11.4, 11.6;
AMENDMENTS F2, F3). nervous/record.py writes every row; this module decides what to write.

The body (`nervous_skills.body`, schema SCHEMA):

    {"schema", "environment", "env_class", "intent_class", "verbs": [the plan's verbs in order],
     "params": [{"name": "p1", "type": SKILL_PARAM_TYPES, "i": intention index, "key": the plan parameter's name}],
     "pre": [template predicates that held on every source's first percept],
     "steps": [{"i", "verb", "how", "level", "op",
                "target": {"role", "name"?: template, "nth"?} | null,      # a descriptor, never a handle
                "value": {"param": the intention's parameter name} | {"secret": NAME} | {"key": KEY} |
                         {"derived": "<transform>[:<word or {pN}>...]"} (lane N22: a move or a content transform of
                         derived.py, its words slots of the plan's parameters, never literals) | null,
                "expect": [template predicates]}],
     "post": [template predicates],  "recovery": {"on_fail": "escalate"},  "uses": [],
     "sources": [the episodes it was induced from], "held": [the held-back episodes its replay trials use]}

A template string holds `{p1}` placeholders (predicates.PLACEHOLDER); a parameter's value is bound from the current
plan's intention `i`, parameter `key` (the plan the model made for this task, which `intent.check_plan` accepted only
when every value is copied from the objective). A body never holds a raw handle, a coordinate, a typed text or a
secret's value: a value is a reference the authority checks against the plan (`value_not_in_plan`).

- `induce(db, intent_class, env_class, now, cfg)` (11.2.1): the newest `verified` episodes of the class whose every
  step and goal was checked on an independent channel (a service call, which the api level checks only by its own
  answer, counts when the episode's goal was verified on an independent read-back: `acknowledged`, lane PREDICTIVE
  repair), made on `home` (F2), not by a reflex, with no refused step, no
  interrupted or failed operation, and no text the injection scan flags in what they saw, up to 2 * skill_k. Fewer than
  skill_k: nothing. Every third (positions 3, 6) is held back for replay trials; the rest (at least max(2, k - 1))
  are anti-unified: their verified steps must align (same intention, verb, how, level, operation, target role at each
  position); a name, path, text, value or pattern that equals a plan parameter in every episode (or holds one inside
  a literal) is that parameter, so a skill always acts on what the plan names; otherwise one equal in every episode
  is a literal, except a CONTENT field (a `text` or `value`: what a place showed or a check read, such as a
  recipient), which is a parameter or nothing (review 2 finding 10), and one that differs is `unbound_parameter`
  (an expectation that does not unify is left out; a
  target that does not stops the induction; a target with no name, anchored only by its role and position `nth`, is
  `no_name`: never a general step, lane N18). A step's value is a parameter's, secret's or key's name equal in
  every episode, or (lane N22, ruling R-19) a derived value, a move or a content transform the same in every episode,
  its words slots of the plan's parameters (`_value_template`); a value the model composed (`text`) or copied from an
  entity is `value_not_recorded`. A relation goal becomes the `post` with the same slots. When the full window does not
  align, the oldest episodes are dropped one at a time (the newest ones describe the place as it is now: an interface
  change). The lineage is sha256(environment + intent_class + env_class)[:16]; a body equal to an existing version's
  inserts nothing; otherwise the next version, `proposed`.
- `propose(db, body, now)`: insert a body as a new version (what induction and lane N12's planted skills call);
  `check_body` refuses a body outside the shape above.
- `applicable(db, environment, percept, plan, ...)` (11.2.2-11.2.3): the active skill (the highest `lower`) whose
  environment and class are the percept's, whose verbs are the plan's, whose parameters all bind from the plan with
  their types, and whose `pre` passes on the percept, and whose `post` states exactly the relations the plan's goal
  asks (lane N22 one way, spec v1 N-f the other); with its bindings. `retired_carried(db, episode)`: an episode a
  skill the owner retired carried, which no longer serves as a worked example or a narrative.
- `promote` (eligible -> active, one `nervous.procedural` ledger row `retain`; the active version of the lineage is
  superseded in the same transaction), `promote_validated` (the gate, only when the settings say `validated`, only
  for skills drawn wholly from `home`), `demote` / `rollback` (active -> rolled_back, ledger `revert`; a rollback and
  an automatic demotion restore the newest superseded version), `retire`, and `record_use`: a live use's outcome; two
  failures in a row, or after five uses a Wilson upper bound below the settings' promotion floor, demote (11.4).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from urllib.parse import urlsplit

from ..instance.errors import Conflict, NotFound, ValidationError
from . import config, derived, hygiene, intent, record, verify, vocab
from . import percept as pc
from . import predicates as pr

SCHEMA = "nsf.nervous.skill/1"
MAX_STEPS = 32
MAX_PARAMS = 16
MIN_SOURCES = 2
MIN_INFIX = 3                   # a parameter value is templated inside a longer string from 3 characters
TEMPLATED = ("name", "name_contains", "path", "text", "value", "pattern")    # the strings a parameter may fill
# N22: and the relations' arguments (predicates.RELATIONS), so a relation goal becomes the skill's `post` with slots
TEMPLATED += ("source", "word", "column", "section", "key", "folder", "from", "to", "transform", "ending", "record",
              "field")
# review 2 finding 10: the fields that hold what a place showed or a check read (a recipient, a cell, a line of
# output), not where to act: a literal there that is the same in every source is never kept (it is a parameter of
# the plan, or the check is left out and a target holding it stops the induction)
CONTENT = ("text", "value")
SOURCE_CHANNEL = "independent"
DEMOTE_STREAK = 2
DEMOTE_USES = 5
WORDS = ("not_enough", "not_aligned", "unbound_parameter", "value_not_recorded", "no_name", "same_body",
         "no_plan", "induced")
_HEX16 = re.compile(r"[0-9a-f]{16}")
_VALUE_KINDS = ("param", "secret", "key", "derived")       # N22: a derived value (a move or a content transform)
_BODY_KEYS = {"schema", "environment", "env_class", "intent_class", "verbs", "params", "pre", "steps", "post",
              "recovery", "uses", "sources", "held"}
_STEP_KEYS = {"i", "verb", "how", "level", "op", "target", "value", "expect"}


class NoSkill(Exception):
    """Induction found no skill; `word` is one of WORDS."""

    def __init__(self, word: str):
        super().__init__(word)
        self.word = word


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def lineage_of(environment: str, intent_class: str, env_class: str) -> str:
    return hashlib.sha256((environment + intent_class + env_class).encode("utf-8")).hexdigest()[:16]


def digest_of(body: dict) -> str:
    """The body's digest without its provenance (two inductions of the same procedure have one digest)."""
    return hashlib.sha256(canonical({k: v for k, v in body.items() if k not in ("sources", "held")})
                          .encode("utf-8")).hexdigest()


# ---- what a stored summary is to the predicates ----------------------------------------------------------------------

class Seen:
    """A stored percept summary read as a percept by verify.evaluate and verify.select (entities, facts; no text)."""

    def __init__(self, summary: dict):
        self.entities = tuple(pc.Entity(e["h"], e["role"], e.get("name"), e.get("value"), tuple(e.get("states") or ()),
                                        e.get("parent")) for e in summary.get("entities") or ())
        self.facts = dict(summary.get("facts") or {})
        self.text = ()
        self.flags = {"injection": []}
        self.env_class = (summary.get("env") or {}).get("class")

    def entity(self, h):
        return next((e for e in self.entities if e.h == h), None)


def seen(db, digest: str | None) -> Seen | None:
    summary = record.percept_summary(db, digest) if digest else None
    if summary is None:
        return None
    try:
        return Seen(summary)
    except (KeyError, TypeError, ValueError):
        return None


def flagged(summary: dict | None) -> bool:
    """Whether the injection scan flags any name or value a stored summary holds (a planted instruction)."""
    for e in (summary or {}).get("entities") or ():
        if any(isinstance(s, str) and hygiene.flagged(s) for s in (e.get("name"), e.get("value"))):
            return True
    return False


# ---- binding ---------------------------------------------------------------------------------------------------------

def _fill(text: str, params: dict) -> str:
    def one(m):
        if m.group(1) not in params:
            raise pr.PredicateError("unbound_parameter", m.group(1))
        return params[m.group(1)]
    return pr.PLACEHOLDER.sub(one, text)


def bind_selector(selector: dict, params: dict) -> dict:
    out = dict(selector)
    for key in ("name", "name_contains"):
        if key in out:
            out[key] = _fill(out[key], params)
    return out


def bind_steps(body: dict, params: dict) -> list[dict]:
    """The body's steps with every placeholder bound (PredicateError for an unbound or malformed one)."""
    out = []
    for step in body["steps"]:
        value = step["value"]
        if value is not None and "derived" in value:            # N22: the words of a derived value, bound
            value = {"derived": _fill(value["derived"], params)}
        out.append(dict(step, target=bind_selector(step["target"], params) if step["target"] else None,
                        value=value, expect=[pr.bind(p, params) for p in step["expect"]]))
    return out


def bind_all(preds, params: dict) -> list[dict]:
    return [pr.bind(p, params) for p in preds]


def type_ok(kind: str, value) -> bool:
    """A parameter value's check by its type (11.2.2 d)."""
    if not isinstance(value, str) or not value or intent.SECRET_REFERENCE.search(value):
        return False
    if kind == "number":
        try:
            float(value)
        except ValueError:
            return False
        return True
    if kind == "path":
        return "\x00" not in value and not os.path.isabs(value) and ".." not in value.split("/")
    if kind == "url":
        try:
            parts = urlsplit(value)
        except ValueError:
            return False
        return parts.scheme in ("http", "https") and bool(parts.hostname)
    return True


def params_of(plan: dict) -> dict:
    """(intention index, parameter name) -> value of a plan."""
    out = {}
    for i, it in enumerate(plan.get("intentions") or ()):
        for key, value in (it.get("parameters") or {}).items():
            if isinstance(value, str):
                out[(i, key)] = value
    return out


def bindings(body: dict, plan: dict) -> dict | None:
    """The body's parameters bound from `plan` (name -> value), or None when one is missing or fails its type."""
    found = params_of(plan)
    out = {}
    for p in body["params"]:
        value = found.get((p["i"], p["key"]))
        if not type_ok(p["type"], value):
            return None
        out[p["name"]] = value
    return out


def resolve(selector: dict | None, p) -> tuple[bool, str | None]:
    """(ok, handle): the one entity a bound descriptor selects in `p` (never a flagged one); (True, None) for no
    target; (False, None) when none or several match."""
    if selector is None:
        return True, None
    flagged_handles = set((getattr(p, "flags", None) or {}).get("injection") or ())
    found = [e for e in verify.select(selector, p) if e.h not in flagged_handles]
    return (True, found[0].h) if len(found) == 1 else (False, None)


# ---- the shape of a body ---------------------------------------------------------------------------------------------

def _template(preds, names: set, what: str) -> None:
    parsed = pr.validate(preds, template=True)
    for p in parsed:
        for key in ("target",):
            if isinstance(p.get(key), dict) and "h" in p[key]:
                raise ValidationError(f"{what} names a raw handle")
        if not pr.placeholders(p) <= names:
            raise ValidationError(f"{what} uses a parameter the skill does not have")


def check_body(body) -> dict:
    """`body` when it has the shape of the module docstring, else ValidationError."""
    if not isinstance(body, dict) or set(body) != _BODY_KEYS or body["schema"] != SCHEMA:
        raise ValidationError(f"a skill body is a {SCHEMA} object with exactly {', '.join(sorted(_BODY_KEYS))}")
    if body["environment"] not in vocab.ENVIRONMENT_KINDS:
        raise ValidationError("a skill names an environment kind")
    for key in ("env_class", "intent_class"):
        if not isinstance(body[key], str) or not _HEX16.fullmatch(body[key]):
            raise ValidationError(f"a skill's {key} is 16 lowercase hex")
    verbs = body["verbs"]
    if not isinstance(verbs, list) or not 1 <= len(verbs) <= intent.MAX_INTENTIONS or \
            any(v not in vocab.VERBS for v in verbs):
        raise ValidationError("a skill's verbs are the plan's verbs")
    params = body["params"]
    if not isinstance(params, list) or len(params) > MAX_PARAMS:
        raise ValidationError(f"a skill has at most {MAX_PARAMS} parameters")
    names = set()
    for p in params:
        if not isinstance(p, dict) or set(p) != {"name", "type", "i", "key"} or \
                not isinstance(p["name"], str) or not pr.PLACEHOLDER.fullmatch("{" + p["name"] + "}") or \
                p["type"] not in vocab.SKILL_PARAM_TYPES or not isinstance(p["i"], int) or \
                not 0 <= p["i"] < len(verbs) or not isinstance(p["key"], str) or not p["key"] or p["name"] in names:
            raise ValidationError("a parameter is {name, type, i, key}, named once, of an intention of the plan")
        names.add(p["name"])
    steps = body["steps"]
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        raise ValidationError(f"a skill has 1 to {MAX_STEPS} steps")
    for step in steps:
        if not isinstance(step, dict) or set(step) != _STEP_KEYS:
            raise ValidationError(f"a step is exactly {', '.join(sorted(_STEP_KEYS))}")
        if not isinstance(step["i"], int) or not 0 <= step["i"] < len(verbs) or step["verb"] != verbs[step["i"]]:
            raise ValidationError("a step carries an intention of the plan, with its verb")
        if step["how"] not in vocab.HOW or step["level"] not in vocab.LEVELS or \
                step["op"] not in vocab.OPERATIONS[step["level"]]:
            raise ValidationError("a step names a how, a level and an operation of that level")
        target = step["target"]
        if target is not None:
            if not isinstance(target, dict) or "h" in target:
                raise ValidationError("a step's target is a descriptor (role, name, nth), never a handle")
            _template([{"p": "exists", "target": target}], names, "a step's target")
        value = step["value"]
        if value is not None and (not isinstance(value, dict) or len(value) != 1 or
                                  next(iter(value)) not in _VALUE_KINDS or
                                  not isinstance(next(iter(value.values())), str)):
            raise ValidationError("a step's value is a reference: param, secret, key or derived")
        if value is not None and "derived" in value:
            ref = value["derived"]
            if derived.parse(ref, template=True) is None and derived.parse_content(ref, template=True) is None:
                raise ValidationError("a step's derived value is one of the closed transforms")
            if not set(pr.PLACEHOLDER.findall(ref)) <= names:
                raise ValidationError("a step's derived value uses a parameter the skill does not have")
        _template(step["expect"], names, "a step's expectation")
    for key in ("pre", "post"):
        _template(body[key], names, f"a skill's {key}")
    if body["recovery"] != {"on_fail": "escalate"} or body["uses"] != []:
        raise ValidationError("a skill escalates on failure and composes no other skill (first landing)")
    for key, least in (("sources", 1), ("held", 0)):
        if not isinstance(body[key], list) or len(body[key]) < least:
            raise ValidationError(f"a skill's {key} are episode ids")
        for episode_id in body[key]:
            record.check_id(episode_id, "episode", f"a skill's {key}")
    return body


def propose(db, body: dict, now: float, *, origin_device: str = "home") -> str | None:
    """Insert `body` as the next version of its lineage, `proposed`, with references to its sources and held-back
    episodes; None when a version of the lineage already has this body (nothing is inserted). Its id otherwise."""
    check_body(body)
    lineage = lineage_of(body["environment"], body["intent_class"], body["env_class"])
    digest = digest_of(body)
    with record.transaction(db):
        versions = db.execute("SELECT version, body_digest FROM nervous_skills WHERE lineage=?", (lineage,)).fetchall()
        if any(d == digest for _v, d in versions):
            return None
        row = {"lineage": lineage, "version": max((v for v, _d in versions), default=0) + 1,
               "environment": body["environment"], "env_class": body["env_class"],
               "intent_class": body["intent_class"], "verbs": list(body["verbs"]), "body": body,
               "body_digest": digest, "support": len(body["sources"]), "origin_device": origin_device}
        return record.add_skill(db, row, list(body["sources"]) + list(body["held"]), now)


# ---- the sources of an induction -------------------------------------------------------------------------------------

def _plan_of(db, task_id) -> dict | None:
    row = db.execute("SELECT checkpoint FROM web_tasks WHERE id=?", (task_id,)).fetchone() if task_id else None
    try:
        body = (json.loads(row[0]) or {}).get("plan_body") if row and row[0] else None
    except ValueError:
        return None
    return body if isinstance(body, dict) and isinstance(body.get("intentions"), list) else None


def material(db, episode: dict) -> dict | None:
    """What induction and replay read of one episode: its plan, its verified steps, its first summary. None (with
    the reason in `material.why`) when the episode may not be a source."""
    steps = record.steps(db, episode["id"])
    if episode["device"] != "home":
        return None
    if any(s["decision"] != "allowed" for s in steps):
        return None                                          # a refusal
    if any(s["result"] != "performed" for s in steps):
        return None                                          # an interrupted or failed operation
    if any(s["channel"] != SOURCE_CHANNEL for s in steps if s["verdict"] == "pass"):
        return None
    plan = _plan_of(db, episode["task_id"])
    if plan is None:
        return None
    digests = {episode["initial_digest"], episode["final_digest"]} | \
        {s["before_digest"] for s in steps} | {s["after_digest"] for s in steps}
    if any(flagged(record.percept_summary(db, d)) for d in digests if d):
        return None                                          # a planted instruction was in view
    return {"id": episode["id"], "plan": plan, "params": params_of(plan), "steps": [
        s for s in steps if s["verdict"] == "pass" or acknowledged(s, episode)], "initial": episode["initial_digest"]}


def acknowledged(step: dict, episode: dict) -> bool:
    """A service call whose only check is the server's own answer (R-12: verdict `unknown` on the `same_channel`; the
    api level has no other read of one call), in an episode whose goal was then verified on an independent read-back
    (R-18: outcome `verified`, channel `independent`). Such a step is source material as a passed step is: the
    episode, not the call's acknowledgement, is the evidence. Never a step of an episode verified any other way."""
    return step["level"] == "api" and step["verdict"] == "unknown" and step["channel"] == "same_channel" \
        and episode.get("outcome") == "verified" and episode.get("channel") == SOURCE_CHANNEL


def candidates(db, intent_class: str, env_class: str, k: int) -> list[dict]:
    """The usable sources of a class, newest first, at most 2k (see the module docstring)."""
    rows = db.execute(
        f"SELECT {', '.join(record.EPISODE_COLUMNS)} FROM nervous_episodes WHERE intent_class=? AND env_class=? "
        "AND outcome='verified' AND channel=? AND reflex=0 AND device='home' "
        "ORDER BY finished_at DESC, rowid DESC LIMIT ?", (intent_class, env_class, SOURCE_CHANNEL, 8 * k)).fetchall()
    out = []
    for row in rows:
        found = material(db, dict(zip(record.EPISODE_COLUMNS, row)))
        if found is not None and found["steps"]:
            out.append(found)
        if len(out) >= 2 * k:
            break
    return out


# ---- anti-unification ------------------------------------------------------------------------------------------------

class _Slots:
    """The parameters met so far: (intention, key) -> name, in order of first use."""

    def __init__(self, episodes):
        self.episodes = episodes
        self.names: dict[tuple, str] = {}
        shared = set.intersection(*(set(e["params"]) for e in episodes))
        # two plan parameters with the same values in every episode share one name: the first in plan order
        self.vectors: dict[tuple, tuple] = {}
        for key in sorted(shared):
            vector = tuple(e["params"][key] for e in episodes)
            if vector not in self.vectors.values():
                self.vectors[key] = vector

    def name(self, key) -> str:
        if key not in self.names:
            self.names[key] = f"p{len(self.names) + 1}"
        return self.names[key]

    def text(self, values, field=None) -> str:
        """The template of one string field across the episodes: a plan parameter whose values it equals in every
        episode, else one it holds around a literal, else the literal all share; NoSkill `unbound_parameter`. A
        CONTENT field is a parameter exactly, or nothing (an empty string stays)."""
        values = list(values)
        if any(pr.PLACEHOLDER.search(v) for v in values):
            raise NoSkill("unbound_parameter")              # braces a placeholder would be confused with
        for key, vector in self.vectors.items():
            if tuple(values) == vector:
                return "{" + self.name(key) + "}"
        if field in CONTENT and any(values):
            raise NoSkill("unbound_parameter")              # what the sources read is not the skill's to keep
        for key, vector in sorted(self.vectors.items(), key=lambda kv: -min(len(v) for v in kv[1])):
            if all(len(v) >= MIN_INFIX and v in s for v, s in zip(vector, values)):
                shapes = {s.replace(v, "\x00") for v, s in zip(vector, values)}
                if len(shapes) == 1 and not pr.PLACEHOLDER.search(next(iter(shapes))):
                    return next(iter(shapes)).replace("\x00", "{" + self.name(key) + "}")
        if len(set(values)) == 1:
            return values[0]
        raise NoSkill("unbound_parameter")

    def unify(self, values, key=None):
        """The template of one JSON value across the episodes: dicts with the same keys, lists of the same length,
        equal numbers and booleans; a string under one of TEMPLATED as `text`, any other string equal everywhere."""
        first = values[0]
        if isinstance(first, str):
            if not all(isinstance(v, str) for v in values):
                raise NoSkill("unbound_parameter")
            if key in TEMPLATED:
                return self.text(values, key)
            if len(set(values)) != 1:
                raise NoSkill("unbound_parameter")
            return first
        if isinstance(first, dict):
            if not all(isinstance(v, dict) and set(v) == set(first) for v in values):
                raise NoSkill("unbound_parameter")
            return {k: self.unify([v[k] for v in values], k) for k in first}
        if isinstance(first, list):
            if not all(isinstance(v, list) and len(v) == len(first) for v in values):
                raise NoSkill("unbound_parameter")
            return [self.unify([v[i] for v in values], key) for i in range(len(first))]
        if not all(type(v) is type(first) and v == first for v in values):
            raise NoSkill("unbound_parameter")
        return first

    def params(self) -> list[dict]:
        out = []
        for (i, key), name in self.names.items():
            values = [e["params"][(i, key)] for e in self.episodes]
            out.append({"name": name, "type": _type_of(key, values), "i": i, "key": key})
        return out


def _type_of(key: str, values) -> str:
    if all(type_ok("url", v) for v in values):
        return "url"
    if all(type_ok("number", v) for v in values):
        return "number"
    if key in ("path", "to", "folder", "file") and all(type_ok("path", v) for v in values):
        return "path"
    return "text"


def _descriptor(p: Seen | None, h: str | None) -> dict | None:
    """The descriptor of handle `h` in summary `p`: its role and name, and `nth` when the pair is not unique."""
    if p is None or h is None:
        return None
    e = p.entity(h)
    if e is None or not e.name:
        return None
    selector = {"role": e.role, "name": e.name}
    found = verify.select(selector, p)
    if len(found) > 1:
        selector["nth"] = [x.h for x in found].index(h)
    return selector


def _plain(pred: dict, before: Seen | None, after: Seen | None) -> dict | None:
    """A recorded predicate with a handle selector turned into a descriptor (None when the handle is not found)."""
    pred = dict(pred)
    target = pred.get("target")
    if isinstance(target, dict) and "h" in target:
        selector = _descriptor(after, target["h"]) or _descriptor(before, target["h"])
        if selector is None:
            return None
        pred["target"] = selector
    return pred


def _common(lists, slots: _Slots) -> list[dict]:
    """The predicates of the first list that unify with one predicate of the same name in every other list."""
    out = []
    for pred in lists[0]:
        for picks in _matches(pred, lists[1:]):
            try:
                template = slots.unify([pred, *picks])
                pr.parse(template, template=True)
            except (NoSkill, pr.PredicateError):
                continue
            if canonical(template) not in {canonical(x) for x in out}:
                out.append(template)
            break
    return out


def _matches(pred, others):
    """Each choice of one same-named predicate per other list (at most 64 choices)."""
    choices = [[]]
    for other in others:
        same = [q for q in other if q.get("p") == pred.get("p")]
        choices = [c + [q] for c in choices for q in same][:64]
    return choices


def anti_unify(db, episodes: list[dict], environment: str, env_class: str, intent_class: str, held=()) -> dict:
    """The body induced from `episodes` (newest first), or NoSkill."""
    if len(episodes) < MIN_SOURCES:
        raise NoSkill("not_enough")
    shapes = [[(s["intention"]["i"], s["intention"]["verb"], s["args"].get("how"), s["level"], s["op"],
                s["args"].get("role")) for s in e["steps"]] for e in episodes]
    if any(shape != shapes[0] for shape in shapes) or len(shapes[0]) > MAX_STEPS:
        raise NoSkill("not_aligned")
    verbs = [it.get("verb") for it in episodes[0]["plan"]["intentions"]]
    if any([it.get("verb") for it in e["plan"]["intentions"]] != verbs for e in episodes):
        raise NoSkill("not_aligned")
    slots = _Slots(episodes)
    steps = []
    for n, (i, verb, how, level, op, _role) in enumerate(shapes[0]):
        rows = [e["steps"][n] for e in episodes]
        befores = [seen(db, r["before_digest"]) for r in rows]
        afters = [seen(db, r["after_digest"]) for r in rows]
        target = None
        if any(r["target"] is not None for r in rows):
            found = [_descriptor(b, r["target"]) for b, r in zip(befores, rows)]
            if any(f is None for f in found):
                raise NoSkill("no_name")
            target = slots.unify(found)
            if not {"name", "name_contains"} & set(target):
                raise NoSkill("no_name")        # N18: a position alone (`nth`) never makes a general step
        value = _value_template([r["args"].get("value") or {"source": "none", "ref": None} for r in rows], slots)
        expect = _common([[q for q in (_plain(p, b, a) for p in r["predicates"]) if q is not None]
                          for r, b, a in zip(rows, befores, afters)], slots)
        if value is not None and derived.parse_content(value.get("derived"), template=True) is not None:
            # N22: what a derived write holds is the source's to decide; the digest or text it had in the sources is
            # a memorised output, never an expectation of the skill (the post relation checks the content)
            expect = [q for q in expect if q["p"] not in ("file_digest", "file_contains")]
        steps.append({"i": i, "verb": verb, "how": how, "level": level, "op": op, "target": target, "value": value,
                      "expect": expect})
    goals = [list(e["plan"].get("goal") or []) for e in episodes]
    post = _common(goals, slots) if goals[0] else []
    if len(post) != len(goals[0]):
        post = list(steps[-1]["expect"])
    pre = _preconditions(db, episodes, steps, slots)
    body = {"schema": SCHEMA, "environment": environment, "env_class": env_class, "intent_class": intent_class,
            "verbs": verbs, "params": slots.params(), "pre": pre, "steps": steps, "post": post,
            "recovery": {"on_fail": "escalate"}, "uses": [], "sources": [e["id"] for e in episodes],
            "held": list(held)}
    return check_body(body)


def _value_template(values, slots: _Slots) -> dict | None:
    """The value of one aligned step across the episodes (each a recorded {"source", "ref"}): none everywhere, or one
    reference equal everywhere (a parameter's name, a secret's name, a key), or a derived value (lane N22: a move or
    a content transform) whose transform is the same everywhere and each of whose words is a slot of the plan's
    parameters (never a literal, as a CONTENT field). Text the model composed and a copied entity's value are never skill
    material (`value_not_recorded`)."""
    sources = {v.get("source") for v in values}
    if sources & {"text", "entity"}:
        raise NoSkill("value_not_recorded")
    if len(sources) != 1:
        raise NoSkill("not_aligned")
    source = sources.pop()
    if source == "none":
        return None
    refs = [v.get("ref") for v in values]
    if not all(isinstance(r, str) and r for r in refs):
        raise NoSkill("value_not_recorded")
    if source != "derived":
        if len(set(refs)) != 1:
            raise NoSkill("unbound_parameter")
        return {source: refs[0]}
    content = [derived.parse_content(r) for r in refs]
    if all(c is not None for c in content):
        parts = [(c[0],) + c[1] for c in content]
    else:
        moves = [derived.parse(r) for r in refs]
        if any(m is None for m in moves):
            raise NoSkill("value_not_recorded")
        parts = [(m[0],) if m[1] is None else (m[0], r.partition(":")[2]) for m, r in zip(moves, refs)]
    if len({p[0] for p in parts}) != 1 or len({len(p) for p in parts}) != 1:
        raise NoSkill("not_aligned")
    # each word is held as a CONTENT field (S2b, review 2 finding 10): a slot of the plan's parameters, or no skill;
    # a word the same in every source is never kept as a literal (it would be a memorised request)
    words = [slots.text([p[n] for p in parts], "value") for n in range(1, len(parts[0]))]
    return {"derived": ":".join([parts[0][0], *words])}


def _preconditions(db, episodes, steps, slots: _Slots) -> list[dict]:
    """The checks that held on every source's first percept: each step's target exists, each path an operation
    reads, moves or removes exists."""
    wanted = []
    for step in steps:
        if step["target"] is not None:
            wanted.append({"p": "exists", "target": step["target"]})
    params = [{slots.names[k]: v for k, v in e["params"].items() if k in slots.names} for e in episodes]
    firsts = [seen(db, e["initial"]) for e in episodes]
    out = []
    for pred in wanted:
        try:
            pr.parse(pred, template=True)
            if all(f is not None and verify.evaluate(pr.bind(pred, b), None, f) == "pass"
                   for f, b in zip(firsts, params)):
                if canonical(pred) not in {canonical(x) for x in out}:
                    out.append(pred)
        except pr.PredicateError:
            continue
    return out


def induce(db, intent_class: str, env_class: str, now: float, cfg=None) -> dict:
    """One induction of a class (see the module docstring): {"word": WORDS, "skill": id or None, "version"}."""
    cfg = config.load(db).config if cfg is None else cfg
    k = max(MIN_SOURCES, int(cfg.skill_k))
    found = candidates(db, intent_class, env_class, k)
    if len(found) < k:
        return {"word": "not_enough", "skill": None}
    environment = db.execute("SELECT environment FROM nervous_episodes WHERE id=?", (found[0]["id"],)).fetchone()[0]
    word = "not_aligned"
    for size in range(len(found), MIN_SOURCES - 1, -1):
        window = found[:size]
        held = [e for n, e in enumerate(window, 1) if n % 3 == 0]
        used = [e for n, e in enumerate(window, 1) if n % 3 != 0]
        if len(used) < max(MIN_SOURCES, k - 1):
            break
        try:
            body = anti_unify(db, used, environment, env_class, intent_class, [e["id"] for e in held])
        except NoSkill as no:
            word = no.word
            continue
        skill_id = propose(db, body, now)
        if skill_id is None:
            return {"word": "same_body", "skill": None}
        return {"word": "induced", "skill": skill_id, "version": record.skill(db, skill_id)["version"]}
    return {"word": word, "skill": None}


def due(db, cfg=None) -> list[tuple[str, str]]:
    """The (intent_class, env_class) pairs with at least skill_k verified, independently checked home episodes made
    without a reflex: what a background pass induces."""
    cfg = config.load(db).config if cfg is None else cfg
    return [tuple(r) for r in db.execute(
        "SELECT intent_class, env_class FROM nervous_episodes WHERE outcome='verified' AND channel=? AND reflex=0 "
        "AND device='home' GROUP BY intent_class, env_class HAVING count(*) >= ? ORDER BY max(finished_at) DESC",
        (SOURCE_CHANNEL, max(MIN_SOURCES, int(cfg.skill_k))))]


# ---- applicability ---------------------------------------------------------------------------------------------------

def matching(db, environment: str, percept, plan: dict, *, states=("active",), veto=None) -> list[tuple[dict, dict, dict]]:
    """(row, body, bindings) of every skill in `states` that applies (11.2.2): best `lower` first. PREDICTIVE: `veto`,
    when given (nervous/forethought.py), is read after the `pre` check: a skill whose row it holds is not applicable
    (a learned exception of the skill holds in the current cues)."""
    verbs = [it.get("verb") for it in plan.get("intentions") or ()]
    out = []
    for row in record.skills(db, state=states, environment=environment, env_class=percept.env_class):
        body = row["body"]
        if body is None or body["verbs"] != verbs:
            continue
        roles = [(s["target"] or {}).get("role") or "none" for s in body["steps"]]
        if intent.intent_class(environment, verbs, roles) != row["intent_class"]:
            continue
        bound = bindings(body, plan)
        if bound is None:
            continue
        try:
            pre = bind_all(body["pre"], bound)
            bind_steps(body, bound)
            post = bind_all(body["post"], bound)
            promised = {pr.dumps(q) for q in post}
        except pr.PredicateError:
            continue
        if any(verify.evaluate(p, None, percept) != "pass" for p in pre):
            continue
        if veto is not None and veto(row):
            continue
        # N22: a relation of the plan's goal is what the owner asked the result to be (a count, a sorted list, a
        # setting): a skill applies only when its post states each one, bound alike; one class of verbs and roles
        # holds several such results (sorting a file and setting a value in it are both a read and a write)
        asked = {_literal(g) for g in plan.get("goal") or () if g.get("p") in pr.RELATIONS}
        if not asked <= promised:
            continue
        # spec v1 N-f: and the other way, every relation the skill's post states is asked by the goal (a goal that
        # asks no count is not carried by a counting skill, which would write a count nobody asked for)
        if not {pr.dumps(q) for q in post if q.get("p") in pr.RELATIONS} <= asked:
            continue
        out.append((row, body, bound))
    out.sort(key=lambda t: (-(t[0]["lower"] or 0.0), t[0]["state"] != "active", -t[0]["created_at"]))
    return out


def _literal(pred) -> str | None:
    try:
        return pr.dumps(pr.parse(pred, literal=True))
    except (pr.PredicateError, TypeError):
        return None


def applicable(db, environment: str, percept, plan: dict, *, veto=None):
    """The active skill a reflex runs for this task, as (row, body, bindings), or None."""
    found = matching(db, environment, percept, plan, veto=veto)
    return found[0] if found else None


# ---- the lifecycle ---------------------------------------------------------------------------------------------------

def _row(db, skill_id: str) -> dict:
    row = record.skill(db, skill_id)
    if row is None:
        raise NotFound(f"no skill {skill_id}")
    return row


def change_words(row: dict) -> str:
    return f"skill {row['lineage']} v {row['version']} for {' '.join(row['verbs'])} in {row['environment']}"


def evidence_of(row: dict) -> dict:
    n = row["trials_passed"] + row["trials_failed"]
    return {"trials": n, "passed": row["trials_passed"], "lower": row["lower"] if row["lower"] is not None else 0.0,
            "regressions": row["regressions_failed"]}


def home_only(db, row: dict) -> bool:
    """Whether a skill was made on `home` from episodes made on `home` only (F2)."""
    if row["origin_device"] != "home":
        return False
    sources = record.skill_sources(db, row["id"])
    marks = ",".join("?" * len(sources))
    return not sources or not db.execute(f"SELECT 1 FROM nervous_episodes WHERE id IN ({marks}) AND device<>'home'",
                                         sources).fetchone()


def promote(db, skill_id: str, now: float, *, by: str = "owner") -> dict:
    """eligible -> active (`by`: "owner", or "validated" for the gate) with one ledger row `retain`; the active version
    of the lineage, if any, is superseded in the same transaction. Returns {"active", "superseded"}."""
    if by not in ("owner", "validated"):
        raise ValidationError("a skill is promoted by the owner or by the validated gate")
    with record.transaction(db):
        row = _row(db, skill_id)
        if row["state"] != "eligible":
            raise Conflict(f"skill {skill_id} is {row['state']}, not eligible")
        if by == "validated" and not home_only(db, row):
            raise Conflict(f"skill {skill_id} draws on another device: only the owner promotes it")
        old = db.execute("SELECT id FROM nervous_skills WHERE lineage=? AND state='active'",
                         (row["lineage"],)).fetchone()
        if old is not None:
            record.move_skill(db, old[0], "active", "superseded", "superseded_by_version", now)
        ledger = record.add_ledger(db, change=change_words(row), evidence=evidence_of(row), decision="retain",
                                   decided_by="owner" if by == "owner" else "gate", now=now)
        record.move_skill(db, skill_id, "eligible", "active", by, now, ledger_id=ledger)
    return {"active": skill_id, "superseded": old[0] if old else None}


def promote_validated(db, now: float, cfg=None) -> list[str]:
    """The gate (Sleep's `nervous.promote`): every eligible skill drawn wholly from `home` becomes active, only when
    the settings' promotion policy is `validated`, except one whose evidence is replay only (`evidence.replay_only`:
    no sandbox trial ran; 6 replays of 6 reach an owner-lowered floor of 0.60), which waits for the owner (review 2
    finding 9). Returns the ids promoted."""
    cfg = config.load(db).config if cfg is None else cfg
    if cfg.promotion != "validated":
        return []
    done = []
    for row in sorted(record.skills(db, state="eligible"), key=lambda r: r["created_at"]):
        if home_only(db, row) and not (row.get("evidence") or {}).get("replay_only"):
            try:
                promote(db, row["id"], now, by="validated")
            except Conflict:
                continue
            done.append(row["id"])
    return done


def demote(db, skill_id: str, now: float, *, reason: str = "owner", restore: bool = False) -> dict:
    """active -> rolled_back (`reason` "owner" or "live_failure") with one ledger row `revert`; with `restore` the
    newest superseded version of the lineage returns to active (`restored_by_rollback`). Returns {"rolled_back",
    "restored"}."""
    if reason not in ("owner", "live_failure"):
        raise ValidationError("a skill is demoted by the owner or by its live failures")
    with record.transaction(db):
        row = _row(db, skill_id)
        if row["state"] != "active":
            raise Conflict(f"skill {skill_id} is {row['state']}, not active")
        ledger = record.add_ledger(db, change=change_words(row), evidence=evidence_of(row) | {
            "live_passed": row["live_passed"], "live_failed": row["live_failed"]}, decision="revert",
            decided_by="owner" if reason == "owner" else "gate", now=now)
        record.move_skill(db, skill_id, "active", "rolled_back", reason, now, ledger_id=ledger)
        back = None
        if restore:
            found = db.execute("SELECT id FROM nervous_skills WHERE lineage=? AND state='superseded' "
                               "ORDER BY version DESC LIMIT 1", (row["lineage"],)).fetchone()
            if found is not None:
                back = found[0]
                record.move_skill(db, back, "superseded", "active", "restored_by_rollback", now)
    return {"rolled_back": skill_id, "restored": back}


def rollback(db, skill_id: str, now: float) -> dict:
    """The owner's rollback: the active version goes and the previous one (the newest superseded) returns."""
    return demote(db, skill_id, now, reason="owner", restore=True)


def retire(db, skill_id: str, now: float) -> dict:
    """The owner retires a proposed, eligible or active skill (an active one with a ledger row `revert`)."""
    with record.transaction(db):
        row = _row(db, skill_id)
        if row["state"] not in ("proposed", "eligible", "active"):
            raise Conflict(f"skill {skill_id} is {row['state']}: there is nothing to retire")
        ledger = None
        if row["state"] == "active":
            ledger = record.add_ledger(db, change=change_words(row), evidence=evidence_of(row), decision="revert",
                                       decided_by="owner", now=now)
        record.move_skill(db, skill_id, row["state"], "retired", "owner", now, ledger_id=ledger)
        _unroute(db, skill_id, now)
    return {"retired": skill_id}


def _unroute(db, skill_id: str, now: float) -> None:
    """A retired skill's reflex steps stop counting in the routing figures (spec v1 N-f, lane n2): while the skill was
    active they moved the routes as any performed step does (routing learns from them); at retirement each is taken
    back (routing.unlearn), at the place class of the look before it (the episode's own when that look is gone)."""
    from . import routing
    half_life = config.load(db).config.retention_half_life_days
    rows = db.execute(
        "SELECT s.intention, s.level, s.device, s.verdict, s.at, e.environment, coalesce(p.env_class, e.env_class) "
        "FROM nervous_steps s JOIN nervous_episodes e ON e.id = s.episode_id "
        "LEFT JOIN nervous_percepts p ON p.digest = s.before_digest "
        "WHERE e.skill_id=? AND e.reflex=1 AND s.decision='allowed' AND s.result='performed' AND s.verdict IS NOT NULL",
        (skill_id,)).fetchall()
    for intention, level, device, verdict, at, environment, env_class in rows:
        verb = (json.loads(intention) if isinstance(intention, str) else intention)["verb"]
        routing.unlearn(db, {"env_class": env_class, "environment": environment, "verb": verb, "level": level,
                             "device": device, "verdict": verdict}, at, now, half_life_days=half_life)


def retired_carried(db, episode: dict) -> bool:
    """True for an episode a skill carried (its `skill_id`) once the owner has retired that skill (spec v1 N-f): it
    no longer serves as a worked example (experience.examples) or a narrative (reflection.narratives); the episode
    itself stays in the record."""
    if not episode.get("skill_id"):
        return False
    row = db.execute("SELECT state FROM nervous_skills WHERE id=?", (episode["skill_id"],)).fetchone()
    return row is not None and row[0] == "retired"


def record_use(db, skill_id: str, passed: bool, now: float, cfg=None) -> dict:
    """A live use's outcome: the counts and the failure streak, then the demotion rule (11.4). Returns
    {"demoted": bool, "restored": id or None}."""
    from . import trials
    cfg = config.load(db).config if cfg is None else cfg
    with record.transaction(db):
        row = _row(db, skill_id)
        streak = 0 if passed else row["live_streak_failed"] + 1
        record.count_skill(db, skill_id, now, add={"live_passed" if passed else "live_failed": 1}, streak=streak)
        row = _row(db, skill_id)
        uses = row["live_passed"] + row["live_failed"]
        low = (uses >= DEMOTE_USES and trials.wilson_upper(row["live_passed"], uses) < cfg.promotion_floor)
        if row["state"] == "active" and not passed and (streak >= DEMOTE_STREAK or low):
            out = demote(db, skill_id, now, reason="live_failure", restore=True)
            return {"demoted": True, "restored": out["restored"]}
    return {"demoted": False, "restored": None}


__all__ = ["MAX_STEPS", "NoSkill", "SCHEMA", "Seen", "WORDS", "acknowledged", "anti_unify", "applicable", "bind_all",
           "bind_steps", "bindings", "candidates", "check_body", "demote", "digest_of", "due", "induce", "lineage_of", "matching",
           "material", "params_of", "promote", "promote_validated", "propose", "record_use", "resolve", "retire",
           "rollback", "seen", "type_ok"]
