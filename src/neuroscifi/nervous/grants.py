"""The owner-only writer of grants (NERVOUS SPEC 6.4, with AMENDMENTS A7): `grant`, `revoke`, `revoke_all`, and the
owner's secrets file (`set_secret`).

Only the owner's surfaces call this module: `nsf nervous grant|revoke|stop|secret` (nervous/cli.py) and, from a later
wave, `nsf setup` (setup_cli.py). Nothing else in nervous/ imports it (tests/nervous/test_nervous_boundaries.py), no
model tool names it, and the console, Pocket, voice and MCP have no route to it. Every grant is stored as the scope
rules of nervous/authority.py read it back: the scope through `authority.normalize_path` or
`authority.normalize_domain`, a command family's working folder as a granted folder, and its detail closed per scope
kind (DETAIL_KEYS). A grant is never written for `/`, the home folder or a folder holding it, anything under
authority.FORBIDDEN_ROOTS, or a folder holding the individual's own files (its database, its checkpoints, its
`<stem>.nervous` folder) or inside them, or one holding or inside a folder of vocab.PROTECTED_HOME_DIRS under the
user's home (ruling R-17: ~/.config/neuroscifi, ~/.local/share/neuroscifi, ~/.cache/neuroscifi, ~/.config/systemd,
~/.config/autostart, ~/.ssh, ~/.gnupg; symlinks resolved).

Every grant carries `detail.secrets` (A7: the secret names an operation under it may use; none by default). The
secrets' values live in `<stem>.nervous/secrets.json` (record.secrets_path), written here only: mode 0600 in a 0700
folder, by an atomic replace, the value never echoed, never in a row, a log or an exception's text.

Each function joins the caller's write transaction or opens one of its own, and bumps the state version (a grant is a
change of what the individual may do).
"""

from __future__ import annotations

from urllib.parse import urlsplit

import json
import os
import re
import secrets as _random
import stat
from pathlib import Path

from ..instance import store
from ..instance.errors import Conflict, NotFound, ValidationError
from ..instance.schema import NERVOUS_GRANT_BUDGET
from . import authority, record, vocab

DEFAULT_BUDGET = {"tasks_per_day": 50, "operations_per_day": 1000, "outward_per_day": 0}
SECRETS_MAX = 32
DETAIL_MAX = 4096                   # bytes, as the schema's CHECK on nervous_grants.detail
# The detail keys each scope kind may carry (A7: `secrets` on every kind).
DETAIL_KEYS = {"domain": ("secrets", "loopback"), "http_host": ("secrets", "loopback"),
               "command_family": ("secrets", "cwd"), "path_prefix": ("secrets", "trash", "run"),
               "mcp_server": ("secrets", "tool_risks", "command"),
               "application": ("secrets", "local_only", "cua", "cua_secret"),     # a Cua computer (loopback only)
               "android_package": ("secrets", "local_only")}   # R-11
APPLICATION = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._+-]{0,79}")             # SPEC 6.1: exact, 1-80
TOOL = re.compile(r"[A-Za-z0-9_.-]{1,64}")
SPEC_KEYS = ("device", "environment", "scope_kind", "scope_value", "risk_max", "origins", "network", "live_session",
             "budget", "secrets", "loopback", "cwd", "tool_risks", "command", "local_only", "trash", "expires_at",
             "note", "cua", "cua_secret", "run")
CUA_URL_MAX = 200


# The protected folders (ruling R-17) live in authority.py since lane S2b, which decide() reads per target; the names
# here stay for grants' own checks and its callers.
_own_files = authority.own_files
home_protected = authority.home_protected
protected = authority.protected


def _folder(db, value, elsewhere: bool) -> str:
    """A folder of a grant as stored (authority.normalize_path), refused with the plain reason when it holds or lies
    inside a folder of home_protected (on this machine; a folder on a device is checked by that device)."""
    real = authority.normalize_path(value, protected=_own_files(db), elsewhere=elsewhere)
    if elsewhere:
        return real
    for root in home_protected():
        if real == root or real.startswith(root.rstrip("/") + "/") or root.startswith(real.rstrip("/") + "/"):
            raise ValidationError(f"{real} holds or lies inside {root}: NeuroSciFi's own program, settings and data, "
                                  "your session's start-up settings and your keys are never granted")
    return authority.normalize_path(real, protected=protected(db))


