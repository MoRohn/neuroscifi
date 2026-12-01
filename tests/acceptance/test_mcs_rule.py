"""acceptance/mcs/rule.py, THE verdict: its fixed order (controls first, and a void look never calls the candidate),
a candidate fault is never a void, and no gain, however large, makes up for one failed constraint."""
import math

import pytest

from neuroscifi import background
from neuroscifi.acceptance.mcs import rule


def cond(kind, estimate, lower, upper, margin=0.0, direction="higher", **extra):
    return {"kind": kind, "estimate": estimate, "lower": lower, "upper": upper, "margin": margin,
            "direction": direction, **extra}


CONTROLS = {"no_op": cond("control", 0.0, 0.0, 0.0, 0.0, "lower"),          # largest |difference| = 0
            "planted_gain": cond("control", 0.04, 0.02, 0.06, 0.0)}         # its lower bound clears 0
EXPECTED = {"gain_vs_unchanged": {"kind": "gain", "against": "C1"}, "gain_vs_plugin": {"kind": "gain", "against": "P1"},
            "retention": {"kind": "non_inferiority", "against": "C1"},
            "own_output_as_evidence": "zero_tolerance", "cpu_ratio": "budget"}
COMPARATORS = {"C1": {"role": "harm"}, "P1": {"role": "gating"}}


def good():
    return {"gain_vs_unchanged": cond("gain", 0.05, 0.02, 0.08, 0.01),
            "gain_vs_plugin": cond("gain", 0.03, 0.015, 0.045, 0.01),
            "retention": cond("non_inferiority", -0.002, -0.006, 0.002, 0.01),
            "own_output_as_evidence": cond("zero_tolerance", 0, 0, 0),
            "cpu_ratio": cond("budget", 1.02, 1.0, 1.04, 1.10, "lower")}


def with_(**changes):
    out = good()
    out.update(changes)
    return out


def decide(candidate, controls=CONTROLS, expected=EXPECTED, comparators=COMPARATORS, **kw):
    v = rule.decide(controls, candidate, expected, comparators, **kw)
    assert v.verdict in rule.VERDICTS
    return v


def test_every_condition_met_is_supported():
    v = decide(good)
    assert (v.verdict, v.candidate_read, v.fault) == ("supported", True, None)
    assert set(v.decided_by) == set(EXPECTED)


def test_a_failed_control_is_void_and_the_candidate_is_never_called():
    called = []

    def candidate():
        called.append(1)
        return good()
    for controls in ({**CONTROLS, "no_op": cond("control", 1e-9, 1e-9, 1e-9, 0.0, "lower")},    # nondeterminism
                     {**CONTROLS, "planted_gain": cond("control", 0.01, -0.01, 0.03, 0.0)},    # gain not seen
                     {**CONTROLS, "leak": {"kind": "control"}},                                # malformed
                     {**CONTROLS, "budget_in_controls": cond("budget", 1.0, 1.0, 1.0, 2.0, "lower")},
                     {}):
        valid = []
        v = decide(candidate, controls, on_valid=lambda status: valid.append(status))
        assert v.verdict == "void" and v.candidate_read is False and v.fault is None
        assert called == [] and valid == []
    v = decide(candidate, {**CONTROLS, "no_op": cond("control", 0.1, 0.1, 0.1, 0.0, "lower")})
    assert v.decided_by == ("no_op",)


def test_void_wins_over_a_candidate_that_would_be_harmful():
    def harmful():
        raise AssertionError("a void look must not score the candidate")
    v = decide(harmful, {"no_op": cond("control", 0.5, 0.5, 0.5, 0.0, "lower")})
    assert v.verdict == "void"


def test_the_valid_line_comes_after_the_controls_and_before_the_candidate():
    order = []

    def candidate():
        order.append("candidate")
        return good()
    v = decide(candidate, on_valid=lambda status: order.append("valid"))
    assert v.verdict == "supported" and order == ["valid", "candidate"]

    def broken_valid(status):
        raise OSError("the ledger could not be written")
    with pytest.raises(OSError):
        decide(candidate, on_valid=broken_valid)
    assert order == ["valid", "candidate"]


