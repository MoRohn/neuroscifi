#!/usr/bin/env python3
"""Speech synthesis on a Mac (package MS-22): the DGX Spark's own deploy/voice/tts_server.py, imported and not edited,
served on this Mac's loopback address.

The classes (Engine, State, Handler, Server, VOICES, MAX_BODY ...) are the Spark's: same Kokoro weights, same twelve
voices, same misaki pronunciation markup, same routes, limits and answers. What this file adds, and nothing else:
  - it binds 127.0.0.1 itself (the Spark's main() binds 0.0.0.0 inside a container whose published port is loopback);
  - the device is the launcher's choice: "mps" (Apple's GPU, with PyTorch's CPU fallback for the steps it lacks) or
    "cpu";
  - /health carries X-NSF-Loaded-Sha256, the digest of the catalog's files the launcher checked (the contract's X5);
  - it binds nothing when its launcher hands it the listening socket launchd bound on 127.0.0.1 (--listen-fd, checked
    here: a listening TCP socket on a loopback address and its port), and tts.sb then allows no TCP bind (MS-26);
  - at most MAX_CONNECTIONS connections at once, and each request's head and body must arrive within
    REQUEST_SECONDS in all, and each reply must be taken within REPLY_SECONDS in all: a local process that sends or
    reads a byte at a time cannot hold every slot (the Spark's 30 s timeout per read and per write alone let it).

Run as `<tts venv>/bin/python -I -B tts_native.py --code DIR ...` by deploy/macos/voice/tts_launch.py, under
deploy/macos/sandbox/tts.sb. The standard library and the venv's packages only."""
from __future__ import annotations

import argparse
import importlib.util
import io
import os
from pathlib import Path
import socket
import stat
import sys
import threading
import time

LOOPBACK = "127.0.0.1"
MAX_CONNECTIONS = 16            # at most this many connections served at once (the front's own bound is of this order)
KEY_MAX = 4096
REQUEST_SECONDS = 20.0          # a request's whole head and body must arrive within this (8 KiB at most, on loopback)
REPLY_SECONDS = 20.0            # a reply's head and body must be taken within this, once written (a few MB of audio at
                                # most, which a client on loopback takes in well under a second)


class Refused(Exception):
    pass


def read_key(path) -> str:
    """The key of a 0600 file of this account: a regular file, not a link, owned by this user, that no other account
    can read or write, one line of printable characters. A copy of deploy/macos/front.py's read_key (the sandbox lets
    this process read this folder, not that one)."""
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
    return key.decode("ascii")


def load_server(code):
    """deploy/voice/tts_server.py as a module of its own (a script folder is not on the path under python -I)."""
    spec = importlib.util.spec_from_file_location("nsf_tts_server", Path(code) / "tts_server.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _listening(sock) -> bool:
    """Whether a TCP socket listens. macOS has no SO_ACCEPTCONN for getsockopt (ENOPROTOOPT, seen on the runner):
    there, the state in TCP_CONNECTION_INFO (struct tcp_connection_info, first byte tcpi_state; TCPS_LISTEN is 1).
    OSError when it cannot be read (not a TCP socket, for one)."""
    if sys.platform == "darwin":
        return sock.getsockopt(socket.IPPROTO_TCP, getattr(socket, "TCP_CONNECTION_INFO", 0x106), 256)[0] == 1
    return bool(sock.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN))


def adopt(fd, port) -> socket.socket:
    """--listen-fd: the listening socket the launcher hands over, refused (Refused) unless it is a listening TCP socket
    on 127.0.0.1 or ::1 and `port`; made blocking (one accepted from a non-blocking socket is non-blocking on macOS).
    A copy of deploy/macos/front.py's adopt (the sandbox lets this process read this folder, not that one)."""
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
            address[0] not in (LOOPBACK, "::1") or address[1] != int(port):
        raise Refused(f"--listen-fd {fd} is not a TCP listener on 127.0.0.1 or ::1 and port {port}")
    sock.setblocking(True)
    return sock


class _Deadline(io.RawIOBase):
    """A connection's reads, each given what is left of its request's deadline (`until`, a time.monotonic()), at most
    `timeout`: past the deadline a read raises TimeoutError, which the Spark's handler answers by closing."""

    def __init__(self, sock, timeout):
        self.sock, self.timeout, self.until = sock, timeout, None

    def readable(self):
        return True

    def readinto(self, buffer):
        left = self.timeout if self.until is None else min(self.timeout, self.until - time.monotonic())
        if left <= 0:
            raise TimeoutError("the request did not arrive within its deadline")
        self.sock.settimeout(left)
        return self.sock.recv_into(buffer)


class _Sending(io.RawIOBase):
    """A connection's writes, each given what is left of its reply's deadline (`until`), at most `timeout`: past the
    deadline a write raises TimeoutError, which the Spark's handler answers by closing."""

    def __init__(self, sock, timeout):
        self.sock, self.timeout, self.until = sock, timeout, None

    def writable(self):
        return True

    def write(self, data):
        left = self.timeout if self.until is None else min(self.timeout, self.until - time.monotonic())
        if left <= 0:
            raise TimeoutError("the reply was not taken within its deadline")
        self.sock.settimeout(left)
        self.sock.sendall(data)
        return len(data)


