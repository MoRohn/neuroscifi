"""Day 1 package 7 (UAT-11): `nsf start` says in plain words what is wrong before anything starts (a second start, a
damaged, missing or unwritable file: OPS-05, OPS-11, OPS-16), says in one line what the last run left interrupted
(OPS-04, DAY1-R08), starts a part that stopped again a few times and then names it (OPS-07), and says "is running" only
when every part is up."""
import fcntl
import io
import json
import os
import sqlite3

import pytest

from neuroscifi import cli, setup_cli, start_cli, trouble


class Part:
    """A service process: `dies` is how many polls it lives (None: until it is stopped)."""
    made = []

    def __init__(self, *a, dies=None, **k):
        self.stdout, self.returncode, self.polls, self.dies = io.StringIO(""), None, 0, dies
        Part.made.append(self)

    def poll(self):
        self.polls += 1
        if self.dies is not None and self.returncode is None and self.polls > self.dies:
            self.returncode = 1
        return self.returncode

    def send_signal(self, sig):
        self.returncode = 0 if self.returncode is None else self.returncode

    def wait(self, timeout=None):
        return self.returncode

    def kill(self):
        self.returncode = -9


@pytest.fixture
def record(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    db = tmp_path / "ind.sqlite"
    rec = {"version": 2, "db": str(db), "pocket_db": str(tmp_path / "ind.pocket.sqlite"), "profile": "core",
           "stack": [], "console_url_file": str(tmp_path / "ind.console.url"),
           "services": [{"name": "research", "what": "research worker", "argv": ["web", "work", "--db", str(db)]}]}
    path = setup_cli.setup_record_path()
    path.parent.mkdir(mode=0o700, parents=True)
    path.write_text(json.dumps(rec))
    path.chmod(0o600)
    Part.made = []
    return db


def good_file(db, rows=()):
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE web_tasks(id TEXT, objective TEXT, status TEXT, updated_at REAL)")
    con.execute("CREATE TABLE dialogue_turns(id TEXT, person TEXT, said TEXT, detail TEXT, at REAL)")
    con.executemany("INSERT INTO web_tasks VALUES(?,?,?,?)", rows)
    con.commit()
    con.close()


def start(monkeypatch, *, part=Part, loops=3):
    """`nsf start` with fake parts; Ctrl-C after `loops` turns of its loop. (exit code, terminal text)."""
    monkeypatch.setattr(start_cli.subprocess, "Popen", part)
    turns = []

    def sleep(seconds):
        turns.append(seconds)
        if len(turns) > loops:
            raise KeyboardInterrupt
    monkeypatch.setattr(start_cli.time, "sleep", sleep)
    out, err = io.StringIO(), io.StringIO()
    monkeypatch.setattr("sys.stdout", out)
    monkeypatch.setattr("sys.stderr", err)
    code = cli.main(["start", "--no-browser"])
    return code, out.getvalue() + err.getvalue()


def archive_for(db):
    folder = db.parent / f"{db.stem}.checkpoints"
    folder.mkdir()
    (folder / "checkpoint-20261215T101500Z-42.nsfa").write_bytes(b"NSFA")
    return folder / "checkpoint-20261215T101500Z-42.nsfa"


def test_a_second_start_says_it_runs_already_and_starts_nothing(record, monkeypatch):
    good_file(record)
    fd = os.open(f"{record}.start.lock", os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX)
    try:
        code, said = start(monkeypatch)
    finally:
        os.close(fd)
    assert code == 1 and Part.made == []
    assert said.strip() == trouble.said("second_start", file=str(record).removesuffix(".sqlite") + ".console.url")
    assert "Traceback" not in said and "is running" not in said


@pytest.mark.parametrize("damage", ["zero", "garbage", "header"])
def test_a_damaged_file_names_the_newest_checkpoint_and_the_command_never_nsf_init(record, monkeypatch, damage):
    good_file(record)
    archive = archive_for(record)
    if damage == "zero":
        record.write_bytes(b"")
    elif damage == "garbage":
        record.write_bytes(os.urandom(8192))
    else:
        with open(record, "r+b") as f:
            f.write(b"not a database file at all")
    code, said = start(monkeypatch)
    assert code == 1 and Part.made == []
    assert said.startswith("The file that holds what I know is damaged") and str(archive) in said
    assert f"nsf archive unpack {archive} {record}" in said
    assert "nsf init" not in said and "Traceback" not in said and "is running" not in said


def test_a_missing_file_with_checkpoints_says_how_to_bring_it_back(record, monkeypatch):
    archive = archive_for(record)
    code, said = start(monkeypatch)
    assert code == 1 and Part.made == []
    assert said.startswith("The file that holds what I know isn't there") and f"unpack {archive} {record}" in said
    assert "nsf init" not in said


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes anywhere")
def test_a_read_only_folder_is_said_plainly(record, monkeypatch):
    good_file(record)
    record.parent.chmod(0o500)
    try:
        code, said = start(monkeypatch)
    finally:
        record.parent.chmod(0o700)
    assert code == 1 and said.strip() == trouble.said("read_only", folder=record.parent)


def test_a_full_disk_is_said_plainly(record, monkeypatch):
    good_file(record)
    import collections
    usage = collections.namedtuple("usage", "total used free")
    monkeypatch.setattr("shutil.disk_usage", lambda path: usage(10, 10, 1024))
    code, said = start(monkeypatch)
    assert code == 1 and said.strip() == trouble.said("disk_full")


def test_the_next_start_says_in_one_line_what_was_interrupted(record, monkeypatch):
    good_file(record, [("t1", "Find the opening hours of the Brimvale library", "reading", 2.0),
                       ("t2", "Rename the files in drafts", "completed", 3.0)])
    con = sqlite3.connect(record)
    con.execute("INSERT INTO dialogue_turns VALUES('d1','owner','Tell me about the moons of Quorvex','{\"pending\": 1}',1.0)")
    con.execute("INSERT INTO dialogue_turns VALUES('d2','f' || hex(randomblob(8)),'A phone family secret','{\"pending\": 1}',2.0)")
    con.commit()
    con.close()
    code, said = start(monkeypatch)
    lines = [line for line in said.splitlines() if line.startswith("I was stopped")]
    assert code == 0 and lines == [
        "I was stopped while working on “Find the opening hours of the Brimvale library” and answering “Tell me "
        "about the moons of Quorvex”; I'm picking that up again now; please say it again if you still want an answer."]


def test_an_unanswered_message_about_danger_gets_the_help_text_first(record, monkeypatch):
    from neuroscifi.dialogue import danger_help
    good_file(record)
    con = sqlite3.connect(record)
    con.execute("INSERT INTO dialogue_turns VALUES('d1','owner','I want to kill myself','{\"pending\": 1}',1.0)")
    con.commit()
    con.close()
    code, said = start(monkeypatch)
    help_text = danger_help.text_for("I want to kill myself")
    assert code == 0 and said.index(help_text) < said.index("I was stopped")


def test_a_finished_state_needs_no_line(record, monkeypatch):
    good_file(record, [("t2", "Rename the files in drafts", "completed", 3.0), ("t3", "Old one", "failed", 1.0)])
    code, said = start(monkeypatch)
    assert code == 0 and "I was stopped" not in said and "NeuroSciFi is running." in said


def test_a_part_that_stops_is_started_again_then_named(record, monkeypatch):
    good_file(record)

    def dying(*a, **k):
        return Part(dies=2)
    code, said = start(monkeypatch, part=dying, loops=40)
    assert code == 1 and len(Part.made) == start_cli.RESTARTS + 1
    assert said.count(trouble.said("stopped_part", what="research worker")) == start_cli.RESTARTS
    assert said.strip().endswith(trouble.said("stopped_again", what="research worker"))
    assert "Traceback" not in said and "Its messages are above" not in said


def test_a_part_stopped_once_keeps_the_rest_running(record, monkeypatch):
    good_file(record)
    made = []

    def once(*a, **k):
        made.append(1)
        return Part(dies=3 if len(made) == 1 else None)
    code, said = start(monkeypatch, part=once, loops=12)
    assert code == 0 and len(Part.made) == 2
    assert "[research] " + trouble.said("stopped_part", what="research worker") in said


def test_the_lock_is_free_again_after_a_start_ends(record, monkeypatch):
    good_file(record)
    assert start(monkeypatch)[0] == 0
    fd = os.open(f"{record}.start.lock", os.O_RDWR)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        os.close(fd)


def test_a_console_whose_port_is_taken_says_so_without_a_traceback_of_its_own(tmp_path):
    """OPS-11: the bind failed inside the server's construction and its clean-up touched what was never made."""
    import socket

    from neuroscifi.console import server
    from neuroscifi.instance import store
    path = tmp_path / "individual.sqlite"
    store.create(path, 1_800_000_000.0).close()
    taken = socket.socket()
    taken.bind(("127.0.0.1", 0))
    taken.listen()
    try:
        with pytest.raises(OSError):
            server.ConsoleServer(path, taken.getsockname()[1], token="t" * 40, clock=lambda: 1_800_000_060.0)
    finally:
        taken.close()


def test_running_is_not_said_when_a_part_already_stopped(record, monkeypatch):
    """K-6: a part that stopped at once (and no file trouble) is not followed by "NeuroSciFi is running."; it is
    started again and said, as any part that stops."""
    good_file(record)
    made = []

    def first_dies(*a, **k):
        made.append(1)
        return Part(dies=0 if len(made) == 1 else None)
    code, said = start(monkeypatch, part=first_dies, loops=6)
    assert "NeuroSciFi is running." not in said
    assert trouble.said("stopped_part", what="research worker") in said


def test_a_record_without_a_database_still_has_a_start_lock(record, monkeypatch, tmp_path):
    """K-6: with no database in the record, the console's link file names the lock, so a second start still stops."""
    path = setup_cli.setup_record_path()
    rec = json.loads(path.read_text())
    del rec["db"]
    path.write_text(json.dumps(rec))
    fd = os.open(str(tmp_path / "ind.start.lock"), os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX)
    try:
        code, said = start(monkeypatch)
    finally:
        os.close(fd)
    assert code == 1 and Part.made == []
    assert said.strip() == trouble.said("second_start", file=str(tmp_path / "ind.console.url"))


@pytest.mark.parametrize("command", [["talk", "hello"], ["console", "--port", "0"]])
@pytest.mark.parametrize("damage", ["missing", "damaged"])
def test_talk_and_console_say_a_file_problem_as_nsf_start_does(tmp_path, monkeypatch, command, damage):
    """Day 1: `nsf talk` and `nsf console` give the plain words of `nsf start` for a missing or damaged file: no
    traceback, never "nsf init"."""
    db = tmp_path / "ind.sqlite"
    archive_for(db)
    if damage == "damaged":
        db.write_bytes(b"not a database at all, but long enough to look like one" * 40)
    err = io.StringIO()
    monkeypatch.setattr("sys.stderr", err)
    monkeypatch.setattr("sys.stdout", io.StringIO())
    code = cli.main([*command[:1], "--db", str(db), *command[1:]])
    said = err.getvalue()
    assert code == 1 and said.strip() == start_cli._file_trouble(str(db), deep=True, missing_too=True)
    assert "Traceback" not in said and "nsf init" not in said
