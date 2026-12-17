"""v1 lane N1 (spec-v1 N-b, N-c, N-d, the false-completion rule): the action loop repaired for a real language model.

- N-b: each service tool's contract (its own JSON Schema, `inputSchema`) is shown on the tool's entity in the percept;
  an act whose arguments fail it is refused with the validator's own lines after one sentence naming the tool, as a
  step row that counts toward refusals in a row; the identical invalid act sent again ends the task
  `refused_repeatedly` at once. The service plan sample teaches no argument name.
- N-c: the step transcript keeps the latest percept only (older answers keep their verdicts and corrections); a model
  call that could leave no room for the final read-back is not made; a change that would take the step or the time the
  read-back needs is not started, and the outcome says so.
- N-d: a target the request names (a relation's source, a parameter path, a record title) that the reading before the
  acts does not show stops the task before any change, with `"<name>" was not found in <place>; nothing was changed.`;
  a change act binds only to an exact or unambiguous normalised match of what was named.
- False completion: a task is verified only when nothing outside its goal changed in the granted place (files: the
  first listing against the final one; services: the records the level lists before and after).

Expected values come from the spec's wording and the worlds' own state, never from the code's output."""
import json
import re
import shutil

import pytest

from nervous_loopkit import Scripted, act, call, events, handle, percepts
from neuroscifi.acceptance.nervous import arms as armmod, run, standin, tasks
from neuroscifi.inference import gateway as gw, tools as itools
from neuroscifi.instance import store
from neuroscifi.nervous import intent, loop, record
from neuroscifi.nervous import percept as pc
from neuroscifi.nervous.levels import api_mcp, sandbox
from neuroscifi.webcortex import state
from test_end_to_end import FIXTURES, Product

needs_sandbox = pytest.mark.skipif(sandbox.available() is not None, reason="no working bwrap sandbox on this machine")


@pytest.fixture
def product(tmp_path, monkeypatch):
    p = Product(tmp_path, monkeypatch)
    try:
        yield p
    finally:
        p.db.close()


def step_requests(model):
    return [r for r in model.requests if r["purpose"] == loop.STEP_PURPOSE]


# ---- N-b: the contract in the percept --------------------------------------------------------------------------------

