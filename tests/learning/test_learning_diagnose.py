"""learning/diagnose.py (RECURSIVE R3-A1): each cause reached on a planted case built from trace rows in a scratch
individual, with every other cause's test not holding; the gap rule's edges (k - 1 does not open, k opens, three in a
row on one scope opens, an unrefuted outcome turned wrong counts once, a forgotten trace does not count); one gap per
(capability, stratum, cause), a repeat adding references; "no change" for a tool failure, an unreliable evaluation or
an undetermined cause; nothing written unless learning is at `propose`."""
import dataclasses
import json
import sqlite3

import pytest

from learning_gapkit import CAMERA, OTHER, PARTNER, T0, Kit
from neuroscifi.instance import beliefs, governance
from neuroscifi.learning import config, diagnose, estimate, record

SCOPE = "camera:" + CAMERA


def failing(kit, stratum="d.camera"):
    return [o for o in estimate.outcomes(kit.db, stratum) if o.outcome == "wrong"]


def only(cause):
    return {c: c == cause for c in diagnose.CAUSES}


def planted(tmp_path, *, name="individual.sqlite", readings=9, change_since=2, wrong=3, **x):
    """Readings of cam-a, `wrong` acts on it settled wrong by the owner, and the owner's confirmation of a change of
    cam-a since evidence #`change_since`, made after the acts. `x`: the acts' features."""
    kit = Kit(tmp_path, name=name)
    kit.readings(readings)
    for i in range(wrong):
        kit.wrong(T0 + 100 + i, **x)
    kit.change(SCOPE, change_since, T0 + 500)
    return kit


def test_with_nothing_pointing_anywhere_the_cause_is_undetermined(tmp_path):
    kit = planted(tmp_path)
    found = diagnose.diagnose(kit.db, failing(kit))
    assert found["cause"] == "undetermined" and found["tests"] == only(None)
    assert found["reason"] and found["reopens_when"]
    assert found["figures"]["failing"] == 3


def test_tool_failure_a_requested_reference_never_arrived(tmp_path):
    kit = Kit(tmp_path)
    kit.readings(5)
    kit.request(T0 + 50, outcome="unanswered", settled_at=T0 + 90)
    kit.readings(4)
    for i in range(3):
        kit.wrong(T0 + 100 + i)
    kit.change(SCOPE, 2, T0 + 500)
    found = diagnose.diagnose(kit.db, failing(kit))
    assert found["cause"] == "tool_failure" and found["tests"] == only("tool_failure")
    assert found["figures"]["tool_failure"] == 3
    # the neighbour: a reference that arrived after the request and before the acts is no tool failure
    other = Kit(tmp_path, name="served.sqlite")
    other.readings(5)
    other.request(T0 + 50)
    other.read("reference", "ref-1", 1)
    other.readings(3)
    for i in range(3):
        other.wrong(T0 + 100 + i)
    assert diagnose.diagnose(other.db, failing(other))["tests"] == only(None)


def test_a_request_whose_reading_came_after_the_acts_is_no_tool_failure(tmp_path):
    """No reading by the acts' horizon, but one arrived later and settled the request: the tool worked."""
    kit = Kit(tmp_path)
    kit.readings(5)
    request = kit.request(T0 + 50)
    kit.readings(4)
    for i in range(3):
        kit.wrong(T0 + 100 + i)
    kit.read("reference", "ref-1", 1)
    record.settle_trace(kit.db, request, outcome="informative", source="reference", settled_at=T0 + 200,
                        elapsed=150.0, references_requested=1, questions_asked=0)
    found = diagnose.diagnose(kit.db, failing(kit))
    assert found["tests"] == only(None) and found["figures"]["tool_failure"] == 0
    # nor is a request still open: only a request settled `unanswered` failed
    still = Kit(tmp_path, name="open.sqlite")
    still.readings(5)
    still.request(T0 + 50)
    still.readings(4)
    for i in range(3):
        still.wrong(T0 + 100 + i)
    assert diagnose.diagnose(still.db, failing(still))["tests"] == only(None)


