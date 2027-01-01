"""Evaluates predicates on a fresh percept; the verdict; the prediction error; the channel choice (NERVOUS SPEC
sections 7.6 and 7.7).

The evidence is only ever the predicates, the percept before the operation, the fresh percept after it, and, for
`file_*` predicates, the in-process read `read_files` makes of the workspace itself (a second channel that does not
run the command again). The agent's own statement (the `finish` summary, a model's claim) is never an input: no
function here takes one.

- `evaluate(pred, before, after, files=None)` gives a VERDICTS word. A selector matches entities of `after` by handle,
  or by role plus an exact `name` and/or a case-insensitive `name_contains`; `nth` takes the nth match (from 0),
  otherwise any match counts. Numbers compare as floats within 1e-9, strings after whitespace collapsing. `unknown`
  when `after` does not capture what the predicate needs (a `file_digest` on a web percept, `url_matches` with no
  `facts.url`, a secret field's value, `count_delta` with no `before`).
- `verify(step_predicates, goal, before, after, channel=...)` gives a `Verdict`: `failed` are the indexes (into the
  step predicates followed by the goal) that evaluated `fail`; the verdict is `fail` when any failed, else `unknown`
  when there is no predicate or any is `unknown`, else `pass`; `unexpected` counts the salient changes of
  `percept.diff(before, after)` that no predicate covers (a predicate selects the entity or names the fact; the change
  lies in the subtree of the operation's target through the `parent` chain; `facts.url` after `navigate`); `error =
  (len(failed) + unexpected) / (n_predicates + unexpected)`, 0.0 when both are 0, rounded to 4 places.
- `channel_for(op, predicates, env, available)` names the reader of the fresh observation, after the table of 7.7
  as ruling R-12 reads it: `independent` only for a read-back by another operation or channel (another level, the
  in-process file read, or a fresh look of a level that reads the place itself: a DOM, an accessibility tree, a
  screen); `same_channel` when the fresh observation is the acting cli or api level's, which carries the act's own
  answer (a command's output and exit status, a tool's answer). A predicate's `via` (a tool to re-read through) is
  not called by the loop, so it never makes a channel independent.
- `evidence(...)` (ruling R-12) says what one passed goal predicate rests on, a word of `vocab.EVIDENCE`, and
  `claim(...)` keeps it with its subject; `reads(op, env)` says whether an operation only reads the place.
- Ruling R-18 (lane N20): `relate(pred, now, base, first=..., objective=...)` evaluates one relation
  (predicates.RELATIONS) on what the loop read back itself (`Reads`: the files `read_files` read, the records a
  reading tool showed) and, for what a relation compares with the state before the acts, on the first look's listing
  (`first`, path -> digest) or the loop's reading before the acts (`base`). It returns (verdict, why, unchanged): a
  relation code cannot evaluate (a parameter the objective does not say, an input unread, unreadable, withheld or
  over the caps, no reading before the acts) is `unknown` with a vocab.NOT_CHECKED word, never `pass`; `unchanged`
  when what it read had not changed since before the acts (it then proves nothing about them). `relation_paths` says
  which files a relation reads now and before the acts; `answer_records` reads the records of a reading tool's
  answer from a fresh percept (a flagged or cut answer is never parsed). `evaluate` gives `unknown` for a relation:
  only `relate` has its inputs.
"""

from __future__ import annotations

import configparser
import csv
from dataclasses import dataclass, field
import errno
import hashlib
import io
import json
import math
import os
import posixpath
import re
import stat

from . import derived
from . import percept as pc
from . import predicates as pr
from .vocab import CHANNELS, EVIDENCE, NOT_CHECKED, VERDICTS

TOLERANCE = 1e-9
READ_TEXT_MAX = 2 ** 20                     # a file larger than this is digested but not searched for text
_TRUE = ("true", "1", "on", "yes")
_FALSE = ("false", "0", "off", "no")
_FACT_OF = {"url_matches": "url", "exit_status": "exit_status", "field_equals": "result", "file_exists": "files",
            "folder_exists": "files", "file_absent": "files", "file_digest": "files", "file_contains": "files"}


@dataclass(frozen=True)
class Verdict:
    verdict: str                 # VERDICTS
    failed: tuple[int, ...]      # indexes of predicates that evaluated `fail`
    unexpected: int              # salient changes not covered by the prediction
    error: float                 # prediction error, 0-1, 4 places
    channel: str                 # CHANNELS

    def __post_init__(self):
        if self.verdict not in VERDICTS or self.channel not in CHANNELS:
            raise ValueError("a verdict and a channel are vocab words")


@dataclass(frozen=True)
class Reader:
    """Who reads the fresh observation: `level` re-perceives (None for verify's own file read or for no reader)."""
    channel: str                 # CHANNELS
    level: str | None
    local_files: bool = False    # True: `read_files` is the independent reader


def _collapse(text: str) -> str:
    return " ".join(text.split())


def select(selector: dict, p: pc.Percept, *, ignore_nth: bool = False) -> list[pc.Entity]:
    """The entities of `p` the selector matches, in document order (one at most when `nth` is given)."""
    if "h" in selector:
        return [e for e in p.entities if e.h == selector["h"]]
    out = []
    for e in p.entities:
        if e.role != selector["role"]:
            continue
        if "name" in selector and e.name != selector["name"]:
            continue
        if "name_contains" in selector and selector["name_contains"].casefold() not in (e.name or "").casefold():
            continue
        out.append(e)
    if "nth" in selector and not ignore_nth:
        k = selector["nth"]
        return out[k:k + 1]
    return out


def _number(text: str) -> float | None:
    try:
        value = float(text.strip())
    except (ValueError, AttributeError):
        return None
    return value if math.isfinite(value) else None


def _equal_value(expected, actual: str | None) -> bool:
    if expected is None:
        return actual is None
    if actual is None:
        return False
    if isinstance(expected, bool):
        word = actual.strip().casefold()
        return word in (_TRUE if expected else _FALSE)
    if isinstance(expected, (int, float)):
        number = _number(actual)
        return number is not None and abs(number - float(expected)) <= TOLERANCE
    return _collapse(actual) == _collapse(expected)


def _equal_json(expected, actual) -> bool:
    numbers = (int, float)
    if isinstance(expected, bool) or isinstance(actual, bool):
        return type(expected) is type(actual) and expected == actual
    if isinstance(expected, numbers) and isinstance(actual, numbers):
        return abs(float(expected) - float(actual)) <= TOLERANCE
    if isinstance(expected, list) and isinstance(actual, list):
        return len(expected) == len(actual) and all(_equal_json(a, b) for a, b in zip(expected, actual))
    if isinstance(expected, dict) and isinstance(actual, dict):
        return expected.keys() == actual.keys() and all(_equal_json(expected[k], actual[k]) for k in expected)
    return type(expected) is type(actual) and expected == actual


_MISSING = object()
_PATH_STEP = re.compile(r"\.?([^.\[\]\s]+)|\[(\d+)\]")


def _at_path(value, path: str):
    for m in _PATH_STEP.finditer(path):
        key, index = m.group(1), m.group(2)
        if key is not None:
            if not isinstance(value, dict) or key not in value:
                return _MISSING
            value = value[key]
        else:
            i = int(index)
            if not isinstance(value, list) or i >= len(value):
                return _MISSING
            value = value[i]
    return value


