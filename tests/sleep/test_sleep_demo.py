"""The recorded demonstration of a sleep cycle (package S1-D, scripts/sleep_demo.py): Part 1 runs here in its reduced
form and every check passes; the committed record (docs/quality/evidence/sleep_demo.json) has its shape, says what was
simulated and what was real, holds no home path, and was written on a commit of this history by the script as it is
now (the script unchanged since that commit; the record commit itself comes after it)."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "sleep_demo.py"
EVIDENCE = ROOT / "docs" / "quality" / "evidence" / "sleep_demo.json"
PART1 = [
    "scheduled_cycle",
    "continuity_three_nights",
    "interruption_by_the_owner",
    "kill_and_restart",
    "two_starters_at_once",
    "quiet",
    "owner_commands",
    "off_means_absent",
    "measurements",
]
PART2 = ["real_clock_nsf_start"]
KEYS = {
    "evidence",
    "package",
    "command",
    "commit",
    "dirty",
    "generated_at",
    "host",
    "failures",
    "simulated",
    "real",
    "not_as_specified",
    "observations",
    "part1",
    "part2",
}


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def _shape(record, parts):
    assert set(record) == KEYS
    assert record["command"].startswith(
        'cd "$REPO" && PYTHONPATH=src python scripts/sleep_demo.py'
    )
    assert record["simulated"] and record["real"]
    failed = [
        f"{p}: {c['name']}"
        for p in ("part1", "part2")
        for c in (record[p] or {}).get("checks", [])
        if not c["passed"]
    ]
    assert record["not_as_specified"] == failed and len(record["failures"]) == len(
        failed
    )
    assert all(
        said.startswith(name + ": ") for said, name in zip(record["failures"], failed)
    )
    for part, names in parts.items():
        assert [c["name"] for c in record[part]["checks"]] == names
        for check in record[part]["checks"]:
            assert isinstance(check["passed"], bool) and isinstance(
                check["facts"], dict
            )


def test_part_one_in_its_reduced_form_passes_every_check(tmp_path):
    out = tmp_path / "demo.json"
    done = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--part",
            "1",
            "--quick",
            "--out",
            str(out),
            "--scratch",
            str(tmp_path / "s"),
        ],
        capture_output=True,
        text=True,
        timeout=600,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
    )
    record = json.loads(out.read_text())
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
    _shape(record, {"part1": PART1})
    assert record["part2"] is None and record["failures"] == []
    assert all(c["passed"] for c in record["part1"]["checks"])
    text = out.read_text()
    assert str(tmp_path) not in text and str(Path.home()) not in text
    steps = record["part1"]["checks"][-1]["facts"]["step_time"]["per_step"]
    assert "discover.harvest" in steps and "close.report" in steps


def test_the_committed_record_has_its_shape_and_no_home_path():
    text = EVIDENCE.read_text()
    record = json.loads(text)
    _shape(record, {"part1": PART1, "part2": PART2})
    assert record["part1"]["clock"] == "injected" and record["part1"]["quick"] is False
    assert record["part2"]["clock"] == "real"
    assert "/home/" not in text and "/Users/" not in text and "<home>" not in text
    assert not re.search(r"/tmp/claude-\d+/", text)
    measured = record["part1"]["checks"][-1]["facts"]
    assert measured["label"].startswith("measured on this host under a simulated gate")
    assert measured["cycles_measured"] >= 20


def test_the_committed_record_was_written_on_this_history_by_the_script_as_it_is():
    record = json.loads(EVIDENCE.read_text())
    commit = record["commit"]
    assert re.fullmatch(r"[0-9a-f]{40}", commit) and record["dirty"] is False
    assert _git("merge-base", "--is-ancestor", commit, "HEAD").returncode == 0, (
        f"{commit} is not in this history"
    )
    changed = _git("diff", "--name-only", commit, "HEAD", "--", "scripts/sleep_demo.py")
    assert changed.returncode == 0 and changed.stdout.strip() == "", (
        "scripts/sleep_demo.py changed since the record was written: run it again on the committed tree"
    )
