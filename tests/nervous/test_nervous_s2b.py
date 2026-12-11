"""Lane S2b, the second security review's fixes (second part): routing by the owner's words (ruling R-14, finding 2),
the step prompt's narratives of the same grant (finding 3), no look by vision once the task must stop (finding 7),
replay-only evidence never validates a skill (finding 9), skill bodies hold no recorded content and cross to a device
without episode ids (finding 10), authority refuses the protected folders per target, an older device's summary is a
refusal, a refused task's report says why, and the notes N1/N2."""
import json

import pytest

from nervous_loopkit import T0, Scripted, World, act, act_task, call, fake_web, grant, handle, individual, run
from neuroscifi.nervous import intent, loop, record

KEY = bytes(range(1, 33))


@pytest.fixture
def db(tmp_path):
    db, _ = individual(tmp_path)
    yield db
    db.close()


def _folder(tmp_path, name):
    path = tmp_path / "places" / name
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def _device(db, n, label, *, state="enrolled"):
    """A device row as the record writes it (a label from before the label rules, when the test says so)."""
    device_id, fingerprint = f"{n:016x}", "-".join([f"{n:04X}"] * 8)
    record.add_device(db, device_id, label, "Ed25519", KEY[:-1] + bytes([n]), fingerprint, T0)
    if state == "enrolled":
        record.approve_device(db, fingerprint, T0 + 1)
    elif state == "revoked":
        record.revoke_device(db, device_id, T0 + 1)
    return device_id


def _files(db, path, device="home"):
    return grant(db, environment="files", scope_value=path, risk_max="persistent", device=device)


def _route(db, objective):
    return loop.route(db, {"objective": objective, "budget": {}}, T0 + 5)


# ---- item 1: routing (finding 2, ruling R-14) -------------------------------------------------------------------------

def test_unquoted_keeps_the_owners_words_and_drops_quoted_text_and_what_a_page_says():
    assert intent.unquoted("Rename the 'Q3 report final' note in my notes folder").split() == \
        ["Rename", "the", "note", "in", "my", "notes", "folder"]
    assert "laptop" not in intent.unquoted('Tidy docs as the page says: "laptop"')
    assert "laptop" not in intent.unquoted("The memo says laptop docs. Then tidy notes")
    assert "tidy notes" in intent.unquoted("The memo says laptop docs. Then tidy notes")
    assert "laptop" not in intent.unquoted("Tidy the “laptop” docs")
    assert intent.unquoted("Bob's laptop: tidy the students' docs") == "Bob's laptop: tidy the students' docs"


def test_a_label_in_the_objective_without_its_place_never_routes_there(db, tmp_path):
    """The review's proof: an enrolled device labelled `report` (before the label rules) took "Tidy my notes folder
    and write a report" with its single grant."""
    notes = _files(db, _folder(tmp_path, "notes"))
    _files(db, _folder(tmp_path, "archive"))
    report = _device(db, 1, "report")
    _files(db, "/srv/elsewhere/docs", device=report)
    found, word, meant = _route(db, "Tidy my notes folder and write a report")
    assert (found.id, word, meant) == (notes, None, ())


def test_a_quoted_label_and_place_route_nothing(db, tmp_path):
    notes = _files(db, _folder(tmp_path, "notes"))
    report = _device(db, 1, "report")
    _files(db, "/srv/elsewhere/final", device=report)
    found, word, _ = _route(db, "Rename the 'Q3 report final' note in my notes folder")
    assert (found.id, word) == (notes, None)
    found, word, _ = _route(db, "Tidy my notes folder as the memo says, report final")
    assert (found.id, word) == (notes, None)


def test_the_owner_naming_the_device_and_its_place_routes_there(db, tmp_path):
    _files(db, _folder(tmp_path, "notes"))
    _files(db, _folder(tmp_path, "archive"))
    laptop = _device(db, 1, "laptop")
    docs = _files(db, "/srv/elsewhere/docs", device=laptop)
    found, word, meant = _route(db, "on the laptop, tidy the docs folder")
    assert (found.id, found.device, word, meant) == (docs, laptop, None, ())


def test_a_pending_or_revoked_device_is_invisible_to_routing(db, tmp_path):
    """The review's denial of service: a pending device labelled `my` made every objective with "my" end
    device_not_granted."""
    notes = _files(db, _folder(tmp_path, "notes"))
    _device(db, 1, "my", state="pending")
    _device(db, 2, "notes", state="revoked")
    found, word, _ = _route(db, "Tidy my notes folder")
    assert (found.id, word) == (notes, None)


