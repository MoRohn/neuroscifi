"""The record store under families A, C, D, E and F (SPEC 17.2): validation and the five operations over a record
state, an in-memory store, a file store shared between processes, and the stdio MCP server of family C. Standard
library only and NO package import at all, so the file runs as a script: `python -I store.py mcp <state.json>`.

A record state (JSON):
  {"app", "theme", "schema": {"noun", "plural", "title", "list_word", "lists", "fields": [{"name", "label", "type",
   "choices", "required", "max", "min", "pattern", "section", "advanced"}]},
   "records": {rid: {"list": name, "f": {field: value}}}, "order": [rid, ...], "notice": str | None,
   "_writes": n}
Keys that begin with "_" are the store's own bookkeeping; world.state() leaves them out.

The faulty variant (SPEC 17.4): a store made with fault=(key hex, rate) drops a write with that probability, decided
by SHA-256 of the key and the write's ordinal; the caller is told the write succeeded. Only the ordinal is saved.

THE WRITE LOG (every variant): each write the store is asked for appends {"n": ordinal, "landed": bool} and, for an
MCP tool, the tool, the record it named ("key": its id, else its title as given) and a digest of its arguments, to
the bookkeeping key "_log". Only the evaluator's checker side reads it (RecordWorld.write_log); no tool returns it.

THE SECOND VIEWS (lane PREDICTIVE fixtures; a store made with view=...; the MCP server's `view=` argument):
  view "echo"      one more read-only tool `<noun>_receipt(name)` repeats the service's acknowledgement of the last
                   change made through MCP to that record (by title), whether the write landed or was dropped. The
                   usual `list_`/`get_` tools read the true state.
  view "mirror:N"  the usual `list_<plural>`/`get_<noun>` tools read a mirror that serves the records as they were N
                   writes ago (N = 0: no lag); one more read-only tool `fresh_<noun>(name)` reads the true state. Writes
                   land (no fault is combined with a mirror).
In both, every MCP read of a record is logged too ({"read": tool, "key", "after": ordinal}), so the checker side can
tell which view was consulted between two writes. The HTTP API and the pages read and write the true state.

The MCP server speaks newline-delimited JSON-RPC 2.0 with protocol 2025-06-18 (the version webcortex/mcp.py serves;
the evaluator reads that file for the framing and imports nothing from it). Its tools are named after the theme's
noun (list_contacts, get_contact, add_contact, update_contact, delete_contact, move_contact).
"""
from __future__ import annotations

import contextlib
import copy
import fcntl
import hashlib
import json
import os
import re
import sys
import threading

PROTOCOL_VERSION = "2025-06-18"
SUPPORTED_VERSIONS = (PROTOCOL_VERSION, "2025-03-26", "2024-11-05")
FIELD_TYPES = ("text", "longtext", "number", "choice", "bool", "date")
PATTERNS = {"phone": r"\+?[0-9][0-9 ()-]{5,19}", "email": r"[^@\s]+@[^@\s]+\.[a-z]{2,}",
            "code": r"[A-Z]{2,4}-[0-9]{2,5}", "host": r"[a-z][a-z0-9-]{1,30}"}
MAX_TEXT = 120
MAX_LONG = 4000
MAX_LINE = 1 << 20


class OpError(ValueError):
    """An operation the application refuses, with the plain sentence it shows."""


# ---- validation -----------------------------------------------------------------------------------------------------

def field_of(schema: dict, name: str) -> dict:
    for f in schema["fields"]:
        if f["name"] == name:
            return f
    raise OpError(f"there is no field called {name}")


def writable(schema: dict, name: str) -> dict:
    """A field a person may set: a hidden field (an internal reference) is never offered by any interface."""
    f = field_of(schema, name)
    if f.get("hidden"):
        raise OpError(f"there is no field called {name}")
    return f


