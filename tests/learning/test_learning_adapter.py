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
from types import SimpleNamespace

import pytest

from learning_testkit import T0, decide, gap, individual, teach
from neuroscifi.instance import schema
from neuroscifi.instance.errors import Conflict, ValidationError
from neuroscifi.learning import config, record
from neuroscifi.learning.adapter import binding, practice_states, render, runner
from neuroscifi.learning.adapter import train as train_module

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
    cache = binding.BaseHashes()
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


def test_learning_adapter_the_base_sha256_is_over_the_weight_files_and_cached_in_memory_only(tmp_path):
    model = tmp_path / "m"
    model.mkdir()
    (model / "b.safetensors").write_bytes(b"two")
    (model / "a.safetensors").write_bytes(b"one")
    (model / "config.json").write_text("{}")
    cache = binding.BaseHashes()
    lines = "".join(f"{n} {hashlib.sha256(d).hexdigest()}\n" for n, d in (("a.safetensors", b"one"),
                                                                           ("b.safetensors", b"two")))
    assert binding.base_sha256(model, cache) == hashlib.sha256(lines.encode()).hexdigest()
    assert cache.computed == 2
    binding.base_sha256(model, cache)
    assert cache.computed == 2                                     # the same files: not read again
    os.utime(model / "a.safetensors", ns=(1, 1))
    binding.base_sha256(model, cache)
    assert cache.computed == 3                                     # a changed time is read again
    assert sorted(p.name for p in tmp_path.rglob("*")) == ["a.safetensors", "b.safetensors", "config.json", "m"]
    with pytest.raises(binding.Refused):
        binding.base_sha256(tmp_path, cache)


def test_learning_adapter_the_active_candidate_selects_its_bytes_and_a_rollback_selects_none(world):
    db, gap_id, model, adapters, cache, files = world
    assert binding.select(db, adapters, model, cache) is None      # nothing active: the base model
    first = binding.bind(db, gap_id, files[0], model, cache, T0 + 300)
    record.judge(db, first, training={"steps": 1}, divergence=0.1, test={"n": 1}, rule_word="eligible", now=T0 + 301)
    second = eligible_adapter(db, gap_id, binding.payload(files[1], model, cache), T0 + 310)
    record.activate(db, first, T0 + 320, harness=record.HARNESS_OWNER)
    chosen = binding.select(db, adapters, model, cache)
    assert (chosen.name, chosen.data) == (files[0].name, files[0].read_bytes())
    assert chosen.sha256 == hashlib.sha256(chosen.data).hexdigest()
    record.activate(db, second, T0 + 330, harness=record.HARNESS_OWNER)
    assert binding.select(db, adapters, model, cache).data == files[1].read_bytes()
    ledger = db.execute("SELECT level, decision, decided_by FROM improvement_ledger ORDER BY id").fetchall()
    assert ledger == [(4, "retain", "harness_owner")] * 2
    record.rollback(db, second, T0 + 340, harness=record.HARNESS_OWNER)
    assert binding.select(db, adapters, model, cache) is None
    assert db.execute("SELECT level, decision FROM improvement_ledger ORDER BY id DESC LIMIT 1").fetchone() == \
        (4, "revert")


def test_learning_adapter_a_file_edited_in_place_with_its_time_put_back_is_refused(world):
    """No cache stands for an adapter file: the same size, the same modification time and other bytes are refused."""
    db, gap_id, model, adapters, cache, files = world
    cid = eligible_adapter(db, gap_id, binding.payload(files[0], model, cache), T0 + 300)
    record.activate(db, cid, T0 + 310, harness=record.HARNESS_OWNER)
    assert binding.select(db, adapters, model, cache).name == files[0].name
    st = files[0].stat()
    data = bytearray(files[0].read_bytes())
    data[-1] ^= 0xFF
    files[0].write_bytes(bytes(data))
    os.utime(files[0], ns=(st.st_atime_ns, st.st_mtime_ns))
    assert files[0].stat().st_size == st.st_size and files[0].stat().st_mtime_ns == st.st_mtime_ns
    with pytest.raises(binding.Refused, match="no adapter file here has the sha256"):
        binding.select(db, adapters, model, cache)


