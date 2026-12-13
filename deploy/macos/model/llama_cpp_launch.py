#!/usr/bin/env python3
"""The local model and the vision model on a Mac (packages MS-24t, MS-24b, mac-vision): the launcher of llama.cpp's
llama-server and of its front, run by their launchd agents (src/neuroscifi/machine/darwin/model.py and vision.py build
the server, make the model files, write the agents and this launcher's settings file). The settings file says which
service it is: "model" (one file, the front on 127.0.0.1:8811) or "vision" (the language file and its image part,
llama.cpp's mmproj, in one folder; the front, kind vision, on 127.0.0.1:8826, the Spark's vision port).

  llama_cpp_launch.py server --config FILE   llama-server (built here from pinned source) under deploy/macos/sandbox/
                                             model.sb: no network at all, only its own Unix socket; reads its program,
                                             the one model file's folder and its cache folder; writes only inside its
                                             cache folder and its socket; Apple's GPU only with METAL "1"
  llama_cpp_launch.py front  --config FILE   deploy/macos/front.py (kind model) under front.sb: the key, /v1/models,
                                             /metrics, /health and admission by priority, on 127.0.0.1:8811 (the
                                             Spark's port), reaching the server by its Unix socket only

Before the server starts, each model file is checked against the size and sha256 its settings carry (the catalog's
pin, or, while the catalog pins no reference conversion, this Mac's first conversion: owner decision D3); a file that
differs keeps it from starting, with the reason in the log and in <run>/<name>.refused, and the launcher ends with
status 0 so launchd does not start it again every 10 s. The digest of the checked line is passed to the front
(--loaded-sha256), which reports it in /health's X-NSF-Loaded-Sha256 (the contract's X5).

What llama-server is asked (the Spark's deploy/vllm/vllm.env, as far as llama-server has the same thing): the file's
own chat template rendered by its jinja engine (--jinja: Qwen's template, hermes-style tool calls parsed into
tool_calls), the served name, a KV cache sized by the settings (`slots` requests at once, each with its own `max_len`
tokens: ctx is their product, never shared), no built-in chat app, no /slots, no automatic resizing (-fit off), no prompt cache beyond the slots' own
(-cram 0), offline; for the vision model also its image part (--mmproj) and the Spark's image sizes as image token
limits (--image-min-tokens, --image-max-tokens), while the front holds the Spark's images per request. Its own key
option is not used: the front checks the key, and the server's socket is in a folder
only this account can enter. Each process runs under the memory watchdog of deploy/macos/contain.py through the
supervise() of deploy/macos/memory/launch.py, which this file loads by its path. The standard library only; run as
`<venv>/bin/python -I -S llama_cpp_launch.py ...`."""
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
KEYS = ("venv", "python", "server", "model", "file", "key_file", "cache", "sockets", "port", "served_name", "threads",
        "ctx", "slots", "max_len", "metal", "cap_bytes", "front_cap_bytes", "pid_files", "files")
VISION_KEYS = ("projector", "image_min_tokens", "image_max_tokens", "max_images")
SERVICES = ("model", "vision")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base = _load("nsf_memory_launch", MACOS / "memory" / "launch.py")     # supervise, check_files, catalog_digest ...


def read_config(path) -> dict:
    with open(path, encoding="utf-8") as fh:
        config = json.load(fh)
    if not isinstance(config, dict) or config.get("format") != FORMAT or config.get("service") not in SERVICES:
        raise SystemExit(f"llama_cpp_launch.py: {path} is not this launcher's settings file (model or vision, format "
                         f"{FORMAT})")
    vision = config["service"] == "vision"
    for key in KEYS + (VISION_KEYS if vision else ()):
        if key not in config:
            raise SystemExit(f"llama_cpp_launch.py: {path} has no {key!r}")
    files = config["files"]
    named = [config["file"], config["projector"]] if vision else [config["file"]]
    if not isinstance(files, list) or not all(isinstance(f, dict) for f in files) or \
            [f.get("path") for f in files] != named or any(os.path.basename(n) != n or n in ("", ".", "..")
                                                           for n in named):
        raise SystemExit(f"llama_cpp_launch.py: {path} names no one checked line for each of {', '.join(named)} (plain "
                         "file names, in that order)")
    numbers = ("ctx", "slots", "max_len", "threads", "port") + (VISION_KEYS[1:] if vision else ())
    for key in numbers:
        if not isinstance(config[key], int) or isinstance(config[key], bool) or config[key] <= 0:
            raise SystemExit(f"llama_cpp_launch.py: {path}: {key} is not a positive whole number")
    if config["ctx"] != config["slots"] * config["max_len"]:
        raise SystemExit(f"llama_cpp_launch.py: {path}: ctx is not slots times max_len")
    if vision and config["image_min_tokens"] > config["image_max_tokens"]:
        raise SystemExit(f"llama_cpp_launch.py: {path}: image_min_tokens is above image_max_tokens")
    config["config_file"] = str(path)
    return config


def socket_path(config) -> str:
    # llama-server takes a host ending in .sock as a socket
    path = os.path.join(config["sockets"], f"{config['service']}.sock")
    if len(os.fsencode(path)) > base.SOCKET_MAX:
        raise SystemExit(f"llama_cpp_launch.py: the socket path {path} is longer than {base.SOCKET_MAX} bytes "
                         "(macOS's limit); the settings must name a shorter folder")
    return path


def server_env(config) -> dict:
    """Nothing of the launcher's own environment (llama-server reads LLAMA_ARG_* variables: none passes): its folders
    are its cache folder, the only one it may write."""
    cache = config["cache"]
    return {"PATH": "/usr/bin:/bin", "HOME": cache, "TMPDIR": os.path.join(cache, "tmp")}


