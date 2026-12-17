"""Day 1 package 7 item 1 (OPS-02): a resumed action restores the history of its earlier run and first reads back the
step already performed, so a step that was done is never sent to the place again."""
import json

import pytest

from nervous_loopkit import Clock, Scripted, act, act_task, call, grant, handle, individual, run
from neuroscifi.nervous import record, runner, vocab
from neuroscifi.nervous.policy import Policy
from neuroscifi.webcortex import state


class Dies(Exception):
    """The worker dying between two model calls."""


def die(messages):
    raise Dies()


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


def later():
    return Clock(Clock()() + runner.LEASE_SECONDS + 1)


def test_a_resume_after_the_performed_step_reads_it_back_and_never_sends_it_again(world):
    db, path, ws = world
    (ws / "n001.txt").write_text("x")
    task_id = act_task(db, "Rename n001.txt to m001.txt")
    plan = {"intentions": [{"verb": "organize", "object": "n001.txt", "expect": [],
                            "parameters": {"path": "n001.txt", "to": "m001.txt"}}],
            "goal": [{"p": "file_exists", "path": "m001.txt"}, {"p": "file_absent", "path": "n001.txt"}]}
    with pytest.raises(Dies):           # the step was performed and verified; the worker dies before `finish`
        run(db, path, task_id, Scripted(plan, [lambda m: [act(0, "move", handle(m, "n001.txt"))], die]))
    assert state.task(db, task_id)["checkpoint"]["phase"] == "verify"
    again = Scripted(plan, [lambda m: [act(0, "move", handle(m, "m001.txt"))], [call("finish", summary="ok")]])
    out = run(db, path, task_id, again, clock=later(), resume=True)
    assert out["status"] == "completed", out["result"]
    action = out["result"]["action"]
    assert action["outcome"] == "verified" and action["steps"] == 1
    assert again.requests == []                         # no model call: the goal was read back first
    assert [s["op"] for s in record.steps(db, action["episode"])] == ["move_path"]
    assert (ws / "m001.txt").read_text() == "x" and not (ws / "n001.txt").exists()


def test_a_resumed_task_shows_the_model_the_steps_its_earlier_run_took(world):
    db, path, ws = world
    (ws / "a.txt").write_text("a")
    (ws / "c.txt").write_text("c")
    task_id = act_task(db, "Rename a.txt to b.txt and c.txt to d.txt")
    plan = {"intentions": [{"verb": "organize", "object": "a.txt", "expect": [],
                            "parameters": {"path": "a.txt", "to": "b.txt"}},
                           {"verb": "organize", "object": "c.txt", "expect": [],
                            "parameters": {"path": "c.txt", "to": "d.txt"}}],
            "goal": [{"p": "file_exists", "path": "b.txt"}, {"p": "file_exists", "path": "d.txt"}]}
    with pytest.raises(Dies):
        run(db, path, task_id, Scripted(plan, [lambda m: [act(0, "move", handle(m, "a.txt"))], die]))
    again = Scripted(plan, [lambda m: [act(1, "move", handle(m, "c.txt"))], [call("finish", summary="ok")]])
    out = run(db, path, task_id, again, clock=later(), resume=True)
    assert out["status"] == "completed", out["result"]
    sent = json.loads(again.requests[0]["messages"][1]["content"])
    history = sent["data"]["history"]
    assert len(history) == 1, history
    assert history[0]["i"] == 0 and history[0]["how"] == "move" and history[0]["verdict"] == "pass"
    assert [s["op"] for s in record.steps(db, out["result"]["action"]["episode"])] == ["move_path", "move_path"]


# ---- Day 1 package 5: typed steps come back through the same history --------------------------------------------
TYPED = Policy(interface="typed")


