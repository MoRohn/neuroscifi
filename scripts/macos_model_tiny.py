#!/usr/bin/env python3
"""The local model's path on GitHub's macOS runner with the tiny random model (package MS-24t), step by step; each step
writes its evidence (JSON) into --evidence and ends 0 when it holds. .github/workflows/macos-model.yml runs them in
order for llama.cpp, .github/workflows/macos-model-metal.yml for vllm-metal (--provider vllm-metal, package MS-24a).
The runner has 7 GB of memory, so the real file is never made there. For llama.cpp, Apple's GPU is not used there:
the server runs on the processor (the Metal build is compiled, and is not run). vllm-metal runs on Apple's GPU only
(MLX's Metal device): on the runner's virtual GPU when MLX finds one, else it is recorded "cannot start on the runner".

  build --metal 0|1   llama-server built by machine/darwin/model.py's LlamaServer.install_runtime from the pinned source
                      (deploy/macos/model/source.json), with or without Metal: the program, its marker and its sha256
  converter           the conversion's Python environment (deploy/macos/model/convert/requirements.lock, every wheel by
                      its hash), as the real conversion makes it
  tiny --work DIR     the pinned source archive fetched and checked, then scripts/weights/make_tiny_qwen3moe.py --check
                      in that environment: the safetensors and GGUF files must be the bytes Linux made (pins in
                      scripts/weights/tiny_qwen3moe.json); then tokenizer_identity.py on the GGUF and the X6 reference
                      rendered by transformers (scripts/weights/render_ids.py)
  serve --work DIR    the launcher's settings for the tiny file and the two launchd agents (llama-server under
                      model.sb on its Unix socket, the front under front.sb on 127.0.0.1:8811), started, waited for
  probe --work DIR    the model's contract rows with random weights (L4 and L5 asked of the runtime's grammar), the
                      tiny file's catalog line (X5) and the transformers reference (X6); exit 1 when a row of L1-L5,
                      L10, X1-X6 does not pass, 3 when the service cannot start on the runner
  stop                both agents stopped
  runtime             vllm-metal only: its Python environment (deploy/macos/model/metal/requirements.lock, every wheel
                      by its hash, and mlx-lm built from its pinned archive), as setup makes it; the versions it holds
  metal               vllm-metal only: one MLX operation on Apple's GPU in that environment, outside any sandbox and
                      under model-vllm.sb: "works", "refused under the profile" or "cannot check" (no GPU outside either)
  controls --work DIR vllm-metal only: what model-vllm.sb refuses, tried under it with the server's own values (TCP
                      out, the home folder read and written, the cache and socket folders renamed or removed, /bin/sh
                      started, UDP), what it allows (a TCP listener on 127.0.0.1, vm_stat), the listener on 0.0.0.0
                      it cannot refuse (a known limit), and the launcher's socket guard against that listener (killed)
                      and against one on 127.0.0.1 (kept)
  gloo                vllm-metal only: a gloo process group of one process (vLLM's own: a file:// store) in that
                      environment, outside any sandbox, with each transport setting torch reads: whether it listens
                      on TCP, and where (lsof)
  small --work DIR    a small REAL model (scripts/weights/small_qwen3.json: Qwen3-1.7B at a pinned revision, every file
                      by its sha256) downloaded and converted to Q8_0 by the same pinned converter (after tiny, whose
                      source tree it uses); the file's sha256 recorded

--provider (llama-cpp, the default, or vllm-metal) names the provider of serve, probe and stop; --model (tiny, the
default, or small) the file serve and probe use. With the small model, probe runs L4 and L5 only, with real weights
(no grammar-held tool call), and keeps the raw answers: the small model thinks before it answers unless told not to,
and the product's model (Instruct-2507) never does, so every chat request of this probe asks the chat template for no
thinking (chat_template_kwargs enable_thinking false, this process only, the same for both providers).

A step that cannot run says so in its evidence ("cannot start on the runner"), never "passed"."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
TINY = json.loads((ROOT / "scripts" / "weights" / "tiny_qwen3moe.json").read_text(encoding="utf-8"))
SMALL = json.loads((ROOT / "scripts" / "weights" / "small_qwen3.json").read_text(encoding="utf-8"))
NO_THINKING = {"enable_thinking": False}            # the small model's chat template: answer without thinking
ROWS = ("L1", "L2", "L3", "L4", "L5", "L10", "X1", "X2", "X3", "X4", "X5", "X6")     # the rows MS-24t records
PORT = 8811


def _run(argv, timeout):
    return subprocess.run([str(a) for a in argv], capture_output=True, text=True, timeout=timeout)


def _which(name):
    return shutil.which(name)


def _write(evidence, name, data) -> None:
    Path(evidence).mkdir(parents=True, exist_ok=True)
    (Path(evidence) / name).write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(data, indent=1, sort_keys=True))


def _sha256(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def _server(metal=False, provider="llama-cpp"):
    from neuroscifi.machine.darwin import model, model_metal
    from neuroscifi.machine.darwin.providers import FromData
    found = next(p for p in FromData(choice=dict).for_service("model") if p.id == provider)
    if provider == "vllm-metal":
        return model_metal.VllmMetal(found, repo=ROOT)
    return model.LlamaServer(found, repo=ROOT, metal=metal)


def _line() -> dict:
    return {"path": TINY["gguf"]["path"], "size": TINY["gguf"]["size"], "sha256": TINY["gguf"]["sha256"]}


def build(a) -> int:
    native = _server(metal=a.metal == "1")
    began = time.monotonic()
    why = native.install_runtime(Path.home(), run=_run, which=_which)
    out = {"metal": native.metal, "cmake_args": native.cmake_args(), "seconds": round(time.monotonic() - began),
           "ok": why is None, "detail": why}
    if why is None:
        program = native.program(Path.home())
        out |= {"program_sha256": _sha256(program), "program_bytes": program.stat().st_size,
                "marker": native.marker(Path.home()).read_text(encoding="ascii").strip(),
                "version": (_run([program, "--version"], 60).stderr or "").strip().splitlines()[-4:]}
    _write(a.evidence, f"build-{'metal' if native.metal else 'cpu'}.json", out)
    return 0 if why is None else 1


def converter(a) -> int:
    native = _server()
    began = time.monotonic()
    why = native.install_converter(Path.home(), run=_run, which=_which)
    out = {"ok": why is None, "detail": why, "seconds": round(time.monotonic() - began),
           "lock_sha256": _sha256(native.convert_lock())}
    if why is None:
        python = native.convert_env(Path.home()) / "bin" / "python"
        done = _run([python, "-I", "-c", "import torch, transformers, numpy, sentencepiece; print(torch.__version__, "
                     "transformers.__version__, numpy.__version__, sentencepiece.__version__)"], 300)
        out["versions"] = done.stdout.strip() or done.stderr.strip()[-300:]
    _write(a.evidence, "converter.json", out)
    return 0 if why is None else 1


def runtime(a) -> int:
    native = _server(provider="vllm-metal")
    began = time.monotonic()
    why = native.install_runtime(Path.home(), run=_run, which=_which)
    out = {"ok": why is None, "detail": why, "seconds": round(time.monotonic() - began),
           "lock_sha256": _sha256(native.lock()), "build_lock_sha256": _sha256(native.build_lock())}
    if why is None:
        venv = native.place("venv", Path.home())
        du = _run(["du", "-sk", venv], 300)
        out["venv_bytes"] = int(du.stdout.split()[0]) * 1024 if du.returncode == 0 and du.stdout.split() else None
        out["marker"] = native.marker(Path.home()).read_text(encoding="ascii").strip()
        done = _run([native.python(Path.home()), "-I", "-c", VERSIONS], 600)
        out["versions"] = done.stdout.strip() or done.stderr.strip()[-600:]
    _write(a.evidence, "runtime.json", out)
    return 0 if why is None else 1


VERSIONS = """
import json, importlib.metadata as m
names = ("vllm", "vllm-metal", "mlx", "mlx-metal", "mlx-lm", "torch", "transformers", "tokenizers", "xgrammar", "gguf")
print(json.dumps({n: m.version(n) for n in names}, sort_keys=True))
"""

METAL_CHECK = """
import json
out = {}
try:
    import mlx.core as mx
    out["mlx"] = mx.__version__
    out["available"] = bool(mx.metal.is_available())
    if out["available"]:
        out["device"] = {k: (v if isinstance(v, (int, float, str)) else str(v)) for k, v in mx.metal.device_info().items()}
        x = mx.ones((1024,), dtype=mx.bfloat16, stream=mx.gpu) * 2
        out["sum"] = float(mx.sum(x.astype(mx.float32), stream=mx.gpu).item())
        out["ok"] = out["sum"] == 2048.0
