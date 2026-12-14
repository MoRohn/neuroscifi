"""`nsf approvals list | skip TYPE | ask TYPE`: the owner's standing choices about approvals (instance/approvals.py)."""
from . import approvals, store

HELP = ("the questions your Neuro agent asks before it goes ahead: list every type with its state, skip one from now "
        "on, or have it asked each time again")


def _listing(db, args, now):
    rows = approvals.listing(db)
    return {"approvals": rows, "lines": [f"{r['type']}: {r['name']}: {r['state']}" for r in rows]}


def _choose(skip):
    def handler(db, args, now):
        found = approvals.choose(db, args.type, skip, "cli", now)
        kind = approvals.TYPES[args.type]
        return {"type": args.type, "name": kind.name, "state": approvals.state_words(found), "choice": found,
                "lines": [f"{kind.name}: {approvals.state_words(found)}. It applies from the next time it would be "
                          "asked."]}
    return handler


def register(sub, *, with_db, run):
    p = sub.add_parser("approvals", help=HELP, description=HELP + ".")
    asub = p.add_subparsers(dest="approvals_what", required=True)
    q = asub.add_parser("list", help="every type of approval, what skipping it means and its state")
    store.add_db_argument(q)
    q.set_defaults(handler=with_db(_listing))
    for verb, skip, words in (("skip", True, "do not ask this type again: go ahead as approved, and say so"),
                              ("ask", False, "ask this type each time again")):
        q = asub.add_parser(verb, help=words)
        store.add_db_argument(q)
        q.add_argument("type", choices=list(approvals.TYPES), metavar="TYPE", help="a type, as `nsf approvals list` "
                                                                                    "names it")
        q.set_defaults(handler=with_db(_choose(skip)))
