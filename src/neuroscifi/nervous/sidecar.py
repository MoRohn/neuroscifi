"""The expiring raw-capture directory `<stem>.nervous/captures/` (NERVOUS SPEC section 4.6, AMENDMENTS B5).

SQLite holds percept summaries; the raw captures (full DOM and accessibility snapshots, terminal output beyond the
summary cut, MCP and HTTP response bodies, uiautomator XML) live here, per task, and expire.

Every function takes the sidecar `root`, the folder `<db parent>/<db stem>.nervous` that `folder(db_path)` names.
- `root` and `root/captures` are mode 0700; captures of one task live in `captures/<task id>/` (0700; `_none` for a
  capture taken outside a task); each capture is `nc_<32 hex>.json.zst` (zstandard), mode 0600, written once (never
  overwritten), its modification time the capture instant.
- A capture holds `{"schema", "id", "task", "kind", "at", "truncated", "body"}`; a body larger than 8 MiB of UTF-8 is
  cut to that size and stored with `truncated: true`.
- `sweep(root, now, capture_days=..., capture_bytes=...)` removes every capture older than `capture_days`, then,
  oldest first, captures while the folder holds more than `capture_bytes`, then empty task folders. It runs at the
  start of every task and in the Sleep/background pass.
- `forget_task(root, task_id)` removes a task's capture folder (the forget path of an action task).
- Nothing here follows a symbolic link: a sidecar folder that is a link is refused (SidecarError when writing; the
  sweep and reads do nothing through it), a capture is opened with O_NOFOLLOW, the sweep looks only at regular files
  with a capture's name inside real task folders, and `forget_task`/`drop_profile` remove a link itself, never what it
  points at.
- Raw captures never leave the device and are never sent to a model.
- A checkpoint holds the captures of the tasks its database holds (v1 R-c, replacing "checkpoint archives never
  include them"). NERVOUS SPEC 4.6 stated that rule beside "raw captures never leave the device" (section 15.5: a
  mesh device keeps its own) and recorded no other reason; the archive packed the database file alone, so a lost
  folder lost every capture of an action still under review. `archive_into` copies each capture file verbatim
  (still compressed, one file at a time) into the checkpoint's snapshot (table ARCHIVED), under the archive's one
  hash. The archive stays in the individual's
  checkpoint folder on this machine; copying it elsewhere is the owner's deliberate act (RUNBOOK section 5), and it
  then carries the captures too. `replay_archived` drops from an archive's copy the captures of a task the copy no
  longer holds (a task forgotten since: forget_task's archive side), and `restore_into` writes the rest into the
  restored individual's folder, leaving out what is past `capture_days` and sweeping to `capture_bytes`.
- `profile_dir(root, grant_id)` is `root/profiles/<grant id>/` (0700), the dedicated browser profile of a web grant;
  `drop_profile` removes it when the grant is revoked.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat

import zstandard

from .vocab import ID_PREFIXES

SCHEMA = "nsf.nervous.capture/1"
MAX_BODY = 8 * 2 ** 20
DAY = 86400.0
CAPTURE_DAYS = 7                       # the settings' defaults (section 5.1)
CAPTURE_BYTES = 268435456
SUFFIX = ".json.zst"
NO_TASK = "_none"
_PREFIX = ID_PREFIXES["capture"]
_ID = re.compile(re.escape(_PREFIX) + r"[0-9a-f]{32}")
_GRANT = re.compile(re.escape(ID_PREFIXES["grant"]) + r"[0-9a-f]{32}")
_TASK = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_KIND = re.compile(r"[a-z][a-z0-9_]{0,31}")


class SidecarError(ValueError):
    """The sidecar folder cannot be used as it is (a link, or not a folder)."""


def folder(db_path) -> Path:
    """The sidecar root: `<db parent>/<db stem>.nervous`."""
    path = Path(db_path)
    return path.parent / f"{path.stem}.nervous"


def _task_name(task_id: str | None) -> str:
    if task_id is None:
        return NO_TASK
    if not isinstance(task_id, str) or not _TASK.fullmatch(task_id):
        raise ValueError("a task id is a lowercase uuid")
    return task_id


def _real_dir(path: Path) -> bool:
    """True when `path` is a folder and not a link; False when it does not exist; SidecarError otherwise."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return False
    if not stat.S_ISDIR(info.st_mode):
        raise SidecarError(f"{path} is not a folder (a link or a file)")
    return True


def _usable(*paths: Path) -> bool:
    """True when every path is a real folder; False when one is missing or not a real folder."""
    try:
        return all(_real_dir(p) for p in paths)
    except SidecarError:
        return False


def _ensure(path: Path) -> Path:
    if not _real_dir(path):
        path.mkdir(mode=0o700)
    os.chmod(path, 0o700)                          # a folder, not a link: _real_dir checked it with lstat
    return path


def new_id() -> str:
    return _PREFIX + secrets.token_hex(16)


