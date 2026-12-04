#!/usr/bin/env python3
"""Project PRESENCE performance baseline: load, first entity commit, input latency, frame pacing, idle cost.

    PYTHONPATH=src python scripts/ui/presence_perf.py [--out PATH] [--repeats 3] [--only VIEW[,VIEW]]
                                                       [--viewports 390x844,...] [--idle-seconds 60] [--scratch DIR]

Measures three views in Chromium (Playwright's bundled full Chromium in new headless mode, as tests/e2e/conftest.py
launches it; NSF_CHROMIUM overrides) at 390x844, 820x1180 and 1440x900, each in a fresh browser context:

  console-landing   the owner console's landing page (Presence since package 3B), loaded with its token;
  console-research  the console's Research view with a finished report open (reached in-app from the landing, so its
                    load figures are those of the console document; `open_report_ms` is the in-app step);
  pocket-home       Pocket's home, paired. The load is measured on a returning visit (the second load of the context;
                    `service_worker_controlled` says whether a service worker served it); a reload forgets a pairing kept in tab memory (POC-07), so
                    the phone pairs after the measured load (`pair_ms`) and everything from step 3 on is paired.

Everything runs in this process on 127.0.0.1 with free ports: the console with its embedded research worker offline
(FixtureWeb hosts + CorpusProvider, the e2e helpers of tests/e2e/test_console_research.py) and the Pocket bridge of
tests/e2e/test_pocket_research_e2e.py. Before anything is imported, XDG_CONFIG_HOME, XDG_DATA_HOME, XDG_STATE_HOME,
XDG_RUNTIME_DIR, NSF_SEARCH_KEY_DIR and NSF_MEMORY_DIR point into a scratch folder, so the owner's real folders are
never read or written; the stack's command runners are replaced by ones that refuse, so no container is contacted.

Per run (view x viewport x repeat), in this order:
  1. navigation timing of the page load (TTFB, first contentful paint, DOMContentLoaded, load, resources and bytes);
  2. time from navigation start until the entity's first scene commit (`__nsfPresence.stats().transitions >= 1`) and
     until the first visible, enabled control inside the viewport exists (polled every 4 ms by an init script that
     stops itself once both are seen);
  3. 10 s of the entity's frame intervals and renderer scripting per frame (`__nsfPresence.frames()`), p50 and p95,
     and the number of concurrent requestAnimationFrame chains (an init script counts the rAF callbacks run in each
     frame; its own and Playwright's are not counted);
  4. 60 s of idle with the pointer parked in a corner: CDP Performance.getMetrics before and after (TaskDuration,
     ScriptDuration, JSHeapUsedSize after a forced GC, Nodes, JSEventListeners), the requests started and the bytes
     received in that minute (CDP Network), the entity's frames, and the rAF chains;
  5. input latency: 10 key presses in the view's text field (#askObjective in the console Research view, #objective
     on Pocket's home; the console landing has no text field in view), each from the keydown's timestamp to the
     first task after the next frame's rAF callbacks (requestAnimationFrame + MessageChannel).
The 1-minute load average is recorded beside every run. Repeats run in repeat-major order, so noise from the shared
machine is spread over all views rather than landing on one.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "docs" / "presence-project" / "baseline" / "perf.json"
VIEWS = ("console-landing", "console-research", "pocket-home")
VIEWPORTS = ((390, 844), (820, 1180), (1440, 900))
WINDOW_S = 10


def isolate(scratch: Path):
    """Point every per-user folder the product reads at `scratch`, before any neuroscifi module is imported."""
    for name in ("config", "data", "state", "runtime", "search-keys", "memory-models"):
        (scratch / name).mkdir(parents=True, exist_ok=True)
    (scratch / "runtime").chmod(0o700)
    os.environ.update(XDG_CONFIG_HOME=str(scratch / "config"), XDG_DATA_HOME=str(scratch / "data"),
                      XDG_STATE_HOME=str(scratch / "state"), XDG_RUNTIME_DIR=str(scratch / "runtime"),
                      NSF_SEARCH_KEY_DIR=str(scratch / "search-keys"), NSF_MEMORY_DIR=str(scratch / "memory-models"))
    os.environ.pop("NSF_POCKET_CONTROL_DIR", None)


def refuse_the_stack():
    """As tests/conftest.py no_real_stack does: a measurement that reaches docker or a deploy script fails loudly."""
    from neuroscifi.resources import idle
    from neuroscifi.stack import services

    def refuse(*a, **k):
        raise RuntimeError(f"presence_perf reached a real command runner: {a[:1]}")
    services._run = refuse
    idle._run = refuse


# ---- in-page instrumentation (init scripts run in the main world before the page's own scripts) ---------------------
PROBE_JS = r"""(() => {
  const raf = window.requestAnimationFrame.bind(window);
  window.__perfRawRaf = raf;
  const R = window.__perfRaf = { frames: 0, max: 0, hist: {}, lastTs: -1, cur: 0 };
  R.reset = () => { R.frames = 0; R.max = 0; R.hist = {}; R.lastTs = -1; R.cur = 0; };
  R.read = () => { const hist = { ...R.hist }; if (R.cur) hist[R.cur] = (hist[R.cur] || 0) + 1;
    return { framesWithCallbacks: R.frames, maxPerFrame: R.max, histogram: hist }; };
  window.requestAnimationFrame = function (cb) {
    return raf((ts) => {
      if (ts !== R.lastTs) { if (R.lastTs >= 0 && R.cur) R.hist[R.cur] = (R.hist[R.cur] || 0) + 1;
        R.lastTs = ts; R.cur = 0; R.frames++; }
      R.cur++; if (R.cur > R.max) R.max = R.cur;
      return cb(ts);
    });
  };
  const M = window.__perfMilestones = { commit: null, focusable: null, focusTarget: null };
  const SEL = 'a[href],button:not([disabled]),input:not([disabled]):not([type=hidden]),select:not([disabled]),' +
              'textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';
  const poll = setInterval(() => {
    const now = performance.now();
    if (M.commit === null) { try { if (window.__nsfPresence && window.__nsfPresence.stats().transitions >= 1) M.commit = now; } catch (e) {} }
    if (M.focusable === null && document.body) {
      for (const el of document.querySelectorAll(SEL)) {
        if (el.closest('[inert],[hidden]') || !el.checkVisibility({ visibilityProperty: true })) continue;
        const r = el.getBoundingClientRect();
        if (!r.width || !r.height || r.bottom <= 0 || r.right <= 0 || r.top >= innerHeight || r.left >= innerWidth) continue;
        M.focusable = now; M.focusTarget = el.id ? '#' + el.id : el.tagName.toLowerCase(); break;
      }
    }
    if ((M.commit !== null && M.focusable !== null) || now > 60000) clearInterval(poll);
  }, 4);
})();"""

NAV_JS = """() => {
  const n = performance.getEntriesByType('navigation')[0];
  const fcp = performance.getEntriesByType('paint').find((p) => p.name === 'first-contentful-paint');
  const res = performance.getEntriesByType('resource');
  return { ttfb_ms: n.responseStart - n.startTime, fcp_ms: fcp ? fcp.startTime : null,
           dcl_ms: n.domContentLoadedEventEnd - n.startTime, load_ms: n.loadEventEnd - n.startTime,
           load_resources: res.length, load_transfer_bytes: res.reduce((a, r) => a + (r.transferSize || 0), n.transferSize || 0),
           service_worker_controlled: !!(navigator.serviceWorker && navigator.serviceWorker.controller) };
}"""

IN_VIEW_JS = """() => [...document.querySelectorAll('.nsf-presence svg.pc-svg')].some((e) => { const r = e.getBoundingClientRect();
  return r.width > 0 && r.height > 0 && r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth; })"""

KEYS_JS = """(sel) => {
  const raf = window.__perfRawRaf, out = window.__perfKeys = [];
  document.querySelector(sel).addEventListener('keydown', (e) => {
    const t0 = e.timeStamp;
    raf(() => { const tr = performance.now(); const ch = new MessageChannel();
      ch.port1.onmessage = () => out.push({ raf_ms: tr - t0, next_frame_ms: performance.now() - t0 });
      ch.port2.postMessage(0); });
  }, { capture: true });
}"""


def pct(values, q):
    if not values:
        return None
    v = sorted(values)
    return round(v[min(len(v) - 1, int(round(q / 100 * (len(v) - 1))))], 3)


def r3(x):
    return None if x is None else round(x, 3)


# ---- servers ------------------------------------------------------------------------------------------------------
class Servers:
    def __init__(self, folder: Path):
        import test_console_research as tcr
        import test_pocket_research_e2e as tpr
        self.tcr, self.tpr = tcr, tpr
        (folder / "console").mkdir()
        (folder / "pocket").mkdir()
        self.console = tcr.Research(folder / "console")
        self.pocket = tpr.Spark(folder / "pocket", delay=0.0)

    def close(self):
        self.console.close()
        self.pocket.close()


def seed_report(browser, servers):
    """One finished research report in the console (fact verification, fixture web), and its proposed knowledge item
    accepted so the entity is not left waiting on the owner's answer."""
    from playwright.sync_api import expect
    tcr = servers.tcr
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    page.goto(servers.console.url)
    tcr.go(page, "research", "Research")
    tcr.enable_web(page)
    tcr.ask(page, tcr.QUESTION, "fact_verification")
    tcr.finish(page)
    tcr.go(page, "questions", "Questions")
    buttons = page.locator("#questions").get_by_role("button", name=re.compile("^Accept"))
    for _ in range(buttons.count()):
        buttons.first.click()
        expect(page.locator("#questionStatus")).to_contain_text("resolved")
        expect(page.locator("html[data-inflight='0']")).to_have_count(1)
    ctx.close()


