#!/usr/bin/env python3
"""Print the commands with which a person arms a sealed five-night run. It runs none of them.

    PYTHONPATH=src python scripts/continual/arm.py --seal SEAL --executable NSF --home HOME --worker UNIT --requests DIR
                                                    --evidence DIR

It refuses (exit 2, no command printed) without the owner's recorded decision D-C1 for this very seal, for a rehearsal's
seal, and once the first window is less than an hour away. DIR of --requests holds <id>.txt for each planned request.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shlex
import sys
import time

from neuroscifi.acceptance.continual import live
from preflight import FOLDERS

REPO = Path(__file__).resolve().parents[2]
LEAD = 3600.0                   # seconds that must be left before the first planned time


def commands(sealed: dict, executable, home: Path, worker: str, requests: Path, evidence: Path, seal_file: Path) -> list[str]:
    """One transient user timer for each planned thing. Nothing here is executed."""
    def timer(name, at, *words):
        when = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(at))
        return shlex.join(["systemd-run", "--user", f"--unit=nsf-five-nights-{name}", f"--on-calendar={when}",
                           "--timer-property=AccuracySec=1s", "--expand-environment=no", *map(str, words)])
    db, out = sealed["profile"], []
    # (the service manager hands the owner's folders to every unit; without them the product keeps to the test home)
    clear = [word for name in (*FOLDERS, "NSF_DB") for word in ("-u", name)]
    for e in sealed["schedule"]:
        if e["kind"] == "restart":
            out.append(timer("restart", e["at"], "systemctl", "--user", "restart", worker))
        else:
            ask = f"exec {shlex.join([str(executable), 'web', 'ask', '--queue', '--db', db])} " \
                  f"\"$(cat {shlex.quote(str(requests / (e['id'] + '.txt')))})\""
            out.append(timer(f"ask-{e['id']}", e["at"], "/usr/bin/env", *clear, f"HOME={home}", "/bin/sh", "-c",
                             ask))
    for n, (_, end) in enumerate(sealed["windows"], 1):
        before = ["--previous", evidence / f"cycle-{n - 1}.json"] if n > 1 else []
        read = shlex.join(map(str, [sys.executable, REPO / "scripts/continual/cycle_evidence.py", "--seal", seal_file,
                                    "--night", n, "--executable", executable, *before, "--out",
                                    evidence / f"cycle-{n}.json"]))
        count = f'"$(systemctl --user show -P NRestarts {shlex.quote(worker)})"'
        out.append(timer(f"evidence-{n}", end + live.EVIDENCE_AFTER, "/usr/bin/env", f"PYTHONPATH={REPO / 'src'}",
                         "/bin/sh", "-c", f"exec {read} --manager-restarts {count}"))
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Print the commands that arm a sealed run. Runs none of them.")
    parser.add_argument("--seal", type=Path, required=True)
    parser.add_argument("--executable", type=Path, required=True, help="the installed nsf the service runs")
    parser.add_argument("--home", type=Path, required=True, help="the home folder of the test service, never your own")
    parser.add_argument("--worker", required=True, help="the name of the worker's user unit")
    parser.add_argument("--requests", type=Path, required=True, help="the evaluator's folder with the sealed requests")
    parser.add_argument("--evidence", type=Path, required=True, help="the folder the nightly evidence goes to")
    args = parser.parse_args(argv)
    try:
        said = live.decision()
        sealed = live.checked(json.loads(live.guard(args.seal).read_text()))
        if said["seal"] != sealed["sha256"]:
            raise live.Refused("the owner decided about another seal")
        if sealed["label"] != "live":
            raise live.Refused("this seal is of a rehearsal")
        if str(args.home.resolve()) in map(os.path.realpath, live.homes()):
            raise live.Refused("the test service must not run in your own home folder")
        live.outside(args.evidence / "cycle-1.json", sealed["profile"])
        first = min([sealed["windows"][0][0], *(e["at"] for e in sealed["schedule"])])
        if live.real_clock().now > first - LEAD:
            raise live.Refused("less than an hour is left before the first planned time; seal a new run")
        printed = commands(sealed, live.guard(args.executable), args.home.resolve(), args.worker, args.requests.resolve(),
                           args.evidence.resolve(), args.seal.resolve())
    except (live.Refused, OSError, ValueError) as why:
        print(f"arm: refused: {why}. No command was printed and nothing was started.", file=sys.stderr)
        return 2
    if sealed["unchecked"]:
        print(f"# Confirm these yourself first: {', '.join(sealed['unchecked'])}")
    print("# Nothing has been started. A person types these; after the last one, nobody touches the machine's profile.")
    print("\n".join(printed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
