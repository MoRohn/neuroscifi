"""`nsf talk`: talk with your Neuro agent from the command line, and see or change how the conversation goes.

    nsf talk "TEXT"                    one exchange: the reply, or (a question about the world) the research it queued
    nsf talk                           a conversation, one line at a time; an empty line or Ctrl-D ends it
    nsf talk --learned                 what was learned about talking with you, why, and how sure
    nsf talk --set DIMENSION less|natural|more
    nsf talk --off | --on              conversation off (every surface answers as before it existed) or on
    nsf talk --learning on|off         learning from conversation off or on (what you said yourself stays in force)
    nsf talk --reset                   start over: forget what was learned (what was said stays)
    nsf talk --forget                  forget our conversations and what was learned from them
    nsf talk --reflect                 look over the recent conversations now (learn.consolidate)

Every command prints plain words; --json prints one JSON object instead. Exit status: 0 done; 2 refused, with one
plain sentence on stderr.

view() and change() are the one reading and the one way of changing "How we talk": the console's card (console/
server.py), Pocket's (pocket/server.py) and these commands use them for the owner or a Pocket family's person
(dialogue/store.py), so nothing crosses from one person to another."""
from __future__ import annotations

import json
import sys
import time

from ..agent_words import words
from ..instance import store as instance_store
from ..instance.errors import InstanceError, NotFound, ValidationError
from . import config, delivery, facts, learn, store, style

CHOICES = {"less": -1, "natural": 0, "more": 1}
CHOICE_WORDS = {-1: "less", 0: "natural", 1: "more"}
SURE_TOLD = SURE_CHOSEN = "Certain"          # why says who: "you said …" or "you chose it"
SURE_HABIT = "Fairly sure"
SURE_GUESS = "Not sure yet"
SURE_TRIAL = "Trying it in half of our conversations"       # on trial (instance/learning_gate.py)
SURE_CONVERSATIONS = 6           # a habit carried by this many conversations, none of the latest against, is "fairly sure"
NO_MODEL = words("No answer model is set up, so {agent} cannot talk yet: run `nsf setup --with model` to add the "
                 "local model.")
OFF = words("Conversation is off, so {agent} answers as before: run `nsf talk --on` to talk.")
RESEARCH = "That is a question about the world, so I queued research on it: `nsf web tasks` shows it."
RESEARCH_REFUSED = "That is a question about the world, for research, and research could not start: "
EARLIER = "That is about earlier work: `nsf web ask` with the same words shows where it stands."
TOLD_WHERE = {"always": "always", "situation": "when we talk about {situation}"}
SITUATION_WORDS = {"casual": "everyday things", "technical": "technical things", "heavy": "hard things",
                   "exploring": "ideas", "task": "something to make or work out", "any": "anything"}


# ---- the one reading and the one way of changing ------------------------------------------------------------------

def _told(e) -> dict:
    """A standing instruction (said or set) in plain words."""
    if e["dimension"] == "note":
        said = e["said"]
    else:
        said = f"{style.DIMENSIONS[e['dimension']][0]}: {style.Level(e['dimension'], e['direction'], 'said').words}"
    where = "always" if e["scope"] == "always" else "when we talk about " + SITUATION_WORDS.get(e["situation"], "this")
    why = (f"you said “{e['said']}”" if e["said"] else "you said so") if e["source"] == "said" else "you chose it"
    return {"id": e["id"], "kind": "told", "words": said, "where": where, "why": why,
            "sure": SURE_TOLD if e["source"] == "said" else SURE_CHOSEN, "withdraw": True}


def _habit(h) -> dict:
    """A habit consolidation adopted, in plain words."""
    basis = h["basis"] if isinstance(h["basis"], dict) else {}
    n = int(basis.get("conversations") or 0)
    sure = SURE_TRIAL if h["state"] == "trial" else \
        SURE_HABIT if n >= SURE_CONVERSATIONS and not basis.get("held_out_against") else SURE_GUESS
    where = "always" if h["situation"] == "any" else "when we talk about " + SITUATION_WORDS.get(h["situation"], "this")
    return {"id": h["id"], "kind": "habit",
            "words": f"{style.DIMENSIONS[h['dimension']][0]}: {style.Level(h['dimension'], h['direction'], 'habit').words}",
            "where": where, "why": f"from {n} conversation{'s' if n != 1 else ''}", "sure": sure, "withdraw": True}


