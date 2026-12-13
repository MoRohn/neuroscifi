"""The local model on a Mac through vllm-metal (package MS-24a), on Linux with fakes: the pins (vLLM's and vllm-metal's
wheels, the lock, mlx-lm's archive and its build tools), the config and tokenizer entry, the launcher's settings,
checks, environment and argv (deploy/macos/model/vllm_metal_launch.py, model-vllm.sb), the group watchdog, the
install and the agents (machine/darwin/model_metal.py), the switch between the two providers of the local model, the
person's choice at setup (--model-provider, D23), the services path, the removal and the runner's workflow.

What only a Mac shows: sandbox-exec and launchd running these argv, MLX on Apple's GPU under model-vllm.sb, vLLM
serving the file, and the speed. The macos-model-metal workflow runs the tiny model on GitHub's runner."""
import hashlib
import importlib.util
import functools
import json
import plistlib
import os
from pathlib import Path
import re
import stat
import shutil
import subprocess
import sys
import tempfile

import pytest

from neuroscifi import machine, stack
from neuroscifi.machine import providers as common, select
from neuroscifi.machine.darwin import model, model_metal, providers as darwin_providers
from neuroscifi.machine.darwin.providers import FromData
from neuroscifi.stack import services, weights

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "deploy" / "macos" / "providers.json"
FOLDER = ROOT / "deploy" / "macos" / "model"
METAL = FOLDER / "metal"
GIB = 1 << 30
Q8, BF16, CONFIG = model.WEIGHTS, model.SOURCE_ENTRY, model_metal.CONFIG_ENTRY
HEX = re.compile(r"^[0-9a-f]{64}$")


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


launch = _module("nsf_vllm_metal_launch", FOLDER / "vllm_metal_launch.py")
llama_launch = _module("nsf_llama_launch_m", FOLDER / "llama_cpp_launch.py")


def provider():
    return next(p for p in common.read(DATA)["model"] if p.id == "vllm-metal")


# ---- the provider's data and the pins ---------------------------------------------------------------------------------

def test_vllm_metal_is_built_second_on_96_gib_and_says_what_it_cannot_promise():
    first, second = common.read(DATA)["model"]
    assert (first.id, second.id) == ("llama-cpp", "vllm-metal")       # llama.cpp stays the default (D23)
    assert second.built and second.package == "MS-24a" and not second.containers and second.accelerator == "metal"
    assert second.min_memory_gb == 96 and second.memory_decision == "D6"
    said = " ".join((second.runtime, *second.limitations, *(n.what for n in second.prerequisites)))
    for words in ("not the DGX Spark's FP8 file", "D3", "it has not run on a real Mac", "no processor fallback",
                  "not measured on a Mac", "no compiler needed", "macOS 15 or later", "vLLM 0.35.0",
                  "vllm-metal 0.35.0", "MLX 0.32.5"):
        assert words in said, words
    assert not re.search(r"\b(equal to|same as the Spark|as fast as|as accurate as)\b", said)
    assert "Homebrew" not in said and not any(n.admin for n in second.prerequisites)


def test_both_providers_share_the_agents_logs_pids_key_and_file_but_not_their_programs():
    first, second = common.read(DATA)["model"]
    paths = {p.id: {(i["role"], i["path"]) for i in p.installs} for p in (first, second)}
    shared = {r for r in paths["llama-cpp"] & paths["vllm-metal"]}
    assert {r for r, _ in shared} == {"agent", "log", "pid", "key", "convert", "weights"}
    own = dict(sorted(r for r in paths["vllm-metal"] - shared))
    assert own == {"cache": "~/Library/Caches/neuroscifi/model-metal", "config":
                   "~/.config/neuroscifi/inference/model-metal.json",
                   "sockets": "~/Library/Caches/neuroscifi/vl", "venv": "~/.local/share/neuroscifi/venvs/model-metal",
                   "weights": f"~/.local/share/neuroscifi/models/{CONFIG}"}


def test_the_wheels_are_the_publishers_and_every_line_of_the_lock_is_pinned_by_hash():
    source = json.loads((METAL / "source.json").read_text())
    assert source["vllm_metal"]["version"] == source["vllm"]["version"] == "0.35.0"
    assert source["mlx"] == "0.32.5" and source["torch"] == "2.14.0" and source["macos_min"] == "15.0"
    lock = (METAL / "requirements.lock").read_text()
    for name in ("vllm_metal", "vllm"):
        pin = source[name]
        assert pin["wheel"].startswith("https://github.com/") and "/releases/download/" in pin["wheel"]
        assert HEX.match(pin["sha256"]) and f"{pin['wheel']} \\\n    --hash=sha256:{pin['sha256']}" in lock
    assert "cp312" in source["vllm_metal"]["wheel"] and "macosx_15_0_arm64" in source["vllm_metal"]["wheel"]
    for text in (lock, (METAL / "build.lock").read_text()):
        entries = re.split(r"\n(?=[a-z0-9])", "\n".join(line for line in text.splitlines()
                                                        if line and not line.startswith("#")))
        assert entries and all("--hash=sha256:" in e for e in entries), [e for e in entries if "--hash" not in e]
    names = {m.group(1).lower() for m in re.finditer(r"^([A-Za-z0-9_.-]+)(?:==| @ )", lock, re.M)}
    assert {"mlx", "mlx-metal", "torch", "transformers", "vllm", "vllm-metal"} <= names
    assert "mlx-lm" not in names and "mlx_lm" not in names              # built from its pinned archive instead
    assert re.search(r"^mlx==0\.32\.5 ", lock, re.M) and re.search(r"^torch==2\.14\.0 ", lock, re.M)
    pin = source["mlx_lm"]
    assert pin["url"] == f"https://github.com/ml-explore/mlx-lm/archive/{pin['commit']}.tar.gz"
    assert HEX.match(pin["sha256"]) and pin["top"] == f"mlx-lm-{pin['commit']}" and pin["size"] > 0


def test_the_config_entry_is_the_bf16_revisions_own_small_files_and_only_a_macs():
    catalog = weights.catalog()
    entry, source = catalog[CONFIG], catalog[BF16]
    assert entry["only"] == "macos" and entry["service"] == "model"
    assert (entry["repo"], entry["revision"]) == (source["repo"], source["revision"])
    lines = {f["path"]: f for f in source["files"]}
    assert {f["path"] for f in entry["files"]} == {"LICENSE", "config.json", "generation_config.json", "merges.txt",
                                                   "tokenizer.json", "tokenizer_config.json", "vocab.json"}
    assert all(lines[f["path"]] == f for f in entry["files"])
    assert sum(f["size"] for f in entry["files"]) < model_metal.CONFIG_DOWNLOAD
    assert not any(f["path"].endswith(".safetensors") for f in entry["files"])


# ---- the launcher -----------------------------------------------------------------------------------------------------

@pytest.fixture
def sockets():
    """A socket folder short enough for vLLM's sockets (macOS's 103 bytes), whatever the temporary folder's path."""
    folder = Path(tempfile.mkdtemp(prefix="nsfv", dir="/tmp"))
    yield folder / "v"
    shutil.rmtree(folder, ignore_errors=True)


CFG_FILES = [{"path": "config.json", "size": 2, "sha256": hashlib.sha256(b"{}").hexdigest()}]


