#!/usr/bin/env python3
"""The local model on a Mac through vllm-metal (package MS-24a): the launcher of vLLM with its Metal plugin and of its
front, run by their launchd agents (src/neuroscifi/machine/darwin/model_metal.py installs vLLM and the plugin from
pinned wheels, writes the agents and this launcher's settings file). The agents are the local model's own
(`neuroscifi.model`, `neuroscifi.model-front`): one local model server runs at a time, whichever provider setup chose.

  vllm_metal_launch.py server --config FILE   `vllm serve` under deploy/macos/sandbox/model-vllm.sb: no network but
                                              Unix sockets in its own socket folder and the loopback port
                                              PyTorch's gloo opens; reads its runtime, its environment,
                                              the model file's folder and the model's config and tokenizer folder;
                                              writes only inside its cache and socket folders; Apple's GPU
  vllm_metal_launch.py front  --config FILE   deploy/macos/front.py (kind model) under front.sb: the key, /v1/models,
                                              /metrics, /health and admission by priority, on 127.0.0.1:8811 (the
                                              Spark's port), reaching vLLM by its Unix socket only

Before vLLM starts, the model file is checked against the size and sha256 its settings carry (the catalog's pin, or,
while the catalog pins no reference conversion, this Mac's first conversion: owner decision D3), and every file of
the config and tokenizer folder against the catalog's; a file that differs keeps it from starting, with the reason in
the log and in <run>/<name>.refused, and the launcher ends with status 0 so launchd does not start it again every
10 s. The digest of the model file's checked line is passed to the front (--loaded-sha256), which reports it in
/health's X-NSF-Loaded-Sha256 (the contract's X5).

What vLLM is asked: the Spark's deploy/vllm/vllm.env flags, as far as vllm-metal accepts them (the served name, the
KV cache in bytes, the longest request, requests at once, priority scheduling, tokens a step, hermes tool calls,
cached-token details, no access log), the model's own chat template and generation settings (Qwen's, from the
config folder: the same files the Spark's FP8 checkpoint carries), on a Unix socket (--uds). Its own key option is
not used: the front checks the key, and the socket is in a folder only this account can enter. It is given no
environment of the launcher's: offline, no usage reports, its caches, temporary files and ZeroMQ sockets in its own
folders, gloo on the loopback interface. vLLM runs as two processes (its API server and its engine), so the memory
watchdog of deploy/macos/contain.py reads the footprint of the whole process group, not of the first process alone.
The standard library only; run as `<venv>/bin/python -I -S vllm_metal_launch.py ...`."""
from __future__ import annotations

import argparse
import ctypes
import importlib.util
import json
import os
from pathlib import Path
import stat
import sys

HERE = Path(__file__).resolve().parent
MACOS = HERE.parent
FRONT = MACOS / "front.py"
FORMAT = 1
KEYS = ("venv", "python", "model", "file", "config_dir", "config_files", "key_file", "cache", "sockets", "port",
        "served_name", "kv_bytes", "max_len", "max_seqs", "batched_tokens", "scheduling", "tool_parser",
        "cap_bytes", "front_cap_bytes", "pid_files", "files")
SOCKET_NAME = "model.sock"
ZMQ_NAME = 36                   # vLLM names its ZeroMQ sockets by a uuid4: 36 characters in the socket folder
PROC_PGRP_ONLY = 2              # <libproc.h>: proc_listpids() of one process group


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base = _load("nsf_memory_launch", MACOS / "memory" / "launch.py")     # supervise, check_files, catalog_digest ...


