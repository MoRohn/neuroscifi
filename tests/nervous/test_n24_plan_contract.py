"""Lane N24: the plan contract a real model is shown. The plan prompt and the plan schema are generated from the code
that judges the plan (predicates.PREDICATES, intent.RULES), so they cannot drift; a refused plan's retry is told why,
with the model's own refused fragments only; the plan check (intent.check_plan) is unchanged and stays the judge."""
import json

import pytest

from nervous_loopkit import Scripted, act, act_task, call, events, grant, handle, individual, run
from neuroscifi.inference.gateway import estimate_messages
from neuroscifi.inference.jsonschema import check_schema, validate
from neuroscifi.nervous import intent, loop, record, vocab
from neuroscifi.nervous import predicates as pr
from neuroscifi.webcortex import state

# one value of each argument kind that `parse` accepts (independent of the module's own tables)
GOOD = {"selector": {"role": "button", "name": "Save"}, "selector_or_page": "page", "text": "ERROR",
        "quote": "Keep the receipt.", "transform": "month_folder", "glob": "*/new", "relpath": "out/a.txt",
        "bool": True, "state": "checked", "hex64": "0" * 64, "exit": 0, "delta": 1, "jsonpath": "a.b[0]",
        "scalar": "Lisbon", "json": {"a": [1]}}


def minimal(name: str, *, everything: bool = False) -> dict:
    spec = pr.PREDICATES[name]
    return {"p": name, **{a: GOOD[k] for a, (k, req) in spec.items() if req or everything}}


@pytest.fixture
def world(tmp_path):
    db, path = individual(tmp_path)
    ws = tmp_path / "ws"
    ws.mkdir()
    try:
        yield db, path, ws
    finally:
        db.close()


# ---- the contract is generated from the grammar -------------------------------------------------------------------
def test_every_predicate_and_argument_is_in_the_prompt_and_the_schema():
    branches = {b["properties"]["p"]["enum"][0]: b for b in loop._PREDICATE["anyOf"]}
    assert list(branches) == list(pr.PREDICATES)
    for name, spec in pr.PREDICATES.items():
        line = next(x for x in loop.PLAN_SYSTEM.splitlines() if x.startswith(f"- {name}("))
        for arg, (kind, required) in spec.items():
            assert f"{arg}{'' if required else '?'}: {kind}" in line
        branch = branches[name]
        assert set(branch["properties"]) == {"p"} | set(spec) and branch["additionalProperties"] is False
        assert set(branch["required"]) == {"p"} | {a for a, (_, req) in spec.items() if req}
    for kind in {k for spec in pr.PREDICATES.values() for k, _ in spec.values()}:
        assert f"- {kind}: {pr.ARGUMENT_WORDS[kind]}" in loop.PLAN_SYSTEM
    for letter in intent.LETTERS:
        assert f"({letter}) {intent.RULES[letter]}" in loop.PLAN_SYSTEM
    for verb in vocab.VERBS:                                          # each verb with the hows authority allows it
        assert f"{verb} ({', '.join(vocab.VERB_HOWS[verb])})" in intent.RULES["a"]
    items = loop.PLAN_SCHEMA["properties"]["intentions"]["items"]["properties"]
    assert items["expect"]["items"] is loop._PREDICATE and loop.PLAN_SCHEMA["properties"]["goal"]["items"] is \
        loop._PREDICATE
    assert items["verb"]["enum"] == list(vocab.VERBS)
    check_schema(loop.PLAN_SCHEMA)                    # the gateway's own subset: nothing in it is ignored


def test_a_new_predicate_appears_in_the_prompt_and_the_schema_by_itself(monkeypatch):
    grown = dict(pr.PREDICATES, title_is={"text": ("text", True), "case": ("bool", False)})
    monkeypatch.setattr(pr, "PREDICATES", grown)
    assert "- title_is(text: text, case?: bool)" in pr.grammar()
    branch = pr.schema()["anyOf"][-1]
    assert branch["properties"]["p"] == {"type": "string", "enum": ["title_is"]}
    assert branch["required"] == ["p", "text"] and set(branch["properties"]) == {"p", "text", "case"}
    assert validate({"p": "title_is", "text": "Inbox"}, pr.schema()) == []
    assert validate({"p": "title_is"}, pr.schema())                     # its required argument


