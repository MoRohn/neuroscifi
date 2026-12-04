"""The browser switch of conftest.py (ADR-107): NSF_E2E_BROWSERS lists the engines, a listed engine that cannot start
fails the run loudly, and test ids carry the engine. Everything here but the smoke test needs no WebKit server: the
run-level behaviour is checked by running pytest on a small test file in a child process."""
import os
import re
import socket
import subprocess
import sys
import threading
from contextlib import closing
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from conftest import (NETWORK_CHANGED, PUSH_STUB_NOTICE, ROOT, harmless_in_webkit, listed_engines, name_page_problems,
                      webkit_endpoint, webkit_unreachable)

HERE = Path(__file__).resolve().parent
SAMPLE = '''
import pytest

def test_uses_a_page(new_page):
    pass

def test_needs_no_browser():
    pass

@pytest.mark.chromium_only("CDP only: Accessibility.getFullAXTree")
def test_cdp_only(browser):
    pass
'''
WEBKIT_SAMPLE = '''
import pytest

@pytest.mark.webkit_only("a defect of Playwright's WebKit build")
def test_webkit_limit(browser):
    pass
'''


def run_pytest(tmp_path, env, *args, sample=SAMPLE):
    """pytest on `sample` with this folder's conftest as its only plugin; returns (exit code, all output)."""
    (tmp_path / "test_sample.py").write_text(sample)
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    environ = {k: v for k, v in os.environ.items() if k not in ("NSF_E2E_BROWSERS", "NSF_WEBKIT_WS")}
    environ.update(env, PYTHONPATH=os.pathsep.join([str(HERE), str(ROOT / "src"), environ.get("PYTHONPATH", "")]))
    out = subprocess.run([sys.executable, "-m", "pytest", "-p", "conftest", "-p", "no:cacheprovider",
                          "-c", str(tmp_path / "pytest.ini"), "--rootdir", str(tmp_path), "-q", *args,
                          str(tmp_path / "test_sample.py")],
                         capture_output=True, text=True, timeout=120, cwd=tmp_path, env=environ)
    return out.returncode, out.stdout + out.stderr


def closed_port():
    """A loopback port nothing listens on (bound, then released)."""
    with closing(socket.socket()) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.parametrize("value, engines", [
    (None, ("chromium",)), ("", ("chromium",)), (" ", ("chromium",)), ("chromium", ("chromium",)),
    ("webkit", ("webkit",)), ("chromium,webkit", ("chromium", "webkit")), (" WebKit , chromium,webkit,", ("webkit", "chromium")),
])
def test_the_list_is_read_in_order_without_repeats(value, engines):
    assert listed_engines(value) == engines


@pytest.mark.parametrize("value", ["firefox", "chromium,safari", "chrome"])
def test_an_unknown_engine_is_refused_by_name(value):
    with pytest.raises(ValueError) as e:
        listed_engines(value)
    bad = [n.strip() for n in value.split(",") if n.strip() not in ("chromium", "webkit")]
    assert f"names an engine this suite cannot run: {', '.join(bad)}." in str(e.value)
    assert "Allowed: chromium, webkit" in str(e.value)


def test_an_unknown_engine_fails_the_run_before_collection(tmp_path):
    code, out = run_pytest(tmp_path, {"NSF_E2E_BROWSERS": "chromium,firefox"}, "--collect-only")
    assert code == pytest.ExitCode.USAGE_ERROR, out
    assert "ERROR: NSF_E2E_BROWSERS='chromium,firefox' names an engine this suite cannot run: firefox." in out
    assert "test_uses_a_page" not in out


def test_webkit_with_no_server_fails_the_session_and_says_how_to_start_it(tmp_path):
    endpoint = f"ws://127.0.0.1:{closed_port()}/"
    code, out = run_pytest(tmp_path, {"NSF_E2E_BROWSERS": "webkit", "NSF_WEBKIT_WS": endpoint})
    assert code == pytest.ExitCode.USAGE_ERROR, out
    assert "NSF_E2E_BROWSERS lists webkit, and no WebKit server answers." in out
    assert f"tried: {endpoint} from NSF_WEBKIT_WS: ConnectionRefusedError" in out
    assert "start it with: scripts/ui/webkit_runtime.sh start" in out
    assert "never skipped and never replaced by Chromium" in out
    # Nothing ran: no test passed on another engine, and nothing was reported as skipped.
    assert not re.search(r"\d+ (passed|skipped|failed|error)", out), out
    assert "[chromium]" not in out


