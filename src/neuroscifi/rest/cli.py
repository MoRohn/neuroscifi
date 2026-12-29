"""`nsf rest`: the owner's switch for Rest, and what it is doing, in plain words.

    nsf rest on | off     turn Rest on or off. Only the `rest` settings row is written; the other settings in it stay.
                          `on` also gives learning its gaps back where it was set to Sleep only. An open period ends
                          at the research worker's next turn after `off`
    nsf rest status       on or off, why it is not resting now, the open period, today's trial allowance, the timing
    nsf rest tick         one pass by hand (the research worker makes one on every turn of its loop)
    nsf rest summary      what Rest did in the last 7 days; said only when you ask
    nsf rest timing show | off | on | forget [--person ID|all]
                          what is kept about your breaks (start and end, rounded), turning it off and deleting it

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
from .view import CLOSED, TIMING, WHY, people, refusal, summary

BY = "owner:cli"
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

def _cmd_status(db, args, now):
    from ..sleep import admit as sleep_admit

    loaded, held, m = config.load(db), period.current(db), run.moment(_now)
    cfg, tz = loaded.config, sleep_admit.boundary(db, now)[2]
    why, wait = refusal(db, loaded, held, m)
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


# ---- the timing and the summary --------------------------------------------------------------------------------------

def _person(name: str) -> str:
    return "You" if name == "owner" else f"A family member ({name})"


def _cmd_timing_show(db, args, now):
    out = people(db, now)
    lines = ["Timing is on: only when a break from you began and ended is kept, to the nearest 5 minutes."
             if out["on"] else "Timing is off: no new break is recorded, and Rest waits a fixed time."]
    if not out["people"]:
        lines.append("Nothing is kept about your breaks yet.")
    for p in out["people"]:
        kept = (f"{p['returns']} break{'s' if p['returns'] != 1 else ''} you came back from"
                f" and {p['censored']} that could not be watched to the end")
        if p["status"] == "personal":
            lines.append(f"{_person(p['person'])}: it uses your own breaks ({kept}).")
        else:
            lines.append(f"{_person(p['person'])}: it waits {out['gap_minutes']} minutes, because "
                         f"{TIMING.get(p['reason'], 'a plain delay is used')} ({p['reason']}). Kept: {kept}.")
    if out["people"]:
        lines.append("To delete it: nsf rest timing forget (add --person all for everyone).")
    return out, lines


def _timing_switch(on: bool):
    def command(db, args, now):
        loaded = config.load(db)
        cfg = replace(loaded.config, observe=on)
        word = "on" if on else "off"
        if loaded.problem is None and cfg == loaded.config:
            return {"on": on, "changed": False}, [f"Timing is already {word}."]
        with store.write(db):
            config.write_row(db, cfg, now, by=BY)
        lines = [f"Timing is {word}."]
        if loaded.problem:
            lines.append("The old settings could not be read; the defaults are used.")
        if not on:
            lines.append("No new break is recorded. What is already kept stays until you delete it: "
                         "nsf rest timing forget")
        return {"on": on, "changed": True}, lines
    return command


def _cmd_timing_forget(db, args, now):
    from ..growth import forecasts

    names = {args.person}
    if args.person == "all":
        names = {p["person"] for p in people(db, now)["people"]} | {m["person"] for m in observe.marks(db)}
        names |= {f["subject"] for f in forecasts.forecasts(db, kind=timing.KIND) if f["subject"] != timing.PERIOD}
    removed = sum(observe.forget_person(db, name) for name in sorted(names))
    whose = {"owner": "your", "all": "everyone's"}.get(args.person, "that person's")
    if not removed:
        return {"removed": 0}, [f"There was nothing of {whose} timing to delete."]
    return {"removed": removed}, [f"Deleted {whose} timing: {removed} record{'s' if removed != 1 else ''}."]


def _cmd_summary(db, args, now):
    out = summary(db, now)
    if not out["periods"] and not out["learned"] and not out["left"]:
        return out, [f"Nothing to report: Rest has not run in the last {out['days']} days."]
    lines = [f"In the last {out['days']} days Rest ran {out['periods']} time{'s' if out['periods'] != 1 else ''}, "
             f"with {out['steps']} learning step{'s' if out['steps'] != 1 else ''}."]
    from ..growth import view as growth

    lines += growth.said(out["learned"] + ([{"word": "left", "n": out["left"]}] if out["left"] else []))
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
            ("tick", "one pass by hand (the research worker makes them by itself)", _cmd_tick),
            ("summary", "what Rest did in the last 7 days", _cmd_summary)):
        q = rsub.add_parser(name, help=help_text, description=help_text[:1].upper() + help_text[1:] + ".")
        store.add_db_argument(q)
        q.add_argument("--json", action="store_true", help="print one JSON object instead of plain words")
        q.set_defaults(handler=_handler(command))
    t = rsub.add_parser("timing", help="what is kept about your breaks, and how to turn it off or delete it",
                        description="What is kept about your breaks, and how to turn it off or delete it.")
    tsub = t.add_subparsers(dest="timing_command", required=True, metavar="COMMAND")
    for name, help_text, command in (
            ("show", "what is kept about your breaks and what it is used for", _cmd_timing_show),
            ("off", "record no new break", _timing_switch(False)),
            ("on", "record breaks again", _timing_switch(True)),
            ("forget", "delete the kept breaks", _cmd_timing_forget)):
        q = tsub.add_parser(name, help=help_text, description=help_text[:1].upper() + help_text[1:] + ".")
        store.add_db_argument(q)
        q.add_argument("--json", action="store_true", help="print one JSON object instead of plain words")
        if name == "forget":
            q.add_argument("--person", default="owner", metavar="ID",
                           help="whose: the ID shown by nsf rest timing show, or all (default: yours)")
        q.set_defaults(handler=_handler(command))
