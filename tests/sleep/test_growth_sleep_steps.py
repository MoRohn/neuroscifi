"""The one learning process in Sleep's sub-steps: what the night's own record says of it, whose work a stored step is, no
model call and no use of the exploration limit, and a night that is cut short."""
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace

import pytest

import sleep_testkit as sk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "growth"))

import chainkit as ck  # noqa: E402
from chainkit import WINDOW  # noqa: E402
from neuroscifi.growth import queue  # noqa: E402
from neuroscifi.inference import gateway, ledger  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.nervous import config as nervous_config, consolidate, explore  # noqa: E402
from neuroscifi.sleep import cycle, phases, refs  # noqa: E402

LEARNING = ("nervous.induce", "nervous.trial.1", "nervous.trial.2", "nervous.trial.3")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """At the opening of Sleep's window, with a need nobody has noticed, and learning in Sleep only."""
    world = ck.in_reach_of_the_window(tmp_path, monkeypatch, idle=False)
    ck.until(world, WINDOW + 30)
    return world


def names(result):
    return result.get("opportunities", [])


def test_the_night_says_which_opportunity_it_advanced(world):
    assert ck.night(world)["state"] == "completed"
    ck.in_use_once(world)
    need = f"opportunity:{world.opportunity['id']}"
    told = ck.night_results(world)
    assert names(told["nervous.induce"]) == [need]
    assert [s for s, r in told.items() if names(r)] == ["nervous.induce"]        # the sub-step that did it, once
    assert "handoffs" not in told["nervous.induce"]
    for result in told.values():
        refs.checked(result, strict=True)


def test_the_night_says_that_it_went_on_with_the_work_of_rest(tmp_path, monkeypatch):
    world = ck.in_reach_of_the_window(tmp_path, monkeypatch)
    ck.at_trial(monkeypatch, 5, lambda: ck.until(world, WINDOW + 30))
    world.rested()
    assert ck.night(world)["state"] == "completed"
    ck.in_use_once(world)
    told = ck.night_results(world)["nervous.induce"]
    assert names(told) == [f"opportunity:{world.opportunity['id']}"] and told["handoffs"] == 1


def test_a_sub_step_that_died_before_its_row_still_names_what_it_did(world, monkeypatch):
    real = consolidate.sleep_step

    def dies(db, cycle_id, step, *args, **kwargs):
        if step == "nervous.induce" and not died:
            died.append(1)
            raise ck.Killed()                                 # the learning is recorded, the sub-step is not
        return real(db, cycle_id, step, *args, **kwargs)
    died = []
    monkeypatch.setattr(consolidate, "sleep_step", dies)
    with pytest.raises(ck.Killed):
        ck.night(world)
    ck.in_use_once(world)
    world.machine.awake(cycle.LEASE_SECONDS)
    assert ck.night(world)["state"] == "completed"
    ck.in_use_once(world)
    assert names(ck.night_results(world)["nervous.induce"]) == [f"opportunity:{world.opportunity['id']}"]


def test_a_step_still_waiting_at_the_promotion_sub_step_does_not_end_the_night(world, monkeypatch):
    """That sub-step runs inside Sleep's own transaction, where no step may be done: it leaves it for later."""
    monkeypatch.setattr(consolidate, "STEP_SECONDS", dict(consolidate.STEP_SECONDS) | dict.fromkeys(LEARNING, 0.0))
    assert ck.night(world)["state"] == "completed"
    assert world.db.execute("SELECT close_reason FROM sleep_cycles WHERE state='completed'").fetchone() == ("work_done",)
    assert world.db.execute("SELECT state, tries FROM sleep_steps WHERE step='nervous.promote'").fetchone() == ("done", 1)
    assert world.steps == [("plan", "queued")]


