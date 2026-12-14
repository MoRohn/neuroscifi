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
TABS = ("devices", "research", "voice", "phone", "sleep")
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


def test_site_reduced_motion_stills_every_animation(new_page, site):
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
    assert state["built"] == 5 and all(state["reduced"]), state
    assert state["running"] == 0 and state["frames"] == 0, state
    assert "gl-still" in state["hero"].split() and state["gl"] is None, state
    assert state["paused"] == "true", state
    at_hero_figure(page)
    page.wait_for_timeout(5_000)                     # the tour does not move by itself either
    expect(page.locator("#hero-state-word")).to_have_text("Present")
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
    shown("research")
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


def test_site_404_page_renders_at_a_deep_address(new_page, site):
    page = new_page(1440, 900)
    failed = []
    page.on("response", lambda r: failed.append(r.url) if r.status >= 400 else None)
    address = site + "no/such/page"
    response = page.goto(address)
    assert response.status == 404
    expect(page.locator("h1")).to_have_text("Nothing lives at this address.")
    expect(page.locator("a.btn-primary")).to_have_attribute("href", site)
    # its stylesheet arrived from the site root: the primary button is styled as a pill
    assert page.locator("a.btn-primary").evaluate("e => getComputedStyle(e).borderRadius") not in ("", "0px")
    assert failed == [address], "only the page itself answers 404; its scripts, styles and icon load"
    # Chromium logs the document's own 404 status as a console error; nothing else may be logged
    assert page.problems == ["Failed to load resource: the server responded with a status of 404 (Not Found)"]


# ---- the walkthrough (lane j2): recorded replays drawn by the product's own Presence and answer forms ----
WALK_FILES = re.compile(r"/(walk\.mjs|app/presence\.mjs|app/answer-frame\.mjs|app/replays/[^/]+\.json)$")


def at_work(page):
    page.locator("#work").scroll_into_view_if_needed()
    page.wait_for_function("() => window.__walk && window.__walk.work && window.__walk.change")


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
    # the figures' and the buttons' room is kept before the script arrives: a reader scrolling past sees no jump
    page = opened(new_page, site, width, height)
    heights = "() => ['work', 'change', 'meet', 'rest'].map(id => document.getElementById(id).getBoundingClientRect().height)"
    before = page.evaluate(heights)
    page.evaluate("document.getElementById('change').scrollIntoView({behavior: 'instant'})")
    page.wait_for_function("() => window.__walk && window.__walk.work && window.__walk.change")
    page.evaluate("document.getElementById('meet').scrollIntoView({behavior: 'instant'})")
    page.wait_for_function(f"() => {HERO} !== undefined")              # the figure below is built too
    page.wait_for_timeout(300)
    assert page.evaluate(heights) == before


def test_site_walkthrough_reads_whole_without_script(new_page, site):
    page = new_page(1440, 900, java_script_enabled=False)
    page.goto(site)
    expect(page.locator("#hero-img")).to_be_visible()
    expect(page.locator("#work .signal-note")).to_be_visible()
    expect(page.locator("#work-steps li")).to_have_count(6)
    expect(page.locator("#work-controls")).to_be_hidden()            # kept in place, out of sight and of the tab order
    expect(page.locator("#work-presence img")).to_be_visible()        # the still stands in for the figure
    expect(page.locator("#change-controls")).to_be_hidden()
    expect(page.locator("#change-text del")).to_have_text("The Atlas report deadline is 14 March 2027.")
    expect(page.locator("#change-text ins")).to_have_text("The Atlas report deadline is 21 March 2027.")
    expect(page.locator("#change-text .replay-label")).to_have_count(2)
    expect(page.locator("#change-text")).to_contain_text("nothing was changed")
    # the recordings and the guided page's example are real links
    for href in page.locator("#work a, #change a").evaluate_all("as => as.map(a => a.href)"):
        if href.startswith(site):
            assert page.request.get(href).status == 200, href
    page.goto(site + "get/")
    expect(page.locator("#try")).to_contain_text("nsf check")


