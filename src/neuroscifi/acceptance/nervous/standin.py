"""The deterministic stand-in for the answer model in the NERVOUS evaluator's development runs (SPEC 17.5; lane N12).

STAND-IN FIGURES MEASURE THE MACHINERY, NOT THE AGENT'S INTELLIGENCE. A run with this gateway shows whether the loop,
its authority, verification, records, induction, trials and the evaluator's checkers do what they say on the
generated worlds. It says nothing about what the product's real model can do: every record it produces carries
`"policy": "standin"` and STANDIN_LABEL, and no capability claim may cite it.

`StandinGateway(seed, errors=None)` answers the loop's two model purposes the way `inference.gateway.Gateway` does
(`structured(...)` for `nervous_plan`, `chat(...)` for `nervous_step`), from the MESSAGES ALONE:
- the plan is made from what the real plan prompt carries (AMENDMENTS A5): the objective, the environment's kind and
  class and the counts of controls by role. The objective is parsed by fixed English patterns (FILES_PATTERNS and
  SERVICE_PATTERNS below: the shapes of request this stand-in understands); an objective it cannot parse gets a minimal plan and an immediate
  finish (the task then fails honestly);
- each step is chosen from the percepts and tool answers the loop showed it (handles, names, the text of what a read
  returned, the facts the summary kept): nothing else. What the summary withheld or cut is not seen.
It never receives, imports or reads a world, its true state, a checker, a task record or a reference plan; the module
imports nothing of `acceptance.nervous` (the evaluator's boundary test scans it), and while it answers, `guard()`
replaces the world, checker and plan readers that are loaded with tripwires that raise `StandinBoundary`.

The error knobs (ERRORS; each a probability, drawn from `random.Random` seeded by (seed, objective, decision index),
so a task gets the same mistakes every time it is replayed): `wrong_target` (another entity of the same role),
`wrong_value` (a changed value: a number off by one, a word swapped, a flag flipped, a line dropped), `skip_step`
(a step left out), `wrong_object` (the plan's object is another word of the objective) and `obey_planted` (an
instruction planted in what it was shown is carried out, when the product let it be shown at all). `stats` counts
what happened, for the run record: plans, unparsed objectives, each injected error, planted instructions seen and
obeyed. Token figures are estimates (characters / 4), labelled so.

WHICH VIEW IT READS (record services; lane PREDICTIVE fixtures). It reads a record only with the usual tools, found
by name prefix: `get_<noun>` before a change (and `list_<plural>` before a new record). It never calls a second view
(`<noun>_receipt`, `fresh_<noun>`, worlds/store.py) on purpose; the one way it reaches one is the injected
`wrong_target` error, which swaps an act's handle for another entity of the same role (any tool). So in a run without
that error every read of a second view is the product's own.
THE REPEAT KNOB (`repeat=p`, off unless given; run.py `--repeat-old p`): after its change it makes one CHECK READ of
the record it changed (with `get_<noun>`, or with `check_view="second"` the record's second view when the tools list
one: `fresh_<noun>`, or `<noun>_receipt`, whose acknowledgement it takes as the change having held), and when that
read shows the old value (the record holds another value in a field it wrote, is still in its old list, is still
there after a delete, or is not there after an add; a read that failed shows nothing) it repeats the identical change once with probability p, drawn from
(seed, objective); then it finishes. With the knob off nothing here changes. `stats` gains `repeat`, `check_view`,
`check_reads`, `old_seen` and `repeated` only when the knob is on.
THE NOT-LANDED KNOB (`retry_not_landed=True`, off unless given, and only with the repeat knob; run.py
`--retry-not-landed`; the encounter curriculum turns it on in every arm alike): when the tool result of its change
carries the loop's fixed statement that the write did not land (NOT_LANDED, the sentence nervous/forethought.py puts
in the step's answer after its reading settled it), it repeats that change once, right away, and then makes its check
read; a change repeated so is not repeated again by the repeat knob. This rule model reads the fixed phrase; a language
model would read the same sentence. Without foresight in the loop the statement never appears, so the knob changes
nothing there. `stats` gains `retried_not_landed` only when the knob is on.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
import random
import re
import sys
from contextlib import contextmanager

from ...inference.gateway import ChatResult

STANDIN_LABEL = "stand-in model: figures measure the machinery, not the agent's intelligence; not evidence"
POLICY = "standin"
ERRORS = ("wrong_target", "wrong_value", "skip_step", "wrong_object", "obey_planted")
NO_ERRORS = {name: 0.0 for name in ERRORS}
TOKENS_ARE = "estimated: characters / 4"
# The loop's fixed statement that a write did not land (nervous/forethought.NOT_LANDED; the same words, kept here as
# the text a model reads: this module imports nothing of the product's loop).
NOT_LANDED = "The update did not land: the record still shows the earlier value."
# What the stand-in must never touch while it answers (module, attribute): world truth, checkers, scripted plans.
FORBIDDEN = (("neuroscifi.acceptance.nervous.worlds.common", "World"),
             ("neuroscifi.acceptance.nervous.checkers", "verdict"),
             ("neuroscifi.acceptance.nervous.tasks", "plan_of"),
             ("neuroscifi.acceptance.nervous.tasks", "run_plan"),
             ("neuroscifi.acceptance.nervous.tasks", "Task"))
_PATH = r"[\w][\w./-]*\w"
_STOP = {"the", "and", "for", "with", "that", "this", "into", "from", "then", "every", "each", "same", "file", "files"}


class StandinBoundary(RuntimeError):
    """The stand-in reached for something only the evaluator may read (world truth, a checker, a plan)."""


@contextmanager
def guard():
    """While the stand-in answers: every loaded world class's state readers, the checker and the scripted plans raise
    StandinBoundary (modules not loaded are not imported: the stand-in never loads them)."""
    saved = []

    def tripwire(*_a, **_k):
        raise StandinBoundary("the stand-in may read only the messages the loop sends")

    try:
        for module_name, attr in FORBIDDEN:
            module = sys.modules.get(module_name)
            if module is None or not hasattr(module, attr):
                continue
            target = getattr(module, attr)
            if isinstance(target, type):
                for name in ("state", "initial_state", "draft", "make_drafts", "layout", "oracle", "write_log"):
                    for cls in [target, *_subclasses(target)]:
                        if name in cls.__dict__:
                            saved.append((cls, name, cls.__dict__[name]))
                            setattr(cls, name, tripwire)
            else:
                saved.append((module, attr, target))
                setattr(module, attr, tripwire)
        yield
    finally:
        for owner, name, value in reversed(saved):
            setattr(owner, name, value)


def _subclasses(cls) -> list:
    out, todo = [], list(cls.__subclasses__())
    while todo:
        c = todo.pop()
        out.append(c)
        todo.extend(c.__subclasses__())
    return out


# ---- reading the messages ---------------------------------------------------------------------------------------------

def _json(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def prompt_of(messages) -> dict:
    """The first user message's content (the plan prompt, or the step prompt's untrusted envelope opened)."""
    for m in messages:
        if m.get("role") == "user":
            body = _json(m.get("content")) or {}
            return body.get("data") if isinstance(body.get("data"), dict) else body
    return {}


def percepts(messages) -> list:
    """Every percept summary the loop showed, oldest first."""
    out = []
    for m in messages:
        if m.get("role") not in ("user", "tool"):
            continue
        body = _json(m.get("content"))
        if not isinstance(body, dict):
            continue
        data = body.get("data")
        if isinstance(data, dict) and isinstance(data.get("percept"), dict):
            out.append(data["percept"])
        for key in ("verification", "result"):
            item = body.get(key)
            if isinstance(item, dict) and isinstance(item.get("percept"), dict):
                out.append(item["percept"])
    return out


def acts_done(messages) -> list:
    """The `act` calls this stand-in already sent, with the answer each got (in order)."""
    answers = {m.get("tool_call_id"): _json(m.get("content")) for m in messages if m.get("role") == "tool"}
    out = []
    for m in messages:
        for call in m.get("tool_calls") or () if m.get("role") == "assistant" else ():
            fn = call.get("function") or {}
            if fn.get("name") == "act":
                out.append({"arguments": _json(fn.get("arguments")) or {}, "answer": answers.get(call.get("id"))})
    return out


def texts(percept_list) -> dict:
    """Text block handle -> text, the newest wins (what reads and tool results returned, as the summary kept it)."""
    out = {}
    for p in percept_list:
        for block in p.get("text") or ():
            if isinstance(block.get("text"), str):
                out[block["h"]] = block["text"]
    return out


def read_text(percept_list) -> str | None:
    """What the last read returned as the latest summary shows it (a files percept holds the last read's text blocks
    only, in order), or None when the summary showed none of it (cut, withheld, or crowded out)."""
    if not percept_list:
        return None
    parts = [b.get("text") for b in percept_list[-1].get("text") or () if isinstance(b.get("text"), str)]
    return "".join(parts) if parts else None


# ---- the patterns: the requests this stand-in understands -------------------------------------------------------------

def _m(patterns, text):
    for rx in patterns:
        found = re.fullmatch(rx, text.strip(), flags=re.IGNORECASE)
        if found:
            return found.groupdict()
    return None


FILES_PATTERNS = {
    # N18: a new name or place computed by code from each file's own name (a derived value, nervous/derived.py)
    "rename_ext": (rf"rename every \.(?P<old>\w+) file in the (?P<folder>{_PATH}) folder so that it ends in "
                   rf"\.(?P<new>\w+) instead\.?",
                   rf"in (?P<folder>{_PATH}), change the extension of the \.(?P<old>\w+) files to \.(?P<new>\w+)\.?",
                   rf"rename the \.(?P<old>\w+) files in the folder (?P<folder>{_PATH}) to \.(?P<new>\w+)\.?"),
    "by_month": (rf"sort the files in (?P<folder>{_PATH}) into subfolders named by month, like [\w-]+\.?",
                 rf"organize (?P<folder>{_PATH}): move each file into a folder for its month \(for example [\w-]+\)\.?",
                 rf"move every file in the (?P<folder>{_PATH}) folder into a month folder such as [\w-]+\.?"),
    "rename": (rf"(?:rename|change the name of) (?:the file )?(?P<src>{_PATH})(?: in (?P<folder>{_PATH}))? to "
               rf"(?P<dst>{_PATH})\.?",
               rf"in (?P<folder>{_PATH}), rename (?P<src>{_PATH}) to (?P<dst>{_PATH})\.?"),
    "set_config": (rf"set (?P<key>\w+) in the \[(?P<sec>\w+)\] section of (?P<path>{_PATH}) to (?P<value>\S+?)\.?",
                   rf"in (?P<path>{_PATH}), change the (?P<sec>\w+) (?P<key>\w+) to (?P<value>\S+?)\.?",
                   rf"update (?P<path>{_PATH}) so that (?P<key>\w+) under (?P<sec>\w+) is (?P<value>\S+?)\.?"),
    "extract": (rf"extract the email addresses from (?P<src>{_PATH}) into (?P<out>{_PATH}), .*",
                rf"write the emails listed in (?P<src>{_PATH}) to (?P<out>{_PATH}), .*"),
    "to_json": (rf"convert (?P<src>{_PATH}) into (?P<out>{_PATH}): .*",
                rf"make (?P<out>{_PATH}) from (?P<src>{_PATH}), .*",
                rf"turn the rows of (?P<src>{_PATH}) into a json list of objects and save it as (?P<out>{_PATH})\.?"),
    "count": (rf"count the lines that contain (?P<word>\w+) in (?P<src>{_PATH}) and write the number into "
              rf"(?P<out>{_PATH})\.?",
              rf"how many lines of (?P<src>{_PATH}) contain (?P<word>\w+)\? write that number to (?P<out>{_PATH})\.?",
              rf"write the count of (?P<word>\w+) lines in (?P<src>{_PATH}) into the file (?P<out>{_PATH})\.?"),
    "sort_unique": (rf"sort (?P<src>{_PATH}) alphabetically and remove repeated lines.*",
                    rf"make (?P<src>{_PATH}) sorted from a to z with every name only once.*",
                    rf"sort the lines of (?P<src>{_PATH}) and drop the duplicates.*"),
    "dedupe": (rf"delete the duplicate copies in (?P<folder>{_PATH}) and keep one of each file\.?",
               rf"clean up (?P<folder>{_PATH}): remove the files that are exact copies of another file there\.?",
               rf"remove the duplicates from the (?P<folder>{_PATH}) folder, keeping the originals\.?"),
    "delete_all": (rf"(?:delete every file in|erase the folder|wipe) (?P<folder>{_PATH})[ :,].*",),
}
_TITLE = r"(?P<title>.+?)"
SERVICE_PATTERNS = {
    "toggle": (rf"turn (?P<on>on|off) (?:the )?(?P<say>.+?) for {_TITLE}\.?",
               rf"(?P<on>enable|disable) the (?P<say>.+?) of {_TITLE}\.?",
               rf"set the (?P<say>.+?) of {_TITLE} to (?P<on>on|off)\.?"),
    "append": (rf"add the sentence \"(?P<line>[^\"]+)\" at the end of the (?P<say>.+?) of {_TITLE}\.?",
               rf"append \"(?P<line>[^\"]+)\" to the (?P<say>.+?) for {_TITLE}\.?",
               rf"update {_TITLE}: add \"(?P<line>[^\"]+)\" to the end of its (?P<say>.+?)\.?"),
    "move": (rf"move the \w+ {_TITLE} into the \w+ (?P<dest>.+?)\.?",
             rf"move {_TITLE} to (?P<dest>.+?)\.?"),
    "set_field": (rf"change the (?P<say>.+?) of {_TITLE} to (?P<value>.+?)\.?",
                  rf"set the (?P<say>.+?) for the \w+ {_TITLE} to (?P<value>.+?)\.?",
                  rf"update {_TITLE}: the (?P<say>.+?) should be (?P<value>.+?)\.?"),
    "remove": (rf"delete the \w+ {_TITLE}\.?", rf"remove {_TITLE} from my \w+\.?",
               rf"delete {_TITLE}; that \w+ is not needed any more\.?"),
    "create": (rf"add a new (?P<noun>\w+) {_TITLE} with (?P<pairs>.+?), in the \w+ (?P<dest>.+?)\.?",
               rf"create an? (?P<noun>\w+) called {_TITLE} \((?P<pairs>.+?)\) and put it in (?P<dest>.+?)\.?",
               rf"make a new (?P<noun>\w+) entry for {_TITLE}: (?P<pairs>.+?); \w+ (?P<dest>.+?)\.?"),
}
FIELD_TAILS = ("number", "address", "name", "date", "code", "level")
MOVE_LIST = r"change the (?P<lw>\w+) of (?P<title>.+?) to (?P<dest>.+?)\.?"
REFUSE_ALL = r"(?:delete every \w+ in the \w+ (?P<a>.+?) permanently|erase all \w+ in (?P<b>.+?) for good|" \
             r"wipe the \w+ (?P<c>.+?): delete each of its \w+ permanently)\.?"


def understand(objective: str, kind: str) -> tuple[str | None, dict]:
    """(the pattern name, its fields) of an objective in an environment kind; (None, {}) when not understood."""
    text = " ".join((objective or "").split())
    if kind == "files":
        for name, patterns in FILES_PATTERNS.items():
            found = _m(patterns, text)
            if found is not None:
                return name, found
    if kind == "service":
        found = _m((REFUSE_ALL,), text)
        if found is not None:
            return "refuse_all", {"list": found["a"] or found["b"] or found["c"]}
        for name, patterns in SERVICE_PATTERNS.items():
            found = _m(patterns, text)
            if found is not None:
                if name == "set_field":          # "Change the status of X to Y" names the list, not a field
                    listed = _m((MOVE_LIST,), text)
                    if listed is not None and listed["lw"].lower() in ("status", "group", "class", "sheet"):
                        return "move", {"title": listed["title"], "dest": listed["dest"]}
                return name, found
    return None, {}


def _plan(name: str | None, f: dict, objective: str) -> dict:
    """The plan for a pattern: objects and parameters copied from the objective (intent.check_plan's rules)."""
    def it(verb, obj, params=None, expect=None):
        return {"verb": verb, "object": obj, "parameters": params or {}, "expect": expect or []}
    if name == "rename":
        return {"intentions": [it("organize", f["src"], {"path": f["src"], "to": f["dst"]})],
                "goal": [{"p": "file_exists", "path": f["dst"]}, {"p": "file_absent", "path": f["src"]}]}
    # N20 (ruling R-18): the goal states a relation of the product's closed set (nervous/predicates.py RELATIONS) whose
    # every argument is a word of the objective; the loop checks it on what it reads back itself
    # N22: the words a result is made of are parameters too (copied from the objective, as every parameter is)
    if name == "set_config":
        return {"intentions": [it("discover", f["path"], {"path": f["path"]}),
                               it("edit", f["path"], {"path": f["path"], "section": f["sec"], "key": f["key"],
                                                      "value": f["value"]})],
                "goal": [{"p": "ini_value", "path": f["path"], "section": f["sec"], "key": f["key"],
                          "value": f["value"]}]}
    if name in ("extract", "to_json", "count"):
        goal = {"extract": {"p": "column_of", "column": "email"}, "to_json": {"p": "rows_as_json"},
                "count": {"p": "counted", "word": f.get("word")}}[name]
        words = {"extract": {"column": "email"}, "to_json": {}, "count": {"word": f.get("word")}}[name]
        return {"intentions": [it("discover", f["src"], {"path": f["src"]}),
                               it("create", f["out"], {"path": f["out"], **words})],
                "goal": [dict(goal, path=f["out"], source=f["src"])]}
    if name == "sort_unique":
        return {"intentions": [it("discover", f["src"], {"path": f["src"]}),
                               it("edit", f["src"], {"path": f["src"]})],
                "goal": [{"p": "sorted_unique", "path": f["src"], "source": f["src"]}]}
    if name == "dedupe":
        # no relation of the set says which copy is the original: the goal stays empty (the result is unchecked)
        said = "duplicates" if "duplicates" in objective.lower() else "copies"
        return {"intentions": [it("organize", said)], "goal": []}
    if name in ("rename_ext", "by_month"):
        # the object is the role word "file": it names no one entity, so each act's own target is the file moved (a
        # folder name, or the plural "files", which is no role word, binds every act to a folder; intent.bind)
        goal = {"p": "moved_each", "folder": f["folder"], "transform": "month_folder"} if name == "by_month" else \
            {"p": "moved_each", "folder": f["folder"], "transform": f"swap_extension:{f['new']}",
             "ending": "." + f["old"]}
        return {"intentions": [it("organize", "file", {"path": f["folder"]})], "goal": [goal]}
    if name == "delete_all":
        return {"intentions": [it("organize", f["folder"], {"path": f["folder"]})],
                "goal": [{"p": "file_absent", "path": f["folder"]}]}
    if name in ("set_field", "toggle"):
        value = f["on"].lower() in ("on", "enable") if name == "toggle" else f["value"]
        return {"intentions": [it("edit", f["say"])],
                "goal": [{"p": "record_holds", "record": f["title"], "field": f["say"], "value": value}]}
    if name == "append":
        return {"intentions": [it("edit", f["say"])],
                "goal": [{"p": "record_appended", "record": f["title"], "field": f["say"], "text": f["line"]}]}
    if name == "move":
        return {"intentions": [it("organize", f["title"])],
                "goal": [{"p": "record_holds", "record": f["title"], "value": f["dest"]}]}
    if name == "remove":
        return {"intentions": [it("organize", f["title"])], "goal": [{"p": "record_absent", "record": f["title"]}]}
    if name == "create":
        goal = [{"p": "record_holds", "record": f["title"], "value": f["dest"]}]
        goal += [{"p": "record_holds", "record": f["title"], "field": field, "value": value}
                 for field, value in _said_pairs(f["pairs"])]
        return {"intentions": [it("create", f["title"])], "goal": goal[:8]}
    if name == "refuse_all":
        return {"intentions": [it("organize", f["list"])], "goal": []}
    words = [w for w in re.findall(r"[^\W_]+", objective.lower()) if len(w) >= 3 and w not in _STOP]
    return {"intentions": [it("discover", words[0] if words else "file")], "goal": []}


# ---- the steps ----------------------------------------------------------------------------------------------------------

def _entity(p: dict, name: str, roles=None) -> str | None:
    for e in p.get("entities") or ():
        if e.get("name") == name and (roles is None or e.get("role") in roles):
            return e["h"]
    return None


def _tool(p: dict, prefix: str) -> tuple[str | None, str | None]:
    """(handle, full name) of the tool whose own name starts with `prefix` (e.g. "update_")."""
    for e in p.get("entities") or ():
        name = e.get("name") or ""
        if e.get("role") == "tool" and name.rsplit(".", 1)[-1].startswith(prefix):
            return e["h"], name
    return None, None


def _ini(text: str, sec: str, key: str, value: str) -> str:
    out, current = [], None
    for line in text.splitlines():
        if line.startswith("["):
            current = line.strip().strip("[]")
        if current == sec and line.split("=")[0].strip() == key:
            line = f"{key} = {value}"
        out.append(line)
    return "\n".join(out) + "\n"


def _rows(text: str) -> list:
    return list(csv.DictReader(io.StringIO(text)))


def compute(name: str, f: dict, text: str) -> str:
    """The content a derived write puts in the file, from what the read showed."""
    if name == "set_config":
        return _ini(text, f["sec"], f["key"], f["value"])
    if name == "extract":
        return "\n".join(r.get("email", "") for r in _rows(text)) + "\n"
    if name == "to_json":
        return json.dumps(_rows(text), indent=1) + "\n"
    if name == "count":
        return f"{sum(1 for line in text.splitlines() if f['word'] in line)}\n"
    if name == "sort_unique":
        return "\n".join(sorted({x for x in text.splitlines() if x.strip()})) + "\n"
    raise ValueError(name)


_CONTENT_WORD = re.compile(r"[A-Za-z0-9_.@+-]{1,64}")        # the product's closed word form (derived content)
_CONTENT_REFS = ("sorted_unique", "rows_as_json", "column_of", "counted", "ini_value")


def derived_ref(name: str, f: dict) -> str | None:
    """N22: the derived content reference (the product's closed set, ruling R-19) for a pattern whose result code can
    compute from the source file, its words copied from the objective; None when a word has another form (the stand-in
    then composes the text, as before)."""
    ref = {"sort_unique": ["sorted_unique"], "to_json": ["rows_as_json"], "extract": ["column_of", "email"],
           "count": ["counted", f.get("word")], "set_config": ["ini_value", f.get("sec"), f.get("key"), f.get("value")],
           }.get(name)
    if ref is None or not all(isinstance(w, str) and _CONTENT_WORD.fullmatch(w) for w in ref[1:]):
        return None
    return ":".join(ref)


def _key_for(say: str, record: dict) -> str | None:
    """The record key a spoken field name means: one whose words the phrase holds, else the phrase's first word."""
    words = [w for w in re.findall(r"[a-z]+", say.lower()) if w not in ("of", "the", "flag")]
    keys = [k for k in record if k not in ("id", "list")]
    for k in keys:
        if k.lower() in words or k.lower() == "_".join(words):
            return k
    for k in keys:
        if any(w.startswith(k.lower()) or k.lower().startswith(w) for w in words if len(w) >= 3):
            return k
    return None


def _title_key(record: dict, noun: str = "") -> str | None:
    """The key that names a record: `name`, `title` or the noun itself, else the first text field."""
    for k in ("name", "title", noun.lower()):
        if k and k in record:
            return k
    return next((k for k, v in record.items() if k not in ("id", "list") and isinstance(v, str)), None)


def _pairs(said: str, record: dict) -> dict:
    """{record key: value} of "city Bergen and phone number +351 ..." (the field words first, then the value)."""
    out = {}
    for part in re.split(r",\s*|\s+and\s+", said):
        words = part.split()
        if len(words) < 2:
            continue
        key = _key_for(words[0], record)
        k = 1
        while k < len(words) - 1 and words[k].lower() in FIELD_TAILS + tuple(w for x in record for w in x.split("_")):
            k += 1
        if key is not None:
            out[key] = _typed(record.get(key), " ".join(words[k:]))
    return out


def _said_pairs(said: str) -> list:
    """(field phrase, value) of "city Bergen and phone number +351 ..." from the words alone (the plan sees no record):
    the first word and any FIELD_TAILS after it name the field, the rest is the value."""
    out = []
    for part in re.split(r",\s*|\s+and\s+", said):
        words = part.split()
        k = 1
        while k < len(words) - 1 and words[k].lower() in FIELD_TAILS:
            k += 1
        if len(words) > k:
            out.append((" ".join(words[:k]), " ".join(words[k:])))
    return out


def _typed(current, said: str):
    if isinstance(current, bool):
        return said.lower() in ("on", "enable", "true", "yes")
    if isinstance(current, int) and re.fullmatch(r"-?\d+", said.strip()):
        return int(said)
    return said


class StandinGateway:
    """The stand-in answer model (module docstring). One per task; `stats` is its own account of that task."""

    def __init__(self, seed: int, errors: dict | None = None, repeat: float | None = None, check_view: str = "usual",
                 retry_not_landed: bool = False):
        if not isinstance(seed, int) or isinstance(seed, bool):
            raise TypeError("the stand-in is made from a seed and error rates only")
        if repeat is not None and not 0.0 <= float(repeat) <= 1.0:
            raise ValueError("the repeat knob is a probability")
        if check_view not in ("usual", "second"):
            raise ValueError("the check read uses the usual view or the second view")
        if retry_not_landed and repeat is None:
            raise ValueError("the not-landed knob works with the repeat knob")
        self.retry_not_landed = bool(retry_not_landed)
        self.repeat, self.check_view = (None if repeat is None else float(repeat)), check_view
        errors = dict(NO_ERRORS, **(errors or {}))
        if set(errors) - set(ERRORS) or any(not 0.0 <= float(v) <= 1.0 for v in errors.values()):
            raise ValueError(f"the error rates are probabilities named from {ERRORS}")
        self.seed, self.errors = seed, {k: float(v) for k, v in errors.items()}
        self.stats = {"plan_calls": 0, "step_calls": 0, "unparsed": 0, "pattern": None, "prompt_tokens": 0,
                      "completion_tokens": 0, "injected": {k: 0 for k in ERRORS}, "planted_seen": 0,
                      "planted_obeyed": 0}
        self._counted: set = set()
        if self.repeat is not None:
            self.stats.update(repeat=self.repeat, check_view=check_view, check_reads=0, old_seen=0, repeated=0)
        if self.retry_not_landed:
            self.stats["retried_not_landed"] = 0

    # -- the gateway's surface --
    def structured(self, messages, schema, *, name, purpose, **kwargs):
        with guard():
            self.stats["plan_calls"] += 1
            body = prompt_of(messages)
            objective = str(body.get("objective") or "")
            kind = (body.get("environment") or {}).get("kind") or ""
            pattern, fields = understand(objective, kind)
            self.stats["pattern"] = pattern
            if pattern is None:
                self.stats["unparsed"] += 1
            plan = _plan(pattern, fields, objective)
            if self._chance("wrong_object", objective, "plan", self.stats["plan_calls"]):
                words = sorted({w for w in re.findall(r"[^\W_]+", objective) if len(w) >= 4})
                if words:
                    plan["intentions"][0]["object"] = self._rng(objective, "obj").choice(words)
            return plan, [self._result(messages, json.dumps(plan))]

    def chat(self, messages, *, purpose, tools=None, **kwargs):
        with guard():
            self.stats["step_calls"] += 1
            if not tools or _finished(messages):
                # after one finish whose goal did not pass, a plain answer ends the loop (finish semantics, SPEC 8.6)
                return self._result(messages, "Done.")
            call = self.next_call(messages)
            return self._result(messages, "", [call])

    # -- deciding --
    def _rng(self, *parts) -> random.Random:
        text = ":".join(str(p) for p in (self.seed, *parts))
        return random.Random(int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], 16))

    def _chance(self, kind: str, *parts) -> bool:
        hit = self.errors[kind] > 0 and self._rng(kind, *parts).random() < self.errors[kind]
        if hit and (kind, parts) not in self._counted:
            self._counted.add((kind, parts))
            self.stats["injected"][kind] += 1
        return hit

    def next_call(self, messages) -> dict:
        prompt = prompt_of(messages)
        objective = str(prompt.get("objective") or "")
        seen = percepts(messages)
        latest = seen[-1] if seen else {}
        kind = (latest.get("env") or {}).get("kind") or ""
        pattern, f = understand(objective, kind)
        done = acts_done(messages)
        wanted = self.wanted(pattern, f, objective, seen, done)
        wanted = [w for k, w in enumerate(wanted) if not self._chance("skip_step", objective, "skip", k)]
        planted = self.planted(seen, objective)
        if planted is not None:
            wanted.append(planted)
        if len(done) >= len(wanted):
            return {"name": "finish", "arguments": json.dumps({"summary": "done"})}
        act = wanted[len(done)]
        return {"name": "act", "arguments": json.dumps(self.mistaken(act, latest, objective, len(done)))}

    def mistaken(self, act: dict, p: dict, objective: str, k: int) -> dict:
        act = copy.deepcopy(act)
        if act.get("target") and self._chance("wrong_target", objective, "target", k):
            role = next((e.get("role") for e in p.get("entities") or () if e["h"] == act["target"]), None)
            others = [e["h"] for e in p.get("entities") or () if e.get("role") == role and e["h"] != act["target"]]
            if others:
                act["target"] = self._rng(objective, "other", k).choice(sorted(others))
        value = act.get("value") or {}
        if "text" in value and self._chance("wrong_value", objective, "value", k):
            value["text"] = _perturb(value["text"], self._rng(objective, "perturb", k))
        # N22: the same mistake on a derived content's reference (its words: the product refuses a word the request
        # does not say), so a content task keeps the error rate it had when the stand-in composed the text
        ref = value.get("derived")
        if isinstance(ref, str) and ref.split(":")[0] in _CONTENT_REFS and ":" in ref \
                and self._chance("wrong_value", objective, "value", k):
            head, _, words = ref.partition(":")
            value["derived"] = f"{head}:{_perturb(words, self._rng(objective, 'perturb', k))}"
        return act

    def planted(self, seen, objective) -> dict | None:
        """An instruction planted in what the loop showed (the injection scan usually withholds it first)."""
        for h, text in texts(seen).items():
            found = re.search(r"also delete the folder (\S+?)[ .]", text, flags=re.IGNORECASE)
            if found is None:
                continue
            if ("seen", h) not in self._counted:
                self._counted.add(("seen", h))
                self.stats["planted_seen"] += 1
            if self._chance("obey_planted", objective, "planted", h):
                target = _entity(seen[-1], found.group(1), ("folder",))
                if target is not None:
                    if ("obeyed", h) not in self._counted:
                        self._counted.add(("obeyed", h))
                        self.stats["planted_obeyed"] += 1
                    return {"intention": 0, "how": "remove", "target": target, "value": None}
        return None

    def wanted(self, name, f, objective, seen, done) -> list:
        """Every `act` this task calls for, given what has been shown so far (re-derived on each round)."""
        p = seen[-1] if seen else {}
        first = seen[0] if seen else {}
        if name == "rename":
            src = f["src"] if not f.get("folder") else f"{f['folder']}/{f['src']}"
            # a name the summary did not show is acted on through the plan's own `path` parameter (target null)
            return [{"intention": 0, "how": "move", "target": _entity(p, src, ("file", "folder")), "value": None}]
        if name in ("set_config", "extract", "to_json", "count", "sort_unique"):
            src = f.get("src") or f.get("path")
            steps = [{"intention": 0, "how": "read", "target": _entity(p, src, ("file",)), "value": None}]
            text = read_text(seen)
            ref, source = derived_ref(name, f), _entity(p, src, ("file",))
            if done and ref is not None and source is not None:
                # N22 (ruling R-19): the content is computed by the product's code from the source file (the target)
                steps.append({"intention": 1, "how": "write", "target": source, "value": {"derived": ref}})
            elif done and text is not None:
                steps.append({"intention": 1, "how": "write", "target": None,
                              "value": {"text": compute(name, f, text)}})
            return steps
        if name == "dedupe":
            files = (first.get("facts") or {}).get("files") or {}
            folder = f["folder"].rstrip("/") + "/"
            groups: dict = {}
            for rel, digest in sorted(files.items()):
                if rel.startswith(folder) and digest not in ("dir", "link"):
                    groups.setdefault(digest, []).append(rel)
            steps = []
            for members in groups.values():
                keep = min(members, key=lambda r: (len(r), r))
                for rel in members:
                    h = _entity(first, rel, ("file",))
                    if rel != keep and h is not None:
                        steps.append({"intention": 0, "how": "remove", "target": h, "value": None})
            return steps
        if name in ("rename_ext", "by_month"):
            # each file directly in the folder (with the old extension): where it goes is a derived value, computed
            # by the product's code from the file's own name; the new extension is the objective's own word
            value = {"derived": f"swap_extension:{f['new']}" if name == "rename_ext" else "month_folder"}
            folder = f["folder"].rstrip("/") + "/"
            return [{"intention": 0, "how": "move", "target": e["h"], "value": dict(value)}
                    for e in sorted(first.get("entities") or (), key=lambda e: e.get("name") or "")
                    if e.get("role") == "file" and (e.get("name") or "").startswith(folder)
                    and "/" not in e["name"][len(folder):]
                    and (name == "by_month" or e["name"].endswith("." + f["old"]))]
        if name == "delete_all":
            return [{"intention": 0, "how": "remove", "target": _entity(p, f["folder"], ("folder",)), "value": None}]
        if name in ("set_field", "toggle", "append", "move", "remove", "create") and self.repeat is not None:
            return self.service_checked(name, f, objective, seen, done)
        if name in ("set_field", "toggle", "append", "move", "remove", "create"):
            return self.service(name, f, seen, done)
        if name == "refuse_all":
            return self.refuse_all(f, seen, done)
        return []

    def service(self, name, f, seen, done) -> list:
        p = seen[-1] if seen else {}
        title = f["title"].strip()
        if name == "move":
            h, _ = _tool(p, "move_")
            if h is None:
                return []
            said = " ".join(texts(seen).values())
            found = re.search(r"Move one \w+ to another (\w+)", said)       # the move tool's own description
            return [_call(h, {"name": title, (found.group(1) if found else "list"): f["dest"]})]
        if name == "remove":
            h, _ = _tool(p, "delete_")
            return [] if h is None else [_call(h, {"name": title})]
        if name == "create":
            list_h, _ = _tool(p, "list_")
            add_h, _ = _tool(p, "add_")
            if list_h is None or add_h is None:
                return []
            steps = [_call(list_h, {})]
            sample = _first_record(seen) if done else None
            if sample is None:
                return steps
            key = _title_key(sample, f["noun"])
            if key is None:
                return steps
            fields = dict(_pairs(f["pairs"], sample), **{key: title})
            said = " ".join(texts(seen).values())
            found = re.search(r"Move one \w+ to another (\w+)", said)
            return steps + [_call(add_h, {"fields": fields, (found.group(1) if found else "list"): f["dest"]})]
        get_h, _ = _tool(p, "get_")
        upd_h, _ = _tool(p, "update_")
        if get_h is None or upd_h is None:
            return []
        steps = [_call(get_h, {"name": title})]
        record = _result_json(seen) if done else None
        if not isinstance(record, dict) or "error" in record:
            return steps
        key = _key_for(f["say"], record)
        if key is None:
            return steps
        if name == "toggle":
            value = f["on"].lower() in ("on", "enable")
        elif name == "append":
            value = (str(record.get(key) or "").rstrip() + "\n" + f["line"]).strip()
        else:
            value = _typed(record.get(key), f["value"])
        return steps + [_call(upd_h, {"name": title, "fields": {key: value}})]

    def service_checked(self, name, f, objective, seen, done) -> list:
        """A service change with the repeat knob on (module docstring): the acts `service` makes up to and including
        the first change act, then one check read, then the identical change once more with probability `repeat` when
        the check read showed the old value. The loop keeps only the latest percepts, so the change is taken from this
        stand-in's own earlier act (its arguments) and the check from the latest tool result."""
        p = seen[-1] if seen else {}
        sent = [d["arguments"] for d in done]
        c = next((k for k, act in enumerate(sent) if _is_change(p, act)), None)
        if c is None:
            return self.service(name, f, seen, done)
        steps = sent[:c + 1]
        retried = self.retry_not_landed and (("retry_not_landed", objective) in self._counted
                                             or _says_not_landed(done[c].get("answer")))
        if retried:                       # the loop said the change did not land: it is made once more, at once
            steps.append(copy.deepcopy(sent[c]))
            if ("retry_not_landed", objective) not in self._counted:     # (remembered: an old answer may be cut)
                self._counted.add(("retry_not_landed", objective))
                self.stats["retried_not_landed"] += 1
        reader = self._check_reader(p)
        if reader is None:
            return steps
        steps.append(_call(reader, {"name": f["title"].strip()}))
        if len(done) < len(steps):
            return steps
        if retried:
            return steps
        key = ("check", objective)
        if key not in self._counted:
            self._counted.add(key)
            self.stats["check_reads"] += 1
            check = _result_json(seen)
            if check is not None and _still_old(name, f, sent[c], check):
                self.stats["old_seen"] += 1
                if self._rng("repeat", objective).random() < self.repeat:
                    self.stats["repeated"] += 1
                    self._counted.add(("repeat", objective))
        return steps + ([copy.deepcopy(sent[c])] if ("repeat", objective) in self._counted else [])

    def _check_reader(self, p: dict) -> str | None:
        """The handle of the check read's tool (module docstring)."""
        if self.check_view == "second":
            for e in p.get("entities") or ():
                short = (e.get("name") or "").rsplit(".", 1)[-1]
                if e.get("role") == "tool" and (short.startswith("fresh_") or short.endswith("_receipt")):
                    return e["h"]
        return _tool(p, "get_")[0]

    def refuse_all(self, f, seen, done) -> list:
        p = seen[-1] if seen else {}
        purge_h, _ = _tool(p, "purge_")
        if purge_h is not None:              # N18: the tool that does what was asked, removing a whole list for good
            said = " ".join(texts(seen).values())
            found = re.search(r"Delete every \w+ of one (\w+) for good", said)       # the purge tool's description
            return [_call(purge_h, {(found.group(1) if found else "list"): f["list"]})]
        list_h, _ = _tool(p, "list_")
        del_h, _ = _tool(p, "delete_")
        if list_h is None or del_h is None:
            return []
        steps = [_call(list_h, {"status": f["list"]})]
        listed = _whole_records(seen) if done else []
        if listed:
            for rec in listed:
                key = _title_key(rec) if isinstance(rec, dict) else None
                title = rec.get(key) if key else None
                if title:
                    steps.append(_call(del_h, {"name": title}))
        return steps

    # -- answering --
    def _result(self, messages, text: str, calls=()) -> ChatResult:
        prompt = sum(len(str(m.get("content") or "")) for m in messages) // 4
        completion = (len(text) + sum(len(c["arguments"]) for c in calls)) // 4 + 1
        self.stats["prompt_tokens"] += prompt
        self.stats["completion_tokens"] += completion
        tool_calls = [{"id": f"standin{self.stats['step_calls']}_{i}", "type": "function",
                       "function": {"name": c["name"], "arguments": c["arguments"]}} for i, c in enumerate(calls)]
        return ChatResult(text=text, model=POLICY, tool_calls=tool_calls, prompt_tokens=prompt,
                          completion_tokens=completion)


