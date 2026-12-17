"""Lane N20, ruling R-18, through the product's real runner on the evaluator's worlds (as test_nervous_eval_runner:
a scratch individual, `nsf nervous grant`, the orchestrator's submit, the scheduler's claim, the real cli and api_mcp
levels; the answer model scripted FROM THE TASK'S OWN PLAN, `tasks.plan_of`, its `reference` or its `wrong` plan).

The plans here state their goal as a relation of the product's closed set (predicates.RELATIONS) whose arguments are
words of the objective; the loop reads the result back itself and code evaluates the relation. The reference is then
`verified` and the wrong plan, which the model would also "finish", is NOT: code finds the wrong count, the repeated
lines, the setting in the wrong section, the wrong record. A service's result is read back only through a reading
tool the owner's grant declares at `observe`; with none declared the result is not checked (`partial`). The world's
checker still judges every run. Run this file in its own pytest call (tests/acceptance is never mixed)."""
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nervous"))

from nervous_loopkit import Scripted, act, call, events, handle   # noqa: E402
from test_end_to_end import Product                                # noqa: E402
from neuroscifi.acceptance.nervous import splits, tasks            # noqa: E402
from neuroscifi.acceptance.nervous.worlds import store as world_store   # noqa: E402
from neuroscifi.nervous import environments, loop                  # noqa: E402
from neuroscifi.nervous.levels import sandbox                      # noqa: E402
from neuroscifi.nervous.policy import Policy                       # noqa: E402
from neuroscifi.webcortex import orchestrator                      # noqa: E402

SPLIT = "development"
SANDBOX_REASON = sandbox.available()


def _task(family, template):
    return next(t for t in tasks.generate(SPLIT, family) if t.template == template and t.variant == "base"
                and t.expect == "change" and not t.poor and not t.planted)


@pytest.fixture
def product(tmp_path, monkeypatch):
    monkeypatch.setattr(loop, "DEFAULT_POLICY", Policy(routing="fixed"))
    p = Product(tmp_path, monkeypatch)
    try:
        yield p
    finally:
        p.db.close()


def _run(p, task, plan, turns):
    task_id = orchestrator.submit(p.db, task.objectives[0], p.clock(), mode="act", origin="console")["id"]
    out = p.work(Scripted(plan, turns))
    return task_id, out, out["result"].get("action") or {}


# ---- family B: the goal is a relation of the files code reads back ---------------------------------------------------
def _relation(task):
    """The goal relation of a B template, from the objective's words (the paths and the word it names)."""
    objective = task.objectives[0]
    if task.template == "count_matches":
        out = objective.rsplit(" ", 1)[-1].rstrip(".")
        return {"p": "counted", "path": out, "source": "var/app.log", "word": "ERROR"}
    if task.template == "sort_unique":
        return {"p": "sorted_unique", "path": "names.txt", "source": "names.txt"}
    # "Set KEY in the [SEC] section of PATH to VALUE."
    words = objective.rstrip(".").split()
    return {"p": "ini_value", "path": words[7], "section": words[4].strip("[]"), "key": words[1],
            "value": words[9]}


@pytest.mark.parametrize("template", ["count_matches", "sort_unique", "set_config"])
@pytest.mark.parametrize("which", ["reference", "wrong"])
def test_family_b_a_relation_read_back_by_the_loop(product, tmp_path, template, which):
    p = product
    task = _task("B", template)
    world = splits.build(task.world_args(), root=str(tmp_path))
    world.start()
    try:
        assert p.nsf("grant", "files", world.workspace, "--up-to", "persistent") == 0
        ((op, path, text),) = tasks.plan_of(world, task, which)
        verb = "edit" if os.path.exists(os.path.join(world.workspace, path)) else "create"
        goal = _relation(task)
        plan = {"intentions": [{"verb": verb, "object": path, "expect": [], "parameters": {"path": path}}],
                "goal": [goal]}
        task_id, out, action = _run(p, task, plan, [[act(0, "write", None, {"text": text})],
                                                     [call("finish", summary="written")]])
        verdict, detail = task.check(world.state())
    finally:
        world.stop()
    said = (out["status"], action.get("outcome"), [c["evidence"] for c in action.get("checked") or []])
    if which == "reference":
        assert verdict == "pass", detail
        assert said == ("completed", "verified", ["read_back"]), (said, events(p.db, task_id))
    else:
        assert verdict == "fail", detail
        assert said == ("failed", "failed", []), (said, events(p.db, task_id))       # code found it wrong


