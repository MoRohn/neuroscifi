"""growth/process.py: one need is one opportunity whoever finds it, an opportunity moves as its steps complete and only
when what the move needs is there, and a step has one effect however often it is taken."""
import multiprocessing

import pytest

import growthkit as kit
import processkit as pk
from growthkit import CYCLE, DAY, OWNER, PERIOD, T0
from neuroscifi.growth import forecasts, process, queue
from neuroscifi.growth import store as growth
from neuroscifi.instance import store
from neuroscifi.instance.errors import Conflict, LostLease, NotFound, ValidationError

OTHER = "h:2:2:sleep"


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "i.sqlite")
    for n in (1, 2, 3):
        kit.task(db, n)
    kit.skill(db, 1, source=1, state="proposed", reason="induced")
    pk.grant(db)
    yield db
    db.close()


@pytest.fixture
def oid(db):
    return pk.notice(db, 1).id


def state(db, oid):
    return growth.get(db, oid)["state"]


# ---- one need, one opportunity -----------------------------------------------------------------------------------------

def test_a_need_found_three_ways_is_one_opportunity_with_all_its_evidence(db):
    first = pk.notice(db, 1)
    assert first.how == "new"
    assert pk.notice(db, 2, 1, source="slow_path", now=T0 + 1) == (first.id, "merged")       # as Rest finds it
    assert pk.notice(db, 3, source="retry", shape={}, now=T0 + 2) == (first.id, "merged")    # as Sleep does
    assert pk.notice(db, 3, now=T0 + 3) == (first.id, "merged")                              # and once more
    assert growth.refs(db, "opportunity", first.id) == [("evidence", "episode", kit.episode_id(n)) for n in (1, 2, 3)]
    assert len(growth.opportunities(db)) == 1
    pk.to(db, first.id, "active")
    assert pk.notice(db, 2) == (first.id, "merged")            # what is in use still stands for the need
    for other in ({"effect_class": "d" * 16}, {"env_class": "d" * 16}, {"environment": "terminal"}, {"kind": "upgrade"}):
        assert pk.notice(db, 1, **other).how == "new"


def test_the_key_names_the_lineages_of_the_components_and_not_their_order_or_version(db):
    kit.skill(db, 2, source=2)
    kit.skill(db, 3, source=3)
    kit.write(db, "INSERT INTO nervous_skills(id, lineage, version, state, reason, environment, env_class, intent_class, "
                  "verbs, body, body_digest, support, origin_device, created_at, state_at, updated_at) SELECT ?, lineage, "
                  "2, 'proposed', 'induced', environment, env_class, intent_class, verbs, body, ?, support, "
                  "origin_device, created_at, state_at, updated_at FROM nervous_skills WHERE id=?",
              (kit.skill_id(4), "e" * 64, kit.skill_id(3)))
    two, three, newer = (kit.skill_id(n) for n in (2, 3, 4))
    first = pk.notice(db, 1, kind="composite", components=(two, three))
    assert pk.notice(db, 1, kind="composite", components=(newer, two, three)) == (first.id, "merged")
    assert pk.notice(db, 1, kind="composite", components=(two,)).how == "new"
    assert growth.refs(db, "opportunity", first.id, "component") == [("component", "skill", two),
                                                                     ("component", "skill", three)]


def test_a_second_change_of_method_is_held_and_takes_no_evidence_from_the_first(db):
    first = pk.notice(db, 1, kind="method", source="method")
    assert pk.notice(db, 2, kind="method", source="method", effect_class="d" * 16) == (first.id, "held")
    assert growth.refs(db, "opportunity", first.id) == [("evidence", "episode", kit.episode_id(1))]


def _race_to_notice(path, barrier, n, out):
    db = store.connect(path)
    barrier.wait()
    out.put(tuple(pk.notice(db, n)))
    db.close()


def _race_to_take(path, barrier, step, holder, out):
    db = store.connect(path)
    barrier.wait()
    out.put(pk.lease(db, step, holder) is not None)
    db.close()


