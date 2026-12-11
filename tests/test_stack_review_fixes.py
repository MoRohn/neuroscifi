"""The review fixes of the full install (code review H1-M5, L1-L11; security review M1-M3, L1-L6, I1-I3; the docs
lane's M-O), one test per defect, each failing before its fix: the deploy settings read as run.sh and the idle policy
read them, and nothing started or fetched when one cannot be read; `docker pull -- REF` of a pinned reference as the
only fetch; no module of the current folder; setup keeping what the owner turned off or left out; a unit's late
container; nsf start's watcher; the downloader; the sha256 check of weights in place; `nsf services fetch`; the
installer; Ctrl-C. No test reaches real docker, a real run.sh or the network (tests/conftest.py)."""
import errno
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

pytest.importorskip("cryptography")

from neuroscifi import cli, setup_cli, start_cli, stack  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.resources import idle  # noqa: E402
from neuroscifi.stack import cli as stack_cli, services, weights  # noqa: E402
from neuroscifi.webcortex import autonomy, state  # noqa: E402
from neuroscifi.webcortex.providers import searxng as sx  # noqa: E402
from stack_fakes import GIB, HEALTHY, FakeDocker, everything_running  # noqa: E402
from test_stack_services import PLENTY, Body, all_images, install, make_host, tiny_catalog  # noqa: E402
import test_stack_setup as stack_setup  # noqa: E402
from test_stack_setup import Wizard, record, setup, statuses, step  # noqa: E402

home, computer, configured = stack_setup.home, stack_setup.computer, stack_setup.configured     # its fixtures

ROOT = Path(__file__).resolve().parents[1]
DIGEST = "sha256:" + "f" * 64


@pytest.fixture
def models(tmp_path):
    root = tmp_path / "models"
    install(root, "model", "memory", "voice")
    return root


def override(tmp_path, kind, text):
    """The owner's override of a deploy env file, in the Host's home."""
    folder = {"model": "inference", "voice": "voice"}[kind]
    path = tmp_path / "home" / ".config" / "neuroscifi" / folder / f"{'vllm' if kind == 'model' else kind}.env"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


# ---- A: one reader of the deploy settings, and fail closed ---------------------------------------------------------
def test_a_quoted_memory_server_is_read_as_run_sh_and_the_idle_policy_read_it(tmp_path, models, monkeypatch):
    """Review H1: NSF_MEMORY_SERVER="vllm" in the owner's override read as `single` by the stack: healthy containers
    reported stopped, and `ensure` ran run.sh start embed, which replaces a healthy container."""
    idle._services()            # built now, as every other test sees it: monkeypatch puts this one back after
    folder = tmp_path / "memdir"
    folder.mkdir()
    (folder / "memory.env").write_text('NSF_MEMORY_SERVER="vllm"\n')
    monkeypatch.setenv("NSF_MEMORY_DIR", str(folder))
    monkeypatch.setattr(idle, "SERVICES", idle._build_services(), raising=False)     # the policy as it reads it
    assert idle.memory_settings()["server"] == "vllm"
    fake = FakeDocker({"neuroscifi-memory-embed": dict(HEALTHY), "neuroscifi-memory-rerank": dict(HEALTHY)},
                      all_images(tmp_path))
    host = make_host(tmp_path, fake, models=models)
    assert services._containers("memory", host) == ["neuroscifi-memory-embed", "neuroscifi-memory-rerank"]
    assert services.status("memory", host)["state"] == "ready"
    assert services.ensure("memory", host, wait_ready=False)["status"] == "already done"
    assert not fake.changed_anything(), fake.calls


def test_a_quoted_image_override_is_the_image_checked_and_nothing_is_pulled_without_a_yes(tmp_path, models):
    """Review H2 / security M1: a quoted NSF_VLLM_IMAGE override was not read, so a missing image looked present and
    run.sh start (which then pulled 39 GB) ran without consent."""
    new = "vllm/vllm-openai@" + DIGEST
    override(tmp_path, "model", f'NSF_VLLM_IMAGE="{new}"  # the owner\'s\n')
    fake = FakeDocker({}, all_images(tmp_path))                 # the repo's image only
    host = make_host(tmp_path, fake, models=models)
    assert [image["ref"] for image in services.images("model", host)] == [new]
    now = services.status("model", host)
    assert now["state"] == "not_installed" and now["missing"]["images"] == [new]
    out = services.ensure("model", host, wait_ready=False)
    assert out["status"] == "needs attention" and "needs your yes" in out["detail"]
    assert not fake.changed_anything(), fake.calls


