"""Native stdio MCP client (NERVOUS SPEC section 9.2, AMENDMENTS A4, A9, D1).

JSON-RPC 2.0 over the server's stdin and stdout, one JSON object per line (UTF-8), as `webcortex/mcp.py` frames it,
with the same protocol versions (SUPPORTED_VERSIONS mirrors that module's; a test holds the two equal). The client
speaks `initialize` (protocol PROTOCOL_VERSION, empty capabilities, clientInfo neuroscifi and the package version),
`notifications/initialized`, `tools/list` (cursor pagination, at most MAX_TOOLS tools in MAX_PAGES pages) and
`tools/call`. MCP over stdio has no shutdown request: `close` ends the input, waits CLOSE_WAIT seconds, then kills the
sandbox's process group. A request the server sends is answered "method not found"; a notification is ignored.

- Each server is a child inside the same sandbox as the `cli` level (`sandbox.spawn`): started from the grant's
  recorded argv (`env.detail["command"]`), never from anything a model wrote; its working directory is the workspace
  (`env.root`) or a private temporary folder; its environment is the sandbox's fixed list plus the grant's secrets
  by name (`env.detail["secrets"]`, values from the context's `secrets` or `<sidecar_root>/secrets.json`); its network
  follows `env.detail["network"]`, the chosen grant's bit. One server per environment and provider (the runner makes
  one provider per task), closed at task end, and started again when it sat idle IDLE_SECONDS. Its stderr is kept (at
  most STDERR_KEEP bytes) and written to the sidecar when the server closes.
- Limits: every response line at most MAX_LINE bytes (a longer one kills the server: error `crashed`); each request
  has a deadline (START_TIMEOUT for the handshake, the context's `call_timeout` or CALL_TIMEOUT for a call: past it
  the server is killed, error `timeout`); `stop()` kills it too (error `detached`).
- Arguments are validated against the tool's input schema with `inference.jsonschema` (`check_schema`, `validate`)
  in `ground` and again in `perform`; a tool whose schema uses what that subset does not know is listed with the
  state `disabled` and is never called (also one whose `pattern` does not compile or that nests past MAX_DEPTH).
  A server's `pattern` is never matched here: it is the server's own check of its input, and Python's `re` has no
  match budget, so a pattern that backtracks would hold this process (review M2). The schema kept for validation
  is the server's without its `pattern` keywords (`_without_patterns`). v1 lane N1 (spec-v1 N-b): that schema is the
  tool entity's value in the percept (`contract`: whole up to CONTRACT_CHARS characters, else without its
  `description` and `title` keywords, else none), and arguments that fail it leave `last_invalid` (the operation
  not made and at most ARGUMENT_LINES of the validator's lines) for the loop's refusal.
- What a server says is untrusted: tool descriptions and result text become text blocks (hygiene's injection scan
  flags them, and a flagged block is withheld from the model); `structuredContent` becomes `facts.result` and `field`
  entities (name the JSON path) for its scalar leaves; tool names outside `[A-Za-z0-9_.-]{1,64}` are dropped.
  Server-supplied annotations (`readOnlyHint` and the others) are never read, kept or passed on: the risk of a tool is
  the grant's `tool_risks` (authority), never the server's word.
- Nothing starts before a decision (review M4): a server (with the grant's secrets in its environment and, maybe,
  the network) is spawned only when the context carries `decided` truthy, which the loop sets after its halted,
  live-grant and cancel checks. Without it `available(env)` answers from static facts only (the grant names a
  command and a plain server name, the sandbox is available, the grant's secrets are set), `perceive` gives a
  percept whose `status` entity says the server is "not started", and `perform` does nothing (`not_performed`).
  With it, `available(env)` starts the server and makes the handshake; a server answering a protocol version not in
  SUPPORTED_VERSIONS is refused ("unsupported protocol version"). Without a sandbox nothing starts.
- What a server says about itself is redacted before it leaves the provider (review M1): an error message (the
  McpError detail, an Effect's `detail`, `available`'s reason) and its stderr (kept for the sidecar) pass
  `hygiene.redact` with the values of the grant's secrets and the context's `secrets`, before any cut.
- `secrets.json` is read only when it is this user's private regular file, opened without following a link
  (`_read_secrets`: the checks of `record.secret_names`, which reads names only, so the value read is written here).

Environment of a service grant with scope `mcp_server`: `id = "service:<server>"`, `detail = {"command": [argv],
"tool_risks": {tool: risk}, "secrets": [name], "network": 0|1}`.
"""