EXCHANGES = 20          # how many of the latest exchanges How we talk lists


def view(db, person, now) -> dict:
    """What "How we talk" shows for `person`: the switches that hold for them and the owner's (`allowed`: a person's own
    switch only narrows the owner's), what was learned (newest last) and the choice per dimension (the latest standing
    instruction or choice for any situation, else natural)."""
    cfg, allowed = config.get(db, person), config.get(db)
    evidence = store.evidence(db, person)
    standing = [e for e in evidence if e["source"] in ("said", "set") and e["scope"] in ("always", "situation")]
    choice = {k: CHOICE_WORDS[v] for k, v in delivery.overrides(standing, None).items()}
    for e in standing:
        if e["scope"] == "always" and e["dimension"] in style.DIMENSIONS:
            choice[e["dimension"]] = CHOICE_WORDS[e["direction"]]
    from . import turn
    return {"talk": cfg["talk"], "learn": cfg["learn"], "damaged": bool(cfg.get("damaged")),
            "owner": person == store.OWNER, "allowed": {"talk": allowed["talk"], "learn": allowed["learn"]},
            "available": turn.available(db, person), "keep_days": cfg["keep_days"],
            "learned": [_told(e) for e in standing] + [_habit(h) for h in store.habits(db, person,
                                                                                         states=("adopted", "trial"))],
            "told": facts.shown(facts.known(db, person, replaced=False)),      # Day 1: each one forgotten on its own
            "dimensions": [{"dimension": d, "name": name, "less": less, "more": more,
                            "choice": choice.get(d, "natural")} for d, (name, less, more) in (style.DIMENSIONS | delivery.CONTROLS).items()],
            "conversations": db.execute("SELECT count(DISTINCT thread) FROM dialogue_turns WHERE person=?",
                                        (person,)).fetchone()[0],
            # SEC-04: the latest exchanges, newest first, each one to forget on its own from the page
            "exchanges": [{"turn": r[0], "said": r[1][:200], "at": r[2]} for r in db.execute(
                "SELECT id, said, at FROM dialogue_turns WHERE person=? ORDER BY at DESC, id LIMIT ?",
                (person, EXCHANGES))],
            "health": (seen := learn.health(db, person, now))["now"], "health_before": seen["before"]}


def change(db, person, body, now) -> dict:
    """Apply one change for `person` and return view(). `body` holds exactly one of:
      talk | learn: true or false   the switches: the owner's hold for everyone; another person's only narrow them
      set: {dimension, choice}      choice less, natural or more (natural clears the dimension)
      withdraw: an item's id        "Not right": a standing instruction is switched off, a learned habit retired
      reset: true                   start over: what was learned goes, what was said stays
      forget: true | a turn's id    forget every conversation with what was learned from them, or one exchange
      forget_told: a fact's id      forget one thing they told about themselves (dialogue/facts.py)"""
    if not isinstance(body, dict) or len(body) != 1:
        raise ValidationError("give exactly one of: talk, learn, set, withdraw, reset, forget, forget_told")
    (key, value), = body.items()
    if key in ("talk", "learn"):
        if not isinstance(value, bool):
            raise ValidationError(f"{key} must be true or false")
        config.set_(db, {key: value}, now, person=person)       # learn: the privacy choice "keep signs of how I talk"
    elif key == "set":
        if not isinstance(value, dict) or set(value) != {"dimension", "choice"} or value["choice"] not in CHOICES:
            raise ValidationError("set needs a dimension and a choice: less, natural or more")
        store.set_preference(db, person, value["dimension"], CHOICES[value["choice"]], now)
    elif key == "withdraw":
        if not isinstance(value, str) or not value.startswith(("de_", "db_")) or len(value) > 64:
            raise NotFound("no such learned item")
        if value.startswith("db_"):
            store.retire_habit(db, person, value, now)
        else:
            store.withdraw(db, person, value, now)
    elif key == "reset":
        if value is not True:
            raise ValidationError("reset must be true")
        store.forget_learned(db, person, now)
    elif key == "forget":         # the one forget (instance/forgetting.py): what repeats it and the archives go too
        from ..instance import forgetting
        if value is True:
            done = forgetting.forget(db, "conversations", person, now, person=person)
        elif isinstance(value, str) and value.startswith("dt_") and len(value) <= 64:
            done = forgetting.forget(db, "exchange", value, now, person=person)
        else:
            raise ValidationError("forget must be true or an exchange's id")
        return view(db, person, now) | {"forgotten": {"said": done["said"], "remains": done["remains"]}}
    elif key == "forget_told":
        if not isinstance(value, str) or not value.startswith("df_") or len(value) > 64:
            raise NotFound("no such fact")
        facts.forget(db, person, value, now)
    else:
        raise ValidationError("give exactly one of: talk, learn, set, withdraw, reset, forget, forget_told")
    return view(db, person, now)


