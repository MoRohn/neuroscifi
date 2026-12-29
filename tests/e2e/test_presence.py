"""Presence Cortex in a real Chromium under the real CSP (docs/presence/FEATURE_ACCEPTANCE.md).

Real app state: research tasks run on the console's embedded worker against an OFFLINE public web (FixtureWeb hosts +
CorpusProvider, the pattern of test_console_research.py). Two test-only sleeps (evaluating and synthesizing each take
1.5 s longer) keep fast stages visible to a human-speed observer; the pipeline itself is unchanged.
Voice scenarios (A, B, F) are EVENT-LEVEL: the page receives Lane V's `nsf:voice` events dispatched by the test, not
real microphone capture.
"""
from contextlib import closing
import json
import re
import threading
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect

import nav
from conftest import AXE, SHOTS, paced, pair
from neuroscifi.console.server import ConsoleServer
from neuroscifi.instance import store
from neuroscifi.webcortex import orchestrator, state
from neuroscifi.webcortex.fixtureweb import FixtureWeb
from neuroscifi.webcortex.providers.corpus import CorpusProvider

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOTS = ROOT / "docs" / "presence" / "snapshots"
TOKEN = "e2e-presence-token-" + "q" * 30
QUESTION = "Was the Zephyr compiler version 4.2.0 released?"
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
OKAPI = {("zoo-one.example", "/okapi"): ("Okapi in the wild", [
    "The okapi is a giraffid mammal native to the Ituri rainforest of the Congo basin.",
    "Okapi stripes help calves follow their mothers through dense forest."])}


def html(title, paragraphs):
    body = "".join(f"<p>{p}</p>" for p in paragraphs)
    return (f"<html><head><title>{title}</title><meta property='article:published_time' content='2026-11-04T10:00:00Z'>"
            f"</head><body><article><h1>{title}</h1>{body}</article></body></html>")


class Spark:
    def __init__(self, folder, delay=1.5):
        self.web = FixtureWeb().start()
        # `delay`: what a page read takes one after the other. The three Zephyr pages are read together under the
        # default read-ahead, so each waits longer and the reading stage lasts as long as it did (conftest.paced);
        # the okapi page is read alone
        for (host, path), page in PAGES.items():
            self.web.add(host, path, html(*page), delay=paced(delay, len(PAGES)))
        for (host, path), page in OKAPI.items():
            self.web.add(host, path, html(*page), delay=delay)
        results = [{"url": f"http://{h}{p}", "title": t, "snippet": " ".join(x)[:160]} for (h, p), (t, x) in
                   {**PAGES, **OKAPI}.items()]
        self.path = Path(folder) / "owner.sqlite"
        with closing(store.create(self.path, time.time())) as db:
            state.set_config(db, {"enabled": True, "autonomous": True, "min_domain_interval": 0.0}, time.time())
        self.server = ConsoleServer(self.path, 0, token=TOKEN, web_worker=True,
                                    worker_options={"fixture": self.web, "providers": [CorpusProvider(results)]})
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = self.server.url
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def submit(self, objective=QUESTION, origin="console"):
        with closing(store.connect(self.path)) as db:
            return orchestrator.submit(db, objective, time.time(), mode="fact_verification", origin=origin)

    def task(self, task_id):
        with closing(store.connect(self.path)) as db:
            return orchestrator.get(db, task_id)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.web.stop()


@pytest.fixture
def spark(tmp_path, monkeypatch):
    # test-only pacing of two fast stages (see module docstring); everything else is the real pipeline
    for name in ("evaluate", "synthesize"):
        original = getattr(orchestrator._Run, name)

        def slowed(self, *a, _original=original, **kw):
            time.sleep(1.5)
            return _original(self, *a, **kw)
        monkeypatch.setattr(orchestrator._Run, name, slowed)
    s = Spark(tmp_path)
    yield s
    s.close()


@pytest.fixture
def idle_spark(tmp_path):
    s = Spark(tmp_path, delay=0.0)
    yield s
    s.close()


RECORD = """() => {
  window.__seq = [];
  const root = document.querySelector('.nsf-presence');
  const push = () => { const last = window.__seq[window.__seq.length - 1];
    const now = [root.dataset.activity, root.dataset.concept, root.dataset.tier];
    if (!last || last[0] !== now[0] || last[1] !== now[1]) window.__seq.push([...now, Date.now()]); };
  push();
  new MutationObserver(push).observe(root, { attributes: true, attributeFilter: ['data-activity', 'data-concept'] });
}"""


def open_console(page, spark):
    page.goto(spark.url)
    # ready once the shell has placed its first page (after the header loaded): until then the console is locked, its
    # ask box hidden and the entity in the header, while the entity's own channel already says idle
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    expect(page.locator(".nsf-presence")).to_be_visible()
    expect(page.locator(".nsf-presence")).to_have_attribute("data-activity", re.compile("idle|resting"))


def voice(page, **detail):
    page.evaluate("d => dispatchEvent(new CustomEvent('nsf:voice', {detail: d}))", detail)


def stats(page):
    return page.evaluate("window.__nsfPresence.stats()")


def body_d(page):
    return page.evaluate("document.querySelector('.nsf-presence path[data-slot=body]').getAttribute('d')")


def stroke(page, slot="body"):
    return page.evaluate(f"getComputedStyle(document.querySelector('.nsf-presence path[data-slot={slot}]')).stroke")


def nums(d):
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", d)]


# ---- C, D, E: a real research task drives the presence ------------------------------------------------------------

def test_research_task_drives_presence_through_stages(spark, new_page):
    page = new_page(1280, 900)
    open_console(page, spark)
    page.evaluate(RECORD)
    task = spark.submit()
    deadline = time.time() + 90
    while spark.task(task["id"])["status"] not in ("completed", "partial", "failed") and time.time() < deadline:
        time.sleep(0.3)
    done = spark.task(task["id"])
    assert done["status"] in ("completed", "partial"), done
    finished_at = time.time()
    # delivered: 'achievement'; when consolidation asked the owner to review a finding, the fresher, user-critical
    # question wins the arbitration and the delivery is kept as a secondary activity
    expect(page.locator(".nsf-presence")).to_have_attribute("data-concept", re.compile("achievement|asking"), timeout=5000)
    shown_at = time.time()
    intent = page.evaluate("window.__nsfPresence.intent()")
    if intent["concept"] == "asking":
        with closing(store.connect(spark.path)) as db:
            assert db.execute("SELECT count(*) FROM pending WHERE resolved_at IS NULL").fetchone()[0] >= 1
        assert any(o["concept"] == "achievement" for o in intent["others"]), intent
    seq = page.evaluate("window.__seq")
    acts = [s[0] for s in seq]

    def first(*names):
        return min((i for i, a in enumerate(acts) if a in names), default=None)
    # C: web research (searching / reading) during the real investigation
    c = first("searching", "reading")
    # D: research -> verification shows inspection / comparison
    d = first("verifying", "comparing")
    # E: verification -> response: the report is being written (generating), then delivered
    e = first("generating", "reasoning", "consolidating")
    r = max(i for i, s in enumerate(seq) if s[1] in ("achievement", "asking"))
    assert None not in (c, d, e) and c < d < e < r, seq
    assert {s[1] for s in seq if s[0] == "verifying"} <= {"evaluating evidence"}, seq   # Tier B inspection doodle
    assert any(s[2] == "B" for s in seq if s[0] == "verifying"), seq
    assert shown_at - finished_at < 3.0   # the delivered state follows the real completion within one long-poll
    assert stats(page)["maxConcurrentLoops"] <= 1 and stats(page)["paths"] == 14
    assert page.problems == []


# ---- G: authorised background research is shown subtly --------------------------------------------------------------

