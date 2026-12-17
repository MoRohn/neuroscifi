"""Pictures of the entity as it shows what it is talking about and doing (docs/presence/EXPRESSIVE_FORM.md §Evidence), in a
real browser through the production controller and renderer.

    PYTHONPATH=src python scripts/ui/expressive_capture.py --out DIR [--web DIR] [--replies FILE] [--ask] [--only a,b]
                                                           [--themes light,dark] [--size 272] [--each] [--strip] [--perf SECONDS [--beside]]

Every scene is a made-up exchange or a kind of work on a virtual clock. What the local models say of it (readings, relations,
drawings) is recorded in --replies (default scripts/ui/expressive_replies.json); with --ask a missing reply is asked of
the models of this computer (meaning_pipe.py), otherwise it counts as no reply. Writes DIR/<theme>.png, a sheet of all
scenes, with --each one picture a scene, with --strip a row of moments a scene, and DIR/scenes.json, what was shown.
With --perf the clock is the real one: talk and work follow each other without a pause and DIR/perf.json holds frame intervals,
script time, page elements and memory; with --beside the local model answers made-up questions all the while."""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

from morph_capture import Files, act

ROOT = Path(__file__).resolve().parents[2]
TALK = [{"activity": "responding", "priority": "communication"}]


def said(text, reply=None, then=None, at=0.0):
    """A question, its reply after 2.2 s and, if given, what is said next and answered."""
    out = [(at, "set", {"acts": [{"activity": "listening", "priority": "communication"}]}), (at, "hear", {"type": "said", "turn": 1, "text": text, "final": True})]
    if reply:
        out += [(at + 2.2, "set", {"acts": TALK}), (at + 2.2, "hear", {"type": "reply", "turn": 1, "text": reply, "from": 0, "voice": False})]
    if then:
        out += [(at + 12, "hear", {"type": "said", "turn": 2, "text": then[0], "final": True}), (at + 14.2, "hear", {"type": "reply", "turn": 2, "text": then[1], "from": 0, "voice": False})]
    return out


def work(activity, question, at=5.0, step=None, evidence=None, then=None):
    """A question that became a task, and the kind of work it has come to."""
    acts = [act(activity, "t1", question)]
    if step:
        acts[0]["step"] = {"index": step[0], "of": step[1]}
    out = [(0, "set", {"acts": [act("interpreting", "t1", question)]}), (0, "hear", {"type": "said", "turn": 1, "text": question, "final": True}),
           (at, "set", {"acts": acts, "intensity": 0.6, **({"evidence": evidence} if evidence else {})})]
    return out + (then or [])