def _race(target, argses):
    """Run `target` in one process per argument tuple, started together; what each put."""
    spawn = multiprocessing.get_context("spawn")
    barrier, out = spawn.Barrier(len(argses)), spawn.Queue()
    workers = [spawn.Process(target=target, args=(a[0], barrier, *a[1:], out)) for a in argses]
    for w in workers:
        w.start()
    got = [out.get(timeout=60) for _ in workers]
    for w in workers:
        w.join(60)
    return got


def test_two_processes_that_find_one_need_write_one_opportunity(db, tmp_path):
    got = _race(_race_to_notice, [(tmp_path / "i.sqlite", n) for n in (1, 2)])
    assert sorted(how for _id, how in got) == ["merged", "new"] and len({i for i, _how in got}) == 1
    assert len(growth.refs(db, "opportunity", got[0][0])) == 2


def test_two_processes_racing_for_a_step_get_one_lease(db, oid, tmp_path):
    step = process.queue_next(db, oid, T0)
    got = _race(_race_to_take, [(tmp_path / "i.sqlite", step, h) for h in (OWNER, OTHER)])
    assert sorted(got) == [False, True] and queue.get(db, step)["tries"] == 1


# ---- the states and what each move needs ----------------------------------------------------------------------------------

def test_an_opportunity_goes_from_its_need_to_use_by_its_steps_alone(db, oid):
    seen = []
    for expected in ("screened", "planned", "building", "testing", "testing", "active"):
        step = process.queue_next(db, oid, T0 + 10)
        assert process.queue_next(db, oid, T0 + 10) == step                       # asked again: the same step
        held = growth.get(db, oid)
        assert held["next_step"] == queue.get(db, step)["kind"]
        if not seen:
            assert held["state"] == "screened"
            pk.finish(db, step, process.Result(plan=pk.plan(), cost={"seconds": 2}))
        elif held["next_step"] == "induce":
            pk.finish(db, step, process.Result({"skill": pk.ACTIVE}, cost={"seconds": 1, "operations": 4}))
        elif held["next_step"] == "trial":
            assert queue.get(db, step)["subject"] == f"{1:016x}"
            pk.finish(db, step, process.Result({"trials": 1, "passed": 1}))
        else:
            pk.promoted(db)
            pk.finish(db, step, process.Result({"decision": "promote", "reason": "validated", "skill": pk.ACTIVE}))
        seen.append(held["next_step"])
        if state(db, oid) == "active":
            break
    assert seen == ["plan", "induce", "trial", "trial", "gate"]
    held = growth.get(db, oid)
    assert (held["decision"], held["decided_by"], held["chosen"]) == ("promote", pk.ACTIVE, "induce")
    assert held["cost"] == {"seconds": 3, "operations": 4} and held["contract"] == pk.CONTRACT
    assert growth.refs(db, "opportunity", oid, "subject") == [("subject", "skill", kit.skill_id(1))]
    assert process.queue_next(db, oid, T0 + 20) is None
    assert [s["seq"] for s in queue.steps(db, opportunity_id=oid)] == [1, 2, 3, 4, 5]


def test_an_opportunity_waits_for_a_grant_of_its_kind_of_place(db):
    waiting = pk.notice(db, 1, environment="terminal").id
    assert process.queue_next(db, waiting, T0) is None
    assert (state(db, waiting), growth.get(db, waiting)["hold"]) == ("noted", "grant")
    assert process.sweep(db, T0) == {} and queue.steps(db) == []
    pk.grant(db, 2, environment="terminal", scope=("command_family", "git"))
    assert process.queue_next(db, waiting, T0 + 1)
    assert (state(db, waiting), growth.get(db, waiting)["hold"]) == ("screened", "")


@pytest.mark.parametrize("chosen, end, reason", [("reuse", "rejected", "covered"), ("none", "rejected", "no_transfer"),
                                                 ("primitive", "inactive", "missing_primitive")])