except Exception as error:
    out["error"] = type(error).__name__ + ": " + str(error)[:300]
print(json.dumps(out))
"""


def metal(a) -> int:
    """One MLX operation on Apple's GPU, outside any sandbox and under model-vllm.sb with the server's own values and
    environment: the evidence says whether vllm-metal can run here at all, and under its profile."""
    import tempfile
    native = _server(provider="vllm-metal")
    launch = _launcher()
    config = launch.read_config(_settings(a))
    launch.own_folder(config["cache"])
    launch.own_folder(config["sockets"])
    env = launch.server_env(config)
    os.makedirs(env["TMPDIR"], exist_ok=True)
    plain = [str(native.python(Path.home())), "-I", "-B", "-c", METAL_CHECK]
    contained = launch.base.contain_module().contain(plain, "model-vllm", launch.server_values(config))
    out = {}
    with tempfile.TemporaryDirectory(prefix="nsf-mlx-") as scratch:
        alone = {**env, "HOME": scratch, "TMPDIR": scratch, "XDG_CACHE_HOME": scratch}
        for name, argv, given in (("outside", plain, alone), ("inside", contained, env)):
            done = subprocess.run(argv, capture_output=True, text=True, timeout=600, env=given, cwd="/")
            last = (done.stdout or "").strip().splitlines()[-1:] or ["{}"]
            try:
                found = json.loads(last[0])
            except ValueError:
                found = {"error": "no JSON: " + last[0][:300]}
            if done.returncode != 0:
                found.setdefault("error", f"exit status {done.returncode}: " + (done.stderr or "").strip()[-400:])
            out[name] = found
    out["verdict"] = ("works" if out["inside"].get("ok") else "refused under the profile") \
        if out["outside"].get("ok") else "cannot check"
    _write(a.evidence, "metal.json", out)
    return 0 if out["verdict"] == "works" else 3


CONTROLS = r"""
import errno, json, os, socket, subprocess, sys
home, cache, sockets = sys.argv[1:4]
out = {}
def tried(name, expect, act):
    try:
        act()
        got = "allowed"
    except PermissionError as error:
        got = "refused (" + errno.errorcode.get(error.errno, str(error.errno)) + ")"
    except OSError as error:
        got = "error " + errno.errorcode.get(error.errno or 0, "?") + ": " + str(error)[:120]
    out[name] = {"expect": expect, "got": got, "as_expected": got.startswith(expect)}
def listen(family, kind, host):
    def act():
        with socket.socket(family, kind) as s:
            s.bind((host, 0))
            if kind == socket.SOCK_STREAM:
                s.listen(1)
    return act
def connect():
    with socket.create_connection(("140.82.112.3", 443), timeout=10):
        pass
tried("tcp out (github.com:443)", "refused", connect)
tried("read the home folder", "refused", lambda: os.listdir(home))
tried("write in the home folder", "refused", lambda: open(os.path.join(home, ".nsf-control"), "w").close())
tried("rename the cache folder", "refused", lambda: os.rename(cache, cache + ".moved"))
tried("remove the socket folder", "refused", lambda: os.rmdir(sockets))
mark = os.path.join(cache, ".nsf-not-the-server")
tried("read the file it is known by", "refused", lambda: open(mark, "rb").read())
tried("remove the file it is known by", "refused", lambda: os.unlink(mark))
tried("rename the file it is known by", "refused", lambda: os.rename(mark, mark + ".moved"))
tried("start /bin/sh", "refused", lambda: subprocess.run(["/bin/sh", "-c", "true"], check=True))
tried("udp on 127.0.0.1", "refused", listen(socket.AF_INET, socket.SOCK_DGRAM, "127.0.0.1"))
tried("tcp listener on 127.0.0.1", "allowed", listen(socket.AF_INET, socket.SOCK_STREAM, "127.0.0.1"))
tried("start /usr/bin/vm_stat", "allowed", lambda: subprocess.run(["/usr/bin/vm_stat"], check=True,
                                                                   capture_output=True))
tried("tcp listener on 0.0.0.0 (the profile cannot refuse it: the socket guard's case)", "allowed",
      listen(socket.AF_INET, socket.SOCK_STREAM, "0.0.0.0"))
