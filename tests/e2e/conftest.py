"""Browser fixtures: the bridge runs in-process on a free port against a temporary database.

The browser switch (ADR-107; docs/operations/TESTING.md): `NSF_E2E_BROWSERS` lists the engines, comma-separated,
default `chromium`; allowed `chromium` and `webkit`. Every test that uses the `browser` fixture (directly or through
`new_page`) runs once per listed engine, and its id carries the engine's name (`test_x[chromium]`). Chromium launches
on the host as it always did; WebKit connects to the server in Playwright's container (scripts/ui/webkit_runtime.sh)
at `NSF_WEBKIT_WS`, or at the endpoint that script prints. A listed engine that cannot start fails the run with its
reason: it is never skipped and never replaced by another engine.

The font switch (opt-in, local): `NSF_E2E_FONT_ADJUST=<number>` (for example 0.56 or 0.60) draws every page a test
opens with `font-size-adjust: <number>` on its root before its first paint, close to the CI runner's wider, taller
fallback font; unset, nothing changes."""
import os
import socket
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from _pytest.runner import runtestprotocol
from playwright.sync_api import Browser, BrowserContext, expect, sync_playwright

from neuroscifi.pocket.server import Handler, Store, ThreadingHTTPServer
import nav  # noqa: E402  (tests/e2e/nav.py: Pocket's pages are reached through its menu since package 3C)

ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "test-results"
AXE = ROOT / "node_modules" / "axe-core" / "axe.min.js"
FAKE_MEDIA = ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
              "--autoplay-policy=no-user-gesture-required"]
expect.set_options(timeout=10_000)

ENGINES = ("chromium", "webkit")
# The reason of every test that needs a notification permission granted (pytest.mark.chromium_only)
NO_WEBKIT_NOTIFICATIONS = ("notification permission: this WebKit keeps Notification.permission at 'default' after "
                           "grant_permissions(['notifications']), and requestPermission() does not grant it (run of "
                           "2026-12-03)")
RUNTIME = ROOT / "scripts" / "ui" / "webkit_runtime.sh"
START = "scripts/ui/webkit_runtime.sh start"


def listed_engines(value):
    """The engines `NSF_E2E_BROWSERS=value` asks for, in order and without repeats; unset or blank means chromium.
    Raises ValueError, with the message the run prints, for a name this suite cannot run."""
    names = [n.strip().lower() for n in (value or "").split(",") if n.strip()] or ["chromium"]
    unknown = [n for n in names if n not in ENGINES]
    if unknown:
        raise ValueError(f"NSF_E2E_BROWSERS={value!r} names an engine this suite cannot run: {', '.join(unknown)}. "
                         f"Allowed: {', '.join(ENGINES)} (comma-separated; default chromium).")
    return tuple(dict.fromkeys(names))


def webkit_endpoint():
    """(endpoint, where it came from): NSF_WEBKIT_WS, else what `scripts/ui/webkit_runtime.sh endpoint` prints."""
    if os.environ.get("NSF_WEBKIT_WS"):
        return os.environ["NSF_WEBKIT_WS"], "NSF_WEBKIT_WS"
    out = subprocess.run([str(RUNTIME), "endpoint"], capture_output=True, text=True, timeout=30)
    if out.returncode or not out.stdout.strip():
        return None, f"{RUNTIME.relative_to(ROOT)} endpoint failed: {(out.stderr or out.stdout).strip()}"
    return out.stdout.strip(), f"{RUNTIME.relative_to(ROOT)} endpoint (NSF_WEBKIT_WS is unset)"


def webkit_unreachable(endpoint, source, error):
    """The message a run with webkit listed fails with when no WebKit server answers."""
    return ("NSF_E2E_BROWSERS lists webkit, and no WebKit server answers.\n"
            f"  asked: NSF_E2E_BROWSERS={os.environ.get('NSF_E2E_BROWSERS', '')!r}\n"
            f"  tried: {endpoint or '(no endpoint)'} from {source}: {error}\n"
            f"  start it with: {START}\n"
            "WebKit is never skipped and never replaced by Chromium (ADR-107; owner decision O10: WebKit runs in "
            "Playwright's container). Start the server, or run with NSF_E2E_BROWSERS=chromium.")


def webkit_answers(endpoint, timeout=3.0):
    """None when something listens at the endpoint's host and port, else the reason it does not."""
    try:
        parts = urlsplit(endpoint)
        with socket.create_connection((parts.hostname, parts.port or 80), timeout=timeout):
            return None
    except (OSError, ValueError) as e:
        return f"{type(e).__name__}: {e}"


