"""learning/estimate.py (RECURSIVE R3-A1): the estimates computed on read from settled act scopes, with MCS's own
interval and Brier arithmetic; the error share carried as a lower bound; the sparse route; plain words when too few
outcomes are settled; the gap rule's figures; the gap signature from the individual's own records; nothing written."""
import math

import pytest

from learning_gapkit import CAMERA, DAY, OTHER, PARTNER, REFERENCE, T0, Kit
from neuroscifi.learning import config, estimate, record


def stratum(found, name):
    return next(s for s in found["strata"] if s["stratum"] == name)


def test_the_error_share_has_the_hand_computed_90_percent_interval_and_reads_as_a_lower_bound(tmp_path):
    kit = Kit(tmp_path)
    kit.readings(4)
    for i in range(10):
        (kit.wrong if i < 3 else kit.unrefuted)(T0 + 100 + i)
    item = stratum(estimate.estimate(kit.db, T0 + DAY), "d.camera")
    share = item["error_share"]
    # Wilson at z = 1.6448536269514722 (two-sided 90 %), 3 of 10, by hand:
    # centre = (0.3 + z^2/20) / (1 + z^2/10), half = z / (1 + z^2/10) * sqrt(0.021 + z^2/400)
    assert share["value"] == 0.3 and share["n"] == 10
    assert share["interval"] == pytest.approx([0.12687658390319786, 0.5583002041301649], abs=1e-12)
    assert share["reads_as"] == estimate.LOWER_BOUND == "lower bound"
    assert item["confident_error_share"]["reads_as"] == "lower bound"
    assert "lower bound" in estimate.estimate(kit.db, T0 + DAY)["lower_bound"]
    assert (item["settled"], item["wrong"], item["unrefuted"], item["provisional"]) == (10, 3, 7, 7)
    assert item["says"] == "10 settled outcomes, 3 of them wrong; the share of wrong outcomes is a lower bound."
    assert "borrowed" not in item
    assert item["brier"] == {"status": "not enough outcomes", "n": 10}        # MCS's minimum: 20 outcomes


def test_every_stratum_is_listed_and_one_with_nothing_settled_says_so(tmp_path):
    kit = Kit(tmp_path)
    found = estimate.estimate(kit.db, T0)
    assert [s["stratum"] for s in found["strata"]] == list(record.STRATA)
    empty = stratum(found, "a.word")
    assert empty["settled"] == 0 and "error_share" not in empty and empty["borrowed"] is None
    assert empty["says"] == "Nothing is settled here yet: nothing can be said about it."
    assert found["gap_rule"] == {"k": 3, "tolerance": 0.10, "run": 3}


def test_a_sparse_stratum_borrows_at_most_eight_pseudo_outcomes_from_the_others_and_says_so(tmp_path):
    kit = Kit(tmp_path)
    kit.readings(4)
    kit.readings(4, "word", PARTNER)
    for i in range(20):         # d.camera: 2 wrong of 20, the pool
        (kit.wrong if i < 2 else kit.unrefuted)(T0 + 100 + i)
    kit.wrong(T0 + 200, scope="partner:" + PARTNER, stratum="d.word")
    kit.unrefuted(T0 + 201, scope="partner:" + PARTNER, stratum="d.word")
    item = stratum(estimate.estimate(kit.db, T0 + DAY), "d.word")
    borrowed = item["borrowed"]
    # 1 wrong of 2, with 8 pseudo-outcomes at the pooled share 2/20: (1 + 0.8) of 10
    assert (borrowed["pseudo_outcomes"], borrowed["pooled_share"]) == (8, 0.1)
    assert borrowed["value"] == pytest.approx(0.18)
    assert borrowed["interval"] == pytest.approx([0.0582112081741315, 0.43807165267924897], abs=1e-12)
    assert borrowed["reads_as"] == "lower bound"
    assert item["error_share"]["value"] == 0.5            # its own figure stays as it is
    assert item["says"] == ("2 settled outcomes, 1 of them wrong: too few to say anything on their own (fewer than "
                            "8); the share shown borrows the weight of 8 outcomes from the other strata; a gap needs "
                            "at least 3 wrong outcomes.")
    assert "borrowed" not in stratum(estimate.estimate(kit.db, T0 + DAY), "d.camera")


