"""The optional adapter (RECURSIVE R7-A) without torch: the text a decision becomes, the run's own decision states,
the binding of an adapter file in the individual's database (selection, refusals, rollback), the container's command
line, and that the core never imports torch. The tests that need torch and the model run inside the training
container (test_learning_adapter_container.py, which collects nothing here)."""
import ast
import hashlib
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from learning_testkit import T0, decide, gap, individual, teach
from neuroscifi.instance import schema
from neuroscifi.instance.errors import Conflict, ValidationError
from neuroscifi.learning import config, record
from neuroscifi.learning.adapter import binding, practice_states, render, runner

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "neuroscifi"
ADAPTER = SRC / "learning" / "adapter"
RUN_RECORD = ROOT / "docs" / "quality" / "evidence" / "learning_adapter_run.json"


# ---- render -------------------------------------------------------------------------------------------------------

def test_learning_adapter_the_action_tokens_and_the_template_are_pinned():
    """The four action words are single tokens of the 0.6B model's tokenizer (checked against the tokenizer inside
    the container); here the table and the template are held to their stored values."""
    assert render.TOKENS == {"act": (" act", 1160), "reference": (" reference", 5785), "ask": (" ask", 2548),
                             "defer": (" defer", 17956)}
    assert render.TOKENIZER_SHA256 == "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4"
    assert render.template_digest() == render.TEMPLATE_DIGEST == \
        "ba31a7f59b3386b68dace3ab290fa10d5ced761258c20d9101381b9177ceae6f"
    assert len({token for _, token in render.TOKENS.values()}) == 4
    assert set(render.ACTIONS) == set(render.TOKENS) and all(t.startswith(" ") and " " not in t[1:]
                                                             for t, _ in render.TOKENS.values())
    assert set(render.SCHEMA_ACTION.values()) <= set(schema.LEARNING_ACTIONS)


def test_learning_adapter_the_regions_allow_what_spec_15_9_allows():
    assert tuple(render.ALLOWED) == record.REGIONS
    assert {r: {render.SCHEMA_ACTION[a] for a in acts} for r, acts in render.ALLOWED.items()} == {
        "a": {"test_reference", "ask", "defer"}, "b": {"test_reference", "defer"}, "c": {"ask", "act", "defer"},
        "d": {"act", "test_reference", "defer"}, "d_prime": {"act", "defer"}}


def test_learning_adapter_a_decision_is_bucketed_words_with_no_name_and_ends_in_action():
    def split(text):
        for mark in "{}:;.":
            text = text.replace(mark, " ")
        return set(text.split())
    vocabulary = split(render.TEMPLATE)
    vocabulary |= {"agree", "disagree", "low", "mid", "high", "one", "two", "four", "v1", "v2", "v3", *render.ACTIONS,
                   "changed", "held", "none"}
    for state in practice_states.batch(11, 200):
        text = render.render(state)
        assert text.endswith("action:") and "feedback" not in text
        assert split(text) <= vocabulary, text
        teacher = render.render(state, render.feedback_line("defer", state["realised"]["defer"], state["changed"]))
        assert teacher.endswith("action:") and teacher.replace(teacher.splitlines()[-2] + "\n", "") == text
    state = practice_states.batch(11, 1)[0]
    assert render.feedback_line("act", -4, True) == "feedback: you chose act; it earned -4.00; the mapping had changed\n"
    with pytest.raises(ValueError):
        render.feedback_line("observe", 0, False)
    assert render.words(state)["costs"] in ("v1", "v2", "v3")


def test_learning_adapter_the_buckets():
    assert [render.bucket(v, (0.2, 0.5)) for v in (0.0, 0.19, 0.2, 0.49, 0.5, 1.0)] == \
        ["low", "low", "mid", "mid", "high", "high"]
    assert [render.bucket(v, (0.8, 0.8)) for v in (0.79, 0.8)] == ["low", "high"]


# ---- the run's own decision states ---------------------------------------------------------------------------------

def test_learning_adapter_the_suspicion_is_the_exact_posterior():
    """Two readings, noise 0.1, rate 0.5. Both disagree: held 0.1 * 0.1; changed at onset 0: 0.9 * 0.9, at onset 1:
    0.1 * 0.9; mean 0.45; posterior 0.45 / (0.45 + 0.01). Both agree: held 0.81; onset 0: 0.01, onset 1: 0.09;
    mean 0.05; posterior 0.05 / 0.86."""
    assert practice_states.suspicion([1, 1], 0.1, 0.5) == pytest.approx(0.45 / 0.46)
    assert practice_states.suspicion([0, 0], 0.1, 0.5) == pytest.approx(0.05 / 0.86)
    assert practice_states.suspicion([0, 1], 0.1, 0.2) == pytest.approx(0.2 * 0.45 / (0.2 * 0.45 + 0.8 * 0.09))


