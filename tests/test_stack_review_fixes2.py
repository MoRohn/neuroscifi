"""The second round of review fixes of the full install, one test per defect, each failing before its fix: folders
the downloader makes under umask 002; the search step deciding before it starts anything (an address the owner
emptied, web access kept off, a container on another port); `nsf services fetch` deciding from what is missing; a
Ctrl-C that ends a download but never a start; the weights stamp; the setup record's owner check; voice's
--pull=never; a memory service that runs while a setting cannot be read; the load lock's wait; a core install
configuring the model and memory; the plan's one-time check; the fix of a missing download. No test reaches real
docker, a real run.sh or the network (tests/conftest.py)."""
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import threading
import types

import pytest

pytest.importorskip("cryptography")

from neuroscifi import cli, setup_cli, start_cli  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.resources import idle  # noqa: E402
from neuroscifi.stack import cli as stack_cli, services, weights  # noqa: E402
from neuroscifi.webcortex import state  # noqa: E402
from stack_fakes import GIB, HEALTHY, FakeDocker, done, everything_running  # noqa: E402
from test_stack_services import Body, all_images, install, make_host, tiny_catalog  # noqa: E402
import test_stack_setup as stack_setup  # noqa: E402
from test_stack_setup import Wizard, record, setup, statuses, step  # noqa: E402

home, computer, configured = stack_setup.home, stack_setup.computer, stack_setup.configured     # its fixtures

ROOT = Path(__file__).resolve().parents[1]


def opener(body):
    return lambda request, timeout: Body(body)


# ---- 1: the downloader's own folders under umask 002 ---------------------------------------------------------------
def test_the_folders_the_downloader_makes_pass_its_own_check_under_umask_002(tmp_path, monkeypatch):
    """A fresh `nsf setup --yes` under umask 002 (Ubuntu's and Fedora's default for a user) made 0775 folders and
    then refused them as open to others."""
    import hashlib
    body = b"x" * 100
    monkeypatch.setattr(weights, "catalog", lambda: {"tiny": {
        "service": "model", "repo": "o/t", "revision": "a" * 40, "licence": "MIT",
        "files": [{"path": "sub/m.bin", "size": 100, "sha256": hashlib.sha256(body).hexdigest()}]}})
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "fresh-state" / "deeper"))
    root = tmp_path / "home" / ".local" / "share" / "neuroscifi" / "models"
    old = os.umask(0o002)
    try:
        out = weights.download("tiny", root, opener=opener(body))
        made = [root.parents[1], root.parent, root, root / "tiny", root / "tiny" / "sub",
                weights.stamp_path().parent, weights.stamp_path().parent.parent]
        modes = {str(p): oct(p.stat().st_mode & 0o777) for p in made}
        assert out["files"] == ["sub/m.bin"] and all(p.stat().st_mode & 0o022 == 0 for p in made), modes
        assert weights.verify("tiny", root)["checked_bytes"] == 0          # the stamp was written: remembered
        (root / "other").mkdir()                                          # one that is there already: still refused
        assert (root / "other").stat().st_mode & 0o777 == 0o775
        with pytest.raises(weights.WeightsError, match="others cannot write to"):
            weights.download("tiny", base=root / "other", opener=opener(body))
    finally:
        os.umask(old)


# ---- 2: the search step decides before it starts anything ----------------------------------------------------------
class SearchStartWrites(FakeDocker):
    """`nsf web searxng start` as the real one: refused while web access is off (state.require_enabled), and it
    writes the individual's search address when it is empty (webcortex/cli.py)."""

    def __call__(self, argv, timeout):
        argv = [str(a) for a in argv]
        if "searxng" in argv and "web" in argv and argv[argv.index("searxng") + 1] == "start":
            self.calls.append(argv)
            db = store.open_existing(argv[argv.index("--db") + 1])
            try:
                if not state.get_config(db).enabled:
                    return done(1, "", "web access is off: run nsf web config --enable")
                if not state.get_config(db).searxng_url:
                    state.set_config(db, {"searxng_url": "http://127.0.0.1:8888"}, 9.0, by="nsf web searxng start")
            finally:
                db.close()
            self.boxes["neuroscifi-searxng"] = {"status": "running", "health": "healthy"}
            return done(0, "{}")
        return super().__call__(argv, timeout)