def test_the_pool_lends_no_more_outcomes_than_it_holds(tmp_path):
    kit = Kit(tmp_path)
    kit.readings(4)
    kit.readings(4, "word", PARTNER)
    for i in range(5):
        (kit.wrong if i == 0 else kit.unrefuted)(T0 + 100 + i)
    kit.unrefuted(T0 + 200, scope="partner:" + PARTNER, stratum="d.word")
    borrowed = stratum(estimate.estimate(kit.db, T0 + DAY), "d.word")["borrowed"]
    assert (borrowed["pseudo_outcomes"], borrowed["pooled_share"]) == (5, 0.2)
    assert borrowed["value"] == pytest.approx(1.0 / 6)
    alone = stratum(estimate.estimate(kit.db, T0 + DAY), "d.camera")
    assert alone["borrowed"]["pseudo_outcomes"] == 1         # the d.word outcome is the only other one


def test_the_brier_score_its_bins_and_the_confident_share_use_mcs_arithmetic(tmp_path):
    kit = Kit(tmp_path)
    kit.readings(4)
    for i in range(20):         # all held at 0.9; 4 wrong: Brier (16 x 0.01 + 4 x 0.81) / 20 = 0.17
        (kit.wrong if i % 5 == 0 else kit.unrefuted)(T0 + 100 + i)
    kit.unrefuted(T0 + 300, probability=0.7)
    item = stratum(estimate.estimate(kit.db, T0 + DAY), "d.camera")
    assert item["confident"]["value"] == pytest.approx(20 / 21)
    assert item["confident_wrong"] == 4
    brier = item["brier"]
    assert brier["n"] == 21
    assert brier["value"] == pytest.approx((16 * 0.01 + 4 * 0.81 + 0.09) / 21)
    assert [(b["lower"], b["n"], b["unrefuted"]) for b in brier["bins"]] == [(0.7, 1, 1), (0.9, 20, 16)]
    assert brier["bins"][1]["mean_probability"] == pytest.approx(0.9)
    # reliability: (1 x (0.7 - 1)^2 + 20 x (0.9 - 0.8)^2) / 21
    assert brier["reliability"]["value"] == pytest.approx((0.09 + 20 * 0.01) / 21)


def test_recency_sources_reference_outcomes_and_scopes(tmp_path):
    kit = Kit(tmp_path)
    kit.readings(4)
    kit.readings(4, "camera", OTHER)
    old = kit.act(T0 + 100)
    kit.settle(old, "unrefuted", T0 + 110)
    kit.wrong(T0 + 40 * DAY)
    reference = kit.act(T0 + 40 * DAY + 5, scope="camera:" + OTHER)
    kit.settle(reference, "wrong", T0 + 40 * DAY + 9, scope="camera:" + OTHER, source="reference")
    kit.request(T0 + 50, stratum="d.camera", outcome="informative")
    kit.request(T0 + 60, stratum="d.camera", outcome="unanswered")
    kit.request(T0 + 70, stratum="b.mechanism", outcome="uninformative")
    item = stratum(estimate.estimate(kit.db, T0 + 41 * DAY), "d.camera")
    assert item["recency"] == {"last_settled": T0 + 40 * DAY + 10, "share_last_30_days": pytest.approx(2 / 3)}
    assert item["sources"] == {"owner": 1, "window": 1, "reference": 1, "not_window_share": pytest.approx(2 / 3)}
    assert item["references"] == {"informative": 1, "uninformative": 0, "unanswered": 1}
    assert stratum(estimate.estimate(kit.db, T0 + 41 * DAY), "b.mechanism")["references"]["uninformative"] == 1
    scopes = {s["scope_digest"]: s for s in item["scopes"]}
    assert scopes[kit.digest("desk", "camera:" + CAMERA)]["settled"] == 2
    assert scopes[kit.digest("desk", "camera:" + OTHER)]["wrong"] == 1
    assert {s["scope_kind"] for s in item["scopes"]} == {"camera"}


def test_an_unrefuted_outcome_turned_wrong_counts_once_and_a_forgotten_one_not_at_all(tmp_path):
    from neuroscifi.instance import governance
    kit = Kit(tmp_path)
    kit.readings(4)
    kit.readings(4, "camera", OTHER)
    tid = kit.unrefuted(T0 + 100)
    kit.settle(tid, "wrong", T0 + 200)
    kit.wrong(T0 + 300, scope="camera:" + OTHER)
    item = stratum(estimate.estimate(kit.db, T0 + DAY), "d.camera")
    assert (item["settled"], item["wrong"], item["unrefuted"]) == (2, 2, 0)
    governance.forget_camera(kit.db, OTHER, T0 + 400)
    item = stratum(estimate.estimate(kit.db, T0 + DAY), "d.camera")
    assert (item["settled"], item["wrong"]) == (1, 1)


