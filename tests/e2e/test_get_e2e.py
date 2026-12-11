"""The guided setup page (site/get/) in a real browser: a fresh build served under /neuroscifi/ as GitHub Pages serves
it, with a stand-in installer (tests/data/site/install.sh) so its sha256 is printed. The journey Discover ->
Personalize -> Prepare -> Install -> Initialize -> Awaken by mouse and by keyboard; the command built from the choices
(the installer's interface contract); the Mac Studio beta and the Windows path without a command; state kept across a reload; back and forward;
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
    """The installer's interface contract, with the recommendation policy: the standard install is recommended only on
    the DGX Spark; --core only for a Core card picked, --standard only for Standard picked where it is not the
    recommendation; the recommendation itself adds no flag (the installer decides on the machine)."""
    page = opened(new_page, site, hash_="#personalize")
    url = f"{site}install.sh"
    choose_machine(page, "dgx-spark")
    expect(page.locator("#i-standard")).to_be_checked()
    expect(page.locator("#rec-standard")).to_be_visible()
    assert command(page) == f"curl -fsSL {url} | sh"
    choose_machine(page, "linux")                              # no NVIDIA GPU: the core install, standard not offered
    expect(page.locator("#i-core")).to_be_checked()
    expect(page.locator("#i-standard")).to_be_disabled()
    assert command(page) == f"curl -fsSL {url} | sh"           # the recommendation: no --core
    page.locator("#adv > summary").click()
    expect(page.locator("input[name='without'][value='voice']")).to_be_disabled()   # core has no voice to leave out
    page.locator("input[name='without'][value='autonomy']").check()
    assert command(page) == f"curl -fsSL {url} | sh -s -- --without autonomy"
    choose_machine(page, "linux-nvidia")                       # recommended: core; standard is worth trying
    expect(page.locator("#i-core")).to_be_checked()
    expect(page.locator("#rec-core")).to_be_visible()
    expect(page.locator("#rec-standard")).to_be_hidden()
    expect(page.locator("#i-standard")).to_be_enabled()
    expect(page.locator("#try-standard")).to_have_text("Worth trying: not run or measured on this kind of machine; "
                                                       "the local model alone needs about 44\u00a0GiB of the GPU's "
                                                       "memory.")
    assert command(page) == f"curl -fsSL {url} | sh -s -- --without autonomy"
    page.locator("label[for='i-standard']").click()
    assert command(page) == f"curl -fsSL {url} | sh -s -- --standard --without autonomy"
    page.locator("input[name='without'][value='voice']").check()
    assert command(page) == f"curl -fsSL {url} | sh -s -- --standard --without voice --without autonomy"
    page.locator("#dir").fill("relative/folder")
    expect(page.locator("#dir-err")).to_have_text("Use a full path, starting with / or ~/.")
    expect(page.locator("#dir")).to_have_attribute("aria-invalid", "true")
    assert "--dir" not in command(page)
    for alone in ("/", "~/", "~", "//"):
        page.locator("#dir").fill(alone)
        expect(page.locator("#dir-err")).to_have_text(re.compile("^(Name a folder of its own|Use a full path)"))
        assert "--dir" not in command(page)
    page.locator("#dir").fill("~/apps/~neuro")
    expect(page.locator("#dir-err")).to_have_text(re.compile("only at the start"))
    page.locator("#dir").fill("~/apps/neuro sf")
    expect(page.locator("#dir")).to_have_attribute("aria-invalid", "false")
    page.locator("#yes").check()
    flags = "--standard --without voice --without autonomy --dir ~/'apps/neuro sf' --yes"
    assert command(page) == f"curl -fsSL {url} | sh -s -- {flags}"
    assert page.evaluate("window.__get.commands().run") == f"sh install.sh {flags}"
    page.locator("label[for='i-core']").click()
    assert command(page) == f"curl -fsSL {url} | sh -s -- --core --without autonomy --dir ~/'apps/neuro sf' --yes"
    # the Install stage shows the same command, a summary of the choices, and the review path with the sha256
    page.locator("#personalize-next").click()
    page.locator("#prepare a.btn-primary").click()
    at(page, "install")
    expect(page.locator("#cmd-install")).to_have_text(re.compile(r"--core --without autonomy --dir"))
    expect(page.locator("#install .summary")).to_contain_text("Core install, as you chose · without research on its own")
    expect(page.locator("#cmd-check")).to_have_text(f"curl -fsSL {url} | sh -s -- --check")
    page.locator("#install details.review > summary").click()
    expect(page.locator("#sha")).to_have_text(re.compile(r"^[0-9a-f]{64}$"))
    assert page.problems == []


SUMMARIES = {
    # (machine, the person's pick) -> the install in the Install stage's summary
    ("dgx-spark", None): "Standard install, if your machine can run it: the installer says which it chose and why",
    ("linux-nvidia", None): "Core install, as recommended here: the installer says why",
    ("linux", None): "Core install, as recommended here: the installer says why",
    ("linux-nvidia", "standard"): "Standard install, as you chose: not run or measured on this kind of machine",
    ("dgx-spark", "core"): "Core install, as you chose",
    ("mac", None): "Core install, as recommended here: the installer says why",
}


@pytest.mark.parametrize("machine,pick", list(SUMMARIES), ids=[f"{m}-{p or 'default'}" for m, p in SUMMARIES])
def test_get_summary_says_whose_choice_the_install_is(new_page, site, machine, pick):
    page = opened(new_page, site, hash_="#personalize")
    choose_machine(page, machine)
    if pick:
        page.locator(f"label[for='i-{pick}']").click()
    page.locator("#personalize-next").click()
    page.locator("#prepare a.btn-primary").click()
    at(page, "install")
    expect(page.locator("#install .summary")).to_contain_text(SUMMARIES[machine, pick])
    flag = {None: "", "standard": " -s -- --standard", "core": " -s -- --core"}[pick]
    assert command(page) == f"curl -fsSL {site}install.sh | sh{flag}"
    assert page.problems == []


def _flags_of(page, state):
    return page.evaluate("async s => (await import('./get.mjs')).flags(s)", state)


FOLDERS = ["/srv/neuro", "~/apps/neuro sf", "/opt/it's here", "~/a$b`c\"d\\e", "/x/--dir -y", "/tmp/ä ö",
           "~/semi;colon&amp|pipe", "/a/b*c?[d]{e,f}", "~/!bang #hash", "/trailing/"]


def test_get_flags_reach_the_installer_as_typed(new_page, site, tmp_path):
    """Each folder, through the page's own flags, read by a real shell: the installer gets it exactly as typed (~/ the
    home folder), each flag one word."""
    import subprocess
    page = opened(new_page, site, hash_="#personalize")
    home = tmp_path / "home"
    for folder in FOLDERS:
        state = {"machine": "linux-nvidia", "install": "standard", "without": ["voice", "files"], "dir": folder,
                 "yes": True}
        words = _flags_of(page, state)
        line = " ".join(words)
        done = subprocess.run(["bash", "-c", f"""bash -c 'printf "%s\\n" "$@"' _ {line}"""], capture_output=True,
                              text=True, env={"HOME": str(home), "PATH": "/usr/bin:/bin"}, check=True)
        expected = folder.replace("~", str(home), 1) if folder.startswith("~/") else folder
        assert done.stdout.split("\n")[:-1] == ["--standard", "--without", "voice", "--without", "files", "--dir",
                                                expected, "--yes"], (folder, line)
    # what the page refuses to hand out
    for folder in ("/", "~/", "~", "relative", "~/a/~b", "/a\nb"):
        words = _flags_of(page, {"machine": "linux", "install": None, "without": [], "dir": folder, "yes": False})
        assert words == [], (folder, words)
    # the recommendation adds no flag, on any supported machine; a pick does only where it is not the recommendation
    for machine in ("dgx-spark", "linux-nvidia", "linux"):
        assert _flags_of(page, {"machine": machine, "install": None, "without": [], "dir": "", "yes": False}) == []
    assert _flags_of(page, {"machine": "dgx-spark", "install": "standard", "without": [], "dir": "", "yes": False}) == []
    assert _flags_of(page, {"machine": "linux", "install": "core", "without": [], "dir": "", "yes": False}) == ["--core"]
    # voice is left out of the standard install only: the core one, picked or recommended, has none
    for machine, pick in (("linux-nvidia", None), ("dgx-spark", "core"), ("linux", None)):
        state = {"machine": machine, "install": pick, "without": ["voice"], "dir": "", "yes": False}
        assert "voice" not in _flags_of(page, state), (machine, pick)
    assert _flags_of(page, {"machine": "dgx-spark", "install": None, "without": ["voice"], "dir": "", "yes": False}) \
        == ["--without", "voice"]
    assert page.problems == []


def test_get_site_base_goes_into_the_command_only_when_plain(new_page, site):
    page = opened(new_page, site)
    base = page.evaluate("""async () => {
        const m = await import('./get.mjs');
        const at = (href) => { const u = new URL(href); return {protocol: u.protocol, origin: u.origin, pathname: u.pathname}; };
        return [m.siteBase(at('https://example.org/fork/get/')), m.siteBase(at('https://example.org/a$(id)b/get/')),
                m.siteBase({protocol: 'https:', origin: 'https://example.org', pathname: "/it's/get/"}),
                m.siteBase(at('file:///home/x/get/index.html'))]; }""")
    canonical = "https://morohn.github.io/neuroscifi/"
    assert base == ["https://example.org/fork/", canonical, canonical, canonical]
    assert command(page) == f"curl -fsSL {site}install.sh | sh"


def test_get_a_guess_never_adds_a_flag(new_page, site):
    page = new_page(1440, 900)
    page.add_init_script("""Object.defineProperty(navigator, 'userAgentData', {get: () => undefined});
        Object.defineProperty(navigator, 'platform', {get: () => 'Linux x86_64'});""")
    page.goto(f"{site}get/#install")
    page.wait_for_function("() => document.documentElement.dataset.ready === 'true'")
    assert page.evaluate("window.__get.state.machine") in ("linux", "linux-nvidia")
    assert page.evaluate("window.__get.state.install") is None
    assert command(page) == f"curl -fsSL {site}install.sh | sh"
    expect(page.locator("#start-over")).to_be_hidden()          # a first visit: nothing of the person's own to clear
    assert page.problems == []


def test_get_a_deep_link_ahead_marks_nothing_done(new_page, site):
    page = opened(new_page, site, hash_="#awaken")
    at(page, "awaken")
    assert page.evaluate("window.__get.state.reached") == 0
    states = page.locator(".rail li").evaluate_all("ls => ls.map(l => l.dataset.state)")
    assert "done" not in states and states[5] == "current"
    expect(page.locator("#start-over")).to_be_hidden()
    page.reload()
    page.wait_for_function("() => document.documentElement.dataset.ready === 'true'")
    expect(page.locator("#welcome")).to_be_hidden()              # nothing reached: no welcome back either
    assert page.problems == []


def test_get_keeps_an_address_that_is_not_a_stage(new_page, site):
    page = opened(new_page, site, hash_="#questions")
    at(page, "discover")
    assert page.evaluate("location.hash") == "#questions"
    expect(page.locator("#questions")).to_be_in_viewport()
    assert page.problems == []


def test_get_stored_choices_are_clamped_to_the_machine(new_page, site):
    page = new_page(1440, 900)
    page.add_init_script("""localStorage.setItem('nsf.get', JSON.stringify({v: 2, machine: 'linux', install: 'standard',
        without: [], dir: '', yes: false, reached: 3, at: 3, picked: true, t: 1}))""")
    page.goto(f"{site}get/#install")
    page.wait_for_function("() => document.documentElement.dataset.ready === 'true'")
    assert page.evaluate("window.__get.state.install") is None
    assert command(page) == f"curl -fsSL {site}install.sh | sh"
    expect(page.locator("#start-over")).to_be_visible()
    # a record of the first version kept the recommendation as the install: it is not taken as a pick
    page2 = new_page(1440, 900)
    page2.add_init_script("""localStorage.setItem('nsf.get', JSON.stringify({v: 1, machine: 'linux-nvidia',
        install: 'standard', without: [], dir: '', yes: false, reached: 3, at: 3, t: 1}))""")
    page2.goto(f"{site}get/#install")
    page2.wait_for_function("() => document.documentElement.dataset.ready === 'true'")
    assert command(page2) == f"curl -fsSL {site}install.sh | sh"
    assert page.problems == [] and page2.problems == []


def test_get_dir_problem_is_announced_once(new_page, site):
    page = opened(new_page, site, hash_="#personalize")
    choose_machine(page, "dgx-spark")
    page.locator("#adv > summary").click()
    page.evaluate("""() => { window.__said = 0;
        new MutationObserver((ms) => { window.__said += ms.length; })
            .observe(document.getElementById('dir-err'), {childList: true, characterData: true, subtree: true}); }""")
    page.locator("#dir").press_sequentially("relative-folder")
    expect(page.locator("#dir-err")).to_have_text("Use a full path, starting with / or ~/.")
    assert page.evaluate("window.__said") == 1
    assert page.problems == []


def test_get_pointer_moves_do_not_measure_the_figure_each_time(new_page, site):
    page = opened(new_page, site)
    page.evaluate("""() => { const el = document.getElementById('g-entity'); const real = el.getBoundingClientRect;
        window.__measured = 0; el.getBoundingClientRect = function () { window.__measured += 1; return real.call(this); }; }""")
    for k in range(30):
        page.mouse.move(100 + 20 * k, 200 + 5 * k)
    page.wait_for_timeout(100)
    assert page.evaluate("window.__measured") <= 3      # not once per move (30)
    assert page.problems == []


def test_get_mac_studio_is_the_core_install_as_a_beta_with_the_disclaimer_once(new_page, site):
    page = opened(new_page, site, hash_="#personalize")
    choose_machine(page, "mac")
    expect(page.locator("label[for='m-mac']")).to_contain_text("Mac Studio")
    expect(page.locator("label[for='m-mac'] .badge.beta")).to_have_text("Beta")
    expect(page.locator("label[for='m-mac']")).to_contain_text("Beta only on Mac Studio (Apple silicon)")
    expect(page.locator("#notyet")).to_be_hidden()
    expect(page.locator("#install-set")).to_be_visible()
    expect(page.locator("#i-standard")).to_be_disabled()            # the services need Docker and an NVIDIA GPU
    expect(page.locator("#i-core")).to_be_checked()
    expect(page.locator("#rec-core")).to_be_visible()
    expect(page.locator("label[for='i-core'] .mac-only")).to_be_visible()
    expect(page.locator("label[for='i-core'] .not-mac")).to_be_hidden()
    expect(page.locator("#personalize-next")).to_be_visible()
    page.locator("#personalize-next").click()
    at(page, "prepare")
    for gone in ("Docker that your account may use", "NVIDIA Container Toolkit", "An NVIDIA GPU, and Docker"):
        expect(page.locator("#prepare").get_by_text(gone)).to_be_hidden()
    expect(page.locator("#prepare").get_by_text("Ollama or LM Studio, already running with a model")).to_be_visible()
    disclaimer = "Beta only on Mac Studio: built for it, not yet verified on a real Mac Studio, no guarantee."
    expect(page.locator("#prepare .beta-note")).to_be_visible()
    assert page.locator(".beta-note").count() == 1 and disclaimer in page.locator(".beta-note").inner_text().replace("\xa0", " ")
    assert page.evaluate("t => document.body.innerText.split(t).length - 1", "no guarantee") == 1
    page.evaluate("location.hash = 'install'")
    at(page, "install")
    assert command(page) == f"curl -fsSL {site}install.sh | sh"     # the installer recommends the core install there
    expect(page.locator("#install .summary")).to_contain_text("For a Mac Studio (beta) · Core install, as recommended")
    page.evaluate("location.hash = 'initialize'")
    at(page, "initialize")
    page.locator("#initialize details.fixes summary").click()
    expect(page.locator("#initialize").get_by_text("Docker is not installed on this computer")).to_be_hidden()
    expect(page.locator("#initialize").get_by_text("no local model server answers on this Mac")).to_be_visible()
    page.evaluate("location.hash = 'personalize'")
    at(page, "personalize")
    choose_machine(page, "windows")                           # Windows stays "Not yet", without a command
    expect(page.locator("#notyet")).to_be_visible()
    expect(page.locator("#notyet-h")).to_have_text("Not on Windows yet.")
    expect(page.locator("#install-set")).to_be_hidden()
    expect(page.locator("#personalize-next")).to_be_hidden()
    assert page.locator(".rail li[data-i='2'] a").get_attribute("href") is None    # nothing ahead to visit
    page.evaluate("location.hash = 'install'")
    at(page, "install")
    expect(page.locator("#cmd-install")).to_be_hidden()
    expect(page.locator("#install .unsupported-note")).to_contain_text("No command for Windows yet")
    for later in ("initialize", "awaken"):
        page.evaluate("n => location.hash = n", later)
        at(page, later)
        expect(page.locator(f"#{later} .unsupported-note")).to_be_visible()
        expect(page.locator(f"#{later} .supported-only")).to_be_hidden()
        for link in page.locator(f"#{later} [data-next]").all():
            expect(link).to_be_hidden()
    assert page.problems == []


def test_get_guess_says_it_is_a_guess(new_page, site):
    page = new_page(1440, 900)
    page.add_init_script("""Object.defineProperty(navigator, 'userAgentData', {get: () => undefined});
        Object.defineProperty(navigator, 'platform', {get: () => 'MacIntel'});""")
    page.goto(f"{site}get/#personalize")
    page.wait_for_function("() => document.documentElement.dataset.ready === 'true'")
    expect(page.locator("#guess")).to_contain_text("This looks like a Mac.")
    expect(page.locator("#guess")).to_contain_text("A guess from this browser")
    expect(page.locator("#m-mac")).to_be_checked()                # the Mac Studio card, the beta
    expect(page.locator("#notyet")).to_be_hidden()
    assert command(page) == f"curl -fsSL {site}install.sh | sh"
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
    assert before.endswith("| sh -s -- --without files")      # core is the recommendation here: no --core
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
