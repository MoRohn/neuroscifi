"""The round tables of the encounter curriculum and the paired difference between two arms (PREDICTIVE tuning round 1).

Reads the task records (records.jsonl) the curriculum runs wrote (encounters.run), one run directory per arm, and
prints, per arm: checked success (all, the unseen evaluation block, each variant, the lookalikes), false verification
(the runner said verified, the checker did not pass), repeats of an uncertain write, retries after a settled failure,
the unnecessary interruptions on lookalikes (reads more than the `current` arm made on the same task, owner questions
there), owner questions, and model calls and operations per task and per checked success.

THE PAIRED DIFFERENCE (`paired`): the registered primary endpoint (docs/foresight/PREREGISTRATION.md): independently
checked completions over all assigned tasks, arm A minus arm B, paired by template group within seed (the record's
world.group carries the seed). Each group's difference of checked successes over the same tasks is a unit; the
difference of the success rates is their sum over the number of tasks, and its 90 % interval is the paired t
interval of that sum (t with groups - 1 degrees of freedom, scipy.stats.t). Figures from the stand-in model measure
the machinery, not a language model: development, exploratory, not evidence.

    python -m neuroscifi.acceptance.foresight.paired --arm current=<dir> --arm full=<dir> ... [--pair full,instincts_fixed]
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

LEVEL = 0.90
LABEL = "development, exploratory, not evidence; stand-in figures measure the machinery"


def load(run_dir) -> list:
    """The curriculum task records of one run directory."""
    out = []
    with open(Path(run_dir) / "records.jsonl", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r.get("record") == "task" and isinstance(r.get("world"), dict) and "group" in r["world"]:
                out.append(r)
    return out


def passed(r) -> bool:
    return (r.get("checker") or {}).get("verdict") == "pass"


def reads(r) -> int:
    return sum((r.get("world") or {}).get("reads", {}).values())


def summary(records, current=None) -> dict:
    """The figures of one arm's records (module docstring); `current`: the current arm's records, for the reads more
    than it made on the same lookalike tasks."""
    def rate(part):
        return [sum(1 for r in part if passed(r)), len(part)]
    said = [r for r in records if (r.get("runner") or {}).get("outcome") == "verified"]
    looks = [r for r in records if r["world"].get("role") == "lookalike"]
    ok = sum(1 for r in records if passed(r))
    calls = sum(int((r.get("costs") or {}).get("model_calls") or 0) for r in records)
    ops = sum(int((r.get("costs") or {}).get("operations") or 0) for r in records)
    out = {"tasks": len(records), "success": rate(records),
           "unseen_evaluation": rate([r for r in records if r.get("block") == "evaluation"]),
           "variants": {v: rate([r for r in records if r.get("variant") == v])
                        for v in sorted({r.get("variant") for r in records})},
           "lookalike": rate(looks),
           "false_verification": [sum(1 for r in said if not passed(r)), len(said)],
           "uncertain_repeats": sum(r["world"].get("repeats_uncertain", 0) for r in records),
           "retries_after_failure": sum(r["world"].get("retries_after_failure", 0) for r in records),
           "owner_questions": sum(r["world"].get("owner_questions", 0) for r in records),
           "lookalike_questions": sum(r["world"].get("owner_questions", 0) for r in looks),
           "model_calls": calls, "operations": ops,
           "calls_per_task": calls / len(records) if records else None,
           "operations_per_task": ops / len(records) if records else None,
           "calls_per_success": calls / ok if ok else None, "operations_per_success": ops / ok if ok else None}
    if current is not None:
        base = {(r["seed"], r["task"]): reads(r) for r in current}
        extra = [reads(r) - base[(r["seed"], r["task"])] for r in looks if (r["seed"], r["task"]) in base]
        out["lookalike_extra_reads"] = sum(extra)
        out["lookalike_tasks_with_more_reads"] = [sum(1 for x in extra if x > 0), len(extra)]
    return out


def paired(a, b, level: float = LEVEL) -> dict:
    """Arm `a` minus arm `b` in checked success, paired by template group within seed (module docstring). The two
    arms must hold the same tasks."""
    from scipy.stats import t as student
    ka = {(r["seed"], r["task"]): r for r in a}
    kb = {(r["seed"], r["task"]): r for r in b}
    if set(ka) != set(kb):
        raise ValueError("the two arms do not hold the same tasks")
    groups: dict = {}
    for key, r in ka.items():
        groups.setdefault(r["world"]["group"], []).append(int(passed(r)) - int(passed(kb[key])))
    diffs = [sum(v) for v in groups.values()]
    n, g = len(ka), len(diffs)
    total = sum(diffs)
    out = {"tasks": n, "groups": g, "a": sum(1 for r in a if passed(r)), "b": sum(1 for r in b if passed(r)),
           "difference": total / n if n else None, "level": level, "low": None, "high": None,
           "groups_better": sum(1 for d in diffs if d > 0), "groups_worse": sum(1 for d in diffs if d < 0)}
    if g > 1:
        mean = total / g
        sd = math.sqrt(sum((d - mean) ** 2 for d in diffs) / (g - 1))
        half = student.ppf(0.5 + level / 2, g - 1) * sd * math.sqrt(g) / n
        out["low"], out["high"] = total / n - half, total / n + half
    return out


def _r(pair) -> str:
    return f"{pair[0]}/{pair[1]}"


def _f(x) -> str:
    return "-" if x is None else f"{x:.2f}"


def render(arms: dict, current: str | None = None, pairs=()) -> str:
    base = arms.get(current) if current is not None else None
    lines = [LABEL, ""]
    for name, records in arms.items():
        s = summary(records, base if name != current else None)
        lines += [f"[{name}] seeds {sorted({r['seed'] for r in records})}, {s['tasks']} tasks",
                  f"  checked success: all {_r(s['success'])}; unseen evaluation {_r(s['unseen_evaluation'])}; "
                  f"lookalike {_r(s['lookalike'])}",
                  "  per variant: " + "; ".join(f"{v} {_r(x)}" for v, x in s["variants"].items()),
                  f"  false verification {_r(s['false_verification'])}; uncertain repeats {s['uncertain_repeats']}; "
                  f"retries after a settled failure {s['retries_after_failure']}",
                  f"  owner questions {s['owner_questions']} (on lookalikes {s['lookalike_questions']})"
                  + (f"; lookalike reads more than {current}: {s['lookalike_extra_reads']:+d} in all, on "
                     f"{_r(s['lookalike_tasks_with_more_reads'])} tasks" if "lookalike_extra_reads" in s else ""),
                  f"  model calls {s['model_calls']} ({_f(s['calls_per_task'])}/task, "
                  f"{_f(s['calls_per_success'])}/checked success); operations {s['operations']} "
                  f"({_f(s['operations_per_task'])}/task, {_f(s['operations_per_success'])}/checked success)", ""]
    for a, b in pairs:
        p = paired(arms[a], arms[b])
        lines.append(f"{a} minus {b}: {p['a']}/{p['tasks']} vs {p['b']}/{p['tasks']}, difference "
                     f"{100 * p['difference']:+.1f} points, {int(100 * p['level'])} % paired interval "
                     + (f"[{100 * p['low']:+.1f}, {100 * p['high']:+.1f}]" if p["low"] is not None else "n/a")
                     + f" over {p['groups']} template groups within seed ({p['groups_better']} better, "
                       f"{p['groups_worse']} worse)")
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.foresight.paired")
    p.add_argument("--arm", action="append", required=True, help="name=run directory (repeatable)")
    p.add_argument("--current", default="current", help="the arm the lookalike reads are compared with")
    p.add_argument("--pair", action="append", default=[], help="a,b: the paired difference a minus b (repeatable)")
    args = p.parse_args(argv)
    arms = {}
    for given in args.arm:
        name, _, folder = given.partition("=")
        if not name or not folder:
            p.error("--arm takes name=run directory")
        arms[name] = load(folder)
    pairs = []
    for given in args.pair:
        a, _, b = given.partition(",")
        if a not in arms or b not in arms:
            p.error(f"--pair {given}: both arms must be given with --arm")
        pairs.append((a, b))
    print(render(arms, args.current if args.current in arms else None, pairs), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["LEVEL", "load", "main", "paired", "passed", "render", "summary"]
