"""Cua (trycua) as the `desktop` environment's organ for an isolated computer (NERVOUS SPEC section 9.8; tech-research
section 2: Cua Driver is the optional alternative desktop executor behind the provider protocol, never its AGPL
perception or set-of-marks packages).

What it adds that the native levels lack: a desktop that is not the owner's session. On Linux the native desktop
levels reach only the owner's live session (AT-SPI, wtype); a Cua computer is a container or virtual machine with the
Cua Driver inside it, whose MCP surface the owner publishes on this machine's loopback. This organ speaks that surface
natively (MCP over Streamable HTTP, JSON-RPC 2.0) and never starts, stops or downloads a computer: the owner does,
with Cua's own tooling. The driver's own transports are stdio MCP (`cua-driver mcp`), a CLI over its daemon and an
in-process SDK (tech-research 2); reaching it over HTTP needs an MCP stdio-to-Streamable-HTTP bridge run with the
driver inside the computer, published to loopback only. Whether Cua ships such a bridge is not verified; the
compatibility page says so.

- Which desktops: an Environment of kind `desktop` whose detail names a Cua computer, `detail["cua"]` = the driver's
  MCP endpoint, an `http://` URL on loopback (127.0.0.1, localhost or ::1) with a port and no user part, plus the
  usual `detail["application"]` (the application in that computer the grant names). Any other URL is refused
  (NOT_LOOPBACK); a desktop with no `cua` key is not a Cua computer (NOT_CUA) and this organ leaves it to the native
  levels. An optional `detail["cua_secret"]` names the grant's secret holding a bearer token for the endpoint
  (resolved through the context's `secret` callable, never stored).
- The pin: `PIN` (extra `nervous-cua`, `cua-driver==0.73.1`, SPEC 9.8). The driver runs inside the computer, so this
  process imports no Cua code: the HTTP route needs none (the old `cua-computer-server` client is deprecated, tech-
  research 2). The pin is enforced on the wire instead: `available` refuses a server whose `initialize` answer names
  a Cua Driver of another version (VERSION_MISMATCH) or a server that is not a Cua Driver (NOT_DRIVER).
  `installed_driver()` reads, through a guarded metadata lookup, which `cua-driver` is installed in this Python (the
  extra), for `nsf nervous probe` and the compatibility page; nothing depends on it.
- Telemetry: Cua's telemetry is on by default (tech-research 9.3 risk 5). It lives in the driver's process inside the
  computer, which this organ cannot reach: TELEMETRY_ENV lists what the computer image must set; the compatibility
  page says so.
- The tools used (Cua Driver's MCP tool names, tech-research 2): `get_window_state` (accessibility tree and
  screenshot together), `click`, `type_text`, `press_key`, `hotkey`, `scroll`, `move_cursor`. Each tool's declared
  `inputSchema` must hold the argument names this organ sends (TOOL_ARGUMENTS); a tool that does not is treated as
  absent, so a driver that changed its arguments makes the operation unavailable instead of being called wrongly.
  The tree and result shapes (`TREE_SCHEMA`) are this adapter's reading of the driver's documentation, verified
  against recorded fixtures only (tests/nervous/fixtures/organs/cua), never against a live Cua computer.
- `CuaStructure` (level `structure`): perceive = `get_window_state {"app"}` turned into a percept the way the AT-SPI
  reader turns a tree (roles, names, values, states through `structure_atspi`'s mappings; boxes, because a Cua
  computer is a whole screen of its own with real coordinates); a password field's value is never read. Operations
  `do_action` (click by element token), `set_text` (type_text into the element) and `read`. The element token is
  looked up in a fresh tree at `perform` by the entity's handle (path of role, name and index), never taken from a
  model and never reused from an older read.
- `CuaInput` (level `input`): `pointer_click`, `pointer_move`, `scroll` at an entity's box centre or at a point
  (`args.x`, `args.y`: the vision level's located point, `vision.input_operation`); `key_press` (press_key, or hotkey
  for a chord) and `type_text`. Authority still refuses desktop input on a grant without `live_session` (it cannot
  tell a Cua computer from the owner's session); that is the authority lane's to relax.
- Effects follow Cua's own effect ladder (tech-research 2): `confirmed` -> performed with `verified` true;
  `unverifiable` -> performed, `verified` false; `refused` -> not performed (`refused` and the driver's `escalation`
  hint in the facts). A JSON-RPC error or `isError` -> `refused_by_server`; a lost connection -> `detached`; past
  the deadline -> `timeout`. The product's own verification still reads the tree again afterwards: the driver's word
  is a fact on the step, never the verdict.
- For the vision level: `capture(env, context)` gives `{"png", "facts"}` from the same tool's screenshot, the shape of
  the vision level's `capture` context key (no test or product path wires it to the owner's screen; it reads only a
  Cua computer).

Tests inject the transport through the context key `cua_transport` (an object with `request(method, params,
timeout)`, `notify(method, params)` and `close()`), or run the real `HttpTransport` against a loopback fake serving
the recorded exchanges.
"""

