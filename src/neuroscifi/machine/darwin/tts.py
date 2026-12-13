"""Speech synthesis on a Mac (package MS-22): deploy/macos/providers.json's `kokoro-tts-cpu-mps`, run natively.

The DGX Spark's own deploy/voice/tts_server.py (Kokoro-82M, twelve voices, misaki's pronunciation markup), imported
and not edited by deploy/macos/voice/tts_native.py, started by deploy/macos/voice/tts_launch.py under
deploy/macos/sandbox/tts.sb on the Spark's own loopback port (18432), supervised by one launchd agent of the person's
login (machine/darwin/launchd.py): `neuroscifi.tts`. The same catalog files as the Spark's (kokoro-82m, each file checked
against its sha256 before the server starts), the same key file (<NSF_VOICE_DIR>/api_key, shared with speech
recognition), so the voice client and `nsf services probe` need no change.

What it puts on the Mac is the provider's `installs` data (its paths are read from there, so an uninstall reads the
same list): the venv (Python 3.12.16 from uv, deploy/macos/voice/tts/requirements.lock installed with --require-hashes,
marked with the lock's sha256), the cache folder, the launcher's settings file, the agent, its log and pid file.

espeak-ng, which the Spark's image gets from the espeakng-loader wheel, comes the same way here: the wheel's macOS
arm64 file carries libespeak-ng.dylib and its data, locked by sha256 with the rest. Nothing is installed with Homebrew
(owner decision D2).

The device (STEPS) is chosen when the settings are written, never quietly: Apple's GPU when the launcher's `metal` check
shows it works under the profile, else the processor; the owner's NSF_VOICE_TTS_DEVICE (mps or cpu) chooses by name.
Setup never moves to another provider on its own (D23).

Everything that runs a command goes through the caller's `run(argv, timeout)`; nothing here imports feature code, but
this module's own `main` (python -m neuroscifi.machine.darwin.tts), which the macOS runner uses."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import secrets
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener

from . import launchd as _launchd
from . import memory as _memory

GIB = 1 << 30
PART = "tts"                                    # the launchd part (label neuroscifi.tts)
PORT = 18432                                    # the Spark's (deploy/voice/voice.env NSF_VOICE_TTS_PORT)
RUNTIME_DOWNLOAD = 240_000_000                  # bytes to download: the lock's wheels and uv's CPython (to be measured)
RUNTIME_DISK = 1_300_000_000                    # bytes on disk: the venv and uv's CPython (to be measured on the runner)
PYTHON = _memory.PYTHON                         # the same pinned CPython as the memory server's venv
INSTALL_TIMEOUT = _memory.INSTALL_TIMEOUT
METAL_TIMEOUT = 420.0
START_WINDOW = 600.0                            # seconds a started server may take to say ready
HEALTH_TIMEOUT = 2.0
_DIRECT = build_opener(ProxyHandler({}))        # loopback, never through a proxy


@dataclass(frozen=True)
class Step:
    name: str
    said: str
    device: str                                 # tts_native.py's --device
    cap_gib: float                              # the watchdog's cap of the server's physical footprint


STEPS = {
    "gpu": Step("gpu", "on Apple's GPU (steps it lacks run on the processor)", "mps", 6.0),
    "cpu": Step("cpu", "on the processor (slower than Apple's GPU)", "cpu", 4.0),
}


def choose(metal, override=None) -> tuple[Step, str]:
    """(the step, why) from the launcher's `metal` verdict ("works", "refused under the profile", "cannot check", or
    None when it has not run) and the owner's NSF_VOICE_TTS_DEVICE (mps, cpu)."""
    if override in ("mps", "cpu"):
        return STEPS["gpu" if override == "mps" else "cpu"], f"as set in voice.env (NSF_VOICE_TTS_DEVICE={override})"
    if metal == "works":
        return STEPS["gpu"], "Apple's GPU works under the speech server's sandbox profile here"
    why = {"refused under the profile": "Apple's GPU does not work under the speech server's sandbox profile here",
           "cannot check": "Apple's GPU cannot be used here (no usable GPU, or macOS older than 15)",
           None: "whether Apple's GPU works under the speech server's sandbox profile is not checked yet"}[metal]
    return STEPS["cpu"], why


