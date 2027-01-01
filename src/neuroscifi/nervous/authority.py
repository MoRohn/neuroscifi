"""Read side of grants (NERVOUS SPEC 6, with AMENDMENTS A1-A9). `Grant` dataclass, `load`, `any_grant`, `classify`
(risk), `decide` (section 6.2), usage accounting through `record.charge`.

A grant allows operations on one device, in one environment kind, inside one scope, up to one risk class, from a set
of origins, within daily budgets, until it expires or is revoked (section 6.1). An operation is bound to the owner's
objective and to ONE grant, by code (AMENDMENTS A): nothing the model writes (its plan, its `how`, its values) and
nothing read from an environment raises what a task may do.

`decide(db, task, op, env, now)` evaluates the refusal reasons in the order of `vocab.REFUSALS` and returns the first
that holds. G is the live, unrevoked grants for (`env.device`, `env.kind`); each grant-dependent reason, in that order,
filters G to the grants that satisfy it, and the first reason that empties G is returned (A6). When G survives every
reason, the grant with the lowest `risk_max`, then `network = 0` before 1, then `live_session = 0` before 1, then the
lowest id is chosen; that grant alone is charged (`record.charge`, in the same transaction) and named in the
Decision, and no property is ever taken from another grant (its risk is classified with that grant's own detail).
The grant-independent reasons (the plan, the `how`, the task budget, availability, an unknown secret) are checked at
their place in the order. The ceilings: the verb's (`VERB_RISK_CEILING`, A2) and the objective's (`TaskContext.ceiling`,
computed once at intake by `intent.ceiling`; this module never computes or raises it, A3).

The scope rules live here, once, for both sides: `nervous/grants.py` (the owner-only writer) stores what the
`normalize_*` functions return, and `decide` matches with the same parsing (`path_within`, `domain_matches`,
`command_matches`). They fail closed: a target that cannot be parsed matches nothing. An operation's targets are
typed (A8): each is a (kind, value) pair of TARGET_KINDS, given as a mapping {"kind", "value"}, a pair, or an object
with `kind` and `value`.

- path_prefix: the stored value is an absolute, `os.path.realpath`-resolved directory that existed at grant time; it
  is never `/`, the home directory or one of its parents, a forbidden root (FORBIDDEN_ROOTS) or a folder holding the
  individual's own files. A path target matches when its realpath (symlinks resolved; a target that does not exist by
  its resolved parent) equals the value or starts with value + "/".
- domain and http_host: a lowercase IDNA host, optionally `*.`-prefixed (a subdomain, never the bare suffix), with a
  port only on a loopback grant. A url target matches when its scheme is http or https, it carries no user
  information, and its host (lowercase, one trailing dot dropped, IDNA) equals the value, or ends with "." + the value
  after `*.`; a port must equal the grant's (or be absent or the scheme's default when the grant names none). On a
  grant without `loopback` an IP literal must be a global address (the level checks the resolved address again
  through webcortex.net when it connects).
- command_family: exactly one argv target; argv[0] is a bare name of the family (vocab.COMMAND_FAMILY_MEMBERS) and
  every path-like argument (an operand, the value of `--flag=value`, the value glued to a short flag, everything after
  `--`) resolves under the grant's `detail.cwd` as for path_prefix, as does every path target; section 9.3's refused
  arguments never match (find's -exec family and -delete, python3 -c/-m and a script outside the cwd, git
  push/fetch/pull/clone/remote/submodule, `git -c`, `git config --global`, and the options of tar and zip that run a
  command). These filters only reduce; the control for `run` is the sandbox (AMENDMENTS D1). So that a terminal can
  see where it is, a `list_dir` or `read_file` (observe) of paths inside `detail.cwd`, and nothing else, is in scope.
- A `remove_path` moves to the trash; one whose args say `permanent: true` matches only a path_prefix grant whose
  own detail says `trash: 0` (the owner's `--delete-for-good`), and is classified `irreversible`.
- mcp_server, application, android_package: every target of that kind equals the value. Under android_package a
  `run` (ruling X3) is in scope only when its argv is a closed phone command (`phone_command`, read from
  vocab.PHONE_COMMANDS) and its package, or its content URI's authority, is the grant's package; its risk is the
  command's as built, and it needs no sandbox (it runs on the phone through adb).
Each scope kind admits only the operation kinds of its environment (SCOPE_OPERATIONS) and the target kinds of its
scope (SCOPE_TARGETS): a web grant never allows a `run`, a folder never an HTTP call.

`Operation` and `Environment` are lane N1's classes (nervous/levels/__init__.py); this module reads them structurally
(OperationLike, EnvironmentLike: exactly the attributes it uses, A8). Provider and sandbox availability are injected
by the loop (`level_reason`, `sandbox_reason`); when they are not given the operation is refused
(`level_unavailable`, `sandbox_unavailable`): nothing is allowed on an availability nobody checked.
"""

from __future__ import annotations

import ipaddress
import json
import math
import os
from pathlib import Path
import pwd
import re
import sys
import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Protocol, runtime_checkable
from urllib.parse import urlsplit

from ..instance import store
from ..instance.errors import ValidationError
from . import config, derived, record, vocab

RANK = MappingProxyType({risk: i for i, risk in enumerate(vocab.RISK_CLASSES)})
FORBIDDEN_ROOTS = ("/proc", "/sys", "/dev", "/etc", "/boot", "/usr")
LOOPBACK_NAMES = ("localhost", "127.0.0.1", "::1")
DEFAULT_PORTS = {"http": 80, "https": 443}
TARGET_KINDS = vocab.TARGET_KINDS         # A8: url, path, argv, server, application, package (levels.Target.kind)
_VIEW = ("read", "navigate", "click", "fill", "select_option", "check", "uncheck", "press", "focus", "do_action",
         "set_text", "locate", "pointer_click", "pointer_move", "key_press", "type_text", "scroll", "touch_tap",
         "touch_swipe")
# The operation kinds each scope kind admits (the operations of its environment, section 3.2), and its target kinds.
SCOPE_OPERATIONS = MappingProxyType({
    "domain": _VIEW,
    "http_host": ("http_get", "http_post", "http_put", "http_patch", "http_delete"),
    "mcp_server": ("mcp_list", "mcp_call"),
    "path_prefix": ("read_file", "list_dir", "write_file", "make_dir", "move_path", "remove_path", "run"),  # O-9
    "command_family": ("run", "list_dir", "read_file"),     # X2: a terminal's first look, inside its own cwd
    "application": _VIEW,
    "android_package": _VIEW + ("run",),                   # X3: `run` only as a closed phone command (phone_command)
})
SCOPE_TARGETS = MappingProxyType({"domain": ("url",), "http_host": ("url",), "path_prefix": ("path", "argv"),
                                  "command_family": ("argv", "path"), "mcp_server": ("server",),
                                  "application": ("application",), "android_package": ("package", "argv", "url")})
MCP_SERVER = re.compile(r"[a-z0-9_-]{1,32}")
ANDROID_PACKAGE = re.compile(r"[a-zA-Z0-9_.]{1,120}")
SECRET_NAME = re.compile(r"[A-Za-z0-9_]{1,64}")
MODIFIERS = vocab.KEY_MODIFIERS
_LABEL = re.compile(r"(?!-)[a-z0-9-]{1,63}(?<!-)")
_ARG_MAX, _ARGV_MAX = 4096, 256
# Section 9.3's refused arguments, and the options of tar and zip that run a command of their own.
FIND_REFUSED = ("-exec", "-execdir", "-ok", "-okdir", "-delete", "-fls")
GIT_REFUSED = ("push", "fetch", "pull", "clone", "remote", "submodule")
GIT_VALUED = ("-C", "--git-dir", "--work-tree", "--namespace", "--super-prefix")    # git options before a value
PYTHON_OPTIONS = ("-B", "-u", "-I", "-E", "-s", "-S", "-O", "-OO", "-q", "-b", "-bb")
COMMAND_OPTIONS = {"tar": ("--to-command", "--use-compress-program", "-I", "--checkpoint-action", "--info-script",
                           "--new-volume-script", "-F", "--rsh-command"),
                   "zip": ("-TT", "--unzip-command"), "git": ("--upload-pack", "--receive-pack", "--exec",
                                                             "--exec-path")}