# ---- the command --------------------------------------------------------------------------------------------------

def _lines(v) -> list:
    out = [f"Talking: {'on' if v['talk'] else 'off'}. Learning how you like to be talked to: "
           f"{'on' if v['learn'] else 'off'}." + (" (The settings could not be read, so both are off.)"
                                                    if v["damaged"] else "")]
    if not v["available"] and v["talk"]:
        out.append(NO_MODEL)
    if v.get("told"):
        out.append("What you told me about yourself:")
        out += [f"  - {t['words']}. You said: “{t['said']}” [{t['id']}]" for t in v["told"]]
    if v["learned"]:
        out.append("What I have learned:")
        out += [f"  - {i['words']} ({i['where']}). Why: {i['why']}. {i['sure']}. [{i['id']}]" for i in v["learned"]]
    else:
        out.append("Nothing learned yet.")
    chosen = [f"{d['name']}: {d['choice']}" for d in v["dimensions"] if d["choice"] != "natural"]
    if chosen:
        out.append("Your choices: " + "; ".join(chosen) + ".")
    h = v["health"]
    if h["exchanges"]:
        out.append(f"The last 14 days: {h['exchanges']} exchange{'s' if h['exchanges'] != 1 else ''}; I misread you "
                   f"{h['misread']} time{'s' if h['misread'] != 1 else ''} (the 14 days before: "
                   f"{v['health_before']['misread']} of {v['health_before']['exchanges']}).")
    return out


def _queue(db, objective, now, *, look_up=False) -> str:
    """A question for research, queued for the worker as `nsf web ask --queue` queues it. `look_up`: the question a
    reply offered, which is research and never an action (SEC-01)."""
    from ..webcortex import orchestrator
    try:
        task = orchestrator.submit(db, objective, now, origin="cli", surface="cli", resume=True, look_up=look_up)
    except InstanceError as error:
        return RESEARCH_REFUSED + str(error)
    if "id" not in task:          # a state card or one question back: said as the resolver words it
        return str(task.get("said") or task.get("question") or EARLIER)
    return RESEARCH


def _exchange(db, text, now) -> dict:
    from . import cues, turn
    danger = "risk" in cues.read(text).cues        # answered with help in every state (turn.answer)
    if not danger and not config.get(db, store.OWNER)["talk"]:
        return {"kind": "off", "lines": [OFF]}
    out = turn.answer(db, text, now, surface="cli")     # no model: a question about the world is still researched
    if out is not None and out.get("no_model"):
        return {"kind": "no_model", "lines": [out["said"]]}
    if out is None:
        return {"kind": "research", "lines": [_queue(db, text, now)]}
    if out["kind"] == "look_up" and out.get("held"):     # G3: a question that told something about them
        from ..instance import approvals
        if not approvals.skipped(db, "research.look_up"):     # shown first: they send it themselves
            return {"kind": "look_up", "objective": out["objective"], "left_out": out["left_out"],
                    "lines": [HELD.format(left=", ".join(out["left_out"])), f"  nsf talk {json.dumps(out['objective'])}"]}
    if out["kind"] == "look_up":
        return {"kind": "research", "objective": out["objective"],
                "lines": [_queue(db, out["objective"], now, look_up=True)]}
    lines = [out["said"], f"({out['label']}" + (f"; I can look up: {out['look_up']}" if out["look_up"] else "") + ")"]
    return out | {"lines": lines + [f"Noted: {w}." for w in out["learned"]]}


