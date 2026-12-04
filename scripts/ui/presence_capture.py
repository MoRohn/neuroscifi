#!/usr/bin/env python3
"""Project PRESENCE visual baseline: screenshots of today's console and Pocket, and the idle census of their landing
views, at the directive's eight viewports, in light and dark, in Chromium and WebKit.

    PYTHONPATH=src python scripts/ui/presence_capture.py [--only PART[,PART...]] [--out DIR] [--raw DIR]
        [--census FILE] [--browsers chromium,webkit] [--census-only] [--check FILE] [--scratch DIR] [--commit SHA]

Parts (`--only`): console (overview, research and its open report, voice, artifacts, knowledge, autonomy, phones),
offline (the console after its server stopped), pocket (unpaired, paired, a question waiting in the outbox) and
curate (encode the chosen raw captures into `--out` as presence-before-<app>-<view>-<w>x<h>-<theme>.webp).
`--census-only` visits only the landing views (console #overview, Pocket paired and unpaired) and takes no
screenshots; with `--check FILE` the counts are compared with an earlier census and any difference fails the run.

The census holds two methods (tests/e2e/census.py): `census` is the first-screen count of package 1B, unchanged;
`census_two` (package 1D) adds count (ii), the whole idle document, beside count (i), with containers counted by role
and visible boundary, the visually hidden words (g) and the controls behind closed disclosures (h), judged against
docs/ui/feature-parity.json. `--commit` names the measured tree when it is not a git checkout (a `git archive` copy).

`--browsers` lists the engines (default: `NSF_E2E_BROWSERS`, else chromium; ADR-107). Chromium launches on the host;
WebKit connects to `NSF_WEBKIT_WS` (scripts/ui/webkit_runtime.sh) when it is set and launches natively otherwise. A
listed engine that cannot start fails the capture with its reason, before any server starts.

Everything runs in this process on 127.0.0.1 with free ports, with XDG_CONFIG_HOME, XDG_DATA_HOME, XDG_STATE_HOME,
XDG_RUNTIME_DIR and NSF_SEARCH_KEY_DIR pointed into a scratch folder, and no network: the console is the README
screenshots' research console (offline FixtureWeb `.example` pages, a corpus provider and a deterministic
OpenAI-compatible stand-in for the model; scripts/ui/readme_screenshots.py), with one finished research question, its
proposed knowledge item accepted, small synthetic files in "Made and kept" and the voice view on in-process scripted
speech engines; Pocket is the e2e bridge and Spark (tests/e2e/test_pocket_research_e2e.py). All of that content is
simulated. The offline state stops a real second console server over the same database; the outbox state emulates
the device going offline in the browser while the bridge refuses every request (simulated network loss).

Every capture passes the README script's leak check (no host path, host name, loopback address, e-mail address or
long hex id in the visible text). Contexts emulate reduced motion, UTC and en-US, at device scale factor 1; touch is
on at widths up to 1180 px. One browser runs at a time, and each launch waits until at least 20 GB of memory is free.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VIEWPORTS = [(320, 568), (390, 844), (430, 932), (820, 1180), (1180, 820), (1440, 900), (1920, 1080), (2560, 1440)]
THEMES = ("light", "dark")
BROWSERS = ("chromium", "webkit")
PARTS = ("console", "offline", "pocket", "curate")
CONSOLE_VIEWS = ("overview", "research", "research-report", "voice", "artifacts", "knowledge", "autonomy", "phones")
TOUCH_MAX = 1180                     # widths up to this are phones and tablets: touch, coarse pointer
MIN_FREE_GB = 20
OFFLINE_TOKEN = "presence-offline-token-" + "o" * 26
# The landing view's sections, for the census's `hidden` words and closed disclosures (PRESENCE_ARCHITECTURE.md §11):
# the console's header and Overview (since package 3B there is no sidebar: the menu is closed at rest); Pocket's whole
# page.
LANDING = {"console": "body > header, #overview, body > footer",
           "pocket": "body > header, #main > *, body > footer"}
# the open report's card at the top, below the bars that stick across the top: the header, and on phones and tablets
# the entity's band beside a Workspace page (#stageAdjacent)
REPORT_TOP_JS = """() => { const r = document.querySelector('#report'), card = r.closest('.card') ?? r;
  const over = Math.max(0, ...[...document.querySelectorAll('body > header, #stageAdjacent')].map((bar) => {
    const box = bar.getBoundingClientRect(), cs = getComputedStyle(bar);
    return /sticky|fixed/.test(cs.position) && box.width > innerWidth / 2 ? (parseFloat(cs.top) || 0) + box.height : 0; }));
  window.scrollTo(0, card.getBoundingClientRect().top + scrollY - over - 16); }"""
# Masks for the image only, undone after each capture (so a later census counts the page as served): the console's
# instance id and Pocket's hand-off code (`rules`), key fingerprints, artifact ids and the scratch instance's UUID.
MASK_JS = r"""(rules) => {
  const undo = window.__presenceUndo = [];
  const swap = (n, t) => { if (t !== n.textContent) { undo.push([n, n.textContent]); n.textContent = t; } };
  const texts = root => { const out = [], w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) out.push(n); return out; };
  for (const [sel, text] of rules) for (const el of document.querySelectorAll(sel)) {
    const nodes = texts(el);
    if (nodes.some(n => n.textContent.trim())) nodes.forEach((n, i) => swap(n, i ? '' : text));
  }
  const dots = '\u2022\u2022\u2022\u2022', masked = [dots, dots, dots, dots].join('-');
  for (const n of texts(document.body))
    swap(n, n.textContent.replace(/\b[0-9A-F]{4}(?:-[0-9A-F]{3,4}){3,}\b/g, masked)
      .replace(/artifact-[0-9a-f]{32}/g, 'ID')
      .replace(/\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/g, 'demo'));
  document.activeElement?.blur?.();
}"""
UNMASK_JS = "() => { for (const [n, t] of (window.__presenceUndo || []).reverse()) n.textContent = t; }"
DEFAULT_OUT = ROOT / "docs" / "ui" / "gallery"
DEFAULT_RAW = ROOT / ".omc" / "research" / "presence" / "baseline"
DEFAULT_CENSUS = ROOT / "docs" / "presence-project" / "baseline" / "census.json"
# The curated before-images (at most 40): app, view, viewport, theme. Desktop, tablet portrait and landscape and
# phone; both themes; today's landing (Presence), research (Workspace), management views (Control) and voice.
CURATED = [
    ("console", "overview", 1440, 900, "light"), ("console", "overview", 1440, 900, "dark"),
    ("console", "overview", 820, 1180, "light"), ("console", "overview", 820, 1180, "dark"),
    ("console", "overview", 1180, 820, "light"), ("console", "overview", 1180, 820, "dark"),
    ("console", "overview", 390, 844, "light"), ("console", "overview", 390, 844, "dark"),
    ("console", "overview", 320, 568, "light"), ("console", "overview", 1920, 1080, "light"),
    ("console", "overview", 2560, 1440, "dark"),
    ("console", "research-report", 1440, 900, "light"), ("console", "research-report", 1440, 900, "dark"),
    ("console", "research-report", 820, 1180, "light"), ("console", "research-report", 390, 844, "light"),
    ("console", "research", 390, 844, "dark"),
    ("console", "voice", 1440, 900, "light"), ("console", "voice", 1440, 900, "dark"),
    ("console", "voice", 1180, 820, "light"), ("console", "voice", 390, 844, "dark"),
    ("console", "artifacts", 1440, 900, "light"), ("console", "artifacts", 1440, 900, "dark"),
    ("console", "knowledge", 1440, 900, "light"), ("console", "knowledge", 390, 844, "dark"),
    ("console", "autonomy", 1440, 900, "light"), ("console", "autonomy", 820, 1180, "dark"),
    ("console", "phones", 1440, 900, "light"),
    ("console", "offline", 1440, 900, "light"), ("console", "offline", 390, 844, "dark"),
    ("pocket", "paired", 390, 844, "light"), ("pocket", "paired", 390, 844, "dark"),
    ("pocket", "paired", 820, 1180, "light"), ("pocket", "paired", 820, 1180, "dark"),
    ("pocket", "paired", 320, 568, "light"), ("pocket", "paired", 1440, 900, "dark"),
    ("pocket", "unpaired", 390, 844, "light"), ("pocket", "unpaired", 390, 844, "dark"),
    ("pocket", "outbox", 390, 844, "light"), ("pocket", "outbox", 1180, 820, "dark"),
]


def scratch_env(folder: Path):
    """Point every per-user folder the product might read or write into `folder` (never the owner's real ones)."""
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR", "NSF_SEARCH_KEY_DIR"):
        path = folder / name.lower()
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.environ[name] = str(path)


def wait_for_memory(min_gb=MIN_FREE_GB, patience=1800):
    """Block until MemAvailable is at least `min_gb` (other agents share this machine), or give up after `patience` s."""
    deadline = time.monotonic() + patience
    while True:
        with open("/proc/meminfo") as f:
            free = next(int(line.split()[1]) for line in f if line.startswith("MemAvailable:")) / 2 ** 20
        if free >= min_gb:
            return free
        if time.monotonic() > deadline:
            raise RuntimeError(f"only {free:.0f} GB of memory free after waiting {patience} s; not launching a browser")
        print(f"  {free:.0f} GB free, waiting for {min_gb} GB before launching a browser")
        time.sleep(30)


def launch(pw, name):
    if name == "chromium":
        exe = os.environ.get("NSF_CHROMIUM") or ("/usr/bin/chromium" if Path("/usr/bin/chromium").exists() else None)
        return pw.chromium.launch(executable_path=exe, channel=None if exe else "chromium")
    endpoint = os.environ.get("NSF_WEBKIT_WS")
    return pw.webkit.connect(endpoint, timeout=30_000) if endpoint else pw.webkit.launch()


def listed_browsers(value):
    """The engines `--browsers` (or NSF_E2E_BROWSERS) names, in order, without repeats; blank means chromium."""
    names = list(dict.fromkeys(n.strip().lower() for n in (value or "").split(",") if n.strip())) or ["chromium"]
    unknown = [n for n in names if n not in BROWSERS]
    if unknown:
        raise SystemExit(f"--browsers names an engine this capture cannot run: {', '.join(unknown)} "
                         f"(allowed: {', '.join(BROWSERS)})")
    return names


def cannot_start(name, error):
    hint = (" WebKit runs from Playwright's container: start it with scripts/ui/webkit_runtime.sh start and set "
            "NSF_WEBKIT_WS to the address `scripts/ui/webkit_runtime.sh endpoint` prints."
            if name == "webkit" else "")
    return f"{name} cannot start, so the capture stops: {plain_reason(error)}{hint}"


def git_commit():
    try:
        return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                              timeout=30, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def plain_reason(error: Exception) -> str:
    """A launch error as one line (Playwright's boxed dependency message flattened)."""
    text = re.sub(r"[║╔╗╚╝═]+", " ", str(error))
    return re.sub(r"\s+", " ", text).strip()[:400]


def new_context(browser, width, height, theme):
    touch = width <= TOUCH_MAX
    return browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1, color_scheme=theme,
                               reduced_motion="reduce", timezone_id="UTC", locale="en-US",
                               **({"has_touch": True, "is_mobile": True} if touch else {}))


