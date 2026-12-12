"""Supervision behind the machine layer (DESIGN §3.2, package MS-17): systemd and the deploy scripts moved behind
one interface with the Spark's argv unchanged, and launchd user agents for a Mac (KeepAlive {SuccessfulExit: false},
bootstrap / bootout, logs in a 0700 folder, state from the launcher's pid file, never from `launchctl print`).

What only a Mac can show (the runner's launchd probe renders its agents with this adapter and lints them with plutil;
its own test file checks that): that launchd loads these plists, restarts after exit 1 and SIGKILL, and leaves exit 0
down; that a bootout stays down is not watched there."""
import os
from pathlib import Path
import plistlib
import stat
import subprocess

import pytest

from neuroscifi import machine
from neuroscifi.machine import Unreadable, select
from neuroscifi.machine.darwin import launchd
from neuroscifi.machine.linux.supervise import Systemd
from neuroscifi.resources import idle
from neuroscifi.stack import services
from stack_fakes import FakeDocker, everything_running
from test_stack_services import all_images, install, make_host

GOLDEN = Path(__file__).resolve().parent / "launchd"


def recorder(code=0):
    calls = []

    def run(argv, timeout):
        calls.append((list(argv), timeout))
        return subprocess.CompletedProcess(argv, code, "", "")
    run.calls = calls
    return run


def test_systemd_asks_and_drives_units_with_the_spark_argv():
    sd, run = Systemd(), recorder()
    assert sd.is_active("neuroscifi-vllm.service", run=run) and sd.is_enabled("x.service", run=run)
    assert run.calls == [(["systemctl", "is-active", "--quiet", "neuroscifi-vllm.service"], 10),
                         (["systemctl", "is-enabled", "--quiet", "x.service"], 10)]
    assert not sd.is_active(None, run=run) and not sd.is_active("", run=run) and len(run.calls) == 2
    assert not sd.is_active("u", run=recorder(3))
    assert not sd.is_active("u", run=lambda argv, timeout: object())        # a runner without a returncode
    assert sd.start_argv("u") == ["systemctl", "--no-ask-password", "start", "u"]
    assert sd.stop_argv("u") == ["systemctl", "--no-ask-password", "stop", "u"]
    assert select.build("linux").supervision.kind == "systemd"
    assert select.build("darwin").supervision.kind == "launchd"


class Recording:
    """A supervision adapter that records what the callers ask, to show they ask the layer."""
    kind = said = "recording"

    def __init__(self, active=False):
        self.asked, self.active = [], active

    def is_active(self, unit, *, run, home=None):
        self.asked.append(("active", unit, run))
        return self.active

    def is_enabled(self, unit, *, run, home=None):
        self.asked.append(("enabled", unit, run))
        return False

    def start_argv(self, unit):
        return ["supervisor", "start", unit]

    def stop_argv(self, unit):
        return ["supervisor", "stop", unit]


def with_supervision(adapter):
    real = select.build("linux")
    return machine.Machine(kernel="linux", adapters="linux", facts=real.facts, isolation=real.isolation,
                           supervision=adapter, providers=real.providers, seams=real.seams)


def test_the_stack_asks_the_layer_with_its_hosts_runner_at_call_time(tmp_path):
    fake = FakeDocker(everything_running(), all_images(tmp_path))
    models = tmp_path / "models"
    install(models, "model")
    host = make_host(tmp_path, fake, models=models)
    adapter = Recording(active=True)
    with machine.use(with_supervision(adapter)):
        services.stop("model", host)            # the fake docker does not know the recording supervisor's argv
    assert adapter.asked and all(run == host.run for _, _, run in adapter.asked)
    assert ["supervisor", "stop", "neuroscifi-vllm.service"] in fake.calls


def test_the_idle_policy_asks_the_layer_with_its_own_runner(tmp_path):
    seen = []

    def runner(argv, timeout):
        seen.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, "", "")
    policy = idle.Idle(str(tmp_path / "ind.sqlite"), runner=runner)
    adapter = Recording(active=True)
    with machine.use(with_supervision(adapter)):
        assert policy._systemd(idle._services()["vllm"]) is True
        assert policy._systemd(idle._services()["vision"]) is False         # no unit: never asked
    assert adapter.asked == [("active", "neuroscifi-vllm.service", runner)]


