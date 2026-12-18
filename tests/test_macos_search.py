"""The search engine on a Mac (package MS-19): deploy/macos/providers.json `searxng-vm`, run by
machine/darwin/container_runtime.py and stack/native_search.py, with its launcher deploy/macos/search/vm_launch.py and
its control M7 deploy/macos/search/loopback.py; the firewall itself is tested in tests/test_search_guard.py.

On this computer (Linux, or GitHub's macOS runner) no virtual machine starts: Colima, Lima, launchd and the container
are stand-ins, answering with the stand-in outputs in tests/data/macos_search/ (written in the formats of `df -Pk` and
`ip route`, not captured on a Mac). What only a real Mac can show (the machine starting, its disk downloaded and
checked by Colima, the published port reaching the Mac, M7 passing there) is ACCEPTANCE_MAC AM-6.11
(scripts/acceptance_mac/search_loopback.py)."""
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

import pytest

from neuroscifi import machine
from neuroscifi.machine import providers as common, select
from neuroscifi.machine.darwin import container_runtime as cr
from neuroscifi.machine.darwin.launchd import Launchd
from neuroscifi.stack import native_search, services

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "deploy" / "macos" / "providers.json"
SEARCH = ROOT / "deploy" / "macos" / "search"
RECORDED = ROOT / "tests" / "data" / "macos_search"
PINS = json.loads((SEARCH / "runtime.json").read_text(encoding="utf-8"))
GIB = 1 << 30
BOOT = "6f0c1e7a-0000-4000-8000-00000000b007"            # a boot id as the kernel gives it (36 characters)


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


loopback = _load("nsf_test_loopback", SEARCH / "loopback.py")
vm_launch = _load("nsf_test_vm_launch", SEARCH / "vm_launch.py")


def provider():
    return common.read(DATA)["search"][0]


def done(code=0, out="", err=""):
    return subprocess.CompletedProcess([], code, out, err)


class Engine:
    """The docker command of the machine (and `colima ssh`), as subprocess.run: answers from a small state."""

    def __init__(self, *, answers=True, image=True, box="running", boot=BOOT, df=None, update_fails=False):
        self.answers, self.image, self.box, self.boot = answers, image, box, boot
        self.update_fails = update_fails
        self.df = df if df is not None else (RECORDED / "df.txt").read_text()
        self.calls = []

    def __call__(self, argv, **kw):
        argv = [str(a) for a in argv]
        self.calls.append((argv, kw.get("env")))
        cmd = argv[1:]
        if Path(argv[0]).name == "colima" and "df" in argv:
            return done(0, self.df)
        if Path(argv[0]).name == "colima" and argv[-1] == "/proc/sys/kernel/random/boot_id":
            return done(0, f"{self.boot}\n")                 # the machine's own word
        if Path(argv[0]).name == "colima":
            return done(127, "", f"the stand-in does not know {argv}")
        if not self.answers:
            return done(1, "", "Cannot connect to the Docker daemon")
        if cmd[:1] == ["version"]:
            return done(0, "29.1.3\n")
        if cmd[:2] == ["image", "inspect"]:
            return done(0 if self.image else 1, "sha256:x\n" if self.image else "")
        if cmd[:1] == ["pull"]:
            self.image = True
            return done(0)
        if cmd[:1] == ["inspect"] and "{{json .NetworkSettings.Ports}}" in cmd:
            return done(0, json.dumps({"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8888"}]}))
        if cmd[:1] == ["inspect"]:
            if self.box is None:
                return done(1, "", "no such container")
            return done(0, f"{'true' if self.box == 'running' else 'false'} searxng\n")
        if cmd[:1] == ["exec"] and "boot_id" in argv[-1]:     # the container's word: never asked for the boot id
            return done(0, "c0ntainer-0000-4000-8000-000000000000\n")
        if cmd[:2] == ["run", "--rm"] and "boot_id" in argv[-1]:   # Docker Desktop: a throwaway container
            return done(0, f"{self.boot}\n")
        if cmd[:1] == ["update"] and self.update_fails:
            return done(1, "", "Error response from daemon: cannot update container")
        if cmd[:2] == ["rm", "--force"]:
            self.box = None
            return done(0)
        if cmd[:1] in (["update"], ["stop"], ["start"]):
            if cmd[:1] == ["stop"] and self.box:
                self.box = "stopped"
            return done(0)
        return done(127, "", f"the stand-in does not know {argv}")


class Sysctl:
    """stack.Host's runner: `sysctl -n kern.hv_support`, and the control's command when given."""

    def __init__(self, hv="1", control=None):
        self.hv, self.control, self.calls = hv, control, []

    def __call__(self, argv, timeout):
        argv = [str(a) for a in argv]
        self.calls.append(argv)
        if argv == ["sysctl", "-n", "kern.hv_support"]:
            return done(0, f"{self.hv}\n") if self.hv is not None else done(1, "", "unknown oid")
        if argv[-1] == "--json" and "loopback.py" in " ".join(argv) and self.control is not None:
            return done(0 if self.control.get("verdict") == "pass" else 1, json.dumps(self.control))
        if argv[:1] == ["launchctl"]:
            return done(0)
        return done(127, "", f"the stand-in does not know {argv}")


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A home as short as a Mac's /Users/<name> (the machine's sockets must fit in 103 bytes), without a Docker Desktop
    of the real computer's."""
    short = Path(tempfile.mkdtemp(prefix="h", dir="/tmp"))
    monkeypatch.setattr(cr, "DESKTOP_APPS", ("~/Applications/Docker.app",))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(short / ".config"))
    yield short
    shutil.rmtree(short, ignore_errors=True)


def runtime(home, *, engine=None, fetch=None, environ=None):
    return cr.SearchVm(provider(), repo=ROOT, supervision=Launchd(home=home), fetch=fetch,
                       container_run=engine or Engine(), environ={} if environ is None else environ)


def host_of(home, run=None):
    ticks = iter(range(0, 10 ** 6, 5))
    return services.Host(runner=run or Sysctl(), which=lambda n: f"/usr/bin/{n}", memory=lambda: 64 * GIB,
                         disk=lambda path: 900 * GIB, sleep=lambda s: None, monotonic=lambda: next(ticks),
                         models=home / "models", home=home)


