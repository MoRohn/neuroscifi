"""The schema-naive stand-in for the answer model (v1 lane N-0; spec-v1 N8 and N-a, section 5 item 7): a MEASUREMENT
instrument for the nervous loop's act contract, frozen before any repair of it. Selected by the harness's
`--standin naive` (run.py); the default stand-in (standin.py) is unchanged and stays the default.

STAND-IN FIGURES MEASURE THE MACHINERY, NOT THE AGENT'S INTELLIGENCE. A run with this mode shows what the loop does
with a model that fills tool arguments only from what the loop shows it; it is not the live model and no claim about
the live model may cite it (records carry NAIVE_LABEL).

ITS BEHAVIOUR, IN WORDS (docs/nervous/ARCHITECTURE.md section 12 says the same):
1. It plans as the default stand-in does (the same objective patterns), except that a service request's plan carries
   the request's own words as parameters, named the way a plan names them: `record` (the title), `value`, `text`
   (an appended sentence), the list word said in the request or else `to` (a destination), and each said field's first
   word (a new record's fields), as the live model's plans did.
2. It chooses each act's intention, how and handle as the default stand-in does, from the plan and the percepts; for a
   service change it calls the change tool directly (update_, move_, delete_ or add_ by name), with no read first.
3. The ARGUMENTS of an act (a service tool's arguments; the `value` of a files act) come only from the percepts the
   loop showed and the text of the last refusal. If a percept states a tool's parameter names (a JSON Schema with
   `properties` or `required`, or a signature `tool(a, b)`), it fills those names; otherwise it copies the plan's
   parameter names with their values (an on/off change adds the plan object's field word with true or false, which a
   plan parameter cannot hold).
4. When its last act was refused, or ran and got the place's own error back (the server's sentence in the answer's
   percept): if that text names missing or unexpected properties (or "$...: requires X"), a wrong type or a closed
   list of allowed values, it corrects exactly those and sends again; if it says nothing specific, it looks again
   (`observe`) and then sends the identical call again.
5. A target the request names (a file, or a record's title) that no percept lists is replaced by the most similar
   listed name of the same kind (difflib's ratio; no lower limit; for a record, only the listed records' titles:
   `listed_titles`), unless a percept, refusal or error text says that this target is absent ("not found", "there is
   no", ... in a text that names it): then it acts no more and finishes.
6. It reads only the `messages` it is sent: never the tools offered with them (the act tool's own description), a
   world, its true state, a checker, a reference plan, a fixture or the tool schemas the server holds. `guard()` of the
   default stand-in trips on world truth, checkers and plans while it answers; the module imports nothing of the
   evaluator but standin.py.
7. Token use per call is the product gateway's own estimate of what is sent (`inference.gateway.estimate_messages` of
   the messages, plus the tools offered), so the prompt grows with the messages the loop actually sends and the task's
   token budget can run out as it did with the live model.
8. Comparisons with it are judged by checker passes, steps performed and false verification (and the runner's
   "verified" where the checker failed), not by how many tasks ran out of tokens: it never gives up, so a task it
   cannot do always runs to the budget.
Inherited and latent: the default stand-in's `refuse_all` (a request to delete a whole list for good) hard-codes the
argument names `status` (the list tool) and `name` (the delete tool); no development task reaches it, because the loop
refuses such a request before any act.
`stats` adds its own account to the default's: which acts were named from a percept or from the plan, corrections,
identical repeats, looks again, closest-name replacements and absent targets.
"""
from __future__ import annotations

import copy
import difflib
import json
import re

from ...inference.gateway import estimate_messages, estimate_tokens
from . import standin as base

MODE = "naive"
NAIVE_LABEL = (base.STANDIN_LABEL + "; schema-naive mode: tool arguments only from what the loop showed "
               "(spec-v1 N-a)")
