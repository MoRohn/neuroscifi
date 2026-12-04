"""The one rerun after a host network change (conftest.py: pytest_runtest_protocol). Chromium aborts loopback requests
with net::ERR_NETWORK_CHANGED when another container on this workstation adds or removes a network interface; a test
whose pages recorded that console line and nothing else runs once more and is named in the run's summary, whatever
its failure says (an aborted request leaves a page without what it asked for, and the test fails on a wait that names
no error). These tests prove that nothing else is excused: a real console error, a page error,
net::ERR_CONNECTION_REFUSED and net::ERR_FAILED still fail at once, a failure whose pages recorded nothing fails at
once, and a test that fails again on its second run fails, for a second network change or for any other reason.

The cases run in one child pytest (this folder's conftest as its only plugin), in Chromium. The network change itself
cannot be caused on demand, so the page logs Chromium's exact console line; the other errors are real."""
import os
import re
import socket
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from conftest import NETWORK_CHANGED, ROOT

HERE = Path(__file__).resolve().parent
SAMPLE = '''
import os
from pathlib import Path

import pytest

RUNS = Path(os.environ["NOISE_RUNS"])
CLOSED = int(os.environ["NOISE_CLOSED_PORT"])
CHANGED = "console.error('Failed to load resource: net::ERR_NETWORK_CHANGED')"


def attempt(name):
    """How many times this test has started, this one included."""
    with RUNS.open("a") as f:
        f.write(name + "\\n")
    return RUNS.read_text().split().count(name)


def page_with(new_page, script):
    page = new_page()
    page.set_content(f"<!doctype html><title>noise</title><script>{script}</script>")
    page.wait_for_timeout(200)
    return page


def test_changed_once(new_page):
    page = page_with(new_page, CHANGED if attempt("changed_once") == 1 else "")
    assert page.problems == [], page.problems


def test_changed_twice(new_page):
    attempt("changed_twice")
    page = page_with(new_page, CHANGED)
    assert page.problems == [], page.problems


def test_connection_refused(new_page):
    attempt("connection_refused")
    page = new_page()
    page.set_content(f'<!doctype html><title>noise</title><img src="http://127.0.0.1:{CLOSED}/x.png">')
    page.wait_for_timeout(500)
    assert page.problems == [], page.problems


def test_err_failed(new_page):
    attempt("err_failed")
    page = new_page()
    page.route("**/x.png", lambda route: route.abort("failed"))
    page.set_content('<!doctype html><title>noise</title><img src="http://127.0.0.1:9/x.png">')
    page.wait_for_timeout(500)
    assert page.problems == [], page.problems


def test_console_error(new_page):
    attempt("console_error")
    page = page_with(new_page, "console.error('boom')")
    assert page.problems == [], page.problems


def test_changed_with_page_error(new_page):
    attempt("changed_with_page_error")
    page = page_with(new_page, CHANGED + "; setTimeout(() => { throw new Error('kaput'); })")
    assert page.problems == [], page.problems


def test_changed_with_refused(new_page):
    attempt("changed_with_refused")
    page = page_with(new_page, CHANGED)
    page.set_content(f'<!doctype html><title>noise</title><img src="http://127.0.0.1:{CLOSED}/x.png">')
    page.wait_for_timeout(500)
    assert page.problems == [], page.problems


def test_changed_but_failing_for_another_reason(new_page):
    attempt("another_reason")
    page_with(new_page, CHANGED)
    assert 1 == 2, "a different failure"


def test_changed_and_waiting_in_vain_once(new_page):
    first = attempt("in_vain_once") == 1
    page_with(new_page, CHANGED if first else "")
    assert not first, "the page never showed what it asked for"


def test_failing_with_nothing_recorded(new_page):
    attempt("nothing_recorded")
    page_with(new_page, "")
    assert 1 == 2, "a different failure"


@pytest.fixture
def breaks_afterwards():
    yield
    raise RuntimeError("the fixture broke after the test")


def test_changed_and_broken_in_teardown(breaks_afterwards, new_page):
    attempt("teardown")
    page_with(new_page, CHANGED)


def test_names_the_error_without_new_page():
    attempt("without_new_page")
    raise AssertionError("Failed to load resource: net::ERR_NETWORK_CHANGED")


def test_passes(new_page):
    attempt("passes")
    page = page_with(new_page, "")
    assert page.problems == []
'''


