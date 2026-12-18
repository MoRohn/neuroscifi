"""Memory by meaning on a Mac (package MS-20), on Linux with fakes: the launcher's settings, checks and argv
(deploy/macos/memory/launch.py), the ladder and the agents (machine/darwin/memory.py), the listener table and the
positive attribution (machine/darwin/listeners.py, resources/monitor.py), the provider's data, and the services
path without containers (stack/native.py) on a fake darwin machine.

What only a Mac shows: sandbox-exec running these argv (the macos-memory workflow runs them on GitHub's runner),
whether Apple's GPU works under memory.sb (that runner has none), launchctl loading the agents, lsof's real output,
and the memory figures of each step of the ladder."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace

import pytest

from neuroscifi import machine, stack
from neuroscifi.machine import providers as common, select
from neuroscifi.machine.darwin import memory as mac
from neuroscifi.machine.darwin.listeners import Listeners
from neuroscifi.machine.darwin.providers import FromData
from neuroscifi.resources import monitor
from neuroscifi.stack import native, services, weights
from neuroscifi.stack.contract import client

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "deploy" / "macos" / "providers.json"
GIB = 1 << 30


def _launch():
    spec = importlib.util.spec_from_file_location("nsf_launch", ROOT / "deploy" / "macos" / "memory" / "launch.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


launch = _launch()


def memory_provider():
    return common.read(DATA)["memory"][0]


# ---- the provider's data ----------------------------------------------------------------------------------------

def test_the_memory_provider_is_built_and_says_its_limits_without_claiming_the_sparks_figures():
    p = memory_provider()
    assert p.id == "memory-server-mps" and p.built and p.package == "MS-20" and not p.containers
    assert "where it runs on Apple's GPU, its scores are not yet measured against the Spark's" in p.limitations
    assert not [x for x in p.limitations + (p.runtime,) if "equal" in x or "same as the Spark" in x]
    assert {i["role"] for i in p.installs} == {"agent", "log", "venv", "cache", "sockets", "config", "pid", "key",
                                               "weights"}
    agents = sorted(i["path"] for i in p.installs if i["role"] == "agent")
    assert agents == ["~/Library/LaunchAgents/neuroscifi.memory-ports.plist",
                      "~/Library/LaunchAgents/neuroscifi.memory.plist"]
    assert all(i["path"].startswith("~/") for i in p.installs)
    for pre in p.prerequisites:
        assert pre.pinned and not pre.admin
    text = json.dumps([pre.what for pre in p.prerequisites])
    for pin in ("torch==2.15.0", "transformers==5.22.1", "tokenizers==0.23.3", "safetensors==0.8.0"):
        name, version = pin.split("==")
        assert version in text
        assert pin in (ROOT / "deploy" / "macos" / "memory" / "requirements.in").read_text()


@pytest.mark.parametrize("bad", [[{"role": "venv", "what": "x", "path": "/abs"}],
                                 [{"role": "venv", "what": "x", "path": "~/../x"}],
                                 [{"role": "venv", "path": "~/x"}], "~/x"])
def test_an_install_path_is_under_the_home_folder_and_named_whole(tmp_path, bad):
    data = json.loads(DATA.read_text())
    data["services"]["memory"][0]["installs"] = bad
    path = tmp_path / "p.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="install"):
        common.read(path)


def test_the_lock_pins_every_package_by_hash_for_macos_arm64():
    lock = (ROOT / "deploy" / "macos" / "memory" / "requirements.lock").read_text()
    pins = [line.split(" ")[0] for line in lock.splitlines() if "==" in line and not line.startswith("#")]
    assert "torch==2.15.0" in pins and "transformers==5.22.1" in pins and "safetensors==0.8.0" in pins
    blocks = lock.split("\n")
    for k, line in enumerate(blocks):
        if "==" in line and not line.startswith("#") and not line.startswith(" "):
            assert blocks[k + 1].strip().startswith("--hash=sha256:"), line


# ---- the launcher -----------------------------------------------------------------------------------------------

def config(tmp_path, **changes) -> dict:
    venv = tmp_path / "venv"
    (venv / "bin").mkdir(parents=True, exist_ok=True)
    python = venv / "bin" / "python"
    if not python.exists():
        python.symlink_to(sys.executable)
    (venv / "pyvenv.cfg").write_text(f"home = {Path(sys.executable).parent}\n")
    for name in ("embed", "rerank", "cache"):
        (tmp_path / name).mkdir(exist_ok=True)
    (tmp_path / "key").write_text("nsfm-x\n")
    out = {"format": 1, "venv": str(venv), "python": str(python), "embed_model": str(tmp_path / "embed"),
           "rerank_model": str(tmp_path / "rerank"), "key_file": str(tmp_path / "key"),
           "cache": str(tmp_path / "cache"), "sockets": str(tmp_path / "s"), "server_args": ["--device", "cpu"],
           "embed_port": 18441, "rerank_port": 18442, "embed_name": "qwen3-embedding-0.6b",
           "rerank_name": "qwen3-reranker-0.6b", "cap_bytes": 10 * GIB, "forward_cap_bytes": 256 << 20,
           "pid_files": {"server": str(tmp_path / "run" / "neuroscifi.memory.pid"),
                         "forward": str(tmp_path / "run" / "neuroscifi.memory-ports.pid")},
           "files": {"embed": [], "rerank": []}, "max_len": 2048}
    out.update(changes)
    return out


def params(argv) -> dict:
    return dict(argv[k + 1].split("=", 1) for k, a in enumerate(argv) if a == "-D")


def test_the_launchers_digest_is_the_contracts():
    entry = weights.catalog()["qwen3-embedding-0.6b"]
    assert launch.catalog_digest(entry["files"]) == client.catalog_digest(entry)


def test_the_server_runs_under_memory_sb_with_its_checked_files_digests(tmp_path):
    c = config(tmp_path)
    argv = launch.server_argv(c, {"embed": "a" * 64, "rerank": "b" * 64})
    assert argv[:3] == ["/usr/bin/sandbox-exec", "-f", str(ROOT / "deploy" / "macos" / "sandbox" / "memory.sb")]
    p = params(argv)
    assert p["METAL"] == "0" and p["VENV"] == os.path.realpath(c["venv"])
    assert p["EMBED_SOCKET"] == os.path.realpath(tmp_path) + "/s/embed.sock"
    assert p["RUNTIME"] == os.path.realpath(Path(sys.executable).parent.parent)
    inner = argv[argv.index(c["python"]):]
    assert inner[:4] == [c["python"], "-I", "-B", str(ROOT / "deploy" / "memory" / "server.py")]
    assert inner[inner.index("--unix-dir") + 1] == c["sockets"] and "--device" in inner
    assert [inner[k + 1] for k, a in enumerate(inner) if a == "--loaded-digest"] == ["embed=" + "a" * 64,
                                                                                    "rerank=" + "b" * 64]
    gpu = launch.server_argv(config(tmp_path, server_args=["--device", "mps", "--mps-memory-fraction", "0.185"]))
    assert params(gpu)["METAL"] == "1"


def test_the_forwarder_runs_on_the_base_interpreter_under_forward_sb_and_never_sees_the_key(tmp_path):
    c = config(tmp_path)
    argv = launch.forward_argv(c, {"embed": 7, "rerank": 8})
    assert argv[2] == str(ROOT / "deploy" / "macos" / "sandbox" / "forward.sb")
    p = params(argv)
    assert "KEY_FILE" not in p and "VENV" not in p and p["EMBED_PORT"] == "18441"
    assert p["CODE"] == str(ROOT / "deploy" / "memory") and p["NATIVE"] == str(ROOT / "deploy" / "macos" / "memory")
    inner = argv[argv.index(os.path.realpath(c["python"])):]
    # -B: the profile refuses bytecode written into the interpreter's own folder, so none is attempted; the Spark's
    # forward.py, imported (not edited) by forward_native.py, which serves the sockets it is handed (MS-26)
    assert inner[:7] == [os.path.realpath(c["python"]), "-I", "-S", "-B",
                         str(ROOT / "deploy" / "macos" / "memory" / "forward_native.py"), "--code",
                         str(ROOT / "deploy" / "memory")]
    assert [inner[k + 1] for k, a in enumerate(inner) if a == "--listen"] == [
        f"18441={c['sockets']}/embed.sock", f"18442={c['sockets']}/rerank.sock"]
    assert [inner[k + 1] for k, a in enumerate(inner) if a == "--listen-fd"] == ["18441=7", "18442=8"]
    alone = launch.forward_argv(config(tmp_path, server_args=["--device", "mps", "--embed-only"]), {"embed": 7})
    assert [a for a in alone if a.startswith("1844")] == [f"18441={c['sockets']}/embed.sock", "18441=7"]
    assert launch.forward_ports(config(tmp_path, server_args=["--embed-only"])) == {"embed": 18441}


def test_a_socket_path_longer_than_macos_allows_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="longer than 103 bytes"):
        launch.sockets(config(tmp_path, sockets="/" + "x" * 100))


def test_the_server_is_given_nothing_of_the_launchers_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("NSF_SECRET", "x")
    env = launch.server_env(config(tmp_path))
    assert set(env) == {"PATH", "HOME", "TMPDIR", "XDG_CACHE_HOME", "HF_HOME", "HF_HUB_OFFLINE",
                        "TRANSFORMERS_OFFLINE", "DO_NOT_TRACK", "PYTHONDONTWRITEBYTECODE", "TOKENIZERS_PARALLELISM",
                        "PYTORCH_ENABLE_MPS_FALLBACK"}
    assert env["HOME"] == str(tmp_path / "cache") and env["PYTORCH_ENABLE_MPS_FALLBACK"] == "0"


def test_the_settings_file_is_refused_when_it_is_not_this_launchers(tmp_path):
    path = tmp_path / "mac.json"
    path.write_text(json.dumps({"format": 2}))
    with pytest.raises(SystemExit, match="format 1"):
        launch.read_config(path)
    path.write_text(json.dumps({"format": 1}))
    with pytest.raises(SystemExit, match="has no"):
        launch.read_config(path)


def test_files_are_checked_for_size_and_sha256_before_the_server_starts(tmp_path):
    folder = tmp_path / "m"
    folder.mkdir()
    (folder / "a.bin").write_bytes(b"abc")
    good = [{"path": "a.bin", "size": 3, "sha256": hashlib.sha256(b"abc").hexdigest()}]
    assert launch.check_files(folder, good) is None
    assert "missing" in launch.check_files(folder, [dict(good[0], path="b.bin")])
    assert "has 3 bytes" in launch.check_files(folder, [dict(good[0], size=4)])
    assert "sha256" in launch.check_files(folder, [dict(good[0], sha256="0" * 64)])


def test_a_damaged_file_keeps_the_server_from_starting_and_launchd_from_retrying(tmp_path):
    c = config(tmp_path, files={"embed": [{"path": "w.bin", "size": 1, "sha256": "0" * 64}], "rerank": []})
    ran = []
    assert launch.serve(c, watch=lambda *a, **k: ran.append(a)) == 0
    assert not ran
    assert "is missing" in Path(c["pid_files"]["server"][:-4] + ".refused").read_text()


def test_supervise_writes_the_pid_file_and_maps_the_watchdogs_verdict(tmp_path):
    c = config(tmp_path)
    pid = c["pid_files"]["server"]
    seen = []

    def watch(child, cap, poll):
        seen.append((Path(pid).read_text().strip(), cap))
        child.wait()
        return {"verdict": "finished", "returncode": child.returncode, "peak": 0}
    assert launch.supervise([sys.executable, "-c", "pass"], {}, 5, pid, "server", watch=watch) == 0
    assert seen == [(str(os.getpid()), 5)] and not Path(pid).exists()

    def killed(child, cap, poll):
        child.wait()
        return {"verdict": "resource_limit", "returncode": -9, "peak": 7 * GIB}
    assert launch.supervise([sys.executable, "-c", "pass"], {}, 5, pid, "server", watch=killed) == 1


@pytest.mark.parametrize("outside,inside,verdict", [({"ok": True}, {"ok": True}, "works"),
                                                    ({"ok": True}, {"error": "x"}, "refused under the profile"),
                                                    ({"available": False}, {"available": False}, "cannot check")])
def test_the_metal_check_runs_outside_then_under_the_profile(tmp_path, outside, inside, verdict):
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        found = outside if len(calls) == 1 else inside
        return subprocess.CompletedProcess(argv, 0, json.dumps(found) + "\n", "")
    out = launch.metal(config(tmp_path), run=run)
    assert out["verdict"] == verdict
    assert calls[0][:3] == [config(tmp_path)["python"], "-I", "-B"] and calls[1][0] == "/usr/bin/sandbox-exec"
    assert params(calls[1])["METAL"] == "1"


# ---- the ladder -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("gib,metal,step", [(128, "works", "gpu"), (64, "works", "gpu"), (36, "works", "gpu-capped"),
                                            (24, "works", "gpu-small"), (16, "works", "embed-only"),
                                            (8, "works", "lexical"), (36, "refused under the profile", "cpu"),
                                            (36, "cannot check", "cpu"), (36, None, "cpu"),
                                            (8, "cannot check", "lexical")])
def test_the_ladder_steps_down_by_memory_and_by_whether_apples_gpu_works(gib, metal, step):
    chosen, why = mac.choose(gib * GIB, metal)
    assert chosen.name == step and why


def test_unreadable_memory_and_the_owners_choice():
    assert mac.choose(machine.Unreadable("no sysctl"), "works")[0].name == "lexical"
    chosen, why = mac.choose(8 * GIB, "cannot check", "cpu")
    assert chosen.name == "cpu" and "NSF_MEMORY_MAC_STEP=cpu" in why


def test_a_36_gb_mac_caps_apples_gpu_and_says_so():
    step = mac.STEPS["gpu-capped"]
    args = mac.server_args(step, 36 * GIB)
    assert args[:2] == ["--device", "mps"] and args[-2] == "--mps-memory-fraction"
    assert abs(float(args[-1]) - 5 / (0.75 * 36)) < 1e-3
    assert mac.describe(step) == "on Apple's GPU, with its memory capped at 5 GiB"
    assert "--embed-only" in mac.server_args(mac.STEPS["embed-only"], 16 * GIB)


class FakeSupervision:
    def __init__(self, home):
        from neuroscifi.machine.darwin.launchd import Launchd
        self.real = Launchd(home=home)
        self.calls, self.states = [], {}

    def __getattr__(self, name):
        return getattr(self.real, name)

    def install(self, part, argv, environment=None, sockets=None):
        self.calls.append(("install", part, list(argv), sockets))
        return self.real.install(part, argv, environment=environment, sockets=sockets)

    def start(self, name, run):
        self.calls.append(("start", name))
        return {"ok": True, "did": "bootstrap", "detail": "loaded and started"}

    def stop(self, name, run):
        self.calls.append(("stop", name))
        return {"ok": True, "did": "bootout", "detail": "stopped"}

    def state(self, name, home=None):
        return self.states.get(name, "stopped")


def server(tmp_path, memory=36 * GIB, health=None):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return mac.MemoryServer(memory_provider(), repo=ROOT, supervision=FakeSupervision(home), memory=lambda: memory,
                            health=health or (lambda port: True)), home


def where(tmp_path):
    return {"embed_model": tmp_path / "e", "rerank_model": tmp_path / "r", "key_file": tmp_path / "cfg" / "api_key",
            "embed_port": 18441, "rerank_port": 18442, "embed_name": "qwen3-embedding-0.6b",
            "rerank_name": "qwen3-reranker-0.6b", "files": {"embed": [], "rerank": []}}


def metal_run(verdict, calls):
    def run(argv, timeout):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, json.dumps({"verdict": verdict}) + "\n", "")
    return run


def test_configure_writes_the_settings_and_two_agents_and_asks_about_the_gpu_once(tmp_path):
    runner, home = server(tmp_path)
    (runner.place("venv", home)).mkdir(parents=True)
    runner.marker(home).write_text("lock\n")
    calls = []
    got = runner.configure(home, where(tmp_path), run=metal_run("works", calls))
    assert got["step"].name == "gpu-capped" and got["metal"] == "works"
    assert len(calls) == 1 and calls[0][-4:] == ["metal", "--config", str(runner.place("config", home))][-3:] or \
        calls[0][-3:] == ["metal", "--config", str(runner.place("config", home))]
    settings = json.loads(runner.place("config", home).read_text())
    assert settings["step"] == "gpu-capped" and "--mps-memory-fraction" in settings["server_args"]
    assert settings["cap_bytes"] == 6 * GIB and settings["metal"]["venv"] == "lock"
    assert oct(runner.place("config", home).stat().st_mode & 0o777) == "0o600"
    assert oct(Path(where(tmp_path)["key_file"]).stat().st_mode & 0o777) == "0o600"
    installs = [c for c in runner.supervision.calls if c[0] == "install"]
    assert [c[1] for c in installs] == ["memory", "memory-ports"]
    # MS-26: launchd binds the forwarder's two ports on 127.0.0.1; the server has none
    assert [c[3] for c in installs] == [None, {"embed": 18441, "rerank": 18442}]
    assert installs[0][2][-4:] == ["-S", str(ROOT / "deploy" / "macos" / "memory" / "launch.py"), "server", "--config",
                                   str(runner.place("config", home))][-4:]
    assert (home / "Library" / "LaunchAgents" / "neuroscifi.memory.plist").is_file()
    runner.configure(home, where(tmp_path), run=metal_run("works", calls))
    assert len(calls) == 1                                   # the verdict is kept for the same venv
    runner.marker(home).write_text("another lock\n")
    runner.configure(home, where(tmp_path), run=metal_run("refused under the profile", calls))
    assert len(calls) == 2 and runner.step(home)[0].name == "cpu"


def test_too_little_memory_leaves_no_agent_and_ranks_by_words(tmp_path):
    runner, home = server(tmp_path, memory=8 * GIB)
    got = runner.configure(home, where(tmp_path), run=metal_run("works", []))
    assert got["step"].name == "lexical"
    assert not (home / "Library" / "LaunchAgents" / "neuroscifi.memory.plist").exists()


def test_the_venv_is_made_with_uv_from_the_hashed_lock(tmp_path):
    runner, home = server(tmp_path)
    calls = []

    def run(argv, timeout):
        calls.append(argv)
        if argv[1] == "venv":
            Path(argv[-1], "bin").mkdir(parents=True)
            Path(argv[-1], "bin", "python").write_text("")
        return subprocess.CompletedProcess(argv, 0, "", "")
    assert runner.runtime_missing(home) == mac.RUNTIME_DOWNLOAD
    assert runner.install_runtime(home, run=run, which=lambda n: "/opt/uv") is None
    assert calls[0] == ["/opt/uv", "venv", "--quiet", "--allow-existing", "--managed-python", "-p", "3.12.16",
                        str(home / ".local" / "share" / "neuroscifi" / "venvs" / "memory")]
    # exactly the lock: sync removes what it does not name; never resolving anything (no -r: sync takes no resolver)
    assert calls[1][1:3] == ["pip", "sync"] and "--require-hashes" in calls[1] and calls[1][-1] == str(runner.lock())
    assert "--compile-bytecode" in calls[1] and "-r" not in calls[1]
    assert runner.runtime_missing(home) == 0
    assert runner.marker(home).read_text().split() == [hashlib.sha256(runner.lock().read_bytes()).hexdigest(),
                                                       "cpython-3.12.16"]
    runner.marker(home).write_text(runner.marker(home).read_text().replace("3.12.16", "3.12.15"))
    assert runner.runtime_missing(home) == mac.RUNTIME_DOWNLOAD      # another interpreter: made again
    failing = lambda argv, timeout: subprocess.CompletedProcess(argv, 2, "", "no network\n")    # noqa: E731
    assert "no network" in runner.install_runtime(home, run=failing, which=lambda n: "/opt/uv")
    assert runner.runtime_missing(home) == mac.RUNTIME_DOWNLOAD
    assert "uv is not on this Mac" in runner.install_runtime(home, run=run, which=lambda n: None)


# ---- the listener table and its positive attribution -------------------------------------------------------------

def lsof(text, code=0):
    return lambda argv, timeout: SimpleNamespace(returncode=code, stdout=text)


def test_lsofs_listeners_are_read_with_their_owner_and_address():
    out = Listeners(lsof("p123\nu501\nf5\ntIPv4\nn127.0.0.1:18441\np124\nu501\nf3\ntIPv6\nn*:18441\n")).table(18441)
    assert out == [("127.0.0.1", 501), ("::", 501)]
    assert Listeners(lsof("", 1)).table(18441) == []
    assert isinstance(Listeners(lsof("", 2)).table(18441), machine.Unreadable)
    assert isinstance(Listeners(lsof("p1\nnweird\n")).table(18441), machine.Unreadable)
    assert Listeners().argv(18441) == ["/usr/sbin/lsof", "-nP", "-a", "-iTCP:18441", "-sTCP:LISTEN", "-F", "ptun"]


def with_listeners(table):
    real = select.build("darwin")
    seam = Listeners(lambda argv, timeout: SimpleNamespace(returncode=0 if table else 1, stdout="".join(
        f"p1\nu{uid}\ntIPv4\nn{address}:18441\n" for address, uid in table)))
    return machine.Machine(kernel="darwin", adapters="darwin", facts=real.facts, isolation=real.isolation,
                           supervision=real.supervision, providers=real.providers, seams=real.seams, listeners=seam)


def test_on_a_mac_a_key_goes_only_to_a_listener_of_this_account_that_takes_the_connection():
    me = os.getuid()
    with machine.use(with_listeners([])):
        assert "no process of this account listens on 127.0.0.1:18441" in monitor.stranger(("127.0.0.1",), 18441)
        assert monitor.listeners(18441) == []
    with machine.use(with_listeners([("127.0.0.1", me)])):
        assert monitor.stranger(("127.0.0.1",), 18441) is None
        assert monitor.listeners(18441) == [("127.0.0.1", me)]
    with machine.use(with_listeners([("::1", me)])):           # ours on ::1 never sees a connection to 127.0.0.1
        assert "no process of this account" in monitor.stranger(("127.0.0.1",), 18441)


def test_on_linux_nothing_listening_is_still_no_refusal():
    with machine.use(select.build("linux")):
        assert machine.current().listeners is None
        assert monitor.stranger(("127.0.0.1",), 9, table=lambda port: []) is None


# ---- the services path without containers -----------------------------------------------------------------------

@pytest.fixture
def mac_host(tmp_path, monkeypatch):
    """A Host on a fake darwin machine with 36 GiB, its home and models under tmp_path; the weights present as
    sparse files of the catalog's sizes (nothing is read)."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("NSF_MEMORY_DIR", raising=False)
    real = select.build("darwin")
    fake = machine.Machine(kernel="darwin", adapters="darwin", facts=real.facts, isolation=real.isolation,
                           supervision=real.supervision, providers=FromData(DATA, memory=lambda: 36 * GIB),
                           seams=real.seams)
    host = services.Host(home=home, models=tmp_path / "models", runner=lambda argv, timeout: subprocess.
                         CompletedProcess(argv, 0, "", ""), disk=lambda path: 500 * 10 ** 9, which=lambda n: None)
    with machine.use(fake):
        yield host