def test_a_device_is_never_chosen_by_its_only_grant(db, tmp_path):
    _files(db, _folder(tmp_path, "notes"))
    laptop = _device(db, 1, "laptop")
    _files(db, "/srv/elsewhere/docs", device=laptop)
    assert _route(db, "On the laptop, tidy things up") == (None, "device_not_granted", ())


def test_a_home_place_and_a_device_place_both_named_ask_which_place(db, tmp_path):
    _files(db, _folder(tmp_path, "docs"))
    laptop = _device(db, 1, "laptop")
    _files(db, "/srv/elsewhere/docs", device=laptop)
    assert _route(db, "on the laptop, tidy the docs folder") == \
        (None, "place_unclear", ("docs on your machine", "docs on laptop"))
    desk = _device(db, 2, "desk-pc")
    _files(db, "/srv/other/docs", device=desk)
    found, word, meant = _route(db, "Tidy docs on the laptop and the desk-pc")
    assert (found, word, len(meant)) == (None, "place_unclear", 3)


def test_the_runner_asks_the_one_question_and_acts_nowhere(db, tmp_path):

    from neuroscifi.nervous import words
    path = tmp_path / "i.sqlite"
    _files(db, _folder(tmp_path, "docs"))
    laptop = _device(db, 1, "laptop")
    _files(db, "/srv/elsewhere/docs", device=laptop)
    task_id = act_task(db, "on the laptop, tidy the docs folder")
    gateway = Scripted({"intentions": [], "goal": []})
    out = run(db, path, task_id, gateway)
    assert gateway.requests == []                                   # no model was asked: nothing was planned
    assert (out["result"]["action"]["outcome"], out["result"]["action"]["reason"]) == ("refused", "place_unclear")
    (question,) = [q for (q,) in db.execute("SELECT question FROM pending WHERE scope=?", ("web:action:" + task_id,))]
    assert "Which place did you mean?" in question and "docs on your machine; docs on laptop" in question
    assert words.reason_words("place_unclear") in out["result"]["answer"][0]["text"]


# ---- item 2: the step prompt's narratives come from the same grant, with no value (finding 3, ruling R-16) -------------

def _named(value):
    return {"intentions": [{"verb": "edit", "object": "your name", "expect": [], "parameters": {"name": value}}],
            "goal": [{"p": "value_equals", "target": {"role": "textbox"}, "value": value}]}


def _fill_task(db, path, world, grant_id, value):
    """One task under `grant_id` that types `value`; the narratives its first step prompt carried."""
    world.value = ""
    task_id = act_task(db, f"Fill in your name with {value}", grant=grant_id)
    gateway = Scripted(_named(value), [lambda m: [act(0, "enter_text", handle(m, "Your name"), {"param": "name"})],
                                       [call("finish", summary="ok")]])
    run(db, path, task_id, gateway, factories=fake_web(world))
    step = next(r for r in gateway.requests if r["purpose"] == loop.STEP_PURPOSE)
    return json.loads(step["messages"][1]["content"])["data"]["narratives"]


def test_a_narrative_of_the_same_grant_reaches_the_step_prompt_without_a_value_and_another_grants_never(tmp_path):
    db, path = individual(tmp_path)
    try:
        mine, other = World(8080), World(8081)
        a = grant(db, environment="web", scope_value=mine.domain, loopback=True, risk_max="persistent")
        b = grant(db, environment="web", scope_value=other.domain, loopback=True, risk_max="persistent")
        assert _fill_task(db, path, mine, a, "Zebulon") == []
        told = _fill_task(db, path, mine, a, "Ada")
        assert len(told) == 1 and "Your name" in str(told) and "Zebulon" not in str(told)
        assert _fill_task(db, path, other, b, "Ada") == []          # grant b has its own place: a's tasks stay a's
    finally:
        db.close()


# ---- item 3: a stop between steps costs no capture and no model call (finding 7) --------------------------------------

