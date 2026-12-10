"""The adapter's run on this machine: a throwaway container from the image already here (spec section 9; ADR-121).

    scripts/learning_train_container.sh [--scratch NEW_DIR] [--model DIR] [--out FILE] [--stages train,reload,tests]
                                        [--cpu] [--max-seconds S]
    scripts/learning_train_container.sh stop --scratch DIR

The image is the one the answer model's server is pinned to (deploy/vllm/vllm.env, NSF_VLLM_IMAGE, by digest): it
holds torch, transformers and safetensors, and nothing of the repository installs them. It is never pulled
(`--pull=never`; a missing image stops the run with a plain sentence). Every stage is one `docker run --rm` of its
own, one at a time, each started here and stopped here:

  - `--network none` (no network at all), `--memory 10g --memory-swap 10g` (docker's own limit: on this machine CUDA
    memory is charged to the container's cgroup, so the limit holds the GPU's share too; a cap on this process would
    hold the docker client only), a read-only root filesystem, no capabilities, no new privileges, the invoking
    user's uid and gid;
  - the repository's `src` and `tests` and its pyproject.toml, and the base model's folder, bound READ-ONLY
    (`--mount type=bind,...,readonly`); one writable scratch folder (the material, the adapters, the records, the
    scratch individual). A path holding a comma or a line break, which `--mount` would read as another option, is
    refused before docker is called;
  - the GPU through CDI (`--device nvidia.com/gpu=all`), or none with --cpu.

Stages: `train` and `reload` (learning/adapter/train.py; reload is a new container, so a new process), and `tests`
(pytest on tests/learning/test_learning_adapter_container.py inside the container, with NSF_LEARNING_CONTAINER=1:
that file collects nothing without it). The material is made here, before the first stage, by
practice_states.material() and written to the scratch folder as JSON.

The scratch folder is a new folder made for the run (tempfile.mkdtemp, prefix `learning-scratch-`, in the system's
temporary folder), or the folder --scratch names, which must not exist yet; either way it is removed when the run
ends. Its path is printed first, for `stop`.

A stage stops when asked: `stop` writes STOP in the scratch folder, which the trainer checks before every step; a
stage past its time limit, or this process interrupted, stops ITS OWN container by the random name it gave it
(docker stop <name>). Nothing here touches any other container.

The run record (docs/quality/evidence/learning_adapter_run.json by default) is the stages' records with what ran
where: the image, the command lines, the seconds and the exit status of each stage. Paths are written as `.` (the
repository), `<models>` (the models' folder) and `<scratch>`, and the uid and gid are left out. The record is
written to --out only when every stage passed; otherwise beside it, with the suffix `.failed`, so a failed or
interrupted run never replaces a recorded one.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import practice_states, render

ROOT = Path(__file__).resolve().parents[4]
IMAGE_FILE = ROOT / "deploy" / "vllm" / "vllm.env"
IMAGE_KEY = "NSF_VLLM_IMAGE"
MODEL = Path.home() / ".local" / "share" / "neuroscifi" / "models" / "qwen3-reranker-0.6b"
SCRATCH_PREFIX = "learning-scratch-"
OUT = ROOT / "docs" / "quality" / "evidence" / "learning_adapter_run.json"
MEMORY = "10g"
FLAG = "NSF_LEARNING_CONTAINER"
CONTAINER_TESTS = "tests/learning/test_learning_adapter_container.py"
STAGES = ("train", "reload", "tests")
STAGE_SECONDS = {"train": 600, "reload": 240, "tests": 300}     # the runner's limit per container


def image(env_file: Path = IMAGE_FILE) -> str:
    """The pinned image named in deploy/vllm/vllm.env (by digest; anything else is refused)."""
    for line in env_file.read_text().splitlines():
        key, _, value = line.strip().partition("=")
        if key == IMAGE_KEY:
            value = value.strip().strip('"').strip("'")
            if "@sha256:" not in value:
                raise ValueError(f"{IMAGE_KEY} is not pinned by digest")
            return value
    raise ValueError(f"no {IMAGE_KEY} in {env_file.name}")


def stage_args(stage: str, max_seconds: float, cpu: bool) -> list:
    if stage == "tests":
        return ["-m", "pytest", "-q", "-p", "no:cacheprovider", "--basetemp=/tmp/pt", CONTAINER_TESTS]
    args = ["-m", "neuroscifi.learning.adapter.train", "--stage", stage, "--model", "/model", "--scratch",
            "/scratch", "--max-seconds", str(max_seconds)]
    if stage == "train":
        args += ["--material", "/scratch/material.json"]
    if cpu:
        args += ["--device", "cpu"]
    return args


def _bind(source: Path, target: str, readonly: bool = True) -> list:
    text = str(source)
    if "," in text or "\n" in text or "\r" in text:
        raise ValueError("a path with a comma or a line break cannot be bound into the container; move it")
    return ["--mount", f"type=bind,source={text},target={target}" + (",readonly" if readonly else "")]


def command(*, stage: str, name: str, image_ref: str, repo: Path, model: Path, scratch: Path, user: str,
            cpu: bool = False, max_seconds: float = 480) -> list:
    """The `docker run` argv of one stage (module docstring)."""
    if stage not in STAGES:
        raise ValueError(f"no stage {stage!r}")
    return ["docker", "run", "--rm", "--pull=never", "--name", name,
            "--network", "none", "--memory", MEMORY, "--memory-swap", MEMORY,
            "--user", user, "--read-only", "--tmpfs", "/tmp:rw,nosuid,nodev,size=1g,mode=1777",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            *([] if cpu else ["--device", "nvidia.com/gpu=all"]),
            *_bind(repo / "src", "/repo/src"), *_bind(repo / "tests", "/repo/tests"),
            *_bind(repo / "pyproject.toml", "/repo/pyproject.toml"), *_bind(model, "/model"),
            *_bind(scratch, "/scratch", readonly=False), "-w", "/repo",
            "-e", "PYTHONPATH=/repo/src", "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "HOME=/tmp",
            "-e", "HF_HUB_OFFLINE=1", "-e", "TRANSFORMERS_OFFLINE=1", "-e", "CUBLAS_WORKSPACE_CONFIG=:4096:8",
            "-e", f"{FLAG}=1", "--entrypoint", "python3", image_ref, *stage_args(stage, max_seconds, cpu)]


def shown(items: list, *, repo: Path = ROOT, model: Path = MODEL, scratch: Path | None = None) -> list:
    """`items` as the record writes them: `.` for the repository, `<models>` for the models' folder, `<scratch>`
    for the scratch folder, and no `--user` with its ids."""
    swaps = [(str(scratch), "<scratch>")] if scratch is not None else []
    swaps += [(str(Path(model).parent), "<models>"), (str(repo), ".")]
    out, skip = [], False
    for item in items:
        if skip:
            skip = False
            continue
        if item == "--user":
            skip = True
            continue
        for old, new in swaps:
            item = item.replace(old, new)
        out.append(item)
    return out


def _stop_container(name: str) -> None:
    subprocess.run(["docker", "stop", "--time", "10", name], capture_output=True, timeout=60)


def _interrupt(signum, frame):
    raise KeyboardInterrupt


def run_stage(argv: list, name: str, limit: float, show=shown) -> dict:
    """Run one container; stop it (by its own name) past `limit` seconds or when this process is interrupted."""
    started = time.monotonic()
    process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    previous = signal.signal(signal.SIGTERM, _interrupt)
    stopped = None
    try:
        output, _ = process.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        stopped = f"past its {limit:g} s"
    except KeyboardInterrupt:
        stopped = "interrupted"
    finally:
        signal.signal(signal.SIGTERM, previous)
    if stopped:
        _stop_container(name)
        output, _ = process.communicate()
    return {"returncode": process.returncode, "seconds": round(time.monotonic() - started, 3), "stopped": stopped,
            "tail": show([line for line in (output or "").splitlines() if line.strip()][-12:])}


def failed_path(out: Path) -> Path:
    return out.with_name(out.name + ".failed")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", nargs="?", choices=("run", "stop"), default="run")
    parser.add_argument("--scratch")
    parser.add_argument("--model", default=str(MODEL))
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument("--stages", default=",".join(STAGES))
    parser.add_argument("--cpu", action="store_true")
    parser.add_argument("--max-seconds", type=float, default=480)
    args = parser.parse_args(argv)
    model = Path(args.model)
    if args.action == "stop":
        if not args.scratch or not Path(args.scratch).is_dir():
            parser.error("stop needs --scratch, the folder the run printed")
        (Path(args.scratch) / "STOP").write_text("stop\n")
        print("asked the running stage to stop")
        return 0
    stages = [s for s in args.stages.split(",") if s]
    if not set(stages) <= set(STAGES):
        parser.error(f"--stages takes {', '.join(STAGES)}")
    if not (model / "config.json").exists():
        print("no model at the folder given", file=sys.stderr)
        return 2
    if args.scratch and Path(args.scratch).exists():
        parser.error("--scratch must name a folder that does not exist yet (it is removed when the run ends)")
    ref = image()
    found = subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", ref], capture_output=True,
                           text=True, timeout=30)
    if found.returncode != 0:
        print(f"the image {ref} is not on this computer; it is never pulled here", file=sys.stderr)
        return 2
    if args.scratch:
        scratch = Path(args.scratch)
        scratch.mkdir(parents=True, mode=0o700)
    else:
        scratch = Path(tempfile.mkdtemp(prefix=SCRATCH_PREFIX))
    print(f"scratch: {scratch}", flush=True)

    def show(items):
        return shown(items, repo=ROOT, model=model, scratch=scratch)
    record = {"stages": {}}
    started = time.monotonic()
    try:
        made = time.monotonic()
        (scratch / "material.json").write_text(json.dumps(practice_states.material()))
        record.update({
            "what": "the optional adapter's run (RECURSIVE R7-A): low-rank adapter on the 0.6B model, trained on "
                    "generated practice decisions only, in a throwaway container",
            "material": {"generator": "learning.adapter.practice_states (the adapter's own; learning/practice.py "
                                      "had not landed)", "seconds": round(time.monotonic() - made, 3)},
            "image": ref, "image_id": found.stdout.strip(), "model": show([str(model)])[0],
            "template_digest": render.template_digest(), "memory_limit": MEMORY, "network": "none",
            "device_requested": "cpu" if args.cpu else "cuda"})
        user = f"{os.getuid()}:{os.getgid()}"
        for stage in stages:
            name = f"nsf-learning-adapter-{stage}-{secrets.token_hex(4)}"
            argv = command(stage=stage, name=name, image_ref=ref, repo=ROOT, model=model, scratch=scratch,
                           user=user, cpu=args.cpu, max_seconds=args.max_seconds)
            result = run_stage(argv, name, STAGE_SECONDS[stage], show)
            result["command"] = " ".join(show(argv))
            path = scratch / f"record-{stage}.json"
            if stage != "tests" and path.exists():
                result["record"] = json.loads(path.read_text())
            record["stages"][stage] = result
            print(f"{stage}: exit {result['returncode']} in {result['seconds']} s"
                  + (f" (stopped: {result['stopped']})" if result["stopped"] else ""), flush=True)
            if result["returncode"] != 0:
                break
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
        record["wall_seconds"] = round(time.monotonic() - started, 3)
        passed = [s for s, r in record["stages"].items() if r["returncode"] == 0] == stages
        out = Path(args.out) if passed else failed_path(Path(args.out))
        out.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n")
        print(f"record: {show([str(out)])[0]}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
