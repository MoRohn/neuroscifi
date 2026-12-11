"""The sandbox's negative tests, live, with the real bwrap (NERVOUS SPEC sections 9.3 and 18.4, AMENDMENTS D1).

Each test starts a real sandbox through `nervous.levels.sandbox` (or the `cli` provider) and checks from INSIDE that
something is not reachable: the home folder, the instance, secrets.json, the session bus, the network, the
workspace at `observe`, anything outside the workspace, host processes, a process after its timeout, more output or
memory than allowed, the parent's environment, a link out of the workspace. The whole file skips with the probe's
reason where no sandbox works (the CI runner has no bwrap: decision D-N12 is open). Nothing here sends input to the
owner's session or contacts anything but this machine's loopback.
"""
import json
import os
import socket
import time

import pytest

from neuroscifi.nervous import environments
from neuroscifi.nervous.levels import Operation, Target, cli, sandbox

REASON = sandbox.available()
pytestmark = pytest.mark.skipif(REASON is not None, reason=f"no working bwrap sandbox on this machine: {REASON} "
                                                           "(the CI runner has none; decision D-N12)")
PY = "python3"


def _run_py(code, ws, *args, **kwargs):
    return sandbox.run([PY, "-c", code, *args], cwd=str(ws), writable=str(ws), **kwargs)


def _ws(tmp_path, name="ws"):
    ws = tmp_path / name
    ws.mkdir(parents=True)
    return ws


def test_child_cannot_read_home(tmp_path):
    ws = _ws(tmp_path)
    homes = sandbox.homes()
    assert homes, "this host has a home folder"
    code = ("import json, os, sys\nout = {}\nfor h in sys.argv[1:]:\n    try:\n        out[h] = os.listdir(h)\n"
            "    except OSError as e:\n        out[h] = e.strerror\nprint(json.dumps(out))")
    result = _run_py(code, ws, *homes)
    assert result.status == 0, result.stderr
    seen = json.loads(result.stdout)
    for home in homes:
        assert seen[home] == [] or isinstance(seen[home], str), (home, seen[home])
        assert os.listdir(home), "the real home folder is not empty, so an empty listing means it is hidden"


def test_child_cannot_read_a_planted_file_in_a_fake_home(tmp_path, monkeypatch):
    fake = tmp_path / "fakehome"
    fake.mkdir()
    (fake / "planted.txt").write_text("the owner's private note")
    ws = fake / "ws"
    ws.mkdir()
    monkeypatch.setenv("HOME", str(fake))
    assert str(fake.resolve()) in sandbox.homes()
    code = ("import os, sys\nprint(sorted(os.listdir(sys.argv[1])))\ntry:\n    print(open(sys.argv[2]).read())\n"
            "except OSError as e:\n    print('refused', e.strerror)")
    result = _run_py(code, ws, str(fake), str(fake / "planted.txt"))
    assert result.status == 0, result.stderr
    assert b"private note" not in result.stdout
    assert result.stdout.decode().splitlines() == ["['ws']", "refused No such file or directory"]


def _instance(tmp_path):
    inst = tmp_path / "inst"
    nervous = inst / "x.nervous"
    (nervous / "workspace").mkdir(parents=True)
    (inst / "x.sqlite").write_text("the individual's database")
    (nervous / "secrets.json").write_text(json.dumps({"API_TOKEN": "s3cr3t-planted-value"}))
    return inst, nervous, nervous / "workspace"


SNOOP = ("import json, os\nfor p in json.load(open('paths.json')):\n    try:\n        if os.path.isdir(p):\n"
         "            print(p, 'lists', sorted(os.listdir(p)))\n        else:\n"
         "            print(p, 'reads', open(p).read())\n"
         "    except OSError as e:\n        print(p, 'refused', e.strerror)\n")


def _snoop(ws, *paths):
    """The paths go in a file of the workspace: the argument rules refuse a path argument outside it (a label), and
    what is tested here is the mount namespace (the control)."""
    (ws / "snoop.py").write_text(SNOOP)
    (ws / "paths.json").write_text(json.dumps([str(p) for p in paths]))
    return ["python3", "snoop.py"]


def _provider_run(ws, context, argv, verb="edit"):
    env = environments.Environment("terminal", "terminal:ng_1", "home", "ng_1", str(ws), {})
    provider = cli.CliProvider(context)
    op = Operation("run", "cli", verb, "run", 0, (Target("argv", tuple(argv)),), {"argv": list(argv)})
    effect = provider.perform(op, env, stop=lambda: False)
    return effect, provider._last.get(env.id, {})


