"""Record the entity through fixed scenarios and measure how it moves, for one or two versions of the browser modules
(docs/presence/MORPHOGENESIS.md §Evidence).

    python scripts/ui/morph_capture.py --out DIR --web before=/path/to/old/web --web after=src/neuroscifi/presence/web
                                       [--only idle,research] [--frames] [--perf [--slow 4]] [--replies FILE]

Both versions get the same page, the same synthetic states at the same moments and the same virtual clock (Playwright's
page.clock), so the two recordings differ only by the modules. Every picture is the figure's own SVG paths drawn on a
96 x 96 canvas. No console, no individual, no model and no network beyond a local file server. With --perf the clock is
the real one and the numbers are frame intervals and script time. Writes DIR/metrics.json, and with --frames a strip of
figures per scenario (DIR/<version>-<scenario>.html)."""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import threading
from pathlib import Path

import numpy as np

PAGE = """<!doctype html><html data-theme="light"><head><meta charset="utf-8"><link rel="stylesheet" href="/theme.css">
<style>body{margin:0;background:#fff}.pc-toggle .pc-svg{width:272px!important;height:272px!important}</style></head>
<body><div class="presence-stage"><div id="live"></div></div><script type="module" src="/__harness.js"></script></body></html>"""
HARNESS = """
import { Presence, expose } from '/presence.mjs';
const presence = new Presence(document.getElementById('live'), { channel: null });
presence.local.connection = 'ok'; expose(presence);
const RANK = { user_critical: 5, communication: 4, foreground: 3, tool: 2, background: 1, idle: 0 };
let n = 0;
const cand = (o) => ({ activity: 'idle', concept: null, subsystem: 'web_cortex', priority: 'foreground', since: 1, task_id: null, label: null,
  detail: 'x', step: null, progress: null, secondary: [], confidence: 1, ...o, rank: RANK[o.priority ?? 'foreground'] });
window.H = { presence,
  // the server's replies, recorded from real local models: question -> { reading, expression }
  shown: [],
  replies(all, deep) { const l = presence.living, show = l.show.bind(l); l.deliberate = deep; l.show = (e, source, id) => { window.H.shown.push(source); return show(e, source, id); };
    l.ask = async (task, moment, model) => { const r = all[l.label]; return (model ? r?.expression : r?.reading) ?? null; }; },
  set({ acts = [], intensity = 0.4, evidence = null, condition = ['healthy'], open = 0 }) {
    const list = acts.map(cand), primary = list[0] ?? cand({ activity: 'idle', priority: 'idle' });
    presence.server = { schema: 'nsf.presence.state/1', scope: 'owner', primary, activities: list, condition, interaction: [], intensity: acts.length ? intensity : 0,
      voice: null, sources: {}, version: 'v' + (++n), seq: n, ts: 1, evidence, signals: { open_questions: open } };
    presence.request(); },
  voice(d) { dispatchEvent(new CustomEvent('nsf:voice', { detail: d })); },
  ask(kind) { dispatchEvent(new CustomEvent('nsf:ask', { detail: { kind } })); } };
const cv = document.createElement('canvas'); cv.width = cv.height = 96; const g = cv.getContext('2d', { willReadFrequently: true });
const draw = (svg, body) => { g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, 96, 96); g.setTransform(96 / 112, 0, 0, 96 / 112, 6 * 96 / 112, 6 * 96 / 112); g.lineCap = g.lineJoin = 'round';
  for (const p of svg.querySelectorAll('path')) { const c = p.getAttribute('class'); if (c === 'pc-off' || !p.getAttribute('d')) continue; const path = new Path2D(p.getAttribute('d'));
    if (body) { if (p.dataset.slot === 'body') g.fill(path, 'evenodd'); continue; }
    g.globalAlpha = +(p.getAttribute('opacity') ?? 1); g.lineWidth = c.includes('fine') ? 2.8 : 4.4; g.stroke(path); if (c.includes('pc-fill')) g.fill(path); } g.globalAlpha = 1;
  const d = g.getImageData(0, 0, 96, 96).data; let s = ''; for (let i = 3; i < d.length; i += 4) s += String.fromCharCode(d[i]); return btoa(s); };
window.H.shot = () => { const svg = presence.svg; return [draw(svg, false), draw(svg, true)]; };
window.H.svg = () => presence.svg.outerHTML;
window.H.ready = true;
"""
Q1, Q2, Q3 = "How are the parts of the immune system connected?", "Is coffee good or bad for the heart?", "Why do the tides turn twice a day?"


