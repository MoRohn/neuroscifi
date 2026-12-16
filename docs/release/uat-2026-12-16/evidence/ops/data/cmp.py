import json, sys
a = json.load(open(sys.argv[1])); b = json.load(open(sys.argv[2]))
keys = sys.argv[3].split(",") if len(sys.argv) > 3 and sys.argv[3] else sorted(set(a) | set(b))
same = []; diff = []
for k in keys:
    (same if a.get(k) == b.get(k) else diff).append(k)
print("same:", len(same), " differ:", ", ".join(f"{k} {a.get(k)} -> {b.get(k)}" for k in diff))