def test_background_research_is_subtle(spark, new_page):
    page = new_page(1280, 900)
    open_console(page, spark)
    spark.submit("Where does the okapi live?", origin="curiosity")   # autonomous research, authorised by config
    root = page.locator(".nsf-presence")
    expect(root).to_have_attribute("data-concept", "exploring", timeout=20_000)
    intent = page.evaluate("window.__nsfPresence.intent()")
    assert intent["priority"] == "background" and intent["subtle"] is True
    # work nobody is waiting for: one drop of the body keeps its own course (MORPHOGENESIS.md), nothing is expressed
    for _ in range(50):      # (a string predicate needs eval, which the page's CSP refuses)
        if page.evaluate("window.__nsfPresence.living().apart") > 0.6:
            break
        page.wait_for_timeout(200)
    assert page.evaluate("window.__nsfPresence.living().apart") > 0.6
    assert page.evaluate("window.__nsfPresence.living().expressing") is None
    for _ in range(50):      # the drop is a second closed outline in the drawn path, beside the body
        loops = [nums(part) for part in body_d(page).split("M")[1:]]
        if len(loops) > 1:
            break
        page.wait_for_timeout(200)
    wide = sorted(max(p[::2]) - min(p[::2]) for p in loops)
    assert len(loops) > 1 and wide[0] < 0.5 * wide[-1], wide
    assert stats(page)["energy"] <= 0.5 * 1.0 + 1e-9                                       # half motion energy
    page.locator(".pc-toggle").click()
    expect(page.locator(".pc-status")).to_contain_text("background research")
    assert page.problems == []


# ---- H: theme toggle mid-animation -----------------------------------------------------------------------------------

def test_theme_toggle_mid_animation_keeps_state_and_motion(spark, new_page):
    page = new_page(1280, 900)
    open_console(page, spark)
    spark.submit()
    root = page.locator(".nsf-presence")
    expect(root).to_have_attribute("data-activity", "reading", timeout=20_000)   # reading: continuous motion
    page.locator(".pc-toggle").click()
    page.wait_for_timeout(600)
    before = stats(page)
    assert before["running"] is True
    assert stroke(page) == "rgb(16, 16, 16)", (before, page.evaluate("window.__nsfPresence.intent()"))
    d0 = slot_box(page, "body")
    page.get_by_label("Theme").select_option("dark")
    after_d = slot_box(page, "body")
    assert stroke(page) == "rgb(247, 247, 247)"
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(16, 16, 16)"   # ui.css --bg, dark
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
    page.wait_for_timeout(500)
    after = stats(page)
    assert after["transitions"] == before["transitions"], "theme switch must not re-plan the scene"
    assert after["loopStarts"] == before["loopStarts"], "theme switch must not restart the animation loop"
    assert after["frames"] > before["frames"] and after["running"] is True
    assert after["concept"] == before["concept"] == "reading"
    assert max(abs(a - b) for a, b in zip(d0, after_d)) < 6, "geometry preserved"
    page.reload()   # persisted: the new page starts dark without a flash (theme-boot.js)
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
    page.goto("about:blank")
    page.goto(spark.url)
    page.locator(".pc-toggle").click()
    page.get_by_label("Theme").select_option("light")
    assert stroke(page) == "rgb(16, 16, 16)"
    assert page.problems == []


def test_the_panel_opened_while_the_console_loads_stays_open_once_it_is_ready(idle_spark, new_page):
    """The entity shows in the header while the console is still locked (its header not yet loaded), and a person can
    open its panel then. When the console is ready the entity moves to its place on Presence: the panel moves with it
    and stays open, its settings in reach, the focus on the toggle that opened it."""
    page = new_page(1280, 900, routed=True)
    held = []
    page.route("**/api/inventory", lambda route: held.append(route))   # the header's answer waits for the panel
    page.goto(idle_spark.url)
    expect(page.locator("html[data-mode='locked']")).to_have_count(1)
    expect(page.locator("#presence .nsf-presence")).to_have_count(1)     # in the header while locked
    page.locator(".pc-toggle").click()
    expect(page.locator(".pc-toggle")).to_have_attribute("aria-expanded", "true")
    expect(page.get_by_label("Theme")).to_be_visible()
    assert len(held) == 1, held
    held[0].continue_()
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    expect(page.locator("#stageHero .nsf-presence")).to_have_count(1)   # moved to its place on Presence
    expect(page.locator(".pc-toggle")).to_have_attribute("aria-expanded", "true")
    expect(page.get_by_label("Theme")).to_be_visible()
    expect(page.locator(".pc-toggle")).to_be_focused()
    page.get_by_label("Theme").select_option("dark")
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
    assert page.problems == []


# ---- A, B, F: voice (event-level: nsf:voice events dispatched by the test, not real capture) -------------------------

def test_voice_events_listening_level_interrupt_and_mute(idle_spark, new_page):
    page = new_page(1280, 900)
    open_console(page, idle_spark)
    root = page.locator(".nsf-presence")
    # A: idle -> listening when capture starts; motion follows the reported level
    voice(page, mic_capturing=True, speaking=False, output_muted=False, mode="voice_text", level=0.05)
    expect(root).to_have_attribute("data-activity", "listening", timeout=2000)
    expect(root).to_have_attribute("data-concept", "listening")
    page.wait_for_timeout(400)
    grown = """async () => { const p = document.querySelector('.nsf-presence path[data-slot=body]'); let s = 0;
        for (let i = 0; i < 30; i++) { const b = p.getBBox(); s += b.width * b.height; await new Promise(requestAnimationFrame); } return s / 30; }"""
    low, small = page.evaluate("window.__nsfPresence.living().level"), page.evaluate(grown)
    for _ in range(20):
        voice(page, mic_capturing=True, speaking=False, output_muted=False, mode="voice_text", level=0.95)
        page.wait_for_timeout(30)
    page.wait_for_timeout(500)
    high = page.evaluate("window.__nsfPresence.living().level")
    large = page.evaluate(grown)
    assert stats(page)["level"] == pytest.approx(0.95) and high > 0.9 > 0.1 > low, (low, high)
    assert large > small * 1.08, ("the drawn body grows with the voice", small, large)
    # mic off -> no listening motion
    voice(page, mic_capturing=False, speaking=False, output_muted=False, mode="voice_text", level=0.0)
    expect(root).to_have_attribute("data-activity", re.compile("idle|resting"), timeout=2000)
    assert stats(page)["level"] is None
    # E (voice): speaking follows the output level; F: interruption -> listening without snapping
    voice(page, mic_capturing=True, speaking=True, output_muted=False, mode="voice_text", level=0.7)
    expect(root).to_have_attribute("data-activity", "responding", timeout=2000)
    page.wait_for_timeout(120)
    # T2-05: a reply that simply ends while the mic stays on is not an interruption
    voice(page, mic_capturing=True, speaking=False, output_muted=False, mode="voice_text", level=0.0)
    page.wait_for_timeout(400)
    assert "user_interruption" not in page.evaluate("window.__nsfPresence.intent()")["interaction"]
    voice(page, mic_capturing=True, speaking=True, output_muted=False, mode="voice_text", level=0.7)
    expect(root).to_have_attribute("data-activity", "responding", timeout=2000)
    page.wait_for_timeout(120)
    samples = []
    voice(page, mic_capturing=True, speaking=False, output_muted=False, mode="voice_text", level=0.6,
          interrupted=True)   # barge-in, as the voice client reports it
    for _ in range(40):
        samples.append(slot_box(page, "body"))
        page.wait_for_timeout(16)
    expect(root).to_have_attribute("data-activity", "listening", timeout=2000)
    assert "user_interruption" in page.evaluate("window.__nsfPresence.intent()")["interaction"]
    jumps = [max(abs(a - b) for a, b in zip(p, q)) for p, q in zip(samples, samples[1:])]
    assert jumps and max(jumps) < 8, max(jumps)          # no snap: bounded per-sample movement (springs)
    assert stats(page)["maxSpeed"] <= 260 + 1e-6          # the engine's velocity limit held
    # muted output: keep the cognitive state, never depict audible speech; text-only: no audio-driven motion
    voice(page, mic_capturing=False, speaking=True, output_muted=True, mode="voice_text", level=0.8)
    page.wait_for_timeout(500)
    assert page.evaluate("window.__nsfPresence.intent()")["activity"] != "responding"
    voice(page, mic_capturing=True, speaking=True, output_muted=False, mode="text_only", level=0.9)
    page.wait_for_timeout(500)
    i = page.evaluate("window.__nsfPresence.intent()")
    assert i["activity"] not in ("listening", "responding") and stats(page)["level"] is None
    # B: after the utterance a real research task is what the presence shows (no invented "reasoning"). It runs
    # last: the worker now claims a submitted task at once, and on this instant fixture the task ends in a fraction
    # of a second with a review question for the owner, which by the state mapping (user_critical "asking")
    # outranks "responding". The speaking checks above used to pass only while the task sat unclaimed for the
    # worker's 5 s poll.
    voice(page, mic_capturing=True, speaking=False, output_muted=False, mode="voice_text", level=0.4)
    expect(root).to_have_attribute("data-activity", "listening", timeout=2000)
    idle_spark.submit()
    voice(page, mic_capturing=False, speaking=False, output_muted=False, mode="voice_text", level=0.0)
    expect(root).to_have_attribute("data-activity", re.compile("waiting|searching|reading|verifying|generating|consolidating|responding"),
                                   timeout=5000)
    assert page.problems == []