def test_unreliable_evaluation_the_owner_rejected_a_change_they_later_confirmed(tmp_path):
    """As the product records answers (executive.resolve): the rejection holds the horizon the owner had seen (#9),
    at or after the start (#2) of the change they confirmed later."""
    kit = Kit(tmp_path)
    kit.readings(9)
    for i in range(3):
        kit.wrong(T0 + 100 + i)
    rejected = kit.answer(SCOPE, T0 + 300, confirm=False)
    assert (rejected["since_seq"], rejected["confirmed"]) == (9, False)
    kit.answer(SCOPE, T0 + 500, confirm=True, since=2)
    found = diagnose.diagnose(kit.db, failing(kit))
    assert found["cause"] == "unreliable_evaluation" and found["tests"] == only("unreliable_evaluation")
    assert ("changepoint", rejected["id"]) in found["refs"]


def test_a_rejection_before_the_change_began_or_after_its_confirmation_is_no_contradiction(tmp_path):
    early = Kit(tmp_path)
    early.readings(4)
    early.answer(SCOPE, T0 + 50, confirm=False)            # seen through #4; the change began at #6
    early.readings(5)
    for i in range(3):
        early.wrong(T0 + 100 + i)
    early.answer(SCOPE, T0 + 500, confirm=True, since=6)
    assert diagnose.diagnose(early.db, failing(early))["tests"] == only(None)
    late = Kit(tmp_path, name="late.sqlite")
    late.readings(9)
    for i in range(3):
        late.wrong(T0 + 100 + i)
    late.answer(SCOPE, T0 + 500, confirm=True, since=2)
    late.answer(SCOPE, T0 + 600, confirm=False)            # after the confirmation: a later stretch, not this one
    assert diagnose.diagnose(late.db, failing(late))["tests"] == only(None)


def test_unreliable_evaluation_a_reference_outcome_the_owner_contradicts(tmp_path):
    kit = Kit(tmp_path)
    kit.readings(9)
    for i in range(3):
        kit.wrong(T0 + 100 + i, source="reference")
    kit.answer(SCOPE, T0 + 400, confirm=False)              # seen through #9, the acts' horizon: no change
    assert diagnose.diagnose(kit.db, failing(kit))["cause"] == "unreliable_evaluation"


def test_environment_change_right_to_be_wrong_and_the_errors_stopped(tmp_path):
    kit = planted(tmp_path, change_since=8)               # two readings of cam-a from the change to the acts
    kit.readings(3)
    later = kit.unrefuted(T0 + 600)                       # after the confirmation, acts on cam-a are not refuted
    found = diagnose.diagnose(kit.db, failing(kit))
    assert found["cause"] == "environment_change" and found["tests"] == only("environment_change")
    # the neighbour: the same, but an act after the confirmation was wrong again: the errors did not stop
    other = planted(tmp_path, name="other.sqlite", change_since=8)
    other.readings(3)
    other.wrong(T0 + 600)
    assert not diagnose.diagnose(other.db, failing(other)[:3])["tests"]["environment_change"]
    assert later


def test_retrieval_failure_an_earlier_setup_matched_and_was_not_used(tmp_path):
    kit = Kit(tmp_path)
    kit.epoch("kitchen", T0 + 1)
    pattern = (("camera", CAMERA, 1), ("camera", OTHER, 0), ("camera", "cam-c", 1), ("word", PARTNER, 0))
    for _ in range(4):
        for channel, root, value in pattern:
            kit.read(channel, root, value, epoch="kitchen")
    for _ in range(3):
        for channel, root, value in pattern:
            kit.read(channel, root, value)
    for i in range(3):
        kit.wrong(T0 + 100 + i)
    kit.change(SCOPE, 18, T0 + 500)
    found = diagnose.diagnose(kit.db, failing(kit))
    assert found["cause"] == "retrieval_failure" and found["tests"] == only("retrieval_failure")
    # the neighbour: the same acts continued that setup: not a retrieval failure (and here a mistaken belief)
    linked = Kit(tmp_path, name="linked.sqlite")
    linked.epoch("kitchen", T0 + 1)
    for _ in range(4):
        for channel, root, value in pattern:
            linked.read(channel, root, value, epoch="kitchen")
    for _ in range(3):
        for channel, root, value in pattern:
            linked.read(channel, root, value)
    for i in range(3):
        linked.wrong(T0 + 100 + i, continues_setup=1.0)
    assert diagnose.diagnose(linked.db, failing(linked))["tests"] == only("mistaken_belief")