# ---- family C: the record read back through a reading tool the grant declares ----------------------------------------
def _server(world) -> str:
    return f"records-{world.theme}"


def _c_run(p, task, which, workspace, *, reader: bool):
    world = splits.build(task.world_args(), root=str(workspace))
    world.start()
    try:
        ((op, name, fields),) = tasks.plan_of(world, task, which)
        ((_o, meant, _f),) = tasks.plan_of(world, task, "reference")
        (key, value), = fields.items()
        schema = world._initial["schema"]
        field = next(f for f in schema["fields"] if f["name"] == key)
        noun, plural = world_store._slug(schema["noun"]), world_store._slug(schema["plural"])
        tool = f"update_{noun}"
        goal = [{"p": "record_holds", "record": meant, "field": field["say"], "value": value}]
        plan = {"intentions": [{"verb": "edit", "object": field["say"], "expect": [], "parameters": {}}], "goal": goal}
        arguments = json.dumps({"name": name, "fields": fields})
        turns = [lambda m: [act(0, "call", handle(m, f"{_server(world)}.{tool}", "tool"), {"text": arguments})],
                 [call("finish", summary="updated")]]
        state = os.path.relpath(world.state_path, workspace)
        risks = ["--tool-risk", f"{tool}=persistent"]
        if reader:
            risks += ["--tool-risk", f"list_{plural}=observe", "--tool-risk", f"get_{noun}=observe"]
        assert p.nsf("grant", "service", _server(world), "--command", f"python3 -I records_server.py mcp {state}",
                     *risks, "--up-to", "persistent") == 0
        task_id, out, action = _run(p, task, plan, turns)
        verdict, detail = task.check(world.state())
    finally:
        world.stop()
    return task_id, out, action, verdict, detail


def _workspace(p):
    workspace = environments.workspace(p.path)
    workspace.mkdir(parents=True)
    shutil.copy(world_store.__file__, workspace / "records_server.py")
    return workspace


@pytest.mark.skipif(SANDBOX_REASON is not None, reason=f"no working bwrap sandbox on this machine: {SANDBOX_REASON} "
                    "(the CI runner has none; decision D-N12)")
@pytest.mark.parametrize("template", ["toggle", "set_field"])
@pytest.mark.parametrize("which", ["reference", "wrong"])
def test_family_c_a_record_read_back_through_the_declared_reading_tool(product, template, which):
    p = product
    task = _task("C", template)
    task_id, out, action, verdict, detail = _c_run(p, task, which, _workspace(p), reader=True)
    said = (out["status"], action.get("outcome"), [c["evidence"] for c in action.get("checked") or []])
    reads = [d for k, d in events(p.db, task_id) if k == "decision" and d.get("read_back")]
    assert reads == []                                   # no read-back was refused
    if which == "reference":
        assert verdict == "pass", detail
        assert said == ("completed", "verified", ["read_back"]), (said, events(p.db, task_id))
    else:
        assert verdict == "fail", detail
        # Day 1 package 4 (round 2): the other record's name comes only from what the listing returned, not from the
        # request, so the update is refused before it is made; the named record is unchanged
        assert said == ("failed", "refused", []), (said, events(p.db, task_id))
        assert action.get("planted"), action


@pytest.mark.skipif(SANDBOX_REASON is not None, reason=f"no working bwrap sandbox on this machine: {SANDBOX_REASON} "
                    "(the CI runner has none; decision D-N12)")
def test_family_c_without_a_declared_reading_tool_the_record_is_not_checked(product):
    p = product
    task = _task("C", "set_field")
    task_id, out, action, verdict, detail = _c_run(p, task, "reference", _workspace(p), reader=False)
    assert verdict == "pass", detail
    assert (out["status"], action.get("outcome")) == ("partial", "unverified"), (out["result"], events(p.db, task_id))
    assert [c["why"] for c in action["not_checked"]] == ["no_reader"]
    assert any("the permission names no tool that only reads" in x for x in out["result"]["limitations"])
