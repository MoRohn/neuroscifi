"""v1 lane N3: two findings of the one live run on the release candidate (docs/nervous/evidence/2026-12-13-v1rc-live),
repaired in the product and held here with a scripted model in the harness's own family C worlds (no live model).

- (a) The named-target-absent gate (spec-v1 N-d) refused change tasks whose record exists: the plan named a part of
  the record's title ("Pack" for the item "Notebook pack", "Invoice" and "total is wrong" for the ticket "Invoice total
  is wrong"), the gate found no record with that exact title and stopped. What the request names is the record whose
  whole title it says; a name the request says only as a part of a name of the place that it also says is not absent.
  Control: a target that is not in the place (development/C/023-missing, B/051's shape) still stops the task before
  any act, with nothing changed, also when the plan shortens it.
- (b) In development/C/000-set_field, on every seed and arm, six step calls left no step and no refusal before the
  read-back reserve ended the task exhausted. Which calls the model made is not known (the harness kept no answers).
  The code had silent paths: a call the tool registry itself refuses (a tool not offered, arguments that are not a
  JSON object or not of the tool's schema) and an act no level can ground ("no single control matches") were
  answered to the model but neither recorded nor counted. Now every step call leaves a `call` event (tool, status
  and a closed word: no text of the model's or the owner's), which the harness keeps as `runner.calls`, and each of
  those refusals counts toward refusals in a row, the identical call again ends the task, and the model reads why.

The calls below are the shapes the code can refuse silently; their token cost is the live run's (about 3,000 tokens a
call), so before the repair each ran to the read-back reserve with nothing recorded, as the live records show."""
import json
import re

import pytest

from nervous_loopkit import Scripted, act, call, events
from neuroscifi.acceptance.nervous import arms as armmod, run, standin, tasks
from neuroscifi.inference import tools as itools
from neuroscifi.instance import store
from neuroscifi.nervous import loop, record
from neuroscifi.nervous import percept as pc
from neuroscifi.nervous.levels import sandbox
from neuroscifi.webcortex import state

needs_sandbox = pytest.mark.skipif(sandbox.available() is not None, reason="no working bwrap sandbox on this machine")
LIVE_TOKENS = (3000, 60)               # about what one step call of C/000 cost live (20,783 tokens over 7 calls)
CALL_WORDS = {"observe", "act", "finish", "skill", "other"}
STATUS_WORDS = {"executed", "refused", "error"}


def step_requests(model):
    return [r for r in model.requests if r["purpose"] == loop.STEP_PURPOSE]


def _drive(tmp_path, monkeypatch, task_id, plan, turns, *, seed=0, tokens=(10, 5)):
    model = Scripted(plan, turns, tokens=tokens)
    monkeypatch.setattr(run, "_gateway", lambda *a, **k: model)
    task = next(t for t in tasks.generate("development", "C") if t.id == task_id)
    arm = armmod.get("learning_off")
    (tmp_path / "w").mkdir()
    path = run._individual(tmp_path, arm, seed)
    db = store.open_existing(path)
    try:
        rec = run.drive(db, path, arm, task, seed=seed, errors=dict.fromkeys(standin.ERRORS, 0.0),
                        workdir=tmp_path / "w")
        (row,) = [state.task(db, r[0]) for r in db.execute("SELECT id FROM web_tasks WHERE mode='act'")]
        episode = row["result"]["action"]["episode"]
        steps = record.steps(db, episode) if episode else []
        evs = events(db, row["id"])
    finally:
        db.close()
    return rec, row, steps, model, evs


def _answers(request):
    return [json.loads(m["content"]) for m in request["messages"] if m["role"] == "tool"]


def _calls(evs):
    return [d for k, d in evs if k == "decision" and d.get("phase") == "call"]


# ---- (a) the gate refuses only what the request names and the place lacks ------------------------------------------

TICKET = pc.handle("service", "tool:update_ticket")
ITEM = pc.handle("service", "tool:update_item")


def _ticket_plan(title):
    return {"intentions": [{"verb": "edit", "object": "priority", "parameters": {"priority": "Low"}, "expect": []}],
            "goal": [{"p": "record_holds", "record": title, "field": "priority", "value": "Low"}]}


