#!/usr/bin/env python3
"""Speech recognition on a Mac (package MS-21): the launcher of whisper.cpp's whisper-server and of its front, run by
their launchd agents (src/neuroscifi/machine/darwin/asr.py builds the server, writes the agents and this launcher's
settings file).

  asr_launch.py server --config FILE   whisper-server (built here from pinned source) under deploy/macos/sandbox/
                                       runtime.sb: no network at all, only its own Unix socket; reads its program, the
                                       one weights file and its cache folder; writes only its cache folder and socket
  asr_launch.py front  --config FILE   deploy/macos/front.py (kind asr) under front.sb: the key, /v1/models, /metrics
                                       and /health the contract needs, on 127.0.0.1:18431, reaching the server by its
                                       Unix socket only

Before the server starts, the weights file is checked against the catalog's size and sha256 (the settings file carries
the catalog's line); a file that differs keeps it from starting, with the reason in the log and in <run>/<name>.refused,
and the launcher ends with status 0 so launchd does not start it again every 10 s. The digest of the checked line is
passed to the front (--loaded-sha256), which reports it in /health's X-NSF-Loaded-Sha256 (the contract's X5).

whisper-server runs on the processor (its build has no Metal, and the profile opens no GPU): see
docs/platform/MACOS_ASR.md. Each process runs under the memory watchdog of deploy/macos/contain.py through the
supervise() of deploy/macos/memory/launch.py, which this file loads by its path (its pid file, its signals, its exit
statuses are the memory service's). The standard library only; run as `<venv>/bin/python -I -S asr_launch.py ...`."""
from __future__ import annotations

import argparse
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
SERVED_FILE = "ggml-large-v3-turbo.bin"
INFERENCE_PATH = "/v1/audio/transcriptions"        # whisper-server's own route name: the contract's, as the client sends it


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base = _load("nsf_memory_launch", MACOS / "memory" / "launch.py")     # supervise, check_files, catalog_digest ...


def read_config(path) -> dict:
    with open(path, encoding="utf-8") as fh:
        config = json.load(fh)
    if not isinstance(config, dict) or config.get("format") != FORMAT or config.get("service") != "asr":
        raise SystemExit(f"asr_launch.py: {path} is not this launcher's settings file (asr, format {FORMAT})")
    for key in ("venv", "python", "server", "model", "key_file", "cache", "sockets", "port", "served_name", "threads",
                "cap_bytes", "front_cap_bytes", "pid_files", "files"):
        if key not in config:
            raise SystemExit(f"asr_launch.py: {path} has no {key!r}")
    config["config_file"] = str(path)
    return config


def socket_path(config) -> str:
    path = os.path.join(config["sockets"], "asr.sock")     # whisper-server takes a path ending in .sock as a socket
    if len(os.fsencode(path)) > base.SOCKET_MAX:
        raise SystemExit(f"asr_launch.py: the socket path {path} is longer than {base.SOCKET_MAX} bytes (macOS's "
                         "limit); the settings must name a shorter folder")
    return path


def server_env(config) -> dict:
    """Nothing of the launcher's own environment: its folders are its cache folder, the only one it may write."""
    cache = config["cache"]
    return {"PATH": "/usr/bin:/bin", "HOME": cache, "TMPDIR": os.path.join(cache, "tmp")}


def server_argv(config) -> list:
    """whisper-server under runtime.sb (contain): its weights file, its socket, the contract's route, the processor
    (-ng; the profile opens no GPU), the threads the settings give."""
    program = os.path.realpath(config["server"])
    folder = os.path.dirname(program)
    argv = [program, "-m", os.path.join(config["model"], SERVED_FILE), "--host", socket_path(config),
            "--inference-path", INFERENCE_PATH, "--public", config["cache"], "-t", str(int(config["threads"])), "-ng"]
    values = {"RUNTIME": folder, "CODE": folder, "MODELS": config["model"], "CACHE": config["cache"],
              "LOGS": config["cache"], "SOCKET": socket_path(config)}
    return base.contain_module().contain(argv, "asr", values)


