"""The guided setup page (site/get/) in a real browser: a fresh build served under /neuroscifi/ as GitHub Pages serves
it, with a stand-in installer (tests/data/site/install.sh) from which the build makes the two downloads. One screen:
the download picked from the browser's platform (Linux, the Mac beta, Windows not yet), the switch to choose another,
the downloads' addresses and sizes, the five steps, the terminal way folded away (Copy, the options, every sha256),
the questions; reduced motion; phone and desktop layouts; axe in light and dark. The build is given a downloads count,
so the counter line shows; the Download buttons point at the installer's GitHub release, and every request for a release
file is answered here from the build's own copy (page.route), never by GitHub: a test's click must not add to the count.
tests/test_site.py and tests/test_site_downloads.py check the build."""
import functools
import hashlib
import http.server
import importlib.util
import json
import re
import threading
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import expect

from conftest import AXE

ROOT = Path(__file__).resolve().parents[2]
SUBPATH = "neuroscifi"
INSTALLER = ROOT / "tests" / "data" / "site" / "install.sh"
NULLS = ROOT / "tests" / "data" / "site" / "nothing-qualified.json"   # the stand-in is a development build
ZIPS = {"linux": "NeuroSF-Installer-Linux.zip", "mac": "NeuroSF-Installer-Mac.zip"}
# what a browser on each computer says (navigator.platform; userAgentData is hidden so that the platform decides)
PLATFORMS = {"linux": "Linux x86_64", "mac": "MacIntel", "windows": "Win32"}
RELEASE = re.compile(r"^https://github\.com/MoRohn/neuroscifi/releases/download/installer-[0-9a-f]{12}/(NeuroSF-Installer-(?:Linux|Mac)\.zip)$")
COUNTS = {"total": 1284, "linux": 900, "mac": 384, "releases": 2, "since": "2026-12-12T09:14:02Z",
          "counted_at": "2026-12-12T14:07:31Z"}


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
    (root / "downloads-count.json").write_text(json.dumps(COUNTS))
    module.build(root / SUBPATH, base, installer=INSTALLER, qualified=NULLS, downloads=root / "downloads-count.json")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield base
    server.shutdown()
    server.server_close()


def answer_release(page, site):
    """Every request for a release file is answered from the build's own copy of that file, never by GitHub (whose
    count would go up), and recorded in page.release_requests."""
    page.release_requests = []

    def answer(route):
        page.release_requests.append(route.request.url)
        match = RELEASE.match(route.request.url)
        if not match:
            route.abort()
            return
        with urllib.request.urlopen(f"{site}{match[1]}") as resp:
            body = resp.read()
        route.fulfill(status=200, body=body, headers={"Content-Type": "application/zip",
                                                      "Content-Disposition": f'attachment; filename="{match[1]}"'})
    page.route("**/releases/download/**", answer)


def opened(new_page, site, width=1440, height=900, platform="Linux x86_64", touch=0, ua=None, **options):
    page = new_page(width, height, routed=True, **options)
    answer_release(page, site)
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
    href = link.get_attribute("href")
    assert RELEASE.match(href) and RELEASE.match(href)[1] == ZIPS[os_], href     # the installer's GitHub release
    assert link.get_attribute("download") is not None and link.get_attribute("rel") == "nofollow"
    size = size_of(site, ZIPS[os_])
    words = f"{-(-size // 1000)}\xa0kB"
    expect(page.locator(f".for-{os_} .dl-meta")).to_contain_text(f"{ZIPS[os_]} · {words}")
    assert f"a small zip ({words})" in page.locator(".steps-list li").first.inner_text()   # the size shown only once
    with page.expect_download() as info:
        link.click()
    assert info.value.suggested_filename == ZIPS[os_]
    expect(page.locator("#steps-h")).to_be_in_viewport()
    files = page.locator(".file-path code:visible")
    program = "Install-NeuroSF.command" if os_ == "mac" else "Install-NeuroSF.sh"
    expect(files).to_have_text([ZIPS[os_], program])
    expect(page.locator(".prompts dt")).to_have_text(["Go ahead? [Y/n]", "Continue? [Y/n]", "Optional prompts"])
    assert page.release_requests == [href]                    # answered here, from the site's copy: not by GitHub
    with urllib.request.urlopen(f"{site}{ZIPS[os_]}.sha256") as resp:
        assert hashlib.sha256(Path(info.value.path()).read_bytes()).hexdigest() == resp.read().decode().split()[0]
    assert page.problems == []


@pytest.mark.parametrize("os_", ["linux", "mac", "windows"])
def test_get_counter_line_says_the_counted_downloads_under_the_download(new_page, site, os_):
    page = opened(new_page, site, platform=PLATFORMS[os_])
    line = page.locator("#dl-count")
    if os_ == "windows":                                        # nothing to download there, so no count either
        expect(line).to_be_hidden()
        assert page.problems == []
        return
    expect(line).to_be_visible()
    assert line.inner_text().replace("\xa0", " ").split("\n") == [
        "1,284 downloads of the installer since 12 Dec 2026", "Counted 12 Dec 2026, 14:07 UTC"]
    times = line.locator("time")
    assert [times.nth(i).get_attribute("datetime") for i in range(times.count())] == ["2026-12-12", "2026-12-12T14:07Z"]
    style = line.evaluate("e => ({nums: getComputedStyle(e).fontVariantNumeric, anim: e.getAnimations({subtree: true}).length})")
    assert style == {"nums": "tabular-nums", "anim": 0}, style
    meta, button = page.locator(f".for-{os_} .dl-meta").bounding_box(), page.locator(f"#dl-{os_}").bounding_box()
    box = line.bounding_box()
    assert box["y"] >= meta["y"] + meta["height"] and abs(box["x"] - button["x"]) <= 1   # under the meta, aligned
    page.locator("#adv summary").click()
    note = page.locator("#verify .dl-src")
    expect(note).to_contain_text("not people or installs")
    expect(note).to_contain_text("repeated and automated downloads are in it")
    assert page.problems == []


