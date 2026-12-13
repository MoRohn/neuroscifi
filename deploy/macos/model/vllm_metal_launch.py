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

What its profile cannot hold, the launcher watches (MS-24a, the security review of a27baa6e): model-vllm.sb lets it
listen on a TCP port, because PyTorch's gloo does even for one process, and a rule cannot name the address. Every
second the launcher lists the internet sockets (TCP and UDP, lsof) of the server's process group and of every other
process of this account that runs under the server's sandbox (one that left the group with setsid(), whatever name it
gives itself); on one not on 127.0.0.1 or ::1, or when they cannot be read 5 times in a row, it kills them all and
launchd starts the server again. Those other processes are counted in the memory cap too, and killed before each start
and after each stop (and by nsf when it stops or switches the model, and at uninstall).

A process is the server's when its sandbox says so, which a process cannot change or drop (the security re-review of
a1487f2a: a name or an executable path is the process's own choice): sandbox_check() finds it sandboxed, and its
sandbox lets it read the server's own folders and refuses it the home folder and one file in its cache folder, which
of NeuroSciFi's profiles only model-vllm.sb's does (server_process()). Its identity is checked again immediately
before each kill, so a process number used again since is left alone; at each of the guard's readings the server's
first process must still be recognised (and the launcher not), else the reading counts as failed.

Before each start the cache folder is emptied whole (shutil.rmtree, which does not follow links on macOS), so nothing
the server wrote in one run is there for the next.

The standard library only; run by the environment's CPython itself (the venv's python resolved, -I -S); the `strays`
command (nsf's, after the agents are stopped) runs on any Python 3 of this account."""
from __future__ import annotations

import argparse
import ctypes
import importlib.util
import json
import os
from pathlib import Path
import pwd
import shutil
import signal
import stat
import subprocess
import sys
import threading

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
PROC_UID_ONLY = 4               # <libproc.h>: proc_listpids() of one effective user
SANDBOX_FILTER_NONE = 0         # libsystem_sandbox's enum sandbox_filter_type: no filter (is it sandboxed at all)
SANDBOX_FILTER_PATH = 1         # the same: the argument is a path
NOT_THE_SERVER = ".nsf-not-the-server"   # a file in the cache folder model-vllm.sb refuses (server_process)
LSOF = "/usr/sbin/lsof"
LOOPBACK = ("127.0.0.1", "::1")
IP_POLL = 1.0                   # seconds between two readings of the server's internet sockets
IP_UNREAD = 5                   # readings in a row that failed, after which the server is killed


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base = _load("nsf_memory_launch", MACOS / "memory" / "launch.py")     # supervise, check_files, catalog_digest ...
# vLLM may take longer than launchd's 20 s (its ExitTimeOut) to end after a SIGTERM; launchd then kills this launcher
# and vLLM's group, a session of its own, lived on (GitHub's runner, run 49113087230). So its group is killed after 10
# s, well inside launchd's 20, in this launcher's own copy of launch.py only.
base.STOP_SECONDS = 10.0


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


def front_argv(config, digest, listen_fd) -> list:
    """front.py (kind model) under front.sb on the venv's interpreter (-I -S imports nothing of the venv); as many
    slots as vLLM takes requests at once, serving the listening socket handed over as `listen_fd` (front.sb allows it
    no TCP bind: base.listen_socket, MS-26)."""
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
            "--loaded-sha256", digest, "--listen-fd", str(int(listen_fd)), "--slots", str(config["max_seqs"])]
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


