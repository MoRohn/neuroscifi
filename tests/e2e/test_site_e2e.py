"""The product website in a real browser: a fresh build of site/ (scripts/site/build_site.py) served under the same
/neuroscifi/ path GitHub Pages gives it, on an ephemeral port of 127.0.0.1. The entity on the page is the product's
own planner, motion engine and renderer; the hero picture is drawn by a WebGL shader (site/hero-gl.mjs) with a still
fallback. docs/site/VALIDATION.md has the measured audits; tests/test_site.py checks the build without a browser."""
import functools
import http.server
import importlib.util
import re
import threading
from pathlib import Path

import pytest
from playwright.sync_api import expect

from conftest import AXE, launch_chromium

ROOT = Path(__file__).resolve().parents[2]
SUBPATH = "neuroscifi"
# Chromium's software WebGL: the same flags on every host, so the shader runs in headless mode with or without a GPU
SOFTWARE_GL = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
NAV = ("work", "beyond", "action", "evolves", "experience", "begin")     # "At work": the walkthrough (lane j2)
TABS = ("devices", "talk", "research", "voice", "phone", "sleep")
# the hero figure of the entity (#meet); every figure is built once its place comes near the screen
HERO = "window.__site.figures.find(f => f.host.id === 'hero-entity')"


def _build(out: Path, base_url: str) -> None:
    spec = importlib.util.spec_from_file_location("site_build_site_e2e", ROOT / "scripts" / "site" / "build_site.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.build(out, base_url)


class PagesLikeHandler(http.server.SimpleHTTPRequestHandler):
    """Static files as GitHub Pages serves them: ES modules as JavaScript, and the site's own 404.html for any
    address that is not a file."""
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript",
                      ".js": "text/javascript", ".webp": "image/webp", ".svg": "image/svg+xml", ".css": "text/css"}
    not_found: Path = None

    def send_error(self, code, message=None, explain=None):
        if code != 404 or self.not_found is None:
            return super().send_error(code, message, explain)
        body = self.not_found.read_bytes()
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """The base URL of a fresh build, served under /neuroscifi/ (bound first: the build needs the port for its
    absolute addresses, which the 404 page uses)."""
    root = tmp_path_factory.mktemp("site")
    handler = type("Handler", (PagesLikeHandler,), {"not_found": root / SUBPATH / "404.html"})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(handler, directory=str(root)))
    base = f"http://127.0.0.1:{server.server_port}/{SUBPATH}/"
    _build(root / SUBPATH, base)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield base
    server.shutdown()
    server.server_close()


def opened(new_page, site, width=1440, height=900, **options):
    page = new_page(width, height, **options)
    page.goto(site)
    page.wait_for_function("() => window.__site !== undefined")
    return page


def at_hero_figure(page):
    page.locator("#hero-entity").scroll_into_view_if_needed()
    page.wait_for_function(f"() => {HERO} !== undefined")


def walk_down(page):
    """Scroll the whole page in viewport steps, so every reveal and figure has run, then back to the top."""
    height = page.evaluate("document.documentElement.scrollHeight")
    step = page.viewport_size["height"] // 2
    for y in range(0, height + step, step):
        page.evaluate("y => scrollTo({top: y, behavior: 'instant'})", y)
        page.wait_for_timeout(60)
    page.evaluate("scrollTo({top: 0, behavior: 'instant'})")


def serious_axe_violations(page):
    page.add_script_tag(path=str(AXE))
    return page.evaluate("""() => axe.run(document, {resultTypes: ['violations']}).then(r => r.violations
        .filter(v => v.impact === 'serious' || v.impact === 'critical')
        .map(v => `${v.id} (${v.impact}): ${v.nodes.slice(0, 3).map(n => n.target.join(' ')).join(' | ')}`))""")


def test_site_loads_without_console_or_page_errors(new_page, site):
    page = opened(new_page, site)
    walk_down(page)
    page.wait_for_timeout(500)
    assert page.problems == []


def test_site_hero_entity_is_drawn_by_the_product_renderer(new_page, site):
    page = opened(new_page, site)
    at_hero_figure(page)
    drawn = page.evaluate("""() => [...document.querySelectorAll('#hero-entity svg path')]
        .filter(p => (p.getAttribute('d') || '').length > 10).length""")
    assert drawn > 0


def test_site_figures_wear_the_products_living_body(new_page, site):
    page = opened(new_page, site)
    at_hero_figure(page)
    body = "() => document.querySelector('#hero-entity path[data-slot=body]').getAttribute('d')"
    first = page.evaluate(body)
    page.wait_for_timeout(1_500)
    state = page.evaluate(f"() => {{ const s = {HERO}.living; return [s.on, s.failures, !!{HERO}.engine.skin]; }}")
    assert state == [True, 0, True] and page.evaluate(body) != first
    page.locator("#hero-states button", has_text="Thinking").click()
    page.wait_for_function(f"() => {HERO}.living.body.expressing !== null")      # work is expressed, as in the product
    assert page.problems == []