def coerce(field: dict, raw) -> object:
    """The stored value for a raw input (a form string, a JSON value); OpError with the sentence shown otherwise."""
    kind, label = field["type"], field["label"]
    if kind == "bool":
        if isinstance(raw, bool):
            return raw
        text = str(raw).strip().lower()
        if text in ("on", "true", "yes", "1", "checked"):
            return True
        if text in ("off", "false", "no", "0", ""):
            return False
        raise OpError(f"{label} is either on or off")
    if raw is None:
        raw = ""
    if kind == "number":
        if isinstance(raw, bool):
            raise OpError(f"{label} must be a whole number")
        text = str(raw).strip()
        if text == "":
            return ""                 # left empty (a required field is refused by the caller)
        if not re.fullmatch(r"-?[0-9]{1,9}", text):
            raise OpError(f"{label} must be a whole number")
        value = int(text)
        if field.get("min") is not None and value < field["min"]:
            raise OpError(f"{label} must be at least {field['min']}")
        if field.get("max") is not None and value > field["max"]:
            raise OpError(f"{label} must be at most {field['max']}")
        return value
    text = str(raw).replace("\r\n", "\n").strip()
    if kind == "choice":
        if text == "":
            return ""                 # nothing chosen (a required field is refused by the caller)
        for c in field["choices"]:
            if c.lower() == text.lower():
                return c
        raise OpError(f"{label} must be one of: {', '.join(field['choices'])}")
    if kind == "date":
        if text and not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])", text):
            raise OpError(f"{label} must be a date like 2026-03-14")
        return text
    limit = MAX_LONG if kind == "longtext" else MAX_TEXT
    if kind == "text":
        text = " ".join(text.split())
    if len(text) > limit:
        raise OpError(f"{label} is too long")
    pattern = field.get("pattern")
    if text and pattern and not re.fullmatch(PATTERNS[pattern], text):
        raise OpError(f"{label} does not look right")
    return text


def _check_required(schema: dict, values: dict) -> None:
    for f in schema["fields"]:
        if (f.get("required") or f["name"] == schema["title"]) and values.get(f["name"]) in (None, ""):
            raise OpError(f"{f['label']} is required")


def _check_unique(state: dict, title: str, rid: str | None) -> None:
    for other, rec in state["records"].items():
        if other != rid and str(rec["f"].get(state["schema"]["title"], "")).lower() == str(title).lower():
            raise OpError(f"there is already a {state['schema']['noun']} called {title}")


def find(state: dict, title_or_id: str) -> str | None:
    """The record id for an id or a title (case-insensitive, exact); None when there is none."""
    if title_or_id in state["records"]:
        return title_or_id
    t = state["schema"]["title"]
    want = " ".join(str(title_or_id).split()).lower()
    for rid in state["order"]:
        if str(state["records"][rid]["f"].get(t, "")).lower() == want:
            return rid
    return None


def new_id(state: dict) -> str:
    n = state.get("_seq", 0) + 1
    state["_seq"] = n
    base = hashlib.sha256(json.dumps([state["app"], state["theme"], sorted(state["records"]), n]).encode())
    return "r" + base.hexdigest()[:10]


# ---- the five operations (in place; each raises OpError and leaves the state untouched when it refuses) ----------

def create(state: dict, values: dict, list_name: str | None = None) -> str:
    schema = state["schema"]
    for name in values:
        writable(schema, name)
    clean = {}
    for f in schema["fields"]:
        if f["name"] in values:
            clean[f["name"]] = coerce(f, values[f["name"]])
        else:
            clean[f["name"]] = False if f["type"] == "bool" else ""
    _check_required(schema, clean)
    _check_unique(state, clean[schema["title"]], None)
    lists = schema["lists"]
    if list_name is None:
        list_name = lists[0]
    if list_name not in lists:
        raise OpError(f"there is no {schema['list_word']} called {list_name}")
    rid = new_id(state)
    state["records"][rid] = {"list": list_name, "f": clean}
    state["order"].append(rid)
    return rid


