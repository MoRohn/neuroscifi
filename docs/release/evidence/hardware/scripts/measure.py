"""Hardware measurements of the v1 release candidate on this machine (owner decision D-V8, lane m1).

Read-only use of the running services (model, voice, memory, search): nothing is stopped, restarted or reconfigured;
every individual is a throwaway one under the scratch folder; the owner's individual and settings are not opened.
The model and voice keys are named by path (the owner's key files) and read by the product, never copied or printed.

    python measure.py SCRATCH OUT SECTION...      sections: prepare ttft check checkpoint servers voice memory

Each section writes OUT/<section>.json. Model calls are counted by the product's own token ledger rows of the
scratch individuals and by the server's request counters (/metrics, read before and after)."""
import json
import os
from pathlib import Path
import shutil
import socket
import statistics
import subprocess
import sys
import time
import urllib.request

WORKTREE = Path(__file__).resolve().parents[5]
PY = sys.executable
MODEL_URL, MODEL = "http://127.0.0.1:8811/v1", "qwen3-30b-a3b-instruct-2507-fp8"
MODEL_KEY = "/home/rohn/.config/neuroscifi/inference/api_key"     # the owner's key file, named by path only
VOICE_KEY = "/home/rohn/.config/neuroscifi/voice/api_key"         # the same, for the speech engines
NSF = [PY, "-c", "import sys; from neuroscifi.cli import main; sys.exit(main(sys.argv[1:]))"]
QUESTIONS = ("What is the capital of France?", "Name one primary colour.", "How many days are in a week?",
             "What do bees make?", "Which planet is called the red planet?", "What is two plus three?",
             "Name a fruit that is yellow.", "What is frozen water called?", "Which animal says moo?",
             "What colour is a clear daytime sky?")


def nsf(*argv, env=None, check=True):
    began = time.monotonic()
    out = subprocess.run([*NSF, *argv], capture_output=True, text=True, env=env, cwd=WORKTREE)
    took = time.monotonic() - began
    if check and out.returncode not in (0, 3):
        raise RuntimeError(f"nsf {' '.join(argv[:2])} exited {out.returncode}: {out.stderr[-800:]}")
    return out, took


def summary(values):
    v = sorted(values)
    if not v:
        return None
    q = lambda p: v[min(len(v) - 1, round(p * (len(v) - 1)))]   # noqa: E731  nearest rank
    return {"n": len(v), "min": round(v[0], 4), "p50": round(statistics.median(v), 4), "p90": round(q(0.9), 4),
            "max": round(v[-1], 4), "mean": round(statistics.fmean(v), 4)}


def vllm_counters():
    text = urllib.request.urlopen("http://127.0.0.1:8811/metrics", timeout=5).read().decode()
    out = {}
    for line in text.splitlines():
        if line.startswith("vllm:request_success_total{"):
            reason = line.split('finished_reason="')[1].split('"')[0]
            out[reason] = float(line.rsplit(" ", 1)[1])
    return {"requests": sum(out.values()), "by_reason": out}


def ledger_calls(db_path):
    import sqlite3
    from neuroscifi.inference.ledger import ledger_path
    if not ledger_path(db_path).exists():
        return 0
    conn = sqlite3.connect(f"file:{ledger_path(db_path)}?mode=ro", uri=True)
    try:
        return conn.execute("SELECT count(*) FROM calls").fetchone()[0]
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def pss_kib(pid):
    """(rss, pss) in KiB of one process and its descendants."""
    pids, rss, pss = [pid], 0, 0
    try:
        out = subprocess.run(["ps", "-o", "pid=", "--ppid", str(pid)], capture_output=True, text=True).stdout
        pids += [int(p) for p in out.split()]
    except OSError:
        pass
    for p in pids:
        try:
            for line in Path(f"/proc/{p}/smaps_rollup").read_text().splitlines():
                if line.startswith("Rss:"):
                    rss += int(line.split()[1])
                elif line.startswith("Pss:"):
                    pss += int(line.split()[1])
        except OSError:
            pass
    return {"pids": pids, "rss_kib": rss, "pss_kib": pss}


# ---- sections ---------------------------------------------------------------------------------------------------

def prepare(S, out):
    """The throwaway individuals: one with the model configured (as the live run's), one without (core), and journey
    C's individual (stand-in model, fixture hosts, offline) for resume, the servers and checkpoints."""
    res = {}
    model_db, core_db = S / "model.sqlite", S / "core.sqlite"
    for db in (model_db, core_db):
        if not db.exists():
            nsf("init", "--db", str(db))
    nsf("llm", "config", "--db", str(model_db), "--url", MODEL_URL, "--model", MODEL, "--key-file", MODEL_KEY)
    root = S / "jc"
    if not (root / "individual.sqlite").exists():
        from neuroscifi.acceptance.journeys import harness, journey_c
        (S / "w").mkdir(exist_ok=True)
        began = time.monotonic()
        harness.create(root, time.time())            # as journey_c.run makes it when it is given no root
        run = journey_c.run(0, workdir=str(S / "w"), root=root)
        res["journey_c"] = {"seconds": round(time.monotonic() - began, 2),
                            "met": sum(c["met"] for c in run["checks"].values()), "checks": len(run["checks"])}
    res["sizes"] = {p.name: p.stat().st_size for p in (model_db, core_db, root / "individual.sqlite")}
    return res


