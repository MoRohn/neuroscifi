"""`nsf setup`'s vision step: the vision model is part of the standard install, installed and set up for the
individual, and never started by setup, `nsf start` or `nsf services start` without its name (a step that needs it
starts it; resources/idle.py stops it once idle). Its weights are checked once where they are, moved into place from
the folder an earlier version put them in, or downloaded after the owner's yes; its image is the local model's and is
never pulled for it alone; its key file comes from deploy/vision/run.sh key; settings the owner made by hand are
kept. A fake docker and run.sh (tests/stack_fakes.py) and temporary folders: nothing here starts a container,
downloads anything or reads the owner's folders."""
import json
import os
import re
import stat
import threading
import time

import pytest

pytest.importorskip("cryptography")

from neuroscifi import cli, setup_cli, start_cli  # noqa: E402
from neuroscifi.inference import config as iconfig  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.stack import services, weights  # noqa: E402
from stack_fakes import GIB, FakeDocker, everything_running  # noqa: E402
import test_stack_setup as stack_setup  # noqa: E402
from test_stack_setup import Computer, Wizard, install, record, setup, statuses, step  # noqa: E402

home, computer, configured = stack_setup.home, stack_setup.computer, stack_setup.configured     # its fixtures

FOLDER = "holo-3.1-9b"
SIZE = weights.total_bytes(FOLDER)
OLD = (".cache", "neuroscifi", "nervous", "vision")
LATER = "it is not started now: it starts when a step needs it, and stops once idle"


def remembering(pc):
    """The fake sha256 check, remembering what it checked (as the stamp does): a folder is read once."""
    seen = set()

    def verify(folder, *, base=None, progress=None, force=False):
        pc.verified.append(folder)
        first = folder not in seen or force
        seen.add(folder)
        bad = [str(base / path) for path in pc.damaged.get(folder, ())]
        return {"folder": folder, "checked_bytes": weights.total_bytes(folder) if first else 0, "bad": bad}
    pc.verify = verify
    return pc


def vision_row(where):
    db = store.open_existing(where / "ind.sqlite")
    try:
        return setup_cli._vision_row(db), setup_cli._vision_note(db)
    finally:
        db.close()


def key_dir(where):
    return where / "home" / ".config" / "neuroscifi" / "inference"


def host_with(pc, monkeypatch, **facts):
    """setup's Host for `pc`, with some of its facts replaced (disk, read_memory)."""
    def make():
        host = pc.host()
        for name, value in facts.items():
            setattr(host, name, value)
        return host
    monkeypatch.setattr(setup_cli, "stack_host", make)


# ---- the weights: in place, in the old folder, missing -----------------------------------------------------------
def test_weights_in_place_are_checked_once_and_the_model_is_set_up_never_started(capsys, home, computer, configured):
    pc = remembering(computer())
    code, report, err = setup(capsys, home)
    vision = step(report, "vision")
    assert code == 0 and vision["status"] == "done", vision
    assert vision["detail"] == f"the vision model is set up (its files checked); {LATER}"
    assert [s["step"] for s in report["steps"]].index("vision") == [s["step"] for s in report["steps"]].index(
        "voice") + 1
    assert pc.verified.count(FOLDER) == 1
    row, note = vision_row(home)
    key = key_dir(home) / "vision_api_key"
    assert row == note == {"base_url": "http://127.0.0.1:8826/v1", "model": "holo-3.1-9b", "key_file": str(key)}
    assert stat.S_IMODE(key.stat().st_mode) == 0o600 and "nsf-fake-vision-key" not in json.dumps(report) + err
    assert len(pc.fake.commands("vision/run.sh", "key")) == 1
    assert not pc.fake.commands("vision/run.sh", "start") and "neuroscifi-vision" not in pc.fake.boxes
    assert not pc.fake.commands("docker", "pull")
    assert report["on_demand"] == ["vision"] and record(home)["on_demand"] == ["vision"]
    assert "vision" not in record(home)["stack"]


