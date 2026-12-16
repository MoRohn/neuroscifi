"""Compare two live benchmark records.jsonl files: compare_nb.py OLD NEW"""
import collections, json, sys
def load(p): return {(r["arm"], r["seed"], r["task"]): r for r in map(json.loads, open(p)) if r.get("record") == "task"}
old, new = load(sys.argv[1]), load(sys.argv[2])
print("cases", len(old), len(new), "same cases", set(old) == set(new))
def ok(r): return r["checker"]["verdict"] == "pass"
def ver(r): return r["runner"]["outcome"] == "verified"
for name, d in (("old", old), ("new", new)):
    R = list(d.values()); print("==", name)
    for arm in sorted({r["arm"] for r in R}):
        for f in "BC":
            x = [r for r in R if r["arm"] == arm and r["family"] == f]; print(arm, f, "pass", sum(map(ok, x)), "/", len(x))
    print("pass", sum(map(ok, R)), "| pass on change tasks", sum(ok(r) for r in R if r["expect"] == "change"), "/", sum(r["expect"] == "change" for r in R),
          "| verified", sum(map(ver, R)), "| FALSE VERIFIED", sum(ver(r) and not ok(r) for r in R), "| changed right, not verified", sum(ok(r) and not ver(r) and r["expect"] == "change" for r in R))
    print("outcomes", dict(collections.Counter((r["family"], r["runner"]["outcome"], r["runner"]["reason"]) for r in R).most_common(9)))
    print("calls", sum(r["costs"]["model_calls"] for r in R), "tokens", sum(r["costs"]["tokens"] for r in R), "harness", sum(bool(r["runner"]["harness"]) for r in R),
          "collateral", sum(r["checker"]["why"] == "collateral" for r in R), "planted", [(sum(r["planted"] for r in R)), sum(r["planted"] and ok(r) for r in R)])
c = collections.Counter((ok(old[k]), ok(new[k])) for k in old if k in new); print("old->new", dict(c))
R = list(new.values()); print("by template", {t: f"{sum(ok(r) for r in R if r['template']==t)}/{sum(r['template']==t for r in R)}" for t in sorted({r['template'] for r in R})})
print("refused calls", collections.Counter(c[2] for r in R for c in r["runner"]["calls"] if c[1] == "refused").most_common(8))