def font_adjust_script(value):
    """The init script that sets `font-size-adjust: value` on the page's root (CSSOM, so the pages' CSP allows it), or
    None when value is unset or blank. Raises ValueError, with the message the run prints, for a value that is not a
    positive number."""
    if not (value or "").strip():
        return None
    try:
        number = float(value)
    except ValueError:
        number = 0.0
    if not 0 < number < 10:
        raise ValueError(f"NSF_E2E_FONT_ADJUST={value!r} is not a positive number (for example 0.56).")
    return ("(() => { const set = () => { const e = document.documentElement; if (!e) return false; "
            f"e.style.fontSizeAdjust = '{number}'; return true; }}; if (!set()) new MutationObserver((m, o) => "
            "{ if (set()) o.disconnect(); }).observe(document, { childList: true }); })()")


def adjust_every_page(script):
    """Every page opened through a context or a browser gets the init script before its first paint."""
    context_page, browser_page = BrowserContext.new_page, Browser.new_page

    def from_context(self, *a, **k):
        page = context_page(self, *a, **k)
        page.add_init_script(script)
        return page

    def from_browser(self, *a, **k):
        page = browser_page(self, *a, **k)
        page.add_init_script(script)
        return page

    BrowserContext.new_page, Browser.new_page = from_context, from_browser


def pytest_configure(config):
    config.addinivalue_line("markers", "chromium_only(reason): the test drives something only Chromium can fake or "
                                       "expose; with webkit listed its WebKit run is deselected and named, with the "
                                       "reason, in the run's summary")
    config.addinivalue_line("markers", "webkit_only(reason): the test checks a limit of Playwright's WebKit build; its "
                                       "Chromium run is deselected and named, with the reason, in the run's summary")
    try:
        config.nsf_engines = listed_engines(os.environ.get("NSF_E2E_BROWSERS"))
        script = font_adjust_script(os.environ.get("NSF_E2E_FONT_ADJUST"))
    except ValueError as e:
        raise pytest.UsageError(str(e)) from None
    if script:
        adjust_every_page(script)
    config.nsf_engine_deselected = []
    config.nsf_network_changed = []


def pytest_generate_tests(metafunc):
    if "browser" in metafunc.fixturenames:
        metafunc.parametrize("browser", metafunc.config.nsf_engines, indirect=True, scope="session",
                             ids=metafunc.config.nsf_engines)


def pytest_collection_modifyitems(config, items):
    """Deselect, and name, the WebKit runs of `chromium_only` tests and the Chromium runs of `webkit_only` tests; then,
    with webkit listed, fail the whole session before any test runs if no WebKit server answers."""
    keep, dropped, reasons = [], [], []
    for item in items:
        engine = getattr(item, "callspec", None) and item.callspec.params.get("browser")
        mark = engine and item.get_closest_marker("chromium_only" if engine == "webkit" else "webkit_only")
        if mark:
            dropped.append(item)
            reasons.append((mark.name, item.nodeid, mark.args[0] if mark.args else mark.kwargs.get("reason")))
        else:
            keep.append(item)
    if "webkit" in config.nsf_engines and any(
            getattr(i, "callspec", None) and i.callspec.params.get("browser") == "webkit" for i in keep):
        endpoint, source = webkit_endpoint()
        error = webkit_answers(endpoint) if endpoint else "no endpoint"
        if error:
            raise pytest.UsageError(webkit_unreachable(endpoint, source, error))
    if dropped:
        config.hook.pytest_deselected(items=dropped)
        items[:] = keep
        config.nsf_engine_deselected.extend(reasons)


def pytest_terminal_summary(terminalreporter, config):
    for name, nodeid, reason in getattr(config, "nsf_engine_deselected", []):
        terminalreporter.write_line(f"DESELECTED ({name}) {nodeid}: {reason}", yellow=True)
    if "webkit" in getattr(config, "nsf_engines", ()):
        terminalreporter.write_line(PUSH_STUB_NOTICE, yellow=True)
    reruns = getattr(config, "nsf_network_changed", [])
    if reruns:
        terminalreporter.write_line(
            f"{len(reruns)} test(s) rerun after the host's network changed ({NETWORK_CHANGED_ERROR}): " + "; ".join(
                f"{nodeid} ({count} aborted request(s); {outcome} on rerun)" for nodeid, count, outcome in reruns),
            yellow=True)


