"""The single writer of every `nervous_*` table except `nervous_grants` (NERVOUS SPEC 2.1, 4.2, 4.7-4.9). Owns
`new_id`, compare-and-set moves, `prune`, `held`, `carry`, `invalidate_for_forget`.

This is the wave W1 part, as far as schema 29's tables go (`nervous_usage`, `nervous_refs`; `nervous_grants` is read
here and carried through a restore, and written only by nervous/grants.py). Later waves add the episode, step,
percept, route, skill, trial, policy, device and request writers to this module, and extend `prune`, `held`,
`carry` and `invalidate_for_forget` to their tables.

- `new_id(kind)`: an id of vocab.ID_PREFIXES, its prefix and 32 lowercase hex from `secrets.token_hex(16)`.
- `move(...)`: a compare-and-set of one column along a transition table: a row moves only from the state its writer
  expects, so two writers can never both move it; an illegal move raises before anything is written.
- `charge(db, grant_id, day, ...)`: the daily accounting of one grant (UTC day, assumption A9), joined to the caller's
  transaction (the decision's, `authority.decide`). A count never goes down (the schema refuses it).
- `invalidate_for_forget(db, now, *, tasks=())`: what a forget of research tasks does to the nervous record. With the
  tables of W1 that is: the references naming those tasks go, and every reference whose owner row is gone
  (`purge_orphans`). In W1 no table can own a reference yet (episodes, skills, policies and requests come with
  migrations 30-32), so every reference is an orphan and goes.
- `prune(db, now, cfg=None)`: usage rows older than USAGE_DAYS days, and orphan references (SPEC 4.9).
- `held(db)` and `carry(live, copy)`: a restore or rewrite carries the live file's grants and usage (and devices,
  once that table exists) into the copy verbatim (AMENDMENTS B4: the live rows replace the archive's, so a revocation
  is never undone and a spent daily budget is never refunded), and purges the copy's orphan references.
- `secrets_path(db)` and `secret_names(db)`: where `nsf nervous secret set` keeps the owner's secrets
  (`<stem>.nervous/secrets.json`, mode 0600), and the names it holds. A value is never returned here.

Functions that write open their own write transaction, or join the caller's when one is open (the caller then
commits). Times are the caller's (`now`, seconds since the epoch); nothing here reads a clock.
"""

from __future__ import annotations

import json
import math
import os
import re
import secrets
import stat
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from ..instance import store
from ..instance.errors import Conflict, NotFound, ValidationError
from . import config, vocab

PREFIXES = vocab.ID_PREFIXES
DAY = 86400.0
USAGE_DAYS = 31                 # SPEC 4.9: usage rows older than this go
GRANT_COLUMNS = ("id", "device", "environment", "scope_kind", "scope_value", "risk_max", "origins", "network",
                 "live_session", "budget", "detail", "created_at", "created_by", "expires_at", "revoked_at",
                 "revoked_by", "note")
USAGE_COLUMNS = ("day", "grant_id", "tasks", "operations", "outward")
# The tables a restore carries from the live file (AMENDMENTS B4), in insertion order (`nervous_devices`, migration 32,
# once it exists).
CARRIED = ("nervous_devices", "nervous_grants", "nervous_usage")
# The table that owns each kind of reference owner (created by migrations 30-32): a reference whose owner row is
# absent, or whose owner table does not exist yet, is an orphan.
OWNER_TABLES = {"episode": "nervous_episodes", "skill": "nervous_skills", "policy": "nervous_policies",
                "request": "nervous_requests"}
SECRETS_FILE = "secrets.json"
SECRET_NAME = re.compile(r"[A-Za-z0-9_]{1,64}")
_IDENT = re.compile(r"[a-z_][a-z0-9_]{0,63}")
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


@contextmanager
def transaction(db):
    """The caller's transaction when one is open, else a write transaction of its own."""
    if db.in_transaction:
        yield db
    else:
        with store.write(db):
            yield db


def new_id(kind: str) -> str:
    """A fresh id of `kind` (vocab.ID_PREFIXES): its prefix and 32 random lowercase hex characters."""
    if kind not in PREFIXES:
        raise ValidationError(f"no nervous id of kind {kind!r}")
    return PREFIXES[kind] + secrets.token_hex(16)


def check_id(value, kind: str, what: str | None = None) -> str:
    """`value` when it is an id of `kind`, else ValidationError."""
    prefix = PREFIXES[kind]
    if not (isinstance(value, str) and len(value) == len(prefix) + 32 and value.startswith(prefix)
            and all(c in "0123456789abcdef" for c in value[len(prefix):])):
        raise ValidationError(f"{what or kind} is not a {kind} id")
    return value