def test_learning_adapter_the_load_takes_the_checked_bytes_not_a_path():
    source = (ADAPTER / "lora.py").read_text()
    load = source[source.index("def load(model, data: bytes)"):source.index("def load_base")]
    assert "safetensors.torch import load" in load and "safe_open" not in source and "open(" not in load
    train_source = (ADAPTER / "train.py").read_text()
    assert "lora.load(run.model, chosen.data)" in train_source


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
    for content in (b"", b"\x05\0\0\0\0\0\0\0{nope", struct.pack("<Q", 2) + b"[]", struct.pack("<Q", 99) + b"{}"):
        (tmp_path / "x.safetensors").write_bytes(content)
        with pytest.raises(binding.Refused, match="not a safetensors file"):
            binding.header(tmp_path / "x.safetensors")


# ---- the container's command line ----------------------------------------------------------------------------------

IMAGE = "registry/image@sha256:" + "0" * 64


def stage_command(stage="train", cpu=False, scratch=Path("/s/learning-scratch-x"), repo=Path("/r"),
                  model=Path("/m/small")):
    return runner.command(stage=stage, name="NAME", image_ref=IMAGE, repo=repo, model=model, scratch=scratch,
                          user="1:2", cpu=cpu)


HEAD = ["docker", "run", "--rm", "--pull=never", "--name", "NAME", "--network", "none", "--memory", "10g",
        "--memory-swap", "10g", "--user", "1:2", "--read-only", "--tmpfs", "/tmp:rw,nosuid,nodev,size=1g,mode=1777",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges"]
MOUNTS = ["--mount", "type=bind,source=/r/src,target=/repo/src,readonly",
          "--mount", "type=bind,source=/r/tests,target=/repo/tests,readonly",
          "--mount", "type=bind,source=/r/pyproject.toml,target=/repo/pyproject.toml,readonly",
          "--mount", "type=bind,source=/m/small,target=/model,readonly",
          "--mount", "type=bind,source=/s/learning-scratch-x,target=/scratch",
          "-w", "/repo", "-e", "PYTHONPATH=/repo/src", "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "HOME=/tmp",
          "-e", "HF_HUB_OFFLINE=1", "-e", "TRANSFORMERS_OFFLINE=1", "-e", "CUBLAS_WORKSPACE_CONFIG=:4096:8",
          "-e", "NSF_LEARNING_CONTAINER=1", "--entrypoint", "python3", IMAGE]
TRAINER = ["-m", "neuroscifi.learning.adapter.train", "--model", "/model", "--scratch", "/scratch",
           "--max-seconds", "480"]
EXPECTED = {
    "train": [*HEAD, "--device", "nvidia.com/gpu=all", *MOUNTS, *TRAINER[:2], "--stage", "train", *TRAINER[2:],
              "--material", "/scratch/material.json"],
    "reload": [*HEAD, "--device", "nvidia.com/gpu=all", *MOUNTS, *TRAINER[:2], "--stage", "reload", *TRAINER[2:]],
    "tests": [*HEAD, "--device", "nvidia.com/gpu=all", *MOUNTS, "-m", "pytest", "-q", "-p", "no:cacheprovider",
              "--basetemp=/tmp/pt", "tests/learning/test_learning_adapter_container.py"],
}


@pytest.mark.parametrize("stage", runner.STAGES)
def test_learning_adapter_the_whole_container_command_is_the_stored_one(stage):
    """The whole argv, flag by flag: any added flag (--privileged, --pid host, --ipc host, --cap-add, a second
    --device, another mount in any spelling) changes it and fails here. No network, docker's own 10g, a read-only
    root, no capabilities, everything bound read-only but the scratch folder, the image by digest, never pulled."""
    assert stage_command(stage) == EXPECTED[stage]
    cpu = [a for a in EXPECTED[stage] if a not in ("--device", "nvidia.com/gpu=all")]
    assert stage_command(stage, cpu=True) == cpu + (["--device", "cpu"] if stage != "tests" else [])


@pytest.mark.parametrize("where", ["scratch", "repo", "model"])
@pytest.mark.parametrize("bad", [",readonly=false", "\nx"])
def test_learning_adapter_a_path_with_a_comma_or_a_line_break_is_refused_before_docker(where, bad):
    paths = {"scratch": Path("/s/x"), "repo": Path("/r"), "model": Path("/m/small"), where: Path("/t/a" + bad)}
    with pytest.raises(ValueError, match="comma or a line break"):
        stage_command("train", **paths)


def test_learning_adapter_the_image_is_the_pinned_one_and_is_never_pulled(tmp_path):
    env = (ROOT / "deploy" / "vllm" / "vllm.env").read_text()
    assert f"NSF_VLLM_IMAGE={runner.image()}" in env
    (tmp_path / "x.env").write_text("NSF_VLLM_IMAGE=vllm/vllm-openai:nightly\n")
    with pytest.raises(ValueError, match="not pinned by digest"):
        runner.image(tmp_path / "x.env")
    for text in ((ADAPTER / "runner.py").read_text(), (ROOT / "scripts" / "learning_train_container.sh").read_text()):
        assert "docker pull" not in text and '"pull"' not in text
    script = ROOT / "scripts" / "learning_train_container.sh"
    assert os.access(script, os.X_OK) and "neuroscifi.learning.adapter.runner" in script.read_text()
    assert (ROOT / runner.CONTAINER_TESTS).is_file()


def test_learning_adapter_the_record_shows_paths_as_placeholders_and_no_ids():
    argv = stage_command("train", scratch=Path("/tmp/learning-scratch-ab"), repo=Path("/home/x/repo"),
                         model=Path("/home/x/models/small"))
    out = " ".join(runner.shown(argv, repo=Path("/home/x/repo"), model=Path("/home/x/models/small"),
                                scratch=Path("/tmp/learning-scratch-ab")))
    assert "/home/x" not in out and "learning-scratch-ab" not in out and "--user" not in out and "1:2" not in out
    assert "source=./src," in out and "source=<models>/small," in out and "source=<scratch>," in out


class FakeProcess:
    """A stand-in for the container's process: `answers` are what communicate() does, in order (an exception is
    raised, a string is returned as the output)."""

    def __init__(self, answers):
        self.answers, self.returncode = list(answers), None

    def communicate(self, timeout=None):
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        self.returncode = 0 if answer == "done" else 137
        return answer, None


@pytest.mark.parametrize("first, why", [
    (subprocess.TimeoutExpired("docker", 5), "past its 5 s"),
    (KeyboardInterrupt(), "interrupted"),
])
def test_learning_adapter_a_stage_past_its_limit_or_interrupted_stops_its_own_container_only(monkeypatch, first, why):
    started, ran = [], []
    monkeypatch.setattr(runner.subprocess, "Popen", lambda argv, **kw: started.append(argv) or FakeProcess(
        [first, "stopped"]))
    monkeypatch.setattr(runner.subprocess, "run", lambda argv, **kw: ran.append(argv))
    result = runner.run_stage(["docker", "run", "--name", "nsf-learning-adapter-train-1a2b3c4d"],
                              "nsf-learning-adapter-train-1a2b3c4d", 5, lambda items: items)
    assert started == [["docker", "run", "--name", "nsf-learning-adapter-train-1a2b3c4d"]]
    assert ran == [["docker", "stop", "--time", "10", "nsf-learning-adapter-train-1a2b3c4d"]]
    assert result["stopped"] == why and result["returncode"] == 137 and result["tail"] == ["stopped"]


def test_learning_adapter_a_stage_that_ends_stops_nothing(monkeypatch):
    ran = []
    monkeypatch.setattr(runner.subprocess, "Popen", lambda argv, **kw: FakeProcess(["done"]))
    monkeypatch.setattr(runner.subprocess, "run", lambda argv, **kw: ran.append(argv))
    result = runner.run_stage(["docker", "run"], "nsf-learning-adapter-train-00000000", 5, lambda items: items)
    assert ran == [] and result["stopped"] is None and result["returncode"] == 0


def test_learning_adapter_the_container_is_stopped_by_its_name_alone(monkeypatch):
    ran = []
    monkeypatch.setattr(runner.subprocess, "run", lambda argv, **kw: ran.append((argv, kw)))
    runner._stop_container("nsf-learning-adapter-reload-abcdef01")
    assert ran == [(["docker", "stop", "--time", "10", "nsf-learning-adapter-reload-abcdef01"],
                    {"capture_output": True, "timeout": 60})]


@pytest.fixture
def fake_docker(tmp_path, monkeypatch):
    """runner.main with docker replaced: the image is "found", each stage answers from `codes`."""
    model = tmp_path / "models" / "small"
    model.mkdir(parents=True)
    (model / "config.json").write_text("{}")
    codes, seen = {}, []
    monkeypatch.setattr(runner.subprocess, "run", lambda argv, **kw: SimpleNamespace(returncode=0, stdout="sha256:i"))

    def stage(argv, name, limit, show):
        seen.append(argv)
        return {"returncode": codes.get(name.split("-")[3], 0), "seconds": 1.0, "stopped": None, "tail": []}
    monkeypatch.setattr(runner, "run_stage", stage)
    monkeypatch.setattr(runner.practice_states, "material", lambda: {"small": True})
    return model, codes, seen


def scratch_of(argv):
    mount = next(a for a in argv if a.startswith("type=bind,") and a.endswith("target=/scratch"))
    return Path(mount.split("source=")[1].split(",")[0])


def test_learning_adapter_a_passing_run_writes_the_record_and_removes_its_scratch(fake_docker, tmp_path, capsys):
    model, codes, seen = fake_docker
    out = tmp_path / "run.json"
    assert runner.main(["--model", str(model), "--out", str(out)]) == 0
    scratches = {scratch_of(argv) for argv in seen}
    assert len(scratches) == 1 and len(seen) == 3
    scratch = scratches.pop()
    assert scratch.name.startswith("learning-scratch-") and not scratch.exists()
    record = json.loads(out.read_text())
    assert record["model"] == "<models>/small" and not runner.failed_path(out).exists()
    assert str(scratch) not in out.read_text() and str(tmp_path) not in out.read_text()


@pytest.mark.parametrize("failing", ["train", "reload", "tests"])
def test_learning_adapter_a_failed_run_never_replaces_the_record(fake_docker, tmp_path, failing):
    model, codes, seen = fake_docker
    out = tmp_path / "run.json"
    out.write_text("the recorded run\n")
    codes[failing] = 1
    assert runner.main(["--model", str(model), "--out", str(out)]) == 1
    assert out.read_text() == "the recorded run\n"
    failed = json.loads(runner.failed_path(out).read_text())
    assert failed["stages"][failing]["returncode"] == 1 and not scratch_of(seen[0]).exists()


def test_learning_adapter_a_named_scratch_must_be_new_and_is_removed(fake_docker, tmp_path):
    model, codes, seen = fake_docker
    taken = tmp_path / "taken"
    taken.mkdir()
    with pytest.raises(SystemExit):
        runner.main(["--model", str(model), "--out", str(tmp_path / "o.json"), "--scratch", str(taken)])
    fresh = tmp_path / "fresh"
    assert runner.main(["--model", str(model), "--out", str(tmp_path / "o.json"), "--scratch", str(fresh)]) == 0
    assert scratch_of(seen[0]) == fresh and not fresh.exists() and taken.exists()


def test_learning_adapter_stop_writes_the_stop_file_the_trainer_reads(tmp_path):
    (tmp_path / "s").mkdir()
    assert runner.main(["stop", "--scratch", str(tmp_path / "s")]) == 0
    assert (tmp_path / "s" / "STOP").is_file()
    with pytest.raises(SystemExit):
        runner.main(["stop"])


def test_learning_adapter_no_host_path_in_the_adapters_source():
    for path in ADAPTER.glob("*.py"):
        text = path.read_text()
        assert "/tmp/" not in text.replace("/tmp/pt", "").replace('"/tmp:', "").replace("HOME=/tmp", "") and \
            "claude-1000" not in text and "/home/" not in text, path


# ---- torch stays out of the core ------------------------------------------------------------------------------------

HEAVY = ("torch", "transformers", "safetensors")


def heavy_imports(tree):
    """Every import of torch, transformers or safetensors in `tree`, each with whether it sits in a function body."""
    found = []

    def walk(node, in_function):
        for child in ast.iter_child_nodes(node):
            names = [a.name for a in child.names] if isinstance(child, ast.Import) else \
                [child.module or ""] if isinstance(child, ast.ImportFrom) else []
            if any(n.split(".")[0] in HEAVY for n in names):
                found.append((names, in_function))
            walk(child, in_function or isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)))
    walk(tree, False)
    return found


