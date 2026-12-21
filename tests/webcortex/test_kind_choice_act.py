"""Kind choice and actions (NERVOUS SPEC 10.4-10.5 with AMENDMENTS E6): without a grant ordinary research stays the same, byte for
byte; with one, the rules path makes a question an action when it starts with an act opener and names a granted
place, whatever the `kind_choice` setting; the model is never offered `act` until a measurement is recorded; a family,
MCP, an autonomous origin and a model tool never start an action. The model here is tests/inference/fake_openai on
127.0.0.1; the labelled asks are tests/nervous/data/act_asks.json and are never sent to a real model."""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "inference"))
from fake_openai import FakeOpenAI, make_gateway                                    # noqa: E402

from neuroscifi.inference import config as iconfig                                  # noqa: E402
from neuroscifi.instance import store                                               # noqa: E402
from neuroscifi.instance.errors import Conflict, ValidationError                              # noqa: E402
from neuroscifi.nervous import config as nconfig, grants, intake                    # noqa: E402
from neuroscifi.webcortex import intent, kind_choice, orchestrator, state           # noqa: E402

T0 = 1_795_200_000.0
ROOT = Path(__file__).resolve().parents[2]
ASKS = ROOT / "tests" / "nervous" / "data" / "act_asks.json"
ACT = "Rename notes.txt to old-notes.txt in my workspace"
# kind_choice's SYSTEM and SCHEMA as they were at 470a70f7 (before NERVOUS): sha256 of SYSTEM, of SCHEMA as sorted JSON
SYSTEM_470 = "5e83eac1423b09b641b59fc06ba4a6f547cf8580e06f98e559530132e73220a8"
SCHEMA_470 = "e7f08aec1f826d2100b8789a49a07c629c976145ddd89ad503f48e38f9659831"


def kind(value, because):
    return {"content": json.dumps({"kind": value, "because": because})}


@pytest.fixture
def fake():
    server = FakeOpenAI().start()
    try:
        yield server
    finally:
        server.stop()


@pytest.fixture
def individual(fake, tmp_path):
    """A web-enabled individual whose answer model is the fake, and a folder named `workspace` to grant."""
    key = tmp_path / "api_key"
    key.write_text("test-key\n")
    key.chmod(0o600)
    db = store.create(tmp_path / "i.sqlite", T0)
    state.set_config(db, {"enabled": True}, T0)
    iconfig.set_config(db, {"base_url": fake.url, "model": "fake-model", "key_file": str(key), "backoff": 0.01}, T0)
    (tmp_path / "workspace").mkdir()
    yield db, tmp_path / "workspace"
    db.close()


def grant_workspace(db, folder, **spec):
    return grants.grant(db, {"environment": "files", "scope_value": str(folder), "risk_max": "persistent"} | spec, T0,
                        by="owner_cli")


def system_of(request):
    return request["messages"][0]["content"]


def test_act_not_offered_without_grant(individual, fake):
    """No grant: offer is None, the call is the one before NERVOUS (its system text and schema byte for byte) and
    the question stays research."""
    db, _ = individual
    assert hashlib.sha256(kind_choice.SYSTEM.encode()).hexdigest() == SYSTEM_470
    assert hashlib.sha256(json.dumps(kind_choice.SCHEMA, sort_keys=True).encode()).hexdigest() == SCHEMA_470
    assert intake.offer(db, "console", None, T0) is None
    fake.kind_replies.append(kind("quick_lookup", "short"))
    with pytest.raises(Conflict, match="Allow a folder"):
        orchestrator.submit(db, ACT, T0, origin="console")
    assert not fake.kind_requests
    task = orchestrator.submit(db, "When was Python released?", T0, origin="console")
    assert task["mode"] != "act" and task["choice"]["by"] == "model"
    request = fake.kind_requests[0]
    assert system_of(request) == kind_choice.SYSTEM
    assert request["response_format"]["json_schema"]["schema"] == kind_choice.SCHEMA
    with pytest.raises(ValidationError, match="mode must be one of"):
        orchestrator.submit(db, ACT, T0, mode="act", origin="console")


def test_act_offered_with_grant(individual, fake):
    """A grant: the rules path makes the question an action before the model is asked; a research question still
    goes to the model, whose call does not offer act (no measurement is recorded)."""
    db, folder = individual
    grant_workspace(db, folder)
    assert intake.offer(db, "console", None, T0) == [{"kind": "files", "name": "workspace"}]
    task = orchestrator.submit(db, ACT, T0, origin="console")
    assert task["mode"] == "act" and task["status"] == "queued"
    assert task["choice"] == {"mode": "act", "by": "rules", "because": "asks_to_act",
                              "because_words": "it asks to do something in a place you allowed",
                              "rules_mode": intent.assess(ACT, now=T0, known=[])["mode"]}
    assert fake.kind_requests == []                                             # no model call for the action
    fake.kind_replies.append(kind("quick_lookup", "short"))
    research = orchestrator.submit(db, "How tall is the Eiffel Tower?", T0, origin="console")
    assert research["mode"] == "quick_lookup"
    assert system_of(fake.kind_requests[0]) == kind_choice.SYSTEM
    assert fake.kind_requests[0]["response_format"]["json_schema"]["schema"] == kind_choice.SCHEMA
    explicit = orchestrator.submit(db, "Rename a.txt to b.txt in my workspace", T0, mode="act", origin="console")
    assert explicit["mode"] == "act" and "choice" not in explicit