def closed_port():
    with closing(socket.socket()) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def child(tmp_path_factory):
    """(exit code, output, {case: times started}) of one child pytest over SAMPLE, in Chromium."""
    folder = tmp_path_factory.mktemp("noise")
    (folder / "test_sample.py").write_text(SAMPLE)
    (folder / "pytest.ini").write_text("[pytest]\n")
    runs = folder / "runs.txt"
    environ = {k: v for k, v in os.environ.items() if k not in ("NSF_E2E_BROWSERS", "NSF_WEBKIT_WS")}
    environ.update(PYTHONPATH=os.pathsep.join([str(HERE), str(ROOT / "src"), environ.get("PYTHONPATH", "")]),
                   NOISE_RUNS=str(runs), NOISE_CLOSED_PORT=str(closed_port()),
                   COLUMNS="1000")  # the short summary keeps each failure's message whole
    out = subprocess.run([sys.executable, "-m", "pytest", "-p", "conftest", "-p", "no:cacheprovider",
                          "-c", str(folder / "pytest.ini"), "--rootdir", str(folder), "-q", "-rA",
                          str(folder / "test_sample.py")],
                         capture_output=True, text=True, timeout=180, cwd=folder, env=environ)
    started = runs.read_text().split() if runs.exists() else []
    return out.returncode, out.stdout + out.stderr, {name: started.count(name) for name in set(started)}


def outcome(out, test):
    found = re.findall(rf"^(PASSED|FAILED|ERROR) test_sample\.py::{test}\[chromium\]", out, re.M)
    assert len(found) == 1, out
    return found[0]


def test_the_console_line_is_chromiums():
    assert NETWORK_CHANGED == "Failed to load resource: net::ERR_NETWORK_CHANGED"


RERUNS = ("4 test(s) rerun after the host's network changed (net::ERR_NETWORK_CHANGED): "
          "test_sample.py::test_changed_once[chromium] (1 aborted request(s); passed on rerun); "
          "test_sample.py::test_changed_twice[chromium] (1 aborted request(s); failed on rerun); "
          "test_sample.py::test_changed_but_failing_for_another_reason[chromium] (1 aborted request(s); failed on "
          "rerun); "
          "test_sample.py::test_changed_and_waiting_in_vain_once[chromium] (1 aborted request(s); passed on rerun)")


def test_one_network_change_reruns_once_and_is_named(child):
    code, out, started = child
    assert started["changed_once"] == 2
    assert outcome(out, "test_changed_once") == "PASSED"
    assert RERUNS in out, out
    assert re.search(r"\b4 rerun\b", out), out


def test_a_failure_that_names_no_error_reruns_once_when_its_pages_saw_only_the_network_change(child):
    code, out, started = child
    assert started["in_vain_once"] == 2
    assert outcome(out, "test_changed_and_waiting_in_vain_once") == "PASSED"
    assert started["another_reason"] == 2                  # it fails again on its second run: it fails
    assert outcome(out, "test_changed_but_failing_for_another_reason") == "FAILED"
    assert re.search(r"^FAILED test_sample\.py::test_changed_but_failing_for_another_reason\[chromium\] - "
                     r"AssertionError: a different failure", out, re.M), out


def test_a_failed_test_lists_what_its_pages_recorded(child):
    code, out, started = child
    assert re.search(r"-+ page problems -+\nFailed to load resource: net::ERR_NETWORK_CHANGED\nkaput\n", out), out


def test_a_second_network_change_fails_the_test(child):
    code, out, started = child
    assert started["changed_twice"] == 2
    assert outcome(out, "test_changed_twice") == "FAILED"
    assert code == pytest.ExitCode.TESTS_FAILED


@pytest.mark.parametrize("test, case, error", [
    ("test_connection_refused", "connection_refused", "net::ERR_CONNECTION_REFUSED"),
    ("test_err_failed", "err_failed", "net::ERR_FAILED"),
    ("test_console_error", "console_error", "boom"),
    ("test_changed_with_page_error", "changed_with_page_error", "kaput"),
    ("test_changed_with_refused", "changed_with_refused", "net::ERR_CONNECTION_REFUSED"),
])
def test_any_other_error_fails_at_once(child, test, case, error):
    code, out, started = child
    assert started[case] == 1, out
    assert outcome(out, test) == "FAILED"
    assert re.search(rf"^FAILED test_sample\.py::{test}\[chromium\] - .*{re.escape(error)}", out, re.M), out


@pytest.mark.parametrize("test, case", [
    ("test_failing_with_nothing_recorded", "nothing_recorded"),
    ("test_names_the_error_without_new_page", "without_new_page"),
])
def test_a_failure_without_a_recorded_network_change_is_not_rerun(child, test, case):
    code, out, started = child
    assert started[case] == 1, out
    assert re.search(rf"^FAILED test_sample\.py::{test}(\[chromium\])? - AssertionError: ", out, re.M), out


def test_a_failure_after_the_call_is_not_rerun(child):
    code, out, started = child
    assert started["teardown"] == 1, out
    assert re.search(r"^ERROR test_sample\.py::test_changed_and_broken_in_teardown\[chromium\] - RuntimeError: ", out,
                     re.M), out


def test_a_passing_test_runs_once(child):
    code, out, started = child
    assert started["passes"] == 1
    assert outcome(out, "test_passes") == "PASSED"
