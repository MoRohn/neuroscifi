"""What ends a step that does not come to its end (growth/steps.py, growth/lifecycle.py): errors do, giving way never does,
and neither a due review nor the later check of a skill in use is ever given up for good."""
from datetime import datetime, timedelta, timezone

import pytest

import chainkit as ck
import processkit as pk
from chainkit import DAY
from nervous_loopkit import grant
from neuroscifi.growth import lifecycle, process, queue, steps, view
from neuroscifi.growth import store as growth
from neuroscifi.instance import store
from neuroscifi.nervous import learn, record


@pytest.fixture
def world(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    ck.advance(world)
    ck.in_use_once(world)
    return world


def open_one(world):
    return record.add_review(world.db, world.skills()[0]["id"], "inactive", world.clock())


def looks(world):
    return [(o["state"], o["decision_reason"]) for o in reversed(growth.opportunities(world.db)) if o["kind"] == "review"]


def decisions(world):
    return [r["decision"] for r in record.reviews(world.db)]


def last(world, kind):
    return [s for s in queue.steps(world.db) if s["kind"] == kind][-1]


def tomorrow(world):
    now = datetime.fromtimestamp(world.clock(), timezone.utc)
    world.clock.t = (now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).timestamp() + 1


def raises(*args, **kwargs):
    raise RuntimeError("no")


def fails_once(world, monkeypatch, name):
    with monkeypatch.context() as m:
        m.setattr(learn, name, raises)
        with pytest.raises(RuntimeError):
            ck.advance(world)


def withdraw_grant(world):
    with store.write(world.db):
        world.db.execute("UPDATE nervous_grants SET revoked_at=?, revoked_by='owner_cli'", (world.clock(),))


def grant_again(world):
    grant(world.db, environment="files", scope_value=str(world.ws), risk_max="persistent")


# ---- a due review ----------------------------------------------------------------------------------------------------

def test_a_review_that_gave_way_twice_survives_an_error(world, monkeypatch):
    open_one(world)
    for _ in range(2):
        ck.advance(world, cap=1 if _ else world.charged() + 1)                     # the day's total ends it
        tomorrow(world)
    assert (last(world, "lifecycle")["tries"], last(world, "lifecycle")["state"]) == (steps.MOST_ERRORS - 1, "queued")
    fails_once(world, monkeypatch, "review")
    ck.advance(world)
    assert decisions(world) == ["keep"] and looks(world) == [("inactive", "revalidated")]


def test_a_review_that_kept_raising_is_noticed_again_after_a_day_as_long_as_it_is_due(world, monkeypatch):
    open_one(world)
    for _ in range(steps.MOST_ERRORS):
        fails_once(world, monkeypatch, "review")
    ck.advance(world)
    assert looks(world) == [("rejected", "step_failed")]
    world.clock.t += lifecycle.AGAIN - 60
    ck.advance(world)
    assert looks(world) == [("rejected", "step_failed")] and decisions(world) == [""]
    world.clock.t += 120
    ck.advance(world)
    assert looks(world) == [("rejected", "step_failed"), ("inactive", "revalidated")] and decisions(world) == ["keep"]
    world.clock.t += 5 * DAY
    ck.advance(world)
    assert len(looks(world)) == 2                                                  # (decided: not due any more)


def test_a_review_whose_grant_ends_before_it_is_taken_waits_for_the_next_grant(world):
    open_one(world)
    lifecycle.note(world.db, world.clock())
    step = last(world, "lifecycle")
    withdraw_grant(world)
    said = process.perform(
        world.db, step["id"], ck.WORKER, lambda: process.Clock(world.clock(), world.machine.mono, world.machine.boot),
        mode="rest", owner_ref=ck.growthkit.PERIOD, intent=lambda s: {"n": 1}, probe=lambda s: None, work=raises)
    assert said == "revoked" and queue.get(world.db, step["id"])["state"] == "queued"
    assert looks(world) == [("noted", "")]
    world.clock.t += 3 * DAY
    grant_again(world)
    ck.advance(world)
    assert looks(world) == [("inactive", "revalidated")] and decisions(world) == ["keep"]


def test_a_review_waits_for_its_grant_without_being_taken_while_another_place_is_granted(world):
    open_one(world)
    lifecycle.note(world.db, world.clock())
    withdraw_grant(world)
    pk.grant(world.db, 9, environment="web", scope=("domain", "example.org"))
    ck.advance(world)
    (look,) = [o for o in growth.opportunities(world.db) if o["kind"] == "review" and o["state"] == "noted"]
    assert look["hold"] == "grant" and last(world, "lifecycle")["tries"] == 0
    grant_again(world)
    ck.advance(world)
    assert decisions(world)[0] == "keep"


def test_the_review_of_a_procedure_the_owner_took_back_is_not_noticed_day_after_day(world):
    from neuroscifi.instance import learning_gate

    open_one(world)
    lifecycle.note(world.db, world.clock())
    learning_gate.undo(world.db, world.skills()[0]["id"], world.clock())
    for _ in range(4):
        ck.advance(world)
        world.clock.t += lifecycle.AGAIN + 60
    assert looks(world) == [("withdrawn", "undone")]


# ---- the later check of a skill in use -------------------------------------------------------------------------------

def test_a_retest_that_kept_raising_is_tried_again_a_day_later(world, monkeypatch):
    world.clock.t += 30 * DAY + 60
    for _ in range(steps.MOST_ERRORS):
        fails_once(world, monkeypatch, "retest")
    ck.advance(world)
    step = last(world, "settle")
    assert (step["state"], step["not_before"]) == ("queued", world.clock() + lifecycle.AGAIN)
    world.clock.t += lifecycle.AGAIN
    ck.advance(world)
    assert world.opportunity["state"] == "retained" and last(world, "settle")["state"] == "done"


def test_a_retest_that_gave_way_often_survives_an_error(world, monkeypatch):
    world.clock.t += 30 * DAY + 60
    for _ in range(3):
        ck.advance(world, cap=1)
        tomorrow(world)
    assert last(world, "settle")["tries"] >= steps.MOST_ERRORS
    fails_once(world, monkeypatch, "retest")
    ck.advance(world)
    assert world.opportunity["state"] == "retained"


def test_a_retest_that_came_too_late_for_its_forecast_becomes_a_review(world):
    world.clock.t += 30 * DAY + steps.RETEST_KEEP + 60                             # nobody rested meanwhile
    ck.advance(world)
    assert last(world, "settle")["effect"] == {"outcome": "unknown"}
    assert [(r["trigger_word"], r["decision"]) for r in record.reviews(world.db)] == [("overdue", "retest")]


def test_a_skill_whose_retest_went_with_its_grant_is_reviewed_when_the_place_is_granted_again(world):
    withdraw_grant(world)
    process.sweep(world.db, world.clock())
    assert world.opportunity["state"] == "withdrawn" and decisions(world) == []
    world.clock.t += 40 * DAY
    grant_again(world)
    for _ in range(2):                                                             # (once)
        ck.advance(world)
        assert [(r["trigger_word"], r["decision"]) for r in record.reviews(world.db)] == [("overdue", "retest")]


def test_a_skill_forgotten_after_its_grant_went_owes_no_review(world):
    from neuroscifi.instance import governance

    withdraw_grant(world)
    process.sweep(world.db, world.clock())
    for episode in record.episodes(world.db):
        governance.forget_research(world.db, episode["task_id"], world.clock())
    grant_again(world)
    ck.advance(world)
    assert world.skills("active") == [] and decisions(world) == []


# ---- a step that takes its worker with it ----------------------------------------------------------------------------

def dies_once(world, monkeypatch, name):
    """The worker dies in the step and its lease runs out."""
    def dies(*args, **kwargs):
        raise ck.Killed()
    with monkeypatch.context() as m:
        m.setattr(learn, name, dies)
        with pytest.raises(ck.Killed):
            ck.advance(world)
    world.clock.t += 3600
    world.machine.mono += 3600


@pytest.fixture
def untaught(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    return world


def test_a_step_that_kills_every_worker_is_given_up_with_a_word_of_its_own(untaught, monkeypatch):
    for _ in range(3):
        dies_once(untaught, monkeypatch, "build")
    ck.advance(untaught)                                                           # (nothing kills it now: it is not taken)
    assert (untaught.opportunity["state"], untaught.opportunity["decision_reason"]) == ("rejected", "cut_off")
    assert untaught.skills() == [] and view.why("cut_off") == view.WHY["cut_off"]


def test_only_deaths_one_after_the_other_count(untaught, monkeypatch):
    for ending in (dies_once, dies_once, fails_once, dies_once, dies_once):
        ending(untaught, monkeypatch, "build")
    assert last(untaught, "induce")["state"] == "leased"
    ck.advance(untaught)
    assert untaught.skills("active")


def test_a_review_that_kills_every_worker_is_noticed_again_after_a_day(world, monkeypatch):
    open_one(world)
    for _ in range(3):
        dies_once(world, monkeypatch, "review")
    ck.advance(world)
    assert looks(world) == [("rejected", "cut_off")]
    ck.advance(world)
    assert len(looks(world)) == 1
    world.clock.t += lifecycle.AGAIN + 60
    ck.advance(world)
    assert looks(world)[1:] == [("inactive", "revalidated")] and decisions(world) == ["keep"]


def test_a_retest_that_kills_every_worker_waits_a_day(world, monkeypatch):
    world.clock.t += 30 * DAY + 60
    for _ in range(3):
        dies_once(world, monkeypatch, "retest")
    ck.advance(world)
    step = last(world, "settle")
    assert (step["state"], step["not_before"]) == ("queued", world.clock() + lifecycle.AGAIN)
    world.clock.t += lifecycle.AGAIN
    ck.advance(world)
    assert world.opportunity["state"] == "retained"
