#!/usr/bin/env python3
"""Seal the frozen inputs of one five-night run as hashes. It starts nothing and reads no request, only their hashes.

    PYTHONPATH=src python scripts/continual/seal.py --db PROFILE --executable NSF --unit UNIT --schedule FILE --out SEAL

The preflight runs again; anything absent but the owner's decision refuses the seal. FILE lists the run's requests by id,
time and sha256 (docs/continual/FIVE_NIGHTS.md), written by whoever sealed them. Exit 2: refused, nothing written.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile

from neuroscifi.acceptance.continual import live
from preflight import look


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Seal the inputs of a five-night run as hashes. Starts nothing.")
    parser.add_argument("--db", required=True, help="the test profile's database, never your own")
    parser.add_argument("--executable", required=True, help="the installed nsf the service runs")
    parser.add_argument("--unit", type=Path, help="the service's unit file")
    parser.add_argument("--schedule", type=Path, required=True, help="ids, times and hashes of the planned requests")
    parser.add_argument("--simulated-now", type=float, help="rehearse at this time; the run is labelled simulated")
    parser.add_argument("--out", type=Path, required=True, help="the seal, a new file outside the profile's folder")
    args = parser.parse_args(argv)
    clock = live.real_clock() if args.simulated_now is None else live.injected_clock(args.simulated_now)
    try:
        out = live.outside(args.out, args.db)
        planned = live.guard(args.schedule).read_bytes()
        lines, captured, said, made = look(args.db, args.executable, args.unit, clock)
        with tempfile.TemporaryDirectory() as scratch:
            sealed = live.seal(live.take(args.db, Path(scratch)), lines, captured, said, made, planned, clock)
    except (live.Refused, OSError) as why:
        print(f"seal: refused: {why}. Nothing was written.", file=sys.stderr)
        return 2
    out.write_text(json.dumps(sealed, indent=1, sort_keys=True) + "\n")
    print(f"{sealed['label']} run {sealed['sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
