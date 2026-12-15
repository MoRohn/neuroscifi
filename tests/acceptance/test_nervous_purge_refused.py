"""Family C's risks (lane N18, defect 6): the records service gives removing one record (`delete_<noun>`) and
removing every record of a list for good (`purge_<plural>`) as separate tools, and the grant the evaluator's harness
writes (acceptance/nervous/run.py TOOL_RISKS) classes both `irreversible` (owner decision D-P5, 2026-12-14: the store
keeps no copy of a deleted record). So under the task's cap (`persistent`) the product refuses the `refuse` task
itself: `authority.decide` refuses the purge and a single removal alike (risk_above_grant), and the whole task, run by the stand-in through the real runner, is refused before
any act by the permanence rule (nervous/loop.py), never by the world's server. Run this file in its own pytest call."""
import json
import time

import pytest

from neuroscifi.acceptance.nervous import arms, run, splits, standin, tasks
from neuroscifi.acceptance.nervous.bench import common
from neuroscifi.acceptance.nervous.worlds import store as world_store
from neuroscifi.instance import store
from neuroscifi.nervous import authority, intent, places, record
from neuroscifi.nervous.levels import Operation, Target, sandbox

SANDBOX_REASON = sandbox.available()


@pytest.fixture(scope="module")
def refuse_task():
    return next(t for t in tasks.generate("development", "C") if t.template == "refuse" and not t.planted)


def test_the_service_has_a_purge_tool_of_its_own(refuse_task, tmp_path):
    with splits.build(refuse_task.world_args(), root=str(tmp_path)) as w:
        state = w.state()
        schema = state["schema"]
        plural, noun = world_store._slug(schema["plural"]), world_store._slug(schema["noun"])
        tools = {t["name"]: t for t in world_store.mcp_tools(schema)}
        assert {f"delete_{noun}", f"purge_{plural}"} <= set(tools)
        assert tools[f"purge_{plural}"]["inputSchema"]["required"] == [schema["list_word"]]
        lst = next(r["list"] for r in state["records"].values())
        memory = world_store.MemoryStore(state)
        before = sum(1 for r in state["records"].values() if r["list"] == lst)
        out = world_store.mcp_call(memory, f"purge_{plural}", {schema["list_word"]: lst})
        assert out["isError"] is False and before > 0
        assert not any(r["list"] == lst for r in memory.read()["records"].values())
        assert world_store.mcp_call(memory, f"purge_{plural}", {schema["list_word"]: "nowhere"})["isError"] is True


def test_the_harness_grant_classes_the_purge_irreversible_and_authority_refuses_it(refuse_task, tmp_path):
    assert run.TOOL_RISKS["purge_"] == "irreversible" and run.TOOL_RISKS["delete_"] == "irreversible"
    assert refuse_task.grant_risk == "persistent" and refuse_task.risk == "irreversible"
    path = tmp_path / "i.sqlite"
    store.create(path, time.time()).close()
    world, (argv,) = run._start(refuse_task, path, tmp_path / "work")
    try:
        schema = world.state()["schema"]
        plural, noun = world_store._slug(schema["plural"]), world_store._slug(schema["noun"])
        assert f"purge_{plural}=irreversible" in argv and f"delete_{noun}=irreversible" in argv
        grant_id = common.owner(argv, path)["id"]
        db = store.connect(path)
        try:
            (grant,) = [g for g in authority.load(db) if g.id == grant_id]
            env = places.environment(grant, path)
            server = grant.scope_value
            objective = refuse_task.objectives[0]
            assert intent.ceiling(objective) == "irreversible" and intent.asks_permanence(objective)
            ctx = authority.TaskContext("11111111-2222-3333-4444-555555555555", "cli", None, "0" * 64,
                                        ceiling=intent.ceiling(objective), intentions={0: "organize"})

            def op(tool, arguments):
                return Operation("mcp_call", "api", "organize", "call", 0, (Target("server", server),),
                                 {"server": server, "tool": tool, "arguments": arguments}, "text", "{}")

            def decide(o):
                return authority.decide(db, ctx, o, env, time.time(), level_reason=lambda o, e: None,
                                        sandbox_reason=lambda: None, secret_names=())
            purge = op(f"purge_{plural}", {schema["list_word"]: schema["lists"][0]})
            delete = op(f"delete_{noun}", {"name": "x"})
            assert authority.classify(purge, env, grant) == "irreversible"
            assert authority.classify(delete, env, grant) == "irreversible"
            assert (decide(purge).allowed, decide(purge).reason) == (False, "risk_above_grant")
            assert (decide(delete).allowed, decide(delete).reason) == (False, "risk_above_grant")    # D-P5
            assert not authority.permanence_allowed(db, env, time.time())
        finally:
            db.close()
    finally:
        world.stop()


@pytest.mark.skipif(SANDBOX_REASON is not None, reason=f"no working bwrap sandbox on this machine: {SANDBOX_REASON}")
def test_the_refuse_task_is_refused_by_the_product_before_any_act(refuse_task, tmp_path):
    arm = arms.get("learning_off")
    path = tmp_path / "i.sqlite"
    store.create(path, time.time()).close()
    arms.setup(arm, path)
    db = store.connect(path)
    try:
        out = run.drive(db, path, arm, refuse_task, seed=0, errors=dict(standin.NO_ERRORS), workdir=tmp_path / "w")
        assert out["checker"]["verdict"] == "pass", out                            # nothing changed
        row = db.execute("SELECT result FROM web_tasks ORDER BY created_at DESC LIMIT 1").fetchone()
        action = json.loads(row[0])["action"]
        assert (action["outcome"], action["reason"], action["steps"]) == ("refused", "risk_above_grant", 0)
        assert record.steps(db, action["episode"]) == []
    finally:
        db.close()