@pytest.mark.parametrize("line,words", [
    ("NSF_VLLM_IMAGE=$(echo vllm/vllm-openai@sha256:x)", "cannot be read for certain"),
    ("NSF_VLLM_IMAGE=${BASE}@" + DIGEST, "cannot be read for certain"),
    ("unset NSF_VLLM_IMAGE", "cannot be read for certain"),
    ("NSF_VLLM_IMAGE=--help", "not pinned by digest"),
    ("NSF_VLLM_IMAGE=vllm/vllm-openai:latest", "not pinned by digest"),
    ("NSF_VLLM_MODEL_DIR=~/elsewhere", "cannot be read for certain"),
    ('NSF_VLLM_MODEL_DIR="/a folder/with a space"', "cannot be read for certain"),
])
def test_a_setting_that_cannot_be_read_for_certain_starts_and_fetches_nothing(tmp_path, line, words, monkeypatch):
    path = override(tmp_path, "model", line + "\n")
    fake = FakeDocker({}, all_images(tmp_path) | {"vllm/vllm-openai@" + DIGEST})
    host = services.Host(runner=fake, which=lambda n: f"/usr/bin/{n}", memory=lambda: PLENTY,
                         disk=lambda p: 900 * GIB, sleep=lambda s: None, home=tmp_path / "home")
    monkeypatch.setattr(weights, "download", lambda *a, **k: pytest.fail("fetched for an unreadable setting"))
    now = services.status("model", host)
    assert now["state"] == "not_installed" and words in now["detail"], now
    assert now["plain"] == "not installed (missing a setting it can read)" and now["fix"] is None
    if "certain" in words:
        assert f"line 1 of {path}" in now["detail"]
    for consent in (False, True):
        out = services.ensure("model", host, consent=consent)
        assert out["status"] == "needs attention" and words in out["detail"], out
    assert services.fetch("model", host)["status"] == "needs attention"
    assert not fake.changed_anything(), fake.calls
    assert not any(c[:2] == ["docker", "image"] and c[-1].startswith("-") for c in fake.calls)  # never an option


def test_an_unreadable_memory_server_setting_names_its_line_and_stop_stops_nothing(tmp_path, models, monkeypatch):
    folder = tmp_path / "memdir"
    folder.mkdir()
    (folder / "memory.env").write_text("NSF_MEMORY_SERVER=$(cat /etc/server)\n")
    monkeypatch.setenv("NSF_MEMORY_DIR", str(folder))
    fake = FakeDocker(everything_running(), all_images(tmp_path))
    host = make_host(tmp_path, fake, models=models)
    now = services.status("memory", host)           # its containers run and answer: shown so (review N7)
    assert now["state"] == "ready" and f"line 1 of {folder / 'memory.env'}" in now["detail"] and now["unsure"]
    assert services.stop("memory", host)["status"] == "needs attention"
    assert services.ensure("memory", host)["status"] == "already done"      # nothing started: it runs
    assert services.fetch("memory", host)["status"] == "needs attention"
    assert not fake.changed_anything(), fake.calls
    del fake.boxes["neuroscifi-memory"]             # not running: not installed, for certain, and nothing started
    now = services.status("memory", host)
    assert now["state"] == "not_installed" and f"line 1 of {folder / 'memory.env'}" in now["detail"]
    assert services.ensure("memory", host)["status"] == "needs attention"
    assert not fake.changed_anything(), fake.calls


# ---- B: docker pull is the only fetch ------------------------------------------------------------------------------
def test_an_image_is_pulled_only_as_docker_pull_dash_dash_a_pinned_reference(tmp_path, monkeypatch):
    body, cat = tiny_catalog()
    monkeypatch.setattr(weights, "catalog", lambda: cat)
    monkeypatch.setattr(weights, "_open", lambda request, timeout: Body(body))
    fake = FakeDocker({}, set())
    assert services.ensure("model", make_host(tmp_path, fake), consent=True)["status"] == "done"
    pulls = fake.commands("docker", "pull")
    assert pulls and all(c[2] == "--" and services.PINNED.match(c[3]) for c in pulls), pulls


@pytest.mark.parametrize("script", ["vllm", "memory"])
def test_every_docker_run_of_the_deploy_scripts_never_pulls(script):
    text = (ROOT / "deploy" / script / "run.sh").read_text()
    runs = [line.strip() for line in text.splitlines() if re.search(r"\bdocker run\b", line)
            and not line.strip().startswith("#")]
    assert runs and all(re.search(r'"\$\{(PORT_)?ARGS\[@\]\}"', line) for line in runs), runs
    starts = re.findall(r"\b(PORT_)?ARGS=\((?!\))([^ \n]+)", text)
    assert starts and all(first == "--pull=never" for _, first in starts), starts
    assert "docker pull $NSF_" in text and "need_image" in text


def test_the_vllm_print_shows_pull_never(tmp_path):
    folder = tmp_path / "m"
    folder.mkdir()
    (folder / "config.json").write_text("{}")
    conf = tmp_path / ".config" / "neuroscifi" / "inference"
    conf.mkdir(parents=True)
    (conf / "vllm.env").write_text(f"NSF_VLLM_MODEL_DIR={folder}\nNSF_VLLM_CACHE_DIR={tmp_path}/cache\n")
    done = subprocess.run(["bash", str(ROOT / "deploy" / "vllm" / "run.sh"), "print"], capture_output=True, text=True,
                          env={"PATH": os.environ["PATH"], "HOME": str(tmp_path)}, timeout=60)
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith("docker run -d --restart unless-stopped --pull=never --name neuroscifi-vllm ")


def test_searxng_runs_its_image_with_pull_never_and_says_how_to_get_it(tmp_path):
    assert sx.Container(config_dir=tmp_path).run_args()[:2] == ["run", "--pull=never"]
    seen = []

    def runner(argv, **kw):
        seen.append(argv)
        return subprocess.CompletedProcess(argv, 125 if argv[1] == "run" else 1, "", "No such image")
    (tmp_path / "settings.yml").write_text("use_default_settings: true\n")
    c = sx.Container(config_dir=tmp_path / "cfg", runner=runner, template=tmp_path / "settings.yml")
    with pytest.raises(sx.ProviderError, match=re.escape(f"docker pull {sx.IMAGE}")):
        c.prepare()
    assert seen[0][:3] == ["docker", "run", "--pull=never"] and not [a for a in seen if "pull" == a[1]]