def front_argv(config, digest, listen_fd) -> list:
    """front.py (kind asr) under front.sb on the venv's interpreter (-I -S imports nothing of the venv), serving the
    listening socket handed over as `listen_fd` (front.sb allows it no TCP bind: base.listen_socket)."""
    python = os.path.realpath(config["python"])
    runtime = base.runtime_of(config["python"])
    key = os.path.realpath(config["key_file"])
    if runtime == "/" or runtime == os.path.realpath(Path.home()) or key == runtime or \
            key.startswith(runtime.rstrip("/") + "/"):
        raise SystemExit(f"asr_launch.py: the Python installation the venv names ({runtime}) would open the key or "
                         "the whole of the home folder to the front's profile; make the venv again from a Python "
                         "of its own")
    argv = [python, "-I", "-S", "-B", str(FRONT), "--kind", "asr", "--port", str(config["port"]), "--served-name",
            config["served_name"], "--key-file", config["key_file"], "--upstream", f"unix:{socket_path(config)}",
            "--loaded-sha256", digest, "--listen-fd", str(int(listen_fd))]
    values = {"RUNTIME": runtime, "CODE": str(MACOS), "KEY_FILE": config["key_file"], "PORT": config["port"],
              "UPSTREAM_SOCKET": socket_path(config)}
    return base.contain_module().contain(argv, "front", values)


def cache_folder(config) -> None:
    """The cache folder (it is also the log folder of runtime.sb's profile): this account's own plain folder, never a
    link, 0700. The profile grants the whole folder as the launcher names it, resolved: a link to the home folder put
    there would grant the home folder. Kept as a function of its own to fold into memory/launch.py's one later."""
    folder = config["cache"]
    Path(folder).parent.mkdir(parents=True, exist_ok=True)
    try:
        os.mkdir(folder, 0o700)
    except FileExistsError:
        pass
    seen = os.lstat(folder)
    if stat.S_ISLNK(seen.st_mode) or not stat.S_ISDIR(seen.st_mode) or seen.st_uid != os.getuid():
        raise SystemExit(f"asr_launch.py: {folder} is not a plain folder of this account (a link, a file or another "
                         "account's folder); remove it and start again")
    os.chmod(folder, 0o700)


def plain_socket(config) -> None:
    """The socket path holds a socket or nothing: a link or any other file there is removed before the front's profile
    is given the path (it would reach whatever the link names)."""
    path = socket_path(config)
    try:
        seen = os.lstat(path)
    except FileNotFoundError:
        return
    if not stat.S_ISSOCK(seen.st_mode):
        base.log(f"front: {path} is not a socket (a link or another file): removed")
        base._remove(path)


def refused_file(config) -> str:
    return config["pid_files"]["server"][:-len(".pid")] + ".refused"


def serve(config, *, watch=None) -> int:
    cache_folder(config)
    base._remove(refused_file(config))
    problem = base.check_files(config["model"], config["files"])
    if problem:
        base.log(f"server: not started: {problem}. Fetch the file again: nsf services fetch voice --yes")
        Path(refused_file(config)).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        Path(refused_file(config)).write_text(problem + "\n", encoding="utf-8")
        return 0                        # launchd must not start it again every 10 s; the log and status say why
    base.socket_folder(config)
    base._remove(socket_path(config))   # a stale socket of a server that was killed
    env = server_env(config)
    os.makedirs(env["TMPDIR"], exist_ok=True, mode=0o700)
    base.log(f"server: starting (processor, {int(config['threads'])} threads), memory cap "
             f"{config['cap_bytes'] / 2 ** 30:.1f} GiB")
    return base.supervise(server_argv(config), env, config["cap_bytes"], config["pid_files"]["server"], "server",
                          watch=watch)


def front(config, *, watch=None, take=None) -> int:
    base.socket_folder(config)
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
    ap.add_argument("what", choices=("server", "front"))
    ap.add_argument("--config", required=True, help="the settings file darwin/asr.py writes")
    a = ap.parse_args(argv)
    if a.what == "front":                       # the part with a Sockets entry: a refusal holds it closed
        return base.holding(("listen",), "front", lambda: front(read_config(a.config)), watch_paths=base.watched(a.config, read_config))
    return serve(read_config(a.config))


if __name__ == "__main__":
    sys.exit(main())
