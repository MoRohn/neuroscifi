"""What the records say of the person's use, for Rest (read only; no new sensing).

`busy(db, db_path, now)` is the first of WORDS that holds now, or None. The first four are Sleep's own signals
(sleep/foreground.py) with two differences: a model call counts from when it ended, so one longer than the grace is
seen, and a row dated after `now` (the clock went back) is no signal, so it cannot hold Rest until the clock has caught
up. `in_flight` is a call that has not ended (presence/activity.py), `waiting_input` a question of an action that waits
for its answer.

`events(db, db_path, now, since)` lists the last genuine events as (person, modality, at); person None where the record
does not say whose it was. Background work, Sleep's tasks and the system's own calls are none of the person's.

Unreadable: the ledger or the folder of running calls is there and cannot be read. The caller refuses.
"""
from __future__ import annotations

from contextlib import closing
import os
from pathlib import Path
import sqlite3

WORDS = ("owner_task", "owner_task_recent", "voice_session", "model_call", "in_flight", "waiting_input")
RUNNING = ("owner_task", "voice_session", "in_flight")     # the person's use goes on: the gap has not begun
WAITING_FRESH = 600.0
LONGEST_CALL = 3600.0
_MODALITY = {"voice": "voice", "pocket-voice": "voice", "pocket": "pocket", "mcp": "tool"}


class Unreadable(Exception):
    pass


def _owners() -> str:
    """SQL: a web_tasks row that is the person's own."""
    from .. import background
    from ..sleep import foreground

    return f"NOT {background.HELD_SQL} AND {foreground._NOT_SLEEPS}"


def _persons_call(db, task, purpose) -> bool:
    from ..sleep import foreground

    if task is None:
        # (conversation_replay: conversation's own slow pass, dialogue/learn.py)
        return str(purpose).split(":")[0] not in foreground.SYSTEM_PURPOSES | {"conversation_replay"}
    row = db.execute(f"SELECT {_owners()} FROM web_tasks WHERE id=?", (task,)).fetchone()
    return row is None or bool(row[0])


def _last_call(db, db_path, now, since) -> float | None:
    """When the person's last model call that ended by `now` and after `since` ended."""
    from ..inference.ledger import ledger_path

    ledger = ledger_path(db_path)
    if not ledger.exists():
        return None
    try:
        with closing(sqlite3.connect(Path(ledger).as_uri() + "?mode=ro", uri=True, timeout=2)) as led:
            rows = led.execute(
                "SELECT task_id, purpose, max(at + coalesce(latency_ms, 0) / 1000.0) AS ended FROM calls WHERE at>=? "
                "AND at + coalesce(latency_ms, 0) / 1000.0 BETWEEN ? AND ? AND NOT coalesce(priority>0, 0) "
                "GROUP BY task_id, purpose ORDER BY ended DESC", (since - LONGEST_CALL, since, now)).fetchall()
    except sqlite3.Error as exc:
        raise Unreadable("the token ledger") from exc
    return next((ended for task, purpose, ended in rows if _persons_call(db, task, purpose)), None)


def _in_flight(db, db_path, now) -> bool:
    from ..presence import activity

    try:
        os.listdir(f"{db_path}.resources")          # (activity.remote passes over a folder it cannot list)
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise Unreadable("the folder of running calls") from exc
    return any(entry["priority"] != "background" and _persons_call(db, entry["task_id"], entry["purpose"])
               for entry in (*activity.snapshot(), *activity.remote(db_path, now)))


def busy(db, db_path, now) -> str | None:
    from ..nervous.intake import ACTION_SCOPE
    from ..sleep import foreground

    running = foreground.active(db, now, recent=False)
    if running == "owner_task":
        return running
    if db.execute(f"SELECT 1 FROM web_tasks WHERE created_at BETWEEN ? AND ? AND {_owners()} LIMIT 1",
                  (now - foreground.OWNER_RECENT, now)).fetchone():
        return "owner_task_recent"
    if running and db.execute("SELECT 1 FROM voice_sessions WHERE status='active' AND updated_at BETWEEN ? AND ? "
                              "LIMIT 1", (now - foreground.VOICE_FRESH, now)).fetchone():
        return running
    if _last_call(db, db_path, now, now - foreground.MODEL_RECENT) is not None:
        return "model_call"
    if _in_flight(db, db_path, now):
        return "in_flight"
    if db.execute("SELECT 1 FROM pending WHERE resolved_at IS NULL AND substr(scope, 1, ?)=? AND created_at BETWEEN ? "
                  "AND ? LIMIT 1", (len(ACTION_SCOPE), ACTION_SCOPE, now - WAITING_FRESH, now)).fetchone():
        return "waiting_input"
    return None


def events(db, db_path, now, since) -> list[tuple]:
    span = (since, now)
    out = []
    for origin, family, asked, ended in db.execute(
            "SELECT origin, family, max(CASE WHEN created_at<=? THEN created_at END), "
            "max(CASE WHEN finished_at<=? THEN finished_at END) FROM web_tasks WHERE (created_at BETWEEN ? AND ? "
            f"OR finished_at BETWEEN ? AND ?) AND {_owners()} GROUP BY origin, family", (now, now, *span, *span)):
        out += [(family or "owner", _MODALITY.get(origin, "typed"), at) for at in (asked, ended) if at is not None]
    out += [(person, _MODALITY.get(surface, "typed"), at) for person, surface, at in db.execute(
        "SELECT person, surface, max(at) FROM dialogue_turns WHERE at BETWEEN ? AND ? GROUP BY person, surface", span)]
    (voice,) = db.execute("SELECT max(coalesce(ended_at, updated_at)) FROM voice_sessions "
                          "WHERE coalesce(ended_at, updated_at) BETWEEN ? AND ?", span).fetchone()
    call = _last_call(db, db_path, now, since)
    return out + [(None, modality, at) for modality, at in (("voice", voice), ("tool", call)) if at is not None]
