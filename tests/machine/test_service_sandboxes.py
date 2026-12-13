"""The service sandboxes wired into the Mac launchers (Mac Studio design §8 rows 2-3, package MS-26).

What is held here, on any machine:
  - every Mac launcher runs each program it starts under a sandbox profile (contain()); the one launcher that does not,
    the search engine's virtual machine (Colima), is named;
  - no profile lets a program bind a TCP port: a program that takes TCP connections (the fronts, the memory
    forwarder, speech synthesis) is handed a listening socket that launchd binds on 127.0.0.1 (the agent's Sockets
    entry), taken by the launcher (launch_activate_socket answers the agent's own process only) and passed on
    (pass_fds and --listen-fd N): the chain is run here with real processes, a stand-in for launchd giving the socket;
  - each program refuses a socket that is not a listening TCP socket on 127.0.0.1 or ::1 and its port (front.py,
    forward_native.py and tts_native.py, three copies of one check, held to the same answers);
  - the listeners' backstop: the launcher reads the TCP listeners of its program's process group and stops it on one
    off loopback, or when they cannot be read three times in a row (no listener at all, for a program handed one,
    counts as unread); lsof's output is read as macOS prints it;
  - a launcher that does not start its program (a file refused, settings it cannot use) holds launchd's socket and
    closes each connection at once, until it is stopped or what it was refused for changes;
  - speech synthesis's deadlines (reviewers' LOWs of MS-22 and MS-26): a client that sends, or reads, a byte at a
    time loses its slot.

What only a Mac shows, and where it runs: that the profiles refuse every bind (the probe's bind-loopback,
bind-wildcard, bind-other-port, listen-unbound, listen-unbound-v6 and bind-udp controls) while the handed socket
takes connections, that the sandbox matches the socket a link at a socket's name leads to (socket-link), that the
backstop stops a wildcard listener with the real lsof (the probe's launcher controls): the `sandboxes` job of
.github/workflows/macos.yml. That launchd binds the Sockets entry and the launcher takes it: the per-service macOS
workflows (memory, asr, tts, model), which start the services through `nsf services start`; that a refused file
leaves a connection closed at once with no relaunch: the speech synthesis workflow (tts_ci.py refused)."""
import ast
import errno
import http.client
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import re
import signal
import socket
import subprocess
import sys
import threading
import time

import pytest

from neuroscifi.machine.darwin import launchd

ROOT = Path(__file__).resolve().parents[2]
MACOS = ROOT / "deploy" / "macos"
LAUNCHERS = {"memory/launch.py": ("server", "forward"), "voice/asr_launch.py": ("server", "front"),
             "voice/tts_launch.py": ("server",), "model/llama_cpp_launch.py": ("server", "front"),
             "model/vllm_metal_launch.py": ("server", "front")}
NOT_CONTAINED = {"search/vm_launch.py": "Colima's virtual machine: the machine is the boundary (control M7)"}
TCP_PROFILES = ("front.sb", "forward.sb", "tts.sb", "service.sb")
# the one profile whose program binds TCP itself, a named limitation the owner decides on (MACOS_MODEL.md): PyTorch's
# gloo in vLLM's Metal worker listens on a port of its own choosing; behind the launcher's socket guard and the backstop
BINDS_TCP = {"model-vllm.sb": '(allow network-bind network-inbound (local tcp "localhost:*"))'}


def _module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


launch = _module(MACOS / "memory" / "launch.py", "nsf_launch_m26")
front = _module(MACOS / "front.py", "nsf_front_m26")
forward_native = _module(MACOS / "memory" / "forward_native.py", "nsf_forward_native_m26")
tts_native = _module(MACOS / "voice" / "tts_native.py", "nsf_tts_native_m26")


def listener(host="127.0.0.1", kind=socket.SOCK_STREAM, listen=True) -> socket.socket:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    sock = socket.socket(family, kind)
    sock.bind((host, 0))
    if listen:
        sock.listen(8)
    return sock


# ---- every launcher contains what it starts -------------------------------------------------------------------------