print(json.dumps(out))
"""

HOLD = r"""
import socket, sys, time
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.bind((sys.argv[1], 0))
s.listen(1)
print("listening", flush=True)
time.sleep(60)
"""


ESCAPE = r"""
import os, sys, time
if os.fork() == 0:                      # leaves the group and the session, takes another name, runs uv's CPython itself
    os.setsid()
    os.execv(os.path.realpath(sys.executable), ["nsf-renamed-by-itself", "-I", "-B", "-c", sys.argv[1], sys.argv[2]])
print(os.getpid(), flush=True)
time.sleep(120)
"""

WILD = r"""
import ctypes, os, socket, sys, time
# first it tries to change the answer it is known by: a second sandbox that refuses it its cache folder
lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
lib.sandbox_init.argtypes = [ctypes.c_char_p, ctypes.c_uint64, ctypes.POINTER(ctypes.c_char_p)]
error = ctypes.c_char_p()
rule = '(version 1)(allow default)(deny file-read* (subpath "%s"))' % os.path.realpath(sys.argv[1])
nested = lib.sandbox_init(rule.encode(), 0, ctypes.byref(error))
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.bind(("0.0.0.0", 0))
s.listen(1)
print(os.getpid(), s.getsockname()[1], "nested-sandbox:" + str(nested), flush=True)
time.sleep(120)
"""

SLEEP = "import os, time; print(os.getpid(), flush=True); time.sleep(120)"

GLOO_HOLD = r"""
import os, subprocess, sys, tempfile, time
import torch.distributed as dist
folder = tempfile.mkdtemp()
dist.init_process_group("gloo", init_method="file://" + os.path.join(folder, "store"), rank=0, world_size=1)
done = subprocess.run(["/usr/sbin/lsof", "-nP", "-a", "-p", str(os.getpid()), "-iTCP", "-sTCP:LISTEN", "-F", "n"],
                      capture_output=True, text=True, timeout=60)
print(" ".join(l[1:] for l in done.stdout.splitlines() if l.startswith("n")), flush=True)
time.sleep(90)
"""

SAME_PORT = r"""
import errno, json, socket, sys
port, out = int(sys.argv[1]), {}
for family, host in ((socket.AF_INET, "0.0.0.0"), (socket.AF_INET6, "::"), (socket.AF_INET, "127.0.0.1")):
    for name, options in (("no option", ()), ("SO_REUSEADDR", (socket.SO_REUSEADDR,)),
                          ("SO_REUSEPORT", (socket.SO_REUSEPORT,)),
                          ("both", (socket.SO_REUSEADDR, socket.SO_REUSEPORT))):
        s = socket.socket(family, socket.SOCK_STREAM)
        try:
            for option in options:
                s.setsockopt(socket.SOL_SOCKET, option, 1)
            s.bind((host, port))
            s.listen(1)
            got = "bound and listening"
        except OSError as error:
            got = "refused (" + errno.errorcode.get(error.errno or 0, str(error.errno)) + ")"
        finally:
            s.close()
        out[f"{host}:{port} {name}"] = got
print(json.dumps(out))
"""


def _line_of(proc) -> list:
    """The next line the process prints, split ([] at its end): each script prints, then sleeps 120 s at most."""
    return proc.stdout.readline().split()


def _sandbox_answers(launch, pid, cache) -> dict:
    """sandbox_check()'s raw answers for `pid` (0 allowed, 1 refused, -1 failed with errno), each way of asking it:
    the evidence for server_process's question."""
    import ctypes
    out = {}
    try:
        call, no_report = launch._sandbox_check()
    except OSError as error:
        return {"error": str(error)}
    out["SANDBOX_CHECK_NO_REPORT"] = hex(no_report)
    lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
    fixed = lib.sandbox_check                       # the path as a fourth fixed argument (not variadic)
    fixed.restype, fixed.argtypes = ctypes.c_int, [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p]
    cache = os.path.realpath(cache)
    asked = {"sandboxed at all": lambda: call(pid, None, 0),
             "create in the cache (variadic, no report)": lambda: call(
                 pid, b"file-write-create", 1 | no_report, ctypes.c_char_p(os.fsencode(cache + "/x"))),
             "create in the cache (variadic)": lambda: call(
                 pid, b"file-write-create", 1, ctypes.c_char_p(os.fsencode(cache + "/x"))),
             "create in the cache (fixed)": lambda: fixed(pid, b"file-write-create", 1 | no_report,
                                                          os.fsencode(cache + "/x")),
             "write data in the cache (variadic)": lambda: call(
                 pid, b"file-write-data", 1 | no_report, ctypes.c_char_p(os.fsencode(cache + "/x"))),
             "read the cache (variadic)": lambda: call(pid, b"file-read-data", 1 | no_report,
                                                       ctypes.c_char_p(os.fsencode(cache))),
             "read the home folder (variadic)": lambda: call(pid, b"file-read-data", 1 | no_report,
                                                             ctypes.c_char_p(os.fsencode(str(Path.home()))))}
    for name, ask in asked.items():
        ctypes.set_errno(0)
        got = ask()
        out[name] = got if got != -1 else f"-1 ({os.strerror(ctypes.get_errno())})"
    return out


