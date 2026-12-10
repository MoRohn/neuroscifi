"""A stand-in for the vision model's OpenAI-compatible endpoint (stdlib http.server on 127.0.0.1, ephemeral port), for
tests/nervous/test_vision_level.py: GET /v1/models, POST /v1/chat/completions with an image part. `answer(body, png)`
gives each reply's text (default: a fixed point); every request body is kept in `requests`, the PNG it carried in
`images`. Nothing here reaches the real vision service (port 8826 is guarded by tests/conftest.py)."""
from __future__ import annotations

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading

from neuroscifi.inference import config as iconfig
from neuroscifi.inference.gateway import Gateway
from neuroscifi.inference.ledger import Ledger

KEY = "nsf-vision-test-key"
MODEL = "holo-3.1-9b"


class VisionFake:
    def __init__(self, answer=None, *, models=(MODEL,)):
        self.answer = answer or (lambda body, png: '{"x": 500, "y": 500}')
        self.models = list(models)
        self.requests, self.images, self.paths = [], [], []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _json(self, code, body):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _authorised(self):
                if self.headers.get("Authorization") != f"Bearer {KEY}":
                    self._json(401, {"error": {"message": "invalid api key"}})
                    return False
                return True

            def do_GET(self):
                fake.paths.append(self.path)
                if self._authorised():
                    self._json(200, {"object": "list", "data": [{"id": m, "object": "model"} for m in fake.models]})

            def do_POST(self):
                fake.paths.append(self.path)
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                if not self._authorised():
                    return
                fake.requests.append(body)
                url = body["messages"][0]["content"][0]["image_url"]["url"]
                png = base64.b64decode(url.split(",", 1)[1])
                fake.images.append(png)
                text = fake.answer(body, png)
                self._json(200, {"model": body.get("model"), "choices": [
                    {"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 1000, "completion_tokens": 9, "total_tokens": 1009}})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = None

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server.server_port}/v1"

    def start(self):
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def stop(self):
        if self.thread is not None:
            self.server.shutdown()
            self.thread = None
        self.server.server_close()


def vision_gateway(url, tmp_path, *, key=KEY, **changes):
    """A Gateway for the `vision` endpoint at `url`, its key in a 0600 file, its ledger in tmp_path."""
    key_file = tmp_path / "vision_api_key"
    key_file.write_text(key + "\n")
    key_file.chmod(0o600)
    cfg = iconfig.InferenceConfig(base_url=url, model=MODEL, key_file=str(key_file), backoff=0.01, **changes)
    gateway = Gateway(cfg, key=iconfig.read_key(cfg, "vision"), ledger=Ledger(tmp_path / "v.inference.sqlite"),
                      sleep=lambda s: None)
    gateway.provider = "vision"
    return gateway
