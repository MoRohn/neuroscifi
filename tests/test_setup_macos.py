"""The plan screen of `nsf setup` on a Mac, from provider data (DESIGN §6.4, package MS-18b), on a fake darwin
machine (machine.use: the macOS adapter set, deploy/macos/providers.json, the Mac's memory given) and the same fake
computer as the Linux goldens (tests/machine/test_spark_unchanged.py). On Linux nothing is added: those goldens stay
as they are.

What a real Mac would print that these tests cannot show: the memory sysctl reports (here it is given), so whether
the D6 sentence appears; whether Docker Desktop or Colima is installed and answering; the model step's own Mac
branch (sys.platform == "darwin": Ollama, then LM Studio, setup_cli._model), which these runs on Linux never take;
the install script's default there (the core install, scripts/install/install.sh); and paths under the person's real
home and Library folders."""
import json
import os
from pathlib import Path

import pytest

from neuroscifi import cli, machine
from neuroscifi.machine import select
from neuroscifi.machine.darwin import container_runtime
from neuroscifi.machine.darwin.providers import FromData
import test_stack_setup
from test_stack_setup import Wizard

GOLDEN = Path(__file__).resolve().parent / "data" / "setup_macos"
DATA = Path(__file__).resolve().parents[1] / "deploy" / "macos" / "providers.json"
home, computer = test_stack_setup.home, test_stack_setup.computer          # fixtures


def mac_plan(capsys, monkeypatch, home, computer, containers, memory=128 * 1024 ** 3, path=None, **options) -> str:
    """The plan screen on the fake computer, under the macOS adapter set with the Mac's memory given (a real Mac's
    is read with sysctl hw.memsize)."""
    computer(containers, **options).fake.hv_support = "1"           # a Mac that can run a virtual machine
    # the test's home is a long temporary path; a Mac's is /Users/<name> (the socket length is tested in
    # test_macos_search.py)
    monkeypatch.setattr(container_runtime, "SOCKET_MAX", 4096)
    Wizard(monkeypatch, "n")
    real = select.build("darwin")
    mac = machine.Machine(kernel="darwin", adapters="darwin", facts=real.facts, isolation=real.isolation,
                          supervision=real.supervision, providers=FromData(path, memory=lambda: memory), seams=real.seams)
    with machine.use(mac):
        assert cli.main(["setup", "--db", str(home / "ind.sqlite")]) == 0
    out = capsys.readouterr().out
    start = out.index("This is what setup will do:")
    return out[start:out.index("\n", out.index("  Time: ", start)) + 1].replace(str(home), "<HOME>")


def test_the_plan_screen_of_a_fresh_mac_names_what_is_not_built_and_the_search_engines_terms(
        capsys, monkeypatch, home, computer):
    # A fresh-machine fixture must not discover Docker Desktop on the physical test host.
    monkeypatch.setattr(container_runtime, "DESKTOP_APPS", ())
    text = mac_plan(capsys, monkeypatch, home, computer, {}, weights_of=(), images=set())
    if os.environ.get("NSF_FREEZE_RECORD") == "1":           # recorded on purpose, then reviewed (as the Spark's)
        (GOLDEN / "plan-fresh.txt").write_text(text, encoding="utf-8")
        pytest.fail("recorded tests/data/setup_macos/plan-fresh.txt: review the diff, then run again without "
                    "NSF_FREEZE_RECORD")
    assert text == (GOLDEN / "plan-fresh.txt").read_text(encoding="utf-8")
    search = text[text.index("  The search engine: "):text.index("  The local model: ")]      # built by MS-19
    assert "Runs on: SearXNG, the same pinned image with the same container settings" in search
    assert "no Homebrew and no administrator's password" in search and "sha256" in search
    assert "control M7" in search and "(decision D1)" in search and "Beta for Mac Studio" in search
    model = text[text.index("  The local model: "):text.index("  Memory by meaning: ")]   # built by MS-24b
    assert "Runs on: llama.cpp's llama-server (v1.1.1)" in model and "about 95 GB of free disk at the peak" in model
    assert "tensor identity to an independent conversion: not checked" in model and "1 to 3 hours" in model
    voice = text[text.index("  Voice: "):text.index("  The vision model: ")]             # built by MS-21
    assert "Runs on: whisper.cpp's whisper-server (speech recognition only)" in voice
    assert "Limitation: it runs on the processor, not on Apple's GPU" in voice and "Homebrew" not in voice.replace("(no Homebrew)", "")
    assert "Also runs: NeuroSciFi's own speech synthesis server" in voice and "about 330 MB" in voice
    memory = text[text.index("  Memory by meaning: "):text.index("  Voice: ")]       # built by MS-20
    assert "Now: not installed (missing the weights and the memory server's Python packages)" in memory
    assert "Limitation: where it runs on Apple's GPU, its scores are not yet measured against the Spark's." in memory
    vision = text[text.index("  The vision model: "):text.index("  Research on its own: ")]     # built by mac-vision
    assert "Runs on: llama.cpp's llama-server (v1.1.1) with its multimodal library" in vision
    assert "about 32 GB of free disk at the peak" in vision and "30 to 60 minutes" in vision
    assert "tensor identity to an independent conversion: not checked" in vision and "xcode-select --install" in vision
    rest = text.replace(memory, "").replace(voice, "").replace(search, "").replace(model, "").replace(vision, "")
    for word in ("Runs on:", "Needs first:", "Limitation:"):          # nothing else is available here
        assert word not in rest
    assert "your Spark" not in text and "equal" not in text


