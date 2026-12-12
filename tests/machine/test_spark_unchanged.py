"""The Spark freeze (DESIGN §4.2, package MS-06): what the DGX Spark runs must stay byte-identical while the machine
layer is built around it. Held here, against goldens recorded at main 8289b182 (2026-12-12) before anything moved:

  - the sha256 of every file the Spark deploys from (deploy/vllm, voice, memory, vision, systemd, deploy/install.sh,
    deploy/searxng/settings.yml) and of each Spark entry of stack/catalog.json (tests/machine/spark/freeze.json);
  - the exact `docker run` argv each deploy script prints (`run.sh print`) under a fixed environment. Linux only: the
    scripts quote with printf ' %q', whose output differs under macOS's bash 3.2 (critique m2);
  - repr() of resources.idle's service table and of stack.STACK under fixed settings;
  - the plan screen of `nsf setup` for recorded host facts (a fresh machine, and one with everything running).

A change to any of these is on purpose or it is a regression: the package that makes it edits the golden in the same
change, and for a deploy file or a catalog entry also writes its id and reason ("by", "why") in freeze.json, so
review sees it (constraint 1). Goldens of the Spark recorded on the Spark itself (MS-00a) were not available; these
are the tree's own outputs at the commit named above, which is what "unchanged" is measured against."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

from neuroscifi import machine, stack
from neuroscifi.machine import select
from neuroscifi.resources import idle
from stack_fakes import everything_running
import test_resources_idle
import test_stack_setup
from test_stack_setup import Wizard

home, computer = test_stack_setup.home, test_stack_setup.computer      # its fixtures: the computer setup sees
fake = test_resources_idle.fake           # resources.idle's fake host (docker, systemctl, run.sh) and policy maker

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = Path(__file__).resolve().parent / "spark"
FREEZE = GOLDEN / "freeze.json"
DEPLOYED = ("deploy/vllm", "deploy/voice", "deploy/memory", "deploy/vision", "deploy/systemd")
SINGLE = ("deploy/install.sh", "deploy/searxng/settings.yml")
RECORD = os.environ.get("NSF_FREEZE_RECORD") == "1"     # read once: services_repr clears every NSF_ setting
PRINTS = {"vllm": ("deploy/vllm/run.sh", "print"), "asr": ("deploy/voice/run.sh", "print", "asr"),
          "tts": ("deploy/voice/run.sh", "print", "tts"), "memory": ("deploy/memory/run.sh", "print"),
          "vision": ("deploy/vision/run.sh", "print")}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def deployed_files() -> dict:
    out = {}
    for folder in DEPLOYED:
        for path in sorted((ROOT / folder).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                out[str(path.relative_to(ROOT))] = sha256(path.read_bytes())
    for name in SINGLE:
        out[name] = sha256((ROOT / name).read_bytes())
    return out


def catalog_entries() -> dict:
    data = json.loads((ROOT / "src" / "neuroscifi" / "stack" / "catalog.json").read_text(encoding="utf-8"))
    return {name: sha256(json.dumps(entry, sort_keys=True, separators=(",", ":")).encode())
            for name, entry in data["models"].items()}


def fixed_env(home: Path) -> dict:
    """What the deploy scripts and resources.idle see: a home of their own and none of the owner's NSF_ settings."""
    return {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(home), "LC_ALL": "C"}


def print_outputs(home: Path) -> dict:
    """{service: the docker run line(s) its run.sh prints}, the home folder, the checkout and this account's ids made
    fixed."""
    for folder in ("qwen3-30b-a3b-instruct-2507-fp8", "qwen3-embedding-0.6b", "qwen3-reranker-0.6b",
                   "whisper-large-v3-turbo", "kokoro-82m", "holo-3.1-9b"):
        target = home / ".local" / "share" / "neuroscifi" / "models" / folder
        target.mkdir(parents=True, exist_ok=True)
        (target / ("kokoro-v1_0.pth" if folder == "kokoro-82m" else "config.json")).write_text("{}")
    out = {}
    for name, (script, *args) in PRINTS.items():
        done = subprocess.run(["bash", str(ROOT / script), *args], capture_output=True, text=True, timeout=60,
                              env=fixed_env(home), cwd="/")
        assert done.returncode == 0, (name, done.stderr)
        text = done.stdout.replace(str(home), "<HOME>").replace(str(ROOT), "<REPO>")
        out[name] = re.sub(rf"--user\\? {os.getuid()}:{os.getgid()}\b", "--user <UID>:<GID>", text)
    return out


def services_repr(monkeypatch, home: Path) -> str:
    for name in list(os.environ):
        if name.startswith("NSF_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", str(home))
    with machine.use(select.build("linux")):
        return repr(idle._build_services()) + "\n" + repr(stack.STACK) + "\n"


def golden(name: str, text: str, *, last=True) -> str:
    """The golden `name`; with NSF_FREEZE_RECORD=1 it is written from `text` first and the test fails, so a recording
    never passes unseen (record only at the freeze, or in the package that changes it on purpose, then review the
    diff)."""
    path = GOLDEN / name
    if RECORD:
        path.write_text(text, encoding="utf-8")
        if not last:
            return text
        pytest.fail(f"recorded {path.relative_to(ROOT)}: review the diff, then run again without NSF_FREEZE_RECORD")
    return path.read_text(encoding="utf-8")