def groups():
    """The viewports split by pointer: one browser context serves each group (touch cannot change in a context)."""
    return [[v for v in VIEWPORTS if v[0] <= TOUCH_MAX], [v for v in VIEWPORTS if v[0] > TOUCH_MAX]]


class Run:
    """One capture run: the servers, the output folders and what was counted."""

    def __init__(self, args, scratch):
        import readme_screenshots as rs
        self.rs, self.args, self.scratch = rs, args, scratch
        self.shots = not args.census_only
        self.census = {f"{w}x{h}": {} for w, h in VIEWPORTS}
        self.census_two = {f"{w}x{h}": {} for w, h in VIEWPORTS}
        self.browsers = {}
        self.written = []

    # ---- servers -------------------------------------------------------------------------------------------------
    def start_console(self):
        from neuroscifi.voice.hub import VoiceHub
        from test_voice_e2e import _ScriptedEngines
        rs = self.rs
        folder = self.scratch / "console"
        folder.mkdir()
        self.model, key = rs.start_model(folder)
        self.research = rs.research_console(folder, self.model, key)
        self.hub = VoiceHub(self.research.path, engines_factory=_ScriptedEngines)
        self.research.server.voice_hub = self.hub
        self.seed_artifacts()
        self.prepared = False

    def seed_artifacts(self):
        """The README script's small synthetic files (no real person's data), added as `nsf artifact add`, `relate`
        and `make` do."""
        from test_console_artifacts_e2e import wav_bytes
        from neuroscifi.artifacts import produce, relate_cli, store as astore
        rs, now = self.rs, time.time()
        with closing(rs.store.open_existing(self.research.path)) as db:
            table = astore.add(db, rs.VISITORS_CSV, name="visitors-2025.csv", now=now).id
            report = astore.add(db, rs.VISITORS_MD, name="visitors-report.md", now=now).id
            astore.add(db, rs.bars_png(rs.VISITORS), name="visitors-chart.png", now=now)
            astore.add(db, wav_bytes(), name="tone.wav", now=now)
            astore.add(db, rs.macro_xlsx(), name="budget.xlsx", now=now)
            relate_cli.relate(db, report, table, now=now)
            produce.produce(db, "compare visitors by month", [table], now=now)

    def prepare_console(self, browser):
        """Once per run: web access on, the Zephyr question researched to a finished report, and the knowledge item it
        proposed accepted (so the entity is not waiting on the owner)."""
        if self.prepared:
            return
        rs, tcr = self.rs, self.rs.tcr
        ctx = new_context(browser, 1440, 900, "light")
        page = ctx.new_page()
        page.goto(self.research.url)
        rs.console_go(page, "research", "Research")
        tcr.enable_web(page)
        tcr.ask(page, tcr.QUESTION, "fact_verification")
        tcr.finish(page)
        rs.accept_questions(page)
        rs.console_go(page, "research", "Research")
        rs.wait_activity(page, "idle", 180_000)   # "Finished" fades: every capture shows the idle entity
        ctx.close()
        self.prepared = True

    def start_pocket(self):
        import test_pocket_research_e2e as tpr
        folder = self.scratch / "pocket"
        folder.mkdir()
        self.spark = tpr.Spark(folder, delay=0.0)

    def close(self):
        for name, stop in (("spark", lambda s: s.close()), ("research", lambda r: r.close()),
                           ("hub", lambda h: h.close()), ("model", lambda m: m.stop())):
            if hasattr(self, name):
                stop(getattr(self, name))

    # ---- helpers -------------------------------------------------------------------------------------------------
    def record(self, w, h, app, browser, theme, page):
        from census import census, census_two, inventory_rows
        kind = app.split("-")[0]
        rows = inventory_rows(kind)

        def both():
            return census(page), census_two(page, rows, LANDING[kind])
        counts, two = both()
        for _ in range(10):   # a count is kept once it repeats a second later
            page.wait_for_timeout(1000)
            again = both()
            if again == (counts, two):
                break
            counts, two = again
        else:
            raise RuntimeError(f"the census of {app} {w}x{h} {browser} {theme} did not settle")
        self.census[f"{w}x{h}"].setdefault(app, {}).setdefault(browser, {})[theme] = counts
        self.census_two[f"{w}x{h}"].setdefault(app, {}).setdefault(browser, {})[theme] = two
        print(f"  census {app} {w}x{h} {browser} {theme}: sum {counts['sum_abcd']}, words {counts['e_words']}, "
              f"coloured {counts['f_coloured']}; method 2: (i) {two['first_screen']['sum_abcd']}, "
              f"(ii) {two['document']['sum_abcd']}, (g) {two['g_hidden_words']['words']}, "
              f"(h) {two['h_closed_controls']['controls']}")

    def snap(self, page, browser, name):
        if not self.shots:
            return
        page.evaluate(MASK_JS, [["#instanceId", "demo"]] + self.rs.POCKET_MASK)
        folder = self.args.raw / browser
        folder.mkdir(parents=True, exist_ok=True)
        try:
            self.rs.snap(page, folder / f"{name}.png", f"{browser} {name}")
        finally:
            page.evaluate(UNMASK_JS)

    def steady(self, page, patience=20):
        """Wait until the visible text stays the same for two readings a second apart (late parts such as
        "Connecting…" have filled in), for at most `patience` seconds."""
        text = page.evaluate(self.rs.LEAK_JS)
        for _ in range(patience):
            page.wait_for_timeout(1000)
            now = page.evaluate(self.rs.LEAK_JS)
            if now == text:
                return
            text = now
        print("  the visible text kept changing; captured as it was")

    def resize(self, page, w, h):
        page.set_viewport_size({"width": w, "height": h})
        page.evaluate("window.scrollTo(0, 0)")
        page.mouse.move(0, 0)
        self.steady(page)

    # ---- console -------------------------------------------------------------------------------------------------
    def console_go(self, page, view):
        """Open a console page through the menu (tests/e2e/nav.py; the console has no sidebar since package 3B)."""
        from playwright.sync_api import expect
        import nav
        nav.go(page, view)
        expect(page.locator(f"#{view}")).to_be_visible()
        expect(page.locator(f"html[data-view='{view}'][data-inflight='0']")).to_have_count(1)
        expect(page.locator(f"#{view} [aria-busy='true']")).to_have_count(0)

    def open_report(self, page):
        from playwright.sync_api import expect
        tcr = self.rs.tcr
        if page.locator("#report .question").filter(has_text=tcr.QUESTION).count():
            return
        row = page.locator("#taskList tbody tr", has_text="Zephyr")
        row.get_by_role("button", name=re.compile("^Open research task")).click()
        expect(page.locator("#report .question")).to_have_text(tcr.QUESTION)
        expect(page.locator("html[data-inflight='0']")).to_have_count(1)

    def console(self, browser, bname, landing_only):
        from playwright.sync_api import expect
        for theme in THEMES:
            for group in groups():
                ctx = new_context(browser, *group[0], theme)
                page = ctx.new_page()
                page.goto(self.research.url)
                expect(page.locator("#h-presence")).to_be_visible()   # the landing page since package 3B
                for w, h in group:
                    page.set_viewport_size({"width": w, "height": h})
                    for view in (("overview",) if landing_only else CONSOLE_VIEWS):
                        self.console_go(page, view.split("-")[0])
                        if view.startswith("research"):
                            self.open_report(page)
                        if view == "voice":
                            expect(page.locator("#voice .nsfv")).to_be_visible()
                        self.resize(page, w, h)
                        if view == "research-report":
                            page.evaluate(REPORT_TOP_JS)
                            page.wait_for_timeout(400)
                        if view == "overview":
                            self.record(w, h, "console", bname, theme, page)
                        self.snap(page, bname, f"console-{view}-{w}x{h}-{theme}")
                ctx.close()

    def offline(self, browser, bname):
        """A second console server over the same database, really stopped: the page shows its one banner."""
        from playwright.sync_api import expect
        from neuroscifi.console.server import ConsoleServer
        for theme in THEMES:
            for group in groups():
                server = ConsoleServer(self.research.path, 0, token=OFFLINE_TOKEN)
                threading.Thread(target=server.serve_forever, daemon=True).start()
                ctx = new_context(browser, *group[0], theme)
                page = ctx.new_page()
                try:
                    page.goto(server.url)
                    self.console_go(page, "overview")
                    expect(page.locator("#h-overview")).to_be_visible()
                    expect(page.locator("html[data-view='overview'][data-inflight='0']")).to_have_count(1)
                finally:
                    server.shutdown()
                    server.server_close()
                page.locator("#refreshOverview").click()
                expect(page.locator("#offline")).to_be_visible()
                for w, h in group:
                    self.resize(page, w, h)
                    self.snap(page, bname, f"console-offline-{w}x{h}-{theme}")
                ctx.close()

    # ---- Pocket --------------------------------------------------------------------------------------------------
    def pocket(self, browser, bname, landing_only):
        import nav
        import test_pocket_outbox_e2e as tpo
        from conftest import pair
        from playwright.sync_api import expect
        rs, spark = self.rs, self.spark
        for theme in THEMES:
            for group in groups():
                ctx = new_context(browser, *group[0], theme)
                page = ctx.new_page()
                page.on("dialog", lambda d: d.accept())
                page.goto(spark.url)
                expect(page.locator(".nsf-presence svg.pc-svg").first).to_be_visible()
                expect(page.locator("#pairnudge")).to_be_visible()    # Presence, before pairing (package 3C)
                for w, h in group:
                    self.resize(page, w, h)
                    self.record(w, h, "pocket-unpaired", bname, theme, page)
                    self.snap(page, bname, f"pocket-unpaired-{w}x{h}-{theme}")
                spark.bridge.invite("test-only")
                pair(page)
                expect(page.locator("#voice")).not_to_have_attribute("hidden", "")
                expect(page.locator("#researchnow")).not_to_have_attribute("hidden", "")
                nav.go(page, "presence")                             # the paired start page, with its composer
                expect(page.locator("#researchform")).to_be_visible()
                expect(page.locator("#nodebody")).not_to_have_text(re.compile("Checking with your Spark"))
                rs.dismiss(page)
                for w, h in group:
                    self.resize(page, w, h)
                    self.record(w, h, "pocket", bname, theme, page)
                    self.snap(page, bname, f"pocket-paired-{w}x{h}-{theme}")
                if not landing_only:
                    try:
                        tpo.write_offline(page, spark, "How tall can an okapi grow?")
                        if nav.current(page) != "research":
                            nav.go(page, "research")
                        for w, h in group:
                            self.resize(page, w, h)
                            rs.scroll_to(page, "#researchoutbox", 12, under="header")
                            page.wait_for_timeout(300)
                            self.snap(page, bname, f"pocket-outbox-{w}x{h}-{theme}")
                    finally:
                        ctx.close()   # the waiting question is kept in this tab only: it goes with the context
                        spark.bridge.server.verify_request = lambda request, address: True
                else:
                    ctx.close()

    # ---- one browser ---------------------------------------------------------------------------------------------
    def browse(self, pw, bname, parts):
        print(f"{bname}: {wait_for_memory():.0f} GB free")
        try:
            browser = launch(pw, bname)
        except Exception as error:   # noqa: BLE001 - a listed engine that cannot start fails the capture (ADR-107)
            raise SystemExit(cannot_start(bname, error)) from None
        self.browsers[bname] = {"status": "captured", "version": browser.version}
        failures = []
        try:
            for part in ("console", "offline", "pocket"):
                if part not in parts:
                    continue
                try:
                    if part != "pocket":
                        self.prepare_console(browser)
                    if part == "console":
                        self.console(browser, bname, self.args.census_only)
                    elif part == "offline" and self.shots:
                        self.offline(browser, bname)
                    elif part == "pocket":
                        self.pocket(browser, bname, self.args.census_only)
                except Exception as error:   # noqa: BLE001 - one part failing in one browser is a finding
                    failures.append(f"{part}: {plain_reason(error)}")
                    print(f"{bname}: {part} failed: {failures[-1]}")
        finally:
            browser.close()
        if failures:
            self.browsers[bname] = {**self.browsers[bname], "status": "partly captured", "failures": failures}

    def census_document(self):
        for counts in self.census.values():
            for app in ("console", "pocket", "pocket-unpaired"):
                for bname, info in self.browsers.items():
                    if info["status"] != "captured" and bname not in counts.get(app, {}):
                        counts.setdefault(app, {})[bname] = {"status": info["status"],
                                                             "reason": info.get("reason") or info.get("failures")}
        return {
            "about": "Project PRESENCE idle census, the baseline before any change (plan AD-10, brief 1B). Counts are "
                     "of the visible viewport only, outside the entity; see tests/e2e/census.py for each definition. "
                     "Layout: census -> viewport -> app -> browser -> theme -> counts.",
            "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "landing": {"console": "#overview (today's landing), after the fixture research finished",
                        "pocket": "paired, top of the page, message bar dismissed",
                        "pocket-unpaired": "first visit, before pairing, top of the page"},
            "counts": {"a_navigation": "links and buttons inside nav or header",
                       "b_controls": "other visible controls",
                       "c_containers": "article, section, or bordered (>= 1 px) element with a background",
                       "d_headings": "h1-h6 and role=heading",
                       "sum_abcd": "a + b + c + d (the 50 % target)",
                       "e_words": "visible words outside the entity",
                       "f_coloured": "elements with a non-gray colour (RGB spread above 16)"},
            "simulated": "All content is fixture data: offline .example web pages, a deterministic stand-in for the "
                         "language model, synthetic files in Made and kept, scripted speech engines, a scratch Pocket "
                         "bridge and Spark. No real owner data. Pocket's outbox state emulates network loss.",
            "viewports": [f"{w}x{h}" for w, h in VIEWPORTS],
            "touch": f"has_touch and is_mobile at widths up to {TOUCH_MAX} px",
            "browsers": self.browsers,
            "census": self.census,
            "census_two": self.census_two_document(),
        }

    def census_two_document(self):
        from census import CENSUS_METHOD, INVENTORY
        return {
            "about": "Method 2 of the idle census (package 1D; PRESENCE_ARCHITECTURE.md §11, ADR-103), counted on the "
                     "same pages in the same state as `census`. Layout: census -> viewport -> app -> browser -> "
                     "theme -> {first_screen, document, g_hidden_words, h_closed_controls}. Compare method 2 with "
                     "method 2 only: its containers and words follow other rules than `census` (method 1).",
            "method": CENSUS_METHOD,
            "measured_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "commit": self.args.commit or git_commit(),
            "inventory": {"file": "docs/ui/feature-parity.json",
                          "sha256": hashlib.sha256(INVENTORY.read_bytes()).hexdigest()},
            "landing_sections": LANDING,
            "counts": {
                "first_screen": "count (i): a-f of what the viewport shows without scrolling",
                "document": "count (ii): a-f of everything reachable on the landing view by scrolling, without "
                            "activating anything",
                "c_containers": "role article, region, group, complementary, form, banner, contentinfo, main, "
                                "navigation, search or separator; or a non-inline box with a border, a shadow, or a "
                                "background other than what is behind it",
                "e_words": "words a person can see: not visually hidden (those are in g)",
                "g_hidden_words": "visually hidden words not under aria-hidden, and words of hidden elements in the "
                                  "landing sections; allowed only with an inventory row (skip link, live region, "
                                  "name of a visible element, heading) or, for hidden elements, a conditional `shows`",
                "h_closed_controls": "controls behind closed details, collapsed regions, closed dialogs or menus and "
                                     "hidden elements of the landing sections; matched when a row lists the control "
                                     "and names the disclosure",
            },
            "census": self.census_two,
        }


