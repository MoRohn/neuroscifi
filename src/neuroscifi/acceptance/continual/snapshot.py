"""Reading what is really there, without changing it: a files place as a tree of entries, a profile's database as a
separate copy, and rows of that copy as digests. Also the one writer of the evaluator: laying out a case's files in an
empty place. Standard library and the entry format of checkers/tree.py only.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import sqlite3
import stat
import tempfile
from collections.abc import Mapping
from pathlib import Path

from .checkers.tree import canonical

TEXT_MAX = 64 * 1024
TRIES = 5


# --- a files place --------------------------------------------------------------------------------------------------

def _file(path: str, mode: int) -> dict:
    digest, head, size = hashlib.sha256(), b"", 0
    with open(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC), "rb") as handle:
        while block := handle.read(1 << 20):
            digest.update(block)
            size += len(block)
            if len(head) <= TEXT_MAX:
                head += block
    try:
        text = head.decode() if size <= TEXT_MAX else None
    except UnicodeDecodeError:
        text = None
    return {"type": "file", "mode": mode, "size": size, "sha256": digest.hexdigest(), "text": text}


def _walk(path: str, name: str, out: dict) -> None:
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return
    mode = stat.S_IMODE(info.st_mode)
    if stat.S_ISLNK(info.st_mode):
        out[name] = {"type": "link", "target": os.readlink(path)}
    elif stat.S_ISDIR(info.st_mode):
        out[name] = {"type": "dir", "mode": mode}
        try:
            inside = sorted(os.listdir(path))
            for child in inside:
                _walk(f"{path}/{child}", f"{name}/{child}", out)
        except OSError:
            out[name]["unreadable"] = True
    elif stat.S_ISREG(info.st_mode):
        try:
            out[name] = _file(path, mode)
        except OSError:
            out[name] = {"type": "file", "mode": mode, "unreadable": True}
    else:
        out[name] = {"type": "other"}


def tree(roots: Mapping[str, Path]) -> dict:
    """{path: entry} of every root, paths starting with the root's name. Links are not followed; only regular files are
    opened. A root that is not there gives no entry, so a check of it fails."""
    out: dict = {}
    for name, path in roots.items():
        _walk(str(path), name, out)
    return out


def lay_out(world: Mapping[str, dict], roots: Mapping[str, Path]) -> None:
    """Puts a case's files into places that do not exist yet or are empty, with their exact permission bits."""
    for path in roots.values():
        if path.exists() and any(path.iterdir()):
            raise FileExistsError(path)
    where = {}
    for name in sorted(world):
        root, _, rest = name.partition("/")
        where[name] = path = roots[root] / rest if rest else roots[root]
        if world[name]["type"] == "dir":
            path.mkdir(parents=not rest, exist_ok=not rest)
        else:
            path.write_bytes(world[name]["text"].encode())
    for name in sorted(world, reverse=True):
        where[name].chmod(world[name]["mode"])


# --- a profile's database -------------------------------------------------------------------------------------------

def _beside(source: Path, suffix: str) -> bool:
    return Path(f"{source}{suffix}").exists()


def _state(source: Path) -> tuple:
    found = []
    for suffix in ("", "-wal", "-journal"):
        try:
            info = os.stat(f"{source}{suffix}")
            found.append((suffix, info.st_ino, info.st_size, info.st_mtime_ns))
        except FileNotFoundError:
            pass
    return tuple(found)


def _backup(uri: str, destination: Path) -> None:
    live = sqlite3.connect(uri, uri=True, timeout=30)
    try:
        copy = sqlite3.connect(destination)
        try:
            live.backup(copy)
            copy.execute("PRAGMA journal_mode=DELETE")      # one file, that a reader adds nothing to
            if copy.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise sqlite3.DatabaseError("the copy is not whole")
        finally:
            copy.close()
    finally:
        live.close()


def database(source: Path, destination: Path) -> Path:
    """A consistent copy of a SQLite file, taken with the backup API, at a path that does not exist, outside the profile.

    The database, its write-ahead log and its journal are left byte for byte as they were, and no file appears beside
    them. (`-shm`, the shared index of running connections, is theirs and may change; it holds no data.) A plain
    read-only open would make `-wal` and `-shm` files beside a closed database, so what is there decides the way in:
      a log with its index      some connection may be open: read-only, under SQLite's own locks
      a log without its index   left by a crash: the two files are copied and the copy is opened
      a journal                 a write is under way: read-only, under SQLite's own locks
      neither                   nothing is being written: opened as immutable, and repeated if anything changed meanwhile
    """
    source, destination = Path(source).resolve(), Path(destination).absolute()
    if not source.is_file():
        raise FileNotFoundError(source)
    if destination.exists() or destination.parent.resolve().is_relative_to(source.parent):
        raise ValueError(f"not a new path outside the profile: {destination}")
    with tempfile.TemporaryDirectory(dir=destination.parent) as scratch:
        for n in range(TRIES):
            made, was, held = Path(scratch) / f"{n}.db", _state(source), False
            try:
                if _beside(source, "-wal") and not _beside(source, "-shm"):
                    left = Path(scratch) / f"left{n}.db"
                    for suffix in ("", "-wal"):
                        shutil.copyfile(f"{source}{suffix}", f"{left}{suffix}")
                    _backup(left.as_uri(), made)
                elif _beside(source, "-wal") or _beside(source, "-journal"):
                    held = True
                    _backup(f"{source.as_uri()}?mode=ro", made)
                else:
                    _backup(f"{source.as_uri()}?mode=ro&immutable=1", made)
            except (sqlite3.DatabaseError, FileNotFoundError):
                if held or _state(source) == was:
                    raise
                continue
            if held or _state(source) == was:
                os.replace(made, destination)
                return destination
    raise TimeoutError(f"{source} kept changing")


def rows(copy: Path, queries: Mapping[str, str]) -> dict:
    """{name: digest of the rows a query gives}, for a checker's `rows`. For a copy made by `database`; it cannot write."""
    db = sqlite3.connect(f"{Path(copy).resolve().as_uri()}?mode=ro", uri=True)
    try:
        return {name: canonical([[v.hex() if isinstance(v, bytes) else v for v in row] for row in db.execute(sql)])
                for name, sql in queries.items()}
    finally:
        db.close()


__all__ = ["database", "lay_out", "rows", "tree"]
