"""The guided setup page (site/get/) in a real browser: a fresh build served under /neuroscifi/ as GitHub Pages serves
it, with a stand-in installer (tests/data/site/install.sh) from which the build makes the two downloads. One screen:
the download picked from the browser's platform (Linux, the Mac beta, Windows not yet), the switch to choose another,
the downloads' addresses and sizes, the five steps, the terminal way folded away (Copy, the options, every sha256),
the questions; reduced motion; phone and desktop layouts; axe in light and dark. tests/test_site.py checks the build."""
import functools
import hashlib
import http.server
import importlib.util
import threading
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import expect

from conftest import AXE

ROOT = Path(__file__).resolve().parents[2]
SUBPATH = "neuroscifi"
INSTALLER = ROOT / "tests" / "data" / "site" / "install.sh"
ZIPS = {"linux": "NeuroSF-Installer-Linux.zip", "mac": "NeuroSF-Installer-Mac.zip"}
# what a browser on each computer says (navigator.platform; userAgentData is hidden so that the platform decides)
PLATFORMS = {"linux": "Linux x86_64", "mac": "MacIntel", "windows": "Win32"}


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript",
                      ".js": "text/javascript", ".svg": "image/svg+xml", ".css": "text/css", ".webp": "image/webp",
                      ".zip": "application/zip"}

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


def opened(new_page, site, width=1440, height=900, platform="Linux x86_64", touch=0, ua=None, **options):
    page = new_page(width, height, **options)
    script = (f"Object.defineProperty(navigator, 'userAgentData', {{get: () => undefined}});"
              f"Object.defineProperty(navigator, 'platform', {{get: () => {platform!r}}});"
              f"Object.defineProperty(navigator, 'maxTouchPoints', {{get: () => {touch}}});")
    if ua:
        script += f"Object.defineProperty(navigator, 'userAgent', {{get: () => {ua!r}}});"
    page.add_init_script(script)
    page.goto(f"{site}get/")
    page.wait_for_function("() => document.documentElement.dataset.ready === 'true'")
    return page


def shown_os(page):
    return page.evaluate("window.__get.os")


def serious_axe_violations(page):
    page.add_script_tag(path=str(AXE))
    return page.evaluate("""() => axe.run(document, {resultTypes: ['violations']}).then(r => r.violations
        .filter(v => v.impact === 'serious' || v.impact === 'critical')
        .map(v => `${v.id} (${v.impact}): ${v.nodes.slice(0, 3).map(n => n.target.join(' ')).join(' | ')}`))""")


def size_of(site, name):
    with urllib.request.urlopen(f"{site}{name}") as resp:
        return len(resp.read())


@pytest.mark.parametrize("os_", ["linux", "mac", "windows"])
def test_get_picks_the_download_from_the_browsers_platform(new_page, site, os_):
    page = opened(new_page, site, platform=PLATFORMS[os_])
    assert shown_os(page) == os_
    expect(page.locator(f"input[name='os'][value='{os_}']")).to_be_checked()
    visible = {k: page.locator(f"#dl-{k}").is_visible() for k in ZIPS}
    assert visible == {k: k == os_ for k in ZIPS}
    if os_ == "windows":
        expect(page.locator("#notyet")).to_be_visible()
    else:
        expect(page.locator("#notyet")).to_be_hidden()
    expect(page.locator("#phone-note")).to_be_hidden()
    assert page.problems == []


def test_get_a_phone_gets_the_linux_download_and_the_note_to_use_the_computer(new_page, site):
    page = opened(new_page, site, 390, 844, platform="Linux armv8l",
                  ua="Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 Mobile Safari/537.36")
    assert shown_os(page) == "linux" and page.evaluate("window.__get.guess") == "phone"
    expect(page.locator("#phone-note")).to_be_visible()
    expect(page.locator("#phone-note")).to_contain_text("Download it on the computer your Neuro agent will live on.")
    ipad = opened(new_page, site, platform="MacIntel", touch=5)              # an iPad says MacIntel, with touch
    assert ipad.evaluate("window.__get.guess") == "phone" and shown_os(ipad) == "linux"
    assert page.problems == [] and ipad.problems == []


@pytest.mark.parametrize("os_", ["linux", "mac"])
def test_get_download_links_reach_the_zips_and_say_their_size(new_page, site, os_):
    page = opened(new_page, site, platform=PLATFORMS[os_])
    link = page.locator(f"#dl-{os_}")
    expect(link).to_have_text("Download for Linux" if os_ == "linux" else "Download for Mac (beta)")
    expect(link).to_have_attribute("href", f"../{ZIPS[os_]}")
    assert link.get_attribute("download") is not None
    absolute = page.evaluate("a => a.href", link.element_handle())
    assert absolute == f"{site}{ZIPS[os_]}"
    size = size_of(site, ZIPS[os_])
    words = f"{-(-size // 1000)}\xa0kB"
    expect(page.locator(f".for-{os_} .dl-meta")).to_contain_text(f"{ZIPS[os_]} · {words}")
    assert f"a small zip ({words})" in page.locator(".steps-list li").first.inner_text()   # the size shown only once
    with page.expect_download() as info:
        link.click()
    assert info.value.suggested_filename == ZIPS[os_]
    assert page.problems == []


