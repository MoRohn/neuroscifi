"""Composites: a skill built from skills in use (CONTINUAL, spec 6; L6, L20). It is a `nervous_skills` row like any other,
tried and gated as a whole. For a request, `fitting` says which one does it; reflex.py runs it.

The body (schema SCHEMA) has the keys of skills.py's, flat: `verbs`, `steps`, `pre`, `post` and `params` are those of its
components, one after another, each step's `i` moved on. It is 2 to MAX_COMPONENTS skills of one place class, each of
schema /1 (no composite of composites), at most MAX_POST checks and MAX_STEPS steps, files places only. Two things more:

    "uses": [{"skill", "lineage", "version", "digest": the component's row and the digest of its body, the pin,
              "inputs": {component parameter: composite parameter},
              "verbs": [first, last], "steps": [first, last], "post": [first, last]}]    # its slices, inclusive
    a parameter is {"name", "type", "i", "key",
                    "also": [[i, key]...]: the other places of the plan that must hold the same value (a shared path),
                    "under": the parameter of a folder an earlier component makes, when this path lies in it, else null}

- `compose(db, goal, ...)`: the body for a goal, or a `Refusal` whose word is one of WORDS. The goal is covered exactly by
  whole `post`s; no component is added for what another needs (`unmet_pre`, deferred: every effect must be asked for).
- A component that reads what another makes is refused: in another form as `incompatible`, else as `input_changed`. The
  final check compares a source with the first look at the place (verify.relate), and a file made on the way was not
  there: such a whole could never be verified, in a trial or for a request.
- `privilege_gained(db, body)`: what the whole could do that no component could, as a word, '' for nothing. The learning
  gate asks it (`widens`) every time; a body it cannot read gains.
- `standing(db, body)`: whether the components still stand, as a word; what a promotion and every use must ask.
- `lost(db, pin)`: why a part ends the use of what is built on it; skills.set_aside_built_on asks it whenever one leaves use.
- `unsupported(db, row, cfg)`: what a promotion asks beyond an atomic skill's.
- `bases`, `contents`, `parts`, `replay`: what trials.py asks for a composite.
- `fitting(db, ...)`: the composite in use that does all a typed request asks, bound the one way. The whole goal is its
  components' `post`s, nothing left over; the request is one clause for each component, joined by JOINS, each in words
  that component was learned from, with its own values in it; every rule of a single skill's lookup (skills.py) holds for
  each; what a promotion asks holds now (`skills._unsupported`); and no name of where a component was learned comes along
  (`_fixed`). Which reading of a goal is meant ("delete x, rename a to b" does not say in its goal which file became b)
  only the words decide; when they leave more than one, none is used.
- `still(db, row)`: whether a skill may go on, asked before each step.
"""
from __future__ import annotations

import copy
import hashlib
import itertools
import posixpath
import random
import re
from typing import NamedTuple

from ..instance.errors import ValidationError
from . import intent, methods, record, skills, verify, vocab
from . import predicates as pr

SCHEMA = "nsf.nervous.skill/2"
MAX_COMPONENTS, MAX_POST, MAX_STEPS = 4, skills.MAX_GOAL_FOUND, 11
MAX_NODES, MAX_BASES = 64, 8
WORDS = ("no_cover", "unmet_pre", "incompatible", "input_changed", "conflict", "privilege")
# The form of a file a content step writes, and of the one it reads
WRITES = {"column_of": "lines", "sorted_unique": "lines", "counted": "number", "rows_as_json": "json", "ini_value": "ini"}
READS = {"column_of": "csv", "rows_as_json": "csv", "ini_value": "ini", "sorted_unique": "lines", "counted": "lines"}
_PATH_OPS = ("list_dir", "read_file", "write_file", "make_dir", "move_path", "remove_path")    # a path may be shared by
_USE_KEYS = {"skill", "lineage", "version", "digest", "inputs", "verbs", "steps", "post"}
JOINS = (" and then ", ", then ", " then ", " and ", ", ", "; ")       # what may stand between two clauses of a request
MAX_CUTS = 12                                       # a request that could be parted in more places is not read as parts
_DIGEST = re.compile(r"[0-9a-f]{64}")
_LINEAGE = re.compile(r"[0-9a-f]{16}")


class Refusal(NamedTuple):
    word: str
    why: str = ""                       # of `privilege`: the word of privilege_gained


class _Effects(NamedTuple):
    needs: set                          # the paths that must be there first
    reads: dict                         # path -> the form its content must have (None: any)
    makes: dict                         # path -> the form it is given (None: not known), "folder"
    gone: set