def ttft(S, out):
    """Time to first answer token and total time of a short answer through the product's gateway (streaming), on a
    scratch individual whose model settings are those of the live run: one request at a time."""
    from neuroscifi.inference.gateway import Gateway
    from neuroscifi.instance import store
    db_path = S / "model.sqlite"
    before, ledger0 = vllm_counters(), ledger_calls(db_path)
    rows = []
    db = store.open_existing(db_path)
    try:
        g = Gateway.from_db(db, db_path, task_id=None)
        for q in QUESTIONS:
            began = time.monotonic()
            first = []
            r = g.chat([{"role": "system", "content": "Answer in one short sentence."}, {"role": "user", "content": q}],
                       purpose="m1_hardware_latency", max_tokens=40, temperature=0, stream=True,
                       on_delta=lambda *_a, **_k: first or first.append(time.monotonic()))
            wall = time.monotonic() - began
            rows.append({"question": q, "first_token_ms": r.first_token_ms, "latency_ms": r.latency_ms,
                         "wall_first_delta_ms": round((first[0] - began) * 1000, 1) if first else None,
                         "wall_ms": round(wall * 1000, 1), "prompt_tokens": r.prompt_tokens,
                         "completion_tokens": r.completion_tokens, "cached_tokens": r.cached_tokens,
                         "model": r.model, "finish": r.finish_reason, "text": r.text})
    finally:
        db.close()
    after, ledger1 = vllm_counters(), ledger_calls(db_path)
    return {"calls": rows, "first_token_ms": summary([r["first_token_ms"] for r in rows if r["first_token_ms"]]),
            "total_ms": summary([r["latency_ms"] for r in rows]),
            "model_calls": {"ledger_rows": (ledger1 or 0) - (ledger0 or 0),
                            "server_requests": after["requests"] - before["requests"]}}


def _setup_record(S, db, profile, stack):
    cfg = Path(os.environ["XDG_CONFIG_HOME"]) / "neuroscifi"
    cfg.mkdir(parents=True, exist_ok=True)
    path = cfg / "setup.json"
    path.write_text(json.dumps({"version": 2, "profile": profile, "stack": stack, "without": [], "db": str(db),
                                "services": []}))
    path.chmod(0o600)


def check(S, out):
    """`nsf check` wall time as a person runs it (a new process each time): the standard install with the model
    (once with its one short real question, three times with --no-ask), and a core install without a model (three
    times: the offline example task on a separate example individual)."""
    env = dict(os.environ, NSF_VOICE_KEY_FILE=VOICE_KEY)
    res = {"standard_ask": [], "standard_no_ask": [], "core_example": []}
    _setup_record(S, S / "model.sqlite", "full", ["search", "model", "memory", "voice"])
    before = vllm_counters()
    o, t = nsf("check", "--json", env=env, check=False)
    res["standard_ask"].append({"seconds": round(t, 3), "exit": o.returncode, "report": _jsonish(o.stdout)})
    res["model_calls_server"] = vllm_counters()["requests"] - before["requests"]
    for _ in range(3):
        o, t = nsf("check", "--json", "--no-ask", env=env, check=False)
        res["standard_no_ask"].append({"seconds": round(t, 3), "exit": o.returncode, "report": _jsonish(o.stdout)})
    _setup_record(S, S / "core.sqlite", "core", [])
    for _ in range(3):
        o, t = nsf("check", "--json", env=env, check=False)
        res["core_example"].append({"seconds": round(t, 3), "exit": o.returncode, "report": _jsonish(o.stdout)})
    for k in ("standard_ask", "standard_no_ask", "core_example"):
        res[k + "_seconds"] = summary([r["seconds"] for r in res[k]])
    res["cli_start_seconds"] = summary([nsf("--version")[1] for _ in range(5)])
    return res


def _jsonish(text):
    try:
        return json.loads(text)
    except ValueError:
        return text[-2000:]


