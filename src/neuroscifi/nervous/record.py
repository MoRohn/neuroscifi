"""The single writer of every `nervous_*` table except `nervous_grants` (NERVOUS SPEC 2.1, 4.2, 4.7-4.9). Owns
`new_id`, compare-and-set moves, `prune`, `held`, `carry`, `invalidate_for_forget`.

Wave W1 wrote schema 29's tables (`nervous_usage`, `nervous_refs`; `nervous_grants` is read here and carried through
a restore, and written only by nervous/grants.py). Wave W2 adds the writers of schema 30's episodes, steps, percept
summaries and routes (`put_percept`, `open_episode`/`update_episode`/`finish_episode`, `add_step`/`resolve_step`,
`put_route`, `add_ref`): a step that performs an operation is written `performing` before the operation runs and
resolved once, in one write (AMENDMENTS D3). Wave W3 adds the writers of schema 31: `add_skill` (a new version,
`proposed`, with its source references), `move_skill` (compare-and-set along vocab.SKILL_TRANSITIONS), `count_skill`,
`add_trial` (a trial and its count on the skill in one write), `add_ledger` (the `nervous.procedural` ledger row of a
promotion or a demotion), and regulation's `add_policy` / `settle_policy`. Schema 42 adds `charge_trial_day` (the daily
total of sandbox operations, which only goes up) and `add_review` / `decide_review` (why a skill is looked at again, and
what was decided). Later waves add the device and request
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
- `prune(db, now, cfg=None)`: usage rows older than USAGE_DAYS days, orphan references, and the mesh's finished
  requests and old nonces (`prune_mesh`) (SPEC 4.9).
- `held(db)` and `carry(live, copy)`: a restore or rewrite carries the live file's grants and usage (and devices,
  once that table exists) into the copy verbatim (AMENDMENTS B4: the live rows replace the archive's, so a revocation
  is never undone and a spent daily budget is never refunded), and purges the copy's orphan references. From
  schema 31 the skills are carried too: the copy keeps only the skills the live file still holds, each with its
  live row, trials and references, so a restore never resurrects a forgotten, retired or rolled-back skill, never
  re-promotes one and never undoes a demotion. After the skills come their reviews, the live file's of the skills the
  copy keeps, and the trial days, each day at the higher count of the two files.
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
CARRIED = ("nervous_devices", "nervous_device_names", "nervous_grants", "nervous_usage",    # names: schema 33
           "approval_choices")      # the owner's standing choices about approvals (schema 37, instance/approvals.py)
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
        _purge_refused_sources(db)
    return gone


def _refusals(db) -> list:
    """The learning gate's saved refusals (instance/learning_gate.py `refuse`), [] when they cannot be read."""
    from ..instance import learning_gate as gate
    try:
        marks = json.loads(gate.held(db).get(gate.REFUSED) or "[]")
    except (ValueError, RecursionError):
        return []
    return marks if isinstance(marks, list) else []


def _refused_source(mark) -> tuple[str, str] | None:
    """(lineage, episode id) of a refusal of one source of a skill (`skill.<lineage>.<episode id>`, written by skills.py
    when the owner takes a version back), None for any other refusal."""
    parts = mark[0].split(".") if isinstance(mark, list) and mark and isinstance(mark[0], str) else []
    return (parts[1], parts[2]) if len(parts) == 3 and parts[0] == "skill" else None


def refused_sources(db, lineage: str) -> set[str]:
    """The episodes the owner took back from a skill lineage (CONTINUAL L21): no version is drawn from them again."""
    return {s[1] for s in map(_refused_source, _refusals(db)) if s is not None and s[0] == lineage}


def words_lost(db, lineage: str) -> bool:
    """Whether this is a restored copy that lacks a lesson the owner took back from this class: nobody can tell any more
    in which words it was asked (learning_gate.carry)."""
    from ..instance import learning_gate as gate
    return [f"{gate.WORDS_LOST}.{lineage}", 0] in _refusals(db)


