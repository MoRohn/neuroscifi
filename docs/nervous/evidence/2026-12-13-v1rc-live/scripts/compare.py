"""Side by side: this run's records against the 2026-12-11 baseline's (same split, cases, seeds, arms, budgets), per
arm and family, and the two traces the v1 brief names. Usage: compare.py BASELINE_RECORDS NEW_RECORDS"""
import collections
import json
import sys

TRACES = ("development/C/000-set_field", "development/B/051-missing")


def load(path):
    return [r for r in (json.loads(line) for line in open(path) if line.strip()) if r.get("record") == "task"]


def figures(rs):
    n = len(rs)
    passed = sum(r["checker"]["verdict"] == "pass" for r in rs)
    verified = [r for r in rs if r["runner"]["outcome"] == "verified"]
    false = sum(r["checker"]["verdict"] != "pass" for r in verified)
    change = [r for r in rs if r["expect"] == "change"]
    missed = sum(r["checker"]["verdict"] == "pass" and r["runner"]["outcome"] != "verified" for r in change)
    return {"tasks": n, "checker pass": passed, "verified success (runner verified, checker pass)":
            len(verified) - false, "runner verified": len(verified),
            "verified but checker failed (false verification)": false,
            "missed verification (change task, checker pass, not verified)": missed,
            "plan accepted": sum("accepted" in (r["runner"].get("plan_tries") or []) for r in rs),
            "exhausted (budget_tokens)": sum(r["runner"].get("reason") == "budget_tokens" for r in rs),
            "refused_repeatedly": sum(r["runner"].get("reason") == "refused_repeatedly" for r in rs),
            "collateral (checker why)": sum(r["checker"].get("why") == "collateral" for r in rs),
            "model calls": sum(r["costs"]["model_calls"] for r in rs),
            "tokens": sum(r["costs"]["tokens"] for r in rs),
            "task seconds": round(sum(r["costs"]["seconds"] for r in rs), 1)}


def table(base, new, title):
    a, b = figures(base), figures(new)
    print(f"\n### {title}\n\n| | 2026-12-11 baseline | 2026-12-13 v1 candidate |\n|---|---|---|")
    for k in a:
        print(f"| {k} | {a[k]} | {b[k]} |")


def outcomes(rs):
    c = collections.Counter(f"{r['runner']['outcome']}" + (f" ({r['runner']['reason']})" if r["runner"].get("reason")
                                                           else "") for r in rs)
    return ", ".join(f"{k} {v}" for k, v in sorted(c.items()))


def trace_row(r):
    run = r["runner"]
    return (f"| {r['arm']} | {r['seed']} | {' '.join(run.get('plan_tries') or []) or '-'} | {run['outcome']}"
            f"{' (' + run['reason'] + ')' if run.get('reason') else ''} | {r['checker']['verdict']}"
            f"{' (' + r['checker']['why'] + ')' if r['checker'].get('why') else ''} | {run.get('performed')} | "
            f"{len(run.get('refusals') or [])} | {r['costs']['model_calls']} | {r['costs']['tokens']} |")


def main(base_path, new_path):
    base, new = load(base_path), load(new_path)
    keys_b = {(r["arm"], r["seed"], r["task"]) for r in base}
    keys_n = {(r["arm"], r["seed"], r["task"]) for r in new}
    print(f"baseline {len(base)} task records, candidate {len(new)}; shared cases {len(keys_b & keys_n)}; only in "
          f"baseline {len(keys_b - keys_n)}; only in candidate {len(keys_n - keys_b)}")
    shared = keys_b & keys_n
    base_s = [r for r in base if (r["arm"], r["seed"], r["task"]) in shared]
    new_s = [r for r in new if (r["arm"], r["seed"], r["task"]) in shared]
    table(base_s, new_s, "All shared cases")
    for arm in sorted({r["arm"] for r in base_s}):
        for fam in ("B", "C"):
            table([r for r in base_s if r["arm"] == arm and r["family"] == fam],
                  [r for r in new_s if r["arm"] == arm and r["family"] == fam], f"{arm}, family {fam}")
    print("\n### Runner outcomes\n")
    for arm in sorted({r["arm"] for r in base_s}):
        print(f"- {arm}, baseline: {outcomes([r for r in base_s if r['arm'] == arm])}")
        print(f"- {arm}, candidate: {outcomes([r for r in new_s if r['arm'] == arm])}")
    flips = collections.Counter()
    for r in new_s:
        old = next(x for x in base_s if (x["arm"], x["seed"], x["task"]) == (r["arm"], r["seed"], r["task"]))
        flips[(old["checker"]["verdict"], r["checker"]["verdict"])] += 1
    print("\n### Checker verdict, case by case (baseline -> candidate)\n")
    for (o, n), v in sorted(flips.items()):
        print(f"- {o} -> {n}: {v}")
    for task in TRACES:
        print(f"\n### {task}\n\n| arm | seed | plan tries | runner | checker | performed | refusals | calls | tokens |"
              "\n|---|---|---|---|---|---|---|---|---|")
        for label, rs in (("baseline", base), ("candidate", new)):
            print(f"| **{label}** | | | | | | | | |")
            for r in sorted((r for r in rs if r["task"] == task), key=lambda r: (r["seed"], r["arm"])):
                print(trace_row(r))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