def settings(tmp_path, **over):
    base = {"format": 1, "service": "model-vllm", "venv": str(tmp_path / "venv"),
            "python": str(tmp_path / "venv" / "bin" / "python"), "model": str(tmp_path / "m"), "file": f"{Q8}.gguf",
            "files": [{"path": f"{Q8}.gguf", "size": 3, "sha256": hashlib.sha256(b"abc").hexdigest()}],
            "config_dir": str(tmp_path / "c"), "config_files": CFG_FILES, "key_file": str(tmp_path / "cfg" / "api_key"),
            "cache": str(tmp_path / "cache"), "sockets": str(tmp_path / "v"), "port": 8811,
            "served_name": "qwen3-30b-a3b-instruct-2507-q8_0", "kv_bytes": 13958643712, "max_len": 32768,
            "max_seqs": 8, "batched_tokens": 4096, "scheduling": "priority", "tool_parser": "hermes",
            "cap_bytes": 60 * GIB, "front_cap_bytes": 256 << 20,
            "pid_files": {"server": str(tmp_path / "run" / "neuroscifi.model.pid"),
                          "front": str(tmp_path / "run" / "neuroscifi.model-front.pid")},
            "config_file": str(tmp_path / "mac.json")}
    return {**base, **over}


def _files(tmp_path, gguf=b"abc", config=b"{}"):
    (tmp_path / "m").mkdir(exist_ok=True)
    (tmp_path / "m" / f"{Q8}.gguf").write_bytes(gguf)
    (tmp_path / "c").mkdir(exist_ok=True)
    (tmp_path / "c" / "config.json").write_bytes(config)


def test_vllm_serves_the_file_on_its_unix_socket_under_model_vllm_sb_with_the_sparks_flags(tmp_path, sockets):
    sockets.mkdir()
    argv = launch.server_argv(settings(tmp_path, sockets=str(sockets)))
    assert argv[:2] == ["/usr/bin/sandbox-exec", "-f"] and argv[2].endswith("deploy/macos/sandbox/model-vllm.sb")
    program = argv.index(str(tmp_path / "venv" / "bin" / "python"))
    params = dict(a.split("=", 1) for a in argv[3:program] if "=" in a)
    assert set(params) == {"PROGRAM", "LAUNCH", "RUNTIME", "VENV", "MODELS", "CONFIG", "CACHE", "SOCKETS", "METAL",
                           "VIRTUAL"}
    assert params["METAL"] == "1" and params["VIRTUAL"] == "0" and params["SOCKETS"] == os.path.realpath(sockets)
    rest = argv[program + 1:]
    assert rest[:5] == ["-I", "-B", "-m", "vllm.entrypoints.cli.main", "serve"]
    assert rest[5] == str(tmp_path / "m" / f"{Q8}.gguf")
    value = {k: rest[rest.index(k) + 1] for k in ("--tokenizer", "--hf-config-path", "--generation-config",
                                                  "--served-model-name", "--uds", "--kv-cache-memory-bytes",
                                                  "--max-model-len", "--max-num-seqs", "--scheduling-policy",
                                                  "--tool-call-parser", "--max-num-batched-tokens")}
    assert value == {"--tokenizer": str(tmp_path / "c"), "--hf-config-path": str(tmp_path / "c"),
                     "--generation-config": str(tmp_path / "c"),
                     "--served-model-name": "qwen3-30b-a3b-instruct-2507-q8_0",
                     "--uds": str(sockets / "model.sock"), "--kv-cache-memory-bytes": "13958643712",
                     "--max-model-len": "32768", "--max-num-seqs": "8", "--scheduling-policy": "priority",
                     "--tool-call-parser": "hermes", "--max-num-batched-tokens": "4096"}
    assert {"--enable-auto-tool-choice", "--enable-prompt-tokens-details", "--disable-uvicorn-access-log"} <= set(rest)
    # no TCP port, no key of its own (the front checks it), no remote code, no download
    assert not {"--port", "--host", "--api-key", "--trust-remote-code", "--gpu-memory-utilization"} & set(rest)
    assert "--max-num-batched-tokens" not in launch.vllm_args(settings(tmp_path, batched_tokens=None,
                                                                         sockets=str(sockets)))


def test_vllm_is_given_nothing_of_the_launchers_environment_and_is_offline(tmp_path, monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "secret")
    monkeypatch.setenv("PYTHONPATH", "/elsewhere")
    env = launch.server_env(settings(tmp_path))
    assert not {"HF_TOKEN", "PYTHONPATH", "USER", "SSH_AUTH_SOCK"} & set(env)
    assert env["HF_HUB_OFFLINE"] == env["TRANSFORMERS_OFFLINE"] == env["VLLM_NO_USAGE_STATS"] == "1"
    assert env["DO_NOT_TRACK"] == "1" and env["VLLM_HOST_IP"] == "127.0.0.1" and env["GLOO_SOCKET_IFNAME"] == "lo0"
    cache = str(tmp_path / "cache")
    assert env["HOME"] == cache and env["TMPDIR"] == cache + "/tmp" and env["VLLM_RPC_BASE_PATH"] == str(tmp_path / "v")
    folders = {k: v for k, v in env.items() if v.startswith("/") and k != "PATH" and k != "VLLM_RPC_BASE_PATH"}
    assert all(v == cache or v.startswith(cache + "/") for v in folders.values()), folders


def test_the_front_reaches_vllm_by_its_socket_with_the_checked_digest_and_its_slots(tmp_path, sockets):
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv" / "pyvenv.cfg").write_text(f"home = {Path(sys.base_prefix) / 'bin'}\n")
    config = settings(tmp_path, sockets=str(sockets))
    argv = launch.front_argv(config, "d" * 64, 5)
    assert argv[2].endswith("deploy/macos/sandbox/front.sb")
    rest = argv[argv.index(str(ROOT / "deploy" / "macos" / "front.py")) + 1:]
    value = {k: rest[rest.index(k) + 1]
             for k in ("--kind", "--port", "--upstream", "--loaded-sha256", "--slots", "--listen-fd")}
    assert value == {"--kind": "model", "--port": "8811", "--upstream": f"unix:{sockets / 'model.sock'}",
                     "--loaded-sha256": "d" * 64, "--slots": "8", "--listen-fd": "5"}   # MS-26: launchd's socket


def test_the_front_takes_launchds_socket_and_hands_it_over_and_a_refusal_holds_it_closed(tmp_path, sockets,
                                                                                      monkeypatch):
    import socket
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv" / "pyvenv.cfg").write_text(f"home = {Path(sys.base_prefix) / 'bin'}\n")
    config = settings(tmp_path, sockets=str(sockets))
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    monkeypatch.setitem(config, "port", listener.getsockname()[1])
    seen = {}

    def supervise(argv, env, cap, pid_file, what, *, watch=None, pass_fds=()):
        seen.update(argv=argv, pass_fds=pass_fds)
        return 0
    monkeypatch.setattr(launch.base, "supervise", supervise)
    assert launch.front(config, take=lambda name: [listener.detach()]) == 0
    (fd,) = seen["pass_fds"]
    assert seen["argv"][seen["argv"].index("--listen-fd") + 1] == str(fd)
    os.close(fd)
    seen.clear()
    holding = []
    monkeypatch.setattr(launch.base, "holding", lambda names, what, start, **kw: holding.append((names, what, kw)) or 0)
    assert launch.main(["front", "--config", str(tmp_path / "missing.json")]) == 0
    assert holding == [(("listen",), "front", {"watch_paths": (str(tmp_path / "missing.json"),)})] and not seen