def _flag(value, what) -> int:
    if value in (None, False, 0):
        return 0
    if value in (True, 1):
        return 1
    raise ValidationError(f"{what} is on or off")


def _names(value) -> list:
    names = [] if value is None else value
    if not isinstance(names, (list, tuple)) or len(names) > SECRETS_MAX:
        raise ValidationError(f"a grant names at most {SECRETS_MAX} secrets")
    if not all(isinstance(n, str) and authority.SECRET_NAME.fullmatch(n) for n in names):
        raise ValidationError("a secret's name is 1 to 64 letters, digits or underscores")
    return sorted(set(names))


def _budget(value) -> dict:
    budget = dict(DEFAULT_BUDGET)
    if value is not None:
        if not isinstance(value, dict) or set(value) - set(DEFAULT_BUDGET):
            raise ValidationError(f"a budget names only {', '.join(DEFAULT_BUDGET)}")
        budget.update(value)
    for key, most in NERVOUS_GRANT_BUDGET.items():
        n = budget[key]
        if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= most:
            raise ValidationError(f"{key} is a whole number from 0 to {most}")
    return budget


def _scope(db, environment, scope_kind, value, spec, detail):
    """The scope value as stored, filling `detail` with what the scope kind needs. A folder of a grant that names an
    enrolled device is on that device: it is checked as written, not looked up here (authority.normalize_path)."""
    elsewhere = (spec.get("device") or "home") != "home"
    loopback = _flag(spec.get("loopback"), "loopback")
    if loopback and scope_kind not in ("domain", "http_host"):
        raise ValidationError("--loopback is for a web or http grant")
    local_only = _flag(spec.get("local_only"), "local only")
    if local_only and scope_kind not in ("application", "android_package"):
        raise ValidationError("--local-only is for a desktop application or a phone app grant")
    trash = spec.get("trash")
    if trash is not None:
        if scope_kind != "path_prefix":
            raise ValidationError("--delete-for-good (trash 0) is for a folder grant")
        if trash not in (0, 1) or isinstance(trash, bool):
            raise ValidationError("trash is 1 (removals go to the trash) or 0 (removals are for good)")
        if trash == 0:
            detail["trash"] = 0
    run = spec.get("run")             # decision O-9: a folder where changes are allowed may also run what is asked
    if run is not None:
        if scope_kind != "path_prefix":
            raise ValidationError("--run is for a folder grant")
        if run not in (0, 1) or isinstance(run, bool):
            raise ValidationError("run is 1 (a script or command the request names may run there) or 0")
        if run == 1 and spec.get("risk_max") not in ("persistent", "irreversible"):
            raise ValidationError("running a script there needs changes allowed (--up-to persistent)")
        if run == 1:
            detail["run"] = 1
    if scope_kind == "path_prefix":
        return _folder(db, value, elsewhere)
    if scope_kind in ("domain", "http_host"):
        if loopback:
            detail["loopback"] = 1
        return authority.normalize_domain(value, loopback=bool(loopback))
    if scope_kind == "command_family":
        if value not in vocab.COMMAND_FAMILIES:
            raise ValidationError(f"a command family is one of {', '.join(vocab.COMMAND_FAMILIES)}")
        if spec.get("cwd") is None:
            raise ValidationError("a terminal grant names the folder its commands run in (--cwd)")
        detail["cwd"] = _folder(db, spec["cwd"], elsewhere)
        return value
    if scope_kind == "mcp_server":
        if not isinstance(value, str) or not authority.MCP_SERVER.fullmatch(value):
            raise ValidationError("a server name is 1 to 32 lowercase letters, digits, - or _")
        risks = spec.get("tool_risks") or {}
        if not isinstance(risks, dict) or len(risks) > 64 or not all(
                isinstance(t, str) and TOOL.fullmatch(t) and r in vocab.RISK_CLASSES for t, r in risks.items()):
            raise ValidationError("a tool's risk is TOOL=RISK, RISK one of " + ", ".join(vocab.RISK_CLASSES))
        if risks:
            detail["tool_risks"] = dict(sorted(risks.items()))
        command = spec.get("command")
        if command is not None:
            if not isinstance(command, (list, tuple)) or not 1 <= len(command) <= 64 or not all(
                    isinstance(a, str) and a and len(a) <= 1024 and "\x00" not in a for a in command):
                raise ValidationError("a server's command is 1 to 64 arguments")
            detail["command"] = list(command)
        return value
    if scope_kind == "application":
        if not isinstance(value, str) or not APPLICATION.fullmatch(value):
            raise ValidationError("an application is named by up to 80 letters, digits, spaces and . _ + -")
        if local_only:
            detail["local_only"] = 1
        _cua(spec, detail)
        return value
    if not isinstance(value, str) or not authority.ANDROID_PACKAGE.fullmatch(value):          # android_package
        raise ValidationError("a package name is up to 120 letters, digits, _ and .")
    if local_only:
        detail["local_only"] = 1
    return value


