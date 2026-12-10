"""Practice matched to the individual's own decisions (RECURSIVE R4-B, spec 20): the generator practice-v2 (the warm-up
feeds readings and writes no decision; each camera's error from the individual's per-root figures), each day's cell
from the in-memory trace row, the tail's labels, the weights (the clip at 5, the unmatched mass) and the weighted
reward by hand, the fidelity gate (F1 to F4 each failing alone on a constructed mismatch, all passing on a matched
one), the SEARCH_ORDER freeze, `not_local` (DEFER_EVERYTHING refused against rules-v1), the child's payload (two keys
more only when matched), the night's gates (below the setting match_min no search, with the sentence and n; a failed gate
proposes nothing, says so, waits for match_min new traces and is not counted toward SEARCH_LIMIT) and the generic twin (nothing
of spec 20 applies)."""
import dataclasses
import functools
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from learning_gapkit import CAMERA, DAY, EPOCH, OTHER, T0, Kit
from neuroscifi.instance import governance, store
from neuroscifi.learning import candidate, config, estimate, features, policy, practice, record
from neuroscifi.learning import cycle as learning
from neuroscifi.sleep import cycle

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sleep"))
import sleep_testkit as sk  # noqa: E402

SIG = {"stratum": "d.camera", "noise": 0.1, "change_rate": 1.0, "reference_reliability": 0.7}
NIGHT = T0 + DAY + 60


def _x(**over):
    base = {"gain_share": -1.0, "margin": 0.5, "mechanism_distance": 0.0, "reference_bits": 0.0, "question_bits": 0.0,
            "budget_left": 1.0, "reference_root": 0.0, "kind_camera": 1.0, "kind_word": 0.0, "kind_mechanism": 0.0,
            "readings_since": 0.5, "change_rate": 0.0, "confident_errors": 0.0, "continues_setup": 0.0}
    return tuple((base | over)[name] for name in features.NAMES)


# ---- the generator ------------------------------------------------------------------------------------------------------

# a generic variant as fb42d7e2 drew it (before spec 20): seed 0, the default horizon (computed on that commit)
GENERIC_PIN = "d8bf91e36f76abe7a9c2080487c6bd197196e5b843e3c938ae76e34809118935"


def test_learning_matched_the_generic_comparator_draws_the_worlds_it_drew_before_spec_20():
    """RECURSIVE R4-B review: a generic variant is seeded with the literal practice-v1 and digested without a warm-up
    or per-camera errors, byte-identical to before this package, whatever the signature says."""
    env = practice.environment({"noise": 0.2, "stratum": "d.camera"}, 0, generic=True)
    assert env["digest"] == GENERIC_PIN and env["generator"] == practice.GENERIC_GENERATOR == "practice-v1"
    assert "warmup" not in env and "noises" not in env["design"] and "warmup" not in env["design"]
    rich = SIG | {"noises": (0.3,), "rates": (3.0,), "warmup_days": (20.0,), "weights": (5.0,) * estimate.CELLS_N}
    assert practice.environment(rich, 0, generic=True)["digest"] == GENERIC_PIN
    own = practice.environment(SIG, 0)                              # own practice: practice-v2, no empty warm-up
    assert own["generator"] == "practice-v2" and "warmup" not in own


def test_learning_matched_generator_pin_is_practice_v2_and_capabilities_stay():
    assert practice.GENERATOR == "practice-v2"
    assert {"noises", "rates", "warmup_days", "reference_rate", "reference_flip", "change_share"} \
        <= set(practice.SIGNATURE_KEYS) == set(practice.GENERATOR_KEYS) | {"cost_vector", "weights", "states",
                                                                             "patterns"}
    assert "noise" in practice.SIGNATURE_KEYS          # a fallback when no per-root figure is known


def test_learning_matched_warm_up_feeds_readings_and_writes_no_decision():
    """W is one of the individual's days-since-a-change figures, rounded, at most WARMUP_MOST; the warm-up feeds the
    individual's reference rate besides the setup; it writes no decision."""
    days = (6.4, 12.0, 45.0)
    sig = SIG | {"warmup_days": days, "reference_rate": 1.0}
    drawn = set()
    for seed in range(8):
        env = practice.environment(sig, seed)
        W, T = env["design"]["warmup"], env["design"]["horizon"]
        assert W in (6, 12, practice.WARMUP_MOST) and len(env["warmup"]) == W
        drawn.add(W)
        refs = sum(1 for today in env["warmup"] for r in today if r["channel"] == "reference")
        assert refs > practice.SETUP_REFERENCES * len(practice.REFERENCE_ROOTS)       # the setup and the rate
        assert len(env["days"]) == T == len(env["truth"]["w"])     # the change lies in the scored days only
        fed = sum(len(today) for today in env["warmup"])
        db, _ = practice._born(env, None)
        try:
            assert db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 1       # the born one only
            assert db.execute("SELECT count(*) FROM evidence").fetchone()[0] == fed
            assert db.execute("SELECT count(*) FROM learning_traces").fetchone()[0] == 0
        finally:
            db.close()
        lived = practice.run(env, None)["records"]
        assert len(lived) == T and lived[0]["seen"] == fed + lived[0]["readings"]
    assert drawn == {6, 12, practice.WARMUP_MOST}
    for days_ in ((0.0,), None):
        env = practice.environment(SIG | ({} if days_ is None else {"warmup_days": days_}), 3)
        assert env["design"]["warmup"] == 0 and "warmup" not in env
    assert "warmup" not in practice.environment(sig, 3, generic=True)


def test_learning_matched_own_cameras_rates_reference_inversion_and_change_share():
    """With the individual's rates, a variant has its cameras at its rates, camera i's error the i-th figure
    +-NOISE_JITTER; reference roots read inverted at its own share; a change at the probability that gives the scored
    days after the onset its own change share."""
    sig = SIG | {"rates": (2.5, 1.2, 0.4, 0.3), "noises": (0.05, 0.2, 0.1, 0.3), "reference_flip": 0.0}
    for seed in range(20):
        env = practice.environment(sig, seed)
        d = env["design"]
        assert d["cameras"] == 4 and d["rates"] == [2.5, 1.2, 0.4, 0.3]
        assert all(abs(e - f) <= practice.NOISE_JITTER + 1e-12 for e, f in zip(d["noises"], sig["noises"]))
        assert env["truth"]["polarity"] == {r: 0 for r in practice.REFERENCE_ROOTS}
    inverted = [practice.environment(sig | {"reference_flip": 1.0}, s)["truth"]["polarity"] for s in range(5)]
    assert all(p == {r: 1 for r in practice.REFERENCE_ROOTS} for p in inverted)
    quiet = [practice.environment(sig | {"change_share": 0.0}, s)["design"]["structure"] for s in range(30)]
    assert set(quiet) <= set(practice.QUIET_STRUCTURES)
    moving = [practice.environment(sig | {"change_share": 1.0}, s)["design"]["structure"] for s in range(30)]
    assert set(moving) <= set(practice.CHANGE_STRUCTURES)
    after = practice._after_share(practice.MAX_HORIZON)
    assert after == pytest.approx(sum((T - o + 1) / T for T in range(10, 16) for o in range(3, T - 2))
                                  / sum(1 for T in range(10, 16) for o in range(3, T - 2)))
    half = [practice.environment(sig | {"change_share": after / 2}, s)["design"]["structure"] for s in range(400)]
    assert sum(x in practice.CHANGE_STRUCTURES for x in half) / 400 == pytest.approx(0.5, abs=0.07)
    with pytest.raises(ValueError):
        practice.signature({"rates": [1.0, 2.0], "noises": [0.1]})     # root by root
    with pytest.raises(ValueError):
        practice.signature({"reference_flip": 1.5})