def test_a_second_run_is_already_done_and_changes_nothing(capsys, home, computer, configured):
    pc = remembering(computer())
    assert setup(capsys, home)[0] == 0
    before = (vision_row(home), (key_dir(home) / "vision_api_key").read_bytes())
    code, report, _ = setup(capsys, home)
    vision = step(report, "vision")
    assert code == 0 and vision["status"] == "already done" and vision["detail"] == f"the vision model is set up; {LATER}"
    assert (vision_row(home), (key_dir(home) / "vision_api_key").read_bytes()) == before
    assert len(pc.fake.commands("vision/run.sh", "key")) == 1                # the key is not asked for again


def test_weights_in_the_old_folder_are_moved_into_place_and_checked(capsys, home, computer, configured):
    pc = remembering(computer(weights_of=("model", "memory", "voice")))
    old_root = home / "home" / os.path.join(*OLD)
    install(old_root, "vision")
    (old_root / FOLDER / "README.md").write_text("the model card\n")            # moved along, as `mv` does
    code, report, _ = setup(capsys, home)
    vision = step(report, "vision")
    assert code == 0 and vision["status"] == "done", vision
    assert vision["detail"] == f"the vision model is set up (its files moved into place and checked); {LATER}"
    assert not weights.missing(FOLDER, base=pc.models / FOLDER) and (pc.models / FOLDER / "README.md").is_file()
    assert not (old_root / FOLDER).exists() and pc.verified.count(FOLDER) == 1
    assert vision_row(home)[0]["model"] == "holo-3.1-9b"


def test_the_old_folder_is_moved_file_by_file_into_a_partial_folder(tmp_path):
    """A download stopped half way left a folder at the place: the old copy's files are renamed into it one by one,
    the partial file goes, and the old folders left empty are removed."""
    old, base = tmp_path / "cache" / FOLDER, tmp_path / "models" / FOLDER
    install(old.parent, "vision")
    first = weights.catalog()[FOLDER]["files"][0]["path"]
    base.mkdir(parents=True)
    (base / (first + weights.PART)).write_bytes(b"x" * 10)
    events = []
    out = weights.adopt(FOLDER, old, base=base, progress=events.append)
    assert out == {"folder": FOLDER, "moved_bytes": SIZE, "copied": False}
    assert not weights.missing(FOLDER, base=base) and not (base / (first + weights.PART)).exists()
    assert not old.exists() and events[-1]["done_bytes"] == SIZE


def test_across_disks_each_file_is_copied_checked_then_the_old_copy_removed(tmp_path, monkeypatch):
    body = b"vision weights " * 1000
    import hashlib
    cat = {"tiny": {"service": "vision", "repo": "o/tiny", "revision": "r" * 40, "licence": "x",
                    "files": [{"path": "sub/model.bin", "size": len(body), "sha256": hashlib.sha256(body).hexdigest()}]}}
    monkeypatch.setattr(weights, "catalog", lambda: cat)
    monkeypatch.setattr(weights, "_same_disk", lambda a, b: False)
    old, base = tmp_path / "cache" / "tiny", tmp_path / "models" / "tiny"
    (old / "sub").mkdir(parents=True)
    (old / "sub" / "model.bin").write_bytes(body)
    assert weights.adopt("tiny", old, base=base) == {"folder": "tiny", "moved_bytes": len(body), "copied": True}
    assert (base / "sub" / "model.bin").read_bytes() == body and not old.exists()
    assert stat.S_IMODE((base / "sub" / "model.bin").stat().st_mode) == 0o600
    assert weights.verify("tiny", base=base)["checked_bytes"] == 0          # checked while copied: remembered
    (old / "sub").mkdir(parents=True)                                     # a damaged copy is not taken
    (old / "sub" / "model.bin").write_bytes(bytes(reversed(body)))
    (base / "sub" / "model.bin").unlink()
    with pytest.raises(weights.WeightsError, match="does not match the pinned sha256"):
        weights.adopt("tiny", old, base=base)
    assert (old / "sub" / "model.bin").exists() and not (base / "sub" / "model.bin").exists()
    assert not (base / "sub" / ("model.bin" + weights.PART)).exists()


