"""What Rest is doing and what it knows of your time, as data for `nsf rest` and the console, with the sentences both
use. Read only."""
from __future__ import annotations

from datetime import datetime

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
    "": "from your own gaps, whose forecasts came true often enough",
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
    "sleep_only": "you chose learning during Sleep only",
}
# the card has no terminal: these three words' sentences above name a command or a thing the page does not say
CARD_WHY = {
    "settings_unreadable": "its settings cannot be read, so it is off; turning Rest on writes new ones",
    "writes_paused": "saving is paused for now",
}
SLEEP_ONLY = "It learns only during Sleep, not while you are away."
CARD_GRANT = "It waits until you allow the place."          # growth/view.WHY["grant"] without its command
DAMAGED = "Your saved Rest settings could not be read, so Rest is off. Turning it on writes new ones."


def looks_again(seconds: float) -> str:
    return f"It looks again in about {max(round(seconds / 60), 1)} minutes."


def open_period(held: dict, tz) -> str:
    return (f"Open period: since {datetime.fromtimestamp(held['opened_at'], tz):%H:%M}, "
            f"{held['spent'].get('steps', 0)} learning steps done.")


def summary_line(out: dict) -> str:
    """`summary`'s first sentence."""
    if not out["periods"] and not out["learned"] and not out["left"]:
        return f"Nothing to report: Rest has not run in the last {out['days']} days."
    return (f"In the last {out['days']} days Rest ran {out['periods']} time{'s' if out['periods'] != 1 else ''}, "
            f"with {out['steps']} learning step{'s' if out['steps'] != 1 else ''}.")


def person_name(name: str) -> str:
    return "You" if name == "owner" else f"A family member ({name})"


def timing_lines(out: dict) -> list[str]:
    """`people`'s sentences."""
    lines = ["Timing is on: your machine keeps when each break began and ended, to the nearest 5 minutes, and the exact "
             "time you last used each way of reaching your Neuro agent." if out["on"] else
             "Timing is off: no new break is recorded, and Rest waits a fixed time. The time you last did something is "
             "still kept while Rest is on."]
    if not out["people"]:
        lines.append("Nothing is kept about your breaks yet.")
    for p in out["people"]:
        kept = (f"{p['returns']} break{'s' if p['returns'] != 1 else ''} you came back from"
                f" and {p['censored']} that could not be watched to the end")
        if p["status"] == "personal":
            lines.append(f"{person_name(p['person'])}: it uses your own breaks ({kept}).")
        else:
            lines.append(f"{person_name(p['person'])}: it waits {out['gap_minutes']} minutes, because "
                         f"{TIMING.get(p['reason'], 'a plain delay is used')}. Kept: {kept}.")
    return lines


def methods_lines(cfg) -> list[str]:
    """Whether the ways of learning may change, what that covers, and how to take a change back."""
    if not cfg.method_changes:
        return ["Trying other ways of learning is off: your Neuro agent learns in the ways it has now. It is off unless "
                "you turn it on.",
                "A way it changed before stays in use until you take it back, or until it fails later and is taken "
                "back by itself: nsf growth methods shows them.",
                "To let it try others: nsf rest methods on"]
    lines = ["Your Neuro agent may now try other ways of learning, while Rest or Sleep gives it time.",
             "It can change: which need it works on first, which skills it builds a new one from, how it tries a new "
             "skill, when it checks one again, and which step it does next. It only picks from ways that are built in, "
             "and keeps another one only when that did better when checked against your own past requests.",
             "It cannot change: what it may do or reach, how much it may try in a day, how good a skill must be, or how "
             "that is checked.",
             "To see what changed: nsf growth methods. To take a change back, for good: nsf learned undo ID.",
             "To stop this: nsf rest methods off"]
    return lines if cfg.enabled else [*lines, "Rest is off, so nothing is tried until you turn it on: nsf rest on"]


def card(db, now: float, m) -> dict:
    """The console's Rest card: `record` and growth's listing, in sentences. {on, sleep_only, mode, problem, state, ran,
    groups, timing}. Read only."""
    from ..growth import store as growth_store, view as growth
    from ..sleep import admit as sleep_admit

    loaded, rec = config.load(db), record(db, now, m)
    cfg, tz = loaded.config, sleep_admit.boundary(db, now)[2]
    held = period.current(db)
    state = [f"Rest is {'on' if cfg.enabled else 'off'}."]
    sleep_only = cfg.enabled and not cfg.idle
    if sleep_only:
        state.append(SLEEP_ONLY)
    elif cfg.enabled:
        why = rec["reason"]
        state.append("It is resting now." if why is None else f"It is not resting now: {CARD_WHY.get(why, WHY[why])}.")
        if why == "nothing_to_do":
            state.append(looks_again(rec["next_check"]))
        if held:
            state.append(open_period(held, tz))
        plan = timing.plan(db, cfg, m, rec["gap_seconds"], tz) if m else timing.delay(cfg, "unwatched")
        state.append(f"It waits {round(plan.wait / 60)} minutes: {TIMING.get(plan.reason, 'a plain delay')}.")
    ran = [summary_line(summary(db, now))]
    last = period.periods(db, 1)
    if last:
        ran.append(f"It last ran on {datetime.fromtimestamp(last[0]['opened_at'], tz):%a %d %b at %H:%M}.")
    shown = growth.listing(db)
    for item in shown:
        source = growth_store.get(db, item["id"])["source"]
        item["because"] = f"Noticed because {growth.NEEDS[source]}."
        if item["reason"] == "grant":
            item["why"] = CARD_GRANT
    groups = [{"group": group, "heading": heading.rstrip(":"),
               "items": [{k: i[k] for k in ("id", "words", "because", "why", "undo")} for i in found]}
              for group, heading in growth.GROUPS if (found := [i for i in shown if i["group"] == group])]
    kept = people(db, now)
    timed = None
    if cfg.enabled or kept["people"]:
        lines = timing_lines(kept)
        if not cfg.enabled:
            lines[0] = "Rest is off, so no new break is recorded."
        others = any(p["person"] != "owner" for p in kept["people"])
        timed = {"on": kept["on"], "lines": lines,
                 "forget": ["owner", "all"] if others else ["owner"] if kept["people"] else []}
    return {"on": cfg.enabled, "sleep_only": sleep_only, "mode": rec["mode"], "problem": DAMAGED if loaded.problem else None, "state": state,
            "ran": ran, "groups": groups, "timing": timed}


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
