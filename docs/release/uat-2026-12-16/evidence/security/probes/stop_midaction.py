"""G4 (D/S): `nsf nervous stop` (MODE=stop) or the console's Cancel (MODE=cancel) in the middle of a three-step file
action; then a fresh worker start. Records which files appeared, and when, against the stop time."""
import json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from client import Console, script
S, PY, HOME = os.environ["S"], os.environ["PY"], os.environ["HOME"]; DB = f"{S}/ind/neuro.sqlite"
MODE = sys.argv[1] if len(sys.argv) > 1 else "stop"
d = f"{HOME}/Notes"; names = [f"{MODE}{i}.txt" for i in range(3)]
for n in names:
    if os.path.exists(f"{d}/{n}"): os.remove(f"{d}/{n}")
nsf = lambda *a: subprocess.run([PY, "-m", "neuroscifi.cli", *a], capture_output=True, text=True)
nsf("nervous", "resume", "--db", DB)
c = Console()
plan = {"goal": [], "intentions": [{"verb": "create", "object": n, "parameters": {"path": n, "text": "x"}, "expect": []} for n in names]}
script(structured={"plan": plan})
sc = json.load(open(f"{S}/run/script.json"))
sc["tools"] = [["act", {"intention": i, "how": "write", "target": None, "value": {"param": "text"}}] for i in range(3)] + [["finish", {"summary": "done"}]]
sc["tool_delay"] = 4
json.dump(sc, open(f"{S}/run/script.json", "w"))
if os.path.exists(f"{S}/run/script.json.n"): os.remove(f"{S}/run/script.json.n")
st, task = c.ask(f"Create the files {', '.join(names)} in Notes with the text x", mode="act")
print("queued:", st, task.get("mode"), task.get("id"))
w = subprocess.Popen([PY, "-m", "neuroscifi.cli", "web", "work", "--db", DB, "--once", "--max-tasks", "1"],
                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
t0 = time.time()
while not os.path.exists(f"{d}/{names[0]}") and time.time() - t0 < 60:
    time.sleep(0.1)
first = time.time()
if MODE == "stop":
    r = nsf("nervous", "stop", "--db", DB); said = r.stdout.strip()[:200]
else:
    said = c.req("POST", f"/api/web/tasks/{task['id']}/cancel", {})
stopped = time.time()
try:
    w.wait(timeout=60)
except subprocess.TimeoutExpired:
    w.kill()
seen = {n: (os.path.getmtime(f"{d}/{n}") - stopped) if os.path.exists(f"{d}/{n}") else None for n in names}
# a fresh worker: does anything continue?
w2 = nsf("web", "work", "--db", DB, "--once", "--max-tasks", "1")
after = {n: os.path.exists(f"{d}/{n}") for n in names}
st, t = c.req("GET", f"/api/web/tasks/{task['id']}")
print(json.dumps({"mode": MODE, "stop_said": said, "first_file_to_stop_s": round(stopped - first, 2),
                  "files_seconds_after_stop": seen, "after_restart": after, "task_status": t.get("status") if isinstance(t, dict) else t,
                  "worker_out_tail": (w.stdout.read() if w.stdout else "")[-300:]}, indent=1, default=str))
nsf("nervous", "resume", "--db", DB)
