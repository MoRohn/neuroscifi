#!/usr/bin/env python3
"""The generic front of a native Mac service (Mac Studio design §6.3, package MS-34).

A native Mac server (whisper.cpp's whisper-server, llama.cpp's llama-server) answers the requests NeuroSciFi sends,
but lacks part of what the product and the service contract (docs/platform/SERVICE_CONTRACTS.md) need. This small
process sits in front of it, on the port the product calls, and supplies that part:

  X1  it listens on a loopback address only (127.0.0.1 or ::1) and refuses any other; on a Mac it binds nothing:
      its launcher hands it the listening socket launchd bound on 127.0.0.1 (--listen-fd), checked here, and its
      profile allows no TCP bind (MS-26);
  X2  every request but /health and /metrics needs the service's key (`Authorization: Bearer`), compared in constant
      time with the key read once from its 0600 file (never from the environment). The key is never passed on;
  V2, L1  GET /v1/models names the configured served model;
  X4  GET /metrics holds the three figures the idle policy reads, under vLLM's names, labelled source="front":
      vllm:num_requests_running (passed to the runtime, not finished), vllm:num_requests_waiting (queued here for a
      slot) and vllm:request_success_total (answered 2xx and relayed whole). Every request passes through the front,
      so the counts are exact for what the front sees; they are not the runtime's own figures;
  X5  GET /health carries X-NSF-Loaded-Sha256: the digest the launcher computed of the files it passed to the
      runtime before starting it (--loaded-sha256), or, without one, the runtime's own header if it sends one;
  L7  (approximated) the runtime's slots (--slots) are admitted by priority, as vLLM orders them (a lower number
      first, then by arrival); a request already running is never pre-empted. A priority that is not a whole number
      is refused with 400, as vLLM refuses it. The field is removed before the request is passed on;
  X3  (approximated) when a client goes away, the front closes its connection to the runtime at once. Whether the
      runtime then stops working on the request is the runtime's: the front's own running figure drops when the
      front has closed the connection, not when the runtime has stopped.

For the vision model (kind vision, llama-server with its image part) the front also holds what the Spark's vLLM holds
and llama-server has no setting for: at most --max-images images in a request (the Spark's limit-mm-per-prompt, 2),
and no video or audio part (the Spark's video limit is 0); both refused with 400, as vLLM refuses them. A content
part is text or an image in the request itself (a data: URL); any other part, and an image named by an address
llama-server would fetch, are refused with 400 too (its sandbox profile has no network either). And it passes
the one structured output the product asks of the vision model, vLLM's `structured_outputs: {"json": SCHEMA}`, on as
llama-server's own field for it, `json_schema`: llama-server then holds the answer to the schema with its grammar
while it decodes (the front changes the field's name, not what is enforced). Any other kind of structured output is
refused with 400 rather than dropped.

It relays only the routes of the contract (ROUTES), to the runtime over a Unix socket in a private folder
(unix:/path) or a loopback port (http://127.0.0.1:PORT), and caps the size of a request and of a reply as the
product's clients cap them. What a front cannot supply (schema enforced while decoding, true streaming,
cached_tokens, the runtime's template rendering, the vLLM histograms `nsf resources` reads) it does not pretend to:
those rows stay the runtime's, or are named limitations.

A runtime on a loopback port can be reached by any program of any account on this computer without the key: only
a Unix socket in a folder no other account can enter keeps the key the one way in. Under its sandbox profile
(deploy/macos/sandbox/front.sb) the front reaches the runtime by its Unix socket only: macOS's sandbox rules cannot
name a loopback address, so a rule for a port would open that port on every host. The front logs no request and no
reply. The standard library only, so it runs as `python3 -I -S front.py ...` and under the strictest service
sandbox profile (deploy/macos/sandbox/front.sb).

  front.py --kind asr --port 18431 --served-name whisper-large-v3-turbo \\
           --key-file ~/.config/neuroscifi/voice/api_key --upstream unix:/path/to/asr.sock \\
           --loaded-sha256 <64 hex digits>
"""
from __future__ import annotations

import argparse
import base64
import binascii
from dataclasses import dataclass, field
import heapq
import hmac
import http.client
import http.server
import ipaddress
import itertools
import json
import os
import re
import select
import signal
import socket
import socketserver
import stat
import sys
import threading
import time
import zlib