# ---- a goal, covered -------------------------------------------------------------------------------------------------

def compose(db, goal, environment: str, env_class: str, *, rule: str = "goal_order", percept=None):
    """The composite body of the skills in use that do exactly what `goal` (bound checks) says, or a Refusal: that of the
    first cover found when every one is refused. `percept`: the place, when it is known; without it what the components
    need of the place is only the body's `pre`. `rule`: methods.COVER."""
    try:
        goal = [pr.parse(g, literal=True) for g in goal]
    except (pr.PredicateError, TypeError):
        return Refusal("no_cover")
    if environment not in skills.GOAL_PLACES or not 2 <= len(goal) <= MAX_POST:
        return Refusal("no_cover")
    rows = [r for r in record.skills(db, state="active", environment=environment, env_class=env_class)
            if r["body"] is not None and _component(r["body"])]
    first = None
    for parts in methods.covers(_covers(goal, list(range(len(goal))), methods.cover(rows, rule), (), itertools.count(1)), rule):
        out = _whole(db, parts, percept)
        if isinstance(out, dict):
            return out
        first = first or out
    return first or Refusal("no_cover")


def _component(body: dict) -> bool:
    """Whether a body may be a component: atomic, its `post` of checks whose effects are known, naming every parameter, and
    stating what its content steps write."""
    known = {"file_exists", "folder_exists", "file_absent", "moved", "copied", *WRITES}
    named = {n for q in body["post"] for n in pr.placeholders(q)}
    return body["schema"] == skills.SCHEMA and not body["uses"] and body["environment"] in skills.GOAL_PLACES \
        and bool(body["post"]) and {q["p"] for q in body["post"]} <= known \
        and named == {p["name"] for p in body["params"]} and skills._states_its_content(body)


def _covers(goal, left, rows, parts, nodes):
    """Every list of (row, bindings), depth first, at most MAX_NODES components tried in all: the first uncovered check is
    met by one component, whose other checks are met by others still uncovered."""
    if not left:
        if len(parts) > 1:
            yield parts
        return
    if len(parts) == MAX_COMPONENTS:
        return
    for row in rows:
        body = row["body"]
        if len(body["post"]) > len(left):
            continue
        if next(nodes) > MAX_NODES:
            return
        paths = [p["name"] for p in body["params"] if p["type"] == "path"]
        for others in itertools.combinations(left[1:], len(body["post"]) - 1):
            mine = (left[0], *others)
            for bound in skills.goal_bindings(body, [goal[n] for n in mine]):
                if len({posixpath.normpath(bound[p]) for p in paths}) == len(paths):       # (never over its own source)
                    yield from _covers(goal, [n for n in left if n not in mine], rows, (*parts, (row, bound)), nodes)


def _effects(body: dict, bound: dict) -> _Effects:
    out = _Effects(set(), {}, {}, set())
    for q in skills.bind_all(body["pre"], bound):
        if q["p"] == "exists" and q["target"].get("name"):
            out.needs.add(posixpath.normpath(q["target"]["name"]))
    for q in skills.bind_all(body["post"], bound):
        path, name = posixpath.normpath(q["to"] if q["p"] in ("moved", "copied") else q["path"]), q["p"]
        if name == "file_absent":
            out.gone.add(path)
            continue
        out.makes[path] = "folder" if name == "folder_exists" else WRITES.get(name)
        if name in ("moved", "copied"):
            out.reads[posixpath.normpath(q["from"])] = None
        elif name in WRITES:
            out.reads[posixpath.normpath(q.get("source", q["path"]))] = READS[name]
        if name == "moved":
            out.gone.add(posixpath.normpath(q["from"]))
    return out


def _over(folder: str, path: str) -> bool:
    return path == folder or path.startswith(folder + "/")


def _clash(effects: list[_Effects]) -> str:
    """Why these components do not go together in any order, '' when they do."""
    found = set()
    for a, b in itertools.permutations(effects, 2):
        folders = [f for f, form in a.makes.items() if form == "folder"]
        theirs = {*b.needs, *b.reads, *b.gone}
        if set(a.makes) & set(b.makes) or any(_over(g, x) for g in a.gone for x in {*b.makes, *theirs}) \
                or any(_over(f, x) for f in folders for x in theirs):
            found.add("conflict")
        for path in set(a.makes) & set(b.reads):
            wrong = None not in (a.makes[path], b.reads[path]) and a.makes[path] != b.reads[path]
            found.add("incompatible" if wrong or set(b.makes) & set(a.reads) else "input_changed")
        if any(None not in (a.reads[p], b.reads[p]) and a.reads[p] != b.reads[p] for p in set(a.reads) & set(b.reads)):
            found.add("incompatible")
    return next((w for w in ("conflict", "incompatible", "input_changed") if w in found), "")


