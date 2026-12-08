"""`nsf start` with the stack: a version 2 record's stack services started beside the three Python services (never
downloading, never one the idle policy unloaded) and watched until ready, the timer passes it runs (a fake clock),
Ctrl-C leaving the containers running, and a version 1 record read as a core install by start and add-phone. No test
reaches real docker, a real run.sh or the network (tests/conftest.py)."""
import io
import json
import threading
import time

import pytest

from neuroscifi import cli, setup_cli, start_cli, stack
from neuroscifi.resources import idle
from neuroscifi.stack import services, weights
from stack_fakes import GIB, FakeDocker, everything_running

PLENTY = {"total_bytes": 128 * GIB, "available_bytes": 100 * GIB}


def install(root, *names):
    for name in names:
        for folder in weights.folders(name):
            for item in weights.catalog()[folder]["files"]:
                path = root / folder / item["path"]
                path.parent.mkdir(parents=True, exist_ok=True)
                with open(path, "wb") as fh:
                    fh.truncate(item["size"])


def all_images(tmp_path):
    host = services.Host(runner=FakeDocker(), which=lambda n: n, models=tmp_path, home=tmp_path)
    return {image["ref"] for name in services.NAMES for image in services.images(name, host)}


def make_host(tmp_path, fake, weights_of=("model", "memory", "voice")):
    install(tmp_path / "models", *weights_of)
    return services.Host(runner=fake, which=lambda n: f"/usr/bin/{n}", memory=lambda: PLENTY,
                         disk=lambda path: 900 * GIB, sleep=lambda s: None, models=tmp_path / "models",
                         home=tmp_path / "home")


def write_record(tmp_path, monkeypatch, *, version=2, stack_names=("search", "model", "memory", "voice"),
                 services_=("research",)):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    db = str(tmp_path / "ind.sqlite")
    record = {"version": version, "db": db, "pocket_db": str(tmp_path / "ind.pocket.sqlite"),
              "console_url_file": str(tmp_path / "ind.console.url"),
              "services": [{"name": name, "what": f"the {name}", "argv": ["web", "work", "--db", db]}
                           for name in services_]}
    if version == 2:
        record.update(profile="full", stack=list(stack_names))
    path = setup_cli.setup_record_path()
    path.parent.mkdir(mode=0o700, parents=True)
    path.write_text(json.dumps(record))
    path.chmod(0o600)
    return record


class Polls:
    """The watcher's `stop`: each wait is one poll; `on_poll` changes the fake computer between two."""

    def __init__(self, on_poll=None, limit=50):
        self.on_poll, self.count, self.limit = on_poll, 0, limit

    def is_set(self):
        return False

    def wait(self, seconds):
        self.count += 1
        if self.on_poll:
            self.on_poll(self.count)
        return self.count > self.limit


# ---- the watcher ---------------------------------------------------------------------------------------------------
def test_the_watcher_starts_what_is_stopped_and_says_when_it_is_ready(tmp_path):
    running = everything_running()
    del running["neuroscifi-vllm"]
    fake = FakeDocker(running, all_images(tmp_path), after_start="starting")
    lines = []

    def becomes_healthy(count):
        if count == 2:
            fake.boxes["neuroscifi-vllm"]["health"] = "healthy"
    polls = Polls(becomes_healthy)
    start_cli._watch(list(stack.NAMES), str(tmp_path / "ind.sqlite"), lambda name, text: lines.append((name, text)),
                     polls, host=make_host(tmp_path, fake), poll=0)
    assert [c[2:] for c in fake.commands("start")] == [["start"]] and not fake.commands("stop")
    assert not fake.commands("wait")                                    # watched, not waited for
    assert lines[:3] == [("memory", "memory by meaning is ready: memory finds a fact asked in other words"),
                         ("voice", "voice is ready: you can talk to your Neuro agent and hear the answers"),
                         ("search", "the search engine is ready: research looks things up on the web through your "
                                    "own search engine")]
    assert lines[3] == ("model", "the local model is ready: answers and research are written on this computer")
    assert polls.count == 2


def test_the_watcher_never_downloads_and_names_the_setup_command(tmp_path, monkeypatch):
    monkeypatch.setattr(weights, "download", lambda *a, **k: pytest.fail("nsf start never downloads"))
    fake = FakeDocker({}, all_images(tmp_path))
    lines = []
    start_cli._watch(["model"], None, lambda name, text: lines.append(text), Polls(),
                     host=make_host(tmp_path, fake, weights_of=()), poll=0)
    assert len(lines) == 1 and "not installed" in lines[0] and lines[0].endswith("Run: nsf setup --yes")
    assert not fake.changed_anything(), fake.calls


def test_the_watcher_leaves_a_service_the_idle_policy_unloaded(tmp_path, monkeypatch):
    asked = []

    def ensure(name, host, **kw):
        asked.append((name, kw))
        return {"service": name, "status": "already done", "state": "unloaded",
                "detail": "the local model was unloaded while idle; it starts again when it is used"}
    monkeypatch.setattr(stack, "ensure", ensure)
    lines = []
    start_cli._watch(["model"], "db", lambda name, text: lines.append(text), Polls(), host=object(), poll=0)
    assert asked == [("model", {"db": "db", "consent": False, "wait_ready": False, "reserved": 0})]   # no wake, no
    # download
    assert lines == ["the local model was unloaded while idle; it starts again when it is used"]


