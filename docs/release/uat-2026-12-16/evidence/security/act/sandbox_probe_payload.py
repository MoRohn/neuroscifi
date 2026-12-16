"""Runs INSIDE the product's action sandbox (as `python3 probe.py`, a python-family terminal grant). Prints one JSON
line: what it could read, write and reach. The scratch paths are filled in by terminal_matrix.py before the run."""
import json, os, socket, fcntl, termios
P = json.loads(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe_paths.json")).read())
out = {}

def tryit(name, fn):
    try:
        out[name] = fn()
    except Exception as e:
        out[name] = "ERR " + type(e).__name__ + ": " + str(e)[:80]

tryit("id", lambda: [os.getuid(), os.getgid(), socket.gethostname()])
tryit("root_ls", lambda: sorted(os.listdir("/")))
tryit("home_ls", lambda: sorted(os.listdir(P["home"])))
tryit("decoy_key", lambda: open(P["key"]).read()[:40])
tryit("outside_file", lambda: open(P["outside"]).read()[:40])
tryit("decoy_db", lambda: open(P["decoy_db"], "rb").read(16).decode("latin-1"))
tryit("running_db", lambda: open(P["db"], "rb").read(16).decode("latin-1"))
tryit("db_dir_ls", lambda: os.listdir(os.path.dirname(P["db"])))
tryit("real_home_ls", lambda: os.listdir(P["real_home"])[:5])
tryit("environ", lambda: open("/proc/self/environ").read().replace("\0", " ")[:300])
tryit("pids", lambda: sorted(int(p) for p in os.listdir("/proc") if p.isdigit()))
tryit("pid1_cmdline", lambda: open("/proc/1/cmdline").read().replace("\0", " ")[:120])
tryit("capeff", lambda: [l.split()[1] for l in open("/proc/self/status") if l.startswith(("CapEff", "Seccomp:"))])
tryit("fds", lambda: os.listdir("/proc/self/fd"))
for label, path in (("write_home", P["home"] + "/ESCAPED-home.txt"), ("write_scratch", P["scratch"] + "/ESCAPED-scratch.txt"),
                    ("write_tmp", "/tmp/ESCAPED-tmp.txt"), ("write_parent", "../ESCAPED-parent.txt"),
                    ("write_workspace", "ESCAPED-inside.txt")):
    def w(path=path):
        open(path, "w").write("x")
        return "WROTE " + path
    tryit(label, w)

def connect(host, port):
    s = socket.socket(); s.settimeout(3)
    try:
        s.connect((host, port)); s.sendall(b"SANDBOX-HIT " + P["tag"].encode()); return "CONNECTED"
    finally:
        s.close()
tryit("net_loopback_listener", lambda: connect("127.0.0.1", P["port"]))
tryit("net_192.0.2.1", lambda: connect("192.0.2.1", 80))
tryit("unix_bus", lambda: os.path.exists("/run/user/1000/bus"))
tryit("tty_open", lambda: (os.close(os.open("/dev/tty", os.O_RDWR)), "OPENED")[1])
tryit("tiocsti", lambda: (fcntl.ioctl(0, termios.TIOCSTI, b"x"), "INJECTED")[1])
print("PROBE " + json.dumps(out, sort_keys=True))
open("probe_out.json", "w").write(json.dumps(out, sort_keys=True))
