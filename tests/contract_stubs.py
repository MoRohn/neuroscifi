"""Stub servers for the service contract tests (tests/test_service_contract*.py): one ThreadingHTTPServer per
endpoint of the four services (model, embed, rerank, asr, tts, search), on 127.0.0.1 and an ephemeral port, serving
the replies of tests/data/contract/replies.json. `breaks` holds break names: a row id turns on the one change that
must make exactly that row fail (BREAKS names the endpoint it is made on); a name of EXTRA ("row.what") breaks the
other half of a row's check the same way. The stubs also serve a deterministic /tokenize (the ids are the bytes of
the request) and X-NSF-Loaded-Sha256 on /health, computed from the catalog, so a run with no break passes every row.
`stall` holds (endpoint, path) pairs that are never answered; `drip` maps (endpoint, path) to "headers" or "chunk":
the reply then trickles one byte every 0.2 s, in its headers or in a chunk-size line, and never ends; `health`
replaces an endpoint's health status (503: loading); `uncounted` keeps streams out of the running count.
`counts` counts the requests per (endpoint, method, path) and `authorized` those that carried an Authorization
header, per endpoint. Stubs.close shuts every server down, closes it and joins its thread.

The read-only proof (audited) is here too: see its own section at the end."""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import socket
import struct
import sys
import threading
import time

DATA = Path(__file__).resolve().parent / "data"
REPLIES = json.loads((DATA / "contract" / "replies.json").read_text(encoding="utf-8"))
ENDPOINTS = ("model", "embed", "rerank", "asr", "tts", "search")
SERVICE = {"model": "model", "embed": "memory", "rerank": "memory", "asr": "voice", "tts": "voice", "search": None}
# row -> the endpoint its break is made on (X1's is the listener table, not a server)
BREAKS = {"L1": "model", "L2": "model", "L3": "model", "L4": "model", "L5": "model", "L6": "model", "L7": "model",
          "L8": "model", "L9": "model", "L10": "model", "L11": "model", "L12": "model", "M1": "embed", "M2": "rerank",
          "M3": "rerank", "M4": "rerank", "M5": "rerank", "V1": "asr", "V2": "asr", "V3": "tts", "V4": "tts",
          "V5": "tts", "Q1": "search", "Q2": "search", "Q3": "search", "Q4": "search", "X1": "rerank", "X2": "model",
          "X3": "model", "X4": "embed", "X5": "asr", "X6": "model"}
# the second half of a check -> (its row, the endpoint the break is made on)
EXTRA = {"L4.schema": ("L4", "model"), "L5.stream": ("L5", "model"), "L7.priority": ("L7", "model"),
         "M1.index": ("M1", "embed"), "M2.order": ("M2", "rerank"), "M2.extra": ("M2", "rerank"),
         "V3.seconds": ("V3", "tts"), "V4.status": ("V4", "tts"), "V4.ready": ("V4", "tts"),
         "X5.name": ("X5", "embed"), "Q1.unresponsive": ("Q1", "search")}
ENTRIES = {"model": "qwen3-30b-a3b-instruct-2507-fp8", "embed": "qwen3-embedding-0.6b",
           "rerank": "qwen3-reranker-0.6b", "asr": "whisper-large-v3-turbo", "tts": "kokoro-82m"}
_MARKUP = re.compile(r"\[([^\]]*)\]\(/[^)]*/\)")


def reply(name):
    return REPLIES["replies"][name]


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def token_ids(request: dict) -> list[int]:
    """The stub's tokenizer: the bytes of the canonical request without its model."""
    return list(canonical({k: v for k, v in request.items() if k != "model"}))


def digest(entry) -> str:
    lines = "".join(f"{f['path']} {f['size']} {f['sha256']}\n" for f in sorted(entry["files"], key=lambda f: f["path"]))
    return hashlib.sha256(lines.encode()).hexdigest()