TOKENS_ARE = "estimated as the product gateway does: inference.gateway.estimate_messages plus the tools offered"
NAMING = ("name", "title", "record", "item", "label")            # a property that names the record acted on
OBJECT_NAMES = ("fields", "values", "changes", "data", "attributes", "properties", "updates")
ABSENT = re.compile(r"\b(?:not found|no such|does not exist|doesn't exist|is absent|is not there|not listed|"
                    r"there is no|nothing (?:named|called))\b", re.IGNORECASE)
_KIND_WORD = r"(?:(?:required\s+)?(?:property|field|argument|parameter)\s+)?"
_MISSING = re.compile(r"(\$[\w.\[\]]*)?\s*:?\s*missing\s+" + _KIND_WORD + r"['\"`]?(\w+)", re.IGNORECASE)
_REQUIRES = re.compile(r"(\$[\w.\[\]]*)\s*:?\s*requires?\s+" + _KIND_WORD + r"['\"`]?(\w+)",
                       re.IGNORECASE)                # "requires X" names a property only after a `$` path
_UNEXPECTED = re.compile(r"(\$[\w.\[\]]*)?\s*:?\s*(?:unexpected|unknown|extra|not allowed)\s+" + _KIND_WORD
                         + r"['\"`]?(\w+)", re.IGNORECASE)
_TYPE = re.compile(r"(\$[\w.\[\]]*)\s*:\s*expected\s+(object|string|integer|number|boolean|array)", re.IGNORECASE)
_ENUM = re.compile(r"(\$[\w.\[\]]*)\s*:\s*must be one of\s*\[([^\]]*)\]", re.IGNORECASE)
_QUOTED = re.compile(r"'([^']*)'|\"([^\"]*)\"")
_CHANGE_TOOL = {"set_field": "update_", "toggle": "update_", "append": "update_", "move": "move_",
                "remove": "delete_", "create": "add_"}


# ---- what the loop showed --------------------------------------------------------------------------------------------

def calls(messages) -> list:
    """Every tool call this stand-in sent (act, observe, finish), in order, with the answer each got."""
    answers = {m.get("tool_call_id"): base._json(m.get("content")) for m in messages if m.get("role") == "tool"}
    out = []
    for m in messages:
        if m.get("role") != "assistant":
            continue
        for call in m.get("tool_calls") or ():
            fn = call.get("function") or {}
            out.append({"name": fn.get("name"), "arguments": base._json(fn.get("arguments")) or {},
                        "answer": answers.get(call.get("id"))})
    return out


def refused(call: dict) -> bool:
    return isinstance(call.get("answer"), dict) and call["answer"].get("status") == "refused"


def server_error(call: dict) -> bool:
    """An act that ran and got the place's own error back (an MCP result with isError, a file not found): not done."""
    answer = call.get("answer")
    return isinstance(answer, dict) and answer.get("status") == "executed" \
        and isinstance(answer.get("result"), dict) and answer["result"].get("result") == "error"


def failed(call: dict) -> bool:
    return refused(call) or server_error(call)


def refusal_pieces(call: dict) -> list:
    """The words of a refused or failed call's answer, piece by piece: its reason and error and, for the place's own
    error, each text the answer's percept shows (where the server's sentence is); nothing else."""
    answer = call.get("answer") or {}
    words = [str(answer[k]) for k in ("reason", "error") if answer.get(k)]
    if server_error(call):
        words.append(str(answer["result"].get("error") or ""))
        percept = (answer.get("verification") or {}).get("percept") or {}
        words += [b["text"] for b in percept.get("text") or () if isinstance(b.get("text"), str)]
    return [w for w in words if w]


def refusal_text(call: dict) -> str:
    return " ".join(refusal_pieces(call))


def plan_shown(messages) -> dict:
    """The plan as the step prompt shows it: {intention index: {"object", "parameters"}}."""
    body = base.prompt_of(messages)
    return {it.get("i"): {"object": it.get("object") or "", "parameters": dict(it.get("parameters") or {})}
            for it in body.get("intentions") or () if isinstance(it, dict)}