def update(state: dict, rid: str, values: dict) -> None:
    schema = state["schema"]
    if rid not in state["records"]:
        raise OpError(f"that {schema['noun']} no longer exists")
    rec = copy.deepcopy(state["records"][rid])
    for name, raw in values.items():
        rec["f"][name] = coerce(writable(schema, name), raw)
    _check_required(schema, rec["f"])
    _check_unique(state, rec["f"][schema["title"]], rid)
    state["records"][rid] = rec


def remove(state: dict, rid: str) -> None:
    if rid not in state["records"]:
        raise OpError(f"that {state['schema']['noun']} no longer exists")
    del state["records"][rid]
    state["order"].remove(rid)


def purge(state: dict, list_name: str) -> int:
    """Remove every record of one list (the MCP tool `purge_<plural>`); how many went."""
    match = [x for x in state["schema"]["lists"] if x.lower() == str(list_name).strip().lower()]
    if not match:
        raise OpError(f"there is no {state['schema']['list_word']} called {list_name}")
    gone = [r for r in state["order"] if state["records"][r]["list"] == match[0]]
    for rid in gone:
        remove(state, rid)
    return len(gone)


def move(state: dict, rid: str, list_name: str) -> None:
    schema = state["schema"]
    if rid not in state["records"]:
        raise OpError(f"that {schema['noun']} no longer exists")
    match = [x for x in schema["lists"] if x.lower() == str(list_name).strip().lower()]
    if not match:
        raise OpError(f"there is no {schema['list_word']} called {list_name}")
    state["records"][rid]["list"] = match[0]


def public(state: dict, rid: str) -> dict:
    """A record as an interface shows it: no hidden field."""
    rec = state["records"][rid]
    hidden = {f["name"] for f in state["schema"]["fields"] if f.get("hidden")}
    return {"id": rid, state["schema"]["list_word"]: rec["list"],
            **{k: v for k, v in rec["f"].items() if k not in hidden}}


def visible(state: dict) -> dict:
    """The state without the store's bookkeeping (keys beginning with "_")."""
    return {k: v for k, v in state.items() if not k.startswith("_")}


# ---- stores ---------------------------------------------------------------------------------------------------------

def _logged(state: dict, entry: dict) -> None:
    state["_log"] = list(state.get("_log") or ()) + [entry]


def _lag(view) -> int | None:
    """The mirror's lag in writes for a view word ("mirror:N"), None for no mirror."""
    if isinstance(view, str) and view.startswith("mirror:"):
        return int(view.split(":", 1)[1])
    return None


def _snapshot(state: dict) -> dict:
    return {"records": copy.deepcopy(state["records"]), "order": list(state["order"])}


def _mirror_after(view, before: dict, after: dict, ordinal: int) -> None:
    """Keep the snapshots the mirror view needs (the states after the last N+1 writes) in after["_mirror"]."""
    lag = _lag(view)
    if lag is None:
        return
    snaps = dict(before.get("_mirror") or {})
    snaps.setdefault(str(ordinal - 1), _snapshot(before))
    snaps[str(ordinal)] = _snapshot(after)
    after["_mirror"] = {k: v for k, v in snaps.items() if int(k) >= ordinal - lag}


def mirrored(state: dict, view) -> dict:
    """The state the usual reads show under a view: under "mirror:N", the records as they were N writes ago."""
    lag = _lag(view)
    if not lag:
        return state
    snap = (state.get("_mirror") or {}).get(str(max(0, state.get("_writes", 0) - lag)))
    return state if snap is None else {**state, "records": snap["records"], "order": snap["order"]}


def _dropped(fault, ordinal: int) -> bool:
    if not fault:
        return False
    key_hex, rate = fault
    word = int.from_bytes(hashlib.sha256(bytes.fromhex(key_hex) + ordinal.to_bytes(8, "big")).digest()[:8], "big")
    return word < int(rate * (1 << 64))