# The routes relayed per kind, the runtime's health path, and the size caps of the product's own clients:
#   model  inference/gateway.py MAX_RESPONSE (8 MiB) for a reply; a request is a conversation of at most the
#          model's context (tens of KiB) plus tools: 8 MiB is far above it;
#   asr    voice/hub.py sends at most 30 s of 16 kHz 16-bit audio (960 000 bytes) as multipart: 4 MiB; a reply is
#          at most voice/engines.py MAX_REPLY (1 MiB).
#   vision inference/gateway.py sends PNG screenshots of at most MAX_IMAGE_BYTES (16 MiB) each, in base64 (4/3 of
#          that): two of them and the words are under 48 MiB; a reply is at most MAX_RESPONSE (8 MiB).
# Kinds whose requests the front reads (model, vision) also cap what reading them may cost at once (budget, below).
# /tokenize and /apply-template are the routes the contract's X6 row asks of a runtime (DESIGN §6.1).
KINDS = {
    "model": {"routes": ("/v1/chat/completions", "/tokenize", "/apply-template"), "health": "/health",
              "max_request": 8 << 20, "max_reply": 8 << 20, "priority": True, "budget": 160 << 20},
    "asr": {"routes": ("/v1/audio/transcriptions",), "health": "/health",
            "max_request": 4 << 20, "max_reply": 1 << 20, "priority": False, "budget": 0},
    "vision": {"routes": ("/v1/chat/completions",), "health": "/health",
               "max_request": 48 << 20, "max_reply": 8 << 20, "priority": False, "budget": 480 << 20},
}
# budget (0: none): the memory the requests being read and answered may cost the front at once. A request is charged
# PARSE_FACTOR times its Content-Length before one byte is read; once read, up to ASTRAL_FACTOR times its size by
# the widest character it can make Python hold (parse_factor()), and TOKEN_BYTES for each structural character of
# its body (, : [ {, counted without a copy), before it is parsed. One that would go over is answered 503 at once
# (413 if it would go over even alone), and what it holds is given back when it has been answered. The figures are
# measured with tracemalloc, the body itself included (tests/test_macos_vision.py): reading, parsing, checking and
# writing again an ASCII body peaks at 4.25 times its size (4.0 for a 46 MiB vision request of two 2048 x 2048
# screenshots, each decoded, measured and its pixel data inflated in 1 MiB pieces that are counted and dropped);
# one character above U+00FF widens every string holding it to 2 bytes a character, one above U+FFFF to 4, and a
# character outside ASCII is written again as its 6-byte \u escape (ensure_ascii: llama-server reads the request as
# ASCII), so 2-byte UTF-8 comes back 3 times longer: at most 8.75 times the body for any character outside ASCII,
# 9.75 with one above U+FFFF (escaped or not); bodies of nothing but [], {}, {"a":1}, numbers or keys cost up to 64
# bytes per structural character more (24 to 27 times their size: what a budget of bytes alone would miss). Each
# admitted request also holds its reply, at most 8 MiB, and the runtime answers at most its slots (4) at once. An
# idle front holds about 32 MiB.
#   vision 480 MiB: the largest request (48 MiB) whatever its characters (10 x 48), or two of them in ASCII
#          (2 x 5 x 48); at most 480 + 4 x 8 + 32 + 4 (64 connections' heads) = 548 MiB, under the watchdog's 640 MiB
#          cap of the vision front (machine/darwin/vision.py FRONT_CAP_BYTES);
#   model  160 MiB: four requests of the largest size (8 MiB) in ASCII at once, two whatever their characters, or
#          more smaller ones; at most 160 + 4 x 8 + 32 + 4 = 228 MiB, under the 256 MiB cap of the local model's front
#          (machine/darwin/model.py).
PARSE_FACTOR = 5
WIDE_FACTOR = 9
ASTRAL_FACTOR = 10
TOKEN_BYTES = 80
# A character above U+FFFF: raw (a 4-byte UTF-8 sequence) or escaped (a high surrogate's \u escape, either case).
ASTRAL = re.compile(rb"[\xf0-\xf4]|\\u[dD][89abAB]")
# Any other character outside ASCII, raw (which is written again escaped), or escaped above U+00FF (\u00XX is
# Latin-1, 1 byte a character, and is written again as it came). A backslash written for itself only overcharges.
WIDE = re.compile(rb"[\x80-\xff]|\\u(?!00)")
# In JSON as json.dumps writes it (ASCII, lower-case hex, a character above U+FFFF as its two surrogate escapes side
# by side), a surrogate escape that is not half of such a pair: an escape is a \u whose run of backslashes is odd,
# each written for itself being doubled. After a run's first backslash: a high half with no low half after it; a low
# half after an even run of backslashes written for themselves; a low half alone after anything but a high half's
# escape; a low half after the text, not the escape, of a high half.
LONE_SURROGATE = re.compile(r"\\(?<!\\\\)(?:(?:\\\\)*ud[89ab][0-9a-f]{2}(?!\\ud[c-f])|(?:\\\\)+ud[c-f]"
                            r"|(?<!\\ud[89ab][0-9a-f]{2}\\)ud[c-f]|\\(?:\\\\)*ud[89ab][0-9a-f]{2}\\ud[c-f])")
LOOPBACK = ("127.0.0.1", "::1")
MAX_IMAGES = 2              # the vision model's images per request by default (deploy/vision/vision.env NSF_VISION_MM_LIMIT)
PARTS = ("text", "image_url")               # the content parts a vision request may hold (inference/gateway.py look)
IMAGE_URL = re.compile(r"data:image/[a-z0-9.+-]+;base64,", re.I)   # an image inside the request, never one fetched
# An image's own limits, as inference/gateway.py checks them before it sends one (held equal by a test): llama-server
# decodes any image it is given whole (stb_image, no pixel limit), so a small file of huge dimensions is refused here.
MAX_IMAGE_PIXELS = 4_194_304
MAX_IMAGE_BYTES = 16 * 1024 * 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
INFLATE_PIECE = 1 << 20     # a PNG's pixel data is inflated this much at a time, counted and dropped
BUSY = "the front is holding other large requests; try again shortly"
SUN_PATH_MAX = 103          # bytes of a Unix socket path: macOS's sun_path holds 104 with the closing NUL
MAX_CONNECTIONS = 64        # handled at once; one more evicts the oldest whose head is still arriving, or is closed
MAX_WAITING = 256           # requests queued for a slot; one more is answered 503
HEAD_SECONDS = 10.0         # a request's whole head (request line and headers) must arrive within this
BODY_SECONDS = 30.0         # its whole body within this (the largest, 8 MiB, takes milliseconds on loopback)
READ_TIMEOUT = 30.0         # seconds of silence on one read (a bound under the two deadlines above)
REAP_POLL = 0.25            # seconds between two looks for connections past their deadline
CONNECT_TIMEOUT = 5.0       # seconds to reach the runtime
HEALTH_TIMEOUT = 5.0        # seconds for the runtime's health answer
RUNTIME_TIMEOUT = 900.0     # seconds of silence from the runtime while it answers (a long prompt's first token)
WATCH_POLL = 0.1            # seconds between two looks at whether a client is still there
DRAIN_SECONDS = 0.5         # after refusing a request whose body was not read: what still comes is read and dropped
DRAIN_BYTES = 16 << 20      # ... for this long and this much at most (so the close does not reset the answer)
CHUNK = 65536
KEY_MAX = 4096
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
SHA256 = re.compile(r"[0-9a-f]{64}")
FORWARDED = ("content-type", "accept")                 # request headers passed to the runtime
HEADER_VALUE = re.compile(r"[\x21-\x7e][\x20-\x7e]*")    # a forwarded header's value: printable ASCII, no CR/LF
LENGTH = re.compile(r"[0-9]{1,10}")
RETURNED = ("content-type", "cache-control")           # reply headers passed back to the client


