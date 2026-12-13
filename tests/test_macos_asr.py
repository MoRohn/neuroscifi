"""Speech recognition on a Mac (package MS-21), on Linux with fakes: the provider's data, the pins (source archive,
CMake wheel, weights file), the launcher's settings, checks and argv (deploy/macos/voice/asr_launch.py), the build and
the agents (machine/darwin/asr.py), the services path without containers for `voice` (stack/native_voice.py) on a fake
darwin machine, the contract's X5 for a catalog entry that serves under another name, and the Spark's own path
unchanged.

What only a Mac shows: sandbox-exec running these argv (the macos-asr workflow runs them on GitHub's runner), CMake and
the compiler building whisper.cpp there, launchd loading the agents, and the speed on a real Mac."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

from neuroscifi import machine, stack
from neuroscifi.machine import providers as common, select
from neuroscifi.machine.darwin import asr
from neuroscifi.machine.darwin.providers import FromData
from neuroscifi.stack import contract, native, native_voice, services, weights
from neuroscifi.stack.contract import client, cross

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "deploy" / "macos" / "providers.json"
ASR = ROOT / "deploy" / "macos" / "voice" / "asr"
GIB = 1 << 30
WEIGHTS = "whisper-large-v3-turbo-ggml"


def _launch():
    spec = importlib.util.spec_from_file_location("nsf_asr_launch", ROOT / "deploy" / "macos" / "voice" /
                                                  "asr_launch.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


launch = _launch()


def provider():
    return common.read(DATA)["voice"][0]


# ---- the provider's data and the pins -------------------------------------------------------------------------------

def test_the_provider_is_built_for_speech_recognition_only_and_claims_nothing_equal_to_the_spark():
    p = provider()
    assert p.id == "whisper-cpp-asr" and p.built and p.package == "MS-21" and not p.containers
    assert p.accelerator == "cpu" and p.min_memory_gb is None
    said = " ".join((p.runtime, *p.limitations, *(n.what for n in p.prerequisites)))
    assert "same Whisper weights converted to its format" in " ".join(p.limitations)
    assert "not on Apple's GPU" in said and "measured against the DGX Spark" in said
    assert "speech synthesis is a separate program" in said
    assert not re.search(r"\b(equal|same as the Spark|as fast|as accurate)\b", said)
    assert [n.what for n in p.prerequisites][0] == "Apple's command line tools (a compiler)"
    assert all(n.pinned for n in p.prerequisites[1:]) and not any(n.admin for n in p.prerequisites)
    assert "Homebrew" not in said


def test_every_install_is_a_plain_path_under_the_home_folder_and_the_roles_are_the_removals():
    p = provider()
    assert {i["role"] for i in p.installs} == {"agent", "log", "venv", "cache", "sockets", "config", "pid", "key",
                                               "weights"}
    for item in p.installs:
        assert item["path"].startswith("~/") and not re.search(r"[*?\[\]{}]", item["path"]), item
    assert sorted(i["path"] for i in p.installs if i["role"] == "agent") == [
        "~/Library/LaunchAgents/neuroscifi.asr-front.plist", "~/Library/LaunchAgents/neuroscifi.asr.plist"]
    assert len(p.installs) == len({i["path"] for i in p.installs})
    assert [i["path"] for i in p.installs if i["role"] == "weights"] == [f"~/.local/share/neuroscifi/models/{WEIGHTS}"]


def test_the_source_archive_cmake_and_the_weights_are_pinned_by_sha256():
    source = json.loads((ASR / "source.json").read_text())
    assert re.fullmatch(r"[0-9a-f]{64}", source["sha256"]) and source["version"] == "v1.9.6"
    assert source["url"] == f"https://github.com/ggml-org/whisper.cpp/archive/refs/tags/{source['version']}.tar.gz"
    assert source["top"] == "whisper.cpp-1.9.6" and source["program"] == "whisper-server"
    assert "-DGGML_METAL=OFF" in source["cmake_args"] and "-DWHISPER_BUILD_EXAMPLES=ON" in source["cmake_args"]
    assert {"-DGGML_CPU_KLEIDIAI=OFF", "-DGGML_OPENMP_FETCH=OFF",           # nothing is fetched while it builds
            "-DFETCHCONTENT_FULLY_DISCONNECTED=ON"} <= set(source["cmake_args"])
    lock = (ASR / "requirements.lock").read_text()
    assert re.search(r"^cmake==4\.5\.1 \\\n    --hash=sha256:[0-9a-f]{64}$", lock, re.M)
    assert "cmake==4.5.1" in (ASR / "requirements.in").read_text()
    entry = weights.catalog()[WEIGHTS]
    assert entry["repo"] == "ggerganov/whisper.cpp" and re.fullmatch(r"[0-9a-f]{40}", entry["revision"])
    assert [f["path"] for f in entry["files"]] == ["ggml-large-v3-turbo.bin"] == [launch.SERVED_FILE]
    assert re.fullmatch(r"[0-9a-f]{64}", entry["files"][0]["sha256"]) and entry["files"][0]["size"] > 1_500_000_000
    assert entry["served"] == "whisper-large-v3-turbo" and entry["only"] == "macos" and entry["service"] == "voice"


def test_the_spark_never_reads_the_macs_weights_entry():
    assert WEIGHTS not in weights.folders("voice") and weights.folders("voice") == ["whisper-large-v3-turbo",
                                                                                   "kokoro-82m"]
    assert weights.folders("voice", only="macos") == [WEIGHTS]
    with machine.use(select.build("linux")):
        host = services.Host(home=Path("/nonexistent"), models=Path("/nonexistent/m"))
        assert native.runner("voice", host) is None
        assert contract._provided_entries() == {}


# ---- the launcher ---------------------------------------------------------------------------------------------------

def settings(tmp_path, **over):
    base = {"format": 1, "service": "asr", "venv": str(tmp_path / "venv"), "python": str(tmp_path / "venv" / "bin" /
            "python"), "server": str(tmp_path / "venv" / "server" / "whisper-server"), "model": str(tmp_path / "m"),
            "key_file": str(tmp_path / "cfg" / "api_key"), "cache": str(tmp_path / "cache"),
            "sockets": str(tmp_path / "s"), "port": 18431, "served_name": "whisper-large-v3-turbo", "threads": 4,
            "cap_bytes": 8 * GIB, "front_cap_bytes": 256 << 20,
            "pid_files": {"server": str(tmp_path / "run" / "neuroscifi.asr.pid"),
                          "front": str(tmp_path / "run" / "neuroscifi.asr-front.pid")}, "files": [],
            "config_file": str(tmp_path / "mac.json")}
    return {**base, **over}


def test_the_server_runs_under_runtime_sb_on_its_socket_on_the_processor(tmp_path):
    argv = launch.server_argv(settings(tmp_path))
    assert argv[:2] == ["/usr/bin/sandbox-exec", "-f"] and argv[2].endswith("deploy/macos/sandbox/runtime.sb")
    program = argv.index(os.path.realpath(tmp_path / "venv" / "server" / "whisper-server"))
    params = dict(a.split("=", 1) for a in argv[3:program] if "=" in a)
    assert set(params) == {"PROGRAM", "LAUNCH", "RUNTIME", "CODE", "MODELS", "CACHE", "LOGS", "SOCKET"}
    assert params["RUNTIME"] == params["CODE"] == os.path.realpath(tmp_path / "venv" / "server")
    assert params["SOCKET"] == os.path.realpath(tmp_path / "s") + "/asr.sock" and params["LOGS"] == params["CACHE"]
    rest = argv[program + 1:]
    assert rest[rest.index("--host") + 1].endswith("/asr.sock") and "-ng" in rest
    assert rest[rest.index("--inference-path") + 1] == "/v1/audio/transcriptions"
    assert rest[rest.index("-m") + 1] == str(tmp_path / "m" / "ggml-large-v3-turbo.bin")
    assert rest[rest.index("-t") + 1] == "4" and not {"--port", "--convert"} & set(rest)


def test_the_front_runs_under_front_sb_with_the_catalogs_digest_and_the_servers_socket_only(tmp_path):
    runtime = tmp_path / "py" / "install"
    (runtime / "bin").mkdir(parents=True)
    (runtime / "bin" / "python3.12").write_text("")
    (tmp_path / "venv" / "bin").mkdir(parents=True)
    os.symlink(runtime / "bin" / "python3.12", tmp_path / "venv" / "bin" / "python")
    (tmp_path / "venv" / "pyvenv.cfg").write_text(f"home = {runtime / 'bin'}\n")
    files = weights.catalog()[WEIGHTS]["files"]
    digest = launch.base.catalog_digest(files)
    assert digest == client.catalog_digest(weights.catalog()[WEIGHTS])           # what X5 compares
    argv = launch.front_argv(settings(tmp_path, files=files), digest, 5)
    assert argv[2].endswith("deploy/macos/sandbox/front.sb")
    at = argv.index(os.path.realpath(runtime / "bin" / "python3.12"))
    params = dict(a.split("=", 1) for a in argv[3:at] if "=" in a)
    assert set(params) == {"PROGRAM", "LAUNCH", "RUNTIME", "CODE", "KEY_FILE", "PORT", "UPSTREAM_SOCKET"}
    rest = argv[at + 1:]
    assert rest[:3] == ["-I", "-S", "-B"] and rest[rest.index("--kind") + 1] == "asr"
    assert rest[rest.index("--upstream") + 1] == f"unix:{os.path.realpath(tmp_path / 's')}/asr.sock"
    assert rest[rest.index("--port") + 1] == "18431" and rest[rest.index("--loaded-sha256") + 1] == digest
    assert rest[rest.index("--served-name") + 1] == "whisper-large-v3-turbo"
    assert rest[rest.index("--listen-fd") + 1] == "5"          # MS-26: the socket launchd bound, handed over


def test_a_python_that_holds_the_key_is_refused_for_the_front(tmp_path):
    (tmp_path / "venv" / "bin").mkdir(parents=True)
    (tmp_path / "venv" / "bin" / "python").write_text("")
    (tmp_path / "venv" / "pyvenv.cfg").write_text(f"home = {tmp_path / 'venv' / 'bin'}\n")
    with pytest.raises(SystemExit, match="would open the key"):
        launch.front_argv(settings(tmp_path, key_file=str(tmp_path / "venv" / "api_key")), "0" * 64, 5)


def test_a_socket_path_longer_than_macos_allows_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="103 bytes"):
        launch.socket_path(settings(tmp_path, sockets=str(tmp_path / ("x" * 100))))


def test_the_settings_file_is_refused_when_it_is_not_this_launchers(tmp_path):
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"format": 1}))
    with pytest.raises(SystemExit, match="not this launcher's settings"):
        launch.read_config(path)
    path.write_text(json.dumps({"format": 1, "service": "memory"}))
    with pytest.raises(SystemExit, match="not this launcher's settings"):
        launch.read_config(path)
    path.write_text(json.dumps({"format": 1, "service": "asr"}))
    with pytest.raises(SystemExit, match="has no 'venv'"):
        launch.read_config(path)


def test_the_server_is_given_nothing_of_the_launchers_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET", "x")
    env = launch.server_env(settings(tmp_path))
    assert set(env) == {"PATH", "HOME", "TMPDIR"} and env["HOME"] == str(tmp_path / "cache")


def test_a_damaged_weights_file_keeps_the_server_from_starting_and_launchd_from_retrying(tmp_path):
    (tmp_path / "m").mkdir()
    (tmp_path / "m" / "ggml-large-v3-turbo.bin").write_bytes(b"abc")
    line = {"path": "ggml-large-v3-turbo.bin", "size": 3, "sha256": hashlib.sha256(b"abd").hexdigest()}
    config = settings(tmp_path, files=[line])
    assert launch.serve(config) == 0                                           # not 1: launchd would retry every 10 s
    refused = Path(launch.refused_file(config)).read_text()
    assert "does not match the catalog's sha256" in refused
    assert not (tmp_path / "s").exists()                                       # nothing started


def good_files(tmp_path):
    (tmp_path / "m").mkdir(exist_ok=True)
    (tmp_path / "m" / "ggml-large-v3-turbo.bin").write_bytes(b"abc")
    return [{"path": "ggml-large-v3-turbo.bin", "size": 3, "sha256": hashlib.sha256(b"abc").hexdigest()}]


@pytest.mark.parametrize("make", ["link", "file"])
def test_a_cache_folder_swapped_for_a_link_or_a_file_is_refused_and_never_handed_to_the_profile(tmp_path, make):
    home = tmp_path / "home"
    home.mkdir()
    cache = tmp_path / "cache"
    if make == "link":
        cache.symlink_to(home)
    else:
        cache.write_text("x")
    config = settings(tmp_path, files=good_files(tmp_path))
    started = []
    launch.base.supervise, original = (lambda *a, **k: started.append(a) or 0), launch.base.supervise
    try:
        with pytest.raises(SystemExit) as refused:
            launch.serve(config)
    finally:
        launch.base.supervise = original
    assert "not a plain folder of this account" in str(refused.value) and started == []


def test_a_missing_cache_folder_is_made_0700_and_a_loose_one_is_tightened(tmp_path):
    config = settings(tmp_path)
    launch.cache_folder(config)
    assert oct((tmp_path / "cache").stat().st_mode & 0o777) == "0o700"
    (tmp_path / "cache").chmod(0o755)
    launch.cache_folder(config)
    assert oct((tmp_path / "cache").stat().st_mode & 0o777) == "0o700"


def test_runtime_sb_grants_the_cache_and_log_folders_contents_and_never_the_folders_themselves():
    text = (Path(launch.__file__).resolve().parents[1] / "sandbox" / "runtime.sb").read_text()
    for name in ("CACHE", "LOGS"):
        assert f'(require-all (subpath (param "{name}")) (require-not (literal (param "{name}"))))' in text
    assert '(allow file-write* (subpath' not in text            # no write rule grants a whole folder any more


def test_a_front_start_removes_a_link_or_a_file_where_the_socket_belongs_and_keeps_a_socket(tmp_path):
    import socket as sockets
    config = settings(tmp_path, files=good_files(tmp_path))
    (tmp_path / "s").mkdir(mode=0o700)
    path = tmp_path / "s" / "asr.sock"
    (tmp_path / "elsewhere").write_text("secret")
    path.symlink_to(tmp_path / "elsewhere")
    launch.plain_socket(config)
    assert not os.path.lexists(path) and (tmp_path / "elsewhere").read_text() == "secret"
    path.write_text("not a socket")
    launch.plain_socket(config)
    assert not os.path.lexists(path)
    with sockets.socket(sockets.AF_UNIX) as sock:
        sock.bind(str(path))
        launch.plain_socket(config)
        assert os.path.lexists(path)                              # a socket stays: it is the server's
    launch.plain_socket(settings(tmp_path / "none"))              # nothing there: nothing to do


def test_a_good_file_starts_the_server_under_the_watchdog_and_removes_a_stale_socket(tmp_path):
    (tmp_path / "m").mkdir()
    data = b"abc"
    (tmp_path / "m" / "ggml-large-v3-turbo.bin").write_bytes(data)
    line = {"path": "ggml-large-v3-turbo.bin", "size": 3, "sha256": hashlib.sha256(data).hexdigest()}
    config = settings(tmp_path, files=[line])
    (tmp_path / "s").mkdir()
    (tmp_path / "s" / "asr.sock").write_text("stale")
    seen = {}

    def supervise(argv, env, cap, pid_file, what, *, watch=None):
        seen.update(argv=argv, cap=cap, pid=pid_file, what=what, stale=(tmp_path / "s" / "asr.sock").exists())
        return 0
    launch.base.supervise, original = supervise, launch.base.supervise
    try:
        assert launch.serve(config) == 0
    finally:
        launch.base.supervise = original
    assert seen["what"] == "server" and seen["cap"] == 8 * GIB and not seen["stale"]
    assert oct((tmp_path / "s").stat().st_mode & 0o777) == "0o700"


# ---- the build and the agents ---------------------------------------------------------------------------------------

class FakeSupervision:
    def __init__(self, home):
        from neuroscifi.machine.darwin.launchd import Launchd
        self.real = Launchd(home=home)
        self.calls = []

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
        return "running" if self.calls and ("start", name) in self.calls and ("stop", name) not in self.calls \
            else "stopped"


def runner(tmp_path, fetch=None, health=lambda port: True):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return asr.AsrServer(provider(), repo=ROOT, supervision=FakeSupervision(home), health=health,
                         fetch=fetch or (lambda *a: None)), home


def fake_build(calls, *, clt=True, fail=None):
    """A run() that plays uv, xcode-select, cmake and the program: what each would leave on disk."""
    def run(argv, timeout):
        calls.append(list(argv))
        if argv[0] == "xcode-select":
            return subprocess.CompletedProcess(argv, 0 if clt else 2, "/Library/Developer/CommandLineTools\n" if clt
                                               else "", "" if clt else "xcode-select: error: no developer tools\n")
        if fail and fail in argv:
            return subprocess.CompletedProcess(argv, 1, "", "boom\n")
        if argv[1:2] == ["venv"]:
            Path(argv[-1], "bin").mkdir(parents=True, exist_ok=True)
            Path(argv[-1], "bin", "python").write_text("")
        elif argv[-1] != "-h" and argv[1] == "--build":
            out = Path(argv[2], "bin")
            out.mkdir(parents=True)
            (out / "whisper-server").write_text("program")
        return subprocess.CompletedProcess(argv, 0, "", "")
    return run


def archive(tmp_path):
    """What fetch() leaves: the pinned name, holding a tree with a CMakeLists.txt."""
    import tarfile

    def fetch(url, target, sha, size):
        top = tmp_path / "t" / "whisper.cpp-1.9.6"
        top.mkdir(parents=True, exist_ok=True)
        (top / "CMakeLists.txt").write_text("project(x)\n")
        with tarfile.open(target, "w:gz") as tar:
            tar.add(top, arcname="whisper.cpp-1.9.6")
        return None
    return fetch


def test_the_program_is_built_from_the_pinned_source_with_the_pinned_cmake_and_only_it_is_kept(tmp_path):
    srv, home = runner(tmp_path, fetch=archive(tmp_path))
    calls = []
    assert srv.runtime_missing(home) == asr.RUNTIME_DOWNLOAD
    assert srv.install_runtime(home, run=fake_build(calls), which=lambda n: "/opt/uv") is None
    venv = home / ".local" / "share" / "neuroscifi" / "venvs" / "asr"
    assert calls[0] == ["xcode-select", "-p"]
    assert calls[1] == ["/opt/uv", "venv", "--quiet", "--allow-existing", "--managed-python", "-p", "3.12.16",
                        str(venv)]
    assert calls[2][1:3] == ["pip", "sync"] and "--require-hashes" in calls[2] and calls[2][-1] == str(srv.lock())
    source = srv.source()
    configure = calls[3]
    assert configure[0] == str(venv / "bin" / "cmake") and configure[-len(source["cmake_args"]):] == \
        source["cmake_args"] and configure[1] == "-S" and configure[2].endswith("whisper.cpp-1.9.6")
    assert calls[4][1:2] == ["--build"] and calls[4][calls[4].index("--target") + 1] == "whisper-server"
    assert calls[5] == [str(venv / "server" / "whisper-server"), "-h"]
    assert (venv / "server" / "whisper-server").read_text() == "program" and not (venv / "build").exists()
    assert os.access(venv / "server" / "whisper-server", os.X_OK) and srv.runtime_missing(home) == 0
    assert srv.marker(home).read_text().split()[0] == source["sha256"]
    srv.marker(home).write_text("older mark\n")
    assert srv.runtime_missing(home) == asr.RUNTIME_DOWNLOAD                  # built again when the pins change


def test_without_command_line_tools_nothing_is_run_and_the_words_name_the_fix(tmp_path):
    srv, home = runner(tmp_path)
    calls = []
    why = srv.install_runtime(home, run=fake_build(calls, clt=False), which=lambda n: "/opt/uv")
    assert why == asr.CLT_MISSING and "xcode-select --install" in why and calls == [["xcode-select", "-p"]]
    assert "Homebrew" not in why and not (home / ".local").exists()


@pytest.mark.parametrize("fail, word", [("sync", "pip sync gave exit status 1"), ("--build", "the build (--build)"),
                                        ("-h", "does not start")])
def test_a_failing_step_names_itself_and_leaves_no_build_folder_or_mark(tmp_path, fail, word):
    srv, home = runner(tmp_path, fetch=archive(tmp_path))
    why = srv.install_runtime(home, run=fake_build([], fail=fail), which=lambda n: "/opt/uv")
    assert word in why and "boom" in why
    assert not (srv.place("venv", home) / "build").exists() and not srv.marker(home).exists()


def test_a_source_that_is_not_the_pinned_one_stops_the_build(tmp_path):
    srv, home = runner(tmp_path, fetch=lambda *a: "the source archive is not the one pinned")
    why = srv.install_runtime(home, run=fake_build([]), which=lambda n: "/opt/uv")
    assert why == "the source archive is not the one pinned" and not srv.marker(home).exists()
    assert "uv is not on this Mac" in srv.install_runtime(home, run=fake_build([]), which=lambda n: None)


class Answer:
    def __init__(self, data):
        self.data, self.at = data, 0

    def read(self, n):
        out, self.at = self.data[self.at:self.at + n], self.at + n
        return out

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_the_download_keeps_only_a_file_of_the_pinned_size_and_sha256_from_github_over_https(tmp_path, monkeypatch):
    data = b"the source" * 100
    sha = hashlib.sha256(data).hexdigest()
    monkeypatch.setattr(asr, "build_opener", lambda *h: type("O", (), {"open": lambda s, r, timeout: Answer(data)})())
    url = "https://github.com/x/y/archive/z.tar.gz"
    assert asr.download(url, tmp_path / "a", sha, len(data)) is None and (tmp_path / "a").read_bytes() == data
    assert "not the one pinned" in asr.download(url, tmp_path / "b", "0" * 64, len(data))
    assert not (tmp_path / "b").exists() and not (tmp_path / "b.part").exists()
    assert "not the one pinned" in asr.download(url, tmp_path / "c", sha, len(data) - 1)
    assert "not at GitHub over HTTPS" in asr.download("http://github.com/x", tmp_path / "d", sha, 1)
    assert "not at GitHub over HTTPS" in asr.download("https://example.org/x", tmp_path / "d", sha, 1)


def test_a_redirect_leaves_github_only_to_github(tmp_path):
    handler = asr._GitHubOnly()
    with pytest.raises(Exception, match="not GitHub over HTTPS"):
        handler.redirect_request(None, None, 302, "", {}, "https://example.org/x")
    with pytest.raises(Exception, match="not GitHub over HTTPS"):
        handler.redirect_request(None, None, 302, "", {}, "http://codeload.github.com/x")


def where(tmp_path):
    return {"model": tmp_path / "m", "key_file": tmp_path / "cfg" / "api_key", "port": 18431,
            "served_name": "whisper-large-v3-turbo", "files": weights.catalog()[WEIGHTS]["files"]}


def test_configure_writes_the_settings_the_key_and_two_agents(tmp_path):
    srv, home = runner(tmp_path)
    got = srv.configure(home, where(tmp_path))
    config = json.loads(srv.place("config", home).read_text())
    assert config["service"] == "asr" and config["port"] == 18431 and config["cap_bytes"] == 8 * GIB
    assert config["server"].endswith("venvs/asr/server/whisper-server") and got["threads"] == config["threads"]
    assert 1 <= config["threads"] <= 8 and oct(srv.place("config", home).stat().st_mode & 0o777) == "0o600"
    key = Path(where(tmp_path)["key_file"])
    assert key.read_text().startswith("nsfv-") and oct(key.stat().st_mode & 0o777) == "0o600"
    installs = [c for c in srv.supervision.calls if c[0] == "install"]
    assert [c[1] for c in installs] == ["asr", "asr-front"]
    assert installs[0][2][-4:] == [str(ROOT / "deploy" / "macos" / "voice" / "asr_launch.py"), "server", "--config",
                                   str(srv.place("config", home))]
    assert installs[1][2][-3] == "front" and installs[0][2][1:3] == ["-I", "-S"]
    assert [c[3] for c in installs] == [None, {"listen": 18431}]          # MS-26: launchd binds the front's port
    assert (home / "Library" / "LaunchAgents" / "neuroscifi.asr.plist").is_file()
    assert (home / "Library" / "LaunchAgents" / "neuroscifi.asr-front.plist").is_file()
    srv.configure(home, where(tmp_path))                                   # again: the same key
    assert key.read_text().startswith("nsfv-") and srv.installed(home)


# ---- the services path without containers ---------------------------------------------------------------------------

@pytest.fixture
def mac_host(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("NSF_VOICE_KEY_FILE", raising=False)
    monkeypatch.setattr(native_voice.native_tts, "runner", lambda host: None)     # speech recognition alone (the two
    #                                                                              units together: tests/test_macos_tts.py)
    real = select.build("darwin")
    fake = machine.Machine(kernel="darwin", adapters="darwin", facts=real.facts, isolation=real.isolation,
                           supervision=real.supervision, providers=FromData(DATA, memory=lambda: 36 * GIB),
                           seams=real.seams)
    calls = []

    def run(argv, timeout):
        calls.append(list(argv))
        if argv[0] == "xcode-select":
            return subprocess.CompletedProcess(argv, 0, "/Library/Developer/CommandLineTools\n", "")
        return subprocess.CompletedProcess(argv, 113 if argv[:2] == ["launchctl", "print"] else 0, "", "")
    host = services.Host(home=home, models=tmp_path / "models", runner=run, disk=lambda path: 500 * 10 ** 9,
                         which=lambda n: None)
    host.calls = calls
    with machine.use(fake):
        yield host


def place(host, *, program=True, weights_file=True):
    home = host._home()
    venv = home / ".local" / "share" / "neuroscifi" / "venvs" / "asr"
    if program:
        (venv / "server").mkdir(parents=True)
        (venv / "server" / "whisper-server").write_text("program")
        srv = asr.AsrServer(provider(), repo=ROOT)
        (venv / ".neuroscifi-asr").write_text(srv.mark() + "\n")
    if weights_file:
        item = weights.catalog()[WEIGHTS]["files"][0]
        path = services.weights_dir(WEIGHTS, host) / item["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as fh:
            fh.truncate(item["size"])


def test_on_a_mac_voice_is_speech_recognition_without_containers_and_needs_its_program_and_weights(mac_host):
    now = stack.status("voice", mac_host)
    assert now["state"] == "not_installed" and now["provider"] == "whisper-cpp-asr"
    assert now["missing"]["weights"] == [WEIGHTS] and now["missing"]["images"] == [native_voice.RUNTIME]
    assert now["missing"]["image_bytes"] == asr.RUNTIME_DOWNLOAD
    assert "speech recognition needs" in now["detail"] and "built here from source" in now["detail"]
    found = stack.lacking("voice", mac_host)
    assert list(found["weights"]) == [WEIGHTS] and found["docker"] is None
    assert found["images"] == [{"ref": native_voice.RUNTIME, "bytes": asr.RUNTIME_DOWNLOAD}]
    assert stack.preflight("voice", mac_host)["ok"]
    refused = stack.ensure("voice", mac_host)
    assert refused["status"] == "needs attention" and "needs your yes" in refused["detail"]


def test_without_command_line_tools_the_preflight_says_so_and_names_the_apple_command(mac_host):
    mac_host.runner = lambda argv, timeout: subprocess.CompletedProcess(argv, 2, "", "no tools")
    got = stack.preflight("voice", mac_host)
    assert not got["ok"] and got["code"] == "no_tools" and got["fix"] == "xcode-select --install"
    assert "Apple's command line tools" in got["detail"] and "Homebrew" not in got["detail"]
    done = stack.fetch("voice", mac_host)
    assert done["status"] == "needs attention" and done["fix"] == "xcode-select --install"
    place(mac_host, program=True)                                        # nothing to build: the tools are not needed
    mac_host.runner = lambda argv, timeout: subprocess.CompletedProcess(argv, 2, "", "no tools")
    assert stack.preflight("voice", mac_host)["ok"]


def test_a_mac_brings_speech_recognition_up_through_launchd_and_its_contract_rows(mac_host, monkeypatch):
    place(mac_host)
    state = {"running": False}
    monkeypatch.setattr(asr._launchd.Launchd, "state", lambda self, name, alive=None, home=None:
                        "running" if state["running"] else "stopped")
    monkeypatch.setattr(asr, "_health", lambda port: True)
    monkeypatch.setattr(native_voice, "contract_rows", lambda with_tts=False: {"code": 0, "rows": {"V1": "pass"},
                                                                "said": "its contract rows pass (V1)"})
    assert stack.status("voice", mac_host)["state"] == "stopped"
    real_sleep = mac_host.sleep
    mac_host.sleep = lambda s: state.update(running=True)
    got = stack.ensure("voice", mac_host, consent=True)
    mac_host.sleep = real_sleep
    assert got["status"] == "done", got
    assert "on the processor" in got["detail"] and "contract rows pass" in got["detail"]
    assert any(a[:2] == ["launchctl", "bootstrap"] for a in mac_host.calls)
    assert stack.status("voice", mac_host)["state"] == "ready"
    assert "on the processor" in stack.status("voice", mac_host)["detail"]
    stopped = stack.stop("voice", mac_host)
    assert stopped["status"] == "done" and any("bootout" in a for a in mac_host.calls)


def test_a_server_that_refused_a_damaged_file_reads_as_failing_with_the_reason(mac_host, monkeypatch):
    place(mac_host)
    srv = asr.AsrServer(provider(), repo=ROOT, supervision=asr._launchd.Launchd(home=mac_host._home()))
    srv.configure(mac_host._home(), native_voice.where(mac_host))
    config = srv.read_config(mac_host._home())
    Path(config["pid_files"]["server"][:-4] + ".refused").parent.mkdir(parents=True)
    Path(config["pid_files"]["server"][:-4] + ".refused").write_text("the file does not match\n")
    monkeypatch.setattr(asr._launchd.Launchd, "state", lambda self, name, alive=None, home=None: "stopped")
    now = stack.status("voice", mac_host)
    assert now["state"] == "failing" and "the file does not match" in now["detail"]
    assert now["fix"] == "nsf services fetch voice --yes"


def test_a_wildcard_bind_setting_is_refused_on_a_mac(mac_host):
    folder = mac_host._home() / ".config" / "neuroscifi" / "voice"
    folder.mkdir(parents=True)
    (folder / "voice.env").write_text("NSF_VOICE_BIND=0.0.0.0\n")
    now = stack.status("voice", mac_host)
    assert now["state"] == "cannot_run" and "127.0.0.1 only" in now["detail"]


def test_setup_checks_the_weights_file_by_its_sha256_through_the_macs_folders(mac_host):
    assert services._folders("voice", mac_host) == [WEIGHTS]
    place(mac_host)
    assert services.unverified("voice", mac_host) == weights.catalog()[WEIGHTS]["files"][0]["size"]
    done = stack.verify("voice", mac_host)
    assert done["status"] == "needs attention" and "ggml-large-v3-turbo.bin" in done["bad"][0]
    with machine.use(select.build("linux")):
        assert services._folders("voice", services.Host(home=mac_host._home(), models=mac_host.models)) == \
            ["whisper-large-v3-turbo", "kokoro-82m"]


# ---- the contract: X5 for an entry that serves under another name ---------------------------------------------------

def test_x5_reads_the_catalog_entrys_served_name_and_the_mac_expects_its_own_entry(mac_host):
    assert contract._provided_entries() == {"asr": WEIGHTS}
    entry = weights.catalog()[WEIGHTS]

    class Ctx:
        endpoint, expected = "asr", {"asr": WEIGHTS}

        def __init__(self, ids, digest):
            self.ids = ids
            self.health = type("H", (), {"headers": {"x-nsf-loaded-sha256": digest}})()

        def get(self, path):
            return type("R", (), {"status": 200, "json": lambda s: {"data": [{"id": i} for i in self.ids]}})()
    assert cross.check_x5(Ctx(["whisper-large-v3-turbo"], client.catalog_digest(entry))).status == "pass"
    wrong = cross.check_x5(Ctx([WEIGHTS], client.catalog_digest(entry)))
    assert wrong.status == "fail" and "not whisper-large-v3-turbo" in wrong.detail
    assert cross.check_x5(Ctx(["whisper-large-v3-turbo"], "0" * 64)).status == "fail"
    spark = Ctx(["whisper-large-v3-turbo"], client.catalog_digest(weights.catalog()["whisper-large-v3-turbo"]))
    spark.expected = {"asr": "whisper-large-v3-turbo"}
    assert cross.check_x5(spark).status == "pass"                          # the Spark's entry, unchanged


def test_the_contract_rows_of_speech_recognition_are_asked_of_its_endpoint_alone(monkeypatch):
    asked = {}

    def probe(names, **kw):
        asked.update(names=names, **kw)
        return {"services": [{"results": [
            {"row": "V1", "endpoint": "asr", "status": "pass", "required": True},
            {"row": "X1", "endpoint": "asr", "status": "pass", "required": True},
            {"row": "X1", "endpoint": "tts", "status": "not_run", "required": True}]}]}
    monkeypatch.setattr(contract, "probe", probe)
    got = native_voice.contract_rows()
    assert got["code"] == 0 and got["rows"] == {"V1": "pass", "X1": "pass"} and "pass (V1, X1)" in got["said"]
    assert asked["names"] == ["voice"] and asked["only"] == ("V1", "V2", "X1", "X2", "X4", "X5")


# ---- the workflow and the documents ---------------------------------------------------------------------------------

def test_the_asr_workflow_runs_actions_by_commit_and_the_installers_uv():
    text = (ROOT / ".github" / "workflows" / "macos-asr.yml").read_text()
    uses = re.findall(r"^\s*- uses: (\S+)(.*)$", text, re.M)
    assert uses and all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref) and re.fullmatch(r" # v\d+\.\d+\.\d+", note)
                        for ref, note in uses), uses
    pin = re.search(r"^UV_PIN=(\S+)$", (ROOT / "scripts" / "install" / "install.sh").read_text(), re.M).group(1)
    assert f'version: "{pin}"' in text and "branches: [mac-asr]" in text and "persist-credentials: false" in text
    assert "${{" not in re.sub(r"^\s*(group|SETUP_PYTHON): .*$", "", text, flags=re.M).replace(
        "env:\n          SETUP_PYTHON", "")


def test_the_wer_of_a_known_pair_and_the_recordings_pin():
    spec = importlib.util.spec_from_file_location("nsf_wer", ROOT / "scripts" / "macos_asr_wer.py")
    wer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wer)
    assert wer.wer("ask not what your country", "Ask not what, your country!") == 0.0
    assert wer.wer("a b c d", "a x c") == 0.5 and wer.wer("a b", "a b c") == 0.5 and wer.wer("a", "") == 1.0
    assert wer.words("It's 5 o'clock.") == ["it's", "o'clock"]


def test_the_document_says_what_is_unproven_and_what_the_mac_does_not_claim():
    doc = (ROOT / "docs" / "platform" / "MACOS_ASR.md").read_text()
    flat = " ".join(doc.split())
    for sentence in ("on the processor", "Beta only on Mac Studio", "Command Line Tools", "xcode-select --install",
                     "never installs Homebrew", "ggml-large-v3-turbo.bin", "sha256", "nsf setup --with voice"):
        assert sentence in flat, sentence
    assert not re.search(r"\b(equal to the Spark|same accuracy|as accurate as)\b", flat)


@pytest.mark.skipif(sys.platform != "darwin", reason="sandbox-exec exists on macOS only")
def test_the_asr_profile_use_refuses_a_second_listener_on_macos(tmp_path):
    probe = ROOT / "deploy" / "macos" / "sandbox_probe.py"
    out = tmp_path / "r.json"
    done = subprocess.run([sys.executable, str(probe), "run", "--profiles", "asr", "--out", str(out)],
                          capture_output=True, text=True, timeout=300)
    record = json.loads(out.read_text())
    assert done.returncode in (0, 1) and record["profiles"]["asr"]["ran"]


# ---- review of 30a7f557 (MS-22): the profile's socket names are resolved up to their folder, never through a link -----

def test_the_fronts_upstream_socket_and_the_servers_socket_are_never_resolved_through_a_link_at_their_name(tmp_path):
    spec = importlib.util.spec_from_file_location("nsf_contain_asr", ROOT / "deploy" / "macos" / "contain.py")
    contain = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(contain)
    real = tmp_path / "real"
    real.mkdir()
    target = tmp_path / "docker.sock"
    target.write_text("")
    (real / "asr.sock").symlink_to(target)                 # the swap: a link at the socket's own name
    for profile, key in (("front", "UPSTREAM_SOCKET"), ("asr", "SOCKET")):
        values = {k: str(tmp_path / k.lower()) for k in contain.declared(profile) if k not in contain.DERIVED}
        values[key] = str(real / "asr.sock")
        if "PORT" in values:
            values["PORT"] = "18431"
        argv = contain.contain([sys.executable, "-c", "pass"], profile, values)
        assert f"{key}={os.path.realpath(real)}/asr.sock" in argv and f"{key}={os.path.realpath(target)}" not in argv