def glob_match(pattern: str, text: str) -> bool:
    """`*` any run, `?` one character, everything else literal; the whole text must match. Iterative, no `re`: two
    pointers and the last `*` seen (a run of `*` is one), so a model's or a page's pattern costs at most
    len(pattern) * len(text) steps and never backtracks further (review M2)."""
    p, t, star, mark = 0, 0, -1, 0
    while t < len(text):
        if p < len(pattern) and pattern[p] == "*":
            while p < len(pattern) and pattern[p] == "*":
                p += 1
            star, mark = p, t
        elif p < len(pattern) and (pattern[p] == "?" or pattern[p] == text[t]):
            p, t = p + 1, t + 1
        elif star >= 0:
            mark += 1
            p, t = star, mark
        else:
            return False
    while p < len(pattern) and pattern[p] == "*":
        p += 1
    return p == len(pattern)


def _contains(haystack: str, needle: str, case: bool) -> bool:
    haystack, needle = _collapse(haystack), _collapse(needle)
    return needle in haystack if case else needle.casefold() in haystack.casefold()


def _file_verdict(pred: dict, after: pc.Percept, files: dict | None) -> str:
    path = pred["path"]
    name = pred["p"]
    if files is not None and path in files:
        read = files[path]
        if read == "outside":
            return "unknown"
        if name == "file_exists":
            return "pass" if read is not None else "fail"
        if name == "folder_exists":
            return "pass" if read is not None and read.get("dir") else "fail"
        if name == "file_absent":
            return "pass" if read is None else "fail"
        if read is None:
            return "fail"
        if name == "file_digest":
            if read.get("sha256") is None:
                return "fail"                                # a directory has no digest
            return "pass" if read["sha256"] == pred["sha256"] else "fail"
        if read.get("text") is None:
            return "fail" if read.get("dir") else "unknown"
        return "pass" if pred["text"] in read["text"] else "fail"
    listing = after.facts.get("files")
    if listing is None:
        return "unknown"
    if name == "file_exists":
        return "pass" if path in listing else "fail"
    if name == "folder_exists":
        return "pass" if listing.get(path) == "dir" else "fail"
    if name == "file_absent":
        return "pass" if path not in listing else "fail"
    if path not in listing:
        return "fail"
    if name == "file_digest":
        return "pass" if listing[path] == pred["sha256"] else "fail"
    entity = next((e for e in after.entities if e.role == "file" and e.name == path), None)
    if entity is None or entity.value is None:
        return "unknown"
    return "pass" if pred["text"] in entity.value else "fail"


def evaluate(pred: dict, before: pc.Percept | None, after: pc.Percept | None, *, files: dict | None = None) -> str:
    """`pass`, `fail` or `unknown` for one predicate on the fresh percept `after` (and `before` for `count_delta`).
    `files` is `read_files`'s independent read, when one was made."""
    pred = pr.parse(pred, literal=True)
    name = pred["p"]
    if after is None or name in pr.RELATIONS:          # a relation's inputs are the loop's read-back (`relate`)
        return "unknown"
    if name in pr.FILE_PREDICATES:
        return _file_verdict(pred, after, files)
    if name == "url_matches":
        url = after.facts.get("url")
        return "unknown" if not isinstance(url, str) else ("pass" if glob_match(pred["pattern"], url) else "fail")
    if name == "exit_status":
        status = after.facts.get("exit_status")
        if not isinstance(status, int) or isinstance(status, bool):
            return "unknown"
        return "pass" if status == pred["equals"] else "fail"
    if name == "field_equals":
        if "result" not in after.facts:
            return "unknown"
        found = _at_path(after.facts["result"], pred["path"])
        return "pass" if found is not _MISSING and _equal_json(pred["value"], found) else "fail"
    if name == "count_delta":
        if before is None:
            return "unknown"
        delta = len(select(pred["target"], after, ignore_nth=True)) - len(select(pred["target"], before,
                                                                                ignore_nth=True))
        return "pass" if delta == pred["delta"] else "fail"
    if name == "text_contains":
        case = pred.get("case", False)
        if pred["target"] == "page":
            pieces = [b.text for b in after.text]
            pieces += [s for e in after.entities for s in (e.name, e.value) if s is not None]
            return "pass" if any(_contains(s, pred["text"], case) for s in pieces) else "fail"
        found = select(pred["target"], after)
        pieces = [s for e in found for s in (e.name, e.value) if s is not None]
        return "pass" if any(_contains(s, pred["text"], case) for s in pieces) else "fail"
    found = select(pred["target"], after)
    if name == "exists":
        return "pass" if found else "fail"
    if name == "absent":
        return "fail" if found else "pass"
    if name == "state_has":
        return "pass" if any(pred["state"] in e.states for e in found) else "fail"
    if name == "value_equals":
        if not found:
            return "fail"
        readable = [e for e in found if "secret" not in e.states]
        if not readable:
            return "unknown"                                 # a secret field's value is never read
        return "pass" if any(_equal_value(pred["value"], e.value) for e in readable) else "fail"
    raise AssertionError(name)


def _ancestors(h: str, p: pc.Percept | None) -> set[str]:
    """`h` and its parent chain in `p` (cycles stop the walk)."""
    seen = {h}
    if p is None:
        return seen
    parents = {e.h: e.parent for e in p.entities}
    while parents.get(h) is not None and parents[h] not in seen:
        h = parents[h]
        seen.add(h)
    return seen


def _covered(change: pc.Change, preds, before, after, target: str | None, op: str | None) -> bool:
    if change.kind == "fact":
        if change.ref == "url" and op == "navigate":
            return True
        return any(_FACT_OF.get(p["p"]) == change.ref for p in preds)
    if change.kind == "text":
        return False                                         # a text block weighs 0.3: never salient
    if target is not None and target in _ancestors(change.ref, before) | _ancestors(change.ref, after):
        return True
    for p in preds:
        selector = p.get("target")
        if isinstance(selector, dict):
            if any(e.h == change.ref for q in (before, after) if q is not None for e in select(selector, q)):
                return True
        elif p["p"] in pr.FILE_PREDICATES and change.role == "file":
            # a file_* predicate selects the `file` entity named by its path
            if any(e.h == change.ref and e.name == p["path"]
                   for q in (before, after) if q is not None for e in q.entities):
                return True
    return False


def verify(step_predicates, goal, before: pc.Percept | None, after: pc.Percept | None, *, channel: str,
           target: str | None = None, op: str | None = None, files: dict | None = None) -> Verdict:
    """The verdict of one step (section 7.6). `target` and `op` are the operation's handle and kind, which bound what
    counts as an expected change; `files` is `read_files`'s independent read, when one was made."""
    if channel not in CHANNELS:
        raise ValueError(f"channel is one of {', '.join(CHANNELS)}")
    preds = [pr.parse(p, literal=True) for p in list(step_predicates) + list(goal)]
    verdicts = [evaluate(p, before, after, files=files) for p in preds]
    failed = tuple(i for i, v in enumerate(verdicts) if v == "fail")
    if failed:
        verdict = "fail"
    elif not preds or "unknown" in verdicts:
        verdict = "unknown"
    else:
        verdict = "pass"
    unexpected = 0
    if before is not None and after is not None:
        unexpected = sum(1 for c in pc.salient(pc.diff(before, after))
                         if not _covered(c, preds, before, after, target, op))
    denominator = len(preds) + unexpected
    error = round((len(failed) + unexpected) / denominator, 4) if denominator else 0.0
    return Verdict(verdict, failed, unexpected, error, channel)


def weakest(channels) -> str:
    """The weakest of the channels (independent > same_channel > none); `none` for no channel at all."""
    ranked = [CHANNELS.index(c) for c in channels]
    return CHANNELS[max(ranked)] if ranked else "none"


