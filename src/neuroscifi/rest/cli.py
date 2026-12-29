"""`nsf rest`: the owner's switch for Rest, and what it is doing, in plain words.

    nsf rest on | off     turn Rest on or off. Only the `rest` settings row is written; the other settings in it stay.
                          `on` also gives learning its gaps back where it was set to Sleep only. An open period ends
                          at the research worker's next turn after `off`
    nsf rest status       on or off, why it is not resting now, the open period, today's trial allowance, the timing
    nsf rest tick         one pass by hand (the research worker makes one on every turn of its loop)

Plain words; --json prints one object. Exit status: 0 done, 2 refused, with one line on stderr. A fixed word that says
why follows its sentence in parentheses, for scripts. `status` writes nothing, and nothing here calls a model.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
import json
import sys
import time

from ..instance import store
from ..instance.errors import InstanceError
from . import config, observe, period, run, timing, work
from .admit import ENTRY, REFUSALS, admit

BY = "owner:cli"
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
_now = time.time


class Refused(Exception):
    pass


def _because(word: str) -> str:
    return f"{WHY.get(word) or CLOSED.get(word) or 'it was refused'} ({word})"


# ---- the switch ------------------------------------------------------------------------------------------------------

def _switch(on: bool):
    def command(db, args, now):
        loaded = config.load(db)
        cfg = replace(loaded.config, enabled=on, idle=on or loaded.config.idle)
        word = "on" if on else "off"
        if loaded.problem is None and cfg == loaded.config:
            return {"on": on, "changed": False}, [f"Rest is already {word}."]
        held = period.current(db)
        with store.write(db):
            config.write_row(db, cfg, now, by=BY)
        lines = [f"Rest is {word}."]
        if loaded.problem:
            lines.append("The old settings could not be read; the defaults are used.")
        if on:
            lines.append(f"It starts once you have been away for {cfg.gap_minutes} minutes, while the research worker "
                         "runs, and stops when you are back.")
        elif held:
            lines.append("The open period ends at the research worker's next turn.")
        return {"on": on, "changed": True}, lines
    return command


# ---- status ----------------------------------------------------------------------------------------------------------

def _why(db, loaded, held, m) -> tuple[str | None, float]:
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


def _cmd_status(db, args, now):
    from ..sleep import admit as sleep_admit

    loaded, held, m = config.load(db), period.current(db), run.moment(_now)
    cfg, tz = loaded.config, sleep_admit.boundary(db, now)[2]
    why, wait = _why(db, loaded, held, m)
    seen = observe.watch(db)
    gap = m.mono - seen["gap_mono"] if m and seen and seen["boot"] == m.boot else 0.0
    plan = timing.plan(db, cfg, m, gap, tz) if m else timing.delay(cfg, "unwatched")
    day, used = work.spent_today(db, now)
    out = {"on": cfg.enabled, "settings_problem": loaded.problem, "resting": why is None, "why": why,
           "next_check_seconds": round(wait),
           "period": held and {k: held[k] for k in ("id", "opened_at", "entry", "spent")},
           "trial_operations": {"day": day, "used": used, "limit": cfg.trial_operations},
           "timing": {"status": plan.entry, "reason": plan.reason, "wait_seconds": round(plan.wait)}}
    lines = [f"Rest is {'on' if cfg.enabled else 'off'}."]
    if why is None:
        lines.append("It is resting now.")
    elif why != "rest_off":
        lines.append(f"It is not resting now: {_because(why)}.")
    if why == "nothing_to_do":
        lines.append(f"It looks again in about {max(round(wait / 60), 1)} minutes.")
    if held:
        spent = held["spent"]
        lines.append(f"Open period: since {datetime.fromtimestamp(held['opened_at'], tz):%H:%M}, "
                     f"{spent.get('steps', 0)} learning steps done.")
    else:
        lines.append("Open period: none.")
    lines.append(f"Trial allowance today: {used} of {cfg.trial_operations} sandbox operations used.")
    word = plan.entry + (f": {plan.reason}" if plan.reason and plan.reason != plan.entry else "")
    lines.append(f"Timing: it waits {round(plan.wait / 60)} minutes, {TIMING.get(plan.reason, 'a plain delay')} ({word}).")
    return out, lines


# ---- one pass --------------------------------------------------------------------------------------------------------

def _cmd_tick(db, args, now):
    from ..webcortex import services

    holder = services.holder_id()
    try:
        out = run.tick(db, store.database_path(db), holder=holder, clock=_now, once=True, work=work.period(holder, _now))
    except Exception as exc:  # noqa: BLE001 - said in one line; its message may name a path or a value
        if db.in_transaction:
            db.rollback()
        raise Refused(f"the pass failed ({type(exc).__name__})") from None
    if out["action"] == "off":
        return out, [f"Nothing was done: {_because(out['reason'])}."]
    if out["action"] == "closed":
        return out, [f"A period was closed: {_because(out['reason'])}."]
    if out["action"] == "refused":
        return out, [f"No rest now: {_because(out['reason'])}."]
    return out, ["Nothing was done: the next check is not due yet." if out["action"] == "waiting" else
                 "Another worker holds the work now."]


def _handler(command):
    def handler(args):
        try:
            db = store.open_existing(store.resolve_db(args), graph_migration=False)
        except (InstanceError, FileNotFoundError) as error:
            print(f"nsf rest: {error}", file=sys.stderr)
            return 2
        try:
            out, lines = command(db, args, _now())
        except (Refused, InstanceError) as error:
            print(f"nsf rest {args.rest_command}: {error}", file=sys.stderr)
            return 2
        finally:
            db.close()
        print(json.dumps(out, indent=2, sort_keys=True, allow_nan=False) if args.json else "\n".join(lines))
        return 0
    return handler


def register(sub):
    p = sub.add_parser("rest", help="Rest: learn from your repeated requests while you are away (off unless you turn "
                                    "it on)")
    rsub = p.add_subparsers(dest="rest_command", required=True, metavar="COMMAND")
    for name, help_text, command in (
            ("on", "turn Rest on", _switch(True)),
            ("off", "turn Rest off", _switch(False)),
            ("status", "on or off, why it is not resting now, the open period, today's trial allowance and the timing",
             _cmd_status),
            ("tick", "one pass by hand (the research worker makes them by itself)", _cmd_tick)):
        q = rsub.add_parser(name, help=help_text, description=help_text[:1].upper() + help_text[1:] + ".")
        store.add_db_argument(q)
        q.add_argument("--json", action="store_true", help="print one JSON object instead of plain words")
        q.set_defaults(handler=_handler(command))