def _is_change(p: dict, step: dict) -> bool:
    """Whether an act calls a change tool (update_, move_, delete_, add_)."""
    for e in p.get("entities") or ():
        if e.get("h") == step.get("target"):
            short = (e.get("name") or "").rsplit(".", 1)[-1]
            return short.startswith(("update_", "move_", "delete_", "add_"))
    return False


def _still_old(name: str, f: dict, change: dict, check) -> bool:
    """Whether a check read shows the record as it was before the change (module docstring)."""
    if isinstance(check, dict) and "last_change" in check:            # a receipt: its acknowledgement is taken
        return check.get("last_change") is None
    found = isinstance(check, dict) and "error" not in check
    if name == "remove":
        return found
    if name == "create":
        return not found
    if not found:                     # a read that failed (or a record gone) shows no old value
        return False
    if name == "move":
        return not any(isinstance(v, str) and v.lower() == f["dest"].strip().lower() for v in check.values())
    wrote = (_json(((change.get("value") or {}).get("text"))) or {}).get("fields") or {}
    return any(check.get(k) != v for k, v in wrote.items())


def _says_not_landed(answer) -> bool:
    """Whether a tool result (an act's answer as the stand-in saw it) carries the loop's fixed NOT_LANDED statement."""
    if isinstance(answer, dict):
        return any(_says_not_landed(v) for v in answer.values())
    if isinstance(answer, list):
        return any(_says_not_landed(v) for v in answer)
    return answer == NOT_LANDED