# ---- C: never a module of the current folder -----------------------------------------------------------------------
def test_the_search_engine_commands_never_import_from_the_current_folder(tmp_path):
    """Security M2: `{py} -m neuroscifi.cli` without -P imported a neuroscifi/ folder of the current folder."""
    planted = tmp_path / "neuroscifi"
    planted.mkdir()
    (planted / "__init__.py").write_text("")
    (planted / "cli.py").write_text(f"open({str(tmp_path / 'ran')!r}, 'w').close()\n")
    for argv in (idle._services()["searxng"].start, idle._services()["searxng"].stop):
        assert argv[:4] == ("{py}", "-P", "-m", "neuroscifi.cli")
        done = subprocess.run([sys.executable, *argv[1:4], "--help"], cwd=tmp_path, capture_output=True, timeout=60)
        assert done.returncode == 0 and not (tmp_path / "ran").exists()


class FakePopen:
    made = []

    def __init__(self, argv, **kw):
        self.argv, self.kw, self.killed = argv, kw, False
        FakePopen.made.append(self)
        self.returncode = 0

    def communicate(self, timeout=None):
        if self.argv[0] == "interrupt":
            raise KeyboardInterrupt
        return "out", "err"

    def kill(self):
        self.killed = True


def test_the_stack_runner_runs_from_root_in_its_own_session_and_lets_a_command_finish(monkeypatch):
    """Security M2, review M2: cwd "/", a new session (a Ctrl-C reaches the caller only), and a Ctrl-C of the caller
    never kills a run.sh start half way."""
    real = services._run.real
    FakePopen.made = []
    monkeypatch.setattr(subprocess, "Popen", FakePopen)
    done = real(["bash", "run.sh", "start"], 5)
    assert (done.returncode, done.stdout, done.stderr) == (0, "out", "err")
    kw = FakePopen.made[0].kw
    assert kw["cwd"] == "/" and kw["start_new_session"] is True and kw["stdin"] == subprocess.DEVNULL
    assert "preexec_fn" not in kw
    with pytest.raises(KeyboardInterrupt):
        real(["interrupt"], 5)
    assert FakePopen.made[-1].killed is False


# ---- D: setup keeps what the owner turned off or left out ---------------------------------------------------------
def test_setup_keeps_web_access_off_when_the_owner_turned_it_off_and_then_autonomy_too(capsys, home):
    """Security M3: a later setup turned web access (and so research on its own) back on."""
    code, report, _ = setup(capsys, home, "--core")
    assert step(report, "web")["status"] == "done"
    assert cli.main(["web", "config", "--disable", "--db", str(home / "ind.sqlite")]) == 0
    db = store.open_existing(home / "ind.sqlite")
    try:
        autonomy.disable(db, 1.0, by="owner:cli")                  # then on again by hand, web still off
        state.set_config(db, {"autonomous": True}, 2.0, by="owner:cli")
        autonomy.record_switch(db, True, 2.0, by="owner:cli")
        autonomy.disable(db, 3.0, by="owner:cli")
        db.execute("UPDATE meta SET value=json_remove(value, '$.record.disabled_at') WHERE key=?",
                   (autonomy.META_KEY,))
        db.commit()
    finally:
        db.close()
    capsys.readouterr()
    code, report, _ = setup(capsys, home, "--core")
    web = step(report, "web")
    assert web["status"] == "already done" and web["detail"] == ("web access is kept off, as you chose (to turn web "
                                                                 "access on: nsf web config --enable)")
    auto = step(report, "autonomy")
    assert auto["status"] == "skipped" and auto["detail"].startswith("research on its own is kept off: web access is "
                                                                    "off")
    db = store.open_existing(home / "ind.sqlite")
    try:
        assert state.get_config(db).enabled is False and not autonomy.enabled(db)
    finally:
        db.close()


def test_a_fresh_individual_gets_web_access_and_pocket_research(capsys, home):
    code, report, _ = setup(capsys, home, "--core")
    assert step(report, "web")["detail"] == "web access and Pocket research are on"
    db = store.open_existing(home / "ind.sqlite")
    try:
        cfg = state.get_config(db)
        assert cfg.enabled and cfg.pocket_research
    finally:
        db.close()


def test_an_off_of_autonomy_is_recorded_even_when_it_was_off_and_setup_keeps_it(capsys, home):
    """Security L1: `nsf web config --no-autonomous` on a switch already off recorded nothing, so setup turned it
    on."""
    db = home / "ind.sqlite"
    assert cli.main(["init", "--db", str(db)]) == 0
    assert cli.main(["web", "config", "--no-autonomous", "--db", str(db)]) == 0
    capsys.readouterr()
    with store.open_existing(db) as conn:
        rec = autonomy.policy(conn)["record"]
    assert rec["disabled_at"] and rec["disabled_by"] == "owner:cli"
    auto = step(setup(capsys, home, "--core")[1], "autonomy")
    assert auto["status"] == "already done" and "kept off, as you chose" in auto["detail"]


def test_setup_remembers_what_was_left_out_until_with_or_full(capsys, home, computer, configured):
    """Amendment 1: a later `nsf setup` (and so the printed `nsf setup --yes`) keeps the parts left out."""
    pc = computer({})
    code, report, _ = setup(capsys, home, "--without", "voice", "--no-autonomy")
    assert code == 0 and record(home)["without"] == ["voice", "autonomy"] and report["without"] == ["voice", "autonomy"]
    code, report, _ = setup(capsys, home, "--yes")
    assert step(report, "voice")["detail"] == "left out as you chose (nsf setup --with voice brings it back)"
    assert step(report, "autonomy")["status"] == "skipped" and "left out as you chose" in step(report, "autonomy")[
        "detail"]
    assert record(home)["stack"] == ["search", "model", "memory"] and not pc.fake.commands("voice/run.sh")
    code, report, _ = setup(capsys, home, "--with", "voice")
    assert statuses(report)["voice"] == "done" and record(home)["without"] == ["autonomy"]
    code, report, _ = setup(capsys, home, "--full")
    assert record(home)["without"] == [] and statuses(report)["autonomy"] == "done"
    assert cli.main(["setup", "--with", "voice", "--without", "voice"]) == 2
    assert "do not go together" in capsys.readouterr().err