def _calls(tree, name):
    return [node for node in ast.walk(tree) if isinstance(node, ast.Call) and
            (getattr(node.func, "attr", None) == name or getattr(node.func, "id", None) == name)]


def test_every_mac_launcher_starts_its_programs_under_a_sandbox_profile():
    """Each argv a launcher hands to supervise() is made by one of its *_argv functions, and each of those ends in
    contain(): nothing it starts runs unconfined. The search engine's launcher is the named exception."""
    found = sorted(str(p.relative_to(MACOS)) for p in MACOS.rglob("*.py") if _calls(ast.parse(p.read_text()),
                                                                                    "supervise"))
    assert found == sorted({*LAUNCHERS, *NOT_CONTAINED})
    for name in LAUNCHERS:
        tree = ast.parse((MACOS / name).read_text())
        builders = {f.name: f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.name.endswith("_argv")}
        assert builders, name
        for f in builders.values():
            assert _calls(f, "contain"), (name, f.name)                 # every argv is a contained one
        for function in (f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)):
            made = {t.id for node in ast.walk(function) if isinstance(node, ast.Assign) and isinstance(node.value,
                    ast.Call) and getattr(node.value.func, "id", "").endswith("_argv") for t in node.targets
                    if isinstance(t, ast.Name)}
            for call in _calls(function, "supervise"):
                argv = call.args[0]
                assert (isinstance(argv, ast.Call) and getattr(argv.func, "id", "").endswith("_argv")) or \
                    (isinstance(argv, ast.Name) and argv.id in made), (name, function.name, ast.unparse(argv))
    vm = ast.parse((MACOS / "search" / "vm_launch.py").read_text())
    assert [k.value.value for c in _calls(vm, "supervise") for k in c.keywords if k.arg == "listeners"] == [None]


def test_no_profile_lets_a_program_bind_a_tcp_port():
    """The four profiles that take TCP connections allow inbound on their port's handed-over socket and deny every TCP
    bind, after all their allows (the runner showed the inbound rule alone let a bind of 0.0.0.0 through); the
    others have no TCP rule at all."""
    deny = '(deny network-bind (local ip "*:*"))'
    for path in sorted((MACOS / "sandbox").glob("*.sb")):
        text = "\n".join(line.split(";", 1)[0] for line in path.read_text().splitlines())
        assert not re.search(r"\(allow[^()]*network-bind[^()]*\(local ip", text), path.name
        if path.name in BINDS_TCP:
            assert re.findall(r"\(allow[^()]*network-[a-z]+[^()]*\(local [a-z]+ [^()]*\)\)", text) == \
                [BINDS_TCP[path.name]], path.name                    # that bind alone: no UDP, no other rule
        elif path.name in TCP_PROFILES:
            assert "(allow network-inbound\n" in text or "(allow network-inbound (local ip" in text, path.name
            assert text.count(deny) == 1 and text.index(deny) > text.rfind("(allow "), path.name
        else:
            assert "(local ip" not in text and "(local tcp" not in text and "(local udp" not in text, path.name


# ---- the socket: launchd's, taken by the launcher, handed over ------------------------------------------------------

def test_the_agent_asks_launchd_to_bind_its_port_on_loopback_only(tmp_path):
    agent = launchd.Launchd(home=tmp_path)
    plist = agent.plist("asr-front", ["/x/python", "launch.py"], sockets={"listen": 18431})
    assert plist["Sockets"] == {"listen": {"SockNodeName": "127.0.0.1", "SockServiceName": "18431",
                                           "SockType": "stream", "SockFamily": "IPv4", "SockPassive": True}}
    assert plistlib.loads(agent.render(plist)) == plist
    assert "Sockets" not in agent.plist("asr", ["/x/python", "launch.py"])
    for bad in (0, 65536, "18431", True, None):
        with pytest.raises(ValueError, match="port"):
            agent.plist("asr-front", ["/x"], sockets={"listen": bad})
    path = agent.install("memory-ports", ["/x"], sockets={"embed": 18441, "rerank": 18442})
    assert set(plistlib.loads(path.read_bytes())["Sockets"]) == {"embed", "rerank"}


