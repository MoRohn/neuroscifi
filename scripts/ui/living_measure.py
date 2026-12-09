#!/usr/bin/env python3
"""The LIVING programme's measuring instrument: one re-runnable command that measures the web interface as it stands
and writes `measure.json`, pictures and short recordings into one folder, so that the same command run before and
after the programme's work gives an objective before/after comparison (docs/living/BASELINE.md says what each
number means and how it was measured).

    PYTHONPATH=src python scripts/ui/living_measure.py --out DIR [--label before|after|TEXT] [--only PART[,PART...]]
                                                       [--devices console,tablet,phone] [--keep-raw DIR]
    python scripts/ui/living_measure.py --compare A/measure.json B/measure.json

Parts (`--only` takes the names or the letters of the brief): a census (persistent interface elements per real
state, tests/e2e/census.py method 2), b vocabulary (what the entity draws for every real state of
tests/presence/fixtures/cognitive_states.json), c transitions (a fixed sequence of real state changes: arrival to
first changed frame, settle, peak point speed, animation phases restarted), d frames (frame pacing and cost at 1x and
4x CPU throttle, DOM, listeners, heap after 200 transitions, requests at rest), e layout (layout shift while an answer
arrives), f responsiveness (Enter in the ask box to the first visible change), g a11y (axe-core per state, the
entity's accessible name and live text, tab stops from the ask box to Cancel), h pictures (one picture per state and
device, light and dark, and a recording of each transition sequence of c, from the real interface).

Devices: the console at 1440x900, Pocket on a tablet at 820x1180 and on a phone at 390x844 (touch), light theme.

Everything runs in this process on 127.0.0.1 with free ports over a scratch folder, as the browser tests do: an owner
console with its embedded research worker, or a Pocket bridge with a paired page and a research worker, over an
offline public web (FixtureWeb `.example` hosts and a CorpusProvider). No service of the host is contacted and no real
individual or data folder is opened. The research runs through the real pipeline; the one seam is in this process:
`orchestrator._Run.stage` may hold a run at a stage until the script lets it go (Gates), so that each stage of a real
run can be looked at for as long as a measurement needs. Nothing of the product is changed; the page is observed
through Playwright, DevTools (CDP) and scripts added to the measuring browser only (a fetch observer, a
PerformanceObserver, a MutationObserver and a requestAnimationFrame sampler). Where a selector or hook this script
uses is gone (a later tree may have changed it), the number is recorded as absent with the reason, never failed.

Requires Playwright with Chromium (NSF_CHROMIUM, else Playwright's own Chromium), node_modules/axe-core for part g,
ImageMagick `magick` for the pictures and `ffmpeg` (libwebp_anim) for the recordings.
"""
from __future__ import annotations

import argparse
import base64
import http.server
import json
import math
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests" / "e2e")]

SCHEMA = "nsf.living.measure/1"
PARTS = ("census", "vocabulary", "transitions", "frames", "layout", "responsiveness", "a11y", "pictures")
LETTERS = dict(zip("abcdefgh", PARTS))
DEVICES = {"console": {"app": "console", "width": 1440, "height": 900, "touch": False},
           "tablet": {"app": "pocket", "width": 820, "height": 1180, "touch": True},
           "phone": {"app": "pocket", "width": 390, "height": 844, "touch": True}}
FIXTURES = ROOT / "tests" / "presence" / "fixtures" / "cognitive_states.json"
AXE = ROOT / "node_modules" / "axe-core" / "axe.min.js"
TOKEN = "living-measure-token-" + "m" * 30
HOST_NOTE = ("This host is a desktop-class machine, not a phone: frame times, script costs and the 4x CPU throttle "
             "describe this host's Chromium, not a real phone's browser.")
FAKE_MEDIA = ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
              "--autoplay-policy=no-user-gesture-required"]
STEADY_MEMORY = {"total_bytes": 128 * 2 ** 30, "available_bytes": 64 * 2 ** 30, "swap_total_bytes": 0,
                 "swap_free_bytes": 0, "psi": None}

# ---- what the script finds in the page: one place, each with what to do when it is gone ----------------------------
ENTITY = ".nsf-presence"                      # the entity's root element (census.py skips it too)
ENTITY_NAME = ".nsf-presence button"          # the entity's own control: its accessible name
ENTITY_LIVE = ".nsf-presence [aria-live]"     # the entity's live regions
ASK = ("#askObjective", "#objective", "textarea[placeholder^='Ask']")   # the shared ask box, console then Pocket
LANDING = "body > header, main > :not([hidden]), body > footer"           # census.py's `landing` (g, h only)

# ---- the offline public web and the two questions -------------------------------------------------------------------
QUESTION = "Was the Zephyr compiler version 4.2.0 released?"
FAILING = "What does the Quokka telescope firmware 7.1 change?"
PAGES = {
    ("news-one.example", "/zephyr"): ("Zephyr compiler 4.2 released", [
        "The Zephyr compiler version 4.2.0 was released on 3 November 2026 by the Zephyr project team.",
        "The release adds faster incremental builds for large embedded projects."]),
    ("tech-two.example", "/news/zephyr-42"): ("Zephyr 4.2 is out", [
        "The Zephyr compiler version 4.2.0 was released on 3 November 2026 after a long beta.",
        "Developers report that the compiler now supports more targets."]),
    ("blog-three.example", "/zephyr-review"): ("Hands on with the Zephyr compiler", [
        "We tested the Zephyr compiler version 4.2.0 released on 3 November 2026 on three boards.",
        "Build times dropped by 30 percent in our tests."]),
}
# Search results for the failing question whose pages no host serves: every read fails, so the run fails for real
MISSING = [("quokka-one.example", "/firmware-7-1", "Quokka telescope firmware 7.1 notes"),
           ("quokka-two.example", "/fw71", "Quokka telescope firmware 7.1 release")]
STAGES = ("discovering", "reading", "evaluating", "synthesizing")
# what the entity says for each held stage (aggregator._running); a later tree may say other words: then the script
# waits a fixed time instead
STAGE_ACTIVITIES = {"before:discovering": ("waiting",), "discovering": ("searching", "planning"),
                    "reading": ("reading",), "evaluating": ("verifying", "comparing"),
                    "synthesizing": ("generating", "reasoning", "consolidating")}
STATE_FOR_STAGE = {"before:discovering": "question_accepted", "discovering": "searching", "reading": "reading",
                   "evaluating": "verifying", "synthesizing": "writing"}
# EXPLORE_A section 2: which compositions draw the creature in the `body` slot and which draw an object there
CREATURE_BODIES = {"present", "thinking", "working", "exploring", "resting", "reading", "computing", "researching",
                   "asking", "error", "waiting", "recovering", "disconnected"}
OBJECT_BODIES = {"responding", "discovery", "ideation", "experiment", "exploration", "construction", "execution",
                 "listening", "growth", "achievement"}


def log(*a):
    print(*a, flush=True)


# ---- isolation: what the browser tests' conftest does for every test, done once for this process --------------------
def isolate(scratch: Path):
    """Scratch folders for everything the product may write outside the individual, the host's memory reading fixed,
    and no runner of host commands (tests/conftest.py's autouse guards, for this one process)."""
    for name, sub in (("XDG_RUNTIME_DIR", "run"), ("XDG_STATE_HOME", "state"), ("NSF_SEARCH_KEY_DIR", "keys"),
                      ("NSF_MEMORY_DIR", "memory")):
        (scratch / sub).mkdir(parents=True, exist_ok=True)
        os.environ[name] = str(scratch / sub)
    os.environ.pop("NSF_POCKET_CONTROL_DIR", None)
    from neuroscifi.localserver import NoLookupBind
    from neuroscifi.resources import idle, monitor
    from neuroscifi.stack import services
    http.server.HTTPServer.server_bind = NoLookupBind.server_bind
    monitor.memory = lambda *a, **k: dict(STEADY_MEMORY)
    monitor.clear_cache()

    def refuse(*a, **k):
        raise RuntimeError(f"the measuring script reached a host command runner: {a[:1]}")
    idle._run = refuse
    services._run = refuse


class Gates:
    """Holds a research run at a stage until released. `before:<stage>` holds before the stage is written (the task
    is claimed and still says queued), `<stage>` right after it is written (the entity shows that stage)."""

    def __init__(self):
        self.events = {}
        self.reached = {}
        self.original = None

    def install(self):
        from neuroscifi.webcortex import orchestrator
        if self.original is not None:
            return self
        self.original = orchestrator._Run.stage
        gates, original = self, self.original

        def stage(run, name):
            gates._wait("before:" + name)
            original(run, name)
            gates._wait(name)
        orchestrator._Run.stage = stage
        return self

    def _wait(self, key):
        self.reached.setdefault(key, threading.Event()).set()
        event = self.events.get(key)
        if event is not None:
            event.wait(120)

    def hold(self, *keys):
        for k in keys:
            self.events[k] = threading.Event()
            self.reached[k] = threading.Event()

    def release(self, *keys):
        for k in keys or list(self.events):
            if k in self.events:
                self.events.pop(k).set()

    def uninstall(self):
        self.release()
        if self.original is not None:
            from neuroscifi.webcortex import orchestrator
            orchestrator._Run.stage = self.original
            self.original = None


def offline_web():
    from neuroscifi.webcortex.fixtureweb import FixtureWeb
    from neuroscifi.webcortex.providers.corpus import CorpusProvider
    web = FixtureWeb().start()
    for (host, path), (title, paragraphs) in PAGES.items():
        body = "".join(f"<p>{p}</p>" for p in paragraphs)
        web.add(host, path, f"<html><head><title>{title}</title><meta property='article:published_time' "
                            f"content='2026-11-04T10:00:00Z'></head><body><article><h1>{title}</h1>{body}</article>"
                            "</body></html>")
    results = [{"url": f"http://{h}{p}", "title": t, "snippet": " ".join(x)[:160]} for (h, p), (t, x) in PAGES.items()]
    results += [{"url": f"http://{h}{p}", "title": t, "snippet": f"{t}: what changes in the focus motor."}
                for h, p, t in MISSING]
    return web, CorpusProvider(results)