def test_the_settings_file_is_refused_when_it_is_not_this_launchers_or_does_not_add_up(tmp_path):
    path = tmp_path / "s.json"
    good = settings(tmp_path)
    good.pop("config_file")
    for change, words in ((dict(service="model"), "not this launcher's"), (dict(format=2), "not this launcher's"),
                          (dict(kv_bytes=0), "kv_bytes"), (dict(max_seqs=True), "max_seqs"),
                          (dict(batched_tokens="4096"), "batched_tokens"), (dict(scheduling="lifo"), "scheduling"),
                          (dict(tool_parser="hermes; rm"), "tool_parser"),
                          (dict(config_files=[]), "config and tokenizer"), (dict(file="other.gguf"), "checked line")):
        path.write_text(json.dumps({**good, **change}))
        with pytest.raises(SystemExit, match=words):
            launch.read_config(path)
    path.write_text(json.dumps({k: v for k, v in good.items() if k != "kv_bytes"}))
    with pytest.raises(SystemExit, match="'kv_bytes'"):
        launch.read_config(path)
    path.write_text(json.dumps(good))
    assert launch.read_config(path)["config_file"] == str(path)


def test_a_socket_folder_with_no_room_for_vllms_sockets_is_refused(tmp_path):
    deep = tmp_path / ("d" * (100 - len(str(tmp_path))))
    with pytest.raises(SystemExit, match="leaves no room"):
        launch.socket_path(settings(tmp_path, sockets=str(deep)))


@pytest.mark.parametrize("wrong", ["gguf", "config"])
def test_a_file_that_is_not_the_checked_one_keeps_vllm_from_starting_and_launchd_from_retrying(tmp_path, wrong):
    _files(tmp_path, gguf=b"abd" if wrong == "gguf" else b"abc", config=b"[]" if wrong == "config" else b"{}")
    config = settings(tmp_path)
    assert launch.serve(config, watch=lambda *a, **k: pytest.fail("started")) == 0
    assert "does not match" in Path(launch.refused_file(config)).read_text()
    assert not (tmp_path / "v").exists()


@pytest.mark.parametrize("make", ["link", "file"])
def test_a_cache_or_socket_folder_swapped_for_a_link_or_a_file_is_refused(tmp_path, make):
    (tmp_path / "home").mkdir()
    for name in ("cache", "v"):
        target = tmp_path / name
        if make == "link":
            target.symlink_to(tmp_path / "home")
        else:
            target.write_text("x")
        with pytest.raises(SystemExit, match="not a plain folder of this account"):
            launch.own_folder(target)


def test_the_socket_folder_is_emptied_and_a_folder_in_it_stops_the_start(tmp_path):
    folder = tmp_path / "v"
    folder.mkdir()
    (folder / "old.sock").write_text("")
    (folder / "link").symlink_to(tmp_path)
    launch.empty_sockets(settings(tmp_path))
    assert list(folder.iterdir()) == [] and tmp_path.is_dir()
    (folder / "inner").mkdir()
    with pytest.raises(SystemExit, match="is a folder"):
        launch.empty_sockets(settings(tmp_path))


def test_the_cache_folder_is_emptied_whole_without_following_a_link(tmp_path):
    assert shutil.rmtree.avoids_symlink_attacks                 # the fd-based removal (macOS has it too)
    keep = tmp_path / "keep"
    keep.mkdir()
    (keep / "precious").write_text("x")
    cache = tmp_path / "cache"
    (cache / "tmp" / "deep").mkdir(parents=True)
    (cache / "tmp" / "deep" / "link").symlink_to(keep)
    (cache / "numba").mkdir()
    (cache / "numba" / "persisted.nbi").write_text("x")
    (cache / "vllm_dist_x").write_text("")
    (cache / "outside").symlink_to(keep)
    assert launch.fresh_cache(settings(tmp_path)) == str(cache / "tmp")
    assert sorted(p.name for p in cache.iterdir()) == [".nsf-not-the-server", "tmp"]
    assert list((cache / "tmp").iterdir()) == [] and (cache / ".nsf-not-the-server").read_bytes() == b""
    assert stat.S_IMODE((cache / ".nsf-not-the-server").stat().st_mode) == 0o600
    assert stat.S_IMODE(cache.stat().st_mode) == stat.S_IMODE((cache / "tmp").stat().st_mode) == 0o700
    assert (keep / "precious").exists()
    shutil.rmtree(cache)
    cache.symlink_to(keep)                                      # the cache folder itself a link: unlinked, not followed
    launch.fresh_cache(settings(tmp_path))
    assert cache.is_dir() and not cache.is_symlink() and (keep / "precious").exists()


class FakeSandbox:
    """sandbox_check() as the kernel answers it: `sandboxed` pids are under a sandbox; `reads[pid]` the paths its
    sandbox lets it read (any other path: refused)."""
    def __init__(self, sandboxed, reads, *, no_report=0x40000000):
        self.sandboxed, self.reads, self.no_report, self.asked = sandboxed, reads, no_report, []

    def __call__(self):
        return self.call, self.no_report

    def call(self, pid, operation, kind, *args):
        self.asked.append((pid, operation, kind, *[a.value for a in args]))
        if operation is None:
            assert kind == launch.SANDBOX_FILTER_NONE and not args
            return 1 if pid in self.sandboxed else 0
        assert operation == b"file-read-data" and kind == launch.SANDBOX_FILTER_PATH | self.no_report
        return 0 if os.fsdecode(args[0].value) in self.reads.get(pid, ()) else 1


def test_the_servers_processes_are_known_by_their_sandbox_not_by_their_name_group_or_program(tmp_path):
    config = settings(tmp_path)
    home = str(tmp_path / "home")
    paths = launch.identity_paths(config, home=home)
    assert paths == {"read": [os.path.realpath(config[k]) for k in ("cache", "venv", "model", "config_dir",
                                                                      "sockets")],
                     "refused": [os.path.realpath(home), os.path.join(os.path.realpath(config["cache"]),
                                                                      ".nsf-not-the-server")]}
    server = set(paths["read"])
    # 101, 102: vLLM's (one renamed, out of its group, its program any CPython: the sandbox is the same); 103: the
    # front's sandbox (none of those folders); 104: a sandbox that reads everything (the home folder too); 105: an
    # application given the cache folder in an Open dialog, and the others besides (it may read the marker); 106:
    # a sandbox that reads the cache folder only; 107: not sandboxed
    sandbox = FakeSandbox(sandboxed={101, 102, 103, 104, 105, 106, os.getpid()},
                          reads={101: server, 102: server, 103: set(), 104: server | set(paths["refused"]),
                                 105: server | {paths["refused"][1]}, 106: {paths["read"][0]},
                                 107: server | set(paths["refused"]), os.getpid(): server})
    identify = functools.partial(launch.server_process, check=sandbox, home=home)
    listing = [101, 102, 103, 104, 105, 106, 107, os.getpid()]
    assert launch.strays(config, processes=lambda: listing, identify=identify) == [101, 102]
    assert not [a for a in sandbox.asked if a[0] == 107 and a[1]]           # an unsandboxed one is not asked further
    victim = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        sandbox.sandboxed.add(victim.pid)
        sandbox.reads[victim.pid] = server
        assert launch.kill_strays(config, "before its start", processes=lambda: [victim.pid],
                                  identify=identify) == [victim.pid]
        assert victim.wait(timeout=10) == -9
    finally:
        victim.kill()
    assert launch.kill_strays(config, "after it ended", processes=lambda: [], identify=identify) == []