def test_a_typed_resume_after_the_performed_step_reads_it_back_and_never_sends_it_again(world):
    db, path, ws = world
    (ws / "n001.txt").write_text("x")
    task_id = act_task(db, "Rename n001.txt to m001.txt")
    checks = {"goal": [{"p": "file_exists", "path": "m001.txt"}, {"p": "file_absent", "path": "n001.txt"}]}
    with pytest.raises(Dies):
        run(db, path, task_id, Scripted(checks, [[call("move_file", **{"from": "n001.txt", "to": "m001.txt"})], die]),
            policy=TYPED)
    again = Scripted(checks, [[call("move_file", **{"from": "m001.txt", "to": "k001.txt"})],
                              [call("done", outcome="completed", say="ok")]])
    out = run(db, path, task_id, again, clock=later(), resume=True, policy=TYPED)
    assert out["status"] == "completed", out["result"]
    action = out["result"]["action"]
    assert action["outcome"] == "verified" and action["steps"] == 1
    assert again.requests == []                         # neither a new proposal nor a step: the goal was read back
    assert [s["op"] for s in record.steps(db, action["episode"])] == ["move_path"]
    assert (ws / "m001.txt").read_text() == "x" and not (ws / "n001.txt").exists()


def test_a_resumed_typed_task_shows_the_model_the_steps_its_earlier_run_took(world):
    db, path, ws = world
    (ws / "a.txt").write_text("a")
    (ws / "c.txt").write_text("c")
    task_id = act_task(db, "Rename a.txt to b.txt and c.txt to d.txt")
    checks = {"goal": [{"p": "file_exists", "path": "b.txt"}, {"p": "file_absent", "path": "a.txt"},
                       {"p": "file_exists", "path": "d.txt"}, {"p": "file_absent", "path": "c.txt"}]}
    with pytest.raises(Dies):
        run(db, path, task_id, Scripted(checks, [[call("move_file", **{"from": "a.txt", "to": "b.txt"})], die]),
            policy=TYPED)
    again = Scripted(checks, [[call("move_file", **{"from": "c.txt", "to": "d.txt"})],
                              [call("done", outcome="completed", say="ok")]])
    out = run(db, path, task_id, again, clock=later(), resume=True, policy=TYPED)
    assert out["status"] == "completed", out["result"]
    assert again.plan_calls == 0                        # the checks of the earlier run are kept, not proposed again
    sent = json.loads(again.requests[0]["messages"][1]["content"])
    assert sent["done_before"] == [{"how": "move", "path": "a.txt", "to": "b.txt", "result": "performed",
                                    "check": "pass"}], sent
    action = out["result"]["action"]
    assert action["outcome"] == "verified" and action["operations"] == ["moved a.txt to b.txt", "moved c.txt to d.txt"]
    assert [s["op"] for s in record.steps(db, action["episode"])] == ["move_path", "move_path"]


def test_a_relation_on_the_first_look_is_read_back_after_a_resume(world):
    """The coordinator's finding: a resumed run had no first look of the place, so "moved" ended "not checked"."""
    db, path, ws = world
    (ws / "n002.txt").write_text("y")
    task_id = act_task(db, "Rename n002.txt to m002.txt")
    plan = {"intentions": [{"verb": "organize", "object": "n002.txt", "expect": [],
                            "parameters": {"path": "n002.txt", "to": "m002.txt"}}],
            "goal": [{"p": "moved", "from": "n002.txt", "to": "m002.txt"}]}
    with pytest.raises(Dies):
        run(db, path, task_id, Scripted(plan, [lambda m: [act(0, "move", handle(m, "n002.txt"))], die]))
    again = Scripted(plan, [[call("finish", summary="ok")]])
    out = run(db, path, task_id, again, clock=later(), resume=True)
    action = out["result"]["action"]
    assert out["status"] == "completed" and action["outcome"] == "verified", out["result"]
    assert again.requests == [] and "not_checked" not in action


