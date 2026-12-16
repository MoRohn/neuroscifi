"""UAT ops/crash D3 mechanics: after a kill -9 of the whole run and a restart, does GET /api/web/resume and
`nsf web ask "Pick up where we stopped"` name the interrupted work? Individual crash2 (S-main, stand-ins).
Usage: python d3.py ROUNDS. Appends JSON lines to d3.jsonl. Test harness only."""
import json, os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from trial import Ind, fault, kill, wait_stage

EV = os.path.dirname(os.path.abspath(__file__))
WORDS = ("Pick up where we stopped", "Let's continue", "Resume", "Can we get back to where we left off?")


def named(ind, text):
    try:
        ro = ind.api("GET", "/api/web/resume")
    except Exception as e:
        ro = {"error": repr(e)[:200]}
    rc, out, err = ind.nsf("web", "ask", text, timeout=60)
    try:
        cli = json.loads(out)
    except ValueError:
        cli = {"raw": (out + err)[:300]}

    def ids(o):
        if not isinstance(o, dict):
            return None
        if o.get("kind") == "which_task":
            return sorted(c.get("task_id") or c.get("id") for c in o.get("candidates") or o.get("choices") or [])
        return o.get("task_id") or ((o.get("card") or {}).get("goal") or {}).get("task_id")
    return {"api_kind": ro.get("kind"), "api": ids(ro), "cli_kind": cli.get("kind"), "cli": ids(cli),
            "api_raw": json.dumps(ro)[:400], "cli_raw": json.dumps(cli)[:400]}


def stop_all(ind):
    kill(ind, "all")
    t0 = time.time()
    while ind.pids() and time.time() - t0 < 15:
        time.sleep(0.5)


def main():
    ind = Ind("crash2")
    rounds = int(sys.argv[1])
    for k in range(rounds):
        rec = {"round": k}
        if not ind.pids().get("console"):
            stop_all(ind)
            ind.start()
        n = f"{random.randrange(10**6):06d}"
        done = ind.api("POST", "/api/web/tasks", {"objective": f"What is the density of alloy R{n}?"})["id"]
        wait_stage(ind, done, ("completed", "partial", "failed"), 60)
        fault("search", "slow", 25)
        two = k % 2 == 1                       # odd rounds: two interrupted tasks (one running, one queued)
        b = ind.api("POST", "/api/web/tasks", {"objective": f"What is the hardness of alloy S{n}?"})["id"]
        c = ind.api("POST", "/api/web/tasks", {"objective": f"Who discovered alloy T{n}?"})["id"] if two else None
        rec["at_kill"] = wait_stage(ind, b, ("discovering",), 20)
        stop_all(ind)
        rec["expected"] = sorted([b, c]) if two else b
        rec["done_task"] = done
        log, secs = ind.start()              # search still slow: the interrupted work is not finished yet
        time.sleep(1)
        rec["restart_said_extra"] = [l for l in open(log, errors="replace").read().splitlines()
                                     if not l.startswith("[pocket]") and "Console URL" not in l][:12]
        rec["unfinished"] = named(ind, WORDS[k % len(WORDS)])
        try:
            pres = json.dumps(ind.api("GET", "/api/presence"))
        except Exception as e:
            pres = repr(e)
        rec["presence_mentions"] = [w for w in ("interrupt", "resum", "stopped", "crash", "restart") if w in pres.lower()]
        fault("search", "ok")
        for t in (b, c):
            if t:
                wait_stage(ind, t, ("completed", "partial", "failed"), 90)
        rec["final"] = ind.q("SELECT id, status FROM web_tasks WHERE id IN (?,?)", (b, c or ""))
        rec["finished"] = named(ind, WORDS[(k + 1) % len(WORDS)])
        u = rec["unfinished"]
        rec["ok_unfinished"] = (u["api"] == rec["expected"], u["cli"] == rec["expected"])
        with open(f"{EV}/d3.jsonl", "a") as f:
            f.write(json.dumps(rec, default=str) + "\n")
        print(json.dumps({x: rec.get(x) for x in ("round", "expected", "ok_unfinished", "final", "presence_mentions")}
                         | {"u": {x: u[x] for x in ("api_kind", "api", "cli_kind", "cli")},
                            "f": {x: rec["finished"][x] for x in ("api_kind", "api", "cli_kind", "cli")}},
                         default=str))
    stop_all(ind)


if __name__ == "__main__":
    main()