def test_missing_weights_with_a_yes_are_downloaded_and_the_image_is_not_pulled(capsys, home, computer, configured,
                                                                               monkeypatch):
    pc = remembering(computer(weights_of=("model", "memory", "voice")))
    fetched = []

    def download(folder, root=None, *, progress=None, opener=None, base=None):
        fetched.append((folder, base))
        install(pc.models, "vision")
        return {"folder": folder, "fetched_bytes": weights.total_bytes(folder), "files": []}
    monkeypatch.setattr(weights, "download", download)
    code, report, _ = setup(capsys, home, "--yes")
    vision = step(report, "vision")
    assert code == 0 and vision["status"] == "done", vision
    assert vision["detail"].startswith("the vision model is set up (downloaded about 19 GB")
    assert fetched == [(FOLDER, pc.models / FOLDER)]
    assert not pc.fake.commands("docker", "pull") and not pc.fake.commands("vision/run.sh", "start")


def test_missing_weights_without_a_yes_need_attention_and_nothing_is_fetched(capsys, home, computer, configured,
                                                                             monkeypatch):
    pc = computer(weights_of=("model", "memory", "voice"))
    monkeypatch.setattr(weights, "download", lambda *a, **k: pytest.fail("downloaded without a yes"))
    code, report, _ = setup(capsys, home)
    vision = step(report, "vision")
    assert code == 3 and vision["status"] == "needs attention"
    assert vision["detail"] == ("the vision model is not installed: it needs a download of about 18.8 GB from the "
                                "internet, which needs your yes")
    assert vision["fix"] == "nsf setup --yes" and vision_row(home) == (None, None)
    assert statuses(report)["files"] == "done" and not pc.fake.changed_anything()
    assert record(home)["on_demand"] == ["vision"]                     # still included: a later yes gets it


def test_the_image_comes_with_the_local_model_and_is_never_pulled_for_vision_alone(capsys, home, computer,
                                                                                    configured, monkeypatch):
    vllm = {ref for ref in Computer.all_images(home) if "vllm/vllm-openai" in ref}
    pc = computer(images=Computer.all_images(home) - vllm)
    monkeypatch.setattr(weights, "download", lambda *a, **k: pytest.fail("nothing is downloaded"))
    code, report, _ = setup(capsys, home, "--without", "model", "--yes")
    vision = step(report, "vision")
    assert code == 3 and vision["status"] == "needs attention"
    assert vision["detail"] == "the vision model uses the local model's container image, which is not on your " \
                               "machine yet"
    assert vision["fix"] == "nsf services fetch vision --yes" and not pc.fake.commands("docker", "pull")


# ---- a machine that cannot run it -------------------------------------------------------------------------------
def test_no_gpu_needs_attention_with_the_reason_and_the_other_steps_go_on(capsys, home, computer, configured,
                                                                         monkeypatch):
    pc = computer({})
    pc.fake.info["DiscoveredDevices"] = []
    code, text, _ = setup(capsys, home, json_out=False)
    assert code == 3
    line = re.search(r"^ +\d+\. vision +needs attention +(.*)$", text, re.M)
    assert line and line.group(1) == ("the vision model cannot run here: Docker has no NVIDIA GPU device to give a "
                                      "container (CDI nvidia.com/gpu=all)"), text
    summary = text.split("These parts need attention:")[1].split("Next:")[0]
    assert "  vision    the vision model cannot run here" in summary
    assert "Run: sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml" in summary
    assert re.search(r"^ +\d+\. files +done", text, re.M) and re.search(r"^ +\d+\. autonomy +done", text, re.M)
    assert not (home / "home" / ".config").exists() and not pc.fake.commands("vision/run.sh")


