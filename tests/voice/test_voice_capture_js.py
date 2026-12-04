"""Runs tests/js/voice_capture_check.mjs under node: the shell's microphone chip follows the real capture. "On" right
after getUserMedia; when the capture's setup then fails, the tracks stop, the voice panel gives its lease back and "off"
is sent; the guided voice check stops its tracks on pagehide as well as turning the chip off. No real microphone."""
from pathlib import Path
import shutil
import subprocess

CHECK = Path(__file__).resolve().parents[1] / "js" / "voice_capture_check.mjs"


def test_the_chip_follows_the_microphone_on_every_error_path():
    node = shutil.which("node")
    assert node, "node runs the voice capture checks"
    out = subprocess.run([node, "--max-old-space-size=512", str(CHECK)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and "voice capture check ok" in out.stdout, out.stdout + out.stderr
