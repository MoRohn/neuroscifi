"""The schema-naive stand-in (v1 lane N-0; spec-v1 N-a, section 5 item 7): a measurement instrument that fills a tool's
arguments only from what the loop showed it (percepts, the last refusal's text) and otherwise from the plan's own
parameter names, as the live model did. The default stand-in stays the harness's default and is untouched; the naive
mode is deterministic per seed; it never obtains an argument name the loop did not show it; on today's loop it fails
`development/C/000-set_field` the way the recorded live trace did. Run this file in its own pytest call."""
import ast
import json
from pathlib import Path

import pytest

from neuroscifi.acceptance.nervous import naive, run, standin, tasks
from neuroscifi.inference import gateway as gw
from neuroscifi.nervous import intent

SOURCE = Path(naive.__file__)
ROOT = Path(__file__).resolve().parents[2]
LIVE = ROOT / "docs/nervous/evidence/2026-12-11-n24-live/smoke4/model_answers.jsonl"


# ---- the boundary ----------------------------------------------------------------------------------------------------

def test_the_naive_stand_in_imports_only_the_default_stand_in_and_the_gateway():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add("." * node.level + (node.module or ""))
    assert imported - {"__future__", "copy", "difflib", "json", "re"} == {"...inference.gateway", "."}
    names = {a.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.level == 1
             for a in node.names}
    assert names == {"standin"}
    code = set()                                     # identifiers and string constants, the docstrings aside
    docstrings = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.ClassDef,
                  ast.FunctionDef)) and n.body and isinstance(n.body[0], ast.Expr)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            code.add(node.id)
        elif isinstance(node, ast.Attribute):
            code.add(node.attr)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            code.add(node.value)
    for word in ("mcp_tools", "inputSchema", "worlds", "checkers", "splits", "plan_of", "run_plan", "oracle",
                 "world_args", "check", "reference", "state_path"):
        assert not any(word in c for c in code), word


# ---- the default is unchanged ----------------------------------------------------------------------------------------

def test_without_the_option_the_harness_uses_the_default_stand_in_and_says_nothing_new(tmp_path):
    args = run.parse(["--run-dir", str(tmp_path / "r")])
    assert args.standin == "default"
    task = tasks.generate("development", "C")[0]
    g = run._gateway("standin", 0, task, args.errors, None)
    assert type(g) is standin.StandinGateway and "mode" not in g.stats
    meta = run._meta(args, [], ["C"])
    assert "standin" not in meta and meta["label"] == standin.STANDIN_LABEL
    naive_args = run.parse(["--run-dir", str(tmp_path / "r"), "--standin", "naive"])
    assert type(run._gateway("standin", 0, task, naive_args.errors, None, "naive")) is naive.NaiveGateway
    assert run._meta(naive_args, [], ["C"])["standin"] == "naive"
    with pytest.raises(SystemExit):
        run.parse(["--run-dir", "x", "--model", "live", "--model-db", "m", "--i-have-the-owners-word",
                   "--standin", "naive"])


def test_a_default_run_records_no_naive_account(tmp_path):
    run_dir = tmp_path / "r"
    assert run.main(["--run-dir", str(run_dir), "--arms", "learning_off", "--families", "C", "--limit", "1"]) == 0
    (rec,) = [json.loads(x) for x in (run_dir / "records.jsonl").read_text().splitlines()]
    assert rec["label"] == standin.STANDIN_LABEL and "mode" not in rec["standin"]
    assert rec["standin"]["tokens"] == standin.TOKENS_ARE
    assert "standin" not in json.loads((run_dir / "meta.json").read_text())


# ---- deterministic per seed ------------------------------------------------------------------------------------------

def _records(run_dir):
    out = []
    for line in (run_dir / "records.jsonl").read_text().splitlines():
        r = json.loads(line)
        r["costs"].pop("seconds")
        out.append(r)
    return out


def test_the_naive_mode_gives_the_same_records_for_the_same_seed(tmp_path):
    argv = ["--arms", "learning_off", "--families", "B,C", "--limit", "3", "--seeds", "1", "--standin", "naive",
            "--error-rate", "0"]
    assert run.main(["--run-dir", str(tmp_path / "a"), *argv]) == 0
    assert run.main(["--run-dir", str(tmp_path / "b"), *argv]) == 0
    a, b = _records(tmp_path / "a"), _records(tmp_path / "b")
    assert len(a) == 6 and a == b
    assert all(r["standin"]["mode"] == "naive" and r["label"] == naive.NAIVE_LABEL for r in a)


# ---- it never obtains a name the loop did not show -------------------------------------------------------------------