from __future__ import annotations

import json
import os
import re
import selectors
import shutil
import stat
import subprocess
import tempfile
import time

from ... import __version__
from ...inference import jsonschema
from .. import environments, hygiene, percept as pc, sidecar
from . import Effect, Operation, Target, sandbox

PROTOCOL_VERSION = "2025-06-18"
SUPPORTED_VERSIONS = (PROTOCOL_VERSION, "2025-03-26", "2024-11-05")
CLIENT_INFO = {"name": "neuroscifi", "version": __version__}
MAX_LINE = 1_000_000
MAX_REQUEST = 256 * 1024
MAX_TOOLS = 200
MAX_PAGES = 20
MAX_DEPTH = 32                             # JSON levels read into field entities and schema levels checked
STDERR_KEEP = 64 * 1024
IDLE_SECONDS = 300.0
START_TIMEOUT = 20.0
CALL_TIMEOUT = 60.0
CLOSE_WAIT = 1.0
TEXT_BLOCKS = 20
LIMITS = sandbox.Limits(cpu_seconds=600, wall_seconds=24 * 3600.0)
TOOL_VERBS = ("communicate", "create", "edit", "organize", "transform")
SECRETS_MAX = 1_048_576                    # bytes of secrets.json read, as record.secret_names
NOT_STARTED = "not started"
CONTRACT_CHARS = pc.MAX_VALUE              # v1 N1: a tool's input schema on its entity, at most an entity value's size
ARGUMENT_LINES = 12                        # v1 N1: validator lines a refusal shows, each at most LINE_CHARS
LINE_CHARS = 200
_TOOL = re.compile(r"[A-Za-z0-9_.\-]{1,64}")
_SERVER = re.compile(r"[a-z0-9_-]{1,32}")
_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")


class McpError(Exception):
    """A failed exchange; `word` is an EFFECT_ERRORS word."""

    def __init__(self, word: str, detail: str = ""):
        super().__init__(f"{word}: {detail}" if detail else word)
        self.word, self.detail = word, detail


def _ctx(context, name, default=None):
    if context is None:
        return default
    if isinstance(context, dict):
        return context.get(name, default)
    return getattr(context, name, default)


