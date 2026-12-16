"""Passive logging reverse proxy to the local model server. Forwards bytes unchanged; logs request+response (never headers)."""
import sys, json, time, threading, http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
port, out = int(sys.argv[1]), sys.argv[2]
lock = threading.Lock()
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def go(self):
        n = int(self.headers.get("Content-Length") or 0); body = self.rfile.read(n)
        t = time.time(); c = http.client.HTTPConnection("127.0.0.1", 8811, timeout=600)
        h = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "connection")}; h["Host"] = "127.0.0.1:8811"
        try:
            c.request(self.command, self.path, body or None, h); r = c.getresponse()
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in ("transfer-encoding", "connection", "content-length"): self.send_header(k, v)
            self.send_header("Connection", "close"); self.end_headers()
            got = b""; first = None
            while True:
                b = r.read1(65536)
                if not b: break
                first = first or time.time(); got += b; self.wfile.write(b); self.wfile.flush()
            st = r.status
        except (BrokenPipeError, ConnectionResetError): st, got, first = "client_closed", b"", None
        self.close_connection = True
        if self.command == "POST":
            with lock, open(out, "a") as f:
                f.write(json.dumps({"t": t, "dt": time.time()-t, "ttfb": first and first-t, "path": self.path, "status": st,
                    "req": body.decode("utf8", "replace"), "resp": got.decode("utf8", "replace")})+"\n")
    do_GET = do_POST = go
ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