def channel_for(op, predicates, env, available) -> Reader:
    """The reader of the fresh observation after `op` (an Operation: `level`, `kind`) in `env` (an Environment:
    `kind`, `detail`), section 7.7. `available` holds the levels available and granted at `observe` in this environment
    (an `api` entry only when an `http_host` grant covers the page's URL)."""
    available = set(available)
    preds = [pr.parse(p, literal=True) for p in predicates]
    names = [p["p"] for p in preds]
    file_only = bool(preds) and all(n in pr.FILE_PREDICATES for n in names)
    no_files = not any(n in pr.FILE_PREDICATES for n in names)
    level, kind = op.level, env.kind
    if level == "input" and kind == "web" and "structure" in available:
        return Reader("independent", "structure")
    if level == "structure" and kind == "web":
        if file_only and "cli" in available:
            return Reader("independent", "cli")
        if preds and no_files and "api" in available:
            return Reader("independent", "api")
    if level in ("structure", "input") and kind == "desktop" and file_only and "cli" in available:
        return Reader("independent", "cli")
    if level == "cli" and kind in ("files", "terminal") and file_only:
        return Reader("independent", None, True)
    if level in LOOKING_LEVELS and kind in LOOKING_KINDS and level in available:
        return Reader("independent", level)          # a fresh look at the place is another operation than the act
    if level in available:
        return Reader("same_channel", level)
    return Reader("none", None)


# ---- ruling R-12: what a passed goal predicate rests on ------------------------------------------------------------
LOOKING_LEVELS = ("structure", "input", "vision")
LOOKING_KINDS = ("web", "desktop", "mobile")
READ_KINDS = ("read", "read_file", "list_dir", "mcp_list", "http_get", "locate", "focus", "pointer_move", "scroll")
# the operations whose answer a later look of their level shows (the api levels' last call, the cli level's last
# command and last file read): a predicate that passes only on that answer rests on that operation's word
ANSWER_KINDS = {"api": ("mcp_call", "http_get", "http_post", "http_put", "http_patch", "http_delete"),
                "cli": ("run", "read_file")}
_ANSWER_FACTS = ("result", "tool", "exit_status")
_ANSWER_ROLES = {"service": ("field", "status"), "terminal": ("stdout", "stderr", "status")}
_VALUE_PREDICATES = ("value_equals", "text_contains", "field_equals", "file_contains")


def reads(op, env) -> bool:
    """True when `op` only reads the place: an operation kind that reads, or an MCP call of a tool the owner's grant
    names `observe` (`tool_risks`). A command never counts as a read (what it does is the sandbox's, not a word)."""
    if op.kind in READ_KINDS:
        return True
    if op.kind == "mcp_call":
        risks = (env.detail or {}).get("tool_risks") or {}
        return isinstance(risks, dict) and risks.get((op.args or {}).get("tool")) == "observe"
    return False


@dataclass(frozen=True)
class _View:
    """A percept's fresh parts only: what `evaluate` reads (entities, text, facts), the last operation's answer left
    out."""
    entities: tuple
    text: tuple
    facts: dict


def without_answer(p: pc.Percept):
    """`p` without the parts that carry the level's last operation's answer: in a `service` percept the call's result
    (facts `result`, `tool`; `field` and `status` entities; every text block but the tools' descriptions), in a
    `terminal` percept the command's output (`stdout`, `stderr`, `status`, `exit_status`, its text blocks), in a
    `files` percept the last file read's text blocks. A web, desktop or phone percept is all a fresh look."""
    if p is None or p.env_kind not in ("service", "terminal", "files"):
        return p
    roles = _ANSWER_ROLES.get(p.env_kind, ())
    keep_text = ()
    if p.env_kind == "service":
        server = p.facts.get("server") or ""
        tools = [e.name[len(server) + 1:] for e in p.entities if e.role == "tool" and e.name
                 and e.name.startswith(server + ".")]
        described = {pc.handle("service", f"tool:{name}#description") for name in tools}
        keep_text = tuple(b for b in p.text if b.h in described)
    return _View(tuple(e for e in p.entities if e.role not in roles), keep_text,
                 {k: v for k, v in p.facts.items() if k not in _ANSWER_FACTS})


def _text_of(value) -> str | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float, str)):
        return _collapse(str(value)).casefold()
    return None


def composed(pred: dict, written: dict, objective: str) -> bool:
    """True when what `pred` confirms is only text the model composed and an act wrote (`written`: {"paths": paths
    written with such text, "texts": the literals}) and not the owner's own words (`objective`)."""
    pred = pr.parse(pred, literal=True)
    name = pred["p"]
    said = _collapse(objective or "").casefold()
    paths = {os.path.normpath(x) for x in written.get("paths") or ()}
    if name in ("file_exists", "file_digest") and os.path.normpath(pred["path"]) in paths:
        return True
    if name not in _VALUE_PREDICATES:
        return False
    value = _text_of(pred.get("text", pred.get("value")))
    if name == "file_contains" and os.path.normpath(pred["path"]) in paths:
        return value is None or value not in said
    if not value or value in said:
        return False
    return any(value in _collapse(t).casefold() for t in written.get("texts") or () if isinstance(t, str))


def evidence(pred: dict, after: pc.Percept, *, files: dict | None = None, first: pc.Percept | None = None,
             answer_read: bool = False, written: dict | None = None, objective: str = "") -> str:
    """What a goal predicate that passed on `after` (with `files`) rests on (`vocab.EVIDENCE`): `acknowledged` when
    it passes only on the level's last answer and that answer is a changing operation's (`answer_read` False);
    `unchanged` when it already passed on the first look `first`; `composed` when it confirms only text the model
    composed and an act wrote; else `read_back`."""
    if evaluate(pred, None, without_answer(after), files=files) != "pass" and not answer_read:
        return "acknowledged"
    if first is not None and evaluate(pred, None, first) == "pass":
        return "unchanged"
    if composed(pred, written or {}, objective):
        return "composed"
    return "read_back"


def subject(pred: dict) -> str:
    """The thing a predicate is about, in its own words: a path, a selector's name or role, a JSON path, `page`."""
    pred = pr.parse(pred, literal=True)
    if pred["p"] in _SUBJECT_OF:
        return str(pred.get(_SUBJECT_OF[pred["p"]]) or "the only record")
    if "path" in pred:
        return str(pred["path"])
    target = pred.get("target")
    if isinstance(target, dict):
        return str(target.get("name") or target.get("name_contains") or target.get("role") or "the control")
    if target == "page":
        return "the page"
    return pred["p"]


def claim(pred: dict, evidence_word: str) -> dict:
    """One line of what the final check read: the predicate's name, its subject, its expected value (when it has
    one) and its evidence word."""
    if evidence_word not in EVIDENCE:
        raise ValueError("evidence is a vocab word")
    parsed = pr.parse(pred, literal=True)
    value = parsed.get("text", parsed.get("value", parsed.get("pattern")))
    if parsed["p"] in _VALUE_OF:
        value = parsed.get(_VALUE_OF[parsed["p"]])
        value = ("on" if value else "off") if isinstance(value, bool) else value
    shown = str(value)[:80] if isinstance(value, (str, int, float)) and not isinstance(value, bool) else None
    return {"p": parsed["p"], "subject": subject(parsed)[:80], "value": shown, "evidence": evidence_word}


# ---- ruling R-18: relations, checked by code on what the loop read back -------------------------------------------
_SUBJECT_OF = {"moved": "to", "copied": "to", "moved_each": "folder", "record_holds": "record", "record_appended": "record",
               "record_absent": "record"}