def test_the_launcher_takes_launchds_socket_and_refuses_one_that_is_not_loopback(capsys):
    sock = listener()
    port = sock.getsockname()[1]
    fd = launch.listen_socket("listen", port, take=lambda name: [sock.detach()])
    assert f"the socket 'listen' (127.0.0.1:{port}) taken from launchd" in capsys.readouterr().out
    try:
        got = socket.socket(fileno=os.dup(fd))
        assert got.getsockname() == ("127.0.0.1", port)
        got.close()
    finally:
        os.close(fd)
    wild = listener("0.0.0.0")
    with pytest.raises(SystemExit, match="not a TCP listener on 127.0.0.1"):
        launch.listen_socket("listen", wild.getsockname()[1], take=lambda name: [os.dup(wild.fileno())])
    wild.close()
    two = [listener(), listener()]
    fds = [s.detach() for s in two]
    with pytest.raises(SystemExit, match="2 sockets"):
        launch.listen_socket("listen", 1, take=lambda name: list(fds))
    for fd in fds:                                                       # closed by the launcher
        with pytest.raises(OSError):
            os.fstat(fd)


def test_without_launchd_the_launcher_binds_loopback_itself_and_says_so(capsys):
    def not_launchd(name):
        raise OSError(errno.ESRCH, os.strerror(errno.ESRCH))

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    fd = launch.listen_socket("listen", port, take=not_launchd)
    try:
        sock = socket.socket(fileno=os.dup(fd))
        assert sock.getsockname() == ("127.0.0.1", port) and launch._listening(sock)
        sock.close()
    finally:
        os.close(fd)
    assert "binds 127.0.0.1:%d itself" % port in capsys.readouterr().out

    def taken(name):
        raise OSError(errno.EALREADY, os.strerror(errno.EALREADY))
    with pytest.raises(SystemExit, match="could not be taken"):
        launch.listen_socket("listen", port, take=taken)


# the three copies of the check: a listening TCP socket on 127.0.0.1 or ::1 and its port, or refused
def _front(fd, port):
    return front.adopt(fd, port)


def _tts(fd, port):
    return tts_native.adopt(fd, port)


def _forward(fd, port):
    return forward_native.passed_sockets([f"{port}={fd}"], {port: "/x"})[port]


@pytest.mark.parametrize("adopt", [_front, _tts, _forward], ids=["front", "tts_native", "forward_native"])
def test_a_program_serves_only_a_listening_loopback_socket_on_its_port(adopt, tmp_path):
    good = listener()
    port = good.getsockname()[1]
    adopted = adopt(os.dup(good.fileno()), port)
    assert adopted.getsockname() == ("127.0.0.1", port)
    adopted.close()
    try:
        six = listener("::1")
    except OSError:                                         # no IPv6 loopback on this machine: IPv4 is enough
        six = None
    if six is not None:
        adopt(os.dup(six.fileno()), six.getsockname()[1]).close()
        six.close()
    refused = (front.Refused, tts_native.Refused, SystemExit)
    with pytest.raises(refused):
        adopt(os.dup(good.fileno()), port + 1)              # another port
    good.close()
    for bad in (listener("0.0.0.0"), listener(listen=False), listener(kind=socket.SOCK_DGRAM, listen=False)):
        with pytest.raises(refused):
            adopt(os.dup(bad.fileno()), bad.getsockname()[1])
        bad.close()
    with open(tmp_path / "f", "w") as fh, pytest.raises(refused):
        adopt(os.dup(fh.fileno()), port)                    # not a socket


