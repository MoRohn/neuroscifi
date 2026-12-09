"""The answer's frame (LIVING S2b-2, ADR-116; src/neuroscifi/presence/web/answer-frame.mjs): its node checks over one
report per form on both surfaces (the console's task and the Pocket server's own shape of it, pocket/server.py
task_detail), and the table of homes (ADR-116, BRIEF_S2B2 6) as data: every piece of today's report has a home after
the frame, on each surface. The browser tests (tests/e2e/test_answer_frame_e2e.py) walk the same table on the real
pages."""
import json
from pathlib import Path
import shutil
import subprocess

from neuroscifi.pocket.server import task_detail
import answer_frame_fixtures as F

ROOT = Path(__file__).resolve().parents[2]
CHECK = ROOT / "tests" / "presence" / "answer_frame_check.mjs"
MODULE = ROOT / "src" / "neuroscifi" / "presence" / "web" / "answer-frame.mjs"


def fixtures(tmp_path):
    rows = {}
    for name, (report, form) in F.all_reports().items():
        task = F.task(report)
        rows[name] = {"console": task, "pocket": task_detail(task), "want": form}
    path = tmp_path / "fixtures.json"
    path.write_text(json.dumps(rows))
    return path


def test_the_frame_checks_pass_under_node(tmp_path):
    node = shutil.which("node")
    assert node, "node runs the frame's checks"
    out = subprocess.run([node, "--max-old-space-size=512", str(CHECK), str(fixtures(tmp_path))], capture_output=True,
                         text=True, timeout=120)
    assert out.returncode == 0 and "answer frame checks passed" in out.stdout, out.stdout + out.stderr


def test_the_fixtures_are_one_report_per_form_on_both_surfaces(tmp_path):
    script = (f"import fs from 'node:fs'; const m = await import({json.dumps((MODULE.parent / 'answer-model.mjs').as_uri())});"
              f"const rows = JSON.parse(fs.readFileSync({json.dumps(str(fixtures(tmp_path)))}, 'utf8'));"
              "console.log(JSON.stringify(Object.fromEntries(Object.entries(rows).map(([k, v]) => [k, ["
              "m.compose(m.factsFromConsole(v.console)).form, m.compose(m.factsFromPocket(v.pocket)).form]]))));")
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60, check=True)
    got = json.loads(out.stdout)
    assert got == {name: [form, form] for name, (_, form) in F.all_reports().items()}
    assert {form for _, form in F.all_reports().values()} == {"verdict", "compare", "memory", "brief", "findings", "document"}


def test_the_table_of_homes_names_a_home_for_every_piece_on_each_surface():
    today = [row["today"] for row in F.HOMES]
    assert len(today) == len(set(today))
    for row in F.HOMES:
        assert row["after"], row["today"]
        for surface in ("console", "pocket"):
            checks = row[surface]
            assert checks, f"{row['today']}: no home on {surface}"
            for selector, state, when in checks:
                assert state in F.HOME_STATES and (state == "n/a") == (selector == ""), (row["today"], selector, state, when)
    # the brief's rows (BRIEF_S2B2 6), each with its home
    assert [row["after"] for row in F.HOMES] == [
        "unchanged, above the frame", "unchanged, in their section",
        "the form's body (a sentence that restates the checked claim: the verdict sentence on top, with its citations), "
        "or for document unchanged",
        "unchanged section; also item blocks in findings and verdict", "unchanged sections, today's order",
        "unchanged, closed as today", "unchanged", "new: the trust line, the caution words, \"n more\"",
        "unchanged, in their section", "unchanged, in their section", "unchanged"]


def test_the_frame_is_served_by_the_console():
    from neuroscifi.console import server
    assert server.ASSETS["/presence/answer-frame.mjs"] == (str(MODULE), "text/javascript; charset=utf-8")
