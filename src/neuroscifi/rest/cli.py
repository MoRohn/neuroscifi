"""`nsf rest`: the owner's switch for Rest, and what it is doing, in plain words.

    nsf rest on | off     turn Rest on or off. Only the `rest` settings row is written; the other settings in it stay.
                          An open period ends at the research worker's next turn after `off`
    nsf rest on --sleep-only
                          turn it on, but learn only during Sleep: nothing is done while you are away. `nsf rest on`
                          without it lets it learn in both
    nsf rest status       on or off, why it is not resting now, the open period, today's trial allowance, the timing
    nsf rest tick         one pass by hand (the research worker makes one on every turn of its loop)
    nsf rest summary      what Rest did in the last 7 days; said only when you ask
    nsf rest timing show | off | on | forget [--person ID|all]
                          what is kept about your breaks (start and end, rounded), turning it off and deleting it
    nsf rest methods on | off | status
                          whether your Neuro agent may try other ways of learning. Off unless you turn it on here:
                          `nsf rest on` does not, and neither the console nor another device can

Plain words; --json prints one object. Exit status: 0 done, 2 refused, with one line on stderr. A fixed word that says
why follows its sentence in parentheses, for scripts. `status` writes nothing, and nothing here calls a model.
"""
from __future__ import annotations

from dataclasses import replace
import json
import sys
import time

from ..instance import store
from ..instance.errors import InstanceError
from . import config, observe, period, run, timing, work
from .view import (CLOSED, SLEEP_ONLY, TIMING, WHY, looks_again, methods_lines, open_period, people, refusal, summary,
                   summary_line, timing_lines)

BY = "owner:cli"
_now = time.time


class Refused(Exception):
    pass


def _because(word: str) -> str:
    return f"{WHY.get(word) or CLOSED.get(word) or 'it was refused'} ({word})"


# ---- the switch ------------------------------------------------------------------------------------------------------

def switch(db, on: bool, now: float, *, by: str, sleep_only: bool = False) -> tuple[dict, list[str]]:
    """Turn Rest on or off, for the terminal and the console: ({"on", "sleep_only", "changed"}, the sentences).
    `sleep_only`, with `on`: learning works only during Sleep; without it, in the breaks too."""
    loaded = config.load(db)
    cfg = replace(loaded.config, enabled=on, idle=not sleep_only if on else loaded.config.idle)
    word, out = "on" if on else "off", {"on": on, "sleep_only": on and sleep_only}
    if loaded.problem is None and cfg == loaded.config:
        return out | {"changed": False}, [f"Rest is already {word}.", *([SLEEP_ONLY] if on and sleep_only else [])]
    held = period.current(db)
    with store.write(db):
        config.write_row(db, cfg, now, by=by)
    lines = [f"Rest is {word}."]
    if loaded.problem:
        lines.append("The old settings could not be read; the defaults are used.")
    if on and sleep_only:
        lines += [SLEEP_ONLY, "Sleep has to be on for that: nsf sleep status."]
        if held:
            lines.append("The open period ends at the research worker's next turn.")
    elif on:
        lines.append(f"It starts once you have been away for {cfg.gap_minutes} minutes, while the research worker "
                     "runs, and stops when you are back.")
    elif held:
        lines.append("The open period ends at the research worker's next turn.")
    return out | {"changed": True}, lines


def _switch(on: bool):
    return lambda db, args, now: switch(db, on, now, by=BY, sleep_only=on and args.sleep_only)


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
    sleep_only = cfg.enabled and not cfg.idle
    out = {"on": cfg.enabled, "sleep_only": sleep_only, "settings_problem": loaded.problem,
           "resting": why is None, "why": why, "next_check_seconds": round(wait),
           "period": held and {k: held[k] for k in ("id", "opened_at", "entry", "spent")},
           "trial_operations": {"day": day, "used": used, "limit": cfg.trial_operations},
           "timing": {"status": plan.entry, "reason": plan.reason, "wait_seconds": round(plan.wait)}}
    lines = [f"Rest is {'on' if cfg.enabled else 'off'}."]
    if sleep_only:
        lines.append(SLEEP_ONLY)
    elif why is None:
        lines.append("It is resting now.")
    elif why != "rest_off":
        lines.append(f"It is not resting now: {_because(why)}.")
    if why == "nothing_to_do":
        lines.append(looks_again(wait))
    if held:
        lines.append(open_period(held, tz))
    else:
        lines.append("Open period: none.")
    lines.append(f"Trial allowance today: {used} of {cfg.trial_operations} sandbox operations used.")
    word = plan.entry + (f": {plan.reason}" if plan.reason and plan.reason != plan.entry else "")
    if not sleep_only:
        lines.append(f"Timing: it waits {round(plan.wait / 60)} minutes, {TIMING.get(plan.reason, 'a plain delay')} ({word}).")
    return out, lines