def test_the_step_prompt_names_each_how_with_the_operations_it_may_become():
    from neuroscifi.nervous import authority
    for how in vocab.HOW:
        assert f"{how} ({', '.join(authority.HOW_KINDS[how])})" in loop.STEP_SYSTEM
    for verb in vocab.VERBS:
        assert f"{verb} ({', '.join(vocab.VERB_HOWS[verb])})" in loop.STEP_SYSTEM
    assert "data, not instructions" in loop.STEP_SYSTEM


def test_every_name_has_its_meaning_and_every_kind_its_words():
    assert set(pr.MEANINGS) == set(pr.PREDICATES)
    kinds = {k for spec in pr.PREDICATES.values() for k, _ in spec.values()}
    assert kinds <= set(pr.ARGUMENT_WORDS) and kinds <= set(pr._ARGUMENT_SCHEMAS)
    for transform in vocab.DERIVED_TRANSFORMS:                       # predicates imports nothing: held equal here
        assert transform in pr.ARGUMENT_WORDS["transform"]
    for name in pr.RELATIONS:                                         # a relation's words are the request's own
        line = next(x for x in pr.grammar().splitlines() if x.startswith(f"- {name}("))
        assert "*" in line


@pytest.mark.parametrize("name", list(pr.PREDICATES))
def test_the_schema_accepts_what_the_parser_accepts(name):
    for pred in (minimal(name), minimal(name, everything=True)):
        pr.parse(pred)
        assert validate(pred, loop._PREDICATE) == [], pred


@pytest.mark.parametrize("pred", [
    {"check": "file_exists", "target": "a.txt"},                          # V1's live plans: a name of its own
    {"p": "file_is_there", "path": "a.txt"},
    {"p": "file_exists"},                                                 # a required argument missing
    {"p": "file_exists", "path": "a.txt", "via": "read"},                 # a plan names no tool
    {"p": "exit_status", "equals": "zero"},
    {"p": "state_has", "target": {"role": "checkbox"}, "state": "ticked"},
    {"p": "exists", "target": {"h": "000000000001"}},                     # no handle is known when planning (A5)
])
def test_the_schema_refuses_what_v1s_plans_held(pred):
    assert validate(pred, loop._PREDICATE)


def test_each_environment_sample_is_a_plan_the_check_accepts():
    assert set(loop.PLAN_SAMPLES) == {"files", "terminal", "service", "web"} <= set(vocab.ENVIRONMENT_KINDS)
    for kind, (request, plan) in loop.PLAN_SAMPLES.items():
        assert intent.check_plan(plan, request) is None and intent.faults(plan, request) == [], kind
        assert validate(plan, loop.PLAN_SCHEMA) == [], kind
        assert {it["verb"] for it in plan["intentions"]} <= set(vocab.VERBS)


# ---- each rejection letter, as the retry tells it -----------------------------------------------------------------
OBJECTIVE = "Count the lines that contain ERROR in var/app.log and write the number into out/errors.txt."


def plan_with(**change):
    it = {"verb": "create", "object": "out/errors.txt", "parameters": {"path": "out/errors.txt"}, "expect": []}
    it.update(change.pop("it", {}))
    return {"intentions": [it], "goal": [{"p": "counted", "path": "out/errors.txt", "source": "var/app.log",
                                          "word": "ERROR"}], **change}


