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
    in the sandbox; a `.git` that is a link refuses the run). Day 1 (ACT-01): so is every `.git`, `.hg`, `.envrc`
    and `.direnv` already in a subfolder (HOOK_NAMES, found by a walk with no limit on the count; for one that is a
    link, what it reaches inside the workspace). Security re-review S1: so is every existing path inside the
    workspace that a git repository or `.envrc` found in it or above it refers to (`config_binds`: the git directory
    a `.git` file names, the configs and their includes, core.hooksPath, core.worktree, and the files that fsmonitor,
    filter, diff, merge, alias and like commands name; what a `.envrc` sources or adds to PATH); a config that
    cannot be read, or that names inside the workspace what does not exist yet, allows no run that can write. bwrap
    cannot refuse a name before it exists, so when the child has
    ended (`collect`, `Child.kill`, an MCP server's `Child.sweep` after each call) each such entry whose identity
    (device and inode; a link's text and target too) was not there before, at any depth, is neutralised: renamed to
    `<name>.refused` (git, direnv and the like read only their own names), the parent folder made writable for the
    moment when the child made it read-only. The result names each one (`made`) and what could not be made
    harmless or looked through (`live`). What was there before is kept in a record outside every workspace
    (`journal_dir`) until the run is settled; a start finds the record of a run cut off before that (`recover`);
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
import re
import selectors
import shlex
import shutil
import signal
import stat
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
    made: tuple = ()                     # Day 1 (ACT-01): the HOOK_NAMES entries the command made, neutralised
    live: tuple = ()                     # ... and what could not be: not renamed, or a folder not looked through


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


# Day 1 (ACT-01): the names a program on your machine obeys when it later runs in a folder (git's config and hooks,
# Mercurial's, direnv's): never left behind by a sandboxed command. bwrap has no rule by name (a mount covers a path
# that exists, not a name that does not yet), so each one a command makes is found after it, by identity, and renamed.
HOOK_NAMES = (".git", ".hg", ".envrc", ".direnv")


def _ident(path: str, info: os.stat_result) -> tuple:
    """What an entry keeps only while it is the same entry: device and inode; for a link also its text and the
    identity of what it reaches (a link's target can be swapped under the same name)."""
    if not stat.S_ISLNK(info.st_mode):
        return (info.st_dev, info.st_ino)
    try:
        text = os.readlink(path)
    except OSError:
        text = None
    try:
        reached = os.stat(path)
        target = (reached.st_dev, reached.st_ino)
    except OSError:
        target = None
    return ("link", info.st_dev, info.st_ino, text, target)


def walk(workspace: str, opened: list | None = None) -> tuple[dict, list]:
    """Every entry named in HOOK_NAMES in `workspace`, at any depth and with no limit on the count, not looking inside
    one and never following a link: {relative path: identity}; and the folders that could not be looked through
    (relative paths). A folder its owner cannot read is opened for the moment: its mode is put back at the end, or
    by the caller that passes `opened` (then (path, mode) pairs are added to it)."""
    found, unread, stack = {}, [], [workspace]
    keep, opened = opened is not None, [] if opened is None else opened
    try:
        while stack:
            top = stack.pop()
            entries = _entries(top, opened)
            if entries is None:
                unread.append(os.path.relpath(top, workspace))
                continue
            for entry in entries:
                if entry.name in HOOK_NAMES:
                    try:
                        found[os.path.relpath(entry.path, workspace)] = _ident(entry.path, entry.stat(
                            follow_symlinks=False))
                    except OSError:
                        unread.append(os.path.relpath(entry.path, workspace))
                elif entry.is_dir(follow_symlinks=False):
                    stack.append(entry.path)
    finally:
        if not keep:
            _close(opened)
    return found, unread


def _close(opened: list) -> None:
    for path, mode in reversed(opened):
        try:
            os.chmod(path, mode)
        except OSError:
            pass


def _entries(top: str, opened: list):
    try:
        with os.scandir(top) as listing:
            return list(listing)
    except PermissionError:
        pass
    except OSError:
        return None
    try:
        mode = stat.S_IMODE(os.lstat(top).st_mode)
        os.chmod(top, mode | stat.S_IRUSR | stat.S_IXUSR)
        opened.append((top, mode))
        with os.scandir(top) as listing:
            return list(listing)
    except OSError:
        return None


def hooks(workspace: str) -> dict:
    """`walk`'s entries: {relative path: identity}."""
    return walk(workspace)[0]


def _git_guard(workspace: str, found: dict | None = None) -> list[str]:
    """Binds the workspace's `.git` (and every HOOK_NAMES entry already in it) again, read-only; for one that is a
    link, what it reaches inside the workspace (module docstring)."""
    git = os.path.join(workspace, ".git")
    if os.path.islink(git):
        raise ValueError("the workspace's .git is a link; nothing runs in it")
    out = ["--ro-bind", git, git] if os.path.exists(git) else []
    for rel in sorted(set(hooks(workspace) if found is None else found) - {".git"}):
        path = os.path.join(workspace, rel)
        if os.path.islink(path):
            path = os.path.realpath(path)
            if not path.startswith(workspace + os.sep) or not os.path.exists(path) \
                    or workspace.startswith(path + os.sep):
                continue
        out += ["--ro-bind", path, path]
    bound = {out[i + 1] for i in range(0, len(out), 3)}
    for path in config_binds(workspace, set(hooks(workspace) if found is None else found) | {".git"}):
        if path not in bound:                         # security re-review S1: what the configs found here refer to
            out += ["--ro-bind", path, path]
    return out


# Security re-review S1: what an existing git config or .envrc in (or above) the workspace refers to is bound again
# read-only, so a command cannot write a hook that git or direnv runs later on your machine
GIT_PATH_KEYS = ("core.hookspath", "include.path", "core.worktree")       # and includeif.<condition>.path
GIT_COMMAND_KEYS = ("core.fsmonitor", "core.sshcommand", "core.editor", "core.pager", "core.askpass",
                    "sequence.editor", "gpg.program", "diff.external")
GIT_COMMAND_SECTIONS = ("filter", "diff", "merge", "alias", "credential", "gpg", "mergetool", "difftool")
ENVRC_SOURCES = ("source_env", "source_env_if_exists", "source", ".", "dotenv", "dotenv_if_exists", "PATH_add",
                 "path_add", "load_prefix", "watch_file")
CONFIG_DEPTH = 10                                       # includes followed, at most
_SECTION = re.compile(r'\[\s*([A-Za-z0-9.\-]+)(?:\s+"((?:[^"\\]|\\.)*)")?\s*\]')
_KEY = re.compile(r"([A-Za-z][A-Za-z0-9\-]*)\s*(?:=\s*(.*))?$")


def _git_value(raw: str) -> str:
    """A git config value: quotes removed, backslash escapes read, a comment (# or ;) outside quotes cut."""
    out, quoted, i = [], False, 0
    while i < len(raw):
        c = raw[i]
        if c == "\\" and i + 1 < len(raw):
            out.append({"n": "\n", "t": "\t", "b": "\b"}.get(raw[i + 1], raw[i + 1]))
            i += 2
            continue
        if c == '"':
            quoted = not quoted
        elif c in "#;" and not quoted:
            break
        else:
            out.append(c)
        i += 1
    if quoted:
        raise ValueError("an unclosed quote")
    return "".join(out).strip()


def git_config(path: str) -> list[tuple[str, str]]:
    """(key, value) pairs of a git config file, the key `section[.subsection].name` with section and name in lower
    case; ValueError when a line cannot be read."""
    with open(path, encoding="utf-8") as handle:
        lines = handle.read().split("\n")
    out, section, i = [], None, 0
    while i < len(lines):
        line = lines[i]
        i += 1
        while line.rstrip().endswith("\\") and i < len(lines):
            line = line.rstrip()[:-1] + lines[i]
            i += 1
        text = line.strip()
        if text.startswith("["):
            m = _SECTION.match(text)
            if m is None:
                raise ValueError("a section header that cannot be read")
            section = m.group(1).lower() + ("." + m.group(2) if m.group(2) is not None else "")
            text = text[m.end():].strip()
        if not text or text[0] in "#;":
            continue
        m = _KEY.match(text)
        if m is None or section is None:
            raise ValueError("a line that cannot be read")
        out.append((f"{section}.{m.group(1).lower()}", _git_value(m.group(2) or "")))
    return out


def _gitdir(entry: str) -> str:
    """The git directory a `.git` entry stands for: itself, or what its `gitdir:` line names."""
    if os.path.isdir(entry):
        return entry
    with open(entry, encoding="utf-8") as handle:
        line = handle.read().strip()
    if not line.startswith("gitdir:"):
        raise ValueError("a .git file without a gitdir line")
    return os.path.normpath(os.path.join(os.path.dirname(entry), line[len("gitdir:"):].strip()))


def _command_paths(value: str, base: str) -> list[tuple[str, bool]]:
    """The words of a command a config or alias runs that can name a file: (path, whether it must exist)."""
    out = []
    for word in shlex.split(value.lstrip("!")):
        word = word.split("=", 1)[-1] if "=" in word and not word.startswith("-") else word
        if not word or word.startswith("-"):
            continue
        out.append((os.path.normpath(os.path.join(base, os.path.expanduser(word))), "/" in word))
    return out


def _git_refs(entry: str) -> list[tuple[str, bool]]:
    """(path, strict) for each path the git repository of `entry` (a `.git` folder or file) refers to: the git
    directory, the configs it reads (config, config.worktree, the common dir's, and their includes) and the paths
    its keys name. `strict`: a path that does not exist must not be made either."""
    gitdir = _gitdir(entry)
    out = [(gitdir, True)]
    common = gitdir
    if os.path.isfile(os.path.join(gitdir, "commondir")):
        with open(os.path.join(gitdir, "commondir"), encoding="utf-8") as handle:
            common = os.path.normpath(os.path.join(gitdir, handle.read().strip()))
        out.append((common, True))
    configs = [os.path.join(common, "config"), os.path.join(gitdir, "config.worktree")]
    pairs, seen = [], set()
    while configs:
        config = configs.pop()
        if config in seen or len(seen) > CONFIG_DEPTH or not os.path.exists(config):
            # one inside the git directory, bound read-only itself, cannot be made by the command
            out.append((config, not any(config.startswith(d + os.sep) for d in (gitdir, common))))
            continue
        seen.add(config)
        out.append((config, True))
        for key, value in git_config(config):
            pairs.append((key, value))
            if key == "include.path" or key.startswith("includeif.") and key.endswith(".path"):
                configs.append(os.path.normpath(os.path.join(os.path.dirname(config), os.path.expanduser(value))))
    worktree = os.path.dirname(entry)
    for key, value in pairs:
        if key == "core.worktree":
            worktree = os.path.normpath(os.path.join(gitdir, value))
    for key, value in pairs:
        if key == "core.hookspath":
            out.append((os.path.normpath(os.path.join(worktree, os.path.expanduser(value))), True))
        elif key == "core.worktree" and worktree != os.path.dirname(entry):
            out.append((worktree, True))
        elif key in GIT_COMMAND_KEYS or key.split(".", 1)[0] in GIT_COMMAND_SECTIONS:
            out += _command_paths(value, worktree)
    return out


def _envrc_refs(entry: str) -> list[tuple[str, bool]]:
    """(path, strict) for each file a `.envrc` sources or adds to PATH (ENVRC_SOURCES)."""
    with open(entry, encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    out = []
    for line in lines:
        words = shlex.split(line, comments=True)
        if not words or words[0] not in ENVRC_SOURCES:
            continue
        for word in words[1:]:
            word = word.rstrip(";")
            if any(c in word for c in "$`*?"):
                raise ValueError("a file it sources is named by a variable or a pattern")
            out.append((os.path.normpath(os.path.join(os.path.dirname(entry), os.path.expanduser(word))), True))
    return out


def config_binds(workspace: str, found) -> list[str]:
    """Security re-review S1: every existing path inside `workspace` that a git repository or `.envrc` found in it
    (HOOK_NAMES entries, `found`) or above it refers to (_git_refs, _envrc_refs), to be bound read-only. ValueError
    (so no run that can write) when a config cannot be read, or when what it refers to inside the workspace does not
    exist yet (a command could make it) or is the workspace itself."""
    entries = [os.path.join(workspace, rel) for rel in found if os.path.basename(rel) in (".git", ".envrc")
               and os.path.lexists(os.path.join(workspace, rel))]
    up = os.path.dirname(workspace)
    while True:
        entries += [os.path.join(up, n) for n in (".git", ".envrc") if os.path.lexists(os.path.join(up, n))]
        if up == os.path.dirname(up):
            break
        up = os.path.dirname(up)
    out = []
    for entry in entries:
        if os.path.islink(entry):
            continue                                    # a link is bound by what it reaches (_git_guard)
        try:
            refs = _git_refs(entry) if os.path.basename(entry) == ".git" else _envrc_refs(entry)
        except (OSError, ValueError) as error:
            if not entry.startswith(workspace + os.sep) and isinstance(error, PermissionError):
                continue                                # a folder above that is not yours to read
            raise ValueError(f"the settings in {entry} could not be read ({error}), so no command that can change "
                             "files runs here") from None
        for path, strict in refs:
            real = os.path.realpath(path)
            if real != workspace and not real.startswith(workspace + os.sep) and not workspace.startswith(real + os.sep):
                continue
            if real == workspace or workspace.startswith(real + os.sep):
                if real != os.path.dirname(entry):
                    raise ValueError(f"the settings in {entry} name the whole place ({path}), so no command that "
                                     "can change files runs here")
                continue
            if os.path.lexists(real):
                if real not in out:
                    out.append(real)
            elif strict:
                raise ValueError(f"the settings in {entry} name {path}, which does not exist yet; a command could "
                                 "make it, so no command that can change files runs here")
    return out


def _harmless(path: str) -> bool:
    """Renames `path` to `<name>.refused` (`.refused-2`, ... when taken); a folder the command made read-only is made
    writable for the moment. False when it could not be renamed."""
    n, dest = 1, path + ".refused"
    while os.path.lexists(dest):
        n += 1
        dest = f"{path}.refused-{n}"
    try:
        os.rename(path, dest)
        return True
    except OSError:
        pass
    parent = os.path.dirname(path)
    try:
        mode = stat.S_IMODE(os.lstat(parent).st_mode)
        os.chmod(parent, mode | stat.S_IWUSR | stat.S_IXUSR)
    except OSError:
        return False
    try:
        os.rename(path, dest)
        return True
    except OSError:
        return False
    finally:
        try:
            os.chmod(parent, mode)
        except OSError:
            pass


def neutralise(workspace: str, before: dict) -> tuple[tuple, tuple]:
    """Day 1 (ACT-01): each HOOK_NAMES entry in `workspace` whose identity is not one `before` holds (a new name, or a
    new entry under an old name: a swapped parent folder) renamed by `_harmless`. Returns the paths it had, and
    what is left that a program may still obey: an entry that could not be renamed, a folder not looked through."""
    opened: list = []
    try:
        after, unread = walk(workspace, opened)
        known = set(before.values())
        made, live = [], list(unread)
        for rel in sorted(r for r, ident in after.items() if ident not in known):
            (made if _harmless(os.path.join(workspace, rel)) else live).append(rel)
    finally:
        _close(opened)
    return tuple(made), tuple(live)


# Each run that can write keeps a record of what was there before (outside every workspace, out of the sandbox's
# sight), removed once it is settled: a run cut off between its end and `neutralise` is settled by the next start.
_OPEN: set = set()                                    # this process's records of runs not yet settled


def journal_dir() -> str:
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(base, "neuroscifi", "sandbox-runs")


def _process(pid: int) -> str | None:
    try:
        with open(f"/proc/{pid}/stat") as handle:
            line = handle.read()
        return f"{pid}:{line[line.rfind(')') + 2:].split()[19]}"
    except (OSError, IndexError):
        return None


def _tuple(value):
    return tuple(_tuple(v) for v in value) if isinstance(value, list) else value


def _keep(workspace: str, before: dict) -> str:
    folder = journal_dir()
    real = os.path.realpath(folder)
    if real == workspace or real.startswith(workspace + os.sep) or workspace.startswith(real + os.sep):
        raise ValueError(f"the workspace {workspace} holds the sandbox's own records ({folder})")
    os.makedirs(folder, mode=0o700, exist_ok=True)
    fd, part = tempfile.mkstemp(prefix=".part-", dir=folder)
    with os.fdopen(fd, "w") as handle:
        json.dump({"workspace": workspace, "process": _process(os.getpid()), "before": list(before.items())}, handle)
        handle.flush()
        os.fsync(handle.fileno())
    path = os.path.join(folder, "run-" + os.path.basename(part)[len(".part-"):] + ".json")
    os.replace(part, path)
    _OPEN.add(path)
    return path


def recover(workspace: str | None = None) -> tuple:
    """Settles every kept record whose process has ended (a crash between a run's end and `neutralise`); returns the
    paths renamed and left in `workspace`, or, with no workspace, in every one (as full paths). Security re-review
    P4-7: a record with something left that could not be made harmless is kept, so each start names it again until
    it is gone."""
    folder = journal_dir()
    try:
        names = sorted(n for n in os.listdir(folder) if n.startswith("run-"))
    except OSError:
        return (), ()
    made, live = [], []
    for name in names:
        path = os.path.join(folder, name)
        try:
            with open(path) as handle:
                data = json.load(handle)
            owner = data.get("process")
            if owner and _process(int(str(owner).split(":")[0])) == owner \
                    and (owner != _process(os.getpid()) or path in _OPEN):
                continue                                  # still running
            ws = data["workspace"]
            before = {rel: _tuple(ident) for rel, ident in data["before"]}
        except (OSError, ValueError, KeyError, TypeError):
            continue
        left = ()
        if os.path.isdir(ws):
            done, left = neutralise(ws, before)
            if ws == workspace:
                made += done
                live += left
            elif workspace is None:
                made += [os.path.join(ws, rel) for rel in done]
                live += [os.path.join(ws, rel) for rel in left]
        if left:
            continue                                      # P4-7: named again at the next start
        try:
            os.unlink(path)
        except OSError:
            pass
    return tuple(made), tuple(live)


def recovered_lines() -> list[str]:
    """Security re-review P4-5: `recover` for every workspace, at `nsf start` and when the worker starts, and what it
    settled in plain words (empty when nothing was left)."""
    made, live = recover()
    out = []
    if made:
        out.append("A command stopped earlier had left files that programs on your machine obey by themselves; they "
                   "are renamed to end in .refused now: " + ", ".join(made[:10]) + ".")
    if live:
        out.append("Files a command left that programs on your machine obey by themselves could not be made "
                   "harmless: " + ", ".join(live[:10]) + ". Do not run git or direnv there until they are removed.")
    return out


def command(argv, *, cwd, writable, spec_fd: int, network=False, read_only=False, hide=(), bwrap=None, python=None,
            data=(), found=None) -> list[str]:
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
        out += _git_guard(workspace, found)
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

    def __init__(self, popen: subprocess.Popen, started: float, workspace: str | None = None, before=None,
                 journal: str | None = None, made=(), live=()):
        self.popen = popen
        self.started = started
        self.workspace, self.before, self.journal = workspace, before, journal
        self.made, self.live = tuple(made), tuple(live)

    def sweep(self) -> tuple[tuple, tuple]:
        """Day 1 (ACT-01): `neutralise` now (an MCP server is still running); what it renamed and what is left, new
        since the last sweep."""
        if self.before is None:
            return (), ()
        made, live = neutralise(self.workspace, self.before)
        made = tuple(m for m in made if m not in self.made)
        self.made, self.live = self.made + made, live
        return made, live

    def settle(self) -> None:
        """`sweep` once the child has ended, then the run's record is removed (module docstring)."""
        if self.before is None:
            return
        _OPEN.discard(self.journal)
        self.sweep()
        self.before = None
        if self.journal is not None and not self.live:     # P4-7: what is left live is named again at each start
            try:
                os.unlink(self.journal)
            except OSError:
                pass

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
        if self.popen.poll() is not None:
            self.settle()

    def alive(self) -> bool:
        return self.popen.poll() is None


def _start(argv, *, cwd, writable, network, limits, env, read_only, hide, stdin) -> Child:
    pipes = []
    data = []
    workspace = before = journal = None
    made = live = ()
    if not read_only:                        # Day 1 (ACT-01): what was there, kept before anything starts
        workspace = _real_dir(writable)
        made, live = recover(workspace)
        before = hooks(workspace)
        journal = _keep(workspace, before)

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
                       spec_fd=spec_fd, found=before)
        popen = subprocess.Popen(line, stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={}, close_fds=True,
                                 pass_fds=[spec_fd, *(fd for fd, _ in data)], start_new_session=True)
        return Child(popen, time.monotonic(), workspace, before, journal, made, live)
    except BaseException:
        if journal is not None:
            try:
                os.unlink(journal)
            except OSError:
                pass
        raise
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
    try:
        return _collect(child, limits, stop, deadline, out, selector)
    finally:
        if child.alive():                    # Day 1 (ACT-01): collecting was cut off by an error: end it, settle it
            child.kill()
        child.settle()


def _collect(child, limits, stop, deadline, out, selector) -> Result:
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
    child.settle()
    return Result(status, bytes(out["stdout"]), bytes(out["stderr"]), timed_out, capped, stopped, ms, child.made,
                  child.live)


def run(argv, *, cwd, writable, network=False, limits=None, env=None, read_only=False, hide=(), stop=None) -> Result:
    """`spawn` then `collect`: one command to its end, within the limits. Raises Unavailable without a sandbox."""
    limits = limits or Limits()
    child = spawn(argv, cwd=cwd, writable=writable, network=network, limits=limits, env=env, read_only=read_only,
                  hide=hide)
    return collect(child, limits, stop=stop)


__all__ = ["BOOT", "CHILD_HOME", "CHILD_PATH", "Child", "FIXED_ENV", "HOOK_NAMES", "Limits", "NEVER_SET", "Result",
           "SEARCH", "Unavailable", "available", "child_spec", "collect", "command", "config_binds", "git_config",
           "homes", "hooks", "journal_dir", "neutralise", "recovered_lines", "recover", "reset", "run", "spawn", "walk"]
