"""Practice matched to the individual's own decisions (RECURSIVE R4-B, spec 20): the generator practice-v2 (the warm-up
feeds readings and writes no decision; each camera's error from the individual's per-root figures), each day's cell
from the in-memory trace row, the tail's labels, the weights (the clip at 5, the unmatched mass) and the weighted
reward by hand, the fidelity gate (F1 to F4 each failing alone on a constructed mismatch, all passing on a matched
one), the SEARCH_ORDER freeze, `not_local` (DEFER_EVERYTHING refused against rules-v1), the child's payload (two keys
more only when matched), the night's gates (below MATCH_MIN no search, with the sentence and n; a failed gate proposes
nothing, says so, waits for MATCH_MIN new traces and is not counted toward SEARCH_LIMIT) and the generic twin (nothing
of spec 20 applies)."""
import dataclasses
import functools
import json
import sys
from pathlib import Path

import pytest

from learning_gapkit import CAMERA, DAY, OTHER, T0, Kit
from neuroscifi.learning import candidate, config, estimate, features, policy, practice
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
        assert env["design"]["warmup"] == 0 and env["warmup"] == []
    assert practice.environment(sig, 3, generic=True)["design"]["warmup"] == 0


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
        assert a["digest"] == b["digest"] and b["weights"] is None and b["warmup"] == []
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

def _lives():
    """Two lives of 40 traced days: cells 0 and 3 alike, a third acts, a tenth reference requests, every act's 20
    scopes labelled with a fifth suspect."""
    lives = []
    for life in range(2):
        records = []
        for i in range(40):
            action = "act" if i % 3 == 0 else "test_reference" if i % 10 == 1 else "defer"
            labels = (["suspect"] * 4 + ["unsuspected"] * 16) if action == "act" else []
            records.append({"day": i + 1, "decision": action, "action": action, "cell": 0 if i % 2 else 3,
                            "x": _x(gain_share=0.2, margin=0.4, readings_since=0.3), "labels": labels})
        lives.append(records)
    return lives


def _mix(lives, **over):
    traced = [r for life in lives for r in life]
    n = len(traced)
    shares = [sum(1 for r in traced if r["cell"] == k) / n for k in range(estimate.CELLS_N)]
    labels = [label for r in traced for label in r["labels"]]
    out = {"n": n, "shares": shares,
           "act": sum(r["action"] == "act" for r in traced) / n,
           "reference": sum(r["action"] == "test_reference" for r in traced) / n,
           "means": {name: sum(r["x"][features.NAMES.index(name)] for r in traced) / n
                     for name in estimate.MIX_FEATURES},
           "suspect": [10 * labels.count("suspect"), 10 * len(labels)]}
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
    assert 1 in ess["failed"] and ess["figures"]["ess"] < practice.FIDELITY_ESS * 80
    # F2: the individual acts far more often
    assert _gate(lives, base | {"act": base["act"] + 0.2})["failed"] == [2]
    assert _gate(lives, base | {"reference": base["reference"] + 0.15})["failed"] == [2]
    # F3: the individual's acts are suspect far more often
    assert _gate(lives, base | {"suspect": [4000, 8000]})["failed"] == [3]
    # F4: the individual's decisions sit at another gain_share
    span = dict((name, high - low) for name, _, low, high in features.FEATURES)["gain_share"]
    means = dict(base["means"], gain_share=base["means"]["gain_share"] + 0.2 * span)
    assert _gate(lives, base | {"means": means})["failed"] == [4]


def test_learning_matched_fidelity_f3_is_not_judged_without_labels():
    lives = [[dict(r, labels=[]) for r in life] for life in _lives()]
    assert _gate(lives, _mix(lives) | {"suspect": [0, 0]})["passed"]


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

def _individual(tmp_path, *, traces, name="individual.sqlite", word=None, references=True):
    """A planted individual with a poor_decision gap and `traces` traced acts (all confident, mechanism identified, no
    change building: a mix practice from day 1 cannot match), reference readings on two roots unless not
    `references`, sleep on."""
    kit = Kit(tmp_path, name=name)
    for name_, count in zip((CAMERA, OTHER, "cam-c"), (39, 6, 6)):
        for i in range(count):
            kit.read("camera", name_, 0 if i % 3 == 2 else 1)
    for root in ("ref-1", "ref-2") if references else ():
        for _ in range(3):
            kit.read("reference", root, 1)
    for i, name_ in enumerate((CAMERA, OTHER, "cam-c")):
        kit.wrong(T0 + 100 + i, scope="camera:" + name_, confident_errors=0.5)
    for i in range(traces):
        kit.act(T0 + 200 + i, probability=0.999)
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
    assert n < learning.MATCH_MIN
    cid, _ = _night(kit.db, NIGHT)
    row = _sets_row(kit.db, cid)
    assert row["stopped"] == "practice_unmatched" and row["n"] == n and "fidelity" not in row
    assert kit.db.execute("SELECT count(*) FROM learning_experiments WHERE cycle_id IS NULL").fetchone()[0] == 0
    assert kit.db.execute("SELECT count(*) FROM learning_candidates").fetchone()[0] == 0
    assert f"Practice cannot match yet: {n} of 200 of your decisions." in learning.summary(kit.db, cid)["lines"]
    gap = kit.db.execute("SELECT gap_id FROM learning_experiments WHERE cycle_id=? AND substep=2", (cid,)).fetchone()[0]
    assert learning._nights(kit.db, gap) == set()                   # not counted toward SEARCH_LIMIT
    kit.db.close()


def test_learning_matched_a_record_lacking_a_figure_is_not_searched_and_says_which(tmp_path, gate):
    """R4-B second: no invented default; a record without reference readings gives no reference_flip, so the night
    says practice cannot match yet, names what is missing, and spends nothing."""
    kit = _individual(tmp_path, traces=learning.MATCH_MIN + 10, references=False)
    cid, _ = _night(kit.db, NIGHT)
    row = _sets_row(kit.db, cid)
    assert row["stopped"] == "practice_unmatched" and row["missing"] == ["reference"]
    assert kit.db.execute("SELECT json_extract(cost, '$.decisions') FROM learning_experiments WHERE cycle_id=? AND "
                          "substep=2", (cid,)).fetchone()[0] == 0
    assert ("Practice cannot match yet: your record holds too few reference readings to draw practice from."
            in learning.summary(kit.db, cid)["lines"])
    kit.db.close()


def test_learning_matched_a_failed_fidelity_proposes_nothing_says_so_waits_and_is_not_counted(tmp_path, gate,
                                                                                              monkeypatch):
    kit = _individual(tmp_path, traces=learning.MATCH_MIN + 10)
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
    assert (f"Practice does not match your situations ({checks}): nothing is proposed until 200 more of your "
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
    for i in range(learning.MATCH_MIN):                              # 200 new traces: the gate is tried again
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

    kit = _individual(tmp_path, traces=learning.MATCH_MIN + 10)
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
