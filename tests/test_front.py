"""The generic front of a native Mac service (deploy/macos/front.py, package MS-34; Mac Studio design §6.3).

The front is checked the way a Mac service will be: the REAL contract probe (`nsf services probe`'s code) runs its
rows against the front, and the front relays to stand-in runtimes. The stand-ins are the contract's own stub
handlers (tests/contract_stubs.py: the replies of tests/data/contract/replies.json) served WITHOUT a key, with no
/v1/models and /metrics of their own reached, as whisper-server and llama-server would be: speech recognition on a
Unix socket, the model on a loopback port. Other stand-ins (below) answer slowly, hold a slot, or send too much.
Nothing here reaches the deployment's own ports: every server is on an ephemeral port or a socket of the test."""
import http.client
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

import contract_stubs
from neuroscifi.stack import contract

ROOT = Path(__file__).resolve().parents[1]
FRONT = ROOT / "deploy" / "macos" / "front.py"
FAST = contract.Limits(connect=1.0, read=3.0, generate=3.0, budget=60.0, x3_window=2.0, l10_window=2.0, poll=0.05)
ASR_ROWS = ("V1", "V2", "X1", "X2", "X4", "X5")


def _load():
    spec = importlib.util.spec_from_file_location("nsf_front", FRONT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module               # dataclasses look their module up by name
    spec.loader.exec_module(module)
    return module


front = _load()


# ---- the listener table: the real one of this computer ------------------------------------------------------------

def _lsof(port):
    """[(address, uid)] of the TCP sockets listening on `port`, from macOS's lsof (no /proc there)."""
    done = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-F", "un"], capture_output=True,
                          text=True, timeout=30, check=False)
    rows, uid = [], None
    for line in done.stdout.splitlines():
        if line.startswith("u"):
            uid = int(line[1:])
        elif line.startswith("n"):
            address = line[1:].rsplit(":", 1)[0].strip("[]")
            rows.append(("0.0.0.0" if address == "*" else address, uid))
    return rows


def table(port):
    """This computer's real table of listening sockets for `port`: /proc on Linux (the product's own reader,
    monitor.listeners), lsof on macOS."""
    if sys.platform == "darwin":
        return _lsof(port)
    from neuroscifi.resources import monitor
    monitor.clear_cache()
    return monitor.listeners(port)


# ---- stand-in runtimes ----------------------------------------------------------------------------------------------

class Keyless(contract_stubs.Handler):
    """A contract stub that takes no key, as whisper-server and llama-server run behind the front."""

    def keyed(self):
        return True


