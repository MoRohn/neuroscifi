"""The conversation bubble (src/neuroscifi/presence/web/bubble.mjs; .omc/handoffs/morphogenesis/transcript-plan.md
package A): its view model, the fold's part of an answer (answer-frame.mjs drawDisclosures) and its drawing in the ask
box (ask.mjs), under node over one report per form on both surfaces (tests/presence/bubble_check.mjs); and the module
served wherever the ask box is (both apps, Pocket's offline shell, the wheel's data)."""
import json
from pathlib import Path
import shutil
import subprocess

from neuroscifi.pocket.server import task_detail
import answer_frame_fixtures as F

ROOT = Path(__file__).resolve().parents[2]
CHECK = ROOT / "tests" / "presence" / "bubble_check.mjs"
WEB = ROOT / "src" / "neuroscifi" / "presence" / "web"


def test_the_bubble_checks_pass_under_node(tmp_path):
    node = shutil.which("node")
    assert node, "node runs the bubble's checks"
    rows = {}
    for name, (report, _form) in F.all_reports().items():
        task = F.task(report)
        rows[name] = {"console": task, "pocket": task_detail(task)}
    path = tmp_path / "fixtures.json"
    path.write_text(json.dumps(rows))
    out = subprocess.run([node, "--max-old-space-size=512", str(CHECK), str(path)], capture_output=True, text=True,
                         timeout=120, cwd=ROOT)
    assert out.returncode == 0 and "bubble checks passed" in out.stdout, out.stdout + out.stderr


def test_the_bubble_is_served_wherever_the_ask_box_is():
    from neuroscifi import presence
    from neuroscifi.console import server
    assert "bubble.mjs" in presence.SHARED and "bubble.mjs" in presence.POCKET and "bubble.mjs" in presence.CONSOLE
    assert server.ASSETS["/presence/bubble.mjs"] == (str(WEB / "bubble.mjs"), "text/javascript; charset=utf-8")
    shell = (ROOT / "src" / "neuroscifi" / "pocket" / "web" / "sw.js").read_text()
    assert '"/presence/bubble.mjs"' in shell and '"/presence/ask.mjs"' in shell
    assert "web/*" in (ROOT / "pyproject.toml").read_text()      # the wheel carries every file of presence/web