from __future__ import annotations

import base64
import binascii
import http.client
import json
import time
from urllib.parse import urlsplit

from .. import environments, percept, predicates
from ..levels import Effect, Operation, Target, valid_key
from ..levels import structure_atspi as atspi
from ..levels.api_mcp import CLIENT_INFO, PROTOCOL_VERSION, SUPPORTED_VERSIONS
from ..vocab import VERB_HOWS

PIN = "0.73.1"
EXTRA = "nervous-cua"
PACKAGE = "cua-driver"
TELEMETRY_ENV = (("CUA_TELEMETRY", "0"), ("DO_NOT_TRACK", "1"), ("LUME_TELEMETRY_ENABLED", "false"))
LOOPBACK = ("127.0.0.1", "localhost", "::1")
TIMEOUT = 30.0
MAX_BODY = 16 * 2 ** 20
MAX_TOOLS = 200
MAX_DEPTH = atspi.MAX_DEPTH
MAX_NODES = atspi.MAX_NODES
TOOL_ARGUMENTS = {"get_window_state": ("app",), "click": ("element_token",), "click_at": ("x", "y"),
                  "type_text": ("text",), "type_into": ("element_token", "text"), "press_key": ("key",),
                  "hotkey": ("keys",), "scroll": ("x", "y", "dx", "dy"), "move_cursor": ("x", "y")}
TOOL_OF = {"click_at": "click", "type_into": "type_text"}       # one tool, two argument sets
TREE_SCHEMA = {"app": "str", "window": "str | null", "screen": {"width": "int", "height": "int"},
               "tree": {"role": "str", "name": "str | null", "value": "str | null", "states": ["str"],
                        "actions": ["str"], "editable": "bool", "element_token": "str",
                        "bounds": ["x", "y", "w", "h"], "children": ["node"]}}
EFFECTS = ("confirmed", "unverifiable", "refused")
# this product's KEYS -> the driver's key names (the adapter's reading, verified against fixtures only)
KEY_NAMES = {"Enter": "enter", "Tab": "tab", "Escape": "escape", "Backspace": "backspace", "Delete": "delete",
             "Space": "space", "ArrowUp": "up", "ArrowDown": "down", "ArrowLeft": "left", "ArrowRight": "right",
             "Home": "home", "End": "end", "PageUp": "pageup", "PageDown": "pagedown", "Control": "ctrl",
             "Alt": "alt", "Shift": "shift", "Meta": "cmd", **{f"F{i}": f"f{i}" for i in range(1, 13)}}

NOT_SERVED = "the Cua organ acts in desktop environments only"
NOT_CUA = "this desktop is not a Cua computer (its grant names no Cua endpoint)"
NOT_LOOPBACK = "a Cua computer is reached on this machine's loopback only (http://127.0.0.1:PORT/...)"
NO_APPLICATION = "the desktop environment needs an application grant"
NO_COMPUTER = "no Cua computer answers on {url}"
NOT_DRIVER = "the server on {url} is not a Cua Driver (it calls itself {name})"
VERSION_MISMATCH = ("the Cua Driver on {url} is version {version}; this organ is pinned to {pin} (extra "
                    "nervous-cua)")
