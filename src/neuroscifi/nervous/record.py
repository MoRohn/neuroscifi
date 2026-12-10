"""The single writer of every `nervous_*` table except `nervous_grants` (NERVOUS SPEC 2.1, 4.2, 4.7-4.9). Owns
`new_id`, compare-and-set moves, `prune`, `held`, `carry`, `invalidate_for_forget`.

Wave W1 wrote schema 29's tables (`nervous_usage`, `nervous_refs`; `nervous_grants` is read here and carried through
a restore, and written only by nervous/grants.py). Wave W2 adds the writers of schema 30's episodes, steps, percept
summaries and routes (`put_percept`, `open_episode`/`update_episode`/`finish_episode`, `add_step`/`resolve_step`,
`put_route`, `add_ref`): a step that performs an operation is written `performing` before the operation runs and
resolved once, in one write (AMENDMENTS D3). Wave W3 adds the writers of schema 31: `add_skill` (a new version,
`proposed`, with its source references), `move_skill` (compare-and-set along vocab.SKILL_TRANSITIONS), `count_skill`,
`add_trial` (a trial and its count on the skill in one write), `add_ledger` (the `nervous.procedural` ledger row of a
promotion or a demotion), and regulation's `add_policy` / `settle_policy`. Later waves add the device and request
writers, and extend `prune`, `held`, `carry` and `invalidate_for_forget` to their tables.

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
  is never undone and a spent daily budget is never refunded), and purges the copy's orphan references. From
  schema 31 the skills are carried too: the copy keeps only the skills the live file still holds, each with its
  live row, trials and references, so a restore never resurrects a forgotten, retired or rolled-back skill, never
  re-promotes one and never undoes a demotion.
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


# ---- restore ---------------------------------------------------------------------------------------------------------

def held(db):
    """What the live file holds of the nervous record that a restore carries (checkpoints._read_forgets, beside
    learning's): every row of each CARRIED table it has, as {table: {"columns": (...), "rows": [tuple, ...]}}. None
    when the file has no nervous tables."""
    if not present(db, "nervous_grants"):
        return None
    out = {}
    for table in CARRIED:
        if present(db, table):
            out[table] = _rows_of(db, table)
    if present(db, "nervous_skills"):
        # The skills, their trials and their source references (schema 31): carry() gives the copy the live rows of
        # the skills both files hold.
        out["skills"] = {"nervous_skills": _rows_of(db, "nervous_skills"),
                         "nervous_trials": _rows_of(db, "nervous_trials"),
                         "nervous_refs": _rows_of(db, "nervous_refs", "owner_kind = 'skill'")}
    return out


def _rows_of(db, table, where="1"):
    columns = tuple(r[1] for r in db.execute(f"PRAGMA table_info({table})"))
    return {"columns": columns, "rows": [tuple(r) for r in db.execute(
        f"SELECT {', '.join(columns)} FROM {table} WHERE {where} ORDER BY rowid")]}


def _insert_rows(copy, table, held_rows, keep=None, at=0):
    """Insert the live rows of `table` (from _rows_of) into the copy; with `keep`, only those whose column `at` is in
    it. Returns how many."""
    columns, rows = held_rows["columns"], held_rows["rows"]
    if not set(columns) <= {r[1] for r in copy.execute(f"PRAGMA table_info({table})")}:
        raise ValidationError(f"the live file's {table} has columns this copy lacks")
    rows = [r for r in rows if keep is None or r[at] in keep]
    copy.executemany(f"INSERT INTO {table}({', '.join(columns)}) VALUES({', '.join('?' * len(columns))})", rows)
    return len(rows)


def _carry_skills(live, copy) -> dict:
    """The skills of a restored copy (SPEC 4.8, AMENDMENTS B4): of the skills the archive holds, the copy keeps only
    those the live file still holds, and each as the live file holds it, with the live file's trials and source
    references, so a restore never brings back a retired, rolled-back, superseded or demoted skill, never undoes a
    forget's cleared body, and never promotes one the live file has not. A skill the live file made after the archive
    is not brought (its sources may not be in the copy). `live` None (the live file has no skills table): the copy's
    skills stand."""
    if live is None:
        return {}
    held_ids = {r[live["nervous_skills"]["columns"].index("id")] for r in live["nervous_skills"]["rows"]}
    mine = {r[0] for r in copy.execute("SELECT id FROM nervous_skills")}
    keep = mine & held_ids
    copy.execute("DELETE FROM nervous_skills")          # their trials and references go by trigger
    carried = _insert_rows(copy, "nervous_skills", live["nervous_skills"], keep,
                           live["nervous_skills"]["columns"].index("id"))
    _insert_rows(copy, "nervous_trials", live["nervous_trials"], keep, live["nervous_trials"]["columns"].index(
        "skill_id"))
    _insert_rows(copy, "nervous_refs", live["nervous_refs"], keep, live["nervous_refs"]["columns"].index("owner_id"))
    out = {"nervous_skills_carried": carried} if carried else {}
    if len(mine) - carried:
        out["nervous_skills_dropped"] = len(mine) - carried
    return out


def carry(live, copy) -> dict:
    """AMENDMENTS B4: inside a restore's transaction on `copy` (checkpoints._replay; or one of its own), delete every
    row of each CARRIED table the copy has and insert the live file's rows verbatim (`live`, from held()), so a
    restore never brings back a revoked grant, a grant the live file does not hold, or a refunded budget. `live` None
    (no live file read, or one without nervous tables): the copy keeps no grant and no usage; nothing is granted until
    the owner grants again. Then the copy's orphan references go. Returns the counts."""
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
        if present(copy, "nervous_skills"):
            out.update(_carry_skills(live.get("skills") if live else None, copy))
        orphans = purge_orphans(copy)
        if orphans:
            out["nervous_refs"] = orphans
    return out


# ---- wave W2: episodes, steps, percept summaries, routes (schema 30) -------------------------------------------------

EPISODE_FIXED = ("id", "task_id", "origin", "device", "environment", "objective_digest", "ceiling", "ceiling_reason",
                 "initial_digest", "started_at")
EPISODE_CHANGING = ("env_class", "intent_class", "verbs", "reflex", "skill_id", "steps", "model_calls", "tokens",
                    "recoveries", "seconds", "reason", "policy")
EPISODE_COLUMNS = EPISODE_FIXED + EPISODE_CHANGING + ("final_digest", "outcome", "channel", "finished_at")
STEP_FIXED = ("episode_id", "n", "intention", "level", "op", "target", "args", "risk", "grant_id", "decision",
              "refusal", "predicates", "before_digest", "device", "at")
STEP_RESOLVED = ("result", "after_digest", "verdict", "channel", "failed", "unexpected", "prediction_error",
                 "recovery", "latency_ms", "tokens")
STEP_COLUMNS = STEP_FIXED + STEP_RESOLVED
ROUTE_KEY = ("env_class", "environment", "verb", "level", "device")
ROUTE_VALUES = ("s", "f", "n", "latency_ms", "tokens", "updated_at")
_JSON_COLUMNS = ("verbs", "intention", "args", "predicates", "failed")
OBJECT_MAX = 200
ARGS_MAX = 2048
SUMMARY_MAX = 65536
_EPISODE_OPEN = EPISODE_FIXED + ("env_class", "intent_class", "verbs", "policy")
_SQL_EPISODE = ("INSERT INTO nervous_episodes(" + ", ".join(_EPISODE_OPEN) + ") VALUES("
                + ", ".join("?" * len(_EPISODE_OPEN)) + ")")
_SQL_STEP = ("INSERT INTO nervous_steps(" + ", ".join(STEP_COLUMNS) + ") VALUES("
             + ", ".join("?" * len(STEP_COLUMNS)) + ")")
_SQL_ROUTE = ("INSERT INTO nervous_routes(" + ", ".join(ROUTE_KEY + ROUTE_VALUES) + ") VALUES("
              + ", ".join("?" * len(ROUTE_KEY + ROUTE_VALUES)) + ")")


def _json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _decoded(columns, row) -> dict:
    out = dict(zip(columns, row))
    for key in _JSON_COLUMNS:
        if isinstance(out.get(key), str):
            out[key] = json.loads(out[key])
    return out


def put_percept(db, digest: str, environment: str, env_class: str, summary: dict, entities: int, now: float) -> None:
    """Keep one percept summary (its digest names it: a summary is written once and only `used_at` moves on). Inside
    the caller's transaction, which must also write the step, episode or reference that names it: a summary nothing
    names is removed by the schema's triggers when its last reference goes."""
    text = _json(summary)
    if len(text.encode("utf-8")) > SUMMARY_MAX:
        raise ValidationError(f"a percept summary is at most {SUMMARY_MAX} bytes")
    with transaction(db):
        if db.execute("SELECT 1 FROM nervous_percepts WHERE digest=?", (digest,)).fetchone():
            db.execute("UPDATE nervous_percepts SET used_at=max(used_at, ?) WHERE digest=?", (now, digest))
            return
        db.execute("INSERT INTO nervous_percepts(digest, environment, env_class, summary, entities, created_at, "
                   "used_at) VALUES(?,?,?,?,?,?,?)", (digest, environment, env_class, text, entities, now, now))


def percept_summary(db, digest: str) -> dict | None:
    row = db.execute("SELECT summary FROM nervous_percepts WHERE digest=?", (digest,)).fetchone()
    return json.loads(row[0]) if row else None


def signatures(db, environment: str) -> dict:
    """{env_class: the affordance signature kept with its newest summary} for one environment kind (routing's
    transfer rule, SPEC 12.3)."""
    out = {}
    for env_class, summary in db.execute("SELECT env_class, summary FROM nervous_percepts WHERE environment=? "
                                         "ORDER BY used_at", (environment,)):
        signature = json.loads(summary).get("signature")
        if isinstance(signature, list):
            out[env_class] = signature
    return out


def add_ref(db, owner_kind: str, owner_id: str, kind: str, ref: str) -> None:
    """One reference row (written once; a second write of the same reference changes nothing)."""
    with transaction(db):
        if not db.execute("SELECT 1 FROM nervous_refs WHERE owner_kind=? AND owner_id=? AND kind=? AND ref=?",
                          (owner_kind, owner_id, kind, ref)).fetchone():
            db.execute("INSERT INTO nervous_refs(owner_kind, owner_id, kind, ref) VALUES(?,?,?,?)",
                       (owner_kind, owner_id, kind, ref))


def open_episode(db, row: dict) -> str:
    """Write an episode (EPISODE_FIXED plus `env_class`, `intent_class`, `verbs` and optionally `policy`), not yet
    finished. Returns its id. Inside the caller's transaction or one of its own."""
    if set(_EPISODE_OPEN) - {"policy"} - set(row) or set(row) - set(_EPISODE_OPEN):
        raise ValidationError("an episode names its fixed columns, its classes and its verbs")
    check_id(row["id"], "episode")
    with transaction(db):
        db.execute(_SQL_EPISODE, tuple(_json(row[k]) if k in _JSON_COLUMNS else row.get(k) for k in _EPISODE_OPEN))
    return row["id"]


def update_episode(db, episode_id: str, **changes) -> None:
    """Change the columns of EPISODE_CHANGING of an unfinished episode."""
    if not changes or set(changes) - set(EPISODE_CHANGING):
        raise ValidationError(f"an episode changes only {', '.join(EPISODE_CHANGING)}")
    values = {k: (_json(v) if k in _JSON_COLUMNS else v) for k, v in changes.items()}
    with transaction(db):
        done = db.execute(f"UPDATE nervous_episodes SET {', '.join(f'{k}=?' for k in values)} WHERE id=? "
                          "AND outcome IS NULL", (*values.values(), episode_id)).rowcount
        if done != 1:
            raise Conflict(f"episode {episode_id} is finished or absent")


def finish_episode(db, episode_id: str, *, outcome: str, channel: str, final_digest: str | None, finished_at: float,
                   **changes) -> None:
    """Write the episode's outcome once (with `final_digest`, `channel` and `finished_at`), and any of
    EPISODE_CHANGING with it."""
    if outcome not in vocab.EPISODE_OUTCOMES or channel not in vocab.CHANNELS:
        raise ValidationError("an outcome and a channel are vocabulary words")
    with transaction(db):
        if changes:
            update_episode(db, episode_id, **changes)
        done = db.execute("UPDATE nervous_episodes SET outcome=?, channel=?, final_digest=?, finished_at=? "
                          "WHERE id=? AND outcome IS NULL", (outcome, channel, final_digest, finished_at,
                                                             episode_id)).rowcount
        if done != 1:
            raise Conflict(f"episode {episode_id} is finished or absent")


def episode(db, episode_id: str) -> dict | None:
    row = db.execute(f"SELECT {', '.join(EPISODE_COLUMNS)} FROM nervous_episodes WHERE id=?",
                     (episode_id,)).fetchone()
    return _decoded(EPISODE_COLUMNS, row) if row else None


def episodes(db, *, intent_class: str | None = None, environment: str | None = None, task_id: str | None = None,
             outcome: str | None = None, limit: int = 50) -> list[dict]:
    """Episodes, newest finished first, filtered by the given columns."""
    where, params = [], []
    for column, value in (("intent_class", intent_class), ("environment", environment), ("task_id", task_id),
                          ("outcome", outcome)):
        if value is not None:
            where.append(f"{column}=?")
            params.append(value)
    sql = f"SELECT {', '.join(EPISODE_COLUMNS)} FROM nervous_episodes"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY coalesce(finished_at, started_at) DESC, rowid DESC LIMIT ?"
    return [_decoded(EPISODE_COLUMNS, r) for r in db.execute(sql, (*params, int(limit)))]


def _intention(value: dict, secrets=()) -> dict:
    from . import hygiene
    obj = value.get("object") if isinstance(value, dict) else None
    if not isinstance(obj, str):
        raise ValidationError("a step's intention names its object")
    obj = hygiene.clean(obj, secrets=secrets)[0][:OBJECT_MAX]
    return {"i": value.get("i"), "verb": value.get("verb"), "object": obj, "params": list(value.get("params") or [])}


def add_step(db, row: dict, *, secrets=()) -> None:
    """Write one step: STEP_FIXED plus `result` (`performing` for an allowed operation about to run, AMENDMENTS D3;
    `not_performed` for a refusal) and, for a refusal, its resolution (`verdict` `unknown`, `channel` `none`). The
    intention's object is redacted (`secrets`: the owner's values) and cut; `args` must already be redacted."""
    if set(row) - set(STEP_COLUMNS) or set(STEP_FIXED) - set(row) - {"target", "grant_id", "refusal",
                                                                        "before_digest"}:
        raise ValidationError("a step names its fixed columns")
    row = dict(row, intention=_intention(row["intention"], secrets))
    if len(_json(row["args"]).encode("utf-8")) > ARGS_MAX:
        raise ValidationError(f"a step's arguments are at most {ARGS_MAX} bytes")
    row = {"verdict": "unknown", "channel": "none", "failed": [], "unexpected": 0, "prediction_error": 0.0,
           "latency_ms": 0, "tokens": 0} | row
    with transaction(db):
        db.execute(_SQL_STEP, tuple(_json(row[k]) if k in _JSON_COLUMNS else row.get(k) for k in STEP_COLUMNS))


def resolve_step(db, episode_id: str, n: int, **resolution) -> None:
    """Resolve a `performing` step once, in one update (the schema refuses any change after): its `result`
    (performed, error or not_performed) and the rest of STEP_RESOLVED. Conflict when it is not performing."""
    if resolution.get("result") not in ("performed", "error", "not_performed") or \
            set(resolution) - set(STEP_RESOLVED):
        raise ValidationError("a step resolves to performed, error or not_performed with its verdict")
    values = {k: (_json(v) if k in _JSON_COLUMNS else v) for k, v in resolution.items()}
    with transaction(db):
        done = db.execute(f"UPDATE nervous_steps SET {', '.join(f'{k}=?' for k in values)} WHERE episode_id=? AND n=? "
                          "AND result='performing'", (*values.values(), episode_id, n)).rowcount
        if done != 1:
            raise Conflict(f"step {n} of episode {episode_id} is not performing")


def steps(db, episode_id: str) -> list[dict]:
    return [_decoded(STEP_COLUMNS, r) for r in db.execute(
        f"SELECT {', '.join(STEP_COLUMNS)} FROM nervous_steps WHERE episode_id=? ORDER BY n", (episode_id,))]


def route(db, key: tuple) -> dict | None:
    """The route row of (env_class or '*', environment, verb, level, device), or None."""
    row = db.execute(f"SELECT {', '.join(ROUTE_VALUES)} FROM nervous_routes WHERE "
                     + " AND ".join(f"{k}=?" for k in ROUTE_KEY), tuple(key)).fetchone()
    return dict(zip(ROUTE_VALUES, row)) if row else None


def routes(db, environment: str, verb: str) -> list[dict]:
    """Every route row of an environment kind and verb (each with its key)."""
    columns = ROUTE_KEY + ROUTE_VALUES
    return [dict(zip(columns, r)) for r in db.execute(
        f"SELECT {', '.join(columns)} FROM nervous_routes WHERE environment=? AND verb=?", (environment, verb))]


def put_route(db, key: tuple, values: dict) -> None:
    """Write the route row of `key` with ROUTE_VALUES (insert or update; never replaced)."""
    if len(key) != len(ROUTE_KEY) or set(values) != set(ROUTE_VALUES):
        raise ValidationError("a route names its key and its values")
    with transaction(db):
        where = " AND ".join(f"{k}=?" for k in ROUTE_KEY)
        if db.execute(f"SELECT 1 FROM nervous_routes WHERE {where}", tuple(key)).fetchone():
            db.execute(f"UPDATE nervous_routes SET {', '.join(f'{k}=?' for k in ROUTE_VALUES)} WHERE {where}",
                       (*(values[k] for k in ROUTE_VALUES), *key))
        else:
            db.execute(_SQL_ROUTE, (*key, *(values[k] for k in ROUTE_VALUES)))


# ---- wave W3: skills, trials, policies (schema 31) -------------------------------------------------------------------

SKILL_COLUMNS = ("id", "lineage", "version", "state", "reason", "environment", "env_class", "intent_class", "verbs",
                 "body", "body_digest", "support", "trials_passed", "trials_failed", "regressions_failed",
                 "live_passed", "live_failed", "live_streak_failed", "lower", "evidence", "ledger_id",
                 "origin_device", "created_at", "state_at", "updated_at")
SKILL_NEW = ("lineage", "version", "environment", "env_class", "intent_class", "verbs", "body", "body_digest",
             "support", "origin_device")
SKILL_COUNTS = ("trials_passed", "trials_failed", "regressions_failed", "live_passed", "live_failed")
TRIAL_COLUMNS = ("id", "skill_id", "kind", "subject", "passed", "failed_step", "detail", "at")
POLICY_COLUMNS = ("id", "field", "before", "after", "signal", "guard", "measured_before", "measured_after",
                  "window_days", "state", "by", "created_at", "settled_at")
POLICY_SETTLED = ("kept", "reverted", "superseded")
LEDGER_CAPABILITY = "nervous.procedural"         # SPEC 11.6
LEDGER_LEVEL = 3
_W3_JSON = ("verbs", "body", "evidence", "detail", "before", "after", "signal")
_SKILL_INSERT = ("id", *SKILL_NEW, "state", "reason", "created_at", "state_at", "updated_at")
_SQL_SKILL = ("INSERT INTO nervous_skills(" + ", ".join(_SKILL_INSERT) + ") VALUES("
              + ", ".join("?" * len(_SKILL_INSERT)) + ")")
_UNSET = object()


def _decoded3(columns, row) -> dict:
    out = dict(zip(columns, row))
    for key in _W3_JSON:
        if isinstance(out.get(key), str):
            out[key] = json.loads(out[key])
    return out


def add_skill(db, row: dict, sources, now: float) -> str:
    """Write a new skill version (SKILL_NEW; `body` a dict), `proposed` with reason `induced`, and one reference
    `skill -> episode` per source episode, in one transaction. Returns its id."""
    if set(row) != set(SKILL_NEW):
        raise ValidationError(f"a new skill names exactly {', '.join(SKILL_NEW)}")
    sources = list(dict.fromkeys(sources))
    if not sources:
        raise ValidationError("a skill names the episodes it was drawn from")
    for episode_id in sources:
        check_id(episode_id, "episode", "a source")
    skill_id = new_id("skill")
    values = {k: (_json(v) if k in _W3_JSON else v) for k, v in row.items()}
    with transaction(db):
        db.execute(_SQL_SKILL,
                   (skill_id, *(values[k] for k in SKILL_NEW), "proposed", "induced", now, now, now))
        for episode_id in sources:
            add_ref(db, "skill", skill_id, "episode", episode_id)
    return skill_id


def skill(db, skill_id: str) -> dict | None:
    row = db.execute(f"SELECT {', '.join(SKILL_COLUMNS)} FROM nervous_skills WHERE id=?", (skill_id,)).fetchone()
    return _decoded3(SKILL_COLUMNS, row) if row else None


def skills(db, *, state=None, lineage: str | None = None, environment: str | None = None,
           intent_class: str | None = None, env_class: str | None = None, limit: int = 500) -> list[dict]:
    """Skills, newest first, filtered by the given columns (`state`: one word or a tuple of words)."""
    where, params = [], []
    if state is not None:
        states = (state,) if isinstance(state, str) else tuple(state)
        where.append(f"state IN ({', '.join('?' * len(states))})")
        params += states
    for column, value in (("lineage", lineage), ("environment", environment), ("intent_class", intent_class),
                          ("env_class", env_class)):
        if value is not None:
            where.append(f"{column}=?")
            params.append(value)
    sql = f"SELECT {', '.join(SKILL_COLUMNS)} FROM nervous_skills"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY created_at DESC, version DESC, rowid DESC LIMIT ?"
    return [_decoded3(SKILL_COLUMNS, r) for r in db.execute(sql, (*params, int(limit)))]


def skill_sources(db, skill_id: str) -> list[str]:
    """The episodes a skill was drawn from (its `skill -> episode` references)."""
    return [r[0] for r in db.execute("SELECT ref FROM nervous_refs WHERE owner_kind='skill' AND owner_id=? "
                                     "AND kind='episode' ORDER BY rowid", (skill_id,))]


def add_ledger(db, *, change: str, evidence: dict, decision: str, decided_by: str, now: float) -> int:
    """One improvement_ledger row of capability LEDGER_CAPABILITY (SPEC 11.4), inside the caller's transaction or one
    of its own; its id."""
    if decision not in ("retain", "revert") or decided_by not in ("owner", "gate"):
        raise ValidationError("a skill's ledger row retains or reverts, decided by the owner or the gate")
    with transaction(db):
        return db.execute("INSERT INTO improvement_ledger(capability, level, change, evidence, generalisation, "
                          "regressions, cost, reproducibility, decision, decided_by, created_at) "
                          "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                          (LEDGER_CAPABILITY, LEDGER_LEVEL, change[:500], _json(evidence), "{}", "{}", "{}", "{}",
                           decision, decided_by, now)).lastrowid


