"""Is the owner using the individual now? (spec section 6). Read only, from records that already exist.

active(db, now, *, recent=True) returns the first of these signals that holds, as a fixed word, or None (with
recent=False, for the owner's manual start, the two "recent" rules are not asked: owner_task_recent, model_call):

  owner_task         a task the owner asked for is queued or running: a web_tasks row that is not finished and
                     that quiet would not hold (background.HELD_SQL: not curiosity, a refresh or a monitor run,
                     unless the owner confirmed or resumed it), and that no sleep cycle submitted
  owner_task_recent  a task the owner asked for was created in the last OWNER_RECENT seconds (5 minutes)
  voice_session      a voice session is open: voice_sessions.status 'active' and updated in the last VOICE_FRESH
                     seconds (10 minutes; a session of a process that died stays 'active' until the console or the
                     Pocket bridge starts again, voice.transcripts.end_orphans, so an old one is not the owner)
  model_call         a foreground model call in the last MODEL_RECENT seconds (2 minutes): a row of the token ledger
                     (`<db stem>.inference.sqlite`, inference/ledger.py) that carried no background priority, and
                     names a task quiet would not hold and no sleep cycle submitted, or names no task and has a
                     purpose outside SYSTEM_PURPOSES. The ledger is opened read only and never created; a missing or
                     unreadable ledger is no signal (the other three still are)

SYSTEM_PURPOSES: the calls that carry no task id and no priority even when the system makes them on its own (found
by reading every gateway caller; background_priority is 0, "not sent", unless set up):
  research_kind      kind_choice.choose, asked by orchestrator.submit for EVERY submission without a kind, the
                     tick's curiosity, refresh and monitor submissions included; its row names no task because the
                     task does not exist yet, and it sends no priority
  memory_embed, memory_query, memory_rerank, memory_pair
                     semantic.py's embed and rerank calls: their gateways are built with no task id and an
                     embed/rerank row never records a priority (Gateway._memory_call), so a background task's
                     consolidation or recall reads as nobody's
  presence_meaning, presence_expression
                     the open console asks how its entity may express a task (presence/expression.py), background
                     tasks included; nobody asked for these calls
For the owner these calls happen inside a task the owner asked for (owner_task, owner_task_recent see it). A purpose
suffixed ":repair" (Gateway.structured's second try) is read by its base. Every other call with no task id (cli_ask,
presence_scene, a health probe, setup_probe, a phrased reflection or knowledge change the owner asked for) is the
owner's. Sleep itself makes no model call (its budgets allow none).

Nothing here writes, and nothing here starts work.
"""

from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3

OWNER_RECENT = 300.0
MODEL_RECENT = 120.0
VOICE_FRESH = 600.0
SYSTEM_PURPOSES = frozenset({"research_kind", "memory_embed", "memory_query", "memory_rerank", "memory_pair",
                             "presence_meaning", "presence_expression"})
SIGNALS = ("owner_task", "owner_task_recent", "voice_session", "model_call")
_TERMINAL = ("completed", "partial", "failed", "cancelled")
# a task a sleep cycle submitted is never the owner's (sleep_agenda.task_id, indexed)
_NOT_SLEEPS = "id NOT IN (SELECT task_id FROM sleep_agenda WHERE task_id IS NOT NULL)"


def active(db, now, *, recent: bool = True) -> str | None:
    """The first foreground signal that holds now (SIGNALS), or None. `recent`=False skips owner_task_recent and
    model_call (spec 16.16: the owner's manual start)."""
    from .. import background

    open_ = f"status NOT IN ({','.join('?' * len(_TERMINAL))})"
    if db.execute(
        f"SELECT 1 FROM web_tasks WHERE {open_} AND NOT {background.HELD_SQL} AND {_NOT_SLEEPS} LIMIT 1",
        _TERMINAL,
    ).fetchone():
        return "owner_task"
    if recent and db.execute(
        f"SELECT 1 FROM web_tasks WHERE created_at>=? AND NOT {background.HELD_SQL} AND {_NOT_SLEEPS} LIMIT 1",
        (now - OWNER_RECENT,),
    ).fetchone():
        return "owner_task_recent"
    if db.execute(
        "SELECT 1 FROM voice_sessions WHERE status='active' AND updated_at>=? LIMIT 1", (now - VOICE_FRESH,)
    ).fetchone():
        return "voice_session"
    if recent and _model_call(db, now):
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
    try:  # a URI built by pathlib: a "#", "?" or "%" in the path is escaped, never read as the URI's own (L2)
        with closing(
            sqlite3.connect(Path(ledger).resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
        ) as led:
            rows = led.execute(
                "SELECT task_id, purpose FROM calls WHERE at>=? AND at<=? AND NOT coalesce(priority>0, 0)",
                (now - MODEL_RECENT, now),
            ).fetchall()
    except sqlite3.Error:
        return False
    if any(task is None and str(purpose).split(":")[0] not in SYSTEM_PURPOSES for task, purpose in rows):
        return True
    tasks = {task for task, _ in rows if task is not None}
    from .. import background

    for task in tasks:
        row = db.execute(
            f"SELECT {background.HELD_SQL} OR NOT {_NOT_SLEEPS} FROM web_tasks WHERE id=?", (task,)
        ).fetchone()
        if row is None or not row[0]:
            return True
    return False