def test_a_plan_that_builds_nothing_closes_the_opportunity_with_its_reason(db, oid, chosen, end, reason):
    pk.finish(db, process.queue_next(db, oid, T0), process.Result(plan=pk.plan(chosen)))
    held = growth.get(db, oid)
    assert (held["state"], held["decision"], held["decision_reason"]) == (end, end, reason)
    assert process.queue_next(db, oid, T0) is None


@pytest.mark.parametrize("at, result, error", [
    ("screened", process.Result({"chosen": "induce"}), ValidationError),
    ("screened", process.Result(plan=pk.plan("wing_it")), ValidationError),
    ("screened", process.Result(plan=pk.plan(contract={"trials": 0})), ValidationError),
    ("screened", process.Result(plan=pk.plan(contract={})), ValidationError),
    ("screened", process.Result(plan=pk.plan(expires_at=T0)), ValidationError),
    ("screened", process.Result(plan=pk.plan(parents=[pk.ACTIVE])), Conflict),              # (only proposed)
    ("planned", process.Result({"skill": "skill:" + kit.skill_id(9)}), ValidationError),
    ("planned", process.Result({"made": 1}), ValidationError),
    ("building", process.Result({"trials": 0}), ValidationError),
    ("testing", process.Result({"trials": True}), ValidationError),
    ("planned", process.Result({"skill": pk.ACTIVE}, state="cancelled"), ValidationError),
])
def test_a_move_without_what_it_needs_is_refused_and_changes_nothing(db, oid, at, result, error):
    pk.to(db, oid, at) if at != "screened" else None
    step = process.queue_next(db, oid, T0)
    assert pk.lease(db, step)
    queue.intend(db, step, OWNER, {"attempt": 1})
    before = [kit.rows(db, t) for t in ("growth_opportunities", "growth_steps", "growth_forecasts", "growth_refs")]
    with pytest.raises(error):
        process.complete(db, step, OWNER, T0 + 10, result)
    assert before == [kit.rows(db, t) for t in ("growth_opportunities", "growth_steps", "growth_forecasts", "growth_refs")]


def test_only_the_skill_that_was_built_and_tried_and_is_in_use_makes_an_opportunity_active(db, oid):
    pk.to(db, oid, "building")
    early = process.queue_step(db, oid, "gate", T0)             # a caller that skips the trials
    promote = {"decision": "promote", "reason": "validated", "skill": pk.ACTIVE}
    pk.promoted(db)
    with pytest.raises(Conflict, match="trials"):
        pk.finish(db, early, process.Result(promote))
    queue.release(db, early, OWNER)
    other = pk.notice(db, 2, effect_class="d" * 16).id
    kit.skill(db, 2, source=2)
    kit.write(db, "UPDATE nervous_skills SET state='retired', reason='owner' WHERE id=?", (kit.skill_id(2),))
    built = "skill:" + kit.skill_id(2)
    for _kind, result in (("plan", process.Result(plan=pk.plan())), ("induce", process.Result({"skill": built})),
                          ("trial", process.Result({"trials": 2}))):
        pk.finish(db, process.queue_next(db, other, T0), result)
    gate = process.queue_next(db, other, T0)
    for skill in (built, pk.ACTIVE):                            # not in use; in use, but not what was tried
        with pytest.raises(Conflict, match="in use"):
            pk.finish(db, gate, process.Result(promote | {"skill": skill}))
        queue.release(db, gate, OWNER)
    pk.finish(db, gate, process.Result({"decision": "inactive", "reason": "gate_wait"}))
    held = growth.get(db, other)
    assert (held["state"], held["decision_reason"], held["decided_by"]) == ("inactive", "gate_wait", "")


def test_a_gate_that_names_another_skill_than_the_one_tried_is_refused(db, oid):
    pk.to(db, oid, "testing")
    pk.finish(db, process.queue_next(db, oid, T0), process.Result({"trials": 1}))
    pk.promoted(db)
    kit.skill(db, 2, source=2)
    with pytest.raises(Conflict, match="built and tried"):
        pk.finish(db, process.queue_next(db, oid, T0), process.Result(
            {"decision": "promote", "reason": "validated", "skill": "skill:" + kit.skill_id(2)}))
    assert state(db, oid) == "testing"


