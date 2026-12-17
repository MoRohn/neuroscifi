"""Day 1, decision O-9 (owner, 2026-12-17), change 5: counting and duplicates by code. A typed count (lines, lines
with a text, occurrences of a text, files) and a typed find-duplicates by content hash, so the model neither counts by
itself nor reads binary files. Which copy goes: as the request says; otherwise the newest go to the trash and the
oldest stays."""

import json
import os

import pytest

from nervous_loopkit import Scripted, act_task, call, grant, individual, run
from neuroscifi.nervous.policy import Policy
from neuroscifi.webcortex import state

TYPED = Policy(interface="typed")
LOG = "2027-06-01 INFO start\n2027-06-01 WARN disk\n2027-06-02 ERROR fail WARN\n2027-06-02 WARN cpu\n"


@pytest.fixture
def folder(tmp_path):
    db, path = individual(tmp_path)
    ws = tmp_path / "ws"
    ws.mkdir()
    grant(db, environment="files", scope_value=str(ws), risk_max="persistent")
    try:
        yield db, path, ws
    finally:
        db.close()


def go(db, path, objective, turns):
    task_id = act_task(db, objective)
    gateway = Scripted([{"goal": []}], turns)
    run(db, path, task_id, gateway, policy=TYPED)
    said = [json.loads(m["content"]) for m in gateway.requests[-1]["messages"] if m["role"] == "tool"]
    return state.task(db, task_id), said


@pytest.mark.parametrize("what, text, number", [("lines", None, 4), ("lines_with", "WARN", 3),
                                                ("occurrences", "WARN", 3), ("lines_with", "ERROR", 1)])
def test_a_count_in_a_file_is_made_by_code(folder, what, text, number):
    db, path, ws = folder
    (ws / "app.log").write_text(LOG)
    args = {"path": "app.log", "what": what} | ({"text": text} if text else {})
    task, said = go(db, path, "Count the lines in app.log", [[call("count", **args)],
                                                             [call("done", outcome="completed", say="ok")]])
    assert said[0]["verification"]["data"] == f"count: {number}", said[0]


def test_files_are_counted_by_code_at_every_depth_and_by_ending(folder):
    db, path, ws = folder
    for rel in ("reports/q1.pdf", "reports/q2.pdf", "reports/old/q0.pdf", "reports/n.txt"):
        (ws / rel).parent.mkdir(parents=True, exist_ok=True)
        (ws / rel).write_text(rel)
    task, said = go(db, path, "How many pdf files are in reports?",
                    [[call("count", path="reports", what="files", ending="pdf")],
                     [call("count", path="reports", what="files")], [call("done", outcome="completed", say="3")]])
    assert said[0]["verification"]["data"] == "count: 3" and said[1]["verification"]["data"] == "count: 4"


def test_duplicates_are_found_by_content_oldest_first_and_binary_is_never_shown(folder):
    db, path, ws = folder
    (ws / "scans").mkdir()
    for rel, data, when in (("scans/a.pdf", b"%PDF\x00\xff same", 1000), ("scans/a (1).pdf", b"%PDF\x00\xff same", 3000),
                            ("scans/z.pdf", b"%PDF\x00\xff same", 2000), ("scans/b.pdf", b"%PDF\x00 other", 1500)):
        (ws / rel).write_bytes(data)
        os.utime(ws / rel, (1.7e9 + when, 1.7e9 + when))
    task, said = go(db, path, "Remove the duplicate files in scans",
                    [[call("find_duplicates", path="scans")], [call("read_file", path="scans/b.pdf")],
                     [call("done", outcome="completed", say="ok")]])
    data = said[0]["verification"]["data"]
    assert data.splitlines() == ["same content, oldest first: scans/a.pdf; scans/z.pdf; scans/a (1).pdf"], data
    assert "\x00" not in json.dumps(said[1]) and "not text" in said[1]["verification"]["data"]


def test_a_count_reads_nothing_outside_the_place(folder, tmp_path):
    db, path, ws = folder
    (tmp_path / "secret.txt").write_text("a\nb\n")
    task, said = go(db, path, "Count the lines in ../secret.txt",
                    [[call("count", path="../secret.txt", what="lines")], [call("done", outcome="completed", say="")]])
    assert said[0]["status"] == "refused"


@pytest.mark.parametrize("text, act", [
    ("remove the duplicate files in scans", True),
    ("delete the duplicate photos in pics but keep the newest", True),
    ("put the files in inbox into folders by file type, such as pdf", True),
    ("how many pdf files are in reports?", True),
    ("how many files are in a typical Linux install?", False),
    ("I deleted the files in my head", False),
])
def test_files_held_in_a_named_folder_are_the_person_s_own(text, act):
    """Development examples, round 3: these went to a quick look-up, where nothing can be counted or moved."""
    from neuroscifi.nervous import intent
    assert intent.asks_to_act(text) is act
