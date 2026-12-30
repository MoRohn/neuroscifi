"""One opportunity across Rest and Sleep, both ways, on the real timers: the step one of them leaves is the step the other
does, no trial is run or charged twice, the period's row says that work crossed, and a worker that dies at any write of a
handoff leaves nothing repeated, lost or held."""
from contextlib import contextmanager
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "growth"))

import chainkit as ck  # noqa: E402
from chainkit import MINUTE, WINDOW, Killed  # noqa: E402
from neuroscifi.growth import queue  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.rest import period  # noqa: E402

HOURS = 60 * MINUTE


def handoffs(world):
    return [p["handoff"] for p in reversed(period.periods(world.db))]


def waiting(world):
    """The one unfinished step, which nobody holds."""
    (step,) = [s for s in queue.steps(world.db) if s["state"] not in ("done", "failed")]
    assert (step["state"], step["holder"], step["owner_ref"], step["lease_mono"]) == ("queued", "", None, None)
    return step


def finished(world, *begun):
    """The acquisition is whole, and the steps seen before the handoff are the ones that ended."""
    ck.in_use_once(world)
    done = {s["id"]: s for s in queue.steps(world.db)}
    for step in begun:
        assert done[step["id"]]["state"] == "done" and done[step["id"]]["tries"] >= step["tries"]
    return done


def test_the_window_opening_on_a_begun_step_hands_that_step_to_sleep(tmp_path, monkeypatch):
    """The gate's intent is written and nothing decided: the same step, by its id, is asked about and then done by Sleep."""
    world = ck.in_reach_of_the_window(tmp_path, monkeypatch)
    real = queue.intend

    def intend(db, step_id, holder, intent):
        real(db, step_id, holder, intent)
        if queue.get(db, step_id)["kind"] == "gate" and world.clock() < WINDOW:
            ck.until(world, WINDOW + 30)
    monkeypatch.setattr(queue, "intend", intend)
    world.rested()
    assert world.closes == ["sleep_boundary"] and handoffs(world) == ["to_sleep"]
    left, need = waiting(world), world.opportunity["id"]
    assert left["intent"] is not None and (left["tries"], left["mode"]) == (1, "rest")
    assert world.skills("active") == [] and world.charged() == 15
    assert ck.night(world)["state"] == "completed"
    taken = finished(world, left)[left["id"]]
    assert (taken["tries"], taken["mode"]) == (2, "sleep") and world.opportunity["id"] == need


def test_the_window_opening_between_trials_leaves_the_rest_of_them_to_sleep(tmp_path, monkeypatch):
    world = ck.in_reach_of_the_window(tmp_path, monkeypatch)
    ran = ck.at_trial(monkeypatch, 5, lambda: ck.until(world, WINDOW + 30))
    world.rested()
    assert len(ran) == 5 and world.closes == ["sleep_boundary"] and handoffs(world) == ["to_sleep"]
    left, tried, charged = waiting(world), [t["id"] for t in world.trials()], world.charged()
    assert ck.night(world)["state"] == "completed"
    finished(world, left)
    assert [t["id"] for t in world.trials()][:len(tried)] == tried and len(ran) == len(world.trials("sandbox"))
    assert world.charged() == len(ran) > charged


def begun_in_sleep(world, monkeypatch):
    """The person asks during Sleep's fifth trial and is still being served when the window closes."""
    ck.until(world, WINDOW + 30)
    ran = ck.at_trial(monkeypatch, 5, lambda: ck.person_asks(world))
    assert ck.night(world, passes=3)["state"] == "yielding"
    left = waiting(world)
    assert len(ran) == len(world.trials("sandbox")) == 5
    ck.until(world, WINDOW + 2 * HOURS + 60)
    assert ck.night(world)["state"] == "completed"
    assert waiting(world) == left
    ck.finish_task(world)
    return ran, left


def test_what_sleep_could_not_finish_the_next_period_does(tmp_path, monkeypatch):
    world = ck.in_reach_of_the_window(tmp_path, monkeypatch)
    ran, left = begun_in_sleep(world, monkeypatch)
    need, tried = world.opportunity["id"], [t["id"] for t in world.trials()]
    world.rested(40)
    finished(world, left)
    assert world.opportunity["id"] == need and [t["id"] for t in world.trials()][:len(tried)] == tried
    assert len(ran) == len(world.trials("sandbox"))
    assert handoffs(world)[0] == "from_sleep" and set(handoffs(world)[1:]) <= {""}      # once, where it crossed


def test_a_period_that_took_work_from_sleep_and_gives_it_back_says_both(tmp_path, monkeypatch):
    world = ck.in_reach_of_the_window(tmp_path, monkeypatch)
    _, left = begun_in_sleep(world, monkeypatch)
    ck.until(world, WINDOW + ck.DAY - 45 * MINUTE)
    ran = ck.at_trial(monkeypatch, 3, lambda: ck.until(world, WINDOW + ck.DAY + 30))
    world.rested()
    assert len(ran) == 3 and world.closes == ["sleep_boundary"] and handoffs(world) == ["both"]
    again = waiting(world)
    assert ck.night(world)["state"] == "completed"
    finished(world, left, again)