def test_a_step_left_by_an_opportunity_closed_elsewhere_is_cancelled_when_taken(db, oid):
    step = process.queue_next(db, oid, T0)
    growth.advance(db, oid, "screened", "rejected", T0 + 1)      # (the store alone leaves the step)
    assert pk.lease(db, step) is None
    assert (queue.get(db, step)["state"], queue.get(db, step)["why"]) == ("cancelled", "cancelled")


def test_a_failed_step_turns_the_opportunity_down_with_its_word(db, oid):
    pk.to(db, oid, "planned")
    step = process.queue_next(db, oid, T0)
    pk.finish(db, step, process.Result(state="failed", why="nothing_found", cost={"seconds": 4}))
    assert (state(db, oid), growth.get(db, oid)["decision_reason"]) == ("rejected", "nothing_found")
    assert queue.get(db, step)["state"] == "failed" and growth.get(db, oid)["cost"] == {"seconds": 4}


def test_a_plan_whose_parent_went_out_of_use_is_planned_again_and_a_new_wording_does_not_count(db):
    kit.skill(db, 2, source=2)
    parent = "skill:" + kit.skill_id(2)
    oid = pk.notice(db, 1).id
    pk.finish(db, process.queue_next(db, oid, T0), process.Result(plan=pk.plan(parents=[parent])))
    pk.finish(db, process.queue_next(db, oid, T0), process.Result({"skill": pk.ACTIVE}))
    pk.finish(db, process.queue_next(db, oid, T0), process.Result({"trials": 1}))
    trial = process.queue_next(db, oid, T0)
    # the same body under a newer version: the pin holds
    kit.write(db, "UPDATE nervous_skills SET state='superseded', reason='superseded_by_version' WHERE id=?",
              (kit.skill_id(2),))
    kit.write(db, "INSERT INTO nervous_skills(id, lineage, version, state, reason, environment, env_class, intent_class, "
                  "verbs, body, body_digest, support, origin_device, created_at, state_at, updated_at) SELECT ?, lineage, "
                  "2, 'active', 'validated', environment, env_class, intent_class, verbs, body, body_digest, support, "
                  "origin_device, created_at, state_at, updated_at FROM nervous_skills WHERE id=?",
              (kit.skill_id(3), kit.skill_id(2)))
    assert pk.lease(db, trial) and process.recheck(db, trial, OWNER, T0 + 1) == ""
    kit.write(db, "UPDATE nervous_skills SET state='retired', reason='decayed' WHERE id=?", (kit.skill_id(3),))
    assert process.recheck(db, trial, OWNER, T0 + 2) == "stale_version"
    held = growth.get(db, oid)
    assert (held["state"], held["chosen"], held["parents"]) == ("planned", "", [])
    assert queue.get(db, trial)["state"] == "cancelled"
    again = process.queue_next(db, oid, T0 + 3)
    assert queue.get(db, again)["kind"] == "plan" and queue.get(db, again)["seq"] == 5
    pk.finish(db, again, process.Result(plan=pk.plan()))
    rebuilt = process.queue_next(db, oid, T0 + 4)
    assert (queue.get(db, rebuilt)["kind"], state(db, oid)) == ("induce", "planned")
    pk.finish(db, rebuilt, process.Result({"skill": pk.ACTIVE}))
    pk.finish(db, process.queue_next(db, oid, T0 + 5), process.Result({"trials": 1}))
    left = process.queue_next(db, oid, T0 + 6)                    # a trial of the first build counts for nothing now
    assert queue.get(db, left)["kind"] == "trial"