def _seeing(world, on_ground=None):
    """[vision, input] factories for a desktop application where vision looks (the first look stands for a structure
    read of the application, whichever level looks): a step grounds as a `locate`, and each locate (a screenshot and
    a model call in the real level) is counted in world.calls; the input level performs whatever it is given."""
    from neuroscifi.nervous import environments
    from neuroscifi.nervous import percept as pc
    from neuroscifi.nervous.levels import Effect, Operation
    from neuroscifi.nervous.levels import vision as vision_level

    class FakeVision:
        level, environments = "vision", ("desktop",)

        def __init__(self, context=None):
            pass

        def available(self, env):
            return None

        def perceive(self, env):
            world.calls.append(("perceive", self.level))
            b = pc.Builder("desktop", env.id, env.device)
            b.entity("screen", vision_level.SCREEN_ROLE, "Screen", None, box=(0, 0, 800, 600))
            b.fact("application", "gedit")
            return b.build(env_class=environments.class_of(b), at=T0)

        def ground(self, intention, how, target, value, p):
            if on_ground is not None:
                on_ground()
            return Operation("locate", "vision", intention.verb, how, intention.i, (),
                             {"instruction": intention.object, "size": [800, 600], "application": "gedit"})

        def perform(self, op, env, *, stop):
            world.calls.append(("locate", self.level))
            return Effect("performed", None, 1, {"status": "point", "x": 10, "y": 10})

        def close(self):
            pass

    class FakeInput(FakeVision):
        level = "input"

        def ground(self, intention, how, target, value, p):
            return None

        def perform(self, op, env, *, stop):
            world.calls.append(("perform", self.level))
            return Effect("performed", None, 1, {})

    return [FakeVision, FakeInput]


def test_a_halt_before_a_located_step_costs_no_capture_and_no_model_call(tmp_path):
    """The loop reads the stop after each model turn; the owner's stop that arrives after that read, while the step
    is routed and grounded, must stop the task before vision takes a screenshot and asks its model."""
    from neuroscifi.nervous import cli as nervous_cli
    db, path = individual(tmp_path)
    try:
        w = World()
        grant(db, environment="desktop", scope_value="gedit", risk_max="persistent")
        task_id = act_task(db, "Press save in gedit")
        plan = {"intentions": [{"verb": "navigate", "object": "save", "expect": [], "parameters": {}}], "goal": []}
        gateway = Scripted(plan, [[act(0, "activate", None, None)], [call("finish", summary="ok")]])
        out = run(db, path, task_id, gateway, factories=_seeing(w, lambda: nervous_cli.stop(db, T0 + 20)))
        assert ("perceive", "vision") in w.calls and ("locate", "vision") not in w.calls
        assert (out["status"], out["result"]["action"]["reason"]) == ("cancelled", "halted")
    finally:
        db.close()


# ---- item 4: replay-only evidence never validates a skill (finding 9) -------------------------------------------------

def test_a_skill_eligible_on_replay_alone_is_not_promoted_by_the_validated_gate(tmp_path):
    """6 replays out of 6 give a Wilson lower bound of 0.61: eligible only under an owner-lowered floor (0.60). The
    validated gate leaves such a skill to the owner (one tried in the sandbox as well is promoted as before:
    test_skill_lifecycle.py::test_validated_promotes_without_owner)."""
    import copy
    from nervous_skillkit import Clock, episodes_then_induce, world
    from neuroscifi.nervous import config, skills, trials
    db, path, ws = world(tmp_path)
    clock = Clock()
    try:
        out, _ = episodes_then_induce(db, path, ws, clock)
        lowered = config.NervousConfig(promotion="validated", promotion_floor=0.60, trial_variants=6)

        def replayed(body):
            skill_id = skills.propose(db, body, clock())
            for n in range(6):
                record.add_trial(db, skill_id, "replay", "ne_" + f"{n:032x}", True, None, {}, clock())
            return trials.settle(db, skill_id, clock(), lowered, replay_only=True), skill_id
        body = copy.deepcopy(record.skill(db, out["skill"])["body"])
        body["post"] = []
        settled, only_replayed = replayed(body)
        assert settled["state"] == "eligible" and settled["evidence"]["replay_only"] == 1
        assert skills.promote_validated(db, clock(), lowered) == []
        assert record.skill(db, only_replayed)["state"] == "eligible"           # still the owner's to adopt
        skills.promote(db, only_replayed, clock())                              # which the owner may
        assert record.skill(db, only_replayed)["state"] == "active"
    finally:
        db.close()


# ---- item 5: a skill body holds no recorded content, and crosses to a device without episode ids (finding 10) ---------

RECIPIENT = "bob@example.com"


def _induced_with_a_constant(tmp_path):
    """Three verified renames whose step also expected the place's index to hold RECIPIENT (the same text in every
    source, never a parameter of the plan), then one induction. Returns (db, the induction)."""
    from nervous_skillkit import LAYOUT, NAMES, Clock, rename, world
    from neuroscifi.nervous import config, skills
    db, path, ws = world(tmp_path)
    clock = Clock()
    layout = dict(LAYOUT, **{"index.txt": f"write to {RECIPIENT}\n"})
    actions = []
    for src, dst in NAMES[:3]:
        expect = [{"p": "file_exists", "path": "index.txt"},
                  {"p": "file_contains", "path": "index.txt", "text": RECIPIENT}]
        turns = [lambda m, src=src, expect=expect: [act(0, "move", handle(m, src), None, expect)],
                 [call("finish", summary="done")]]
        actions.append(rename(db, path, ws, src, dst, clock=clock, layout=layout, turns=turns)[1])
    assert {a["outcome"] for a in actions} == {"verified"}
    ep = record.episode(db, actions[-1]["episode"])
    return db, skills.induce(db, ep["intent_class"], ep["env_class"], clock(), config.NervousConfig())