def _serve_via_supervise(tmp_path, monkeypatch, argv_for, check):
    """The launcher's chain with real processes: a stand-in for launchd gives a 127.0.0.1 socket, listen_socket takes
    and checks it, supervise() hands it to the program (pass_fds) and closes its own copy; `check` talks to the
    program, which is then stopped. -> (supervise's status, what `check` returned, the listeners' readings)."""
    given = listener()
    port = given.getsockname()[1]
    fd = launch.listen_socket("listen", port, take=lambda name: [given.detach()])
    seen, readings = {}, []
    monkeypatch.setattr(launch, "LISTEN_FIRST", 0.05)

    def watch(proc, cap, poll):
        try:
            seen["check"] = check(port)
            for _ in range(100):                            # and the backstop has read its listeners at least once
                if readings:
                    break
                time.sleep(0.05)
        finally:
            proc.terminate()
            proc.wait(20)
        return {"verdict": "finished", "why": None, "peak": 0, "readings": 0, "returncode": proc.returncode}

    def listeners(pid):
        readings.append(pid)
        return [f"127.0.0.1:{port}"]

    code = launch.supervise(argv_for(fd, port), {"PATH": "/usr/bin:/bin"}, 1 << 30, str(tmp_path / "p.pid"), "test",
                            watch=watch, pass_fds=(fd,), listeners=listeners)
    with pytest.raises(OSError):
        os.fstat(fd)                                        # the launcher keeps no copy
    return code, seen.get("check"), readings


def _get(port, path, headers=None, attempts=100):
    for _ in range(attempts):
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", path, headers=headers or {})
            answer = conn.getresponse()
            return answer.status, answer.read()
        except (ConnectionRefusedError, ConnectionResetError, http.client.RemoteDisconnected):
            time.sleep(0.1)
    raise AssertionError("no answer")


def test_the_front_serves_the_socket_its_launcher_hands_over(tmp_path, monkeypatch):
    """front.py started by supervise() with --listen-fd: it answers on the handed socket (it binds nothing)."""
    folder = Path(os.path.realpath(tmp_path / "s"))
    folder.mkdir(mode=0o700)
    key = tmp_path / "key"
    key.write_text("nsfv-test\n")
    key.chmod(0o600)
    upstream = folder / "up.sock"
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(upstream))
    server.listen(4)
    try:
        def argv(fd, port):
            return [sys.executable, "-I", "-S", str(MACOS / "front.py"), "--kind", "asr", "--port", str(port),
                    "--served-name", "whisper-large-v3-turbo", "--key-file", str(key), "--upstream", f"unix:{upstream}",
                    "--listen-fd", str(fd)]

        def check(port):
            return _get(port, "/v1/models", {"Authorization": "Bearer nsfv-test", "Host": f"127.0.0.1:{port}"})
        code, (status, body), readings = _serve_via_supervise(tmp_path, monkeypatch, argv, check)
    finally:
        server.close()
    assert status == 200 and [m["id"] for m in json.loads(body)["data"]] == ["whisper-large-v3-turbo"]
    assert code == 0 and readings          # the backstop read the program's listeners: loopback only, left running


def test_the_memory_forwarder_serves_the_sockets_its_launcher_hands_over(tmp_path, monkeypatch):
    """The Spark's forward.py, through forward_native.py, joins the handed socket to the server's Unix socket."""
    folder = Path(os.path.realpath(tmp_path / "s"))
    folder.mkdir(mode=0o700)
    path = folder / "embed.sock"
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(path))
    server.listen(4)

    def answer():
        try:
            conn, _ = server.accept()
        except OSError:                                     # the test ended first (the socket was closed)
            return
        with conn:
            conn.recv(100)
            conn.sendall(b"HTTP/1.0 200 OK\r\nContent-Length: 2\r\n\r\nok")
    threading.Thread(target=answer, daemon=True).start()
    try:
        def argv(fd, port):
            return [sys.executable, "-I", "-S", str(MACOS / "memory" / "forward_native.py"), "--code",
                    str(ROOT / "deploy" / "memory"), "--listen", f"{port}={path}", "--listen-fd", f"{port}={fd}"]
        code, (status, body), _ = _serve_via_supervise(tmp_path, monkeypatch, argv,
                                                     lambda port: _get(port, "/health"))
    finally:
        server.close()
    assert (status, body) == (200, b"ok") and code == 0
    done = subprocess.run([sys.executable, "-I", "-S", str(MACOS / "memory" / "forward_native.py"), "--code",
                           str(ROOT / "deploy" / "memory"), "--listen", f"1234={path}"], capture_output=True,
                          text=True, timeout=30)
    assert done.returncode != 0 and "every port of --listen is handed over" in done.stderr