def test_a_process_is_checked_again_just_before_it_is_killed(tmp_path):
    config = settings(tmp_path)
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    answers = iter([True, False])                     # listed as the server's; by the kill, its number is another's
    try:
        assert launch.kill_strays(config, "before its start", processes=lambda: [other.pid],
                                  identify=lambda pid, config: next(answers)) == []
        assert other.poll() is None
    finally:
        other.kill()
        other.wait()


def test_the_sandbox_question_fails_closed_where_it_cannot_be_asked(tmp_path, monkeypatch):
    monkeypatch.setattr(launch, "_SANDBOX", [])
    monkeypatch.setattr(launch.sys, "platform", "linux")
    with pytest.raises(OSError, match="no sandbox_check"):
        launch.strays(settings(tmp_path), processes=lambda: [1])


def test_the_strays_command_reads_the_servers_folders_from_its_settings(tmp_path, monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(launch, "read_config", lambda path: {"read": path})
    monkeypatch.setattr(launch, "kill_strays", lambda config, when: seen.append(config) or [7])
    assert launch.main(["strays", "--config", str(tmp_path / "c.json")]) == 0
    assert seen == [{"read": str(tmp_path / "c.json")}] and json.loads(capsys.readouterr().out) == {"killed": [7]}
    with pytest.raises(SystemExit):
        launch.main(["strays"])


def test_vllms_group_is_killed_inside_launchds_exit_timeout_and_only_in_this_launchers_copy():
    assert launch.base.STOP_SECONDS == 10.0
    other = importlib.util.spec_from_file_location("nsf_memory_launch_other", ROOT / "deploy" / "macos" / "memory" /
                                                   "launch.py")
    module = importlib.util.module_from_spec(other)
    other.loader.exec_module(module)
    assert module.STOP_SECONDS == 20.0


@pytest.mark.parametrize("names,kept", [
    (["127.0.0.1:5000", "[::1]:6000", "127.0.0.1:7000"], True),
    (["*:5000"], False), (["0.0.0.0:5000"], False), (["[::]:5000"], False), (["192.168.1.4:5000"], False),
    (["*:*"], False), ([], True)])
def test_the_socket_guard_kills_the_server_on_any_internet_socket_off_loopback(tmp_path, names, kept):
    import threading
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
    stray = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
    done, found, seen, asked = threading.Event(), [], {}, []

    def read(pids):
        asked.append(pids)
        return names
    try:
        thread = threading.Thread(target=launch.guard, args=(child.pid, settings(tmp_path), done, found, seen),
                                  kwargs={"others": lambda: [stray.pid], "read": read, "poll": 0.05,
                                          "identify": lambda pid, config: pid in (child.pid, stray.pid)})
        thread.start()
        if kept:
            import time
            time.sleep(0.4)
            done.set()
        thread.join(10)
        assert not thread.is_alive() and asked[0] == sorted([child.pid, stray.pid]) and seen["strays"] == [stray.pid]
        assert (child.poll() is None and stray.poll() is None and found == []) if kept else \
            (child.wait(5) == -9 and stray.wait(5) == -9 and "not on 127.0.0.1 or ::1" in found[0])
    finally:
        for proc in (child, stray):
            proc.kill()
            proc.wait()


def test_the_socket_guard_kills_the_server_when_its_sockets_cannot_be_read_five_times_in_a_row(tmp_path):
    import threading
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
    calls = []

    def read(pids):
        calls.append(1)
        raise OSError("lsof gave exit status 2")
    try:
        found = []
        launch.guard(child.pid, settings(tmp_path), threading.Event(), found, {}, others=lambda: [], read=read,
                     poll=0.01, identify=lambda pid, config: pid == child.pid)
        assert len(calls) == 5 and child.wait(5) == -9 and "5 times in a row" in found[0]
    finally:
        child.kill()
        child.wait()


@pytest.mark.parametrize("leader,launcher", [(False, False), (True, True)])
def test_the_socket_guard_kills_the_server_when_its_sandbox_is_no_longer_recognised(tmp_path, leader, launcher):
    """A macOS update that changed sandbox_check's answers would make strays() find nothing: each reading also asks
    that the group's first process is recognised and this launcher is not, or it counts as failed."""
    import threading
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
    reads = []
    try:
        found = []
        launch.guard(child.pid, settings(tmp_path), threading.Event(), found, {}, others=lambda: [],
                     read=lambda pids: reads.append(pids) or [], poll=0.01,
                     identify=lambda pid, config: leader if pid == child.pid else launcher)
        assert reads == [] and child.wait(5) == -9
        assert "its sandbox cannot be recognised" in found[0] and "5 times in a row" in found[0]
    finally:
        child.kill()
        child.wait()


def test_lsofs_listing_gives_the_local_address_of_each_socket():
    listing = "p10\nf5\nn127.0.0.1:41000\nf6\nn127.0.0.1:41001->127.0.0.1:52000\np11\nf3\nn*:5353\n"
    seen = {}

    def run(argv, **kw):
        seen["argv"] = argv
        return subprocess.CompletedProcess(argv, 1, listing, "")      # 1: also when one of them ended
    assert launch.ip_sockets([10, 11], run=run) == ["127.0.0.1:41000", "127.0.0.1:41001", "*:5353"]
    assert seen["argv"] == ["/usr/sbin/lsof", "-nP", "-a", "-p", "10,11", "-i", "-F", "n"]
    with pytest.raises(OSError):
        launch.ip_sockets([10], run=lambda argv, **kw: subprocess.CompletedProcess(argv, 2, "", "bad"))


def test_the_watchdog_reads_the_whole_process_group_and_counts_a_member_that_ended_as_nothing():
    readings = {10: 100, 11: 200, 12: OSError("ended")}

    def read(pid):
        value = readings[pid]
        if isinstance(value, Exception):
            raise value
        return value
    assert launch.group_footprint(10, pids=lambda g: [10, 11, 12], read=read) == 300
    with pytest.raises(OSError):
        launch.group_footprint(12, pids=lambda g: [12], read=read)
    child = subprocess.Popen([sys.executable, "-c", "import subprocess, sys, time; subprocess.Popen([sys.executable, "
                              "'-c', 'import time; time.sleep(5)']); time.sleep(5)"], start_new_session=True)
    try:
        import time
        end = time.monotonic() + 5
        while time.monotonic() < end and len(launch._group_pids(child.pid)) < 2:
            time.sleep(0.02)
        assert child.pid in launch._group_pids(child.pid) and len(launch._group_pids(child.pid)) == 2
        assert launch.group_footprint(child.pid) > launch.base.contain_module().footprint(child.pid)
    finally:
        os.killpg(child.pid, 9)
        child.wait()


def test_good_files_start_vllm_under_the_group_watchdog_with_its_cap(tmp_path, sockets):
    _files(tmp_path)
    seen = {}

    def supervise(argv, env, cap, pid_file, what, *, watch=None):
        seen.update(cap=cap, what=what, env=env, watch=watch, argv=argv)
        return 0
    kills = []
    launch.base.supervise, original = supervise, launch.base.supervise
    kill, launch.kill_strays = launch.kill_strays, lambda config, when: kills.append(when) or []
    asked, launch._sandbox_check = launch._sandbox_check, lambda: (None, 0)
    try:
        assert launch.serve(settings(tmp_path, sockets=str(sockets))) == 0
    finally:
        launch.base.supervise, launch.kill_strays, launch._sandbox_check = original, kill, asked
    assert kills == ["before its start", "after it ended"]
    assert seen["what"] == "server" and seen["cap"] == 60 * GIB and seen["watch"].__qualname__ == \
        "guarded_watch.<locals>.run"
    assert seen["env"] == launch.server_env(settings(tmp_path, sockets=str(sockets)))
    assert (tmp_path / "cache" / "tmp").is_dir() and stat.S_IMODE(sockets.stat().st_mode) == 0o700


def test_vllm_is_not_started_where_the_processes_under_its_sandbox_cannot_be_found(tmp_path, sockets, monkeypatch):
    _files(tmp_path)
    monkeypatch.setattr(launch, "_SANDBOX", [])
    monkeypatch.setattr(launch.sys, "platform", "linux")
    monkeypatch.setattr(launch.base, "supervise", lambda *a, **k: pytest.fail("started"))
    config = settings(tmp_path, sockets=str(sockets))
    assert launch.serve(config) == 0                           # launchd does not start it again every 10 s
    assert "cannot be found on this Mac" in Path(launch.refused_file(config)).read_text()


def test_model_vllm_sb_opens_multiprocessings_semaphores_by_their_prefix_and_no_other_ipc():
    text = (ROOT / "deploy" / "macos" / "sandbox" / "model-vllm.sb").read_text()
    rules = [line for line in text.splitlines() if line.startswith("(allow ipc")]
    assert rules == ['(allow ipc-posix-sem* (ipc-posix-name-prefix "/mp-"))']
    for name in ("model.sb", "memory.sb", "tts.sb", "runtime.sb", "front.sb"):
        assert "ipc-posix" not in (ROOT / "deploy" / "macos" / "sandbox" / name).read_text()


# ---- the install and the agents ---------------------------------------------------------------------------------------

class FakeSupervision:
    def __init__(self, home):
        from neuroscifi.machine.darwin.launchd import Launchd
        self.real = Launchd(home=home)
        self.calls = []

    def __getattr__(self, name):
        return getattr(self.real, name)

    def install(self, part, argv, environment=None, sockets=None, exit_timeout=None):
        self.calls.append(("install", part, list(argv), sockets))
        return self.real.install(part, argv, environment=environment, sockets=sockets, exit_timeout=exit_timeout)

    def stop(self, name, run):
        self.calls.append(("stop", name))
        return {"ok": True, "detail": "stopped"}


def mlx_lm_archive(tmp_path, *, top=None):
    import tarfile
    pin = json.loads((METAL / "source.json").read_text())["mlx_lm"]

    def fetch(url, target, sha, size):
        assert (url, sha, size) == (pin["url"], pin["sha256"], pin["size"])
        folder = tmp_path / "t" / (top or pin["top"])
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "pyproject.toml").write_text("[project]\nname = 'mlx-lm'\n")
        with tarfile.open(target, "w:gz") as tar:
            tar.add(folder, arcname=top or pin["top"])
        return None
    return fetch