class _UnixHTTP(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


def short_folder():
    """A private folder with a short path: a Unix socket path is at most 103 bytes on macOS."""
    folder = tempfile.mkdtemp(prefix="nsff")
    os.chmod(folder, 0o700)
    return folder


class Running:
    """Servers started for one test, shut down, closed and joined at its end."""

    def __init__(self):
        self.servers, self.threads, self.folders, self.closers = [], [], [], []

    def start(self, server, name):
        thread = threading.Thread(target=server.serve_forever, name=f"test-front-{name}", daemon=True)
        thread.start()
        self.servers.append(server)
        self.threads.append(thread)
        return server

    def close(self):
        for close in self.closers:
            close()
        for server in self.servers:
            server.shutdown()
            server.server_close()
        for thread in self.threads:
            thread.join(10)
        for folder in self.folders:
            for name in os.listdir(folder):
                os.unlink(os.path.join(folder, name))
            os.rmdir(folder)

    def stub(self, stubs, endpoint, *, unix=False):
        """The stub of `endpoint` without a key: on a Unix socket (its upstream spec) or a loopback port."""
        if unix:
            folder = short_folder()
            self.folders.append(folder)
            path = os.path.join(folder, f"{endpoint}.sock")
            server = _UnixHTTP(path, Keyless)
            spec = f"unix:{path}"
        else:
            server = ThreadingHTTPServer(("127.0.0.1", 0), Keyless)
            server.daemon_threads = True
            spec = f"http://127.0.0.1:{server.server_port}"
        server.stubs, server.endpoint = stubs, endpoint
        self.start(server, endpoint)
        return spec

    def front(self, kind, upstream, key, **kw):
        config = front.Config(kind=kind, served_name=kw.pop("served_name", contract_stubs.ENTRIES[kind]), key=key,
                              upstream=front.parse_upstream(upstream), **kw)
        server = self.start(front.serve("127.0.0.1", 0, config), f"front-{kind}")
        return server


@pytest.fixture
def world(tmp_path, monkeypatch, request):
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    keys = contract_stubs.key_files(home / "keys", monkeypatch, "front")
    upstream = contract_stubs.Stubs(keys)        # the stand-in runtimes' state: counts, bodies, digests
    running = Running()
    request.addfinalizer(running.close)
    request.addfinalizer(upstream.close)
    return SimpleNamespace(home=home, keys=keys, up=upstream, run=running,
                           voice_key=keys["voice"].encode(), model_key=keys["model"].encode())


def by_row(report, endpoint) -> dict:
    return {r["row"]: r for s in report["services"] for r in s["results"] if r["endpoint"] == endpoint}


def request(server, method, path, *, key=None, body=None, headers=None, timeout=10):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=timeout)
    sent = dict(headers or {})
    if key is not None:
        sent["Authorization"] = f"Bearer {key}"
    if isinstance(body, (dict, list)):
        body = json.dumps(body).encode()
        sent.setdefault("Content-Type", "application/json")
    try:
        conn.request(method, path, body=body, headers=sent)
        answer = conn.getresponse()
        return answer.status, {k.lower(): v for k, v in answer.getheaders()}, answer.read()
    finally:
        conn.close()


def wait_for(condition, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.02)
    return condition()


def figures(server) -> dict:
    from neuroscifi.resources import monitor
    _, _, body = request(server, "GET", "/metrics")
    return {name: sum(v for _, v in rows) for name, rows in monitor.prometheus(body.decode()).items()}


# ---- 1. the contract's rows, through the front ----------------------------------------------------------------------

def test_every_speech_recognition_row_passes_through_the_front_to_a_keyless_runtime_on_a_unix_socket(world):
    speech = contract_stubs.Stubs(world.keys)     # speech synthesis, the voice service's other endpoint
    world.run.closers.append(speech.close)
    world.up.no_hash = True                       # the runtime reports no hash: the launcher's digest is the one
    upstream = world.run.stub(world.up, "asr", unix=True)
    server = world.run.front("asr", upstream, world.voice_key, loaded_sha256=world.up.digests["asr"])
    report = contract.probe(["voice"], endpoints={"asr": ("127.0.0.1", server.server_port),
                                                  "tts": speech.endpoints()["tts"]},
                            listeners=table, limits=FAST, only=list(ASR_ROWS),
                            expected={"asr": "whisper-large-v3-turbo"})     # the stub serves the Spark's entry; on a
    rows = by_row(report, "asr")                                            # Mac the provider's own is the default
    assert {row: rows[row]["status"] for row in ASR_ROWS} == {row: "pass" for row in ASR_ROWS}, rows
    # the runtime got the recording byte for byte, and nothing else: no key, no model list, no figures asked of it
    assert world.up.counts[("asr", "POST", "/v1/audio/transcriptions")] == 1
    assert world.up.authorized["asr"] == 0
    assert not [k for k in world.up.counts if k[0] == "asr" and k[2] in ("/v1/models", "/metrics")]
    assert len(world.up.bodies) == 1 and b'name="file"' in world.up.bodies[0]


def test_the_model_rows_through_the_front_pass_except_the_figures_a_front_cannot_make(world):
    """Behind the front the model service passes every required row (exit 0). L12 fails, and says so: the vLLM
    histograms `nsf resources` reads are not made up by the front (critique m8). X3 passes on the front's own count:
    the front closed the runtime's connection; whether a runtime then stops is measured on the runtime."""
    upstream = world.run.stub(world.up, "model")
    server = world.run.front("model", upstream, world.model_key, loaded_sha256=world.up.digests["model"])
    report = contract.probe(["model"], endpoints={"model": ("127.0.0.1", server.server_port)}, listeners=table,
                            limits=FAST, reference=world.up.reference())
    rows = by_row(report, "model")
    statuses = {row: r["status"] for row, r in rows.items()}
    assert statuses.pop("L12") == "fail" and "nsf resources reads" in rows["L12"]["detail"]
    assert set(statuses.values()) == {"pass"}, statuses
    assert report["exit"] == 0
    assert world.up.authorized["model"] == 0