def test_too_little_disk_needs_attention_and_nothing_is_downloaded(capsys, home, computer, configured, monkeypatch):
    pc = computer(weights_of=("model", "memory", "voice"))
    host_with(pc, monkeypatch, disk=lambda path: 15 * GIB)
    monkeypatch.setattr(weights, "download", lambda *a, **k: pytest.fail("nothing fits"))
    code, report, _ = setup(capsys, home, "--yes")
    vision = step(report, "vision")
    assert code == 3 and vision["status"] == "needs attention" and vision["reason"] == "low_disk"
    assert vision["detail"] == ("the vision model cannot be installed here: not enough free disk: it needs about "
                                "18.8 GB of disk; 16.1 GB is free")
    assert vision["fix"] == "nsf setup --without vision" and vision_row(home) == (None, None)


def test_too_little_memory_needs_attention(capsys, home, computer, configured, monkeypatch):
    pc = computer()
    host_with(pc, monkeypatch, read_memory=lambda: {"total_bytes": 24 * GIB, "available_bytes": 20 * GIB})
    code, report, _ = setup(capsys, home)
    vision = step(report, "vision")
    assert vision["status"] == "needs attention" and vision["reason"] == "low_memory", vision
    assert vision["detail"].startswith("the vision model cannot run here: not enough memory: your machine has 25.8 GB "
                                       "of memory; the vision model needs about 25.8 GB while it runs")
    assert vision["fix"] == "nsf setup --without vision" and not pc.fake.commands("vision/run.sh")


# ---- left out, kept, core, dry run -------------------------------------------------------------------------------
def test_without_vision_is_remembered_and_with_or_full_bring_it_back(capsys, home, computer, configured):
    pc = remembering(computer())
    code, report, _ = setup(capsys, home, "--without", "vision")
    assert code == 0 and (step(report, "vision")["status"], step(report, "vision")["detail"]) == \
        ("skipped", "--without vision")
    assert record(home)["without"] == ["vision"] and record(home)["on_demand"] == [] and report["on_demand"] == []
    code, report, _ = setup(capsys, home)
    assert step(report, "vision")["detail"] == "left out as you chose (nsf setup --with vision brings it back)"
    assert vision_row(home) == (None, None) and not pc.fake.commands("vision/run.sh")
    code, report, _ = setup(capsys, home, "--with", "vision")
    assert step(report, "vision")["status"] == "done" and record(home)["without"] == []
    setup(capsys, home, "--without", "vision")
    code, report, _ = setup(capsys, home, "--full")
    assert step(report, "vision")["status"] == "already done" and record(home)["on_demand"] == ["vision"]


def test_a_vision_setting_made_by_hand_is_kept(capsys, home, computer, configured):
    remembering(computer())
    path = home / "ind.sqlite"
    store.create(path, 1.0).close()
    own = {"base_url": "http://127.0.0.1:9826/v1", "model": "my-holo", "key_file": str(home / "my_key")}
    db = store.open_existing(path)
    try:
        iconfig.set_config(db, own, 2.0, provider="vision")
    finally:
        db.close()
    code, report, _ = setup(capsys, home)
    vision = step(report, "vision")
    assert code == 0 and vision["detail"] == (
        "the vision model is installed, with the settings you made for it (kept; see them: nsf llm status --provider "
        f"vision) (its files checked); {LATER}")
    assert vision_row(home) == (own, None)
    code, report, _ = setup(capsys, home)
    assert step(report, "vision")["status"] == "already done" and vision_row(home) == (own, None)


