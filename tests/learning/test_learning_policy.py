"""learning/policy.py: sixty numbers, scores W x + b, a greedy choice with a fixed tie order among the allowed actions,
canonical text and digest, the zero policy and the threshold rule; pure arithmetic."""
import ast
import math
from pathlib import Path

import numpy as np
import pytest

from neuroscifi.learning import features, policy

SOURCE = Path(policy.__file__)


def _random(rng, scale=1.0):
    return tuple(float(v) for v in rng.normal(0, scale, size=policy.SIZE))


def _vector(rng):
    lows = np.array([f[2] for f in features.FEATURES])
    highs = np.array([f[3] for f in features.FEATURES])
    return tuple(float(v) for v in rng.uniform(lows, highs))


def test_a_policy_is_sixty_finite_numbers():
    assert policy.SIZE == 4 * 14 + 4 == 60
    assert policy.check(list(range(60))) == tuple(float(i) for i in range(60))
    for bad in ([0.0] * 59, [0.0] * 61, "0" * 60, {i: 0 for i in range(60)}, [0.0] * 59 + [math.nan],
                [0.0] * 59 + [math.inf], [0.0] * 59 + [True], [0.0] * 59 + ["1"]):
        with pytest.raises(ValueError):
            policy.check(bad)


def test_the_module_imports_nothing_that_reaches_the_world():
    found = set()
    for node in ast.walk(ast.parse(SOURCE.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            found.add("." * node.level + (node.module or "").split(".")[0])
    assert found <= {"__future__", "hashlib", "json", "math", "collections", "."}
    assert found & {"sqlite3", "time", "random", "os"} == set()


def test_scores_are_the_weights_times_the_features_plus_the_bias():
    rng = np.random.default_rng(11)
    for _ in range(200):
        p, x = _random(rng), _vector(rng)
        w = np.array(p[:56]).reshape(4, 14)
        expected = w @ np.array(x) + np.array(p[56:])
        got = policy.scores(p, x)
        assert list(got) == list(policy.ACTIONS)
        assert np.allclose([got[a] for a in policy.ACTIONS], expected, rtol=0, atol=1e-9)
        named = dict(zip(features.NAMES, x))
        assert policy.scores(p, named) == got
        for action in policy.ACTIONS:
            parts = policy.contributions(p, x, action)
            assert [abs(v) for _, v in parts] == sorted((abs(v) for _, v in parts), reverse=True)
            assert sum(v for _, v in parts) + p[56 + policy.ACTIONS.index(action)] == pytest.approx(got[action])


def test_the_choice_is_the_best_allowed_action_and_ties_go_by_the_fixed_order():
    rng = np.random.default_rng(13)
    subsets = [s for s in ({"act", "defer"}, {"act", "test_reference", "defer"}, {"test_reference", "defer"},
                           {"ask", "act", "defer"}, {"test_reference", "ask", "defer"}, set(policy.ACTIONS))]
    for _ in range(500):
        p, x = _random(rng), _vector(rng)
        s = policy.scores(p, x)
        for allowed in subsets:
            chosen = policy.choose(p, x, allowed)
            assert chosen in allowed and s[chosen] == max(s[a] for a in allowed)
            assert policy.choose(p, x, sorted(allowed, reverse=True)) == chosen      # the order given is no matter
    x = _vector(rng)
    for allowed in subsets:
        assert policy.choose(policy.zero(), x, allowed) == next(a for a in policy.TIE_ORDER if a in allowed)
    for bad in (set(), {"observe"}, {"act", "calibrate"}):
        with pytest.raises(ValueError):
            policy.choose(policy.zero(), x, bad)
    with pytest.raises(ValueError):
        policy.scores(policy.zero(), x[:-1])
    with pytest.raises(ValueError):
        policy.scores(policy.zero(), dict(zip(features.NAMES[:-1], x)))


def test_the_text_and_the_digest_are_canonical():
    rng = np.random.default_rng(17)
    for _ in range(100):
        p = _random(rng, 10.0)
        text = policy.serialise(p)
        assert policy.parse(text) == p and policy.serialise(policy.parse(text)) == text
        assert policy.digest(p) == policy.digest(list(p)) and len(policy.digest(p)) == 64
        q = list(p)
        q[int(rng.integers(0, 60))] += 1e-9
        assert policy.digest(q) != policy.digest(p)
    assert policy.serialise([1] * 60) == policy.serialise([1.0] * 60)
    for bad in ("", "[1,2]", "{}", "not json", '["a"]'):
        with pytest.raises(ValueError):
            policy.parse(bad)


def test_the_threshold_rule_chooses_by_one_feature():
    rng = np.random.default_rng(19)
    p = policy.threshold("margin", 1.5, above="test_reference", below="act")
    i = features.NAMES.index("margin")
    for _ in range(200):
        x = list(_vector(rng))
        allowed = ("act", "test_reference", "defer")
        expected = "test_reference" if x[i] > 1.5 else "act"
        assert policy.choose(p, x, allowed) == expected
        assert policy.choose(p, x, ("defer", "ask")) in ("defer", "ask")      # both NEVER: the tie order
    x = list(_vector(rng))
    x[i] = 1.5
    assert policy.choose(p, x, ("act", "test_reference")) == "act"
    for bad in (("nothing", 1, "act", "defer"), ("margin", 1, "act", "act"), ("margin", 1, "act", "observe")):
        with pytest.raises(ValueError):
            policy.threshold(*bad)
