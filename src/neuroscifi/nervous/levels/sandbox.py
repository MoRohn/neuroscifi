"""The bwrap and rlimit child launcher (NERVOUS SPEC section 9.3, AMENDMENTS D1).

Every command the `cli` level runs and every MCP server the `api` level starts is a child of this module, inside a
bubblewrap sandbox. The mount namespace is the control: command families and argument rules only label risk.

- `available()` is None only when bubblewrap is found on the fixed search path SEARCH (never the caller's PATH, so a
  planted `bwrap` cannot stand in for it), a system `python3` under /usr exists (it starts the child, see BOOT), and
  a probe sandbox built exactly as `command` builds one runs `true` and exits 0. The probe runs once per process and
  is cached (`reset()` forgets it). Otherwise it returns the reason as a plain sentence. There is no fallback: without
  a working sandbox `spawn` and `run` raise `Unavailable` and nothing is started.
- `command(argv, cwd=, writable=, network=, read_only=, hide=, spec_fd=)` is the command line, built in this
  order:
  - namespaces: `--unshare-user --unshare-pid --unshare-ipc --unshare-uts --unshare-cgroup`, `--unshare-net` unless
    `network` (the chosen grant's network bit, AMENDMENTS A8), `--disable-userns` where this bwrap knows it,
    `--cap-drop ALL --die-with-parent --new-session` (a new session: the child cannot push keystrokes into a
    terminal), `--hostname sandbox`;
  - from the host, read-only, only `/usr` and `/bin`, `/sbin`, `/lib*` (a link stays a link), and of `/etc` only
    the named files of ETC (`ld.so.cache`, `localtime`, ...) plus NETWORK_ETC when `network` (the resolver files and
    the certificate stores; `resolv.conf` is bound from its real path, which may live under the hidden `/run`);
    `/etc/passwd` and `/etc/group` are one-line stubs naming only the child's user (`--ro-bind-data`);
  - a fresh `/dev` and a `/proc` of the child's own process namespace;
  - an empty tmpfs over `/tmp`, `/var/tmp`, `/run`, `/dev/shm`, the user's home directory (HOME and the password
    database's entry) and every path of `hide` (the caller names the instance directory and `<stem>.nervous/`);
  - THEN the workspace `writable`, bound read-write, or read-only when `read_only` (an operation of risk `observe`).
    The workspace is bound after the tmpfs over its parents, so nothing beside it is visible. A read-write
    workspace's `.git` (folder or file) is bound again read-only: git obeys its config and hooks later on your
    machine, outside the sandbox, so the child must not change them (git commands that change the repository fail
    in the sandbox; a `.git` that is a link refuses the run). A `.git` the child creates where there was none, or in
    a subfolder, is not covered (`tar`, `unzip` or a script can make one);
  - then the sandbox's own root and every emptied folder but the scratch ones (`/tmp`, `/var/tmp`, `/dev/shm`) are
    remounted read-only, each mount alone (`--remount-ro` does not reach the mounts below it), so the child writes
    nowhere but the workspace and its private scratch;
  - `--chdir cwd` (inside the workspace), `--clearenv` and the fixed environment FIXED_ENV (PATH, HOME, TMPDIR,
    LANG, TERM) for BOOT. DBUS_SESSION_BUS_ADDRESS, XDG_RUNTIME_DIR, SSH_AUTH_SOCK, WAYLAND_DISPLAY and DISPLAY are
    never set; bwrap itself starts with an empty environment;
  - `-- <system python3> -I -S -c BOOT <spec fd> <argv...>`.
- The spec (`child_spec(limits, env)`: the rlimits and the command's environment, FIXED_ENV plus `env`, the MCP
  secrets by name, never one of the fixed names) is JSON written into a pipe that bwrap's child inherits, never put
  on a command line: another user of your machine can read every process's command line in /proc.
- BOOT is a constant program. In the child it reads the spec from its pipe, closes every file descriptor above 2,
  sets `umask(0o077)` and the
  rlimits of `Limits` (address space, CPU seconds, file size, open files, processes, core size 0), finds `argv[0]` on
  `/usr/bin:/bin` (a bare name) and replaces itself with it by `execve`, passing exactly the fixed environment (so the
  interpreter's own additions, PWD and LC_CTYPE, never reach the command). There is no shell anywhere and no
  `preexec_fn`.
- The parent starts bwrap with `start_new_session=True`, `close_fds=True` and stdin from /dev/null (an MCP server gets
  a pipe). `run` reads stdout and stderr, each capped at `limits.output_bytes`; at the cap, at the wall-clock
  deadline `limits.wall_seconds`, or when `stop()` says so, it kills bwrap's process group. bwrap runs the command in
  its own process namespace with `--die-with-parent`: when bwrap dies its namespace's first process dies, and the
  kernel kills every process left in the namespace, a double-forked grandchild included.

Kernel and host facts the probe depends on (checked at run time by the probe, never assumed): unprivileged user
namespaces enabled (`kernel.unprivileged_userns_clone` = 1 where that switch exists, `user.max_user_namespaces` > 0,
and no AppArmor rule restricting unprivileged user namespaces for bwrap), cgroup namespaces, and RLIMIT_NPROC counted
per user namespace (Linux 5.14 and later), so the process limit counts only the sandbox's own processes.

Known limits (no control here): with the network bit the child shares the host's network namespace, so it reaches
loopback services and abstract unix sockets of the host; no seccomp filter is applied; `/usr` is readable whole.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
import pwd
import selectors
import shutil
import signal
import subprocess
import tempfile
import time

SEARCH = "/usr/bin:/bin:/usr/local/bin"            # where bwrap and the interpreter are looked up
CHILD_PATH = "/usr/bin:/bin"
CHILD_HOME = "/tmp/home"
FIXED_ENV = {"PATH": CHILD_PATH, "HOME": CHILD_HOME, "TMPDIR": "/tmp", "LANG": "C.UTF-8", "TERM": "dumb"}
NEVER_SET = ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR", "SSH_AUTH_SOCK", "WAYLAND_DISPLAY", "DISPLAY")
HOST_DIRS = ("/bin", "/sbin", "/lib", "/lib64", "/lib32", "/libx32")
ETC = ("/etc/ld.so.cache", "/etc/ld.so.conf", "/etc/localtime", "/etc/nsswitch.conf", "/etc/alternatives")
NETWORK_ETC = ("/etc/hosts", "/etc/gai.conf", "/etc/services", "/etc/protocols", "/etc/host.conf", "/etc/ssl",
               "/etc/ca-certificates", "/etc/pki", "/etc/crypto-policies")
EMPTIED = ("/tmp", "/var/tmp", "/run", "/dev/shm")
SCRATCH = ("/tmp", "/var/tmp", "/dev/shm")             # the emptied folders that stay writable (private to the child)
NAMESPACES = ("--unshare-user", "--unshare-pid", "--unshare-ipc", "--unshare-uts", "--unshare-cgroup")
CLOSING = ("--cap-drop", "ALL", "--die-with-parent", "--new-session", "--hostname", "sandbox")
KILL_GRACE = 5.0
SPEC_MAX = 60_000                                      # bytes; below a pipe's buffer, so writing it never blocks
_ENV_NAME = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_0123456789"
_STATE: dict = {}

# The child program (module docstring). It reads its spec and argv from its own arguments; it imports only the
# standard library of the system interpreter.
BOOT = r"""
import json, os, resource, shutil, sys
chunks = []
while True:
    chunk = os.read(int(sys.argv[1]), 65536)
    if not chunk:
        break
    chunks.append(chunk)
