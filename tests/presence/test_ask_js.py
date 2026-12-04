"""Runs the composer's checks (tests/js/ask_check.mjs) under node: ask-state.mjs's four mappings against fixtures built
from the real producers, each line compared with today's words (the node check reads console.js, the console's
index.html, research-ui.mjs and Pocket's index.html at HEAD with `git show` and runs today's helpers on the same
fixtures); ask.mjs in a fake DOM (one path to the server, the override after a privacy refusal, focus, the count, the
hint, the announcement's rate, capture, ids, dispose); ask.css against RESPONSIVE_SPEC's numbers; and no privacy
sentence in the composer (owner decision O27)."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def test_composer_modules():
    out = subprocess.run(["node", "--max-old-space-size=1024", str(ROOT / "tests" / "js" / "ask_check.mjs")],
                         capture_output=True, text=True, timeout=120, cwd=ROOT)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "ask checks passed" in out.stdout