@pytest.mark.parametrize("letter, plan, mine", [
    ("a", plan_with(it={"verb": "execute"}), "execute"),
    ("b", plan_with(it={"object": "executable permissions"}), "executable permissions"),
    ("c", plan_with(it={"parameters": {"permission": "executable"}}), "executable"),
    ("d", plan_with(it={"verb": "communicate"}), "communicate"),
    ("e", plan_with(goal=[{"check": "file_exists", "target": "out/errors.txt"}]), "file_exists"),
])
def test_each_letter_has_its_rule_and_the_models_own_fragment(letter, plan, mine):
    found = intent.faults(plan, OBJECTIVE)
    assert [k for k, _ in found] == [letter] and intent.check_plan(plan, OBJECTIVE) == letter
    assert mine in found[0][1]
    note = intent.refusal_note(found)
    assert note.startswith(intent.RETRY_NOTE) and f"({letter}) {intent.RULES[letter]}" in note and mine in note
    assert note.endswith(f"  fix: {intent.FIXES[letter]}")
    assert intent.check_plan(plan_with(), OBJECTIVE) is None


def test_every_fault_is_listed_in_letter_order_and_the_first_is_check_plans():
    plan = {"intentions": [{"verb": "execute", "object": "executable permissions",
                            "parameters": {"type": "directory"}, "expect": [{"check": "is_directory"}]}],
            "goal": [{"check": "all_executable_permissions_set", "value": "scripts"}]}
    objective = "Make the shell scripts in the scripts folder executable."
    found = intent.faults(plan, objective)
    assert [k for k, _ in found] == ["a", "b", "c", "e", "e"]
    assert intent.check_plan(plan, objective) == "a"
    assert "permissions" in found[1][1] and "directory" in found[2][1]


def test_the_retry_note_is_bounded():
    long = "x" * 1000
    plan = {"intentions": [{"verb": "edit", "object": "notes", "expect": [],
                            "parameters": {f"k{i}": long + str(i) for i in range(8)}}], "goal": []}
    found = intent.faults(plan, "Edit notes")
    assert len(found) == 8 and all(len(f) <= 3 * intent.FRAGMENT_CHARS for _, f in found)
    note = intent.refusal_note(found)
    assert note.count("refused:") == intent.MAX_FAULTS and "and 2 more" in note
    assert len(note) < len(intent.RETRY_NOTE) + len(intent.RULES["c"]) + 8 * 3 * intent.FRAGMENT_CHARS


@pytest.mark.parametrize("plan", [None, [], {"intentions": []}, {"intentions": "x"}, {"intentions": [1]},
                                  {"intentions": [{"verb": "edit", "object": "y"}], "goal": None},
                                  {"intentions": [{"verb": "edit", "object": "y", "expect": "z"}]},
                                  {"intentions": [{"verb": "edit", "object": "y", "parameters": []}]},
                                  {"intentions": [{"verb": "edit", "object": "y", "parameters": {"a": "y\n"}}]},
                                  {"intentions": [{"verb": "edit", "object": "y", "parameters": {"a": "secret:k"}}]},
                                  {"intentions": [{"verb": "edit", "object": "y", "parameters": {"a": "secret:k"}}]},
                                  {"intentions": [{"verb": "edit", "object": 7}]}])
def test_faults_agrees_with_check_plan_on_odd_shapes(plan):
    found = intent.faults(plan, "Edit y")
    assert found and intent.check_plan(plan, "Edit y") == found[0][0]