def test_a_wrong_or_missing_key_is_refused_before_anything_reaches_the_runtime(world):
    upstream = world.run.stub(world.up, "asr", unix=True)
    server = world.run.front("asr", upstream, world.voice_key)
    body, boundary = b"--b\r\n\r\n--b--\r\n", "b"
    for key in (None, "another key", world.keys["voice"] + "x", ""):
        for method, path in (("GET", "/v1/models"), ("POST", "/v1/audio/transcriptions"), ("GET", "/elsewhere")):
            status, _, _ = request(server, method, path, key=key, body=body if method == "POST" else None,
                                   headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
            assert status == 401, (key, path)
    status, _, _ = request(server, "GET", "/v1/models", headers={"Authorization": f"Basic {world.keys['voice']}"})
    assert status == 401
    assert not [k for k in world.up.counts if k[0] == "asr" and k[1] == "POST"]
    source = FRONT.read_text()                    # the key is the file's, never the environment's
    assert "os.environ" not in source and "getenv" not in source


def raw(server, head: bytes) -> int:
    """The status the front answers to a request written byte for byte."""
    with socket.create_connection(("127.0.0.1", server.server_port), timeout=10) as sock:
        sock.sendall(head)
        answer = b""
        while b"\r\n" not in answer:
            piece = sock.recv(4096)
            if not piece:
                break
            answer += piece
    return int(answer.split(b" ", 2)[1])


def test_a_foreign_host_a_header_that_is_not_plain_or_a_malformed_length_is_refused(world):
    runtime, upstream = recording(world)
    runtime.state.gate.set()
    server = world.run.front("model", upstream, world.model_key)
    port, key = server.server_port, world.keys["model"].encode()
    for host in (b"127.0.0.1:%d" % port, b"[::1]:%d" % port, b"localhost:%d" % port):
        assert raw(server, b"GET /metrics HTTP/1.1\r\nHost: %s\r\n\r\n" % host) == 200
    for host in (b"evil.example:%d" % port, b"127.0.0.1", b"localhost:1", b"127.0.0.1:%d.evil" % port):
        assert raw(server, b"GET /health HTTP/1.1\r\nHost: %s\r\n\r\n" % host) == 400, host     # L3
    assert raw(server, b"GET /metrics HTTP/1.1\r\n\r\n") == 400                                    # no Host
    assert raw(server, b"GET /metrics HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nHost: 127.0.0.1:%d\r\n\r\n"
               % (port, port)) == 400
    post = b"POST /tokenize HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nAuthorization: Bearer %s\r\n" % (port, key)
    for value in (b"application/json\x01", b"application/json\tx", b"application/json\xe9", b" "):        # L1
        assert raw(server, post + b"Content-Type: %s\r\nContent-Length: 2\r\n\r\n{}" % value) == 400, value
    for length in (b"+2", b"2 2", b"0x2", b"12345678901", b"\xd9\xa2"):                                   # L2
        assert raw(server, post + b"Content-Length: %s\r\n\r\n{}" % length) == 411, length
    assert raw(server, post + b"Content-Length: 2\r\nContent-Length: 2\r\n\r\n{}") == 411
    assert raw(server, post + b"Content-Length: 2\r\nTransfer-Encoding: identity\r\n\r\n{}") == 411
    assert runtime.state.seen == []
    assert raw(server, post + b"Content-Type: application/json; charset=utf-8\r\nContent-Length: 2\r\n\r\n{}") \
        == 200


def test_only_the_contracts_routes_are_relayed(world):
    upstream = world.run.stub(world.up, "model")
    server = world.run.front("model", upstream, world.model_key)
    key = world.keys["model"]
    assert request(server, "POST", "/v1/completions", key=key, body={"prompt": "x"})[0] == 404
    assert request(server, "POST", "/v1/embeddings", key=key, body={"input": "x"})[0] == 404
    assert request(server, "GET", "/v1/chat/completions", key=key)[0] == 405
    assert request(server, "POST", "/v1/models", key=key, body={})[0] == 405
    assert request(server, "PUT", "/tokenize", key=key, body={})[0] == 405
    assert not [k for k in world.up.counts if k[0] == "model"]
    asr = world.run.front("asr", upstream, world.voice_key)
    assert request(asr, "POST", "/tokenize", key=world.keys["voice"], body={"prompt": "x"})[0] == 404
    assert not [k for k in world.up.counts if k[0] == "model"]


def test_the_figures_are_the_ones_the_idle_policy_reads_and_say_the_front_counted_them(world):
    from neuroscifi.resources import idle
    upstream = world.run.stub(world.up, "model")
    server = world.run.front("model", upstream, world.model_key)
    url = f"http://127.0.0.1:{server.server_port}/metrics"
    assert idle._metrics(url) == {"in_flight": 0.0, "served": 0.0}
    payload = {"model": contract_stubs.ENTRIES["model"], "messages": [{"role": "user", "content": "hi"}]}
    for _ in range(3):
        assert request(server, "POST", "/v1/chat/completions", key=world.keys["model"], body=payload)[0] == 200
    assert idle._metrics(url)["served"] >= 3.0 and idle._metrics(url)["in_flight"] == 0.0
    _, headers, text = request(server, "GET", "/metrics")
    samples = [line for line in text.decode().splitlines() if line and not line.startswith("#")]
    assert len(samples) == 3 and all('source="front"' in line for line in samples)
    assert all(f'model_name="{contract_stubs.ENTRIES["model"]}"' in line for line in samples)
    assert headers["content-type"].startswith("text/plain")


# ---- 2. a client that goes away -------------------------------------------------------------------------------------

class Slow(BaseHTTPRequestHandler):
    """A runtime that streams a chunk every 50 ms for up to 20 s and notes when its client (the front) went away."""
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        return

    def do_POST(self):                     # noqa: N802
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        try:
            for n in range(400):
                piece = f'data: {{"n": {n}}}\n\n'.encode()
                self.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece))
                self.wfile.flush()
                time.sleep(0.05)
        except OSError:
            self.server.cut_at = time.monotonic()
        self.close_connection = True

    def do_GET(self):                      # noqa: N802
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()