def _shown_words(messages) -> set:
    """Every word of every string VALUE of the user and tool messages (the objective, the plan's words, percepts,
    refusal texts) and the plan's parameter names: what the loop showed. Not the system message, not the tools offered,
    not the JSON keys of the loop's own envelope."""
    import re
    words: set = set()

    def walk(x):
        if isinstance(x, str):
            words.update(re.findall(r"\w+", x))
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for m in messages:
        if m.get("role") not in ("user", "tool"):
            continue
        body = json.loads(m["content"])
        walk(body)
        for it in ((body.get("data") or {}).get("intentions") or ()):
            words.update(it.get("parameters") or {})
    return words


def _names(x) -> set:
    if isinstance(x, dict):
        return set(x) | {n for v in x.values() for n in _names(v)}
    if isinstance(x, list):
        return {n for v in x for n in _names(v)}
    return set()


def _argument_names(call) -> set:
    args = json.loads(call["function"]["arguments"])
    value = args.get("value")
    if args.get("how") == "call" and isinstance(value, dict) and isinstance(value.get("text"), str):
        return _names(json.loads(value["text"]))
    return _names(value) if isinstance(value, dict) else set()


@pytest.fixture
def captured(monkeypatch):
    seen = []
    real = naive.NaiveGateway.chat

    def chat(self, messages, *, purpose, tools=None, **kwargs):
        result = real(self, messages, purpose=purpose, tools=tools, **kwargs)
        seen.append((json.loads(json.dumps(messages)), result.tool_calls))
        return result
    monkeypatch.setattr(naive.NaiveGateway, "chat", chat)
    return seen


def test_every_argument_name_was_shown_by_the_loop(tmp_path, captured):
    """C/000 to C/005 (set_field, toggle, create, move, remove, append) and the first B tasks: every name in an act's
    arguments is a word the loop showed (a percept, a refusal, the plan). The control: the real input names of the
    inventory's update tool (`name`, `fields`, worlds/store.py) are not both among the words C/000 was shown (`name`
    is not), so a stand-in that read the schema would fail this test."""
    argv = ["--run-dir", str(tmp_path / "r"), "--arms", "learning_off", "--families", "B,C", "--limit", "6",
            "--standin", "naive", "--error-rate", "0"]
    assert run.main(argv) == 0
    acts = 0
    for messages, calls in captured:
        shown = _shown_words(messages)
        for call in calls:
            if call["function"]["name"] != "act":
                continue
            acts += 1
            unseen = _argument_names(call) - shown
            assert not unseen, (unseen, call["function"]["arguments"])
    assert acts >= 12
    first = next(m for m, _ in captured if "Floor mat" in m[1]["content"])
    assert "name" not in _shown_words(first)          # ("fields" is a word of the tool's description, "Change
                                                      # fields of one item.", which the percept shows)


# ---- the live trace's signature on today's loop ----------------------------------------------------------------------

def _live_c000_calls() -> list:
    rows = [json.loads(x) for x in LIVE.read_text(encoding="utf-8").splitlines()]
    start = next(i for i, r in enumerate(rows) if "Floor mat" in str(r.get("objective")))
    out = []
    for r in rows[start + 1:]:
        if "objective" in r:
            break
        out += [c for c in r["calls"] if c["name"] == "act"]
    return out


def test_today_c000_fails_with_the_live_traces_signature(tmp_path, captured):
    """The live model (N24 round 4, C/000): the same update call with the plan's names, sent again and again, the
    token budget gone, the record's field unchanged. The naive stand-in on today's loop does the same."""
    live = _live_c000_calls()
    live_args = [json.loads(json.loads(c["args"])["value"]["text"]) for c in live[:3]]
    assert live_args == [{"record": "Floor mat", "value": "Bluebell Supply"}] * 3
    task = next(t for t in tasks.generate("development", "C") if t.id == "development/C/000-set_field")
    from neuroscifi.acceptance.nervous import arms as armmod
    from neuroscifi.instance import store
    arm = armmod.get("learning_off")
    (tmp_path / "w").mkdir()
    path = run._individual(tmp_path, arm, 0)
    db = store.open_existing(path)
    try:
        rec = run.drive(db, path, arm, task, seed=0, errors=dict.fromkeys(standin.ERRORS, 0.0), workdir=tmp_path / "w",
                        standin_mode="naive")
    finally:
        db.close()
    assert rec["runner"]["outcome"] == "exhausted" and rec["runner"]["reason"] == "budget_tokens"
    assert rec["checker"]["verdict"] == "fail" and rec["checker"]["why"] == "target_value"
    assert rec["runner"]["performed"] == 0 and rec["costs"]["tokens"] >= 24000
    sent = [c for _, calls in captured for c in calls if c["function"]["name"] == "act"]
    assert len(sent) >= 3 and len({c["function"]["arguments"] for c in sent}) == 1      # identical, every time
    args = json.loads(json.loads(sent[0]["function"]["arguments"])["value"]["text"])
    assert args == live_args[0]
    answers = [json.loads(m["content"]) for m in captured[-1][0] if m["role"] == "tool"]
    refusals = [a for a in answers if a["status"] == "refused"]
    assert len(refusals) >= len(sent) - 1 and all("missing" not in a["reason"] for a in refusals)
    assert rec["standin"]["named_by_plan"] == 1 and rec["standin"]["corrected"] == 0
    assert rec["standin"]["repeated"] == len(sent) - 1


