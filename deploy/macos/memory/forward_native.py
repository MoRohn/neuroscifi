#!/usr/bin/env python3
"""Memory by meaning on a Mac (package MS-26): the DGX Spark's own deploy/memory/forward.py, imported and not edited,
serving listening sockets it is handed instead of binding its ports.

What this file adds, and nothing else: each port of --listen is served on the listening socket its launcher
(deploy/macos/memory/launch.py forward) hands over as a descriptor (--listen-fd PORT=FD), bound by launchd on
127.0.0.1 (the agent's Sockets entry). Under deploy/macos/sandbox/forward.sb, which allows no TCP bind at all, the
forwarder cannot bind anything itself: a sandbox rule names a port, never an address, so a rule that let it bind its
port let it bind 0.0.0.0 and :: too (docs/platform/MACOS_FRONT_AND_SANDBOXES.md). Every handed-over socket is checked
before it is served: a listening TCP socket on 127.0.0.1 or ::1 and its port, one for every port of --listen.

  forward_native.py --code DEPLOY/memory --listen 18441=/path/embed.sock --listen-fd 18441=3 ...

The Forwarder (its joining, its bounds, its draining) is the Spark's. The standard library only; run as
`python3 -I -S -B forward_native.py ...`."""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
from pathlib import Path
import signal
import socket
import sys

LOOPBACK = ("127.0.0.1", "::1")


def load_forward(code):
    """deploy/memory/forward.py as a module of its own (a script folder is not on the path under python -I)."""
    spec = importlib.util.spec_from_file_location("nsf_memory_forward", Path(code) / "forward.py")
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


def passed_sockets(values, routes) -> dict:
    """{port: socket} from --listen-fd PORT=FD, one for every port of `routes`, each a listening TCP socket on 127.0.0.1
    or ::1 and that port; SystemExit otherwise. A socket accepted from a non-blocking one is non-blocking on macOS;
    asyncio makes every socket non-blocking itself."""
    passed = {}
    for value in values:
        port, sep, fd = value.partition("=")
        if not sep or not port.isdigit() or int(port) not in routes or not fd.isdigit() or int(port) in passed:
            raise SystemExit(f"forward_native.py: --listen-fd wants PORT=FD for a port of --listen (got {value!r})")
        try:
            sock = socket.socket(fileno=int(fd))
        except OSError as error:
            raise SystemExit(f"forward_native.py: descriptor {fd} is not a socket ({error.strerror})") from None
        try:
            listening = _listening(sock)
            address = sock.getsockname()
        except OSError as error:
            raise SystemExit(f"forward_native.py: descriptor {fd} cannot be read ({error.strerror})") from None
        if sock.family not in (socket.AF_INET, socket.AF_INET6) or sock.type != socket.SOCK_STREAM or \
                not listening or address[0] not in LOOPBACK or address[1] != int(port):
            raise SystemExit(f"forward_native.py: descriptor {fd} is not a TCP listener on 127.0.0.1 or ::1 and "
                             f"port {port}")
        passed[int(port)] = sock
    if set(passed) != set(routes):
        raise SystemExit("forward_native.py: every port of --listen is handed over (--listen-fd PORT=FD)")
    return passed


def handed(forward):
    """The Spark's Forwarder, serving the sockets it is handed (`passed`) instead of binding its ports."""
    class Handed(forward.Forwarder):
        def __init__(self, routes, passed, **kwargs):
            super().__init__(routes, "127.0.0.1", **kwargs)
            self.passed = passed

        async def start(self):
            for port, path in self.routes.items():
                server = await asyncio.start_server(lambda r, w, path=path: self.join(r, w, path),
                                                    sock=self.passed[port], backlog=128)
                self.servers.append(server)
            return [s.sockets[0].getsockname()[1] for s in self.servers]
    return Handed


async def _main(forward, routes, passed):
    forwarder = handed(forward)(routes, passed)
    ports = await forwarder.start()
    forward.log("forwarding " + ", ".join(f"127.0.0.1:{p} -> {path} (a socket handed over)"
                                          for p, path in zip(ports, routes.values())))
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signum, stop.set)
    await stop.wait()
    await forwarder.close()
    forward.log("stopped")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--code", required=True, help="the folder of forward.py (deploy/memory)")
    ap.add_argument("--listen", action="append", default=[], metavar="PORT=PATH",
                    help="a TCP port and the Unix socket its connections are joined to (repeatable)")
    ap.add_argument("--listen-fd", action="append", default=[], metavar="PORT=FD",
                    help="the listening socket of PORT, handed over as descriptor FD (one for every --listen)")
    a = ap.parse_args(argv)
    forward = load_forward(a.code)
    routes = forward.parse_routes(a.listen)
    asyncio.run(_main(forward, routes, passed_sockets(a.listen_fd, routes)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
