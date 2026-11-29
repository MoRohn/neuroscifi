"""`nsf services`: one control surface for the stack (the search engine, the local model, memory by meaning, voice).

  nsf services [status]                     one line per service: ready, starting, stopped, unloaded while idle,
                                            not installed (what is missing) or cannot run here (why)
  nsf services start [NAME...]              start what is stopped (never downloads: `nsf services fetch` does)
  nsf services stop [NAME...]               stop
  nsf services restart [NAME...]            stop, then start
  nsf services wait [NAME...] [--timeout S] wait until each answers
  nsf services fetch [NAME...] [--yes]      download the missing weights and images, and nothing else (nothing is
                                            started, no individual is needed); asks first, or --yes
  nsf services verify [NAME...]             check every weights file in place against its pinned sha256

NAME is search, model, memory or voice; none means every service of the setup record's stack (all four without a
record; none for a core install or a record of an earlier version). The individual's database (--db, else the setup
record's, else $NSF_DB) is needed only to start the search engine and to tell a service the idle policy unloaded.
Exit code 0: all done; 3: one needs attention; 2: an error; 130: stopped with Ctrl-C (a download continues where it
stopped when it is run again).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

ACTIONS = ("status", "start", "stop", "restart", "wait", "fetch", "verify")
OLD_RECORD = ("this setup is from an earlier version, without the search engine, the local model, memory by meaning "
              "and voice: run `nsf setup` to add them")


def read_record(path) -> dict:
    """{"stack", "db", "record", "version", "profile", "without", "problem"?}: what a setup record chose. Version 2:
    its profile, its stack and the parts the owner left out ("without"). Version 1 (written before the stack services
    were part of setup) is a core install that chose nothing ("without" None), as `nsf start` reads it. No record, or
    one that cannot be read or is not used (setup_cli.read_setup_record: `nsf start`'s own check, a file of this
    account others cannot write): all four services, nothing chosen, and "problem" says why in one line."""
    from ..setup_cli import RecordRefused, read_setup_record
    from .services import NAMES
    out = {"stack": list(NAMES), "db": None, "record": None, "version": None, "profile": None, "without": None}
    try:
        data = read_setup_record(path)
    except FileNotFoundError:
        return out
    except RecordRefused as error:
        return {**out, "problem": f"the setup record is not used: {error}"}
    except (OSError, ValueError) as error:
        return {**out, "problem": f"the setup record could not be read ({type(error).__name__})"}
    if not isinstance(data, dict) or data.get("version") not in (1, 2):
        return {**out, "problem": "the setup record is of a version this command does not know"}
    out.update(record=str(path), version=data["version"])
    if isinstance(data.get("db"), str) and data["db"]:
        out["db"] = data["db"]
    if data["version"] == 1:
        out.update(stack=[], profile="core")
        return out
    stack = data.get("stack")
    if isinstance(stack, list):
        out["stack"] = [name for name in NAMES if name in stack]
    out["profile"] = "core" if data.get("profile") == "core" else "full"
    without = data.get("without")
    out["without"] = [str(name) for name in without if isinstance(name, str)] if isinstance(without, list) else []
    return out


def _line(item) -> str:
    """One plain line: the service's state, what it is and gives, and what to do when it is not ready."""
    text = f"  {item['service']:<7} {item['plain']}. {item['label'][0].upper() + item['label'][1:]}: {item['gives']}."
    said = (item["state"] in ("ready", "starting", "cannot_run") and not item.get("unsure")) or \
        item["detail"].endswith(" is stopped")
    if not said:            # the state's own words already say it otherwise
        text += f" {item['detail'][0].upper() + item['detail'][1:]}."
    if item["state"] != "ready" and item.get("fix"):
        text += f" Run: {item['fix']}"
    return text


def _done_line(item) -> str:
    text = f"  {item['service']:<7} {item['status']}: {item['detail']}"
    return text + (f". Run: {item['fix']}" if item["status"] == "needs attention" and item.get("fix") else "")


def _gb(n) -> str:
    return f"{n / 1e9:.1f} GB"


