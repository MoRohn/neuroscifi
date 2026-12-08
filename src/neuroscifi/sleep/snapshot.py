"""Dated snapshots: one row a day of sleep_snapshots while sleep is on, written at a cycle's closing (spec sections 4
and 10; 16: "a test that every field equals what the builder it names returned").

A snapshot is a dated COPY of numbers other builders computed, never a second builder (ADR-084). Its record (RECORD):

  {"self_description": {FIELD: numbers}, "competence": {...} (only while mcs_observe is on), "mcs_observe": bool,
   "cycle": {"spent": numbers, "agenda": {status: n}, "linked": {task state: n}, "size": {"file_bytes", "rows"}}}

  self_description   numbers(value) of each FIELD of self_description.build(db, path, now) (owner scope, without the
                     MCS section): "knows.knowledge" (webcortex.state.counts), "knows.memory" (store.inventory's
                     memory), "provenance.counts" (evidence, prediction and imagined counts), "doing.tasks" (running,
                     queued, proposals waiting)
  competence         from mcs.competence.registry(db, as_of=now): "families" {family: n}, "strata", "measured",
                     "not_enough", "settled_by_the_system_itself" {family: n}; absent while the owner's mcs_observe
                     is off ("mcs_observe": false says why)
  cycle              the cycle's own counters: its spent record, the agenda's counts by status, its linked tasks by
                     state, and size(db) (the file's bytes and the rows of a few tables)

numbers(value) keeps, at any depth, the members whose key is a registered key word (refs.KEYS) and whose value is a
number or such an object; everything else (text, lists, ids) is left out. Numbers, counts and ids only: never the
owner's text (goals, objectives, keys).

The day is the local date (in the setting's time zone) of the cycle's window start, so a night's window that crosses
midnight is that evening's day. A second cycle on the same day refreshes the day's row (its record and cycle_id). At
most KEEP rows are kept (the oldest go first).

Read functions: listing(db, limit=30) -> [{"day", "cycle", "created_at", "record"}] newest first; get(db, day).
"""

from __future__ import annotations

from datetime import datetime
import json

from . import refs

KEEP = 400  # days of snapshots kept
FIELDS = (
    ("knows", "knowledge"),
    ("knows", "memory"),
    ("provenance", "counts"),
    ("doing", "tasks"),
)
SIZE_TABLES = (
    "evidence",
    "web_tasks",
    "web_sources",
    "web_claims",
    "web_knowledge",
    "web_events",
    "sleep_agenda",
)


def numbers(value):
    """The numbers of `value` under registered keys (the module docstring), as an object; {} for anything else."""
    if not isinstance(value, dict):
        return {}
    out = {}
    for key, item in value.items():
        if not refs.allowed(key, key=True) or refs.BARE_ID_KEYS.fullmatch(key):
            continue
        if isinstance(item, bool):
            out[key] = item
        elif isinstance(item, (int, float)):
            out[key] = item
        elif isinstance(item, dict):
            inner = numbers(item)
            if inner:
                out[key] = inner
    return out


