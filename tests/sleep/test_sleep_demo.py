"""The recorded demonstration of a sleep cycle (package S1-D, scripts/sleep_demo.py): Part 1 runs here in its reduced
form and every check passes; the committed record (docs/quality/evidence/sleep_demo.json) has its shape, says what was
simulated and what was real, holds no home path, and was written on a commit of this history by the script as it is
now (the script unchanged since that commit; the record commit itself comes after it)."""

import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

import pytest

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
    # every check passed, each on every condition it was judged on (each recorded, each held)
    checks = record["part1"]["checks"]
    assert {c["name"]: c["passed"] for c in checks} == dict.fromkeys(PART1, True)
    for check in checks:
        conditions = check["conditions"]
        assert conditions and all(conditions.values()), (check["name"], conditions)
    measured = checks[-1]["facts"]["one_cycle_adds"]
    assert measured["by_table"]["sleep_cycles"]["rows"] == 1
    assert measured["cycle"]["research_tasks"] > 0
    kills = checks[PART1.index("kill_and_restart")]["facts"]
    assert [kills[w]["child_stopped_after"] for w in ("boundary", "middle")] == [
        "discover.submit.1 done",
        "discover.submit.2 effect, before its done row",
    ]
    text = out.read_text()
    assert str(tmp_path) not in text and str(Path.home()) not in text
    steps = record["part1"]["checks"][-1]["facts"]["step_time"]["per_step"]
    assert "discover.harvest" in steps and "close.report" in steps


def test_the_committed_record_has_its_shape_and_no_home_path():
    text = EVIDENCE.read_text()
    record = json.loads(text)
    _shape(record, {"part1": PART1, "part2": PART2})
    assert record["failures"] == [] and record["not_as_specified"] == []
    for part, names in (("part1", PART1), ("part2", PART2)):
        assert {
            c["name"]: c["passed"] for c in record[part]["checks"]
        } == dict.fromkeys(names, True)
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


# ---- every way out stops what the demonstration started (security N6, code 2) ----------------------------------------


def _demo():
    spec = importlib.util.spec_from_file_location("sleep_demo", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _group_alive(pgid) -> bool:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    return True


def _running(pid) -> bool:
    """The process `pid` exists and has not exited (a zombie has)."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


# nsf start's stand-in: a process group whose leader ignores Ctrl-C (so SIGKILL is needed) and has a child of its own
GROUP = (
    "import signal, subprocess, sys, time\n"
    "signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
    "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)'])\n"
    "print('up', flush=True)\n"
    "time.sleep(600)\n"
)


@pytest.mark.parametrize("error", [RuntimeError, KeyboardInterrupt])
def test_part_2_stops_the_process_group_and_removes_its_root_on_an_error_or_ctrl_c(
    tmp_path, monkeypatch, error
):
    demo = _demo()
    monkeypatch.setattr(demo, "STOP_WAIT", (1.0, 10.0))
    started = []

    def inside(rec, root, held):
        held["log"] = (root / "start.log").open("w")
        held["proc"] = subprocess.Popen(
            [sys.executable, "-c", GROUP],
            stdout=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        started.append(held["proc"])
        held["proc"].stdout.readline()
        raise error("a failure inside Part 2")

    monkeypatch.setattr(demo, "_part2", inside)
    try:
        with pytest.raises(error, match="a failure inside Part 2"):
            demo.part2(demo.Record(), tmp_path)
        assert not _group_alive(started[0].pid)
        assert list(tmp_path.iterdir()) == []
    finally:
        for proc in started:
            if _group_alive(proc.pid):
                os.killpg(proc.pid, signal.SIGKILL)
            proc.stdout.close()
            proc.wait()


def test_the_owners_writer_stops_when_the_night_loop_raises(tmp_path, monkeypatch):
    """Check 9's writer child is stopped (its stop file, then waited for) when the night loop raises; the cycle's
    own work is stubbed (no product module is changed in this process)."""
    from neuroscifi.instance import store

    demo = _demo()
    monkeypatch.setattr(
        demo,
        "individual",
        lambda path, **kw: store.create(str(path), demo.ON_AT - demo.DAY),
    )
    monkeypatch.setattr(demo, "simulate", lambda kids: [])
    monkeypatch.setattr(demo, "run_until_closed", lambda *a, **kw: [])
    monkeypatch.setattr(
        demo,
        "cycles",
        lambda db: [
            {"state": "completed", "close_reason": None, "spent": {"tasks": 0}}
        ],
    )
    monkeypatch.setattr(demo, "writer", lambda *a, **kw: [])

    def tick(db, now):
        raise RuntimeError("the night loop failed")

    monkeypatch.setattr(demo, "tick", tick)
    stop = tmp_path / "c9.stop"
    try:
        with pytest.raises(RuntimeError, match="the night loop failed"):
            demo.check_measurements(demo.Record(), tmp_path, True)
        # the stop file was written and the writer ended: it wrote what it measured
        assert stop.exists() and (tmp_path / "c9b.json").exists()
    finally:
        stop.write_text("stop")


# a parent that starts the writer, waits until it writes, and goes away without the stop file
PARENT = (
    "import json, os, subprocess, sys, time\n"
    "p = subprocess.Popen(json.loads(sys.argv[1]), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
    "end = time.monotonic() + 100\n"
    "while not os.path.exists(sys.argv[2]) and time.monotonic() < end:\n"
    "    time.sleep(0.02)\n"
    "print(p.pid, flush=True)\n"
    "os._exit(0)\n"
)


def test_the_writer_child_stops_when_the_demonstration_is_gone(tmp_path):
    from neuroscifi.instance import store

    demo = _demo()
    path = tmp_path / "w.sqlite"
    store.create(str(path), demo.ON_AT - demo.DAY).close()
    out, stop = tmp_path / "w.json", tmp_path / "w.stop"
    cmd = demo.child(
        ["writer", "--db", str(path), "--stop", str(stop), "--out", str(out)]
    )
    parent = subprocess.run(
        [sys.executable, "-c", PARENT, json.dumps(cmd), str(out) + ".ready"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    pid = int(parent.stdout.split()[-1])
    try:
        deadline = time.monotonic() + 15
        while _running(pid) and time.monotonic() < deadline:
            time.sleep(0.1)
        assert not _running(pid), "the writer kept writing after its parent was gone"
    finally:
        stop.write_text("stop")
