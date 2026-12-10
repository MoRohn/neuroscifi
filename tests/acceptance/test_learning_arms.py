"""The arms of RECURSIVE-1 (acceptance/learning/arms.py, RECURSIVE R1-B): the registry and its grids, the noop
control equal to the unchanged arm record for record, the wrappers doing what they say in a real child, the planted
gain better by construction, and the arms a later package registers refused."""
from __future__ import annotations

import pytest

from neuroscifi.acceptance.learning import arms, controls, driver, worlds


@pytest.fixture(scope="module")
def lives():
    return worlds.lives("development", 2)


def test_learning_arms_registry_and_grids():
    assert set(arms.GRIDS) == {name for name, a in arms.ARMS.items() if "tuned" in a}
    assert arms.NEVER in arms.GRIDS["defer_below_confidence"]          # the grid includes "never act"
    assert arms.NEVER in arms.GRIDS["reference_at_gain_share"]
    assert arms.spec("defer_below_confidence", 0.99) == {"name": "defer_below_confidence", "rule": "rules-v1",
                                                        "wrap": "defer_below", "param": 0.99, "cheat": False}
    assert arms.spec("information_v1")["rule"] == "information-v1"
    assert arms.label("threshold_grid", 1.5) == "threshold_grid@1.5" and arms.label("noop") == "noop"
    with pytest.raises(ValueError):
        arms.spec("threshold_grid", 1.25)          # a value off the grid
    with pytest.raises(ValueError):
        arms.spec("unchanged", 0.5)                # an arm without a tuned value
    with pytest.raises(ValueError):
        arms.spec("oracle")
    assert arms.LATER == {}                         # registered by RECURSIVE R3-B
    for name, night, learning in (("learned", "own", "propose"), ("generic_practice", "generic", "propose"),
                                  ("no_consolidation", "none", "observe"), ("simple_replay", "replay", "propose")):
        assert arms.spec(name)["rule"] == "learned-v1"
        assert (arms.ARMS[name]["night"], arms.ARMS[name]["learning"]) == (night, learning)
    assert set(arms.NIGHTS) == {"own", "generic", "none", "replay"}


def test_learning_arms_noop_equals_unchanged_record_for_record(lives, tmp_path):
    lf = lives[0]
    base = driver.individual(lf, "unchanged", E=2, T=15, K_a=1, folder=tmp_path / "u")
    noop = driver.individual(lf, "noop", E=2, T=15, K_a=1, folder=tmp_path / "n")
    for phase in ("experience", "test"):
        assert [e["records_digest"] for e in noop[phase]["epochs"]] == \
            [e["records_digest"] for e in base[phase]["epochs"]]
    assert noop["experience"]["tally"], "the noop wrapper ran and counted rules-v1's choices"
    assert all(was == now for by in noop["experience"]["tally"].values() for was, became in by.items()
               for now in became)
    assert controls.noop([base, noop])["estimate"] == 0.0
    changed = driver.individual(lf, "always_defer", E=2, T=15, K_a=1, folder=tmp_path / "d")
    changed["arm"] = changed["name"] = "noop"      # a "noop" that changed what it wraps
    assert controls.noop([base, changed])["estimate"] == 1.0


def test_learning_arms_wrappers_change_only_what_they_say(lives, tmp_path):
    lf = lives[0]
    defer = driver.individual(lf, "always_defer", E=2, T=15, folder=tmp_path / "d", test=False)
    never = driver.individual(lf, "defer_below_confidence", arms.NEVER, E=2, T=15, folder=tmp_path / "n",
                              test=False)
    for e in defer["experience"]["epochs"]:
        assert e["scores"]["V1"]["actions"]["defer"] == e["scores"]["V1"]["decisions"]
        assert e["scores"]["V1"]["utility"] == 0.0
    for e in never["experience"]["epochs"]:
        assert e["scores"]["V1"]["acts"] == 0
    assert all(now != "act" for by in never["experience"]["tally"].values() for became in by.values()
               for now in became)


def test_learning_arms_planted_gain_is_better_by_construction_and_found(lives, tmp_path):
    runs = [driver.individual(lf, "unchanged", E=1, T=15, K_a=2, K_b=1, folder=tmp_path / f"p{i}", planted=True)
            for i, lf in enumerate(lives)]
    for r in runs:
        assert len(r["planted_test"]) == len(r["test"]["epochs"])
        for planted, lived in zip(r["planted_test"], r["test"]["epochs"]):
            assert planted["digest"] == lived["digest"]
            for v in planted["scores"]:
                assert planted["scores"][v]["utility"] >= lived["scores"][v]["utility"]
                assert planted["scores"][v]["confidently_wrong"] == 0
    # Two lives give a bound too wide to read; the same two individual-arms, each counted as five individuals, give
    # the control a sample whose spread is theirs.
    many = [dict(r, life=10 * k + i) for k in range(5) for i, r in enumerate(runs)]
    cond = controls.planted(many, resamples=500)
    assert cond["estimate"] > 0 and cond["lower"] >= cond["margin"], cond
    flat = [dict(r, planted_test=r["test"]["epochs"]) for r in many]       # a "planted" run that changed nothing
    cond = controls.planted(flat, resamples=500)
    assert cond["lower"] < cond["margin"]
