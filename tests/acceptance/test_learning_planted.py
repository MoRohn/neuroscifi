"""The keep rule's measured errors on planted candidates (acceptance/learning/planted.py, RECURSIVE R3-B and its
review fixes): the kinds as constructed, the four draws disjoint, the exact upper bound, the power statement and the
three error figures by hand, the undetermined class kept apart, and a reduced run end to end through the product's own
candidate.test (its fresh process) and candidate.keep."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from neuroscifi.acceptance.learning import planted
from neuroscifi.learning import candidate, features, policy

SRC = Path(__file__).resolve().parents[2] / "src"


def test_learning_planted_kinds_are_constructed_as_registered():
    assert planted.CONSTRUCTED == {"null": 25, "overfit": 15, "good": 40, "harmful": 20}
    assert planted.CONSTRUCTED["null"] + planted.CONSTRUCTED["overfit"] == 40    # spec 15.8: 40 null, 15 of them fit
    rng = np.random.default_rng(0)
    n = len(policy.ACTIONS) * features.SIZE
    for _ in range(20):
        null = planted.draw_kind("null", rng)
        assert null[n:] == list(candidate.RULES_LIKE[n:]) and any(null[:n])   # the parent's biases, weights moved
        act, reference, ask, defer = (good := planted.draw_kind("good", rng))[n:]
        assert (act, reference, ask) == (2.0, 1.0, 3.0) and 1.1 <= defer <= 2.9
        assert sum(v != 0 for v in good[:n]) == 2                             # one weight on defer, one on act
        act, reference, ask, defer = planted.draw_kind("harmful", rng)[n:]
        assert max(act, reference) > ask and defer == -1.0
    with pytest.raises(ValueError):
        planted.draw_kind("oracle", rng)


def test_learning_planted_draws_are_disjoint():
    probe = set(range(planted.PROBE_BASE, planted.PROBE_BASE + planted.PROBE_LIVES))
    selection = set(range(planted.SELECTION_BASE, planted.SELECTION_BASE + planted.SELECTION_LIVES))
    reference = set(range(planted.REFERENCE_BASE, planted.REFERENCE_BASE + max(planted.STAGES)))
    assert not probe & selection and not probe & reference and not selection & reference
    assert max(reference) < 2000 and min(reference) > 5          # never the smoke's lives 0 to 5
    spec = planted.test_spec(3)
    assert len(spec["seeds"]) == candidate.TEST_VARIANTS and all(s % 2 == 1 for s in spec["seeds"])
    assert spec["generic"] is True and spec["signature"] == {} and spec["train"] == [] and spec["kept"] == []
    fit = {2 * (planted.FIT_BASE + a * planted.FIT_VARIANTS + i)
           for a in range(planted.OVERFIT_TRIES) for i in range(planted.FIT_VARIANTS)}
    assert not fit & {s for k in range(200) for s in planted.test_spec(k)["seeds"]}     # never a fitting seed


def test_learning_planted_upper_bound_and_power_by_hand():
    for n in (10, 30, 60):                              # none in n: 1 - (1 - level) ** (1 / n)
        assert planted.upper_bound(0, n) == pytest.approx(1 - 0.05 ** (1 / n), abs=1e-8)
    assert planted.upper_bound(0, 30) == pytest.approx(0.0950, abs=5e-5)
    p = planted.upper_bound(1, 10)                      # P(X <= 1 | p) = (1 - p)^10 + 10 p (1 - p)^9 = 0.05 there
    assert (1 - p) ** 10 + 10 * p * (1 - p) ** 9 == pytest.approx(0.05, abs=1e-8)
    assert 0.3941 < p < 0.3942
    assert planted.upper_bound(5, 5) == 1.0 and planted.upper_bound(0, 0) == 1.0
    pw = planted.power()
    n, k = pw["n"], pw["k_most"]
    assert planted.upper_bound(k, n) < 0.10 <= planted.upper_bound(k + 1, n)
    assert planted._binomial_cdf(k, n, 0.05) == pytest.approx(pw["power"], abs=1e-4) and pw["power"] >= 0.8
    assert 150 <= n <= 260                              # about 200 for 80 % (the review's figure)
    smaller = planted.power(most=n - 1)
    assert smaller["n"] is None


def test_learning_planted_classes_and_errors_by_hand():
    tol = 0.05
    assert planted.truth_class({"gain": 0.2, "se": 0.05}, tol) == "good"            # 0.102 .. 0.298
    assert planted.truth_class({"gain": 0.08, "se": 0.02}, tol) == "undetermined"   # 0.0408 holds the line
    assert planted.truth_class({"gain": 0.0, "se": 0.02}, tol) == "null"
    assert planted.truth_class({"gain": -0.3, "se": 0.1}, tol) == "harmful"
    assert planted.truth_class({"gain": -0.06, "se": 0.0}, tol) == "harmful"
    rows = ([{"word": "eligible", "class": "good"}] * 8 + [{"word": "rejected", "class": "good"}] * 2 +
            [{"word": "abstained", "class": "good"}] +
            [{"word": "eligible", "class": "null"}] + [{"word": "rejected", "class": "null"}] * 9 +
            [{"word": "rejected", "class": "harmful"}] * 4 + [{"word": "eligible", "class": "undetermined"}] * 3)
    out = planted.errors(rows, bound=0.10)
    assert out["classes"] == {"good": 11, "null": 10, "harmful": 4, "undetermined": 3}
    fa = out["false_acceptance"]
    assert (fa["k"], fa["n"]) == (1, 14) and fa["upper"] == pytest.approx(planted.upper_bound(1, 14))
    assert fa["over_bound"] is True                         # the undetermined three are not counted
    assert out["false_rejection"] == {"k": 2, "n": 11, "share": 2 / 11}
    assert out["abstention"] == {"k": 1, "n": 28, "share": 1 / 28}
    assert out["control"]["upper"] == fa["upper"] and out["control"]["margin"] == 0.10
    said = planted.reading({"errors": out, "power": planted.power(), "rows": rows})
    floor = 1 - 0.05 ** (1 / 14)                            # 0 of 14 accepted: (1 - p)^14 = 0.05
    assert f"even 0 accepted would give an upper bound of {floor:.3f}" in said and "could not have shown" in said
    assert "rate is UNKNOWN" in said and "3 of the 3 undetermined candidates were made eligible" in said
    many = planted.errors([{"word": "eligible", "class": "null"}] * 9 + [{"word": "rejected", "class": "null"}] * 11)
    assert "shown too loose" in planted.reading({"errors": many, "power": planted.power(), "rows": []})
    few = planted.errors([{"word": "rejected", "class": "null"}] * 60)
    assert "shown within the limit" in planted.reading({"errors": few, "power": planted.power(), "rows": []})


def test_learning_planted_gain_behaviour_and_difference():
    mine = [{"decisions": 10, "utility": 5.0, "actions": ["act", "defer"]},
            {"decisions": 20, "utility": 0.0, "actions": ["act", "act"]}]
    parent = [{"decisions": 10, "utility": 3.0, "actions": ["act", "act"]},
              {"decisions": 20, "utility": 2.0, "actions": ["act", "act"]}]
    g = planted.gain(mine, parent)
    assert g["gain"] == pytest.approx(0.05) and g["epochs"] == 2 and g["se"] == pytest.approx(0.15)
    assert planted.differs(mine, parent) == 0.25 and planted.differs(parent, parent) == 0.0
    assert planted.behaviour(mine) != planted.behaviour(parent) == planted.behaviour([dict(e) for e in parent])


def test_learning_planted_fit_reads_the_scores_of_candidate_episodes():
    # candidate._episodes returns (scores, lives) since spec v1 L2; an overfit try sums the scores' utilities only
    a, b = planted.fit(1, 0), planted.fit(1, 0)
    assert a == b                                       # the same try twice: the same result
    assert isinstance(a["fit_gain"], float) and np.isfinite(a["fit_gain"]) and isinstance(a["merely_defers"], bool)
    assert len(a["params"]) == len(candidate.RULES_LIKE) and list(policy.check(a["params"])) == a["params"]


REDUCED = """
import json, sys
from pathlib import Path
from neuroscifi.acceptance.learning import planted
planted.CONSTRUCTED = {"null": 1, "overfit": 1, "good": 1, "harmful": 1}
planted.OVERFIT_TRIES, planted.PROBE_LIVES, planted.SELECTION_LIVES, planted.EPOCHS_PER_LIFE = 2, 1, 1, 2
out = planted.run(workers=2, seed=0, root=Path(sys.argv[1]), stages=(1, 2))
Path(sys.argv[2]).write_text(json.dumps(out))
"""


def test_learning_planted_reduced_run_end_to_end(tmp_path):
    # in its own process: the worker pool's resource tracker ends with it, never a child left beside other tests
    root, record = tmp_path / "r", tmp_path / "out.json"
    ran = subprocess.run([sys.executable, "-c", REDUCED, str(root), str(record)], capture_output=True, text=True,
                         env=os.environ | {"PYTHONPATH": str(SRC)}, timeout=900)
    assert ran.returncode == 0, ran.stderr[-2000:]
    out = json.loads(record.read_text())
    assert out["split"] == "development" and out["tolerance"] == candidate.KEEP_MIN_GAIN
    rows = out["rows"]
    assert rows and {r["kind"] for r in rows} <= set(planted.CONSTRUCTED)
    for kind in ("null", "good", "harmful"):           # a kind gets only what its draws made distinct, counted
        mine = out["by_kind"][kind]
        assert mine["n"] <= 1 and 0 < mine["draws"] <= planted.BUILD_TRIES + 4
    assert all(r["word"] in ("eligible", "rejected", "abstained") and r["failed"] is None for r in rows)
    assert len({r["behaviour"] for r in rows}) == len(rows)                 # every planted one a new behaviour
    for r in rows:
        assert r["epochs"] in (2, 4)                                        # one or two reference stages
        assert r["class"] == planted.truth_class(r, out["tolerance"])
        if r["kind"] == "null":
            assert 0 < r["probe_differs"] <= planted.NULL_MOST
    tries = out["overfit_tries"]
    assert tries["tries"] == len(tries["rows"]) <= 2
    for t in tries["rows"]:
        if t["kept"]:                                   # fitted on practice and NOT better on the selection draw
            assert t["fit_gain"] >= planted.FIT_MIN_GAIN and t["selection_gain"] < candidate.KEEP_MIN_GAIN
    e = out["errors"]
    assert e["false_acceptance"]["n"] + e["false_rejection"]["n"] + e["classes"]["undetermined"] == len(rows)
    assert out["power"]["n"] and out["distinct_behaviours"] == len({r["reference_behaviour"] for r in rows})
    assert not [p for p in root.iterdir() if p.name.startswith(("pl-", "learning-scratch-"))]
