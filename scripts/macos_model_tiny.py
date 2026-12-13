#!/usr/bin/env python3
"""The local model's path on GitHub's macOS runner with the tiny random model (package MS-24t), step by step; each step
writes its evidence (JSON) into --evidence and ends 0 when it holds. .github/workflows/macos-model.yml runs them in
order for llama.cpp, .github/workflows/macos-model-metal.yml for vllm-metal (--provider vllm-metal, package MS-24a).
The runner has 7 GB of memory, so the real file is never made there. For llama.cpp, Apple's GPU is not used there:
the server runs on the processor (the Metal build is compiled, and is not run). vllm-metal runs on Apple's GPU only
(MLX's Metal device): on the runner's virtual GPU when MLX finds one, else it is recorded "cannot start on the runner".

  build --metal 0|1   llama-server built by machine/darwin/model.py's LlamaServer.install_runtime from the pinned source
                      (deploy/macos/model/source.json), with or without Metal: the program, its marker and its sha256
  converter           the conversion's Python environment (deploy/macos/model/convert/requirements.lock, every wheel by
                      its hash), as the real conversion makes it
  tiny --work DIR     the pinned source archive fetched and checked, then scripts/weights/make_tiny_qwen3moe.py --check
                      in that environment: the safetensors and GGUF files must be the bytes Linux made (pins in
                      scripts/weights/tiny_qwen3moe.json); then tokenizer_identity.py on the GGUF and the X6 reference
                      rendered by transformers (scripts/weights/render_ids.py)
  serve --work DIR    the launcher's settings for the tiny file and the two launchd agents (llama-server under
                      model.sb on its Unix socket, the front under front.sb on 127.0.0.1:8811), started, waited for
  probe --work DIR    the model's contract rows with random weights (L4 and L5 asked of the runtime's grammar), the
                      tiny file's catalog line (X5) and the transformers reference (X6); exit 1 when a row of L1-L5,
                      L10, X1-X6 does not pass, 3 when the service cannot start on the runner
  stop                both agents stopped
  runtime             vllm-metal only: its Python environment (deploy/macos/model/metal/requirements.lock, every wheel
                      by its hash, and mlx-lm built from its pinned archive), as setup makes it; the versions it holds
  metal               vllm-metal only: one MLX operation on Apple's GPU in that environment, outside any sandbox and
                      under model-vllm.sb: "works", "refused under the profile" or "cannot check" (no GPU outside either)

--provider (llama-cpp, the default, or vllm-metal) names the provider of serve, probe and stop.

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
TINY = json.loads((ROOT / "scripts" / "weights" / "tiny_qwen3moe.json").read_text(encoding="utf-8"))
ROWS = ("L1", "L2", "L3", "L4", "L5", "L10", "X1", "X2", "X3", "X4", "X5", "X6")     # the rows MS-24t records
PORT = 8811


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


def _server(metal=False, provider="llama-cpp"):
    from neuroscifi.machine.darwin import model, model_metal
    from neuroscifi.machine.darwin.providers import FromData
    found = next(p for p in FromData(choice=dict).for_service("model") if p.id == provider)
    if provider == "vllm-metal":
        return model_metal.VllmMetal(found, repo=ROOT)
    return model.LlamaServer(found, repo=ROOT, metal=metal)


def _line() -> dict:
    return {"path": TINY["gguf"]["path"], "size": TINY["gguf"]["size"], "sha256": TINY["gguf"]["sha256"]}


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
                "version": (_run([program, "--version"], 60).stderr or "").strip().splitlines()[-4:]}
    _write(a.evidence, f"build-{'metal' if native.metal else 'cpu'}.json", out)
    return 0 if why is None else 1


def converter(a) -> int:
    native = _server()
    began = time.monotonic()
    why = native.install_converter(Path.home(), run=_run, which=_which)
    out = {"ok": why is None, "detail": why, "seconds": round(time.monotonic() - began),
           "lock_sha256": _sha256(native.convert_lock())}
    if why is None:
        python = native.convert_env(Path.home()) / "bin" / "python"
        done = _run([python, "-I", "-c", "import torch, transformers, numpy, sentencepiece; print(torch.__version__, "
                     "transformers.__version__, numpy.__version__, sentencepiece.__version__)"], 300)
        out["versions"] = done.stdout.strip() or done.stderr.strip()[-300:]
    _write(a.evidence, "converter.json", out)
    return 0 if why is None else 1


def runtime(a) -> int:
    native = _server(provider="vllm-metal")
    began = time.monotonic()
    why = native.install_runtime(Path.home(), run=_run, which=_which)
    out = {"ok": why is None, "detail": why, "seconds": round(time.monotonic() - began),
           "lock_sha256": _sha256(native.lock()), "build_lock_sha256": _sha256(native.build_lock())}
    if why is None:
        venv = native.place("venv", Path.home())
        du = _run(["du", "-sk", venv], 300)
        out["venv_bytes"] = int(du.stdout.split()[0]) * 1024 if du.returncode == 0 and du.stdout.split() else None
        out["marker"] = native.marker(Path.home()).read_text(encoding="ascii").strip()
        done = _run([native.python(Path.home()), "-I", "-c", VERSIONS], 600)
        out["versions"] = done.stdout.strip() or done.stderr.strip()[-600:]
    _write(a.evidence, "runtime.json", out)
    return 0 if why is None else 1


VERSIONS = """
import json, importlib.metadata as m
names = ("vllm", "vllm-metal", "mlx", "mlx-metal", "mlx-lm", "torch", "transformers", "tokenizers", "xgrammar", "gguf")
print(json.dumps({n: m.version(n) for n in names}, sort_keys=True))
"""

METAL_CHECK = """
import json
out = {}
try:
    import mlx.core as mx
    out["mlx"] = mx.__version__
    out["available"] = bool(mx.metal.is_available())
    if out["available"]:
        out["device"] = {k: (v if isinstance(v, (int, float, str)) else str(v)) for k, v in mx.metal.device_info().items()}
        x = mx.ones((1024,), dtype=mx.bfloat16, stream=mx.gpu) * 2
        out["sum"] = float(mx.sum(x.astype(mx.float32), stream=mx.gpu).item())
        out["ok"] = out["sum"] == 2048.0