def _cua(spec, detail) -> None:
    """An application grant may name a Cua computer: `cua`, its address, a loopback URL only (http or https on
    127.0.0.1, localhost or ::1; nothing else is accepted), and `cua_secret`, the NAME of the stored secret that is
    its key (never a value)."""
    url, name = spec.get("cua"), spec.get("cua_secret")
    if name is not None and url is None:
        raise ValidationError("a Cua key names the Cua computer it is for (--cua)")
    if url is None:
        return
    if not isinstance(url, str) or not 0 < len(url) <= CUA_URL_MAX or any(c.isspace() or ord(c) < 32 for c in url):
        raise ValidationError(f"a Cua computer's address is a URL of at most {CUA_URL_MAX} characters")
    try:
        parts = urlsplit(url)
        parts.port                                    # a port out of range raises here
    except ValueError:
        raise ValidationError("a Cua computer's address is a URL such as http://127.0.0.1:8000") from None
    if parts.scheme not in ("http", "https") or parts.username is not None or parts.password is not None \
            or (parts.hostname or "").lower() not in authority.LOOPBACK_NAMES or parts.query or parts.fragment:
        raise ValidationError("a Cua computer must be on this machine: an http address on 127.0.0.1, localhost or "
                              "::1 (no other host is accepted)")
    detail["cua"] = url
    if name is not None:
        if not isinstance(name, str) or not authority.SECRET_NAME.fullmatch(name):
            raise ValidationError("a Cua key is named by its stored secret: 1 to 64 letters, digits or underscores")
        detail["cua_secret"] = name