HELD = ("Nothing was sent: what you told about yourself stays on your machine ({left}). To look up the rest, send "
        "this, or change it first:")


def _command(db, args, now):
    if args.text:
        return _exchange(db, " ".join(args.text), now)
    if args.switch is not None:
        return change(db, store.OWNER, {"talk": args.switch}, now)
    if args.learning is not None:
        return change(db, store.OWNER, {"learn": args.learning == "on"}, now)
    if args.set:
        return change(db, store.OWNER, {"set": {"dimension": args.set[0], "choice": args.set[1]}}, now)
    if args.reset:
        return change(db, store.OWNER, {"reset": True}, now)
    if args.forget:
        done = change(db, store.OWNER, {"forget": True}, now)
        return done | {"lines": [done["forgotten"]["said"]]}
    if args.reflect:
        from . import turn
        done = learn.consolidate(db, now, gateway=turn._gateway(db))
        return done | {"lines": [f"Looked over the conversations: {done['adopted']} habit(s) being tried, "
                                 f"{done['retired']} retired, {done['refused']} not "
                                 f"kept, {done['expired']} old exchange(s) removed."]}
    return view(db, store.OWNER, now)


def _say(value, as_json) -> int:
    if as_json:
        print(json.dumps({k: v for k, v in value.items() if k != "lines"}, indent=2, sort_keys=True))
    else:
        print("\n".join(value.get("lines") or _lines(value)))
    return 0


def _run(args) -> int:
    from ..start_cli import _file_trouble
    found = _file_trouble(str(instance_store.resolve_db(args)), deep=True, missing_too=True)   # as `nsf start` says it (Day 1)
    if found is not None:
        print(found, file=sys.stderr)
        return 1
    try:
        db = instance_store.open_existing(instance_store.resolve_db(args))
    except (InstanceError, FileNotFoundError) as error:
        print(f"nsf talk: {error}", file=sys.stderr)
        return 2
    try:
        interactive = not (args.text or args.learned or args.set or args.reset or args.forget or args.reflect
                           or args.switch is not None or args.learning is not None)
        if not interactive:
            return _say(_command(db, args, time.time()), args.json)
        while True:
            try:
                said = input("you: ").strip()
            except EOFError:
                print()
                return 0
            if not said:
                return 0
            out = _exchange(db, said, time.time())
            print("\n".join(out["lines"]))
            if out["kind"] == "off":
                return 0
    except InstanceError as error:
        print(f"nsf talk: {error}", file=sys.stderr)
        return 2
    finally:
        db.close()


def register(sub):
    help_text = "talk with your Neuro agent, and see or change how the conversation goes"
    p = sub.add_parser("talk", help=help_text, description=help_text[:1].upper() + help_text[1:] + ".")
    instance_store.add_db_argument(p)
    p.add_argument("text", nargs="*", help="what you say (none: a conversation, one line at a time)")
    p.add_argument("--json", action="store_true", help="print one JSON object instead of plain words")
    what = p.add_mutually_exclusive_group()
    what.add_argument("--learned", action="store_true", help="what was learned about talking with you, why, how sure")
    what.add_argument("--set", nargs=2, metavar=("DIMENSION", "CHOICE"),
                      help="less, natural or more of one dimension: " + ", ".join(style.DIMENSIONS | delivery.CONTROLS))
    what.add_argument("--off", dest="switch", action="store_const", const=False, default=None,
                      help="conversation off: every surface answers as before it existed")
    what.add_argument("--on", dest="switch", action="store_const", const=True, help="conversation on")
    what.add_argument("--learning", choices=("on", "off"), help="learning from conversation on or off")
    what.add_argument("--reset", action="store_true", help="start over: forget what was learned (what was said stays)")
    what.add_argument("--forget", action="store_true", help="forget our conversations and what was learned from them")
    what.add_argument("--reflect", action="store_true", help="look over the recent conversations now")
    p.set_defaults(handler=_run)


__all__ = ["CHOICES", "NO_MODEL", "change", "register", "view"]
