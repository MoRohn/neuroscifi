"""UAT ops lane soak driver (evidence kind H for process measures, S for the stand-in model behind it).

usage: soak.py UATI SECONDS OUT_DIR
Mixed load against a running `nsf start` (console API), one headless Chromium page on the console and one paired
Pocket page kept open the whole time; every 30 s a sample of each product process (RSS, PSS, fds, threads), the
data folder's file sizes and both pages' JS heap."""
import json
import os
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.request

UATI, SECONDS, OUT = sys.argv[1], float(sys.argv[2]), sys.argv[3]
os.makedirs(OUT, exist_ok=True)
DATA = f"{UATI}/home/.local/share/neuroscifi"
URL = open(f"{DATA}/individual.console.url").read().strip()
BASE, TOKEN = URL.split("/#token=")[0], URL.split("#token=")[1]
STOP = threading.Event()
T0 = time.time()
lat = open(f"{OUT}/latency.jsonl", "a", buffering=1)
smp = open(f"{OUT}/samples.jsonl", "a", buffering=1)
REMARKS = ["I had a nice walk today", "the coffee was too strong this morning", "I'm thinking about painting the fence",
           "my sister visits next week", "that was a long meeting", "I like quiet evenings", "thanks, that helps",
           "I finished the book I was reading", "it rained all afternoon", "good morning"]
QUESTIONS = ["What is the stand-in value reported by the fixture pages?", "When was the fixture page published?",
             "Which colour is the sky over the test field?", "What does source site2 say about the value?",
             "How many fixture pages mention the value?"]