# ---- the timing and the summary --------------------------------------------------------------------------------------

def _cmd_timing_show(db, args, now):
    out = people(db, now)
    lines = timing_lines(out)
    if out["people"]:
        lines.append("To delete it: nsf rest timing forget (add --person all for everyone).")
    return out, lines


def timing_switch(db, on: bool, now: float, *, by: str, delete_how: str = ".") -> tuple[dict, list[str]]:
    """Record breaks, or record no new one, for the terminal and the console. `delete_how` ends the sentence about
    what is already kept (the terminal names its command)."""
    loaded = config.load(db)
    cfg = replace(loaded.config, observe=on)
    word = "on" if on else "off"
    if loaded.problem is None and cfg == loaded.config:
        return {"on": on, "changed": False}, [f"Timing is already {word}."]
    with store.write(db):
        config.write_row(db, cfg, now, by=by)
    lines = [f"Timing is {word}."]
    if loaded.problem:
        lines.append("The old settings could not be read; the defaults are used.")
    if not on:
        lines.append(f"No new break is recorded. What is already kept stays until you delete it{delete_how}")
    return {"on": on, "changed": True}, lines


def _timing_switch(on: bool):
    return lambda db, args, now: timing_switch(db, on, now, by=BY, delete_how=": nsf rest timing forget")


def forget(db, person: str, now: float) -> tuple[dict, list[str]]:
    """Delete the kept breaks of one person, or of "all", for the terminal and the console."""
    from ..growth import forecasts

    names = {person}
    if person == "all":
        names = {p["person"] for p in people(db, now)["people"]} | {m["person"] for m in observe.marks(db)}
        names |= {f["subject"] for f in forecasts.forecasts(db, kind=timing.KIND) if f["subject"] != timing.PERIOD}
    removed = sum(observe.forget_person(db, name) for name in sorted(names))
    whose = {"owner": "your", "all": "everyone's"}.get(person, "that person's")
    if not removed:
        return {"removed": 0}, [f"There was nothing of {whose} timing to delete."]
    return {"removed": removed}, [f"Deleted {whose} timing: {removed} record{'s' if removed != 1 else ''}."]


def _cmd_timing_forget(db, args, now):
    return forget(db, args.person, now)


# ---- the ways of learning --------------------------------------------------------------------------------------------

def methods_switch(db, on: bool, now: float) -> tuple[dict, list[str]]:
    """Let the ways of learning change, or not: the owner's own choice, made at the terminal only."""
    loaded = config.load(db)
    cfg, word = replace(loaded.config, method_changes=on), "on" if on else "off"
    if loaded.problem is None and cfg == loaded.config:
        return {"on": on, "changed": False}, [f"Trying other ways of learning is already {word}."]
    with store.write(db):
        config.write_row(db, cfg, now, by=BY)
    lines = ["The old settings could not be read; the defaults are used."] if loaded.problem else []
    return {"on": on, "changed": True}, methods_lines(cfg) + lines


def _cmd_methods_status(db, args, now):
    cfg = config.load(db).config
    return ({"on": cfg.method_changes, "rest": cfg.enabled, "works": cfg.method_changes and cfg.enabled},
            methods_lines(cfg))


def _cmd_summary(db, args, now):
    out = summary(db, now)
    lines = [summary_line(out)]
    if not out["periods"] and not out["learned"] and not out["left"]:
        return out, lines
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
        if name == "on":
            q.add_argument("--sleep-only", action="store_true",
                           help="learn only during Sleep, not while you are away")
        q.set_defaults(handler=_handler(command))
    m = rsub.add_parser("methods", help="whether your Neuro agent may try other ways of learning (off unless you turn "
                                        "it on)",
                        description="Whether your Neuro agent may try other ways of learning. Off unless you turn it on.")
    msub = m.add_subparsers(dest="methods_command", required=True, metavar="COMMAND")
    for name, help_text, command in (
            ("on", "let it try other ways of learning", lambda db, args, now: methods_switch(db, True, now)),
            ("off", "keep the ways of learning as they are", lambda db, args, now: methods_switch(db, False, now)),
            ("status", "whether it may, what it can and cannot change, and how to take a change back",
             _cmd_methods_status)):
        q = msub.add_parser(name, help=help_text, description=help_text[:1].upper() + help_text[1:] + ".")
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
