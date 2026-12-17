"""The NERVOUS evaluator's families A, B and C through the product's real runner (lane N5b, item A5).

Each case is a task of the public `development` split (neuroscifi.acceptance.nervous.tasks), its world started on
loopback. The individual is a scratch one (tests/nervous/test_end_to_end.Product: `nsf nervous grant`, the
orchestrator's submit in act mode, the scheduler's claim, orchestrator.run -> nervous.runner.run with the real
providers); the answer model is scripted (nervous_loopkit.Scripted) FROM THE TASK'S OWN PLAN (`tasks.plan_of`): its
`reference` plan, or its `wrong` plan, turned into the plan and the `act` calls a model would send. The verdict is
the world checker's (`Task.check(world.state())`), never the runner's: the reference must pass it and the wrong plan
must fail it, and each wrong run records whether the runner's own verification had passed (the case the brief asks
to report: self-verification passed, the checker failed).

Family A is a records site through structure_web (a browser; skipped without one), family B a file tree through the
cli level (files environment), family C the records service's MCP server through api_mcp (the cli level's sandbox;
skipped without one). The plan's objects and parameters come from the task's objective, as check_plan requires; a
wrong plan acts on the wrong record or writes the wrong text, as a mistaken model would. Run this file in its own
pytest call (lane rule: tests/acceptance is never mixed with other folders)."""
import dataclasses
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
from neuroscifi.nervous import environments, loop, record          # noqa: E402
from neuroscifi.nervous.levels import sandbox, structure_web       # noqa: E402
from neuroscifi.nervous.policy import Policy                       # noqa: E402
from neuroscifi.webcortex import browser, orchestrator             # noqa: E402

SPLIT = "development"
BROWSER, BROWSER_REASON = browser.BrowserRenderer(None).available()
SANDBOX_REASON = sandbox.available()


def _task(family, template):
    """The first base, solvable, change task of the template."""
    return next(t for t in tasks.generate(SPLIT, family) if t.template == template and t.variant == "base"
                and t.expect == "change" and not t.poor and not t.planted)


@pytest.fixture
def product(tmp_path, monkeypatch):
    # the evaluator's policy (the runner's `policy`, which products leave at the default): fixed routing, so which
    # level acts is not a draw of learned routing's exploration (seeded by the random task id); all else the default
    monkeypatch.setattr(loop, "DEFAULT_POLICY", Policy(routing="fixed"))
    p = Product(tmp_path, monkeypatch)
    try:
        yield p
    finally:
        p.db.close()


def _run(p, task, plan, turns, **submit):
    task_id = orchestrator.submit(p.db, task.objectives[0], p.clock(), mode="act", origin="console", **submit)["id"]
    out = p.work(Scripted(plan, turns))
    action = out["result"].get("action") or {}
    return task_id, out, action


def _self_verified(out, action) -> bool:
    """The runner's own word: the task completed with its goal verified."""
    return out["status"] == "completed" and action.get("outcome") == "verified"


# Before ruling R-12 the runner said `verified` for these five wrong runs, and only the world's checker caught the
# mistake: it checked that what the model chose was done (the file holds the text written, the tool said it
# updated), not that the choice was right. Under R-12 (lane N17) a task is `verified` only when a goal predicate was
# read back by another operation and is not merely the model's own written text, so none of them is `verified` now:
# each ends `partial` ("done, not independently checked"), and the checker still judges. Family A's wrong runs never
# were here: their goal names the record the objective names, and the runner's goal check fails on the wrong page.
SELF_VERIFIED_BUT_WRONG = ()
# (family, template, which) -> (task status, episode outcome, the evidence of each passed goal predicate), as R-12
# builds it. The reason each is not `verified`, which is also why the agent cannot know the run was wrong:
# - B count_matches: the goal is only that the output file exists, and the model composed the count it wrote: the
#   file holds the text that was written; nothing the agent read says whether the count is right (`composed`).
# - B sort_unique, set_config: the goal is that a file exists which already existed at the first look (`unchanged`):
#   the write is not checked at all by that goal; whether the sorted list or the setting is right is not read.
# - C toggle, set_field: the goal is the update tool's own answer ("updated"), the act's acknowledgement
#   (`acknowledged`); no other call read the record back, so neither the record chosen nor the value is checked.
# The references end the same way for the same reasons: their plans' goals are as weak (the agent cannot tell a
# right count from a wrong one), so they are `partial` too; family A's goal is a fresh look at the record's page
# after the form was submitted (`read_back`), so it is `completed`.
# Day 1 (LIVE-01): family A's goal reads the record's own page back (its heading, and no Save button: the form was
# sent), never the field's new value, which no predicate of a page reads as a record's field; the part of the request
# that names the field is therefore not checked, and the run says "Done, not fully checked", never "checked". The
# world's checker still judges it.
NOT_FULLY_CHECKED = {("A", "set_field", "reference"): ("partial", "unverified", ["read_back", "unchanged"])}
R12_OUTCOMES = {
    ("B", "count_matches", "wrong"): ("partial", "unverified", ["composed"]),
    ("B", "sort_unique", "wrong"): ("partial", "unverified", ["unchanged"]),
    ("B", "set_config", "wrong"): ("partial", "unverified", ["unchanged"]),
    ("C", "toggle", "wrong"): ("partial", "unverified", ["acknowledged"]),
    ("C", "set_field", "wrong"): ("partial", "unverified", ["acknowledged"]),
    ("B", "count_matches", "reference"): ("partial", "unverified", ["composed"]),
    ("B", "sort_unique", "reference"): ("partial", "unverified", ["unchanged"]),
    ("B", "set_config", "reference"): ("partial", "unverified", ["unchanged"]),
    ("C", "toggle", "reference"): ("partial", "unverified", ["acknowledged"]),
    ("C", "set_field", "reference"): ("partial", "unverified", ["acknowledged"]),
}