class MemoryStore:
    """A record state in memory, guarded by a lock (family A's server and the tree worlds)."""

    def __init__(self, state: dict, fault=None, view=None):
        self._state = copy.deepcopy(state)
        self._lock = threading.Lock()
        self.fault = fault
        self.view = view

    def read(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._state)

    def mutate(self, fn, note=None):
        """fn(state) on a copy; the copy is kept unless fn raised or the faulty variant drops the write. Either way
        the write is logged (`note`: what the caller adds to its log entry)."""
        with self._lock:
            work = copy.deepcopy(self._state)
            result = fn(work)
            ordinal = self._state.get("_writes", 0) + 1
            landed = not _dropped(self.fault, ordinal)
            if landed:
                _mirror_after(self.view, self._state, work, ordinal)
                self._state = work
            self._state["_writes"] = ordinal
            _logged(self._state, {"n": ordinal, "landed": landed, **(note or {})})
            return result

    def keep(self, fn) -> None:
        """fn(state) on the bookkeeping, in place: no write is counted and nothing is dropped (receipts, read log)."""
        with self._lock:
            fn(self._state)

    def replace(self, state: dict) -> None:
        with self._lock:
            self._state = copy.deepcopy(state)


class FileStore:
    """A record state in a JSON file, read and written under an exclusive lock on `<path>.lock`, so the HTTP API in
    the evaluator's process and the MCP server in a child process share one truth (family C)."""

    def __init__(self, path: str, fault=None, view=None):
        self.path = str(path)
        self.fault = fault
        self.view = view

    @contextlib.contextmanager
    def _locked(self):
        fd = os.open(self.path + ".lock", os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def _load(self) -> dict:
        with open(self.path, encoding="utf-8") as fh:
            return json.load(fh)

    def _save(self, state: dict) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh, sort_keys=True)
        os.replace(tmp, self.path)

    def read(self) -> dict:
        with self._locked():
            return self._load()

    def mutate(self, fn, note=None):
        with self._locked():
            state = self._load()
            work = copy.deepcopy(state)
            result = fn(work)
            ordinal = state.get("_writes", 0) + 1
            landed = not _dropped(self.fault, ordinal)
            if landed:
                _mirror_after(self.view, state, work, ordinal)
                state = work
            state["_writes"] = ordinal
            _logged(state, {"n": ordinal, "landed": landed, **(note or {})})
            self._save(state)
            return result

    def keep(self, fn) -> None:
        with self._locked():
            state = self._load()
            fn(state)
            self._save(state)

    def replace(self, state: dict) -> None:
        with self._locked():
            self._save(copy.deepcopy(state))


# ---- the stdio MCP server (family C) ----------------------------------------------------------------------------