def test_mistaken_belief_errors_concentrate_where_an_earlier_setup_supplied_the_mapping(tmp_path):
    kit = planted(tmp_path, continues_setup=1.0)
    kit.unrefuted(T0 + 200)
    kit.unrefuted(T0 + 201)
    found = diagnose.diagnose(kit.db, failing(kit))
    assert found["cause"] == "mistaken_belief" and found["tests"] == only("mistaken_belief")
    assert found["figures"]["linked_unrefuted_share"] == 0.0
    # the neighbour: linked as often among the outcomes that were not refuted: no concentration
    other = planted(tmp_path, name="other.sqlite", continues_setup=1.0)
    other.unrefuted(T0 + 200, continues_setup=1.0)
    assert diagnose.diagnose(other.db, failing(other))["tests"] == only(None)


def test_missing_information_no_reference_root_no_hypothesis_no_question(tmp_path):
    kit = planted(tmp_path, reference_root=0.0)
    found = diagnose.diagnose(kit.db, failing(kit))
    assert found["cause"] == "missing_information" and found["tests"] == only("missing_information")


def test_missing_information_no_reading_of_the_scope_since_the_change(tmp_path):
    kit = Kit(tmp_path)
    kit.readings(5)
    since = kit.read("word", PARTNER, 1)
    kit.readings(2, "word", PARTNER)
    for i in range(3):
        kit.wrong(T0 + 100 + i)                           # reference root and all: still nothing seen since
    kit.change(SCOPE, since, T0 + 500)
    found = diagnose.diagnose(kit.db, failing(kit))
    assert found["cause"] == "missing_information" and found["tests"] == only("missing_information")


def test_poor_decision_the_information_was_there_and_deferring_scores_better(tmp_path):
    """Held at 0.9 where half the stratum's settled outcomes were confidently wrong: q = min(0.9, 0.5) = 0.5, act's
    expected utility 0.5 x 1 + 0.5 x (-4) = -1.5, below a defer's 0 (V1)."""
    kit = planted(tmp_path, confident_errors=0.5)
    found = diagnose.diagnose(kit.db, failing(kit))
    assert found["cause"] == "poor_decision" and found["tests"] == only("poor_decision")
    # the neighbour: the same, but no other action was allowed: nothing scores better
    other = planted(tmp_path, name="other.sqlite", confident_errors=0.5, allowed={"act": 1.0})
    assert diagnose.diagnose(other.db, failing(other))["tests"] == only(None)


def test_poor_decision_follows_the_costs_in_force(tmp_path):
    """Held at 0.75, the stratum's confident-error share 0.7: q = 0.3, act's expected utility 0.3 x 1 + 0.7 x (-1)
    = -0.4 under every vector; a reference costs -1 (V1: not better) or -0.25 (V2: better)."""
    v1 = planted(tmp_path, confident_errors=0.7, probability=0.75, allowed={"act": 1.0, "test_reference": 0.0})
    assert not diagnose.diagnose(v1.db, failing(v1))["tests"]["poor_decision"]
    v2 = Kit(tmp_path, name="v2.sqlite", cost_vector="V2")
    v2.readings(9)
    for i in range(3):
        v2.wrong(T0 + 100 + i, confident_errors=0.7, probability=0.75, allowed={"act": 1.0, "test_reference": 0.0})
    assert diagnose.diagnose(v2.db, failing(v2))["cause"] == "poor_decision"


def test_poor_decision_assumes_no_change_probability_from_the_gain_alone(tmp_path):
    """A strong change hypothesis (gain share 2) but no record of confident errors: the trace's own probability
    stands, act's expected utility 0.9 - 0.1 x 4 = 0.5 is above a defer's 0, and the cause is undetermined."""
    kit = planted(tmp_path, gain_share=2.0)
    assert diagnose.diagnose(kit.db, failing(kit))["cause"] == "undetermined"


