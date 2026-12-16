"""UAT ops lane: stand-in services with switchable faults (evidence kind S / D; never a real model).

One process, one port per service, plus a control port:
  model   OpenAI-compatible /v1/models, /v1/chat/completions (stream and not), schema-shaped JSON for response_format
  embed   /v1/embeddings (hash vectors), /v1/models, /health
  rerank  /v1/rerank and /rerank (word overlap), /v1/models, /health
  asr     /v1/audio/transcriptions, /health, /v1/models
  tts     /v1/audio/speech (silent wav), /v1/voices, /health
  search  SearXNG-like /search?format=json, /healthz, /config; results point at *.uat.test fixture hosts
  web     fixture pages for *.uat.test (reached through sitecustomize's resolver/connector hook in the product)

Control: GET http://127.0.0.1:CTRL/fault?svc=model&mode=hang[&delay=5]  modes: ok refuse hang slow 500 garbage cut
         GET /state  -> JSON of modes and counters;  GET /log?n=50 -> recent request summaries
"refuse" closes the service's listening socket (connection refused); "ok" reopens it on the same port.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import socket
import struct
import sys
import threading
import time
from collections import Counter, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

SERVICES = ("model", "embed", "rerank", "asr", "tts", "search", "web")
MODES = ("ok", "refuse", "hang", "slow", "500", "garbage", "cut")
STATE = {"mode": {s: "ok" for s in SERVICES}, "delay": {s: 5.0 for s in SERVICES}, "counts": Counter(),
         "token_delay": float(os.environ.get("STANDIN_TOKEN_DELAY", "0.02")), "release": threading.Event()}
LOG = deque(maxlen=2000)
LOCK = threading.Lock()
WORDS = ("the stand-in model answers this plainly so the product can be exercised without a real model; "
         "nothing here is a real answer and no fact in it should be trusted").split()


def wav(seconds=0.3, rate=24000) -> bytes:
    pcm = b"\x00\x00" * int(seconds * rate)
    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + b"data" + struct.pack("<I", len(pcm)) + pcm)


# ---- schema-shaped values ------------------------------------------------------------------------------------
def _text_of(body) -> str:
    out = []
    for m in body.get("messages") or []:
        c = m.get("content")
        if isinstance(c, str):
            out.append(c)
        elif isinstance(c, list):
            out.extend(p.get("text", "") for p in c if isinstance(p, dict))
    return "\n".join(out)


def _last_user(body) -> str:
    for m in reversed(body.get("messages") or []):
        if m.get("role") == "user":
            c = m.get("content")
            return c if isinstance(c, str) else " ".join(p.get("text", "") for p in c if isinstance(p, dict))
    return ""


def value_for(schema, ctx, depth=0, key=""):
    if not isinstance(schema, dict) or depth > 12:
        return None
    for k in ("anyOf", "oneOf"):
        if k in schema and schema[k]:
            options = [o for o in schema[k] if isinstance(o, dict) and o.get("type") != "null"] or schema[k]
            return value_for(options[0], ctx, depth + 1, key)
    if "allOf" in schema and schema["allOf"]:
        merged = {}
        for part in schema["allOf"]:
            merged.update(part)
        return value_for(merged, ctx, depth + 1, key)
    if "const" in schema:
        return schema["const"]
    if "enum" in schema and schema["enum"]:
        return ctx["pick"](key, schema["enum"])
    t = schema.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), "string")
    if t == "object" or "properties" in schema:
        props = schema.get("properties") or {}
        return {name: value_for(sub, ctx, depth + 1, name) for name, sub in props.items()}
    if t == "array":
        n = max(int(schema.get("minItems") or 0), 1 if depth < 4 else 0)
        n = min(n, int(schema.get("maxItems") or n) if schema.get("maxItems") is not None else n)
        return [value_for(schema.get("items") or {"type": "string"}, ctx, depth + 1, key) for _ in range(n)]
    if t == "integer":
        lo = schema.get("minimum", schema.get("exclusiveMinimum", -1) + 1 if "exclusiveMinimum" in schema else 0)
        return int(max(lo, 0) if schema.get("maximum") is None or schema.get("maximum") >= 0 else lo)
    if t == "number":
        lo = schema.get("minimum", 0.0)
        hi = schema.get("maximum", 1.0)
        return float(min(max(0.5, lo), hi))
    if t == "boolean":
        return False
    if t == "null":
        return None
    # string
    text = ctx["phrase"]
    lo, hi = int(schema.get("minLength") or 0), schema.get("maxLength")
    while len(text) < lo:
        text += " " + ctx["phrase"]
    if hi is not None:
        text = text[: int(hi)]
    return text


def route_pick(body):
    import re
    said = _last_user(body).strip().lower()
    q = re.search(r"\b(what|when|who|which|where|how many|how much)\b[^?]*\?", said)
    return "research" if q else "casual line"


def schema_reply(body):
    fmt = body.get("response_format") or {}
    js = fmt.get("json_schema") if isinstance(fmt, dict) else None
    schema = (js or {}).get("schema") or {"type": "object", "properties": {"answer": {"type": "string"}}}
    name = (js or {}).get("name") or fmt.get("type") or "json"
    seed = int(hashlib.sha256(_text_of(body).encode()).hexdigest()[:8], 16)
    rnd = random.Random(seed)
    words = _last_user(body).split()[:8]
    phrase = "stand-in: " + (" ".join(words) or "answer")

    def pick(key, enum):
        if key == "r" and "research" in enum:
            choice = route_pick(body)
            return choice if choice in enum else enum[0]
        return enum[0] if rnd.random() < 0.7 else rnd.choice(enum)
    ctx = {"pick": pick, "phrase": phrase}
    return name, json.dumps(value_for(schema, ctx), ensure_ascii=False)


def text_reply(body):
    said = _last_user(body).split()
    n = 12 + (len(said) % 20)
    return "Stand-in reply. " + " ".join(WORDS[i % len(WORDS)] for i in range(n)) + "."


# ---- servers -----------------------------------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        return

    @property
    def svc(self):
        return self.server.svc

    def _send(self, code, body, ctype="application/json", headers=None):
        data = body if isinstance(body, bytes) else (json.dumps(body).encode() if not isinstance(body, str) else body.encode())
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        mode = STATE["mode"][self.svc]
        if mode == "cut" and len(data) > 4:
            self.wfile.write(data[: len(data) // 2])
            self.wfile.flush()
            self.close_connection = True
            try:
                self.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            return
        self.wfile.write(data)

    def _fault_first(self) -> bool:
        """Faults applied before any answer: True when the request was consumed by the fault."""
        mode = STATE["mode"][self.svc]
        if mode == "hang":
            while STATE["mode"][self.svc] == "hang":
                time.sleep(0.5)
            self.close_connection = True
            return True
        if mode == "slow":
            time.sleep(STATE["delay"][self.svc])
        if mode == "500":
            self._send(500, {"error": {"message": "stand-in internal error"}})
            return True
        if mode == "garbage":
            junk = b"<html><body>Login to the network to continue</body></html>" if self.svc in ("search", "web") \
                else bytes(random.getrandbits(8) for _ in range(200))
            self._send(200, junk, "text/html" if self.svc in ("search", "web") else "application/json")
            return True
        return False

    def _record(self, method, extra=""):
        with LOCK:
            STATE["counts"][f"{self.svc} {method} {urlsplit(self.path).path}"] += 1
            LOG.append({"t": round(time.time(), 3), "svc": self.svc, "m": method, "p": self.path[:120], "x": extra,
                        "mode": STATE["mode"][self.svc]})

    def do_GET(self):
        self._record("GET")
        if self._fault_first():
            return
        getattr(self, f"get_{self.svc}")(urlsplit(self.path))

    def do_HEAD(self):
        self.do_GET()

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        try:
            body = json.loads(raw) if raw and self.svc not in ("asr",) else {}
        except ValueError:
            body = {}
        self._record("POST", (body.get("response_format") or {}).get("json_schema", {}).get("name", "")
                     if isinstance(body, dict) and isinstance(body.get("response_format"), dict) else "")
        if self._fault_first():
            return
        getattr(self, f"post_{self.svc}", self.not_found)(urlsplit(self.path), body, raw)

    def not_found(self, *a):
        self._send(404, {"error": "not found"})

    # model
    def get_model(self, url):
        if url.path in ("/health", "/v1/health"):
            return self._send(200, {})
        if url.path.endswith("/models"):
            return self._send(200, {"object": "list", "data": [{"id": "standin-model", "object": "model",
                                                                 "owned_by": "standin", "max_model_len": 32768}]})
        self.not_found()

    def post_model(self, url, body, raw):
        if not url.path.endswith("/chat/completions"):
            return self.not_found()
        STATE["counts"]["model chats"] += 1
        if body.get("response_format"):
            name, content = schema_reply(body)
        else:
            name, content = "", text_reply(body)
        usage = {"prompt_tokens": max(1, len(_text_of(body)) // 4), "completion_tokens": max(1, len(content) // 4),
                 "total_tokens": 0}
        if not body.get("stream"):
            return self._send(200, {"id": "x", "object": "chat.completion", "model": body.get("model"),
                                    "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                                                 "finish_reason": "stop"}], "usage": usage})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        pieces = [content[i:i + 6] for i in range(0, len(content), 6)]
        cut_at = len(pieces) // 2 if STATE["mode"]["model"] == "cut" else None
        try:
            for i, piece in enumerate(pieces):
                if cut_at is not None and i == cut_at:
                    self.connection.shutdown(socket.SHUT_RDWR)
                    return
                chunk = {"id": "x", "object": "chat.completion.chunk", "model": body.get("model"),
                         "choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}]}
                self.wfile.write(b"data: " + json.dumps(chunk).encode() + b"\n\n")
                self.wfile.flush()
                if STATE["token_delay"]:
                    time.sleep(STATE["token_delay"])
            for obj in ({"id": "x", "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
                        {"id": "x", "choices": [], "usage": usage}):
                self.wfile.write(b"data: " + json.dumps(obj).encode() + b"\n\n")
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        except OSError:
            pass

    # memory
    def get_embed(self, url):
        if url.path in ("/health", "/healthz"):
            return self._send(200, {"status": "ok"})
        if url.path.endswith("/models"):
            return self._send(200, {"object": "list", "data": [{"id": "standin-embed", "object": "model"}]})
        if url.path == "/metrics":
            return self._send(200, "# stand-in\n", "text/plain")
        self.not_found()

    get_rerank = get_embed

    def post_embed(self, url, body, raw):
        items = body.get("input")
        items = [items] if isinstance(items, str) else list(items or [])
        data = []
        for i, text in enumerate(items):
            v = [0.0] * 64
            for w in str(text).lower().split():
                h = int(hashlib.md5(w.encode()).hexdigest()[:8], 16)
                v[h % 64] += 1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            data.append({"object": "embedding", "index": i, "embedding": [x / norm for x in v]})
        self._send(200, {"object": "list", "data": data, "model": body.get("model"),
                         "usage": {"prompt_tokens": 1, "total_tokens": 1}})

    def post_rerank(self, url, body, raw):
        q = set(str(body.get("query", "")).lower().split())
        docs = body.get("documents") or body.get("texts") or []
        res = []
        for i, d in enumerate(docs):
            text = d if isinstance(d, str) else (d.get("text") if isinstance(d, dict) else str(d))
            words = set(str(text).lower().split())
            res.append({"index": i, "relevance_score": len(q & words) / (len(q) or 1)})
        res.sort(key=lambda r: -r["relevance_score"])
        self._send(200, {"results": res, "model": body.get("model")})

    # voice
    def get_asr(self, url):
        if url.path in ("/health", "/healthz"):
            return self._send(200, {"status": "ok"})
        if url.path.endswith("/models"):
            return self._send(200, {"object": "list", "data": [{"id": "whisper-large-v3-turbo", "object": "model", "owned_by": "vllm"}]})
        self.not_found()

    def post_asr(self, url, body, raw):
        self._send(200, {"text": "hello from the stand-in microphone"})

    def get_tts(self, url):
        if url.path in ("/health", "/healthz"):
            return self._send(200, {"status": "ready", "error": None, "device": "cpu", "sample_rate": 24000,
                                    "requests": 0, "failures": 0, "rtf": 0.05})
        if url.path.endswith("/voices"):
            return self._send(200, {"voices": ["af_heart", "af_bella"], "default": "af_heart"})
        self.not_found()

    def post_tts(self, url, body, raw):
        self._send(200, wav(), "audio/wav", {"X-Audio-Seconds": "0.300", "X-Synthesis-Seconds": "0.0100"})

    # search
    def get_search(self, url):
        if url.path == "/healthz":
            return self._send(200, "OK", "text/plain")
        if url.path == "/config":
            return self._send(200, {"engines": [{"name": "standin", "enabled": True}], "version": "2024.1.1"})
        if url.path == "/search":
            q = (parse_qs(url.query).get("q") or [""])[0]
            slug = hashlib.sha1(q.encode()).hexdigest()[:8]
            if "neverends" in q.lower():      # UAT ops copy: a result that points at a page that never ends
                results = [{"url": "http://site9.uat.test/never-ends", "title": f"Never ending page on {q[:40]}",
                            "content": f"A page about {q[:60]}.", "engine": "standin"}]
                return self._send(200, {"query": q, "results": results, "unresponsive_engines": [], "answers": [],
                                        "number_of_results": 1})
            results = [{"url": f"http://site{i}.uat.test/p/{slug}", "title": f"Page {i} on {q[:40]}",
                        "content": f"A fixture page {i} about {q[:60]}.", "engine": "standin"} for i in range(1, 4)]
            return self._send(200, {"query": q, "results": results, "unresponsive_engines": [], "answers": [],
                                    "number_of_results": len(results)})
        self.not_found()

    # fixture web
    def get_web(self, url):
        host = (self.headers.get("Host") or "").split(":")[0]
        if url.path == "/robots.txt":
            return self._send(200, "User-agent: *\nAllow: /\n", "text/plain")
        if url.path == "/never-ends":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            try:
                while True:
                    self.wfile.write(b"<p>more</p>\n")
                    self.wfile.flush()
                    time.sleep(0.5)
            except OSError:
                return
        body = (f"<!doctype html><html><head><title>Fixture {host}{url.path}</title></head><body><article>"
                f"<h1>Fixture page on {host}</h1><p>Published 2026-12-01. This fixture page states that the "
                f"stand-in value is 42 and that the sky over the test field is grey. Source {host}.</p>"
                f"<p>{' '.join(WORDS)}</p></article></body></html>")
        self._send(200, body, "text/html; charset=utf-8")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


SERVERS, PORTS = {}, {}


def open_service(svc, port=0):
    srv = Server(("127.0.0.1", port), Handler)
    srv.svc = svc
    SERVERS[svc] = srv
    PORTS[svc] = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()


def close_service(svc):
    srv = SERVERS.pop(svc, None)
    if srv is not None:
        srv.shutdown()
        srv.server_close()


class Control(BaseHTTPRequestHandler):
    def log_message(self, *a):
        return

    def do_GET(self):
        url = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/fault":
            svcs = SERVICES if q.get("svc") == "all" else [q["svc"]]
            for svc in svcs:
                mode = q.get("mode", "ok")
                assert mode in MODES, mode
                old = STATE["mode"][svc]
                if "delay" in q:
                    STATE["delay"][svc] = float(q["delay"])
                STATE["mode"][svc] = mode
                if mode == "refuse" and old != "refuse":
                    close_service(svc)
                elif mode != "refuse" and svc not in SERVERS:
                    open_service(svc, PORTS[svc])
            out = {"mode": STATE["mode"]}
        elif url.path == "/token_delay":
            STATE["token_delay"] = float(q.get("s", "0.02"))
            out = {"token_delay": STATE["token_delay"]}
        elif url.path == "/state":
            out = {"mode": STATE["mode"], "ports": PORTS, "counts": dict(STATE["counts"])}
        elif url.path == "/log":
            out = list(LOG)[-int(q.get("n", 50)):]
        else:
            out = {"error": "unknown"}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    base = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    for i, svc in enumerate(SERVICES):
        open_service(svc, base + 1 + i if base else 0)
    ctrl = Server(("127.0.0.1", base if base else 0), Control)
    out = {"control": ctrl.server_address[1], **PORTS}
    print(json.dumps(out), flush=True)
    ctrl.serve_forever()


if __name__ == "__main__":
    main()