# ---- J: rapid transitions -------------------------------------------------------------------------------------------

def test_only_text_entry_counts_as_typing(idle_spark, new_page):
    """T2-11: choosing a voice mode (a radio) or ticking a box is not typing; a text field or textarea is."""
    page = new_page(1280, 900)
    open_console(page, idle_spark)
    page.evaluate("""() => {
      const box = document.createElement('div'); box.id = 't211';
      box.innerHTML = '<input type=radio name=m id=r1><input type=checkbox id=c1><input type=text id=t1><textarea id=a1></textarea>';
      document.body.append(box);
    }""")

    def typing():
        return "user_typing" in page.evaluate("window.__nsfPresence.intent()")["interaction"]
    for sel in ("#r1", "#c1"):
        page.click(sel)
        page.wait_for_timeout(400)
        assert not typing(), sel
    page.fill("#t1", "hello")
    page.wait_for_timeout(400)
    assert typing()


RAPID = """async () => {
  const kinds = [{mic_capturing:true,speaking:false},{mic_capturing:true,speaking:true},{mic_capturing:false,speaking:false},
                 {mic_capturing:false,speaking:true,output_muted:true}];
  for (let i = 0; i < 300; i++) {
    dispatchEvent(new CustomEvent('nsf:voice', {detail: {...kinds[i % 4], mode: 'voice_text', level: (i % 10) / 10}}));
    await new Promise(r => setTimeout(r, 8));
  }
}"""
# What only Chromium exposes: its heap's own counts of event listeners and of DOM nodes, detached ones included, after a
# forced collection (CDP Performance.getMetrics, HeapProfiler.collectGarbage). No web interface counts listeners, and
# Playwright gives no CDP session in another engine; the engine-neutral part of this test, the scene count and the
# attached elements, is ..._in_any_engine below.
HEAP_COUNTS = "CDP only: Performance.getMetrics and HeapProfiler.collectGarbage (listeners and detached nodes)"


@pytest.mark.chromium_only(HEAP_COUNTS)
def test_rapid_transitions_do_not_accumulate(idle_spark, new_page):
    page = new_page(1280, 900)
    open_console(page, idle_spark)
    cdp = page.context.new_cdp_session(page)
    cdp.send("Performance.enable")

    def metrics():
        cdp.send("HeapProfiler.collectGarbage")
        return {m["name"]: m["value"] for m in cdp.send("Performance.getMetrics")["metrics"]}
    page.wait_for_timeout(500)
    m0, s0 = metrics(), stats(page)
    page.evaluate(RAPID)
    page.wait_for_timeout(1500)
    m1, s1 = metrics(), stats(page)
    assert s1["paths"] == 14 and s1["maxConcurrentLoops"] <= 1
    assert s1["transitions"] - s0["transitions"] <= 300 * 8 / 220 + 4, "coalesced, not one scene per event"
    assert m1["JSEventListeners"] <= m0["JSEventListeners"], (m0["JSEventListeners"], m1["JSEventListeners"])
    assert m1["Nodes"] <= m0["Nodes"] + 5, (m0["Nodes"], m1["Nodes"])
    assert page.locator(".nsf-presence .pc-figure path").count() == 14 and page.locator(".nsf-presence .pc-things path").count() == 20
    assert page.problems == []


def test_rapid_transitions_do_not_accumulate_in_any_engine(idle_spark, new_page):
    """The twin of the test above for every engine (WebKit too): the same 300 voice events coalesce into a few scenes,
    one frame loop runs, and the page's attached elements do not grow (the figure keeps its 14 paths)."""
    page = new_page(1280, 900)
    open_console(page, idle_spark)
    elements = "document.getElementsByTagName('*').length"
    page.wait_for_timeout(500)
    e0, s0 = page.evaluate(elements), stats(page)
    # the budget follows the time the 300 events took: 8 ms timers take about 2.4 s in Chromium, about 3.6 s in
    # WebKit; one scene per 220 ms of events, and 4 more (REVIEW_CW2 M1)
    took = page.evaluate(f"async () => {{ const t0 = performance.now(); await ({RAPID})(); return performance.now() - t0; }}")
    page.wait_for_timeout(1500)
    e1, s1 = page.evaluate(elements), stats(page)
    assert s1["paths"] == 14 and s1["maxConcurrentLoops"] <= 1
    scenes = s1["transitions"] - s0["transitions"]
    assert scenes <= took / 220 + 4, ("coalesced, not one scene per event", scenes, took)
    assert e1 <= e0 + 5, (e0, e1)
    assert page.locator(".nsf-presence .pc-figure path").count() == 14 and page.locator(".nsf-presence .pc-things path").count() == 20
    assert page.problems == []


# ---- K: small screens ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("width", [320, 360, 390])
def test_small_screens_console_and_pocket(idle_spark, bridge, new_page, width):
    for url in (idle_spark.url, bridge.url):
        page = new_page(width, 740)
        page.goto(url)
        root = page.locator(".nsf-presence")
        expect(root).to_be_visible()
        # the console and Pocket both open on Presence: the entity is the page's hero (packages 3B, 3C); waited for
        # before its box is read, which otherwise can catch it still in the header (40 px wide, REVIEW_CW2 L3)
        expect(page.locator("#stageHero .nsf-presence")).to_have_count(1)
        expect(root).to_have_attribute("data-place", "dock")
        expect(root).to_have_attribute("data-size", "expanded")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (url, width)
        box = page.locator(".nsf-presence .pc-svg").bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= width
        # The visible body is about 59% of its SVG motion envelope. Both resting stages
        # reserve the same centered square, above the composer, including at 320 px.
        assert abs(box["width"] - min(0.8 * width, 312)) < 1, (width, box)
        assert abs(box["x"] + box["width"] / 2 - width / 2) < 1, (width, box)
        composer = page.locator("#askForm" if url == idle_spark.url else "#researchform").bounding_box()
        # An unpaired Pocket has no composer yet.
        assert box["y"] >= 0 and box["y"] + box["height"] <= 740, (width, box)
        if composer is not None:
            assert box["y"] + box["height"] <= composer["y"], (box, composer)
        page.locator(".pc-toggle").click()
        panel = page.locator(".pc-panel").bounding_box()
        assert panel["x"] >= 0 and panel["x"] + panel["width"] <= width + 0.5, (url, width, panel)
        expect(root).to_have_attribute("data-size", "expanded")
        page.keyboard.press("Escape")
        expect(page.locator(".pc-panel")).to_be_hidden()
        expect(page.locator(".pc-toggle")).to_be_focused()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.problems == [], page.problems


# ---- the life layer: alive on screen, following its real environment (docs/presence/MOTION_ENGINE.md, Life layer) ---

