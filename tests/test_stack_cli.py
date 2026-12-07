"""`nsf services`: one plain line per stack service, --json with the detail, the setup record's stack and database,
start / stop / restart / wait and their exit codes, against a fake docker (tests/stack_fakes.py)."""
import json

import pytest

from neuroscifi import cli
from neuroscifi.stack import cli as stack_cli, services
from stack_fakes import GIB, FakeDocker, everything_running
from test_stack_services import all_images, install


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("NSF_DB", raising=False)
    root = tmp_path / "models"
    install(root, "model", "memory", "voice")
    running = everything_running()
    for box in ("neuroscifi-memory", "neuroscifi-memory-ports"):
        del running[box]
    docker = FakeDocker(running, all_images(tmp_path))
    real = services.Host

    def host():
        return real(runner=docker, which=lambda n: n, memory=lambda: {"total_bytes": 128 * GIB,
                                                                       "available_bytes": 90 * GIB},
                    disk=lambda path: 900 * GIB, sleep=lambda s: None, models=root, home=tmp_path / "home")
    monkeypatch.setattr(services, "Host", host)
    return docker


def run(capsys, *argv):
    code = cli.main(["services", *argv])
    out = capsys.readouterr()
    return code, out.out, out.err


def test_status_is_one_plain_line_per_service(fake, capsys):
    code, out, _ = run(capsys)
    lines = out.splitlines()
    assert code == 0 and len(lines) == 4
    assert lines[0].split()[:2] == ["search", "ready."] and "your own search engine" in lines[0]
    assert lines[2].startswith("  memory  stopped. Memory by meaning: memory finds a fact asked in other words.")
    assert lines[2].endswith("Run: nsf services start memory")
    assert "/" not in out.replace("nsf services start memory", "")     # no paths, no codes
    assert not fake.changed_anything()


def test_status_json_carries_the_detail(fake, capsys):
    code, out, _ = run(capsys, "status", "--json")
    report = json.loads(out)
    assert code == 0 and report["stack"] == ["search", "model", "memory", "voice"] and report["record"] is None
    states = {item["service"]: item["state"] for item in report["services"]}
    assert states == {"search": "ready", "model": "ready", "memory": "stopped", "voice": "ready"}
    memory = report["services"][2]
    assert memory["containers"]["neuroscifi-memory"] == {"status": "missing"} and memory["memory_bytes"] > 0


def test_the_record_names_the_stack_and_the_database(fake, capsys, tmp_path):
    record = tmp_path / "config" / "neuroscifi" / "setup.json"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"version": 2, "profile": "full", "stack": ["model", "voice"],
                                  "db": str(tmp_path / "db.sqlite")}))
    code, out, _ = run(capsys, "--json")
    report = json.loads(out)
    assert [item["service"] for item in report["services"]] == ["model", "voice"]
    assert report["db"] == str(tmp_path / "db.sqlite") and report["record"] == str(record)
    record.write_text(json.dumps({"version": 1, "db": "/somewhere/db.sqlite", "services": []}))
    code, out, err = run(capsys, "--json")        # a record of an earlier version is a core install, as for nsf start
    report = json.loads(out)
    assert report["stack"] == [] and report["db"] == "/somewhere/db.sqlite" and "services" not in json.dumps(
        report.get("services") or [])
    assert code == 0 and stack_cli.OLD_RECORD in err and "run `nsf setup` to add them" in err
    assert stack_cli.read_record(record)["profile"] == "core" and stack_cli.read_record(record)["without"] is None
    report = json.loads(run(capsys, "--json", "--db", str(tmp_path / "other.sqlite"))[1])
    assert report["db"] == str(tmp_path / "other.sqlite")
    record.write_text("{not json")
    code, out, err = run(capsys)
    assert code == 0 and len(out.splitlines()) == 4 and "could not be read" in err


def test_start_starts_what_is_stopped_and_leaves_the_rest(fake, capsys):
    del fake.boxes["neuroscifi-searxng"]
    code, out, _ = run(capsys, "start")
    assert code == 3                         # the search engine needs the database
    lines = out.splitlines()
    assert lines[0].startswith("  search  needs attention:") and "--db PATH" in lines[0]
    assert lines[1] == "  model   already done: the local model runs and answers"
    assert lines[2].startswith("  memory  done: memory by meaning is ready")
    assert fake.commands("memory/run.sh", "start") and not fake.commands("vllm/run.sh", "start")
    assert not fake.commands("voice/run.sh", "start")


def test_start_named_services_with_the_database(fake, capsys, tmp_path, monkeypatch):
    del fake.boxes["neuroscifi-searxng"]
    monkeypatch.setenv("NSF_DB", str(tmp_path / "db.sqlite"))
    code, out, _ = run(capsys, "start", "search")
    assert code == 0 and out.startswith("  search  done")
    assert fake.commands("searxng", "start", "--db", str(tmp_path / "db.sqlite"))


def test_stop_restart_wait_and_an_unknown_name(fake, capsys):
    code, out, _ = run(capsys, "stop", "voice")
    assert code == 0 and out == "  voice   done: voice is stopped\n"
    code, out, _ = run(capsys, "wait", "voice", "--timeout", "5")
    assert code == 3 and "needs attention" in out
    code, out, _ = run(capsys, "restart", "model")
    assert code == 0 and "done" in out
    code, out, err = run(capsys, "start", "kitchen")
    assert code == 2 and "unknown service kitchen" in err


def test_start_never_downloads(fake, capsys, tmp_path, monkeypatch):
    from neuroscifi.stack import weights
    for item in weights.catalog()["kokoro-82m"]["files"]:
        (tmp_path / "models" / "kokoro-82m" / item["path"]).unlink()
    del fake.boxes["neuroscifi-voice-tts"], fake.boxes["neuroscifi-voice-asr"]
    code, out, _ = run(capsys, "start", "voice")
    assert code == 3 and "not installed" in out and out.rstrip().endswith("Run: nsf services fetch voice --yes")
    assert not fake.changed_anything()


def test_the_help_names_the_actions():
    assert stack_cli.ACTIONS == ("status", "start", "stop", "restart", "wait", "fetch", "verify", "probe")
    with pytest.raises(SystemExit):
        cli.main(["services", "--help"])
