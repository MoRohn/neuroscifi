"""The entity's vocabulary (docs/presence/COGNITIVE_STATE_MAPPING.md): the fixtures are what the aggregator really
derives; the node check compares the document's tables with interpreter.mjs and draws every fixture (states, blends,
the cue, purity, malformed input, priority, reduced motion); the text snapshots of the plans are current."""
from pathlib import Path
import shutil
import subprocess

import pytest

import cognitive_fixtures

HERE = Path(__file__).resolve().parent
node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def test_the_fixtures_are_what_the_aggregator_derives(tmp_path):
    built = cognitive_fixtures.dumps(cognitive_fixtures.build(tmp_path))
    assert built == cognitive_fixtures.FIXTURES.read_text(encoding="utf-8"), \
        "run .venv/bin/python tests/presence/cognitive_fixtures.py --write"


@node
def test_the_vocabulary_against_the_real_states():
    out = subprocess.run(["node", "--max-old-space-size=1024", str(HERE / "cognitive_check.mjs")], capture_output=True,
                         text=True, timeout=300)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "presence cognitive checks passed" in out.stdout


@node
def test_the_snapshots_are_current():
    out = subprocess.run(["node", "--max-old-space-size=512", str(HERE / "cognitive_snapshots.mjs"), "--check"],
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stdout + out.stderr