def test_learning_matched_each_camera_error_comes_from_the_individuals_figures_within_the_jitter_and_the_cut():
    figures = (0.02, 0.3, 0.44)
    sig = SIG | {"noises": figures}
    seen = set()
    for seed in range(40):
        d = practice.environment(sig, seed)["design"]
        assert len(d["noises"]) == d["cameras"]
        for e in d["noises"]:
            assert practice.NOISES_CUT[0] <= e <= practice.NOISES_CUT[1]
            near = [f for f in figures if abs(min(max(f - practice.NOISE_JITTER, 0.01), 0.45) - e) <= 1e-12
                    or min(max(f - practice.NOISE_JITTER, 0.01), 0.45) <= e <= min(f + practice.NOISE_JITTER, 0.45)]
            assert near, e
            seen.add(min(figures, key=lambda f: abs(f - e)))
    assert seen == set(figures)                     # every figure is drawn
    plain = practice.environment(SIG, 5)["design"]
    assert plain["noises"] == [plain["noise"]] * plain["cameras"]
    with pytest.raises(ValueError):
        practice.signature({"noises": [0.1] * 17})
    with pytest.raises(ValueError):
        practice.signature({"noises": [0.6]})
    with pytest.raises(ValueError):
        practice.signature({"weights": [1.0] * 7})


def test_learning_matched_generic_draw_ignores_noises_warm_up_and_weights():
    extra = {"noises": (0.3, 0.4), "rates": (3.0, 2.0), "warmup_days": (20.0,), "reference_rate": 2.0,
             "reference_flip": 1.0, "change_share": 1.0, "weights": (5.0,) * estimate.CELLS_N}
    for seed in range(5):
        a = practice.environment(SIG, seed, generic=True)
        b = practice.environment(SIG | extra, seed, generic=True)
        assert a["digest"] == b["digest"] and b["weights"] is None and "warmup" not in b
    own = practice.environment(SIG | extra, 1)
    assert own["weights"] == [5.0] * estimate.CELLS_N
    assert own["digest"] == practice.environment(SIG | extra | {"weights": (1.0,) * 8}, 1)["digest"]   # beside it


def test_learning_matched_a_days_cell_is_the_in_memory_trace_rows_and_the_tail_labels_its_acts():
    env = practice.environment(SIG | {"warmup_days": (9.0,), "noises": (0.05, 0.1)}, 1)
    plain = practice.run(env, None)["records"]
    tailed = practice.run(env, None, tail=True)["records"]
    assert [r["decision"] for r in plain] == [r["decision"] for r in tailed]
    assert all("labels" not in r for r in plain)
    traced = [r for r in tailed if r["x"] is not None]
    assert traced
    for r in traced:
        assert len(r["x"]) == features.SIZE and r["cell"] == estimate.cell(r["x"], r["confidence"])
        assert r["action"] in policy.ACTIONS
    for r in tailed:
        assert (r["x"] is None) == (r["cell"] is None)
        assert set(r["labels"]) <= {"suspect", "unsuspected"}
        if r["decision"] != "act":
            assert r["labels"] == []
        else:       # the tail gives every act's camera scopes their later readings: each is labelled (spec 19.2)
            assert len(r["labels"]) == sum(1 for scope, *_ in r["scopes"] if scope.startswith("camera:")) > 0


def test_learning_matched_cell_and_the_individuals_mix(tmp_path):
    assert estimate.cell(_x(mechanism_distance=0.0, gain_share=0.6), 0.995) == 7
    assert estimate.cell(_x(mechanism_distance=0.2, gain_share=0.6), 0.5) == 4
    assert estimate.cell(_x(mechanism_distance=0.0), None) == 1
    kit = Kit(tmp_path)
    for i in range(6):
        kit.act(T0 + 10 + i, probability=0.995)                     # md 0, confident: cell 3
    for i in range(2):
        kit.act(T0 + 20 + i, probability=0.9, gain_share=0.8, mechanism_distance=0.5)    # cell 4
    mixed = estimate.mix(kit.db)
    assert mixed["n"] == 8 and mixed["shares"][3] == 6 / 8 and mixed["shares"][4] == 2 / 8
    assert mixed["act"] == 1.0 and mixed["reference"] == 0.0
    assert mixed["means"]["gain_share"] == pytest.approx((6 * -1.0 + 2 * 0.8) / 8)
    kit.db.close()


def test_learning_matched_per_root_noise_figures_name_no_root(tmp_path):
    kit = Kit(tmp_path)
    for name, wrong in ((CAMERA, 4), (OTHER, 10)):
        for i in range(40):
            kit.read("camera", name, 0 if i < wrong else 1)
    kit.read("camera", "cam-c", 1)                                  # too few readings for a figure
    kit.read("camera", OTHER, 1)                                    # OTHER: the most readings, first
    noise = estimate._noise(kit.db, "camera")
    assert len(noise["roots"]) == 2 and all(isinstance(v, float) for v in noise["roots"])
    assert noise["roots"] == pytest.approx([10 / 41, 4 / 40], abs=0.03) and noise["counts"] == [41, 40]
    kit.db.close()


def test_learning_matched_world_figures_come_from_the_record(tmp_path):
    """estimate.world, statistic by statistic, on a planted record: rates per day of the record, the reference roots'
    inversion share and rate, the days since the last change seen at the decisions, the change share; a record
    without reference readings lacks reference_flip."""
    kit = Kit(tmp_path)
    for i in range(30):
        kit.read("camera", CAMERA, 1, at=T0 + i * 3600)
    assert estimate.world(kit.db)["rates"] is None                   # no decision yet: no span of the record
    for day in range(11):                                           # decisions on days 0..10; a change building on 4
        kit.act(T0 + day * DAY, probability=0.999, gain_share=0.8 if day == 4 else -1.0)
    world = estimate.world(kit.db)
    assert world["rates"] == [pytest.approx(30 / 10)] and world["noises"] == [0.0]
    assert world["reference_flip"] is None and world["reference_rate"] == 0.0
    since = sorted([0, 1, 2, 3, 4, 1, 2, 3, 4, 5, 6])                # since day 0 until day 4, then since day 4
    assert world["warmup_days"] == [since[int(q * 11)] for q in estimate.WARMUP_QUANTILES]
    assert world["change_share"] == pytest.approx(1 / 11)
    for root, value in (("ref-1", 1), ("ref-1", 1), ("ref-2", 0), ("ref-2", 0), ("ref-3", 1), ("ref-3", 1)):
        kit.read("reference", root, value)
    world = estimate.world(kit.db)
    assert world["reference_flip"] == pytest.approx(1 / 3) and world["reference_rate"] == pytest.approx(6 / 10)
    for root in ("ref-4", "ref-5"):
        kit.readings(2, "reference", root, 1)
    world = estimate.world(kit.db)
    assert world["reference_flip"] == pytest.approx(1 / 5) and world["reference_rate"] == pytest.approx(10 / 10)
    kit.db.close()


def _referenced(kit, *, inverted=("ref-2",), at=None, value=1):
    for root in ("ref-1", "ref-2", "ref-3", "ref-4", "ref-5"):
        kit.readings(3, "reference", root, value ^ int(root in inverted), at=at)


def test_learning_matched_reference_figures_read_the_consolidated_readings_too(tmp_path):
    """RECURSIVE R4-B reference figures: the journal keeps a week; reference readings that expired into consolidated
    readings (the product's sweep, consolidation on) still give reference_flip and reference_rate, as for _noise."""
    kit = Kit(tmp_path)
    _referenced(kit, at=T0 + 50)
    for day in range(11):
        kit.act(T0 + day * DAY, probability=0.999)
    before = estimate.world(kit.db)
    assert before["reference_flip"] == pytest.approx(1 / 5) and before["reference_rate"] == pytest.approx(15 / 10)
    assert governance.sweep(kit.db, T0 + 20 * DAY)["consolidated"] > 0
    assert kit.db.execute("SELECT count(*) FROM evidence WHERE channel='reference'").fetchone()[0] == 0
    after = estimate.world(kit.db)
    assert (after["reference_flip"], after["reference_rate"]) == (before["reference_flip"], before["reference_rate"])
    kit.db.close()