def test_get_mac_shows_the_beta_disclaimer_once_and_the_mac_lane(new_page, site):
    page = opened(new_page, site, platform="MacIntel")
    expect(page.locator("#beta-note")).to_be_visible()
    expect(page.locator("#beta-note .badge")).to_have_text("Beta only on Mac Studio")
    assert page.evaluate("t => document.body.innerText.split(t).length - 1", "no guarantee") == 1
    steps = page.locator("#steps")
    expect(steps.get_by_text("Open Anyway", exact=False)).to_be_visible()
    expect(steps.get_by_text("System Settings › Privacy & Security", exact=False)).to_be_visible()
    expect(steps.get_by_text("On a Mac it is the core install", exact=False)).to_be_visible()
    expect(steps.get_by_text("nothing is installed for it", exact=False)).to_be_visible()
    expect(steps.get_by_text("Run as a Program", exact=False)).to_be_hidden()        # the Linux words are not shown
    expect(steps.get_by_text("about 94", exact=False)).to_be_hidden()               # no standard install on a Mac
    assert page.problems == []


def test_get_linux_steps_say_how_to_open_it_and_how_long_it_takes(new_page, site):
    page = opened(new_page, site)
    steps = page.locator("#steps")
    assert steps.locator(".steps-list > li h3").all_inner_texts() == [
        "Download", "Open it", "The window sets everything up", "Say hello", "Add your phone"]
    for words in ("Run as a Program", "Launch", "Go ahead?", "about 94", "no large downloads", "Add a phone",
                  "closing it stops your Neuro agent"):
        expect(steps.get_by_text(words, exact=False).first).to_be_visible()
    expect(page.locator("#beta-note")).to_be_hidden()
    expect(steps.get_by_text("Open Anyway", exact=False)).to_be_hidden()
    assert steps.locator("pre").count() == 0                                       # no command on the main path
    assert page.problems == []


def test_get_windows_is_not_yet_with_no_download_and_the_switch_brings_one_back(new_page, site):
    page = opened(new_page, site, platform="Win32")
    expect(page.locator("#notyet")).to_be_visible()
    expect(page.locator("#notyet")).to_contain_text("Windows: not yet.")
    expect(page.locator("#notyet")).to_contain_text("nothing to download")
    assert page.locator(".btn-dl:visible").count() == 0
    expect(page.locator("#steps")).to_be_hidden()
    page.get_by_label("Linux").check()                                              # "Not this computer?"
    assert shown_os(page) == "linux"
    expect(page.locator("#dl-linux")).to_be_visible()
    expect(page.locator("#notyet")).to_be_hidden()
    expect(page.locator("#steps")).to_be_visible()
    page.get_by_label("Mac (beta)").check()
    assert shown_os(page) == "mac"
    expect(page.locator("#dl-mac")).to_be_visible()
    expect(page.locator("#dl-linux")).to_be_hidden()
    assert page.problems == []


def test_get_the_switch_works_by_keyboard(new_page, site):
    page = opened(new_page, site)
    page.locator("input[name='os'][value='linux']").focus()
    page.keyboard.press("ArrowRight")
    assert shown_os(page) == "mac"
    page.keyboard.press("ArrowRight")
    assert shown_os(page) == "windows"
    expect(page.locator("#os-switch legend")).to_have_text("Not this computer?")
    assert page.problems == []


def test_get_the_terminal_way_is_folded_away_and_holds_everything_advanced(new_page, site):
    page = opened(new_page, site)
    adv = page.locator("#adv")
    expect(adv.locator("summary")).to_have_text("Prefer a terminal, or setting up over SSH?")
    expect(page.locator("#cmd-install")).to_be_hidden()                            # collapsed at first
    adv.locator("summary").click()
    expect(page.locator("#cmd-install")).to_be_visible()
    assert page.locator("#cmd-install").text_content().strip() == \
        "curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh"
    for option in ("--check", "--core", "--standard", "--without NAME", "--dir DIR", "--yes", "nsf check", "nsf start"):
        expect(adv.locator("dt code", has_text=option).first).to_be_visible()
    shas = {k: page.locator(f"#sha{'-' + k if k else ''}").text_content() for k in ("", "linux", "mac")}
    assert all(len(v) == 64 and int(v, 16) >= 0 for v in shas.values()), shas
    for key, name in ZIPS.items():
        with urllib.request.urlopen(f"{site}{name}") as resp:
            assert hashlib.sha256(resp.read()).hexdigest() == shas[key]
        with urllib.request.urlopen(f"{site}{name}.sha256") as resp:
            assert resp.read().decode() == f"{shas[key]}  {name}\n"
    assert page.problems == []