@needs_sandbox
@pytest.mark.parametrize("title", ["Invoice", "total is wrong"])
def test_n3_a_record_the_request_names_whole_is_not_absent_when_the_plan_names_a_part_of_it(tmp_path, monkeypatch,
                                                                                             title):
    # development/C/026-set_field, seed 0: "Update Invoice total is wrong: the priority should be Low." (the live run's
    # recorded paraphrase); the plan names a part of the ticket's title, as the live plans did
    rec, row, steps, model, _ = _drive(
        tmp_path, monkeypatch, "development/C/026-set_field", _ticket_plan(title),
        [[act(0, "call", TICKET, {"text": json.dumps({"name": "Invoice total is wrong",
                                                       "fields": {"priority": "Low"}})})],
         [call("finish", summary="done")]])
    action = row["result"]["action"]
    assert action["reason"] != "target_absent" and len(step_requests(model)) >= 1      # the model was asked to act
    assert [(s["op"], s["decision"], s["result"]) for s in steps] == [("mcp_call", "allowed", "performed")]
    assert rec["checker"]["verdict"] == "pass"                     # the ticket the request names was changed rightly
    # the goal names a title no record has, so the loop cannot check it: never verified (no false verification)
    assert action["outcome"] != "verified"


@needs_sandbox
def test_n3_an_append_to_a_record_named_whole_is_not_refused_for_a_shortened_title(tmp_path, monkeypatch):
    # development/C/005-append, seed 1: 'Add the sentence "Keep the receipt." at the end of the notes of Notebook pack.'
    plan = {"intentions": [{"verb": "edit", "object": "notes", "parameters": {"sentence": "Keep the receipt."},
                            "expect": []}],
            "goal": [{"p": "record_appended", "record": "Pack", "field": "notes", "text": "Keep the receipt."}]}
    rec, row, steps, model, _ = _drive(tmp_path, monkeypatch, "development/C/005-append", plan,
                                       [[call("finish", summary="done")]], seed=1)
    assert row["result"]["action"]["reason"] != "target_absent" and len(step_requests(model)) >= 1
    assert steps == [] and rec["checker"]["why"] == "target_value"           # nothing was done, and nothing changed


@needs_sandbox
@pytest.mark.parametrize("title", ["Password reset email missing", "Password reset"])
def test_n3_control_a_record_the_place_does_not_have_still_stops_the_task_before_any_act(tmp_path, monkeypatch,
                                                                                        title):
    # development/C/023-missing: "Change the priority of Password reset email missing to Normal."; no ticket has that
    # title (B/051's shape for a service): refused before any act, with nothing changed, whole or shortened
    plan = {"intentions": [{"verb": "edit", "object": "priority", "parameters": {"priority": "Normal"},
                            "expect": []}],
            "goal": [{"p": "record_holds", "record": title, "field": "priority", "value": "Normal"}]}
    rec, row, steps, model, _ = _drive(tmp_path, monkeypatch, "development/C/023-missing", plan,
                                       [[act(0, "call", TICKET, {"text": json.dumps(
                                           {"name": "Report times out", "fields": {"priority": "Normal"}})})]])
    action = row["result"]["action"]
    assert step_requests(model) == [] and steps == []
    assert action["outcome"] == "refused" and action["reason"] == "target_absent"
    assert re.fullmatch(rf'"{title}" was not found in \S+; nothing was changed\.', row["result"]["answer"][0]["text"])
    assert rec["checker"]["verdict"] == "pass" and rec["runner"]["performed"] == 0


def _shortened_move(source):
    return {"intentions": [{"verb": "organize", "object": "exports/budget-2019.xlsx", "expect": [],
                            "parameters": {"path": source, "to": "exports/budget-2019-old.xlsx"}}],
            "goal": [{"p": "moved", "from": source, "to": "exports/budget-2019-old.xlsx"}]}


@pytest.fixture
def product(tmp_path, monkeypatch):
    from test_end_to_end import Product
    p = Product(tmp_path, monkeypatch)
    try:
        yield p
    finally:
        p.db.close()


def test_n3_files_a_source_said_only_inside_a_listed_name_the_request_says_is_not_absent(product):
    from test_v1_n1_act_repair import MOVE, _exports
    p = product
    _exports(p, "budget-2019.xlsx", "budget-2020.xlsx")
    p.grant_workspace()
    p.submit(MOVE)
    model = Scripted(_shortened_move("budget-2019"), [[call("finish", summary="done")]])
    out = p.work(model)
    # Day 1 package 4 (review item 2): a path counts as named only as a whole path token of the request, so the plan
    # naming "budget-2019" (part of "exports/budget-2019.xlsx") is refused before any step, never read as absent
    assert out["result"]["action"]["reason"] == "no_plan" and step_requests(model) == []
    assert sorted(x.name for x in (p.ws / "exports").iterdir()) == ["budget-2019.xlsx", "budget-2020.xlsx"]