def metal_runner(tmp_path, **over):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return model_metal.VllmMetal(provider(), repo=ROOT, supervision=FakeSupervision(home), health=lambda port: True,
                                 fetch=over.get("fetch", mlx_lm_archive(tmp_path))), home


def fake_run(calls, *, fail=None):
    def run(argv, timeout):
        calls.append(list(argv))
        if fail and fail in argv:
            return subprocess.CompletedProcess(argv, 1, "", "boom\n")
        if "venv" in argv[1:2]:
            Path(argv[-1], "bin").mkdir(parents=True, exist_ok=True)
            Path(argv[-1], "bin", "python").write_text("")
        elif "build" in argv:
            out = Path(argv[argv.index("--out-dir") + 1])
            out.mkdir(parents=True, exist_ok=True)
            (out / "mlx_lm-0.32.3.dev0+g4cfc6478-py3-none-any.whl").write_bytes(b"wheel")
        return subprocess.CompletedProcess(argv, 0, "", "")
    return run


def test_the_environment_is_the_locks_wheels_by_hash_and_mlx_lm_built_offline_from_its_archive(tmp_path):
    srv, home = metal_runner(tmp_path)
    calls = []
    assert srv.install_runtime(home, run=fake_run(calls), which=lambda n: "/opt/uv") is None
    venv = home / ".local" / "share" / "neuroscifi" / "venvs" / "model-metal"
    assert calls[0][:3] == ["/opt/uv", "venv", "--quiet"] and "3.12.16" in calls[0] and calls[0][-1] == str(venv)
    sync = calls[1]
    assert sync[1:3] == ["pip", "sync"] and {"--require-hashes", "--compile-bytecode"} <= set(sync)
    assert sync[sync.index("--only-binary") + 1] == ":all:" and sync[-1] == str(METAL / "requirements.lock")
    tools = calls[3]
    assert tools[1:3] == ["pip", "sync"] and "--require-hashes" in tools and tools[-1] == str(METAL / "build.lock")
    build = calls[4]
    assert build[:3] == ["/usr/bin/env", "-i", "PATH=/usr/bin:/bin"] and "UV_OFFLINE=1" in build
    assert "SETUPTOOLS_SCM_PRETEND_VERSION=0.32.3.dev0+g4cfc6478" in build and "--no-build-isolation" in build
    install = calls[5]
    assert install[1:3] == ["pip", "install"] and {"--offline", "--no-deps"} <= set(install)
    assert install[install.index("--python") + 1] == str(venv / "bin" / "python")
    assert install[-1].endswith(".whl") and len(calls) == 6
    assert srv.runtime_missing(home) == 0 and not (venv / "build").exists()
    assert srv.marker(home).read_text().split()[-1] == "cpython-3.12.16"
    assert not any(c[0] in ("xcode-select", "cmake") for c in calls)            # nothing is compiled


@pytest.mark.parametrize("fail, words", [("sync", "pip sync gave exit status 1 (boom)"),
                                         ("--no-build-isolation", "mlx-lm's build (uv build)"),
                                         ("--no-deps", "mlx-lm could not be installed")])
def test_a_failing_step_names_itself_and_leaves_no_marker(tmp_path, fail, words):
    srv, home = metal_runner(tmp_path)
    got = srv.install_runtime(home, run=fake_run([], fail=fail), which=lambda n: "/opt/uv")
    assert words in got and not srv.marker(home).exists() and srv.runtime_missing(home) > 0


def test_an_archive_without_its_pinned_folder_is_refused(tmp_path):
    srv, home = metal_runner(tmp_path, fetch=mlx_lm_archive(tmp_path, top="elsewhere"))
    got = srv.install_runtime(home, run=fake_run([]), which=lambda n: "/opt/uv")
    assert "pyproject.toml" in got and not srv.marker(home).exists()


def _where(tmp_path):
    return {"model": tmp_path / "m", "file": f"{Q8}.gguf", "files": settings(tmp_path)["files"],
            "config_dir": tmp_path / "c", "config_files": CFG_FILES, "key_file": tmp_path / "cfg" / "api_key",
            "port": 8811, "served_name": "qwen3-30b-a3b-instruct-2507-q8_0", "kv_bytes": 13958643712,
            "max_len": 32768, "max_seqs": 8, "batched_tokens": None, "scheduling": "fcfs", "tool_parser": "hermes"}


def test_configure_writes_settings_the_launcher_reads_and_the_local_models_two_agents(tmp_path):
    srv, home = metal_runner(tmp_path)
    assert srv.configure(home, _where(tmp_path)) == {"metal": True}
    path = srv.place("config", home)
    assert path == home / ".config" / "neuroscifi" / "inference" / "model-metal.json"
    config = launch.read_config(path)
    assert config["cap_bytes"] == 60 * GIB and config["sockets"].endswith("Library/Caches/neuroscifi/vl")
    assert [c[1] for c in srv.supervision.calls if c[0] == "install"] == ["model", "model-front"]
    assert srv.supervision.calls[0][2][-4:] == [str(FOLDER / "vllm_metal_launch.py"), "server", "--config", str(path)]
    assert srv.launcher_of(home) == "vllm_metal_launch.py"
    assert stat.S_IMODE(os.stat(config["sockets"]).st_mode) == 0o700