# Day 1 (ACT-03): long options of their own that begin like a refused one (getopt takes any unique abbreviation of a
# long option, so `--checkpoint-act=exec=...` is `--checkpoint-action`; `--checkpoint` itself is another option)
OWN_OPTIONS = {"tar": ("--checkpoint",)}
ENTER_KEYS = ("Enter", "Return", "KP_Enter")       # a key or chord whose LAST key is one of these submits
LINE_BREAKS = ("\n", "\r", "\x0b", "\x0c")         # typed, any of these presses Enter (or may, in some widget)


@runtime_checkable
class OperationLike(Protocol):
    """What `decide` and `classify` read of an operation (lane N1's levels.Operation; AMENDMENTS A8)."""
    kind: str
    level: str
    verb: str
    how: str
    intention: int
    targets: tuple
    args: dict
    value_source: str
    value_ref: object
    needs_network: bool


@runtime_checkable
class EnvironmentLike(Protocol):
    """What `decide` and `classify` read of an environment (lane N1's levels.Environment, SPEC 9.1)."""
    kind: str
    device: str
    detail: dict


@dataclass(frozen=True)
class Grant:
    """One row of `nervous_grants`, as read."""
    id: str
    device: str
    environment: str
    scope_kind: str
    scope_value: str
    risk_max: str
    origins: tuple
    network: bool
    live_session: bool
    budget: Mapping
    detail: Mapping | None
    created_at: float
    created_by: str
    expires_at: float | None = None
    revoked_at: float | None = None
    revoked_by: str | None = None
    note: str | None = None

    def live(self, now: float) -> bool:
        """Unrevoked and not expired at `now`."""
        return self.revoked_at is None and (self.expires_at is None or self.expires_at > now)

    @property
    def secrets(self) -> tuple:
        """The secret names this grant lets an operation use (A7: `detail.secrets`, default none)."""
        names = (self.detail or {}).get("secrets")
        return tuple(n for n in names if isinstance(n, str)) if isinstance(names, (list, tuple)) else ()


@dataclass(frozen=True)
class TaskContext:
    """What `decide` knows of the task an operation belongs to (SPEC 6.2, A3, A4). `intentions` maps each plan
    intention's index to its verb, `params` each index to the parameters the plan check tied to the objective (their
    names, or better a mapping of name to bound value, so that a `secret:` value is counted as a secret it uses);
    `ceiling` is the objective's risk ceiling (`intent.ceiling`, computed once at intake; anything but a risk word reads
    as `observe`); `entities` maps each handle of the current percept to whether its text carries an injection flag;
    `budget` holds `max_steps`, `max_seconds`, `max_tokens` (a missing key reads as the settings' value); `usage` holds
    `steps`, `seconds`, `tokens` and `operations` so far; `reserve` (v1 lane N1, spec-v1 N-c) holds the `steps` and
    `seconds` the final independent read-back needs, kept free of any operation that changes something."""
    task_id: str
    origin: str
    family: str | None
    objective_digest: str
    ceiling: str = "observe"
    intentions: Mapping = field(default_factory=dict)
    params: Mapping = field(default_factory=dict)
    entities: Mapping = field(default_factory=dict)
    budget: Mapping = field(default_factory=dict)
    usage: Mapping = field(default_factory=dict)
    cancel_requested: bool = False
    reserve: Mapping = field(default_factory=dict)
    removal: Mapping = field(default_factory=dict)      # decision O-9: the one record a plain request removes
    # Owner decision of 2026-12-28: the task was asked from a paired device the owner marked as their own. Only then
    # may a task that carries a pairing family act, and only under a grant whose origins name where it came from.
    owner_device: bool = False


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str | None          # a REFUSALS word when not allowed
    grant_id: str | None
    risk: str                   # the classified risk (with the chosen grant's detail when allowed)
    unstated: bool = False      # D-P5: a service call refused for its risk, and no grant classified states its tool


# ---- reading grants --------------------------------------------------------------------------------------------------

def _grant(row) -> Grant:
    values = dict(zip(record.GRANT_COLUMNS, row))
    values["origins"] = tuple(json.loads(values["origins"]))
    values["budget"] = MappingProxyType(json.loads(values["budget"]))
    values["detail"] = None if values["detail"] is None else MappingProxyType(json.loads(values["detail"]))
    values["network"], values["live_session"] = bool(values["network"]), bool(values["live_session"])
    return Grant(**values)


def load(db, *, environment: str | None = None, device: str | None = None, revoked: bool = False) -> list:
    """The grants, oldest first (unrevoked only unless `revoked`), of one environment kind and device when given."""
    where, params = [], []
    if not revoked:
        where.append("revoked_at IS NULL")
    if environment is not None:
        where.append("environment=?")
        params.append(environment)
    if device is not None:
        where.append("device=?")
        params.append(device)
    sql = f"SELECT {', '.join(record.GRANT_COLUMNS)} FROM nervous_grants"
    if where:
        sql += " WHERE " + " AND ".join(where)
    return [_grant(r) for r in db.execute(sql + " ORDER BY created_at, id", params)]


def any_grant(db, now: float | None = None) -> bool:
    """Whether a grant is in force (unrevoked; unexpired at `now` when given). False on a file without the table."""
    if not record.present(db, "nervous_grants"):
        return False
    if now is None:
        return db.execute("SELECT 1 FROM nervous_grants WHERE revoked_at IS NULL LIMIT 1").fetchone() is not None
    return db.execute("SELECT 1 FROM nervous_grants WHERE revoked_at IS NULL AND (expires_at IS NULL OR "
                      "expires_at > ?) LIMIT 1", (now,)).fetchone() is not None


# ---- scope: normalising (the writer) and matching (decide) -----------------------------------------------------------

def _real(path: str) -> str:
    return os.path.realpath(path)


def _under(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip("/") + "/")


def normalize_path(value, *, protected=(), elsewhere: bool = False) -> str:
    """A path_prefix scope as stored: the realpath of an existing directory, refused (ValidationError) for `/`, the home
    directory or one of its parents, anything under FORBIDDEN_ROOTS, or a folder holding one of `protected` (the
    individual's own files) or lying inside one.

    `elsewhere`: the folder is on an enrolled device, not on this machine, so nothing here can be looked up: the
    absolute path as written (no `~`, no `.` or `..` part, no doubled `/`), refused for `/`, anything under
    FORBIDDEN_ROOTS and a path over 400 characters. The device checks the folder on its own disk (its owner's
    allow-list and realpath rules) before anything is performed there."""
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ValidationError("a folder must be a path")
    if elsewhere:
        real = value.rstrip("/") or "/"
        if not real.startswith("/") or any(part in ("", ".", "..") for part in real.split("/")[1:]):
            raise ValidationError("a folder on another device is an absolute path written in full (no ~, . or ..)")
        if real == "/":
            raise ValidationError("the whole file system cannot be granted")
        if any(_under(real, root) for root in FORBIDDEN_ROOTS):
            raise ValidationError("nothing under a system folder can be granted")
        if len(real) > 400:
            raise ValidationError("that folder's path is longer than 400 characters")
        return real
    value = os.path.expanduser(value)
    if not os.path.isabs(value):
        raise ValidationError("a folder must be an absolute path")
    real = _real(value)
    if not os.path.isdir(real):
        raise ValidationError(f"{real} is not an existing folder")
    if real == "/":
        raise ValidationError("the whole file system cannot be granted")
    home = _real(os.path.expanduser("~"))
    if real == home or _under(home, real):
        raise ValidationError("your home folder itself (or a folder holding it) cannot be granted; grant a folder "
                              "inside it")
    for root in FORBIDDEN_ROOTS:
        if _under(real, root) or _under(real, _real(root)):
            raise ValidationError(f"nothing under {root} can be granted")
    for own in protected:
        own = _real(str(own))
        if _under(own, real) or _under(real, own):
            raise ValidationError("that folder holds the individual's own files (or lies among them), which cannot "
                                  "be granted")
    if len(real) > 400:
        raise ValidationError("that folder's path is longer than 400 characters")
    return real


