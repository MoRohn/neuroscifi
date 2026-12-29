"""The whole learning chain on the real timers: three verified typed requests of one wording, a need noticed, a skill
induced, tried in the sandbox, put in use by the gate, and the fourth request served by it. In Rest alone, in Rest
interrupted by the person, in Sleep alone, and begun in one and finished in the other. The model is scripted and no step
of the chain may call it."""
import pytest

import chainkit as ck
import sleep_testkit as sk
from chainkit import DAY, MINUTE
from neuroscifi.growth import queue
from neuroscifi.instance import schema
from neuroscifi.nervous import trials
from neuroscifi.webcortex import scheduler

NIGHT = sk.T0 + DAY + 60


@pytest.fixture
def no_model(monkeypatch):
    """Learning time without a model: any call through the gateway, and any scripted one, fails the test."""
    from neuroscifi.inference import gateway

    def refuse(*args, **kwargs):
        raise AssertionError("a learning step called a model")

    def forbid():
        for name in ("_open", "_call", "chat"):
            monkeypatch.setattr(gateway.Gateway, name, refuse)
    return forbid


def served(world, before):
    """The fourth request of the wording: a reflex, with fewer model calls, and the folder as asked."""
    fourth = world.rename(3)
    assert (fourth.outcome, fourth.fired) == ("verified", True)
    assert fourth.calls < min(d.calls for d in before)
    assert (world.ws / "goal.txt").is_file() and not (world.ws / "plan.txt").exists()
    return fourth


def test_one_rest_period_takes_a_repeated_request_to_a_skill_in_use(tmp_path, monkeypatch, no_model):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    before = world.three()
    assert world.count("growth_opportunities") == 0 and world.skills() == []
    no_model()
    world.rested()
    skill = ck.in_use_once(world)
    assert [k for k, s in world.steps if s == "done"] == ["plan", "induce", "trial", "gate"]
    assert world.closes == ["no_work"]                                            # one period, and nothing left to do
    need = world.opportunity
    assert (need["kind"], need["source"], need["chosen"]) == ("atomic", "repeat_success", "induce")
    evidence = {r for role, _k, r in ck.growth.refs(world.db, "opportunity", need["id"]) if role == "evidence"}
    assert evidence == {d.episode["id"] for d in before}
    spent = ck.period.periods(world.db)[0]["spent"]
    assert spent["steps"] == 4 and spent["operations"] == world.charged()
    fourth = served(world, before)
    assert fourth.episode["skill_id"] == skill["id"]


