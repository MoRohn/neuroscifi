"""Growth's look outside in a night: submitted by a Sleep cycle as one task of its own, within every limit of the night and of
the day, kept in the cycle's record, and read by the same process later. No network: a stand-in web and searcher."""
import json
from pathlib import Path
import sys

import pytest

import sleep_testkit as sk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "growth"))

import chainkit as ck  # noqa: E402
from chainkit import WINDOW  # noqa: E402
import lookkit as lk  # noqa: E402
from neuroscifi.growth import budgets, discovery, outside, queue, vocab  # noqa: E402
from neuroscifi.growth import store as growth  # noqa: E402
from neuroscifi.inference import gateway, ledger  # noqa: E402
from neuroscifi.instance import governance, store  # noqa: E402
from neuroscifi.nervous import config as nervous_config, explore  # noqa: E402
from neuroscifi.sleep import admit, agenda, phases  # noqa: E402
from neuroscifi.webcortex import autonomy, orchestrator, scheduler  # noqa: E402
from neuroscifi.webcortex.fixtureweb import FixtureWeb  # noqa: E402


def limit(world, n):
    """The owner's night exploration limit."""
    with store.write(world.db):
        nervous_config.write_row(world.db, nervous_config.NervousConfig(night_operations=n, night_operations_cap=n),
                                 world.clock(), by=nervous_config.OWNER_WRITERS[0])


@pytest.fixture
def web():
    with_web = FixtureWeb().start()
    yield with_web
    with_web.stop()


def asleep(tmp_path, monkeypatch, *, again=False):
    """A skill failed its trials, research is on, Sleep's window is open and its worker runs; the night's limit is 5.
    `again`: the person has since moved three files in another way, so there is a new procedure to try."""
    w = lk.world(tmp_path, monkeypatch)
    lk.failed(w, monkeypatch)
    lk.allow(w)
    if again:
        w.three()
    sk.sleep_on(w.db)
    limit(w, 5)
    ck.until(w, WINDOW + 30)
    monkeypatch.setattr(scheduler, "worker_status", lambda *a, **k: {"running": True})
    # the individual has other subjects of its own to look into; they are not this test's
    real = autonomy.admission
    monkeypatch.setattr(autonomy, "admission", lambda *a, **k: real(*a, **k) if k.get("offered") else {
        "gate": None, "chosen": [], "refused": [], "rule": "unified", "path": k.get("path")})
    return w


@pytest.fixture
def world(tmp_path, monkeypatch):
    return asleep(tmp_path, monkeypatch)


@pytest.fixture
def busy(tmp_path, monkeypatch):
    return asleep(tmp_path, monkeypatch, again=True)


def looks(world):
    return [s for s in queue.steps(world.db) if s["kind"] == "research"]


def charged(world):
    """The looks taken from the night's limit (Sleep's own practice takes from it too)."""
    return world.db.execute("SELECT count(*) FROM web_events WHERE json_extract(detail,'$.growth.night_look')=1").fetchone()[0]


def items(world):
    return agenda.listing(world.db)


def test_a_night_looks_outside_reads_what_came_and_says_so_in_its_own_record(world, web):
    assert ck.night(world, passes=1)["state"] == "running"
    (task,), (item,), (step,) = lk.tasks(world), items(world), looks(world)
    assert (step["mode"], step["state"]) == ("sleep", "done")
    assert task["objective"] in {outside.query(*look) for looks_ in vocab.LOOKS.values() for look in looks_}
    assert (item["kind"], item["ref"], item["task"], item["status"]) == (
        "question", f"opportunity:{lk.look(world)['id']}", f"task:{task['id']}", "submitted")
    lk.research(world, web, {lk.MANUAL: lk.SAYS})
    assert ck.night(world)["state"] == "completed"
    assert len(discovery.sources(world.db)) == 1                    # read in the same night, by a later sub-step
    assert lk.look(world)["decision_reason"] == "harvested" and items(world)[0]["status"] != "submitted"
    assert [s["mode"] for s in queue.steps(world.db, opportunity_id=lk.look(world)["id"])] == ["sleep", "sleep"]
    cycles = world.db.execute("SELECT report, spent FROM sleep_cycles WHERE state<>'missed'").fetchall()
    assert len(cycles) == 1 and json.loads(cycles[0][1])["tasks"] == 1        # (one of the cycle's own tasks)
    assert world.count("rest_periods") == 0


def acquisition(world):
    """The newest acquisition: the one of the requests made since the first failed."""
    return next(o for o in growth.opportunities(world.db) if o["kind"] == "atomic")


def of(world, need, kind):
    return [s for s in queue.steps(world.db, opportunity_id=need["id"]) if s["kind"] == kind]