def grant(db, spec: dict, now: float, *, by: str) -> str:
    """Write one grant from the owner's `spec` (SPEC_KEYS: `environment`, `scope_value` and `risk_max` required;
    `device` "home", `scope_kind` the environment's first, every origin, network and live session off, DEFAULT_BUDGET,
    no secrets, no expiry by default). Returns its id. ValidationError says, in plain words, why a spec is refused."""
    if by not in vocab.GRANT_WRITERS:
        raise ValidationError("only the owner writes a grant")
    if not isinstance(spec, dict) or set(spec) - set(SPEC_KEYS):
        raise ValidationError(f"a grant is described by {', '.join(SPEC_KEYS)} only")
    record.day_of(now)
    device = spec.get("device") or "home"
    if device != "home":
        if not record.present(db, "nervous_devices"):
            raise ValidationError("no device of that name: only this machine can be granted for now")
        if not db.execute("SELECT 1 FROM nervous_devices WHERE id=? AND state='enrolled'", (device,)).fetchone():
            raise ValidationError("no enrolled device of that name")
    environment = spec.get("environment")
    if environment not in vocab.ENVIRONMENT_KINDS:
        raise ValidationError(f"a grant is for one of {', '.join(vocab.ENVIRONMENT_KINDS)}")
    scope_kind = spec.get("scope_kind") or vocab.SCOPE_KINDS[environment][0]
    if scope_kind not in vocab.SCOPE_KINDS[environment]:
        raise ValidationError(f"a {environment} grant's scope is one of {', '.join(vocab.SCOPE_KINDS[environment])}")
    risk = spec.get("risk_max")
    if risk not in vocab.RISK_CLASSES:
        raise ValidationError(f"the highest risk is one of {', '.join(vocab.RISK_CLASSES)}")
    origins = spec.get("origins")
    origins = list(vocab.GRANT_ORIGINS) if origins is None else origins
    if not isinstance(origins, (list, tuple)) or not origins or not set(origins) <= set(vocab.GRANT_ORIGINS):
        raise ValidationError(f"origins are some of {', '.join(vocab.GRANT_ORIGINS)}")
    origins = [o for o in vocab.GRANT_ORIGINS if o in origins]
    network = _flag(spec.get("network"), "network")
    if network and environment not in ("terminal", "service"):
        raise ValidationError("network is granted to terminal and service grants only")
    live_session = _flag(spec.get("live_session"), "live session")
    if live_session and environment != "desktop":
        raise ValidationError("a live session is granted to desktop grants only")
    expires_at = spec.get("expires_at")
    if expires_at is not None and (isinstance(expires_at, bool) or not isinstance(expires_at, (int, float))
                                   or not expires_at > now):
        raise ValidationError("a grant expires after it is written")
    note = spec.get("note")
    if note is not None and (not isinstance(note, str) or not 1 <= len(note) <= 200 or "\x00" in note):
        raise ValidationError("a note is 1 to 200 characters")
    detail = {"secrets": _names(spec.get("secrets"))}
    for key in ("cwd", "tool_risks", "command", "cua", "cua_secret"):
        if spec.get(key) is not None and key not in DETAIL_KEYS[scope_kind]:
            raise ValidationError(f"{key} is not part of a {scope_kind} grant")
    value = _scope(db, environment, scope_kind, spec.get("scope_value"), spec, detail)
    if len(json.dumps(detail, sort_keys=True).encode("utf-8")) > DETAIL_MAX:
        raise ValidationError(f"a grant's details (secrets, folder, tools, command) are at most {DETAIL_MAX} bytes")
    grant_id = record.new_id("grant")
    with record.transaction(db):
        db.execute("INSERT INTO nervous_grants(id, device, environment, scope_kind, scope_value, risk_max, origins, "
                   "network, live_session, budget, detail, created_at, created_by, expires_at, note) "
                   "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (grant_id, device, environment, scope_kind, value, risk, json.dumps(origins), network,
                    live_session, json.dumps(_budget(spec.get("budget")), sort_keys=True),
                    json.dumps(detail, sort_keys=True), now, by, expires_at, note))
        store.bump_state_version(db)
    return grant_id


def _profile_dropper():
    """lane N1's `sidecar.drop_profile(root, grant_id) -> bool` (AMENDMENTS D2), by a literal lazy import; None while
    that module is not in the tree (before the W1 merge no code makes a browser profile, so there is none to drop)."""
    try:
        from .sidecar import drop_profile
    except ModuleNotFoundError as error:
        if error.name != f"{__package__}.sidecar":
            raise
        return None
    return drop_profile


def _drop_profiles(db, ids, drop_profile) -> None:
    """Remove each revoked grant's browser profile under `<stem>.nervous/` (D2)."""
    drop = drop_profile if drop_profile is not None else _profile_dropper()
    secrets_file = record.secrets_path(db)
    if drop is None or secrets_file is None:
        return
    for grant_id in ids:
        drop(secrets_file.parent, grant_id)


def live_folders(db, now: float) -> list[dict]:
    """The folder grants of this machine in force at `now` (not revoked, not expired), oldest first: id, folder,
    risk_max, expires_at, created_by, run (decision O-9) (Day 1 package 5: the console's Allowed places page reads them through
    setup_cli). Reads only."""
    if not record.present(db, "nervous_grants"):
        return []
    rows = db.execute("SELECT id, scope_value, risk_max, expires_at, created_by, detail FROM nervous_grants WHERE "
                      "environment='files' AND device='home' AND revoked_at IS NULL AND (expires_at IS NULL OR "
                      "expires_at > ?) ORDER BY created_at, scope_value, id", (now,)).fetchall()
    return [{"id": r[0], "folder": r[1], "risk_max": r[2], "expires_at": r[3], "created_by": r[4],
             "run": (json.loads(r[5]) if r[5] else {}).get("run") == 1} for r in rows]


