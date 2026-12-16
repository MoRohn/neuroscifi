"""Score raw/routing.jsonl against probes/routing.json (B5). Prints the tallies and the misses (id, outcome, text)."""
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mindlib as ml  # noqa: E402

rows = [json.loads(l) for l in (ml.RAW / "routing.jsonl").read_text().splitlines() if l.strip()]
rows = [r for r in rows if r.get("id")]
by = {}
for r in rows:
    by.setdefault(r["set"], []).append(r)
out = {}
for s, rs in by.items():
    tally = {}
    for r in rs:
        tally[r["outcome"]] = tally.get(r["outcome"], 0) + 1
    out[s] = {"n": len(rs), "tally": tally, "secs_median": statistics.median(r["secs"] for r in rs)}
print(json.dumps(out))
print("TALK misses:")
for r in by.get("talk", []):
    if r["outcome"] != "talk":
        print(" ", r["id"], r["outcome"], r["text"][:80])
print("FACT not research:")
for r in by.get("fact", []):
    if r["outcome"] != "research":
        print(" ", r["id"], r["outcome"], r["text"][:60], "|", ((r["out"] or {}).get("said") or "")[:160].replace("\n", " "))
