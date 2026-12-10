"""The predicate grammar (NERVOUS SPEC section 7.5): `parse`, `validate`, `bind` (skill parameters), `dumps`. Pure.

A predicate is a JSON object `{"p": NAME, ...arguments}`; an unknown name or key is refused. A selector is
`{"h": HANDLE}` or `{"role": ROLE, "name"?: STR, "name_contains"?: STR, "nth"?: INT}` (`nth` counts from 0). The
names and their arguments are PREDICATES below. Every predicate may also carry `"via"`: the tool an MCP environment
re-reads to check it (section 7.7).

- A string argument may hold `{param}` placeholders only inside a skill body (`parse(..., template=True)`);
  `bind(pred, params)` substitutes them in one pass (a value is never read again as a placeholder), and a placeholder
  with no value is `unbound_parameter`. Parameters the predicate does not name are ignored. A bound predicate is
  read with `parse(..., literal=True)`: braces a bound value carries are its text, not placeholders. Outside both
  modes a placeholder is `unbound_parameter`.
- `RELPATH` is relative to the environment's workspace: not empty, no `..` component, no leading `/`, no NUL.
- `JSONPATH` is `key(.key|[int])*` over `facts.result`.
- Limits: at most 32 predicates per step and 16 goal predicates, `nth` at most 1000, selector names at most 200
  characters, texts 1-200, patterns 1-400.
- `parse` returns the canonical form (a `text_contains` with `"case": false` drops the default), so `dumps` (the
  canonical JSON) of equal predicates is equal, and `parse(json.loads(dumps(p))) == p`.
- Errors are `PredicateError` carrying one of ERRORS.
- RELATIONS (ruling R-18, lane N20; the words are vocab.RELATIONS) are goal predicates that relate what the loop reads
  back to inputs code read itself: `moved` (the file at `to` has the bytes `from` had at the first look, and `from` is
  gone), `moved_each` (every file directly in `folder` at the first look, of the name `ending` when given, is where
  the derived transform puts it with the same bytes), `same_text` (the file holds exactly text the owner quoted),
  `counted` (the file holds the number of lines of `source` that contain `word`), `sorted_unique` (the file's lines
  are the sorted unique non-empty lines `source` had), `rows_as_json` (a JSON list of one object per CSV row of
  `source`, keyed by its header), `column_of` (the lines are one CSV column of `source`, in order), `ini_value`
  (`key` under `[section]` is `value` and every other setting is as before), `record_holds` (a record, found by its
  title, now holds `value`, in the field said when one is, and did not hold it before), `record_appended` (the field
  now ends with the quoted text, and keeps what it held before), `record_absent` (no record has the title). Their
  string arguments are words of the owner, never checked here: verify.relate refuses one the objective does not say.
"""

from __future__ import annotations

import json
import math
import re

ERRORS = ("unknown_predicate", "bad_argument", "bad_selector", "unbound_parameter", "too_many")
MAX_STEP = 32
MAX_GOAL = 16
MAX_NTH = 1000
MAX_NAME = 200
MAX_TEXT = 200
MAX_PATTERN = 400
MAX_PATH = 400
MAX_VALUE = 2000
MAX_DELTA = 1000
MAX_EXIT = 255
SELECTOR_KINDS = ("selector", "selector_or_page")

