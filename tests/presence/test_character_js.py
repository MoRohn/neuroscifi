"""Runs the character checks (tests/presence/character_check.mjs) under node: Neuro in every activity scene, the same
creature at the same size, using its object (ADR-114); at 40 px a clear gap of at least 1 px between the eyes and the
creature at least 0.62 of its solo size; nothing in front of the eyes; the roles of the marks and what the creature
holds; what the 22 px indicator keeps."""
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent


def test_presence_character_in_every_activity_scene():
    out = subprocess.run(["node", "--max-old-space-size=512", str(HERE / "character_check.mjs")], capture_output=True,
                         text=True, timeout=120)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "presence character checks passed" in out.stdout
