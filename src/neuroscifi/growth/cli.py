"""`nsf growth`: what your Neuro agent noticed it could learn, what it is working on, what it learned and what it left
alone and why, and the owner's undo.

    nsf growth list       every possibility, grouped: learned, working on, noticed, left alone
    nsf growth show ID    one of them: why it was noticed, what it rests on, what was done, and how to take it back
    nsf growth methods    whether any way of learning has been changed, and every version there was
    nsf growth undo ID    take back what was put to use, for good (the learning gate's undo, instance/learning_gate.py)

Plain words; --json prints one object. Exit status: 0 done, 1 no such id, 2 refused. `list`, `show` and `methods` write
nothing, nothing here calls a model, and no word of a request is shown: growth holds none.
"""
from __future__ import annotations

from datetime import datetime
import json
import sys
import time

from ..agent_words import words
from ..instance import learning_gate, store
from ..instance.errors import InstanceError, NotFound
from . import store as growth, view

_now = time.time
EMPTY = ("Nothing to show. This list fills while Rest is on (nsf rest on); everything learned in other ways is in "
         "nsf learned.")
UNKNOWN = "there is nothing with that id; see nsf growth list"
NOT_IN_USE = "there is nothing in use from that, so there is nothing to take back"
ELSEWHERE = "only something learned from this list is taken back here; for anything else see nsf learned"


def _lines(items: list) -> list[str]:
    if not items:
        return [EMPTY]
    out = []
    for group, heading in view.GROUPS:
        found = [i for i in items if i["group"] == group]
        if found:
            out.append(heading)
            out += [f"  {i['id']}  {i['words']}." + (f" {i['why']}" if i["why"] else "") for i in found]
    return out + ["To see one: nsf growth show ID. To take a learned one back: nsf growth undo ID."]


def _cmd_list(db, args, now):
    items = view.listing(db)
    return {"items": items}, _lines(items)


def _cmd_show(db, args, now):
    held = view.show(db, args.id)
    if held is None:
        raise NotFound(UNKNOWN)
    episodes = held["rests_on"].get("episode", 0)
    others = sum(held["rests_on"].values()) - episodes
    lines = [f"{held['words']}: {held['state']}.",
             f"Noticed {datetime.fromtimestamp(held['noticed_at']):%Y-%m-%d} because {held['noticed_because']}.",
             f"It rests on {episodes} checked example{'s' if episodes != 1 else ''}"
             + (f" and {others} other record{'s' if others != 1 else ''}." if others else ".")]
    if held["steps"]:
        lines.append("So far it " + ", ".join(view.STEPS[s["kind"]] + ("" if s["state"] == "done" else
                                              f" ({s['state']})") for s in held["steps"]) + ".")
    if held["why"]:
        lines.append(held["why"])
    if held["retention"]:
        lines.append(held["retention"])
    for source in held["sources"]:
        when = [f"{done} {view.WHEN[source[mode]]}" for done, mode in (("looked for", "asked_in"), ("read", "read_in"))
                if source[mode] in view.WHEN]
        lines.append(f"Outside source: {source['url']} (licence {source['license']})"
                     + (f", {' and '.join(when)}" if when else "") + f". {view.SOURCE_ROLE.get(source['role'], '')}".rstrip())
    if held["undo"]:
        lines.append(f"To take it back: nsf growth undo {held['id']}")
    return held, lines


def _cmd_methods(db, args, now):
    changed, versions = view.ways(db), view.versions(db)
    lines = [f"{c['what']}: {c['now']} (before: {c['before']}). To take it back: nsf learned undo {c['id']}"
             for c in changed] or [view.NO_METHOD_CHANGE]
    lines += [f"  {v['id']}  {v['words']} ({v['said']})." for v in versions if v["parent"]]
    return {"changed": changed, "versions": versions}, lines


def _skill_of(db, ident: str) -> str:
    """The skill in use, or the changed way of learning, that an ID of `nsf growth list` stands for. NotFound or Refused."""
    if not ident.startswith(growth.vocab.ID_PREFIXES["opportunity"]):
        raise Refused(ELSEWHERE)
    held = growth.get(db, ident) if growth.present(db) else None
    if held is None:
        raise NotFound(UNKNOWN)
    used = view.item(db, held)["skill"]
    if used is None:
        raise Refused(NOT_IN_USE)
    return used


class Refused(Exception):
    pass


def undo(db, ident: str, now: float) -> tuple[dict, list[str]]:
    """The owner's undo of what an ID of the list put to use, for the terminal and the console: (the learning gate's
    answer, the sentences). NotFound or Refused."""
    skill_id = _skill_of(db, ident)
    learning_gate.ensure(db, now)
    named = {i["id"]: i["words"] for i in learning_gate.listing(db, now=now)["items"]}.get(skill_id, "that procedure")
    done = learning_gate.undo(db, skill_id, now)
    return done, [f"Undone: {named}. " + (
        "This way of learning is not changed again." if done["kind"] == "method" else
        words('It is not learned again from the same examples.'))] + ([done["note"]] if done.get("note") else [])


def _cmd_undo(db, args, now):
    return undo(db, args.id, now)


def _handler(command):
    def handler(args):
        try:
            db = store.open_existing(store.resolve_db(args), graph_migration=False)
        except (InstanceError, FileNotFoundError) as error:
            print(f"nsf growth: {error}", file=sys.stderr)
            return 2
        try:
            out, lines = command(db, args, _now())
        except NotFound as error:
            print(f"nsf growth {args.growth_command}: {error}", file=sys.stderr)
            return 1
        except (Refused, InstanceError) as error:
            print(f"nsf growth {args.growth_command}: {error}", file=sys.stderr)
            return 2
        finally:
            db.close()
        print(json.dumps(out, indent=2, sort_keys=True, allow_nan=False) if args.json else "\n".join(lines))
        return 0
    return handler


def register(sub):
    help_text = words("what {agent} noticed could be learned, what was learned and what was left alone, with an undo")
    p = sub.add_parser("growth", help=help_text, description=help_text[:1].upper() + help_text[1:] + ".")
    gsub = p.add_subparsers(dest="growth_command", required=True, metavar="COMMAND")
    for name, help_text, command, ident in (
            ("list", "what it noticed, works on, learned and left alone", _cmd_list, False),
            ("show", "one of them in full", _cmd_show, True),
            ("methods", "whether any way of learning has been changed", _cmd_methods, False),
            ("undo", "take back what was put to use", _cmd_undo, True)):
        q = gsub.add_parser(name, help=help_text, description=help_text[:1].upper() + help_text[1:] + ".")
        if ident:
            q.add_argument("id", help="the ID shown by nsf growth list")
        store.add_db_argument(q)
        q.add_argument("--json", action="store_true", help="print one JSON object instead of plain words")
        q.set_defaults(handler=_handler(command))