class Site:
    """One scratch individual, its server and an offline web: the console (with its embedded worker) or a Pocket
    bridge (with a research worker thread in this process)."""

    def __init__(self, app, folder: Path):
        from neuroscifi.instance import store
        from neuroscifi.webcortex import state
        self.app = app
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / "individual.sqlite"
        self.web, self.corpus = offline_web()
        self.stop = threading.Event()
        self.threads = []
        now = time.time()
        config = {"enabled": True, "min_domain_interval": 0.0}
        if app == "pocket":
            config["pocket_research"] = True
        with closing(store.create(self.path, now)) as db:
            state.set_config(db, config, now)
        if app == "console":
            from neuroscifi.console.server import ConsoleServer
            self.server = ConsoleServer(self.path, 0, token=TOKEN, web_worker=True,
                                        worker_options={"fixture": self.web, "providers": [self.corpus]})
            self.url = self.server.url
        else:
            from neuroscifi.pocket.server import Handler, Store, ThreadingHTTPServer
            from neuroscifi.webcortex import scheduler
            self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            self.server.store = Store(folder / "bridge.sqlite")
            self.server.pair_lock = threading.Lock()
            self.server.invitation = "living-pair"
            self.server.invitation_deadline = time.monotonic() + 600
            self.server.instance_db = str(self.path)
            self.url = f"http://127.0.0.1:{self.server.server_port}/"
            worker = threading.Thread(target=scheduler.work, args=(self.path,), daemon=True, kwargs=dict(
                stop=self.stop, poll=0.3, fixture=self.web, providers=[self.corpus], idle=False))
            worker.start()
            self.threads.append(worker)
        serve = threading.Thread(target=self.server.serve_forever, daemon=True)
        serve.start()

    def close(self):
        self.stop.set()
        self.server.shutdown()
        self.server.server_close()
        for name in ("audio_beacon", "voice_hub"):
            thing = getattr(self.server, name, None)
            if thing is not None and self.app == "pocket":
                thing.close()
        for t in self.threads:
            t.join(30)
        self.web.stop()


# ---- scripts added to the measuring browser (never to the product) ---------------------------------------------------
INIT_JS = r"""(() => {
  if (window.__living) return;
  const L = window.__living = {net: [], shifts: [], muts: [], keys: [], watch: false, entity: %(entity)s};
  const label = (e) => !e ? '?' : e.nodeType !== 1 ? '#text' : e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') +
    (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/)[0] : '');
  const of = window.fetch;
  if (of) window.fetch = function (input) {
    const url = String(typeof input === 'string' ? input : (input && input.url) || '');
    const p = of.apply(this, arguments);
    if (/\/api\/presence(?:[?#]|$)/.test(url)) {
      const t0 = performance.now();
      p.then((r) => {
        const t = performance.now();
        r.clone().json().then((b) => L.net.push({t0, t, ok: r.ok, status: r.status, unchanged: !!(b && b.unchanged),
            version: (b && b.version) || null, activity: (b && b.primary && b.primary.activity) || null}),
          () => L.net.push({t0, t, ok: r.ok, status: r.status}));
      }, (e) => L.net.push({t0, t: performance.now(), error: String((e && e.name) || e)}));
    }
    return p;
  };
  try {
    new PerformanceObserver((list) => { for (const e of list.getEntries()) L.shifts.push({t: e.startTime, v: e.value,
      recent: e.hadRecentInput, sources: (e.sources || []).map((s) => label(s.node)).slice(0, 4)}); })
      .observe({type: 'layout-shift', buffered: true});
  } catch (e) { L.noShift = String(e); }
  addEventListener('keydown', (e) => { if (e.key === 'Enter') L.keys.push(performance.now()); }, true);
  // the first visible change outside the entity once `watch` is set: an element added, removed, changed or shown;
  // `ask` marks a change inside the ask box's own form (L.askRoot), so the first change elsewhere can be told apart
  const SHOWING = /^(hidden|class|style|open|aria-hidden|disabled|value|aria-busy)$/;
  const shows = (e) => !!e && e.isConnected && (!e.checkVisibility || e.checkVisibility());
  const mo = new MutationObserver((records) => {
    if (!L.watch) return;
    const t = performance.now();
    let inside = false, outside = false;
    for (const r of records) {
      const el = r.target.nodeType === 1 ? r.target : r.target.parentElement;
      if (!el || !el.isConnected || (L.entity && el.closest(L.entity))) continue;
      const ask = !!(L.askRoot && L.askRoot.contains(el));
      if (ask ? inside : outside) continue;
      let seen = false;
      if (r.type === 'childList') seen = shows(el) && ([...r.addedNodes].some((n) => n.nodeType === 3 ? n.textContent.trim()
        : shows(n)) || r.removedNodes.length > 0);
      // only attributes that change what is drawn: not bookkeeping such as <html data-inflight>, nor the page-wide
      // style variables on <html>/<body> (ask.mjs keeps --ask-h there, the ask box's own height)
      else if (r.type === 'attributes') seen = SHOWING.test(r.attributeName) && (shows(el) || shows(el.parentElement))
        && (el !== document.documentElement && el !== document.body || /^(class|hidden)$/.test(r.attributeName));
      else seen = shows(el);
      if (!seen) continue;
      L.muts.push({t, what: label(el), type: r.type, attr: r.attributeName || null, ask});
      if (ask) inside = true; else outside = true;
      if (L.muts.length >= 200 || L.muts.some((m) => !m.ask)) L.watch = false;
      if (inside && outside) break;
    }
  });
  const go = () => mo.observe(document.documentElement, {subtree: true, childList: true, attributes: true,
    characterData: true});
  if (document.documentElement) go(); else document.addEventListener('DOMContentLoaded', go);
})();"""

# The requestAnimationFrame sampler: per frame, the largest move of any drawn point of the entity's figure since the
# previous frame (viewBox units; the figure's viewBox is 100 wide), what the entity says (data-activity, data-concept),
# and, through the probe when one was found (probe()), the scene commit and the slots whose animation phase restarted.
SAMPLER_JS = r"""(sel) => {
  if (window.__livingSampler) return true;
  const S = window.__livingSampler = {frames: [], on: false, n: 0};
  const NUM = /-?\d+(?:\.\d+)?/g;
  let prev = null, prevTs = null, lastScene, refs = null, refsAt = null, openUntil = -1;
  const geometry = (root) => {
    const svg = root && root.querySelector('svg');
    if (!svg) return null;
    const out = {};
    svg.querySelectorAll('path').forEach((p, i) => {
      const cls = p.getAttribute('class') || '';
      if (/\bpc-off\b/.test(cls)) return;
      const d = p.getAttribute('d');
      if (d) out[p.dataset.slot || String(i)] = d.match(NUM);
    });
    return out;
  };
  const snapshot = (engine) => { const m = new Map();
    for (const [name, s] of engine.slots) m.set(name, {state: s.animState, anims: s.anims, shown: s.opTarget > 0, bornAt: s.bornAt});
    return m; };
  const tick = (ts) => {
    if (!S.on) return;
    const root = document.querySelector(sel);
    const g = geometry(root);
    let disp = 0, changed = 0;
    if (g && prev) for (const k in g) {
      const a = g[k], b = prev[k];
      if (!b || a.length !== b.length) { changed++; continue; }
      for (let i = 0; i < a.length; i++) { const v = Math.abs(a[i] - b[i]); if (v > disp) disp = v; }
    }
    if (g && prev) for (const k in prev) if (!(k in g)) changed++;
    const f = {ts, dt: prevTs === null ? null : ts - prevTs, disp: g ? disp : null, slots: changed,
      act: root ? root.dataset.activity ?? null : null, concept: root ? root.dataset.concept ?? null : null};
    const probe = window.__livingProbe;
    if (probe && probe.engine && probe.engine.slots) {
      const engine = probe.engine;
      let err = 0;
      for (const s of engine.slots.values()) if (s.pos && s.opTarget > 0 && s.target)
        for (let i = 0; i < s.pos.length; i++) { const v = Math.abs(s.pos[i] - s.target[i]); if (v > err) err = v; }
      f.err = err;
      const pend = [];
      for (const [name, s] of engine.slots) if (s.pending !== null && s.pending !== undefined) pend.push(name);
      if (pend.length) f.pending = pend;
      const sceneChanged = probe.scene !== lastScene;
      if (sceneChanged) openUntil = ts + 300;
      if (sceneChanged || ts <= openUntil) {
        if (lastScene !== undefined && refs) {
          // motion.mjs: a slot that takes a new definition gets a new animation state ({phase: 0}) and its decay
          // clock restarts (before L2a: every shown slot, at once, clock sceneAt; since L2a: only a slot whose
          // definition changed, up to 130 ms after the scene by its role's delay, clock bornAt per slot; hence
          // the comparison stays open 300 ms after a scene change). Only `spin` and `orbit` accumulate a phase; `swing`, `shift`, `bob`, `twinkle` are waves
          // of absolute time, so a new state object alone changes nothing on screen. Visible: a spin/orbit phase
          // that was not ~0 goes back to 0, or a decaying motion that had faded below 90 % starts again at full.
          const restarted = [], kinds = {}, phase = [], decay = [], visible = [], same = [];
          const age = Number.isFinite(engine.sceneAt) && Number.isFinite(refsAt) ? engine.sceneAt - refsAt : null;
          for (const [name, s] of engine.slots) {
            const was = refs.get(name);
            if (!was || !was.shown || !(s.opTarget > 0) || !was.anims.length) continue;
            if (s.animState === was.state) continue;
            restarted.push(name);
            kinds[name] = [...new Set(was.anims.map((a) => a.k))];
            const wound = was.anims.some((a, i) => (a.k === 'spin' || a.k === 'orbit') &&
              Math.abs(Math.atan2(Math.sin((was.state[i] || {}).phase || 0), Math.cos((was.state[i] || {}).phase || 0))) > 0.05);
            const slotAge = Number.isFinite(was.bornAt) ? ts / 1000 - was.bornAt : age;
            const faded = slotAge !== null && s.anims.some((a) => a.decay) &&
              was.anims.some((a) => a.decay && Math.exp(-slotAge / a.decay) < 0.9);
            if (wound) phase.push(name);
            if (faded) decay.push(name);
            if (wound || faded) {
              visible.push(name);
              if (JSON.stringify(was.anims) === JSON.stringify(s.anims)) same.push(name);
            }
          }
          if (sceneChanged || restarted.length)
            f.commit = {concept: probe.scene && probe.scene.concept, restarted, kinds, phase, decay, visible, same,
              late: !sceneChanged};
        }
        lastScene = probe.scene;
      }
      refs = snapshot(engine);
      refsAt = engine.sceneAt;
    }
    if (S.n++ % 6 === 0) { const svg = root && root.querySelector('svg');
      if (svg) { const r = svg.getBoundingClientRect(); f.box = [r.x, r.y, r.width, r.height]; } }
    S.frames.push(f);
    prev = g; prevTs = ts;
    requestAnimationFrame(tick);
  };
  S.start = () => { if (S.on) return; S.on = true; prev = null; prevTs = null; requestAnimationFrame(tick); };
  S.stop = () => { S.on = false; };
  S.take = () => { const out = S.frames; S.frames = []; return out; };
  return true;
}"""

# A plain requestAnimationFrame clock for frame pacing (no reading of the page at all)
RAF_JS = r"""() => {
  if (!window.__livingRaf) {
    const R = window.__livingRaf = {on: false, ts: []};
    const tick = (ts) => { if (!R.on) return; R.ts.push(ts); requestAnimationFrame(tick); };
    R.start = () => { R.ts = []; R.on = true; requestAnimationFrame(tick); };
    R.stop = () => { R.on = false; return R.ts; };
  }
  window.__livingRaf.start();
}"""

