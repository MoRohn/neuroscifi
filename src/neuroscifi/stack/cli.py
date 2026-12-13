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
  nsf services probe [NAME...] [--offline] [--out FILE] [--random-weights]
                                            check each running service against what NeuroSciFi needs from it
                                            (docs/platform/SERVICE_CONTRACTS.md); starts, stops and changes
                                            nothing; --offline leaves out the one search that reaches the internet;
                                            --out writes the JSON report to a new file

NAME is search, model, memory or voice; none means every service of the setup record's stack (all four without a
record; none for a core install or a record of an earlier version). NAME may also be vision, the vision model: `nsf
setup` installs it as part of the standard install, but it is never part of the stack and never started by `nsf
start` or by `nsf services start` without its name: a step that needs it starts it and the idle pass stops it once
idle (resources/idle.py). When the setup record includes it, status, stop, fetch and verify with no NAME take it too
(its usual state is "stopped; it starts when a step needs it"); probe has no rows for it. The individual's
database (--db, else the setup record's, else $NSF_DB) is needed only to start the search engine and to tell a service
the idle policy unloaded. NAME may also be phone, the practice phone (a virtual phone on your machine for phone
tasks), which is never part of the stack, `nsf start` or setup: named only, and only with status, start and stop;
start says first whether your machine can host it and downloads nothing without your yes (or --yes).
Exit code 0: all done; 3: one needs attention; 2: an error; 130: stopped with Ctrl-C (a download continues where it
stopped when it is run again). probe: 0 every required check passed; 3 one failed; 4 nothing failed, but not
everything could be checked.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

ACTIONS = ("status", "start", "stop", "restart", "wait", "fetch", "verify", "probe")
OLD_RECORD = ("this setup is from an earlier version, without the search engine, the local model, memory by meaning "
              "and voice: run `nsf setup` to add them")


def read_record(path) -> dict:
    """{"stack", "on_demand", "db", "record", "version", "profile", "without", "providers", "problem"?}: what a
    setup record chose. Version 2: its profile, its stack, the on-demand services it installed ("on_demand": the
    vision model, listed but never started by `nsf start`), the parts the owner left out ("without") and the provider
    chosen for a service that does not run as today's containers ("providers", {service: provider id}; none in a
    record written before MS-18a, or on Linux). Version 1 (written before
    the stack services were part of setup) is a core install that chose nothing ("without" None), as `nsf start`
    reads it. No record, or one that cannot be read or is not used (setup_record.read_setup_record: `nsf start`'s
    own check, a file of this account others cannot write): all four services, no on-demand one, nothing chosen, and
    "problem" says why in one line."""
    from ..setup_record import RecordRefused, read_setup_record
    from .services import NAMES, ON_DEMAND
    out = {"stack": list(NAMES), "on_demand": [], "db": None, "record": None, "version": None, "profile": None,
           "without": None, "providers": {}}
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
    on_demand = data.get("on_demand")
    if isinstance(on_demand, list):
        out["on_demand"] = [name for name in ON_DEMAND if name in on_demand]
    out["profile"] = "core" if data.get("profile") == "core" else "full"
    without = data.get("without")
    out["without"] = [str(name) for name in without if isinstance(name, str)] if isinstance(without, list) else []
    chosen = data.get("providers")
    if isinstance(chosen, dict):
        out["providers"] = {name: chosen[name] for name in (*NAMES, *ON_DEMAND)
                            if isinstance(chosen.get(name), str) and chosen[name]}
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


def _phone_line(host) -> dict:
    """`nsf services status phone`: phone_status, and when it is not running, whether your machine can host it."""
    from . import services
    phone = services.ON_DEMAND_DEVICES["phone"]
    item = dict(services.phone_status(host), label=phone.label, gives=phone.gives, fix="nsf services start phone")
    if item["state"] != "ready":
        pre = services.phone_preflight(host)
        if not pre["ok"]:
            item.update(state="cannot_run", plain=services.STATES["cannot_run"], detail=pre["detail"], fix=pre["fix"])
    return item


def _phone_start(a, host, tell) -> dict:
    """`nsf services start phone`: phone_ensure, which downloads nothing without consent: --yes, or one question at
    a terminal; without a yes, it needs attention and says how to give it."""
    from . import services
    from ..setup_cli import ASK, _tty
    out = services.phone_ensure(host, consent=a.yes, progress=tell)
    if out["status"] != "needs consent":
        return out
    if not a.json and _tty():
        try:
            answer = ASK.line(f"{out['detail'][0].upper() + out['detail'][1:]}. Download them from the internet now? "
                              "[Y/n] ")
        except EOFError:
            answer = "n"
        if answer.strip().lower() in ("", "y", "yes"):
            return services.phone_ensure(host, consent=True, progress=tell)
    return services._result("phone", "needs attention", f"{out['detail']}, which needs your yes",
                            "nsf services start phone --yes")


def _act(a, names, host, db, tell) -> list[dict]:
    from . import services
    out = []
    for name in names:
        if name == "phone":
            out.append(_phone_start(a, host, tell) if a.action == "start" else services.phone_stop(host))
        elif a.action == "start":
            out.append(services.start(name, host, db=db, progress=tell, timeout=a.timeout))
        elif a.action == "stop":
            out.append(services.stop(name, host, db=db))
        elif a.action == "restart":
            out.append(services.restart(name, host, db=db, progress=tell, timeout=a.timeout))
        else:
            out.append(services.wait(name, host, db=db, progress=tell, timeout=a.timeout))
    return out


def _mac_control(report) -> None:
    """On a Mac (MS-19), the control M7 (AM-6.11) as one more required check of the search engine: from inside its
    container, this Mac's own services must not answer, and the internet must. A control that fails stops the
    container (decision D1: search stays blocked). Nothing is added on Linux, whose search engine is the Spark's."""
    from . import contract, native_search, services
    host = services.Host()
    native = services._native("search", host)
    if native is None:
        return
    if not native.engine_answers(host._home()):
        status, detail = "not_run", "the search engine's virtual machine does not run"
    else:
        found = native_search.control(host, native)
        status = found["verdict"] if found["verdict"] in ("pass", "fail") else "cannot_check"
        detail = found.get("detail") or "the control gave no detail"
        if status != "pass" and native_search._container_state(native, host._home()) == "running":
            native_search.container(host, native).stop()
            detail += "; the search engine was stopped (decision D1)"
    report["m7"] = status                 # contract.plain's first lines then say that a failing engine is stopped
    search = next(s for s in report["services"] if s["service"] == "search")
    search["results"].append({"row": "M7", "endpoint": "search", "status": status, "required": True,
                              "detail": f"this Mac's own services from inside the search engine: {detail}",
                              "shape": {}, "ms": 0})
    every = [r for s in report["services"] for r in s["results"]]
    report["summary"] = {k: sum(1 for r in every if r["status"] == k) for k in contract.STATUSES}
    report["required_not_passed"] = [f"{r['row']}:{r['endpoint']}" for r in every
                                     if r["required"] and r["status"] in ("fail", "not_run", "cannot_check")]
    report["exit"] = contract.exit_code(report)


def _probe(a, names) -> int:
    """`nsf services probe`: the checks of `stack.contract`, then the report (plain lines or --json) and, with --out,
    one write of the JSON report to a file that did not exist. The checks open nothing for writing."""
    from . import contract
    if not names:
        print("nsf services: nothing to check: name a service, for example nsf services probe model", file=sys.stderr)
        return 2
    if a.out is not None and (a.out.exists() or not a.out.parent.is_dir()):
        print("nsf services: the file already exists" if a.out.exists() else "nsf services: the file cannot be written",
              file=sys.stderr)
        return 2
    try:
        report = contract.probe(names, offline=a.offline, random_weights=a.random_weights)
    except KeyboardInterrupt:
        print("\nnsf services: stopped (Ctrl-C). Nothing was changed.", file=sys.stderr)
        return 130
    except ValueError:
        print("nsf services: the service rows cannot be read", file=sys.stderr)
        return 2
    if "search" in names:
        _mac_control(report)
    code, problem = report["exit"], None
    if a.out is not None:
        try:
            with open(a.out, "x", encoding="utf-8") as fh:
                fh.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
        except FileExistsError:
            problem = "the file already exists"
        except OSError:
            problem = "the file cannot be written"
    if a.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print("\n".join(contract.plain(report)))
    if problem:
        print(f"nsf services: {problem}", file=sys.stderr)
        return 2
    return code


def _main(a):
    from . import services
    from ..setup_cli import setup_record_path
    probing = a.action == "probe"
    if not probing and (a.out is not None or a.offline or a.random_weights):
        print("nsf services: --out and --offline belong to probe" if not a.random_weights else
              "nsf services: --random-weights belongs to probe", file=sys.stderr)
        return 2
    if probing and (a.yes or a.timeout is not None or a.db is not None):
        print("nsf services: probe takes no --yes, --timeout or --db", file=sys.stderr)
        return 2
    found = read_record(a.record or setup_record_path())
    # the on-demand services the record installed (the vision model) are listed, stopped, fetched and checked with
    # the stack, but never started or waited for without their name: a step starts one when it needs it
    names = a.names or found["stack"] + (found["on_demand"] if a.action in ("status", "stop", "fetch", "verify")
                                         else [])
    if not names and not probing:
        print(f"nsf services: {OLD_RECORD}" if found["version"] == 1 else "nsf services: this is a core install, "
              "without the stack services (nsf setup --full adds them; nsf services status NAME shows one)",
              file=sys.stderr)
    known = services.NAMES if probing else tuple(services.STACK)      # the contract rows cover the four only
    if a.action in ("status", "start", "stop"):
        known += tuple(services.ON_DEMAND_DEVICES)                    # the practice phone: named only (B7)
    unknown = [name for name in names if name not in known]
    if unknown:
        also = " (the practice phone takes status, start and stop only)" if "phone" in unknown else ""
        print(f"nsf services: unknown service {', '.join(unknown)} (one of {', '.join(known)}){also}",
              file=sys.stderr)
        return 2
    if probing:
        return _probe(a, names)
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
            report["services"] = [_phone_line(host) if name == "phone" else services.status(name, host, db=db)
                                  for name in names]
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
                                        "voice): status, start, stop, restart, wait, fetch, verify, probe",
                       description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", nargs="?", default="status", choices=ACTIONS, help="status (default), start, stop, "
                                                                               "restart, wait, fetch, verify or probe")
    p.add_argument("names", nargs="*", metavar="NAME", help="search, model, memory or voice (default: the stack, and "
                                                            "for status, stop, fetch and verify the vision model when "
                                                            "setup installed it), or vision (the vision model: a step "
                                                            "that needs it starts it), or phone (the practice phone: "
                                                            "status, start, stop)")
    p.add_argument("--db", type=Path, help="the individual's database (default: the setup record's, else $NSF_DB)")
    p.add_argument("--record", type=Path, help="the setup record (default ~/.config/neuroscifi/setup.json)")
    p.add_argument("--timeout", type=float, metavar="S", help="start, restart, wait: seconds to wait for each "
                                                              "service (default: its own limit)")
    p.add_argument("--yes", action="store_true", help="fetch, start phone: download without asking")
    p.add_argument("--json", action="store_true", help="print the report as JSON, with the detail")
    p.add_argument("--out", type=Path, metavar="FILE", help="probe: also write the JSON report to FILE, a file that "
                                                            "does not exist yet")
    p.add_argument("--offline", action="store_true", help="probe: leave out the search that reaches the internet")
    p.add_argument("--random-weights", action="store_true", help="probe: the model has random weights (a test model): "
                                                                 "its tool call is required of the runtime's grammar")
    p.set_defaults(handler=_main)
