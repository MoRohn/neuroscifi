"""The round tables and the paired difference of the encounter curriculum (acceptance/foresight/paired.py)."""
import json

import pytest

from neuroscifi.acceptance.foresight import paired


def _rec(seed, task, group, ok, *, variant="echo", role="hazard", block="practice", outcome=None, reads=None,
         calls=2, ops=3, questions=0, uncertain=0, retried=0):
    return {"record": "task", "seed": seed, "task": task, "block": block, "variant": variant,
            "checker": {"verdict": "pass" if ok else "fail"},
            "runner": {"outcome": outcome or ("verified" if ok else "failed")},
            "costs": {"model_calls": calls, "operations": ops},
            "world": {"group": group, "role": role, "reads": reads or {"list_x": 1}, "owner_questions": questions,
                      "repeats_uncertain": uncertain, "retries_after_failure": retried}}


def test_the_paired_interval_is_the_t_interval_of_the_group_sums():
    # four groups of two tasks; per-group differences of checked successes 1, 1, 0, 2 (A minus B)
    a = [_rec(0, f"t{i}", f"g{i // 2}", ok) for i, ok in enumerate([1, 1, 1, 0, 1, 0, 1, 1])]
    b = [_rec(0, f"t{i}", f"g{i // 2}", ok) for i, ok in enumerate([1, 0, 0, 0, 1, 0, 0, 0])]
    p = paired.paired(a, b)
    # by hand: sum 4 over 8 tasks = 0.5; sd of (1, 1, 0, 2) = sqrt(2/3); t(0.95, 3) = 2.353363;
    # half width = 2.353363 * 0.816497 * sqrt(4) / 8 = 0.480376
    assert (p["tasks"], p["groups"], p["a"], p["b"]) == (8, 4, 6, 2)
    assert p["difference"] == pytest.approx(0.5)
    assert (p["low"], p["high"]) == (pytest.approx(0.019624, abs=1e-5), pytest.approx(0.980376, abs=1e-5))
    assert (p["groups_better"], p["groups_worse"]) == (3, 0)
    with pytest.raises(ValueError):
        paired.paired(a, b[:-1])


def test_the_arm_figures_and_the_lookalike_reads_against_current(tmp_path):
    cur = [_rec(0, "a", "g", True, role="lookalike", reads={"list_x": 1}),
           _rec(0, "b", "g", False, role="lookalike", reads={"list_x": 2}),
           _rec(0, "c", "h", False, block="evaluation")]
    arm = [_rec(0, "a", "g", True, role="lookalike", reads={"list_x": 2, "get_x": 1}, questions=1),
           _rec(0, "b", "g", False, role="lookalike", reads={"list_x": 1}, outcome="verified", calls=4),
           _rec(0, "c", "h", True, block="evaluation", uncertain=1, retried=2, questions=1, variant="stale_mirror")]
    s = paired.summary(arm, cur)
    assert s["success"] == [2, 3] and s["unseen_evaluation"] == [1, 1] and s["lookalike"] == [1, 2]
    assert s["variants"] == {"echo": [1, 2], "stale_mirror": [1, 1]}
    assert s["false_verification"] == [1, 3] and s["uncertain_repeats"] == 1 and s["retries_after_failure"] == 2
    assert (s["owner_questions"], s["lookalike_questions"]) == (2, 1)
    assert s["lookalike_extra_reads"] == 2 - 1 and s["lookalike_tasks_with_more_reads"] == [1, 2]
    assert s["calls_per_task"] == pytest.approx(8 / 3) and s["calls_per_success"] == 4.0
    assert s["operations_per_success"] == 4.5
    for name, rs in (("current", cur), ("full", arm)):
        (tmp_path / name).mkdir()
        (tmp_path / name / "records.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rs + [{"record": "run"}]))
    assert paired.main(["--arm", f"current={tmp_path / 'current'}", "--arm", f"full={tmp_path / 'full'}",
                        "--pair", "full,current"]) == 0