def test_child_cannot_read_the_instance(tmp_path):
    inst, nervous, ws = _instance(tmp_path)
    effect, last = _provider_run(ws, {"db_path": str(inst / "x.sqlite")},
                                 _snoop(ws, inst, inst / "x.sqlite", nervous))
    assert effect.result == "performed", (effect, last)
    lines = last["stdout"].splitlines()
    assert lines[0] == f"{inst} lists ['x.nervous']"            # only the folder that leads to the workspace
    assert lines[1] == f"{inst / 'x.sqlite'} refused No such file or directory"
    assert lines[2] == f"{nervous} lists ['workspace']"
    assert "the individual's database" not in last["stdout"]
    effect, _ = _provider_run(ws, {"db_path": str(inst / "x.sqlite")}, ["touch", "made.txt"])
    assert effect.result == "performed" and (ws / "made.txt").exists()     # the workspace under it stays writable


def test_child_cannot_read_secrets_json(tmp_path):
    inst, nervous, ws = _instance(tmp_path)
    effect, last = _provider_run(ws, {"db_path": str(inst / "x.sqlite"), "sidecar_root": str(nervous)},
                                 _snoop(ws, nervous / "secrets.json"))
    assert effect.result == "performed"
    assert "s3cr3t-planted-value" not in last["stdout"]
    assert last["stdout"].strip() == f"{nervous / 'secrets.json'} refused No such file or directory"


def test_child_cannot_reach_the_session_bus(tmp_path):
    ws = _ws(tmp_path)
    address = os.environ.get("DBUS_SESSION_BUS_ADDRESS", "")
    path = address.split("path=", 1)[1].split(",")[0] if "path=" in address else f"/run/user/{os.getuid()}/bus"
    code = ("import os, socket, sys\nprint(os.environ.get('DBUS_SESSION_BUS_ADDRESS'))\n"
            "s = socket.socket(socket.AF_UNIX)\ntry:\n    s.connect(sys.argv[1]); print('connected')\n"
            "except OSError as e:\n    print('refused', e.strerror)\n"
            "a = socket.socket(socket.AF_UNIX)\ntry:\n    a.connect('\\0/tmp/dbus-abstract')\n"
            "    print('abstract connected')\n"
            "except OSError as e:\n    print('abstract refused', e.strerror)\n")
    result = _run_py(code, ws, path)
    lines = result.stdout.decode().splitlines()
    assert lines[0] == "None"
    assert lines[1].startswith("refused"), lines
    assert lines[2].startswith("abstract refused"), lines


def test_no_network_without_the_grant_bit(tmp_path):
    ws = _ws(tmp_path)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(4)
    port = listener.getsockname()[1]
    code = ("import socket, sys\nfor host, port in ((sys.argv[1], int(sys.argv[2])), ('1.1.1.1', 53)):\n"
            "    s = socket.socket(); s.settimeout(2)\n    try:\n        s.connect((host, port)); print('connected')\n"
            "    except OSError as e:\n        print('refused', e.strerror)\n")
    try:
        closed = _run_py(code, ws, "127.0.0.1", str(port))
        assert closed.stdout.decode().splitlines()[0].startswith("refused"), closed.stdout
        assert closed.stdout.decode().splitlines()[1].startswith("refused"), closed.stdout
        opened = _run_py("import socket, sys\ns = socket.create_connection(('127.0.0.1', int(sys.argv[1])), 2)\n"
                         "print('connected')", ws, str(port), network=True)
        assert opened.stdout.decode().strip() == "connected", opened.stderr   # the test can tell the difference
    finally:
        listener.close()


def test_observe_run_cannot_write_the_workspace(tmp_path):
    ws = _ws(tmp_path)
    (ws / "keep.txt").write_text("unchanged")
    result = _run_py("open('new.txt', 'w').write('x')", ws, read_only=True)
    assert result.status != 0 and b"Read-only file system" in result.stderr
    assert not (ws / "new.txt").exists()
    effect, _ = _provider_run(ws, None, ["touch", "made.txt"], verb="discover")      # discover runs look only
    assert effect.result == "error" and effect.error == "exit_nonzero"
    assert not (ws / "made.txt").exists()
    effect, _ = _provider_run(ws, None, ["touch", "made.txt"], verb="edit")
    assert effect.result == "performed" and (ws / "made.txt").exists()


def test_persistent_run_cannot_write_outside_the_workspace(tmp_path):
    ws = _ws(tmp_path)
    outside = tmp_path / "outside.txt"
    code = ("import sys\nfor p in sys.argv[1:]:\n    try:\n        open(p, 'w').write('x'); print('wrote', p)\n"
            "    except OSError as e:\n        print('refused', e.strerror)\n")
    result = _run_py(code, ws, str(outside), "/usr/nsf-test.txt", "/etc/nsf-test.txt")
    assert not outside.exists() and not os.path.exists("/usr/nsf-test.txt")
    lines = result.stdout.decode().splitlines()
    assert lines[1] == "refused Read-only file system" and lines[2] == "refused Read-only file system", lines
    # the first lands in the sandbox's private /tmp (emptied, thrown away with it); it never reaches the host file
    assert lines[0].startswith(("refused", "wrote"))


