"""May Rest work now? One function for opening a period and for going on with one.

admit(db, db_path, m, *, need) answers with the FIRST refusal in the order of REFUSALS, or none:

  rest_off, settings_unreadable, idle_off   the owner's setting (idle_off: learning in Sleep only)
  period_open         need "entry": a period is open, here or in another worker
  sleep_open, sleep_due, sleep_stopped      Sleep has priority: a cycle is open, its window is, or the owner stopped
                      it, or its budget was spent, inside this window (sleep.admit.boundary)
  quiet               background.allowed(db, "rest.period")
  uncertain           the machine was not watched without a break (suspended, restarted, the watching stopped, the clock
                      moved), or a signal cannot be read
  owner_task ... waiting_input              the person is using the individual (rest.signals.busy)
  gap_short           need "entry": the gap is shorter than rest.timing's plan asks; a period: something happened since it
                      opened
  audio, pressure     resources.policy.background_gate, as Sleep asks it
  writes_paused       store.write_allowed: disk space, the journal, and a machine over its owner's temperature limit
  budget_spent        both of Rest's own daily limits are used up (each one is asked again where it is charged)
  no_time             less than the reserve is left before Sleep's next window
  admit_error         any exception while asking: it refuses, it never propagates

An answer grants time and nothing else: what a step may do is asked where it does it.
"""
from __future__ import annotations

from datetime import datetime
import logging
from typing import NamedTuple

from . import config, observe, period, signals, timing

log = logging.getLogger(__name__)

REFUSALS = ("rest_off", "settings_unreadable", "idle_off", "period_open", "sleep_open", "sleep_due", "sleep_stopped",
            "quiet", "uncertain", *signals.WORDS, "gap_short", "audio", "pressure", "writes_paused", "budget_spent",
            "no_time", "admit_error")
ENTRY = "entry"                                     # or the id of the open period
RESERVE = 60.0                                      # kept for a checkpoint before Sleep's window
SLACK = 5.0                                         # two clocks read one after the other


class Answer(NamedTuple):
    refusal: str | None
    gap: float = 0.0
    horizon: float = 0.0                            # what a step may take now, the reserve kept back
    plan: timing.Plan | None = None                 # need "entry": how long to wait, and why


def needed(cfg) -> float:
    """The gap that opens a period, in seconds, where a person's own timing is not used."""
    return 60.0 * cfg.gap_minutes


def admit(db, db_path, m, *, need) -> Answer:
    try:
        return _admit(db, db_path, m, need)
    except Exception as exc:  # noqa: BLE001 - an exception refuses; its type is logged, never its message
        log.warning("rest admission failed (%s); it refuses", type(exc).__name__)
        return Answer("admit_error")


def _admit(db, db_path, m, need) -> Answer:
    from .. import background
    from ..growth import budgets
    from ..instance import store
    from ..nervous import record
    from ..resources import policy
    from ..sleep import admit as sleep_admit

    loaded = config.load(db)
    cfg = loaded.config
    if loaded.problem:
        return Answer("settings_unreadable")
    if not cfg.enabled:
        return Answer("rest_off")
    if not cfg.idle:
        return Answer("idle_off")
    held = period.current(db)
    if need == ENTRY and held is not None:
        return Answer("period_open")
    word, coming, tz = sleep_admit.boundary(db, m.now)
    if word is not None:
        return Answer(word)
    if not background.allowed(db, "rest.period")[0]:
        return Answer("quiet")
    seen = observe.watch(db)
    if seen is None or seen["uncertain"] or seen["boot"] != m.boot:
        return Answer("uncertain")
    gap = m.mono - seen["gap_mono"]
    try:
        word = signals.busy(db, db_path, m.now)
    except signals.Unreadable:
        word = "uncertain"
    if word is not None:
        return Answer(word, gap)
    plan = None
    if need == ENTRY:
        plan = timing.plan(db, cfg, m, gap, tz)
        counted = plan.horizon
    elif held["entry"] == "personal":               # looked at again as the gap grows
        again = timing.plan(db, cfg, m, gap, tz)
        counted = again.horizon if again.entry == "personal" else timing.floor(cfg)
    else:
        counted = timing.delay(cfg, held["entry"]).horizon
    if gap < (plan.wait if plan else held["gap_seconds"] - SLACK):
        return Answer("gap_short", gap, 0.0, plan)
    gate = policy.background_gate(db_path)
    if not gate["allowed"]:
        return Answer("audio" if gate.get("why") == "audio" else "pressure", gap)
    if not store.write_allowed(db, db_path)[0]:
        return Answer("writes_paused", gap)
    today = datetime.fromtimestamp(m.now, tz).date().isoformat()
    if record.trial_day(db, today)[0] >= cfg.trial_operations and budgets.day(db, today)[0] >= cfg.research_tasks:
        return Answer("budget_spent", gap)
    left = min(counted, counted if coming is None else coming - m.now) - RESERVE
    return Answer(None if left > 0 else "no_time", gap, max(left, 0.0), plan)
