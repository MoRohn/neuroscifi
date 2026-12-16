"""Latency of the console API and page load for one running individual (empty vs huge). Kind S (stand-in model).
usage: measure.py CPORT DATADIR CONSOLE_PID OUT.json [N]"""
import json, sys, time, urllib.error, urllib.request

cport, datadir, cpid, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
N = int(sys.argv[5]) if len(sys.argv) > 5 else 20
URL = open(f"{datadir}/individual.console.url").read().strip()
TOKEN = URL.split("#token=")[1]


def rss():
    try:
        for line in open(f"/proc/{cpid}/status"):
            if line.startswith("VmRSS"):
                return int(line.split()[1]) // 1024
    except OSError:
        return None


def call(method, path, body=None, timeout=120):
    req = urllib.request.Request(f"http://127.0.0.1:{cport}{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    t = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            code, n = r.status, len(r.read())
            err = None
    except urllib.error.HTTPError as e:
        code, n, err = e.code, 0, e.read().decode(errors="replace")[:200]
    except Exception as e:  # noqa: BLE001
        code, n, err = -1, 0, repr(e)[:200]
    return code, time.monotonic() - t, n, err


def stats(xs):
    xs = sorted(xs)
    p = lambda q: round(xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))], 3)
    return {"n": len(xs), "p50": p(0.5), "p95": p(0.95), "max": round(xs[-1], 3)}


res = {"rss_mb_start": rss(), "endpoints": {}}
paths = [("GET", "/api/inventory?measure=1", None), ("GET", "/api/self", None), ("GET", "/api/web/tasks", None),
         ("GET", "/api/web/resume", None), ("GET", "/api/presence", None)]
for i, (m, p, b) in enumerate(paths + [("POST", "/api/web/tasks", "talk")]):
    lat, codes, size, errs = [], {}, 0, []
    for k in range(N):
        body = {"objective": f"I had a quiet morning with the garden and tea, note {k}."} if b == "talk" else None
        code, dt, n, err = call(m, p, body)
        lat.append(dt); codes[str(code)] = codes.get(str(code), 0) + 1; size = max(size, n)
        if err:
            errs.append(err)
    res["endpoints"][f"{m} {p}"] = {**stats(lat), "codes": codes, "max_bytes": size, "errors": errs[:3]}
    print(m, p, res["endpoints"][f"{m} {p}"], flush=True)
res["rss_mb_after_api"] = rss()

from playwright.sync_api import sync_playwright  # noqa: E402
loads = []
with sync_playwright() as pw:
    b = pw.chromium.launch(channel="chromium", headless=True)
    for k in range(5):
        ctx = b.new_context()
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:150]))
        t = time.monotonic()
        t_load = t_idle = t_ask = None
        try:
            pg.goto(URL, wait_until="load", timeout=60000)
            t_load = time.monotonic() - t
            pg.locator("#askObjective").wait_for(state="visible", timeout=60000)   # the ask box is usable
            t_ask = time.monotonic() - t
            pg.wait_for_load_state("networkidle", timeout=15000)   # the console polls: may never be idle
            t_idle = time.monotonic() - t
        except Exception as e:  # noqa: BLE001
            errs.append(repr(e)[:150])
        loads.append({"load_s": t_load and round(t_load, 3), "ask_visible_s": t_ask and round(t_ask, 3), "networkidle_s": t_idle and round(t_idle, 3), "errors": errs[:3]})
        ctx.close()
    b.close()
res["page_load"] = loads
res["page_load_stats"] = {k: (stats([x[k] for x in loads if x[k]]) if any(x[k] for x in loads) else None)
                          for k in ("load_s", "ask_visible_s", "networkidle_s")}
res["rss_mb_after_pages"] = rss()
json.dump(res, open(out, "w"), indent=1)
print(json.dumps({k: v for k, v in res.items() if k != "endpoints"}, indent=1))
