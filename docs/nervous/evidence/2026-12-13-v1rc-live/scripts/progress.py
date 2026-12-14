"""The long run's figures so far, per arm and seed."""
import collections
import json
import sys

rs = [json.loads(line) for line in open(sys.argv[1]) if line.strip()]
tasks = [r for r in rs if r.get("record") == "task"]
c = collections.Counter()
false = []
for r in tasks:
    k = (r["arm"], r["seed"])
    c[k + ("n",)] += 1
    c[k + ("accepted",)] += "accepted" in (r["runner"].get("plan_tries") or [])
    c[k + ("pass",)] += r["checker"]["verdict"] == "pass"
    c[k + ("verified",)] += r["runner"]["outcome"] == "verified"
    if r["runner"]["outcome"] == "verified" and r["checker"]["verdict"] != "pass":
        c[k + ("false",)] += 1
        false.append((r["arm"], r["seed"], r["task"]))
print(len(tasks), "task records;", len(rs) - len(tasks), "other records")
for k in sorted({(a, s) for a, s, _ in c}):
    print(k, {m: c[k + (m,)] for m in ("n", "accepted", "pass", "verified", "false")})
print("false verification:", false)
print("calls", sum(r["costs"]["model_calls"] for r in tasks), "tokens", sum(r["costs"]["tokens"] for r in tasks),
      "seconds", round(sum(r["costs"]["seconds"] for r in tasks), 1))
