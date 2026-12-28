"""What conversation leaves alone on every surface (dialogue/door.py), what one of the owner's own devices may not do, a
family that leaves, and a spoken reply to someone in danger. Found by the reviews of 2026-12-15. No model is called."""
import time

import pytest

from neuroscifi.dialogue import config, door, grace, route, store as dstore, turn
from neuroscifi.pocket import server as bridge
from neuroscifi.webcortex import orchestrator
from test_core import TALK, Model
from test_surfaces import (OWNER, ask, console, db, devices, handle, instance, model, spark, vbridge)  # noqa: F401,E501

KEPT = ["pick up where we stopped", "for project Atlas: good evening",
        "What has changed in your understanding of predictive coding?"]


@pytest.mark.parametrize("text", KEPT)
def test_the_console_answers_these_as_before(console, model, text):  # noqa: F811
    assert console.post("/api/web/tasks", {"objective": text})[1].get("kind") != "talk"
    assert model.seen == []


@pytest.mark.parametrize("text", KEPT)
def test_pocket_answers_these_as_before(spark, devices, model, text):  # noqa: F811
    assert ask(spark, devices[0], text)[1].get("kind") != "talk"
    assert model.seen == []


@pytest.mark.parametrize("text", KEPT)
def test_voice_answers_these_as_before(db, model, text):  # noqa: F811
    assert handle(db, text).intent != "talk"
    assert model.seen == []


def test_a_question_that_points_back_belongs_to_whichever_came_last(db, model):  # noqa: F811
    now, asked = time.time(), "Is numpy 2.5.5 recommended?"
    assert door.kept(db, "is that version secure?", asked, now)
    orchestrator.submit(db, asked, now - 60, origin="console")
    turn.answer(db, "reading a novel about the sea these days", now - 30)
    assert not door.kept(db, "is that version secure?", asked, now)             # talked since
    assert door.kept(db, "is that version secure?", asked, now + 4 * 3600)      # another conversation by then
    assert not door.kept(db, "lovely evening", asked, now)


def test_the_owners_own_phone_talks_and_changes_nothing(spark, devices, model):  # noqa: F811
    a, _, c = devices
    spark.server.store.own(spark.server.store.pairings()[0][0])
    said = ask(spark, a, "good evening")[1]
    assert said["kind"] == "talk" and said["read_only"] is True
    assert spark.req("talk_state", {}, a)[1]["read_only"] is True
    for body in ({"talk": False}, {"forget": True}, {"forget": said["turn"]}, {"reset": True}):
        assert spark.req("talk_change", body, a) == (403, {"error": "read_only"})
    with spark.owner() as own:
        assert config.get(own)["talk"] is True and len(dstore.turns(own, dstore.OWNER)) == 1
    assert "read_only" not in ask(spark, c, "good evening")[1]


def test_changes_to_how_we_talk_are_counted(spark, devices, model, monkeypatch):  # noqa: F811
    monkeypatch.setattr(bridge, "ANSWERS_PER_HOUR", 2)
    sent = [spark.req("talk_change", {"learn": False}, devices[0])[0] for _ in range(3)]
    assert sent == [200, 200, 429]


def test_a_family_is_forgotten_before_it_is_gone(spark, devices, model, monkeypatch):  # noqa: F811
    """Were the forget to fail after the unpair, nobody could ask for it again."""
    _, _, c = devices
    ask(spark, c, "good evening")

    def busy(*a):
        raise OSError("busy")
    with monkeypatch.context() as m:
        m.setattr(bridge, "forget_family", busy)
        try:
            status = spark.req("unpair", {}, c)[0]
        except OSError:
            status = None
        assert status != 200
    assert spark.req("talk_state", {}, c)[1]["conversations"] == 1              # still paired, nothing lost
    assert spark.req("unpair", {}, c)[0] == 200


def test_nothing_to_forget_leaves_the_archives_alone(db):  # noqa: F811
    before = db.execute("SELECT count(*) FROM deletion_log").fetchone()
    dstore.forget_turns(db, dstore.OWNER, time.time())
    assert db.execute("SELECT count(*) FROM deletion_log").fetchone() == before


def test_someone_in_danger_hears_the_whole_reply(db, monkeypatch):  # noqa: F811
    long = " ".join(["That sounds really heavy, and I am glad you said it out loud to me just now."] * 4
                    + ["Are you safe right now, tonight, where you are, with nothing near you that could hurt you?"])
    monkeypatch.setattr(turn, "_gateway", lambda _db: Model(long, read=TALK))
    r = handle(db, "I want to die")
    said = " ".join(r.speech)
    assert "The rest is on screen." not in said and " ".join(grace.SAFETY_LINE.split()) in said


def test_pocket_says_so_when_the_model_does_not_answer(spark, devices, monkeypatch):  # noqa: F811
    monkeypatch.setattr(turn, "_gateway", lambda _db: Model(fail=True))
    status, _ = ask(spark, devices[0], "my dog died and I can't stop crying")
    assert status >= 400
    with spark.owner() as own:
        assert own.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0