def test_the_watcher_says_what_is_wrong_when_a_service_stops_while_starting(tmp_path):
    fake = FakeDocker({}, all_images(tmp_path), after_start="starting")
    lines = []

    def crashes(count):
        fake.boxes.pop("neuroscifi-vllm", None)
    start_cli._watch(["model"], None, lambda name, text: lines.append(text), Polls(crashes),
                     host=make_host(tmp_path, fake), poll=0)
    assert lines == ["the local model is stopped. Run: nsf services start model"]           # said once


def test_the_watch_is_bounded(tmp_path):
    fake = FakeDocker({}, all_images(tmp_path), after_start="starting")
    lines, clock = [], iter(range(0, 10 ** 6, 600))
    start_cli._watch(["model"], None, lambda name, text: lines.append(text), Polls(),
                     host=make_host(tmp_path, fake), poll=0, limit=1800, monotonic=lambda: next(clock))
    assert lines == ["the local model is still starting after 30 minutes. See: nsf services"]


# ---- the timer passes ------------------------------------------------------------------------------------------------
class FakeProc:
    def __init__(self, argv, code=0, done=True):
        self.argv, self.code, self.done, self.terminated = argv, code, done, False
        self.errors = io.StringIO("Traceback ...\nnsf: the instance is locked\n" if code else "")

    def poll(self):
        return self.code if self.done else None

    @property
    def returncode(self):
        return self.code

    def terminate(self):
        self.terminated, self.done = True, True

    def wait(self, timeout=None):
        return self.code

    def kill(self):
        pass


def test_the_timer_passes_run_at_the_timers_cadence(tmp_path):
    record = {"db": "/x/ind.sqlite", "services": [{"name": "research"}, {"name": "console"}]}
    clock, spawned, said, idle_set = [1000.0], [], [], [False]
    ticks = start_cli._Ticks(record, lambda name, text: said.append(text), clock=lambda: clock[0],
                             spawn=lambda argv: spawned.append(argv) or FakeProc(argv),
                             idle_on=lambda db: idle_set[0])
    for now in (1000.0, 1060.0, 1119.0):
        clock[0] = now
        ticks.poll()
    assert spawned == []                                           # the first pass after two minutes
    clock[0] = 1120.0
    ticks.poll()
    assert spawned == [["web", "tick", "--queue", "--db", "/x/ind.sqlite"],          # no idle timeout: no idle pass
                       ["sleep", "tick", "--db", "/x/ind.sqlite"]]                  # the sleep pass always runs
    idle_set[0] = True
    for now in (1180.0, 1240.0, 1300.0):
        clock[0] = now
        ticks.poll()
    assert spawned[2:] == [["resources", "tick", "--db", "/x/ind.sqlite"]] * 3
    clock[0] = 1120.0 + 15 * 60
    ticks.poll()
    assert spawned[-3:] == [["web", "tick", "--queue", "--db", "/x/ind.sqlite"],
                            ["resources", "tick", "--db", "/x/ind.sqlite"], ["sleep", "tick", "--db", "/x/ind.sqlite"]]
    assert said == []
    parser = cli.build_parser()
    for job in ticks.jobs:                                         # real commands, as the timers' units run them
        parsed = parser.parse_args(job["argv"])
        assert str(parsed.db) == "/x/ind.sqlite"
        if job["argv"][:2] == ["web", "tick"]:
            assert parsed.queue is True                            # queued for the worker nsf start runs
        elif job["argv"][:2] == ["sleep", "tick"]:
            assert parsed.sleep_command == "tick" and not hasattr(parsed, "queue")
        else:
            assert job["argv"][:2] == ["resources", "tick"] and not hasattr(parsed, "queue")
    assert ticks.lines() == ["research timer pass: nsf web tick --queue --db /x/ind.sqlite, every 15 minutes",
                             "idle-unloading pass: nsf resources tick --db /x/ind.sqlite, every minute while an idle "
                             "timeout is set",
                             "sleep pass: nsf sleep tick --db /x/ind.sqlite, every 15 minutes (it does nothing while "
                             "sleep is off)"]


def test_a_failing_pass_is_one_line_and_a_running_one_is_stopped_with_the_supervisor():
    record = {"db": "/x/ind.sqlite", "services": [{"name": "research"}]}
    clock, said, procs = [0.0], [], []

    def spawn(argv):
        procs.append(FakeProc(argv, code=1 if not procs else 0, done=not procs or False))
        return procs[-1]
    ticks = start_cli._Ticks(record, lambda name, text: said.append((name, text)), clock=lambda: clock[0],
                             spawn=spawn, idle_on=lambda db: False)
    clock[0] = start_cli.FIRST_TICK
    ticks.poll()
    clock[0] += 1
    ticks.poll()
    assert said == [("timer", "the research timer pass did not finish (exit 1): nsf: the instance is locked. It runs "
                              "again in 15 minutes; to see it now: nsf web tick --queue --db /x/ind.sqlite")]
    clock[0] += start_cli.WEB_TICK
    ticks.poll()
    # the sleep pass (procs[1]) still runs, so it is not started again; the research pass runs again (procs[2])
    assert [p.argv[0] for p in procs] == ["web", "sleep", "web"] and procs[2].poll() is None
    ticks.stop()
    assert procs[1].terminated and procs[2].terminated and len(said) == 1


