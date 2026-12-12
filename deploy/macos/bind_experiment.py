"""TEMPORARY experiment (removed once read): which sandbox rule lets a child bind 127.0.0.1 but not 0.0.0.0 or ::,
and whether an inbound rule on the remote address keeps a wildcard-bound server from taking a LAN connection."""
import json
import os
import socket
import subprocess
import sys

CHILD = r"""
import json, socket, sys
host, port, mode = sys.argv[1], int(sys.argv[2]), sys.argv[3]
fam = socket.AF_INET6 if ":" in host else socket.AF_INET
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
VARIANTS = {
    "A ip localhost": '(allow network-bind network-inbound (local ip "localhost:{p}"))',
    "B ip4 localhost": '(allow network-bind network-inbound (local ip4 "localhost:{p}"))',
    "C tcp localhost": '(allow network-bind network-inbound (local tcp "localhost:{p}"))',
    "K bind localhost, inbound remote localhost only": '(allow network-bind (local ip "localhost:{p}"))'
                                  '(allow network-inbound (remote ip "localhost:*"))',
    "L bind *, inbound local localhost": '(allow network-bind (local ip "*:{p}"))'
                                  '(allow network-inbound (local ip "localhost:{p}"))',
    "F inbound remote localhost": '(allow network-bind (local ip "localhost:{p}"))'
                                  '(allow network-inbound (require-all (local ip "localhost:{p}") (remote ip "localhost:*")))',
    "G allow then deny *": '(allow network-bind network-inbound (local ip "localhost:{p}"))(deny network-bind (local ip "*:{p}"))',
    "H deny * then allow": '(deny network-bind (local ip "*:{p}"))(allow network-bind network-inbound (local ip "localhost:{p}"))',
    "I inbound remote only": '(allow network-bind)(allow network-inbound (remote ip "localhost:*"))',
    "J network* localhost": '(allow network* (local ip "localhost:{p}"))',
}


def lan():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]


def free():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def one(profile, host, target):
    port = free()
    prog = os.path.realpath(sys.executable)
    text = BASE.format(prog=prog, rt=os.path.realpath(sys.base_prefix)) + profile.format(p=port)
    proc = subprocess.Popen(["/usr/bin/sandbox-exec", "-p", text, prog, "-I", "-S", "-c", CHILD, host, str(port), "x"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out = {}
    first = proc.stdout.readline()
    try:
        out.update(json.loads(first))
    except ValueError:
        out["start"] = (first + proc.stderr.read())[-300:]
    if out.get("bind") == "ok":
        try:
            with socket.create_connection((target, port), timeout=3) as c:
                c.settimeout(3)
                out["peer"] = c.recv(2).decode() or "closed"
        except OSError as e:
            out["peer"] = f"{type(e).__name__} {e.errno}"
        line = proc.stdout.readline()
        try:
            out.update(json.loads(line))
        except ValueError:
            pass
    proc.kill()
    proc.communicate()
    return out


def main():
    address = lan()
    cases = [("127.0.0.1", "127.0.0.1"), ("::1", "::1"), ("0.0.0.0", "127.0.0.1"), ("0.0.0.0", address),
             ("::", "::1"), ("::", address), (address, address)]
    result = {"lan": "found", "variants": {}}
    for name, profile in VARIANTS.items():
        result["variants"][name] = {f"bind {h} <- {'LAN' if t == address else t}": one(profile, h, t) for h, t in cases}
    with open("bind-experiment.json", "w") as fh:
        json.dump(result, fh, indent=1)
    for name, rows in result["variants"].items():
        print(name)
        for case, out in rows.items():
            print(f"   {case}: {out}")


main()
