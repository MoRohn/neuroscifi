"""F6 mechanics driver (evidence kind S): fire N remarks + M research questions at once via POST /api/web/tasks,
repeat R rounds, then wait for research to finish and check the STORED rows for cross-talk.
usage: f6_load.py CPORT DATADIR ROUNDS NREMARK NRESEARCH OUT.json [WAIT_S]
"""
import json, random, sqlite3, statistics, sys, threading, time, urllib.request, urllib.error

cport, datadir, rounds, nrem, nres, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
wait_s = float(sys.argv[7]) if len(sys.argv) > 7 else 900
url = open(f"{datadir}/individual.console.url").read().strip()
token = url.split("#token=")[1]
base = f"http://127.0.0.1:{cport}"
rng = random.Random(int(time.time()))
SYL = ["zul", "qar", "nix", "vor", "tem", "bly", "drak", "osh", "pel", "quin", "rax", "suv", "trel", "ung", "wex", "yor", "zeb", "kif", "mog", "plon"]
used = set()


def marker():
    while True:
        m = "".join(rng.choice(SYL) for _ in range(3)) + "ite"
        if m not in used and not any(m in u or u in m for u in used):
            used.add(m)
            return m


def call(method, path, body=None, timeout=120):
    req = urllib.request.Request(base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    t = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            code, text = r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        code, text = e.code, e.read().decode(errors="replace")
    except Exception as e:  # noqa: BLE001
        code, text = -1, repr(e)
    dt = time.monotonic() - t
    try:
        data = json.loads(text)
    except ValueError:
        data = {"_raw": text[:300]}
    return code, data, dt


requests = []
for rnd in range(rounds):
    batch = []
    for _ in range(nrem):
        m = marker()
        batch.append({"round": rnd, "kind": "remark", "marker": m,
                      "objective": f"I keep thinking about {m} this afternoon, it reminds me of my garden."})
    for i in range(nres):
        m = marker()
        q = ["What is {m}?", "When was {m} first described?", "Who discovered {m}?"][i % 3].format(m=m)
        batch.append({"round": rnd, "kind": "research", "marker": m, "objective": q})
    barrier = threading.Barrier(len(batch))

    def go(item):
        barrier.wait()
        item["t0"] = time.time()
        code, data, dt = call("POST", "/api/web/tasks", {"objective": item["objective"]})
        item.update(code=code, latency=round(dt, 3), resp_kind=data.get("kind") or ("task" if "id" in data else None),
                    turn=data.get("turn"), task_id=data.get("id"), status=data.get("status"),
                    said_api=(data.get("said") or "")[:200], error=data.get("error") or data.get("_raw"))
    ths = [threading.Thread(target=go, args=(it,)) for it in batch]
    [t.start() for t in ths]
    [t.join() for t in ths]
    requests += batch
    print(f"round {rnd}: codes={[b['code'] for b in batch]} lat={[b['latency'] for b in batch]}", flush=True)
    time.sleep(1)

# wait for research
t_start = time.time()
task_ids = [r["task_id"] for r in requests if r.get("task_id")]
final = {}
while time.time() - t_start < wait_s:
    pending = 0
    for tid in task_ids:
        if tid in final and final[tid]["status"] in ("completed", "partial", "failed", "cancelled"):
            continue
        code, data, _ = call("GET", f"/api/web/tasks/{tid}")
        task = data.get("task", data)
        final[tid] = {"status": task.get("status"), "finished_at": task.get("finished_at"), "created_at": task.get("created_at")}
        if final[tid]["status"] not in ("completed", "partial", "failed", "cancelled"):
            pending += 1
    if not pending:
        break
    time.sleep(3)
waited = round(time.time() - t_start, 1)

# cross-talk check in the stored data
db = sqlite3.connect(f"file:{datadir}/individual.sqlite?mode=ro", uri=True)
markers = [r["marker"] for r in requests]
problems = []
for r in requests:
    others = [m for m in markers if m != r["marker"]]
    if r.get("turn"):
        row = db.execute("SELECT said, reply, thread FROM dialogue_turns WHERE id=?", (r["turn"],)).fetchone()
        if row is None:
            problems.append({"marker": r["marker"], "why": "turn id not in dialogue_turns"}); continue
        said, reply, thread = row
        r["thread"] = thread
        if r["marker"] not in said:
            problems.append({"marker": r["marker"], "why": "stored said lacks own marker", "said": said[:120]})
        bad = [m for m in others if m in said or m in reply]
        if bad:
            problems.append({"marker": r["marker"], "why": "other markers in turn", "others": bad})
        if r["said_api"] and r["said_api"][:80] not in reply:
            problems.append({"marker": r["marker"], "why": "API said != stored reply"})
    if r.get("task_id"):
        row = db.execute("SELECT objective, coalesce(result,''), coalesce(error,''), status FROM web_tasks WHERE id=?", (r["task_id"],)).fetchone()
        if row is None:
            problems.append({"marker": r["marker"], "why": "task not stored"}); continue
        obj, res, err, st = row
        if r["marker"] not in obj:
            problems.append({"marker": r["marker"], "why": "objective lacks own marker", "objective": obj})
        bad = [m for m in others if m in obj or m in res or m in err]
        if bad:
            problems.append({"marker": r["marker"], "why": "other markers in task", "others": bad})
        r["final_status"] = st
        r["result_has_own_marker"] = r["marker"] in res
# any turn whose said carries a marker but that we did not get back from the API
for m in markers:
    n = db.execute("SELECT count(*) FROM dialogue_turns WHERE said LIKE ?", (f"%{m}%",)).fetchone()[0]
    if n > 1:
        problems.append({"marker": m, "why": f"{n} dialogue_turns rows carry the marker"})
threads = {}
for r in requests:
    if r.get("thread"):
        threads.setdefault(r["thread"], []).append(r["marker"])

rem = sorted(r["latency"] for r in requests if r["kind"] == "remark" and r["code"] == 200)
def pct(xs, p):
    return round(xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))], 3) if xs else None