def search_starts(fake):
    return [c for c in fake.calls if "searxng" in c and "start" in c]


def searxng_url(home):
    with store.open_existing(home / "ind.sqlite") as db:
        return state.get_config(db).searxng_url


def test_an_address_the_owner_emptied_keeps_a_stopped_search_engine_stopped(capsys, home, computer, configured):
    """Review 2a: setup started the stopped container, and `nsf web searxng start` itself wrote the address the
    owner had emptied."""
    pc = computer()
    pc.fake.__class__ = SearchStartWrites
    assert setup(capsys, home)[0] == 0 and searxng_url(home)
    with store.open_existing(home / "ind.sqlite") as db:
        state.set_config(db, {"searxng_url": ""}, 2.0, by="owner:cli")
    del pc.fake.boxes["neuroscifi-searxng"]                             # stopped
    code, report, _ = setup(capsys, home)
    search = step(report, "search")
    assert code == 0 and search["status"] == "skipped", search
    assert search["detail"] == ("research does not use the search engine, as you chose, so setup does not start it "
                                "(use it: nsf web searxng start)")
    assert searxng_url(home) == "" and not search_starts(pc.fake)
    code, report, _ = setup(capsys, home, "--dry-run")
    assert step(report, "search")["status"] == "skipped" and not search_starts(pc.fake)


def test_nsf_start_does_not_bring_back_an_address_the_owner_emptied(capsys, home, computer, configured):
    """`nsf start` started the stopped search engine, and its start command wrote the emptied address again (setup
    alone had learnt to leave it). A search engine that runs is left running, and nothing is written."""
    pc = computer()
    pc.fake.__class__ = SearchStartWrites
    assert setup(capsys, home)[0] == 0 and searxng_url(home)
    with store.open_existing(home / "ind.sqlite") as db:
        state.set_config(db, {"searxng_url": ""}, 2.0, by="owner:cli")
    del pc.fake.boxes["neuroscifi-searxng"]                             # stopped
    lines, seen = [], {}
    start_cli._watch(["search", "voice"], str(home / "ind.sqlite"), lambda n, t: lines.append((n, t)),
                     threading.Event(), host=pc.host(), poll=0, seen=seen)
    assert dict(lines)["search"] == ("the search engine is not started: research does not use it, as you chose "
                                     "(use it: nsf web searxng start)")
    assert seen["search"] == "skipped" and searxng_url(home) == "" and not search_starts(pc.fake)
    pc.fake.boxes["neuroscifi-searxng"] = dict(HEALTHY)                 # running: reported as it is, left alone
    lines, seen = [], {}
    start_cli._watch(["search"], str(home / "ind.sqlite"), lambda n, t: lines.append((n, t)), threading.Event(),
                     host=pc.host(), poll=0, seen=seen)
    assert seen["search"] == "ready" and dict(lines)["search"].startswith("the search engine is ready")
    assert searxng_url(home) == "" and not search_starts(pc.fake)


