"""neuroscifi.stack.services: preflight, status, bring-up, stop and wait of the four stack services, against a fake
docker (tests/stack_fakes.py). No test reaches real docker, a real run.sh or the network (tests/conftest.py)."""
import json

import pytest

from neuroscifi.resources import idle
from neuroscifi.stack import services, weights
from stack_fakes import GIB, FakeDocker, everything_running

PLENTY = {"total_bytes": 128 * GIB, "available_bytes": 100 * GIB}


def install(root, *names):
    """Sparse files at the catalog's sizes: what status checks (by size, nothing is read)."""
    for name in names:
        for folder in weights.folders(name):
            for item in weights.catalog()[folder]["files"]:
                path = root / folder / item["path"]
                path.parent.mkdir(parents=True, exist_ok=True)
                with open(path, "wb") as fh:
                    fh.truncate(item["size"])


@pytest.fixture
def models(tmp_path):
    root = tmp_path / "models"
    install(root, "model", "memory", "voice")
    return root


def all_images(tmp_path):
    host = services.Host(runner=FakeDocker(), which=lambda n: n, models=tmp_path, home=tmp_path)
    return {image["ref"] for name in services.NAMES for image in services.images(name, host)}


def make_host(tmp_path, fake, *, models=None, which=None, memory=None, disk=None, clock=None):
    ticks = iter(range(0, 10 ** 6, 5))
    return services.Host(runner=fake, which=which or (lambda n: f"/usr/bin/{n}"), memory=memory or (lambda: PLENTY),
                         disk=disk or (lambda path: 900 * GIB), sleep=lambda s: None,
                         monotonic=clock or (lambda: next(ticks)), models=models or tmp_path / "models",
                         home=tmp_path / "home")


def test_the_guard_refuses_the_real_runner_and_the_real_network():
    with pytest.raises(pytest.fail.Exception, match="real command runner"):
        services._run(["docker", "ps"], 5)
    with pytest.raises(pytest.fail.Exception, match="real network"):
        weights._open(object(), 5)


def test_the_four_names_cover_resources_idle_services_and_no_command_is_copied():
    assert services.NAMES == ("search", "model", "memory", "voice")
    assert services.ON_DEMAND == ("vision",) and tuple(services.STACK) == services.NAMES + services.ON_DEMAND
    parts = [part for name in services.STACK for part in services.STACK[name].parts]
    assert sorted(parts) == sorted(idle._build_services())          # every idle service is in exactly one
    assert [n for n, svc in idle._build_services().items() if svc.on_demand] == ["vision"]
    # the commands are idle's table: the very Service objects, and no start, stop or wait command of its own
    assert all(services._parts(name)[i] is idle._services()[part] for name in services.STACK
               for i, part in enumerate(services.STACK[name].parts))
    import inspect
    source = inspect.getsource(services)
    for verb in ("start", "stop", "wait"):
        assert f'run.sh", "{verb}"' not in source and f"run.sh {verb}" not in source.replace("`run.sh start`", "")


def test_running_healthy_containers_read_as_ready(tmp_path, models):
    fake = FakeDocker(everything_running(), all_images(tmp_path))
    host = make_host(tmp_path, fake, models=models)
    for name in services.NAMES:
        out = services.status(name, host)
        assert out["state"] == "ready" and out["plain"] == "ready", out
        assert out["fix"] is None
    assert not fake.changed_anything()
    assert len(fake.commands("docker", "info")) == 1                 # one docker info per Host


@pytest.mark.parametrize("box,expected", [({"status": "running", "health": "starting"}, "starting"),
                                          ({"status": "running", "health": "unhealthy"}, "failing"),
                                          ({"status": "restarting", "health": "starting"}, "failing"),
                                          ({"status": "exited", "health": "unhealthy"}, "stopped")])
def test_container_states_map_to_plain_states(tmp_path, models, box, expected):
    fake = FakeDocker({"neuroscifi-vllm": box}, all_images(tmp_path))
    out = services.status("model", make_host(tmp_path, fake, models=models))
    assert out["state"] == expected
    assert out["plain"] == services.STATES[expected]
    if expected == "failing":
        assert out["fix"] == "nsf services restart model" and "docker logs neuroscifi-vllm" in out["detail"]


def test_a_stopped_part_makes_the_service_stopped_and_names_the_part(tmp_path, models):
    running = everything_running()
    del running["neuroscifi-voice-tts"]
    out = services.status("voice", make_host(tmp_path, FakeDocker(running, all_images(tmp_path)), models=models))
    assert out["state"] == "stopped" and out["detail"] == "speech synthesis stopped"
    assert out["fix"] == "nsf services start voice"


