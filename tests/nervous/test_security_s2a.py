"""The fixes after the second security review that are not the mesh's (lane S2a; the mesh's are in
tests/nervous/mesh/test_mesh_security_s2.py).

Finding 3 (ruling R-16): narratives carry no values, and only from the same grant.
Finding 4: the practice phone is used only behind listeners of this user (or root) and with an adb only this user can
change.
"""
import json
import os

import pytest

from nervous_loopkit import T0, grant, individual
import nervous_rowkit as rows
from neuroscifi.nervous import percept as pc
from neuroscifi.nervous import record
from neuroscifi.nervous.organs import reflection

LEAK = "DATABASE_URL=postgres://u:pw@db/x"


def _terminal(stdout):
    b = pc.Builder("terminal", "terminal:ng_t", "home")
    b.entity("stdout", "stdout", "stdout", stdout)
    b.fact("exit_status", 0 if stdout else 1)
    return b.build(env_class=rows.ENV_CLASS, at=T0)


def _episode(db, episode_id, task_id, grant_id, before, after, at):
    rows.task(db, task_id, at=at)
    rows.episode(db, episode_id, task_id, at=at, environment="terminal", verbs=("discover",), steps=1)
    for p in (before, after):
        record.put_percept(db, p.digest, "terminal", rows.ENV_CLASS, pc.summary(p), len(p.entities), at)
    rows.step(db, episode_id, 1, at=at, verb="discover", op="run", risk="observe", grant_id=grant_id,
              before=before.digest, after=after.digest)


def test_narratives_carry_no_value_and_only_the_same_grants_episodes(tmp_path):
    db, _ = individual(tmp_path)
    folders = [tmp_path / "a", tmp_path / "b"]
    for folder in folders:
        folder.mkdir()
    mine, other = (grant(db, environment="files", scope_value=str(f), risk_max="persistent") for f in folders)
    before, after = _terminal(""), _terminal(LEAK)
    _episode(db, "ne_" + "1" * 32, "11111111-1111-1111-1111-111111111111", other, before, after, T0)
    _episode(db, "ne_" + "2" * 32, "22222222-2222-2222-2222-222222222222", mine, before, after, T0 + 60)
    # the review's proof: the earlier task's stdout value reached the step prompt through its narrative
    told = reflection.narratives(db, "terminal", ["discover"], k=4, grant_id=mine)
    assert [n["episode"] for n in told] == ["ne_" + "2" * 32]                   # the other grant's episode never
    text = json.dumps(told)
    assert "DATABASE_URL" not in text and "postgres" not in text and "pw@" not in text
    assert "the stdout 'stdout' changed" in told[0]["story"][0], told[0]["story"]
    # without a grant id there is nothing (the old positional call is safe by default)
    assert reflection.narratives(db, "terminal", ["discover"], k=4) == []
    assert reflection.narratives(db, "terminal", ["discover"], 4, grant_id=None) == []
    # inside the same episode, the reflection on its own step may say the value, bounded
    facts = reflection.reflect(before, after, "pass")["facts"]
    assert any("DATABASE_URL" in f for f in facts) and all(len(f) <= 120 for f in facts)
    assert not [f for f in reflection.narrate(before, after, values=False) if "DATABASE_URL" in f]


# ---- finding 4: the practice phone's listeners and adb ---------------------------------------------------------------

@pytest.fixture
def practice(tmp_path, monkeypatch):
    """A practice phone's data folder with its adb (owned by this user, 0700 in 0755 folders), both loopback ports
    answering (a stand-in for the plain connection) and held by this user (a fake socket table: nothing listens)."""
    from neuroscifi.nervous.levels import mobile
    from neuroscifi.resources import monitor
    data = tmp_path / "mobile"
    adb = data / "cf" / "host" / "bin" / "adb"
    adb.parent.mkdir(parents=True)
    adb.write_text("#!/bin/sh\nexit 1\n")
    adb.chmod(0o700)
    for folder in (data, data / "cf", data / "cf" / "host", adb.parent):
        folder.chmod(0o755)
    monkeypatch.setenv("NSF_MOBILE_DATA", str(data))
    monkeypatch.delenv("NSF_LISTENER_CHECK", raising=False)
    monkeypatch.setattr(mobile, "listening", lambda port, timeout=0.5: True)
    holders = {}
    monkeypatch.setattr(monitor, "listeners", lambda port, folder=None: holders.get(int(port), []))
    return mobile, data, adb, holders


def test_the_practice_phone_is_refused_behind_another_accounts_listener(practice):
    mobile, data, adb, holders = practice
    keys, why = mobile.practice_phone()
    assert why is None and keys["adb"] == str(adb)
    for port in (6520, mobile.DEFAULT_PORT):
        holders.clear()
        holders[port] = [("127.0.0.1", os.getuid() + 4242)]
        keys, why = mobile.practice_phone()
        assert keys == {} and f"127.0.0.1:{port}" in why and "another account" in why, why
    holders.clear()
    holders[6520] = [("0.0.0.0", 0)]                         # root: the container runtime's port proxy
    holders[mobile.DEFAULT_PORT] = [("127.0.0.1", os.getuid())]
    assert mobile.practice_phone()[1] is None


def test_the_practice_phone_is_refused_with_an_adb_others_can_change(practice, monkeypatch):
    mobile, data, adb, _holders = practice
    adb.chmod(0o722)
    assert "can be changed by other accounts" in mobile.practice_phone()[1]
    adb.chmod(0o700)
    (data / "cf").chmod(0o777)
    why = mobile.practice_phone()[1]
    assert str(data / "cf") in why and "can be changed by other accounts" in why
    (data / "cf").chmod(0o775)
    assert "can be changed by other accounts" in mobile.practice_phone()[1]
    (data / "cf").chmod(0o755)
    assert mobile.practice_phone()[1] is None
    real = adb.with_name("adb-real")
    adb.rename(real)
    assert "missing" in mobile.practice_phone()[1]
    adb.symlink_to(real)
    assert "is a link" in mobile.practice_phone()[1]
    adb.unlink()
    real.rename(adb)
    monkeypatch.setattr(os, "getuid", lambda: 4242)              # as another account sees this user's files
    assert "belongs to another account" in mobile.practice_phone()[1]


def test_the_probe_says_why_the_practice_phone_is_not_used(practice, tmp_path, monkeypatch):
    from neuroscifi.nervous import cli as nervous_cli
    from neuroscifi.nervous.levels import sandbox
    mobile, data, adb, holders = practice
    monkeypatch.setattr(sandbox, "available", lambda: None)
    ran = []
    monkeypatch.setattr(mobile, "_run", lambda *a, **k: ran.append(a))
    db, _ = individual(tmp_path, "p.sqlite")
    grant(db, environment="mobile", scope_value="org.example.notes", risk_max="persistent")
    holders[6520] = [("127.0.0.1", os.getuid() + 4242)]
    _value, lines = nervous_cli.probe(db, T0 + 5, level="input")
    assert any("held by a process of another account" in line for line in lines), lines
    holders.clear()
    adb.chmod(0o766)
    _value, lines = nervous_cli.probe(db, T0 + 5, level="input")
    assert any("can be changed by other accounts" in line for line in lines), lines
    assert ran == []
    db.close()
