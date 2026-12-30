#!/usr/bin/env python3
"""The verdicts of a five-night run from its seal, its cycle records and the evaluator's observations.

    PYTHONPATH=src python scripts/continual/verdict.py [--seal SEAL [--cycles FILE...] [--observations FILE]] [--out FILE]

Without a seal it says what is true of a run that was never started: incomplete. Records made on a simulated clock never
give a live verdict; what the rules say of them is printed as a rehearsal. Exit 0: a live pass. 1: anything else. 2: refused.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from neuroscifi.acceptance.continual import live


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Give the verdicts of a five-night run.")
    parser.add_argument("--seal", type=Path)
    parser.add_argument("--cycles", type=Path, nargs="*", default=[], help="the cycle records, in order")
    parser.add_argument("--observations", type=Path, help="a JSON list of the evaluator's own observations")
    parser.add_argument("--out", type=Path, help="write the whole result here as JSON")
    args = parser.parse_args(argv)
    try:
        sealed, *records = [json.loads(live.guard(p).read_text()) if p else None for p in (args.seal, *args.cycles)]
        seen = json.loads(live.guard(args.observations).read_text()) if args.observations else []
        out = live.outside(args.out, sealed["profile"]) if args.out and sealed else args.out and live.guard(args.out)
        result = live.verdict(sealed, records, seen)
    except (live.Refused, OSError, ValueError) as why:
        print(f"verdict: refused: {why}.", file=sys.stderr)
        return 2
    print(f"live run: {result['verdict']['word']} ({', '.join(result['verdict']['reasons']) or 'every check met'})")
    if result["rehearsal"]:
        r = result["rehearsal"]
        print(f"rehearsal, {r['scope']}, no evidence of a live run: {r['word']} ({', '.join(r['reasons'])})")
    for v in result["void_reasons"]:
        print(f"void: {v['why']} {v['ref']}")
    for name, claim in result["claims"].items():
        print(f"{name}: {claim['word']} ({', '.join(claim['reasons'])})")
    print(f"last verified checkpoint: {result['last_verified_checkpoint']}")
    if out:
        out.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    return 0 if result["verdict"]["word"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