def move_skill(db, skill_id: str, old: str, new: str, reason: str, now: float, *, ledger_id: int | None = None) -> None:
    """Compare-and-set a skill's state from `old` to `new` with `reason`, along vocab.SKILL_TRANSITIONS (the schema's
    trigger holds the same table): ValidationError for a move outside it, Conflict when the skill is not in `old`.
    `ledger_id`: the improvement_ledger row written for this move in the same transaction."""
    if (old, new, reason) not in vocab.SKILL_TRANSITIONS:
        raise ValidationError(f"a skill does not move from {old} to {new} for {reason}")
    extra = ", reason=?, state_at=max(state_at, ?), updated_at=max(updated_at, ?)"
    params = (reason, now, now)
    if ledger_id is not None:
        extra += ", ledger_id=?"
        params += (ledger_id,)
    move(db, "nervous_skills", skill_id, "state", old, new, vocab.SKILL_TRANSITIONS, what="skill",
         extra=(extra, params))


def count_skill(db, skill_id: str, now: float, *, add=None, streak: int | None = None, lower=_UNSET,
                evidence=_UNSET) -> None:
    """Add to a skill's counts (`add`: {SKILL_COUNTS name: n >= 0}), set its live failure streak, its interval lower
    bound and its evidence (figures), in one update."""
    sets, params = [], []
    for name, n in (add or {}).items():
        if name not in SKILL_COUNTS or isinstance(n, bool) or not isinstance(n, int) or n < 0:
            raise ValidationError(f"a skill's counts are {', '.join(SKILL_COUNTS)}, each raised by n >= 0")
        sets.append(f"{name}={name}+?")
        params.append(n)
    if streak is not None:
        sets.append("live_streak_failed=?")
        params.append(_count(streak, "streak"))
    if lower is not _UNSET:
        sets.append("lower=?")
        params.append(lower)
    if evidence is not _UNSET:
        sets.append("evidence=?")
        params.append(None if evidence is None else _json(evidence))
    if not sets:
        return
    with transaction(db):
        done = db.execute(f"UPDATE nervous_skills SET {', '.join(sets)}, updated_at=max(updated_at, ?) WHERE id=?",
                          (*params, now, skill_id)).rowcount
        if done != 1:
            raise NotFound(f"no skill {skill_id}")