except Exception as error:
    out["error"] = type(error).__name__ + ": " + str(error)[:300]
print(json.dumps(out))
"""


def metal(a) -> int:
    """One MLX operation on Apple's GPU, outside any sandbox and under model-vllm.sb with the server's own values and
    environment: the evidence says whether vllm-metal can run here at all, and under its profile."""
    import tempfile
    native = _server(provider="vllm-metal")
    launch = _launcher()
    config = launch.read_config(_settings(a))
    launch.own_folder(config["cache"])
    launch.own_folder(config["sockets"])
    env = launch.server_env(config)
    os.makedirs(env["TMPDIR"], exist_ok=True)
    plain = [str(native.python(Path.home())), "-I", "-B", "-c", METAL_CHECK]
    contained = launch.base.contain_module().contain(plain, "model-vllm", launch.server_values(config))
    out = {}
    with tempfile.TemporaryDirectory(prefix="nsf-mlx-") as scratch:
        alone = {**env, "HOME": scratch, "TMPDIR": scratch, "XDG_CACHE_HOME": scratch}
        for name, argv, given in (("outside", plain, alone), ("inside", contained, env)):
            done = subprocess.run(argv, capture_output=True, text=True, timeout=600, env=given, cwd="/")
            last = (done.stdout or "").strip().splitlines()[-1:] or ["{}"]
            try:
                found = json.loads(last[0])
            except ValueError:
                found = {"error": "no JSON: " + last[0][:300]}
            if done.returncode != 0:
                found.setdefault("error", f"exit status {done.returncode}: " + (done.stderr or "").strip()[-400:])
            out[name] = found
    out["verdict"] = ("works" if out["inside"].get("ok") else "refused under the profile") \
        if out["outside"].get("ok") else "cannot check"
    _write(a.evidence, "metal.json", out)
    return 0 if out["verdict"] == "works" else 3


def _launcher():
    import importlib.util
    path = ROOT / "deploy" / "macos" / "model" / "vllm_metal_launch.py"
    spec = importlib.util.spec_from_file_location("nsf_vllm_metal_launch", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _settings(a) -> Path:
    """The vllm-metal launcher's settings for the tiny model, written (with its agents) by VllmMetal.configure."""
    native = _server(provider="vllm-metal")
    home = Path.home()
    native.configure(home, _where_metal(a.work), run=_run)
    path = native.place("config", home)
    return path


def _lines(folder) -> list:
    return [{"path": p.name, "size": p.stat().st_size, "sha256": _sha256(p)} for p in sorted(Path(folder).iterdir())
            if p.is_file() and p.suffix != ".safetensors"]


