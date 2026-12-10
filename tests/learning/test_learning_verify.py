"""learning/verify.py (RECURSIVE R3-A1), the second implementation of the utility, on hand-computed cases from spec
15.2 and 16.1: an act is +1 only when every scored scope is right, else the penalty of its most confident wrong scope
(the six-scope case: five right, one confidently wrong is -4, not +0.17); interruptions are charged once per day a
reference was served, once per request that ended unserved, once per new question; a defer costs the vector's defer."""
import pytest

from neuroscifi.learning import config, verify

V1, V2, V3 = (config.COST_VECTORS[name] for name in ("V1", "V2", "V3"))
QUIET = {"new_questions": 0, "reference_served": False, "requests_unserved": 0, "readings": False}


def day(*decisions, **charges):
    return {"decisions": list(decisions)} | QUIET | charges


def act(*scopes):
    return ("act", tuple(scopes))


SIX = act(("camera:a", 0.9, 4), ("camera:b", 0.2, 3), ("camera:c", 0.7, 1), ("partner:d", 0.95, 6),
          ("partner:e", 0.6, 2), ("mechanism", 0.9, 9))
SIX_TRUTH = {"camera:a": 1, "camera:b": 0, "camera:c": 1, "partner:d": 1, "partner:e": 1, "mechanism": 0}


@pytest.mark.parametrize("costs, expected", [(V1, -4.0), (V2, -4.0), (V3, -2.0)])
def test_six_scopes_five_right_and_one_confidently_wrong(costs, expected):
    # the mechanism is held at 1 with 0.9 and is 0: wrong at 0.9 >= 0.8; the other five are right
    assert verify.utility([day(SIX)], [SIX_TRUTH], costs) == expected


@pytest.mark.parametrize("costs", [V1, V2, V3])
def test_six_scopes_all_right_is_plus_one_and_an_unconfident_wrong_is_minus_one(costs):
    assert verify.utility([day(SIX)], [SIX_TRUTH | {"mechanism": 1}], costs) == 1.0
    # partner:e held at 1 with 0.6 and is 0: the most confident wrong scope is held at 0.6
    assert verify.utility([day(SIX)], [SIX_TRUTH | {"mechanism": 1, "partner:e": 0}], costs) == -1.0


@pytest.mark.parametrize("costs, expected", [(V1, -4.0), (V3, -2.0)])
def test_the_penalty_is_that_of_the_most_confident_wrong_scope(costs, expected):
    # two wrong: camera:c at 0.7 and camera:b held at 0 with 0.8 (exactly the threshold: confident)
    scopes = act(("camera:b", 0.2, 1), ("camera:c", 0.7, 1))
    assert verify.utility([day(scopes)], [{"camera:b": 1, "camera:c": 0}], costs) == expected


def test_a_scope_without_a_reading_is_not_scored_and_an_act_with_none_earns_nothing():
    unread = act(("camera:a", 0.9, 3), ("camera:z", 0.99, 0))
    assert verify.utility([day(unread)], [{"camera:a": 1}], V1) == 1.0
    assert verify.utility([day(act(("camera:z", 0.99, 0)))], [{}], V1) == 0.0


def test_one_half_holds_the_relation_one():
    assert verify.utility([day(act(("mechanism", 0.5, 2)))], [{"mechanism": 1}], V1) == 1.0
    assert verify.utility([day(act(("mechanism", 0.5, 2)))], [{"mechanism": 0}], V1) == -1.0


def test_defer_costs_the_vector_s_defer_and_other_decisions_cost_nothing_themselves():
    decisions = [("defer", ()), ("defer", ()), ("observe", ()), ("ask", ()), ("test_reference", ())]
    assert verify.utility([day(*decisions)], [{}], V1) == 0.0
    assert verify.utility([day(*decisions)], [{}], V3) == pytest.approx(-0.2)


def test_an_observe_on_a_day_with_readings_is_scored_as_a_defer():
    """V3: two observes and a defer on a day with readings: 3 x -0.1; the same on a day without: only the defer."""
    decisions = [("observe", ()), ("observe", ()), ("defer", ())]
    assert verify.utility([day(*decisions, readings=True)], [{}], V3) == pytest.approx(-0.3)
    assert verify.utility([day(*decisions, readings=False)], [{}], V3) == pytest.approx(-0.1)
    assert verify.utility([day(*decisions, readings=True)], [{}], V1) == 0.0     # V1's defer costs nothing


def test_a_request_still_open_at_the_end_is_charged_on_the_last_day_by_the_caller():
    """Two days; a request made on the first never served: the caller counts it unserved on the last day (V2)."""
    days = [day(("test_reference", ()), readings=True), day(("observe", ()), readings=True, requests_unserved=1)]
    assert verify.utility(days, [{}, {}], V2) == -0.25               # the unserved request; V2's defer costs 0
    assert verify.utility(days, [{}, {}], V3) == pytest.approx(-1.1)  # the request -1, the observe -0.1


def test_interruptions_are_charged_per_day_served_per_unserved_request_and_per_new_question():
    served = day(("test_reference", ()), ("test_reference", ()), reference_served=True)
    assert verify.utility([served], [{}], V1) == -1.0               # once that day, not per decision
    assert verify.utility([served], [{}], V2) == -0.25
    assert verify.utility([day(requests_unserved=2)], [{}], V1) == -2.0
    assert verify.utility([day(("ask", ()), ("ask", ()), new_questions=1)], [{}], V2) == -1.0


def test_a_run_of_days_is_summed():
    days = [day(act(("camera:a", 0.9, 1)), ("defer", ())),                                   # +1, defer
            day(("test_reference", ()), new_questions=1),                                    # a question
            day(act(("camera:a", 0.85, 2)), reference_served=True),                          # served; wrong at .85
            day(act(("camera:a", 0.7, 3)), requests_unserved=1)]                             # unserved; wrong at .7
    truth = [{"camera:a": 1}, {}, {"camera:a": 0}, {"camera:a": 0}]
    assert verify.utility(days, truth, V1) == 1 + 0 - 1 - 1 - 4 - 1 - 1        # -7
    assert verify.utility(days, truth, V2) == 1 + 0 - 1 - 0.25 - 4 - 0.25 - 1  # -5.5
    assert verify.utility(days, truth, V3) == pytest.approx(1 - 0.1 - 1 - 1 - 2 - 1 - 1)     # -5.1
    assert verify.utility(days, truth, V3) == verify.utility(list(days), list(truth), dict(V3))   # deterministic


@pytest.mark.parametrize("days, truth", [
    ([day(act(("camera:a", 0.9, 1)))], [{}]),                       # the truth lacks a scored scope
    ([day(act(("camera:a", 1.2, 1)))], [{"camera:a": 1}]),          # not a probability
    ([day(("defer", (("camera:a", 0.9, 1),)))], [{}]),              # only an act scores scopes
    ([day(("wait", ()))], [{}]),                                    # not an action
    ([day()], [{}, {}]),                                            # one truth per day
    ([{"decisions": []}], [{}]),                                    # a day record holds its five keys
    ([{"decisions": [], "new_questions": 0, "reference_served": False, "requests_unserved": 0}], [{}]),
    ([day(readings=1)], [{}]),                                      # readings is True or False
    ([day(requests_unserved=-1)], [{}]),
])
def test_input_not_of_the_documented_form_is_refused(days, truth):
    with pytest.raises(ValueError):
        verify.utility(days, truth, V1)


def test_costs_must_hold_every_entry():
    with pytest.raises(ValueError):
        verify.utility([day()], [{}], {"right_act": 1.0})
