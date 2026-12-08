#!/usr/bin/env python3
"""The sleep programme's harness runs (package S2-B; docs/sleep/PREREGISTRATION.md). Offline and deterministic per
seed (apart from wall seconds): no model is called and no connection is made; every run stages its own temporary
individual.

  python scripts/bench_sleep.py run --split development --n 4 --cycles 14 --arms all --out dev.json
  python scripts/bench_sleep.py run --split development --n 60 --set breadth_floor=0.1 --out tune.json
  python scripts/bench_sleep.py verdict --record dev.json --out dev_verdict.json
  python scripts/bench_sleep.py size --record dev.json
  python scripts/bench_sleep.py carry --record tune_a.json --record tune_b.json
  python scripts/bench_sleep.py run --split held_out_1 --n N --development-verdict dev_verdict.json \
      --development-record dev.json.gz --out ho1.json
  python scripts/bench_sleep.py run --split held_out_2 --n N --development-verdict dev_verdict.json \
      --development-record dev.json.gz --held-out-1-verdict ho1_verdict.json --out ho2.json
  python scripts/bench_sleep.py policies --held-out-1-verdict ho1_verdict.json --held-out-2-verdict ho2_verdict.json

`run` writes one JSON record: the failures first, the command (relative paths), the tree's commit, the digests of
the thresholds, the generator, the splits, the seed sets, the preregistration and the arm module, the reading and
its fallback statement, then one row per instance and arm (sleep_bench.run_instance). Instances are the split's
seeds in ascending order, each on every world of its family, the first n of them. On development every candidate
value an S+ arm runs at (the registered candidate value, or `--set name=value` within its bounds) is first appended
to the tuning ledger (`--tuning-ledger`; at most six values per candidate; preregistration 4). `carry` appends,
before any spend line, one `carry` line per candidate: the development best by PA among the given development
records (same instances, cycles and reading). On a held-out set every candidate runs at its carried value only (or,
without a carry line, at the registered value), read from the committed tuning ledger.

A held-out set opens only through sleep_bench.open_held_out, before any world is generated: the seed ledger's spend
line (written by the lead in S2-D, never here, and committed before the run; any other `--ledger` is refused; the
ledger must begin with every entry committed at HEAD, each committed version since the spend line's must begin with
the one before it, and the set must have no opened or result line, nor a mark of an earlier opening in git's
directory), a clean tree at the spend line's commit, the spend line's arms and n, the development verdict (P-13
supported, P-14 harmful, at least n complete instances, its record named by SHA-256, its reading computed, not
given), recomputed from that record (`--development-record`, .json or .json.gz) and equal to it, and, for held_out_2,
a held_out_1 verdict at the same n that supported a candidate. The held-out record keeps the recomputed reading.
Before the first world, the gate appends the set's `opened` line to the seed ledger and a mark to git's directory,
each flushed to the disk; after the run, whatever happened to it, the run appends the set's `result` line (the
record's SHA-256, or "failed"). The lead commits both lines. A run killed outright leaves the opened line alone: the
set is spent all the same (the lead commits the ledger as it stands).

`verdict` refuses a record whose digests are not the pinned ones, and `--reading` on a held-out record. It prints
the failures, the reading and the fallback statement, the known differences, the label, the registered sentence and
the phase table first, then the words: H1 intact, degraded, inconclusive or void (never "supported"); H2 and the
planted arms supported, unsupported, harmful, inconclusive, not_exercised (reported as "not supported: not exercised
by this world") or void; then, beside B-GROW, the growth by table (S0 - E, each S+ arm - S0) and phase C's outcomes
per sleep arm (measured), with the measured reason of a candidate harmful through B-GROW alone that never acted.
`size` is Part 2's n (sleep_worlds.instances_required over every sized condition, with the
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


def write(value, out) -> str:
    """Write `value` as JSON to `out` (stdout when None); returns the text written."""
    text = json.dumps(_json_safe(value), indent=1, sort_keys=False) + "\n"
    if out:
        Path(out).write_text(text)
        print(f"wrote {out}")
    else:
        sys.stdout.write(text)
    return text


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


def _carries(lines) -> dict:
    """{candidate: [values]} of the tuning ledger's `carry` lines."""
    out = {}
    for line in lines:
        if line.get("event") == "carry":
            out.setdefault(line.get("candidate"), []).append(line.get("value"))
    return out


