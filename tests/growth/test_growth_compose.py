"""The learning process builds a composite from skills in use (CONTINUAL, spec 6): noticed in one verified request that
several of them do together, planned, built, tried as a whole and gated like any acquisition; nothing of it with Rest off."""
from types import SimpleNamespace

import pytest

import chainkit as ck
import nervous_typedkit as typed
from neuroscifi.growth import planner, queue, steps, view
from neuroscifi.growth import store as growth
from neuroscifi.instance import learning_gate as gate, store
from neuroscifi.nervous import compose, learn, record, skills, trials
from neuroscifi.rest import work
from neuroscifi.webcortex import projects

GOAL = [typed.there("trips"), typed.exists("trips/a.txt"), typed.absent("a.txt")]


def in_place(ask):
    said, files, goal, calls = ask
    return said, [*files, "keep/old.txt"], goal, calls


def whole(world, **kw):
    done = world.ask("Create a folder named trips and move a.txt to trips/a.txt", ["a.txt", "keep/old.txt"], GOAL,
                     [typed.make("trips"), typed.move("a.txt", "trips/a.txt")], **kw)
    assert (done.outcome, done.fired) == ("verified", False), done.events
    return done


@pytest.fixture
def world(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    for asks in ([typed.folder(n) for n in typed.FOLDERS], [typed.renaming(*pair) for pair in typed.PAIRS]):
        world.learned = [world.ask(*in_place(a)) for a in asks]
        assert [d.outcome for d in world.learned] == ["verified"] * 3
        ck.advance(world)
    assert [s["state"] for s in world.skills()] == ["active"] * 2
    return world


def composites(world):
    return [o for o in growth.opportunities(world.db) if o["kind"] == "composite"]


def built(world):
    return [s for s in world.skills() if s["body"] and s["body"]["uses"]]


def test_one_request_several_skills_do_together_becomes_a_composite_in_use(world):
    ck.advance(world)
    assert composites(world) == [] and built(world) == []                          # nothing asked for it yet
    charged, asked = world.charged(), whole(world)
    ck.advance(world, cap=10_000)
    (need,), (skill,) = composites(world), built(world)
    assert (need["source"], need["state"], need["chosen"]) == ("composition_gap", "active", "compose")
    assert need["decided_by"] == f"skill:{skill['id']}" and skill["state"] == "active"
    assert [s["kind"] for s in queue.steps(world.db, opportunity_id=need["id"], state="done")] == [
        "plan", "compose", "trial", "gate"]
    parts = {pin["skill"] for pin in skill["body"]["uses"]}
    assert set(need["parents"]) == {f"skill:{p}" for p in parts} and len(parts) == 2
    assert asked.episode["id"] == skill["body"]["sources"][-1]                     # forgetting it takes this along
    ran = [t for t in record.trials(world.db, skill["id"]) if t["kind"] == "sandbox"]
    assert len(ran) == 16 and all(t["passed"] and t["detail"]["components"] == 2 for t in ran)
    assert world.charged() - charged == 16 * 2
    assert need["decision_reason"] == "validated"
    assert [f["choice"] for f in world.forecasts() if f["opportunity_id"] == need["id"]] == [
        "plan", "compose", "trial", "gate"]


def test_a_composite_in_use_answers_the_need_and_carries_no_request(world):
    whole(world)
    ck.advance(world, cap=10_000)
    again = whole(world)                                                           # (whole asserts that nothing fired)
    ck.advance(world, cap=10_000)
    assert len(composites(world)) == 1 and len(built(world)) == 1
    assert again.episode["skill_id"] is None and learn.gaps(world.db, world.clock()) == []


def test_with_rest_off_nothing_is_composed(world):
    whole(world)
    world.rest(enabled=False)
    assert work.hourly(world.db, world.clock) == {}
    world.sleep()
    assert composites(world) == [] and built(world) == []


def test_an_interrupted_build_is_found_and_not_made_twice(world, monkeypatch):
    whole(world)
    real, began = steps._compose, []

    def dies(worker, step, renew):
        began.append(real(worker, step, renew))
        raise ck.Killed()
    monkeypatch.setitem(steps.EXECUTORS, "compose", steps.EXECUTORS["compose"]._replace(work=dies))
    with pytest.raises(ck.Killed):
        ck.advance(world, cap=10_000)
    assert len(built(world)) == 1
    world.clock.t += 3600.0                                                       # (the dead worker's lease runs out)
    world.machine.mono += 3600.0
    ck.advance(world, cap=10_000)
    (skill,) = built(world)
    assert skill["state"] == "active" and skill["version"] == 1 and len(began) == 1      # (it was looked for, not redone)


def test_lessons_of_a_project_are_not_put_together_with_a_request_of_none(world):
    asked = whole(world)
    mine = asked.episode["id"]
    assert len(learn.gaps(world.db, world.clock(), lambda e: None)) == 1
    assert learn.gaps(world.db, world.clock(), lambda e: "p" if e["id"] == mine else None) == []
    assert learn.gaps(world.db, world.clock(), lambda e: None if e["id"] == mine else "p") == []
    made = learn.combine(world.db, [mine], world.clock(), lambda db, n: None, lambda e: e == mine)
    assert made == (None, "not_enough") and built(world) == []


def test_a_composite_waiting_on_anothers_request_is_never_given_to_these(world):
    theirs, ours = (whole(world).episode["id"] for _ in range(2))
    made, word = learn.combine(world.db, [theirs], world.clock(), lambda db, n: None, lambda e: e != ours)
    assert word == "induced" and learn.combined(world.db, [ours]) == made
    assert learn.combined(world.db, [ours], lambda e: e != theirs) is None
    assert learn.combine(world.db, [ours], world.clock(), lambda db, n: None, lambda e: e != theirs) == (None, "same_body")
    assert learn.combine(world.db, [theirs], world.clock(), lambda db, n: None, lambda e: e != ours) == (made, "induced")


def test_the_probe_of_an_interrupted_build_gives_no_composite_of_another_project(world, monkeypatch):
    asked, real = whole(world), steps.EXECUTORS["compose"]

    def dies(worker, step, renew):
        real.work(worker, step, renew)
        raise ck.Killed()
    with monkeypatch.context() as m:
        m.setitem(steps.EXECUTORS, "compose", real._replace(work=dies))
        with pytest.raises(ck.Killed):
            ck.advance(world, cap=10_000)
    (need,), (skill,) = composites(world), built(world)
    worker = SimpleNamespace(db=world.db, version=lambda *slot: ("", "goal_order"))
    assert steps._combined(worker, {"opportunity_id": need["id"]}) == {"skill": f"skill:{skill['id']}"}
    with store.write(world.db):
        projects.tag(world.db, "task", asked.task, projects.name("Garden"))
    assert need["project_digest"] is None and steps._combined(worker, {"opportunity_id": need["id"]}) is None


def test_without_a_place_to_try_it_the_need_waits_for_evidence(world, monkeypatch):
    whole(world)
    monkeypatch.setattr(compose, "bases", lambda db, body: [])
    ck.advance(world, cap=10_000)
    (need,) = composites(world)
    assert (need["state"], need["hold"]) == ("planned", "evidence") and built(world) == []


def test_a_refused_composition_ends_with_its_word(world, monkeypatch):
    whole(world)
    real, asked = compose.compose, []

    def first_only(db, *args, **kw):
        asked.append(1)
        return real(db, *args, **kw) if len(asked) == 1 else compose.Refusal("conflict")
    monkeypatch.setattr(compose, "compose", first_only)
    ck.advance(world, cap=10_000)
    (need,) = composites(world)
    assert (need["state"], need["decision_reason"]) == ("rejected", "conflict") and built(world) == []
    assert view.item(world.db, need)["why"] == view.WHY["conflict"]


def test_a_component_taken_back_ends_the_need_and_no_request_is_carried_by_the_composite(world):
    asked = whole(world)
    ck.advance(world, cap=10_000)
    (skill,), (need,) = built(world), composites(world)
    assert (skill["state"], need["state"]) == ("active", "active")
    part = skill["body"]["uses"][0]["skill"]
    gate.undo(world.db, part, world.clock())
    ck.advance(world, cap=10_000)
    assert [(o["id"], o["state"]) for o in composites(world)] == [(need["id"], "withdrawn")]
    assert {s["state"] for s in queue.steps(world.db, opportunity_id=need["id"])} == {"done"}         # (nothing left to do)
    assert record.skill(world.db, part)["state"] == "rolled_back"
    assert compose.standing(world.db, skill["body"]) == "undone"
    assert [s["id"] for s in built(world)] == [skill["id"]]                       # and none is built in its place
    assert whole(world).episode["skill_id"] is None and asked.episode["skill_id"] is None


def test_a_composite_whose_part_the_owner_took_back_is_no_longer_in_use(world):
    whole(world)
    ck.advance(world, cap=10_000)
    (skill,) = built(world)
    assert skill["state"] == "active"
    gate.undo(world.db, skill["body"]["uses"][0]["skill"], world.clock())
    assert (record.skill(world.db, skill["id"])["state"], record.skill(world.db, skill["id"])["reason"]) == (
        "quarantined", "dependency")                                               # with the undo itself
    assert [o["state"] for o in composites(world)] == ["withdrawn"]
    for _ in range(3):
        world.machine.awake(86400.0)
        ck.advance(world, cap=10_000)
    assert record.skill(world.db, skill["id"])["state"] != "active"
    assert skill["id"] not in {i["id"] for i in gate.listing(world.db, now=world.clock())["items"]}


def test_a_component_replaced_while_the_composite_waits_is_pinned_anew(world):
    whole(world)
    done = []

    def left():
        done[:] = [s for s in queue.steps(world.db, state="done") if s["kind"] == "compose"]
        return 0.0 if done else 600.0
    ck.advance(world, left=left, cap=10_000)
    (first,) = built(world)
    part = record.skill(world.db, first["body"]["uses"][0]["skill"])
    body = dict(part["body"], steps=[dict(part["body"]["steps"][0], expect=[])])
    newer = skills.propose(world.db, body, world.clock(), lineage=part["lineage"])
    trials.evaluate(world.db, newer, world.clock(), db_path=world.path)
    skills.promote(world.db, newer, world.clock())
    for _ in range(3):
        ck.advance(world, cap=10_000)
    (used,) = [s for s in built(world) if s["state"] == "active"]
    assert {p["skill"] for p in used["body"]["uses"]} == {newer, first["body"]["uses"][1]["skill"]}
    assert record.skill(world.db, first["id"])["state"] == "proposed"              # (the one with the old part: never in use)
    (need,) = composites(world)
    assert (need["state"], need["decided_by"]) == ("active", f"skill:{used['id']}")


def test_every_word_a_composition_can_end_with_has_a_plain_sentence():
    assert {*compose.WORDS, *learn._REFUSALS} <= set(view.WHY)
    assert planner.REMAINING["compose"] == ("compose", "trial", "gate")
