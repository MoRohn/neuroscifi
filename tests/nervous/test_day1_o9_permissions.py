"""Day 1, decision O-9 (owner, 2026-12-17), change 2: make a file the request names executable or not, or read-only or
writable for the owner. Never setuid, setgid, sticky or world-writable; the old mode is kept for undo and the new one
is read back by code."""

import json
import os
import stat

import pytest

from nervous_loopkit import Scripted, act_task, call, grant, individual, run
from neuroscifi.nervous.levels import cli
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
    gateway = Scripted([{"goal": []}], turns)
    run(db, path, task_id, gateway, policy=TYPED)
    return state.task(db, task_id), gateway


def mode(p):
    return stat.S_IMODE(os.lstat(p).st_mode)


@pytest.mark.parametrize("objective, change, before, after", [
    ("Make deploy.sh executable", "executable", 0o644, 0o755),
    ("Make deploy.sh executable", "executable", 0o600, 0o700),
    ("Make deploy.sh not executable any more", "not_executable", 0o755, 0o644),
    ("Make deploy.sh read-only", "read_only", 0o664, 0o444),
    ("Make deploy.sh writable again", "writable", 0o444, 0o644),
    ("Make deploy.sh writable again", "writable", 0o4775, 0o775),      # a setuid bit already there goes, never added
])
def test_a_named_file_s_permissions_change_as_asked_and_the_old_mode_is_kept_for_undo(folder, objective, change,
                                                                                      before, after):
    db, path, ws = folder
    (ws / "deploy.sh").write_text("echo ok\n")
    os.chmod(ws / "deploy.sh", before)
    task, gateway = go(db, path, objective, [[call("set_permissions", path="deploy.sh", change=change)],
                                             [call("done", outcome="completed", say="ok")]])
    assert mode(ws / "deploy.sh") == after
    assert (ws / "deploy.sh").read_text() == "echo ok\n"
    result = json.dumps(task["result"])
    assert f"{before & 0o777:o}" in result or f"{before:o}" in result, task["result"]["limitations"]   # undo said
    assert task["result"]["action"]["outcome"] in ("verified", "unverified")


def test_a_file_the_request_does_not_name_keeps_its_permissions(folder):
    db, path, ws = folder
    for n in ("deploy.sh", "other.sh"):
        (ws / n).write_text("x")
        os.chmod(ws / n, 0o644)
    task, gateway = go(db, path, "Make deploy.sh executable",
                       [[call("set_permissions", path="other.sh", change="executable")],
                        [call("done", outcome="completed", say="ok")]])
    assert mode(ws / "other.sh") == 0o644


def test_the_change_never_makes_anything_world_writable_or_special(tmp_path):
    for before in (0o000, 0o644, 0o777, 0o4755, 0o2755, 0o1777, 0o666):
        for change in cli.MODE_CHANGES:
            new = cli.new_mode(before, change)
            assert not new & 0o7000 and not (new & 0o002 and not before & 0o002), (oct(before), change, oct(new))
    with pytest.raises(KeyError):
        cli.new_mode(0o644, "world_writable")


def test_a_link_or_a_folder_is_never_changed(folder):
    db, path, ws = folder
    target = ws / "real.sh"
    target.write_text("x")
    os.chmod(target, 0o644)
    (ws / "link.sh").symlink_to(target)
    go(db, path, "Make link.sh executable", [[call("set_permissions", path="link.sh", change="executable")],
                                             [call("done", outcome="completed", say="ok")]])
    assert mode(target) == 0o644


def test_a_permission_change_is_said_as_one(folder):
    db, path, ws = folder
    (ws / "deploy.sh").write_text("x")
    os.chmod(ws / "deploy.sh", 0o644)
    task, _ = go(db, path, "Make deploy.sh executable", [[call("set_permissions", path="deploy.sh", change="executable")],
                                                         [call("done", outcome="completed", say="ok")]])
    assert "made deploy.sh executable" in json.dumps(task["result"]) and "wrote" not in json.dumps(task["result"])
