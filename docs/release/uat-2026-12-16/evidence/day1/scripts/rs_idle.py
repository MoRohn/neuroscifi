"""rs sub-lane, H3/I2: idle cost of the console entity, hidden tab, two console tabs (measurement only; nothing on the page is set by script).
Usage: rs_idle.py OUT.json MODE IDLE_S   MODE: sw (default headless full Chromium: SwiftShader/software GL) | gpu (--enable-gpu --use-angle=gl)
Phase idle: one console tab at rest, every 10 s: renderer + GPU process CPU (% of one core, from /proc utime+stime) and RSS,
CDP Performance.getMetrics TaskDuration/ScriptDuration deltas. Phase hidden: a second tab (about:blank) is brought to front over the console
(as a person opening a new tab); the console tab's CDP deltas and the processes are sampled 12 x 10 s; then the console is brought back.
Phase two (optional, TWO=1): two console tabs; a research question typed in tab 1; both tabs' entity words and answer region sampled every 0.5 s."""
import json, os, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT, MODE, IDLE = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
URL = Path("/tmp/claude-1000/uat/day1/h/ind.console.url").read_text().strip()
HZ = os.sysconf("SC_CLK_TCK")
res = {"mode": MODE, "idle": [], "hidden": [], "two": []}


def procs():
    """chrome processes under this python (renderer / gpu-process / browser), from /proc."""
    me, kids = os.getpid(), {}
    for p in Path("/proc").iterdir():
        if p.name.isdigit():
            try:
                st = (p / "stat").read_text(); ppid = int(st.rsplit(")", 1)[1].split()[1])
                kids.setdefault(ppid, []).append(int(p.name))
            except Exception:
                pass
    out, todo = {}, [me]
    while todo:
        pid = todo.pop()
        for c in kids.get(pid, []):
            todo.append(c)
            try:
                cmd = (Path(f"/proc/{c}/cmdline").read_bytes().replace(b"\0", b" ")).decode(errors="replace")
                if "chrom" not in cmd:
                    continue
                m = re.search(r"--type=([a-z-]+)", cmd)
                kind = m.group(1) if m else "browser"
                if kind == "utility" or kind == "zygote" or kind == "broker":
                    continue
                f = Path(f"/proc/{c}/stat").read_text().rsplit(")", 1)[1].split()
                rss = int([l for l in Path(f"/proc/{c}/status").read_text().splitlines() if l.startswith("VmRSS")][0].split()[1]) // 1024
                out[c] = {"kind": kind, "cpu": (int(f[11]) + int(f[12])) / HZ, "rss_mb": rss}
            except Exception:
                pass
    return out


def metrics(cdp):
    m = {x["name"]: x["value"] for x in cdp.send("Performance.getMetrics")["metrics"]}
    return {k: m.get(k) for k in ("Timestamp", "TaskDuration", "ScriptDuration", "LayoutDuration", "RecalcStyleCount", "JSHeapUsedSize")}


def sample(cdps, prev, tag):
    now, pr = time.time(), procs()
    row = {"t": round(now, 1), "tag": tag, "proc": {}, "tabs": []}
    if prev:
        dt = now - prev["_t"]
        for pid, v in pr.items():
            if pid in prev["_p"]:
                d = (v["cpu"] - prev["_p"][pid]["cpu"]) / dt * 100
                row["proc"][f"{v['kind']}:{pid}"] = {"cpu_pct": round(d, 1), "rss_mb": v["rss_mb"]}
        for i, c in enumerate(cdps):
            m, pm = metrics(c), prev["_m"][i]
            dts = m["Timestamp"] - pm["Timestamp"]
            row["tabs"].append({"task_pct": round((m["TaskDuration"] - pm["TaskDuration"]) / dts * 100, 1),
                                "script_pct": round((m["ScriptDuration"] - pm["ScriptDuration"]) / dts * 100, 2),
                                "recalc_per_s": round((m["RecalcStyleCount"] - pm["RecalcStyleCount"]) / dts, 1),
                                "heap_mb": round(m["JSHeapUsedSize"] / 1e6, 1)})
    row["_t"], row["_p"], row["_m"] = now, pr, [metrics(c) for c in cdps]
    return row


def clean(r):
    return {k: v for k, v in r.items() if not k.startswith("_")}


