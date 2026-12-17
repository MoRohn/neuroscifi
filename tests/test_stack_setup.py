"""`nsf setup`, the full install: the four stack services brought up through neuroscifi.stack (a fake docker:
tests/stack_fakes.py), consent before any download, --without, --core, a computer without Docker, research on its
own, --idle, the version 2 record, the wizard's three questions, and the exit codes. No test reaches real docker, a
real run.sh or the network (tests/conftest.py)."""
import json
import re
import socket

import pytest

pytest.importorskip("cryptography")

from neuroscifi import cli, setup_cli  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.pocket import tls  # noqa: E402
from neuroscifi.resources import idle  # noqa: E402
from neuroscifi.stack import services, weights  # noqa: E402
from neuroscifi.webcortex import autonomy  # noqa: E402
from neuroscifi.webcortex.providers import keys  # noqa: E402
from stack_fakes import GIB, FakeDocker, everything_running  # noqa: E402

LAN = "192.0.2.10"
PLENTY = {"total_bytes": 128 * GIB, "available_bytes": 100 * GIB}
FAKE_KEY = "BSAfakeWizardKey0123456789"


def install(root, *names):
    """Sparse files at the catalog's sizes: what status checks (by size, nothing is read)."""
    for name in names:
        for folder in weights.folders(name):
            for item in weights.catalog()[folder]["files"]:
                path = root / folder / item["path"]
                path.parent.mkdir(parents=True, exist_ok=True)
                with open(path, "wb") as fh:
                    fh.truncate(item["size"])


