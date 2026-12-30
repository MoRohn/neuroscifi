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
  interrupted or failed operation, and no text the injection scan flags in what they saw, up to 2 * skill_k of each
  wording (`_asked`): each wording is learned alone (CONTINUAL L24, WORDING_GROWTH), and the second one of a class is a
  skill of its own beside the first (`_lineage_for`). Fewer than skill_k: nothing. Every third (positions 3, 6) is held back for replay trials; the rest (at least max(2, k - 1))
  are anti-unified: their verified steps must align (same intention, verb, how, level, operation, target role at each
  position); a name, path, text, value or pattern that equals a plan parameter in every episode (or holds one inside
  a literal) is that parameter, so a skill always acts on what the plan names; otherwise one equal in every episode
  is a literal, except a CONTENT field (a `text` or `value`: what a place showed or a check read, such as a
  recipient), which is a parameter or nothing (review 2 finding 10), and one that differs is `unbound_parameter`
  (an expectation that does not unify is left out; a
  target that does not stops the induction; a target with no name, anchored only by its role and position `nth`, is
  `no_name`: never a general step, lane N18). A step's value is a parameter's, secret's or key's name equal in
  every episode, or (lane N22, ruling R-19) a derived value, a move or a content transform the same in every episode,
  its words slots of the plan's parameters (`_value_template`; a typed write counts as one when its episode kept it so,
  `_as_derived`, CONTINUAL L17, and then the `post` must state its relation); a value the model composed (`text`) or copied from an
  entity is `value_not_recorded`. A relation goal becomes the `post` with the same slots. When the full window does not
  align, the oldest episodes are dropped one at a time (the newest ones describe the place as it is now: an interface
  change). The lineage is sha256(environment + intent_class + env_class)[:16], or one of its own for a further wording; a body
  equal to an existing version's inserts nothing, except when its sources named kinds of things that the version in use
  does not admit (`_grown`, CONTINUAL L15; new words only with WORDING_GROWTH): the same body is then the next version,
  with a source kept for everything admitted before. Otherwise the next version, `proposed`. A class whose body the shape check refuses (typed
  tasks recorded before their calls were kept) is `not_inducible`, and the other classes go on. One learned from typed tasks whose
  goal leaves a parameter out is `goal_incomplete` (`_unchecked`, L27). What the owner took
  back with a version (`_refuse_sources`: a rollback, an undo, a retirement) is no source again, nor is another episode
  that would bring its words back (`_taken_back`, CONTINUAL L21; `follow_marks`, L23). Nor is one whose goal does not
  say the kind of what was made (`_kinds_agree`, L23): a folder made by a step is named by `folder_exists`, and each
  existence check is of the kind the final look shows. A lineage whose version in use was lost to a forget may
  have the same body induced again (`_free_again`), unless an earlier version returned (`after_forget`).