class Refused(SystemExit):
    """A configuration the front will not start with; the message says which."""

    def __init__(self, message):
        super().__init__(f"front.py: {message}")


def log(message):
    print(time.strftime("%Y-%m-%dT%H:%M:%S"), message, flush=True)


# ---- configuration --------------------------------------------------------------------------------------------------

def read_key(path) -> bytes:
    """The key of a 0600 file of this account: a regular file, not a link, owned by this user, that no other account
    can read or write. Refused otherwise, as a key other accounts can read is not a key."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError as error:
        raise Refused(f"the key file cannot be opened ({error.strerror})") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise Refused("the key file is not a regular file")
        if info.st_uid != os.geteuid():
            raise Refused("the key file belongs to another account")
        if info.st_mode & 0o077:
            raise Refused("other accounts can reach the key file (its mode must be 0600)")
        data = os.read(fd, KEY_MAX + 1)
    finally:
        os.close(fd)
    key = data.strip()
    if not key or len(data) > KEY_MAX or any(b < 0x21 or b > 0x7e for b in key):
        raise Refused("the key file holds no key (one line of printable characters)")
    return key


@dataclass(frozen=True)
class Upstream:
    """Where the runtime listens: a Unix socket (`path`) or a loopback port (`host`, `port`)."""
    path: str | None = None
    host: str | None = None
    port: int | None = None

    def connect(self, timeout) -> http.client.HTTPConnection:
        if self.path is not None:
            return _UnixConnection(self.path, timeout)
        return http.client.HTTPConnection(self.host, self.port, timeout=timeout)


class _UnixConnection(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__("localhost", timeout=timeout)
        self.unix_path = path

    def connect(self):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        try:
            sock.connect(self.unix_path)
        except OSError:
            sock.close()
            raise
        self.sock = sock


def parse_upstream(text) -> Upstream:
    """unix:/absolute/path in a folder of this account that no other account can enter, or http://127.0.0.1:PORT
    (http://[::1]:PORT). Anything else is refused: the runtime is on this computer, reached by number."""
    text = str(text)
    if text.startswith("unix:"):
        path = text[len("unix:"):]
        if not os.path.isabs(path):
            raise Refused("--upstream unix: wants an absolute path")
        if len(os.fsencode(path)) > SUN_PATH_MAX:
            raise Refused(f"the runtime's socket path is longer than {SUN_PATH_MAX} bytes (macOS cannot bind it)")
        folder = os.path.realpath(os.path.dirname(path))
        check_folder(folder)
        path = os.path.join(folder, os.path.basename(path))
        if len(os.fsencode(path)) > SUN_PATH_MAX:
            raise Refused(f"the runtime's socket path is longer than {SUN_PATH_MAX} bytes (macOS cannot bind it)")
        return Upstream(path=path)
    found = re.fullmatch(r"http://(127\.0\.0\.1|\[::1\]):(\d{1,5})", text)
    if not found or not 0 < int(found.group(2)) < 65536:
        raise Refused("--upstream wants unix:/path or http://127.0.0.1:PORT (or http://[::1]:PORT)")
    return Upstream(host=found.group(1).strip("[]"), port=int(found.group(2)))


def check_folder(folder):
    """The (resolved) folder of the runtime's socket: a real folder of this account that no other account can
    enter, and every folder above it owned by root or this account and writable by no one else, unless sticky (as
    /tmp is: there no one else can rename or remove what is ours). So no other account can put its own socket in
    the runtime's place."""
    try:
        info = os.lstat(folder)
    except OSError:
        raise Refused("the folder of the runtime's socket does not exist") from None
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise Refused("the folder of the runtime's socket must be this account's alone (mode 0700)")
    parent = os.path.dirname(folder)
    while True:
        info = os.lstat(parent)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, os.geteuid()) or (
                info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX):
            raise Refused(f"a folder above the runtime's socket ({parent}) can be changed by another account")
        if parent == os.path.dirname(parent):
            return
        parent = os.path.dirname(parent)


def _listening(sock) -> bool:
    """Whether a TCP socket listens. macOS has no SO_ACCEPTCONN for getsockopt (ENOPROTOOPT, seen on the runner):
    there, the state in TCP_CONNECTION_INFO (struct tcp_connection_info, first byte tcpi_state; TCPS_LISTEN is 1).
    OSError when it cannot be read (not a TCP socket, for one)."""
    if sys.platform == "darwin":
        return sock.getsockopt(socket.IPPROTO_TCP, getattr(socket, "TCP_CONNECTION_INFO", 0x106), 256)[0] == 1
    return bool(sock.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN))


