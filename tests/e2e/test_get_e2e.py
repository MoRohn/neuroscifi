"""The guided setup page (site/get/) in a real browser: a fresh build served under /neuroscifi/ as GitHub Pages serves
it, with a stand-in installer (tests/data/site/install.sh) so its sha256 is printed. The journey Discover ->
Personalize -> Prepare -> Install -> Initialize -> Awaken by mouse and by keyboard; the command built from the choices
(the installer's interface contract); the Mac path without a command; state kept across a reload; back and forward;
Copy; reduced motion; phone and desktop layouts; axe on every stage. tests/test_site.py checks the build itself."""
import functools
import http.server
import importlib.util
import re
import threading
from pathlib import Path

import pytest
from playwright.sync_api import expect

from conftest import AXE

ROOT = Path(__file__).resolve().parents[2]
SUBPATH = "neuroscifi"
INSTALLER = ROOT / "tests" / "data" / "site" / "install.sh"
STAGES = ("discover", "personalize", "prepare", "install", "initialize", "awaken")
NEXT = {"discover": "Begin", "personalize": "Continue", "prepare": "Continue", "install": "I ran it",
        "initialize": "It is set up"}


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript",
                      ".js": "text/javascript", ".svg": "image/svg+xml", ".css": "text/css", ".webp": "image/webp"}

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """The base URL of a fresh build, served under /neuroscifi/."""
    root = tmp_path_factory.mktemp("get")
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(root)))
    base = f"http://127.0.0.1:{server.server_port}/{SUBPATH}/"
    spec = importlib.util.spec_from_file_location("site_build_get_e2e", ROOT / "scripts" / "site" / "build_site.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.build(root / SUBPATH, base, installer=INSTALLER)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield base
    server.shutdown()
    server.server_close()


def opened(new_page, site, width=1440, height=900, hash_="", **options):
    page = new_page(width, height, **options)
    page.goto(f"{site}get/{hash_}")
    page.wait_for_function("() => document.documentElement.dataset.ready === 'true'")
    return page


def stage(page):
    return page.evaluate("window.__get.stage")


def at(page, name):
    page.wait_for_function("n => window.__get.stage === n", arg=name)
    expect(page.locator(f"#{name}")).to_be_visible()
    for other in STAGES:
        if other != name:
            expect(page.locator(f"#{other}")).to_be_hidden()


def command(page):
    return page.locator("#cmd-install").text_content().strip()


def choose_machine(page, value):
    page.locator(f"label[for='m-{value}']").click()
    page.wait_for_function("v => window.__get.state.machine === v", arg=value)


def tab_to(page, selector, limit=80):
    """Press Tab until the element matching `selector` has the focus (keyboard only)."""
    for _ in range(limit):
        if page.evaluate("s => document.activeElement?.matches(s) ?? false", selector):
            return
        page.keyboard.press("Tab")
    raise AssertionError(f"Tab never reached {selector}")


def serious_axe_violations(page):
    page.add_script_tag(path=str(AXE))
    return page.evaluate("""() => axe.run(document, {resultTypes: ['violations']}).then(r => r.violations
        .filter(v => v.impact === 'serious' || v.impact === 'critical')
        .map(v => `${v.id} (${v.impact}): ${v.nodes.slice(0, 3).map(n => n.target.join(' ')).join(' | ')}`))""")


def test_get_journey_by_mouse_reaches_awaken(new_page, site):
    page = opened(new_page, site)
    at(page, "discover")
    assert page.evaluate("[window.__get.figure.concept, window.__get.figure.engine.dim]") == ["resting", True]
    page.get_by_role("link", name="Begin").click()
    at(page, "personalize")
    choose_machine(page, "dgx-spark")
    expect(page.locator("#i-standard")).to_be_checked()
    for name in ("personalize", "prepare", "install", "initialize"):
        at(page, name)
        page.locator(f"#{name} .g-next a.btn-primary").click()
    at(page, "awaken")
    assert page.evaluate("[window.__get.figure.concept, window.__get.figure.engine.dim]") == ["present", False]
    assert page.evaluate("location.hash") == "#awaken"
    states = page.locator(".rail li").evaluate_all("ls => ls.map(l => l.dataset.state)")
    assert states == ["done"] * 5 + ["current"]
    expect(page.locator(".rail li[data-i='5'] a")).to_have_attribute("aria-current", "step")
    assert page.problems == []


def test_get_journey_by_keyboard_only(new_page, site):
    page = opened(new_page, site)
    tab_to(page, "#discover a.btn-primary")
    page.keyboard.press("Enter")
    at(page, "personalize")
    expect(page.locator("#personalize-h")).to_be_focused()     # a screen reader starts at the new stage
    tab_to(page, "input[name='machine']")
    for _ in range(6):                     # the arrows choose within the group (and wrap), wherever the guess put it
        if page.evaluate("window.__get.state.machine") == "dgx-spark":
            break
        page.keyboard.press("ArrowDown")
    assert page.evaluate("window.__get.state.machine") == "dgx-spark"
    tab_to(page, "#personalize-next")
    page.keyboard.press("Enter")
    for name in ("prepare", "install", "initialize"):
        at(page, name)
        expect(page.locator(f"#{name}-h")).to_be_focused()
        tab_to(page, f"#{name} .g-next a.btn-primary")
        page.keyboard.press("Enter")
    at(page, "awaken")
    expect(page.locator("#awaken-h")).to_be_focused()
    assert page.problems == []


def test_get_command_follows_the_choices(new_page, site):
    page = opened(new_page, site, hash_="#personalize")
    url = f"{site}install.sh"
    choose_machine(page, "dgx-spark")
    assert command(page) == f"curl -fsSL {url} | sh"
    choose_machine(page, "linux")                              # no NVIDIA GPU: the core install, standard not offered
    expect(page.locator("#i-core")).to_be_checked()
    expect(page.locator("#i-standard")).to_be_disabled()
    assert command(page) == f"curl -fsSL {url} | sh -s -- --core"
    page.locator("#adv > summary").click()
    expect(page.locator("input[name='without'][value='voice']")).to_be_disabled()   # core has no voice to leave out
    page.locator("input[name='without'][value='autonomy']").check()
    assert command(page) == f"curl -fsSL {url} | sh -s -- --core --without autonomy"
    choose_machine(page, "linux-nvidia")                       # the recommendation for this machine: standard
    expect(page.locator("#i-standard")).to_be_checked()
    page.locator("input[name='without'][value='voice']").check()
    assert command(page) == f"curl -fsSL {url} | sh -s -- --without voice --without autonomy"
    page.locator("#dir").fill("relative/folder")
    expect(page.locator("#dir-err")).to_have_text("Use a full path, starting with / or ~/.")
    expect(page.locator("#dir")).to_have_attribute("aria-invalid", "true")
    assert "--dir" not in command(page)
    page.locator("#dir").fill("~/apps/neuro sf")
    expect(page.locator("#dir")).to_have_attribute("aria-invalid", "false")
    page.locator("#yes").check()
    expected = f"curl -fsSL {url} | sh -s -- --without voice --without autonomy --dir ~/'apps/neuro sf' --yes"
    assert command(page) == expected
    assert page.evaluate("window.__get.commands().run") == "sh install.sh --without voice --without autonomy --dir ~/'apps/neuro sf' --yes"
    page.locator("#i-core").check()
    assert command(page) == f"curl -fsSL {url} | sh -s -- --core --without autonomy --dir ~/'apps/neuro sf' --yes"
    # the Install stage shows the same command, a summary of the choices, and the review path with the sha256
    page.locator("#personalize-next").click()
    page.locator("#prepare a.btn-primary").click()
    at(page, "install")
    expect(page.locator("#cmd-install")).to_have_text(re.compile(r"--core --without autonomy --dir"))
    expect(page.locator("#install .summary")).to_contain_text("Core install · without research on its own")
    expect(page.locator("#cmd-check")).to_have_text(f"curl -fsSL {url} | sh -s -- --check")
    page.locator("#install details.review > summary").click()
    expect(page.locator("#sha")).to_have_text(re.compile(r"^[0-9a-f]{64}$"))
    assert page.problems == []


def test_get_mac_path_gives_no_command(new_page, site):
    page = opened(new_page, site, hash_="#personalize")
    choose_machine(page, "mac")
    expect(page.locator("#notyet")).to_be_visible()
    expect(page.locator("#notyet")).to_contain_text("The Apple Mac Studio is being built")
    expect(page.locator("#install-set")).to_be_hidden()
    expect(page.locator("#personalize-next")).to_be_hidden()
    assert page.locator(".rail li[data-i='2'] a").get_attribute("href") is None    # nothing ahead to visit
    page.evaluate("location.hash = 'install'")                # even by address: no command for a Mac
    at(page, "install")
    expect(page.locator("#cmd-install")).to_be_hidden()
    expect(page.locator("#install .unsupported-note")).to_contain_text("No command for a Mac yet")
    page.evaluate("location.hash = 'personalize'")
    at(page, "personalize")
    choose_machine(page, "windows")
    expect(page.locator("#notyet-h")).to_have_text("Not on Windows yet.")
    assert page.problems == []


def test_get_guess_says_it_is_a_guess(new_page, site):
    page = new_page(1440, 900)
    page.add_init_script("""Object.defineProperty(navigator, 'userAgentData', {get: () => undefined});
        Object.defineProperty(navigator, 'platform', {get: () => 'MacIntel'});""")
    page.goto(f"{site}get/#personalize")
    page.wait_for_function("() => document.documentElement.dataset.ready === 'true'")
    expect(page.locator("#guess")).to_contain_text("This looks like a Mac.")
    expect(page.locator("#guess")).to_contain_text("A guess from this browser")
    expect(page.locator("#m-mac")).to_be_checked()
    expect(page.locator("#notyet")).to_be_visible()
    assert page.problems == []


def test_get_state_survives_a_reload_and_resumes(new_page, site):
    page = opened(new_page, site, hash_="#personalize")
    choose_machine(page, "linux")
    page.locator("#adv > summary").click()
    page.locator("input[name='without'][value='files']").check()
    page.locator("#personalize-next").click()
    page.locator("#prepare a.btn-primary").click()
    at(page, "install")
    before = command(page)
    assert before.endswith("| sh -s -- --core --without files")
    page.reload()
    page.wait_for_function("() => document.documentElement.dataset.ready === 'true'")
    at(page, "install")
    assert command(page) == before
    # back at the page's own address later: welcome back, and the way to where it was left
    page.goto(f"{site}get/")
    page.wait_for_function("() => document.documentElement.dataset.ready === 'true'")
    at(page, "discover")
    expect(page.locator("#welcome")).to_be_visible()
    expect(page.locator("#welcome-t")).to_contain_text("You were at Install with a Linux computer, core install")
    page.get_by_role("link", name="Continue where you left off").click()
    at(page, "install")
    assert command(page) == before
    # starting over forgets the choices
    page.locator("#start-over").click()
    at(page, "discover")
    expect(page.locator("#welcome")).to_be_hidden()
    state = page.evaluate("window.__get.state")
    assert state["reached"] == 0 and state["without"] == [] and state["install"] in (None, "core", "standard")
    assert page.problems == []


def test_get_back_and_forward_move_between_stages(new_page, site):
    page = opened(new_page, site)
    page.get_by_role("link", name="Begin").click()
    at(page, "personalize")
    choose_machine(page, "dgx-spark")
    page.locator("#personalize-next").click()
    at(page, "prepare")
    page.go_back()
    at(page, "personalize")
    page.go_back()
    at(page, "discover")
    page.go_forward()
    at(page, "personalize")
    # a reached stage can be revisited from the rail; one not reached yet cannot
    page.go_forward()
    at(page, "prepare")
    page.locator(".rail li[data-i='0'] a").click()
    at(page, "discover")
    assert page.locator(".rail li[data-i='3'] a").get_attribute("aria-disabled") == "true"
    assert page.problems == []


@pytest.mark.chromium_only("clipboard permissions are granted through Chromium's permission names")
def test_get_copy_puts_the_command_on_the_clipboard(new_page, site):
    page = opened(new_page, site, hash_="#install")
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=site.split("/neuroscifi/")[0])
    page.locator("#install button.copy").click()
    expect(page.locator("#install .copy-status").first).to_have_text("Copied. Paste it into a terminal on your machine.")
    assert page.evaluate("navigator.clipboard.readText()") == command(page)
    assert page.problems == []


