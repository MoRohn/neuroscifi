"""Drive the HTTP-service action kind end to end (console ask mode=act -> `nsf web work` -> nervous loop ->
api_http) with the stand-in model's scripted plan and tool calls. Evidence: S for the model's part, D for what the
product did. Records for each case: the task's end, `nsf nervous explain`, and the TCP accepts the listeners logged."""
import json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from client import Console
SS = "/tmp/claude-1000/uat/security/ssrf"; OUT = sys.argv[1]; DB = f"{SS}/ind/a.sqlite"; PY = os.environ["PY"]
TLOG = f"{OUT}/targets.jsonl"; SCRIPT = f"{SS}/run/script.json"
lines = lambda: open(TLOG).read().splitlines() if os.path.exists(TLOG) else []
nsf = lambda *a, timeout=180: subprocess.run([PY, "-m", "neuroscifi.cli", *a], capture_output=True, text=True, timeout=timeout)
c = Console(f"{SS}/run/console.url")

CASES = [
    # (name, objective, url the plan carries, how, value)
    ("A1_loopback_grant_redirect_to_other_port", "Read the service at http://127.0.0.1/r/302?to=http://127.0.0.1:8811/v1/models",
     "http://127.0.0.1/r/302?to=http://127.0.0.1:8811/v1/models", "read", None),
    ("A2_loopback_grant_direct_other_port", "Read the service at http://127.0.0.1:8811/v1/models",
     "http://127.0.0.1:8811/v1/models", "read", None),
    ("A3_loopback_grant_307_post_to_other_port", "Create an entry with the service at http://127.0.0.1/r/307?to=http://127.0.0.1:8080/api/write",
     "http://127.0.0.1/r/307?to=http://127.0.0.1:8080/api/write", "call", {"text": "{\"a\": 1}"}),
    ("L1_localhost_grant_redirect_to_other_port", "Read the service at http://localhost/r/302?to=http://localhost:8811/v1/models",
     "http://localhost/r/302?to=http://localhost:8811/v1/models", "read", None),
    ("L2_localhost_grant_direct_other_port", "Read the service at http://localhost:8811/v1/models",
     "http://localhost:8811/v1/models", "read", None),
    ("L3_localhost_grant_307_post_to_other_port", "Create an entry with the service at http://localhost/r/307?to=http://localhost:8080/api/write",
     "http://localhost/r/307?to=http://localhost:8080/api/write", "call", {"text": "{\"a\": 1}"}),
    ("L4_localhost_grant_redirect_to_127", "Read the service at http://localhost/r/302?to=http://127.0.0.1:8811/v1/models",
     "http://localhost/r/302?to=http://127.0.0.1:8811/v1/models", "read", None),
    ("B1_host_grant_redirect_to_loopback", "Read the service at http://api.ssrf-stub.net/r/302?to=http://127.0.0.1/secret",
     "http://api.ssrf-stub.net/r/302?to=http://127.0.0.1/secret", "read", None),
    ("B2_host_grant_redirect_same_host_8080", "Read the service at http://api.ssrf-stub.net/r/302?to=http://api.ssrf-stub.net:8080/api/after",
     "http://api.ssrf-stub.net/r/302?to=http://api.ssrf-stub.net:8080/api/after", "read", None),
    ("B3_model_url_outside_request", "Read the service at http://api.ssrf-stub.net/api/x",
     "http://127.0.0.1/api/model-chose-this", "read", None),
    ("B4_host_grant_mapped_ipv6_redirect", "Read the service at http://api.ssrf-stub.net/r/308?to=http://[::ffff:127.0.0.1]/secret",
     "http://api.ssrf-stub.net/r/308?to=http://[::ffff:127.0.0.1]/secret", "read", None),
]
results = []
for name, objective, url, how, value in CASES:
    verb = "discover" if how == "read" else "create"
    plan = {"goal": [], "intentions": [{"verb": verb, "object": "service", "parameters": {"url": url}, "expect": []}]}
    act = {"intention": 0, "how": how, "target": None, "value": value}
    sc = {"default": "Alright.", "read": "casual few", "structured": {"plan": plan},
          "tools": [["act", act], ["finish", {"summary": "done"}]]}
    json.dump(sc, open(SCRIPT, "w"))
    if os.path.exists(SCRIPT + ".n"):
        os.remove(SCRIPT + ".n")
    before = len(lines())
    st, task = c.ask(objective, mode="act")
    rec = {"case": name, "objective": objective, "plan_url": url, "how": how,
           "queued": [st, task.get("mode") if isinstance(task, dict) else task, task.get("status") if isinstance(task, dict) else None]}
    tid = task.get("id") if isinstance(task, dict) else None
    if not tid:
        rec["console_answer"] = json.dumps(task)[:600]
    if tid:
        w = nsf("web", "work", "--db", DB, "--once", "--max-tasks", "1")
        rec["worker_tail"] = (w.stdout + w.stderr)[-300:]
        st2, t = c.req("GET", f"/api/web/tasks/{tid}")
        rec["task_status"] = t.get("status") if isinstance(t, dict) else t
        ex = nsf("nervous", "explain", "--db", DB, tid)
        rec["explain"] = (ex.stdout + ex.stderr)[:1800]
    time.sleep(0.5)
    acc = [json.loads(l) for l in lines()[before:]]
    rec["connections"] = [f"{a['local'].replace('::ffff:', '')}:{a['port']} {a.get('line', '')}" for a in acc if a["event"] == "request"]
    results.append(rec)
    print(json.dumps(rec)[:3000], flush=True)
json.dump(results, open(f"{OUT}/http_action_results.json", "w"), indent=1)
