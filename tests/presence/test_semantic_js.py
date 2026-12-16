"""Runs the checks of the shared context and the form it gives the body under node (tests/presence/semantic_check.mjs;
docs/presence/SEMANTIC_FORM.md)."""
from pathlib import Path
import subprocess


def test_the_conversation_gives_the_body_its_form():
    out = subprocess.run(["node", "--max-old-space-size=512", str(Path(__file__).with_name("semantic_check.mjs"))],
                         capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "semantic_check: ok" in out.stdout