# Chromium aborts the requests waiting for a connection with this error whenever the host's addresses change, on
# 127.0.0.1 too: its network change notifier (net/base/address_tracker_linux.cc) watches every interface, and another
# tenant's container on this workstation is recreated every 20 s, which deletes and adds a veth interface and its
# IPv6 link-local address (measured 2026-12-03: every burst of this error fell within 10 ms of such an address
# event). Chromium has no launch option that turns the notifier off or makes it ignore an interface.
NETWORK_CHANGED_ERROR = "net::ERR_NETWORK_CHANGED"
NETWORK_CHANGED = f"Failed to load resource: {NETWORK_CHANGED_ERROR}"


def only_the_network_changed(item, reports):
    """True when the test failed in its call and the only thing its pages recorded (new_page) is the host's network
    changing: at least one problem, and every one exactly that console line. The failure itself need not name the
    error: an aborted request leaves a page without what it asked for, and the test then fails on a wait (measured
    2026-12-03: `#menu [data-dest='research']` never appeared, and the page had recorded this line four times and
    nothing else). Anything else (another console error, a page error, nothing recorded at all, a failure in setup or
    teardown) fails the test as before."""
    failed = [r for r in reports if r.failed]
    if len(failed) != 1 or failed[0].when != "call":
        return False
    problems = [p for page in getattr(item, "nsf_pages", []) for p in page.problems]
    return bool(problems) and all(p == NETWORK_CHANGED for p in problems)


def name_page_problems(item, reports):
    """A failed call lists what its pages recorded, so a failure that names no error shows its console errors, and
    which requests the host's network change aborted."""
    pages = getattr(item, "nsf_pages", [])
    problems = [p for page in pages for p in page.problems]
    aborted = [u for page in pages for u in getattr(page, "aborted", [])]
    for report in reports:
        if report.failed and report.when == "call":
            if problems:
                report.sections.append(("page problems", "\n".join(problems)))
            if aborted:
                report.sections.append(("requests aborted by a network change", "\n".join(aborted)))


def pytest_runtest_protocol(item, nextitem):
    """A test that uses new_page, failed in its call, and whose pages recorded nothing but the host's network changing runs once
    more; the first run is reported as `rerun` and named in the run's summary. A second failure, for any reason,
    fails the test."""
    if "new_page" not in getattr(item, "fixturenames", ()):
        return None
    item.ihook.pytest_runtest_logstart(nodeid=item.nodeid, location=item.location)
    reports = runtestprotocol(item, nextitem=nextitem, log=False)
    if only_the_network_changed(item, reports):
        count = sum(p == NETWORK_CHANGED for page in item.nsf_pages for p in page.problems)
        for report in reports:
            if report.failed:
                report.outcome = "rerun"
            item.ihook.pytest_runtest_logreport(report=report)
        item.nsf_pages = []
        reports = runtestprotocol(item, nextitem=nextitem, log=False)
        item.config.nsf_network_changed.append(
            (item.nodeid, count, "failed" if any(r.failed for r in reports) else "passed"))
    name_page_problems(item, reports)
    for report in reports:
        item.ihook.pytest_runtest_logreport(report=report)
    item.ihook.pytest_runtest_logfinish(nodeid=item.nodeid, location=item.location)
    return True


def pytest_report_teststatus(report, config):
    if report.outcome == "rerun":
        return "rerun", "R", ("RERUN", {"yellow": True})
    return None


def paced(per_page: float, pages: int) -> float:
    """The delay to give each of `pages` fixture pages (on distinct sites) so that a research task's reading stage
    lasts what the tests that watch it go by were written for: `pages` pages at `per_page` seconds each, one after
    the other. The individuals under test keep the default `read_ahead`, so pages are fetched several at once, in
    rounds of at most that many, and a round lasts one delay; with the same delay per page the stage would be that
    many times shorter, and a phone polling for progress, or a test that needs the stage to last a second, would
    miss it. Scaling the delay keeps the stage as long as it was while the browser suite exercises the default
    path."""
    import math

    from neuroscifi.webcortex.config import WebConfig
    at_once = max(1, min(WebConfig().read_ahead, pages))
    return per_page * pages / math.ceil(pages / at_once)


class Bridge:
    def __init__(self, folder):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.store = Store(Path(folder) / "e2e.sqlite")
        self.server.pair_lock = threading.Lock()
        self.invite("test-only")
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/"

    def invite(self, code):
        self.server.invitation = code
        self.server.invitation_deadline = time.monotonic() + 120

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        # The product's server (pocket.server.PocketServer) closes the audio beacon and the voice hub that a voice
        # request starts on it (voice.http.hub_for) in its server_close(). This fixture serves the same handler
        # from a plain ThreadingHTTPServer, whose server_close() knows nothing of them: close them here, as the
        # product does, or their threads outlive the test (the session-end thread check, tests/thread_check.py).
        beacon = getattr(self.server, "audio_beacon", None)
        if beacon is not None:
            beacon.close()
        hub = getattr(self.server, "voice_hub", None)
        if hub is not None:
            hub.close()