def test_switching_providers_stops_the_other_ones_agents_first_and_each_knows_its_own(tmp_path):
    srv, home = metal_runner(tmp_path)
    llama = model.LlamaServer(common.read(DATA)["model"][0], repo=ROOT, supervision=srv.supervision,
                              health=lambda port: True)
    llama.configure(home, {**_where(tmp_path), "ctx": 131072, "slots": 4})
    assert llama.launcher_of(home) == "llama_cpp_launch.py" and not srv.installed(home)
    srv.supervision.calls.clear()
    srv.configure(home, _where(tmp_path), run=lambda argv, timeout: subprocess.CompletedProcess(argv, 0, "", ""))
    stops = [c for c in srv.supervision.calls if c[0] == "stop"]
    assert sorted(stops) == [("stop", "neuroscifi.model"), ("stop", "neuroscifi.model-front")]
    assert srv.supervision.calls.index(stops[-1]) < next(i for i, c in enumerate(srv.supervision.calls)
                                                         if c[0] == "install")       # stopped before written over
    assert srv.launcher_of(home) == "vllm_metal_launch.py" and not llama.installed(home)
    srv.supervision.calls.clear()
    srv.configure(home, _where(tmp_path), run=lambda argv, timeout: pytest.fail("its own agents are not stopped"))
    assert not [c for c in srv.supervision.calls if c[0] == "stop"]
    plist = plistlib.loads(srv.supervision.plist_path("neuroscifi.model").read_bytes())
    front = plistlib.loads(srv.supervision.plist_path("neuroscifi.model-front").read_bytes())
    assert plist["ExitTimeOut"] == 30 and "ExitTimeOut" not in front and "Sockets" not in plist
    assert front["Sockets"]["listen"]["SockNodeName"] == "127.0.0.1"          # MS-26: launchd binds the front's port
    assert front["Sockets"]["listen"]["SockServiceName"] == str(_where(tmp_path)["port"])
    # back to llama.cpp: vLLM's agents stopped, then whatever still runs vLLM's interpreter killed by its launcher
    (home / ".local" / "share" / "neuroscifi" / "venvs" / "model-metal" / "bin").mkdir(parents=True, exist_ok=True)
    srv.python(home).write_text("")
    ran = []
    srv.supervision.calls.clear()
    llama.configure(home, {**_where(tmp_path), "ctx": 131072, "slots": 4},
                    run=lambda argv, timeout: ran.append(argv) or subprocess.CompletedProcess(argv, 0,
                                                                                            '{"killed": [7]}', ""))
    assert sorted(c for c in srv.supervision.calls if c[0] == "stop") == [("stop", "neuroscifi.model"),
                                                                          ("stop", "neuroscifi.model-front")]
    assert ran == [[sys.executable, "-I", "-S", str(FOLDER / "vllm_metal_launch.py"), "strays",
                    "--config", str(srv.place("config", home))]]


def test_stopping_vllm_metal_kills_what_still_runs_under_its_sandbox(tmp_path):
    srv, home = metal_runner(tmp_path)
    srv.configure(home, _where(tmp_path))
    ran = []
    assert srv.stop(run=lambda argv, timeout: ran.append(argv), home=home)["strays"] == []      # no answer: none
    done = srv.stop(run=lambda argv, timeout: ran.append(argv) or subprocess.CompletedProcess(
        argv, 0, '{"killed": [41, 42]}\n', ""), home=home)
    assert done == {"ok": True, "detail": "stopped", "strays": [41, 42]}
    assert ran[-1] == [sys.executable, "-I", "-S", str(FOLDER / "vllm_metal_launch.py"), "strays", "--config",
                       str(srv.place("config", home))]
    srv.place("config", home).unlink()                      # no settings: nothing can be told the server's
    ran.clear()
    assert srv.stop(run=lambda argv, timeout: ran.append(argv), home=home)["strays"] == [] and not [
        a for a in ran if "strays" in a]


def test_uninstall_kills_what_still_runs_under_vllm_metals_sandbox_once_the_models_agent_is_stopped(tmp_path,
                                                                                                    monkeypatch):
    from neuroscifi import uninstall_cli
    from neuroscifi.machine.darwin import model_metal
    ran, killed = [], []
    host = type("Host", (), {"which": staticmethod(lambda name: "/bin/launchctl"),
                             "run": staticmethod(lambda argv, timeout: ran.append(argv))})()
    monkeypatch.setattr(uninstall_cli, "refused", lambda target, w: None)
    monkeypatch.setattr(model_metal, "kill_strays", lambda home, native, run: killed.append(
        (type(native).__name__, native.place("cache", home))) or [])
    for label in ("neuroscifi.model-front", "neuroscifi.model"):
        plist = tmp_path / f"{label}.plist"
        plist.write_text("")
        item = uninstall_cli.Item(f"install:{label}", "launchd", "an agent", str(plist), uninstall_cli.APP)
        assert uninstall_cli._act(item, host, None, {}, None) is None and not plist.exists()
    assert [a[:2] for a in ran] == [["launchctl", "bootout"]] * 2
    assert killed == [("VllmMetal", Path.home() / "Library" / "Caches" / "neuroscifi" / "model-metal")]


def test_its_environment_is_never_changed_under_a_server_that_may_run(tmp_path):
    srv, home = metal_runner(tmp_path)
    srv.configure(home, _where(tmp_path))
    srv.place("venv", home).mkdir(parents=True, exist_ok=True)
    order = []
    srv.supervision.stop = lambda name, run: order.append(("stop", name)) or {"ok": True, "detail": "stopped"}
    srv._uv = lambda home, which: "/x/uv"

    def run(argv, timeout):
        order.append(tuple(argv[:3]))
        return subprocess.CompletedProcess(argv, 1, "", "no")
    assert srv.install_runtime(home, run=run, which=lambda n: None)
    assert order[:2] == [("stop", "neuroscifi.model-front"), ("stop", "neuroscifi.model")]
    assert order[2] == (sys.executable, "-I", "-S")                                      # strays killed next
    assert order[3][:2] == ("/x/uv", "venv")                                             # then the environment
    order.clear()
    (home / "Library" / "LaunchAgents" / "neuroscifi.model.plist").unlink()             # not vllm-metal's agents
    srv.install_runtime(home, run=run, which=lambda n: None)
    assert order[0][:2] == ("/x/uv", "venv")


# ---- the person's choice at setup (D23) -------------------------------------------------------------------------------

def test_the_first_built_provider_serves_unless_the_person_chose_another(tmp_path):
    data = FromData(DATA, memory=lambda: 128 * GIB, choice=dict)
    assert [p.id for p in data.for_service("model")] == ["llama-cpp", "vllm-metal"]
    chosen = FromData(DATA, memory=lambda: 128 * GIB, choice=lambda: {"model": "vllm-metal"})
    assert [p.id for p in chosen.for_service("model")] == ["vllm-metal", "llama-cpp"]
    unknown = FromData(DATA, memory=lambda: 128 * GIB, choice=lambda: {"model": "ollama"})
    assert [p.id for p in unknown.for_service("model")] == ["llama-cpp", "vllm-metal"]
    assert type(chosen.runner(chosen.for_service("model")[0], home=tmp_path)).__name__ == "VllmMetal"


