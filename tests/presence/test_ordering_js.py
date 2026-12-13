"""Runs the Presence ordering checks (tests/presence/ordering_check.mjs) under node (V1 P-c): a reading numbered lower
than the last one applied is stale and an equal one a duplicate, both dropped before the page sees them, so no event
fires for them and the newest state is drawn; Pocket polls at the fast pace for a stated window after a send."""
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent


def test_presence_drops_stale_and_duplicated_readings_and_polls_fast_after_a_send():
    out = subprocess.run(["node", "--max-old-space-size=512", str(HERE / "ordering_check.mjs")], capture_output=True,
                         text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "presence ordering checks passed" in out.stdout