def test_a_client_that_goes_away_closes_the_runtimes_connection_and_is_not_counted_a_success(world):
    runtime = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
    runtime.daemon_threads, runtime.cut_at = True, None
    world.run.start(runtime, "slow")
    server = world.run.front("model", f"http://127.0.0.1:{runtime.server_port}", world.model_key)
    conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
    conn.request("POST", "/v1/chat/completions", body=b'{"stream": true}',
                 headers={"Authorization": f"Bearer {world.keys['model']}", "Content-Type": "application/json"})
    answer = conn.getresponse()
    assert answer.status == 200 and answer.readline().startswith(b"data:")
    assert figures(server)["vllm:num_requests_running"] == 1.0
    left = time.monotonic()
    answer.close()                                # the reply holds the socket too
    conn.close()
    assert wait_for(lambda: runtime.cut_at is not None, 5.0), "the runtime kept sending to a front whose client left"
    assert runtime.cut_at - left < 2.0
    assert wait_for(lambda: figures(server)["vllm:num_requests_running"] == 0.0)
    assert figures(server)["vllm:request_success_total"] == 0.0


# ---- 3. sizes, priority, the hash, health --------------------------------------------------------------------------

class Recording(BaseHTTPRequestHandler):
    """A runtime that records each request (path and JSON body, in arrival order), holds the first one until
    `gate` is set, and answers `reply` (bytes; `chunked` streams it)."""
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        return

    def do_POST(self):                     # noqa: N802
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        state = self.server.state
        with state.lock:
            state.seen.append((self.path, raw))
            first = len(state.seen) == 1
        if first or state.hold_all:
            state.gate.wait(20)
        data = state.reply
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        if state.chunked:
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for at in range(0, len(data), 1000):
                piece = data[at:at + 1000]
                self.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece))
            self.wfile.write(b"0\r\n\r\n")
        else:
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        self.close_connection = True

    def do_GET(self):                      # noqa: N802
        state = self.server.state
        self.send_response(state.health)
        for name, value in state.health_headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", "0")
        self.end_headers()


