"""Runs the checks of what the entity makes, holds and becomes under node (tests/presence/expressive_check.mjs;
docs/presence/EXPRESSIVE_FORM.md)."""
from pathlib import Path
import subprocess


def test_what_it_shows_is_sound_bounded_and_true_to_what_is_known():
    out = subprocess.run(["node", "--max-old-space-size=512", str(Path(__file__).with_name("expressive_check.mjs"))],
                         capture_output=True, text=True, timeout=600)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "expressive_check: ok" in out.stdout