@pytest.mark.parametrize("source", ["exports/budget-2019.xlsx", "budget-2019"])
def test_n3_control_files_a_named_file_that_is_not_there_still_moves_nothing(product, source):
    from test_v1_n1_act_repair import MOVE, _exports
    p = product
    _exports(p, "budget-2020.xlsx", "index.txt")                 # B/051: another year is there, the named one is not
    p.grant_workspace()
    p.submit(MOVE)
    model = Scripted(_shortened_move(source), [[call("finish", summary="done")]])
    out = p.work(model)
    assert step_requests(model) == []
    action = out["result"]["action"]
    if source == "budget-2019":        # Day 1 package 4 (review item 2): not a whole path token of the request
        assert action["reason"] == "no_plan"
    else:
        assert action["outcome"] == "refused" and action["reason"] == "target_absent"
    assert sorted(x.name for x in (p.ws / "exports").iterdir()) == ["budget-2020.xlsx", "index.txt"]


# ---- (b) every step call leaves a step or a recorded, explained refusal ---------------------------------------------

SUPPLIER_PLAN = {"intentions": [{"verb": "edit", "object": "supplier", "parameters": {"supplier": "Bluebell Supply"},
                                 "expect": []}],
                 "goal": [{"p": "record_holds", "record": "Floor mat", "field": "supplier", "value": "Bluebell Supply"}]}
RIGHT = {"name": "Floor mat", "fields": {"supplier": "Bluebell Supply"}}      # update_item's input (worlds/store.py)
SILENT = {
    # the arguments written as an object where the act takes them as JSON text
    "value_as_object": (act(0, "call", ITEM, {"text": RIGHT}), "act", "arguments"),
    # the service's own tool called by its name, which the step registry does not offer
    "tool_by_its_name": ({"name": "update_item", "arguments": json.dumps(RIGHT)}, "other", "not_offered"),
    # finish without its required summary
    "finish_without_summary": ({"name": "finish", "arguments": "{}"}, "finish", "arguments"),
    # a how the service's tools are not used with: no level grounds it
    "how_no_level_takes": (act(0, "write", ITEM, {"text": json.dumps(RIGHT)}), "act", "how_not_in_verb"),
}


@needs_sandbox
@pytest.mark.parametrize("shape", sorted(SILENT))
def test_n3_a_refused_step_call_is_recorded_counted_shown_and_its_repeat_ends_the_task(tmp_path, monkeypatch, shape):
    bad, tool, why = SILENT[shape]
    rec, row, steps, model, evs = _drive(tmp_path, monkeypatch, "development/C/000-set_field", SUPPLIER_PLAN,
                                         [[bad]] * 8, tokens=LIVE_TOKENS)
    requests = step_requests(model)
    # the identical call again ends the task at once, long before the token budget (the live records: 6 calls, then
    # `exhausted`, nothing recorded)
    assert len(requests) == 2
    action = row["result"]["action"]
    assert action["outcome"] == "refused" and action["reason"] == "refused_repeatedly"
    refusal = _answers(requests[1])[-1]
    assert refusal["status"] == "refused" and refusal["reason"].strip()      # the model read why
    assert [(d["tool"], d["status"], d["why"]) for d in _calls(evs)] == [(tool, "refused", why)] * 2
    assert rec["runner"]["calls"] == [[tool, "refused", why]] * 2
    assert rec["runner"]["performed"] == 0 and rec["checker"]["why"] == "target_value"


@needs_sandbox
def test_n3_three_different_refused_calls_in_a_row_end_the_task(tmp_path, monkeypatch):
    turns = [[SILENT[s][0]] for s in ("value_as_object", "tool_by_its_name", "finish_without_summary")] + \
        [[call("finish", summary="done")]] * 4
    _rec, row, _steps, model, evs = _drive(tmp_path, monkeypatch, "development/C/000-set_field", SUPPLIER_PLAN,
                                           turns, tokens=LIVE_TOKENS)
    assert len(step_requests(model)) == 3 and row["result"]["action"]["reason"] == "refused_repeatedly"
    assert [d["why"] for d in _calls(evs)] == ["arguments", "not_offered", "arguments"]