def test_a_setting_made_by_hand_that_is_setups_own_is_already_done(capsys, home, computer, configured):
    """The owner typed the four commands before setup could do it: the same settings, nothing to change."""
    remembering(computer())
    path = home / "ind.sqlite"
    store.create(path, 1.0).close()
    key = key_dir(home) / "vision_api_key"
    key.parent.mkdir(parents=True)
    key.write_text("nsf-typed-by-hand\n")
    key.chmod(0o600)
    same = {"base_url": "http://127.0.0.1:8826/v1", "model": "holo-3.1-9b", "key_file": str(key)}
    db = store.open_existing(path)
    try:
        iconfig.set_config(db, same, 2.0, provider="vision")
    finally:
        db.close()
    code, report, _ = setup(capsys, home)
    assert step(report, "vision")["detail"] == f"the vision model is set up (its files checked); {LATER}"
    assert vision_row(home) == (same, None) and key.read_text() == "nsf-typed-by-hand\n"


def test_a_dry_run_says_would_do_and_changes_nothing(capsys, home, computer, configured):
    pc = computer(weights_of=("model", "memory", "voice"))
    old_root = home / "home" / os.path.join(*OLD)
    install(old_root, "vision")
    code, report, _ = setup(capsys, home, "--dry-run")
    vision = step(report, "vision")
    assert code == 0 and vision["status"] == "would do"
    assert vision["detail"] == f"move the files of the vision model into place, check them and set it up; {LATER}"
    assert (old_root / FOLDER).is_dir() and not (pc.models / FOLDER).exists() and not (home / "ind.sqlite").exists()
    assert not pc.fake.commands("vision/run.sh") and not key_dir(home).exists()
    (old_root / FOLDER).rename(home / "elsewhere")                    # missing: the download, after a yes
    vision = step(setup(capsys, home, "--dry-run")[1], "vision")
    assert vision["status"] == "would do" and vision["detail"] == (
        f"download about 19 GB from the internet (after your yes), then set up the vision model; {LATER}")


def test_the_plan_screen_names_the_vision_model_and_its_download(capsys, home, computer, monkeypatch):
    computer(weights_of=("model", "memory", "voice"))
    Wizard(monkeypatch, "", "n")
    assert cli.main(["setup"]) == 0
    out = capsys.readouterr().out
    assert ("  The vision model: a step on a screen with nothing to read but its picture can find a control by its "
            "look.\n      Now: not installed (missing the weights). Setup: will download about 19 GB, then set it up "
            "(it starts only when a step needs it).") in out
    assert "To download: about 19 GB from the internet." in out


def test_core_leaves_it_as_it_is(capsys, home, monkeypatch):
    monkeypatch.setattr(setup_cli, "stack_host", lambda: pytest.fail("--core asks nothing of docker"))
    code, report, _ = setup(capsys, home, "--core")
    assert code == 0 and step(report, "vision") == {
        "step": "vision", "status": "skipped",
        "detail": "--core: not part of the core install (nsf setup --full adds it, or nsf setup --with vision)"}
    db = store.open_existing(home / "ind.sqlite")
    try:
        iconfig.set_config(db, {"base_url": "http://127.0.0.1:8826/v1", "model": "holo-3.1-9b"}, 2.0,
                           provider="vision")
    finally:
        db.close()
    vision = step(setup(capsys, home, "--core")[1], "vision")
    assert vision["status"] == "already done" and "--core leaves it as it is" in vision["detail"]


def test_without_docker_the_vision_model_joins_the_one_fix(capsys, home, computer):
    computer({}, docker=False)
    code, report, _ = setup(capsys, home)
    vision = step(report, "vision")
    assert code == 3 and vision["status"] == "needs attention" and vision["reason"] == "no_docker"
    assert setup_cli._host_wide(report, [s for s in report["steps"] if s["status"] == "needs attention"])["steps"] \
        == {"search", "model", "memory", "voice", "vision"}