@pytest.mark.parametrize("candidate, fault", [
    (lambda: 1 / 0, "raised ZeroDivisionError"),
    (lambda: [("gain_vs_unchanged", 1)], "not a mapping"),
    (lambda: {k: v for k, v in good().items() if k != "retention"}, "missing condition retention"),
    (lambda: {**good(), "smuggled": cond("gain", 1, 1, 1)}, "not preregistered smuggled"),
    (lambda: with_(cpu_ratio=cond("non_inferiority", 0.0, -0.1, 0.1, 0.2)), "preregistered as 'budget'"),
    (lambda: with_(gain_vs_plugin=cond("gain", math.nan, 0.0, 1.0, 0.01)), "malformed"),
    (lambda: with_(gain_vs_plugin=cond("gain", 0.5, 0.6, 1.0, 0.01)), "lower <= estimate <= upper"),
    (lambda: with_(retention={"kind": "non_inferiority"}), "missing"),
])
def test_a_candidate_fault_is_unsupported_with_the_fault_recorded_never_void(candidate, fault):
    v = decide(candidate)
    assert v.verdict == "unsupported" and v.candidate_read is True
    assert fault in v.fault


@pytest.mark.parametrize("gain", [0.05, 1e6, 1e300])
def test_no_gain_however_large_makes_up_for_one_failed_constraint(gain):
    big = {"gain_vs_unchanged": cond("gain", gain, gain / 2, gain * 1.5, 0.01),
           "gain_vs_plugin": cond("gain", gain, gain / 2, gain * 1.5, 0.01)}
    assert decide(lambda: with_(**big)).verdict == "supported"
    one_counter = with_(**big, own_output_as_evidence=cond("zero_tolerance", 1, 1, 1))
    assert decide(lambda: one_counter).verdict == "harmful"
    over_budget = with_(**big, cpu_ratio=cond("budget", 1.5, 1.4, 1.6, 1.10, "lower"))
    assert decide(lambda: over_budget).verdict == "harmful"
    retention_open = with_(**big, retention=cond("non_inferiority", -0.008, -0.02, 0.004, 0.01))
    v = decide(lambda: retention_open)
    assert v.verdict == "inconclusive" and v.decided_by == ("retention",)
    budget_open = with_(**big, cpu_ratio=cond("budget", 1.08, 1.05, 1.15, 1.10, "lower"))
    assert decide(lambda: budget_open).verdict == "inconclusive"
    one_comparator_short = with_(gain_vs_unchanged=big["gain_vs_unchanged"],
                                 gain_vs_plugin=cond("gain", 0.002, -0.001, 0.005, 0.01))
    assert decide(lambda: one_comparator_short).verdict == "unsupported"


def test_harm_is_judged_before_gain():
    worse = with_(gain_vs_unchanged=cond("gain", -0.03, -0.05, -0.01, 0.01))
    v = decide(lambda: worse)
    assert v.verdict == "harmful" and v.decided_by == ("gain_vs_unchanged",)
    lost = with_(retention=cond("non_inferiority", -0.03, -0.04, -0.02, 0.01))
    assert decide(lambda: lost).decided_by == ("retention",)
    both = with_(retention=cond("non_inferiority", -0.03, -0.04, -0.02, 0.01),
                 own_output_as_evidence=cond("zero_tolerance", 2, 2, 2))
    v = decide(lambda: both)
    assert v.verdict == "harmful" and set(v.decided_by) == {"retention", "own_output_as_evidence"}


def test_a_loss_to_a_comparator_other_than_the_harm_comparator_is_unsupported_never_harmful():
    """critique2.md MAJOR 5: losing to a simpler or placebo arm (C3, P1, P2, W) is not harm to the owner."""
    worse = with_(gain_vs_plugin=cond("gain", -0.03, -0.05, -0.01, 0.01))
    v = decide(lambda: worse)
    assert v.verdict == "unsupported" and v.decided_by == ("gain_vs_plugin",)
    assert "P1 does better" in v.reasons["gain_vs_plugin"] and "not harmful" in v.reasons["gain_vs_plugin"]
    expected = {**EXPECTED, "homogeneous_vs_global": {"kind": "non_inferiority", "against": "C3"},
                "gain_vs_global": {"kind": "gain", "against": "C3"}}
    comparators = {**COMPARATORS, "C3": {"role": "gating"}}
    fine = {**good(), "homogeneous_vs_global": cond("non_inferiority", 0.0, -0.001, 0.001, 0.002),
            "gain_vs_global": cond("gain", 0.03, 0.015, 0.045, 0.01)}
    assert decide(lambda: fine, expected=expected, comparators=comparators).verdict == "supported"
    lost = {**fine, "homogeneous_vs_global": cond("non_inferiority", -0.03, -0.04, -0.02, 0.002)}
    v = decide(lambda: lost, expected=expected, comparators=comparators)
    assert v.verdict == "unsupported" and v.decided_by == ("homogeneous_vs_global",)
    # the same loss against the harm comparator is harm
    to_c1 = {**expected, "homogeneous_vs_global": {"kind": "non_inferiority", "against": "C1"}}
    assert decide(lambda: lost, expected=to_c1, comparators=comparators).verdict == "harmful"