def test_the_message_names_what_was_asked_tried_and_the_start_command(monkeypatch):
    monkeypatch.setenv("NSF_E2E_BROWSERS", "chromium,webkit")
    text = webkit_unreachable("ws://127.0.0.1:1/", "NSF_WEBKIT_WS", "ConnectionRefusedError: refused")
    assert "asked: NSF_E2E_BROWSERS='chromium,webkit'" in text
    assert "tried: ws://127.0.0.1:1/ from NSF_WEBKIT_WS: ConnectionRefusedError: refused" in text
    assert "start it with: scripts/ui/webkit_runtime.sh start" in text


def test_without_nsf_webkit_ws_the_endpoint_comes_from_the_runtime_script(monkeypatch):
    monkeypatch.delenv("NSF_WEBKIT_WS", raising=False)
    monkeypatch.setenv("NSF_WEBKIT_PORT", "29399")
    endpoint, source = webkit_endpoint()
    assert endpoint == "ws://127.0.0.1:29399/"
    assert source == "scripts/ui/webkit_runtime.sh endpoint (NSF_WEBKIT_WS is unset)"


def test_ids_carry_the_engine_and_chromium_only_runs_are_named_with_their_reason(tmp_path):
    # Something must answer at the endpoint for the session to start; collection opens no browser.
    with closing(socket.socket()) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        endpoint = f"ws://127.0.0.1:{listener.getsockname()[1]}/"
        code, out = run_pytest(tmp_path, {"NSF_E2E_BROWSERS": "chromium,webkit", "NSF_WEBKIT_WS": endpoint},
                               "--collect-only")
    assert code == pytest.ExitCode.OK, out
    assert "test_sample.py::test_uses_a_page[chromium]" in out
    assert "test_sample.py::test_uses_a_page[webkit]" in out
    assert "test_sample.py::test_needs_no_browser\n" in out          # no browser, run once, no engine in its id
    assert "test_sample.py::test_cdp_only[chromium]" in out
    assert "test_sample.py::test_cdp_only[webkit]\n" not in out
    assert ("DESELECTED (chromium_only) test_sample.py::test_cdp_only[webkit]: CDP only: "
            "Accessibility.getFullAXTree") in out
    assert "4/5 tests collected (1 deselected)" in out


def test_the_default_run_is_chromium_only(tmp_path):
    code, out = run_pytest(tmp_path, {}, "--collect-only")
    assert code == pytest.ExitCode.OK, out
    assert "test_uses_a_page[chromium]" in out and "webkit" not in out
    assert "test_cdp_only[chromium]" in out and "DESELECTED" not in out
    assert "stubbed" not in out


def test_webkit_only_runs_are_named_and_the_push_stub_is_announced_when_webkit_is_listed(tmp_path):
    with closing(socket.socket()) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        endpoint = f"ws://127.0.0.1:{listener.getsockname()[1]}/"
        code, out = run_pytest(tmp_path, {"NSF_E2E_BROWSERS": "chromium,webkit", "NSF_WEBKIT_WS": endpoint},
                               "--collect-only", sample=WEBKIT_SAMPLE)
    assert code == pytest.ExitCode.OK, out
    assert "test_sample.py::test_webkit_limit[webkit]" in out
    assert ("DESELECTED (webkit_only) test_sample.py::test_webkit_limit[chromium]: a defect of Playwright's WebKit "
            "build") in out
    assert "1/2 tests collected (1 deselected)" in out
    assert PUSH_STUB_NOTICE in out


def test_the_default_run_names_its_deselected_webkit_only_runs_and_stubs_nothing(tmp_path):
    code, out = run_pytest(tmp_path, {}, "--collect-only", sample=WEBKIT_SAMPLE)
    assert code == pytest.ExitCode.NO_TESTS_COLLECTED, out
    assert ("DESELECTED (webkit_only) test_sample.py::test_webkit_limit[chromium]: a defect of Playwright's WebKit "
            "build") in out
    assert "stubbed" not in out


