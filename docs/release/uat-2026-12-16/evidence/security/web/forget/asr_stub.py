"""Stand-in speech recogniser (evidence kind S for the recognition step): an OpenAI-compatible
/v1/audio/transcriptions on loopback. It does not recognise speech: the probe sends 16-bit PCM whose bytes start with
b"UTT:<sentence>|" (zero padded), and the stub returns <sentence> as the transcript. GET /v1/models lists the model id
the product asks for. Logs nothing. Usage: asr_stub.py PORT"""
import json, re, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.rstrip("/").endswith("/models"):
            return self.send(200, {"object": "list", "data": [{"id": "whisper-large-v3-turbo"}]})
        self.send(404, {})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(n)
        m = re.search(rb"UTT:([^|]{1,400})\|", body)
        self.send(200, {"text": m.group(1).decode() if m else ""})


ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
