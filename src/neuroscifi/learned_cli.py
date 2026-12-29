"""`nsf learned`: what your Neuro agent has learned by itself, each with its ID, and `nsf learned undo ID` (Day 1
package 8; instance/learning_gate.py). The same list as the console's *What it has learned*: habits of talking (being
tried or in use), self-tuning changes, procedures in use, routing per place and the forecasts' calibration, in
the order of the gate (instance/learning_gate.py ORDER). Learning never asks and has no switch."""
import json
import sys
import time

from .agent_words import words
from .instance import learning_gate, store
from .instance.errors import InstanceError, NotFound

NOTHING = "Nothing learned yet."
UNDONE = "Undone: {words}"


def _lines(listed: dict) -> list:
    return [f"{i['id']}  {i['words']} ({i['state']})" for i in listed["items"]] or [NOTHING]


def _run(args) -> int:
    try:
        db = store.open_existing(store.resolve_db(args))
    except (InstanceError, FileNotFoundError) as error:
        print(f"nsf learned: {error}", file=sys.stderr)
        return 2
    try:
        now = time.time()
        learning_gate.ensure(db, now)
        if args.action == "undo":
            found = {i["id"]: i for i in learning_gate.listing(db, now=now)["items"]}
            done = learning_gate.undo(db, args.id, now)
            listed = learning_gate.listing(db, now=now)
            if not args.json:
                print(UNDONE.format(words=found.get(args.id, {}).get("words", args.id)))
                if "note" in done:
                    print(done["note"])
                return 0
            listed = listed | {"undone": done}
        else:
            listed = learning_gate.listing(db, now=now)
        if args.json:
            print(json.dumps(listed, indent=2, sort_keys=True))
        else:
            print("\n".join(_lines(listed)))
        return 0
    except NotFound as error:
        print(f"nsf learned: {error}", file=sys.stderr)
        return 1
    except InstanceError as error:
        print(f"nsf learned: {error}", file=sys.stderr)
        return 2
    finally:
        db.close()


def register(sub):
    help_text = words("what {agent} has learned, each listed with an ID; undo one with: nsf learned undo ID")
    p = sub.add_parser("learned", help=help_text, description=help_text[:1].upper() + help_text[1:] + ".")
    store.add_db_argument(p)
    p.add_argument("action", nargs="?", choices=("undo",), help="undo one learning by its ID")
    p.add_argument("id", nargs="?", help="the ID shown in the list")
    p.add_argument("--json", action="store_true", help="print one JSON object instead of plain words")
    p.set_defaults(handler=_checked(p))


def _checked(parser):
    def handler(args):
        if args.action == "undo" and not args.id:
            parser.error("undo needs the ID shown in the list (nsf learned)")
        if args.action is None and args.id:
            parser.error("unrecognized arguments: " + args.id)
        return _run(args)
    return handler


__all__ = ["NOTHING", "register"]
