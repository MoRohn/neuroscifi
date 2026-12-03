"""Runs the presence channel checks (tests/presence/channel_check.mjs) under node: a stopped channel forgets the
version it saw, so the first request after a restart (an unlock) is answered at once, in the console and in Pocket."""
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent


def test_presence_channel_restarts_from_the_whole_state():
    out = subprocess.run(["node", "--max-old-space-size=512", str(HERE / "channel_check.mjs")], capture_output=True,
                         text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "presence channel checks passed" in out.stdout