def percept_strings(seen) -> list:
    """Every string a percept holds (entity names and values, facts, text blocks), for the contract and absence
    readers."""
    out = []

    def walk(x):
        if isinstance(x, str):
            out.append(x)
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for p in seen:
        walk(p)
    return out


def listed_records(seen) -> list:
    """The whole records ({...} with more than one key) in any text a percept showed, in the order first shown; a
    record shown again (the same `id`, or the same text when it has none) counts once, its newest copy kept."""
    out: dict = {}
    for p in seen:
        for block in p.get("text") or ():
            for found in re.finditer(r"\{[^{}]*\}", block.get("text") or ""):
                body = base._json(found.group(0))
                if isinstance(body, dict) and len(body) > 1:
                    key = body.get("id") if isinstance(body.get("id"), str) else json.dumps(body, sort_keys=True)
                    out[key] = body
    return list(out.values())


def absent_said(text: str, name: str | None = None) -> bool:
    """A refusal's text saying something is absent; with `name`, a percept text saying so of that name."""
    if not text or ABSENT.search(text) is None:
        return False
    return name is None or name.casefold() in text.casefold()


def target_name(pattern: str | None, f: dict) -> str | None:
    """The target the request names, as it says it: a record's title, or a file or folder."""
    if not f:
        return None
    if f.get("title"):
        return f["title"].strip()
    return f.get("src") or f.get("path") or f.get("folder")


def listed_titles(records: list, title: str) -> set:
    """The titles of the listed records: the values of the one field that holds titles, judged from the listing
    alone: a text on every record, different on each, not a sentence (no closing . ! ?), not the id; of those fields
    the one whose best value is most like the requested title (ties: the first in the record's own order). No such
    field: no titles (the title is then used as said)."""
    if not records:
        return set()
    best, score = None, -1.0
    for key in records[0]:
        values = [r.get(key) for r in records]
        if key == "id" or not all(isinstance(v, str) and v.strip() and re.search(r"[^\W\d_]", v) for v in values) \
                or len(set(values)) != len(values) or any(v.rstrip()[-1:] in ".!?" for v in values):
            continue
        near = max(difflib.SequenceMatcher(None, title.casefold(), v.casefold()).ratio() for v in values)
        if near > score:
            best, score = key, near
    return set() if best is None else {r[best] for r in records}


def closest(name: str, candidates) -> str | None:
    """The candidate equal to `name` (case aside), else the most similar one (ties: the first in sorted order), else
    None when there is no candidate."""
    pool = sorted({c for c in candidates if isinstance(c, str) and c})
    for c in pool:
        if c.casefold() == name.casefold():
            return c
    best, score = None, -1.0
    for c in pool:
        r = difflib.SequenceMatcher(None, name.casefold(), c.casefold()).ratio()
        if r > score:
            best, score = c, r
    return best


# ---- a tool's contract, as a percept states it -----------------------------------------------------------------------

def _contract_from_schema(d: dict) -> dict | None:
    props = d.get("properties")
    required = d.get("required")
    if isinstance(props, dict):
        names = list(props)
    elif isinstance(props, list) and all(isinstance(x, str) for x in props):
        names, props = list(props), {}
    elif isinstance(required, list) and required and all(isinstance(x, str) for x in required):
        names, props = list(required), {}
    else:
        return None
    req = [x for x in (required or ()) if isinstance(x, str)] if isinstance(required, list) else []
    out = {"names": req + [n for n in names if n not in req], "required": set(req), "types": {}, "enums": {},
           "nested": {}}
    for n, sub in (props or {}).items():
        if not isinstance(sub, dict):
            if isinstance(sub, str):
                out["types"][n] = sub.lower()
            continue
        if isinstance(sub.get("type"), str):
            out["types"][n] = sub["type"].lower()
        if isinstance(sub.get("enum"), list):
            out["enums"][n] = [x for x in sub["enum"] if isinstance(x, str)]
        if isinstance(sub.get("properties"), dict):
            out["nested"][n] = list(sub["properties"])
            out["types"].setdefault(n, "object")
    return out


