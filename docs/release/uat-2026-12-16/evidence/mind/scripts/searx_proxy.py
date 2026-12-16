"""A counting, logging pass-through in front of the real SearXNG (loopback only), for lane `mind`.

Every request is forwarded unchanged to 127.0.0.1:8888 and logged (time, path, query) to LOG; search requests past
CAP get 503 so the lane's total stays under the brief's limit of 150 web searches. It is a test harness of the lane,
not part of the product; the individual's searxng_url points here.

usage: python -I searx_proxy.py PORT LOG CAP
"""
import json
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

PORT, LOG, CAP = int(sys.argv[1]), sys.argv[2], int(sys.argv[3])
UP = "http://127.0.0.1:8888"
lock = threading.Lock()
count = {"search": 0}


class H(BaseHTTPRequestHandler):
    def _go(self, body=None):
        u = urlsplit(self.path)
        q = parse_qs(u.query)
        if body:
            q.update(parse_qs(body.decode("utf-8", "replace")))
        is_search = u.path.rstrip("/").endswith("search") and "q" in q
        with lock:
            if is_search:
                count["search"] += 1
            n = count["search"]
            with open(LOG, "a") as f:
                f.write(json.dumps({"t": time.time(), "m": self.command, "path": u.path, "q": q.get("q", [None])[0],
                                    "params": {k: v[0] for k, v in q.items() if k != "q"}, "n": n,
                                    "refused": bool(is_search and n > CAP)}) + "\n")
        if is_search and n > CAP:
            self.send_response(503)
            self.end_headers()
            return
        req = urllib.request.Request(UP + self.path, data=body, method=self.command,
                                     headers={k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length")})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data, code, headers = r.read(), r.status, r.headers
        except urllib.error.HTTPError as e:
            data, code, headers = e.read(), e.code, e.headers
        except Exception:
            self.send_response(502)
            self.end_headers()
            return
        self.send_response(code)
        for k, v in headers.items():
            if k.lower() not in ("transfer-encoding", "connection", "content-length"):
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._go()

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        self._go(self.rfile.read(n) if n else b"")

    def log_message(self, *a):
        pass


ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
