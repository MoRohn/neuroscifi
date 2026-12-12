"""TEMPORARY experiment (removed once read): run 2 showed that `(local ip "localhost:PORT")` lets a child bind
0.0.0.0, :: and the LAN address and accept a LAN connection, and that a host other than * or localhost is not
accepted. This run asks whether a rule on the REMOTE address can keep a wildcard-bound server from taking a LAN
connection, and whether `(remote ip "localhost:PORT")` lets a child connect to the LAN address on that port."""
import json
import os
import socket
import subprocess
import sys

CHILD = r"""
import json, socket, sys
mode, host, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
fam = socket.AF_INET6 if ":" in host else socket.AF_INET
if mode == "connect":
    try:
        socket.create_connection((host, port), timeout=4).close(); print(json.dumps({"connect": "ok"}))
    except OSError as e:
        print(json.dumps({"connect": f"errno {e.errno}"}))
    sys.exit(0)
s = socket.socket(fam, socket.SOCK_STREAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
try:
    s.bind((host, port)); s.listen(4)
except OSError as e:
    print(json.dumps({"bind": f"errno {e.errno}"}), flush=True); sys.exit(0)
print(json.dumps({"bind": "ok"}), flush=True)
s.settimeout(4)
try:
    c, a = s.accept(); c.sendall(b"hi"); c.close()
    print(json.dumps({"accept": "ok"}), flush=True)
except OSError as e:
    print(json.dumps({"accept": f"{type(e).__name__} {e.errno}"}), flush=True)
"""
BASE = ('(version 1)(deny default)(import "system.sb")(allow process-exec (literal "{prog}") (subpath "{rt}"))'
        '(allow file-map-executable (literal "{prog}") (subpath "{rt}"))(allow sysctl-read)(allow file-read*)'
        '(allow signal (target self))')
BIND = '(allow network-bind network-inbound (local ip "localhost:{p}"))'
SERVE = {
    "M deny inbound remote *, allow remote localhost": BIND + '(deny network-inbound (remote ip "*:*"))'
                                                         '(allow network-inbound (remote ip "localhost:*"))',
    "N deny inbound remote *": BIND + '(deny network-inbound (remote ip "*:*"))',
    "O deny inbound remote * (tcp)": BIND + '(deny network-inbound (remote tcp "*:*"))'
                                            '(allow network-inbound (remote tcp "localhost:*"))',
    "P inbound local only, deny bind-less inbound": '(allow network-bind (local ip "localhost:{p}"))'
                                                    '(allow network-inbound (local ip "localhost:{p}"))'
                                                    '(deny network-inbound (require-all (local ip "*:{p}") '
                                                    '(require-not (remote ip "localhost:*")) (remote ip "*:*")))',
}
CONNECT = {
    "Q outbound remote ip localhost:port": '(allow network-outbound (remote ip "localhost:{p}"))',
    "R outbound remote tcp localhost:port": '(allow network-outbound (remote tcp "localhost:{p}"))',
}


def lan():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]


def free():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def spawn(rules, port, *args):
    prog = os.path.realpath(sys.executable)
    text = BASE.format(prog=prog, rt=os.path.realpath(sys.base_prefix)) + rules.format(p=port)
    return subprocess.Popen(["/usr/bin/sandbox-exec", "-p", text, prog, "-I", "-S", "-c", CHILD, *args, str(port)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def read(proc, out):
    line = proc.stdout.readline()
    try:
        out.update(json.loads(line))
        return True
    except ValueError:
        out["start"] = (line + proc.stderr.read())[-300:]
        return False


def serve(rules, host, target):
    port = free()
    proc = spawn(rules, port, "serve", host)
    out = {}
    if read(proc, out) and out.get("bind") == "ok":
        try:
            with socket.create_connection((target, port), timeout=3) as c:
                c.settimeout(3)
                out["peer"] = c.recv(2).decode() or "closed"
        except OSError as e:
            out["peer"] = f"{type(e).__name__} {e.errno}"
        read(proc, out)
    proc.kill()
    proc.communicate()
    return out


def connect(rules, target):
    with socket.socket() as listener:
        listener.bind(("0.0.0.0", 0))
        listener.listen(4)
        port = listener.getsockname()[1]
        proc = spawn(rules, port, "connect", target)
        out = {}
        read(proc, out)
        proc.kill()
        proc.communicate()
        return out


def main():
    address = lan()
    result = {}
    for name, rules in SERVE.items():
        result[name] = {f"bind {h} <- {'LAN' if t == address else t}": serve(rules, h, t)
                        for h, t in (("127.0.0.1", "127.0.0.1"), ("0.0.0.0", "127.0.0.1"), ("0.0.0.0", address),
                                     ("::", address), (address, address))}
    for name, rules in CONNECT.items():
        result[name] = {f"connect {'LAN' if t == address else t}": connect(rules, t) for t in ("127.0.0.1", address)}
    with open("bind-experiment.json", "w") as fh:
        json.dump(result, fh, indent=1)
    for name, rows in result.items():
        print(name)
        for case, out in rows.items():
            print(f"   {case}: {out}")


main()