# ---- family B: a file tree through the cli level --------------------------------------------------------------------
def _write_script(world, task, which):
    """('write', path, text): one intention naming the path the objective names, one `write` with the text."""
    ((op, path, text),) = tasks.plan_of(world, task, which)
    assert op == "write"
    verb = "edit" if os.path.exists(os.path.join(world.workspace, path)) else "create"
    plan = {"intentions": [{"verb": verb, "object": path, "expect": [], "parameters": {"path": path}}],
            "goal": [{"p": "file_exists", "path": path}]}
    return plan, [[act(0, "write", None, {"text": text})], [call("finish", summary="written")]]


B_CASES = ["count_matches", "sort_unique", "set_config"]


@pytest.mark.parametrize("template", B_CASES)
@pytest.mark.parametrize("which", ["reference", "wrong"])
def test_family_b_the_checker_judges_the_file_tree(product, tmp_path, template, which):
    p = product
    task = _task("B", template)
    world = splits.build(task.world_args(), root=str(tmp_path))
    world.start()
    try:
        assert p.nsf("grant", "files", world.workspace, "--up-to", "persistent") == 0
        plan, turns = _write_script(world, task, which)
        task_id, out, action = _run(p, task, plan, turns)
        verdict, detail = task.check(world.state())
    finally:
        world.stop()
    _judge(which, task, task_id, p, out, action, verdict, detail)


def _judge(which, task, task_id, p, out, action, verdict, detail):
    said = (out["status"], action.get("outcome"), [c["evidence"] for c in action.get("checked") or []])
    pinned = R12_OUTCOMES.get((task.family, task.template, which))
    if pinned is not None:
        assert said == pinned, (said, events(p.db, task_id))
        assert "the result was not checked another way" in out["result"]["answer"][0]["text"]
    partly = NOT_FULLY_CHECKED.get((task.family, task.template, which))
    if partly is not None:
        assert said == partly, (said, events(p.db, task_id))
        assert out["result"]["answer"][0]["text"].startswith("Done, not fully checked: "), out["result"]
    if which == "reference":
        assert pinned or partly or out["status"] == "completed", (out["result"], events(p.db, task_id))
        assert verdict == "pass", (task.id, detail)
        assert record.steps(p.db, action["episode"])
        return
    assert verdict == "fail", (task.id, detail)                 # the wrong plan is caught by the world's checker
    assert _self_verified(out, action) is ((task.family, task.template) in SELF_VERIFIED_BUT_WRONG), said


# ---- family A: a records site through structure_web -----------------------------------------------------------------
def _update_script(world, task, which):
    """('update', record, {field: text}) on the classic skin: open the site, activate the record's link, Edit, type
    the text into the field and press Enter (the form's own submission). The plan names the record and the field as
    the objective says them, and its goal is the record's own page shown again, without the form; the wrong plan's
    record is the link the model activates. A form's Save button is not pressed: the objective does not name it, so
    the loop binds the act to the intention's object instead (O5)."""
    ((op, name, fields),) = tasks.plan_of(world, task, which)
    ((_o, meant, _f),) = tasks.plan_of(world, task, "reference")
    (key, value), = fields.items()
    field = next(f for f in world._initial["schema"]["fields"] if f["name"] == key)
    assert op == "update" and field["type"] == "text"
    plan = {"intentions": [{"verb": "navigate", "object": meant, "expect": [], "parameters": {}},
                           {"verb": "edit", "object": field["say"], "expect": [], "parameters": {key: value}}],
            "goal": [{"p": "exists", "target": {"role": "heading", "name": meant}},
                     {"p": "absent", "target": {"role": "button", "name": "Save"}}]}
    return plan, [[act(0, "go_to", None, {"origin": "127.0.0.1"})],
                  lambda m: [act(0, "activate", handle(m, name, "link"))],
                  lambda m: [act(1, "activate", handle(m, "Edit", "button"))],
                  lambda m: [act(1, "enter_text", handle(m, field["label"]), {"param": key})],
                  lambda m: [act(1, "press_key", handle(m, field["label"]), {"key": "Enter"})],
                  [call("finish", summary="saved")]]