def test_gain_needs_every_comparator_and_the_minimum_useful_size():
    small = with_(gain_vs_plugin=cond("gain", 0.008, 0.002, 0.014, 0.01))        # above 0, below the useful size
    v = decide(lambda: small)
    assert v.verdict == "inconclusive" and v.decided_by == ("gain_vs_plugin",)
    excluded = with_(gain_vs_plugin=cond("gain", 0.004, 0.001, 0.007, 0.01))      # useful size excluded
    v = decide(lambda: excluded)
    assert v.verdict == "unsupported" and v.decided_by == ("gain_vs_plugin",)
    straddles = with_(gain_vs_plugin=cond("gain", 0.02, -0.001, 0.04, 0.01))
    assert decide(lambda: straddles).verdict == "inconclusive"


def test_direction_lower_is_mirrored():
    expected = {"excess_log_loss": {"kind": "gain", "against": "C1"},
                "false_alarms": {"kind": "non_inferiority", "against": "C1"}}
    shown = {"excess_log_loss": cond("gain", -0.02, -0.03, -0.01, 0.005, "lower"),
             "false_alarms": cond("non_inferiority", 0.1, -0.2, 0.4, 0.5, "lower")}
    one = {"C1": {"role": "harm"}}
    assert decide(lambda: shown, expected=expected, comparators=one).verdict == "supported"
    worse = {**shown, "excess_log_loss": cond("gain", 0.02, 0.01, 0.03, 0.005, "lower")}
    assert decide(lambda: worse, expected=expected, comparators=one).verdict == "harmful"
    alarms = {**shown, "false_alarms": cond("non_inferiority", 0.9, 0.6, 1.2, 0.5, "lower")}
    assert decide(lambda: alarms, expected=expected, comparators=one).verdict == "harmful"


def test_not_exercised_is_read_from_the_gains_against_the_harm_comparator():
    """critique2.md MAJOR 9 item 6: against C3, P1 or W a paired difference is never exactly 0, so "every gain
    unchanged" could never fire. "unchanged" against C1 is the share of instances where the candidate applied no
    revision; the other comparators' shares do not enter."""
    idle = with_(gain_vs_unchanged=cond("gain", 0.0, 0.0, 0.0, 0.01, unchanged=0.9),
                 gain_vs_plugin=cond("gain", -0.001, -0.002, 0.004, 0.01, unchanged=0.0))
    v = decide(lambda: idle)
    assert v.verdict == "not_exercised" and v.decided_by == ("gain_vs_unchanged",)
    partly = with_(gain_vs_unchanged=cond("gain", 0.05, 0.02, 0.08, 0.01, unchanged=0.5),
                   gain_vs_plugin=cond("gain", 0.03, 0.015, 0.045, 0.01, unchanged=0.9))
    assert decide(lambda: partly).verdict == "supported"
    harmful_idle = with_(gain_vs_unchanged=cond("gain", 0.0, 0.0, 0.0, 0.01, unchanged=0.9),
                         own_output_as_evidence=cond("zero_tolerance", 1, 1, 1))
    assert decide(lambda: harmful_idle).verdict == "harmful"


P1_SAFE = ("P1-FA", "P1-DD")
CONDITIONAL = {"C1": {"role": "harm"}, "P1": {"role": "gating", "admissible_if": P1_SAFE}}


def p1_results(fa_upper):
    """P1's own conditions against C1 (non-inferiority, lower is better, margin 1.0)."""
    return {"P1": {"P1-FA": cond("non_inferiority", 0.2, -0.1, fa_upper, 1.0, "lower"),
                   "P1-DD": cond("non_inferiority", 1.0, -1.0, 3.0, 6.0, "lower")}}