def test_web_access_kept_off_skips_the_search_engine_in_setup_and_in_nsf_start(capsys, home, computer, configured):
    """Review 2b: with web access off `nsf web searxng start` refuses, so search needed attention on every setup
    (exit 3) and every `nsf start`."""
    pc = computer()
    pc.fake.__class__ = SearchStartWrites
    assert setup(capsys, home)[0] == 0
    assert cli.main(["web", "config", "--disable", "--db", str(home / "ind.sqlite")]) == 0
    capsys.readouterr()
    del pc.fake.boxes["neuroscifi-searxng"]
    code, report, _ = setup(capsys, home)
    search = step(report, "search")
    assert code == 0 and report["complete"] is True and search["status"] == "skipped", search
    assert search["detail"] == ("web access is off, as you chose, so the search engine is not started (to turn web "
                                "access on: nsf web config --enable, then nsf setup)")
    assert not search_starts(pc.fake)
    lines, seen = [], {}
    start_cli._watch(["search", "voice"], str(home / "ind.sqlite"), lambda n, t: lines.append((n, t)),
                     threading.Event(), host=pc.host(), poll=0, seen=seen)
    assert dict(lines)["search"] == ("the search engine is not started: web access is off, as you chose (to turn "
                                     "web access on: nsf web config --enable)")
    assert [n for n, _ in lines].count("search") == 1 and seen["search"] == "skipped" and not search_starts(pc.fake)


def test_the_plan_screen_says_search_is_left_as_it_is_while_web_access_is_off(capsys, home, computer, monkeypatch):
    computer({}, images=set(), weights_of=())
    closed = stack_setup.closed_url()     # not the deployment's model port 8811 (tests/conftest.py no_real_service_ports)
    assert cli.main(["setup", "--core", "--db", str(home / "ind.sqlite"), "--model-url", closed, "--json"]) == 0
    assert cli.main(["web", "config", "--disable", "--db", str(home / "ind.sqlite")]) == 0
    capsys.readouterr()
    Wizard(monkeypatch, "n")
    assert cli.main(["setup", "--full", "--db", str(home / "ind.sqlite"), "--model-url", closed]) == 0
    out = capsys.readouterr().out
    assert "      Now: not installed (missing the image). Setup: leaves it as it is (web access is off, as you " \
           "chose)." in out
    total = sum(weights.total_bytes(f) for name in ("model", "memory", "voice", "vision")
                for f in weights.folders(name)) + \
        sum(size for ref, size in services.IMAGE_BYTES.items() if ref != "searxng")
    assert f"To download: about {round(total / 1e9)} GB" in out                # the search engine's image is not


def test_a_search_engine_on_another_port_is_not_given_to_research(capsys, home, computer, configured):
    """Review 2c: the address was written for a container that may publish another port."""
    running = everything_running()
    running["neuroscifi-searxng"] = {**HEALTHY, "published": ["127.0.0.1:9999"]}
    computer(running)
    code, report, _ = setup(capsys, home)
    search = step(report, "search")
    assert code == 3 and search["status"] == "needs attention", search
    assert search["detail"] == "the search engine runs on another port; research is not pointed at it"
    assert search["fix"] == "nsf services restart search" and searxng_url(home) == ""


# ---- 3: nsf services fetch decides from what is missing -----------------------------------------------------------
def test_fetch_downloads_the_weights_where_docker_cannot_give_the_gpu(tmp_path, monkeypatch):
    """Review 3: with no CDI GPU spec yet `status` said "cannot run here" before it looked at the weights, and
    `nsf services fetch` said there was nothing to fetch with 31 GB of weights missing."""
    fetched = []
    monkeypatch.setattr(weights, "download", lambda folder, root=None, **kw: fetched.append(folder) or
                        {"folder": folder, "fetched_bytes": 7, "files": []})
    fake = FakeDocker({}, set(), info={"ServerVersion": "29", "DiscoveredDevices": []})
    host = make_host(tmp_path, fake, models=tmp_path / "empty")
    results = stack_cli._fetch_all(["model"], host, types.SimpleNamespace(yes=True, json=True), lambda e: None)
    assert fetched == ["qwen3-30b-a3b-instruct-2507-fp8"] and results[0]["status"] == "done", results
    assert fake.commands("docker", "pull")                              # an image needs Docker, not the GPU


