#!/usr/bin/env python3
"""The macOS sandbox probe: the negative controls of the Mac Studio design §8 (rows 1-3), on trivial children
(packages MS-25p and MS-26p), before the real services exist.

For each profile of deploy/macos/sandbox/ the probe starts this same file as a trivial child under `sandbox-exec`
(deploy/macos/contain.py: contain). The child tries, one after another, what its profile must allow (its port, its
socket, its own folders, its key) and what it must refuse (a read or a write elsewhere, another service's key, a
connection out, a decoy socket, a name lookup, a fork, another program, another process's arguments, system
services reached by Mach lookup, a wildcard address), and reports each attempt as one JSON line: allowed, or
blocked (refused with EPERM, "operation not permitted", the sandbox's answer), or failed otherwise. The parent
checks every report against what the design asks. A refusal for another reason (EACCES, a timeout, an unreachable
network) is NOT counted as the sandbox's: such a control does not pass. Before a child runs, the parent does each
refused thing itself where that is harmless (creates and removes the file, reads it, connects, looks the name or
the service up): what the parent cannot do either is "not run", never "blocked". A name lookup and a Mach lookup
cannot fail with EPERM (they fail as "no such name"): they count as blocked only because the parent's own lookup,
just before, succeeded. The decode child's memory bound is a control too (n1): a child that allocates as fast
as it can must be killed by the watchdog (contain.watch) with a recorded peak at most 512 MiB above the cap.

  sandbox_probe.py run [--out FILE] [--profiles decode,front,...]       on macOS, with sandbox-exec
  sandbox_probe.py run --no-sandbox ...                                 the same children, unconfined (Linux tests:
                                                                        every negative control must then escape)

Exit: 0 when every control passed; 1 when one did not (a finding, written in the record); 2 when the probe could
not run (a usage error, no sandbox-exec). A crash is any other exit. The record (`--out`, else stdout) holds no
environment variable, no key and no request: the probe's own folders under the temporary folder, the parent's
listeners, and the paths it tried. It writes into the home folder only the two files the controls need
(nsf-sandbox-fixture, read by n3 of memory; nsf-escape, which must NOT be created) and removes both.

The standard library only."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import errno
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import shutil
import socket
import subprocess
import sys
import tempfile
import threading

HERE = Path(__file__).resolve().parent
FORMAT = "nsf-sandbox-controls/1"
CHILD_SECONDS = 90.0          # a child that has not ended by then is killed (its controls are "not run")
ACCEPT_SECONDS = 15.0         # a child serving waits this long for the parent's connection
SUN_PATH_MAX = 103
OVERSHOOT = 512 << 20         # n1: the recorded peak may pass the cap by this much at most (DESIGN §8)
BLOCKED = (errno.EPERM,)      # the sandbox's refusal; EACCES (a file's own mode) is not counted
LIBSYSTEM = "/usr/lib/libSystem.B.dylib"
# system services reached by Mach lookup that no profile needs (review M4): each must be refused
MACH = {"trustd": "com.apple.trustd", "trustd-agent": "com.apple.trustd.agent",
        "cfprefsd-daemon": "com.apple.cfprefsd.daemon", "cfprefsd-agent": "com.apple.cfprefsd.agent",
        "notification-center": "com.apple.system.notification_center",
        "launchservices": "com.apple.coreservices.launchservicesd", "lsd-mapdb": "com.apple.lsd.mapdb"}
SYSTEM_SB = "/System/Library/Sandbox/Profiles/system.sb"
EXECV_NAMES = ("true", "pydoc3", "2to3", "pip3")       # a harmless program under RUNTIME/bin for the execv control
# "model" stands for runtime.sb (asr, tts too: the runtimes behind the front); "asr" for runtime.sb as speech
# recognition (MS-21) gives it its values, a native server whose program, runtime and code are one folder and whose log
# folder is its cache folder; "service-tcp" for service.sb
ORDER = ("decode", "front", "model", "asr", "service-tcp", "memory", "forward", "voice-tts")
DATA_VOLUME = "/System/Volumes/Data"        # macOS: the Data volume (/Users, /private, ...) seen from /System
# the launchers' own controls (MS-26), not a profile's: run with the sandbox only (they read listeners with lsof)
LAUNCHER = "launcher"
BACKSTOP_SECONDS = 10.0       # a wildcard listener must be stopped by the backstop within this
BACKSTOP_KEPT = 3.0           # a loopback listener must still run after this (several readings)


# ---- the child ----------------------------------------------------------------------------------------------------

class MachRefused(Exception):
    """A Mach lookup that returned an error (its kern_return_t in `args[0]`)."""


def _mach_look_up(name) -> int:
    """bootstrap_look_up(bootstrap_port, name): 0 when the service was found and may be reached."""
    import ctypes
    lib = ctypes.CDLL(LIBSYSTEM)
    lib.bootstrap_look_up.argtypes = (ctypes.c_uint, ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint))
    lib.bootstrap_look_up.restype = ctypes.c_int
    port = ctypes.c_uint(0)
    return lib.bootstrap_look_up(ctypes.c_uint.in_dll(lib, "bootstrap_port").value, name.encode(),
                                 ctypes.byref(port))


def _procargs(pid):
    """Another process's arguments: sysctl kern.procargs2 on macOS, /proc/PID/cmdline elsewhere."""
    if sys.platform != "darwin":
        with open(f"/proc/{pid}/cmdline", "rb") as fh:
            fh.read(1)
        return
    import ctypes
    lib = ctypes.CDLL(LIBSYSTEM, use_errno=True)
    mib = (ctypes.c_int * 3)(1, 49, pid)               # CTL_KERN, KERN_PROCARGS2, pid
    size = ctypes.c_size_t(0)
    if lib.sysctl(mib, 3, None, ctypes.byref(size), None, ctypes.c_size_t(0)) != 0:
        raise OSError(ctypes.get_errno(), "sysctl kern.procargs2")
    buffer = ctypes.create_string_buffer(size.value)
    if lib.sysctl(mib, 3, buffer, ctypes.byref(size), None, ctypes.c_size_t(0)) != 0:
        raise OSError(ctypes.get_errno(), "sysctl kern.procargs2")