def recording(world, **kw):
    runtime = ThreadingHTTPServer(("127.0.0.1", 0), Recording)
    runtime.daemon_threads = True
    runtime.state = SimpleNamespace(lock=threading.Lock(), seen=[], gate=threading.Event(), reply=b'{"ok": true}',
                                    chunked=False, health=200, health_headers={}, hold_all=False)
    for name, value in kw.items():
        setattr(runtime.state, name, value)
    world.run.start(runtime, "recording")
    return runtime, f"http://127.0.0.1:{runtime.server_port}"


def test_request_and_reply_sizes_are_capped(world):
    runtime, upstream = recording(world)
    runtime.state.gate.set()
    server = world.run.front("model", upstream, world.model_key, max_request=1024, max_reply=2048)
    key = world.keys["model"]
    assert request(server, "POST", "/tokenize", key=key, body=b"x" * 1025)[0] == 413
    assert runtime.state.seen == []
    assert request(server, "POST", "/tokenize", key=key, body=b'{"a": "' + b"x" * 1015 + b'"}')[0] == 200
    assert request(server, "POST", "/tokenize", key=key, body=b"x" * 1024)[0] == 400     # not one JSON object
    runtime.state.reply = b"y" * 2049
    status, _, body = request(server, "POST", "/tokenize", key=key, body=b"{}")
    assert status == 502 and b"larger than 2048 bytes" in body
    runtime.state.chunked = True                  # a streamed reply over the cap is cut: no closing chunk
    with pytest.raises(http.client.IncompleteRead):
        request(server, "POST", "/tokenize", key=key, body=b"{}")
    runtime.state.reply = b"z" * 2048
    status, _, body = request(server, "POST", "/tokenize", key=key, body=b"{}")
    assert status == 200 and body == b"z" * 2048
    assert request(server, "POST", "/tokenize", key=key, body=iter([b"{}"]))[0] == 411     # sent chunked
    assert figures(server)["vllm:request_success_total"] == 2.0


def test_waiting_requests_get_the_runtimes_slot_by_priority_then_by_arrival(world):
    runtime, upstream = recording(world)
    server = world.run.front("model", upstream, world.model_key, slots=1)
    key = world.keys["model"]
    results = {}

    def send(name, priority):
        body = {"name": name} | ({} if priority is None else {"priority": priority})
        results[name] = request(server, "POST", "/v1/chat/completions", key=key, body=body, timeout=30)[0]

    threads = [threading.Thread(target=send, args=("holder", 0))]
    threads[0].start()
    assert wait_for(lambda: len(runtime.state.seen) == 1)          # it holds the one slot
    for n, (name, priority) in enumerate([("p5", 5), ("p1", 1), ("none", None), ("p3", 3), ("p1-later", 1),
                                          ("minus", -2)], start=1):
        thread = threading.Thread(target=send, args=(name, priority))
        thread.start()
        threads.append(thread)
        assert wait_for(lambda: figures(server)["vllm:num_requests_waiting"] == n), name
    runtime.state.gate.set()
    for thread in threads:
        thread.join(30)
    order = [json.loads(raw)["name"] for _, raw in runtime.state.seen]
    assert order == ["holder", "minus", "none", "p1", "p1-later", "p3", "p5"]
    assert set(results.values()) == {200}
    assert not [raw for _, raw in runtime.state.seen if b"priority" in raw]      # removed before the runtime