# ---- one measurement ----------------------------------------------------------------------------------------------
def open_view(page, view, servers, width, height):
    """Load `view`; return (navigation timing, milestones, extra) once the view is shown."""
    from playwright.sync_api import expect
    from conftest import pair
    extra = {}
    if view == "pocket-home":
        page.goto(servers.pocket.url)        # the first visit installs the service worker
        page.wait_for_load_state("load")
        page.reload()                         # the measured load: a returning phone, before it pairs again
    else:
        page.goto(servers.console.url)
        expect(page.locator("html[data-view='presence'][data-inflight='0']")).to_have_count(1)
    page.wait_for_load_state("load")
    nav = page.evaluate(NAV_JS)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        ms = page.evaluate("() => ({ ...window.__perfMilestones })")
        if ms["commit"] is not None and ms["focusable"] is not None:
            break
        page.wait_for_timeout(100)
    if view == "pocket-home":
        # A reload forgets a pairing kept in tab memory (POC-07), so the paired home is reached in-app, after the load.
        servers.pocket.bridge.invite("test-only")
        t0 = time.monotonic()
        pair(page)
        import nav as menu
        menu.go(page, "presence")            # pairing is on Your Spark; the paired home is Presence (package 3C)
        expect(page.locator("#researchform")).to_be_visible()
        extra["pair_ms"] = round((time.monotonic() - t0) * 1000, 1)
    if view == "console-research":
        tcr = servers.tcr
        t0 = time.monotonic()
        tcr.go(page, "research", "Research")
        row = page.locator("#taskList tbody tr", has_text="Zephyr")
        row.get_by_role("button", name=re.compile("^Open research task")).click()
        expect(page.locator("#report .question")).to_have_text(tcr.QUESTION)
        expect(page.locator("html[data-inflight='0']")).to_have_count(1)
        extra["open_report_ms"] = round((time.monotonic() - t0) * 1000, 1)
    return nav, ms, extra