def test_runs_are_unbroken_and_per_scope(tmp_path):
    kit = Kit(tmp_path)
    kit.readings(4)
    kit.readings(4, "camera", OTHER)
    for i, outcome in enumerate(("wrong", "wrong", "unrefuted", "wrong", "wrong", "wrong", "wrong")):
        (kit.wrong if outcome == "wrong" else kit.unrefuted)(T0 + 100 + i)
        (kit.wrong if i % 2 else kit.unrefuted)(T0 + 100.5 + i, scope="camera:" + OTHER)
    found = estimate.runs(estimate.outcomes(kit.db))
    assert [len(r) for r in found] == [4]
    assert {o.scope for o in found[0]} == {kit.digest("desk", "camera:" + CAMERA)}


def test_the_signature_comes_from_the_individual_s_own_records(tmp_path):
    kit = Kit(tmp_path, cost_vector="V3")
    for value in (1, 1, 1, 0, 1, 1, 1, 1):          # cam-a: one reading against its stretch of 8
        kit.read("camera", CAMERA, value)
    since = kit.read("camera", CAMERA, 0)
    for value in (0, 0, 1, 0, 0, 0, 0):             # after a confirmed change: a stretch of 8, one against it
        kit.read("camera", CAMERA, value)
    kit.read("camera", OTHER, 1)                    # a stretch of one reading: not counted
    for _ in range(4):
        kit.read("word", PARTNER, 1)
    kit.change("camera:" + CAMERA, since, T0 + 500)
    kit.change("camera:" + OTHER, 1, T0 + 510, confirmed=False)
    kit.change("mechanism", since, T0 + 520, confirmed=False)
    for i in range(3):
        (kit.wrong if i == 0 else kit.unrefuted)(T0 + 600 + i)
    kit.request(T0 + 700, stratum="b.mechanism", outcome="informative")
    kit.request(T0 + 710, stratum="b.mechanism", outcome="uninformative")
    kit.request(T0 + 720, stratum="a.camera", outcome="unanswered")
    kit.request(T0 + 730, stratum="b.mechanism")
    found = estimate.signature(kit.db, "d.camera")
    assert found["noise"] == {"value": 2 / 16, "n": 16}
    assert found["change_rate"] == {"value": pytest.approx(100 / 21), "changes": 1, "readings": 21}
    assert found["reference_reliability"] == {"requested": 3, "arrived": 2, "informative": 1, "open": 1,
                                              "arrived_share": pytest.approx(2 / 3), "informative_share": 0.5}
    assert found["cost_vector"] == "V3" and found["costs"] == dict(config.COST_VECTORS["V3"])
    assert found["counts"] == {"traces": 3, "settled": 3, "wrong": 1, "unrefuted": 2, "confident_wrong": 1}
    assert (found["stratum"], found["kind"]) == ("d.camera", "camera")
    mechanism = estimate.signature(kit.db, "d.mechanism")
    assert mechanism["noise"] == {"value": None, "n": 0} and mechanism["counts"]["settled"] == 0
    with pytest.raises(ValueError):
        estimate.signature(kit.db, "camera:" + CAMERA)


def test_the_mechanism_s_noise_is_read_from_reference_readings_split_by_its_changes(tmp_path):
    kit = Kit(tmp_path)
    for value in (1, 1, 0, 1):
        kit.read("reference", REFERENCE, value)
    since = kit.read("reference", REFERENCE, 0)
    for value in (0, 0, 0):
        kit.read("reference", REFERENCE, value)
    kit.change("mechanism", since, T0 + 500)
    assert estimate.signature(kit.db, "b.mechanism")["noise"] == {"value": 1 / 8, "n": 8}


def test_reading_writes_nothing_and_gives_the_same_figures_twice(tmp_path):
    kit = Kit(tmp_path)
    kit.readings(4)
    for i in range(12):
        (kit.wrong if i % 3 == 0 else kit.unrefuted)(T0 + 100 + i, probability=0.6 + i / 40)
    before = kit.rows()
    first = estimate.estimate(kit.db, T0 + DAY), estimate.signature(kit.db, "d.camera")
    assert estimate.estimate(kit.db, T0 + DAY) == first[0] and estimate.signature(kit.db, "d.camera") == first[1]
    assert kit.rows() == before
    assert not kit.db.in_transaction


def test_k_is_a_named_constant_read_at_each_call_or_the_settings_field(tmp_path, monkeypatch):
    kit = Kit(tmp_path)
    assert estimate.gap_rule(kit.db) == (3, 0.10)
    monkeypatch.setattr(estimate, "GAP_K", 5)
    assert estimate.gap_rule(kit.db) == (5, 0.10)

    class Settings:                       # a settings row of a later version that holds the field
        gap_k = 7
    monkeypatch.setattr(config, "load", lambda db: type("Loaded", (), {"config": Settings})())
    assert estimate.gap_rule(kit.db) == (7, 0.10)
    assert math.isclose(estimate.GAP_TOLERANCE, 0.10)
