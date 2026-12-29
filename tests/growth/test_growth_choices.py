"""The method versions seen from the ordinary caller (CONTINUAL, spec 11.1): one stretch of use under the baselines makes
the choices the process made before there were versions (tests/data/continual/choices-c8a4b674.json, written by that
commit's code), and under another version of a slot it records another choice, and nothing more than another choice."""
import json
from pathlib import Path

import pytest

import chainkit as ck
import choicekit as kit
from neuroscifi.growth import forecasts, methods, queue, rules, steps
from neuroscifi.growth import store as growth
from neuroscifi.instance import learning_gate as gate
from neuroscifi.nervous import record, trials

BEFORE = json.loads((Path(__file__).resolve().parents[1] / "data/continual/choices-c8a4b674.json").read_text())
RANK, COVER, VARIANTS, DUE, NEXT = (("discovery", "rank"), ("development", "cover"), ("validation", "variants"),
                                    ("retention", "due"), ("selection", "rank"))


def plain(found):
    return json.loads(json.dumps(found))


def order(found):
    """The steps taken, each with what it was for."""
    return [(took[1], took[2]) for took in found["took"]]


def tries(found):
    """How many trials each skill had, of which kind, and how they ended."""
    return {does: sorted((kind, passed) for kind, passed, _ in ran) for does, ran in found["tried"].items()}


def test_the_baselines_make_the_choices_made_before_there_were_versions(tmp_path, monkeypatch):
    world, found = kit.stretch(tmp_path, monkeypatch)
    assert plain(found) == BEFORE
    assert {(v["stage"], v["slot"]) for v in methods.versions(world.db)} == {RANK, COVER, VARIANTS, DUE, NEXT}
    assert {v["state"] for v in methods.versions(world.db)} == {"baseline"}


@pytest.mark.parametrize("rule", ["failure_first", "demand_weighted"])
def test_discovery_works_on_another_need_first(tmp_path, monkeypatch, rule):
    """The folder's one failure weighs most in the score; six requests are more than four and a failure, and come more
    often."""
    _, found = kit.stretch(tmp_path, monkeypatch, (*RANK, rule))
    assert order(BEFORE)[:2] == [("create", "plan"), ("create", "induce")]
    assert order(found)[:2] == [("organize", "plan"), ("organize", "induce")]
    assert sorted(order(found)) == sorted(order(BEFORE)) and tries(found).keys() == tries(BEFORE).keys()


def test_selection_by_chance_takes_another_step_first_and_can_be_worked_out_again(tmp_path, monkeypatch):
    world, found = kit.stretch(tmp_path, monkeypatch, (*NEXT, "thompson"))
    assert order(found) != order(BEFORE) and sorted(order(found)) == sorted(order(BEFORE))
    drawn = [f for f in forecasts.forecasts(world.db, kind="step_choice") if "drawn" in f["inputs"]]
    assert drawn and {f["version"] for f in forecasts.forecasts(world.db, kind="step_choice")} == {"thompson"}
    for f in drawn:
        facts = {k: v for k, v in f["inputs"]["drawn"].items() if k != "value"}
        assert rules.thompson(rules.Step(**facts)) == pytest.approx(f["inputs"]["drawn"]["value"])


def test_validation_tries_the_awkward_names_first_and_no_trial_more(tmp_path, monkeypatch):
    _, found = kit.stretch(tmp_path, monkeypatch, (*VARIANTS, "edge_first"))
    assert not any("flavour" in d for ran in BEFORE["tried"].values() for *_, d in ran)
    for ran in found["tried"].values():
        assert sorted(d["flavour"] for *_, d in ran if "flavour" in d) == list(range(len(trials.FLAVOURS)))
    assert tries(found) == tries(BEFORE)


def learned_after_a_failure(tmp_path, monkeypatch, *in_force):
    """The places the trials of one skill started from, by the place of the lesson: the second of three lessons came after
    a request that failed."""
    tmp_path.mkdir()
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    for way in in_force:
        kit.put_in_force(world.db, *way)
    for n in range(3):
        done = world.rename(n)
        if n == 0:
            kit.failed(world, done.episode)
        if n == 1:
            corrected = done.episode["id"]
    ck.advance(world)
    (skill,) = world.skills("active")
    lessons = skill["body"]["held"] + skill["body"]["sources"]
    return [t["detail"].get("base") for t in world.trials("sandbox")], lessons.index(corrected)


def test_validation_starts_from_the_lesson_that_put_a_failure_right(tmp_path, monkeypatch):
    before, at = learned_after_a_failure(tmp_path / "a", monkeypatch)
    assert set(before) == {None} and at != 0
    now, at = learned_after_a_failure(tmp_path / "b", monkeypatch, (*VARIANTS, "failed_first"))
    assert now[:3] == [at, *(n for n in range(3) if n != at)] and len(now) == len(before)


def retested(tmp_path, monkeypatch, rule, passed, failed):
    """(days to the retest, the rule named) of a skill whose uses so far were these when the retest is set."""
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    if rule:
        kit.put_in_force(world.db, *DUE, rule)
    world.three()
    with monkeypatch.context() as late:
        late.setattr(steps._Worker, "owe_retest", lambda *_: None)
        ck.advance(world)
    kit.kit.write(world.db, "UPDATE nervous_skills SET live_passed=?, live_failed=?", (passed, failed))
    ck.advance(world)
    (made,) = world.forecasts("hypothesis")
    (step,) = [s for s in queue.steps(world.db) if s["kind"] == "settle"]
    assert step["not_before"] == made["due_at"] and made["inputs"] == {"after_s": int(made["due_at"] - made["committed_at"])}
    return (made["due_at"] - made["committed_at"]) / ck.DAY, made["version"]


