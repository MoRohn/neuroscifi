"""Runs tests/js/console_outcome_check.mjs under node: the console's line after an observation shows a skipped belief
revision's sentence (not "revision #[object Object]"), and after an answer the warnings executive.resolve returns."""
from pathlib import Path
import shutil
import subprocess

CHECK = Path(__file__).resolve().parents[1] / "js" / "console_outcome_check.mjs"


def test_the_console_says_a_skipped_belief_revision_and_an_answers_warnings():
    node = shutil.which("node")
    assert node, "node runs the console's checks"
    out = subprocess.run([node, str(CHECK)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and "console outcome check ok" in out.stdout, out.stdout + out.stderr