def test_missing_weights_and_images_read_as_not_installed_with_the_download_size(tmp_path):
    fake = FakeDocker({}, set())
    host = make_host(tmp_path, fake, models=tmp_path / "empty")
    out = services.status("model", host)
    assert out["state"] == "not_installed"
    assert out["plain"] == "not installed (missing the weights and the image)"
    assert out["missing"]["weights"] == ["qwen3-30b-a3b-instruct-2507-fp8"]
    assert out["missing"]["download_bytes"] == weights.total_bytes("qwen3-30b-a3b-instruct-2507-fp8")
    assert "31.2 GB of weights" in out["detail"] and out["fix"] == "nsf services fetch model --yes"   # no setup record
    search = services.status("search", host)
    assert search["state"] == "not_installed" and search["plain"] == "not installed (missing the image)"


def test_a_partial_download_counts_only_what_is_still_to_fetch(tmp_path):
    root = tmp_path / "models"
    item = weights.catalog()["kokoro-82m"]["files"][0]
    (root / "kokoro-82m").mkdir(parents=True)
    (root / "kokoro-82m" / (item["path"] + ".part")).write_bytes(b"x" * 100)
    assert weights.still_to_fetch("kokoro-82m", root) == weights.total_bytes("kokoro-82m") - 100


@pytest.mark.parametrize("which,info,code,words", [
    (lambda n: None, None, "no_docker", "Docker is not installed"),
    (None, "permission denied while trying to connect to the Docker daemon socket", "docker_denied",
     "may not use it"),
    (None, "Cannot connect to the Docker daemon at unix:///var/run/docker.sock", "docker_down", "not running"),
])
def test_docker_problems_read_as_cannot_run_with_the_reason(tmp_path, models, which, info, code, words):
    fake = FakeDocker({}, set(), info=info)
    host = make_host(tmp_path, fake, models=models, which=which)
    for name in services.NAMES:
        out = services.status(name, host)
        assert out["state"] == "cannot_run" and out["reason"] == code and words in out["detail"]
        assert out["plain"].startswith("cannot run here (")
        check = services.preflight(name, host)
        assert not check["ok"] and check["code"] == code
    if code == "no_docker":
        assert fake.calls == []                  # nothing is run where there is no docker


def test_without_an_nvidia_cdi_device_the_gpu_services_cannot_run_and_search_can(tmp_path, models):
    info = {"ServerVersion": "29", "DiscoveredDevices": [{"Source": "cdi", "ID": "vendor.com/fpga=all"}]}
    host = make_host(tmp_path, FakeDocker({}, all_images(tmp_path), info=info), models=models,
                     which=lambda n: None if n == "nvidia-ctk" else n)
    for name in ("model", "memory", "voice"):
        out = services.status(name, host)
        assert out["state"] == "cannot_run" and out["reason"] == "no_gpu", out
        assert out["fix"] == f"nsf setup --without {name}"
    assert services.status("search", host)["state"] == "stopped"
    with_ctk = make_host(tmp_path, FakeDocker({}, set(), info=info), models=models)
    assert services.preflight("model", with_ctk)["fix"] == "sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml"


def test_an_older_docker_is_asked_through_its_cdi_spec_folder(tmp_path, models):
    folder = tmp_path / "cdi"
    folder.mkdir()
    info = {"ServerVersion": "27.5", "CDISpecDirs": [str(folder)]}
    host = make_host(tmp_path, FakeDocker({}, set(), info=info), models=models)
    assert host.gpu()["ok"] is False
    (folder / "nvidia.yaml").write_text("cdiVersion: 0.5.0\nkind: nvidia.com/gpu\ndevices:\n- name: '0'\n"
                                        "- name: all\n  containerEdits: {}\n")
    host = make_host(tmp_path, FakeDocker({}, set(), info=info), models=models)
    assert host.gpu()["ok"] is True and "nvidia.yaml" in host.gpu()["how"]


def test_preflight_refuses_a_start_that_would_leave_too_little_memory(tmp_path, models):
    tight = {"total_bytes": 128 * GIB, "available_bytes": 40 * GIB}
    host = make_host(tmp_path, FakeDocker({}, all_images(tmp_path)), models=models, memory=lambda: tight)
    check = services.preflight("model", host)
    assert check["code"] == "low_memory" and "not enough free memory" in check["detail"]
    assert services.status("model", host)["reason"] == "low_memory"
    assert services.preflight("memory", host)["ok"]                     # 4.4 GiB fits


def test_a_running_service_does_not_count_its_own_memory_again(tmp_path, models):
    tight = {"total_bytes": 128 * GIB, "available_bytes": 10 * GIB}
    host = make_host(tmp_path, FakeDocker(everything_running(), all_images(tmp_path)), models=models,
                     memory=lambda: tight)
    assert services.status("model", host)["state"] == "ready"
    assert services.preflight("model", host)["ok"]