def test_learning_adapter_expected_rewards_by_hand():
    """V1, suspicion 0.25, confidence 0.9 (a wrong act is confident: -4), two decisions left, reference reliability
    0.8, owner 0.9: act 2 * (0.75 - 1) = -0.5; defer 0; reference -1 + 0.8 * 2 + 0.2 * max(-0.5, 0) = 0.6;
    ask -1 + 2 * (0.9 - 0.1) = 0.6 (region a: reference, ask, defer; the tie goes to the reference)."""
    state = {"region": "d", "suspicion": 0.25, "confidence": 0.9, "left": 2, "reference_reliability": 0.8,
             "owner_reliability": 0.9, "cost_vector": "V1"}
    assert practice_states.expected(state) == pytest.approx({"act": -0.5, "reference": 0.6, "defer": 0.0})
    assert practice_states.best(state) == "reference"
    region_a = dict(state, region="a")
    assert practice_states.expected(region_a) == pytest.approx({"reference": 0.6, "ask": 0.6, "defer": 0.0})
    assert practice_states.best(region_a) == "reference"
    v3 = dict(state, cost_vector="V3", region="d_prime", suspicion=0.1, confidence=0.6)
    assert practice_states.expected(v3) == pytest.approx({"act": 2 * (0.9 - 0.1), "defer": -0.2})
    episode = dict(state, changed=True, reference_informative=False, owner_right=True)
    assert [practice_states.realised(episode, a) for a in ("act", "reference", "defer")] == [-8.0, -1.0, 0.0]


def test_learning_adapter_the_material_is_deterministic_and_every_best_action_is_allowed():
    a, b = practice_states.batch(3, 50), practice_states.batch(3, 50)
    assert a == b and a != practice_states.batch(4, 50)
    for s in a:
        assert s["best"] in render.allowed(s) and set(s["expected"]) == set(render.allowed(s)) == set(s["realised"])
        assert s["expected"][s["best"]] == max(s["expected"].values())
    env = practice_states.batch(5, 30, fixed=practice_states.ENVIRONMENT)
    assert all(s["region"] == "d" and s["left"] == 2 and s["cost_vector"] == "V1" for s in env)
    m = practice_states.material(train=20, held_out=10, probe=4, round_size=10, environment=8)
    assert [len(m[k]) for k in ("train", "held_out", "probe", "environment_train")] == [20, 10, 4, 8]
    for regions, part in zip(m["round_regions"], m["rounds"]):
        assert {s["region"] for s in part} <= set(regions)
    json.dumps(m)


def test_learning_adapter_the_run_material_is_the_adapters_own_and_nothing_else_reads_it():
    """practice_states.py is test material of learning/adapter/ (learning/practice.py had not landed): no module
    outside the adapter's folder names it."""
    for path in SRC.rglob("*.py"):
        if ADAPTER not in path.parents:
            assert "practice_states" not in path.read_text(), path


# ---- binding in the database ---------------------------------------------------------------------------------------

def safetensors_file(path: Path, base_sha: str, fill: bytes = b"\0\0\0\0") -> Path:
    """A minimal safetensors file (written without torch): one float32 tensor and the metadata."""
    head = json.dumps({"__metadata__": {"base_sha256": base_sha, "rank": "8"},
                       "x": {"dtype": "F32", "shape": [1], "data_offsets": [0, 4]}}).encode()
    path.write_bytes(struct.pack("<Q", len(head)) + head + fill)
    return path


@pytest.fixture
def world(tmp_path):
    db, _ = individual(tmp_path)
    teach(db)
    model = tmp_path / "model"
    model.mkdir()
    (model / "model.safetensors").write_bytes(b"weights of a base model")
    (model / "config.json").write_text("{}")
    cache = binding.HashCache(tmp_path / "cache.json")
    adapters = tmp_path / "adapters"
    adapters.mkdir()
    base = binding.base_sha256(model, cache)
    files = [safetensors_file(adapters / f"v{i}.safetensors", base, bytes([i, 0, 0, 0])) for i in (1, 2)]
    gap_id = gap(db, [("decision", decide(db))])
    config.save(db, config.LearningConfig(mode="propose", adapter=True), T0, by="harness")
    yield db, gap_id, model, adapters, cache, files
    db.close()