@pytest.mark.chromium_only("clipboard permissions are granted through Chromium's permission names")
def test_get_copy_puts_the_command_on_the_clipboard(new_page, site):
    page = opened(new_page, site)
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=site.split("/neuroscifi/")[0])
    page.locator("#adv summary").click()
    page.locator("#adv button.copy").click()
    expect(page.locator("#adv .copy-status")).to_have_text("Copied. Paste it into a terminal on your machine.")
    assert page.evaluate("navigator.clipboard.readText()") == \
        "curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh"
    assert page.problems == []


def test_get_the_eleven_questions_are_there_folded(new_page, site):
    page = opened(new_page, site)
    questions = page.locator("#questions details")
    assert questions.count() == 11
    assert questions.evaluate_all("ds => ds.filter(d => d.open).length") == 0
    questions.nth(9).locator("summary").click()
    expect(questions.nth(9)).to_contain_text("stays open until you press Return")
    assert page.locator("#questions").get_by_text("check command on this page").count() == 0   # no longer here
    assert page.problems == []


def test_get_the_question_how_to_remove_it_opens_on_the_installer_then_the_terminal_way(new_page, site):
    """The owner's request of 2026-12-12: how to remove it, for the DGX Spark and the Mac."""
    page = opened(new_page, site)
    item = page.locator("#questions details").nth(10)
    expect(item.locator("summary")).to_have_text("How do I remove NeuroSF from my computer?")
    expect(item.locator("p")).to_be_hidden()
    item.locator("summary").click()
    expect(item.locator("p")).to_be_visible()
    for words in ("Open the installer you downloaded again", "Remove it", "on a Mac (beta)",
                  "your settings and your keys stay where they are", "Remove everything", "nsf uninstall",
                  "--uninstall", "remove Pocket from its home screen yourself"):
        expect(item).to_contain_text(words)
    page.locator("#adv summary").click()
    expect(page.locator("#adv dt code", has_text="--uninstall")).to_be_visible()
    assert page.problems == []


def test_get_nothing_of_the_old_wizard_or_its_kept_state_is_left(new_page, site):
    page = opened(new_page, site)
    assert page.locator(".stage, .rail, #welcome, #start-over, input[name='machine']").count() == 0
    assert page.evaluate("Object.keys(localStorage)") == []
    page.locator("label", has_text="Mac (beta)").click()
    page.reload()
    page.wait_for_function("() => document.documentElement.dataset.ready === 'true'")
    assert shown_os(page) == "linux"                                                # nothing kept between visits
    assert page.problems == []


def test_get_figure_is_drawn_and_reduced_motion_runs_no_animation(new_page, site):
    page = opened(new_page, site)
    assert page.locator("#g-entity svg").count() == 1
    assert page.evaluate("window.__get.figure.concept") == "present"
    calm = opened(new_page, site, reduced_motion="reduce")
    calm.locator("label", has_text="Mac (beta)").click()
    calm.wait_for_timeout(600)
    state = calm.evaluate("""() => ({reduced: window.__get.figure.engine.reduced,
        running: window.__get.figure.player.stats.running, frames: window.__get.figure.player.stats.frames,
        animations: document.getAnimations().filter(a => a.playState === 'running').length})""")
    assert state == {"reduced": True, "running": False, "frames": 0, "animations": 0}, state
    assert page.problems == [] and calm.problems == []


@pytest.mark.parametrize("width,height", [(390, 844), (1440, 900)], ids=["phone-390", "desktop-1440"])
@pytest.mark.parametrize("os_", ["linux", "mac", "windows"])
def test_get_layout_has_no_horizontal_overflow(new_page, site, width, height, os_):
    page = opened(new_page, site, width, height, platform=PLATFORMS[os_])
    for d in page.locator("details").all():
        d.evaluate("d => d.open = true")
    page.wait_for_timeout(100)
    over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
    assert over <= 0, f"{over} px wider than the screen"
    wide = page.evaluate("""() => [...document.querySelectorAll('main *, .g-faq *')]
        .filter(e => e.offsetParent && e.getBoundingClientRect().right > innerWidth + 1).map(e => e.tagName + '.' + e.className)""")
    assert wide == [], wide[:5]
    if width == 390:                                       # the download is on the first screen of a phone
        box = page.locator(".btn-dl:visible, #notyet").first.bounding_box()
        assert box["y"] + box["height"] <= height, box
    assert page.problems == []


@pytest.mark.parametrize("scheme,width,height,os_", [("light", 1440, 900, "linux"), ("dark", 390, 844, "mac"),
                                                       ("light", 390, 844, "windows")],
                         ids=["light-desktop-linux", "dark-390-mac", "light-390-windows"])
def test_get_has_no_serious_axe_violations(new_page, site, scheme, width, height, os_):
    # bypass_csp only so that axe can be injected; the other tests run under the page's own policy
    page = opened(new_page, site, width, height, platform=PLATFORMS[os_], color_scheme=scheme, bypass_csp=True)
    expect(page.locator("html")).to_have_attribute("data-theme", scheme)
    for d in page.locator("details").all():
        d.evaluate("d => d.open = true")
    page.wait_for_timeout(300)
    assert serious_axe_violations(page) == []
