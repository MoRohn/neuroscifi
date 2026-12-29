"""What Rest is doing and what it knows of your time, as data for `nsf rest` and the console, with the sentences both
use. Read only."""
from __future__ import annotations

from ..instance import store
from . import config, observe, period, run, timing
from .admit import ENTRY, REFUSALS, admit

SUMMARY_DAYS = 7
WHY = {                                             # admit.REFUSALS, and what only a display has to tell apart
    "rest_off": "Rest is off",
    "settings_unreadable": "its settings cannot be read, so it is off; `nsf rest on` writes new ones",
    "idle_off": "learning is set to happen in Sleep only",
    "period_open": "a period is open already",
    "sleep_open": "a sleep cycle is open",
    "sleep_due": "Sleep's window is open, and Sleep goes first",
    "sleep_stopped": "tonight's sleep cycle was stopped or spent its budget, and Rest does not make up for it",
    "quiet": "quiet is on",
    "uncertain": "your machine has not been watched without a break: it was suspended or restarted, no research worker "
                 "is running, or Rest was only just turned on",
    "owner_task": "a task you asked for is running",
    "owner_task_recent": "you asked for a task in the last 5 minutes",
    "voice_session": "a voice session is open",
    "model_call": "the local model answered you in the last 2 minutes",
    "in_flight": "the local model is answering now",
    "waiting_input": "a task is waiting for your answer",
    "gap_short": "you have not been away long enough yet",
    "audio": "audio is playing or recording",
    "pressure": "your machine is busy or short of memory",
    "writes_paused": "writes are paused (see: nsf regulation)",
    "budget_spent": "today's allowance is used up",
    "no_time": "too little time is left before Sleep's window",
    "admit_error": "the check could not be made",
    "unsupported": "this machine does not say when it was suspended, and Rest does not guess",
    "nothing_to_do": "the last period found nothing useful to do",
    "ready": "nothing stands in the way: it starts at the research worker's next turn",
}
TIMING = {                                          # timing.REASONS; "" is a person's own, proven timing
    "": "from your own gaps, whose forecasts came true",
    "fixed": "the delay you set",
    "thin_history": "too few of your own gaps are known yet",
    "no_better_than_base": "your own gaps say no more than a plain average does",
    "unreliable": "forecasts from your own gaps did not come true often enough",
    "early_returns": "you came back sooner than forecast too often",
    "drift": "your habits changed lately",
    "scripted": "this is a test profile",
    "unwatched": "this gap was not watched from its start",
}
CLOSED = {
    "no_work": "it found nothing more to do", "no_time": "one pass by hand leaves no period open",
    "lost": "the watch was broken", "rest_off": "Rest is off",
}
def refusal(db, loaded, held, m) -> tuple[str | None, float]:
    """(why it is not resting now, None when it is; the seconds until it looks again, 0 when that is not known)."""
    if m is None:
        cfg = loaded.config
        return ("settings_unreadable" if loaded.problem else "rest_off" if not cfg.enabled else
                "unsupported" if cfg.idle else "idle_off"), 0.0
    path = store.database_path(db)
    word = admit(db, path, m, need=held["id"] if held else ENTRY).refusal
    seen = observe.watch(db)
    unsure = word is None or REFUSALS.index(word) > REFUSALS.index("uncertain")
    if unsure and seen is not None and run._broken(db, path, seen, m):
        return "uncertain", 0.0
    if word is not None or held:
        return word, 0.0
    wait = max(seen["next_mono"] - m.mono, 0.0)
    return ("nothing_to_do" if wait and seen["backoff"] else "ready"), wait


def record(db, now: float, m) -> dict:
    """The Rest card's figures. `m`: run.moment's reading of this machine's clocks, None where it cannot be read."""
    from ..growth import queue, view as growth
    from ..sleep import admit as sleep_admit

    loaded, held = config.load(db), period.current(db)
    cfg, tz = loaded.config, sleep_admit.boundary(db, now)[2]
    why, wait = refusal(db, loaded, held, m)
    seen = observe.watch(db)
    gap = m.mono - seen["gap_mono"] if m and seen and seen["boot"] == m.boot else 0.0
    plan = timing.plan(db, cfg, m, gap, tz) if m else timing.delay(cfg, "unwatched")
    shown = growth.listing(db)
    leased = [s for s in queue.steps(db, state="leased")] if shown else []
    mode = "off" if not cfg.enabled else "resting" if why is None else "sleeping" if why == "sleep_open" else "waiting"
    return {"mode": mode, "reason": why, "entry": plan.entry, "gap_seconds": round(gap),
            "horizon_seconds": round(plan.horizon), "calibrated": plan.entry == "personal", "checks": plan.reason,
            "period": held and {k: held[k] for k in ("id", "opened_at", "entry", "spent")},
            "step": leased[0]["kind"] if leased else None, "next_check": round(wait),
            "changed": growth.since(db, now - 86400.0, now),
            "evidence": {group: sum(i["group"] == group for i in shown) for group, _ in growth.GROUPS},
            "questions": [], "undo": [i["id"] for i in shown if i["undo"]]}


def summary(db, now: float) -> dict:
    """The last SUMMARY_DAYS days of Rest periods, and what the learning process did in them."""
    from ..growth import view as growth

    start = now - SUMMARY_DAYS * 86400.0
    periods = [p for p in period.periods(db) if p["opened_at"] > start]
    return {"days": SUMMARY_DAYS, "periods": len(periods),
            "steps": sum(p["spent"].get("steps", 0) for p in periods),
            "operations": sum(p["spent"].get("operations", 0) for p in periods),
            "learned": [i for i in growth.since(db, start, now) if i["word"] == "learned"],
            "left": sum(i["n"] for i in growth.since(db, start, now) if i["word"] == "left")}


def people(db, now: float) -> dict:
    """What is kept of each person's breaks and what it is used for."""
    from ..sleep import admit as sleep_admit

    cfg, tz = config.load(db).config, sleep_admit.boundary(db, now)[2]
    return {"on": cfg.observe, "mode": cfg.mode, "gap_minutes": cfg.gap_minutes,
            "people": timing.report(db, cfg, now, tz) if observe.present(db) else []}