def checkpoint(S, out):
    """`nsf checkpoint create` and `restore` on a copy of journey C's small individual, five times each."""
    src = S / "cp-src"
    if src.exists():
        shutil.rmtree(src)
    shutil.copytree(S / "jc", src)
    db, folder = src / "individual.sqlite", S / "cp-archives"
    shutil.rmtree(folder, ignore_errors=True)
    creates, restores = [], []
    for _ in range(5):
        o, t = nsf("checkpoint", "create", "--db", str(db), "--dir", str(folder))
        creates.append({"seconds": round(t, 3), "answer": _jsonish(o.stdout)})
    listing = _jsonish(nsf("checkpoint", "list", "--db", str(db), check=False)[0].stdout)
    ids = [c["answer"].get("id") or c["answer"].get("checkpoint_id") for c in creates
           if isinstance(c["answer"], dict)]
    for i, cid in enumerate(ids):
        dest = S / f"cp-restored-{i}.sqlite"
        if dest.exists():
            dest.unlink()
        o, t = nsf("checkpoint", "restore", "--db", str(db), str(cid), str(dest), check=False)
        restores.append({"seconds": round(t, 3), "exit": o.returncode, "answer": _jsonish(o.stdout),
                         "err": o.stderr[-400:] if o.returncode else None,
                         "restored_bytes": dest.stat().st_size if dest.exists() else None})
    return {"individual_bytes": db.stat().st_size, "archives": sorted(p.name for p in folder.rglob("*"))[:40],
            "archive_bytes": sum(p.stat().st_size for p in folder.rglob("*") if p.is_file()),
            "list": listing, "create": creates, "restore": restores,
            "create_seconds": summary([c["seconds"] for c in creates]),
            "restore_seconds": summary([r["seconds"] for r in restores if r["exit"] == 0])}


def _wait_file(path, limit=60):
    began = time.monotonic()
    while time.monotonic() - began < limit:
        if path.exists() and path.read_text().strip():
            return path.read_text().strip()
        time.sleep(0.01)
    raise RuntimeError(f"{path} not written in {limit} s")


def _wait_http(url, limit=60, ctx=None):
    began = time.monotonic()
    while time.monotonic() - began < limit:
        try:
            with urllib.request.urlopen(url, timeout=2, context=ctx) as r:
                return r.status
        except OSError:
            time.sleep(0.01)
    raise RuntimeError(f"{url} not answering in {limit} s")


PAGE_TIMING = """() => { const n = performance.getEntriesByType('navigation')[0];
  const fcp = performance.getEntriesByName('first-contentful-paint')[0];
  return {ttfb: n.responseStart, response_end: n.responseEnd, dom_content_loaded: n.domContentLoadedEventEnd,
          load: n.loadEventEnd, fcp: fcp ? fcp.startTime : null, transfer: n.transferSize}; }"""


def _page_loads(pw, url, ready, n=6):
    """n loads, each in a new browser context (empty cache, no service worker), the first in a just-launched browser:
    navigation timing, first contentful paint, and the wall time until `ready` is visible."""
    rows = []
    browser = pw.chromium.launch(channel="chromium")
    try:
        for i in range(n):
            ctx = browser.new_context(service_workers="block", viewport={"width": 1280, "height": 800})
            page = ctx.new_page()
            began = time.monotonic()
            page.goto(url, wait_until="load")
            page.locator(ready).first.wait_for(state="visible", timeout=30_000)
            visible = time.monotonic() - began
            page.wait_for_timeout(300)
            t = page.evaluate(PAGE_TIMING)
            rows.append({"load": i, "ready_visible_ms": round(visible * 1000, 1)} | {k: (round(v, 1) if isinstance(
                v, float) else v) for k, v in t.items()})
            ctx.close()
    finally:
        browser.close()
    return rows