def test_learning_matched_reference_flip_reads_roots_within_the_mechanism_s_stretches(tmp_path):
    """Over the whole record the mechanism may have changed: a root is read against the other roots within each
    stretch between the owner's confirmed changes of the mechanism, so every root turning with it is not inverted,
    and a root that disagrees in most of its stretches is (in as many as it agrees: not judged)."""
    kit = Kit(tmp_path)
    _referenced(kit)
    since = kit.horizon() + 1
    kit.change("mechanism", since, T0 + 100)
    _referenced(kit, value=0)                                       # the mechanism turned: every root reads 0 now
    kit.act(T0 + DAY, probability=0.999)
    assert estimate.world(kit.db)["reference_flip"] == pytest.approx(1 / 5)
    kit.change("mechanism", kit.horizon() + 1, T0 + 200)
    _referenced(kit, inverted=("ref-2", "ref-3"))                  # ref-3 disagrees in one stretch of three
    assert estimate.world(kit.db)["reference_flip"] == pytest.approx(1 / 5)
    kit.change("mechanism", kit.horizon() + 1, T0 + 300)
    _referenced(kit, inverted=("ref-2", "ref-3"), value=0)          # and in two of four: a tie, not judged
    assert estimate.world(kit.db)["reference_flip"] == pytest.approx(1 / 4)
    kit.db.close()




# ---- the weights and the weighted reward -----------------------------------------------------------------------------

def test_learning_matched_weights_by_hand_the_clip_at_5_and_the_unmatched_mass():
    shares = [0.5, 0.0, 0.0, 0.3, 0.0, 0.0, 0.0, 0.2]
    cells = [0] * 8 + [3] * 2 + [None] * 5                          # an untraced day is not counted
    table, unmatched = practice.weights(shares, cells)
    assert table[0] == pytest.approx(0.5 / 0.8) and table[3] == pytest.approx(0.3 / 0.2)
    assert table[7] == 0.0 and unmatched == pytest.approx(0.2)
    table, _ = practice.weights([0.1, 0.0, 0.0, 0.9, 0, 0, 0, 0], [0] * 99 + [3])
    assert table[3] == practice.WEIGHT_CLIP == 5.0                  # 0.9 / 0.01 = 90, clipped
    assert practice.weights(shares, [])[1] == pytest.approx(1.0)


def test_learning_matched_weighted_reward_by_hand():
    env = {"truth": {"w": [1, 1, 1], "s": {"c0": [0, 0, 0]}}}
    right = {"day": 1, "decision": "act", "scored": False, "scopes": [("camera:c0", 1, 0.9)], "questions": 0,
             "served": False, "unserved": 0, "readings": 2, "seen": 2, "cell": 3}
    wrong = right | {"day": 2, "scopes": [("camera:c0", 0, 0.9)], "cell": 0}       # a confident wrong act: -4
    untraced = right | {"day": 3, "decision": "defer", "scopes": [], "cell": None}      # 0, weight 1
    table = [0.5, 0, 0, 2.0, 0, 0, 0, 0]
    out = practice.reward([right, wrong, untraced], env, "V1", table)
    assert out["utility"] == pytest.approx((2.0 * 1 + 0.5 * -4 + 1 * 0) / 3.5)
    assert out["total"] == -3.0                                       # the unweighted total is unchanged
    assert practice.reward([right, wrong, untraced], env, "V1")["utility"] == pytest.approx(-1.0)
    assert practice.reward([right, wrong, untraced], env | {"weights": table}, "V1")["utility"] == \
        pytest.approx(out["utility"])                               # the environment's table by default


# ---- the fidelity gate --------------------------------------------------------------------------------------------------

def _lives(days=240):
    """Two lives of `days` traced days: cells 0 and 3 alike, a third acts, a tenth reference requests, every act's scopes
    labelled, a fifth of the acts with a suspect one (F3 counts decisions)."""
    lives = []
    for life in range(2):
        records = []
        for i in range(days):
            action = "act" if i % 3 == 0 else "test_reference" if i % 10 == 1 else "defer"
            labels = (["suspect", "unsuspected"] if i % 15 == 0 else ["unsuspected"] * 2) if action == "act" else []
            records.append({"day": i + 1, "decision": action, "action": action, "cell": 0 if i % 2 else 3,
                            "x": _x(gain_share=0.2, margin=0.4, readings_since=0.3), "labels": labels})
        lives.append(records)
    return lives


def _mix(lives, **over):
    traced = [r for life in lives for r in life]
    n = len(traced)
    shares = [sum(1 for r in traced if r["cell"] == k) / n for k in range(estimate.CELLS_N)]
    labelled = [r for r in traced if r["labels"]]
    out = {"n": n, "shares": shares,
           "act": sum(r["action"] == "act" for r in traced) / n,
           "reference": sum(r["action"] == "test_reference" for r in traced) / n,
           "means": {name: sum(r["x"][features.NAMES.index(name)] for r in traced) / n
                     for name in estimate.MIX_FEATURES},
           "suspect": [10 * sum("suspect" in r["labels"] for r in labelled), 10 * len(labelled)]}
    return out | over


def _gate(lives, mixed):
    table, unmatched = practice.weights(mixed["shares"], [r["cell"] for life in lives for r in life])
    return practice.fidelity(mixed, lives, table, unmatched)


def test_learning_matched_fidelity_passes_on_a_matched_practice():
    lives = _lives()
    gate = _gate(lives, _mix(lives))
    assert gate["passed"] and gate["failed"] == [], gate


def test_learning_matched_fidelity_each_check_fails_alone_on_a_constructed_mismatch():
    lives = _lives()
    base = _mix(lives)
    # F1: the individual has mass where practice never goes (a fifth of it in cell 7)
    shares = [s * 0.8 for s in base["shares"]]
    shares[7] = 0.2
    assert _gate(lives, base | {"shares": shares})["failed"] == [1]
    # F1 by the effective sample size: nearly all weight on one cell's few days
    lopsided = [[dict(r, cell=5) if i == 0 and k == 0 else r for i, r in enumerate(life)]
                for k, life in enumerate(lives)]
    shares = [0.0] * 8
    shares[5], shares[0], shares[3] = 0.9, 0.05, 0.05
    table, unmatched = practice.weights(shares, [r["cell"] for life in lopsided for r in life])
    assert table[5] == 5.0
    ess = practice.fidelity(_mix(lopsided), lopsided, [0.01 if v < 5 else v for v in table], unmatched)
    assert 1 in ess["failed"] and ess["figures"]["ess"] < practice.FIDELITY_ESS * 2 * len(lives[0])
    # F2: the individual acts far more often
    assert _gate(lives, base | {"act": base["act"] + 0.2})["failed"] == [2]
    assert _gate(lives, base | {"reference": base["reference"] + 0.15})["failed"] == [2]
    # F3: the individual's acts are suspect far more often
    assert _gate(lives, base | {"suspect": [4000, 8000]})["failed"] == [3]
    # F4: the individual's decisions sit at another gain_share
    span = dict((name, high - low) for name, _, low, high in features.FEATURES)["gain_share"]
    means = dict(base["means"], gain_share=base["means"]["gain_share"] + 0.2 * span)
    assert _gate(lives, base | {"means": means})["failed"] == [4]


def test_learning_matched_fidelity_f3_fails_without_labels():
    """Not judged is not passed (RECURSIVE R4-B review): without a labelled decision on either side F3 fails."""
    lives = [[dict(r, labels=[]) for r in life] for life in _lives()]
    assert _gate(lives, _mix(lives) | {"suspect": [0, 0]})["failed"] == [3]
    assert _gate(_lives(), _mix(_lives()) | {"suspect": [0, 0]})["failed"] == [3]


# ---- the search and its test ------------------------------------------------------------------------------------------