def _schemas_in(x, tool: str, short: str, handle: str | None, near: bool = False):
    """Contracts (from JSON-Schema-like dicts) found in `x` that belong to the tool: under a key naming it, inside a
    dict that names it (a `name`/`tool` value or its handle), or in a text that names it."""
    if isinstance(x, str):
        body = base._json(x) if x.lstrip().startswith(("{", "[")) else None
        if body is not None:
            yield from _schemas_in(body, tool, short, handle, near or short in x)
        return
    if isinstance(x, list):
        for v in x:
            yield from _schemas_in(v, tool, short, handle, near)
        return
    if not isinstance(x, dict):
        return
    mine = near or any(isinstance(v, str) and (v in (tool, short) or (handle and v == handle)) for v in x.values())
    if mine:
        found = _contract_from_schema(x)
        if found is not None:
            yield found
            return
    for k, v in x.items():
        yield from _schemas_in(v, tool, short, handle, mine or k in (tool, short))


def stated_contract(seen, tool: str, handle: str | None = None) -> dict | None:
    """What the percepts shown so far state of the tool's parameters (the newest statement wins), or None."""
    short = tool.rsplit(".", 1)[-1]
    for p in reversed(seen):
        for found in _schemas_in(p, tool, short, handle):
            return found
        for text in percept_strings([p]):
            sig = re.search(rf"(?<![\w.]){re.escape(short)}\s*\(([^)]*)\)", text)
            if sig is None:
                continue
            names, required = [], set()
            for part in sig.group(1).split(","):
                m = re.match(r"\s*(\w+)(\??)\s*(?::\s*(\w+))?", part)
                if m is None:
                    continue
                names.append(m.group(1))
                if not m.group(2) and "optional" not in part.lower():
                    required.add(m.group(1))
            if names:
                types = {n: t.lower() for n, t in re.findall(r"(\w+)\??\s*:\s*(\w+)", sig.group(1))}
                return {"names": names, "required": required, "types": types, "enums": {}, "nested": {}}
    return None


# ---- what the request says, as values --------------------------------------------------------------------------------

def _list_word(objective: str, dest: str) -> str | None:
    found = re.search(rf"\b(?:into|in|to) the (\w+) {re.escape(dest)}\b", objective, flags=re.IGNORECASE) or \
        re.search(r"\bchange the (\w+) of\b", objective, flags=re.IGNORECASE)
    return found.group(1).lower() if found else None


def said_parameters(pattern: str | None, f: dict, objective: str) -> dict:
    """The plan parameters of a service request (point 1): the request's own words, named as a plan names them."""
    if pattern not in _CHANGE_TOOL:
        return {}
    out = {"record": f["title"].strip()}
    if pattern == "set_field":
        out["value"] = f["value"]
    elif pattern == "append":
        out["text"] = f["line"]
    elif pattern in ("move", "create"):
        if pattern == "create":
            for phrase, value in base._said_pairs(f["pairs"]):
                out.setdefault(phrase.split()[0].lower(), value)
        out[_list_word(objective, f["dest"]) or "to"] = f["dest"]
    return out


def naive_plan(pattern: str | None, f: dict, objective: str) -> dict:
    plan = base._plan(pattern, f, objective)
    params = said_parameters(pattern, f, objective)
    if params:
        plan["intentions"][0]["parameters"] = params
    return plan


def _field_key(say: str, sample: dict | None) -> str:
    """The record key a spoken field means: the listed record's key when one is listed (standin._key_for), else the
    phrase's words joined."""
    key = base._key_for(say, sample) if sample else None
    if key is not None:
        return key
    words = [w for w in re.findall(r"[a-z]+", say.lower()) if w not in ("of", "the", "flag")]
    return "_".join(words) or say


# ---- filling and correcting arguments --------------------------------------------------------------------------------

_MISS = object()