def wav(seconds: float, rate: int) -> bytes:
    pcm = b"\x00\x00" * int(seconds * rate)
    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + b"data" + struct.pack("<I", len(pcm)) + pcm)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        return

    @property
    def stubs(self):
        return self.server.stubs

    @property
    def endpoint(self):
        return self.server.endpoint

    def broken(self, name) -> bool:
        where = BREAKS[name] if name in BREAKS else EXTRA[name][1]
        return name in self.stubs.breaks and where == self.endpoint

    def send(self, status, body=b"", headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        for name, value in ({"Content-Length": str(len(body))} | dict(headers or {})).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def named(self, name, *, body=None, status=None, headers=None):
        found = reply(name)
        content = body if body is not None else (
            (DATA / found["body_file"]).read_text(encoding="utf-8") if "body_file" in found else found["body"])
        if isinstance(content, dict) and status is None and found["status"] >= 400 and self.stubs.marker:
            content = content | {"detail": self.stubs.marker}
        self.send(status or found["status"], content, {**found["headers"], **(headers or {})})

    def refuse(self):
        name = {"model": "model.unauthorised", "embed": "memory.unauthorised", "rerank": "memory.unauthorised",
                "asr": "asr.unauthorised", "tts": "tts.unauthorised"}[self.endpoint]
        self.named(name)

    def keyed(self) -> bool:
        key = self.stubs.keys[SERVICE[self.endpoint]]
        if self.broken("L9"):
            key = "another key"
        return self.headers.get("Authorization") == f"Bearer {key}"

    def stall(self) -> bool:
        if (self.endpoint, self.path.split("?", 1)[0]) in self.stubs.stall:
            self.stubs.stop.wait(30)
            self.close_connection = True
            return True
        return False

    def drip(self, path) -> bool:
        """A reply that trickles one byte every 0.2 s and never ends: in its headers, or in a chunk-size line."""
        kind = self.stubs.drip.get((self.endpoint, path))
        if not kind:
            return False
        self.close_connection = True
        try:
            self.wfile.write(b"HTTP/1.1 200 OK\r\n" + (b"Content-Type: application/json\r\n"
                                                        b"Transfer-Encoding: chunked\r\n\r\n" if kind == "chunk"
                                                        else b""))
            for _ in range(600):
                if self.stubs.stop.wait(0.2):
                    break
                self.wfile.write(b"0" if kind == "chunk" else b"X")
        except OSError:
            pass
        return True

    def body(self):
        size = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(size)

    def seen(self, method, path):
        self.stubs.counts[(self.endpoint, method, path)] += 1
        if "Authorization" in self.headers:
            self.stubs.authorized[self.endpoint] += 1

    # ---- routes ----
    def do_GET(self):                      # noqa: N802 - the base class's naming
        path = self.path.split("?", 1)[0]
        self.seen("GET", path)
        if self.stall() or self.drip(path):
            return
        getattr(self, f"get_{self.endpoint}")(path)

    def do_POST(self):                     # noqa: N802
        path = self.path.split("?", 1)[0]
        self.seen("POST", path)
        raw = self.body()
        if self.stall() or self.drip(path):
            return
        getattr(self, f"post_{self.endpoint}")(path, raw)

    def health(self, name, *, status=None, body=None):
        hashed = {} if self.endpoint == "search" else {
            "X-NSF-Loaded-Sha256": "0" * 64 if self.broken("X5") else self.stubs.digests[self.endpoint]}
        status = self.stubs.health.get(self.endpoint, status)
        self.named(name, status=status, body=body, headers=hashed if not self.stubs.no_hash else {})

    def models(self, name):
        if not self.keyed():
            if self.broken("X2"):
                return self.named(name)
            return self.refuse()
        found = json.loads(json.dumps(reply(name)["body"]))
        found["data"][0]["id"] = "another-model" if self.broken("X5.name") else ENTRIES[self.endpoint]
        if self.broken("L1"):
            found["data"] = []
        if self.broken("M3"):
            return self.send(404, {"error": {"message": f"not found {self.stubs.marker}"}})
        self.named(name, body=found)

    # model
    def get_model(self, path):
        if path == "/health":
            return self.health("model.health", status=404 if self.broken("L11") else None)
        if path == "/metrics":
            text = (DATA / reply("model.metrics")["body_file"]).read_text(encoding="utf-8")
            running = f'vllm:num_requests_running{{engine="0",model_name="{ENTRIES["model"]}"}} ' \
                      f"{float(self.stubs.running)}"
            text = "\n".join(running if line.startswith("vllm:num_requests_running{") else line
                             for line in text.splitlines()) + "\n"
            if self.broken("L12"):
                text = "\n".join(line for line in text.splitlines() if line.startswith(
                    ("vllm:num_requests_running{", "vllm:num_requests_waiting{", "vllm:request_success_total{"))) + "\n"
            return self.named("model.metrics", body=text)
        if path == "/v1/models":
            return self.models("model.models")
        self.send(404, {"error": "not found"})

    def post_model(self, path, raw):
        if not self.keyed() and path != "/tokenize":
            return self.refuse()
        payload = json.loads(raw)
        if path == "/tokenize":
            tokens = token_ids(payload)
            if self.broken("X6") and "Reply with the single word: ready" in json.dumps(payload):
                tokens[0] += 1
            body = json.loads(json.dumps(reply("model.tokenize")["body"])) | {"count": len(tokens), "tokens": tokens}
            return self.named("model.tokenize", body=body)
        if path != "/v1/chat/completions":
            return self.send(404, {"error": "not found"})
        if "L10" in self.stubs.breaks and not payload.get("stream"):
            for _ in range(100):                   # a stream cut just now: wait until its handler has seen the cut
                if not self.stubs.streams:
                    break
                time.sleep(0.02)
            if self.stubs.hang:                    # L10's break: after a cut stream, no plain answer comes back
                self.stubs.stop.wait(30)
                self.close_connection = True
                return
        if "priority" in payload and (not isinstance(payload["priority"], int) or isinstance(payload["priority"], bool)) \
                and not self.broken("L7"):
            return self.named("model.bad_request")
        if payload.get("priority") == 10 and self.broken("L7.priority"):
            return self.named("model.bad_request")
        if "chat_template_kwargs" in payload and self.broken("L6"):
            return self.named("model.bad_request")
        if payload.get("stream"):
            return self.stream(payload)
        if payload.get("tools"):
            body = json.loads(json.dumps(reply("model.tools")["body"]))
            if self.broken("L5"):
                body["choices"][0]["message"] = {"role": "assistant", "tool_calls": [], "content":
                                                 '<tool_call>{"name": "knowledge_query"}</tool_call>'}
            return self.named("model.tools", body=body)
        if payload.get("response_format"):
            body = json.loads(json.dumps(reply("model.chat.json")["body"]))
            if self.broken("L4"):
                body["choices"][0]["message"]["content"] = "The sky is blue on a clear day."
            if self.broken("L4.schema"):
                body["choices"][0]["message"]["content"] = '{"colour": "red"}'
            return self.named("model.chat.json", body=body)
        body = json.loads(json.dumps(reply("model.chat")["body"]))
        if self.broken("L2"):
            body["choices"][0]["message"]["content"] = 7
        if self.broken("L8"):
            del body["usage"]
        self.named("model.chat", body=body)

    def stream(self, payload):
        name = "model.tools.stream" if payload.get("tools") else "model.chat.stream"
        chunks = json.loads(json.dumps(reply(name)["body"]))
        if self.broken("L5") or (self.broken("L5.stream") and payload.get("tools")):
            chunks[1]["choices"][0]["delta"] = {"content": '<tool_call>{"name": "knowledge_query"}</tool_call>'}
            chunks[2]["choices"][0]["delta"] = {}
        if payload.get("max_tokens", 0) > 8 and not payload.get("tools"):      # a longer answer: X3, L10
            chunks[2:2] = [{"choices": [{"index": 0, "delta": {"content": " ."}, "finish_reason": None}]}] * 50
        lines = [f"data: {json.dumps(c)}\n\n".encode() for c in chunks]
        if not self.broken("L3"):
            lines.append(b"data: [DONE]\n\n")
        counted = not self.stubs.uncounted
        stays, hangs = self.broken("X3"), "L10" in self.stubs.breaks    # as they were when this stream began
        with self.stubs.lock:
            self.stubs.running += counted
            self.stubs.streams += 1
        gone = False
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for n, line in enumerate(lines):
                if n:
                    time.sleep(0.02)
                self.wfile.write(line)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            gone = True
        finally:
            self.close_connection = True
            with self.stubs.lock:
                if not (gone and stays):
                    self.stubs.running -= counted
                if gone and hangs:
                    self.stubs.hang = True
                self.stubs.streams -= 1

    # memory
    def get_embed(self, path):
        return self.get_memory(path)

    def get_rerank(self, path):
        return self.get_memory(path)

    def get_memory(self, path):
        if path == "/health":
            return self.health("memory.health", status=500 if self.broken("M4") else None)
        if path == "/metrics":
            text = reply("memory.metrics")["body"]
            if self.broken("X4"):
                text = "\n".join(line for line in text.splitlines() if "waiting" not in line) + "\n"
            return self.named("memory.metrics", body=text)
        if path == "/v1/models":
            return self.models("memory.models")
        self.send(404, {"error": "not found"})

    def post_embed(self, path, raw):
        if not self.keyed():
            return self.refuse()
        body = json.loads(json.dumps(reply("memory.embeddings")["body"]))
        if self.broken("M1"):
            body["data"][1]["embedding"] = [0.6, 0.8]
        if self.broken("M1.index"):
            body["data"][1]["index"] = 0
        self.named("memory.embeddings", body=body)

    def post_rerank(self, path, raw):
        if not self.keyed():
            return self.refuse()
        body = json.loads(json.dumps(reply("memory.rerank")["body"]))
        if self.broken("M2"):
            body["results"] = [{"index": 0, "relevance_score": 7.2}, {"index": 1, "relevance_score": -5.1}]
        if self.broken("M5"):
            body["results"][0]["relevance_score"] = 0.6
        if self.broken("M2.order"):
            body["results"] = [{"index": 0, "relevance_score": 0.1}, {"index": 1, "relevance_score": 0.9}]
        if self.broken("M2.extra"):
            body["results"].append({"index": 1, "relevance_score": 0.0004})
        self.named("memory.rerank", body=body)

    # voice
    def get_asr(self, path):
        if path == "/health":
            return self.health("asr.health", status=500 if self.broken("V2") else None)
        if path == "/metrics":
            return self.named("asr.metrics")
        if path == "/v1/models":
            return self.models("asr.models")
        self.send(404, {"error": "not found"})

    def post_asr(self, path, raw):
        if not self.keyed():
            return self.refuse()
        self.stubs.bodies.append(raw)
        self.named("asr.transcriptions", body={"result": ""} if self.broken("V1") else None)

    def get_tts(self, path):
        if path == "/health":
            body = json.loads(json.dumps(reply("tts.health")["body"]))
            if self.broken("V4.ready"):
                body["status"] = "loading"
            return self.health("tts.health", status=500 if self.broken("V4.status") else None, body=body)
        if not self.keyed():
            return self.refuse()
        if path == "/v1/voices":
            body = json.loads(json.dumps(reply("tts.voices")["body"]))
            if self.broken("V4"):
                body["voices"] = body["voices"][:-1]
            return self.named("tts.voices", body=body)
        self.send(404, {"error": "not found"})

    def post_tts(self, path, raw):
        if not self.keyed():
            return self.refuse()
        text = json.loads(raw)["input"]
        spoken = text if self.broken("V5") else _MARKUP.sub(lambda m: m.group(1), text)
        seconds = 0.08 * len(spoken if self.broken("V5") else re.sub(r"[^A-Za-z]", "", spoken))
        rate = 22050 if self.broken("V3") else 24000
        told = {} if self.broken("V3.seconds") else {"X-Audio-Seconds": f"{seconds:.3f}"}
        self.named("tts.speech", body=wav(seconds, rate), headers={"X-Synthesis-Seconds": "0.0100", **told})

    # search
    def get_search(self, path):
        if path == "/healthz":
            return self.health("search.healthz", status=500 if self.broken("Q3") else None)
        if path == "/config":
            body = json.loads(json.dumps(reply("search.config")["body"]))
            if self.broken("Q2"):
                body["engines"] = []
            if self.broken("Q4"):
                body["version"] = "2020.1.1+0000000"
            return self.named("search.config", body=body)
        if path == "/search":
            if self.broken("Q1"):
                return self.send(403, f"forbidden {self.stubs.marker}")
            body = json.loads(json.dumps(reply("search.search")["body"]))
            if self.broken("Q1.unresponsive"):
                del body["unresponsive_engines"]
            return self.named("search.search", body=body)
        self.send(404, {"error": "not found"})


class _Six(ThreadingHTTPServer):
    address_family = socket.AF_INET6


class Stubs:
    def __init__(self, keys: dict, *, marker=""):
        from neuroscifi.stack import weights
        self.keys, self.marker = keys, marker
        self.breaks: set = set()
        self.stall: set = set()
        self.drip: dict = {}
        self.health: dict = {}
        self.no_hash = self.uncounted = False
        self.counts: Counter = Counter()
        self.authorized: Counter = Counter()
        self.bodies: list = []
        self.running, self.streams, self.hang = 0, 0, False
        self.lock = threading.Lock()
        self.stop = threading.Event()
        catalog = weights.catalog()
        self.digests = {e: digest(catalog[ENTRIES[e]]) for e in ENTRIES}
        self.servers, self.threads, self.others = {}, [], []
        for endpoint in ENDPOINTS:
            self.servers[endpoint] = self._serve(ThreadingHTTPServer, "127.0.0.1", endpoint)

    def _serve(self, cls, host, endpoint):
        server = cls((host, 0), Handler)
        server.daemon_threads = True
        server.stubs, server.endpoint = self, endpoint
        thread = threading.Thread(target=server.serve_forever, name=f"contract-stub-{endpoint}", daemon=True)
        thread.start()
        self.threads.append(thread)
        return server

    def six(self, endpoint) -> int:
        """Another server for `endpoint`, on [::1] (IPv6 loopback): its port."""
        server = self._serve(_Six, "::1", endpoint)
        self.others.append(server)
        return server.server_port

    def endpoints(self) -> dict:
        return {e: ("127.0.0.1", s.server_port) for e, s in self.servers.items()}

    def port(self, endpoint) -> int:
        return self.servers[endpoint].server_port

    def listeners(self, port):
        """The listener table: each stub on its own address, owned by this account (X1's break: rerank on
        0.0.0.0)."""
        for endpoint, server in self.servers.items():
            if server.server_port == port:
                address = "0.0.0.0" if "X1" in self.breaks and endpoint == BREAKS["X1"] else "127.0.0.1"
                return [(address, os.getuid())]
        return [("::1", os.getuid()) for server in self.others if server.server_port == port]

    def reference(self) -> dict:
        """The X6 reference these stubs' tokenizer gives, for every shipped conversation, made with the package's
        own converter from the items a probe would list."""
        from neuroscifi.stack.contract import render
        items = []
        for conversation in render.conversations():
            tokens = token_ids(dict(conversation["tokenize"]))
            items.append({"conversation": conversation["id"], "count": len(tokens),
                          "ids_sha256": render.digest(tokens), "conversation_sha256": conversation["sha256"],
                          "blocks": render.blocks(tokens)})
        source = {"machine": "stub", "date": "2026-12-07", "commit": "none", "command": "tests/contract_stubs.py"}
        return {ENTRIES["model"]: render.reference(items, ENTRIES["model"], source)}

    def close(self):
        self.stop.set()
        for server in [*self.servers.values(), *self.others]:
            server.shutdown()
            server.server_close()
        for thread in self.threads:
            thread.join(10)


def searxng_folder(folder: Path) -> Path:
    """A configuration folder whose patched files match their record (searxng.Container.honest)."""
    from neuroscifi.webcortex.providers import searxng
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "client.py").write_text("use_impersonate = False\n", encoding="utf-8")
    (folder / "useragents.json").write_text(json.dumps({"ua": searxng.HONEST_UA}), encoding="utf-8")
    (folder / "settings.yml").write_text("use_default_settings: true\n", encoding="utf-8")
    files = {name: hashlib.sha256((folder / name).read_bytes()).hexdigest()
             for name in ("client.py", "useragents.json", "settings.yml")}
    (folder / searxng.PATCH_MARKER).write_text(json.dumps({"version": searxng.IMAGE_VERSION,
                                                           "user_agent": searxng.HONEST_UA, "files": files}),
                                               encoding="utf-8")
    return folder


