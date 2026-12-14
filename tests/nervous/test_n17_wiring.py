"""The wiring lane N17: the runner's Setup by name (R1), ruling R-12 (verification honesty), the organs' call sites in
the loop (B), the mesh wiring (C) and the smaller seams (D). The scripted gateway stands in for the answer model; the
fake web levels of nervous_loopkit stand in for a browser unless a test says otherwise."""
import json

import pytest

from nervous_loopkit import (T0, Scripted, World, act, act_task, call, events, fake_web, grant, handle, individual,
                             run)
from neuroscifi.nervous import explain, loop, record, report, skills, verify, vocab, words
from neuroscifi.nervous import percept as pc
from neuroscifi.webcortex import state

NAME = {"intentions": [{"verb": "edit", "object": "your name", "expect": [], "parameters": {"name": "Ada"}}],
        "goal": [{"p": "value_equals", "target": {"role": "textbox"}, "value": "Ada"}]}


@pytest.fixture
def world(tmp_path):
    db, path = individual(tmp_path)
    try:
        yield db, path, tmp_path
    finally:
        db.close()


def web(db, w, **spec):
    return grant(db, environment="web", scope_value=w.domain, loopback=True, risk_max="persistent", **spec)


def fill(value):
    return lambda m: [act(0, "enter_text", handle(m, "Your name"), value)]


# ---- R1: the runner names Setup's fields ---------------------------------------------------------------------------
def test_r1_the_runner_gives_the_loop_its_skipped_levels_and_never_turns_trials_on(world, monkeypatch):
    """The skills lane inserted `trial_in_use` before `skipped` in Setup; the runner passed `skipped` by position, so
    the skipped levels became `trial_in_use` (truthy: eligible skills offered as tools) and B2's reason was lost."""
    db, path, _tmp = world
    seen = []
    real = loop.Loop

    class Spy(real):
        def __init__(self, setup):
            seen.append(setup)
            super().__init__(setup)
    monkeypatch.setattr(loop, "Loop", Spy)
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    run(db, path, task_id, Scripted(NAME, [fill({"param": "name"}), [call("finish", summary="ok")]]),
        factories=fake_web(w))
    (setup,) = seen
    assert setup.trial_in_use is False and isinstance(setup.skipped, dict) and setup.secrets == {}