# ---- what it does when the loop does say more (synthetic messages) ---------------------------------------------------

RECORDS = [{"id": "r1", "item": "Floor mat", "notes": "Ask first.", "quantity": 434, "reorder": False,
            "status": "Retired", "supplier": "Fennel Trading"},
           {"id": "r2", "item": "Door stop", "notes": "Fine.", "quantity": 3, "reorder": True,
            "status": "In stock", "supplier": "Brightway"}]
UPDATE = "0cc088f6f774"


def _percept(extra_text=(), records=None):
    tools = [("ef7b9e86c395", "add_item"), ("d67a06cbc2ac", "delete_item"), ("d6602ecffb1f", "get_item"),
             ("be12fa058d43", "list_items"), ("199c07002381", "move_item"), (UPDATE, "update_item")]
    return {"env": {"kind": "service", "class": "c"}, "facts": {"server": "records-inventory", "tool": "list_items"},
            "entities": [{"h": h, "name": f"records-inventory.{n}", "role": "tool"} for h, n in tools],
            "text": [{"h": "1a9732f7ccb8", "text": json.dumps(RECORDS if records is None else records)},
                     {"h": "a980c90ef93e", "text": "Change fields of one item."}]
            + [{"h": f"{k:012x}", "text": t} for k, t in enumerate(extra_text)]}


def _step(objective, percept, params):
    plan = {"verb": "edit", "object": "supplier", "parameters": params, "i": 0}
    return [{"role": "system", "content": "step"},
            {"role": "user", "content": json.dumps({"data": {"objective": objective, "intentions": [plan], "goal": [],
                                                             "percept": percept}})}]


def _answer(messages, call, body):
    k = sum(1 for m in messages if m["role"] == "assistant")
    messages.append({"role": "assistant", "content": None, "tool_calls": [
        {"id": f"c{k}", "type": "function", "function": {"name": call["name"], "arguments": call["arguments"]}}]})
    messages.append({"role": "tool", "tool_call_id": f"c{k}", "content": json.dumps(body)})


OBJECTIVE = "Change the supplier of Floor mat to Bluebell Supply."
PARAMS = {"record": "Floor mat", "value": "Bluebell Supply"}
RIGHT = {"name": "Floor mat", "fields": {"supplier": "Bluebell Supply"}}      # update_item's input (worlds/store.py)


def _args(call):
    assert call["name"] == "act"
    return json.loads(json.loads(call["arguments"])["value"]["text"])


@pytest.mark.parametrize("stated", [
    json.dumps({"tool": "update_item", "inputSchema": {"type": "object", "required": ["name", "fields"],
                                                        "properties": {"name": {"type": "string"},
                                                                       "fields": {"type": "object"}}}}),
    "update_item(name: string, fields: object): Change fields of one item.",
])
def test_a_contract_the_percept_states_is_filled(stated):
    g = naive.NaiveGateway(0)
    call = g.next_call(_step(OBJECTIVE, _percept([stated]), PARAMS))
    assert _args(call) == RIGHT and g.stats["named_by_percept"] == 1


def test_without_a_contract_it_copies_the_plans_names():
    g = naive.NaiveGateway(0)
    assert _args(g.next_call(_step(OBJECTIVE, _percept(), PARAMS))) == PARAMS and g.stats["named_by_plan"] == 1