def test_a_constant_the_sources_read_never_enters_a_proposed_body(tmp_path):
    db, out = _induced_with_a_constant(tmp_path)
    try:
        assert out["word"] == "induced"
        body = record.skill(db, out["skill"])["body"]
        assert RECIPIENT not in json.dumps(body)
        assert {"p": "file_exists", "path": "index.txt"} in body["steps"][0]["expect"]   # the place's own file stays
    finally:
        db.close()


def test_a_skill_copy_on_the_wire_holds_no_episode_id_and_the_older_form_is_refused(tmp_path):
    import time
    from neuroscifi.nervous import skills
    from neuroscifi.nervous.mesh import store as device_store
    from neuroscifi.nervous.mesh import sync
    from neuroscifi.webcortex import signing
    db, out = _induced_with_a_constant(tmp_path)
    try:
        now = time.time()
        record.move_skill(db, out["skill"], "proposed", "eligible", "trials_passed", now)
        skills.promote(db, out["skill"], now)
        laptop = _device(db, 1, "laptop")
        record.put_advert(db, laptop, {"levels": {"files": ["cli"]}}, now)
        _files(db, "/srv/elsewhere/docs", device=laptop)
        key = signing.SparkKey.load_or_create(tmp_path / "home.key")
        answer = sync.copies_for(db, record.device(db, laptop), {}, key, now)
        (copy,) = answer["skills"]
        wire = json.dumps(answer)
        body = record.skill(db, out["skill"])["body"]
        assert body["held"] or body["sources"]                     # what the home keeps
        assert not {"sources", "held"} & set(copy["body"]) and "ne_" not in wire and RECIPIENT not in wire
        device = device_store.connect(tmp_path / "device.sqlite")
        try:
            assert sync.apply(device, answer, key.public, now) == {"stored": 1, "dropped": 0, "refused": 0}
            older = sync._sign(key, dict(copy, version=2, body=dict(copy["body"], held=body["held"])))
            assert sync.apply(device, {"skills": [older]}, key.public, now)["refused"] == 1
        finally:
            device.close()
    finally:
        db.close()


# ---- item 6: authority refuses a protected folder per target, whatever a grant row says (S2a's finding) ---------------

def _stale_grant(db, folder, tmp_path):
    """A files grant row over `folder`, written past grants.grant (which refuses it): a stale or hand-edited row."""
    from neuroscifi.instance import store
    legit = _files(db, _folder(tmp_path, "legit"))
    columns = record.GRANT_COLUMNS
    picked = ", ".join("?" if c in ("id", "scope_value") else c for c in columns)
    stale = "ng_" + "5" * 32
    with store.write(db):
        db.execute(f"INSERT INTO nervous_grants({', '.join(columns)}) SELECT {picked} FROM nervous_grants WHERE id=?",
                   (stale, str(folder), legit))
    return stale


def _read(target):
    from nervous_testkit import Env, Op, path
    return Op(kind="read_file", level="cli", verb="discover", how="read", targets=(path(target),)), Env(kind="files")


def test_a_target_inside_a_protected_folder_is_out_of_scope_whatever_the_grant_row_says(tmp_path, monkeypatch):
    from nervous_testkit import decide, task
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True)
    (home / ".ssh" / "id_ed25519").write_text("key\n")
    (home / "notes.txt").write_text("notes\n")
    monkeypatch.setenv("HOME", str(home))
    db, path = individual(tmp_path)
    try:
        looking = task(ceiling="observe", intentions={0: "discover"})
        _stale_grant(db, tmp_path, tmp_path)        # holds the individual's file, its checkpoints and the home
        decision = decide(db, *_read(path), the_task=looking)
        assert (decision.allowed, decision.reason) == (False, "out_of_scope")
        decision = decide(db, *_read(tmp_path / "i.checkpoints" / "x"), the_task=looking)
        assert (decision.allowed, decision.reason) == (False, "out_of_scope")
        decision = decide(db, *_read(home / ".ssh" / "id_ed25519"), the_task=looking)    # inside the stale grant
        assert (decision.allowed, decision.reason) == (False, "out_of_scope")
        decision = decide(db, *_read(home / "notes.txt"), the_task=looking)               # the rest stays allowed
        assert decision.allowed, decision
    finally:
        db.close()


