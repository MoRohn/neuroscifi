"""nervous/loop.py: the cycle, its outcomes, the stop word at every cancellation point, the budgets, the recovery
ladder, the events and Presence (NERVOUS SPEC 8.3-8.8, 16.1; AMENDMENTS D3, E2). A scripted gateway stands in for the
answer model; the levels are the real `levels.cli` over a temporary folder, or fake web levels (no browser) where a
test needs two levels or a failure it controls."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from nervous_loopkit import (Clock, Scripted, World, act, act_task, call, events, fake_web, grant, handle, individual,
                             run)
from neuroscifi.instance import store
from neuroscifi.nervous import config, loop, record
from neuroscifi.presence import activity, aggregator
from neuroscifi.webcortex import state

RENAME = {"intentions": [{"verb": "organize", "object": "a.txt", "expect": [],
                          "parameters": {"path": "a.txt", "to": "b.txt"}}],
          "goal": [{"p": "file_exists", "path": "b.txt"}]}
NAME = {"intentions": [{"verb": "edit", "object": "your name", "expect": [], "parameters": {"name": "Ada"}}],
        "goal": [{"p": "value_equals", "target": {"role": "textbox"}, "value": "Ada"}]}


@pytest.fixture
def world(tmp_path):
    db, path = individual(tmp_path)
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "a.txt").write_text("a")
    try:
        yield db, path, ws
    finally:
        db.close()


def files(db, ws, risk="persistent", **budget):
    return grant(db, environment="files", scope_value=str(ws), risk_max=risk, **({"budget": budget} if budget else {}))


def web(db, w, risk="persistent"):
    return grant(db, environment="web", scope_value=w.domain, loopback=True, risk_max=risk)


def move(m):
    return [act(0, "move", handle(m, "a.txt"))]


def fill(m):
    return [act(0, "enter_text", handle(m, "Your name"), {"param": "name"})]


def outcome(db, task_id):
    task = state.task(db, task_id)
    return task["status"], task["result"]["action"]["outcome"], task["result"]["action"]["reason"]


def phases(db, task_id):
    return [(k, d.get("phase")) for k, d in events(db, task_id) if k in ("stage", "decision")]


# ---- the cycle -----------------------------------------------------------------------------------------------------
def test_state_sequence_for_a_two_step_task(world):
    db, path, ws = world
    (ws / "c.txt").write_text("c")
    files(db, ws)
    plan = {"intentions": [RENAME["intentions"][0], {"verb": "organize", "object": "c.txt", "expect": [],
                                                    "parameters": {"path": "c.txt", "to": "d.txt"}}],
            "goal": [{"p": "file_exists", "path": "b.txt"}, {"p": "file_exists", "path": "d.txt"}]}
    task_id = act_task(db, "Rename a.txt to b.txt and c.txt to d.txt")
    run(db, path, task_id, Scripted(plan, [move, lambda m: [act(1, "move", handle(m, "c.txt"))],
                                           [call("finish", summary="ok")]]))
    # v1 N3: each step call ends with its `call` event
    step = [("decision", "decide"), ("stage", "predict"), ("stage", "act"), ("stage", "verify"), ("decision", "call")]
    assert phases(db, task_id) == [("stage", "perceive"), ("decision", "understand")] + step + step + [
        ("decision", "verify"), ("decision", "call")]             # R-12: the final check says what it read
    assert outcome(db, task_id) == ("completed", "verified", None)
    checkpoint = state.task(db, task_id)["checkpoint"]
    assert checkpoint["verified_steps"] == [1, 2] and checkpoint["plan_body"]["intentions"][1]["object"] == "c.txt"


def test_tool_loop_carries_the_cycle(world):
    db, path, ws = world
    files(db, ws)
    task_id = act_task(db, "Rename a.txt to b.txt")
    gateway = Scripted(RENAME, [move, "Finished."])
    run(db, path, task_id, gateway)
    step_calls = [r for r in gateway.requests if r["purpose"] == "nervous_step"]
    assert [t["function"]["name"] for t in step_calls[0]["tools"]] == ["observe", "act", "finish"]
    answer = [m for m in step_calls[1]["messages"] if m["role"] == "tool"][0]
    body = json.loads(answer["content"])
    assert body["untrusted"] is True and body["verification"]["verdict"] == "pass" and len(answer["content"]) < 6000
    assert outcome(db, task_id) == ("completed", "verified", None)              # a plain answer: finish semantics


@pytest.mark.parametrize("case", ["verified", "unverified", "failed", "refused", "cancelled", "exhausted"])
def test_each_outcome_reachable(world, case):
    db, path, ws = world
    files(db, ws, **({"operations_per_day": 0} if case == "refused" else {}))
    task_id = act_task(db, "Rename a.txt to b.txt", **({"max_steps": 1} if case == "exhausted" else {}))
    plan = RENAME if case != "unverified" else dict(RENAME, goal=[])
    turns = [move, [call("finish", summary="ok")]]
    if case == "exhausted":
        turns = [move, move]
    gateway = Scripted(plan if case != "failed" else {"intentions": [{"verb": "communicate", "object": "a.txt",
                                                                      "parameters": {}, "expect": []}], "goal": []},
                       turns)
    if case == "cancelled":
        with store.write(db):
            db.execute("UPDATE web_tasks SET cancel_requested=1 WHERE id=?", (task_id,))
    run(db, path, task_id, gateway)
    expected = {"verified": ("completed", "verified", None), "unverified": ("partial", "unverified", None),
                "failed": ("failed", "failed", "no_plan"), "refused": ("failed", "refused", "budget_day"),
                "cancelled": ("cancelled", "cancelled", "cancelled"),
                # N22: whether an exhausted task's goal passed is read back through authority (R-18), and the spent
                # step budget refuses that read (budget_task): the goal is unknown, so the task is not partial
                "exhausted": ("failed", "exhausted", "budget_steps")}[case]
    assert outcome(db, task_id) == expected


# ---- cancellation points and the stop word ---------------------------------------------------------------------
def cancel_on_first_perform(db, task_id, w):
    def cancel(level):
        if len(w.performs) == 1:
            with store.write(db):
                db.execute("UPDATE web_tasks SET cancel_requested=1 WHERE id=?", (task_id,))
    w.on_perform = cancel


def test_loop_stops_before_next_operation(world):
    """A cancel set while an operation performs: that operation completes, and nothing performs after it."""
    db, path, _ws = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    cancel_on_first_perform(db, task_id, w)
    gateway = Scripted(NAME, [fill, fill, fill])
    # fixed routing: with the learned routing's exploration (0.10, seeded by the random task id) the input level
    # performed one run in about four, and this test asserts which level performed (lane N5b)
    run(db, path, task_id, gateway, factories=fake_web(w), policy=loop.DEFAULT_POLICY.__class__(routing="fixed"))
    assert w.performs == ["structure"] and outcome(db, task_id)[:2] == ("cancelled", "cancelled")
    assert len([r for r in gateway.requests if r["purpose"] == "nervous_step"]) == 1   # no model call after it


def test_cancellation_points(world):
    """At most one perform after a cancel; a halt and a revoked grant stop the loop the same way."""
    db, path, ws = world
    w = World()
    gid = web(db, w)
    for stopper in ("cancel", "halt", "revoke"):
        w.performs.clear()
        w.value = ""
        task_id = act_task(db, "Fill in your name with Ada")

        def stop(level, stopper=stopper, task_id=task_id):
            with store.write(db):
                if stopper == "cancel":
                    db.execute("UPDATE web_tasks SET cancel_requested=1 WHERE id=?", (task_id,))
                elif stopper == "halt":
                    config.write_row(db, config.NervousConfig(halted=True), Clock()(), by="owner_cli")
                else:
                    db.execute("UPDATE nervous_grants SET revoked_at=?, revoked_by='owner_cli' WHERE id=?",
                               (Clock()(), gid))
        w.on_perform = stop
        run(db, path, task_id, Scripted(NAME, [fill, fill]), factories=fake_web(w))
        assert len(w.performs) <= 1, stopper
        assert outcome(db, task_id)[1:] == {"cancel": ("cancelled", "cancelled"), "halt": ("cancelled", "halted"),
                                            "revoke": ("failed", "grant_revoked")}[stopper]
        with store.write(db):
            if stopper == "halt":
                config.write_row(db, config.NervousConfig(), Clock()(), by="owner_cli")
    assert len(w.performs) == 1                       # the last case: one perform before the revocation took hold


# ---- budgets (8.4) ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("word", ["budget_steps", "budget_seconds", "budget_tokens", "budget_rounds"])
def test_each_budget_ends_the_task_exhausted(world, word):
    db, path, _ws = world
    w = World(structure="noop", input="noop")
    web(db, w)
    budget = {"budget_steps": {"max_steps": 2}, "budget_seconds": {"max_seconds": 30},
              "budget_tokens": {"max_tokens": 100}, "budget_rounds": {"max_rounds": 3}}[word]
    task_id = act_task(db, "Fill in your name with Ada", **budget)
    clock = Clock()
    if word == "budget_seconds":
        w.on_perform = lambda level: clock.advance(40)
    observe = [call("observe")]
    turns = [observe] * 10 if word == "budget_rounds" else [fill] * 10
    gateway = Scripted(NAME, turns, tokens=(40, 20) if word == "budget_tokens" else (1, 1))
    run(db, path, task_id, gateway, clock=clock, factories=fake_web(w))
    status, result, reason = outcome(db, task_id)
    assert (result, reason) == ("exhausted", word) and status == "failed"          # no goal predicate passed
    usage = state.task(db, task_id)["usage"]
    assert set(usage) == {"steps", "seconds", "tokens", "model_calls", "operations", "outward"}


def test_three_refusals_end_the_task(world):
    db, path, ws = world
    files(db, ws)
    plan = {"intentions": [{"verb": "create", "object": "a.txt", "expect": [], "parameters": {"path": "a.txt"}}],
            "goal": []}
    task_id = act_task(db, "Create a.txt")
    # `remove` is not a way to create; Day 1 (security re-review P4-1): nor does "Create a.txt" ask to remove a.txt,
    # which is refused first, before the verb's ways are checked (value_not_in_plan, the refusal of an unnamed change)
    remove = [act(0, "remove", None)]
    run(db, path, task_id, Scripted(plan, [remove, [act(7, "write", None, {"text": "x"})], remove, remove]))
    assert outcome(db, task_id) == ("failed", "refused", "refused_repeatedly")
    episode = state.task(db, task_id)["result"]["action"]["episode"]
    found = record.steps(db, episode)
    assert [(s["decision"], s["refusal"], s["result"]) for s in found] == [("refused", "value_not_in_plan",
                                                                            "not_performed")] * 2
    refused = [d for k, d in events(db, task_id) if k == "decision" and "refused" in d]
    assert [d["refused"] for d in refused] == ["value_not_in_plan", "verb_not_in_plan", "value_not_in_plan"]
    assert (ws / "a.txt").exists()


# ---- the recovery ladder (8.5) ---------------------------------------------------------------------------------
def test_ladder_order_and_limits(world):
    db, path, _ws = world
    w = World(structure="noop", input="ok")
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    run(db, path, task_id, Scripted(NAME, [fill, [call("finish", summary="ok")]]), factories=fake_web(w),
        policy=loop.DEFAULT_POLICY.__class__(routing="fixed"))
    assert w.performs == ["structure", "structure", "input"]
    rungs = [d["rung"] for k, d in events(db, task_id) if k == "stage" and d.get("phase") == "adapt"]
    assert rungs == ["retry_same", "switch_level"]
    episode = state.task(db, task_id)["result"]["action"]["episode"]
    assert [(s["level"], s["verdict"], s["recovery"]) for s in record.steps(db, episode)] == [
        ("structure", "fail", "retry_same"), ("structure", "fail", "switch_level"), ("input", "pass", None)]
    assert outcome(db, task_id) == ("completed", "verified", None)
    assert record.episode(db, episode)["recoveries"] == 2
    # every level fails: the ladder runs to a replan (at most max_replans), then gives up
    w2 = World(structure="noop", input="noop")
    task_id = act_task(db, "Fill in your name with Ada")
    gateway = Scripted(NAME, [fill, fill, fill, fill])
    run(db, path, task_id, gateway, factories=fake_web(w2), policy=loop.DEFAULT_POLICY.__class__(routing="fixed"))
    assert gateway.plan_calls == 2 and outcome(db, task_id)[:2] == ("failed", "failed")
    assert outcome(db, task_id)[2] in ("same_failure_twice", "ladder_exhausted")


def test_never_retries_outward_or_irreversible(world):
    db, path, ws = world
    files(db, ws)
    plan = {"intentions": [{"verb": "create", "object": "b.txt", "expect": [],
                            "parameters": {"path": "b.txt", "text": "hi"}}], "goal": []}
    task_id = act_task(db, "Create b.txt with hi")
    wrong = [{"p": "file_contains", "path": "b.txt", "text": "something else"}]
    run(db, path, task_id, Scripted(plan, [[act(0, "write", None, {"param": "text"}, wrong)]] * 4))
    episode = state.task(db, task_id)["result"]["action"]["episode"]
    found = record.steps(db, episode)
    assert found[0]["risk"] in ("persistent", "outward", "irreversible")
    assert all(s["recovery"] != "retry_same" for s in found)
    assert outcome(db, task_id)[:2] == ("failed", "failed")


# ---- events and Presence ---------------------------------------------------------------------------------------
def test_events_use_existing_kinds_and_no_research_counters(world):
    db, path, ws = world
    files(db, ws)
    task_id = act_task(db, "Rename a.txt to b.txt")
    run(db, path, task_id, Scripted(RENAME, [move, [call("finish", summary="ok")]]))
    found = events(db, task_id)
    assert {k for k, _ in found} <= set(state.EVENT_KINDS)
    assert not {"prediction", "prediction_error", "finding"} & {k for k, _ in found}
    assert all(len(json.dumps(d)) <= 2048 for _, d in found)
    end = found[-1]
    assert end[0] == "completed" and set(end[1]) == {"outcome", "episode", "reason"}


def test_presence_uses_existing_words(world, monkeypatch):
    db, path, ws = world
    files(db, ws)
    seen = []
    real = activity.track

    def spy(act_word, **kw):
        seen.append((act_word, kw["subsystem"], tuple(kw.get("secondary") or ()), kw["purpose"]))
        return real(act_word, **kw)
    monkeypatch.setattr(activity, "track", spy)
    task_id = act_task(db, "Rename a.txt to b.txt")
    run(db, path, task_id, Scripted(RENAME, [move, [call("finish", summary="ok")]]))
    mine = [s for s in seen if s[1] == "nervous"]
    assert {a for a, *_ in mine} >= {"analyzing", "interpreting", "planning", "predicting", "executing", "verifying"}
    assert {a for a, *_ in mine} <= set(aggregator.ACTIVITIES)
    assert {x for _, _, sec, _ in mine for x in sec} <= set(aggregator.SECONDARY)
    assert ("executing", "nervous", ("tool_execution",), "move_path at cli") in mine


def test_model_unavailable_ends_failed(world):
    db, path, ws = world
    files(db, ws)
    task_id = act_task(db, "Rename a.txt to b.txt")
    run(db, path, task_id, Scripted(RENAME, fail_plan="unreachable"))
    assert outcome(db, task_id) == ("failed", "failed", "model_unavailable")


def test_a_read_in_a_60_file_folder_reaches_the_step_prompt_whole(world):
    """N18 defect 1: a 60-file folder and a 1.5 KB file read: what the model is shown next holds the whole text."""
    db, path, ws = world
    for i in range(60):
        (ws / f"f{i:02d}.txt").write_text(f"file {i}\n")
    text = "".join(f"line {i:03d}: the quick brown fox jumps over the lazy dog\n" for i in range(30))[:1500]
    (ws / "notes.txt").write_text(text)
    files(db, ws)
    plan = {"intentions": [{"verb": "discover", "object": "notes.txt", "expect": [],
                            "parameters": {"path": "notes.txt"}}], "goal": []}
    seen = {}

    def look(m):
        body = json.loads([x for x in m if x["role"] == "tool"][-1]["content"])
        seen["percept"] = body["verification"]["percept"]
        return [call("finish", summary="read")]
    task_id = act_task(db, "Read notes.txt")
    run(db, path, task_id, Scripted(plan, [lambda m: [act(0, "read", handle(m, "notes.txt"))], look]))
    shown = seen["percept"]
    assert "".join(t["text"] for t in shown["text"]) == text
    assert shown["digests_not_shown"] >= 60 and "notes.txt" in shown["facts"]["files"]


def test_inert_import():
    """Importing the loop's modules starts no thread or process and opens no socket."""
    code = ("import socket, threading, subprocess\n"
            "def refuse(*a, **k):\n    raise SystemExit('opened: ' + repr(a)[:80])\n"
            "socket.socket.connect = refuse\nsubprocess.Popen.__init__ = refuse\n"
            "before = threading.active_count()\n"
            "import neuroscifi.nervous.loop, neuroscifi.nervous.runner, neuroscifi.nervous.channels\n"
            "import neuroscifi.nervous.report, neuroscifi.nervous.experience, neuroscifi.nervous.routing\n"
            "assert threading.active_count() == before, threading.enumerate()\n"
            "print('inert')\n")
    src = Path(loop.__file__).resolve().parents[2]
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                         env={"PYTHONPATH": str(src), "PATH": "/usr/bin:/bin"})
    assert out.returncode == 0 and out.stdout.strip() == "inert", out.stderr[-2000:]
