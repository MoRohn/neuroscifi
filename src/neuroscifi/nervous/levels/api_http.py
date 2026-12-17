"""HTTP operations under the `webcortex.net` address rules (NERVOUS SPEC section 9.2, AMENDMENTS A4, A9).

The `api` level's HTTP provider for a service grant with scope `http_host`. It uses `webcortex.net`'s public names
only (`check_url`, `check_address`, `NetPolicy`, `REDIRECT_STATUSES`), so the URL and address policy are the research
fetcher's; the exchange itself is `http.client` on a pinned socket, because the fetcher allows GET and API POST only.

- Scope: the grant's host (`env.detail["host"]`): a lowercase host, optionally `*.`-prefixed; with
  `env.detail["loopback"] = 1` it is `127.0.0.1`, `localhost` or `::1`, optionally with a port. A URL matches when its
  host equals the host or ends with `.` + the host after `*.` (a loopback grant also needs the same port). Scheme
  http or https only.
- Address policy: without `loopback`, every URL passes `net.check_url` (no userinfo, allowed ports, no numeric or
  reserved local host names, ...) and every address the name resolves to must pass `net.check_address` (if ANY
  answer is refused the host is refused, as in the fetcher). The socket connects to one validated address and the
  name is never resolved again for that hop (DNS pinning); the Host header and the TLS server name keep the name.
  A loopback grant connects to loopback only, and only for a loopback-granted host.
- Redirects: at most MAX_REDIRECTS, followed by hand; every hop is checked again against the scope and the address
  policy, https -> http is refused, 303 (and 301/302 after a write) become GET without a body.
- Limits: a JSON request body of at most MAX_OUT bytes (writes send JSON only), at most MAX_IN bytes of response
  read (the rest is cut and marked `truncated`), TIMEOUT seconds for the whole exchange. No cookie is ever sent or
  kept (`Set-Cookie` is ignored), and no credential header is sent. What leaves the provider is redacted with the
  context's `secrets`: the percept (the Builder) and a refusal's text, which may quote a URL (review M1).
- Methods map to operation kinds (METHODS); `ground` maps how words: read -> http_get, call -> http_post, write ->
  http_put (http_patch when the intention's parameter `method` is PATCH), remove -> http_delete. The URL is the
  intention's `url` parameter, or its `path` parameter under the granted origin, or the value of the target entity
  (a `link` or `field` holding an http(s) URL); never free text from the model (AMENDMENTS A4). A GET of an entity's
  URL says so (`value_source="entity"`, the handle as its reference), and authority reads it as `reversible`, not
  `observe`.
- The response becomes a `service` percept: `facts.server` (the granted host), `facts.tool` (method and path),
  `facts.result` (the parsed JSON, redacted, when it fits 16 KiB), a `status` entity, `field` entities for the JSON's
  scalar leaves, and the body text as untrusted text blocks when it is not JSON.

Environment of a service grant with scope `http_host`: `id = "service:<host>"`, `detail = {"host": <scope value>,
"loopback": 0|1}`. The context may give `resolver(host, port) -> [ip]`, `connector(ip, port, timeout) -> socket`,
`clock` and `secrets` (values redacted from percepts).
"""

from __future__ import annotations

import http.client
import io
import ipaddress
import json
import socket
import ssl
import time
from urllib.parse import urljoin, urlsplit, urlunsplit

from ...webcortex import net
from .. import environments, hygiene, percept as pc
from . import Effect, Operation, Target

METHODS = {"http_get": "GET", "http_post": "POST", "http_put": "PUT", "http_patch": "PATCH", "http_delete": "DELETE"}
HOW_KIND = {"read": "http_get", "call": "http_post", "write": "http_put", "remove": "http_delete"}
WRITES = ("http_post", "http_put", "http_patch")
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
MAX_REDIRECTS = 3
MAX_OUT = 1 << 20
MAX_IN = 2 << 20
TIMEOUT = 20.0
TEXT_BLOCKS = 20
MAX_DEPTH = 32                              # JSON levels read into field entities
POLICY = net.NetPolicy()