# ---- nsf services and nsf start: listed, never started -------------------------------------------------------------
@pytest.fixture
def recorded(tmp_path, monkeypatch):
    """A setup record that installed the vision model, and the Host `nsf services` and `nsf start` get."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("NSF_DB", raising=False)
    db = str(tmp_path / "ind.sqlite")
    saved = {"version": 2, "db": db, "pocket_db": str(tmp_path / "ind.pocket.sqlite"),
             "console_url_file": str(tmp_path / "ind.console.url"), "profile": "full",
             "stack": ["search", "model", "memory", "voice"], "on_demand": ["vision"], "without": [],
             "services": [{"name": "research", "what": "the research worker", "argv": ["web", "work", "--db", db]}]}
    path = setup_cli.setup_record_path()
    path.parent.mkdir(mode=0o700, parents=True)
    path.write_text(json.dumps(saved))
    path.chmod(0o600)
    models = tmp_path / "models"
    install(models, "model", "memory", "voice", "vision")
    fake = FakeDocker(everything_running(), Computer.all_images(tmp_path))
    real = services.Host

    def make():
        return real(runner=fake, which=lambda n: n, memory=lambda: {"total_bytes": 128 * GIB,
                                                                     "available_bytes": 90 * GIB},
                    disk=lambda p: 900 * GIB, sleep=lambda s: None, models=models, home=tmp_path / "home")
    monkeypatch.setattr(services, "Host", make)
    monkeypatch.setattr(setup_cli, "stack_host", make)
    return fake


def test_nsf_services_lists_the_vision_model_of_the_record_as_stopped(recorded, capsys):
    assert cli.main(["services"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert [line.split()[0] for line in out] == ["search", "model", "memory", "voice", "vision"]
    assert out[-1] == ("  vision  stopped. The vision model: a step on a screen with nothing to read but its picture can "
                       "find a control by its look. The vision model is stopped; it starts when a step needs it and "
                       "stops once idle.")
    assert cli.main(["services", "start"]) == 0                       # without its name: never started
    assert not recorded.commands("vision/run.sh") and "neuroscifi-vision" not in recorded.boxes
    capsys.readouterr()
    assert cli.main(["services", "status", "--json"]) == 0
    assert [s["service"] for s in json.loads(capsys.readouterr().out)["services"]][-1] == "vision"


def test_nsf_start_names_the_vision_model_and_never_starts_it(recorded, monkeypatch, capsys):
    assert cli.main(["start", "--dry-run"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert "vision: the vision model is not started now: it starts when a step needs it, and stops once idle" in out
    assert not any("nsf services start vision" in line for line in out)
    assert start_cli.stack_of(start_cli.load_record()) == ["search", "model", "memory", "voice"]
    assert start_cli.on_demand_of(start_cli.load_record()) == ["vision"]

    class Service:
        def __init__(self, *a, **k):
            self.stdout, self.returncode, self.signals = __import__("io").StringIO(""), None, []

        def poll(self):
            return self.returncode

        def send_signal(self, sig):
            self.signals.append(sig)
            self.returncode = 0

        def wait(self, timeout=None):
            return self.returncode

        def kill(self):
            self.returncode = -9
    monkeypatch.setattr(start_cli.subprocess, "Popen", lambda *a, **k: Service())
    monkeypatch.setattr(start_cli, "WATCH_POLL", 0.01)
    seen, real_sleep = [], time.sleep

    def sleep(seconds):                    # Ctrl-C once the watcher has said all four are ready
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and sum(" is ready" in line for line in seen) < 4:
            seen.extend(capsys.readouterr().out.splitlines())
            real_sleep(0.01)
        raise KeyboardInterrupt
    monkeypatch.setattr(start_cli.time, "sleep", sleep)
    result = []
    worker = threading.Thread(target=lambda: result.append(cli.main(["start", "--no-browser"])))
    worker.start()
    worker.join(30)
    seen.extend(capsys.readouterr().out.splitlines())
    assert result == [0]
    assert "[vision] The vision model is not started now: it starts when a step needs it, and stops once idle" in seen
    assert not recorded.commands("vision/run.sh") and "neuroscifi-vision" not in recorded.boxes