def allow_sources(db, lineage: str, episodes) -> None:
    """The owner's later act wins (CONTINUAL L23): the refusals of these episodes for this lineage go."""
    from ..instance import learning_gate as gate
    marks = _refusals(db)
    kept = [m for m in marks if (s := _refused_source(m)) is None or s[0] != lineage or s[1] not in episodes]
    if kept != marks:
        db.execute("UPDATE meta SET value=? WHERE key=?", (_json(kept), gate.REFUSED))


def _purge_refused_sources(db) -> None:
    """A refusal of a source goes with its episode (forgotten, or not in this copy); every other refusal stays."""
    from ..instance import learning_gate as gate
    marks = _refusals(db)
    gone = [m for m in marks if (s := _refused_source(m)) is not None and not (
        present(db, "nervous_episodes")
        and db.execute("SELECT 1 FROM nervous_episodes WHERE id=?", (s[1],)).fetchone())]
    if gone:
        db.execute("UPDATE meta SET value=? WHERE key=?", (_json([m for m in marks if m not in gone]), gate.REFUSED))


def before_forget(db, task_id: str, now: float) -> None:
    """What the nervous record does while a task about to be forgotten is still held, in the forget's transaction: the
    steps of each skill in use that it taught leave the routes (skills.before_forget)."""
    if present(db, "nervous_skills"):
        from . import skills
        skills.before_forget(db, task_id, now)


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
        if present(db, "nervous_skills"):
            from . import skills
            back = skills.after_forget(db, now)
            for skill_id in back if present(db, "nervous_reviews") else ():
                add_review(db, skill_id, "evidence_changed", now)      # (it may have no trials of its own: learn.review)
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
    return out | prune_mesh(db, now)          # schema 32's requests and nonces ({} before it)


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
        out["refused"] = _refusals(db)
    if present(db, "nervous_policies"):
        out["policies"] = {"nervous_policies": _rows_of(db, "nervous_policies"),
                           "nervous_refs": _rows_of(db, "nervous_refs", "owner_kind = 'policy'")}
    if present(db, "nervous_reviews"):
        out["side"] = {t: _rows_of(db, t) for t in ("nervous_reviews", "nervous_trial_days")}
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


def _renumbered(held_rows, ledger):
    """The live rows (from _rows_of) with each `ledger_id` as the copy numbers it (`ledger`, checkpoints._carry_ledger;
    None: as they are); a ledger row the copy does not hold is named by none."""
    if ledger is None:
        return held_rows
    at = held_rows["columns"].index("ledger_id")
    return held_rows | {"rows": [(*r[:at], ledger.get(r[at]), *r[at + 1:]) for r in held_rows["rows"]]}


def _carry_policies(live, copy) -> dict:
    """Regulation's changes of a restored copy: the live file's rows verbatim, as the settings row whose values they
    moved is, so a change undone since the archive is not in force again. `live` None (no live file was read, or it has
    no such table): the copy's stand."""
    if live is None:
        return {}
    copy.execute("DELETE FROM nervous_policies")
    copy.execute("DELETE FROM nervous_refs WHERE owner_kind='policy'")
    carried = _insert_rows(copy, "nervous_policies", live["nervous_policies"])
    _insert_rows(copy, "nervous_refs", live["nervous_refs"])
    return {"nervous_policies_carried": carried} if carried else {}


def _carry_skills(live, copy, ledger=None) -> dict:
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
    carried = _insert_rows(copy, "nervous_skills", _renumbered(live["nervous_skills"], ledger), keep,
                           live["nervous_skills"]["columns"].index("id"))
    _insert_rows(copy, "nervous_trials", live["nervous_trials"], keep, live["nervous_trials"]["columns"].index(
        "skill_id"))
    _insert_rows(copy, "nervous_refs", live["nervous_refs"], keep, live["nervous_refs"]["columns"].index("owner_id"))
    out = {"nervous_skills_carried": carried} if carried else {}
    if len(mine) - carried:
        out["nervous_skills_dropped"] = len(mine) - carried
    return out


