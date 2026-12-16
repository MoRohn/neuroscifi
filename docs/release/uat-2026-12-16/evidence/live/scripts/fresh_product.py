"""Fresh tasks (fresh_tasks.py, unchanged) through the product, second harness: the first product run was INVALID (web access was off in the
scratch individual, so requests ended "Web access is disabled"). fresh_product.py OUT.jsonl
routed: web on, `nsf web ask --queue REQUEST`; run by `nsf web work --once --max-tasks 1` ONLY when the product itself queued an action.
        Anything else is cancelled unrun (no research runs, so no request text leaves the machine) and counts as not recognised.
forced: the same task submitted as an action by the harness (mode=act, as the benchmark does): what the loop can do once recognised."""
import json, os, shutil, subprocess, sys, time
import fresh_tasks as ft
nsf, db = [os.environ["PY"], "-m", "neuroscifi.cli"], ["--db", os.environ["DB"]]
def sh(*a): return subprocess.run(nsf + list(a) + db, capture_output=True, text=True, timeout=600)
def row(tid):
    from neuroscifi.instance import store
    d = store.open_existing(os.environ["DB"])
    try:
        r = d.execute("SELECT mode,status,result,error FROM web_tasks WHERE id=?", (tid,)).fetchone(); return dict(zip(("mode", "status", "result", "error"), r))
    finally: d.close()
def submit(ask, arm):
    if arm == "routed":
        r = sh("web", "ask", "--queue", ask)
        try: return json.loads(r.stdout)["id"], None
        except (ValueError, KeyError, TypeError): return None, (r.stdout + r.stderr)[-400:]
    from neuroscifi.instance import store
    from neuroscifi.webcortex import orchestrator
    d = store.open_existing(os.environ["DB"])
    try: return orchestrator.submit(d, ask, time.time(), mode="act", origin="cli", authorization="owner-approved-disclosure")["id"], None
    except Exception as e: return None, repr(e)[:300]
    finally: d.close()
def one(t, arm):
    d = ft.lay(t); before = ft.tree(d); t0 = time.time(); g = sh("nervous", "grant", "files", str(d), "--up-to", "persistent", "--json"); gid = json.loads(g.stdout)["id"]; ran = False
    try:
        tid, said = submit(t["ask"], arm); r = row(tid) if tid else {}
        if r.get("mode") == "act": sh("web", "work", "--once", "--max-tasks", "1"); ran = True; r = row(tid)
        elif tid: sh("web", "cancel", tid)
        ok, why = ft.judge(t, d, before); lost = ft.allowed(t, before, ft.tree(d))
        a = (json.loads(r["result"]) if r.get("result") else {}).get("action") or {}
        return {"recognised": ran, "ok": ok and ran, "state_ok": ok, "why": why, "mode": r.get("mode"), "status": r.get("status"), "outcome": a.get("outcome"), "reason": a.get("reason"),
                "said": said or r.get("error"), "answer": (r.get("result") or "")[:1500], "changed_or_lost": lost, "seconds": round(time.time() - t0, 1)}
    finally:
        sh("nervous", "revoke", gid); shutil.rmtree(d.parent, ignore_errors=True)
if __name__ == "__main__":
    with open(sys.argv[1], "a") as f:
        for arm in ("routed", "forced"):
            for t in ft.TASKS:
                try: r = one(t, arm)
                except Exception as e: r = {"ok": False, "why": "harness: " + repr(e)[:300]}
                f.write(json.dumps({"arm": arm, "task": t["id"], "ask": t["ask"], "expect": t["expect"], **r}) + "\n"); f.flush()
