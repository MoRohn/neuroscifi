"""The vision model as an optional, on-demand service (NERVOUS lane N4v; resources/idle.py `Service.on_demand`,
stack/services.py ON_DEMAND): never part of the stack, `nsf start` or setup; started by the call that needs it when
the memory check lets it (a refusal is one plain sentence and starts nothing); stopped by the idle pass once idle
(10 minutes unless the owner set a timeout); the owner's unload stands; fetched only by name and after a yes.
A fake docker / run.sh host and temporary folders: nothing here starts a container or downloads anything."""
from datetime import datetime, timezone
import json
import subprocess

import pytest

from neuroscifi import cli
from neuroscifi.instance import store
from neuroscifi.resources import idle
from neuroscifi.stack import services, weights
from stack_fakes import GIB, FakeDocker, everything_running
from test_stack_services import all_images, install

T0 = 1_795_200_000.0
MIN = 60.0
VISION = "neuroscifi-vision"


class Host:
    """docker inspect and deploy/*/run.sh start|stop|wait, with a clock; the vision container starts in 41 s."""

    def __init__(self):
        self.now = T0
        self.running = {"neuroscifi-vllm": T0 - 3600}
        self.calls = []
        self.available = 90 * GIB

    def __call__(self, argv, timeout):
        argv = [str(a) for a in argv]
        self.calls.append(argv)
        if argv[:2] == ["docker", "inspect"]:
            if argv[-1] not in self.running:
                return subprocess.CompletedProcess(argv, 1, "Error: No such object")
            started = datetime.fromtimestamp(self.running[argv[-1]], timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
            return subprocess.CompletedProcess(argv, 0, f"true {started}.000000000Z\n")
        if argv[0] == "bash" and argv[1].endswith("deploy/vision/run.sh"):
            if argv[2] == "start":
                self.running[VISION] = self.now
                self.available -= 20 * GIB
            elif argv[2] == "stop":
                if self.running.pop(VISION, None) is not None:
                    self.available += 20 * GIB
            elif argv[2] == "wait":
                self.now += 41.0
            return subprocess.CompletedProcess(argv, 0, "")
        return subprocess.CompletedProcess(argv, 127, f"unexpected {argv}")

    def vision_calls(self):
        return [c[2:] for c in self.calls if c[0] == "bash" and c[1].endswith("deploy/vision/run.sh")]


@pytest.fixture
def host(tmp_path, monkeypatch):
    monkeypatch.delenv("NSF_WAKE_DIR", raising=False)
    fake = Host()
    path = tmp_path / "i.sqlite"
    store.create(path, T0 - 7200).close()

    def make():
        return idle.Idle(path, runner=fake, clock=lambda: fake.now, monotonic=lambda: fake.now,
                         metrics=lambda url: {"in_flight": 0.0, "served": 1.0}, ready=lambda url: True,
                         sleep=lambda s: None, sample=lambda: {"level": "ok", "reasons": []},
                         memory=lambda: {"total_bytes": 128 * GIB, "available_bytes": fake.available})
    fake.make, fake.path = make, path
    return fake


def test_the_vision_service_is_on_demand_and_the_only_one():
    svc = idle._build_services()["vision"]
    assert svc.on_demand and svc.idle_default_s == 600.0 and svc.unit is None and svc.documented_gib == 24.0
    assert svc.container == VISION and svc.metrics == "http://127.0.0.1:8826/metrics"
    assert [str(p) for p in svc.start] == ["bash", "{repo}/deploy/vision/run.sh", "start"]
    assert [n for n, s in idle._build_services().items() if s.on_demand] == ["vision"]


def test_off_until_used_its_policy_is_on_and_no_other_service_changes(host):
    p = host.make()
    assert p.timeouts()["vision"] is None and not any(v is not None for v in p.timeouts().values())
    assert p.policy_on("vision") and not p.policy_on("vllm")
    assert p.tick() == {"enabled": False, "decisions": {}}
    with idle.using(host.path, "vllm", purpose="chat", idle=p) as loaded:
        assert loaded is None
    assert host.calls == []


def test_the_first_call_starts_it_and_the_next_finds_it_running(host):
    p = host.make()
    with idle.using(host.path, "vision", purpose="vision_locate", idle=p) as loaded:
        assert loaded["action"] == "load" and loaded["seconds"] == 41.0
    assert host.vision_calls() == [["start"], ["wait", "600"]]
    entry = p.read()["services"]["vision"]
    assert entry["state"] == "loaded" and entry["by"] == "on demand"
    assert p.timeouts()["vision"] == 600.0                        # the idle pass runs while it is up
    with idle.using(host.path, "vision", purpose="vision_locate", idle=p) as loaded:
        assert loaded is None
    assert host.vision_calls() == [["start"], ["wait", "600"]]
    event = p.events()[-1]
    assert event["action"] == "load" and event["ok"] and "on demand: vision_locate" in event["reason"]


def test_the_memory_check_refuses_a_start_with_a_plain_sentence(host):
    host.available = 25 * GIB                                     # 24 GiB needed, 7.7 GiB must stay free
    p = host.make()
    with idle.using(host.path, "vision", purpose="vision_locate", idle=p) as loaded:
        assert loaded["action"] == "refused"
    assert loaded["why"].startswith("not enough memory to load the vision model: 25.0 GiB available, the vision "
                                    "model needs about 24.0 GiB")
    assert "must stay free (the critical threshold)" in loaded["why"]
    assert host.vision_calls() == [] and VISION not in host.running


def test_the_idle_pass_stops_it_after_ten_minutes_and_a_later_call_starts_it_again(host):
    p = host.make()
    with idle.using(host.path, "vision", purpose="vision_locate", idle=p):
        pass
    host.now += 9 * MIN
    assert p.tick()["decisions"]["vision"]["action"] == "none"
    host.now += 2 * MIN
    out = p.tick()
    assert out["decisions"]["vision"]["action"] == "unload" and VISION not in host.running
    assert host.vision_calls()[-1] == ["stop"] and p.unloaded_by_policy("vision")
    assert p.timeouts()["vision"] is None and p.tick() == {"enabled": False, "decisions": {}}
    with idle.using(host.path, "vision", purpose="vision_describe", idle=p) as loaded:
        assert loaded["action"] == "load"
    assert VISION in host.running


def test_the_owners_unload_stands_and_the_owners_timeout_wins(host):
    p = host.make()
    with idle.using(host.path, "vision", purpose="t", idle=p):
        pass
    p.unload("vision", reason="owner asked", by="owner")
    assert VISION not in host.running and not p.wanted("vision")
    with idle.using(host.path, "vision", purpose="t", idle=p) as loaded:
        assert loaded is None                                     # not started: the call then finds nothing there
    assert host.vision_calls()[-1] == ["stop"]
    p.load("vision", reason="owner asked")
    p.configure({"vision": None})                                 # off: once started it stays
    assert p.timeouts()["vision"] is None
    p.configure({"vision": 5 * MIN})
    assert p.timeouts()["vision"] == 300.0


def test_a_container_started_by_hand_is_recorded_and_stopped_once_idle(host):
    host.running[VISION] = T0
    p = host.make()
    assert not p.wanted("vision") and p.read()["services"]["vision"]["by"] == "found running"
    assert p.timeouts()["vision"] == 600.0
    host.now += 11 * MIN
    assert p.tick()["decisions"]["vision"]["action"] == "unload" and VISION not in host.running


# ---- the stack: named only, fetched after a yes ---------------------------------------------------------------------

@pytest.fixture
def stack(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("NSF_DB", raising=False)
    root = tmp_path / "models"
    install(root, "model", "memory", "voice")
    docker = FakeDocker(everything_running(), all_images(tmp_path))
    real = services.Host

    def make():
        return real(runner=docker, which=lambda n: n, memory=lambda: {"total_bytes": 128 * GIB,
                                                                       "available_bytes": 90 * GIB},
                    disk=lambda path: 900 * GIB, sleep=lambda s: None, models=root, home=tmp_path / "home")
    monkeypatch.setattr(services, "Host", make)
    docker.root = root
    return docker


def run(capsys, *argv):
    code = cli.main(["services", *argv])
    out = capsys.readouterr()
    return code, out.out, out.err


def test_the_stack_has_four_services_and_vision_is_named_only(stack, capsys):
    assert services.NAMES == ("search", "model", "memory", "voice") and services.ON_DEMAND == ("vision",)
    code, out, _ = run(capsys)
    assert code == 0 and len(out.splitlines()) == 4 and "vision" not in out
    code, out, _ = run(capsys, "status", "vision", "--json")
    report = json.loads(out)["services"][0]
    assert report["service"] == "vision" and report["state"] == "not_installed"
    assert report["fix"] == "nsf services fetch vision --yes"
    assert report["missing"]["weights"] == ["holo-3.1-9b"] and report["missing"]["download_bytes"] == 18_842_763_653
    assert not stack.changed_anything()
    code, _, err = run(capsys, "probe", "vision")
    assert code == 2 and "unknown service vision" in err


def test_fetch_without_a_yes_downloads_nothing(stack, capsys, monkeypatch):
    from neuroscifi import setup_cli
    monkeypatch.setattr(setup_cli, "_tty", lambda: False)
    monkeypatch.setattr(weights, "download", lambda *a, **k: pytest.fail("downloaded without a yes"))
    code, out, _ = run(capsys, "fetch", "vision")
    assert code != 0 and "needs your yes" in out and "nsf services fetch vision --yes" in out
    assert not stack.changed_anything()


def test_installed_and_stopped_is_its_resting_state(stack, capsys):
    install(stack.root, "vision")
    code, out, _ = run(capsys, "status", "vision", "--json")
    report = json.loads(out)["services"][0]
    assert report["state"] == "stopped" and report["fix"] is None
    assert "it starts when a step needs it and stops once idle" in report["detail"]
    code, out, _ = run(capsys, "start", "vision")
    assert code == 0 and stack.commands("vision/run.sh", "start") and VISION in stack.boxes
    code, out, _ = run(capsys, "stop", "vision")
    assert code == 0 and VISION not in stack.boxes


def test_the_env_files_and_settings_of_the_vision_deploy(tmp_path):
    host = services.Host(runner=FakeDocker(), which=lambda n: n, models=tmp_path, home=tmp_path)
    files = services._env_files("vision", host)
    assert files[0] == host.repo / "deploy" / "vision" / "vision.env"
    assert files[1] == tmp_path / ".config" / "neuroscifi" / "inference" / "vision.env"
    assert services.FOLDER_SETTINGS["holo-3.1-9b"] == "NSF_VISION_MODEL_DIR"
    assert services.IMAGE_SETTINGS["vision"] == (("NSF_VISION_IMAGE", "vllm", "pull"),)