UNSUPPORTED_PROTOCOL = "the Cua computer on {url} answered an unsupported MCP protocol version"
MISSING_TOOLS = "the Cua computer on {url} offers no usable {tools} (its driver differs from the recorded one)"


class CuaError(Exception):
    """A failed exchange with a Cua computer; `word` is one of EFFECT_ERRORS."""

    def __init__(self, word: str, detail: str = ""):
        super().__init__(f"{word}: {detail}" if detail else word)
        self.word = word


def _opt(context, name, default=None):
    if context is None:
        return default
    if isinstance(context, dict):
        return context.get(name, default)
    return getattr(context, name, default)


def installed_driver() -> str | None:
    """The version of `cua-driver` installed in this Python (the extra), or None; a guarded metadata read."""
    try:
        from importlib import metadata
        return metadata.version(PACKAGE)
    except Exception:
        return None


def loopback_url(url) -> bool:
    try:
        parts = urlsplit(url)
        return parts.scheme == "http" and parts.hostname in LOOPBACK and parts.port is not None \
            and not parts.username and not parts.password and not parts.query and not parts.fragment
    except (TypeError, ValueError):
        return False


def endpoint(env) -> str | None:
    value = (env.detail or {}).get("cua")
    return value if isinstance(value, str) else None


# ---- the transport: MCP Streamable HTTP on loopback --------------------------------------------------------------
class HttpTransport:
    """JSON-RPC 2.0 over MCP's Streamable HTTP transport, to a loopback URL only: each request a POST answered by one
    JSON body or by an event stream whose `data:` lines carry it; `Mcp-Session-Id` kept from `initialize`; `close`
    ends the session with DELETE. Bodies are capped at MAX_BODY bytes."""

    def __init__(self, url: str, *, token: str | None = None):
        if not loopback_url(url):
            raise CuaError("refused_by_server", NOT_LOOPBACK)
        parts = urlsplit(url)
        self.host = "::1" if parts.hostname == "::1" else "127.0.0.1"     # never resolved
        self.port, self.path = parts.port, parts.path or "/"
        self.token, self.session, self.version = token, None, None
        self._id = 0

    def _headers(self) -> dict:
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        if self.version:
            headers["MCP-Protocol-Version"] = self.version
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _post(self, message: dict, timeout: float) -> tuple[int, dict, bytes]:
        conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        try:
            conn.request("POST", self.path, body=json.dumps(message).encode("utf-8"), headers=self._headers())
            response = conn.getresponse()
            body = response.read(MAX_BODY + 1)
            if len(body) > MAX_BODY:
                raise CuaError("crashed", "the answer is larger than this organ reads")
            return response.status, {k.lower(): v for k, v in response.getheaders()}, body
        except TimeoutError:
            raise CuaError("timeout") from None
        except (OSError, http.client.HTTPException) as error:
            raise CuaError("detached", type(error).__name__) from None
        finally:
            conn.close()

    @staticmethod
    def _messages(headers: dict, body: bytes) -> list:
        kind = headers.get("content-type", "").split(";")[0].strip()
        try:
            if kind == "text/event-stream":
                out = []
                for event in body.decode("utf-8").replace("\r\n", "\n").split("\n\n"):
                    data = "\n".join(line[5:].lstrip() for line in event.split("\n") if line.startswith("data:"))
                    if data:
                        out.append(json.loads(data))
                return out
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise CuaError("crashed", "the answer is not JSON") from None
        return data if isinstance(data, list) else [data]

    def request(self, method: str, params: dict, timeout: float = TIMEOUT):
        self._id += 1
        status, headers, body = self._post({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params},
                                           timeout)
        if status in (401, 403):
            raise CuaError("refused_by_server", f"HTTP {status}")
        if status == 404 and self.session:
            raise CuaError("detached", "the computer ended the session")
        if status != 200:
            raise CuaError("refused_by_server", f"HTTP {status}")
        if method == "initialize" and headers.get("mcp-session-id"):
            self.session = headers["mcp-session-id"]
        answer = next((m for m in self._messages(headers, body) if isinstance(m, dict) and m.get("id") == self._id),
                      None)
        if answer is None:
            raise CuaError("crashed", "no answer to the request")
        if "error" in answer:
            raise CuaError("refused_by_server", str((answer["error"] or {}).get("message", ""))[:200])
        return answer.get("result")

    def notify(self, method: str, params: dict | None = None) -> None:
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        status, _headers, _body = self._post(message, TIMEOUT)
        if status not in (200, 202):
            raise CuaError("refused_by_server", f"HTTP {status}")

    def close(self) -> None:
        if not self.session:
            return
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5.0)
        try:
            conn.request("DELETE", self.path, headers=self._headers())
            conn.getresponse().read(1024)
        except (OSError, http.client.HTTPException):
            pass
        finally:
            conn.close()
            self.session = None