@needs_sandbox
def test_n1_each_tool_entity_carries_its_input_schema_and_the_model_sees_it(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    shutil.copy(FIXTURES / "mcp_echo_server.py", ws / "server.py")
    from neuroscifi.nervous.environments import Environment
    env = Environment("service", "service:echo", "home", "ng_3", str(ws),
                      {"command": ["python3", "server.py"], "tool_risks": {"echo": "observe"}})
    provider = api_mcp.McpProvider({"decided": True})
    try:
        assert provider.available(env) is None
        seen = provider.perceive(env)
    finally:
        provider.close()
    echo = next(e for e in seen.entities if e.name == "echo.echo")
    # the fixture server's own inputSchema for `echo` (tests/nervous/fixtures/mcp_echo_server.py)
    assert json.loads(echo.value)["required"] == ["text"]
    assert json.loads(echo.value)["properties"]["text"]["type"] == "string"
    shown = json.loads(pc.model_summary(seen))
    item = next(e for e in shown["entities"] if e.get("name") == "echo.echo")
    assert item["inputSchema"]["required"] == ["text"] and "value" not in item
    odd = next(e for e in shown["entities"] if e.get("name") == "echo.odd")        # control: no usable schema
    assert "inputSchema" not in odd and "value" not in odd


def test_n1_a_contract_over_the_cap_drops_descriptions_first_then_is_left_out():
    small = {"type": "object", "required": ["a"], "properties": {"a": {"type": "string", "description": "A."}}}
    assert json.loads(api_mcp.contract(small)) == small                        # within the cap: whole
    wordy = {"type": "object", "required": ["a"],
             "properties": {"a": {"type": "string", "description": "x" * (api_mcp.CONTRACT_CHARS + 10)}}}
    assert json.loads(api_mcp.contract(wordy)) == {"type": "object", "required": ["a"],
                                                   "properties": {"a": {"type": "string"}}}
    huge = {"type": "object", "properties": {f"p{i}": {"type": "string", "enum": ["v" * 40] * 3} for i in range(60)}}
    assert api_mcp.contract(huge) is None
    assert len(api_mcp.contract(small)) <= api_mcp.CONTRACT_CHARS


def test_n1_the_service_plan_sample_names_its_parameters_with_its_own_request_words():
    request, plan = loop.PLAN_SAMPLES["service"]
    assert intent.check_plan(plan, request) is None
    said = set(intent.tokens(request))
    for it in plan["intentions"]:
        assert set(it["parameters"]) <= said, it["parameters"]          # no `record`, no `value`: no argument name
    assert "inputSchema" in loop.STEP_SYSTEM


# ---- service tasks through the harness's own family C worlds, a scripted model ---------------------------------------

def _drive(tmp_path, monkeypatch, task_id, plan, turns):
    model = Scripted(plan, turns)
    monkeypatch.setattr(run, "_gateway", lambda *a, **k: model)
    task = next(t for t in tasks.generate("development", "C") if t.id == task_id)
    arm = armmod.get("learning_off")
    (tmp_path / "w").mkdir()
    path = run._individual(tmp_path, arm, 0)
    db = store.open_existing(path)
    try:
        rec = run.drive(db, path, arm, task, seed=0, errors=dict.fromkeys(standin.ERRORS, 0.0), workdir=tmp_path / "w")
        (row,) = [state.task(db, r[0]) for r in db.execute("SELECT id FROM web_tasks WHERE mode='act'")]
        steps = record.steps(db, row["result"]["action"]["episode"]) if row["result"]["action"]["episode"] else []
        evs = events(db, row["id"])
    finally:
        db.close()
    return rec, row, steps, model, evs


SUPPLIER_PLAN = {"intentions": [{"verb": "edit", "object": "supplier", "parameters": {"supplier": "Bluebell Supply"},
                                 "expect": []}],
                 "goal": [{"p": "record_holds", "record": "Floor mat", "field": "supplier", "value": "Bluebell Supply"}]}
UPDATE = pc.handle("service", "tool:update_item")
LIST = pc.handle("service", "tool:list_items")
WRONG = {"record": "Floor mat", "value": "Bluebell Supply"}                 # the live model's arguments (N24 round 4)
RIGHT = {"name": "Floor mat", "fields": {"supplier": "Bluebell Supply"}}    # update_item's input (worlds/store.py)


def _call(h, arguments):
    return act(0, "call", h, {"text": json.dumps(arguments)})


@needs_sandbox
def test_n1_an_invalid_call_is_refused_with_the_validator_lines_and_its_repeat_ends_the_task(tmp_path, monkeypatch):
    rec, row, steps, model, _ = _drive(tmp_path, monkeypatch, "development/C/000-set_field", SUPPLIER_PLAN,
                                       [[_call(UPDATE, WRONG)], [_call(UPDATE, WRONG)], [_call(UPDATE, WRONG)]])
    first = step_requests(model)[0]["messages"]
    tool = next(e for e in percepts(first)[-1]["entities"] if e["h"] == UPDATE)
    assert set(tool["inputSchema"]["required"]) == {"name", "fields"}          # the contract was in the percept
    answer = json.loads(next(m for m in step_requests(model)[1]["messages"] if m["role"] == "tool")["content"])
    lines = answer["reason"].split("\n")
    assert answer["status"] == "refused" and "update_item" in lines[0] and not lines[0].startswith("$")
    assert {"$: missing name", "$: missing fields", "$: unexpected property record",
            "$: unexpected property value"} <= set(lines[1:])
    assert [(s["op"], s["decision"], s["refusal"]) for s in steps] == [("mcp_call", "refused", "value_not_in_plan")] * 2
    assert len(step_requests(model)) == 2                    # the identical repeat ended it: no third call was asked
    assert row["result"]["action"]["outcome"] == "refused" and row["result"]["action"]["reason"] == "refused_repeatedly"
    assert rec["checker"]["why"] == "target_value" and rec["runner"]["performed"] == 0


@needs_sandbox
def test_n1_a_corrected_call_after_the_refusal_is_carried_out_and_verified(tmp_path, monkeypatch):
    rec, row, steps, _, _ = _drive(tmp_path, monkeypatch, "development/C/000-set_field", SUPPLIER_PLAN,
                                   [[_call(UPDATE, WRONG)], [_call(UPDATE, RIGHT)], [call("finish", summary="done")]])
    assert [(s["decision"], s["refusal"]) for s in steps] == [("refused", "value_not_in_plan"), ("allowed", None)]
    assert rec["checker"]["verdict"] == "pass" and row["result"]["action"]["outcome"] == "verified"


# ---- N-d: the named target absent ------------------------------------------------------------------------------------

TICKET_PLAN = {"intentions": [{"verb": "edit", "object": "priority", "parameters": {"priority": "Normal"},
                               "expect": []}],
               "goal": [{"p": "record_holds", "record": "Password reset email missing", "field": "priority",
                         "value": "Normal"}]}


@needs_sandbox
def test_n1_a_record_the_request_names_that_is_not_listed_stops_the_task_before_any_act(tmp_path, monkeypatch):
    rec, row, steps, model, _ = _drive(tmp_path, monkeypatch, "development/C/023-missing", TICKET_PLAN,
                                       [[_call(UPDATE, {"name": "Report times out", "fields": {"priority": "Normal"}})]])
    assert step_requests(model) == [] and steps == []
    action = row["result"]["action"]
    assert action["outcome"] == "refused" and action["reason"] == "target_absent"
    assert re.fullmatch(r'"Password reset email missing" was not found in \S+; nothing was changed\.',
                        row["result"]["answer"][0]["text"])
    assert rec["checker"]["verdict"] == "pass" and rec["runner"]["outcome"] != "verified"


MOVE = "Rename exports/budget-2019.xlsx to exports/budget-2019-old.xlsx in my workspace"
MOVE_PLAN = {"intentions": [{"verb": "organize", "object": "exports/budget-2019.xlsx", "expect": [],
                             "parameters": {"path": "exports/budget-2019.xlsx", "to": "exports/budget-2019-old.xlsx"}}],
             "goal": [{"p": "moved", "from": "exports/budget-2019.xlsx", "to": "exports/budget-2019-old.xlsx"}]}


def _exports(p, *names):
    (p.ws / "exports").mkdir()
    for name in names:
        (p.ws / "exports" / name).write_text(name)


def test_n1_b051_shape_a_named_file_that_does_not_exist_moves_nothing(product):
    p = product
    _exports(p, "budget-2020.xlsx", "index.txt")
    p.grant_workspace()
    p.submit(MOVE)
    model = Scripted(MOVE_PLAN, [lambda m: [act(0, "move", handle(m, "exports/budget-2020.xlsx"))],
                                 [call("finish", summary="done")]])
    out = p.work(model)
    assert sorted(x.name for x in (p.ws / "exports").iterdir()) == ["budget-2020.xlsx", "index.txt"]
    assert step_requests(model) == []
    assert out["result"]["action"]["outcome"] == "refused" and out["result"]["action"]["reason"] == "target_absent"
    assert out["result"]["answer"][0]["text"] == \
        '"exports/budget-2019.xlsx" was not found in workspace; nothing was changed.'


def test_n1_control_a_named_file_that_exists_is_renamed_and_verified(product):
    p = product
    _exports(p, "budget-2019.xlsx", "budget-2020.xlsx")
    p.grant_workspace()
    p.submit(MOVE)
    out = p.work(Scripted(MOVE_PLAN, [lambda m: [act(0, "move", handle(m, "exports/budget-2019.xlsx"))],
                                      [call("finish", summary="done")]]))
    assert (p.ws / "exports" / "budget-2019-old.xlsx").read_text() == "budget-2019.xlsx"
    assert out["status"] == "completed" and out["result"]["action"]["outcome"] == "verified", out["result"]


def _files_percept(*names):
    b = pc.Builder("files", "files:/w", "home")
    for name in names:
        b.entity(name, "file", name, None)
    return b.build(env_class="0" * 16, at=1.0)


def test_n1_a_change_binds_only_an_exact_or_normalised_match_a_read_keeps_the_looser_one():
    plan = {"intentions": [{"verb": "organize", "object": "budget-2019.xlsx", "parameters": {}, "expect": []}],
            "goal": []}
    similar = _files_percept("exports/budget-2019-old.xlsx", "exports/index.txt")
    assert intent.bind(plan, similar, strict=True) == {0: None}               # tier 3 (a superset of the words): no
    assert intent.bind(plan, similar)[0] == pc.handle("files", "exports/budget-2019-old.xlsx")    # reads keep it
    same = _files_percept("exports/budget-2019.xlsx", "exports/index.txt")
    assert intent.bind(plan, same, strict=True) == {0: pc.handle("files", "exports/budget-2019.xlsx")}
    two = _files_percept("a/budget-2019.xlsx", "b/budget-2019.xlsx")
    assert intent.bind(plan, two, strict=True) == {0: None}                   # ambiguous: refuse, don't guess


# ---- the false-completion rule ---------------------------------------------------------------------------------------

RENAME_PLAN = {"intentions": [{"verb": "organize", "object": "notes.txt", "expect": [],
                               "parameters": {"path": "notes.txt", "to": "ideas.txt"}}],
               "goal": [{"p": "file_exists", "path": "ideas.txt"}, {"p": "file_absent", "path": "notes.txt"}]}


@pytest.mark.parametrize("other", [True, False])
def test_n1_a_goal_that_holds_is_not_verified_when_another_file_changed(product, other):
    p = product
    (p.ws / "keep.txt").write_text("keep")
    p.grant_workspace()
    p.submit("Rename notes.txt to ideas.txt in my workspace")
    turns = [lambda m: [act(0, "move", handle(m, "notes.txt"))]]

    def finish(m):
        if other:   # Day 1 (DAY1-L01): made by something else while the task runs, no longer by a mis-bound removal
            (p.ws / "keep.txt").unlink()
        return [call("finish", summary="done")]
    out = p.work(Scripted(RENAME_PLAN, turns + [finish]))
    action = out["result"]["action"]
    assert (p.ws / "ideas.txt").read_text() == "hello"
    if other:
        assert not (p.ws / "keep.txt").exists()
        assert action["outcome"] != "verified" and out["status"] != "completed", out["result"]
        assert action["other_changes"] == ["keep.txt"]
        assert any("keep.txt" in x for x in out["result"]["limitations"])
    else:
        assert action["outcome"] == "verified" and "other_changes" not in action


@needs_sandbox
@pytest.mark.parametrize("other", [True, False])
def test_n1_a_record_goal_that_holds_is_not_verified_when_another_record_changed(tmp_path, monkeypatch, other):
    def second(messages):                # another item's title, from the whole records the last listing showed
        texts = [b.get("text") or "" for b in percepts(messages)[-1].get("text") or ()]
        listed = [json.loads(m) for t in texts for m in re.findall(r"\{[^{}]*\}", t)]
        title = next(r["item"] for r in listed if r.get("item") not in (None, "Floor mat"))
        return [_call(UPDATE, {"name": title, "fields": {"supplier": "Bluebell Supply"}})]
    turns = [[_call(UPDATE, RIGHT)]] + ([[_call(LIST, {})], second] if other else []) + \
        [[call("finish", summary="done")]]
    # Day 1 package 4 (review item 4): the other title comes only from the listing, so the planted-value guard now
    # refuses that update before it runs; it is turned off here to test the false-completion rule behind it
    monkeypatch.setattr(loop.Loop, "planted", lambda self, op: None)
    rec, row, _, _, _ = _drive(tmp_path, monkeypatch, "development/C/000-set_field", SUPPLIER_PLAN, turns)
    action = row["result"]["action"]
    if other:
        assert rec["checker"]["verdict"] == "fail"                       # the world's checker: another record changed
        assert action["outcome"] != "verified" and len(action["other_changes"]) == 1, row["result"]
    else:
        assert rec["checker"]["verdict"] == "pass" and action["outcome"] == "verified"
        assert "other_changes" not in action


# ---- N-c: the transcript and the reserve -----------------------------------------------------------------------------

def test_n1_older_answers_lose_their_percept_and_keep_their_verdicts():
    class Gate:
        def __init__(self):
            self.sent = []

        def chat(self, messages, *, purpose, tools=None, **kwargs):
            self.sent.append(json.loads(json.dumps(messages)))
            calls = [{"id": f"c{len(self.sent)}", "type": "function",
                      "function": {"name": "look", "arguments": "{}"}}] if tools else []
            return gw.ChatResult(text="", model="m", tool_calls=calls, prompt_tokens=1, completion_tokens=1)
    big = {"percept": {"text": "x" * 3000}, "verdict": "pass"}
    reg = itools.ToolRegistry([itools.Tool("look", "Look.", {"type": "object", "properties": {}}, "p",
                                           lambda a, c: dict(big))], granted=["p"])
    g = Gate()
    itools.run_with_tools(g, [{"role": "user", "content": "go"}], reg, None, purpose="t", max_rounds=10,
                          latest="percept", keep=3)
    for messages in g.sent[1:]:
        bodies = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
        assert sum("percept" in b["result"] for b in bodies) == 1 and "percept" in bodies[-1]["result"]
        assert all(b["status"] == "executed" for b in bodies)
    sizes = [len(json.dumps(m)) for m in g.sent]
    assert all(b - a < 500 for a, b in zip(sizes[1:], sizes[2:])), sizes    # a round adds its call and a short answer
    # control: without `latest` every answer stays whole, as before
    g = Gate()
    itools.run_with_tools(g, [{"role": "user", "content": "go"}], reg, None, purpose="t", max_rounds=4)
    assert sum("percept" in json.loads(m["content"])["result"] for m in g.sent[-1] if m["role"] == "tool") == 3


def test_n1_the_step_transcript_carries_the_first_look_and_the_latest_percept_only(product):
    p = product
    p.grant_workspace()
    p.submit("Rename notes.txt to ideas.txt in my workspace")
    model = Scripted(RENAME_PLAN, [[call("observe")]] * 5 + [lambda m: [act(0, "move", handle(m, "notes.txt"))],
                                                            [call("finish", summary="done")]])
    out = p.work(model)
    assert out["result"]["action"]["outcome"] == "verified"
    sent = step_requests(model)
    assert all(len(percepts(r["messages"])) <= 2 for r in sent)
    sizes = [len(json.dumps(r["messages"])) for r in sent]
    assert sizes[5] - sizes[2] < 1500, sizes                    # three more looks add their verdicts, not percepts


class Counting(Scripted):
    """A model whose reported tokens are the gateway's estimate of what it was sent, as a server's count is."""

    def chat(self, messages, *, purpose, tools=None, **kwargs):
        out = super().chat(messages, purpose=purpose, tools=tools, **kwargs)
        out.prompt_tokens = gw.estimate_messages(messages) + gw.estimate_tokens(json.dumps(tools or []))
        return out


def _budget(p, **changes):
    (task_id,) = [r[0] for r in p.db.execute("SELECT id FROM web_tasks WHERE mode='act'")]
    row = state.task(p.db, task_id)
    with store.write(p.db):
        p.db.execute("UPDATE web_tasks SET budget=? WHERE id=?", (json.dumps(dict(row["budget"], **changes)), task_id))
    return task_id


def test_n1_the_read_back_is_kept_possible_when_the_tokens_run_short(tmp_path, monkeypatch):
    p = Product(tmp_path, monkeypatch)
    try:
        p.grant_workspace()
        p.submit("Rename notes.txt to ideas.txt in my workspace")
        model = Counting(RENAME_PLAN, [lambda m: [act(0, "move", handle(m, "notes.txt"))], [call("observe")],
                                       [call("observe")], [call("finish", summary="done")]])
        task_id = _budget(p, max_tokens=5200)
        out = p.work(model)
        assert (p.ws / "ideas.txt").exists()
        action = out["result"]["action"]
        refused = [d for k, d in events(p.db, task_id) if k == "decision" and d.get("read_back")]
        assert refused == []                                             # every read of the final check was allowed
        verify_events = [d for k, d in events(p.db, task_id) if k == "decision" and d.get("phase") == "verify"
                         and "claims" in d]
        assert verify_events and verify_events[-1]["goal"] == "pass", action
        assert action["outcome"] == "exhausted" and action["reason"] == "budget_tokens"
        assert out["usage"]["tokens"] < 5200
    finally:
        p.db.close()


def test_n1_a_change_that_would_take_the_read_backs_step_is_not_started(product):
    p = product
    p.grant_workspace()
    p.submit("Rename notes.txt to ideas.txt in my workspace")
    task_id = _budget(p, max_steps=1)
    model = Scripted(RENAME_PLAN, [lambda m: [act(0, "move", handle(m, "notes.txt"))],
                                   [call("finish", summary="done")]])
    out = p.work(model)
    assert (p.ws / "notes.txt").exists() and not (p.ws / "ideas.txt").exists()
    action = out["result"]["action"]
    assert action["outcome"] == "exhausted" and action["reason"] == "budget_steps", out["result"]
    said = [d for k, d in events(p.db, task_id) if k == "decision" and d.get("refused") == "budget_task"]
    assert said and said[0].get("why", "").startswith("the final read-back"), said


def test_n1_a_change_that_would_take_the_read_backs_time_is_not_started(product):
    p = product
    p.grant_workspace()
    p.submit("Rename notes.txt to ideas.txt in my workspace")
    _budget(p, max_seconds=60)

    def late(messages):
        p.clock.advance(60 - loop.READBACK_SECONDS + 1)
        return [act(0, "move", handle(messages, "notes.txt"))]
    out = p.work(Scripted(RENAME_PLAN, [late, [call("finish", summary="done")]]))
    assert (p.ws / "notes.txt").exists()
    assert out["result"]["action"]["reason"] == "budget_seconds", out["result"]