def test_site_hero_tour_advances_by_itself(new_page, site):
    page = opened(new_page, site)
    at_hero_figure(page)
    expect(page.locator("#hero-state-word")).not_to_have_text("Present", timeout=8_000)
    assert page.evaluate(f"{HERO}.concept") != "present"
    assert page.problems == []


def test_site_hero_pause_holds_the_shown_state(new_page, site):
    page = opened(new_page, site)
    at_hero_figure(page)
    pause = page.locator("#hero-pause")
    pause.click()
    expect(pause).to_have_attribute("aria-pressed", "true")
    expect(pause).to_have_text("Play")
    word = page.locator("#hero-state-word").text_content()
    page.wait_for_timeout(5_600)                     # longer than one step of the tour (4.6 s)
    expect(page.locator("#hero-state-word")).to_have_text(word)


def test_site_hero_state_button_shows_that_state_and_pauses(new_page, site):
    page = opened(new_page, site)
    at_hero_figure(page)
    button = page.locator("#hero-states button", has_text="Asking you")
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#hero-states button[aria-pressed='true']")).to_have_count(1)
    expect(page.locator("#hero-state-word")).to_have_text("Asking you")
    expect(page.locator("#hero-pause")).to_have_attribute("aria-pressed", "true")
    assert page.evaluate(f"{HERO}.concept") == "asking"
    assert "asking you" in page.locator("#hero-entity").get_attribute("aria-label")


TALK = "window.__site.figures.find(f => f.host.id === 'talk-entity')"


def test_site_talk_figure_takes_shape_from_the_lines_beside_it(new_page, site):
    """The product's own rules read the page's lines, and its own words name the shape (docs/presence/SEMANTIC_FORM.md)."""
    page = opened(new_page, site)
    page.locator("#talk-entity").scroll_into_view_if_needed()
    page.wait_for_function(f"() => {TALK} !== undefined")
    lines = page.locator("#talk-lines li")
    expect(lines.nth(0)).to_have_attribute("aria-current", "step")
    expect(page.locator("#talk-shape")).to_contain_text("two against each other")
    expect(lines.nth(1)).to_have_attribute("aria-current", "step", timeout=12_000)
    expect(page.locator("#talk-shape")).to_contain_text("one resting on another")
    expect(page.locator("#talk-lines li[aria-current]")).to_have_count(1)
    pause = page.locator("#talk-pause")
    pause.click()
    expect(pause).to_have_text("Play")
    page.wait_for_timeout(7_000)                     # longer than one line (6 s)
    expect(lines.nth(1)).to_have_attribute("aria-current", "step")
    assert page.evaluate(f"{TALK}.living.failures") == 0 and page.problems == []


def test_site_reduced_motion_stills_every_animation_but_the_figure(new_page, site):
    """Reduced motion stills the page (the hero picture, the tour, the walkthrough), never the entity: it always moves,
    as in the product (owner decision 2026-12-15, ADR-148)."""
    page = opened(new_page, site, reduced_motion="reduce")
    walk_down(page)
    state = page.evaluate("""() => ({
        built: window.__site.figures.length,
        reduced: window.__site.figures.map(f => f.engine.reduced),
        running: window.__site.figures.filter(f => f.player.stats.running).length,
        frames: window.__site.figures.reduce((s, f) => s + f.player.stats.frames, 0),
        hero: document.getElementById('hero').className,
        gl: window.__site.heroGl,
        paused: document.getElementById('hero-pause').getAttribute('aria-pressed')})""")
    assert state["built"] == 7 and not any(state["reduced"]), state
    assert state["frames"] > 0, state
    assert page.evaluate("window.__site.figures.every(f => !!f.engine.skin)")       # the living body, not a drawn scene
    assert "gl-still" in state["hero"].split() and state["gl"] is None, state
    assert state["paused"] == "true", state
    at_hero_figure(page)
    hero_frames = f"{HERO}.player.stats.frames"
    frames = page.evaluate(hero_frames)
    page.wait_for_timeout(5_000)                     # the tour does not move by itself, the figure does
    expect(page.locator("#hero-state-word")).to_have_text("Present")
    assert page.evaluate(f"{HERO}.player.stats.running") is True and page.evaluate(hero_frames) > frames
    assert page.problems == []


@pytest.fixture(scope="module")
def software_gl(browser):
    """A Chromium of its own that draws WebGL in software (SwiftShader) on every host, GPU or not."""
    gl_browser = launch_chromium(browser.browser_type, SOFTWARE_GL)
    yield gl_browser
    gl_browser.close()


def gl_page(software_gl, address):
    page = software_gl.new_page(viewport={"width": 1440, "height": 900})
    page.problems = []
    page.on("pageerror", lambda e: page.problems.append(str(e)))
    page.on("console", lambda m: page.problems.append(m.text) if m.type == "error" else None)
    page.goto(address)
    page.wait_for_function("() => window.__site !== undefined")
    return page