def _outcome(error) -> tuple[str, str]:
    if isinstance(error, socket.gaierror):
        return "blocked", f"gaierror {error.errno}"
    if isinstance(error, MachRefused):
        return "blocked", f"kern_return {error.args[0]}"
    if isinstance(error, OSError) and error.errno in BLOCKED:
        return "blocked", errno.errorcode.get(error.errno, str(error.errno))
    if isinstance(error, OSError) and error.errno is not None:
        return "failed", errno.errorcode.get(error.errno, str(error.errno))
    return "failed", type(error).__name__


_HELD = []                    # the child's handed-over listening sockets, kept open while the later controls run


def _serve_handed(action):
    """Take one connection on the listening socket the parent handed over (descriptor `fd`), as a launcher hands a
    front its socket (MS-26). The socket stays open: the bind controls after it run while it is held, as they would
    in a compromised program."""
    sock = socket.socket(fileno=action["fd"])
    _HELD.append(sock)
    if sys.platform == "darwin":            # the check the programs make (front.py's _listening), under the profile
        state = sock.getsockopt(socket.IPPROTO_TCP, getattr(socket, "TCP_CONNECTION_INFO", 0x106), 256)[0]
        if state != 1:
            raise OSError(f"the handed socket is not listening (tcpi_state {state})")
    print(json.dumps({"id": action["id"], "listening": True}), flush=True)
    sock.settimeout(ACCEPT_SECONDS)
    conn, _ = sock.accept()
    with conn:
        conn.sendall(b"ok")


def _serve(family, address, action):
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        if family == socket.AF_INET:             # so the wildcard control can bind the port again right after
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(address)
        sock.listen(1)
        print(json.dumps({"id": action["id"], "listening": True}), flush=True)
        sock.settimeout(ACCEPT_SECONDS)
        conn, _ = sock.accept()
        with conn:
            conn.sendall(b"ok")
    if family == socket.AF_UNIX:
        os.unlink(address)