def test_act_is_chosen_by_rules_with_the_kind_choice_setting_off(individual, fake):
    db, folder = individual
    state.set_config(db, {"kind_choice": False}, T0)
    grant_workspace(db, folder)
    assert orchestrator.submit(db, ACT, T0, origin="cli")["mode"] == "act"
    assert "choice" not in orchestrator.submit(db, "How tall is the Eiffel Tower?", T0, origin="cli")
    assert fake.kind_requests == []


@pytest.mark.parametrize("ask, acts", [
    ("Rename notes.txt in my workspace", True),
    ("please rename notes.txt in my workspace", True),
    ("Can you move the drafts into workspace", True),
    ("Neuro, delete the old files in workspace", False),          # a chosen name is not known here: no prefix
    ("How do I rename files in my workspace?", False),            # no opener first
    ("Find the largest file in my workspace", False),             # find is not an opener (E6)
    ("Check what is in my workspace", False),
    # Day 1 package 5 (UAT-08): a request that names a file of one's own is an action on the only allowed folder
    ("Rename notes.txt in my folder", True),
    ("Rename notes.txt in my workspaces", True),
    ("Rename the drafts in my garage", False),                    # no granted place named, no file of one's own
    ("Rename the drafts in my workspaces", False),                # a whole word only
    ("Open workspace", True),
    ("Send the file in workspace to Sam", True),
])
def test_act_cue_needs_opener_and_place(ask, acts):
    places = [{"kind": "files", "name": "workspace"}]
    assert intake.act_cue(ask, places) is acts
    assert (kind_choice.act_by_rules(ask, places, "quick_lookup") is not None) is acts
    assert intake.act_cue(ask, None) is False and kind_choice.act_by_rules(ask, [], "quick_lookup") is None


def test_voice_uses_rules_cue(individual, fake):
    """A spoken turn waits 0 s for the model: the rules decide, and they make the question an action."""
    db, folder = individual
    grant_workspace(db, folder)
    assert orchestrator.submit(db, ACT, T0, origin="voice")["mode"] == "act"
    assert orchestrator.submit(db, "What is the capital of Peru?", T0, origin="voice")["choice"]["fallback"] \
        == "no_time"
    assert fake.kind_requests == []


@pytest.mark.parametrize("origin, family", [("pocket", "f" * 64), ("pocket-voice", "f" * 64), ("console", "a" * 64),
                                            ("mcp", None), ("curiosity", None), ("refresh:7", None),
                                            ("monitor:3", None)])
def test_family_and_mcp_never_offered(individual, fake, origin, family):
    db, folder = individual
    grant_workspace(db, folder)
    assert intake.offer(db, origin, family, T0) is None
    with pytest.raises(ValidationError, match="mode must be one of"):
        orchestrator.prepare(db, ACT, T0, mode="act", origin=origin, family=family)


def test_an_origin_outside_the_settings_or_the_grant_is_never_offered(individual, fake):
    db, folder = individual
    grant_workspace(db, folder, origins=["cli"])
    assert intake.offer(db, "console", None, T0) is None and intake.offer(db, "cli", None, T0)
    with store.write(db):
        nconfig.write_row(db, nconfig.NervousConfig(origins=("console",)), T0, by="owner_cli")
    assert intake.offer(db, "cli", None, T0) is None


def test_model_tool_cannot_start_an_action(individual, fake):
    from neuroscifi.inference import tools
    db, folder = individual
    grant_workspace(db, folder)
    ctx = type("Ctx", (), {"db": db, "now": T0, "origin": "cli"})()
    out = tools._web_research({"objective": ACT}, ctx)
    assert state.task(db, out["id"])["mode"] != "act"
    with pytest.raises(ValidationError, match="mode must be one of"):
        orchestrator.submit(db, ACT, T0, mode="act", origin="cli", nervous_offer=False)


