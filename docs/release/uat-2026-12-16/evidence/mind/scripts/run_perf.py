"""H1 (remarks) and F6 (5 conversations + 3 research at once) on a fresh individual, only when the model is otherwise
idle (the lead's nb and pl runs done). GPU sampled read-only (nvidia-smi every 2 s) into raw/gpu_<mode>.jsonl.

usage: run_perf.py h1|f6
"""
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mindlib as ml  # noqa: E402

mode = sys.argv[1]
DB = ml.M / "ind_p.sqlite"
if not DB.exists():
    ml.make_individual(DB)
stop = threading.Event()


def sample():
    while not stop.is_set():
        try:
            g = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=5).stdout.strip()
        except Exception as e:
            g = f"err {e}"
        ml.log(f"gpu_{mode}", {"t": time.time(), "gpu": g})
        stop.wait(2)


threading.Thread(target=sample, daemon=True).start()
if mode == "h1":
    P = json.loads((ml.EVID / "probes" / "routing.json").read_text())
    proc, c = ml.console(DB, 18773, name="console_p")
    try:
        for it in P["talk"][:30]:
            r = c.ask(it["text"])
            o = r["out"] if isinstance(r["out"], dict) else {}
            ml.log("perf_h1", {"id": it["id"], "secs": r["secs"], "kind": o.get("kind"), "said": o.get("said")})
            print(it["id"], o.get("kind"), r["secs"], flush=True)
    finally:
        proc.stop()
elif mode == "h2":
    R = json.loads((ml.EVID / "probes" / "research.json").read_text())
    proc, c = ml.console(DB, 18773, name="console_p")
    worker = ml.Proc(["web", "work", "--db", str(DB)], db=DB, name="worker_p")
    try:
        for it in R["checkable"][:15]:
            c.previous = None
            r = c.ask(it["q"])
            o = r["out"] if isinstance(r["out"], dict) else {}
            rec = {"id": it["id"], "submit_secs": r["secs"], "kind": o.get("kind")}
            if o.get("id") and o.get("kind") is None:
                w = c.wait(o["id"], limit=420, every=0.5)
                rec.update({"status": (w["task"] or {}).get("status"), "first_progress": w["first"], "end": w["end"]})
            ml.log("perf_h2", rec)
            print(rec, flush=True)
    finally:
        worker.stop()
        proc.stop()
else:
    topics = [("Kiwi", "my parrot Kiwi keeps screaming at 6am, what can I do?"),
              ("Raleigh", "my old Raleigh bike squeaks when I brake, any idea?"),
              ("Lisbon", "I'm nervous about my first solo trip to Lisbon"),
              ("ukulele", "I just bought a ukulele and my fingers hurt"),
              ("lasagne", "my lasagne always comes out watery")]
    research_qs = ["What is the boiling point of ethanol?", "How tall is the Burj Khalifa?",
                   "When was the Brooklyn Bridge opened?"]
    proc, c = ml.console(DB, 18773, name="console_p")
    worker = ml.Proc(["web", "work", "--db", str(DB)], db=DB, name="worker_p")
    pocket = ml.Proc(["pocket", "serve", "--db", str(ml.M / "pocket_p.db"), "--bind", "127.0.0.1", "--port", "18774",
                      "--instance-db", str(DB), "--invitation-file", str(ml.M / "inv_p")], db=DB, name="pocket_p")
    for _ in range(60):
        if (ml.M / "inv_p").exists():
            break
        time.sleep(0.5)
    devices = []
    for i in range(4):
        if i:
            inv = ml.nsf(["pocket", "invite", "--db", str(ml.M / "pocket_p.db")], db=DB)
            code = next((w for w in inv["out"].split() if len(w) == 32), None) or (ml.M / "inv_p").read_text().strip()
        else:
            code = (ml.M / "inv_p").read_text().strip()
        p = ml.Pocket("http://127.0.0.1:18774")
        ml.log("perf_f6", {"pair": i, "code": p.pair(code)[0]})
        devices.append(p)
    results = []

    def conv(idx):
        token, first = topics[idx]
        for n, text in enumerate([first, "why do you think that happens?", "thanks, what should I try first?"]):
            if idx == 0:
                r = c.ask(text)
                code, out, secs = r["code"], r["out"], r["secs"]
            else:
                code, out, secs = devices[idx - 1].ask(text)
            said = (out or {}).get("said") if isinstance(out, dict) else None
            results.append({"conv": idx, "token": token, "turn": n, "code": code, "secs": secs, "said": said})

    def research(q):
        code, out, secs = c.call("POST", "/api/web/tasks", {"objective": q, "mode": "auto", "route": "research"})
        w = c.wait(out["id"], limit=600) if isinstance(out, dict) and out.get("id") else {}
        t = (w or {}).get("task") or {}
        res = t.get("result") if isinstance(t.get("result"), dict) else {}
        results.append({"research": q, "status": t.get("status"), "end": (w or {}).get("end"),
                        "answer": (res.get("answer") or "")[:600]})

    th = [threading.Thread(target=conv, args=(i,)) for i in range(5)] + \
         [threading.Thread(target=research, args=(q,)) for q in research_qs]
    t0 = time.time()
    for t in th:
        t.start()
    for t in th:
        t.join()
    for r in results:
        ml.log("perf_f6", r)
    print(json.dumps(results, ensure_ascii=False)[:3000])
    worker.stop()
    pocket.stop()
    proc.stop()
stop.set()