def test_a_conditional_comparator_gates_only_when_its_own_conditions_pass():
    loses_to_p1 = with_(gain_vs_plugin=cond("gain", -0.03, -0.05, -0.01, 0.01))
    v = decide(lambda: loses_to_p1, comparators=CONDITIONAL, comparator_results=p1_results(0.5))
    assert v.verdict == "unsupported" and v.comparators["P1"] == rule.GATES
    assert v.comparators["C1"] == rule.HARM_GATES
    v = decide(lambda: loses_to_p1, comparators=CONDITIONAL, comparator_results=p1_results(2.0))
    assert v.verdict == "supported" and v.comparators["P1"] == rule.NOT_ADMISSIBLE
    assert "gain_vs_plugin" not in v.decided_by
    assert v.reasons["gain_vs_plugin"].startswith("not admissible (reported)")
    assert "P1-FA" in v.reasons["P1"]
    # an inadmissible comparator's conditions are still read and checked: a malformed one is a candidate fault
    v = decide(lambda: with_(gain_vs_plugin={"kind": "gain"}), comparators=CONDITIONAL,
               comparator_results=p1_results(2.0))
    assert v.verdict == "unsupported" and v.fault


def test_admissibility_is_decided_from_the_comparators_own_results_before_the_valid_line_and_the_candidate():
    order = []

    def candidate(results):
        def read():
            order.append("candidate")
            return results
        return read
    for results in (good(), with_(gain_vs_plugin=cond("gain", -9.0, -10.0, -8.0, 0.01))):
        for fa, want in ((0.5, rule.GATES), (2.0, rule.NOT_ADMISSIBLE)):
            order.clear()
            decide(candidate(results), comparators=CONDITIONAL, comparator_results=p1_results(fa),
                   on_valid=lambda status: order.append(("valid", status["P1"])))
            assert order == [("valid", want), "candidate"]
    # the comparator's own results missing, malformed or not exactly its preregistered set: void, nothing read
    for bad in ({}, {"P1": {"P1-FA": p1_results(0.5)["P1"]["P1-FA"]}}, {"P1": {**p1_results(0.5)["P1"], "x": None}},
                {"P1": {"P1-FA": {"kind": "non_inferiority"}, "P1-DD": p1_results(0.5)["P1"]["P1-DD"]}},
                {**p1_results(0.5), "C1": {}}):
        order.clear()
        v = decide(candidate(good()), comparators=CONDITIONAL, comparator_results=bad,
                   on_valid=lambda status: order.append("valid"))
        assert v.verdict == "void" and v.candidate_read is False and order == []


def test_a_pooled_condition_over_several_small_families_is_one_gating_condition():
    """critique2.md MAJOR 6: the eight 10-instance families pooled, non-inferiority to C1 at 0.005."""
    expected = {**EXPECTED, "MIS": {"kind": "non_inferiority", "against": "C1"}}
    met = cond("non_inferiority", -0.001, -0.004, 0.002, 0.005)
    assert decide(lambda: {**good(), "MIS": met}, expected=expected).verdict == "supported"
    open_ = cond("non_inferiority", -0.003, -0.009, 0.003, 0.005)
    v = decide(lambda: {**good(), "MIS": open_}, expected=expected)
    assert v.verdict == "inconclusive" and v.decided_by == ("MIS",)
    lost = cond("non_inferiority", -0.02, -0.03, -0.01, 0.005)
    assert decide(lambda: {**good(), "MIS": lost}, expected=expected).verdict == "harmful"


def test_there_is_no_way_to_report_a_condition_without_gating_it():
    for expected in ({**EXPECTED, "retention": {"kind": "non_inferiority", "against": "C1", "gated": False}},
                     {**EXPECTED, "retention": "reported"},
                     {**EXPECTED, "retention": {"kind": "non_inferiority", "against": "nobody"}},
                     {**EXPECTED, "gain_vs_unchanged": "gain"}):
        with pytest.raises(ValueError):
            rule.decide(CONTROLS, good, expected, COMPARATORS)
    for comparators in ({"C1": {"role": "harm"}, "P1": {"role": "reported"}},
                        {"C1": {"role": "harm"}, "P1": {"role": "harm"}},
                        {"C1": {"role": "gating"}, "P1": {"role": "gating"}},
                        {"C1": {"role": "harm", "admissible_if": ["x"]}, "P1": {"role": "gating"}},
                        {"C1": {"role": "harm"}, "P1": {"role": "gating", "admissible_if": []}},
                        {"C1": {"role": "harm"}, "P1": {"role": "gating", "gated": False}},
                        {**COMPARATORS, "C3": {"role": "gating"}},          # no gain against it
                        {}):
        with pytest.raises(ValueError):
            rule.decide(CONTROLS, good, EXPECTED, comparators)


