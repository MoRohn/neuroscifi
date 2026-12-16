"""Compact dump of a scratch individual's web events (fetch/render/crawl/error/search) for the evidence."""
import json, sqlite3, sys
db = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
rows = db.execute("SELECT task_id, kind, stage, detail FROM web_events WHERE kind IN "
                  "('fetch','render','crawl','error','search','query','completed','partial','failed') ORDER BY id").fetchall()
for task, kind, stage, detail in rows:
    d = json.loads(detail or "{}")
    keep = {k: d[k] for k in ("url", "final_url", "outcome", "code", "detail", "error", "status", "reason", "provider", "count", "query", "why") if k in d}
    print(json.dumps({"task": task, "kind": kind, "stage": stage, **keep})[:400])