def test_the_files_the_spark_deploys_from_are_unchanged():
    frozen = json.loads(FREEZE.read_text(encoding="utf-8"))
    now = deployed_files()
    assert sorted(now) == sorted(frozen["files"]), "a deploy file was added or removed: record it in freeze.json"
    changed = [path for path, sha in now.items() if frozen["files"][path]["sha256"] != sha]
    assert not changed, f"changed since the freeze (record the package and the reason in freeze.json): {changed}"
    assert all(item["by"] and item["why"] for item in frozen["files"].values())


def test_the_spark_entries_of_the_catalog_are_unchanged():
    frozen = json.loads(FREEZE.read_text(encoding="utf-8"))["catalog"]
    now = catalog_entries()
    assert {k: v for k, v in now.items() if k in frozen} == {k: v["sha256"] for k, v in frozen.items()}
    assert set(frozen) <= set(now) and all(item["by"] and item["why"] for item in frozen.values())


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the print goldens are bash 5 on Linux (m2)")
def test_the_docker_run_argv_of_every_deploy_script_is_unchanged(tmp_path):
    out = print_outputs(tmp_path / "h")
    for i, (name, text) in enumerate(out.items()):
        assert text == golden(f"print-{name}.txt", text, last=i == len(out) - 1), name


def test_the_service_table_and_the_stack_are_unchanged(monkeypatch, tmp_path):
    text = services_repr(monkeypatch, tmp_path)
    assert text == golden("services.repr", text)


def plan_screen(capsys, monkeypatch, home, computer, containers, **options) -> str:
    """The plan screen `nsf setup` shows (answered no: nothing is changed) on the computer the fixtures make."""
    from neuroscifi import cli
    computer(containers, **options)
    Wizard(monkeypatch, "n")
    with machine.use(select.build("linux")):        # the Spark's plan screen, on any machine that runs the suite
        assert cli.main(["setup", "--db", str(home / "ind.sqlite")]) == 0
    out = capsys.readouterr().out
    start = out.index("This is what setup will do:")
    return out[start:out.index("\n", out.index("  Time: ", start)) + 1].replace(str(home), "<HOME>")


def test_the_plan_screen_of_a_fresh_machine_is_unchanged(capsys, monkeypatch, home, computer):
    text = plan_screen(capsys, monkeypatch, home, computer, {}, weights_of=(), images=set())
    assert text == golden("plan-fresh.txt", text)


def test_the_plan_screen_of_a_machine_with_everything_running_is_unchanged(capsys, monkeypatch, home, computer):
    text = plan_screen(capsys, monkeypatch, home, computer, everything_running())
    assert text == golden("plan-running.txt", text)


# ---- the systemd argv of a recorded start, stop and idle unload, and the setup record (review, MEDIUM 6) --------

def test_the_systemctl_argv_of_a_start_a_stop_and_an_idle_unload_are_unchanged(tmp_path, fake):
    idle_host = fake
    from stack_fakes import FakeDocker
    from test_stack_services import all_images, install, make_host
    models = tmp_path / "models"
    install(models, "model")
    started = FakeDocker({}, all_images(tmp_path))
    started.enabled.add("neuroscifi-vllm.service")
    stopped = FakeDocker(everything_running(), all_images(tmp_path))
    stopped.active.add("neuroscifi-vllm.service")
    with machine.use(select.build("linux")):
        stack.services.ensure("model", make_host(tmp_path, started, models=models))
        stack.services.stop("model", make_host(tmp_path, stopped, models=models))
        idle_host.units.add("neuroscifi-vllm.service")
        policy = idle_host.make()
        policy.unload("vllm", reason="recorded")
        policy.load("vllm", reason="recorded")
    lines = [f"{what}: {' '.join(argv)}" for what, calls in (("start", started.calls), ("stop", stopped.calls),
                                                            ("idle", idle_host.calls))
             for argv in calls if argv and argv[0] == "systemctl"]
    text = "\n".join(lines) + "\n"
    assert text == golden("systemctl.txt", text)


def test_the_setup_record_written_on_linux_is_unchanged(capsys, monkeypatch, home, computer):
    """The record a full setup writes (captured, not written) on the computer of the plan goldens, everything
    running: its keys and values, with the home folder as <HOME>."""
    from neuroscifi import cli, setup_cli
    computer(everything_running())
    written = []
    monkeypatch.setattr(setup_cli, "_write_record", lambda path, record: written.append((path, record)))
    with machine.use(select.build("linux")):
        cli.main(["setup", "--yes", "--db", str(home / "ind.sqlite"), "--model-url", "http://127.0.0.1:9/v1"])
    capsys.readouterr()
    assert len(written) == 1
    text = json.dumps({"path": str(written[0][0]), "record": written[0][1]}, indent=1, sort_keys=True)
    text = text.replace(str(home), "<HOME>") + "\n"
    assert text == golden("setup-record.json", text)