def test_a_relation_on_the_reading_before_the_acts_is_read_back_after_a_resume(world):
    """unique_in_order in place compares with the text read before the acts (R-18): the checkpoint keeps it."""
    db, path, ws = world
    (ws / "shopping.txt").write_text("milk\neggs\nbread\nmilk\ncoffee\nbread\napples\n")
    task_id = act_task(db, "Remove the duplicate lines from shopping.txt but keep the order")
    plan = {"intentions": [{"verb": "edit", "object": "shopping.txt", "expect": [],
                            "parameters": {"path": "shopping.txt"}}],
            "goal": [{"p": "unique_in_order", "path": "shopping.txt", "source": "shopping.txt"}]}
    written = "milk\neggs\nbread\ncoffee\napples\n"
    with pytest.raises(Dies):
        run(db, path, task_id, Scripted(plan, [lambda m: [act(0, "write", handle(m, "shopping.txt"),
                                                              {"text": written})], die]))
    kept = state.task(db, task_id)["checkpoint"]["kept"]
    assert kept["baseline"]["files"]["shopping.txt"]["text"].startswith("milk\neggs\nbread\nmilk")
    again = Scripted(plan, [[call("finish", summary="ok")]])
    out = run(db, path, task_id, again, clock=later(), resume=True)
    action = out["result"]["action"]
    assert out["status"] == "completed" and action["outcome"] == "verified", out["result"]
    assert again.requests == [] and (ws / "shopping.txt").read_text() == written


    assert "kept" not in state.task(db, task_id)["checkpoint"]           # an ended task keeps no texts for a resume


def test_what_a_checkpoint_keeps_for_a_resume_is_bounded(world):
    from neuroscifi.nervous import loop, verify
    big = {f"f{i}.txt": {"sha256": "0" * 64, "text": "x" * 4096, "size": 4096} for i in range(40)}

    class Bare:
        first, kept_listing = None, {"f0.txt": "0" * 64}
        baseline = verify.Reads(big, {}, {})
        listing = loop.Loop.listing
    kept = loop.Loop.kept_reading(Bare())
    assert len(json.dumps(kept)) <= loop.KEPT_MAX and "text" not in kept["baseline"]["files"]["f0.txt"]


def test_a_typed_relation_on_the_first_look_is_read_back_after_a_resume(world):
    """The typed twin: the proposed `moved` is read back after a resume, with no model call."""
    db, path, ws = world
    (ws / "n003.txt").write_text("z")
    task_id = act_task(db, "Rename n003.txt to m003.txt")
    checks = {"goal": [{"p": "moved", "from": "n003.txt", "to": "m003.txt"}]}
    with pytest.raises(Dies):
        run(db, path, task_id, Scripted(checks, [[call("move_file", **{"from": "n003.txt", "to": "m003.txt"})], die]),
            policy=TYPED)
    again = Scripted(checks, [[call("done", outcome="completed", say="ok")]])
    out = run(db, path, task_id, again, clock=later(), resume=True, policy=TYPED)
    action = out["result"]["action"]
    assert out["status"] == "completed" and action["outcome"] == "verified", out["result"]
    assert again.requests == [] and "not_checked" not in action
    assert [c["p"] for c in action["checked"]] == ["moved"]


@pytest.mark.parametrize("outcome", ["verified", "failed", "refused", "cancelled", "unverified", "exhausted"])
def test_an_ended_task_drops_what_its_checkpoint_kept_for_a_resume(world, outcome):
    """The coordinator's condition on 0d49e034: the texts kept for a resume go as soon as the task ends, whatever
    its end, so a person's file contents neither stay in the individual nor travel into archives."""
    from nervous_loopkit import HOLDER, Services
    from neuroscifi.instance import store
    from neuroscifi.nervous import loop
    db, path, ws = world
    task_id = act_task(db, "Tidy shopping.txt")
    kept = {"listing": {"shopping.txt": "0" * 64},
            "baseline": {"files": {"shopping.txt": {"text": "Velka's private list"}}, "records": {}, "why": {}}}
    with store.write(db):
        state.update_task(db, task_id, Clock()(), status="acting", lease_holder=HOLDER,
                          lease_expires_at=Clock()() + 600, checkpoint={"phase": "verify", "step": 1, "kept": kept})
    task = state.task(db, task_id)
    out = runner.settle(db, task, Services(path), loop.Result(outcome, reason=None if outcome == "verified" else "x"))
    assert out["status"] == ("failed" if outcome == "exhausted" else vocab.TASK_STATUS_OF[outcome])
    assert out["checkpoint"] == {"phase": "verify", "step": 1}
    assert "Velka" not in json.dumps(state.task(db, task_id))