def test_a_machine_without_supervision_reads_as_no_unit_as_before(tmp_path):
    """On a kernel with no adapters, units read as not active, as when systemctl is missing today: the deploy's own
    commands decide, and nothing raises."""
    fake = FakeDocker(everything_running(), all_images(tmp_path))
    host = make_host(tmp_path, fake)
    with machine.use(select.build("sunos5")):
        assert services._active(host, idle._services()["vllm"]) is False
        assert services._enabled(host, idle._services()["vllm"]) is False
        assert idle.Idle(str(tmp_path / "i.sqlite"), runner=recorder())._systemd(idle._services()["vllm"]) is False


# ---- launchd ---------------------------------------------------------------------------------------------------

def agent(tmp_path):
    return launchd.Launchd(uid=501, home=tmp_path / "home")


def test_the_agent_restarts_after_a_failure_or_a_kill_and_never_after_a_clean_exit(tmp_path):
    a = agent(tmp_path)
    plist = a.plist("asr", ["/opt/nsf/asr-launcher", "--foreground"], environment={"B": 2, "A": "1"})
    assert plist["Label"] == "neuroscifi.asr" and plist["RunAtLoad"] is True
    assert plist["KeepAlive"] == {"SuccessfulExit": False} and plist["ThrottleInterval"] == 10
    assert plist["StandardOutPath"] == plist["StandardErrorPath"] == str(tmp_path / "home" / "Library" / "Logs" /
                                                                          "neuroscifi" / "asr.log")
    assert plist["EnvironmentVariables"] == {"A": "1", "B": "2"} and plist["WorkingDirectory"] == "/"
    assert plist["ProgramArguments"] == ["/opt/nsf/asr-launcher", "--foreground"]


@pytest.mark.parametrize("name,argv,environment", [
    ("trivial", ["/bin/sh", "/tmp/agent.sh", "exit1"], None),
    ("service", ["/Users/person/neuroscifi/.venv/bin/python", "-P", "-m", "launcher", "--bind", "127.0.0.1"],
     {"HF_HUB_OFFLINE": "1", "PYTORCH_ENABLE_MPS_FALLBACK": "1"})])
