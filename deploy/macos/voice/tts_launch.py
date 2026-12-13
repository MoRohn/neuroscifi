#!/usr/bin/env python3
"""Speech synthesis on a Mac (package MS-22): the launcher run by its launchd agent
(src/neuroscifi/machine/darwin/tts.py writes the agent and this launcher's settings file).

  tts_launch.py server --config FILE   deploy/macos/voice/tts_native.py (the Spark's tts_server.py classes) under
                                       deploy/macos/sandbox/tts.sb: no network but its one loopback port, whose
                                       listening socket launchd binds on 127.0.0.1 and this launcher hands over (the
                                       profile allows no TCP bind: MS-26), reads only its runtime, its venv, its
                                       code, the Kokoro folder and its key file, writes only its cache folder
  tts_launch.py metal  --config FILE   whether Apple's GPU (PyTorch's mps) runs one tensor operation outside the
                                       sandbox and under tts.sb, as JSON on stdout (setup's check, and the macOS
                                       runner's)

Before the server starts, every file of the Kokoro folder is checked against the catalog's size and sha256 (the
settings file carries the catalog's lines); a file that differs keeps it from starting, with the reason in the log and
in <run>/<label>.refused. The launcher then holds launchd's socket and closes each connection at once (a client gets
no answer rather than waiting, and launchd does not start the launcher again for each connection) until it is stopped
(status 0) or a file of the folder changes, after a fetch (status 1: launchd starts it again after 10 s and it checks
again); settings it cannot use are held the same way, until the settings file changes (launch.py hold_closed). The
digest of the checked lines is passed to the server (--loaded-digest), which reports it in /health's
X-NSF-Loaded-Sha256 (the contract's X5).

The process runs under contain.watch, the memory watchdog of deploy/macos/contain.py: a process past its cap (its
physical footprint, which on Apple silicon includes what it holds on the GPU) is killed with its process group and
the launcher ends with status 1: launchd starts it again after 10 s. The pid file, the SIGTERM passing and the
watchdog are deploy/macos/memory/launch.py's, loaded by their path.

The standard library only; run as `<tts venv>/bin/python -I -S tts_launch.py ...`."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
MACOS = HERE.parent
REPO = MACOS.parents[1]
CODE = REPO / "deploy" / "voice"
FORMAT = 1
PROFILE = "voice-tts"


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MEMORY = _load(MACOS / "memory" / "launch.py", "nsf_memory_launch")      # supervise, check_files, metal helpers
log = MEMORY.log


def read_config(path) -> dict:
    with open(path, encoding="utf-8") as fh:
        config = json.load(fh)
    if not isinstance(config, dict) or config.get("format") != FORMAT:
        raise SystemExit(f"tts_launch.py: {path} is not this launcher's settings file (format {FORMAT})")
    for key in ("venv", "python", "model", "key_file", "cache", "port", "device", "cap_bytes", "pid_file", "files"):
        if key not in config:
            raise SystemExit(f"tts_launch.py: {path} has no {key!r}")
    if config["device"] not in ("mps", "cpu"):
        raise SystemExit(f"tts_launch.py: the device is mps or cpu, not {config['device']!r}")
    config["config_file"] = str(path)
    return config


def server_env(config) -> dict:
    """What the server is given: nothing of the launcher's own environment. Its home, caches and temporary files are
    its cache folder (the only folder it may write); offline; on Apple's GPU the steps it lacks run on the processor
    (PYTORCH_ENABLE_MPS_FALLBACK: the design's setting)."""
    cache = config["cache"]
    return {"PATH": "/usr/bin:/bin", "HOME": cache, "TMPDIR": os.path.join(cache, "tmp"),
            "XDG_CACHE_HOME": cache, "HF_HOME": os.path.join(cache, "hf"), "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1", "DO_NOT_TRACK": "1", "PYTHONDONTWRITEBYTECODE": "1",
            "NUMBA_CACHE_DIR": os.path.join(cache, "numba"), "TOKENIZERS_PARALLELISM": "false",
            "PYTORCH_ENABLE_MPS_FALLBACK": "1" if config["device"] == "mps" else "0"}


def values(config, *, metal=None) -> dict:
    gpu = config["device"] == "mps" if metal is None else metal
    return {"RUNTIME": MEMORY.runtime(config), "VENV": config["venv"], "CODE": str(CODE), "NATIVE": str(HERE),
            "MODELS": config["model"], "KEY_FILE": config["key_file"], "CACHE": config["cache"],
            "PORT": config["port"], "METAL": "1" if gpu else "0"}


def server_argv(config, digest=None, *, listen_fd) -> list:
    """tts_native.py under tts.sb (contain.contain), serving the listening socket handed over as `listen_fd`: tts.sb
    allows it no TCP bind (MEMORY.listen_socket)."""
    argv = [config["python"], "-I", "-B", str(HERE / "tts_native.py"), "--code", str(CODE), "--model-dir",
            config["model"], "--device", config["device"], "--key-file", config["key_file"], "--port",
            str(config["port"]), "--listen-fd", str(int(listen_fd))]
    if config.get("threads"):
        argv += ["--threads", str(config["threads"])]
    if digest:
        argv += ["--loaded-digest", digest]
    return MEMORY.contain_module().contain(argv, PROFILE, values(config))


def metal(config, *, run=subprocess.run, timeout=180) -> dict:
    """{"outside", "inside", "verdict"}, as deploy/macos/memory/launch.py metal: one bfloat16 tensor operation on
    Apple's GPU in the venv, first unconfined (in a folder of its own), then under tts.sb."""
    MEMORY.cache_folder(config)
    env = server_env(config)
    os.makedirs(env["TMPDIR"], exist_ok=True)
    plain = [config["python"], "-I", "-B", "-c", MEMORY.METAL_CHECK]
    contained = MEMORY.contain_module().contain(plain, PROFILE, values(config, metal=True))
    scratch = tempfile.mkdtemp(prefix="nsf-metal-")
    alone = {**env, "HOME": scratch, "TMPDIR": scratch, "XDG_CACHE_HOME": scratch, "HF_HOME": os.path.join(scratch, "hf"),
             "NUMBA_CACHE_DIR": os.path.join(scratch, "numba")}
    out = {}
    try:
        for name, argv, given in (("outside", plain, alone), ("inside", contained, env)):
            out[name] = MEMORY._metal_once(argv, given, run, timeout)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    if out["outside"].get("ok"):
        out["verdict"] = "works" if out["inside"].get("ok") else "refused under the profile"
    else:
        out["verdict"] = "cannot check"
    return out


def refused_file(config) -> str:
    return config["pid_file"][:-len(".pid")] + ".refused"


def serve(config, *, watch=None, take=None) -> int:
    MEMORY.cache_folder(config)
    MEMORY._remove(refused_file(config))
    problem = MEMORY.check_files(config["model"], config["files"])
    if problem:
        log(f"server: not started: {problem}. Fetch the files again: nsf services fetch voice --yes")
        Path(refused_file(config)).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        Path(refused_file(config)).write_text(problem + "\n", encoding="utf-8")
        # the log and status say why; launchd keeps the port: its connections are closed at once (not left waiting,
        # nor starting this launcher again each time) until the files change (a fetch) or it is stopped
        return MEMORY.hold_closed(("listen",), "server", take=take,
                                  watch_paths=[os.path.join(config["model"], f["path"]) for f in config["files"]]
                                  + [config[k] for k in ("config_file", "key_file") if config.get(k)])
    env = server_env(config)
    os.makedirs(env["TMPDIR"], exist_ok=True, mode=0o700)
    fd = MEMORY.listen_socket("listen", config["port"], take=take)
    try:
        argv = server_argv(config, MEMORY.catalog_digest(config["files"]), listen_fd=fd)
    except BaseException:
        MEMORY.give_back(fd)
        raise
    log(f"server: starting on {config['device']}, port {config['port']}, memory cap {config['cap_bytes'] / 2 ** 30:.1f} GiB")
    return MEMORY.supervise(argv, env, config["cap_bytes"], config["pid_file"], "server", watch=watch, pass_fds=(fd,))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("what", choices=("server", "metal"))
    ap.add_argument("--config", required=True, help="the settings file darwin/tts.py writes")
    a = ap.parse_args(argv)
    if a.what == "metal":
        print(json.dumps(metal(read_config(a.config)), sort_keys=True))
        return 0
    return MEMORY.holding(("listen",), "server", lambda: serve(read_config(a.config)), watch_paths=MEMORY.watched(a.config, read_config))


if __name__ == "__main__":
    sys.exit(main())