def add_trial(db, skill_id: str, kind: str, subject: str, passed: bool, failed_step: int | None, detail: dict,
              now: float, *, trial_id: str | None = None) -> str:
    """Append one trial (figures only) and count it on its skill in the same transaction: a replay or sandbox trial
    raises `trials_passed` or `trials_failed`, a failed regression `regressions_failed`. `trial_id`: the id its
    sandbox folder was named by (a fresh one when None). Returns its id."""
    if kind not in vocab.TRIAL_KINDS:
        raise ValidationError(f"a trial is one of {', '.join(vocab.TRIAL_KINDS)}")
    trial_id = new_id("trial") if trial_id is None else check_id(trial_id, "trial")
    if kind == "regression":
        add = {} if passed else {"regressions_failed": 1}
    else:
        add = {"trials_passed" if passed else "trials_failed": 1}
    with transaction(db):
        db.execute("INSERT INTO nervous_trials(id, skill_id, kind, subject, passed, failed_step, detail, at) "
                   "VALUES(?,?,?,?,?,?,?,?)", (trial_id, skill_id, kind, subject, int(bool(passed)),
                                               None if passed else failed_step, _json(detail), now))
        count_skill(db, skill_id, now, add=add)
    return trial_id


def trials(db, skill_id: str) -> list[dict]:
    return [_decoded3(TRIAL_COLUMNS, r) for r in db.execute(
        f"SELECT {', '.join(TRIAL_COLUMNS)} FROM nervous_trials WHERE skill_id=? ORDER BY at, rowid", (skill_id,))]