def tuning_refusal(split, values, path) -> str | None:
    """None when the values may run; else why not. Development: a candidate that already has six distinct logged
    values cannot take a seventh. A held-out set (`values`: every value its arms run, values_run): the committed
    tuning ledger only, and each value the one its candidate's carry line names (the development best by PA,
    written before the spend; section 4), or the registered candidate value where there is no carry line."""
    lines = logged(path)
    if split in sleep_splits.HELD_OUT:
        if Path(path).resolve() != TUNING.resolve():
            return f"a held-out look reads the committed tuning ledger ({_relative(str(TUNING))}) only"
        carries = _carries(lines)
        for name, value in values.items():
            if len(carries.get(name, [])) > 1:
                return f"{name} has more than one carry line"
            want = carries.get(name, [sleep_arms.CANDIDATES[name]["candidate"]])[0]
            if value != want:
                return (
                    f"{name}={value!r} is not its carried value {want!r} ("
                    + (
                        "its carry line"
                        if name in carries
                        else "no carry line: the registered value"
                    )
                    + "); on a held-out set only the carried value runs (section 4)"
                )
        return None
    for name, value in values.items():
        seen = []
        for line in lines:
            if (
                line.get("event") != "carry"
                and line.get("candidate") == name
                and line.get("value") not in seen
            ):
                seen.append(line.get("value"))
        if value not in seen and len(seen) >= sleep_arms.CARRY_LIMIT:
            return f"{name} already has {sleep_arms.CARRY_LIMIT} logged values; no seventh (preregistration 4)"
    return None


def carry_lines(records, path, commit) -> list:
    """The `carry` line of each candidate the development records (`[(name, sha256, record)]`) ran at a logged value:
    the value whose S+ arm has the highest mean PA over the records' instances (all the same instances, cycles and
    reading); ties go to the registered candidate value, then to the value logged first. Refused (SystemExit) after
    any spend line in the seed ledger, for a candidate that already has a carry line, or for a value never logged."""
    ledger = json.loads(sleep_bench.LEDGER.read_text())
    if any(e.get("event") == "spend" for e in ledger.get("entries", [])):
        raise SystemExit(
            "refused: the seed ledger holds a spend line; carry lines are written before any spend"
        )
    shape = {
        (
            r["split"],
            r["cycles"],
            r.get("reading"),
            tuple((i["world"], i["seed"]) for i in r["instances"]),
        )
        for _, _, r in records
    }
    if len(shape) != 1 or next(iter(shape))[0] != "development":
        raise SystemExit(
            "refused: carry compares development records of the same instances, cycles and reading only"
        )
    reading = next(iter(shape))[2]
    lines = logged(path)
    carried = _carries(lines)
    out = []
    for name, c in sleep_arms.CANDIDATES.items():
        arm, tried = f"S+:{name}", []
        for label, sha, r in records:
            if arm not in r["arms"] or name not in (r.get("values") or {}):
                continue
            rows = [i["arms"][arm] for i in r["instances"]]
            if any("failed" in x for x in rows):
                raise SystemExit(f"refused: {arm} failed on an instance of {label}")
            pa = sum(x["figures"][reading]["measures"]["PA"] for x in rows) / len(rows)
            tried.append(
                {"value": r["values"][name], "PA": pa, "record": label, "sha256": sha}
            )
        if not tried:
            continue
        if name in carried:
            raise SystemExit(f"refused: {name} already has a carry line")
        values = [t["value"] for t in tried]
        if len(set(map(json.dumps, values))) != len(values):
            raise SystemExit(f"refused: {name} ran at one value in two records")
        order = [
            x.get("value")
            for x in lines
            if x.get("event") != "carry" and x.get("candidate") == name
        ]
        if any(v not in order for v in values):
            raise SystemExit(
                f"refused: a value of {name} was never logged on development"
            )
        top = max(t["PA"] for t in tried)
        best = sorted(
            (t for t in tried if t["PA"] == top),
            key=lambda t: (t["value"] != c["candidate"], order.index(t["value"])),
        )[0]
        out.append(
            {
                "event": "carry",
                "at": datetime.datetime.now(datetime.UTC).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "commit": commit,
                "split": "development",
                "candidate": name,
                "value": best["value"],
                "by": "the development best by PA (section 4)",
                "reading": reading,
                "tried": tried,
            }
        )
    return out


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
    values = values_run(arms, carried)
    opened = None
    if args.split in sleep_splits.HELD_OUT:
        why = tuning_refusal(args.split, values, args.tuning_ledger)
        if why is not None:
            print(f"refused: {why}", file=sys.stderr)
            return 2
        try:
            opened = sleep_bench.open_held_out(
                args.split,
                args.n,
                arms,
                rule=rule,
                stats=stats,
                development_verdict=_load(args.development_verdict)
                if args.development_verdict
                else None,
                development_record=args.development_record,
                held_out_1_verdict=_load(args.held_out_1_verdict)
                if args.held_out_1_verdict
                else None,
                ledger_path=args.ledger,
            )
        except sleep_bench.HeldOutRefused as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
    elif carried or values:
        why = tuning_refusal(args.split, carried | values, args.tuning_ledger)
        if why is not None:
            print(f"refused: {why}", file=sys.stderr)
            return 2
    sha = "failed"
    try:  # from the opened line on: a held-out run ends with its result line
        tree = _commit()
        if values and args.split == "development":
            log_values(values, args.tuning_ledger, tree["commit"])
        text = write(_record(args, argv, arms, carried, values, tree, opened), args.out)
        sha = hashlib.sha256(text.encode()).hexdigest()
    finally:  # section 9: a held-out set is held to one run, whatever happened to it
        if opened is not None:
            line = sleep_bench.record_result(opened, sha)
            print(
                f"ledger: result {line['sha256']} appended for {opened.split}",
                file=sys.stderr,
            )
    return 0