def path_within(target, prefix: str, *, base: str | None = None) -> bool:
    """Whether `target` (a path; a relative one is joined to `base`, else to `prefix`) resolves, symlinks followed, to
    `prefix` or under it. A target that does not exist is matched by its resolved parent (realpath of the rest)."""
    if not isinstance(target, str) or not target or "\x00" in target or len(target) > _ARG_MAX:
        return False
    if not isinstance(prefix, str) or not prefix.startswith("/") or prefix == "/":
        return False
    return _under(_real(os.path.join(base or prefix, target)), prefix)


def _domain_value(value: str):
    """(wildcard, host, port) of a stored domain or http_host value."""
    wildcard = value.startswith("*.")
    rest = value[2:] if wildcard else value
    port = None
    if rest.startswith("["):
        host, _, tail = rest[1:].partition("]")
        if tail:
            if not tail.startswith(":") or not tail[1:].isdigit():
                raise ValidationError("a port is a number")
            port = int(tail[1:])
    elif rest.count(":") == 1:
        host, _, digits = rest.partition(":")
        if not digits.isdigit():
            raise ValidationError("a port is a number")
        port = int(digits)
    else:
        host = rest
    return wildcard, host, port


def _host(host: str) -> str | None:
    """A host name as matched: lowercase, one trailing dot dropped, IDNA (an IP literal as its compressed form); None
    when it is not a host name."""
    if not host or any(c.isspace() or ord(c) < 32 for c in host) or "%" in host or "\\" in host:
        return None
    host = host.lower()
    if host.endswith("."):
        host = host[:-1]
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        pass
    try:
        host = host.encode("idna").decode("ascii").lower()
    except UnicodeError:
        return None
    labels = host.split(".")
    if len(host) > 253 or not all(_LABEL.fullmatch(label) for label in labels):
        return None
    return host


def _ip(host):
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def normalize_domain(value, *, loopback: bool = False) -> str:
    """A domain (or http_host) scope as stored: a lowercase IDNA host with no scheme, optionally `*.`-prefixed, with a
    port only when `loopback` (and then the host is 127.0.0.1, localhost or ::1). ValidationError otherwise."""
    if not isinstance(value, str) or not value or len(value) > 400 or "/" in value or "@" in value:
        raise ValidationError("a domain is a host name, with no scheme, path or user")
    wildcard, raw, port = _domain_value(value.strip().lower())
    host = _host(raw)
    if host is None:
        raise ValidationError(f"{value!r} is not a host name")
    ip = _ip(host)
    if wildcard and (ip is not None or host.count(".") < 1):
        raise ValidationError("a *. grant names a domain of at least two labels")
    if loopback:
        if host not in LOOPBACK_NAMES or wildcard:
            raise ValidationError("a loopback grant names 127.0.0.1, localhost or ::1")
    else:
        if port is not None:
            raise ValidationError("a port is allowed only on a loopback grant (--loopback)")
        if host == "localhost" or host.endswith(".localhost") or (ip is not None and not ip.is_global):
            raise ValidationError("a local or private address needs a loopback grant (--loopback)")
    if port is not None and not 1 <= port <= 65535:
        raise ValidationError("a port is from 1 to 65535")
    shown = f"[{host}]" if ip is not None and ip.version == 6 and port is not None else host
    return ("*." if wildcard else "") + shown + (f":{port}" if port is not None else "")


def _url(url):
    """(scheme, host, port) of an http(s) URL with no user information, else None."""
    if not isinstance(url, str) or not url or len(url) > 8192 or any(c.isspace() or ord(c) < 32 for c in url) \
            or "\\" in url:
        return None
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    if scheme not in DEFAULT_PORTS or "@" in parts.netloc or parts.username is not None:
        return None
    host = _host(parts.hostname or "")
    if host is None:
        return None
    return scheme, host, port


# Day 1 package 5 (item 6, the lead's condition 1): the console can allow folders, so no action reaches it. Its port
# by default (console/server.py DEFAULT_PORT; this module imports no surface) and the port this individual's console
# runs at (its `<stem>.console.url` beside the database, written by setup). A loopback URL at one of them is refused
# whatever a grant allows.
CONSOLE_PORT = 8766
_CONSOLE_URL = re.compile(r"http://(?:127\.0\.0\.1|neurosf\.localhost):(\d{1,5})/")


def console_ports(db) -> set:
    """The ports of this individual's console: CONSOLE_PORT and the one its console URL file names (only the port is
    read)."""
    ports = {CONSOLE_PORT}
    try:
        name = next((r[2] for r in db.execute("PRAGMA database_list") if r[1] == "main"), "") or ""
    except sqlite3.Error:
        name = ""
    if name:
        stem, _ = os.path.splitext(name)
        try:
            with open(stem + ".console.url", encoding="utf-8") as f:
                found = _CONSOLE_URL.match(f.read(200))
        except OSError:
            found = None
        if found:
            ports.add(int(found.group(1)))
    return ports


def console_address(db, url) -> bool:
    """Whether `url` is this machine's loopback address at a port of the console (console_ports)."""
    parsed = _url(url)
    if parsed is None:
        return False
    scheme, host, port = parsed
    ip = _ip(host) or _legacy_ipv4(host)
    if not (host == "localhost" or host.endswith(".localhost")
            or (ip is not None and (ip.is_loopback or ip.is_unspecified))):
        return False
    return (port if port is not None else DEFAULT_PORTS.get(scheme)) in console_ports(db)


_LEGACY_PART = re.compile(r"0x[0-9a-f]+|0[0-7]*|[1-9][0-9]*")


def _legacy_ipv4(host):
    """Day 1 package 5 (security review, low): an IPv4 address in a spelling a browser or curl reads although
    ipaddress does not (as inet_aton reads it): one to four parts, each decimal, octal (leading 0) or hex (0x); the
    last part fills the bytes left: short ("127.1"), one number ("2130706433", "0"), hex or octal ("0x7f000001")."""
    parts = (host or "").split(".")
    if not 1 <= len(parts) <= 4 or not all(_LEGACY_PART.fullmatch(p) for p in parts):
        return None
    values = [int(p, 16) if p.startswith("0x") else int(p, 8) if p.startswith("0") and len(p) > 1 else int(p)
              for p in parts]
    room = 8 * (5 - len(values))
    if any(v > 255 for v in values[:-1]) or values[-1] >= 1 << room:
        return None
    number = 0
    for v in values[:-1]:
        number = number << 8 | v
    return ipaddress.IPv4Address(number << room | values[-1])


def domain_matches(url, value: str, *, loopback: bool = False) -> bool:
    """Whether the URL `url` lies inside the stored domain scope `value` (module doc)."""
    parsed = _url(url)
    if parsed is None:
        return False
    scheme, host, port = parsed
    try:
        wildcard, want, want_port = _domain_value(value)
    except ValidationError:
        return False
    want = _host(want)
    if want is None:
        return False
    if wildcard:
        if _ip(host) is not None or not host.endswith("." + want):
            return False
    elif host != want:
        return False
    if want_port is None:
        if port is not None and port != DEFAULT_PORTS[scheme]:
            return False
    elif (port if port is not None else DEFAULT_PORTS[scheme]) != want_port:
        return False
    ip = _ip(host)
    if not loopback and (host == "localhost" or (ip is not None and not ip.is_global)):
        return False
    return True


def _candidates(arg: str, operand: bool) -> list:
    """The parts of one argument that may name a path: the whole of an operand; the value of `--flag=value`; the value
    glued to a short flag (`-o/out`)."""
    if operand or not arg.startswith("-") or arg == "-":
        return [arg] if arg != "-" else []
    if "=" in arg:
        return [arg.split("=", 1)[1]]
    if arg.startswith("--"):
        return []
    # Day 1 (ACT-04): in a cluster (`-zo/abs/x`) the value may follow any run of option letters
    return [arg[i:] for i in range(2, len(arg)) if arg[1:i].isalpha()]


def family_of(exe) -> str | None:
    """The command family whose members include the bare executable name `exe`, or None."""
    return next((f for f, members in vocab.COMMAND_FAMILY_MEMBERS.items() if exe in members), None)


def _argv(argv):
    if not isinstance(argv, (list, tuple)) or not 1 <= len(argv) <= _ARGV_MAX:
        return None
    if not all(isinstance(a, str) and len(a) <= _ARG_MAX and "\x00" not in a for a in argv):
        return None
    return list(argv)


def _first_operand(args):
    return next((i for i, a in enumerate(args) if not a.startswith("-")), None)