fin = [v for v in final.values()]
dur = [v["finished_at"] - v["created_at"] for v in fin if v.get("finished_at") and v.get("created_at")]
summary = {
    "rounds": rounds, "per_round": {"remarks": nrem, "research": nres},
    "codes": {str(c): sum(1 for r in requests if r["code"] == c) for c in sorted({r["code"] for r in requests})},
    "kinds": {k: sum(1 for r in requests if r["resp_kind"] == k) for k in sorted({str(r["resp_kind"]) for r in requests}, key=str) if k},
    "kind_mismatch": [(r["kind"], r["resp_kind"], r["objective"]) for r in requests if (r["kind"] == "remark") != (r["resp_kind"] == "talk")][:10],
    "remark_latency_s": {"n": len(rem), "p50": pct(rem, 50), "p95": pct(rem, 95), "max": rem[-1] if rem else None,
                         "over_10s": sum(1 for x in rem if x > 10)},
    "research_post_latency_s": {"max": max((r["latency"] for r in requests if r["kind"] == "research"), default=None)},
    "research": {"n": len(task_ids), "final_status": {s: sum(1 for v in fin if v["status"] == s) for s in sorted({str(v["status"]) for v in fin})},
                 "waited_s": waited, "created_to_finished_s": {"p50": pct(sorted(dur), 50), "max": round(max(dur), 1) if dur else None}},
    "distinct_threads": len(threads), "threads_with_several_markers": sum(1 for v in threads.values() if len(v) > 1),
    "crosstalk_problems": problems[:30], "crosstalk_problem_count": len(problems),
    "errors": [(r["code"], r["error"]) for r in requests if r["code"] != 200][:10],
}
json.dump({"summary": summary, "requests": requests}, open(out, "w"), indent=1)
print(json.dumps(summary, indent=1))
