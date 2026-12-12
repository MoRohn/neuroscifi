"""The plan screen of `nsf setup` on a Mac, from provider data (DESIGN §6.4, package MS-18b), on a fake darwin
machine (machine.use: the macOS adapter set, deploy/macos/providers.json) and the same fake computer as the Linux
goldens (tests/machine/test_spark_unchanged.py). On Linux nothing is added: those goldens stay as they are.

What only a Mac can show: its real memory, its own Docker (if any), and whether the services named here run there."""
import os
from pathlib import Path

import pytest

from neuroscifi import cli, machine
from neuroscifi.machine import select
import test_stack_setup
from test_stack_setup import Wizard

GOLDEN = Path(__file__).resolve().parent / "data" / "setup_macos"
home, computer = test_stack_setup.home, test_stack_setup.computer          # fixtures


def mac_plan(capsys, monkeypatch, home, computer, containers, memory=None, **options) -> str:
    made = computer(containers, **options)
    if memory is not None:
        made_host = made.host
        monkeypatch.setattr("neuroscifi.setup_cli.stack_host", lambda: _with_memory(made_host(), memory))
    Wizard(monkeypatch, "n")
    with machine.use(select.build("darwin")):
        assert cli.main(["setup", "--db", str(home / "ind.sqlite")]) == 0
    out = capsys.readouterr().out
    start = out.index("This is what setup will do:")
    return out[start:out.index("\n", out.index("  Time: ", start)) + 1].replace(str(home), "<HOME>")


def _with_memory(host, total):
    host.read_memory = lambda: {"total_bytes": total, "available_bytes": total // 2}
    return host


def test_the_plan_screen_of_a_fresh_mac_names_what_is_not_built_and_the_search_engines_terms(
        capsys, monkeypatch, home, computer):
    text = mac_plan(capsys, monkeypatch, home, computer, {}, weights_of=(), images=set())
    if os.environ.get("NSF_FREEZE_RECORD") == "1":           # recorded on purpose, then reviewed (as the Spark's)
        (GOLDEN / "plan-fresh.txt").write_text(text, encoding="utf-8")
    assert text == (GOLDEN / "plan-fresh.txt").read_text(encoding="utf-8")
    for label, package in (("the local model", "package MS-24a builds"), ("memory by meaning", "package MS-20 builds"),
                           ("voice", "packages MS-21 and MS-22 build")):
        assert f"{label} is not built for a Mac yet: {package} it" in text
    assert "Limitation: the search engine runs inside the Linux virtual machine of your Docker" in text
    assert "it never moves to another way of running it on its own" in text                    # D23
    assert "your Spark" not in text and "equal" not in text


def test_a_mac_with_64_gb_is_told_the_local_model_stays_off(capsys, monkeypatch, home, computer):
    text = mac_plan(capsys, monkeypatch, home, computer, {}, memory=64 * 10 ** 9, weights_of=(), images=set())
    assert "this computer has 64 GB of memory and the local model needs at least 96 GB (decision D6)" in text


@pytest.mark.parametrize("kernel", ["linux"])
def test_linux_gets_no_provider_lines(capsys, monkeypatch, home, computer, kernel):
    computer({}, weights_of=(), images=set())
    Wizard(monkeypatch, "n")
    with machine.use(select.build(kernel)):
        assert cli.main(["setup", "--db", str(home / "ind.sqlite")]) == 0
    out = capsys.readouterr().out
    for word in ("Runs on:", "Needs first:", "Limitation:", "never moves to another way"):
        assert word not in out
