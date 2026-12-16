"""Ten scripted conversations through the console's ask box. Each conversation runs on its own day (a console on a
clock moved by 1 day per conversation, shifted.py), with a research worker running on the same clock, so research
asked in the middle is done before the next turn (the page shows the report; the turn waits for it, at most 300 s).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mindlib as ml  # noqa: E402

DB = ml.M / "ind_t.sqlite"
MT = json.loads((ml.EVID / "probes" / "multiturn.json").read_text())
only = set(sys.argv[1:])
if not DB.exists():
    ml.make_individual(DB)
for n, conv in enumerate(MT, 1):
    if only and conv["id"] not in only:
        continue
    shift = n * 86400.0
    proc, c = ml.console(DB, 18771, shift=shift, name="console_t")
    worker = ml.Proc(["web", "work", "--db", str(DB)], db=DB, shift=shift, name="worker_t")
    try:
        for i, (text, check) in enumerate(conv["turns"], 1):
            r = c.ask(text)
            rec = {"conv": conv["id"], "turn": i, "said": text, "check": check, "code": r["code"], "secs": r["secs"],
                   "out": ml.compact(r["out"])}
            o = r["out"] if isinstance(r["out"], dict) else {}
            if o.get("id") and o.get("kind") is None:
                w = c.wait(o["id"], limit=300)
                t = w["task"] or {}
                res = t.get("result") if isinstance(t.get("result"), dict) else {}
                rec["research"] = {"status": t.get("status"), "end": w["end"], "first": w["first"],
                                   "answer": (res.get("answer") or res.get("summary") or json.dumps(res)[:2500])}
            ml.log("multiturn", rec)
            print(conv["id"], i, rec["out"].get("kind") if isinstance(rec["out"], dict) else rec["code"], r["secs"], flush=True)
    finally:
        worker.stop()
        proc.stop()
