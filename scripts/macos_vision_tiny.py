#!/usr/bin/env python3
"""The vision model's path on GitHub's macOS runner with the tiny random model (package mac-vision), step by step; each
step writes its evidence (JSON) into --evidence and ends 0 when it holds. .github/workflows/macos-vision.yml runs them
in order. The runner has 7 GB of memory, so the real files are never made there; Apple's GPU is not there either, so
the server runs on the processor (the Metal build is compiled, and is not run).

  build --metal 0|1   llama-server built by machine/darwin/vision.py's VisionServer.install_runtime (the local model's
                      pinned source and options, deploy/macos/model/source.json, in the vision model's own
                      environment), with or without Metal: the program, its marker and its sha256
  converter           the conversion's Python environment (deploy/macos/model/convert/requirements.lock, every wheel by
                      its hash), as the real conversion makes it
  tiny --work DIR     the pinned source archive fetched and checked, then scripts/weights/make_tiny_qwen35vl.py --check
                      in that environment: the safetensors and both converted files must be the bytes Linux made (pins
                      in scripts/weights/tiny_qwen35vl.json)
  serve --work DIR    the launcher's settings for the two tiny files and the two launchd agents (llama-server with its
                      image part under model.sb on its Unix socket, the front, kind vision, under front.sb on
                      127.0.0.1:8826), started, waited for
  probe --work DIR    the vision model's rows (stack/native_vision.py: VM1 the key, VM2 one screenshot and the grounding
                      schema through the product's own client, VM3 the image limit and no video, VM4 the files served);
                      exit 1 when a row does not pass, 3 when the service cannot start on the runner
  stop                both agents stopped

A step that cannot run says so in its evidence ("cannot start on the runner"), never "passed"."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
TINY = json.loads((ROOT / "scripts" / "weights" / "tiny_qwen35vl.json").read_text(encoding="utf-8"))
PORT = 8826


def _run(argv, timeout):
    return subprocess.run([str(a) for a in argv], capture_output=True, text=True, timeout=timeout)


def _which(name):
    return shutil.which(name)


def _write(evidence, name, data) -> None:
    Path(evidence).mkdir(parents=True, exist_ok=True)
    (Path(evidence) / name).write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(data, indent=1, sort_keys=True))


def _sha256(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def _server(metal=False):
    from neuroscifi.machine.darwin import vision
    from neuroscifi.machine.darwin.providers import FromData
    provider = next(p for p in FromData().for_service("vision") if p.id == "llama-cpp-vision")
    return vision.VisionServer(provider, repo=ROOT, metal=metal)


def _lines() -> list:
    from neuroscifi.machine.darwin import vision
    return [{k: TINY["files"][entry][k] for k in ("path", "size", "sha256")} for entry in vision.MADE]


def build(a) -> int:
    native = _server(metal=a.metal == "1")
    began = time.monotonic()
    why = native.install_runtime(Path.home(), run=_run, which=_which)
    out = {"metal": native.metal, "cmake_args": native.cmake_args(), "seconds": round(time.monotonic() - began),
           "ok": why is None, "detail": why}
    if why is None:
        program = native.program(Path.home())
        out |= {"program_sha256": _sha256(program), "program_bytes": program.stat().st_size,
                "marker": native.marker(Path.home()).read_text(encoding="ascii").strip(),
                "help_mmproj": "--mmproj" in (_run([program, "--help"], 60).stdout or "")}
    _write(a.evidence, f"build-{'metal' if native.metal else 'cpu'}.json", out)
    return 0 if why is None else 1


def converter(a) -> int:
    native = _server()
    began = time.monotonic()
    why = native.install_converter(Path.home(), run=_run, which=_which)
    out = {"ok": why is None, "detail": why, "seconds": round(time.monotonic() - began),
           "lock_sha256": _sha256(native.convert_lock())}
    _write(a.evidence, "converter.json", out)
    return 0 if why is None else 1


def tiny(a) -> int:
    native = _server()
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    source = native.source()
    archive = work / "llama.cpp.tar.gz"
    if not archive.exists():
        failed = native.fetch(source["url"], archive, source["sha256"], source["size"])
        if failed:
            _write(a.evidence, "tiny.json", {"ok": False, "detail": failed})
            return 1
    tree = work / "src" / source["top"]
    if not tree.is_dir():
        with tarfile.open(archive) as tar:
            tar.extractall(work / "src", filter="data")
    python = native.convert_env(Path.home()) / "bin" / "python"
    began = time.monotonic()
    made = _run([python, "-I", ROOT / "scripts" / "weights" / "make_tiny_qwen35vl.py", "--work", work, "--source",
                 tree, "--python", python, "--check", "--record", work / "tiny-record.json"], 1800)
    record = json.loads((work / "tiny-record.json").read_text()) if (work / "tiny-record.json").exists() else None
    out = {"ok": made.returncode == 0, "exit": made.returncode, "seconds": round(time.monotonic() - began),
           "record": record, "pins": {"safetensors_sha256": TINY["safetensors_sha256"], "files": TINY["files"]},
           "stderr_tail": made.stderr.strip().splitlines()[-8:]}
    _write(a.evidence, "tiny.json", out)
    return 0 if made.returncode == 0 else 1


def _where(work) -> dict:
    from neuroscifi.machine.darwin import vision
    from neuroscifi.stack import weights
    home = Path.home()
    return {"model": str(Path(work)), "file": weights.converted(vision.WEIGHTS)["file"],
            "projector": weights.converted(vision.PROJECTOR)["file"], "port": PORT, "served_name": TINY["served"],
            "key_file": str(home / ".config" / "neuroscifi" / "inference" / "vision_api_key"), "files": _lines(),
            "ctx": 2 * 4096, "slots": 2, "max_len": 4096, "image_min_tokens": 64, "image_max_tokens": 4096,
            "max_images": 2}


def _health(timeout) -> bool:
    end = time.monotonic() + timeout
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while time.monotonic() < end:
        try:
            with opener.open(f"http://127.0.0.1:{PORT}/health", timeout=2) as answer:
                if answer.status == 200:
                    return True
        except OSError:
            pass
        time.sleep(2)
    return False


def serve(a) -> int:
    native = _server()
    home = Path.home()
    configured = native.configure(home, _where(a.work), run=_run)
    started = native.start(run=_run)
    answers = started["ok"] and _health(a.timeout)
    state = native.state(home, _where(a.work))
    out = {"configured": configured, "started": started, "answers": answers,
           "state": {k: (v if isinstance(v, (str, bool, int, float, type(None))) else str(v)) for k, v in state.items()},
           "verdict": "running" if answers else "cannot start on the runner"}
    _write(a.evidence, "serve.json", out)
    return 0 if answers else 3


def probe(a) -> int:
    from neuroscifi.stack import native_vision
    if not _health(5):
        _write(a.evidence, "probe.json", {"verdict": "cannot start on the runner", "rows": {}})
        return 3
    where = _where(a.work)
    began = time.monotonic()
    rows = native_vision.rows(PORT, where["key_file"], TINY["served"], where["files"], max_images=2, timeout=600.0)
    bad = [row for row in native_vision.ROWS if rows.get(row, {}).get("status") != "pass"]
    out = {"verdict": "passed" if not bad else "not passed", "not_passed": bad, "rows": rows,
           "seconds": round(time.monotonic() - began, 1)}
    _write(a.evidence, "probe.json", out)
    return 0 if not bad else 1


def stop(a) -> int:
    native = _server()
    done = native.stop(run=_run)
    _write(a.evidence, "stop.json", done)
    return 0 if done["ok"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("step", choices=("build", "converter", "tiny", "serve", "probe", "stop"))
    ap.add_argument("--evidence", type=Path, required=True)
    ap.add_argument("--work", type=Path, help="tiny, serve, probe: the folder the tiny model is made in")
    ap.add_argument("--metal", choices=("0", "1"), default="0", help="build: with Metal (1) or without (0)")
    ap.add_argument("--timeout", type=float, default=600.0, help="serve: seconds to wait for /health")
    a = ap.parse_args(argv)
    if a.step in ("tiny", "serve", "probe") and a.work is None:
        ap.error(f"{a.step} needs --work")
    return {"build": build, "converter": converter, "tiny": tiny, "serve": serve, "probe": probe,
            "stop": stop}[a.step](a)


if __name__ == "__main__":
    os.umask(0o022)
    sys.exit(main())