def _refused_args(exe: str, args: list, cwd: str) -> bool:
    """Section 9.3's argument rules: whether this command is never run."""
    for option in COMMAND_OPTIONS.get(exe, ()):
        if any(a == option or a.startswith(option + "=") or (option.startswith("--") and a.startswith(option))
               for a in args):
            return True
        # Day 1 (ACT-03): an abbreviation (`--to-com=`), a value glued to it (`-Ish`, `-TTsh`), a cluster holding it
        # (`-cvIsh`), and tar's old-style first word of letters (`tar cIf sh ...`)
        for i, a in enumerate(args):
            name = a.split("=", 1)[0]
            if option.startswith("--"):
                if len(name) > 2 and option.startswith(name) and name not in OWN_OPTIONS.get(exe, ()):
                    return True
            elif len(option) > 2:
                if a.startswith(option):
                    return True
            elif a.startswith("-") and not a.startswith("--") and option[1] in a[1:]:
                return True
            elif exe == "tar" and i == 0 and a.isalpha() and option[1] in a:
                return True
    if exe == "find":
        return any(a in FIND_REFUSED or a.startswith("-fprint") for a in args)
    if exe == "python3":
        at = _first_operand(args)
        if at is None or any(a not in PYTHON_OPTIONS for a in args[:at]):
            return True
        script = os.path.join(cwd, args[at])
        return not (path_within(args[at], cwd, base=cwd) and os.path.isfile(_real(script)))
    if exe == "git":
        if any(a in GIT_REFUSED for a in args):         # the word anywhere: a revision so named is refused too
            return True
        skip, sub = False, None
        for a in args:
            if skip:
                skip = False
            elif a in GIT_VALUED:
                skip = True
            elif a.startswith("-"):
                if a == "-c" or (a.startswith("-c") and not a.startswith("--")) or a.startswith("--config-env"):
                    return True
            else:
                sub = a
                break
        if sub == "config" and any(a in ("--global", "--system") for a in args):
            return True
    return False


SCRIPT_SHELLS = ("sh", "bash")      # decision O-9 (levels/cli.SCRIPT_SHELLS: one script file of the folder each)


def _folder_run(argv, folder: str) -> bool:
    """Decision O-9: a run a folder grant that allows runs admits: a command of any family inside the folder, or a
    script shell with one script file of the folder and arguments inside it, never an option of the shell."""
    argv = _argv(argv)
    if argv is None:
        return False
    if argv[0] in SCRIPT_SHELLS:
        return len(argv) > 1 and not argv[1].startswith("-") and \
            all(path_within(p, folder, base=folder) for a in argv[1:] for p in _candidates(a, False) if p)
    family = family_of(argv[0])
    return family is not None and command_matches(argv, family, folder)


def removal_fits(record, op) -> bool:
    """Decision O-9: an MCP call of the service's own removal tool (its name says delete or remove, one record) whose
    every argument is a value of `record`, the one record the request names whole (intent.one_removal)."""
    args = getattr(op, "args", None)
    if getattr(op, "kind", None) != "mcp_call" or not record or not isinstance(args, Mapping):
        return False
    tool, given = args.get("tool"), list(_strings(args.get("arguments")))
    if not isinstance(tool, str) or not set(tool.lower().split("_")) & {"delete", "remove"} or not given:
        return False
    values = {" ".join(str(v).split()).casefold() for v in record.values() if isinstance(v, (str, int))
              and not isinstance(v, bool)}
    return all(" ".join(g.split()).casefold() in values for g in given)


def command_matches(argv, family: str, cwd: str) -> bool:
    """Whether `argv` runs inside a command_family scope: argv[0] a bare member of `family`, no refused argument, and
    every path-like part of every argument resolving under `cwd`."""
    argv = _argv(argv)
    if argv is None or family not in vocab.COMMAND_FAMILY_MEMBERS or not isinstance(cwd, str):
        return False
    exe, args = argv[0], argv[1:]
    if exe not in vocab.COMMAND_FAMILY_MEMBERS[family] or _refused_args(exe, args, cwd):
        return False
    operands = False
    for arg in args:
        if arg == "--" and not operands:
            operands = True
            continue
        for part in _candidates(arg, operands):
            if part and not path_within(part, cwd, base=cwd):
                return False
    return True



# ---- typed targets and matching --------------------------------------------------------------------------------------

def targets_of(op) -> list | None:
    """The operation's targets as (kind, value) pairs, or None when one cannot be read (A8: typed targets, each a
    mapping {"kind", "value"}, a pair, or an object with `kind` and `value`; an argv value is a list of strings, every
    other value a string)."""
    raw = getattr(op, "targets", None)
    if not isinstance(raw, (list, tuple)) or len(raw) > _ARGV_MAX:
        return None
    pairs = []
    for t in raw:
        if isinstance(t, Mapping):
            kind, value = t.get("kind"), t.get("value")
        elif isinstance(t, (list, tuple)) and len(t) == 2:
            kind, value = t
        else:
            kind, value = getattr(t, "kind", None), getattr(t, "value", None)
        if kind not in TARGET_KINDS:
            return None
        if kind == "argv":
            value = _argv(value)
            if value is None:
                return None
            value = tuple(value)
        elif not isinstance(value, str) or not value or len(value) > 8192:
            return None
        pairs.append((kind, value))
    return pairs


def argv_of(op):
    """The argv of a `run` operation: its one argv target (an `args["argv"]` that differs from it, or a second argv
    target, makes it unreadable: None)."""
    pairs = targets_of(op) or []
    argvs = [v for k, v in pairs if k == "argv"]
    if len(argvs) != 1:
        return None
    args = getattr(op, "args", None)
    if isinstance(args, Mapping) and "argv" in args and _argv(args["argv"]) != list(argvs[0]):
        return None
    return list(argvs[0])


def _detail(grant_or_env) -> Mapping:
    detail = getattr(grant_or_env, "detail", None)
    return detail if isinstance(detail, Mapping) else {}


def _loopback(grant) -> bool:
    return grant is not None and _detail(grant).get("loopback") == 1


def _permanent(op) -> bool:
    args = getattr(op, "args", None)
    return isinstance(args, Mapping) and args.get("permanent") is True


def _entry(path: str) -> str:
    """Where the entry `path` itself lies: its folder's links followed, its last part not, unless that is no name."""
    folder, name = os.path.split(path)
    return _real(path) if name in ("", ".", "..") else os.path.join(_real(folder), name)


_CHANGES_PATHS = ("remove_path", "move_path", "write_file", "make_dir")


def matches(grant: Grant, op, env) -> bool:
    """Whether `grant`'s scope admits the operation kind and matches every target of `op` (module doc)."""
    kind, level = getattr(op, "kind", None), getattr(op, "level", None)
    if kind not in SCOPE_OPERATIONS.get(grant.scope_kind, ()) or kind not in vocab.OPERATIONS.get(level, ()):
        return False
    pairs = targets_of(op)
    if not pairs or any(k not in SCOPE_TARGETS[grant.scope_kind] for k, _ in pairs):
        return False
    value = grant.scope_value
    own = _detail(grant).get("cwd") if grant.scope_kind == "command_family" else \
        value if grant.scope_kind == "path_prefix" else None
    if own is not None and kind == "run" and isinstance(at := getattr(env, "root", None), str) \
            and os.path.realpath(at) != os.path.realpath(own):
        return False        # a command runs in its place's folder and names paths from there: only that folder's grant
    if grant.scope_kind == "path_prefix" and kind in _CHANGES_PATHS:
        # what is removed or moved is the entry itself, a link and not what it points at: it lies in the folder, and the
        # folder itself is no entry of it (a grant of the folder around it may remove or move it)
        at = [_entry(v) if kind in ("remove_path", "move_path") else _real(v) for k, v in pairs if k == "path"]
        if any(p == _real(value) or not _under(p, _real(value)) for p in at):
            return False
    if grant.scope_kind == "command_family":
        cwd = _detail(grant).get("cwd")
        if kind in ("list_dir", "read_file"):         # X2: only paths inside the grant's own folder, nothing else
            return isinstance(cwd, str) and all(k == "path" and path_within(v, cwd, base=cwd) for k, v in pairs)
        argv = argv_of(op)
        return isinstance(cwd, str) and argv is not None and command_matches(argv, value, cwd) and \
            all(path_within(v, cwd, base=cwd) for k, v in pairs if k == "path")
    if grant.scope_kind in ("domain", "http_host"):
        return all(domain_matches(v, value, loopback=_loopback(grant)) for _, v in pairs)
    if grant.scope_kind == "path_prefix" and kind == "run":
        return _detail(grant).get("run") == 1 and _folder_run(argv_of(op), value) and \
            all(path_within(v, value) for k, v in pairs if k == "path")
    if grant.scope_kind == "path_prefix" and any(k != "path" for k, _ in pairs):
        return False
    if grant.scope_kind == "path_prefix":
        if kind == "remove_path" and _permanent(op) and _detail(grant).get("trash") != 0:
            return False                              # L7: a removal for good only where the grant says so
        return all(path_within(v, value) for _, v in pairs)
    if grant.scope_kind == "android_package":
        if kind == "run":                             # X3: a closed phone command that names this package
            found = phone_command(argv_of(op))
            if found is None:
                return False
            want = {("package", found["package"])} if found["package"] else set()
            want |= {("url", found["uri"])} if found["uri"] else set()
            return bool(want) and {(k, v) for k, v in pairs if k != "argv"} == want \
                and found["package"] in (None, value) \
                and (found["uri"] is None or _uri_authority(found["uri"]) == value)
        return all(k == "package" and v == value for k, v in pairs)
    return all(v == value for _, v in pairs)          # mcp_server, application