def fresh_cache(config) -> str:
    """The cache folder emptied whole before each start (vLLM's caches, its process group store and temporary files:
    nothing of an earlier run is kept for the next), then made again, a plain folder of this account (own_folder),
    with its temporary folder. shutil.rmtree removes without following a link (its fd-based way, which macOS has:
    shutil.rmtree.avoids_symlink_attacks); a cache folder that is itself a link is unlinked, never followed."""
    if not shutil.rmtree.avoids_symlink_attacks:
        raise SystemExit("vllm_metal_launch.py: this Python cannot remove a folder without following links in it")
    cache = config["cache"]
    if os.path.islink(cache) or os.path.isfile(cache):
        os.unlink(cache)
    elif os.path.isdir(cache):
        shutil.rmtree(cache)
    own_folder(cache)
    tmp = server_env(config)["TMPDIR"]
    os.mkdir(tmp, 0o700)
    os.close(os.open(os.path.join(cache, NOT_THE_SERVER), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    return tmp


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


def _processes() -> list:
    """The processes of this account (its effective user): proc_listpids(PROC_UID_ONLY) on macOS, /proc on Linux (the
    tests' stand-in)."""
    if sys.platform == "darwin":
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
        lib.proc_listpids.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_int]
        lib.proc_listpids.restype = ctypes.c_int
        buffer = (ctypes.c_int * 16384)()
        got = lib.proc_listpids(PROC_UID_ONLY, os.geteuid(), buffer, ctypes.sizeof(buffer))
        if got <= 0:
            raise OSError(ctypes.get_errno(), "the processes of this account could not be listed")
        return [pid for pid in buffer[:got // ctypes.sizeof(ctypes.c_int)] if pid > 0]
    found = []
    for entry in os.listdir("/proc"):
        try:
            if entry.isdigit() and os.stat(f"/proc/{entry}").st_uid == os.geteuid():
                found.append(int(entry))
        except OSError:
            continue
    return found


_SANDBOX = []


def _sandbox_check():
    """libsystem_sandbox's sandbox_check(pid, operation, type, ...) and its SANDBOX_CHECK_NO_REPORT (no refusal written
    to the system log for the question). OSError when this Mac has neither."""
    if not _SANDBOX:
        if sys.platform != "darwin":
            raise OSError("no sandbox_check() on this system")
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
        try:
            check = lib.sandbox_check
            no_report = ctypes.c_int.in_dll(lib, "SANDBOX_CHECK_NO_REPORT").value
        except (AttributeError, ValueError) as error:
            raise OSError(f"sandbox_check() is not there: {error}") from None
        check.restype = ctypes.c_int
        check.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]      # the path goes as a variadic argument
        _SANDBOX.append((check, no_report))
    return _SANDBOX[0]


def identity_paths(config, *, home=None) -> dict:
    """What model-vllm.sb answers about paths, and nothing else of this account's processes does (server_process):
    "read": the folders it reads (its cache, environment, model, config and socket folders: the profile's own set);
    "refused": the home folder, and NOT_THE_SERVER inside its cache folder, a file the profile refuses though a grant
    of the whole cache folder (an application given it in an Open dialog) would cover it."""
    home = home or pwd.getpwuid(os.geteuid()).pw_dir
    cache = os.path.realpath(config["cache"])
    return {"read": [cache] + [os.path.realpath(config[k]) for k in ("venv", "model", "config_dir", "sockets")],
            "refused": [os.path.realpath(home), os.path.join(cache, NOT_THE_SERVER)]}


def server_process(pid, config, *, check=None, home=None) -> bool:
    """True when process `pid` runs under the server's sandbox: sandboxed at all (sandbox_check with no operation: 1),
    its sandbox lets it read each folder of identity_paths()["read"] (0) and refuses it each path of ["refused"] (1).
    Of this account's processes only model-vllm.sb's answer so: NeuroSciFi's other profiles do not read those folders;
    a process that is not sandboxed, or under a sandbox that reads the home folder, is not the server's; nor is an
    application given the cache folder (it may read NOT_THE_SERVER). The process cannot change the answer: not by its
    name, its arguments, its session, the program it starts, or a second sandbox (refused on the runner: run
    49134597007). Asked of writes, or of a path that does not exist, sandbox_check answered 1 for every process,
    unsandboxed ones too (run 49133951621): only reads of existing paths are asked. The path goes as sandbox_check's
    variadic argument."""
    check = check or _sandbox_check
    call, no_report = check()
    if call(int(pid), None, SANDBOX_FILTER_NONE) != 1:
        return False
    paths = identity_paths(config, home=home)

    def read(path):
        return call(int(pid), b"file-read-data", SANDBOX_FILTER_PATH | no_report, ctypes.c_char_p(os.fsencode(path)))
    return all(read(path) == 0 for path in paths["read"]) and all(read(path) == 1 for path in paths["refused"])


def strays(config, *, processes=_processes, identify=server_process) -> list:
    """The processes of this account under the server's sandbox (server_process) other than this launcher: the
    server's, in its group or not. OSError when they cannot be listed or asked."""
    return [pid for pid in processes() if pid != os.getpid() and identify(pid, config)]


def _kill_if_server(pid, config, identify) -> bool:
    """SIGKILL `pid` if it is still the server's (its identity checked again just before: a process number may have
    been used again since it was listed). True when it was killed."""
    try:
        if not identify(pid, config):
            return False
        os.kill(pid, signal.SIGKILL)
    except (ProcessLookupError, OSError):
        return False
    return True


def kill_strays(config, when, *, processes=_processes, identify=server_process) -> list:
    """Kill (SIGKILL) every process strays() finds, each checked again just before, saying so in the log; [] when
    there is none."""
    found = [pid for pid in strays(config, processes=processes, identify=identify)
             if _kill_if_server(pid, config, identify)]
    if found:
        base.log(f"server: {len(found)} process(es) under its sandbox still running {when}, killed: {found}")
    return found


def ip_sockets(pids, *, run=subprocess.run) -> list:
    """The local addresses ("127.0.0.1:5000", "[::1]:5000", "*:5000") of every internet socket (TCP and UDP,
    listening, bound or connected) of processes `pids`, read with lsof. lsof's status 1 also means that one of them
    ended, so its listing is read either way; OSError when lsof gives another status."""
    done = run([LSOF, "-nP", "-a", "-p", ",".join(str(int(p)) for p in pids), "-i", "-F", "n"], capture_output=True,
               text=True, errors="replace", timeout=10, stdin=subprocess.DEVNULL)
    if done.returncode not in (0, 1):
        raise OSError(f"lsof gave exit status {done.returncode}")
    return [line[1:].split("->", 1)[0] for line in (done.stdout or "").splitlines() if line.startswith("n")]


def on_loopback(name) -> bool:
    host, sep, port = name.rpartition(":")
    return bool(sep) and port.isdigit() and host.strip("[]").split("%", 1)[0] in LOOPBACK


def guard(pgid, config, done, found, seen, *, pids=None, others=None, read=ip_sockets, poll=IP_POLL,
          unread=IP_UNREAD, identify=server_process) -> None:
    """Until `done` is set, every `poll` seconds: the members (the group `pgid` and strays()) into seen["strays"],
    then their internet sockets; on one not on 127.0.0.1 or ::1, or after `unread` readings in a row that failed,
    append why to `found` and kill them all. Run in a thread of its own beside the memory watchdog."""
    pids = pids or _group_pids
    others = others or (lambda: strays(config))
    missed, extra = 0, []
    while not done.wait(poll):
        try:
            # the group's first process must still be recognised as the server's, and this launcher not: if a macOS
            # update changed sandbox_check's answers, strays() would find nothing and the guard would watch less
            if not identify(pgid, config) or identify(os.getpid(), config):
                raise OSError("its sandbox cannot be recognised")
            extra = others()
            seen["strays"] = extra
            members = sorted(set(pids(pgid)) | set(extra))
            outside = [name for name in read(members) if not on_loopback(name)]
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            missed += 1
            if missed < unread:
                continue
            found.append(f"its internet sockets could not be read, or its sandbox recognised, {missed} times in a row "
                         f"({type(error).__name__}: {error})")
        else:
            missed = 0
            if not outside:
                continue
            found.append(f"it held an internet socket on {', '.join(sorted(set(outside)))}, not on 127.0.0.1 or ::1")
        base._kill(pgid)
        for pid in extra:
            _kill_if_server(pid, config, identify)
        return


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


def guarded_watch(config, *, guard_args=None):
    """The server's watchdog: contain.watch on the footprint of its group and of the strays the socket guard last
    found, with the socket guard (guard()) in a thread beside it."""
    def run(child, cap, *, poll):
        done, found, seen = threading.Event(), [], {}

        def footprint(pgid):
            return group_footprint(pgid, pids=lambda g: sorted(set(_group_pids(g)) | set(seen.get("strays", ()))))
        thread = threading.Thread(target=guard, args=(child.pid, config, done, found, seen),
                                  kwargs=guard_args or {}, name="nsf-ip-sockets", daemon=True)
        thread.start()
        try:
            return base.contain_module().watch(child, cap, poll=poll, read=footprint)
        finally:
            done.set()
            if found:
                base.log(f"server: stopped by the socket guard: {found[0]}; launchd starts it again")
    return run


def serve(config, *, watch=None) -> int:
    own_folder(config["cache"])
    base._remove(refused_file(config))
    problem = base.check_files(config["model"], config["files"]) or \
        base.check_files(config["config_dir"], config["config_files"])
    if not problem:
        try:
            _processes() and _sandbox_check()
        except OSError as error:            # without them nothing that leaves its group could be found: not started
            problem = f"the processes under its sandbox cannot be found on this Mac ({error})"
    if problem:
        base.log(f"server: not started: {problem}. Make the files again: nsf services fetch model --yes")
        Path(refused_file(config)).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        Path(refused_file(config)).write_text(problem + "\n", encoding="utf-8")
        return 0                        # launchd must not start it again every 10 s; the log and status say why
    own_folder(config["sockets"])
    empty_sockets(config)
    kill_strays(config, "before its start")
    fresh_cache(config)
    base.log(f"server: starting vLLM with its Metal plugin on Apple's GPU ({config['max_seqs']} requests at once, at "
             f"most {config['max_len']} tokens each, a KV cache of {config['kv_bytes'] / 2 ** 30:.1f} GiB), memory "
             f"cap {config['cap_bytes'] / 2 ** 30:.1f} GiB for its processes together")
    try:
        return base.supervise(server_argv(config), server_env(config), config["cap_bytes"],
                              config["pid_files"]["server"], "server", watch=watch or guarded_watch(config))
    finally:
        kill_strays(config, "after it ended")


def front(config, *, watch=None, take=None) -> int:
    own_folder(config["cache"])
    own_folder(config["sockets"])
    plain_socket(config)
    digest = base.catalog_digest(config["files"])
    fd = base.listen_socket("listen", config["port"], take=take)
    try:
        argv = front_argv(config, digest, fd)
    except BaseException:
        base.give_back(fd)
        raise
    base.log("front: starting")
    return base.supervise(argv, {"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"}, config["front_cap_bytes"],
                          config["pid_files"]["front"], "front", watch=watch, pass_fds=(fd,))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("what", choices=("server", "front", "strays"))
    ap.add_argument("--config", required=True, help="the settings file darwin/model_metal.py writes")
    a = ap.parse_args(argv)
    if a.what == "strays":                  # after the agents are stopped (model_metal.VllmMetal.stop, nsf uninstall)
        print(json.dumps({"killed": kill_strays(read_config(a.config), "after the agents were stopped")}))
        return 0
    if a.what == "front":                       # the part with a Sockets entry: a refusal holds it closed
        return base.holding(("listen",), "front", lambda: front(read_config(a.config)), watch_paths=(a.config,))
    return serve(read_config(a.config))


if __name__ == "__main__":
    sys.exit(main())
