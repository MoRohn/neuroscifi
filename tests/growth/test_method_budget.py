"""Work on the ways of learning has a fifth of the day's trial operations, after ordinary work, and no other allowance."""
import pytest

import chainkit as ck
import growthkit as kit
import methodkit as mk
from neuroscifi.growth import forecasts, methods, queue
from neuroscifi.growth import store as growth
from neuroscifi.nervous import learn, record

DAY = "2027-01-15"


@pytest.fixture
def p(tmp_path, monkeypatch):
    p = mk.Profile(tmp_path / "i.sqlite")
    p.ran = mk.plant(monkeypatch)
    mk.history(p, mk.VARIANTS, methods.active(p.db, *mk.VARIANTS, kit.T0)[0])
    yield p
    p.db.close()


def days(p):
    return p.db.execute("SELECT used, method_used FROM nervous_trial_days ORDER BY day").fetchall()


def test_the_eighty_first_operation_waits_for_the_next_day(p):
    assert learn.METHOD_SHARE == 0.2
    p.advance(cap=400)
    assert days(p) == [(80, 80)] and len(p.ran) == 80
    p.advance(cap=400)
    assert days(p) == [(80, 80)]
    (step,) = queue.steps(p.db, state="queued")
    assert step["kind"] == "compare" and p.now < step["not_before"] <= p.now + kit.DAY
    p.days(1, cap=400)
    assert days(p) == [(80, 80)] * 2


def test_the_share_is_refused_where_it_is_counted(p):
    learn.charge(p.db, DAY, 80, 400, method=True)
    with pytest.raises(learn.Spent):
        learn.charge(p.db, DAY, 1, 400, method=True)
    assert record.trial_day(p.db, DAY) == (80, 80) and learn.room(p.db, DAY, 400, method=True) == 0
    learn.charge(p.db, DAY, 320, 400)                                            # the rest is the ordinary work's
    with pytest.raises(learn.Spent):
        learn.charge(p.db, DAY, 1, 400)


def test_no_share_beyond_what_the_day_has_left(p):
    learn.charge(p.db, DAY, 370, 400)
    assert learn.room(p.db, DAY, 400, method=True) == 30
    with pytest.raises(learn.Spent):
        learn.charge(p.db, DAY, 31, 400, method=True)


def test_a_comparison_takes_the_days_it_needs(p):
    n = 0
    while p.rule(mk.VARIANTS) == "seeded" and n < 20:
        p.days(1, cap=400)
        n += 1
    assert p.rule(mk.VARIANTS) == "edge_first" and max(m for _, m in days(p)) == 80
    assert sum(m for _, m in days(p)) == len(p.ran) == 20 * 32 + 10 * 16 + 10 * 5 and n == 11         # 850 / 80


def test_one_that_does_not_end_in_its_time_is_turned_down(p):
    p.days(45, cap=40)                                  # eight operations a day
    assert p.states(mk.VARIANTS)[1] == ("edge_first", "rejected") and p.changes[0]["state"] == "expired"


def test_ordinary_work_comes_first_and_keeps_its_share(tmp_path, monkeypatch):
    """The scripted three renames, in a profile whose record asks for another way of learning as well."""
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    p = mk.Profile.__new__(mk.Profile)
    p.db, p.path, p.now, p.n = world.db, world.path, world.clock() - kit.DAY, 100
    real = learn.rehearse if hasattr(learn, "rehearse") else None
    mk.plant(monkeypatch)
    assert real is not None
    mk.history(p, mk.VARIANTS, methods.active(p.db, *mk.VARIANTS, kit.T0)[0])
    world.three()
    ck.advance(world, methods=True)
    chosen = [f["choice"] for f in forecasts.forecasts(world.db, kind="step_choice")]       # in the order they were taken
    assert chosen == ["plan", "induce", "trial", "gate", "challenge", "compare"]
    used, method_used = world.db.execute("SELECT used, method_used FROM nervous_trial_days").fetchone()
    assert method_used == 80 and used - 80 == len(world.trials("sandbox")) == 15 # (of 16; one is a replay)
    assert [o["kind"] for o in growth.opportunities(world.db, states=("active",))] == ["atomic"]


def test_rest_brings_the_setting_and_both_switches_are_needed(tmp_path, monkeypatch):
    from neuroscifi.growth import steps
    from neuroscifi.rest import work

    given = []
    monkeypatch.setattr(steps, "advance", lambda db, **kw: given.append(kw["methods"]) or {"opportunities": []})
    world = ck.World(tmp_path, monkeypatch)
    for on, changes in ((False, False), (False, True), (True, False), (True, True)):
        world.rest(enabled=on, method_changes=changes)
        work._advance(world.db, "h", world.clock, lambda: 1.0, mode="use")
    assert given == [False, False, False, True]


def test_rest_asks_the_setting_again_before_a_change_is_put_in_force(tmp_path, monkeypatch):
    from neuroscifi.growth import steps
    from neuroscifi.rest import work

    said = []
    world = ck.World(tmp_path, monkeypatch, enabled=True, method_changes=True)

    def advance(db, **kw):
        for on, changes in ((True, True), (True, False), (False, True)):
            world.rest(enabled=on, method_changes=changes)
            said.append(kw["still"]())
        return {"opportunities": []}
    monkeypatch.setattr(steps, "advance", advance)
    work._advance(world.db, "h", world.clock, lambda: 1.0, mode="use")
    assert said == [True, False, False]