_VALUE_OF = {"moved": "from", "copied": "from", "same_text": "text", "counted": "word", "column_of": "column", "ini_value": "value",
             "record_holds": "value", "record_appended": "text"}
_SOURCED = ("counted", "rows_as_json", "column_of")         # a source the acts must leave as the first look saw it
_IN_PLACE = ("sorted_unique", "unique_in_order")            # the result may be written over its own source
_HEX = re.compile(r"[0-9a-f]{64}")
# P4-3: words of a request that ask for each line once (sorted_unique, unique_in_order drop the repeats)
_ONCE = re.compile(r"(?<![^\W_])(?:unique|once|duplicates?|duplicated|repeat(?:s|ed)?|doubles?|dedupe|deduplicate|"
                   r"distinct)(?![^\W_])", re.IGNORECASE)
_ON = ("on", "enable", "enabled", "true", "yes")
_OFF = ("off", "disable", "disabled", "false", "no")
ALL = "*"                                                   # Reads.records key of a call that lists every record


@dataclass(frozen=True)
class Reads:
    """What one read-back read (R-18). `files`: read_files' map of the paths read (None: no file read was made);
    `records`: ALL -> the records a listing call showed, or a casefolded title -> the records a call that reads one
    showed (empty when the server answered that there is none); `why`: "files", ALL or a title -> the NOT_CHECKED word
    of a read that was not made or not usable."""
    files: dict | None = None
    records: dict = field(default_factory=dict)
    why: dict = field(default_factory=dict)


def _bounded(needle, haystack: str, *, fold: bool) -> bool:
    """Whether `needle` occurs in `haystack` (whitespace collapsed), with no letter or digit on either side."""
    if not isinstance(needle, str) or not needle.strip():
        return False
    a, b = _collapse(needle), _collapse(haystack or "")
    if fold:
        a, b = a.casefold(), b.casefold()
    return re.search(rf"(?<![^\W_]){re.escape(a)}(?![^\W_])", b) is not None


def said_path(path: str, objective: str, listing: dict | None = None) -> bool:
    """A path the owner's words name (the whole path, or each of its parts as written) or the first look listed."""
    norm = posixpath.normpath(path)
    if norm == "." or listing and norm in listing:              # the place itself, which every request is about
        return True
    return _bounded(path, objective, fold=False) or all(_bounded(part, objective, fold=False)
                                                        for part in norm.split("/"))


def _said_value(value, objective: str) -> bool:
    if isinstance(value, bool):
        return any(_bounded(w, objective, fold=True) for w in (_ON if value else _OFF))
    if isinstance(value, (int, float)):
        texts = {str(value)} | ({str(int(value))} if float(value).is_integer() else set())
        return any(_bounded(t, objective, fold=False) for t in texts)
    return isinstance(value, str) and _bounded(value, objective, fold=True)


def _norm(path: str) -> str:
    return posixpath.normpath(path)


def _subjects(pred: dict, listing: dict, objective: str) -> list:
    """moved_each: (path, where the transform puts it) of each file directly in the folder at the first look."""
    folder = _norm(pred["folder"])
    folder = "" if folder == "." else folder
    ending = pred.get("ending")
    out = []
    for rel, digest in sorted(listing.items()):
        if posixpath.dirname(rel) != folder or not _HEX.fullmatch(str(digest)):
            continue
        if ending is not None and not posixpath.basename(rel).endswith(ending):
            continue
        dest = derived.derive(pred["transform"], rel, objective)
        if dest is not None:
            out.append((rel, dest))
    return out


def relation_paths(pred: dict, listing: dict | None, objective: str) -> tuple[set, set]:
    """(paths a relation reads after the acts, paths it reads before them) of a files relation; two empty sets for
    any other predicate."""
    name = pred["p"]
    if name in ("moved", "copied"):
        return {_norm(pred["from"]), _norm(pred["to"])}, set()
    if name == "moved_each":
        found = _subjects(pred, listing or {}, objective)
        return {p for pair in found for p in pair}, set()
    if name == "same_text":
        return {_norm(pred["path"])}, set()
    if name in _SOURCED:
        return {_norm(pred["path"]), _norm(pred["source"])}, set()
    if name in _IN_PLACE:
        path, source = _norm(pred["path"]), _norm(pred["source"])
        return {path, source}, ({source} if source == path else set())
    if name == "ini_value":
        return {_norm(pred["path"])}, {_norm(pred["path"])}
    return set(), set()


def _entry(reads: Reads | None, path: str):
    """(the read of `path`, None) or (None, the NOT_CHECKED word); the read is None for an absent path."""
    if reads is None or reads.files is None:
        return None, (reads.why.get("files") if reads is not None else None) or "not_read"
    path = _norm(path)
    if path not in reads.files:
        return None, "not_read"
    found = reads.files[path]
    if found == "outside":
        return None, "unreadable"
    return found, None


def _text(reads, path):
    """(text, None), or (None, a verdict word or a NOT_CHECKED word): `fail` for an absent file."""
    found, why = _entry(reads, path)
    if why is not None:
        return None, why
    if found is None or found.get("dir"):
        return None, "fail"
    if found.get("text") is None:
        return None, "too_large" if (found.get("size") or 0) > READ_TEXT_MAX else "unreadable"
    return found["text"], None


def _same_as_first(paths, reads: Reads, first: dict) -> bool:
    """Whether every path read now is as the first look listed it (absent stays absent)."""
    for path in paths:
        found = reads.files.get(_norm(path)) if reads.files is not None else None
        was = first.get(_norm(path))
        now = None if found in (None, "outside") else "dir" if found.get("dir") else found.get("sha256")
        if now != was:
            return False
    return True


def _lines(text: str) -> list:
    return [line.rstrip("\r") for line in text.replace("\r\n", "\n").split("\n")]


def _rows(text: str):
    """The CSV rows of `text` as {header: cell}, or None when it has no header or a ragged row."""
    try:
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)
    except csv.Error:
        return None
    if not reader.fieldnames or any(None in r or any(v is None for v in r.values()) for r in rows):
        return None
    return rows


def _cell_equal(value, cell: str) -> bool:
    """A JSON value is the CSV cell: the same string, or a number written as the cell is (12 for "12", never 12.0)."""
    if isinstance(value, str):
        return value == cell
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return json.dumps(value) == cell
    return False


def _ini(text: str):
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(text)
    except (configparser.Error, ValueError):
        return None
    return {(s, k): v for s in parser.sections() for k, v in parser.items(s, raw=True)}


def asks_once(objective: str) -> str:
    """The words of a request that ask for each line once ("" when it has none)."""
    return " ".join(_ONCE.findall(objective or ""))