def test_fetch_without_docker_downloads_the_weights_and_says_the_image_needs_docker(tmp_path, monkeypatch):
    fetched = []
    monkeypatch.setattr(weights, "download", lambda folder, root=None, **kw: fetched.append(folder) or
                        {"folder": folder, "fetched_bytes": 2 * 10 ** 9, "files": []})
    host = make_host(tmp_path, FakeDocker(), models=tmp_path / "empty", which=lambda n: None)
    out = services.fetch("voice", host)
    assert fetched == ["whisper-large-v3-turbo", "kokoro-82m"] and out["status"] == "needs attention"
    assert out["detail"] == ("the weights of voice are on this computer (downloaded 4.0 GB); the container image of "
                             "voice needs Docker: Docker is not installed on this computer")
    assert out["fix"] == "nsf setup --without voice"


def test_fetch_counts_the_weights_and_the_image_on_one_disk_together(tmp_path, monkeypatch):
    """Review N6: each was checked against the free disk alone."""
    monkeypatch.setattr(weights, "download", lambda *a, **k: pytest.fail("fetched past the free disk"))
    (tmp_path / "docker").mkdir()
    info = {"ServerVersion": "29", "DiscoveredDevices": [{"Source": "cdi", "ID": "nvidia.com/gpu=all"}],
            "DockerRootDir": str(tmp_path / "docker")}
    need = weights.total_bytes("qwen3-30b-a3b-instruct-2507-fp8")
    free = max(need, services.IMAGE_BYTES["vllm"]) + services.DISK_MARGIN + GIB      # each fits, both do not
    host = make_host(tmp_path, FakeDocker({}, set(), info=info), models=tmp_path / "empty", disk=lambda p: free)
    out = services.fetch("model", host)
    assert out["status"] == "needs attention" and out["reason"] == "low_disk", out
    assert "the weights and the image need about" in out["detail"]


# ---- 4: Ctrl-C ends a download, never a start ----------------------------------------------------------------------
class Interrupted:
    made = []

    def __init__(self, argv, **kw):
        self.argv, self.kw, self.pid, self.waited = argv, kw, 4242, False
        Interrupted.made.append(self)

    def communicate(self, timeout=None):
        raise KeyboardInterrupt

    def wait(self, timeout=None):
        self.waited = True
        return -15


def test_ctrl_c_ends_a_pull_or_a_build_and_lets_a_start_finish(monkeypatch):
    """Review 4: every command ran in its own session and was never ended, so a Ctrl-C left a 39 GB `docker pull`
    running after the owner withdrew the yes."""
    real = services._run.real
    killed = []
    monkeypatch.setattr(subprocess, "Popen", Interrupted)
    monkeypatch.setattr(services.os, "killpg", lambda pid, sig: killed.append((pid, sig)))
    with pytest.raises(KeyboardInterrupt):
        real(["docker", "pull", "--", "x@sha256:" + "a" * 64], 5, cancel=True)
    assert killed == [(4242, signal.SIGTERM)] and Interrupted.made[-1].waited
    assert Interrupted.made[-1].kw["start_new_session"] is True
    with pytest.raises(KeyboardInterrupt):
        real(["bash", "deploy/vllm/run.sh", "start"], 5)
    assert killed == [(4242, signal.SIGTERM)]                       # the start was left to finish on its own


def test_the_image_fetch_is_cancellable_and_the_start_is_not(tmp_path, monkeypatch):
    fake = FakeDocker({}, set())
    asked = []

    def runner(argv, timeout, cancel=False):
        asked.append((argv[:2], cancel))
        return fake(argv, timeout)
    monkeypatch.setattr(services, "_run", runner)
    install(tmp_path / "models", "model")
    host = make_host(tmp_path, None)
    assert services.ensure("model", host, consent=True)["status"] == "done"
    assert (["docker", "pull"], True) in asked
    assert [cancel for argv, cancel in asked if argv == ["bash", str(host.repo / "deploy" / "vllm" / "run.sh")]] \
        and not any(cancel for argv, cancel in asked if argv != ["docker", "pull"])