def test_get_mac_shows_the_studio_beta_label_and_the_mac_lane(new_page, site):
    page = opened(new_page, site, platform="MacIntel")
    expect(page.locator("#beta-note")).to_be_visible()
    expect(page.locator("#beta-note .badge")).to_have_text("Beta for Mac Studio")
    expect(page.locator("#beta-note")).to_have_text("Beta for Mac Studio")
    steps = page.locator("#steps")
    page.locator(".steps-link").click()
    expect(page.locator("#steps-h")).to_be_in_viewport()
    steps.locator(".for-mac summary").first.click()
    expect(steps.get_by_text("Open Anyway", exact=False)).to_be_visible()
    expect(steps.get_by_text("System Settings › Privacy & Security", exact=False)).to_be_visible()
    expect(steps.get_by_text("beta starts with the core install", exact=False)).to_be_visible()
    steps.locator('a[href="#verify"]').click()
    expect(page.locator("#sha-mac")).to_be_in_viewport()
    expect(steps.get_by_text("Run as a Program", exact=False)).to_be_hidden()        # the Linux words are not shown
    expect(steps.get_by_text("about 94", exact=False)).to_be_hidden()               # no standard install on a Mac
    assert page.problems == []


def test_get_linux_steps_say_how_to_open_it_and_how_long_it_takes(new_page, site):
    page = opened(new_page, site)
    steps = page.locator("#steps")
    assert steps.locator(".steps-list > li h3").all_inner_texts() == [
        "Find and extract the ZIP", "Run the extracted installer", "Review the plan in Terminal",
        "Confirm that Neuro is running", "Pair another device"]
    for words in ("Run as a Program", "Launch", "Go ahead?", "about 94", "no large downloads", "Add a device",
                  "Closing it stops your Neuro agent"):
        expect(steps.get_by_text(words, exact=False).first).to_be_visible()
    expect(page.locator("#beta-note")).to_be_hidden()
    expect(steps.get_by_text("Open Anyway", exact=False)).to_be_hidden()
    steps.get_by_text("The file opens as text", exact=False).click()
    expect(steps.get_by_text("sh ./Install-NeuroSF.sh", exact=True)).to_be_visible()
    steps.get_by_text("The browser didn’t open or setup stopped").click()
    expect(steps.get_by_text("It contains your session token", exact=False)).to_be_visible()
    assert steps.locator("pre").count() == 0                                       # no command block on the main path
    assert page.problems == []


def test_get_windows_is_not_yet_with_no_download_and_the_switch_brings_one_back(new_page, site):
    page = opened(new_page, site, platform="Win32")
    expect(page.locator("#notyet")).to_be_visible()
    expect(page.locator("#notyet")).to_contain_text("Windows: not yet.")
    expect(page.locator("#notyet")).to_contain_text("nothing to download")
    assert page.locator(".btn-dl:visible").count() == 0
    expect(page.locator("#steps")).to_be_hidden()
    expect(page.locator(".steps-link")).to_be_hidden()
    page.get_by_role("radio", name="Linux", exact=True).check()                       # "Not this computer?"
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
    assert page.locator("#cmd-install").text_content().strip() == f"curl -fsSL {site}install.sh | sh"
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
    assert page.evaluate("navigator.clipboard.readText()") == f"curl -fsSL {site}install.sh | sh"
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


def test_get_figure_moves_and_reduced_motion_runs_no_other_animation(new_page, site):
    """The figure always moves, as in the product (owner decision 2026-12-15, ADR-148); reduced motion stills the rest."""
    page = opened(new_page, site)
    assert page.locator("#g-entity svg").count() == 1
    assert page.evaluate("window.__get.figure.concept") == "present"
    calm = opened(new_page, site, reduced_motion="reduce")
    calm.locator("label", has_text="Mac (beta)").click()
    calm.wait_for_timeout(600)
    state = calm.evaluate("""() => ({reduced: window.__get.figure.engine.reduced,
        running: window.__get.figure.player.stats.running, frames: window.__get.figure.player.stats.frames,
        worn: !!window.__get.figure.engine.skin,
        animations: document.getAnimations().filter(a => a.playState === 'running').length})""")
    assert state["frames"] > 0, state
    assert {k: v for k, v in state.items() if k != "frames"} == {"reduced": False, "running": True, "worn": True, "animations": 0}, state
    assert page.problems == [] and calm.problems == []


@pytest.mark.parametrize("width,height", [(320, 700), (390, 844), (1440, 900)],
                         ids=["phone-320", "phone-390", "desktop-1440"])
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