# ---- the computer: handshake, tools, calls -------------------------------------------------------------------------
class Computer:
    """One MCP session with a Cua computer: the handshake, its tools (by TOOL_ARGUMENTS), and calls."""

    def __init__(self, url: str, transport):
        self.url, self.transport = url, transport
        self.server: dict = {}
        self.tools: dict = {}

    def start(self, timeout: float = TIMEOUT) -> None:
        result = self.transport.request("initialize", {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                                                       "clientInfo": CLIENT_INFO}, timeout)
        if not isinstance(result, dict) or result.get("protocolVersion") not in SUPPORTED_VERSIONS:
            raise LookupError(UNSUPPORTED_PROTOCOL.format(url=self.url))
        if hasattr(self.transport, "version"):
            self.transport.version = result["protocolVersion"]
        self.server = result.get("serverInfo") if isinstance(result.get("serverInfo"), dict) else {}
        self.transport.notify("notifications/initialized")
        tools, cursor = {}, None
        for _page in range(20):
            listed = self.transport.request("tools/list", {"cursor": cursor} if cursor else {}, timeout) or {}
            for tool in listed.get("tools") or []:
                if isinstance(tool, dict) and isinstance(tool.get("name"), str) and len(tools) < MAX_TOOLS:
                    tools[tool["name"]] = tool
            cursor = listed.get("nextCursor")
            if not cursor:
                break
        self.tools = tools

    def driver_reason(self) -> str | None:
        name = str(self.server.get("name") or "")
        if "cua" not in name.lower():
            return NOT_DRIVER.format(url=self.url, name=name[:60] or "nothing")
        version = str(self.server.get("version") or "")
        if version != PIN:
            return VERSION_MISMATCH.format(url=self.url, version=version[:40] or "unknown", pin=PIN)
        return None

    def offers(self, use: str) -> bool:
        """Whether the computer's tool for `use` (a TOOL_ARGUMENTS key) declares every argument this organ sends."""
        tool = self.tools.get(TOOL_OF.get(use, use))
        if tool is None:
            return False
        schema = tool.get("inputSchema") if isinstance(tool.get("inputSchema"), dict) else {}
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        return all(name in props for name in TOOL_ARGUMENTS[use])

    def call(self, use: str, arguments: dict, timeout: float = TIMEOUT) -> dict:
        if not self.offers(use):
            raise CuaError("not_found", f"the computer offers no {use}")
        result = self.transport.request("tools/call", {"name": TOOL_OF.get(use, use), "arguments": arguments},
                                        timeout)
        if not isinstance(result, dict):
            raise CuaError("crashed", "a tool answered nothing")
        if result.get("isError"):
            raise CuaError("refused_by_server", "the tool reported an error")
        return result

    def close(self) -> None:
        try:
            self.transport.close()
        except Exception:                         # closing never raises; the computer may be gone
            pass