def _carry_side(live, copy, ledger=None) -> None:
    """Schema 42's side tables, after the skills (whose delete took the copy's reviews with them): the live file's
    reviews of the skills the copy holds, and per day the higher count of trial operations of the two files. `live`
    None (the live file has no such tables): the copy's days stand."""
    if live is None:
        return
    skills = {i for (i,) in copy.execute("SELECT id FROM nervous_skills")}
    reviews = _renumbered(live["nervous_reviews"], ledger)
    copy.execute("DELETE FROM nervous_reviews")
    _insert_rows(copy, "nervous_reviews", reviews, skills, reviews["columns"].index("skill_id"))
    for row in live["nervous_trial_days"]["rows"]:
        spent = dict(zip(live["nervous_trial_days"]["columns"], row))
        used, method_used = trial_day(copy, spent["day"])
        _put_trial_day(copy, spent["day"], max(used, spent["used"]), max(method_used, spent["method_used"]))


def carry(live, copy, ledger=None, *, now: float = 0.0) -> dict:
    """AMENDMENTS B4: inside a restore's transaction on `copy` (checkpoints._replay; or one of its own), delete every
    row of each CARRIED table the copy has and insert the live file's rows verbatim (`live`, from held()), so a
    restore never brings back a revoked grant, a grant the live file does not hold, or a refunded budget. `live` None
    (no live file read, or one without nervous tables): the copy keeps no grant and no usage; nothing is granted until
    the owner grants again. Regulation's changes, the skills and their reviews: _carry_policies, _carry_skills,
    _carry_side; `ledger` says which row of the copy's improvement ledger is which of the live file's. Each skill
    in use is then asked again (skills.recheck, CONTINUAL L5). Then the copy's orphan references go. Returns the counts."""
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
        if present(copy, "nervous_policies"):
            out.update(_carry_policies(live.get("policies") if live else None, copy))
        if present(copy, "nervous_skills"):
            ended = {i for (i,) in copy.execute("SELECT id FROM nervous_skills WHERE state IN ('retired','rolled_back')")}
            out.update(_carry_skills(live.get("skills") if live else None, copy, ledger))
        if present(copy, "nervous_reviews"):
            _carry_side(live.get("side") if live else None, copy, ledger)
            from . import skills
            aside = skills.recheck(copy, now, _refusals(copy) if not live else live.get("refused", []), ended)
            if aside:
                out["nervous_skills_set_aside"] = aside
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