# name -> {argument: (type, required)}
PREDICATES = {
    "exists": {"target": ("selector", True)},
    "absent": {"target": ("selector", True)},
    "value_equals": {"target": ("selector", True), "value": ("scalar", True)},
    "text_contains": {"target": ("selector_or_page", True), "text": ("text", True), "case": ("bool", False)},
    "state_has": {"target": ("selector", True), "state": ("state", True)},
    "url_matches": {"pattern": ("glob", True)},
    "file_exists": {"path": ("relpath", True)},
    "file_absent": {"path": ("relpath", True)},
    "file_digest": {"path": ("relpath", True), "sha256": ("hex64", True)},
    "file_contains": {"path": ("relpath", True), "text": ("text", True)},
    "exit_status": {"equals": ("exit", True)},
    "count_delta": {"target": ("selector", True), "delta": ("delta", True)},
    "field_equals": {"path": ("jsonpath", True), "value": ("json", True)},
    # ruling R-18 (lane N20): the relations, vocab.RELATIONS; evaluated by verify.relate on what the loop reads back
    "moved": {"from": ("relpath", True), "to": ("relpath", True)},
    "moved_each": {"folder": ("relpath", True), "transform": ("transform", True), "ending": ("text", False)},
    "same_text": {"path": ("relpath", True), "text": ("quote", True)},
    "counted": {"path": ("relpath", True), "source": ("relpath", True), "word": ("text", True)},
    "sorted_unique": {"path": ("relpath", True), "source": ("relpath", True)},
    "rows_as_json": {"path": ("relpath", True), "source": ("relpath", True)},
    "column_of": {"path": ("relpath", True), "source": ("relpath", True), "column": ("text", True)},
    "ini_value": {"path": ("relpath", True), "section": ("text", True), "key": ("text", True),
                  "value": ("text", True)},
    "record_holds": {"record": ("text", False), "field": ("text", False), "value": ("scalar", True)},
    "record_appended": {"record": ("text", False), "field": ("text", True), "text": ("quote", True)},
    "record_absent": {"record": ("text", True)},
}
NAMES = tuple(PREDICATES)
FILE_PREDICATES = ("file_exists", "file_absent", "file_digest", "file_contains")
# vocab.RELATIONS (this module imports nothing; a test holds the two equal)
RELATIONS = ("moved", "moved_each", "same_text", "counted", "sorted_unique", "rows_as_json", "column_of",
             "ini_value", "record_holds", "record_appended", "record_absent")
RECORD_RELATIONS = ("record_holds", "record_appended", "record_absent")
MAX_TRANSFORM = 64
# the entity states of percept.ENTITY_STATES (this module imports only vocab; tests hold the two equal)
STATES = ("checked", "disabled", "editable", "expanded", "focused", "hidden", "invalid", "required", "secret",
          "selected")

PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]{0,31})\}")
_HEX12 = re.compile(r"[0-9a-f]{12}")
_HEX64 = re.compile(r"[0-9a-f]{64}")
_ROLE = re.compile(r"[a-z0-9][a-z0-9_.\-]{0,63}")
_JSONPATH = re.compile(r"[^.\[\]\s]+(?:\.[^.\[\]\s]+|\[\d{1,6}\])*")
_VIA = re.compile(r"[A-Za-z0-9_.\-]{1,96}")


class PredicateError(ValueError):
    """A predicate that does not parse; `word` is one of ERRORS."""

    def __init__(self, word: str, detail: str = ""):
        assert word in ERRORS
        super().__init__(f"{word}: {detail}" if detail else word)
        self.word = word


def _int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _neutral(text: str, mode: str) -> str:
    """The string a format check sees: in a template every placeholder stands for a plain word; in literal mode
    (bound predicates) braces are text."""
    if mode == "plain":
        if PLACEHOLDER.search(text):
            raise PredicateError("unbound_parameter", f"placeholder in {text!r} outside a skill body")
        return text
    return PLACEHOLDER.sub("x", text) if mode == "template" else text


def _string(value, low: int, high: int, mode: str, word: str = "bad_argument") -> str:
    if not isinstance(value, str):
        raise PredicateError(word, "expected a string")
    check = _neutral(value, mode)
    if not low <= len(check) <= high or "\x00" in check:
        raise PredicateError(word, f"a string of {low}-{high} characters")
    return value