def test_a_priority_that_is_not_a_whole_number_is_refused_and_a_waiting_client_that_leaves_is_dropped(world):
    runtime, upstream = recording(world)
    server = world.run.front("model", upstream, world.model_key, slots=1)
    key = world.keys["model"]
    for wrong in ("x", 1.5, True, None, [1]):
        status, _, body = request(server, "POST", "/v1/chat/completions", key=key, body={"priority": wrong})
        assert status == 400 and b"priority" in body, wrong
    assert runtime.state.seen == []
    holder = threading.Thread(target=request, args=(server, "POST", "/v1/chat/completions"),
                              kwargs={"key": key, "body": {"n": 1}, "timeout": 30})
    holder.start()
    assert wait_for(lambda: len(runtime.state.seen) == 1)
    waiting = socket.create_connection(("127.0.0.1", server.server_port))
    payload = b'{"n": 2}'
    waiting.sendall(b"POST /v1/chat/completions HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nAuthorization: Bearer " % server.server_port + key.encode() +
                    b"\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n%s" % (len(payload), payload))
    assert wait_for(lambda: figures(server)["vllm:num_requests_waiting"] == 1.0)
    waiting.close()
    assert wait_for(lambda: figures(server)["vllm:num_requests_waiting"] == 0.0)
    runtime.state.gate.set()
    holder.join(30)
    time.sleep(0.2)
    assert len(runtime.state.seen) == 1                       # the one that left never reached the runtime


def test_health_follows_the_runtime_and_carries_the_launchers_hash_else_the_runtimes(world):
    digest, other = "a" * 64, "b" * 64
    runtime, upstream = recording(world, health_headers={"X-NSF-Loaded-Sha256": other})
    with_hash = world.run.front("asr", upstream, world.voice_key, loaded_sha256=digest)
    without = world.run.front("asr", upstream, world.voice_key)
    status, headers, _ = request(with_hash, "GET", "/health")
    assert status == 200 and headers["x-nsf-loaded-sha256"] == digest
    status, headers, _ = request(without, "GET", "/health")
    assert status == 200 and headers["x-nsf-loaded-sha256"] == other
    runtime.state.health_headers = {"X-NSF-Loaded-Sha256": "not a digest"}
    assert "x-nsf-loaded-sha256" not in request(without, "GET", "/health")[1]
    runtime.state.health = 503                    # loading: the probe reads 503 as "loading"
    assert request(with_hash, "GET", "/health")[0] == 503
    folder = short_folder()
    world.run.folders.append(folder)
    gone = world.run.front("asr", f"unix:{folder}/none.sock", world.voice_key)
    assert request(gone, "GET", "/health")[0] == 503
    status, _, body = request(gone, "POST", "/v1/audio/transcriptions", key=world.keys["voice"], body=b"x",
                              headers={"Content-Type": "multipart/form-data; boundary=b"})
    assert status == 502 and b"did not answer" in body


# ---- 4. what the front refuses to start with ------------------------------------------------------------------------

def test_it_listens_on_a_loopback_address_only(world):
    for host in ("0.0.0.0", "::", "192.168.1.20", "10.0.0.1", "localhost", "", "127.0.0.2"):
        with pytest.raises(SystemExit, match="refusing to listen"):
            front.check_host(host)
    assert front.check_host("127.0.0.1") == "127.0.0.1" and front.check_host("::1") == "::1"
    runtime, upstream = recording(world)
    server = world.run.front("asr", upstream, world.voice_key)
    found = table(server.server_port)
    assert found == [("127.0.0.1", os.getuid())]


