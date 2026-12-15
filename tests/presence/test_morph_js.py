"""Runs the living body's checks under node (tests/presence/morph_check.mjs): geometry, grammar, determinism, bounds
under random input, ablations, continuity between pages (docs/presence/MORPHOGENESIS.md)."""
from pathlib import Path
import subprocess


def test_the_living_body():
    out = subprocess.run(["node", "--max-old-space-size=512", str(Path(__file__).with_name("morph_check.mjs"))],
                         capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "morph_check: ok" in out.stdout