def own_files(db) -> tuple:
    """The individual's own files: its database, its checkpoints folder and its `<stem>.nervous` folder (none for an
    in-memory individual)."""
    path = store.database_path(db)
    if path is None:
        return ()
    path = Path(path).resolve()
    return (str(path), str(path.parent / f"{path.stem}.checkpoints"), str(path.parent / f"{path.stem}.nervous"))


def home_protected() -> tuple:
    """vocab.PROTECTED_HOME_DIRS (ruling R-17) and vocab.MAC_PROTECTED_HOME_DIRS under this user's home ($HOME and the
    account's own home, when they differ), and the code this machine runs (code_protected), each a real path:
    symlinks resolved."""
    homes = {os.path.expanduser("~"), pwd.getpwuid(os.getuid()).pw_dir}
    dirs = vocab.PROTECTED_HOME_DIRS + vocab.MAC_PROTECTED_HOME_DIRS
    return tuple(sorted({os.path.realpath(os.path.join(h, d)) for h in homes for d in dirs} | set(code_protected())))


def code_protected() -> tuple:
    """Day 1 package 5 (security review T-2): the folders that hold the code NeuroSciFi runs: its own package folder
    and the Python environment it runs in (sys.prefix), each a real path. A grant holding or inside one could change
    what runs next."""
    package = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    return tuple(sorted({package, os.path.realpath(sys.prefix)}))


def protected(db) -> tuple:
    """What no folder grant may hold or lie inside: the individual's own files (its database, its checkpoints and its
    `<stem>.nervous` folder; none for an in-memory individual) and the folders of home_protected (R-17)."""
    return own_files(db) + home_protected()


def touches_protected(grant: Grant, op, roots) -> bool:
    """Whether a path target of `op`, resolved as `matches` resolves it under `grant` (a path_prefix grant's folder or
    a command family's cwd; symlinks followed), is one of `roots`, lies inside one or holds one. Defence in depth
    (lane S2b): grants.grant refuses such a folder, and this keeps a stale or hand-edited grant row from reaching one
    (`roots`: protected(db) at home, mesh.store.protected on a device)."""
    base = _detail(grant).get("cwd") if grant.scope_kind == "command_family" else \
        grant.scope_value if grant.scope_kind == "path_prefix" else None
    if not roots or not isinstance(base, str):
        return False
    for kind, value in targets_of(op) or ():
        if kind == "path" and isinstance(value, str):
            real = _real(os.path.join(base, value))
            if any(_under(real, root) or _under(root, real) for root in roots):
                return True
    return False


_PHONE_SLOTS = {slot: re.compile(source, re.S) for slot, source in vocab.PHONE_SLOTS.items()}


def _phone_slot(slot: str, word: str) -> bool:
    if slot == "<action>":
        return word in vocab.PHONE_INTENT_ACTIONS
    if slot == "<namespace>":
        return word in vocab.PHONE_SETTINGS_NAMESPACES
    if slot in _PHONE_SLOTS:
        return bool(_PHONE_SLOTS[slot].fullmatch(word))
    return word == slot                               # a literal word of the shape


def phone_command(argv) -> dict | None:
    """X3: {"name", "risk", "package", "uri"} when `argv` has a shape of vocab.PHONE_COMMANDS (the mobile cli level's
    closed set, read from the one table), else None."""
    argv = _argv(argv)
    if not argv:
        return None
    for name, (risk, shapes) in vocab.PHONE_COMMANDS.items():
        for shape in shapes:
            head = shape[:-1] if shape[-1] == "<bindings>" else shape
            rest = argv[len(head):]
            if len(argv) < len(head) or not all(_phone_slot(slot, w) for slot, w in zip(head, argv)):
                continue
            if shape[-1] == "<bindings>":
                pairs = len(rest) // 2
                if len(rest) % 2 or not 1 <= pairs <= vocab.PHONE_MAX_BINDINGS or any(
                        rest[2 * i] != "--bind" or not _phone_slot("<binding>", rest[2 * i + 1])
                        for i in range(pairs)):
                    continue
            elif rest:
                continue
            slots = dict(zip(head, argv))
            return {"name": name, "risk": risk, "package": slots.get("<package>"), "uri": slots.get("<uri>")}
    return None


def _uri_authority(uri) -> str | None:
    """The authority of a content URI (content://AUTHORITY/...), or None."""
    if not isinstance(uri, str) or not uri.startswith("content://"):
        return None
    return uri[len("content://"):].split("/", 1)[0] or None


# ---- risk ------------------------------------------------------------------------------------------------------------

# The operation kinds each `how` becomes (section 8.3's grounding, and the cli and api levels' kinds): an operation
# whose kind is not one of its `how`'s is refused with `how_not_in_verb`, so `remove` stays under `organize` (A1).
HOW_KINDS = MappingProxyType({
    "activate": ("click", "do_action", "pointer_click", "touch_tap"),
    "enter_text": ("fill", "set_text", "type_text"),
    "choose": ("select_option", "click", "pointer_click", "touch_tap"),
    "toggle": ("check", "uncheck", "click", "pointer_click", "touch_tap", "write_file"),     # O-9: a mode (cli)
    "press_key": ("press", "key_press"),
    "go_to": ("navigate",),
    "read": ("read", "read_file", "list_dir", "http_get", "mcp_list", "locate", "focus", "scroll", "pointer_move",
             "touch_swipe"),
    "run": ("run",),
    "call": ("mcp_list", "mcp_call", "http_get", "http_post", "http_put", "http_patch", "http_delete"),
    "write": ("write_file",),
    "move": ("move_path",),
    "remove": ("remove_path",),
    "make_dir": ("make_dir",),
})
ACTIVATIONS = ("click", "pointer_click", "touch_tap", "do_action")


def rank(risk: str) -> int:
    return RANK[risk]


def permanence_allowed(db, env, now: float) -> bool:
    """Lane N18: whether a removal for good may be done where `env` acts: a live grant of `env`'s device and kind
    whose risk_max is `irreversible` and that covers the place (a folder grant: `env.root` inside it, and its detail
    says `trash: 0`, L7; any other grant: the same scope as the environment's own grant). A task whose objective asks
    for permanence (intent.asks_permanence) where this is False is refused before any act, never done weaker."""
    every = load(db, environment=getattr(env, "kind", None), device=getattr(env, "device", None))
    own = next((g for g in every if g.id == getattr(env, "grant_id", None)), None)
    for g in every:
        if not g.live(now) or g.risk_max not in RANK or rank(g.risk_max) < rank("irreversible"):
            continue
        if g.scope_kind == "path_prefix":
            if _detail(g).get("trash") == 0 and path_within(getattr(env, "root", None), g.scope_value):
                return True
        elif own is not None and (g.scope_kind, g.scope_value) == (own.scope_kind, own.scope_value):
            return True
    return False


def _higher(a: str, b: str) -> str:
    return a if RANK[a] >= RANK[b] else b


