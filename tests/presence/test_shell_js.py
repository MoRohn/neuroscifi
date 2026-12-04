"""Runs the shared shell's checks (tests/js/shell_check.mjs) under node: the destination table against today's pages and
the parity JSON, the router's rules, the palette's ranking, the shortcuts, the attention chip's model, the focus policy,
the order of closing a sheet and navigating, the device classes against shell.css, and mountShell in a fake DOM. Also
checks that tests/e2e/nav.py reads its table from destinations.mjs (one list, no copy in Python)."""
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
import nav  # noqa: E402


def test_shell_modules():
    out = subprocess.run(["node", str(ROOT / "tests" / "js" / "shell_check.mjs")], capture_output=True, text=True,
                         timeout=120)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "shell checks passed" in out.stdout


def test_nav_reads_the_one_destination_table():
    table = nav.destinations()
    assert {e["app"] for e in table} == {"console", "pocket"}
    assert nav.entry("console", "overview")["hash"] == "#overview"
    assert nav.entry("pocket", "field")["hash"] == "#workspace"
    assert [e["id"] for e in table if e["app"] == "pocket" and e["owner"]] == []
    try:
        nav.entry("pocket", "overview")
    except KeyError as e:
        assert "pocket" in str(e) and "overview" in str(e)
    else:
        raise AssertionError("a console destination is not Pocket's")
    source = Path(nav.__file__).read_text(encoding="utf-8")
    assert not re.search(r"""['"]#(overview|research|questions|spark|workspace|knowledge)['"]""", source), \
        "nav.py keeps no copy of the table"