def eligible_adapter(db, gap_id, payload, now):
    cid = record.propose(db, gap_id, destination="adapter", payload=payload, now=now)
    record.judge(db, cid, training={"steps": 1}, divergence=0.0, test={"n": 1}, rule_word="eligible", now=now + 1)
    return cid


def test_learning_adapter_the_base_sha256_is_over_the_weight_files_and_cached_by_size_and_time(tmp_path):
    model = tmp_path / "m"
    model.mkdir()
    (model / "b.safetensors").write_bytes(b"two")
    (model / "a.safetensors").write_bytes(b"one")
    (model / "config.json").write_text("{}")
    cache = binding.HashCache(tmp_path / "c.json")
    lines = "".join(f"{n} {hashlib.sha256(d).hexdigest()}\n" for n, d in (("a.safetensors", b"one"),
                                                                           ("b.safetensors", b"two")))
    assert binding.base_sha256(model, cache) == hashlib.sha256(lines.encode()).hexdigest()
    assert cache.computed == 2
    again = binding.HashCache(tmp_path / "c.json")                 # a new process reads the cache
    assert binding.base_sha256(model, again) == binding.base_sha256(model, cache) and again.computed == 0
    os.utime(model / "a.safetensors", ns=(1, 1))
    binding.base_sha256(model, again)
    assert again.computed == 1                                     # a changed time is read again
    with pytest.raises(binding.Refused):
        binding.base_sha256(tmp_path, cache)


def test_learning_adapter_the_active_candidate_selects_its_file_and_a_rollback_selects_none(world):
    db, gap_id, model, adapters, cache, files = world
    assert binding.select(db, adapters, model, cache) is None      # nothing active: the base model
    first = binding.bind(db, gap_id, files[0], model, cache, T0 + 300)
    record.judge(db, first, training={"steps": 1}, divergence=0.1, test={"n": 1}, rule_word="eligible", now=T0 + 301)
    second = eligible_adapter(db, gap_id, binding.payload(files[1], model, cache), T0 + 310)
    record.activate(db, first, T0 + 320, harness=record.HARNESS_OWNER)
    assert binding.select(db, adapters, model, cache) == files[0]
    record.activate(db, second, T0 + 330, harness=record.HARNESS_OWNER)
    assert binding.select(db, adapters, model, cache) == files[1]
    ledger = db.execute("SELECT level, decision, decided_by FROM improvement_ledger ORDER BY id").fetchall()
    assert ledger == [(4, "retain", "harness_owner")] * 2
    record.rollback(db, second, T0 + 340, harness=record.HARNESS_OWNER)
    assert binding.select(db, adapters, model, cache) is None
    assert db.execute("SELECT level, decision FROM improvement_ledger ORDER BY id DESC LIMIT 1").fetchone() == \
        (4, "revert")


def test_learning_adapter_the_owner_cannot_adopt_an_adapter(world):
    db, gap_id, model, adapters, cache, files = world
    cid = eligible_adapter(db, gap_id, binding.payload(files[0], model, cache), T0 + 300)
    with pytest.raises(Conflict, match="tried in the practice harness only"):
        record.activate(db, cid, T0 + 310)
    assert record.active(db) is None and binding.select(db, adapters, model, cache) is None


@pytest.mark.parametrize("wrong, why", [
    ("sha256", "no adapter file here has the sha256"),
    ("base_sha256", "the base model on disk is not the one"),
    ("file_base", "the adapter file records another base model"),
])
def test_learning_adapter_a_wrong_sha256_is_refused(world, wrong, why):
    db, gap_id, model, adapters, cache, files = world
    payload = binding.payload(files[0], model, cache)
    if wrong == "file_base":
        safetensors_file(files[0], "f" * 64)
        payload = binding.payload(files[0], model, cache)
    else:
        payload[wrong] = hashlib.sha256(b"something else").hexdigest()
    cid = eligible_adapter(db, gap_id, payload, T0 + 300)
    record.activate(db, cid, T0 + 310, harness=record.HARNESS_OWNER)
    with pytest.raises(binding.Refused, match=why):
        binding.select(db, adapters, model, cache)