def add_policy(db, *, field: str, before, after, signal: dict, guard: str, measured_before: float, window_days: int,
               by: str, now: float, supersede: bool = False) -> str:
    """Write one policy change of regulation (SPEC 13), `in_force`. One is in force per field: with `supersede` the
    one in force moves to `superseded` (settled now) in the same transaction, else Conflict. `before` and `after` are
    the field's values, `signal` the figures that moved it (numbers and verdict words only: the schema refuses text).
    Returns its id."""
    if field not in vocab.REGULATED_FIELDS or guard not in vocab.GUARD_METRICS or by not in vocab.POLICY_BY:
        raise ValidationError("a policy names a regulated field, a guard metric and who made it")
    policy_id = new_id("policy")
    with transaction(db):
        held_now = db.execute("SELECT id FROM nervous_policies WHERE field=? AND state='in_force'", (field,)).fetchone()
        if held_now is not None:
            if not supersede:
                raise Conflict(f"policy {held_now[0]} is in force for {field}")
            settle_policy(db, held_now[0], "superseded", now)
        db.execute("INSERT INTO nervous_policies(id, field, before, after, signal, guard, measured_before, "
                   "window_days, "
                   "state, by, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (policy_id, field, _json(before), _json(after), _json(signal), guard, float(measured_before),
                    window_days, "in_force", by, now))
    return policy_id