def test_the_choice_is_written_0600_by_setup_and_read_only_as_written(tmp_path):
    path = darwin_providers.write_choice("model", "vllm-metal", home=tmp_path)
    assert path == tmp_path / ".config" / "neuroscifi" / "mac-providers.json"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert darwin_providers.read_choice(tmp_path) == {"model": "vllm-metal"}
    darwin_providers.write_choice("voice", "whisper-cpp-asr", home=tmp_path)
    assert darwin_providers.read_choice(tmp_path) == {"model": "vllm-metal", "voice": "whisper-cpp-asr"}
    os.chmod(path, 0o666)
    assert darwin_providers.read_choice(tmp_path) == {}                  # others may write it: no choice
    os.chmod(path, 0o600)
    path.write_text('{"model": 1, "printer": "x"}')
    assert darwin_providers.read_choice(tmp_path) == {}
    path.write_text("[1]")
    assert darwin_providers.read_choice(tmp_path) == {}
    real = tmp_path / "elsewhere.json"
    real.write_text('{"model": "vllm-metal"}')
    path.unlink()
    path.symlink_to(real)
    assert darwin_providers.read_choice(tmp_path) == {}                  # a link is not followed
    with pytest.raises(ValueError):
        darwin_providers.write_choice("printer", "x", home=tmp_path)


def test_choose_takes_a_built_provider_for_this_run_and_refuses_another():
    data = FromData(DATA, memory=lambda: 128 * GIB, choice=dict)
    assert "no built provider 'ollama'" in data.choose("model", "ollama")
    assert data.choose("model", "vllm-metal") is None
    assert [p.id for p in data.for_service("model")] == ["vllm-metal", "llama-cpp"]


