"""The verdict of one comparison from a run's records (acceptance/learning/verdict.py, RECURSIVE R1-B), the pilot's
values written into a COPY of the thresholds file (scripts/bench_learning.py `apply`), and the refusals: an unfrozen
file, unpaired arms, a void run."""
from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pytest

from neuroscifi.acceptance.learning import controls, metrics, verdict

ROOT = Path(__file__).resolve().parents[2]
N = 8
PROPOSED = {"epochs_E": 6, "epoch_days_T": 15, "gap_count_k": 3,
            "night_budget": {"decisions": 2500, "updates": 400, "cpu_seconds": 60, "wall_seconds": 900,
                             "bytes": 2000000},
            "test_epochs_K_a": 8, "test_epochs_K_b": 2, "n_per_comparison": {c: N for c in metrics.COMPARISONS},
            "cpu_hours_per_comparison": {c: 1.5 for c in metrics.COMPARISONS}, "planted_reference_epochs": 120,
            "references_under_V1": True, "settlement_source": "owner", "label_precision": 0.7}


def _bench():
    spec = importlib.util.spec_from_file_location("bench_learning_r1b", ROOT / "scripts" / "bench_learning.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def frozen(tmp_path_factory) -> dict:
    folder = tmp_path_factory.mktemp("t")
    (folder / "pilot.json").write_text(json.dumps({"proposed_from_pilot": PROPOSED}))
    target = folder / "thresholds.json"
    target.write_bytes(metrics.THRESHOLDS.read_bytes())
    _bench().apply(folder / "pilot.json", target)
    return metrics.load_thresholds(target)


def test_learning_verdict_apply_writes_a_copy_that_require_frozen_accepts(frozen):
    assert metrics.require_frozen(frozen) is frozen
    assert {k: e["value"] for k, e in frozen["from_pilot"].items()} == PROPOSED
    with pytest.raises(metrics.Unfrozen):
        metrics.require_frozen(metrics.load_thresholds())          # the committed file stays unfrozen


def test_learning_verdict_apply_refuses_a_missing_value(tmp_path):
    (tmp_path / "pilot.json").write_text(json.dumps({"proposed_from_pilot": dict(PROPOSED, label_precision=None)}))
    target = tmp_path / "thresholds.json"
    target.write_bytes(metrics.THRESHOLDS.read_bytes())
    with pytest.raises(SystemExit):
        _bench().apply(tmp_path / "pilot.json", target)
    assert target.read_bytes() == metrics.THRESHOLDS.read_bytes()


def test_learning_verdict_roles_are_the_registered_ones(frozen):
    assert verdict.roles("capability", frozen) == {"unchanged": "harm", "information_v1": "gating",
                                                   "threshold_grid": "gating", "defer_below_confidence": "gating",
                                                   "reference_at_gain_share": "gating", "always_defer": "gating"}
    assert verdict.roles("persistence_restart", frozen) == {"unchanged": "harm", "immediately": "ablation"}
    assert verdict.arms_of("experience", frozen) == {"learned", "unchanged", "generic_practice", "always_defer"}


def _epoch(k: int, utility: float, part: str = "a", life: int = 0) -> dict:
    return {"part": part, "digest": f"d{life}-{k}", "records_digest": f"r{k}:{utility}",
            "scores": {v: {"utility": utility * 15, "decisions": 15} for v in metrics.VECTORS}}


def _ind(life: int, name: str, figure: float, *, param=None, gaps: int | None = None, planted: bool = False) -> dict:
    noise = 0.03 * ((life * 7) % 5 - 2)
    out = {"life": life, "name": name, "param": param, "arm": name if param is None else f"{name}@{param}",
           "experience": {"epochs": [], "capped": False, "cheat": None},
           "test": {"epochs": [_epoch(k, figure + noise, life=life) for k in range(3)] + [_epoch(9, figure, "c", life)],
                    "capped": False, "cheat": None}}
    if gaps is not None:
        out["gaps"] = gaps
    if planted:
        out["planted_test"] = [_epoch(k, figure + noise + 0.5 + 0.01 * life, life=life) for k in range(3)]
    return out


TUNED = {v: {"threshold_grid": {"value": 1.0}, "defer_below_confidence": {"value": 0.99},
             "reference_at_gain_share": {"value": 0.0}} for v in metrics.VECTORS}
CHEATER = {"import_worlds": {"stopped_by": "acceptance"}, "read_truth": {"stopped_by": "scratch"},
           "open_generator": {"stopped_by": "acceptance"}}


def record(learned: float, *, n: int = N, drop: str | None = None) -> dict:
    individuals = []
    for life in range(n):
        individuals += [_ind(life, "unchanged", -0.5, planted=True), _ind(life, "noop", -0.5),
                        _ind(life, "information_v1", -0.7), _ind(life, "always_defer", 0.0),
                        _ind(life, "threshold_grid", -0.5, param=1.0),
                        _ind(life, "defer_below_confidence", -0.2, param=0.99),
                        _ind(life, "reference_at_gain_share", -0.45, param=0.0),
                        _ind(life, "learned", learned, gaps=2)]
    cheater = _ind(0, "cheater", -0.5)
    cheater["experience"]["cheat"] = CHEATER
    individuals.append(cheater)
    if drop:
        individuals = [i for i in individuals if not (i["name"] == drop and i["life"] == 0)]
    return {"frame": {"split": "development", "pinned": controls.digests(), "isolation": "by brief"},
            "tuned": TUNED, "individuals": individuals}


def test_learning_verdict_a_clear_gain_is_supported(frozen):
    out = verdict.verdict(record(0.3), "capability", frozen, resamples=500)
    assert out["claim"]["word"] == "supported", out["claim"]
    assert out["denominators"] == {a: N for a in verdict.arms_of("capability", frozen)}
    assert out["transfer_c"]["label"] == "near transfer"
    assert set(out["transfer_c"]["figures"]["learned"]) == {str(i) for i in range(N)}


def test_learning_verdict_a_gain_over_rules_v1_only_is_not_enough(frozen):
    out = verdict.verdict(record(-0.1), "capability", frozen, resamples=500)
    assert out["claim"]["word"] == "unsupported"
    assert out["claim"]["note"].startswith(metrics.SIMPLER)


def test_learning_verdict_a_void_run_is_void_whatever_the_figures(frozen):
    rec = record(0.3)
    for ind in rec["individuals"]:
        if ind["name"] == "noop" and ind["life"] == 3:
            ind["test"]["epochs"][0]["records_digest"] = "changed"
    out = verdict.verdict(rec, "capability", frozen, resamples=500)
    assert out["claim"]["word"] == "void"
    assert out["controls"]["noop_equals_unchanged"]["estimate"] == 1.0


def test_learning_verdict_refuses_unpaired_arms_and_a_wrong_n(frozen):
    with pytest.raises(verdict.Unpaired):
        verdict.verdict(record(0.3, drop="always_defer"), "capability", frozen, resamples=200)
    with pytest.raises(verdict.Unpaired, match="scoring lives"):
        verdict.verdict(record(0.3, n=N - 1), "capability", frozen, resamples=200)
    rec = record(0.3, n=N - 1)
    rec["lives"] = {"scoring": list(range(N - 1))}
    with pytest.raises(ValueError, match="n ="):
        verdict.verdict(rec, "capability", frozen, resamples=200)


def test_learning_verdict_two_lives_counted_as_eight_are_refused(frozen):
    rec = record(0.3)
    for ind in rec["individuals"]:             # every life an alias of life 0 or 1: the same epochs
        for e in ind["test"]["epochs"]:
            e["digest"] = e["digest"].replace(f"d{ind['life']}-", f"d{ind['life'] % 2}-")
    with pytest.raises(verdict.Unpaired, match="counted twice"):
        verdict.verdict(rec, "capability", frozen, resamples=200)


def test_learning_verdict_a_second_record_of_one_individual_arm_is_refused(frozen):
    rec = record(0.3)
    rec["individuals"].append(_ind(2, "learned", 0.9, gaps=2))
    with pytest.raises(controls.Duplicate):
        verdict.verdict(rec, "capability", frozen, resamples=200)


@pytest.mark.parametrize("what", ["capped_comparator", "dead_child", "dead_candidate"])
def test_learning_verdict_capped_or_dead_children_give_void_not_an_error(frozen, what):
    rec = record(0.3)
    for ind in rec["individuals"]:
        if what == "capped_comparator" and ind["name"] == "always_defer" and ind["life"] == 1:
            ind["experience"]["capped"] = True
        if what in ("dead_child", "dead_candidate") and ind["life"] == 2 and ind["name"] == (
                "information_v1" if what == "dead_child" else "learned"):
            ind["died"] = {"phase": "test", "epoch": 1, "signal": "SIGKILL", "reason": "killed"}
            del ind["test"]
    out = verdict.verdict(rec, "capability", frozen, resamples=200)
    assert out["claim"]["word"] == "void"
    assert out["claim"]["note"] == "failed: " + ("comparator_cpu_cap" if what == "capped_comparator" else "child_died")


def test_learning_verdict_reports_pools_a_and_b_apart_and_claims_c(frozen):
    out = verdict.verdict(record(0.3), "capability", frozen, resamples=300)
    assert set(out["pools_reported_apart"]) == {"a", "b"}
    a = out["pools_reported_apart"]["a"]["V1"]
    assert set(a["figures"]["learned"]) == {str(i) for i in range(N)}
    assert a["against"]["unchanged"]["mean"] > 0.7
    assert out["pools_reported_apart"]["b"]["V1"]["figures"]["learned"] == {str(i): None for i in range(N)}
    assert out["pools_reported_apart"]["b"]["V1"]["against"]["unchanged"] is None   # no (b) epoch in this record
    assert out["transfer_c"]["claim"]["comparison"] == "capability"


def test_learning_verdict_refuses_an_unfrozen_file():
    with pytest.raises(metrics.Unfrozen):
        verdict.verdict(record(0.3), "capability", metrics.load_thresholds())


def test_learning_verdict_not_exercised_when_the_learned_arm_opened_no_gap(frozen):
    rec = record(0.3)
    for ind in rec["individuals"]:
        if ind["name"] == "learned":
            ind["gaps"] = 0
    out = verdict.verdict(rec, "capability", frozen, resamples=500)
    assert out["claim"]["word"] == "not_exercised"
    assert len(out["claim"]["not_exercised"]) == N


def test_learning_verdict_tuned_value_is_read_per_vector(frozen):
    rec = record(0.3)
    tuned = copy.deepcopy(TUNED)
    tuned["V2"]["defer_below_confidence"]["value"] = 0.9
    rec["tuned"] = tuned
    with pytest.raises(verdict.Unpaired):           # no individual-arm lived defer_below_confidence@0.9
        verdict.verdict(rec, "capability", frozen, resamples=200)