spec = json.loads(b"".join(chunks))
argv = sys.argv[2:]
os.closerange(3, 1 << 16)
os.umask(0o077)
for name, value in spec["rlimits"]:
    resource.setrlimit(getattr(resource, name), (value, value))
path = argv[0] if "/" in argv[0] else shutil.which(argv[0], path=spec["path"])
if path is None:
    sys.stderr.write("sandbox: no such command: " + argv[0][:80] + "\n")
    sys.exit(127)
try:
    os.execve(path, argv, spec["env"])
except OSError as error:
    sys.stderr.write("sandbox: cannot run " + argv[0][:80] + ": " + error.strerror + "\n")
    sys.exit(126)
"""


class Unavailable(RuntimeError):
    """No working sandbox on this machine: nothing is started."""


@dataclass(frozen=True)
class Limits:
    memory_bytes: int = 1 << 30          # RLIMIT_AS
    cpu_seconds: int = 60                # RLIMIT_CPU
    file_bytes: int = 64 << 20           # RLIMIT_FSIZE
    open_files: int = 256                # RLIMIT_NOFILE
    processes: int = 128                 # RLIMIT_NPROC (per user namespace)
    wall_seconds: float = 60.0           # the parent's kill
    output_bytes: int = 1 << 20          # per stream, read by `run`

    def rlimits(self) -> list:
        return [["RLIMIT_AS", self.memory_bytes], ["RLIMIT_CPU", self.cpu_seconds],
                ["RLIMIT_FSIZE", self.file_bytes], ["RLIMIT_NOFILE", self.open_files],
                ["RLIMIT_NPROC", self.processes], ["RLIMIT_CORE", 0]]


@dataclass(frozen=True)
class Result:
    status: int | None                   # the command's exit status; None when it was killed
    stdout: bytes
    stderr: bytes
    timed_out: bool = False
    capped: bool = False                 # an output stream reached the cap
    stopped: bool = False                # `stop()` asked for it
    ms: int = 0


def _which(name: str) -> str | None:
    found = shutil.which(name, path=SEARCH)
    return os.path.realpath(found) if found else None


def _python() -> str | None:
    """The system interpreter that starts the child; it must live under /usr, which is the only tree bound."""
    found = _which("python3")
    return found if found and found.startswith("/usr/") else None


def homes() -> list[str]:
    """The user's home directory, from HOME and the password database (real paths of existing folders, never /)."""
    found = {os.environ.get("HOME") or ""}
    try:
        found.add(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError:
        pass
    return sorted({os.path.realpath(h) for h in found if h and os.path.isdir(h) and os.path.realpath(h) != "/"})


def _knows_disable_userns(bwrap: str) -> bool:
    if "disable_userns" not in _STATE:
        try:
            run = subprocess.run([bwrap, "--help"], capture_output=True, timeout=10, env={})
            _STATE["disable_userns"] = b"--disable-userns" in run.stdout + run.stderr
        except (OSError, subprocess.SubprocessError):
            _STATE["disable_userns"] = False
    return _STATE["disable_userns"]


def _check_env(env: dict | None) -> dict:
    env = dict(env or {})
    for name, value in env.items():
        if (not isinstance(name, str) or not name or name[0].isdigit() or any(c not in _ENV_NAME for c in name)
                or name in FIXED_ENV or name in NEVER_SET or not isinstance(value, str) or "\0" in value):
            raise ValueError("an extra environment variable has a plain name that is not a fixed one, and a text "
                             "value")
    return env


def _real_dir(path) -> str:
    real = os.path.realpath(path)
    if not os.path.isdir(real) or real == "/":
        raise ValueError(f"the sandbox workspace {path!s} must be an existing folder other than /")
    return real


def child_spec(limits=None, env=None) -> bytes:
    """What BOOT reads from its pipe: the rlimits, the search path and the command's whole environment."""
    limits = limits or Limits()
    spec = json.dumps({"rlimits": limits.rlimits(), "path": CHILD_PATH, "env": {**FIXED_ENV, **_check_env(env)}},
                      sort_keys=True).encode()
    if len(spec) > SPEC_MAX:
        raise ValueError("the extra environment is too large")
    return spec


def _git_guard(workspace: str) -> list[str]:
    """Binds the workspace's `.git` again, read-only (module docstring)."""
    git = os.path.join(workspace, ".git")
    if os.path.islink(git):
        raise ValueError("the workspace's .git is a link; nothing runs in it")
    return ["--ro-bind", git, git] if os.path.exists(git) else []


def command(argv, *, cwd, writable, spec_fd: int, network=False, read_only=False, hide=(), bwrap=None, python=None,
            data=()) -> list[str]:
    """The bwrap command line (module docstring). `data` holds (fd, destination) pairs for `--ro-bind-data` (the
    passwd and group stubs `spawn` writes into pipes); `spec_fd` is the inherited pipe holding `child_spec`."""
    if not isinstance(argv, (list, tuple)) or not argv or any(not isinstance(a, str) or "\0" in a for a in argv):
        raise ValueError("argv is a non-empty list of strings (there is no shell)")
    workspace = _real_dir(writable)
    place = os.path.realpath(cwd)
    if place != workspace and not place.startswith(workspace + os.sep):
        raise ValueError("the working directory lies inside the workspace")
    bwrap = bwrap or _which("bwrap") or "bwrap"
    python = python or _python() or "/usr/bin/python3"
    out = [bwrap, *NAMESPACES]
    if not network:
        out.append("--unshare-net")
    if bwrap != "bwrap" and _knows_disable_userns(bwrap):
        out.append("--disable-userns")
    out += CLOSING
    out += ["--ro-bind", "/usr", "/usr"]
    for path in HOST_DIRS:
        if os.path.islink(path):
            out += ["--symlink", os.readlink(path), path]
        elif os.path.isdir(path):
            out += ["--ro-bind", path, path]
    for path in ETC + (NETWORK_ETC if network else ()):
        out += ["--ro-bind-try", path, path]
    if network:
        out += ["--ro-bind-try", os.path.realpath("/etc/resolv.conf"), "/etc/resolv.conf"]
    for fd, dest in data:
        out += ["--ro-bind-data", str(fd), dest]
    out += ["--dev", "/dev", "--proc", "/proc"]
    hidden = sorted({*EMPTIED, *homes(), *(os.path.realpath(h) for h in hide if h)} - {"/"})
    for path in hidden:
        if path == workspace or path.startswith(workspace + os.sep):
            # bound after the tmpfs, the workspace would show the hidden folder again
            raise ValueError(f"the workspace {workspace} holds a folder the sandbox hides ({path})")
    for path in hidden:
        out += ["--tmpfs", path]
    out += ["--dir", CHILD_HOME]
    out += ["--ro-bind" if read_only else "--bind", workspace, workspace]
    if not read_only:
        out += _git_guard(workspace)
    for path in ["/", *(h for h in hidden if h not in SCRATCH)]:
        out += ["--remount-ro", path]                # one mount each: the workspace below keeps its own mode
    out += ["--chdir", place, "--clearenv"]
    for name in sorted(FIXED_ENV):
        out += ["--setenv", name, FIXED_ENV[name]]
    out += ["--", python, "-I", "-S", "-c", BOOT, str(int(spec_fd)), *argv]
    return out


def _stubs() -> list[tuple[str, bytes]]:
    uid, gid = os.getuid(), os.getgid()
    return [("/etc/passwd", f"sandbox:x:{uid}:{gid}:sandbox:{CHILD_HOME}:/usr/bin/false\n".encode()),
            ("/etc/group", f"sandbox:x:{gid}:\n".encode())]


def reset() -> None:
    """Forgets the cached probe (tests)."""
    _STATE.clear()


def available() -> str | None:
    """None when a sandbox works here, else the reason as a plain sentence (probed once per process)."""
    if "reason" not in _STATE:
        _STATE["reason"] = _probe()
    return _STATE["reason"]


def _probe() -> str | None:
    if _which("bwrap") is None:
        return ("bubblewrap (bwrap) is not installed on your machine, so commands and tool servers cannot run in a "
                "sandbox; nothing runs without one")
    if _python() is None:
        return ("there is no system python3 under /usr on your machine to start sandboxed commands; nothing runs "
                "without the sandbox")
    try:
        with tempfile.TemporaryDirectory(prefix="nsf-probe-") as place:
            child = _start(["true"], cwd=place, writable=place, network=False,
                           limits=Limits(wall_seconds=30, cpu_seconds=10), env=None, read_only=True, hide=(),
                           stdin=False)
            result = collect(child, Limits(wall_seconds=30, cpu_seconds=10))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return f"bubblewrap could not be started ({type(error).__name__}); nothing runs without the sandbox"
    if result.status != 0:
        said = result.stderr.decode("utf-8", "replace").strip().splitlines()
        detail = said[0][:160] if said else f"exit status {result.status}"
        return (f"bubblewrap is installed but cannot make a sandbox here ({detail}); unprivileged user namespaces "
                "may be turned off on your machine. Nothing runs without the sandbox")
    return None


class Child:
    """A started sandbox: `popen` is bwrap, the leader of its own process group."""

    def __init__(self, popen: subprocess.Popen, started: float):
        self.popen = popen
        self.started = started

    @property
    def pid(self) -> int:
        return self.popen.pid

    def kill(self) -> None:
        """Kills bwrap's process group; the sandbox's process namespace dies with it (module docstring)."""
        try:
            os.killpg(self.popen.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            self.popen.wait(timeout=KILL_GRACE)
        except subprocess.TimeoutExpired:
            pass
        for stream in (self.popen.stdin, self.popen.stdout, self.popen.stderr):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass

    def alive(self) -> bool:
        return self.popen.poll() is None


def _start(argv, *, cwd, writable, network, limits, env, read_only, hide, stdin) -> Child:
    pipes = []
    data = []

    def pipe_with(content: bytes) -> int:
        r, w = os.pipe()
        pipes.append(r)
        try:
            os.write(w, content)                   # at most SPEC_MAX bytes: within the pipe's buffer
        finally:
            os.close(w)
        return r
    try:
        spec_fd = pipe_with(child_spec(limits, env))
        for dest, content in _stubs():
            data.append((pipe_with(content), dest))
        line = command(argv, cwd=cwd, writable=writable, network=network, read_only=read_only, hide=hide, data=data,
                       spec_fd=spec_fd)
        popen = subprocess.Popen(line, stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={}, close_fds=True,
                                 pass_fds=[spec_fd, *(fd for fd, _ in data)], start_new_session=True)
        return Child(popen, time.monotonic())
    finally:
        for fd in pipes:
            os.close(fd)


def spawn(argv, *, cwd, writable, network=False, limits=None, env=None, read_only=False, hide=(),
          stdin=False) -> Child:
    """Starts `argv` in the sandbox (module docstring) and returns the running child; raises Unavailable when no
    sandbox works here. `stdin=True` gives the child a pipe (an MCP server); otherwise /dev/null."""
    reason = available()
    if reason is not None:
        raise Unavailable(reason)
    return _start(list(argv), cwd=cwd, writable=writable, network=network, limits=limits or Limits(), env=env,
                  read_only=read_only, hide=tuple(hide), stdin=stdin)


def collect(child: Child, limits: Limits, *, stop=None) -> Result:
    """Reads the child's stdout and stderr (each capped at `limits.output_bytes`) until it exits; kills its whole
    process group at the cap, at the wall-clock deadline, or when `stop()` is true."""
    deadline = child.started + limits.wall_seconds
    out = {"stdout": bytearray(), "stderr": bytearray()}
    selector = selectors.DefaultSelector()
    for name in out:
        stream = getattr(child.popen, name)
        os.set_blocking(stream.fileno(), False)
        selector.register(stream, selectors.EVENT_READ, name)
    timed_out = capped = stopped = False
    try:
        while selector.get_map():
            if stop is not None and stop():
                stopped = True
                break
            left = deadline - time.monotonic()
            if left <= 0:
                timed_out = True
                break
            for key, _ in selector.select(timeout=min(left, 0.1)):
                chunk = os.read(key.fileobj.fileno(), 65536)
                if not chunk:
                    selector.unregister(key.fileobj)
                    continue
                buffer = out[key.data]
                room = limits.output_bytes - len(buffer)
                buffer.extend(chunk[:room])
                if len(chunk) > room:
                    capped = True
            if capped:
                break
    finally:
        selector.close()
    status = None
    if timed_out or capped or stopped:
        child.kill()
    else:
        try:
            status = child.popen.wait(timeout=max(0.1, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            timed_out = True
            child.kill()
    for stream in (child.popen.stdout, child.popen.stderr):
        try:
            stream.close()
        except OSError:
            pass
    ms = int((time.monotonic() - child.started) * 1000)
    return Result(status, bytes(out["stdout"]), bytes(out["stderr"]), timed_out, capped, stopped, ms)


def run(argv, *, cwd, writable, network=False, limits=None, env=None, read_only=False, hide=(), stop=None) -> Result:
    """`spawn` then `collect`: one command to its end, within the limits. Raises Unavailable without a sandbox."""
    limits = limits or Limits()
    child = spawn(argv, cwd=cwd, writable=writable, network=network, limits=limits, env=env, read_only=read_only,
                  hide=hide)
    return collect(child, limits, stop=stop)


__all__ = ["BOOT", "CHILD_HOME", "CHILD_PATH", "Child", "FIXED_ENV", "Limits", "NEVER_SET", "Result", "SEARCH",
           "Unavailable", "available", "child_spec", "collect", "command", "homes", "reset", "run", "spawn"]