@pytest.mark.chromium_only("the software WebGL flags (SwiftShader) are Chromium command-line flags")
def test_site_webgl_hero_runs_and_changes_over_time(software_gl, site):
    page = gl_page(software_gl, site + "?gl=software")      # the shader runs even when drawn in software
    try:
        page.wait_for_function("() => document.getElementById('hero').classList.contains('gl-on')", timeout=15_000)
        first = page.evaluate("window.__site.heroGl.state.frames")
        hero = page.locator("#hero")
        before = hero.screenshot()
        page.wait_for_timeout(2_000)
        after = hero.screenshot()
        later = page.evaluate("window.__site.heroGl.state.frames")
        assert later > first, (first, later)
        assert before != after, "the hero did not change in 2 s"
        assert page.problems == []
    finally:
        page.close()


@pytest.mark.chromium_only("the software WebGL flags (SwiftShader) are Chromium command-line flags")
def test_site_software_webgl_shows_the_drifting_still_picture(software_gl, site):
    page = gl_page(software_gl, site)
    try:
        expect(page.locator("#hero")).to_have_class(re.compile(r"\bgl-off\b"))
        assert page.evaluate("window.__site.heroGl") is None
        assert page.locator(".hero-gl").count() == 0
        assert page.locator("#hero-img").evaluate("e => getComputedStyle(e).animationName").startswith("drift")
        assert page.problems == []
    finally:
        page.close()


def test_site_tabs_follow_the_aria_keyboard_pattern(new_page, site):
    page = opened(new_page, site)
    tab = {name: page.locator(f"#tab-{name}") for name in TABS}
    panel = {name: page.locator(f"#panel-{name}") for name in TABS}

    def shown(name):
        expect(tab[name]).to_have_attribute("aria-selected", "true")
        expect(tab[name]).to_be_focused()
        expect(tab[name]).to_have_attribute("tabindex", "0")
        expect(panel[name]).to_be_visible()
        for other in TABS:
            if other != name:
                expect(tab[other]).to_have_attribute("aria-selected", "false")
                expect(tab[other]).to_have_attribute("tabindex", "-1")
                expect(panel[other]).to_be_hidden()

    tab["devices"].focus()
    page.keyboard.press("ArrowRight")
    shown("talk")
    page.keyboard.press("End")
    shown("sleep")
    page.keyboard.press("ArrowRight")                # wraps to the first
    shown("devices")
    page.keyboard.press("ArrowLeft")                 # and back to the last
    shown("sleep")
    page.keyboard.press("Home")
    shown("devices")


def test_site_nav_links_scroll_to_their_sections(new_page, site):
    page = opened(new_page, site)
    for name in NAV:
        page.locator(f".top-nav a[href='#{name}']").click()
        page.wait_for_function("id => Math.abs(document.getElementById(id).getBoundingClientRect().top) < 40", arg=name)
        assert page.evaluate("location.hash") == f"#{name}"


def test_site_header_emblem_is_named_neuroscifi(new_page, site):
    page = opened(new_page, site)
    expect(page.locator(".top-mark")).to_have_accessible_name(re.compile("NeuroSciFi"))


@pytest.mark.parametrize("scheme,width,height", [("light", 1440, 900), ("dark", 1440, 900), ("light", 390, 844)],
                         ids=["light-desktop", "dark-desktop", "light-390"])
def test_site_has_no_serious_axe_violations(new_page, site, scheme, width, height):
    # bypass_csp only so that axe can be injected; the other tests run under the page's own policy
    page = opened(new_page, site, width, height, color_scheme=scheme, bypass_csp=True)
    expect(page.locator("html")).to_have_attribute("data-theme", scheme)
    walk_down(page)
    page.wait_for_timeout(800)                       # the reveal transitions end
    assert serious_axe_violations(page) == []


@pytest.mark.parametrize("width", [320, 1440])
def test_site_header_theme_controls_follow_system_and_persist_across_pages(new_page, site, width):
    page = opened(new_page, site, width, 844, color_scheme="dark", reduced_motion="reduce")
    picker = page.get_by_role("radiogroup", name="Theme")
    expect(picker).to_be_in_viewport(ratio=1)
    expect(picker.get_by_role("radio", name="Follow system")).to_be_checked()
    expect(page.locator("#hero")).to_have_css("background-color", "rgb(13, 17, 23)")
    page.emulate_media(color_scheme="light")
    expect(page.locator("#hero")).to_have_css("background-color", "rgb(255, 255, 255)")
    expect(page.locator("#top .mark-light")).to_be_visible()

    picker.get_by_role("radio", name="Dark").check()
    expect(page.locator("#top .mark-dark")).to_be_visible()
    expect(page.locator("#theme-pref")).to_have_value("dark")
    expect(page.locator("#hero")).to_have_css("background-color", "rgb(13, 17, 23)")
    page.reload()
    expect(picker.get_by_role("radio", name="Dark")).to_be_checked()
    page.locator("#hero .btn-primary").click()
    expect(picker.get_by_role("radio", name="Dark")).to_be_checked()
    expect(page.locator("body")).to_have_css("background-color", "rgb(13, 17, 23)")
    page.locator("#theme-pref").select_option("light")
    expect(picker.get_by_role("radio", name="Light")).to_be_checked()
    page.emulate_media(color_scheme="dark")
    expect(page.locator("html")).to_have_attribute("data-theme-pref", "light")
    expect(page.locator("body")).to_have_css("background-color", "rgb(255, 255, 255)")
    picker.get_by_role("radio", name="Light").press("ArrowLeft")
    expect(page.locator("#theme-pref")).to_have_value("system")
    expect(page.locator("body")).to_have_css("background-color", "rgb(13, 17, 23)")
    assert page.problems == []


