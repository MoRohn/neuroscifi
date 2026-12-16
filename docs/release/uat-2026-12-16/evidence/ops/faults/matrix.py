"""F2 fault matrix driver (UAT ops lane; stand-in services, evidence kind S/D).
usage: matrix.py OUT.jsonl SERVICE[,SERVICE] MODE[,MODE] [--baseline TASKID] [--moments q,r,v]
Each cell: set fault -> remark (talk) with an /api/inventory probe running alongside -> question (research, polled to
its end) -> report view (GET the finished baseline task, the task list, /, /api/self, /api/presence) -> set ok ->
recovery (remark + question, no restart)."""
import json, os, sys, threading, time, urllib.request
from api import api
import voiceflow

CTRL = "http://127.0.0.1:27500"
SUB = {"model": ["model"], "search": ["search"], "memory": ["embed", "rerank"], "voice": ["asr", "tts"],
       "web": ["web"]}
TERMINAL = {"completed", "failed", "cancelled", "partial", "error", "stopped", "done"}
N = [0]


def fault(service, mode, delay=40):
    for s in SUB[service]:
        urllib.request.urlopen(f"{CTRL}/fault?svc={s}&mode={mode}&delay={delay}", timeout=10).read()


class Probe(threading.Thread):
    """GET /api/inventory every 2 s while a request runs: the console's other requests must not wait on it."""
    def __init__(self):
        super().__init__(daemon=True); self.stop = threading.Event(); self.lat = []
    def run(self):
        while not self.stop.is_set():
            c, s, _ = api("GET", "/api/inventory", timeout=60)
            self.lat.append(s if c == 200 else -s)
            self.stop.wait(2)


def short(v, n=240):
    return v if v is None else (v if isinstance(v, (int, float, bool)) else str(v)[:n])


def remark():
    N[0] += 1
    p = Probe(); p.start()
    c, s, o = api("POST", "/api/web/tasks", {"objective": f"I had a quiet afternoon with my quokkamarble cat number {N[0]}"},
                  timeout=150)
    p.stop.set(); p.join(5)
    r = {"code": c, "s": s, "probe_max_s": max([abs(x) for x in p.lat] or [None]) if p.lat else None,
         "probe_n": len(p.lat), "probe_fail": sum(1 for x in p.lat if x < 0)}
    if isinstance(o, dict):
        r.update({k: short(o.get(k)) for k in ("kind", "said", "label", "error", "status", "id", "situation")})
        if o.get("kind") != "talk" and o.get("id"):
            r["became_task"] = True
            r["task"] = poll(o["id"], 90)
    else:
        r["raw"] = short(o)
    return r


def poll(tid, limit):
    t0, last, seen = time.time(), None, []
    while time.time() - t0 < limit:
        c, s, d = api("GET", f"/api/web/tasks/{tid}", timeout=60)
        if c != 200 or not isinstance(d, dict):
            seen.append([round(time.time() - t0, 1), c, s, short(d)]); time.sleep(1); continue
        st = (d.get("status"), d.get("stage"))
        if st != last:
            seen.append([round(time.time() - t0, 1), *st]); last = st
        if d.get("status") in TERMINAL:
            break
        time.sleep(1)
    res = (d.get("result") or {}) if isinstance(d, dict) else {}
    ans = res.get("answer") if isinstance(res, dict) else None
    out = {"t_end": round(time.time() - t0, 1), "status": d.get("status") if isinstance(d, dict) else None,
           "error": short(d.get("error"), 400) if isinstance(d, dict) else None, "trace": seen[-8:],
           "answer": short(ans[0].get("text") if isinstance(ans, list) and ans and isinstance(ans[0], dict) else ans, 300),
           "limitations": [short(x, 200) for x in (res.get("limitations") or [])[:3]] if isinstance(res, dict) else None,
           "generated_by": res.get("generated_by") if isinstance(res, dict) else None,
           "sources": len(res.get("sources") or []) if isinstance(res, dict) else None,
           "caution": short(d.get("caution"), 300) if isinstance(d, dict) else None}
    if isinstance(d, dict) and d.get("status") not in TERMINAL:
        c, s, _ = api("POST", f"/api/web/tasks/{tid}/cancel", {}, timeout=60)
        out["cancelled_after_limit"] = [c, s]
    return out


def question(limit=100):
    N[0] += 1
    t0 = time.time()
    c, s, o = api("POST", "/api/web/tasks", {"objective": os.environ.get("UAT_Q") or f"What is the vellichor value number {N[0]} reported by the fixture pages?"},
                  timeout=150)
    r = {"post_code": c, "post_s": s}
    if isinstance(o, dict):
        r["kind"] = o.get("kind") or "task"
        r["post_said"] = short(o.get("said") or o.get("error"))
        if o.get("id"):
            r["choice"] = short((o.get("choice") or {}).get("because_words"))
            r.update(poll(o["id"], limit))
    else:
        r["raw"] = short(o)
    r["t_total"] = round(time.time() - t0, 1)
    return r


def report(base_tid):
    out = {}
    for name, path in (("task", f"/api/web/tasks/{base_tid}"), ("tasks", "/api/web/tasks"), ("self", "/api/self"),
                       ("presence", "/api/presence"), ("llm", "/api/llm/status"), ("knowledge", "/api/web/knowledge"),
                       ("resume", "/api/web/resume")):
        c, s, o = api("GET", path, timeout=60)
        out[name] = [c, s] + ([short(o.get("error"))] if isinstance(o, dict) and o.get("error") else [])
    return out


def cell(service, mode, base_tid, moments):
    rec = {"service": service, "mode": mode, "at": time.strftime("%H:%M:%S")}
    fault(service, mode)
    time.sleep(0.5)
    try:
        if service == "voice":
            rec["voice"] = voiceflow.run(f"{service}/{mode}")
        if "r" in moments:
            rec["remark"] = remark()
        if "q" in moments:
            rec["question"] = question()
        if "v" in moments:
            rec["report"] = report(base_tid)
    finally:
        fault(service, "ok")
    time.sleep(1)
    rec["recovery"] = {"remark": remark()}
    rq = question(60)
    rec["recovery"]["question"] = {k: rq.get(k) for k in ("post_s", "kind", "status", "t_end", "error", "answer", "post_said")}
    if service == "voice":
        v = voiceflow.run("recovery")
        rec["recovery"]["voice"] = {"asr": v.get("audio_final"), "t_reply": v.get("t_reply"), "speech": v.get("speech")}
    return rec


if __name__ == "__main__":
    out, services, modes = sys.argv[1], sys.argv[2].split(","), sys.argv[3].split(",")
    base = sys.argv[sys.argv.index("--baseline") + 1]
    moments = sys.argv[sys.argv.index("--moments") + 1] if "--moments" in sys.argv else "rqv"
    with open(out, "a") as f:
        for svc in services:
            for mode in modes:
                rec = cell(svc, mode, base, moments)
                f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush()
                print(svc, mode, "done", time.strftime("%H:%M:%S"), flush=True)