def test_it_reaches_the_runtime_only_on_this_computer_and_only_through_a_private_folder(tmp_path):
    for spec in ("http://10.0.0.1:8080", "http://localhost:8080", "http://127.0.0.1:0", "http://0.0.0.0:80",
                 "unix:relative.sock", "tcp://127.0.0.1:80", "http://127.0.0.1:99999"):
        with pytest.raises(SystemExit):
            front.parse_upstream(spec)
    assert front.parse_upstream("http://[::1]:8080") == front.Upstream(host="::1", port=8080)
    shared = tmp_path / "shared"
    shared.mkdir(mode=0o755)
    os.chmod(shared, 0o755)
    with pytest.raises(SystemExit, match="this account's alone"):
        front.parse_upstream(f"unix:{shared}/x.sock")
    folder = short_folder()
    try:
        with pytest.raises(SystemExit, match="longer than 103 bytes"):
            front.parse_upstream(f"unix:{folder}/{'s' * 120}.sock")
        assert front.parse_upstream(f"unix:{folder}/x.sock").path == f"{os.path.realpath(folder)}/x.sock"
        link = f"{folder}-link"
        os.symlink(folder, link)
        try:                                        # a link to the folder is followed, then the real folder checked
            assert front.parse_upstream(f"unix:{link}/x.sock").path == f"{os.path.realpath(folder)}/x.sock"
        finally:
            os.unlink(link)
    finally:
        os.rmdir(folder)
    above = tmp_path / "open"                       # a folder above it that anyone can change, not sticky
    above.mkdir()
    os.chmod(above, 0o777)
    (above / "private").mkdir(mode=0o700)
    with pytest.raises(SystemExit, match="can be changed by another account"):
        front.parse_upstream(f"unix:{above}/private/x.sock")
    os.chmod(above, 0o1777)                         # sticky, as /tmp is: no one else can rename what is ours
    assert front.parse_upstream(f"unix:{above}/private/x.sock").path.endswith("/private/x.sock")


def test_the_key_file_must_be_this_accounts_alone(tmp_path):
    key = tmp_path / "api_key"
    key.write_text("the-key\n")
    os.chmod(key, 0o600)
    assert front.read_key(key) == b"the-key"
    os.chmod(key, 0o640)
    with pytest.raises(SystemExit, match="mode must be 0600"):
        front.read_key(key)
    os.chmod(key, 0o600)
    link = tmp_path / "link"
    link.symlink_to(key)
    with pytest.raises(SystemExit, match="cannot be opened"):
        front.read_key(link)
    for text in ("", "\n", "two words\n"):
        key.write_text(text)
        with pytest.raises(SystemExit, match="holds no key"):
            front.read_key(key)
    with pytest.raises(SystemExit, match="cannot be opened"):
        front.read_key(tmp_path / "missing")


def test_the_configuration_is_checked_before_it_starts():
    upstream = front.Upstream(host="127.0.0.1", port=1)
    good = {"kind": "asr", "served_name": "whisper-large-v3-turbo", "key": b"k", "upstream": upstream}
    assert front.Config(**good).max_reply == 1 << 20
    for change, message in (({"kind": "tts"}, "--kind"), ({"served_name": "a b"}, "--served-name"),
                            ({"loaded_sha256": "ABC"}, "--loaded-sha256"), ({"slots": 0}, "--slots"),
                            ({"key": b""}, "no key")):
        with pytest.raises(SystemExit, match=message):
            front.Config(**(good | change))
    assert "k'" not in repr(front.Config(**good)) and "key=" not in repr(front.Config(**good))


def closed(sock, seconds=5.0) -> bool:
    """The front closed `sock` (end of input or a reset) within `seconds`."""
    sock.settimeout(seconds)
    try:
        return sock.recv(1) == b""
    except ConnectionResetError:
        return True
    except TimeoutError:
        return False


def test_64_idle_connections_do_not_lock_the_front_out(world):
    """M1: the attack the review made. 64 connections that never send a head fill the front's room; the next
    request evicts the oldest of them and is answered, and all are closed by the head deadline."""
    runtime, upstream = recording(world)
    server = world.run.front("asr", upstream, world.voice_key)
    idle = [socket.create_connection(("127.0.0.1", server.server_port)) for _ in range(front.MAX_CONNECTIONS)]
    try:
        assert wait_for(lambda: server.active == front.MAX_CONNECTIONS)
        started = time.monotonic()
        assert request(server, "GET", "/metrics")[0] == 200
        assert time.monotonic() - started < 2
        assert closed(idle[0])                           # the oldest made room
        assert all(closed(sock, front.HEAD_SECONDS + 2) for sock in idle[1:])
    finally:
        for sock in idle:
            sock.close()
    assert wait_for(lambda: server.active == 0, 10)