def test_learning_adapter_with_the_setting_off_or_another_destination_nothing_is_selected(world):
    db, gap_id, model, adapters, cache, files = world
    cid = eligible_adapter(db, gap_id, binding.payload(files[0], model, cache), T0 + 300)
    record.activate(db, cid, T0 + 310, harness=record.HARNESS_OWNER)
    config.save(db, config.LearningConfig(mode="propose", adapter=False), T0 + 320, by="harness")
    assert binding.select(db, adapters, model, cache) is None
    config.save(db, config.LearningConfig(mode="propose", adapter=True), T0 + 330, by="harness")
    other = record.propose(db, gap_id, destination="procedural", payload={"threshold": 0.7}, now=T0 + 340)
    record.judge(db, other, training={"steps": 1}, divergence=0.0, test={"n": 1}, rule_word="eligible", now=T0 + 341)
    record.activate(db, other, T0 + 350)
    assert binding.select(db, adapters, model, cache) is None
    assert config.LearningConfig().adapter is False                 # off by default


def test_learning_adapter_the_payload_holds_only_digests_under_fixed_keys(world):
    db, gap_id, model, adapters, cache, files = world
    with pytest.raises(ValidationError, match="fixed words"):
        record.propose(db, gap_id, destination="adapter", payload={"sha256": "adapter v1.safetensors"}, now=T0 + 300)
    with pytest.raises(ValidationError, match="fixed words"):
        record.propose(db, gap_id, destination="adapter", payload={"file": files[0].name}, now=T0 + 300)


def test_learning_adapter_a_file_that_is_not_safetensors_is_refused(tmp_path):
    for content in (b"", b"\x05\0\0\0\0\0\0\0{nope", struct.pack("<Q", 2) + b"[]"):
        (tmp_path / "x.safetensors").write_bytes(content)
        with pytest.raises(binding.Refused, match="not a safetensors file"):
            binding.header(tmp_path / "x.safetensors")


# ---- the container's command line ----------------------------------------------------------------------------------

def stage_command(stage="train", cpu=False, tmp=Path("/scratch-here")):
    return runner.command(stage=stage, name="nsf-learning-adapter-test", image_ref=runner.image(), repo=ROOT,
                          model=Path("/models/small"), scratch=tmp, user="1000:1000", cpu=cpu)


@pytest.mark.parametrize("stage", runner.STAGES)
def test_learning_adapter_the_container_has_no_network_its_own_memory_limit_and_read_only_mounts(stage):
    argv = stage_command(stage)
    assert argv[:3] == ["docker", "run", "--rm"] and "--pull=never" in argv
    assert "pull" not in argv and not any(a in ("--network=host", "host") for a in argv)
    assert argv[argv.index("--network") + 1] == "none"
    assert argv[argv.index("--memory") + 1] == "10g" and argv[argv.index("--memory-swap") + 1] == "10g"
    assert "--read-only" in argv and argv[argv.index("--cap-drop") + 1] == "ALL"
    assert argv[argv.index("--security-opt") + 1] == "no-new-privileges"
    assert argv[argv.index("--entrypoint") + 1] == "python3"
    mounts = [argv[i + 1] for i, a in enumerate(argv) if a == "-v"]
    writable = [m for m in mounts if not m.endswith(":ro")]
    assert writable == ["/scratch-here:/scratch:rw"]
    assert {m.split(":")[1] for m in mounts if m.endswith(":ro")} == {"/repo/src", "/repo/tests", "/repo/pyproject.toml",
                                                                    "/model"}
    assert f"{runner.FLAG}=1" in argv
    image = argv[argv.index("--entrypoint") + 2]
    assert image == runner.image() and "@sha256:" in image
    gpu = ["--device", "nvidia.com/gpu=all"]
    assert argv[argv.index("--device"):argv.index("--device") + 2] == gpu
    assert "nvidia.com/gpu=all" not in stage_command(stage, cpu=True)


def test_learning_adapter_the_image_is_the_pinned_one_and_is_never_pulled(tmp_path):
    env = (ROOT / "deploy" / "vllm" / "vllm.env").read_text()
    assert f"NSF_VLLM_IMAGE={runner.image()}" in env
    (tmp_path / "x.env").write_text("NSF_VLLM_IMAGE=vllm/vllm-openai:nightly\n")
    with pytest.raises(ValueError, match="not pinned by digest"):
        runner.image(tmp_path / "x.env")
    for text in ((ADAPTER / "runner.py").read_text(), (ROOT / "scripts" / "learning_train_container.sh").read_text()):
        assert "docker pull" not in text and '"pull"' not in text


