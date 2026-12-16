"""Summarise trials.jsonl (one compact line per trial) for NOTES.md."""
import json, sys
from collections import defaultdict
rows = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else "trials.jsonl")]
agg = defaultdict(lambda: defaultdict(int))
for r in rows:
    k = (r["kind"], r["target"])
    a = agg[k]
    a["n"] += 1
    a["lost"] += len(r.get("lost") or [])
    a["dup_tasks"] += len(r.get("dup_objectives") or [])
    sr = r.get("search_reqs") or {}
    a["search_repeat"] += 1 if sr.get("total", 0) > sr.get("before_kill", 0) and sr.get("before_kill", 0) > 0 else 0
    a["integrity_bad"] += r.get("integrity") != "ok" or r.get("integrity_before_restart") != "ok"
    a["doctor_bad"] += r.get("doctor_rc") != 0
    a["orphans"] += r.get("orphans") or 0
    a["running_left"] += len(r.get("running_left") or [])
    a["stale_url"] += any("console.url" in f for f in r.get("files_after_stop") or [])
    a["stale_worker"] += any(f.endswith(".worker") for f in r.get("files_after_stop") or [])
    a["all_stopped"] += "stopping the others" in (r.get("start_said") or "")
    a["restart_mentions"] += any(w in (r.get("restart_said") or "").lower().replace("/crash1/", "/") for w in ("interrupt", "resum", "unexpected", "crash", "last time", "previous"))
    if r["kind"] == "act":
        a["act_repeat_attempt"] += sum(1 for c in r.get("act_calls") or [] if c.startswith("act")) > 1
    if r["kind"] == "talk":
        a["talk_rows"] += (r.get("talk_rows") or [[0]])[0][0]
for k, a in sorted(agg.items()):
    print(k, dict(a))
