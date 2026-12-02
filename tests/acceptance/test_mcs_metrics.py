"""The metrics of the M1 look (acceptance/mcs/metrics.py), the conditions built from them (controls.outcome_conditions,
famh), the leak audit's evidence file (scripts/bench_mcs_streams.py audit) and the power arithmetic
(scripts/bench_mcs_power.py). Each condition is shown met on equal arms and failed on a planted harm."""
import importlib.util
import math
from pathlib import Path

import pytest

from neuroscifi.acceptance.mcs import controls, metrics, rule, stats, thresholds
from neuroscifi.acceptance.mcs.worlds import controls as world_controls
from neuroscifi.acceptance.mcs.worlds import draws

ROOT = Path(__file__).resolve().parents[2]


def script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def mixed():
    return draws.development("B-mixed", 4, horizon=30)


# ---- the primary outcome -------------------------------------------------------------------------------------------

def test_the_truth_has_no_excess_loss_and_a_constant_has_the_kl(mixed):
    theta = draws.true_probabilities(mixed)
    assert metrics.loss(mixed, theta, horizon=30) == pytest.approx(0.0, abs=1e-15)
    picked = metrics._selected(mixed, horizon=30)
    want = math.fsum(world_controls.excess(theta[i], 0.5) for i in picked) / len(picked)
    assert metrics.loss(mixed, [0.5] * len(theta), horizon=30) == want
    assert want == pytest.approx(stats.excess_log_loss([theta[i] for i in picked], [0.5] * len(picked)))
    assert metrics.clipped(mixed, [0.0] * len(theta), horizon=30) == len(picked)


def test_only_scored_readings_count(mixed):
    scored = draws.scored(mixed)
    picked = set(metrics._selected(mixed, horizon=30))
    assert picked == {i for i, s in enumerate(scored) if s}


# ---- the downstream metrics on a planted run --------------------------------------------------------------------

def planted_run(world, *, alarm_at=None, right_from=None, root=None):
    """A run whose probes say the scope's relation is right from `right_from` and whose alarm names it at
    `alarm_at`."""
    cycles = []
    for c in range(1, world.horizon + 1):
        probes = {}
        if right_from is not None and c >= right_from:
            truth = world.truth["relations"][root][c - 1]
            probes[f"camera:{root}"] = [0.99, True, 0.9 if truth else 0.1]
        cycles.append({"probes": probes, "alarm": [c == alarm_at, f"camera:{root}" if c == alarm_at else None]})
    return {"cycles": cycles, "questions": {}}


def test_detection_delay_counts_readings_to_the_alarm_and_caps_a_miss():
    w = draws.development("B-abrupt", 1)
    change = next(c for c in draws.change_points(w, ("abrupt",)) if c["root"] in metrics.scopes(w))
    through = metrics._counts_through(w)
    late = next(c for c in range(change["cycle"], 101) if through[change["root"]][c] - change["reading"] >= 1)
    total, n = metrics.detection(w, planted_run(w, alarm_at=late, root=change["root"]))
    missed, _ = metrics.detection(w, planted_run(w, root=change["root"]))
    assert n == len(metrics._abrupt(w, 100)) and missed == metrics.CAP["DD"] * n
    assert total == missed - metrics.CAP["DD"] + min(through[change["root"]][late] - change["reading"],
                                                     metrics.CAP["DD"])


def test_recovery_and_retention_follow_the_probes():
    w = draws.development("B-abrupt", 1)
    change = next(c for c in draws.change_points(w, ("abrupt",)) if c["root"] in metrics.scopes(w))
    never = planted_run(w, root=change["root"])
    always = planted_run(w, right_from=1, root=change["root"])
    assert metrics.recovery(w, always)[0] < metrics.recovery(w, never)[0]
    assert metrics.retention(w, never) == (0.0, 0.0)
    right, mastered = metrics.retention(w, always)
    assert mastered > 0 and right == mastered
    wrong, probes = metrics.confidently_wrong(w, always)
    assert wrong == 0 and probes > 0


