"""UAT ops/crash (F1, D3 mechanics): kill -9 trials against a scratch individual run by `nsf start` (S-main).
Usage: python trial.py NAME KIND TARGET [N] [--delay S]
KIND: queued searching reading synth talk act checkpoint forget idle    TARGET: worker console pocket sup all
Writes one JSON line per trial to trials.jsonl beside this file. Stand-ins only (evidence S/D). Test harness, not product."""
import json, os, random, signal, sqlite3, subprocess, sys, threading, time, urllib.request

EV = os.path.dirname(os.path.abspath(__file__))
BASE, CPORT, ACTPORT = 27400, 27412, 27420
PY = "/home/rohn/neuroscifi/.venv/bin/python"
SRC = "/home/rohn/neuroscifi/.claude/worktrees/uat/src"


def env_of(name):
    u = f"/tmp/claude-1000/uat/ops/i/{name}"
    h = f"{u}/home"
    e = dict(os.environ, HOME=h, XDG_CONFIG_HOME=f"{h}/.config", XDG_DATA_HOME=f"{h}/.local/share",
             XDG_STATE_HOME=f"{h}/.local/state", XDG_CACHE_HOME=f"{h}/.cache", TMPDIR=f"{u}/tmp",
             PYTHONPATH=f"{SRC}:/tmp/claude-1000/uat/ops/hook", UAT_WEB_PORT=str(BASE + 7))
    for k in ("NSF_DB", "DISPLAY", "WAYLAND_DISPLAY"):
        e.pop(k, None)
    return u, e