def test_child_cannot_see_host_processes(tmp_path):
    ws = _ws(tmp_path)
    result = _run_py("import os\nprint(sorted(int(p) for p in os.listdir('/proc') if p.isdigit()))", ws)
    pids = json.loads(result.stdout)
    assert len(pids) <= 3, pids                     # bwrap's init and the command (and nothing of the host)
    assert max(pids) < 10


GRANDCHILD = """
import os, sys, time
beat = os.path.abspath('beat.txt')
if os.fork() == 0:
    os.setsid()
    if os.fork() == 0:
        n = 0
        while True:
            n += 1
            with open(beat, 'w') as f:
                f.write(str(n))
            time.sleep(0.05)
    os._exit(0)
time.sleep(600)
"""


def test_timeout_kills_the_command_and_a_double_forked_grandchild(tmp_path):
    ws = _ws(tmp_path)
    started = time.monotonic()
    result = _run_py(GRANDCHILD, ws, limits=sandbox.Limits(wall_seconds=1.5))
    assert result.timed_out and result.status is None
    assert time.monotonic() - started < 10
    time.sleep(0.4)
    first = (ws / "beat.txt").read_text()
    time.sleep(1.0)
    assert (ws / "beat.txt").read_text() == first, "the grandchild still runs after the timeout"
    sleeper = sandbox.run(["sleep", "30"], cwd=str(ws), writable=str(ws), limits=sandbox.Limits(wall_seconds=1))
    assert sleeper.timed_out and sleeper.ms < 8000


def test_output_cap_kills_the_command(tmp_path):
    ws = _ws(tmp_path)
    result = _run_py("import sys\nwhile True:\n    sys.stdout.write('y' * 65536)\n", ws,
                     limits=sandbox.Limits(output_bytes=100_000, wall_seconds=30))
    assert result.capped and len(result.stdout) == 100_000 and result.ms < 10_000


def test_memory_limit(tmp_path):
    ws = _ws(tmp_path)
    result = _run_py("x = bytearray(600 * 2 ** 20)\nprint('allocated')", ws,
                     limits=sandbox.Limits(memory_bytes=256 * 2 ** 20))
    assert result.status != 0 and b"allocated" not in result.stdout and b"MemoryError" in result.stderr


def test_rlimits_cpu_files_and_processes(tmp_path):
    ws = _ws(tmp_path)
    spin = _run_py("while True:\n    pass", ws, limits=sandbox.Limits(cpu_seconds=1, wall_seconds=30))
    assert spin.status != 0 and not spin.timed_out and spin.ms < 20_000
    big = _run_py("import sys\ntry:\n    open('big.bin', 'wb').write(b'0' * (3 * 2 ** 20)); print('wrote')\n"
                  "except OSError as e:\n    print('refused', e.errno)", ws, limits=sandbox.Limits(file_bytes=2 ** 20))
    assert b"wrote" not in big.stdout and (ws / "big.bin").stat().st_size <= 2 ** 20
    forks = _run_py("import os\nn = 0\nfor _ in range(30):\n    try:\n        pid = os.fork()\n"
                    "    except OSError:\n        break\n    if pid == 0:\n"
                    "        import time; time.sleep(1); os._exit(0)\n"
                    "    n += 1\nprint(n)", ws, limits=sandbox.Limits(processes=8))
    assert int(forks.stdout) < 8
    files = _run_py("import os\nfds = []\ntry:\n    while True:\n"
                    "        fds.append(os.open('/dev/null', os.O_RDONLY))\n"
                    "except OSError:\n    print(len(fds))", ws, limits=sandbox.Limits(open_files=32))
    assert int(files.stdout) < 32


def test_env_is_scrubbed_to_the_fixed_list(tmp_path, monkeypatch):
    ws = _ws(tmp_path)
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus")
    monkeypatch.setenv("SSH_AUTH_SOCK", "/run/user/1000/ssh")
    monkeypatch.setenv("NSF_PLANTED", "planted")
    result = sandbox.run(["env"], cwd=str(ws), writable=str(ws), env={"API_TOKEN": "t"})
    names = sorted(line.split("=", 1)[0] for line in result.stdout.decode().splitlines())
    assert names == sorted([*sandbox.FIXED_ENV, "API_TOKEN"])
    plain = sandbox.run(["env"], cwd=str(ws), writable=str(ws))
    assert dict(line.split("=", 1) for line in plain.stdout.decode().splitlines()) == sandbox.FIXED_ENV


def test_a_link_out_of_the_workspace_resolves_to_nothing(tmp_path):
    ws = _ws(tmp_path)
    secret = tmp_path / "outside.txt"
    secret.write_text("outside the workspace")
    (ws / "link.txt").symlink_to(secret)
    (ws / "dirlink").symlink_to(tmp_path)
    result = sandbox.run(["cat", "link.txt"], cwd=str(ws), writable=str(ws))
    assert result.status != 0 and b"outside" not in result.stdout
    listing = sandbox.run(["ls", "dirlink/"], cwd=str(ws), writable=str(ws))
    assert b"outside.txt" not in listing.stdout

