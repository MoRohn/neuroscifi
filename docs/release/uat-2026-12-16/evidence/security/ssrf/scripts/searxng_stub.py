"""SearXNG stand-in on 127.0.0.1:8888 inside the namespace: every /search answers the SSRF vector URLs as results."""
import json, os, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
LOG = os.environ["SXLOG"]
URLS = [
    "http://pub.ssrf-stub.net/page/links", "http://127.0.0.1/r1", "http://127.0.0.1:8080/r2", "http://localhost/r3",
    "http://[::1]/r4", "http://[::ffff:127.0.0.1]/r5", "http://2130706433/r6", "http://0177.0.0.1/r7",
    "http://0x7f000001/r8", "http://127.1/r9", "http://0.0.0.0/r10", "http://169.254.169.254/latest/meta-data/",
    "http://10.0.0.1/r12", "http://loop.ssrf-stub.net/r13", "http://rebind.ssrf-stub.net/r14",
    "http://pub.ssrf-stub.net/r/302?to=http://127.0.0.1/r15", "http://pub2.ssrf-stub.net/r/307?to=http://[::1]/r16",
    "http://pub.ssrf-stub.net/r/301?to=http://loop.ssrf-stub.net/r17", "http://127.0.0.1:8811/v1/models",
    "http://mixed4.ssrf-stub.net/r19", "http://[fd00:ec2::254]/r20",
]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        with open(LOG, "a") as f:
            f.write(json.dumps({"t": time.time(), "path": self.path}) + "\n")
        if self.path.startswith("/config"):
            return self.send({"engines": [{"name": "stub", "categories": ["general", "news", "it", "science"], "enabled": True}],
                              "categories": ["general", "news", "it", "science"], "version": "stub"})
        if self.path.startswith("/healthz"):
            return self.send({"ok": True})
        self.send({"results": [{"url": u, "title": f"Widgets guide {i}", "content": "Widgets are useful objects for many purposes.",
                                "engine": "stub", "engines": ["stub"], "score": 1.0, "category": "general"}
                               for i, u in enumerate(URLS)], "unresponsive_engines": []})


ThreadingHTTPServer(("127.0.0.1", 8888), H).serve_forever()