def add_skill(db, row: dict, sources, now: float, *, reason: str = "induced") -> str:
    """Write a new skill version (SKILL_NEW; `body` a dict), `proposed` with `reason` (`induced`, or `recovered` for a body
    a review had retired), and one reference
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
                   (skill_id, *(values[k] for k in SKILL_NEW), "proposed", reason, now, now, now))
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
              now: float, *, trial_id: str | None = None, guard=None) -> str:
    """Append one trial (figures only) and count it on its skill in the same transaction: a replay or sandbox trial
    raises `trials_passed` or `trials_failed`, a failed regression `regressions_failed`. `trial_id`: a fresh one when
    None. `guard(db)` runs first in that transaction: a worker that lost its lease raises there and records nothing.
    Returns its id."""
    if kind not in vocab.TRIAL_KINDS:
        raise ValidationError(f"a trial is one of {', '.join(vocab.TRIAL_KINDS)}")
    trial_id = new_id("trial") if trial_id is None else check_id(trial_id, "trial")
    if kind == "regression":
        add = {} if passed else {"regressions_failed": 1}
    else:
        add = {"trials_passed" if passed else "trials_failed": 1}
    with transaction(db):
        if guard is not None:
            guard(db)
        db.execute("INSERT INTO nervous_trials(id, skill_id, kind, subject, passed, failed_step, detail, at) "
                   "VALUES(?,?,?,?,?,?,?,?)", (trial_id, skill_id, kind, subject, int(bool(passed)),
                                               None if passed else failed_step, _json(detail), now))
        count_skill(db, skill_id, now, add=add)
    return trial_id


def trials(db, skill_id: str) -> list[dict]:
    return [_decoded3(TRIAL_COLUMNS, r) for r in db.execute(
        f"SELECT {', '.join(TRIAL_COLUMNS)} FROM nervous_trials WHERE skill_id=? ORDER BY at, rowid", (skill_id,))]


REVIEW_COLUMNS = ("id", "skill_id", "trigger_word", "state", "decision", "figures", "other", "ledger_id", "opened_at",
                  "decided_at")


def charge_trial_day(db, day: str, n: int, cap: int, *, method: bool = False, guard=None) -> bool:
    """Count `n` sandbox operations on a local day, in the caller's transaction or one of its own: False, and nothing is
    counted, when the day would pass `cap`. `method`: they also count as work on the ways of learning. `guard(db)` runs
    first in the same transaction (a worker that lost its lease raises there and charges nothing)."""
    _count(n, "operations")
    if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise ValidationError("day must be YYYY-MM-DD")
    with transaction(db):
        if guard is not None:
            guard(db)
        used, method_used = trial_day(db, day)
        if used + n > cap:
            return False
        _put_trial_day(db, day, used + n, method_used + (n if method else 0))
    return True


def _put_trial_day(db, day: str, used: int, method_used: int) -> None:
    """(no upsert: the trigger that refuses a second row of a day fires before its conflict is looked at)"""
    if db.execute("UPDATE nervous_trial_days SET used=?, method_used=? WHERE day=?",
                  (used, method_used, day)).rowcount == 0:
        db.execute("INSERT INTO nervous_trial_days(day, used, method_used) VALUES(?,?,?)", (day, used, method_used))


def trial_day(db, day: str) -> tuple[int, int]:
    """(sandbox operations, those of them for the ways of learning) charged on a local day."""
    return db.execute("SELECT used, method_used FROM nervous_trial_days WHERE day=?", (day,)).fetchone() or (0, 0)


def add_review(db, skill_id: str, trigger: str, now: float) -> str:
    """Open a review of a skill, or return the one already due: a skill has one at a time, whatever opens the next."""
    check_id(skill_id, "skill")
    if trigger not in vocab.REVIEW_TRIGGERS:
        raise ValidationError(f"a review is opened by one of {', '.join(vocab.REVIEW_TRIGGERS)}")
    with transaction(db):
        held_now = db.execute("SELECT id FROM nervous_reviews WHERE skill_id=? AND state='due'", (skill_id,)).fetchone()
        if held_now is not None:
            return held_now[0]
        if db.execute("SELECT 1 FROM nervous_skills WHERE id=?", (skill_id,)).fetchone() is None:
            raise NotFound(f"no skill {skill_id}")
        review_id = new_id("review")
        db.execute("INSERT INTO nervous_reviews(id, skill_id, trigger_word, state, opened_at) VALUES(?,?,?,'due',?)",
                   (review_id, skill_id, trigger, now))
    return review_id


def decide_review(db, review_id: str, decision: str, now: float, *, figures: dict | None = None,
                  other: str | None = None, ledger_id: int | None = None) -> None:
    """Close a due review with its decision, the figures it rests on, the skill compared with (`other`) and the ledger
    row written for it. NotFound, or Conflict when it was decided already."""
    if decision not in vocab.REVIEW_DECISIONS:
        raise ValidationError(f"a review decides one of {', '.join(vocab.REVIEW_DECISIONS)}")
    move(db, "nervous_reviews", review_id, "state", "due", "done", (("due", "done"),), what="review",
         extra=(", decision=?, figures=?, other=?, ledger_id=?, decided_at=max(?, opened_at)",
                (decision, _json(figures or {}), other, ledger_id, now)))


def reviews(db, *, skill_id: str | None = None, state: str | None = None) -> list[dict]:
    """Reviews, oldest first."""
    return [_decoded3(REVIEW_COLUMNS, r) | {"figures": json.loads(r[REVIEW_COLUMNS.index("figures")])}
            for r in db.execute(f"SELECT {', '.join(REVIEW_COLUMNS)} FROM nervous_reviews WHERE (? IS NULL OR skill_id=?) "
                                "AND (? IS NULL OR state=?) ORDER BY opened_at, rowid", (skill_id, skill_id, state, state))]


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


# --- N13 ---
# The writers of schema 32's tables (SPEC 4.5, 15): devices, delegated requests and the nonces of signed messages.
# A device row is written pending by the home's enrolment handler and moved only by the owner's commands
# (`approve_device`, `revoke_device`, called from nervous/mesh/cli.py); revoking it revokes its grants and open
# requests by trigger. Requests are written by the home's delegate and moved by the home's handler of the device's
# messages, each move a compare-and-set along vocab.REQUEST_TRANSITIONS. Nothing here reads a clock or opens a socket.

DEVICE_COLUMNS = ("id", "label", "role", "state", "alg", "public_key", "key_fingerprint", "advert", "advert_at",
                  "skill_vector", "counter", "created_at", "enrolled_at", "last_seen", "revoked_at",
                  "owner_label")         # schema 33 (lane S2b): nervous_device_names, the name the owner gave it
REQUEST_COLUMNS = ("id", "task_id", "episode_id", "n", "device", "kind", "idem", "risk", "body_digest", "body",
                   "lease_holder", "lease_expires_at", "state", "result", "created_at", "updated_at")
INVITE_SECONDS = 600            # SPEC 15.2: an owner's enrolment challenge lives this long
NONCE_SECONDS = 240             # SPEC 4.9: 2 * signing.FRESH_SECONDS; a nonce older than this can no longer be fresh
REQUEST_DAYS = 30               # SPEC 4.9: finished requests older than this go
SENT_SECONDS = 120              # a request no device claimed within this long expires (it was never performed)
_SQL_DEVICE = ("INSERT INTO nervous_devices(id, label, role, state, alg, public_key, key_fingerprint, created_at) "
               "VALUES(?, ?, 'embodiment', 'pending', ?, ?, ?, ?)")
_SQL_REQUEST = ("INSERT INTO nervous_requests(id, task_id, episode_id, n, device, kind, idem, risk, body_digest, "
                "body, state, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'sent', ?, ?)")
_SQL_NONCE = "INSERT INTO nervous_nonces(device, nonce, seen_at) VALUES(?, ?, ?)"
_SQL_DEVICES = ("SELECT " + ", ".join(DEVICE_COLUMNS[:-1]) + ", (SELECT name FROM nervous_device_names WHERE "
                "device = nervous_devices.id) FROM nervous_devices")
_SQL_REQUESTS = "SELECT " + ", ".join(REQUEST_COLUMNS) + " FROM nervous_requests"


def _device_row(row) -> dict | None:
    if row is None:
        return None
    out = dict(zip(DEVICE_COLUMNS, row))
    out["advert"] = None if out["advert"] is None else json.loads(out["advert"])
    out["skill_vector"] = json.loads(out["skill_vector"])
    return out


def device(db, device_id: str) -> dict | None:
    """The device row of `device_id` (advert and skill vector parsed), None when absent or before schema 32."""
    if not present(db, "nervous_devices"):
        return None
    return _device_row(db.execute(_SQL_DEVICES + " WHERE id=?", (device_id,)).fetchone())


def devices(db) -> list:
    """Every device row, oldest first ([] before schema 32)."""
    if not present(db, "nervous_devices"):
        return []
    return [_device_row(r) for r in db.execute(_SQL_DEVICES + " ORDER BY created_at, id")]


def add_invite(db, challenge: str, now: float) -> int:
    """Keep the owner's one-time enrolment challenge (a nonce of device `home`); returns when it expires."""
    day_of(now)
    with transaction(db):
        db.execute(_SQL_NONCE, ("home", challenge, now))
    return int(now + INVITE_SECONDS)


