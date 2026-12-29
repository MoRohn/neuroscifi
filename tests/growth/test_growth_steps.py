"""growth/steps.py: what each step does, what it asks before, and what is written of the choice."""
from datetime import datetime, timezone

import pytest

import chainkit as ck
from chainkit import DAY
from neuroscifi.growth import planner, process, queue, steps, view
from neuroscifi.growth import store as growth
from neuroscifi.instance import store
from neuroscifi.nervous import config as nervous_config, learn, record, trials
from neuroscifi.rest import work
from neuroscifi.webcortex import projects


@pytest.fixture
def world(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    return world


def once(world, **kw):
    """One step, then the time is over."""
    done = []

    def left():
        return 0.0 if any(s["state"] == "done" for s in queue.steps(world.db)[len(done):]) else 600.0
    done += [s for s in queue.steps(world.db) if s["state"] == "done"]
    return ck.advance(world, left=left, **kw)


# ---- the choice ------------------------------------------------------------------------------------------------------

def test_every_step_was_chosen_before_it_began_with_its_figures_and_the_alternatives(world):
    ck.advance(world)
    ck.in_use_once(world)
    chosen = {f["subject"]: f for f in world.forecasts()}
    done = [s for s in queue.steps(world.db) if s["state"] == "done"]
    assert len(done) == 4
    for step in done:
        f = chosen[step["id"]]
        assert f["committed_at"] <= step["started_at"] and f["choice"] == step["kind"] and f["outcome"] == "hit"
        assert f["version"] == planner.VERSION
        assert any(a["way"] in ("wait", "none") and a["score"] == 0 for a in f["alternatives"] if "way" in a)
        assert {"demand", "value", "timing", "success", "score"} <= set(f["inputs"])
        assert f["inputs"]["demand"]["requests"] == 3 and f["inputs"]["value"]["saved_s"] > 0
        assert step["cost"]["seconds"] >= 0
    trial = next(s for s in done if s["kind"] == "trial")
    assert trial["cost"]["operations"] == world.charged()


def test_a_step_that_does_not_fit_the_time_left_is_not_started(world):
    out = ck.advance(world, left=1.0)
    assert out["steps"] == 0 and world.steps == [("plan", "queued")] and world.forecasts() == []
    assert not queue.steps(world.db)[0]["tries"]


def test_one_call_goes_no_further_than_its_slice(world):
    out = ck.advance(world, seconds=0.0)
    assert out["steps"] == 0 and out["left"] is True                              # (there is work: the caller calls again)


# ---- the owner decides -----------------------------------------------------------------------------------------------

def test_without_a_live_grant_nothing_is_noticed_tried_or_written(world):
    with store.write(world.db):
        world.db.execute("UPDATE nervous_grants SET revoked_at=?, revoked_by='owner_cli'", (world.clock(),))
    assert ck.advance(world)["steps"] == 0
    assert world.count("growth_opportunities") == 0 and world.skills() == []


def test_a_grant_withdrawn_in_the_middle_stops_the_trials(world, monkeypatch):
    real, ran = trials.sandbox, []

    def withdrawn(*args, **kwargs):
        ran.append(real(*args, **kwargs))
        if len(ran) == 2:
            with store.write(world.db):
                world.db.execute("UPDATE nervous_grants SET revoked_at=?, revoked_by='owner_cli'", (world.clock(),))
        return ran[-1]
    monkeypatch.setattr(trials, "sandbox", withdrawn)
    ck.advance(world)
    ck.advance(world)
    assert len(ran) == 2 and world.skills("active") == []


def test_a_gate_that_wants_the_owner_leaves_the_skill_out_of_use(world, monkeypatch):
    from neuroscifi.instance import learning_gate
    real = learning_gate.tier

    def asks(db, change, **kw):
        answer = real(db, change, **kw)
        return learning_gate.Decision("ask", "too_risky") if world.skills("eligible") else answer
    monkeypatch.setattr(learning_gate, "tier", asks)
    ck.advance(world)
    (skill,) = world.skills()
    assert skill["state"] == "eligible" and world.opportunity["state"] == "inactive"


# ---- what does not become a skill ------------------------------------------------------------------------------------

def test_a_skill_that_fails_its_trials_is_retired_and_its_need_rejected(world, monkeypatch):
    monkeypatch.setattr(trials, "_run", lambda *a: (False, 1, {"post": 0}))
    ck.advance(world)
    (skill,) = world.skills()
    assert skill["state"] == "retired" and world.opportunity["state"] == "rejected"
    assert ck.advance(world)["steps"] == 0 and len(world.skills()) == 1           # the same lessons start nothing again


def test_a_skill_that_could_never_be_found_by_its_goal_is_not_built_and_the_reason_is_kept(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    for name, path in (("reports", "a.txt"), ("drafts", "b.txt"), ("archive", "c.txt")):
        done = world.ask(f"Make a folder named {name}; then make {path} read-only", [path], [ck.typed.there(name)],
                         [ck.typed.make(name), ("set_permissions", {"path": path, "change": "read_only"})])
        assert done.outcome == "verified"
    ck.advance(world)
    assert world.skills() == []
    assert (world.opportunity["state"], world.opportunity["decision_reason"]) == ("rejected", "goal_incomplete")
    assert view.why("goal_incomplete") == view.WHY["goal_incomplete"]


def test_a_version_waiting_on_a_projects_lessons_is_never_given_to_a_need_of_none(world, monkeypatch):
    """Not by the build, and not by the probe of a build that died before it made anything."""
    ours = [e["id"] for e in record.episodes(world.db)]
    made = []
    for a, b in (("a1.txt", "b1.txt"), ("a2.txt", "b2.txt"), ("a3.txt", "b3.txt")):
        done = world.ask(*ck.typed.renaming(a, b))
        made.append(done.episode["id"])
        with store.write(world.db):
            projects.tag(world.db, "task", done.task, projects.name("Garden"))
    one = record.episode(world.db, ours[0])
    place = ("files", one["intent_class"], one["env_class"])
    theirs, word = learn.build(world.db, *place, world.clock(), lambda *a: None, lambda e: e in made)
    assert word == "induced" and learn.built(world.db, *place) == theirs
    assert learn.build(world.db, *place, world.clock(), lambda *a: None, lambda e: e in ours) == (None, "same_body")
    assert learn.build(world.db, *place, world.clock(), lambda *a: None, lambda e: e in made)[0] == theirs

    real = steps.EXECUTORS["induce"].work

    def dies(worker, step, renew):
        if growth.get(worker.db, step["opportunity_id"])["project_digest"] is None:
            raise ck.Killed()
        return real(worker, step, renew)

    def waits(worker, step, renew):
        raise process.Stopped("unavailable")
    monkeypatch.setitem(steps.EXECUTORS, "trial", steps.EXECUTORS["trial"]._replace(work=waits))   # (theirs stays waiting)
    with monkeypatch.context() as m:
        m.setitem(steps.EXECUTORS, "induce", steps.EXECUTORS["induce"]._replace(work=dies))
        with pytest.raises(ck.Killed):
            ck.advance(world)
    assert record.skill(world.db, theirs)["state"] == "proposed"
    world.clock.t += 3600.0                                                       # (the dead worker's lease runs out)
    world.machine.mono += 3600.0
    ck.advance(world)
    (need,) = [o for o in growth.opportunities(world.db) if o["kind"] == "atomic" and o["project_digest"] is None]
    assert [s["state"] for s in queue.steps(world.db, opportunity_id=need["id"]) if s["kind"] == "induce"] == ["failed"]


def test_a_step_that_keeps_raising_is_given_up(world, monkeypatch):
    def broken(*args):
        raise RuntimeError("no")
    monkeypatch.setattr(learn, "build", broken)
    for _ in range(3):
        with pytest.raises(RuntimeError):
            ck.advance(world)
    ck.advance(world)
    assert world.opportunity["state"] == "rejected" and world.opportunity["decision_reason"] == "step_failed"


# ---- the day's one total ---------------------------------------------------------------------------------------------

def midnight(world):
    now = datetime.fromtimestamp(world.clock(), timezone.utc)
    return (now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()) + DAY


def test_with_no_nightly_operations_a_files_proposal_is_tried_in_rest(world):
    assert nervous_config.load(world.db).config.night_operations == 0              # Sleep's own allowance stays zero
    ck.advance(world)
    assert len(world.trials("sandbox")) == 15 and nervous_config.load(world.db).config.night_operations == 0


def test_the_day_takes_no_more_than_its_total_whoever_asks(world):
    out = ck.advance(world, cap=5)
    assert out["operations"] == world.charged() == 5 and len(world.trials("sandbox")) == 5
    ck.advance(world, cap=5, mode="sleep", owner_ref=ck.growthkit.CYCLE, holder="h:2:2:sleep")
    assert world.charged() == 5
    waits = [s for s in queue.steps(world.db) if s["state"] == "queued"][0]
    assert waits["kind"] == "trial" and waits["not_before"] == midnight(world)
    world.clock.t = midnight(world) + 1
    ck.advance(world, cap=400)
    ck.in_use_once(world)


def test_no_trial_runs_that_the_day_cannot_take(world, monkeypatch):
    ran = ck.begun(monkeypatch)
    ck.advance(world, cap=5)
    assert len(ran) == len(world.trials("sandbox")) == world.charged() == 5        # none ran and went uncounted
    waits = [s for s in queue.steps(world.db) if s["state"] == "queued"][0]
    assert (waits["kind"], waits["why"], waits["not_before"]) == ("trial", "budget", midnight(world))


def test_a_day_another_worker_fills_in_the_middle_stops_the_next_trial(world, monkeypatch):
    """The room is asked before each trial, not once a step: 397 operations go to someone else during the third."""
    day = datetime.fromtimestamp(world.clock(), timezone.utc).date().isoformat()
    ran = ck.begun(monkeypatch)
    ck.at_trial(monkeypatch, 3, lambda: learn.charge(world.db, day, 397, 400))
    ck.advance(world, cap=400)
    assert len(ran) == len(world.trials("sandbox")) == 3 and world.charged() == 400


def test_a_retest_the_day_cannot_finish_waits_for_the_next(world, monkeypatch):
    ck.advance(world)
    ck.in_use_once(world)
    world.clock.t += 30 * DAY + 60
    before, ran = world.charged(), ck.begun(monkeypatch)
    ck.advance(world, cap=1)
    assert len(ran) == 1 and world.charged() == before + 1
    (waits,) = [s for s in queue.steps(world.db) if s["kind"] == "settle"]
    assert (waits["state"], waits["why"], waits["not_before"]) == ("queued", "budget", midnight(world))


def test_the_hourly_pass_draws_on_the_same_total_when_learning_is_in_sleep_only(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True, idle=False, trial_operations=3)
    ledger = work.hourly(world.db, world.clock)["ledger"]
    assert [ledger(1), ledger(2), ledger(1)] == [True, True, False] and world.charged() == 3
    world.rest(enabled=True, trial_operations=3)
    assert set(work.hourly(world.db, world.clock)["parts"]).isdisjoint({"induce", "trials", "promote"})
    world.rest(enabled=False)
    assert work.hourly(world.db, world.clock) == {}


# ---- the delayed retest ----------------------------------------------------------------------------------------------

def test_a_month_later_the_skill_is_tried_on_variants_it_never_met(world):
    ck.advance(world)
    skill = ck.in_use_once(world)
    (kept,) = world.forecasts("hypothesis")
    assert kept["subject"] == skill["id"] and kept["due_at"] == pytest.approx(world.clock() + 30 * DAY)
    first, passed = {t["id"] for t in world.trials()}, skill["trials_passed"]
    assert ck.advance(world)["steps"] == 0                                        # not before its day
    world.clock.t += 30 * DAY + 60
    assert ck.advance(world)["steps"] == 1
    again = [t for t in world.trials("sandbox") if t["id"] not in first]
    variants = nervous_config.load(world.db).config.trial_variants
    assert [t["detail"]["variant"] for t in again] == list(range(15, 15 + variants))
    assert world.skills()[0]["trials_passed"] == passed + variants
    assert world.opportunity["state"] == "retained" and world.forecasts("hypothesis")[0]["outcome"] == "hit"


def test_a_skill_that_no_longer_works_a_month_later_lapses_and_is_stopped_by_a_review(world, monkeypatch):
    ck.advance(world)
    world.clock.t += 30 * DAY + 60
    monkeypatch.setattr(trials, "_run", lambda *a: (False, 1, {"post": 0}))
    ck.advance(world)
    assert world.opportunity["state"] == "lapsed" and world.forecasts("hypothesis")[0]["outcome"] == "failed"
    (skill,) = world.skills()
    assert (skill["state"], skill["reason"]) == ("quarantined", "review")
    assert [(r["trigger_word"], r["decision"]) for r in record.reviews(world.db)] == [
        ("overdue", "quarantine"), ("overdue", "")]


# ---- a clock set back ------------------------------------------------------------------------------------------------

def test_a_clock_set_back_leaves_a_plan_the_time_it_had(world):
    world.rested(1)
    once(world)
    assert world.opportunity["state"] == "planned"
    world.clock.t -= 10 * DAY
    world.rested(1)
    assert world.opportunity["expires_at"] - world.clock() == pytest.approx(30 * DAY, abs=120)


# ---- more trials than the fewest -------------------------------------------------------------------------------------

def test_a_skill_with_one_failure_is_tried_on_past_the_fewest_trials_over_two_calls(world, monkeypatch):
    real, ran = trials._run, []

    def second_fails(*args):
        ran.append(1)
        return (False, 1, {"post": 0}) if len(ran) == 2 else real(*args)
    monkeypatch.setattr(trials, "_run", second_fails)
    ck.advance(world, left=lambda: 0.0 if len(ran) >= 18 else 600.0)
    assert len(ran) == 18 and world.skills()[0]["state"] == "proposed"
    assert [s["effect"]["undecided"] for s in queue.steps(world.db) if s["kind"] == "trial" and s["state"] == "done"] == [1]
    ck.advance(world)
    assert world.skills()[0]["state"] == "active" and world.opportunity["state"] == "active"
    assert world.trials("sandbox")[-1]["detail"]["variant"] == len(ran) - 1 == len(world.trials("sandbox")) - 1
