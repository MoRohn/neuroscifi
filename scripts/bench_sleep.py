#!/usr/bin/env python3
"""The sleep programme's harness runs (package S2-B; docs/sleep/PREREGISTRATION.md). Offline and deterministic per
seed (apart from wall seconds): no model is called and no connection is made; every run stages its own temporary
individual.

  python scripts/bench_sleep.py run --split development --n 4 --cycles 14 --arms all --out dev.json
  python scripts/bench_sleep.py run --split development --n 60 --set breadth_floor=0.1 --out tune.json
  python scripts/bench_sleep.py verdict --record dev.json --out dev_verdict.json
  python scripts/bench_sleep.py size --record dev.json
  python scripts/bench_sleep.py policies --record held.json --verdict held_verdict.json --out PATH
  python scripts/bench_sleep.py run --split held_out_1 --n N --development-verdict dev_verdict.json --out held.json

`run` writes one JSON record: the command (relative paths), the tree's commit, the digests of the thresholds, the
generator, the splits, the seed sets, the preregistration and the arm module, the failures first, then one row per
instance and arm (sleep_bench.run_instance). Instances are the split's seeds in ascending order, each on every world
of its family, the first n of them. `--set name=value` runs a candidate at another value within its bounds: on
development the value is first appended to the tuning ledger (at most six values per candidate; preregistration 4);
on a held-out set the value must already be logged there.

A held-out set is refused unless the seed ledger already holds its spend line (written by the lead in S2-D, never
here) and the development verdict given shows P-13 supported and P-14 harmful (sleep_bench.held_out_refusal); the
refusal happens before any world is generated.

`verdict` applies the registered rule (sleep_bench.verdict: judge_h1 for H1, rule.decide for H2 and the planted
arms) and prints the words: H1 intact, degraded, inconclusive or void (never "supported"); H2 and the planted arms
supported, unsupported, harmful, inconclusive, not_exercised (reported as "not supported: not exercised by this
world") or void. `size` is Part 2's n (sleep_worlds.instances_required over every sized condition; floor 30,
ceiling 200, even). `policies` writes what sleep's phase E lists: each candidate's verdict word and the evidence
file's name, or not_run when no record is given.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from neuroscifi.acceptance.cognition import sleep_arms, sleep_bench, sleep_splits  # noqa: E402
from neuroscifi.acceptance.mcs import rule, stats  # noqa: E402

LEDGER = ROOT / "docs" / "quality" / "evidence" / "sleep_seed_ledger.json"
TUNING = ROOT / "docs" / "quality" / "evidence" / "sleep_tuning_ledger.jsonl"
POLICY_VERDICTS = (
    ROOT / "src" / "neuroscifi" / "sleep" / "data" / "policy_verdicts.json"
)
SPLITS = ("development",) + sleep_splits.HELD_OUT


def _commit() -> dict:
    def git(*args):
        try:
            return subprocess.run(
                ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
            ).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return None

    return {
        "commit": git("rev-parse", "HEAD"),
        "dirty": bool(git("status", "--porcelain")),
    }


def _relative(arg: str) -> str:
    """An argument as the record keeps it: a path inside the checkout relative to it; one outside it by its name."""
    try:
        p = Path(arg)
        if p.is_absolute():
            return (
                str(p.resolve().relative_to(ROOT))
                if p.resolve().is_relative_to(ROOT)
                else f"<outside>/{p.name}"
            )
    except (OSError, ValueError):
        pass
    return arg


def command(argv) -> str:
    return 'cd "$REPO" && python scripts/bench_sleep.py ' + " ".join(
        _relative(a) for a in argv
    )


def _json_safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


def write(value, out) -> None:
    text = json.dumps(_json_safe(value), indent=1, sort_keys=False) + "\n"
    if out:
        Path(out).write_text(text)
        print(f"wrote {out}")
    else:
        sys.stdout.write(text)


def _arms(text: str) -> tuple:
    if text in sleep_bench.ARM_SETS:
        return sleep_bench.ARM_SETS[text]
    arms = tuple(a for a in text.split(",") if a)
    unknown = sorted(set(arms) - set(sleep_bench.ARMS))
    if unknown or not arms:
        raise SystemExit(
            f"unknown arms: {', '.join(unknown) or '(none)'}; known: {', '.join(sleep_bench.ARMS)} or "
            f"a set: {', '.join(sleep_bench.ARM_SETS)}"
        )
    return arms


def _settings(pairs) -> dict:
    out = {}
    for pair in pairs or ():
        name, sep, text = pair.partition("=")
        if not sep or name not in sleep_arms.CANDIDATES:
            raise SystemExit(
                f"--set takes candidate=value; candidates: {', '.join(sleep_arms.CANDIDATES)}"
            )
        value = json.loads(text) if text not in ("owner", "rotation") else text
        if not sleep_arms.valid(name, value):
            raise SystemExit(f"{name}={text} lies outside its registered bounds")
        out[name] = value
    return out


def logged(path) -> list:
    path = Path(path)
    return (
        [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        if path.exists()
        else []
    )


def tuning_refusal(split, carried, path) -> str | None:
    """None when the values may run; else why not. Development: a candidate that already has six distinct logged
    values cannot take a seventh. A held-out set: every value must already be logged."""
    lines = logged(path)
    for name, value in carried.items():
        seen = []
        for line in lines:
            if line.get("candidate") == name and line.get("value") not in seen:
                seen.append(line.get("value"))
        if split in sleep_splits.HELD_OUT:
            if value not in seen:
                return f"{name}={value!r} was never logged on development; a held-out look runs logged values only"
        elif value not in seen and len(seen) >= sleep_arms.CARRY_LIMIT:
            return f"{name} already has {sleep_arms.CARRY_LIMIT} logged values; no seventh (preregistration 4)"
    return None


def log_values(carried, path, commit) -> None:
    """Append one line per value BEFORE the run (preregistration 4: each logged first)."""
    lines = logged(path)
    with Path(path).open("a") as fh:
        for name, value in carried.items():
            if any(
                x.get("candidate") == name and x.get("value") == value for x in lines
            ):
                continue
            fh.write(
                json.dumps(
                    {
                        "at": datetime.datetime.now(datetime.UTC).strftime(
                            "%Y-%m-%dT%H:%M:%SZ"
                        ),
                        "commit": commit,
                        "split": "development",
                        "candidate": name,
                        "value": value,
                    }
                )
                + "\n"
            )


def cmd_run(args, argv) -> int:
    arms = _arms(args.arms)
    carried = _settings(args.set)
    if args.split in sleep_splits.HELD_OUT:
        ledger = json.loads(Path(args.ledger).read_text())
        dev = (
            json.loads(Path(args.development_verdict).read_text())
            if args.development_verdict
            else None
        )
        spends = [
            e
            for e in ledger.get("entries", [])
            if e.get("set") == args.split and e.get("event") == "spend"
        ]
        seeds = list(spends[-1].get("seeds") or []) if spends else []
        why = sleep_bench.held_out_refusal(args.split, seeds, ledger, dev)
        if why is None and args.n != 2 * len(seeds):
            why = f"--n {args.n} is not twice the spend line's {len(seeds)} seeds"
        if why is not None:
            print(f"refused: {why}", file=sys.stderr)
            return 2
    why = tuning_refusal(args.split, carried, args.tuning_ledger) if carried else None
    if why is not None:
        print(f"refused: {why}", file=sys.stderr)
        return 2
    tree = _commit()
    if carried and args.split == "development":
        log_values(carried, args.tuning_ledger, tree["commit"])
    started = time.perf_counter()
    rows = []
    for spec, seed in sleep_bench.instances(args.split, args.n):
        t = time.perf_counter()
        rows.append(
            sleep_bench.run_instance(
                spec, seed, arms, stats, cycles=args.cycles, carried=carried
            )
        )
        print(
            f"{spec['name']}/{seed}: {time.perf_counter() - t:.1f} s", file=sys.stderr
        )
    failures = [
        {"world": i["world"], "seed": i["seed"], "arm": a, "failed": r["failed"]}
        for i in rows
        for a, r in i["arms"].items()
        if "failed" in r
    ]
    walls = {
        a: [
            i["arms"][a]["wall_seconds"] for i in rows if "wall_seconds" in i["arms"][a]
        ]
        for a in arms
    }
    record = {
        "schema": sleep_bench.SCHEMA,
        "failures": failures,
        "command": command(argv),
        **tree,
        "split": args.split,
        "n": len(rows),
        "cycles": args.cycles,
        "arms": list(arms),
        "carried": carried,
        "digests": sleep_bench.digests(),
        "label": "in synthetic worlds driven through the real modules; the generator family is readable by "
        "every agent",
        "wall_seconds": {
            "total": time.perf_counter() - started,
            "per_arm_mean": {
                a: (sum(w) / len(w) if w else None) for a, w in walls.items()
            },
        },
        "instances": rows,
    }
    write(record, args.out)
    return 0


def _load(path):
    return json.loads(Path(path).read_text())


def cmd_verdict(args, argv) -> int:
    record = _load(args.record)
    out = sleep_bench.verdict(record, rule, stats, reading=args.reading)
    out = {"record": Path(args.record).name, "command": command(argv)} | out
    for name, word in sleep_bench.words(out).items():
        print(f"{name}: {word}")
    if args.out:
        write(out, args.out)
    return 0


def cmd_size(args, argv) -> int:
    record = _load(args.record)
    if record["split"] != "development":
        raise SystemExit("Part 2's n is sized on a development record only")
    reading = args.reading or sleep_bench.verdict(record, rule, stats)["reading"]
    out = sleep_bench.size(record, stats, reading=reading) | {
        "reading": reading,
        "record": Path(args.record).name,
        "command": command(argv),
    }
    print(out["note"])
    if args.out:
        write(out, args.out)
    return 0


def cmd_policies(args, argv) -> int:
    verdict = _load(args.verdict) if args.verdict else None
    if verdict is not None and verdict.get("record") != Path(args.record or "").name:
        raise SystemExit("--verdict must be the verdict of --record")
    out = {
        "schema": "neuroscifi/sleep/policy_verdicts/v1",
        "command": command(argv),
        "policies": sleep_bench.policy_verdicts(verdict, args.record),
    }
    write(out, args.out)
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--split", choices=SPLITS, required=True)
    r.add_argument("--n", type=int, required=True)
    r.add_argument("--cycles", type=int, default=14)
    r.add_argument("--arms", default="all")
    r.add_argument("--set", action="append")
    r.add_argument("--out")
    r.add_argument("--ledger", default=str(LEDGER))
    r.add_argument("--tuning-ledger", default=str(TUNING))
    r.add_argument("--development-verdict")
    v = sub.add_parser("verdict")
    v.add_argument("--record", required=True)
    v.add_argument("--reading", choices=("all", "fallback"))
    v.add_argument("--out")
    s = sub.add_parser("size")
    s.add_argument("--record", required=True)
    s.add_argument("--reading", choices=("all", "fallback"))
    s.add_argument("--out")
    q = sub.add_parser("policies")
    q.add_argument("--record")
    q.add_argument("--verdict")
    q.add_argument("--out", default=str(POLICY_VERDICTS))
    args = p.parse_args(argv)
    if args.cmd == "run" and args.n < 1:
        raise SystemExit("--n must be at least 1")
    return {
        "run": cmd_run,
        "verdict": cmd_verdict,
        "size": cmd_size,
        "policies": cmd_policies,
    }[args.cmd](args, argv)


if __name__ == "__main__":
    sys.exit(main())