def test_preflight_refuses_a_download_the_disk_cannot_hold(tmp_path):
    host = make_host(tmp_path, FakeDocker({}, all_images(tmp_path)), models=tmp_path / "empty",
                     disk=lambda path: 20 * GIB)
    check = services.preflight("model", host)
    assert check["code"] == "low_disk" and "31.2 GB" in check["detail"]
    assert services.preflight("search", host)["ok"]


def test_ensure_never_touches_a_healthy_container(tmp_path, models):
    fake = FakeDocker(everything_running(), all_images(tmp_path))
    host = make_host(tmp_path, fake, models=models)
    for name in services.NAMES:
        out = services.ensure(name, host, db=tmp_path / "db.sqlite", consent=True)
        assert out["status"] == "already done" and out["state"] == "ready"
    assert not fake.changed_anything(), fake.calls


def test_ensure_starts_only_the_stopped_part(tmp_path, models):
    running = everything_running()
    del running["neuroscifi-voice-tts"]
    fake = FakeDocker(running, all_images(tmp_path))
    out = services.ensure("voice", make_host(tmp_path, fake, models=models))
    assert out["status"] == "done", out
    assert [c[2:] for c in fake.commands("start")] == [["start", "tts"]]
    assert not fake.commands("start", "asr") and not fake.commands("stop")


def test_ensure_starts_the_single_memory_server_once_for_both_models(tmp_path, models):
    fake = FakeDocker({}, all_images(tmp_path), after_start="starting")
    out = services.ensure("memory", make_host(tmp_path, fake, models=models))
    assert out["status"] == "done", out
    assert len(fake.commands("start")) == 1 and fake.commands("wait", "embed") and fake.commands("wait", "rerank")
    assert services.status("memory", make_host(tmp_path, fake, models=models))["state"] == "ready"


def test_ensure_starts_a_stopped_unit_as_its_unit(tmp_path, models):
    fake = FakeDocker({}, all_images(tmp_path))
    fake.enabled.add("neuroscifi-vllm.service")
    assert services.ensure("model", make_host(tmp_path, fake, models=models))["status"] == "done"
    assert fake.commands("systemctl", "--no-ask-password", "start", "neuroscifi-vllm.service")
    assert not fake.commands("vllm/run.sh", "start")


def test_a_starting_service_is_waited_for_and_not_started_again(tmp_path, models):
    fake = FakeDocker({"neuroscifi-vllm": {"status": "running", "health": "starting"}}, all_images(tmp_path))
    out = services.ensure("model", make_host(tmp_path, fake, models=models), timeout=30)
    assert out["status"] == "done"
    assert fake.commands("wait", "30") and not fake.commands("start")


def test_without_consent_nothing_is_fetched(tmp_path, monkeypatch):
    fake = FakeDocker({}, set())
    host = make_host(tmp_path, fake, models=tmp_path / "empty")
    monkeypatch.setattr(weights, "_open", lambda *a: pytest.fail("fetched without consent"))
    for name in services.NAMES:
        out = services.ensure(name, host, db=tmp_path / "db.sqlite")
        assert out["status"] == "needs attention" and out["state"] == "not_installed", out
        assert out["fix"] == f"nsf services fetch {name} --yes" and "needs your yes" in out["detail"]
        assert out["download_bytes"] + out["image_bytes"] > 0
    assert not fake.changed_anything(), fake.calls
    start = services.start("model", host)
    assert start["status"] == "needs attention" and start["fix"] == "nsf services fetch model --yes"


def tiny_catalog(service="model"):
    import hashlib
    body = b"weights of a tiny model\n" * 10
    return body, {"tiny": {"service": service, "repo": "org/tiny", "revision": "a" * 40, "licence": "MIT",
                           "files": [{"path": "model.bin", "size": len(body),
                                      "sha256": hashlib.sha256(body).hexdigest()}]}}


class Body:
    def __init__(self, data, status=200):
        self.data, self.status, self.headers = data, status, {"Content-Length": str(len(data))}

    def read(self, n):
        chunk, self.data = self.data[:n], self.data[n:]
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_with_consent_ensure_downloads_pulls_starts_and_reports_progress(tmp_path, monkeypatch):
    body, cat = tiny_catalog()
    monkeypatch.setattr(weights, "catalog", lambda: cat)
    asked = []
    monkeypatch.setattr(weights, "_open", lambda request, timeout: asked.append(request.full_url) or Body(body))
    fake = FakeDocker({}, set())
    events = []
    out = services.ensure("model", make_host(tmp_path, fake), consent=True, progress=events.append)
    assert out["status"] == "done" and out["fetched_bytes"] == len(body), out
    assert asked == [f"https://huggingface.co/org/tiny/resolve/{'a' * 40}/model.bin"]
    assert (tmp_path / "models" / "tiny" / "model.bin").read_bytes() == body
    assert fake.commands("docker", "pull") and fake.commands("vllm/run.sh", "start")
    assert [e["stage"] for e in events][:2] == ["download", "download"] and "image" in [e["stage"] for e in events]
    assert all(e["service"] == "model" and e["text"] for e in events)


