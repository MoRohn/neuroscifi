"""Runs the composer's checks (tests/js/ask_check.mjs) under node: ask-state.mjs's four mappings against fixtures built
from the real producers, each line compared with today's words (the node check reads the console's console.js and
index.html as they were before ASK-A, and research-ui.mjs and Pocket's index.html, from the baseline stored in
tests/js/ask_baseline.mjs, no git needed, and runs today's helpers on the same fixtures); ask.mjs in a fake DOM (at rest, the microphone and Send, one path to the
server, the override after a privacy refusal, focus, the count from 80 %, the one state line, the announcement's
rate, ids, its height, dispose); ask.css against RESPONSIVE_SPEC's numbers; no privacy sentence in the composer
(owner decision O27); and no kind of research (the owner's words of 2026-12-04)."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def test_composer_modules():
    out = subprocess.run(["node", "--max-old-space-size=1024", str(ROOT / "tests" / "js" / "ask_check.mjs")],
                         capture_output=True, text=True, timeout=120, cwd=ROOT)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "ask checks passed" in out.stdout


def test_thread_view_model():
    """LIVING S1: the thread's view model (tests/js/thread_check.mjs): every state has a thread, and the table of homes
    (each fact of a label S1 removed has a named home in the thread)."""
    out = subprocess.run(["node", "--max-old-space-size=512", str(ROOT / "tests" / "js" / "thread_check.mjs")],
                         capture_output=True, text=True, timeout=60, cwd=ROOT)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "thread check ok" in out.stdout