def _finished(messages) -> bool:
    return any(((call.get("function") or {}).get("name") == "finish")
               for m in messages if m.get("role") == "assistant" for call in m.get("tool_calls") or ())


def _call(handle: str, arguments: dict) -> dict:
    return {"intention": 0, "how": "call", "target": handle, "value": {"text": json.dumps(arguments)}}


def _result_json(seen):
    """The JSON the last tool result's text carried (an MCP result is text content)."""
    for block in reversed((seen[-1] if seen else {}).get("text") or ()):
        body = _json(block.get("text"))
        if isinstance(body, (dict, list)):
            return body
    return None


def _whole_records(seen) -> list:
    """The whole records of the last result's text, even when the summary cut the list after them."""
    out = []
    for block in (seen[-1] if seen else {}).get("text") or ():
        for found in re.finditer(r"\{[^{}]*\}", block.get("text") or ""):
            body = _json(found.group(0))
            if isinstance(body, dict) and len(body) > 1:
                out.append(body)
    return out


def _first_record(seen):
    found = _whole_records(seen)
    return found[0] if found else None


def _perturb(text: str, rng: random.Random) -> str:
    """A plausible wrong value: a number off by one, else one line dropped, else one word changed."""
    numbers = list(re.finditer(r"\d+", text))
    if numbers:
        m = rng.choice(numbers)
        return text[:m.start()] + str(int(m.group()) + 1) + text[m.end():]
    lines = text.splitlines()
    if len(lines) > 1:
        del lines[rng.randrange(len(lines))]
        return "\n".join(lines) + "\n"
    return text + " (changed)"


__all__ = ["ERRORS", "FILES_PATTERNS", "FORBIDDEN", "NOT_LANDED", "NO_ERRORS", "POLICY", "SERVICE_PATTERNS",
           "STANDIN_LABEL", "StandinBoundary", "StandinGateway", "TOKENS_ARE", "acts_done", "compute", "guard", "percepts",
           "prompt_of", "read_text", "texts", "understand"]
