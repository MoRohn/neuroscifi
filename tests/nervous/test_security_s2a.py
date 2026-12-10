"""The fixes after the second security review that are not the mesh's (lane S2a; the mesh's are in
tests/nervous/mesh/test_mesh_security_s2.py).

Finding 3 (ruling R-16): narratives carry no values, and only from the same grant."""
import json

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
