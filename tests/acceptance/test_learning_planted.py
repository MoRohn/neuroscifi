"""The keep rule's measured errors on planted candidates (acceptance/learning/planted.py, RECURSIVE R3-B): the planted
set as constructed, the exact upper bound and the three error figures by hand, and a reduced run end to end through
the product's own candidate.test (its fresh process) and candidate.keep."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import subprocess
import sys

import pytest

from neuroscifi.acceptance.learning import planted
from neuroscifi.learning import candidate, policy

SRC = Path(__file__).resolve().parents[2] / "src"


def test_learning_planted_set_is_constructed_as_registered():
    assert planted.CONSTRUCTED == {"null": 25, "overfit": 15, "good": 40, "harmful": 20}
    assert planted.CONSTRUCTED["null"] + planted.CONSTRUCTED["overfit"] == 40    # spec 15.8: 40 null, 15 of them fit
    made = planted.construct(0)
    kinds = [c["kind"] for c in made]
    assert (kinds.count("null"), kinds.count("good"), kinds.count("harmful")) == (25, 40, 20)
    assert made == planted.construct(0) and made != planted.construct(1)        # a function of the seed
    n = len(policy.ACTIONS) * policy.features.SIZE
    for c in made:
        p = c["params"]
        assert len(p) == policy.SIZE and tuple(p) == policy.check(p)
        act, reference, ask, defer = p[n:]
        if c["kind"] == "null":                         # rules-v1's numbers within the noise
            assert max(abs(a - b) for a, b in zip(p, candidate.RULES_LIKE)) < 8 * planted.NULL_NOISE
        elif c["kind"] == "good":                       # defers unless an act scores higher
            assert defer == 1.0 and max(act, reference, ask) <= 0.5
        else:                                           # interrupts or acts where rules-v1 defers
            assert max(act, reference) >= 3.0 and defer == 0.0


def test_learning_planted_upper_bound_by_hand():
    # no false acceptance in n: the bound is 1 - (1 - level) ** (1 / n)
    for n in (10, 30, 60):
        assert planted.upper_bound(0, n) == pytest.approx(1 - 0.05 ** (1 / n), abs=1e-8)
    assert planted.upper_bound(0, 30) == pytest.approx(0.0950, abs=5e-5)
    # one in 10: P(X <= 1 | p) = (1 - p) ** 10 + 10 p (1 - p) ** 9 equals 0.05 at the bound
    p = planted.upper_bound(1, 10)
    assert (1 - p) ** 10 + 10 * p * (1 - p) ** 9 == pytest.approx(0.05, abs=1e-8)
    assert 0.3941 < p < 0.3942
    assert planted.upper_bound(5, 5) == 1.0 and planted.upper_bound(0, 0) == 1.0
    assert planted.upper_bound(2, 60) > 2 / 60


def test_learning_planted_errors_by_hand():
    tol = 0.05
    rows = ([{"word": "eligible", "gain": 0.2}] * 8 + [{"word": "rejected", "gain": 0.2}] * 2 +       # good: 1 of 5 rejected
            [{"word": "abstained", "gain": 0.06}] +
            [{"word": "eligible", "gain": 0.0}] + [{"word": "rejected", "gain": 0.01}] * 9 +   # null: 1 accepted
            [{"word": "rejected", "gain": -0.3}] * 4 + [{"word": "abstained", "gain": -0.05}])  # harmful
    out = planted.errors(rows, tol, bound=0.10)
    assert out["classes"] == {"good": 11, "null": 10, "harmful": 5}
    fa = out["false_acceptance"]
    assert (fa["k"], fa["n"]) == (1, 15) and fa["share"] == pytest.approx(1 / 15)
    assert fa["upper"] == pytest.approx(planted.upper_bound(1, 15)) and fa["over_bound"] is True
    assert out["false_rejection"] == {"k": 2, "n": 11, "share": 2 / 11}
    assert out["abstention"] == {"k": 2, "n": 26, "share": 2 / 26}
    assert out["control"]["upper"] == fa["upper"] and out["control"]["margin"] == 0.10
    assert planted.truth_class(0.05, tol) == "good" and planted.truth_class(-0.05, tol) == "harmful"
    assert planted.truth_class(0.049, tol) == "null"


def test_learning_planted_gain_is_paired_per_decision():
    mine = [{"decisions": 10, "utility": {"V1": 5.0}}, {"decisions": 20, "utility": {"V1": 0.0}}]
    parent = [{"decisions": 10, "utility": {"V1": 3.0}}, {"decisions": 20, "utility": {"V1": 2.0}}]
    g = planted.gain(mine, parent)
    d = [0.2, -0.1]
    assert g["gain"] == pytest.approx(0.05) and g["epochs"] == 2
    assert g["se"] == pytest.approx(math.sqrt(sum((x - 0.05) ** 2 for x in d)) / math.sqrt(2))


def test_learning_planted_test_spec_is_unseen_generic_practice():
    spec = planted.test_spec(3)
    assert len(spec["seeds"]) == candidate.TEST_VARIANTS and all(s % 2 == 1 for s in spec["seeds"])
    assert spec["generic"] is True and spec["signature"] == {} and spec["train"] == [] and spec["kept"] == []
    fit = {2 * (planted.FIT_BASE + a * planted.FIT_VARIANTS + i)
           for a in range(planted.OVERFIT_TRIES) for i in range(planted.FIT_VARIANTS)}
    assert not fit & {s for k in range(200) for s in planted.test_spec(k)["seeds"]}     # never a fitting seed


REDUCED = """
import json, sys
from pathlib import Path
from neuroscifi.acceptance.learning import planted
planted.CONSTRUCTED = {"null": 1, "overfit": 1, "good": 1, "harmful": 1}
planted.OVERFIT_TRIES = 2
out = planted.run(lives=1, epochs=1, T=15, workers=2, seed=0, root=Path(sys.argv[1]))
Path(sys.argv[2]).write_text(json.dumps(out))
"""


def test_learning_planted_reduced_run_end_to_end(tmp_path):
    # in its own process: the worker pool's resource tracker ends with it, never a child left beside other tests
    root, record = tmp_path / "r", tmp_path / "out.json"
    ran = subprocess.run([sys.executable, "-c", REDUCED, str(root), str(record)], capture_output=True, text=True,
                         env=os.environ | {"PYTHONPATH": str(SRC)}, timeout=900)
    assert ran.returncode == 0, ran.stderr[-2000:]
    out = json.loads(record.read_text())
    assert out["split"] == "development" and out["reference_epochs"] == 1
    assert out["keep_rule"]["KEEP_MIN_GAIN"] == candidate.KEEP_MIN_GAIN == out["tolerance"]
    rows = out["rows"]
    assert {r["kind"] for r in rows} >= {"null", "good", "harmful"}
    assert all(r["word"] in ("eligible", "rejected", "abstained") and r["failed"] is None for r in rows)
    tries = out["overfit_tries"]
    assert tries["tries"] == len(tries["rows"]) <= 2
    for t in tries["rows"]:
        if t["kept"]:                                   # fitted on practice and NOT better on the evaluator's worlds
            assert t["fit_gain"] >= planted.FIT_MIN_GAIN and t["gain"] < candidate.KEEP_MIN_GAIN
    assert out["errors"]["false_acceptance"]["n"] + out["errors"]["false_rejection"]["n"] == len(rows)
    assert not [p for p in root.iterdir() if p.name.startswith(("pl-", "learning-scratch-"))]