def _loopback_targets(op, grant) -> bool:
    """Whether every url target of `op` is a loopback host and `grant` is a loopback grant."""
    if not _loopback(grant):
        return False
    hosts = [_url(v) for k, v in targets_of(op) or () if k == "url"]
    return bool(hosts) and all(h is not None and (h[1] == "localhost" or (_ip(h[1]) is not None
                                                                         and _ip(h[1]).is_loopback))
                               for h in hosts)


def _submits(args: Mapping) -> bool:
    """Whether an activation may submit or leave: a submit control, a control a form may own, or a link (one whose href
    stays in the same grant's scope was read as `reversible` before, A9). An operation that does not say (no
    `control` object, or no `in_form: false`) is read as one that may."""
    control = args.get("control")
    if not isinstance(control, Mapping):
        return True
    return control.get("type") == "submit" or control.get("in_form") is not False \
        or control.get("leaves_host") is not False and control.get("role") == "link" \
        or control.get("leaves_host") is True


def _stays_in_view(args: Mapping, grant) -> bool:
    """A9: an activation that only moves within what the grant allows: a link whose href lies in the same grant's
    scope, a tab, or a disclosure control (`summary`, or an element with `aria-expanded`), none of them owned by a
    form."""
    control = args.get("control")
    if not isinstance(control, Mapping) or control.get("in_form") is not False or control.get("type") == "submit":
        return False
    role = control.get("role")
    if role == "tab" or role == "summary" or (role != "link" and "aria_expanded" in control):
        return True
    href = control.get("href")
    return role == "link" and grant is not None and grant.scope_kind == "domain" and isinstance(href, str) and \
        domain_matches(href, grant.scope_value, loopback=_loopback(grant))


_SED_SIMPLE = re.compile(r"(?:(?:\d+(?:,\d+)?|\$)?[pd]|s(.)(?:(?!\1)[^\n])*\1(?:(?!\1)[^\n])*\1[gIip0-9]*)")


def _short(args: list, letters: str) -> bool:
    """Whether a cluster of short options (`-ni`, `-uo`) holds one of `letters`."""
    return any(a.startswith("-") and not a.startswith("--") and any(c in a[1:] for c in letters) for a in args)


def _writes(exe: str, args: list) -> str | None:
    """None when a command of the families `inspect` and `text` only reads; else the risk it carries (the writing
    flags of section 6.3, read cautiously: a flag in a cluster counts, and a program that cannot be read counts).
    This only raises a label; the control for `run` is the sandbox (AMENDMENTS D1)."""
    if exe == "find":
        if any(a in ("-exec", "-execdir", "-ok", "-okdir") for a in args):
            return "irreversible"
        return "persistent" if any(a in ("-delete", "-fls") or a.startswith("-fprint") for a in args) else None
    if exe == "sort":
        # Day 1 (ACT-02): --compress-program (or an abbreviation down to --com) runs any program, as find -exec does
        if any(len(n := a.split("=", 1)[0]) > 4 and "--compress-program".startswith(n) for a in args):
            return "irreversible"
        return "persistent" if _short(args, "o") or any(a.startswith("--output") for a in args) else None
    if exe == "sed":
        if _short(args, "if") or any(a.startswith(("--in-place", "--file")) for a in args):
            return "persistent"
        scripts = [args[i + 1] for i, a in enumerate(args[:-1])
                   if a == "--expression" or (a.startswith("-") and not a.startswith("--") and a.endswith("e"))]
        scripts += [a.split("=", 1)[1] for a in args if a.startswith("--expression=")]
        if not scripts:
            at = _first_operand(args)
            scripts = [args[at]] if at is not None else []
        return None if all(_SED_SIMPLE.fullmatch(s) for s in scripts) else "persistent"
    if exe == "awk":
        if _short(args, "fi") or any(a.startswith(("--file", "--include", "--load")) for a in args):
            return "persistent"
        program = " ".join(args)
        return "persistent" if any(m in program for m in (">", "|", "system", "fflush")) else None
    if exe == "date":
        return "persistent" if _short(args, "s") or any(a.startswith("--set") for a in args) else None
    if exe == "tree":
        return "persistent" if _short(args, "o") else None
    if exe == "uniq":
        operands = [a for a in args if not a.startswith("-")]
        return "persistent" if len(operands) >= 2 else None
    return None


def _run_risk(argv) -> str:
    argv = _argv(argv)
    family = family_of(argv[0]) if argv else None
    if family is None:                                  # O-9: a folder's own script runs as a python3 script does
        return "persistent" if argv and argv[0] in SCRIPT_SHELLS else "irreversible"
    if family in ("inspect", "text"):
        return _writes(argv[0], argv[1:]) or "observe"
    return "persistent"


def _strings(value, depth=0):
    """Every string inside a value (a mapping's values, a list's items), to 8 levels; deeper reads as a line break."""
    if depth > 8:
        yield "\n"
    elif isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for v in value.values():
            yield from _strings(v, depth + 1)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v, depth + 1)


def submitting_key(value) -> bool:
    """Whether a key or chord submits: its last key is Enter, Return or KP_Enter (Control+Enter, Meta+Enter, ...), or
    it is a bare line break."""
    return isinstance(value, str) and (value in LINE_BREAKS or value.split("+")[-1] in ENTER_KEYS)


def _types_a_line_break(op, args: Mapping) -> bool:
    """Whether a `type_text` may press Enter: any string it may type (every string of its args, the bound parameter's
    value among them, and its value reference) holds one of LINE_BREAKS."""
    typed = list(_strings(args)) + [getattr(op, "value_ref", None)]
    return any(isinstance(s, str) and any(b in s for b in LINE_BREAKS) for s in typed)


def local_only(grant) -> bool:
    """Rulings R-9 and R-11: the owner said, when granting this desktop application or phone app (package), that it
    sends nothing anywhere."""
    return grant is not None and grant.scope_kind in ("application", "android_package") \
        and _detail(grant).get("local_only") == 1


def _tool_risk(grant, args: Mapping) -> str | None:
    """X1: the risk class `grant`'s `tool_risks` states for the call's tool; None when it states none (no grant, a tool
    name that is no string, or a word that is no risk class)."""
    tools, tool = _detail(grant).get("tool_risks"), args.get("tool")
    stated = tools.get(tool) if isinstance(tools, Mapping) and isinstance(tool, str) else None
    return stated if isinstance(stated, str) and stated in RANK else None


def _activation(op, args: Mapping, env_kind, grant, risk: str) -> str:
    """The risk of an activation, a submitting key or a typed line break. Only a page on this machine (a loopback
    grant and loopback targets) reads the control facts (A9's lowering, a form's submit); they are the page's own
    words, so on any other page every one of these is at least `outward` (fail-closed on purpose: navigation goes
    through `go_to`, A4). On the desktop and on a phone it is `outward` unless the chosen grant is `local_only` (R-9,
    R-11), then `persistent`; in a files environment `persistent`."""
    if _loopback_targets(op, grant):
        if getattr(op, "kind", None) in ACTIVATIONS and _stays_in_view(args, grant):
            return "reversible"
        return _higher(risk, "persistent") if _submits(args) else risk
    if env_kind == "files" or (env_kind in ("desktop", "mobile") and local_only(grant)):
        return _higher(risk, "persistent")
    return _higher(risk, "outward")


