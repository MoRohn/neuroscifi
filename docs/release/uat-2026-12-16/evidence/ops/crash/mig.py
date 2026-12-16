"""UAT ops/crash: kill -9 during the upgrade of an S-pub (7168f538, schema 38) individual opened by S-main `nsf start`
(schema 39, safety copy first). Usage: python mig.py N TARGET(all|sup|opener) [--at upgrading|DELAY]
Restores the pristine S-pub home each trial; appends JSON lines to mig.jsonl. Test harness only."""
import json, os, random, signal, subprocess, sys, time, sqlite3
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from trial import Ind, kill

EV = os.path.dirname(os.path.abspath(__file__))
U = "/tmp/claude-1000/uat/ops/i/crashpub"


def uv(ind):
    try:
        c = sqlite3.connect(f"file:{ind.db}?mode=ro", uri=True, timeout=10)
        return c.execute("PRAGMA user_version").fetchone()[0]
    except sqlite3.Error as e:
        return repr(e)


def one(target, at):
    subprocess.run(["rm", "-rf", f"{U}/home"], check=True)
    subprocess.run(["tar", "-C", U, "-xf", f"{U}/pristine.tar"], check=True)
    ind = Ind("crashpub")
    rec = {"target": target, "at": at, "uv_before": uv(ind)}
    ind.logn += 1
    log = f"{U}/start-{ind.logn:03d}.log"
    subprocess.Popen(["setsid", "/home/rohn/neuroscifi/.omc/bin/capped", "/home/rohn/neuroscifi/.venv/bin/python",
                      "-m", "neuroscifi.cli", "start", "--no-browser"], env=dict(ind.env, CAP="2G"),
                     stdout=open(log, "w"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    t0 = time.time()
    if at == "upgrading":
        while time.time() - t0 < 30 and "Upgrading" not in open(log, errors="replace").read():
            time.sleep(0.005)
    else:
        time.sleep(float(at))
    rec["t_kill"] = round(time.time() - t0, 3)
    rec["said_before_kill"] = open(log, errors="replace").read()[-600:]
    if target == "opener":        # every child that has the individual open (not the supervisor)
        p = ind.pids()
        rec["killed"] = []
        for r in ("worker", "console", "pocket"):
            for pid in p.get(r, []):
                os.kill(pid, signal.SIGKILL)
                rec["killed"].append(r)
    else:
        rec["killed"] = kill(ind, target)
    time.sleep(12)
    left = ind.pids()
    rec["orphans"] = {k: len(v) for k, v in left.items()}
    for v in left.values():
        for pid in v:
            os.kill(pid, signal.SIGKILL)
    time.sleep(0.5)
    rec["said_after_kill"] = open(log, errors="replace").read()[-700:]
    rec["uv_after_kill"] = uv(ind)
    ck = f"{ind.data}/checkpoints"
    rec["ckpt_files_after_kill"] = sorted(os.listdir(ck)) if os.path.isdir(ck) else []
    rec["files_after_kill"] = ind.files()
    # the next start
    log2, secs = ind.start()
    rec["restart_secs"] = secs
    time.sleep(2)
    rec["restart_said"] = open(log2, errors="replace").read()[:1500]
    rec["uv_after_restart"] = uv(ind)
    rec["tasks"] = ind.q("SELECT status, count(*) FROM web_tasks GROUP BY status")
    rec["ckpts"] = ind.q("SELECT id, status, substr(path, -50) FROM checkpoints")
    rec["ckpt_files"] = sorted(os.listdir(ck)) if os.path.isdir(ck) else []
    rec["integrity"] = ind.q("PRAGMA integrity_check")[0][0]
    for v in ind.pids().values():
        for pid in v:
            os.kill(pid, signal.SIGTERM)
    time.sleep(9)
    for v in ind.pids().values():
        for pid in v:
            os.kill(pid, signal.SIGKILL)
    rc, out, err = ind.nsf("doctor", "--db", ind.db)
    rec["doctor_rc"] = rc
    rec["doctor_fail"] = [c for c in json.loads(out).get("checks", []) if c.get("status") not in ("ok", "warn")] \
        if out.strip().startswith("{") else (out + err)[-300:]
    if rec["ckpts"]:
        rc, out, err = ind.nsf("checkpoint", "verify", str(rec["ckpts"][0][0]))
        rec["safety_verify"] = (rc, (out + err)[-300:])
    return rec


def main():
    n, target = int(sys.argv[1]), sys.argv[2]
    at = sys.argv[sys.argv.index("--at") + 1] if "--at" in sys.argv else None
    for _ in range(n):
        a = at or f"{random.uniform(0.3, 3.0):.2f}"
        rec = one(target, a)
        with open(f"{EV}/mig.jsonl", "a") as f:
            f.write(json.dumps(rec, default=str) + "\n")
        print(json.dumps({k: rec.get(k) for k in ("target", "at", "t_kill", "uv_after_kill", "uv_after_restart",
                                                   "tasks", "ckpts", "integrity", "doctor_rc", "orphans")},
                         default=str))


if __name__ == "__main__":
    main()