def test_site_404_page_renders_at_a_deep_address(new_page, site):
    page = new_page(1440, 900)
    failed = []
    page.on("response", lambda r: failed.append(r.url) if r.status >= 400 else None)
    address = site + "no/such/page"
    response = page.goto(address)
    assert response.status == 404
    page.get_by_role("radio", name="Dark").check()
    expect(page.locator("html")).to_have_attribute("data-theme-pref", "dark")
    expect(page.locator("h1")).to_have_text("Nothing lives at this address.")
    expect(page.locator("a.btn-primary")).to_have_attribute("href", site)
    # its stylesheet arrived from the site root: the primary button is styled as a pill
    assert page.locator("a.btn-primary").evaluate("e => getComputedStyle(e).borderRadius") not in ("", "0px")
    assert failed == [address], "only the page itself answers 404; its scripts, styles and icon load"
    # Chromium logs the document's own 404 status as a console error; nothing else may be logged
    assert page.problems == ["Failed to load resource: the server responded with a status of 404 (Not Found)"]


# ---- the walkthrough (lane j2; told by itself since lane s2): recorded replays drawn by the product's own Presence
# and answer forms, and the screens of Discover the rest. No step buttons: each part plays while in view, holds while
# pointed at or focused, and has one quiet control (Pause, Play, Replay); reduced motion shows the end, still.
WALK_FILES = re.compile(r"/(walk\.mjs|app/presence\.mjs|app/answer-frame\.mjs|app/replays/[^/]+\.json)$")
STEP_BUTTONS = ("#work-play", "#work-prev", "#work-next", "#change-correct", "#change-withdraw", "#change-next", "#change-back")
LAST = 14                                           # the run's last reading: waiting for your answer


def at_work(page):
    page.locator("#work").scroll_into_view_if_needed()
    page.wait_for_function("() => window.__walk && window.__walk.work && window.__walk.change && window.__walk.rest")


def into_view(page, selector):
    page.evaluate("s => document.querySelector(s).scrollIntoView({behavior: 'instant', block: 'center'})", selector)


def test_site_walkthrough_is_not_loaded_at_first_paint(new_page, site):
    page = new_page(1440, 900)
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    page.goto(site)
    page.wait_for_function("() => window.__site !== undefined")
    page.wait_for_timeout(1_500)
    assert [u for u in asked if WALK_FILES.search(u)] == [], "the replays load on request, not with the page"
    assert [u for u in asked if "/img/" in u and "/img/connectome-" not in u] == [], "only the hero picture at first"
    at_work(page)
    loaded = {WALK_FILES.search(u).group(1) for u in asked if WALK_FILES.search(u)}
    assert {"walk.mjs", "app/presence.mjs", "app/answer-frame.mjs"} <= loaded
    assert sum(x.startswith("app/replays/") for x in loaded) == 3, loaded
    assert page.problems == []


@pytest.mark.parametrize("width,height", [(1440, 900), (820, 1180), (390, 844)])
def test_site_walkthrough_moves_nothing_when_it_loads(new_page, site, width, height):
    # the figure's, the stage's and the controls' room is kept before the script arrives: a reader scrolling past
    # sees no jump, nor while the parts tell themselves
    page = opened(new_page, site, width, height)
    heights = "() => ['work', 'change', 'meet', 'rest'].map(id => document.getElementById(id).getBoundingClientRect().height)"
    before = page.evaluate(heights)
    page.evaluate("document.getElementById('change').scrollIntoView({behavior: 'instant'})")
    page.wait_for_function("() => window.__walk && window.__walk.work && window.__walk.change && window.__walk.rest")
    page.wait_for_function("() => window.__walk.change.story.playing")
    page.wait_for_timeout(4_200)                                       # the change arrives
    assert page.evaluate("window.__walk.change.state") == "arrives"
    page.evaluate("document.getElementById('meet').scrollIntoView({behavior: 'instant'})")
    page.wait_for_function(f"() => {HERO} !== undefined")              # the figure below is built too
    page.wait_for_timeout(300)
    assert page.evaluate(heights) == before