- `propose(db, body, now)`: insert a body as a new version (what induction and lane N12's planted skills call);
  `check_body` refuses a body outside the shape above. A body its lineage held is not proposed again, except one that
  a review retired (RECOVERABLE, `_recoverable`), as a new version (`recovered`) with trials of its own.
- `applicable(db, environment, percept, plan, ...)` (11.2.2-11.2.3): the active skill (the highest `lower`) whose
  environment and class are the percept's, whose verbs are the plan's, whose parameters all bind from the plan with
  their types, and whose `pre` passes on the percept, and whose `post` states exactly the relations the plan's goal
  asks (lane N22 one way, spec v1 N-f the other), and (CONTINUAL L15) whose sources were asked in the same words
  (`masked`: the request, `objective` in `plan` when the caller has one, with its values masked) and named the same
  kinds of things (`_shaped`: a path's ending, and folder or file as the read-back recorded it); with its bindings. A
  request or a source that says a value twice, or does not name a folder the skill makes as a folder, admits nothing
  (`_wording`, L21, L23). The goal says the kind (`_of_kind`, L23): it names the same folders by `folder_exists` as the
  `post`. A
  plan without intentions (a typed task) is looked up by its goal instead (`_by_goal`): the parameters are bound by
  unifying the whole goal with the whole `post`; the checks above hold; and exactly one skill, bound one way, must be
  left. A goal can say
  less than the request (`file_exists` alone does not say who is to make the file, or of what), so the goal only
  proposes. `quiet` says which skills
  a rule held back, in the words of QUIET. Limits: GOAL_PLACES, and goals of at most MAX_GOAL_FOUND checks.
  `retired_carried(db, episode)`: an episode a skill the owner retired carried, which no longer serves as a worked
  example or a narrative.
- `promote` (eligible -> active, one `nervous.procedural` ledger row `retain`; the active version of the lineage is
  superseded in the same transaction; by the gate, only with the support `_unsupported` asks for, `trial_variants`
  passed sandbox trials on record among it, CONTINUAL L5: the owner's own promotion is not held to it),
  `promote_validated` (the gate, only when the settings say `validated`, only for skills drawn wholly from `home`),
  `demote` / `rollback` (active -> rolled_back, ledger `revert`; a rollback restores the newest superseded version, an
  automatic demotion the newest one that still qualifies, `_qualified`), `retire`, `recheck` (a restored copy asks
  each skill in use again), and `record_use`: a live use's outcome; two failures in a row, two uses in a row whose
  task ended `unverified` (counted from 0 when a version is put back, L23), or after five uses a Wilson upper bound
  below the settings' promotion floor, demote (11.4).
"""

from __future__ import annotations

import hashlib
import itertools
import json
import os
import posixpath
import re
from urllib.parse import urlsplit

from ..instance.errors import Conflict, NotFound, ValidationError
from . import config, derived, hygiene, intent, record, verify, vocab
from . import percept as pc
from . import predicates as pr
from .policy import Policy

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
RECOVERABLE = ("consolidated", "obsolete", "review")    # CONTINUAL L19: a body retired so may be proposed again
WORDS = ("not_enough", "not_aligned", "unbound_parameter", "value_not_recorded", "no_name", "same_body",
         "no_plan", "induced", "not_inducible", "goal_incomplete")
# CONTINUAL L15: why a skill that fits a request by its goal (or its plan) stays quiet: the request's words are none of
# its sources'; a name is of a kind they never had; a call of theirs cannot be told again for these values; more than one
# skill or binding is left. And the two limits of the lookup by goal
QUIET = ("words", "shape", "unbound", "ambiguous", "place", "goal_size")
GOAL_PLACES = ("files",)
MAX_GOAL_FOUND = 4
MAX_SOURCES = 64
# CONTINUAL L24, owner decision D-C6: whether one verified task in a new wording teaches it to a skill already held. False:
# each wording is learned on its own, from skill_k lessons asked in it, as a skill of its own
WORDING_GROWTH = False
# CONTINUAL L23: the kind of thing each existence check of a skill's goal or post is of
EXISTS = {"file_exists": "file", "folder_exists": "folder"}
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


def _class_lineage(row: dict) -> str:
    """The lineage of the class of a skill, a body or an episode: its first skill's, and the one every refusal of a source
    names, whichever skill of the class it was taken back from."""
    return lineage_of(row["environment"], row["intent_class"], row["env_class"])


def digest_of(body: dict) -> str:
    """The body's digest without its provenance (two inductions of the same procedure have one digest)."""
    return hashlib.sha256(canonical({k: v for k, v in body.items() if k not in ("sources", "held")})
                          .encode("utf-8")).hexdigest()


def contract_of(row: dict) -> str:
    """What a skill does, whatever its lineage, its steps and the names of its parameters: the digest of its place, its
    `post` and its `pre` (as sets), a parameter known by the checks it stands in. A body with no `post` says nothing of what
    it does, and is its own contract. An undo refuses it (learning_gate.undo)."""
    body = row["body"] or {}
    parts = [[canonical(p) for p in body.get(key) or ()] for key in ("post", "pre")]
    if not parts[0]:
        return row["body_digest"]

    def stands_in(name):
        return [sorted(pr.PLACEHOLDER.sub(lambda m: "{*}" if m.group(1) == name else "{}", text)
                       for text in part if "{" + name + "}" in text) for part in parts]
    names = {name for part in parts for text in part for name in pr.PLACEHOLDER.findall(text)}
    order = {name: n for n, name in enumerate(sorted(names, key=lambda name: (stands_in(name), name)))}
    shape = [sorted(pr.PLACEHOLDER.sub(lambda m: "{%d}" % order[m.group(1)], text) for text in part) for part in parts]
    return hashlib.sha256(canonical([row["environment"], row["env_class"], *shape]).encode("utf-8")).hexdigest()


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
        # (a composite's: a value two components share, and a path inside a folder that one makes)
        if any(found.get(tuple(at)) != value for at in p.get("also") or ()) or \
                p.get("under") and not value.startswith(out[p["under"]] + "/"):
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
    """`body` when it has the shape of the module docstring (a composite's: compose.py's), else ValidationError."""
    from . import compose
    if isinstance(body, dict) and body.get("schema") == compose.SCHEMA:
        return compose.check_body2(body)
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


def propose(db, body: dict, now: float, *, origin_device: str = "home", again: bool = False,
            lineage: str | None = None) -> str | None:
    """Insert `body` as the next version of its lineage (its class's when None), `proposed`, with references to its sources
    and held-back episodes; None when a version of the lineage already has this body (nothing is inserted; `again`: the
    same body is inserted, for its sources, `_grown`) and may not return (`_recoverable`). Its id otherwise."""
    from . import compose
    check_body(body)
    lineage = lineage or (compose.lineage_of2(body) if body["uses"] else _class_lineage(body))
    digest = digest_of(body)
    with record.transaction(db):
        versions = db.execute("SELECT version, body_digest FROM nervous_skills WHERE lineage=?", (lineage,)).fetchall()
        known = not again and any(d == digest for _v, d in versions)
        if known and not _recoverable(db, body, lineage, digest):
            return None
        row = {"lineage": lineage, "version": max((v for v, _d in versions), default=0) + 1,
               "environment": body["environment"], "env_class": body["env_class"],
               "intent_class": body["intent_class"], "verbs": list(body["verbs"]), "body": body,
               "body_digest": digest, "support": len(body["sources"]), "origin_device": origin_device}
        return record.add_skill(db, row, list(body["sources"]) + list(body["held"]), now,
                                reason="recovered" if known else "induced")


def same_in_use(db, row: dict) -> dict | None:
    """The skill of another lineage in use that does what this one does (`contract_of`)."""
    contract = contract_of(row)
    return next((r for r in record.skills(db, state="active", env_class=row["env_class"])
                 if r["lineage"] != row["lineage"] and contract_of(r) == contract), None)


def _recoverable(db, body: dict, lineage: str, digest: str) -> bool:
    """Whether a body its lineage held may be proposed again (CONTINUAL L19): every version with it was retired as
    RECOVERABLE says, none of the class with it was ended by the owner or rolled back (but for the version the lineage was
    joined into, when the owner took only that one back), and the procedure was not undone. A composite retired because
    another skill does the same waits until that one has left use."""
    from ..instance import learning_gate as gate
    same = [r for r in _of_class(db, body) if r["body_digest"] == digest]
    held = [r for r in same if r["lineage"] == lineage]
    return bool(held) and all(r["state"] == "retired" and r["reason"] in RECOVERABLE for r in held) \
        and not any(r["state"] == "rolled_back" and not (r["reason"] == "owner" and lineage in {
            a["lineage"] for a in absorbed(db, r["lineage"])}) or r["reason"] == "owner" and r["state"] == "retired"
            for r in same) \
        and not gate.undone(db, gate.skill_change(db, held[0])) \
        and not (body["uses"] and any(r["reason"] == "consolidated" for r in held) and same_in_use(db, held[0]))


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
    kept = {i: it["derived"] for i, it in enumerate(plan["intentions"]) if "derived" in it}
    return {"id": episode["id"], "plan": plan, "params": params_of(plan), "steps": [
        _as_derived(s, kept) for s in steps if s["verdict"] == "pass" or acknowledged(s, episode)],
        "initial": episode["initial_digest"], "typed_derived": bool(kept)}


def _as_derived(step: dict, kept: dict) -> dict:
    """A step as induction and replay read it: a typed write kept as derived content (CONTINUAL L17, `Loop.derived_write`;
    `kept`: by intention) as the plan interface records one, its source the target. The row itself is never changed."""
    held = kept.get(step["intention"]["i"]) if step["op"] == "write_file" else None
    return step if held is None else dict(step, target=held["source"], args=dict(
        step["args"], role="file", value={"source": "derived", "ref": held["ref"]}))


def acknowledged(step: dict, episode: dict) -> bool:
    """A service call whose only check is the server's own answer (R-12: verdict `unknown` on the `same_channel`; the
    api level has no other read of one call), in an episode whose goal was then verified on an independent read-back
    (R-18: outcome `verified`, channel `independent`). Such a step is source material as a passed step is: the
    episode, not the call's acknowledgement, is the evidence. Never a step of an episode verified any other way."""
    return step["level"] == "api" and step["verdict"] == "unknown" and step["channel"] == "same_channel" \
        and episode.get("outcome") == "verified" and episode.get("channel") == SOURCE_CHANNEL


def candidates(db, intent_class: str, env_class: str, k: int) -> list[dict]:
    """The usable sources of a class, newest first, at most 2k asked in one wording (`asked`; None for all when
    WORDING_GROWTH), among its newest 8k verified episodes (see the module docstring)."""
    rows = db.execute(
        f"SELECT {', '.join(record.EPISODE_COLUMNS)} FROM nervous_episodes WHERE intent_class=? AND env_class=? "
        "AND outcome='verified' AND channel=? AND reflex=0 AND device='home' "
        "ORDER BY finished_at DESC, rowid DESC LIMIT ?", (intent_class, env_class, SOURCE_CHANNEL, 8 * k)).fetchall()
    out, taken_back = [], None
    for row in rows:
        row = dict(zip(record.EPISODE_COLUMNS, row))
        asked = None if WORDING_GROWTH else _asked(db, row["id"])
        if sum(e["asked"] == asked for e in out) >= 2 * k:
            continue
        if taken_back is None:
            taken_back = _taken_back(db, row)
        if taken_back(row["id"]):
            follow_marks(db, row, [row["id"]])
            continue
        found = material(db, row)
        if found is not None and found["steps"] and _kinds_agree(
                found["plan"].get("goal") or [],
                [s["args"].get("path") or "" for s in found["steps"] if s["args"].get("how") == "make_dir"],
                _looks(db, row)[0]):
            out.append(dict(found, asked=asked))
    return out


def _of_class(db, row: dict) -> list[dict]:
    """Every skill of the class of a skill, a body or an episode, newest first."""
    return record.skills(db, environment=row["environment"], intent_class=row["intent_class"], env_class=row["env_class"])


def _taken_back(db, row: dict):
    """CONTINUAL L21: whether an episode (its id) may no longer teach the class of `row` (a skill, a body or an episode):
    the owner took it back with a version (`_refuse_sources`), or it was asked in words that only such episodes brought: no
    source of a version that was not stopped, or that ended only because it was joined into another, has them."""
    refused = record.refused_sources(db, _class_lineage(row))
    if not refused:
        return lambda _episode_id: False
    held = [e for r in _of_class(db, row) if (r["reason"] == "consolidated" or not _stopped(db, r)) and r["state"] not in (
        "proposed", "eligible") for e in (r["body"]["sources"] if r["body"] else record.skill_sources(db, r["id"]))]
    lost = {_asked(db, e) for e in refused} - {_asked(db, e) for e in held if e not in refused} - {None}
    return lambda episode_id: episode_id in refused or _asked(db, episode_id) in lost


def follow_marks(db, row: dict, episode_ids) -> None:
    """CONTINUAL L23: a removal follows its wording: each of these episodes (of the class of `row`, a skill or an episode)
    that may not teach it for its words alone (`_taken_back`) is refused as those that brought them were, so
    forgetting them does not bring the wording back. Done when the owner takes a version back, when a verified task ends
    and when induction passes one over: a forget is too late, the words are gone. When every episode asked so is
    forgotten, the removal is forgotten with them."""
    from ..instance import learning_gate as gate
    lineage, taken_back = _class_lineage(row), _taken_back(db, row)
    with record.transaction(db):
        for episode_id in filter(taken_back, episode_ids):
            gate.refuse(db, f"skill.{lineage}.{episode_id}")


def _asked(db, episode_id: str) -> str | None:
    """An episode's request, masked by its own plan, each value named by its place there: comparable between the episodes
    of one class whatever the body."""
    ep = record.episode(db, episode_id)
    plan = _plan_of(db, ep["task_id"]) if ep is not None else None
    if plan is None:
        return None
    return masked(_said(db, ep), {f"{i}.{key}": value for (i, key), value in params_of(plan).items()})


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
    if any(e["typed_derived"] for e in episodes) and not _states_its_content(body):
        raise NoSkill("unbound_parameter")      # CONTINUAL L17: it would check less than the lessons' goals did
    check_body(body)
    if _unchecked(db, body):
        raise NoSkill("goal_incomplete")
    return body


def _unchecked(db, body: dict) -> bool:
    """CONTINUAL L27: whether a skill learned from typed tasks alone has a parameter its `post` does not name: a typed
    request is matched by its goal (`goal_bindings`), so it could never run."""
    if body.get("uses") or {p["name"] for p in body.get("params", ())} <= {
            n for q in body.get("post", ()) for n in pr.placeholders(q)}:
        return False
    sources = [record.episode(db, e) for e in body["sources"]]
    return bool(sources) and all(e is not None and Policy.from_json(e["policy"]).interface == "typed" for e in sources)


def _states_its_content(body: dict) -> bool:
    """CONTINUAL L17: whether the `post` states, for each derived content step of a body, the relation it mirrors, of the
    same source and words."""
    for step in body["steps"]:
        found = derived.parse_content((step["value"] or {}).get("derived"), template=True)
        if found is not None and not any(
                q["p"] == found[0] and q.get("source", q["path"]) == (step["target"] or {}).get("name")
                and tuple(q[k] for k in vocab.DERIVED_CONTENT_ARGS.get(found[0], ())) == found[1]
                for q in body["post"] if q["p"] in vocab.DERIVED_CONTENT):
            return False
    return True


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
    """One induction of a class, each wording on its own (CONTINUAL L24; see the module docstring): {"word": WORDS,
    "skill": id or None, "version"} of the first wording a skill was induced from, else the newest wording's word; "more":
    the ids of the skills induced from other wordings."""
    cfg = config.load(db).config if cfg is None else cfg
    k = max(MIN_SOURCES, int(cfg.skill_k))
    found = candidates(db, intent_class, env_class, k)
    asked = {e["asked"]: [x for x in found if x["asked"] == e["asked"]] for e in found}
    done = [_induce(db, lessons, intent_class, env_class, now, k) for lessons in asked.values() if len(lessons) >= k]
    made = [d for d in done if d["skill"] is not None]
    if not made:
        return done[0] if done else {"word": "not_enough", "skill": None}
    return dict(made[0], more=[d["skill"] for d in made[1:]])


def _induce(db, found: list[dict], intent_class: str, env_class: str, now: float, k: int) -> dict:
    """The skill induced from these lessons, newest first, or the word that says why there is none."""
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
        except ValidationError:
            word = "not_inducible"
            continue
        lineage = _lineage_for(db, body, found[0]["asked"])
        skill_id = propose(db, body, now, lineage=lineage)
        if skill_id is None:
            grown = _grown(db, body, lineage) or (body if _free_again(db, body, lineage) else None)
            if grown is None:
                return {"word": "same_body", "skill": None}
            skill_id = propose(db, grown, now, again=True, lineage=lineage)
        return {"word": "induced", "skill": skill_id, "version": record.skill(db, skill_id)["version"]}
    return {"word": word, "skill": None}


def _lineage_for(db, body: dict, asked: str | None) -> str:
    """The lineage a body learned from one wording (`asked`, `_asked`) belongs to (CONTINUAL L24): that of the skill in use
    that answers the wording, else of a skill drawn from it alone, whatever became of it; else the class's own, unless a
    skill for other words waits or is in use there; else one of its own, named after its newest lesson's id, so that no
    word of a request is in it."""
    own = _class_lineage(body)
    if WORDING_GROWTH:
        return own
    rows = [r for r in _of_class(db, body) if not (r["body"] or {}).get("uses")]      # (a composite's is never an atomic one's)
    for row in rows:
        if row["state"] == "active" and row["body"] and asked in {_asked(db, t["id"]) for t in told(db, row["body"])}:
            return row["lineage"]
    for row in rows:
        if {_asked(db, e) for e in record.skill_sources(db, row["id"])} == {asked}:
            return row["lineage"]
    if not any(r["lineage"] == own and r["state"] in ("proposed", "eligible", "active") for r in rows):
        return own
    return hashlib.sha256((own + body["sources"][0]).encode("utf-8")).hexdigest()[:16]


def _grown(db, body: dict, lineage: str) -> dict | None:
    """`body`, equal to a version already held, with the sources that make it admit more (CONTINUAL L15): when the
    lineage's active version has this body and one of `body`'s sources named a kind of thing, or (only with WORDING_GROWTH)
    was asked in words, that no version of it was drawn from. A source of the versions in use or on trial, asked in the
    same words unless WORDING_GROWTH, is kept for everything only they admit. None when nothing is new, or it would take
    more than MAX_SOURCES."""
    digest = digest_of(body)
    versions = [r for r in record.skills(db, lineage=lineage) if r["body_digest"] == digest and r["body"] is not None]
    if not any(r["state"] == "active" for r in versions):
        return None
    admitted = set().union(*(_admits(t) for t in told(db, body)))
    if admitted <= set().union(*(_admits(t) for r in versions for t in told(db, r["body"]))):
        return None
    sources, taken_back, asked = list(body["sources"]), _taken_back(db, body), _asked(db, body["sources"][0])
    if absorbed(db, lineage):                        # (joined from two: every lesson stays, or a wording would be lost)
        now = next(r["body"] for r in versions if r["state"] == "active")
        sources, held = ([e for e in dict.fromkeys((*body[key], *now[key])) if not taken_back(e)]
                         for key in ("sources", "held"))
        return None if len(sources) > MAX_SOURCES else dict(body, sources=sources, held=[
            e for e in held if e not in sources])
    for row in versions:
        for t in told(db, row["body"]) if row["state"] in ("active", "eligible", "proposed") else ():
            if not _admits(t) <= admitted and not taken_back(t["id"]) and (
                    WORDING_GROWTH or _asked(db, t["id"]) == asked):
                sources.append(t["id"])
                admitted |= _admits(t)
    if len(sources) > MAX_SOURCES:
        return None
    return dict(body, sources=sources, held=[e for e in body["held"] if e not in sources])


def due(db, cfg=None) -> list[tuple[str, str]]:
    """The (intent_class, env_class) pairs with at least skill_k verified, independently checked home episodes made
    without a reflex: what a background pass induces."""
    cfg = config.load(db).config if cfg is None else cfg
    return [tuple(r) for r in db.execute(
        "SELECT intent_class, env_class FROM nervous_episodes WHERE outcome='verified' AND channel=? AND reflex=0 "
        "AND device='home' GROUP BY intent_class, env_class HAVING count(*) >= ? ORDER BY max(finished_at) DESC",
        (SOURCE_CHANNEL, max(MIN_SOURCES, int(cfg.skill_k))))]


# ---- applicability ---------------------------------------------------------------------------------------------------

def matching(db, environment: str, percept, plan: dict, *, states=("active",),
             veto=None) -> list[tuple[dict, dict, dict]]:
    """(row, body, bindings) of every skill in `states` that applies (11.2.2): best `lower` first. PREDICTIVE: `veto`,
    when given (nervous/forethought.py), is read after the `pre` check: a skill whose row it holds is not applicable
    (a learned exception of the skill holds in the current cues)."""
    return _by_plan(db, environment, percept, plan, states, veto)[0]


def _by_plan(db, environment, percept, plan, states, veto) -> tuple[list, list]:
    """(what `matching` returns, [(skill id, "words" or "shape") of each that would apply but for the request's words
    or the kinds of its names])."""
    verbs = [it.get("verb") for it in plan.get("intentions") or ()]
    out, held = [], []
    for row in record.skills(db, state=states, environment=environment, env_class=percept.env_class):
        body = row["body"]
        if body is None or body["verbs"] != verbs or body.get("uses"):      # (compose.fitting: typed only)
            continue
        bound = bindings(body, plan)
        if bound is None or not _applies(row, body, environment, percept, plan, bound, veto):
            continue
        sources = told(db, body)
        if not _of_kind(body, sources, plan.get("goal") or (), bound):
            continue
        if "objective" in plan and not _worded(body, sources, plan["objective"], bound):
            held.append((row["id"], "words"))
            continue
        if not _shaped(body, sources, bound, percept):
            held.append((row["id"], "shape"))
            continue
        out.append((row, body, bound))
    out.sort(key=lambda t: (-(t[0]["lower"] or 0.0), t[0]["state"] != "active", -t[0]["created_at"]))
    return out, held


def _applies(row, body, environment, percept, plan, bound, veto) -> bool:
    """Whether a skill with these bindings fits the class, the percept and the relations of the plan's goal."""
    roles = [(s["target"] or {}).get("role") or "none" for s in body["steps"]]
    if intent.intent_class(environment, body["verbs"], roles) != row["intent_class"]:
        return False
    try:
        pre = bind_all(body["pre"], bound)
        bind_steps(body, bound)
        post = bind_all(body["post"], bound)
        promised = {pr.dumps(q) for q in post}
    except pr.PredicateError:
        return False
    if any(verify.evaluate(p, None, percept) != "pass" for p in pre):
        return False
    if veto is not None and veto(row):
        return False
    # N22: a relation of the plan's goal is what the owner asked the result to be (a count, a sorted list, a
    # setting): a skill applies only when its post states each one, bound alike; one class of verbs and roles
    # holds several such results (sorting a file and setting a value in it are both a read and a write)
    asked = {_literal(g) for g in plan.get("goal") or () if g.get("p") in pr.RELATIONS}
    if not asked <= promised:
        return False
    # spec v1 N-f: and the other way, every relation the skill's post states is asked by the goal (a goal that
    # asks no count is not carried by a counting skill, which would write a count nobody asked for)
    return {pr.dumps(q) for q in post if q.get("p") in pr.RELATIONS} <= asked


def _literal(pred) -> str | None:
    try:
        return pr.dumps(pr.parse(pred, literal=True))
    except (pr.PredicateError, TypeError):
        return None


# ---- what the sources say of a request (CONTINUAL L15) ---------------------------------------------------------------

def told(db, body: dict) -> list[dict]:
    """What each of a body's sources still held says: its request (`words`, `_wording`), its plan's intentions, the body's
    parameters as it bound them (`own`), and the listings its last and first look recorded. Of a skill drawn from more than
    one wording (as builds before CONTINUAL L24 made them) only the sources whose wording at least skill_k of its lessons,
    the held-back ones too, were asked in. A lesson the owner took back says nothing."""
    refused = record.refused_sources(db, _class_lineage(body))
    out, sources = [], [e for e in body["sources"] if e not in refused]
    asked = [] if WORDING_GROWTH else [_asked(db, e) for e in dict.fromkeys(sources + body["held"]) if e not in refused]
    if len(set(asked)) > 1:
        k = config.load(db).config.skill_k
        sources = [e for e in sources if asked.count(_asked(db, e)) >= k]
    for episode_id in sources:
        ep = record.episode(db, episode_id)
        plan = _plan_of(db, ep["task_id"]) if ep is not None else None
        own = bindings(body, plan) if plan is not None else None
        if own is None:
            continue
        out.append({"id": episode_id, "words": _wording(body, _said(db, ep), own), "intentions": plan["intentions"],
                    "own": own, "types": {p["name"]: p["type"] for p in body["params"]}, "files": _looks(db, ep)})
    return out


def _said(db, ep: dict) -> str:
    return db.execute("SELECT objective FROM web_tasks WHERE id=?", (ep["task_id"],)).fetchone()[0]


def _looks(db, ep: dict) -> list[dict]:
    return [_files(seen(db, ep[k])) for k in ("final_digest", "initial_digest")]


def _files(p) -> dict:
    files = p.facts.get("files") if p is not None else None
    return files if isinstance(files, dict) else {}


def masked(objective: str, bound: dict) -> str | None:
    """A request with each bound value replaced by its parameter's name; spacing, the case of its first letter and a
    closing full stop aside. Every other word counts as it stands. None when a value stands in it more than once: one of
    them may be a word of the request ("a file named file"), and the mask would hide it (CONTINUAL L21)."""
    names = {v: n for n, v in reversed(sorted(bound.items()))}
    values = "|".join(re.escape(v) for v in sorted(names, key=len, reverse=True))
    pattern = re.compile(rf"(?<!\w)(?:{values})(?!\w)" if values else r"(?!)")
    found = pattern.findall(objective)
    if len(found) > len(set(found)):
        return None
    text = pattern.sub(lambda m: f"\x00{names[m.group(0)]}\x00", objective)
    text = " ".join(text.split()).removesuffix(".").rstrip()
    return text[:1].casefold() + text[1:]


def _wording(body: dict, objective: str, bound: dict) -> str | None:
    """The words by which a request asks for this body (`masked`), or None when they admit nothing: a value said twice,
    or a folder the body makes that the request does not name as a folder and nothing else (`intent.kinds_said`):
    "Create LICENSE in this folder" may mean a file (CONTINUAL L21, L23). A reason to stay quiet only: the kind itself is
    in the goal (`_of_kind`)."""
    if any(intent.kinds_said(_fill(path, bound), objective) != {"folder"} for path in _made(body)):
        return None
    return masked(objective, bound)


def _made(body: dict) -> list[str]:
    """The path (a template) of each folder a body's steps make, as the step expects it there; "" when it does not say."""
    return [next((q["path"] for q in s["expect"] if q["p"] in EXISTS), "") for s in body["steps"]
            if s["how"] == "make_dir"]


def _kinds_agree(goal, made, files: dict) -> bool:
    """CONTINUAL L23: whether a goal says the kind of what was made: each folder of `made` by `folder_exists`, and each
    existence check of the kind the final look (`files`, a listing) shows there (one it does not list is not judged)."""
    folders = {posixpath.normpath(g["path"]) for g in goal if g["p"] == "folder_exists"}
    return {posixpath.normpath(p) for p in made} <= folders and all(
        _shape("path", g["path"], [files])[1] in (None, EXISTS[g["p"]]) for g in goal if g["p"] in EXISTS)


def _of_kind(body: dict, sources: list[dict], goal, bound: dict) -> bool:
    """CONTINUAL L23: whether the goal asks for the very kinds this body was learned to make: its sources' goals said them
    (`_kinds_agree`: never so for a skill learned from `file_exists` of a folder), the goal names the same folders by
    `folder_exists` as the `post` does, and, for a body that writes a file, every `file_exists` of the `post`."""
    post = {name: {q["path"] for q in bind_all(body["post"], bound) if q["p"] == name} for name in EXISTS}
    asked = {name: {g["path"] for g in goal if g.get("p") == name} for name in EXISTS}
    if post["folder_exists"] != asked["folder_exists"] or any(s["how"] == "write" for s in body["steps"]) \
            and not post["file_exists"] <= asked["file_exists"]:
        return False
    return all(_kinds_agree(bind_all(body["post"], own), [_fill(path, own) for path in _made(body)], files)
               for own, files in [(bound, {}), *((s["own"], s["files"][0]) for s in sources)])


def _worded(body: dict, sources: list[dict], objective: str, bound: dict) -> bool:
    """Whether the request is in the words of one of the sources."""
    words = _wording(body, objective, bound)
    return words is not None and any(s["words"] == words for s in sources)


def _shape(kind: str, value: str, listings) -> tuple[str, str | None]:
    """(the ending of a name, what the first listing that holds it says it is: folder, file, link; None when none
    does). A hidden name is a kind of its own; a text has an ending only when it is a file's."""
    name = posixpath.basename(value.rstrip("/"))
    ending = posixpath.splitext(name)[1].casefold()
    if kind != "path":
        return ending if ending[1:] in intent.FILE_EXTENSIONS else "none", None
    held = next((files[value.rstrip("/")] for files in listings if value.rstrip("/") in files), None)
    return ("hidden" if name.startswith(".") else "") + (ending or "none"), \
        None if held is None else {"dir": "folder", "link": "link"}.get(held, "file")


def _admits(source: dict) -> set:
    """What one source lets a skill be asked: its words, and the kind of each name it was given."""
    out = {("words", source["words"])} - {("words", None)}
    for name, value in source["own"].items():
        if source["types"][name] in ("path", "text"):
            ending, held = _shape(source["types"][name], value, source["files"])
            out |= {("ending", name, ending), ("kind", name, held)}
    return out


def _shaped(body: dict, sources: list[dict], bound: dict, percept) -> bool:
    """Whether every path and text bound is of a kind the skill's sources had for that parameter: its ending, and, for
    a path that is there already, folder or file."""
    admitted = set().union(*(_admits(s) for s in sources))
    for p in body["params"]:
        if p["type"] not in ("path", "text"):
            continue
        ending, held = _shape(p["type"], bound[p["name"]], [_files(percept)])
        if ("ending", p["name"], ending) not in admitted or \
                held is not None and ("kind", p["name"], held) not in admitted:
            return False
    return True


def plan_said(sources: list[dict], body: dict, bound: dict, objective: str) -> dict | None:
    """The plan of a skill found by its goal: the intentions of the source asked in these words, each parameter that
    is one of the body's given its new value, each that is the same in every source kept; None when no source was
    asked so, or a parameter is neither (what it should be now is not known)."""
    words = _wording(body, objective, bound)
    source = next((s for s in sources if s["words"] == words), None)
    if words is None or source is None:
        return None
    out = []
    for i, it in enumerate(source["intentions"]):
        parameters = {}
        for key, value in (it.get("parameters") or {}).items():
            vector = [(s["intentions"][i].get("parameters") or {}).get(key) for s in sources]
            name = next((n for n in source["own"] if vector == [s["own"][n] for s in sources]), None)
            if name is None and any(v != value for v in vector):
                return None
            parameters[key] = value if name is None else bound[name]
        out.append({"verb": it["verb"], "object": parameters.get("path", "")[:intent.MAX_OBJECT], "expect": [],
                    "parameters": parameters})
    return {"intentions": out}


# ---- the lookup by goal (CONTINUAL L15) ------------------------------------------------------------------------------

def _unify(template, value) -> dict | None:
    """The parameters that make a template this bound JSON value, or None. A string holds one parameter (as
    `_Slots.text` makes them), perhaps more than once."""
    if isinstance(template, str) and isinstance(value, str):
        names = set(pr.PLACEHOLDER.findall(template))
        if len(names) != 1:
            return {} if template == value and not names else None
        name = names.pop()
        parts = [re.escape(part) for part in template.split("{" + name + "}")]
        found = re.fullmatch("(.+)".join(parts[:2]) + "".join(r"\1" + part for part in parts[2:]), value, re.DOTALL)
        return {name: found.group(1)} if found else None
    if isinstance(template, dict) and isinstance(value, dict) and set(template) == set(value):
        return _unify_all((template[k], value[k]) for k in template)
    if isinstance(template, list) and isinstance(value, list) and len(template) == len(value):
        return _unify_all(zip(template, value))
    return {} if type(template) is type(value) and template == value else None


def _unify_all(pairs) -> dict | None:
    out = {}
    for template, value in pairs:
        found = _unify(template, value)
        if found is None or any(out.get(k, v) != v for k, v in found.items()):
            return None
        out |= found
    return out


def goal_bindings(body: dict, goal) -> list[dict]:
    """Every way the whole goal is the body's `post` (each check of one is one of the other), with every parameter
    bound and of its type; [] for a goal of more than MAX_GOAL_FOUND checks."""
    if not goal or len(goal) != len(body["post"]) or len(goal) > MAX_GOAL_FOUND:
        return []
    try:
        goal = [pr.parse(g, literal=True) for g in goal]
    except pr.PredicateError:
        return []
    types = {p["name"]: p["type"] for p in body["params"]}
    out = []
    for order in itertools.permutations(goal):
        found = _unify_all(zip(body["post"], order))
        if found is not None and found not in out and set(found) == set(types) \
                and all(type_ok(types[n], v) for n, v in found.items()):
            out.append(found)
    return out


def _by_goal(db, environment, percept, plan, veto) -> tuple[list, list]:
    """([(row, body, bindings)] of the one active skill, bound the one way, that a typed task's goal, words and names
    fit, or []; [(skill id, word of QUIET)] of those a rule held back, or [(None, a limit's word)])."""
    goal, said = plan.get("goal") or [], plan.get("objective") or ""
    rows = [r for r in record.skills(db, state="active", environment=environment, env_class=percept.env_class)
            if r["body"] is not None and not r["body"].get("uses") and _states_its_content(r["body"])]
    if not goal or not rows:
        return [], []
    if environment not in GOAL_PLACES:
        return [], [(None, "place")]
    if len(goal) > MAX_GOAL_FOUND:
        return [], [(None, "goal_size")]
    fits, held = [], []
    for row in rows:
        body = row["body"]
        left = [b for b in goal_bindings(body, goal) if _applies(row, body, environment, percept, plan, b, veto)]
        if not left:
            continue
        sources = told(db, body)
        left = [b for b in left if _of_kind(body, sources, goal, b)]
        if not left:
            continue
        for rule, holds in (("words", lambda b: _worded(body, sources, said, b)),
                            ("shape", lambda b: _shaped(body, sources, b, percept)),
                            ("unbound", lambda b: plan_said(sources, body, b, said) is not None)):
            left = [b for b in left if holds(b)]
            if not left:
                held.append((row["id"], rule))
                break
        fits += [(row, body, b) for b in left]
    if len(fits) > 1:
        return [], held + [(i, "ambiguous") for i in dict.fromkeys(row["id"] for row, _body, _bound in fits)]
    return fits, held


def applicable(db, environment: str, percept, plan: dict, *, veto=None):
    """The active skill a reflex runs for this task, as (row, body, bindings), or None. A plan without intentions is a
    typed task's: `goal`, and `objective`, the request."""
    found = matching(db, environment, percept, plan, veto=veto) if plan.get("intentions") else \
        _by_goal(db, environment, percept, plan, veto)[0]
    return found[0] if found else None


def quiet(db, environment: str, percept, plan: dict, *, veto=None) -> list[tuple[str | None, str]]:
    """(skill id, word of QUIET) of each active skill that fits this task's plan or goal and that a rule held back;
    (None, the word) when a limit kept any from being looked for."""
    return _by_plan(db, environment, percept, plan, ("active",), veto)[1] if plan.get("intentions") else \
        _by_goal(db, environment, percept, plan, veto)[1]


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
    """Whether a skill was made on `home` from episodes made on `home` only (F2). One with no source is not known to
    be."""
    if row["origin_device"] != "home":
        return False
    sources = record.skill_sources(db, row["id"])
    marks = ",".join("?" * len(sources))
    return bool(sources) and not db.execute(
        f"SELECT 1 FROM nervous_episodes WHERE id IN ({marks}) AND device<>'home'", sources).fetchone()


def built_from(db, body: dict) -> tuple[bool, bool]:
    """(whether a body could do what none of the skills it is built from could, whether the owner took one of them back):
    what the learning gate asks of a composite; (False, False) of an atomic body."""
    from . import compose
    if not body.get("uses") and body.get("schema", SCHEMA) == SCHEMA:
        return False, False
    return compose.privilege_gained(db, body) != "", compose.standing(db, body) == "undone"


def _unsupported(db, row: dict, cfg=None) -> str | None:
    """Why the gate does not put a version in use, None when it does (CONTINUAL L5): the learning gate does not allow it;
    it is not drawn from `home`; it rests on a source the owner took back (`_taken_back`); it is of a class whose refused
    words a restore could not keep (`record.words_lost`); it passed fewer than `cfg.trial_variants` (the settings' when
    None) sandbox trials; or, of a composite, what `compose.unsupported` says. The owner may promote an atomic one all the
    same, and a composite not (`promote`)."""
    from . import compose
    from ..instance import learning_gate as gate
    cfg = config.load(db).config if cfg is None else cfg
    skill_id, answer = row["id"], gate.tier(db, gate.skill_change(db, row))
    whole = bool((row["body"] or {}).get("uses"))
    may = "" if whole else "; the owner may promote it"
    if answer.tier != "automatic":
        return f"{answer.reason}: the learning gate does not put skill {skill_id} in use{may}"
    if not home_only(db, row):
        return f"skill {skill_id} is not drawn from this machine alone" + ("" if whole else ": only the owner promotes it")
    if any(map(_taken_back(db, row), record.skill_sources(db, skill_id))):
        return f"refused_source: skill {skill_id} rests on a task the owner took back{may}"
    if record.words_lost(db, _class_lineage(row)):
        return f"refused_source: skill {skill_id} may be one the owner took back before this copy was restored{may}"
    if row["state"] == "eligible" and _joins(db, row):
        return f"duplicate: skill {skill_id} was joined from one that is still in use beside it"
    ran = db.execute("SELECT count(*) FROM nervous_trials WHERE skill_id=? AND kind='sandbox' AND passed=1",
                     (skill_id,)).fetchone()[0]
    if ran < cfg.trial_variants:
        return f"no_sandbox_trials: skill {skill_id} passed {ran} of the {cfg.trial_variants} it needs{may}"
    return compose.unsupported(db, row, cfg) if whole else None


def _joins(db, row: dict) -> bool:
    """Whether a version rests on the lessons of another lineage's skill in use that does the same: one joined from two
    (learn.review), which takes over from both at once or not at all."""
    body = row["body"] or {}
    mine = set(body.get("sources") or ())
    return not body.get("uses") and any(
        r["lineage"] != row["lineage"] and r["body"] and not r["body"]["uses"] and mine & set(r["body"]["sources"])
        and contract_of(r) == contract_of(row) for r in _of_class(db, row) if r["state"] == "active")


def absorbed(db, lineage: str) -> list[dict]:
    """The skills that were joined into this lineage's (learn.review `consolidate`), oldest first, while their bodies are
    held and none of their lineage was learned anew."""
    if not record.present(db, "nervous_reviews"):
        return []
    out = {}
    for held in record.reviews(db):
        if held["decision"] == "consolidate":
            rows = [record.skill(db, i) for i in (held["skill_id"], held["other"])]
            if any(r and r["lineage"] == lineage for r in rows):
                out |= {r["lineage"]: r for r in rows if r and r["reason"] == "consolidated" and r["body"]
                        and r["lineage"] != lineage and not record.skills(db, lineage=r["lineage"], state="active")}
    return list(out.values())


def _withdrawn(db, row: dict) -> set[str]:
    """The lessons a joined version no longer uses because the owner took back the skill they came with (`take_back`): that
    skill's own, and those asked in its words. Empty when nothing else is left of the version."""
    body, refused = row["body"] or {}, record.refused_sources(db, _class_lineage(row))
    if refused.issuperset(body.get("sources", ())):
        return set()
    theirs = {e for r in absorbed(db, row["lineage"]) for e in record.skill_sources(db, r["id"])} & refused
    words = {_asked(db, e) for e in theirs}
    return {e for e in refused if e in theirs or _asked(db, e) in words}


def _by_owner(db, row: dict) -> bool:
    """Whether the owner put a version that is or was in use there (its ledger row, or its reason)."""
    return row["reason"] == "owner" or db.execute(
        "SELECT 1 FROM improvement_ledger WHERE id=? AND decision='retain' AND decided_by='owner'",
        (row["ledger_id"],)).fetchone() is not None


def _part_taken(db, row: dict) -> bool:
    """Whether the owner took back a part of this very version (`set_aside_built_on`): it does not return to use, even
    when the part is allowed again, unless it still waits and the owner puts it in use (`_allow`)."""
    return [f"part_undone.{row['id']}", 0] in record._refusals(db)


def set_aside_built_on(db, now: float, taken=()) -> None:
    """A skill left use, in the caller's transaction: each composite in use that is built on one no longer there
    (compose.lost), and each built on such a composite, is set aside with it (`quarantined`, `dependency`): its steps leave
    the routes and a review is due, which waits for the part (learn.due_reviews). `taken`: the lineages of what the owner
    took back; a composite built on that, in use, waiting, set aside or replaced, is marked for good (`_part_taken`)."""
    from . import compose
    from ..instance import learning_gate as gate
    taken, moved = set(taken), True
    while moved:
        moved = False
        for row in record.skills(db, state=("proposed", "eligible", "active", "quarantined", "superseded"), limit=1_000_000):
            gone = {pin["lineage"]: word for pin in (row["body"] or {}).get("uses") or ()
                    if (word := compose.lost(db, pin))}
            if (taken & set(gone) or "undone" in gone.values()) and not _part_taken(db, row):
                gate.refuse(db, f"part_undone.{row['id']}")
                taken.add(row["lineage"])
                moved = True
            if gone and row["state"] == "active":
                ledger = record.add_ledger(db, change=change_words(row), evidence=evidence_of(row), decision="revert",
                                           decided_by="gate", now=now)
                record.move_skill(db, row["id"], "active", "quarantined", "dependency", now, ledger_id=ledger)
                _unroute(db, row["id"], now, row["state_at"])
                record.add_review(db, row["id"], "dependency_changed", now)
                moved = True


def _unfit(db, row: dict) -> bool:
    """What is asked even of a version the owner put in use (CONTINUAL L19): whether the owner took it, a part of it
    (`_part_taken`) or a lesson of it back (but for one it does without, `_withdrawn`), a lesson is no longer held, a skill
    it is built from is gone or has another body now (L20), or it can never run (`_unchecked`)."""
    from ..instance import learning_gate as gate
    body = {"sources": (), "held": (), **(row["body"] or {})}
    gone = record.refused_sources(db, _class_lineage(row)).intersection(body["sources"])
    return gate.undone(db, gate.skill_change(db, row)) or _part_taken(db, row) \
        or bool(gone) and not gone <= _withdrawn(db, row) \
        or any(record.episode(db, e) is None for e in (*body["sources"], *body["held"])) \
        or any(not any(r["body_digest"] == pin.get("digest") for r in record.skills(
            db, lineage=pin.get("lineage") or "", state=("active", "superseded"))) for pin in body.get("uses") or ()) \
        or _unchecked(db, body)


def _qualified(db, row: dict) -> dict | None:
    """The version that takes over from one that failed in use: the newest superseded one that is fit and, unless the
    owner put it in use, still has the gate's support, and whose body is neither the failed one nor one stopped before
    (CONTINUAL L5, L20). None whose procedure the owner undid is fit, not even when only a version that waited was undone
    (learning_gate.waited_only): that left the version in use alone, and lets no other return."""
    versions = record.skills(db, lineage=row["lineage"])
    out = {row["body_digest"], *(r["body_digest"] for r in versions if _stopped(db, r))}
    return next((r for r in sorted(versions, key=lambda r: -r["version"])
                 if r["state"] == "superseded" and r["body_digest"] not in out and not _unfit(db, r)
                 and (_by_owner(db, r) or _unsupported(db, r) is None)), None)


def _allow(db, row: dict) -> None:
    """The owner puts a version in use: the refusals of it, of its sources and of every other task asked in their words
    end (CONTINUAL L23: the later act wins; L24)."""
    from ..instance import learning_gate as gate
    words = {_asked(db, e) for e in (row["body"] or {}).get("sources", ())} - {None}
    refused = record.refused_sources(db, _class_lineage(row))
    record.allow_sources(db, _class_lineage(row), {*record.skill_sources(db, row["id"]),
                                                   *(e for e in refused if _asked(db, e) in words)})
    gate.allow(db, f"skill.{row['lineage']}", f"part_undone.{row['id']}",
               f"contract.{contract_of(row)}", f"taken.{contract_of(row)}")


def recheck(db, now: float, live_refusals: list, ended: set) -> int:
    """In a restored copy (record.carry): each skill in use is asked again, and one that is unfit, or that the learning gate
    does not allow and the owner did not put in use, is set aside (`quarantined`) with a review due. A refusal only the
    archive holds does not count against a skill the owner put in use since, and is lifted; one the live file holds stays
    whatever the owner put in use (`live_refusals`: the live file's; `ended`: the
    skills the archive holds as retired or rolled back, which no such refusal is older than). Returns how many."""
    from ..instance import learning_gate as gate
    count = 0
    for row in record.skills(db, state="active", limit=1_000_000):
        mine, own = _by_owner(db, row), _class_lineage(row)
        targets = {f"skill.{row['lineage']}", *(f"skill.{own}.{e}" for e in (row["body"] or {}).get("sources", ()))}
        if mine and row["id"] not in ended and targets.isdisjoint(m[0] for m in live_refusals):
            held = record._refusals(db)
            _allow(db, row)
            for mark in held:                                     # (what the live file still refuses is a later undo)
                if mark in live_refusals:
                    gate.refuse(db, *mark)
        if _unfit(db, row) or not mine and gate.tier(db, gate.skill_change(db, row)).tier != "automatic":
            record.move_skill(db, row["id"], "active", "quarantined", "restore", now)
            _unroute(db, row["id"], now, row["state_at"])
            record.add_review(db, row["id"], "restore", now)
            count += 1
    before = len(record.skills(db, state="active", limit=1_000_000))
    set_aside_built_on(db, now)
    return count + before - len(record.skills(db, state="active", limit=1_000_000))


def promote(db, skill_id: str, now: float, *, by: str = "owner", cfg=None) -> dict:
    """eligible -> active (`by`: "owner", or "validated" for the gate) with one ledger row `retain`; the active version
    of the lineage, if any, is superseded in the same transaction. The owner's promotion ends what was refused of
    the version (`_allow`); it is refused (Conflict) for a composite that still lacks the support, because every use of one
    asks for it (compose.fitting) and it would never run. The gate refuses (Conflict) one without the support it asks for
    (`_unsupported`), and one that did not show it does what the version it replaces must still do (`must_pass`:
    learn.unproven). Returns {"active", "superseded"}."""
    from . import learn
    if by not in ("owner", "validated"):
        raise ValidationError("a skill is promoted by the owner or by the validated gate")
    with record.transaction(db):
        row = _row(db, skill_id)
        if row["state"] != "eligible":
            raise Conflict(f"skill {skill_id} is {row['state']}, not eligible")
        why = _unsupported(db, row, cfg) if by == "validated" else None
        if by == "validated" and why is None and learn.unproven(db, row, now):
            why = f"must_pass: skill {skill_id} did not show it does what the one in use must do; the owner may promote it"
        if why is not None:
            raise Conflict(why)
        old = db.execute("SELECT id, state_at FROM nervous_skills WHERE lineage=? AND state='active'",
                         (row["lineage"],)).fetchone()
        if old is not None:
            record.move_skill(db, old[0], "active", "superseded", "superseded_by_version", now)
            _unroute(db, old[0], now, old[1])
        if by == "owner":
            _allow(db, row)
            why = _unsupported(db, row, cfg) if (row["body"] or {}).get("uses") else None
            if why is not None:
                raise Conflict(why)
        ledger = record.add_ledger(db, change=change_words(row), evidence=evidence_of(row), decision="retain",
                                   decided_by="owner" if by == "owner" else "gate", now=now)
        record.move_skill(db, skill_id, "eligible", "active", by, now, ledger_id=ledger)
    return {"active": skill_id, "superseded": old[0] if old else None}


def promote_validated(db, now: float, cfg=None) -> list[str]:
    """The gate (Sleep's `nervous.promote`): every eligible skill drawn wholly from `home` becomes active, only when
    the settings' promotion policy is `validated`, except one whose evidence is replay only (`evidence.replay_only`:
    its place has no sandbox) or that `promote` refuses for want of passed sandbox trials, which waits for the owner
    (review 2 finding 9, CONTINUAL L5). One that would replace a version in use is first tried on what that one must still
    do (learn.take_over). Returns the ids promoted."""
    from . import learn
    cfg = config.load(db).config if cfg is None else cfg
    if cfg.promotion != "validated":
        return []
    done = []
    for row in sorted(record.skills(db, state="eligible"), key=lambda r: r["created_at"]):
        if home_only(db, row) and not (row.get("evidence") or {}).get("replay_only"):
            if learn.take_over(db, row, now, lambda _db, _operations: None, cfg=cfg):
                continue
            try:
                promote(db, row["id"], now, by="validated", cfg=cfg)
            except Conflict:
                continue
            done.append(row["id"])
    return done


def demote(db, skill_id: str, now: float, *, reason: str = "owner", restore: bool = False) -> dict:
    """active -> rolled_back (`reason` "owner" or "live_failure") with one ledger row `revert`; with `restore` an
    earlier version of the lineage returns to active (`restored_by_rollback`): the newest superseded one for the owner
    that they did not undo, and after live failures the newest that qualifies (`_qualified`), else none, and a review is due. None
    returns when the owner undid what it does, even only in a version that waited (learning_gate.waited_only). After
    the owner undid a skill that was joined into this version, a rollback of it restores nothing, not the first wording either:
    the undo refused what both do (`contract_of`), and nothing taken back returns by itself. Returns
    {"rolled_back", "restored"}."""
    if reason not in ("owner", "live_failure"):
        raise ValidationError("a skill is demoted by the owner or by its live failures")
    with record.transaction(db):
        row = _row(db, skill_id)
        if row["state"] != "active":
            raise Conflict(f"skill {skill_id} is {row['state']}, not active")
        if not restore:
            found = None
        elif reason == "owner":
            from ..instance import learning_gate as gate
            found = max((r for r in record.skills(db, lineage=row["lineage"], state="superseded")
                         if not gate.undone(db, gate.skill_change(db, r)) and not _part_taken(db, r)),
                        key=lambda r: r["version"], default=None)
        else:
            found = _qualified(db, row)
        unverified = (row["evidence"] or {}).get("unverified_streak", 0)
        ledger = record.add_ledger(db, change=change_words(row), evidence=evidence_of(row) | {
            "live_passed": row["live_passed"], "live_failed": row["live_failed"]}
            | ({"unverified_streak": unverified} if unverified else {})
            | ({"restored_version": found["version"]} if found is not None else {}), decision="revert",
            decided_by="owner" if reason == "owner" else "gate", now=now)
        if reason == "owner":
            _refuse_sources(db, row, {e for r in absorbed(db, row["lineage"]) for e in record.skill_sources(db, r["id"])}
                            if restore else ())
        record.move_skill(db, skill_id, "active", "rolled_back", reason, now, ledger_id=ledger)
        _unroute(db, skill_id, now, row["state_at"])
        if reason == "owner":
            follow_marks(db, row, _verified(db, row))
        back = None
        if found is not None:
            back = found["id"]
            _put_back(db, back, now)
        elif restore and reason == "live_failure" and record.present(db, "nervous_reviews"):
            record.add_review(db, skill_id, "live_failure", now)
        set_aside_built_on(db, now, {row["lineage"]} if reason == "owner" else ())
        if back is not None and _row(db, back)["state"] != "active":
            back = None                                           # (a composite without its part: set aside at once)
    return {"rolled_back": skill_id, "restored": back}


def _put_back(db, skill_id: str, now: float) -> None:
    """A superseded version returns to use, its row of unverified uses at 0 (CONTINUAL L23)."""
    evidence = _row(db, skill_id)["evidence"] or {}
    if evidence.get("unverified_streak"):
        record.count_skill(db, skill_id, now, evidence=evidence | {"unverified_streak": 0})
    record.move_skill(db, skill_id, "superseded", "active", "restored_by_rollback", now)


def _verified(db, row: dict) -> list[str]:
    """The verified episodes of a skill's class."""
    return [r[0] for r in db.execute("SELECT id FROM nervous_episodes WHERE environment=? AND intent_class=? AND "
                                     "env_class=? AND outcome='verified'",
                                     (row["environment"], row["intent_class"], row["env_class"]))]


def _refuse_sources(db, row: dict, spared=()) -> None:
    """CONTINUAL L21: the owner takes a version back. The episodes that only it was drawn from (no version before it, in
    use or superseded, nor the one in use now, names them; or one only tried itself on them, and never admitted their words) are refused for its
    lineage, as any undo is (learning_gate.refuse): for good, carried by a restore, and gone with the episode
    (record.py). `spared`: those of the skills joined into it, which a rollback (`rollback`, not an undo) leaves free to be
    learned from again. Another skill of the class in use keeps its own lessons; one that this skill was joined into gives
    up those it had from it, and what else it was taught in words only this one brought."""
    from ..instance import learning_gate as gate
    before = [r for r in record.skills(db, lineage=row["lineage"], state=("active", "superseded"))
              if r["version"] < row["version"] or r["state"] == "active" and r["id"] != row["id"]]
    others = [r for r in _of_class(db, row) if r["state"] == "active" and r["lineage"] != row["lineage"] and r["body"]]
    into = _into(db, row)
    before += [r for r in others if r not in into]
    named = {e for r in before for e in record.skill_sources(db, r["id"])}
    words = {_asked(db, e) for r in before for e in r["body"]["sources"]}
    for episode_id in record.skill_sources(db, row["id"]):
        if episode_id not in spared and (episode_id not in named or _asked(db, episode_id) not in words):
            gate.refuse(db, f"skill.{_class_lineage(row)}.{episode_id}")
    mine = set(record.skill_sources(db, row["id"]))
    for joined in into:
        kept = [r["id"] for r in (*record.skills(db, lineage=joined["lineage"]), *absorbed(db, joined["lineage"]))
                if mine.isdisjoint(record.skill_sources(db, r["id"]))]
        only = {_asked(db, e) for e in mine} - {_asked(db, e) for i in kept for e in record.skill_sources(db, i)}
        for episode_id in record.skill_sources(db, joined["id"]):
            if _asked(db, episode_id) in only:
                gate.refuse(db, f"skill.{_class_lineage(row)}.{episode_id}")


def _into(db, row: dict) -> list[dict]:
    """The skills in use that a skill was joined into."""
    return [r for r in _of_class(db, row) if r["state"] == "active" and r["lineage"] != row["lineage"]
            and row["id"] in {a["id"] for a in absorbed(db, r["lineage"])}]


def _lost_in_use(db, lineage: str) -> dict | None:
    """The version of a lineage that was in use when the forget of one of its sources retired it, None when a version is
    in use, or the last one was stopped by a decision. The lineage's newest ledger row names what was in use last: the
    version it put in use, or the one a rollback put back."""
    rows = {r["version"]: r for r in record.skills(db, lineage=lineage)}
    last = db.execute("SELECT id, change, evidence, decision FROM improvement_ledger WHERE capability=? AND change LIKE ? "
                      "ORDER BY id DESC LIMIT 1", (record.LEDGER_CAPABILITY, f"skill {lineage} v %")).fetchone()
    if last is None or any(r["state"] == "active" for r in rows.values()):
        return None
    named = rows.get(int(last[1].split()[3]))
    if named is None or named["ledger_id"] != last[0]:
        return None                                  # a copy whose ledger is older than its skills: not known
    row = named if last[3] == "retain" else rows.get(json.loads(last[2]).get("restored_version"))
    return row if row is not None and row["reason"] == "source_forgotten" else None


def _stopped(db, row: dict) -> bool:
    """Whether a decision (the owner's, a failed trial, live failures, no use) ended this version."""
    if row["state"] == "rolled_back" or row["state"] == "retired" and row["reason"] != "source_forgotten":
        return True
    return db.execute("SELECT 1 FROM improvement_ledger WHERE id=? AND decision='revert'",
                      (row["ledger_id"],)).fetchone() is not None


def _usable(db, lost: dict, digest: str) -> bool:
    """Whether a body may be used again after `lost` (`_lost_in_use`): it is the body that was in use, or no version
    with it was stopped."""
    return digest == lost["body_digest"] or not any(
        _stopped(db, r) for r in record.skills(db, lineage=lost["lineage"]) if r["body_digest"] == digest)


def _free_again(db, body: dict, lineage: str) -> bool:
    """CONTINUAL L21: whether a body a version already has may be proposed once more: the version in use was lost to a
    forget, and none with this body waits."""
    lost, digest = _lost_in_use(db, lineage), digest_of(body)
    return lost is not None and _usable(db, lost, digest) and not any(
        r["body_digest"] == digest for r in record.skills(db, lineage=lineage, state=("proposed", "eligible")))


def before_forget(db, task_id: str, now: float) -> None:
    """Before a task is forgotten, in the forget's transaction: each skill in use that one of its episodes taught leaves use
    with it (the schema's trigger retires it), so the steps it performed leave the routes first (`_unroute`), while it is
    still known since when it was in use."""
    for skill_id, since in db.execute(
            "SELECT DISTINCT s.id, s.state_at FROM nervous_skills s JOIN nervous_refs r ON r.owner_kind='skill' AND "
            "r.owner_id=s.id AND r.kind='episode' JOIN nervous_episodes e ON e.id=r.ref WHERE s.state='active' AND "
            "e.task_id=?", (task_id,)).fetchall():
        _unroute(db, skill_id, now, since)


def after_forget(db, now: float) -> list[str]:
    """CONTINUAL L21: after a forget (record.invalidate_for_forget, in its transaction), each lineage whose version in use
    lost a source has its newest superseded version that still has its body put back, when the gate still allows the
    lineage, none of its sources was taken back, its body was not stopped, and it is fit and has the support asked of one
    a failed version gives way to (`_qualified`); so none when the owner undid what it does, even only in a version that
    waited (learning_gate.waited_only). Returns the ids put back that are in use: a composite whose part left use too is
    set aside at once. A lineage with none may be induced again (`_free_again`)."""
    from ..instance import learning_gate as gate
    back = []
    for lineage in dict.fromkeys(r["lineage"] for r in record.skills(db, state="superseded")):
        lost = _lost_in_use(db, lineage)
        if lost is None:
            continue
        taken_back = _taken_back(db, lost)
        for row in sorted(record.skills(db, lineage=lineage, state="superseded"), key=lambda r: -r["version"]):
            if _usable(db, lost, row["body_digest"]) and not any(map(taken_back, row["body"]["sources"])) \
                    and gate.tier(db, gate.skill_change(db, row), now=now).tier == "automatic" \
                    and not _unfit(db, row) and (_by_owner(db, row) or _unsupported(db, row) is None):
                _put_back(db, row["id"], now)
                back.append(row["id"])
                break
    set_aside_built_on(db, now)
    return [skill_id for skill_id in back if _row(db, skill_id)["state"] == "active"]


def rollback(db, skill_id: str, now: float) -> dict:
    """The owner's rollback: the active version goes and the previous one (the newest superseded) returns. A skill that was
    joined into it stays retired; its lessons may teach a new version of it, which is tried and gated like any."""
    return demote(db, skill_id, now, reason="owner", restore=True)


def retire(db, skill_id: str, now: float) -> dict:
    """The owner retires a proposed, eligible, active or quarantined skill (an active one with a ledger row `revert`)."""
    with record.transaction(db):
        row = _row(db, skill_id)
        if row["state"] not in ("proposed", "eligible", "active", "quarantined"):
            raise Conflict(f"skill {skill_id} is {row['state']}: there is nothing to retire")
        ledger = None
        if row["state"] == "active":
            ledger = record.add_ledger(db, change=change_words(row), evidence=evidence_of(row), decision="revert",
                                       decided_by="owner", now=now)
        _refuse_sources(db, row)
        record.move_skill(db, skill_id, row["state"], "retired", "owner", now, ledger_id=ledger)
        follow_marks(db, row, _verified(db, row))
        if row["state"] != "quarantined":                            # (taken back when it was set aside)
            _unroute(db, skill_id, now, row["state_at"] if row["state"] == "active" else 0.0)
        set_aside_built_on(db, now, {row["lineage"]})
    return {"retired": skill_id}


def take_back(db, skill_id: str, now: float) -> dict:
    """The owner's undo of a skill in any state (CONTINUAL L25): one in use is rolled back, one waiting or set aside is
    retired, one that already left use stays where it is; each time its own sources are refused, and a review still due is
    closed. The version in use that it was joined into stays in use for the other words alone. Returns the skill as it was;
    Conflict for one that left use and that the owner already took back itself (not only a skill it is built from)."""
    from ..instance import learning_gate as gate
    with record.transaction(db):
        row = _row(db, skill_id)
        # (a version that was in use is not taken back yet when only one that waited, and does the same, was)
        itself = row["reason"] == "owner" or not gate.waited_only(db, contract_of(row))
        if row["state"] == "active":
            demote(db, skill_id, now, reason="owner")
        elif row["state"] in ("proposed", "eligible", "quarantined"):
            retire(db, skill_id, now)
        elif ([f"skill.{row['lineage']}", 0] in record._refusals(db)
              or itself and [f"contract.{contract_of(row)}", 0] in record._refusals(db)) and not (_into(db, row) and set(
                    record.skill_sources(db, skill_id)) - record.refused_sources(db, _class_lineage(row))):
            raise Conflict(f"skill {skill_id} was taken back already")
        else:
            _refuse_sources(db, row)
            follow_marks(db, row, _verified(db, row))
        if record.present(db, "nervous_reviews"):
            for due in record.reviews(db, skill_id=skill_id, state="due"):
                retired = _row(db, skill_id)["state"] == "retired"
                record.decide_review(db, due["id"], "retire" if retired else "revert", now)
    return row


def _unroute(db, skill_id: str, now: float, since: float) -> None:
    """A skill leaves use (retired, replaced, rolled back, ended by a forget, or set aside by a review or a restore:
    CONTINUAL, spec 8.2): the reflex steps it performed since it last entered use (`since`), and no others, are taken
    back, so each is taken back once. They stop counting in the routing figures (spec v1 N-f, lane n2): while the skill was
    active they moved the routes as any performed step does (routing learns from them); at retirement each is taken
    back (routing.unlearn), at the place class of the look before it (the episode's own when that look is gone)."""
    from . import routing
    half_life = config.load(db).config.retention_half_life_days
    rows = db.execute(
        "SELECT s.intention, s.level, s.device, s.verdict, s.at, e.environment, coalesce(p.env_class, e.env_class) "
        "FROM nervous_steps s JOIN nervous_episodes e ON e.id = s.episode_id "
        "LEFT JOIN nervous_percepts p ON p.digest = s.before_digest "
        "WHERE e.skill_id=? AND e.reflex=1 AND s.decision='allowed' AND s.result='performed' AND s.verdict IS NOT NULL "
        "AND s.at>=?", (skill_id, since)).fetchall()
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


def record_use(db, skill_id: str, passed: bool | None, now: float, cfg=None) -> dict:
    """A live use's outcome: the counts and the failure streak, then the demotion rule (11.4). `passed` None (CONTINUAL
    L21): every step passed and the task still ended `unverified`: neither a pass nor a failure, counted on its own
    (`unverified_streak` of the skill's evidence, ended by a pass), and DEMOTE_STREAK in a row demote as failures do.
    Returns {"demoted": bool, "restored": id or None}."""
    from . import trials
    cfg = config.load(db).config if cfg is None else cfg
    with record.transaction(db):
        row = _row(db, skill_id)
        evidence = row["evidence"] or {}
        if passed is None:
            unverified = evidence.get("unverified_streak", 0) + 1
            record.count_skill(db, skill_id, now, evidence=evidence | {"unverified_streak": unverified})
            if row["state"] == "active" and unverified >= DEMOTE_STREAK:
                out = demote(db, skill_id, now, reason="live_failure", restore=True)
                return {"demoted": True, "restored": out["restored"]}
            return {"demoted": False, "restored": None}
        if passed and evidence.get("unverified_streak"):
            record.count_skill(db, skill_id, now, evidence=evidence | {"unverified_streak": 0})
        streak = 0 if passed else row["live_streak_failed"] + 1
        record.count_skill(db, skill_id, now, add={"live_passed" if passed else "live_failed": 1}, streak=streak)
        row = _row(db, skill_id)
        uses = row["live_passed"] + row["live_failed"]
        low = (uses >= DEMOTE_USES and trials.wilson_upper(row["live_passed"], uses) < cfg.promotion_floor)
        if row["state"] == "active" and not passed and (streak >= DEMOTE_STREAK or low):
            out = demote(db, skill_id, now, reason="live_failure", restore=True)
            return {"demoted": True, "restored": out["restored"]}
    return {"demoted": False, "restored": None}


__all__ = ["GOAL_PLACES", "MAX_GOAL_FOUND", "MAX_STEPS", "NoSkill", "QUIET", "SCHEMA", "Seen", "WORDS",
           "absorbed", "acknowledged", "anti_unify", "applicable", "bind_all", "bind_steps", "bindings", "candidates",
           "check_body", "contract_of", "demote", "digest_of", "due", "goal_bindings", "induce", "lineage_of", "masked", "matching", "material", "params_of", "plan_said", "promote", "promote_validated",
           "propose", "quiet", "recheck", "record_use", "resolve", "retire", "rollback", "seen", "set_aside_built_on", "take_back", "told", "type_ok"]