VOICE_STORM_JS = r"""async ([n, gap]) => {
  const kinds = [{mic_capturing: true, speaking: false}, {mic_capturing: true, speaking: true},
                 {mic_capturing: false, speaking: false}, {mic_capturing: false, speaking: true, output_muted: true}];
  for (let i = 0; i < n; i++) {
    dispatchEvent(new CustomEvent('nsf:voice', {detail: {...kinds[i % 4], mode: 'voice_text', level: (i % 10) / 10}}));
    await new Promise((r) => setTimeout(r, gap));
  }
  dispatchEvent(new CustomEvent('nsf:voice', {detail: {mic_capturing: false, speaking: false, mode: 'voice_text',
    level: 0}}));
}"""

# masks for the image only, undone after the capture: instance ids, hand-off codes, key fingerprints, uuids
MASK_JS = r"""() => {
  const undo = window.__livingUndo = [];
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const t = n.textContent.replace(/\b[0-9A-F]{4}(?:-[0-9A-F]{3,4}){3,}\b/g, '••••')
      .replace(/\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/g, 'demo')
      .replace(/\b[0-9a-f]{16,}\b/g, '••••');
    if (t !== n.textContent) { undo.push([n, n.textContent]); n.textContent = t; }
  }
  // the text a picture can show: every text node that intersects the viewport (the visually hidden kind too)
  const out = [], walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), range = document.createRange();
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    if (!n.textContent.trim()) continue;
    range.selectNodeContents(n);
    const r = range.getBoundingClientRect();
    if (r.width && r.height && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth)
      out.push(n.textContent);
  }
  return out.join(' ');
}"""
UNMASK_JS = "() => { for (const [n, t] of (window.__livingUndo || []).reverse()) n.textContent = t; }"


# ---- small helpers --------------------------------------------------------------------------------------------------
def pct(values, q):
    v = sorted(x for x in values if x is not None)
    if not v:
        return None
    return round(v[min(len(v) - 1, int(round(q / 100 * (len(v) - 1))))], 3)


def rnd(v, n=1):
    return None if v is None else round(v, n)


def now_ms(page):
    return page.evaluate("performance.now()")


def first_visible(page, selectors):
    for sel in selectors:
        loc = page.locator(sel)
        for i in range(loc.count()):
            if loc.nth(i).is_visible():
                return loc.nth(i)
    return None


def entity_attr(page, name):
    return page.evaluate("([s, n]) => { const e = document.querySelector(s); return e ? (e.dataset[n] ?? null) : "
                         "'__absent__'; }", [ENTITY, name])


def wait_until(fn, timeout, step=0.1):
    end = time.monotonic() + timeout
    while True:
        value = fn()
        if value or time.monotonic() > end:
            return value
        time.sleep(step)


def wait_activity(page, wanted, timeout=20.0):
    """Wait until the entity's data-activity is one of `wanted`; returns what it shows. Without the attribute (a later
    tree) waits a fixed two seconds and returns None."""
    if entity_attr(page, "activity") == "__absent__":
        page.wait_for_timeout(2000)
        return None
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        act = entity_attr(page, "activity")
        if act in wanted:
            return act
        page.wait_for_timeout(100)
    return entity_attr(page, "activity")


def wait_concept(page, wanted, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if entity_attr(page, "concept") in wanted:
            return True
        page.wait_for_timeout(200)
    return False


def chromium(pw):
    exe = os.environ.get("NSF_CHROMIUM") or None
    return pw.chromium.launch(executable_path=exe, channel=None if exe else "chromium", args=FAKE_MEDIA)


def new_context(browser, device, theme="light"):
    spec = DEVICES[device]
    opts = dict(viewport={"width": spec["width"], "height": spec["height"]}, device_scale_factor=1,
                color_scheme=theme, reduced_motion="no-preference", timezone_id="UTC", locale="en-US",
                permissions=["microphone", "camera"])
    if spec["touch"]:
        opts.update(has_touch=True, is_mobile=True)
    ctx = browser.new_context(**opts)
    ctx.add_init_script(INIT_JS % {"entity": json.dumps(ENTITY)})
    return ctx


def pair(page):
    import nav
    if not page.locator("#code").is_visible():
        nav.go(page, "spark")
    page.locator("#code").fill("living-pair")
    page.locator("#pairform button").click()
    wait_until(lambda: "Paired" in (page.locator("#linkstate").text_content() or ""), 15)


def go(page, dest):
    import nav
    nav.go(page, dest)


@contextmanager
def opened(browser, device, folder, gates=None, before_goto=None):
    """A fresh individual and its server for `device`, and one page on it at the device's first view (Pocket: paired,
    on Presence); yields (site, page). `before_goto(page)` runs before the first navigation. Every gate is let go
    when it ends."""
    app = DEVICES[device]["app"]
    site = Site(app, folder)
    ctx = new_context(browser, device)
    page = ctx.new_page()
    page.problems = []
    page.on("pageerror", lambda e: page.problems.append(str(e)))
    page.on("dialog", lambda d: d.accept())
    try:
        if before_goto:
            before_goto(page)
        page.goto(site.url)
        try:
            page.locator(ENTITY).first.wait_for(state="attached", timeout=20_000)
        except Exception:  # noqa: BLE001  (a later tree without this root: every entity number says absent)
            page.wait_for_timeout(2000)
        if app == "pocket":
            pair(page)
            if page.locator("#dismiss").is_visible():
                page.locator("#dismiss").click()
            go(page, "presence")
        page.mouse.move(2, DEVICES[device]["height"] - 2)
        yield site, page
    finally:
        if gates:
            gates.release()
        ctx.close()
        site.close()


def ask_box(page):
    return first_visible(page, ASK)


def type_question(page, text, delay=30):
    box = ask_box(page)
    if box is None:
        raise RuntimeError("no ask box found (" + ", ".join(ASK) + ")")
    box.click()
    box.fill("")
    box.press_sequentially(text, delay=delay)
    return box


def submit(page):
    box = ask_box(page)
    box.press("Enter")


def finished(page, app):
    """True once the interface says the newest research run has ended (completed, partial or failed)."""
    if app == "console":
        text = page.locator("#askStatus").text_content() if page.locator("#askStatus").count() else ""
        return bool(re.search(r"Completed|Partial|stopped|Failed|Cancelled", text or ""))
    # Pocket's stage line until LIVING S1, the ask box's thread (its line, #researchmsg) since
    sel = "#researchstage" if page.locator("#researchstage").count() else "#researchmsg"
    text = page.locator(sel).text_content() if page.locator(sel).count() else ""
    return bool(re.search(r"Completed|Partial|Failed|Cancelled", text or ""))


def failed_shown(page, app):
    sel = "#askStatus" if app == "console" else "#researchstage" if page.locator("#researchstage").count() else "#researchmsg"
    text = page.locator(sel).first.text_content() if page.locator(sel).count() else ""
    return bool(re.search(r"Failed|stopped because of an error", text or ""))


def open_report(page, app, question=QUESTION):
    """Open the newest report: the console's "Open" (the ask box's line) or its task row; Pocket's report is shown on
    Research after a question is sent, else its "Open: <question>" button. Returns how it was opened."""
    if app == "console":
        btn = first_visible(page, ["#askForm button:text-is('Open')", "button:text-is('Open')"])
        if btn is not None:
            btn.click()
            how = "the ask box's Open"
        else:
            go(page, "research")
            page.locator("#taskList :is(tbody tr, li[data-task])", has_text=question[:20]).get_by_role(
                "button", name=re.compile("^Open research task")).click()
            how = "the task row's Open"
        wait_until(lambda: page.locator("#report").count() and page.locator("#report").first.is_visible(), 15)
        page.wait_for_timeout(500)
        return how
    if not page.locator("#researchview").is_visible():
        go(page, "research")
        page.get_by_role("button", name="Open: " + question).first.click()
    wait_until(lambda: page.locator("#researchview").is_visible(), 15)
    page.wait_for_timeout(500)
    return "Research's report"


# ---- part a: the census ---------------------------------------------------------------------------------------------
def census_state(page, app):
    """census_two (method 2) on what the page shows now, judged against the inventory rows of `app`; each category of
    (i) the first screen and (ii) the whole document, the sum a-d, and the totals of (g) and (h)."""
    from census import census_two, inventory_rows
    raw = census_two(page, inventory_rows(app), LANDING)
    keys = ("a_navigation", "b_controls", "c_containers", "d_headings", "e_words", "f_coloured", "sum_abcd")
    g, h = raw["g_hidden_words"], raw["h_closed_controls"]
    return {"first_screen": {k: raw["first_screen"][k] for k in keys},
            "document": {k: raw["document"][k] for k in keys},
            "g_hidden_words": {"words": g["words"], "not_allowed": g["not_allowed"]},
            "h_closed_controls": {"controls": h["controls"], "unmatched": h["unmatched"]}}


# ---- part g: accessibility ------------------------------------------------------------------------------------------
_AXE_SOURCE = None


def axe_counts(page):
    """axe-core's violations on the page as it stands: their count, the nodes they hit, and by rule and impact. The
    script is evaluated through DevTools (the page's Content-Security-Policy stays as served)."""
    global _AXE_SOURCE
    if not AXE.exists():
        return {"absent": f"{AXE.relative_to(ROOT)} not found (npm ci, or symlink node_modules)"}
    if _AXE_SOURCE is None:
        _AXE_SOURCE = AXE.read_text()
    if not page.evaluate("typeof window.axe !== 'undefined'"):
        _inject_axe(page)
    found = page.evaluate("""() => axe.run(document, {resultTypes: ['violations']}).then(r => r.violations.map(v =>
        ({id: v.id, impact: v.impact, nodes: v.nodes.length})))""")
    return {"violations": len(found), "nodes": sum(v["nodes"] for v in found),
            "serious_or_critical": sum(1 for v in found if v["impact"] in ("serious", "critical")),
            "rules": {v["id"]: {"impact": v["impact"], "nodes": v["nodes"]} for v in found}}


def _inject_axe(page):
    cdp = page.context.new_cdp_session(page)
    try:
        out = cdp.send("Runtime.evaluate", {"expression": _AXE_SOURCE, "returnByValue": False})
        if out.get("exceptionDetails"):
            raise RuntimeError(f"axe-core did not load: {out['exceptionDetails'].get('text')}")
    finally:
        cdp.detach()


def entity_words(page):
    """The entity's accessible name (DevTools accessibility tree) and the text of its live regions."""
    out = {"name": None, "live": {}}
    if not page.locator(ENTITY_NAME).count():
        out["name"] = "absent: " + ENTITY_NAME
    else:
        cdp = page.context.new_cdp_session(page)
        try:
            doc = cdp.send("DOM.getDocument", {"depth": 0})
            node = cdp.send("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": ENTITY_NAME})
            tree = cdp.send("Accessibility.getPartialAXTree", {"nodeId": node["nodeId"], "fetchRelatives": False})
            ax = next((n for n in tree["nodes"] if not n.get("ignored")), tree["nodes"][0] if tree["nodes"] else {})
            out["name"] = (ax.get("name") or {}).get("value")
            out["role"] = (ax.get("role") or {}).get("value")
        finally:
            cdp.detach()
    out["live"] = page.evaluate("""(sel) => Object.fromEntries([...document.querySelectorAll(sel)].map((e, i) =>
        [e.getAttribute('aria-live') + (i ? '_' + i : ''), e.textContent.trim()]))""", ENTITY_LIVE)
    return out