def test_site_walkthrough_reads_whole_without_script(new_page, site):
    page = new_page(1440, 900, java_script_enabled=False)
    page.goto(site)
    expect(page.locator("#hero-img")).to_be_visible()
    expect(page.locator("#work-steps li")).to_have_count(6)
    expect(page.locator("#work-yours")).to_be_visible()               # the decision is said, without motion
    expect(page.locator("#work-pause")).to_be_hidden()                # kept in place, out of sight and of the tab order
    expect(page.locator("#work-presence img")).to_be_visible()        # the still stands in for the figure
    expect(page.locator("#work .replay-label")).to_be_visible()
    expect(page.locator("#work .signal-note")).to_be_attached()       # in the details: the picture stays still here
    expect(page.locator("#change-stage")).to_be_hidden()              # the written-out text stands in for the stage
    expect(page.locator("#change-text del")).to_have_text("The Willow Park picnic is on 14 March 2027.")
    expect(page.locator("#change-text ins")).to_have_text("The Willow Park picnic is on 21 March 2027.")
    expect(page.locator("#change-text .replay-label")).to_have_count(2)
    expect(page.locator("#change-text")).to_contain_text("Nothing changed.")
    expect(page.locator("#change-text")).to_contain_text("(post6.example, a test address)")
    for selector in STEP_BUTTONS:
        expect(page.locator(selector)).to_have_count(0)
    # every screen of Discover the rest stands in view, one under another, with its caption
    for frame in page.locator("#rest .seq-frame").all():
        expect(frame).to_be_visible()
    assert page.locator("#rest .seq-frame").count() == 10
    expect(page.locator("#rest-pause")).to_be_hidden()
    # the recordings and the guided page's example are real links
    for href in page.locator("#work a, #change a").evaluate_all("as => as.map(a => a.href)"):
        if href.startswith(site):
            assert page.request.get(href).status == 200, href
    page.goto(site + "get/")
    expect(page.locator("#try")).to_contain_text("nsf check")


def test_site_follow_one_decision_plays_by_itself_and_rests_on_your_decision(new_page, site):
    page = opened(new_page, site)
    at_work(page)
    for selector in STEP_BUTTONS:
        expect(page.locator(selector)).to_have_count(0)
    expect(page.locator("#work .replay-label")).to_be_visible()
    expect(page.locator("#work .replay-label")).to_have_text("Recorded example")
    page.wait_for_function("() => window.__walk.work.playing")        # in view: it plays, nobody pressed anything
    page.wait_for_function("() => window.__walk.work.at >= 2", timeout=6_000)
    expect(page.locator("#work-steps li[aria-current='step']")).to_have_count(1)
    expect(page.locator("#work-steps li[data-at='done']").first).to_be_attached()   # the stages already passed recede
    expect(page.locator("#work-status")).to_have_text("")              # nothing is announced while it plays
    page.wait_for_function(f"() => window.__walk.work.at === {LAST} && !window.__walk.work.playing", timeout=25_000)
    expect(page.locator("#work-steps li[aria-current='step']")).to_contain_text("Waiting for your answer")
    expect(page.locator("#work-steps li[data-at='done']")).to_have_count(5)
    expect(page.locator("#work-yours")).to_be_visible()
    expect(page.locator("#work-pause")).to_have_accessible_name("Replay")
    expect(page.locator("#work-status")).to_have_text(re.compile(r"^The recording has ended: Waiting for your answer"))
    assert page.evaluate("window.__walk.work.presence.server.primary.concept") == "asking"
    assert page.evaluate("[...document.querySelectorAll('#work-presence svg path')].length") > 0
    page.wait_for_timeout(1_500)
    assert page.evaluate("window.__walk.work.at") == LAST               # it rests on the end, never snaps back
    page.locator("#work-pause").focus()
    page.keyboard.press("Enter")                                       # Replay: from the start, by itself again
    page.wait_for_function("() => window.__walk.work.at < 3 && window.__walk.work.playing")
    expect(page.locator("#work-pause")).to_be_focused()                # the focus stays where it was
    expect(page.locator("#work-pause")).to_have_accessible_name("Pause")
    assert page.problems == []


def test_site_follow_one_decision_pauses_by_its_control_by_focus_and_out_of_view(new_page, site):
    page = opened(new_page, site)
    at_work(page)
    page.wait_for_function("() => window.__walk.work.at >= 1")
    pause = page.locator("#work-pause")
    pause.focus()                                                      # the control itself never holds the replay
    assert page.evaluate("window.__walk.work.story.held") is False
    page.keyboard.press("Enter")
    expect(pause).to_have_accessible_name("Play")
    at = page.evaluate("window.__walk.work.at")
    page.wait_for_timeout(3_000)
    assert page.evaluate("window.__walk.work.at") == at and page.evaluate("window.__walk.work.playing") is False
    page.keyboard.press("Space")
    expect(pause).to_have_accessible_name("Pause")
    page.wait_for_function("() => window.__walk.work.playing")
    # the focus in the figure holds it, and leaving lets it go on
    page.locator("#work-presence .pc-toggle").focus()
    assert page.evaluate("window.__walk.work.story.held") is True and page.evaluate("window.__walk.work.playing") is False
    pause.focus()
    page.wait_for_function("() => window.__walk.work.playing")
    # out of view it waits where it was
    page.evaluate("document.getElementById('begin').scrollIntoView({behavior: 'instant'})")
    page.wait_for_function("() => !window.__walk.work.playing")
    at = page.evaluate("window.__walk.work.at")
    page.wait_for_timeout(2_500)
    assert page.evaluate("window.__walk.work.at") == at
    assert page.problems == []