def test_learning_matched_frozen_coordinates_are_never_moved():
    frozen = {a * features.SIZE + features.NAMES.index(f) for a in range(len(policy.ACTIONS))
              for f in candidate.FROZEN}
    assert not frozen & set(candidate.SEARCH_ORDER)
    start = list(candidate.RULES_LIKE)
    for i in frozen:
        start[i] = 0.75
    state = {"steps": 0, "parameters": start, "step": candidate.SEARCH_STEP, "sign": 1, "cursor": 0,
             "gained": False}
    for k in range(4 * len(candidate.SEARCH_ORDER)):
        state["steps"] = k
        state["parameters"] = list(candidate._step(state, 7))
        assert all(state["parameters"][i] == 0.75 for i in frozen)


def test_learning_matched_payload_gains_two_keys_only_when_matched_and_the_child_refuses_a_word():
    spec = {"seeds": [1, 3], "signature": dict(SIG), "generic": False, "horizon": 8, "costs": "V1", "kept": []}
    plain = candidate.payload(candidate.RULES_LIKE, None, spec)
    assert set(plain) == candidate._PAYLOAD_KEYS
    matched = candidate.payload(candidate.RULES_LIKE, None, spec | {"weights": [1.0] * 8, "local": "change_building"})
    assert set(matched) == candidate._PAYLOAD_KEYS | {"weights", "local"}
    assert matched["weights"] == [1.0] * 8 and matched["local"] == "change_building"
    assert {k: v for k, v in matched.items() if k not in ("weights", "local")} == plain
    for bad in ("garage-of-ana", None):
        with pytest.raises(ValueError):
            candidate._child(json.dumps(matched | {"local": bad}))
    with pytest.raises(ValueError):
        candidate._child(json.dumps(matched | {"weights": [9.0] * 8}))
    out = candidate._child(json.dumps(plain))
    assert "differ" not in out["sets"][0] and "local" not in out["sets"][0]


def test_learning_matched_defer_everything_is_refused_as_not_local():
    spec = {"seeds": list(range(1, 25, 2)), "signature": dict(SIG) | {"warmup_days": [8.0]}, "generic": False,
            "horizon": 10, "costs": "V1", "kept": [], "weights": [1.0] * 8, "local": "change_building"}
    out = candidate._child(json.dumps(candidate.payload(candidate.DEFER_EVERYTHING, None, spec)))
    first = out["sets"][0]
    assert first["differ"] > 0 and first["local"] < candidate.LOCAL_SHARE * first["differ"]
    assert first["local_weight"] < candidate.LOCAL_SHARE * first["differ_weight"]       # by weight too
    kept = candidate.keep(out | {"failed": None})
    assert kept["word"] == "rejected" and kept["observation"] == "not_local"
    assert kept["local"] == [first["local"], first["differ"], round(first["local_weight"], 6),
                             round(first["differ_weight"], 6)]
    # the same with every difference inside the cell is not refused on locality
    inside = dict(first, local=first["differ"], local_weight=first["differ_weight"])
    assert candidate.keep({"sets": [inside], "failed": None})["observation"] != "not_local"


def _differing(cells_inside, table):
    """Paired lives (candidate, parent) whose decisions differ on every day: `cells_inside` [(cell or None, inside the
    gap's stratum d.camera)], one day each."""
    mine = [{"decision": "act", "cell": c, "x": None if c is None else [0.0] * features.SIZE,
             "stratum": "d.camera" if here else "b.mechanism"} for c, here in cells_inside]
    theirs = [dict(r, decision="defer") for r in mine]
    return candidate._locality([{"records": mine}], [{"records": theirs}], "d.camera", table)


def _judged(differ, inside, differ_weight, inside_weight):
    one = {"candidate": [0.5] * 12, "parent": [0.0] * 12, "candidate_interruptions": 0, "parent_interruptions": 0,
           "decisions": 120, "digests": [], "differ": differ, "local": inside, "differ_weight": differ_weight,
           "local_weight": inside_weight}
    return candidate.keep({"sets": [one], "failed": None})


def test_learning_matched_locality_counts_by_weight():
    """Spec 20.3 by weight (RECURSIVE R4-B third): the share of the differing decisions' weight inside the gap's cell;
    a day weighs its cell's figure of the reward's table, an untraced day 1; nothing the individual would meet
    (every differing decision in a cell of weight 0) is refused."""
    # the candidate refused on 2026-12-10 (individual B, old generator, night 1: gain 0.354, lower bound 0.017): its
    # 267 differing decisions by cell, 36 inside d.camera, and that night's table (individual's share over
    # practice's, clipped at 5, practice shares to 3 decimals)
    table = [0.0, 0.213 / 0.477, 0.0, 5.0, 0.0, 0.006 / 0.102, 0.0, 0.053 / 0.017]
    days = ([(0, False)] * 182 + [(4, False)] * 30 + [(1, False)] * 9 + [(5, False)] * 5 + [(None, False)] * 5
            + [(1, True)] * 11 + [(7, True)] * 12 + [(3, True)] * 9 + [(5, True)] * 4)
    differ, inside, differ_weight, inside_weight = _differing(days, table)
    assert (differ, inside) == (267, 36) and inside < candidate.LOCAL_SHARE * differ        # refused by count
    assert inside_weight == pytest.approx(11 * table[1] + 12 * table[7] + 9 * 5.0 + 4 * table[5])
    assert differ_weight == pytest.approx(inside_weight + 9 * table[1] + 5 * table[5] + 5 * 1.0)
    assert inside_weight / differ_weight > candidate.LOCAL_SHARE                            # by weight about 0.9
    kept = _judged(differ, inside, differ_weight, inside_weight)
    assert kept["observation"] is None and kept["word"] == "eligible"
    # every differing decision where the individual never is: refused, even all inside the gap's stratum
    nowhere = _differing([(0, True)] * 20 + [(4, False)] * 10, table)
    assert nowhere[2] == 0.0 and _judged(*nowhere)["observation"] == "not_local"
    # an untraced day weighs 1
    assert _differing([(None, False)], table)[2:] == (1.0, 0.0)


def test_learning_matched_child_scores_by_the_table():
    spec = {"seeds": [1, 3, 5], "signature": dict(SIG), "generic": False, "horizon": 8, "costs": "V1", "kept": []}
    plain = candidate._child(json.dumps(candidate.payload(candidate.RULES_LIKE, None, spec)))["sets"][0]
    ones = candidate._child(json.dumps(candidate.payload(candidate.RULES_LIKE, None, spec | {
        "weights": [1.0] * 8, "local": "d.camera"})))["sets"][0]
    assert ones["candidate"] == pytest.approx(plain["candidate"])   # a table of ones is the plain mean
    envs = [practice.environment(SIG, s, horizon=8) for s in spec["seeds"]]
    table = [0.0, 1.0, 2.0, 3.0, 0.5, 1.5, 2.5, 4.0]
    tilted = candidate._child(json.dumps(candidate.payload(candidate.RULES_LIKE, None, spec | {
        "weights": table, "local": "d.camera"})))["sets"][0]
    by_hand = [practice.reward(practice.run(e, candidate.RULES_LIKE)["records"], e, "V1", table)["utility"]
               for e in envs]
    assert tilted["candidate"] == pytest.approx(by_hand)


# ---- the night --------------------------------------------------------------------------------------------------------

def _individual(tmp_path, *, traces, name="individual.sqlite", word=None, references=True, labelled=True):
    """A planted individual with a poor_decision gap and `traces` traced acts (all confident, mechanism identified, no
    change building: a mix practice from day 1 cannot match), each act's camera scope labelled unsuspected by later
    readings unless not `labelled`, reference readings on five roots unless not `references`, sleep on."""
    kit = Kit(tmp_path, name=name)
    for name_, count in zip((CAMERA, OTHER, "cam-c"), (39, 6, 6)):
        for i in range(count):
            kit.read("camera", name_, 0 if i % 3 == 2 else 1)
    for root in ("ref-1", "ref-2", "ref-3", "ref-4", "ref-5") if references else ():
        for _ in range(3):
            kit.read("reference", root, 1)
    for i, name_ in enumerate((CAMERA, OTHER, "cam-c")):
        kit.wrong(T0 + 100 + i, scope="camera:" + name_, confident_errors=0.5)
    for i in range(traces):
        kit.act(T0 + 200 + i, probability=0.999)
    if labelled:
        with store.write(kit.db):
            kit.db.execute("UPDATE learning_trace_scopes SET label='unsuspected', labelled_at=? WHERE label IS NULL "
                           "AND scope_kind != 'mechanism'", (T0 + 4000,))
    sk.sleep_on(kit.db, at=T0 + 5000)
    if word is not None:
        cfg = config.load(kit.db).config
        config.save(kit.db, dataclasses.replace(cfg, practice=word), T0 + 5001, by="owner:test")
    return kit


