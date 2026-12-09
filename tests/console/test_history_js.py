"""Runs tests/js/history_check.mjs under node: Research history's item (console/web/history.mjs; LIVING S3b, ADR-120).
Every status word, Proposed, cancelling and "no worker yet", every origin, and the table of homes as data: each column
of the old table is a fact on the item, in words."""
from pathlib import Path
import shutil
import subprocess

CHECK = Path(__file__).resolve().parents[1] / "js" / "history_check.mjs"


def test_the_history_item():
    node = shutil.which("node")
    assert node, "node runs the console's checks"
    out = subprocess.run([node, "--max-old-space-size=1024", str(CHECK)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and "history check ok" in out.stdout, out.stdout + out.stderr