def _screenshot(result: dict) -> bytes | None:
    for block in result.get("content") or []:
        if isinstance(block, dict) and block.get("type") == "image" and block.get("mimeType") == "image/png":
            try:
                return base64.b64decode(block.get("data") or "", validate=True)
            except (binascii.Error, ValueError):
                return None
    return None


def _state(result: dict) -> dict:
    state = result.get("structuredContent")
    if not isinstance(state, dict):                 # a driver that answers in a text block only
        for block in result.get("content") or []:
            if isinstance(block, dict) and block.get("type") == "text":
                try:
                    state = json.loads(block.get("text") or "")
                except ValueError:
                    continue
                break
    if not isinstance(state, dict) or not isinstance(state.get("tree"), dict):
        raise CuaError("not_found", "the computer gave no accessibility tree")
    return state


def _box(node: dict):
    bounds = node.get("bounds")
    if isinstance(bounds, list) and len(bounds) == 4 and all(isinstance(v, int) and not isinstance(v, bool)
                                                             for v in bounds):
        return tuple(bounds)
    return None


def walk(tree: dict) -> tuple[list[dict], bool]:
    """The tree's nodes in order (depth <= MAX_DEPTH, at most MAX_NODES), each {"node", "parent", "role", "name",
    "path", "actions", "editable", "states", "value", "token", "box"}, and whether a cap cut the walk. A password
    field's value is never copied."""
    out: list[dict] = []
    counts: dict = {}
    cut = False
    stack = [(tree, None, 0)]
    while stack:
        if len(out) >= MAX_NODES:
            cut = True
            break
        node, parent, depth = stack.pop()
        if not isinstance(node, dict):
            continue
        role = atspi.role_word(node.get("role"))
        name = node.get("name") if isinstance(node.get("name"), str) and node.get("name") else None
        name = name[:200] if name else None
        k = counts.get((parent, role, name), 0)
        counts[(parent, role, name)] = k + 1
        base = out[parent]["path"] if parent is not None else ()
        actions = [str(a).lower() for a in node.get("actions") or [] if isinstance(a, str)]
        states = {str(s).lower().replace("-", "_") for s in node.get("states") or [] if isinstance(s, str)}
        value = node.get("value") if isinstance(node.get("value"), str) and role != "password_text" else None
        token = node.get("element_token") if isinstance(node.get("element_token"), str) else None
        out.append({"node": node, "parent": parent, "role": role, "name": name, "path": base + ((role, name, k),),
                    "actions": actions, "editable": bool(node.get("editable")), "states": states, "value": value,
                    "token": token, "box": _box(node)})
        kids = [c for c in node.get("children") or [] if isinstance(c, dict)]
        if depth >= MAX_DEPTH:
            cut = cut or bool(kids)
            continue
        index = len(out) - 1
        for child in reversed(kids):
            stack.append((child, index, depth + 1))
    return out, cut


def build(env, state: dict, items: list[dict], *, at: float, ms: int, secrets=(), cut: bool = False):
    """The percept of one window state (see the module docstring)."""
    b = percept.Builder("desktop", env.id, env.device, secrets=secrets)
    handles: dict = {}
    for i, item in enumerate(items[:percept.MAX_ENTITIES]):
        parent = item["parent"]
        role = item["role"]
        states = atspi.entity_states(item["states"] | ({"editable"} if item["editable"] else set()), role)
        h = b.entity(item["path"], role, item["name"], item["value"], states=states,
                     parent=handles.get(parent) if parent is not None else None, box=item["box"],
                     secret=role == "password_text")
        if h is None:
            continue
        handles[i] = h
        hows = atspi.hows_of(role, item["actions"], item["editable"])
        if hows:
            levels = ("input", "structure") if item["box"] is not None else ("structure",)
            b.affordance(h, tuple(v for v, allowed in VERB_HOWS.items() if set(allowed) & set(hows)), levels)
    application = state.get("app") if isinstance(state.get("app"), str) else env.detail.get("application")
    b.fact("application", application)
    b.fact("window", state.get("window") if isinstance(state.get("window"), str) else None)
    return b.build(env_class=environments.class_of(b), at=at, cost={"ms": int(ms), "bytes": 0, "tokens": 0},
                   truncated=cut or len(items) > percept.MAX_ENTITIES)