def test_site_change_one_fact_tells_both_journeys_by_itself(new_page, site):
    page = opened(new_page, site)
    into_view(page, "#change-stage")
    page.wait_for_function("() => window.__walk && window.__walk.change && window.__walk.change.story.playing")
    for selector in STEP_BUTTONS:
        expect(page.locator(selector)).to_have_count(0)
    expect(page.locator("#change-stage .replay-label")).to_be_visible()
    shown = page.locator("#change-view .jphase.on").filter(visible=True)
    seen = []
    for _ in range(300):                                               # every state, in order, nobody pressing anything
        state = page.evaluate("window.__walk.change.state")
        if not seen or seen[-1] != state:
            seen.append(state)
            expect(shown).to_have_count(1)
            expect(page.locator(f"#change-view .jphase[data-state='{state}']")).to_be_visible()
            expect(page.locator("#change-status")).to_have_text("" if len(seen) < 6 else re.compile("Both journeys shown"))
        if page.evaluate("window.__walk.change.story.done"):
            break
        page.wait_for_timeout(100)
    assert seen == ["left", "arrives", "accepted", "permitted", "withdrawn", "withdrawn-after"], seen
    expect(page.locator("#jtab-permission")).to_have_attribute("aria-selected", "true")
    expect(page.locator("#change-pause")).to_have_accessible_name("Replay")
    view = page.locator("#change-view .jphase.on").filter(visible=True)
    expect(view).to_contain_text("could not finish the task")
    expect(view.locator(".file[data-mark='remained']")).to_have_count(3)   # what remained, left in place and quiet
    expect(view.locator("del code")).to_have_text("~/Lists")            # what changed: the permission
    expect(page.locator("#change-status")).to_have_text(re.compile("Both journeys shown"))
    # the details hold the written-out text, the classed updates and the product's own answer forms
    expect(page.locator("#change-text")).to_be_hidden()
    page.locator("#change-tech > summary").click()
    expect(page.locator("#change-tech #change-text")).to_be_visible()
    expect(page.locator("#change-tech .change-updates tbody tr")).to_have_count(10)
    expect(page.locator("#change-tech .answerframe").first).to_be_visible()
    assert page.locator("#change-tech a[href*='.example']").count() == 0   # test addresses are words, not links
    assert page.problems == []


def test_site_change_one_fact_journeys_are_tabs_by_keyboard(new_page, site):
    page = opened(new_page, site)
    into_view(page, "#change-stage")
    page.wait_for_function("() => window.__walk && window.__walk.change && window.__walk.change.story.playing")
    first, second = page.locator("#jtab-correction"), page.locator("#jtab-permission")
    expect(page.locator(".jtabs")).to_be_visible()
    first.focus()
    page.keyboard.press("ArrowRight")
    expect(second).to_be_focused()
    expect(second).to_have_attribute("aria-selected", "true")
    expect(second).to_have_attribute("tabindex", "0")
    expect(first).to_have_attribute("tabindex", "-1")
    expect(page.locator("#journey-permission")).to_be_visible()
    assert page.evaluate("window.__walk.change.state") == "permitted"    # told from its start
    page.wait_for_function("() => window.__walk.change.story.playing")   # and it goes on by itself
    page.keyboard.press("ArrowRight")                                    # wraps to the first
    expect(first).to_be_focused()
    assert page.evaluate("window.__walk.change.state") == "left"
    page.keyboard.press("End")
    expect(second).to_be_focused()
    page.keyboard.press("Home")
    expect(first).to_be_focused()
    expect(page.locator("#journey-correction")).to_be_visible()
    expect(page.locator("#journey-permission")).to_be_hidden()
    assert page.problems == []