TAB_NAME_JS = """() => { const e = document.activeElement; if (!e || e === document.body) return '';
  return (e.getAttribute('aria-label') || e.textContent || e.value || '').trim().slice(0, 80); }"""


def tab_stops_to_cancel(page, limit=60):
    """Tab presses between the ask field and the first control whose name starts with "Cancel", both ways and in both
    directions: from the field to Cancel (`forward`, `backward`, the baseline's keys) and from Cancel back to the field
    (`back_to_field_forward`, `back_to_field_backward`); None when not reached within `limit` presses. Never reduced to a minimum (LIVING S1 fix round 2, P1): the forward
    walk from the field wraps round the page when the only Cancel stands before the field, as since LIVING S1 (owner
    decision LIVING-ANSWERS 4 left the thread's Cancel the only one); docs/living/BASELINE.md says so."""
    box = ask_box(page)
    if box is None:
        return {"absent": "no ask box"}
    is_field = "() => document.activeElement && document.activeElement.matches('textarea, input[type=text], [contenteditable]')" \
        " && !!document.activeElement.closest('.ask-composer, form')"

    def walk(key, reached):
        for i in range(1, limit + 1):
            page.keyboard.press(key)
            if reached():
                return i
        return None
    out = {}
    for key, name in (("Tab", "forward"), ("Shift+Tab", "backward")):
        box.focus()
        out[name] = walk(key, lambda: bool(re.match(r"(?i)cancel", page.evaluate(TAB_NAME_JS))))
    for key, name in (("Tab", "forward"), ("Shift+Tab", "backward")):
        box.focus()
        if walk("Shift+Tab", lambda: bool(re.match(r"(?i)cancel", page.evaluate(TAB_NAME_JS)))) is None:
            out[f"back_to_field_{name}"] = None
            continue
        out[f"back_to_field_{name}"] = walk(key, lambda: page.evaluate(is_field))
    page.keyboard.press("Escape")
    return out


# ---- part h: pictures -----------------------------------------------------------------------------------------------
def webp(src: Path, dst: Path, quality=72):
    dst.parent.mkdir(parents=True, exist_ok=True)
    magick = shutil.which("magick")
    if not magick:
        raise RuntimeError("pictures need ImageMagick (magick)")
    subprocess.run([magick, str(src), "-quality", str(quality), "-define", "webp:method=6", str(dst)], check=True,
                   timeout=120)


def picture(page, raw: Path, out: Path, name, themes=("light", "dark")):
    """One picture per theme of the page as it stands (masked; refused when its text shows a host path, this host's
    name or a loopback address). Returns the paths written, relative to `out`."""
    written = []
    host = socket.gethostname()
    for theme in themes:
        if theme != "light":
            page.emulate_media(color_scheme=theme)
            page.wait_for_timeout(500)
        text = page.evaluate(MASK_JS)
        leak = [p for p in ("/tmp/", "/home/", "127.0.0.1", "localhost", host) if p and p in text]
        try:
            if leak:
                raise RuntimeError(f"{name}-{theme}: the page shows {leak}; not captured")
            src = raw / f"{name}-{theme}.png"
            page.screenshot(path=str(src), animations="allow", caret="hide")
            dst = out / "pictures" / f"{name}-{theme}.webp"
            webp(src, dst)
            written.append(str(dst.relative_to(out)))
        finally:
            page.evaluate(UNMASK_JS)
            if theme != "light":
                page.emulate_media(color_scheme="light")
                page.wait_for_timeout(300)
    return written


# ---- the states pass: parts a, g and h's pictures -------------------------------------------------------------------
def states_pass(browser, device, work: Path, out: Path, parts, gaps):
    """Every state of the brief, in the order a person meets them: first open, a question typed, the question
    accepted, each of the four stages of a real run (held), the answer arrived, its report open, a failed task, and the
    connection lost. Per state: the census (a), axe and the entity's words (g), and its pictures (h)."""
    app = DEVICES[device]["app"]
    gates = Gates().install()
    result = {"census": {}, "a11y": {}, "pictures": []}
    raw = work / "raw"
    raw.mkdir(parents=True, exist_ok=True)

    def take(page, state, note=None):
        page.mouse.move(2, DEVICES[device]["height"] - 2)
        page.wait_for_timeout(700)
        shown = {"activity": entity_attr(page, "activity"), "concept": entity_attr(page, "concept")}
        if note:
            shown["note"] = note
        if "census" in parts:
            result["census"][state] = {"entity": shown, **census_state(page, app)}
        if "a11y" in parts:
            result["a11y"][state] = {"axe": axe_counts(page), "entity": entity_words(page)}
        if "pictures" in parts:
            try:
                result["pictures"] += picture(page, raw, out, f"{device}-{state}")
            except RuntimeError as e:
                gaps.append(str(e))
        log(f"  {device} {state}: {shown}")

    gates.hold("before:discovering", *STAGES)
    try:
        with opened(browser, device, work / f"{device}-states", gates) as (site, page):
            page.wait_for_timeout(2500)
            take(page, "first_open")
            type_question(page, QUESTION)
            page.wait_for_timeout(600)
            take(page, "typing")
            submit(page)
            keys = ("before:discovering",) + STAGES
            for i, key in enumerate(keys):
                if i:
                    gates.release(keys[i - 1])
                gates.reached[key].wait(30)
                shown = wait_activity(page, STAGE_ACTIVITIES[key], 15)
                note = None if shown is None or shown in STAGE_ACTIVITIES[key] else \
                    f"the entity showed {shown!r} while the run was held at {key}"
                take(page, STATE_FOR_STAGE[key], note)
                if key == "reading" and "a11y" in parts:
                    result["a11y"]["tab_stops_ask_to_cancel"] = tab_stops_to_cancel(page)
            gates.release()
            wait_until(lambda: finished(page, app), 60)
            page.wait_for_timeout(1500)
            take(page, "answer_arrived")
            result["report_opened_by"] = open_report(page, app)
            take(page, "report_open")
            # a failed task: a question whose every source fails to load
            if app == "pocket":
                go(page, "presence")
            type_question(page, FAILING, delay=0)
            submit(page)
            # the entity says "A task failed" for 8 s (aggregator); Pocket asks every 10 s at rest and may miss it,
            # so the state is the interface saying the run failed, with what the entity shows then
            ok = wait_until(lambda: entity_attr(page, "concept") == "error" or failed_shown(page, app), 45, 0.1)
            take(page, "failed_task", None if ok else "the run was not shown as failed within 45 s")
            # the connection lost: the browser goes offline until the entity says so
            if app == "pocket":
                go(page, "presence")
            page.context.set_offline(True)
            t0 = time.monotonic()
            ok = wait_concept(page, ("disconnected",), 45)
            result["seconds_until_disconnected_shown"] = round(time.monotonic() - t0, 1) if ok else None
            take(page, "disconnected", None if ok else "the entity did not show 'disconnected' within 45 s")
            page.context.set_offline(False)
    finally:
        gates.uninstall()
    return result


# ---- part b: the entity's vocabulary --------------------------------------------------------------------------------
GEOMETRY_JS = r"""(sel) => {
  const root = document.querySelector(sel), svg = root && root.querySelector('svg');
  if (!svg) return null;
  const box = (slot) => { const p = svg.querySelector('path[data-slot="' + slot + '"]');
    if (!p || /\bpc-off\b/.test(p.getAttribute('class') || '') || !p.getAttribute('d')) return null;
    const op = p.hasAttribute('opacity') ? parseFloat(p.getAttribute('opacity')) : 1;
    const n = p.getAttribute('d').match(/-?\d+(?:\.\d+)?/g).map(Number);
    const xs = n.filter((_, i) => i %% 2 === 0), ys = n.filter((_, i) => i %% 2 === 1);
    return {x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys), op}; };
  return {body: box('body'), eyeL: box('eyeL'), eyeR: box('eyeR'),
          slots: svg.querySelectorAll('path[data-slot]').length};
}""".replace("%%", "%")


def drawn(geometry):
    """(eye pair drawn, creature drawn): both eye marks shown, and both inside the body's box."""
    if not geometry or geometry["body"] is None:
        return False, False
    eyes = [geometry[k] for k in ("eyeL", "eyeR")]
    pair_shown = all(e and e["op"] > 0.5 and (e["x1"] - e["x0"]) + (e["y1"] - e["y0"]) > 0.5 for e in eyes)
    if not pair_shown:
        return False, False
    b = geometry["body"]
    inside = all(b["x0"] - 2 <= (e["x0"] + e["x1"]) / 2 <= b["x1"] + 2 and b["y0"] - 2 <= (e["y0"] + e["y1"]) / 2
                 <= b["y1"] + 2 for e in eyes)
    return True, inside


def body_by_table(concept, tier):
    if concept in CREATURE_BODIES:
        return "creature"
    if concept in OBJECT_BODIES:
        return "object"
    if tier in ("B", "C"):
        return "creature"           # Tier B/C seat the creature's body beside the props (composer.mjs)
    return "unknown"


def fixture_order(fixtures):
    """Busy states first (Pocket asks every 2 s while something runs, every 10 s at rest), then the calm ones, then
    the connection lost, and the signed-out state last (a 403 stops the channel for good)."""
    def key(name):
        f = fixtures[name]
        conn = f["local"].get("connection", "ok")
        primary = (f.get("state") or {}).get("primary") or {}
        calm = primary.get("activity") in ("idle", "resting")
        return (conn == "locked", conn == "disconnected", calm, name)
    return sorted(fixtures, key=key)