def api(method, path, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={
        "Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out, code = json.loads(r.read() or b"null"), r.status
    except urllib.error.HTTPError as e:
        out, code = {"error": e.read()[:300].decode(errors="replace")}, e.code
    except Exception as e:      # noqa: BLE001
        out, code = {"error": f"{type(e).__name__}: {e}"[:300]}, -1
    lat.write(json.dumps({"t": round(t - T0, 1), "m": method, "p": re.sub(r"[0-9a-f-]{36}", "<id>", path),
                          "code": code, "ms": round((time.time() - t) * 1000, 1),
                          "kind": out.get("kind") if isinstance(out, dict) else None}) + "\n")
    return code, out


def load():
    rnd = random.Random(7)
    tasks = []
    while not STOP.is_set():
        r = rnd.random()
        if r < 0.40:
            api("POST", "/api/web/tasks", {"objective": rnd.choice(REMARKS) + f" ({rnd.randint(1, 10**6)})"})
        elif r < 0.58:
            code, out = api("POST", "/api/web/tasks", {"objective": rnd.choice(QUESTIONS)})
            if isinstance(out, dict) and out.get("id"):
                tasks.append(out["id"])
        elif r < 0.66:
            code, out = api("POST", "/api/web/tasks", {"objective": rnd.choice(QUESTIONS), "route": "research"})
            if isinstance(out, dict) and out.get("id"):
                time.sleep(rnd.uniform(0.2, 2.0))
                api("POST", f"/api/web/tasks/{out['id']}/cancel", {})
        else:
            for path in ("/api/inventory?measure=1", "/api/self", "/api/web/tasks", "/api/presence",
                         "/api/web/resume", "/api/talk", "/api/web/knowledge"):
                api("GET", path)
            if tasks:
                api("GET", f"/api/web/tasks/{rnd.choice(tasks[-20:])}")
        STOP.wait(rnd.uniform(5, 15))


def procs():
    """pid -> name for the product processes of this individual (children of nsf start, ticks) and the browsers."""
    out, parent = {}, {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            parent[int(pid)] = int(open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[1])
        except (OSError, IndexError, ValueError):
            pass

    def mine(pid):
        while pid > 1:
            pid = parent.get(pid, 0)
            if pid == os.getpid():
                return True
        return False
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            cmd = open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")
            env = open(f"/proc/{pid}/environ", "rb").read() if cmd and b"chrom" not in cmd[0] else b""
        except OSError:
            continue
        line = b" ".join(cmd).decode(errors="replace")
        if "neuroscifi.cli" in line and (UATI in line or f"HOME={UATI}/home".encode() in env):
            for key in ("web work", "console", "pocket serve", "web tick", "sleep tick", "resources tick", " start"):
                if key in line:
                    out[int(pid)] = key.strip()
                    break
        elif ("chrom" in line or "headless_shell" in line) and mine(int(pid)):
            out[int(pid)] = "browser:" + ("renderer" if "--type=renderer" in line else
                                          "gpu" if "--type=gpu" in line else "main" if "--type=" not in line else "other")
    return out


def measure(pid):
    m = {}
    try:
        for line in open(f"/proc/{pid}/status"):
            if line.startswith(("VmRSS:", "Threads:")):
                k, v = line.split(":")
                m[k] = int(v.split()[0])
        for line in open(f"/proc/{pid}/smaps_rollup"):
            if line.startswith("Pss:"):
                m["Pss"] = int(line.split()[1])
        m["fds"] = len(os.listdir(f"/proc/{pid}/fd"))
    except OSError:
        return None
    return m


def sizes():
    out = {}
    for root, _dirs, files in os.walk(f"{UATI}/home"):
        for f in files:
            p = os.path.join(root, f)
            try:
                out[p.replace(f"{UATI}/home/", "")] = os.path.getsize(p)
            except OSError:
                pass
    return {k: v for k, v in out.items() if v > 4096}


def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chromium", args=["--enable-precise-memory-info"], headless=True,
                               env={**os.environ, "UAT_TAG": "uat-soak"})
        ctx = b.new_context()
        console = ctx.new_page()
        errors = []
        console.on("pageerror", lambda e: errors.append(str(e)[:200]))
        console.goto(URL)
        cdp = ctx.new_cdp_session(console)
        cdp.send("Performance.enable")
        pocket, pcdp, paired = None, None, None
        try:
            code, inv = api("POST", "/api/phones/invite", {})
            pctx = b.new_context(ignore_https_errors=True)
            pocket = pctx.new_page()
            pocket.on("pageerror", lambda e: errors.append("pocket: " + str(e)[:200]))
            pocket.on("dialog", lambda d: d.accept())
            pocket.goto(inv["pair_url"].replace(re.match(r"https://[^/]+", inv["pair_url"]).group(0),
                                                "https://127.0.0.1:27310"))
            time.sleep(3)
            if pocket.locator("#code").is_visible():
                pocket.locator("#code").fill(inv["code"])
            btn = pocket.locator("#pairform button")
            if btn.is_visible():
                btn.click()
            time.sleep(3)
            paired = pocket.locator("#linkstate").inner_text(timeout=5000)
            pcdp = pctx.new_cdp_session(pocket)
            pcdp.send("Performance.enable")
        except Exception as e:      # noqa: BLE001
            paired = f"pairing failed: {type(e).__name__}: {e}"[:300]
        smp.write(json.dumps({"t": 0, "event": "pocket", "paired": paired}) + "\n")
        while not STOP.is_set():
            sample = {"t": round(time.time() - T0, 1), "procs": {}, "sizes": sizes(), "errors": len(errors)}
            for pid, name in procs().items():
                m = measure(pid)
                if m:
                    sample["procs"][f"{name}:{pid}"] = m
            for label, c in (("console", cdp), ("pocket", pcdp)):
                if c is None:
                    continue
                try:
                    metrics = {x["name"]: x["value"] for x in c.send("Performance.getMetrics")["metrics"]}
                    sample[f"heap_{label}"] = metrics.get("JSHeapUsedSize")
                    sample[f"nodes_{label}"] = metrics.get("Nodes")
                    sample[f"listeners_{label}"] = metrics.get("JSEventListeners")
                except Exception as e:      # noqa: BLE001
                    sample[f"heap_{label}"] = f"error {e}"[:100]
            smp.write(json.dumps(sample) + "\n")
            if time.time() - T0 > SECONDS:
                STOP.set()
                break
            time.sleep(30)
        smp.write(json.dumps({"t": round(time.time() - T0, 1), "event": "end", "page_errors": errors[:50]}) + "\n")
        b.close()


threading.Thread(target=load, daemon=True).start()
try:
    browser()
finally:
    STOP.set()