def _ordered(parts, effects):
    """The parts in the first order, the goal's own first, in which a folder is made before what goes into it."""
    def after(a, b) -> bool:
        return any(form == "folder" and any(p != f and _over(f, p) for p in effects[b].makes)
                   for f, form in effects[a].makes.items())
    return next((order for order in itertools.permutations(range(len(parts)))
                 if not any(after(late, early) for early, late in itertools.combinations(order, 2))), None)


def _missing(effects, files: dict) -> bool:
    """Whether a place lacks a path a component needs, or the folder one would write in."""
    folders = {"", *(f for f, kind in files.items() if kind == "dir"),
               *(f for e in effects for f, form in e.makes.items() if form == "folder")}
    return any(not {*e.needs, *e.reads} <= set(files) or any(posixpath.dirname(p) not in folders for p in e.makes)
               for e in effects)


def _whole(db, parts, percept):
    effects = [_effects(row["body"], bound) for row, bound in parts]
    word = _clash(effects)
    if word:
        return Refusal(word)
    order = _ordered(parts, effects)
    if order is None:
        return Refusal("incompatible")
    if percept is not None and _missing(effects, (percept.facts or {}).get("files") or {}):
        return Refusal("unmet_pre")
    try:
        body = check_body2(_expanded([parts[n] for n in order]))
    except ValidationError:                                     # (more steps than a composite may have)
        return Refusal("no_cover")
    gained = privilege_gained(db, body)
    return Refusal("privilege", gained) if gained else body


# ---- the flat body ---------------------------------------------------------------------------------------------------

def _renamed(value, inputs: dict):
    """A template with a component's parameters under the composite's names."""
    if isinstance(value, str):
        return pr.PLACEHOLDER.sub(lambda m: "{" + inputs[m.group(1)] + "}", value)
    if isinstance(value, dict):
        return {k: _renamed(v, inputs) for k, v in value.items()}
    return [_renamed(v, inputs) for v in value] if isinstance(value, list) else value


def _steps(body: dict, inputs: dict, offset: int) -> list[dict]:
    return [dict(step, i=step["i"] + offset, target=_renamed(step["target"], inputs), expect=_renamed(step["expect"], inputs),
                 value={"derived": _renamed(step["value"]["derived"], inputs)}
                 if step["value"] and "derived" in step["value"] else step["value"]) for step in body["steps"]]


def _expanded(parts) -> dict:
    """The body of these (row, bindings), in this order. Equal paths of two components become one parameter; words never do.
    What a component needs is never something another makes (`_clash`), so `pre` is the union. The sources are every lesson
    of every component, held-back ones too: with any of them forgotten the composite goes as its component does."""
    verbs, steps, pre, post, params, uses, sources = [], [], [], [], [], [], []
    paths, folders = {}, {}
    for row, bound in parts:
        body, inputs = row["body"], {}
        for p in body["params"]:
            value, at = bound[p["name"]], [len(verbs) + p["i"], p["key"]]
            if p["type"] == "path" and value in paths:
                inputs[p["name"]] = paths[value]["name"]
                paths[value]["also"].append(at)
                continue
            inside = max((f for f in folders if value.startswith(f + "/")), key=len, default=None)
            params.append({"name": f"p{len(params) + 1}", "type": p["type"], "i": at[0], "key": at[1], "also": [],
                           "under": folders[inside] if p["type"] == "path" and inside is not None else None})
            inputs[p["name"]] = params[-1]["name"]
            if p["type"] == "path":
                paths[value] = params[-1]
        folders |= {bound[p["name"]]: inputs[p["name"]] for p in body["params"]
                    if {"p": "folder_exists", "path": "{" + p["name"] + "}"} in body["post"]}
        uses.append({"skill": row["id"], "lineage": row["lineage"], "version": row["version"], "digest": row["body_digest"],
                     "inputs": inputs, **{key: [len(flat), len(flat) + len(body[key]) - 1] for key, flat in (
                         ("verbs", verbs), ("steps", steps), ("post", post))}})
        steps += _steps(body, inputs, len(verbs))
        verbs += body["verbs"]
        post += _renamed(body["post"], inputs)
        pre += [q for q in _renamed(body["pre"], inputs) if q not in pre]
        sources += [e for e in (*body["sources"], *body["held"]) if e not in sources]
    first = parts[0][0]
    return {"schema": SCHEMA, "environment": first["environment"], "env_class": first["env_class"],
            "intent_class": intent.intent_class(first["environment"], verbs,
                                                [(s["target"] or {}).get("role") or "none" for s in steps]),
            "verbs": verbs, "params": params, "pre": pre, "steps": steps, "post": post,
            "recovery": {"on_fail": "escalate"}, "uses": uses, "sources": sources, "held": []}