def metrics(cdp, gc):
    if gc:
        cdp.send("HeapProfiler.collectGarbage")
    return {m["name"]: m["value"] for m in cdp.send("Performance.getMetrics")["metrics"]}


def measure(browser, servers, view, width, height, idle_s):
    ctx = browser.new_context(viewport={"width": width, "height": height})
    ctx.add_init_script(PROBE_JS)
    page = ctx.new_page()
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)[:200]))
    page.on("dialog", lambda d: d.accept())
    cdp = ctx.new_cdp_session(page)
    cdp.send("Performance.enable")
    cdp.send("Network.enable")
    net = {"on": False, "requests": 0, "bytes": 0, "paths": {}}

    def sent(e):
        if net["on"]:
            net["requests"] += 1
            path = "/" + e["request"]["url"].split("/", 3)[-1].split("?", 1)[0] if "://" in e["request"]["url"] else "?"
            path = re.sub(r"[0-9a-f]{12,}|\d{3,}", "<id>", path)
            net["paths"][path] = net["paths"].get(path, 0) + 1

    def finished(e):
        if net["on"]:
            net["bytes"] += e.get("encodedDataLength", 0)
    cdp.on("Network.requestWillBeSent", sent)
    cdp.on("Network.loadingFinished", finished)
    try:
        nav, ms, extra = open_view(page, view, servers, width, height)
        page.mouse.move(2, height - 2)
        page.wait_for_timeout(2000)
        # 10 s of frames
        s0 = page.evaluate("window.__nsfPresence.stats()")
        page.evaluate("window.__perfRaf.reset()")
        page.wait_for_timeout(WINDOW_S * 1000)
        s1 = page.evaluate("window.__nsfPresence.stats()")
        in_view = page.evaluate(IN_VIEW_JS)
        raf10 = page.evaluate("window.__perfRaf.read()")
        n = s1["frames"] - s0["frames"]
        fr = page.evaluate("window.__nsfPresence.frames()")
        keep = min(n, len(fr["intervals"]))
        intervals = fr["intervals"][-keep:] if keep > 0 else []
        script = fr["scriptMs"][-min(n, len(fr["scriptMs"])):] if n > 0 else []
        # 60 s idle
        before = metrics(cdp, gc=True)
        page.evaluate("window.__perfRaf.reset()")
        net["on"] = True
        i0 = page.evaluate("window.__nsfPresence.stats()")
        page.wait_for_timeout(idle_s * 1000)
        i1 = page.evaluate("window.__nsfPresence.stats()")
        net["on"] = False
        raf60 = page.evaluate("window.__perfRaf.read()")
        after_raw = metrics(cdp, gc=False)
        after = metrics(cdp, gc=True)
        animations = page.evaluate("document.getAnimations().filter((a) => a.playState === 'running').length")
        # input latency
        field = {"console-research": "#askObjective", "pocket-home": "#objective"}.get(view)
        keys = None
        if field:
            page.locator(field).focus()
            page.evaluate(KEYS_JS, field)
            for _ in range(10):
                page.keyboard.press("a")
                page.wait_for_timeout(250)
            page.wait_for_timeout(300)
            got = page.evaluate("window.__perfKeys")
            page.locator(field).fill("")
            keys = {"field": field, "presses": len(got),
                    "next_frame_ms_p50": pct([k["next_frame_ms"] for k in got], 50),
                    "next_frame_ms_max": r3(max((k["next_frame_ms"] for k in got), default=None)),
                    "raf_ms_p50": pct([k["raf_ms"] for k in got], 50)}
    finally:
        ctx.close()
    d = lambda k: after_raw[k] - before[k]  # noqa: E731
    return {
        "load": {k: (r3(v) if isinstance(v, float) else v) for k, v in nav.items()},
        "entity_first_commit_ms": r3(ms["commit"]), "first_focusable_ms": r3(ms["focusable"]),
        "first_focusable_target": ms["focusTarget"], **extra,
        "frames_10s": {"frames": n, "interval_ms_p50": pct(intervals, 50), "interval_ms_p95": pct(intervals, 95),
                       "script_ms_p50": pct(script, 50), "script_ms_p95": pct(script, 95),
                       "raf_chains_max": raf10["maxPerFrame"], "raf_histogram": raf10["histogram"],
                       "entity": {k: s1.get(k) for k in ("concept", "tier", "activity", "running", "settled")},
                       "entity_in_viewport": in_view},
        "idle": {"seconds": idle_s,
                 "task_s": r3(d("TaskDuration")), "cpu_pct_of_one_core": r3(100 * d("TaskDuration") / idle_s),
                 "script_s": r3(d("ScriptDuration")), "layout_s": r3(d("LayoutDuration")),
                 "recalc_style_s": r3(d("RecalcStyleDuration")),
                 "heap_before_kb": round(before["JSHeapUsedSize"] / 1024, 1),
                 "heap_after_kb": round(after["JSHeapUsedSize"] / 1024, 1),
                 "nodes_before": before["Nodes"], "nodes_after": after["Nodes"],
                 "listeners_before": before["JSEventListeners"], "listeners_after": after["JSEventListeners"],
                 "requests": net["requests"], "bytes_received": net["bytes"], "request_paths": net["paths"],
                 "entity_frames": i1["frames"] - i0["frames"], "entity_ambient_frames": i1["ambientFrames"] - i0["ambientFrames"],
                 "raf_chains_max": raf60["maxPerFrame"], "raf_histogram": raf60["histogram"],
                 "running_animations_after": animations},
        "input_latency": keys,
        "page_errors": problems,
    }