def _selector(value, mode: str) -> dict:
    if not isinstance(value, dict):
        raise PredicateError("bad_selector", "a selector is an object")
    if "h" in value:
        if set(value) != {"h"} or not isinstance(value["h"], str) or not _HEX12.fullmatch(value["h"]):
            raise PredicateError("bad_selector", "a handle selector is exactly {\"h\": 12 hex}")
        return {"h": value["h"]}
    if not set(value) <= {"role", "name", "name_contains", "nth"} or "role" not in value:
        raise PredicateError("bad_selector", "a role selector has role, and optionally name, name_contains, nth")
    if not isinstance(value["role"], str) or not _ROLE.fullmatch(value["role"]):
        raise PredicateError("bad_selector", "role is one lowercase word")
    out = {"role": value["role"]}
    if "name" in value:
        out["name"] = _string(value["name"], 0, MAX_NAME, mode, "bad_selector")
    if "name_contains" in value:
        out["name_contains"] = _string(value["name_contains"], 1, MAX_NAME, mode, "bad_selector")
    if "nth" in value:
        if not _int(value["nth"]) or not 0 <= value["nth"] <= MAX_NTH:
            raise PredicateError("bad_selector", f"nth is an integer 0-{MAX_NTH}")
        out["nth"] = value["nth"]
    return out


def _relpath(value, mode: str) -> str:
    path = _string(value, 1, MAX_PATH, mode)
    check = _neutral(path, mode)
    if check.startswith("/") or ".." in check.split("/"):
        raise PredicateError("bad_argument", "a path is relative to the workspace, with no '..'")
    return path


def _json_value(value, depth=0) -> bool:
    if depth > 32:
        return False
    if value is None or isinstance(value, (bool, str)) or _int(value):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(_json_value(v, depth + 1) for v in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and _json_value(v, depth + 1) for k, v in value.items())
    return False


def _argument(kind: str, value, mode: str):
    if kind == "selector":
        return _selector(value, mode)
    if kind == "selector_or_page":
        return "page" if value == "page" else _selector(value, mode)
    if kind == "text":
        return _string(value, 1, MAX_TEXT, mode)
    if kind == "quote":
        return _string(value, 1, MAX_VALUE, mode)
    if kind == "transform":
        return _string(value, 1, MAX_TRANSFORM, mode)
    if kind == "glob":
        return _string(value, 1, MAX_PATTERN, mode)
    if kind == "relpath":
        return _relpath(value, mode)
    if kind == "bool":
        if not isinstance(value, bool):
            raise PredicateError("bad_argument", "expected true or false")
        return value
    if kind == "state":
        if value not in STATES:
            raise PredicateError("bad_argument", f"a state is one of {', '.join(STATES)}")
        return value
    if kind == "hex64":
        if not isinstance(value, str) or not _HEX64.fullmatch(value):
            raise PredicateError("bad_argument", "sha256 is 64 lowercase hex")
        return value
    if kind == "exit":
        if not _int(value) or not -MAX_EXIT <= value <= MAX_EXIT:
            raise PredicateError("bad_argument", f"an exit status is an integer -{MAX_EXIT}..{MAX_EXIT}")
        return value
    if kind == "delta":
        if not _int(value) or not -MAX_DELTA <= value <= MAX_DELTA:
            raise PredicateError("bad_argument", f"delta is an integer -{MAX_DELTA}..{MAX_DELTA}")
        return value
    if kind == "jsonpath":
        path = _string(value, 1, MAX_PATH, "plain" if mode != "literal" else mode)
        if not _JSONPATH.fullmatch(path):
            raise PredicateError("bad_argument", "a JSON path is key(.key|[int])*")
        return path
    if kind == "scalar":
        if isinstance(value, str):
            return _string(value, 0, MAX_VALUE, mode)
        if value is None or isinstance(value, bool) or (_int(value) or isinstance(value, float)) \
                and _json_value(value):
            return value
        raise PredicateError("bad_argument", "a value is a string, a finite number, a bool or null")
    if kind == "json":
        if not _json_value(value) or len(json.dumps(value, allow_nan=False)) > MAX_VALUE:
            raise PredicateError("bad_argument", f"a JSON value of at most {MAX_VALUE} characters")
        for s in _strings(value):
            _neutral(s, mode)
        return value
    raise AssertionError(kind)


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)