def adopt(fd, port) -> socket.socket:
    """--listen-fd: the listening socket the launcher hands over (bound by launchd on 127.0.0.1; front.sb lets the
    front bind no TCP port at all). Refused unless it is a listening TCP socket on 127.0.0.1 or ::1 and `port`. It
    is made blocking: a socket accepted from a non-blocking one is non-blocking on macOS."""
    try:
        sock = socket.socket(fileno=int(fd))
    except (OSError, ValueError) as error:
        raise Refused(f"--listen-fd {fd} is not a socket ({getattr(error, 'strerror', None) or error})") from None
    try:
        listening = _listening(sock)
        address = sock.getsockname()
    except OSError as error:
        raise Refused(f"--listen-fd {fd} cannot be read ({error.strerror})") from None
    if sock.family not in (socket.AF_INET, socket.AF_INET6) or sock.type != socket.SOCK_STREAM or not listening or \
            address[0] not in LOOPBACK or address[1] != port:
        raise Refused(f"--listen-fd {fd} is not a TCP listener on 127.0.0.1 or ::1 and port {port}")
    sock.setblocking(True)
    return sock


def check_host(host) -> str:
    """X1: a loopback address given by number; 0.0.0.0, ::, a LAN address or a name are refused."""
    try:
        address = ipaddress.ip_address(str(host))
    except ValueError:
        raise Refused(f"refusing to listen on {host!r}: give 127.0.0.1 or ::1") from None
    if str(address) not in LOOPBACK:
        raise Refused(f"refusing to listen on {address}: only 127.0.0.1 or ::1")
    return str(address)


@dataclass
class Config:
    kind: str
    served_name: str
    key: bytes = field(repr=False)
    upstream: Upstream
    loaded_sha256: str | None = None
    slots: int = 1
    max_waiting: int = MAX_WAITING
    max_request: int = 0                 # 0: the kind's cap
    max_reply: int = 0
    max_images: int = MAX_IMAGES         # kind vision: images in one request
    started: float = field(default_factory=time.time)

    def __post_init__(self):
        if self.kind not in KINDS:
            raise Refused(f"--kind is one of {', '.join(KINDS)}")
        if not NAME.fullmatch(self.served_name or ""):
            raise Refused("--served-name is 1-128 letters, digits and . _ : -, starting with a letter or digit")
        if self.loaded_sha256 is not None and not SHA256.fullmatch(self.loaded_sha256):
            raise Refused("--loaded-sha256 is 64 lower-case hexadecimal digits")
        if not 1 <= self.slots <= 256:
            raise Refused("--slots is from 1 to 256")
        if not 1 <= self.max_images <= 16:
            raise Refused("--max-images is from 1 to 16")
        if not self.key:
            raise Refused("no key")
        spec = KINDS[self.kind]
        self.max_request = self.max_request or spec["max_request"]
        self.max_reply = self.max_reply or spec["max_reply"]

    @property
    def budget(self) -> int:
        return KINDS[self.kind]["budget"]

    @property
    def routes(self):
        return KINDS[self.kind]["routes"]


# ---- the admission queue and the figures ----------------------------------------------------------------------------

class Admission:
    """The runtime's slots, given by priority (lower first, then arrival), and the three figures of /metrics."""

    def __init__(self, slots, max_waiting):
        self.slots, self.max_waiting = slots, max_waiting
        self.cond = threading.Condition()
        self.running = self.success = 0
        self.queue: list = []
        self.order = itertools.count()

    @property
    def waiting(self) -> int:
        return len(self.queue)

    def enter(self, priority, gone) -> bool | None:
        """True once a slot is this request's; False when its client went away while it waited (`gone()`); None
        when the queue is full."""
        with self.cond:
            if self.running < self.slots and not self.queue:
                self.running += 1
                return True
            if len(self.queue) >= self.max_waiting:
                return None
            entry = (priority, next(self.order))
            heapq.heappush(self.queue, entry)
            while True:
                if self.queue[0] == entry and self.running < self.slots:
                    heapq.heappop(self.queue)
                    self.running += 1
                    self.cond.notify_all()
                    return True
                self.cond.wait(WATCH_POLL)
                if gone():
                    self.queue.remove(entry)
                    heapq.heapify(self.queue)
                    self.cond.notify_all()
                    return False

    def leave(self, succeeded):
        with self.cond:
            self.running -= 1
            self.success += bool(succeeded)
            self.cond.notify_all()

    def metrics(self, served_name) -> str:
        labels = f'{{model_name="{served_name}",source="front"}}'
        with self.cond:
            running, waiting, success = self.running, len(self.queue), self.success
        return (
            "# HELP vllm:num_requests_running Requests the NeuroSciFi front passed to the runtime and has not seen "
            "finish (counted by the front, not by the runtime).\n"
            "# TYPE vllm:num_requests_running gauge\n"
            f"vllm:num_requests_running{labels} {float(running)}\n"
            "# HELP vllm:num_requests_waiting Requests the NeuroSciFi front holds until a slot of the runtime is free "
            "(counted by the front).\n"
            "# TYPE vllm:num_requests_waiting gauge\n"
            f"vllm:num_requests_waiting{labels} {float(waiting)}\n"
            "# HELP vllm:request_success_total Requests the runtime answered with success and the NeuroSciFi front "
            "relayed whole (counted by the front).\n"
            "# TYPE vllm:request_success_total counter\n"
            f"vllm:request_success_total{labels} {float(success)}\n")


# ---- the server -----------------------------------------------------------------------------------------------------

class FrontServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, host, port, config: Config, sock=None):
        """Bound to `host`:`port`, or serving `sock`, a listening socket handed over (adopt()): then nothing is
        bound here, and `host` and `port` are the socket's own."""
        if sock is not None:
            host, port = sock.getsockname()[:2]
        self.address_family = socket.AF_INET6 if ":" in host else socket.AF_INET
        self.config = config
        self.admission = Admission(config.slots, config.max_waiting)
        self.active = 0
        self.active_lock = threading.Lock()
        self.deadlines: dict = {}       # connection -> (deadline, evictable: its head is still arriving), in order
        self.reaped = threading.Event()
        self.held = 0                   # what the requests being read and answered are charged now (Config.budget)
        self.held_lock = threading.Lock()
        super().__init__((check_host(host), port), Handler, bind_and_activate=sock is None)
        if sock is not None:
            self.socket.close()         # the unbound socket TCPServer made
            self.socket = sock
            self.server_name, self.server_port = host, port
        self.reaper = threading.Thread(target=self.reap, name="nsf-front-reaper", daemon=True)
        self.reaper.start()

    def handle_error(self, request, client_address):
        """Only the kind of the failure: never a traceback, which can hold a request's text."""
        log(f"a connection failed: {sys.exc_info()[0].__name__}")

    def server_close(self):
        self.reaped.set()
        if self.reaper.is_alive():
            self.reaper.join()
        super().server_close()

    def due(self, sock, seconds, evictable):
        """`sock` is closed if what it must send has not all arrived within `seconds` from now."""
        with self.active_lock:
            self.deadlines.pop(sock, None)
            self.deadlines[sock] = (time.monotonic() + seconds, evictable)

    def arrived(self, sock):
        with self.active_lock:
            self.deadlines.pop(sock, None)

    @staticmethod
    def _cut(sock):
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def reap(self):
        """M1: a connection whose head or body has not arrived by its deadline is closed, so idle or dripping
        connections cannot hold the front's room for long."""
        while not self.reaped.wait(REAP_POLL):
            now = time.monotonic()
            with self.active_lock:      # cut under the lock: shutdown_request forgets a connection before closing it
                for sock in [sock for sock, (deadline, _) in self.deadlines.items() if deadline <= now]:
                    del self.deadlines[sock]
                    self._cut(sock)

    def shutdown_request(self, request):
        with self.active_lock:
            self.deadlines.pop(request, None)
        super().shutdown_request(request)

    def server_bind(self):
        """Bind without the reverse name lookup HTTPServer.server_bind makes (it can take seconds on macOS)."""
        host = self.server_address[0]
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = host, self.server_address[1]

    def process_request(self, request, client_address):
        with self.active_lock:
            full = self.active >= MAX_CONNECTIONS
            if full:            # room is made by the oldest connection whose head is still arriving, if any
                evicted = next((sock for sock, (_, evictable) in self.deadlines.items() if evictable), None)
                if evicted is not None:
                    del self.deadlines[evicted]
                    self._cut(evicted)          # its thread sees the end of its input and leaves
                    full = False
            if not full:
                self.active += 1
                self.deadlines[request] = (time.monotonic() + HEAD_SECONDS, True)
        if full:
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            with self.active_lock:
                self.active -= 1
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self.active_lock:
                self.active -= 1


def _gone(sock) -> bool:
    """Whether the client has closed its side (a read would end) or broken the connection. Data waiting (a client
    that sends more) is not gone."""
    try:
        readable, _, _ = select.select([sock], [], [], 0)
        if not readable:
            return False
        return sock.recv(1, socket.MSG_PEEK) == b""
    except (OSError, ValueError):
        return True