def test_a_core_install_is_kept_and_one_service_can_be_added_to_it(capsys, home, computer, configured):
    computer({})
    code, report, _ = setup(capsys, home, "--core")
    assert record(home)["profile"] == "core"
    voice = step(report, "voice")
    assert voice["detail"] == "--core: not part of the core install (nsf setup --full adds it, or nsf setup --with " \
                              "voice)"
    code, report, _ = setup(capsys, home)
    assert report["profile"] == "core" and report["stack"] == []
    assert step(report, "search")["detail"].startswith("not part of the core install you chose (nsf setup --full")
    code, report, _ = setup(capsys, home, "--with", "model")
    assert report["profile"] == "full" and report["stack"] == ["model"]
    assert record(home)["without"] == ["search", "memory", "voice", "vision"]


def test_a_version_1_record_is_core_for_services_and_start_and_setup_brings_the_stack(capsys, home, computer,
                                                                                   configured):
    computer()
    path = setup_cli.setup_record_path()
    path.parent.mkdir(parents=True, mode=0o700)
    path.write_text(json.dumps({"version": 1, "db": str(home / "ind.sqlite"), "services": []}))
    path.chmod(0o600)
    found = stack_cli.read_record(path)
    assert found["stack"] == [] == start_cli.stack_of(start_cli.load_record()) and found["profile"] == "core"
    code, report, _ = setup(capsys, home)                       # chose nothing: a setup now is the full one
    assert report["profile"] == "full" and report["stack"] == list(services.NAMES)


# ---- E: a unit's container comes a moment after systemctl start ----------------------------------------------------
def test_a_service_started_through_its_unit_is_waited_for_not_reported_stopped(tmp_path, models):
    """Review M1: the units are Type=simple; `systemctl start` returns before the container exists."""
    fake = FakeDocker({}, all_images(tmp_path))
    fake.enabled.add("neuroscifi-vllm.service")
    out = services.ensure("model", make_host(tmp_path, fake, models=models))
    assert out["status"] == "done" and out["state"] == "ready", out
    assert fake.commands("systemctl", "start", "neuroscifi-vllm.service") and fake.commands("vllm/run.sh", "wait")


def test_the_search_engine_started_through_its_unit_is_polled_with_a_grace(tmp_path, models):
    fake = FakeDocker({}, all_images(tmp_path))
    fake.enabled.add("neuroscifi-searxng.service")
    out = services.ensure("search", make_host(tmp_path, fake, models=models), db=tmp_path / "db.sqlite")
    assert out["status"] == "done" and out["state"] == "ready", out


def test_an_active_memory_unit_without_its_forwarder_gets_the_forwarder_and_no_second_server(tmp_path, models):
    """The reviewers' open question: an active unit whose port forwarder is gone. `systemctl start` of an active
    unit does nothing (setup then waited 2 x 600 s); the deploy's start keeps the running server and starts the
    forwarder alone."""
    running = everything_running()
    del running["neuroscifi-memory-ports"]
    fake = FakeDocker(running, all_images(tmp_path))
    fake.enabled.add("neuroscifi-memory.service")
    fake.active.add("neuroscifi-memory.service")
    out = services.ensure("memory", make_host(tmp_path, fake, models=models))
    assert out["status"] == "done", out
    assert fake.commands("memory/run.sh", "start") and not fake.commands("systemctl", "--no-ask-password", "start")


def test_the_watcher_waits_out_a_units_late_container(tmp_path, models):
    fake = FakeDocker({}, all_images(tmp_path), after_start="starting")
    fake.enabled.add("neuroscifi-vllm.service")
    lines = []

    class Polls:
        count = 0

        def is_set(self):
            return False

        def wait(self, s):
            Polls.count += 1
            if Polls.count == 2:
                fake.boxes["neuroscifi-vllm"]["health"] = "healthy"
            return Polls.count > 20
    start_cli._watch(["model"], None, lambda n, t: lines.append(t), Polls(), host=make_host(tmp_path, fake,
                                                                                            models=models), poll=0)
    assert lines == ["the local model is ready: answers and research are written on this computer"], lines


# ---- F: nsf start's watcher ----------------------------------------------------------------------------------------
def test_the_watcher_counts_the_memory_of_what_it_started_before(tmp_path, models):
    """Review M2: each preflight saw the free memory before the services started just before had loaded."""
    from neuroscifi.resources import monitor
    floor = monitor.thresholds(128 * GIB)["critical_below_bytes"]
    tight = {"total_bytes": 128 * GIB, "available_bytes": floor + int(44.1 * GIB) + 3 * GIB}   # the model, not voice
    fake = FakeDocker({}, all_images(tmp_path), after_start="starting")
    host = make_host(tmp_path, fake, models=models, memory=lambda: tight)
    lines = []

    class Stop:
        def is_set(self):
            return False

        def wait(self, s):
            return True
    start_cli._watch(["model", "voice"], None, lambda n, t: lines.append((n, t)), Stop(), host=host, poll=0)
    assert fake.commands("vllm/run.sh", "start") and not fake.commands("voice/run.sh", "start")
    said = dict(lines)
    assert "not enough free memory" in said["voice"] and "the services started just before" in said["voice"]