def _read_secrets(path) -> dict:
    """The names and values of `secrets.json`, or {} when it is absent, a link, not a regular file, not this user's, or
    readable or writable by anyone else (the checks of `record.secret_names`, L4)."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return {}
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 \
                or info.st_size > SECRETS_MAX:
            return {}
        with os.fdopen(fd, "rb", closefd=False) as handle:
            data = json.loads(handle.read().decode("utf-8"))
    except (OSError, ValueError):
        return {}
    finally:
        os.close(fd)
    return data if isinstance(data, dict) else {}


def _reject_constant(name):
    raise ValueError(f"non-finite number {name} is not JSON")


class Client:
    """One MCP server in the sandbox, and the JSON-RPC exchange with it."""

    def __init__(self, argv, *, cwd, workspace, network=False, env=None, hide=(), limits=LIMITS):
        self.argv, self.cwd, self.workspace = list(argv), cwd, workspace
        self.network, self.env, self.hide, self.limits = bool(network), dict(env or {}), tuple(hide), limits
        self.child = None
        self.version = None
        self.server_info = None
        self.stderr = bytearray()
        self._buffer = bytearray()
        self._next_id = 0

    def start(self, *, stop=None) -> None:
        """Starts the server and makes the handshake; on any failure the server is killed before the error rises."""
        self.child = sandbox.spawn(self.argv, cwd=self.cwd, writable=self.workspace, network=self.network,
                                   limits=self.limits, env=self.env, hide=self.hide, stdin=True)
        try:
            for stream in (self.child.popen.stdout, self.child.popen.stderr, self.child.popen.stdin):
                os.set_blocking(stream.fileno(), False)
            result = self.request("initialize", {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                                                 "clientInfo": CLIENT_INFO}, timeout=START_TIMEOUT, stop=stop)
            version = result.get("protocolVersion") if isinstance(result, dict) else None
            if version not in SUPPORTED_VERSIONS:
                raise McpError("refused_by_server", "unsupported protocol version")
            self.version = version
            info = result.get("serverInfo")
            self.server_info = {k: str(info.get(k))[:80] for k in ("name", "version") if k in info} \
                if isinstance(info, dict) else None
            self.notify("notifications/initialized")
        except BaseException:
            self.kill()
            raise

    def alive(self) -> bool:
        return self.child is not None and self.child.alive()

    def kill(self) -> None:
        if self.child is not None:
            self.child.kill()

    def close(self) -> None:
        if self.child is None:
            return
        try:
            self.child.popen.stdin.close()
        except OSError:
            pass
        try:
            self.child.popen.wait(timeout=CLOSE_WAIT)
        except subprocess.TimeoutExpired:                 # still running: the group is killed below
            pass
        self._drain_stderr()
        self.child.kill()

    def _drain_stderr(self) -> None:
        try:
            chunk = os.read(self.child.popen.stderr.fileno(), 65536)
        except (OSError, ValueError):
            return
        self._keep_stderr(chunk)

    def redact(self, text: str) -> str:
        """`text` with the values of this server's secrets (and every secret-looking value) redacted (M1)."""
        return hygiene.redact(text, secrets=tuple(self.env.values()))[0]

    def _keep_stderr(self, chunk: bytes) -> None:
        self.stderr.extend(chunk)
        if len(self.stderr) > STDERR_KEEP:
            del self.stderr[:len(self.stderr) - STDERR_KEEP]

    def _send(self, message: dict, deadline: float, stop) -> None:
        data = (json.dumps(message, separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n").encode()
        if len(data) > MAX_REQUEST:
            raise McpError("refused_by_server", "the request is too large to send")
        fd = self.child.popen.stdin.fileno()
        view = memoryview(data)
        with selectors.DefaultSelector() as selector:
            selector.register(fd, selectors.EVENT_WRITE)
            while view:
                self._check(deadline, stop)
                if selector.select(timeout=0.1):
                    try:
                        view = view[os.write(fd, view):]
                    except BlockingIOError:
                        continue
                    except BrokenPipeError:
                        self.kill()
                        raise McpError("crashed", "the server ended") from None

    def _check(self, deadline: float, stop) -> None:
        if stop is not None and stop():
            self.kill()
            raise McpError("detached", "stopped")
        if time.monotonic() >= deadline:
            self.kill()
            raise McpError("timeout", "the server did not answer in time")

    def _read(self, deadline: float, stop) -> dict:
        """The next JSON object the server writes on stdout."""
        out = self.child.popen.stdout.fileno()
        err = self.child.popen.stderr.fileno()
        with selectors.DefaultSelector() as selector:
            selector.register(out, selectors.EVENT_READ, "out")
            selector.register(err, selectors.EVENT_READ, "err")
            while True:
                end = self._buffer.find(b"\n")
                if end >= 0:
                    line = bytes(self._buffer[:end])
                    del self._buffer[:end + 1]
                    if len(line) > MAX_LINE:
                        self.kill()
                        raise McpError("crashed", "the server's answer is larger than allowed")
                    if not line.strip():
                        continue
                    try:
                        message = json.loads(line.decode("utf-8"), parse_constant=_reject_constant)
                    except (ValueError, RecursionError):
                        self.kill()
                        raise McpError("crashed", "the server wrote something that is not JSON") from None
                    if isinstance(message, dict):
                        return message
                    continue
                if len(self._buffer) > MAX_LINE:
                    self.kill()
                    raise McpError("crashed", "the server's answer is larger than allowed")
                self._check(deadline, stop)
                for key, _ in selector.select(timeout=0.1):
                    try:
                        chunk = os.read(key.fileobj, 65536)
                    except BlockingIOError:
                        continue
                    if key.data == "err":
                        if chunk:
                            self._keep_stderr(chunk)
                        else:
                            selector.unregister(err)
                        continue
                    if not chunk:
                        self.kill()
                        raise McpError("crashed", "the server ended")
                    self._buffer.extend(chunk)

    def notify(self, method: str, params: dict | None = None) -> None:
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self._send(message, time.monotonic() + START_TIMEOUT, None)

    def request(self, method: str, params: dict, *, timeout: float, stop=None):
        if not self.alive():
            raise McpError("crashed", "the server is not running")
        self._next_id += 1
        rid = self._next_id
        deadline = time.monotonic() + timeout
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params}, deadline, stop)
        while True:
            message = self._read(deadline, stop)
            if "method" in message:
                if "id" in message and isinstance(message["id"], (str, int)):
                    self._send({"jsonrpc": "2.0", "id": message["id"],
                                "error": {"code": -32601, "message": "Method not found"}}, deadline, stop)
                continue
            if message.get("id") != rid:
                continue
            if "error" in message:
                error = message["error"]
                detail = self.redact(str(error.get("message", "")))[:200] if isinstance(error, dict) else ""
                raise McpError("refused_by_server", detail)
            return message.get("result")

    def list_tools(self, *, stop=None) -> list[dict]:
        tools, cursor = [], None
        for _ in range(MAX_PAGES):
            params = {} if cursor is None else {"cursor": cursor}
            result = self.request("tools/list", params, timeout=START_TIMEOUT, stop=stop)
            page = result.get("tools") if isinstance(result, dict) else None
            if not isinstance(page, list):
                raise McpError("crashed", "the tool list is not a list")
            tools += [t for t in page if isinstance(t, dict)]
            cursor = result.get("nextCursor")
            if not isinstance(cursor, str) or not cursor or len(tools) >= MAX_TOOLS:
                break
        return tools[:MAX_TOOLS]

    def call(self, name: str, arguments: dict, *, timeout: float, stop=None) -> dict:
        result = self.request("tools/call", {"name": name, "arguments": arguments}, timeout=timeout, stop=stop)
        if not isinstance(result, dict):
            raise McpError("crashed", "the result is not an object")
        return result