def classify(op, env, grant: Grant | None = None) -> str:
    """The risk class of an operation in an environment under one grant (section 6.3 with A4 and A9): the operation
    kind's base risk, changed by the rules of its kind, raised by an entity-sourced value (A4), then raised to the
    verb's floor (`communicate`: at least `outward`). Only `grant`'s own detail is read (its `loopback` and
    `tool_risks`; A6); without a grant neither lowers anything. An operation kind or verb this version does not know
    reads as `irreversible`, and so does a service tool the grant's `tool_risks` does not name with a risk class
    (D-P5). MCP annotations and any other hint the environment supplies never lower a risk; only
    the A9 activations (a same-grant link, a tab, a disclosure control) on a loopback page read as `reversible`
    (`_activation`)."""
    kind = getattr(op, "kind", None)
    args = op.args if isinstance(getattr(op, "args", None), Mapping) else {}
    env_kind = getattr(env, "kind", None)
    risk = vocab.OP_BASE_RISK.get(kind, "irreversible")
    entering = kind in ("press", "key_press") and (submitting_key(args.get("key"))
                                                   or submitting_key(getattr(op, "value_ref", None)))
    typed_return = kind == "type_text" and _types_a_line_break(op, args)
    if kind in ACTIVATIONS or entering or typed_return:
        risk = _activation(op, args, env_kind, grant, risk)
    elif kind in ("http_post", "http_put", "http_patch", "http_delete") and _loopback_targets(op, grant):
        risk = "persistent"
    elif kind == "remove_path":
        # L7: to the trash unless the operation asks for good (`matches` admits that only under a grant whose own
        # detail says `trash: 0`); the environment's detail is never read for it
        risk = "irreversible" if args.get("permanent") is True else "persistent"
    elif kind == "run" and env_kind == "mobile":
        found = phone_command(argv_of(op))           # X3: the phone command's risk as built, else the highest
        risk = found["risk"] if found is not None else "irreversible"
    elif kind == "run":
        risk = _run_risk(argv_of(op))
    elif kind == "mcp_call":
        # X1 with the owner's decision D-P5 (2026-12-14, option A): the owner's word on the tool (`tool_risks`) is its
        # risk; a tool the grant does not describe, or describes by a word that is no risk class, is `irreversible`,
        # whatever its name or what the server says of it (only the owner's `observe` makes a tool a read)
        risk = _tool_risk(grant, args) or "irreversible"
    if getattr(op, "value_source", None) == "entity" and kind == "http_get":
        risk = _higher(risk, "reversible")     # L2: a GET of a URL an entity chose (on the granted host: `matches`)
    elif getattr(op, "value_source", None) == "entity":
        stays = env_kind in ("files", "terminal") or _loopback_targets(op, grant)
        risk = _higher(risk, "persistent" if stays else "outward")
    floor = vocab.VERB_RISK_FLOOR.get(getattr(op, "verb", None), "irreversible")
    return _higher(risk, floor)


# ---- the decision ----------------------------------------------------------------------------------------------------

def _secret_refs(value, depth=0) -> set:
    if depth > 8:
        return {"\x00"}                     # too deep to read: an unknown name
    if isinstance(value, str):
        return {value[7:]} if value.startswith("secret:") else set()
    if isinstance(value, Mapping):
        return set().union(*(_secret_refs(v, depth + 1) for v in value.values())) if value else set()
    if isinstance(value, (list, tuple)):
        return set().union(*(_secret_refs(v, depth + 1) for v in value)) if value else set()
    return set()


def secrets_named(op, task: TaskContext | None = None) -> set:
    """The secret names an operation uses: `secret:<name>` strings anywhere in its args, its value when
    `value_source` is `secret`, and the bound value of its parameter when `value_source` is `param` and the task's
    `params` for its intention map names to values."""
    names = _secret_refs(getattr(op, "args", None))
    source, ref = getattr(op, "value_source", None), getattr(op, "value_ref", None)
    if source == "secret":
        names.add(ref if isinstance(ref, str) else "\x00")
    if source == "param" and task is not None and isinstance(task.params, Mapping):
        bound = task.params.get(getattr(op, "intention", None))
        if isinstance(bound, Mapping):
            names |= _secret_refs(bound.get(ref))
    return names


def _number(mapping, key, default):
    value = mapping.get(key, default) if isinstance(mapping, Mapping) else default
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return math.inf if key in ("steps", "seconds", "tokens") else default   # unreadable usage: spent
    return value


def _needs_sandbox(op, env_kind=None) -> bool:
    """A command or an MCP server runs in the sandbox; a phone command runs on the phone through adb (X3), not here."""
    if getattr(op, "level", None) == "cli":
        return env_kind != "mobile"
    return getattr(op, "kind", None) in ("mcp_list", "mcp_call")


def _cancelled(db, task) -> bool:
    if task.cancel_requested:
        return True
    if not record.present(db, "web_tasks"):
        return False
    row = db.execute("SELECT cancel_requested FROM web_tasks WHERE id=?", (task.task_id,)).fetchone()
    return bool(row and row[0])


def key_chord(value) -> bool:
    """A4: a `KEYS` name, or a `+` chord of at most three distinct names whose all but last are modifiers."""
    if not isinstance(value, str):
        return False
    parts = value.split("+")
    return 1 <= len(parts) <= 3 and len(set(parts)) == len(parts) and all(p in vocab.KEYS for p in parts) and \
        all(p in MODIFIERS for p in parts[:-1])


def _root_url(value) -> bool:
    parsed = _url(value)
    return parsed is not None and urlsplit(value).path in ("", "/") and not urlsplit(value).query \
        and not urlsplit(value).fragment


def _value_fits(task: TaskContext, op, env, ceiling: str) -> Callable | None:
    """A4 for one operation: None when its value can never be used, else a test of each grant (the `text` rule (a)
    depends on the grant's `loopback`)."""
    source, ref, how = getattr(op, "value_source", None), getattr(op, "value_ref", None), getattr(op, "how", None)
    if source not in vocab.VALUE_SOURCES:
        return None
    if (how == "press_key") != (source == "key"):
        return None
    if how == "go_to":
        # A target comes from a parameter, an entity of the current percept, or a granted host's root URL; never
        # from text the model composed.
        if source == "none" and not all(k == "url" and _root_url(v) for k, v in targets_of(op) or [("", "")]):
            return None
        if source not in ("none", "param", "entity"):
            return None
    if source == "derived":
        # N18: a path computed by code from the target's own name (derived.py), only where a file or folder of a files
        # place moves to: never a command, a call, a message or a web value
        files_cli = getattr(op, "level", None) == "cli" and getattr(env, "kind", None) == "files"
        ok = derived.parse(ref) is not None and getattr(op, "kind", None) == "move_path" and files_cli and \
            getattr(op, "verb", None) == "organize"
        # R-19 (lane N22): or the content of ONE file write, computed by code from a source file of the same place
        # (derived.produce); only a write the plan's verb allows (A1: create, edit, transform), its content present
        # and within derived.MAX_OUTPUT bytes. The target's scope is the grant's, as for any write.
        content = getattr(op, "args", {}).get("content") if isinstance(getattr(op, "args", None), Mapping) else None
        ok = ok or (derived.parse_content(ref) is not None and getattr(op, "kind", None) == "write_file"
                    and files_cli and how == "write" and isinstance(content, str)
                    and len(content.encode("utf-8")) <= derived.MAX_OUTPUT)
        return (lambda g: True) if ok else None
    if source == "none":
        return (lambda g: True) if ref is None else None
    if source == "param":
        params = task.params.get(op.intention, ()) if isinstance(task.params, Mapping) else ()
        return (lambda g: True) if isinstance(ref, str) and ref in params else None
    if source == "entity":
        flagged = task.entities.get(ref, True) if isinstance(task.entities, Mapping) and isinstance(ref, str) \
            else True
        return (lambda g: True) if flagged is False else None
    if source == "key":
        return (lambda g: True) if key_chord(ref) else None
    if source == "secret":
        return (lambda g: True) if isinstance(ref, str) else None
    if not isinstance(ref, str) or len(ref) > 2000:                      # text
        return None
    env_kind = getattr(env, "kind", None)
    if env_kind in ("files", "terminal") or (op.verb == "communicate" and RANK[ceiling] >= RANK["outward"]):
        return lambda g: True
    if getattr(op, "kind", None) == "run" and env_kind == "mobile":
        # X3: a phone command's words are a closed command bound to the grant's package (`matches`); that is the
        # control, as the sandbox is for a terminal's `run`
        return lambda g: True
    if getattr(op, "kind", None) == "mcp_call":
        # A4: a call's arguments are model-composed by nature; the control is the tool's risk under the chosen grant
        # (classify: tool_risks, else `irreversible`, D-P5) and the outward budget (X1)
        return lambda g: True
    if env_kind in ("web", "service"):
        return _loopback
    return None


def _least(grants):
    """A6: the grant with the lowest `risk_max`, then `network` 0, then `live_session` 0, then the lowest id."""
    return min(grants, key=lambda g: (RANK[g.risk_max], g.network, g.live_session, g.id))


