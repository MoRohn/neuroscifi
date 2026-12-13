"""The search engine on a Mac (package MS-19): deploy/macos/providers.json's `searxng-vm`, the pinned SearXNG image with
today's flags (webcortex/providers/searxng.py Container.run_args, unchanged) in a small Linux virtual machine.

Which runtime (owner decision D1), chosen once and kept in the provider's settings file:
  docker-desktop  a Docker Desktop already installed on this Mac (setup names its licence: free for personal use and
                  small businesses, paid for larger ones). Its virtual machine is Docker's: NeuroSciFi cannot put its
                  firewall there, and Docker Desktop opens host.docker.internal to every container, so the control
                  M7 is expected to fail and search to stay blocked there.
  colima          otherwise: NeuroSciFi's own virtual machine, Colima's profile `nsf-search` (VM type vz, Apple's
                  Virtualization framework, macOS 13 or later: no QEMU), run by three programs downloaded from their
                  publishers and checked by size and sha256 (deploy/macos/search/runtime.json: Colima, Lima and the
                  docker command; no Homebrew, D2; no administrator step) into ~/.local/share/neuroscifi/runtimes/search,
                  with every folder of its own under ~/.local/share/neuroscifi/vm (COLIMA_HOME, LIMA_HOME,
                  DOCKER_CONFIG: a Colima, Lima or Docker of the person's own is never read or changed), the
                  firewall of deploy/macos/search/guard.sh provisioned in it, and supervised by the launchd agent
                  `neuroscifi.search-vm` (deploy/macos/search/vm_launch.py).
NSF_SEARCH_RUNTIME=colima (or docker-desktop) in the environment of `nsf setup --with search` chooses instead; the
choice is then kept.

Search turns on only when the control M7 (deploy/macos/search/loopback.py) has passed on this Mac since its machine
last started (the record's boot id); otherwise it is "blocked" with the control's sentence, never "ready".

Every command goes through the caller's `run(argv, timeout)` (stack.Host.run) or, for the container, through the
Container's own runner with this runtime's environment; nothing here imports feature code."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import time
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .. import Unreadable
from . import launchd as _launchd

PART = "search-vm"                               # the launchd part (label neuroscifi.search-vm)
COLIMA, DOCKER_DESKTOP = "colima", "docker-desktop"
DOWNLOAD_HOSTS = ("github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com",
                  "download.docker.com")
DESKTOP_APPS = ("/Applications/Docker.app", "~/Applications/Docker.app")
DESKTOP_CLI = "Contents/Resources/bin/docker"
DESKTOP_SOCKET = "~/.docker/run/docker.sock"
SOCKET_MAX = 103                                 # bytes of a Unix socket path on macOS (sun_path holds 104 with its 0)
# the longest sockets made under COLIMA_HOME: Lima's user-v2 network, and the instance's ssh control socket, whose
# temporary name OpenSSH makes by adding a dot and 16 random characters
SOCKETS = ("/_lima/_networks/user-v2/user-v2_qemu.sock", "/_lima/colima-{profile}/ssh.sock.XXXXXXXXXXXXXXXX")
CAP_GIB = 1.0                                    # Colima's own process (the machine's memory is its setting)
START_WINDOW = 900.0                             # the first start downloads the machine's disk (332 MB)
INSTALL_TIMEOUT = 1800.0
GIB = 1 << 30
DESKTOP_LICENCE = ("Docker Desktop's licence: free for personal use and small businesses, paid for businesses with "
                   "250 or more employees or more than $10 million a year")
NO_VIRTUALIZATION = ("the Linux virtual machine cannot start on this computer: macOS reports no virtualization "
                     "support here (kern.hv_support is {value}); a Mac that is itself a virtual machine, such as "
                     "GitHub's macOS runners, has none")


class _Allowed(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parts = urlsplit(newurl)
        if parts.scheme != "https" or "@" in parts.netloc or (parts.hostname or "").lower() not in DOWNLOAD_HOSTS:
            raise URLError(f"the download was sent to {parts.scheme}://{parts.hostname}, which is not its publisher "
                           "over HTTPS; nothing was kept")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, target, sha256, size) -> str | None:
    """Fetch `url` (HTTPS, the publishers' hosts only) into `target`, kept only when its size and sha256 are the pin's.
    None when done, else why not in words."""
    parts = urlsplit(url)
    if parts.scheme != "https" or (parts.hostname or "").lower() not in DOWNLOAD_HOSTS:
        return f"{url} is not a publisher's address over HTTPS"
    tmp = Path(str(target) + ".part")
    digest, got = hashlib.sha256(), 0
    try:
        with build_opener(_Allowed).open(Request(url, headers={"User-Agent": "neuroscifi"}), timeout=60) as answer, \
                open(tmp, "wb") as fh:
            while chunk := answer.read(1 << 20):
                got += len(chunk)
                if got > size:
                    break
                digest.update(chunk)
                fh.write(chunk)
    except (OSError, URLError, ValueError) as error:
        tmp.unlink(missing_ok=True)
        return f"{Path(urlsplit(url).path).name} could not be downloaded ({type(error).__name__}: {str(error)[:200]})"
    if got != size or digest.hexdigest() != sha256:
        tmp.unlink(missing_ok=True)
        return (f"{Path(urlsplit(url).path).name} is not the file pinned (its size or sha256 differs); nothing was "
                "installed. The pins are in deploy/macos/search/runtime.json")
    os.replace(tmp, target)
    return None


def hv_support(done) -> str | None:
    """`sysctl -n kern.hv_support`'s answer: None when this Mac can run a virtual machine ("1"), else the sentence.
    An answer that cannot be read refuses (never "ready" on a guess)."""
    value = (getattr(done, "stdout", "") or "").strip() if getattr(done, "returncode", 1) == 0 else ""
    if value == "1":
        return None
    return NO_VIRTUALIZATION.format(value=value or "unreadable")


def vm_env(folder, programs, home) -> dict:
    """The one environment Colima, Lima and the docker command run in (here and in nsf uninstall; loopback.py's copy,
    standard library only, is held equal by a test): NeuroSciFi's own folders only, so a Colima, Lima or Docker of
    the person's own is never read or changed."""
    folder = Path(folder)
    return {"PATH": f"{programs}:/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(home), "COLIMA_HOME": str(folder),
            "COLIMA_CACHE_HOME": str(folder / "_cache"), "LIMA_HOME": str(folder / "_lima"),
            "DOCKER_CONFIG": str(folder / "_docker")}


def free_bytes_of_df(text) -> int | None:
    """The free bytes of the last line of `df -Pk PATH` (POSIX output, 1024-byte blocks), else None."""
    lines = [line.split() for line in (text or "").strip().splitlines() if line.strip()]
    if len(lines) < 2 or len(lines[-1]) < 6 or not lines[-1][3].isdigit():
        return None
    return int(lines[-1][3]) * 1024


class SearchVm:
    """The provider `searxng-vm` on this Mac. `provider` is its machine.providers.Provider (its installs data);
    `repo` the checkout (deploy/); `supervision` the launchd adapter; `fetch` downloads one pinned file;
    `container_run` replaces subprocess.run for the docker command (tests)."""

    START_WINDOW, GIB = START_WINDOW, GIB

    def __init__(self, provider, *, repo, supervision=None, fetch=None, container_run=None, environ=None):
        self.provider, self.repo = provider, Path(repo)
        self.supervision = supervision or _launchd.Launchd()
        self.fetch = fetch or download
        self.container_run = container_run or subprocess.run
        self.environ = os.environ if environ is None else environ

    # ---- where ------------------------------------------------------------------------------------------------
    def place(self, role, home) -> Path:
        found = [item["path"] for item in self.provider.installs if item["role"] == role]
        if len(found) != 1:
            raise ValueError(f"providers.json names {len(found)} paths of role {role!r} for {self.provider.id}")
        return Path(home) / found[0][2:]

    def pins(self) -> dict:
        return json.loads((self.repo / "deploy" / "macos" / "search" / "runtime.json").read_text("utf-8"))

    def profile(self) -> str:
        return self.pins()["profile"]

    def label(self) -> str:
        return _launchd.label(PART)

    def bin(self, home, name) -> Path:
        return self.place("runtime", home) / "bin" / name

    def marker(self, home) -> Path:
        return self.place("runtime", home) / ".neuroscifi-search"

    def mark(self) -> str:
        return " ".join(f"{d['name']}-{d['version']}-{d['sha256']}" for d in self.pins()["downloads"])

    def settings(self, home) -> dict:
        try:
            data = json.loads(self.place("config", home).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def launcher_config(self, home) -> Path:
        return self.place("config", home).with_name("vm.json")

    def colima_yaml(self, home) -> Path:
        return self.place("vm", home) / self.profile() / "colima.yaml"

    def docker_host(self, home) -> str:
        return f"unix://{self.place('vm', home) / self.profile() / 'docker.sock'}"

    def record(self, home) -> Path:
        return self.place("record", home)

    # ---- which runtime ----------------------------------------------------------------------------------------
    def desktop_app(self, home) -> Path | None:
        for where in DESKTOP_APPS:
            path = Path(where.replace("~", str(home), 1))
            if (path / DESKTOP_CLI).is_file():
                return path
        return None

    def runtime(self, home) -> str:
        """colima | docker-desktop: NSF_SEARCH_RUNTIME, else the choice kept in the settings file, else Docker
        Desktop when it is installed (D1), else Colima."""
        chosen = self.environ.get("NSF_SEARCH_RUNTIME") or self.settings(home).get("runtime")
        if chosen in (COLIMA, DOCKER_DESKTOP):
            return chosen
        return DOCKER_DESKTOP if self.desktop_app(home) else COLIMA

    def docker(self, home) -> tuple[str, dict]:
        """(the docker command, its environment) of the chosen runtime."""
        if self.runtime(home) == DOCKER_DESKTOP:
            app = self.desktop_app(home)
            socket = DESKTOP_SOCKET.replace("~", str(home), 1)
            return (str(app / DESKTOP_CLI) if app else "docker",
                    {"PATH": "/usr/bin:/bin", "HOME": str(home), "DOCKER_HOST": f"unix://{socket}"})
        return str(self.bin(home, "docker")), {**self.vm_env(home), "DOCKER_HOST": self.docker_host(home)}

    def vm_env(self, home) -> dict:
        return vm_env(self.place("vm", home), self.place("runtime", home) / "bin", home)

    def path_too_long(self, home) -> str | None:
        longest = max((str(self.place("vm", home)) + tail.format(profile=self.profile()) for tail in SOCKETS),
                      key=lambda path: len(os.fsencode(path)))
        if len(os.fsencode(longest)) > SOCKET_MAX:
            return (f"the virtual machine's folder {self.place('vm', home)} is too long for its sockets (macOS allows "
                    f"{SOCKET_MAX} bytes, and {longest} has {len(os.fsencode(longest))}): an account with a shorter "
                    "name can run it")
        return None

    def cannot_start(self, home, *, run) -> str | None:
        """Why the runtime cannot run on this Mac at all, else None: NeuroSciFi's own machine needs Apple's
        virtualization (kern.hv_support) and short enough socket paths; Docker Desktop needs nothing of NeuroSciFi."""
        if self.runtime(home) == DOCKER_DESKTOP:
            return None
        return hv_support(run(["sysctl", "-n", "kern.hv_support"], 10.0)) or self.path_too_long(home)

    # ---- the programs -----------------------------------------------------------------------------------------
    def disk_image_missing(self, home) -> int:
        """Bytes Colima still downloads for the machine's disk: 0 once the profile's machine exists."""
        made = self.place("vm", home) / "_lima" / f"colima-{self.profile()}"
        return 0 if made.is_dir() else self.pins()["disk_image"]["size"]

    def runtime_missing(self, home) -> int:
        """Bytes to download before the machine can start: the three programs unless installed from these pins, and
        the machine's disk unless made. 0 with Docker Desktop."""
        if self.runtime(home) == DOCKER_DESKTOP:
            return 0
        try:
            done = self.marker(home).read_text(encoding="ascii").strip() == self.mark()
        except OSError:
            done = False
        programs = 0 if done and all(self.bin(home, n).is_file() for n in ("colima", "limactl", "docker")) else \
            sum(d["size"] for d in self.pins()["downloads"])
        return programs + self.disk_image_missing(home)

    def disk_need(self) -> int:
        """Bytes of this Mac's disk the machine may take: the programs (as extracted), the disk image download and
        the machine's two disks at their full size (sparse files: they start smaller; not measured on a Mac)."""
        pins = self.pins()
        return (200 << 20) + pins["disk_image"]["size"] + (pins["vm"]["root_disk_gib"] + pins["vm"]["disk_gib"]) * GIB

    def install_runtime(self, home) -> str | None:
        """Download the three pinned programs, check each, install them; None when done, else why not."""
        prefix = self.place("runtime", home)
        work = prefix / ".download"
        prefix.mkdir(parents=True, exist_ok=True, mode=0o755)
        _remove(self.marker(home))
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(mode=0o700)
        try:
            for item in self.pins()["downloads"]:
                got = work / item["name"]
                failed = self.fetch(item["url"], got, item["sha256"], item["size"])
                if failed:
                    return failed
                if item["kind"] == "file":
                    target = prefix / item["install"]
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(got, target)
                    os.chmod(target, 0o755)
                    continue
                try:
                    with tarfile.open(got) as tar:
                        if item.get("member"):
                            member = tar.getmember(item["member"])
                            if not member.isfile():
                                return f"{item['member']} in {item['name']} is not a plain file"
                            target = prefix / item["install"]
                            target.parent.mkdir(parents=True, exist_ok=True)
                            with tar.extractfile(member) as src, open(target, "wb") as fh:
                                shutil.copyfileobj(src, fh)
                            os.chmod(target, 0o755)
                        else:           # the data filter: nothing outside the folder, no device, no absolute link
                            tar.extractall(prefix / item["install"], filter="data")
                except (tarfile.TarError, KeyError, OSError) as error:
                    return f"{item['name']} could not be unpacked ({type(error).__name__}: {str(error)[:200]})"
        finally:
            shutil.rmtree(work, ignore_errors=True)
        for name in ("colima", "limactl", "docker"):
            if not self.bin(home, name).is_file():
                return f"the downloads hold no {name}"
        self.marker(home).write_text(self.mark() + "\n", encoding="ascii")
        return None

    # ---- the machine's settings and its agent -----------------------------------------------------------------
    def colima_config(self, home, config_dir) -> str:
        """The profile's colima.yaml: the pinned size, VM type vz, Docker, no address on the Mac's network, no port
        forwarded to the Mac's other addresses, no SSH agent, nothing of ~/.ssh or ~/.docker touched, the search
        engine's settings folder the one folder shared (read-only), and the firewall provisioned at every start."""
        vm = self.pins()["vm"]
        guard = (self.repo / "deploy" / "macos" / "search" / "guard.sh").read_text(encoding="utf-8")
        lines = ["# Written by NeuroSciFi (machine/darwin/container_runtime.py); changed again at each nsf setup",
                 f"cpu: {int(vm['cpus'])}", f"memory: {int(vm['memory_gib'])}", f"disk: {int(vm['disk_gib'])}",
                 f"rootDisk: {int(vm['root_disk_gib'])}", "arch: aarch64", "runtime: docker",
                 f"vmType: {vm['type']}", "mountType: virtiofs", "mountInotify: false", "rosetta: false",
                 "binfmt: false", "nestedVirtualization: false", "forwardAgent: false", "sshConfig: false",
                 "autoActivate: false", "portForwarder: ssh", "hostname: nsf-search",
                 "kubernetes:", "  enabled: false",
                 "network:", "  address: false", "  hostAddresses: false", "  dns: []", "  dnsHosts: {}",
                 "mounts:", f"  - location: {json.dumps(str(config_dir))}", "    writable: false",
                 "provision:", "  - mode: system", "    script: |"]
        lines += [f"      {line}" if line else "" for line in guard.splitlines()]
        return "\n".join(lines) + "\n"

    def configure(self, home, config_dir) -> None:
        """Keep the runtime chosen, and for NeuroSciFi's own machine write the profile's colima.yaml, the launcher's
        settings and its agent; nothing is started."""
        home = Path(home)
        runtime = self.runtime(home)
        settings = self.place("config", home)
        settings.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        _write_json(settings, {"format": 1, "runtime": runtime})
        if runtime == DOCKER_DESKTOP:
            return
        vm = self.place("vm", home)
        Path(config_dir).mkdir(parents=True, exist_ok=True, mode=0o700)    # shared with the machine: it must exist
        for folder in (vm, vm / self.profile(), vm / "_docker"):
            folder.mkdir(parents=True, exist_ok=True, mode=0o700)
            os.chmod(folder, 0o700)
        _write_text(self.colima_yaml(home), self.colima_config(home, config_dir))
        config = {"format": 1, "service": "search", "prefix": str(self.place("runtime", home)), "home": str(home),
                  "colima_home": str(vm), "profile": self.profile(), "docker_host": self.docker_host(home),
                  "pid_file": str(self.supervision.pid_file(self.label(), home=home)),
                  "cap_bytes": int(CAP_GIB * GIB), "record": str(self.record(home)),
                  "container": "neuroscifi-searxng"}
        _write_json(self.launcher_config(home), config)
        launcher = [_python() or "python3", "-I", "-S",
                    str(self.repo / "deploy" / "macos" / "search" / "vm_launch.py")]
        self.supervision.install(PART, [*launcher, "vm", "--config", str(self.launcher_config(home))])

    # ---- running ----------------------------------------------------------------------------------------------
    def installed(self, home) -> bool:
        if self.runtime(home) == DOCKER_DESKTOP:
            return bool(self.settings(home))
        return self.supervision.is_enabled(self.label(), home=home) and self.launcher_config(home).is_file()

    def start(self, home, *, run) -> dict:
        if self.runtime(home) == DOCKER_DESKTOP:
            return {"ok": True, "detail": "Docker Desktop runs on its own"}
        done = self.supervision.start(self.label(), run=run)
        return {"ok": done["ok"], "detail": done["detail"]}

    def stop(self, home, *, run) -> dict:
        if self.runtime(home) == DOCKER_DESKTOP:
            return {"ok": True, "detail": "Docker Desktop is left as it is"}
        done = self.supervision.stop(self.label(), run=run)
        return {"ok": done["ok"], "detail": done["detail"]}

    def vm_state(self, home):
        """running | stopped | Unreadable (the launcher's pid file); Docker Desktop: running."""
        if self.runtime(home) == DOCKER_DESKTOP:
            return "running"
        return self.supervision.state(self.label(), home=home)

    def started(self, home) -> float | None:
        try:
            return time.time() - self.supervision.pid_file(self.label(), home=home).stat().st_mtime
        except OSError:
            return None

    def docker_run(self, home, args, timeout=60.0, *, input=None):
        docker, env = self.docker(home)
        try:
            return self.container_run([docker, *args], capture_output=True, text=True, timeout=timeout, env=env,
                                      input=input)
        except (OSError, subprocess.SubprocessError) as error:
            return subprocess.CompletedProcess([docker, *args], 127, "", f"{type(error).__name__}: {error}")

    def engine_answers(self, home) -> bool:
        done = self.docker_run(home, ["version", "--format", "{{.Server.Version}}"], 30)
        return done.returncode == 0 and bool((done.stdout or "").strip())

    def boot_id(self, home) -> str | None:
        """The kernel boot id of the machine the search engine runs on, never the search engine's word for it: read
        from NeuroSciFi's own machine (`colima ssh`), or with Docker Desktop from a throwaway container of the pinned
        image (its kernel is the machine's). None when it cannot be read."""
        if self.runtime(home) == DOCKER_DESKTOP:
            from ...webcortex.providers.searxng import IMAGE
            done = self.docker_run(home, ["run", "--rm", "--pull=never", "--network", "none", "--entrypoint",
                                          "/usr/local/searxng/.venv/bin/python", IMAGE, "-c",
                                          "print(open('/proc/sys/kernel/random/boot_id').read().strip())"], 60)
        else:
            argv = [str(self.bin(home, "colima")), "ssh", "--profile", self.profile(), "--", "cat",
                    "/proc/sys/kernel/random/boot_id"]
            try:
                done = self.container_run(argv, capture_output=True, text=True, timeout=60, env=self.vm_env(home))
            except (OSError, subprocess.SubprocessError):
                return None
        text = (done.stdout or "").strip() if done.returncode == 0 else ""
        return text if len(text) == 36 else None

    def engine_free(self, home) -> int | None:
        """Free bytes where the engine keeps its images, asked of the engine's machine (`colima ssh -- df -Pk
        /var/lib/docker`); None with Docker Desktop, or when it cannot be read."""
        if self.runtime(home) == DOCKER_DESKTOP:
            return None
        argv = [str(self.bin(home, "colima")), "ssh", "--profile", self.profile(), "--", "df", "-Pk", "/var/lib/docker"]
        try:
            done = self.container_run(argv, capture_output=True, text=True, timeout=60, env=self.vm_env(home))
        except (OSError, subprocess.SubprocessError):
            return None
        return free_bytes_of_df(done.stdout) if done.returncode == 0 else None

    def control_argv(self, home) -> list:
        """The control M7 as a command (deploy/macos/search/loopback.py, the standard library only)."""
        script = str(self.repo / "deploy" / "macos" / "search" / "loopback.py")
        python = _python() or "python3"
        if self.runtime(home) == DOCKER_DESKTOP:
            docker, env = self.docker(home)
            return [python, "-I", "-S", script, "--docker", docker, "--docker-host", env["DOCKER_HOST"],
                    "--record", str(self.record(home)), "--json"]
        return [python, "-I", "-S", script, "--config", str(self.launcher_config(home)), "--record",
                str(self.record(home)), "--json"]

    def read_record(self, home) -> dict | None:
        try:
            data = json.loads(self.record(home).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) and data.get("verdict") in ("pass", "fail", "cannot_check") else None


def _python() -> str | None:
    """The interpreter of the running nsf (the app's environment): the launchers run on it with -I -S."""
    import sys
    return sys.executable or None


def _remove(path) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def _write_text(path, text) -> None:
    tmp = Path(path).with_name(Path(path).name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def _write_json(path, data) -> None:
    _write_text(path, json.dumps(data, indent=1, sort_keys=True) + "\n")


__all__ = ["SearchVm", "Unreadable", "download", "vm_env", "free_bytes_of_df", "hv_support"]