class Ind:
    def __init__(self, name):
        self.name = name
        self.u, self.env = env_of(name)
        self.data = f"{self.u}/home/.local/share/neuroscifi"
        self.db = f"{self.data}/individual.sqlite"
        self.urlf = f"{self.data}/individual.console.url"
        import glob
        try:
            rec = json.load(open(f"{self.u}/home/.config/neuroscifi/setup.json"))
            argv = [s for s in rec["services"] if s["name"] == "console"][0]["argv"]
            self.cport = int(argv[argv.index("--port") + 1])
        except (OSError, ValueError, IndexError, KeyError):
            self.cport = CPORT
        self.logn = max([int(x[-7:-4]) for x in glob.glob(f"{self.u}/start-[0-9][0-9][0-9].log")] or [0])

    def nsf(self, *args, timeout=120):
        r = subprocess.run([PY, "-m", "neuroscifi.cli", *args], env=self.env, capture_output=True, text=True,
                           timeout=timeout)
        return r.returncode, r.stdout, r.stderr

    def start(self):
        self.logn += 1
        log = f"{self.u}/start-{self.logn:03d}.log"
        old = os.path.getmtime(self.urlf) if os.path.exists(self.urlf) else 0
        subprocess.Popen(["setsid", "/home/rohn/neuroscifi/.omc/bin/capped", PY, "-m", "neuroscifi.cli", "start",
                          "--no-browser"], env=dict(self.env, CAP="2G"), stdout=open(log, "w"),
                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        t0 = time.time()
        while time.time() - t0 < 60:
            if os.path.exists(self.urlf) and os.path.getmtime(self.urlf) > old:
                try:
                    self.api("GET", "/api/self")
                    return log, round(time.time() - t0, 2)
                except Exception:
                    pass
            time.sleep(0.3)
        return log, None

    def token(self):
        return open(self.urlf).read().strip().split("#token=")[1]

    def api(self, method, path, body=None, timeout=30):
        req = urllib.request.Request(f"http://127.0.0.1:{self.cport}{path}", method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": "Bearer " + self.token(),
                                              "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"null")

    def pids(self):
        out = {}
        home = f"HOME={self.u}/home".encode()
        for p in os.listdir("/proc"):
            if not p.isdigit():
                continue
            try:
                envb = open(f"/proc/{p}/environ", "rb").read().split(b"\0")
                if home not in envb:
                    continue
                cmd = open(f"/proc/{p}/cmdline", "rb").read().split(b"\0")
                stat = open(f"/proc/{p}/stat").read()
            except OSError:
                continue
            if stat.split(") ")[1].split()[0] == "Z":
                continue
            c = b" ".join(cmd).decode(errors="replace")
            if "neuroscifi.cli" not in c:
                continue
            elif " start" in c:
                role = "sup"
            elif "web work" in c:
                role = "worker"
            elif " console " in c:
                role = "console"
            elif "pocket serve" in c:
                role = "pocket"
            else:
                role = "child:" + c.split("neuroscifi.cli", 1)[1][:40].strip()
            out.setdefault(role, []).append(int(p))
        return out

    def files(self):
        names = []
        for root in (self.data, f"{self.u}/tmp", f"{self.u}/home/.config/neuroscifi", f"{self.u}/home/.local/state"):
            for dp, dn, fn in os.walk(root):
                for f in fn:
                    full = os.path.join(dp, f)
                    if f.endswith((".lock", ".sock", ".worker", ".url", ".pid")) or "lock" in f or \
                            os.path.exists(full) and not os.path.isfile(full) or "unfinished" in f or ".tmp" in f:
                        names.append(full.replace(self.u, "~"))
        return sorted(names)

    def q(self, sql, args=()):
        c = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True, timeout=10)
        try:
            return c.execute(sql, args).fetchall()
        finally:
            c.close()


def standin_log():
    with urllib.request.urlopen(f"http://127.0.0.1:{BASE}/log?n=2000", timeout=5) as r:
        return json.loads(r.read())


def fault(svc, mode, delay=None):
    urllib.request.urlopen(f"http://127.0.0.1:{BASE}/fault?svc={svc}&mode={mode}" +
                           (f"&delay={delay}" if delay else ""), timeout=5).read()


def actlog():
    with urllib.request.urlopen(f"http://127.0.0.1:{ACTPORT}/log?n=500", timeout=5) as r:
        return json.loads(r.read())


def act_delay(s, plan=0):
    urllib.request.urlopen(f"http://127.0.0.1:{ACTPORT}/delay?s={s}&plan={plan}", timeout=5).read()


def kill(ind, target):
    p = ind.pids()
    roles = {"worker": ["worker"], "console": ["console"], "pocket": ["pocket"], "sup": ["sup"],
             "all": [r for r in p]}[target]
    killed = []
    for r in roles:
        for pid in p.get(r, []):
            try:
                os.kill(pid, signal.SIGKILL)
                killed.append((r, pid))
            except OSError:
                pass
    return killed


def wait_stage(ind, tid, want, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = ind.q("SELECT status, stage FROM web_tasks WHERE id=?", (tid,))
        if r and (r[0][0] in want or r[0][1] in want):
            return r[0]
        time.sleep(0.05)
    return ind.q("SELECT status, stage FROM web_tasks WHERE id=?", (tid,))


def task_counts(entries, words):
    s = sum(1 for e in entries if e["svc"] == "search" and e["p"].startswith("/search") and words in e["p"])
    return s


def run_trial(ind, kind, target, delay, accepted):
    rec = {"ind": ind.name, "kind": kind, "target": target, "t": time.time()}
    p0 = ind.pids()
    if "sup" not in p0 or "console" not in p0 or "worker" not in p0:
        for v in p0.values():
            for pid in v:
                os.kill(pid, signal.SIGKILL)
        time.sleep(1)
        rec["prestart"] = ind.start()
        time.sleep(2)
    loglen = os.path.getsize(f"{ind.u}/start-{ind.logn:03d}.log")
    nonce = f"{random.randrange(10**6):06d}"
    tid, posted, err = None, {}, None
    before = len(standin_log())
    if kind in ("searching",):
        fault("search", "slow", 8)
    if kind == "reading":
        fault("web", "slow", 8)
    if kind == "synth":
        fault("model", "slow", 8)
    if kind == "act":
        act_delay(delay or 3)
    try:
        if kind == "queued":
            fault("search", "slow", 8)
            first = ind.api("POST", "/api/web/tasks", {"objective": f"What is the density of alloy Q{nonce}a?"})
            accepted.append(first["id"])
            time.sleep(0.5)
            t = ind.api("POST", "/api/web/tasks", {"objective": f"What is the density of alloy Q{nonce}?"})
            tid = t["id"]
        elif kind in ("searching", "reading", "synth"):
            t = ind.api("POST", "/api/web/tasks", {"objective": f"What is the density of alloy Q{nonce}?"})
            tid = t["id"]
        elif kind == "act":
            os.makedirs(f"{ind.u}/work", exist_ok=True)
            src = f"{ind.u}/work/n{nonce}.txt"
            open(src, "w").write("hello\n")
            t = ind.api("POST", "/api/web/tasks", {"objective": f"Rename n{nonce}.txt in work to m{nonce}.txt"})
            tid = t.get("id")
            rec["act_submit"] = {k: t.get(k) for k in ("mode", "status", "kind")}
        if tid:
            accepted.append(tid)
        rec["task"] = tid
        if kind == "talk":
            fault("model", "slow", 8)

            def post():
                try:
                    posted["r"] = ind.api("POST", "/api/web/tasks", {"objective": f"I like the colour teal {nonce}"},
                                          timeout=60)
                except Exception as e:
                    posted["e"] = repr(e)[:200]
            th = threading.Thread(target=post, daemon=True); th.start(); time.sleep(delay or 2)
        elif kind == "checkpoint":
            def post():
                try:
                    posted["r"] = ind.api("POST", "/api/checkpoints", {}, timeout=120)
                except Exception as e:
                    posted["e"] = repr(e)[:200]
            rec["ckpt_before"] = ind.q("SELECT count(*) FROM checkpoints")[0][0]
            th = threading.Thread(target=post, daemon=True); th.start(); time.sleep(delay or 0.3)
        elif kind == "forget":
            victim = ind.q("SELECT id FROM web_tasks WHERE status IN ('completed','partial') AND mode!='act' "
                           "ORDER BY created_at LIMIT 1")
            rec["forget_target"] = victim[0][0] if victim else None
            if victim:
                accepted.remove(victim[0][0]) if victim[0][0] in accepted else None

            def post():
                try:
                    posted["r"] = ind.api("POST", "/api/forget", {"kind": "research", "target": victim[0][0]},
                                          timeout=120)
                except Exception as e:
                    posted["e"] = repr(e)[:200]
            th = threading.Thread(target=post, daemon=True); th.start(); time.sleep(delay or 0.2)
        elif kind == "queued":
            rec["at_kill"] = wait_stage(ind, tid, ("queued",), 5)
        elif kind in ("searching", "reading", "synth"):
            want = {"searching": ("discovering",), "reading": ("reading",), "synth": ("synthesizing", "evaluating")}
            rec["at_kill"] = wait_stage(ind, tid, want[kind], 40)
            time.sleep(delay or 1)
        elif kind == "act":
            rec["at_kill"] = wait_stage(ind, tid, ("acting",), 30)
            time.sleep(delay or 1)
            rec["act_steps_before"] = ind.q("SELECT n, result, risk FROM nervous_steps WHERE episode_id IN (SELECT id FROM "
                                            "nervous_episodes WHERE task_id=?)", (tid,)) if tid else None
        elif kind == "idle":
            time.sleep(delay or 1)
    except Exception as e:
        err = repr(e)[:300]
    rec["pre_err"] = err
    rec["pre_state"] = ind.q("SELECT status, stage FROM web_tasks WHERE id=?", (tid,)) if tid else None
    rec["killed"] = kill(ind, target)
    tk = time.time()
    # what a person sees in the next seconds
    time.sleep(1.5)
    rec["alive_1s"] = {k: len(v) for k, v in ind.pids().items()}
    probe = {}
    for path in ("/api/presence", "/api/inventory?measure=1", f"/api/web/tasks/{tid}" if tid else "/api/self"):
        try:
            out = ind.api("GET", path, timeout=5)
            probe[path] = json.dumps(out)[:600]
        except Exception as e:
            probe[path] = "ERR " + repr(e)[:120]
    rec["probe_after_kill"] = probe
    for path in ("/api/presence", "/api/inventory?measure=1"):     # what it says about the worker
        v = probe.get(path, "")
        rec.setdefault("worker_words", {})[path] = [w for w in ("worker", "research", "not running", "stopped")
                                                     if w in v.lower()]
    t0 = time.time()
    while time.time() - t0 < 20 and any(r in ind.pids() for r in ("sup", "worker", "console", "pocket")):
        time.sleep(0.5)
    left = ind.pids()
    rec["alive_after_20s"] = {k: v for k, v in left.items()}
    rec["orphans"] = sum(len(v) for v in left.values())
    for v in left.values():
        for pid in v:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
    with open(f"{ind.u}/start-{ind.logn:03d}.log", errors="replace") as f:
        f.seek(loglen)
        rec["start_said"] = f.read()[-1500:]
    rec["files_after_stop"] = ind.files()
    rec["post"] = {k: (v if isinstance(v, str) else json.dumps(v)[:400]) for k, v in posted.items()}
    for svc in ("search", "web", "model"):
        fault(svc, "ok")
    if kind == "act":
        act_delay(0)
    ent_kill = standin_log()
    # integrity before restart
    rec["integrity_before_restart"] = ind.q("PRAGMA integrity_check")[0][0]
    rec["status_dead"] = ind.q("SELECT status, stage, lease_holder IS NOT NULL FROM web_tasks WHERE id=?", (tid,)) \
        if tid else None
    log, secs = ind.start()
    rec["restart_secs"] = secs
    time.sleep(3)
    rec["restart_said"] = open(log, errors="replace").read()[:2500]
    # let the worker finish the task
    if tid:
        t0 = time.time()
        while time.time() - t0 < 90:
            st = ind.q("SELECT status FROM web_tasks WHERE id=?", (tid,))
            if not st or st[0][0] in ("completed", "partial", "failed", "cancelled"):
                break
            time.sleep(1)
        rec["final"] = ind.q("SELECT status, stage, error FROM web_tasks WHERE id=?", (tid,))
        rec["events"] = [r[0] + (" " + r[1][:120] if r[0] in ("decision", "started", "resumed", "error", "failed")
                                 else "") for r in
                         ind.q("SELECT kind, coalesce(stage,'')||' '||coalesce(detail,'') FROM web_events WHERE task_id=? ORDER BY id", (tid,))]
        try:
            rec["task_view"] = {k: v for k, v in ind.api("GET", f"/api/web/tasks/{tid}").items()
                                if k in ("status", "error", "worker_alive", "origin_label")}
        except Exception as e:
            rec["task_view"] = repr(e)[:200]
    ent = standin_log()
    words = f"Q{nonce}"
    rec["search_reqs"] = {"before_kill": task_counts(ent_kill, words), "total": task_counts(ent, words)}
    rec["standin_reqs_trial"] = len(ent) - before if len(ent) < 2000 else None
    if kind == "act":
        rec["act_calls"] = [c for e in actlog() if e["t"] >= rec["t"] for c in e.get("calls", [])]
        rec["act_files"] = sorted(f for f in os.listdir(f"{ind.u}/work") if nonce in f)
        rec["act_steps"] = ind.q("SELECT n, result, risk FROM nervous_steps WHERE episode_id IN (SELECT id FROM nervous_episodes "
                                 "WHERE task_id=?)", (tid,)) if tid else None
        rec["act_questions"] = [r[0][:300] for r in ind.q("SELECT question FROM pending WHERE scope=?",
                                                           ("web:action:" + str(tid),))]
    if kind == "talk":
        rec["talk_rows"] = ind.q("SELECT count(*) FROM web_tasks WHERE objective LIKE ?", (f"%{nonce}%",))
    if kind == "checkpoint":
        rec["ckpts"] = ind.q("SELECT id, status, path FROM checkpoints ORDER BY id DESC LIMIT 3")
        ck = f"{ind.data}/checkpoints"
        rec["ckpt_files"] = sorted(os.listdir(ck)) if os.path.isdir(ck) else []
    if kind == "forget" and rec.get("forget_target"):
        rec["forgotten_rows_left"] = ind.q("SELECT count(*) FROM web_tasks WHERE id=?", (rec["forget_target"],))
    # lost / duplicated accepted work
    have = {r[0] for r in ind.q("SELECT id FROM web_tasks")}
    rec["lost"] = [a for a in accepted if a not in have]
    rec["dup_objectives"] = ind.q("SELECT objective, count(*) FROM web_tasks GROUP BY objective HAVING count(*)>1")
    rec["running_left"] = ind.q("SELECT id, status FROM web_tasks WHERE status NOT IN "
                                "('completed','partial','failed','cancelled','queued')")
    # D3: the resume offer, console and CLI
    try:
        ro = ind.api("GET", "/api/web/resume")
        rec["resume_api"] = {"kind": ro.get("kind"), "task": (ro.get("task") or {}).get("id") if isinstance(
            ro.get("task"), dict) else ro.get("task_id") or ro.get("task"), "raw": json.dumps(ro)[:500]}
    except Exception as e:
        rec["resume_api"] = repr(e)[:200]
    rc, out, errs = ind.nsf("web", "ask", "Pick up where we stopped", timeout=60)
    rec["resume_cli"] = {"rc": rc, "out": out[:600], "err": errs[:300]}
    rec["integrity"] = ind.q("PRAGMA integrity_check")[0][0]
    rc, out, errs = ind.nsf("doctor", "--db", ind.db, timeout=60)
    rec["doctor_rc"] = rc
    rec["doctor_tail"] = (out + errs)[-400:]
    return rec


def main():
    name, kind, target = sys.argv[1:4]
    n = int(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4].isdigit() else 1
    delay = float(sys.argv[sys.argv.index("--delay") + 1]) if "--delay" in sys.argv else None
    ind = Ind(name)
    accf = f"{ind.u}/accepted.json"
    accepted = json.load(open(accf)) if os.path.exists(accf) else []
    for _ in range(n):
        rec = run_trial(ind, kind, target, delay, accepted)
        json.dump(accepted, open(accf, "w"))
        with open(f"{EV}/trials.jsonl", "a") as f:
            f.write(json.dumps(rec, default=str) + "\n")
        print(json.dumps({k: rec.get(k) for k in ("kind", "target", "pre_state", "killed", "alive_1s", "orphans",
                                                   "status_dead", "final", "lost", "dup_objectives", "running_left",
                                                   "search_reqs", "integrity", "doctor_rc")}, default=str))


if __name__ == "__main__":
    main()