def revoke(db, grant_id: str, now: float, *, by: str, drop_profile=None) -> None:
    """Revoke one grant (written once: NotFound when there is no such grant, Conflict when it is revoked already),
    then remove its browser profile (`drop_profile(root, grant_id)`; default: sidecar.drop_profile)."""
    if by not in vocab.GRANT_REVOKERS:
        raise ValidationError("only the owner or the stop switch revokes a grant")
    record.check_id(grant_id, "grant", "that")
    record.day_of(now)
    with record.transaction(db):
        row = db.execute("SELECT revoked_at, created_at FROM nervous_grants WHERE id=?", (grant_id,)).fetchone()
        if row is None:
            raise NotFound(f"no grant {grant_id}")
        if row[0] is not None:
            raise Conflict(f"grant {grant_id} is revoked already")
        db.execute("UPDATE nervous_grants SET revoked_at=?, revoked_by=? WHERE id=? AND revoked_at IS NULL",
                   (max(now, row[1]), by, grant_id))
        store.bump_state_version(db)
    _drop_profiles(db, (grant_id,), drop_profile)


def revoke_all(db, now: float, *, by: str, drop_profile=None) -> int:
    """Revoke every grant in force and remove their browser profiles; returns how many. (0 when the file has no
    grants table.)"""
    if by not in vocab.GRANT_REVOKERS:
        raise ValidationError("only the owner or the stop switch revokes a grant")
    record.day_of(now)
    with record.transaction(db):
        if not record.present(db, "nervous_grants"):
            return 0
        ids = [r[0] for r in db.execute("SELECT id FROM nervous_grants WHERE revoked_at IS NULL ORDER BY id")]
        db.execute("UPDATE nervous_grants SET revoked_at=max(?, created_at), revoked_by=? WHERE revoked_at IS NULL",
                   (now, by))
        if ids:
            store.bump_state_version(db)
    _drop_profiles(db, ids, drop_profile)
    return len(ids)


def _held(path: Path) -> dict:
    """The secrets the file holds now ({} when there is none); ValidationError, naming no content, when it is not this
    user's private regular file of names and text values."""
    refused = ValidationError(f"{path} is not a private file of this user holding secrets; move it away first")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return {}
    except OSError:
        raise refused from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 \
                or info.st_size > 4 * 1_048_576:
            raise refused
        with os.fdopen(fd, "rb", closefd=False) as handle:
            data = json.loads(handle.read().decode("utf-8"))
    except (OSError, ValueError):
        raise refused from None
    finally:
        os.close(fd)
    if not isinstance(data, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
        raise refused
    return data


def set_secret(db, name: str, value: str) -> Path:
    """Store one secret in secrets.json (mode 0600 in a 0700 folder, replaced atomically); returns the file's path.
    The value is never echoed: no exception names it. ValidationError for a bad name or value, or an in-memory
    individual; a file that is not this user's private regular file is refused, never overwritten through a link."""
    if not isinstance(name, str) or not authority.SECRET_NAME.fullmatch(name):
        raise ValidationError("a secret's name is 1 to 64 letters, digits or underscores")
    if not isinstance(value, str) or not value or len(value.encode("utf-8", "surrogatepass")) > 65536 \
            or "\x00" in value:
        raise ValidationError("a secret's value is 1 to 65536 bytes of text, read from standard input")
    path = record.secrets_path(db)
    if path is None:
        raise ValidationError("an individual held in memory keeps no secrets")
    folder = path.parent
    try:
        folder.mkdir(mode=0o700, exist_ok=True)
    except OSError:
        raise ValidationError(f"the folder {folder} cannot be made") from None
    info = os.lstat(folder)
    if not os.path.isdir(folder) or os.path.islink(folder) or info.st_uid != os.getuid():
        raise ValidationError(f"{folder} is not a folder of this user")
    os.chmod(folder, 0o700)
    held = _held(path)
    held[name] = value
    temporary = folder / f".secrets.{_random.token_hex(8)}.tmp"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(held, handle, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return path


__all__ = ["DEFAULT_BUDGET", "DETAIL_KEYS", "SPEC_KEYS", "home_protected", "protected", "grant", "live_folders", "revoke", "revoke_all",
           "set_secret"]
