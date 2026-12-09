"""Runs the motion engine checks (tests/presence/motion_check.mjs) under node: unchanged slots keep their life across a
re-plan, per-slot springs with a start delay by role, the pose rig and its hard limits, objects that move with the
body, reduced motion drawing the same static geometry as before, and the same inputs giving the same frames."""
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent


def test_presence_motion_engine_mechanisms():
    out = subprocess.run(["node", "--max-old-space-size=512", str(HERE / "motion_check.mjs")], capture_output=True,
                         text=True, timeout=120)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "presence motion checks passed" in out.stdout