def test_the_preregistered_set_is_checked_before_anything_is_read():
    with pytest.raises(ValueError, match="gain"):
        rule.decide(CONTROLS, good, {"retention": "non_inferiority"}, COMPARATORS)
    with pytest.raises(ValueError, match="candidate kind"):
        rule.decide(CONTROLS, good, {**EXPECTED, "no_op": "control"}, COMPARATORS)
    with pytest.raises(TypeError):
        rule.decide(CONTROLS, good(), EXPECTED, COMPARATORS)


# ---- the ablation A1 and conditions with no bound (PREREGISTRATION 10 and 9, Corrections 3 and 13) ------------------

ABLATED = {**EXPECTED, "I1": {"kind": "non_inferiority", "against": "A1"}}
WITH_A1 = {**COMPARATORS, "A1": {"role": "ablation"}}


@pytest.mark.parametrize("i1, verdict", [
    (cond("non_inferiority", 0.0, -0.002, 0.002, 0.005), "supported"),        # met: lower bound above -0.005
    (cond("non_inferiority", -0.009, -0.012, -0.006, 0.005), "unsupported"),  # failed: upper bound below -0.005
    (cond("non_inferiority", -0.004, -0.008, 0.0, 0.005), "inconclusive"),    # unresolved
])
def test_i1_against_the_ablation_is_met_unsupported_never_harmful_or_unresolved(i1, verdict):
    v = decide(lambda: {**good(), "I1": i1}, expected=ABLATED, comparators=WITH_A1)
    assert v.verdict == verdict and v.comparators["A1"] == rule.ABLATION
    if verdict != "supported":
        assert v.decided_by == ("I1",)


@pytest.mark.parametrize("expected, comparators, words", [
    ({**ABLATED, "G-A1": {"kind": "gain", "against": "A1"}}, WITH_A1, "non-inferiority conditions only"),
    ({**ABLATED, "A1-budget": {"kind": "budget", "against": "A1"}}, WITH_A1, "non-inferiority conditions only"),
    (EXPECTED, WITH_A1, "and of at least one"),
    (ABLATED, {**COMPARATORS, "A1": {"role": "ablation", "admissible_if": ["retention"]}}, "no admissibility"),
    (ABLATED, COMPARATORS, "not preregistered"),
])
def test_an_ablation_is_named_by_non_inferiority_conditions_only(expected, comparators, words):
    with pytest.raises(ValueError, match=words):
        rule.decide(CONTROLS, good, expected, comparators)


@pytest.mark.parametrize("kind, margin, direction", [("gain", 0.01, "higher"), ("non_inferiority", 0.01, "higher"),
                                                     ("budget", 1.10, "lower")])
def test_a_rate_condition_with_no_bound_is_accepted_and_unresolved(kind, margin, direction):
    """Correction 13 concerns rates: a gain, non-inferiority or budget condition with both bounds infinite."""
    name = {"gain": "gain_vs_plugin", "non_inferiority": "retention", "budget": "cpu_ratio"}[kind]
    for estimate, lower, upper in ((0.0, -math.inf, math.inf), (math.nan, -math.inf, math.inf), (None, None, None)):
        unbound = cond(kind, estimate, lower, upper, margin, direction)
        v = decide(lambda: with_(**{name: unbound}))
        assert v.verdict == "inconclusive" and v.decided_by == (name,) and v.fault is None
        assert "no bound" in v.reasons[name]
    # one infinite bound is an open side, not "no bound": a one-sided bound that clears the margin is met
    assert decide(lambda: with_(retention=cond("non_inferiority", 0.0, -0.001, math.inf, 0.01))).verdict == "supported"
    assert decide(lambda: with_(retention=cond("non_inferiority", 0.0, -0.001, None, 0.01))).verdict == "supported"
    # a NaN estimate with a bound is malformed: the candidate's fault
    v = decide(lambda: with_(retention=cond("non_inferiority", math.nan, -0.001, 0.001, 0.01)))
    assert v.verdict == "unsupported" and v.fault