# ---- summary ------------------------------------------------------------------------------------------------------
SUMMARY = {   # metric name -> path into one run
    "ttfb_ms": ("load", "ttfb_ms"), "fcp_ms": ("load", "fcp_ms"), "dcl_ms": ("load", "dcl_ms"),
    "load_ms": ("load", "load_ms"), "load_resources": ("load", "load_resources"),
    "load_transfer_bytes": ("load", "load_transfer_bytes"),
    "entity_first_commit_ms": ("entity_first_commit_ms",), "first_focusable_ms": ("first_focusable_ms",),
    "open_report_ms": ("open_report_ms",), "pair_ms": ("pair_ms",),
    "input_next_frame_ms_p50": ("input_latency", "next_frame_ms_p50"),
    "frames_10s": ("frames_10s", "frames"), "frame_interval_ms_p50": ("frames_10s", "interval_ms_p50"),
    "frame_interval_ms_p95": ("frames_10s", "interval_ms_p95"), "frame_script_ms_p50": ("frames_10s", "script_ms_p50"),
    "frame_script_ms_p95": ("frames_10s", "script_ms_p95"), "raf_chains_max_10s": ("frames_10s", "raf_chains_max"),
    "idle_task_s": ("idle", "task_s"), "idle_cpu_pct": ("idle", "cpu_pct_of_one_core"),
    "idle_heap_before_kb": ("idle", "heap_before_kb"), "idle_heap_after_kb": ("idle", "heap_after_kb"),
    "idle_requests": ("idle", "requests"), "idle_bytes_received": ("idle", "bytes_received"),
    "idle_entity_frames": ("idle", "entity_frames"), "idle_raf_chains_max": ("idle", "raf_chains_max"),
}