def _fetch_all(names, host, a, tell) -> list[dict]:
    """`nsf services fetch`: what is missing (services.lacking: the weights and the images, whether or not the
    service can run here yet), one question (or --yes), then the downloads. Without a yes nothing is fetched: each
    part with something to fetch needs attention, with the command."""
    from . import services
    from ..setup_cli import ASK, _tty
    todo, results = [], []
    for name in names:
        label = services.STACK[name].label
        found = services.lacking(name, host)
        weights_bytes = sum(found["weights"].values())
        images = {image["ref"]: image["bytes"] for image in found["images"]}
        if found["unsure"]:
            results.append(services._result(name, "needs attention", f"nothing was fetched for {label}: "
                                            f"{found['unsure']}", None))
        elif found["weights"] or images:
            todo.append((name, weights_bytes + sum(images.values()), {"download_bytes": weights_bytes,
                                                                      "image_sizes": images}))
        elif found["docker"] is not None:
            results.append(services.fetch(name, host))         # nothing to download: says what Docker lacks
        else:
            results.append(services._result(name, "already done", f"{label} has everything it needs on this "
                                            "computer"))
    if not todo:
        return results
    sizes = {}
    for _, _, missing in todo:
        sizes.update(missing.get("image_sizes") or {})
    total = sum(m["download_bytes"] for _, _, m in todo) + sum(sizes.values())    # one image counted once
    yes = a.yes
    if not yes and not a.json and _tty():
        for name, size, _ in todo:
            print(f"  {name:<7} {services.STACK[name].label}: about {_gb(size)} from the internet")
        try:
            answer = ASK.line(f"Download about {_gb(total)} from the internet now? [Y/n] ")
        except EOFError:
            answer = "n"
        yes = answer.strip().lower() in ("", "y", "yes")
    for name, size, _ in todo:
        if not yes:
            results.append(services._result(name, "needs attention", f"{services.STACK[name].label} needs a download "
                                            f"of about {_gb(size)} from the internet, which needs your yes",
                                            f"nsf services fetch {name} --yes"))
        else:
            results.append(services.fetch(name, host, progress=tell))
    order = {name: i for i, name in enumerate(names)}
    return sorted(results, key=lambda item: order[item["service"]])


def _act(a, names, host, db, tell) -> list[dict]:
    from . import services
    out = []
    for name in names:
        if a.action == "start":
            out.append(services.start(name, host, db=db, progress=tell, timeout=a.timeout))
        elif a.action == "stop":
            out.append(services.stop(name, host, db=db))
        elif a.action == "restart":
            out.append(services.restart(name, host, db=db, progress=tell, timeout=a.timeout))
        else:
            out.append(services.wait(name, host, db=db, progress=tell, timeout=a.timeout))
    return out


def _main(a):
    from . import services
    from ..setup_cli import setup_record_path
    found = read_record(a.record or setup_record_path())
    names = a.names or found["stack"]
    if not names:
        print(f"nsf services: {OLD_RECORD}" if found["version"] == 1 else "nsf services: this is a core install, "
              "without the stack services (nsf setup --full adds them; nsf services status NAME shows one)",
              file=sys.stderr)
    unknown = [name for name in names if name not in services.NAMES]
    if unknown:
        print(f"nsf services: unknown service {', '.join(unknown)} (one of {', '.join(services.NAMES)})",
              file=sys.stderr)
        return 2
    db = a.db or found["db"] or os.environ.get("NSF_DB") or None
    db = str(Path(db).expanduser().absolute()) if db else None
    host = services.Host()
    host.has_record = found["record"] is not None      # the fix of a missing download: setup's, or fetch's
    report = {"action": a.action, "stack": found["stack"], "record": found["record"], "db": db,
              **({"problem": found["problem"]} if found.get("problem") else {})}

    def tell(event):
        if not a.json:
            print(f"  {event['service']:<7} {event['text']}", file=sys.stderr, flush=True)
    try:
        if a.action == "status":
            report["services"] = [services.status(name, host, db=db) for name in names]
        elif a.action == "fetch":
            report["results"] = _fetch_all(names, host, a, tell)
        elif a.action == "verify":
            report["results"] = [services.verify(name, host, progress=tell, force=True) for name in names]
        else:
            report["results"] = _act(a, names, host, db, tell)
    except KeyboardInterrupt:
        print("\nnsf services: stopped (Ctrl-C). A download continues where it stopped when you run it again.",
              file=sys.stderr)
        return 130
    if a.json:
        print(json.dumps(report, indent=2, sort_keys=True, default=str))
    else:
        if found.get("problem"):
            print(f"nsf services: {found['problem']}; all four services are shown", file=sys.stderr)
        for item in report.get("services") or ():
            print(_line(item))
        for item in report.get("results") or ():
            print(_done_line(item))
    return 3 if any(item["status"] == "needs attention" for item in report.get("results") or ()) else 0


def register(sub):
    p = sub.add_parser("services", help="the stack services (search engine, local model, memory by meaning, "
                                        "voice): status, start, stop, restart, wait, fetch, verify",
                       description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", nargs="?", default="status", choices=ACTIONS, help="status (default), start, stop, "
                                                                               "restart, wait, fetch or verify")
    p.add_argument("names", nargs="*", metavar="NAME", help="search, model, memory or voice (default: the stack)")
    p.add_argument("--db", type=Path, help="the individual's database (default: the setup record's, else $NSF_DB)")
    p.add_argument("--record", type=Path, help="the setup record (default ~/.config/neuroscifi/setup.json)")
    p.add_argument("--timeout", type=float, metavar="S", help="start, restart, wait: seconds to wait for each "
                                                              "service (default: its own limit)")
    p.add_argument("--yes", action="store_true", help="fetch: download without asking")
    p.add_argument("--json", action="store_true", help="print the report as JSON, with the detail")
    p.set_defaults(handler=_main)
