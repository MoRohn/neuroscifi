"""Is the owner using the individual now? (spec section 6). Read only, from records that already exist.

active(db, now) returns the first of these signals that holds, as a fixed word, or None:

  owner_task         a task the owner asked for is queued or running: a web_tasks row that is not finished and
                     that quiet would not hold (background.HELD_SQL: not curiosity, a refresh or a monitor run,
                     unless the owner confirmed or resumed it), and that no sleep cycle submitted
  owner_task_recent  a task the owner asked for was created in the last OWNER_RECENT seconds (5 minutes)
  voice_session      a voice session is open (voice_sessions.status 'active'; the console and the Pocket bridge
                     end the sessions of a process that died when they start, voice.transcripts.end_orphans)
  model_call         a foreground model call in the last MODEL_RECENT seconds (2 minutes): a row of the token ledger
                     (`<db stem>.inference.sqlite`, inference/ledger.py) that carried no background priority and
                     names no task, or names a task quiet would not hold. The ledger is opened read only and never
                     created; a missing or unreadable ledger is no signal (the other three still are)

Nothing here writes, and nothing here starts work.
"""

from __future__ import annotations

from contextlib import closing
import sqlite3

OWNER_RECENT = 300.0
MODEL_RECENT = 120.0
SIGNALS = ("owner_task", "owner_task_recent", "voice_session", "model_call")
_TERMINAL = ("completed", "partial", "failed", "cancelled")
# a task a sleep cycle submitted is never the owner's (sleep_agenda.task_id, indexed)
_NOT_SLEEPS = "id NOT IN (SELECT task_id FROM sleep_agenda WHERE task_id IS NOT NULL)"


def active(db, now) -> str | None:
    """The first foreground signal that holds now (SIGNALS), or None."""
    from .. import background

    open_ = f"status NOT IN ({','.join('?' * len(_TERMINAL))})"
    if db.execute(
        f"SELECT 1 FROM web_tasks WHERE {open_} AND NOT {background.HELD_SQL} AND {_NOT_SLEEPS} LIMIT 1",
        _TERMINAL,
    ).fetchone():
        return "owner_task"
    if db.execute(
        f"SELECT 1 FROM web_tasks WHERE created_at>=? AND NOT {background.HELD_SQL} AND {_NOT_SLEEPS} LIMIT 1",
        (now - OWNER_RECENT,),
    ).fetchone():
        return "owner_task_recent"
    if db.execute(
        "SELECT 1 FROM voice_sessions WHERE status='active' LIMIT 1"
    ).fetchone():
        return "voice_session"
    if _model_call(db, now):
        return "model_call"
    return None


def _model_call(db, now) -> bool:
    """Whether the token ledger beside the individual holds a foreground call since now - MODEL_RECENT."""
    from ..inference.ledger import ledger_path
    from ..resources.policy import db_file

    path = db_file(db)
    if not path:
        return False
    ledger = ledger_path(path)
    if not ledger.exists():
        return False
    try:
        with closing(
            sqlite3.connect(f"file:{ledger}?mode=ro", uri=True, timeout=2)
        ) as led:
            rows = led.execute(
                "SELECT task_id FROM calls WHERE at>=? AND at<=? AND NOT coalesce(priority>0, 0)",
                (now - MODEL_RECENT, now),
            ).fetchall()
    except sqlite3.Error:
        return False
    tasks = {task for (task,) in rows}
    if None in tasks:
        return True
    from .. import background

    for task in tasks:
        row = db.execute(
            f"SELECT {background.HELD_SQL} OR NOT {_NOT_SLEEPS} FROM web_tasks WHERE id=?", (task,)
        ).fetchone()
        if row is None or not row[0]:
            return True
    return False