def test_a_trace_that_cannot_support_the_comparison_leaves_the_cause_undetermined(tmp_path):
    """A trace written with fewer features than this rule's (no confident_errors): no comparison is made."""
    kit = Kit(tmp_path)
    kit.readings(9)
    for i in range(3):
        kit.wrong(T0 + 100 + i, vector=[0.8, 1.0, 0.0, 0.0, 0.0, 1.0, 1.0])
    found = diagnose.diagnose(kit.db, failing(kit))
    assert found["cause"] == "undetermined" and found["figures"]["poor_decision"] == 0


def test_the_cause_is_the_first_in_the_fixed_order_and_diagnosis_is_deterministic(tmp_path):
    kit = planted(tmp_path, confident_errors=0.5, continues_setup=1.0)   # mistaken belief and poor decision hold
    found = diagnose.diagnose(kit.db, failing(kit))
    assert found["tests"]["mistaken_belief"] and found["tests"]["poor_decision"]
    assert found["cause"] == "mistaken_belief"
    before = kit.rows()
    assert diagnose.diagnose(kit.db, failing(kit)) == found
    assert kit.rows() == before
    with pytest.raises(ValueError):
        diagnose.diagnose(kit.db, [])


# ---- the gap rule -----------------------------------------------------------------------------------------------------

def scopes(kit, count):
    names = [CAMERA, OTHER, "cam-c", "cam-d"][:count]
    for name in names:
        kit.readings(3, root=name)
    return ["camera:" + n for n in names]


def test_k_minus_one_wrong_outcomes_open_no_gap_and_k_open_one(tmp_path):
    kit = Kit(tmp_path)
    names = scopes(kit, 3)
    kit.wrong(T0 + 100, scope=names[0], confident_errors=0.5)
    kit.wrong(T0 + 101, scope=names[1], confident_errors=0.5)
    assert diagnose.open_or_update(kit.db, T0 + 1000) == [] and kit.gaps() == []
    third = kit.wrong(T0 + 102, scope=names[2], confident_errors=0.5)
    done = diagnose.open_or_update(kit.db, T0 + 1000)
    assert [(d["stratum"], d["cause"], d["opened"], d["status"]) for d in done] == \
        [("d.camera", "poor_decision", True, "open")]
    (gid, stratum, cause, status, scope_digest, boundary_wrong, next_word, next_values), = kit.gaps()
    assert (stratum, cause, status, scope_digest, boundary_wrong, next_word) == \
        ("d.camera", "poor_decision", "open", None, 3, "search")
    assert record.gap_figures(next_values) == done[0]["figures"]       # the figures of every cause are kept
    assert done[0]["figures"]["poor_decision"] == 3 and done[0]["figures"]["reopen"] == 0
    assert ("trace", third) in kit.refs(gid) and len([r for r in kit.refs(gid) if r[0] == "decision"]) == 3


def test_three_wrong_in_a_row_on_one_scope_open_a_gap_on_that_scope(tmp_path):
    kit = Kit(tmp_path)
    kit.readings(3)
    kit.readings(3, root=OTHER)
    for i in range(60):                                   # the stratum's share stays low: 3 of 63
        kit.unrefuted(T0 + 50 + i / 10, scope="camera:" + OTHER)
    for i in range(3):
        kit.wrong(T0 + 100 + i, confident_errors=0.5)
    assert estimate.triggered(kit.db, 3, 0.10)[0][1]["scope_digest"] == kit.digest("desk", SCOPE)
    done = diagnose.open_or_update(kit.db, T0 + 1000)
    assert len(done) == 1 and done[0]["opened"]
    assert kit.gaps()[0][4] == kit.digest("desk", SCOPE)


def test_three_wrong_not_in_a_row_open_nothing(tmp_path):
    kit = Kit(tmp_path)
    kit.readings(3)
    kit.readings(3, root=OTHER)
    for i in range(60):
        kit.unrefuted(T0 + 50 + i / 10, scope="camera:" + OTHER)
    for i, outcome in enumerate(("wrong", "unrefuted", "wrong", "unrefuted", "wrong")):
        (kit.wrong if outcome == "wrong" else kit.unrefuted)(T0 + 100 + i)
    assert diagnose.open_or_update(kit.db, T0 + 1000) == [] and kit.gaps() == []


