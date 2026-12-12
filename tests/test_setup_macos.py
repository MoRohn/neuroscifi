"""The plan screen of `nsf setup` on a Mac, from provider data (DESIGN §6.4, package MS-18b), on a fake darwin
machine (machine.use: the macOS adapter set, deploy/macos/providers.json) and the same fake computer as the Linux
goldens (tests/machine/test_spark_unchanged.py). On Linux nothing is added: those goldens stay as they are.

What only a Mac can show: its real memory, its own Docker (if any), and whether the services named here run there."""
import json
import os
from pathlib import Path

import pytest

from neuroscifi import cli, machine
from neuroscifi.machine import select
from neuroscifi.machine.darwin.providers import FromData
import test_stack_setup
from test_stack_setup import Wizard

GOLDEN = Path(__file__).resolve().parent / "data" / "setup_macos"
DATA = Path(__file__).resolve().parents[1] / "deploy" / "macos" / "providers.json"
home, computer = test_stack_setup.home, test_stack_setup.computer          # fixtures


def mac_plan(capsys, monkeypatch, home, computer, containers, memory=128 * 1024 ** 3, path=None, **options) -> str:
    """The plan screen on the fake computer, under the macOS adapter set with the Mac's memory given (a real Mac's
    is read with sysctl hw.memsize)."""
    computer(containers, **options)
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
    text = mac_plan(capsys, monkeypatch, home, computer, {}, weights_of=(), images=set())
    if os.environ.get("NSF_FREEZE_RECORD") == "1":           # recorded on purpose, then reviewed (as the Spark's)
        (GOLDEN / "plan-fresh.txt").write_text(text, encoding="utf-8")
        pytest.fail("recorded tests/data/setup_macos/plan-fresh.txt: review the diff, then run again without "
                    "NSF_FREEZE_RECORD")
    assert text == (GOLDEN / "plan-fresh.txt").read_text(encoding="utf-8")
    for label, package in (("the local model", "package MS-24a builds"), ("memory by meaning", "package MS-20 builds"),
                           ("voice", "packages MS-21 and MS-22 build")):
        assert f"{label} is not built for a Mac yet: {package} it" in text
    assert "the search engine is blocked on a Mac until" in text and "(decision D1)" in text
    for word in ("Runs on:", "Needs first:", "Limitation:"):          # nothing is available here: no provider lines
        assert word not in text
    assert "your Spark" not in text and "equal" not in text


def test_a_provider_that_serves_here_shows_its_terms_and_that_setup_never_switches(
        capsys, monkeypatch, home, computer, tmp_path):
    data = json.loads(DATA.read_text(encoding="utf-8"))
    data["services"]["voice"][0]["built"] = True                     # as once MS-21 and MS-22 have landed
    data["services"]["voice"].append(dict(data["services"]["voice"][0], id="runner-up"))
    path = tmp_path / "providers.json"
    path.write_text(json.dumps(data))
    text = mac_plan(capsys, monkeypatch, home, computer, {}, path=path, weights_of=(), images=set())
    voice = text[text.index("  Voice: "):text.index("  The vision model: ")]
    assert "      Runs on: whisper.cpp" in voice and "(licence: MIT (whisper.cpp), Apache-2.0 (Kokoro))" in voice
    assert "      Needs first: espeak-ng" in voice and "its current version (not pinned)" in voice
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