def effect_of(result: dict, ms: int, facts: dict) -> Effect:
    """The Effect of an acting tool's answer, by Cua's effect ladder (module docstring)."""
    state = result.get("structuredContent") if isinstance(result.get("structuredContent"), dict) else {}
    word = state.get("effect")
    hint = state.get("escalation")
    facts = dict(facts, effect=word if word in EFFECTS else "unverifiable", verified=bool(state.get("verified")))
    if isinstance(hint, str) and hint:
        facts["escalation"] = hint[:80]
    if word == "refused":
        return Effect("not_performed", None, ms, facts | {"refused": "refused_by_computer"})
    return Effect("performed", None, ms, facts)


class _Organ:
    environments = ("desktop",)
    needs: tuple = ("get_window_state",)

    def __init__(self, context=None):
        self._context = context
        self._computer: Computer | None = None

    def _secrets(self):
        values = _opt(self._context, "secret_values")
        values = values() if callable(values) else values
        return tuple(values or ())

    def _clock(self) -> float:
        clock = _opt(self._context, "clock")
        return float(clock()) if callable(clock) else time.time()

    def _timeout(self) -> float:
        return float(_opt(self._context, "timeout", TIMEOUT))

    def computer(self, env) -> Computer:
        if self._computer is not None:
            return self._computer
        url = endpoint(env)
        if url is None:
            raise LookupError(NOT_CUA)
        if not loopback_url(url):
            raise LookupError(NOT_LOOPBACK)
        transport = _opt(self._context, "cua_transport")
        if transport is None:
            token = None
            name = (env.detail or {}).get("cua_secret")
            if isinstance(name, str) and name:
                resolve = _opt(self._context, "secret")
                token = resolve(name) if callable(resolve) else None
            transport = HttpTransport(url, token=token if isinstance(token, str) else None)
        computer = Computer(url, transport)
        try:
            computer.start(self._timeout())
        except CuaError as error:
            computer.close()
            raise LookupError(NO_COMPUTER.format(url=url)) from error
        self._computer = computer
        return computer

    def available(self, env) -> str | None:
        try:
            if env.kind != "desktop":
                return NOT_SERVED
            url = endpoint(env)
            if url is None:
                return NOT_CUA
            if not loopback_url(url):
                return NOT_LOOPBACK
            application = (env.detail or {}).get("application")
            if not isinstance(application, str) or not application.strip():
                return NO_APPLICATION
            try:
                computer = self.computer(env)
            except LookupError as error:
                return str(error)
            reason = computer.driver_reason()
            if reason is not None:
                return reason
            missing = [use for use in self.needs if not computer.offers(use)]
            if missing:
                return MISSING_TOOLS.format(url=url, tools=", ".join(missing))
            return None
        except Exception as error:                       # available never raises
            return f"the Cua computer cannot be checked here ({type(error).__name__})"

    def read(self, env):
        """(window state, walked items, cut, screenshot PNG or None) of the granted application, read now."""
        computer = self.computer(env)
        result = computer.call("get_window_state", {"app": env.detail["application"]}, self._timeout())
        state = _state(result)
        items, cut = walk(state["tree"])
        return state, items, cut, _screenshot(result)

    def perceive(self, env) -> percept.Percept:
        started = time.monotonic()
        try:
            state, items, cut, _png = self.read(env)
        except CuaError as error:
            raise LookupError(f"the Cua computer could not be read ({error.word})") from None
        return build(env, state, items, at=self._clock(), ms=int((time.monotonic() - started) * 1000),
                     secrets=self._secrets(), cut=cut)

    def _node(self, env, handle: str):
        """(item or None, facts) for a handle, from a fresh read."""
        state, items, _cut, _png = self.read(env)
        facts = {"application": env.detail.get("application"), "window": state.get("window")}
        item = next((it for it in items if percept.handle("desktop", it["path"]) == handle), None)
        return item, facts

    def close(self) -> None:
        computer, self._computer = self._computer, None
        if computer is not None:
            computer.close()