def test_learning_adapter_torch_is_imported_only_inside_function_bodies_and_only_by_lora():
    """Any import of torch (or of the packages that pull it in) anywhere in the product must sit inside a function
    body: at module level, inside `try:`, `if` or `with` at module level, or in a class body, it fails here."""
    where = {}
    for path in SRC.rglob("*.py"):
        for names, in_function in heavy_imports(ast.parse(path.read_text())):
            assert in_function, f"{path} imports {names} outside a function body"
            where.setdefault(path.relative_to(SRC).as_posix(), []).extend(names)
    assert {p for p, names in where.items() if any(n.split(".")[0] == "torch" for n in names)} == \
        {"learning/adapter/lora.py"}
    caught = heavy_imports(ast.parse("try:\n    import torch\nexcept ImportError:\n    pass\n"
                                     "if True:\n    from torch import nn\n"
                                     "class A:\n    import safetensors\n"
                                     "def f():\n    import torch\n"))
    assert [ok for _, ok in caught] == [False, False, False, True]


STUB = '''import builtins, sys, types


class Refusing(types.ModuleType):
    def __getattr__(self, name):
        raise RuntimeError(f"{self.__name__}.{name} was touched: the core imported a heavy package")


for heavy in ("torch", "transformers", "safetensors"):
    sys.modules[heavy] = Refusing(heavy)
_real_import = builtins.__import__


def _guard(name, *args, **kwargs):
    if name.split(".")[0] in ("torch", "transformers", "safetensors"):
        raise RuntimeError(f"import {name}: the core imported a heavy package")
    return _real_import(name, *args, **kwargs)


builtins.__import__ = _guard
'''