# ---- 5: the weights stamp ------------------------------------------------------------------------------------------
@pytest.fixture
def tiny(tmp_path, monkeypatch):
    body, cat = tiny_catalog()
    monkeypatch.setattr(weights, "catalog", lambda: cat)
    base = tmp_path / "models" / "tiny"
    base.mkdir(parents=True)
    return body, base


def test_a_file_replaced_with_its_mtime_restored_is_checked_again(tiny):
    body, base = tiny
    (base / "model.bin").write_bytes(body)
    assert weights.verify("tiny", base=base)["bad"] == []
    before = os.stat(base / "model.bin")
    (base / "model.bin").unlink()
    (base / "model.bin").write_bytes(bytes(reversed(body)))           # the same size
    os.utime(base / "model.bin", ns=(before.st_atime_ns, before.st_mtime_ns))
    assert weights.verify("tiny", base=base)["bad"] == [str(base / "model.bin")]


@pytest.mark.parametrize("how", ["folder 0777", "file 0666", "file 0644", "link"])
def test_a_stamp_others_could_have_written_is_not_believed(tiny, tmp_path, how):
    """Review 5 (repro sr/t4.py): a forged stamp in a folder open to all, or a link, vouched for a tampered file."""
    body, base = tiny
    (base / "model.bin").write_bytes(bytes(reversed(body)))
    info = os.stat(base / "model.bin")
    forged = json.dumps({str((base / "model.bin").absolute()): weights._seen(info, weights.catalog()["tiny"]["files"][
        0]["sha256"])})
    stamp = weights.stamp_path()
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.parent.chmod(0o700)
    if how == "link":
        (tmp_path / "elsewhere.json").write_text(forged)
        stamp.unlink(missing_ok=True)
        stamp.symlink_to(tmp_path / "elsewhere.json")
    else:
        stamp.unlink(missing_ok=True)
        stamp.write_text(forged)
        stamp.chmod(0o600)
        if how == "folder 0777":
            stamp.parent.chmod(0o777)
        else:
            stamp.chmod(int(how.split()[1], 8))
    try:
        assert weights._read_stamp() == {}
        assert weights.verify("tiny", base=base)["bad"] == [str(base / "model.bin")]
    finally:
        stamp.parent.chmod(0o700)
        stamp.unlink(missing_ok=True)


def test_a_weights_folder_others_may_write_to_is_never_verified(tiny):
    body, base = tiny
    (base / "model.bin").write_bytes(body)
    base.chmod(0o777)
    assert weights.verify("tiny", base=base)["checked_bytes"] == len(body)
    assert weights.verify("tiny", base=base)["checked_bytes"] == len(body)        # read again: never remembered
    assert str((base / "model.bin").absolute()) not in weights._read_stamp()
    base.chmod(0o755)
    assert weights.verify("tiny", base=base)["checked_bytes"] == len(body)
    assert weights.verify("tiny", base=base)["checked_bytes"] == 0


# ---- 6: the setup record's owner and mode check -------------------------------------------------------------------
def test_a_setup_record_others_may_write_is_not_used_by_services_or_setup(capsys, home, computer, configured):
    """Review 6: stack.cli.read_record took the left-out parts, the profile and the database from a record others
    could write, which `nsf start` refuses."""
    computer()
    path = setup_cli.setup_record_path()
    path.parent.mkdir(parents=True, mode=0o700)
    path.write_text(json.dumps({"version": 2, "db": "/elsewhere/x.sqlite", "services": [], "profile": "core",
                                "stack": [], "without": ["voice"]}))
    path.chmod(0o666)
    found = stack_cli.read_record(path)
    assert found["stack"] == list(services.NAMES) and found["db"] is None and found["record"] is None
    assert found["problem"] == (f"the setup record is not used: {path} must belong to this user and be writable "
                                "only by it (chmod 600)")
    with pytest.raises(start_cli.StartError, match="must belong to this user"):
        start_cli.load_record()
    code, report, err = setup(capsys, home)
    assert report["profile"] == "full" and report["without"] == [] and report["stack"] == list(services.NAMES)
    assert f"nsf setup: the setup record is not used: {path} must belong" in err
    assert oct(path.stat().st_mode & 0o777) == "0o600"                   # setup wrote a record of its own


