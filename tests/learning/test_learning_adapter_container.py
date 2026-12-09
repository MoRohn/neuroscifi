"""The adapter's tests that need torch and the model: they run inside the training container only.

scripts/learning_train_container.sh (stage `tests`) runs this file with pytest inside the throwaway container, with
NSF_LEARNING_CONTAINER=1 and the base model mounted at /model. Anywhere else the module sets `__test__` false, so
pytest collects nothing from it: no test here is skipped, none is collected, and nothing here imports torch at module
level (torch is reached through the fixtures, inside the container). The ordinary suite therefore never imports torch
from this file; tests/learning/test_learning_adapter.py holds that the core never does.
"""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from neuroscifi.learning.adapter import practice_states, render

__test__ = os.environ.get("NSF_LEARNING_CONTAINER") == "1"
MODEL = Path(os.environ.get("NSF_LEARNING_MODEL", "/model"))


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    from neuroscifi.learning.adapter import train
    return train.Run(MODEL, tmp_path_factory.mktemp("run"), max_seconds=600)


@pytest.fixture(scope="module")
def states():
    return practice_states.batch(5, 24)


@pytest.fixture
def clean(run):
    from neuroscifi.learning.adapter import lora
    lora.detach(run.model)
    yield run
    lora.detach(run.model)


def test_learning_container_each_action_is_one_token_of_this_tokenizer(run):
    assert hashlib.sha256((MODEL / "tokenizer.json").read_bytes()).hexdigest() == render.TOKENIZER_SHA256
    for action, (text, token) in render.TOKENS.items():
        assert run.tok.encode(text, add_special_tokens=False) == [token], action
    # the template ends in "action:", and the action word follows it as that one token
    text = render.render(practice_states.batch(1, 1)[0])
    whole = run.tok.encode(text + render.TOKENS["defer"][0], add_special_tokens=False)
    assert whole[:-1] == run.tok.encode(text, add_special_tokens=False) and whole[-1] == render.TOKENS["defer"][1]


def test_learning_container_a_fresh_adapter_and_its_removal_leave_the_base_logits_exactly(clean, states):
    from neuroscifi.learning.adapter import lora
    base = clean.all_logits(states)
    lora.attach(clean.model, rank=8, alpha=16.0, seed=3)
    assert lora.norm(clean.model) == 0.0
    assert bool((clean.all_logits(states) == base).all())          # B is zero: step 0 is the base model
    lora.detach(clean.model)
    assert not lora.adapted(clean.model) and bool((clean.all_logits(states) == base).all())


def test_learning_container_training_changes_the_weights_and_a_saved_adapter_reloads_in_a_fresh_process(
        clean, states, tmp_path):
    from neuroscifi.learning.adapter import binding, lora, train
    base = clean.all_logits(states)
    lora.attach(clean.model, rank=8, alpha=16.0, seed=4)
    trained = train.train_supervised(clean, states, steps=4, seed=0)
    assert trained["steps"] == 4 and lora.norm(clean.model) > 0
    after = clean.all_logits(states)
    assert float((after - base).abs().max()) > 0
    path = tmp_path / "a.safetensors"
    sha = lora.save(clean.model, path, {"base_sha256": "0" * 64, "form": "supervised"})
    assert sha == hashlib.sha256(path.read_bytes()).hexdigest()
    assert binding.header(path)["__metadata__"]["base_sha256"] == "0" * 64
    lora.detach(clean.model)
    assert bool((clean.all_logits(states) == base).all())          # rollback: the base logits exactly
    (tmp_path / "states.json").write_text(json.dumps(states))
    (tmp_path / "after.json").write_text(json.dumps(after.cpu().double().tolist()))
    script = ("import json, sys\nfrom pathlib import Path\nfrom neuroscifi.learning.adapter import lora, train\n"
              "here = Path(sys.argv[1])\nrun = train.Run(Path(sys.argv[2]), here, 300)\n"
              "lora.load(run.model, (here / 'a.safetensors').read_bytes())\n"
              "now = run.all_logits(json.loads((here / 'states.json').read_text())).cpu().double()\n"
              "print(train._max_diff(now, json.loads((here / 'after.json').read_text())))\n")
    done = subprocess.run([sys.executable, "-c", script, str(tmp_path), str(MODEL)], capture_output=True, text=True,
                          timeout=300)
    assert done.returncode == 0, done.stderr[-2000:]
    assert float(done.stdout.strip().splitlines()[-1]) <= train.RELOAD_TOLERANCE


def test_learning_container_a_file_for_another_model_shape_is_refused(clean, tmp_path):
    from safetensors.torch import save_file

    from neuroscifi.learning.adapter import lora
    torch = lora.torch_module()
    path = tmp_path / "other.safetensors"
    save_file({"model.layers.0.self_attn.q_proj.A": torch.zeros(8, 4)}, str(path),
              metadata={"rank": "8", "alpha": "16.0", "targets": "q_proj,v_proj"})
    with pytest.raises(ValueError, match="do not fit this model"):
        lora.load(clean.model, path.read_bytes())
    assert not lora.adapted(clean.model)


def test_learning_container_self_distillation_and_test_time_rl_take_steps_within_their_budget(clean, states):
    from neuroscifi.learning.adapter import lora, train
    lora.attach(clean.model, rank=8, alpha=16.0, seed=5)
    sd = train.train_self_distillation(clean, states, steps=2, seed=0)
    assert sd["steps"] == 2 and 0 < sd["teacher_weight_mean"] <= 1
    # the target stays within the divergence budget of the initial model, up to the second-order approximation
    assert sd["target_divergence_from_initial_mean"] <= 2 * train.SETTINGS["divergence_budget"]
    lora.detach(clean.model)
    lora.attach(clean.model, rank=8, alpha=16.0, seed=6)
    rl = train.train_test_time_rl(clean, practice_states.batch(9, 24, fixed=practice_states.ENVIRONMENT), 2, seed=0)
    assert rl["steps"] == 2 and lora.norm(clean.model) > 0
