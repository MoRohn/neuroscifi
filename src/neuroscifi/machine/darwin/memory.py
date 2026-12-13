"""Memory by meaning on a Mac (package MS-20): deploy/macos/providers.json's `memory-server-mps`, run natively.

NeuroSciFi's own deploy/memory/server.py with PyTorch (Apple's GPU, `mps`, or the processor), started by
deploy/macos/memory/launch.py under deploy/macos/sandbox/memory.sb, and its forwarder deploy/memory/forward.py under
forward.sb on the same loopback ports as the Spark's (18441, 18442), each supervised by a launchd agent of the
person's login (machine/darwin/launchd.py): `neuroscifi.memory` and `neuroscifi.memory-ports`. The same catalog
files as the Spark's, the same key file (<NSF_MEMORY_DIR>/api_key), the same served names: setup's memory step and
the individual's settings do not change.

What it puts on the Mac is the provider's `installs` data (its paths are read from there, so an uninstall reads the
same list): the memory venv (Python 3.12, deploy/macos/memory/requirements.lock installed with --require-hashes,
marked with the lock's sha256), the cache and socket folders, the launcher's settings file (mac.json), the two
agents, their logs and pid files.

The step it runs at (LADDER) is chosen from this Mac's facts each time its settings are written, and shown as its
status, never quietly: Apple's GPU when its memory is ample; a cap on the GPU's memory (36 GB); smaller passes; the
embedding model alone; the processor where Apple's GPU does not work under the sandbox profile (the launcher's
`metal` check, run once per install of the venv); ranking memory by its words below that. NSF_MEMORY_MAC_STEP in
deploy/memory/memory.env or the owner's override of it chooses a step by its name. Setup never moves to another
provider on its own (D23): the ladder is this one provider's steps.

Everything that runs a command goes through the caller's `run(argv, timeout)` (stack.Host.run); nothing here
imports feature code."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import secrets
import time
from urllib.request import ProxyHandler, build_opener

from .. import Unreadable
from . import launchd as _launchd

GIB = 1 << 30
SERVER, FORWARD = "memory", "memory-ports"                  # the launchd parts (labels neuroscifi.<part>)
RUNTIME_DOWNLOAD = 205_000_000      # bytes to download: the lock's wheels (180 MB, PyPI sizes, 2026-12-12) and uv's
#                                     CPython 3.12.16 for macOS arm64 (25 MB, its install_only_stripped archive)
RUNTIME_DISK = 1_072_000_000        # bytes on disk: the venv with its bytecode (1001 MB) and uv's CPython (71 MB), as
#                                     du measured them on GitHub's macOS runner, run 49000695975 (2026-12-12)
INSTALL_TIMEOUT = 1800.0
PYTHON = "3.12.16"                  # the venv's interpreter: uv's own CPython build of exactly this version, which uv
#                                     checks against the sha256 it ships with (--managed-python); never one on the PATH
METAL_TIMEOUT = 420.0               # two interpreter starts that import torch, the second under the sandbox
START_WINDOW = 600.0                # seconds a started server may take to answer before it reads as not answering
HEALTH_TIMEOUT = 2.0
WORKING_SET = 0.75                  # Apple's recommended GPU working set, as a share of the memory (community
#                                     figure for Macs of 36 GB and more; set_per_process_memory_fraction is a share of
#                                     it): to be measured on a Mac
_DIRECT = build_opener(ProxyHandler({}))      # loopback, never through a proxy


@dataclass(frozen=True)
class Step:
    name: str
    said: str                       # how the status says it
    args: tuple                     # server.py's options (None: nothing runs: ranking by words)
    cap_gib: float                  # the watchdog's cap of the server's physical footprint
    gpu_gib: float | None = None    # the cap of the GPU's own memory (--mps-memory-fraction), when there is one


LADDER = (
    Step("gpu", "on Apple's GPU", ("--device", "mps"), 8.0),
    Step("gpu-capped", "on Apple's GPU, with its memory capped at {gpu} GiB", ("--device", "mps"), 6.0, 5.0),
    Step("gpu-small", "on Apple's GPU, capped at {gpu} GiB, in smaller passes",
         ("--device", "mps", "--batch-tokens", "2048", "--batch-sequences", "8"), 6.0, 4.0),
    Step("embed-only", "the embedding model alone on Apple's GPU, capped at {gpu} GiB (no reranker: memory is "
         "ranked by meaning, and nothing unrelated is left out)", ("--device", "mps", "--embed-only"), 4.0, 2.5),
    Step("cpu", "on the processor (slower than Apple's GPU)", ("--device", "cpu"), 10.0),
    Step("lexical", "memory is ranked by its words", None, 0.0),
)
STEPS = {step.name: step for step in LADDER}


def choose(total_bytes, metal, override=None) -> tuple[Step, str]:
    """(the step, why) from the Mac's memory (bytes, or an Unreadable), the launcher's `metal` verdict ("works",
    "refused under the profile", "cannot check", or None when it has not run) and the owner's NSF_MEMORY_MAC_STEP."""
    if override:
        return STEPS[override], f"as set in memory.env (NSF_MEMORY_MAC_STEP={override})"
    if not isinstance(total_bytes, int) or isinstance(total_bytes, bool):
        why = getattr(total_bytes, "reason", None)
        return STEPS["lexical"], "how much memory this Mac has cannot be read" + (f" ({why})" if why else "")
    have = f"this Mac has {total_bytes / GIB:.0f} GiB of memory"
    if metal != "works":
        gpu = {"refused under the profile": "Apple's GPU does not work under the memory server's sandbox profile "
               "here", "cannot check": "Apple's GPU cannot be used here (no usable GPU, or macOS older than 15)",
               None: "whether Apple's GPU works under the memory server's sandbox profile is not checked yet"}[metal]
        return (STEPS["cpu"], gpu) if total_bytes >= 16 * GIB else (STEPS["lexical"], f"{gpu}, and {have}")
    for name, floor in (("gpu", 64), ("gpu-capped", 32), ("gpu-small", 24), ("embed-only", 16)):
        if total_bytes >= floor * GIB:
            return STEPS[name], have
    return STEPS["lexical"], have


