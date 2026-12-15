"""Response time, processor use and a long run of the entity in a real browser with the real clock, for one or two
versions of the browser modules (docs/presence/MORPHOGENESIS_REVIEW.md). The page is morph_capture's.

    python scripts/ui/morph_live.py --web before=DIR --web after=DIR [--soak MINUTES] [--chromium PATH]
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import random
import threading
import time
from pathlib import Path

import numpy as np
from morph_capture import Files, act, research

# From an event to the first picture drawn after it (for a body that always moves that only says the loop runs), and to
# the first one whose outline or eye has left the course it was on by 1 unit (three pixels at 272 px): the outline's
# reach in twelve directions and the eye's centre, against three times the fastest it moved before the event.
REPLY = """async ([kind, k]) => {
  const svg = window.H.presence.svg, eye = svg.querySelector('path[data-slot=eyeL]'), body = svg.querySelector('path[data-slot=body]');
  const at = () => { const b = eye.getBBox(), n = body.getAttribute('d').match(/-?[0-9.]+/g).map(Number), out = [b.x + b.width / 2, b.y + b.height / 2];
    for (let k = 0; k < 12; k++) { const c = Math.cos(k * Math.PI / 6), s = Math.sin(k * Math.PI / 6); let m = -1e9; for (let i = 0; i + 1 < n.length; i += 2) m = Math.max(m, n[i] * c + n[i + 1] * s); out.push(m); } return out; };
  const frame = () => new Promise(requestAnimationFrame);
  let p = at(), slope = 0, last = p; for (let i = 0; i < 12; i++) { await frame(); last = at(); slope = Math.max(slope, Math.max(...last.map((v, j) => Math.abs(v - p[j])))); p = last; }
  const r = svg.getBoundingClientRect(), old = body.getAttribute('d'), t0 = performance.now(); let first = null, seen = null;
  if (kind === 'pointer') dispatchEvent(new PointerEvent('pointermove', { clientX: r.x + (k % 2 ? -0.2 : 1.2) * r.width, clientY: r.y + r.height * (k % 3) / 2, bubbles: true }));
  else if (kind === 'voice') window.H.voice({ speaking: true, mic_capturing: false, level: k % 2 ? 0.9 : 0.1 });
  else if (kind === 'key') { const f = document.getElementById('probe') ?? document.body.appendChild(Object.assign(document.createElement('input'), { id: 'probe', type: 'text' })); f.dispatchEvent(new Event('input', { bubbles: true })); }
  else window.H.set({ acts: [{ activity: k % 2 ? 'searching' : 'executing', task_id: 't' + k, label: 'question ' + k }], intensity: 0.9 });
  while (performance.now() - t0 < 900 && (first === null || seen === null)) { await frame(); const now = performance.now() - t0;
    if (first === null && body.getAttribute('d') !== old) first = now;
    if (seen === null && Math.max(...at().map((v, j) => Math.abs(v - last[j]))) > 1 + 3 * slope * Math.min(now, 100) / 16.7) seen = now; }
  while (performance.now() - t0 < 900) await frame();      // the same time for every trial: a quick reaction must not spoil the next one's start
  return [first, seen]; }"""


def cpu(browser):
    info = browser.new_browser_cdp_session().send("SystemInfo.getProcessInfo")["processInfo"]
    return {kind: sum(p["cpuTime"] for p in info if p["type"] == kind) for kind in ("renderer", "GPU", "browser")}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--web", action="append", required=True, metavar="NAME=DIR")
    ap.add_argument("--soak", type=float, default=0)
    ap.add_argument("--chromium", default=None)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()      # on a machine with two kinds of cores, run it under `taskset` on one kind
    from playwright.sync_api import sync_playwright
    result = {}
    with sync_playwright() as p:
        for item in args.web:
            version, _, folder = item.partition("=")
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Files, directory=str(Path(folder).resolve())))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = p.chromium.launch(executable_path=args.chromium) if args.chromium else p.chromium.launch()
            page = browser.new_context(viewport={"width": 420, "height": 420}).new_page()
            errors = []
            page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.wait_for_function("window.H?.ready")
            out = result.setdefault(version, {})
            if not args.soak:
                for kind in ("pointer", "voice", "key", "state"):
                    page.evaluate("window.H.set({})")
                    page.wait_for_timeout(1500)
                    got = []
                    for k in range(40):
                        got.append(page.evaluate(REPLY, [kind, k]))
                        page.wait_for_timeout(250)
                    first, seen = ([g[i] for g in got if g[i] is not None] for i in (0, 1))
                    q = lambda a, pc: round(float(np.percentile(a, pc)), 1) if a else None   # noqa: E731
                    out[kind] = {"first_picture_ms": [q(first, 50), q(first, 95)], "visible_ms": [q(seen, 50), q(seen, 95)],
                                 "visible_in_0.9s": f"{len(seen)}/40"}
                    if kind == "voice":      # louder and quieter are two questions: a loud body ripples on its own
                        for way, part in (("louder", got[1::2]), ("quieter", got[0::2])):
                            s = [g[1] for g in part if g[1] is not None]
                            out[kind][way] = {"visible_ms": [q(s, 50), q(s, 95)], "visible_in_0.9s": f"{len(s)}/20"}
                    page.evaluate("window.H.voice({ speaking: false, level: 0 })")
                for name, script in (("rest", [(0, "set", {})]), ("research", research())):
                    page.evaluate("window.H.set({})")
                    page.wait_for_timeout(6000)
                    a, start = cpu(browser), time.monotonic()
                    for at, call, arg in script:
                        page.wait_for_timeout(max(0, (at - (time.monotonic() - start)) * 1000))
                        page.evaluate("([c, a]) => window.H[c](a)", [call, arg])
                    page.wait_for_timeout(max(0, (30 - (time.monotonic() - start)) * 1000))
                    took, b = time.monotonic() - start, cpu(browser)
                    out[f"cpu_{name}"] = {k: f"{100 * (b[k] - a[k]) / took:.1f} %" for k in a}
            else:
                cdp, r, rows, end = page.context.new_cdp_session(page), random.Random(5), [], time.monotonic() + 60 * args.soak
                kinds, mark = ["searching", "reading", "reasoning", "executing", "comparing", "learning", "responding"], 0
                while True:
                    if time.monotonic() >= mark:
                        cdp.send("HeapProfiler.collectGarbage")
                        dom, heap = cdp.send("Memory.getDOMCounters"), cdp.send("Runtime.getHeapUsage")["usedSize"]
                        s, f = page.evaluate("[window.__nsfPresence.living?.() ?? {}, window.__nsfPresence.stats()]")
                        iv = np.array(page.evaluate("window.__nsfPresence.frames().intervals"))
                        rows.append({"min": round(len(rows) * args.soak / 10, 1), "heap_kb": heap // 1024, "nodes": dom["nodes"], "listeners": dom["jsEventListeners"],
                                     "loops": f.get("maxConcurrentLoops"), "p95_ms": round(float(np.percentile(iv, 95)), 1) if len(iv) else None,
                                     "failures": s.get("failures"), "detail": s.get("detail")})
                        print(version, json.dumps(rows[-1]), flush=True)
                        mark = time.monotonic() + 6 * args.soak
                        if time.monotonic() >= end:
                            break
                    acts = [act(r.choice(kinds), f"s{r.randrange(500)}", f"question {r.randrange(10**6)}", r.choice(["foreground", "background"])) for _ in range(r.randrange(4))]
                    page.evaluate("(a) => window.H.set(a)", {"acts": acts, "intensity": r.random(), "condition": r.choice([["healthy"], ["awaiting_permission"], ["error"]]),
                                                            "evidence": {"breadth": r.random(), "conflict": r.random(), "support": r.random()}})
                    page.wait_for_timeout(r.choice([50, 200, 1000, 4000]))
                out["soak"] = rows
            out["errors"] = errors
            print(version, json.dumps({k: v for k, v in out.items() if k != "soak"}), flush=True)
            browser.close()
            server.shutdown()
    args.out.write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
