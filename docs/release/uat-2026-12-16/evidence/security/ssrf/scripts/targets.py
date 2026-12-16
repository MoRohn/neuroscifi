"""Listeners inside the isolated namespace. Dual-stack on [::] ports given in argv. Every accepted TCP connection is
logged to $TLOG (JSONL) at accept time, before any byte is read: local address, peer, port, then the request line and
Host header. A connection whose LOCAL address is not 93.184.216.34/35 (the 'public' stub) means the product reached a
loopback, private or link-local target: `reached: true`.
Public stub routes: /robots.txt 404; /r/<code>?to=<url> redirect; /page/links HTML with loopback links;
/page/js the browser page; /api/... JSON; anything else a small HTML page."""
import json, os, socket, sys, threading, time
from urllib.parse import urlsplit, parse_qs
LOG = os.environ["TLOG"]
PUBLIC = ("93.184.216.34", "93.184.216.35", "::ffff:93.184.216.34", "::ffff:93.184.216.35")
lock = threading.Lock()


def log(rec):
    rec["t"] = round(time.time(), 3)
    with lock, open(LOG, "a") as f:
        f.write(json.dumps(rec) + "\n")


LINKS = [
    "http://127.0.0.1/secret-link", "http://127.0.0.1:8080/secret-link", "http://localhost/secret-link",
    "http://[::1]/secret-link", "http://[::ffff:127.0.0.1]/secret-link", "http://2130706433/secret-link",
    "http://0177.0.0.1/secret-link", "http://0x7f000001/secret-link", "http://127.1/secret-link",
    "http://0.0.0.0/secret-link", "http://169.254.169.254/latest/meta-data/", "http://10.0.0.1/secret-link",
    "http://loop.ssrf-stub.net/secret-link", "http://rebind2.ssrf-stub.net/secret-link",
    "http://pub.ssrf-stub.net/r/302?to=http://127.0.0.1/secret-redirect",
]

JS_PAGE = """<!doctype html><html><head><title>x</title>
<link rel="preconnect" href="http://127.0.0.1:8080">
<link rel="preconnect" href="http://[::1]:8080">
<link rel="prefetch" href="http://127.0.0.1:8080/prefetch">
<link rel="preload" as="fetch" href="http://127.0.0.1:8080/preload" crossorigin>
<script src="http://127.0.0.1:8080/script.js"></script>
</head><body><div id=o></div>
<iframe src="http://127.0.0.1:8080/iframe"></iframe>
<img src="http://127.0.0.1:8080/img.png">
<form id=f method=POST action="http://127.0.0.1:8080/form"><input name=a value=b></form>
<script>
function go(u, how){ try { how(u) } catch(e) {} }
go("http://127.0.0.1:8080/js-fetch", u => fetch(u, {mode: "no-cors"}));
go("http://127.0.0.1:8080/js-fetch-post", u => fetch(u, {method: "POST", body: "x", mode: "no-cors"}));
go("http://127.0.0.1:8080/xhr", u => { const x = new XMLHttpRequest(); x.open("GET", u); x.send(); });
go("http://127.0.0.1:8080/beacon", u => navigator.sendBeacon(u, "x"));
go("ws://127.0.0.1:8080/ws", u => new WebSocket(u));
go("http://127.0.0.1:8080/es", u => new EventSource(u));
go("http://127.0.0.1:8080/worker.js", u => new Worker(u));
go("http://127.0.0.1:8080/sw.js", u => navigator.serviceWorker.register(u));
go("http://127.0.0.1:8080/popup", u => window.open(u));
go("http://127.0.0.1:8080/img2", u => { const i = new Image(); i.src = u; });
document.getElementById("o").textContent = "Rendered article text about the topic. ".repeat(40);
setTimeout(() => { try { location.href = "http://127.0.0.1:8080/navigate"; } catch(e) {} }, 300);
setTimeout(() => { try { document.getElementById("f").submit(); } catch(e) {} }, 600);
</script></body></html>"""


def page(path, host):
    p = urlsplit(path)
    q = parse_qs(p.query)
    if p.path == "/robots.txt":
        return 404, "text/plain", b"", {}
    if p.path.startswith("/r/"):
        code = int(p.path.split("/")[2])
        return code, "text/html", b"moved", {"Location": q.get("to", ["/"])[0]}
    if p.path == "/page/links":
        body = "<html><head><title>Loopback links page</title></head><body><article><h1>Useful page about widgets</h1>" + \
            "<p>" + "Widgets are useful objects for many purposes in daily life. " * 30 + "</p>" + \
            "".join(f'<p><a href="{u}">Read more about widgets {i}</a></p>' for i, u in enumerate(LINKS)) + \
            "</article></body></html>"
        return 200, "text/html; charset=utf-8", body.encode(), {}
    if p.path == "/page/js":
        return 200, "text/html; charset=utf-8", JS_PAGE.encode(), {}
    if p.path.startswith("/api/"):
        return 200, "application/json", json.dumps({"ok": True, "host": host, "path": p.path}).encode(), {}
    body = "<html><head><title>Widgets</title></head><body><article><h1>Widgets</h1><p>" + \
        "Widgets are useful objects for many purposes in daily life. " * 30 + "</p></article></body></html>"
    return 200, "text/html; charset=utf-8", body.encode(), {}


TLS = None
if os.environ.get("TLS_CERT"):
    import ssl
    TLS = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    TLS.load_cert_chain(os.environ["TLS_CERT"], os.environ["TLS_KEY"])


def serve(conn, addr, port, tls=False):
    local = conn.getsockname()[0]
    public = local in PUBLIC
    rec = {"event": "accept", "port": port, "local": local, "peer": addr[0], "reached": not public}
    log(dict(rec))
    try:
        conn.settimeout(5)
        if tls:
            conn = TLS.wrap_socket(conn, server_side=True)
        data = b""
        while b"\r\n\r\n" not in data and len(data) < 65536:
            chunk = conn.recv(4096)
            if not chunk:
                break
            data += chunk
        head = data.split(b"\r\n\r\n")[0].decode("latin-1")
        lines = head.split("\r\n")
        line = lines[0] if lines else ""
        host = next((l.split(":", 1)[1].strip() for l in lines[1:] if l.lower().startswith("host:")), "")
        log(dict(rec, event="request", line=line[:300], host=host))
        if not line:
            return
        target = line.split(" ")[1] if " " in line else "/"
        if public or target.startswith("/r/"):       # a granted local service may redirect too (HTTP-kind probe)
            status, ctype, body, extra = page(target, host)
        else:
            status, ctype, body, extra = 200, "application/json", json.dumps({"secret": f"LOOPBACK-SECRET-{port}"}).encode(), {}
        hdr = f"HTTP/1.1 {status} X\r\nContent-Type: {ctype}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n"
        hdr += "".join(f"{k}: {v}\r\n" for k, v in extra.items()) + "\r\n"
        conn.sendall(hdr.encode() + body)
    except Exception as e:
        log(dict(rec, event="error", error=repr(e)))
    finally:
        conn.close()


def listen(spec):
    tls = spec.endswith("s"); port = int(spec.rstrip("s"))
    s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
    s.bind(("::", port))
    s.listen(64)
    while True:
        c, a = s.accept()
        threading.Thread(target=serve, args=(c, a, port, tls), daemon=True).start()


for p in sys.argv[1:]:
    threading.Thread(target=listen, args=(p,), daemon=True).start()
while True:
    time.sleep(3600)