def vocabulary_pass(browser, device, work: Path, gaps):
    """Every fixture of tests/presence/fixtures/cognitive_states.json (what the aggregator derives for real rows)
    served to the real page as its presence reply (page.route), and what the entity then draws."""
    app = DEVICES[device]["app"]
    fixtures = json.loads(FIXTURES.read_text())
    current = {"body": None, "status": 200}
    held = []

    def reply(route):
        if current["status"] != 200:
            route.fulfill(status=current["status"], content_type="application/json", body='{"error": "fixture"}')
            return
        body = current["body"]
        req = route.request
        if app == "console":
            since = re.search(r"[?&]since=([^&]+)", req.url)
            if since and since.group(1) == body["version"]:
                held.append(route)          # a long-poll with nothing new: answered when the state changes
                return
        else:
            try:
                since = json.loads(req.post_data or "{}").get("since")
            except ValueError:
                since = None
            if since == body["version"]:
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps({"unchanged": True, "version": body["version"]}))
                return
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

    out = {}
    first = fixture_order(fixtures)[0]
    current["body"] = dict(fixtures[first]["state"], version=f"fx-{first}")
    route = re.compile(r".*/api/presence(\?.*)?$")
    with opened(browser, device, work / f"{device}-vocabulary", before_goto=lambda p: p.route(route, reply)) as (
            site, page):
        page.wait_for_timeout(500)
        for name in fixture_order(fixtures):
            f = fixtures[name]
            conn = f["local"].get("connection", "ok")
            current["status"] = {"ok": 200, "disconnected": 503, "locked": 403}.get(conn, 200)
            current["body"] = dict(f["state"] or {}, version=f"fx-{name}")
            mark = now_ms(page)
            waiting, held[:] = list(held), []
            for r in waiting:
                try:
                    reply(r)
                except Exception:  # noqa: BLE001  (a request the page abandoned)
                    pass
            voice = f["local"].get("voice")
            if voice:
                page.evaluate("d => dispatchEvent(new CustomEvent('nsf:voice', {detail: d}))",
                              {k: voice[k] for k in ("mic_capturing", "speaking", "output_muted", "mode", "level")
                               if k in voice})

            def arrived(since=-1 if name == first else mark):   # the first state came with the page itself
                net = page.evaluate("m => window.__living.net.filter((e) => e.t > m)", since)
                return any((e.get("version") == f"fx-{name}" or
                                               (conn != "ok" and e.get("status") in (403, 503)) or e.get("error"))
                           for e in net)
            got = wait_until(arrived, 15 if not voice else 1, 0.1)
            page.wait_for_timeout(1400)
            scene = page.evaluate("window.__nsfPresence ? window.__nsfPresence.scene() : null")
            geometry = page.evaluate(GEOMETRY_JS, ENTITY)
            eyes, creature = drawn(geometry)
            concept = (scene or {}).get("concept") or entity_attr(page, "concept")
            tier = (scene or {}).get("tier") or entity_attr(page, "tier")
            out[name] = {"composition": concept, "tier": tier, "activity": entity_attr(page, "activity"),
                         "eyes_drawn": eyes, "creature_by_drawing": creature,
                         "body_by_table": body_by_table(concept, tier), "delivered": bool(got) or bool(voice)}
            if voice:
                page.evaluate("dispatchEvent(new CustomEvent('nsf:voice', {detail: {mic_capturing: false, "
                              "speaking: false, mode: 'voice_text', level: 0}}))")
            if geometry is None:
                out[name]["absent"] = "no svg figure under " + ENTITY
            log(f"    {device} {name}: {out[name]['composition']} {out[name]['tier']} creature "
                f"{out[name]['creature_by_drawing']} delivered {out[name]['delivered']} "
                f"requests {page.evaluate('m => window.__living.net.filter((e) => e.t > m).length', mark)}")
        page.unroute(route)
    states = list(out.values())
    summary = {"states": len(states),
               "creature_visible_by_drawing": sum(s["creature_by_drawing"] for s in states),
               "eyes_drawn": sum(s["eyes_drawn"] for s in states),
               "creature_by_table": sum(s["body_by_table"] == "creature" for s in states),
               "object_by_table": sum(s["body_by_table"] == "object" for s in states),
               "drawing_agrees_with_table": sum((s["body_by_table"] == "creature") == s["creature_by_drawing"]
                                                for s in states if s["body_by_table"] != "unknown"),
               "compositions": len({s["composition"] for s in states}),
               "not_delivered": sorted(n for n, s in out.items() if not s["delivered"])}
    if summary["not_delivered"]:
        gaps.append(f"vocabulary {device}: fixtures the page did not receive: {summary['not_delivered']}")
    log(f"  {device} vocabulary: {summary}")
    return {"summary": summary, "states": out}


# ---- part c: transitions --------------------------------------------------------------------------------------------
def probe(page):
    """The page's Presence instance, found through DevTools (Runtime.queryObjects over the prototype of the class the
    page's own module exports) and kept as window.__livingProbe for the sampler; nothing is added to the product.
    Returns None or the reason it is absent."""
    cdp = page.context.new_cdp_session(page)
    try:
        out = cdp.send("Runtime.evaluate", {"expression": "import('/presence/presence.mjs').then(m => m.Presence ? "
                                                          "m.Presence.prototype : null)", "awaitPromise": True})
        res = out.get("result", {})
        if out.get("exceptionDetails") or not res.get("objectId"):
            return "absent: /presence/presence.mjs exports no Presence class"
        found = cdp.send("Runtime.queryObjects", {"prototypeObjectId": res["objectId"]})
        n = cdp.send("Runtime.callFunctionOn", {"objectId": found["objects"]["objectId"], "returnByValue": True,
                                                "functionDeclaration": "function () { window.__livingProbe = "
                                                                       "this[0] || null; return this.length; }"})
        count = n["result"]["value"]
        return None if count == 1 else f"absent: {count} Presence instances on the page"
    except Exception as e:  # noqa: BLE001
        return f"absent: {type(e).__name__}: {e}"
    finally:
        cdp.detach()


def arrival_of(net, mark, kind, before_act):
    """The page's presence traffic after `mark` that carries the change: for "lost" the first failed request, for
    "back" the first answered one, otherwise the first reply that brings another activity."""
    for e in net:
        if e["t"] < mark:
            continue
        failed = bool(e.get("error")) or e.get("status") in (403, 503)
        if kind == "lost" and failed:
            return e
        if kind == "back" and e.get("ok"):
            return e
        if kind == "state" and e.get("ok") and not e.get("unchanged") and e.get("activity") not in (None, before_act):
            return e
    return None


TAIL_MS = 700          # the quiet tail of a hold that "calm" is judged against
SPRINGS_FLOOR = 0.5    # viewBox units: a gap this small is calm whatever the tail says
SPRINGS_SHARE = 0.5    # calm may be at most this share of the change's own largest gap (calibrated: BASELINE.md)
SPRINGS_CAP = 5.0      # ... and at most this many viewBox units (calibrated: BASELINE.md; real calm reaches 2.9)


def springs_settle(after, moving, t_arrive, end):
    """Springs settle: the time from the arrival until the largest gap between a drawn point and its target (`err`,
    read from the engine) stays below the calm threshold for good. The threshold is max(SPRINGS_FLOOR, 1.25 x the
    largest gap of the hold's last TAIL_MS), so a slot that keeps animating (lagging its own moving target) is not
    an unsettled change. Because the tail then defines calm, no number is given (None, with the reason) when that
    tail can hold the change itself: when the change arrived inside it, or when the tail-made threshold is more than
    SPRINGS_CAP units or more than SPRINGS_SHARE of the largest gap the change produced (an error that stays,
    oscillates or jumps late). The
    threshold, the tail's largest gap, the change's largest gap and the slots still waiting for their new
    definition at the window's end are stored beside the number."""
    tail = [f.get("err", 0) for f in after if f["ts"] >= end - TAIL_MS and "err" in f]
    errs = [f.get("err", 0) for f in after if "err" in f]
    tail_max = max(tail) if tail else None
    peak = max(errs) if errs else None
    calm_at = max(SPRINGS_FLOOR, 1.25 * tail_max) if tail_max is not None else SPRINGS_FLOOR
    last = after[-1] if after else {}
    out = {"springs_calm_threshold": rnd(calm_at, 3), "springs_tail_err_max": rnd(tail_max, 3),
           "springs_peak_err": rnd(peak, 3),
           "springs_calm_share": rnd(calm_at / peak, 3) if peak else None,   # tested against SPRINGS_SHARE
           "slots_pending_at_end": sorted(last.get("pending") or []),
           "ms_to_settle_springs": None, "springs_settle_note": None}
    if t_arrive >= end - TAIL_MS:
        out["springs_settle_note"] = "the change arrived inside the hold's last 0.7 s, which defines calm"
        return out
    if tail_max is None:
        out["springs_settle_note"] = "no frame was sampled in the hold's last 0.7 s, which defines calm"
        return out
    if calm_at > SPRINGS_CAP:
        out["springs_settle_note"] = (f"calm ({calm_at:.2f}) is above {SPRINGS_CAP:g} units: the tail moves too much "
                                      "to call anything calm")
        return out
    if calm_at > SPRINGS_FLOOR and peak is not None and calm_at > SPRINGS_SHARE * peak:
        out["springs_settle_note"] = (f"calm ({calm_at:.2f}) is more than {SPRINGS_SHARE:g} of the change's largest "
                                      f"gap ({peak:.2f}): the tail still holds the change")
        return out
    for i, f in enumerate(moving):
        if all(g.get("err", 0) < calm_at for g in moving[i:]):
            out["ms_to_settle_springs"] = rnd(f["ts"] - t_arrive)
            return out
    out["springs_settle_note"] = "the gap never stayed below calm"
    return out