def label(pg):
    try:
        return pg.locator(".pc-vh").first.text_content(timeout=500).replace(". Show details", "")
    except Exception:
        return None


with sync_playwright() as p:
    args = ["--enable-gpu", "--use-angle=gl", "--ignore-gpu-blocklist"] if MODE == "gpu" else []
    b = p.chromium.launch(channel="chromium", args=args)
    ctx = b.new_context(viewport={"width": 1280, "height": 800}, color_scheme="dark")
    pg = ctx.new_page(); pg.goto(URL); pg.get_by_role("textbox", name=re.compile("Question|Ask")).wait_for(timeout=15000)
    sess = ctx.new_cdp_session(pg); sess.send("Performance.enable")
    try:
        bs = b.new_browser_cdp_session(); info = bs.send("SystemInfo.getInfo")
        g = info.get("gpu", {})
        res["gpu"] = {"devices": [{k: d.get(k) for k in ("vendorString", "deviceString", "driverVendor")} for d in g.get("devices", [])][:2],
                      "aux": {k: v for k, v in (g.get("auxAttributes") or {}).items() if k in ("glRenderer", "glVersion", "displayType", "glImplementationParts")},
                      "feature": {k: v for k, v in (g.get("featureStatus") or {}).items() if k in ("gpu_compositing", "webgl", "rasterization", "2d_canvas")}}
    except Exception as e:
        res["gpu"] = str(e)[:200]
    res["label_at_rest"] = label(pg)
    time.sleep(5)
    prev = sample([sess], None, "idle")
    end = time.time() + IDLE
    while time.time() < end:
        time.sleep(10); r = sample([sess], prev, "idle"); res["idle"].append(clean(r)); prev = r
        OUT.write_text(json.dumps(res, indent=0))
    pg.screenshot(path=str(OUT.with_suffix(".rest.png")))
    # hidden: a second tab over the console
    cover = ctx.new_page(); cover.goto("about:blank"); cover.bring_to_front(); time.sleep(3)
    res["vis_after_cover"] = [pg.evaluate("document.visibilityState"), cover.evaluate("document.visibilityState")]
    prev = sample([sess], None, "hidden")
    for _ in range(12):
        time.sleep(10); r = sample([sess], prev, "hidden"); res["hidden"].append(clean(r)); prev = r
    pg.bring_to_front(); time.sleep(3)
    res["vis_after_back"] = pg.evaluate("document.visibilityState")
    prev = sample([sess], None, "back")
    for _ in range(3):
        time.sleep(10); r = sample([sess], prev, "back"); res["hidden"].append(clean(r)); prev = r
    cover.close()
    OUT.write_text(json.dumps(res, indent=0))
    if os.environ.get("TWO") == "1":
        p2 = ctx.new_page(); p2.goto(URL); p2.get_by_role("textbox", name=re.compile("Question|Ask")).wait_for(timeout=15000)
        pg.bring_to_front()
        f = pg.get_by_role("textbox", name=re.compile("Question|Ask")); f.click(); pg.keyboard.type(os.environ.get("Q2", "How tall is the Eiffel Tower?"), delay=25); pg.keyboard.press("Enter")
        t0, shots = time.time(), 0
        while time.time() - t0 < 90:
            a, c = label(pg), label(p2)
            ta = pg.locator("main").inner_text(timeout=1000)[-300:]; tc = p2.locator("main").inner_text(timeout=1000)[-300:]
            if not res["two"] or res["two"][-1][1:] != [a, c, ta == tc]:
                res["two"].append([round(time.time() - t0, 1), a, c, ta == tc])
                if shots < 2 and a and re.search("Search|Read|Reason|Look", a):
                    pg.screenshot(path=str(OUT.with_suffix(f".two{shots}a.png"))); p2.screenshot(path=str(OUT.with_suffix(f".two{shots}b.png"))); shots += 1
            time.sleep(0.5)
        res["two_end"] = [pg.locator("main").inner_text()[-500:], p2.locator("main").inner_text()[-500:]]
        pg.screenshot(path=str(OUT.with_suffix(".twoEnda.png"))); p2.screenshot(path=str(OUT.with_suffix(".twoEndb.png")))
    OUT.write_text(json.dumps(res, indent=0))
    b.close()