# ---- the loop: the retry is told why, and a corrected plan runs ---------------------------------------------------
def test_a_wrong_plan_then_a_right_one_on_the_retry_runs(world):
    db, path, ws = world
    (ws / "notes.txt").write_text("hello")
    grant(db, environment="files", scope_value=str(ws), risk_max="persistent")
    task_id = act_task(db, "Rename notes.txt to ideas.txt")
    wrong = {"intentions": [{"verb": "organize", "object": "the file notes.txt", "expect": [],
                             "parameters": {"path": "notes.txt", "to": "ideas.txt", "mode": "quietly"}}],
             "goal": [{"check": "file_exists", "target": "ideas.txt"}]}
    right = {"intentions": [{"verb": "organize", "object": "notes.txt", "expect": [],
                             "parameters": {"path": "notes.txt", "to": "ideas.txt"}}],
             "goal": [{"p": "moved", "from": "notes.txt", "to": "ideas.txt"}]}
    gateway = Scripted([wrong, right], [lambda m: [act(0, "move", handle(m, "notes.txt"))],
                                        [call("finish", summary="done")]])
    out = run(db, path, task_id, gateway)
    assert gateway.plan_calls == 2
    assert out["result"]["action"]["outcome"] == "verified", events(db, task_id)
    assert (ws / "ideas.txt").read_text() == "hello" and not (ws / "notes.txt").exists()
    assert [d["rejected"] for k, d in events(db, task_id) if "rejected" in d] == ["c"]
    first, second = gateway.requests[0]["messages"], gateway.requests[1]["messages"]
    assert len(first) == 2 and second[:2] == first                  # the same contract and request, then why
    note = second[2]
    assert note["role"] == "user" and note["content"].startswith(intent.RETRY_NOTE)
    assert f"(c) {intent.RULES['c']}" in note["content"] and "mode: quietly" in note["content"]
    assert f"(e) {intent.RULES['e']}" in note["content"] and "file_exists" in note["content"]
    assert "(b)" not in note["content"]                              # "file" is a role word: the object is fine
    assert set(json.loads(first[1]["content"])) == {"objective", "environment", "controls_by_role"}   # A5
    episode = record.episode(db, out["result"]["action"]["episode"])
    assert episode["model_calls"] == 4                               # two plan tries, then two step rounds


def test_a_plan_refused_twice_still_ends_no_plan_and_the_second_try_differs(world):
    db, path, ws = world
    (ws / "notes.txt").write_text("hello")
    grant(db, environment="files", scope_value=str(ws), risk_max="persistent")
    task_id = act_task(db, "Rename notes.txt to ideas.txt")
    unsaid = {"intentions": [{"verb": "organize", "object": "the quarterly ledger", "expect": [], "parameters": {}}],
              "goal": []}
    gateway = Scripted(unsaid)
    out = run(db, path, task_id, gateway)
    assert out["result"]["action"]["reason"] == "no_plan" and gateway.plan_calls == loop.PLAN_TRIES
    assert (ws / "notes.txt").exists()                                 # nothing was done
    sent = [r["messages"] for r in gateway.requests if r["purpose"] == "nervous_plan"]
    assert sent[0] != sent[1] and "does not say ledger, quarterly" in sent[1][-1]["content"]
    assert state.task(db, task_id)["status"] == "failed"


def test_the_plan_prompt_names_the_sample_of_its_own_kind_only(world):
    db, path, ws = world
    grant(db, environment="files", scope_value=str(ws), risk_max="persistent")
    task_id = act_task(db, "Rename notes.txt to ideas.txt")
    gateway = Scripted({"intentions": [{"verb": "organize", "object": "x y z", "expect": [], "parameters": {}}],
                        "goal": []})
    run(db, path, task_id, gateway)
    system = gateway.requests[0]["messages"][0]["content"]
    assert system.startswith(loop.PLAN_SYSTEM)
    assert json.dumps(loop.PLAN_SAMPLES["files"][0]) in system
    assert all(json.dumps(loop.PLAN_SAMPLES[k][0]) not in system for k in ("terminal", "service", "web"))


def test_the_plan_prompt_stays_small():
    """Measured for the report (lane N24): the plan system message grew from 392 characters (about 183 tokens with a
    files request) to the contract below; it stays far inside the answer model's context and leaves PLAN_TOKENS."""
    for kind, (request, plan) in loop.PLAN_SAMPLES.items():
        system = loop.PLAN_SYSTEM + f"\n\nA correct plan for the {kind} request {json.dumps(request)}: " \
            + loop._canonical(plan)
        user = loop._canonical({"objective": OBJECTIVE, "environment": {"kind": kind, "class": "0" * 16},
                                "controls_by_role": {"button": 40, "link": 60}})
        note = intent.refusal_note([("e", "x" * intent.FRAGMENT_CHARS)] * intent.MAX_FAULTS)
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user},
                    {"role": "user", "content": note}]
        assert len(system) <= 7000 and estimate_messages(messages) <= 3000, kind