def check_body2(body) -> dict:
    """`body` when it has the shape of the module docstring, else ValidationError."""
    params = body.get("params")
    if not isinstance(params, list) or any(not isinstance(p, dict) or set(p) != {"name", "type", "i", "key", "also", "under"}
                                           for p in params):
        raise ValidationError("a composite's parameter is {name, type, i, key, also, under}")
    skills.check_body(dict(body, schema=skills.SCHEMA, uses=[], params=[
        {k: p[k] for k in ("name", "type", "i", "key")} for p in params]))
    if body["environment"] not in skills.GOAL_PLACES or body["held"] or len(body["steps"]) > MAX_STEPS \
            or not 2 <= len(body["post"]) <= MAX_POST:
        raise ValidationError(f"a composite acts in files, in at most {MAX_STEPS} steps with 2 to {MAX_POST} checks")
    places, before = {(p["i"], p["key"]) for p in params}, {}
    for p in params:
        if p["under"] is not None and (before.get(p["under"]) != "path" or p["type"] != "path"):
            raise ValidationError("a path lies under an earlier path")
        before[p["name"]] = p["type"]
        if not isinstance(p["also"], list):
            raise ValidationError("the other places of a parameter are a list")
        for at in p["also"]:
            if not isinstance(at, list) or len(at) != 2 or type(at[0]) is not int or not 0 <= at[0] < len(body["verbs"]) \
                    or not isinstance(at[1], str) or not at[1] or tuple(at) in places:
                raise ValidationError("each place of the plan holds one parameter")
            places.add(tuple(at))
    uses = body["uses"]
    if not isinstance(uses, list) or not 2 <= len(uses) <= MAX_COMPONENTS:
        raise ValidationError(f"a composite uses 2 to {MAX_COMPONENTS} skills")
    ends, filled = {"verbs": 0, "steps": 0, "post": 0}, set()
    for pin in uses:
        if not isinstance(pin, dict) or set(pin) != _USE_KEYS or type(pin["version"]) is not int \
                or not isinstance(pin["digest"], str) or not _DIGEST.fullmatch(pin["digest"]) \
                or not isinstance(pin["lineage"], str) or not _LINEAGE.fullmatch(pin["lineage"]):
            raise ValidationError("a composite pins each component by its row and the digest of its body")
        record.check_id(pin["skill"], "skill", "a component")
        for key, at in ends.items():
            slot = pin[key]
            if not isinstance(slot, list) or len(slot) != 2 or any(type(n) is not int for n in slot) or slot[0] != at \
                    or slot[1] < at:
                raise ValidationError("the components' parts follow one another")
            ends[key] = slot[1] + 1
        if not isinstance(pin["inputs"], dict) or not all(isinstance(v, str) for v in pin["inputs"].values()) \
                or not set(pin["inputs"].values()) <= set(before):
            raise ValidationError("a component's parameters are the composite's")
        filled |= set(pin["inputs"].values())
        low, high = pin["verbs"]
        if any(not low <= s["i"] <= high for s in body["steps"][pin["steps"][0]:pin["steps"][1] + 1]):
            raise ValidationError("a component's steps carry its own intentions")
    if filled != set(before) or any(end != len(body[key]) for key, end in ends.items()):
        raise ValidationError("a composite is its components and nothing else")
    return body


def lineage_of2(body: dict) -> str:
    """Another set of components is another lineage, and none is an atomic skill's (spec 6.3)."""
    return hashlib.sha256((body["environment"] + body["intent_class"] + body["env_class"] + "|uses:" + ",".join(
        sorted(pin["lineage"] for pin in body["uses"]))).encode("utf-8")).hexdigest()[:16]


# ---- what a composite rests on ---------------------------------------------------------------------------------------