# name -> (script, the moment of the picture in s, its caption)
SCENES = {
    "listening": (said("How does a lighthouse find a lost ship?"), 4.5, "a question arrives"),
    "explaining": (said("Why do volcanoes erupt?", "A volcano is a mountain with a chimney. Pressure builds under the volcano until it opens."), 9, "holding up an idea"),
    "relation": (said("What does a tree need?", "The tree needs the soil. Without the soil the tree falls."), 10, "one resting on another"),
    "tension": (said("Is the sun good for an ice castle?", "The sun fights the castle. What the sun warms, the castle loses."), 10.5, "two against each other"),
    "together": (said("What do bees and flowers do for each other?", "The bee feeds the flower and the flower feeds the bee. They belong together."), 10.5, "two joined"),
    "becoming": (said("How does a butterfly begin?", "The caterpillar becomes a butterfly. First the caterpillar sleeps, then it wakes as a butterfly."), 10.5, "one leading to another"),
    "inside": (said("Where does the seed live?", "The seed sits inside the apple. The apple shelters the seed."), 10.5, "one inside another"),
    "correction": (said("What keeps a kite up?", "The kite rules the wind.", ("No, the other way round: the wind rules the kite.", "Right: the wind carries the kite. The kite depends on the wind.")), 22, "after a correction"),
    "abstract": (said("What is trust?", "Trust grows slowly. Trust branches out from one kept promise to many."), 10, "an idea without an object"),
    "planning": (work("planning", "Plan a garden for a small balcony", step=(2, 4)), 11, "a way with its stages"),
    "searching": (work("searching", "Find the latest research on whales"), 11, "looking through what it finds"),
    "reading": (work("reading", "Read the new report on bridges"), 11, "reading"),
    "verifying": (work("verifying", "Check the clock in the tower"), 12, "looking closely"),
    "analyzing": (work("analyzing", "How is an umbrella built?"), 12, "looking into the parts"),
    "building": (work("generating", "Write a program for a robot"), 13, "putting it together"),
    "acting": (work("executing", "Send the letter to the printer"), 12, "working on it"),
    "learning": (work("consolidating", "What did we learn about coffee?"), 12, "bringing pieces together"),
    "found": (work("reasoning", "How old is the bridge?", then=[(9, "finish", "t1")]), 12.5, "a finished piece of work"),
    "idle": ([(0, "set", {})], 14, "nothing to show"),
}
PAGE = """<!doctype html><html data-theme="%s"><head><meta charset="utf-8"><link rel="stylesheet" href="/theme.css">
<style>body{margin:0;background:var(--pc-bg,Canvas)}.pc-toggle .pc-svg{width:%dpx!important;height:%dpx!important}.pc-panel{display:none!important}</style></head>
<body><div class="presence-stage"><div id="live"></div></div><script type="module" src="/__expressive.js"></script></body></html>"""
HARNESS = """
import { Presence } from '/presence.mjs';
const presence = new Presence(document.getElementById('live'), { channel: null }); presence.local.connection = 'ok';
if (presence.living.talk) presence.living.talk.ask = async (b) => JSON.parse(await window.__ask(JSON.stringify(b)));
const RANK = { user_critical: 5, communication: 4, foreground: 3, tool: 2, background: 1, idle: 0 }; let n = 0;
const cand = (o) => ({ activity: 'idle', concept: null, subsystem: 'web_cortex', priority: 'foreground', since: 1, task_id: null, label: null, detail: 'x', step: null, progress: null, secondary: [], confidence: 1, ...o, rank: RANK[o.priority ?? 'foreground'] });
window.H = { presence,
  set({ acts = [], intensity = 0.4, evidence = null, open = 0 }) { const list = acts.map(cand), primary = list[0] ?? cand({ activity: 'idle', priority: 'idle' });
    presence.server = { schema: 'nsf.presence.state/1', scope: 'owner', primary, activities: list, condition: ['healthy'], interaction: [], intensity: acts.length ? intensity : 0, voice: null, sources: {}, version: 'v' + (++n), seq: n, ts: 1, evidence, signals: { open_questions: open } }; presence.request(); },
  hear(e) { presence.living.hear(e); },
  finish(task) { this.set({ acts: [{ activity: 'responding', priority: 'communication', task_id: task, label: 'done', concept: 'achievement' }] }); presence.living.events([{ type: 'task.finished', task }]); } };
window.H.ready = true;
"""


class Pages(Files):
    page = ""

    def do_GET(self):
        body = {"/": ("text/html", self.page), "/__expressive.js": ("text/javascript", HARNESS)}.get(self.path)
        if body is None:
            return http.server.SimpleHTTPRequestHandler.do_GET(self)
        data = body[1].encode()
        self.send_response(200)
        self.send_header("Content-Type", body[0])
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Replies:
    """The models' replies: recorded, or asked for and recorded."""
    def __init__(self, path, ask):
        self.path, self.known, self.n, self.live = path, json.loads(path.read_text()) if path.exists() else {}, 0, None
        if ask:
            sys.path.insert(0, str(ROOT / "scripts/presence"))
            import meaning_pipe
            from semantic_fixtures import gateway
            self.live = lambda b: meaning_pipe.answer(b, self.n, gateway("chat"), gateway("embed"))

    def __call__(self, text):
        if text not in self.known:
            if self.live is None:
                return '{"status": "unavailable"}'
            self.n += 1
            self.known[text] = self.live(json.loads(text))
            self.path.write_text(json.dumps(self.known, indent=0, ensure_ascii=False, sort_keys=True) + "\n")
        return json.dumps(self.known[text])


