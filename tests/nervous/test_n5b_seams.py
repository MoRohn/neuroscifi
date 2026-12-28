"""The seams lane N5b closed between lanes that were each built against fakes of the others (the integration lane's
brief, items B1-B9): one source for the providers' shared context keys, one table of plain-word reasons, the busy
check, the O5 re-decision, the parameters authority sees, an episode for a refusal at the first look, the vision
fallback, the phone through the loop, the probe's honest availability and the model's research tool that never
starts an action. The end-to-end runs through the product's entry points are tests/nervous/test_end_to_end.py."""
import json

import pytest

from nervous_loopkit import (T0, Clock, Scripted, World, act, act_task, call, events, fake_web, grant, handle,
                             individual, run)
from neuroscifi.instance import store
from neuroscifi.nervous import (authority, config, environments, explain, loop, record, report, vocab, words)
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


def fill(m):
    return [act(0, "enter_text", handle(m, "Your name"), {"param": "name"})]


def refusals(db, task_id):
    return [d["refused"] for k, d in events(db, task_id) if k == "decision" and "refused" in d]


# ---- B1: one builder of the shared context keys -----------------------------------------------------------------
def test_b1_the_loops_context_builds_on_the_one_helper(tmp_path):
    path = tmp_path / "i.sqlite"
    shared = environments.provider_context(path)
    context = loop.provider_context(path, "t1", {"TOKEN": "v"}, Clock(), lambda: False)
    assert {k: context[k] for k in shared} == shared                       # db_path, sidecar_root, root, hide
    assert context["task"] == context["task_id"] == "t1" and context["secret"]("TOKEN") == "v"
    assert "decided" not in context                                         # the runner sets it after its checks