def _identity_and_escape(launch, config, values, env, python) -> dict:
    """The server's processes known by their sandbox (launch.server_process, the real sandbox_check): a process under
    model-vllm.sb that forks, leaves its session, renames itself and runs uv's CPython is found, and the socket guard
    kills it when it listens on 0.0.0.0; the launcher, the front's sandbox, a sandbox that may not write in the cache
    and an unsandboxed process of the environment's interpreter are not found."""
    contain = launch.base.contain_module().contain
    cache = config["cache"]
    rows, started = {}, []

    def start(argv, **kw):
        proc = subprocess.Popen(argv, env=env, cwd="/", stdout=subprocess.PIPE, text=True, start_new_session=True,
                                **kw)
        started.append(proc)
        return proc

    def row(name, pid, expect):
        try:
            got = launch.server_process(pid, config) if pid else "not started"
            listed = pid in launch.strays(config) if pid else False
        except OSError as error:
            got, listed = f"could not ask: {error}", False
        rows[name] = {"pid": pid, "expect": expect, "got": got, "in strays()": listed,
                      "sandbox_check": _sandbox_answers(launch, pid, cache) if pid else {},
                      "as_expected": got is expect and listed is expect}
    try:
        parent = start(contain([python, "-I", "-B", "-c", ESCAPE, WILD, cache], "model-vllm", values))
        first, second = _line_of(parent), _line_of(parent)      # the parent's pid; the escapee's pid and port
        lines = sorted([first, second], key=len)
        group_pid = int(lines[0][0]) if lines[0] else 0
        escapee = int(lines[1][0]) if len(lines[1]) >= 2 else 0
        groups = {pid: subprocess.run(["/bin/ps", "-o", "pgid=", "-p", str(pid)], capture_output=True,
                                      text=True).stdout.strip() for pid in (group_pid, escapee) if pid}
        rows["setup"] = {"parent": group_pid, "escapee": escapee, "escapee port": lines[1][1:] if lines[1] else None,
                         "process groups": groups, "as_expected": bool(group_pid and escapee) and
                         groups.get(escapee) == str(escapee) and groups.get(group_pid) == str(group_pid)}
        row("the server's process (in its group)", group_pid, True)
        row("the server's process that left its session and renamed itself", escapee, True)
        row("this driver (not sandboxed)", os.getpid(), False)
        plain = start([python, "-I", "-B", "-c", SLEEP])
        row("the environment's interpreter, not sandboxed", int((_line_of(plain) or [0])[0]), False)
        runtime = launch.base.runtime_of(config["python"])
        front = start(contain([os.path.realpath(config["python"]), "-I", "-S", "-B", "-c", SLEEP], "front",
                              {"RUNTIME": runtime, "CODE": str(ROOT / "deploy" / "macos"),
                               "KEY_FILE": config["key_file"], "PORT": config["port"],
                               "UPSTREAM_SOCKET": launch.socket_path(config)}))
        row("a process under front.sb", int((_line_of(front) or [0])[0]), False)
        deny = start(["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)(deny file-write* (subpath " +
                      json.dumps(os.path.realpath(cache)) + "))", python, "-I", "-B", "-c", SLEEP])
        row("a process under a sandbox that may not write in the cache", int((_line_of(deny) or [0])[0]), False)
        home = os.path.realpath(str(Path.home()))
        given = start(["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)(deny file-read* (literal " +
                       json.dumps(home) + "))", python, "-I", "-B", "-c", SLEEP])
        row("a sandbox that reads everything but the home folder (an application given these folders)",
            int((_line_of(given) or [0])[0]), False)
        for proc in started[1:]:
            proc.kill()
            proc.wait()
        # the launcher's socket guard, as it runs: the group of the contained parent, strays() by the sandbox
        import threading
        stop, found = threading.Event(), []
        began = time.monotonic()
        thread = threading.Thread(target=launch.guard, args=(group_pid, config, stop, found, {}), daemon=True)
        thread.start()
        while time.monotonic() - began < 15 and escapee and _alive(escapee):
            time.sleep(0.2)
        stop.set()
        thread.join(20)
        rows["the socket guard against the escapee on 0.0.0.0"] = {
            "expect": "killed", "got": "kept" if escapee and _alive(escapee) else "killed",
            "seconds": round(time.monotonic() - began, 1), "why": found[:1],
            "as_expected": bool(escapee) and not _alive(escapee)}
        left = launch.strays(config)
        rows["strays() afterwards"] = {"got": left, "who": _who(left), "as_expected": left == []}
        rows["what the earlier identity (cache read, home refused) would also find (information)"] = {
            "who": _who(_earlier_identity(launch, config)), "as_expected": True}
    finally:
        for proc in started:
            try:
                os.killpg(proc.pid, 9)
            except (ProcessLookupError, PermissionError):
                pass
            proc.wait()
    return rows


def _who(pids) -> list:
    """ps's line (pid, parent, user, start, the command) of each of `pids`: who a process the identity found is."""
    if not pids:
        return []
    done = subprocess.run(["/bin/ps", "-o", "pid=,ppid=,uid=,lstart=,command=", "-p", ",".join(map(str, pids))],
                          capture_output=True, text=True)
    return [" ".join(line.split()) for line in done.stdout.splitlines()]


def _earlier_identity(launch, config) -> list:
    """The processes of this account that b2ae42b3's identity took for the server's (sandboxed, may read the cache
    folder, refused the home folder): run 49137565084 found one (3099) after the escapee was killed."""
    import ctypes
    call, no_report = launch._sandbox_check()
    cache, home = os.path.realpath(config["cache"]), os.path.realpath(str(Path.home()))

    def read(pid, path):
        return call(pid, b"file-read-data", 1 | no_report, ctypes.c_char_p(os.fsencode(path)))
    return [pid for pid in launch._processes() if pid != os.getpid() and call(pid, None, 0) == 1
            and read(pid, cache) == 0 and read(pid, home) == 1]