# ---- A: ruling R-12 ------------------------------------------------------------------------------------------------
def test_r12_the_owners_value_read_back_on_a_fresh_look_is_verified(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    out = run(db, path, task_id, Scripted(NAME, [fill({"param": "name"}), [call("finish", summary="ok")]]),
              factories=fake_web(w))
    action = out["result"]["action"]
    assert (out["status"], action["outcome"], action["channel"]) == ("completed", "verified", "independent")
    assert action["checked"] == [{"p": "value_equals", "subject": "textbox", "value": "Ada", "evidence": "read_back"}]
    assert action["independent"] is True
    assert any("textbox shows “Ada” when read back after the action" in x for x in out["result"]["limitations"])


def test_r12_text_the_model_composed_and_wrote_is_done_not_independently_checked(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name")
    plan = {"intentions": [{"verb": "edit", "object": "your name", "expect": [], "parameters": {}}],
            "goal": [{"p": "value_equals", "target": {"role": "textbox"}, "value": "Bob"}]}
    out = run(db, path, task_id, Scripted(plan, [fill({"text": "Bob"}), [call("finish", summary="ok")]]),
              factories=fake_web(w))
    action = out["result"]["action"]
    assert (out["status"], action["outcome"], action["channel"]) == ("partial", "unverified", "same_channel")
    assert [c["evidence"] for c in action["checked"]] == ["composed"]
    assert out["result"]["answer"][0]["text"].startswith("Your Neuro agent acted on the request; the result was not "
                                                         "checked another way: Fill in your name")    # v1 N2
    assert vocab.TASK_STATUS_OF[action["outcome"]] == out["status"]
    episode = record.episode(db, action["episode"])
    assert (episode["outcome"], episode["channel"], episode["reason"]) == ("unverified", "same_channel", None)
    # never a skill's source: the skills lane takes verified, independently checked episodes only
    assert skills.candidates(db, episode["intent_class"], episode["env_class"], 1) == []
    _rows, lines = explain.explain(db, task_id, 0.0)
    assert any(line.startswith("Outcome: acted, not checked another way") for line in lines), lines     # v1 N2
    assert "What the final check read: textbox shows “Bob” and holds the text that was written; whether that text " \
           "is right was not checked." in lines


def test_r12_a_goal_that_held_at_the_first_look_proves_nothing(world):
    db, path, _tmp = world
    w = World()
    w.value = "Ada"
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    out = run(db, path, task_id, Scripted(NAME, [fill({"param": "name"}), [call("finish", summary="ok")]]),
              factories=fake_web(w))
    assert out["status"] == "partial" and [c["evidence"] for c in out["result"]["action"]["checked"]] == ["unchanged"]
    verdicts = [d for k, d in events(db, task_id) if k == "decision" and d.get("phase") == "verify"]
    assert verdicts[-1]["evidence"] == ["unchanged"] and verdicts[-1]["channel"] == "same_channel"


def _service(*, answer=None, tools=("get_note", "update_note")):
    b = pc.Builder("service", "service:ng_1", "home")
    b.fact("server", "notes")
    for name in tools:
        b.affordance(b.entity(f"tool:{name}", "tool", f"notes.{name}", None), ["edit"], ["api"])
        b.block(f"tool:{name}#description", f"The {name} tool, which reads or writes")
    if answer is not None:
        b.fact("tool", "update_note")
        b.fact("result", answer)
        b.entity("result:title", "field", "title", str(answer.get("title")))
        b.block("result#0", json.dumps(answer))
    return b.build(env_class="0" * 16, at=0.0)


def test_r12_evidence_of_a_tool_answer():
    after = _service(answer={"updated": True, "title": "Milk"})
    updated = {"p": "text_contains", "target": "page", "text": "updated"}
    titled = {"p": "field_equals", "path": "title", "value": "Milk"}
    # the changing call's own answer: acknowledged; the same answer from a read made after a change: read back
    assert verify.evidence(updated, after, answer_read=False) == "acknowledged"
    assert verify.evidence(titled, after, answer_read=False) == "acknowledged"
    assert verify.evidence(titled, after, answer_read=True, objective="Set the title to Milk") == "read_back"
    # ... unless the model composed the value and the owner never said it
    assert verify.evidence(titled, after, answer_read=True, objective="Set the title",
                           written={"paths": set(), "texts": ['{"title": "Milk"}']}) == "composed"
    # the tools' descriptions are a fresh read of the server, not the call's answer
    view = verify.without_answer(after)
    assert [b.text for b in view.text] == ["The get_note tool, which reads or writes",
                                           "The update_note tool, which reads or writes"]
    assert "result" not in view.facts and not [e for e in view.entities if e.role == "field"]
    # text the server always shows (a description) was there at the first look: it proves nothing
    static = {"p": "text_contains", "target": "page", "text": "reads or writes"}
    assert verify.evidence(static, after, first=_service()) == "unchanged"


def test_r12_reads_and_channels():
    from neuroscifi.nervous.environments import Environment
    from neuroscifi.nervous.levels import Operation
    env = Environment("service", "service:ng_1", "home", "ng_1", None, {"tool_risks": {"notes.get": "observe"}})
    read = Operation("mcp_call", "api", "edit", "call", 0, (), {"tool": "notes.get"})
    write = Operation("mcp_call", "api", "edit", "call", 0, (), {"tool": "notes.update"})
    assert verify.reads(read, env) and not verify.reads(write, env)
    assert verify.channel_for(write, [], env, {"api"}).channel == "same_channel"


def test_r12_report_words_and_mapping():
    rep = report.build(objective="Sort the list", outcome="unverified", channel="same_channel", episode=None, steps=1,
                       levels=["cli"], checked=[{"p": "file_exists", "subject": "names.txt", "value": None,
                                                 "evidence": "composed"}], unchecked=True)
    assert rep["answer"][0]["text"] == ("Your Neuro agent acted on the request; the result was not checked another "
                                        "way: Sort the list.")                                      # v1 N2
    assert "What the final check read: the file names.txt exists and holds the text that was written; whether that " \
           "text is right was not checked." in rep["limitations"]
    assert rep["action"]["independent"] is False
    with pytest.raises(ValueError):
        report.build(objective="x", outcome="verified", channel="independent", episode=None, steps=1, levels=[],
                     unchecked=True)
    assert set(words.EVIDENCE_WORDS) == set(vocab.EVIDENCE)
    assert set(words.CHECK_WORDS) == set(__import__("neuroscifi.nervous.predicates", fromlist=["x"]).PREDICATES)


def test_r12_the_status_mapping_is_partial_for_an_unchecked_goal(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name")
    plan = {"intentions": [{"verb": "edit", "object": "your name", "expect": [], "parameters": {}}],
            "goal": [{"p": "value_equals", "target": {"role": "textbox"}, "value": "Bob"}]}
    run(db, path, task_id, Scripted(plan, [fill({"text": "Bob"}), [call("finish", summary="ok")]]),
        factories=fake_web(w))
    task = state.task(db, task_id)
    assert task["status"] == "partial" and task["error"] is None
    assert [k for k, _ in events(db, task_id)][-1] == "partial"


# ---- B: the organs' call sites in the loop -------------------------------------------------------------------------
def _step_requests(gateway):
    return [r for r in gateway.requests if r["purpose"] == loop.STEP_PURPOSE]


def _tool_answers(messages):
    return [json.loads(m["content"]).get("verification") or {} for m in messages if m["role"] == "tool"]


def test_b1_what_a_step_changed_reaches_the_next_step_and_a_task_reaches_the_next_task(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    first = act_task(db, "Fill in your name with Ada")
    gateway = Scripted(NAME, [fill({"param": "name"}), [call("finish", summary="ok")]])
    run(db, path, first, gateway, factories=fake_web(w))
    (answer,) = _tool_answers(_step_requests(gateway)[1]["messages"])
    assert answer["changed"] == ["the textbox 'Your name' now reads 'Ada'"] and answer["situation"] == "as_expected"
    # a later task of the same kind and verbs sees the first one told, in its step prompt and never in its plan prompt
    w.value = ""
    later = act_task(db, "Fill in your name with Ada")
    again = Scripted(NAME, [fill({"param": "name"}), [call("finish", summary="ok")]])
    run(db, path, later, again, factories=fake_web(w))
    (plan,) = [r for r in again.requests if r["purpose"] == loop.PLAN_PURPOSE]
    assert "narratives" not in json.dumps(plan["messages"])
    told = _step_requests(again)[0]["messages"][1]["content"]
    # S2 (ruling R-16): a narrative names what changed and never says a value; it comes only from the same grant's
    # episodes, and reflection.narratives gives nothing without a grant id (the loop lane passes self.env.grant_id;
    # then "the textbox 'Your name' changed" and '"outcome":"verified"' are told here)
    assert '"narratives"' in told and "now reads 'Ada'" not in told
    assert len(loop._canonical(loop.bounded_narratives([{"story": ["x" * 400] * 12}] * 3))) <= loop.NARRATIVE_ROOM


def _strict(w, path_of):
    """A structure level that grounds only a named target (two fields, no guess), over a page whose name field's
    handle comes from `path_of()` (a variant of the page re-renders it under another handle)."""
    from neuroscifi.nervous import environments
    from neuroscifi.nervous.levels import Effect, Operation, Target

    class Strict:
        level, environments = "structure", ("web",)

        def __init__(self, context=None):
            pass

        def available(self, env):
            return None

        def perceive(self, env):
            b = pc.Builder("web", env.id, env.device)
            b.affordance(b.entity("email", "textbox", "Email", ""), ["edit"], ["structure"])
            b.affordance(b.entity(path_of(), "textbox", "Your name", w.value), ["edit"], ["structure"])
            b.fact("url", w.url)
            return b.build(env_class=environments.class_of(b), at=0.0)

        def ground(self, intention, how, target, value, p):
            if how != "enter_text" or target is None or p.entity(target) is None:
                return None
            literal = intention.parameters.get(value["param"])
            return Operation("fill", "structure", intention.verb, how, intention.i, (Target("url", w.url),),
                             {"handle": target, "value": literal, "page": w.url}, "param", value["param"],
                             target=target, idempotent=True,
                             predicates=({"p": "value_equals", "target": {"h": target}, "value": literal},))

        def perform(self, op, env, *, stop):
            w.ops.append(op)
            w.value = op.args["value"]
            return Effect("performed", None, 1, {})

        def close(self):
            pass
    return [Strict]


def _cached_run(db, path, w):
    """Three fills of the same field: the first names its target, the next two do not; before the third the page
    re-renders the field under another handle, and the model looks again (`observe`) in the same answer."""
    task_id = act_task(db, "Fill in your name with Ada")
    variant = []

    def again(change):
        def turn(m):
            w.value = ""
            if change:
                variant.append(1)
                return [call("observe"), act(0, "enter_text", None, {"param": "name"})]
            return [act(0, "enter_text", None, {"param": "name"})]
        return turn
    gateway = Scripted(NAME, [fill({"param": "name"}), again(False), again(True), [call("finish", summary="ok")]])
    out = run(db, path, task_id, gateway, factories=_strict(w, lambda: f"name{len(variant)}"))
    return task_id, gateway, out


def test_b3_a_cached_action_replays_with_no_model_call_and_heals_after_a_page_variant(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id, gateway, out = _cached_run(db, path, w)
    assert out["status"] == "completed", events(db, task_id)
    # one plan and four step calls, as scripted: the replays asked the model nothing more
    assert len(gateway.requests) == 5 and len(_step_requests(gateway)) == 4
    assert [d.get("cache") for k, d in events(db, task_id)
            if k == "decision" and d.get("phase") == "decide" and "level" in d] == [None, "hit", "healed"]
    # each replay was grounded on the fresh percept and decided by authority: the healed one acts on the new handle
    first, hit, healed = (op.target for op in w.ops)
    assert first == hit == pc.handle("web", "name0") and healed == pc.handle("web", "name1")
    assert [s["decision"] for s in record.steps(db, out["result"]["action"]["episode"])] == ["allowed"] * 3


def test_b3_without_the_cache_the_untargeted_step_is_refused(world, monkeypatch):
    db, path, _tmp = world
    w = World()
    web(db, w)
    monkeypatch.setattr(loop.actioncache.ActionCache, "replay", lambda *a, **k: None)
    _task_id, gateway, out = _cached_run(db, path, w)
    answers = [json.loads(m["content"]) for m in _step_requests(gateway)[-1]["messages"] if m["role"] == "tool"]
    # v1 N3: the refusal counts, and the same untargeted act sent again ends the task
    assert [a.get("reason") for a in answers if a.get("reason")] == \
        ["no single control matches at any available level"]
    assert len(w.ops) == 1 and out["status"] != "completed"
    assert out["result"]["action"]["reason"] == "refused_repeatedly"


def _agreement_loop(db, task_id, structure):
    from neuroscifi.nervous import config, environments
    env = environments.Environment("web", "web:g", "home", "ng_1", None, {"domain": "127.0.0.1:8080", "loopback": 1})
    it = loop.Loop(loop.Setup(db, None, state.task(db, task_id), env, {}, None, lambda: 0.0, "h",
                              config.load(db).config))
    if structure is not None:
        it.seen["structure"] = structure
    return it


def _canvas_page(*, button=False):
    b = pc.Builder("web", "web:g", "home")
    b.affordance(b.entity("canvas", "canvas", "Drawing", None, box=(0, 0, 400, 300)), ["select"], ["input"])
    if button:
        b.affordance(b.entity("save", "button", "Save", None, box=(10, 10, 40, 20)), ["navigate"], ["input"])
    return b.build(env_class="0" * 16, at=0.0)


def test_b2_an_input_at_a_vision_point_must_agree_with_the_structure(world):
    from neuroscifi.nervous.levels import Operation
    db, _path, _tmp = world
    task_id = act_task(db, "Draw on the page")

    def at(kind, x, y):
        return Operation(kind, "input", "navigate", "activate", 0, (), {"x": x, "y": y, "located_by": "vision"})
    page = _canvas_page(button=True)
    agreed = _agreement_loop(db, task_id, page).agreed(at("pointer_click", 20, 15))
    assert agreed.target == pc.handle("web", "save") and agreed.args["agreement"] == "agreed"
    # on the canvas only: vision alone may look (a pointer move) but not make a lasting change (a click)
    only = _agreement_loop(db, task_id, page)
    assert only.agreed(at("pointer_click", 300, 200)) is None
    assert only.agreed(at("pointer_move", 300, 200)).args["agreement"] == "vision_only"
    # off every element: disagreed, refused at this level
    assert _agreement_loop(db, task_id, _canvas_page()).agreed(at("pointer_click", 900, 900)) is None
    # no structure percept at all: the same rule as a drawing surface
    assert _agreement_loop(db, task_id, None).agreed(at("pointer_click", 20, 15)) is None
    seen = [(d["agreement"], "refused" in d) for k, d in events(db, task_id) if k == "decision"]
    assert seen == [("agreed", False), ("vision_only", True), ("vision_only", False), ("disagreed", True),
                    ("vision_only", True)]


def test_b4_the_skills_lane_reads_a_demonstration_through_experience(tmp_path):
    from neuroscifi.nervous import experience
    from neuroscifi.nervous.environments import Environment
    from neuroscifi.nervous.organs import demonstration
    root = tmp_path / "ws"
    root.mkdir()
    recorder = demonstration.WorkspaceRecorder(Environment("files", "files:ng_demo", "home", "ng_demo", str(root)))
    assert recorder.do("make_dir", path="notes").result == "performed"
    rec = recorder.stop("Make a notes folder", "organize")
    assert experience.demonstrated(rec) == rec["steps"] and rec["steps"][0]["op"] == "make_dir"
    with pytest.raises(ValueError):
        experience.demonstrated(dict(rec, provided_by="page"))


def _browser():
    from neuroscifi.webcortex import browser
    return browser.BrowserRenderer(None).available()


BROWSER, BROWSER_REASON = _browser()
ADD_NEW = {"intentions": [{"verb": "navigate", "object": "contacts", "expect": [], "parameters": {}},
                          {"verb": "create", "object": "add a new contact", "expect": [], "parameters": {}}],
           "goal": [{"p": "url_matches", "pattern": "*/new"}]}


def _corner(body, png):
    """A vision model that reads the page but points at the screenshot's bottom-right corner, on no control."""
    prompt = " ".join(part.get("text", "") for part in body["messages"][0]["content"] if isinstance(part, dict))
    return json.dumps({"x": 999, "y": 999}) if "Localize" in prompt else "Contacts\nlink: add"


@pytest.mark.skipif(not BROWSER, reason=f"no browser for the web level here: {BROWSER_REASON}")
def test_b2_a_vision_point_the_structure_disagrees_with_is_refused(world, monkeypatch):
    """test_n5b_seams' poor-skin route (structure, then vision, then input) with a vision model that points at the
    corner: the click is never decided nor performed, and the step is refused at that level."""
    from vision_fake import VisionFake, vision_gateway
    from neuroscifi.acceptance.nervous.worlds import web as family_a
    from neuroscifi.nervous import authority, levels
    from neuroscifi.nervous.levels import vision
    from neuroscifi.nervous.policy import Policy
    db, path, tmp = world
    site = family_a.generate(7, app="records", skin="icons")
    site.start()
    fake = VisionFake(_corner).start()
    decided = []
    real = authority.decide
    monkeypatch.setattr(loop.authority, "decide", lambda *a, **k: decided.append(a[2]) or real(*a, **k))

    def seeing(context=None):
        return vision.VisionLevel(dict(context, gateway=vision_gateway(fake.url, tmp)))
    seeing.level, seeing.environments = vision.VisionLevel.level, vision.VisionLevel.environments
    try:
        grant(db, environment="web", scope_value=f"127.0.0.1:{site.server.port}", loopback=True,
              risk_max="persistent")
        task_id = act_task(db, "Open the contacts and add a new contact")
        gateway = Scripted(ADD_NEW, [[act(0, "go_to", None, {"origin": "127.0.0.1"})],
                                     [act(1, "activate", None, None, ADD_NEW["goal"])],
                                     [call("finish", summary="opened")]])
        factories = [f for f in levels.providers() if f.level != "vision"] + [seeing]
        out = run(db, path, task_id, gateway, policy=Policy(routing="fixed"), factories=factories)
    finally:
        fake.stop()
        site.stop()
    assert out["status"] != "completed"
    said = [d for k, d in events(db, task_id) if k == "decision" and d.get("agreement")]
    assert said and said[0]["agreement"] == "disagreed" and "refused" in said[0]
    assert not [op for op in decided if op.kind == "pointer_click"]
    assert [s["op"] for s in record.steps(db, out["result"]["action"]["episode"])] == ["navigate"]


# ---- D: the smaller seams ------------------------------------------------------------------------------------------
def _free_port():
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_d1_a_path_that_leaves_the_folder_is_refused_with_the_reason_and_the_one_question(world):
    db, path, tmp = world
    ws = tmp / "ws"
    ws.mkdir()
    grant(db, environment="files", scope_value=str(ws), risk_max="persistent")
    task_id = act_task(db, "Write hi to ../x.txt")
    plan = {"intentions": [{"verb": "create", "object": "x.txt", "expect": [],
                            "parameters": {"path": "../x.txt", "text": "hi"}}],
            "goal": [{"p": "file_exists", "path": "x.txt"}]}
    gateway = Scripted(plan, [[act(0, "write", None, {"param": "text"})], [call("finish", summary="could not")]])
    out = run(db, path, task_id, gateway)
    assert not (tmp / "x.txt").exists() and out["status"] == "failed"
    (said,) = [d for k, d in events(db, task_id) if k == "decision" and d.get("refused") == "out_of_scope"]
    assert said["why"] == "the path leaves the workspace"
    answers = [json.loads(m["content"]) for r in _step_requests(gateway) for m in r["messages"] if m["role"] == "tool"]
    refused = [a for a in answers if a["status"] == "refused"]
    assert refused and {a["reason"] for a in refused} == {said["why"]}, answers
    (question,) = db.execute("SELECT question FROM pending WHERE scope=? AND resolved_at IS NULL",
                             (f"web:action:{task_id}",)).fetchall()
    assert "../x.txt" in question[0] and words.reason_words("out_of_scope") in question[0], question[0]
    # N18 defect 7: the task's outcome keeps the refusal's word as its reason (it was null)
    action = out["result"]["action"]
    assert (action["outcome"], action["reason"]) == ("refused", "out_of_scope")
    assert record.episode(db, action["episode"])["reason"] == "out_of_scope"
    assert words.reason_words("out_of_scope") in out["result"]["answer"][0]["text"]


def test_d2_the_runner_gives_the_phone_level_the_practice_phone_while_it_runs(world, monkeypatch):
    from neuroscifi.nervous.levels import mobile
    from neuroscifi.stack import services
    db, path, tmp = world
    assert mobile.PRACTICE_SERIAL == services.PHONE_SERIAL                  # one serial, two packages
    monkeypatch.setenv("NSF_MOBILE_DATA", str(tmp / "mobile"))
    # S2 (review finding 4): its adb is this user's own, in folders no other account can change, and nothing of
    # another account holds the two ports (a fake socket table: nothing listens)
    from neuroscifi.resources import monitor
    monkeypatch.setattr(monitor, "listeners", lambda port, folder=None: [])
    adb = tmp / "mobile" / "cf" / "host" / "bin" / "adb"
    adb.parent.mkdir(parents=True)
    adb.write_text("#!/bin/sh\nexit 1\n")
    adb.chmod(0o700)
    for folder in (adb.parent, adb.parent.parent, adb.parent.parent.parent, tmp / "mobile"):
        folder.chmod(0o755)
    seen = []
    real = loop.providers_for

    def spy(env, context, factories=None, skipped=None):
        seen.append(dict(context))
        return real(env, context, factories, skipped)
    monkeypatch.setattr(loop, "providers_for", spy)
    grant(db, environment="mobile", scope_value="org.example.notes", risk_max="persistent")
    for running in (True, False):
        monkeypatch.setattr(mobile, "listening", lambda port, timeout=0.5, running=running: running)
        run(db, path, act_task(db, "Open the notes app"), Scripted(NAME, [[call("finish", summary="no")]]))
    on, off = seen
    assert on["mobile_serial"] == "127.0.0.1:6520" and mobile.loopback_serial(on["mobile_serial"])
    assert on["adb"] == str(tmp / "mobile" / "cf" / "host" / "bin" / "adb")
    assert on["adb_home"] == str(tmp / "mobile" / "adb-home") and on["adb_port"] == mobile.DEFAULT_PORT
    assert not {"mobile_serial", "adb"} & set(off)
    monkeypatch.setattr(mobile, "listening", lambda port, timeout=0.5: True)
    monkeypatch.setattr(mobile, "PRACTICE_SERIAL", "10.0.0.5:6520")         # never a serial off loopback
    assert mobile.practice_phone() == ({}, mobile.NOT_LOOPBACK.format(serial="10.0.0.5:6520"))


def test_d2_d3_the_probe_says_the_phones_state_and_runs_no_adb_without_a_server(world, monkeypatch):
    from neuroscifi.nervous import cli as nervous_cli
    from neuroscifi.nervous.levels import mobile, sandbox
    db, _path, tmp = world
    ran = []
    monkeypatch.setattr(sandbox, "available", lambda: None)
    monkeypatch.setattr(mobile, "_run", lambda *a, **k: ran.append(a))
    adb = tmp / "mobile" / "cf" / "host" / "bin" / "adb"
    adb.parent.mkdir(parents=True)
    adb.write_text("#!/bin/sh\nexit 1\n")
    adb.chmod(0o700)
    grant(db, environment="mobile", scope_value="org.example.notes", risk_max="persistent")
    monkeypatch.setattr(mobile, "listening", lambda port, timeout=0.5: False)
    value, lines = nervous_cli.probe(db, T0 + 5, level="input")
    assert any(line.endswith(f"the grant names no phone and {mobile.PRACTICE_NOT_RUNNING}, so the phone levels "
                             "below have none.") for line in lines), lines
    (row,) = [v for v in value if v["environment"] == "mobile"]
    assert row["reason"] == mobile.NO_SERIAL
    # the practice phone runs but no adb server listens on the port given: the level says so and runs no adb
    monkeypatch.setattr(mobile, "practice_phone", lambda context=None: (
        {"mobile_serial": mobile.PRACTICE_SERIAL, "adb": str(adb), "adb_port": _free_port()}, None))
    value, lines = nervous_cli.probe(db, T0 + 5, level="input")
    (row,) = [v for v in value if v["environment"] == "mobile"]
    assert row["reason"].startswith("no adb server listens on 127.0.0.1:") and ran == []
    assert any("the practice phone runs on your machine (127.0.0.1:6520)" in line for line in lines)


def test_d3_the_probes_vision_check_leaves_no_wake_request(world, monkeypatch):
    from neuroscifi.inference import config as iconfig
    from neuroscifi.inference.gateway import Gateway
    from neuroscifi.nervous import cli as nervous_cli
    from neuroscifi.nervous.levels import sandbox
    from neuroscifi.resources import idle
    db, path, tmp = world
    asked = []
    monkeypatch.setattr(sandbox, "available", lambda: None)
    monkeypatch.setattr(idle, "asked_on_refusal", lambda port, **k: asked.append(port))
    monkeypatch.setenv("NSF_VISION_MODEL_DIR", str(tmp / "no-weights"))
    port = _free_port()
    iconfig.set_config(db, {"base_url": f"http://127.0.0.1:{port}/v1", "model": "m"}, T0, provider="vision")
    grant(db, environment="web", scope_value="127.0.0.1:9", loopback=True, risk_max="persistent")
    nervous_cli.probe(db, T0 + 5, level="vision")
    assert asked == []
    try:                                                                    # a task's own gateway still asks
        Gateway.from_db(db, path, provider="vision").health()
    except Exception:
        pass
    assert asked == [port]


def test_d4_status_says_the_last_change_to_a_regulated_setting(world):
    from neuroscifi.nervous import status
    db, _path, _tmp = world
    _, lines = status.build(db, T0 + 10, web_on=True)
    assert not any(line.startswith("Last change to a setting") for line in lines)
    record.add_policy(db, field="skill_k", before=3, after=4, signal={"failures": 2}, guard="verified_step_rate",
                      measured_before=0.5, window_days=7, by="regulation", now=T0)
    value, lines = status.build(db, T0 + 10, web_on=True)
    line = ("Last change to a setting: skill k from 3 to 4, by your Neuro agent's own regulation on "
            f"{status.when(T0)}; in force while verified step rate is measured for 7 days.")
    assert line in lines and value["policy"]["field"] == "skill_k"
    assert lines.index(line) == lines.index(status.SKILLS_NONE) + 1
    (held,) = record.policies(db)
    record.settle_policy(db, held["id"], "reverted", T0 + 5, measured_after=0.4)
    assert status.build(db, T0 + 10, web_on=True, name="Ada")[1][lines.index(line)].endswith(
        "by Ada's own regulation on " + status.when(T0) + "; undone.")


def test_d5_an_action_naming_an_address_the_owner_typed_asks_before_it_is_queued(world):
    from types import SimpleNamespace
    from neuroscifi.console import server
    from neuroscifi.instance.errors import ValidationError
    from neuroscifi.webcortex import orchestrator
    db, _path, tmp = world
    ws = tmp / "ws"
    ws.mkdir()
    state.set_config(db, {"enabled": True, "kind_choice": False}, T0)
    grant(db, environment="files", scope_value=str(ws), risk_max="persistent", origins=["console"])
    objective = "Write ada@example.org into contacts.txt"
    with pytest.raises(ValidationError, match=r"private data \(email\)"):
        orchestrator.submit(db, objective, T0 + 1, mode="act", origin="console")
    console = SimpleNamespace(db=db, now=T0 + 1)
    said = server._web_submit(console, None, None, {"objective": objective, "mode": "act"})
    assert said["kind"] == "refused" and said["refused"] == "private_data" and said["kinds"] == ["email"]
    assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0  # nothing queued, nothing sent
    task = server._web_submit(console, None, None, {"objective": objective, "mode": "act",
                                                    "authorization": orchestrator.AUTHORIZED_DISCLOSURE})
    (detail,) = db.execute("SELECT detail FROM web_events WHERE task_id=? AND kind='submitted'", (task["id"],)
                           ).fetchone()
    assert task["mode"] == "act" and json.loads(detail)["disclosure_authorized"] is True