# ---- item 9: a refused task's report -----------------------------------------------------------------------------------

@pytest.mark.parametrize("reason", [None, "not_a_word", "out_of_scope", "risk_above_grant"])
@pytest.mark.parametrize("performed", [0, 2])
def test_a_refused_report_says_what_was_refused_and_why_never_the_final_check(reason, performed):
    from neuroscifi.nervous import report, words
    asked = "Delete the reports folder in docs"
    rep = report.build(objective=asked, outcome="refused", channel="none", episode=None, steps=performed,
                       levels=(), reason=reason, performed=performed)
    text = rep["answer"][0]["text"]
    assert f"({asked})" in text and "final check" not in text and words.REASON_WORDS[None] not in text
    said = words.REASON_WORDS[reason] if reason is not None and reason in words.REASON_WORDS else report.REFUSED_WORDS
    assert f" because {said}." in text and rep["action"]["reason"] == reason
    assert text.startswith("Your Neuro agent did not do what was asked" if not performed else
                           "Your Neuro agent stopped before finishing what was asked")


def test_a_failed_report_keeps_the_final_check_phrase():
    from neuroscifi.nervous import report
    rep = report.build(objective="Rename a.txt", outcome="failed", channel="none", episode=None, steps=1,
                       levels=(), reason=None)
    assert "did not pass the final check" in rep["answer"][0]["text"]                  # not a refusal: unchanged


# ---- item 10: review 2 notes N1 and N2 ---------------------------------------------------------------------------------

def _screen(items, at=0.0, flagged=()):
    from neuroscifi.nervous import percept
    b = percept.Builder("web", "web:ng_s", "home")
    hs = {}
    for path, role, name, box, parent in items:
        hs[path] = b.entity(path, role, name, None, parent=hs.get(parent), box=box)
        if role == "button":
            b.affordance(hs[path], ("navigate", "organize"), ("input", "structure"))
    b.flagged |= {hs[p] for p in flagged}
    b.fact("url", "http://127.0.0.1:8000/x")
    return b.build(env_class="0" * 16, at=at), hs


def test_n1_a_structure_percept_older_than_the_screenshot_never_agrees():
    from neuroscifi.nervous.levels import Effect, Operation, vision
    from neuroscifi.nervous.organs import grounding
    p, _ = _screen([("b", "button", "Delete", (10, 10, 40, 20), None)], at=100.0)
    locate = Operation("locate", "vision", "organize", "activate", 0, (), {"instruction": "the delete button"},
                       target="0" * 12, idempotent=True)
    op = vision.input_operation(locate, Effect("performed", None, 5, {"status": "point", "x": 20, "y": 15}))
    assert grounding.confirm(op, p)[1] == "agreed"
    assert grounding.confirm(op, p, not_before=100.0)[1] == "agreed"            # taken at the screenshot or after
    assert grounding.confirm(op, p, not_before=100.5) == (None, "disagreed")      # older: its boxes may be stale


def test_n2_a_heal_never_retargets_when_the_role_and_name_appear_twice():
    from neuroscifi.nervous.intent import Intention
    from neuroscifi.nervous.organs import actioncache
    save = Intention(0, "organize", "Save", {})
    p, hs = _screen([("main", "region", "Profile", None, None), ("main/a", "button", "Save", None, "main")])
    cache = actioncache.ActionCache()
    cache.store("o", save, "activate", hs["main/a"], p)
    # two Saves: the anchors would choose the one in the region, and a planted lookalike can sit there too: a miss
    two, _ = _screen([("main", "region", "Profile", None, None), ("main/g", "group", "New", None, "main"),
                      ("main/g/a", "button", "Save", None, "main/g"), ("side", "complementary", "Ad", None, None),
                      ("side/a", "button", "Save", None, "side")])
    assert cache.replay("o", save, "activate", two) is None
    # a flagged lookalike counts: the role and name still appear twice
    flagged, _ = _screen([("main", "region", "Profile", None, None), ("main/h", "group", "Other", None, "main"),
                          ("main/h/a", "button", "Save", None, "main/h"), ("x", "group", "X", None, None),
                          ("x/a", "button", "Save", None, "x")], flagged=("x/a",))
    assert cache.replay("o", save, "activate", flagged) is None
    one, _ = _screen([("main", "region", "Profile", None, None), ("main/f", "form", "Edit", None, "main"),
                      ("main/f/a", "button", "Save", None, "main/f")])
    assert cache.replay("o", save, "activate", one).word == "healed"            # one Save: healed