def play(page, script, until, shots=()):
    """Run a script on the page's virtual clock; the pictures (PNG) at `shots`."""
    todo, out, t = sorted(script, key=lambda x: x[0]), [], 0.0
    shots = list(shots)
    while t < until - 1e-6:
        while todo and todo[0][0] <= t + 1e-6:
            _, call, arg = todo.pop(0)
            page.evaluate("([c, a]) => window.H[c](a)", [call, arg])
        page.clock.run_for(100)
        page.evaluate("new Promise((r) => { const c = new MessageChannel(); c.port1.onmessage = r; c.port2.postMessage(0); })")      # what was asked is answered before time goes on
        t += 0.1
        while shots and shots[0] <= t + 1e-6:
            shots.pop(0)
            out.append(page.locator(".pc-svg").first.screenshot())
    return out


def main():
    from playwright.sync_api import sync_playwright
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--web", default=ROOT / "src/neuroscifi/presence/web", type=Path)
    ap.add_argument("--replies", default=Path(__file__).with_name("expressive_replies.json"), type=Path)
    ap.add_argument("--ask", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--themes", default="light,dark")
    ap.add_argument("--size", type=int, default=272)
    ap.add_argument("--each", action="store_true")
    ap.add_argument("--strip", action="store_true")
    ap.add_argument("--perf", type=float, default=0)
    ap.add_argument("--beside", action="store_true")
    ap.add_argument("--chromium", default="/usr/bin/chromium")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    if a.perf:
        return perf(a)
    names, replies, shown = a.only.split(",") if a.only else list(SCENES), Replies(a.replies, a.ask), {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=a.chromium)
        for theme in a.themes.split(","):
            handler = type("H", (Pages,), {"page": PAGE % (theme, a.size, a.size)})
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(handler, directory=str(a.web)))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            cells = []
            for name in names:
                script, at, caption = SCENES[name]
                ctx = browser.new_context(device_scale_factor=2, viewport={"width": a.size + 40, "height": a.size + 40}, color_scheme=theme)
                page = ctx.new_page()
                errors = []
                page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                page.clock.install()
                page.expose_function("__ask", replies)
                page.goto(f"http://127.0.0.1:{server.server_address[1]}/")
                page.wait_for_function("window.H?.ready")
                moments = [round(at * (i + 1) / 6, 1) for i in range(6)] if a.strip else [at]
                pics = play(page, script, at, moments)
                if errors:
                    raise SystemExit(f"{name}: {errors}")
                shown[f"{name}/{theme}"] = page.evaluate("window.H.presence.living.stats().stage")
                cells.append((caption, pics))
                if a.each:
                    (a.out / f"{name}-{theme}.png").write_bytes(pics[-1])
                ctx.close()
            sheet(browser, a.out / f"{theme}.png", cells, theme, a.strip)
            server.shutdown()
        browser.close()
    (a.out / "scenes.json").write_text(json.dumps(shown, indent=1) + "\n")