def _files_relation(name: str, pred: dict, now: Reads, base: Reads | None, first: dict | None, objective: str):
    """(verdict, why, unchanged) of a files relation (see `relate`)."""
    paths = [pred[k] for k in ("from", "to", "path", "source", "folder") if k in pred]
    listing = first or {}
    if not all(said_path(p, objective, listing) for p in paths):
        return "unknown", "not_said", False
    for key in ("word", "column", "section", "key", "value", "ending"):
        if key in pred and not _bounded(pred[key], objective, fold=key not in ("word", "ending")) \
                and not (key == "column" and _bounded(pred[key] + "s", objective, fold=True)):   # "the emails"
            return "unknown", "not_said", False
    if name == "same_text" and not _bounded(pred["text"], objective, fold=False):
        return "unknown", "not_said", False
    if first is None and name in ("moved", "copied", "moved_each") + _SOURCED + _IN_PLACE:
        return "unknown", "no_baseline", False
    now_paths, _base_paths = relation_paths(pred, first, objective)
    if name in ("moved", "copied"):
        was = listing.get(_norm(pred["from"]))
        if not _HEX.fullmatch(str(was)):
            return "unknown", "unreadable", False
        src, why = _entry(now, pred["from"])
        dst, why2 = _entry(now, pred["to"])
        if why or why2:
            return "unknown", why or why2, False
        ok = dst is not None and not dst.get("dir") and dst.get("sha256") == was and (
            src is None if name == "moved" else src is not None and src.get("sha256") == was)
        return ("pass" if ok else "fail"), None, False
    if name == "moved_each":
        parsed = derived.parse(pred["transform"])
        if parsed is None:
            return "unknown", "not_parsed", False
        if parsed[1] is not None and not derived.in_objective(parsed[1], objective):
            return "unknown", "not_said", False
        found = _subjects(pred, listing, objective)
        if not found:
            return "unknown", "nothing", False
        for src, dest in found:
            gone, why = _entry(now, src)
            there, why2 = _entry(now, dest)
            if why or why2:
                return "unknown", why or why2, False
            if gone is not None or there is None or there.get("dir") or there.get("sha256") != listing[src]:
                return "fail", None, False
        return "pass", None, False
    if name in _SOURCED or (name in _IN_PLACE and _norm(pred["source"]) != _norm(pred["path"])):
        source, why = _entry(now, pred["source"])
        if why:
            return "unknown", why, False
        was = listing.get(_norm(pred["source"]))
        if source is None or source.get("dir") or source.get("sha256") != was:
            return "unknown", "input_changed", False
    if name == "same_text":
        text, why = _text(now, pred["path"])
        if why:
            return ("fail", None, False) if why == "fail" else ("unknown", why, False)
        ok = text.replace("\r\n", "\n").rstrip("\n") == pred["text"].rstrip("\n")
        return ("pass" if ok else "fail"), None, _same_as_first(now_paths, now, listing) if first else False
    if name == "ini_value":
        before, why = _text(base, pred["path"])
        if why:
            return "unknown", ("no_baseline" if why in ("not_read", "fail") else why), False
    elif name in _IN_PLACE and _norm(pred["source"]) == _norm(pred["path"]):
        before, why = _text(base, pred["source"])
        if why:
            return "unknown", ("no_baseline" if why in ("not_read", "fail") else why), False
    else:
        before, why = (_text(now, pred["source"]) if "source" in pred else (None, None))
        if why:
            return "unknown", ("unreadable" if why == "fail" else why), False
    out, why = _text(now, pred["path"])
    if why == "fail":
        return "fail", None, False
    if why:
        return "unknown", why, False
    unchanged = _same_as_first(now_paths, now, listing) if first is not None else out == before
    if name == "ini_value":
        was, now_ini = _ini(before), _ini(out)
        if was is None:
            return "unknown", "not_parsed", False
        if now_ini is None:
            return "fail", None, False
        key = (pred["section"], pred["key"].lower())
        rest = {k: v for k, v in now_ini.items() if k != key}
        ok = now_ini.get(key) == pred["value"] and rest == {k: v for k, v in was.items() if k != key}
        return ("pass" if ok else "fail"), None, was.get(key) == pred["value"] and was == now_ini
    if name == "counted":
        said = out.strip()
        if not re.fullmatch(r"[0-9]{1,12}", said):
            return "fail", None, False
        count = sum(1 for line in _lines(before) if pred["word"] in line)
        return ("pass" if int(said) == count else "fail"), None, unchanged
    if name in _IN_PLACE:
        kept = [line for line in _lines(before) if line.strip()]
        if len(set(kept)) < len(kept) and not _ONCE.search(objective or ""):
            # security re-review P4-3: the source has repeated lines and the request does not ask them dropped
            return "unknown", "drops_repeats", False
        # Day 1 (LIVE-01): "keep the order" is the lines each once in the order they first came, never a sort
        want = sorted(set(kept)) if name == "sorted_unique" else list(dict.fromkeys(kept))
        got = _lines(out)
        while got and got[-1] == "":
            got.pop()
        return ("pass" if got == want else "fail"), None, unchanged and before == out
    rows = _rows(before)
    if rows is None:
        return "unknown", "not_parsed", False
    if name == "rows_as_json":
        try:
            value = json.loads(out)
        except ValueError:
            return "fail", None, False
        ok = isinstance(value, list) and len(value) == len(rows) and all(
            isinstance(v, dict) and set(v) == set(r) and all(_cell_equal(v[k], r[k]) for k in r)
            for v, r in zip(value, rows))
        return ("pass" if ok else "fail"), None, unchanged
    header = [h for h in rows[0]] if rows else []
    columns = [h for h in header if h == pred["column"]] or \
        [h for h in header if h.casefold() == pred["column"].casefold()]
    if len(columns) != 1:
        return "unknown", ("ambiguous" if columns else "nothing"), False
    got = [line.strip() for line in _lines(out)]
    while got and got[-1] == "":
        got.pop()
    ok = got == [r[columns[0]].strip() for r in rows]
    return ("pass" if ok else "fail"), None, unchanged


def _words(text: str) -> set:
    return set(re.findall(r"[^\W_]+", text.casefold()))


def _titled(rec: dict, title: str) -> bool:
    want = _collapse(title).casefold()
    return any(isinstance(v, str) and _collapse(v).casefold() == want for v in rec.values())


def record_key(title: str) -> str:
    """The Reads.records key of a call that read the record with this title."""
    return _collapse(title).casefold()


# ---- v1 N1: the false-completion rule (spec-v1 section 5): nothing outside the goal changed in the granted place ----
OTHERS_SHOWN = 8                           # the other changes a report names (the rest are counted)
RECORD_SHOWN = 80                          # characters of a record's canonical JSON that name it


def other_files(first: dict, last: dict, goal, objective: str, allowed, *, cut: bool = False) -> list[str]:
    """The paths that differ between the first look's listing and the final one (path -> digest, `dir`, `link`) and
    that the goal does not name: `allowed` are the paths the caller gives the goal (nervous/loop.py: `trials._paths`,
    each named path, its folders and what each relation reads after the acts, as the skill trials compare), and
    whatever lies inside a named path itself (a folder moved or removed whole) is allowed too. `cut`: a listing was cut
    at its limit, so only the paths both listings show are compared (one present in only one may lie past the cut);
    finding none then proves nothing, and the caller says the place was not compared (loop.other_changes, v1 F1)."""
    allowed = set(allowed)
    named = set()
    for g in goal:
        if g["p"] in pr.FILE_PREDICATES:
            named.add(_norm(g["path"]))
        elif g["p"] in pr.RELATIONS:
            named |= relation_paths(g, first, objective)[0]
    keys = (set(first) & set(last)) if cut else (set(first) | set(last))
    changed = sorted(rel for rel in keys if first.get(rel) != last.get(rel))
    return [rel for rel in changed if rel not in allowed and not any(rel.startswith(n + "/") for n in named)]