def act(activity, task="t1", label=Q1, priority="foreground", step=None, concept=None):
    return {"activity": activity, "task_id": task, "label": label, "priority": priority, "concept": concept,
            "step": {"index": step, "of": 5} if step else None}


def research(task="t1", label=Q1, at=0.0, pace=6.0):
    out = [(at, "set", {"acts": [act("searching", task, label, step=1)], "intensity": 0.5})]
    out.append((at + pace, "set", {"acts": [act("reading", task, label, step=2)], "intensity": 0.5,
                                   "evidence": {"breadth": 0.4, "conflict": 0, "support": None}}))
    out.append((at + 2 * pace, "set", {"acts": [act("comparing", task, label, step=3)], "intensity": 0.6,
                                       "evidence": {"breadth": 0.7, "conflict": 0.4, "support": 0.5}}))
    out.append((at + 3 * pace, "set", {"acts": [act("reasoning", task, label, step=4)], "intensity": 0.7,
                                       "evidence": {"breadth": 0.7, "conflict": 0.2, "support": 0.7}}))
    out.append((at + 4 * pace, "set", {"acts": [act("responding", task, label, "communication", concept="achievement")],
                                       "intensity": 0.3}))
    out.append((at + 5 * pace, "set", {}))
    return out


# name -> (seconds, [(at, call, argument)]): the ten families of the directive
SCENARIOS = {
    "idle": (120, [(0, "set", {})]),
    "conversation": (30, [(0, "set", {}), (2, "ask", "typing"), (5, "ask", "sent"), (5.4, "set", {"acts": [act("interpreting")]}),
                          (7, "voice", {"speaking": True, "level": 0.5}), (9, "voice", {"speaking": True, "level": 0.2}),
                          (11, "voice", {"speaking": True, "level": 0.7}), (13, "voice", {"speaking": False, "interrupted": True, "mic_capturing": True, "level": 0.3}),
                          (18, "voice", {"speaking": True, "mic_capturing": False, "level": 0.4}), (24, "voice", {"speaking": False})]),
    "changing": (40, [(5 * i, "set", {"acts": [act("reading", f"t{i}", q)]}) for i, q in enumerate([Q1, Q2, Q3, "How do I fold a paper crane?", "What is dark matter?", Q2, Q1, Q3])]),
    "reasoning": (60, [(0, "set", {"acts": [act("reasoning")], "intensity": 0.7})]),
    "research": (36, research()),
    "uncertain": (30, [(0, "set", {"acts": [act("comparing")], "evidence": {"breadth": 0.6, "conflict": 0.5, "support": 0.3}}),
                       (10, "set", {"acts": [act("waiting", concept="asking", priority="user_critical")], "open": 1}),
                       (18, "set", {"acts": [act("verifying")], "evidence": {"breadth": 0.8, "conflict": 0, "support": 0.9}}),
                       (24, "set", {"acts": [act("responding", priority="communication", concept="achievement")]})]),
    "together": (30, [(0, "set", {"acts": [act("reasoning")], "intensity": 0.5}),
                      (10, "set", {"acts": [act("reasoning"), act("searching", "t2", Q2, "background")], "intensity": 0.6}),
                      (20, "set", {"acts": [act("responding", priority="communication"), act("reasoning"), act("executing", "t3", Q3, "tool")], "intensity": 0.8})]),
    "background": (30, [(0, "set", {}), (5, "set", {"acts": [act("executing", "b1", "tidy up", "background")], "intensity": 0.3}), (25, "set", {})]),
    "unseen": (40, [(8 * i, "set", {"acts": [act("analyzing", f"u{i}", q)]}) for i, q in enumerate(
        ["Why does sourdough remember its baker?", "Can a river own itself?", "What would a map of silence show?", "How does a lease differ from a loan?", "Do bees dream?"])]),
    "rapid": (20, [(0.25 * i, "set", {"acts": [act(a, f"r{i % 5}")], "intensity": (i % 10) / 10}) for i, a in
                   enumerate(["searching", "reading", "reasoning", "executing", "verifying", "learning", "comparing", "planning"] * 10)]),
}
REPEAT = [(Q1, f"rep{i}") for i in range(6)]      # the same question asked again, as a new task each time