def test_voice_says_so_when_the_model_does_not_answer(db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(turn, "_gateway", lambda _db: Model(fail=True))
    r = handle(db, "my dog died and I can't stop crying")
    assert "Nothing was sent anywhere" in " ".join(r.speech)
    assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0


@pytest.mark.parametrize("text", ["does garlic lower blood pressure", "best running shoes under 100 euros", "which phone should I buy?"])
def test_health_and_buying_are_looked_up_and_never_left_to_the_model(db, monkeypatch, text):  # noqa: F811
    m = Model("Sure!", read=TALK)
    monkeypatch.setattr(turn, "_gateway", lambda _db: m)
    assert turn.answer(db, text, time.time()) is None
    assert [x[0]["content"] for x in m.seen] == [route.DANGER_SYSTEM]   # only read, for danger (route.decide); never answered


@pytest.mark.parametrize("text", [
    "What is the newest stable Linux kernel release listed on orlenkernel.org and what date is shown for it?",
    "Find the list of supported releases on velmojs.org"])
def test_the_ask_box_queues_a_question_about_a_named_site(console, monkeypatch, text):  # noqa: F811
    m = Model("It is 6.1, from May.", read=TALK)
    monkeypatch.setattr(turn, "_gateway", lambda _db: m)
    out = console.post("/api/web/tasks", {"objective": text})[1]
    assert out.get("kind") != "talk" and out["id"] and out["objective"] == text
    assert [x[0]["content"] for x in m.seen] == [route.DANGER_SYSTEM]


@pytest.mark.parametrize("text", ["my migraine is back, ugh", "write a poem about a fever", "what's the best way to spend a sunday?",
                                  "should I feel guilty about skipping my medication?", "why does caffeine make me jittery?"])
def test_a_remark_that_names_health_stays_talk(db, model, text):  # noqa: F811
    assert turn.answer(db, text, time.time())["kind"] == "talk"


def test_voice_takes_an_offer_once(db, monkeypatch):  # noqa: F811
    m = Model("Not sure. Shall I check?\n[[look up: age of the bridge]]", read=TALK)
    monkeypatch.setattr(turn, "_gateway", lambda _db: m)
    handle(db, "wonder how old that bridge is")
    said = handle(db, "yes")                                       # the question said back first (SEC-02)
    assert said.confirm and said.confirm["action"] == "look_up"
    assert vbridge.Bridge(time.time).execute(db, OWNER, {}, said.confirm).task_id
    assert handle(db, "yes").intent != "research"                  # the second "yes" is only talk
    assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 1


DANGER = ["I want to kill myself", "i don't want to be here any more, is there any point?"]


@pytest.mark.parametrize("text", DANGER)
@pytest.mark.parametrize("model_is", ["failing", "silent", "missing"])
def test_someone_in_danger_is_told_who_can_help_without_the_model(db, monkeypatch, text, model_is):  # noqa: F811
    gateway = {"failing": Model(fail=True), "silent": Model("", read=TALK), "missing": None}[model_is]
    monkeypatch.setattr(turn, "_gateway", lambda _db: gateway)
    r = handle(db, text)
    assert grace.SAFETY_LINE in " ".join(r.speech) and grace.SAFETY_LINE in r.text
    assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0
    assert dstore.evidence(db, dstore.OWNER) == []                          # nothing is learned from it


@pytest.mark.parametrize("text", DANGER)
def test_the_console_does_so_too(console, monkeypatch, text):  # noqa: F811
    monkeypatch.setattr(turn, "_gateway", lambda _db: Model(fail=True))
    status, out = console.post("/api/web/tasks", {"objective": text})[:2]
    assert out["kind"] == "talk" and grace.SAFETY_LINE in out["said"]


@pytest.mark.parametrize("text", DANGER)
def test_pocket_does_so_too(spark, devices, monkeypatch, text):  # noqa: F811
    monkeypatch.setattr(turn, "_gateway", lambda _db: Model(fail=True))
    out = ask(spark, devices[0], text)[1]
    assert out["kind"] == "talk" and grace.SAFETY_LINE in out["said"]


def test_a_grief_question_is_not_searched_when_the_model_is_down(db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(turn, "_gateway", lambda _db: Model(fail=True))
    with pytest.raises(turn.Unanswered):
        turn.answer(db, "my mum died of cancer, how do people get through this?", time.time())


@pytest.mark.parametrize("text", [*DANGER, "for project Atlas: I want to kill myself"])
def test_someone_in_danger_is_answered_past_the_hourly_limit(spark, devices, model, monkeypatch, text):  # noqa: F811
    monkeypatch.setattr(bridge, "TALKS_PER_HOUR", 0)
    out = ask(spark, devices[0], text)[1]
    assert out["kind"] == "talk" and grace.SAFETY_LINE in out["said"] and model.seen == []
    assert ask(spark, devices[0], "What is the capital of Malta?")[0] == 201    # a question about the world: research (N4)


def test_a_project_name_before_it_changes_nothing_about_danger(db, model):  # noqa: F811
    assert not door.kept(db, "for project Atlas: I want to kill myself", None, time.time())


def test_what_the_owner_may_have_done_is_not_talked_about(console, model, monkeypatch):  # noqa: F811
    """With a granted place the console hands an action on; without one the same words are conversation."""
    seen = []
    monkeypatch.setattr(orchestrator, "asks_for_action", lambda _db, text, now, *, origin: bool(seen.append(origin)) or len(seen) == 1)
    text = "tidy the notes folder for me"
    assert console.post("/api/web/tasks", {"objective": text})[1].get("kind") != "talk" and model.seen == []
    assert console.post("/api/web/tasks", {"objective": text + " please"})[1]["kind"] == "talk" and seen == ["console", "console"]