def analyse_change(frames, net, mark, end, before_act, kind="state"):
    """One state change from the frames sampled between `mark` (the moment the script caused it, page clock) and
    `end` (the next mark), timed from its arrival in the page (arrival_of)."""
    window = [f for f in frames if mark <= f["ts"] < end]
    arrival = arrival_of(net, mark, kind, before_act)
    t_arrive = arrival["t"] if arrival else None
    res = {"arrival_ms_after_cause": rnd(t_arrive - mark) if t_arrive is not None else None}
    if t_arrive is None or not window:
        res["note"] = "no new state reached the page" if t_arrive is None else "no frame sampled"
        return res
    pre = [f["disp"] for f in frames if t_arrive - 1000 <= f["ts"] < t_arrive and f["disp"] is not None]
    threshold = max(0.5, 1.5 * max(pre)) if pre else 0.5
    after = [f for f in window if f["ts"] >= t_arrive]
    if not after:
        res["note"] = "no frame sampled after the arrival"
        return res
    before = [f for f in frames if f["ts"] < t_arrive]
    was = (before[-1]["act"], before[-1]["concept"]) if before else (after[0]["act"], after[0]["concept"])
    commit = next((f for f in after if (f.get("commit") is not None and not f["commit"].get("late")) or (f["act"], f["concept"]) != was), None)
    first = next((f for f in after if (f["disp"] or 0) > threshold or f["slots"]), None)
    res["ms_to_commit"] = rnd(commit["ts"] - t_arrive) if commit else None
    res["ms_to_first_changed_frame"] = rnd(first["ts"] - t_arrive) if first else None
    res["threshold_units"] = rnd(threshold, 2)
    if first:
        tail = [f for f in after if f["ts"] >= end - 700 and f["disp"] is not None]
        quiet = max(0.5, 1.25 * max(f["disp"] for f in tail)) if tail else threshold
        moving = [f for f in after if f["ts"] >= first["ts"]]
        settle = None
        for i, f in enumerate(moving):
            if all((g["disp"] or 0) <= quiet and not g["slots"] for g in moving[i:]):
                settle = f
                break
        res["ms_to_settle"] = rnd(settle["ts"] - t_arrive) if settle else None
        res["settled_inside_window"] = bool(settle and settle["ts"] < end - 700)
        span = [f for f in after if settle is None or f["ts"] <= settle["ts"]]
        speeds = [f["disp"] / (f["dt"] / 1000) for f in span if f["disp"] is not None and f["dt"]]
        res["peak_point_speed"] = rnd(max(speeds)) if speeds else None
    if any("err" in f for f in after):
        # from the first changed frame; without one (no frame showed the change) from the arrival
        moving = [f for f in after if first is None or f["ts"] >= first["ts"]]
        res.update(springs_settle(after, moving, t_arrive, end))
    commits = [f["commit"] for f in window if f.get("commit")]
    if any("err" in f for f in window):
        def names(key):
            return sorted({s for c in commits for s in c.get(key, [])})
        kinds = {}
        for c in commits:
            for slot, ks in (c.get("kinds") or {}).items():
                kinds.setdefault(slot, set()).update(ks)
        res["scene_commits"] = len([c for c in commits if not c.get("late")])
        # visible on screen (see SAMPLER_JS): a spin/orbit phase back to 0, or a faded decay back to full
        res["visible_resets"] = len(names("visible"))
        res["visible_reset_slots"] = names("visible")
        res["visible_reset_same_motion_slots"] = names("same")
        res["phase_reset_slots"] = names("phase")
        res["decay_reset_slots"] = names("decay")
        # not visible by itself: every shown animated slot gets a new state object at a commit
        res["state_replaced_not_visible_count"] = len(names("restarted"))
        res["state_replaced_slots"] = names("restarted")
        res["state_replaced_kinds"] = {k: sorted(v) for k, v in sorted(kinds.items())}
    else:
        res["phase_restart"] = "absent: no probe of the engine"
    res["to"] = {"activity": after[-1]["act"], "concept": after[-1]["concept"]}
    return res


def drive_research(page, app, gates, hold_s, marks):
    """idle -> question accepted -> searching -> reading -> verifying -> writing -> finished, each change caused by
    the script (Enter, then a gate let go) and held `hold_s` seconds; `marks` gets (label, page time, activity)."""
    gates.hold("before:discovering", *STAGES)
    type_question(page, QUESTION)
    page.wait_for_timeout(int(hold_s * 1000))
    marks.append(("idle -> question accepted", now_ms(page), entity_attr(page, "activity"), "state"))
    submit(page)
    gates.reached["before:discovering"].wait(30)
    page.wait_for_timeout(int(hold_s * 1000))
    names = {"discovering": "question accepted -> searching", "reading": "searching -> reading",
             "evaluating": "reading -> verifying", "synthesizing": "verifying -> writing"}
    prev = "before:discovering"
    for key in STAGES:
        marks.append((names[key], now_ms(page), entity_attr(page, "activity"), "state"))
        gates.release(prev)
        gates.reached[key].wait(30)
        wait_activity(page, STAGE_ACTIVITIES[key], 10)
        page.wait_for_timeout(int(hold_s * 1000))
        prev = key
    marks.append(("writing -> finished", now_ms(page), entity_attr(page, "activity"), "state"))
    gates.release()
    wait_until(lambda: finished(page, app), 60)
    page.wait_for_timeout(int(hold_s * 1000) + 500)


def drive_connection(page, hold_s, marks, timeout=45):
    """connected -> lost (the browser goes offline) -> back (online again). Returns how long each took to show, and
    the wall time at which the lost connection was seen drawn (for trimming a recording)."""
    marks.append(("connected -> lost", now_ms(page), entity_attr(page, "activity"), "lost"))
    page.context.set_offline(True)
    t0 = time.monotonic()
    lost = wait_concept(page, ("disconnected",), timeout)
    detect = round(time.monotonic() - t0, 1) if lost else None
    shown_wall = time.time()
    page.wait_for_timeout(int(hold_s * 1000))
    marks.append(("lost -> back", now_ms(page), entity_attr(page, "activity"), "back"))
    page.context.set_offline(False)
    t1 = time.monotonic()
    back = wait_until(lambda: entity_attr(page, "concept") not in ("disconnected",), timeout, 0.2)
    page.wait_for_timeout(int(hold_s * 1000) + 500)
    return {"seconds_offline_until_shown": detect, "seconds_online_until_shown": round(time.monotonic() - t1, 1)
            if back else None, "_shown_wall": shown_wall if lost else None}


def transitions_pass(browser, device, work: Path, gaps, hold_s=2.5):
    app = DEVICES[device]["app"]
    gates = Gates().install()
    out = {}
    try:
        with opened(browser, device, work / f"{device}-transitions", gates) as (site, page):
            page.wait_for_timeout(2500)
            missing = probe(page)
            if missing:
                gaps.append(f"transitions {device}: engine probe {missing} (springs and phases not measured)")
            page.evaluate(SAMPLER_JS, ENTITY)
            for seq in ("research", "connection"):
                marks = []
                page.evaluate("window.__livingSampler.start()")
                start = now_ms(page)
                extra = drive_research(page, app, gates, hold_s, marks) if seq == "research" else \
                    drive_connection(page, hold_s, marks)
                end = now_ms(page)
                page.evaluate("window.__livingSampler.stop()")
                frames = page.evaluate("window.__livingSampler.take()")
                net = page.evaluate("window.__living.net")
                changes = []
                for i, (label, mark, act, kind) in enumerate(marks):
                    nxt = marks[i + 1][1] if i + 1 < len(marks) else end
                    changes.append({"change": label, "from": act,
                                    **analyse_change(frames, net, mark, nxt, act, kind)})
                out[seq] = {"changes": changes, "frames": len(frames), "seconds": rnd((end - start) / 1000),
                            **{k: v for k, v in (extra or {}).items() if not k.startswith("_")}}
                for c in changes:
                    log(f"  {device} {c['change']}: arrive {c.get('arrival_ms_after_cause')} ms, first frame "
                        f"{c.get('ms_to_first_changed_frame')} ms, settle {c.get('ms_to_settle')} ms, peak "
                        f"{c.get('peak_point_speed')}, visible resets {c.get('visible_reset_slots')} (state replaced {c.get('state_replaced_not_visible_count')})")
                if app == "pocket" and seq == "research":
                    go(page, "presence")
                    page.wait_for_timeout(1500)
    finally:
        gates.uninstall()
    return out


# ---- part h: recordings ---------------------------------------------------------------------------------------------
def record(page, run, raw: Path, name):
    """Chromium's screencast of the page while `run()` drives it: (frames with timestamps, wall time of each mark)."""
    frames = []
    cdp = page.context.new_cdp_session(page)
    vw, vh = page.viewport_size["width"], page.viewport_size["height"]

    def on_frame(ev):
        path = raw / f"{name}-{len(frames):05d}.jpg"
        path.write_bytes(base64.b64decode(ev["data"]))
        frames.append((path, ev["metadata"]["timestamp"]))
        try:
            cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
        except Exception:  # noqa: BLE001
            pass
    cdp.on("Page.screencastFrame", on_frame)
    cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 80, "everyNthFrame": 2, "maxWidth": vw,
                                      "maxHeight": vh})
    try:
        run()
    finally:
        cdp.send("Page.stopScreencast")
        page.wait_for_timeout(300)
        cdp.detach()
    return frames


def encode(frames, out: Path, width, fps=10, quality=50, keep_after=None):
    """Screencast frames -> a looping animated WebP at `fps` (ffmpeg concat demuxer with the frames' real
    durations); `keep_after` (wall seconds) drops the frames before it."""
    log(f"    screencast {out.name}: {len(frames)} frames, first at {frames[0][1] if frames else None}, keep after "
        f"{keep_after}, now {time.time():.1f}")
    if keep_after is not None:
        kept = [f for f in frames if f[1] >= keep_after]
        frames = kept if len(kept) > 5 else frames
    if len(frames) < 5:
        raise RuntimeError(f"only {len(frames)} screencast frames")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("recordings need ffmpeg (libwebp_anim)")
    listing = frames[0][0].parent / f"{out.stem}.ffconcat"
    lines = ["ffconcat version 1.0"]
    for (path, t), nxt in zip(frames, frames[1:] + [(None, frames[-1][1] + 1 / fps)]):
        lines += [f"file '{path.name}'", f"duration {max(0.001, nxt[1] - t):.4f}"]
    lines.append(f"file '{frames[-1][0].name}'")
    listing.write_text("\n".join(lines) + "\n")
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i",
                    str(listing), "-vf", f"fps={fps},scale={width}:-2:flags=lanczos", "-c:v", "libwebp_anim",
                    "-lossless", "0", "-quality", str(quality), "-compression_level", "6", "-loop", "0", "-an",
                    str(out)], check=True, timeout=600)
    return frames[-1][1] - frames[0][1]


CLIP_WIDTH = {"console": 640, "tablet": 360, "phone": 260}


def recordings_pass(browser, device, work: Path, out: Path, gaps, hold_s=1.6):
    app = DEVICES[device]["app"]
    gates = Gates().install()
    written = []
    raw = work / "clips"
    raw.mkdir(parents=True, exist_ok=True)
    try:
        with opened(browser, device, work / f"{device}-clips", gates) as (site, page):
            page.wait_for_timeout(2000)
            frames = record(page, lambda: drive_research(page, app, gates, hold_s, []), raw, f"{device}-research")
            dst = out / "recordings" / f"{device}-research.webp"
            secs = encode(frames, dst, CLIP_WIDTH[device])
            written.append({"file": str(dst.relative_to(out)), "seconds": round(secs, 1)})
            if app == "pocket":
                go(page, "presence")
                page.wait_for_timeout(1500)
            moments = {}

            def connection():
                moments.update(drive_connection(page, hold_s, []))
            frames = record(page, connection, raw, f"{device}-connection")
            # the console notices a lost connection only when its open long-poll ends (up to 20 s): the recording
            # keeps the 3 s before the entity was seen to change, and everything after
            shown = moments.get("_shown_wall")
            dst = out / "recordings" / f"{device}-connection.webp"
            secs = encode(frames, dst, CLIP_WIDTH[device], keep_after=shown - 3 if shown else None)
            written.append({"file": str(dst.relative_to(out)), "seconds": round(secs, 1)})
    except Exception as e:  # noqa: BLE001
        gaps.append(f"recordings {device}: {type(e).__name__}: {e}")
    finally:
        gates.uninstall()
    return written


# ---- part d: frames and cost ----------------------------------------------------------------------------------------
def metrics(cdp, gc=False):
    if gc:
        cdp.send("HeapProfiler.collectGarbage")
    return {m["name"]: m["value"] for m in cdp.send("Performance.getMetrics")["metrics"]}