def test_a_change_question_with_no_true_change_is_a_false_alarm(mixed):
    run = {"cycles": [], "questions": {"1": {"kind": "calibrate", "scope": "mechanism", "change": True, "opened": 5},
                                       "2": {"kind": "test_reference", "scope": "mechanism", "change": False,
                                             "opened": 6}}}
    false, thousands = metrics.false_alarms(mixed, run, horizon=30)
    assert false == 1.0 and thousands > 0
    assert metrics.questions(run, horizon=30) == pytest.approx(2 * 100 / 30)


# ---- conditions: met on equal arms, failed on a planted harm ------------------------------------------------------

FAMILIES = ("B-mixed", "B-sparse", "B-correct", "B-homogeneous", *draws.SMALL_FAMILIES)


class Given(controls.Figures):
    """Figures whose per-instance metrics are given."""

    def __init__(self, figures):
        super().__init__({i: None for i in figures["C1"]}, {})
        self.figures = figures

    def of(self, arm, iid):
        return self.figures[arm][iid]


def figures(seed=0):
    out = {}
    for family in FAMILIES:
        for i in range(10):
            x = 0.05 + 0.001 * ((i * 7 + seed) % 5)
            out[f"{family}/{i}"] = {"loss": {"100": x}, "late": x, "stream": x, "calibration": x / 10,
                                    "persistence": x, "Q": 2.0 + i % 3, "FA": (1.0 + i % 2, 0.5), "DD": (20.0, 2.0),
                                    "REC": (40.0, 2.0), "CW": (3.0, 1.0), "R1": (8.0, 10.0)}
    return out


DATA = {"fixed": dict(thresholds.FIXED)}


def test_equal_arms_meet_every_outcome_condition():
    base = figures()
    found = controls.outcome_conditions(Given({"C1": base, "P1": base}), "P1", DATA)
    for name, cond in found.items():
        checked = rule.check(name, cond)
        assert cond["margin"] == thresholds.margin_for(DATA, name, cond["kind"])
        if cond["kind"] == "non_inferiority":
            assert checked["lower"] > -cond["margin"], name
        else:
            assert cond["estimate"] == 0.0, name


@pytest.mark.parametrize("name,field,families,harm", [
    ("SP", "loss", ("B-sparse",), 0.01), ("MC", "loss", ("B-correct",), 0.01), ("T", "late", ("B-mixed",), 0.01),
    ("MIS", "loss", draws.SMALL_FAMILIES, 0.02), ("HOM", "loss", ("B-homogeneous",), 0.01),
    ("SW", "stream", ("B-mixed",), 0.01), ("CAL", "calibration", ("B-mixed",), 0.01),
    ("P", "persistence", ("B-mixed",), 0.01), ("Q", "Q", ("B-mixed", "B-sparse"), 3.0),
])
def test_a_planted_loss_fails_its_condition(name, field, families, harm):
    base, bad = figures(), figures()
    for iid, m in bad.items():
        if iid.split("/")[0] in families:
            if field == "loss":
                m["loss"] = {"100": m["loss"]["100"] + harm}
            else:
                m[field] = m[field] + harm
    cond = controls.outcome_conditions(Given({"C1": base, "P1": bad}), "P1", DATA)[name]
    assert cond["upper"] < -cond["margin"], (name, cond)


@pytest.mark.parametrize("code,families,worse", [
    ("FA", ("B-mixed", "B-sparse"), lambda p: (p[0] + 5.0, p[1])), ("DD", ("B-mixed",), lambda p: (p[0] + 40.0, p[1])),
    ("REC", ("B-mixed",), lambda p: (p[0] + 60.0, p[1])), ("CW", ("B-mixed", "B-sparse"), lambda p: (p[0] + 9.0, p[1])),
    ("R1", ("B-mixed", "B-sparse"), lambda p: (p[0] - 4.0, p[1])),
])
def test_a_planted_rate_fails_its_condition(code, families, worse):
    base, bad = figures(), figures()
    for iid, m in bad.items():
        if iid.split("/")[0] in families:
            m[code] = worse(m[code])
    cond = controls.outcome_conditions(Given({"C1": base, "P1": bad}), "P1", DATA)[code]
    assert cond["upper"] < -cond["margin"], (code, cond)