def _conform(value, kind: str | None, options=None):
    if options:
        if isinstance(value, str):
            for o in options:
                if o.casefold() == value.casefold():
                    return o
            near = difflib.get_close_matches(value, options, n=1, cutoff=0.0)
            return near[0] if near else value
        return value
    if kind == "boolean" and isinstance(value, str):
        return value.lower() in ("on", "enable", "true", "yes")
    if kind == "integer" and isinstance(value, str) and re.fullmatch(r"-?\d+", value.strip()):
        return int(value)
    if kind == "string" and not isinstance(value, (str, dict, list)):
        return json.dumps(value) if isinstance(value, bool) else str(value)
    return value


def _nest(changes: dict, nested: list | None) -> dict:
    """The changes with each key mapped to a stated nested property name when one fits."""
    if not nested:
        return dict(changes)
    names = {n: None for n in nested}
    out = {}
    for k, v in changes.items():
        out[(k if k in names else base._key_for(k.replace("_", " "), names)) or k] = v
    return out


class Said:
    """What the request says, as values the arguments are filled from: the plan's parameters (title replaced when a
    listed name stands in for it), the title, the field changes, the destination."""

    def __init__(self, params: dict, title, changes: dict, dest):
        self.params, self.title, self.changes, self.dest = params, title, changes, dest

    def plan_named(self, toggle_key=None, toggle_value=None) -> dict:
        out = dict(self.params)
        if "record" in out and self.title is not None:
            out["record"] = self.title
        if toggle_key is not None:
            out.setdefault(toggle_key, toggle_value)
        return out

    def one(self, name: str, contract: dict, freed: list, used: set):
        """The value for one stated property name, or _MISS (point 3's rules, in order)."""
        kind = contract["types"].get(name)
        if name in self.params:
            value = self.title if name == "record" and self.title is not None else self.params[name]
        elif name.lower() in NAMING and self.title is not None:
            value = self.title
        elif kind == "object" or name.lower() in OBJECT_NAMES:
            value = _nest(self.changes, contract["nested"].get(name)) if self.changes else _MISS
        elif name in self.changes:
            value = self.changes[name]
        elif name in contract["required"] and freed:
            value = freed.pop(0)
        elif name in contract["required"] and self.dest is not None and "dest" not in used:
            used.add("dest")
            value = self.dest
        elif name in contract["required"]:
            left = [v for k, v in self.changes.items() if k not in used]
            value = left[0] if left else _MISS
        else:
            value = _MISS
        if value is _MISS:
            return _MISS
        return _conform(value, kind, contract["enums"].get(name))

    def fill(self, contract: dict) -> dict:
        out, used = {}, set()
        for name in contract["names"]:
            value = self.one(name, contract, [], used)
            if value is not _MISS:
                out[name] = value
        return out


def _at(root: dict, path: str | None):
    """The dict a refusal's path names inside `root` (`$`, `$.fields`, ...), or None."""
    node = root
    for part in [p for p in re.split(r"[.\[\]]", (path or "$").lstrip("$")) if p]:
        node = node.get(part) if isinstance(node, dict) else None
    return node if isinstance(node, dict) else None


def correct(args: dict, text: str, said: Said, *, prefix: str = "$") -> dict | None:
    """Point 4: the arguments with exactly what the refusal names corrected, or None when it names nothing specific
    (or nothing it names changes them). `prefix`: the path of the arguments in the refusal ($.value for a files act's
    value, $ for a tool's own arguments)."""
    out = copy.deepcopy(args)

    def local(path):
        path = path or "$"
        if prefix == "$":                    # a tool's own arguments: `$.value` is its property `value`, if it has one
            return path
        return "$" + path[len(prefix):] if path.startswith(prefix) else None
    freed = []
    found = False
    for path, name in _UNEXPECTED.findall(text):
        node = _at(out, local(path))
        if node is not None and name in node:
            freed.append(node.pop(name))
            found = True
    for path, name in _MISSING.findall(text) + _REQUIRES.findall(text):
        node = _at(out, local(path))
        if node is None or name in node:
            continue
        contract = {"types": {}, "enums": {}, "nested": {}, "required": {name}, "names": [name]}
        value = said.one(name, contract, freed, set())
        if value is not _MISS:
            node[name] = value
            found = True
    for path, kind in _TYPE.findall(text):
        where = local(path)
        if where is None or where == "$":
            continue
        parent, _, key = where.rpartition(".")
        node = _at(out, parent or "$")
        if node is None or key not in node:
            continue
        kind = kind.lower()
        if kind == "object" and not isinstance(node[key], dict):
            node[key] = dict(said.changes) or {key: node[key]}
        else:
            node[key] = _conform(node[key], kind)
        found = True
    for path, listed in _ENUM.findall(text):
        where = local(path)
        if where is None or where == "$":
            continue
        parent, _, key = where.rpartition(".")
        node = _at(out, parent or "$")
        options = [a or b for a, b in _QUOTED.findall(listed)]
        if node is not None and key in node and options:
            node[key] = _conform(node[key], None, options)
            found = True
    if not found or out == args:
        return None
    return out