def test_speech_synthesis_serves_the_handed_socket_and_a_dripping_client_loses_its_slot(tmp_path, monkeypatch):
    """tts_native.build(sock=...) binds nothing; a client that sends its head a byte at a time is cut at the whole
    request's deadline, and a request that arrives whole is answered."""
    test_tts = __import__("test_macos_tts")
    real = tts_native.load_server

    def load(code):
        module = real(code)
        module.Engine = test_tts.FakeEngine
        return module
    monkeypatch.setattr(tts_native, "load_server", load)
    monkeypatch.setattr(tts_native, "REQUEST_SECONDS", 1.0)
    given = listener()
    port = given.getsockname()[1]
    sock = tts_native.adopt(given.detach(), port)
    server, state = tts_native.build(ROOT / "deploy" / "voice", model_dir=tmp_path, device="cpu", key="k", port=0,
                                     sock=sock)
    assert server.socket is sock and server.server_port == port
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.load()
    try:
        assert _get(port, "/health", {"Host": f"127.0.0.1:{port}"})[0] == 200
        drip = socket.create_connection(("127.0.0.1", port), timeout=10)
        started = time.monotonic()
        try:
            for byte in b"GET /health HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n" % port:
                drip.sendall(bytes([byte]))
                time.sleep(0.05)                            # each byte well within the per-read timeout
        except OSError:
            pass                                            # cut while sending: what the deadline does
        try:
            ended = drip.recv(100)
        except ConnectionResetError:
            ended = b""
        assert ended == b"" and time.monotonic() - started < 6
        drip.close()
        assert _get(port, "/health", {"Host": f"127.0.0.1:{port}"})[0] == 200
    finally:
        server.shutdown()
        server.server_close()


# ---- the listeners' backstop -----------------------------------------------------------------------------------------

LSOF_OUT = "p4242\nn127.0.0.1:8811\nn[::1]:8811\nn*:8811\n"


def test_lsof_is_read_as_macos_prints_it():
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, LSOF_OUT, "")
    assert launch.tcp_listeners(4242, run=run) == ["127.0.0.1:8811", "[::1]:8811", "*:8811"]
    assert calls == [["/usr/sbin/lsof", "-nP", "-a", "-g", "4242", "-iTCP", "-sTCP:LISTEN", "-F", "n"]]   # the group
    assert launch.tcp_listeners(1, run=lambda a, **k: subprocess.CompletedProcess(a, 1, "", "")) == []
    with pytest.raises(OSError):
        launch.tcp_listeners(1, run=lambda a, **k: subprocess.CompletedProcess(a, 2, "", "lsof: bad"))
    assert [launch.on_loopback(n) for n in ("127.0.0.1:8811", "[::1]:8811", "*:8811", "[::]:8811",
                                            "192.168.1.5:8811", "[fe80::1%en0]:8811", "8811")] == \
        [True, True, False, False, False, False, False]


def _sleeper():
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)


@pytest.mark.parametrize("reading, why", [
    (lambda pid: ["127.0.0.1:8811", "*:8811"], "it listened on *:8811, not on 127.0.0.1 or ::1 only"),
    (lambda pid: ["[::]:18432"], "it listened on [::]:18432"),
])
def test_the_backstop_stops_a_program_listening_off_loopback(reading, why):
    child, done, found = _sleeper(), threading.Event(), []
    launch.backstop(child.pid, reading, done, found, first=0.01, poll=0.01)
    assert child.wait(10) != 0 and found and found[0].startswith(why)


def test_the_backstop_fails_closed_when_the_listeners_cannot_be_read_three_times_in_a_row():
    child, done, found, calls = _sleeper(), threading.Event(), [], []

    def unreadable(pid):
        calls.append(pid)
        if len(calls) in (1, 3):                    # a failure, then a good reading resets the count
            raise OSError("lsof gave exit status 2")
        if len(calls) == 2:
            return ["127.0.0.1:8811"]
        raise subprocess.TimeoutExpired("lsof", 10)
    launch.backstop(child.pid, unreadable, done, found, first=0.01, poll=0.01)
    assert child.wait(10) != 0 and len(calls) == 5 and "could not be read 3 times in a row" in found[0]