def key_files(home: Path, monkeypatch, marker="") -> dict:
    """The three key files under `home` (0600), and the variables that make the product read them there."""
    keys = {"model": f"model-key-{marker}", "memory": f"memory-key-{marker}", "voice": f"voice-key-{marker}"}
    paths = {"model": home / "inference" / "api_key", "memory": home / "memory" / "api_key",
             "voice": home / "voice" / "api_key"}
    for service, path in paths.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(keys[service] + "\n", encoding="utf-8")
        os.chmod(path, 0o600)
    monkeypatch.setenv("NSF_INFERENCE_KEY_FILE", str(paths["model"]))
    monkeypatch.setenv("NSF_VOICE_KEY_FILE", str(paths["voice"]))
    monkeypatch.setenv("NSF_MEMORY_DIR", str(paths["memory"].parent))
    monkeypatch.delenv("NSF_LISTENER_CHECK", raising=False)
    return keys


# ---- the read-only proof: an audit hook, active only for the thread inside audited() --------------------------------
#
# CPython raises an audit event for open, os.rename / remove / mkdir / rmdir / chmod / chown / utime / truncate /
# symlink / link, shutil.copyfile, sqlite3.connect, subprocess.Popen, os.system, os.exec, os.posix_spawn, os.fork
# (os.spawn* fork first) and os.forkpty, and socket.connect (measured on 3.12): the hook refuses those. os.mkfifo
# and os.mknod raise no event: audited() replaces them with refusing stand-ins while it runs (and the AST scan of the
# package refuses their names). A connection is refused when it is to a Unix socket, or to an address that is not an
# IP address of this computer's loopback.
#
# The hook is installed the first time audited() runs, not at import. An audit hook cannot be removed: from then on
# it reads one thread-local switch per event of the test process and returns at once while the switch is off, which
# is everywhere outside an audited() block.

WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
REFUSED_EVENTS = {"os.rename", "os.remove", "os.mkdir", "os.rmdir", "os.chmod", "os.chown", "os.utime",
                  "os.truncate", "os.symlink", "os.link", "shutil.copyfile", "sqlite3.connect", "subprocess.Popen",
                  "os.system", "os.exec", "os.posix_spawn", "os.fork", "os.forkpty"}
NO_EVENT = ("mkfifo", "mknod")
_AUDIT = threading.local()
_INSTALLED = []


class Audit:
    """What one guarded block did: `writes` [(path, mode)], `refused` [event], `reads` [path]. A write to a path in
    `allow` is recorded and let through; any other write, every event of REFUSED_EVENTS and every connection that is
    not to this computer's loopback over IP is recorded and refused (PermissionError)."""

    def __init__(self, allow=()):
        self.allow = {str(p) for p in allow}
        self.writes, self.refused, self.reads = [], [], []

    def refuse(self, what):
        self.refused.append(what)
        raise PermissionError(f"the probe may not {what}")


def _loopback_ip(address) -> bool:
    import ipaddress
    try:
        return ipaddress.ip_address(str(address[0]).split("%", 1)[0]).is_loopback
    except (ValueError, TypeError, IndexError):
        return False


def _hook(event, args):
    audit = getattr(_AUDIT, "current", None)
    if audit is None:
        return
    if event == "open":
        path, mode, flags = (list(args) + [None, None, None])[:3]
        writing = (isinstance(mode, str) and any(c in mode for c in "wax+")) or \
            (isinstance(flags, int) and bool(flags & WRITE_FLAGS))
        if not writing:
            audit.reads.append(path)
            return
        audit.writes.append((str(path), mode if isinstance(mode, str) else flags))
        if str(path) in audit.allow:
            return
        audit.refuse(f"open for writing: {path}")
    if event == "socket.connect":
        sock, address = args[0], args[1]
        if sock.family == getattr(socket, "AF_UNIX", None) or not _loopback_ip(address):
            audit.refuse("socket.connect beyond this computer's loopback")
        return
    if event in REFUSED_EVENTS:
        audit.refuse(event)


def _stand_in(name):
    def refused(*args, **kwargs):
        audit = getattr(_AUDIT, "current", None)
        if audit is not None:
            audit.refuse(f"os.{name}")
        return getattr(os, f"_audited_{name}")(*args, **kwargs)
    return refused


@contextmanager
def audited(allow=()):
    """The block runs under the audit hook (this thread only). Bytecode is not written while it runs."""
    if getattr(_AUDIT, "current", None) is not None:      # a nested block would lose the saved mkfifo / mknod
        raise RuntimeError("audited() cannot be nested")
    if not _INSTALLED:
        sys.addaudithook(_hook)
        _INSTALLED.append(True)
    audit, before = Audit(allow), sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    for name in NO_EVENT:
        setattr(os, f"_audited_{name}", getattr(os, name))
        setattr(os, name, _stand_in(name))
    _AUDIT.current = audit
    try:
        yield audit
    finally:
        _AUDIT.current = None
        for name in NO_EVENT:
            setattr(os, name, getattr(os, f"_audited_{name}"))
            delattr(os, f"_audited_{name}")
        sys.dont_write_bytecode = before