def _tool_record(tool: dict) -> dict | None:
    """What is kept of one listed tool: the name, the title and the description (untrusted text), the input schema and
    whether the schema is usable. Annotations and every other field are dropped."""
    name = tool.get("name")
    if not isinstance(name, str) or not _TOOL.fullmatch(name):
        return None
    schema = tool.get("inputSchema")
    usable = isinstance(schema, dict)
    if usable:
        try:
            jsonschema.check_schema(schema)
            for pattern in _patterns(schema):
                re.compile(pattern)                     # a bad or non-text pattern would raise inside validate
        except (ValueError, TypeError, RecursionError, re.error):
            usable = False
    description, title = tool.get("description"), tool.get("title")
    return {"name": name, "title": title if isinstance(title, str) else "",
            "description": description if isinstance(description, str) else "",
            "schema": _without_patterns(schema) if usable else None, "usable": usable}


def _without_patterns(schema: dict, depth=0) -> dict:
    """A checked schema without its `pattern` keywords (a property NAMED "pattern" stays): the server's regular
    expressions never run in this process."""
    if depth > MAX_DEPTH:
        raise RecursionError("the schema nests too deep")
    out = {k: v for k, v in schema.items() if k != "pattern"}
    if isinstance(out.get("properties"), dict):
        out["properties"] = {name: _without_patterns(sub, depth + 1) if isinstance(sub, dict) else sub
                             for name, sub in out["properties"].items()}
    if isinstance(out.get("items"), dict):
        out["items"] = _without_patterns(out["items"], depth + 1)
    return out


def _patterns(schema, depth=0):
    """Every `pattern` value of a schema (RecursionError past MAX_DEPTH levels, which makes the schema unusable)."""
    if depth > MAX_DEPTH:
        raise RecursionError("the schema nests too deep")
    if isinstance(schema, dict):
        if "pattern" in schema:
            yield schema["pattern"]
        if isinstance(schema.get("properties"), dict):       # a property NAMED "pattern" is no pattern
            for value in schema["properties"].values():
                yield from _patterns(value, depth + 1)
        if "items" in schema:
            yield from _patterns(schema["items"], depth + 1)


