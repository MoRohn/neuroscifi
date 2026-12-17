"""Day 1, decision O-9 (owner, 2026-12-17), change 4: "sort the logs into folders by month, such as 2027-06": the
names code derives from the request's own pattern and the files' own dates or kinds count as named."""

import os

import pytest

from nervous_loopkit import Scripted, act_task, call, grant, individual, run
from neuroscifi.nervous import intent
from neuroscifi.nervous.policy import Policy
from neuroscifi.webcortex import state

TYPED = Policy(interface="typed")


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
    run(db, path, task_id, Scripted([{"goal": []}], turns), policy=TYPED)
    return state.task(db, task_id)


@pytest.mark.parametrize("text, kind, pattern", [
    ("Sort the logs into folders by month, such as 2027-06", "date", r"\d{4}-\d{2}"),
    ("Put the logs in a folder for each year, e.g. 2027", "date", r"\d{4}"),
    ("Sort the logs into folders by day", "date", r"\d{4}-\d{2}-\d{2}"),
    ("Put the files in inbox into folders by file type, such as pdf", "kind", None),
    ("Sort my files by type", "kind", None),
    ("Rename notes.txt to plans.txt", None, None),
])
def test_the_pattern_of_folders_is_read_from_the_request(text, kind, pattern):
    got = intent.folders_by(text)
    assert (got or {}).get("kind") == kind
    if pattern:
        assert got["pattern"] == pattern


def test_folders_by_month_are_made_from_the_files_own_dates(folder):
    db, path, ws = folder
    (ws / "logs").mkdir()
    for name in ("build-2027-06-01.log", "build-2027-06-20.log", "build-2027-07-03.log"):
        (ws / "logs" / name).write_text(name)
    go(db, path, "Sort the logs into folders by month, such as 2027-06",
       [[call("move_file", **{"from": "logs/build-2027-06-01.log", "to": "logs/2027-06/build-2027-06-01.log"})],
        [call("move_file", **{"from": "logs/build-2027-06-20.log", "to": "logs/2027-06/build-2027-06-20.log"})],
        [call("move_file", **{"from": "logs/build-2027-07-03.log", "to": "logs/2027-07/build-2027-07-03.log"})],
        [call("done", outcome="completed", say="ok")]])
    assert sorted(os.listdir(ws / "logs")) == ["2027-06", "2027-07"]
    assert (ws / "logs/2027-07/build-2027-07-03.log").read_text() == "build-2027-07-03.log"


@pytest.mark.parametrize("to", ["logs/2027-08/build-2027-07-03.log",     # not the file's own month
                                "logs/2027-7/build-2027-07-03.log",      # not the request's pattern
                                "logs/2027-07/other.log",                 # not the file's own name
                                "elsewhere/2027-07/build-2027-07-03.log",  # not where the file is
                                "logs/.git/build-2027-07-03.log"])
def test_a_folder_the_file_s_date_does_not_give_is_refused(folder, to):
    db, path, ws = folder
    (ws / "logs").mkdir()
    (ws / "logs" / "build-2027-07-03.log").write_text("x")
    go(db, path, "Sort the logs into folders by month, such as 2027-06",
       [[call("move_file", **{"from": "logs/build-2027-07-03.log", "to": to})],
        [call("done", outcome="completed", say="ok")]])
    assert (ws / "logs/build-2027-07-03.log").exists()


def test_a_file_s_own_date_may_be_its_modification_time(folder):
    db, path, ws = folder
    (ws / "logs").mkdir()
    (ws / "logs" / "a.log").write_text("x")
    when = 1814400000        # 2027-06-30 (UTC); a date in the middle of the month is used below
    os.utime(ws / "logs" / "a.log", (when - 86400 * 10, when - 86400 * 10))
    go(db, path, "Sort the logs into folders by month, such as 2027-06",
       [[call("move_file", **{"from": "logs/a.log", "to": "logs/2027-06/a.log"})],
        [call("done", outcome="completed", say="ok")]])
    assert (ws / "logs/2027-06/a.log").exists()


def test_folders_by_kind_are_the_files_own_endings(folder):
    db, path, ws = folder
    (ws / "inbox").mkdir()
    for name in ("a.pdf", "b.txt"):
        (ws / "inbox" / name).write_text(name)
    go(db, path, "Put the files in inbox into folders by file type, such as pdf",
       [[call("move_file", **{"from": "inbox/a.pdf", "to": "inbox/pdf/a.pdf"})],
        [call("move_file", **{"from": "inbox/b.txt", "to": "inbox/txt/b.txt"})],
        [call("move_file", **{"from": "inbox/pdf/a.pdf", "to": "inbox/txt/a.pdf"})],
        [call("done", outcome="completed", say="ok")]])
    assert (ws / "inbox/pdf/a.pdf").exists() and (ws / "inbox/txt/b.txt").exists()
