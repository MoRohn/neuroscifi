"""What learning time is used for: growth/steps.py's one entry, given the settings (the day's total of sandbox operations
is `trial_operations`, the research tasks of 24 hours `research_tasks`, whether the ways of learning may
change `method_changes`) and the local day, for each of the three callers that have time.

- `period(holder, clock)`: the work of a Rest period, for `run.tick`.
- `cycle(db, cycle_id, step, ...)`: the same process in a learning sub-step of a Sleep cycle (sleep/phases.py), under that
  cycle's own admission. Off unless the owner turned the setting on (`on`); then those sub-steps do this instead.
- `asked(db, clock)`: a request has just ended: what was foreseen in its project is answered. Nothing else, and no step.
- `hourly(db, ...)`: what the hourly pass leaves out, or charges, and `notice`, all it may do for growth: it is no period
  and no cycle, so it holds no step.
"""
from __future__ import annotations

import time

from . import config, period as periods, run

NIGHT = 60.0                                        # seconds one Sleep sub-step may start steps (nervous TRIAL_SECONDS)


def on(db) -> bool:
    """Whether learning goes through the one process."""
    return config.load(db).config.enabled


def _methods(db) -> bool:
    """Whether the ways of learning may change now."""
    cfg = config.load(db).config
    return cfg.enabled and cfg.method_changes


def _advance(db, holder, clock, left, **kw) -> dict:
    from ..growth import process, steps
    from ..sleep import admit as sleep_admit

    def at():
        m = run.moment(clock)
        return process.Clock(m.now, m.mono, m.boot) if m else process.Clock(float(clock()), time.monotonic(), "unknown")
    cfg = config.load(db).config
    return steps.advance(db, holder=holder, clock=at, left=left, cap=cfg.trial_operations,
                         research=cfg.research_tasks, scripted=cfg.scripted, methods=_methods(db), still=lambda: _methods(db),
                         tz=sleep_admit.boundary(db, float(clock()))[2], **kw)


def period(holder: str, clock=time.time):
    def work(db, period_id: str, stop) -> bool:
        out = _advance(db, holder, clock, stop.left, mode="rest", owner_ref=f"period:{period_id}")
        if out["steps"] or out["operations"]:
            periods.spend(db, period_id, holder, seconds=out["seconds"], steps=out["steps"], operations=out["operations"])
        if out["handoffs"]:
            periods.hand_off(db, period_id, holder, "from_sleep")
        return out["left"]
    return work


def cycle(db, cycle_id: str, step: str, *, holder: str, clock, stop, since: float, seconds: float = NIGHT,
          night=None) -> dict:
    """`since`: when the sub-step before this one ended. The opportunities are those of this call and of an earlier try
    of the same sub-step, which died before Sleep wrote its row. `night`: what the cycle allows of a look outside
    (sleep/phases.py); without it none is submitted."""
    from ..growth import steps

    until = time.monotonic() + seconds
    out = _advance(db, holder, clock, lambda: 0.0 if stop() else max(until - time.monotonic(), 0.0), mode="sleep",
                   owner_ref=f"cycle:{cycle_id}", sleep_step=step, seconds=seconds, night=night)
    return out | {"opportunities": sorted({*out["opportunities"], *steps.ended(db, "sleep", since)})}


def asked(db, clock) -> None:
    from ..growth import anticipate

    if on(db):
        anticipate.answer(db, float(clock()))


def _resting(db) -> bool:
    """Whether Rest can give learning its time: on, not in Sleep only, and on a machine whose gaps can be told."""
    cfg = config.load(db).config
    return cfg.enabled and cfg.idle and run.moment() is not None


def hourly(db, clock) -> dict:
    """What nervous.consolidate.background_pass is given: nothing while the setting is off; its housekeeping parts while
    Rest learns; else all its parts, their sandbox operations charged to the day's shared total."""
    from ..nervous import consolidate

    if not on(db):
        return {}
    if _resting(db):
        return {"parts": tuple(p for p in consolidate.PASS_PARTS if p not in consolidate.LEARNING_PARTS)}
    return {"ledger": _ledger(db, clock)}


def _ledger(db, clock):
    from datetime import datetime

    from ..nervous import record
    from ..sleep import admit as sleep_admit

    cap, tz = config.load(db).config.trial_operations, sleep_admit.boundary(db, float(clock()))[2]
    return lambda n: record.charge_trial_day(db, datetime.fromtimestamp(float(clock()), tz).date().isoformat(), n, cap)


def spent_today(db, now: float) -> tuple[str, int]:
    """(the local day, the sandbox operations charged to it), for display."""
    from datetime import datetime

    from ..nervous import record
    from ..sleep import admit as sleep_admit

    day = datetime.fromtimestamp(now, sleep_admit.boundary(db, now)[2]).date().isoformat()
    return day, record.trial_day(db, day)[0]


def notice(db, holder: str, clock) -> None:
    if _resting(db):
        _advance(db, holder, clock, lambda: 0.0, mode="use")