def servers(S, out):
    """The console and Pocket as `nsf start` runs them (new processes) on a copy of journey C's individual: cold start
    of each process to its first answer, cold page loads in Chromium, resume latency of "Pick up where we stopped"
    through the console's own route, and the memory of the two processes."""
    from playwright.sync_api import sync_playwright
    root = S / "srv"
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree(S / "jc", root)
    db, pocket_db = root / "individual.sqlite", root / "mobile-private.sqlite"
    res = {}
    url_file = root / "console.url"
    began = time.monotonic()
    console = subprocess.Popen([*NSF, "console", "--db", str(db), "--port", "0", "--url-file", str(url_file)],
                               cwd=WORKTREE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    pport = free_port()
    pbegan = time.monotonic()
    pocket = subprocess.Popen([*NSF, "pocket", "serve", "--db", str(pocket_db), "--bind", "127.0.0.1", "--port",
                               str(pport), "--instance-db", str(db), "--invitation-file", str(root / "invite")],
                              cwd=WORKTREE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        url = _wait_file(url_file)
        base = url.split("#")[0]
        _wait_http(base)
        res["console_cold_start_s"] = round(time.monotonic() - began, 3)
        _wait_http(f"http://127.0.0.1:{pport}/")
        res["pocket_cold_start_s"] = round(time.monotonic() - pbegan, 3)
        res["note_cold_start"] = ("both processes were started together; each figure is from its own Popen to its "
                                  "first HTTP 200 on /")
        token = url.split("#token=")[1]
        import sqlite3
        count = lambda: sqlite3.connect(f"file:{db}?mode=ro", uri=True).execute(  # noqa: E731
            "SELECT count(*) FROM web_tasks").fetchone()[0]
        tasks_before, resumes = count(), []
        for _ in range(20):
            req = urllib.request.Request(base + "api/web/tasks", method="POST",
                                         data=json.dumps({"objective": "Pick up where we stopped"}).encode(),
                                         headers={"Authorization": f"Bearer {token}",
                                                  "Content-Type": "application/json"})
            t0 = time.monotonic()
            with urllib.request.urlopen(req, timeout=30) as r:
                body = json.loads(r.read())
            resumes.append({"ms": round((time.monotonic() - t0) * 1000, 2), "status": r.status,
                            "kind": body.get("kind"), "goal": (body.get("card") or {}).get("goal")})
        res["resume"] = {"calls": resumes, "ms": summary([r["ms"] for r in resumes]),
                         "kinds": sorted({r["kind"] for r in resumes}),
                         "tasks_added": count() - tasks_before}
        with sync_playwright() as pw:
            res["console_pages"] = _page_loads(pw, url, "#askObjective")
            res["pocket_pages"] = _page_loads(pw, f"http://127.0.0.1:{pport}/", ".nsf-presence")
        for name in ("console_pages", "pocket_pages"):
            rows = res[name]
            res[name + "_summary"] = {k: summary([r[k] for r in rows if r.get(k) is not None])
                                      for k in ("ready_visible_ms", "fcp", "dom_content_loaded", "load")}
        res["memory_after_loads"] = {"console": pss_kib(console.pid), "pocket": pss_kib(pocket.pid)}
    finally:
        for p in (console, pocket):
            p.terminate()
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
        res["stderr_tail"] = {"console": (console.stderr.read() or "")[-600:],
                              "pocket": (pocket.stderr.read() or "")[-600:]}
    return res


def voice(S, out):
    """`nsf voice health` three times on the scratch individual: engine health and one real TTS -> ASR round trip
    each (the speech engines' own latencies), read-only use of the running voice services."""
    env = dict(os.environ, NSF_VOICE_KEY_FILE=VOICE_KEY)
    runs = []
    for _ in range(3):
        o, t = nsf("voice", "health", "--db", str(S / "model.sqlite"), env=env, check=False)
        runs.append({"seconds": round(t, 3), "exit": o.returncode, "answer": _jsonish(o.stdout),
                     "err": o.stderr[-400:] if o.returncode else None})
    trips = [r["answer"].get("round_trip", {}) for r in runs if isinstance(r["answer"], dict)]
    return {"runs": runs, "tts_ms": summary([t["tts_ms"] for t in trips if "tts_ms" in t]),
            "asr_ms": summary([t["asr_ms"] for t in trips if "asr_ms" in t]),
            "voice_requests": {"tts": len(runs), "asr": len(runs)}}


def memory(S, out):
    """Memory in use: the machine (/proc/meminfo), the service containers (docker stats, read-only), and the product's
    own reading of memory and GPU pressure (`nsf resources status`, on the scratch individual)."""
    info = {k: int(v.split()[0]) for k, v in (line.split(":", 1) for line in
                                                Path("/proc/meminfo").read_text().splitlines())
            if k in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree", "Cached")}
    names = subprocess.run(["docker", "ps", "--filter", "name=neuroscifi-", "--format", "{{.Names}}"],
                           capture_output=True, text=True).stdout.split()      # the product's containers only
    stats = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{json .}}", *names], capture_output=True,
                           text=True).stdout
    o, t = nsf("resources", "status", "--db", str(S / "model.sqlite"), check=False)
    return {"meminfo_kib": info, "containers": [json.loads(line) for line in stats.splitlines() if line.strip()],
            "resources_status": _jsonish(o.stdout), "resources_status_seconds": round(t, 3)}


SECTIONS = {"prepare": prepare, "ttft": ttft, "check": check, "checkpoint": checkpoint, "servers": servers,
            "voice": voice, "memory": memory}

if __name__ == "__main__":
    scratch, out = Path(sys.argv[1]), Path(sys.argv[2])
    scratch.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[3:]:
        began = time.time()
        result = SECTIONS[name](scratch, out)
        result["_section"] = {"name": name, "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(began)),
                              "seconds": round(time.time() - began, 2)}
        (out / f"{name}.json").write_text(json.dumps(result, indent=1, default=str) + "\n")
        print(name, "done", round(time.time() - began, 1), "s", flush=True)