def server_argv(config) -> list:
    """llama-server under model.sb (contain): its model file, its socket, its served name and KV cache, the chat
    template of the file through its jinja engine, Apple's GPU (every layer) with METAL "1" or the processor; for the
    vision model also its image part and the image token limits."""
    program = os.path.realpath(config["server"])
    folder = os.path.dirname(program)
    metal = bool(config["metal"])
    argv = [program, "-m", os.path.join(config["model"], config["file"]), "--host", socket_path(config),
            "--alias", config["served_name"], "-c", str(config["ctx"]), "-np", str(config["slots"]),
            "--no-kv-unified", "--jinja", "--no-webui", "--no-slots",
            "-ngl", "999" if metal else "0", "-fit", "off", "-cram", "0", "-t", str(int(config["threads"])),
            "--offline"]
    if config["service"] == "vision":
        argv += ["--mmproj", os.path.join(config["model"], config["projector"]), "--image-min-tokens",
                 str(config["image_min_tokens"]), "--image-max-tokens", str(config["image_max_tokens"])]
    values = {"RUNTIME": folder, "CODE": folder, "MODELS": config["model"], "CACHE": config["cache"],
              "LOGS": config["cache"], "SOCKET": socket_path(config), "METAL": "1" if metal else "0"}
    return base.contain_module().contain(argv, "model-llama", values)


def front_argv(config, digest, listen_fd) -> list:
    """front.py (kind model or vision) under front.sb on the venv's interpreter (-I -S imports nothing of the venv),
    serving the listening socket handed over as `listen_fd` (front.sb allows it no TCP bind: base.listen_socket)."""
    python = os.path.realpath(config["python"])
    runtime = base.runtime_of(config["python"])
    key = os.path.realpath(config["key_file"])
    if runtime == "/" or runtime == os.path.realpath(Path.home()) or key == runtime or \
            key.startswith(runtime.rstrip("/") + "/"):
        raise SystemExit(f"llama_cpp_launch.py: the Python installation the venv names ({runtime}) would open the key "
                         "or the whole of the home folder to the front's profile; make the venv again from a Python "
                         "of its own")
    argv = [python, "-I", "-S", "-B", str(FRONT), "--kind", config["service"], "--port", str(config["port"]),
            "--served-name", config["served_name"], "--key-file", config["key_file"], "--upstream",
            f"unix:{socket_path(config)}", "--loaded-sha256", digest, "--listen-fd", str(int(listen_fd)), "--slots",
            str(config["slots"])]
    if config["service"] == "vision":
        argv += ["--max-images", str(config["max_images"])]
    values = {"RUNTIME": runtime, "CODE": str(MACOS), "KEY_FILE": config["key_file"], "PORT": config["port"],
              "UPSTREAM_SOCKET": socket_path(config)}
    return base.contain_module().contain(argv, "front", values)


def cache_folder(config) -> None:
    """The cache folder (also the log folder of model.sb): this account's own plain folder, never a link, 0700. The
    profile grants the folder's contents as the launcher names it, resolved: a link to the home folder put there would
    grant the home folder, so a link (or a file, or another account's folder) stops the start."""
    folder = config["cache"]
    Path(folder).parent.mkdir(parents=True, exist_ok=True)
    try:
        os.mkdir(folder, 0o700)
    except FileExistsError:
        pass
    seen = os.lstat(folder)
    if stat.S_ISLNK(seen.st_mode) or not stat.S_ISDIR(seen.st_mode) or seen.st_uid != os.getuid():
        raise SystemExit(f"llama_cpp_launch.py: {folder} is not a plain folder of this account (a link, a file or "
                         "another account's folder); remove it and start again")
    os.chmod(folder, 0o700)


def plain_socket(config) -> None:
    """The socket path holds a socket or nothing: a link or any other file there is removed before a profile is given
    the path (it would reach whatever the link names)."""
    path = socket_path(config)
    try:
        seen = os.lstat(path)
    except FileNotFoundError:
        return
    if not stat.S_ISSOCK(seen.st_mode):
        base.log(f"{path} is not a socket (a link or another file): removed")
        base._remove(path)


def refused_file(config) -> str:
    return config["pid_files"]["server"][:-len(".pid")] + ".refused"


def serve(config, *, watch=None) -> int:
    cache_folder(config)
    base._remove(refused_file(config))
    problem = base.check_files(config["model"], config["files"])
    if problem:
        base.log(f"server: not started: {problem}. Make the file again: nsf services fetch {config['service']} --yes")
        Path(refused_file(config)).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        Path(refused_file(config)).write_text(problem + "\n", encoding="utf-8")
        return 0                        # launchd must not start it again every 10 s; the log and status say why
    base.socket_folder(config)
    base._remove(socket_path(config))   # a stale socket of a server that was killed
    env = server_env(config)
    os.makedirs(env["TMPDIR"], exist_ok=True, mode=0o700)
    where = "Apple's GPU" if config["metal"] else "the processor"
    base.log(f"server: starting on {where} ({config['slots']} requests at once, {config['ctx']} tokens of context in "
             f"all, at most {config['max_len']} each), memory cap {config['cap_bytes'] / 2 ** 30:.1f} GiB")
    return base.supervise(server_argv(config), env, config["cap_bytes"], config["pid_files"]["server"], "server",
                          watch=watch)


def front(config, *, watch=None, take=None) -> int:
    cache_folder(config)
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
    ap.add_argument("--config", required=True, help="the settings file darwin/model.py writes")
    a = ap.parse_args(argv)
    if a.what == "front":                       # the part with a Sockets entry: a refusal holds it closed
        return base.holding(("listen",), "front", lambda: front(read_config(a.config)), watch_paths=base.watched(a.config, read_config))
    return serve(read_config(a.config))


if __name__ == "__main__":
    sys.exit(main())