def test_a_start_of_an_unloaded_service_takes_the_load_lock_and_ends_unloaded(tmp_path, models, monkeypatch):
    """Review M3: `nsf services start` woke a service the idle policy unloaded but left it "unloaded by idle", and
    ran beside an idle reload."""
    db = tmp_path / "db.sqlite"
    policy = idle.Idle(db)
    with policy._state() as data:
        data["services"]["vllm"] = {"state": "unloaded", "by": "idle policy", "at": 1.0}
    locks = []
    real = idle._flock

    def flock(path, mode):
        locks.append(Path(path).name)
        return real(path, mode)
    monkeypatch.setattr(idle, "_flock", flock)
    fake = FakeDocker({}, all_images(tmp_path))
    out = services.start("model", make_host(tmp_path, fake, models=models), db=db)
    assert out["status"] == "done" and "idle-load-vllm.lock" in locks
    assert not idle.Idle(db).unloaded_by_policy("vllm")
    assert idle.Idle(db).read()["services"]["vllm"]["state"] == "loaded"


def test_a_failing_status_is_one_line_not_a_dead_thread(tmp_path, monkeypatch):
    monkeypatch.setattr(stack, "ensure", lambda name, host, **kw: {"status": "done", "state": "starting"})

    def broken(*a, **k):
        raise RuntimeError("docker answered nonsense")
    monkeypatch.setattr(stack, "status", broken)
    lines, seen = [], {}

    class Once:
        def is_set(self):
            return False

        def wait(self, s):
            return False
    start_cli._watch(["model"], None, lambda n, t: lines.append(t), Once(), host=object(), poll=0, seen=seen)
    assert lines == ["the local model could not be checked (RuntimeError: docker answered nonsense). See: nsf "
                     "services"] and seen == {"model": "unknown"}


class Service:
    def __init__(self, *a, **k):
        self.stdout, self.returncode, self.signals = io.StringIO(""), None, []

    def poll(self):
        return self.returncode

    def send_signal(self, sig):
        self.signals.append(sig)
        self.returncode = 0

    def wait(self, timeout=None):
        return self.returncode

    def kill(self):
        self.returncode = -9


def test_ctrl_c_stops_the_services_before_the_timer_passes_and_names_only_what_runs(tmp_path, monkeypatch, capsys):
    """Review L1, L3: signals were switched off only after the timer passes were stopped (a second Ctrl-C skipped the
    orderly stop), and the closing line named every service of the record, running or not."""
    import threading
    import time
    from test_start_stack import make_host as start_host, write_record
    write_record(tmp_path, monkeypatch, stack_names=("model", "voice"))
    running = everything_running()
    fake = FakeDocker(running, set())                       # voice is not installed: not named at the end
    for box in ("neuroscifi-voice-asr", "neuroscifi-voice-tts"):
        del fake.boxes[box]
    host = start_host(tmp_path, fake, weights_of=("model",))
    monkeypatch.setattr(setup_cli, "stack_host", lambda: host)
    monkeypatch.setattr(start_cli.subprocess, "Popen", lambda *a, **k: Service())
    order = []
    real_stop = start_cli._stop
    monkeypatch.setattr(start_cli, "_stop", lambda procs: order.append("services") or real_stop(procs))
    monkeypatch.setattr(start_cli._Ticks, "stop", lambda self: order.append("ticks"))
    real_sleep, seen = time.sleep, []

    def sleep(seconds):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not any("[voice]" in line for line in seen):
            seen.extend(capsys.readouterr().out.splitlines())
            real_sleep(0.01)
        raise KeyboardInterrupt
    monkeypatch.setattr(start_cli.time, "sleep", sleep)
    result = []
    worker = threading.Thread(target=lambda: result.append(cli.main(["start", "--no-browser"])))
    worker.start()
    worker.join(30)
    seen.extend(capsys.readouterr().out.splitlines())
    assert result == [0] and order == ["services", "ticks"]
    assert seen[-1] == ("The local model keeps running (a cold start of the local model takes minutes). To stop "
                        "them too: nsf services stop")


# ---- G: the downloader ---------------------------------------------------------------------------------------------
class Opener:
    def __init__(self, body, status=200, headers=None):
        self.body, self.status, self.headers = body, status, headers

    def __call__(self, request, timeout):
        out = Body(self.body, self.status)
        out.headers = self.headers or out.headers
        return out


def test_a_linked_partial_file_is_never_written_through(tmp_path, monkeypatch):
    """Security L2: a .part that was a link had the download appended to where it pointed."""
    body, cat = tiny_catalog()
    monkeypatch.setattr(weights, "catalog", lambda: cat)
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"precious owner data\n" * 10)
    base = tmp_path / "models" / "tiny"
    base.mkdir(parents=True)
    (base / "model.bin.part").symlink_to(victim)
    weights.download("tiny", base=base, opener=Opener(body))
    assert victim.read_bytes() == b"precious owner data\n" * 10
    assert (base / "model.bin").read_bytes() == body and not (base / "model.bin.part").exists()


def test_a_linked_lock_is_not_followed(tmp_path, monkeypatch):
    body, cat = tiny_catalog()
    monkeypatch.setattr(weights, "catalog", lambda: cat)
    victim = tmp_path / "victim.txt"
    victim.write_text("x")
    root = tmp_path / "models"
    root.mkdir()
    (root / ".tiny.download.lock").symlink_to(victim)
    with pytest.raises(OSError) as raised:
        weights.download("tiny", root, opener=Opener(body))
    assert raised.value.errno == errno.ELOOP and victim.read_text() == "x"


