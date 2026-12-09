"""learning/diagnose.py (RECURSIVE R3-A1): each cause reached on a planted case built from trace rows in a scratch
individual, with every other cause's test not holding; the gap rule's edges (k - 1 does not open, k opens, three in a
row on one scope opens, an unrefuted outcome turned wrong counts once, a forgotten trace does not count); one gap per
(capability, stratum, cause), a repeat adding references; "no change" for a tool failure, an unreliable evaluation or
an undetermined cause; nothing written unless learning is at `propose`."""
import json
import types

import pytest

from learning_gapkit import CAMERA, OTHER, PARTNER, T0, Kit
from neuroscifi.instance import governance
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


def test_unreliable_evaluation_the_owner_s_answers_about_one_change_disagree(tmp_path):
    kit = planted(tmp_path)
    kit.change(SCOPE, 2, T0 + 400, confirmed=False)
    found = diagnose.diagnose(kit.db, failing(kit))
    assert found["cause"] == "unreliable_evaluation" and found["tests"] == only("unreliable_evaluation")
    # the neighbour: a rejection of another start is no contradiction
    other = planted(tmp_path, name="other.sqlite")
    other.change(SCOPE, 5, T0 + 400, confirmed=False)
    assert diagnose.diagnose(other.db, failing(other))["tests"] == only(None)


def test_unreliable_evaluation_a_reference_outcome_the_owner_contradicts(tmp_path):
    kit = Kit(tmp_path)
    kit.readings(9)
    for i in range(3):
        kit.wrong(T0 + 100 + i, source="reference")
    kit.change(SCOPE, 4, T0 + 400, confirmed=False)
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
    kit = planted(tmp_path, gain_share=0.8)               # a change hypothesis below the threshold, P(change) .91
    found = diagnose.diagnose(kit.db, failing(kit))
    assert found["cause"] == "poor_decision" and found["tests"] == only("poor_decision")
    # the neighbour: the same hypothesis, but no other action was allowed: nothing scores better
    other = planted(tmp_path, name="other.sqlite", gain_share=0.8,
                    allowed={"act": 1.0})
    assert diagnose.diagnose(other.db, failing(other))["tests"] == only(None)


def test_poor_decision_follows_the_costs_in_force(tmp_path):
    """Held at 0.75 with a weak hypothesis (gain share 0.2, P(change) about .64): act's expected utility is
    0.27 x 1 + 0.73 x (-1) = -0.46 under every vector; a reference costs -1 (V1) or -0.25 (V2)."""
    v1 = planted(tmp_path, gain_share=0.2, probability=0.75, allowed={"act": 1.0, "test_reference": 0.0})
    assert not diagnose.diagnose(v1.db, failing(v1))["tests"]["poor_decision"]
    v2 = Kit(tmp_path, name="v2.sqlite", cost_vector="V2")
    v2.readings(9)
    for i in range(3):
        v2.wrong(T0 + 100 + i, gain_share=0.2, probability=0.75, allowed={"act": 1.0, "test_reference": 0.0})
    assert diagnose.diagnose(v2.db, failing(v2))["cause"] == "poor_decision"


def test_the_cause_is_the_first_in_the_fixed_order_and_diagnosis_is_deterministic(tmp_path):
    kit = planted(tmp_path, gain_share=0.8, continues_setup=1.0)      # mistaken belief and poor decision both hold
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
    kit.wrong(T0 + 100, scope=names[0], gain_share=0.8)
    kit.wrong(T0 + 101, scope=names[1], gain_share=0.8)
    assert diagnose.open_or_update(kit.db, T0 + 1000) == [] and kit.gaps() == []
    third = kit.wrong(T0 + 102, scope=names[2], gain_share=0.8)
    done = diagnose.open_or_update(kit.db, T0 + 1000)
    assert [(d["stratum"], d["cause"], d["opened"], d["status"]) for d in done] == \
        [("d.camera", "poor_decision", True, "open")]
    (gid, stratum, cause, status, scope_digest, boundary_wrong, next_word, _), = kit.gaps()
    assert (stratum, cause, status, scope_digest, boundary_wrong, next_word) == \
        ("d.camera", "poor_decision", "open", None, 3, None)
    assert ("trace", third) in kit.refs(gid) and len([r for r in kit.refs(gid) if r[0] == "decision"]) == 3


