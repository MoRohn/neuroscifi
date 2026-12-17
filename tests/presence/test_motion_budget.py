"""Reduce Motion keeps its limits (ADR-154): scripts/ui/motion_measure.mjs plays every
state, change, made thing, whole-body figure, work, gesture and input through the production pipeline with Full motion
and with Reduce Motion, and fails when Reduce goes beyond a limit, stops moving, or lets two states look alike. A part
added to the figure later is measured here without knowing of the setting."""
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def test_reduce_motion_keeps_its_limits(tmp_path):
    out = tmp_path / "motion.json"
    run = subprocess.run(["node", "--max-old-space-size=768", str(ROOT / "scripts/ui/motion_measure.mjs"), "--check", "--out", str(out)],
                         capture_output=True, text=True, timeout=600, cwd=ROOT)
    assert run.returncode == 0, run.stdout + run.stderr
    got = json.loads(out.read_text(encoding="utf-8"))
    assert set(got["reduce_keeps"]) == {"speed", "travel", "range", "turn", "grow", "fade", "halo", "alive", "apart"}
    assert all(k["kept"] for k in got["reduce_keeps"].values()), got["reduce_keeps"]
    # Reduce is clearly calmer than Full where Full moves most, and the figure goes on moving in every scene
    for scene, row in got["scenes"].items():
        assert row["reduce"]["alive"] > 0, scene
        assert row["reduce"]["faults"] is None, (scene, row["reduce"]["faults"])
    assert got["worst"]["speed"]["reduce"][1] * 4 < got["worst"]["speed"]["full"][1]


def test_the_budget_and_the_calm_presence():
    """tests/presence/calm_check.mjs: two budgets only, the body's time at the budget's pace, and nothing made, taken or
    lit for words about danger or grief."""
    run = subprocess.run(["node", "--max-old-space-size=512", str(ROOT / "tests/presence/calm_check.mjs")], capture_output=True,
                         text=True, timeout=300, cwd=ROOT)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "calm checks passed" in run.stdout