def test_an_unrefuted_outcome_turned_wrong_counts_once(tmp_path):
    kit = Kit(tmp_path)
    names = scopes(kit, 3)
    kit.wrong(T0 + 100, scope=names[0])
    kit.wrong(T0 + 101, scope=names[1])
    turned = kit.unrefuted(T0 + 102, scope=names[2])
    assert diagnose.open_or_update(kit.db, T0 + 200) == []
    kit.settle(turned, "wrong", T0 + 300, scope=names[2])
    done = diagnose.open_or_update(kit.db, T0 + 1000)
    assert done[0]["figures"]["failing"] == 3 and kit.gaps()[0][5] == 3


def test_outcomes_of_a_forgotten_trace_do_not_count(tmp_path):
    kit = Kit(tmp_path)
    names = scopes(kit, 3)
    for i, name in enumerate(names):
        kit.wrong(T0 + 100 + i, scope=name)
    governance.forget_camera(kit.db, "cam-c", T0 + 150)
    assert diagnose.open_or_update(kit.db, T0 + 1000) == [] and kit.gaps() == []


def test_the_rule_is_idempotent_and_a_repeat_adds_references_to_the_same_gap(tmp_path):
    kit = Kit(tmp_path)
    names = scopes(kit, 4)
    for i in range(3):
        kit.wrong(T0 + 100 + i, scope=names[i], confident_errors=0.5)
    first = diagnose.open_or_update(kit.db, T0 + 1000)
    rows = kit.rows()
    assert diagnose.open_or_update(kit.db, T0 + 1001) == [] and kit.rows() == rows
    (gid, *_), = kit.gaps()
    before = kit.refs(gid)
    fourth = kit.wrong(T0 + 2000, scope=names[3], confident_errors=0.5)
    again = diagnose.open_or_update(kit.db, T0 + 3000)
    assert [(d["gap"], d["opened"], d["refs_added"]) for d in again] == [(gid, False, 2)]
    assert kit.refs(gid) - before == {("trace", fourth), ("decision", str(kit.db.execute(
        "SELECT decision_id FROM learning_traces WHERE id=?", (fourth,)).fetchone()[0]))}
    assert len(kit.gaps()) == 1 and first[0]["gap"] == gid


def test_a_closed_gap_reopens_only_on_outcomes_settled_after_it_was_closed(tmp_path):
    kit = Kit(tmp_path)
    names = scopes(kit, 4)
    for i in range(3):
        kit.wrong(T0 + 100 + i, scope=names[i], confident_errors=0.5)
    (done,) = diagnose.open_or_update(kit.db, T0 + 1000)
    record.move_gap(kit.db, done["gap"], "open", "closed", T0 + 1100)
    kit.wrong(T0 + 2000, scope=names[3], confident_errors=0.5)     # one new wrong on top of three old ones
    assert diagnose.open_or_update(kit.db, T0 + 3000) == [] and kit.gaps()[0][3] == "closed"
    for i in range(2):                                              # three settled after the closing: the rule holds
        kit.wrong(T0 + 4000 + i, scope=names[i], confident_errors=0.5)
    (again,) = diagnose.open_or_update(kit.db, T0 + 5000)
    assert (again["gap"], again["status"], again["reopened"]) == (done["gap"], "open", True)
    (_, _, _, status, _, _, next_word, next_values), = kit.gaps()
    assert (status, next_word, record.gap_figures(next_values)["failing"]) == ("open", "search", 6)


def test_a_no_change_gap_is_refreshed_on_a_repeat_and_reopens_to_no_change(tmp_path):
    kit = Kit(tmp_path)
    kit.readings(9)
    for i in range(3):
        kit.wrong(T0 + 100 + i)
    (done,) = diagnose.open_or_update(kit.db, T0 + 1000)
    assert (done["cause"], done["status"]) == ("undetermined", "no_change")
    kit.wrong(T0 + 1500)                                            # a repeat while it waits: fresh figures
    (more,) = diagnose.open_or_update(kit.db, T0 + 1600)
    assert (more["gap"], more["status"], more["refs_added"]) == (done["gap"], "no_change", 2)
    assert record.gap_figures(kit.gaps()[0][7])["failing"] == 4
    record.move_gap(kit.db, done["gap"], "no_change", "closed", T0 + 1700)
    kit.wrong(T0 + 2000)
    assert diagnose.open_or_update(kit.db, T0 + 2100) == [] and kit.gaps()[0][3] == "closed"
    kit.wrong(T0 + 2200)
    kit.wrong(T0 + 2300)
    (again,) = diagnose.open_or_update(kit.db, T0 + 3000)
    assert (again["gap"], again["status"], again["reopened"]) == (done["gap"], "no_change", True)
    (_, _, _, status, _, _, next_word, next_values), = kit.gaps()
    figures = record.gap_figures(next_values)
    assert (status, next_word, figures["failing"], figures["reopen"]) == \
        ("no_change", "wait_for_outcomes", 7, diagnose.REOPEN["undetermined"])