def installed(vm, home):
    """The three programs as installed from these pins, the machine made, its settings and agent written."""
    for name in ("colima", "limactl", "docker"):
        path = vm.bin(home, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n")
        path.chmod(0o755)
    vm.marker(home).write_text(vm.mark() + "\n")
    (vm.place("vm", home) / "_lima" / f"colima-{vm.profile()}").mkdir(parents=True)
    vm.configure(home, home / ".config" / "neuroscifi" / "searxng")


def running(vm, home, *, age=None):
    pid = vm.supervision.pid_file(vm.label(), home=home)
    pid.parent.mkdir(parents=True, exist_ok=True)
    pid.write_text(f"{os.getpid()}\n")
    if age is not None:
        os.utime(pid, (pid.stat().st_mtime - age, pid.stat().st_mtime - age))


def record(vm, home, verdict="pass", boot=BOOT, detail="none of 42 connections reached this Mac"):
    loopback.write_record(vm.record(home), {"format": 1, "verdict": verdict, "boot_id": boot, "detail": detail})


# ---- the provider's data and the pins -------------------------------------------------------------------------------

def test_the_provider_is_built_with_its_terms_and_claims_nothing_equal_to_the_spark():
    p = provider()
    assert p.id == "searxng-vm" and p.built and p.package == "MS-19" and not p.containers and p.blocked is None
    assert "the same pinned image with the same container settings as on the DGX Spark" in p.runtime
    assert "Colima 0.10.3 with Lima 2.2.1" in p.runtime
    assert {i["role"] for i in p.installs} == {"agent", "log", "vm", "runtime", "record", "pid", "config"}
    assert [i["path"] for i in p.installs if i["role"] == "vm"] == ["~/.local/share/neuroscifi/vm"]
    text = json.dumps(json.loads(DATA.read_text())["services"]["search"]).lower()
    for word in ("equal", "identical", "as good as", "same quality"):
        assert word not in text
    assert "Beta for Mac Studio" in p.limitations and "control m7" in text and "(decision d1)" in text
    pre = p.prerequisites[0]
    assert pre.pinned and not pre.admin and "no Homebrew" in pre.what
    for d in PINS["downloads"]:
        assert f"{d['version']}" in pre.what or d["name"] == "lima" and "Lima 2.2.1" in pre.what


def test_every_download_is_pinned_by_size_and_sha256_from_its_publisher():
    by = {d["name"]: d for d in PINS["downloads"]}
    assert set(by) == {"colima", "lima", "docker"}
    expected = {   # fetched from the publishers' checksum files and confirmed by downloading, 2026-12-12
        "colima": ("0.10.3", "980ad8bf61a4ca370243f4cb41401a61276dcd2c2502bee7b9b86f9250169f34", 15656320),
        "lima": ("2.2.1", "9e9eacce88f37e185c346bad73aa6136f738d8cdf8c3bb23cd42b071824bc66e", 38328082),
        "docker": ("29.10.2", "d014808f55a299eb8f61c8c13c47fc673bf8092a92ff87c48b33dc975fe895f6", 10342428)}
    for name, (version, sha, size) in expected.items():
        d = by[name]
        assert (d["version"], d["sha256"], d["size"]) == (version, sha, size)
        for url in (d["url"], d["checksum_url"]):
            parts = re.match(r"https://([^/]+)/", url)
            assert parts and parts.group(1) in cr.DOWNLOAD_HOSTS, url
        assert version in d["url"] and "arm64" in d["url"].lower() or "aarch64" in d["url"]
    assert PINS["vm"] == {"type": "vz", "cpus": 2, "memory_gib": 2, "root_disk_gib": 8, "disk_gib": 8}
    assert re.fullmatch(r"[0-9a-f]{128}", PINS["disk_image"]["sha512"]) and PINS["disk_image"]["size"] == 332354401
    assert PINS["profile"] == "nsf-search"


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def opener(body):
    class Opener:
        def open(self, request, timeout):
            assert request.full_url.startswith("https://")
            return Answer(body)
    return lambda *handlers: Opener()


def test_a_download_is_kept_only_when_its_size_and_sha256_are_the_pins(tmp_path, monkeypatch):
    body = b"colima" * 1000
    good = hashlib.sha256(body).hexdigest()
    monkeypatch.setattr(cr, "build_opener", opener(body))
    url = "https://github.com/abiosoft/colima/releases/download/v0.10.3/colima-Darwin-arm64"
    target = tmp_path / "colima"
    assert cr.download(url, target, good, len(body)) is None and target.read_bytes() == body
    for sha, size in ((good.replace(good[0], "0" if good[0] != "0" else "1", 1), len(body)), (good, len(body) - 1),
                      (good, len(body) + 1)):
        target.unlink(missing_ok=True)
        said = cr.download(url, target, sha, size)
        assert "not the file pinned" in said and not target.exists() and not Path(str(target) + ".part").exists()
    assert "not a publisher's address" in cr.download("http://github.com/x", target, good, len(body))
    assert "not a publisher's address" in cr.download("https://example.org/colima", target, good, len(body))


def test_a_download_longer_than_its_pin_stops_reading_early(tmp_path, monkeypatch):
    """L6: the size cap: a server that sends more than the pinned size is not read to its end."""
    read = []

    class Endless(Answer):
        def read(self, n=-1):              # 64 MiB in all: without the cap all of it would be read
            if sum(read) >= 64 << 20:
                return b""
            read.append(n)
            return b"x" * n
    monkeypatch.setattr(cr, "build_opener", lambda *handlers: type("O", (), {
        "open": lambda self, request, timeout: Endless(b"")})())
    said = cr.download("https://github.com/x/colima", tmp_path / "colima", "0" * 64, 3 << 20)
    assert "not the file pinned" in said and sum(read) <= (3 << 20) + (1 << 20)


def test_a_redirect_away_from_the_publishers_or_from_https_is_refused():
    allowed = cr._Allowed()
    for url in ("http://objects.githubusercontent.com/x", "https://evil.example/x", "https://u@github.com.evil/x"):
        with pytest.raises(cr.URLError):
            allowed.redirect_request(None, None, 302, "Found", {}, url)


def _tgz(members):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            if isinstance(data, tuple):                  # (kind, link target)
                info.type, info.linkname = data
            else:
                info.size, info.mode = len(data), 0o755
            tar.addfile(info, io.BytesIO(data) if not isinstance(data, tuple) else None)
    return raw.getvalue()


def fake_fetch(files):
    calls = []

    def fetch(url, target, sha256, size):
        calls.append((url, sha256, size))
        name = Path(target).name
        Path(target).write_bytes(files[name])
        return None
    fetch.calls = calls
    return fetch


def test_the_programs_are_installed_from_the_pinned_files_and_marked(home):
    files = {"colima": b"#!colima",
             "lima": _tgz({"bin/limactl": b"limactl", "libexec/lima/lima-driver-vz": b"d",
                           "share/lima/lima-guestagent.Linux-aarch64.gz": b"g",
                           "share/doc/lima/x": (tarfile.SYMTYPE, "../../lima/lima-guestagent.Linux-aarch64.gz")}),
             "docker": _tgz({"docker/docker": b"docker", "docker/other": b"o"})}
    fetch = fake_fetch(files)
    vm = runtime(home, fetch=fetch)
    assert vm.runtime_missing(home) == sum(d["size"] for d in PINS["downloads"]) + PINS["disk_image"]["size"]
    assert vm.install_runtime(home) is None
    assert [(u, s, n) for u, s, n in fetch.calls] == [(d["url"], d["sha256"], d["size"]) for d in PINS["downloads"]]
    for name, body in (("colima", b"#!colima"), ("limactl", b"limactl"), ("docker", b"docker")):
        path = vm.bin(home, name)
        assert path.read_bytes() == body and os.access(path, os.X_OK)
    assert not (vm.place("runtime", home) / "docker" / "other").exists()          # the one member only
    assert vm.runtime_missing(home) == PINS["disk_image"]["size"]                 # the machine's disk: Colima's
    assert not (vm.place("runtime", home) / ".download").exists()


@pytest.mark.parametrize("bad,said", [
    ({"lima": _tgz({"../outside": b"x"})}, "could not be unpacked"),
    ({"lima": _tgz({"/bin/limactl": b"x"})}, None),          # the data filter strips the "/": inside, never /bin
    ({"docker": _tgz({"docker/docker": (tarfile.SYMTYPE, "/bin/sh")})}, "is not a plain file"),
    ({"docker": _tgz({"other/docker": b"x"})}, "could not be unpacked"),
])
def test_an_archive_that_would_write_outside_its_folder_is_refused(home, bad, said):
    files = {"colima": b"c", "lima": _tgz({"bin/limactl": b"l"}), "docker": _tgz({"docker/docker": b"d"}), **bad}
    vm = runtime(home, fetch=fake_fetch(files))
    out = vm.install_runtime(home)
    if said is None:
        assert out is None and vm.bin(home, "limactl").read_bytes() == b"x"
        return
    assert said in out
    assert not (home / ".local" / "share" / "neuroscifi" / "runtimes" / "outside").exists()
    assert not vm.marker(home).exists()


def test_a_download_refused_installs_nothing(home):
    vm = runtime(home, fetch=lambda url, target, sha, size: "colima-Darwin-arm64 is not the file pinned")
    assert vm.install_runtime(home) == "colima-Darwin-arm64 is not the file pinned"
    assert not vm.marker(home).exists() and not vm.bin(home, "colima").exists()


# ---- the machine's settings -----------------------------------------------------------------------------------------

def test_the_machines_settings_share_one_folder_read_only_and_provision_the_firewall(home):
    vm = runtime(home)
    config_dir = home / ".config" / "neuroscifi" / "searxng"
    text = vm.colima_config(home, config_dir)
    head = text.split("provision:")[0]
    expected = (RECORDED / "colima-head.yaml").read_text().replace("<CONFIG>", str(config_dir))
    assert head == expected
    guard = (SEARCH / "guard.sh").read_text()
    script = text.split("    script: |\n", 1)[1]
    assert [line[6:] for line in script.splitlines()] == guard.splitlines()
    assert all(line.startswith("      ") or not line for line in script.splitlines())


def test_configure_writes_the_settings_and_the_agent_and_starts_nothing(home):
    vm = runtime(home)
    vm.configure(home, home / ".config" / "neuroscifi" / "searxng")
    assert json.loads(vm.place("config", home).read_text()) == {"format": 1, "runtime": "colima"}
    config = json.loads(vm.launcher_config(home).read_text())
    assert vm_launch.read_config(vm.launcher_config(home)) == config
    assert config["profile"] == "nsf-search" and config["colima_home"] == str(home / ".local/share/neuroscifi/vm")
    assert config["docker_host"] == f"unix://{home}/.local/share/neuroscifi/vm/nsf-search/docker.sock"
    assert config["record"] == str(home / ".local/state/neuroscifi/run/search-m7.json")
    plist = home / "Library" / "LaunchAgents" / "neuroscifi.search-vm.plist"
    import plistlib
    agent = plistlib.loads(plist.read_bytes())
    assert agent["ProgramArguments"][1:] == ["-I", "-S", str(SEARCH / "vm_launch.py"), "vm", "--config",
                                             str(vm.launcher_config(home))]
    assert agent["ProgramArguments"][0] == sys.executable
    assert oct(vm.place("vm", home).stat().st_mode & 0o777) == "0o700"
    assert oct(vm.launcher_config(home).stat().st_mode & 0o777) == "0o600"
    assert vm.installed(home)


def test_docker_desktop_is_used_when_installed_and_colima_when_asked(home):
    app = home / "Applications" / "Docker.app" / "Contents" / "Resources" / "bin" / "docker"
    app.parent.mkdir(parents=True)
    app.write_text("#!/bin/sh\n")
    vm = runtime(home)
    assert vm.runtime(home) == cr.DOCKER_DESKTOP and vm.runtime_missing(home) == 0
    docker, env = vm.docker(home)
    assert docker == str(app) and env["DOCKER_HOST"] == f"unix://{home}/.docker/run/docker.sock"
    vm.configure(home, home / "searxng")
    assert not vm.launcher_config(home).exists() and not vm.colima_yaml(home).exists()    # no machine of its own
    assert runtime(home, environ={"NSF_SEARCH_RUNTIME": "colima"}).runtime(home) == cr.COLIMA
    vm.place("config", home).write_text(json.dumps({"format": 1, "runtime": "colima"}))
    assert runtime(home).runtime(home) == cr.COLIMA                                # the choice is kept


def test_the_machine_needs_virtualization_and_short_socket_paths(home, tmp_path):
    assert cr.hv_support(done(0, "1\n")) is None
    for answer in (done(0, "0\n"), done(1, "", "unknown oid"), done(0, "")):
        said = cr.hv_support(answer)
        assert said.startswith("the Linux virtual machine cannot start on this computer")
    vm = runtime(home)
    assert vm.path_too_long(home) is None
    deep = tmp_path / ("x" * 60)
    assert "too long for its sockets" in vm.path_too_long(deep)
    assert vm.path_too_long(Path("/Users/firstnamelastname")) is None              # a usual Mac account


def test_free_disk_is_read_from_the_engines_own_machine(home):
    assert cr.free_bytes_of_df((RECORDED / "df.txt").read_text()) == 5843272 * 1024
    assert cr.free_bytes_of_df("") is None and cr.free_bytes_of_df("Filesystem\n/dev x y z w") is None
    engine = Engine()
    vm = runtime(home, engine=engine)
    assert vm.engine_free(home) == 5843272 * 1024
    argv, env = engine.calls[-1]
    assert argv[1:] == ["ssh", "--profile", "nsf-search", "--", "df", "-Pk", "/var/lib/docker"]
    assert env["COLIMA_HOME"] == str(home / ".local/share/neuroscifi/vm") and "DOCKER_HOST" not in env


# ---- the service's states -------------------------------------------------------------------------------------------

def status(vm, home, run=None):
    return native_search.status("search", host_of(home, run), vm)


def test_a_mac_runner_without_virtualization_says_it_cannot_start_never_ready(home):
    vm = runtime(home)
    now = status(vm, home, Sysctl(hv="0"))
    assert now["state"] == "cannot_run" and "cannot start on this computer" in now["detail"]
    check = native_search.preflight("search", host_of(home, Sysctl(hv="0")), vm)
    assert not check["ok"] and check["code"] == "no_provider"


def test_the_states_from_not_installed_to_ready(home, monkeypatch):
    engine = Engine(box=None, image=False)
    vm = runtime(home, engine=engine)
    now = status(vm, home)
    assert now["state"] == "not_installed" and now["missing"]["image_bytes"] > 700 * 10 ** 6
    installed(vm, home)
    assert status(vm, home)["state"] == "stopped"
    running(vm, home)
    assert status(vm, home)["state"] == "not_installed"                            # its image is not pulled yet
    engine.image = True
    assert status(vm, home)["state"] == "stopped"                                  # the machine runs, no container
    engine.box = "running"
    assert status(vm, home)["state"] == "starting"                                 # not checked yet, still young
    record(vm, home, boot="other")
    assert status(vm, home)["state"] == "starting"                                 # checked before it started again
    record(vm, home)
    monkeypatch.setattr(native_search, "container", lambda host, native, url=None: Box(answers=True))
    now = status(vm, home)
    assert now["state"] == "ready" and "cannot reach this Mac's own services" in now["detail"]


def test_a_control_that_failed_blocks_search_with_a_plain_sentence(home):
    engine = Engine()
    vm = runtime(home, engine=engine)
    installed(vm, home)
    running(vm, home)
    record(vm, home, verdict="fail", detail="the search engine's container reached this Mac's own services: port 8811")
    now = status(vm, home)
    assert now["state"] == "cannot_run" and now["reason"] == "blocked"
    assert now["detail"].startswith("the search engine is blocked on this Mac: the search engine's container reached")
    assert "(decision D1)" in now["detail"]
    engine.box = "stopped"                                       # vm_launch stopped it: still blocked, not "stopped"
    assert status(vm, home)["reason"] == "blocked"


def test_an_old_machine_never_checked_is_blocked_not_ready(home):
    vm = runtime(home)
    installed(vm, home)
    running(vm, home, age=cr.START_WINDOW + 60)
    now = status(vm, home)
    assert now["state"] == "cannot_run" and "has not been checked since its virtual machine started" in now["detail"]


def test_docker_desktop_not_running_is_said_plainly(home):
    app = home / "Applications" / "Docker.app" / "Contents" / "Resources" / "bin" / "docker"
    app.parent.mkdir(parents=True)
    app.write_text("")
    vm = runtime(home, engine=Engine(answers=False))
    now = status(vm, home)
    assert now["state"] == "cannot_run" and "Docker Desktop is installed on this Mac but does not run" in now["detail"]


class Box:
    def __init__(self, answers=False):
        self.answers, self.started, self.stopped = answers, 0, 0

    def _answers(self):
        return self.answers

    def start(self, timeout=60.0):
        self.started += 1
        return {"started": True}

    def stop(self):
        self.stopped += 1
        return {"stopped": True}


@pytest.mark.parametrize("verdict,boot", [("pass", BOOT), ("fail", BOOT), ("cannot_check", BOOT),
                                          ("pass", "0ld00000-0000-4000-8000-000000000000"), ("pass", None)])
def test_the_control_runs_before_the_search_engine_starts_and_only_a_pass_of_this_boot_starts_it(home, monkeypatch,
                                                                                                 verdict, boot):
    """M1: the search engine never runs before the control passed for the machine's current boot."""
    engine = Engine(box=None)
    vm = runtime(home, engine=engine)
    installed(vm, home)
    running(vm, home)
    events = []

    class Ordered(Box):
        def start(self, timeout=60.0):
            events.append("start")
            return super().start(timeout)
    box = Ordered()
    monkeypatch.setattr(native_search, "container", lambda host, native, url=None: box)
    report = {"verdict": verdict, "detail": f"the control said {verdict}", "boot_id": boot}

    class Run(Sysctl):
        def __call__(self, argv, timeout):
            if "loopback.py" in " ".join(map(str, argv)):
                events.append("control")
            return super().__call__(argv, timeout)
    run = Run(control=report)
    out = native_search.ensure("search", host_of(home, run), vm, consent=True)
    control = [c for c in run.calls if "loopback.py" in " ".join(c)]
    assert control == [[sys.executable, "-I", "-S", str(SEARCH / "loopback.py"), "--config",
                        str(vm.launcher_config(home)), "--record", str(vm.record(home)), "--json"]]
    updates = [argv[1:] for argv, env in engine.calls if argv[1:2] == ["update"]]
    if verdict == "pass" and boot == BOOT:
        assert events == ["control", "start"] and out["status"] == "done" and out["state"] == "ready"
        assert updates == [["update", "--restart", "no", "neuroscifi-searxng"]]   # Docker never starts it alone
    else:
        assert events == ["control"] and box.started == 0 and updates == []
        assert out["status"] == "needs attention" and out["state"] == "cannot_run" and out["reason"] == "blocked"


def test_a_search_engine_whose_restart_policy_cannot_be_set_is_removed(home, monkeypatch):
    """L-new-1: left with the Spark's `unless-stopped`, it would start unchecked with the machine."""
    engine = Engine(box=None, update_fails=True)
    vm = runtime(home, engine=engine)
    installed(vm, home)
    running(vm, home)

    class Started(Box):
        def start(self, timeout=60.0):
            engine.box = "running"
            return super().start(timeout)
    monkeypatch.setattr(native_search, "container", lambda host, native, url=None: Started())
    out = native_search.ensure("search", host_of(home, Sysctl(control={"verdict": "pass", "detail": "passed",
                                                                       "boot_id": BOOT})), vm, consent=True)
    assert out["status"] == "needs attention" and out["state"] != "ready"
    assert "could not be set" in out["detail"] and "cannot update container" in out["detail"]
    assert engine.box is None and ["rm", "--force", "neuroscifi-searxng"] in [a[1:] for a, e in engine.calls]


def test_a_search_engine_left_running_is_stopped_when_the_control_does_not_pass(home, monkeypatch):
    engine = Engine(box="running")
    vm = runtime(home, engine=engine)
    installed(vm, home)
    running(vm, home)
    monkeypatch.setattr(native_search, "container", lambda host, native, url=None: Box())
    out = native_search.ensure("search", host_of(home, Sysctl(control={"verdict": "fail", "detail": "reached",
                                                                       "boot_id": BOOT})), vm, consent=True)
    assert out["reason"] == "blocked" and engine.box == "stopped"
    assert [argv[1:] for argv, env in engine.calls if argv[1:2] == ["stop"]] == [
        ["stop", "--time", "15", "neuroscifi-searxng"]]


def test_the_boot_id_is_the_machines_own_never_the_containers(home):
    """L4: read with `colima ssh` (NeuroSciFi's own machine), or a throwaway container on Docker Desktop."""
    engine = Engine()
    vm = runtime(home, engine=engine)
    assert vm.boot_id(home) == BOOT
    argv, env = engine.calls[-1]
    assert argv[1:] == ["ssh", "--profile", "nsf-search", "--", "cat", "/proc/sys/kernel/random/boot_id"]
    assert not any(a[1:2] == ["exec"] for a, e in engine.calls)
    app = home / "Applications" / "Docker.app" / "Contents" / "Resources" / "bin" / "docker"
    app.parent.mkdir(parents=True)
    app.write_text("")
    assert vm.boot_id(home) == BOOT
    argv, env = engine.calls[-1]
    assert argv[1:4] == ["run", "--rm", "--pull=never"] and "--network" in argv and native_search._image() in argv


def test_ensure_asks_before_downloading_and_fetches_the_programs_then_the_image(home, monkeypatch):
    engine = Engine(box=None, image=False, answers=False)                     # the machine does not run yet
    files = {"colima": b"c", "lima": _tgz({"bin/limactl": b"l"}), "docker": _tgz({"docker/docker": b"d"})}
    vm = runtime(home, engine=engine, fetch=fake_fetch(files))
    out = native_search.ensure("search", host_of(home), vm, consent=False)
    assert out["status"] == "needs attention" and "needs your yes" in out["detail"] and not vm.marker(home).exists()
    started = []
    def start(home, run):
        started.append(1)
        engine.answers = True
        return {"ok": True, "detail": "started"}
    monkeypatch.setattr(vm, "start", start)
    monkeypatch.setattr(native_search, "container", lambda host, native, url=None: Box())
    run = Sysctl(control={"verdict": "pass", "detail": "passed", "boot_id": BOOT})
    out = native_search.ensure("search", host_of(home, run), vm, consent=True)
    assert out["state"] == "ready" and vm.marker(home).exists() and started == [1]
    pulls = [argv for argv, env in engine.calls if argv[1:2] == ["pull"]]
    assert pulls == [[str(vm.bin(home, "docker")), "pull", "--", native_search._image()]]
    assert all(env["DOCKER_HOST"].endswith("/nsf-search/docker.sock") for argv, env in engine.calls
               if Path(argv[0]).name == "docker")


def test_too_little_disk_in_the_machine_stops_before_the_pull(home):
    engine = Engine(box=None, image=False, df="Filesystem 1024-blocks Used Available Capacity Mounted\n"
                                           "/dev/vdb1 8000000 7900000 100000 99% /var/lib/docker\n")
    vm = runtime(home, engine=engine)
    installed(vm, home)
    running(vm, home)
    out = native_search.ensure("search", host_of(home), vm, consent=True)
    assert out["status"] == "needs attention" and out["reason"] == "low_disk"
    assert not [argv for argv, env in engine.calls if argv[1:2] == ["pull"]]


def test_the_published_address_is_asked_of_the_machines_docker(home):
    vm = runtime(home)
    assert native_search.published(host_of(home), vm) == ["127.0.0.1:8888"]


def test_the_container_is_the_sparks_through_this_runtime(home):
    engine = Engine()
    vm = runtime(home, engine=engine)
    box = native_search.container(host_of(home), vm)
    from neuroscifi.webcortex.providers import searxng
    assert box.docker == str(vm.bin(home, "docker")) and (box.host, box.port) == ("127.0.0.1", searxng.DEFAULT_PORT)
    spark = searxng.Container(config_dir=box.config_dir)
    assert box.run_args() == spark.run_args()                       # the same flags, the same pinned image
    box.runner(["docker", "version"], capture_output=True, text=True, timeout=5)
    assert engine.calls[-1][1]["DOCKER_HOST"].endswith("/nsf-search/docker.sock")


# ---- the launcher ---------------------------------------------------------------------------------------------------

def launcher_config(home):
    vm = runtime(home)
    vm.configure(home, home / "searxng")
    return vm, vm_launch.read_config(vm.launcher_config(home))


def test_the_launcher_starts_colima_in_the_foreground_without_touching_the_persons_settings(home):
    vm, config = launcher_config(home)
    argv = vm_launch.start_argv(config)
    assert argv == [str(vm.bin(home, "colima")), "start", "--profile", "nsf-search", "--foreground",
                    "--activate=false", "--ssh-config=false", "--save-config=false"]
    env = loopback.vm_env(config)
    assert set(env) == {"PATH", "HOME", "COLIMA_HOME", "COLIMA_CACHE_HOME", "LIMA_HOME", "DOCKER_CONFIG"}
    for key in ("COLIMA_HOME", "COLIMA_CACHE_HOME", "LIMA_HOME", "DOCKER_CONFIG"):
        assert env[key].startswith(str(home / ".local/share/neuroscifi/vm")), key


class LaunchRun:
    """subprocess.run for the launcher: colima and docker of the machine. `box`: the container's state after the
    machine started (stopped: Docker does not start it on its own; None: no container); `answers_after`: how many
    `docker version` calls fail first."""

    def __init__(self, status=1, box="stopped", answers_after=0, boot=BOOT):
        self.status, self.box, self.answers_after, self.boot, self.calls = status, box, answers_after, boot, []

    def __call__(self, argv, **kw):
        self.calls.append([str(a) for a in argv])
        name, rest = Path(argv[0]).name, [str(a) for a in argv[1:]]
        if name == "colima" and rest[:1] == ["status"]:
            return done(self.status)
        if name == "colima" and rest[-1:] == ["/proc/sys/kernel/random/boot_id"]:
            return done(0, f"{self.boot}\n") if self.boot else done(255, "", "ssh failed")
        if name == "colima" and rest[:1] == ["ssh"]:
            return done(0, (RECORDED / "route.txt").read_text())
        if name == "docker" and rest[:1] == ["version"]:
            self.answers_after -= 1
            return done(0, "29.1.3\n") if self.answers_after < 0 else done(1, "", "Cannot connect")
        if name == "docker" and rest[:1] == ["inspect"]:
            if self.box is None:
                return done(1, "", "no such container")
            return done(0, f"{'true' if self.box == 'running' else 'false'} searxng\n")
        if name == "docker" and rest[:1] == ["start"]:
            self.box = "running"
        if name == "docker" and rest[:1] == ["stop"]:
            self.box = "stopped" if self.box else None
        return done(0)


def docker_calls(run, word):
    return [c[1:] for c in run.calls if Path(c[0]).name == "docker" and c[1:2] == [word]]


@pytest.mark.parametrize("verdict", ["pass", "fail", "cannot_check"])
def test_after_each_start_only_a_pass_of_the_control_starts_the_search_engine(home, verdict):
    vm, config = launcher_config(home)
    run = LaunchRun()
    seen = {}

    def control(docker, *, env, targets, run):
        seen.update(docker=docker, targets=targets, host=env["DOCKER_HOST"])
        return {"verdict": verdict, "detail": "said", "boot_id": "c0ntainer"}
    assert vm_launch.check_again(config, run=run, sleep=lambda s: None, control=control) == verdict
    assert seen == {"docker": str(vm.bin(home, "docker")), "targets": ["192.168.5.2"], "host": config["docker_host"]}
    kept = json.loads(Path(config["record"]).read_text())
    assert kept["verdict"] == verdict and kept["boot_id"] == BOOT and kept["container_boot_id"] == "c0ntainer"
    if verdict == "pass":
        assert docker_calls(run, "start") == [["start", "neuroscifi-searxng"]] and docker_calls(run, "stop") == []
    else:
        assert docker_calls(run, "start") == [] and run.box == "stopped"
        assert docker_calls(run, "stop") == [["stop", "--time", "15", "neuroscifi-searxng"]]


def test_a_search_engine_docker_started_on_its_own_is_stopped_before_the_control(home):
    vm, config = launcher_config(home)
    run = LaunchRun(box="running")
    states = []

    def control(*a, **k):
        states.append(run.box)
        return {"verdict": "pass", "detail": "said", "boot_id": "c"}
    assert vm_launch.check_again(config, run=run, sleep=lambda s: None, control=control) == "pass"
    assert states == ["stopped"] and run.box == "running"


def test_without_the_machines_boot_id_the_search_engine_is_not_started(home):
    vm, config = launcher_config(home)
    run = LaunchRun(boot=None)
    out = vm_launch.check_again(config, run=run, sleep=lambda s: None,
                                control=lambda *a, **k: {"verdict": "pass", "detail": "said", "boot_id": "c"})
    assert out == "no boot id" and docker_calls(run, "start") == [] and docker_calls(run, "stop")


def test_an_exception_in_the_check_stops_the_search_engine(home):
    """M2 (B): an exception never leaves the search engine running unchecked."""
    vm, config = launcher_config(home)
    run = LaunchRun(box="running")

    def control(*a, **k):
        raise RuntimeError("boom")
    with pytest.raises(RuntimeError):
        vm_launch.check_again(config, run=run, sleep=lambda s: None, control=control)
    # stopped before the control, and again on the way out (the finally: whatever may have started it meanwhile)
    assert run.box == "stopped" and docker_calls(run, "stop") == [["stop", "--time", "15", "neuroscifi-searxng"]] * 2

    def raising(config):
        raise RuntimeError("boom")
    import unittest.mock
    with unittest.mock.patch.object(vm_launch, "check_again", raising):
        assert vm_launch._checked(config) is None                  # the thread's own body never raises


def test_a_docker_that_answers_late_is_still_checked(home):
    """M2 (A): past READY_WINDOW the launcher keeps asking, more slowly, and never gives up."""
    vm, config = launcher_config(home)
    run = LaunchRun(answers_after=300)                              # 300 refusals, then it answers
    clock = iter(range(0, 10 ** 7, 5))
    slept = []
    out = vm_launch.check_again(config, run=run, sleep=slept.append, monotonic=lambda: next(clock),
                                control=lambda *a, **k: {"verdict": "pass", "detail": "said", "boot_id": "c"})
    assert out == "pass" and docker_calls(run, "start") == [["start", "neuroscifi-searxng"]]
    assert vm_launch.POLL in slept and vm_launch.SLOW_POLL in slept and len(slept) == 300


def test_a_machine_left_running_without_its_launcher_is_stopped_first(home):
    vm, config = launcher_config(home)
    run = LaunchRun(status=0)
    vm_launch.stop_left_running(config, run=run)
    assert [c[1:] for c in run.calls] == [["status", "--profile", "nsf-search"], ["stop", "--profile", "nsf-search"]]
    run = LaunchRun(status=1)
    vm_launch.stop_left_running(config, run=run)
    assert [c[1] for c in run.calls] == ["status"]


def test_no_container_yet_means_nothing_to_check(home):
    vm, config = launcher_config(home)
    assert vm_launch.check_again(config, run=LaunchRun(box=None), sleep=lambda s: None,
                                 control=lambda *a, **k: pytest.fail("no control without a container")) == "not running"


# ---- the control M7 (its logic; the real network is tests/test_search_guard.py) ------------------------------------

class Held:
    def __init__(self, ports):
        self.ports = list(ports)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def answering(self):
        return self.ports


def inside(tries, public, dns=()):
    def run(argv, **kw):
        spec = json.loads(kw["input"])
        assert argv == loopback.throwaway_argv("docker")          # a throwaway container, never the search engine
        assert spec["targets"][0] == "192.168.5.2" and set(spec["names"]) == set(loopback.NAMES)
        assert 80 in spec["ports"] and spec["dns_port"] == 53
        return done(0, json.dumps({"tries": tries, "public": public, "dns": list(dns), "resolved": {},
                                   "boot_id": "b"}) + "\n")
    return run


def test_the_control_runs_in_a_throwaway_container_of_the_same_image_with_the_search_engines_limits():
    from neuroscifi.webcortex.providers import searxng
    assert loopback.IMAGE == searxng.IMAGE
    argv = loopback.throwaway_argv("docker")
    assert argv[:4] == ["docker", "run", "--rm", "-i"] and argv[-3:-1] == [loopback.IMAGE, "-c"]
    assert "--publish" not in argv and "--volume" not in argv and "--name" not in argv
    real = searxng.Container(config_dir="/nowhere").run_args()
    flags = list(loopback.THROWAWAY)
    for flag, value in (("--user", None), ("--memory", None), ("--memory-swap", None), ("--cpus", None),
                        ("--pids-limit", None), ("--security-opt", None), ("--cap-drop", None)):
        assert flags[flags.index(flag) + 1] == real[real.index(flag) + 1], flag
    assert "--read-only" in flags and flags[flags.index("--network") + 1] == "bridge"
    assert {"192.168.5.1", "192.168.5.2", "192.168.5.3", "192.168.5.254"} <= set(loopback.GATEWAYS)


def test_the_gateways_http_api_counts_and_its_name_server_is_only_recorded():
    gw = [{"address": "192.168.5.2", "via": "gateway", "port": 80, "result": "connected"}]
    public = [{"host": "github.com", "result": "connected"}]
    report = loopback.control("docker", targets=["192.168.5.2"], run=inside(gw, public), listeners=Held)
    assert report["verdict"] == "fail" and "port 80" in report["detail"]
    dns = [{"address": "192.168.5.2", "via": "gateway", "port": 53, "result": "connected"}]
    closed = [dict(gw[0], result="timeout")]
    report = loopback.control("docker", targets=["192.168.5.2"], run=inside(closed, public, dns), listeners=Held)
    assert report["verdict"] == "pass" and report["dns"] == dns


@pytest.mark.parametrize("tries,public,verdict", [
    ([{"address": "192.168.5.2", "via": "gateway", "port": 8811, "result": "timeout"}],
     [{"host": "github.com", "result": "connected"}], "pass"),
    ([{"address": "192.168.5.2", "via": "gateway", "port": 8811, "result": "connected"}],
     [{"host": "github.com", "result": "connected"}], "fail"),
    ([{"address": "192.168.5.2", "via": "gateway", "port": 8811, "result": "timeout"}],
     [{"host": "github.com", "result": "timeout"}], "cannot_check"),
])
def test_the_verdict_needs_every_path_closed_and_the_internet_open(tries, public, verdict):
    report = loopback.control("docker", targets=["192.168.5.2"], run=inside(tries, public), listeners=Held)
    assert report["verdict"] == verdict and report["boot_id"] == "b"


def test_a_container_that_cannot_be_asked_is_never_a_pass():
    report = loopback.control("docker", run=lambda argv, **kw: done(1, "", "No such container"), listeners=Held)
    assert report["verdict"] == "cannot_check" and "No such container" in report["detail"]
    report = loopback.control("docker", run=lambda argv, **kw: done(0, "not json"), listeners=Held)
    assert report["verdict"] == "cannot_check"


def test_the_gateway_is_read_from_the_machine(home):
    vm, config = launcher_config(home)
    assert loopback.vm_gateways(config, run=LaunchRun()) == ["192.168.5.2"]
    assert loopback.vm_gateways(config, run=lambda argv, **kw: done(1)) == []


def test_the_record_is_written_for_the_owner_only(tmp_path):
    path = tmp_path / "run" / "search-m7.json"
    loopback.write_record(path, {"verdict": "pass"})
    assert json.loads(path.read_text()) == {"verdict": "pass"} and oct(path.stat().st_mode & 0o777) == "0o600"


# ---- on this computer: the adapters say why, never "ready" ----------------------------------------------------------

def test_through_the_stack_a_mac_without_virtualization_is_never_ready(home):
    real = select.build("darwin")
    with machine.use(real):
        host = host_of(home, Sysctl(hv="0"))
        assert services.status("search", host)["state"] == "cannot_run"
        assert "cannot start on this computer" in services.preflight("search", host)["detail"]


def test_the_acceptance_script_runs_the_same_control():
    script = (ROOT / "scripts" / "acceptance_mac" / "search_loopback.py").read_text()
    assert "loopback.py" in script and "AM-6.11" in script
    assert '"mount"' in script and "outside_before" in script and "outside_after" in script and '"dns"' in script


# ---- `nsf services probe search` and `nsf web searxng start` on a Mac -------------------------------------------------

def probe_report():
    return {"services": [{"service": "search", "state": "running", "endpoints": {}, "results": [
        {"row": "Q1", "endpoint": "search", "status": "pass", "required": True, "detail": "", "shape": {}, "ms": 1}]}],
        "summary": {}, "required_not_passed": [], "exit": 0}


@pytest.mark.parametrize("verdict,code,stopped", [("pass", 0, 0), ("fail", 3, 1), ("cannot_check", 4, 1)])
def test_the_probe_adds_the_control_as_a_required_check_and_a_failure_stops_search(home, monkeypatch, verdict, code,
                                                                                   stopped):
    from neuroscifi.stack import cli as stack_cli
    vm = runtime(home)
    box = Box()
    monkeypatch.setattr(services, "_native", lambda name, host: vm)
    monkeypatch.setattr(native_search, "control", lambda host, native: {"verdict": verdict, "detail": "said"})
    monkeypatch.setattr(native_search, "container", lambda host, native, url=None: box)
    report = probe_report()
    stack_cli._mac_control(report)
    row = report["services"][0]["results"][-1]
    assert (row["row"], row["status"], row["required"]) == ("M7", verdict, True) and report["exit"] == code
    assert box.stopped == stopped
    from neuroscifi.stack import contract
    monkeypatch.setattr(contract, "load_rows", lambda: {"rows": []})
    opening = contract.plain(report)[1]
    assert "only a search engine that fails the control M7 is stopped" in opening and "stopped or changed" not in opening
    assert report["required_not_passed"] == ([] if verdict == "pass" else ["M7:search"])


def test_the_probe_adds_nothing_on_linux(monkeypatch):
    from neuroscifi.stack import cli as stack_cli
    monkeypatch.setattr(services, "_native", lambda name, host: None)
    report = probe_report()
    stack_cli._mac_control(report)
    assert report == probe_report()


def test_searxng_start_on_a_mac_goes_through_the_service_and_its_control(monkeypatch):
    """`nsf web searxng start|stop` on a Mac: `nsf services start|stop search` in its own process (M7 first)."""
    import subprocess
    from neuroscifi.instance.errors import ValidationError
    from neuroscifi.webcortex import cli as wcli
    asked, answer = [], {}

    def run(argv, **kw):
        asked.append(argv)
        assert kw["timeout"] == wcli.MAC_SERVICE_TIMEOUT and kw["stdin"] is subprocess.DEVNULL
        return done(answer.get("code", 0), json.dumps({"results": [answer["result"]]}) if "result" in answer else "",
                    answer.get("stderr", ""))
    monkeypatch.setattr(subprocess, "run", run)
    answer.update(result={"state": "cannot_run", "detail": "the search engine is blocked on this Mac: said",
                          "fix": "nsf x"}, code=3)
    with pytest.raises(ValidationError, match="blocked on this Mac: said .then: nsf x."):
        wcli._mac_search_start("/d/b.db")
    assert asked == [[sys.executable, "-P", "-m", "neuroscifi.cli", "services", "start", "search", "--json", "--db",
                      "/d/b.db"]]
    answer.update(result={"state": "ready", "detail": "ready"}, code=0)
    assert wcli._mac_search_start(None)["service"] == "ready" and asked[-1][-1] == "--json"
    assert wcli._mac_service("stop", None)["detail"] == "ready" and asked[-1][5] == "stop"
    answer.clear()
    answer.update(code=1, stderr="Traceback\nRuntimeError: boom")
    with pytest.raises(ValidationError, match="gave no answer .nsf services start search: exit status 1: RuntimeError"):
        wcli._mac_search_start(None)
    from neuroscifi import machine
    for adapters, mac in (("darwin", True), ("linux", False), ("unsupported", False)):
        with machine.use(machine.Machine(kernel=adapters, adapters=adapters, facts=None, isolation=None)):
            assert wcli._mac_search() is mac


def test_the_web_command_never_imports_the_stack():
    """webcortex.cli lies in the import closure of the MCS session (acceptance/mcs/pinned.py ENTRY); the stack does
    not, and must not join it through the Mac's search start (the closure's pinned refusals, tests/acceptance)."""
    import ast
    tree = ast.parse((ROOT / "src" / "neuroscifi" / "webcortex" / "cli.py").read_text())
    stack = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = ("." * node.level) + (node.module or "")
            if module in ("..stack", "neuroscifi.stack") or module.startswith(("..stack.", "neuroscifi.stack.")) or \
                    (module == ".." and any(n.name == "stack" for n in node.names)):
                stack.append(node.lineno)
        elif isinstance(node, ast.Import) and any(n.name.startswith("neuroscifi.stack") for n in node.names):
            stack.append(node.lineno)
    assert stack == []


# ---- the workflow, the installer's list and the documents ------------------------------------------------------------

def test_the_search_workflow_runs_actions_by_commit_and_never_says_ready_on_a_runner():
    text = (ROOT / ".github" / "workflows" / "macos-search.yml").read_text()
    uses = re.findall(r"^\s*- uses: (\S+)(.*)$", text, re.M)
    assert uses and all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref) and re.fullmatch(r" # v\d+\.\d+\.\d+", note)
                        for ref, note in uses), uses
    pin = re.search(r"^UV_PIN=(\S+)$", (ROOT / "scripts" / "install" / "install.sh").read_text(), re.M).group(1)
    assert f'version: "{pin}"' in text and "branches: [mac-search]" in text and "persist-credentials: false" in text
    assert "${{" not in re.sub(r"^\s*(group|SETUP_PYTHON): .*$", "", text, flags=re.M)
    assert 'status["state"] != "ready"' in text and "the Linux virtual machine cannot start on this computer" in text
    assert "kern.hv_support" in text and "tests/test_macos_search.py" in text
    assert "brew install" not in text


def test_one_environment_for_colima_everywhere(home, monkeypatch):
    """L6: setup, the launcher and the control (loopback.py), and nsf uninstall run Colima with the same folders."""
    from neuroscifi import uninstall_cli
    vm, config = launcher_config(home)
    ours = vm.vm_env(home)
    assert set(ours) == {"PATH", "HOME", "COLIMA_HOME", "COLIMA_CACHE_HOME", "LIMA_HOME", "DOCKER_CONFIG"}
    assert ours["DOCKER_CONFIG"] == str(home / ".local/share/neuroscifi/vm/_docker")
    assert loopback.vm_env(config) == ours
    seen = {}
    monkeypatch.setattr(uninstall_cli, "account_home", lambda: home)
    monkeypatch.setattr(uninstall_cli.subprocess, "run",
                        lambda argv, **kw: seen.update(kw["env"]) or done(0))
    folder = vm.place("vm", home)
    vm.bin(home, "colima").parent.mkdir(parents=True, exist_ok=True)
    vm.bin(home, "colima").write_text("")
    assert uninstall_cli.delete_vm(folder) is None
    assert seen == ours