class _Watch:
    """While the runtime answers: when the client goes away, close the connection to the runtime (X3)."""

    def __init__(self, client, runtime):
        self.client, self.runtime = client, runtime
        self.done = threading.Event()
        self.left = False
        self.thread = threading.Thread(target=self.run, name="nsf-front-watch", daemon=True)

    def run(self):
        while not self.done.wait(WATCH_POLL):
            try:
                readable, _, _ = select.select([self.client], [], [], 0)
            except (OSError, ValueError):
                readable = [self.client]
            if not readable:
                continue
            try:
                ended = self.client.recv(1, socket.MSG_PEEK) == b""
            except OSError:
                ended = True
            if not ended:
                return                     # the client sends more: it is there; nothing more to watch
            self.left = True
            try:
                self.runtime.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            return

    def stop(self):
        self.done.set()
        if self.thread.is_alive():
            self.thread.join()


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "nsf-front"
    sys_version = ""
    timeout = READ_TIMEOUT
    reserved = 0                         # what this request holds of FrontServer.held (Config.budget)

    def log_message(self, *args):        # nothing about a request is logged
        return

    @property
    def config(self) -> Config:
        return self.server.config

    def parse_request(self):
        parsed = super().parse_request()
        if parsed:
            self.server.arrived(self.connection)          # the head is in: its deadline is met
        return parsed

    def addressed(self) -> bool:
        """L3: the Host a request names is this front's own (127.0.0.1, [::1] or localhost, and its port), so a web
        page that renamed itself to a loopback address (DNS rebinding) gets nothing, not even /health."""
        port = self.server.server_port
        hosts = self.headers.get_all("Host") or []
        if len(hosts) == 1 and hosts[0] in (f"127.0.0.1:{port}", f"[::1]:{port}", f"localhost:{port}"):
            return True
        self.refuse(400, "this front answers only requests for its own loopback address and port")
        return False

    # -- replies --
    def reply(self, status, body, headers=None):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.close_connection = True
        self.send_response(status)
        sent = {"Content-Type": "application/json", **(headers or {}), "Content-Length": str(len(data)),
                "Connection": "close"}
        for name, value in sent.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def error(self, status, message):
        self.reply(status, {"error": {"message": message, "type": http.client.responses.get(status, "Error"),
                                      "code": status}})

    def refuse(self, status, message):
        """An error for a request whose body was not read: answered first, then what the client still sends is read
        and dropped (bounded) until it closes, so that closing does not reset the connection before the client has
        read the answer."""
        self.error(status, message)
        try:
            self.connection.shutdown(socket.SHUT_WR)
            end, left = time.monotonic() + DRAIN_SECONDS, DRAIN_BYTES
            while left > 0 and time.monotonic() < end:
                self.connection.settimeout(max(0.01, end - time.monotonic()))
                data = self.connection.recv(CHUNK)
                if not data:
                    break
                left -= len(data)
        except OSError:
            pass

    def keyed(self) -> bool:
        given = self.headers.get("Authorization") or ""
        scheme, _, token = given.partition(" ")
        return scheme.lower() == "bearer" and hmac.compare_digest(token.strip().encode("latin-1", "replace"),
                                                                  self.config.key)

    # -- routes --
    def do_GET(self):                    # noqa: N802 - the base class's naming
        if not self.addressed():
            return
        path = self.path.split("?", 1)[0]
        if path == "/health":
            return self.health()
        if path == "/metrics":
            return self.reply(200, self.server.admission.metrics(self.config.served_name).encode(),
                              {"Content-Type": "text/plain; version=0.0.4; charset=utf-8"})
        if not self.keyed():
            return self.error(401, "a valid key is required")
        if path == "/v1/models":
            return self.reply(200, {"object": "list", "data": [
                {"id": self.config.served_name, "object": "model", "created": int(self.config.started),
                 "owned_by": "neuroscifi-front"}]})
        if path in self.config.routes:
            return self.error(405, "this route takes POST")
        return self.error(404, "no such route")

    def do_POST(self):                   # noqa: N802
        if not self.addressed():
            return
        path = self.path.split("?", 1)[0]
        if not self.keyed():
            return self.refuse(401, "a valid key is required")
        if path not in self.config.routes:
            if path in ("/health", "/metrics", "/v1/models"):
                return self.refuse(405, "this route takes GET")
            return self.refuse(404, "no such route")
        self.relay(path)

    def do_PUT(self):                    # noqa: N802
        if self.addressed():
            self.refuse(405, "not allowed")

    do_DELETE = do_PATCH = do_PUT

    def health(self):
        """The runtime's own health, asked now: 200 when it answers 200, 503 otherwise (loading or not answering).
        X-NSF-Loaded-Sha256: the launcher's digest, else the runtime's own."""
        status, loaded = 503, None
        conn = self.config.upstream.connect(HEALTH_TIMEOUT)
        try:
            conn.request("GET", KINDS[self.config.kind]["health"])
            answer = conn.getresponse()
            answer.read(CHUNK)
            status = 200 if answer.status == 200 else 503
            loaded = (answer.getheader("X-NSF-Loaded-Sha256") or "").strip().lower()
        except (OSError, http.client.HTTPException):
            pass
        finally:
            conn.close()
        sha = self.config.loaded_sha256 or (loaded if loaded and SHA256.fullmatch(loaded) else None)
        self.reply(status, {"status": "ok" if status == 200 else "the runtime is not ready"},
                   {"X-NSF-Loaded-Sha256": sha} if sha else None)

    def body(self) -> bytes | None:
        """The request's body (Content-Length, at most the cap), or None after answering why not."""
        sizes = self.headers.get_all("Content-Length") or []
        if self.headers.get("Transfer-Encoding") is not None or len(sizes) != 1 or not LENGTH.fullmatch(sizes[0]):
            self.refuse(411, "a request body needs one Content-Length")
            return None
        size = int(sizes[0])
        if size > self.config.max_request:
            self.refuse(413, f"a request is at most {self.config.max_request} bytes")
            return None
        if not self.hold(PARSE_FACTOR * size):
            self.refuse(503, BUSY)
            return None
        self.server.due(self.connection, BODY_SECONDS, False)
        try:
            data = self.rfile.read(size)
        except OSError:
            data = b""
        self.server.arrived(self.connection)
        if len(data) != size:
            self.close_connection = True
            return None
        return data

    def hold(self, amount) -> bool:
        """Charge this request `amount` more of the kind's budget; False (nothing charged) when it would go over."""
        budget = self.config.budget
        if not budget:
            return True
        with self.server.held_lock:
            if self.server.held + amount > budget:
                return False
            self.server.held += amount
            self.reserved += amount
        return True

    def checked(self, data) -> dict | None:
        """The request's JSON object, or None after refusing it (400; 503 when parsing it would go over the budget).
        Read strictly (UTF-8 only, no NaN or Infinity, nesting Python can follow, an object at the top), and what is
        passed on is that object written again (written()), never the bytes received: a body read otherwise by the
        runtime than here cannot slip past the checks."""
        tokens = data.count(b",") + data.count(b":") + data.count(b"[") + data.count(b"{") + 1
        more = (parse_factor(data) - PARSE_FACTOR) * len(data) + TOKEN_BYTES * tokens
        if not self.hold(more):
            if PARSE_FACTOR * len(data) + more > self.config.budget:
                self.error(413, "the request would cost the front more to read than it ever holds at once")
            else:
                self.error(503, BUSY)
            return None
        try:
            payload = json.loads(data.decode("utf-8"), parse_constant=_no_constant)
        except (ValueError, RecursionError):
            payload = None
        if not isinstance(payload, dict):
            self.error(400, "the request is not one JSON object")
            return None
        return payload

    def written(self, payload) -> bytes | None:
        """The checked request as the runtime is given it (ASCII JSON: every other character as its \\u escape), or
        None after refusing it (400): a lone surrogate (an escape such as \\ud800 with no pair, which no UTF-8 holds)
        is refused here rather than left to the runtime's parser."""
        try:
            text = json.dumps(payload, allow_nan=False)
        except (ValueError, RecursionError):
            text = None
        if text is None or "\\ud" in text and LONE_SURROGATE.search(text):
            self.error(400, "the request is not one JSON object")
            return None
        return text.encode("ascii")

    def priority(self, data) -> tuple[int, bytes] | None:
        """(priority, the request without it, written again) for a model request; None after refusing it: a body
        that is not one JSON object, or a priority that is not a whole number."""
        if not KINDS[self.config.kind]["priority"]:
            return 0, data
        payload = self.checked(data)
        if payload is None:
            return None
        value = payload.pop("priority", 0)
        if not isinstance(value, int) or isinstance(value, bool):
            self.error(400, "priority must be a whole number")
            return None
        data = self.written(payload)
        return None if data is None else (value, data)

    def vision(self, data) -> bytes | None:
        """A vision request as llama-server takes it, written again, or None after refusing it (400): a body that is
        not one JSON object, more images than allowed, a content part other than text and an image inside the
        request, an image that is not a PNG within the gateway's limits, or a structured output other
        than vLLM's {"json": SCHEMA}, which is passed on as llama-server's `json_schema`."""
        payload = self.checked(data)
        if payload is None:
            return None
        images = 0
        messages = payload.get("messages")
        for message in messages if isinstance(messages, list) else ():
            content = message.get("content") if isinstance(message, dict) else None
            for part in content if isinstance(content, list) else ():
                kind = part.get("type") if isinstance(part, dict) else None
                if kind not in PARTS:
                    self.error(400, "a content part is text or image_url here (no video, audio or file)")
                    return None
                if kind == "image_url":
                    url = (part.get("image_url") or {}).get("url") if isinstance(part.get("image_url"), dict) \
                        else None
                    if not isinstance(url, str) or not IMAGE_URL.match(url):
                        self.error(400, "an image is sent inside the request (data:image/...;base64,), never by "
                                        "an address")
                        return None
                    images += 1
                    if images > self.config.max_images:
                        break
                    why = image_refusal(url)
                    if why:
                        self.error(400, why)
                        return None
        if images > self.config.max_images:
            self.error(400, f"at most {self.config.max_images} images in a request")
            return None
        if "structured_outputs" in payload:
            wanted = payload.pop("structured_outputs")
            if not isinstance(wanted, dict) or set(wanted) != {"json"}:
                self.error(400, "only structured_outputs.json (a JSON schema) is supported here")
                return None
            if "json_schema" in payload or "response_format" in payload or "grammar" in payload:
                self.error(400, "structured_outputs and json_schema, response_format or grammar do not go together")
                return None
            schema = wanted["json"]
            if isinstance(schema, str):
                try:
                    schema = json.loads(schema, parse_constant=_no_constant)
                except (ValueError, RecursionError):
                    schema = None
            if not isinstance(schema, dict):
                self.error(400, "structured_outputs.json must be a JSON schema (an object)")
                return None
            payload["json_schema"] = schema
        return self.written(payload)

    def relay(self, path):
        for name in FORWARDED:                # L1: only a plain printable value is passed on
            value = self.headers.get(name)
            if value is not None and not HEADER_VALUE.fullmatch(value):
                return self.refuse(400, f"the {name} header is not a plain printable value")
        try:
            self.relay_body(path)
        finally:
            if self.reserved:
                with self.server.held_lock:
                    self.server.held -= self.reserved
                self.reserved = 0

    def relay_body(self, path):
        data = self.body()
        if data is None:
            return
        ranked = self.priority(data)
        if ranked is None:
            return
        priority, data = ranked
        if self.config.kind == "vision":
            data = self.vision(data)
            if data is None:
                return
        admission = self.server.admission
        admitted = admission.enter(priority, lambda: _gone(self.connection))
        if admitted is None:
            return self.error(503, "too many requests are waiting")
        if not admitted:
            self.close_connection = True
            return
        succeeded = False
        conn = self.config.upstream.connect(CONNECT_TIMEOUT)
        self.watch = answer = None
        self.head_sent = False
        try:
            conn.connect()
            conn.sock.settimeout(RUNTIME_TIMEOUT)
            self.watch = _Watch(self.connection, conn.sock)
            self.watch.thread.start()
            headers = {name: self.headers[name] for name in FORWARDED if self.headers.get(name)}
            headers["Content-Length"] = str(len(data))
            conn.request("POST", path, body=data, headers=headers)
            answer = conn.getresponse()
            succeeded = self.relay_reply(answer)
        except (OSError, http.client.HTTPException):
            if not self.head_sent and not (self.watch and self.watch.left):
                try:
                    self.error(502, "the runtime did not answer")
                except OSError:
                    pass
        finally:
            if self.watch is not None:
                self.watch.stop()
            if answer is not None:
                answer.close()             # the reply holds the socket open too: both, so the runtime sees the end
            conn.close()
            admission.leave(succeeded and not (self.watch and self.watch.left))
            self.close_connection = True

    def relay_reply(self, answer) -> bool:
        """Pass the runtime's reply on; whether it was relayed whole with a 2xx status."""
        cap = self.config.max_reply
        headers = {name.title(): answer.getheader(name) for name in RETURNED if answer.getheader(name)}
        size = answer.length               # what is left to read: it falls as the body is read
        if size is not None and not answer.chunked:
            if size > cap:
                self.head_sent = True
                self.error(502, f"the runtime's reply is larger than {cap} bytes")
                return False
            data = answer.read(size)
            if len(data) != size:
                raise http.client.IncompleteRead(data, size - len(data))
            self.head_sent = True
            self.reply(answer.status, data, headers | {"Content-Type": headers.get("Content-Type",
                                                                                  "application/octet-stream")})
            return 200 <= answer.status < 300
        self.close_connection = True
        self.head_sent = True
        self.send_response(answer.status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("Connection", "close")
        self.end_headers()
        sent = 0
        while True:
            piece = answer.read1(CHUNK)
            if not piece:
                break
            sent += len(piece)
            if sent > cap:
                self.connection.shutdown(socket.SHUT_RDWR)      # no closing chunk: the client sees a cut reply
                return False
            self.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece))
            self.wfile.flush()
        if self.watch.left:                                     # the runtime's side was closed for a client gone
            return False
        self.wfile.write(b"0\r\n\r\n")
        self.wfile.flush()
        return 200 <= answer.status < 300