def _record(args, argv, arms, carried, values, tree, opened) -> dict:
    """The run's record: every instance of the split's first n, every arm."""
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
    return record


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
    lines.append(out["rotation"])
    lines.append(f"label: {out['label']}")
    lines.append(f"sentence: {out['sentence']}")
    lines += out["phase_table"]
    return lines


def _signed(x, unit="") -> str:
    return "n/a" if x is None else f"{x:+.1f}{unit}"


def growth_lines(out) -> list:
    """Beside B-GROW, measured: its value per arm, the growth by table per cycle (S0 - E, each S+ arm - S0), phase
    C's outcomes per sleep arm, and the measured reason of a candidate harmful through B-GROW alone."""
    g = out["growth"]
    lines = [f"B-GROW (file growth per cycle against E; margin {g['margin']}):"]
    for arm, b in g["B-GROW"].items():
        lines.append(f"  {arm}: {b['estimate']} [{b['lower']}, {b['upper']}]")
    lines.append(
        f"growth by table, mean per cycle, measured (bytes from {g['bytes_from']}):"
    )
    for pair, d in g["by_table"].items():
        if d is None:
            continue
        lines.append(f"  {pair}: file {_signed(d['file_bytes'], ' B')}")
        lines += [
            f"    {name}: {_signed(x['rows'])} rows, {_signed(x['bytes'], ' B')}"
            for name, x in d["tables"].items()
        ]
    lines.append("phase C, summed over the complete instances, measured:")
    for arm, pc in out["phase_c"].items():
        counts = ", ".join(f"{k} {n}" for k, n in pc["outcomes"].items()) or "no step"
        lines.append(
            f"  {arm}: {counts}; tasks queued {pc['tasks_queued']}; withheld {pc['withheld']}, reordered "
            f"{pc['reordered']}; settings-log rows {pc['settings_rows']} ({pc['settings_bytes']} B of values); "
            f"acted on {pc['acted_instances']} of {pc['instances']} instances"
        )
    lines += list(out["measured_reasons"].values())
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
    for line in growth_lines(out):
        print(line)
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


def cmd_carry(args, argv) -> int:
    records = [(Path(p).name, _file_sha(p), _load(p)) for p in args.record]
    lines = carry_lines(records, args.tuning_ledger, _commit()["commit"])
    with Path(args.tuning_ledger).open("a") as fh:
        for line in lines:
            fh.write(json.dumps(line) + "\n")
    for line in lines:
        print(f"carry {line['candidate']}={line['value']!r}")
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
    r.add_argument("--development-record")  # the record the development verdict names
    r.add_argument("--held-out-1-verdict")
    v = sub.add_parser("verdict")
    v.add_argument("--record", required=True)
    v.add_argument("--reading", choices=("all", "fallback"))
    v.add_argument("--out")
    s = sub.add_parser("size")
    s.add_argument("--record", required=True)
    s.add_argument("--reading", choices=("all", "fallback"))
    s.add_argument("--out")
    c = sub.add_parser("carry")
    c.add_argument("--record", action="append", required=True)
    c.add_argument("--tuning-ledger", default=str(TUNING))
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
        "carry": cmd_carry,
        "policies": cmd_policies,
    }[args.cmd](args, argv)


if __name__ == "__main__":
    sys.exit(main())