@pytest.fixture
def gate(monkeypatch):
    sk.open_gate(monkeypatch)
    monkeypatch.setattr(learning, "_seed", lambda cycle_id: 11)
    small = {"n_train": 4, "n_test": 8, "horizon": 8}
    monkeypatch.setattr(candidate, "search", functools.partial(candidate.search, **small))
    monkeypatch.setattr(candidate, "pool_lives", functools.partial(candidate.pool_lives, n_train=4, horizon=8))


def _night(db, at):
    cid = cycle.start_now(db, at, by="owner:test")["cycle"]
    out = [learning.step(db, cid, n, None, now=at + n) for n in range(1, 3)]
    return cid, out


def _sets_row(db, cid):
    return json.loads(db.execute("SELECT result FROM learning_experiments WHERE cycle_id=? AND substep=2",
                                 (cid,)).fetchone()[0])


def test_learning_matched_below_match_min_no_search_and_the_sentence_says_n(tmp_path, gate):
    kit = _individual(tmp_path, traces=10)
    n = kit.db.execute("SELECT count(*) FROM learning_traces").fetchone()[0]
    assert n < config.MATCH_MIN
    cid, _ = _night(kit.db, NIGHT)
    row = _sets_row(kit.db, cid)
    assert row["stopped"] == "practice_unmatched" and row["n"] == n and "fidelity" not in row
    assert kit.db.execute("SELECT count(*) FROM learning_experiments WHERE cycle_id IS NULL").fetchone()[0] == 0
    assert kit.db.execute("SELECT count(*) FROM learning_candidates").fetchone()[0] == 0
    assert f"Practice cannot match yet: {n} of 60 of your decisions." in learning.summary(kit.db, cid)["lines"]
    gap = kit.db.execute("SELECT gap_id FROM learning_experiments WHERE cycle_id=? AND substep=2", (cid,)).fetchone()[0]
    assert learning._nights(kit.db, gap) == set()                   # not counted toward SEARCH_LIMIT
    kit.db.close()


@pytest.mark.parametrize("traces", [59, 60])
def test_learning_matched_the_gate_needs_the_setting_s_count_of_retained_traces(tmp_path, gate, monkeypatch, traces):
    """RECURSIVE R4-B match_min: the matching step needs `match_min` (default 60) retained traces: at 59 the night
    stops before anything is spent, saying 59 of 60; at 60 the parent lives the pool and the gate is tried. A setting
    of 70 moves the bar."""
    kit = _individual(tmp_path, traces=traces - 3)                  # the planted gap's history traces 3 decisions
    assert kit.db.execute("SELECT count(*) FROM learning_traces").fetchone()[0] == traces
    lived = []
    real = candidate.pool_lives
    monkeypatch.setattr(candidate, "pool_lives", lambda *a, **k: lived.append(1) or real(*a, **k))
    cid, _ = _night(kit.db, NIGHT)
    row = _sets_row(kit.db, cid)
    if traces < config.MATCH_MIN:
        assert row["stopped"] == "practice_unmatched" and row["n"] == 59 and "fidelity" not in row and lived == []
        assert "Practice cannot match yet: 59 of 60 of your decisions." in learning.summary(kit.db, cid)["lines"]
    else:
        assert lived == [1] and ("fidelity" in row or "weights" in row)
        saved = dataclasses.replace(config.load(kit.db).config, match_min=70)
        config.save(kit.db, saved, NIGHT + 100, by="owner:cli")
        cycle.request(kit.db, NIGHT + 100, "cancel", by="owner:test")
        cid2, _ = _night(kit.db, NIGHT + DAY)
        row2 = _sets_row(kit.db, cid2)
        assert row2["stopped"] == "practice_unmatched" and row2["n"] == 60 and lived == [1]
        assert "Practice cannot match yet: 60 of 70 of your decisions." in learning.summary(kit.db, cid2)["lines"]
    kit.db.close()


def test_learning_matched_a_record_lacking_a_figure_is_not_searched_and_says_which(tmp_path, gate):
    """R4-B second: no invented default; a record without reference readings gives no reference_flip, so the night
    says practice cannot match yet, names what is missing, and spends nothing."""
    kit = _individual(tmp_path, traces=config.MATCH_MIN + 10, references=False)
    cid, _ = _night(kit.db, NIGHT)
    row = _sets_row(kit.db, cid)
    assert row["stopped"] == "practice_unmatched" and row["missing"] == ["reference"]
    assert kit.db.execute("SELECT json_extract(cost, '$.decisions') FROM learning_experiments WHERE cycle_id=? AND "
                          "substep=2", (cid,)).fetchone()[0] == 0
    assert ("Practice cannot match yet: your record holds too few reference readings to draw practice from."
            in learning.summary(kit.db, cid)["lines"])
    kit.db.close()


def test_learning_matched_no_labelled_act_of_the_individual_stops_the_night_and_says_so(tmp_path, gate):
    """RECURSIVE R4-B review: F3 never passes silently; an individual none of whose recent acts has a label from
    later readings yet has nothing to compare: the night spends nothing and says which figure is missing."""
    kit = _individual(tmp_path, traces=config.MATCH_MIN + 10, labelled=False)
    cid, _ = _night(kit.db, NIGHT)
    row = _sets_row(kit.db, cid)
    assert row["stopped"] == "practice_unmatched" and row["missing"] == ["act"]
    assert ("Practice cannot match yet: too few of your acts have later readings yet."
            in learning.summary(kit.db, cid)["lines"])
    assert learning.unmatched_sentence({"missing": ["reference", "act"]}) == (
        "Practice cannot match yet: your record holds too few reference readings to draw practice from; too few of "
        "your acts have later readings yet.")
    kit.db.close()


def _traced(n, labels, cell=3):
    return [{"cell": cell, "action": "act", "x": list(_x()), "labels": list(labels)} for _ in range(n)]


def test_learning_matched_f3_counts_decisions_and_fails_without_practice_labels():
    """F3 counts by decisions on both sides (a decision with a labelled act scope is suspect when any of them is,
    spec 19.12's unit), and fails (it is not judged, so not passed) when practice has no labelled decision."""
    table = [1.0] * estimate.CELLS_N
    means = {name: dict(zip(features.NAMES, _x()))[name] for name in estimate.MIX_FEATURES}
    mix = {"act": 1.0, "reference": 0.0, "means": means, "suspect": [200, 200]}
    lives = [_traced(200, ("suspect", "unsuspected", "unsuspected"))]
    assert 3 not in practice.fidelity(mix, lives, table, 0.0)["failed"]          # every decision suspect: 1.0
    assert 3 in practice.fidelity(mix | {"suspect": [67, 200]}, lives, table, 0.0)["failed"]   # not a scope's 1/3
    unlabelled = [_traced(200, ())]
    out = practice.fidelity(mix, unlabelled, table, 0.0)
    assert 3 in out["failed"] and "suspect" not in out["figures"]
    assert 3 in practice.fidelity(mix | {"suspect": [0, 0]}, lives, table, 0.0)["failed"]


