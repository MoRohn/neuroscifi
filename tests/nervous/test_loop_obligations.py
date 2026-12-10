"""The security review's obligations O1-O9 for the loop and the runner, one or more tests each. A scripted gateway
stands in for the model; the levels are fake web levels (no browser) or the real `levels.cli` over a temporary
folder."""
import json

import pytest

from nervous_loopkit import (T0, Clock, Scripted, World, act, act_task, call, dump, events, fake_web, grant, handle,
                             individual, run)
from neuroscifi.instance import store
from neuroscifi.nervous import authority, config, grants, loop, record, sidecar
from neuroscifi.nervous.levels import cli
from neuroscifi.webcortex import state

NAME = {"intentions": [{"verb": "edit", "object": "your name", "expect": [], "parameters": {"name": "Ada"}}],
        "goal": [{"p": "value_equals", "target": {"role": "textbox"}, "value": "Ada"}]}
SECRET = "obligation-S3cret-4471"


@pytest.fixture
def world(tmp_path):
    db, path = individual(tmp_path)
    try:
        yield db, path, tmp_path
    finally:
        db.close()


def web(db, w, **spec):
    return grant(db, environment="web", scope_value=w.domain, loopback=True, risk_max="persistent", **spec)


def fill(m):
    return [act(0, "enter_text", handle(m, "Your name"), {"param": "name"})]


def result(db, task_id):
    task = state.task(db, task_id)
    return task["status"], task["result"]["action"]["outcome"], task["result"]["action"]["reason"]


def refusals(db, task_id):
    return [d["refused"] for k, d in events(db, task_id) if k == "decision" and "refused" in d]


class Spy(cli.CliProvider):
    seen: list = []

    def perform(self, op, env, *, stop):
        Spy.seen.append((op, env))
        return super().perform(op, env, stop=stop)


# ---- O1 ----------------------------------------------------------------------------------------------------------
def test_o1_perform_gets_an_environment_built_from_the_decided_grant(world):
    db, path, tmp = world
    w = World()
    gid = web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    run(db, path, task_id, Scripted(NAME, [fill, [call("finish", summary="ok")]]), factories=fake_web(w))
    assert result(db, task_id)[:2] == ("completed", "verified")
    step = record.steps(db, state.task(db, task_id)["result"]["action"]["episode"])[0]
    env = w.envs[0]
    assert step["grant_id"] == gid == env.grant_id and env.id == f"web:{gid}"
    assert env.detail["domain"] == w.domain and env.detail["loopback"] == 1 and "trash" not in env.detail


def test_o1_the_first_look_uses_the_grant_code_picks_from_the_objective(world):
    db, path, tmp = world
    for name in ("alpha", "beta"):
        (tmp / name).mkdir()
        (tmp / name / "a.txt").write_text(name)
        grant(db, environment="files", scope_value=str(tmp / name), risk_max="persistent")
    task_id = act_task(db, "Rename a.txt to b.txt in beta")
    plan = {"intentions": [{"verb": "organize", "object": "a.txt", "expect": [],
                            "parameters": {"path": "a.txt", "to": "b.txt"}}], "goal": [{"p": "file_exists",
                                                                                         "path": "b.txt"}]}
    Spy.seen = []
    run(db, path, task_id, Scripted(plan, [lambda m: [act(0, "move", handle(m, "a.txt"))], "done"]),
        factories=[Spy])
    assert (tmp / "beta" / "b.txt").exists() and (tmp / "alpha" / "a.txt").exists()
    assert Spy.seen[0][1].root == str(tmp / "beta") and "trash" not in Spy.seen[0][1].detail


# ---- O2 ----------------------------------------------------------------------------------------------------------
def test_o2_a_files_operation_runs_without_the_network(world):
    db, path, tmp = world
    ws = tmp / "ws"
    ws.mkdir()
    (ws / "a.txt").write_text("a")
    grant(db, environment="files", scope_value=str(ws), risk_max="persistent")
    task_id = act_task(db, "Rename a.txt to b.txt")
    plan = {"intentions": [{"verb": "organize", "object": "a.txt", "expect": [],
                            "parameters": {"path": "a.txt", "to": "b.txt"}}], "goal": []}
    Spy.seen = []
    run(db, path, task_id, Scripted(plan, [lambda m: [act(0, "move", handle(m, "a.txt"))], "done"]),
        factories=[Spy])
    op, env = Spy.seen[0]
    assert op.needs_network is False and env.detail["network"] == 0