def test_voice_images_are_built_by_the_deploy_script(tmp_path, models):
    images = all_images(tmp_path) - {"neuroscifi-voice-asr:0.7.0", "neuroscifi-voice-tts:0.7.0"}
    fake = FakeDocker({}, images)
    host = make_host(tmp_path, fake, models=models)
    assert services.status("voice", host)["missing"]["images"] == ["neuroscifi-voice-asr:0.7.0",
                                                                   "neuroscifi-voice-tts:0.7.0"]
    out = services.ensure("voice", host, consent=True)
    assert out["status"] == "done", out
    assert len(fake.commands("voice/run.sh", "build")) == 1 and not fake.commands("docker", "pull")


def test_a_failed_start_needs_attention_and_names_the_command(tmp_path, models):
    fake = FakeDocker({}, all_images(tmp_path), fail={"start"})
    out = services.ensure("model", make_host(tmp_path, fake, models=models))
    assert out["status"] == "needs attention" and out["fix"] == "nsf services start model"
    assert "did not start" in out["detail"]


def test_the_search_engine_needs_the_database_to_start(tmp_path, models):
    fake = FakeDocker({}, all_images(tmp_path))
    host = make_host(tmp_path, fake, models=models)
    out = services.ensure("search", host)
    assert out["status"] == "needs attention" and "--db" in out["fix"] and not fake.changed_anything()
    out = services.ensure("search", host, db=tmp_path / "db.sqlite")
    assert out["status"] == "done", out
    started = fake.commands("searxng", "start")
    assert started and started[0][-2:] == ["--db", str(tmp_path / "db.sqlite")]


def test_an_unloaded_service_is_left_unloaded_unless_asked(tmp_path, models):
    db = tmp_path / "db.sqlite"
    policy = idle.Idle(db)
    with policy._state() as data:
        data["services"]["vllm"] = {"state": "unloaded", "by": "idle policy", "at": 1.0}
    fake = FakeDocker({}, all_images(tmp_path))
    host = make_host(tmp_path, fake, models=models)
    out = services.status("model", host, db=db)
    assert out["state"] == "unloaded" and out["plain"] == "unloaded while idle"
    assert services.ensure("model", host, db=db)["status"] == "already done" and not fake.changed_anything()
    assert services.start("model", host, db=db)["status"] == "done" and fake.commands("vllm/run.sh", "start")


def test_stop_uses_the_deploy_script_or_the_active_unit(tmp_path, models):
    fake = FakeDocker(everything_running(), all_images(tmp_path))
    fake.active.add("neuroscifi-voice-asr.service")
    host = make_host(tmp_path, fake, models=models)
    assert services.stop("model", host)["status"] == "done"
    assert fake.commands("vllm/run.sh", "stop")
    assert services.stop("model", host)["status"] == "already done"
    assert services.stop("voice", host)["status"] == "done"
    assert fake.commands("systemctl", "stop", "neuroscifi-voice-asr.service")
    assert fake.commands("voice/run.sh", "stop", "tts") and not fake.commands("voice/run.sh", "stop", "asr")


def test_the_search_engine_stops_without_a_database(tmp_path, models):
    fake = FakeDocker(everything_running(), all_images(tmp_path))
    out = services.stop("search", make_host(tmp_path, fake, models=models))
    assert out["status"] == "done" and fake.commands("docker", "stop", "neuroscifi-searxng")


def test_restart_stops_then_starts(tmp_path, models):
    fake = FakeDocker(everything_running(), all_images(tmp_path))
    out = services.restart("model", make_host(tmp_path, fake, models=models))
    assert out["status"] == "done"
    verbs = [c[2] for c in fake.calls if c[0] == "bash"]
    assert verbs[:2] == ["stop", "start"]


def test_wait_reports_a_service_that_is_not_coming(tmp_path, models):
    fake = FakeDocker({}, all_images(tmp_path))
    out = services.wait("model", make_host(tmp_path, fake, models=models))
    assert out["status"] == "needs attention" and out["state"] == "stopped" and not fake.changed_anything()
    fake = FakeDocker({"neuroscifi-searxng": {"status": "running", "health": "starting"}}, all_images(tmp_path))
    out = services.wait("search", make_host(tmp_path, fake, models=models), timeout=10)
    assert out["status"] == "needs attention" and out["state"] == "starting"


def test_status_json_is_serialisable(tmp_path, models):
    host = make_host(tmp_path, FakeDocker(everything_running(), all_images(tmp_path)), models=models)
    json.dumps([services.status(name, host) for name in services.NAMES])