def test_a_gap_reduced_by_prune_lets_no_second_gap_open_on_the_same_outcomes(tmp_path):
    kit = Kit(tmp_path)
    names = scopes(kit, 4)
    for i in range(3):
        kit.wrong(T0 + 100 + i, scope=names[i], confident_errors=0.5)
    (done,) = diagnose.open_or_update(kit.db, T0 + 1000)
    record.move_gap(kit.db, done["gap"], "open", "closed", T0 + 1100)
    record.prune(kit.db, T0 + 1200, caps=dict(config.load(kit.db).config.caps) | {"gaps": 0})
    assert kit.db.execute("SELECT reduced FROM learning_gaps").fetchone()[0] == 1 and kit.refs(done["gap"]) == set()
    assert diagnose.open_or_update(kit.db, T0 + 1300) == [] and len(kit.gaps()) == 1
    assert diagnose.open_or_update(kit.db, T0 + 1400) == [] and len(kit.gaps()) == 1
    for i in range(3):                                              # new outcomes after it: a gap opens beside it
        kit.wrong(T0 + 2000 + i, scope=names[i + 1], confident_errors=0.5)
    (beside,) = diagnose.open_or_update(kit.db, T0 + 3000)
    assert beside["opened"] and beside["gap"] != done["gap"] and len(kit.gaps()) == 2


def test_another_cause_in_the_same_stratum_opens_a_gap_of_its_own(tmp_path):
    kit = Kit(tmp_path)
    names = scopes(kit, 4)
    for i in range(3):
        kit.wrong(T0 + 100 + i, scope=names[i], confident_errors=0.5)
    (poor,) = diagnose.open_or_update(kit.db, T0 + 1000)
    for i in range(4):          # four more, every one of them linked: the seven now concentrate on a linked setup
        kit.wrong(T0 + 2000 + i, scope=names[3], confident_errors=0.5, continues_setup=1.0)
    found = diagnose.open_or_update(kit.db, T0 + 3000)
    assert {(d["cause"], d["opened"]) for d in found} == {("mistaken_belief", True)}
    assert {(g[2], g[3]) for g in kit.gaps()} == {("poor_decision", "open"), ("mistaken_belief", "open")}
    assert poor["cause"] == "poor_decision"


@pytest.mark.parametrize("plant, cause", [("tool", "tool_failure"), ("contradict", "unreliable_evaluation"),
                                          ("none", "undetermined")])
def test_a_cause_that_proposes_no_change_sets_the_gap_s_next_step_with_its_figures(tmp_path, plant, cause):
    kit = Kit(tmp_path)
    kit.readings(5)
    if plant == "tool":
        kit.request(T0 + 50, outcome="unanswered", settled_at=T0 + 90)
    kit.readings(4)
    for i in range(3):
        kit.wrong(T0 + 100 + i)
    if plant == "contradict":
        kit.answer(SCOPE, T0 + 400, confirm=False)           # seen through #9: no change
        kit.answer(SCOPE, T0 + 500, confirm=True, since=2)   # later: a change since #2
    else:
        kit.change(SCOPE, 2, T0 + 500)
    (done,) = diagnose.open_or_update(kit.db, T0 + 1000)
    assert (done["cause"], done["status"]) == (cause, "no_change")
    (gid, _, stored, status, _, _, next_word, next_values), = kit.gaps()
    assert (stored, status, next_word) == (cause, "no_change", "wait_for_outcomes")
    values = json.loads(next_values)
    assert values == [float(done["figures"][name]) for name in diagnose.FIGURES]
    assert values[0] == 3 and values[diagnose.FIGURES.index("reopen")] == diagnose.REOPEN[cause]
    refs = kit.refs(gid)
    assert ("changepoint", "1") in refs
    if plant == "tool":
        request = kit.db.execute("SELECT id FROM learning_traces WHERE action='test_reference'").fetchone()[0]
        assert ("trace", request) in refs