def pinned(db, pin: dict) -> dict | None:
    """The row of a pinned component: a version of its lineage with that very body (L20), the one in use before another;
    None when none is held."""
    rows = [r for r in record.skills(db, lineage=pin.get("lineage") or "") if r["body"] is not None
            and r["body_digest"] == pin.get("digest")]
    rank = {"active": 0, "superseded": 1}
    return min(rows, key=lambda r: (rank.get(r["state"], 2), -r["version"]), default=None)


def standing(db, body: dict, states=("active", "superseded")) -> str:
    """'' while every component stands: `undone` (the owner took one back), `unresolved` (no version has the pinned body),
    `component_inactive` (it is in none of `states`: one that failed, was set aside or retired)."""
    from ..instance import learning_gate as gate
    rows = [pinned(db, pin) for pin in body.get("uses") or ()]
    if any(r is not None and gate.undone(db, gate.skill_change(db, r)) and not gate.spared(db, r) for r in rows):
        return "undone"
    return "unresolved" if None in rows else "" if all(r["state"] in states for r in rows) else "component_inactive"


def lost(db, pin: dict) -> str:
    """Why a composite in use may not stay so for this part, '' while it may: `undone` (the owner took it back), `left` (no
    version of it is in use, or none in use or replaced has the pinned body)."""
    from ..instance import learning_gate as gate
    row = pinned(db, pin)
    if row is not None and gate.undone(db, gate.skill_change(db, row)) and not gate.spared(db, row):
        return "undone"
    stays = row is not None and row["state"] in ("active", "superseded")
    return "" if stays and record.skills(db, lineage=pin["lineage"], state="active") else "left"


def _strings(value, key=None) -> set:
    if isinstance(value, dict):
        return set().union(*(_strings(v, k) for k, v in value.items() if k not in ("p", "role")))
    if isinstance(value, list):
        return set().union(*(_strings(v) for v in value))
    return {value} if isinstance(value, str) else set()


def privilege_gained(db, body: dict) -> str:
    """What the whole could do that no component could alone, '' for nothing: `malformed`, `unresolved` (it cannot be read,
    or a pin has no row), `place` (a component of another place), `not_home`, `feeds` (a value shared that is not a path, or
    by a step that is no plain file operation), `operation`, `value` (a secret, key or derived value), `literal` (a fixed
    path or text), `effect` (a check beyond the components'), `precondition` (one of theirs left out), `step` (any other
    difference from the pinned steps)."""
    try:
        check_body2(body)
    except (ValidationError, pr.PredicateError, KeyError, TypeError, AttributeError):
        return "malformed"
    rows = [pinned(db, pin) for pin in body["uses"]]
    if None in rows:
        return "unresolved"
    used = {}
    for pin, row in zip(body["uses"], rows):
        part = row["body"]
        if part["schema"] != skills.SCHEMA or set(pin["inputs"]) != {p["name"] for p in part["params"]} \
                or any(pin[key][1] - pin[key][0] + 1 != len(part[key]) for key in ("verbs", "steps", "post")):
            return "malformed"
        if (row["environment"], row["env_class"]) != (body["environment"], body["env_class"]):
            return "place"
        if not skills.home_only(db, row):
            return "not_home"
        for p in part["params"]:
            used.setdefault(pin["inputs"][p["name"]], []).append(
                (p["type"], all(s["op"] in _PATH_OPS for s in part["steps"])))
    types = {p["name"]: p["type"] for p in body["params"]}
    if any(kind != types[name] or len(slots) > 1 and (kind != "path" or not plain)
           for name, slots in used.items() for kind, plain in slots):
        return "feeds"
    pre = []
    for pin, row in zip(body["uses"], rows):
        part, inputs = row["body"], pin["inputs"]
        slices = {key: body[key][pin[key][0]:pin[key][1] + 1] for key in ("verbs", "steps", "post")}
        pre += _renamed(part["pre"], inputs)
        for step, own in zip(slices["steps"], _steps(part, inputs, pin["verbs"][0])):
            if any(step[k] != own[k] for k in ("verb", "how", "level", "op")):
                return "operation"
            if step["value"] != own["value"]:
                return "value"
            if not _strings([step["target"], step["expect"]]) <= _strings([own["target"], own["expect"]]):
                return "literal"
            if step != own:
                return "step"
        post = _renamed(part["post"], inputs)
        if any("{" not in s for s in _strings(slices["post"]) - _strings(post)):
            return "literal"
        if slices["post"] != post or slices["verbs"] != part["verbs"]:
            return "effect"
    return "" if {skills.canonical(q) for q in pre} == {skills.canonical(q) for q in body["pre"]} else "precondition"