def take_invite(db, challenge: str, now: float) -> int | None:
    """Spend an enrolment challenge: its expiry when it was kept and is still fresh, else None. Spent either way."""
    with transaction(db):
        row = db.execute("SELECT seen_at FROM nervous_nonces WHERE device='home' AND nonce=?", (challenge,)).fetchone()
        if row is None:
            return None
        db.execute("DELETE FROM nervous_nonces WHERE device='home' AND nonce=?", (challenge,))
    expires = int(row[0] + INVITE_SECONDS)
    return expires if now <= expires else None


def add_device(db, device_id: str, label: str, alg: str, public_key: bytes, key_fingerprint: str,
               now: float) -> None:
    """A device's request to embody the agent, `pending` until the owner approves it. Conflict when its key asked
    before (a revoked key never enrols again) or the label is another live device's."""
    if not isinstance(label, str) or not 1 <= len(label) <= 40 or not label.isprintable():
        raise ValidationError("a device's label is 1 to 40 printable characters")
    with transaction(db):
        if db.execute("SELECT 1 FROM nervous_devices WHERE id=? OR key_fingerprint=?",
                      (device_id, key_fingerprint)).fetchone() is not None:
            raise Conflict("that device key asked before")
        if db.execute("SELECT 1 FROM nervous_devices WHERE label=? AND state <> 'revoked'",
                      (label,)).fetchone() is not None:
            raise Conflict(f"a device is called {label} already")
        db.execute(_SQL_DEVICE, (device_id, label, alg, public_key, key_fingerprint, now))