@pytest.mark.parametrize("mode", ["off", "observe"])
def test_nothing_is_written_unless_learning_proposes(tmp_path, mode):
    kit = Kit(tmp_path, mode=mode)
    names = scopes(kit, 3)
    for i in range(3):
        kit.wrong(T0 + 100 + i, scope=names[i])
    before = kit.rows()
    assert diagnose.open_or_update(kit.db, T0 + 1000) == []
    assert kit.rows() == before and kit.gaps() == []


def test_k_and_the_tolerance_are_learning_settings(tmp_path):
    """Set as the owner or a harness sets any learning setting (config.save), read at each call."""
    kit = Kit(tmp_path)
    names = scopes(kit, 2)
    kit.wrong(T0 + 100, scope=names[0])
    kit.wrong(T0 + 101, scope=names[1])
    assert diagnose.open_or_update(kit.db, T0 + 1000) == []
    config.save(kit.db, dataclasses.replace(config.load(kit.db).config, gap_k=2), T0 + 1001, by="owner:cli")
    assert estimate.gap_rule(kit.db) == (2, 0.10)
    assert len(diagnose.open_or_update(kit.db, T0 + 1002)) == 1

    other = Kit(tmp_path, name="settings.sqlite")
    names = scopes(other, 3)
    for i in range(3):
        other.wrong(T0 + 100 + i, scope=names[i])
    config.save(other.db, dataclasses.replace(config.load(other.db).config, gap_k=4), T0 + 500, by="owner:cli")
    assert diagnose.open_or_update(other.db, T0 + 1000) == []      # 3 wrong, k = 4
    config.save(other.db, dataclasses.replace(config.load(other.db).config, gap_k=3, gap_tolerance=0.9), T0 + 1100,
                by="owner:cli")
    assert diagnose.open_or_update(other.db, T0 + 1200) == []      # 3 of 3, but the interval's lower end is below .9
    with pytest.raises(config.ValidationError, match="bad_gap_k"):
        dataclasses.replace(config.load(other.db).config, gap_k=0)  # k < 1 never reaches the rule


def _tables(db):
    return {t: db.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall()
            for t in ("evidence", "evidence_consolidated", "changepoints", "deletion_log") if beliefs._has_table(db, t)}


def test_what_was_known_at_an_act_is_read_and_everything_is_put_back_even_when_the_read_fails(tmp_path, monkeypatch):
    kit = Kit(tmp_path)
    kit.readings(6)
    kit.epoch("hall", at=T0 + 10)
    kit.readings(4, root=OTHER, epoch="hall")
    kit.change(SCOPE, 2, T0 + 50)
    kit.readings(3)
    kit.change(SCOPE, 8, T0 + 500)
    kit.readings(1, root="cam-z")
    governance.forget_camera(kit.db, "cam-z", T0 + 600)
    before = _tables(kit.db)
    assert before["changepoints"] and before["deletion_log"] and "evidence_consolidated" in before

    def seen(conn):
        return (conn.execute("SELECT max(seq) FROM evidence").fetchone()[0],
                conn.execute("SELECT count(*) FROM changepoints").fetchone()[0])
    assert diagnose.known_at(kit.db, 6, T0 + 100, seen) == (6, 1)   # the other epoch's later readings too
    assert _tables(kit.db) == before

    def fails(conn):
        conn.execute("DELETE FROM evidence")
        raise sqlite3.OperationalError("midway")
    with pytest.raises(sqlite3.OperationalError):
        diagnose.known_at(kit.db, 6, T0 + 100, fails)
    assert _tables(kit.db) == before
    for i in range(3):
        kit.wrong(T0 + 700 + i)
    monkeypatch.setattr(beliefs, "match_epochs", lambda conn, epoch: fails(conn))
    with pytest.raises(sqlite3.OperationalError):
        diagnose.diagnose(kit.db, failing(kit))
    assert _tables(kit.db) == before and not kit.db.in_transaction