def _where_metal(work) -> dict:
    home = Path.home()
    folder = Path(work) / "tiny-qwen3moe"
    return {"model": str(Path(work)), "file": TINY["gguf"]["path"], "port": PORT, "served_name": TINY["served"],
            "key_file": str(home / ".config" / "neuroscifi" / "inference" / "api_key"), "files": [_line()],
            "config_dir": str(folder), "config_files": _lines(folder), "kv_bytes": 64 << 20, "max_len": 4096,
            "max_seqs": 2, "batched_tokens": 4096, "scheduling": "priority", "tool_parser": "hermes"}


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
    made = _run([python, "-I", ROOT / "scripts" / "weights" / "make_tiny_qwen3moe.py", "--work", work, "--source",
                 tree, "--python", python, "--check", "--record", work / "tiny-record.json"], 1800)
    record = json.loads((work / "tiny-record.json").read_text()) if (work / "tiny-record.json").exists() else None
    out = {"ok": made.returncode == 0, "exit": made.returncode, "seconds": round(time.monotonic() - began),
           "record": record, "pins": {"safetensors_sha256": TINY["safetensors_sha256"], "gguf": TINY["gguf"]},
           "stderr_tail": made.stderr.strip().splitlines()[-8:]}
    _write(a.evidence, "tiny.json", out)
    if made.returncode != 0:
        return 1
    folder = work / "tiny-qwen3moe"
    identity = _run([sys.executable, "-I", ROOT / "scripts" / "weights" / "tokenizer_identity.py", "gguf",
                     work / TINY["gguf"]["path"], "--tokenizer", folder], 300)
    (Path(a.evidence) / "tokenizer-identity-gguf.json").write_text(identity.stdout)
    files = _run([sys.executable, "-I", ROOT / "scripts" / "weights" / "tokenizer_identity.py", "files"], 60)
    (Path(a.evidence) / "tokenizer-identity-files.json").write_text(files.stdout)
    ids = work / "x6-ids.json"
    ids.unlink(missing_ok=True)
    rendered = _run([python, "-I", ROOT / "scripts" / "weights" / "render_ids.py", "--tokenizer", folder, "--out",
                     ids], 600)
    _write(a.evidence, "identity.json", {"gguf_exit": identity.returncode, "files_exit": files.returncode,
                                         "render_exit": rendered.returncode,
                                         "render_stderr": rendered.stderr.strip().splitlines()[-4:]})
    return 0 if identity.returncode == 0 and rendered.returncode == 0 else 1


def _where(work) -> dict:
    home = Path.home()
    return {"model": str(Path(work)), "file": TINY["gguf"]["path"], "port": PORT, "served_name": TINY["served"],
            "key_file": str(home / ".config" / "neuroscifi" / "inference" / "api_key"), "files": [_line()],
            "ctx": 2 * 4096, "slots": 2, "max_len": 4096}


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
    native = _server(provider=a.provider)
    home = Path.home()
    if a.provider == "vllm-metal":
        _settings(a)
        configured = {"metal": True}
    else:
        configured = native.configure(home, _where(a.work), run=_run)
    started = native.start(run=_run)
    answers = started["ok"] and _health(a.timeout)
    state = native.state(home, _where(a.work))
    out = {"provider": a.provider, "configured": configured, "started": started, "answers": answers,
           "state": {k: (v if isinstance(v, (str, bool, int, float, type(None))) else str(v)) for k, v in state.items()},
           "verdict": "running" if answers else "cannot start on the runner"}
    _write(a.evidence, "serve.json", out)
    return 0 if answers else 3