def curate(raw: Path, out: Path):
    magick = shutil.which("magick")
    if not magick:
        raise RuntimeError("curating needs ImageMagick (magick) to write WebP")
    out.mkdir(parents=True, exist_ok=True)
    written, missing = [], []
    for app, view, w, h, theme in CURATED:
        src = raw / "chromium" / f"{app}-{view}-{w}x{h}-{theme}.png"
        if not src.exists():
            missing.append(src.name)
            continue
        dst = out / f"presence-before-{app}-{view}-{w}x{h}-{theme}.webp"
        subprocess.run([magick, str(src), "-strip", "-quality", "82", "-define", "webp:method=6", str(dst)],
                       check=True, timeout=120)
        written.append(dst)
    if missing:
        raise RuntimeError(f"{len(missing)} curated captures are missing: {missing[:5]}")
    return written


def counts_only(doc):
    """census -> viewport -> app -> browser -> theme -> counts, without the entries of browsers that did not run."""
    return {vp: {app: {b: t for b, t in by.items() if "status" not in t} for app, by in apps.items()}
            for vp, apps in doc["census"].items()}


def compare(old, new):
    a, b = counts_only(old), counts_only(new)
    if "census_two" in old and "census_two" in new:   # method 2 as well, when both runs have it
        a = {"census": a, "census_two": old["census_two"]["census"]}
        b = {"census": b, "census_two": new["census_two"]["census"]}
        return [f"{key} {d}" for key in a for d in compare({"census": a[key]}, {"census": b[key]})]
    diffs = []
    for vp in sorted(set(a) | set(b)):
        for app in sorted(set(a.get(vp, {})) | set(b.get(vp, {}))):
            for br in sorted(set(a.get(vp, {}).get(app, {})) | set(b.get(vp, {}).get(app, {}))):
                x, y = a.get(vp, {}).get(app, {}).get(br), b.get(vp, {}).get(app, {}).get(br)
                if x != y:
                    diffs.append(f"{vp} {app} {br}: {x} != {y}")
    return diffs


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--only", default="", help="comma-separated subset of " + ",".join(PARTS))
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="curated WebP before-images")
    ap.add_argument("--raw", type=Path, default=DEFAULT_RAW, help="raw PNG captures (git ignores the default)")
    ap.add_argument("--census", type=Path, default=DEFAULT_CENSUS, help="where census.json is written")
    ap.add_argument("--browsers", default=os.environ.get("NSF_E2E_BROWSERS", "chromium"),
                    help="comma-separated engines (default: NSF_E2E_BROWSERS, else chromium); one that cannot start "
                         "fails the capture")
    ap.add_argument("--census-only", action="store_true", help="landing views only, no screenshots")
    ap.add_argument("--check", type=Path, help="an earlier census.json the counts must match exactly")
    ap.add_argument("--scratch", type=Path, help="parent of the temporary folder (servers, XDG folders)")
    ap.add_argument("--commit", help="the measured commit, recorded in census_two (default: git rev-parse HEAD)")
    a = ap.parse_args()
    browsers = listed_browsers(a.browsers)
    parts = set(filter(None, a.only.split(","))) or set(PARTS)
    if parts - set(PARTS):
        ap.error(f"unknown parts: {sorted(parts - set(PARTS))}")
    if a.census_only:
        parts = (parts & {"console", "pocket"}) or {"console", "pocket"}
    if a.scratch:
        a.scratch.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="nsf-presence-", dir=a.scratch))
    scratch_env(scratch / "home")
    # the product, the e2e helpers and the README script's fixtures, imported after the folders above are set
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts" / "ui"), str(ROOT / "tests" / "e2e"),
                    str(ROOT / "tests" / "inference")]
    from playwright.sync_api import sync_playwright

    doc = None
    try:
        if parts & {"console", "offline", "pocket"}:
            with sync_playwright() as pw:   # every listed engine must start before any server does
                for bname in browsers:
                    wait_for_memory()
                    try:
                        launch(pw, bname).close()
                    except Exception as error:   # noqa: BLE001 - its reason is the message
                        raise SystemExit(cannot_start(bname, error)) from None
            run = Run(a, scratch)
            try:
                if parts & {"console", "offline"}:
                    run.start_console()
                if "pocket" in parts:
                    run.start_pocket()
                with sync_playwright() as pw:
                    for bname in browsers:
                        run.browse(pw, bname, parts)
            finally:
                run.close()
            if {"console", "pocket"} <= parts:
                doc = run.census_document()
                a.census.parent.mkdir(parents=True, exist_ok=True)
                a.census.write_text(json.dumps(doc, indent=1) + "\n")
                print(f"wrote {a.census}")
        if "curate" in parts and not a.census_only:
            for path in curate(a.raw, a.out):
                print(f"{path.stat().st_size:>8}  {path}")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    if a.check:
        if doc is None:
            raise SystemExit("--check needs a census run (console and pocket)")
        diffs = compare(json.loads(a.check.read_text()), doc)
        print("census matches " + str(a.check) if not diffs else "census differs:\n  " + "\n  ".join(diffs))
        if diffs:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