def move(db, table: str, key, column: str, old: str, new: str, moves, *, what: str, key_column: str = "id",
         extra: tuple = ("", ())) -> None:
    """Compare-and-set `table`.`column` of the row whose `key_column` is `key`, from `old` to `new`, inside the caller's
    transaction or one of its own. ValidationError when (old, new) is not in `moves` (raised before anything is
    written); NotFound when there is no such row; Conflict when it is not in `old` (another writer moved it first).
    `extra`: more `, col=?` assignments as (sql, params). Only nervous tables and plain column names are accepted."""
    if not (_IDENT.fullmatch(table) and table.startswith("nervous_") and _IDENT.fullmatch(column)
            and _IDENT.fullmatch(key_column)):
        raise ValidationError("move names a nervous table and plain columns only")
    if (old, new) not in frozenset(tuple(m[:2]) for m in moves):
        raise ValidationError(f"{what} does not move from {old} to {new}")
    sql, params = extra
    with transaction(db):
        done = db.execute(f"UPDATE {table} SET {column}=?{sql} WHERE {key_column}=? AND {column}=?",
                          (new, *params, key, old)).rowcount
        if done != 1:
            row = db.execute(f"SELECT {column} FROM {table} WHERE {key_column}=?", (key,)).fetchone()
            if row is None:
                raise NotFound(f"no {what} {key}")
            raise Conflict(f"{what} {key} is {row[0]}, not {old}")


def day_of(now: float) -> str:
    """The UTC day of `now` as YYYY-MM-DD (assumption A9)."""
    if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now) or now < 0:
        raise ValidationError("now must be a time in seconds since the epoch")
    return datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d")


def present(db, table: str) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def _count(value, what):
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 1_000_000:
        raise ValidationError(f"{what} must be a whole number from 0 to 1000000")
    return value


def charge(db, grant_id: str, day: str, *, tasks: int = 0, operations: int = 0, outward: int = 0) -> dict:
    """Add to the day's usage of a grant, inside the caller's transaction (the decision's) or one of its own; returns
    the day's usage after it. NotFound when the individual holds no such grant."""
    check_id(grant_id, "grant")
    add = (_count(tasks, "tasks"), _count(operations, "operations"), _count(outward, "outward"))
    if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise ValidationError("day must be YYYY-MM-DD")
    with transaction(db):
        if db.execute("SELECT 1 FROM nervous_grants WHERE id=?", (grant_id,)).fetchone() is None:
            raise NotFound(f"no grant {grant_id}")
        done = db.execute("UPDATE nervous_usage SET tasks=tasks+?, operations=operations+?, outward=outward+? "
                          "WHERE day=? AND grant_id=?", (*add, day, grant_id)).rowcount
        if done == 0:
            db.execute("INSERT INTO nervous_usage(day,grant_id,tasks,operations,outward) VALUES(?,?,?,?,?)",
                       (day, grant_id, *add))
        return usage(db, grant_id, day)


def usage(db, grant_id: str, day: str) -> dict:
    """{"tasks", "operations", "outward"} of a grant on a day (zeros when nothing was charged)."""
    row = db.execute("SELECT tasks, operations, outward FROM nervous_usage WHERE day=? AND grant_id=?",
                     (day, grant_id)).fetchone()
    return dict(zip(("tasks", "operations", "outward"), row or (0, 0, 0)))


def tasks_on(db, day: str) -> int:
    """The action tasks charged on a day, over every grant (settings `daily_tasks` bounds it)."""
    return db.execute("SELECT coalesce(sum(tasks), 0) FROM nervous_usage WHERE day=?", (day,)).fetchone()[0]


def purge_orphans(db) -> int:
    """Remove every reference whose owner row is gone (or whose owner table does not exist yet), inside the caller's
    transaction or one of its own; returns how many went."""
    gone = 0
    with transaction(db):
        for owner, table in OWNER_TABLES.items():
            if present(db, table):
                gone += db.execute(f"DELETE FROM nervous_refs WHERE owner_kind=? AND owner_id NOT IN "
                                   f"(SELECT id FROM {table})", (owner,)).rowcount
            else:
                gone += db.execute("DELETE FROM nervous_refs WHERE owner_kind=?", (owner,)).rowcount
    return gone


def invalidate_for_forget(db, now: float, *, tasks=()) -> dict:
    """What a forget of research tasks (`tasks`: their uuid ids) does to the nervous record, inside the forget's
    transaction or one of its own: the references naming them go, then every orphan reference. Returns the counts.
    (Migrations 30-32 add owners: their lanes invalidate the owners here first, so the cascade reaches them.)"""
    day_of(now)
    ids = list(tasks)
    if not all(isinstance(t, str) and _UUID.fullmatch(t) for t in ids):
        raise ValidationError("tasks must be research task ids")
    with transaction(db):
        named = sum(db.execute("DELETE FROM nervous_refs WHERE kind='task' AND ref=?", (t,)).rowcount for t in ids)
        orphans = purge_orphans(db)
    return {"refs": named + orphans}