def test_one_night_submits_waits_reads_and_tries_with_the_hint_and_no_clock_is_moved_for_it(busy, web, monkeypatch):
    called = []
    for name in ("_open", "_call", "chat"):
        monkeypatch.setattr(gateway.Gateway, name, lambda *a, **k: called.append(1))
    first = ck.night(busy, passes=1)
    assert (first["state"], first["reason"]) == ("running", "waiting")
    need, (task,) = acquisition(busy), lk.tasks(busy)
    assert [s["state"] for s in of(busy, need, "trial")] == ["queued"]         # built, and waiting for what was asked
    (unread,) = of(busy, lk.look(busy), "harvest")
    assert (unread["state"], unread["tries"], unread["not_before"]) == ("queued", 0, None)
    assert ck.night(busy, passes=1)["reason"] == "waiting" and of(busy, need, "trial")[0]["tries"] == 0
    assert called == []
    lk.research(busy, web, {lk.MANUAL: lk.SAYS})                               # (the research worker's work)
    called.clear()
    assert ck.night(busy)["state"] == "completed" and called == []
    (night,) = [dict(zip(("id", "opened", "closed", "end", "budget", "spent"), r)) for r in busy.db.execute(
        "SELECT id, opened_at, closed_at, window_end, budget, spent FROM sleep_cycles WHERE state<>'missed'")]
    (source,), (asked,), (read,) = discovery.sources(busy.db), looks(busy), of(busy, lk.look(busy), "harvest")
    need = acquisition(busy)
    (gate,) = of(busy, need, "gate")
    steps = [asked, read, *of(busy, need, "trial"), gate]
    assert {(s["mode"], s["state"], s["owner_ref"]) for s in steps} == {("sleep", "done", None)}
    assert night["opened"] <= asked["finished_at"] <= source["retrieved_at"] <= of(busy, need, "trial")[0]["started_at"]
    assert gate["finished_at"] <= night["closed"] < night["end"] and night["closed"] - night["opened"] < 15 * 60
    assert need["state"] == "active" and ("hint", "source", source["id"]) in growth.refs(busy.db, "opportunity", need["id"])
    budget, spent = json.loads(night["budget"]), json.loads(night["spent"])
    assert budget["model_calls"] == 0 == spent.get("model_calls", 0) and spent["tasks"] == 1 <= budget["tasks"]
    assert spent["requests"] <= budget["requests"] and spent["bytes"] <= budget["bytes"]
    assert charged(busy) == 1 and explore.spent_today(busy.db, busy.clock()) <= 5
    assert task["id"] == lk.tasks(busy)[0]["id"] and len(lk.tasks(busy)) == 1
    assert busy.charged() <= 400


def test_a_night_that_may_not_look_tries_at_once(busy):
    limit(busy, 0)
    ck.night(busy, passes=1)
    assert lk.tasks(busy) == [] and acquisition(busy)["state"] == "active"


def test_a_look_whose_task_failed_holds_no_trial_back(busy, web):
    ck.night(busy, passes=1)
    lk.research(busy, web, {}, down=True)
    assert ck.night(busy)["state"] == "completed"
    need = acquisition(busy)
    assert need["state"] == "active" and discovery.sources(busy.db) == []
    assert [r for r in growth.refs(busy.db, "opportunity", need["id"]) if r[1] == "source"] == []


def test_a_cycle_lost_while_a_look_is_submitted_is_no_error_of_the_look(world, monkeypatch):
    def lost(*args):
        raise phases.cycle.LostLease("slc")
    monkeypatch.setattr(phases, "_mark", lost)
    for _ in range(4):
        ck.night(world, passes=1)
    (step,) = looks(world)
    assert (step["state"], step["why"], queue.returns(step)) == ("queued", "unavailable", (0, 0))
    assert lk.tasks(world) == [] and items(world) == [] and charged(world) == 0 and world.count("growth_days") == 0


@pytest.mark.parametrize("n, expected", [(0, 0), (1, 1), (5, 1)])
def test_the_nights_limit_decides_and_a_look_is_charged_to_it(world, n, expected):
    limit(world, n)
    ck.night(world, passes=1)
    assert len(lk.tasks(world)) == len(items(world)) == expected
    assert charged(world) == expected and explore.spent_today(world.db, world.clock()) <= n
    assert [s["state"] for s in looks(world)] == (["done"] if expected else ["queued"])


def test_a_limit_used_up_today_leaves_no_look_and_forgetting_one_gives_nothing_back(world):
    limit(world, 1)
    ck.night(world, passes=1)
    (task,) = lk.tasks(world)
    governance.forget_research(world.db, task["id"], world.clock())
    assert explore.spent_today(world.db, world.clock()) == 1 and items(world) == []
    with store.write(world.db):
        assert not explore.charge_look(world.db, world.clock())


def test_a_look_of_the_night_leaves_less_of_the_limit_to_practise(world):
    limit(world, 3)
    with store.write(world.db):
        assert [explore.charge_look(world.db, world.clock()) for _ in range(4)] == [True, True, True, False]
    ck.night(world, passes=1)
    assert lk.tasks(world) == [] and explore.spent_today(world.db, world.clock()) == 3