def _value(op, context):
    if op.value_source == "secret":
        resolve = _opt(context, "secret")
        value = resolve(op.value_ref) if callable(resolve) else None
    elif op.value_source in ("param", "entity"):
        value = op.args.get("value")
    elif op.value_source in ("text", "key"):
        value = op.value_ref
    else:
        value = None
    return value if isinstance(value, str) else None


class CuaStructure(_Organ):
    """The `structure` level in a `desktop` environment that is a Cua computer."""
    level = "structure"
    needs = ("get_window_state", "click")

    def ground(self, intention, how, target, value, p) -> Operation | None:
        if p.env_kind != "desktop" or how not in ("activate", "toggle", "enter_text", "read"):
            return None
        if how == "enter_text" and (self._computer is None or not self._computer.offers("type_into")):
            return None
        op = atspi.AtspiStructure(self._context).ground(intention, how, target, value, p)
        if op is None or op.kind not in ("do_action", "set_text", "read"):
            return None
        return op                       # the same operation words and predicates as the AT-SPI reader

    def perform(self, op, env, *, stop) -> Effect:
        started = time.monotonic()

        def ms():
            return int((time.monotonic() - started) * 1000)
        if stop() or op.level != self.level or op.kind not in ("do_action", "set_text", "read"):
            return Effect("not_performed", None, 0)
        value = None
        if op.kind == "set_text":
            value = _value(op, self._context)
            if value is None:
                return Effect("error", "not_found", ms(), {"value": "unavailable"})
        try:
            if op.kind == "read":
                _state_, _items, _cut, _png = self.read(env)
                return Effect("performed", None, ms(), {"application": env.detail.get("application")})
            item, facts = self._node(env, op.target)
            if item is None or item["token"] is None:
                return Effect("error", "not_found", ms(), facts)
            if stop():
                return Effect("not_performed", None, ms(), facts)
            computer = self.computer(env)
            if op.kind == "do_action":
                result = computer.call("click", {"element_token": item["token"]}, self._timeout())
            else:
                result = computer.call("type_into", {"element_token": item["token"], "text": value}, self._timeout())
            return effect_of(result, ms(), facts)
        except LookupError:
            return Effect("error", "detached", ms())
        except CuaError as error:
            return Effect("error", error.word, ms())


POINTER = ("pointer_click", "pointer_move", "scroll")
INPUT_KINDS = {"activate": "pointer_click", "enter_text": "type_text", "press_key": "key_press"}


def key_arguments(chord: str) -> tuple[str, dict] | None:
    """(tool use, arguments) for a KEYS chord: press_key for one key, hotkey for a chord."""
    if not valid_key(chord):
        return None
    names = [KEY_NAMES[k] for k in chord.split("+")]
    return ("press_key", {"key": names[0]}) if len(names) == 1 else ("hotkey", {"keys": names})