def test_a_model_call_begun_during_a_sub_step_stops_the_trials(world, monkeypatch):
    """The person's call is later than the sub-step's start, and is seen at the next trial."""
    later = [0.0]
    monkeypatch.setattr(phases, "time", SimpleNamespace(monotonic=lambda: time.monotonic() + later[0]))
    monkeypatch.setattr(cycle, "_monotonic", lambda: time.monotonic() + later[0])

    def talks():
        later[0] = 4.0                                        # the trials took four seconds; the call began in the third
        ledger.Ledger(ledger.ledger_path(world.path)).record({"at": world.clock() + 3, "purpose": "answer", "status": "ok"})
    ran = ck.at_trial(monkeypatch, 5, talks)
    ck.night(world, passes=1)
    assert len(ran) == len(world.trials("sandbox")) == 5
    assert not [s for s in queue.steps(world.db) if s["state"] == "leased"]


# ---- behaviour that stood before this file ---------------------------------------------------------------------------

def test_a_night_with_a_whole_chain_makes_no_model_call(world, monkeypatch):
    called = []
    for name in ("_open", "_call", "chat"):
        monkeypatch.setattr(gateway.Gateway, name, lambda *a, **k: called.append(1))
    assert ck.night(world)["state"] == "completed"
    ck.in_use_once(world)
    assert [k for k, s in world.steps if s == "done"] == ["plan", "induce", "trial", "gate"]
    budget, spent = map(json.loads, world.db.execute("SELECT budget, spent FROM sleep_cycles").fetchone())
    assert called == [] and budget["model_calls"] == 0 and spent.get("model_calls", 0) == 0
    assert not ledger.ledger_path(world.path).exists()        # (every call through the gateway is written there)


@pytest.mark.parametrize("limit", [0, 100])
def test_the_nights_exploration_limit_is_neither_asked_nor_spent(world, limit):
    with store.write(world.db):
        nervous_config.write_row(world.db, nervous_config.NervousConfig(night_operations=limit, night_operations_cap=limit),
                                 world.clock(), by=nervous_config.OWNER_WRITERS[0])
    row = world.db.execute("SELECT value FROM meta WHERE key='nervous'").fetchone()
    assert row is not None and ck.night(world)["state"] == "completed"
    ck.in_use_once(world)
    assert len(world.trials("sandbox")) == world.charged() == 15                  # the same whatever the limit is
    practised = explore.spent_today(world.db, world.clock())                      # by Sleep's own sub-step alone
    assert (practised == 0) == (limit == 0) and ("nervous.explore" in ck.night_results(world)) == (limit > 0)
    assert world.db.execute("SELECT value FROM meta WHERE key='nervous'").fetchone() == row


def test_a_stored_step_says_whether_rest_or_sleep_did_it(tmp_path, monkeypatch):
    world = ck.in_reach_of_the_window(tmp_path, monkeypatch)
    ck.at_trial(monkeypatch, 5, lambda: ck.until(world, WINDOW + 30))
    seen, real = [], queue.intend

    def intend(db, step_id, holder, intent):
        step = queue.get(db, step_id)
        seen.append((step["kind"], step["mode"], step["owner_ref"].split("_")[0], step["sleep_step"]))
        return real(db, step_id, holder, intent)
    monkeypatch.setattr(queue, "intend", intend)
    world.rested()
    assert world.count("sleep_cycles") == world.count("sleep_steps") == 0         # Rest is no cycle
    assert ck.night(world)["state"] == "completed"
    assert seen == [("plan", "rest", "period:rp", None), ("induce", "rest", "period:rp", None),
                    ("trial", "rest", "period:rp", None), ("trial", "sleep", "cycle:slc", "nervous.induce"),
                    ("gate", "sleep", "cycle:slc", "nervous.induce")]
    assert [s["mode"] for s in queue.steps(world.db) if s["state"] == "done"] == ["rest"] * 3 + ["sleep"] * 2
    spent = ck.period.periods(world.db)[0]["spent"]
    assert (spent["steps"], spent["operations"]) == (3, 5)
    assert ck.night_results(world)["nervous.induce"]["n"] == 10


def test_with_rest_off_the_sub_steps_say_what_they_always_said(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch)
    world.three()
    sk.sleep_on(world.db)
    ck.until(world, WINDOW + 30)
    assert ck.night(world)["state"] == "completed" and world.count("growth_opportunities") == 0
    assert not any({"opportunities", "handoffs"} & set(r) for r in ck.night_results(world).values())