def test_nsf_services_says_why_the_record_is_not_used(capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    real, images = services.Host, all_images(tmp_path)
    monkeypatch.setattr(services, "Host", lambda: real(runner=FakeDocker(everything_running(), images),
                                                       which=lambda n: n, models=tmp_path / "models",
                                                       home=tmp_path / "h"))
    install(tmp_path / "models", "model", "memory", "voice")
    path = setup_cli.setup_record_path()
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"version": 2, "db": "x", "services": [], "stack": []}))
    path.chmod(0o622)
    assert cli.main(["services"]) == 0
    out = capsys.readouterr()
    assert len(out.out.splitlines()) == 4 and out.err == (
        f"nsf services: the setup record is not used: {path} must belong to this user and be writable only by it "
        "(chmod 600); all four services are shown\n")


# ---- 7: voice runs its images with --pull=never --------------------------------------------------------------------
def test_both_docker_runs_of_voice_never_pull():
    text = (ROOT / "deploy" / "voice" / "run.sh").read_text()
    runs = [line.strip() for line in text.splitlines() if re.search(r"\bdocker run\b", line)
            and not line.strip().startswith(("#", "printf"))]
    assert len(runs) == 2 and all("--pull=never" in line for line in runs), runs


# ---- 8: memory that runs while a setting cannot be read ------------------------------------------------------------
def test_a_running_memory_service_with_an_unreadable_setting_is_shown_ready_and_left_alone(tmp_path, monkeypatch):
    """Review N7 (repro repro3_v2.py): healthy containers read "not installed (missing a setting it can read)"."""
    folder = tmp_path / "memdir"
    folder.mkdir()
    (folder / "memory.env").write_text("NSF_MEMORY_SERVER=$(echo single)\n")
    monkeypatch.setenv("NSF_MEMORY_DIR", str(folder))
    install(tmp_path / "models", "memory")
    fake = FakeDocker(everything_running(), all_images(tmp_path))
    host = make_host(tmp_path, fake)
    now = services.status("memory", host)
    assert now["state"] == "ready" and now["unsure"], now
    assert now["detail"].startswith("memory by meaning runs and answers, but the setting NSF_MEMORY_SERVER cannot be "
                                    "read for certain") and now["detail"].endswith("; until then it is not started, "
                                                                                   "stopped or fetched")
    line = stack_cli._line(now)
    assert line.startswith("  memory  ready. Memory by meaning: ") and "cannot be read for certain" in line
    assert services.ensure("memory", host, wait_ready=False)["status"] == "already done"
    assert services.stop("memory", host)["status"] == "needs attention"
    assert services.fetch("memory", host)["status"] == "needs attention"
    assert not fake.changed_anything(), fake.calls


# ---- 9: the load lock's wait is said ------------------------------------------------------------------------------
def test_a_start_that_waits_for_an_idle_reload_says_so_first(tmp_path):
    """Review N8: `_load_lock` blocked silently for as long as an idle reload held the lock."""
    db = tmp_path / "db.sqlite"
    policy = idle.Idle(db)
    policy.configure({"vllm": 600.0})
    lock = policy._file(f"idle-load-{policy.group('vllm')[0]}.lock")
    held, told, said = threading.Event(), threading.Event(), []

    def reload():
        with idle._flock(lock, fcntl.LOCK_EX):
            held.set()
            told.wait(10)

    def progress(event):
        said.append(event["text"])
        if event["text"] == "waiting for the reload already under way":
            told.set()
    holder = threading.Thread(target=reload)
    holder.start()
    assert held.wait(10)
    install(tmp_path / "models", "model")
    fake = FakeDocker({}, all_images(tmp_path))
    out = services.start("model", make_host(tmp_path, fake), db=db, progress=progress)
    holder.join(10)
    assert out["status"] == "done" and said.count("waiting for the reload already under way") == 1, said
    assert said.index("waiting for the reload already under way") < said.index("starting the local model")