def slot_box(page, slot):
    xs = nums(page.evaluate(f"document.querySelector('.nsf-presence path[data-slot={slot}]').getAttribute('d')"))
    return min(xs[0::2]), min(xs[1::2]), max(xs[0::2]), max(xs[1::2])


def test_the_entity_is_alive_and_follows_its_environment(idle_spark, new_page):
    page = new_page(1280, 900)
    open_console(page, idle_spark)
    nav.go(page, "research")      # a Workspace page: the entity beside it (#stageAdjacent), with its light
    root = page.locator(".nsf-presence")
    expect(root).to_have_attribute("data-place", "dock")
    halo = page.locator(".nsf-presence .pc-halo")
    expect(halo).to_be_visible()
    assert 0.3 <= float(halo.evaluate("h => getComputedStyle(h).opacity")) <= 1
    page.mouse.move(640, 899)
    page.wait_for_timeout(1500)
    # alive: with no input at all the figure keeps moving, at 60 pictures a second
    f0, d0, o0 = stats(page)["frames"], body_d(page), slot_box(page, "body")
    page.wait_for_timeout(2000)
    s1, d1, o1 = stats(page), body_d(page), slot_box(page, "body")
    assert s1["running"] is True and s1["frames"] - f0 >= 70, s1
    assert d0 != d1 and max(abs(a - b) for a, b in zip(o0, o1)) < 6, "alive, and calm"
    # attention: the eyes turn towards the owner's pointer
    box = page.locator(".nsf-presence .pc-svg").bounding_box()
    cy = box["y"] + box["height"] / 2
    page.mouse.move(box["x"] + box["width"] + 500, cy)
    page.wait_for_timeout(900)
    right = sum(slot_box(page, "eyeL")[0::2]) / 2
    page.mouse.move(2, cy)
    page.wait_for_timeout(900)
    left = sum(slot_box(page, "eyeL")[0::2]) / 2
    assert right - left > 1.5, (right, left)
    # the measured voice level swells the figure in real time (listening: no level, then a loud one)
    voice(page, mic_capturing=True, speaking=False, output_muted=False, mode="voice_text", level=0.0)
    expect(root).to_have_attribute("data-activity", "listening")
    page.wait_for_timeout(1200)
    x0, y0, x1, y1 = slot_box(page, "body")
    for _ in range(8):
        voice(page, mic_capturing=True, speaking=False, output_muted=False, mode="voice_text", level=0.95)
        page.wait_for_timeout(100)
    X0, Y0, X1, Y1 = slot_box(page, "body")
    assert (X1 - X0) > (x1 - x0) * 1.015, ((x0, x1), (X0, X1))
    voice(page, mic_capturing=False, speaking=False, output_muted=False, mode="voice_text", level=0.0)
    assert stats(page)["maxConcurrentLoops"] <= 1
    assert page.problems == []


def test_the_eye_limit_is_given_on_the_page(idle_spark, new_page):
    """presence.mjs gives each scene's eye limit to the engine: on the idle figure (its eyes drawn up and right of
    centre) the pointer far up and to the right moves the eyes only a little, and far to the left the full way."""
    page = new_page(1280, 900)
    open_console(page, idle_spark)
    # The idle figure as the server's state draws it. Until that state arrives the page draws its own placeholder, the
    # same figure but dim and taking no pointer (its word "Present"); this Spark has done nothing, so the server's state
    # is resting (aggregator.py), its eyes drawn low with room all round. A key press, someone at the page, shows it as
    # present for a minute (interpreter.mjs LOCAL_ACTIVE_MS); "Present and ready" is that state, known.
    page.keyboard.press("Shift")
    expect(page.locator(".nsf-presence .pc-word")).to_have_text("Present and ready")
    expect(page.locator(".nsf-presence")).to_have_attribute("data-concept", "present")
    box = page.locator(".nsf-presence .pc-svg").bounding_box()
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(cx + 600, max(1, cy - 600))
    page.wait_for_timeout(1200)
    m = page.evaluate("window.__nsfPresence.motion()")
    # moved (the look was taken: a dim figure ignores it), and only a little
    assert m["eyeLimited"] is True and m["eyes"][0] > 0 and (m["eyes"][0] ** 2 + m["eyes"][1] ** 2) ** 0.5 < 0.8, m["eyes"]
    page.mouse.move(2, cy)
    page.wait_for_timeout(1200)
    m = page.evaluate("window.__nsfPresence.motion()")
    assert m["eyes"][0] < -1.9, m["eyes"]
    assert page.problems == []


def test_the_pose_rig_moves_the_figure_within_its_limits(idle_spark, new_page):
    """The engine's pose rig in the production frame loop (docs/presence/MOTION_ENGINE.md §Pose rig): targets beyond the
    hard limits are clamped, the body leans and comes back when the hold runs out, and reduced motion does not stop it
    (the entity always moves: owner decision 2026-12-15, ADR-148); it goes the Reduce Motion budget's reach (ADR-154)."""
    page = new_page(1280, 900)
    page.goto(idle_spark.base + "/presence/gallery#token=" + TOKEN)
    expect(page.locator("#gcontent")).to_be_visible()
    page.locator("#live").scroll_into_view_if_needed()   # off screen the loop is paused
    page.mouse.move(2, 2)
    page.wait_for_timeout(1500)
    rest = page.evaluate("window.__nsfPresence.motion()")
    assert rest["roles"]["body"] == "body" and rest["roles"]["eyeL"] == "eyes" and rest["roles"]["a3"] == "spark", rest
    assert all(c["value"] == c["target"] for c in rest["rig"].values()), rest["rig"]
    path = "(() => { const b = document.querySelector('#live .nsf-presence path[data-slot=body]').getBBox(); return [b.x, b.y, b.x + b.width, b.y + b.height]; })()"
    d0 = page.evaluate(path)
    assert page.evaluate("window.__presenceGallery.pose({lean: 30, squash: 1, shiftX: 50, shiftY: 50}, {hold: 0.8})") is True
    page.wait_for_timeout(500)
    rig = page.evaluate("window.__nsfPresence.motion()")["rig"]
    assert 7 < rig["lean"]["value"] <= 8 and rig["lean"]["target"] == 8, rig
    assert 0 < rig["squash"]["value"] <= 0.074 and (rig["shiftX"]["value"] ** 2 + rig["shiftY"]["value"] ** 2) ** 0.5 <= 8 + 1e-9, rig
    d1 = page.evaluate(path)
    assert max(abs(a - b) for a, b in zip(d0, d1)) > 4, "the body leans and moves"
    page.wait_for_timeout(2500)
    rig = page.evaluate("window.__nsfPresence.motion()")["rig"]
    assert abs(rig["lean"]["value"]) < 0.05 and rig["lean"]["target"] == 0, rig
    page.emulate_media(reduced_motion="reduce")
    page.wait_for_timeout(300)
    assert page.evaluate("window.__presenceGallery.pose({lean: 5})") is True
    assert page.evaluate("window.__nsfPresence.motion()")["rig"]["lean"]["target"] == pytest.approx(5 * REDUCE_REACH)
    assert stats(page)["reduced"] is False and stats(page)["motion"] == "reduce"
    assert stats(page)["maxConcurrentLoops"] <= 1 and stats(page)["paths"] == 14
    assert page.problems == []



# ---- LIVING L2b: the behaviour engine (docs/presence/MOTION_ENGINE.md §Behaviour engine) ---------------------------

RIG_SAMPLES = """(ms) => new Promise((done) => { const out = []; const t0 = performance.now();
  const f = () => { out.push(window.__nsfPresence.motion().rig); if (performance.now() - t0 < ms) requestAnimationFrame(f); else done(out); };
  requestAnimationFrame(f); })"""
BOX_DIRECTION = """() => { const b = document.querySelector('#askForm').getBoundingClientRect();
  const f = document.querySelector('.nsf-presence svg').getBoundingClientRect();
  const dx = b.left + b.width / 2 - (f.left + f.width / 2), dy = b.top + b.height / 2 - (f.top + f.height / 2);
  const m = Math.hypot(dx, dy); return [dx / m, dy / m]; }"""