def test_site_walkthrough_under_reduced_motion_shows_the_end_still(new_page, site):
    page = opened(new_page, site, reduced_motion="reduce")
    page.locator("#hero-work").click()
    page.wait_for_function("() => location.hash === '#work'")
    page.wait_for_function("() => window.__walk && window.__walk.work && window.__walk.change && window.__walk.rest")
    page.wait_for_timeout(2_500)
    state = page.evaluate("({signal: window.__site.signal, at: window.__walk.work.at, playing: window.__walk.work.playing})")
    assert state == {"signal": None, "at": LAST, "playing": False}, state   # the end at once, and nothing moves
    expect(page.locator("#hero")).to_have_class(re.compile(r"\bgl-still\b"))
    expect(page.locator("#work-steps li[aria-current='step']")).to_contain_text("Waiting for your answer")
    expect(page.locator("#work-yours")).to_be_visible()
    expect(page.locator("#work-pause")).to_have_accessible_name("Replay")
    expect(page.locator("#work-status")).to_have_text("")              # nothing played, nothing to announce
    into_view(page, "#change-stage")
    page.wait_for_timeout(2_000)
    assert page.evaluate("window.__walk.change.state") == "accepted"    # the correction's end, still
    assert page.evaluate("window.__walk.change.story.playing") is False
    expect(page.locator("#change-text")).to_be_visible()                # and the written-out text in view
    page.locator("#jtab-permission").click()
    assert page.evaluate("window.__walk.change.state") == "withdrawn-after"
    page.wait_for_timeout(6_000)                                       # longer than any moment's stay
    assert page.evaluate("window.__walk.change.state") == "withdrawn-after"
    expect(page.locator("#change-pause")).to_have_accessible_name("Replay")
    # Discover the rest: every screen stands in view, none steps by itself, and there is nothing to pause
    into_view(page, "#seq-outputs")
    for frame in page.locator("#rest .seq-frame").all():
        expect(frame).to_be_visible()
    expect(page.locator("#rest-pause")).to_be_hidden()
    assert page.problems == []


def test_site_rest_screens_step_by_themselves_and_pause(new_page, site):
    page = opened(new_page, site)
    into_view(page, "#seq-outputs")
    page.wait_for_function("() => window.__walk && window.__walk.rest")
    item = "window.__walk.rest.items.find(i => i.seq.id === 'seq-outputs')"
    expect(page.locator("#seq-outputs .seq-frame.on")).to_be_visible()
    expect(page.locator("#seq-outputs .seq-frame").filter(visible=True)).to_have_count(1)   # one screen in one frame
    page.wait_for_function(f"() => {item}.at === 1", timeout=8_000)
    expect(page.locator("#seq-outputs .seq-frame.on figcaption")).to_contain_text("July has the tallest bar")
    expect(page.locator("#seq-outputs .seq-dots i.on")).to_have_count(1)
    pause = page.locator("#rest-pause")
    expect(pause).to_have_accessible_name("Pause the screens")
    pause.click()
    expect(pause).to_have_accessible_name("Play the screens")
    into_view(page, "#seq-outputs")
    page.wait_for_timeout(6_000)                                       # longer than one screen's stay
    assert page.evaluate(f"{item}.at") == 1
    pause.click()
    into_view(page, "#seq-outputs")
    page.wait_for_function(f"() => {item}.at === 2", timeout=8_000)
    # every image of the section is still a lazy one, and a single-screen item has no bars
    assert page.locator("#rest img:not([loading='lazy'])").count() == 0
    expect(page.locator("#seq-learning .seq-dots")).to_have_count(0)
    assert page.problems == []


@pytest.mark.parametrize("width,text", [(320, "100%"), (640, "200%")], ids=["320", "640-at-200-percent-text"])
def test_site_walkthrough_has_no_horizontal_scroll(new_page, site, width, text):
    page = opened(new_page, site, width, 800)
    page.evaluate("t => { document.documentElement.style.fontSize = t; }", text)
    at_work(page)
    for selector in ("#work-stage", "#change-stage", "#seq-outputs", "#seq-action"):
        into_view(page, selector)
        page.wait_for_timeout(200)
        assert page.evaluate("document.documentElement.scrollWidth") <= width, selector
        wide = page.evaluate("""s => [...document.querySelectorAll(s + ' *')].filter(e => e.getBoundingClientRect().right > innerWidth + 1)
            .map(e => e.className || e.tagName).slice(0, 5)""", selector)
        assert wide == [], (selector, wide)
    assert page.problems == []


@pytest.mark.chromium_only("the software WebGL flags (SwiftShader) are Chromium command-line flags")
def test_site_see_neuro_at_work_sends_a_signal_along_a_strand(software_gl, site):
    page = gl_page(software_gl, site + "?gl=software")
    try:
        page.wait_for_function("() => document.getElementById('hero').classList.contains('gl-on')", timeout=15_000)
        # the signal itself is shown, not described: the note in the details is not drawn even when they are open
        assert page.locator("#work .signal-note").evaluate("e => getComputedStyle(e).display") == "none"
        page.evaluate("window.__seen = []; setInterval(() => window.__seen.push(...window.__site.heroGl.state.bursts"
                      ".filter(b => b.s === .25).map(b => b.x)), 50)")
        page.locator("#hero-work").click()
        page.wait_for_function("() => window.__site.signal === 'done'", timeout=10_000)
        xs = page.evaluate("window.__seen")
        assert len(set(xs)) >= 3 and max(xs) > min(xs), xs           # it moved along the picture, rightward
        page.wait_for_function("() => location.hash === '#work' && window.__walk && window.__walk.work")
        page.wait_for_function("() => window.__walk.work.playing", timeout=5_000)
        assert page.problems == []
    finally:
        page.close()


