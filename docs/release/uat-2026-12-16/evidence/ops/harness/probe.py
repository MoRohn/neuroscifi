"""Ops lane follow-up probe (H, headless Chromium with SwiftShader on this host; stand-in services behind).
A: idle CPU of the browser with the console page vs with about:blank (90 s each), to attribute the idle renderer CPU
   (the entity ignores prefers-reduced-motion by owner decision, ADR-148, so that cannot switch it off).
B: a paired Pocket page alone in its own browser for N minutes: after a forced GC each minute, JS listeners, heap,
   DOM nodes, and the RSS of the browser's renderer processes (does the soak's listener/renderer growth persist?).
usage (inside `. env.sh NAME`): python -I probe.py POCKET_PORT MINUTES OUT.json"""
import json, os, re, sys, time, urllib.request
from playwright.sync_api import sync_playwright
PPORT, MIN, OUT = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
DATA = os.path.expanduser("~/.local/share/neuroscifi")
URL = open(f"{DATA}/individual.console.url").read().strip()
BASE, TOKEN = URL.split("/#token=")[0], URL.split("#token=")[1]
HZ = os.sysconf("SC_CLK_TCK")


def tree():
    par = {}
    for p in filter(str.isdigit, os.listdir("/proc")):
        try:
            par[int(p)] = int(open(f"/proc/{p}/stat").read().rsplit(")", 1)[1].split()[1])
        except Exception:
            pass
    return par


def mine():
    par, out = tree(), {}
    for p in par:
        q = p
        while q > 1:
            q = par.get(q, 0)
            if q == os.getpid():
                break
        if q != os.getpid():
            continue
        try:
            line = open(f"/proc/{p}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace")
        except Exception:
            continue
        if "chrom" in line:
            out[p] = "renderer" if "--type=renderer" in line else "gpu" if "--type=gpu" in line else "main" if "--type=" not in line else "other"
    return out


def cpu(p):
    try:
        f = open(f"/proc/{p}/stat").read().rsplit(")", 1)[1].split()
        return (int(f[11]) + int(f[12])) / HZ
    except Exception:
        return None


def rss(p):
    try:
        return next(int(l.split()[1]) for l in open(f"/proc/{p}/status") if l.startswith("VmRSS:"))
    except Exception:
        return None


def cpu_window(sec):
    ps = mine(); a = {p: cpu(p) for p in ps}; t = time.time(); time.sleep(sec); dt = time.time() - t
    row = {}
    for p, n in ps.items():
        c = cpu(p)
        if c is not None and a[p] is not None:
            row[n] = round(row.get(n, 0) + (c - a[p]) / dt * 100, 2)
    return row


res = {"note": "kind H, headless Chromium (--use-angle=swiftshader-webgl: software GL, no GPU) on this host"}
with sync_playwright() as pw:
    for label, target in (("console", URL), ("about_blank", "about:blank")):
        b = pw.chromium.launch(channel="chromium")
        pg = b.new_context(viewport={"width": 1440, "height": 900}, ).new_page()
        pg.goto(target); time.sleep(20)
        res[f"cpu_{label}"] = cpu_window(90)
        print(label, res[f"cpu_{label}"], flush=True)
        b.close()
    b = pw.chromium.launch(channel="chromium", args=["--enable-precise-memory-info"])
    ctx = b.new_context(ignore_https_errors=True)
    req = urllib.request.Request(BASE + "/api/phones/invite", data=b"{}", method="POST",
                                 headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    inv = json.loads(urllib.request.urlopen(req, timeout=30).read())
    pk = ctx.new_page(); pk.on("dialog", lambda d: d.accept())
    pk.goto(re.sub(r"^https://[^/]+", f"https://127.0.0.1:{PPORT}", inv["pair_url"]))
    time.sleep(3)
    if pk.locator("#code").is_visible():
        pk.locator("#code").fill(inv["code"])
    if pk.locator("#pairform button").is_visible():
        pk.locator("#pairform button").click()
    time.sleep(3)
    res["paired"] = pk.locator("#linkstate").inner_text(timeout=5000)
    cdp = ctx.new_cdp_session(pk); cdp.send("Performance.enable"); cdp.send("HeapProfiler.enable")
    rows = []
    for i in range(MIN + 1):
        cdp.send("HeapProfiler.collectGarbage")
        m = {x["name"]: x["value"] for x in cdp.send("Performance.getMetrics")["metrics"]}
        ps = mine()
        row = {"min": i, "listeners": m.get("JSEventListeners"), "heap": m.get("JSHeapUsedSize"), "nodes": m.get("Nodes"),
               "renderer_rss_kb": sorted((rss(p) or 0) for p, n in ps.items() if n == "renderer")}
        rows.append(row); print(row, flush=True)
        if i < MIN:
            time.sleep(60)
    res["pocket"] = rows
    b.close()
json.dump(res, open(OUT, "w"), indent=1)