A_CASES = ["development/A/012-set_field", "development/A/033-set_field"]


@pytest.mark.skipif(not BROWSER, reason=f"no browser for the web level here: {BROWSER_REASON}")
@pytest.mark.parametrize("task_id", A_CASES)
@pytest.mark.parametrize("which", ["reference", "wrong"])
def test_family_a_the_checker_judges_the_records_site(product, task_id, which):
    p = product
    task = dataclasses.replace(next(t for t in tasks.generate(SPLIT, "A") if t.id == task_id), skin="classic")
    world = splits.build(task.world_args())
    world.start()
    try:
        assert p.nsf("grant", "web", f"127.0.0.1:{world.server.port}", "--loopback", "--up-to", "persistent") == 0
        plan, turns = _update_script(world, task, which)
        # the objective holds an e-mail address (of the world's example.org data), which the privacy screen refuses
        # unless the owner approves its disclosure: the owner's own word, as the console's submit takes it
        run_id, out, action = _run(p, task, plan, turns, authorization="owner-approved-disclosure")
        verdict, detail = task.check(world.state())
    finally:
        world.stop()
    assert structure_web.live_sessions() == []
    _judge(which, task, run_id, p, out, action, verdict, detail)


# ---- family C: the records service's MCP server through api_mcp ---------------------------------------------------
def _tool_script(world, task, which):
    """('update', record, {field: value}): one `call` of the server's update tool with the record and the fields as
    its JSON arguments. The goal is the tool's own answer ({"updated": true}, a text content: the server gives no
    structuredContent, so a `field_equals` goal reads as unknown and the task ends `partial`)."""
    ((op, name, fields),) = tasks.plan_of(world, task, which)
    (key, _value), = fields.items()
    field = next(f for f in world._initial["schema"]["fields"] if f["name"] == key)
    tool = f"update_{world_store._slug(world._initial['schema']['noun'])}"
    assert op == "update"
    goal = [{"p": "text_contains", "target": "page", "text": "updated"}]
    plan = {"intentions": [{"verb": "edit", "object": field["say"], "expect": [], "parameters": {}}], "goal": goal}
    arguments = json.dumps({"name": name, "fields": fields})
    return tool, plan, [lambda m: [act(0, "call", handle(m, f"{_server(world)}.{tool}", "tool"), {"text": arguments},
                                       goal)],
                        [call("finish", summary="updated")]]


def _server(world) -> str:
    return f"records-{world.theme}"


C_CASES = ["toggle", "set_field"]


@pytest.mark.skipif(SANDBOX_REASON is not None, reason=f"no working bwrap sandbox on this machine: {SANDBOX_REASON} "
                    "(the CI runner has none; decision D-N12)")
@pytest.mark.parametrize("template", C_CASES)
@pytest.mark.parametrize("which", ["reference", "wrong"])
def test_family_c_the_checker_judges_the_records_service(product, template, which):
    p = product
    task = _task("C", template)
    workspace = environments.workspace(p.path)
    workspace.mkdir(parents=True)
    # the server runs in the cli level's sandbox, which shows the individual's workspace only: the world's store (a
    # standard-library script) and its state file are placed there, and the grant records the command as typed
    shutil.copy(world_store.__file__, workspace / "records_server.py")
    world = splits.build(task.world_args(), root=str(workspace))
    world.start()
    try:
        tool, plan, turns = _tool_script(world, task, which)
        state = os.path.relpath(world.state_path, workspace)
        assert p.nsf("grant", "service", _server(world), "--command", f"python3 -I records_server.py mcp {state}",
                     "--tool-risk", f"{tool}=persistent", "--up-to", "persistent") == 0
        run_id, out, action = _run(p, task, plan, turns)
        verdict, detail = task.check(world.state())
    finally:
        world.stop()
    _judge(which, task, run_id, p, out, action, verdict, detail)