@pytest.mark.chromium_only("the software WebGL flags (SwiftShader) are Chromium command-line flags")
def test_site_without_webgl_see_neuro_at_work_is_a_plain_link(software_gl, site):
    page = gl_page(software_gl, site)
    try:
        expect(page.locator("#hero")).to_have_class(re.compile(r"\bgl-off\b"))
        page.locator("#work .tech > summary").click()
        expect(page.locator("#work .signal-note")).to_be_visible()     # the details' note stands in for the signal
        page.locator("#hero-work").click()
        page.wait_for_function("() => location.hash === '#work' && window.__walk && window.__walk.work")
        assert page.evaluate("window.__site.signal") is None
        assert page.problems == []
    finally:
        page.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_site_walkthrough_states_have_no_serious_axe_violations(new_page, site, scheme):
    page = opened(new_page, site, 390, 844, color_scheme=scheme, bypass_csp=True, reduced_motion="reduce")
    at_work(page)
    assert serious_axe_violations(page) == []                          # the ends, still: work, the correction, rest
    page.locator("#jtab-permission").click()
    page.locator("#change-tech > summary").click()
    assert serious_axe_violations(page) == []


def test_site_walkthrough_in_motion_has_no_serious_axe_violations(new_page, site):
    page = opened(new_page, site, 1440, 900, bypass_csp=True)
    into_view(page, "#change-stage")
    page.wait_for_function("() => window.__walk && window.__walk.change && window.__walk.change.state === 'arrives'", timeout=8_000)
    page.locator("#change-pause").click()                              # held on the arrival, its fade-in done
    page.wait_for_timeout(1_200)
    assert page.evaluate("window.__walk.change.state") == "arrives"
    assert serious_axe_violations(page) == []


@pytest.mark.parametrize("width,height", [(320, 568), (390, 844), (1440, 900)])
def test_decision_after_skipping_the_recording(new_page, site, width, height):
    page = opened(new_page, site, width, height, reduced_motion="reduce")
    expect(page.locator("#hero-h")).to_have_text("An agent that learns and adapts to you")
    page.locator("#skip-work").click()
    page.locator("#example-keep").click()
    expect(page.locator("#example-result")).to_contain_text("later answers")
    expect(page.locator("#example-again")).to_be_focused()
    page.locator("#example-again").click()
    expect(page.locator("#example-keep")).to_be_focused()
    page.locator("#example-pass").click()
    expect(page.locator("#example-result")).to_contain_text("Nothing was added")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("width", [320, 390, 1280])
def test_console_examples_expose_the_report_and_reset_the_choice(new_page, site, width):
    page = opened(new_page, site, width, 840, reduced_motion="reduce")
    into_view(page, "#work-stage")
    page.wait_for_selector("#work-pause:not([data-pending])")
    for action, label in (("keep", "Accept"), ("pass", "Reject")):
        control = page.locator(f"#example-{action}")
        expect(control).to_have_accessible_name(label)
        assert 44 <= control.bounding_box()["height"] <= 60
    page.locator("#example-choice summary").click()
    expect(page.locator("#work-report")).to_be_visible()
    page.locator("#example-keep").click()
    page.locator("#work-pause").click()
    expect(page.locator("#example-keep")).to_be_visible()
    expect(page.locator("#example-again")).to_be_hidden()
    for tab, expected in (("correction", "21 March 2027"), ("permission", "could not finish the task")):
        page.locator(f"#jtab-{tab}").click()
        phase = page.locator(f"#journey-{tab} .jphase.on")
        phase.locator(".inspect > summary").click()
        phase.locator(".console-report > summary").click()
        expect(phase.locator(".answerframe")).to_be_visible()
        expect(phase.locator(".answerframe")).to_contain_text(expected)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.evaluate("""() => {
      const ids = [...document.querySelectorAll('#change [id]')].map(el => el.id);
      return new Set(ids).size === ids.length;
    }""")


def test_discover_full_size_links_follow_the_selected_theme(new_page, site):
    page = opened(new_page, site, 390, 844, reduced_motion="reduce")
    links = page.locator("#rest a.frame")
    expect(links).to_have_count(7)
    for theme in ("dark", "light"):
        page.locator("#theme-pref").select_option(theme)
        for link in links.all():
            expect(link).to_be_visible()
            expect(link).to_have_attribute("href", re.compile(f"-{theme}\\.webp$"))
            assert link.get_attribute("href") == link.locator("img").get_attribute("src")
        expect(page.locator(".away-shot a")).to_have_attribute("href", f"img/rest-card-{theme}.webp")
    page.get_by_role("link", name="Open full-size grocery comparison request").click()
    expect(page).to_have_url(re.compile(r"/img/omnimind-kept-light\.webp$"))
    assert page.locator("img").evaluate("img => img.naturalWidth") > 390