def describe(step) -> str:
    return step.said


class TtsServer:
    """The provider `kokoro-tts-cpu-mps` on this Mac. `provider` is its machine.providers.Provider (its installs
    data); `repo` the checkout (deploy/); `supervision` the launchd adapter."""

    GIB, STEPS, START_WINDOW = GIB, STEPS, START_WINDOW
    RUNTIME_DOWNLOAD, RUNTIME_DISK = RUNTIME_DOWNLOAD, RUNTIME_DISK
    describe = staticmethod(describe)

    def __init__(self, provider, *, repo, supervision=None, health=None):
        self.provider, self.repo = provider, Path(repo)
        self.supervision = supervision or _launchd.Launchd()
        self.health = health or _health

    # ---- where ------------------------------------------------------------------------------------------------
    def place(self, role, home) -> Path:
        found = [item["path"] for item in self.provider.installs if item["role"] == role]
        if len(found) != 1:
            raise ValueError(f"providers.json names {len(found)} paths of role {role!r} for {self.provider.id}")
        return Path(home) / found[0][2:]

    def lock(self) -> Path:
        return self.repo / "deploy" / "macos" / "voice" / "tts" / "requirements.lock"

    def launcher(self) -> Path:
        return self.repo / "deploy" / "macos" / "voice" / "tts_launch.py"

    def python(self, home) -> Path:
        return self.place("venv", home) / "bin" / "python"

    def marker(self, home) -> Path:
        return self.place("venv", home) / ".neuroscifi-tts"

    def mark(self) -> str:
        """What the venv's mark says once it holds the lock's packages on the pinned interpreter."""
        return f"{_memory._sha256(self.lock())} cpython-{PYTHON}"

    def label(self) -> str:
        return _launchd.label(PART)

    # ---- the venv: the memory server's way, with this lock (uv venv on the pinned CPython, then uv pip sync) -------
    def runtime_missing(self, home) -> int:
        """Bytes to download for the venv: 0 when it holds the lock's packages on the pinned interpreter (mark())."""
        try:
            done = self.marker(home).read_text(encoding="ascii").strip() == self.mark()
        except OSError:
            done = False
        return 0 if done and self.python(home).exists() else RUNTIME_DOWNLOAD

    def install_runtime(self, home, *, run, which) -> str | None:
        """None when the venv is made and its packages are exactly the lock's, else why not in words."""
        return _memory.MemoryServer.install_runtime(self, home, run=run, which=which)

    # ---- the settings file and the agent ----------------------------------------------------------------------
    def read_config(self, home) -> dict | None:
        try:
            data = json.loads(self.place("config", home).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def check_metal(self, home, config_path, *, run) -> dict:
        done = run([str(self.python(home)), "-I", "-S", str(self.launcher()), "metal", "--config", str(config_path)],
                   METAL_TIMEOUT)
        try:
            found = json.loads((getattr(done, "stdout", "") or "").strip().splitlines()[-1])
        except (ValueError, IndexError):
            found = {"verdict": None, "error": f"exit status {getattr(done, 'returncode', None)}"}
        return found if isinstance(found, dict) else {"verdict": None}

    def key(self, key_file) -> None:
        """The key file as deploy/voice/run.sh makes it: its folder 0700, the file 0600, created when missing (the one
        key of speech recognition and synthesis; an existing one is kept)."""
        key_file = Path(key_file)
        key_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(key_file.parent, 0o700)
        if not key_file.exists() or key_file.stat().st_size == 0:
            tmp = key_file.with_name(key_file.name + ".tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="ascii") as fh:
                fh.write("nsfv-" + secrets.token_urlsafe(32) + "\n")
            os.replace(tmp, key_file)
        os.chmod(key_file, 0o600)

    def configure(self, home, where, *, run, override=None, threads=None) -> dict:
        """Write the launcher's settings (the step chosen now) and the agent; nothing is started. `where`:
        {"model": the Kokoro folder, "key_file", "port" (default 18432), "files": the catalog's lines}.
        -> {"step", "why", "metal"}."""
        home = Path(home)
        self.key(where["key_file"])
        config_path = self.place("config", home)
        config_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        cache = self.place("cache", home)
        cache.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(cache, 0o700)
        mark = _memory._read(self.marker(home))
        config = {"format": 1, "venv": str(self.place("venv", home)), "python": str(self.python(home)),
                  "model": str(where["model"]), "key_file": str(where["key_file"]), "cache": str(cache),
                  "port": int(where.get("port") or PORT), "files": where["files"],
                  "threads": threads or min(8, os.cpu_count() or 4),
                  "pid_file": str(self.supervision.pid_file(self.label(), home=home))}
        old = (self.read_config(home) or {}).get("metal") or {}
        metal = old if mark and old.get("venv") == mark and old.get("verdict") else None
        if metal is None and override is None:
            _memory._write_json(config_path, {**config, "device": "cpu", "cap_bytes": int(STEPS["cpu"].cap_gib * GIB)})
            metal = {**self.check_metal(home, config_path, run=run), "venv": mark}
        step, why = choose((metal or {}).get("verdict"), override)
        _memory._write_json(config_path, {**config, "device": step.device, "cap_bytes": int(step.cap_gib * GIB),
                                          "step": step.name, "why": why,
                                          "metal": metal or {"verdict": None, "venv": mark}})
        self.supervision.install(PART, [str(self.python(home)), "-I", "-S", str(self.launcher()), "server",
                                        "--config", str(config_path)], sockets={"listen": config["port"]})
        return {"step": step, "why": why, "metal": (metal or {}).get("verdict")}

    def step(self, home) -> tuple[Step, str] | None:
        config = self.read_config(home)
        if not config or config.get("step") not in STEPS:
            return None
        return STEPS[config["step"]], str(config.get("why") or "")

    # ---- running ----------------------------------------------------------------------------------------------
    def installed(self, home) -> bool:
        return self.supervision.is_enabled(self.label(), home=home)

    def start(self, *, run) -> dict:
        done = self.supervision.start(self.label(), run=run)
        return {"ok": done["ok"], "detail": "started" if done["ok"] else f"{self.label()}: {done['detail']}"}

    def stop(self, *, run) -> dict:
        done = self.supervision.stop(self.label(), run=run)
        return {"ok": done["ok"], "detail": "stopped" if done["ok"] else f"{self.label()}: {done['detail']}"}

    def state(self, home, port=PORT) -> dict:
        """{"server": running | stopped | Unreadable, "ready": whether /health says ready, "refused": why or None,
        "started": seconds since the launcher wrote its pid file, or None}."""
        out = {"server": self.supervision.state(self.label(), home=home), "ready": False, "refused": None,
               "started": None}
        config = self.read_config(home) or {}
        try:
            out["refused"] = Path(config["pid_file"][:-len(".pid")] + ".refused").read_text(
                encoding="utf-8").strip() or None
        except (OSError, KeyError, TypeError):
            pass
        try:
            out["started"] = time.time() - self.supervision.pid_file(self.label(), home=home).stat().st_mtime
        except OSError:
            pass
        if out["server"] == "running":
            out["ready"] = self.health(int(config.get("port") or port))
        return out


def _health(port) -> bool:
    """/health answers 200 with status "ready" (the Spark's State.load; 503 while loading, 503 when it failed)."""
    try:
        with _DIRECT.open(f"http://127.0.0.1:{port}/health", timeout=HEALTH_TIMEOUT) as answer:
            return answer.status == 200 and json.loads(answer.read()).get("status") == "ready"
    except (OSError, ValueError, HTTPError):
        return False


__all__ = ["STEPS", "Step", "TtsServer", "choose", "describe"]