def test_a_provider_that_serves_here_shows_its_terms_and_that_setup_never_switches(
        capsys, monkeypatch, home, computer, tmp_path):
    data = json.loads(DATA.read_text(encoding="utf-8"))
    data["services"]["voice"][0]["built"] = True
    data["services"]["voice"][0]["prerequisites"].append(           # a step that needs an administrator, as a later one may
        {"what": "a tool from a package manager", "licence": "GPL-3.0", "pinned": False, "admin": True})
    data["services"]["voice"].append(dict(data["services"]["voice"][0], id="runner-up"))
    path = tmp_path / "providers.json"
    path.write_text(json.dumps(data))
    text = mac_plan(capsys, monkeypatch, home, computer, {}, path=path, weights_of=(), images=set())
    voice = text[text.index("  Voice: "):text.index("  The vision model: ")]
    assert "      Runs on: whisper.cpp" in voice and "(licence: MIT (whisper.cpp), BSD-3-Clause (CMake), MIT" in voice
    assert "      Needs first: a tool from a package manager" in voice and "its current version (not pinned)" in voice
    assert "which asks for an administrator's password" in voice
    assert "      Limitation: speech recognition uses whisper.cpp" in voice
    assert "it never moves to another way of running it on its own" in voice                   # D23


def test_a_mac_with_64_gb_is_told_the_local_model_stays_off(capsys, monkeypatch, home, computer):
    text = mac_plan(capsys, monkeypatch, home, computer, {}, memory=64 * 1024 ** 3, weights_of=(), images=set())
    assert "this Mac has 64 GiB of memory and the local model needs at least 96 GiB (decision D6)" in text


@pytest.mark.parametrize("kernel", ["linux"])
def test_linux_gets_no_provider_lines(capsys, monkeypatch, home, computer, kernel):
    computer({}, weights_of=(), images=set())
    Wizard(monkeypatch, "n")
    with machine.use(select.build(kernel)):
        assert cli.main(["setup", "--db", str(home / "ind.sqlite")]) == 0
    out = capsys.readouterr().out
    for word in ("Runs on:", "Needs first:", "Limitation:", "never moves to another way"):
        assert word not in out


def mac_machine(memory=128 * 1024 ** 3):
    real = select.build("darwin")
    return machine.Machine(kernel="darwin", adapters="darwin", facts=real.facts, isolation=real.isolation,
                           supervision=real.supervision, providers=FromData(memory=lambda: memory), seams=real.seams)


def test_a_core_install_on_a_mac_says_why_each_service_is_not_there(capsys, monkeypatch, home, computer):
    """The core install's sentences come from the providers, not from 'needs Docker with an NVIDIA GPU'."""
    computer({}, weights_of=(), images=set())
    with machine.use(mac_machine()):
        assert cli.main(["setup", "--core", "--db", str(home / "ind.sqlite"), "--model-url", "http://127.0.0.1:9/v1",
                         "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    said = {s["step"]: s["detail"] for s in report["steps"]}
    assert said["search"] == ("--core: not part of the core install (nsf setup --full adds it, or nsf setup --with "
                              "search)")                                   # built (MS-19), and left to the owner
    assert said["voice"] == "--core: not part of the core install (nsf setup --full adds it, or nsf setup --with voice)"
    assert said["vision"] == ("--core: not part of the core install (nsf setup --full adds it, or nsf setup --with "
                              "vision)")                                   # built (mac-vision), left to the owner
    assert said["memory"] == ("memory is ranked by its words: the memory models are not installed here (optional: "
                              "nsf setup --with memory)")                  # built (MS-20), and left to the owner
    assert "NVIDIA" not in json.dumps(said)


def test_a_docker_problem_on_a_mac_is_mended_without_sudo(tmp_path):
    from neuroscifi.stack import services
    from stack_fakes import FakeDocker
    from test_stack_services import make_host
    host = make_host(tmp_path, FakeDocker({}, set(), info="Cannot connect to the Docker daemon"))
    with machine.use(mac_machine()):
        fix = services._verdict("search", host, "docker_down", "Docker is not running", [])["fix"]
        assert services._verdict("model", host, "no_gpu", "no GPU", [])["fix"] == "nsf setup --without model"
    assert "sudo" not in fix and "systemctl" not in fix and "colima start" in fix
    with machine.use(select.build("linux")):
        assert services._verdict("search", host, "docker_down", "", [])["fix"] == "sudo systemctl start docker"