def place_weights(host):
    for folder in weights.folders("memory"):
        for item in weights.catalog()[folder]["files"]:
            path = services.weights_dir(folder, host) / item["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "wb") as fh:
                fh.truncate(item["size"])


def test_on_a_mac_memory_is_a_native_service_and_needs_its_packages_and_weights(mac_host):
    now = stack.status("memory", mac_host)
    assert now["state"] == "not_installed" and now["provider"] == "memory-server-mps"
    assert now["missing"]["images"] == [native.RUNTIME] and now["missing"]["image_bytes"] == mac.RUNTIME_DOWNLOAD
    assert "its Python packages" in now["detail"]
    found = stack.lacking("memory", mac_host)
    assert found["images"] == [{"ref": native.RUNTIME, "bytes": mac.RUNTIME_DOWNLOAD}] and found["docker"] is None
    assert stack.preflight("memory", mac_host)["ok"]
    refused = stack.ensure("memory", mac_host)
    assert refused["status"] == "needs attention" and "needs your yes" in refused["detail"]


def test_on_linux_memory_stays_todays_containers(monkeypatch, tmp_path):
    host = services.Host(home=tmp_path, models=tmp_path / "m")
    with machine.use(select.build("linux")):
        assert native.runner("memory", host) is None


def test_a_mac_brings_memory_up_through_launchd_and_its_contract_rows(mac_host, monkeypatch):
    place_weights(mac_host)
    venv = mac_host._home() / ".local" / "share" / "neuroscifi" / "venvs" / "memory"
    (venv / "bin").mkdir(parents=True)
    (venv / "bin" / "python").write_text("")
    lock = ROOT / "deploy" / "macos" / "memory" / "requirements.lock"
    (venv / ".neuroscifi-memory").write_text(hashlib.sha256(lock.read_bytes()).hexdigest() + " cpython-3.12.16\n")
    asked = []

    def run(argv, timeout):
        asked.append(argv)
        if "metal" in argv:
            return subprocess.CompletedProcess(argv, 0, json.dumps({"verdict": "works"}) + "\n", "")
        return subprocess.CompletedProcess(argv, 113 if argv[:2] == ["launchctl", "print"] else 0, "", "")
    mac_host.runner = run
    state = {"running": False}
    monkeypatch.setattr(mac._launchd.Launchd, "state", lambda self, name, alive=None, home=None:
                        "running" if state["running"] else "stopped")
    monkeypatch.setattr(mac, "_health", lambda port: True)
    monkeypatch.setattr(native, "contract_rows", lambda name: {"code": 0, "rows": {"M1": "pass"},
                                                               "said": "its contract rows pass (M1)"})
    assert stack.status("memory", mac_host)["state"] == "stopped"
    real_sleep = mac_host.sleep
    mac_host.sleep = lambda s: state.update(running=True)
    got = stack.ensure("memory", mac_host, consent=True)
    mac_host.sleep = real_sleep
    assert got["status"] == "done", got
    assert "with its memory capped at 5 GiB" in got["detail"] and "contract rows pass" in got["detail"]
    assert any("bootstrap" in a for a in asked) and any("metal" in a for a in asked)
    assert stack.status("memory", mac_host)["state"] == "ready"
    stopped = stack.stop("memory", mac_host)
    assert stopped["status"] == "done" and any("bootout" in a for a in asked)


def test_an_owner_step_that_is_not_one_is_refused_with_the_steps(mac_host):
    folder = mac_host._home() / ".config" / "neuroscifi" / "memory"
    folder.mkdir(parents=True)
    (folder / "memory.env").write_text("NSF_MEMORY_MAC_STEP=turbo\n")
    now = stack.status("memory", mac_host)
    assert now["state"] == "cannot_run" and "not one of gpu, gpu-capped" in now["detail"]


def test_a_launcher_that_has_not_written_its_pid_file_yet_reads_as_starting(mac_host, monkeypatch):
    """The runner's first run, 2026-12-12: launchd starts the forwarder a moment before the server's launcher writes
    its pid file; that moment read as "runs but does not answer", and the start gave up."""
    place_weights(mac_host)
    venv = mac_host._home() / ".local" / "share" / "neuroscifi" / "venvs" / "memory"
    (venv / "bin").mkdir(parents=True)
    (venv / "bin" / "python").write_text("")
    lock = ROOT / "deploy" / "macos" / "memory" / "requirements.lock"
    (venv / ".neuroscifi-memory").write_text(hashlib.sha256(lock.read_bytes()).hexdigest() + " cpython-3.12.16\n")
    folder = mac_host._home() / ".config" / "neuroscifi" / "memory"
    folder.mkdir(parents=True)
    (folder / "memory.env").write_text("NSF_MEMORY_MAC_STEP=cpu\n")
    runner = native.runner("memory", mac_host)
    runner.configure(mac_host._home(), native.where(mac_host), run=lambda argv, timeout: None, override="cpu")
    monkeypatch.setattr(mac._launchd.Launchd, "state", lambda self, name, alive=None, home=None:
                        "running" if name.endswith("memory-ports") else "stopped")
    monkeypatch.setattr(mac, "_health", lambda port: False)
    now = stack.status("memory", mac_host)
    assert now["state"] == "starting" and "on the processor" in now["detail"]


# ---- review of 9fd12e60: the Mac's listener check fails closed (M1, L5) --------------------------------------------

def raising(error):
    def run(argv, timeout):
        raise error
    return run


@pytest.mark.parametrize("error", [UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"),
                                   ValueError("x"), RuntimeError("x"), OSError("no lsof"),
                                   subprocess.TimeoutExpired(["lsof"], 5)])
def test_any_failure_of_lsof_is_unreadable_never_an_exception(error):
    assert isinstance(Listeners(raising(error)).table(18441), machine.Unreadable)


def test_undecodable_lsof_output_is_read_with_replacement_and_refused():
    assert isinstance(Listeners(lsof("p1\nu501\ntIPv4\nn127.0.0.1�:18441\n")).table(18441), machine.Unreadable)
    assert isinstance(Listeners(lambda argv, timeout: SimpleNamespace(returncode=0, stdout=b"\xff")).table(18441),
                      machine.Unreadable)


def mac_with_run(run):
    real = select.build("darwin")
    return machine.Machine(kernel="darwin", adapters="darwin", facts=real.facts, isolation=real.isolation,
                           supervision=real.supervision, providers=real.providers, seams=real.seams,
                           listeners=Listeners(run))


def test_on_a_mac_a_raising_lsof_keeps_the_key_home():
    with machine.use(mac_with_run(raising(UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad")))):
        why = monitor.stranger(("127.0.0.1",), 18441, what="memory by meaning")
    assert why and "nothing was sent to memory by meaning" in why


def test_on_a_mac_an_exception_in_the_checks_own_code_refuses():
    def broken(port):
        raise TypeError("a table in the wrong shape")
    with machine.use(with_listeners([("127.0.0.1", os.getuid())])):
        why = monitor.stranger(("127.0.0.1",), 18441, table=broken, what="memory by meaning")
        assert why and "could not be checked (TypeError)" in why
        # positive mode comes from the seam, whatever table is given: nothing seen is a refusal (L5)
        assert "no process of this account" in monitor.stranger(("127.0.0.1",), 18441, table=lambda port: [])


def test_on_linux_an_exception_in_the_checks_own_code_still_sends():
    def broken(port):
        raise TypeError("a table in the wrong shape")
    with machine.use(select.build("linux")):
        assert monitor.stranger(("127.0.0.1",), 9, table=broken) is None


# ---- review of 9fd12e60: the launcher (L1, L3) -----------------------------------------------------------------------

def test_the_unconfined_metal_check_runs_in_a_fresh_folder_never_the_servers_cache(tmp_path):
    c = config(tmp_path)
    envs = []

    def run(argv, **kw):
        envs.append(dict(kw["env"]))
        assert Path(kw["env"]["HOME"]).is_dir()
        return subprocess.CompletedProcess(argv, 0, json.dumps({"available": False}) + "\n", "")
    launch.metal(c, run=run)
    outside, inside = envs
    for key in ("HOME", "TMPDIR", "XDG_CACHE_HOME", "HF_HOME"):
        assert not outside[key].startswith(c["cache"]), key
        assert outside[key].startswith(outside["HOME"])
    assert not Path(outside["HOME"]).exists()                     # removed afterwards
    assert inside["HOME"] == c["cache"]                           # the sandboxed one: the server's own


def with_runtime(tmp_path, home):
    c = config(tmp_path)
    (Path(c["venv"]) / "pyvenv.cfg").write_text(f"home = {home}/bin\n")
    return c


def test_a_runtime_that_would_open_the_key_or_the_settings_or_the_cache_is_refused(tmp_path, monkeypatch):
    for make in (lambda: with_runtime(tmp_path, tmp_path),
                 lambda: config(tmp_path, key_file=str(Path(sys.executable).parent / "k"))):
        with pytest.raises(SystemExit, match="holds the key file"):
            launch.forward_argv(make(), {"embed": 7, "rerank": 8})
    c = config(tmp_path, cache=str(Path(sys.executable).parent.parent / "cache"))
    with pytest.raises(SystemExit, match="holds the cache folder"):
        launch.server_argv(c)
    c = config(tmp_path, config_file=str(Path(sys.executable).parent.parent / "mac.json"))
    with pytest.raises(SystemExit, match="holds the settings file"):
        launch.memory_values(c)
    with pytest.raises(SystemExit, match="would open the whole of it"):
        launch.forward_argv(with_runtime(tmp_path, ""), {"embed": 7, "rerank": 8})       # home = /bin: "/"
    monkeypatch.setenv("HOME", str(tmp_path / "h"))
    (tmp_path / "h").mkdir()
    with pytest.raises(SystemExit, match="would open the whole of it"):
        launch.forward_argv(with_runtime(tmp_path, tmp_path / "h"), {"embed": 7, "rerank": 8})
    launch.forward_argv(config(tmp_path), {"embed": 7, "rerank": 8})     # the interpreter's own folder: fine


def test_reading_the_settings_names_the_settings_file(tmp_path):
    path = tmp_path / "mac.json"
    path.write_text(json.dumps(config(tmp_path)))
    assert launch.read_config(path)["config_file"] == str(path)


# ---- review of 9fd12e60: what the venv is made of (L6) ---------------------------------------------------------------

def test_the_memory_workflow_runs_actions_by_commit_and_the_installers_uv():
    text = (ROOT / ".github" / "workflows" / "macos-memory.yml").read_text()
    uses = re.findall(r"^\s*- uses: (\S+)(.*)$", text, re.M)
    assert uses and all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref) and re.fullmatch(r" # v\d+\.\d+\.\d+", note)
                        for ref, note in uses), uses
    pin = re.search(r"^UV_PIN=(\S+)$", (ROOT / "scripts" / "install" / "install.sh").read_text(), re.M).group(1)
    assert f'version: "{pin}"' in text


# ---- review of 9fd12e60: what the documents say (L2, L4, L7, L8) -----------------------------------------------------

def test_the_documents_say_which_metal_permissions_apply_and_what_x5_means_on_a_mac():
    doc = (ROOT / "docs" / "platform" / "MACOS_MEMORY.md").read_text()
    flat = " ".join(doc.split())
    if "(allow iokit-get-properties)" in (ROOT / "deploy" / "macos" / "sandbox" / "memory.sb").read_text():
        assert "`iokit-get-properties` unfiltered" in flat and 'when `METAL` is "1"' in flat     # L2
    assert "IPV6_V6ONLY" in flat and "MS-10's decision" in flat                         # L4
    contracts = " ".join((ROOT / "docs" / "platform" / "SERVICE_CONTRACTS.md").read_text().split())
    assert "On a Mac, memory by meaning sends it (MS-20), and there it means **checked at start**" in contracts  # L7
    # L8: when setup plans it, and PyTorch is not the Spark's
    assert "`nsf setup --with memory` plans it" in flat and '"Continue? [Y/n]"' in flat
    assert "`nsf setup --core` never plans it" in flat
    assert "2.15.0 for macOS, which is **not** the Spark's version" in flat
    needs = (ROOT / "deploy" / "macos" / "providers.json").read_text()
    assert "PyTorch 2.15.0 (not the DGX Spark's version" in needs
    for text in (needs, (ROOT / "docs" / "CAPABILITIES.md").read_text()):
        assert "where it runs on Apple's GPU, its scores are not yet measured against the Spark's" in text
        assert "scores are computed on Apple's GPU" not in text


def test_the_macos_workflow_runs_setup_uv_by_commit():
    text = (ROOT / ".github" / "workflows" / "macos.yml").read_text()
    refs = re.findall(r"^\s*- uses: astral-sh/setup-uv@(\S+)(.*)$", text, re.M)
    assert refs and all(re.fullmatch(r"[0-9a-f]{40}", ref) and re.fullmatch(r" # v\d+\.\d+\.\d+", note)
                        for ref, note in refs), refs


def test_the_sizes_the_setup_screen_names_are_the_ones_the_runner_measured():
    # du on GitHub's macOS runner, run 49000695975: venv 977412 KiB, uv's CPython 3.12.16 69184 KiB; its archive
    # 25035343 bytes; the lock's wheels about 180 MB
    assert abs(mac.RUNTIME_DISK - (977412 + 69184) * 1024) < 5_000_000
    assert abs(mac.RUNTIME_DOWNLOAD - (180_000_000 + 25_035_343)) < 1_000_000
    needs = (ROOT / "deploy" / "macos" / "providers.json").read_text()
    assert f"about {round(mac.RUNTIME_DOWNLOAD / 1e6)} MB to download and {mac.RUNTIME_DISK / 1e9:.1f} GB on disk" in needs