def settle_policy(db, policy_id: str, state: str, now: float, *, measured_after: float | None = None) -> None:
    """Move an in-force policy once to `kept`, `reverted` or `superseded`, with the guard measured after (written
    once) and the time it settled. Conflict when it is no longer in force."""
    if state not in POLICY_SETTLED:
        raise ValidationError(f"a policy settles as {', '.join(POLICY_SETTLED)}")
    after = None if measured_after is None else float(measured_after)
    move(db, "nervous_policies", policy_id, "state", "in_force", state, vocab.POLICY_TRANSITIONS, what="policy",
         extra=(", settled_at=?, measured_after=?", (now, after)))


def policy(db, policy_id: str) -> dict | None:
    row = db.execute(f"SELECT {', '.join(POLICY_COLUMNS)} FROM nervous_policies WHERE id=?", (policy_id,)).fetchone()
    return _decoded3(POLICY_COLUMNS, row) if row else None


def policies(db, *, field: str | None = None, state: str | None = None, limit: int = 100) -> list[dict]:
    """Policy changes, newest first, filtered by field and state."""
    where, params = [], []
    for column, value in (("field", field), ("state", state)):
        if value is not None:
            where.append(f"{column}=?")
            params.append(value)
    sql = f"SELECT {', '.join(POLICY_COLUMNS)} FROM nervous_policies"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
    return [_decoded3(POLICY_COLUMNS, r) for r in db.execute(sql, (*params, int(limit)))]


# ---- the owner's secrets (names only) --------------------------------------------------------------------------------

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
           "carry", "secrets_path", "secret_names", "EPISODE_COLUMNS", "STEP_COLUMNS", "ROUTE_KEY", "ROUTE_VALUES",
           "put_percept", "percept_summary", "signatures", "add_ref", "open_episode", "update_episode",
           "finish_episode", "episode", "episodes", "add_step", "resolve_step", "steps", "route", "routes",
           "put_route"]
