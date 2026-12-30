#!/usr/bin/env python3
"""Write the evidence of one scheduled Sleep cycle of a sealed run, read from a copy of its profile.

    PYTHONPATH=src python scripts/continual/cycle_evidence.py --seal SEAL --night N --executable NSF [--previous FILE]
                                                              [--manager-restarts COUNT] --out FILE

Run it after window N ends and before the next begins. COUNT is the service manager's NRestarts for the worker's unit;
without it a worker that changed between two nights voids the run. Exit 0: written, nothing voids the run. 1: written, and
it is void (the reasons are printed). 2: refused, nothing written.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile

from neuroscifi.acceptance.continual import live
from preflight import REPO, build


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Write the evidence of one Sleep cycle. Reads a copy of the profile.")
    parser.add_argument("--seal", type=Path, required=True)
    parser.add_argument("--night", type=int, required=True)
    parser.add_argument("--executable", type=Path, required=True, help="the installed nsf the service runs")
    parser.add_argument("--previous", type=Path, help="the record of the cycle before")
    parser.add_argument("--manager-restarts", type=int, help="the service manager's count of restarts of the worker")
    parser.add_argument("--simulated-now", type=float, help="rehearse at this time; the record is labelled simulated")
    parser.add_argument("--out", type=Path, required=True, help="a new file outside the profile's folder")
    args = parser.parse_args(argv)
    clock = live.real_clock() if args.simulated_now is None else live.injected_clock(args.simulated_now)
    try:
        sealed = live.checked(json.loads(live.guard(args.seal).read_text()))
        out = live.outside(args.out, sealed["profile"])
        previous = json.loads(live.guard(args.previous).read_text()) if args.previous else None
        with tempfile.TemporaryDirectory() as scratch:
            record = live.night(live.take(sealed["profile"], Path(scratch)), sealed, args.night, previous, clock,
                                build=build(REPO, args.executable), manager_restarts=args.manager_restarts)
    except (live.Refused, OSError, ValueError) as why:
        print(f"cycle_evidence: refused: {why}. Nothing was written.", file=sys.stderr)
        return 2
    out.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n")
    print(f"cycle {record['night']} ({record['label']}): {len(record['learning']['steps'])} learning steps")
    for v in record["interventions"]:
        print(f"void: {v['why']} {v['ref']}")
    return 1 if record["interventions"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
