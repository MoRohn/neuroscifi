"""The joint-embedding experiment (acceptance/foresight/jepa.py) at small sizes: seeded, two targets, not collapsed on
the synthetic episodes, sensitive to the action, the collapse figures themselves, and a header that says it is not
H-JEPA. Synthetic figures: development, exploratory, not evidence."""
import numpy as np

from neuroscifi.acceptance.foresight import jepa, predictor_exp


# ---- joint embedding ------------------------------------------------------------------------------------------------

def test_the_joint_embedding_experiment_is_seeded_and_not_collapsed(tmp_path):
    data = jepa.rows(predictor_exp.synthetic(0, 300, tmp_path))
    out = jepa.run(data, seed=0, steps=300)
    assert out == jepa.run(data, seed=0, steps=300)
    assert set(out["targets"]) == {"step", "subgoal"}
    step = out["targets"]["step"]
    assert len(step["std"]) == jepa.DIM and not step["collapsed"] and step["effective_rank"] > jepa.COLLAPSE_RANK
    assert step["shuffle_ratio"] > 1.0                      # the prediction uses the action
    assert step["probe_predicted"] < step["probe_cues"]


def test_the_collapse_check_and_the_effective_rank():
    flat = np.ones((50, jepa.DIM)) * 0.3
    assert jepa.effective_rank(flat) == 0.0
    spread = np.random.default_rng(0).normal(size=(500, jepa.DIM))
    assert jepa.effective_rank(spread) > jepa.DIM - 0.5


def test_the_joint_embedding_header_says_what_it_is_not(tmp_path, capsys):
    assert "NOT H-JEPA" in jepa.__doc__
    assert jepa.main(["--episodes", "60", "--steps", "50", "--work", str(tmp_path)]) == 0
    printed = capsys.readouterr().out
    assert "This is not H-JEPA" in printed and "development, exploratory, not evidence" in printed
