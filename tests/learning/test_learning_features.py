"""learning/features.py: the fourteen numbers of a decision learned-v1 may take, pinned by their digest, bounded, built
from beliefs' own scales, and computed by a module that reaches no database, clock, randomness or file system."""
import ast
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pytest

from neuroscifi.instance import beliefs
from neuroscifi.learning import features

PINNED = "b4d6b8898d529e24dd7de5201dbd7831133b43c680fc0d85c331dbe2c8a5faa2"     # a change of the list is a new rule
SOURCE = Path(features.__file__)
FORBIDDEN = {"sqlite3", "time", "random", "os", "datetime", "pathlib", "subprocess", "socket", "secrets", "uuid"}


def _imports(path):
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            found.add("." * node.level + (node.module or "").split(".")[0])
    return found


def _change(llr=None, rest=(), tried=0):
    return {"llr": llr, "alternatives": [{"scope": f"camera:c{i}", "llr": v} for i, v in enumerate(rest)],
            "tried": tried}


def _x(**over):
    base = dict(change=_change(1.0, (0.5,), tried=4), mechanism_p=0.5, gains=None, asks_used=1, ask_budget=3,
                reference_root=False, scope_kind="camera", readings_since=10, confirmed_changes=1,
                learning_readings=50, confident_errors=1, settled=4, continues_setup=False)
    return features.vector(**(base | over))


def test_the_list_has_fourteen_entries_and_its_digest_is_pinned():
    assert features.SIZE == len(features.NAMES) == 14 and len(set(features.NAMES)) == 14
    text = json.dumps(features.FEATURES, separators=(",", ":"))
    assert features.DIGEST == hashlib.sha256(text.encode("ascii")).hexdigest() == PINNED


def test_the_scales_are_beliefs_own():
    assert features.GAIN_SCALE == beliefs.CHANGE_THRESHOLD
    assert features.MARGIN_SCALE == beliefs.AMBIGUITY_MARGIN
    assert features.IDENTIFIABLE == beliefs.IDENTIFIABLE_MARGIN


def test_the_module_imports_nothing_that_reaches_the_world():
    assert _imports(SOURCE) & FORBIDDEN == set()
    assert _imports(SOURCE) <= {"__future__", "hashlib", "json", "math"}


def test_every_entry_stays_in_its_range_whatever_the_inputs():
    rng = np.random.default_rng(7)
    lows = np.array([f[2] for f in features.FEATURES])
    highs = np.array([f[3] for f in features.FEATURES])
    for _ in range(2000):
        tried = int(rng.integers(0, 3))
        rest = tuple(rng.normal(0, 20, size=int(rng.integers(0, 3))))
        gains = [{"decision": "test_reference", "eig_bits": rng.normal(0.5, 2), "score": 0},
                 {"decision": "ask", "eig_bits": 0, "score": rng.normal(0.5, 2)}][:int(rng.integers(0, 3))]
        x = np.array(features.vector(
            change=_change(float(rng.normal(0, 30)), rest, tried), mechanism_p=float(rng.uniform(-0.2, 1.2)),
            gains=gains or None, asks_used=int(rng.integers(-2, 9)), ask_budget=int(rng.integers(0, 5)),
            reference_root=bool(rng.integers(0, 2)), scope_kind=features.KINDS[int(rng.integers(0, 3))],
            readings_since=int(rng.integers(-5, 10 ** 6)), confirmed_changes=int(rng.integers(0, 10 ** 4)),
            learning_readings=int(rng.integers(0, 10 ** 3)), confident_errors=int(rng.integers(0, 50)),
            settled=int(rng.integers(0, 40)), continues_setup=bool(rng.integers(0, 2))))
        assert x.shape == (14,) and np.all(np.isfinite(x))
        assert np.all(x >= lows) and np.all(x <= highs)
        assert x[7:10].sum() == 1.0


def test_the_entries_mean_what_their_words_say():
    x = dict(zip(features.NAMES, _x()))
    assert x["gain_share"] == pytest.approx(1.0 / math.log(19))
    assert x["margin"] == pytest.approx(0.5)
    assert x["mechanism_distance"] == 1.0 and x["budget_left"] == pytest.approx(2 / 3)
    assert (x["kind_camera"], x["kind_word"], x["kind_mechanism"]) == (1.0, 0.0, 0.0)
    assert x["readings_since"] == pytest.approx(math.log1p(10) / math.log1p(4096))
    assert x["change_rate"] == pytest.approx(math.log1p(2.0) / math.log1p(100))
    assert x["confident_errors"] == 0.25 and x["continues_setup"] == 0.0
    none = dict(zip(features.NAMES, _x(change=_change(tried=0))))
    assert (none["gain_share"], none["margin"]) == (-1.0, 0.0)
    alone = dict(zip(features.NAMES, _x(change=_change(2.0, (), tried=3))))
    assert alone["margin"] == 4.0
    known = dict(zip(features.NAMES, _x(mechanism_p=0.97, settled=0, ask_budget=0)))
    assert (known["mechanism_distance"], known["confident_errors"], known["budget_left"]) == (0.0, 0.0, 0.0)
    with pytest.raises(ValueError):
        _x(scope_kind="partner")


def test_no_name_or_text_enters_the_vector():
    a = _x()
    assert all(isinstance(v, float) for v in a)
    assert _x() == a                                    # the same inputs, the same numbers