def unsupported(db, row: dict, cfg) -> str | None:
    """Why the gate does not put this composite in use, beyond what it asks of any skill (spec 6.5), as "word: sentence"."""
    from . import trials
    body, skill_id = row["body"], row["id"]
    word = standing(db, body, ("active",)) or ("component_inactive" if skills._part_taken(db, row) else "")
    if word:
        return f"{word}: a skill that {skill_id} is built from is not in use as it was"
    for pin in body["uses"]:
        part = pinned(db, pin)
        marks = record.skill_sources(db, part["id"])
        lessons = db.execute(f"SELECT count(*) FROM nervous_episodes WHERE id IN ({','.join('?' * len(marks))}) AND "
                             "outcome='verified' AND channel=? AND device='home'", (*marks, skills.SOURCE_CHANNEL)).fetchone()[0]
        if lessons < skills.MIN_SOURCES or skills._unsupported(db, part, cfg) is not None:
            return f"component_unsupported: a skill that {skill_id} is built from has not the support it needs itself"
    ran = [t for t in record.trials(db, skill_id) if t["kind"] == "sandbox"]
    good = [t["detail"] for t in ran if t["passed"]]
    if any(d.get("components") != len(body["uses"]) or d.get("collateral") != 0 or d.get("reached") != len(body["steps"])
           for d in good) or len(ran) - len(good) > trials.MAX_FAILURES \
            or trials.wilson_lower(len(good), len(ran)) < cfg.promotion_floor:
        return f"incomplete_run: the recorded trials of the whole of {skill_id} are not enough"
    contract = skills.contract_of(row)
    if any(r["id"] != skill_id and r["lineage"] != row["lineage"] and skills.contract_of(r) == contract
           for r in record.skills(db, state="active", env_class=row["env_class"])):
        return f"duplicate: a skill in use already does what {skill_id} does"
    return None


# ---- the trials of the whole -----------------------------------------------------------------------------------------

def bases(db, body: dict) -> list[dict]:
    """The starting places of a composite's sandbox trials (spec 6.4), each {plan, params, files}: a base of every
    component put in one listing, of the first MAX_BASES ways to choose them those in which no names clash; and before them the
    verified requests for the whole among its sources (learn.combine), as they stand. One put together also has `episode`:
    the first component's lesson in it, and `lessons`: every component's."""
    from . import trials
    rows = [pinned(db, pin) for pin in body["uses"]]
    held = [trials._bases(db, r["body"]) if r is not None else [] for r in rows]
    if not all(held):
        return []
    lessons = {e for r in rows for e in record.skill_sources(db, r["id"])}
    whole = [b for b in trials._bases(db, {"held": [], "sources": [e for e in body["sources"] if e not in lessons]})
             if [it["verb"] for it in b["plan"]["intentions"]] == body["verbs"]
             and skills.bindings(body, b["plan"]) is not None]
    most = max(map(len, held))
    ways = dict.fromkeys(tuple((n + k * shift) % len(h) for k, h in enumerate(held))
                         for shift in range(most) for n in range(most))
    found = [_united(body, rows, [h[n] for h, n in zip(held, way)]) for way in itertools.islice(ways, MAX_BASES)]
    return whole + [f for f in found if f is not None]


def _united(body: dict, rows, chosen) -> dict | None:
    """One place and plan for all the components, or None when names clash. A shared path is the first component's, and one
    that lies under a folder made on the way is put there."""
    params, values, files, intentions, once, effects = {p["name"]: p for p in body["params"]}, {}, {}, [], [], []
    for pin, row, base in zip(body["uses"], rows, chosen):
        renames, bound = {}, {}
        for p in row["body"]["params"]:
            name, value = pin["inputs"][p["name"]], base["params"][(p["i"], p["key"])]
            if name not in values:
                new = value
                if params[name]["under"]:
                    new = posixpath.join(values[params[name]["under"]], posixpath.basename(value))
                if p["type"] == "path" and new in {v for n, v in values.items() if params[n]["type"] == "path"}:
                    return None
                values[name] = new
            bound[p["name"]] = values[name]
            if p["type"] == "path":
                renames[value] = values[name]
        for rel, kind in base["files"].items():
            files.setdefault(renames.get(rel, rel), kind)
        for it in base["plan"]["intentions"]:
            intentions.append(dict(copy.deepcopy(it), object=renames.get(it.get("object"), it.get("object")), parameters={
                k: renames.get(v, v) if isinstance(v, str) else v for k, v in (it.get("parameters") or {}).items()}))
        once += [base["plan"]["once"]] if base["plan"].get("once") else []
        effects.append(_effects(row["body"], bound))
    if _missing(effects, files) or any(set(e.makes) - e.needs - set(e.reads) & set(files) for e in effects):
        return None
    plan = {"intentions": intentions, "goal": skills.bind_all(body["post"], values), "once": " ".join(once)}
    return None if skills.bindings(body, plan) is None else {
        "plan": plan, "params": skills.params_of(plan), "files": files, "episode": chosen[0]["id"],
        "lessons": [base["id"] for base in chosen]}