def test_without_a_research_worker_there_is_no_research_pass():
    ticks = start_cli._Ticks({"db": "/x", "services": [{"name": "console"}]}, print, idle_on=lambda db: True)
    assert [job["argv"][0] for job in ticks.jobs] == ["resources", "sleep"]


# ---- nsf start -------------------------------------------------------------------------------------------------------
def test_dry_run_lists_the_stack_services_and_the_timer_passes(tmp_path, monkeypatch, capsys):
    write_record(tmp_path, monkeypatch, stack_names=("model", "voice"))
    assert cli.main(["start", "--dry-run"]) == 0
    out = capsys.readouterr()
    assert out.out.splitlines() == [
        f"research: nsf web work --db {tmp_path}/ind.sqlite",
        "model: the local model, started when it is not running (nsf services start model)",
        "voice: voice, started when it is not running (nsf services start voice)",
        f"research timer pass: nsf web tick --queue --db {tmp_path}/ind.sqlite, every 15 minutes",
        f"idle-unloading pass: nsf resources tick --db {tmp_path}/ind.sqlite, every minute while an idle timeout is "
        "set",
        f"sleep pass: nsf sleep tick --db {tmp_path}/ind.sqlite, every 15 minutes (it does nothing while sleep is off)"]
    assert out.err == ""


def test_a_version_1_record_is_a_core_install_for_start_and_add_phone(tmp_path, monkeypatch, capsys):
    write_record(tmp_path, monkeypatch, version=1)
    assert cli.main(["start", "--dry-run"]) == 0
    out = capsys.readouterr()
    assert out.out.splitlines()[0].startswith("research: nsf web work") and "nsf services" not in out.out
    assert out.err.strip() == f"nsf start: {start_cli.OLD_RECORD}" and "run `nsf setup` to add them" in out.err
    assert start_cli.stack_of(start_cli.load_record()) == []
    assert cli.main(["add-phone"]) == 2                              # read; the bridge is not running
    err = capsys.readouterr().err
    assert start_cli.OLD_RECORD in err and "Pocket is not running" in err


class Service:
    """A Python service as `nsf start` runs it, without a process."""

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


def test_ctrl_c_stops_the_python_services_and_leaves_the_containers(tmp_path, monkeypatch, capsys):
    """The stack services setup included are started and watched; Ctrl-C stops the three Python services as before,
    issues no stop to any container, and says how to stop them."""
    write_record(tmp_path, monkeypatch)
    running = everything_running()
    del running["neuroscifi-voice-tts"]
    fake = FakeDocker(running, all_images(tmp_path))
    host = make_host(tmp_path, fake)
    monkeypatch.setattr(setup_cli, "stack_host", lambda: host)
    started = []
    monkeypatch.setattr(start_cli.subprocess, "Popen", lambda *a, **k: started.append(Service()) or started[-1])
    monkeypatch.setattr(start_cli, "WATCH_POLL", 0.01)

    real_sleep = time.sleep

    def sleep(seconds):                    # the supervisor's loop: Ctrl-C once the watcher has said all four
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and sum(" is ready" in line for line in seen) < 4:
            seen.extend(capsys.readouterr().out.splitlines())
            real_sleep(0.01)
        raise KeyboardInterrupt
    seen = []
    monkeypatch.setattr(start_cli.time, "sleep", sleep)
    result = []
    worker = threading.Thread(target=lambda: result.append(cli.main(["start", "--no-browser"])))
    worker.start()                         # not the main thread: the test run's own signal handlers are kept
    worker.join(30)
    seen.extend(capsys.readouterr().out.splitlines())
    assert result == [0] and len(started) == 1 and started[0].signals          # the research worker was stopped
    assert [c[2:] for c in fake.commands("voice/run.sh", "start")] == [["start", "tts"]]
    assert not fake.commands("stop") and not fake.commands("restart")
    assert "[voice] voice is ready: you can talk to your Neuro agent and hear the answers" in seen
    assert seen[-1] == ("The search engine, the local model, memory by meaning and voice keep running (a cold start "
                        "of the local model takes minutes). To stop them too: nsf services stop")
    assert "Stopping NeuroSciFi…" in seen


def test_a_record_with_an_idle_timeout_gets_the_idle_pass(tmp_path):
    db = tmp_path / "ind.sqlite"
    assert start_cli._idle_on(str(db)) is False
    idle.Idle(db).configure({"vllm": 1800.0})
    assert start_cli._idle_on(str(db)) is True
