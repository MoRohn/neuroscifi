"""nervous/experience.py: episodes, their steps and percept summaries, and the worked examples (NERVOUS SPEC 11.1,
AMENDMENTS A5)."""
import json

import pytest

from nervous_loopkit import Clock, Scripted, act, act_task, call, grant, individual, run
from neuroscifi.nervous import experience, record
from neuroscifi.webcortex import state


@pytest.fixture
def world(tmp_path):
    db, path = individual(tmp_path)
    ws = tmp_path / "ws"
    ws.mkdir()
    grant(db, environment="files", scope_value=str(ws), risk_max="persistent")
    try:
        yield db, path, ws
    finally:
        db.close()


def create(db, path, ws, name, text, *, clock, goal=True):
    plan = {"intentions": [{"verb": "create", "object": name, "expect": [],
                            "parameters": {"path": name, "text": text}}],
            "goal": [{"p": "file_contains", "path": name, "text": text if goal else "never there"}]}
    task_id = act_task(db, f"Create {name} with the text {text}")
    gateway = Scripted(plan, [[act(0, "write", None, {"param": "text"})], [call("finish", summary="ok")]])
    run(db, path, task_id, gateway, clock=clock)
    return state.task(db, task_id)["result"]["action"]["episode"], gateway


def test_examples_newest_verified_same_class(world):
    db, path, ws = world
    clock = Clock()
    first, _ = create(db, path, ws, "one.txt", "alpha", clock=clock)
    clock.advance(60)
    failed, _ = create(db, path, ws, "two.txt", "beta", clock=clock, goal=False)
    clock.advance(60)
    newest, _ = create(db, path, ws, "three.txt", "gamma", clock=clock)
    ep = record.episode(db, newest)
    assert record.episode(db, failed)["outcome"] == "failed"
    assert record.episode(db, first)["intent_class"] == ep["intent_class"]
    found = experience.examples(db, ep["intent_class"], ep["env_class"], k=2)
    assert [e["steps"][0]["name"] for e in found] == ["three.txt", "one.txt"]          # newest first, no failed one
    assert experience.examples(db, ep["intent_class"], ep["env_class"], k=1)[0]["steps"][0]["name"] == "three.txt"
    assert experience.examples(db, "f" * 16, ep["env_class"]) == []                       # another intent class
    other_class = experience.examples(db, ep["intent_class"], "0" * 16, k=2)              # then any class
    assert len(other_class) == 2


def test_examples_carry_no_values(world):
    db, path, ws = world
    clock = Clock()
    create(db, path, ws, "note.txt", "the boat leaves at nine", clock=clock)
    clock.advance(60)
    episode, gateway = create(db, path, ws, "later.txt", "orchard twelve", clock=clock)
    ep = record.episode(db, episode)
    found = experience.examples(db, ep["intent_class"], ep["env_class"])
    assert found and set(found[0]) == {"verbs", "steps"}
    assert all(set(s) == {"how", "role", "name", "verdict"} for e in found for s in e["steps"])
    assert "boat leaves" not in json.dumps(found) and "orchard" not in json.dumps(found)
    plan_prompt = json.dumps(gateway.requests[0]["messages"])
    step_prompt = json.loads(gateway.requests[1]["messages"][1]["content"])
    assert "examples" not in plan_prompt                                    # A5: the plan from the objective alone
    assert step_prompt["untrusted"] is True and step_prompt["data"]["examples"][0]["steps"][0]["name"] == "note.txt"
    assert "boat leaves" not in json.dumps(step_prompt)


def test_episode_rows_and_percept_summaries(world):
    db, path, ws = world
    episode, _ = create(db, path, ws, "x.txt", "kept out", clock=Clock())
    ep = record.episode(db, episode)
    assert ep["verbs"] == ["create"] and ep["steps"] == 1 and ep["outcome"] == "verified"
    refs = db.execute("SELECT kind, ref FROM nervous_refs WHERE owner_kind='episode' AND owner_id=?",
                      (episode,)).fetchall()
    assert {k for k, _ in refs} >= {"task", "percept"}
    digests = {ep["initial_digest"], ep["final_digest"]} | {s["before_digest"] for s in record.steps(db, episode)}
    for digest in digests:
        summary = record.percept_summary(db, digest)
        assert summary is not None and "signature" in summary
    assert "kept out" not in json.dumps([record.percept_summary(db, d) for d in digests])