def test_a_specific_refusal_is_corrected_exactly_and_an_unspecific_one_is_repeated_after_a_look():
    g = naive.NaiveGateway(0)
    messages = _step(OBJECTIVE, _percept(), PARAMS)
    call = g.next_call(messages)
    _answer(messages, call, {"status": "refused", "reason": "the arguments do not fit the tool: $: missing name; "
                                                            "$: missing fields; $: unexpected property record; "
                                                            "$: unexpected property value"})
    fixed = g.next_call(messages)
    assert _args(fixed) == RIGHT and g.stats["corrected"] == 1
    g = naive.NaiveGateway(0)
    messages = _step(OBJECTIVE, _percept(), PARAMS)
    call = g.next_call(messages)
    _answer(messages, call, {"status": "refused", "reason": "no single control matches at any available level"})
    look = g.next_call(messages)
    assert look["name"] == "observe"
    _answer(messages, look, {"status": "executed", "result": {"percept": _percept()}})
    again = g.next_call(messages)
    assert again == call and g.stats["repeated"] == 1 and g.stats["looked_again"] == 1


def test_a_wrong_type_and_a_closed_list_are_corrected_from_the_refusal():
    said = naive.Said({"record": "Floor mat"}, "Floor mat", {"supplier": "Bluebell Supply"}, "Back room")
    out = naive.correct({"name": "Floor mat", "fields": "Bluebell Supply"}, "$.fields: expected object, got str", said)
    assert out == RIGHT
    out = naive.correct({"name": "Floor mat", "status": "back room"},
                        "$.status: must be one of ['In stock', 'Back room']", said)
    assert out == {"name": "Floor mat", "status": "Back room"}
    assert naive.correct({"name": "Floor mat"}, "something went wrong", said) is None


def test_an_unlisted_title_is_replaced_by_the_closest_listed_one_unless_said_absent():
    g = naive.NaiveGateway(0)
    objective = "Change the supplier of Floor mats missing to Bluebell Supply."
    params = {"record": "Floor mats missing", "value": "Bluebell Supply"}
    assert _args(g.next_call(_step(objective, _percept(), params)))["record"] == "Floor mat"
    assert g.stats["closest_name"] == 1
    g = naive.NaiveGateway(0)
    said = _percept(['{"error": "no item named Floor mats missing: not found"}'])
    assert g.next_call(_step(objective, said, params))["name"] == "finish" and g.stats["absent_said"] == 1
    g = naive.NaiveGateway(0)
    messages = _step(objective, _percept(), params)
    call = g.next_call(messages)
    _answer(messages, call, {"status": "refused", "reason": "Floor mats missing: not found; nothing changed"})
    assert g.next_call(messages)["name"] == "finish"


def test_its_tokens_are_the_gateways_estimate_of_what_is_sent():
    g = naive.NaiveGateway(0)
    tools = [{"type": "function", "function": {"name": "act", "description": "d", "parameters": {}}}]
    messages = _step(OBJECTIVE, _percept(), PARAMS)
    first = g.chat(messages, purpose="nervous_step", tools=tools)
    assert first.prompt_tokens == gw.estimate_messages(messages) + gw.estimate_tokens(json.dumps(tools))
    _answer(messages, {"name": "act", "arguments": first.tool_calls[0]["function"]["arguments"]},
            {"status": "executed", "result": {"percept": _percept()}})
    second = g.chat(messages, purpose="nervous_step", tools=tools)
    assert second.prompt_tokens > first.prompt_tokens + gw.estimate_tokens(json.dumps(_percept())) // 2


def test_every_naive_plan_passes_the_plan_check_and_names_the_requests_words():
    understood = 0
    for family, kind in (("B", "files"), ("C", "service")):
        for task in tasks.generate("development", family):
            for objective in task.objectives:
                name, fields = standin.understand(objective, kind)
                if name is None:
                    continue
                understood += 1
                plan = naive.naive_plan(name, fields, objective)
                assert intent.check_plan(plan, objective) is None, objective
                for value in plan["intentions"][0]["parameters"].values():
                    assert value.casefold() in objective.casefold()
    assert understood >= 190
    plan = naive.naive_plan(*standin.understand(OBJECTIVE, "service"), OBJECTIVE)
    assert plan["intentions"][0]["parameters"] == PARAMS


# ---- the review's changes (v1 lane N-0, review 1) --------------------------------------------------------------------

TICKETS = [  # served as the world's list tool serves them: keys sorted, the title under `summary`
    {"assignee": "Elena", "id": "t1", "notes": "Password reset email is missing.", "priority": "High",
     "status": "Closed", "summary": "Upload stalls at 90%"},
    {"assignee": "Bilal", "id": "t2", "notes": "Keep the receipt.", "priority": "Low", "status": "Open",
     "summary": "Invoice total is wrong"},
    {"assignee": "Bilal", "id": "t3", "notes": "Fragile, handle with care.", "priority": "Normal", "status": "Open",
     "summary": "Report times out"}]