def test_learning_adapter_the_stages_run_the_trainer_and_the_container_tests():
    train = stage_command("train")
    assert train[-12:] == ["-m", "neuroscifi.learning.adapter.train", "--stage", "train", "--model", "/model",
                           "--scratch", "/scratch", "--max-seconds", "480", "--material", "/scratch/material.json"]
    assert stage_command("reload")[-10:-2] == ["-m", "neuroscifi.learning.adapter.train", "--stage", "reload",
                                               "--model", "/model", "--scratch", "/scratch"]
    tests = stage_command("tests")
    assert tests[-1] == runner.CONTAINER_TESTS and (ROOT / runner.CONTAINER_TESTS).is_file()
    script = ROOT / "scripts" / "learning_train_container.sh"
    assert os.access(script, os.X_OK) and "neuroscifi.learning.adapter.runner" in script.read_text()


def test_learning_adapter_stop_writes_the_stop_file_the_trainer_reads(tmp_path):
    assert runner.main(["stop", "--scratch", str(tmp_path / "s")]) == 0
    assert (tmp_path / "s" / "STOP").is_file()


# ---- torch stays out of the core ------------------------------------------------------------------------------------

def test_learning_adapter_only_lora_imports_torch_and_only_inside_a_function():
    found = []
    for path in SRC.rglob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            if any(n == "torch" or n.startswith("torch.") for n in names):
                found.append(path.relative_to(SRC).as_posix())
                assert node not in tree.body, f"{path} imports torch at module level"
    assert found == ["learning/adapter/lora.py"]


def test_learning_adapter_importing_the_learning_package_never_imports_torch():
    code = ("import sys\nimport neuroscifi.learning, neuroscifi.learning.record, neuroscifi.learning.config\n"
            "import neuroscifi.learning.adapter\n"
            "from neuroscifi.learning.adapter import render, practice_states, binding, runner, lora, train\n"
            "bad = sorted(m for m in sys.modules if m.split('.')[0] in ('torch', 'transformers', 'safetensors'))\n"
            "print(bad)\n")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                          env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.strip() == "[]"


def test_learning_adapter_the_container_tests_collect_nothing_here_and_import_no_torch_at_module_level(tmp_path):
    path = ROOT / runner.CONTAINER_TESTS
    tree = ast.parse(path.read_text())
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] + [getattr(node, "module", None) or ""]
            assert not any(n.split(".")[0] in ("torch", "transformers", "safetensors") for n in names)
    env = {k: v for k, v in os.environ.items() if k != runner.FLAG}
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "--collect-only", "-p", "no:cacheprovider",
                           f"--basetemp={tmp_path / 'b'}", str(path)], capture_output=True, text=True, timeout=120,
                          env=env, cwd=ROOT)
    assert done.returncode == 5 and "no tests collected" in done.stdout, done.stdout[-2000:]


# ---- the recorded run ----------------------------------------------------------------------------------------------

def test_learning_adapter_the_recorded_run_shows_change_reload_selection_and_rollback():
    """docs/quality/evidence/learning_adapter_run.json, written by scripts/learning_train_container.sh on the
    reference machine: the facts spec section 9 asks to be verified through the real path."""
    run = json.loads(RUN_RECORD.read_text())
    assert run["network"] == "none" and run["memory_limit"] == "10g" and "@sha256:" in run["image"]
    assert run["template_digest"] == render.TEMPLATE_DIGEST
    stages = run["stages"]
    assert {k: v["returncode"] for k, v in stages.items()} == {"train": 0, "reload": 0, "tests": 0}
    train, reload = stages["train"]["record"], stages["reload"]["record"]
    assert not train["not_run"] and "stopped" not in train
    assert all(t["ids"] == [t["expected"]] for t in train["tokens"].values())
    supervised = train["parts"]["supervised"]
    assert supervised["adapter_norm"] > 0 and supervised["probe_max_logit_change"] > 0          # (a)
    checks = reload["checks"]
    assert checks["selected_first"]["within_tolerance"] and checks["selected_first"]["file"] == "supervised.safetensors"
    assert checks["selected_first"]["reload_max_diff"] <= 1e-5                                    # (b)
    assert checks["wrong_sha256"]["refused"] and checks["wrong_base_sha256"]["refused"]           # (c)
    assert checks["owner_adoption"].startswith("refused")
    assert checks["rollback"]["selected"] is None and checks["rollback"]["active"] is None
    assert checks["rollback"]["max_diff_to_base_this_process"] == 0.0                             # (d)
    assert {tuple(r) for r in reload["ledger"]} <= {(4, "retain", "harness_owner"), (4, "revert", "harness_owner")}
    first = train["parts"]["first_measurement"]
    assert first["result"] in ("nothing to distil", "teacher better: distil")
    assert ("training" in train["parts"]["self_distillation"]) is first["teacher_better"]
    for arm in ("from_base", "continue"):
        assert [r["round"] for r in train["parts"]["rounds"][arm]] == [1, 2, 3]