def approve_device(db, key_fingerprint: str, now: float, label: str | None = None) -> dict:
    """The owner's approval (`nsf nervous approve FINGERPRINT [--label NAME]`): the pending device with that key
    fingerprint moves to `enrolled`, named `label` (schema 33's nervous_device_names, written in the same
    transaction; None: the label it asked with). The rules of a name are mesh/labels.py's, checked by the owner's
    command; the schema refuses a name without their form or held by another device that is not revoked, and an
    approval without a name. NotFound when no device asked with that fingerprint; Conflict when it is enrolled or
    revoked already."""
    with transaction(db):
        row = db.execute("SELECT id, label, state FROM nervous_devices WHERE key_fingerprint=?",
                         (key_fingerprint,)).fetchone()
        if row is None:
            raise NotFound("no device asked with that key fingerprint")
        if row[2] == "pending":              # (otherwise the move below says it is enrolled or revoked already)
            db.execute("INSERT INTO nervous_device_names(device, name, named_at) VALUES(?, ?, ?)",
                       (row[0], row[1] if label is None else label, now))
        move(db, "nervous_devices", row[0], "state", "pending", "enrolled", vocab.DEVICE_TRANSITIONS,
             what="device", extra=(", enrolled_at=?", (now,)))
        return device(db, row[0])


def revoke_device(db, device_id: str, now: float) -> dict:
    """The owner's revocation (`nsf nervous revoke-device LABEL`): the device moves to `revoked`, and by trigger its
    grants (revoked_by `owner_cli`) and open requests with it. Conflict when it is revoked already."""
    with transaction(db):
        row = device(db, device_id)
        if row is None:
            raise NotFound("no such device")
        if row["state"] == "revoked":
            raise Conflict(f"the device {row['owner_label'] or row['label']} is revoked already")
        move(db, "nervous_devices", device_id, "state", row["state"], "revoked", vocab.DEVICE_TRANSITIONS,
             what="device", extra=(", revoked_at=?", (max(now, row["created_at"]),)))
        return device(db, device_id)


