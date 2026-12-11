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

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Model.asked.append(body)
        self._send({"id": "c1", "object": "chat.completion", "model": "tiny-model",
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": "Hello, owner. I am ready."}}],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 7, "total_tokens": 27}})


@pytest.fixture
def model():
    Model.asked = []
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


def test_a_core_setup_is_ready_and_says_answers_are_extractive(capsys, home):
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
                                "first answer": "left out"}
    assert set(report) == {"ready", "status", "exit", "record", "profile", "db", "checks", "first_answer"}
    assert all(set(c) >= {"check", "status", "detail", "fix"} for c in report["checks"])
    assert "not part of the core install (nsf setup --with search adds" in \
        next(c["detail"] for c in report["checks"] if c["check"] == "search")
    assert db.read_bytes() == before                       # read only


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
    assert code == 0 and "already in use under your account" in report["checks"][2]["detail"]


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
    assert code == 3 and report["db"] == str(db)
    got = statuses(report)
    assert got["setup"] == "needs attention" and got["individual"] == "ready" and got["pocket"] == "needs attention"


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
