"""The probe's own HTTP client, its key readers and the small helpers every check shares.

Http speaks to one service on this computer with http.client only: no proxy, no redirect followed, no retry, a
connect timeout, and before every read of the socket (status line, headers, chunk sizes, body) a timeout of the time
left until the deadline, so a server that drips one byte at a time cannot hold a row past it. It takes an IP address
of this computer's loopback only, never a name: the owner check must look at the very address it connects to. The
key readers call the product's own functions, so each key file is judged by the same rule the product applies to it;
their sentences never hold a path, a key or its length.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import functools
import hashlib
import http.client
import io
import ipaddress
import json
import os
import re
import time

OWNER_REFUSED = "the owner of the port cannot be confirmed, so the key was not sent"
KEY_REFUSED = "the service refused the key"
NAMED = ("the service's address is a name, not a number such as 127.0.0.1, so who would get the requests cannot be "
         "confirmed; nothing was sent")
_KEY = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
_ID = re.compile(r"[^A-Za-z0-9._:/-]")


class Stopped(Exception):
    """The service refused a connection after it had answered its health check."""


class NoAnswer(Exception):
    """No answer within the deadline, or the connection broke."""


class TooLarge(Exception):
    """The reply is larger than Limits.max_reply."""


class KeyRefused(Exception):
    """The service answered 401 or 403 to a request that carried its key."""


@dataclass
class Result:
    status: str
    detail: str = ""
    shape: dict = field(default_factory=dict)
    ms: int = 0


@dataclass
class Reply:
    status: int
    headers: dict
    body: bytes
    ms: int

    def json(self):
        """The body as JSON (ValueError when it is not)."""
        return json.loads(self.body.decode("utf-8"))


def where(host) -> str:
    """"here" for an IP address of this computer's loopback (127.0.0.0/8, ::1), "name" for a host name (even
    "localhost": it may resolve to another address than the one the owner check looked at), else "elsewhere". An
    address with a zone id ("::1%lo") is "elsewhere": the listener table lists no zone, so the owner check could not
    find who holds it."""
    if "%" in str(host or ""):
        return "elsewhere"
    try:
        ip = ipaddress.ip_address(str(host or "").strip("[]"))
    except ValueError:
        return "name" if host else "elsewhere"
    return "here" if ip.is_loopback else "elsewhere"


def gave(what, status) -> str:
    """A plain sentence for a reply whose HTTP status is not the one a check needs."""
    return f"{what} gave code {status}, not the 200 (OK) the client needs"


class _Reader(io.RawIOBase):
    """The socket as http.client reads it, with the time left until the deadline set before every read: one byte
    at a time can no longer keep a read alive past the deadline (Gateway._chunk does the same for a body; the
    gateway bounds the headers with a watchdog thread, which this read-only probe does not start)."""

    def __init__(self, sock, deadline):
        super().__init__()
        self.sock, self.deadline, self.raw = sock, deadline, sock.makefile("rb", buffering=0)

    def readable(self):
        return True

    def readinto(self, buffer):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("the deadline passed")
        self.sock.settimeout(left)
        return self.raw.readinto(buffer)

    def close(self):
        if not self.closed:
            self.raw.close()
        super().close()


class _Response(http.client.HTTPResponse):
    def __init__(self, sock, *args, deadline, **kwargs):
        super().__init__(sock, *args, **kwargs)
        made, self.fp = self.fp, io.BufferedReader(_Reader(sock, deadline))
        made.close()


class Stream:
    """An open streamed reply: its status and headers, then its lines until the end or the deadline."""

    def __init__(self, conn, resp, deadline, limits, started):
        self.conn, self.resp, self.deadline, self.limits = conn, resp, deadline, limits
        self.status = resp.status
        self.headers = {k.lower(): v for k, v in resp.getheaders()}
        self.started = started

    def _chunk(self):
        if self.deadline - time.monotonic() <= 0:
            raise NoAnswer()
        try:
            return self.resp.read1(65536)
        except (OSError, http.client.HTTPException):
            raise NoAnswer() from None

    def lines(self):
        """Each line of the reply (bytes, ends stripped), read no later than the deadline."""
        buf, size = bytearray(), 0
        while True:
            end = buf.find(b"\n")
            if end >= 0:
                line = bytes(buf[:end])
                del buf[:end + 1]
                yield line.strip()
                continue
            chunk = self._chunk()
            if not chunk:
                if buf:
                    yield bytes(buf).strip()
                return
            size += len(chunk)
            if size > self.limits.max_reply:
                raise TooLarge()
            buf += chunk

    def body(self) -> bytes:
        raw = bytearray()
        while chunk := self._chunk():
            raw += chunk
            if len(raw) > self.limits.max_reply:
                raise TooLarge()
        return bytes(raw)

    def close(self):
        """Hang up: the service sees its client go away."""
        try:
            self.resp.close()
        finally:
            self.conn.close()


class Http:
    """One service on this computer. Each method returns a Reply (status, lower-case headers, body, milliseconds)
    or raises Stopped, NoAnswer or TooLarge."""

    def __init__(self, host, port, limits):
        if where(host) != "here":
            raise ValueError("this check runs only against an IP address of this computer")
        self.host, self.port, self.limits = str(host).strip("[]"), int(port), limits

    def _open(self, method, path, body, headers, deadline):
        left = deadline - time.monotonic()
        if left <= 0:
            raise NoAnswer()
        conn = http.client.HTTPConnection(self.host, self.port, timeout=min(self.limits.connect, left))
        conn.response_class = functools.partial(_Response, deadline=deadline)
        try:
            conn.connect()
        except ConnectionRefusedError:
            conn.close()
            raise Stopped() from None
        except OSError:
            conn.close()
            raise NoAnswer() from None
        try:
            conn.sock.settimeout(max(0.01, deadline - time.monotonic()))     # sending: one bound for all of it
            conn.request(method, path, body=body, headers=headers)
            resp = conn.getresponse()                                         # reading: _Reader, read by read
        except (OSError, http.client.HTTPException):
            conn.close()
            raise NoAnswer() from None
        return conn, resp

    def _exchange(self, method, path, body, headers, deadline) -> Reply:
        started = time.monotonic()
        conn, resp = self._open(method, path, body, headers, deadline)
        stream = Stream(conn, resp, deadline, self.limits, started)
        try:
            data = stream.body()
        finally:
            stream.close()
        return Reply(stream.status, stream.headers, data, round((time.monotonic() - started) * 1000))

    def get(self, path, *, headers=None, deadline) -> Reply:
        return self._exchange("GET", path, None, dict(headers or {}), deadline)

    def post_json(self, path, payload, *, headers=None, deadline) -> Reply:
        sent = dict(headers or {}) | {"Content-Type": "application/json"}
        return self._exchange("POST", path, json.dumps(payload).encode(), sent, deadline)

    def post_multipart(self, path, body: bytes, boundary: str, *, headers=None, deadline) -> Reply:
        sent = dict(headers or {}) | {"Content-Type": f"multipart/form-data; boundary={boundary}"}
        return self._exchange("POST", path, body, sent, deadline)

    def stream(self, path, payload, *, headers=None, deadline) -> Stream:
        sent = dict(headers or {}) | {"Content-Type": "application/json", "Accept": "text/event-stream"}
        started = time.monotonic()
        conn, resp = self._open("POST", path, json.dumps(payload).encode(), sent, deadline)
        return Stream(conn, resp, deadline, self.limits, started)


class Context:
    """What a check gets: its endpoint and service, an Http to it, the key (or why there is none), the limits, the
    results so far ({(row, endpoint): Result}), the expected served names, the listener table, the X6 reference,
    the health reply of the endpoint, `random_weights` (the model under test has random weights: model.py asks
    structure of the runtime's grammar), and `deadline`, the row's own (set by the runner before each check)."""

    def __init__(self, *, endpoint, service, http, key, limits, results, expected, listeners, port, health=None,
                 reference=None, config_dir=None, tokenize=None, random_weights=False):
        self.endpoint, self.service, self.http, self.key, self.limits = endpoint, service, http, key, limits
        self.random_weights = bool(random_weights)     # the tiny test model (MS-24t): structure asked of a grammar
        self.results, self.expected, self.listeners, self.port = results, expected, listeners, port
        self.health, self.reference, self.config_dir = health, reference, config_dir
        self.tokenize = tokenize if tokenize is not None else []
        self.key_problem = None        # the key reader's sentence when there is no key
        self.deadline = time.monotonic() + limits.read
        self.saved: dict = {}

    def _headers(self, key):
        return {"Authorization": f"Bearer {self.key}"} if key and self.key else {}

    @staticmethod
    def _checked(reply, key):
        if key and reply.status in (401, 403):
            raise KeyRefused()
        return reply

    def get(self, path, *, key=True) -> Reply:
        return self._checked(self.http.get(path, headers=self._headers(key), deadline=self.deadline), key)

    def post(self, path, payload, *, key=True) -> Reply:
        return self._checked(self.http.post_json(path, payload, headers=self._headers(key), deadline=self.deadline),
                             key)

    def post_multipart(self, path, body, boundary, *, key=True) -> Reply:
        return self._checked(self.http.post_multipart(path, body, boundary, headers=self._headers(key),
                                                      deadline=self.deadline), key)

    def stream(self, path, payload, *, deadline=None) -> Stream:
        opened = self.http.stream(path, payload, headers=self._headers(True), deadline=deadline or self.deadline)
        if opened.status in (401, 403):
            opened.close()
            raise KeyRefused()
        return opened

    def served(self) -> str:
        """The id to send as `model`: the first one /v1/models lists (as Gateway.model takes it), else the expected
        served name. Asked once per endpoint."""
        if "served" not in self.saved:
            found = None
            try:
                listed = self.get("/v1/models").json().get("data")
                if isinstance(listed, list) and listed and isinstance(listed[0], dict) \
                        and isinstance(listed[0].get("id"), str):
                    found = listed[0]["id"]
            except (ValueError, AttributeError, KeyRefused):
                found = None
            self.saved["served"] = found or self.expected.get(self.endpoint) or ""
        return self.saved["served"]

    def passed(self, row) -> bool:
        found = self.results.get((row, self.endpoint))
        return found is not None and found.status == "pass"


# ---- keys: read only where the product reads them ---------------------------------------------------------------

def _inference_key(cfg, provider, what):
    from ...instance.errors import ValidationError
    from ...inference import config as iconfig
    try:
        key = iconfig.read_key(cfg, provider)
    except ValidationError:
        return None, f"the {what} key file can be read by other accounts, so it was not used"
    except (OSError, ValueError):
        return None, f"the {what} key file cannot be read"
    return (key, None) if key else (None, f"the {what} key file is missing or empty")


def model_key():
    """(key, None) or (None, sentence): the answer model's key, as inference/config.py reads it."""
    from ...inference import config as iconfig
    return _inference_key(iconfig.InferenceConfig(), "chat", "model's")


def memory_key():
    """(key, None) or (None, sentence): the memory models' key, from the file deploy/memory writes."""
    from ...inference import config as iconfig
    from ...resources import idle
    return _inference_key(iconfig.InferenceConfig(key_file=str(idle.memory_settings()["key_file"])), "embed",
                          "memory models'")


def voice_key():
    """(key, None) or (None, sentence): the speech services' key, as voice/config.py reads it."""
    from ...instance.errors import ValidationError
    from ...voice import config as vconfig
    try:
        key = vconfig.read_key({})
    except ValidationError:
        return None, "the voice key file can be read by other accounts, so it was not used"
    except (OSError, ValueError):
        return None, "the voice key file cannot be read"
    return (key, None) if key else (None, "the voice key file is missing or empty")


def given_key(service, value):
    """(key, problem, key file) for a key given to probe(): a pathlib.Path is a key file, read by the product's own
    rule for that service's key file; a str is the key's text. A str that looks like a path is refused, so a path
    is never sent as a key (and the sentence does not repeat it)."""
    if isinstance(value, os.PathLike):
        path = os.fspath(value)
        if service == "voice":
            from ...instance.errors import ValidationError
            from ...voice import config as vconfig
            try:
                key = vconfig.read_key({"key_file": path})
            except ValidationError:
                return None, "the given key file can be read by other accounts, so it was not used", path
            except (OSError, ValueError):
                return None, "the given key file cannot be read", path
            return (key, None, path) if key else (None, "the given key file is missing or empty", path)
        from ...inference import config as iconfig
        key, problem = _inference_key(iconfig.InferenceConfig(key_file=path), "chat", "given")
        return key, problem, path
    key = value.strip() if isinstance(value, str) else ""
    if "/" in key or key.startswith("~"):
        return None, ("the key given as text looks like a path; a key file is given as a pathlib.Path, so it was "
                      "not used"), None
    return (key, None, None) if key else (None, "the key given is empty", None)


def key_file(service):
    """The key file whose owner may run `service` (monitor.stranger trusts that account), or None."""
    from ...inference import config as iconfig
    from ...resources import idle
    from ...voice import config as vconfig
    try:
        if service == "model":
            return iconfig.key_path(iconfig.InferenceConfig(), "chat")
        if service == "memory":
            return idle.memory_settings()["key_file"]
        if service == "voice":
            return vconfig.key_path({})
    except (OSError, ValueError):
        return None
    return None


def owner_refusal(host, port, key_file, *, table=None) -> str | None:
    """Why the key may not be sent to `host`:`port` (another account holds it, or who holds it cannot be read),
    else None: monitor.stranger, the product's own check, asked for the very IP address the probe connects to,
    before any key leaves this process."""
    from ...resources import monitor
    return monitor.stranger((str(host).strip("[]"),), port, key_file=key_file, table=table)


# ---- helpers ----------------------------------------------------------------------------------------------------

def catalog_digest(entry) -> str:
    """sha256 over the lines "<path> <size> <sha256>\\n" of a catalog entry's files, sorted by path: the value a
    launcher would report in X-NSF-Loaded-Sha256 for the files it loaded."""
    lines = "".join(f"{f['path']} {f['size']} {f['sha256']}\n" for f in sorted(entry["files"], key=lambda f: f["path"]))
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


def _type(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    return "array" if isinstance(value, list) else "object"


def shape(value, depth=3):
    """The keys and JSON types of a reply to `depth` levels, never a value: {key: type or nested shape}; a list is
    shown by its first item. Keys outside [A-Za-z0-9_.:-]{1,64} are left out, and at most 32 per object."""
    if isinstance(value, dict):
        if depth <= 0:
            return "object"
        keys = [k for k in value if isinstance(k, str) and _KEY.fullmatch(k)][:32]
        return {k: shape(value[k], depth - 1) for k in keys}
    if isinstance(value, list):
        if depth <= 0 or not value:
            return "array"
        return [shape(value[0], depth - 1)]
    return _type(value)


def bounded_id(value) -> str:
    """A model id as it may appear in a detail: at most 80 characters of [A-Za-z0-9._:/-]."""
    return _ID.sub("", str(value))[:80]
