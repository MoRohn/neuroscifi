"""Probe: can the optional adapter (RECURSIVE R7-A, learning/adapter/) train here? Whether torch is importable in this
Python, whether the pinned model-server image (deploy/vllm/vllm.env, the image the adapter's run uses) and the small
model are on this computer, which device torch would use, and the memory headroom. Read-only: one `docker image
inspect` of the pinned digest (never a pull, never a container), files read, nothing written. Safe."""
import importlib.util
import json
import os
import platform
import sys
from pathlib import Path

from _common import emit, run, scrub

NAME = "train_backend"
ROOT = Path(__file__).resolve().parents[2]
SMALL_MODEL = ("qwen3-reranker-0.6b", "model.safetensors")


def _image():
    try:
        for line in (ROOT / "deploy" / "vllm" / "vllm.env").read_text().splitlines():
            key, _, value = line.strip().partition("=")
            if key == "NSF_VLLM_IMAGE" and "@sha256:" in value:
                return value.strip()
    except OSError:
        return None
    return None


def _torch() -> dict:
    if importlib.util.find_spec("torch") is None:
        return {"importable": False}
    try:
        import torch
    except Exception as e:                      # an installed package that fails to load is the fact
        return {"importable": False, "error": scrub(f"{type(e).__name__}: {e}")[:160]}
    mps = getattr(torch.backends, "mps", None)
    device = "cuda" if torch.cuda.is_available() else "mps" if (mps and mps.is_available()) else "cpu"
    return {"importable": True, "version": torch.__version__, "device": device}


def _model() -> dict:
    folder = Path.home() / ".local" / "share" / "neuroscifi" / "models" / SMALL_MODEL[0]
    weights = folder / SMALL_MODEL[1]
    if not weights.is_file():
        return {"name": SMALL_MODEL[0], "present": False}
    facts = {"name": SMALL_MODEL[0], "present": True, "bytes": weights.stat().st_size}
    try:
        facts["architectures"] = json.loads((folder / "config.json").read_text()).get("architectures")
    except (OSError, ValueError):
        facts["architectures"] = None
    return facts


def _memory() -> dict:
    if not Path("/proc/meminfo").is_file():
        pages, size = os.sysconf("SC_PHYS_PAGES"), os.sysconf("SC_PAGE_SIZE")
        return {"total_gib": round(pages * size / 2**30, 1), "available_gib": None}
    rows = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, _, value = line.partition(":")
        if value.strip().endswith("kB"):
            rows[key] = int(value.split()[0]) * 1024
    return {"total_gib": round(rows.get("MemTotal", 0) / 2**30, 1),
            "available_gib": round(rows.get("MemAvailable", 0) / 2**30, 1)}


def _gpu() -> str:
    if Path("/dev/nvidiactl").exists() or Path("/proc/driver/nvidia/version").exists():
        return "nvidia"
    if sys.platform == "darwin" and platform.machine() == "arm64":
        return "apple"
    return "none seen"


def main():
    image = _image()
    facts = {"torch_here": _torch(), "small_model": _model(), "gpu": _gpu(), "memory": _memory(),
             "image": {"ref": image}}
    if image is None:
        facts["image"]["present"] = False
    else:
        done = run(["docker", "image", "inspect", "--format", "{{.Architecture}}", image], timeout=10)
        facts["image"]["present"] = done["returncode"] == 0
        if done["returncode"] == 0:
            facts["image"]["architecture"] = done["stdout"].strip()[:32]
        else:
            facts["image"]["why"] = (done.get("error") or "not on this computer, or docker did not answer")[:160]
    usable = facts["torch_here"]["importable"] or (facts["image"]["present"] and facts["small_model"]["present"])
    emit(NAME, "ok" if usable else "unsupported", facts)


if __name__ == "__main__":
    main()
