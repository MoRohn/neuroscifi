"""Speech synthesis on a Mac (package MS-22), on Linux with fakes: the Spark's tts_server.py classes served on
loopback by deploy/macos/voice/tts_native.py, the launcher (deploy/macos/voice/tts_launch.py), the runner and its
agent (machine/darwin/tts.py), the provider's data, the hashed lock, and the workflow.

What only a Mac shows: sandbox-exec running these argv (the macos-tts workflow runs them on GitHub's runner), whether
Apple's GPU works under tts.sb (that runner has none), whether macOS lets libespeak-ng load from the cache folder,
launchctl loading the agent, and the sound and speed of the voices."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import urllib.error
import urllib.request

import pytest

from neuroscifi.machine import providers as common
from neuroscifi.machine.darwin import tts as mac
from neuroscifi.stack import weights
from neuroscifi.stack.contract import client

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "deploy" / "macos" / "providers.json"
VOICE = ROOT / "deploy" / "macos" / "voice"
GIB = 1 << 30


def _module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


native = _module(VOICE / "tts_native.py", "nsf_tts_native")
launch = _module(VOICE / "tts_launch.py", "nsf_tts_launch")


def provider():
    return next(p for p in common.read(DATA)["voice"] if p.id == "kokoro-tts-cpu-mps")


# ---- the provider's data, and what it does not claim ----------------------------------------------------------------

def test_the_provider_is_built_on_loopback_without_homebrew_and_claims_nothing_equal_to_the_spark():
    p = provider()
    assert p.built and p.package == "MS-22" and not p.containers and p.accelerator == "metal"
    words = " ".join([*p.limitations, *(x.what for x in p.prerequisites)])        # nothing to install first
    assert "Homebrew" not in words and "brew" not in words           # D2: nothing is installed with Homebrew
    assert "no Homebrew" in p.runtime and "18432" in p.runtime
    assert not [x for x in p.limitations + (p.runtime,) if " equal" in x or "same as the Spark" in x]
    assert "its speed and its sound are not measured against the DGX Spark's" in " ".join(p.limitations)
    assert all(x.pinned and not x.admin for x in p.prerequisites)
    assert {i["role"] for i in p.installs} == {"agent", "log", "venv", "cache", "config", "pid", "key", "weights"}
    assert all(i["path"].startswith("~/") and not any(c in i["path"] for c in "*?[]{}") for i in p.installs)
    paths = {i["role"]: i["path"] for i in p.installs}
    assert paths["agent"] == "~/Library/LaunchAgents/neuroscifi.tts.plist"
    assert paths["key"] == "~/.config/neuroscifi/voice/api_key"                # the Spark layout's, shared with ASR
    assert paths["weights"] == "~/.local/share/neuroscifi/models/kokoro-82m"   # the catalog's folder
    for pin in ("torch==2.15.0", "kokoro==0.9.4", "misaki[en]==0.9.4", "espeakng-loader==0.2.4"):
        assert pin in (VOICE / "tts" / "requirements.in").read_text()


def test_its_own_entry_leaves_speech_recognitions_alone():
    voice = common.read(DATA)["voice"]
    assert [p.id for p in voice][:2] == ["whisper-cpp-asr", "kokoro-tts-cpu-mps"]     # MS-21's first, then this one
    assert voice[0].built and voice[1].built


def test_the_kokoro_files_are_the_catalogs_pinned_by_sha256():
    entry = weights.catalog()["kokoro-82m"]
    names = {f["path"] for f in entry["files"]}
    assert {"config.json", "kokoro-v1_0.pth"} <= names and len(names) == 14
    assert all(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) for f in entry["files"])
    assert launch.MEMORY.catalog_digest(entry["files"]) == client.catalog_digest(entry)


# ---- the hashed lock: the Spark's Kokoro stack, and espeak-ng without Homebrew --------------------------------------

def lock_pins():
    text = (VOICE / "tts" / "requirements.lock").read_text()
    pins = {}
    lines = text.splitlines()
    for k, line in enumerate(lines):
        if line and not line.startswith((" ", "#")) and "==" in line:
            name, version = line.split(" ")[0].split("==")
            assert lines[k + 1].strip().startswith("--hash=sha256:"), line     # every package carries its hashes
            pins[name.lower().replace("_", "-")] = version
    return pins, text


def test_the_lock_holds_the_sparks_kokoro_stack_by_hash():
    pins, text = lock_pins()
    spark = {}
    docker = (ROOT / "deploy" / "voice" / "Dockerfile.tts").read_text()
    for name, version in re.findall(r'"([A-Za-z0-9_.\[\]-]+)==([0-9][^"\s]*)"', docker) + \
            re.findall(r"^([A-Za-z0-9_.-]+)==(\S+)$", (ROOT / "deploy" / "voice" / "constraints.txt").read_text(), re.M):
        spark[re.sub(r"\[.*\]", "", name).lower().replace("_", "-")] = version
    assert {"kokoro", "misaki", "spacy", "phonemizer-fork", "espeakng-loader", "soundfile", "loguru", "addict",
            "num2words", "regex", "numpy", "transformers", "huggingface-hub", "safetensors"} <= set(spark)
    for name, version in spark.items():
        assert pins.get(name) == version, (name, version, pins.get(name))     # the Spark's version, to the digit
    assert pins["torch"] == "2.15.0"                                          # the one named difference
    assert "en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/" in text
    assert "#sha256=1932429db727d4bff3deed6b34cfc05df17794f4a52eeb26cf8928f7c1a0fb85" in text


def test_espeak_ng_comes_from_the_wheel_for_macos_arm64_and_nothing_from_homebrew():
    pins, text = lock_pins()
    block = text.split("espeakng-loader==0.2.4", 1)[1].split("\n    # via", 1)[0]
    # the wheel PyPI names espeakng_loader-0.2.4-py3-none-macosx_11_0_arm64.whl (9 892 565 bytes) carries the
    # library: its sha256 is among the hashes the venv is checked against
    assert "d27cdca31112" in block
    assert "docopt" not in pins and "spacy-curated-transformers" not in pins        # left out as the Spark's image does
    for name in ("tts_native.py", "tts_launch.py"):
        assert not re.search(r"\bbrew\b|/opt/homebrew|homebrew", (VOICE / name).read_text(), re.I), name
    assert "/opt/homebrew" not in (ROOT / "src" / "neuroscifi" / "machine" / "darwin" / "tts.py").read_text()


def test_a_missing_espeak_fallback_keeps_the_server_from_serving_and_health_says_why():
    """The Spark's own guard (tts_server.require_fallback) is the Mac's: with no fallback no unknown word is dropped
    silently, the server refuses to say ready."""
    tts = native.load_server(ROOT / "deploy" / "voice")
    pipes = {"a": type("P", (), {"g2p": type("G", (), {"fallback": None})()})()}
    with pytest.raises(RuntimeError, match="espeak-ng fallback unavailable"):
        tts.require_fallback(pipes)


# ---- tts_server.py's classes, bound by tts_native.py ------------------------------------------------------------------

class FakeEngine:
    device = "cpu"

    def __init__(self, *_):
        pass

    def synthesize(self, text, voice, speed=1.0):
        return [0.1] * int(24000 * (0.5 + len(text) / 100))


def serve(tmp_path, monkeypatch, digest="d" * 64, key="nsfv-test-key"):
    real = native.load_server

    def load(code):
        module = real(code)
        module.Engine = FakeEngine
        return module
    monkeypatch.setattr(native, "load_server", load)
    server, state = native.build(ROOT / "deploy" / "voice", model_dir=tmp_path, device="cpu", key=key, port=0,
                                 digest=digest)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.load()
    return server, state


def call(server, path, body=None, key="nsfv-test-key"):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(f"http://127.0.0.1:{server.server_port}{path}", headers=headers, method="POST" if body else "GET",
                                 data=json.dumps(body).encode() if body else None)
    try:
        with urllib.request.urlopen(req, timeout=10) as answer:
            return answer.status, dict(answer.headers), answer.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read()


def test_the_server_is_the_sparks_on_loopback_and_reports_the_loaded_files_digest(tmp_path, monkeypatch):
    server, state = serve(tmp_path, monkeypatch)
    try:
        assert server.server_address[0] == "127.0.0.1" and state.status == "ready"
        code, headers, body = call(server, "/health", key=None)
        assert code == 200 and json.loads(body)["status"] == "ready"
        assert headers["X-NSF-Loaded-Sha256"] == "d" * 64                              # X5
        assert call(server, "/v1/voices", key=None)[0] == 401                          # X2
        assert call(server, "/v1/voices", key="wrong")[0] == 401
        code, _, body = call(server, "/v1/voices")
        voices = json.loads(body)["voices"]
        tts = native.load_server(ROOT / "deploy" / "voice")
        assert voices == list(tts.VOICES) and len(voices) == 12                         # V4
        code, headers, wav = call(server, "/v1/audio/speech", {"input": "Hello there.", "voice": "af_heart"})
        assert code == 200 and wav[:4] == b"RIFF" and float(headers["X-Audio-Seconds"]) > 0   # V3
        assert "X-NSF-Loaded-Sha256" not in headers                                     # only /health says it
        assert call(server, "/v1/audio/speech", {"input": "x", "voice": "../../etc/passwd"})[0] == 400
    finally:
        server.shutdown()


def test_without_a_digest_health_carries_no_header(tmp_path, monkeypatch):
    server, _ = serve(tmp_path, monkeypatch, digest=None)
    try:
        assert "X-NSF-Loaded-Sha256" not in call(server, "/health", key=None)[1]
    finally:
        server.shutdown()


def test_only_a_loopback_address_is_bound(tmp_path):
    for host in ("0.0.0.0", "::", "192.168.1.5", ""):
        with pytest.raises(ValueError, match="loopback"):
            native.build(ROOT / "deploy" / "voice", model_dir=tmp_path, device="cpu", key="k", port=0, host=host)


def test_the_sparks_server_file_is_imported_not_copied_or_edited():
    source = (VOICE / "tts_native.py").read_text()
    assert "tts_server.py" in source and "class Engine" not in source and "class State" not in source
    assert "def synthesize" not in source and "KPipeline" not in source
    assert native.load_server(ROOT / "deploy" / "voice").__file__ == str(ROOT / "deploy" / "voice" / "tts_server.py")


# ---- the launcher -----------------------------------------------------------------------------------------------------

def config(tmp_path, **changes) -> dict:
    venv = tmp_path / "venv"
    (venv / "bin").mkdir(parents=True, exist_ok=True)
    python = venv / "bin" / "python"
    if not python.exists():
        python.symlink_to(sys.executable)
    (venv / "pyvenv.cfg").write_text(f"home = {Path(sys.executable).parent}\n")
    for name in ("model", "cache"):
        (tmp_path / name).mkdir(exist_ok=True)
    (tmp_path / "key").write_text("nsfv-x\n")
    out = {"format": 1, "venv": str(venv), "python": str(python), "model": str(tmp_path / "model"),
           "key_file": str(tmp_path / "key"), "cache": str(tmp_path / "cache"), "port": 18432, "device": "cpu",
           "cap_bytes": 4 * GIB, "pid_file": str(tmp_path / "run" / "neuroscifi.tts.pid"), "files": [], "threads": 4}
    out.update(changes)
    return out


def params(argv) -> dict:
    return dict(argv[k + 1].split("=", 1) for k, a in enumerate(argv) if a == "-D")


def test_the_server_runs_under_tts_sb_on_the_sparks_port_with_its_checked_files_digest(tmp_path):
    c = config(tmp_path)
    argv = launch.server_argv(c, "a" * 64, listen_fd=9)
    assert argv[:3] == ["/usr/bin/sandbox-exec", "-f", str(ROOT / "deploy" / "macos" / "sandbox" / "tts.sb")]
    p = params(argv)
    assert p["PORT"] == "18432" and p["METAL"] == "0" and p["KEY_FILE"] == os.path.realpath(c["key_file"])
    assert p["CODE"] == str(ROOT / "deploy" / "voice") and p["NATIVE"] == str(VOICE)
    inner = argv[argv.index(c["python"]):]
    assert inner[:4] == [c["python"], "-I", "-B", str(VOICE / "tts_native.py")]
    assert inner[inner.index("--device") + 1] == "cpu" and inner[inner.index("--port") + 1] == "18432"
    assert inner[inner.index("--loaded-digest") + 1] == "a" * 64 and inner[inner.index("--threads") + 1] == "4"
    assert inner[inner.index("--listen-fd") + 1] == "9"          # MS-26: the socket handed over; tts.sb binds none
    assert params(launch.server_argv(config(tmp_path, device="mps"), listen_fd=9))["METAL"] == "1"


def test_the_server_is_given_nothing_of_the_launchers_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET_THING", "x")
    env = launch.server_env(config(tmp_path))
    assert "SECRET_THING" not in env and env["HOME"] == str(tmp_path / "cache") and env["HF_HUB_OFFLINE"] == "1"
    assert env["PYTORCH_ENABLE_MPS_FALLBACK"] == "0"
    assert launch.server_env(config(tmp_path, device="mps"))["PYTORCH_ENABLE_MPS_FALLBACK"] == "1"


def test_the_settings_file_is_refused_when_it_is_not_this_launchers(tmp_path):
    path = tmp_path / "c.json"
    for text in ('{"format": 2}', "[]", json.dumps({"format": 1}), json.dumps({**config(tmp_path), "device": "cuda"})):
        path.write_text(text)
        with pytest.raises(SystemExit):
            launch.read_config(path)
    path.write_text(json.dumps(config(tmp_path)))
    assert launch.read_config(path)["config_file"] == str(path)


def test_a_damaged_file_keeps_the_server_from_starting_and_launchd_from_retrying(tmp_path):
    c = config(tmp_path, files=[{"path": "w.bin", "size": 1, "sha256": "0" * 64}])
    ran = []
    assert launch.serve(c, watch=lambda *a, **k: ran.append(a)) == 0 and not ran
    assert "is missing" in Path(c["pid_file"][:-4] + ".refused").read_text()


def test_a_runtime_that_would_open_the_key_or_the_cache_is_refused(tmp_path):
    c = config(tmp_path)
    bad = config(tmp_path, key_file=str(Path(launch.MEMORY.runtime_of(c["python"])) / "key"))
    assert launch.values(c)["RUNTIME"]
    with pytest.raises(SystemExit, match="key file"):
        launch.values(bad)


@pytest.mark.parametrize("outside,inside,verdict", [({"ok": True}, {"ok": True}, "works"),
                                                    ({"ok": True}, {"error": "x"}, "refused under the profile"),
                                                    ({"available": False}, {"available": False}, "cannot check")])
def test_the_metal_check_runs_outside_then_under_the_profile(tmp_path, outside, inside, verdict):
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, json.dumps(outside if len(calls) == 1 else inside) + "\n", "")
    out = launch.metal(config(tmp_path), run=run)
    assert out["verdict"] == verdict
    assert calls[0][:3] == [config(tmp_path)["python"], "-I", "-B"] and calls[1][0] == "/usr/bin/sandbox-exec"
    assert params(calls[1])["METAL"] == "1" and params(calls[1])["PORT"] == "18432"


# ---- the runner: the step, the settings, the agent, the venv --------------------------------------------------------------

@pytest.mark.parametrize("metal,device", [("works", "mps"), ("refused under the profile", "cpu"),
                                          ("cannot check", "cpu"), (None, "cpu")])
def test_the_device_follows_whether_apples_gpu_works_under_the_profile(metal, device):
    step, why = mac.choose(metal)
    assert step.device == device and why
    assert mac.choose("works", "cpu")[0].device == "cpu" and "NSF_VOICE_TTS_DEVICE=cpu" in mac.choose("works", "cpu")[1]
    assert mac.choose("cannot check", "mps")[0].device == "mps"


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


def runner(tmp_path, health=None):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return mac.TtsServer(provider(), repo=ROOT, supervision=FakeSupervision(home), health=health or (lambda port: True)), home


def where(tmp_path):
    return {"model": tmp_path / "kokoro", "key_file": tmp_path / "cfg" / "api_key", "files": []}


def metal_run(verdict, calls):
    def run(argv, timeout):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, json.dumps({"verdict": verdict}) + "\n", "")
    return run


def test_configure_writes_the_settings_and_the_agent_and_asks_about_the_gpu_once(tmp_path):
    r, home = runner(tmp_path)
    r.place("venv", home).mkdir(parents=True)
    r.marker(home).write_text("lock\n")
    calls = []
    got = r.configure(home, where(tmp_path), run=metal_run("works", calls), threads=6)
    assert got["step"].name == "gpu" and got["metal"] == "works" and len(calls) == 1
    assert calls[0][-3:] == ["metal", "--config", str(r.place("config", home))]
    settings = json.loads(r.place("config", home).read_text())
    assert settings["device"] == "mps" and settings["port"] == 18432 and settings["threads"] == 6
    assert settings["cap_bytes"] == 6 * GIB and settings["metal"]["venv"] == "lock"
    assert oct(r.place("config", home).stat().st_mode & 0o777) == "0o600"
    assert oct(Path(where(tmp_path)["key_file"]).stat().st_mode & 0o777) == "0o600"
    assert Path(where(tmp_path)["key_file"]).read_text().startswith("nsfv-")           # the voice key's shape
    installs = [c for c in r.supervision.calls if c[0] == "install"]
    assert [c[1] for c in installs] == ["tts"]
    assert installs[0][2] == [str(r.python(home)), "-I", "-S", str(VOICE / "tts_launch.py"), "server", "--config",
                              str(r.place("config", home))]
    assert installs[0][3] == {"listen": 18432}                  # MS-26: launchd binds 127.0.0.1:18432
    assert (home / "Library" / "LaunchAgents" / "neuroscifi.tts.plist").is_file()
    r.configure(home, where(tmp_path), run=metal_run("works", calls))
    assert len(calls) == 1                                       # the verdict is kept for the same venv
    r.marker(home).write_text("another lock\n")
    r.configure(home, where(tmp_path), run=metal_run("refused under the profile", calls))
    assert len(calls) == 2 and r.step(home)[0].name == "cpu"


def test_an_owners_device_skips_the_check_and_an_existing_key_is_kept(tmp_path):
    r, home = runner(tmp_path)
    key = where(tmp_path)["key_file"]
    key.parent.mkdir(parents=True)
    key.write_text("nsfv-already-there\n")
    calls = []
    got = r.configure(home, where(tmp_path), run=metal_run("works", calls), override="cpu")
    assert got["step"].name == "cpu" and not calls and key.read_text() == "nsfv-already-there\n"


def test_the_venv_is_made_with_uv_from_the_hashed_lock(tmp_path):
    r, home = runner(tmp_path)
    calls = []

    def run(argv, timeout):
        calls.append(argv)
        if argv[1] == "venv":
            Path(argv[-1], "bin").mkdir(parents=True)
            Path(argv[-1], "bin", "python").write_text("")
        return subprocess.CompletedProcess(argv, 0, "", "")
    assert r.runtime_missing(home) == mac.RUNTIME_DOWNLOAD
    assert r.install_runtime(home, run=run, which=lambda n: "/opt/uv") is None
    assert calls[0] == ["/opt/uv", "venv", "--quiet", "--allow-existing", "--managed-python", "-p", "3.12.16",
                        str(home / ".local" / "share" / "neuroscifi" / "venvs" / "tts")]
    assert calls[1][1:3] == ["pip", "sync"] and "--require-hashes" in calls[1] and calls[1][-1] == str(r.lock())
    assert "--only-binary" in calls[1] and "-r" not in calls[1]
    assert r.lock() == VOICE / "tts" / "requirements.lock"
    assert r.runtime_missing(home) == 0
    assert r.marker(home).read_text().split() == [hashlib.sha256(r.lock().read_bytes()).hexdigest(), "cpython-3.12.16"]


def test_the_state_reads_the_pid_the_health_and_a_refusal(tmp_path):
    r, home = runner(tmp_path)
    r.place("config", home).parent.mkdir(parents=True)
    r.place("config", home).write_text(json.dumps({"pid_file": str(tmp_path / "run" / "neuroscifi.tts.pid"), "port": 18432}))
    assert r.state(home) == {"server": "stopped", "ready": False, "refused": None, "started": None}
    r.supervision.states["neuroscifi.tts"] = "running"
    assert r.state(home)["ready"] is True
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "neuroscifi.tts.refused").write_text("a file is missing\n")
    assert r.state(home)["refused"] == "a file is missing"
    assert r.start(run=None)["ok"] and r.stop(run=None)["ok"]
    assert [c for c in r.supervision.calls if c[0] in ("start", "stop")] == [("start", "neuroscifi.tts"),
                                                                              ("stop", "neuroscifi.tts")]


def test_health_means_ready_not_merely_answering(tmp_path, monkeypatch):
    server, state = serve(tmp_path, monkeypatch)
    try:
        assert mac._health(server.server_port) is True
        state.status = "loading"
        assert mac._health(server.server_port) is False          # the Spark's 503 while loading
    finally:
        server.shutdown()


def test_the_runner_is_found_by_the_providers_adapter(tmp_path):
    from neuroscifi.machine.darwin.providers import FromData
    found = FromData(DATA).runner(provider(), repo=ROOT, home=tmp_path)
    assert isinstance(found, mac.TtsServer)


# ---- the workflow and the documents ----------------------------------------------------------------------------------

def test_the_tts_workflow_runs_actions_by_commit_and_never_homebrew():
    text = (ROOT / ".github" / "workflows" / "macos-tts.yml").read_text()
    uses = re.findall(r"^\s*- uses: (\S+)(.*)$", text, re.M)
    assert uses and all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref) and re.fullmatch(r" # v\d+\.\d+\.\d+", note)
                        for ref, note in uses), uses
    pin = re.search(r"^UV_PIN=(\S+)$", (ROOT / "scripts" / "install" / "install.sh").read_text(), re.M).group(1)
    assert f'version: "{pin}"' in text
    assert not re.search(r"\bbrew (install|upgrade)", text) and "tts_ci.py" in text and "mac-tts" in text


def test_the_document_covers_the_studio_beta_sandbox_espeak_and_port():
    flat = " ".join((ROOT / "docs" / "platform" / "MACOS_TTS.md").read_text().split())
    for needle in ("espeakng-loader 0.2.4", "no Homebrew", "127.0.0.1:18432", "not behind the front", "X1",
                   "**Beta for Mac Studio**", "`iokit-get-properties` unfiltered", "runs some steps on the processor", "cannot run here: needs Homebrew (D2)"):
        assert needle in flat, needle
    assert " equal to the Spark" not in flat and "same speed" not in flat


# ---- review of fe6abc0a: the cache folder, the Host, the connections, the key ------------------------------------------

def _raw(port, host, path="/health"):
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.putrequest("GET", path, skip_host=True)
    if host is not None:
        conn.putheader("Host", host)
    conn.endheaders()
    answer = conn.getresponse()
    return answer.status


def test_a_request_naming_another_host_gets_nothing_not_even_health(tmp_path, monkeypatch):
    server, _ = serve(tmp_path, monkeypatch)
    try:
        port = server.server_port
        for ok in (f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"):
            assert _raw(port, ok) == 200, ok
        for bad in ("evil.example", f"evil.example:{port}", "127.0.0.1", f"127.0.0.1:{port + 1}", None):
            assert _raw(port, bad) == 400, bad
    finally:
        server.shutdown()


def test_connections_are_bounded_and_a_slot_is_given_back(tmp_path, monkeypatch):
    import socket
    monkeypatch.setattr(native, "MAX_CONNECTIONS", 1)
    server, _ = serve(tmp_path, monkeypatch)
    try:
        port = server.server_port
        holder = socket.create_connection(("127.0.0.1", port))          # takes the one slot, says nothing
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=5) as extra:
                try:
                    extra.sendall(b"GET /health HTTP/1.0\r\nHost: 127.0.0.1:%d\r\n\r\n" % port)
                    assert extra.recv(100) == b""  # closed unanswered
                except ConnectionResetError:
                    pass  # macOS can reset a connection closed with unread request bytes.
        finally:
            holder.close()
        for _ in range(50):                                            # the slot comes back when the holder is gone
            try:
                if _raw(port, f"127.0.0.1:{port}") == 200:
                    break
            except OSError:
                pass
            import time
            time.sleep(0.2)
        else:
            raise AssertionError("the slot was never given back")
    finally:
        server.shutdown()


def test_the_key_is_read_with_the_fronts_checks(tmp_path):
    front = _module(ROOT / "deploy" / "macos" / "front.py", "nsf_front")
    good = tmp_path / "good"
    good.write_text("nsfv-abc\n")
    good.chmod(0o600)
    loose = tmp_path / "loose"
    loose.write_text("nsfv-abc\n")
    loose.chmod(0o644)
    empty = tmp_path / "empty"
    empty.write_text("\n")
    empty.chmod(0o600)
    odd = tmp_path / "odd"
    odd.write_bytes(b"nsfv abc\x01\n")
    odd.chmod(0o600)
    link = tmp_path / "link"
    link.symlink_to(good)
    folder = tmp_path / "dir"
    folder.mkdir()
    assert native.read_key(good) == "nsfv-abc" == front.read_key(good).decode()
    for bad in (loose, empty, odd, link, folder, tmp_path / "missing"):
        with pytest.raises(native.Refused):
            native.read_key(bad)
        with pytest.raises(front.Refused):
            front.read_key(bad)


@pytest.mark.parametrize("module", [launch.MEMORY, launch])
def test_a_cache_folder_that_is_a_link_or_not_a_folder_is_refused_and_a_good_one_made_0700(tmp_path, module):
    cache = tmp_path / "c"
    c = {"cache": str(cache)}
    module.cache_folder(c) if module is launch.MEMORY else launch.MEMORY.cache_folder(c)        # created
    assert oct(cache.stat().st_mode & 0o777) == "0o700"
    cache.chmod(0o755)
    launch.MEMORY.cache_folder(c)
    assert oct(cache.stat().st_mode & 0o777) == "0o700"
    cache.rmdir()
    cache.symlink_to(tmp_path)                                         # the attack: a link to a folder above
    with pytest.raises(SystemExit, match="not a folder of this account"):
        launch.MEMORY.cache_folder(c)
    cache.unlink()
    cache.write_text("x")
    with pytest.raises(SystemExit, match="not a folder of this account"):
        launch.MEMORY.cache_folder(c)


def test_the_launchers_refuse_a_linked_cache_before_any_profile_is_made(tmp_path):
    c = config(tmp_path)
    cache = Path(c["cache"])
    cache.rmdir()
    cache.symlink_to(tmp_path)
    ran = []
    with pytest.raises(SystemExit):
        launch.serve(c, watch=lambda *a, **k: ran.append(a))
    with pytest.raises(SystemExit):
        launch.metal(c, run=lambda *a, **k: ran.append(a))
    assert not ran
    import test_macos_memory as memory_tests          # the memory launcher: the same check
    m = memory_tests.config(tmp_path / "m")
    Path(m["cache"]).rmdir()
    Path(m["cache"]).symlink_to(tmp_path)
    with pytest.raises(SystemExit):
        memory_tests.launch.serve(m, watch=lambda *a, **k: ran.append(a))
    assert not ran


@pytest.mark.parametrize("name", ["tts.sb", "memory.sb"])
def test_the_profile_never_lets_the_server_write_its_cache_folder_itself(name):
    text = (ROOT / "deploy" / "macos" / "sandbox" / name).read_text()
    assert '(require-all (subpath (param "CACHE")) (require-not (literal (param "CACHE"))))' in text
    assert '(allow file-write* (subpath (param "CACHE"))' not in text
    probe = (ROOT / "deploy" / "macos" / "sandbox_probe.py").read_text()
    assert probe.count('"id": "replace-cache"') == 4 and "replace_folder" in probe


def test_the_executable_mapping_of_tts_is_its_temporary_folder_only():
    text = (ROOT / "deploy" / "macos" / "sandbox" / "tts.sb").read_text()
    assert '(subpath (string-append (param "CACHE") "/tmp"))' in text
    assert '(subpath (param "VENV")) (subpath (param "CACHE")))' not in text


# ---- review of 30a7f557: a socket's name is never resolved, and what is not a socket is removed ------------------------

def test_a_socket_path_is_resolved_up_to_its_folder_and_never_through_a_link_at_its_name(tmp_path):
    contain = _module(ROOT / "deploy" / "macos" / "contain.py", "nsf_contain_socket")
    real = tmp_path / "real"
    real.mkdir()
    via = tmp_path / "via"
    via.symlink_to(real)                                   # a linked folder above: resolved, as every path is
    target = tmp_path / "docker.sock"
    target.write_text("")
    (real / "embed.sock").symlink_to(target)               # the swap: a link at the socket's own name
    assert contain._value("EMBED_SOCKET", via / "embed.sock") == os.path.realpath(real) + "/embed.sock"
    assert contain._value("SOCKET", real / "x.sock") == os.path.realpath(real) + "/x.sock"
    assert contain._value("CACHE", real / "embed.sock") == os.path.realpath(target)   # other keys: resolved whole
    values = {k: str(tmp_path / k.lower()) for k in contain.declared("memory") if k not in contain.DERIVED}
    values["EMBED_SOCKET"], values["METAL"] = str(via / "embed.sock"), "0"
    argv = contain.contain([sys.executable, "-c", "pass"], "memory", values)
    assert f"EMBED_SOCKET={os.path.realpath(real)}/embed.sock" in argv


def test_the_memory_launcher_removes_a_link_or_file_at_a_socket_name_before_any_profile(tmp_path):
    memory_tests = __import__("test_macos_memory")
    c = memory_tests.config(tmp_path)
    folder = Path(c["sockets"])
    folder.mkdir(mode=0o700, exist_ok=True)
    docker = tmp_path / "docker.sock"
    docker.write_text("")
    (folder / "embed.sock").symlink_to(docker)
    (folder / "rerank.sock").write_text("a file")
    memory_tests.launch.clear_sockets(c)
    assert not (folder / "embed.sock").is_symlink() and not (folder / "rerank.sock").exists() and docker.exists()
    import socket as _socket
    with _socket.socket(_socket.AF_UNIX) as s:
        s.bind(str(folder / "embed.sock"))
        memory_tests.launch.clear_sockets(c)
        assert (folder / "embed.sock").exists()            # a real socket is left to the server
    assert docker.exists()


def test_the_memory_launchers_metal_check_refuses_a_linked_cache(tmp_path):
    memory_tests = __import__("test_macos_memory")
    c = memory_tests.config(tmp_path)
    Path(c["cache"]).rmdir()
    Path(c["cache"]).symlink_to(tmp_path)
    with pytest.raises(SystemExit):
        memory_tests.launch.metal(c, run=lambda *a, **k: pytest.fail("a profile was made"))


def test_the_memory_launchers_clear_the_sockets_before_the_profile_is_made(tmp_path, monkeypatch):
    memory_tests = __import__("test_macos_memory")
    m = memory_tests.launch
    c = dict(memory_tests.config(tmp_path), files={"embed": [], "rerank": []})
    order = []
    monkeypatch.setattr(m, "clear_sockets", lambda config: order.append("clear"))
    monkeypatch.setattr(m, "server_argv", lambda *a, **k: order.append("profile") or ["x"])
    monkeypatch.setattr(m, "forward_argv", lambda *a, **k: order.append("profile") or ["x"])
    monkeypatch.setattr(m, "listen_socket", lambda name, port, take=None: order.append("socket") or
                        os.open(os.devnull, os.O_RDONLY))

    def supervise(*a, pass_fds=(), **k):
        for fd in pass_fds:
            os.close(fd)
        return order.append("run") or 0
    monkeypatch.setattr(m, "supervise", supervise)
    m.serve(c)
    m.forward(c)
    assert order == ["clear", "profile", "run", "clear", "socket", "socket", "profile", "run"]


# ---- the two units of voice on a Mac: speech recognition (MS-21) and speech synthesis (this package) ------------------

@pytest.fixture
def two_units(tmp_path, monkeypatch):
    from neuroscifi import machine, stack
    from neuroscifi.machine import select
    from neuroscifi.machine.darwin import asr
    from neuroscifi.machine.darwin.providers import FromData
    from neuroscifi.stack import native_voice, services
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("NSF_VOICE_KEY_FILE", raising=False)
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
        yield host, stack, native_voice, asr


def place_units(host, asr, *, speech=True, recognition=True):
    home = host._home()
    from neuroscifi.stack import services
    if recognition:
        asr_provider = common.read(DATA)["voice"][0]
        venv = home / ".local" / "share" / "neuroscifi" / "venvs" / "asr"
        (venv / "server").mkdir(parents=True)
        (venv / "server" / "whisper-server").write_text("program")
        (venv / ".neuroscifi-asr").write_text(asr.AsrServer(asr_provider, repo=ROOT).mark() + "\n")
        item = weights.catalog()["whisper-large-v3-turbo-ggml"]["files"][0]
        path = services.weights_dir("whisper-large-v3-turbo-ggml", host) / item["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as fh:
            fh.truncate(item["size"])
    if speech:
        srv = mac.TtsServer(provider(), repo=ROOT)
        python = srv.python(home)
        python.parent.mkdir(parents=True)
        python.write_text("")
        srv.marker(home).write_text(srv.mark() + "\n")
        for item in weights.catalog()["kokoro-82m"]["files"]:
            path = services.weights_dir("kokoro-82m", host) / item["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "wb") as fh:
                fh.truncate(item["size"])


def test_voice_on_a_mac_is_two_units_and_says_what_each_still_needs(two_units):
    host, stack, native_voice, asr = two_units
    now = stack.status("voice", host)
    assert now["state"] == "not_installed" and now["provider"] == "whisper-cpp-asr"
    assert now["units"] == {"asr": "not_installed", "tts": "not_installed"}
    assert now["missing"]["weights"] == ["kokoro-82m", "whisper-large-v3-turbo-ggml"]
    assert now["missing"]["images"] == [native_voice.RUNTIME, "the speech synthesis server's Python packages"]
    assert now["missing"]["image_bytes"] == asr.RUNTIME_DOWNLOAD + mac.RUNTIME_DOWNLOAD
    assert "speech recognition needs" in now["detail"] and "speech synthesis needs" in now["detail"]
    found = stack.lacking("voice", host)
    assert sorted(found["weights"]) == ["kokoro-82m", "whisper-large-v3-turbo-ggml"] and len(found["images"]) == 2
    assert stack.preflight("voice", host)["ok"]
    assert stack.ensure("voice", host)["status"] == "needs attention"                  # not without the owner's yes
    from neuroscifi.stack import services
    assert services._folders("voice", host) == ["whisper-large-v3-turbo-ggml", "kokoro-82m"]


def test_a_mac_with_speech_recognition_only_still_needs_speech_synthesis_and_says_so(two_units):
    host, stack, native_voice, asr = two_units
    place_units(host, asr, speech=False)
    now = stack.status("voice", host)
    assert now["state"] == "not_installed" and now["units"] == {"asr": "stopped", "tts": "not_installed"}
    assert now["missing"]["weights"] == ["kokoro-82m"] and "speech synthesis needs" in now["detail"]
    assert "speech recognition needs" not in now["detail"]


def test_both_units_are_started_and_stopped_together_through_launchd_and_both_answer_before_ready(two_units,
                                                                                                    monkeypatch):
    host, stack, native_voice, asr = two_units
    place_units(host, asr)
    running = {"on": False}
    monkeypatch.setattr(asr._launchd.Launchd, "state", lambda self, name, alive=None, home=None:
                        "running" if running["on"] else "stopped")
    answers = {"asr": True, "tts": False}
    monkeypatch.setattr(asr, "_health", lambda port: answers["asr"])
    monkeypatch.setattr(mac, "_health", lambda port: answers["tts"])
    asked = []
    monkeypatch.setattr(native_voice, "contract_rows", lambda with_tts=False: (asked.append(with_tts) or
                        {"code": 0, "rows": {"V1": "pass", "tts.V3": "pass"}, "said": "its contract rows pass"}))
    monkeypatch.setattr(mac.TtsServer, "check_metal", lambda self, home, path, *, run: {"verdict": "cannot check"})
    assert stack.status("voice", host)["units"] == {"asr": "stopped", "tts": "stopped"}
    real_sleep = host.sleep
    host.sleep = lambda s: (running.update(on=True), answers.update(tts=True))
    got = stack.ensure("voice", host, consent=True)
    host.sleep = real_sleep
    assert got["status"] == "done" and asked == [True], got
    plists = sorted(a[-1].rsplit("/", 1)[-1] for a in host.calls if a[:2] == ["launchctl", "bootstrap"])
    assert plists == ["neuroscifi.asr-front.plist", "neuroscifi.asr.plist", "neuroscifi.tts.plist"]
    config = json.loads(mac.TtsServer(provider(), repo=ROOT).place("config", host._home()).read_text())
    assert config["port"] == 18432 and config["device"] == "cpu"
    answers["tts"] = False                                  # one unit that does not answer is not "ready"
    now = stack.status("voice", host)
    assert now["state"] != "ready" and now["units"]["tts"] != "ready" and now["units"]["asr"] == "ready"
    answers["tts"] = True
    now = stack.status("voice", host)
    assert now["state"] == "ready" and "speech recognition runs and answers" in now["detail"]
    assert "speech synthesis runs and answers" in now["detail"]
    stopped = stack.stop("voice", host)
    booted = sorted(a[-1].rsplit("/", 1)[-1] for a in host.calls if "bootout" in a)
    assert stopped["status"] == "done" and sorted(booted) == ["neuroscifi.asr", "neuroscifi.asr-front", "neuroscifi.tts"]


def test_the_contract_rows_of_voice_on_a_mac_ask_for_speech_synthesis_only_when_it_runs(monkeypatch):
    from neuroscifi.stack import contract, native_voice
    seen = {}

    def probe(services, only):
        seen["only"] = only
        return {"services": [{"results": [
            {"endpoint": "asr", "row": "V1", "status": "pass", "required": True}, {"endpoint": "tts", "row": "V3", "status": "pass", "required": True},
            {"endpoint": "tts", "row": "X1", "status": "pass", "required": True}]}]}
    monkeypatch.setattr(contract, "probe", probe)
    alone = native_voice.contract_rows()
    assert alone["rows"] == {"V1": "pass"} and "V3" not in seen["only"]
    both = native_voice.contract_rows(True)
    assert both["rows"] == {"V1": "pass", "tts.V3": "pass", "tts.X1": "pass"} and "V3" in seen["only"]
