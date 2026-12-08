#!/usr/bin/env python3
"""The sleep programme's harness runs (package S2-B; docs/sleep/PREREGISTRATION.md). Offline and deterministic per
seed (apart from wall seconds): no model is called and no connection is made; every run stages its own temporary
individual.

  python scripts/bench_sleep.py run --split development --n 4 --cycles 14 --arms all --out dev.json
  python scripts/bench_sleep.py run --split development --n 60 --set breadth_floor=0.1 --out tune.json
  python scripts/bench_sleep.py verdict --record dev.json --out dev_verdict.json
  python scripts/bench_sleep.py size --record dev.json
  python scripts/bench_sleep.py run --split held_out_1 --n N --development-verdict dev_verdict.json --out ho1.json
  python scripts/bench_sleep.py run --split held_out_2 --n N --development-verdict dev_verdict.json \
      --held-out-1-verdict ho1_verdict.json --out ho2.json
  python scripts/bench_sleep.py policies --held-out-1-verdict ho1_verdict.json --held-out-2-verdict ho2_verdict.json

`run` writes one JSON record: the failures first, the command (relative paths), the tree's commit, the digests of
the thresholds, the generator, the splits, the seed sets, the preregistration and the arm module, the reading and
its fallback statement, then one row per instance and arm (sleep_bench.run_instance). Instances are the split's
seeds in ascending order, each on every world of its family, the first n of them. On development every candidate
value an S+ arm runs at (the registered candidate value, or `--set name=value` within its bounds) is first appended
to the tuning ledger (`--tuning-ledger`; at most six values per candidate; preregistration 4); on a held-out set a
`--set` value must already be logged there.

A held-out set opens only through sleep_bench.open_held_out, before any world is generated: the committed seed
ledger's spend line (written by the lead in S2-D, never here; any other `--ledger` is refused), a clean tree at the
spend line's commit, the spend line's arms and n, the development verdict (P-13 supported, P-14 harmful, at least n
complete instances, its record named by SHA-256) and, for held_out_2, a held_out_1 verdict at the same n that
supported a candidate. The held-out record keeps the development verdict's reading.

`verdict` refuses a record whose digests are not the pinned ones, and `--reading` on a held-out record. It prints
the failures, the reading and the fallback statement, the known differences, the label, the registered sentence and
the phase table first, then the words: H1 intact, degraded, inconclusive or void (never "supported"); H2 and the
planted arms supported, unsupported, harmful, inconclusive, not_exercised (reported as "not supported: not exercised
by this world") or void. `size` is Part 2's n (sleep_worlds.instances_required over every sized condition, with the
registered floor and ceiling, even). `policies` prints (or writes to `--out`) the file sleep's phase E reads
(sleep/data/policy_verdicts.json, report.policies()'s shape): supported only from a held-out look replicated on
held_out_2 at the same n; not_run for every policy without a held-out look.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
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

TUNING = ROOT / "docs" / "quality" / "evidence" / "sleep_tuning_ledger.jsonl"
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


def values_run(arms, carried) -> dict:
    """The value each candidate runs at in these arms: the carried one, else the registered candidate value."""
    out = {}
    for name, c in sleep_arms.CANDIDATES.items():
        if f"S+:{name}" in arms or "S+:all" in arms:
            out[name] = carried.get(name, c["candidate"])
    return out


def _file_sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cmd_run(args, argv) -> int:
    arms = _arms(args.arms)
    carried = _settings(args.set)
    opened = None
    if args.split in sleep_splits.HELD_OUT:
        try:
            opened = sleep_bench.open_held_out(
                args.split,
                args.n,
                arms,
                development_verdict=_load(args.development_verdict)
                if args.development_verdict
                else None,
                held_out_1_verdict=_load(args.held_out_1_verdict)
                if args.held_out_1_verdict
                else None,
                ledger_path=args.ledger,
            )
        except sleep_bench.HeldOutRefused as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
    why = tuning_refusal(args.split, carried, args.tuning_ledger) if carried else None
    if why is not None:
        print(f"refused: {why}", file=sys.stderr)
        return 2
    tree = _commit()
    values = values_run(arms, carried)
    if values and args.split == "development":
        why = tuning_refusal(args.split, values, args.tuning_ledger)
        if why is not None:
            print(f"refused: {why}", file=sys.stderr)
            return 2
        log_values(values, args.tuning_ledger, tree["commit"])
    started = time.perf_counter()
    rows = []
    for spec, seed in sleep_bench.instances(args.split, args.n):
        t = time.perf_counter()
        rows.append(
            sleep_bench.run_instance(
                spec,
                seed,
                arms,
                stats,
                cycles=args.cycles,
                carried=carried,
                opened=opened,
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
        "values": values,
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
    if (
        opened is not None
    ):  # section 5: a held-out look reads as its development verdict decided
        record["reading"], record["reading_from"] = (
            opened.reading,
            "the development verdict",
        )
        record["development_verdict"] = opened.development
        record["held_out_1_verdict"] = opened.held_out_1
    else:
        record["reading"], record["reading_from"] = sleep_bench.reading_of(record)
    record["fallback"] = sleep_bench.fallback_statement(
        record["reading"], sleep_bench.link_share(record)
    )
    write(record, args.out)
    return 0


def _load(path):
    return json.loads(Path(path).read_text())


def top_lines(out) -> list:
    """What the verdict output says first: failures, the reading and the fallback statement, the known differences,
    the label, the registered sentence and the phase table."""
    lines = [f"failures: {len(out['failures'])}"]
    lines += [
        f"  {f['world']}/{f['seed']} {f['arm']}: {f['failed']}" for f in out["failures"]
    ]
    fb = out["fallback"]
    lines.append(
        f"reading: {out['reading']} (from {out['reading_from']}; E's held-link share "
        f"{fb['E_held_link_share']}, link floor {fb['link_floor']})"
    )
    lines.append(f"fallback: {fb['statement']}")
    if fb["not_measurable"]:
        lines.append(f"not measurable: {', '.join(fb['not_measurable'])}")
    lines += [f"known difference: {d}" for d in out["known_differences"]]
    lines.append(f"label: {out['label']}")
    lines.append(f"sentence: {out['sentence']}")
    lines += out["phase_table"]
    return lines


def cmd_verdict(args, argv) -> int:
    record = _load(args.record)
    try:
        out = sleep_bench.verdict(record, rule, stats, reading=args.reading)
    except ValueError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    out = {
        "failures": out.pop("failures"),
        "record": Path(args.record).name,
        "record_sha256": _file_sha(args.record),
        "command": command(argv),
    } | out
    for line in top_lines(out):
        print(line)
    for name, word in sleep_bench.words(out).items():
        print(f"{name}: {word}")
    if args.out:
        write(out, args.out)
    return 0


def cmd_size(args, argv) -> int:
    record = _load(args.record)
    if record["split"] != "development":
        raise SystemExit("Part 2's n is sized on a development record only")
    reading = sleep_bench.reading_of(record, args.reading)[0]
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
    looks = {}
    for key, path in (
        ("held_out_1", args.held_out_1_verdict),
        ("held_out_2", args.held_out_2_verdict),
    ):
        looks[key] = (_load(path), _file_sha(path)) if path else None
    try:
        out = sleep_bench.policy_verdicts(**looks)
    except ValueError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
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
    r.add_argument("--ledger")  # held-out: only the committed ledger is accepted
    r.add_argument("--tuning-ledger", default=str(TUNING))
    r.add_argument("--development-verdict")
    r.add_argument("--held-out-1-verdict")
    v = sub.add_parser("verdict")
    v.add_argument("--record", required=True)
    v.add_argument("--reading", choices=("all", "fallback"))
    v.add_argument("--out")
    s = sub.add_parser("size")
    s.add_argument("--record", required=True)
    s.add_argument("--reading", choices=("all", "fallback"))
    s.add_argument("--out")
    q = sub.add_parser("policies")
    q.add_argument("--held-out-1-verdict")
    q.add_argument("--held-out-2-verdict")
    q.add_argument("--out")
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
