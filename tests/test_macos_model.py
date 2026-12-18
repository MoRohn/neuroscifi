"""The local model on a Mac (packages MS-24t, MS-24b, MS-23), on Linux with fakes: the provider's data and D6, the pins
(llama.cpp's source archive, CMake, the conversion's environment, Qwen's BF16 weights, the tiny model), the converted
entry and its local record (D3's default), the launcher's settings, checks and argv (deploy/macos/model/
llama_cpp_launch.py, model.sb), the build, the conversion and the agents (machine/darwin/model.py), the services path
without containers for `model` (stack/native_model.py), setup asking this Mac's own model first, the probe's
random-weights requests, the tokenizer identity checks, and the Spark's own path unchanged.

What only a Mac shows: sandbox-exec and launchd running these argv, the Metal build and Apple's GPU under model.sb, the
real conversion and its file's sha256, and the speed. The macos-model workflow runs the tiny model on GitHub's runner
(processor only)."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess

import pytest

from neuroscifi import machine, stack
from neuroscifi.machine import providers as common, select
from neuroscifi.machine.darwin import model
from neuroscifi.machine.darwin.providers import FromData
from neuroscifi.stack import contract, native, native_model, services, weights
from neuroscifi.stack.contract import client, cross, render
from neuroscifi.stack.contract import model as rows_model

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "deploy" / "macos" / "providers.json"
FOLDER = ROOT / "deploy" / "macos" / "model"
GIB = 1 << 30
Q8, BF16 = model.WEIGHTS, model.SOURCE_ENTRY


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


launch = _module("nsf_llama_launch", FOLDER / "llama_cpp_launch.py")
identity = _module("nsf_tokenizer_identity", ROOT / "scripts" / "weights" / "tokenizer_identity.py")


def provider():
    return common.read(DATA)["model"][0]


# ---- the provider's data, D6 and the pins ----------------------------------------------------------------------------

def test_llama_cpp_is_built_first_and_vllm_metal_is_the_second_choice():
    first, second = common.read(DATA)["model"]
    assert first.id == "llama-cpp" and first.built and first.package == "MS-24b" and not first.containers
    assert first.min_memory_gb == 96 and first.memory_decision == "D6" and first.accelerator == "metal"
    assert second.id == "vllm-metal" and second.built and second.package == "MS-24a"   # chosen at setup only (D23)
    said = " ".join((first.runtime, *first.limitations, *(n.what for n in first.prerequisites)))
    assert "not the DGX Spark's FP8 file" in said and "not measured against the Spark's" in said
    assert "tensor identity to an independent conversion: not checked" in said and "D3" in said
    assert "Beta for Mac Studio" in said and "NSF_LLAMA_METAL=0" in said
    assert "95 GB of free disk at the peak" in said and "61 GB" in said and "1 to 3 hours" in said
    assert not re.search(r"\b(equal to|same as the Spark|as fast as|as accurate as)\b", said)
    assert all(n.pinned for n in first.prerequisites[1:]) and not any(n.admin for n in first.prerequisites)
    assert "Homebrew" not in said


@pytest.mark.parametrize("gib, ok", [(36, False), (64, False), (95, False), (96, True), (192, True)])
def test_d6_gives_the_local_model_only_to_a_mac_with_96_gib_or_more_and_says_why(gib, ok):
    found = FromData(DATA, memory=lambda: gib * GIB).availability("model", label="the local model")
    assert found.ok is ok
    if not ok:
        assert f"has {gib} GiB of memory" in found.detail and "at least 96 GiB (decision D6)" in found.detail


def test_every_install_is_a_plain_path_and_the_roles_are_the_removals():
    p = provider()
    assert {i["role"] for i in p.installs} == {"agent", "log", "venv", "convert", "cache", "sockets", "config", "pid",
                                               "key", "weights"}
    for item in p.installs:
        assert item["path"].startswith("~/") and not re.search(r"[*?\[\]{}]", item["path"]), item
    assert len(p.installs) == len({i["path"] for i in p.installs})
    assert sorted(i["path"] for i in p.installs if i["role"] == "weights") == [
        f"~/.local/share/neuroscifi/models/{BF16}", f"~/.local/share/neuroscifi/models/{Q8}"]
    record = weights.record_path(Q8)          # with the settings: the removal's "config" entry covers it (kept by default)
    assert str(record).endswith(f".config/neuroscifi/inference/{Q8}.conversion.json")


def test_the_source_archive_cmake_and_the_conversions_environment_are_pinned_by_sha256():
    source = json.loads((FOLDER / "source.json").read_text())
    assert source["version"] == "v1.1.1" and re.fullmatch(r"[0-9a-f]{64}", source["sha256"])
    assert source["url"] == f"https://github.com/ggml-org/llama.cpp/archive/refs/tags/{source['version']}.tar.gz"
    assert source["top"] == "llama.cpp-1.1.1" and source["program"] == "llama-server"
    assert source["converter"] == "convert_hf_to_gguf.py"
    off = {"-DGGML_OPENMP_FETCH=OFF", "-DGGML_CPU_KLEIDIAI=OFF", "-DLLAMA_USE_PREBUILT_UI=OFF", "-DLLAMA_CONNECT=OFF",
           "-DLLAMA_LLGUIDANCE=OFF", "-DLLAMA_SUBPROCESS=OFF", "-DFETCHCONTENT_FULLY_DISCONNECTED=ON",
           "-DLLAMA_BUILD_UI=OFF", "-DLLAMA_OPENSSL=OFF"}
    assert off <= set(source["cmake_args"])                    # nothing is fetched while it builds; no web app, no TLS
    assert source["metal_args"] == ["-DGGML_METAL=ON", "-DGGML_METAL_EMBED_LIBRARY=ON"]
    assert source["cpu_args"] == ["-DGGML_METAL=OFF"]
    assert re.search(r"^cmake==4\.5\.1 \\\n    --hash=sha256:[0-9a-f]{64}$", (FOLDER / "requirements.lock").read_text(),
                     re.M)
    for lock in ("requirements.lock", "requirements-linux.lock"):
        text = (FOLDER / "convert" / lock).read_text()
        pins = re.findall(r"^([a-z0-9_.-]+)==(\S+) \\$", text, re.M)
        assert dict(pins)["torch"].startswith("2.11.0") and dict(pins)["transformers"] == "4.57.6"
        assert dict(pins)["numpy"] == "2.2.6" and "--hash=sha256:" in text
        blocks = re.split(r"\n(?=[a-z0-9_.-]+==)", text.split("\n\n", 1)[-1])
        assert all("--hash=sha256:" in b for b in blocks if "==" in b)


def test_the_bf16_source_is_pinned_file_by_file_and_the_q8_file_is_made_here_never_downloaded():
    catalog = weights.catalog()
    src, made = catalog[BF16], catalog[Q8]
    assert src["repo"] == made["repo"] == "Qwen/Qwen3-30B-A3B-Instruct-2507"
    assert src["revision"] == made["revision"] and re.fullmatch(r"[0-9a-f]{40}", src["revision"])
    assert src["only"] == "macos-source" and made["only"] == "macos"
    assert sum(f["size"] for f in src["files"]) == 61_084_184_080 and len(src["files"]) == 25
    assert all(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) for f in src["files"])
    recipe = made["converted"]
    assert recipe["from"] == BF16 and recipe["outtype"] == "q8_0" and recipe["version"] == "v1.1.1"
    assert recipe["source_sha256"] == json.loads((FOLDER / "source.json").read_text())["sha256"]
    assert recipe["environment_sha256"] == hashlib.sha256((FOLDER / "convert" / "requirements.lock").read_bytes()) \
        .hexdigest()
    assert recipe["reference"] is None and made["files"] == []              # D3's default: nothing pinned yet
    assert "tensor identity to an independent conversion: not checked" in recipe["reference_note"]
    with pytest.raises(weights.WeightsError):
        weights.download(Q8, base=Path("/nonexistent"))


def test_the_spark_never_reads_the_macs_model_entries():
    assert weights.folders("model") == ["qwen3-30b-a3b-instruct-2507-fp8"]
    assert Q8 not in weights.folders("model") and BF16 not in weights.folders("model")
    with machine.use(select.build("linux")):
        host = services.Host(home=Path("/nonexistent"), models=Path("/nonexistent/m"))
        assert native.runner("model", host) is None
        assert contract._provided_entries() == {}


# ---- the converted file: the converter's command and the local record -------------------------------------------------

def test_the_converters_command_reads_the_pinned_recipe_and_refuses_a_folder_of_another_name(tmp_path):
    argv = weights.conversion_argv(Q8, python="/v/bin/python", converter="/s/convert_hf_to_gguf.py",
                                   source=tmp_path / BF16, out=tmp_path / "o.gguf.part")
    assert argv[:4] == ["/v/bin/python", "-E", "-s", "/s/convert_hf_to_gguf.py"]
    assert argv[argv.index("--outtype") + 1] == "q8_0"
    assert argv[argv.index("--model-name") + 1] == "Qwen3-30B-A3B-Instruct-2507"
    with pytest.raises(ValueError, match="must be named"):
        weights.conversion_argv(Q8, python="p", converter="c", source=tmp_path / "other", out="o")
    with pytest.raises(ValueError):
        weights.conversion_argv(BF16, python="p", converter="c", source=tmp_path / BF16, out="o")


def test_the_first_conversion_is_recorded_and_a_later_one_must_match_it(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    made = tmp_path / "a.gguf"
    made.write_bytes(b"first")
    assert weights.recorded(Q8) is None and weights.files_of(Q8) == []
    first = weights.check_converted(Q8, made)
    assert first["ok"] and not first["pinned"] and "first conversion" in first["detail"]
    weights.record(Q8, first)
    assert oct(weights.record_path(Q8).stat().st_mode & 0o777) == "0o600"
    assert weights.files_of(Q8) == [{"path": f"{Q8}.gguf", "size": 5,
                                     "sha256": hashlib.sha256(b"first").hexdigest()}]
    again = weights.check_converted(Q8, made, first=weights.recorded(Q8))
    assert again["ok"]
    made.write_bytes(b"other")
    other = weights.check_converted(Q8, made, first=weights.recorded(Q8))
    assert not other["ok"] and "differs from the one this computer's first conversion made" in other["detail"]
    weights.record_path(Q8).write_text(json.dumps({"path": "x.gguf", "size": 5, "sha256": "0" * 64}))
    assert weights.recorded(Q8) is None                                   # a record of another file is no record


def test_a_pinned_reference_decides_alone_once_the_catalog_has_one(tmp_path, monkeypatch):
    made = tmp_path / "a.gguf"
    made.write_bytes(b"ref")
    pin = {"path": f"{Q8}.gguf", "size": 3, "sha256": hashlib.sha256(b"ref").hexdigest()}
    real = weights.catalog()
    monkeypatch.setattr(weights, "catalog", lambda: {**real, Q8: {**real[Q8], "files": [pin]}})
    assert weights.reference(Q8) == pin and weights.files_of(Q8) == [pin]
    assert weights.check_converted(Q8, made, first={"size": 9, "sha256": "f" * 64})["ok"]
    made.write_bytes(b"rex")
    assert not weights.check_converted(Q8, made)["ok"]


def test_the_converted_file_is_missing_until_it_is_made_and_recorded(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    base = tmp_path / "m"
    lack = weights.missing(Q8, base=base)
    assert lack == [{"path": f"{Q8}.gguf", "size": weights.converted(Q8)["expected_bytes"], "sha256": None,
                     "have": 0}]
    base.mkdir()
    (base / f"{Q8}.gguf").write_bytes(b"abc")
    assert weights.missing(Q8, base=base)                                # a file there without a record: not trusted
    weights.record(Q8, {"size": 3, "sha256": hashlib.sha256(b"abc").hexdigest()})
    assert weights.missing(Q8, base=base) == [] and weights.unverified(Q8, base=base) == 3
    assert weights.verify(Q8, base=base)["bad"] == []


# ---- the launcher -----------------------------------------------------------------------------------------------------

def settings(tmp_path, **over):
    base = {"format": 1, "service": "model", "venv": str(tmp_path / "venv"),
            "python": str(tmp_path / "venv" / "bin" / "python"),
            "server": str(tmp_path / "venv" / "server" / "llama-server"), "model": str(tmp_path / "m"),
            "file": f"{Q8}.gguf", "key_file": str(tmp_path / "cfg" / "api_key"), "cache": str(tmp_path / "cache"),
            "sockets": str(tmp_path / "s"), "port": 8811, "served_name": "qwen3-30b-a3b-instruct-2507-q8_0",
            "threads": 8, "ctx": 4 * 32768, "slots": 4, "max_len": 32768, "metal": True, "cap_bytes": 60 * GIB,
            "front_cap_bytes": 256 << 20,
            "pid_files": {"server": str(tmp_path / "run" / "neuroscifi.model.pid"),
                          "front": str(tmp_path / "run" / "neuroscifi.model-front.pid")},
            "files": [{"path": f"{Q8}.gguf", "size": 3, "sha256": hashlib.sha256(b"abc").hexdigest()}],
            "config_file": str(tmp_path / "mac.json")}
    return {**base, **over}


@pytest.mark.parametrize("metal", [True, False])
def test_the_server_runs_under_model_sb_on_its_socket_with_the_sparks_kv_figures(tmp_path, metal):
    argv = launch.server_argv(settings(tmp_path, metal=metal))
    assert argv[:2] == ["/usr/bin/sandbox-exec", "-f"] and argv[2].endswith("deploy/macos/sandbox/model.sb")
    program = argv.index(os.path.realpath(tmp_path / "venv" / "server" / "llama-server"))
    params = dict(a.split("=", 1) for a in argv[3:program] if "=" in a)
    assert set(params) == {"PROGRAM", "LAUNCH", "RUNTIME", "CODE", "MODELS", "CACHE", "LOGS", "SOCKET", "METAL"}
    assert params["METAL"] == ("1" if metal else "0") and params["LOGS"] == params["CACHE"]
    assert params["SOCKET"] == os.path.realpath(tmp_path / "s") + "/model.sock"
    rest = argv[program + 1:]
    value = {k: rest[rest.index(k) + 1] for k in ("-m", "--host", "--alias", "-c", "-np", "-ngl", "-fit", "-cram")}
    assert value == {"-m": str(tmp_path / "m" / f"{Q8}.gguf"), "--host": params["SOCKET"],
                     "--alias": "qwen3-30b-a3b-instruct-2507-q8_0", "-c": "131072", "-np": "4",
                     "-ngl": "999" if metal else "0", "-fit": "off", "-cram": "0"}
    assert {"--jinja", "--no-webui", "--no-slots", "--offline", "--no-kv-unified"} <= set(rest)
    assert not {"--port", "--api-key", "--api-key-file", "--metrics", "--webui", "--tools"} & set(rest)


def test_the_kv_plan_gives_each_request_its_own_max_len_from_the_sparks_bytes():
    assert model.kv_plan(13958643712, 32768, 8, 98304) == {"ctx": 131072, "slots": 4, "max_len": 32768}
    assert model.kv_plan(10 ** 12, 32768, 8, 98304) == {"ctx": 8 * 32768, "slots": 8, "max_len": 32768}
    with pytest.raises(ValueError, match="less than one request"):
        model.kv_plan(10 ** 6, 32768, 8, 98304)


def test_the_settings_file_is_refused_when_it_is_not_this_launchers_or_does_not_add_up(tmp_path):
    path = tmp_path / "c.json"
    for data, word in (({"format": 1, "service": "asr"}, "not this launcher's settings"),
                       ({"format": 1, "service": "model"}, "has no 'venv'"),
                       (settings(tmp_path, ctx=5), "ctx is not slots times max_len"),
                       (settings(tmp_path, slots=0), "positive whole number"),
                       (settings(tmp_path, files=[]), "no one checked line")):
        path.write_text(json.dumps(data))
        with pytest.raises(SystemExit, match=word):
            launch.read_config(path)
    path.write_text(json.dumps(settings(tmp_path)))
    assert launch.read_config(path)["config_file"] == str(path)


def test_the_server_is_given_nothing_of_the_launchers_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("LLAMA_ARG_HOST", "0.0.0.0")
    monkeypatch.setenv("LLAMA_ARG_PORT", "80")
    env = launch.server_env(settings(tmp_path))
    assert set(env) == {"PATH", "HOME", "TMPDIR"} and env["HOME"] == str(tmp_path / "cache")


def test_the_front_carries_the_checked_lines_digest_and_the_slots(tmp_path):
    runtime = tmp_path / "py" / "install"
    (runtime / "bin").mkdir(parents=True)
    (runtime / "bin" / "python3.12").write_text("")
    (tmp_path / "venv" / "bin").mkdir(parents=True)
    os.symlink(runtime / "bin" / "python3.12", tmp_path / "venv" / "bin" / "python")
    (tmp_path / "venv" / "pyvenv.cfg").write_text(f"home = {runtime / 'bin'}\n")
    config = settings(tmp_path)
    digest = launch.base.catalog_digest(config["files"])
    assert digest == client.catalog_digest({"files": config["files"]})              # what X5 compares
    argv = launch.front_argv(config, digest, 5)
    assert argv[2].endswith("deploy/macos/sandbox/front.sb")
    rest = argv[argv.index(os.path.realpath(runtime / "bin" / "python3.12")) + 1:]
    assert rest[rest.index("--kind") + 1] == "model" and rest[rest.index("--port") + 1] == "8811"
    assert rest[rest.index("--loaded-sha256") + 1] == digest and rest[rest.index("--slots") + 1] == "4"
    assert rest[rest.index("--upstream") + 1] == f"unix:{os.path.realpath(tmp_path / 's')}/model.sock"
    assert rest[rest.index("--listen-fd") + 1] == "5"          # MS-26: the socket launchd bound, handed over


def test_a_file_that_is_not_the_recorded_one_keeps_the_server_from_starting_and_launchd_from_retrying(tmp_path):
    (tmp_path / "m").mkdir()
    (tmp_path / "m" / f"{Q8}.gguf").write_bytes(b"abd")
    config = settings(tmp_path)
    assert launch.serve(config) == 0
    assert "does not match" in Path(launch.refused_file(config)).read_text()
    assert not (tmp_path / "s").exists()


@pytest.mark.parametrize("make", ["link", "file"])
def test_a_cache_folder_swapped_for_a_link_or_a_file_is_refused(tmp_path, make):
    (tmp_path / "home").mkdir()
    if make == "link":
        (tmp_path / "cache").symlink_to(tmp_path / "home")
    else:
        (tmp_path / "cache").write_text("x")
    with pytest.raises(SystemExit, match="not a plain folder of this account"):
        launch.cache_folder(settings(tmp_path))


def test_a_good_file_starts_the_server_under_the_watchdog_with_its_cap(tmp_path):
    (tmp_path / "m").mkdir()
    (tmp_path / "m" / f"{Q8}.gguf").write_bytes(b"abc")
    seen = {}

    def supervise(argv, env, cap, pid_file, what, *, watch=None):
        seen.update(cap=cap, what=what, env=env)
        return 0
    launch.base.supervise, original = supervise, launch.base.supervise
    try:
        assert launch.serve(settings(tmp_path)) == 0
    finally:
        launch.base.supervise = original
    assert seen["what"] == "server" and seen["cap"] == 60 * GIB and set(seen["env"]) == {"PATH", "HOME", "TMPDIR"}


def test_model_sb_grants_contents_only_no_network_but_its_socket_and_the_gpu_only_with_metal_on():
    text = (ROOT / "deploy" / "macos" / "sandbox" / "model.sb").read_text()
    for name in ("CACHE", "LOGS"):
        assert f'(require-all (subpath (param "{name}")) (require-not (literal (param "{name}"))))' in text
    assert "(allow network-bind network-inbound (local unix-socket (path-literal (param \"SOCKET\"))))" in text
    assert "network-outbound" not in text.split(";; Closed again:")[0].replace("(deny network-outbound", "")
    gpu = text[text.index('(if (string=? (param "METAL") "1")'):]
    assert "AGXDeviceUserClient" in gpu and "com.apple.MTLCompilerService" in gpu
    assert "AGXDeviceUserClient" not in text[:text.index('(if (string=? (param "METAL") "1")')]


# ---- the build, the conversion and the agents --------------------------------------------------------------------------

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
        return {"ok": True, "detail": "started"}

    def stop(self, name, run):
        self.calls.append(("stop", name))
        return {"ok": True, "detail": "stopped"}


def archive(tmp_path):
    import tarfile

    def fetch(url, target, sha, size):
        top = tmp_path / "t" / "llama.cpp-1.1.1"
        top.mkdir(parents=True, exist_ok=True)
        (top / "CMakeLists.txt").write_text("project(x)\n")
        (top / "convert_hf_to_gguf.py").write_text("# the converter\n")
        with tarfile.open(target, "w:gz") as tar:
            tar.add(top, arcname="llama.cpp-1.1.1")
        return None
    return fetch


def runner(tmp_path, *, metal=True):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return model.LlamaServer(provider(), repo=ROOT, supervision=FakeSupervision(home), health=lambda port: True,
                             fetch=archive(tmp_path), metal=metal), home


def fake_run(calls, *, out_bytes=b"gguf", fail=None):
    def run(argv, timeout):
        calls.append(list(argv))
        if argv[0] == "xcode-select":
            return subprocess.CompletedProcess(argv, 0, "/Library/Developer/CommandLineTools\n", "")
        if fail and fail in argv:
            return subprocess.CompletedProcess(argv, 1, "", "boom\n")
        if argv[1:2] == ["venv"]:
            Path(argv[-1], "bin").mkdir(parents=True, exist_ok=True)
            Path(argv[-1], "bin", "python").write_text("")
        elif len(argv) > 2 and argv[1] == "--build":
            Path(argv[2], "bin").mkdir(parents=True)
            Path(argv[2], "bin", "llama-server").write_text("program")
        elif "--outfile" in argv:
            Path(argv[argv.index("--outfile") + 1]).write_bytes(out_bytes)
        return subprocess.CompletedProcess(argv, 0, "", "")
    return run


@pytest.mark.parametrize("metal", [True, False])
def test_the_server_is_built_from_the_pinned_source_with_or_without_metal(tmp_path, metal):
    srv, home = runner(tmp_path, metal=metal)
    calls = []
    assert srv.install_runtime(home, run=fake_run(calls), which=lambda n: "/opt/uv") is None
    configure = next(c for c in calls if len(c) > 1 and c[1] == "-S")
    source = srv.source()
    assert configure[-len(source["cmake_args"]) - (2 if metal else 1):] == \
        source["cmake_args"] + (source["metal_args"] if metal else source["cpu_args"])
    build = next(c for c in calls if len(c) > 1 and c[1] == "--build")
    assert build[build.index("--target") + 1] == "llama-server"
    assert srv.program(home).read_text() == "program" and srv.runtime_missing(home) == 0
    other, _ = runner(tmp_path, metal=not metal)
    assert other.runtime_missing(home) == model.RUNTIME_DOWNLOAD         # the other build is built again


def test_the_conversion_runs_the_pinned_converter_offline_records_the_first_file_then_deletes_the_bf16(
        tmp_path, monkeypatch):
    srv, home = runner(tmp_path)
    monkeypatch.setenv("HOME", str(home))
    source_folder = tmp_path / "models" / BF16
    source_folder.mkdir(parents=True)
    for item in weights.catalog()[BF16]["files"][:2]:            # the catalog's own files: deleted after
        (source_folder / item["path"]).write_text("weights")
    calls = []
    done = srv.convert(home, source_folder, tmp_path / "models" / Q8, run=fake_run(calls), which=lambda n: "/opt/uv",
                       weights=weights, root=tmp_path / "models")
    assert done["ok"] and done["first"] and not done["pinned"], done
    converter = next(c for c in calls if "--outfile" in c)
    assert converter[:2] == ["/usr/bin/env", "-i"] and "HF_HUB_OFFLINE=1" in converter
    assert not any(a.startswith(("HF_TOKEN", "PYTHONPATH")) for a in converter)
    at = converter.index(str(srv.convert_env(home) / "bin" / "python"))
    assert converter[at + 1:at + 3] == ["-E", "-s"] and converter[at + 3].endswith("llama.cpp-1.1.1/"
                                                                                     "convert_hf_to_gguf.py")
    sync = next(c for c in calls if c[1:3] == ["pip", "sync"])
    assert "--require-hashes" in sync and sync[-1] == str(srv.convert_lock())
    assert (tmp_path / "models" / Q8 / f"{Q8}.gguf").read_bytes() == b"gguf"
    assert not source_folder.exists() and not srv.convert_env(home).exists()
    assert weights.recorded(Q8)["sha256"] == hashlib.sha256(b"gguf").hexdigest()
    # a later conversion that makes another file is refused and leaves nothing
    source_folder.mkdir(parents=True)
    (tmp_path / "models" / Q8 / f"{Q8}.gguf").unlink()
    again = srv.convert(home, source_folder, tmp_path / "models" / Q8, run=fake_run([], out_bytes=b"else"),
                        which=lambda n: "/opt/uv", weights=weights)
    assert not again["ok"] and "first conversion made" in again["detail"]
    assert not list((tmp_path / "models" / Q8).iterdir()) and source_folder.exists()


def test_after_a_conversion_only_the_catalogs_files_under_the_models_root_are_deleted(tmp_path):
    names = [item["path"] for item in weights.catalog()[BF16]["files"][:2]]
    root = tmp_path / "models"

    def folder(where, *extra):
        where.mkdir(parents=True)
        for name in (*names, *extra):
            (where / name).write_text("x")
        return where
    mine = folder(root / BF16, "notes.txt")                         # something the catalog does not name: kept
    model.drop_source(weights, BF16, mine, root)
    assert sorted(p.name for p in mine.iterdir()) == ["notes.txt"]
    elsewhere = folder(tmp_path / "owner" / BF16)                     # a folder the owner named: untouched
    model.drop_source(weights, BF16, elsewhere, root)
    assert sorted(p.name for p in elsewhere.iterdir()) == sorted(names)
    model.drop_source(weights, BF16, root, root)                     # never the models root itself
    assert root.is_dir()
    outside = folder(tmp_path / "outside")
    link = root / "linked"
    link.symlink_to(outside)                                          # a link into somewhere else: not followed
    model.drop_source(weights, BF16, link, root)
    assert sorted(p.name for p in outside.iterdir()) == sorted(names)
    gone = folder(root / "plain")
    model.drop_source(weights, BF16, gone, root)
    assert not gone.exists()


def test_a_failing_converter_names_itself_and_keeps_the_download(tmp_path, monkeypatch):
    srv, home = runner(tmp_path)
    monkeypatch.setenv("HOME", str(home))
    source_folder = tmp_path / BF16
    source_folder.mkdir()
    done = srv.convert(home, source_folder, tmp_path / Q8, run=fake_run([], fail="--outfile"),
                       which=lambda n: "/opt/uv", weights=weights)
    assert not done["ok"] and "converter gave exit status 1" in done["detail"] and "boom" in done["detail"]
    assert source_folder.exists() and weights.recorded(Q8) is None


def _converting(tmp_path, monkeypatch):
    srv, home = runner(tmp_path)
    monkeypatch.setenv("HOME", str(home))
    source_folder = tmp_path / "models" / BF16
    source_folder.mkdir(parents=True)
    return srv, home, source_folder, tmp_path / "models" / Q8


def test_one_conversion_at_a_time_and_a_file_made_meanwhile_is_not_made_again(tmp_path, monkeypatch):
    import fcntl
    srv, home, source_folder, target = _converting(tmp_path, monkeypatch)
    held = []
    inner = fake_run([])

    def run(argv, timeout):
        if "--outfile" in argv:          # while the converter runs, a second conversion cannot take the lock
            fd = os.open(tmp_path / "models" / f".{Q8}.download.lock", os.O_RDWR)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                held.append(False)
            except BlockingIOError:
                held.append(True)
            finally:
                os.close(fd)
        return inner(argv, timeout)
    assert srv.convert(home, source_folder, target, run=run, which=lambda n: "/opt/uv", weights=weights)["ok"]
    assert held == [True]
    calls = []
    again = srv.convert(home, source_folder, target, run=fake_run(calls), which=lambda n: "/opt/uv", weights=weights)
    assert again["ok"] and not again["first"] and "meanwhile" in again["detail"] and calls == []


@pytest.mark.parametrize("member", ["parent", "link"])
def test_a_source_archive_with_a_member_or_a_link_outside_its_folder_is_refused(tmp_path, monkeypatch, member):
    import io
    import tarfile
    srv, home, source_folder, target = _converting(tmp_path, monkeypatch)

    def fetch(url, archive_path, sha, size):              # the right hash is taken as given: only the contents differ
        with tarfile.open(archive_path, "w:gz") as tar:
            info = tarfile.TarInfo("llama.cpp-1.1.1/convert_hf_to_gguf.py")
            info.size = 3
            tar.addfile(info, io.BytesIO(b"# c"))
            if member == "parent":
                info = tarfile.TarInfo("llama.cpp-1.1.1/../../escaped")
                info.size = 1
                tar.addfile(info, io.BytesIO(b"x"))
            else:
                info = tarfile.TarInfo("llama.cpp-1.1.1/out")
                info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
                tar.addfile(info)
        return None
    srv.fetch = fetch
    calls = []
    done = srv.convert(home, source_folder, target, run=fake_run(calls), which=lambda n: "/opt/uv", weights=weights)
    assert not done["ok"] and "source archive was refused" in done["detail"]
    assert not any("--outfile" in c for c in calls) and not list(tmp_path.rglob("escaped"))
    assert source_folder.exists() and weights.recorded(Q8) is None


def test_the_record_is_read_only_as_written_and_written_without_following_a_link(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    good = {"size": 3, "sha256": hashlib.sha256(b"abc").hexdigest()}
    elsewhere = tmp_path / "elsewhere"
    elsewhere.write_text("untouched")
    path = weights.record_path(Q8)
    path.parent.mkdir(parents=True, mode=0o755)
    os.symlink(elsewhere, path.with_name(path.name + ".tmp"))           # a stale temporary file, here a link
    weights.record(Q8, good)
    assert elsewhere.read_text() == "untouched" and weights.recorded(Q8)["sha256"] == good["sha256"]
    assert oct(path.stat().st_mode & 0o777) == "0o600" and not path.with_name(path.name + ".tmp").exists()
    os.chmod(path.parent, 0o755)                     # a folder already there is checked, not changed: still closed
    assert weights.recorded(Q8) is not None
    os.chmod(path, 0o644)                                             # readable by others: no record
    assert weights.recorded(Q8) is None and weights.files_of(Q8) == []
    os.chmod(path, 0o600)
    os.chmod(path.parent, 0o775)                                      # a folder others may write to: no record
    assert weights.recorded(Q8) is None
    with pytest.raises(weights.WeightsError):
        weights.record(Q8, good)
    os.chmod(path.parent, 0o700)
    data = path.read_text()
    path.unlink()
    (tmp_path / "planted").write_text(data)
    os.chmod(tmp_path / "planted", 0o600)
    os.symlink(tmp_path / "planted", path)                            # a link to a record: no record
    assert weights.recorded(Q8) is None
    path.unlink()
    shutil.rmtree(tmp_path / ".config")
    weights.record(Q8, good)                                          # a folder it makes is 0700
    assert oct(path.parent.stat().st_mode & 0o777) == "0o700"


def test_a_record_made_with_another_converter_is_stale_and_replaced_not_refused(tmp_path, monkeypatch):
    srv, home, source_folder, target = _converting(tmp_path, monkeypatch)
    weights.record(Q8, {"size": 5, "sha256": hashlib.sha256(b"older").hexdigest()})
    data = json.loads(weights.record_path(Q8).read_text())
    for pin, value in (("converter", "0.0.1"), ("source_sha256", "0" * 64), ("environment_sha256", "1" * 64)):
        weights.record_path(Q8).write_text(json.dumps({**data, pin: value}))
        assert weights.stale_record(Q8) and weights.recorded(Q8) is None and weights.files_of(Q8) == []
    done = srv.convert(home, source_folder, target, run=fake_run([]), which=lambda n: "/opt/uv", weights=weights)
    assert done["ok"] and done["stale"] and done["first"], done
    assert not weights.stale_record(Q8) and weights.recorded(Q8)["sha256"] == hashlib.sha256(b"gguf").hexdigest()


def test_bf16_files_in_place_are_read_against_their_pins_before_any_conversion(mac_host, monkeypatch):
    real = weights.catalog()
    right = b"right"
    pinned = {**real[BF16], "files": [{"path": "model.safetensors", "size": 5,
                                       "sha256": hashlib.sha256(right).hexdigest()}]}
    monkeypatch.setattr(weights, "catalog", lambda: {**real, BF16: pinned})
    found = native_model.where(mac_host)
    Path(found["source"]).mkdir(parents=True)
    (Path(found["source"]) / "model.safetensors").write_bytes(b"wrong")          # the right size, other bytes
    converted = []
    fake = type("N", (), {"convert": lambda self, *a, **k: converted.append(a) or {"ok": True}})()
    forced, verify = [], weights.verify
    monkeypatch.setattr(weights, "verify", lambda *a, **k: forced.append(k.get("force")) or verify(*a, **k))
    done = native_model._make_file("model", mac_host, fake, None)
    assert done["status"] == "needs attention" and "differ from their pins" in done["detail"] and converted == []
    (Path(found["source"]) / "model.safetensors").write_bytes(right)
    assert "status" not in native_model._make_file("model", mac_host, fake, None) and len(converted) == 1
    assert forced == [True, True]                     # never vouched for by the stamp: every file is read again


def _bf16_in_place(mac_host, monkeypatch, content=b"right"):
    real = weights.catalog()
    pinned = {**real[BF16], "files": [{"path": "model.safetensors", "size": 5,
                                       "sha256": hashlib.sha256(b"right").hexdigest()}]}
    monkeypatch.setattr(weights, "catalog", lambda: {**real, BF16: pinned})
    found = native_model.where(mac_host)
    Path(found["source"]).mkdir(parents=True)
    (Path(found["source"]) / "model.safetensors").write_bytes(content)
    return found


def test_a_second_conversion_stops_at_once_without_reading_the_weights_again(mac_host, monkeypatch):
    import sys
    import threading
    found = _bf16_in_place(mac_host, monkeypatch)
    lock = Path(found["model"]).parent / f".{Q8}.download.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    read, converted = [], []
    monkeypatch.setattr(weights, "verify", lambda *a, **k: read.append(a) or {"bad": []})
    fake = type("N", (), {"convert": lambda self, *a, **k: converted.append(k) or {"ok": True}})()
    holder = subprocess.Popen(                                    # the first conversion, in a process of its own
        [sys.executable, "-I", "-c", "import fcntl, os, sys\n"
         "fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o600)\nfcntl.flock(fd, fcntl.LOCK_EX)\n"
         "print('held', flush=True)\nsys.stdin.read()", str(lock)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        got = []
        second = threading.Thread(target=lambda: got.append(native_model._make_file("model", mac_host, fake, None)),
                                  daemon=True)
        second.start()
        second.join(timeout=5)
        assert not second.is_alive(), "a second conversion waited for the first instead of stopping"
    finally:
        holder.stdin.close()
        holder.wait(timeout=10)
    done = got[0]
    assert done["status"] == "needs attention" and read == [] and converted == []
    assert "another conversion of this model is running; try again when it has finished" in done["detail"]
    assert "status" not in native_model._make_file("model", mac_host, fake, None)
    assert read and converted == [{"weights": weights, "progress": converted[0]["progress"], "run": mac_host.run,
                                   "which": mac_host.which, "locked": True, "root": mac_host.models_root()}]


def test_a_weights_error_in_the_conversion_is_a_sentence_not_a_traceback(mac_host, monkeypatch):
    _bf16_in_place(mac_host, monkeypatch)

    def convert(self, *a, **k):
        raise weights.WeightsError("the record's folder is open to others")
    done = native_model._make_file("model", mac_host, type("N", (), {"convert": convert})(), None)
    assert done["status"] == "needs attention"
    assert done["detail"] == "the 8-bit file could not be made: the record's folder is open to others"


def test_a_record_that_cannot_be_written_leaves_no_converted_file_behind(tmp_path, monkeypatch):
    srv, home, source_folder, target = _converting(tmp_path, monkeypatch)

    def record(folder, checked):
        raise weights.WeightsError("not written")
    monkeypatch.setattr(weights, "record", record)
    with pytest.raises(weights.WeightsError):
        srv.convert(home, source_folder, target, run=fake_run([]), which=lambda n: "/opt/uv", weights=weights)
    assert not list(target.iterdir()) and source_folder.exists()


def test_configure_writes_the_settings_the_key_and_two_agents(tmp_path):
    srv, home = runner(tmp_path)
    where = {"model": tmp_path / "m", "file": f"{Q8}.gguf", "key_file": tmp_path / "cfg" / "api_key", "port": 8811,
             "served_name": "qwen3-30b-a3b-instruct-2507-q8_0", "files": settings(tmp_path)["files"], "ctx": 131072,
             "slots": 4, "max_len": 32768}
    srv.configure(home, where)
    config = json.loads(srv.place("config", home).read_text())
    assert config["service"] == "model" and config["metal"] is True and config["cap_bytes"] == 60 * GIB
    assert config["server"].endswith("venvs/model/server/llama-server")
    assert [c[1] for c in srv.supervision.calls if c[0] == "install"] == ["model", "model-front"]
    assert [c[3] for c in srv.supervision.calls if c[0] == "install"] == [None, {"listen": 8811}]     # MS-26
    assert srv.supervision.calls[0][2][-4:] == [str(FOLDER / "llama_cpp_launch.py"), "server", "--config",
                                                str(srv.place("config", home))]
    assert (home / "Library" / "LaunchAgents" / "neuroscifi.model-front.plist").is_file()
    path = tmp_path / "check.json"
    path.write_text(json.dumps(config))
    assert launch.read_config(path)["slots"] == 4


# ---- the services path without containers -----------------------------------------------------------------------------

@pytest.fixture
def mac_host(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    real = select.build("darwin")
    fake = machine.Machine(kernel="darwin", adapters="darwin", facts=real.facts, isolation=real.isolation,
                           supervision=real.supervision, providers=FromData(DATA, memory=lambda: 128 * GIB),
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


def test_on_a_mac_the_model_says_the_download_the_peak_disk_and_the_time_before_anything(mac_host):
    now = stack.status("model", mac_host)
    assert now["state"] == "not_installed" and now["provider"] == "llama-cpp"
    assert now["missing"]["weights"] == [Q8] and now["missing"]["images"] == [native_model.RUNTIME]
    assert now["missing"]["download_bytes"] == 61_084_184_080 + model.CONVERT_DOWNLOAD
    assert "61.2 GB from the internet" in now["detail"] and "at the peak" in now["detail"]
    assert "an estimated 1 to 3 hours" in now["detail"] and "converted here to an 8-bit file of about 32.5 GB" in now["detail"]
    refused = stack.ensure("model", mac_host)
    assert refused["status"] == "needs attention" and "needs your yes" in refused["detail"]
    assert stack.preflight("model", mac_host)["ok"]


def test_a_mac_without_the_peak_disk_is_told_before_anything_is_fetched(mac_host):
    mac_host.disk = lambda path: 80 * 10 ** 9
    got = stack.preflight("model", mac_host)
    assert not got["ok"] and got["code"] == "low_disk" and "at the peak" in got["detail"]
    done = stack.fetch("model", mac_host)
    assert done["status"] == "needs attention" and not any("pip" in a for a in mac_host.calls)


def test_a_smaller_mac_is_told_plainly_why_it_gets_no_local_model(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    real = select.build("darwin")
    fake = machine.Machine(kernel="darwin", adapters="darwin", facts=real.facts, isolation=real.isolation,
                           supervision=real.supervision, providers=FromData(DATA, memory=lambda: 64 * GIB),
                           seams=real.seams)
    with machine.use(fake):
        found = stack.provider("model")
        assert not found.ok and "this Mac has 64 GiB of memory" in found.detail and "D6" in found.detail
        assert native.runner("model", services.Host(home=home, models=tmp_path / "m")) is None


def test_the_metal_setting_and_the_bind_are_read_from_the_sparks_settings(mac_host):
    folder = mac_host._home() / ".config" / "neuroscifi" / "inference"
    folder.mkdir(parents=True)
    (folder / "vllm.env").write_text("NSF_LLAMA_METAL=0\n")
    found = native_model.where(mac_host)
    assert found["metal"] is False and found["slots"] == 4 and found["ctx"] == 131072 and found["port"] == 8811
    assert found["key_file"] == f"{folder}/api_key"
    (folder / "vllm.env").write_text("NSF_LLAMA_METAL=yes\n")
    assert stack.status("model", mac_host)["state"] == "cannot_run"
    (folder / "vllm.env").write_text("NSF_VLLM_BIND=0.0.0.0\n")
    now = stack.status("model", mac_host)
    assert now["state"] == "cannot_run" and "127.0.0.1 only" in now["detail"]


def test_the_contract_rows_name_x5_and_x6_as_gaps_and_hold_back_anything_else(monkeypatch):
    results = [{"row": "L1", "status": "pass", "required": True}, {"row": "X5", "status": "cannot_check",
                                                                    "required": True},
               {"row": "X6", "status": "cannot_check", "required": True}]
    monkeypatch.setattr(contract, "probe", lambda names, **kw: {"services": [{"results": results}]})
    got = native_model.contract_rows("model")
    assert got["code"] == 0 and "not checked yet: X5, X6" in got["said"]
    results.append({"row": "L5", "status": "fail", "required": True})
    got = native_model.contract_rows("model")
    assert got["code"] == 3 and "L5 fail" in got["said"] and "X5" not in got["said"]


def test_x5_says_an_unpinned_conversion_cannot_be_checked_against_the_catalog():
    class Ctx:
        endpoint, expected = "model", {"model": Q8}
        health = type("H", (), {"headers": {"x-nsf-loaded-sha256": "a" * 64}})()

        def get(self, path):
            return type("R", (), {"status": 200, "json": lambda s: {
                "data": [{"id": "qwen3-30b-a3b-instruct-2507-q8_0"}]}})()
    got = cross.check_x5(Ctx())
    assert got.status == "cannot_check" and "D3" in got.detail


def test_a_mac_with_the_built_provider_expects_its_own_entry(mac_host):
    assert contract._provided_entries()["model"] == Q8


# ---- setup -------------------------------------------------------------------------------------------------------------

def _setup_db():
    import sqlite3
    db = sqlite3.connect(":memory:", isolation_level=None)
    db.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
    return db


def _setup_model_fakes(monkeypatch, current, own_answers=True, served="qwen3-30b-a3b-instruct-2507-q8_0"):
    from neuroscifi import setup_cli
    from neuroscifi.inference import config as iconfig
    from neuroscifi.inference import gateway
    asked, saved = [], {}

    def models(self, retries=0):
        asked.append(self.cfg.base_url)
        if own_answers and self.cfg.base_url == setup_cli.DEFAULT_MODEL_URL.rstrip("/"):
            return [{"id": served, "owned_by": "llamacpp"}]
        if self.cfg.base_url == "http://127.0.0.1:11434/v1":
            return [{"id": "llama3", "owned_by": "library"}]
        raise gateway.InferenceError("unreachable", "no")

    def set_config(db, changes, now):
        saved.update(changes)
        for name, value in changes.items():
            setattr(current, name, value)
        return current
    monkeypatch.setattr(gateway.Gateway, "models", models)
    monkeypatch.setattr(setup_cli.sys, "platform", "darwin")
    monkeypatch.setattr(setup_cli, "_chosen_providers", lambda names: {"model": "llama-cpp"})
    monkeypatch.setattr(iconfig, "get_config", lambda db: current)
    monkeypatch.setattr(iconfig, "set_config", set_config)
    monkeypatch.setattr(iconfig, "read_key", lambda cfg: "k")
    monkeypatch.setattr(setup_cli, "_unreadable_row", lambda db, key: False)
    return asked, saved


def _setup_args():
    from neuroscifi import setup_cli
    return type("A", (), {"no_model": False, "model_url": setup_cli.DEFAULT_MODEL_URL, "dry_run": False})()


def _cfg(base_url, model, key_file=""):
    return type("C", (), {"configured": property(lambda self: bool(self.base_url)), "base_url": base_url,
                          "model": model, "key_file": key_file})()


def test_setup_on_a_mac_lets_its_own_model_replace_only_a_server_setup_chose(monkeypatch):
    from neuroscifi import setup_cli
    db = _setup_db()
    # setup picks Ollama while this Mac's own model is not there yet, and remembers that it chose it
    current = _cfg("", "")
    asked, saved = _setup_model_fakes(monkeypatch, current, own_answers=False)
    setup_cli._model({"steps": []}, _setup_args(), db)
    assert saved == {"base_url": "http://127.0.0.1:11434/v1", "model": "llama3"}
    assert setup_cli._model_pick(db) == {"base_url": "http://127.0.0.1:11434/v1", "model": "llama3", "key_file": ""}
    # while this Mac's own model does not answer, the server setup chose is kept
    saved.clear()
    setup_cli._model({"steps": []}, _setup_args(), db)
    assert saved == {}
    # once it answers, it takes the place of setup's own pick, with the default key file, and the step says so
    current.key_file = "/elsewhere/ollama-key"
    setup_cli._remember_pick(db, current)
    asked, saved = _setup_model_fakes(monkeypatch, current)
    report = {"steps": []}
    setup_cli._model(report, _setup_args(), db)
    assert asked[0] == setup_cli.DEFAULT_MODEL_URL.rstrip("/")
    assert saved == {"base_url": setup_cli.DEFAULT_MODEL_URL.rstrip("/"),
                     "model": "qwen3-30b-a3b-instruct-2507-q8_0", "key_file": ""}
    detail = report["steps"][-1]["detail"]
    assert "in place of http://127.0.0.1:11434/v1 with model llama3, which setup chose earlier" in detail


def test_setup_on_a_mac_keeps_a_server_or_model_the_owner_set(monkeypatch):
    from neuroscifi import setup_cli
    db = _setup_db()
    # the owner set Ollama with nsf llm config: setup never chose it, so nothing replaces it
    current = _cfg("http://127.0.0.1:11434/v1", "llama3")
    _, saved = _setup_model_fakes(monkeypatch, current)
    report = {"steps": []}
    setup_cli._model(report, _setup_args(), db)
    assert saved == {} and report["steps"][-1]["status"] == "already done"
    # ... and the step says this Mac's own model is ready, and how to use it (an install from before setup kept a
    # record of its own pick reads the same way)
    assert report["steps"][-1]["detail"].endswith(
        "; this Mac's own local model is ready; to use it: nsf llm config --url http://127.0.0.1:8811/v1 "
        "--model qwen3-30b-a3b-instruct-2507-q8_0")
    _, saved = _setup_model_fakes(monkeypatch, current, served="a model; rm -rf ~")        # a name is quoted
    setup_cli._model(report, _setup_args(), db)
    assert report["steps"][-1]["detail"].endswith("--model 'a model; rm -rf ~'")
    _, saved = _setup_model_fakes(monkeypatch, current, own_answers=False)        # not ready: nothing said of it
    setup_cli._model(report, _setup_args(), db)
    assert saved == {} and "own local model" not in report["steps"][-1]["detail"]
    _, saved = _setup_model_fakes(monkeypatch, current)
    # setup chose Ollama, then the owner picked another model on it: kept too
    setup_cli._remember_pick(db, _cfg("http://127.0.0.1:11434/v1", "llama3"))
    current.model = "qwen3:30b"
    setup_cli._model(report, _setup_args(), db)
    assert saved == {} and current.base_url == "http://127.0.0.1:11434/v1"


# ---- the probe with random weights (MS-24t) ----------------------------------------------------------------------------

def test_random_weights_ask_the_tool_call_and_the_schema_of_the_runtimes_grammar():
    ctx = type("Ctx", (), {"random_weights": True, "served": lambda self: "m"})()
    payload = rows_model._l5_payload(ctx, stream=False)
    assert payload["tool_choice"] == {"type": "function", "function": {"name": "knowledge_query"}}
    assert payload["messages"][-1] == {"role": "assistant", "content": "<tool_call>\n"}
    assert payload["parallel_tool_calls"] is False and payload["max_tokens"] == rows_model.RANDOM_TOKENS
    ctx.random_weights = False
    usual = rows_model._l5_payload(ctx, stream=True)
    assert usual["tool_choice"] == "auto" and len(usual["messages"]) == 1 and usual["stream"] is True


def test_x6_renders_through_apply_template_when_tokenize_reads_text_only():
    sent = []

    class Reply:
        def __init__(self, status, data):
            self.status, self.data = status, data

        def json(self):
            return self.data

    class Ctx:
        reference = {"m": None}
        tokenize = []

        def served(self):
            return "m"

        def post(self, path, body):
            sent.append((path, body))
            if path == "/apply-template":
                return Reply(200, {"prompt": "<|im_start|>user\nhi<|im_end|>\n"})
            if "content" in body:
                return Reply(200, {"tokens": [1, 2, 3]})
            return Reply(200, {"tokens": []})
    got = render.check_x6(Ctx())
    assert got.status == "cannot_check" and "no reference" in got.detail
    assert ("/tokenize", {"content": "<|im_start|>user\nhi<|im_end|>\n", "add_special": False,
                          "parse_special": True}) in sent
    assert all("add_generation_prompt" not in body for path, body in sent if path == "/apply-template")
    assert len(Ctx.tokenize) == len(render.conversations()) and Ctx.tokenize[0]["count"] == 3


def test_the_cli_takes_random_weights_for_probe_only(capsys):
    from neuroscifi.stack import cli
    import argparse
    p = argparse.ArgumentParser()
    cli.register(p.add_subparsers())
    a = p.parse_args(["services", "status", "--random-weights"])
    assert a.handler(a) == 2 and "--random-weights belongs to probe" in capsys.readouterr().err


# ---- the tiny model and the tokenizer identity -------------------------------------------------------------------------

def test_the_tiny_models_pins_are_filled_and_its_tokenizer_files_are_the_bf16_entrys():
    tiny = json.loads((ROOT / "scripts" / "weights" / "tiny_qwen3moe.json").read_text())
    assert re.fullmatch(r"[0-9a-f]{64}", tiny["safetensors_sha256"])
    assert re.fullmatch(r"[0-9a-f]{64}", tiny["gguf"]["sha256"]) and tiny["gguf"]["size"] > 100_000_000
    assert tiny["config"]["vocab_size"] == 151936 and tiny["seed"] == 20261212


def test_the_fp8_and_bf16_tokenizer_files_are_the_same_by_the_catalogs_pins_but_merges():
    report = identity.check_files()
    status = {f["file"]: f["status"] for f in report["files"]}
    assert status == {"tokenizer.json": "same", "tokenizer_config.json": "same", "vocab.json": "same",
                      "merges.txt": "cannot_check", "generation_config.json": "same"}
    assert report["ok"] is None


def test_merges_that_differ_only_by_the_version_line_are_the_same_merges(tmp_path, monkeypatch):
    fp8, bf16 = tmp_path / "fp8", tmp_path / "bf16"
    fp8.mkdir()
    bf16.mkdir()
    (fp8 / "merges.txt").write_bytes(b"#version: 0.2\na b\n")
    (bf16 / "merges.txt").write_bytes(b"a b\n")
    pins = {FP8: {"merges.txt": b"#version: 0.2\na b\n"}, BF16: {"merges.txt": b"a b\n"}}
    for name in identity.TOKENIZER_FILES:
        if name != "merges.txt":
            for folder in (fp8, bf16):
                (folder / name).write_bytes(b"same")
            pins[FP8][name] = pins[BF16][name] = b"same"
    monkeypatch.setattr(identity, "_pins", lambda entry: {
        k: {"path": k, "sha256": hashlib.sha256(v).hexdigest()} for k, v in pins[entry].items()})
    report = identity.check_files(fp8, bf16)
    assert report["ok"] is True and {f["file"]: f["status"] for f in report["files"]}["merges.txt"] == "same_merges"
    (bf16 / "merges.txt").write_bytes(b"a c\n")
    pins[BF16]["merges.txt"] = b"a c\n"
    assert identity.check_files(fp8, bf16)["ok"] is False


FP8 = "qwen3-30b-a3b-instruct-2507-fp8"


def gguf(path, tokens, merges, eos, pad):
    def s(text):
        data = text.encode()
        return struct.pack("<Q", len(data)) + data

    def kv(key, kind, value):
        return s(key) + struct.pack("<I", kind) + value
    arr = struct.pack("<IQ", 8, len(tokens)) + b"".join(s(t) for t in tokens)
    marr = struct.pack("<IQ", 8, len(merges)) + b"".join(s(m) for m in merges)
    items = [kv("tokenizer.ggml.model", 8, s("gpt2")), kv("tokenizer.ggml.tokens", 9, arr),
             kv("tokenizer.ggml.merges", 9, marr), kv("tokenizer.ggml.eos_token_id", 4, struct.pack("<I", eos)),
             kv("tokenizer.ggml.padding_token_id", 4, struct.pack("<I", pad))]
    path.write_bytes(b"GGUF" + struct.pack("<IQQ", 3, 0, len(items)) + b"".join(items))


def test_the_gguf_vocabulary_is_checked_against_tokenizer_json_by_id(tmp_path):
    folder = tmp_path / "tok"
    folder.mkdir()
    (folder / "tokenizer.json").write_text(json.dumps({"model": {"vocab": {"a": 0, "b": 1, "ab": 2},
                                                                 "merges": [["a", "b"]]},
                                                       "added_tokens": [{"id": 3, "content": "<|im_end|>"}]}))
    (folder / "tokenizer_config.json").write_text(json.dumps({"eos_token": "<|im_end|>", "pad_token": "<|im_end|>"}))
    gguf(tmp_path / "ok.gguf", ["a", "b", "ab", "<|im_end|>", "[PAD4]"], ["a b"], 3, 3)
    assert identity.check_gguf(tmp_path / "ok.gguf", folder)["ok"] is True
    gguf(tmp_path / "swap.gguf", ["b", "a", "ab", "<|im_end|>", "[PAD4]"], ["a b"], 3, 3)
    bad = identity.check_gguf(tmp_path / "swap.gguf", folder)
    assert bad["ok"] is False and "id 0" in bad["problems"][0]
    gguf(tmp_path / "merge.gguf", ["a", "b", "ab", "<|im_end|>", "x"], ["b a"], 2, 3)
    problems = " ".join(identity.check_gguf(tmp_path / "merge.gguf", folder)["problems"])
    assert "merges differ" in problems and "neither in tokenizer.json nor padding" in problems
    assert "eos_token_id" in problems
    (tmp_path / "no.gguf").write_bytes(b"GGML")
    assert identity.main(["gguf", str(tmp_path / "no.gguf"), "--tokenizer", str(folder)]) == 2


# ---- removal, the workflow and the documents ---------------------------------------------------------------------------

def test_the_removal_takes_the_build_and_the_conversion_environment_and_the_weights_at_the_default_level():
    from neuroscifi import uninstall_cli
    derived = {e["path"]: e["level"] for e in uninstall_cli.install_entries()}
    for path in ("venvs/model", "venvs/model-convert"):
        assert derived["{home}/.local/share/neuroscifi/" + path] == uninstall_cli.APP
    models = next(e for e in uninstall_cli.PATHS if e["key"] == "models")
    assert models["level"] == uninstall_cli.APP                           # the weights go at the default level
    config = next(e for e in uninstall_cli.PATHS if e["key"] == "config")
    assert config["level"] == uninstall_cli.EVERYTHING                    # the conversion's record stays with settings


def test_the_model_workflow_runs_actions_by_commit_and_the_installers_uv():
    text = (ROOT / ".github" / "workflows" / "macos-model.yml").read_text()
    uses = re.findall(r"^\s*- uses: (\S+)(.*)$", text, re.M)
    assert uses and all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref) and re.fullmatch(r" # v\d+\.\d+\.\d+", note)
                        for ref, note in uses), uses
    pin = re.search(r"^UV_PIN=(\S+)$", (ROOT / "scripts" / "install" / "install.sh").read_text(), re.M).group(1)
    assert f'version: "{pin}"' in text and "branches: [mac-model]" in text and "persist-credentials: false" in text
    assert "${{" not in re.sub(r"^\s*(group|SETUP_PYTHON): .*$", "", text, flags=re.M).replace(
        "env:\n          SETUP_PYTHON", "")
    for step in ("build --metal 1", "build --metal 0", "converter", "tiny --work", "serve --work", "probe --work"):
        assert f"scripts/macos_model_tiny.py {step}" in text


def test_the_tiny_driver_records_cannot_start_rather_than_passed(tmp_path, monkeypatch):
    driver = _module("nsf_model_tiny", ROOT / "scripts" / "macos_model_tiny.py")
    monkeypatch.setattr(driver, "_health", lambda timeout: False)
    a = type("A", (), {"evidence": tmp_path, "work": tmp_path, "port": 8811, "key": None})()
    assert driver.probe(a) == 3
    assert json.loads((tmp_path / "probe.json").read_text())["verdict"] == "cannot start on the runner"


@pytest.mark.parametrize("slots", [1, 4])
def test_native_chat_checks_the_installed_launcher_and_per_request_context(tmp_path, monkeypatch, slots):
    """One-slot compatibility run and the Studio install use the same 32K per question."""
    from neuroscifi.inference import context
    from neuroscifi.inference.config import InferenceConfig
    from neuroscifi.inference.gateway import Gateway
    from neuroscifi.machine.darwin.providers import write_choice

    monkeypatch.delenv("NSF_LONG_CONTEXT", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    mac = select.build("darwin")
    srv = mac.providers.runner(provider(), home=tmp_path)
    key = tmp_path / "inference" / "api_key"
    where = {"model": tmp_path / "weights", "file": Q8 + ".gguf", "key_file": key, "port": 8811,
             "served_name": Q8, "files": settings(tmp_path)["files"],
             **model.kv_plan(13958643712, 32768, slots, 98304)}
    gw = Gateway(InferenceConfig(base_url="http://127.0.0.1:8811/v1", model=Q8, key_file=str(key)))
    assert context.MAC_MODEL == Q8
    with machine.use(mac):
        assert not context.dialogue_enabled(gw)
        srv.configure(tmp_path, where)
        assert context.dialogue_enabled(gw)
        assert not context.enabled(gw) and not context.dialogue_enabled(gw, spoken=True)
        monkeypatch.setenv("NSF_LONG_CONTEXT", "0")
        assert not context.dialogue_enabled(gw)
        monkeypatch.delenv("NSF_LONG_CONTEXT")
        write_choice("model", "vllm-metal", tmp_path)
        assert not context.dialogue_enabled(gw)
        write_choice("model", "llama-cpp", tmp_path)
        assert context.dialogue_enabled(gw)
        path = srv.place("config", tmp_path)
        good = json.loads(path.read_text())
        for change in ({"metal": False}, {"served_name": "other"}, {"ctx": 16384}, {"slots": 8},
                       {"max_len": 16384}, {"port": 9999}, {"key_file": "other"}, {"server": "other"}):
            path.write_text(json.dumps(good | change))
            assert not context.dialogue_enabled(gw)
        path.write_text("{")
        assert not context.dialogue_enabled(gw)
        path.write_text(json.dumps(good))
        srv.supervision.plist_path(srv.labels()["server"]).unlink()
        assert not context.dialogue_enabled(gw)
    with machine.use(select.build("linux")):
        assert not context.dialogue_enabled(gw)