def parse(pred, *, template: bool = False, literal: bool = False) -> dict:
    """The canonical form of one predicate (a dict, or its JSON text); PredicateError otherwise. `template=True`
    accepts `{param}` placeholders in string arguments (a skill body); `literal=True` reads braces as text (a bound
    predicate, whose values may hold braces of their own)."""
    if template and literal:
        raise ValueError("a predicate is a template or literal, not both")
    mode = "template" if template else "literal" if literal else "plain"
    if isinstance(pred, str):
        try:
            pred = json.loads(pred)
        except ValueError:
            raise PredicateError("bad_argument", "not JSON") from None
    if not isinstance(pred, dict):
        raise PredicateError("bad_argument", "a predicate is an object")
    name = pred.get("p")
    if not isinstance(name, str) or name not in PREDICATES:
        raise PredicateError("unknown_predicate", repr(name))
    spec = PREDICATES[name]
    extra = set(pred) - set(spec) - {"p", "via"}
    if extra:
        raise PredicateError("bad_argument", f"unknown key(s) {', '.join(sorted(extra))}")
    out = {"p": name}
    for arg, (kind, required) in spec.items():
        if arg not in pred:
            if required:
                raise PredicateError("bad_selector" if kind.startswith("selector") else "bad_argument",
                                     f"{name} needs {arg}")
            continue
        out[arg] = _argument(kind, pred[arg], mode)
    if out.get("case") is False:
        del out["case"]
    if "via" in pred:
        if not isinstance(pred["via"], str) or not _VIA.fullmatch(pred["via"]):
            raise PredicateError("bad_argument", "via names a tool")
        out["via"] = pred["via"]
    return out


def validate(preds, *, limit: int = MAX_STEP, template: bool = False, literal: bool = False) -> list[dict]:
    """A list of at most `limit` predicates (MAX_STEP for a step, MAX_GOAL for a goal), each parsed."""
    if not isinstance(preds, (list, tuple)):
        raise PredicateError("bad_argument", "predicates are a list")
    if len(preds) > limit:
        raise PredicateError("too_many", f"at most {limit}")
    return [parse(p, template=template, literal=literal) for p in preds]


def placeholders(pred: dict) -> set[str]:
    """The parameter names a (template) predicate uses."""
    names = set()
    for s in _strings({k: v for k, v in pred.items() if k not in ("p", "via")}):
        names.update(PLACEHOLDER.findall(s))
    return names


def _substitute(value, params):
    if isinstance(value, str):
        def one(m):
            name = m.group(1)
            if name not in params:
                raise PredicateError("unbound_parameter", name)
            bound = params[name]
            if not isinstance(bound, str):
                raise PredicateError("bad_argument", f"parameter {name} is a string")
            return bound
        return PLACEHOLDER.sub(one, value)
    if isinstance(value, list):
        return [_substitute(v, params) for v in value]
    if isinstance(value, dict):
        return {k: _substitute(v, params) for k, v in value.items()}
    return value


def bind(pred: dict, params: dict) -> dict:
    """The predicate with every `{param}` substituted from `params`; `unbound_parameter` for a missing one. The
    result is checked against the grammar with its bound text taken literally."""
    parsed = parse(pred, template=True)
    bound = {k: (v if k in ("p", "via") else _substitute(v, params)) for k, v in parsed.items()}
    return parse(bound, literal=True)                     # lengths and formats of the bound text


def dumps(pred: dict) -> str:
    """The canonical JSON of a predicate (sorted keys, no spaces, UTF-8 kept)."""
    return json.dumps(pred, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


__all__ = ["ERRORS", "FILE_PREDICATES", "MAX_GOAL", "MAX_NAME", "MAX_NTH", "MAX_STEP", "NAMES", "PLACEHOLDER",
           "PREDICATES", "PredicateError", "RECORD_RELATIONS", "RELATIONS", "STATES", "bind", "dumps", "parse",
           "placeholders", "validate"]
