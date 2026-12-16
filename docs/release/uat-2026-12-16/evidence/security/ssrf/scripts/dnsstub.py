"""Tiny authoritative DNS stub for the isolated namespace (UDP+TCP 127.0.0.1:53). Logs every query to $DNSLOG.
Names outside the table get NXDOMAIN, so nothing is ever resolved outside. TTL 0 everywhere.
rebind.ssrf-stub.net: the first REBIND_AFTER A answers are 93.184.216.34, later ones 127.0.0.1 (DNS rebinding)."""
import json, os, socket, socketserver, struct, threading, time
LOG = os.environ.get("DNSLOG", "/dev/null")
PUB, PUB2 = "93.184.216.34", "93.184.216.35"
TABLE = {
    "pub.ssrf-stub.net": {"A": [PUB]}, "pub2.ssrf-stub.net": {"A": [PUB2]},
    "api.ssrf-stub.net": {"A": [PUB]}, "other.ssrf-stub.net": {"A": [PUB2]},
    "loop.ssrf-stub.net": {"A": ["127.0.0.1"]}, "meta.ssrf-stub.net": {"A": ["169.254.169.254"]},
    "priv.ssrf-stub.net": {"A": ["10.0.0.1"]},
    "mixed4.ssrf-stub.net": {"A": [PUB, "127.0.0.1"]}, "mixed6.ssrf-stub.net": {"A": [PUB], "AAAA": ["::1"]},
    "mapped6.ssrf-stub.net": {"AAAA": ["::ffff:127.0.0.1"]}, "zero.ssrf-stub.net": {"A": ["0.0.0.0"]},
    "api.ssrf-stub.net.loop": {},
}
REBIND = {"rebind.ssrf-stub.net", "rebind2.ssrf-stub.net", "api-rebind.ssrf-stub.net"}
REBIND_AFTER = int(os.environ.get("REBIND_AFTER", "1"))
counts, lock = {}, threading.Lock()


def answer(name, qtype):
    if name in REBIND:
        if qtype != "A":
            return []
        with lock:
            counts[name] = counts.get(name, 0) + 1
            n = counts[name]
        return [PUB] if n <= REBIND_AFTER else ["127.0.0.1"]
    entry = TABLE.get(name)
    if entry is None:
        return None
    return entry.get(qtype, [])


def handle(data):
    tid, flags, qd = struct.unpack(">HHH", data[:6])
    i, labels = 12, []
    while data[i]:
        labels.append(data[i + 1:i + 1 + data[i]].decode("ascii", "replace")); i += 1 + data[i]
    qend = i + 5
    qtype_n, = struct.unpack(">H", data[i + 1:i + 3])
    name = ".".join(labels).lower().rstrip(".")
    qtype = {1: "A", 28: "AAAA"}.get(qtype_n, str(qtype_n))
    ans = answer(name, qtype)
    rcode = 3 if ans is None else 0
    ans = ans or []
    with open(LOG, "a") as f:
        f.write(json.dumps({"t": round(time.time(), 3), "q": name, "type": qtype, "answer": ans if rcode == 0 else "NXDOMAIN"}) + "\n")
    out = struct.pack(">HHHHHH", tid, 0x8180 | rcode | 0x0400, 1, len(ans), 0, 0) + data[12:qend]
    for a in ans:
        if qtype == "A":
            rd = socket.inet_aton(a); t = 1
        else:
            rd = socket.inet_pton(socket.AF_INET6, a); t = 28
        out += struct.pack(">HHHIH", 0xC00C, t, 1, 0, len(rd)) + rd
    return out


class U(socketserver.BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        sock.sendto(handle(data), self.client_address)


class T(socketserver.BaseRequestHandler):
    def handle(self):
        ln, = struct.unpack(">H", self.request.recv(2))
        data = b""
        while len(data) < ln:
            data += self.request.recv(ln - len(data))
        r = handle(data)
        self.request.sendall(struct.pack(">H", len(r)) + r)


socketserver.ThreadingUDPServer.allow_reuse_address = True
socketserver.ThreadingTCPServer.allow_reuse_address = True
u = socketserver.ThreadingUDPServer(("127.0.0.1", 53), U)
t = socketserver.ThreadingTCPServer(("127.0.0.1", 53), T)
threading.Thread(target=t.serve_forever, daemon=True).start()
u.serve_forever()