def test_the_steps_of_another_kind_of_opportunity_are_its_callers(db):
    oid = pk.notice(db, 1, kind="review", source="lifecycle").id
    with pytest.raises(ValidationError):
        process.queue_next(db, oid, T0)
    step = process.queue_step(db, oid, "lifecycle", T0, inputs={"case": 1})
    assert process.queue_step(db, oid, "lifecycle", T0) == step                  # one unfinished step at a time
    with pytest.raises(Conflict):
        process.queue_step(db, oid, "review", T0)
    pk.finish(db, step, process.Result({"kept": True}))
    assert state(db, oid) == "noted" and process.close(db, oid, "rejected", "keep", T0 + 11)
    assert not process.close(db, oid, "expired", "expired", T0 + 12)
    with pytest.raises(Conflict):
        process.queue_step(db, oid, "lifecycle", T0)
    with pytest.raises(NotFound):
        process.queue_next(db, "go_" + "f" * 32, T0)


# ---- one step, one effect --------------------------------------------------------------------------------------------------

class World:
    """An effect outside growth's tables: what was made, by whom, and a clock the test moves."""
    def __init__(self, db, result=None):
        self.db, self.made, self.probed, self.at = db, [], 0, pk.clock()
        self.result = result or process.Result({"skill": pk.ACTIVE})

    def work(self, step, renew):
        assert not self.db.in_transaction
        renew()
        self.made.append(step["id"])
        return self.result

    def probe(self, step):
        self.probed += 1
        return self.result.effect if step["id"] in self.made else None

    def run(self, step, holder=OWNER, **kw):
        return process.perform(self.db, step, holder, lambda: self.at, **{
            "mode": "rest", "owner_ref": PERIOD, "intent": lambda s: {"attempt": s["tries"]}, "probe": self.probe,
            "work": self.work} | kw)


@pytest.fixture
def build(db, oid):
    pk.to(db, oid, "planned")
    return process.queue_next(db, oid, T0)


def test_a_step_run_twice_has_one_effect(db, oid, build):
    world = World(db)
    assert world.run(build) == "done" and world.run(build, OTHER) == "busy"
    assert (world.made, world.probed, state(db, oid)) == ([build], 0, "building")


def test_a_crash_between_the_effect_and_its_record_is_found_and_not_repeated(db, oid, build):
    world = World(db)

    def dies(step, renew):
        world.work(step, renew)
        raise KeyboardInterrupt                                # (no handler of the step runs, as in a kill)
    with pytest.raises(KeyboardInterrupt):
        world.run(build, work=dies)
    assert queue.get(db, build)["state"] == "leased" and world.run(build, OTHER) == "busy"
    world.at = pk.clock(mono=5.0, boot="boot-2")                # the machine started again
    assert process.recover(db, world.at) == {"reclaimed": 1}
    assert world.run(build, OTHER, mode="sleep", owner_ref=CYCLE, sleep_step="growth_step") == "done"
    assert (world.made, world.probed, state(db, oid)) == ([build], 1, "building")


def test_a_crash_before_the_effect_is_probed_and_then_done_once(db, oid, build):
    world = World(db)

    def dies(step, renew):
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        world.run(build, work=dies)
    world.at = pk.clock(mono=100.0 + queue.TTL + 1)
    assert process.recover(db, world.at) == {"reclaimed": 1} and world.run(build) == "done"
    assert (world.made, world.probed) == ([build], 1)


@pytest.mark.parametrize("ending", ["stopped", "error"])
def test_a_step_given_back_after_its_effect_is_probed_too(db, build, ending):
    world = World(db)

    def interrupted(step, renew):
        world.work(step, renew)
        raise process.Stopped("user_returned", T0 + 60) if ending == "stopped" else OSError("the disk")
    if ending == "stopped":
        assert world.run(build, work=interrupted) == "user_returned"
        assert world.run(build) == "busy"                       # not before its time
        world.at = pk.clock(T0 + 60)
    else:
        with pytest.raises(OSError):
            world.run(build, work=interrupted)
        assert queue.get(db, build)["why"] == "error"
    assert world.run(build, OTHER) == "done" and (world.made, world.probed) == ([build], 1)