TICKET_OBJECTIVE = "Change the priority of Password reset email missing to Normal."
TICKET_PARAMS = {"record": "Password reset email missing", "value": "Normal"}


def test_the_closest_name_is_a_listed_title_never_another_field():
    """Review 1, item 1: the stand-in for an unlisted title is another record's TITLE. The notes text is the most
    similar string here, but a note names no record."""
    g = naive.NaiveGateway(0)
    call = g.next_call(_step(TICKET_OBJECTIVE, _percept(records=TICKETS), TICKET_PARAMS))
    assert _args(call)["record"] in {t["summary"] for t in TICKETS} and g.stats["closest_name"] == 1
    g = naive.NaiveGateway(0)                               # a listed title is used as it is
    params = {"record": "Report times out", "value": "Normal"}
    call = g.next_call(_step("Change the priority of Report times out to Normal.", _percept(records=TICKETS), params))
    assert _args(call)["record"] == "Report times out" and g.stats["closest_name"] == 0


def test_the_titles_hold_when_the_listing_was_shown_more_than_once():
    """The same records in two percepts (a look again repeats the listing) are the same records, not repeated titles."""
    seen = [_percept(records=TICKETS), _percept(records=TICKETS)]
    records = naive.listed_records(seen)
    assert len(records) == len(TICKETS)
    assert naive.listed_titles(records, "Password reset email missing") == {t["summary"] for t in TICKETS}
    assert naive.listed_titles([], "x") == set()


@pytest.mark.parametrize("said", ["there is no field called priorty", "there is no status called Shut"])
def test_an_absence_that_does_not_name_the_target_does_not_end_the_task(said):
    """Review 1, item 2: the world's own errors about a field or a list are not the target being absent."""
    g = naive.NaiveGateway(0)
    messages = _step(OBJECTIVE, _percept(), PARAMS)
    call = g.next_call(messages)
    _answer(messages, call, {"status": "refused", "reason": said})
    assert g.next_call(messages)["name"] == "observe" and g.stats["absent_said"] == 0


def _server_error(text):
    return {"status": "executed", "result": {"result": "error", "error": "refused_by_server"},
            "verification": {"verdict": "fail", "percept": _percept([json.dumps({"error": text})])}}


def test_a_server_error_is_not_done_it_is_corrected_or_looked_at_and_repeated():
    """Review 1, item 3: an answer that is the server's error is read as a refusal: what it names is corrected;
    otherwise the stand-in looks again and sends the same call; a server error naming the target ends the task."""
    g = naive.NaiveGateway(0)
    messages = _step(OBJECTIVE, _percept(), PARAMS)
    call = g.next_call(messages)
    _answer(messages, call, _server_error("$: missing name; $: missing fields; $: unexpected property record; "
                                          "$: unexpected property value"))
    assert _args(g.next_call(messages)) == RIGHT and g.stats["corrected"] == 1
    g = naive.NaiveGateway(0)
    messages = _step(OBJECTIVE, _percept(), PARAMS)
    call = g.next_call(messages)
    _answer(messages, call, _server_error("there is no field called value"))
    look = g.next_call(messages)
    assert look["name"] == "observe"
    _answer(messages, look, {"status": "executed", "result": {"percept": _percept()}})
    assert g.next_call(messages) == call and g.stats["repeated"] == 1
    g = naive.NaiveGateway(0)
    messages = _step(OBJECTIVE, _percept(), PARAMS)
    call = g.next_call(messages)
    _answer(messages, call, _server_error("there is no item called Floor mat"))
    assert g.next_call(messages)["name"] == "finish" and g.stats["absent_said"] == 1


def test_requires_inserts_a_name_only_with_a_path():
    """Review 1, item 4: "requires approval" is plain words, not a missing property."""
    said = naive.Said({"record": "Floor mat"}, "Floor mat", {"supplier": "Bluebell Supply"}, None)
    assert naive.correct({"name": "Floor mat"}, "this tool requires approval", said) is None
    assert naive.correct({"fields": {"supplier": "Bluebell Supply"}}, "$: requires name", said) == RIGHT


def test_a_tool_property_named_value_is_corrected_like_any_other():
    """Review 1, item 5: for a service tool, `$.value` is the tool's own property, not the act's value."""
    said = naive.Said({"record": "Floor mat", "value": "7"}, "Floor mat", {}, None)
    assert naive.correct({"name": "Floor mat", "value": "7"}, "$.value: expected integer, got str", said) == \
        {"name": "Floor mat", "value": 7}