def see_message(db, device_id: str, nonce: str, counter, now: float) -> str | None:
    """Record a signed message of an enrolled device: its nonce (once) and its counter (rising), and when it was seen.
    Returns None, or the refusal: `replayed` (the nonce was used) or `counter_reused` (the counter did not rise)."""
    if isinstance(counter, bool) or not isinstance(counter, int) or not 0 < counter < 2 ** 62:
        return "counter_reused"
    with transaction(db):
        if db.execute("SELECT 1 FROM nervous_nonces WHERE device=? AND nonce=?", (device_id, nonce)).fetchone():
            return "replayed"
        last = db.execute("SELECT counter FROM nervous_devices WHERE id=?", (device_id,)).fetchone()
        if last is None or counter <= last[0]:
            return "counter_reused"
        db.execute(_SQL_NONCE, (device_id, nonce, now))
        db.execute("UPDATE nervous_devices SET counter=?, last_seen=max(coalesce(last_seen, 0), ?) WHERE id=?",
                   (counter, now, device_id))
    return None


def put_advert(db, device_id: str, advert: dict, now: float) -> None:
    with transaction(db):
        db.execute("UPDATE nervous_devices SET advert=?, advert_at=? WHERE id=? AND state='enrolled'",
                   (_json(advert), now, device_id))


def put_vector(db, device_id: str, vector: dict) -> None:
    with transaction(db):
        db.execute("UPDATE nervous_devices SET skill_vector=? WHERE id=? AND state='enrolled'",
                   (_json(vector), device_id))


def _request_row(row) -> dict | None:
    if row is None:
        return None
    out = dict(zip(REQUEST_COLUMNS, row))
    out["body"] = json.loads(out["body"])
    out["result"] = None if out["result"] is None else json.loads(out["result"])
    return out


def request(db, request_id: str) -> dict | None:
    if not present(db, "nervous_requests"):
        return None
    return _request_row(db.execute(_SQL_REQUESTS + " WHERE id=?", (request_id,)).fetchone())


def send_request(db, device_id: str, kind: str, risk: str, body: dict, now: float, *, task_id=None,
                 episode_id=None, n=None) -> dict:
    """Write one delegated operation (`sent`) for an enrolled device; returns its row. The schema refuses a request
    to a device that is not enrolled, and a second request for a step's operation that changes something."""
    import hashlib
    if kind not in vocab.REQUEST_KINDS or risk not in vocab.RISK_CLASSES:
        raise ValidationError("a request's kind and risk are vocab words")
    request_id = new_id("request")
    text = _json(body)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    with transaction(db):
        db.execute(_SQL_REQUEST, (request_id, task_id, episode_id, n, device_id, kind, f"{request_id}:1", risk,
                                  digest, text, now, now))
    return request(db, request_id)


def claim_request(db, device_id: str, holder: str, now: float, lease: float) -> dict | None:
    """The oldest `sent` request of a device, claimed with one conditional UPDATE (a single winner); None when none
    waits or another claim won it."""
    with transaction(db):
        row = db.execute("SELECT id FROM nervous_requests WHERE device=? AND state='sent' ORDER BY created_at, id "
                         "LIMIT 1", (device_id,)).fetchone()
        if row is None:
            return None
        won = db.execute("UPDATE nervous_requests SET state='accepted', lease_holder=?, lease_expires_at=?, "
                         "updated_at=max(updated_at, ?) WHERE id=? AND state='sent' AND device=?",
                         (holder, now + lease, now, row[0], device_id)).rowcount
    return request(db, row[0]) if won == 1 else None