@pytest.mark.parametrize("kind,detail,level,op_kind,needs", [
    ("terminal", {"network": 1}, "cli", "run", True), ("terminal", {"network": 0}, "cli", "run", False),
    ("service", {"network": 1, "server": "s"}, "api", "mcp_call", True),
    ("service", {"network": 0, "server": "s"}, "api", "mcp_call", False),
    ("web", {"loopback": 0}, "structure", "click", True), ("web", {"loopback": 1}, "structure", "click", False),
    ("service", {"loopback": 0, "host": "h"}, "api", "http_get", True)])
def test_o2_needs_network_says_how_the_operation_will_run(kind, detail, level, op_kind, needs):
    from neuroscifi.nervous.environments import Environment
    from neuroscifi.nervous.levels import Operation
    env = Environment(kind, f"{kind}:g", "home", "g", "/tmp" if kind == "terminal" else None, detail)
    op = Operation(op_kind, level, "edit", "write", 0, (), {})
    assert loop.Loop.network(None, op, env).needs_network is needs


def test_o2_the_budget_and_usage_are_read_from_the_task_row(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")

    def lower(level):                      # the owner lowers the task's step budget while the task runs
        with store.write(db):
            db.execute("UPDATE web_tasks SET budget=json_set(budget, '$.max_steps', 1) WHERE id=?", (task_id,))
    w.on_perform = lower
    w.behaviour = {"structure": "noop", "input": "noop"}
    run(db, path, task_id, Scripted(NAME, [fill, fill, fill]), factories=fake_web(w),
        policy=loop.DEFAULT_POLICY.__class__(routing="fixed"))
    assert "budget_task" in refusals(db, task_id) and w.performs == ["structure"]


def test_o2_the_charge_is_counted_once_per_allowed_operation(world):
    db, path, _tmp = world
    w = World()
    gid = web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    run(db, path, task_id, Scripted(NAME, [fill, [call("finish", summary="ok")]]), factories=fake_web(w))
    used = record.usage(db, gid, record.day_of(Clock()()))
    # the first look, the one step and (N20, ruling R-18) the final check's look, decided at `observe`; not the recheck
    assert used["operations"] == 3 and used["tasks"] == 1


# ---- O3 ----------------------------------------------------------------------------------------------------------
def test_o3_level_reason_is_the_providers_answer_now(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")

    def gone(level):
        w.unavailable = "the page closed"
    w.on_perform = gone
    w.behaviour = {"structure": "noop", "input": "noop"}
    run(db, path, task_id, Scripted(NAME, [fill, fill, fill]), factories=fake_web(w),
        policy=loop.DEFAULT_POLICY.__class__(routing="fixed"))
    assert "level_unavailable" in refusals(db, task_id) and w.performs == ["structure"]


def test_o3_the_ceiling_is_the_one_stored_at_intake(world):
    db, path, tmp = world
    ws = tmp / "ws"
    ws.mkdir()
    grant(db, environment="files", scope_value=str(ws), risk_max="persistent")
    task_id = act_task(db, "Create todo.txt with the text hi", ceiling="observe")
    plan = {"intentions": [{"verb": "create", "object": "todo.txt", "expect": [],
                            "parameters": {"path": "todo.txt", "text": "hi"}}], "goal": []}
    run(db, path, task_id, Scripted(plan, [[act(0, "write", None, {"param": "text"})]] * 3))
    assert refusals(db, task_id)[0] == "risk_above_objective" and not (ws / "todo.txt").exists()


# ---- O4 ----------------------------------------------------------------------------------------------------------
def test_o4_a_secret_reference_inside_a_parameter_is_never_typed(world):
    db, path, _tmp = world
    grants.set_secret(db, "site", SECRET)
    w = World()
    web(db, w, secrets=["site"])
    task_id = act_task(db, "Fill in your name with secret:site")
    plan = {"intentions": [{"verb": "edit", "object": "your name", "expect": [],
                            "parameters": {"name": "secret:site"}}], "goal": []}
    run(db, path, task_id, Scripted(plan, [fill, fill, fill]), factories=fake_web(w))
    assert w.performs == [] and w.value == "" and SECRET not in dump(db)


def test_o4_providers_get_only_the_grants_secrets_and_what_they_return_is_redacted(world):
    db, path, _tmp = world
    grants.set_secret(db, "site", SECRET)
    grants.set_secret(db, "other", "other-value-9921")
    w = World()
    w.undo = {"note": f"typed {SECRET}"}
    web(db, w, secrets=["site"])
    task_id = act_task(db, "Fill in your name with Ada")
    run(db, path, task_id, Scripted(NAME, [fill, [call("finish", summary="ok")]]), factories=fake_web(w))
    assert all(set(c["secrets"]) == {"site"} for c in w.contexts)
    assert all(c["secret_values"] == (SECRET,) for c in w.contexts)
    assert SECRET not in dump(db) and SECRET not in json.dumps(state.task(db, task_id)["result"])


# ---- O5 ----------------------------------------------------------------------------------------------------------
def test_o5_the_target_is_bound_by_code_not_taken_from_the_model(world):
    db, path, _tmp = world
    w = World()
    w.extra = ("Delivery note",)
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    wrong = [lambda m: [act(0, "enter_text", handle(m, "Delivery note"), {"param": "name"})],
             [call("finish", summary="ok")]]
    gateway = Scripted(NAME, wrong)
    run(db, path, task_id, gateway, factories=fake_web(w))
    step = record.steps(db, state.task(db, task_id)["result"]["action"]["episode"])[0]
    assert step["target"] == w.ops[0].args["handle"] and step["args"]["name"] == "Your name"


def test_o5_decide_runs_again_right_before_perform(world, monkeypatch):
    db, path, _tmp = world
    w = World()
    gid = web(db, w, budget={"operations_per_day": 5})
    task_id = act_task(db, "Fill in your name with Ada")
    real = loop.Loop.execute

    def spend_then_execute(self, pending):          # another task spends the grant's day between decide and perform
        record.charge(db, gid, record.day_of(Clock()()), operations=10)
        return real(self, pending)
    monkeypatch.setattr(loop.Loop, "execute", spend_then_execute)
    run(db, path, task_id, Scripted(NAME, [fill, fill, fill]), factories=fake_web(w))
    assert w.performs == [] and "budget_day" in refusals(db, task_id)
    step = record.steps(db, state.task(db, task_id)["result"]["action"]["episode"])[0]
    assert (step["decision"], step["result"]) == ("allowed", "not_performed")


# ---- O6 ----------------------------------------------------------------------------------------------------------
class Crash(BaseException):
    pass


def test_o6_d3_holds_when_the_task_is_reclaimed_without_resume(world):
    db, path, tmp = world
    ws = tmp / "ws"
    ws.mkdir()
    (ws / "a.txt").write_text("a")
    grant(db, environment="files", scope_value=str(ws), risk_max="persistent")
    task_id = act_task(db, "Rename a.txt to b.txt")
    plan = {"intentions": [{"verb": "organize", "object": "a.txt", "expect": [],
                            "parameters": {"path": "a.txt", "to": "b.txt"}}], "goal": []}

    class Dies(cli.CliProvider):
        def perform(self, op, env, *, stop):
            raise Crash()
    with pytest.raises(Crash):
        run(db, path, task_id, Scripted(plan, [lambda m: [act(0, "move", handle(m, "a.txt"))]]), factories=[Dies])
    later = Clock(Clock()() + 601)
    gateway = Scripted(plan, [lambda m: [act(0, "move", handle(m, "a.txt"))]])
    out = run(db, path, task_id, gateway, clock=later, resume=False)            # the scheduler's plain reclaim
    assert out["status"] == "failed" and out["result"]["action"]["reason"] == "interrupted_action"
    assert gateway.requests == [] and (ws / "a.txt").exists()


def test_o6_two_action_tasks_never_share_a_place(world):
    db, path, _tmp = world
    w = World()
    gid = web(db, w)
    first = act_task(db, "Fill in your name with Ada")
    with store.write(db):
        state.update_task(db, first, Clock()(), status="acting", lease_holder="other:1:1",
                          lease_expires_at=Clock()() + 300, checkpoint={"grant": gid, "root": None})
    second = act_task(db, "Fill in your name with Ada")
    out = run(db, path, second, Scripted(NAME, [fill]), factories=fake_web(w))
    assert out["status"] == "failed" and out["result"]["action"]["reason"] == "place_busy"
    assert out["error"] == "failed: place_busy" and w.calls == []


# ---- O7 ----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("stopper", ["halted", "cancelled", "revoked"])
def test_o7_nothing_touches_a_provider_before_the_checks(world, stopper):
    db, path, _tmp = world
    w = World()
    gid = web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    with store.write(db):
        if stopper == "halted":
            config.write_row(db, config.NervousConfig(halted=True), Clock()(), by="owner_cli")
        elif stopper == "cancelled":
            db.execute("UPDATE web_tasks SET cancel_requested=1 WHERE id=?", (task_id,))
        else:
            db.execute("UPDATE nervous_grants SET revoked_at=?, revoked_by='owner_cli' WHERE id=?", (T0 + 1, gid))
    out = run(db, path, task_id, Scripted(NAME, [fill]), factories=fake_web(w))
    assert w.calls == [] and out["status"] in ("cancelled", "failed")


def test_o7_providers_are_told_decided_and_closed_at_the_end_and_on_stop(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")

    def cancel(level):
        with store.write(db):
            db.execute("UPDATE web_tasks SET cancel_requested=1 WHERE id=?", (task_id,))
    w.on_perform = cancel
    run(db, path, task_id, Scripted(NAME, [fill, fill]), factories=fake_web(w))
    assert w.contexts and all(c["decided"] is True for c in w.contexts)
    made = [lv for kind, lv in w.calls if kind == "make"]
    closed = [lv for kind, lv in w.calls if kind == "close"]
    assert sorted(made) == sorted(closed) and w.calls[-1][0] == "close"
    assert result(db, task_id)[:2] == ("cancelled", "cancelled")


def test_o7_a_halt_after_perform_stops_before_the_next_look(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")

    def halt(level):
        with store.write(db):
            config.write_row(db, config.NervousConfig(halted=True), Clock()(), by="owner_cli")
    w.on_perform = halt
    run(db, path, task_id, Scripted(NAME, [fill, fill]), factories=fake_web(w),
        policy=loop.DEFAULT_POLICY.__class__(routing="fixed"))
    assert ("perform", "structure") in w.calls, (w.calls, events(db, task_id))
    after = w.calls[w.calls.index(("perform", "structure")) + 1:]
    assert all(kind == "close" for kind, _ in after)                  # no perceive, no perform after the halt
    step = record.steps(db, state.task(db, task_id)["result"]["action"]["episode"])[0]
    assert step["result"] == "performed"                               # resolved, not left performing


# ---- O8 ----------------------------------------------------------------------------------------------------------
def test_o8_the_sidecar_is_swept_at_the_start_of_every_task(world, monkeypatch):
    db, path, _tmp = world
    w = World()
    web(db, w)
    swept = []
    real = sidecar.sweep
    monkeypatch.setattr(sidecar, "sweep", lambda *a, **k: (swept.append(len(w.calls)), real(*a, **k))[1])
    run(db, path, act_task(db, "Fill in your name with Ada"), Scripted(NAME, [fill, "done"]), factories=fake_web(w))
    assert swept and ("perceive", "structure") not in w.calls[:swept[0]]


# ---- O9 ----------------------------------------------------------------------------------------------------------
def test_o9_a_task_whose_origin_is_not_in_the_settings_is_refused(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    with store.write(db):
        config.write_row(db, config.NervousConfig(origins=("console",)), Clock()(), by="owner_cli")
    out = run(db, path, act_task(db, "Fill in your name with Ada", origin="cli"), Scripted(NAME, [fill]),
              factories=fake_web(w))
    assert out["error"] == "refused: origin_not_granted" and w.calls == []
    assert set(config.NervousConfig().origins) <= set(authority.vocab.GRANT_ORIGINS)