def test_site_walkthrough_replay_steps_by_keyboard(new_page, site):
    page = opened(new_page, site)
    at_work(page)
    play = page.locator("#work-play")
    expect(page.locator("#work-controls")).to_be_visible()
    expect(play).to_have_attribute("aria-pressed", "true")            # it plays once it comes into view
    page.wait_for_function("() => window.__walk.work.at >= 1")
    play.focus()
    page.keyboard.press("Enter")
    expect(play).to_have_attribute("aria-pressed", "false")
    expect(play).to_have_accessible_name("Play the recording")
    page.keyboard.press("Tab")
    expect(page.locator("#work-prev")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.locator("#work-next")).to_be_focused()
    before = page.evaluate("window.__walk.work.at")
    page.keyboard.press("Enter")
    assert page.evaluate("window.__walk.work.at") == min(before + 1, 14)
    for _ in range(16):
        page.keyboard.press("Enter")
        if page.evaluate("document.getElementById('work-next').disabled"):
            break
    assert page.evaluate("window.__walk.work.at") == 14               # the last reading: waiting for your answer
    expect(page.locator("#work-steps li[aria-current='step']")).to_contain_text("Waiting for your answer")
    assert page.evaluate("window.__walk.work.presence.server.primary.concept") == "asking"
    drawn = page.evaluate("[...document.querySelectorAll('#work-presence svg path')].length")
    assert drawn > 0
    page.locator("#work-prev").focus()
    page.keyboard.press("Space")
    assert page.evaluate("window.__walk.work.at") == 13
    assert page.problems == []


def test_site_walkthrough_change_has_a_previous_state(new_page, site):
    page = opened(new_page, site)
    page.locator("#change").scroll_into_view_if_needed()
    page.wait_for_function("() => window.__walk && window.__walk.change")
    view = page.locator("#change-view article")
    expect(page.locator("#change-controls")).to_be_visible()
    expect(page.locator("#change-text")).to_be_visible()             # until a change is chosen
    expect(page.locator("#change-view")).to_be_hidden()
    page.locator("#change-correct").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#change-text")).to_be_hidden()
    expect(view).to_have_attribute("data-state", "arrives")
    expect(view.locator(".answerframe")).to_be_visible()             # the product's revision form
    expect(page.locator("#change-correct")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#change-status")).to_have_text(re.compile("Ten dated updates arrive"))
    page.locator("#change-next").focus()
    page.keyboard.press("Enter")
    expect(view).to_have_attribute("data-state", "accepted")
    expect(view).to_contain_text("The Atlas report deadline is 21 March 2027.")
    expect(page.locator("#change-back")).to_be_focused()              # the hidden button handed its focus on
    page.keyboard.press("Enter")                                      # Previous state: one step back
    expect(view).to_have_attribute("data-state", "arrives")
    expect(page.locator("#change-next")).to_be_focused()
    page.locator("#change-back").click()
    expect(view).to_have_attribute("data-state", "left")              # as you left it
    expect(view).to_contain_text("What your Neuro agent holds")
    page.locator("#change-withdraw").click()
    expect(view).to_have_attribute("data-state", "withdrawn")
    expect(view).to_contain_text("Not done")
    expect(view).to_contain_text("notes.txt")
    page.locator("#change-back").click()
    expect(view).to_have_attribute("data-state", "permitted")
    expect(view).to_contain_text("Checked")
    expect(page.locator("#change-back")).to_be_disabled()
    expect(page.locator("#change-withdraw")).to_be_focused()
    assert page.locator("#change-view a[href*='.example']").count() == 0   # test addresses are words, not links
    assert page.problems == []


def test_site_walkthrough_under_reduced_motion_plays_nothing_by_itself(new_page, site):
    page = opened(new_page, site, reduced_motion="reduce")
    page.locator("#hero-work").click()
    page.wait_for_function("() => location.hash === '#work'")
    page.wait_for_function("() => window.__walk && window.__walk.work")
    page.wait_for_timeout(2_500)
    state = page.evaluate("({signal: window.__site.signal, at: window.__walk.work.at, playing: window.__walk.work.playing})")
    assert state == {"signal": None, "at": 0, "playing": False}, state
    expect(page.locator("#work-play")).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#hero")).to_have_class(re.compile(r"\bgl-still\b"))
    page.locator("#work-next").click()
    assert page.evaluate("window.__walk.work.at") == 1                 # a stepper, at the reader's pace
    assert page.problems == []


@pytest.mark.chromium_only("the software WebGL flags (SwiftShader) are Chromium command-line flags")
def test_site_see_neuro_at_work_sends_a_signal_along_a_strand(software_gl, site):
    page = gl_page(software_gl, site + "?gl=software")
    try:
        page.wait_for_function("() => document.getElementById('hero').classList.contains('gl-on')", timeout=15_000)
        expect(page.locator("#work .signal-note")).to_be_hidden()      # the signal itself is shown, not described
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
        expect(page.locator("#work .signal-note")).to_be_visible()     # the caption stands in for the signal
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
    page.locator("#change-correct").click()
    page.locator("#change-next").click()
    page.locator("#work-next").click()
    page.wait_for_timeout(300)
    assert serious_axe_violations(page) == []
    page.locator("#change-withdraw").click()
    assert serious_axe_violations(page) == []