def test_the_person_back_in_the_middle_is_served_at_once_and_the_next_period_finishes(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    before = world.three()
    real, ran = trials.sandbox, []

    def interrupted(*args, **kwargs):
        out = real(*args, **kwargs)
        ran.append(out)
        if len(ran) == 5:                                   # the person asks something while the fifth trial runs
            person_asks(world)
        return out
    monkeypatch.setattr(trials, "sandbox", interrupted)
    world.rested()
    assert len(ran) == 5 and world.closes == ["user_returned"]
    assert len(world.trials("sandbox")) == 5 and world.skills("active") == []
    assert not [s for s in queue.steps(world.db) if s["state"] == "leased"]
    assert world.opportunity["state"] == "testing"
    finish_task(world)
    world.rested(40)
    ck.in_use_once(world)
    assert len(world.trials("sandbox")) == len(ran) and world.closes[:2] == ["user_returned", "no_work"]
    served(world, before)


def person_asks(world):
    now = world.clock()
    with ck.store.write(world.db):
        world.db.execute("INSERT INTO web_tasks(id, objective, mode, status, origin, created_at, updated_at) "
                         "VALUES('t-1', 'Which plover nests here?', 'quick_lookup', 'reading', 'cli', ?, ?)", (now, now))


def finish_task(world):
    world.machine.awake(MINUTE)
    with ck.store.write(world.db):
        world.db.execute("UPDATE web_tasks SET status='completed', finished_at=? WHERE id='t-1'", (world.clock(),))


def test_sleep_alone_takes_the_same_chain_to_the_same_end(tmp_path, monkeypatch, no_model):
    world = ck.World(tmp_path, monkeypatch, enabled=True, idle=False)          # learning in Sleep only
    before = world.three()
    sk.sleep_on(world.db)
    no_model()
    out = sk.run_cycle(world.db, NIGHT, passes=20)
    assert out["state"] == "completed"
    ck.in_use_once(world)
    assert [k for k, s in world.steps if s == "done"] == ["plan", "induce", "trial", "gate"]
    states = dict(world.db.execute("SELECT step, state FROM sleep_steps WHERE step LIKE 'nervous.%'").fetchall())
    assert set(states.values()) == {"done"} and "nervous.trial.1" in states
    spent = world.db.execute("SELECT spent FROM sleep_cycles").fetchone()[0]
    assert '"model_calls":0' in spent.replace(" ", "") or "model_calls" not in spent
    world.clock.t = NIGHT + 3 * 3600
    served(world, before)


def test_what_rest_began_sleep_finishes_with_the_same_opportunity_and_no_trial_twice(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    before = world.three()
    real, ran = trials.sandbox, []

    def interrupted(*args, **kwargs):
        out = real(*args, **kwargs)
        ran.append(out)
        if len(ran) == 5:
            person_asks(world)
        return out
    monkeypatch.setattr(trials, "sandbox", interrupted)
    world.rested()
    begun, tried = world.opportunity["id"], [t["id"] for t in world.trials()]
    finish_task(world)
    sk.sleep_on(world.db)
    world.clock.t = NIGHT
    assert sk.run_cycle(world.db, NIGHT, passes=20)["state"] == "completed"
    ck.in_use_once(world)
    assert world.opportunity["id"] == begun and [t["id"] for t in world.trials()][:len(tried)] == tried
    assert len(ran) == len(world.trials("sandbox"))
    world.clock.t = NIGHT + 3 * 3600
    served(world, before)


@pytest.mark.parametrize("fields", [None, {"enabled": False}])
def test_with_rest_off_ordinary_use_and_the_timers_write_no_growth_row(tmp_path, monkeypatch, fields):
    world = ck.World(tmp_path, monkeypatch, **(fields or {}))
    world.three()
    world.rested()
    sk.sleep_on(world.db)
    assert sk.run_cycle(world.db, NIGHT, passes=20)["state"] == "completed"
    for table in (*schema.GROWTH_TABLES, *schema.REST_TABLES, "nervous_trial_days"):
        assert world.count(table) == 0, table
    (skill,) = world.skills()
    assert skill["state"] == "active"                       # Sleep learned as it always did


def hourly(world, monkeypatch):
    """The worker's loop, once, with nothing queued and Sleep off: the hourly pass."""
    scheduler.state.set_config(world.db, {"enabled": True}, world.clock())
    monkeypatch.setattr(scheduler, "claim_next", lambda *a, **k: None)
    world.machine.awake(3 * MINUTE)
    return scheduler.work(world.path, once=True, clock=world.clock)


def test_the_hourly_pass_notices_and_queues_what_rest_then_does(tmp_path, monkeypatch):
    """It has no period and no cycle, so it holds no step: it keeps its housekeeping and queues for the one process."""
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    hourly(world, monkeypatch)
    assert world.steps == [("plan", "queued")] and world.skills() == []
    begun = world.opportunity["id"]
    world.rested()
    ck.in_use_once(world)
    assert world.opportunity["id"] == begun


def test_the_hourly_pass_learns_as_before_while_rest_is_off(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch)
    world.three()
    hourly(world, monkeypatch)
    (skill,) = world.skills()
    assert skill["state"] == "proposed" and world.trials("sandbox") == [] and world.count("growth_opportunities") == 0


def test_sleep_does_not_learn_a_second_time_beside_the_one_process(tmp_path, monkeypatch):
    """With an allowance of Sleep's own as well, the day's shared total is all that is spent."""
    from neuroscifi.nervous import config
    world = ck.World(tmp_path, monkeypatch, enabled=True, idle=False, trial_operations=5)
    world.three()
    with ck.store.write(world.db):
        config.write_row(world.db, config.NervousConfig(night_operations=100, night_operations_cap=100), world.clock(),
                         by=config.OWNER_WRITERS[0])
    sk.sleep_on(world.db)
    assert sk.run_cycle(world.db, NIGHT, passes=20)["state"] == "completed"
    assert len(world.trials("sandbox")) == world.charged() == 5