def closed_url():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    return f"http://127.0.0.1:{port}/v1"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("NSF_SEARCH_KEY_DIR", str(tmp_path / "search"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("NSF_INFERENCE_KEY_FILE", str(tmp_path / "no-inference-key"))
    monkeypatch.delenv("NSF_DB", raising=False)
    monkeypatch.setattr(tls, "DEFAULT_CA_DIR", tmp_path / "ca")
    monkeypatch.setattr(tls, "lan_addresses", lambda: [LAN])
    monkeypatch.setattr(socket, "gethostname", lambda: "spark")
    return tmp_path


class Computer:
    """The computer setup sees: a fake docker, the weights folder and the Host `setup_cli.stack_host` returns."""

    def __init__(self, tmp_path, containers, *, weights_of=("model", "memory", "voice", "vision"), images=None,
                 docker=True, after_start="healthy"):
        self.models = tmp_path / "models"
        install(self.models, *weights_of)
        self.fake = FakeDocker(containers, images=self.all_images(tmp_path) if images is None else images,
                               after_start=after_start)
        self.fake.key_dir = tmp_path / "home" / ".config" / "neuroscifi" / "inference"     # vision.env's folder
        self.docker = docker
        self.tmp_path = tmp_path
        self.verified, self.damaged = [], {}

    @staticmethod
    def all_images(tmp_path):
        host = services.Host(runner=FakeDocker(), which=lambda n: n, models=tmp_path, home=tmp_path)
        return {image["ref"] for name in services.NAMES for image in services.images(name, host)}

    def host(self):
        ticks = iter(range(0, 10 ** 6, 5))
        return services.Host(runner=self.fake, which=lambda n: f"/usr/bin/{n}" if self.docker or n != "docker" else
                             None, memory=lambda: PLENTY, disk=lambda path: 900 * GIB, sleep=lambda s: None,
                             monotonic=lambda: next(ticks), models=self.models, home=self.tmp_path / "home",
                             verifier=self.verify)

    def verify(self, folder, *, base=None, progress=None, force=False):
        """The weights' sha256 check (the sparse files here match no catalog hash): each folder checked, and the
        files listed in `self.damaged` reported as not matching."""
        self.verified.append(folder)
        bad = [str(base / path) for path in self.damaged.get(folder, ())]
        return {"folder": folder, "checked_bytes": weights.total_bytes(folder), "bad": bad}


@pytest.fixture
def computer(home, monkeypatch):
    """computer(containers, **options) -> Computer, and setup is given its Host."""
    def make(containers=None, **options):
        made = Computer(home, everything_running() if containers is None else containers, **options)
        monkeypatch.setattr(setup_cli, "stack_host", made.host)
        return made
    # FakeDocker simulates the Linux stack, including services unavailable on a Mac.
    from neuroscifi import machine
    from neuroscifi.machine import select

    with machine.use(select.build("linux")):
        yield make


@pytest.fixture
def configured(monkeypatch):
    """The model and memory configure logic replaced by stubs that answer as a configured individual does, and
    record when they ran (after the service was brought up)."""
    calls = []

    def stub(name):
        def configure(report, a, db):
            calls.append(name)
            if getattr(a, "no_" + name):
                setup_cli._step(report, name, "skipped", a.skip_why[name])
            else:
                setup_cli._step(report, name, "already done", f"{name} configured (stub)")
        return configure
    monkeypatch.setattr(setup_cli, "_model", stub("model"))
    monkeypatch.setattr(setup_cli, "_memory", stub("memory"))
    return calls


def setup(capsys, home, *extra, json_out=True):
    argv = ["setup", "--db", str(home / "ind.sqlite"), "--model-url", closed_url(), *extra]
    code = cli.main(argv + (["--json"] if json_out else []))
    out = capsys.readouterr()
    return code, (json.loads(out.out) if json_out else out.out), out.err


def statuses(report):
    return {s["step"]: s["status"] for s in report["steps"]}


def step(report, name):
    return next(s for s in report["steps"] if s["step"] == name)


def tree(root):
    return {str(p.relative_to(root)): p.read_bytes() if p.is_file() else None for p in sorted(root.rglob("*"))
            if "models" not in p.parts}


def record(home):
    return json.loads((home / "config" / "neuroscifi" / "setup.json").read_text())


# ---- bringing the services up ------------------------------------------------------------------------------------
def test_everything_already_running_is_already_done_and_nothing_is_restarted(capsys, home, computer, configured):
    pc = computer()
    code, report, _ = setup(capsys, home)
    assert code == 0 and report["profile"] == "full" and report["complete"] is True
    # the three that run are left as they are; the search engine runs too, and research is pointed at it once
    assert {name: statuses(report)[name] for name in services.NAMES} == {
        "search": "done", "model": "already done", "memory": "already done", "voice": "already done"}
    assert [s["step"] for s in report["steps"]] == ["individual", "web", "pocket_tls", "ca_export", "search", "model",
                                                    "memory", "voice", "vision", "brave", "push", "autonomy", "files"]
    assert statuses(report)["vision"] == "done" and "it starts when a step needs it" in step(report, "vision")["detail"]
    assert statuses(report)["files"] == "done"
    assert not pc.fake.changed_anything(), pc.fake.calls
    assert configured == ["model", "memory"]
    saved = record(home)
    assert saved["version"] == 2 and saved["profile"] == "full" and saved["stack"] == list(services.NAMES)
    assert saved["on_demand"] == ["vision"] and report["on_demand"] == ["vision"]
    assert [s["name"] for s in saved["services"]] == ["research", "console", "pocket"]
    assert saved["db"] == str(home / "ind.sqlite")


def searxng_url(home):
    from contextlib import closing
    from neuroscifi.webcortex import state
    with closing(store.open_existing(home / "ind.sqlite")) as db:
        return state.get_config(db).searxng_url


def test_a_search_engine_that_already_runs_is_given_to_research_once(capsys, home, computer, configured):
    """`nsf web searxng start` writes the individual's search address only when it starts the container itself: with
    the container up already, setup writes it, and a second run finds it there."""
    pc = computer()
    code, report, _ = setup(capsys, home)
    search = step(report, "search")
    assert code == 0 and search["status"] == "done", search
    assert search["detail"] == "the search engine runs and answers; research now uses it"
    assert searxng_url(home) == search["searxng_url"] == "http://127.0.0.1:8888"
    code, report, _ = setup(capsys, home)
    assert code == 0 and step(report, "search")["status"] == "already done"
    assert step(report, "search")["detail"] == "the search engine runs and answers"
    assert not pc.fake.changed_anything(), pc.fake.calls


def test_a_search_address_the_owner_emptied_by_hand_stays_empty(capsys, home, computer, configured):
    from contextlib import closing
    from neuroscifi.webcortex import state
    computer()
    assert setup(capsys, home)[0] == 0 and searxng_url(home)
    with closing(store.open_existing(home / "ind.sqlite")) as db:
        state.set_config(db, {"searxng_url": ""}, 2.0, by="owner:cli")
    code, report, _ = setup(capsys, home)
    search = step(report, "search")
    assert code == 0 and search["status"] == "already done" and searxng_url(home) == ""
    assert search["detail"].endswith("research does not use it, as you chose (use it: nsf web searxng start)")


def test_a_dry_run_says_research_would_use_the_search_engine_and_writes_nothing(capsys, home, computer, configured):
    computer()
    code, report, _ = setup(capsys, home, "--dry-run")
    search = step(report, "search")
    assert code == 0 and search["status"] == "would do", search
    assert search["detail"] == "the search engine runs and answers, and let research use it"
    assert not (home / "ind.sqlite").exists()
    assert setup(capsys, home)[0] == 0                       # now for real, then a dry run changes nothing either
    before = searxng_url(home)
    code, report, _ = setup(capsys, home, "--dry-run")
    assert step(report, "search")["status"] == "already done" and searxng_url(home) == before


def test_the_plan_says_what_is_loaded_and_what_setup_still_has_to_load(capsys, home, computer, monkeypatch):
    computer({k: v for k, v in everything_running().items() if not k.startswith("neuroscifi-memory")})
    Wizard(monkeypatch, "", "n")
    assert cli.main(["setup"]) == 0
    out = capsys.readouterr().out
    assert re.search(r"^  Memory: all of them together hold about \d+ GB\. What setup starts now needs about "
                     r"\d+ GB; \d+ GB is free\.$", out, re.M), out
    computer()
    Wizard(monkeypatch, "", "n")
    assert cli.main(["setup"]) == 0
    out = capsys.readouterr().out
    assert re.search(r"^  Memory: all of them together hold about \d+ GB, and they are loaded already\.$", out, re.M)


def test_a_stopped_service_is_started_and_then_configured(capsys, home, computer, configured):
    running = everything_running()
    del running["neuroscifi-vllm"]
    pc = computer(running)
    order = []
    real_model = setup_cli._model
    setup_cli._model = lambda report, a, db: order.append(len(pc.fake.commands("vllm/run.sh", "start"))) \
        or real_model(report, a, db)
    try:
        code, report, err = setup(capsys, home)
    finally:
        setup_cli._model = real_model
    model = step(report, "model")
    assert code == 0 and model["status"] == "done", model
    assert model["detail"].startswith("the local model is ready; model configured")
    assert len(pc.fake.commands("vllm/run.sh", "start")) == 1 and order == [1]      # configured after the start
    assert not pc.fake.commands("stop") and not pc.fake.commands("voice/run.sh", "start")
    assert "model   starting the local model" in err                                 # progress, beside the JSON


def test_missing_weights_without_a_yes_need_attention_and_nothing_is_fetched(capsys, home, computer, configured,
                                                                             monkeypatch):
    pc = computer({k: v for k, v in everything_running().items() if k != "neuroscifi-vllm"},
                  weights_of=("memory", "voice"))
    monkeypatch.setattr(weights, "download", lambda *a, **k: pytest.fail("downloaded without a yes"))
    code, report, _ = setup(capsys, home)
    model = step(report, "model")
    assert code == 3 and report["complete"] is False and model["status"] == "needs attention"
    assert "31.2 GB" in model["detail"] and "needs your yes" in model["detail"] and model["fix"] == "nsf setup --yes"
    assert statuses(report)["memory"] == statuses(report)["voice"] == "already done"
    assert not pc.fake.changed_anything(), pc.fake.calls
    assert record(home)["stack"] == list(services.NAMES)                           # still included: nsf start says so


def test_with_yes_the_weights_are_downloaded_and_the_service_started(capsys, home, computer, configured, monkeypatch):
    pc = computer({k: v for k, v in everything_running().items() if k != "neuroscifi-vllm"},
                  weights_of=("memory", "voice", "vision"))
    fetched = []

    def download(folder, root=None, *, progress=None, opener=None, base=None):
        fetched.append((folder, base))
        install(pc.models, "model")
        return {"folder": folder, "fetched_bytes": weights.total_bytes(folder), "files": []}
    monkeypatch.setattr(weights, "download", download)
    code, report, _ = setup(capsys, home, "--yes")
    model = step(report, "model")
    assert code == 0 and model["status"] == "done" and "downloaded 31.2 GB" in model["detail"], model
    assert fetched == [("qwen3-30b-a3b-instruct-2507-fp8", pc.models / "qwen3-30b-a3b-instruct-2507-fp8")]
    assert pc.fake.commands("vllm/run.sh", "start")


def test_without_leaves_one_out_and_the_record_says_so(capsys, home, computer, configured):
    pc = computer({})
    code, report, _ = setup(capsys, home, "--without", "voice", "--no-memory")
    assert code == 0, report
    assert (step(report, "voice")["status"], step(report, "voice")["detail"]) == ("skipped", "--without voice")
    assert step(report, "memory")["detail"] == "--no-memory"
    assert statuses(report)["search"] == statuses(report)["model"] == "done"
    assert not pc.fake.commands("voice/run.sh") and not pc.fake.commands("memory/run.sh")
    assert record(home)["stack"] == ["search", "model"] and report["stack"] == ["search", "model"]


def test_core_starts_nothing_and_still_configures_what_answers(capsys, home, monkeypatch):
    monkeypatch.setattr(setup_cli, "stack_host", lambda: pytest.fail("--core asks nothing of docker"))
    code, report, _ = setup(capsys, home, "--core")
    assert code == 0 and report["profile"] == "core" and report["stack"] == []
    assert statuses(report)["search"] == statuses(report)["voice"] == "skipped"
    assert "no model answered" in step(report, "model")["detail"]                  # probed, as before
    assert record(home)["profile"] == "core" and record(home)["stack"] == []


def test_without_docker_four_parts_need_attention_and_the_core_is_usable(capsys, home, computer):
    computer({}, docker=False)
    code, text, _ = setup(capsys, home, json_out=False)
    assert code == 3
    for name in services.NAMES:
        line = re.search(rf"^ +\d+\. {name} +needs attention +(.*)$", text, re.M)
        assert line and "Docker is not installed on this computer" in line.group(1), (name, text)
    summary = text.split("These parts need attention:")[1].split("Next:")[0]
    assert "NeuroSciFi is set up, and you can start it now." in text
    # one reason of this computer stops all four: one fix, and the core install as the alternative
    assert re.search(r"^ +\d+\. vision +needs attention +the vision model cannot run here: Docker is not installed",
                     text, re.M), text
    assert summary.splitlines()[1:] == [
        "  The search engine, the local model, memory by meaning, voice and the vision model: Docker is not installed "
        "on this computer.",
        "            Install Docker, then run: nsf setup",
        "            Or set NeuroSciFi up without them: nsf setup --core"]
    assert "--without" not in summary
    assert re.search(r"^ +1\. individual +done", text, re.M) and re.search(r"^ +3\. pocket_tls +done", text, re.M)
    assert "1. Start it:     nsf start" in text and record(home)["version"] == 2


# ---- research on its own and idle unloading -----------------------------------------------------------------------
def autonomy_of(home):
    db = store.open_existing(home / "ind.sqlite")
    try:
        return autonomy.enabled(db), autonomy.policy(db)["record"]
    finally:
        db.close()


def test_autonomy_is_turned_on_by_default_and_a_second_run_says_already_done(capsys, home):
    code, report, _ = setup(capsys, home, "--core")
    auto = step(report, "autonomy")
    assert code == 0 and auto["status"] == "done" and "nsf web autonomy disable" in auto["detail"]
    enabled, rec = autonomy_of(home)
    assert enabled and rec["enabled_by"] == "owner:setup"
    again = step(setup(capsys, home, "--core")[1], "autonomy")
    assert again["status"] == "already done" and autonomy_of(home)[1]["enabled_at"] == rec["enabled_at"]


def test_autonomy_can_be_declined(capsys, home):
    for flag in (["--no-autonomy"], ["--without", "autonomy"]):
        code, report, _ = setup(capsys, home, "--core", *flag)
        auto = step(report, "autonomy")
        assert code == 0 and auto["status"] == "skipped" and auto["detail"].startswith(" ".join(flag))
        assert autonomy_of(home)[0] is False


def test_autonomy_the_owner_turned_off_stays_off(capsys, home):
    setup(capsys, home, "--core")
    db = store.open_existing(home / "ind.sqlite")
    try:
        autonomy.disable(db, 5.0, by="owner:cli")
    finally:
        db.close()
    auto = step(setup(capsys, home, "--core")[1], "autonomy")
    assert auto["status"] == "already done" and "kept off, as you chose" in auto["detail"]
    assert autonomy_of(home)[0] is False


def test_idle_sets_the_suggested_timeouts_once(capsys, home, computer, configured):
    computer()
    code, text, _ = setup(capsys, home, json_out=False)
    assert code == 0 and not re.search(r"^ +\d+\. idle ", text, re.M) and text.count("nsf setup --idle") == 1
    code, report, _ = setup(capsys, home, "--idle")
    assert code == 0 and step(report, "idle")["status"] == "done", step(report, "idle")
    assert "the local model after 30 minutes" in step(report, "idle")["detail"]
    timeouts = idle.Idle(home / "ind.sqlite").timeouts()
    assert timeouts == {"vllm": 1800.0, "asr": 900.0, "tts": 900.0, "searxng": None, "embed": 900.0, "rerank": 900.0,
                        "vision": None}           # on demand: its own default only while it is loaded, setup sets none
    assert step(setup(capsys, home, "--idle")[1], "idle")["status"] == "already done"
    code, text, _ = setup(capsys, home, "--idle", json_out=False)
    assert "nsf setup --idle" not in text


# ---- dry run, the wizard -------------------------------------------------------------------------------------------
def test_a_dry_run_asks_nothing_changes_nothing_and_names_the_sizes(capsys, home, computer, configured,
                                                                    monkeypatch):
    monkeypatch.setattr(setup_cli, "_tty", lambda: True)
    monkeypatch.setattr(setup_cli.ASK, "line", lambda prompt: pytest.fail("a dry run asks nothing"))
    pc = computer({k: v for k, v in everything_running().items() if k != "neuroscifi-vllm"},
                  weights_of=("memory",))
    code, text, _ = setup(capsys, home, "--dry-run", json_out=False)
    assert code == 0 and tree(home) == {}
    assert re.search(r"^ +6\. model +would do +download about 31 GB from the internet \(after your yes\), then start "
                     r"the local model", text, re.M), text
    assert re.search(r"^ +8\. voice +already done", text, re.M)
    assert "Nothing was changed (--dry-run)." in text and not pc.fake.changed_anything()


class Wizard:
    """Scripted answers to the wizard's questions; records each prompt."""

    def __init__(self, monkeypatch, *answers, secret=""):
        self.answers, self.secret_answer, self.prompts = list(answers), secret, []
        monkeypatch.setattr(setup_cli, "_tty", lambda: True)
        monkeypatch.setattr(setup_cli.ASK, "line", self.line)
        monkeypatch.setattr(setup_cli.ASK, "secret", self.secret)

    def line(self, prompt):
        self.prompts.append(prompt)
        return self.answers.pop(0)

    def secret(self, prompt):
        self.prompts.append(prompt)
        return self.secret_answer


def test_the_wizard_shows_the_plan_and_no_changes_nothing(capsys, home, computer, monkeypatch):
    pc = computer({k: v for k, v in everything_running().items() if k != "neuroscifi-vllm"},
                  weights_of=("memory", "voice", "vision"))
    wizard = Wizard(monkeypatch, "", "n")
    assert cli.main(["setup"]) == 0
    out = capsys.readouterr().out
    assert wizard.prompts[0].startswith("Where should it be kept? Press Enter for the usual place (")
    assert wizard.prompts[1] == "Continue? [Y/n] " and len(wizard.prompts) == 2
    assert "This is what setup will do:" in out
    assert "  The local model: answers and research are written on this computer.\n      Now: not installed " \
           "(missing the weights). Setup: will download about 31 GB, then start it." in out
    assert "  Voice: you can talk to your Neuro agent and hear the answers.\n      Now: ready. Setup: nothing to do." in out
    assert "To download: about 31 GB from the internet." in out and "Time: about " in out
    assert out.rstrip().endswith("Setup stopped. Nothing was changed.")
    assert tree(home) == {} and not pc.fake.changed_anything()


def test_the_wizards_yes_allows_the_download_and_enter_skips_brave(capsys, home, computer, configured, monkeypatch):
    pc = computer({k: v for k, v in everything_running().items() if k != "neuroscifi-vllm"},
                  weights_of=("memory", "voice", "vision"))
    monkeypatch.setattr(weights, "download", lambda folder, root=None, **kw: install(pc.models, "model")
                        or {"fetched_bytes": 1, "folder": folder, "files": []})
    wizard = Wizard(monkeypatch, "", "", "")       # Enter for the usual place, Enter for yes, Enter skips the folder
    assert cli.main(["setup", "--model-url", closed_url()]) == 0
    out = capsys.readouterr().out
    assert wizard.prompts[2].startswith("Paste it and press Enter (it is not shown), or just press Enter to skip")
    assert wizard.prompts[3] == "Type a folder to allow, or just press Enter to skip: "
    assert re.search(r"^ +14\. actions +skipped", out, re.M)
    assert (home / "data" / "neuroscifi" / "individual.sqlite").is_file()
    assert re.search(r"^ +6\. model +done", out, re.M) and re.search(r"^ +10\. brave +skipped", out, re.M)
    assert keys.key_state("brave")["key"] == "missing" and pc.fake.commands("vllm/run.sh", "start")


def test_a_key_pasted_into_the_wizard_is_stored_and_never_shown(capsys, home, computer, configured, monkeypatch):
    computer()
    wizard = Wizard(monkeypatch, "y", "", secret=FAKE_KEY + "\n")      # Enter skips the folder question
    assert cli.main(["setup", "--db", str(home / "ind.sqlite")]) == 0               # --db: no question (a)
    out = capsys.readouterr().out
    assert len(wizard.prompts) == 3 and wizard.prompts[0] == "Continue? [Y/n] "
    assert keys.read_key("brave") == FAKE_KEY and FAKE_KEY not in out
    assert re.search(r"^ +10\. brave +done", out, re.M)
    Wizard(monkeypatch, "y", "")                                      # a key is stored: no question
    assert cli.main(["setup"]) == 0                                   # the record names the individual
    assert "Paste it" not in capsys.readouterr().out


def test_the_json_report_has_the_profile_and_whether_it_is_complete(capsys, home, computer, configured):
    computer({}, docker=False)
    code, report, _ = setup(capsys, home)
    assert code == 3 and report["profile"] == "full" and report["complete"] is False and report["ok"] is True
    code, report, _ = setup(capsys, home, "--core")
    assert code == 0 and report["profile"] == "core" and report["complete"] is True


def test_a_new_individual_gets_one_line_on_whether_its_disk_is_encrypted(capsys, home, monkeypatch):
    from neuroscifi import disk
    verdicts = iter([{"status": "ok", "detail": "backing device 254:0 is dm-crypt (LUKS2)"},
                     {"status": "warn", "detail": "unknown: no dm-crypt evidence for device 259:2"},
                     {"status": "warn", "detail": "memory-backed (tmpfs at /tmp): nothing is written to a disk"}])
    monkeypatch.setattr(disk, "encryption", lambda path: (None, next(verdicts)))
    notes = []
    for name in ("a", "b", "c"):
        code, text, _ = setup(capsys, home, "--core", "--db", str(home / f"{name}.sqlite"), json_out=False)
        assert code == 0
        notes.append(text.splitlines()[2].strip())
    assert notes[0] == "Its folder is on an encrypted disk."
    assert notes[1].startswith("Its folder is not on a disk this computer shows as encrypted")
    assert notes[2].startswith("2.")                                    # cannot tell: nothing is said


@pytest.mark.parametrize("flags", [(), ("--core", "--no-autonomy")])
def test_new_setup_schedules_sleep_and_respects_later_choices(capsys, home, computer, configured, monkeypatch, flags):
    from contextlib import closing
    from datetime import datetime, timedelta

    from neuroscifi.resources import policy
    from neuroscifi.sleep import config, cycle, report

    computer()
    assert setup(capsys, home, *flags)[0] == 0
    path = home / "ind.sqlite"
    monkeypatch.setattr(policy, "background_gate", lambda *a, **kw: {"allowed": True, "reason": None, "why": None})
    with closing(store.open_existing(path)) as db:
        saved = config.load(db)
        assert saved.set_by == "setup" and saved.config == config.SleepConfig(enabled=True)
        # Use tomorrow by the machine's clock, even across a DST transition.
        night = (datetime.fromtimestamp(saved.set_at) + timedelta(days=1)).replace(
            hour=23, minute=0, second=0, microsecond=0).timestamp()
        assert cycle.advance(db, night - 900)["action"] == "no_window"
        for tick in range(8):
            cycle.advance(db, night + tick * 900)
            if report.last(db):
                break
        last = report.last(db)
        assert last and last["trigger"] == "schedule" and last["state"] == "completed"
        choice = config.save(db, config.SleepConfig(enabled=False, intensity="light"), night + 7200, by="owner:cli")
    assert setup(capsys, home, *flags)[0] == 0
    with closing(store.open_existing(path)) as db:
        assert config.load(db) == choice
        assert cycle.advance(db, night + 86400) == {"action": "off"}


@pytest.mark.parametrize("raw", [None, "{damaged"])
def test_setup_preserves_legacy_or_damaged_sleep_setting(capsys, home, computer, configured, raw):
    from contextlib import closing
    import time

    from neuroscifi.sleep import config

    computer()
    path = home / "ind.sqlite"
    with closing(store.create(path, time.time())) as db:
        if raw is not None:
            with store.write(db):
                db.execute("INSERT INTO meta(key,value) VALUES(?,?)", (config.META_KEY, raw))
        before = config.load(db)
        assert not before.config.enabled
    assert setup(capsys, home, "--core")[0] == 0
    with closing(store.open_existing(path)) as db:
        assert config.load(db) == before