def contents(body: dict, plan: dict, files: dict, seed: str) -> dict:
    """path -> the generated text of each file a content step of the body reads, in the form it reads and with the words of
    every step that reads it."""
    from . import trials
    wanted, out = {}, {}
    for q in skills.bind_all(trials._content_post(body), skills.bindings(body, plan) or {}):
        words = tuple(q[a] for a in vocab.DERIVED_CONTENT_ARGS.get(q["p"], ()))
        wanted.setdefault(q.get("source", q["path"]), []).append((q["p"], words))
    for path, readers in wanted.items():
        rng = random.Random(int(hashlib.sha256(f"{seed}:{path}:content".encode("utf-8")).hexdigest()[:16], 16))
        first, *others = sorted(readers, key=lambda r: not r[1])
        lines = trials._generated(*first, rng).splitlines()
        for transform, words in others:
            if transform == "column_of" and words[0] not in lines[0].split(","):
                lines = [f"{line},{words[0] if n == 0 else rng.randrange(1000)}" for n, line in enumerate(lines)]
            elif transform == "counted":
                lines.append(f"{rng.randrange(100)} {words[0]}")
        if path in files:
            out[path] = "\n".join(lines) + "\n"
    return out


def parts(body: dict, post: list) -> list[tuple]:
    """(first step, last step, bound checks) of each component, steps counted from 1; [] for an atomic body."""
    return [(pin["steps"][0] + 1, pin["steps"][1] + 1, post[pin["post"][0]:pin["post"][1] + 1])
            for pin in body.get("uses") or ()]


def replay(db, body: dict, episode_id: str) -> tuple:
    """A lesson of a component is replayed against the component; the first of a composite's sources is always one."""
    from . import trials
    for row in (pinned(db, pin) for pin in body["uses"]):
        if row is not None and episode_id in record.skill_sources(db, row["id"]):
            return trials.replay(db, row["body"], episode_id)
    return False, None, {"usable": 0}


# ---- a request -------------------------------------------------------------------------------------------------------

class Whole(NamedTuple):
    row: dict                           # the composite, in use
    bound: dict
    intentions: list                    # the components' own calls, told for this request's values


def fitting(db, environment: str, percept, plan: dict, *, veto=None, off=frozenset(),
            cfg=None) -> tuple[Whole | None, list[tuple[str, str]]]:
    """(the Whole for a typed task's `goal` and `objective`, or None; [(id, word of skills.QUIET)] of each composite in use
    that the gate allows, that the goal fits, and that a rule held back). `off`: instance/ablation.py's words."""
    said, fits, held = " ".join((plan.get("objective") or "").split()), [], []
    try:
        goal = [pr.parse(g, literal=True) for g in plan.get("goal") or ()]
    except (pr.PredicateError, TypeError):
        return None, []
    if environment not in skills.GOAL_PLACES or not 2 <= len(goal) <= MAX_POST or "composites" in off:
        return None, []
    for row in record.skills(db, state="active", environment=environment, env_class=percept.env_class):
        body = row["body"]
        if body is None or not body["uses"]:
            continue
        ways = skills.goal_bindings(body, goal)
        if not ways or skills._unsupported(db, row, cfg) is not None or veto is not None and veto(row):
            continue
        rows = [pinned(db, pin) for pin in body["uses"]]
        told = [skills.told(db, r["body"]) for r in rows]
        found = [_fits(row, rows, told, bound, goal, said, environment, percept, veto) for bound in ways]
        fits += [out for out in found if isinstance(out, Whole)]
        words = [out for out in found if isinstance(out, str)]
        if words and len(words) == len([out for out in found if out is not None]):
            held.append((row["id"], max(words, key=skills.QUIET.index)))
    if len(fits) > 1:
        return None, held + [(i, "ambiguous") for i in dict.fromkeys(w.row["id"] for w in fits)]
    return fits[0] if fits else None, held