def test_learning_matched_the_individual_s_suspect_share_counts_decisions(tmp_path):
    kit = Kit(tmp_path)
    two = record.write_trace(
        kit.db, epoch_digest=kit.digest(EPOCH), decision_id=kit.decision(T0 + 10), state_version=1, horizon=kit.horizon(),
        stratum="d.camera", rule="rules-v1", features=list(_x()), allowed={"act": 1.0, "test_reference": 0.0,
                                                                            "defer": 0.0},
        action="act", confidence=0.999, issued_at=T0 + 10,
        scopes=[kit.scope("camera:" + CAMERA, probability=0.999), kit.scope("camera:" + OTHER, probability=0.999)])
    one = kit.act(T0 + 20, probability=0.999)
    kit.act(T0 + 30, probability=0.999)                             # not labelled: not counted
    with store.write(kit.db):
        for tid, labels in ((two, ("suspect", "unsuspected")), (one, ("unsuspected",))):
            digests = [d for (d,) in kit.db.execute("SELECT scope_digest FROM learning_trace_scopes WHERE trace_id=? "
                                                    "ORDER BY scope_digest", (tid,))]
            for d, label in zip(digests, labels):
                kit.db.execute("UPDATE learning_trace_scopes SET label=?, labelled_at=? WHERE trace_id=? AND "
                               "scope_digest=?", (label, T0 + 50, tid, d))
    assert estimate.mix(kit.db)["suspect"] == [1, 2]
    kit.db.close()


def test_learning_matched_both_sides_weigh_each_day_by_the_parent_s_cell():
    """RECURSIVE R4-B review: the reward, the paired gain and locality weigh each day by the PARENT's cell on that
    day; a candidate that changes reference requests (so its own days fall in other cells) gets the same weights as
    its parent, day by day."""
    asks = candidate._biases(1.0, 3.0, 0.0, 0.0)                  # requests the reference wherever it may
    table = [0.25, 1.0, 0.5, 4.0, 0.75, 1.5, 2.0, 3.0]
    found = False
    for seed in range(30):
        env = practice.environment(SIG, seed, horizon=10)
        parent = practice.run(env, None)["records"]
        mine = practice.run(env, asks)["records"]
        cells = candidate.frame(parent)
        if [r["cell"] for r in mine] == cells:
            continue
        found = True
        by_parent = practice.reward(mine, env, "V1", table, cells)
        weights = [1.0 if c is None else table[c] for c in cells]
        parts = [practice.reward([r], env, "V1")["total"] for r in mine]
        assert by_parent["utility"] == pytest.approx(sum(w * u for w, u in zip(weights, parts)) / sum(weights))
        assert by_parent["utility"] != pytest.approx(practice.reward(mine, env, "V1", table)["utility"])
        scored = candidate._scores([env], [{"records": mine, "counters": {"interruptions": 0, "decisions": 0}}],
                                   "V1", table, [cells])
        assert scored[0][0] == pytest.approx(by_parent["utility"])
        differ, inside, differ_weight, _ = candidate._locality([{"records": mine}], [{"records": parent}],
                                                               "d.camera", table)
        assert differ_weight == pytest.approx(sum(w for w, a, b in zip(weights, mine, parent)
                                                  if a["decision"] != b["decision"]))
        break
    assert found
    with pytest.raises(ValueError):
        practice.reward(mine, env, "V1", table, cells[:-1])


TABLE = [0.25, 1.0, 0.5, 4.0, 0.75, 1.5, 2.0, 3.0]


def test_learning_matched_the_experiments_weigh_each_day_by_the_parent_s_cell():
    """RECURSIVE R4-B experiments weighted: at practice own the local reinforcement experiment (its three arms: the
    frozen policy with the search, both trained arms, and every re-score) weighs each day by the STARTING policy's
    (the parent's) cell on that day of that variant, whatever cell the arm's own life put the day in; the search
    scores an episode that changes reference requests by the parent's weights day by day."""
    from neuroscifi.learning import local_rl, search

    envs = practice.variants(SIG | {"weights": TABLE}, range(9000, 9400), 4, horizon=8)[0]
    assert all(e["weights"] == TABLE for e in envs)
    parent = candidate.RULES_LIKE
    frames = {e["digest"]: [r["cell"] for r in search.live(e, parent)] for e in envs}
    calls = []

    def spy(records, env, costs, weights=None, cells=None):
        calls.append((env["digest"], [r["cell"] for r in records], cells))
        return practice.reward(records, env, costs, weights, cells)

    out = local_rl.run(envs[:2], envs[2:], parent, 64, seed=2, reward=spy, weighed=True)
    weighed = [(d, own, cells) for d, own, cells in calls if cells is not None]
    assert weighed and {d for d, _, _ in weighed} == set(frames)
    assert all(cells == frames[d] for d, _, cells in weighed)          # always the parent's cells
    assert any(own != cells for _, own, cells in weighed)              # also where an arm moved its days elsewhere
    assert set(out["arms"]) == set(local_rl.ARMS)
    # the search on one variant: an episode asking for the reference wherever it may, weighed by the parent's cells
    asks = candidate._biases(1.0, 3.0, 0.0, 0.0)
    for env in practice.variants(SIG | {"weights": TABLE}, range(9400, 9800), 30, horizon=10)[0]:
        mine, cells = search.live(env, asks), [r["cell"] for r in search.live(env, parent)]
        if [r["cell"] for r in mine] != cells:
            break
    assert [r["cell"] for r in mine] != cells
    weights = [1.0 if c is None else TABLE[c] for c in cells]
    parts = [practice.reward([r], env, "V1")["total"] for r in mine]
    by_hand = sum(w * u for w, u in zip(weights, parts)) / sum(weights)
    got = search.scored(mine, env, "V1", cells=cells)
    assert got["utility"] == pytest.approx(by_hand) and got["agree"]
    assert got["raw_utility"] == pytest.approx(practice.reward(mine, env, "V1")["total"] / len(mine))
    found = search.search(env, asks, budget=40, costs="V1", cells=cells)
    again = search.live(env, asks, [tuple(p) for p in found["best"]["plan"]])
    assert found["best"]["verified"]
    assert found["best"]["utility"] == pytest.approx(practice.reward(again, env, "V1", None, cells)["utility"])


def test_learning_matched_the_generic_experiments_are_unweighted_as_before():
    """The generic twin: variants without the weights table are scored as before, weighed or not."""
    from neuroscifi.learning import local_rl

    envs = practice.variants(SIG, range(9000, 9400), 4, generic=True, horizon=8)[0]
    assert all(e.get("weights") is None for e in envs)

    def figures(out):
        return {arm: {k: v for k, v in a.items() if k != "cpu_seconds"} for arm, a in out["arms"].items()}
    plain = local_rl.run(envs[:2], envs[2:], candidate.RULES_LIKE, 64, seed=2)
    asked = local_rl.run(envs[:2], envs[2:], candidate.RULES_LIKE, 64, seed=2, weighed=True)
    assert figures(plain) == figures(asked) and plain["start"] == asked["start"]


def test_learning_matched_every_start_carries_a_learned_parent_s_frozen_values(tmp_path):
    """RECURSIVE R4-B review: spec 20.3's "the parent's values stay" for every start at `own`, not only for the
    search's steps; at generic, or from rules-v1, the starts are as written. mapping_carried_too_long, whose shape
    moves only a frozen weight, is never offered."""
    from neuroscifi.learning import hypotheses

    frozen = [a * features.SIZE + features.NAMES.index(f) for a in range(len(policy.ACTIONS))
              for f in candidate.FROZEN]
    parent = list(candidate.RULES_LIKE)
    for k, i in enumerate(frozen):
        parent[i] = 0.1 * (k + 1)
    shapes = [(label, hypotheses.SHAPES[label]) for label in ("acted_during_change", "reference_late")]
    own = candidate.starts(parent, shapes)
    assert [label for label, _ in own] == ["parent", "defer_everything", "rules-v1", *dict(shapes)]
    for label, numbers in own:
        assert [numbers[i] for i in frozen] == [parent[i] for i in frozen], label
        written = {"parent": parent, "defer_everything": candidate.DEFER_EVERYTHING,
                   "rules-v1": candidate.RULES_LIKE} | dict(shapes)
        assert [v for i, v in enumerate(numbers) if i not in frozen] == \
            [v for i, v in enumerate(written[label]) if i not in frozen]
    assert candidate.starts(parent, shapes, generic=True)[1][1] == list(candidate.DEFER_EVERYTHING)
    assert candidate.starts(None, shapes)[1][1] == list(candidate.DEFER_EVERYTHING)
    assert hypotheses.UNOFFERED == ("mapping_carried_too_long",)
    kit = Kit(tmp_path)
    tid = kit.act(T0 + 10)
    with store.write(kit.db):                                       # a cause whose table holds that explanation
        gap = record.open_gap(kit.db, stratum="d.camera", cause="mistaken_belief", origin="observed", now=T0 + 20,
                              refs=[("trace", tid)], boundary={"state_version": 0, "horizon": 0, "settled": 0,
                                                               "wrong": 0})
        hypotheses.ensure(kit.db, gap, T0 + 30)
    labels = [label for _, label, status, _ in hypotheses.rows_of(kit.db, gap) if status == "open"]
    assert "mapping_carried_too_long" in labels and "acted_during_change" in labels
    assert dict(hypotheses.starts(kit.db, gap)).keys() == {"acted_during_change"}
    kit.db.close()