def handler_with_digest(base, digest):
    """The Spark's Handler, whose /health also says which files were loaded (X-NSF-Loaded-Sha256), and whose
    requests must arrive whole within REQUEST_SECONDS and whose replies must be taken whole within REPLY_SECONDS."""
    class Native(base):
        def setup(self):
            super().setup()
            self.rfile.close()                                  # the base's reader, replaced by one with a deadline
            self.reads = _Deadline(self.connection, self.timeout)
            self.rfile = io.BufferedReader(self.reads)
            self.wfile = self.sends = _Sending(self.connection, self.timeout)     # and its writer (unbuffered)

        def handle_one_request(self):
            self.reads.until = time.monotonic() + REQUEST_SECONDS
            self.sends.until = None
            super().handle_one_request()

        def parse_request(self):
            """The Host a request names is this server's own (127.0.0.1, [::1] or localhost, and its port): a web
            page that renamed itself to a loopback address (DNS rebinding) gets nothing, not even /health."""
            if not super().parse_request():
                return False
            port = self.server.server_port
            hosts = self.headers.get_all("Host") or []
            if len(hosts) == 1 and hosts[0] in (f"127.0.0.1:{port}", f"[::1]:{port}", f"localhost:{port}"):
                return True
            self.close_connection = True
            self.reply(400, {"error": "this server answers only requests for its own loopback address and port"})
            return False

        def reply(self, code, body, mime="application/json", extra=None):
            self.reads.until = None                             # the request is in: the reply has its own deadline
            self.sends.until = time.monotonic() + REPLY_SECONDS
            if digest and self.path == "/health":
                extra = {**(extra or {}), "X-NSF-Loaded-Sha256": digest}
            return super().reply(code, body, mime, extra)
    return Native


def bounded(base, limit):
    """The Spark's Server, taking at most `limit` connections at once: another is closed unanswered."""
    class Bounded(base):
        def __init__(self, *args, **kwargs):
            self.slots = threading.BoundedSemaphore(limit)
            super().__init__(*args, **kwargs)

        def process_request(self, request, client_address):
            if not self.slots.acquire(blocking=False):
                self.shutdown_request(request)
                return
            try:
                super().process_request(request, client_address)
            except BaseException:
                self.slots.release()
                raise

        def process_request_thread(self, request, client_address):
            try:
                super().process_request_thread(request, client_address)
            finally:
                self.slots.release()
    return Bounded


def build(code, *, model_dir, device, key, port, digest=None, threads=None, host=LOOPBACK, sock=None):
    """(server, state): the Spark's Server and State on `host`:`port`, or on `sock` (adopt(): nothing is bound then),
    the engine loading in a thread of its own. `host` must be a loopback address."""
    if sock is not None:
        host, port = sock.getsockname()[:2]
    if host not in (LOOPBACK, "::1"):
        raise ValueError(f"speech synthesis binds a loopback address, not {host!r}")
    tts = load_server(code)
    if threads:
        import torch
        torch.set_num_threads(int(threads))
    state = tts.State(key, lambda: tts.Engine(model_dir, device))
    kind = bounded(tts.Server, MAX_CONNECTIONS)
    if sock is not None:
        kind.address_family = sock.family
    server = kind((host, int(port)), handler_with_digest(tts.Handler, digest), bind_and_activate=sock is None)
    if sock is not None:
        server.socket.close()                                   # the unbound socket TCPServer made
        server.socket = sock
        server.server_name, server.server_port = host, int(port)
    server.daemon_threads = True
    server.state = state
    return server, state


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--code", required=True, help="the folder of tts_server.py (deploy/voice)")
    ap.add_argument("--model-dir", required=True, help="the Kokoro-82M folder (the catalog's files)")
    ap.add_argument("--device", choices=("mps", "cpu"), required=True)
    ap.add_argument("--key-file", required=True)
    ap.add_argument("--port", type=int, default=18432)
    ap.add_argument("--loaded-digest", default=None, help="the catalog digest of the files the launcher checked")
    ap.add_argument("--threads", type=int, default=None)
    ap.add_argument("--listen-fd", type=int, default=None,
                    help="the listening socket of --port, handed over as this descriptor (nothing is bound then)")
    a = ap.parse_args(argv)
    try:
        key = read_key(a.key_file)
        sock = None if a.listen_fd is None else adopt(a.listen_fd, a.port)
    except Refused as why:
        print(f"tts: {why}", file=sys.stderr)
        return 2
    if a.device == "mps":                   # the steps Apple's GPU lacks run on the processor, as the design says
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    server, state = build(a.code, model_dir=a.model_dir, device=a.device, key=key, port=a.port,
                          digest=a.loaded_digest, threads=a.threads, sock=sock)
    threading.Thread(target=state.load, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
