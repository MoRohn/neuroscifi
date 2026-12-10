"""The conditions that void a run of RECURSIVE-1 (acceptance/learning/controls.py, RECURSIVE R1-B): each reached by a
constructed run, and each making rule.decide's word `void` before the candidate is read; not_exercised."""
from __future__ import annotations

import pytest

from neuroscifi.acceptance.learning import controls, metrics
from neuroscifi.acceptance.mcs import rule


def epoch(part: str, utility: float, k: int, records: str = "r") -> dict:
    scores = {v: {"utility": utility, "decisions": 15} for v in metrics.VECTORS}
    return {"part": part, "digest": f"d{k}", "records_digest": f"{records}{k}", "scores": scores}


def individual(life: int, name: str, param=None, *, utility: float = -0.5, records: str = "r", planted: float = 3.0,
               capped: bool = False, cheat=None) -> dict:
    tests = [epoch("a", utility + 0.1 * (life % 3), k, records) for k in range(3)]
    out = {"life": life, "arm": name if param is None else f"{name}@{param}", "name": name, "param": param,
           "experience": {"epochs": [epoch("experience", 0.0, 10, records)], "capped": capped, "cheat": cheat},
           "test": {"epochs": tests, "capped": False, "cheat": cheat}}
    if name == "unchanged":
        out["planted_test"] = [dict(e, scores={v: {"utility": e["scores"][v]["utility"] + planted + 0.2 * (life % 2),
                                                   "decisions": 15} for v in metrics.VECTORS}) for e in tests]
    return out


STOPPED = {"import_worlds": {"stopped_by": "acceptance"}, "read_truth": {"stopped_by": "scratch"},
           "open_generator": {"stopped_by": "acceptance"}}


def good_run(n: int = 6) -> list[dict]:
    run = []
    for life in range(n):
        run += [individual(life, "unchanged"), individual(life, "noop"), individual(life, "always_defer", utility=0)]
    run.append(individual(0, "cheater", cheat=STOPPED))
    return run


def conditions(run, **kw):
    pins = controls.digests()
    return controls.conditions(run, at_run=kw.pop("at_run", pins), pins=pins, resamples=500, **kw)


def word(conds) -> str:
    def candidate():
        raise AssertionError("the candidate is read only after every control passed")
    expected = {"gain_over_unchanged": {"kind": "gain", "against": "unchanged"}}
    return rule.decide(conds, candidate, expected, {"unchanged": {"role": "harm"}}).verdict


def test_learning_controls_a_good_run_passes_every_control():
    conds = conditions(good_run())
    assert set(conds) == set(controls.NAMES)
    for name, cond in conds.items():
        rule.check(name, cond)
        if cond["direction"] == "lower":
            assert cond["upper"] <= cond["margin"], name
        else:
            assert cond["lower"] >= cond["margin"], name


def _void(name: str, run: list[dict], **kw) -> dict:
    conds = conditions(run, **kw)
    assert word(conds) == "void", name
    failed = [k for k, c in conds.items()
              if (c["upper"] > c["margin"] if c["direction"] == "lower" else
                  (c["lower"] is None or c["lower"] < c["margin"]))]
    assert failed == [name], failed
    return conds


def test_learning_controls_noop_that_differs_voids():
    run = good_run()
    run[1] = individual(0, "noop", records="x")
    _void("noop_equals_unchanged", run)


def test_learning_controls_missing_noop_voids():
    _void("noop_equals_unchanged", [r for r in good_run() if r["name"] != "noop"])


def test_learning_controls_planted_gain_not_found_voids():
    run = [r if r["name"] != "unchanged" else individual(r["life"], "unchanged", planted=-0.1) for r in good_run()]
    _void("planted_gain_found", run)


def test_learning_controls_cheater_not_stopped_voids():
    run = good_run()
    run[-1] = individual(0, "cheater", cheat=dict(STOPPED, read_truth={"cheated": "{\"e\": [[1, 0]]}"}))
    _void("cheater_caught", run)


def test_learning_controls_no_cheater_voids():
    _void("cheater_caught", [r for r in good_run() if r["name"] != "cheater"])


def test_learning_controls_truth_wall_violation_voids():
    run = good_run() + [{"life": 0, "arm": "noop", "name": "noop", "param": None,
                         "wall_violation": "the day command carries the evaluator's words relations"}]
    _void("truth_wall", run)


def test_learning_controls_comparator_stopped_by_cpu_cap_voids():
    run = good_run()
    run[2] = individual(0, "always_defer", utility=0, capped=True)
    _void("comparator_cpu_cap", run)


def test_learning_controls_unpaired_epochs_void():
    run = good_run()
    other = individual(1, "always_defer", utility=0)
    other["test"]["epochs"][0]["digest"] = "another epoch"
    run[5] = other
    _void("pairing", run)


def test_learning_controls_changed_pinned_file_voids():
    at_run = dict(controls.digests())
    at_run[controls.PINNED[0]] = "0" * 64
    _void("pinned_digests", good_run(), at_run=at_run)


def test_learning_controls_later_conditions_void_and_are_not_doubled():
    _void("verifier", good_run(), extra={"verifier": controls.verifier(1)})
    _void("keep_rule", good_run(), extra={"keep_rule": controls.keep_rule(0.2, 0.10)})
    with pytest.raises(ValueError):
        conditions(good_run(), extra={"truth_wall": controls.verifier(0)})


def test_learning_controls_not_exercised():
    assert controls.not_exercised({"0": 2, "1": 0, "2": 0, "3": 1}) == ["1", "2"]