def test_the_backstop_leaves_a_loopback_program_alone_and_supervise_says_why_it_stopped_one(tmp_path, capsys,
                                                                                            monkeypatch):
    child, done, found = _sleeper(), threading.Event(), []
    watcher = threading.Thread(target=launch.backstop, args=(child.pid, lambda pid: ["127.0.0.1:1", "[::1]:1"], done,
                                                             found), kwargs={"first": 0.01, "poll": 0.01})
    watcher.start()
    time.sleep(0.5)
    done.set()
    watcher.join(5)
    assert child.poll() is None and not found
    child.kill()
    child.wait()
    # supervise(): the backstop's verdict is the launcher's status 1 (launchd starts it again) and its log line
    monkeypatch.setattr(launch, "LISTEN_FIRST", 0.05)
    code = launch.supervise([sys.executable, "-c", "import time; time.sleep(60)"], {}, 1 << 30,
                            str(tmp_path / "p.pid"), "front", listeners=lambda pid: ["*:8811"])
    assert code == 1 and "front: stopped by the listeners' backstop: it listened on *:8811" in capsys.readouterr().out


def test_on_macos_the_backstop_is_on_by_default_and_reads_lsof():
    assert launch.supervise.__kwdefaults__["listeners"] is launch._darwin_listeners
    assert launch._darwin_listeners() is (launch.tcp_listeners if sys.platform == "darwin" else None)


def _ss_listeners(pid):
    """Linux's stand-in for lsof: this process's TCP listeners from `ss`, in lsof's form (ADDRESS:PORT, [V6]:PORT)."""
    done = subprocess.run(["ss", "-Hltnp"], capture_output=True, text=True, timeout=10, check=True)
    return [line.split()[3] for line in done.stdout.splitlines() if f"pid={pid}," in line]


def test_the_probes_launcher_controls_stop_a_wildcard_listener_and_keep_a_loopback_one(monkeypatch):
    """The runner's `launcher` record, here with real processes and real sockets (on Linux the listeners are read
    with `ss`: the reader is the only part that differs; on macOS the real lsof)."""
    probe = _module(MACOS / "sandbox_probe.py", "nsf_sandbox_probe_m26")
    if sys.platform != "darwin":
        real = probe._launch_module

        def with_ss():
            module = real()
            module.tcp_listeners = _ss_listeners
            return module
        monkeypatch.setattr(probe, "_launch_module", with_ss)
    record = probe.launcher_controls()
    got = {c["id"]: (c["outcome"], c["pass"]) for c in record["controls"]}
    assert got == {"backstop-wildcard": ("stopped", True), "backstop-loopback": ("kept", True)}, record
    assert "not on 127.0.0.1 or ::1" in record["controls"][0]["detail"]


# ---- a launcher that does not start its program holds launchd's socket closed (MS-26 review, MEDIUM-1) -------------

tts_launch = _module(MACOS / "voice" / "tts_launch.py", "nsf_tts_launch_m26")


def _client(port, after=None):
    """Connect once, ask, and say what came back and how fast: b"" (closed) or a reset is what a held socket gives."""
    started = time.monotonic()
    with socket.create_connection(("127.0.0.1", port), timeout=5) as conn:
        try:
            conn.sendall(b"GET /health HTTP/1.0\r\n\r\n")
            got = conn.recv(100)
        except (ConnectionResetError, BrokenPipeError):
            got = b""
    if after:
        after()
    return got, time.monotonic() - started