def behaviour(page):
    return page.evaluate("window.__nsfPresence.behaviour()")


def test_typing_leans_the_figure_toward_the_ask_box_and_back(idle_spark, new_page):
    """Lean-in while the person types (gaze to the ask box, eyes first, then a lean) and back to rest when typing
    stops: no keystroke for 2.5 s (the one re-commit), from the clock and nothing else."""
    page = new_page(1280, 900)
    open_console(page, idle_spark)
    page.mouse.move(2, 2)
    page.wait_for_timeout(1500)
    ux, uy = page.evaluate(BOX_DIRECTION)
    page.locator("#askObjective").click()
    page.locator("#askObjective").press_sequentially("Where does the okapi live", delay=40)
    page.wait_for_timeout(500)
    b = behaviour(page)
    assert b["behaviour"]["posture"] == "lean-in" and b["behaviour"]["gaze"] == "ask", b["behaviour"]
    assert any(e["type"] == "typing.started" for e in b["events"]) or b["reading"]["typing"]["active"], b
    rig = page.evaluate("window.__nsfPresence.motion()")["rig"]
    eye = (rig["eyeX"]["value"], rig["eyeY"]["value"])
    assert eye[0] * ux + eye[1] * uy > 1.5, (eye, ux, uy)                       # the eyes look toward the box
    assert abs(rig["lean"]["target"] - 6 * ux) < 1e-6 and rig["lean"]["value"] * ux >= 0, (rig["lean"], ux)
    assert rig["shiftX"]["target"] * ux + rig["shiftY"]["target"] * uy > 3, rig    # the body moves toward the box
    assert not [g for g in b["played"] if g["event"].startswith("typing")], "typing is a posture, not a gesture"
    page.wait_for_timeout(3200)                                                 # typing stopped: the re-commit
    b = behaviour(page)
    assert b["behaviour"]["posture"] == "upright" and b["behaviour"]["gaze"] != "ask", b["behaviour"]
    page.wait_for_timeout(1200)
    rig = page.evaluate("window.__nsfPresence.motion()")["rig"]
    assert all(abs(c["value"] - (1 if k == "eyeOpen" else 0)) < 0.05 for k, c in rig.items()), rig
    assert page.problems == []


def test_an_accepted_question_nods(spark, new_page):
    """Sending a question the console accepts (a task id came back to the ask box: nsf:ask accepted) plays one nod,
    with that task id as its evidence; the rig moves within its limits and returns. The paced Spark: on one whose run
    finishes at once, the finish can arrive in the same commit as the acceptance and outrank it (A6), by design."""
    page = new_page(1280, 900)
    open_console(page, spark)
    page.mouse.move(2, 2)
    page.wait_for_timeout(1500)
    page.locator("#askObjective").fill("Where does the okapi live?")
    page.locator("#askObjective").press("Enter")
    samples = page.evaluate(RIG_SAMPLES, 900)
    deadline = time.monotonic() + 5     # wait_for_function evaluates a string: the console's CSP refuses it
    while not any(g["event"] == "task.accepted" for g in behaviour(page)["played"]) and time.monotonic() < deadline:
        page.wait_for_timeout(100)
    played = behaviour(page)["played"]
    nod = next((g for g in played if g["event"] == "task.accepted"), None)
    assert nod and nod["name"] == "nod", played
    with closing(store.connect(spark.path)) as db:
        newest = db.execute("SELECT id FROM web_tasks ORDER BY created_at DESC LIMIT 1").fetchone()[0]
    assert newest in nod["evidence"]["what"] and nod["key"] == f"task.accepted|{newest}|", nod
    # what the nod asks of the rig: a rise (-1.5), then a dip (+3); the values also carry the lean-in's way back from
    # the ask box (typing ended with the send), so the targets are read
    aims = [s["shiftY"]["target"] for s in samples]
    rise = next((i for i, v in enumerate(aims) if v < -1), None)
    assert rise is not None and any(v > 2 for v in aims[rise:]), ("rise, then dip", aims)
    assert max(s["shiftY"]["value"] for s in samples) > 1.0, "the dip is drawn"
    assert all(-8 <= s["lean"]["value"] <= 8 and abs(s["squash"]["value"]) <= 0.074 for s in samples)
    assert page.problems == []


def test_reconnecting_shows_only_while_a_retry_is_in_flight(idle_spark, new_page):
    """A9: the page hidden and shown restarts the channel (a new epoch); its request fails (lost, "Not connected");
    the retry after the back-off is held in flight: "Reconnecting…" and the broken ring turning; it fails again: "Not
    connected" between attempts; the next retry succeeds: restored, a wake, and the word goes."""
    page = new_page(1280, 900)
    open_console(page, idle_spark)
    page.mouse.move(2, 2)
    mode, held = {"v": "pass"}, []

    def handle(route):
        if mode["v"] == "fail":
            route.fulfill(status=503, body="")
        elif mode["v"] == "hold":
            held.append(route)
        else:
            route.continue_()
    page.route(re.compile(r".*/api/presence\?.*"), handle)
    # the first reply must be in before the page is hidden: open_console can return ahead of it, and to a page never
    # connected the first reply is a baseline (channel.mjs), so nothing would be "restored"
    deadline = time.monotonic() + 5     # wait_for_function evaluates a string: the console's CSP refuses it
    while stats(page)["connection"] != "ok" and time.monotonic() < deadline:
        page.wait_for_timeout(50)
    assert stats(page)["connection"] == "ok"
    page.evaluate("""() => { window.__words = []; const w = document.querySelector('.nsf-presence .pc-word');
      new MutationObserver(() => window.__words.push([w.textContent, window.__nsfPresence.stats().connection])).observe(w,
        { childList: true, characterData: true, subtree: true }); }""")
    mode["v"] = "fail"
    page.evaluate("""() => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => true });
      document.dispatchEvent(new Event('visibilitychange'));
      Object.defineProperty(document, 'hidden', { configurable: true, get: () => false });
      document.dispatchEvent(new Event('visibilitychange')); }""")
    expect(page.locator(".nsf-presence .pc-word")).to_have_text("Not connected", timeout=5000)
    mode["v"] = "hold"
    expect(page.locator(".nsf-presence .pc-word")).to_have_text("Reconnecting…", timeout=5000)
    assert stats(page)["connection"] == "retrying" and page.evaluate("window.__nsfPresence.scene().concept") == "disconnected"
    m0 = page.evaluate("document.querySelector('.nsf-presence path[data-slot=m0]').getAttribute('d')")
    page.wait_for_timeout(400)
    assert page.evaluate("document.querySelector('.nsf-presence path[data-slot=m0]').getAttribute('d')") != m0, "the ring turns"
    assert "Reconnecting" not in page.evaluate("document.querySelector('.nsf-presence [aria-live=polite]')?.textContent ?? ''")
    mode["v"] = "fail"
    held.pop().fulfill(status=503, body="")
    expect(page.locator(".nsf-presence .pc-word")).to_have_text("Not connected", timeout=5000)
    mode["v"] = "pass"
    expect(page.locator(".nsf-presence .pc-word")).not_to_have_text(re.compile("Not connected|Reconnecting"), timeout=8000)
    words = page.evaluate("window.__words")
    assert any(w == "Reconnecting…" for w, _ in words), words
    assert all(c == "retrying" for w, c in words if w == "Reconnecting…"), words
    assert all(c != "retrying" for w, c in words if w == "Not connected"), words
    b = behaviour(page)
    assert b["played"][-1]["name"] == "wake" and b["played"][-1]["event"] == "connection.restored", b["played"]
    assert not [g for g in b["played"] if g["event"].startswith("connection.") and g["event"] != "connection.restored"]
    assert page.problems == [] or all("503" in str(x) for x in page.problems), page.problems


REDUCE_REACH = 0.45     # motion.mjs MOTION.reduce.reach: how far a gesture goes under Reduce Motion (ADR-154)