def other_records(before: list, after: list, goal) -> tuple[list[str] | None, str | None]:
    """(the records that changed between two listings of every record and carry none of the goal's record titles,
    each named by its canonical JSON cut to RECORD_SHOWN characters; None) or (None, the NOT_CHECKED word) when it
    cannot be told: a record relation of the goal names no record (`ambiguous`). Records are paired by an `id` every
    record carries once; else compared as a multiset (a changed record is then its old and its new form)."""
    titles = []
    for g in goal:
        if g["p"] in pr.RECORD_RELATIONS:
            if not isinstance(g.get("record"), str) or not g["record"].strip():
                return None, "ambiguous"
            titles.append(g["record"])

    def ours(rec) -> bool:
        return isinstance(rec, dict) and any(_titled(rec, t) for t in titles)

    def text(rec) -> str:
        return json.dumps(rec, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)

    ids = [r.get("id") for r in before + after if isinstance(r, dict)]
    paired = all(isinstance(i, (str, int)) and not isinstance(i, bool) for i in ids) \
        and len(set(r["id"] for r in before)) == len(before) and len(set(r["id"] for r in after)) == len(after)
    out = []
    if paired:
        old, new = {r["id"]: r for r in before}, {r["id"]: r for r in after}
        for key in sorted(set(old) | set(new), key=str):
            a, b = old.get(key), new.get(key)
            if a != b and not (ours(a) or ours(b)):
                out.append(text(b if b is not None else a)[:RECORD_SHOWN])
        return out, None
    counts: dict[str, int] = {}
    for rec in before:
        counts[text(rec)] = counts.get(text(rec), 0) + 1
    for rec in after:
        counts[text(rec)] = counts.get(text(rec), 0) - 1
    shown = {text(r): r for r in before + after}
    return [k[:RECORD_SHOWN] for k, n in sorted(counts.items()) if n and not ours(shown[k])], None


def found_records(reads: Reads | None, title: str | None):
    """v1 N1 (spec-v1 N-d): `_found` for the loop's check that a record the request names is there before any act."""
    return _found(reads, title)


def _found(reads: Reads | None, title: str | None):
    """(the records that carry the title, None) or (None, the NOT_CHECKED word); with no title, every record of a
    listing call."""
    if reads is None:
        return None, "no_baseline"
    if ALL in reads.records:
        listed = reads.records[ALL]
        return ([r for r in listed if title is None or _titled(r, title)]), None
    key = record_key(title) if title is not None else None
    if key is not None and key in reads.records:
        return list(reads.records[key]), None
    return None, reads.why.get(key) or reads.why.get(ALL) or "not_read"


def _keys(rec: dict, phrase: str) -> list:
    """The record's keys the owner's phrase names: those whose words all occur in it, the most words first."""
    said = _words(phrase)
    fits = [(len(_words(k.replace("_", " ").replace("-", " "))), k) for k in rec
            if _words(k.replace("_", " ").replace("-", " ")) and _words(k.replace("_", " ").replace("-", " ")) <= said]
    best = max((n for n, _k in fits), default=0)
    return [k for n, k in fits if n == best]


def _same(actual, expected) -> bool:
    if isinstance(expected, bool):
        if isinstance(actual, bool):
            return actual is expected
        return isinstance(actual, str) and actual.strip().casefold() in (_ON if expected else _OFF)
    if isinstance(expected, (int, float)):
        if isinstance(actual, bool):
            return False
        number = actual if isinstance(actual, (int, float)) else _number(actual) if isinstance(actual, str) else None
        return number is not None and abs(float(number) - float(expected)) <= TOLERANCE
    if not isinstance(expected, str):
        return actual is None and expected is None
    if isinstance(actual, bool):
        return expected.strip().casefold() in (_ON if actual else _OFF)
    if isinstance(actual, (int, float)):
        number = _number(expected)
        return number is not None and abs(float(actual) - number) <= TOLERANCE
    return isinstance(actual, str) and _collapse(actual).casefold() == _collapse(expected).casefold()


def _record_relation(name: str, pred: dict, now: Reads, base: Reads | None, objective: str):
    """(verdict, why, unchanged) of a record relation (see `relate`)."""
    title = pred.get("record")
    if title is not None and not _bounded(title, objective, fold=True):
        return "unknown", "not_said", False
    if "field" in pred and not _bounded(pred["field"], objective, fold=True):
        return "unknown", "not_said", False
    if name == "record_holds" and not _said_value(pred["value"], objective):
        return "unknown", "not_said", False
    if name == "record_appended" and not _bounded(pred["text"], objective, fold=False):
        return "unknown", "not_said", False
    if name == "record_absent":
        if ALL not in now.records:
            return "unknown", now.why.get(ALL) or "no_reader", False
        matches, _why = _found(now, title)
        if matches:
            return "fail", None, False
        was, why = _found(base, title) if base is not None and ALL in base.records else (None, "no_baseline")
        if was is None:
            return "unknown", why, False
        return "pass", None, not was
    matches, why = _found(now, title)
    if matches is None:
        return "unknown", why, False
    if title is None and len(matches) != 1:
        return "unknown", "ambiguous", False
    if len(matches) > 1:
        return "unknown", "ambiguous", False
    if not matches:
        return "fail", None, False
    rec = matches[0]
    was_found, why = _found(base, title)
    if was_found is None:
        return "unknown", why if why != "not_read" else "no_baseline", False
    if len(was_found) > 1 or (title is None and len(was_found) != 1):
        return "unknown", "ambiguous", False
    was = was_found[0] if was_found else None
    if name == "record_appended":
        keys = _keys(rec, pred["field"])
        if len(keys) != 1:
            return "unknown", "ambiguous" if keys else "nothing", False
        if was is None:
            return "fail", None, False
        after, before = rec.get(keys[0]), was.get(keys[0])
        if not isinstance(after, str) or not isinstance(before, (str, type(None))):
            return "fail", None, False
        before, text = (before or "").rstrip(), pred["text"].strip()
        ok = after.startswith(before) and after.rstrip().endswith(text)
        return ("pass" if ok else "fail"), None, ok and after.rstrip() == before
    if "field" in pred:
        keys = _keys(rec, pred["field"])
        if len(keys) != 1:
            return "unknown", "ambiguous" if keys else "nothing", False
    else:
        keys = list(rec)
    holding = [k for k in keys if _same(rec.get(k), pred["value"])]
    if not holding:
        return "fail", None, False
    unchanged = was is not None and all(_same(was.get(k), pred["value"]) for k in holding)
    return "pass", None, unchanged


def relate(pred: dict, now: Reads, base: Reads | None = None, *, first: dict | None = None,
           objective: str = "") -> tuple[str, str | None, bool]:
    """(verdict, why, unchanged) of one relation (predicates.RELATIONS; module doc). `now`: the read-back after the
    acts; `base`: the loop's reading before them (None: none was made); `first`: the first look's listing (path ->
    digest, `dir`, `link`) of a files place; `objective`: the owner's words, which every string argument must say.
    `why` is a vocab.NOT_CHECKED word when the verdict is `unknown`, else None."""
    pred = pr.parse(pred, literal=True)
    name = pred["p"]
    if name not in pr.RELATIONS:
        raise ValueError("relate evaluates the relations only")
    if name in pr.RECORD_RELATIONS:
        out = _record_relation(name, pred, now, base, objective)
    else:
        out = _files_relation(name, pred, now, base, first, objective)
    if out[0] == "unknown" and out[1] not in NOT_CHECKED:
        return "unknown", "not_read", False
    return out[0], out[1] if out[0] == "unknown" else None, bool(out[2]) and out[0] == "pass"