def _fits(row, rows, told, bound, goal, said, environment, percept, veto) -> Whole | str | None:
    """The Whole a composite is with these values, the word of skills.QUIET that holds it back, or None when it does not
    fit this goal and place so."""
    pairs = [(part, {name: bound[whole] for name, whole in pin["inputs"].items()})
             for pin, part in zip(row["body"]["uses"], rows)]
    checks = [goal.index(q) for part, own in pairs for q in skills.bind_all(part["body"]["post"], own)]
    effects, flat = [_effects(r["body"], b) for r, b in pairs], _expanded(pairs)
    # with these values, too: every check done once, by one component; the procedure that was tried (which names are one
    # name, and which lie in a folder made on the way); an order that works; and a place that has what each needs
    if sorted(checks) != list(range(len(goal))) or any(flat[k] != row["body"][k] for k in (
            "verbs", "params", "pre", "steps", "post")) or _clash(effects) \
            or _ordered(pairs, effects) != tuple(range(len(pairs))) \
            or _missing(effects, (percept.facts or {}).get("files") or {}):
        return None
    for (part, own), sources in zip(pairs, told):
        mine = skills.bind_all(part["body"]["post"], own)
        if not skills._applies(part, part["body"], environment, percept, {"goal": mine}, own, veto) \
                or not skills._of_kind(part["body"], sources, mine, own) \
                or all(q["p"] not in pr.RELATIONS and verify.evaluate(q, None, percept) == "pass" for q in mine):
            return None                                         # (the last: nothing is left for it to do)
    cuts = sorted((n, n + len(join)) for join in JOINS for n in range(len(said)) if said.startswith(join, n))
    clauses = next(_clauses(said, cuts, [lambda clause, p=part, s=sources, own=own: skills._worded(p["body"], s, clause, own)
                                         for (part, own), sources in zip(pairs, told)]), None) if len(cuts) <= MAX_CUTS else None
    if clauses is None or verify.uncovered(said, goal, place_compared=True):
        return "words"
    if not all(skills._shaped(part["body"], sources, own, percept) for (part, own), sources in zip(pairs, told)):
        return "shape"
    intentions = []
    for n, ((part, own), sources) in enumerate(zip(pairs, told)):
        plan = skills.plan_said(sources, part["body"], own, clauses[n])
        if plan is None or not all(text in said for text in _fixed(part["body"], plan, own)):
            return "unbound"
        intentions += plan["intentions"]
    return Whole(row, bound, intentions)


def _clauses(said: str, cuts, worded, at: int = 0, done=()):
    """Every way the request is one clause for each component ({its number: the clause}), in any order, with a join of
    JOINS between two and nothing left over."""
    for end, after in [*(c for c in cuts if c[0] > at), (len(said), None)]:
        for n in (n for n in range(len(worded)) if n not in done and worded[n](said[at:end])):
            if after is None:
                yield from [{n: said[at:end]}] if len(done) == len(worded) - 1 else ()
            else:
                yield from ({n: said[at:end], **rest} for rest in _clauses(said, cuts, worded, after, (*done, n)))


def _fixed(body: dict, plan: dict, bound: dict) -> set:
    """The names and texts a component would bring along from where it was learned: what its checks and targets say beside
    their parameters, and each value of its calls that is none of the request's. A request that does not say them all
    itself is not for it."""
    kept = [body["pre"], body["post"], *([s["target"], s["expect"]] for s in body["steps"])]
    said = {piece.strip("/") for text in _strings(kept) for piece in pr.PLACEHOLDER.sub("\0", text).split("\0")}
    said |= {str(v) for it in plan["intentions"] for v in it["parameters"].values()} - set(bound.values())
    return said - {""}


def still(db, row: dict) -> bool:
    """Whether a running skill and every component is still in use as it was (or still waits, one on trial in use): the owner
    may take one back while it runs."""
    began, row = row["state"], record.skill(db, row["id"])
    return row is not None and row["state"] in ("active", began) and standing(db, row["body"], ("active",)) == "" \
        and not skills._unfit(db, row)


__all__ = ["JOINS", "MAX_COMPONENTS", "MAX_POST", "MAX_STEPS", "Refusal", "SCHEMA", "WORDS", "Whole", "bases", "check_body2",
           "compose", "contents", "fitting", "lineage_of2", "lost", "parts", "pinned", "privilege_gained", "replay",
           "standing", "still", "unsupported"]