def renew_lease(db, request_id: str, device_id: str, now: float, lease: float) -> bool:
    """A heartbeat of the device holding the request: its lease runs `lease` seconds more. False when it holds no
    live lease on it any more (expired, revoked or finished)."""
    with transaction(db):
        return db.execute("UPDATE nervous_requests SET lease_expires_at=?, updated_at=max(updated_at, ?) WHERE id=? "
                          "AND device=? AND state='accepted' AND lease_expires_at >= ?",
                          (now + lease, now, request_id, device_id, now)).rowcount == 1


def finish_request(db, request_id: str, device_id: str, state: str, result: dict, now: float) -> str | None:
    """The result of a request the device holds a live lease on: `done` or `failed`. Returns None, or why it was not
    taken: `not_addressed` (no such request for this device) or `lease_lost` (not accepted, or its lease ran out)."""
    if state not in ("done", "failed"):
        raise ValidationError("a request finishes done or failed")
    with transaction(db):
        row = db.execute("SELECT state, lease_expires_at FROM nervous_requests WHERE id=? AND device=?",
                         (request_id, device_id)).fetchone()
        if row is None:
            return "not_addressed"
        if row[0] != "accepted" or row[1] < now:
            return "lease_lost"
        move(db, "nervous_requests", request_id, "state", "accepted", state, vocab.REQUEST_TRANSITIONS,
             what="request", extra=(", result=?, updated_at=max(updated_at, ?)", (_json(result), now)))
    return None


def expire_requests(db, now: float) -> int:
    """Requests whose lease ran out (`accepted`) or that no device claimed within SENT_SECONDS (`sent`) move to
    `expired`; returns how many. An expired request that was accepted may have been performed: it is never sent
    again, and its step ends `interrupted_action` (AMENDMENTS D3)."""
    if not present(db, "nervous_requests"):
        return 0
    with transaction(db):
        return db.execute("UPDATE nervous_requests SET state='expired', updated_at=max(updated_at, ?) WHERE "
                          "(state='accepted' AND lease_expires_at < ?) OR (state='sent' AND created_at < ?)",
                          (now, now, now - SENT_SECONDS)).rowcount


def prune_mesh(db, now: float) -> dict:
    """SPEC 4.9 for schema 32's tables: finished requests older than REQUEST_DAYS days, device nonces older than
    NONCE_SECONDS, enrolment challenges past INVITE_SECONDS. `prune` above, the nightly entry point, calls it
    (lane N17)."""
    if not present(db, "nervous_requests"):
        return {}
    with transaction(db):
        return {"requests": db.execute("DELETE FROM nervous_requests WHERE state NOT IN ('sent','accepted') AND "
                                       "updated_at < ?", (now - REQUEST_DAYS * DAY,)).rowcount,
                "nonces": db.execute("DELETE FROM nervous_nonces WHERE (device <> 'home' AND seen_at < ?) OR "
                                     "(device = 'home' AND seen_at < ?)",
                                     (now - NONCE_SECONDS, now - INVITE_SECONDS)).rowcount}


def empty_mesh(copy) -> dict:
    """SPEC 4.8: a restored copy holds no delegated request and no nonce (a request of the past is never claimed
    again; the devices are carried from the live file by `carry`). Inside the restore's transaction."""
    if not present(copy, "nervous_requests"):
        return {}
    with transaction(copy):
        out = {"nervous_requests_emptied": copy.execute("DELETE FROM nervous_requests").rowcount,
               "nervous_nonces_emptied": copy.execute("DELETE FROM nervous_nonces").rowcount}
    return {k: v for k, v in out.items() if v}


__all__ += ["DEVICE_COLUMNS", "REQUEST_COLUMNS", "device", "devices", "add_invite", "take_invite", "add_device",
            "approve_device", "revoke_device", "see_message", "put_advert", "put_vector", "request", "send_request",
            "claim_request", "renew_lease", "finish_request", "expire_requests", "prune_mesh", "empty_mesh"]