def decide(db, task: TaskContext, op, env, now: float, *,
           level_reason: Callable | None = None, sandbox_reason: Callable | None = None,
           secret_names=None) -> Decision:
    """Allow or refuse one operation (SPEC 6.2 with AMENDMENTS A1-A8): the reasons in the order of vocab.REFUSALS,
    the first that holds returned; each grant-dependent reason filters G (the live grants for the environment's
    device and kind) and refuses when G is empty (A6). Allowed: the one grant chosen by `_least`, and `record.charge`
    counts it alone (`operations` 1, `outward` 1 at risk `outward` and for a service call above it under a
    grant with network, `tasks` 1 at the task's first allowed operation)
    in the same transaction (the caller's, or one of its own). `level_reason(op, env)` and `sandbox_reason()` are the
    provider's and the sandbox's availability (a reason, or None when available; absent: refused);
    `secret_names` the names secrets.json holds (read from the file when None). Never raises on what the model or an
    environment supplied: an unreadable operation is refused. The Decision's risk is the chosen grant's
    classification when allowed, else the classification without a grant."""
    blind = classify(op, env)

    def refuse(reason, unstated=False):
        return Decision(False, reason, None, blind, unstated)

    def outward(g, risk) -> bool:
        # X1: an `outward` operation counts against the grant's outward budget, and so does a service call at a higher
        # risk under a grant with network (D-P5 made an undescribed tool there `irreversible`; it was `outward`)
        return risk == "outward" or (getattr(op, "kind", None) == "mcp_call" and g.network
                                     and RANK[risk] >= RANK["outward"])

    with record.transaction(db):
        loaded = config.load(db)
        cfg = loaded.config
        if cfg.halted:
            return refuse("halted")
        if loaded.problem is not None:
            return refuse("settings_unreadable")
        if _cancelled(db, task):
            return refuse("cancelled")
        kind, device = getattr(env, "kind", None), getattr(env, "device", None)
        unrevoked = load(db, environment=kind) if kind in vocab.ENVIRONMENT_KINDS else []
        own = [g for g in unrevoked if g.device == device]
        pool = own if device == "home" else unrevoked
        if not pool:
            return refuse("no_grant")
        if not any(g.live(now) for g in pool):
            return refuse("grant_expired")
        grants = [g for g in own if g.live(now)]
        if not grants:
            return refuse("device_not_granted")
        if device != "home" and (record.device(db, device) or {}).get("state") != "enrolled":
            return refuse("device_not_granted")         # pending, revoked or gone: its grants act nowhere
        grants = [g for g in grants if (task.family is None or task.owner_device) and task.origin in cfg.origins
                  and task.origin in g.origins]
        if not grants:
            return refuse("origin_not_granted")
        grants = [g for g in grants if matches(g, op, env)]
        if grants and device == "home":
            # lane S2b: the scope check is where a target meets the protected folders (the individual's own files,
            # R-17's home folders), so the refusal is out_of_scope at its own place in the order; a device checks
            # its own disk (mesh/embody.py)
            roots = protected(db)
            grants = [g for g in grants if not touches_protected(g, op, roots)]
        if any(k == "url" and console_address(db, v) for k, v in targets_of(op) or ()):
            return refuse("out_of_scope")              # Day 1 package 5: the console, whatever a grant allows
        if not grants:
            return refuse("out_of_scope")
        intention, verb = getattr(op, "intention", None), getattr(op, "verb", None)
        intentions = task.intentions if isinstance(task.intentions, Mapping) else {}
        if not isinstance(intention, int) or isinstance(intention, bool) or verb not in vocab.VERBS \
                or intentions.get(intention) != verb:
            return refuse("verb_not_in_plan")
        how = getattr(op, "how", None)
        if how not in vocab.VERB_HOWS[verb] or op.kind not in HOW_KINDS.get(how, ()):
            return refuse("how_not_in_verb")
        ceiling = task.ceiling if task.ceiling in RANK else "observe"
        fits = _value_fits(task, op, env, ceiling)
        grants = [g for g in grants if fits is not None and fits(g)]
        if not grants:
            return refuse("value_not_in_plan")
        risks = {g.id: classify(op, env, g) for g in grants}
        args = op.args if isinstance(getattr(op, "args", None), Mapping) else {}
        unstated = op.kind == "mcp_call" and not any(_tool_risk(g, args) for g in grants)
        grants = [g for g in grants if RANK[risks[g.id]] <= RANK[vocab.VERB_RISK_CEILING[verb]]]
        if not grants:
            return refuse("risk_above_verb", unstated)
        # decision O-9: the plain removal of the one record the request names whole, where the grant allows changes
        final = RANK[ceiling] >= RANK["persistent"] and removal_fits(getattr(task, "removal", None), op)
        grants = [g for g in grants if RANK[risks[g.id]] <= (RANK["irreversible"] if final else RANK[ceiling])]
        if not grants:
            return refuse("risk_above_objective", unstated)
        grants = [g for g in grants if RANK[risks[g.id]] <= (RANK["irreversible"] if final and RANK[g.risk_max]
                                                             >= RANK["persistent"] else RANK[g.risk_max])]
        if not grants:
            return refuse("risk_above_grant", unstated)
        if getattr(op, "needs_network", True) is not False and _needs_sandbox(op, kind):
            grants = [g for g in grants if g.network]
            if not grants:
                return refuse("network_not_granted")
        if getattr(op, "level", None) == "input" and kind == "desktop":
            grants = [g for g in grants if g.live_session]
            if not grants:
                return refuse("live_session_not_granted")
        budget, used = task.budget, task.usage
        if _number(used, "steps", 0) >= _number(budget, "max_steps", cfg.max_steps) \
                or _number(used, "seconds", 0) >= _number(budget, "max_seconds", cfg.max_seconds) \
                or _number(used, "tokens", 0) >= _number(budget, "max_tokens", cfg.max_tokens):
            return refuse("budget_task")
        # v1 N1: the reserve check: a change (no grant's risk for it is `observe`) is not started when it would leave
        # the final read-back no step or no time
        if min(RANK[risks[g.id]] for g in grants) > RANK["observe"] and (
                _number(used, "steps", 0) + _number(task.reserve, "steps", 0)
                >= _number(budget, "max_steps", cfg.max_steps)
                or _number(used, "seconds", 0) + _number(task.reserve, "seconds", 0)
                >= _number(budget, "max_seconds", cfg.max_seconds)):
            return refuse("budget_task")
        day = record.day_of(now)
        first = _number(used, "operations", 0) == 0
        if first and record.tasks_on(db, day) >= cfg.daily_tasks:
            return refuse("budget_day")
        room = []
        for g in grants:
            spent = record.usage(db, g.id, day)
            if spent["operations"] >= g.budget["operations_per_day"] \
                    or (outward(g, risks[g.id]) and spent["outward"] >= g.budget["outward_per_day"]) \
                    or (first and spent["tasks"] >= g.budget["tasks_per_day"]):
                continue
            room.append(g)
        if not room:
            return refuse("budget_day")
        if level_reason is None or level_reason(op, env) is not None:
            return refuse("level_unavailable")
        if _needs_sandbox(op, kind) and (sandbox_reason is None or sandbox_reason() is not None):
            return refuse("sandbox_unavailable")
        used_names = secrets_named(op, task)
        known = record.secret_names(db) if secret_names is None else frozenset(secret_names)
        if used_names - known:
            return refuse("secret_unknown")
        room = [g for g in room if used_names <= set(g.secrets)]
        if not room:
            return refuse("secret_not_granted")
        chosen = _least(room)
        risk = risks[chosen.id]
        record.charge(db, chosen.id, day, tasks=int(first), operations=1, outward=int(outward(chosen, risk)))
        return Decision(True, None, chosen.id, risk)


__all__ = ["removal_fits", "RANK", "FORBIDDEN_ROOTS", "TARGET_KINDS", "SCOPE_OPERATIONS", "SCOPE_TARGETS", "HOW_KINDS",
           "OperationLike", "EnvironmentLike", "Grant", "TaskContext", "Decision", "load", "any_grant",
           "normalize_path", "normalize_domain", "path_within", "domain_matches", "command_matches", "family_of",
           "targets_of", "argv_of", "matches", "permanence_allowed", "rank", "classify", "secrets_named", "key_chord",
           "own_files", "home_protected", "protected", "touches_protected",
           "decide",
           "phone_command", "local_only"]
