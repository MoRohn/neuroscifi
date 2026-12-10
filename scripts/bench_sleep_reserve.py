#!/usr/bin/env python3
"""The allowance reserve for the sleep window, measured on development seeds (RECURSIVE R1-C;
src/neuroscifi/acceptance/cognition/sleep_reserve.py has the arms, the record and the words). Offline and
deterministic per seed (apart from wall seconds): no model is called and no connection is made; every run stages its
own temporary individual. Only the development split runs: any other split is refused before a world is generated.
The words are development words under RECURSIVE-1, never a verdict of the Sleep registration.

  python scripts/bench_sleep_reserve.py run --split development --n 2 --cycles 3 --out smoke.json
  python scripts/bench_sleep_reserve.py run --split development --n 60 --cycles 14 \
      --out docs/quality/evidence/learning_reserve_dev_14.json.gz
  python scripts/bench_sleep_reserve.py verdict --record docs/quality/evidence/learning_reserve_dev_14.json.gz \
      --out docs/quality/evidence/learning_reserve_dev_14_verdict.json

`run` writes the record (gzipped when --out ends in .gz): the command, the tree's commit, the digests (the frozen
sleep harness's and this harness's module), the rotation caveat, one row per instance and arm. `verdict` refuses a
record whose digests are not the files' now, then prints (or writes) the controls, the words per candidate and the
table per arm: opportunity, tasks queued by Sleep, displaced daytime work, PA with its interval against E and S0,
growth against E, used_later.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from neuroscifi.acceptance.cognition import sleep_reserve  # noqa: E402
from neuroscifi.acceptance.mcs import rule, stats  # noqa: E402


def _commit() -> dict:
    def git(*args):
        try:
            return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return None
    return {"commit": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain"))}


def _json_safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


def write(value, out) -> None:
    text = json.dumps(_json_safe(value), indent=1) + "\n"
    if not out:
        sys.stdout.write(text)
        return
    if str(out).endswith(".gz"):
        with gzip.open(out, "wt", encoding="utf-8") as fh:
            fh.write(text)
    else:
        Path(out).write_text(text)
    print(f"wrote {out}", file=sys.stderr)


def read(path) -> dict:
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def _arms(text: str) -> tuple:
    if text == "all":
        return sleep_reserve.ARMS
    arms = tuple(a for a in text.split(",") if a)
    unknown = sorted(set(arms) - set(sleep_reserve.ARMS))
    if unknown or not arms:
        raise SystemExit(f"unknown arms: {', '.join(unknown) or '(none)'}; known: {', '.join(sleep_reserve.ARMS)} "
                         "or all")
    return arms


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="action", required=True)
    r = sub.add_parser("run", help="run the arms on the first n development instances")
    r.add_argument("--split", default=sleep_reserve.SPLIT)
    r.add_argument("--n", type=int, required=True)
    r.add_argument("--cycles", type=int, default=14)
    r.add_argument("--arms", default="all")
    r.add_argument("--out")
    v = sub.add_parser("verdict", help="the development words of a record")
    v.add_argument("--record", required=True)
    v.add_argument("--out")
    a = p.parse_args(argv)
    if a.action == "run":
        if a.split != sleep_reserve.SPLIT:
            raise SystemExit(f"refused: this harness runs the {sleep_reserve.SPLIT} split only (not {a.split!r}); "
                             "no held-out set is opened or spent by it")
        if a.n < 1 or a.cycles < 1:
            raise SystemExit("--n and --cycles are at least 1")
        arms = _arms(a.arms)

        def progress(k, total, world, seed):
            print(f"instance {k}/{total}: {world}/{seed}", file=sys.stderr, flush=True)
        record = sleep_reserve.run(a.split, a.n, a.cycles, arms, stats, progress=progress)
        record = {"command": "python scripts/bench_sleep_reserve.py " + " ".join(argv), "tree": _commit()} | record
        write(record, a.out)
        return 0
    record = read(a.record)
    write(sleep_reserve.verdict(record, rule, stats), a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