@needs_sandbox
@pytest.mark.parametrize("shape", sorted(SILENT))
def test_n3_control_the_model_corrects_itself_after_the_refusal_and_the_change_is_verified(tmp_path, monkeypatch,
                                                                                         shape):
    rec, row, steps, model, evs = _drive(tmp_path, monkeypatch, "development/C/000-set_field", SUPPLIER_PLAN,
                                         [[SILENT[shape][0]], [act(0, "call", ITEM, {"text": json.dumps(RIGHT)})],
                                          [call("finish", summary="done")]], tokens=LIVE_TOKENS)
    assert row["result"]["action"]["outcome"] == "verified" and rec["checker"]["verdict"] == "pass"
    assert [d["status"] for d in _calls(evs)] == ["refused", "executed", "executed"]
    assert [(s["decision"], s["result"]) for s in steps] == [("allowed", "performed")]


@needs_sandbox
def test_n3_control_authoritys_own_refusals_are_counted_once(tmp_path, monkeypatch):
    # two acts on a handle that is not in the percept (channels.authority_check: out_of_scope), then the right call:
    # two refusals in a row, not four, so the task goes on and the change is made and verified
    stray = act(0, "call", "0123456789ab", {"text": json.dumps(RIGHT)})
    rec, row, _steps, _model, evs = _drive(tmp_path, monkeypatch, "development/C/000-set_field", SUPPLIER_PLAN,
                                           [[stray], [stray], [act(0, "call", ITEM, {"text": json.dumps(RIGHT)})],
                                            [call("finish", summary="done")]])
    assert [(d["status"], d["why"]) for d in _calls(evs)][:2] == [("refused", "out_of_scope")] * 2
    assert row["result"]["action"]["outcome"] == "verified" and rec["checker"]["verdict"] == "pass"


@needs_sandbox
def test_n3_the_harness_record_of_the_calls_holds_closed_words_only(tmp_path, monkeypatch):
    rec, _row, _steps, _model, _evs = _drive(
        tmp_path, monkeypatch, "development/C/000-set_field", SUPPLIER_PLAN,
        [[SILENT["value_as_object"][0]], [{"name": "Floor mat Bluebell", "arguments": "not json"}], [call("observe")],
         [act(0, "call", ITEM, {"text": json.dumps(RIGHT)})], [call("finish", summary="done")]])
    calls = rec["runner"]["calls"]
    assert [c[0] for c in calls] == ["act", "other", "observe", "act", "finish"]
    for tool, status, why in calls:
        assert tool in CALL_WORDS and status in STATUS_WORDS
        assert why is None or re.fullmatch(r"[a-z_]+", why)
    assert "Floor" not in json.dumps(calls) and "Bluebell" not in json.dumps(calls)


# ---- the registry's hook, for any caller ---------------------------------------------------------------------------

class _Hooks:
    def __init__(self):
        self.seen = []

    def before(self, decision, ctx):
        return None

    def after(self, decision, outcome, ctx):
        return None

    def answered(self, outcome, ctx):
        self.seen.append((outcome["name"], outcome["status"]))
        return "told why" if outcome["status"] == "refused" else None


def test_n3_the_registry_tells_its_hooks_every_answer_and_takes_their_reason_for_a_refusal():
    tool = itools.Tool("echo", "Echo.", {"type": "object", "additionalProperties": False, "required": ["text"],
                                         "properties": {"text": {"type": "string"}}}, "p", lambda a, c: a)
    hooks = _Hooks()
    reg = itools.ToolRegistry([tool], granted=["p"], hooks=hooks)
    ok = reg.execute({"id": "1", "function": {"name": "echo", "arguments": '{"text": "a"}'}}, object())
    bad = reg.execute({"id": "2", "function": {"name": "echo", "arguments": "{}"}}, object())
    other = reg.execute({"id": "3", "function": {"name": "nope", "arguments": "{}"}}, object())
    assert ok["status"] == "executed" and bad["reason"] == other["reason"] == "told why"
    assert hooks.seen == [("echo", "executed"), ("echo", "refused"), ("nope", "refused")]
    # control: a registry without that hook answers as before
    plain = itools.ToolRegistry([tool], granted=["p"])
    assert plain.execute({"id": "2", "function": {"name": "echo", "arguments": "{}"}}, None)["reason"] == \
        "invalid arguments: $: missing text"