def test_with_research_off_a_night_submits_nothing(world):
    autonomy.disable(world.db, world.clock())
    ck.night(world, passes=1)
    assert lk.tasks(world) == [] and items(world) == [] and charged(world) == 0


def test_the_day_has_one_count_for_rest_and_sleep(world):
    day = ck.steps.datetime.fromtimestamp(world.clock(), ck.timezone.utc).date().isoformat()
    for n in range(2):                                              # Rest used both of the day's looks
        assert budgets.charge_research(world.db, day, f"{n:032x}", 2)
    ck.night(world, passes=1)
    assert lk.tasks(world) == [] and charged(world) == 0


@pytest.mark.parametrize("what", ["no_worker", "spent", "growth"])
def test_what_ends_the_nights_own_research_ends_this_too(world, monkeypatch, what):
    if what == "no_worker":
        monkeypatch.setattr(scheduler, "worker_status", lambda *a, **k: {"running": False})
    elif what == "spent":
        monkeypatch.setattr(phases.cycle, "left_now", lambda *a: {"tasks": 0, "requests": 9, "bytes": 9, "money": 9.0})
    else:
        monkeypatch.setattr(phases, "GROWTH_BOUND", dict.fromkeys(phases.GROWTH_BOUND, -1))
    ck.night(world, passes=1)
    assert lk.tasks(world) == [] and [s["state"] for s in looks(world)] == ["queued"]


def test_the_looks_task_is_bounded_by_what_the_cycle_has_left_and_stops_with_it(world):
    ck.night(world, passes=1)
    (task,) = lk.tasks(world)
    (cycle_row,) = [dict(zip(("id", "budget"), r)) for r in world.db.execute("SELECT id, budget FROM sleep_cycles WHERE state<>'missed'")]
    whole = json.loads(cycle_row["budget"])
    own = json.loads(world.db.execute("SELECT budget FROM web_tasks WHERE id=?", (task["id"],)).fetchone()[0])
    assert own["max_requests"] <= whole["requests"] // whole["tasks"] and own["max_bytes"] <= whole["bytes"] // whole["tasks"]
    assert admit.task_may_run(world.db, task["id"], world.clock()) == (True, None)
    world.machine.awake(3 * 3600)
    assert admit.task_may_run(world.db, task["id"], world.clock())[0] is False


def test_a_look_that_cannot_be_put_in_the_nights_record_is_taken_back_whole(world, monkeypatch):
    monkeypatch.setattr(agenda, "link", lambda *a: False)
    ck.night(world, passes=1)
    assert lk.tasks(world) == [] and items(world) == [] and charged(world) == 0
    assert world.count("growth_days") == 0 and [s["state"] for s in looks(world)] == ["queued"]


def test_no_model_is_called_for_a_look_of_the_night(world, monkeypatch, web):
    called = []
    for name in ("_open", "_call", "chat"):
        monkeypatch.setattr(gateway.Gateway, name, lambda *a, **k: called.append(1))
    ck.night(world, passes=1)
    assert len(lk.tasks(world)) == 1
    lk.research(world, web, {lk.MANUAL: lk.SAYS})
    called.clear()                                                  # (the research worker's own calls are not Sleep's)
    ck.night(world)
    budget, spent = map(json.loads, world.db.execute("SELECT budget, spent FROM sleep_cycles WHERE state<>'missed'").fetchone())
    assert called == [] and budget["model_calls"] == 0 and spent.get("model_calls", 0) == 0
    assert not ledger.ledger_path(world.path).exists()


@pytest.mark.parametrize("n", [0, 200])
def test_the_nights_limit_gives_rest_nothing_and_takes_nothing_from_it(world, monkeypatch, n):
    limit(world, n)
    seen, real = [], autonomy.admission
    monkeypatch.setattr(autonomy, "admission", lambda *a, **k: [seen.append(k["path"]), real(*a, **k)][1])
    lk.advance(world, research=0)                                   # Rest's own limit is what decides for Rest
    assert lk.tasks(world) == []
    world.machine.awake(2 * 86400)
    lk.advance(world, research=2)
    assert len(lk.tasks(world)) == 1 and seen == ["rest"] and items(world) == []
    assert charged(world) == 0
    assert [s["mode"] for s in looks(world)] == ["rest"]


def test_forgetting_the_opportunity_takes_the_item_and_asks_its_task_to_stop(world):
    ck.night(world, passes=1)
    (task,) = lk.tasks(world)
    with store.write(world.db):
        world.db.execute("DELETE FROM growth_opportunities WHERE id=?", (lk.look(world)["id"],))
        done = governance.purge_sleep(world.db, world.clock())
    assert done["agenda_removed"] == 1 and done["tasks_cancelled"] == 1 and items(world) == []
    assert orchestrator.get(world.db, task["id"])["status"] == "cancelled"