def sample_frames(page, cdp, seconds, during=None):
    """Frame pacing and cost over `seconds`: the page's own requestAnimationFrame intervals (long frames above 20 and
    33 ms), the entity's drawn frames and its own script time per frame (window.__nsfPresence.frames()), and
    DevTools' script, layout and style time per page frame. `during(page)` runs right after the clock starts."""
    has = page.evaluate("!!window.__nsfPresence")
    s0 = page.evaluate("window.__nsfPresence.stats()") if has else None
    m0 = metrics(cdp)
    page.evaluate(RAF_JS)
    if during:
        during(page)
    page.wait_for_timeout(int(seconds * 1000))
    ts = page.evaluate("window.__livingRaf.stop()")
    m1 = metrics(cdp)
    iv = [b - a for a, b in zip(ts, ts[1:])]
    out = {"page_frames": len(ts), "raf_interval_ms_p50": pct(iv, 50), "raf_interval_ms_p95": pct(iv, 95),
           "raf_interval_ms_max": rnd(max(iv), 1) if iv else None,
           "long_frames_over_20ms": sum(1 for v in iv if v > 20), "long_frames_over_33ms": sum(1 for v in iv if v > 33)}
    n = max(1, len(ts))
    for key, name in (("ScriptDuration", "script"), ("LayoutDuration", "layout"),
                      ("RecalcStyleDuration", "style"), ("TaskDuration", "task")):
        out[f"devtools_{name}_ms_per_page_frame"] = round((m1[key] - m0[key]) * 1000 / n, 3)
    if has:
        s1 = page.evaluate("window.__nsfPresence.stats()")
        k = s1["frames"] - s0["frames"]
        fr = page.evaluate("window.__nsfPresence.frames()")
        out.update({"entity_frames": k, "entity_ambient_frames": s1["ambientFrames"] - s0["ambientFrames"],
                    "entity_interval_ms_p50": pct(fr["intervals"][-k:], 50) if k > 0 else None,
                    "entity_interval_ms_p95": pct(fr["intervals"][-k:], 95) if k > 0 else None,
                    "entity_script_ms_p50": pct(fr["scriptMs"][-k:], 50) if k > 0 else None,
                    "entity_script_ms_p95": pct(fr["scriptMs"][-k:], 95) if k > 0 else None})
    else:
        out["entity"] = "absent: window.__nsfPresence"
    return out


def heap_after_transitions(page, cdp, n=200, gap=30):
    """DOM nodes, listeners and heap after a forced garbage collection, before and after `n` voice reports 30 ms
    apart (the page's real `nsf:voice` input; each report that changes the voice state asks for a new scene)."""
    h0 = metrics(cdp, gc=True)
    t0 = page.evaluate("window.__nsfPresence ? window.__nsfPresence.stats().transitions : null")
    dom0 = page.evaluate("document.querySelectorAll('*').length")
    page.evaluate(VOICE_STORM_JS, [n, gap])
    page.wait_for_timeout(2500)
    h1 = metrics(cdp, gc=True)
    t1 = page.evaluate("window.__nsfPresence ? window.__nsfPresence.stats().transitions : null")
    return {"reports": n, "scene_commits": (t1 - t0) if t0 is not None else None,
            "heap_before_kb": round(h0["JSHeapUsedSize"] / 1024, 1), "heap_after_kb": round(h1["JSHeapUsedSize"] / 1024, 1),
            "heap_delta_kb": round((h1["JSHeapUsedSize"] - h0["JSHeapUsedSize"]) / 1024, 1),
            "dom_nodes_before": int(h0["Nodes"]), "dom_nodes_after": int(h1["Nodes"]),
            "document_elements_before": dom0, "document_elements_after": page.evaluate("document.querySelectorAll('*').length"),
            "listeners_before": int(h0["JSEventListeners"]), "listeners_after": int(h1["JSEventListeners"])}


def frames_pass(browser, device, work: Path, gaps):
    """At 1x and 4x CPU throttle, each on a fresh individual: at rest (10 s; requests counted), in continuous motion
    (a run held at Reading, 5 s), during a transition (Reading let go to Verifying, 2.5 s), then the heap after 200
    transitions."""
    out = {}
    for rate in (1, 4):
        gates = Gates().install()
        gates.hold("reading", "evaluating")
        try:
            with opened(browser, device, work / f"{device}-frames-x{rate}", gates) as (site, page):
                cdp = page.context.new_cdp_session(page)
                cdp.send("Performance.enable")
                page.wait_for_timeout(4000)
                cdp.send("Emulation.setCPUThrottlingRate", {"rate": rate})
                requests = []
                page.on("request", lambda r: requests.append(r.url))
                page.wait_for_timeout(1000)
                requests.clear()
                rest = sample_frames(page, cdp, 10)
                rest["requests_in_10s"] = len(requests)
                type_question(page, QUESTION, delay=0)
                page.wait_for_timeout(300)
                submit(page)
                gates.reached["reading"].wait(30)
                wait_activity(page, ("reading",), 15)
                page.wait_for_timeout(1500)
                motion = sample_frames(page, cdp, 5)
                motion["activity"] = entity_attr(page, "activity")
                transition = sample_frames(page, cdp, 2.5, during=lambda p: gates.release("reading"))
                transition["to_activity"] = entity_attr(page, "activity")
                gates.release()
                wait_until(lambda: finished(page, DEVICES[device]["app"]), 60)
                page.wait_for_timeout(1000)
                heap = heap_after_transitions(page, cdp)
                cdp.send("Emulation.setCPUThrottlingRate", {"rate": 1})
                cdp.detach()
                out[f"x{rate}"] = {"rest_10s": rest, "motion_5s": motion, "transition_2_5s": transition,
                                   "transitions_200": heap}
                log(f"  {device} x{rate}: rest {rest['raf_interval_ms_p95']} ms p95, long>33 {rest['long_frames_over_33ms']}"
                    f"; motion {motion['raf_interval_ms_p95']} ms p95; heap delta {heap['heap_delta_kb']} KB; "
                    f"requests {rest['requests_in_10s']}")
        finally:
            gates.uninstall()
    return out


# ---- parts e and f: layout while an answer arrives, and responsiveness ----------------------------------------------
def answer_pass(browser, device, work: Path, parts, gaps):
    """A question typed and sent with Enter on a fresh individual, the run at its natural pace, until the report is
    shown. e: layout shifts (PerformanceObserver) from Enter to the report, and how far the entity's box moved. f:
    Enter to the first visible change anywhere (a MutationObserver outside the entity, then the next frame), and to the
    entity's first changed frame and its new state."""
    app = DEVICES[device]["app"]
    out = {}
    with opened(browser, device, work / f"{device}-answer") as (site, page):
        page.wait_for_timeout(2500)
        missing = probe(page)
        page.evaluate(SAMPLER_JS, ENTITY)
        type_question(page, QUESTION)
        page.wait_for_timeout(3000)            # the typing's own motion has faded
        page.evaluate("window.__livingSampler.start()")
        page.wait_for_timeout(1200)
        box0 = page.evaluate("s => { const v = document.querySelector(s); const r = v && v.querySelector('svg')"
                             "?.getBoundingClientRect(); return r ? [r.x, r.y, r.width, r.height] : null; }", ENTITY)
        box = ask_box(page)
        if box is not None:
            box.evaluate("e => { window.__living.askRoot = e.closest('.ask-composer') || e.closest('form') || e.parentElement; }")
        page.evaluate("window.__living.muts = []; window.__living.watch = true;")
        before_act = entity_attr(page, "activity")
        submit(page)
        t_wall = time.monotonic()
        done = wait_until(lambda: finished(page, app), 60, 0.05)
        seconds_to_answer = round(time.monotonic() - t_wall, 1) if done else None
        answered = now_ms(page)
        page.wait_for_timeout(800)
        before_open = now_ms(page)
        opened_by = open_report(page, app)
        page.wait_for_timeout(1000)
        end = now_ms(page)
        page.evaluate("window.__livingSampler.stop()")
        frames = page.evaluate("window.__livingSampler.take()")
        living = page.evaluate("({keys: window.__living.keys, muts: window.__living.muts, shifts: window.__living.shifts,"
                               " noShift: window.__living.noShift || null})")
        box1 = page.evaluate("s => { const v = document.querySelector(s); const r = v && v.querySelector('svg')"
                             "?.getBoundingClientRect(); return r ? [r.x, r.y, r.width, r.height] : null; }", ENTITY)
    t_enter = living["keys"][-1] if living["keys"] else None
    if t_enter is None:
        gaps.append(f"answer {device}: the Enter key was not seen by the page")
        return out
    if "layout" in parts:
        def shifts_in(t0, t1):
            got = [s for s in living["shifts"] if t0 <= s["t"] <= t1]
            big = max(got, key=lambda s: s["v"], default=None)
            return {"cls_without_recent_input": round(sum(s["v"] for s in got if not s["recent"]), 4),
                    "cls_all_shifts": round(sum(s["v"] for s in got), 4), "shifts": len(got),
                    "largest_shift": round(big["v"], 4) if big else 0.0,
                    "largest_shift_sources": big["sources"] if big else []}

        def box_moves(t0, t1):
            boxes = [f["box"] for f in frames if f.get("box") and t0 <= f["ts"] <= t1]
            if not box0:
                return {"entity_box": "absent: no svg under " + ENTITY}
            return {"entity_box_moved_px_max": rnd(max((math.hypot(b[0] - box0[0], b[1] - box0[1]) for b in boxes),
                                                       default=0.0)),
                    "entity_box_size_change_px_max": rnd(max((abs(b[2] - box0[2]) for b in boxes), default=0.0))}
        # while the answer arrives (Enter to the run's end, on the page where it was asked), then while its report
        # is opened (a click: those shifts follow input and are excluded from the first CLS figure by definition)
        out["layout"] = {
            "answer_arriving": {**shifts_in(t_enter, answered), **box_moves(t_enter, answered)},
            "opening_report": {**shifts_in(before_open, end), **box_moves(before_open, end)},
            "entity_box_moved_px_at_report": rnd(math.hypot(box1[0] - box0[0], box1[1] - box0[1]))
            if box0 and box1 else None,
            "seconds_enter_to_answer": seconds_to_answer, "report_opened_by": opened_by,
            "observer": living["noShift"] or "layout-shift"}
    if "responsiveness" in parts:
        mut = next((m for m in living["muts"] if m["t"] >= t_enter), None)
        frame_after = next((f for f in frames if mut and f["ts"] >= mut["t"]), None)
        away = next((m for m in living["muts"] if m["t"] >= t_enter and not m.get("ask")), None)
        frame_away = next((f for f in frames if away and f["ts"] >= away["t"]), None)
        pre = [f["disp"] for f in frames if t_enter - 1000 <= f["ts"] < t_enter and f["disp"] is not None]
        threshold = max(0.5, 1.5 * max(pre)) if pre else 0.5
        moved = next((f for f in frames if f["ts"] >= t_enter and ((f["disp"] or 0) > threshold or f["slots"])), None)
        state = next((f for f in frames if f["ts"] >= t_enter and (f["act"] != before_act or f.get("commit"))), None)
        out["responsiveness"] = {
            "ms_enter_to_first_visible_change": rnd(frame_after["ts"] - t_enter) if frame_after else None,
            "first_change": mut["what"] if mut else None,
            "first_change_in_ask_box": bool(mut and mut.get("ask")),
            "ms_enter_to_first_visible_change_outside_ask_box":
                rnd(frame_away["ts"] - t_enter) if frame_away else None,
            "first_change_outside_ask_box": away["what"] if away else None,
            "ms_enter_to_entity_first_changed_frame": rnd(moved["ts"] - t_enter) if moved else None,
            "ms_enter_to_entity_new_state": rnd(state["ts"] - t_enter) if state else None,
            "entity_new_state": state["act"] if state else None, "threshold_units": rnd(threshold, 2),
            "probe": missing or "present"}
    log(f"  {device} answer: {out}")
    return out