def unsaid(pred: dict, objective: str, listing: dict | None = None) -> str | None:
    """Day 1 package 5: the first argument of `pred` that the request does not say, or None. A path is said as
    `said_path` reads it; the words of a relation as `relate` reads them (so a relation that passes this is never
    `not_said` there); a file predicate's text as the request writes it. A check proposed from the request alone
    (nervous/typed.py) names only what the request says."""
    name = pred["p"]
    for key in ("from", "to", "path", "source", "folder"):
        if key in pred and isinstance(pred[key], str) and not said_path(pred[key], objective, listing or {}):
            return key
    if name in pr.RECORD_RELATIONS:
        for key in ("record", "field"):
            if pred.get(key) is not None and not _bounded(pred[key], objective, fold=True):
                return key
        if name == "record_holds" and not _said_value(pred["value"], objective):
            return "value"
        return "text" if name == "record_appended" and not _bounded(pred["text"], objective, fold=False) else None
    for key in ("word", "column", "section", "key", "value", "ending"):
        if key in pred and not _bounded(pred[key], objective, fold=key not in ("word", "ending")) \
                and not (key == "column" and _bounded(pred[key] + "s", objective, fold=True)):
            return key
    if name in ("same_text", "file_contains") and not _bounded(pred["text"], objective, fold=False):
        return "text"
    return None


def answer_records(p, tool: str) -> tuple[list | None, str | None]:
    """(the records, None) of a reading tool's answer as the fresh percept `p` shows it, or (None, the NOT_CHECKED
    word): the answer must be that tool's; a flagged block is withheld; a block cut at the percept's cap is not
    parsed; one JSON object is one record, a list of objects is every record."""
    if p is None or p.facts.get("tool") != tool:
        return None, "not_read"
    value = p.facts.get("result")
    if value is None:
        flagged = set(p.flags.get("injection") or ())
        held = {b.h: b for b in p.text}
        blocks = [held[h] for i in range(pc.MAX_TEXT) if (h := pc.handle(p.env_kind, f"result#{i}")) in held]
        if not blocks:
            return None, "not_read"
        if any(b.h in flagged or b.flagged for b in blocks):
            return None, "withheld"
        if len(blocks) != 1:
            return None, "not_parsed"
        if len(blocks[0].text) >= pc.MAX_VALUE:
            return None, "too_large"
        try:
            value = json.loads(blocks[0].text)
        except ValueError:
            return None, "not_parsed"
    if isinstance(value, dict):
        return [value], None
    if isinstance(value, list) and all(isinstance(v, dict) for v in value):
        return list(value), None
    return None, "not_parsed"


def read_files(root: str, paths) -> dict:
    """The in-process read of `paths` (relative to `root`) that verifies `file_*` predicates without running the
    command again: path -> None (absent), "outside" (resolves outside the root, so never read), or {"sha256", "text",
    "dir", "size"} (the digest of a regular file, its UTF-8 text up to READ_TEXT_MAX, `dir` for a directory, the
    file's size in bytes).
    The walk starts at the root's descriptor and opens one component at a time with O_NOFOLLOW (as the cli level's
    `_walk_to`), so a link anywhere on the way, even one to a file inside, is "outside" and never read through, and
    nothing swapped in after a check can be followed (review L5); anything not a folder or a regular file is None."""
    out = {}
    try:
        top = os.open(root, _DIR_FLAGS)
    except (FileNotFoundError, NotADirectoryError):
        return {rel: None for rel in paths}
    try:
        for rel in paths:
            out[rel] = _read_one(top, rel)
    finally:
        os.close(top)
    return out


_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC
_NOFOLLOW_DIR = _DIR_FLAGS | os.O_NOFOLLOW
_NOFOLLOW_FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC


def _kind(fd: int, name: str) -> str:
    """What `name` in the folder `fd` is, links not followed: link, dir, file, other or absent (as is a name longer than
    the file system can hold: nothing has it)."""
    try:
        mode = os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode
    except (FileNotFoundError, NotADirectoryError):
        return "absent"
    except OSError as error:
        if error.errno == errno.ENAMETOOLONG:
            return "absent"
        raise
    return ("link" if stat.S_ISLNK(mode) else "dir" if stat.S_ISDIR(mode) else "file" if stat.S_ISREG(mode)
            else "other")