def size(db) -> dict:
    """The file's bytes (page count x page size) and the rows of SIZE_TABLES that exist: the growth measure."""
    pages = db.execute("PRAGMA page_count").fetchone()[0]
    page = db.execute("PRAGMA page_size").fetchone()[0]
    held = {
        name
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    rows = {
        size_table: db.execute(f"SELECT count(*) FROM {size_table}").fetchone()[0]
        for size_table in SIZE_TABLES
        if size_table in held
    }
    return {"file_bytes": pages * page, "rows": rows}


def _competence(db, now) -> dict:
    from ..mcs import competence

    reg = competence.registry(db, as_of=now)
    families = {
        f["family"]: f["n"]
        for f in reg.get("families", [])
        if refs.allowed(f.get("family"), key=True)
    }
    strata = reg.get("strata", [])
    own = {
        k: v
        for k, v in (reg.get("settled_by_the_system_itself") or {}).items()
        if refs.allowed(k, key=True)
    }
    return {
        "families": families,
        "strata": len(strata),
        "measured": sum(1 for s in strata if "score" in s),
        "not_enough": sum(1 for s in strata if "status" in s),
        "settled_by_the_system_itself": own,
    }


def build(db, cycle_row, now) -> dict:
    """The snapshot record of the cycle at `now` (RECORD above). Reads only."""
    from .. import self_description
    from ..instance import store
    from . import agenda, cycle

    built = self_description.build(
        db, store.database_path(db), now, scope="owner", development=False
    )
    copied = {}
    for section, name in FIELDS:
        field = (built.get(section) or {}).get(name) or {}
        copied[f"{section}.{name}"] = numbers(field.get("value"))
    observing = bool(store.config(db).mcs_observe)
    linked = {}
    for _task, status, _usage in cycle.linked_tasks(db, cycle_row["id"]):
        linked[refs.word(status)] = linked.get(refs.word(status), 0) + 1
    record = {
        "self_description": copied,
        "mcs_observe": observing,
        "cycle": {
            "spent": numbers(cycle.spent_now(db, cycle_row)),
            "agenda": agenda.counts(db),
            "linked": linked,
            "size": size(db),
        },
    }
    if observing:
        record["competence"] = _competence(db, now)
    return record


def day_of(db, cycle_row) -> str:
    """The local date (setting's zone) of the cycle's window start: the snapshot's day."""
    from . import config, window

    tz, _ = window.zone(config.load(db).config.timezone)
    return datetime.fromtimestamp(cycle_row["window_start"], tz).strftime("%Y-%m-%d")


def write(db, cycle_id, day, record, now) -> str:
    """Store the day's row, INSIDE the caller's write transaction: inserted the first time, its record and cycle
    refreshed after; references in it are checked as held in this transaction; rows beyond KEEP go. Returns
    "written" or "refreshed"."""
    from . import cycle

    text = cycle._dumps(refs.held(db, record))
    if (
        db.execute("SELECT 1 FROM sleep_snapshots WHERE day=?", (day,)).fetchone()
        is None
    ):
        db.execute(
            "INSERT INTO sleep_snapshots(day, cycle_id, created_at, record) VALUES(?,?,?,?)",
            (day, cycle_id, now, text),
        )
        done = "written"
    else:
        db.execute(
            "UPDATE sleep_snapshots SET cycle_id=?, created_at=max(created_at, ?), record=? WHERE day=?",
            (cycle_id, now, text, day),
        )
        done = "refreshed"
    db.execute(
        "DELETE FROM sleep_snapshots WHERE day NOT IN (SELECT day FROM sleep_snapshots ORDER BY day DESC "
        "LIMIT ?)",
        (KEEP,),
    )
    return done


def _row(row) -> dict:
    return {
        "day": row[0],
        "cycle": row[1],
        "created_at": row[2],
        "record": json.loads(row[3]),
    }


def listing(db, limit=30) -> list[dict]:
    """The snapshots, newest day first."""
    limit = max(1, min(int(limit), KEEP))
    return [
        _row(r)
        for r in db.execute(
            "SELECT day, cycle_id, created_at, record FROM sleep_snapshots ORDER BY day "
            "DESC LIMIT ?",
            (limit,),
        )
    ]


def get(db, day) -> dict | None:
    row = db.execute(
        "SELECT day, cycle_id, created_at, record FROM sleep_snapshots WHERE day=?",
        (day,),
    ).fetchone()
    return None if row is None else _row(row)


def previous(db, before_day=None) -> dict | None:
    """The newest snapshot of a day before `before_day` (any day when None)."""
    if before_day is None:
        rows = listing(db, 1)
        return rows[0] if rows else None
    row = db.execute(
        "SELECT day, cycle_id, created_at, record FROM sleep_snapshots WHERE day<? ORDER BY day DESC "
        "LIMIT 1",
        (before_day,),
    ).fetchone()
    return None if row is None else _row(row)
