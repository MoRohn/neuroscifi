"""Does a ThreadingHTTPServer with the socketserver default listen backlog (request_queue_size=5) reset connections
under a burst of N simultaneous clients on this host, and does a larger backlog fix it? Handler sleeps HOLD s
(like a console POST that holds a thread). usage: backlog_probe.py N HOLD"""
import http.client, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

N, HOLD = int(sys.argv[1]), float(sys.argv[2])


class H(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        time.sleep(HOLD)
        self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")

    def log_message(self, *a):
        pass


def trial(qsize):
    cls = type("S", (ThreadingHTTPServer,), {"daemon_threads": True, **({"request_queue_size": qsize} if qsize else {})})
    srv = cls(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port, res = srv.server_address[1], []
    bar = threading.Barrier(N)

    def go():
        bar.wait()
        try:
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
            c.request("POST", "/", body=b"{}", headers={"Content-Type": "application/json"})
            res.append(c.getresponse().status)
        except Exception as e:  # noqa: BLE001
            res.append(type(e).__name__)
    ts = [threading.Thread(target=go) for _ in range(N)]
    [t.start() for t in ts]; [t.join() for t in ts]
    srv.shutdown()
    return {str(k): res.count(k) for k in set(res)}


print("default backlog (5):", trial(None))
print("request_queue_size=128:", trial(128))