class CuaInput(_Organ):
    """The `input` level in a `desktop` environment that is a Cua computer: pointer and keys by coordinates."""
    level = "input"
    needs = ("get_window_state", "click_at", "type_text", "press_key")

    def ground(self, intention, how, target, value, p) -> Operation | None:
        if p.env_kind != "desktop" or how not in INPUT_KINDS:
            return None
        application = p.facts.get("application")
        if not isinstance(application, str) or not application:
            return None
        entity = None
        if target is not None:
            entity = p.entity(target)
            if entity is None or entity.box is None or target in (p.flags.get("injection") or ()):
                return None
            afforded = {a.h: a.levels for a in p.affordances}
            if "input" not in afforded.get(target, ()):
                return None
        source = ref = None
        args: dict = {"application": application}
        if how == "press_key":
            if not (isinstance(value, dict) and set(value) == {"key"} and valid_key(value["key"])):
                return None
            source, ref = "key", value["key"]
        elif how == "enter_text":
            got = atspi._value_source(value, intention, p)
            if got is None or got[0] not in ("param", "secret", "entity", "text"):
                return None
            source, ref, literal = got
            if source in ("param", "entity"):
                args["value"] = literal
        elif value is not None or entity is None:
            return None
        if entity is not None:
            x, y, w, h = entity.box
            args.update(handle=entity.h, role=entity.role, name=(entity.name or "")[:200], x=x + w // 2, y=y + h // 2)
        try:
            return Operation(INPUT_KINDS[how], self.level, intention.verb, how, intention.i,
                             (Target("application", application),), args, source or "none", ref,
                             target=entity.h if entity is not None else None)
        except (ValueError, predicates.PredicateError):
            return None

    def perform(self, op, env, *, stop) -> Effect:
        started = time.monotonic()

        def ms():
            return int((time.monotonic() - started) * 1000)
        if stop() or op.level != self.level or op.kind not in POINTER + ("key_press", "type_text"):
            return Effect("not_performed", None, 0)
        application = next((t.value for t in op.targets if t.kind == "application"), None)
        if application != env.detail.get("application"):
            return Effect("not_performed", None, 0, {"refused": "out_of_scope"})
        x, y = op.args.get("x"), op.args.get("y")
        point = isinstance(x, int) and isinstance(y, int) and not isinstance(x, bool) and not isinstance(y, bool)
        facts = {"application": application}
        try:
            computer = self.computer(env)
            if op.kind in POINTER:
                if not point:
                    return Effect("error", "not_found", ms(), facts)
                if op.kind == "pointer_click":
                    result = computer.call("click_at", {"x": x, "y": y}, self._timeout())
                elif op.kind == "pointer_move":
                    result = computer.call("move_cursor", {"x": x, "y": y}, self._timeout())
                else:
                    result = computer.call("scroll", {"x": x, "y": y, "dx": int(op.args.get("dx", 0)),
                                                      "dy": int(op.args.get("dy", 0))}, self._timeout())
                return effect_of(result, ms(), facts)
            if point:                                     # typing or a key at a point: focus it first
                computer.call("click_at", {"x": x, "y": y}, self._timeout())
            if op.kind == "key_press":
                use = key_arguments(op.value_ref or "")
                if use is None:
                    return Effect("error", "not_found", ms(), facts)
                result = computer.call(use[0], use[1], self._timeout())
            else:
                value = _value(op, self._context)
                if value is None:
                    return Effect("error", "not_found", ms(), facts | {"value": "unavailable"})
                result = computer.call("type_text", {"text": value}, self._timeout())
            return effect_of(result, ms(), facts)
        except LookupError:
            return Effect("error", "detached", ms())
        except CuaError as error:
            return Effect("error", error.word, ms())


def capture(env, context=None) -> dict:
    """The vision level's `capture` shape for a Cua computer: {"png": bytes, "facts": {"application", "window"}}.
    Raises LookupError when the environment is not a reachable Cua computer or gave no screenshot."""
    organ = _Organ(context)
    try:
        reason = organ.available(env)
        if reason is not None:
            raise LookupError(reason)
        state, _items, _cut, png = organ.read(env)
        if png is None:
            raise LookupError("the Cua computer gave no screenshot")
        facts = {"application": env.detail.get("application")}
        if isinstance(state.get("window"), str):
            facts["window"] = state["window"]
        return {"png": png, "facts": facts}
    except CuaError as error:
        raise LookupError(f"the Cua computer could not be read ({error.word})") from None
    finally:
        organ.close()


PROVIDERS = [CuaStructure, CuaInput]

__all__ = ["Computer", "CuaError", "CuaInput", "CuaStructure", "EFFECTS", "EXTRA", "HttpTransport", "KEY_NAMES",
           "NOT_CUA", "NOT_LOOPBACK", "PIN", "PROVIDERS", "TELEMETRY_ENV", "TOOL_ARGUMENTS", "TREE_SCHEMA", "build",
           "capture", "effect_of", "endpoint", "installed_driver", "key_arguments", "loopback_url", "walk"]