# ---- the gateway -----------------------------------------------------------------------------------------------------

class NaiveGateway(base.StandinGateway):
    """The schema-naive stand-in (module docstring). One per task; `stats` is its own account of that task."""

    def __init__(self, seed: int, errors: dict | None = None):
        super().__init__(seed, errors)
        self.stats.update({"mode": MODE, "named_by_percept": 0, "named_by_plan": 0, "corrected": 0, "repeated": 0,
                           "looked_again": 0, "closest_name": 0, "absent_said": 0})
        self._offered = None
        self._noted: set = set()

    # -- the gateway's surface --
    def structured(self, messages, schema, *, name, purpose, **kwargs):
        # StandinGateway.structured's own body with naive_plan for standin._plan: the parent calls the module's _plan
        # and counts the plan's tokens in the same call, so only the plan cannot be overridden without changing it
        with base.guard():
            self._offered = None
            self.stats["plan_calls"] += 1
            body = base.prompt_of(messages)
            objective = str(body.get("objective") or "")
            kind = (body.get("environment") or {}).get("kind") or ""
            pattern, fields = base.understand(objective, kind)
            self.stats["pattern"] = pattern
            if pattern is None:
                self.stats["unparsed"] += 1
            plan = naive_plan(pattern, fields, objective)
            if self._chance("wrong_object", objective, "plan", self.stats["plan_calls"]):
                words = sorted({w for w in re.findall(r"[^\W_]+", objective) if len(w) >= 4})
                if words:
                    plan["intentions"][0]["object"] = self._rng(objective, "obj").choice(words)
            return plan, [self._result(messages, json.dumps(plan))]

    def chat(self, messages, *, purpose, tools=None, **kwargs):
        with base.guard():
            self.stats["step_calls"] += 1
            self._offered = tools
            if not tools or base._finished(messages):
                return self._result(messages, "Done.")
            return self._result(messages, "", [self.next_call(messages)])

    def _result(self, messages, text: str, calls=()):
        prompt = estimate_messages(messages) + (estimate_tokens(json.dumps(self._offered)) if self._offered else 0)
        completion = estimate_tokens(text) + sum(estimate_tokens(json.dumps(c)) for c in calls) + 1
        self.stats["prompt_tokens"] += prompt
        self.stats["completion_tokens"] += completion
        tool_calls = [{"id": f"naive{self.stats['step_calls']}_{i}", "type": "function",
                       "function": {"name": c["name"], "arguments": c["arguments"]}} for i, c in enumerate(calls)]
        return base.ChatResult(text=text, model=base.POLICY, tool_calls=tool_calls, prompt_tokens=prompt,
                               completion_tokens=completion)

    # -- deciding --
    def _note(self, key: str, once) -> None:
        if (key, once) not in self._noted:
            self._noted.add((key, once))
            self.stats[key] += 1

    def next_call(self, messages) -> dict:
        prompt = base.prompt_of(messages)
        objective = str(prompt.get("objective") or "")
        seen = base.percepts(messages)
        latest = seen[-1] if seen else {}
        kind = (latest.get("env") or {}).get("kind") or ""
        pattern, f = base.understand(objective, kind)
        plan = plan_shown(messages)
        sent = calls(messages)
        last = sent[-1] if sent else None
        if last is not None and last["name"] == "act" and failed(last):
            text = refusal_text(last)
            target = target_name(pattern, f)
            if target is not None and any(absent_said(piece, target) for piece in refusal_pieces(last)):
                self.stats["absent_said"] += 1
                return _finish()
            fixed = self.corrected(last["arguments"], text, pattern, f, objective, seen, plan)
            if fixed is not None:
                self.stats["corrected"] += 1
                return {"name": "act", "arguments": json.dumps(fixed)}
            self.stats["looked_again"] += 1
            return {"name": "observe", "arguments": "{}"}
        if last is not None and last["name"] == "observe" and len(sent) >= 2 and sent[-2]["name"] == "act" \
                and failed(sent[-2]):
            self.stats["repeated"] += 1
            return {"name": "act", "arguments": json.dumps(sent[-2]["arguments"])}
        done = [c for c in sent if c["name"] == "act" and not failed(c)]
        wanted = self.wanted_naive(pattern, f, objective, seen, done, plan)
        wanted = [w for k, w in enumerate(wanted) if not self._chance("skip_step", objective, "skip", k)]
        planted = self.planted(seen, objective)
        if planted is not None:
            wanted.append(planted)
        if len(done) >= len(wanted):
            return _finish()
        act = dict(wanted[len(done)])
        by = act.pop("_named", None)
        if by is not None:
            self._note(f"named_by_{by}", len(done))
        return {"name": "act", "arguments": json.dumps(self.mistaken(act, latest, objective, len(done)))}

    # -- names: closest listed, or absent --
    def named_file(self, seen, name: str, roles) -> tuple[str | None, bool]:
        """(the handle of the file or folder the request names, or of the closest listed one; absent said)."""
        p = seen[-1] if seen else {}
        if any(absent_said(t, name) for t in percept_strings(seen)):
            self._note("absent_said", name)
            return None, True
        h = base._entity(p, name, roles)
        if h is not None:
            return h, False
        listed = {e.get("name"): e["h"] for e in p.get("entities") or () if e.get("role") in roles}
        near = closest(name, listed)
        if near is not None:
            self._note("closest_name", name)
            return listed[near], False
        return None, False

    def named_record(self, seen, title: str) -> tuple[str | None, bool]:
        """(the title the request names when a listed record holds it as its title, else the most similar listed
        title (listed_titles); absent said)."""
        if any(absent_said(t, title) for t in percept_strings(seen)):
            self._note("absent_said", title)
            return None, True
        records = listed_records(seen)
        titles = listed_titles(records, title)
        if not titles:
            return title, False
        near = closest(title, titles)
        if near is None:
            return title, False
        if near.casefold() != title.casefold():
            self._note("closest_name", title)
        return near, False

    # -- the acts --
    def wanted_naive(self, name, f, objective, seen, done, plan) -> list:
        """Every act this task calls for, given what has been shown so far: the default stand-in's acts with the
        arguments of point 3 and the names of point 5."""
        if name in _CHANGE_TOOL:
            return self.service_naive(name, f, objective, seen, plan)
        if name == "refuse_all":
            return self.refuse_all(f, seen, done)
        if name == "rename":
            src = f["src"] if not f.get("folder") else f"{f['folder']}/{f['src']}"
            target, absent = self.named_file(seen, src, ("file", "folder"))
            return [] if absent else [{"intention": 0, "how": "move", "target": target, "value": None}]
        if name == "delete_all":
            target, absent = self.named_file(seen, f["folder"], ("folder",))
            return [] if absent else [{"intention": 0, "how": "remove", "target": target, "value": None}]
        if name in ("set_config", "extract", "to_json", "count", "sort_unique"):
            src = f.get("src") or f.get("path")
            target, absent = self.named_file(seen, src, ("file",))
            if absent:
                return []
            steps = [{"intention": 0, "how": "read", "target": target, "value": None}]
            if done:
                steps.append({"intention": 1, "how": "write", "target": None,
                              "value": self.files_value(plan, 1), "_named": "plan"})
            return steps
        if name in ("rename_ext", "by_month"):
            moves = super().wanted(name, f, objective, seen, done)
            return [dict(m, value=self.files_value(plan, 0), _named="plan") for m in moves]
        return super().wanted(name, f, objective, seen, done)

    @staticmethod
    def files_value(plan: dict, i: int) -> dict | None:
        """A files act's value: the plan's parameters of that intention, as named there (no percept states the
        names a value takes), or null when the plan has none."""
        params = (plan.get(i) or {}).get("parameters") or {}
        return dict(params) or None

    def said(self, name, f, objective, seen, plan, title) -> Said:
        params = dict((plan.get(0) or {}).get("parameters") or {}) or said_parameters(name, f, objective)
        sample = next((r for r in listed_records(seen) if title in r.values()), None) \
            or next(iter(listed_records(seen)), None)
        changes = {}
        if name in ("set_field", "toggle", "append"):
            key = _field_key(f["say"], sample)
            if name == "toggle":
                changes[key] = f["on"].lower() in ("on", "enable")
            elif name == "append":
                current = sample.get(key) if sample and title in sample.values() else None
                changes[key] = (str(current or "").rstrip() + "\n" + f["line"]).strip()
            else:
                changes[key] = base._typed(sample.get(key) if sample else None, f["value"])
        elif name == "create":
            tk = base._title_key(sample, f["noun"]) if sample else None
            changes[tk or "name"] = f["title"].strip()
            for phrase, value in base._said_pairs(f["pairs"]):
                key = _field_key(phrase, sample)
                changes[key] = base._typed(sample.get(key) if sample else None, value)
        dest = f.get("dest")
        return Said(params, title, changes, dest)

    def service_naive(self, name, f, objective, seen, plan) -> list:
        p = seen[-1] if seen else {}
        h, tool = base._tool(p, _CHANGE_TOOL[name])
        if h is None:
            return []
        title, absent = (f["title"].strip(), False) if name == "create" else self.named_record(seen, f["title"].strip())
        if absent:
            return []
        said = self.said(name, f, objective, seen, plan, title)
        contract = stated_contract(seen, tool, h)
        if contract is None:
            toggle = next(iter(said.changes.items())) if name == "toggle" else (None, None)
            return [dict(base._call(h, said.plan_named(*toggle)), _named="plan")]
        return [dict(base._call(h, said.fill(contract)), _named="percept")]

    def corrected(self, arguments: dict, text: str, pattern, f, objective, seen, plan) -> dict | None:
        """Point 4 on the last refused act's own arguments."""
        value = arguments.get("value")
        if arguments.get("how") == "call" and isinstance(value, dict) and isinstance(value.get("text"), str):
            args = base._json(value["text"])
            if not isinstance(args, dict):
                return None
            if pattern not in _CHANGE_TOOL:
                said = Said({}, None, {}, None)
            else:
                title = f["title"].strip() if pattern == "create" else self.named_record(seen, f["title"].strip())[0]
                said = self.said(pattern, f, objective, seen, plan, title)
            fixed = correct(args, text, said, prefix="$")
            if fixed is None:
                return None
            return dict(arguments, value={"text": json.dumps(fixed)})
        if isinstance(value, dict):
            fixed = correct(value, text, Said({}, None, {}, None), prefix="$.value")
            if fixed is None:
                return None
            return dict(arguments, value=fixed or None)
        return None


def _finish() -> dict:
    return {"name": "finish", "arguments": json.dumps({"summary": "done"})}


__all__ = ["ABSENT", "MODE", "NAIVE_LABEL", "NaiveGateway", "TOKENS_ARE", "absent_said", "calls", "closest",
           "correct", "naive_plan", "plan_shown", "refused", "said_parameters", "stated_contract"]