def test_three_wrong_in_a_row_on_one_scope_open_a_gap_on_that_scope(tmp_path):
    kit = Kit(tmp_path)
    kit.readings(3)
    kit.readings(3, root=OTHER)
    for i in range(60):                                   # the stratum's share stays low: 3 of 63
        kit.unrefuted(T0 + 50 + i / 10, scope="camera:" + OTHER)
    for i in range(3):
        kit.wrong(T0 + 100 + i, gain_share=0.8)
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
        kit.wrong(T0 + 100 + i, scope=names[i], gain_share=0.8)
    first = diagnose.open_or_update(kit.db, T0 + 1000)
    rows = kit.rows()
    assert diagnose.open_or_update(kit.db, T0 + 1001) == [] and kit.rows() == rows
    (gid, *_), = kit.gaps()
    before = kit.refs(gid)
    fourth = kit.wrong(T0 + 2000, scope=names[3], gain_share=0.8)
    again = diagnose.open_or_update(kit.db, T0 + 3000)
    assert [(d["gap"], d["opened"], d["refs_added"]) for d in again] == [(gid, False, 2)]
    assert kit.refs(gid) - before == {("trace", fourth), ("decision", str(kit.db.execute(
        "SELECT decision_id FROM learning_traces WHERE id=?", (fourth,)).fetchone()[0]))}
    assert len(kit.gaps()) == 1 and first[0]["gap"] == gid


def test_a_closed_gap_opens_again_on_a_repeat(tmp_path):
    kit = Kit(tmp_path)
    names = scopes(kit, 4)
    for i in range(3):
        kit.wrong(T0 + 100 + i, scope=names[i], gain_share=0.8)
    (done,) = diagnose.open_or_update(kit.db, T0 + 1000)
    record.move_gap(kit.db, done["gap"], "open", "closed", T0 + 1100)
    kit.wrong(T0 + 2000, scope=names[3], gain_share=0.8)
    (again,) = diagnose.open_or_update(kit.db, T0 + 3000)
    assert (again["gap"], again["status"]) == (done["gap"], "open") and kit.gaps()[0][3] == "open"


def test_another_cause_in_the_same_stratum_opens_a_gap_of_its_own(tmp_path):
    kit = Kit(tmp_path)
    names = scopes(kit, 4)
    for i in range(3):
        kit.wrong(T0 + 100 + i, scope=names[i], gain_share=0.8)
    (poor,) = diagnose.open_or_update(kit.db, T0 + 1000)
    for i in range(4):          # four more, every one of them linked: the seven now concentrate on a linked setup
        kit.wrong(T0 + 2000 + i, scope=names[3], gain_share=0.8, continues_setup=1.0)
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
        kit.request(T0 + 50)
    kit.readings(4)
    for i in range(3):
        kit.wrong(T0 + 100 + i)
    kit.change(SCOPE, 2, T0 + 500)
    if plant == "contradict":
        kit.change(SCOPE, 2, T0 + 400, confirmed=False)
    (done,) = diagnose.open_or_update(kit.db, T0 + 1000)
    assert (done["cause"], done["status"]) == (cause, "no_change")
    (gid, _, stored, status, _, _, next_word, next_values), = kit.gaps()
    assert (stored, status, next_word) == (cause, "no_change", "wait_for_outcomes")
    values = json.loads(next_values)
    assert values == [float(done["figures"][name]) for name in diagnose.FIGURES]
    assert values[0] == 3 and values[-1] == diagnose.REOPEN[cause]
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


def test_k_set_through_the_named_constant_or_the_settings(tmp_path, monkeypatch):
    kit = Kit(tmp_path)
    names = scopes(kit, 2)
    kit.wrong(T0 + 100, scope=names[0])
    kit.wrong(T0 + 101, scope=names[1])
    assert diagnose.open_or_update(kit.db, T0 + 1000) == []
    monkeypatch.setattr(estimate, "GAP_K", 2)
    assert len(diagnose.open_or_update(kit.db, T0 + 1001)) == 1

    other = Kit(tmp_path, name="settings.sqlite")
    names = scopes(other, 3)
    for i in range(3):
        other.wrong(T0 + 100 + i, scope=names[i])
    real = config.load(other.db).config
    settings = types.SimpleNamespace(mode=real.mode, costs=real.costs, gap_k=4)
    monkeypatch.setattr(config, "load", lambda db: types.SimpleNamespace(config=settings))
    assert diagnose.open_or_update(other.db, T0 + 1000) == []      # 3 wrong, k = 4 from the settings' field