def _whole(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def read_config(path) -> dict:
    with open(path, encoding="utf-8") as fh:
        config = json.load(fh)
    if not isinstance(config, dict) or config.get("format") != FORMAT or config.get("service") != "model-vllm":
        raise SystemExit(f"vllm_metal_launch.py: {path} is not this launcher's settings file (model-vllm, format "
                         f"{FORMAT})")
    for key in KEYS:
        if key not in config:
            raise SystemExit(f"vllm_metal_launch.py: {path} has no {key!r}")
    files = config["files"]
    if not isinstance(files, list) or len(files) != 1 or files[0].get("path") != config["file"]:
        raise SystemExit(f"vllm_metal_launch.py: {path} names no one checked line for {config['file']!r}")
    if not isinstance(config["config_files"], list) or not config["config_files"]:
        raise SystemExit(f"vllm_metal_launch.py: {path} names no checked config and tokenizer files")
    for key in ("kv_bytes", "max_len", "max_seqs", "port"):
        if not _whole(config[key]):
            raise SystemExit(f"vllm_metal_launch.py: {path}: {key} is not a positive whole number")
    if config["batched_tokens"] is not None and not _whole(config["batched_tokens"]):
        raise SystemExit(f"vllm_metal_launch.py: {path}: batched_tokens is not a positive whole number or null")
    if config["scheduling"] not in ("fcfs", "priority"):
        raise SystemExit(f"vllm_metal_launch.py: {path}: scheduling is fcfs or priority, not {config['scheduling']!r}")
    if not isinstance(config["tool_parser"], str) or not config["tool_parser"].isidentifier():
        raise SystemExit(f"vllm_metal_launch.py: {path}: tool_parser is not a parser's name")
    config["config_file"] = str(path)
    return config


def socket_path(config) -> str:
    """vLLM's HTTP socket. The folder must also hold ZeroMQ's sockets, named by a uuid4: a folder whose path leaves
    no room for those is refused here, before anything starts."""
    path = os.path.join(config["sockets"], SOCKET_NAME)
    longest = os.path.join(config["sockets"], "x" * ZMQ_NAME)
    if len(os.fsencode(longest)) > base.SOCKET_MAX:
        raise SystemExit(f"vllm_metal_launch.py: the socket folder {config['sockets']} leaves no room for vLLM's "
                         f"sockets ({len(os.fsencode(longest))} bytes, macOS's limit is {base.SOCKET_MAX}); the "
                         "settings must name a shorter folder")
    return path


def server_env(config) -> dict:
    """Nothing of the launcher's own environment: its home, caches and temporary files are its cache folder, its
    ZeroMQ sockets are in its socket folder; offline, no usage reports; gloo on the loopback interface."""
    cache = config["cache"]
    return {"PATH": "/usr/bin:/bin", "HOME": cache, "TMPDIR": os.path.join(cache, "tmp"),
            "XDG_CACHE_HOME": cache, "HF_HOME": os.path.join(cache, "hf"), "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1", "VLLM_NO_USAGE_STATS": "1", "DO_NOT_TRACK": "1",
            "VLLM_CACHE_ROOT": os.path.join(cache, "vllm"), "VLLM_CONFIG_ROOT": os.path.join(cache, "config"),
            "VLLM_RPC_BASE_PATH": config["sockets"], "VLLM_HOST_IP": "127.0.0.1", "GLOO_SOCKET_IFNAME": "lo0",
            "VLLM_WORKER_MULTIPROC_METHOD": "spawn", "NUMBA_CACHE_DIR": os.path.join(cache, "numba"),
            "MPLCONFIGDIR": os.path.join(cache, "matplotlib"), "OUTLINES_CACHE_DIR": os.path.join(cache, "outlines"),
            "TORCHINDUCTOR_CACHE_DIR": os.path.join(cache, "inductor"), "TOKENIZERS_PARALLELISM": "false"}


def vllm_args(config) -> list:
    """`vllm serve`'s arguments: the Spark's flags (deploy/vllm/run.sh) that vllm-metal accepts, the model file, its
    config and tokenizer folder (also its chat template and generation settings), and the Unix socket."""
    args = ["serve", os.path.join(config["model"], config["file"]), "--tokenizer", config["config_dir"],
            "--hf-config-path", config["config_dir"], "--generation-config", config["config_dir"],
            "--served-model-name", config["served_name"], "--uds", socket_path(config),
            "--kv-cache-memory-bytes", str(config["kv_bytes"]), "--max-model-len", str(config["max_len"]),
            "--max-num-seqs", str(config["max_seqs"]), "--scheduling-policy", config["scheduling"],
            "--enable-auto-tool-choice", "--tool-call-parser", config["tool_parser"],
            "--enable-prompt-tokens-details", "--disable-uvicorn-access-log"]
    if config["batched_tokens"] is not None:
        args += ["--max-num-batched-tokens", str(config["batched_tokens"])]
    return args


def virtual_mac() -> bool:
    """True on a virtual Mac (kern.hv_vmm_present 1: GitHub's runner), False on a Mac itself or where it cannot be
    read: model-vllm.sb then keeps the virtual GPU's class closed (VIRTUAL "0")."""
    if sys.platform != "darwin":
        return False
    lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
    value, size = ctypes.c_int(0), ctypes.c_size_t(ctypes.sizeof(ctypes.c_int))
    if lib.sysctlbyname(b"kern.hv_vmm_present", ctypes.byref(value), ctypes.byref(size), None, 0) != 0:
        return False
    return value.value == 1


def server_values(config, *, virtual=virtual_mac) -> dict:
    return {"RUNTIME": base.runtime(config), "VENV": config["venv"], "MODELS": config["model"],
            "CONFIG": config["config_dir"], "CACHE": config["cache"], "SOCKETS": config["sockets"],
            "METAL": "1", "VIRTUAL": "1" if virtual() else "0"}


def server_argv(config) -> list:
    """vLLM's command line under model-vllm.sb (contain): the environment's interpreter, isolated (-I) and writing
    no bytecode (-B: the environment is compiled when it is installed and read-only under the profile)."""
    argv = [config["python"], "-I", "-B", "-m", "vllm.entrypoints.cli.main", *vllm_args(config)]
    return base.contain_module().contain(argv, "model-vllm", server_values(config))


def front_argv(config, digest) -> list:
    """front.py (kind model) under front.sb on the venv's interpreter (-I -S imports nothing of the venv); as many
    slots as vLLM takes requests at once."""
    python = os.path.realpath(config["python"])
    runtime = base.runtime_of(config["python"])
    key = os.path.realpath(config["key_file"])
    if runtime == "/" or runtime == os.path.realpath(Path.home()) or key == runtime or \
            key.startswith(runtime.rstrip("/") + "/"):
        raise SystemExit(f"vllm_metal_launch.py: the Python installation the venv names ({runtime}) would open the key "
                         "or the whole of the home folder to the front's profile; make the venv again from a Python "
                         "of its own")
    argv = [python, "-I", "-S", "-B", str(FRONT), "--kind", "model", "--port", str(config["port"]), "--served-name",
            config["served_name"], "--key-file", config["key_file"], "--upstream", f"unix:{socket_path(config)}",
            "--loaded-sha256", digest, "--slots", str(config["max_seqs"])]
    values = {"RUNTIME": runtime, "CODE": str(MACOS), "KEY_FILE": config["key_file"], "PORT": config["port"],
              "UPSTREAM_SOCKET": socket_path(config)}
    return base.contain_module().contain(argv, "front", values)


def own_folder(folder) -> None:
    """A folder the profile grants the contents of (the cache folder, the socket folder): this account's own plain
    folder, never a link, 0700. The profile grants the folder as the launcher names it, resolved: a link to the home
    folder put there would grant the home folder, so a link (or a file, or another account's folder) stops the
    start."""
    Path(folder).parent.mkdir(parents=True, exist_ok=True)
    try:
        os.mkdir(folder, 0o700)
    except FileExistsError:
        pass
    seen = os.lstat(folder)
    if stat.S_ISLNK(seen.st_mode) or not stat.S_ISDIR(seen.st_mode) or seen.st_uid != os.getuid():
        raise SystemExit(f"vllm_metal_launch.py: {folder} is not a plain folder of this account (a link, a file or "
                         "another account's folder); remove it and start again")
    os.chmod(folder, 0o700)


def empty_sockets(config) -> None:
    """The socket folder holds the sockets of the vLLM that runs, and nothing else: whatever a server that ended left
    there (a socket, a link, a file) is removed before the next start. A folder inside it stops the start (nothing
    this launcher or vLLM makes)."""
    folder = config["sockets"]
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        if stat.S_ISDIR(os.lstat(path).st_mode):
            raise SystemExit(f"vllm_metal_launch.py: {path} is a folder, which nothing of the local model makes; "
                             "remove it and start again")
        base._remove(path)


def plain_socket(config) -> None:
    """The front's socket path holds a socket or nothing: a link or any other file there is removed before the front's
    profile is given the path (it would reach whatever the link names)."""
    path = socket_path(config)
    try:
        seen = os.lstat(path)
    except FileNotFoundError:
        return
    if not stat.S_ISSOCK(seen.st_mode):
        base.log(f"{path} is not a socket (a link or another file): removed")
        base._remove(path)


def fresh_tmp(config) -> str:
    """The temporary folder inside the cache folder, emptied before each start (vLLM's process group store of an
    earlier start is left there): a plain folder of this account, never a link."""
    tmp = server_env(config)["TMPDIR"]
    try:
        seen = os.lstat(tmp)
    except FileNotFoundError:
        seen = None
    if seen is not None and (stat.S_ISLNK(seen.st_mode) or not stat.S_ISDIR(seen.st_mode)):
        base._remove(tmp)
        seen = None
    if seen is not None:
        for name in os.listdir(tmp):
            path = os.path.join(tmp, name)
            if stat.S_ISDIR(os.lstat(path).st_mode):
                _rmtree(path)
            else:
                base._remove(path)
    os.makedirs(tmp, exist_ok=True, mode=0o700)
    return tmp


def _rmtree(path) -> None:
    """Remove a folder of the cache's temporary folder without following a link in it."""
    for name in os.listdir(path):
        inner = os.path.join(path, name)
        if stat.S_ISDIR(os.lstat(inner).st_mode):
            _rmtree(inner)
        else:
            base._remove(inner)
    os.rmdir(path)


def refused_file(config) -> str:
    return config["pid_files"]["server"][:-len(".pid")] + ".refused"


def _group_pids(pgid) -> list:
    """The processes of process group `pgid`: proc_listpids(PROC_PGRP_ONLY) on macOS, /proc on Linux (the stand-in
    the tests use)."""
    if sys.platform == "darwin":
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
        lib.proc_listpids.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_int]
        lib.proc_listpids.restype = ctypes.c_int
        buffer = (ctypes.c_int * 4096)()
        got = lib.proc_listpids(PROC_PGRP_ONLY, int(pgid), buffer, ctypes.sizeof(buffer))
        if got <= 0:
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error) if error else "proc_listpids found no process")
        return [pid for pid in buffer[:got // ctypes.sizeof(ctypes.c_int)] if pid > 0]
    found = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/stat", encoding="ascii", errors="replace") as fh:
                fields = fh.read().rsplit(")", 1)[1].split()
        except OSError:
            continue
        if int(fields[2]) == int(pgid):
            found.append(int(entry))
    return found


def group_footprint(pgid, *, pids=_group_pids, read=None) -> int:
    """The footprint of every process of the group `pgid` together (vLLM's API server and its engine, which holds the
    model): contain.footprint of each. OSError when the group's first process cannot be read (it ended); a member that
    ends between the listing and its reading counts nothing."""
    read = read or base.contain_module().footprint
    total = read(pgid)
    for pid in pids(pgid):
        if pid == pgid:
            continue
        try:
            total += read(pid)
        except OSError:
            pass
    return total


def _watch_group(child, cap, *, poll):
    return base.contain_module().watch(child, cap, poll=poll, read=group_footprint)


def serve(config, *, watch=None) -> int:
    own_folder(config["cache"])
    base._remove(refused_file(config))
    problem = base.check_files(config["model"], config["files"]) or \
        base.check_files(config["config_dir"], config["config_files"])
    if problem:
        base.log(f"server: not started: {problem}. Make the files again: nsf services fetch model --yes")
        Path(refused_file(config)).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        Path(refused_file(config)).write_text(problem + "\n", encoding="utf-8")
        return 0                        # launchd must not start it again every 10 s; the log and status say why
    own_folder(config["sockets"])
    empty_sockets(config)
    fresh_tmp(config)
    base.log(f"server: starting vLLM with its Metal plugin on Apple's GPU ({config['max_seqs']} requests at once, at "
             f"most {config['max_len']} tokens each, a KV cache of {config['kv_bytes'] / 2 ** 30:.1f} GiB), memory "
             f"cap {config['cap_bytes'] / 2 ** 30:.1f} GiB for its processes together")
    return base.supervise(server_argv(config), server_env(config), config["cap_bytes"], config["pid_files"]["server"],
                          "server", watch=watch or _watch_group)


def front(config, *, watch=None) -> int:
    own_folder(config["cache"])
    own_folder(config["sockets"])
    plain_socket(config)
    digest = base.catalog_digest(config["files"])
    base.log("front: starting")
    return base.supervise(front_argv(config, digest), {"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
                          config["front_cap_bytes"], config["pid_files"]["front"], "front", watch=watch)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("what", choices=("server", "front"))
    ap.add_argument("--config", required=True, help="the settings file darwin/model_metal.py writes")
    a = ap.parse_args(argv)
    config = read_config(a.config)
    return serve(config) if a.what == "server" else front(config)


if __name__ == "__main__":
    sys.exit(main())