class Refused(ValueError):
    """A URL or an address the grant or the address policy does not allow."""


def _ctx(context, name, default=None):
    if context is None:
        return default
    if isinstance(context, dict):
        return context.get(name, default)
    return getattr(context, name, default)


def _resolve(host, port):
    out = []
    for *_, sockaddr in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
        if sockaddr[0] not in out:
            out.append(sockaddr[0])
    return out


def _connect(ip, port, timeout):
    sock = socket.socket(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.settimeout(timeout)
        sock.connect((ip, port))
    except BaseException:
        sock.close()
        raise
    return sock


class Stopped(Exception):
    """The task's stop() asked for the exchange to end."""


class _Guarded:
    """The connection's socket as http.client uses it (sendall, makefile, close): before every send and every receive
    the timeout is set to what is left of the exchange's deadline and stop() is asked, so a server dripping bytes
    cannot hold the exchange past TIMEOUT."""

    def __init__(self, sock, deadline: float, stop):
        self.sock, self.deadline, self.stop = sock, deadline, stop
        self.readers, self.closed = 0, False

    def _arm(self) -> None:
        if self.stop is not None and self.stop():
            raise Stopped()
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("the exchange took too long")
        self.sock.settimeout(min(left, 0.5) if self.stop is not None else left)

    def sendall(self, data) -> None:
        view = memoryview(data)
        while view:
            self._arm()
            try:
                sent = self.sock.send(view)
            except (TimeoutError, socket.timeout):
                continue                             # the deadline and stop() are asked again
            view = view[sent:]

    def recv_into(self, buffer) -> int:
        while True:
            self._arm()
            try:
                return self.sock.recv_into(buffer)
            except (TimeoutError, socket.timeout):
                continue

    def makefile(self, mode="rb", *args, **kwargs):
        self.readers += 1
        return io.BufferedReader(_Reader(self))

    def close(self) -> None:
        """As a socket's own close: the descriptor stays open while a reader made by `makefile` is still open."""
        self.closed = True
        if self.readers == 0:
            self.sock.close()

    def _reader_closed(self) -> None:
        self.readers -= 1
        if self.closed and self.readers == 0:
            self.sock.close()


class _Reader(io.RawIOBase):
    def __init__(self, guarded: _Guarded):
        self.guarded = guarded

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:
        return self.guarded.recv_into(buffer)

    def close(self) -> None:
        if not self.closed:
            self.guarded._reader_closed()
        super().close()


def redact(url: str) -> str:
    """The URL without its query string (queries may carry secrets)."""
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", "")) + ("?…" if parts.query else "")


class Scope:
    """The grant's host: `host` (lowercase, `*.` kept), `port` (loopback grants), `loopback`."""

    def __init__(self, detail: dict):
        value = detail.get("host")
        if not isinstance(value, str) or not value or value != value.strip().lower():
            raise Refused("the grant names no host")
        self.loopback = bool(detail.get("loopback"))
        self.port = None
        host = value
        if self.loopback:
            if host.startswith("["):
                inner, _, rest = host[1:].partition("]")
                host, port = inner, rest[1:] if rest.startswith(":") else ""
            elif host.count(":") == 1:
                host, port = host.split(":")
            else:
                port = ""
            if host not in LOOPBACK_HOSTS:
                raise Refused("a loopback grant names 127.0.0.1, localhost or ::1")
            if port:
                if not port.isdigit() or not 0 < int(port) < 65536:
                    raise Refused("the grant's port is not a port")
                self.port = int(port)
        elif ":" in host or "/" in host:
            raise Refused("a host grant names a host only")
        self.host = host

    def origin(self) -> str | None:
        if self.host.startswith("*."):
            return None
        if self.loopback:
            name = f"[{self.host}]" if ":" in self.host else self.host
            return f"http://{name}" + (f":{self.port}" if self.port else "")
        return f"https://{self.host}"

    def matches(self, host: str, port: int, scheme: str = "https") -> bool:
        """Day 1 (SSRF-01, SSRF-02): a grant without a port means the scheme's default port (as
        authority.domain_matches), so a redirect cannot reach another service on the same host."""
        want = self.port if self.port is not None else (443 if scheme == "https" else 80)
        if port != want:
            return False
        if self.loopback:
            return host == self.host
        if self.host.startswith("*."):
            return host.endswith(self.host[1:])
        return host == self.host


def check(url: str, scope: Scope) -> tuple[str, str, int, str]:
    """(scheme, host, port, path with query) of a URL the scope and the address policy allow; Refused otherwise.
    Resolution happens later, per hop (`HttpProvider._open`)."""
    if not isinstance(url, str) or not url or len(url) > net.MAX_URL_LENGTH:
        raise Refused("not a URL")
    if scope.loopback:
        try:
            parts = urlsplit(url)
            port = parts.port
        except ValueError:
            raise Refused("a malformed URL") from None
        scheme = parts.scheme.lower()
        if scheme not in ("http", "https") or "@" in parts.netloc or any(ord(c) < 0x21 for c in url):
            raise Refused("only plain http or https URLs")
        host = (parts.hostname or "").lower()
        port = port if port is not None else (443 if scheme == "https" else 80)
    else:
        try:
            parts = net.check_url(url, POLICY)
        except Exception as error:                       # net.FetchError: the address policy refused the URL
            raise Refused(f"the address policy refuses this URL ({getattr(error, 'detail', '') or error})") from None
        scheme, host = parts.scheme, (parts.hostname or "").lower()
        port = parts.port if parts.port is not None else (443 if scheme == "https" else 80)
    if not scope.matches(host, port, scheme):
        raise Refused("the URL's host is not the granted host")
    path = parts.path or "/"
    return scheme, host, port, path + (f"?{parts.query}" if parts.query else "")


class HttpProvider:
    level = "api"
    environments = ("service",)

    def __init__(self, context=None):
        self.context = context
        self._scopes: dict[str, Scope] = {}
        self._last: dict[str, dict] = {}
        self._ssl = ssl.create_default_context()
        self._ssl.minimum_version = ssl.TLSVersion.TLSv1_2

    # -- helpers --
    def _now(self) -> float:
        clock = _ctx(self.context, "clock")
        return float(clock()) if callable(clock) else time.time()

    def _secrets(self) -> tuple:
        values = _ctx(self.context, "secrets", ()) or ()
        return tuple(values.values()) if isinstance(values, dict) else tuple(values)

    def _address(self, scope: Scope, host: str, port: int) -> str:
        """One validated address for this hop (the pin)."""
        if scope.loopback:
            if host == "localhost":
                return "127.0.0.1"
            return host
        try:
            literal = ipaddress.ip_address(host)
        except ValueError:
            literal = None
        answers = [str(literal)] if literal is not None else list((_ctx(self.context, "resolver") or _resolve)(
            host, port))
        if not answers:
            raise Refused("the host has no address")
        for ip in answers:
            reason = net.check_address(ip)
            if reason:
                raise Refused(f"the host resolves to a refused address ({reason})")
        return answers[0]

    def _open(self, scope, scheme, host, port, deadline, stop=None):
        ip = self._address(scope, host, port)
        left = max(0.1, deadline - time.monotonic())
        raw = (_ctx(self.context, "connector") or _connect)(ip, port, left)
        if scheme == "https":
            conn = http.client.HTTPSConnection(host, port, timeout=left, context=self._ssl)
            try:
                conn.sock = self._ssl.wrap_socket(raw, server_hostname=host)
            except BaseException:
                raw.close()
                raise
        else:
            conn = http.client.HTTPConnection(host, port, timeout=left)
            conn.sock = raw
        conn.sock = _Guarded(conn.sock, deadline, stop)
        return conn

    def exchange(self, env, method: str, url: str, body: bytes | None, stop=None) -> dict:
        """One request with its redirects (module docstring); Refused for a URL or address not allowed, TimeoutError
        past TIMEOUT, Stopped when `stop()` turns true (asked at least every half second)."""
        scope = self._scope(env)
        deadline = time.monotonic() + TIMEOUT
        redirects = []
        for _hop in range(MAX_REDIRECTS + 1):
            scheme, host, port, path = check(url, scope)
            if redirects and redirects[-1][0] == "https" and scheme == "http":
                raise Refused("a redirect from https to http")
            conn = self._open(scope, scheme, host, port, deadline, stop)
            try:
                headers = {"Accept": "application/json, text/plain;q=0.5", "Accept-Encoding": "identity",
                           "User-Agent": POLICY.user_agent}
                if body is not None:
                    headers["Content-Type"] = "application/json"
                conn.request(method, path, body=body, headers=headers)
                response = conn.getresponse()
                location = response.getheader("Location")
                if response.status in net.REDIRECT_STATUSES and location:
                    response.close()
                    redirects.append((scheme, redact(url)))
                    url = urljoin(url, location)
                    if response.status == 303 or (response.status in (301, 302) and method not in ("GET", "HEAD")):
                        method, body = "GET", None
                    continue
                chunks, size, truncated = [], 0, False
                while True:
                    chunk = response.read1(min(65536, MAX_IN + 1 - size))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    size += len(chunk)
                    if size > MAX_IN:
                        truncated = True
                        break
                data = b"".join(chunks)[:MAX_IN]
                return {"status": response.status, "type": (response.getheader("Content-Type") or "").lower(),
                        "body": data, "truncated": truncated, "url": url, "redirects": [r[1] for r in redirects]}
            finally:
                conn.close()
        raise Refused(f"more than {MAX_REDIRECTS} redirects")

    def _scope(self, env) -> Scope:
        scope = self._scopes.get(env.id)
        if scope is None:
            scope = self._scopes[env.id] = Scope(env.detail)
        return scope

    # -- contract --
    def available(self, env) -> str | None:
        try:
            if env.kind != "service" or "host" not in env.detail:
                return "this environment is not an HTTP host grant"
            self._scope(env)
            return None
        except Refused as error:
            return str(error)
        except Exception as error:                          # available never raises
            return f"the HTTP grant could not be read ({type(error).__name__})"

    def perceive(self, env):
        scope = self._scope(env)
        b = pc.Builder("service", env.id, env.device, secrets=self._secrets())
        b.fact("server", scope.host if scope.port is None else f"{scope.host}:{scope.port}")
        last = self._last.get(env.id)
        if last is not None:
            b.fact("tool", f"{last['method']} {redact(last['url'])}")
            b.entity("status", "status", "http status", str(last["status"]))
            if last.get("json") is not None:
                b.fact("result", last["json"])
                leaves = _leaves(last["json"])
                for path, value in leaves[:pc.MAX_ENTITIES - 1]:
                    text = None if value is None else ("true" if value is True else "false" if value is False
                                                       else str(value))
                    b.entity(f"result:{path}", "field", path, None if text is None else text[:pc.MAX_VALUE])
            elif last.get("text"):
                text = last["text"]
                for i in range(min(TEXT_BLOCKS, (len(text) + pc.MAX_VALUE - 1) // pc.MAX_VALUE)):
                    b.block(f"body#{i}", text[i * pc.MAX_VALUE:(i + 1) * pc.MAX_VALUE])
        return b.build(env_class=environments.class_of(b), at=self._now(), truncated=bool(last and last["truncated"]))

    def _url_of(self, intention, target, percept, scope) -> str | None:
        if target is not None:
            entity = percept.entity(target)
            if entity is None or entity.role not in ("link", "field") or not isinstance(entity.value, str):
                return None
            return entity.value if entity.value.lower().startswith(("http://", "https://")) else None
        url = intention.parameters.get("url")
        if isinstance(url, str) and url:
            return url
        path = intention.parameters.get("path")
        origin = scope.origin()
        if isinstance(path, str) and path.startswith("/") and origin is not None:
            return origin + path
        return None

    def ground(self, intention, how, target, value, percept):
        scope = self._scopes.get(percept.env_id)
        if scope is None or how not in HOW_KIND:
            return None
        kind = HOW_KIND[how]
        if kind == "http_put" and str(intention.parameters.get("method", "")).upper() == "PATCH":
            kind = "http_patch"
        url = self._url_of(intention, target, percept, scope)
        if url is None:
            return None
        try:
            check(url, scope)
        except Refused:
            return None
        if kind in WRITES:
            if value is None or _json_body(value) is None:
                return None
        elif value is not None:
            return None
        args = {"method": METHODS[kind], "url": url}
        source, ref = ("text", value) if value is not None else ("none", None)
        if target is not None and kind == "http_get":
            source, ref = "entity", target              # the URL an entity chose is said so (L2): reversible
        return Operation(kind, "api", intention.verb, how, intention.i, (Target("url", url),), args,
                         source, ref, needs_network=not scope.loopback,
                         target=target, idempotent=kind == "http_get")

    def perform(self, op, env, *, stop) -> Effect:
        started = time.monotonic()
        if stop():
            return Effect("not_performed", None, 0)
        if op.level != "api" or op.kind not in METHODS or env.kind != "service":
            return Effect("not_performed", None, 0, {"refused": "not an HTTP operation of this environment"})
        body = None
        if op.kind in WRITES:
            text = op.value_ref if op.value_source == "text" else op.args.get("content")
            body = _json_body(text)
            if body is None:
                return Effect("not_performed", None, 0, {"refused": "a write sends a JSON body of at most 1 MiB"})
        try:
            got = self.exchange(env, METHODS[op.kind], op.args.get("url"), body, stop=stop)
        except Refused as refusal:                  # its text may quote a URL or a server's words: redacted (M1)
            return Effect("not_performed", None, self._ms(started),
                          {"refused": hygiene.redact(str(refusal), secrets=self._secrets())[0]})
        except Stopped:
            return Effect("error", "detached", self._ms(started))
        except (TimeoutError, socket.timeout):
            return Effect("error", "timeout", self._ms(started))
        except (OSError, http.client.HTTPException) as error:
            return Effect("error", "not_found", self._ms(started), {"detail": type(error).__name__})
        parsed = None
        if "json" in got["type"] and not got["truncated"]:
            try:
                parsed = json.loads(got["body"].decode("utf-8"))
            except (ValueError, RecursionError):                # UnicodeDecodeError is a ValueError
                parsed = None
        self._last[env.id] = {"method": METHODS[op.kind], "url": got["url"], "status": got["status"],
                              "json": parsed, "truncated": got["truncated"],
                              "text": None if parsed is not None else got["body"].decode("utf-8", "replace")}
        facts = {"status": got["status"], "bytes": len(got["body"]), "truncated": got["truncated"],
                 "redirects": len(got["redirects"])} | ({"final_url": redact(got["url"])} if got["redirects"] else {})
        if not 200 <= got["status"] < 300:
            return Effect("error", "refused_by_server", self._ms(started), facts)
        return Effect("performed", None, self._ms(started), facts)

    @staticmethod
    def _ms(started) -> int:
        return int((time.monotonic() - started) * 1000)

    def close(self) -> None:
        self._last.clear()


def _json_body(text) -> bytes | None:
    if not isinstance(text, str):
        return None
    data = text.encode("utf-8")
    if len(data) > MAX_OUT:
        return None
    try:
        json.loads(text)
    except ValueError:
        return None
    return data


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


PROVIDERS = [HttpProvider]

__all__ = ["HttpProvider", "LOOPBACK_HOSTS", "MAX_IN", "MAX_OUT", "MAX_REDIRECTS", "METHODS", "PROVIDERS", "Refused",
           "Scope", "check", "redact"]