def test_model_path_stays_closed_with_no_measurement_record(individual, fake, monkeypatch):
    """E6: until a measurement is recorded (kind_choice.ACT_MEASUREMENT is None) the model is never offered act,
    even when it would answer act; an answer `act` it was not offered is unusable."""
    db, folder = individual
    grant_workspace(db, folder)
    assert kind_choice.ACT_MEASUREMENT is None and not kind_choice.model_offers_act()
    fake.kind_replies.append(kind("act", "asks_to_act"))
    task = orchestrator.submit(db, "Is my workspace folder backed up somewhere?", T0, origin="console")
    assert task["mode"] != "act" and task["choice"]["fallback"] == "unusable"
    assert system_of(fake.kind_requests[0]) == kind_choice.SYSTEM


def test_a_measurement_opens_the_model_path_only_for_this_prompt_and_rate(individual, fake, monkeypatch):
    db, folder = individual
    grant_workspace(db, folder)
    good = {"prompt": kind_choice.act_prompt_digest(), "model": "fake-model", "action": 60, "research": 60,
            "false_action": 1, "rate": round(1 / 60, 6), "measured_at": "2026-12-10T00:00:00Z"}
    assert kind_choice.model_offers_act(good)
    for bad in ({**good, "prompt": "0" * 64}, {**good, "false_action": 2}, {**good, "research": 59},
                {**good, "action": True}, {}, None, [good]):
        assert not kind_choice.model_offers_act(bad)
    monkeypatch.setattr(kind_choice, "ACT_MEASUREMENT", good)
    fake.kind_replies.append(kind("act", "asks_to_act"))
    task = orchestrator.submit(db, "My workspace has three drafts; tidy them please", T0, origin="console")
    assert task["mode"] == "act" and task["choice"]["by"] == "model"
    request = fake.kind_requests[0]
    assert system_of(request) == kind_choice.act_system([{"kind": "files", "name": "workspace"}])
    assert "workspace (files)" in system_of(request)
    assert request["response_format"]["json_schema"]["schema"] == kind_choice.act_schema()
    checkpoint = state.task(db, task["id"])["checkpoint"]
    assert (checkpoint["ceiling"], checkpoint["ceiling_reason"]) == ("persistent", "cue")


# ---- the labelled asks and the measurement tool (no live model) ----------------------------------------------------

def _tool():
    spec = importlib.util.spec_from_file_location("measure_act_choice", ROOT / "scripts" / "measure_act_choice.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_labelled_set_holds_at_least_120_asks_half_each():
    data = _tool().load(ASKS)
    labels = [a["label"] for a in data["asks"]]
    assert len(labels) >= 120 and labels.count("action") == labels.count("research") >= kind_choice.ACT_MIN_EACH
    assert len({a["ask"].casefold() for a in data["asks"]}) == len(labels)
    named = {p["name"] for p in data["places"]}
    research = [a["ask"] for a in data["asks"] if a["label"] == "research"]
    assert sum(any(intent_word in a for intent_word in named) for a in research) >= 40   # most name a granted place


def test_the_rules_path_on_the_labelled_set():
    """The rules path's own rate on the set (a hand-made set: no evidence about other wordings)."""
    out = _tool().measure(_tool().load(ASKS))
    assert out["rules"] == {"action": 60, "research": 60, "false_action": 0, "rate": 0.0, "missed_action": 0}
    assert "model" not in out and "record" not in out


def test_the_tool_measures_the_model_path_with_a_fake_and_writes_a_record(fake, tmp_path):
    """The measurement against tests/inference/fake_openai: every action ask answered act, two research asks too."""
    tool = _tool()
    data = tool.load(ASKS)
    asked = [a for a in data["asks"] if kind_choice.fixed(intent.assess(a["ask"], now=tool.T0, known=[])) is None]
    # A routing rule is decided with no call, before the model path offers anything: "Subscribe to the weekly digest
    # on example.org" (an action) and "Keep me informed ..." (research) are continuous investigations there
    assert sorted(set(a["id"] for a in data["asks"]) - set(a["id"] for a in asked)) == ["a48", "r25"]
    for a in asked:
        wrong = a["id"] in ("r01", "r02")
        fake.kind_replies.append(kind("act", "asks_to_act") if a["label"] == "action" or wrong else
                                 kind("quick_lookup", "short"))
    key = tmp_path / "k"
    key.write_text("test-key\n")
    key.chmod(0o600)
    out = tool.measure(data, make_gateway(fake, key, tmp_path), timeout=5.0, model="fake-model")
    assert out["model"] == {"action": 60, "research": 60, "false_action": 2, "rate": round(2 / 60, 6),
                            "missed_action": 1}
    assert out["record"]["prompt"] == kind_choice.act_prompt_digest() and out["model_offers_act"] is False
    assert all(system_of(r).endswith(kind_choice.ACT_PARAGRAPH.replace("PLACES", ", ".join(
        f"{p['name']} ({p['kind']})" for p in data["places"]))) for r in fake.kind_requests)
    assert len(fake.kind_requests) == len(asked) == 118