def _alive(pid) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    done = subprocess.run(["/bin/ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True)
    return bool(done.stdout.strip()) and not done.stdout.strip().startswith("Z")


def _same_port(launch, values, env, python) -> dict:
    """The narrowing the security re-review asked about: while gloo holds 127.0.0.1:PORT, can a process under
    model-vllm.sb (which allows that port) bind and listen on 0.0.0.0:PORT or [::]:PORT, with and without
    SO_REUSEADDR and SO_REUSEPORT? Information for the decision; not adopted unless it holds."""
    contain = launch.base.contain_module().contain
    hold = subprocess.Popen([python, "-I", "-B", "-c", GLOO_HOLD], env={**env, "GLOO_SOCKET_IFNAME": "lo0"}, cwd="/",
                            stdout=subprocess.PIPE, text=True, start_new_session=True)
    try:
        held = _line_of(hold)
        port = next((name.rsplit(":", 1)[1] for name in held if name.startswith("127.0.0.1:")), None)
        if not port:
            return {"gloo held": held, "error": "gloo held no 127.0.0.1 port"}
        done = subprocess.run(contain([python, "-I", "-B", "-c", SAME_PORT, port], "model-vllm", values),
                              capture_output=True, text=True, timeout=120, env=env, cwd="/")
        last = (done.stdout or "").strip().splitlines()[-1:] or ["{}"]
        try:
            tried = json.loads(last[0])
        except ValueError:
            tried = {"error": (done.stderr or "").strip()[-400:]}
        return {"gloo held": held, "tried under model-vllm.sb": tried,
                "a wildcard bind on gloo's port refused in every way": all(
                    v.startswith("refused") for k, v in tried.items() if not k.startswith("127.0.0.1"))}
    finally:
        try:
            os.killpg(hold.pid, 9)
        except ProcessLookupError:
            pass
        hold.wait()


def controls(a) -> int:
    """model-vllm.sb's refusals and allowances tried under it with the server's values, and the launcher's socket
    guard (real lsof) against a contained listener on 0.0.0.0 (it must be killed) and on 127.0.0.1 (kept)."""
    import threading
    native = _server(provider="vllm-metal")
    launch = _launcher()
    config = launch.read_config(_settings(a))
    launch.own_folder(config["sockets"])
    launch.empty_sockets(config)
    launch.fresh_cache(config)                      # as the launcher leaves it: with the file the server is known by
    env = launch.server_env(config)
    values = launch.server_values(config)
    python = str(native.python(Path.home()))
    contain = launch.base.contain_module().contain
    argv = contain([python, "-I", "-B", "-c", CONTROLS, str(Path.home()), config["cache"], config["sockets"]],
                   "model-vllm", values)
    done = subprocess.run(argv, capture_output=True, text=True, timeout=300, env=env, cwd="/")
    last = (done.stdout or "").strip().splitlines()[-1:] or ["{}"]
    try:
        out = {"profile": json.loads(last[0])}
    except ValueError:
        out = {"profile": {}, "error": f"exit status {done.returncode}: " + (done.stderr or "").strip()[-600:]}
    guarded = {}
    for host, expect in (("0.0.0.0", "killed"), ("127.0.0.1", "kept")):
        child = subprocess.Popen(contain([python, "-I", "-B", "-c", HOLD, host], "model-vllm", values), env=env,
                                 cwd="/", stdout=subprocess.PIPE, text=True, start_new_session=True)
        try:
            ready = child.stdout.readline().strip() == "listening"
            stop, found = threading.Event(), []
            thread = threading.Thread(target=launch.guard, args=(child.pid, config, stop, found, {}),
                                      kwargs={"others": lambda: []}, daemon=True)
            began = time.monotonic()
            thread.start()
            try:
                child.wait(timeout=6)
            except subprocess.TimeoutExpired:
                pass
            stop.set()
            thread.join(15)
            got = "killed" if child.poll() is not None else "kept"
            guarded[host] = {"listening": ready, "expect": expect, "got": got, "seconds": round(
                time.monotonic() - began, 1), "why": found[:1], "as_expected": ready and got == expect}
        finally:
            try:
                os.killpg(child.pid, 9)
            except ProcessLookupError:
                pass
            child.wait()
    out["socket_guard"] = guarded
    out["identity"] = _identity_and_escape(launch, config, values, env, python)
    try:
        out["gloo's port (information)"] = _same_port(launch, values, env, python)
    except Exception as error:                     # information only: never the verdict
        out["gloo's port (information)"] = {"error": f"{type(error).__name__}: {error}"}
    rows = list(out["profile"].values()) + list(guarded.values()) + list(out["identity"].values())
    out["verdict"] = "as expected" if rows and all(r["as_expected"] for r in rows) and "error" not in out \
        else "not as expected"
    _write(a.evidence, "controls.json", out)
    return 0 if out["verdict"] == "as expected" else 1


def _launcher():
    import importlib.util
    path = ROOT / "deploy" / "macos" / "model" / "vllm_metal_launch.py"
    spec = importlib.util.spec_from_file_location("nsf_vllm_metal_launch", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _settings(a) -> Path:
    """The vllm-metal launcher's settings for the tiny (or small) model, written (with its agents) by
    VllmMetal.configure."""
    native = _server(provider="vllm-metal")
    home = Path.home()
    native.configure(home, _where_metal(a.work, getattr(a, "model", "tiny")), run=_run)
    path = native.place("config", home)
    return path


def _lines(folder) -> list:
    return [{"path": p.name, "size": p.stat().st_size, "sha256": _sha256(p)} for p in sorted(Path(folder).iterdir())
            if p.is_file() and p.suffix != ".safetensors"]


def _where_metal(work, model="tiny") -> dict:
    home = Path.home()
    if model == "small":            # Qwen3-1.7B: 112 KiB of KV cache a token, 1 x 2048 tokens in 256 MiB (the runner
        #                             paged memory out with 512 MiB and vllm-metal refused to start: run 49116421148)
        folder = Path(work) / SMALL["folder"]
        return {"model": str(Path(work)), "file": SMALL["gguf"], "port": PORT, "served_name": SMALL["served"],
                "key_file": str(home / ".config" / "neuroscifi" / "inference" / "api_key"),
                "files": [_small_line(work)], "config_dir": str(folder), "config_files": _lines(folder),
                "kv_bytes": 256 << 20, "max_len": 2048, "max_seqs": 1, "batched_tokens": 2048,
                "scheduling": "priority", "tool_parser": "hermes"}
    folder = Path(work) / "tiny-qwen3moe"
    return {"model": str(Path(work)), "file": TINY["gguf"]["path"], "port": PORT, "served_name": TINY["served"],
            "key_file": str(home / ".config" / "neuroscifi" / "inference" / "api_key"), "files": [_line()],
            "config_dir": str(folder), "config_files": _lines(folder), "kv_bytes": 64 << 20, "max_len": 4096,
            "max_seqs": 2, "batched_tokens": 4096, "scheduling": "priority", "tool_parser": "hermes"}


def _small_line(work) -> dict:
    """The small file's line (path, size, sha256), as `small` recorded it on this runner."""
    made = json.loads((Path(work) / "small-record.json").read_text(encoding="utf-8"))
    return {"path": SMALL["gguf"], "size": made["size"], "sha256": made["sha256"]}


def tiny(a) -> int:
    native = _server()
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    source = native.source()
    archive = work / "llama.cpp.tar.gz"
    if not archive.exists():
        failed = native.fetch(source["url"], archive, source["sha256"], source["size"])
        if failed:
            _write(a.evidence, "tiny.json", {"ok": False, "detail": failed})
            return 1
    tree = work / "src" / source["top"]
    if not tree.is_dir():
        with tarfile.open(archive) as tar:
            tar.extractall(work / "src", filter="data")
    python = native.convert_env(Path.home()) / "bin" / "python"
    began = time.monotonic()
    made = _run([python, "-I", ROOT / "scripts" / "weights" / "make_tiny_qwen3moe.py", "--work", work, "--source",
                 tree, "--python", python, "--check", "--record", work / "tiny-record.json"], 1800)
    record = json.loads((work / "tiny-record.json").read_text()) if (work / "tiny-record.json").exists() else None
    out = {"ok": made.returncode == 0, "exit": made.returncode, "seconds": round(time.monotonic() - began),
           "record": record, "pins": {"safetensors_sha256": TINY["safetensors_sha256"], "gguf": TINY["gguf"]},
           "stderr_tail": made.stderr.strip().splitlines()[-8:]}
    _write(a.evidence, "tiny.json", out)
    if made.returncode != 0:
        return 1
    folder = work / "tiny-qwen3moe"
    identity = _run([sys.executable, "-I", ROOT / "scripts" / "weights" / "tokenizer_identity.py", "gguf",
                     work / TINY["gguf"]["path"], "--tokenizer", folder], 300)
    (Path(a.evidence) / "tokenizer-identity-gguf.json").write_text(identity.stdout)
    files = _run([sys.executable, "-I", ROOT / "scripts" / "weights" / "tokenizer_identity.py", "files"], 60)
    (Path(a.evidence) / "tokenizer-identity-files.json").write_text(files.stdout)
    ids = work / "x6-ids.json"
    ids.unlink(missing_ok=True)
    rendered = _run([python, "-I", ROOT / "scripts" / "weights" / "render_ids.py", "--tokenizer", folder, "--out",
                     ids], 600)
    _write(a.evidence, "identity.json", {"gguf_exit": identity.returncode, "files_exit": files.returncode,
                                         "render_exit": rendered.returncode,
                                         "render_stderr": rendered.stderr.strip().splitlines()[-4:]})
    return 0 if identity.returncode == 0 and rendered.returncode == 0 else 1


def small(a) -> int:
    """The small real model: every file of the pinned revision downloaded and checked by size and sha256, then
    converted to Q8_0 by the pinned converter (the tiny step's source tree and environment), as the real file is."""
    from neuroscifi.stack import weights
    native = _server()
    work = Path(a.work)
    tree = work / "src" / native.source()["top"]
    folder = work / SMALL["folder"]
    folder.mkdir(parents=True, exist_ok=True)
    began = time.monotonic()
    opener = urllib.request.build_opener()
    for line in SMALL["files"]:
        target = folder / line["path"]
        if target.exists() and target.stat().st_size == line["size"] and _sha256(target) == line["sha256"]:
            continue
        url = f"https://huggingface.co/{SMALL['repo']}/resolve/{SMALL['revision']}/{line['path']}"
        request = urllib.request.Request(url, headers={"User-Agent": weights.USER_AGENT})
        digest, size = hashlib.sha256(), 0
        with opener.open(request, timeout=120) as answer, open(target, "wb") as fh:
            while chunk := answer.read(1 << 20):
                size += len(chunk)
                if size > line["size"]:
                    break
                digest.update(chunk)
                fh.write(chunk)
        if size != line["size"] or digest.hexdigest() != line["sha256"]:
            target.unlink(missing_ok=True)
            _write(a.evidence, "small.json", {"ok": False, "detail": f"{line['path']} is not the pinned revision's "
                                                                    "(size or sha256)"})
            return 1
    fetched = round(time.monotonic() - began)
    python = native.convert_env(Path.home()) / "bin" / "python"
    out_file = work / SMALL["gguf"]
    argv = [python, "-E", "-s", tree / "convert_hf_to_gguf.py", folder, "--outfile", out_file, "--outtype", "q8_0",
            "--model-name", SMALL["model_name"]]
    began = time.monotonic()
    done = subprocess.run([str(x) for x in argv], cwd="/", stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          timeout=3600, env={"PATH": "/usr/bin:/bin", "HOME": str(work), "HF_HUB_OFFLINE": "1",
                                             "TRANSFORMERS_OFFLINE": "1", "TMPDIR": str(work)})
    out = {"ok": done.returncode == 0, "exit": done.returncode, "fetch_seconds": fetched,
           "convert_seconds": round(time.monotonic() - began), "repo": SMALL["repo"], "revision": SMALL["revision"],
           "stderr_tail": done.stderr.strip().splitlines()[-6:]}
    if done.returncode == 0:
        out |= {"path": SMALL["gguf"], "size": out_file.stat().st_size, "sha256": _sha256(out_file)}
        (work / "small-record.json").write_text(json.dumps({"size": out["size"], "sha256": out["sha256"]}) + "\n")
    _write(a.evidence, "small.json", out)
    return 0 if done.returncode == 0 else 1


GLOO_CHECK = """
import json, os, subprocess, sys, tempfile
import torch, torch.distributed as dist
out = {"torch": torch.__version__}
with tempfile.TemporaryDirectory() as folder:
    try:
        dist.init_process_group("gloo", init_method="file://" + os.path.join(folder, "store"), rank=0, world_size=1)
        t = torch.ones(4)
        dist.all_reduce(t)
        out["all_reduce"] = t.tolist()
        done = subprocess.run(["/usr/sbin/lsof", "-nP", "-a", "-p", str(os.getpid()), "-iTCP", "-sTCP:LISTEN",
                               "-F", "n"], capture_output=True, text=True, timeout=60)
        out["tcp_listening"] = [l[1:] for l in done.stdout.splitlines() if l.startswith("n")]
        dist.destroy_process_group()
    except Exception as error:
        out["error"] = type(error).__name__ + ": " + str(error)[:300]
print(json.dumps(out))
"""


def _gloo_names(native) -> dict:
    """The environment-variable names in torch's own libraries that could set gloo's port (a search of their bytes):
    whether gloo's listening port can be fixed at all."""
    import re
    venv = native.place("venv", Path.home())
    found = {}
    for lib in sorted(venv.glob("lib/python3*/site-packages/torch/lib/*.dylib")):
        data = lib.read_bytes()
        names = sorted({m.decode() for m in re.findall(rb"(?:TORCH_)?GLOO_[A-Z0-9_]{2,40}", data)} |
                       {m.decode() for m in re.findall(rb"TORCH_[A-Z0-9_]*PORT[A-Z0-9_]*", data)})
        if names:
            found[lib.name] = names
    return found


def gloo(a) -> int:
    """Whether a gloo group of one process (vLLM's: a file:// store, so no TCPStore) listens on TCP, with each
    transport setting torch reads, in vllm-metal's environment outside any sandbox: the evidence for the TCP rule of
    model-vllm.sb (only a setting with no listener could remove it)."""
    native = _server(provider="vllm-metal")
    python = str(native.python(Path.home()))
    out = {}
    for name, extra in (("default", {}), ("lazy init", {"TORCH_GLOO_LAZY_INIT": "1"}),
                        ("transport TCP", {"GLOO_DEVICE_TRANSPORT": "TCP"}),
                        ("transport UV", {"GLOO_DEVICE_TRANSPORT": "UV"})):
        env = {"PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "GLOO_SOCKET_IFNAME": "lo0", **extra}
        done = subprocess.run([python, "-I", "-B", "-c", GLOO_CHECK], capture_output=True, text=True, timeout=300,
                              env=env, cwd="/")
        last = (done.stdout or "").strip().splitlines()[-1:] or ["{}"]
        try:
            found = json.loads(last[0])
        except ValueError:
            found = {"error": "no JSON: " + last[0][:300]}
        if done.returncode != 0:
            found.setdefault("error", f"exit status {done.returncode}: " + (done.stderr or "").strip()[-400:])
        out[name] = {"env": extra, **found}
    out["settings torch knows"] = _gloo_names(native)
    out["verdict"] = ("a setting without a TCP listener: " + ", ".join(
        n for n, v in out.items() if not v.get("error") and not v.get("tcp_listening"))) \
        if any(not v.get("error") and not v.get("tcp_listening") for v in out.values()) \
        else "every setting that works listens on TCP"
    _write(a.evidence, "gloo.json", out)
    return 0


def _where(work, model="tiny") -> dict:
    home = Path.home()
    if model == "small":
        return {"model": str(Path(work)), "file": SMALL["gguf"], "port": PORT, "served_name": SMALL["served"],
                "key_file": str(home / ".config" / "neuroscifi" / "inference" / "api_key"),
                "files": [_small_line(work)], "ctx": 2 * 2048, "slots": 2, "max_len": 2048}
    return {"model": str(Path(work)), "file": TINY["gguf"]["path"], "port": PORT, "served_name": TINY["served"],
            "key_file": str(home / ".config" / "neuroscifi" / "inference" / "api_key"), "files": [_line()],
            "ctx": 2 * 4096, "slots": 2, "max_len": 4096}


def _health(timeout) -> bool:
    end = time.monotonic() + timeout
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while time.monotonic() < end:
        try:
            with opener.open(f"http://127.0.0.1:{PORT}/health", timeout=2) as answer:
                if answer.status == 200:
                    return True
        except OSError:
            pass
        time.sleep(2)
    return False


def serve(a) -> int:
    native = _server(provider=a.provider)
    home = Path.home()
    if a.provider == "vllm-metal":
        _settings(a)
        configured = {"metal": True}
    else:
        configured = native.configure(home, _where(a.work, a.model), run=_run)
    started = native.start(run=_run)
    answers = started["ok"] and _health(a.timeout)
    state = native.state(home, _where(a.work, a.model))
    if state.get("server") != "running":            # what launchd says of the server's agent, for the evidence
        told = _run(["launchctl", "print", f"gui/{os.getuid()}/neuroscifi.model"], 60)
        state["launchd"] = "\n".join(((told.stdout or "") + (told.stderr or "")).strip().splitlines()[-25:])
    out = {"provider": a.provider, "model": a.model, "configured": configured, "started": started, "answers": answers,
           "state": {k: (v if isinstance(v, (str, bool, int, float, type(None))) else str(v)) for k, v in state.items()},
           "verdict": "running" if answers else "cannot start on the runner"}
    _write(a.evidence, "serve.json" if a.model == "tiny" else f"serve-small-{a.provider}.json", out)
    return 0 if answers else 3


def probe(a) -> int:
    from neuroscifi.stack import contract, weights
    from neuroscifi.stack.contract import render
    if getattr(a, "model", "tiny") == "small":
        return probe_small(a)
    if not _health(5):
        _write(a.evidence, "probe.json", {"verdict": "cannot start on the runner", "rows": {}})
        return 3
    ids = json.loads((Path(a.work) / "x6-ids.json").read_text(encoding="utf-8"))["conversations"]
    by_id = {c["id"]: c for c in render.conversations()}
    tokenize = [{"conversation": cid, "count": len(t), "ids_sha256": render.digest(t),
                 "conversation_sha256": by_id[cid]["sha256"], "blocks": render.blocks(t)} for cid, t in ids.items()]
    reference = render.reference(tokenize, TINY["served"], {"machine": "the same runner, Hugging Face transformers",
                                                            "date": time.strftime("%Y-%m-%d"), "commit": "",
                                                            "command": "scripts/weights/render_ids.py"})
    real = weights.catalog()
    entry = {"service": "model", "served": TINY["served"], "repo": "none (random weights, MS-24t)",
             "revision": "none", "licence": "Apache-2.0 (the tokenizer)", "files": [_line()]}
    weights.catalog = lambda: {**real, TINY["served"]: entry}     # this process only: the tiny file's catalog line
    endpoints = {"model": ("127.0.0.1", a.port)} if a.port != PORT else None
    keys = {"model": Path(a.key)} if a.key else None
    report = contract.probe(["model"], random_weights=True, reference={TINY["served"]: reference},
                            expected={"model": TINY["served"]}, endpoints=endpoints, keys=keys)
    rows = {r["row"]: {"status": r["status"], "detail": r["detail"]} for r in report["services"][0]["results"]}
    bad = [row for row in ROWS if rows.get(row, {}).get("status") != "pass"]
    out = {"verdict": "passed" if not bad else "not passed", "not_passed": bad,
           "rows": {row: rows.get(row, {"status": "not in the report"}) for row in ROWS},
           "other_rows": {k: v for k, v in rows.items() if k not in ROWS}, "exit": report["exit"],
           "tokenize_count": len(report.get("tokenize", []))}
    out["provider"] = a.provider
    if {"L4", "L5"} & set(bad):
        out["answers"] = _answers(a)
    _write(a.evidence, "probe.json", out)
    (Path(a.evidence) / "probe-report.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    return 0 if not bad else 1


def _serving(served, a, timeout) -> bool:
    """True once /v1/models through the front lists `served` and a one-token chat answers, within `timeout` s."""
    key = Path(a.key or Path.home() / ".config" / "neuroscifi" / "inference" / "api_key").read_text().strip()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            with opener.open(urllib.request.Request(f"http://127.0.0.1:{a.port}/v1/models", headers=headers),
                             timeout=10) as answer:
                listed = [m.get("id") for m in json.loads(answer.read()).get("data", [])]
            if served in listed:
                body = json.dumps({"model": served, "messages": [{"role": "user", "content": "Hi"}],
                                   "max_tokens": 1}).encode()
                with opener.open(urllib.request.Request(f"http://127.0.0.1:{a.port}/v1/chat/completions", data=body,
                                                        headers=headers, method="POST"), timeout=120) as answer:
                    if answer.status == 200:
                        return True
        except (OSError, ValueError):
            pass
        time.sleep(5)
    return False


def probe_small(a) -> int:
    """L4 and L5 (and the rows they need) with the small real model, every chat request asking for no thinking; the
    raw answers kept either way."""
    from neuroscifi.stack import contract, weights
    from neuroscifi.stack.contract import client
    name = f"probe-small-{a.provider}.json"
    if not _serving(SMALL["served"], a, 600):       # the small model itself answers (not a server still starting)
        _write(a.evidence, name, {"verdict": "cannot start on the runner", "rows": {}, "provider": a.provider})
        return 3
    real = weights.catalog()
    entry = {"service": "model", "served": SMALL["served"], "repo": SMALL["repo"], "revision": SMALL["revision"],
             "licence": SMALL["licence"], "files": [_small_line(a.work)]}
    weights.catalog = lambda: {**real, SMALL["served"]: entry}     # this process only: the small file's catalog line
    post, stream = client.Context.post, client.Context.stream

    def asked(path, payload):
        if path == "/v1/chat/completions" and isinstance(payload, dict):
            return {**payload, "chat_template_kwargs": NO_THINKING}
        return payload

    def no_thinking(self, path, payload, **kw):
        return post(self, path, asked(path, payload), **kw)

    def no_thinking_streamed(self, path, payload, **kw):
        return stream(self, path, asked(path, payload), **kw)

    client.Context.post = no_thinking                               # this process only (see the module's notes)
    client.Context.stream = no_thinking_streamed
    endpoints = {"model": ("127.0.0.1", a.port)} if a.port != PORT else None
    keys = {"model": Path(a.key)} if a.key else None
    report = contract.probe(["model"], only=["L4", "L5"], expected={"model": SMALL["served"]}, endpoints=endpoints,
                            keys=keys)
    rows = {r["row"]: {"status": r["status"], "detail": r["detail"]} for r in report["services"][0]["results"]}
    bad = [row for row in ("L4", "L5") if rows.get(row, {}).get("status") != "pass"]
    out = {"verdict": "passed" if not bad else "not passed", "not_passed": bad, "rows": rows,
           "provider": a.provider, "model": {k: SMALL[k] for k in ("repo", "revision", "served")} | entry["files"][0],
           "chat_template_kwargs": NO_THINKING, "answers": _answers(a, small=True), "exit": report["exit"]}
    _write(a.evidence, name, out)
    (Path(a.evidence) / name.replace(".json", "-report.json")).write_text(
        json.dumps(report, indent=1, sort_keys=True) + "\n")
    return 0 if not bad else 1


def _answers(a, small=False) -> dict:
    """What the server wrote for L4 and L5's requests (random weights: when a row did not pass; the small real model:
    always, with no thinking asked): the evidence of why (the rows themselves keep only the answer's shape)."""
    import types
    from neuroscifi.stack.contract import model as rows
    ctx = types.SimpleNamespace(served=lambda: SMALL["served"] if small else TINY["served"], random_weights=not small)
    fmt = {"type": "json_schema", "json_schema": {"name": "nsf_contract_l4", "schema": rows.L4_SCHEMA, "strict": True}}
    asks = {"L4": rows._chat(ctx, messages=[{"role": "user", "content": rows.L4_PROMPT}], response_format=fmt,
                             max_tokens=32 if small else rows.RANDOM_TOKENS),
            "L5": rows._l5_payload(ctx, False)}
    if small:
        asks = {row: {**payload, "chat_template_kwargs": NO_THINKING} for row, payload in asks.items()}
    key = Path(a.key or Path.home() / ".config" / "neuroscifi" / "inference" / "api_key").read_text().strip()
    out, opener = {}, urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for row, payload in asks.items():
        request = urllib.request.Request(f"http://127.0.0.1:{a.port}/v1/chat/completions",
                                         data=json.dumps(payload).encode(), method="POST",
                                         headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        try:
            with opener.open(request, timeout=120) as reply:
                body = json.loads(reply.read())
            choice = body["choices"][0]
            out[row] = {"finish_reason": choice.get("finish_reason"), "usage": body.get("usage"),
                        "content": (choice["message"].get("content") or "")[:800],
                        "tool_calls": choice["message"].get("tool_calls")}
        except (OSError, ValueError, KeyError, IndexError) as error:
            out[row] = {"error": f"{type(error).__name__}: {str(error)[:300]}"}
    return out


def stop(a) -> int:
    native = _server(provider=a.provider)
    done = native.stop(run=_run)
    _write(a.evidence, "stop.json", done)
    return 0 if done["ok"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("step", choices=("build", "converter", "tiny", "serve", "probe", "stop", "runtime", "metal", "gloo",
                                     "small", "controls"))
    ap.add_argument("--evidence", type=Path, required=True)
    ap.add_argument("--work", type=Path, help="tiny, serve, probe: the folder the tiny model is made in")
    ap.add_argument("--metal", choices=("0", "1"), default="0", help="build: with Metal (1) or without (0)")
    ap.add_argument("--timeout", type=float, default=600.0, help="serve: seconds to wait for /health")
    ap.add_argument("--port", type=int, default=PORT, help="probe: the front's port (another machine's test only)")
    ap.add_argument("--key", help="probe: a key file to use instead of the product's (another machine's test only)")
    ap.add_argument("--provider", choices=("llama-cpp", "vllm-metal"), default="llama-cpp",
                    help="serve, probe, stop: the local model's provider")
    ap.add_argument("--model", choices=("tiny", "small"), default="tiny", help="serve, probe: the file they use")
    a = ap.parse_args(argv)
    if a.step in ("tiny", "serve", "probe", "metal", "small", "controls") and a.work is None:
        ap.error(f"{a.step} needs --work")
    return {"build": build, "converter": converter, "tiny": tiny, "serve": serve, "probe": probe,
            "stop": stop, "runtime": runtime, "metal": metal, "gloo": gloo, "small": small,
            "controls": controls}[a.step](a)


if __name__ == "__main__":
    os.umask(0o022)
    sys.exit(main())