def test_the_rendered_agents_are_the_goldens_and_read_back_whole(name, argv, environment):
    a = launchd.Launchd(uid=501, home="/Users/person")
    text = a.render(a.plist(name, argv, environment=environment))
    assert text == (GOLDEN / f"{name}.plist").read_bytes()
    assert plistlib.loads(text) == a.plist(name, argv, environment=environment)
    assert text.startswith(b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist')


def test_install_writes_the_agent_and_a_private_log_folder_and_loads_nothing(tmp_path):
    a = agent(tmp_path)
    old = os.umask(0)
    try:
        path = a.install("tts", ["/bin/true"])
    finally:
        os.umask(old)
    assert path == tmp_path / "home" / "Library" / "LaunchAgents" / "neuroscifi.tts.plist"
    assert stat.S_IMODE(path.stat().st_mode) == 0o644
    assert stat.S_IMODE(a.logs_dir().stat().st_mode) == 0o700
    assert plistlib.loads(path.read_bytes())["Label"] == "neuroscifi.tts"
    assert not list(path.parent.glob("*.tmp"))
    a.install("tts", ["/bin/false"])                                     # replaced whole
    assert plistlib.loads(path.read_bytes())["ProgramArguments"] == ["/bin/false"]
    assert a.is_enabled("neuroscifi.tts") and not a.is_enabled("neuroscifi.asr")


def test_start_is_bootstrap_and_a_deliberate_stop_is_bootout(tmp_path):
    a = agent(tmp_path)
    assert a.start_argv("neuroscifi.tts") == ["launchctl", "bootstrap", "gui/501",
                                              str(a.agents_dir() / "neuroscifi.tts.plist")]
    assert a.stop_argv("neuroscifi.tts") == ["launchctl", "bootout", "gui/501/neuroscifi.tts"]
    assert a.restart_argv("neuroscifi.tts") == ["launchctl", "kickstart", "-k", "gui/501/neuroscifi.tts"]
    assert a.logs_argv("neuroscifi.tts")[-1] == str(a.logs_dir() / "tts.log")


def test_state_comes_from_the_launchers_pid_file_never_from_launchctl(tmp_path):
    a = agent(tmp_path)
    name = "neuroscifi.model"
    assert a.state(name) == "stopped" and not a.is_active(name, run=None)             # no pid file
    pid = a.pid_file(name)
    pid.parent.mkdir(parents=True)
    pid.write_text(f"{os.getpid()} 1700000000\n")
    assert a.state(name) == "running" and a.is_active(name)
    assert a.state(name, alive=lambda p: False) == "stopped"
    assert isinstance(a.state(name, alive=lambda p: None), Unreadable)               # another account's process
    pid.write_text("not a number")
    assert isinstance(a.state(name), Unreadable) and not a.is_active(name)
    pid.write_text("1")
    assert isinstance(a.state(name), Unreadable)
    assert a.state("neuroscifi-vllm.service") == "stopped"                            # a systemd unit's name
    assert a.state(None) == "stopped" and not a.is_enabled(None)


def test_a_log_past_its_size_is_copied_then_emptied_while_its_writer_keeps_it_open(tmp_path):
    """launchd keeps the file it opened (for appending): a rename would leave the agent writing to <log>.1."""
    a = agent(tmp_path)
    a.install("asr", ["/bin/true"])
    log = a.logs_dir() / "asr.log"
    with open(log, "ab", buffering=0) as writer:                   # the agent's open log, as launchd holds it
        writer.write(b"x" * 100)
        assert not a.rotate("asr", keep=100)
        writer.write(b"y")
        assert a.rotate("asr", keep=100)
        writer.write(b"after\n")
    assert (a.logs_dir() / "asr.log.1").read_bytes() == b"x" * 100 + b"y"
    assert log.read_bytes() == b"after\n"                          # the same file, emptied and written on
    assert stat.S_IMODE((a.logs_dir() / "asr.log.1").stat().st_mode) == 0o600
    assert not a.rotate("missing")


class FakeLaunchctl:
    """launchctl as a fake: `loaded` is what launchd holds; bootstrap of a loaded agent fails as launchd's does
    (exit 5, 'Input/output error'), and bootout of an unloaded one with 113."""

    def __init__(self, loaded=(), fail=()):
        self.loaded, self.fail, self.calls = set(loaded), set(fail), []

    def __call__(self, argv, timeout):
        self.calls.append(list(argv))
        verb, target = argv[1], argv[-1]
        label = target.rsplit("/", 1)[-1].removesuffix(".plist")
        if verb in self.fail:
            return subprocess.CompletedProcess(argv, 1, "", f"{verb} failed: 1: Operation not permitted")
        if verb == "print":
            return subprocess.CompletedProcess(argv, 0 if label in self.loaded else 113, "", "")
        if verb == "bootstrap":
            if label in self.loaded:
                return subprocess.CompletedProcess(argv, 5, "", "Bootstrap failed: 5: Input/output error")
            self.loaded.add(label)
            return subprocess.CompletedProcess(argv, 0, "", "")
        if verb == "bootout":
            if label not in self.loaded:
                return subprocess.CompletedProcess(argv, 113, "", "Boot-out failed: 113: Could not find service")
            self.loaded.discard(label)
            return subprocess.CompletedProcess(argv, 0, "", "")
        if verb == "kickstart":
            return subprocess.CompletedProcess(argv, 0 if label in self.loaded else 113, "", "")
        raise AssertionError(argv)


def test_start_bootstraps_an_unloaded_agent_and_kickstarts_a_loaded_one(tmp_path):
    a = agent(tmp_path)
    a.install("tts", ["/bin/true"])
    fake = FakeLaunchctl()
    out = a.start("neuroscifi.tts", run=fake)
    assert out == {"ok": True, "did": "bootstrap", "detail": "loaded and started"}
    assert fake.calls == [["launchctl", "print", "gui/501/neuroscifi.tts"], a.start_argv("neuroscifi.tts")]
    fake.calls.clear()
    again = a.start("neuroscifi.tts", run=fake)
    assert again["ok"] and again["did"] == "kickstart"
    assert fake.calls[-1] == ["launchctl", "kickstart", "gui/501/neuroscifi.tts"]          # no -k: never killed


def test_already_loaded_counts_as_started(tmp_path):
    """Loaded between the question and the bootstrap (another start, or a login): bootstrap fails, launchd has it."""
    a = agent(tmp_path)
    a.install("tts", ["/bin/true"])
    fake = FakeLaunchctl()
    answers = iter([113])                                  # print says not loaded once, then the truth

    def racing(argv, timeout):
        if argv[1] == "print" and (code := next(answers, None)) is not None:
            fake.loaded.add("neuroscifi.tts")
            return subprocess.CompletedProcess(argv, code, "", "")
        return fake(argv, timeout)
    out = a.start("neuroscifi.tts", run=racing)
    assert out == {"ok": True, "did": "bootstrap", "detail": "already loaded"}


def test_stop_boots_out_whenever_installed_and_not_loaded_counts_as_stopped(tmp_path):
    a = agent(tmp_path)
    fake = FakeLaunchctl(loaded={"neuroscifi.asr"})
    assert a.stop("neuroscifi.asr", run=fake) == {"ok": True, "did": None, "detail": "not installed"}
    assert fake.calls == []                                # nothing asked of launchd for an agent not installed
    a.install("asr", ["/bin/true"])
    assert a.stop("neuroscifi.asr", run=fake)["detail"] == "stopped" and "neuroscifi.asr" not in fake.loaded
    assert a.stop("neuroscifi.asr", run=fake) == {"ok": True, "did": "bootout", "detail": "was not loaded"}


def test_a_launchctl_failure_is_said_not_hidden(tmp_path):
    a = agent(tmp_path)
    a.install("asr", ["/bin/true"])
    out = a.start("neuroscifi.asr", run=FakeLaunchctl(fail={"bootstrap"}))
    assert not out["ok"] and "exit status 1" in out["detail"] and "Operation not permitted" in out["detail"]
    stopped = a.stop("neuroscifi.asr", run=FakeLaunchctl(loaded={"neuroscifi.asr"}, fail={"bootout"}))
    assert not stopped["ok"] and "bootout gave exit status 1" in stopped["detail"]
    assert not a.start("neuroscifi.missing", run=FakeLaunchctl())["ok"]


def test_loaded_reads_the_exit_status_only(tmp_path):
    a = agent(tmp_path)
    says = lambda code, out="": (lambda argv, timeout: subprocess.CompletedProcess(argv, code, out, ""))  # noqa: E731
    assert a.loaded("neuroscifi.x", run=says(0)) is True
    assert a.loaded("neuroscifi.x", run=says(113, "state = running")) is False
    assert isinstance(a.loaded("neuroscifi.x", run=says(125)), Unreadable)
    assert not a.is_active("neuroscifi.x", run=says(0))           # loaded is never "running"


def test_the_pid_file_follows_xdg_state_home_and_a_callers_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    a = launchd.Launchd(uid=501)
    assert a.pid_file("neuroscifi.model") == tmp_path / "state" / "neuroscifi" / "run" / "neuroscifi.model.pid"
    given = tmp_path / "other"
    assert a.pid_file("neuroscifi.model", home=given) == given / ".local" / "state" / "neuroscifi" / "run" / \
        "neuroscifi.model.pid"
    pid = a.pid_file("neuroscifi.model", home=given)
    pid.parent.mkdir(parents=True)
    pid.write_text(str(os.getpid()))
    assert a.is_active("neuroscifi.model", home=given) and not a.is_active("neuroscifi.model")
    assert launchd.Launchd(uid=501, state=tmp_path / "s").pid_file("x") == tmp_path / "s" / "neuroscifi" / "run" / \
        "x.pid"


def test_the_stack_asks_launchd_with_its_hosts_home_and_never_runs_a_command(tmp_path):
    """On a Mac the stack's units (systemd names, or none) are not launchd labels: nothing is read or run."""
    fake = FakeDocker(everything_running(), all_images(tmp_path))
    host = make_host(tmp_path, fake)
    mac = machine.Machine(kernel="darwin", adapters="darwin", facts=None, isolation=None,
                          supervision=launchd.Launchd(uid=501, home=tmp_path / "nowhere"), seams=("supervision",))
    with machine.use(mac):
        assert services._active(host, idle._services()["vllm"]) is False
        assert services._enabled(host, idle._services()["vllm"]) is False
    assert fake.calls == []


def test_the_darwin_machine_supplies_supervision():
    darwin = select.build("darwin")
    assert "supervision" in darwin.seams and isinstance(darwin.supervision, launchd.Launchd)
    assert "supervision" in select.build("linux").seams