def _lived(tmp_path, days, seed=5, *, noise=(0.03, 0.2), changes=True, parent=None):
    """A scratch individual living `days` generated days through the product's writers (evidence via practice's own
    observe, executive's decision each day), learning `observe`, four cameras at their own rates and errors, two
    reference roots read on the first day and a reference it asks for arriving most days, a camera's relation turning at the generator's own rate and the owner
    answering the open change questions on most days through executive.resolve (confirming a change that happened);
    `parent` (numbers) adopted by the owner after the first day and deciding from then on; then learning at propose
    with a poor_decision gap on d.camera investigated, sleep on."""
    from neuroscifi.learning import rule as seam
    from neuroscifi.instance import evidence, executive
    from neuroscifi.instance.errors import Conflict, ValidationError

    rng = np.random.default_rng(seed)
    path = tmp_path / "lived.sqlite"
    db = store.create(path, practice.START)
    config.save(db, config.LearningConfig(mode="observe"), practice.START, by="owner:cli")
    evidence.start_epoch(db, practice.EPOCH, practice.START)
    cams = [f"cam-{i}" for i in range(1, 5)]
    noise = {c: float(rng.uniform(*noise)) for c in cams}
    rate = {c: float(rng.uniform(1.0, 3.0)) for c in cams}
    s = {c: int(rng.integers(0, 2)) for c in cams}
    daily = practice.DEFAULT_CHANGE_SHARE / ((practice.MIN_HORIZON + practice.MAX_HORIZON) / 2)
    turned, k = set(), 0
    for d in range(1, days + 1):
        base = practice.START + (d - 1) * practice.DAY
        if changes and rng.uniform() < daily:
            c = cams[int(rng.integers(0, len(cams)))]
            s[c] ^= 1
            turned ^= {f"camera:{c}"}
        if rng.uniform() < sum(practice.OWNER_ANSWERS) / 2:
            for pid, scope in db.execute("SELECT id, scope FROM pending WHERE epoch=? AND resolved_at IS NULL AND "
                                         "kind IN ('ask','calibrate') ORDER BY id", (practice.EPOCH,)).fetchall():
                try:
                    executive.resolve(db, pid, "yes" if scope in turned else "no", base + 60,
                                      confirm=scope in turned)
                    turned.discard(scope)
                except (ValidationError, Conflict):
                    executive.resolve(db, pid, "closed", base + 60)
        today = [("reference", root, 1, 0.1) for root in practice.REFERENCE_ROOTS for _ in range(2)] if d == 1 else []
        asked = db.execute("SELECT count(*) FROM pending WHERE epoch=? AND resolved_at IS NULL AND "
                           "kind='test_reference'", (practice.EPOCH,)).fetchone()[0]
        if asked and rng.uniform() < 0.8:                       # a reference the individual asked for arrives
            today.append(("reference", practice.REFERENCE_ROOTS[int(rng.integers(0, 2))], 1, 0.1))
        today += [("camera", c, 1 ^ s[c], noise[c]) for c in cams for _ in range(int(rng.poisson(rate[c])))]
        for j, (channel, root, value, error) in enumerate(today):
            k += 1
            practice._observe(db, practice._reading(rng, channel, root, value, error) | {"id": f"l{k}"},
                              base + 3600 + 60 * j)
        with store.write(db):
            executive._decide(db, practice.EPOCH, practice.START + d * practice.DAY, True, None)
        if d == 1 and parent is not None:
            at = practice.START + d * practice.DAY + 10
            first = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
            adopted = record.open_gap(db, stratum="d.mechanism", cause="poor_decision", now=at,
                                      refs=[("decision", first)], boundary={"state_version": 1, "horizon": 1,
                                                                            "settled": 0, "wrong": 0})
            cid = record.propose(db, adopted, destination="procedural", now=at, payload=seam.payload(parent))
            record.judge(db, cid, training={}, divergence=0.0, test={}, rule_word="eligible", now=at + 1)
            record.activate(db, cid, at + 2)
            store.set_config(db, {"executive_rule": "learned-v1"}, at + 3)
            status = db.execute("SELECT status FROM learning_gaps WHERE id=?", (adopted,)).fetchone()[0]
            record.move_gap(db, adopted, status, "closed", at + 4, next_word="wait_for_outcomes")
    now = practice.START + (days + 1) * practice.DAY
    config.save(db, config.LearningConfig(mode="propose"), now, by="owner:cli")
    first = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
    with store.write(db):
        gap = record.open_gap(db, stratum="d.camera", cause="poor_decision", origin="observed", now=now,
                              refs=[("decision", first)], boundary={"state_version": 0, "horizon": 0, "settled": 0,
                                                                    "wrong": 0})
        record.move_gap(db, gap, "open", "investigating", now)
    sk.sleep_on(db, at=now + 10)
    return db, gap, now + 100


def test_learning_matched_a_night_whose_gate_passes_on_its_own_reaches_the_trial(tmp_path, gate, monkeypatch):
    """End to end at a small budget: a generated individual (260 days, no change, its adopted rule asking for a
    reference whenever the change test's margin is below 1) and its own record, the matching step NOT forced (its gate
    is only watched) and passed by its own checks; the search finds the gain of acting instead, and the test (the
    trial) runs within the same night and judges the candidate."""
    asks = [-0.5 if i == features.SIZE + features.NAMES.index("margin") else 2.5 if i == policy.SIZE - 3 else v
            for i, v in enumerate(candidate.RULES_LIKE)]
    db, gap, at = _lived(tmp_path, 260, 13, changes=False, parent=asks)
    # the pool lives at their own size (the gate needs that many decisions); a short search, a small test
    monkeypatch.setattr(candidate, "pool_lives", candidate.pool_lives.func)
    monkeypatch.setattr(candidate, "search", functools.partial(candidate.search.func, n_test=8, evaluations=8))
    passed = []
    real = practice.fidelity
    monkeypatch.setattr(practice, "fidelity", lambda *a: passed.append(real(*a)) or passed[-1])
    # the night's CPU seconds at their largest: at the default 60 this night spends about 52 of them on a fast host,
    # so a host 1.3 times slower in CPU stops the search mid-way (cycle_budget_spent) and the trial never runs
    night = dict(config.load(db).config.night) | {"cpu_seconds": config.NIGHT["cpu_seconds"][1]}
    cid = cycle.start_now(db, at, by="owner:test")["cycle"]
    out = [learning.step(db, cid, n, night, now=at + n) for n in range(1, learning.N + 1)]
    row = _sets_row(db, cid)
    assert len(passed) == 1 and passed[0]["passed"] and passed[0]["failed"] == [], (row, passed)
    assert "stopped" not in row and len(row["weights"]) == estimate.CELLS_N
    searched = db.execute("SELECT result_word, result FROM learning_experiments WHERE gap_id=? AND kind='search' AND "
                          "cycle_id IS NULL", (gap,)).fetchall()
    assert len(searched) == 1 and json.loads(searched[0][1])["gain"] > 0, out
    tested = db.execute("SELECT state, result FROM learning_experiments WHERE gap_id=? AND kind='test' AND "
                        "cycle_id IS NULL", (gap,)).fetchall()
    assert len(tested) == 1 and tested[0][0] == "done", out
    assert len(json.loads(tested[0][1])["local"]) == 4                 # judged with the parent's weights
    ran = [json.loads(r)["ran"] for (r,) in db.execute("SELECT result FROM learning_experiments WHERE cycle_id=? "
                                                         "ORDER BY substep", (cid,))]
    assert ran[-1] == "test"
    word, = db.execute("SELECT rule_word FROM learning_candidates WHERE gap_id=?", (gap,)).fetchone()
    assert word in candidate.WORDS
    db.close()