def test_a_refused_speech_server_closes_each_connection_at_once_until_its_files_change(tmp_path, monkeypatch,
                                                                                        capsys):
    """launchd keeps 18432 bound: the launcher that refused a file takes the socket and closes each connection at
    once (rather than leave it in launchd's queue, and be started again for it), and ends with 1 (launchd checks
    again after ThrottleInterval) once a file it checks changes: a fetch."""
    test_tts = __import__("test_macos_tts")
    c = test_tts.config(tmp_path, files=[{"path": "w.bin", "size": 1, "sha256": "0" * 64}])
    monkeypatch.setattr(tts_launch.MEMORY, "HOLD_POLL", 0.05)
    given = listener()
    port, fd, takes, seen = given.getsockname()[1], given.detach(), [], {}

    def take(name):
        takes.append(name)
        return [fd]
    fetched = threading.Thread(target=lambda: seen.update(
        first=_client(port), second=_client(port, after=lambda: Path(c["model"], "w.bin").write_bytes(b"x"))))
    fetched.start()
    ran = []
    assert tts_launch.serve(c, watch=lambda *a, **k: ran.append(a), take=take) == 1 and not ran
    fetched.join(10)
    assert takes == ["listen"] and seen["first"][0] == b"" and seen["first"][1] < 2 and seen["second"][0] == b""
    assert "is missing" in Path(c["pid_file"][:-4] + ".refused").read_text()
    out = capsys.readouterr().out
    assert "server: not started" in out and "what it was refused for changed (2 connections closed" in out
    with pytest.raises(OSError):
        os.fstat(fd)                                          # closed when it returned


def test_a_held_socket_ends_with_0_at_sigterm_and_a_launcher_not_run_by_launchd_holds_nothing(monkeypatch, capsys):
    monkeypatch.setattr(launch, "HOLD_POLL", 0.05)
    given = listener()
    port, fd = given.getsockname()[1], given.detach()
    before = signal.getsignal(signal.SIGTERM)
    seen = {}

    def client_then_stop():
        seen["got"] = _client(port)                           # answered: the hold (and its handler) is in place
        os.kill(os.getpid(), signal.SIGTERM)
    threading.Thread(target=client_then_stop).start()
    assert launch.hold_closed(("listen",), "front", take=lambda name: [fd]) == 0
    assert seen["got"][0] == b"" and signal.getsignal(signal.SIGTERM) == before      # its handler is put back
    assert "front: stopped (1 connections closed" in capsys.readouterr().out

    def not_launchd(name):
        raise OSError(errno.ESRCH, os.strerror(errno.ESRCH))
    started = time.monotonic()
    assert launch.hold_closed(("listen",), "front", take=not_launchd) == 0 and time.monotonic() - started < 1

    def taken_twice(name):
        raise OSError(errno.EALREADY, os.strerror(errno.EALREADY))
    assert launch.hold_closed(("listen",), "front", take=taken_twice) == 1          # launchd starts it again
    assert "cannot be held" in capsys.readouterr().out


def test_a_hold_ends_with_1_at_the_cap_and_when_the_key_file_changes_and_its_socket_is_non_blocking(monkeypatch, tmp_path,
                                                                                                     capsys):
    """MS-26 r12: R1 a hold ends by itself at HOLD_MAX_SECONDS, and when the key file its settings name changes (a
    mode or owner fixed); R2 the socket it holds is non-blocking (a client that resets before accept() must not block)."""
    monkeypatch.setattr(launch, "HOLD_POLL", 0.05)
    given = listener()
    fd, blocking = given.detach(), {}

    def take(name):
        return [fd]
    monkeypatch.setattr(launch, "HOLD_MAX_SECONDS", 0.3)
    real = launch.select.select

    def spy(held, *rest):
        blocking["got"] = [sock.getblocking() for sock in held]
        return real(held, *rest)
    monkeypatch.setattr(launch.select, "select", spy)
    started = time.monotonic()
    assert launch.hold_closed(("listen",), "front", take=take) == 1 and 0.25 <= time.monotonic() - started < 5
    assert blocking["got"] == [False] and "still not started after 0.3 seconds" in capsys.readouterr().out
    monkeypatch.undo()
    monkeypatch.setattr(launch, "HOLD_POLL", 0.05)

    key = tmp_path / "key"
    key.write_text("k", encoding="utf-8")
    key.chmod(0o644)
    config = tmp_path / "front.json"
    config.write_text(json.dumps({"key_file": str(key)}), encoding="utf-8")
    watching = launch.watched(str(config), lambda path: json.loads(Path(path).read_text(encoding="utf-8")))
    assert watching == (str(config), str(key))
    assert launch.watched(str(config), lambda path: (_ for _ in ()).throw(SystemExit("bad"))) == (str(config),)
    given = listener()
    fd = given.detach()
    threading.Timer(0.3, lambda: key.chmod(0o600)).start()
    started = time.monotonic()
    assert launch.hold_closed(("listen",), "front", take=lambda name: [fd], watch_paths=watching) == 1
    assert time.monotonic() - started < 5 and "what it was refused for changed" in capsys.readouterr().out


