"""The local model on a Mac through vllm-metal (package MS-24a): deploy/macos/providers.json's `vllm-metal`, run natively.

vLLM with its community Metal plugin (vllm-metal, Apache-2.0; Apple's MLX underneath), installed into a Python
environment of its own from wheels pinned by sha256 (deploy/macos/model/metal/requirements.lock: vLLM 0.35.0's macOS
wheel and vllm-metal 0.35.0's, both from their publishers' GitHub releases, and every other wheel), plus mlx-lm, which
the plugin asks from a git commit: built here, offline, from GitHub's archive of that commit pinned by sha256
(deploy/macos/model/metal/source.json) with build tools pinned by their hashes (build.lock). No compiler is needed:
every wheel is prebuilt and mlx-lm is Python only.

It serves the same file as llama.cpp (package MS-24b): Qwen3-30B-A3B-Instruct-2507 as the 8-bit GGUF file (Q8_0) made
on this Mac by llama.cpp's converter (MS-23, owner decision D3; the conversion is LlamaServer's, unchanged), which
vllm-metal reads as MLX 8-bit weights. A GGUF file carries no Hugging Face config, so the model's config, tokenizer,
chat template and generation settings come from the pinned 16-bit revision's own small files (the catalog's
CONFIG_ENTRY, each checked by sha256). It runs on a Unix socket (vLLM's --uds) by deploy/macos/model/
vllm_metal_launch.py under deploy/macos/sandbox/model-vllm.sb, behind deploy/macos/front.py on the Spark's model port,
supervised by the local model's own launchd agents (`neuroscifi.model`, `neuroscifi.model-front`): one local model
server at a time, whichever provider setup chose. Switching writes this provider's agents over the other's after
stopping them.

Everything that runs a command goes through the caller's `run(argv, timeout)` (stack.Host.run); nothing here imports
feature code."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys
import tarfile

from . import asr as _asr
from . import model as _model

GIB = _asr.GIB
CONFIG_ENTRY = "qwen3-30b-a3b-instruct-2507-config"     # the catalog's config, tokenizer and template files
LAUNCHER = "vllm_metal_launch.py"
EXIT_TIMEOUT = 30                   # seconds launchd gives the server's launcher to stop vLLM (configure)
RUNTIME_DOWNLOAD = 560_000_000      # bytes to download: the lock's wheels for macOS 15 on Apple silicon add up to 520 MB
#                                     (PyPI's and GitHub's sizes of the files their hashes name: torch 2.14.0, vLLM,
#                                     MLX and its Metal library, OpenCV ...), with the build tools, mlx-lm's archive and
#                                     uv's CPython 3.12.16 (25 MB)
RUNTIME_DISK = 2_700_000_000        # bytes on disk: the environment, compiled, measured at 2.54 GB on GitHub's macOS
#                                     runner (run 49102690341), and uv's CPython (71 MB)
CONFIG_DOWNLOAD = 16_000_000        # the config, tokenizer and template files (the catalog's CONFIG_ENTRY)
INSTALL_TIMEOUT = 3600.0
BUILD_TIMEOUT = 900.0
START_WINDOW = 1200.0               # seconds a started server may take to answer: the launcher hashes the 32 GB file,
#                                     then vLLM loads it (both processes start), sizes its KV cache and MLX compiles its
#                                     kernels; not measured on a Mac
CAP_GIB = 60.0                      # the watchdog's cap of vLLM's processes together: the file (32.5 GB), the KV cache
#                                     the settings give (13 GB on the Spark's figures), MLX's and PyTorch's working
#                                     memory; not measured


class VllmMetal(_model.LlamaServer):
    """The provider `vllm-metal` on this Mac. The conversion, the key, the agents' labels and their state are
    LlamaServer's (the same file, the same port, the same agents); the program and its settings are its own."""

    START_WINDOW = START_WINDOW
    FOLDERS = (_model.WEIGHTS, CONFIG_ENTRY)
    RUNTIME_DOWNLOAD, RUNTIME_DISK = RUNTIME_DOWNLOAD, RUNTIME_DISK
    NEEDS_COMPILER = False
    CAN_CPU = False                     # vllm-metal runs on Apple's GPU only (MLX's Metal device)
    CAP_GIB = CAP_GIB
    LAUNCHER = LAUNCHER
    RUNTIME_LABEL = "the local model's program, vLLM with its Metal plugin (vllm-metal; pinned wheels)"

    def __init__(self, provider, *, repo, supervision=None, health=None, fetch=None, metal=True):
        super().__init__(provider, repo=repo, supervision=supervision, health=health, fetch=fetch, metal=True)

    # ---- where ------------------------------------------------------------------------------------------------
    def metal_folder(self) -> Path:
        return self.folder() / "metal"

    def metal_source(self) -> dict:
        return json.loads((self.metal_folder() / "source.json").read_text("utf-8"))

    def lock(self) -> Path:
        return self.metal_folder() / "requirements.lock"

    def build_lock(self) -> Path:
        return self.metal_folder() / "build.lock"

    def program(self, home) -> Path:
        return self.python(home)

    def marker(self, home) -> Path:
        return self.place("venv", home) / ".neuroscifi-model-metal"

    def mark(self) -> str:
        """What the marker says once the environment holds this lock's wheels and mlx-lm built from this archive."""
        return (f"{_asr._sha256(self.lock())} {_asr._sha256(self.build_lock())} "
                f"{self.metal_source()['mlx_lm']['sha256']} cpython-{_model.PYTHON}")

    def cmake_args(self) -> list:
        return []

    def tools_missing(self, *, run) -> str | None:
        """Nothing to compile: every wheel is prebuilt and mlx-lm is Python only."""
        return None

    # ---- the program ------------------------------------------------------------------------------------------
    def install_runtime(self, home, *, run, which) -> str | None:
        """The environment: uv's CPython, the lock's wheels (every one by its hash, compiled), then mlx-lm built from
        its pinned archive with the pinned build tools, offline, and installed without dependencies (the lock holds
        them). None when done, else why not in words."""
        uv = self._uv(home, which)
        if not uv:
            return "uv is not on this Mac (the NeuroSciFi installer puts it in ~/.local/bin): run the installer again"
        venv = self.place("venv", home)
        if venv.exists() and self.launcher_of(home) == self.LAUNCHER:      # never change the environment of a
            stopped = self.stop(run=run, home=home)                        # server that may run: stopped first
            if not stopped["ok"]:
                return f"the local model could not be stopped before its environment is changed: {stopped['detail']}"
        venv.parent.mkdir(parents=True, exist_ok=True)
        _asr._remove(self.marker(home))
        for argv in ([uv, "venv", "--quiet", "--allow-existing", "--managed-python", "-p", _model.PYTHON, str(venv)],
                     [uv, "pip", "sync", "--quiet", "--python", str(self.python(home)), "--require-hashes",
                      "--only-binary", ":all:", "--compile-bytecode", str(self.lock())]):
            done = run(argv, INSTALL_TIMEOUT)
            if getattr(done, "returncode", 1) != 0:
                return f"{argv[1]} {argv[2]} gave exit status {getattr(done, 'returncode', None)}" + _asr._why(done)
        build = venv / "build"
        shutil.rmtree(build, ignore_errors=True)
        build.mkdir(mode=0o700)
        try:
            failed = self._mlx_lm(build, uv, run=run)
        finally:
            shutil.rmtree(build, ignore_errors=True)
        if failed:
            return failed
        self.marker(home).write_text(self.mark() + "\n", encoding="ascii")
        return None

    def _mlx_lm(self, build, uv, *, run) -> str | None:
        pin = self.metal_source()["mlx_lm"]
        archive = build / "mlx-lm.tar.gz"
        failed = self.fetch(pin["url"], archive, pin["sha256"], pin["size"])
        if failed:
            return failed.replace("deploy/macos/voice/asr/source.json", "deploy/macos/model/metal/source.json")
        try:
            with tarfile.open(archive) as tar:
                tar.extractall(build / "src", filter="data")
        except tarfile.TarError as error:
            return f"mlx-lm's source archive was refused as it is: {error}"
        tree = build / "src" / pin["top"]
        if not (tree / "pyproject.toml").is_file():
            return f"mlx-lm's source archive holds no {pin['top']}/pyproject.toml"
        tools = build / "tools"
        (build / "tmp").mkdir(mode=0o700)
        offline = ["/usr/bin/env", "-i", "PATH=/usr/bin:/bin", f"HOME={build}", f"TMPDIR={build / 'tmp'}",
                   f"SETUPTOOLS_SCM_PRETEND_VERSION={pin['version']}", "UV_OFFLINE=1"]
        steps = ([uv, "venv", "--quiet", "--managed-python", "-p", _model.PYTHON, str(tools)],
                 [uv, "pip", "sync", "--quiet", "--python", str(tools / "bin" / "python"), "--require-hashes",
                  "--only-binary", ":all:", str(self.build_lock())],
                 [*offline, uv, "build", "--quiet", "--wheel", "--no-build-isolation", "--python",
                  str(tools / "bin" / "python"), "--out-dir", str(build / "dist"), str(tree)])
        for argv in steps:
            done = run(argv, BUILD_TIMEOUT)
            if getattr(done, "returncode", 1) != 0:
                step = argv[argv.index(uv) + 1]
                return f"mlx-lm's build (uv {step}) gave exit status {getattr(done, 'returncode', None)}" + \
                    _asr._why(done)
        wheels = sorted((build / "dist").glob("mlx_lm-*.whl"))
        if len(wheels) != 1:
            return f"mlx-lm's build made {len(wheels)} wheels, not one"
        venv_python = build.parent / "bin" / "python"        # build is <venv>/build
        done = run([uv, "pip", "install", "--quiet", "--offline", "--no-deps", "--compile-bytecode", "--python",
                    str(venv_python), str(wheels[0])], INSTALL_TIMEOUT)
        if getattr(done, "returncode", 1) != 0:
            return f"mlx-lm could not be installed (exit status {getattr(done, 'returncode', None)})" + _asr._why(done)
        return None

    # ---- the settings file and the agents ---------------------------------------------------------------------
    def stop(self, *, run, home=None) -> dict:
        """Both agents stopped (launchctl bootout), then every process still under the server's sandbox killed
        (kill_strays): a vLLM that outlived its launcher, or left its process group, holds its memory, the GPU and
        perhaps a listener until it is."""
        done = super().stop(run=run)
        if done["ok"]:
            done["strays"] = kill_strays(home or Path.home(), self, run=run)
        return done

    def configure(self, home, where, *, run=None) -> dict:
        """Write the launcher's settings and the two agents; nothing is started. Agents of the local model that run
        another provider's launcher are stopped first (launchd would keep running what it loaded). `where`: native_
        model.where()'s {"model", "file", "files", "config_dir", "config_files", "key_file", "port", "served_name",
        "kv_bytes", "max_len", "max_seqs", "batched_tokens", "scheduling", "tool_parser"}."""
        home = Path(home)
        self.stop_foreign(home, run=run)
        self.key(where["key_file"])
        config_path = self.place("config", home)
        config_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        for role in ("cache", "sockets"):
            self.place(role, home).mkdir(parents=True, exist_ok=True, mode=0o700)
            os.chmod(self.place(role, home), 0o700)
        labels = self.labels()
        config = {"format": 1, "service": "model-vllm", "venv": str(self.place("venv", home)),
                  "python": str(self.python(home)), "model": str(where["model"]), "file": where["file"],
                  "files": where["files"], "config_dir": str(where["config_dir"]),
                  "config_files": where["config_files"], "key_file": str(where["key_file"]),
                  "cache": str(self.place("cache", home)), "sockets": str(self.place("sockets", home)),
                  "port": int(where["port"]), "served_name": where["served_name"], "kv_bytes": int(where["kv_bytes"]),
                  "max_len": int(where["max_len"]), "max_seqs": int(where["max_seqs"]),
                  "batched_tokens": where["batched_tokens"], "scheduling": where["scheduling"],
                  "tool_parser": where["tool_parser"], "cap_bytes": int(CAP_GIB * GIB),
                  "front_cap_bytes": 256 << 20,
                  "pid_files": {"server": str(self.supervision.pid_file(labels["server"], home=home)),
                                "front": str(self.supervision.pid_file(labels["front"], home=home))}}
        _asr._write_json(config_path, config)
        # the launchers run on the environment's CPython itself, not by the environment's name: every process started
        # by that name is the server's (vllm_metal_launch.strays), and only the standard library is used (-I -S)
        launcher = [os.path.realpath(self.python(home)), "-I", "-S", str(self.folder() / LAUNCHER)]
        # launchd waits 30 s after its SIGTERM before it kills the server's launcher, which kills vLLM's process group
        # after 10 (vllm_metal_launch.py): on the runner the launcher was killed first and vLLM, a session of its
        # own, lived on (run 49113087230)
        self.supervision.install(_model.SERVER, [*launcher, "server", "--config", str(config_path)],
                                 exit_timeout=EXIT_TIMEOUT)
        self.supervision.install(_model.FRONT, [*launcher, "front", "--config", str(config_path)],
                                 sockets={"listen": config["port"]})
        return {"metal": True}


__all__ = ["VllmMetal", "CONFIG_ENTRY"]


def kill_strays(home, native, *, run):
    """The launcher's `strays` command run by nsf's own Python (it does not need the environment, which may be gone),
    with the settings that name the server's folders: the processes under the server's sandbox (vllm_metal_launch.
    server_process) killed, [] when none or when there are no settings."""
    config = native.place("config", home)
    if not config.is_file():                    # without its folders nothing can be told the server's
        return []
    done = run([sys.executable, "-I", "-S", str(native.folder() / LAUNCHER), "strays", "--config", str(config)], 60)
    try:
        return json.loads((getattr(done, "stdout", "") or "").strip().splitlines()[-1])["killed"]
    except (ValueError, IndexError, KeyError, TypeError):
        return []