def parse_factor(data) -> int:
    """How many times its size a body may cost the front to read, check and write again, by the widest character it
    can make Python hold (the figures above PARSE_FACTOR)."""
    if ASTRAL.search(data):
        return ASTRAL_FACTOR
    if WIDE.search(data):
        return WIDE_FACTOR
    return PARSE_FACTOR


def _no_constant(name):
    raise ValueError(f"{name} is not JSON")


def png_size(data) -> tuple[int, int] | None:
    """(width, height) of a PNG from its IHDR, which must be its first chunk, else None."""
    if not data.startswith(PNG_SIGNATURE) or len(data) < 24 or data[12:16] != b"IHDR":
        return None
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def png_inflates_within(data, width, height) -> bool:
    """Whether a PNG's pixel data (its IDAT chunks, joined as a decoder joins them) inflates to no more than its
    IHDR's size allows at the deepest format (8 bytes a pixel, a filter byte a row) and some slack. llama-server's
    decoder (stb_image) inflates whatever is there, up to 2 GiB, before it looks at the size: a 1 MB file that says
    1 x 1 could take a GiB. Inflated here in INFLATE_PIECE pieces, counted and dropped; damaged data is refused."""
    bound = height * (1 + width * 8) + 8 * height + 1024
    view, at, total = memoryview(data), 8, 0
    inflate = zlib.decompressobj()
    try:
        while at + 8 <= len(data):
            length, kind = int.from_bytes(data[at:at + 4], "big"), data[at + 4:at + 8]
            if kind == b"IEND":
                break
            if kind == b"IDAT":
                pending = view[at + 8:at + 8 + length]
                while True:
                    total += len(inflate.decompress(pending, INFLATE_PIECE))
                    if total > bound:
                        return False
                    pending = inflate.unconsumed_tail
                    if not pending:
                        break
            at += 12 + length
        while True:                               # what the inflater still holds once all its input is in
            piece = inflate.decompress(b"", INFLATE_PIECE)
            total += len(piece)
            if total > bound:
                return False
            if not piece:
                break
    except zlib.error:
        return False
    return True