def perf(a):
    from playwright.sync_api import sync_playwright
    busy, answered = threading.Event(), []
    if a.beside:
        sys.path.insert(0, str(ROOT / "scripts/presence"))
        from semantic_fixtures import gateway

        def talk(n):
            while not busy.is_set():
                r = gateway("chat").chat([{"role": "user", "content": f"Write four plain sentences about the number {n + len(answered)} and the sea."}], purpose="presence_expression", max_tokens=160, temperature=0.8, timeout=60)
                answered.append(len(r.text))
        for n in range(2):
            threading.Thread(target=talk, args=(n,), daemon=True).start()
    replies = Replies(a.replies, False)
    handler = type("H", (Pages,), {"page": PAGE % ("light", a.size, a.size)})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(handler, directory=str(a.web)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=a.chromium, args=["--enable-precise-memory-info", "--js-flags=--expose-gc"])
        page = browser.new_page(viewport={"width": a.size + 40, "height": a.size + 40})
        page.expose_function("__ask", replies)
        page.goto(f"http://127.0.0.1:{server.server_address[1]}/")
        page.wait_for_function("window.H?.ready")
        page.wait_for_timeout(1500)
        page.evaluate("""() => { window.T = { at: [], ms: [] }; const p = window.H.presence, f = p.living.frame.bind(p.living); p.living.frame = (dt) => { const t = performance.now(); const r = f(dt); window.T.ms.push(performance.now() - t); return r; };
          let last = performance.now(); const go = (now) => { window.T.at.push(now - last); last = now; requestAnimationFrame(go); }; requestAnimationFrame(go); gc(); window.T.heap = performance.memory.usedJSHeapSize; window.T.nodes = document.querySelectorAll('*').length; }""")
        names, t, i = ["relation", "searching", "tension", "planning", "becoming", "verifying", "inside", "acting"], 0.0, 0
        while t < a.perf:
            script = SCENES[names[i % len(names)]][0]
            i, start = i + 1, t
            for at, call, arg in sorted(script, key=lambda x: x[0]):
                page.wait_for_timeout(max(0, (start + at - t) * 1000))
                t = start + at
                page.evaluate("([c, a]) => window.H[c](a)", [call, {**arg, "turn": i * 10 + arg["turn"]} if call == "hear" else arg])
            page.wait_for_timeout(max(0, (start + 11 - t) * 1000))
            t = start + 11
        out = page.evaluate("""() => { gc(); const q = (a, p) => +a.slice().sort((x, y) => x - y)[Math.floor(p * (a.length - 1))].toFixed(2), T = window.T, l = window.H.presence.living;
          return { frames: T.at.length, fps: +(1000 * T.at.length / T.at.reduce((a, b) => a + b, 0)).toFixed(1), interval_ms: { p50: q(T.at, .5), p95: q(T.at, .95), p99: q(T.at, .99), most: q(T.at, 1) }, over_33_ms: T.at.filter((v) => v > 33.4).length,
            body_ms: { p50: q(T.ms, .5), p95: q(T.ms, .95), p99: q(T.ms, .99), most: q(T.ms, 1) }, heap_mb: [T.heap, performance.memory.usedJSHeapSize].map((v) => +(v / 1e6).toFixed(2)), elements: [T.nodes, document.querySelectorAll('*').length], detail: l.detail, failures: l.failures, stage: !!l.stage }; }""")
        browser.close()
    busy.set()
    server.shutdown()
    out |= {"seconds": a.perf, "beside": len(answered) if a.beside else None}
    (a.out / "perf.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out))


def sheet(browser, path, cells, theme, strip):
    import base64
    img = lambda p: f'<img src="data:image/png;base64,{base64.b64encode(p).decode()}">'  # noqa: E731
    page = browser.new_page(viewport={"width": 1120, "height": 400}, device_scale_factor=1)
    page.set_content(f"<style>body{{margin:8px;background:{'#fff' if theme == 'light' else '#111'};color:{'#444' if theme == 'light' else '#bbb'};font:13px sans-serif;display:grid;gap:6px;"
                     f"grid-template-columns:repeat({1 if strip else 6},1fr)}}img{{width:{'15%' if strip else '100%'}}}figure{{margin:0;text-align:center}}</style>"
                     + "".join(f"<figure>{''.join(map(img, pics))}<figcaption>{c}</figcaption></figure>" for c, pics in cells))
    page.screenshot(path=str(path), full_page=True)
    page.close()


if __name__ == "__main__":
    main()
