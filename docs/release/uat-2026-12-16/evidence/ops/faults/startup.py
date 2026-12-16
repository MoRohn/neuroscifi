"""start-up moment: fault set before `nsf start`. usage: startup.py OUT.jsonl SERVICE MODE [UAT_NET]
Stops this individual's nsf start (SIGINT to its supervisor PID), sets the fault, starts nsf, measures until the
console answers, runs remark + question (+ voice flow for voice), then sets ok and checks recovery without restart."""
import json, os, signal, subprocess, sys, time, urllib.request
import importlib
UATI = "/tmp/claude-1000/uat/ops/i/fault1"
out, svc, mode = sys.argv[1], sys.argv[2], sys.argv[3]
net = sys.argv[4] if len(sys.argv) > 4 else ""

def pids():
    r = subprocess.run([f"{UATI}/bin/pids.sh"], capture_output=True, text=True).stdout.split("\n")
    return {int(l.split()[0]): l for l in r if l.strip()}

def stop():
    for pid, line in pids().items():
        if "cli start" in line:
            os.kill(pid, signal.SIGINT)
    t = time.time()
    while pids() and time.time() - t < 30:
        time.sleep(0.5)
    for pid in pids():
        os.kill(pid, signal.SIGKILL)

def start():
    env = dict(os.environ, HOME=f"{UATI}/home", XDG_CONFIG_HOME=f"{UATI}/home/.config", XDG_DATA_HOME=f"{UATI}/home/.local/share",
               XDG_STATE_HOME=f"{UATI}/home/.local/state", XDG_CACHE_HOME=f"{UATI}/home/.cache", TMPDIR=f"{UATI}/tmp",
               PYTHONPATH="/home/rohn/neuroscifi/.claude/worktrees/uat/src:/tmp/claude-1000/uat/ops/hook", UAT_WEB_PORT="27507")
    env.pop("NSF_DB", None)
    if net:
        env["UAT_NET"] = net
    log = open(f"{UATI}/start-{svc}-{mode}{'-' + net if net else ''}.log", "w")
    subprocess.Popen(["setsid", "env", "CAP=2G", "/home/rohn/neuroscifi/.omc/bin/capped", "/home/rohn/neuroscifi/.venv/bin/python",
                      "-m", "neuroscifi.cli", "start", "--no-browser"], env=env, stdout=log, stderr=subprocess.STDOUT,
                     start_new_session=True)
    return log.name

stop()
url_file = f"{UATI}/home/.local/share/neuroscifi/individual.console.url"
old = os.path.getmtime(url_file) if os.path.exists(url_file) else 0
import matrix
matrix.fault(svc, mode)
t0 = time.time(); logname = start()
up = None
while time.time() - t0 < 90:
    if os.path.exists(url_file) and os.path.getmtime(url_file) > old:
        import api; importlib.reload(api); matrix.api = api.api
        try:
            if api.api("GET", "/api/self", timeout=5)[0] == 200:
                up = round(time.time() - t0, 1); break
        except Exception:
            pass
    time.sleep(0.5)
rec = {"service": svc, "mode": mode, "net": net, "moment": "startup", "console_up_s": up, "alive": len(pids())}
if up:
    import voiceflow; importlib.reload(voiceflow)
    if svc == "voice":
        v = voiceflow.run("startup")
        rec["voice"] = {"status_engines": {k: (e.get("state"), e.get("reason")) for k, e in (v["status"][2].get("engines") or {}).items()} if isinstance(v["status"][2], dict) else v["status"], "asr": v.get("audio_final"), "t_reply": v.get("t_reply"), "speech": v.get("speech"), "events": v.get("events")}
    rec["remark"] = matrix.remark()
    rec["question"] = matrix.question(70)
    matrix.fault(svc, "ok"); time.sleep(1)
    rec["recovery"] = {"remark": matrix.remark(), "question": {k: v for k, v in matrix.question(60).items() if k in ("status", "t_end", "error", "post_s", "kind")}}
    if svc == "voice":
        v = voiceflow.run("recovery"); rec["recovery"]["voice"] = {"asr": v.get("audio_final"), "speech": v.get("speech")}
else:
    matrix.fault(svc, "ok")
rec["alive_after"] = len(pids())
rec["start_log_tail"] = open(logname).read()[-1500:]
with open(out, "a") as f:
    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
print(svc, mode, net, "up", up, "alive", rec["alive_after"], flush=True)
