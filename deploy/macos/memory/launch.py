#!/usr/bin/env python3
"""Memory by meaning on a Mac (package MS-20): the launcher of the memory server and of its forwarder, run by their
launchd agents (src/neuroscifi/machine/darwin/memory.py writes the agents and this launcher's settings file).

  launch.py server  --config FILE   deploy/memory/server.py under deploy/macos/sandbox/memory.sb: no network but its
                                    two Unix sockets, reads only its runtime, its code, the two model folders and its
                                    key file, writes only its cache folder and its sockets
  launch.py forward --config FILE   deploy/memory/forward.py under deploy/macos/sandbox/forward.sb: the two loopback
                                    ports joined to those sockets, byte for byte; it never reads the key
  launch.py metal   --config FILE   whether Apple's GPU (PyTorch's mps) runs one tensor operation outside the sandbox
                                    and under memory.sb, as JSON on stdout (setup's check, and the macOS runner's)

Before the server starts, every file of both models is checked against the catalog's size and sha256 (the settings
file carries the catalog's lines); a file that differs keeps it from starting, with the reason in the log and in
<run>/<label>.refused, and the launcher ends with status 0 so launchd does not start it again every 10 s. The digest
of the checked lines is passed to the server (--loaded-digest), which reports it in /health's X-NSF-Loaded-Sha256
(the contract's X5).

Each process runs under contain.watch, the memory watchdog of deploy/macos/contain.py: macOS has no memory cgroup, so
a process past its cap (its physical footprint, which on Apple silicon includes what it holds on the GPU) is killed
with its whole process group, and the launcher ends with status 1: launchd starts it again after 10 s and the log
says why. A SIGTERM (launchctl bootout) is passed on to the process group; one not gone after STOP_SECONDS is
killed. The launcher writes its own process number into the pid file the launchd adapter reads, and removes it when
it ends.

The standard library only; run as `<memory venv>/bin/python -I -S launch.py ...`, so nothing of the venv is imported
here (contain.py is loaded by its path)."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
MACOS = HERE.parent
REPO = MACOS.parents[1]
CODE = REPO / "deploy" / "memory"
STOP_SECONDS = 20.0             # after the SIGTERM passed on, the process group is killed
SOCKET_MAX = 103                # bytes of a Unix socket path on macOS (sun_path is 104 with its terminating zero)
POLL = 0.1                      # seconds between two readings of the footprint: a long-running service
FORMAT = 1
CHUNK = 1 << 20
# -B: the venv's bytecode is compiled when it is installed (uv --compile-bytecode); under the profile the venv is
# read-only, and -I ignores PYTHONDONTWRITEBYTECODE, so without -B every start tried to write it (the runner's
# sandbox log, 2026-12-12)


def contain_module():
    spec = importlib.util.spec_from_file_location("nsf_contain", MACOS / "contain.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def log(message):
    print(time.strftime("%Y-%m-%dT%H:%M:%S"), "launch.py:", message, flush=True)


def read_config(path) -> dict:
    with open(path, encoding="utf-8") as fh:
        config = json.load(fh)
    if not isinstance(config, dict) or config.get("format") != FORMAT:
        raise SystemExit(f"launch.py: {path} is not this launcher's settings file (format {FORMAT})")
    for key in ("venv", "python", "embed_model", "rerank_model", "key_file", "cache", "sockets", "server_args",
                "embed_port", "rerank_port", "embed_name", "rerank_name", "cap_bytes", "forward_cap_bytes",
                "pid_files", "files", "max_len"):
        if key not in config:
            raise SystemExit(f"launch.py: {path} has no {key!r}")
    config["config_file"] = str(path)
    return config


def sockets(config) -> dict:
    folder = config["sockets"]
    out = {role: os.path.join(folder, f"{role}.sock") for role in ("embed", "rerank")}
    for path in out.values():
        if len(os.fsencode(path)) > SOCKET_MAX:
            raise SystemExit(f"launch.py: the socket path {path} is longer than {SOCKET_MAX} bytes (macOS's limit); "
                             "the settings must name a shorter folder")
    return out


def socket_folder(config) -> None:
    """The sockets' folder: this account's only (0700), never a link."""
    folder = Path(config["sockets"])
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if folder.is_symlink() or not folder.is_dir() or folder.stat().st_uid != os.getuid():
        raise SystemExit(f"launch.py: {folder} is not a folder of this account")
    os.chmod(folder, 0o700)


def cache_folder(config) -> None:
    """The cache folder: this account's own folder (0700), never a link. The profiles let the server write inside it
    and map code from it, so a link put there by a compromised server (to the home folder, say) must never be followed
    by the next start."""
    folder = Path(config["cache"])
    try:
        info = os.lstat(folder)
    except FileNotFoundError:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        info = os.lstat(folder)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise SystemExit(f"launch.py: {folder} is not a folder of this account (a link, a file or another account's)")
    os.chmod(folder, 0o700)


def clear_sockets(config) -> None:
    """Remove what stands at a socket path and is not a socket (the server may unlink its socket and put a link there,
    to a Docker socket for instance; the folder is this account's, 0700). Done before a profile is made."""
    for path in sockets(config).values():
        try:
            if not stat.S_ISSOCK(os.lstat(path).st_mode):
                os.unlink(path)
        except FileNotFoundError:
            pass


def catalog_digest(files) -> str:
    """As stack/contract/client.py's catalog_digest: sha256 over "<path> <size> <sha256>\\n", sorted by path."""
    lines = "".join(f"{f['path']} {f['size']} {f['sha256']}\n" for f in sorted(files, key=lambda f: f["path"]))
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


def check_files(folder, files) -> str | None:
    """None when every file is there at its size and sha256, else the first difference in words."""
    for item in files:
        path = Path(folder) / item["path"]
        try:
            size = path.stat().st_size
        except OSError:
            return f"{path} is missing"
        if size != item["size"]:
            return f"{path} has {size} bytes, not the catalog's {item['size']}"
        digest = hashlib.sha256()
        with open(path, "rb") as fh:
            while chunk := fh.read(CHUNK):
                digest.update(chunk)
        if digest.hexdigest() != item["sha256"]:
            return f"{path} does not match the catalog's sha256 (it is damaged or was changed)"
    return None


def runtime_of(python) -> str:
    """The folder of the interpreter's installation that `python` (a venv's) runs on: its pyvenv.cfg's home's
    parent, resolved; the interpreter's own installation when it is no venv's."""
    venv = Path(python).parent.parent
    try:
        for line in (venv / "pyvenv.cfg").read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == "home":
                return os.path.realpath(Path(value.strip()).parent)
    except OSError:
        pass
    return os.path.realpath(Path(os.path.realpath(python)).parent.parent)


def runtime(config) -> str:
    """runtime_of(the venv's python), refused (SystemExit) when it would open too much to the profiles, which read
    the whole of RUNTIME: "/", the home folder, or a folder that holds the key file, the settings file or the cache
    folder (forward.sb must never read the key; the server must not read its own settings)."""
    found = runtime_of(config["python"])
    if found == "/" or found == os.path.realpath(Path.home()):
        raise SystemExit(f"launch.py: the Python installation the venv names is {found}, which would open the "
                         "whole of it to the sandbox profiles; make the venv again from a Python of its own")
    guarded = {"the key file": config["key_file"], "the cache folder": config["cache"]}
    if config.get("config_file"):
        guarded["the settings file"] = config["config_file"]
    for what, path in guarded.items():
        real = os.path.realpath(path)
        if real == found or real.startswith(found.rstrip("/") + "/"):
            raise SystemExit(f"launch.py: the Python installation the venv names ({found}) holds {what}, which the "
                             "sandbox profiles would then read; make the venv again from a Python of its own")
    return found


def server_env(config) -> dict:
    """What the server is given: nothing of the launcher's own environment. Its home, caches and temporary files
    are its cache folder (the only folder it may write); offline; a GPU operation PyTorch would quietly move to the
    processor fails instead."""
    cache = config["cache"]
    return {"PATH": "/usr/bin:/bin", "HOME": cache, "TMPDIR": os.path.join(cache, "tmp"),
            "XDG_CACHE_HOME": cache, "HF_HOME": os.path.join(cache, "hf"), "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1", "DO_NOT_TRACK": "1", "PYTHONDONTWRITEBYTECODE": "1",
            "TOKENIZERS_PARALLELISM": "false", "PYTORCH_ENABLE_MPS_FALLBACK": "0"}


def gpu(config) -> bool:
    """Whether the step runs on Apple's GPU (memory.sb's METAL "1"); the processor's step opens no GPU at all."""
    args = config["server_args"]
    return "--device" in args and args[args.index("--device") + 1] == "mps"


def memory_values(config, *, metal=None) -> dict:
    socks = sockets(config)
    return {"RUNTIME": runtime(config), "VENV": config["venv"], "CODE": str(CODE),
            "MODEL_EMBED": config["embed_model"], "MODEL_RERANK": config["rerank_model"],
            "KEY_FILE": config["key_file"], "CACHE": config["cache"], "EMBED_SOCKET": socks["embed"],
            "RERANK_SOCKET": socks["rerank"], "METAL": "1" if (gpu(config) if metal is None else metal) else "0"}


def server_argv(config, digests=None) -> list:
    """server.py under memory.sb (contain.contain), with the step's options and the checked files' digests."""
    socks = sockets(config)
    argv = [config["python"], "-I", "-B", str(CODE / "server.py"), "--unix-dir", config["sockets"],
            "--embed-model", config["embed_model"], "--embed-name", config["embed_name"],
            "--rerank-model", config["rerank_model"], "--rerank-name", config["rerank_name"],
            "--key-file", config["key_file"], "--max-len", str(config["max_len"]), *config["server_args"]]
    for role, digest in sorted((digests or {}).items()):
        argv += ["--loaded-digest", f"{role}={digest}"]
    assert os.path.dirname(socks["embed"]) == config["sockets"]
    return contain_module().contain(argv, "memory", memory_values(config))


def forward_argv(config) -> list:
    """forward.py under forward.sb: the interpreter's own installation (not the venv: -I -S imports nothing of it),
    the embedding port, and the reranker's unless the step serves the embedding model alone. -B: uv's interpreter has
    no compiled standard library, and the profile refuses writing one into it (the runner's sandbox log, 2026-12-12)."""
    socks = sockets(config)
    python = os.path.realpath(config["python"])
    argv = [python, "-I", "-S", "-B", str(CODE / "forward.py"), "--listen", f"{config['embed_port']}={socks['embed']}"]
    if "--embed-only" not in config["server_args"]:
        argv += ["--listen", f"{config['rerank_port']}={socks['rerank']}"]
    values = {"RUNTIME": runtime(config), "CODE": str(CODE), "EMBED_PORT": config["embed_port"],
              "RERANK_PORT": config["rerank_port"], "EMBED_SOCKET": socks["embed"], "RERANK_SOCKET": socks["rerank"]}
    return contain_module().contain(argv, "forward", values)


METAL_CHECK = """
import json
out = {}
try:
    import torch
    out["torch"] = torch.__version__
    out["built"] = bool(torch.backends.mps.is_built())
    out["available"] = bool(torch.backends.mps.is_available())
    if out["available"]:
        x = torch.ones(1024, device="mps", dtype=torch.bfloat16) * 2
        out["sum"] = float(x.float().sum().cpu())
        out["ok"] = out["sum"] == 2048.0
except Exception as error:
    out["error"] = type(error).__name__ + ": " + str(error)[:300]
print(json.dumps(out))
"""


def metal(config, *, run=subprocess.run, timeout=180) -> dict:
    """{"outside", "inside", "verdict"}: one bfloat16 tensor operation on Apple's GPU in the memory venv, first
    unconfined, then under memory.sb with the server's own parameters and environment. verdict: "works" (both),
    "refused under the profile" (outside only), "cannot check" (no usable GPU outside either: a virtual Mac, an
    older macOS, a PyTorch without mps). The unconfined run gets a fresh temporary folder of its own as its home,
    temporary and cache folders, removed afterwards: never the cache folder, which the sandboxed server may write."""
    cache_folder(config)
    env = server_env(config)
    os.makedirs(env["TMPDIR"], exist_ok=True)
    plain = [config["python"], "-I", "-B", "-c", METAL_CHECK]
    contained = contain_module().contain(plain, "memory", memory_values(config, metal=True))
    scratch = tempfile.mkdtemp(prefix="nsf-metal-")
    alone = {**env, "HOME": scratch, "TMPDIR": scratch, "XDG_CACHE_HOME": scratch,
             "HF_HOME": os.path.join(scratch, "hf")}
    out = {}
    try:
        for name, argv, given in (("outside", plain, alone), ("inside", contained, env)):
            out[name] = _metal_once(argv, given, run, timeout)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    if out["outside"].get("ok"):
        out["verdict"] = "works" if out["inside"].get("ok") else "refused under the profile"
    else:
        out["verdict"] = "cannot check"
    return out


def _metal_once(argv, env, run, timeout) -> dict:
    try:
        done = run(argv, capture_output=True, text=True, timeout=timeout, env=env, cwd="/")
        last = (done.stdout or "").strip().splitlines()[-1:] or ["{}"]
        found = json.loads(last[0])
        if not isinstance(found, dict):
            return {"error": "the check printed no JSON object"}
        if done.returncode != 0 and "error" not in found:
            found["error"] = f"exit status {done.returncode}: " + (done.stderr or "").strip()[-300:]
        return found
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return {"error": f"{type(error).__name__}: {str(error)[:300]}"}


# ---- running one contained process ---------------------------------------------------------------------------------

def _write_pid(path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="ascii") as fh:
        fh.write(f"{os.getpid()}\n")
    os.replace(tmp, path)


def _remove(path) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def supervise(argv, env, cap, pid_file, what, *, watch=None) -> int:
    """Run `argv` in a process group of its own under the memory watchdog; 0 when it ended on its own with 0 (or
    after a SIGTERM passed on), 1 otherwise."""
    watch = watch or contain_module().watch
    _write_pid(pid_file)
    child = subprocess.Popen(argv, env=env, cwd="/", stdin=subprocess.DEVNULL, start_new_session=True)
    stopping = threading.Event()

    def stop(signum, frame):
        if stopping.is_set():
            return
        stopping.set()
        log(f"{what}: stopping (signal {signum})")
        try:
            os.killpg(child.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        timer = threading.Timer(STOP_SECONDS, lambda: _kill(child.pid))
        timer.daemon = True
        timer.start()

    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, stop)
    try:
        result = watch(child, cap, poll=POLL)
    finally:
        _remove(pid_file)
    if result["verdict"] == "resource_limit":
        log(f"{what}: killed past its memory cap of {cap / 2 ** 30:.1f} GiB (largest reading "
            f"{result['peak'] / 2 ** 30:.2f} GiB); launchd starts it again")
        return 1
    if result["verdict"] == "unmeasured":
        log(f"{what}: killed because its memory could not be read; launchd starts it again")
        return 1
    if stopping.is_set():
        log(f"{what}: stopped")
        return 0
    log(f"{what}: ended with status {result['returncode']}")
    return 0 if result["returncode"] == 0 else 1


def _kill(pid) -> None:
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def refused_file(config, part) -> str:
    return config["pid_files"][part][:-len(".pid")] + ".refused"


def serve(config, *, watch=None) -> int:
    cache_folder(config)
    _remove(refused_file(config, "server"))
    for role, folder in (("embed", config["embed_model"]), ("rerank", config["rerank_model"])):
        if role == "rerank" and "--embed-only" in config["server_args"]:
            continue
        problem = check_files(folder, config["files"][role])
        if problem:
            log(f"server: not started: {problem}. Fetch the files again: nsf services fetch memory --yes")
            Path(refused_file(config, "server")).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            Path(refused_file(config, "server")).write_text(problem + "\n", encoding="utf-8")
            return 0                    # launchd must not start it again every 10 s; the log and status say why
    digests = {role: catalog_digest(config["files"][role]) for role in ("embed", "rerank")
               if not (role == "rerank" and "--embed-only" in config["server_args"])}
    socket_folder(config)
    clear_sockets(config)
    env = server_env(config)
    os.makedirs(env["TMPDIR"], exist_ok=True, mode=0o700)
    argv = server_argv(config, digests)
    log(f"server: starting ({' '.join(config['server_args'])}), memory cap {config['cap_bytes'] / 2 ** 30:.1f} GiB")
    return supervise(argv, env, config["cap_bytes"], config["pid_files"]["server"], "server", watch=watch)


def forward(config, *, watch=None) -> int:
    cache_folder(config)
    socket_folder(config)
    clear_sockets(config)
    argv = forward_argv(config)
    log("forward: starting")
    return supervise(argv, {"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"}, config["forward_cap_bytes"],
                     config["pid_files"]["forward"], "forward", watch=watch)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("what", choices=("server", "forward", "metal"))
    ap.add_argument("--config", required=True, help="the settings file darwin/memory.py writes")
    a = ap.parse_args(argv)
    config = read_config(a.config)
    if a.what == "metal":
        print(json.dumps(metal(config), sort_keys=True))
        return 0
    return serve(config) if a.what == "server" else forward(config)


if __name__ == "__main__":
    sys.exit(main())