def test_b1_the_runner_gives_providers_the_shared_keys_and_decided(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    run(db, path, task_id, Scripted(NAME, [fill, [call("finish", summary="ok")]]), factories=fake_web(w))
    shared = environments.provider_context(path)
    assert w.contexts and all({k: c[k] for k in shared} == shared and c["decided"] is True for c in w.contexts)


# ---- B4: one table of plain-word reasons ------------------------------------------------------------------------
def test_b4_one_table_says_every_reason_word():
    assert report.REASON_WORDS is words.REASON_WORDS and explain.REASON_WORDS is words.REASON_WORDS
    assert words.missing() == set()
    every = set(vocab.GIVE_UP_REASONS) | set(vocab.REFUSALS) | set(vocab.OTHER_REASONS)
    for word in ("secret_not_typed", "not started", "place_busy", "interrupted_action", "refused_repeatedly",
                 "no_plan", "grant_revoked"):
        assert word in every and words.reason_words(word) != words.REASON_WORDS[None], word
    assert len(set(words.REASON_WORDS.values())) == len(words.REASON_WORDS)       # no two words share a phrase


def test_b4_a_new_vocabulary_word_without_a_sentence_fails(monkeypatch):
    monkeypatch.setattr(vocab, "GIVE_UP_REASONS", vocab.GIVE_UP_REASONS + ("a_new_reason",))
    assert words.missing() == {"a_new_reason"}


def test_b4_the_words_no_episode_stores_are_outside_the_schemas_lists():
    """place_busy, secret_not_typed and `not started` never reach an episode row (the schema pins its `reason` to
    GIVE_UP_REASONS and REFUSALS), so they live in OTHER_REASONS, not in those tuples."""
    from neuroscifi.instance import schema
    assert not set(vocab.OTHER_REASONS) & set(schema.NERVOUS_EPISODE_REASONS)
    assert {"refused_repeatedly", "no_plan", "grant_revoked", "interrupted_action"} <= set(vocab.GIVE_UP_REASONS)


# ---- B8: lane N5's stated limits -----------------------------------------------------------------------------------
def test_b8a_an_acting_task_whose_lease_expired_still_holds_its_place(world):
    db, path, _tmp = world
    w = World()
    gid = web(db, w)
    first = act_task(db, "Fill in your name with Ada")
    with store.write(db):
        state.update_task(db, first, T0, status="acting", lease_holder="other:1:1", lease_expires_at=T0 + 1,
                          checkpoint={"grant": gid, "root": None})
    second = act_task(db, "Fill in your name with Ada")
    later = Clock(T0 + 3600)                                     # the first task's lease expired long ago
    out = run(db, path, second, Scripted(NAME, [fill]), clock=later, factories=fake_web(w))
    assert out["status"] == "failed" and out["result"]["action"]["reason"] == "place_busy" and w.calls == []
    with store.write(db):                                        # the scheduler resolved it: the place is free
        state.update_task(db, first, T0 + 3600, status="failed", lease_holder=None, lease_expires_at=None)
    third = act_task(db, "Fill in your name with Ada")
    out = run(db, path, third, Scripted(NAME, [fill, [call("finish", summary="ok")]]), clock=later,
              factories=fake_web(w))
    assert out["status"] == "completed", out["result"]


def test_b8b_o5_a_target_absent_from_the_current_percept_is_refused(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    absent = [act(0, "enter_text", "0123456789ab", {"param": "name"})]
    run(db, path, task_id, Scripted(NAME, [absent, absent, absent]), factories=fake_web(w))
    assert w.performs == [] and refusals(db, task_id) == ["out_of_scope"] * 3
    assert state.task(db, task_id)["result"]["action"]["reason"] == "refused_repeatedly"


@pytest.mark.parametrize("stopper, word", [("revoke", "grant_revoked"), ("stop", "halted")])
def test_b8b_o5_the_decision_made_again_before_perform_refuses(world, monkeypatch, stopper, word):
    db, path, _tmp = world
    w = World()
    gid = web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    real, answers = loop.Loop.execute, []

    def stop_then_execute(self, pending):     # the owner acts between the decision and the perform
        with store.write(db):
            if stopper == "revoke":
                db.execute("UPDATE nervous_grants SET revoked_at=?, revoked_by='owner_cli' WHERE id=?", (T0 + 1, gid))
            else:
                config.write_row(db, config.NervousConfig(halted=True), T0 + 1, by="owner_cli")
        answers.append(self.recheck(pending))
        return real(self, pending)
    monkeypatch.setattr(loop.Loop, "execute", stop_then_execute)
    run(db, path, task_id, Scripted(NAME, [fill, fill]), factories=fake_web(w))
    assert answers[0] == (None, word) and w.performs == []
    step = record.steps(db, state.task(db, task_id)["result"]["action"]["episode"])[0]
    assert (step["decision"], step["result"]) == ("allowed", "not_performed")


def test_b8c_authority_sees_the_bound_parameter_values(world, monkeypatch):
    """TaskContext.params maps each intention to {name: bound value} (the loop's context), so a parameter bound to
    `secret:NAME` is a secret the operation uses (authority.secrets_named) and decide refuses it when it is not
    stored (the loop never types it either: O4)."""
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    seen = []
    real = authority.decide

    def spy(db_, ctx, op, env, now, **kw):
        seen.append(ctx)
        return real(db_, ctx, op, env, now, **kw)
    monkeypatch.setattr(authority, "decide", spy)
    run(db, path, task_id, Scripted(NAME, [fill, [call("finish", summary="ok")]]), factories=fake_web(w))
    assert {0: {"name": "Ada"}} in [c.params for c in seen]
    from neuroscifi.nervous.levels import Operation, Target
    op = Operation("fill", "structure", "edit", "enter_text", 0, (Target("url", w.url),), {}, "param", "name")
    ctx = seen[-1]
    bound = authority.TaskContext(ctx.task_id, ctx.origin, ctx.family, ctx.objective_digest, "persistent",
                                  {0: "edit"}, {0: {"name": "secret:TOKEN"}}, ctx.entities, ctx.budget, ctx.usage)
    assert authority.secrets_named(op, bound) == {"TOKEN"}
    env = next(e for e in w.envs)
    decision = real(db, bound, op, env, T0 + 20, level_reason=lambda o, e: None, sandbox_reason=lambda: None)
    assert (decision.allowed, decision.reason) == (False, "secret_unknown")


def test_b8d_a_refusal_at_the_first_look_leaves_an_episode_explain_shows(world):
    db, path, tmp = world
    ws = tmp / "ws"
    ws.mkdir()
    grant(db, environment="files", scope_value=str(ws), risk_max="persistent", origins=["console"])
    task_id = act_task(db, "Rename ws/a.txt to b.txt")                    # origin cli: not this grant's
    out = run(db, path, task_id, Scripted({}))
    action = out["result"]["action"]
    assert action["outcome"] == "refused" and action["reason"] == "origin_not_granted" and action["episode"]
    episode = record.episode(db, action["episode"])
    assert episode["outcome"] == "refused" and episode["reason"] == "origin_not_granted" and episode["steps"] == 0
    assert len(episode["initial_digest"]) == 64
    _, lines = explain.explain(db, task_id, T0 + 20)
    text = "\n".join(lines)
    assert f"Episode {action['episode']}" in text and words.reason_words("origin_not_granted") in text
    question = db.execute("SELECT id FROM pending WHERE scope=?", (f"web:action:{task_id}",)).fetchone()
    refs = db.execute("SELECT kind, ref FROM nervous_refs WHERE owner_id=?", (action["episode"],)).fetchall()
    assert question is not None and ("pending", str(question[0])) in refs and ("task", task_id) in refs
    assert json.loads(db.execute("SELECT checkpoint FROM web_tasks WHERE id=?", (task_id,)).fetchone()[0])[
        "episode"] == action["episode"]


# ---- B3: the phone through the loop (ruling X3, R-11) ----------------------------------------------------------
def phone_factories(adb, *classes):
    """The mobile providers with a runner in their context (the runner's own context has none: no real phone)."""
    from neuroscifi.nervous.levels import mobile
    out = []
    for cls in classes or (mobile.MobileInput, mobile.MobileCli):
        def make(context=None, cls=cls):
            return cls(dict(context or {}, adb_runner=adb))
        make.level, make.environments = cls.level, cls.environments
        out.append(make)
    return out


PHONE_TEXTS = ("start org.example.notes", "stop org.example.notes",
               "intent android.intent.action.INSERT text/plain org.example.notes", "settings get system font_scale",
               "settings put system font_scale 1.1", "content query content://org.example.notes/notes",
               "content query content://org.example.notes/notes title:body",
               "content insert content://org.example.notes/notes title:s:hello 'body:s:a b'", "packages", "focus")


@pytest.mark.parametrize("text", PHONE_TEXTS)
def test_b3_authority_recognises_every_command_the_phone_level_builds(text):
    from neuroscifi.nervous.levels import mobile
    built = mobile.command(text)
    found = authority.phone_command(list(built["argv"]))
    assert found == {"name": built["name"], "risk": built["risk"], "package": built["package"], "uri": built["uri"]}
    assert built["risk"] == vocab.PHONE_COMMANDS[built["name"]][0]


@pytest.mark.parametrize("argv", [["am", "start", "org.example.notes"], ["sh", "-c", "reboot"],
                                  ["am", "force-stop", "org.example.notes", "extra"],
                                  ["settings", "put", "system", "font_scale", "1;reboot"],
                                  ["content", "insert", "--uri", "content://org.example.notes/notes"],
                                  ["content", "delete", "--uri", "content://org.example.notes/notes"]])
def test_b3_an_argv_outside_the_closed_set_is_no_phone_command(argv):
    assert authority.phone_command(argv) is None


def _phone_decide(db, text, *, package="org.example.notes", verb="create", ceiling="persistent"):
    from neuroscifi.nervous import percept as pc
    from neuroscifi.nervous.environments import Environment
    from neuroscifi.nervous.intent import Intention
    from neuroscifi.nervous.levels import mobile
    gid = grant(db, environment="mobile", scope_value=package, risk_max="persistent")
    env = Environment("mobile", f"mobile:{gid}", "home", gid, None, {"package": package})
    b = pc.Builder("mobile", env.id, "home")
    op = mobile.MobileCli({}).ground(Intention(0, verb, "notes", {"command": text}), "run", None,
                                     {"param": "command"}, b.build(env_class=environments.class_of(b), at=T0))
    ctx = authority.TaskContext("t", "cli", None, "d", ceiling, {0: verb}, {0: {"command": text}})
    return op, authority.decide(db, ctx, op, env, T0 + 5, level_reason=lambda o, e: None,
                                sandbox_reason=lambda: "no sandbox: a phone command needs none")


@pytest.mark.parametrize("text, allowed, reason, risk", [
    ("start org.example.notes", True, None, "reversible"),
    ("content insert content://org.example.notes/notes title:s:hi", True, None, "persistent"),
    ("content query content://org.example.notes/notes", True, None, "reversible"),   # observe, raised to the floor
    ("start org.example.mail", False, "out_of_scope", None),                      # another package
    ("content query content://com.android.contacts/data", False, "out_of_scope", None),   # another authority
    ("settings put system font_scale 1.1", False, "out_of_scope", None),          # names no package
    ("packages", False, "out_of_scope", None), ("focus", False, "out_of_scope", None)])
def test_b3_a_phone_run_is_allowed_only_for_the_grants_package(world, text, allowed, reason, risk):
    db, _path, _tmp = world
    op, decision = _phone_decide(db, text)
    assert op is not None and op.level == "cli" and op.kind == "run"
    assert (decision.allowed, decision.reason) == (allowed, reason), decision
    if allowed:
        assert decision.risk == risk                                       # the risk as built, no sandbox needed


@pytest.mark.parametrize("local_only, risk", [(False, "outward"), (True, "persistent")])
def test_b3_r11_a_tap_on_a_phone_is_outward_unless_the_grant_is_local_only(world, local_only, risk):
    db, _path, _tmp = world
    from neuroscifi.nervous import intake
    from neuroscifi.nervous.environments import Environment
    from neuroscifi.nervous.levels import Operation, Target
    gid = grant(db, environment="mobile", scope_value="org.example.notes", risk_max="outward", local_only=local_only)
    g = next(x for x in authority.load(db) if x.id == gid)
    env = Environment("mobile", f"mobile:{gid}", "home", gid, None, {"package": "org.example.notes"})
    tap = Operation("touch_tap", "input", "create", "activate", 0, (Target("package", "org.example.notes"),),
                    {"x": 1, "y": 1})
    assert authority.classify(tap, env, g) == risk and authority.local_only(g) is local_only
    assert intake.remote(g) is not local_only


def test_b3_nsf_nervous_grant_mobile_accepts_local_only(tmp_path, capsys):
    from neuroscifi import cli
    path = tmp_path / "i.sqlite"
    store.create(path, T0).close()
    assert cli.main(["nervous", "grant", "mobile", "org.example.notes", "--up-to", "persistent", "--local-only",
                     "--db", str(path)]) == 0
    assert "sends nothing anywhere" in capsys.readouterr().out
    db = store.connect(path)
    try:
        (g,) = authority.load(db)
        assert g.detail["local_only"] == 1 and authority.local_only(g)
    finally:
        db.close()
    with pytest.raises(SystemExit):
        cli.main(["nervous", "grant", "files", str(tmp_path), "--up-to", "persistent", "--local-only",
                  "--db", str(path)])


def test_b3_a_phone_task_runs_through_the_loop_with_the_fixture_runner(world):
    """places and the runner choose the mobile providers for an android_package grant; the first look is a
    structure read of the package that the adb level carries out; a field is filled through the input level."""
    db, path, _tmp = world
    from test_mobile_level import _adb
    adb = _adb(start="contact_editor")
    grant(db, environment="mobile", scope_value="com.android.contacts", risk_max="persistent", local_only=True)
    task_id = act_task(db, "Fill in the first name with Ada")
    plan = {"intentions": [{"verb": "edit", "object": "first name", "expect": [], "parameters": {"name": "Ada"}}],
            "goal": [{"p": "value_equals", "target": {"role": "textbox", "name": "First name"}, "value": "Ada"}]}
    gateway = Scripted(plan, [lambda m: [act(0, "enter_text", handle(m, "First name"), {"param": "name"})],
                              [call("finish", summary="filled")]])
    out = run(db, path, task_id, gateway, factories=phone_factories(adb))
    assert out["status"] == "completed", (out["result"], events(db, task_id))
    steps = record.steps(db, out["result"]["action"]["episode"])
    assert [(s["level"], s["op"], s["risk"], s["verdict"]) for s in steps] == \
        [("input", "type_text", "reversible", "pass")]
    assert ["input", "text", "Ada"] in adb.log


def test_b3_a_phone_tap_on_a_named_control_is_not_taken_for_a_vision_point(world):
    """Lane V1 (live, practice phone): the phone's input level taps a control of its own structure read at the
    control's centre, so its operation carries `x` and `y`; the loop took every such operation for a point the vision
    model found and asked grounding to agree with a structure-level look the phone never has (`vision_only`), which
    refused every lasting tap. Only an operation the vision level located (`located_by`) is grounded by agreement."""
    db, path, _tmp = world
    from test_mobile_level import _xml
    from neuroscifi.nervous.levels import mobile
    contacts = "com.android.contacts"
    adb = mobile.FixtureAdb({"form": {"xml": _xml("form_contact_editor"), "package": contacts,
                                      "activity": "com.android.contacts.activities.ContactEditorActivity"},
                             "list": {"xml": _xml("list_all_apps"), "package": contacts,
                                      "activity": "com.android.contacts.activities.PeopleActivity"}},
                            {"form": {"tap:Cancel": "list"}}, start="form")
    grant(db, environment="mobile", scope_value=contacts, risk_max="persistent", local_only=True)
    task_id = act_task(db, "Edit the contact form: press Cancel")
    plan = {"intentions": [{"verb": "edit", "object": "Cancel", "expect": [], "parameters": {}}],
            "goal": [{"p": "absent", "target": {"role": "button", "name": "Cancel"}}]}
    gateway = Scripted(plan, [lambda m: [act(0, "activate", handle(m, "Cancel", "button"))],
                              [call("finish", summary="closed")]])
    out = run(db, path, task_id, gateway, factories=phone_factories(adb))
    assert not [d for k, d in events(db, task_id) if k == "decision" and "agreement" in d], events(db, task_id)
    steps = record.steps(db, out["result"]["action"]["episode"])
    assert [(s["level"], s["op"], s["risk"], s["decision"], s["result"]) for s in steps] == \
        [("input", "touch_tap", "persistent", "allowed", "performed")]
    assert out["status"] == "completed" and out["result"]["action"]["outcome"] == "verified", out["result"]
    assert ["input", "tap", "49", "91"] in adb.log                                # Cancel's centre


# ---- B5: the probe's honest phone and vision answers, starting nothing ------------------------------------------
def test_b5_the_probe_asks_the_phone_and_vision_levels_and_starts_nothing(world, monkeypatch):
    from vision_fake import KEY, MODEL, VisionFake
    from neuroscifi.inference import config as iconfig
    from neuroscifi.nervous import cli as nervous_cli
    from neuroscifi.nervous.levels import mobile, sandbox, structure_web
    db, _path, tmp = world
    started = []
    monkeypatch.setattr(sandbox, "available", lambda: None)
    monkeypatch.setattr(mobile, "_run", lambda *a, **k: started.append("adb"))
    monkeypatch.setattr(mobile, "listening", lambda port, timeout=0.5: False)    # N17 D2: no practice phone here
    monkeypatch.setattr(structure_web.Session, "start", lambda self: started.append("browser"))
    monkeypatch.setenv("NSF_VISION_MODEL_DIR", str(tmp / "no-weights"))
    fake = VisionFake().start()
    try:
        key = tmp / "vision_api_key"
        key.write_text(KEY + "\n")
        key.chmod(0o600)
        iconfig.set_config(db, {"base_url": fake.url, "model": MODEL, "key_file": str(key)}, T0, provider="vision")
        grant(db, environment="mobile", scope_value="org.example.notes", risk_max="persistent")
        grant(db, environment="web", scope_value="127.0.0.1:9", loopback=True, risk_max="persistent")
        value, lines = nervous_cli.probe(db, T0 + 5)
    finally:
        fake.stop()
    answers = {(v["environment"], v["provider"]): v["reason"] for v in value if v["environment"]}
    # the phone levels say what they lack: the grant names no phone and the practice phone is not running (N17 D2
    # wires its serial in while it runs: tests/nervous/test_n17_wiring.py)
    assert answers[("mobile", "MobileInput")] == answers[("mobile", "MobileCli")] == mobile.NO_SERIAL
    # vision reads the individual's own endpoint (db) and, on the phone, the phone's capture: the model is ready
    assert answers[("mobile", "VisionLevel")] is None
    web_ok, web_reason = structure_web._browser.BrowserRenderer(None).available()
    assert answers[("web", "VisionLevel")] == (None if web_ok else web_reason)
    assert not any("no level is built" in line for line in lines if line.startswith(("mobile", "web")))
    assert started == [] and fake.requests == []                       # no adb, no browser, nothing sent
    assert set(fake.paths) == {"/v1/models"}                            # the health read alone, no model call


# ---- B9: the model's research tool never starts an action ------------------------------------------------------
def test_b9_the_models_research_tool_queues_research_where_the_console_would_act(world, monkeypatch):
    db, _path, tmp = world
    from neuroscifi.inference import tools
    from neuroscifi.webcortex import orchestrator
    (tmp / "workspace").mkdir()
    state.set_config(db, {"enabled": True, "kind_choice": False}, T0)
    grant(db, environment="files", scope_value=str(tmp / "workspace"), risk_max="persistent",
          origins=["console"])
    asked = []
    real = orchestrator.submit
    monkeypatch.setattr(orchestrator, "submit", lambda *a, **k: asked.append(k) or real(*a, **k))
    ask = "Rename notes.txt in my workspace"
    by_model = tools._web_research({"objective": ask}, tools.Context(db, T0, origin="console"))
    assert asked == [{"origin": "console", "nervous_offer": False, "model": True}]
    assert state.task(db, by_model["id"])["mode"] != "act"
    assert orchestrator.submit(db, ask, T0 + 1, origin="console")["mode"] == "act"     # the same words, offered


# ---- B2: structure -> vision -> input on a poor skin, with a fake vision endpoint ---------------------------------
def _browser():
    from neuroscifi.webcortex import browser
    return browser.BrowserRenderer(None).available()


BROWSER, BROWSER_REASON = _browser()
ADD_NEW = {"intentions": [{"verb": "navigate", "object": "contacts", "expect": [], "parameters": {}},
                          {"verb": "create", "object": "add a new contact", "expect": [], "parameters": {}}],
           "goal": [{"p": "url_matches", "pattern": "*/new"}]}
OPEN = [act(0, "go_to", None, {"origin": "127.0.0.1"})]


def _icons_site():
    """A family A world in the `icons` skin: its add action is an unlabelled icon link, so neither the structure nor
    the input level can tell it apart by name."""
    from neuroscifi.acceptance.nervous.worlds import web as family_a
    site = family_a.generate(7, app="records", skin="icons")
    site.start()
    return site


def _locating_answer(body, png):
    """The fake model: `describe` gets two lines; `locate` gets the add icon's centre, read from the task's own
    page (as a model would see it in the screenshot), normalised to [0, 1000] over the image sent."""
    from neuroscifi.nervous.levels import structure_web, vision
    prompt = " ".join(part.get("text", "") for part in body["messages"][0]["content"] if isinstance(part, dict))
    if "Localize" not in prompt:
        return "Contacts\nlink: add"
    (session,) = structure_web.live_sessions()
    box = session.run(lambda s: s.page.locator("a.btn").bounding_box(), timeout=10)
    width, height = vision.png_size(png)
    return json.dumps({"x": round((box["x"] + box["width"] / 2) / width * 1000),
                       "y": round((box["y"] + box["height"] / 2) / height * 1000)})


@pytest.mark.skipif(not BROWSER, reason=f"no browser for the web level here: {BROWSER_REASON}")
def test_b2_a_poor_skin_step_goes_structure_then_vision_then_input(world, monkeypatch):
    from vision_fake import VisionFake, vision_gateway
    from neuroscifi.nervous import levels
    from neuroscifi.nervous.levels import vision
    from neuroscifi.nervous.policy import Policy
    db, path, tmp = world
    site, fake = _icons_site(), VisionFake(_locating_answer).start()
    decided = []
    real = authority.decide
    monkeypatch.setattr(loop.authority, "decide", lambda *a, **k: decided.append(a[2]) or real(*a, **k))

    def seeing(context=None):     # the product builds it from the individual's settings and the idle policy (db);
        return vision.VisionLevel(dict(context, gateway=vision_gateway(fake.url, tmp)))   # here: the fake, direct
    seeing.level, seeing.environments = vision.VisionLevel.level, vision.VisionLevel.environments
    try:
        grant(db, environment="web", scope_value=f"127.0.0.1:{site.server.port}", loopback=True,
              risk_max="persistent")
        task_id = act_task(db, "Open the contacts and add a new contact")
        gateway = Scripted(ADD_NEW, [OPEN, [act(1, "activate", None, None, ADD_NEW["goal"])],
                                     [call("finish", summary="opened")]])
        factories = [f for f in levels.providers() if f.level != "vision"] + [seeing]
        out = run(db, path, task_id, gateway, policy=Policy(routing="fixed"),     # structure first, by the prior
                  factories=factories)
    finally:
        fake.stop()
        site.stop()
    assert out["status"] == "completed", (out["result"], events(db, task_id))
    opened, step = record.steps(db, out["result"]["action"]["episode"])
    assert (opened["level"], opened["op"]) == ("structure", "navigate")
    assert (step["level"], step["op"], step["decision"], step["verdict"]) == ("input", "pointer_click", "allowed",
                                                                              "pass")
    located = [d for k, d in events(db, task_id) if k == "decision" and d.get("level") == "vision"]
    assert located and "located" in located[0] and located[0]["op"] == "pointer_click"
    clicked = [op for op in decided if op.kind == "pointer_click"]
    assert clicked and all(op.level == "input" and op.args["located_by"] == "vision" for op in clicked)
    assert any("Localize" in json.dumps(r["messages"][0]["content"]) for r in fake.requests)


def _broken(body, png):
    raise RuntimeError("the model process died")


@pytest.mark.skipif(not BROWSER, reason=f"no browser for the web level here: {BROWSER_REASON}")
@pytest.mark.parametrize("service", ["not configured", "fails while reading"])
def test_b2_without_a_vision_service_the_route_is_skipped_with_its_reason(world, service):
    from vision_fake import VisionFake, vision_gateway
    from neuroscifi.nervous import levels
    from neuroscifi.nervous.levels import vision
    from neuroscifi.nervous.policy import Policy
    db, path, tmp = world
    site, fake = _icons_site(), VisionFake(_broken).start()

    def failing(context=None):
        return vision.VisionLevel(dict(context, gateway=vision_gateway(fake.url, tmp, max_retries=0)))
    failing.level, failing.environments = vision.VisionLevel.level, vision.VisionLevel.environments
    factories = None if service == "not configured" else \
        [f for f in levels.providers() if f.level != "vision"] + [failing]
    try:
        grant(db, environment="web", scope_value=f"127.0.0.1:{site.server.port}", loopback=True,
              risk_max="persistent")
        task_id = act_task(db, "Open the contacts and add a new contact")
        gateway = Scripted(ADD_NEW, [OPEN, [act(1, "activate", None, None)], [call("finish", summary="no")]])
        out = run(db, path, task_id, gateway, policy=Policy(routing="fixed"), factories=factories)
    finally:
        fake.stop()
        site.stop()
    skipped = [d for k, d in events(db, task_id) if k == "decision" and d.get("level") == "vision"]
    reason = vision.NOT_CONFIGURED if service == "not configured" else "the vision model did not read the screen"
    assert skipped == [{"phase": "decide", "level": "vision", "skipped": reason}]
    assert out["status"] != "completed" and out["result"]["action"]["reason"] != "environment_lost"
    assert [s["op"] for s in record.steps(db, out["result"]["action"]["episode"])] == ["navigate"]


def test_b2_the_runner_gives_vision_the_db_and_on_a_phone_the_phone_capture(world):
    db, path, _tmp = world
    from test_mobile_level import PNG, _adb
    from neuroscifi.nervous.environments import Environment
    from neuroscifi.nervous.levels import vision
    seen = []

    class Spy(vision.VisionLevel):
        environments = ("mobile",)

        def available(self, env):
            seen.append(self._context)
            return "spied"
    grant(db, environment="mobile", scope_value="com.android.settings", risk_max="persistent")
    task_id = act_task(db, "Open the apps list")
    run(db, path, task_id, Scripted(NAME, [[call("finish", summary="no")]]), factories=phone_factories(_adb()) + [Spy])
    (context,) = seen
    assert context["db"] is not None and "gateway" not in context and "capture" not in context
    env = Environment("mobile", "mobile:x", "home", "x", None, {"package": "com.android.settings"})
    assert context["screencap"](env) == PNG                     # the phone level's own capture, no desktop


# ---- the lead's additions: a Cua computer on an application grant, the macOS reasons -------------------------------
@pytest.mark.parametrize("url", ["http://127.0.0.1:8000", "https://localhost:8443/api", "http://[::1]:9000"])
def test_an_application_grant_may_name_a_loopback_cua_computer_and_its_key_by_name(tmp_path, capsys, url):
    from neuroscifi import cli
    path = tmp_path / "i.sqlite"
    store.create(path, T0).close()
    assert cli.main(["nervous", "grant", "desktop", "Text Editor", "--up-to", "persistent", "--cua", url,
                     "--cua-secret", "CUA_KEY", "--db", str(path)]) == 0
    capsys.readouterr()
    db = store.connect(path)
    try:
        (g,) = authority.load(db)
        assert g.detail["cua"] == url and g.detail["cua_secret"] == "CUA_KEY"
    finally:
        db.close()
    assert cli.main(["nervous", "grants", "--db", str(path)]) == 0
    assert f"with the Cua computer at {url} (its key: the secret CUA_KEY)" in capsys.readouterr().out


@pytest.mark.parametrize("spec, said", [
    ({"cua": "http://192.168.1.20:8000"}, "must be on this machine"),
    ({"cua": "http://example.org"}, "must be on this machine"),
    ({"cua": "http://user:pw@127.0.0.1:8000"}, "must be on this machine"),
    ({"cua": "ftp://127.0.0.1"}, "must be on this machine"),
    ({"cua": "http://127.0.0.1:99999"}, "a URL such as"),
    ({"cua": "http://127.0.0.1:8000", "cua_secret": "hunter2 is the key"}, "named by its stored secret"),
    ({"cua_secret": "CUA_KEY"}, "names the Cua computer"),
])
def test_a_cua_computer_elsewhere_or_a_key_given_as_a_value_is_refused(world, spec, said):
    from neuroscifi.instance.errors import ValidationError
    db, _path, _tmp = world
    with pytest.raises(ValidationError, match=said):
        grant(db, environment="desktop", scope_kind="application", scope_value="Text Editor",
              risk_max="persistent", **spec)
    with pytest.raises(ValidationError, match="not part of a path_prefix grant"):
        grant(db, environment="files", scope_value=str(_tmp), risk_max="persistent", cua="http://127.0.0.1:8000")


def test_the_macos_levels_name_the_missing_pyobjc_packages_and_no_extra():
    from neuroscifi.nervous.levels import input_mac, structure_ax
    for module, package in ((structure_ax, "pyobjc-framework-ApplicationServices"),
                            (input_mac, "pyobjc-framework-Quartz")):
        assert package in module.NO_EXTRA and "not verified on a Mac" in module.NO_EXTRA
        assert "nervous-mac" not in module.NO_EXTRA and "extra" not in module.NO_EXTRA
        assert "nervous-mac" not in (module.__doc__ or "")


# ---- A5's seam: the web level's control facts in the words authority reads (A9) ------------------------------------
def _page_record(**kw):
    """One interactive element as structure_web's page walk records it."""
    out = {"tag": "a", "role": "link", "form": False, "submit": False, "expanded": False, "disclosure": False,
           "href": None, "type": None}
    out.update(kw)
    return out


@pytest.mark.parametrize("record_kw, risk", [
    ({"href": "http://127.0.0.1:8080/item/1"}, "reversible"),                                # a same-grant link
    ({"href": "http://127.0.0.1:9090/item/1"}, "persistent"),                                # another port
    ({"tag": "summary", "role": "button", "disclosure": True}, "reversible"),                 # a disclosure
    ({"tag": "button", "role": "button", "expanded": True}, "reversible"),                   # aria-expanded
    ({"tag": "button", "role": "button", "form": True, "submit": True}, "persistent"),       # a form's Save
    ({"tag": "button", "role": "button", "expanded": True, "form": True}, "persistent"),     # owned by a form
])
def test_a5_the_web_levels_control_facts_are_read_by_authority(record_kw, risk):
    """The evaluator's family A run found every structure_web click read as at least `persistent`: its control facts
    said `form`/`submit`/`expanded`/`disclosure` while authority reads `in_form`/`type`/`aria_expanded`/`role`, so
    A9's lowering never applied and a link to a record under a `navigate` intention was refused (risk_above_verb)."""
    from neuroscifi.nervous.environments import Environment
    from neuroscifi.nervous.levels import Operation, Target, structure_web
    control = structure_web._control(_page_record(**record_kw))
    assert {"role", "in_form"} <= set(control) and not {"form", "submit", "expanded", "disclosure"} & set(control)
    targets = (Target("url", "http://127.0.0.1:8080/"),) + (
        (Target("url", control["href"]),) if control.get("href") else ())
    op = Operation("click", "structure", "navigate", "activate", 0, targets, {"control": control}, "none", None)
    loopback = authority.Grant(id="ng_" + "0" * 32, device="home", environment="web", scope_kind="domain",
                               scope_value="127.0.0.1:8080", risk_max="persistent", origins=("console",),
                               network=False, live_session=False, budget={}, detail={"loopback": 1}, created_at=T0,
                               created_by="owner_cli")
    env = Environment("web", "web:127.0.0.1:8080", "home", loopback.id, None, {})
    assert authority.classify(op, env, loopback) == risk