def test_reduced_motion_still_plays_gestures(spark, new_page):
    """The entity always moves (owner decision 2026-12-15, ADR-148): under the system's reduced motion the director is
    not silenced, typing leans the figure toward the ask box (the budget's reach of it, ADR-154), an accepted question
    nods, and the loop draws frames."""
    page = new_page(1280, 900)
    page.emulate_media(reduced_motion="reduce")
    open_console(page, spark)
    page.mouse.move(2, 2)
    page.wait_for_timeout(1500)
    ux, uy = page.evaluate(BOX_DIRECTION)
    page.locator("#askObjective").click()
    page.locator("#askObjective").press_sequentially("Where does the okapi live?", delay=40)
    expect(page.locator("#askObjective")).to_have_value("Where does the okapi live?")   # every key reached the field
    page.wait_for_timeout(500)
    b = behaviour(page)
    assert b["behaviour"]["posture"] == "lean-in" and b["behaviour"]["silenced"] is None, b["behaviour"]
    rig = page.evaluate("window.__nsfPresence.motion()")["rig"]
    assert rig["shiftX"]["target"] * ux + rig["shiftY"]["target"] * uy > 3 * REDUCE_REACH, rig    # toward the box
    page.locator("#askObjective").press("Enter")
    deadline = time.monotonic() + 5     # wait_for_function evaluates a string: the console's CSP refuses it
    while not any(g["event"] == "task.accepted" for g in behaviour(page)["played"]) and time.monotonic() < deadline:
        page.wait_for_timeout(100)
    played = behaviour(page)["played"]
    assert any(g["event"] == "task.accepted" and g["name"] == "nod" for g in played), played
    s = stats(page)
    assert s["reduced"] is False and s["frames"] > 0, s
    assert page.problems == []

# ---- L: reduced motion -----------------------------------------------------------------------------------------------

def test_reduced_motion_keeps_the_figure_moving_and_the_page_still(idle_spark, new_page):
    """The entity always moves (owner decision 2026-12-15, ADR-148): under the system's reduced motion it wears the living
    body, draws frames and still shows each state; the panel's Motion choice follows this device by default and has no
    still choice (ADR-154); the page's own CSS stays still, and moves again with the device's setting."""
    page = new_page(1280, 900)
    page.emulate_media(reduced_motion="reduce")
    open_console(page, idle_spark)
    concepts = {}
    for name, detail in (("listening", dict(mic_capturing=True, speaking=False)), ("responding", dict(mic_capturing=False, speaking=True)),
                         ("idle", dict(mic_capturing=False, speaking=False))):
        voice(page, **detail, output_muted=False, mode="voice_text", level=0.5)
        page.wait_for_timeout(500)
        concepts[name] = page.locator(".nsf-presence").get_attribute("data-concept")
        assert page.evaluate("window.__nsfPresence.living()")["worn"] is True, name
    assert len(set(concepts.values())) == 3, concepts                       # each state is its own
    before = stats(page)
    voice(page, mic_capturing=True, speaking=False, output_muted=False, mode="voice_text", level=0.5)
    page.wait_for_timeout(500)
    s = stats(page)
    assert s["reduced"] is False and s["running"] is True and s["frames"] > before["frames"], (before, s)
    assert page.evaluate("getComputedStyle(document.querySelector('.nsf-presence .pc-figure')).animationName") == "none"
    page.locator(".pc-toggle").click()
    expect(page.locator(".pc-panel")).to_be_visible()
    motion = page.get_by_label("Motion", exact=True)                         # ADR-154: follow this device, or choose
    expect(motion).to_have_value("device")
    assert motion.locator("option").evaluate_all("os => os.map(o => o.value)") == ["device", "reduce", "full"]
    assert page.evaluate("document.documentElement.dataset.motion") == "reduce" and s["motion"] == "reduce"
    expect(page.get_by_label("Motion intensity")).to_be_visible()
    expect(page.locator(".pc-panel select")).to_have_count(3)                # theme, motion and motion intensity
    # the page's own CSS still honours the setting: the buttons' transitions are off, and back without it
    duration = "getComputedStyle(document.querySelector('.pc-close')).transitionDuration"
    assert set(page.evaluate(duration).split(", ")) == {"0s"}
    motion.select_option("full")                                             # the person's choice applies at once
    assert page.evaluate("[document.documentElement.dataset.motion, localStorage.getItem('nsf.motion')]") == ["full", "full"]
    assert stats(page)["motion"] == "full" and set(page.evaluate(duration).split(", ")) != {"0s"}
    motion.select_option("device")
    assert stats(page)["motion"] == "reduce" and set(page.evaluate(duration).split(", ")) == {"0s"}
    page.emulate_media(reduced_motion="no-preference")                       # the device's change follows at once
    expect(page.locator("html")).to_have_attribute("data-motion", "full")
    assert set(page.evaluate(duration).split(", ")) != {"0s"}
    assert stats(page)["motion"] == "full"
    assert page.problems == []


# ---- I: novel concepts -> procedural doodle or safe fallback; Tier C via the gallery ---------------------------------

# A panel's picture covers every pixel its box touches, so its size depends on where the box lies between two pixels as
# well as on the box's size. That place differs by engine (package CW2, measured at 1280x900: #tLight 326.625 px tall
# at y 1810.828 in Playwright's WebKit, a 328 px picture; 326.75 px at y 1810.047 in Chromium, 327 px; above it, the
# header's theme <select> is 45 px tall in WebKit and 44 in Chromium, and each 18.096 px caption line is 18.078 in WebKit
# and 18.094 in Chromium, the line height kept to 1/64 px rounded down or to the nearest). So in both engines each panel
# is moved by less than a pixel to start on a whole one before its picture is taken: the picture's size is then the
# box's own size, rounded up.
ON_A_WHOLE_PIXEL = """(id) => { const e = document.getElementById(id); e.style.translate = '';
    const r = e.getBoundingClientRect(); e.style.translate = `${Math.floor(r.left) - r.left}px ${Math.floor(r.top) - r.top}px`; }"""