def test_learning_adapter_importing_the_learning_package_never_touches_torch(tmp_path):
    """torch, transformers and safetensors are replaced in sys.modules by modules that raise on any attribute, and
    every import statement naming one of them raises: an import or any use fails the subprocess, on a host with or
    without torch."""
    code = (STUB + "import neuroscifi.learning, neuroscifi.learning.record, neuroscifi.learning.config\n"
            "import neuroscifi.learning.adapter\n"
            "from neuroscifi.learning.adapter import render, practice_states, binding, runner, lora, train\n"
            "practice_states.batch(1, 5); render.template_digest(); runner.image()\n"
            "try:\n    import torch\nexcept RuntimeError:\n    print('the guard holds')\n"
            "try:\n    sys.modules['torch'].nn\nexcept RuntimeError:\n    print('the stub holds')\n"
            "print('clean')\n")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                          env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, cwd=tmp_path)
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.strip().splitlines() == ["the guard holds", "the stub holds", "clean"], done.stdout


def test_learning_adapter_the_container_tests_collect_nothing_here_and_import_no_torch_at_module_level(tmp_path):
    path = ROOT / runner.CONTAINER_TESTS
    tree = ast.parse(path.read_text())
    assert all(in_function for _, in_function in heavy_imports(tree))
    env = {k: v for k, v in os.environ.items() if k != runner.FLAG}
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "--collect-only", "-p", "no:cacheprovider",
                           f"--basetemp={tmp_path / 'b'}", str(path)], capture_output=True, text=True, timeout=120,
                          env=env, cwd=ROOT)
    assert done.returncode == 5 and "no tests collected" in done.stdout, done.stdout[-2000:]


# ---- the recorded run ----------------------------------------------------------------------------------------------

def test_learning_adapter_the_recorded_run_shows_change_reload_selection_and_rollback():
    """docs/quality/evidence/learning_adapter_run.json, written by scripts/learning_train_container.sh on the
    reference machine: the facts spec section 9 asks to be verified through the real path."""
    text = RUN_RECORD.read_text()
    run = json.loads(text)
    assert run["network"] == "none" and run["memory_limit"] == "10g" and "@sha256:" in run["image"]
    assert run["model"] == "<models>/qwen3-reranker-0.6b"
    assert "/home/" not in text and "--user" not in text and "/tmp/claude" not in text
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
    assert first["accuracy_difference"] == first["difference"]["accuracy"] and first["note"] == train_module.NOTE
    assert ("training" in train["parts"]["self_distillation"]) is first["teacher_better"]
    for arm in ("from_base", "continue"):
        assert [r["round"] for r in train["parts"]["rounds"][arm]] == [1, 2, 3]