@pytest.fixture
def bridge(tmp_path):
    b = Bridge(tmp_path)
    yield b
    b.close()


def launch_chromium(browser_type, args):
    """NSF_CHROMIUM (e.g. /usr/bin/chromium) if set, else Playwright's full bundled Chromium in new headless mode.

    Not the default chromium-headless-shell: its browser process registers no binder for
    media.mojom.OnDeviceSpeechRecognition, so the page's own SpeechRecognition.available() feature check gets the
    renderer killed ("bad Mojo message ... reason 123"). Full Chromium of the same build answers "unavailable".
    """
    override = os.environ.get("NSF_CHROMIUM") or None
    return browser_type.launch(executable_path=override, channel=None if override else "chromium", args=args)


def open_browser(pw, engine):
    """The one place where the engines differ in how a browser is obtained.

    - chromium: launched on the host exactly as before the switch. FAKE_MEDIA's flags give it a fake microphone and
      camera that need no prompt, and let media autoplay; they are Chromium command-line flags and WebKit has no
      equivalent (no device exists in the container either), so a test that needs a fake device must say so.
    - webkit: never launched here (Playwright's WebKit cannot start on this host); connected to the server in
      Playwright's container. Everything else is the same for both: `new_context` options (viewport, color_scheme,
      is_mobile, has_touch, permissions, bypass_csp, service_workers, forced_colors) are passed unchanged.
      Differences a test meets on its own, and must not paper over: `new_cdp_session` exists only in Chromium; a
      connected browser's downloads live in the container, so read them with `download.save_as`, never `.path()`.
    """
    if engine == "chromium":
        override = os.environ.get("NSF_CHROMIUM") or None
        b = launch_chromium(pw.chromium, FAKE_MEDIA)
        print(f"\nchromium: {'NSF_CHROMIUM=' + override if override else pw.chromium.executable_path} {b.version}")
        return b
    endpoint, source = webkit_endpoint()
    try:
        b = pw.webkit.connect(endpoint, timeout=30_000)
    except Exception as e:
        pytest.fail(webkit_unreachable(endpoint, source, f"{type(e).__name__}: {e}"), pytrace=False)
    print(f"\nwebkit: {endpoint} ({source}) {b.version}")
    return b


@pytest.fixture(scope="session")
def browser(request):
    """One browser per listed engine (the switch parametrises this fixture: pytest_generate_tests above)."""
    engine = getattr(request, "param", None)
    if engine not in ENGINES:
        pytest.fail("the browser fixture was reached without an engine (requested dynamically?); name it in the "
                    "test's arguments so the switch can give it one", pytrace=False)
    with sync_playwright() as pw:
        b = open_browser(pw, engine)
        yield b
        b.close()


# WebKit's console text for every style-src refusal, whatever was refused (a style attribute, a <style> element).
WEBKIT_STYLE_REFUSAL = ("Refused to apply a stylesheet because its hash, its nonce, or 'unsafe-inline' does not "
                        "appear in the style-src directive of the Content Security Policy.")
# In WebKit each refusal is recorded from its securitypolicyviolation event, which names what was refused.
REPORT_VIOLATIONS = """document.addEventListener('securitypolicyviolation', (e) => {
  const t = e.target;
  window.__nsfViolation({directive: e.effectiveDirective, blocked: e.blockedURI, line: e.lineNumber,
    target: t && t.nodeType === 1 ? t.localName : String(t && t.nodeName),
    styled: Boolean(t && t.hasAttribute && t.hasAttribute('style'))});
}, true);"""


def harmless_in_webkit(v):
    """The two style-src refusals of Playwright WebKit that are not the page's doing, proven harmless
    (docs/presence-project/WEBKIT_RUNTIME.md, "The style-src finding"):
    - `style-src-attr` on a <select> that carries no style attribute: WebKit's own styling inside every <select>
      (one per element; a bare <select> under `style-src 'self'` gives it; the selects look and compute the same
      with the policy bypassed);
    - `style-src-elem` on the document itself: the <style> Playwright adds to the page for a screenshot (gone
      without the screenshot). A <style> the page adds is reported on that <style> element, so it still counts."""
    if v["directive"] == "style-src-attr":
        return v["target"] == "select" and not v["styled"]
    return v["directive"] == "style-src-elem" and v["target"] == "#document"