def prune(db, now: float, cfg=None) -> dict:
    """Enforce SPEC 4.9 as far as schema 29's tables go: usage rows older than USAGE_DAYS days and orphan references.
    `cfg` (a config.NervousConfig; the saved one when None) bounds the tables of later waves. Writes the nervous tables
    only, and not the state version."""
    cfg = config.load(db).config if cfg is None else cfg
    if not isinstance(cfg, config.NervousConfig):
        raise ValidationError("cfg must be the nervous settings")
    oldest = day_of(now - USAGE_DAYS * DAY)
    with transaction(db):
        out = {"usage": db.execute("DELETE FROM nervous_usage WHERE day < ?", (oldest,)).rowcount,
               "refs": purge_orphans(db)}
    return out


# ---- restore ----------------------------------------------------------------------------------------------------------

def held(db):
    """What the live file holds of the nervous record that a restore carries (checkpoints._read_forgets, beside
    learning's): every row of each CARRIED table it has, as {table: {"columns": (...), "rows": [tuple, ...]}}. None
    when the file has no nervous tables."""
    if not present(db, "nervous_grants"):
        return None
    out = {}
    for table in CARRIED:
        if present(db, table):
            columns = tuple(r[1] for r in db.execute(f"PRAGMA table_info({table})"))
            out[table] = {"columns": columns,
                          "rows": [tuple(r) for r in db.execute(f"SELECT {', '.join(columns)} FROM {table} "
                                                                "ORDER BY rowid")]}
    return out


def carry(live, copy) -> dict:
    """AMENDMENTS B4: inside a restore's transaction on `copy` (checkpoints._replay; or one of its own), delete every row
    of each CARRIED table the copy has and insert the live file's rows verbatim (`live`, from held()), so a restore never
    brings back a revoked grant, a grant the live file does not hold, or a refunded budget. `live` None (no live file
    read, or one without nervous tables): the copy keeps no grant and no usage; nothing is granted until the owner
    grants again. Then the copy's orphan references go. Returns the counts."""
    if not present(copy, "nervous_grants"):
        return {}
    out = {}
    with transaction(copy):
        for table in reversed(CARRIED):                 # usage before the grants it names
            if present(copy, table):
                copy.execute(f"DELETE FROM {table}")
        for table in CARRIED:
            if not present(copy, table) or not live or table not in live:
                continue
            columns, rows = live[table]["columns"], live[table]["rows"]
            mine = {r[1] for r in copy.execute(f"PRAGMA table_info({table})")}
            if not set(columns) <= mine:
                raise ValidationError(f"the live file's {table} has columns this copy lacks")
            copy.executemany(f"INSERT INTO {table}({', '.join(columns)}) VALUES({', '.join('?' * len(columns))})",
                             rows)
            if rows:
                out[f"{table}_carried"] = len(rows)
        orphans = purge_orphans(copy)
        if orphans:
            out["nervous_refs"] = orphans
    return out


# ---- the owner's secrets (names only) ---------------------------------------------------------------------------------

def secrets_path(db) -> Path | None:
    """`<stem>.nervous/secrets.json` beside the individual's file; None for an in-memory individual."""
    path = store.database_path(db)
    if path is None:
        return None
    path = Path(path).resolve()
    return path.parent / f"{path.stem}.nervous" / SECRETS_FILE


def secret_names(db) -> frozenset:
    """The names `secrets.json` holds (never a value). Empty when there is no file, or when it is not a private file of
    this user (not a regular file, a link, readable or writable by others) or cannot be read as an object of names:
    a secret nobody can trust is unknown (`secret_unknown`)."""
    path = secrets_path(db)
    if path is None:
        return frozenset()
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return frozenset()
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 \
                or info.st_size > 1_048_576:
            return frozenset()
        with os.fdopen(fd, "rb", closefd=False) as handle:
            data = json.loads(handle.read().decode("utf-8"))
    except (OSError, ValueError):
        return frozenset()
    finally:
        os.close(fd)
    if not isinstance(data, dict):
        return frozenset()
    return frozenset(k for k, v in data.items() if SECRET_NAME.fullmatch(k) and isinstance(v, str))


__all__ = ["PREFIXES", "GRANT_COLUMNS", "USAGE_COLUMNS", "transaction", "new_id", "check_id", "move", "day_of",
           "present", "charge", "usage", "tasks_on", "purge_orphans", "invalidate_for_forget", "prune", "held",
           "carry", "secrets_path", "secret_names"]