def test_an_effect_found_is_recorded_though_the_step_could_no_longer_be_started(db, oid, build):
    """The probe comes before the checks: what happened is known before what may still happen is asked."""
    world = World(db)

    def interrupted(step, renew):
        world.work(step, renew)
        raise process.Stopped("no_time")
    world.run(build, work=interrupted)
    world.at = pk.clock(T0 + 31 * DAY)                          # the plan's time has passed
    assert process.sweep(db, world.at.now) == {}                # not closed while an intent is unanswered
    assert world.run(build) == "done" and world.made == [build] and state(db, oid) == "building"
    assert process.sweep(db, world.at.now) == {"expired": 1}


def test_a_worker_that_lost_its_lease_writes_nothing_and_its_step_has_one_effect(db, oid, build):
    slow = World(db)

    def sleeps(step, renew):
        assert process.recover(db, pk.clock(mono=1000.0)) == {"reclaimed": 1}
        fast = World(db)
        fast.at = pk.clock(mono=1000.0)
        assert fast.run(build, OTHER) == "done"
        renew()                                                 # wakes up, before its own effect
        raise AssertionError("it went on")
    with pytest.raises(LostLease):
        slow.run(build, work=sleeps)
    assert slow.made == [] and state(db, oid) == "building" and queue.get(db, build)["state"] == "done"
    with pytest.raises(LostLease):
        process.complete(db, build, OWNER, T0 + 11, process.Result({"skill": pk.ACTIVE}))
    with pytest.raises(LostLease):
        process.recheck(db, build, OWNER, T0 + 11)


def test_a_lease_is_renewed_as_the_work_goes_on(db, build):
    world = World(db)

    def long(step, renew):
        for n in range(1, 4):
            world.at = pk.clock(mono=100.0 + n * 100)
            renew()
            assert process.recover(db, world.at) == {}
        return world.result
    assert world.run(build, work=long) == "done"


def test_a_refusal_gives_the_step_back_with_its_word_and_does_nothing(db, oid, build):
    world = World(db)
    assert world.run(build, refuse=lambda step: ("budget", T0 + DAY)) == "budget"
    held = queue.get(db, build)
    assert (held["state"], held["why"], held["not_before"], held["intent"]) == ("queued", "budget", T0 + DAY, None)
    assert growth.get(db, oid)["hold"] == "budget" and world.made == []
    world.at = pk.clock(T0 + DAY)
    assert world.run(build, refuse=lambda step: "") == "done" and growth.get(db, oid)["hold"] == ""


def test_work_is_never_done_inside_a_transaction(db, build):
    with pytest.raises(ValidationError), store.write(db):
        World(db).run(build)
    assert queue.get(db, build)["state"] == "queued"


# ---- the clock ----------------------------------------------------------------------------------------------------------------

def test_a_clock_set_back_neither_ends_a_plan_nor_freezes_its_step(db):
    late = T0 + 400 * DAY
    oid = pk.notice(db, 1, now=late).id
    step = process.queue_next(db, oid, late)
    pk.finish(db, step, process.Result(plan=pk.plan(expires_at=late + 30 * DAY, forecast=pk.FORECAST | {
        "expires_at": late + DAY})), now=late)
    build = process.queue_next(db, oid, late)
    assert pk.lease(db, build, at=pk.clock(late))
    queue.release(db, build, OWNER, not_before=late + DAY, why="no_time")
    assert process.recover(db, pk.clock(T0), clock_broke=True) == {}
    assert growth.get(db, oid)["expires_at"] == T0 + 30 * DAY            # the length it had
    assert [s["id"] for s in queue.ready(db, T0)] == [build]
    assert {f["outcome"] for f in forecasts.forecasts(db)} == {"unknown"}
    assert World(db).run(build) == "done" and state(db, oid) == "building"


def test_without_a_broken_clock_a_later_row_of_another_worker_is_left_alone(db):
    oid = pk.notice(db, 1, now=T0 + 5).id
    process.queue_next(db, oid, T0 + 5)
    need = process.foresee_need(db, kit.EFFECT, T0 + 5, **pk.FORECAST)
    assert process.recover(db, pk.clock(T0 + 4)) == {}
    assert forecasts.get(db, need)["state"] == "open" and growth.get(db, oid)["next_at"] == T0 + 5
