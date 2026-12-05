"""Runs tests/js/ask_pocket_check.mjs under node: Pocket's adapter for the shared ask box (pocket/web/ask-pocket.mjs,
package ASK-B). Every request is the question alone (no kind of research, the owner's words of 2026-12-04); the
Spark's refusals and the failures the outbox keeps map to today's sentences; the line follows the task the ask box
sent; the outbox's line is drawn when it changes and cleared when nothing waits; the microphone shows only while the
paired Spark offers voice and is held while a question is sent; where it does not but the phone dictates on the device, the same icon dictates into the field (no More, ASK-ANSWERS)."""
from pathlib import Path
import shutil
import subprocess

CHECK = Path(__file__).resolve().parents[1] / "js" / "ask_pocket_check.mjs"


def test_pocket_s_ask_box_adapter():
    node = shutil.which("node")
    assert node, "node runs Pocket's checks"
    out = subprocess.run([node, "--max-old-space-size=1024", str(CHECK)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and "ask pocket check ok" in out.stdout, out.stdout + out.stderr