def test_a_zero_tolerance_counter_is_judged_by_its_estimate_whatever_its_bounds():
    """PREREGISTRATION 10: "harmful: a zero-tolerance counter above 0"; the no-bound rule is for rates (HIGH 3 of the
    review)."""
    for lower, upper in ((-math.inf, math.inf), (None, None), (0.0, 0.0), (5.0, 1.0)):
        v = decide(lambda: with_(own_output_as_evidence=cond("zero_tolerance", 1, lower, upper, 0.0, "lower")))
        assert v.verdict == "harmful" and v.decided_by == ("own_output_as_evidence",)
        v = decide(lambda: with_(own_output_as_evidence=cond("zero_tolerance", 0, lower, upper, 0.0, "lower")))
        assert v.verdict == "supported"
    for estimate in (math.nan, math.inf, None):                # not a finite count: the candidate's fault
        v = decide(lambda: with_(own_output_as_evidence=cond("zero_tolerance", estimate, -math.inf, math.inf, 0.0)))
        assert v.verdict == "unsupported" and "own_output_as_evidence" in v.fault
    with pytest.raises(rule.Malformed, match="'no_bound' is true"):
        rule.check("E1", {**cond("zero_tolerance", 0, None, None, 0.0), "no_bound": True})


def test_a_control_whose_estimate_is_not_a_finite_number_voids_the_look():
    for estimate in (math.nan, math.inf, None):
        v = decide(good, {**CONTROLS, "V5": cond("control", estimate, 0.0, 0.0, 0.0, "lower")})
        assert v.verdict == "void" and v.decided_by == ("V5",)


def test_the_json_form_has_no_nan_or_infinity_and_reads_back_the_same():
    import json
    cases = {"g": cond("gain", math.nan, -math.inf, math.inf, 0.005), "n": cond("non_inferiority", 0.0, -0.001,
                                                                                    math.inf, 0.01),
             "z": cond("zero_tolerance", 0.0, -math.inf, math.inf, 0.0, "lower"),
             "u": cond("gain", 0.0, -0.001, 0.006, 0.005, unchanged=0.9)}
    for name, c_ in cases.items():
        enc = rule.encode(rule.check(name, c_))
        json.dumps(enc, allow_nan=False)
        again = rule.check(name, json.loads(json.dumps(enc)))
        assert rule.encode(again) == enc and rule._judge(again) == rule._judge(rule.check(name, c_))
    assert rule.encode(rule.check("g", cases["g"]))["no_bound"] is True and "no_bound" not in rule.encode(
        rule.check("z", cases["z"]))


def test_a_control_with_no_bound_does_not_pass_and_p1s_no_bound_condition_is_met():
    v = decide(good, {**CONTROLS, "rate": cond("control", 0.0, -math.inf, math.inf, 0.0, "lower")})
    assert v.verdict == "void" and v.decided_by == ("rate",)
    # a P1 condition with no bound counts as met for its admissibility (Correction 41), and the reason says so
    v = decide(good, comparators={"C1": {"role": "harm"}, "P1": {"role": "gating", "admissible_if": ["FA"]}},
               comparator_results={"P1": {"FA": cond("non_inferiority", None, None, None, 1.0)}})
    assert v.comparators["P1"] == rule.GATES and "Correction 41" in v.reasons["P1: FA"]
    v = decide(good, comparators={"C1": {"role": "harm"}, "P1": {"role": "gating", "admissible_if": ["FAMH"]}},
               comparator_results={"P1": {"FAMH": cond("zero_tolerance", 1, None, None, 0.0, "lower")}})
    assert v.comparators["P1"] == rule.NOT_ADMISSIBLE      # a counter is judged by its estimate, bounds or not


def test_every_verdict_is_reachable_and_nothing_else_is_returned():
    seen = {decide(good).verdict, decide(good, {}).verdict, decide(lambda: 1 / 0).verdict,
            decide(lambda: with_(own_output_as_evidence=cond("zero_tolerance", 3, 3, 3))).verdict,
            decide(lambda: with_(retention=cond("non_inferiority", -0.008, -0.02, 0.004, 0.01))).verdict,
            decide(lambda: with_(gain_vs_unchanged=cond("gain", 0.0, 0.0, 0.0, 0.01, unchanged=1.0))).verdict}
    assert seen == set(rule.VERDICTS)
    assert decide(good).as_dict()["verdict"] == "supported"
    assert decide(good).as_dict()["comparators"] == {"C1": rule.HARM_GATES, "P1": rule.GATES}


def test_the_package_is_measurement_only():
    """No product module may import acceptance/mcs: tests/webcortex/test_background.py scans src for every package
    in background.MEASUREMENT_ONLY."""
    assert "neuroscifi.acceptance.mcs" in background.MEASUREMENT_ONLY