def test_a_head_or_a_body_that_arrives_too_slowly_is_cut(world, monkeypatch):
    monkeypatch.setattr(front, "HEAD_SECONDS", 0.6)
    monkeypatch.setattr(front, "BODY_SECONDS", 0.6)
    runtime, upstream = recording(world)
    server = world.run.front("asr", upstream, world.voice_key)
    port, key = server.server_port, world.keys["voice"]
    drip = socket.create_connection(("127.0.0.1", port))      # a head a byte at a time, never finished
    started, cut = time.monotonic(), False
    for byte in b"GET /metrics HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nX-Slow: " % port + b"a" * 40:
        try:
            drip.sendall(bytes([byte]))
        except OSError:
            cut = True
            break
        time.sleep(0.05)
        if time.monotonic() - started > 3:
            break
    assert cut or closed(drip, 1)
    assert time.monotonic() - started < 3
    drip.close()
    slow = socket.create_connection(("127.0.0.1", port))      # a whole head, then a body that never comes
    slow.sendall(b"POST /v1/audio/transcriptions HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nAuthorization: Bearer %s\r\n"
                 b"Content-Type: multipart/form-data; boundary=b\r\nContent-Length: 100\r\n\r\nabc"
                 % (port, key.encode()))
    started = time.monotonic()
    assert closed(slow, 3) and time.monotonic() - started < 3
    slow.close()
    assert runtime.state.seen == []


def test_more_connections_than_it_holds_are_closed_when_none_can_make_room(world, monkeypatch):
    monkeypatch.setattr(front, "MAX_CONNECTIONS", 2)
    runtime, upstream = recording(world, hold_all=True)
    server = world.run.front("asr", upstream, world.voice_key, slots=2)
    key = world.keys["voice"]
    holders = [threading.Thread(target=request, args=(server, "POST", "/v1/audio/transcriptions"),
                                kwargs={"key": key, "body": b"x", "timeout": 30,
                                        "headers": {"Content-Type": "multipart/form-data; boundary=b"}})
               for _ in range(2)]
    for holder in holders:                              # two requests at the runtime: their heads are in
        holder.start()
    assert wait_for(lambda: len(runtime.state.seen) == 2)
    third = socket.create_connection(("127.0.0.1", server.server_port))
    assert closed(third)                                # nothing to evict: closed without an answer
    third.close()
    runtime.state.gate.set()
    for holder in holders:
        holder.join(30)
    assert wait_for(lambda: server.active == 0, 10)
    assert request(server, "GET", "/metrics")[0] == 200


# ---- 5. as a program: the standard library only ---------------------------------------------------------------------

def test_it_runs_as_a_program_on_the_standard_library_alone_and_stops_on_sigterm(world):
    upstream = world.run.stub(world.up, "asr", unix=True)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    key_file = Path(os.environ["NSF_VOICE_KEY_FILE"])
    argv = [sys.executable, "-I", "-S", str(FRONT), "--kind", "asr", "--port", str(port), "--served-name",
            "whisper-large-v3-turbo", "--key-file", str(key_file), "--upstream", upstream]
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            env={"PATH": "/usr/bin:/bin"})
    try:
        line = proc.stdout.readline()
        assert re.search(rf"front for asr \(whisper-large-v3-turbo\) on 127\.0\.0\.1:{port}$", line.strip()), line
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", "/v1/models", headers={"Authorization": f"Bearer {world.keys['voice']}"})
        listed = json.loads(conn.getresponse().read())
        conn.close()
        assert [m["id"] for m in listed["data"]] == ["whisper-large-v3-turbo"]
        proc.send_signal(signal.SIGTERM)
        out, err = proc.communicate(timeout=20)
        assert proc.returncode == 0 and out.strip().endswith("stopped") and err == ""
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate()
    for bad, message in ((["--host", "0.0.0.0"], "refusing to listen"), (["--port", "0"], "--port")):
        done = subprocess.run(argv[:3] + argv[3:] + bad, capture_output=True, text=True, timeout=30,
                              env={"PATH": "/usr/bin:/bin"})
        assert done.returncode != 0 and message in done.stderr


def test_it_imports_nothing_outside_the_standard_library():
    import ast
    tree = ast.parse(FRONT.read_text())
    names = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import)
             for alias in node.names}
    names |= {node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}
    assert names <= set(sys.stdlib_module_names) | {"__future__"}, names - set(sys.stdlib_module_names)
