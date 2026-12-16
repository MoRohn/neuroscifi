"""Runs tests/voice/voice_heard_check.mjs under node: the voice client's "heard" (provisional words in reading order with
their settled part, the final text, words withdrawn from a cancelled or refused utterance) and "spoken" (each sentence
when its audio starts, none stopped before it began), handed to the page by the compact control and never through
"nsf:voice"."""
from pathlib import Path
import shutil
import subprocess

CHECK = Path(__file__).resolve().parent / "voice_heard_check.mjs"


def test_heard_and_spoken_events_reach_the_page_in_order():
    node = shutil.which("node")
    assert node, "node runs the voice heard check"
    out = subprocess.run([node, "--max-old-space-size=512", str(CHECK)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and "voice heard check ok" in out.stdout, out.stdout + out.stderr