def dig(run, path):
    for key in path:
        if not isinstance(run, dict) or key not in run:
            return None
        run = run[key]
    return run


def summarise(runs):
    out = {}
    for view, by_vp in runs.items():
        for vp, reps in by_vp.items():
            row = {}
            for name, path in SUMMARY.items():
                vals = [dig(r["result"], path) for r in reps if "result" in r]
                vals = [v for v in vals if v is not None]
                if not vals:
                    continue
                lo, hi, med = min(vals), max(vals), statistics.median(vals)
                row[name] = {"median": r3(med), "min": r3(lo), "max": r3(hi), "values": vals,
                             "range_pct_of_median": r3(100 * (hi - lo) / med) if med else None}
            out.setdefault(view, {})[vp] = row
    return out


def versions(browser):
    def run(argv):
        try:
            return subprocess.run(argv, capture_output=True, text=True, timeout=20).stdout.strip()
        except OSError:
            return None
    from importlib.metadata import version
    return {"commit": run(["git", "-C", str(ROOT), "rev-parse", "HEAD"]), "python": platform.python_version(),
            "node": run(["node", "--version"]), "playwright": version("playwright"), "chromium": browser.version,
            "machine": f"{platform.machine()} {platform.system()} {platform.release()}", "cpus": os.cpu_count()}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--only", default=",".join(VIEWS), help="comma-separated views: " + ", ".join(VIEWS))
    ap.add_argument("--viewports", default=",".join(f"{w}x{h}" for w, h in VIEWPORTS))
    ap.add_argument("--idle-seconds", type=int, default=60)
    ap.add_argument("--scratch", type=Path, default=None, help="folder for the scratch instances (default: a temp dir)")
    args = ap.parse_args()
    views = [v for v in args.only.split(",") if v]
    bad = set(views) - set(VIEWS)
    if bad:
        ap.error(f"unknown view(s): {sorted(bad)}")
    viewports = [tuple(int(x) for x in vp.split("x")) for vp in args.viewports.split(",")]

    scratch = Path(tempfile.mkdtemp(prefix="nsf-perf-", dir=args.scratch))
    isolate(scratch)
    sys.path[:0] = [str(ROOT / "tests" / "e2e"), str(ROOT / "src")]
    refuse_the_stack()
    from playwright.sync_api import expect, sync_playwright
    from conftest import FAKE_MEDIA, launch_chromium
    expect.set_options(timeout=60_000)

    servers = Servers(scratch)
    result = {"measured_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "views": views,
              "viewports": [f"{w}x{h}" for w, h in viewports], "repeats": args.repeats, "idle_seconds": args.idle_seconds,
              "frame_window_seconds": WINDOW_S, "repeat_log": [], "runs": {}}
    try:
        with sync_playwright() as pw:
            browser = launch_chromium(pw.chromium, FAKE_MEDIA)
            result["versions"] = versions(browser)
            if "console-research" in views:
                seed_report(browser, servers)
            for rep in range(1, args.repeats + 1):
                result["repeat_log"].append({"repeat": rep, "started": time.strftime("%H:%M:%S"),
                                             "loadavg_1_5_15": [round(x, 2) for x in os.getloadavg()]})
                for view in views:
                    for w, h in viewports:
                        vp = f"{w}x{h}"
                        load = [round(x, 2) for x in os.getloadavg()]
                        t0 = time.monotonic()
                        entry = {"repeat": rep, "loadavg_1_5_15_before": load}
                        try:
                            entry["result"] = measure(browser, servers, view, w, h, args.idle_seconds)
                        except Exception as e:  # noqa: BLE001 -- a failed run is recorded, never dropped
                            entry["error"] = f"{type(e).__name__}: {str(e).splitlines()[0][:300]}"
                        entry["wall_s"] = round(time.monotonic() - t0, 1)
                        result["runs"].setdefault(view, {}).setdefault(vp, []).append(entry)
                        print(f"repeat {rep} {view} {vp}: {entry.get('error') or 'ok'} ({entry['wall_s']} s, load {load[0]})",
                              flush=True)
            browser.close()
    finally:
        servers.close()
    result["summary"] = summarise(result["runs"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1) + "\n")
    print(f"wrote {args.out}")
    import shutil
    shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    main()