@pytest.mark.parametrize("violation, harmless", [
    ({"directive": "style-src-attr", "target": "select", "styled": False}, True),
    ({"directive": "style-src-attr", "target": "select", "styled": True}, False),
    ({"directive": "style-src-attr", "target": "div", "styled": True}, False),
    ({"directive": "style-src-elem", "target": "#document", "styled": False}, True),
    ({"directive": "style-src-elem", "target": "style", "styled": False}, False),
    ({"directive": "script-src-elem", "target": "#document", "styled": False}, False),
])
def test_only_the_two_proven_webkit_refusals_are_excused(violation, harmless):
    assert harmless_in_webkit(violation) is harmless


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Strict(Quiet):
    """Serves the folder under the console's style policy (`style-src 'self'`)."""

    def end_headers(self):
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; "
                                                    "img-src data:")
        super().end_headers()


@pytest.mark.parametrize("body, counted", [
    ('<select><option>Alpha</option></select>', False),
    ('<p style="color: red">styled</p>', True),
    ('<p id="p">text</p><script src="add-style.js"></script>', True),
])
def test_a_refused_style_counts_in_every_engine_and_a_bare_select_does_not(new_page, tmp_path, body, counted):
    (tmp_path / "index.html").write_text(f'<!doctype html><title>csp</title><link rel="icon" href="data:,">{body}')
    (tmp_path / "add-style.js").write_text(
        "const s = document.createElement('style'); s.textContent = 'p { color: red }'; document.head.append(s);")
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Strict, directory=str(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        page = new_page(390, 844)
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.screenshot(path=str(tmp_path / "shot.png"))      # in WebKit, Playwright's own <style> is refused here
        page.wait_for_timeout(300)
        assert bool(page.problems) is counted, page.problems
    finally:
        server.shutdown()
        server.server_close()


def test_smoke_a_page_opens_in_the_listed_engine(request, browser, new_page, tmp_path):
    """Runs once per listed engine; with webkit listed this is the WebKit smoke test (through the container)."""
    engine = request.node.callspec.params["browser"]
    assert request.node.name.endswith(f"[{engine}]")
    assert browser.browser_type.name == engine
    (tmp_path / "index.html").write_text('<!doctype html><title>switch</title><link rel="icon" href="data:,">'
                                         '<p id="ua"></p>'
                                         '<script src="ua.js"></script>')
    (tmp_path / "ua.js").write_text("document.getElementById('ua').textContent = navigator.userAgent;")
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        page = new_page(390, 844)
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        ua = page.locator("#ua").text_content()
        assert page.title() == "switch"
        assert page.viewport_size == {"width": 390, "height": 844}
        # conftest.NO_PUSH_SUBSCRIPTION: in WebKit pages only
        assert page.evaluate("String(PushManager.prototype.getSubscription).includes('[native code]')") is (
            engine == "chromium")
        if engine == "webkit":
            assert "AppleWebKit" in ua and "Chrome" not in ua, ua
        else:
            assert "Chrome/" in ua, ua
        assert page.problems == [], page.problems
    finally:
        server.shutdown()
        server.server_close()


class _Report:
    def __init__(self, when, failed, longrepr=""):
        self.when, self.failed, self.longrepr, self.sections = when, failed, longrepr, []


class _Item:
    def __init__(self, *problems):
        self.nsf_pages = [type("Page", (), {"problems": list(p)})() for p in problems]


def _run(call_failed=True, setup_failed=False, teardown_failed=False):
    return [_Report("setup", setup_failed), _Report("call", call_failed, "Locator expected to have count '1'"),
            _Report("teardown", teardown_failed)]


def test_a_failed_call_lists_what_its_pages_recorded_and_a_pass_lists_nothing():
    failed, passed = _run(), _run(call_failed=False)
    item = _Item([NETWORK_CHANGED], ["TypeError: x is undefined"])
    name_page_problems(item, failed)
    name_page_problems(item, passed)
    assert [r.sections for r in failed] == [[], [("page problems", NETWORK_CHANGED + "\nTypeError: x is undefined")], []]
    assert all(r.sections == [] for r in passed)
    quiet = _run()
    name_page_problems(_Item([]), quiet)
    assert all(r.sections == [] for r in quiet)
    late = _run(call_failed=False, teardown_failed=True)          # only a failed call is given the list
    name_page_problems(item, late)
    assert all(r.sections == [] for r in late)
    lost = _Item([NETWORK_CHANGED])
    lost.nsf_pages[0].aborted = ["http://127.0.0.1:1/presence/shell.mjs"]
    named = _run()
    name_page_problems(lost, named)
    assert named[1].sections == [("page problems", NETWORK_CHANGED),
                                 ("requests aborted by a network change", "http://127.0.0.1:1/presence/shell.mjs")]