def test_gallery_renders_every_tier_with_the_production_renderer(idle_spark, new_page, browser):
    """The gallery's snapshots in docs/presence/snapshots are Chromium's: another engine renders and checks them but
    writes nothing there (3A's WebKit finding 4)."""
    page = new_page(1280, 900)
    page.goto(idle_spark.base + "/presence/gallery")
    expect(page.locator("#glocked")).to_be_visible()          # behind the console token
    expect(page.locator("#gcontent")).to_be_hidden()
    page.goto(idle_spark.base + "/presence/gallery#token=" + TOKEN)
    expect(page.locator("#gcontent")).to_be_visible()
    cells = page.locator("#aLight figure")
    expect(cells).to_have_count(23)
    tiers = page.locator("#bLight figure").evaluate_all("fs => fs.map(f => [f.dataset.concept, f.dataset.tier])")
    assert len(tiers) >= 19 and all(t == "B" for _, t in tiers), tiers
    novel = dict(tiers)
    assert novel["quantum gardening"] == "B" and novel["tidal folklore"] == "B"
    # Pocket's 22 px indicator of each activity scene, drawn the way Pocket draws it (the compact header figure through
    # the indicator's renderer): the object, never the creature (ADR-114)
    kept = page.locator("#iLight figure").evaluate_all(
        "fs => Object.fromEntries(fs.map(f => [f.dataset.concept, [...f.querySelectorAll('path:not(.pc-off)')].map(p => p.dataset.slot)]))")
    assert len(kept) == 12, kept
    assert all(not {"body", "eyeL", "eyeR", "ground"} & set(slots) for slots in kept.values()), kept
    assert sorted(kept["construction"]) == ["m0", "m1", "m3"], kept     # as today: the left cube whole, the right one's outline
    assert sorted(kept["achievement"]) == ["m0", "m1", "m2"], kept      # the peak, its snow line and the pole, as today
    # every visible path stays inside the viewBox (an indicator frames its own, on the marks it keeps)
    out = page.evaluate("""() => [...document.querySelectorAll('#gcontent .gpanel:not(.gind) .gcell path:not(.pc-off)')].filter(p => {
        const b = p.getBBox(); return b.x < -5 || b.y < -5 || b.x + b.width > 105 || b.y + b.height > 105; }).length""")
    assert out == 0
    out = page.evaluate("""() => [...document.querySelectorAll('#gcontent .gind .gcell path:not(.pc-off)')].filter(p => {
        const b = p.getBBox(), v = p.ownerSVGElement.viewBox.baseVal;
        return b.x < v.x || b.y < v.y || b.x + b.width > v.x + v.width || b.y + b.height > v.y + v.height; }).length""")
    assert out == 0
    # Tier C without a configured model: the server says so and the page shows the procedural/canonical fallback
    page.locator("#cConcept").fill("untangling a timeline")
    page.locator("#cAsk").click()
    expect(page.locator("#cResult")).to_contain_text("not_configured")
    expect(page.locator("#cLight figure")).to_have_attribute("data-tier", re.compile("B|fallback"))
    writes = browser.browser_type.name == "chromium"
    if writes:
        SNAPSHOTS.mkdir(parents=True, exist_ok=True)
    for panel, name in (("aLight", "tierA-light"), ("aDark", "tierA-dark"), ("bLight", "tierB-light"), ("bDark", "tierB-dark"),
                        ("tLight", "tierB-32px-light"), ("tDark", "tierB-32px-dark"), ("iLight", "indicator-light"),
                        ("iDark", "indicator-dark"), ("sLight", "sizes-light"), ("sDark", "sizes-dark")):
        page.evaluate(ON_A_WHOLE_PIXEL, panel)
        if writes:
            page.locator(f"#{panel}").screenshot(path=str(SNAPSHOTS / f"gallery-{name}.png"))
        else:   # compare only: the panel renders to an image of the same size as Chromium's snapshot
            shot = page.locator(f"#{panel}").screenshot()
            kept = (SNAPSHOTS / f"gallery-{name}.png").read_bytes()
            assert shot[:8] == kept[:8] == b"\x89PNG\r\n\x1a\n", name
            assert shot[16:24] == kept[16:24], (name, "width and height differ from the Chromium snapshot")
    assert page.problems == []


def test_tier_c_model_spec_validated_in_browser(idle_spark, new_page):
    import sys
    sys.path.insert(0, str(ROOT / "tests" / "inference"))
    from fake_openai import FakeOpenAI
    from neuroscifi.inference import config as iconfig
    from neuroscifi.presence import scene_spec
    scene_spec._results.clear()
    fake = FakeOpenAI(key=None).start()
    try:
        with closing(store.connect(idle_spark.path)) as db:
            iconfig.set_config(db, {"base_url": fake.url}, time.time())
        good = {"schema": "nsf.presence.scene/1", "concept": "x", "body": "present", "eyes": "open", "motion": "drift",
                "elements": [{"primitive": "spiral", "x": 70, "y": 40, "size": 24, "rotation": 0, "tone": "ink"},
                             {"primitive": "node", "x": 86, "y": 72, "size": 10, "rotation": 0, "tone": "ink"},
                             {"primitive": "dot", "x": 60, "y": 76, "size": 6, "rotation": 0, "tone": "blue"}]}
        fake.replies += [{"content": json.dumps(good)},
                         {"content": "<svg onload=alert(1)>"}, {"content": "{\"schema\": \"evil\"}"}]
        page = new_page(1280, 900)
        page.goto(idle_spark.base + "/presence/gallery#token=" + TOKEN)
        page.locator("#cConcept").fill("untangling a timeline")
        page.locator("#cAsk").click()
        expect(page.locator("#cResult")).to_contain_text("Model spec accepted")
        expect(page.locator("#cLight figure")).to_have_attribute("data-tier", "C")
        page.locator("#cConcept").fill("weaving a hypothesis")
        page.locator("#cAsk").click()
        expect(page.locator("#cResult")).to_contain_text("No model spec (unavailable: schema_invalid)")
        expect(page.locator("#cLight figure")).to_have_attribute("data-tier", re.compile("B|fallback"))
        assert page.evaluate("window.alert.toString()").startswith("function alert")
        assert page.problems == []
    finally:
        fake.stop()


# ---- Pocket: family-scoped presence of a paired phone -------------------------------------------------------------

def test_pocket_presence_shows_own_family_task(bridge, new_page, tmp_path):
    instance = tmp_path / "individual.sqlite"
    with closing(store.create(instance, time.time())) as db:
        state.set_config(db, {"enabled": True, "pocket_research": True}, time.time())
        orchestrator.submit(db, "A question from another family", time.time(), origin="pocket",
                            family=state.family_digest(db, "someone-else"))
    bridge.server.instance_db = str(instance)
    page = new_page(390, 844)
    page.goto(bridge.url)
    pair(page)
    root = page.locator(".nsf-presence")
    expect(root).to_have_attribute("data-activity", re.compile("idle|resting"), timeout=15_000)
    page.locator(".pc-toggle").click()
    expect(page.locator(".pc-status")).not_to_contain_text("another family")
    page.keyboard.press("Escape")
    nav.go(page, "presence")                   # the composer is on Presence (package 3C); pairing is on Your machine
    page.locator("#objective").fill("What is the Zephyr compiler?")
    page.locator("#researchsubmit").click()
    expect(root).to_have_attribute("data-activity", "waiting", timeout=15_000)
    page.locator(".pc-toggle").click()
    expect(page.locator(".pc-status")).to_contain_text("Zephyr")
    expect(page.locator(".pc-status")).not_to_contain_text("another family")
    assert page.problems == []


def test_quiet_is_said_in_plain_words_on_pocket(bridge, new_page, tmp_path):
    """ADR-050: the owner's quiet switch is a global condition, shown to a paired phone in plain words: the entity
    is idle or rests, its word is "Quiet", and its details say that nothing runs unless you ask. Off again, the words
    go."""
    instance = tmp_path / "individual.sqlite"
    with closing(store.create(instance, time.time())) as db:
        state.set_config(db, {"enabled": True, "pocket_research": True}, time.time())
        store.set_config(db, {"quiet": True})
    bridge.server.instance_db = str(instance)
    page = new_page(390, 844)
    page.goto(bridge.url)
    pair(page)
    root = page.locator(".nsf-presence")
    expect(root).to_have_attribute("data-activity", re.compile("idle|resting"), timeout=15_000)
    expect(page.locator(".pc-word")).to_have_text("Quiet", timeout=15_000)
    page.locator(".pc-toggle").click()
    expect(page.locator(".pc-status")).to_contain_text("Quiet: nothing runs unless you ask")
    page.keyboard.press("Escape")
    with closing(store.open_existing(instance)) as db:
        store.set_config(db, {"quiet": False})
    expect(page.locator(".pc-word")).not_to_have_text("Quiet", timeout=30_000)
    assert page.problems == []


# ---- sizes in the app: the hero on an interaction stage (console research and voice, Pocket), small indicator (Pocket nav) ---