@pytest.mark.parametrize("rule, passed, failed, days", [
    (None, 200, 0, 30), (None, 1, 1, 30),
    ("use_scaled", 0, 0, 30), ("use_scaled", 200, 0, 37), ("use_scaled", 0, 16, 15),      # 216 of 216, 16 of 32
    ("failure_scaled", 200, 0, 30), ("failure_scaled", 1, 1, 15)])
def test_retention_sets_another_day_for_the_retest(tmp_path, monkeypatch, rule, passed, failed, days):
    assert retested(tmp_path, monkeypatch, rule, passed, failed) == (days, rule or "fixed_30")


def twin_of(world, does: str, uses: int) -> str:
    """Another skill in use that does the same, less sure and used more."""
    (row,) = [s for s in world.skills("active") if [x["op"] for x in s["body"]["steps"]] == [does]]
    other = kit.kit.skill_id(77)
    names = [n for n in record.SKILL_COLUMNS if n not in ("id", "lineage", "live_passed", "lower", "ledger_id")]
    kit.kit.write(world.db, f"INSERT INTO nervous_skills(id, lineage, live_passed, lower, {', '.join(names)}) SELECT "
                            f"?, ?, ?, lower-0.001, {', '.join(names)} FROM nervous_skills WHERE id=?",
                  (other, "7" * 16, uses, row["id"]))
    for episode in record.skill_sources(world.db, row["id"]):
        kit.kit.write(world.db, "INSERT INTO nervous_refs(owner_kind, owner_id, kind, ref) VALUES('skill', ?, 'episode', ?)",
                      (other, episode))
    return other


@pytest.mark.parametrize("rule, used", [(None, False), ("fewest_components", False), ("most_used", True)])
def test_development_builds_from_the_part_used_most(tmp_path, monkeypatch, rule, used):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    if rule:
        kit.put_in_force(world.db, *COVER, rule)
    kit.ordinary_use(world)
    ck.advance(world, cap=10_000)
    other = twin_of(world, "move_path", 9)
    kit.whole(world)
    ck.advance(world, cap=10_000)
    (need,) = [o for o in growth.opportunities(world.db) if o["kind"] == "composite"]
    assert need["chosen"] == "compose" and (f"skill:{other}" in need["parents"]) is used
    (made,) = [s for s in world.skills() if s["body"] and s["body"]["uses"]]
    assert (other in {pin["skill"] for pin in made["body"]["uses"]}) is used


def test_a_version_undone_leaves_the_choices_of_the_baseline(tmp_path, monkeypatch):
    real = kit.put_in_force

    def and_back(db, *way):
        gate.undo(db, real(db, *way), kit.kit.T0)
    monkeypatch.setattr(kit, "put_in_force", and_back)
    ways = ((*RANK, "failure_first"), (*COVER, "most_used"), (*VARIANTS, "edge_first"), (*DUE, "failure_scaled"),
            (*NEXT, "thompson"))
    world, found = kit.stretch(tmp_path, monkeypatch, *ways)
    assert plain(found) == BEFORE
    assert sorted(v["state"] for v in methods.versions(world.db)) == ["adopted"] * 5 + ["reverted"] * 5


def test_a_skill_is_linked_to_every_version_it_was_made_with(tmp_path, monkeypatch):
    world, _ = kit.stretch(tmp_path, monkeypatch, (*VARIANTS, "edge_first"))
    in_force = {slot: methods.active(world.db, *slot, 0)[0] for slot in (RANK, COVER, VARIANTS, DUE, NEXT)}
    for skill in world.skills():
        slots = set(in_force) if skill["body"]["uses"] else set(in_force) - {COVER}
        assert {(stage, slot): m for _s, stage, slot, m in methods.links(world.db, skill_id=skill["id"])} == {
            slot: in_force[slot] for slot in slots}


@pytest.mark.parametrize("begins, then, flavours", [
    (False, lambda db: kit.put_in_force(db, *VARIANTS, "edge_first"), []),
    (True, lambda db: gate.undo(db, methods.active(db, *VARIANTS, 0)[0], kit.kit.T0), [0]),
    (True, lambda db: None, [0, 1, 2, 3])], ids=["changed", "undone", "neither"])
def test_a_skill_goes_on_being_tried_as_it_began_unless_that_way_was_undone(tmp_path, monkeypatch, begins, then, flavours):
    """The version in force changes after four trials: three on the lessons' own places and one on renamed files."""
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    if begins:
        kit.put_in_force(world.db, *VARIANTS, "edge_first")
    world.three()
    ck.advance(world, cap=4)                                        # (the day takes four trials of one operation)
    assert len(world.trials("sandbox")) == 4
    then(world.db)
    world.machine.awake(ck.DAY)
    ck.advance(world)
    assert [s["state"] for s in world.skills()] == ["active"]
    assert [t["detail"]["flavour"] for t in world.trials("sandbox") if "flavour" in t["detail"]] == flavours
