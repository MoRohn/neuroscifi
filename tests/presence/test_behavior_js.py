"""Runs the behaviour engine checks under node: events from readings (events.mjs), the director's regions, tables,
priority and guards (director.mjs), the gestures on the rig (behavior.mjs) in tests/presence/behavior_check.mjs; and
the state-fidelity sequences through the client pipeline in tests/presence/fidelity_check.mjs; the eye rule on the
frames the engine draws in tests/presence/eyes_check.mjs. Also checks that the
recorded sequences (fixtures/sequences.json) are what the real aggregator derives now."""
from pathlib import Path
import subprocess
import sys

import pytest

HERE = Path(__file__).resolve().parent


@pytest.mark.parametrize("check, says", [("behavior_check.mjs", "presence behaviour checks passed"),
                                         ("fidelity_check.mjs", "presence fidelity checks passed")])
def test_presence_behaviour_engine(check, says):
    out = subprocess.run(["node", "--max-old-space-size=512", str(HERE / check)], capture_output=True, text=True,
                         timeout=180)
    assert out.returncode == 0, out.stdout + out.stderr
    assert says in out.stdout


def test_the_eye_rule_on_drawn_frames():
    """tests/presence/eyes_check.mjs: every composition with eyes, every size, the motion at its extremes, each
    gesture at its peaks and the pointer in 72 directions (about two minutes here; more on a slower runner)."""
    out = subprocess.run(["node", "--max-old-space-size=512", str(HERE / "eyes_check.mjs")], capture_output=True,
                         text=True, timeout=900)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "presence eye checks passed" in out.stdout


def test_recorded_sequences_are_what_the_aggregator_derives(tmp_path):
    sys.path.insert(0, str(HERE))
    try:
        import sequence_fixtures as sf
    finally:
        sys.path.remove(str(HERE))
    assert sf.SEQUENCES.read_text(encoding="utf-8") == sf.dumps(sf.build(tmp_path))
