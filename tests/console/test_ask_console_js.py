"""Runs tests/js/ask_console_check.mjs under node: the console's adapter for the shared ask box (ask-console.mjs).
Every request is the automatic choice (no kind of research, the owner's words of 2026-12-04); the server's answers
map to the ask box's outcomes; the research poll runs for the question the ask box started and stops while the page
is hidden or the server stopped; the microphone is held while a question is sent and on lock."""
from pathlib import Path
import shutil
import subprocess

CHECK = Path(__file__).resolve().parents[1] / "js" / "ask_console_check.mjs"


def test_the_console_s_ask_box_adapter():
    node = shutil.which("node")
    assert node, "node runs the console's checks"
    out = subprocess.run([node, "--max-old-space-size=1024", str(CHECK)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and "ask console check ok" in out.stdout, out.stdout + out.stderr