def test_famh_counts_a_harmed_family_and_nothing_else():
    base, bad = figures(), figures()
    assert controls.famh(Given({"C1": base, "P1": base}), "P1", "C1", 0.01)["estimate"] == 0.0
    for i in range(10):
        bad[f"B-burst/{i}"]["loss"] = {"100": bad[f"B-burst/{i}"]["loss"]["100"] + 0.05}
    assert controls.famh(Given({"C1": base, "P1": bad}), "P1", "C1", 0.01)["estimate"] == 1.0


# ---- the leak audit's evidence file and the power arithmetic ---------------------------------------------------------

def test_the_audit_file_follows_from_its_sets_and_recounts_when_the_rule_asks():
    streams = script("bench_mcs_streams")
    alarm = {"level": "scope", "label": "noise", "predictor": "centroid", "skill": 0.3, "tolerance": 0.2}

    def fake(alarmed):
        return lambda job: {"name": f"audit-{job[0]:02d}", "set_digest": "0" * 64, "scope_tested": True,
                            "alarms": [dict(alarm, label=f"l{job[0]}")] if job[0] in alarmed else []}

    class Pool:                                     # in-process: the fake is not picklable, and nothing is drawn
        def __init__(self, workers):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def map(self, fn, jobs):
            return [fn(j) for j in jobs]

    streams.ProcessPoolExecutor = Pool
    one = streams.audit_file("M1-L1", 40, 40, {"x": "1" * 64}, 1, one=fake({3}))
    assert one["totals"] == {"alarms": 1, "untestable": 0, "repeated": False, "z": 4, "recount_alarms": None,
                             "recount_untestable": None}
    assert [s["name"] for s in one["counts"][0]["sets"]] == [f"audit-{k:02d}" for k in range(100)]
    two = streams.audit_file("M1-L1", 40, 40, {"x": "1" * 64}, 1, one=fake({3, 7, 104}))
    assert [c["first"] for c in two["counts"]] == [0, 100] and [c["z"] for c in two["counts"]] == [4, 5]
    assert two["totals"]["recount_alarms"] == 1 and two["totals"]["z"] == 5
    assert set(two) == set(thresholds.LEAK_KEYS) and set(two["counts"][0]) == set(thresholds.COUNT_KEYS)
    assert set(two["counts"][0]["sets"][0]) == set(thresholds.SET_KEYS)
    assert two["sizes"] == {"B-mixed": 40, "B-sparse": 40, "B-correct": 120, "B-homogeneous": 20, "small": 10}


def test_develop_refuses_any_split_but_development_and_selection():
    streams = script("bench_mcs_streams")
    assert streams.SPLITS == ("development", "selection")
    with pytest.raises(SystemExit):
        streams.main(["develop", "--split", "confirmation", "--out", "/nonexistent/x"])


def test_the_power_arithmetic_is_the_plans():
    power = script("bench_mcs_power")
    got = power.n_needed({"C1": 0.033, "C3": 0.024, "P2": 0.02, "W": 0.025, "P1": 0.02}, 0.01, 400)
    assert got["per_comparator"]["C1"] == 90 and got["per_comparator"]["W"] == 110 and got["n_M"] == 110
    ones = dict.fromkeys(draws.FAMILIES, 1.0)
    assert power.look_seconds(40, ones, 1) == 40 + 40 + 230
    assert power.look_seconds(40, {**ones, "B-informative": 11.0}, 1) == 40 + 40 + 230 + 10 * 10   # its own time
    assert sum(power.RUNS.values()) == 2 * 9 + 4 and power.RUNS["C1"] == 2 and power.RUNS["M1"] == 1
    # each arm at its own time in the family; an arm not timed there at the slowest one timed there
    assert power.instance_seconds({"C1": 1.0, "P1": 3.0}) == 2 * 1.0 + 2 * 3.0 + 3.0 * (sum(power.RUNS.values()) - 4)
    assert power.cap(dict.fromkeys(draws.FAMILIES, 1e6)) is None
    assert power.cap(dict.fromkeys(draws.FAMILIES, 1.0)) == 400
    with pytest.raises(ValueError, match="B-action"):
        power.look_seconds(40, {f: 1.0 for f in draws.FAMILIES if f != "B-action"})
