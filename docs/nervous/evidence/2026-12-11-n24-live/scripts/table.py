"""Task by task: a smoke round's records against V1's live run and the stand-in (same 20 tasks, same seed)."""
import json
import sys
from pathlib import Path

EV = Path("/home/rohn/neuroscifi/.claude/worktrees/agent-ad7b211ecbf6b77af/docs/nervous/evidence/2026-12-11-v1-live")


def load(path):
    out = {}
    for line in Path(path).read_text().splitlines():
        r = json.loads(line)
        out[(r["arm"], r["seed"], r["task"])] = r
    return out


def cell(r):
    c, run = r["checker"], r["runner"]
    why = f" ({c['why']})" if c["why"] else ""
    reason = f" ({run['reason']})" if run.get("reason") else ""
    return f"{c['verdict']}{why} / {run['outcome']}{reason}"


new = load(sys.argv[1])
v1, standin = load(EV / "live20/records.jsonl"), load(EV / "standin20/records.jsonl")
print("| task | stand-in | V1 live | N24 live: plan tries | checker / runner | calls | tokens | s |")
print("|---|---|---|---|---|---|---|---|")
tot = {"pass": 0, "accepted": 0, "verified": 0, "false": 0, "calls": 0, "tokens": 0, "s": 0.0}
false = []
for key in sorted(new):
    r = new[key]
    tries = r["runner"].get("plan_tries") or []
    tot["pass"] += r["checker"]["verdict"] == "pass"
    tot["accepted"] += "accepted" in tries
    tot["verified"] += r["runner"]["outcome"] == "verified"
    if r["runner"]["outcome"] == "verified" and r["checker"]["verdict"] != "pass":
        tot["false"] += 1
        false.append(key[2])
    tot["calls"] += r["costs"]["model_calls"]
    tot["tokens"] += r["costs"]["tokens"]
    tot["s"] += r["costs"]["seconds"]
    s, v = standin.get(key), v1.get(key)
    print(f"| {key[2].split('/', 1)[1]} | {cell(s) if s else '-'} | {cell(v) if v else '-'} | {' '.join(tries)} | "
          f"{cell(r)} | {r['costs']['model_calls']} | {r['costs']['tokens']} | {r['costs']['seconds']} |")
n = len(new)
print(f"\n{n} tasks: plan accepted {tot['accepted']}/{n}; checker pass {tot['pass']}/{n}; runner verified "
      f"{tot['verified']}/{n}; false verification {tot['false']}/{tot['verified']} {false}; model calls {tot['calls']}; "
      f"tokens {tot['tokens']}; seconds {tot['s']:.1f}")
