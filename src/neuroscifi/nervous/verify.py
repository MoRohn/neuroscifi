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
"""

from __future__ import annotations

from dataclasses import dataclass
import errno
import hashlib
import math
import os
import re
import stat

from . import percept as pc
from . import predicates as pr
from .vocab import CHANNELS, EVIDENCE, VERDICTS

TOLERANCE = 1e-9
READ_TEXT_MAX = 2 ** 20                     # a file larger than this is digested but not searched for text
_TRUE = ("true", "1", "on", "yes")
_FALSE = ("false", "0", "off", "no")
_FACT_OF = {"url_matches": "url", "exit_status": "exit_status", "field_equals": "result", "file_exists": "files",
            "file_absent": "files", "file_digest": "files", "file_contains": "files"}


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
    if after is None:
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
    shown = str(value)[:80] if isinstance(value, (str, int, float)) and not isinstance(value, bool) else None
    return {"p": parsed["p"], "subject": subject(parsed)[:80], "value": shown, "evidence": evidence_word}


def read_files(root: str, paths) -> dict:
    """The in-process read of `paths` (relative to `root`) that verifies `file_*` predicates without running the
    command again: path -> None (absent), "outside" (resolves outside the root, so never read), or {"sha256", "text",
    "dir"} (the digest of a regular file, its UTF-8 text up to READ_TEXT_MAX, `dir` for a directory).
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
    """What `name` in the folder `fd` is, links not followed: link, dir, file, other or absent."""
    try:
        mode = os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode
    except (FileNotFoundError, NotADirectoryError):
        return "absent"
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
    return {"sha256": digest.hexdigest(), "text": text, "dir": False}


__all__ = ["ANSWER_KINDS", "READ_KINDS", "Reader", "TOLERANCE", "Verdict", "channel_for", "claim", "composed",
           "evaluate", "evidence", "glob_match", "read_files", "reads", "select", "subject", "verify", "weakest",
           "without_answer"]
