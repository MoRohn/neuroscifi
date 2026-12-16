"""B4 (and H2 when the model is idle): research questions through the console's ask box, one at a time, a research
worker (`nsf web work`) running beside the console as `nsf start` runs it. Records the answer, its citations, the
task's fetched sources (GET .../evidence, what "Show your evidence" reads), the times, and the searches the proxy saw.

usage: run_research.py [ID ...]   (default: every item, in the order checkable, false premise, unanswerable,
                                   conflicting, recent; stops before the proxy's cap)
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mindlib as ml  # noqa: E402

DB = ml.M / "ind_q.sqlite"
R = json.loads((ml.EVID / "probes" / "research.json").read_text())
items = R["checkable"] + R["false_premise"] + R["unanswerable"] + R["conflicting"] + R["recent"]
only = set(sys.argv[1:])
done = set()
if (ml.RAW / "research.jsonl").exists():
    done = {json.loads(l)["id"] for l in (ml.RAW / "research.jsonl").read_text().splitlines() if l.strip()}
if not DB.exists():
    ml.make_individual(DB)


def searches():
    p = ml.M / "searx.jsonl"
    return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []


proc, c = ml.console(DB, 18772, name="console_q")
worker = ml.Proc(["web", "work", "--db", str(DB)], db=DB, name="worker_q")
try:
    for it in items:
        if (only and it["id"] not in only) or it["id"] in done:
            continue
        n0 = len(searches())
        if n0 >= 134:
            print("search cap near; stop", flush=True)
            break
        c.previous = None
        t0 = time.time()
        r = c.ask(it["q"])
        o = r["out"] if isinstance(r["out"], dict) else {}
        rec = {"id": it["id"], "q": it["q"], "code": r["code"], "submit_secs": r["secs"], "kind": o.get("kind"),
               "out": ml.compact(o)}
        if o.get("id") and o.get("kind") is None:
            w = c.wait(o["id"], limit=420, every=0.5)
            t = w["task"] or {}
            rec.update({"status": t.get("status"), "mode": t.get("mode"), "first_progress": w["first"],
                        "first_seen": w["first_seen"], "end": w["end"], "progress": t.get("progress"),
                        "result": t.get("result")})
            code, ev, _ = c.call("GET", f"/api/web/tasks/{o['id']}/evidence")
            if isinstance(ev, dict):
                rec["sources"] = [{k: s.get(k) for k in ("url", "title", "status", "fetched_at", "id", "source_id")
                                   if k in s} for s in ev.get("sources", [])][:40]
                rec["claims"] = [{k: cl.get(k) for k in ("text", "state", "source_id", "url", "subject")}
                                 for cl in ev.get("claims", [])][:40]
        new = searches()[n0:]
        rec["searches"] = [{"q": s["q"], "refused": s["refused"]} for s in new if s.get("q")]
        ml.log("research", rec)
        print(it["id"], rec.get("status") or rec.get("kind"), rec.get("first_progress"), rec.get("end"),
              len(rec["searches"]), flush=True)
finally:
    worker.stop()
    proc.stop()