def test_the_days_total_is_one_across_a_handoff(tmp_path, monkeypatch):
    world = ck.in_reach_of_the_window(tmp_path, monkeypatch, trial_operations=8)
    ck.at_trial(monkeypatch, 5, lambda: ck.until(world, WINDOW + 30))
    world.rested()
    assert world.charged() == 5
    assert ck.night(world)["state"] == "completed"
    assert world.charged() == len(world.trials("sandbox")) == 8
    left = waiting(world)
    assert left["why"] == "budget" and left["not_before"] > world.clock()
    ck.until(world, WINDOW + ck.DAY + 30)                     # another day's 8 finish it
    assert ck.night(world)["state"] == "completed"
    finished(world, left)


# ---- a worker that dies ----------------------------------------------------------------------------------------------

def sweep(tmp_path, monkeypatch, world, fifth, crossing, *, least):
    """`crossing(world)`, with `fifth()` during its fifth trial. Kill the worker before every write of it, in turn; then
    let the two timers go on as they would."""
    ran = ck.at_trial(monkeypatch, 5, fifth)
    template = tmp_path / "template.sqlite3"
    world.copy(template)
    real, count, whole = store.write, [0, None], []         # `whole`: the write that put the skill in use

    @contextmanager
    def write(db):
        if count[0] == count[1]:
            raise Killed()
        count[0] += 1
        with real(db):
            yield db
        if not whole and world.opportunity_state() == "active":
            whole.append(count[0])
    monkeypatch.setattr(store, "write", write)
    start = (world.clock.t, world.machine.mono, world.machine.boottime)

    def run(at):
        ran.clear()
        count[:] = [0, at]
        try:
            crossing(world)
        except Killed:
            if world.db.in_transaction:
                world.db.rollback()
        else:
            assert at is None, f"write {at} was not reached"
        count[1] = None
        ran.extend([1] * 5)                                   # nothing more happens during a trial
    run(None)
    ck.in_use_once(world)
    assert whole[0] > least and {s["mode"] for s in queue.steps(world.db, state="done")} == {"rest", "sleep"}
    for n in range(whole[0] + 5):                             # (and the records of it, in the period or the cycle)
        path = tmp_path / f"k{n}.sqlite3"
        path.write_bytes(template.read_bytes())
        world.reopen(path)
        world.clock.t, world.machine.mono, world.machine.boottime = start
        run(n)
        world.machine.awake(11 * MINUTE)                      # past every lease
        if world.count("web_tasks WHERE id='t-1' AND status='reading'"):
            ck.finish_task(world)
        ck.night(world, passes=8, step=5 * MINUTE)
        ck.until(world, max(world.clock(), WINDOW + 2 * HOURS + 60))
        ck.night(world)
        world.rested(2 if world.opportunity["state"] == "active" else 45)
        ck.in_use_once(world)
        assert period.current(world.db) is None, n
        assert world.count("sleep_cycles WHERE state NOT IN ('completed','cancelled','missed')") == 0, n
        path.unlink()


@pytest.fixture
def quick(monkeypatch):
    """A trial that passes without its child process; the records are the real ones."""
    from neuroscifi.nervous import trials
    monkeypatch.setattr(trials, "_run", lambda *a: (True, 1, {"post": 1}))


def test_a_death_at_any_write_from_rest_to_sleep_repeats_and_loses_nothing(tmp_path, monkeypatch, quick):
    world = ck.in_reach_of_the_window(tmp_path, monkeypatch)
    world.rested(29)

    def crossing(world):
        for _ in range(6):
            world.machine.awake(30)
            ck.run.tick(world.db, world.path, holder=ck.WORKER, clock=world.clock,
                        work=ck.work.period(ck.WORKER, world.clock))
        ck.until(world, max(world.clock(), WINDOW + 30))
        ck.night(world)
    sweep(tmp_path, monkeypatch, world, lambda: ck.until(world, WINDOW + 30), crossing, least=100)


def test_a_death_at_any_write_from_sleep_to_rest_repeats_and_loses_nothing(tmp_path, monkeypatch, quick):
    """The person asks during Sleep's fifth trial and the window closes meanwhile; the period after it goes on."""
    world = ck.in_reach_of_the_window(tmp_path, monkeypatch)
    ck.until(world, WINDOW + 90 * MINUTE)

    def crossing(world):
        ck.night(world, passes=2)
        ck.until(world, WINDOW + 2 * HOURS + 60)
        ck.night(world)
        ck.finish_task(world)
        while world.opportunity["state"] != "active" and world.clock() < WINDOW + 3 * HOURS:
            world.machine.awake(30)
            ck.run.tick(world.db, world.path, holder=ck.WORKER, clock=world.clock,
                        work=ck.work.period(ck.WORKER, world.clock))
    sweep(tmp_path, monkeypatch, world, lambda: ck.person_asks(world), crossing, least=100)
