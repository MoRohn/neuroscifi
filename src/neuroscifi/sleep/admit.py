"""May sleep work now? One function for every question a cycle asks (spec section 6), and the stop check of the
research tasks a cycle submitted (spec section 5, "Outside the window").

admit(db, now, *, need) returns None when the work may go on, else the FIRST refusal, as a fixed word, in this
order:

  1. sleep_off       the `sleep` setting is off (a damaged row reads as off: config.load)
  2. no_window       need "window": no scheduled window is open now
     window_over     need a cycle id: the cycle's window, or its duration cap, is over (or no open cycle has the id)
                     (need "manual", the owner's "sleep now", is the grant itself: no window is asked for)
  3. quiet           background.allowed(db, "sleep.cycle"): the owner's quiet holds cognition
  4. owner_task, owner_task_recent, voice_session, model_call
                     foreground.active: the owner is using the individual (its own word). For need "manual" and
                     for a manual cycle's own slices, owner_task_recent and model_call are not asked (16.16: the
                     owner's "sleep now" is the explicit word; a live owner task and a voice session still refuse)
  5. audio, pressure policy.background_gate(record=True): audio is active; or memory pressure or the forecast
  6. writes_paused   store.write_allowed: instance regulation pauses writes
  7. budget_spent    need a cycle id: one of the cycle's budgets is spent (cycle.over)
  admit_error        any exception while asking: it refuses, it never propagates

task_may_run(db, task_id, now) is asked by a research task at its existing stop check (orchestrator._Run.check). One
indexed lookup through sleep_agenda.task_id: a task no cycle linked is not affected and reads nothing else. A linked
task may run while its cycle is `running` or `yielding` (yielding submits nothing new; a running task stays under the
worker's existing arbitration) and inside the cycle's window and duration cap, and no cancel is pending on its cycle
(the owner's cancel, or sleep turned off, stops it at once: sleep_closing); otherwise the stop reads as a cancel
request, with one of the words of TASK_STOPS.
"""

from __future__ import annotations

import logging

from . import config, window

log = logging.getLogger(__name__)

REFUSALS = (
    "sleep_off",
    "no_window",
    "window_over",
    "quiet",
    "owner_task",
    "owner_task_recent",
    "voice_session",
    "model_call",
    "audio",
    "pressure",
    "writes_paused",
    "budget_spent",
    "admit_error",
)
NEEDS = ("window", "manual")  # or the id of an open cycle
TASK_STOPS = ("sleep_window_over", "sleep_paused", "sleep_closing", "sleep_closed")


def admit(db, now, *, need, record=True) -> str | None:
    """None when sleep may work now for `need` ("window": open a scheduled cycle; "manual": the owner's "sleep now";
    a cycle id: go on with that open cycle), else the first refusal (REFUSALS). Never raises. `record` False: the
    background gate records nothing (policy.background_gate(record=False), as a display reads it: sleep/view.py)."""
    try:
        return _admit(db, now, need, record)
    except Exception as exc:  # noqa: BLE001 - an exception refuses; its type is logged, never its message
        log.warning("sleep admission failed (%s); it refuses", type(exc).__name__)
        return "admit_error"


def _admit(db, now, need, record) -> str | None:
    from .. import background
    from ..instance import store
    from ..resources import policy
    from . import cycle, foreground

    cfg = config.load(db).config
    if not cfg.enabled:
        return "sleep_off"
    row = None
    if need == "window":
        tz, _ = window.zone(cfg.timezone)
        if (
            window.open_at(cfg.schedule, tz, now, not_before=cycle.last_end(db, now))
            is None
        ):
            return "no_window"
    elif need != "manual":
        row = cycle.get(db, need)
        if row is None or row["state"] not in cycle.OPEN or cycle.ends(row) <= now:
            return "window_over"
        if now < row["window_start"]:
            return "window_over"
    if not background.allowed(db, "sleep.cycle")[0]:
        return "quiet"
    manual = need == "manual" or (row is not None and row["trigger"] == "manual")
    signal = foreground.active(db, now, recent=not manual)
    if signal is not None:
        return signal
    gate = policy.background_gate(policy.db_file(db), record=record)
    if not gate["allowed"]:
        return "audio" if gate.get("why") == "audio" else "pressure"
    if not store.write_allowed(db)[0]:
        return "writes_paused"
    if row is not None and cycle.over(row["budget"], cycle.spent_now(db, row)):
        return "budget_spent"
    return None


STOPPED = ("cancelled", "wake", "budget_spent")  # close reasons after which the rest of the cycle's window stays quiet


def boundary(db, now) -> tuple:
    """What Sleep says to Rest (rest/admit.py), read only: (word, start, zone). `word` is "sleep_open" while a cycle is
    open, a paused one included; "sleep_due" while Sleep is on and a window it has not used is open; "sleep_stopped"
    inside the window of a cycle that the owner ended or that spent its budget; else None. `start` is when the next
    window opens (None: Sleep is off or has no window), `zone` the time zone of the local day."""
    from . import cycle

    cfg = config.load(db).config
    tz, _ = window.zone(cfg.timezone)
    word = coming = None
    if db.execute(f"SELECT 1 FROM sleep_cycles WHERE state IN ({','.join('?' * len(cycle.OPEN))})",
                  tuple(cycle.OPEN)).fetchone():
        word = "sleep_open"
    if cfg.enabled:
        last = cycle.last_end(db, now)
        if word is None and window.open_at(cfg.schedule, tz, now, not_before=last) is not None:
            word = "sleep_due"
        coming = window.next_window(cfg.schedule, tz, now, not_before=last)
    if word is None:
        row = db.execute("SELECT close_reason, window_start, window_end FROM sleep_cycles WHERE opened_at<=? "
                         "ORDER BY opened_at DESC, rowid DESC LIMIT 1", (now,)).fetchone()
        if row is not None and row[0] in STOPPED and row[1] <= now < row[2]:
            word = "sleep_stopped"
    return word, None if coming is None else coming.start, tz


def task_may_run(db, task_id, now) -> tuple[bool, str | None]:
    """(True, None) when the task may go on; (False, word of TASK_STOPS) when the cycle that submitted it no longer
    lets it run. One indexed lookup (sleep_agenda.task_id, then the cycle by its primary key)."""
    row = db.execute(
        "SELECT c.state, c.request, c.window_start, min(c.window_end, c.opened_at + 60.0 * "
        "coalesce(json_extract(c.budget,'$.duration_minutes'), (c.window_end - c.opened_at) / 60.0)) "
        "FROM sleep_agenda a JOIN sleep_cycles c ON c.id = a.last_cycle WHERE a.task_id = ? "
        "ORDER BY a.updated_at DESC LIMIT 1",
        (task_id,),
    ).fetchone()
    if row is None:
        return True, None
    state, request, start, end = row
    if state in ("completed", "cancelled", "missed"):
        return False, "sleep_closed"
    if state == "closing" or request == "cancel":  # S1R_SECURITY_1 M1: a pending cancel (or sleep off) stops it now
        return False, "sleep_closing"
    if state == "paused":
        return False, "sleep_paused"
    if not start <= now < end:
        return False, "sleep_window_over"
    return True, None