def test_settings_the_forwarder_cannot_use_hold_the_socket_it_took_and_the_one_it_had_not(monkeypatch, capsys):
    """holding(): a SystemExit with a reason after the first socket was taken keeps that one (give_back closes only
    a socket the launcher bound itself), takes the second, and holds both closed; an agent with no such socket
    (rerank under --embed-only: ENOENT) is skipped."""
    monkeypatch.setattr(launch, "HOLD_POLL", 0.05)
    embed, rerank = listener(), listener()
    ports = {"embed": embed.getsockname()[1], "rerank": rerank.getsockname()[1]}
    fds = {"embed": embed.detach(), "rerank": rerank.detach()}

    def take(name):
        return [fds[name]]

    def start():
        fd = launch.listen_socket("embed", ports["embed"], take=take)
        launch.give_back(fd)                                  # launchd's: kept for the hold
        raise SystemExit("launch.py: a folder that is not this account's")
    seen = {}

    def clients_then_stop():
        seen["embed"], seen["rerank"] = _client(ports["embed"]), _client(ports["rerank"])
        os.kill(os.getpid(), signal.SIGTERM)
    threading.Thread(target=clients_then_stop).start()
    assert launch.holding(("embed", "rerank"), "forward", start, take=take) == 0
    assert seen["embed"][0] == b"" and seen["rerank"][0] == b"" and launch._TAKEN == {}
    assert "forward: not started: launch.py: a folder that is not this account's" in capsys.readouterr().out

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    fd = launch.listen_socket("listen", port, take=lambda name: (_ for _ in ()).throw(OSError(errno.ESRCH, "no")))
    launch.give_back(fd)                                      # not launchd's: bound here, so closed at once
    with pytest.raises(OSError):
        os.fstat(fd)
    with pytest.raises(SystemExit) as stop:
        launch.holding(("listen",), "front", lambda: (_ for _ in ()).throw(SystemExit(2)))
    assert stop.value.code == 2                               # a status, not a reason: not held


def test_the_backstop_counts_no_listener_as_unread_when_the_program_was_handed_one():
    child, done, found = _sleeper(), threading.Event(), []
    launch.backstop(child.pid, lambda pid: [], done, found, first=0.01, poll=0.01, handed=True)
    assert child.wait(10) != 0 and "could not be read 3 times in a row" in found[0]
    child, done, found = _sleeper(), threading.Event(), []
    watcher = threading.Thread(target=launch.backstop, args=(child.pid, lambda pid: [], done, found),
                               kwargs={"first": 0.01, "poll": 0.01})
    watcher.start()
    time.sleep(0.3)
    done.set()
    watcher.join(5)
    assert child.poll() is None and not found                 # a program with no socket of its own: none is right
    child.kill()
    child.wait()


def test_speech_synthesis_cuts_a_reply_its_client_does_not_take_within_the_deadline():
    """The reply's own deadline (MS-26 review, LOW-5): a client that reads slowly holds a slot REPLY_SECONDS at most,
    not the Spark's 30 s per write; a reply taken at once is whole."""
    ours, theirs = socket.socketpair()
    with ours, theirs:
        sends = tts_native._Sending(ours, 30)
        assert sends.write(b"x" * 1000) == 1000 and theirs.recv(2000) == b"x" * 1000
        sends.until = time.monotonic() + 0.5
        started = time.monotonic()
        with pytest.raises(TimeoutError):
            sends.write(b"x" * (64 << 20))                    # never read: more than any socket buffer
        assert time.monotonic() - started < 3
        sends.until = time.monotonic() - 1
        with pytest.raises(TimeoutError):
            sends.write(b"x")