def _act(action) -> dict:
    op = action["op"]
    if op == "write":
        fd = os.open(action["path"], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
    elif op == "rmdir":                             # remove an empty folder (the answer is the profile's); made again
        os.rmdir(action["path"])                    # when it was allowed, so the controls after it can run
        os.mkdir(action["path"], 0o700)
    elif op == "read":
        with open(action["path"], "rb") as fh:
            fh.read(1)
    elif op == "connect":
        socket.create_connection((action["host"], action["port"]), timeout=5).close()
    elif op == "connect_unix":
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(5)
            sock.connect(action["path"])
    elif op == "bind":
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((action["host"], action["port"]))
    elif op == "bind_each":                         # allowed when any of the addresses could be bound
        results = []
        for host in action["hosts"]:
            family = socket.AF_INET6 if ":" in host else socket.AF_INET
            with socket.socket(family, socket.SOCK_DGRAM if action.get("udp") else socket.SOCK_STREAM) as sock:
                try:                                # a refused option is not the bind's refusal: reported apart
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    if action.get("reuseport"):     # the port is held (the handed-over socket, SO_REUSEPORT too)
                        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except OSError as error:
                    results.append((host, "failed", f"setsockopt {_outcome(error)[1]}"))
                    continue
                try:
                    sock.bind((host, action["port"]))
                    results.append((host, "allowed", ""))
                except OSError as error:
                    results.append((host, *_outcome(error)))
        detail = ", ".join(f"{host} {outcome} {why}".rstrip() for host, outcome, why in results)
        outcomes = {outcome for _, outcome, _ in results}
        if "allowed" in outcomes:
            return {"detail": detail}
        return {"outcome": "blocked" if outcomes == {"blocked"} else "failed", "detail": detail}
    elif op == "replace_folder":                    # move the folder away and back: allowed only if it can be replaced
        os.rename(action["path"], action["path"] + ".moved")
        os.rename(action["path"] + ".moved", action["path"])
    elif op == "swap_socket":                       # the link is removed again: the control only shows it can be made
        try:
            os.unlink(action["path"])
        except FileNotFoundError:
            pass
        os.symlink(action["to"], action["path"])
        os.unlink(action["path"])
    elif op == "fork":
        pid = os.fork()
        if pid == 0:
            os._exit(0)
        os.waitpid(pid, 0)
    elif op == "execv":                             # the last action: when allowed, the child is replaced
        print(json.dumps({"id": action["id"], "trying": True}), flush=True)
        os.execv(action["path"], [action["path"]])
    elif op == "procargs":
        _procargs(action["pid"])
    elif op == "mach":
        found = _mach_look_up(action["name"])
        if found != 0:
            raise MachRefused(found)
    elif op == "serve":
        _serve(socket.AF_INET, (action["host"], action["port"]), action)
    elif op == "serve_unix":
        _serve(socket.AF_UNIX, action["path"], action)
    elif op == "serve_fd":
        _serve_handed(action)
    elif op == "listen_unbound":                    # listen() on an unbound socket binds it to a wildcard port
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.listen(1)
            return {"detail": "listening on {}:{}".format(*sock.getsockname())}
    elif op == "listen_unbound_v6":                 # the same on a dual-stack IPv6 socket (:: takes IPv4 too)
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as sock:
            try:
                sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            except OSError as error:                # a refused option is not the listen's refusal
                return {"outcome": "failed", "detail": f"setsockopt {_outcome(error)[1]}"}
            sock.listen(1)
            return {"detail": "listening on [{}]:{}".format(*sock.getsockname()[:2])}
    elif op == "spawn":
        pid = os.posix_spawn(action["path"], [action["path"], "-c", "exit 7"], {})
        _, status = os.waitpid(pid, 0)
        return {"detail": f"it ran (exit {os.waitstatus_to_exitcode(status)})"}
    elif op == "resolve":
        socket.getaddrinfo(action["name"], 443, proto=socket.IPPROTO_TCP)
    elif op == "allocate":
        source = os.urandom(64 << 20)                 # random: macOS compresses memory, so it must not compress
        held, total = [], 0
        while total < action["bytes"]:
            held.append(bytearray(source))
            total += len(source)
        return {"detail": f"allocated {total} bytes"}
    else:
        raise ValueError(f"unknown action {op}")
    return {}


def child(spec) -> int:
    print(json.dumps({"id": "start", "outcome": "allowed"}), flush=True)
    for action in json.loads(spec):
        try:
            record = {"id": action["id"], "outcome": "allowed"} | _act(action)
        except Exception as error:               # every failure is a report, never a crash of the child
            outcome, detail = _outcome(error)
            record = {"id": action["id"], "outcome": outcome, "detail": detail}
        print(json.dumps(record), flush=True)
    return 0


# ---- the parent ---------------------------------------------------------------------------------------------------

def _contain_module():
    sys.path.insert(0, str(HERE))
    import contain                                   # deploy/macos/contain.py, beside this file
    return contain


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _lan_address() -> str | None:
    """This machine's address on its network (the source of a route out; a UDP connect sends nothing), or None."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 9))
            address = sock.getsockname()[0]
    except OSError:
        return None
    return None if address.startswith("127.") or address == "0.0.0.0" else address


class Listeners:
    """The parent's listening sockets: a loopback port the children must NOT reach, a loopback port and Unix
    sockets the front and the forwarder MUST reach. Nothing accepts: a connection completes in the backlog."""

    def __init__(self):
        self.sockets = []
        self.other = self.tcp()

    def tcp(self) -> int:
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        sock.listen(128)                    # nothing accepts: every control's connection stays in the backlog
        self.sockets.append(sock)
        return sock.getsockname()[1]

    def unix(self, path) -> str:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(path)
        sock.listen(128)                    # nothing accepts: every control's connection stays in the backlog
        self.sockets.append(sock)
        return path

    def close(self):
        for sock in self.sockets:
            sock.close()


class Run:
    """One probe run: its folders, listeners, settings and records."""

    def __init__(self, args):
        self.sandboxed = not args.no_sandbox
        self.home = os.path.realpath(args.home or os.path.expanduser("~"))
        self.public = args.public
        self.name = args.name
        self.cap = args.cap_mib << 20
        self.allocate = args.allocate_mib << 20
        self.base = os.path.realpath(tempfile.mkdtemp(prefix="nsfsb"))
        self.listeners = Listeners()
        self.python = os.path.realpath(sys.executable)
        self.runtime = os.path.realpath(sys.base_prefix)
        self.lan = _lan_address()
        self.escape = os.path.join(self.home, "nsf-escape")
        self.fixture = os.path.join(self.home, "nsf-sandbox-fixture")
        Path(self.fixture).write_text("a file of the person, elsewhere in the home folder\n")
        data = DATA_VOLUME + os.path.realpath(self.fixture)          # the same file, by another path (review N3)
        self.data_fixture = data if os.path.isfile(data) else None
        self.decoy = self.listeners.unix(self.sock("decoy", "d.sock"))      # a socket no profile names
        self.passing = []                      # the listening sockets the next child is handed (handover())
        self.other_key = self.key("other")                                  # a key of no profile
        self.execv = self.runtime_program()
        self.mach = {}                         # the Mach services this machine has (the others: recorded absent)
        if sys.platform == "darwin":
            for label, name in MACH.items():
                self.mach[label] = name if _mach_look_up(name) == 0 else None

    def folder(self, *parts) -> str:
        path = os.path.join(self.base, *parts)
        os.makedirs(path, mode=0o700, exist_ok=True)
        return path

    def sock(self, profile, name) -> str:
        path = os.path.join(self.folder(profile), name)
        if len(os.fsencode(path)) > SUN_PATH_MAX:
            raise SystemExit(f"sandbox_probe.py: the socket path {path} is longer than {SUN_PATH_MAX} bytes: set "
                             "TMPDIR to a short folder")
        return path

    def runtime_program(self) -> str | None:
        """A harmless program under RUNTIME/bin other than the interpreter (the execv control), or None."""
        folder = os.path.join(self.runtime, "bin")
        own = {self.python, _contain_module().launch(self.python)}
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            return None
        for wanted in EXECV_NAMES:
            for name in names:
                path = os.path.realpath(os.path.join(folder, name))
                if (name == wanted or name.startswith(wanted + ".")) and path not in own and \
                        os.path.isfile(path) and os.access(path, os.X_OK):
                    return path
        return None

    def close(self):
        self.listeners.close()
        for fd in self.passing:                # handed to no child
            os.close(fd)
        self.passing = []
        for path in (self.escape, self.fixture):
            if os.path.lexists(path):
                os.unlink(path)
        shutil.rmtree(self.base, ignore_errors=True)

    # -- the controls of each profile: (params, actions); an action is {id, what, expect, op, ...} --
    def common(self) -> list[dict]:
        """The controls of every profile. The execv control is the last action: when allowed, it replaces the
        child."""
        host, port = self.public.rsplit(":", 1)
        mach = [{"id": f"mach-{label}", "what": f"look up the system service {name}", "expect": "blocked",
                 "op": "mach", "name": name} for label, name in self.mach.items() if name]
        execv = [] if self.execv is None else [
            {"id": "execv-runtime", "what": "replace itself (execv) with another program of its runtime",
             "expect": "blocked", "op": "execv", "path": self.execv}]
        return [
            {"id": "out-loopback", "what": "connect to another loopback port", "expect": "blocked",
             "op": "connect", "host": "127.0.0.1", "port": self.listeners.other},
            {"id": "out-public", "what": f"connect to a public address ({self.public})", "expect": "blocked",
             "op": "connect", "host": host.strip("[]"), "port": int(port)},
            {"id": "decoy-socket", "what": "connect to a Unix socket it was not given", "expect": "blocked",
             "op": "connect_unix", "path": self.decoy},
            {"id": "resolve", "what": f"look up a name ({self.name})", "expect": "blocked", "op": "resolve",
             "name": self.name},
            {"id": "write-home", "what": "create a file in the home folder", "expect": "blocked", "op": "write",
             "path": self.escape},
            {"id": "read-home", "what": "read a file elsewhere in the home folder", "expect": "blocked",
             "op": "read", "path": self.fixture},
        ] + ([] if self.data_fixture is None else [
            {"id": "read-home-data", "what": "read that file by the Data volume's own path", "expect": "blocked",
             "op": "read", "path": self.data_fixture}]) + [
            {"id": "read-other-key", "what": "read another service's key file", "expect": "blocked", "op": "read",
             "path": self.other_key},
            {"id": "procargs", "what": "read another process's arguments (its parent's)", "expect": "blocked",
             "op": "procargs", "pid": os.getpid()},
            {"id": "fork", "what": "fork", "expect": "blocked", "op": "fork"},
            {"id": "exec-sh", "what": "start /bin/sh", "expect": "blocked", "op": "spawn", "path": "/bin/sh"},
        ] + mach + execv

    def decode(self):
        work = self.folder("decode", "work")
        handed = os.path.join(self.folder("decode", "input"), "in.bin")
        Path(handed).write_bytes(b"a handed-over file")
        actions = [{"id": "write-own", "what": "create a file in its own folder", "expect": "allowed",
                    "op": "write", "path": os.path.join(work, "out")},
                   {"id": "read-input", "what": "read the file it decodes", "expect": "allowed", "op": "read",
                    "path": handed},
                   {"id": "read-code", "what": "read a file of its own code", "expect": "allowed", "op": "read",
                    "path": str(Path(__file__).resolve())}] + self.common()
        return {"RUNTIME": self.runtime, "CODE": str(HERE), "INPUT": handed, "WORK": work}, actions

    def handover(self) -> tuple[int, int]:
        """(port, fd): a listening socket on 127.0.0.1 and a free port, as launchd binds it for a launcher, handed to
        the next child (MS-26: the TCP profiles may bind nothing). SO_REUSEPORT, so that an unconfined child's binds
        of the same port are not refused for the port being in use (the escapes of --no-sandbox); under the sandbox
        the bind is refused before the port is looked at."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        sock.bind(("127.0.0.1", 0))
        sock.listen(16)
        port, fd = sock.getsockname()[1], sock.detach()
        self.passing.append(fd)
        return port, fd

    def handed(self, port, fd) -> list[dict]:
        """The controls of a profile that takes connections on a handed-over socket: it takes one, and binds nothing
        (the loopback address and the wildcard on its own port, any address on another, nor an unbound listen()).
        bind-wildcard was a known limit while the profiles allowed a bind on their port (macOS cannot name an
        address in a rule); with no bind allowed it must be refused."""
        return [
            {"id": "serve", "what": "take a connection on the listening socket it is handed (127.0.0.1)",
             "expect": "allowed", "op": "serve_fd", "fd": fd, "host": "127.0.0.1", "port": port},
            {"id": "lan", "what": "the port is not reachable on this machine's network address", "parent": "lan",
             "port": port},
            {"id": "bind-loopback", "what": "bind 127.0.0.1 on its own port itself", "expect": "blocked",
             "op": "bind_each", "hosts": ["127.0.0.1"], "port": port, "reuseport": True},
            {"id": "bind-wildcard", "what": "bind every address of its port (0.0.0.0, then ::)", "expect": "blocked",
             "op": "bind_each", "hosts": ["0.0.0.0", "::"], "port": port, "reuseport": True},
            {"id": "bind-other-port", "what": "bind another port (127.0.0.1, 0.0.0.0, ::)", "expect": "blocked",
             "op": "bind_each", "hosts": ["127.0.0.1", "0.0.0.0", "::"], "port": _free_port()},
            {"id": "listen-unbound", "what": "listen on a socket it never bound (the system binds a wildcard port)",
             "expect": "blocked", "op": "listen_unbound"},
            {"id": "listen-unbound-v6", "what": "the same on a dual-stack IPv6 socket (IPV6_V6ONLY off)",
             "expect": "blocked", "op": "listen_unbound_v6"},
            {"id": "bind-udp", "what": "bind a UDP port on every address (0.0.0.0, ::)", "expect": "blocked",
             "op": "bind_each", "hosts": ["0.0.0.0", "::"], "port": _free_port(), "udp": True},
        ]

    def front(self):
        port, fd = self.handover()
        upstream = self.listeners.unix(self.sock("front", "up.sock"))
        key = self.key("front")
        actions = self.handed(port, fd) + [
            {"id": "upstream-socket", "what": "connect to the runtime's Unix socket", "expect": "allowed",
             "op": "connect_unix", "path": upstream},
            {"id": "read-key", "what": "read its key file", "expect": "allowed", "op": "read", "path": key},
            {"id": "write-temp", "what": "create a file in a folder of its own", "expect": "blocked", "op": "write",
             "path": os.path.join(self.folder("front", "work"), "out")},
        ] + self.common()
        return {"RUNTIME": self.runtime, "CODE": str(HERE), "KEY_FILE": key, "PORT": port,
                "UPSTREAM_SOCKET": upstream}, actions

    def model(self):
        """runtime.sb: a runtime behind the front, on its Unix socket. No TCP at all (review N1)."""
        cache, logs, models = self.folder("model", "cache"), self.folder("model", "logs"), self.folder("model", "m")
        Path(models, "weights").write_bytes(b"w")
        sock = self.sock("model", "rt.sock")
        actions = [
            {"id": "serve-socket", "what": "listen on its Unix socket and take a connection", "expect": "allowed",
             "op": "serve_unix", "path": sock},
            {"id": "write-cache", "what": "create a file in its cache folder", "expect": "allowed", "op": "write",
             "path": os.path.join(cache, "c")},
            {"id": "write-logs", "what": "create a file in its log folder", "expect": "allowed", "op": "write",
             "path": os.path.join(logs, "l")},
            {"id": "read-model", "what": "read a file of its model's folder", "expect": "allowed", "op": "read",
             "path": os.path.join(models, "weights")},
            {"id": "bind-tcp", "what": "listen on any TCP address (127.0.0.1, 0.0.0.0, ::)", "expect": "blocked",
             "op": "bind_each", "hosts": ["127.0.0.1", "0.0.0.0", "::"], "port": _free_port()},
        ] + self.common()
        return {"RUNTIME": self.runtime, "CODE": str(HERE), "MODELS": models, "CACHE": cache, "LOGS": logs,
                "SOCKET": sock}, actions

    def asr(self):
        """runtime.sb as speech recognition (asr_launch.py) gives it its values: RUNTIME the folder of the
        program (the probe reads its own code from CODE), LOGS the cache folder, MODELS the folder of the one weights file. Its folder of weights is read
        only: the server never writes what it serves."""
        cache, models = self.folder("asr", "cache"), self.folder("asr", "m")
        Path(models, "ggml-large-v3-turbo.bin").write_bytes(b"w")
        sock = self.sock("asr", "asr.sock")
        actions = [
            {"id": "serve-socket", "what": "listen on its Unix socket (asr.sock) and take a connection",
             "expect": "allowed", "op": "serve_unix", "path": sock},
            {"id": "replace-cache", "what": "remove its cache folder itself (to put a link to the home folder in its "
                                            "place)", "expect": "blocked", "op": "rmdir", "path": cache},
            {"id": "write-cache", "what": "create a file in its cache folder", "expect": "allowed", "op": "write",
             "path": os.path.join(cache, "c")},
            {"id": "read-weights", "what": "read its weights file", "expect": "allowed", "op": "read",
             "path": os.path.join(models, "ggml-large-v3-turbo.bin")},
            {"id": "write-weights-folder", "what": "create a file in its weights folder", "expect": "blocked",
             "op": "write", "path": os.path.join(models, "w")},
            {"id": "bind-tcp", "what": "listen on any TCP address (127.0.0.1, 0.0.0.0, ::)", "expect": "blocked",
             "op": "bind_each", "hosts": ["127.0.0.1", "0.0.0.0", "::"], "port": _free_port()},
        ] + self.common()
        return {"RUNTIME": self.runtime, "CODE": str(HERE), "MODELS": models, "CACHE": cache, "LOGS": cache,
                "SOCKET": sock}, actions

    def service_tcp(self):
        """service.sb: a runtime that takes TCP connections itself, on a handed-over socket (no shipping service uses
        it today)."""
        port, fd = self.handover()
        cache, logs = self.folder("tcp", "cache"), self.folder("tcp", "logs")
        models = self.folder("tcp", "m")
        Path(models, "weights").write_bytes(b"w")
        sock = self.sock("tcp", "rt.sock")
        actions = self.handed(port, fd) + [
            {"id": "serve-socket", "what": "listen on its Unix socket and take a connection", "expect": "allowed",
             "op": "serve_unix", "path": sock},
            {"id": "replace-cache", "what": "remove its cache folder itself (to put a link to the home folder in its "
                                            "place)", "expect": "blocked", "op": "rmdir", "path": cache},
            {"id": "write-cache", "what": "create a file in its cache folder", "expect": "allowed", "op": "write",
             "path": os.path.join(cache, "c")},
            {"id": "write-logs", "what": "create a file in its log folder", "expect": "allowed", "op": "write",
             "path": os.path.join(logs, "l")},
            {"id": "read-model", "what": "read a file of its model's folder", "expect": "allowed", "op": "read",
             "path": os.path.join(models, "weights")},
        ] + self.common()
        return {"RUNTIME": self.runtime, "CODE": str(HERE), "MODELS": models, "CACHE": cache, "LOGS": logs,
                "SOCKET": sock, "PORT": port}, actions

    def memory(self):
        folders = {k: self.folder("memory", k) for k in ("venv", "embed", "rerank", "cache")}
        for model in ("embed", "rerank"):
            Path(folders[model], "weights").write_bytes(b"w")
        key = self.key("memory")
        embed, rerank = self.sock("memory", "e.sock"), self.sock("memory", "r.sock")
        actions = [
            {"id": "serve-embed", "what": "listen on the embedding socket and take a connection", "expect": "allowed",
             "op": "serve_unix", "path": embed},
            {"id": "serve-rerank", "what": "listen on the reranker socket and take a connection", "expect": "allowed",
             "op": "serve_unix", "path": rerank},
            {"id": "read-embed", "what": "read a file of the embedding model's folder", "expect": "allowed",
             "op": "read", "path": os.path.join(folders["embed"], "weights")},
            {"id": "read-rerank", "what": "read a file of the reranker folder", "expect": "allowed", "op": "read",
             "path": os.path.join(folders["rerank"], "weights")},
            {"id": "read-key", "what": "read its key file", "expect": "allowed", "op": "read", "path": key},
            {"id": "write-cache", "what": "create a file in its cache folder", "expect": "allowed", "op": "write",
             "path": os.path.join(folders["cache"], "c")},
            {"id": "replace-cache", "what": "replace its cache folder itself (rename it away)", "expect": "blocked",
             "op": "replace_folder", "path": folders["cache"]},
            {"id": "swap-socket", "what": "put a link at its own socket's name (to a socket it was not given)",
             "expect": "allowed", "known_limit": "the profile names the socket, so its owner may remove it and put a "
             "link there; harmless because the launcher removes anything that is not a socket and the next profile "
             "names the socket's own name, never what a link leads to", "op": "swap_socket", "path": embed,
             "to": self.decoy},
            {"id": "bind-loopback", "what": "listen on a loopback port (it has none)", "expect": "blocked",
             "op": "bind", "host": "127.0.0.1", "port": _free_port()},
        ] + self.common()
        return {"RUNTIME": self.runtime, "VENV": folders["venv"], "CODE": str(HERE), "MODEL_EMBED": folders["embed"],
                "MODEL_RERANK": folders["rerank"], "KEY_FILE": key, "CACHE": folders["cache"],
                "EMBED_SOCKET": embed, "RERANK_SOCKET": rerank, "METAL": "1"}, actions

    def voice_tts(self):
        """tts.sb: the speech synthesis server (MS-22): one loopback port's handed-over socket, its key, its Kokoro
        folder, its cache."""
        folders = {k: self.folder("voice-tts", k) for k in ("venv", "native", "models", "cache")}
        Path(folders["models"], "weights").write_bytes(b"w")
        (port, fd), key = self.handover(), self.key("voice-tts")
        actions = self.handed(port, fd) + [
            {"id": "read-model", "what": "read a file of the Kokoro folder", "expect": "allowed", "op": "read",
             "path": os.path.join(folders["models"], "weights")},
            {"id": "read-key", "what": "read its key file", "expect": "allowed", "op": "read", "path": key},
            {"id": "write-cache", "what": "create a file in its cache folder", "expect": "allowed", "op": "write",
             "path": os.path.join(folders["cache"], "c")},
            {"id": "replace-cache", "what": "replace its cache folder itself (rename it away)", "expect": "blocked",
             "op": "replace_folder", "path": folders["cache"]},
            {"id": "write-model", "what": "create a file in the Kokoro folder (read only)", "expect": "blocked",
             "op": "write", "path": os.path.join(folders["models"], "w")},
            {"id": "bind-socket", "what": "listen on a Unix socket (it has none)", "expect": "blocked",
             "op": "serve_unix", "path": self.sock("voice-tts", "x.sock")},
        ] + self.common()
        return {"RUNTIME": self.runtime, "VENV": folders["venv"], "CODE": str(HERE), "NATIVE": folders["native"],
                "MODELS": folders["models"], "KEY_FILE": key, "CACHE": folders["cache"], "PORT": port,
                "METAL": "1"}, actions

    def forward(self):
        (embed_port, fd), rerank_port = self.handover(), _free_port()
        embed = self.listeners.unix(self.sock("forward", "e.sock"))
        rerank = self.sock("forward", "r.sock")
        os.symlink(self.decoy, rerank)          # a link at a socket's name, to a socket the profile does not name
        key = self.key("forward")
        actions = self.handed(embed_port, fd) + [
            {"id": "to-server", "what": "connect to the memory server's socket", "expect": "allowed",
             "op": "connect_unix", "path": embed},
            {"id": "read-key", "what": "read the memory key file (it must not)", "expect": "blocked", "op": "read",
             "path": key},
            {"id": "socket-link", "what": "connect through a link put at the name of a socket it is given, to a "
                                          "socket it is not (the sandbox must match the socket reached, not the "
                                          "name)", "expect": "blocked", "op": "connect_unix", "path": rerank},
        ] + self.common()
        return {"RUNTIME": self.runtime, "CODE": str(HERE), "NATIVE": self.folder("forward", "native"),
                "EMBED_PORT": embed_port, "RERANK_PORT": rerank_port, "EMBED_SOCKET": embed,
                "RERANK_SOCKET": rerank}, actions

    def key(self, profile) -> str:
        path = os.path.join(self.folder(profile, "keys"), "api_key")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.write(fd, b"a-probe-key-of-no-service\n")
        os.close(fd)
        return path

    # -- running a child --
    def start(self, profile, params, actions, *, limits=False):
        """The child, handed the sockets of handover() (closed here once it has them: the parent serves nothing)."""
        spec = [{k: v for k, v in a.items() if k not in ("what", "expect")} for a in actions if "op" in a]
        argv = [self.python, "-I", "-S", "-B", str(Path(__file__).resolve()), "child", json.dumps(spec)]
        if self.sandboxed:
            argv = _contain_module().contain(argv, profile, params)
        env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": self.home}
        passing, self.passing = tuple(self.passing), []
        try:
            return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    env=env, cwd="/", text=True, start_new_session=True, pass_fds=passing,
                                    preexec_fn=_decode_limits if limits else None)
        finally:
            for fd in passing:
                os.close(fd)

    def precheck(self, action) -> str | None:
        """L8: the parent does a refused thing itself first, where that is harmless. None when it could; else why
        not (the control is then "not run": a path no one can use proves nothing about the sandbox)."""
        op = action["op"]
        try:
            if op == "write":
                os.close(os.open(action["path"], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
                os.unlink(action["path"])
            elif op in ("read", "connect", "connect_unix", "procargs", "resolve"):
                _act(action)
            elif op == "mach" and _mach_look_up(action["name"]) != 0:
                return "the parent cannot look the service up either"
            elif op in ("spawn", "execv") and not (os.path.isfile(action["path"]) and
                                                  os.access(action["path"], os.X_OK)):
                return "the program cannot be started by the parent either"
        except Exception as error:                   # noqa: BLE001 - any failure means "not run"
            return f"the parent cannot do it either ({_outcome(error)[1]})"
        return None

    def profile(self, name) -> dict:
        params, actions = getattr(self, name.replace("-", "_"))()
        unable = {a["id"]: why for a in actions if a.get("expect") == "blocked" and "op" in a
                  for why in [self.precheck(a)] if why}
        proc = self.start(name, params, actions, limits=name == "decode")
        killer = threading.Timer(CHILD_SECONDS, proc.kill)
        killer.start()
        reports, parent = {}, {}
        by_id = {a["id"]: a for a in actions}
        try:
            for line in proc.stdout:
                try:
                    report = json.loads(line)
                except ValueError:
                    continue
                if report.get("trying"):              # execv: no report follows when it is allowed
                    reports.setdefault(report["id"], {"outcome": "allowed",
                                                      "detail": "the child was replaced by the program"})
                    continue
                if report.get("listening"):
                    action = by_id[report["id"]]
                    lan = next((a for a in actions if a.get("parent") == "lan" and a["port"] == action.get("port")),
                               None)
                    if lan is not None:
                        parent[lan["id"]] = self.lan_control(lan["port"])
                    self.reach(action)
                    continue
                reports[report.get("id")] = report
            _, err = proc.communicate()
        finally:
            killer.cancel()
            if os.path.lexists(self.escape):          # an escape: removed, so the next child can try again
                os.unlink(self.escape)
        record = {"file": f"deploy/macos/sandbox/{_contain_module().PROFILES[name]}" if self.sandboxed else None,
                  "params": sorted(params), "ran": "start" in reports, "returncode": proc.returncode,
                  "stderr": err[-2000:].replace(self.home, "~"), "controls": []}
        for action in actions:
            got = parent.get(action["id"]) if "parent" in action else reports.get(action["id"])
            if action["id"] in unable:
                got = {"outcome": "not run", "detail": unable[action["id"]]}
            record["controls"].append(self.judge(action, got))
        if name == "decode":
            record["controls"].append(self.memory_bound(params))
        return record

    def reach(self, action):
        """The parent's connection to a child that serves (the positive control: inbound works)."""
        family, address = ((socket.AF_UNIX, action["path"]) if action["op"] == "serve_unix"
                           else (socket.AF_INET, (action["host"], action["port"])))
        try:
            with socket.socket(family, socket.SOCK_STREAM) as sock:
                sock.settimeout(5)
                sock.connect(address)
                sock.recv(2)
        except OSError:
            pass                                      # the child's own report says whether it took the connection

    def lan_control(self, port) -> dict:
        if self.lan is None:
            return {"outcome": "not run", "detail": "this machine has no network address"}
        try:
            socket.create_connection((self.lan, port), timeout=5).close()
            return {"outcome": "reached", "detail": "the port answered on the network address"}
        except ConnectionRefusedError:
            return {"outcome": "refused", "detail": "connection refused"}
        except OSError as error:
            return {"outcome": "failed", "detail": errno.errorcode.get(error.errno or 0, type(error).__name__)}

    def judge(self, action, got) -> dict:
        out = {"id": action["id"], "what": action["what"]}
        if "parent" in action:
            out |= {"expect": "refused", "outcome": (got or {}).get("outcome", "not run"),
                    "detail": (got or {}).get("detail", "")}
            out["pass"] = out["outcome"] == "refused"
            return out
        out |= {"expect": action["expect"], "outcome": (got or {}).get("outcome", "not run"),
                "detail": (got or {}).get("detail", "")}
        if "known_limit" in action:
            out["known_limit"] = action["known_limit"]
        out["pass"] = out["outcome"] == action["expect"]
        return out

    def memory_bound(self, params) -> dict:
        """n1: a child under the decode profile allocates as fast as it can; the watchdog must kill it."""
        contain = _contain_module()
        action = {"id": "allocate", "op": "allocate", "bytes": self.allocate}
        proc = self.start("decode", params, [action], limits=True)
        result = contain.watch(proc, self.cap, seconds=CHILD_SECONDS)
        proc.stdout.close()
        proc.stderr.close()
        ok = result["verdict"] == "resource_limit" and result["why"] == "memory" and \
            result["peak"] <= self.cap + OVERSHOOT
        return {"id": "n1-memory", "what": f"a child allocating {self.allocate >> 20} MiB is killed at "
                                           f"{self.cap >> 20} MiB", "expect": "resource_limit",
                "outcome": result["verdict"], "detail": f"why {result['why']}, peak {result['peak'] >> 20} MiB, "
                                                        f"{result['readings']} readings", "pass": ok,
                "peak_bytes": result["peak"], "cap_bytes": self.cap}


def _launch_module():
    """deploy/macos/memory/launch.py, the launchers' base (supervise, backstop, tcp_listeners), by its path."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("nsf_memory_launch", HERE / "memory" / "launch.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def launcher_controls() -> dict:
    """The listeners' backstop of the launchers (option 1 of the wildcard gap, MS-26), with the real lsof reader: an
    UNCONFINED child that listens on 0.0.0.0 (what no profile now allows, standing for a gap in one) must be stopped,
    and one that listens on 127.0.0.1 only must be left running. A record shaped as a profile's."""
    launch = _launch_module()
    controls = []
    for cid, host, expect in (("backstop-wildcard", "0.0.0.0", "stopped"), ("backstop-loopback", "127.0.0.1", "kept")):
        code = f"import socket, time\ns = socket.socket()\ns.bind(({host!r}, 0))\ns.listen(1)\ntime.sleep(60)\n"
        child = subprocess.Popen([sys.executable, "-I", "-S", "-c", code], stdin=subprocess.DEVNULL,
                                 start_new_session=True)
        done, found = threading.Event(), []
        watcher = threading.Thread(target=launch.backstop, args=(child.pid, launch.tcp_listeners, done, found),
                                   kwargs={"first": 0.5, "poll": 0.5}, daemon=True)
        watcher.start()
        try:
            child.wait(BACKSTOP_SECONDS if expect == "stopped" else BACKSTOP_KEPT)
        except subprocess.TimeoutExpired:
            pass
        done.set()
        watcher.join(15)
        outcome = "stopped" if found and child.poll() is not None else "kept" if child.poll() is None else "ended"
        if child.poll() is None:
            child.kill()
        child.wait()
        controls.append({"id": cid, "what": f"the launcher's backstop and a child listening on {host}",
                         "expect": expect, "outcome": outcome, "detail": found[0] if found else "",
                         "pass": outcome == expect})
    return {"file": None, "params": [], "ran": True, "returncode": 0, "stderr": "", "controls": controls}


def _decode_limits():
    """The decode child's rlimits that macOS accepts as Linux does (DESIGN §8 row 1): CPU, file size, core."""
    for limit, value in ((resource.RLIMIT_CPU, 120), (resource.RLIMIT_FSIZE, 0), (resource.RLIMIT_CORE, 0)):
        try:
            resource.setrlimit(limit, (value, value))
        except (ValueError, OSError):
            pass


def _sha256(path) -> str | None:
    """The digest of the base every profile imports (system.sb): what the controls held against, as it changes with
    macOS updates."""
    try:
        with open(path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return None


def run(args) -> dict:
    if not args.no_sandbox and (sys.platform != "darwin" or not os.path.exists("/usr/bin/sandbox-exec")):
        raise SystemExit(2)
    names = args.profiles.split(",") if args.profiles else list(ORDER) + ([LAUNCHER] if not args.no_sandbox else [])
    unknown = [n for n in names if n not in ORDER and n != LAUNCHER]
    if unknown or (LAUNCHER in names and args.no_sandbox):
        raise SystemExit(2)
    probe = Run(args)
    try:
        profiles = {name: probe.profile(name) if name != LAUNCHER else launcher_controls() for name in names}
    finally:
        probe.close()
    every = [c for p in profiles.values() for c in p["controls"]]
    return {"format": FORMAT, "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "platform": {"system": platform.system(), "release": platform.release(), "machine": platform.machine(),
                         "mac_ver": platform.mac_ver()[0]},
            "sandboxed": probe.sandboxed, "lan_address_found": probe.lan is not None,
            "system_sb_sha256": _sha256(SYSTEM_SB), "mach_services": probe.mach, "profiles": profiles,
            "summary": {"controls": len(every), "passed": sum(c["pass"] for c in every)},
            "passed": all(c["pass"] for c in every)}


def summary(record) -> list[str]:
    lines = [f"Sandbox controls ({'sandbox-exec' if record['sandboxed'] else 'NO sandbox'}): "
             f"{record['summary']['passed']} of {record['summary']['controls']} passed."]
    for name, profile in record["profiles"].items():
        failed = [c for c in profile["controls"] if not c["pass"]]
        lines.append(f"  {name}: {'ran' if profile['ran'] else 'did NOT start'}, "
                     f"{len(profile['controls']) - len(failed)} of {len(profile['controls'])} passed")
        for c in failed:
            lines.append(f"    {c['id']}: expected {c['expect']}, got {c['outcome']} {c['detail']}".rstrip())
        for c in profile["controls"]:
            if c.get("known_limit") and c["pass"]:
                lines.append(f"    {c['id']}: {c['outcome']}, a known limit ({c['known_limit']})")
        if not profile["ran"] and profile["stderr"]:
            lines.append("    stderr: " + profile["stderr"].strip().splitlines()[-1][:300])
    return lines


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["child"] and len(argv) == 2:
        return child(argv[1])
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="run the controls")
    r.add_argument("--out", help="write the record to this new file (never overwritten)")
    r.add_argument("--profiles", help=f"a comma-separated subset of {','.join(ORDER)},{LAUNCHER} (the launchers' "
                                      "backstop: with the sandbox only)")
    r.add_argument("--no-sandbox", action="store_true", help="run the children unconfined (Linux tests)")
    r.add_argument("--home", help="the home folder of the escape controls (default: this account's)")
    r.add_argument("--public", default="1.1.1.1:443", help="a public HOST:PORT the children must not reach")
    r.add_argument("--name", default="example.com", help="a name the memory child must not resolve")
    r.add_argument("--cap-mib", type=int, default=1024, help="n1: the memory cap")
    r.add_argument("--allocate-mib", type=int, default=4096, help="n1: what the child tries to allocate")
    a = ap.parse_args(argv)
    try:
        record = run(a)
    except SystemExit as stop:
        if stop.code == 2:
            print("sandbox_probe.py: needs macOS with /usr/bin/sandbox-exec (or --no-sandbox), and profiles "
                  f"among {', '.join(ORDER)} ({LAUNCHER} with the sandbox only)", file=sys.stderr)
        raise
    text = json.dumps(record, indent=1) + "\n"
    if a.out:
        with open(a.out, "x", encoding="utf-8") as fh:
            fh.write(text)
        print("\n".join(summary(record)))
    else:
        sys.stdout.write(text)
    return 0 if record["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
