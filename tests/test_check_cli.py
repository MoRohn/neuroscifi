"""`nsf check`: is NeuroSciFi ready for its first question? With no setup, a core setup made by the real `nsf setup`,
a model endpoint of the test's own (a tiny OpenAI-style server on 127.0.0.1) that answers, one that does not, a port
another account holds, a missing individual, and a standard install whose services cannot run. The ports' owners
come from check_cli.port_users, which each test replaces, so the host's own services never decide an outcome."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import socket
import threading

import pytest

pytest.importorskip("cryptography")

from neuroscifi import check_cli, cli, setup_cli  # noqa: E402
from neuroscifi.pocket import tls  # noqa: E402

LAN = "192.0.2.10"          # TEST-NET-1: never this machine's address


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("NSF_INFERENCE_KEY_FILE", str(tmp_path / "no-inference-key"))
    monkeypatch.delenv("NSF_DB", raising=False)
    monkeypatch.setattr(tls, "DEFAULT_CA_DIR", tmp_path / "ca")
    monkeypatch.setattr(tls, "lan_addresses", lambda: [LAN])
    monkeypatch.setattr(socket, "gethostname", lambda: "spark")
    monkeypatch.setattr(check_cli, "port_users", lambda port: set())
    monkeypatch.setattr(check_cli, "answers_as_neuroscifi", lambda host, port, tls=False: False)
    return tmp_path


def closed_url():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{s.getsockname()[1]}/v1"


class Model(BaseHTTPRequestHandler):
    """An OpenAI-style endpoint: /v1/models lists one model, /v1/chat/completions answers one sentence."""
    asked = []

    def log_message(self, *args):
        pass

    def _send(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send({"object": "list", "data": [{"id": "tiny-model", "object": "model", "owned_by": "test"}]})

    answer = "Hello, owner. I am ready."

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Model.asked.append(body)
        self._send({"id": "c1", "object": "chat.completion", "model": "tiny-model",
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": Model.answer}}],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 7, "total_tokens": 27}})


@pytest.fixture
def model():
    Model.asked, Model.answer = [], "Hello, owner. I am ready."
    server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server, f"http://127.0.0.1:{server.server_address[1]}/v1"
    server.shutdown()
    server.server_close()


def setup(capsys, home, *extra, model_url=None):
    argv = ["setup", "--core", "--db", str(home / "ind.sqlite"), "--model-url", model_url or closed_url(),
            "--bind", "127.0.0.1", "--json", *extra]
    code = cli.main(argv)
    capsys.readouterr()
    assert code == 0
    return home / "ind.sqlite"


def check(capsys, *extra, json_out=False):
    code = cli.main(["check", *extra] + (["--json"] if json_out else []))
    out = capsys.readouterr().out
    return code, (json.loads(out) if json_out else out)


def statuses(report):
    return {c["check"]: c["status"] for c in report["checks"]}


def test_without_a_setup_it_says_so_and_exits_2(capsys, home):
    code, text = check(capsys)
    assert code == 2
    assert "NeuroSciFi is not ready: NeuroSciFi is not set up yet" in text and "Run: nsf setup" in text
    code, report = check(capsys, json_out=True)
    assert code == 2 and report["status"] == "not ready" and report["ready"] is False and report["exit"] == 2
    assert statuses(report) == {"setup": "needs attention"} and report["first_answer"] is None


def test_a_core_setup_is_ready_and_says_answers_are_extractive(capsys, home, monkeypatch):
    db = setup(capsys, home)
    before = db.read_bytes()
    code, text = check(capsys)
    assert code == 0, text
    assert "NeuroSciFi is ready for its first question." in text
    assert "core install, set up by nsf setup" in text
    assert "no model is configured, so your Neuro agent answers extractively" in text
    code, report = check(capsys, json_out=True)
    assert code == 0 and report["status"] == "ready" and report["profile"] == "core" and report["db"] == str(db)
    assert statuses(report) == {"setup": "ready", "individual": "ready", "console": "ready", "pocket": "ready",
                                "search": "left out", "model": "left out", "memory": "left out", "voice": "left out", "vision": "left out",
                                "first answer": "left out", "example": "ready"}
    assert set(report) == {"ready", "status", "exit", "record", "profile", "db", "checks", "first_answer", "example"}
    assert all(set(c) >= {"check", "status", "detail", "fix"} for c in report["checks"])
    assert "not part of the core install (nsf setup --with search adds" in \
        next(c["detail"] for c in report["checks"] if c["check"] == "search")
    assert db.read_bytes() == before                       # read only
    # on a Mac (the beta) no service is offered back: none of them runs there
    from neuroscifi import check_cli
    monkeypatch.setattr(check_cli.sys, "platform", "darwin")
    code, report = check(capsys, json_out=True)
    details = {c["check"]: c["detail"] for c in report["checks"]}
    assert code == 0 and statuses(report)["model"] == "left out"
    assert details["search"] == "not on a Mac: the search engine needs Docker with an NVIDIA GPU"
    assert details["model"].startswith("not on a Mac: ") and "first answer" in details["model"]
    assert not any("--with" in d for d in details.values())


def test_a_configured_model_gives_the_first_answer(capsys, home, model):
    server, url = model
    setup(capsys, home, model_url=url)
    code, text = check(capsys)
    assert code == 0, text
    assert "Your Neuro agent: Hello, owner. I am ready." in text
    assert "tiny-model answered in" in text
    asked = Model.asked[-1]
    assert asked["messages"][-1]["content"] == check_cli.FIRST_QUESTION and asked["max_tokens"] <= 80
    code, report = check(capsys, json_out=True)
    assert code == 0 and report["first_answer"] == "Hello, owner. I am ready."
    assert report["example"] is None and "example" not in statuses(report)     # with a model: the first answer
    first = next(c for c in report["checks"] if c["check"] == "first answer")
    assert first["status"] == "ready" and first["model"] == "tiny-model"
    n = len(Model.asked)
    code, text = check(capsys, "--no-ask")
    assert code == 0 and len(Model.asked) == n and "not asked: --no-ask" in text


def test_a_model_that_does_not_answer_needs_attention_with_the_fix(capsys, home, model):
    server, url = model
    setup(capsys, home, model_url=url)
    server.shutdown()
    server.server_close()
    code, text = check(capsys)
    assert code == 3, text
    assert "NeuroSciFi can start, but a part needs attention:" in text
    assert f"the model at {url} does not answer (unavailable" in text and "Run: nsf llm status" in text
    code, report = check(capsys, json_out=True)
    assert code == 3 and report["status"] == "needs attention" and report["ready"] is True


def test_a_port_held_by_another_account_needs_attention(capsys, home, monkeypatch):
    setup(capsys, home)
    monkeypatch.setattr(check_cli, "port_users", lambda port: {0} if port == 8766 else set())
    code, report = check(capsys, json_out=True)
    console = next(c for c in report["checks"] if c["check"] == "console")
    assert code == 3 and console["status"] == "needs attention" and "port 8766" in console["detail"]
    import os
    monkeypatch.setattr(check_cli, "port_users", lambda port: {os.getuid()})
    code, report = check(capsys, json_out=True)
    console = next(c for c in report["checks"] if c["check"] == "console")
    assert code == 3 and console["status"] == "needs attention"
    assert console["detail"] == "port 8766, which the owner console listens on, is in use by a program of yours " \
                                "(NeuroSciFi?)"
    monkeypatch.setattr(check_cli, "answers_as_neuroscifi", lambda host, port, tls=False: True)
    code, report = check(capsys, json_out=True)
    console = next(c for c in report["checks"] if c["check"] == "console")
    assert code == 0 and "NeuroSciFi already answers on port 8766" in console["detail"]


def test_pocket_set_up_for_an_address_this_machine_no_longer_has(capsys, home):
    setup(capsys, home, "--bind", LAN)
    code, report = check(capsys, json_out=True)
    pocket = next(c for c in report["checks"] if c["check"] == "pocket")
    assert code == 3 and pocket["status"] == "needs attention" and pocket["fix"] == "nsf setup"
    assert f"no longer has the address {LAN}" in pocket["detail"]


def test_a_missing_individual_is_not_ready(capsys, home):
    db = setup(capsys, home)
    for path in db.parent.glob(db.name + "*"):
        path.unlink()
    code, text = check(capsys)
    assert code == 2 and "there is no individual at" in text


def test_db_without_a_setup_record_checks_that_individual(capsys, home):
    db = home / "own.sqlite"
    assert cli.main(["init", "--db", str(db)]) == 0
    capsys.readouterr()
    code, report = check(capsys, "--db", str(db), json_out=True)
    assert code == 2 and report["db"] == str(db) and report["status"] == "not ready"
    assert statuses(report) == {"setup": "needs attention", "individual": "ready"}
    code, text = check(capsys, "--db", str(db))
    assert code == 2 and "left out as you chose" not in text and "Run: nsf setup" in text


def test_a_setup_record_others_may_write_is_refused_with_the_chmod_fix(capsys, home):
    setup(capsys, home)
    path = setup_cli.setup_record_path()
    path.chmod(0o666)
    code, report = check(capsys, json_out=True)
    line = report["checks"][0]
    assert code == 2 and line["status"] == "needs attention" and line["fix"] == "chmod 600 ~/config/neuroscifi/setup.json"


def test_control_characters_from_the_model_are_not_printed(capsys, home, model):
    server, url = model
    setup(capsys, home, model_url=url)
    Model.answer = "\x1b[31mHi\u202e there\x07, owner \U0001f31f"
    code, text = check(capsys)
    assert code == 0, text
    assert "Your Neuro agent: [31mHi there, owner \U0001f31f" in text
    assert not any(ch in text for ch in "\x1b\u202e\x07")


def test_looking_at_the_model_leaves_no_wake_request(capsys, home, model, monkeypatch):
    server, url = model
    setup(capsys, home, model_url=url)
    from neuroscifi.inference.gateway import Gateway
    seen, health = [], Gateway.health
    monkeypatch.setattr(Gateway, "health", lambda self, **kw: seen.append(self.wake) or health(self, **kw))
    assert check(capsys)[0] == 0 and seen == [False]


def test_only_a_program_that_answers_as_neuroscifi_counts_as_neuroscifi(model):
    from http.server import BaseHTTPRequestHandler as Base

    class Console(Base):
        def version_string(self):
            return "nsf-console"

        def log_message(self, *args):
            pass

        def do_HEAD(self):
            self.send_response(403)
            self.end_headers()

    console = ThreadingHTTPServer(("127.0.0.1", 0), Console)
    threading.Thread(target=console.serve_forever, daemon=True).start()
    try:
        assert check_cli.answers_as_neuroscifi("127.0.0.1", console.server_address[1]) is True
    finally:
        console.shutdown()
        console.server_close()
    server, url = model
    assert check_cli.answers_as_neuroscifi("127.0.0.1", server.server_address[1]) is False
    assert check_cli.answers_as_neuroscifi("127.0.0.1", int(closed_url().split(":")[2].split("/")[0])) is False


def test_a_standard_install_whose_services_cannot_run_says_why(capsys, home, monkeypatch):
    setup(capsys, home)
    path = setup_cli.setup_record_path()
    record = json.loads(path.read_text())
    record.update(profile="full", stack=["search", "model", "memory", "voice"], without=[])
    path.write_text(json.dumps(record))
    from neuroscifi import stack
    monkeypatch.setattr(setup_cli, "stack_host", lambda: stack.Host(which=lambda name: None))   # no docker here
    code, report = check(capsys, json_out=True)
    assert code == 3 and report["profile"] == "full"
    got = statuses(report)
    assert [got[n] for n in ("search", "model", "memory", "voice")] == ["needs attention"] * 4
    assert got["first answer"] == "needs attention"           # a standard install wants a model
    model = next(c for c in report["checks"] if c["check"] == "model")
    assert "Docker is not installed" in model["detail"]


# ---- v1 R-d: a first success without a model, key, phone or background service -----------------------------------
# Expected behaviour (v1 spec R-d): with no model, `nsf check` runs one small sample task entirely offline on a separate
# example individual in a temporary folder, shows the result with its evidence in plain words, labels it as an example
# and removes the example individual; the owner's individual is not touched and nothing goes over the network.

def _tree(folder):
    """{relative path: bytes} of every file under `folder`."""
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def offline(monkeypatch):
    """From here on every outgoing connection and name lookup fails and is recorded (after setup, which asks the
    model URL it is given)."""
    tried = []

    def refuse(*args, **kwargs):
        tried.append(args)
        raise OSError("the network is blocked in this test")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket.socket, "sendto", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    return tried


def test_the_example_runs_offline_and_writes_nothing_of_the_owners(capsys, home, monkeypatch, tmp_path):
    db = setup(capsys, home)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    import tempfile
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    before = _tree(home)
    tried = offline(monkeypatch)
    line, example = check_cli._example()
    assert line["status"] == "ready" and example["removed"] is True
    assert tried == []                               # nothing tried the network
    assert _tree(home) == before                     # the owner's individual and every other file: byte-identical
    assert not (home / "ind.sqlite-wal").exists()    # the owner's individual was not even opened
    assert list(scratch.iterdir()) == []             # the example individual was removed
    assert db.is_file()


def test_without_a_model_check_shows_one_example_with_its_evidence(capsys, home, monkeypatch, tmp_path):
    db = setup(capsys, home)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    import tempfile
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    before = _tree(home)
    tried = offline(monkeypatch)
    code, text = check(capsys)
    assert code == 0, text
    assert "Example" in text and "separate example individual" in text and "nothing entered your memory" in text
    # the bundled week: 2.5, 0, 12, 4.5, 0, 1, 3 mm (7 days): mean 23/7 = 3.29, most 12
    assert "3.3 mm on an average day over 7 days" in text and "the most in one day was 12 mm" in text
    assert check_cli.EXAMPLE["name"] in text and "sha256" in text
    code, report = check(capsys, json_out=True)
    example = report["example"]
    assert code == 0 and statuses(report)["example"] == "ready" and example["removed"] is True
    assert example["question"] == check_cli.EXAMPLE["question"] and example["label"] == "example"
    assert len(example["evidence"]) >= 3 and any("comma-separated" in e for e in example["evidence"])
    assert tried == [] and list(scratch.iterdir()) == []
    after = _tree(home)
    assert db.read_bytes() == before[db.name] and {k: v for k, v in after.items() if k in before} == before
    # new beside it: only SQLite's lock files of the read-only checks (an empty journal), no row written
    assert set(after) - set(before) <= {db.name + "-shm", db.name + "-wal"} and not after.get(db.name + "-wal")


def test_the_example_answer_is_measured_not_written_in(capsys, home, monkeypatch):
    """Control: another file gives another answer, computed here independently: (10 + 20 + 60) / 3 = 30, most 60."""
    setup(capsys, home)
    monkeypatch.setitem(check_cli.EXAMPLE, "data", b"day,rain_mm\nMon,10\nTue,20\nWed,60\n")
    code, report = check(capsys, json_out=True)
    assert code == 0
    assert report["example"]["answer"] == "30 mm on an average day over 3 days; the most in one day was 60 mm."


def test_an_example_that_fails_needs_attention_and_still_leaves_nothing_behind(capsys, home, monkeypatch, tmp_path):
    setup(capsys, home)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    import tempfile
    from neuroscifi.artifacts import store as artifacts
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))

    def broken(*args, **kwargs):
        raise RuntimeError("the store broke")
    monkeypatch.setattr(artifacts, "add", broken)
    code, report = check(capsys, json_out=True)
    assert code == 3 and statuses(report)["example"] == "needs attention" and report["example"] is None
    assert "the store broke" in next(c["detail"] for c in report["checks"] if c["check"] == "example")
    assert list(scratch.iterdir()) == []