def test_a_folder_others_may_write_to_is_refused(tmp_path, monkeypatch):
    body, cat = tiny_catalog()
    monkeypatch.setattr(weights, "catalog", lambda: cat)
    base = tmp_path / "models" / "tiny"
    base.mkdir(parents=True)
    base.chmod(0o777)
    with pytest.raises(weights.WeightsError, match="others cannot write to"):
        weights.download("tiny", base=base, opener=Opener(body))
    assert list(base.iterdir()) == []


def test_a_user_part_or_a_backslash_in_a_redirect_host_is_refused():
    assert not weights._allowed("https://huggingface.co@evil.example/x")
    assert not weights._allowed("https://evil.example\\@huggingface.co/x")
    assert weights._allowed("https://cdn-lfs.hf.co/x")


def test_a_full_disk_is_said_plainly_and_the_partial_file_kept(tmp_path, monkeypatch):
    body, cat = tiny_catalog()
    monkeypatch.setattr(weights, "catalog", lambda: cat)
    base = tmp_path / "models" / "tiny"
    real = weights.os.fdopen

    class Full(io.RawIOBase):
        def write(self, data):
            raise OSError(errno.ENOSPC, "No space left on device")

    def fdopen(fd, *a, **k):
        real(fd, *a, **k).close()
        return Full()
    monkeypatch.setattr(weights.os, "fdopen", fdopen)
    with pytest.raises(weights.WeightsError, match="the disk is full"):
        weights.download("tiny", base=base, opener=Opener(body))
    assert (base / "model.bin.part").exists()


def test_a_206_answer_from_another_byte_is_not_appended(tmp_path, monkeypatch):
    body, cat = tiny_catalog()
    monkeypatch.setattr(weights, "catalog", lambda: cat)
    base = tmp_path / "models" / "tiny"
    base.mkdir(parents=True)
    (base / "model.bin.part").write_bytes(body[:50])
    wrong = Opener(body, 206, {"Content-Range": f"bytes 0-{len(body) - 1}/{len(body)}",
                               "Content-Length": str(len(body))})
    with pytest.raises(weights.WeightsError, match="from byte 0, not from byte 50"):
        weights.download("tiny", base=base, opener=wrong)
    assert not (base / "model.bin.part").exists() and not (base / "model.bin").exists()


# ---- H: the sha256 of files in place, once -------------------------------------------------------------------------
def test_files_in_place_are_checked_once_and_remembered_outside_the_models_folder(tmp_path, monkeypatch):
    """Security L3: files already in place were trusted on their size alone."""
    body, cat = tiny_catalog()
    monkeypatch.setattr(weights, "catalog", lambda: cat)
    base = tmp_path / "models" / "tiny"
    base.mkdir(parents=True)
    (base / "model.bin").write_bytes(body)
    events = []
    out = weights.verify("tiny", base=base, progress=events.append)
    assert out == {"folder": "tiny", "checked_bytes": len(body), "bad": []} and events[-1]["stage"] == "verify"
    stamp = weights.stamp_path()
    assert stamp.is_file() and oct(stamp.stat().st_mode & 0o777) == "0o600" and base not in stamp.parents
    assert str(stamp).startswith(os.environ["XDG_STATE_HOME"])
    assert weights.verify("tiny", base=base)["checked_bytes"] == 0                      # remembered
    assert weights.verify("tiny", base=base, force=True)["checked_bytes"] == len(body)  # nsf services verify
    (base / "model.bin").write_bytes(bytes(reversed(body)))                            # same size, changed
    assert weights.verify("tiny", base=base)["bad"] == [str(base / "model.bin")]
    assert weights.verify("tiny", base=base)["bad"] == [str(base / "model.bin")]       # never remembered as good


def test_what_the_downloader_fetched_is_remembered_as_checked(tmp_path, monkeypatch):
    body, cat = tiny_catalog()
    monkeypatch.setattr(weights, "catalog", lambda: cat)
    base = tmp_path / "models" / "tiny"
    weights.download("tiny", base=base, opener=Opener(body))
    assert weights.verify("tiny", base=base)["checked_bytes"] == 0


def test_setup_checks_the_weights_first_and_a_damaged_file_needs_attention(capsys, home, computer, configured):
    running = everything_running()
    del running["neuroscifi-voice-tts"]
    pc = computer(running)
    pc.damaged["kokoro-82m"] = [weights.catalog()["kokoro-82m"]["files"][0]["path"]]
    code, report, _ = setup(capsys, home)
    voice = step(report, "voice")
    assert code == 3 and voice["status"] == "needs attention" and "does not match the pinned sha256" in voice["detail"]
    assert str(pc.models / "kokoro-82m") in voice["detail"] and voice["fix"] == "nsf services fetch voice"
    assert not pc.fake.commands("voice/run.sh", "start")                # not started on a damaged file
    assert set(pc.verified) == {f for name in ("model", "memory", "voice", "vision") for f in weights.folders(name)}