def _read_one(top: int, rel):
    norm = os.path.normpath(rel) if isinstance(rel, str) and rel else os.curdir
    if not isinstance(rel, str) or os.path.isabs(norm) or norm == os.pardir or norm.startswith(os.pardir + os.sep):
        return "outside"
    parts = [] if norm == os.curdir else norm.split(os.sep)
    current = os.dup(top)
    try:
        for part in parts[:-1]:
            try:
                nxt = os.open(part, _NOFOLLOW_DIR, dir_fd=current)
            except OSError:
                kind = _kind(current, part)
                if kind == "dir":                        # a folder that cannot be opened: not ours to judge
                    raise
                return "outside" if kind == "link" else None     # a link, or a file or nothing on the way
            os.close(current)
            current = nxt
        if not parts:
            fd = os.dup(current)
        else:
            kind = _kind(current, parts[-1])
            if kind != "file" and kind != "dir":
                return "outside" if kind == "link" else None
            try:
                fd = os.open(parts[-1], _NOFOLLOW_FILE, dir_fd=current)
            except OSError as error:
                if error.errno == errno.ELOOP:           # swapped for a link since the look
                    return "outside"
                if error.errno in (errno.ENOENT, errno.ENOTDIR):
                    return None
                raise
    finally:
        os.close(current)
    try:
        info = os.fstat(fd)
        if stat.S_ISDIR(info.st_mode):
            return {"sha256": None, "text": None, "dir": True}
        if not stat.S_ISREG(info.st_mode):
            return None
        digest, size = hashlib.sha256(), 0
        head = bytearray()
        with os.fdopen(os.dup(fd), "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 16), b""):
                digest.update(chunk)
                size += len(chunk)
                if size <= READ_TEXT_MAX:
                    head.extend(chunk)
    finally:
        os.close(fd)
    text = None
    if size <= READ_TEXT_MAX:
        try:
            text = bytes(head).decode("utf-8")
        except UnicodeDecodeError:
            text = None
    return {"sha256": digest.hexdigest(), "text": text, "dir": False, "size": size}


# ---- Day 1 package 4 (UAT-06, LIVE-01): "checked" only when every part of the request is covered by a check -----------
# A passed goal covers the words of its own arguments (paths, texts, titles, fields, values) and the words of what its
# predicate checks (COVER_WORDS). Every other word of the request is one code cannot tell is no condition, unless it
# is one of the words that carry none (NO_CONDITION: articles, pronouns, the plain verbs of acting, polite words, the
# names of kinds of things). A word of KEPT_WORDS ("keep it in the same place", "leave the rest alone") is covered
# when the whole place was listed before and after and nothing else changed. An example ("like 2027-06") is no
# condition. What is left is said, clause by clause in the request's own words, as not checked.
NO_CONDITION = frozenset("""
a an the this that these those it its them they their there here my me i you your we our us mine own
in into inside to from of for on at by with within as onto about out up down over under next beside
and or but so then also too afterwards
is are was were be been being am do does did s d ll re ve m can could would should will shall
may might must need needs want wants wanted
please thanks thank kindly now again anymore any more longer ok okay hey hi
what which who whose
file files folder folders directory dir document documents doc docs item items contact contacts ticket tickets
entry entries record records thing things stuff workspace place list booking bookings reservation reservations
appointment appointments event events task tasks
create creating make making add write save edit change update set rename move organize organise tidy clean
convert fill enter type run execute put turn insert paste delete remove erase trash replace append extract get give
take store call called named name new go
open press click tap form forms page pages button buttons screen app site website tab
""".split())
COVER_WORDS = {
    "file_exists": "exist there make create new save",
    "folder_exists": "exist there make create new",
    "file_absent": "delete remove erase trash gone away rid wipe clean drop permanently permanent good",
    "file_digest": "exact exactly same content contents copy",
    "file_contains": "contain hold with content contents text include copy",
    "same_text": "exact exactly only just text content contents contain hold say word copy",
    "moved": "move rename put place gone",
    "copied": "copy duplicate backup",
    "moved_each": "move every each all rename sort organize organise subfolder subfolders",
    "counted": "count number how many line lines contain containing occurrence occurrences",
    "sorted_unique": "sort sorted alphabetical alphabetically alphabet ascending line lines unique once only "
                     "duplicate duplicates repeat repeated double dedupe deduplicate each every drop remove delete rid",
    "unique_in_order": "line lines unique once only duplicate duplicates repeat repeated double dedupe deduplicate "
                       "each every order keep same first appear came sequence drop remove delete rid",
    "rows_as_json": "json list object objects row rows column columns key keys keyed header one per each table csv "
                    "array",
    "column_of": "column line lines one per each own order same keep list address addresses value values",
    "ini_value": "setting settings section key value under config configuration option",
    "record_holds": "field value on off enable disable enabled disabled true false yes no mark tick untick status "
                    "should be group groups category categories tag tags label labels",
    "record_appended": "end append add after sentence text note notes keep last",
    "record_absent": "delete remove gone erase drop rid",
}
TRANSFORM_WORDS = {"month_folder": "month months monthly by date", "swap_extension": "extension end ending instead",
                   "lowercase": "lowercase lower case small", "stem": "extension without",
                   "prefix": "prefix start begin", "suffix": "suffix end"}
KEPT_WORDS = frozenset("keep keeping leave leaving same place untouched alone else other others rest "
                       "touch".split())     # review item 3: never "original" (its content was changed)
# review item 3: KEPT_WORDS cover a clause only when it holds one of these ("nothing else" alone is no keeping)
KEEP_VERBS = frozenset("keep keeping leave leaving untouched alone touch".split())
# review item 3: a goal's paths cover only paths (and a request word that is one of them), never other words
RUN_OUTPUT_WORDS = "print prints printed output outputs say says said show shows result results"
PATH_KEYS = ("path", "from", "to", "folder", "source", "operands")
_EXAMPLE = re.compile(r"\b(?:like|such as|for example|for instance|e\.g\.)\s+(?=[^\s,;:!?()]*\d)[^\s,;:!?()]+",
                      re.IGNORECASE)
_PATH_TOKEN = re.compile(r"[\w\-@]+(?:[./][\w\-@]+)*\.[A-Za-z0-9]{1,8}\b|[\w\-.@]+(?:/[\w\-.@]+)+")
_CLAUSE = re.compile(r"[,;:!?()]|\.(?=\s|$)|\s(?:and|but|then)\s", re.IGNORECASE)
_WORD = re.compile(r"[^\W_]+")


def _stem(word: str) -> str:
    """One plain English stem, the same for both sides of a comparison (sorted, sorting, sort; copies, copy)."""
    w = word.casefold()
    if len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 5 and w.endswith("ing"):
        w = w[:-3]
    elif len(w) > 4 and w.endswith("ed"):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    if len(w) > 5 and w.endswith("ly"):
        w = w[:-2]
    return w[:-1] if len(w) > 3 and w.endswith("e") else w


def _leaves(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from _leaves(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _leaves(v)
    elif value is not None:
        yield value


def uncovered(objective: str, passed, *, place_compared: bool = False) -> list[str]:
    """The clauses of the request, in its own words, that hold a word no passed goal predicate (`passed`) covers (see
    the table above); [] when every part of the request is covered by a check run by code."""
    paths, stems = set(), {_stem(w) for w in NO_CONDITION}
    kept = {_stem(w) for w in KEPT_WORDS} if place_compared else set()
    conditions = {_stem(w) for words in (*COVER_WORDS.values(), *TRANSFORM_WORDS.values()) for w in words.split()}
    conditions |= {_stem(w) for w in KEPT_WORDS}
    for g in passed:
        stems |= {_stem(w) for w in COVER_WORDS.get(g["p"], "").split()}
        if g.get("source") and g.get("source") == g.get("path"):
            stems.add(_stem("same"))        # written back into the file it was read from: "in the same file"
        if g["p"] == "step" and g.get("output"):    # O-9: what the run printed, saved by code (levels/cli `_run`)
            stems |= {_stem(w) for w in RUN_OUTPUT_WORDS.split()}
        if g["p"] == "moved_each":
            kind = str(g.get("transform") or "").split(":", 1)[0]
            stems |= {_stem(w) for w in TRANSFORM_WORDS.get(kind, "").split()}
        for key, value in g.items():
            if key in ("p", "sha256"):
                continue
            for leaf in _leaves(value):
                if isinstance(leaf, bool):
                    stems |= {_stem(w) for w in (_ON if leaf else _OFF)}
                    continue
                text = str(leaf)
                if key in PATH_KEYS:
                    paths.add(_norm(text.strip()))
                    continue
                stems |= {_stem(w) for w in _WORD.findall(text)}
                if "/" in text or "." in text:
                    paths.add(_norm(text.strip()))
    said = {w.lstrip("\"'([{<").rstrip(".,;:!?\"')]}>") for w in (objective or "").split()}     # whole words
    # a request word that names one of the goal's paths itself ("the backup folder", "the shopping list" for
    # shopping.txt), or a folder on the way to one ("a new folder named archive" for archive/report.pdf), is covered,
    # unless it is a word of a condition
    names = {n.casefold() for q in paths for part in q.split("/") for n in (part, posixpath.splitext(part)[0])}
    out = []
    if any(g["p"] == "unique_in_order" for g in passed):     # the order kept is what unique_in_order checks
        objective = re.sub(r"(?<![^\W_])original\s+order(?![^\W_])", "order", objective or "", flags=re.IGNORECASE)
    if any(g["p"] == "sorted_unique" for g in passed):       # ascending is what sorted_unique checks; z to a is not
        objective = re.sub(r"(?<![^\W_])(?:from\s+)?a\s*(?:to|-)\s*z(?![^\W_])", "alphabetically", objective or "",
                           flags=re.IGNORECASE)
    for clause in _CLAUSE.split(_EXAMPLE.sub(" ", objective or "")):
        clause = " ".join(clause.split())
        rest, missing = clause, False
        for token in _PATH_TOKEN.findall(clause):
            path = _norm(token.strip("."))
            # the same path, case kept; or a goal path each of whose parts the request names ("list.txt in docs")
            if not any(q == path or q.startswith(path + "/")
                       or (q.endswith("/" + path) and all(part in said for part in q.split("/"))) for q in paths):
                missing = True
            rest = rest.replace(token, " ")
        words = _WORD.findall(rest)
        cover = stems | (kept if any(w.casefold() in KEEP_VERBS for w in words) else set())
        missing = missing or any(_stem(w) not in cover and not (w.casefold() in names and _stem(w) not in conditions)
                                 for w in words)
        if missing and clause:
            out.append(clause[:80])
    return out


__all__ = ["ALL", "ANSWER_KINDS", "COVER_WORDS", "KEPT_WORDS", "NO_CONDITION", "READ_KINDS", "Reader", "Reads",
           "TOLERANCE", "Verdict", "answer_records", "asks_once", "channel_for", "claim", "composed", "evaluate",
           "evidence", "found_records", "glob_match", "other_files", "other_records", "read_files", "reads", "record_key", "relate",
           "relation_paths", "said_path", "select", "subject", "uncovered", "unsaid", "verify", "weakest", "without_answer"]