def image_refusal(url) -> str | None:
    """Why an image (a data: URL whose prefix IMAGE_URL matched) is refused, else None: its base64 is not strict,
    it is not a PNG (inference/gateway.py sends nothing else), it is larger than the gateway sends (MAX_IMAGE_BYTES,
    MAX_IMAGE_PIXELS), or its pixel data inflates to more than its size allows."""
    try:
        data = base64.b64decode(url[url.index(",") + 1:], validate=True)
    except (binascii.Error, ValueError):
        return "an image's base64 cannot be read"
    if len(data) > MAX_IMAGE_BYTES:
        return f"an image is at most {MAX_IMAGE_BYTES} bytes"
    size = png_size(data)
    if size is None:
        return "an image is a PNG here, with its size in its header"
    width, height = size
    if not width or not height or width * height > MAX_IMAGE_PIXELS:
        return f"an image is at most {MAX_IMAGE_PIXELS} pixels ({width}x{height} was sent)"
    if not png_inflates_within(data, width, height):
        return f"an image's pixel data is more than its {width}x{height} pixels hold, or damaged"
    return None


# ---- running it -----------------------------------------------------------------------------------------------------

def serve(host, port, config, sock=None) -> FrontServer:
    """A FrontServer bound (port 0: any free port), or on `sock` (adopt()), not yet serving: call serve_forever()."""
    return FrontServer(host, port, config, sock)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--kind", required=True, choices=sorted(KINDS))
    ap.add_argument("--port", required=True, type=int)
    ap.add_argument("--host", default="127.0.0.1", help="127.0.0.1 (default) or ::1; nothing else")
    ap.add_argument("--served-name", required=True, help="the name /v1/models answers")
    ap.add_argument("--key-file", required=True, help="the service's key, a 0600 file of this account")
    ap.add_argument("--upstream", required=True, help="unix:/path (preferred) or http://127.0.0.1:PORT")
    ap.add_argument("--loaded-sha256", help="the digest the launcher computed of the files it passed (X5)")
    ap.add_argument("--slots", type=int, default=1, help="requests the runtime works on at once (its --parallel)")
    ap.add_argument("--max-images", type=int, default=MAX_IMAGES, help="kind vision: images in one request")
    ap.add_argument("--listen-fd", type=int, help="the listening socket of --port, handed over as this descriptor "
                                                  "(a Mac's launcher: nothing is bound then)")
    a = ap.parse_args(argv)
    if not 0 < a.port < 65536:
        raise Refused("--port is from 1 to 65535")
    sock = None if a.listen_fd is None else adopt(a.listen_fd, a.port)
    config = Config(kind=a.kind, served_name=a.served_name, key=read_key(os.path.expanduser(a.key_file)),
                    upstream=parse_upstream(a.upstream), loaded_sha256=a.loaded_sha256, slots=a.slots,
                    max_images=a.max_images)
    server = serve(a.host, a.port, config, sock)
    stop = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    thread = threading.Thread(target=server.serve_forever, name="nsf-front", daemon=True)
    thread.start()
    log(f"front for {config.kind} ({config.served_name}) on {server.server_name}:{server.server_port}"
        + (" (a socket handed over)" if sock is not None else ""))
    stop.wait()
    server.shutdown()
    server.server_close()
    thread.join()
    log("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
