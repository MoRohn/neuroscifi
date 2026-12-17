"""Day 1 package 6 (UAT-09): a hedged, cited answer on weak evidence is shown with its caution (node checks)."""
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent


def test_a_hedged_answer_on_weak_evidence_is_shown_with_its_caution():
    out = subprocess.run(["node", "--max-old-space-size=512", str(HERE / "day1_p6_hedged_check.mjs")], capture_output=True,
                         text=True, timeout=120)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "day1 p6 hedged answer checks passed" in out.stdout


def test_a_remark_during_research_does_not_hide_its_answer():
    out = subprocess.run(["node", "--max-old-space-size=512", str(HERE / "day1_p6_cards_check.mjs")], capture_output=True,
                         text=True, timeout=120)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "day1 p6 cards checks passed" in out.stdout
