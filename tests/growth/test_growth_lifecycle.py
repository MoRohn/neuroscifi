"""growth/lifecycle.py: a due review is worked by the learning process, in the time and the day's total it has, and with
Rest off or nothing due nothing of it runs."""
import pytest

import chainkit as ck
from chainkit import DAY
from neuroscifi.growth import planner, queue, steps, view
from neuroscifi.growth import store as growth
from neuroscifi.instance import store
from neuroscifi.nervous import consolidate, record, trials
from neuroscifi.webcortex import projects


@pytest.fixture
def world(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    ck.advance(world)
    ck.in_use_once(world)
    return world


def breaks(monkeypatch):
    monkeypatch.setattr(trials, "_run", lambda *a: (False, 1, {"post": 0}))


def looks(world):
    return [o for o in growth.opportunities(world.db) if o["kind"] == "review"]


def reviews(world):
    return [(r["trigger_word"], r["decision"]) for r in record.reviews(world.db)]


def lifecycle(world):
    return [s["state"] for s in queue.steps(world.db) if s["kind"] == "lifecycle"]


def skill(world):
    (row,) = world.skills()
    return row["state"], row["reason"]


def open_one(world, trigger="inactive"):
    record.add_review(world.db, world.skills()[0]["id"], trigger, world.clock())


def test_nothing_due_adds_no_step(world):
    before = world.steps
    ck.advance(world)
    assert world.steps == before and looks(world) == [] and reviews(world) == []
    assert "lifecycle" in steps.EXECUTORS and "lifecycle" in planner.OWED


def test_a_due_review_is_one_step_that_ends_with_its_decision(world):
    charged = world.charged()
    open_one(world)
    ck.advance(world)
    assert reviews(world) == [("inactive", "keep")] and lifecycle(world) == ["done"] and skill(world)[0] == "active"
    (look,) = looks(world)
    assert (look["state"], look["decision_reason"], look["source"]) == ("inactive", "revalidated", "lifecycle")
    assert world.charged() == charged + 3 * len(world.skills()[0]["body"]["steps"])
    ck.advance(world)
    assert lifecycle(world) == ["done"] and len(looks(world)) == 1
    assert view.item(world.db, look)["why"] == "It was checked again and still works."
    assert "left" not in {f["word"] for f in view.since(world.db, 0.0, world.clock() + 1)}


def test_a_hundred_and_eighty_idle_days_end_with_the_skill_still_in_use(world):
    world.clock.t += 180 * DAY + 60
    consolidate.run_pass(world.db, world.clock(), consolidate.Budget(600), parts=("retire",))
    assert reviews(world) == [("inactive", "")] and skill(world)[0] == "active"
    ck.advance(world)
    assert [d for _t, d in reviews(world)] == ["retest"] and skill(world)[0] == "active"


def test_a_skill_that_fails_is_stopped_then_tried_once_more_a_day_later(world, monkeypatch):
    open_one(world)
    with monkeypatch.context() as m:
        breaks(m)
        ck.advance(world)
        assert skill(world) == ("quarantined", "review") and lifecycle(world) == ["done", "queued"]
        ck.advance(world)
        assert skill(world) == ("quarantined", "review")                              # not on the same day
    world.clock.t += DAY + 60
    ck.advance(world)
    assert skill(world) == ("active", "revalidated") and reviews(world)[-1] == ("inactive", "retest")
    assert set(lifecycle(world)) == {"done"}


def test_the_day_has_one_total_for_reviews_too(world, monkeypatch):
    open_one(world)
    ran = ck.begun(monkeypatch)
    cap = world.charged() + len(world.skills()[0]["body"]["steps"])                    # room for one case of three
    ck.advance(world, cap=cap)
    assert world.charged() == cap and reviews(world) == [("inactive", "")] and lifecycle(world) == ["queued"]
    assert looks(world)[0]["hold"] == "budget" and len(ran) == 1                       # the second case did not even run
    world.clock.t += DAY
    ck.advance(world)
    assert reviews(world) == [("inactive", "keep")]
    assert len(world.trials("regression")) == 3                                        # no case ran twice


def test_a_killed_review_is_decided_once(world, monkeypatch):
    open_one(world)
    real = record.decide_review

    def dies(*args, **kwargs):
        real(*args, **kwargs)
        raise ck.Killed()
    with monkeypatch.context() as m:
        m.setattr(record, "decide_review", dies)
        breaks(m)
        with pytest.raises(ck.Killed):
            ck.advance(world)
    assert skill(world)[0] == "active" and reviews(world) == [("inactive", "")]        # all of it, or none
    world.clock.t += 3600
    world.machine.mono += 3600
    ck.advance(world)
    assert skill(world)[0] == "quarantined"                                  # from the case recorded before it died
    assert [d for _t, d in reviews(world)] == ["quarantine", ""]


def test_with_rest_off_a_due_review_waits(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=False)
    world.three()
    world.sleep()
    open_one(world)
    counted = world.count("nervous_trials")
    world.rested()
    world.sleep("cycle-2")
    assert reviews(world) == [("inactive", "")] and world.count("nervous_trials") == counted
    assert growth.opportunities(world.db) == [] and skill(world)[0] == "active"


def test_the_look_of_a_project_is_that_projects(world):
    with store.write(world.db):
        for source in record.skill_sources(world.db, world.skills()[0]["id"]):
            projects.tag(world.db, "task", record.episode(world.db, source)["task_id"],
                         projects.name("Garden"))
    open_one(world)
    ck.advance(world)
    assert [o["project_digest"] for o in looks(world)] == [growth.project_digest(world.db, "Garden")]