def probe(a) -> int:
    from neuroscifi.stack import contract, weights
    from neuroscifi.stack.contract import render
    if not _health(5):
        _write(a.evidence, "probe.json", {"verdict": "cannot start on the runner", "rows": {}})
        return 3
    ids = json.loads((Path(a.work) / "x6-ids.json").read_text(encoding="utf-8"))["conversations"]
    by_id = {c["id"]: c for c in render.conversations()}
    tokenize = [{"conversation": cid, "count": len(t), "ids_sha256": render.digest(t),
                 "conversation_sha256": by_id[cid]["sha256"], "blocks": render.blocks(t)} for cid, t in ids.items()]
    reference = render.reference(tokenize, TINY["served"], {"machine": "the same runner, Hugging Face transformers",
                                                            "date": time.strftime("%Y-%m-%d"), "commit": "",
                                                            "command": "scripts/weights/render_ids.py"})
    real = weights.catalog()
    entry = {"service": "model", "served": TINY["served"], "repo": "none (random weights, MS-24t)",
             "revision": "none", "licence": "Apache-2.0 (the tokenizer)", "files": [_line()]}
    weights.catalog = lambda: {**real, TINY["served"]: entry}     # this process only: the tiny file's catalog line
    endpoints = {"model": ("127.0.0.1", a.port)} if a.port != PORT else None
    keys = {"model": Path(a.key)} if a.key else None
    report = contract.probe(["model"], random_weights=True, reference={TINY["served"]: reference},
                            expected={"model": TINY["served"]}, endpoints=endpoints, keys=keys)
    rows = {r["row"]: {"status": r["status"], "detail": r["detail"]} for r in report["services"][0]["results"]}
    bad = [row for row in ROWS if rows.get(row, {}).get("status") != "pass"]
    out = {"verdict": "passed" if not bad else "not passed", "not_passed": bad,
           "rows": {row: rows.get(row, {"status": "not in the report"}) for row in ROWS},
           "other_rows": {k: v for k, v in rows.items() if k not in ROWS}, "exit": report["exit"],
           "tokenize_count": len(report.get("tokenize", []))}
    out["provider"] = a.provider
    if {"L4", "L5"} & set(bad):
        out["answers"] = _answers(a)
    _write(a.evidence, "probe.json", out)
    (Path(a.evidence) / "probe-report.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    return 0 if not bad else 1


def _answers(a) -> dict:
    """What the server wrote for L4 and L5's requests (random weights), when a row did not pass: the evidence of why
    (the rows themselves keep only the answer's shape)."""
    import types
    from neuroscifi.stack.contract import model as rows
    ctx = types.SimpleNamespace(served=lambda: TINY["served"], random_weights=True)
    fmt = {"type": "json_schema", "json_schema": {"name": "nsf_contract_l4", "schema": rows.L4_SCHEMA, "strict": True}}
    asks = {"L4": rows._chat(ctx, messages=[{"role": "user", "content": rows.L4_PROMPT}], response_format=fmt,
                             max_tokens=rows.RANDOM_TOKENS),
            "L5": rows._l5_payload(ctx, False)}
    # the same L4 request with the grammar's white space off (vLLM's per-request structured_outputs): whether the
    # schema holds once random weights cannot spend their tokens on white space
    asks["L4 compact"] = {**asks["L4"], "structured_outputs": {"disable_any_whitespace": True}}
    key = Path(a.key or Path.home() / ".config" / "neuroscifi" / "inference" / "api_key").read_text().strip()
    out, opener = {}, urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for row, payload in asks.items():
        request = urllib.request.Request(f"http://127.0.0.1:{a.port}/v1/chat/completions",
                                         data=json.dumps(payload).encode(), method="POST",
                                         headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        try:
            with opener.open(request, timeout=120) as reply:
                body = json.loads(reply.read())
            choice = body["choices"][0]
            out[row] = {"finish_reason": choice.get("finish_reason"), "usage": body.get("usage"),
                        "content": (choice["message"].get("content") or "")[:800],
                        "tool_calls": choice["message"].get("tool_calls")}
        except (OSError, ValueError, KeyError, IndexError) as error:
            out[row] = {"error": f"{type(error).__name__}: {str(error)[:300]}"}
    return out


def stop(a) -> int:
    native = _server(provider=a.provider)
    done = native.stop(run=_run)
    _write(a.evidence, "stop.json", done)
    return 0 if done["ok"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("step", choices=("build", "converter", "tiny", "serve", "probe", "stop", "runtime", "metal"))
    ap.add_argument("--evidence", type=Path, required=True)
    ap.add_argument("--work", type=Path, help="tiny, serve, probe: the folder the tiny model is made in")
    ap.add_argument("--metal", choices=("0", "1"), default="0", help="build: with Metal (1) or without (0)")
    ap.add_argument("--timeout", type=float, default=600.0, help="serve: seconds to wait for /health")
    ap.add_argument("--port", type=int, default=PORT, help="probe: the front's port (another machine's test only)")
    ap.add_argument("--key", help="probe: a key file to use instead of the product's (another machine's test only)")
    ap.add_argument("--provider", choices=("llama-cpp", "vllm-metal"), default="llama-cpp",
                    help="serve, probe, stop: the local model's provider")
    a = ap.parse_args(argv)
    if a.step in ("tiny", "serve", "probe", "metal") and a.work is None:
        ap.error(f"{a.step} needs --work")
    return {"build": build, "converter": converter, "tiny": tiny, "serve": serve, "probe": probe,
            "stop": stop, "runtime": runtime, "metal": metal}[a.step](a)


if __name__ == "__main__":
    os.umask(0o022)
    sys.exit(main())