class Files(http.server.SimpleHTTPRequestHandler):
    extensions_map = {".mjs": "text/javascript", ".js": "text/javascript", ".css": "text/css"}

    def do_GET(self):
        body = {"/": ("text/html", PAGE), "/__harness.js": ("text/javascript", HARNESS)}.get(self.path)
        if body is None:
            return super().do_GET()
        data = body[1].encode()
        self.send_response(200)
        self.send_header("Content-Type", body[0])
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


def decode(text):
    import base64
    return np.frombuffer(base64.b64decode(text), np.uint8).reshape(96, 96).astype(np.float32) / 255


def play(page, seconds, script, hz=10, frames=None, settle=3.0):
    """The figure's pictures at `hz` under the virtual clock: arrays [n, 96, 96] (all strokes, the filled body)."""
    def drive(call, arg):
        page.evaluate("([c, a]) => window.H[c](a)", [call, arg])
    drive("set", {})
    page.clock.run_for(int(settle * 1000))
    todo, a, b, step = sorted(script, key=lambda x: x[0]), [], [], 1 / hz
    for k in range(int(seconds * hz)):
        while todo and todo[0][0] <= k * step + 1e-6:
            drive(*todo.pop(0)[1:])
        page.clock.run_for(int(step * 1000))
        s = page.evaluate("window.H.shot()")
        a.append(decode(s[0]))
        b.append(decode(s[1]))
        if frames is not None and k % max(1, int(seconds * hz / 24)) == 0:
            frames.append((round((k + 1) * step, 1), page.evaluate("window.H.svg()")))
    return np.array(a), np.array(b)


def apart(x, y):
    """How different two pictures are, 0 (the same) to 1 (nothing in common): 1 - overlap / union of the ink."""
    both = np.minimum(x, y).sum((-1, -2))
    return 1 - both / np.maximum(np.maximum(x, y).sum((-1, -2)), 1e-6)


def pieces(body):
    from scipy.ndimage import label
    return [int(label(f > 0.5)[1]) for f in body]


def describe(ink, body, hz):
    step = apart(body[1:], body[:-1])
    n, flat = len(body), body[::2]
    m = len(flat)
    pair = np.array([apart(flat[i][None], flat) for i in range(m)])
    gap = np.abs(np.subtract.outer(np.arange(m), np.arange(m))) * 2 / hz
    far = pair[gap >= 5]
    return {"moves_per_s": round(float(step.mean() * hz), 4), "largest_step": round(float(step.max()), 4), "largest_at_s": round(float((step.argmax() + 1) / hz), 1),
            # how often a moment at least 5 s away shows (almost) the same body again
            "returns": round(float((far < 0.02).mean()), 4), "range": round(float(np.median(far)), 4) if far.size else None,
            "pieces": sorted(set(pieces(body))), "piece_changes": int(np.sum(np.diff(pieces(body)) != 0)), "pictures": n}


def ways(fresh, stored, times=3):
    """Each question asked `times` times as a new task, the same kind of work, composed from its wording, its meaning and
    by the model. How far apart are the bodies of one question, and of different questions? (Seven moments, 3 to 9 s.)"""
    out, replies = {}, {r["q"]: r for r in stored if r["reading"]["status"] == r["expression"]["status"] == "ok"}
    for way in ("wording", "meaning", "model"):
        shown = []
        for k, q in enumerate(replies):
            for i in range(times):
                page = fresh()
                page.evaluate("([all, deep]) => window.H.replies(all, deep)", [replies if way != "wording" else {}, way == "model"])
                _, body = play(page, 9, [(0, "set", {"acts": [act("analyzing", f"w{k}-{i}", q)]})], hz=1)
                got = page.evaluate("window.H.shown")     # (a short composition ends, and the meaning carries on)
                if way not in got:
                    raise RuntimeError(f"{q}: composed from {got}, not {way}")
                shown.append((k, body[2:]))
                page.context.close()
        same, other = [], []
        for a in range(len(shown)):
            for b in range(a + 1, len(shown)):
                (same if shown[a][0] == shown[b][0] else other).append(float(apart(shown[a][1], shown[b][1]).mean()))
        out[way] = {"same_question": round(float(np.mean(same)), 4), "other_question": round(float(np.mean(other)), 4),
                    "pairs": [len(same), len(other)]}
    return out