@pytest.fixture
def mac_host(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    darwin_providers.write_choice("model", "vllm-metal", home=home)
    real = select.build("darwin")
    fake = machine.Machine(kernel="darwin", adapters="darwin", facts=real.facts, isolation=real.isolation,
                           supervision=real.supervision, providers=FromData(DATA, memory=lambda: 128 * GIB),
                           seams=real.seams)
    calls = []

    def run(argv, timeout):
        calls.append(list(argv))
        return subprocess.CompletedProcess(argv, 113 if argv[:2] == ["launchctl", "print"] else 0, "", "")
    host = services.Host(home=home, models=tmp_path / "models", runner=run, disk=lambda path: 500 * 10 ** 9,
                         which=lambda n: None)
    host.calls = calls
    with machine.use(fake):
        yield host


def test_with_vllm_metal_chosen_the_model_says_its_program_its_files_and_needs_no_compiler(mac_host):
    now = stack.status("model", mac_host)
    assert now["state"] == "not_installed" and now["provider"] == "vllm-metal"
    assert now["missing"]["weights"] == [Q8, CONFIG]
    assert now["missing"]["images"] == [model_metal.VllmMetal.RUNTIME_LABEL]
    config = sum(f["size"] for f in weights.catalog()[CONFIG]["files"])
    assert now["missing"]["download_bytes"] == 61_084_184_080 + model.CONVERT_DOWNLOAD + config
    assert "the model's config and tokenizer" in now["detail"] and "from pinned wheels" in now["detail"]
    assert now["memory_bytes"] == 60 * GIB
    check = stack.preflight("model", mac_host)
    assert check["ok"] and not any(c[0] == "xcode-select" for c in mac_host.calls)
    assert not any("compiler" in c.get("detail", "") for c in check["checks"])


def _override(host, text):
    path = host._home() / ".config" / "neuroscifi" / "inference" / "vllm.env"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_a_wrong_vllm_setting_refuses_vllm_metal_and_not_llama_cpp(mac_host):
    _override(mac_host, "NSF_VLLM_SCHEDULING=lifo\n")
    now = stack.status("model", mac_host)
    assert now["state"] == "cannot_run" and "NSF_VLLM_SCHEDULING" in now["detail"]
    darwin_providers.write_choice("model", "llama-cpp", home=mac_host._home())
    assert stack.status("model", mac_host)["state"] == "not_installed"


def test_where_carries_the_config_folder_and_the_sparks_vllm_settings(mac_host):
    from neuroscifi.stack import native_model
    found = native_model.where(mac_host)
    assert found["config_dir"] == services.weights_dir(CONFIG, mac_host)
    assert found["config_files"] == weights.catalog()[CONFIG]["files"]
    assert (found["kv_bytes"], found["max_seqs"], found["batched_tokens"], found["scheduling"],
            found["tool_parser"]) == (13958643712, 8, 4096, "priority", "hermes")       # deploy/vllm/vllm.env's
    _override(mac_host, "NSF_VLLM_BATCHED_TOKENS=\nNSF_VLLM_SCHEDULING=fcfs\n")        # the owner's roll back
    found = native_model.where(mac_host)
    assert (found["batched_tokens"], found["scheduling"]) == (None, "fcfs")


# ---- setup ------------------------------------------------------------------------------------------------------------

def test_setup_offers_the_choice_and_refuses_it_where_there_is_none(monkeypatch, tmp_path):
    from neuroscifi import setup_cli
    assert list(setup_cli.MODEL_PROVIDERS) == ["llama-cpp", "vllm-metal"]

    class A:
        model_provider = "vllm-metal"
    with machine.use(select.build("linux")):
        with pytest.raises(setup_cli.SetupError, match="container"):
            setup_cli._choose_model_provider(A)
    fake = FromData(DATA, memory=lambda: 128 * GIB, choice=dict)
    real = select.build("darwin")
    mac = machine.Machine(kernel="darwin", adapters="darwin", facts=real.facts, isolation=real.isolation,
                          supervision=real.supervision, providers=fake, seams=real.seams)
    with machine.use(mac):
        setup_cli._choose_model_provider(A)
        assert [p.id for p in fake.for_service("model")] == ["vllm-metal", "llama-cpp"]
        report = {"steps": []}

        class Dry(A):
            dry_run = True
        setup_cli._keep_model_provider(Dry, report)
        assert report["steps"][-1]["status"] == "would do"
        monkeypatch.setenv("HOME", str(tmp_path))
        assert not (tmp_path / ".config").exists()

        class Real(A):
            dry_run = False
        setup_cli._keep_model_provider(Real, report)
        assert report["steps"][-1]["status"] == "done" and "--model-provider llama-cpp" in report["steps"][-1]["detail"]
        assert darwin_providers.read_choice(tmp_path) == {"model": "vllm-metal"}


def test_the_setup_flag_takes_only_the_two_providers():
    from neuroscifi import cli
    with pytest.raises(SystemExit):
        cli.main(["setup", "--model-provider", "ollama", "--dry-run"])


# ---- removal and the runner ---------------------------------------------------------------------------------------------

def test_the_removal_takes_vllm_metals_environment_cache_and_sockets_once_each():
    from neuroscifi import uninstall_cli
    entries = uninstall_cli.install_entries()
    paths = [e["path"] for e in entries]
    assert len(paths) == len(set(paths))
    for path in ("{home}/.local/share/neuroscifi/venvs/model-metal", "{home}/Library/Caches/neuroscifi/model-metal",
                 "{home}/Library/Caches/neuroscifi/vl", "{home}/.local/share/neuroscifi/venvs/model-convert"):
        assert path in paths and next(e for e in entries if e["path"] == path)["level"] == uninstall_cli.APP
    script = (ROOT / "scripts" / "install" / "install.sh").read_text()
    for path in ("venvs/model-metal", "Library/Caches/neuroscifi/model-metal", "Library/Caches/neuroscifi/vl\""):
        assert path in script


def test_the_metal_workflow_runs_actions_by_commit_and_never_says_passed_for_what_cannot_start(tmp_path):
    text = (ROOT / ".github" / "workflows" / "macos-model-metal.yml").read_text()
    uses = re.findall(r"uses: (\S+)", text)
    assert uses and all(re.search(r"@[0-9a-f]{40}$", u) for u in uses)
    assert 'version: "0.13.14"' in text and "persist-credentials: false" in text and "contents: read" in text
    assert "${{ github" not in text.split("concurrency:")[1].split("jobs:")[1]          # nothing spliced into a shell
    for step in ("runtime", "converter", "tiny", "metal", "serve --provider vllm-metal",
                 "probe --provider vllm-metal", "stop --provider vllm-metal"):
        assert f"macos_model_tiny.py {step}" in text
    driver = (ROOT / "scripts" / "macos_model_tiny.py").read_text()
    assert '"cannot check"' in driver and '"refused under the profile"' in driver
    for step in ("gloo", "small --work", "serve --provider vllm-metal --model small", "probe --provider vllm-metal "
                 "--model small", "build --metal 0", "serve --provider llama-cpp --model small",
                 "probe --provider llama-cpp --model small"):
        assert f"macos_model_tiny.py {step}" in text
    verdict = text.split("name: the verdict")[1].split("- uses:")[0]
    assert '[ "$tiny" = success ] && [ "$SMALL_METAL" = success ] && [ "$CONTROLS" = success ]' in verdict
    # the tiny model's failure is forgiven only for L4/L5 and only once the small real model passed them
    script = verdict.split("-c '")[1].split("'")[0]
    for rows, forgiven in ((["L4", "L5"], True), (["L4"], True), (["L4", "L1"], False), ([], False)):
        (tmp_path / "probe.json").write_text(json.dumps({"not_passed": rows}))
        assert subprocess.run([sys.executable, "-I", "-c", script, str(tmp_path / "probe.json")]).returncode == \
            (0 if forgiven else 1)
    assert '[ "$TINY" != success ] && [ "$SMALL_METAL" = success ] &&' in verdict
    assert "macos_model_tiny.py controls --work" in text


def _driver():
    spec = importlib.util.spec_from_file_location("nsf_model_tiny_metal", ROOT / "scripts" / "macos_model_tiny.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_virtual_gpus_class_is_opened_only_on_a_virtual_mac(tmp_path):
    config = settings(tmp_path)
    assert launch.server_values(config, virtual=lambda: True)["VIRTUAL"] == "1"
    assert launch.server_values(config, virtual=lambda: False)["VIRTUAL"] == "0"
    assert launch.virtual_mac() is (sys.platform == "darwin" and launch.virtual_mac())


def test_the_small_real_model_is_pinned_by_revision_and_every_files_size_and_sha256():
    pin = json.loads((ROOT / "scripts" / "weights" / "small_qwen3.json").read_text())
    assert pin["repo"] == "Qwen/Qwen3-1.7B" and re.fullmatch(r"[0-9a-f]{40}", pin["revision"])
    assert pin["licence"] == "Apache-2.0" and pin["gguf"].endswith("-q8_0.gguf")
    names = [line["path"] for line in pin["files"]]
    assert {"config.json", "tokenizer.json", "tokenizer_config.json", "model.safetensors.index.json",
            "model-00001-of-00002.safetensors", "model-00002-of-00002.safetensors"} <= set(names)
    assert all(re.fullmatch(r"[0-9a-f]{64}", line["sha256"]) and line["size"] > 0 for line in pin["files"])
    # the publisher's own sha256 of the weights (Hugging Face's LFS pointers) is what was fetched and hashed
    by = {line["path"]: line["sha256"] for line in pin["files"]}
    assert by["model-00001-of-00002.safetensors"].startswith("169ad53ec313c3a3")
    assert by["model-00002-of-00002.safetensors"].startswith("912becff8d60672a")


def test_the_small_models_settings_hold_one_request_of_2048_tokens(tmp_path):
    driver = _driver()
    (tmp_path / "small-record.json").write_text(json.dumps({"size": 5, "sha256": "ab" * 32}))
    (tmp_path / "Qwen3-1.7B").mkdir()
    (tmp_path / "Qwen3-1.7B" / "config.json").write_text("{}")
    (tmp_path / "Qwen3-1.7B" / "model-00001-of-00002.safetensors").write_text("x")
    where = driver._where_metal(tmp_path, "small")
    assert where["files"] == [{"path": "qwen3-1.7b-q8_0.gguf", "size": 5, "sha256": "ab" * 32}]
    assert [line["path"] for line in where["config_files"]] == ["config.json"]       # never the safetensors
    assert where["max_len"] * where["max_seqs"] * 112 * 1024 <= where["kv_bytes"]   # Qwen3-1.7B: 112 KiB a token
    assert driver._where(tmp_path, "small")["files"] == where["files"]


def test_the_small_probe_asks_every_chat_request_for_no_thinking_and_records_cannot_start(tmp_path, monkeypatch):
    from neuroscifi.stack import contract
    from neuroscifi.stack.contract import client
    driver = _driver()
    (tmp_path / "small-record.json").write_text(json.dumps({"size": 5, "sha256": "ab" * 32}))
    a = type("A", (), {"evidence": tmp_path, "work": tmp_path, "port": 8811, "key": None, "model": "small",
                       "provider": "vllm-metal"})()
    monkeypatch.setattr(driver, "_serving", lambda served, a, timeout: served == "nothing")
    assert driver.probe(a) == 3
    assert json.loads((tmp_path / "probe-small-vllm-metal.json").read_text())["verdict"] == \
        "cannot start on the runner"
    from neuroscifi.stack import weights
    monkeypatch.setattr(weights, "catalog", weights.catalog)        # the probe replaces it in its own process
    sent = []
    monkeypatch.setattr(client.Context, "post", lambda self, path, payload, **kw: sent.append((path, payload)))
    monkeypatch.setattr(client.Context, "stream", lambda self, path, payload, **kw: sent.append(("stream", payload)))
    monkeypatch.setattr(driver, "_serving", lambda served, a, timeout: served == "qwen3-1.7b-q8_0-test")
    monkeypatch.setattr(driver, "_answers", lambda a, small=False: {"small": small})

    def probe(names, **kw):
        assert kw["only"] == ["L4", "L5"] and "random_weights" not in kw
        client.Context.post(None, "/v1/chat/completions", {"model": "m"})
        client.Context.post(None, "/v1/other", {"model": "m"})
        client.Context.stream(None, "/v1/chat/completions", {"model": "s"})
        return {"exit": 0, "services": [{"results": [{"row": "L4", "status": "pass", "detail": ""},
                                                     {"row": "L5", "status": "fail", "detail": "no"}]}]}
    monkeypatch.setattr(contract, "probe", probe)
    assert driver.probe(a) == 1
    assert sent == [("/v1/chat/completions", {"model": "m", "chat_template_kwargs": {"enable_thinking": False}}),
                    ("/v1/other", {"model": "m"}),
                    ("stream", {"model": "s", "chat_template_kwargs": {"enable_thinking": False}})]
    out = json.loads((tmp_path / "probe-small-vllm-metal.json").read_text())
    assert out["not_passed"] == ["L5"] and out["answers"] == {"small": True}
