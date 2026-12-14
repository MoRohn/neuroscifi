"""The action-conditioned predictor against its baselines (acceptance/foresight/predictor_exp.py) at small sizes:
seeded, refused and missing results counted apart and never scored, groups held out, intervals around their means; a
real individual is read only through a scratch copy. Synthetic figures: development, exploratory, not evidence."""
import hashlib

from neuroscifi.acceptance.foresight import predictor_exp, streams
from neuroscifi.instance import store as instance_store

T0 = streams.T0


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---- predictor ------------------------------------------------------------------------------------------------------

def test_the_predictor_experiment_counts_refused_and_missing_apart_and_is_seeded(tmp_path):
    episodes = predictor_exp.synthetic(4, 240, tmp_path)
    rows = predictor_exp.transitions(episodes)
    out = predictor_exp.evaluate(rows, seed=4)
    assert out == predictor_exp.evaluate(predictor_exp.transitions(predictor_exp.synthetic(4, 240, tmp_path)),
                                         seed=4)
    assert out["excluded"]["refused"] == sum(r.status == "refused" for r in rows) > 0
    assert out["excluded"]["missing"] == sum(r.status == "missing" for r in rows) > 0
    assert out["n"] == sum(r.status == "observed" for r in rows)
    assert out["groups"] == len({r.group for r in rows if r.status == "observed"}) <= streams.TEMPLATES
    for b in predictor_exp.BASELINES:
        p = out["paired"][b]
        assert p["lo"] <= p["mean"] <= p["hi"]
    # in these episodes what follows depends on the choice: the action-conditioned model beats every baseline
    assert {p["statement"] for p in out["paired"].values()} == {"beats"}


def test_the_predictor_report_says_so_with_no_observed_transition(tmp_path, capsys):
    path = tmp_path / "empty.sqlite"
    instance_store.create(path, T0).close()
    held = _digest(path)
    assert predictor_exp.main(["--db", str(path), "--work", str(tmp_path / "w")]) == 0
    printed = capsys.readouterr().out
    assert "no observed transition: nothing to compare" in printed and _digest(path) == held
