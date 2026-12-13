"""Speech recognition on a Mac (package MS-21): deploy/macos/providers.json's `whisper-cpp-asr`, run natively.

whisper.cpp's whisper-server, built on this Mac from a source archive pinned by version and sha256
(deploy/macos/voice/asr/source.json) with CMake (its own pinned wheel, deploy/macos/voice/asr/requirements.lock: Apple's
command line tools carry a compiler and no CMake; Homebrew is never used) and run on a Unix socket by
deploy/macos/voice/asr_launch.py under deploy/macos/sandbox/runtime.sb, behind deploy/macos/front.py on the port the
Spark's speech recognition has (127.0.0.1:18431), each supervised by a launchd agent of the person's login
(machine/darwin/launchd.py): `neuroscifi.asr` and `neuroscifi.asr-front`. The key is the Spark's (<voice dir>/api_key).

What it puts on the Mac is the provider's `installs` data (read from there, so an uninstall reads the same list): the
Python environment (CMake, the front's interpreter) holding the built program (`server/`), the cache and socket
folders, the launcher's settings file, the two agents, their logs and pid files.

whisper-server runs on the processor: its build has no Metal and runtime.sb opens no GPU. Whether a Metal build
runs under a sandbox profile is for a first real Mac (docs/platform/MACOS_ASR.md).

Everything that runs a command goes through the caller's `run(argv, timeout)` (stack.Host.run); nothing here imports
feature code."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import tarfile
import time
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .. import Unreadable
from . import launchd as _launchd

GIB = 1 << 30
SERVER, FRONT = "asr", "asr-front"                          # the launchd parts (labels neuroscifi.<part>)
PYTHON = "3.12.16"                  # the environment's interpreter: uv's own CPython build, as the memory server's
RUNTIME_DOWNLOAD = 93_000_000       # bytes to download: the source archive (10 MB), the CMake wheel (57 MB) and uv's
#                                     CPython 3.12.16 (25 MB)
RUNTIME_DISK = 223_000_000          # bytes on disk: the venv with the server and its bytecode (149 MB, measured on the runner) and uv's CPython (71 MB, as MS-20 measured it)
INSTALL_TIMEOUT = 1800.0
BUILD_TIMEOUT = 3600.0
START_WINDOW = 300.0                # seconds a started server may take to answer (it reads the 1.6 GB file first)
HEALTH_TIMEOUT = 2.0
CAP_GIB = 8.0                       # the watchdog's cap of the server's physical footprint (not measured on a Mac)
THREADS_MAX = 8
SOURCE_HOSTS = ("github.com", "codeload.github.com")        # the source archive comes from these, over HTTPS
CLT_MISSING = ("building speech recognition needs Apple's command line tools (a compiler), and this Mac has none: "
               "run `xcode-select --install` (macOS shows its own window and its licence), then run this command "
               "again")
_DIRECT = build_opener(ProxyHandler({}))      # loopback, never through a proxy


class _GitHubOnly(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parts = urlsplit(newurl)
        if parts.scheme != "https" or "@" in parts.netloc or (parts.hostname or "").lower() not in SOURCE_HOSTS:
            raise URLError(f"the download was sent to {parts.scheme}://{parts.hostname}, which is not GitHub over "
                           "HTTPS; nothing was kept")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _sha256(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def download(url, target, sha256, size) -> str | None:
    """Fetch `url` (HTTPS on GitHub only, no token) into `target`, kept only when its size and sha256 are the pin's.
    None when done, else why not in words."""
    parts = urlsplit(url)
    if parts.scheme != "https" or (parts.hostname or "").lower() not in SOURCE_HOSTS:
        return f"the source is not at GitHub over HTTPS ({url})"
    tmp = Path(str(target) + ".part")
    digest, got = hashlib.sha256(), 0
    try:
        opener = build_opener(_GitHubOnly)
        with opener.open(Request(url, headers={"User-Agent": "neuroscifi"}), timeout=60) as answer, \
                open(tmp, "wb") as fh:
            while chunk := answer.read(1 << 20):
                got += len(chunk)
                if got > size:
                    break
                digest.update(chunk)
                fh.write(chunk)
    except (OSError, URLError, ValueError) as error:
        tmp.unlink(missing_ok=True)
        return f"the source archive could not be downloaded ({type(error).__name__}: {str(error)[:200]})"
    if got != size or digest.hexdigest() != sha256:
        tmp.unlink(missing_ok=True)
        return ("the source archive is not the one pinned (its size or sha256 differs); nothing was built. GitHub "
                "makes this archive on request: the pin in deploy/macos/voice/asr/source.json is re-made by a "
                "reviewed edit, never by this program")
    os.replace(tmp, target)
    return None


class AsrServer:
    """The provider `whisper-cpp-asr` on this Mac. `provider` is its machine.providers.Provider (its installs data);
    `repo` the checkout (deploy/); `supervision` the launchd adapter."""

    GIB, START_WINDOW = GIB, START_WINDOW
    FOLDERS = ("whisper-large-v3-turbo-ggml",)      # the weights folders it reads: the catalog's whisper.cpp file
    RUNTIME_DOWNLOAD, RUNTIME_DISK = RUNTIME_DOWNLOAD, RUNTIME_DISK

    def __init__(self, provider, *, repo, supervision=None, health=None, fetch=None):
        self.provider, self.repo = provider, Path(repo)
        self.supervision = supervision or _launchd.Launchd()
        self.health = health or _health
        self.fetch = fetch or download

    # ---- where ------------------------------------------------------------------------------------------------
    def place(self, role, home) -> Path:
        found = [item["path"] for item in self.provider.installs if item["role"] == role]
        if len(found) != 1:
            raise ValueError(f"providers.json names {len(found)} paths of role {role!r} for {self.provider.id}")
        return Path(home) / found[0][2:]

    def source(self) -> dict:
        return json.loads((self.repo / "deploy" / "macos" / "voice" / "asr" / "source.json").read_text("utf-8"))

    def lock(self) -> Path:
        return self.repo / "deploy" / "macos" / "voice" / "asr" / "requirements.lock"

    def python(self, home) -> Path:
        return self.place("venv", home) / "bin" / "python"

    def program(self, home) -> Path:
        return self.place("venv", home) / "server" / self.source()["program"]

    def marker(self, home) -> Path:
        return self.place("venv", home) / ".neuroscifi-asr"

    def mark(self) -> str:
        """What the marker says once the program is built from this source, with this CMake, by these options."""
        source = self.source()
        options = hashlib.sha256(" ".join(self.cmake_args()).encode("ascii")).hexdigest()[:16]
        return f"{source['sha256']} {_sha256(self.lock())} cpython-{PYTHON} {options}"

    def cmake_args(self) -> list:
        """The build's options: the source pin's."""
        return list(self.source()["cmake_args"])

    def labels(self) -> dict:
        return {"server": _launchd.label(SERVER), "front": _launchd.label(FRONT)}

    # ---- the program ------------------------------------------------------------------------------------------
    def runtime_missing(self, home) -> int:
        """Bytes to download for the program: 0 when it is built from this source (mark())."""
        try:
            done = self.marker(home).read_text(encoding="ascii").strip() == self.mark()
        except OSError:
            done = False
        return 0 if done and self.program(home).exists() else self.RUNTIME_DOWNLOAD

    def tools_missing(self, *, run) -> str | None:
        """None when Apple's command line tools are installed (`xcode-select -p` names a folder), else the plain
        sentence. Nothing is installed from here: macOS shows its own window and licence."""
        done = run(["xcode-select", "-p"], 30.0)
        return None if getattr(done, "returncode", 1) == 0 and (getattr(done, "stdout", "") or "").strip() \
            else CLT_MISSING

    def install_runtime(self, home, *, run, which) -> str | None:
        """Make the environment (uv's CPython and the pinned CMake), fetch and check the source, build whisper-server
        and keep only the program. None when done, else why not in words."""
        missing = self.tools_missing(run=run)
        if missing:
            return missing
        uv = which("uv") or (str(Path(home) / ".local" / "bin" / "uv")
                             if (Path(home) / ".local" / "bin" / "uv").exists() else None)
        if not uv:
            return "uv is not on this Mac (the NeuroSciFi installer puts it in ~/.local/bin): run the installer again"
        venv = self.place("venv", home)
        venv.parent.mkdir(parents=True, exist_ok=True)
        _remove(self.marker(home))
        for argv in ([uv, "venv", "--quiet", "--allow-existing", "--managed-python", "-p", PYTHON, str(venv)],
                     [uv, "pip", "sync", "--quiet", "--python", str(self.python(home)), "--require-hashes",
                      "--only-binary", ":all:", str(self.lock())]):
            done = run(argv, INSTALL_TIMEOUT)
            if getattr(done, "returncode", 1) != 0:
                return f"{argv[1]} {argv[2]} gave exit status {getattr(done, 'returncode', None)}" + _why(done)
        source = self.source()
        build = venv / "build"
        shutil.rmtree(build, ignore_errors=True)
        build.mkdir(mode=0o700)
        try:
            archive = build / "source.tar.gz"
            failed = self.fetch(source["url"], archive, source["sha256"], source["size"])
            if failed:
                return failed
            with tarfile.open(archive) as tar:
                tar.extractall(build / "src", filter="data")
            tree = build / "src" / source["top"]
            if not (tree / "CMakeLists.txt").is_file():
                return f"the source archive holds no {source['top']}/CMakeLists.txt"
            cmake = venv / "bin" / "cmake"
            jobs = str(max(1, min(os.cpu_count() or 1, 8)))
            for argv in ([str(cmake), "-S", str(tree), "-B", str(build / "out"), *self.cmake_args()],
                         [str(cmake), "--build", str(build / "out"), "--target", source["program"], "-j", jobs]):
                done = run(argv, BUILD_TIMEOUT)
                if getattr(done, "returncode", 1) != 0:
                    return f"the build ({argv[1]}) gave exit status {getattr(done, 'returncode', None)}" + _why(done)
            built = next((p for p in (build / "out" / "bin" / source["program"],) if p.is_file()), None)
            if built is None:
                return f"the build made no {source['program']}"
            target = self.program(home)
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
            shutil.copyfile(built, target)
            os.chmod(target, 0o755)
            os.chmod(target.parent, 0o755)
            usage = run([str(target), "-h"], 60.0)
            if getattr(usage, "returncode", 1) != 0:
                return f"the program built does not start (exit status {getattr(usage, 'returncode', None)})" + \
                    _why(usage)
        finally:
            shutil.rmtree(build, ignore_errors=True)
        self.marker(home).write_text(self.mark() + "\n", encoding="ascii")
        return None

    # ---- the settings file and the agents ---------------------------------------------------------------------
    def read_config(self, home) -> dict | None:
        try:
            data = json.loads(self.place("config", home).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def key(self, key_file) -> None:
        """The key file as deploy/voice/run.sh makes it: its folder 0700, the file 0600, created when missing."""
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

    def configure(self, home, where, *, run=None) -> dict:
        """Write the launcher's settings and the two agents; nothing is started. `where`: {"model": the weights
        folder, "key_file", "port", "served_name", "files": the catalog's lines of the weights file}."""
        home = Path(home)
        self.key(where["key_file"])
        config_path = self.place("config", home)
        config_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        for role in ("cache", "sockets"):
            self.place(role, home).mkdir(parents=True, exist_ok=True, mode=0o700)
            os.chmod(self.place(role, home), 0o700)
        labels = self.labels()
        config = {"format": 1, "service": "asr", "venv": str(self.place("venv", home)),
                  "python": str(self.python(home)), "server": str(self.program(home)),
                  "model": str(where["model"]), "key_file": str(where["key_file"]),
                  "cache": str(self.place("cache", home)), "sockets": str(self.place("sockets", home)),
                  "port": int(where["port"]), "served_name": where["served_name"], "files": where["files"],
                  "threads": max(1, min(os.cpu_count() or 1, THREADS_MAX)), "cap_bytes": int(CAP_GIB * GIB),
                  "front_cap_bytes": 256 << 20,
                  "pid_files": {"server": str(self.supervision.pid_file(labels["server"], home=home)),
                                "front": str(self.supervision.pid_file(labels["front"], home=home))}}
        _write_json(config_path, config)
        launcher = [str(self.python(home)), "-I", "-S", str(self.repo / "deploy" / "macos" / "voice" / "asr_launch.py")]
        self.supervision.install(SERVER, [*launcher, "server", "--config", str(config_path)])
        self.supervision.install(FRONT, [*launcher, "front", "--config", str(config_path)],
                                 sockets={"listen": config["port"]})
        return {"threads": config["threads"]}

    # ---- running ----------------------------------------------------------------------------------------------
    def installed(self, home) -> bool:
        return all(self.supervision.is_enabled(name, home=home) for name in self.labels().values())

    def start(self, *, run) -> dict:
        """Load and start both agents (the server first). {"ok", "detail"}."""
        for name in (self.labels()["server"], self.labels()["front"]):
            done = self.supervision.start(name, run=run)
            if not done["ok"]:
                return {"ok": False, "detail": f"{name}: {done['detail']}"}
        return {"ok": True, "detail": "started"}

    def stop(self, *, run) -> dict:
        for name in (self.labels()["front"], self.labels()["server"]):
            done = self.supervision.stop(name, run=run)
            if not done["ok"]:
                return {"ok": False, "detail": f"{name}: {done['detail']}"}
        return {"ok": True, "detail": "stopped"}

    def state(self, home, where) -> dict:
        """{"server", "front": running | stopped | Unreadable, "answers": bool, "refused": why or None, "started":
        seconds since the server's launcher wrote its pid file, or None}."""
        labels = self.labels()
        out = {"server": self.supervision.state(labels["server"], home=home),
               "front": self.supervision.state(labels["front"], home=home), "answers": False, "started": None,
               "refused": None}
        config = self.read_config(home) or {}
        try:
            out["refused"] = Path(config["pid_files"]["server"][:-len(".pid")] + ".refused").read_text(
                encoding="utf-8").strip() or None
        except (OSError, KeyError, TypeError):
            pass
        try:
            out["started"] = time.time() - self.supervision.pid_file(labels["server"], home=home).stat().st_mtime
        except OSError:
            pass
        if out["server"] == "running" and out["front"] == "running":
            out["answers"] = self.health(int(where["port"]))
        return out


def _why(done) -> str:
    last = ((getattr(done, "stderr", "") or "").strip().splitlines() or [""])[-1][:200]
    return f" ({last})" if last else ""


def _health(port) -> bool:
    try:
        with _DIRECT.open(f"http://127.0.0.1:{port}/health", timeout=HEALTH_TIMEOUT) as answer:
            return answer.status == 200
    except (OSError, ValueError):
        return False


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


__all__ = ["AsrServer", "Unreadable", "download"]
