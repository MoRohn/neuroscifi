"""The console's Rest card routes (continual-learning I1b; spec section 12) over real HTTP: GET /api/rest is the card's
data in the sentences `nsf rest` and `nsf growth` use, POST /api/rest/{config, undo, timing} are the owner's switch, the
learning gate's undo and the timing commands. Owner session only: a paired Pocket device or a request without the
session token or from another origin can neither read nor change anything. A read changes no stored row."""
from contextlib import closing
from pathlib import Path
import sys
import threading
import time

import pytest

for folder in ("growth", "rest", ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / folder))

import chainkit as ck  # noqa: E402
from neuroscifi.console import server  # noqa: E402
from neuroscifi.growth import cli as growth_cli, view as growth_view  # noqa: E402
from neuroscifi.instance import learning_gate, store  # noqa: E402
from neuroscifi.nervous import record, skills  # noqa: E402
from neuroscifi.rest import cli as rest_cli, config, observe, view  # noqa: E402
from test_console_api import TOKEN, Client  # noqa: E402
from test_pocket_research import Spark  # noqa: E402

WRITES = ("config", "undo", "timing")
BODIES = {"config": {"enabled": True}, "undo": {"id": "go_" + "0" * 32}, "timing": {"action": "off"}}


def serve(path, clock):
    srv = server.ConsoleServer(path, 0, token=TOKEN, clock=clock)
    srv.last_sweep = time.monotonic()          # (a GET's own expiry sweep is the console's, not the card's)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    client = Client(srv, path)
    client.post("/api/sleep/now", {"x": 1})    # (a file's first POST settles one-time rows of the console's own)
    return srv, client


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A skill learned in a real Rest period from three typed requests (tests/growth/chainkit.py)."""
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    world.rested()
    ck.in_use_once(world)
    srv, client = serve(world.path, world.clock)
    world.client = client
    yield world
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def fresh(tmp_path):
    path = tmp_path / "fresh.sqlite"
    store.create(path, time.time() - 86400.0).close()
    srv, client = serve(path, time.time)
    yield client
    srv.shutdown()
    srv.server_close()


def rows(path):
    with closing(store.connect(path)) as db:
        return list(db.iterdump())


def settings(path):
    with closing(store.connect(path)) as db:
        return config.load(db)


# ---- what the card is told -------------------------------------------------------------------------------------------

def test_a_new_individual_says_rest_is_off_and_nothing_else(fresh):
    card = fresh.ok("GET", "/api/rest")
    assert card["on"] is False and card["mode"] == "off"
    assert card["state"] == ["Rest is off."] and card["problem"] is None
    assert card["ran"] == ["Nothing to report: Rest has not run in the last 7 days."]
    assert card["groups"] == [] and card["timing"] is None


def test_the_record_says_what_was_learned_with_its_reason_and_when_it_ran(world):
    card = world.client.ok("GET", "/api/rest")
    assert card["on"] is True and card["state"][0] == "Rest is on."
    assert any(line.startswith("It waits ") for line in card["state"])
    assert card["ran"][0].startswith("In the last 7 days Rest ran 1 time, with ")
    assert card["ran"][1].startswith("It last ran on ")
    (learned,) = [g for g in card["groups"] if g["group"] == "learned"]
    assert learned["heading"] == "Learned"
    (item,) = learned["items"]
    assert item["id"] == world.opportunity["id"] and item["undo"] is True
    assert item["words"] == "A procedure to organize in your folders"
    assert item["because"] == "Noticed because " + growth_view.NEEDS[world.opportunity["source"]] + "."
    assert card["timing"]["on"] is True and card["timing"]["lines"][0].startswith("Timing is on:")
    assert "nsf " not in repr(card)                              # plain words: no terminal command on the page


def test_reading_the_card_changes_no_stored_row(world, fresh):
    before = rows(world.path), rows(fresh.path)
    world.client.ok("GET", "/api/rest")
    fresh.ok("GET", "/api/rest")
    assert (rows(world.path), rows(fresh.path)) == before


def test_a_damaged_setting_is_said_and_read_as_off(fresh):
    with closing(store.connect(fresh.path)) as db, store.write(db):
        db.execute("INSERT INTO meta(key,value) VALUES('rest','{')")
    card = fresh.ok("GET", "/api/rest")
    assert card["on"] is False and card["problem"].startswith("Your saved Rest settings")


# ---- the switch ------------------------------------------------------------------------------------------------------

def test_the_switch_turns_rest_on_and_off_and_records_who(fresh):
    out = fresh.ok("POST", "/api/rest/config", {"enabled": True})
    assert out["said"][0] == "Rest is on." and out["rest"]["on"] is True
    loaded = settings(fresh.path)
    assert loaded.config.enabled is True and loaded.set_by == "owner:console"
    out = fresh.ok("POST", "/api/rest/config", {"enabled": False})
    assert out["said"][0] == "Rest is off." and settings(fresh.path).config.enabled is False


def test_the_card_says_when_learning_is_set_to_sleep_only_and_the_switch_brings_the_breaks_back(fresh):
    fresh.ok("POST", "/api/rest/config", {"enabled": True})
    with closing(store.connect(fresh.path)) as db:
        rest_cli.switch(db, True, time.time(), by="owner:cli", sleep_only=True)
    card = fresh.ok("GET", "/api/rest")
    assert (card["on"], card["sleep_only"]) == (True, True)
    assert card["state"] == ["Rest is on.", "It learns only during Sleep, not while you are away."]
    for on in (False, True):
        card = fresh.ok("POST", "/api/rest/config", {"enabled": on})["rest"]
    assert card["sleep_only"] is False and settings(fresh.path).config.idle


@pytest.mark.parametrize("body", [{}, {"enabled": "yes"}, {"enabled": True, "mode": "fixed"}])
def test_a_bad_switch_is_refused_and_nothing_saved(fresh, body):
    before = rows(fresh.path)
    assert fresh.post("/api/rest/config", body)[0] == 400
    assert rows(fresh.path) == before


# ---- the undo --------------------------------------------------------------------------------------------------------

def test_undo_goes_through_the_learning_gate_like_nsf_growth_undo(world, monkeypatch):
    seen, real = [], learning_gate.undo
    monkeypatch.setattr(learning_gate, "undo", lambda db, ident, now: seen.append(ident) or real(db, ident, now))
    (skill,) = world.skills()
    out = world.client.ok("POST", "/api/rest/undo", {"id": world.opportunity["id"]})
    assert seen == [skill["id"]] and out["said"][0].startswith("Undone: A procedure:")
    assert not any(i["undo"] for g in out["rest"]["groups"] for i in g["items"])
    assert world.client.post("/api/rest/undo", {"id": world.opportunity["id"]}) == (
        409, {"error": growth_cli.NOT_IN_USE})


def test_undo_on_the_card_says_that_another_skill_that_does_the_same_stays_in_use(world):
    (skill,) = world.skills()
    with store.write(world.db):
        twin = skills.propose(world.db, skill["body"], world.clock(), lineage="e" * 16)
        record.move_skill(world.db, twin, "proposed", "eligible", "trials_passed", world.clock())
        record.move_skill(world.db, twin, "eligible", "active", "validated", world.clock())
    said = world.client.ok("POST", "/api/rest/undo", {"id": world.opportunity["id"]})["said"]
    assert said[0].startswith("Undone: A procedure:") and said[-1] == learning_gate.STILL
    assert "keeps working. If it is ever set aside, it will not come back by itself until you allow it again." in said[-1]


def test_an_unknown_or_foreign_id_is_refused(world):
    assert world.client.post("/api/rest/undo", {"id": "go_" + "0" * 32})[0] == 404
    assert world.client.post("/api/rest/undo", {"id": "db_abc"})[0] == 409
    assert world.client.post("/api/rest/undo", {"id": 3})[0] == 400


# ---- the timing ------------------------------------------------------------------------------------------------------

def test_timing_is_turned_off_and_on_and_forgotten(world):
    out = world.client.ok("POST", "/api/rest/timing", {"action": "off"})
    assert out["said"][0] == "Timing is off." and out["rest"]["timing"]["on"] is False
    assert settings(world.path).config.observe is False
    assert world.client.ok("POST", "/api/rest/timing", {"action": "on"})["rest"]["timing"]["on"] is True
    with closing(store.connect(world.path)) as db:
        kept = len(view.people(db, world.clock())["people"])
    assert kept >= 1
    out = world.client.ok("POST", "/api/rest/timing", {"action": "forget", "person": "all"})
    assert out["said"][0].startswith("Deleted everyone's timing")
    with closing(store.connect(world.path)) as db:
        assert view.people(db, world.clock())["people"] == [] and observe.marks(db) == []


@pytest.mark.parametrize("body", [{}, {"action": "delete"}, {"action": "forget", "person": "fam_1"},
                                  {"action": "off", "person": "all"}])
def test_a_bad_timing_request_is_refused(fresh, body):
    before = rows(fresh.path)
    assert fresh.post("/api/rest/timing", body)[0] == 400
    assert rows(fresh.path) == before


# ---- owner session only ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("token", [None, "wrong-" + "x" * 40])
def test_without_the_session_token_nothing_is_read_or_changed(fresh, token):
    before = rows(fresh.path)
    assert fresh.get("/api/rest", token=token)[0] == 403
    for route in WRITES:
        assert fresh.post(f"/api/rest/{route}", BODIES[route], token=token)[0] == 403
    assert rows(fresh.path) == before


@pytest.mark.parametrize("headers", [{"Origin": "http://evil.example"}, {"Host": "evil.example"}])
def test_a_request_from_another_page_is_refused_even_with_the_token(fresh, headers):
    before = rows(fresh.path)
    for route in WRITES:
        assert fresh.post(f"/api/rest/{route}", BODIES[route], headers=headers)[0] == 403
    assert fresh.get("/api/rest", headers=headers)[0] == 403
    assert rows(fresh.path) == before


def test_a_paired_device_can_neither_read_the_card_nor_flip_the_switch(tmp_path):
    spark = Spark(tmp_path)
    try:
        status, reply = spark.req("pair", {"code": "invite"})
        assert status == 201
        key = reply["key"]
        assert spark.server.store.own(spark.server.store.label(key))          # even the owner's own phone
        assert spark.get("/api/rest")[0] == 404
        for route in ("rest", *(f"rest/{word}" for word in WRITES)):
            body = BODIES.get(route.partition("/")[2], {})
            assert spark.req(route, body, key)[0] == 404, route
        with spark.owner() as db:
            assert config.load(db).config.enabled is False
    finally:
        spark.close()


def test_the_card_cannot_let_the_ways_of_learning_change(world):
    """That switch is the terminal's (L28): a request that names it is refused whole."""
    for body in ({"method_changes": True}, {"enabled": True, "method_changes": True}):
        assert world.client.post("/api/rest/config", body)[0] == 400
    world.client.ok("POST", "/api/rest/config", {"enabled": True})
    assert settings(world.path).config.method_changes is False