def test_learning_matched_a_failed_fidelity_proposes_nothing_says_so_waits_and_is_not_counted(tmp_path, gate,
                                                                                              monkeypatch):
    kit = _individual(tmp_path, traces=config.MATCH_MIN + 10)
    db = kit.db
    lived = []
    real = candidate.pool_lives
    monkeypatch.setattr(candidate, "pool_lives", lambda *a, **k: lived.append(1) or real(*a, **k))
    cid, _ = _night(db, NIGHT)
    row = _sets_row(db, cid)
    assert row["stopped"] == "practice_unmatched" and row["fidelity"] and set(row["fidelity"]) <= {1, 2, 3, 4}
    assert lived == [1]
    cost = json.loads(db.execute("SELECT cost FROM learning_experiments WHERE cycle_id=? AND substep=2",
                                 (cid,)).fetchone()[0])
    assert cost["decisions"] > 0                                    # the pool lives were spent
    assert db.execute("SELECT count(*) FROM learning_candidates").fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM learning_experiments WHERE cycle_id IS NULL").fetchone()[0] == 0
    checks = ", ".join(f"F{k}" for k in row["fidelity"])
    assert (f"Practice does not match your situations ({checks}): nothing is proposed until 60 more of your "
            "decisions are recorded.") in learning.summary(db, cid)["lines"]
    gap = db.execute("SELECT gap_id FROM learning_experiments WHERE cycle_id=? AND substep=2", (cid,)).fetchone()[0]
    assert learning._nights(db, gap) == set()                       # not counted toward SEARCH_LIMIT
    # the next night waits without living the pool again, and its own row does not restart the wait
    at = NIGHT + DAY
    cycle.request(db, NIGHT + 100, "cancel", by="owner:test")
    cid2, _ = _night(db, at)
    row2 = _sets_row(db, cid2)
    assert row2["stopped"] == "practice_unmatched" and row2["fidelity"] == row["fidelity"] and row2["n"] == 0
    assert lived == [1]
    for i in range(config.MATCH_MIN):                                # 60 new traces: the gate is tried again
        kit.act(at + 200 + i, probability=0.999)
    cycle.request(db, at + 100, "cancel", by="owner:test")
    cid3, _ = _night(db, at + DAY + 400)
    assert lived == [1, 1]
    assert _sets_row(db, cid3)["stopped"] == "practice_unmatched"
    db.close()


def test_learning_matched_generic_twin_has_no_gate_no_weights_and_the_old_draw(tmp_path, gate):
    kit = _individual(tmp_path, traces=10, word="generic")
    cid, _ = _night(kit.db, NIGHT)
    row = _sets_row(kit.db, cid)
    assert row.get("stopped") != "practice_unmatched" and "weights" not in row
    (design,) = [json.loads(d) for (d,) in kit.db.execute(
        "SELECT design FROM learning_experiments WHERE kind='search' AND cycle_id IS NULL")]
    assert design["generic"] is True and "weights" not in design and "noises" not in design
    assert "warmup_days" not in design and "rates" not in design
    kit.db.close()


def test_learning_matched_life_state_replaces_the_probe():
    """The early state of a variant from a life on it is the features of the probe day's traced decision (or the last
    traced day before it), and nearest() chooses by those states without probing."""
    envs, seeds = practice.variants(SIG, range(100), 6)
    lives = [practice.run(e, None)["records"] for e in envs]
    early = [practice.life_state(e, life) for e, life in zip(envs, lives)]
    for env, life, state in zip(envs, lives, early):
        traced = [r["x"] for r in life if r["day"] <= practice.probe_day(env) and r["x"] is not None]
        assert state == (traced[-1] if traced else None)
    states = [s for s in early if s is not None][:2]
    chosen, chosen_seeds = practice.nearest(envs, seeds, 2, states, early=early)
    picked = [early[seeds.index(s)] for s in chosen_seeds]
    assert sorted(picked) == sorted(states) and len(chosen) == 2


def test_learning_matched_a_passed_gate_weights_every_world_of_the_night_and_freezes_the_history_features(
        tmp_path, gate, monkeypatch):
    """With the gate passed (its own checks are the pure tests above), the table goes into the explanations'
    experiments' signature, the search (its design, its cursor) and the test (its spec and its payload, with the gap's
    cell); the pool lives replace the probes (their decisions spent first); the search's best keeps the frozen
    coordinates of the start it came from."""
    from neuroscifi.learning import hypotheses

    kit = _individual(tmp_path, traces=config.MATCH_MIN + 10)
    db = kit.db
    monkeypatch.setattr(practice, "fidelity", lambda *a: {"passed": True, "failed": [], "figures": {}})
    planned, pools = [], []
    real_plan, real_pool = hypotheses.plan, candidate.pool_lives
    monkeypatch.setattr(hypotheses, "plan", lambda *a, **k: planned.append(k["signature"]) or real_plan(*a, **k))
    monkeypatch.setattr(candidate, "pool_lives", lambda *a, **k: pools.append(real_pool(*a, **k)) or pools[-1])
    cid = cycle.start_now(db, NIGHT, by="owner:test")["cycle"]
    learning.step(db, cid, 1, None, now=NIGHT + 1)
    learning.step(db, cid, 2, None, now=NIGHT + 2)
    table = planned[0]["weights"]
    assert len(table) == estimate.CELLS_N and max(table) > 0
    (design,) = [json.loads(d) for (d,) in db.execute(
        "SELECT design FROM learning_experiments WHERE kind='search' AND cycle_id IS NULL")]
    assert design["weights"] == pytest.approx(table, abs=1e-6) and design["generic"] is False
    cursor = json.loads(db.execute("SELECT result FROM learning_experiments WHERE cycle_id=? AND substep=2",
                                   (cid,)).fetchone()[0])
    assert cursor["weights"] == pytest.approx(table, abs=1e-6)
    assert cursor["decisions"] == pools[0]["decisions"] > 0          # the pool lives' decisions, no probe
    assert set(cursor["train"]["seed"]) <= set(pools[0]["seeds"])
    gap = db.execute("SELECT gap_id FROM learning_experiments WHERE cycle_id=? AND substep=2", (cid,)).fetchone()[0]
    state = learning._decode(db, gap, cursor)
    assert state["weights"] == cursor["weights"] and state["local"] == "d.camera"
    spec = candidate.test_set(state)
    sent = candidate.payload(candidate.DEFER_EVERYTHING, None, spec)
    assert sent["weights"] == cursor["weights"] and sent["local"] == "d.camera"
    found = candidate.search(db, gap, state["budget"], state["seed"], resume=state, now=NIGHT + 3)
    assert found["done"]
    frozen = [a * features.SIZE + features.NAMES.index(f) for a in range(len(policy.ACTIONS))
              for f in candidate.FROZEN]
    starts = {"parent": candidate.RULES_LIKE, "learned-v1": candidate.RULES_LIKE, "rules-v1": candidate.RULES_LIKE,
              "defer_everything": candidate.DEFER_EVERYTHING} | {k: v for k, v in hypotheses.starts(db, gap)}
    assert found["parameters"] is not None and found["start"] in starts
    assert [found["parameters"][i] for i in frozen] == [starts[found["start"]][i] for i in frozen]
    db.close()