def write(root, task_id: str | None, kind: str, body: str, now: float) -> tuple[str, bool]:
    """Stores one raw capture of a task (None: outside a task); returns (capture id, truncated)."""
    root = Path(root)
    name = _task_name(task_id)
    if not isinstance(kind, str) or not _KIND.fullmatch(kind):
        raise ValueError("a capture's kind is one lowercase word")
    if not isinstance(body, str):
        raise TypeError("a capture's body is text")
    raw = body.encode("utf-8")
    truncated = len(raw) > MAX_BODY
    if truncated:
        body = raw[:MAX_BODY].decode("utf-8", errors="ignore")
    place = _ensure(_ensure(_ensure(root) / "captures") / name)
    capture_id = new_id()
    data = json.dumps({"schema": SCHEMA, "id": capture_id, "task": task_id, "kind": kind, "at": now,
                       "truncated": truncated, "body": body},
                      sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    path = place / (capture_id + SUFFIX)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        os.fchmod(fd, 0o600)
        handle = os.fdopen(fd, "wb")
    except BaseException:
        os.close(fd)
        path.unlink(missing_ok=True)
        raise
    try:
        with handle:
            handle.write(zstandard.ZstdCompressor(level=3).compress(data))
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    os.utime(path, (now, now), follow_symlinks=False)
    return capture_id, truncated


def _task_dirs(root: Path) -> list[Path]:
    captures = root / "captures"
    if not _usable(root, captures):
        return []
    out = []
    with os.scandir(captures) as entries:
        for entry in entries:
            if (entry.name == NO_TASK or _TASK.fullmatch(entry.name)) and entry.is_dir(follow_symlinks=False):
                out.append(captures / entry.name)
    return sorted(out)


def read(root, capture_id: str) -> dict | None:
    """The capture, or None when it expired, never existed, is damaged, or is not a regular file."""
    if not isinstance(capture_id, str) or not _ID.fullmatch(capture_id):
        raise ValueError("not a capture id")
    for place in _task_dirs(Path(root)):
        try:
            fd = os.open(place / (capture_id + SUFFIX), os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except OSError:
            continue
        with os.fdopen(fd, "rb") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                return None
            packed = handle.read()
        try:
            data = json.loads(zstandard.ZstdDecompressor().decompress(packed, max_output_size=MAX_BODY * 4 + 4096))
        except (zstandard.ZstdError, ValueError):
            return None
        ok = isinstance(data, dict) and data.get("schema") == SCHEMA and data.get("id") == capture_id
        return data if ok else None
    return None


def _captures(root: Path) -> list[tuple[float, str, Path, int]]:
    out = []
    for place in _task_dirs(root):
        with os.scandir(place) as entries:
            for entry in entries:
                name = entry.name
                if not name.endswith(SUFFIX) or not _ID.fullmatch(name[:-len(SUFFIX)]):
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
                info = entry.stat(follow_symlinks=False)
                out.append((info.st_mtime, name, place / name, info.st_size))
    return sorted(out)


def sweep(root, now: float, *, capture_days: int = CAPTURE_DAYS, capture_bytes: int = CAPTURE_BYTES) -> dict:
    """Removes expired captures, then the oldest while the captures hold more than `capture_bytes`, then empty task
    folders. Returns {"expired", "over_size", "kept", "bytes"}, and "problem" when the folder is not usable (a link:
    nothing is removed through it)."""
    root = Path(root)
    counts = {"expired": 0, "over_size": 0, "kept": 0, "bytes": 0}
    try:
        if _real_dir(root):
            _real_dir(root / "captures")
    except SidecarError as error:
        return counts | {"problem": str(error)}
    kept = []
    for mtime, name, path, size in _captures(root):
        if now - mtime > capture_days * DAY:
            path.unlink(missing_ok=True)
            counts["expired"] += 1
        else:
            kept.append((mtime, name, path, size))
    total = sum(item[3] for item in kept)
    while kept and total > capture_bytes:
        _mtime, _name, path, size = kept.pop(0)
        path.unlink(missing_ok=True)
        counts["over_size"] += 1
        total -= size
    for place in _task_dirs(root):
        try:
            place.rmdir()                          # only an empty folder goes
        except OSError:
            pass
    counts["kept"], counts["bytes"] = len(kept), total
    return counts


def forget_task(root, task_id: str) -> bool:
    """Removes the capture folder of one task (a link there is removed, never followed). True when something went."""
    root = Path(root)
    place = root / "captures" / _task_name(task_id)
    if not _usable(root, root / "captures"):
        return False
    try:
        info = os.lstat(place)
    except FileNotFoundError:
        return False
    if stat.S_ISDIR(info.st_mode):
        shutil.rmtree(place)
    else:
        place.unlink()
    return True


def _profile_path(root: Path, grant_id: str) -> Path:
    if not isinstance(grant_id, str) or not _GRANT.fullmatch(grant_id):
        raise ValueError("not a grant id")
    return root / "profiles" / grant_id


def profile_dir(root, grant_id: str) -> Path:
    """The dedicated browser profile folder of a web grant, made 0700."""
    root = Path(root)
    path = _profile_path(root, grant_id)
    _ensure(root)
    _ensure(path.parent)
    return _ensure(path)


def drop_profile(root, grant_id: str) -> bool:
    """Removes a revoked grant's profile folder (a link is removed, never followed). True when something went."""
    root = Path(root)
    path = _profile_path(root, grant_id)
    if not _usable(root, path.parent):
        return False
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return False
    if stat.S_ISDIR(info.st_mode):
        shutil.rmtree(path)
    else:
        path.unlink()
    return True


# ---- checkpoint archives (v1 R-c) ------------------------------------------------------------------------------------
ARCHIVED = "checkpoint_captures"        # only ever in a checkpoint's snapshot or an archive's copy


def held(root) -> tuple[int, int]:
    """(captures, bytes) the folder holds now."""
    found = _captures(Path(root))
    return len(found), sum(item[3] for item in found)


def archive_into(snapshot, root, tasks) -> dict:
    """Copy into a checkpoint's snapshot (its connection, before it is packed) every capture of a task in `tasks` (the
    ids the snapshot holds) and every capture taken outside a task, verbatim, one file at a time (opened without
    following a link; a capture swept meanwhile is skipped). An OSError (a full disk) propagates: the checkpoint then
    publishes nothing. Returns {"captures", "capture_bytes"} of what was packed; {} when there is none."""
    snapshot.execute(f"DROP TABLE IF EXISTS {ARCHIVED}")
    found = [item for item in _captures(Path(root)) if item[2].parent.name == NO_TASK or item[2].parent.name in tasks]
    if not found:
        return {}
    snapshot.execute(f"CREATE TABLE {ARCHIVED}(id TEXT PRIMARY KEY, task TEXT NOT NULL, at REAL NOT NULL, "
                     "data BLOB NOT NULL)")
    count = size = 0
    for mtime, name, path, _ in found:
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except FileNotFoundError:
            continue
        with os.fdopen(fd, "rb") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                continue
            data = handle.read()
        snapshot.execute(f"INSERT INTO {ARCHIVED}(id,task,at,data) VALUES(?,?,?,?)",
                         (name[:-len(SUFFIX)], path.parent.name, mtime, data))
        count, size = count + 1, size + len(data)
    snapshot.commit()
    return {"captures": count, "capture_bytes": size}


def _archived_in(copy) -> bool:
    return copy.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (ARCHIVED,)).fetchone() is not None


def replay_archived(copy) -> int:
    """In a restore's or rewrite's copy, after the forgets are replayed: drop the archived captures of every task the
    copy no longer holds. Caller owns the transaction. Returns how many went."""
    if not _archived_in(copy):
        return 0
    tasks = "SELECT id FROM web_tasks" if copy.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='web_tasks'").fetchone() else "SELECT NULL WHERE 0"
    return copy.execute(f"DELETE FROM {ARCHIVED} WHERE task!=? AND task NOT IN ({tasks})", (NO_TASK,)).rowcount


def restore_into(copy, root, now: float, *, capture_days: int = CAPTURE_DAYS,
                 capture_bytes: int = CAPTURE_BYTES) -> dict:
    """Write the copy's archived captures into the restored individual's folder `root`, each with its capture instant,
    never over a file already there; one past `capture_days` is left out, and the folder is then swept to
    `capture_bytes`. {} when the archive holds no capture table (an archive written before v1)."""
    if not _archived_in(copy):
        return {}
    root = Path(root)
    written = expired = 0
    for capture_id, task, at, data in copy.execute(f"SELECT id, task, at, data FROM {ARCHIVED} ORDER BY at, id"):
        if not _ID.fullmatch(capture_id) or not (task == NO_TASK or _TASK.fullmatch(task)):
            continue
        if now - at > capture_days * DAY:
            expired += 1
            continue
        path = _ensure(_ensure(_ensure(root) / "captures") / task) / (capture_id + SUFFIX)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        except FileExistsError:
            continue
        try:
            os.fchmod(fd, 0o600)
            handle = os.fdopen(fd, "wb")
        except BaseException:
            os.close(fd)
            path.unlink(missing_ok=True)
            raise
        try:
            with handle:
                handle.write(data)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        os.utime(path, (at, at), follow_symlinks=False)
        written += 1
    swept = sweep(root, now, capture_days=capture_days, capture_bytes=capture_bytes) if written else {}
    return {"captures_restored": written - swept.get("over_size", 0), "captures_expired": expired,
            **({"captures_over_size": swept["over_size"]} if swept.get("over_size") else {})}


__all__ = ["ARCHIVED", "CAPTURE_BYTES", "CAPTURE_DAYS", "MAX_BODY", "NO_TASK", "SCHEMA", "SUFFIX", "SidecarError",
           "archive_into", "drop_profile", "folder", "forget_task", "held", "new_id", "profile_dir", "read",
           "replay_archived", "restore_into", "sweep", "write"]