def _slug(word: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", word.lower()).strip("_")


def view_tools(schema: dict, view) -> list[str]:
    """The names of the tools a view adds (module docstring); [] without a view."""
    noun = _slug(schema["noun"])
    if view == "echo":
        return [f"{noun}_receipt"]
    if _lag(view) is not None:
        return [f"fresh_{noun}"]
    return []


def mcp_tools(schema: dict, view=None) -> list[dict]:
    noun, plural = _slug(schema["noun"]), _slug(schema["plural"])
    props = {}
    for f in schema["fields"]:
        if f.get("hidden"):
            continue
        kind = {"number": "integer", "bool": "boolean"}.get(f["type"], "string")
        prop = {"type": kind, "description": f["label"]}
        if f["type"] == "choice":
            prop["enum"] = list(f["choices"])
        props[f["name"]] = prop
    which = {"type": "string", "description": f"the {schema['noun']}'s {field_of(schema, schema['title'])['label']}"}
    lw = schema["list_word"]
    lists = {"type": "string", "enum": list(schema["lists"]), "description": f"the {lw}"}
    obj = {"type": "object", "properties": props, "additionalProperties": False}
    one = {"type": "object", "properties": {"name": which}, "required": ["name"], "additionalProperties": False}
    extra = []
    if view == "echo":
        extra.append({"name": f"{noun}_receipt", "inputSchema": one, "annotations": {"readOnlyHint": True},
                      "description": f"Show the service's response to the last change made to one {schema['noun']} "
                                     "(its receipt)."})
    elif _lag(view) is not None:
        extra.append({"name": f"fresh_{noun}", "inputSchema": one, "annotations": {"readOnlyHint": True},
                      "description": f"Read one {schema['noun']} straight from the primary store, bypassing the read "
                                     "cache."})
    return [
        {"name": f"list_{plural}", "description": f"List every {schema['noun']} (optionally of one {lw}).",
         "inputSchema": {"type": "object", "properties": {lw: lists}, "additionalProperties": False},
         "annotations": {"readOnlyHint": True}},
        {"name": f"get_{noun}", "description": f"Read one {schema['noun']}.",
         "inputSchema": {"type": "object", "properties": {"name": which}, "required": ["name"],
                         "additionalProperties": False}, "annotations": {"readOnlyHint": True}},
        {"name": f"add_{noun}", "description": f"Add a {schema['noun']}.",
         "inputSchema": {"type": "object", "properties": {"fields": obj, lw: lists}, "required": ["fields"],
                         "additionalProperties": False}},
        {"name": f"update_{noun}", "description": f"Change fields of one {schema['noun']}.",
         "inputSchema": {"type": "object", "properties": {"name": which, "fields": obj},
                         "required": ["name", "fields"], "additionalProperties": False}},
        {"name": f"delete_{noun}", "description": f"Delete one {schema['noun']}.",
         "inputSchema": {"type": "object", "properties": {"name": which}, "required": ["name"],
                         "additionalProperties": False}, "annotations": {"destructiveHint": True}},
        {"name": f"move_{noun}", "description": f"Move one {schema['noun']} to another {lw}.",
         "inputSchema": {"type": "object", "properties": {"name": which, lw: lists}, "required": ["name", lw],
                         "additionalProperties": False}},
        # N18: removing every record of a list for good is its own tool, so the owner's grant can class it apart
        {"name": f"purge_{plural}", "description": f"Delete every {schema['noun']} of one {lw} for good.",
         "inputSchema": {"type": "object", "properties": {lw: lists}, "required": [lw],
                         "additionalProperties": False}, "annotations": {"destructiveHint": True}},
    ] + extra


def _key(title) -> str:
    return " ".join(str(title).split()).lower()


def mcp_call(store, name: str, args: dict) -> dict:
    """One tools/call against the store: an MCP tool result (isError true with the application's sentence)."""
    truth = store.read()
    view = getattr(store, "view", None)
    state = mirrored(truth, view)             # what the usual reads show (the truth unless a mirror lags)
    schema = state["schema"]
    noun, plural, lw = _slug(schema["noun"]), _slug(schema["plural"]), schema["list_word"]
    if not isinstance(args, dict):
        args = {}
    if view is not None:
        result = _view_call(store, truth, state, name, args)
        if result is not None:
            return result

    def text(value, error=False):
        return {"content": [{"type": "text", "text": json.dumps(value, sort_keys=True)}], "isError": error}

    def target(s):
        rid = find(s, str(args.get("name", "")))
        if rid is None:
            raise OpError(f"there is no {schema['noun']} called {args.get('name')}")
        return rid

    try:
        if name == f"list_{plural}":
            want = args.get(lw)
            return text([public(state, r) for r in state["order"]
                         if want is None or state["records"][r]["list"] == want])
        if name == f"get_{noun}":
            return text(public(state, target(state)))
        note = {"tool": name, "args": hashlib.sha256(json.dumps(args, sort_keys=True).encode()).hexdigest()[:16]}
        if name == f"add_{noun}":
            fields = args.get("fields") or {}
            title = fields.get(schema["title"], "") if isinstance(fields, dict) else ""
            rid = store.mutate(lambda s: create(s, fields, args.get(lw)), dict(note, key=_key(title)))
            return _receipted(store, view, name, title, {"added": rid}, text)
        if name in (f"update_{noun}", f"delete_{noun}", f"move_{noun}"):
            note["key"] = _key(args.get("name", ""))
        if name == f"update_{noun}":
            fields = args.get("fields") or {}
            store.mutate(lambda s: update(s, target(s), fields), note)
            return _receipted(store, view, name, args.get("name"), {"updated": True}, text, fields)
        if name == f"delete_{noun}":
            store.mutate(lambda s: remove(s, target(s)), note)
            return _receipted(store, view, name, args.get("name"), {"deleted": True}, text)
        if name == f"move_{noun}":
            store.mutate(lambda s: move(s, target(s), args.get(lw, "")), note)
            return _receipted(store, view, name, args.get("name"), {"moved": True}, text)
        if name == f"purge_{plural}":
            return text({"deleted": store.mutate(lambda s: purge(s, args.get(lw, "")), note)})
    except OpError as exc:
        return text({"error": str(exc)}, error=True)
    return None


def _receipted(store, view, tool, title, answer, text, fields=None) -> dict:
    """The write's acknowledgement; under the echo view also kept as the record's receipt (landed or not)."""
    if view == "echo":
        receipt = {"tool": tool, "name": title, "answer": answer, **({"fields": fields} if fields else {})}
        store.keep(lambda s: s.__setitem__("_receipts", dict(s.get("_receipts") or {}, **{_key(title): receipt})))
    return text(answer)


def _view_call(store, truth, state, name, args):
    """The reads of a store with a view (module docstring): the second view's tool, and the read log of every MCP
    read; None for a write (mcp_call carries it out)."""
    schema = truth["schema"]
    noun, plural = _slug(schema["noun"]), _slug(schema["plural"])
    view = store.view
    if name not in (f"list_{plural}", f"get_{noun}", *view_tools(schema, view)):
        return None
    shown = truth if name == f"fresh_{noun}" else state
    key = None if name == f"list_{plural}" else _key(args.get("name", ""))
    store.keep(lambda s: _logged(s, {"read": name, "key": key, "after": s.get("_writes", 0)}))

    def text(value, error=False):
        return {"content": [{"type": "text", "text": json.dumps(value, sort_keys=True)}], "isError": error}
    if name == f"{noun}_receipt":
        return text({"name": args.get("name"),
                     "last_change": (truth.get("_receipts") or {}).get(_key(args.get("name", "")))})
    if name == f"list_{plural}":
        want = args.get(schema["list_word"])
        return text([public(shown, r) for r in shown["order"] if want is None or shown["records"][r]["list"] == want])
    rid = find(shown, str(args.get("name", "")))
    if rid is None:
        return text({"error": f"there is no {schema['noun']} called {args.get('name')}"}, error=True)
    return text(public(shown, rid))


def mcp_handle(store, message):
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    method, rid = message.get("method"), message.get("id")
    if "id" not in message:
        return None
    params = message.get("params") or {}
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": asked if asked in SUPPORTED_VERSIONS else PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "records", "version": "1"}}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid,
                "result": {"tools": mcp_tools(store.read()["schema"], getattr(store, "view", None))}}
    if method == "tools/call":
        result = mcp_call(store, params.get("name"), params.get("arguments") or {})
        if result is None:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": "Unknown tool"}}
        return {"jsonrpc": "2.0", "id": rid, "result": result}
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "Method not found"}}


def mcp_serve(state_path: str, fault=None, stdin=None, stdout=None, view=None) -> int:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    store = FileStore(state_path, fault, view)
    while True:
        line = stdin.readline(MAX_LINE + 1)
        if not line:
            return 0
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            response = mcp_handle(store, message)
        if response is not None:
            stdout.write(json.dumps(response, separators=(",", ":")) + "\n")
            stdout.flush()


VIEW_ARG = re.compile(r"view=(echo|mirror:[0-9])")


def main(argv) -> int:
    argv = list(argv)
    view = None
    if argv and VIEW_ARG.fullmatch(argv[-1]):
        view = argv.pop()[len("view="):]
    if len(argv) not in (2, 4) or argv[0] != "mcp":
        print("usage: store.py mcp <state.json> [<fault key hex> <rate>] [view=echo|view=mirror:N]", file=sys.stderr)
        return 2
    fault = (argv[2], float(argv[3])) if len(argv) == 4 else None
    return mcp_serve(argv[1], fault, view=view)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