def perf(page, seconds, script):
    page.evaluate("window.H.set({})")
    page.wait_for_timeout(1500)
    page.evaluate("() => { const s = window.H.presence.player.stats; s.intervals.length = 0; s.scriptMs.length = 0; }")
    start = page.evaluate("performance.now()")
    for at, call, arg in sorted(script, key=lambda x: x[0]):
        wait = at * 1000 - (page.evaluate("performance.now()") - start)
        if wait > 0:
            page.wait_for_timeout(wait)
        page.evaluate("([c, a]) => window.H[c](a)", [call, arg])
    page.wait_for_timeout(max(0, seconds * 1000 - (page.evaluate("performance.now()") - start)))
    f = page.evaluate("window.__nsfPresence.frames()")
    iv, ms = np.array(f["intervals"]), np.array(f["scriptMs"])
    q = lambda a, p: round(float(np.percentile(a, p)), 2)   # noqa: E731
    return {"frames": len(iv), "interval_ms": {"p50": q(iv, 50), "p95": q(iv, 95), "max": q(iv, 100)},
            "script_ms": {"p50": q(ms, 50), "p95": q(ms, 95), "max": q(ms, 100)}, "over_34ms": round(float((iv > 34.5).mean()), 4)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--web", action="append", required=True, metavar="NAME=DIR")
    ap.add_argument("--only", default="")
    ap.add_argument("--frames", action="store_true")
    ap.add_argument("--perf", action="store_true")
    ap.add_argument("--slow", type=float, default=1, help="with --perf: processor slowed this many times, phone screen")
    ap.add_argument("--replies", type=Path, help="a list of {q, reading, expression} recorded from real models: compare "
                    "the three ways of composing (wording, meaning, model) instead of playing the scenarios")
    ap.add_argument("--chromium", default=None)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    names = [n for n in args.only.split(",") if n] or [*SCENARIOS, "repeated"]
    from playwright.sync_api import sync_playwright
    result = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=args.chromium) if args.chromium else p.chromium.launch()
        for item in args.web:
            version, _, folder = item.partition("=")
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Files, directory=str(Path(folder).resolve())))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            url, out = f"http://127.0.0.1:{server.server_port}/", result.setdefault(version, {})

            def fresh(virtual=True, url=url):
                view = {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 3} if args.slow > 1 else \
                    {"viewport": {"width": 420, "height": 420}}
                page = browser.new_context(**view).new_page()
                if args.slow > 1:
                    page.context.new_cdp_session(page).send("Emulation.setCPUThrottlingRate", {"rate": args.slow})
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                if virtual:
                    page.clock.install(time=1_800_000_000)
                page.goto(url)
                page.wait_for_function("window.H?.ready")
                if errors:
                    raise RuntimeError(errors[0])
                return page
            if args.replies:
                out["ways"] = ways(fresh, json.loads(args.replies.read_text()))
                print(version, json.dumps(out["ways"]))
                server.shutdown()
                continue
            for name in names:
                if name == "repeated":
                    if args.perf:
                        continue
                    page, mids = fresh(), []
                    for q, task in REPEAT:
                        ink, body = play(page, 8, [(0, "set", {"acts": [act("reasoning", task, q)], "intensity": 0.5})], hz=2)
                        mids.append(body[6:])
                    d = [float(apart(mids[i], mids[j]).mean()) for i in range(len(mids)) for j in range(i)]
                    out[name] = {"between_repeats_mean": round(float(np.mean(d)), 4), "between_repeats_min": round(min(d), 4)}
                    page.context.close()
                    continue
                seconds, script = SCENARIOS[name]
                page = fresh(virtual=not args.perf)
                if args.perf:
                    out[name] = perf(page, min(seconds, 20), script)
                else:
                    frames = [] if args.frames else None
                    ink, body = play(page, seconds, script, frames=frames)
                    out[name] = describe(ink, body, 10)
                    if frames:
                        strip = "".join(f"<figure>{svg}<figcaption>{t} s</figcaption></figure>" for t, svg in frames)
                        (args.out / f"{version}-{name}.html").write_text(
                            f"<!doctype html><meta charset=utf-8><link rel=stylesheet href=theme.css><style>body{{margin:8px;font:12px sans-serif;background:#fff;width:1240px}}"
                            f"figure{{display:inline-block;margin:0 4px;text-align:center}}.pc-svg{{width:140px!important;height:140px!important}}</style><h3>{version}: {name}</h3>{strip}")
                        (args.out / "theme.css").write_text((Path(folder) / "theme.css").read_text())
                print(version, name, json.dumps(out[name]), flush=True)
                page.context.close()
            server.shutdown()
        browser.close()
    path = args.out / ("perf.json" if args.perf else "metrics.json")
    path.write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
