"""growth/planner.py: which step next, from three figures that never read each other."""
import inspect

import pytest

from neuroscifi.growth import planner, steps, vocab

T0, DAY = 1_800_000_000.0, 86400.0
ORDINARY = {"seconds": 12.0, "calls": 3, "reflex": 0, "verified": 1}
SERVED = {"seconds": 1.0, "calls": 1, "reflex": 1, "verified": 1}


def step(name, score, *, check=5.0, since=T0, kind="trial"):
    return {"id": name, "kind": kind, "score": score, "check_s": check, "since": since}


def names(found):
    return [s["id"] for s in found]


def test_the_highest_value_comes_first_and_the_older_need_on_a_tie():
    ranked = planner.rank([step("low", 1), step("late", 5, since=T0 + 1), step("early", 5)], left=60)
    assert names(ranked) == ["early", "late", "low"]


def test_a_step_that_does_not_fit_or_is_worth_less_than_waiting_is_not_chosen():
    assert names(planner.rank([step("long", 9, check=61), step("fits", 1, check=60)], left=60)) == ["fits"]
    assert planner.rank([step("worthless", 0), step("costs", -3)], left=60) == []


def test_the_check_of_what_is_in_use_is_owed_and_waits_only_for_time():
    owed = step("retest", -1, kind="settle", check=30)
    assert names(planner.rank([owed, step("gain", 4)], left=60)) == ["gain", "retest"]
    assert planner.rank([owed], left=29) == []


def test_demand_counts_the_requests_of_the_window_only():
    assert planner.demand([T0 - 2 * DAY, T0 - DAY, T0 - 100 * DAY, T0 + 1], T0) == {
        "requests": 2, "days": 2.0, "uses_30d": 25.0}                           # 2.5 in 3 days
    assert planner.demand([], T0)["uses_30d"] == pytest.approx(0.165)            # never asked: next to nothing


def test_a_request_seldom_made_is_worth_less_than_the_same_request_made_often():
    times = {k: planner.timing(k, []) for k in planner.COLD}
    value = planner.worth([ORDINARY])
    often, seldom = (planner.demand([T0 - n * gap for n in range(3)], T0) for gap in (DAY, 40 * DAY))
    assert planner.score("plan", often, value, times, {}) > planner.score("plan", seldom, value, times, {}) > 0


def test_timing_is_cold_until_enough_runs_and_then_the_ninetieth_percentile():
    cold = planner.timing("trial", [(1.0, 9.0)] * 4)
    assert (cold["runs"], cold["check_s"], cold["done_s"]) == (4, *planner.COLD["trial"])
    warm = planner.timing("trial", [(float(n), 10.0 * n) for n in range(1, 11)])
    assert (warm["runs"], warm["check_s"], warm["done_s"]) == (10, 9.0, 90.0)
    assert planner.timing("trial", [(99.0, 99.0)] * 10 + [(1.0, 1.0)] * 50)["done_s"] == 1.0       # the last 50


def test_a_use_saves_what_a_request_costs_less_what_a_served_one_costs():
    assert planner.worth([ORDINARY])["saved_s"] == 10.0                                 # one call of 2 s remains
    assert planner.worth([ORDINARY, SERVED])["saved_s"] == 10.0                         # a served request takes 2 s
    assert planner.worth([ORDINARY | {"seconds": 0.1}])["now_s"] == 6.0                 # three calls take 2 s each
    failed = planner.worth([ORDINARY, ORDINARY | {"verified": 0}])
    assert (failed["failed_share"], failed["saved_s"]) == (0.5, 160.0)
    assert planner.worth([])["saved_s"] == 0.0


def test_success_starts_at_the_prior_and_follows_what_came_of_the_steps():
    assert planner.success("trial", {}) == 0.9
    assert planner.success("trial", {"trial": (0, 10)}) == 0.45 < planner.success("trial", {"gate": (0, 10)})


def test_no_estimate_takes_another_ones_answer():
    """Demand, value and timing are joined in `score` alone, so none can be bent to reach a choice."""
    assert list(inspect.signature(planner.demand).parameters) == ["asked", "now"]
    assert list(inspect.signature(planner.worth).parameters) == ["asked"]
    assert list(inspect.signature(planner.timing).parameters) == ["kind", "runs"]


def test_every_executor_is_a_kind_of_step_with_a_first_estimate():
    assert set(steps.EXECUTORS) <= set(vocab.STEP_KINDS)
    assert set(steps.EXECUTORS) == set(planner.COLD) == set(planner.REMAINING)