def test_console_research_and_voice_views_stage_the_presence_as_the_hero(idle_spark, new_page):
    """Package 3B's hosts (PRESENCE_ARCHITECTURE §4.2): the hero of Presence and of Voice, beside a Workspace page
    (#stageAdjacent), small in the header elsewhere. The same element moves, without animation until package 4A's
    stage; its `data-place` stays "dock" on the stages until 4A sets it from the host's `data-stage`."""
    page = new_page(1280, 900)
    open_console(page, idle_spark)
    root = page.locator(".nsf-presence")
    expect(page.locator("#stageHero .nsf-presence")).to_have_count(1)     # landing: Presence
    expect(root).to_have_attribute("data-size", "expanded")
    loops = stats(page)["loopStarts"]
    for view, host in (("research", "#stageAdjacent"), ("voice", "#voice [data-stage='hero']")):
        nav.go(page, view)
        expect(page.locator(f"{host} .nsf-presence")).to_have_count(1)
        expect(root).to_have_attribute("data-size", "expanded")
        expect(root).to_have_attribute("data-place", "dock")
        box = page.locator(".nsf-presence .pc-svg").bounding_box()
        assert box["width"] >= 200, box
        if view == "research":     # beside the content column
            main = page.locator("#main").bounding_box()
            assert box["x"] + box["width"] <= main["x"] and box["y"] < main["y"] + 200, (box, main)
        else:                      # the voice panel beneath the entity
            dialogue = page.locator("#voice .dialogue").bounding_box()
            assert box["y"] + box["height"] <= dialogue["y"], (box, dialogue)
        page.locator(".pc-toggle").click()                          # the panel works from the stage
        expect(page.locator(".pc-panel")).to_be_visible()
        expect(page.locator(f"{host} .pc-toggle svg.pc-svg")).to_have_count(1)   # the figure stays
        panel = page.locator(".pc-panel").bounding_box()
        assert panel["x"] >= 0 and panel["x"] + panel["width"] <= 1280
        page.keyboard.press("Escape")
        expect(page.locator(".pc-toggle")).to_be_focused()
        expect(root).to_have_attribute("data-size", "expanded")
        SHOTS.mkdir(exist_ok=True)
        page.screenshot(path=str(SHOTS / f"presence-dock-{view}.png"))
    nav.go(page, "overview")
    expect(page.locator("#presence .nsf-presence")).to_have_count(1)
    expect(root).to_have_attribute("data-size", "compact")
    s = stats(page)
    assert s["paths"] == 14 and s["maxConcurrentLoops"] <= 1, s     # one SVG, one frame loop, moved not re-created
    assert page.locator("svg.pc-svg").count() == 1
    assert s["loopStarts"] - loops <= 12, s
    assert page.problems == []


def test_pocket_navigation_shows_the_small_indicator(bridge, new_page, tmp_path):
    """The small indicator in Pocket's Research entry: since package 3C the entry is in the shell's menu (owner
    decision O9 (a): the indicator goes into shell.slot('research')), so the same assertions are made with the menu
    open."""
    instance = tmp_path / "individual.sqlite"
    with closing(store.create(instance, time.time())) as db:
        state.set_config(db, {"enabled": True, "pocket_research": True}, time.time())
    bridge.server.instance_db = str(instance)
    page = new_page(390, 844)
    page.goto(bridge.url)
    pair(page)
    page.locator("#menuBtn").click()
    expect(page.locator("#navresearch")).to_be_visible(timeout=15_000)
    ind = page.locator("#navresearch svg.pc-ind")
    expect(ind).to_have_count(1)
    expect(ind).to_have_attribute("aria-hidden", "true")
    expect(page.locator("#navresearch")).to_have_accessible_name(re.compile("^Research"))
    box = ind.bounding_box()
    assert box["width"] <= 24 and box["height"] <= 24, box
    expect(page.locator(".nsf-presence")).to_have_attribute("data-concept", "present", timeout=15_000)
    page.wait_for_timeout(400)
    shown = ind.locator("path:not(.pc-off)").evaluate_all("ps => ps.map(p => p.dataset.slot)")
    assert set(shown) <= {"body", "eyeL", "eyeR"} and "body" in shown, shown     # detail simplification
    vb = [float(v) for v in ind.get_attribute("viewBox").split()]
    assert vb[2] < 100, vb                                          # framed on the body, not the whole canvas
    # the indicator follows the same engine: a state change (event-level mic capture) changes both views together
    voice(page, mic_capturing=True, speaking=False, output_muted=False, mode="voice_text", level=0.3)
    expect(page.locator(".nsf-presence")).to_have_attribute("data-concept", "listening", timeout=2000)
    page.wait_for_timeout(2000)
    # the indicator keeps today's drawing (ADR-114): the headphones the hero's Neuro wears, not the creature
    shown = ind.locator("path:not(.pc-off)").evaluate_all("ps => ps.map(p => p.dataset.slot)")
    assert sorted(shown) == ["m0", "m1", "m2"] and not {"body", "eyeL", "eyeR"} & set(shown), shown
    # its geometry is the engine's drawn scene at 1 / indicatorScale (0.9), point by point, read in one task
    drawn, mirror = page.evaluate("""async () => { const { toPath } = await import(new URL('geometry.mjs', document.querySelector('script[src*="presence"], script[type=module]').src)).catch(() => import('/presence/geometry.mjs'));
        const e = window.__nsfPresence.slots(), k = ['m0', 'm1', 'm2'];
        return [k.map((n) => toPath(e[n].points.map((v) => v / 0.9), e[n].closed)), k.map((n) => document.querySelector(`#navresearch path[data-slot=${n}]`).getAttribute('d'))]; }""")
    assert [re.sub(r"[^A-Z]", "", d) for d in drawn] == [re.sub(r"[^A-Z]", "", d) for d in mirror]
    assert all(len(nums(a)) == len(nums(b)) and max(abs(x - y) for x, y in zip(nums(a), nums(b))) < 0.02 for a, b in zip(drawn, mirror))
    # at 22 px the drawing says what the living body cannot show that small; the hero beside it is the body itself
    hero = page.locator(".nsf-presence path:not(.pc-off)").evaluate_all("ps => ps.map(p => p.dataset.slot)")
    assert {"body", "eyeL", "eyeR"} <= set(hero) and not {"m0", "m1"} & set(hero), hero
    SHOTS.mkdir(exist_ok=True)
    page.locator("header").screenshot(path=str(SHOTS / "presence-pocket-header.png"))
    page.locator("#menu").screenshot(path=str(SHOTS / "presence-pocket-nav.png"))
    s = stats(page)
    assert s["maxConcurrentLoops"] <= 1 and s["paths"] == 14, s
    assert page.problems == []


# ---- accessibility: axe on console and Pocket with the panel open ---------------------------------------------------

@pytest.mark.parametrize("theme", ["light", "dark"])
def test_presence_axe(idle_spark, bridge, new_page, theme):
    found = {}
    for name, url, size in (("console", idle_spark.url, (1280, 900)), ("pocket", bridge.url, (390, 844))):
        page = new_page(*size, bypass_csp=True)
        page.goto(url)
        expect(page.locator(".nsf-presence")).to_be_visible()
        page.locator(".pc-toggle").click()
        page.get_by_label("Theme").select_option(theme)
        # A link or entry that fades its background while the text colour changes at once, measured mid-fade, puts
        # light text on a still-light background. Contrast is read once the fades have arrived.
        page.wait_for_function("""() => !document.getAnimations().some(a => a instanceof CSSTransition
            && a.playState === 'running' && /color/.test(a.transitionProperty))""", timeout=5000)
        page.add_script_tag(path=str(AXE))
        result = page.evaluate("""axe.run(document,{resultTypes:['violations']}).then(r =>
            r.violations.map(v => ({id:v.id, impact:v.impact, nodes:v.nodes.map(n => n.target.join(' ')).slice(0,5)})))""")
        bad = [v for v in result if v["impact"] in ("serious", "critical")]
        if bad:
            found[name] = bad
        if name == "console" and theme == "dark":   # the whole console in the dark theme, view by view
            page.keyboard.press("Escape")
            for view in [e["id"] for e in nav.destinations() if e["app"] == "console"]:
                nav.go(page, view)
                page.locator("details").evaluate_all("els => els.forEach(e => e.open = true)")
                result = page.evaluate("""axe.run(document,{resultTypes:['violations']}).then(r =>
                    r.violations.map(v => ({id:v.id, impact:v.impact, nodes:v.nodes.map(n => n.target.join(' ')).slice(0,5)})))""")
                bad = [v for v in result if v["impact"] in ("serious", "critical")]
                if bad:
                    found[f"console-{view}"] = bad
        live = page.locator(".nsf-presence [aria-live=polite]")
        expect(live).to_have_count(1)
        SHOTS.mkdir(exist_ok=True)
        page.screenshot(path=str(SHOTS / f"presence-{name}-{theme}.png"))
    assert not found, found