def test_get_help_beside_a_choice_is_a_disclosure(new_page, site):
    page = opened(new_page, site, hash_="#personalize")
    choose_machine(page, "dgx-spark")
    button = page.get_by_role("button", name="About the core install")
    expect(button).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#help-core")).to_be_hidden()
    button.click()
    expect(button).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#help-core")).to_be_visible()
    expect(page.locator("#i-standard")).to_be_checked()        # opening help changes no choice


def test_get_reduced_motion_runs_no_animation(new_page, site):
    page = opened(new_page, site, reduced_motion="reduce")
    page.get_by_role("link", name="Begin").click()
    choose_machine(page, "dgx-spark")
    for name in ("personalize", "prepare", "install", "initialize"):
        at(page, name)
        page.locator(f"#{name} .g-next a.btn-primary").click()
    at(page, "awaken")
    page.wait_for_timeout(600)
    state = page.evaluate("""() => ({reduced: window.__get.figure.engine.reduced,
        running: window.__get.figure.player.stats.running, frames: window.__get.figure.player.stats.frames,
        animations: document.getAnimations().filter(a => a.playState === 'running').length,
        entering: document.querySelectorAll('.stage.enter').length})""")
    assert state == {"reduced": True, "running": False, "frames": 0, "animations": 0, "entering": 0}, state
    assert page.problems == []