# ---- 10: a core install configures the model and memory that answer -----------------------------------------------
def test_a_core_install_after_with_search_configures_the_model_and_memory(capsys, home, computer, configured):
    """Review N9: `--with search` on a core install recorded the model and memory as left out, and a later --core
    then skipped configuring them, which a core install always did."""
    computer()
    setup(capsys, home, "--core")
    setup(capsys, home, "--with", "search")
    assert record(home)["without"] == ["model", "memory", "voice", "vision"]
    configured.clear()
    code, report, _ = setup(capsys, home, "--core")
    assert configured == ["model", "memory"]
    assert statuses(report)["model"] == statuses(report)["memory"] == "already done", report["steps"]
    code, report, _ = setup(capsys, home, "--core", "--without", "model")
    assert statuses(report)["model"] == "skipped" and step(report, "model")["detail"] == "--without model"


# ---- 11: the plan says when the one-time check is due --------------------------------------------------------------
def test_the_plan_says_it_checks_the_model_files_already_here_once(capsys, home, computer, monkeypatch):
    """Review N11: the time estimate left out the sha256 check of weights already on disk."""
    pc = computer()
    Wizard(monkeypatch, "", "n")
    assert cli.main(["setup"]) == 0
    assert "  Time: about a minute; it also checks the model files already here, once." in capsys.readouterr().out
    for name in ("model", "memory", "voice", "vision"):                # checked: remembered
        for folder in weights.folders(name):
            for item in weights.catalog()[folder]["files"]:
                weights._remember(pc.models / folder / item["path"], item["sha256"])
    Wizard(monkeypatch, "", "n")
    assert cli.main(["setup"]) == 0
    out = capsys.readouterr().out
    assert "  Time: about a minute." in out and "checks the model files" not in out


# ---- 12: the fix of a missing download -----------------------------------------------------------------------------
def test_the_fix_of_a_missing_download_is_setup_with_a_record_and_fetch_without(capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    fake = FakeDocker({}, all_images(tmp_path))
    real = services.Host
    monkeypatch.setattr(services, "Host", lambda: real(runner=fake, which=lambda n: n, models=tmp_path / "empty",
                                                       home=tmp_path / "h"))
    assert cli.main(["services", "status", "model"]) == 0
    assert capsys.readouterr().out.rstrip().endswith("Run: nsf services fetch model --yes")   # a system install
    path = setup_cli.setup_record_path()
    path.parent.mkdir(parents=True, mode=0o700)
    path.write_text(json.dumps({"version": 2, "db": str(tmp_path / "x.sqlite"), "services": [],
                                "stack": ["model"]}))
    path.chmod(0o600)
    assert cli.main(["services", "status", "model"]) == 0
    assert capsys.readouterr().out.rstrip().endswith("Run: nsf setup --yes")


# ---- docker's health check lags behind a service that answers -----------------------------------------------------
def test_a_started_service_that_answers_is_waited_for_until_docker_says_healthy(tmp_path):
    """The deploy's wait command returns when the server answers a real request; docker's own health check runs
    every 30 s, so the container still reads "starting" for a while. Found on the reference host: with warm files
    the memory server answered after 8 s, and setup reported it "starting" and ended with exit 3."""
    install(tmp_path / "models", "memory")
    fake = FakeDocker({k: v for k, v in everything_running().items() if not k.startswith("neuroscifi-memory")},
                      images=all_images(tmp_path), after_start="starting", health_lag=3)
    host = make_host(tmp_path, fake)
    out = services.ensure("memory", host)
    assert out["status"] == "done" and out["state"] == "ready", out
    assert out["detail"] == "memory by meaning is ready"
    assert len(fake.commands("memory/run.sh", "start")) == 1      # started once, never again while it was waited for
