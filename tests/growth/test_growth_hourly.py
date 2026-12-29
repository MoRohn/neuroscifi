"""The hourly pass while Sleep is off, through the worker's own loop: with Rest off it is the pass it was, with Rest on it
keeps its housekeeping (demotion, regression, route decay, regulation) and leaves induction, trials and promotion to
the learning process."""
import pytest

import chainkit as ck
from neuroscifi.nervous import consolidate, record
from neuroscifi.webcortex import scheduler

DAY = ck.DAY
MOVED = {"induce", "trials", "promote"}
ALL = tuple(p for p in consolidate.PASS_PARTS if p != "foresight")           # (foresight ships off, so its part is left out)


@pytest.fixture
def hour(monkeypatch):
    """One turn of the worker with nothing queued: (the arguments the pass was given, its record)."""
    monkeypatch.setattr(scheduler, "claim_next", lambda *a, **k: None)
    real, seen = consolidate.background_pass, []

    def spied(db, now, **kwargs):
        out = real(db, now, **kwargs)
        seen.append((set(kwargs), out))
        return out
    monkeypatch.setattr(consolidate, "background_pass", spied)

    def hour(world):
        scheduler.state.set_config(world.db, {"enabled": True}, world.clock())
        world.machine.awake(3700)
        scheduler.work(world.path, once=True, clock=world.clock)
        given, out = seen.pop()
        assert seen == [] and out["ran"] and world.failures() == []
        return given, out["record"]
    return hour


@pytest.mark.parametrize("fields", [None, {"enabled": False}])
def test_with_rest_off_the_pass_is_called_as_before_and_does_all_its_parts(tmp_path, monkeypatch, hour, fields):
    world = ck.World(tmp_path, monkeypatch, **(fields or {}))
    world.three()
    given, done = hour(world)
    assert given == {"db_path", "stop"}                                     # word for word the call of 05ee925e
    assert tuple(done["parts"]) == ALL and done["parts"]["induce"]["induced"] == 1
    assert world.count("growth_opportunities") == world.count("growth_steps") == world.count("rest_watch") == 0


def test_with_rest_on_only_induction_trials_and_promotion_move(tmp_path, monkeypatch, hour):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    _, done = hour(world)
    assert set(done["parts"]) == set(ALL) - MOVED
    assert {"retire", "regress", "routes", "regulate"} <= set(done["parts"])
    assert world.skills() == [] and world.steps == [("plan", "queued")]     # noticed and queued: the period does it


def test_with_rest_on_the_hourly_pass_still_demotes_replays_and_decays(tmp_path, monkeypatch, hour):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    world.rested()
    skill = ck.in_use_once(world)
    old = world.db.execute("SELECT s, f FROM nervous_routes ORDER BY rowid LIMIT 1").fetchone()
    with ck.store.write(world.db):
        world.db.execute("UPDATE nervous_routes SET updated_at=updated_at-?", (30 * DAY,))
    _, done = hour(world)
    assert done["parts"]["regress"]["replayed"] == 1 and done["parts"]["regress"]["failed"] == 0
    assert done["parts"]["routes"]["decayed"] >= 1
    assert sum(world.db.execute("SELECT s, f FROM nervous_routes ORDER BY rowid LIMIT 1").fetchone()) < sum(old)
    with ck.store.write(world.db):
        world.db.execute("UPDATE nervous_skills SET live_failed=2, live_streak_failed=2 WHERE id=?", (skill["id"],))
    _, done = hour(world)
    assert done["parts"]["retire"]["demoted"] == 1 and record.skill(world.db, skill["id"])["state"] != "active"