# ---- the run --------------------------------------------------------------------------------------------------------
def git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:  # noqa: BLE001
        return None


def provenance():
    """What produced the numbers: whether the product, the scripts or the tests differ from the commit recorded
    (`tree_dirty`, with the paths), the hash of this script as it ran, and whether it equals the committed one."""
    import hashlib
    dirty = [line[3:] for line in (git("status", "--porcelain", "--", "src", "scripts", "tests") or "").splitlines()
             if line.strip()]
    ran = Path(__file__).resolve()
    sha = hashlib.sha256(ran.read_bytes()).hexdigest()
    committed = None
    try:
        blob = subprocess.run(["git", "show", f"HEAD:{ran.relative_to(ROOT)}"], cwd=ROOT, capture_output=True,
                              timeout=30)
        committed = blob.returncode == 0 and hashlib.sha256(blob.stdout).hexdigest() == sha
    except Exception:  # noqa: BLE001
        pass
    return {"tree_dirty": bool(dirty), "dirty_paths": dirty, "script_sha256": sha, "script_matches_commit": committed}


def host_facts(browser):
    mem = None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                mem = round(int(line.split()[1]) / 2 ** 20, 1)
    except OSError:
        pass
    from importlib.metadata import version
    pw_version = version("playwright")
    return {"machine": platform.machine(), "system": f"{platform.system()} {platform.release()}",
            "cpus": os.cpu_count(), "memory_gb": mem, "python": platform.python_version(),
            "playwright": pw_version, "chromium": browser.version, "headless": True, "note": HOST_NOTE}


def parse_only(value):
    if not value:
        return list(PARTS)
    out = []
    for word in value.split(","):
        word = word.strip().lower()
        name = LETTERS.get(word, word)
        if name not in PARTS:
            raise SystemExit(f"--only: unknown part {word!r}; parts are {', '.join(PARTS)} (or the letters a-h)")
        out.append(name)
    return out


def run(out: Path, label: str, parts, devices, keep_raw=None):
    from playwright.sync_api import sync_playwright
    base = Path("/tmp/claude-1000") if Path("/tmp/claude-1000").is_dir() else None
    work = Path(tempfile.mkdtemp(prefix="lv-", dir=base))
    isolate(work / "env")
    out.mkdir(parents=True, exist_ok=True)
    gaps = []
    started = time.time()
    result = {"schema": SCHEMA, "label": label, "measured_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
              "commit": git("rev-parse", "HEAD"), **provenance(),
              "parts": parts, "devices": {d: DEVICES[d] for d in devices}, "gaps": gaps}
    try:
        with sync_playwright() as pw:
            browser = chromium(pw)
            result["host"] = host_facts(browser)
            for device in devices:
                log(f"== {device}")
                if {"census", "a11y", "pictures"} & set(parts):
                    states = states_pass(browser, device, work, out, parts, gaps)
                    if "census" in parts:
                        result.setdefault("census", {})[device] = states["census"]
                    if "a11y" in parts:
                        result.setdefault("a11y", {})[device] = states["a11y"]
                    if "pictures" in parts:
                        result.setdefault("pictures", {})[device] = states["pictures"]
                    result.setdefault("states_notes", {})[device] = {
                        k: v for k, v in states.items() if k not in ("census", "a11y", "pictures")}
                if "vocabulary" in parts:
                    result.setdefault("vocabulary", {})[device] = vocabulary_pass(browser, device, work, gaps)
                if "transitions" in parts:
                    result.setdefault("transitions", {})[device] = transitions_pass(browser, device, work, gaps)
                if "frames" in parts:
                    result.setdefault("frames", {})[device] = frames_pass(browser, device, work, gaps)
                if {"layout", "responsiveness"} & set(parts):
                    answer = answer_pass(browser, device, work, parts, gaps)
                    for key in ("layout", "responsiveness"):
                        if key in answer:
                            result.setdefault(key, {})[device] = answer[key]
                if "pictures" in parts:
                    result.setdefault("recordings", {})[device] = recordings_pass(browser, device, work, out, gaps)
            browser.close()
    finally:
        result["seconds"] = round(time.time() - started)
        (out / "measure.json").write_text(json.dumps(result, indent=1, sort_keys=False) + "\n")
        if keep_raw:
            shutil.copytree(work, keep_raw, dirs_exist_ok=True)
        shutil.rmtree(work, ignore_errors=True)
    log(f"wrote {out / 'measure.json'} in {result['seconds']} s; {len(gaps)} gap(s)")
    for g in gaps:
        log("  gap: " + g)
    return result


# ---- --compare ------------------------------------------------------------------------------------------------------
SKIP_KEYS = {"schema", "label", "measured_at", "commit", "host", "parts", "devices", "gaps", "pictures", "recordings",
             "seconds", "tree_dirty", "dirty_paths", "script_sha256", "script_matches_commit",
             "remeasured"}   # remeasured: the note on a column re-measured later (BASELINE.md)


def flatten(value, prefix=""):
    """Every number (and true/false, as 1/0) of a measure.json, by its dotted path; lists of changes are keyed by
    their `change` label, other lists by position."""
    out = {}
    if isinstance(value, dict):
        for k, v in value.items():
            if not prefix and k in SKIP_KEYS:
                continue
            out.update(flatten(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            key = v.get("change") if isinstance(v, dict) and isinstance(v.get("change"), str) else str(i)
            out.update(flatten(v, f"{prefix}[{key}]"))
    elif isinstance(value, bool):
        out[prefix] = int(value)
    elif isinstance(value, (int, float)) and not (isinstance(value, float) and math.isnan(value)):
        out[prefix] = value
    return out


def flatten_text(value, prefix=""):
    """Every text of a measure.json (compositions, entity names and live text, slot names, shift sources...) by its
    dotted path, keyed as flatten() keys numbers; a list of texts is one value, its items joined by ", " ("(none)"
    when empty)."""
    out = {}
    if isinstance(value, dict):
        for k, v in value.items():
            if not prefix and k in SKIP_KEYS:
                continue
            out.update(flatten_text(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(value, list):
        if all(isinstance(v, str) for v in value):
            out[prefix] = ", ".join(value) if value else "(none)"
        else:
            for i, v in enumerate(value):
                key = v.get("change") if isinstance(v, dict) and isinstance(v.get("change"), str) else str(i)
                out.update(flatten_text(v, f"{prefix}[{key}]"))
    elif isinstance(value, str):
        out[prefix] = value
    return out


def compare_text(a: dict, b: dict):
    """[(key, a, b)] for every text that differs between the two files; a text missing on one side is None."""
    ta, tb = flatten_text(a), flatten_text(b)
    return [(k, ta.get(k), tb.get(k)) for k in sorted(set(ta) | set(tb)) if ta.get(k) != tb.get(k)]


def compare(a: dict, b: dict):
    """[(key, a, b, change, change in %)] for every number in either file; a number missing on one side is None."""
    fa, fb = flatten(a), flatten(b)
    rows = []
    for key in sorted(set(fa) | set(fb)):
        va, vb = fa.get(key), fb.get(key)
        delta = None if va is None or vb is None else round(vb - va, 4)
        rel = None if delta is None or va == 0 else round(100 * delta / abs(va), 1)
        rows.append((key, va, vb, delta, rel))
    return rows


def compare_table(a: dict, b: dict) -> str:
    rows = compare(a, b)
    fmt = (lambda v: "absent" if v is None else (f"{v:g}" if isinstance(v, (int, float)) else str(v)))
    head = ("measure", f"{a.get('label', 'a')}", f"{b.get('label', 'b')}", "change", "change %")
    table = [head] + [(k, fmt(va), fmt(vb), "" if d is None else f"{d:+g}", "" if r is None else f"{r:+g}%")
                      for k, va, vb, d, r in rows]
    widths = [max(len(r[i]) for r in table) for i in range(5)]
    lines = ["  ".join(c.ljust(w) if i == 0 else c.rjust(w) for i, (c, w) in enumerate(zip(r, widths)))
             for r in table]
    lines.insert(1, "  ".join("-" * w for w in widths))
    texts = compare_text(a, b)
    if texts:
        lines += ["", f"texts that differ ({head[1]} -> {head[2]}):"]
        lines += [f"{k}: {fmt(va)} -> {fmt(vb)}" for k, va, vb in texts]
    changed = sum(1 for r in rows if r[3] not in (None, 0))
    lines.append(f"{len(rows)} numbers; {changed} changed; "
                 f"{sum(1 for r in rows if r[1] is None or r[2] is None)} present on one side only; "
                 f"{len(texts)} texts differ")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, help="folder for measure.json, pictures/ and recordings/")
    ap.add_argument("--label", default="before", help="before, after or any text (stored in measure.json)")
    ap.add_argument("--only", help="comma-separated parts: " + ", ".join(PARTS) + " (or the letters a-h)")
    ap.add_argument("--devices", default="console,tablet,phone", help="comma-separated: console, tablet, phone")
    ap.add_argument("--keep-raw", type=Path, help="copy the scratch folder (raw captures, frames) here")
    ap.add_argument("--compare", nargs=2, type=Path, metavar=("A", "B"),
                    help="print every number of two measure.json files with its change, then every text that "
                         "differs, and stop")
    args = ap.parse_args(argv)
    if args.compare:
        a, b = (json.loads(p.read_text()) for p in args.compare)
        print(compare_table(a, b))
        return 0
    if not args.out:
        ap.error("--out is required (or --compare A B)")
    devices = [d.strip() for d in args.devices.split(",") if d.strip()]
    unknown = [d for d in devices if d not in DEVICES]
    if unknown:
        ap.error(f"--devices: unknown {unknown}; devices are {', '.join(DEVICES)}")
    run(args.out, args.label, parse_only(args.only), devices, args.keep_raw)
    return 0


if __name__ == "__main__":
    sys.exit(main())
