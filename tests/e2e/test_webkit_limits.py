"""Limits of Playwright's WebKit build that the suite works around, each checked so the workaround cannot outlive the
limit (docs/presence-project/WEBKIT_RUNTIME.md, "Limits of this WebKit"). These tests run only when webkit is listed
(NSF_E2E_BROWSERS); their Chromium runs are deselected and named at the end of the run.

The page here is a scratch page with a one-line service worker: no product code."""
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import expect

NOT_CHROMIUM = "checks a defect of Playwright's WebKit build; Chromium answers getSubscription() with null"
INDEX = ('<!doctype html><title>push</title><link rel="icon" href="data:,"><p id="state">waiting</p>'
         '<script src="register.js"></script>')
REGISTER = ("navigator.serviceWorker.register('/sw.js').then(() => navigator.serviceWorker.ready)"
            ".then(() => { document.getElementById('state').textContent = 'ready'; });")
WORKER = "self.addEventListener('fetch', () => {});"
# Pocket's call (pocket/web/research-ui.mjs, browserSub), started 200 ms later so the evaluate that starts it has
# answered before anything can happen to the page's process.
ASK_FOR_SUBSCRIPTION = ("() => { setTimeout(() => navigator.serviceWorker.ready"
                        ".then(r => r.pushManager.getSubscription()).then(s => { window.subscription = s; }), 200); }")


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture
def push_page_url(tmp_path):
    (tmp_path / "index.html").write_text(INDEX)
    (tmp_path / "register.js").write_text(REGISTER)
    (tmp_path / "sw.js").write_text(WORKER)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()
    server.server_close()


def open_controlled(page, url):
    page.set_default_timeout(10_000)
    page.goto(url)
    expect(page.locator("#state")).to_have_text("ready")


@pytest.mark.webkit_only(NOT_CHROMIUM)
def test_canary_webkit_still_breaks_on_get_subscription(browser, push_page_url):
    """Without the suite's stub, the three lines Pocket runs on every load leave the page unable to answer: a reload
    times out. Every call is bounded; the context is closed whatever happens."""
    context = browser.new_context()            # not new_page: this context has no stub
    try:
        page = context.new_page()
        open_controlled(page, push_page_url)
        assert page.evaluate("String(PushManager.prototype.getSubscription).includes('[native code]')"), \
            "the canary's page must not carry the stub"
        page.reload(timeout=5_000)              # the page answers until it asks for its subscription
        expect(page.locator("#state")).to_have_text("ready")
        page.evaluate(ASK_FOR_SUBSCRIPTION)
        time.sleep(1.5)
        try:
            page.reload(timeout=5_000)
        except PlaywrightTimeoutError:
            return
        pytest.fail("Playwright WebKit no longer breaks on getSubscription(): remove the stub in conftest.py and "
                    "this test", pytrace=False)
    finally:
        context.close()


@pytest.mark.webkit_only(NOT_CHROMIUM)
def test_the_stub_keeps_such_a_page_answering(new_page, push_page_url):
    """The same page and the same call through new_page (with the stub): the call answers null, as Chromium's does,
    and the page goes on answering."""
    page = new_page()
    open_controlled(page, push_page_url)
    page.evaluate(ASK_FOR_SUBSCRIPTION)
    page.wait_for_function("'subscription' in window", timeout=5_000)
    assert page.evaluate("window.subscription") is None
    page.reload(timeout=5_000)
    expect(page.locator("#state")).to_have_text("ready")
    assert page.problems == [], page.problems