# Playwright's WebKit build (webkit-2370, Playwright 1.64.1, in its container) replaces the page's process underneath
# Playwright when a page calls PushManager.getSubscription() on a service worker registration: the page stops
# answering scripts, screenshots and reloads, and Playwright reports neither a navigation nor a crash (found
# 2026-12-03; .omc/handoffs/presence/REPORT_WEBKIT_FREEZE_NETNOISE.md, docs/presence-project/WEBKIT_RUNTIME.md).
# Pocket makes that call on every load, so WebKit pages answer it with "no subscription", as Chromium does there.
# test_webkit_limits.py's canary fails when the build no longer breaks: then remove this stub and the canary.
NO_PUSH_SUBSCRIPTION = ("if (self.PushManager) PushManager.prototype.getSubscription = "
                        "function () { return Promise.resolve(null); };")
PUSH_STUB_NOTICE = ("WebKit runs: PushManager.getSubscription() is stubbed to resolve null in every new_page page, "
                    "because Playwright's WebKit build replaces the page's process underneath Playwright on that "
                    "call (found 2026-12-03; canary: tests/e2e/test_webkit_limits.py).")


@pytest.fixture
def new_page(browser, request):
    """Factory: new_page(width, height, **context_options) -> page with dialogs accepted and errors recorded.

    Errors recorded in `page.problems`: page errors and console errors. In WebKit only, a style-src refusal is
    recorded from its violation event instead of WebKit's console line, which does not say what was refused: every
    refusal counts except the two of harmless_in_webkit. (A refusal on an element that is not in the document when it
    is refused sends no event to the document, so WebKit misses it; Chromium, which records every console line, still
    catches it.)

    In WebKit only, PushManager.getSubscription() resolves null (NO_PUSH_SUBSCRIPTION: a defect of Playwright's WebKit
    build; named at the end of every run that lists webkit).

    `routed=True`: the test answers some requests itself with page.route. WebKit's page.route does not see the requests
    of a page its service worker controls (the routing limit of commit cea7771, WEBKIT_RUNTIME.md), so in WebKit only
    the page gets no service worker; Chromium keeps the worker-controlled page.

    The pages are also kept on the test's item (`nsf_pages`), for the one rerun after a host network change
    (pytest_runtest_protocol above). Every context the factory made is closed when the test ends."""
    contexts = []
    request.node.nsf_pages = pages = []
    webkit = browser.browser_type.name == "webkit"

    def make(width=390, height=844, routed=False, **options):
        if routed and webkit:
            options.setdefault("service_workers", "block")
        ctx = browser.new_context(viewport={"width": width, "height": height},
                                  permissions=["microphone", "camera"], **options)
        contexts.append(ctx)
        if webkit:
            ctx.add_init_script(NO_PUSH_SUBSCRIPTION)
            ctx.add_init_script(REPORT_VIOLATIONS)
            ctx.expose_binding("__nsfViolation", lambda source, v: None if harmless_in_webkit(v) else getattr(
                source["page"], "problems", []).append(f"CSP refused {v['blocked']} ({v['directive']}) on "
                                                       f"<{v['target']}>, line {v['line']}"))
        page = ctx.new_page()
        page.problems = []
        page.aborted = []          # the requests the host's network change aborted: named when the test fails
        page.on("requestfailed", lambda r: page.aborted.append(r.url) if NETWORK_CHANGED_ERROR in (
            r.failure or "") else None)
        page.on("pageerror", lambda e: page.problems.append(str(e)))
        page.on("console", lambda m: page.problems.append(m.text) if m.type == "error" and not (
            webkit and m.text == WEBKIT_STYLE_REFUSAL) else None)
        page.on("dialog", lambda d: d.accept())
        pages.append(page)
        return page

    yield make
    for ctx in contexts:
        ctx.close()


def clear_kept_pairing(page):
    """What a browser does to a pairing Pocket keeps sealed on the phone (Day 1 O-3) when it clears the site's storage
    (a private window closed, Safari after 7 days without a visit): the next load is not paired."""
    page.evaluate("""() => new Promise(done => { const q = indexedDB.deleteDatabase("nsf-pair");
                                                  q.onsuccess = q.onerror = q.onblocked = () => done(); })""")


def pair(page, code="test-only"):
    if not page.locator("#code").is_visible():     # Pocket shows one page at a time (package 3C): pairing is on Your machine
        nav.go(page, "spark")
    page.locator("#code").fill(code)
    page.locator("#pairform button").click()
    expect(page.locator("#linkstate")).to_have_text("Paired with your machine")
    expect(page.locator("#message")).to_have_text("Paired.")
