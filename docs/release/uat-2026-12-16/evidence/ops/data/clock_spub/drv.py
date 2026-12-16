"""UAT clock driver: compact console API calls. usage: drv.py CMD [ARG]  (env T token, CPORT default 27672)
ask TEXT | research TEXT | remark TEXT | tasks | task ID | wait ID [S] | resume | presence | status"""
import json, os, sys, time, urllib.request
P = os.environ.get("CPORT", "27672")
def api(m, path, body=None):
    r = urllib.request.Request(f"http://127.0.0.1:{P}{path}", method=m, data=None if body is None else json.dumps(body).encode(),
                               headers={"Authorization": "Bearer " + os.environ["T"], "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=90) as f: return json.loads(f.read() or b"null")
    except urllib.error.HTTPError as e: return {"http": e.code, "body": e.read()[:400].decode(errors="replace")}
def brief(t):
    keys = ("id", "status", "stage", "origin", "created_at", "updated_at", "started_at", "finished_at", "lease_expires_at", "error")
    d = {k: t.get(k) for k in keys if k in t}
    for k, v in t.items():
        if isinstance(v, str) and ("ago" in v or "ahead" in v or "in the future" in v or "-" == v[:1]): d[k] = v
        if k not in d and any(w in k for w in ("_text", "when", "age", "elapsed", "duration", "took")): d[k] = v
    d["objective"] = str(t.get("objective"))[:50]
    return d
cmd, arg = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
now = time.time()
if cmd in ("ask", "research", "remark"):
    b = {"objective": arg}
    if cmd == "research": b["route"] = "research"
    out = api("POST", "/api/web/tasks", b); out = {k: (str(v)[:160] if isinstance(v, str) else v) for k, v in out.items()} if isinstance(out, dict) else out
    print(json.dumps({k: out[k] for k in list(out)[:12]} if isinstance(out, dict) else out))
elif cmd == "tasks":
    out = api("GET", "/api/web/tasks"); ts = out.get("tasks", out) if isinstance(out, dict) else out
    if isinstance(out, dict): print("keys:", [k for k in out if k != "tasks"], {k: out[k] for k in out if k not in ("tasks",) and not isinstance(out[k], (list, dict))})
    for t in ts if isinstance(ts, list) else []: print(json.dumps(brief(t)))
elif cmd == "task":
    print(json.dumps(brief(api("GET", f"/api/web/tasks/{arg}"))))
elif cmd == "wait":
    for i in range(int(sys.argv[3]) if len(sys.argv) > 3 else 120):
        t = api("GET", f"/api/web/tasks/{arg}")
        if t.get("status") in ("completed", "failed", "cancelled", "partial", "interrupted"): break
        time.sleep(1)
    print(f"after {i}s:", json.dumps(brief(t)))
elif cmd == "resume":
    print(json.dumps(api("GET", "/api/web/resume"))[:1500])
elif cmd == "raw":
    print(json.dumps(api("GET", arg))[:int(sys.argv[3]) if len(sys.argv) > 3 else 3000])
elif cmd == "presence":
    def walk(o, p=""):
        if isinstance(o, dict):
            for k, v in o.items(): walk(v, f"{p}.{k}")
        elif isinstance(o, list):
            for i, v in enumerate(o[:20]): walk(v, f"{p}[{i}]")
        elif isinstance(o, str) and any(w in o for w in ("ago", "minute", "hour", "day", "second", "week", "year", "ahead", "since", "yesterday", "running", "working")): print(p, "=", o[:140])
        elif isinstance(o, (int, float)) and not isinstance(o, bool) and any(w in p.lower() for w in ("age", "since", "_at", "elapsed", "ago", "second", "duration")): print(p, "=", o, f"(now-{now - o:.0f}s)" if o > 1e9 else "")
    walk(api("GET", "/api/presence"))