def test_get_figure_grows_more_present_stage_by_stage(new_page, site):
    page = opened(new_page, site)
    seen = []
    for i, name in enumerate(STAGES):
        page.evaluate("n => location.hash = n", name)
        at(page, name)
        seen.append(page.evaluate("""() => [window.__get.figure.concept, window.__get.figure.engine.vigor,
            getComputedStyle(document.body).getPropertyValue('--halo').trim()]"""))
    assert [s[0] for s in seen] == ["resting", "asking", "researching", "construction", "execution", "present"]
    vigour = [s[1] for s in seen]
    assert vigour == sorted(vigour) and vigour[0] < vigour[-1]
    assert [float(s[2]) for s in seen] == sorted(float(s[2]) for s in seen)
    assert page.problems == []


@pytest.mark.parametrize("width,height", [(390, 844), (1440, 900)], ids=["phone-390", "desktop-1440"])
def test_get_layout_has_no_horizontal_overflow(new_page, site, width, height):
    page = opened(new_page, site, width, height)
    for name in STAGES:
        page.evaluate("n => location.hash = n", name)
        at(page, name)
        if name == "personalize":
            choose_machine(page, "linux-nvidia")
            page.locator("#adv > summary").click()
            page.locator("#dir").fill("/srv/a-rather-long-folder-name/for-the-neuroscifi-application")
            for b in page.locator("button.q").all():
                b.click()
        for d in page.locator(f"#{name} details").all():
            d.evaluate("d => d.open = true")
        page.wait_for_timeout(100)
        over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        assert over <= 0, f"{name}: {over} px wider than the screen"
        wide = page.evaluate("""() => [...document.querySelectorAll('.stage:not([hidden]) *')]
            .filter(e => e.offsetParent && e.getBoundingClientRect().right > innerWidth + 1).map(e => e.tagName + '.' + e.className)""")
        assert wide == [], f"{name}: {wide[:5]}"
    assert page.problems == []


@pytest.mark.parametrize("scheme,width,height", [("light", 1440, 900), ("dark", 390, 844)],
                         ids=["light-desktop", "dark-390"])
def test_get_every_stage_has_no_serious_axe_violations(new_page, site, scheme, width, height):
    # bypass_csp only so that axe can be injected; the other tests run under the page's own policy
    page = opened(new_page, site, width, height, color_scheme=scheme, bypass_csp=True)
    expect(page.locator("html")).to_have_attribute("data-theme", scheme)
    found = {}
    for name in STAGES:
        page.evaluate("n => location.hash = n", name)
        at(page, name)
        if name == "personalize":
            choose_machine(page, "linux")                       # a disabled choice and its reason are on screen
            page.locator("#adv > summary").click()
        for d in page.locator(f"#{name} details").all():
            d.evaluate("d => d.open = true")
        page.wait_for_timeout(700)                              # the stage's entrance ends
        violations = serious_axe_violations(page)
        if violations:
            found[name] = violations
    page.locator(".g-faq details").first.evaluate("d => d.open = true")
    assert found == {}