def describe(step) -> str:
    return step.said.format(gpu=f"{step.gpu_gib:g}") if step.gpu_gib else step.said


def server_args(step, total_bytes) -> list[str]:
    args = list(step.args)
    if step.gpu_gib:
        share = min(1.0, step.gpu_gib * GIB / (WORKING_SET * total_bytes))
        args += ["--mps-memory-fraction", f"{share:.3f}"]
    return args


def _sha256(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


class MemoryServer:
    """The provider `memory-server-mps` on this Mac. `provider` is its machine.providers.Provider (its installs
    data); `repo` the checkout (deploy/); `supervision` the launchd adapter; `memory()` the Mac's memory in bytes.
    The ladder and its figures are attributes too, so stack/native.py reads them from the runner it is given."""

    GIB, LADDER, STEPS, START_WINDOW = GIB, LADDER, STEPS, START_WINDOW
    RUNTIME_DOWNLOAD, RUNTIME_DISK = RUNTIME_DOWNLOAD, RUNTIME_DISK
    describe = staticmethod(describe)

    def __init__(self, provider, *, repo, supervision=None, memory=None, health=None):
        self.provider, self.repo = provider, Path(repo)
        self.supervision = supervision or _launchd.Launchd()
        if memory is None:
            from . import facts
            memory = facts.memory
        self.memory = memory
        self.health = health or _health

    # ---- where ------------------------------------------------------------------------------------------------
    def place(self, role, home) -> Path:
        found = [item["path"] for item in self.provider.installs if item["role"] == role]
        if len(found) != 1:
            raise ValueError(f"providers.json names {len(found)} paths of role {role!r} for {self.provider.id}")
        return Path(home) / found[0][2:]

    def lock(self) -> Path:
        return self.repo / "deploy" / "macos" / "memory" / "requirements.lock"

    def python(self, home) -> Path:
        return self.place("venv", home) / "bin" / "python"

    def marker(self, home) -> Path:
        return self.place("venv", home) / ".neuroscifi-memory"

    def mark(self) -> str:
        """What the venv's mark says once it holds the lock's packages on the pinned interpreter."""
        return f"{_sha256(self.lock())} cpython-{PYTHON}"

    def labels(self) -> dict:
        return {"server": _launchd.label(SERVER), "forward": _launchd.label(FORWARD)}

    # ---- the venv ---------------------------------------------------------------------------------------------
    def runtime_missing(self, home) -> int:
        """Bytes to download for the venv: 0 when it holds the lock's packages on the pinned interpreter (mark())."""
        try:
            done = self.marker(home).read_text(encoding="ascii").strip() == self.mark()
        except OSError:
            done = False
        return 0 if done and self.python(home).exists() else RUNTIME_DOWNLOAD

    def install_runtime(self, home, *, run, which) -> str | None:
        """Make the venv on uv's CPython PYTHON and make its packages exactly the lock's: `uv pip sync` installs them
        by sha256 and removes any package the lock does not name (uv: the one the installer put in ~/.local/bin, else
        on the PATH). None when done, else why not in words."""
        uv = which("uv") or (str(Path(home) / ".local" / "bin" / "uv")
                             if (Path(home) / ".local" / "bin" / "uv").exists() else None)
        if not uv:
            return "uv is not on this Mac (the NeuroSciFi installer puts it in ~/.local/bin): run the installer again"
        venv = self.place("venv", home)
        venv.parent.mkdir(parents=True, exist_ok=True)
        _remove(self.marker(home))
        for argv in ([uv, "venv", "--quiet", "--allow-existing", "--managed-python", "-p", PYTHON, str(venv)],
                     [uv, "pip", "sync", "--quiet", "--python", str(self.python(home)), "--require-hashes",
                      "--only-binary", ":all:", "--compile-bytecode", str(self.lock())]):
            done = run(argv, INSTALL_TIMEOUT)
            if getattr(done, "returncode", 1) != 0:
                why = ((getattr(done, "stderr", "") or "").strip().splitlines() or [""])[-1][:200]
                return f"{argv[1]} {argv[2]} gave exit status {getattr(done, 'returncode', None)}" + \
                    (f" ({why})" if why else "")
        self.marker(home).write_text(self.mark() + "\n", encoding="ascii")
        return None

    # ---- the settings file and the agents ---------------------------------------------------------------------
    def read_config(self, home) -> dict | None:
        try:
            data = json.loads(self.place("config", home).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def metal(self, home, *, run=None) -> str | None:
        """The launcher's `metal` verdict recorded in the settings for the venv as installed now, or None when it was
        not asked for this venv yet (configure() asks it then)."""
        mark = _read(self.marker(home))
        old = (self.read_config(home) or {}).get("metal") or {}
        return old.get("verdict") if mark and old.get("venv") == mark else None

    def check_metal(self, home, config_path, *, run) -> dict:
        done = run([str(self.python(home)), "-I", "-S", str(self.repo / "deploy" / "macos" / "memory" / "launch.py"),
                    "metal", "--config", str(config_path)], METAL_TIMEOUT)
        try:
            found = json.loads((getattr(done, "stdout", "") or "").strip().splitlines()[-1])
        except (ValueError, IndexError):
            found = {"verdict": None, "error": f"exit status {getattr(done, 'returncode', None)}"}
        return found if isinstance(found, dict) else {"verdict": None}

    def key(self, key_file) -> None:
        """The key file as deploy/memory/run.sh makes it: its folder 0700, the file 0600, created when missing."""
        key_file = Path(key_file)
        key_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(key_file.parent, 0o700)
        if not key_file.exists() or key_file.stat().st_size == 0:
            tmp = key_file.with_name(key_file.name + ".tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="ascii") as fh:
                fh.write("nsfm-" + secrets.token_urlsafe(32) + "\n")
            os.replace(tmp, key_file)
        os.chmod(key_file, 0o600)

    def configure(self, home, where, *, run, override=None) -> dict:
        """Write the launcher's settings (the step chosen now) and the two agents; nothing is started.
        `where`: {"embed_model", "rerank_model", "key_file", "embed_port", "rerank_port", "embed_name",
        "rerank_name", "files": {"embed": [...], "rerank": [...]}} (the catalog's lines). -> {"step", "why",
        "metal"}."""
        home = Path(home)
        self.key(where["key_file"])
        config_path = self.place("config", home)
        config_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        for role in ("cache", "sockets"):
            self.place(role, home).mkdir(parents=True, exist_ok=True, mode=0o700)
            os.chmod(self.place(role, home), 0o700)
        total = self.memory()
        mark = _read(self.marker(home))
        config = {"format": 1, "venv": str(self.place("venv", home)), "python": str(self.python(home)),
                  "embed_model": str(where["embed_model"]), "rerank_model": str(where["rerank_model"]),
                  "key_file": str(where["key_file"]), "cache": str(self.place("cache", home)),
                  "sockets": str(self.place("sockets", home)), "embed_port": int(where["embed_port"]),
                  "rerank_port": int(where["rerank_port"]), "embed_name": where["embed_name"],
                  "rerank_name": where["rerank_name"], "max_len": 2048, "files": where["files"],
                  "forward_cap_bytes": 256 << 20,
                  "pid_files": {"server": str(self.supervision.pid_file(self.labels()["server"], home=home)),
                                "forward": str(self.supervision.pid_file(self.labels()["forward"], home=home))}}
        verdict = self.metal(home)
        metal = (self.read_config(home) or {}).get("metal") if verdict else None
        if verdict is None and override is None:
            _write_json(config_path, {**config, "server_args": ["--device", "cpu"], "cap_bytes": 10 * GIB})
            metal = {**self.check_metal(home, config_path, run=run), "venv": mark}
            verdict = metal.get("verdict")
        step, why = choose(total, verdict, override)
        args = server_args(step, total) if step.args is not None else ["--device", "cpu"]
        _write_json(config_path, {**config, "server_args": args, "cap_bytes": int(step.cap_gib * GIB),
                                  "step": step.name, "why": why, "metal": metal or {"verdict": verdict, "venv": mark}})
        launcher = [str(self.python(home)), "-I", "-S", str(self.repo / "deploy" / "macos" / "memory" / "launch.py")]
        if step.args is None:                     # ranking by words: no agent at all
            self.remove_agents(home, run=run)
        else:
            self.supervision.install(SERVER, [*launcher, "server", "--config", str(config_path)])
            ports = {"embed": config["embed_port"]}
            if "--embed-only" not in args:
                ports["rerank"] = config["rerank_port"]
            self.supervision.install(FORWARD, [*launcher, "forward", "--config", str(config_path)], sockets=ports)
        return {"step": step, "why": why, "metal": verdict}

    def remove_agents(self, home, *, run) -> None:
        for name in self.labels().values():
            self.supervision.stop(name, run=run)
            _remove(self.supervision.plist_path(name))

    def step(self, home) -> tuple[Step, str] | None:
        """The step the written settings run at, and why; None before they are written."""
        config = self.read_config(home)
        if not config or config.get("step") not in STEPS:
            return None
        return STEPS[config["step"]], str(config.get("why") or "")

    # ---- running ----------------------------------------------------------------------------------------------
    def installed(self, home) -> bool:
        return all(self.supervision.is_enabled(name, home=home) for name in self.labels().values())

    def start(self, *, run) -> dict:
        """Load and start both agents (launchctl bootstrap, or kickstart when loaded). {"ok", "detail"}."""
        for name in (self.labels()["forward"], self.labels()["server"]):
            done = self.supervision.start(name, run=run)
            if not done["ok"]:
                return {"ok": False, "detail": f"{name}: {done['detail']}"}
        return {"ok": True, "detail": "started"}

    def stop(self, *, run) -> dict:
        for name in (self.labels()["server"], self.labels()["forward"]):
            done = self.supervision.stop(name, run=run)
            if not done["ok"]:
                return {"ok": False, "detail": f"{name}: {done['detail']}"}
        return {"ok": True, "detail": "stopped"}

    def state(self, home, where) -> dict:
        """{"server", "forward": running | stopped | Unreadable, "answers": {role: bool}, "refused": why or None,
        "started": seconds since the server's launcher wrote its pid file, or None}."""
        labels = self.labels()
        out = {"server": self.supervision.state(labels["server"], home=home),
               "forward": self.supervision.state(labels["forward"], home=home), "answers": {}, "started": None,
               "refused": None}
        config = self.read_config(home) or {}
        try:
            out["refused"] = Path(config["pid_files"]["server"][:-len(".pid")] + ".refused").read_text(
                encoding="utf-8").strip() or None
        except (OSError, KeyError, TypeError):
            pass
        try:
            out["started"] = time.time() - self.supervision.pid_file(labels["server"], home=home).stat().st_mtime
        except OSError:                           # the server's launcher has not written it yet
            pass
        roles = ("embed",) if "--embed-only" in (config.get("server_args") or ()) else ("embed", "rerank")
        if out["server"] == "running" and out["forward"] == "running":
            out["answers"] = {role: self.health(int(where[f"{role}_port"])) for role in roles}
        return out


def _health(port) -> bool:
    try:
        with _DIRECT.open(f"http://127.0.0.1:{port}/health", timeout=HEALTH_TIMEOUT) as answer:
            return answer.status == 200
    except (OSError, ValueError):
        return False


def _read(path) -> str | None:
    try:
        return Path(path).read_text(encoding="ascii").strip() or None
    except OSError:
        return None


def _remove(path) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def _write_json(path, data) -> None:
    tmp = Path(path).with_name(Path(path).name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)


__all__ = ["LADDER", "STEPS", "MemoryServer", "Step", "Unreadable", "choose", "describe", "server_args"]