def contract(schema) -> str | None:
    """v1 lane N1 (spec-v1 N-b): the tool's own input schema as its entity's value, the JSON text the model reads: the
    schema this client checks arguments against (the server's, without `pattern`: review M2), whole when it fits in
    CONTRACT_CHARS characters; else without its `description` and `title` keywords; else None (no contract shown)."""
    if not isinstance(schema, dict):
        return None
    for shown in (schema, pc.schema_without_words(schema)):
        text = json.dumps(shown, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        if len(text) <= CONTRACT_CHARS:
            return text
    return None


def _leaves(value, path="", out=None, depth=0):
    """(path, scalar) pairs of a JSON value; below MAX_DEPTH levels a container is one leaf `…`."""
    out = [] if out is None else out
    if isinstance(value, (dict, list)) and depth >= MAX_DEPTH:
        out.append((path or "$", "…"))
    elif isinstance(value, dict):
        for key in sorted(value):
            _leaves(value[key], f"{path}.{key}" if path else str(key), out, depth + 1)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            _leaves(item, f"{path}[{i}]", out, depth + 1)
    else:
        out.append((path or "$", value))
    return out


def scalar_text(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


class McpProvider:
    level = "api"
    environments = ("service",)

    def __init__(self, context=None):
        self.context = context
        self._clients: dict[str, tuple[Client, float]] = {}
        self._tools: dict[str, dict[str, dict]] = {}
        self._last: dict[str, dict] = {}
        self._temp: dict[str, str] = {}
        self._secret_values: dict[str, tuple] = {}
        self.last_invalid: dict | None = None

    # -- environment --
    @staticmethod
    def server_of(env) -> str | None:
        name = env.detail.get("server") or (env.id.split(":", 1)[1] if env.id.startswith("service:") else None)
        return name if isinstance(name, str) and _SERVER.fullmatch(name) else None

    @staticmethod
    def command_of(env) -> list[str] | None:
        argv = env.detail.get("command")
        if isinstance(argv, list) and argv and all(isinstance(a, str) and a and "\0" not in a for a in argv):
            return list(argv)
        return None

    def _secrets_of(self, env) -> dict:
        names = env.detail.get("secrets") or []
        known = _ctx(self.context, "secrets")
        if known is None:
            root = _ctx(self.context, "sidecar_root")
            known = _read_secrets(os.path.join(str(root), "secrets.json")) if root is not None else {}
        out = {}
        for name in names:
            if not isinstance(name, str) or not _ENV_NAME.fullmatch(name) or name in sandbox.FIXED_ENV \
                    or name in sandbox.NEVER_SET:
                raise McpError("not_found", "a secret of this server has a name that cannot be an environment name")
            value = known.get(name) if isinstance(known, dict) else None
            if not isinstance(value, str):
                raise McpError("not_found", f"the secret {name} is not set")
            out[name] = value
        return out

    def _builder_secrets(self, env) -> tuple:
        return self._secrets_for(env.id)

    def _secrets_for(self, env_id: str) -> tuple:
        values = _ctx(self.context, "secrets") or {}
        own = tuple(values.values()) if isinstance(values, dict) else tuple(values)
        return tuple(v for v in own if isinstance(v, str)) + self._secret_values.get(env_id, ())

    def _said(self, env_id: str, text: str) -> str:
        """A server's (or an error's) words as they may leave the provider: redacted (M1)."""
        return hygiene.redact(str(text), secrets=self._secrets_for(env_id))[0]

    def _decided(self) -> bool:
        return bool(_ctx(self.context, "decided"))

    def _now(self) -> float:
        clock = _ctx(self.context, "clock")
        return float(clock()) if callable(clock) else time.time()

    def _hide(self) -> tuple:
        hide = list(_ctx(self.context, "hide", ()) or ())
        root = _ctx(self.context, "sidecar_root")
        if root is not None:
            hide.append(str(root))
        db_path = _ctx(self.context, "db_path")
        if db_path is not None:
            hide += [os.path.dirname(os.path.abspath(str(db_path))), str(environments.nervous_dir(db_path))]
        return tuple(hide)

    def client(self, env, *, stop=None) -> Client:
        """The running server of this environment (started, or started again after IDLE_SECONDS idle); nothing starts
        before a decision (M4)."""
        held = self._clients.get(env.id)
        now = time.monotonic()
        if held is not None:
            client, used = held
            if client.alive() and now - used < IDLE_SECONDS:
                self._clients[env.id] = (client, now)
                return client
            self._close_one(env.id)
        argv = self.command_of(env)
        if argv is None:
            raise McpError("not_found", "the grant records no server command")
        if not self._decided():
            raise McpError("not_found", "no server starts before an operation is decided")
        secrets = self._secrets_of(env)
        self._secret_values[env.id] = tuple(v for v in secrets.values() if v)
        if env.root:
            workspace = os.path.realpath(env.root)
        else:
            workspace = self._temp.get(env.id) or tempfile.mkdtemp(prefix="nsf-mcp-")
            self._temp[env.id] = workspace
        client = Client(argv, cwd=workspace, workspace=workspace, network=bool(env.detail.get("network")),
                        env=secrets, hide=self._hide(), limits=_ctx(self.context, "limits") or LIMITS)
        client.start(stop=stop)
        self._clients[env.id] = (client, time.monotonic())
        return client

    def _close_one(self, env_id: str) -> None:
        held = self._clients.pop(env_id, None)
        if held is None:
            return
        client = held[0]
        client.close()
        root = _ctx(self.context, "sidecar_root")
        if root is not None and client.stderr:
            said = client.redact(self._said(env_id, bytes(client.stderr).decode("utf-8", "replace")))
            try:
                sidecar.write(root, _ctx(self.context, "task_id"), "mcp_stderr", said, self._now())
            except (OSError, ValueError):
                pass

    # -- contract --
    def available(self, env) -> str | None:
        try:
            if env.kind != "service" or self.command_of(env) is None:
                return "this environment is not an MCP server grant"
            if self.server_of(env) is None:
                return "the MCP server's name is not a plain short name"
            reason = sandbox.available()
            if reason is not None:
                return reason
            if not self._decided():
                self._secrets_of(env)               # static facts only: the secrets are set; nothing starts (M4)
                return None
            client = self.client(env)
            self._tools[env.id] = self._load_tools(client)
            return None
        except McpError as error:
            return "the MCP server could not be used: " + self._said(env.id, error.detail or error.word)
        except Exception as error:                          # available never raises
            return f"the MCP server could not be started ({type(error).__name__})"

    def _load_tools(self, client: Client, stop=None) -> dict[str, dict]:
        tools = {}
        for tool in client.list_tools(stop=stop):
            record = _tool_record(tool)
            if record is not None and record["name"] not in tools:
                tools[record["name"]] = record
        return tools

    def perceive(self, env):
        started = time.monotonic()
        server = self.server_of(env)
        if not self._decided():
            b = pc.Builder("service", env.id, env.device, secrets=self._builder_secrets(env))
            b.fact("server", server)
            b.entity("status", "status", "server", NOT_STARTED)        # M4: nothing starts before a decision
            return b.build(env_class=environments.class_of(b), at=self._now(),
                           cost={"ms": int((time.monotonic() - started) * 1000), "bytes": 0, "tokens": 0})
        client = self.client(env)
        tools = self._tools[env.id] = self._load_tools(client)
        b = pc.Builder("service", env.id, env.device, secrets=self._builder_secrets(env))
        b.fact("server", server)
        for name in sorted(tools):
            record = tools[name]
            # v1 N1: the tool's contract (its own input schema) is the entity's value, so the model reads the names,
            # types and required properties it must send
            h = b.entity(f"tool:{name}", "tool", f"{server}.{name}",
                         contract(record["schema"]) if record["usable"] else None,
                         states=() if record["usable"] else ("disabled",))
            if record["usable"]:
                b.affordance(h, TOOL_VERBS, ["api"])
            if record["description"]:
                b.block(f"tool:{name}#description", record["description"][:pc.MAX_VALUE])
        last = self._last.get(env.id)
        if last is not None:
            b.fact("tool", last["tool"])
            if last.get("result") is not None:
                b.fact("result", last["result"])
                for path, value in _leaves(last["result"])[:max(0, pc.MAX_ENTITIES - len(b.entities))]:
                    text = scalar_text(value)
                    b.entity(f"result:{path}", "field", path, None if text is None else text[:pc.MAX_VALUE])
            for i, text in enumerate(last["texts"][:TEXT_BLOCKS]):
                b.block(f"result#{i}", text[:pc.MAX_VALUE])
        ms = int((time.monotonic() - started) * 1000)
        return b.build(env_class=environments.class_of(b), at=self._now(), cost={"ms": ms, "bytes": 0, "tokens": 0})

    def listed(self, env) -> dict:
        """The tools the server listed at its last look (name -> {"schema", "usable"}, copies; empty before one): the
        loop reads their input schemas to make a reading call of its own (ruling R-18), never their descriptions."""
        return {name: {"schema": json.loads(json.dumps(rec["schema"])) if rec["schema"] is not None else None,
                       "usable": rec["usable"]} for name, rec in (self._tools.get(env.id) or {}).items()}

    def described(self, env) -> dict:
        """What the server calls each tool it listed at its last look (name -> {"title", "description"}; untrusted
        text, raw): read only to name a view to the owner in a question (nervous/forethought.py), never to decide."""
        return {name: {"title": rec.get("title") or "", "description": rec["description"]}
                for name, rec in (self._tools.get(env.id) or {}).items()}

    def _arguments(self, value) -> dict | None:
        if value is None:
            return {}
        try:
            parsed = json.loads(value, parse_constant=_reject_constant) if isinstance(value, str) else None
        except (ValueError, RecursionError):
            return None
        return parsed if isinstance(parsed, dict) else None

    @staticmethod
    def check_arguments(record: dict | None, arguments) -> str | None:
        if record is None:
            return "the server does not list this tool"
        if not record["usable"]:
            return "the tool's input schema is not one this client can check"
        if not isinstance(arguments, dict):
            return "the arguments are an object"
        try:
            errors = jsonschema.validate(arguments, record["schema"])
        except (ValueError, TypeError, RecursionError, re.error):
            return "the tool's input schema could not be checked"
        return "; ".join(errors)[:300] if errors else None

    @staticmethod
    def argument_errors(record: dict, value) -> list[str]:
        """v1 N1: the validator's own lines (`$path: ...`, inference/jsonschema.py) for the act's value against a
        usable tool's input schema; [] when it fits. A value that is not JSON at all has one line of its own."""
        try:
            parsed = json.loads(value, parse_constant=_reject_constant) if isinstance(value, str) else {}
        except (ValueError, RecursionError):
            return ["$: not JSON"]
        try:
            return jsonschema.validate(parsed, record["schema"])
        except (ValueError, TypeError, RecursionError, re.error):
            return ["$: the tool's input schema could not be checked"]

    def ground(self, intention, how, target, value, percept):
        # v1 N1: when the arguments of a listed, usable tool fail its schema, `last_invalid` keeps the operation that
        # was not made and the validator's lines (the loop refuses the act with them); None otherwise
        self.last_invalid = None
        server = percept.facts.get("server")
        tools = self._tools.get(percept.env_id)
        if not isinstance(server, str) or tools is None:
            return None
        targets = (Target("server", server),)
        if how == "read":
            return Operation("mcp_list", "api", intention.verb, how, intention.i, targets, {"server": server},
                             idempotent=True)
        if how != "call":
            return None
        if target is not None:
            entity = percept.entity(target)
            if entity is None or entity.role != "tool" or not (entity.name or "").startswith(server + "."):
                return None
            tool = entity.name[len(server) + 1:]
        else:
            tool = intention.parameters.get("tool")
        if not isinstance(tool, str) or tool not in tools:
            return None
        arguments = self._arguments(value)
        handle = pc.handle("service", f"tool:{tool}")
        if arguments is None or self.check_arguments(tools[tool], arguments) is not None:
            if tools[tool]["usable"]:
                lines = self.argument_errors(tools[tool], value)
                said = [self._said(percept.env_id, line)[:LINE_CHARS] for line in lines[:ARGUMENT_LINES]]
                self.last_invalid = {"tool": tool, "lines": said, "op": Operation(
                    "mcp_call", "api", intention.verb, how, intention.i, targets,
                    {"server": server, "tool": tool, "arguments": arguments or {}},
                    "text" if value is not None else "none", value, target=handle)}
            return None
        return Operation("mcp_call", "api", intention.verb, how, intention.i, targets,
                         {"server": server, "tool": tool, "arguments": arguments},
                         "text" if value is not None else "none", value, target=handle)

    def perform(self, op, env, *, stop) -> Effect:
        started = time.monotonic()
        if stop():
            return Effect("not_performed", None, 0)
        try:
            if op.level != "api" or op.kind not in ("mcp_list", "mcp_call") or env.kind != "service":
                return Effect("not_performed", None, 0, {"refused": "not an MCP operation of this environment"})
            if op.args.get("server") != self.server_of(env):
                return Effect("not_performed", None, 0, {"refused": "the operation names another server"})
            if not self._decided():
                return Effect("not_performed", None, 0, {"refused": "no server starts before an operation is decided"})
            client = self.client(env, stop=stop)
            if op.kind == "mcp_list":
                self._tools[env.id] = self._load_tools(client, stop=stop)
                return Effect("performed", None, self._ms(started), {"tools": len(self._tools[env.id])})
            tools = self._tools.get(env.id)
            if tools is None:
                tools = self._tools[env.id] = self._load_tools(client, stop=stop)
            tool, arguments = op.args.get("tool"), op.args.get("arguments")
            reason = self.check_arguments(tools.get(tool), arguments)
            if reason is not None:
                return Effect("not_performed", None, self._ms(started), {"refused": self._said(env.id, reason)})
            timeout = float(_ctx(self.context, "call_timeout") or CALL_TIMEOUT)
            result = client.call(tool, arguments, timeout=timeout, stop=stop)
        except (ValueError, sandbox.Unavailable) as error:     # no sandbox, or a workspace it refuses
            return Effect("not_performed", None, self._ms(started), {"refused": self._said(env.id, error)[:300]})
        except McpError as error:
            if error.word in ("timeout", "detached", "crashed"):
                self._close_one(env.id)
            return Effect("error", error.word, self._ms(started), {"detail": self._said(env.id, error.detail)[:200]})
        content = result.get("content")
        texts = [c["text"] for c in content if isinstance(c, dict) and c.get("type") == "text"
                 and isinstance(c.get("text"), str)] if isinstance(content, list) else []
        structured = result.get("structuredContent")
        self._last[env.id] = {"tool": tool, "texts": texts,
                              "result": structured if isinstance(structured, (dict, list)) else None}
        facts = {"tool": tool, "content_blocks": len(texts)}
        made, live = client.child.sweep() if client.child is not None else ((), ())
        if made:                        # Day 1 (ACT-01): a .git, .envrc or the like the server made, renamed *.refused
            facts["refused_made"] = list(made)[:20]
        if live:
            facts["left_live"] = list(live)[:20]
        if result.get("isError") is True:
            return Effect("error", "refused_by_server", self._ms(started), facts)
        return Effect("performed", None, self._ms(started), facts)

    @staticmethod
    def _ms(started) -> int:
        return int((time.monotonic() - started) * 1000)

    def close(self) -> None:
        for env_id in list(self._clients):
            self._close_one(env_id)
        for place in self._temp.values():
            shutil.rmtree(place, ignore_errors=True)
        self._temp.clear()


PROVIDERS = [McpProvider]

__all__ = ["CLIENT_INFO", "Client", "MAX_LINE", "MAX_TOOLS", "McpError", "McpProvider", "PROTOCOL_VERSION",
           "PROVIDERS", "SUPPORTED_VERSIONS"]