def test_nsf_services_verify_checks_on_demand(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    checked = []
    real, images = services.Host, all_images(tmp_path)

    def host():
        return real(runner=FakeDocker(everything_running(), images), which=lambda n: n,
                    memory=lambda: PLENTY, disk=lambda p: 900 * GIB, models=tmp_path / "models", home=tmp_path / "h",
                    verifier=lambda folder, **kw: checked.append((folder, kw["force"])) or
                    {"folder": folder, "checked_bytes": 10 ** 9, "bad": []})
    monkeypatch.setattr(services, "Host", host)
    assert cli.main(["services", "verify", "model"]) == 0
    out = capsys.readouterr().out
    assert out == "  model   done: the files of the local model match the pinned sha256 (1.0 GB checked)\n"
    assert checked == [("qwen3-30b-a3b-instruct-2507-fp8", True)]


def test_nsf_services_verify_never_says_checked_before_when_the_weights_are_not_there(tmp_path, monkeypatch, capsys):
    """Lane V1 (checking the owner's vision commands under a scratch home): with no weights in place nothing is
    checked, and `verify` said "already done: the files ... were checked before". It says they are missing."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    real, images = services.Host, all_images(tmp_path)

    def host():
        return real(runner=FakeDocker(everything_running(), images), which=lambda n: n,
                    memory=lambda: PLENTY, disk=lambda p: 900 * GIB, models=tmp_path / "models", home=tmp_path / "h",
                    verifier=lambda folder, **kw: {"folder": folder, "checked_bytes": 0, "bad": []})
    monkeypatch.setattr(services, "Host", host)
    assert cli.main(["services", "verify", "vision"]) != 0
    out = capsys.readouterr().out
    assert "checked before" not in out and "needs attention" in out and "nsf services fetch vision" in out


# ---- I: nsf services fetch -----------------------------------------------------------------------------------------
@pytest.fixture
def bare(tmp_path, monkeypatch):
    """`nsf services` on a computer with Docker and nothing of the model installed."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    fake = FakeDocker({}, set())
    real = services.Host
    monkeypatch.setattr(services, "Host", lambda: real(runner=fake, which=lambda n: n, memory=lambda: PLENTY,
                                                       disk=lambda p: 900 * GIB, models=tmp_path / "models",
                                                       home=tmp_path / "h"))
    return fake


def test_fetch_without_a_yes_fetches_nothing_and_names_the_command(bare, capsys, monkeypatch):
    monkeypatch.setattr(weights, "download", lambda *a, **k: pytest.fail("fetched without a yes"))
    assert cli.main(["services", "fetch", "model"]) == 3
    out = capsys.readouterr().out
    size = weights.total_bytes("qwen3-30b-a3b-instruct-2507-fp8") + services.IMAGE_BYTES["vllm"]
    assert f"needs a download of about {size / 1e9:.1f} GB from the internet, which needs your yes" in out
    assert out.rstrip().endswith("Run: nsf services fetch model --yes") and not bare.changed_anything()


def test_fetch_asks_once_with_the_size_and_starts_nothing(bare, capsys, monkeypatch, tmp_path):
    fetched = []
    monkeypatch.setattr(weights, "download", lambda folder, root=None, **kw: fetched.append(folder)
                        or install(tmp_path / "models", "model") or {"fetched_bytes": 5, "folder": folder, "files": []})
    asked = []
    monkeypatch.setattr(setup_cli, "_tty", lambda: True)
    monkeypatch.setattr(setup_cli.ASK, "line", lambda prompt: asked.append(prompt) or "")
    assert cli.main(["services", "fetch", "model", "memory"]) == 0
    out = capsys.readouterr().out
    size = sum(weights.total_bytes(f) for name in ("model", "memory") for f in weights.folders(name)) + \
        services.IMAGE_BYTES["vllm"]                                              # the one image counted once
    assert asked == [f"Download about {size / 1e9:.1f} GB from the internet now? [Y/n] "]
    assert fetched == ["qwen3-30b-a3b-instruct-2507-fp8", "qwen3-embedding-0.6b", "qwen3-reranker-0.6b"]
    assert len(bare.commands("docker", "pull")) == 1 and not bare.commands("start")
    assert "  model   done: the local model has everything it needs on this computer" in out


def test_the_installer_names_the_fetch_command_as_the_model_account():
    done = subprocess.run(["bash", str(ROOT / "deploy" / "install.sh"), "--dry-run", "--llm-user", "nsfmodels"],
                          capture_output=True, text=True, env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin"})
    assert done.returncode == 0, done.stderr
    assert ("First get the weights and the images, once, as nsfmodels (it downloads them\nafter a yes and starts "
            f"nothing):  sudo -u nsfmodels -H env NSF_REPO={ROOT} /opt/neuroscifi/venv/bin/nsf services fetch") \
        in done.stdout
    assert "`nsf setup`,\nrun as" not in done.stdout


# ---- J: the installer checks first, and never the services' own account ------------------------------------------
@pytest.mark.parametrize("flag", ["--llm-user", "--memory-user", "--voice-user"])
def test_the_installer_refuses_the_services_own_account_for_the_model_services(flag):
    args = ["--llm-user", "nsfmodels"] if flag != "--llm-user" else []
    services_ = {"--llm-user": [], "--memory-user": ["--memory"], "--voice-user": ["--voice"]}[flag]
    done = subprocess.run(["bash", str(ROOT / "deploy" / "install.sh"), "--dry-run", *args, *services_, flag,
                           "neuroscifi"], capture_output=True, text=True, env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin"})
    assert done.returncode == 1 and f"{flag} must not be neuroscifi" in done.stderr, done.stderr


def test_the_installer_checks_node_before_its_first_step(tmp_path):
    """Review M4: the node/npm check came after the account, the folders and the venv had been made."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for tool in ("bash", "sed", "cat", "id", "getent", "readlink", "dirname", "tr", "grep", "cut", "stat", "tail"):
        found = subprocess.run(["bash", "-c", f"command -v {tool}"], capture_output=True, text=True).stdout.strip()
        if found:
            (bin_ / tool).symlink_to(found)
    done = subprocess.run(["bash", str(ROOT / "deploy" / "install.sh"), "--dry-run", "--llm-user", "nsfmodels"],
                          capture_output=True, text=True, env={"PATH": str(bin_)})
    lines = done.stdout.splitlines()
    warning = lines.index("# warning: node or npm not found on this machine; a real run would stop here")
    first = next(i for i, line in enumerate(lines) if line.startswith("+ "))
    assert warning < first, done.stdout[:2000]


# ---- K: the guards -------------------------------------------------------------------------------------------------
def test_the_idle_runner_and_the_timer_spawn_are_guarded():
    with pytest.raises(pytest.fail.Exception, match="real command runner of resources.idle"):
        idle._run(["docker", "ps"], 5)
    with pytest.raises(pytest.fail.Exception, match="real timer-pass spawn"):
        start_cli._Ticks({"db": "/x", "services": [{"name": "research"}]}, print).spawn(["web", "tick"])


def test_a_thread_that_dies_fails_the_test():
    from pathlib import Path as P
    text = (P(__file__).resolve().parents[1] / "pyproject.toml").read_text()
    assert 'filterwarnings = ["error::pytest.PytestUnhandledThreadExceptionWarning"]' in text


# ---- L: Ctrl-C in nsf setup ----------------------------------------------------------------------------------------
def test_ctrl_c_at_the_question_is_one_line_and_exit_130(capsys, home, computer, monkeypatch):
    computer()
    Wizard(monkeypatch)
    monkeypatch.setattr(setup_cli.ASK, "line", lambda prompt: (_ for _ in ()).throw(KeyboardInterrupt))
    assert cli.main(["setup", "--db", str(home / "ind.sqlite")]) == 130
    err = capsys.readouterr().err
    assert err.strip() == ("nsf setup: stopped (Ctrl-C). What was done is kept, and a download continues where it "
                           "stopped when you run nsf setup again.") and "Traceback" not in err


def test_ctrl_c_during_a_download_keeps_the_partial_file(capsys, home, computer, configured, monkeypatch):
    body, cat = tiny_catalog()
    pc = computer({}, weights_of=())
    monkeypatch.setattr(weights, "catalog", lambda: cat)

    class Cut(Body):
        def read(self, n):
            if len(self.data) < len(body):
                raise KeyboardInterrupt
            return super().read(10)
    monkeypatch.setattr(weights, "_open", lambda request, timeout: Cut(body))
    code = cli.main(["setup", "--db", str(home / "ind.sqlite"), "--yes", "--model-url", "http://127.0.0.1:9/v1"])
    assert code == 130 and "stopped (Ctrl-C)" in capsys.readouterr().err
    assert (pc.models / "tiny" / "model.bin.part").stat().st_size == 10


# ---- M, N and the plan screen --------------------------------------------------------------------------------------
def test_the_plan_screen_counts_the_one_vllm_image_once(capsys, home, computer, monkeypatch):
    """The docs lane's M: the model, the memory models and the voice base are one image; it was counted three
    times (about 153 GB, about 2 hours, instead of about 75 GB). The vision model uses it too, and adds its weights
    only (about 94 GB in all)."""
    computer({}, weights_of=(), images=set())
    Wizard(monkeypatch, "n")
    assert cli.main(["setup", "--db", str(home / "ind.sqlite")]) == 0
    out = capsys.readouterr().out
    weights_total = sum(weights.total_bytes(f) for name in ("model", "memory", "voice", "vision")
                        for f in weights.folders(name))
    images_total = sum(services.IMAGE_BYTES.values())
    assert f"To download: about {round((weights_total + images_total) / 1e9)} GB from the internet." in out
    assert "To download: about 94 GB" in out and "Time: about an hour" in out
    assert "Now: not installed (missing the weights and the image)." in out


def test_the_low_disk_preflight_of_one_run_counts_the_shared_image_once(tmp_path):
    (tmp_path / "docker").mkdir()
    info = {"ServerVersion": "29.9.1", "DiscoveredDevices": [{"Source": "cdi", "ID": "nvidia.com/gpu=all"}],
            "DockerRootDir": str(tmp_path / "docker")}             # the weights and the images on one disk
    free = 80 * GIB
    host = make_host(tmp_path, FakeDocker({}, set(), info=info), models=tmp_path / "empty", disk=lambda p: free)
    run = {}
    model = services.preflight("model", host, run=run)            # 31 GB of weights and the 39 GB image
    memory = services.preflight("memory", host, run=run)          # 1.7 GB more, and the same image: not again
    assert model["ok"] and memory["ok"], memory
    image = services.IMAGE_BYTES["vllm"]
    weights_of = {name: sum(weights.total_bytes(f) for f in weights.folders(name)) for name in ("model", "memory")}
    assert sum(weights_of.values()) + 2 * image > free - services.DISK_MARGIN      # counted twice it would not fit
    assert sum(run["disk"].values()) == sum(weights_of.values()) + image
    tight = make_host(tmp_path, FakeDocker({}, set(), info=info), models=tmp_path / "empty",
                      disk=lambda p: 73 * 10 ** 9)                    # the model fits, the model and voice do not
    run = {}
    assert services.preflight("model", tight, run=run)["ok"]
    voice = services.preflight("voice", tight, run=run)
    assert not voice["ok"] and "the services before it take" in voice["detail"], voice
