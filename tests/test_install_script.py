"""scripts/install/install.sh, the one-line installer (docs/install/VALIDATION.md has the clean-container runs).

The script runs with a PATH of shims (uname, nvidia-smi, docker, df, curl, uv, sysctl and the app's own nsf) and a
short list of the host's basic tools, so each case decides what the computer looks like; /proc/meminfo and
/etc/dgx-release come from NSF_INSTALL_SYSROOT, the script's one hook for tests. git is the real one, against a tiny
local repository that stands in for NeuroSciFi. Every case runs under `sh`, and under dash and busybox ash when they
are on PATH (Debian's and Alpine's /bin/sh). Each run gets a new session, so it has no terminal unless the case gives
it one (a pty)."""
import hashlib
import json
import re
import os
from pathlib import Path
import select
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "install" / "install.sh"
TOOLS = ("awk", "sed", "grep", "cat", "mkdir", "rm", "mv", "ln", "chmod", "date", "tr", "head", "tail", "dirname",
         "basename", "id", "tar", "gzip", "mktemp", "cp", "touch", "readlink", "env", "ls", "sleep", "sh", "git",
         "sha256sum", "du", "rmdir", "find")
GIB_KB = 1024 * 1024
SCHEMA = {"os", "arch", "machine", "machine_label", "memory_gib", "disk_free_gb", "gpu", "docker", "cdi", "python312",
          "uv", "git", "network", "recommend", "reasons", "fixes", "existing"}


def _shells():
    found = [("sh", ["sh"])]
    if shutil.which("dash"):
        found.append(("dash", [shutil.which("dash")]))
    if shutil.which("busybox") and _busybox_follows_path(shutil.which("busybox")):
        found.append(("busybox", [shutil.which("busybox"), "sh"]))
    return found


def _busybox_follows_path(busybox) -> bool:
    """A busybox built to prefer its own applets (Ubuntu's, as on the CI runner) runs its uname, df and the rest
    instead of the fakes on PATH, so it would test the runner, not the fake machine: such a busybox is left out."""
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        fake = os.path.join(folder, "uname")
        with open(fake, "w") as out:
            out.write("#!/bin/sh\necho FAKE\n")
        os.chmod(fake, 0o755)
        done = subprocess.run([busybox, "sh", "-c", "uname"], capture_output=True, text=True, timeout=10,
                              env={**os.environ, "PATH": folder + os.pathsep + os.environ.get("PATH", "")})
    return done.stdout.strip() == "FAKE"


SHELLS = _shells()

# ---- the shims ------------------------------------------------------------------------------------------------------

UNAME = """#!/bin/sh
case $1 in -s) echo "$FAKE_OS" ;; -m) echo "$FAKE_ARCH" ;; *) echo "$FAKE_OS" ;; esac
"""
NVIDIA_SMI = """#!/bin/sh
echo "$FAKE_GPU"
exit "${FAKE_GPU_EXIT:-0}"
"""
# FAKE_DOCKER_KIND=podman: podman-docker's docker; rootless: a rootless daemon's socket; FAKE_DOCKER_ROOT: its folder
DOCKER = """#!/bin/sh
echo "docker $*" >> "$FAKE_LOG"
if [ "$1" = ps ]; then for name in ${FAKE_DOCKER_PS:-}; do echo "$name"; done; exit 0; fi
if [ "$1" = --version ]; then
  if [ "$FAKE_DOCKER_KIND" = podman ]; then echo 'podman version 5.2.2'; else echo 'Docker version 28.3.0'; fi
  exit 0
fi
sock=unix:///var/run/docker.sock
[ "$FAKE_DOCKER_KIND" = rootless ] && sock=unix:///run/user/1000/docker.sock
case $FAKE_DOCKER in
  usable) dev='[]'
          [ "$FAKE_CDI" = 1 ] && dev='[{"Source":"cdi","ID":"nvidia.com/gpu=all"}]'
          echo "{\\"ServerVersion\\":\\"28.3.0\\",\\"DockerRootDir\\":\\"${FAKE_DOCKER_ROOT:-/var/lib/docker}\\",\\"DiscoveredDevices\\":$dev}" ;;
  no-permission) echo 'permission denied while trying to connect to the Docker daemon socket' >&2; exit 1 ;;
  *) echo "Cannot connect to the Docker daemon at $sock. Is the docker daemon running?" >&2; exit 1 ;;
esac
"""
# free disk: FAKE_DISK_KB, or FAKE_DOCKER_DISK_KB for Docker's own folder (a path with "docker-root" in it)
DF = """#!/bin/sh
for a in "$@"; do at=$a; done
kb=$FAKE_DISK_KB
case $at in *docker-root*) kb=${FAKE_DOCKER_DISK_KB:-$FAKE_DISK_KB} ;; esac
echo "Filesystem 1024-blocks Used Available Capacity Mounted on"
echo "/dev/fake 999999999 1 $kb 1% /"
"""
SYSCTL = """#!/bin/sh
case $2 in hw.model) echo "${FAKE_HW_MODEL:-Mac14,13}" ;; *) echo 68719476736 ;; esac
"""
# a Mac's model name (FAKE_MODEL_NAME), or a system_profiler that says nothing
SYSTEM_PROFILER = """#!/bin/sh
[ -n "$FAKE_MODEL_NAME" ] || exit 1
printf 'Hardware:\\n\\n    Hardware Overview:\\n\\n      Model Name: %s\\n      Chip: Apple M3 Ultra\\n' "$FAKE_MODEL_NAME"
"""
# reachability (-w) answers by FAKE_NET; downloads: the uv installer, GitHub's archive of the app and the qualified
# commit's release archive (FAKE_RELEASE_ASSET)
CURL = """#!/bin/sh
url='' out='' probe=0
while [ $# -gt 0 ]; do
  case $1 in -o) out=$2; shift ;; -w) probe=1; shift ;; http*) url=$1 ;; esac
  shift
done
echo "curl $url" >> "$FAKE_LOG"
if [ "$FAKE_NET" = down ]; then [ $probe = 1 ] && printf 000; exit 6; fi
if [ $probe = 1 ]; then
  case "$FAKE_NET:$url" in nohf:*huggingface*|noindex:*/simple*) printf 000; exit 6 ;; esac
  case "${FAKE_LOCAL_MODEL:-none}:$url" in
    ollama:*127.0.0.1:11434*|lmstudio:*127.0.0.1:1234/*) printf 200; exit 0 ;;
    *:*127.0.0.1*) printf 000; exit 7 ;;
  esac
  printf 200; exit 0
fi
case $url in
  https://astral.sh/uv/*/install.sh) cp "$FAKE_UV_INSTALLER" "$out" ;;
  https://codeload.github.com/*) cp "$FAKE_TARBALL" "$out" ;;
  https://github.com/*/releases/download/source-*) cp "$FAKE_RELEASE_ASSET" "$out" ;;
  *) exit 22 ;;
esac
"""
# uv: `venv` makes a Python that says 3.12; `pip install` (slow with FAKE_PIP_SLEEP) puts the app's nsf beside it
UV = """#!/bin/sh
echo "uv $*" >> "$FAKE_LOG"
case $1 in
  --version) echo "uv 0.9.9" ;;
  python) exit 1 ;;
  venv) for a in "$@"; do last=$a; done
        mkdir -p "$last/bin"
        printf '#!/bin/sh\\ncase "$2" in *platform*) echo 3.12.9 ;; esac\\nexit 0\\n' > "$last/bin/python"
        chmod +x "$last/bin/python" ;;
  pip) py=''
       while [ $# -gt 0 ]; do [ "$1" = --python ] && py=$2; shift; done
       [ "$FAKE_PIP" = fail ] && { echo 'network error' >&2; exit 2; }
       echo pip-started >> "$FAKE_LOG"
       # The interruption fixture waits in this process. An orphaned sleep
       # would keep the test pipe open after the installer had already exited.
       if [ -n "$FAKE_PIP_SLEEP" ]; then exec sleep "$FAKE_PIP_SLEEP"; fi
       cp "$FAKE_NSF" "$(dirname "$py")/nsf" && chmod +x "$(dirname "$py")/nsf" ;;
esac
"""
# the app's nsf: setup writes a record (or not), check prints a first answer; exit codes from the case
NSF = """#!/bin/sh
echo "nsf $*" >> "$FAKE_LOG"
case $1 in
  --version) echo "nsf 0.7.0" ;;
  setup) if [ "$FAKE_SETUP_RECORD" != 0 ]; then
           profile=core
           [ "$FAKE_SETUP_RECORD" = full ] && profile=full
           case " $* " in *" --core "*) profile=core ;; *" --full "*) profile=full ;; esac
           mkdir -p "$HOME/.config/neuroscifi"
           printf '{\\n  "db": "%s",\\n  "profile": "%s",\\n  "version": 2\\n}\\n' \\
             "$HOME/.local/share/neuroscifi/individual.sqlite" "$profile" > "$HOME/.config/neuroscifi/setup.json"
         fi
         echo "nsf setup ran"; exit "${FAKE_SETUP_EXIT:-0}" ;;
  check) echo "NeuroSciFi check: is it ready for its first question?"; echo "Your Neuro agent: Hello."
         exit "${FAKE_CHECK_EXIT:-0}" ;;
  start) echo "nsf start ran"; [ -t 0 ] && echo "start has a terminal"; exit "${FAKE_START_EXIT:-0}" ;;
  uninstall) [ "${FAKE_NSF_OLD:-0}" = 1 ] && { echo "nsf: invalid choice: 'uninstall'" >&2; exit 2; }
             [ "$2" = --help ] && exit 0
             echo "nsf uninstall ran"; [ -t 0 ] && echo "uninstall has a terminal"; exit "${FAKE_UNINSTALL_EXIT:-0}" ;;
esac
"""


def _write(path: Path, text: str, mode=0o755):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(mode)


def _git(*args, cwd=None):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.org"}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


def _script_for(path: Path, uv_installer: Path):
    """A copy of the installer whose pinned sha256 is that of the test's own uv installer (the one change)."""
    text = SCRIPT.read_text()
    pinned = next(line for line in text.splitlines() if line.startswith("UV_INSTALLER_SHA256="))
    digest = hashlib.sha256(uv_installer.read_bytes()).hexdigest()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.replace(pinned, f"UV_INSTALLER_SHA256={digest}"))


def _app_tree(where: Path, version="1"):
    where.mkdir(parents=True, exist_ok=True)
    (where / "pyproject.toml").write_text(f'[project]\nname = "neuroscifi"\nversion = "0.7.{version}"\n')
    (where / "src" / "neuroscifi").mkdir(parents=True, exist_ok=True)
    (where / "src" / "neuroscifi" / "cli.py").write_text(f"VERSION = {version}\n")
    (where / ".gitignore").write_text(".venv/\n")


class Machine:
    """One fake computer: a home folder, the shims, the stand-in repository, and how each fact reads."""

    def __init__(self, base: Path, shell):
        self.base, self.shell = base, shell
        self.home = base / "h"
        self.home.mkdir()
        self.shims = base / "b"
        self.sysroot = base / "r"
        self.log = base / "calls.log"
        self.log.write_text("")
        self.repo = base / "repo"
        _app_tree(self.repo)
        _git("init", "-q", "-b", "main", str(self.repo))
        _git("add", "-A", cwd=self.repo)
        _git("commit", "-q", "-m", "one", cwd=self.repo)
        self.impl = base / "impl"
        _write(self.impl / "uv-install.sh", '#!/bin/sh\nmkdir -p "$UV_INSTALL_DIR" && cp "$FAKE_UV" "$UV_INSTALL_DIR/uv" '
               '&& chmod +x "$UV_INSTALL_DIR/uv"\n')
        self.script = base / "install.sh"         # outside any NeuroSciFi folder, as a downloaded script is
        _script_for(self.script, self.impl / "uv-install.sh")
        for name in TOOLS:
            found = shutil.which(name)
            if found:
                (self.shims / name).parent.mkdir(parents=True, exist_ok=True)
                (self.shims / name).symlink_to(found)
        _write(self.impl / "uv", UV)
        _write(self.impl / "nsf", NSF)
        for name, text in (("uname", UNAME), ("docker", DOCKER), ("df", DF), ("curl", CURL), ("sysctl", SYSCTL),
                           ("nvidia-smi", NVIDIA_SMI), ("system_profiler", SYSTEM_PROFILER)):
            _write(self.shims / name, text)
        self.env = {"FAKE_OS": "Linux", "FAKE_ARCH": "x86_64", "FAKE_GPU": "", "FAKE_DOCKER": "missing",
                    "FAKE_CDI": "1", "FAKE_DISK_KB": str(500 * 1000 ** 2), "FAKE_NET": "up"}
        self.memory(16)

    def memory(self, gib):
        _write(self.sysroot / "proc" / "meminfo", f"MemTotal:       {int(gib * GIB_KB)} kB\nMemFree: 1 kB\n", 0o644)

    def without(self, *names):
        for name in names:
            (self.shims / name).unlink()

    def with_uv(self):
        _write(self.shims / "uv", UV)

    def environ(self, **extra):
        docker = self.shims / "docker"                  # FAKE_DOCKER=missing: no docker command at all
        if self.env["FAKE_DOCKER"] == "missing" and docker.exists():
            docker.unlink()
        elif self.env["FAKE_DOCKER"] != "missing" and not docker.exists():
            _write(docker, DOCKER)
        env = {"HOME": str(self.home), "PATH": str(self.shims), "LANG": "C", "NSF_INSTALL_SYSROOT": str(self.sysroot),
               "FAKE_LOG": str(self.log), "FAKE_UV": str(self.impl / "uv"), "FAKE_NSF": str(self.impl / "nsf"),
               "FAKE_UV_INSTALLER": str(self.impl / "uv-install.sh"),
               **self.env}
        env.update({k: str(v) for k, v in extra.items()})
        return env

    def run(self, *args, timeout=60, **extra):
        done = subprocess.run([*self.shell, str(self.script), *args], env=self.environ(**extra), cwd=self.base,
                              capture_output=True, text=True, timeout=timeout, start_new_session=True)
        return done.returncode, done.stdout + done.stderr

    def check(self, *args, **extra):
        code, text = self.run("--check", "--json", *args, **extra)
        return code, json.loads(text.splitlines()[-1]) if text.strip().startswith("{") else text

    def calls(self):
        return self.log.read_text().splitlines()

    def install(self, *args, **extra):
        return self.run("--repo", str(self.repo), "--yes", "--no-start", *args, **extra)

    @property
    def app(self):
        return self.home / ".local" / "share" / "neuroscifi" / "app"

    @property
    def state(self):
        return self.home / ".local" / "state" / "neuroscifi"


@pytest.fixture(params=SHELLS, ids=[name for name, _ in SHELLS])
def machine(request, tmp_path):
    m = Machine(tmp_path, request.param[1])
    m.without("nvidia-smi")
    return m


def nvidia(m, name="NVIDIA RTX 6000 Ada Generation"):
    _write(m.shims / "nvidia-smi", NVIDIA_SMI)
    m.env["FAKE_GPU"] = name


def spark(m):
    """the reference machine: a DGX Spark's GB10 on aarch64 (the reasons for a core install are tested on it, where
    nothing else stands in the standard install's way)"""
    nvidia(m, "NVIDIA GB10")
    m.env["FAKE_ARCH"] = "aarch64"


def tree(root: Path) -> dict:
    return {str(p.relative_to(root)): p.stat().st_mode for p in sorted(root.rglob("*"))}


# ---- Prepare: what each computer is offered ----------------------------------------------------------------------

def test_a_dgx_spark_is_recommended_the_standard_install_as_the_reference_machine(machine):
    nvidia(machine, "NVIDIA GB10")
    machine.env.update(FAKE_ARCH="aarch64", FAKE_DOCKER="usable")
    machine.memory(119.7)
    code, report = machine.check()
    assert code == 0 and set(report) == SCHEMA
    assert (report["machine"], report["machine_label"], report["recommend"]) == ("dgx-spark", "NVIDIA DGX Spark",
                                                                                 "standard")
    assert report["gpu"] == {"nvidia": True, "name": "NVIDIA GB10"} and report["cdi"] is True
    assert report["memory_gib"] == 120 and report["disk_free_gb"] == 512 and report["arch"] == "aarch64"
    assert "the reference machine" in report["reasons"][0] and report["fixes"] == []


def test_dgx_release_alone_names_the_spark(machine):
    nvidia(machine, "NVIDIA Graphics Device")
    machine.env.update(FAKE_ARCH="aarch64", FAKE_DOCKER="usable")
    _write(machine.sysroot / "etc" / "dgx-release", 'DGX_NAME="DGX Spark"\n', 0o644)
    machine.memory(128)
    assert machine.check()[1]["machine"] == "dgx-spark"


def test_a_spark_with_64_gib_still_gets_the_standard_install(machine):
    spark(machine)
    machine.env.update(FAKE_DOCKER="usable")
    machine.memory(62.6)                 # what a computer sold with 64 GiB shows
    assert machine.check()[1]["recommend"] == "standard"


NOT_MEASURED = "the standard install is run and measured only on the NVIDIA DGX Spark; to try it here: --standard"


def test_another_linux_computer_with_nvidia_gets_the_core_install_and_the_way_to_try_the_standard(machine):
    nvidia(machine)
    machine.env.update(FAKE_DOCKER="usable")
    machine.memory(128)
    code, report = machine.check()
    assert code == 0 and report["machine"] == "linux-nvidia" and report["recommend"] == "core"
    assert report["reasons"] == [NOT_MEASURED] and report["fixes"] == []
    assert report["docker"] == "usable" and report["gpu"]["name"] == "NVIDIA RTX 6000 Ada Generation"
    code, text = machine.run("--check")
    assert code == 0 and "the core install: NeuroSciFi without its four services, because" in text
    assert f"- {NOT_MEASURED}" in text and text.rstrip().endswith("install.sh | sh")
    code, text = machine.run("--check", "--standard")
    assert code == 0 and text.rstrip().endswith("| sh -s -- --standard")


def test_standard_asks_for_the_standard_install_where_it_is_not_recommended_and_says_why(machine):
    nvidia(machine)
    machine.env.update(FAKE_DOCKER="not-running")
    machine.memory(128)
    code, text = machine.install("--standard")
    assert code == 0, text
    assert setup_call(machine).startswith("nsf setup --full --yes")
    assert "Recommended     the core install: NeuroSciFi without its four services, because" in text
    assert f"- {NOT_MEASURED}" in text and "- Docker is installed, but it is not running" in text
    assert "Installing      the standard install, as you chose with --standard, although it is not recommended " \
           "here:" in text and "the reasons are under Recommended above" in text
    assert "(with --full: the standard install you asked for, which is not recommended on this computer)" in text


def test_standard_on_the_spark_is_the_recommended_install_said_as_chosen(machine):
    standard_machine(machine)
    code, text = machine.install("--standard")
    assert code == 0, text
    assert "Installing      the standard install (you chose --standard)" in text
    assert setup_call(machine).startswith("nsf setup --full --yes")


def test_core_and_standard_together_are_refused_and_nothing_changes(machine):
    standard_machine(machine)
    for args in (("--core", "--standard"), ("--standard", "--core"), ("--check", "--standard", "--core")):
        code, text = machine.install(*args)
        assert code == 2 and "--core and --standard ask for two different installs: choose one" in text
    assert not machine.app.exists() and not machine.state.exists()


def test_linux_without_a_gpu_gets_the_core_install_with_the_reason(machine):
    code, report = machine.check()
    assert code == 0 and (report["machine"], report["recommend"]) == ("linux", "core")
    assert report["gpu"] == {"nvidia": False, "name": None} and report["docker"] == "missing"
    assert report["reasons"] == ["no NVIDIA GPU was found: the local model, memory by meaning and voice need one"]
    code, text = machine.run("--check")
    assert code == 0 and "the core install: NeuroSciFi without its four services, because" in text
    assert "no NVIDIA GPU was found" in text and "nothing was changed" in text


def test_prepare_says_what_runs_here_what_may_leave_and_what_works_at_once(machine):
    """v1 R-d: before any download, Prepare says what runs on this computer, what may leave it (web research only;
    research on its own on by default, and how to decline it), what is optional and what works right away."""
    code, text = machine.run("--check")
    assert code == 0, text
    prepare = " ".join(text[text.index("Prepare"):].split())
    for words in ("Runs here your individual and everything it remembers",
                  "May leave only web research: its searches go to search engines and public catalogues",
                  "it reads the sites they find. Research on its own is on by default: decline it with --without "
                  "autonomy (or later: nsf web autonomy disable). Nothing else leaves unless you turn it on",
                  "Optional each service", "Works at once nsf check runs an example task on this computer, with no "
                  "model, key, phone or service"):
        assert words in prepare
    assert prepare.index("May leave") < prepare.index("nothing was changed")


def test_docker_closed_to_the_account_gives_the_core_install_and_the_usermod_fix(machine):
    spark(machine)
    machine.env.update(FAKE_DOCKER="no-permission")
    machine.memory(128)
    code, report = machine.check()
    assert report["docker"] == "no-permission" and report["recommend"] == "core"
    assert "Docker is installed, but your account may not use it yet" in report["reasons"]
    assert report["fixes"] == ["sudo usermod -aG docker $USER   (then log out and in again, and add the services: "
                               "nsf setup --full)"]
    machine.env.update(FAKE_DOCKER="not-running")
    assert machine.check()[1]["docker"] == "not-running"


def test_docker_without_the_gpu_device_gives_the_core_install_and_the_cdi_fix(machine):
    spark(machine)
    machine.env.update(FAKE_DOCKER="usable", FAKE_CDI="0")
    machine.memory(128)
    report = machine.check()[1]
    assert report["cdi"] is False and report["recommend"] == "core"
    assert any("nvidia-ctk cdi generate" in fix for fix in report["fixes"])


def test_low_memory_gives_the_core_install_with_the_number(machine):
    spark(machine)
    machine.env.update(FAKE_DOCKER="usable")
    machine.memory(32)
    report = machine.check()[1]
    assert report["recommend"] == "core" and "32 GiB memory: the services hold about 54 GiB" in report["reasons"]


def test_low_disk_is_refused_with_the_number_and_nothing_is_installed(machine):
    machine.env["FAKE_DISK_KB"] = str(2 * 1000 ** 2)
    code, report = machine.check()
    assert code == 2 and any("only 2 GB of disk is free" in r for r in report["reasons"])
    code, text = machine.install()
    assert code == 2 and "Prepare stopped: only 2 GB of disk is free" in text
    assert "the core install needs about 3 GB" in text and "Fix" in text and "install.log" in text
    assert not machine.app.exists() and not (machine.state / "install.json").exists()
    machine.env["FAKE_DISK_KB"] = str(60 * 10 ** 9 // 1024)
    spark(machine)
    machine.env.update(FAKE_DOCKER="usable")
    machine.memory(128)
    report = machine.check()[1]
    reason = next(r for r in report["reasons"] if r.startswith("60 GB free at ~"))
    assert report["recommend"] == "core" and reason.endswith(
        ": the standard install needs about 110 GB free (a 94 GB download and room to work)")


def mac(m, name="Mac Studio", hw_model="Mac15,14", arch="arm64"):
    m.env.update(FAKE_OS="Darwin", FAKE_ARCH=arch, FAKE_MODEL_NAME=name, FAKE_HW_MODEL=hw_model)
    (m.sysroot / "proc" / "meminfo").unlink()


BETA = "Beta only on Mac Studio: built for it, not yet verified on a real Mac Studio, no guarantee"


def test_a_mac_studio_gets_the_core_install_as_a_beta_without_docker_or_the_gpu_looked_for(machine):
    mac(machine)
    _write(machine.shims / "nvidia-smi", NVIDIA_SMI)
    machine.env.update(FAKE_DOCKER="usable", FAKE_GPU="NVIDIA GB10")
    code, report = machine.check()
    assert code == 0 and set(report) == SCHEMA
    assert report["os"] == "macos" and report["arch"] == "aarch64" and report["memory_gib"] == 64
    assert report["machine"] == "mac" and report["machine_label"] == "Mac Studio" and report["recommend"] == "core"
    assert report["reasons"] == [
        "memory by meaning, speech recognition and synthesis, the search engine, the local model (96 GiB of memory or "
        "more) and the vision model (36 GiB or more) run on a Mac (beta), added after the install with: nsf setup "
        "--with memory, nsf setup --with voice, nsf setup --with search, nsf setup --with model, nsf setup --with "
        "vision"]
    assert report["gpu"]["nvidia"] is False and report["docker"] == "missing"      # not looked for on a Mac
    assert not any(c.startswith("docker") for c in machine.calls())
    code, text = machine.run("--check")
    assert code == 0 and "Mac Studio (Darwin arm64, 64 GiB memory" in text and text.count(BETA) == 1
    assert "not a Mac Studio" not in text and "GPU" not in text.split("Recommended")[0]
    assert "Docker" not in text.split("Recommended")[0]
    assert "Local model     none running (an Ollama or LM Studio you already run is used" in text
    code, text = machine.install()
    assert code == 0, text
    assert "the core install (recommended)" in text and text.count(BETA) == 1
    setup = next(c for c in machine.calls() if c.startswith("nsf setup"))
    assert setup.startswith("nsf setup --core --yes --db ") and "nsf check" in machine.calls()


@pytest.mark.parametrize("server, said", [("ollama", "Ollama (127.0.0.1:11434) answers"),
                                          ("lmstudio", "LM Studio (127.0.0.1:1234) answers")])
def test_a_model_server_already_running_on_the_mac_is_named_and_left_to_setup(machine, server, said):
    mac(machine)
    code, text = machine.run("--check", FAKE_LOCAL_MODEL=server)
    assert code == 0 and f"Local model     {said}: setup uses it to write answers" in text
    assert not any("ollama" in c.lower() and "install" in c for c in machine.calls())


def test_another_apple_silicon_mac_is_the_same_beta_said_as_untested_beyond_the_mac_studio(machine):
    mac(machine, name="MacBook Pro", hw_model="Mac15,3")
    code, report = machine.check()
    assert code == 0 and report["machine"] == "mac" and report["machine_label"] == "a Mac with Apple silicon"
    assert report["recommend"] == "core"
    code, text = machine.run("--check")
    assert BETA in text and "(this Mac is not a Mac Studio: untested beyond the Mac Studio it is built for)" in text


def test_without_a_model_name_the_model_identifier_names_a_mac_studio(machine):
    mac(machine, name="", hw_model="Mac16,9")
    assert machine.check()[1]["machine_label"] == "Mac Studio"
    machine.env.update(FAKE_HW_MODEL="Mac14,2")
    assert machine.check()[1]["machine_label"] == "a Mac with Apple silicon"


def test_an_intel_mac_is_told_no_with_exit_4_and_nothing_changes(machine):
    mac(machine, name="Mac Pro", hw_model="MacPro7,1", arch="x86_64")
    before = tree(machine.home)
    code, report = machine.check()
    assert code == 4 and report["machine"] == "mac" and report["recommend"] == "unsupported"
    assert report["reasons"] == ["NeuroSciFi does not install on a Mac with an Intel processor. On a Mac it needs "
                                 "Apple silicon (beta, built for the Mac Studio)."]
    code, text = machine.install()
    assert code == 4 and "Intel processor" in text and "Nothing was changed." in text
    assert tree(machine.home) == before


def test_standard_on_a_mac_is_refused_and_nothing_changes(machine):
    mac(machine)
    before = tree(machine.home)
    code, text = machine.install("--standard")
    assert code == 2 and "a Mac does not have" in text and "Nothing was changed." in text
    assert tree(machine.home) == before


def test_windows_and_other_architectures_are_unsupported(machine):
    machine.env.update(FAKE_OS="MINGW64_NT-10.0")
    assert machine.check()[0] == 4
    machine.env.update(FAKE_OS="Linux", FAKE_ARCH="riscv64")
    code, report = machine.check()
    assert code == 4 and report["machine"] == "other" and "riscv64" in report["reasons"][0]


def test_no_network_stops_in_prepare_with_an_actionable_message(machine):
    machine.env["FAKE_NET"] = "down"
    code, report = machine.check()
    assert code == 2 and report["network"] == {"github": False, "huggingface": False, "pypi": False}
    assert any("check the network connection" in fix for fix in report["fixes"])
    code, text = machine.install()
    assert code == 2 and "cannot reach pypi.org and github.com" in text
    assert "Fix" in text and "check the network connection (behind a proxy, set HTTPS_PROXY)" in text
    assert not machine.app.exists()


def test_huggingface_unreachable_is_said_for_the_standard_install(machine):
    spark(machine)
    machine.env.update(FAKE_DOCKER="usable", FAKE_NET="nohf")
    machine.memory(128)
    code, report = machine.check()
    assert code == 0 and report["network"]["huggingface"] is False and report["recommend"] == "standard"
    assert "huggingface.co does not answer: the model downloads need it" in report["reasons"]


def test_check_json_is_one_object_with_the_contracts_keys_and_types(machine):
    code, text = machine.run("--check", "--json")
    assert code == 0 and len(text.strip().splitlines()) == 1
    report = json.loads(text)
    assert set(report) == SCHEMA
    assert set(report["gpu"]) == {"nvidia", "name"} and set(report["network"]) == {"github", "huggingface", "pypi"}
    assert set(report["existing"]) == {"app", "individual", "setup_record"}
    assert isinstance(report["memory_gib"], int) and isinstance(report["disk_free_gb"], int)
    assert report["machine"] in ("dgx-spark", "linux-nvidia", "linux", "mac", "other")
    assert report["docker"] in ("usable", "no-permission", "not-running", "missing")
    assert report["recommend"] in ("standard", "core", "unsupported")
    assert all(isinstance(report[k], bool) for k in ("cdi", "python312", "uv", "git"))
    assert machine.run("--json")[0] == 2                 # --json goes with --check


def test_check_and_dry_run_change_nothing(machine):
    before = tree(machine.home)
    assert machine.run("--check")[0] == 0
    code, text = machine.run("--dry-run", "--repo", str(machine.repo), "--core")
    assert code == 0 and tree(machine.home) == before
    for said in ("would install uv 0.13.14 from https://astral.sh/uv/0.13.14/install.sh", "would get NeuroSciFi (main)",
                 "would create a Python 3.12 environment", "would link ~/.local/bin/nsf",
                 "nsf setup --core --db ~/.local/share/neuroscifi/individual.sqlite", "would run: nsf check",
                 "Dry run: nothing was changed."):
        assert said in text, said
    assert not any(c.startswith(("uv ", "nsf ")) for c in machine.calls())


# ---- Install, Initialize, Awaken ------------------------------------------------------------------------------------

def test_a_fresh_core_install_runs_every_stage_and_keeps_its_state_private(machine):
    code, text = machine.install("--core")
    assert code == 0, text
    for heading in ("Prepare", "Install", "Initialize", "Awaken"):
        assert f"\n{heading}\n" in text
    assert "done: uv 0.9.9" in text and "done: Python 3.12.9" in text and "linked: ~/.local/bin/nsf" in text
    assert "Your Neuro agent: Hello." in text and "To start it: ~/.local/bin/nsf start" in text
    assert "Add a phone" in text
    assert (machine.app / "pyproject.toml").is_file() and (machine.app / ".venv" / "bin" / "nsf").is_file()
    assert os.readlink(machine.home / ".local" / "bin" / "nsf") == str(machine.app / ".venv" / "bin" / "nsf")
    db = machine.home / ".local" / "share" / "neuroscifi" / "individual.sqlite"
    assert f"nsf setup --core --yes --db {db}" in machine.calls()
    assert "nsf check" in machine.calls() and not any(c.startswith("nsf start") for c in machine.calls())
    for name in ("install.json", "install.log"):
        assert stat.S_IMODE((machine.state / name).stat().st_mode) == 0o600
    state = json.loads((machine.state / "install.json").read_text())
    assert state["complete"] is True and state["result"] == "ready" and state["stage"] == "Awaken"
    assert state["done"] == ["prepare", "uv", "app", "python", "packages", "link", "setup", "check"]
    assert state["choices"]["profile"] == "core" and state["versions"]["uv"] == "0.9.9"
    assert "~/.local/bin is not on your PATH yet" in text


def test_without_and_the_recommended_core_reach_nsf_setup_and_nsf_start_runs_last(machine):
    machine.with_uv()
    code, text = machine.run("--repo", str(machine.repo), "--yes", "--without", "voice", "--without=files")
    assert code == 0, text
    assert "the core install (recommended)" in text and "nsf start ran" in text
    setup = next(c for c in machine.calls() if c.startswith("nsf setup"))
    assert setup.startswith("nsf setup --core --without voice --without files --yes --db ")
    assert machine.calls()[-1] == "nsf start"
    assert not any(c.startswith("curl https://astral.sh") for c in machine.calls())    # uv was there


def test_an_existing_individual_or_record_is_not_named_again(machine):
    (machine.home / ".local" / "share" / "neuroscifi").mkdir(parents=True)
    (machine.home / ".local" / "share" / "neuroscifi" / "individual.sqlite").write_text("x")
    code, text = machine.install("--core")
    assert code == 0 and "Already here    your individual (kept as it is)" in text
    assert "nsf setup --core --yes" in machine.calls()


def test_setup_needing_attention_exits_3_and_an_error_exits_2(machine):
    code, text = machine.install("--core", FAKE_SETUP_EXIT=3)
    assert code == 3, text
    state = json.loads((machine.state / "install.json").read_text())
    assert state["result"] == "needs-attention" and state["complete"] is True
    code, text = machine.install("--core", FAKE_SETUP_EXIT=2)
    assert code == 2 and "Initialize stopped: nsf setup stopped with an error" in text and "Details" in text
    code, text = machine.install("--core", FAKE_CHECK_EXIT=2)
    assert code == 2 and "Awaken stopped: NeuroSciFi is installed, but it is not ready yet" in text


def test_a_uv_that_does_not_run_is_said_and_stops_the_install(machine):
    _write(machine.impl / "uv", "#!/bin/sh\nkill -SEGV $$\n")          # what uv did under qemu (VALIDATION.md)
    code, text = machine.install("--core")
    assert code == 2 and "Install stopped: uv was installed, but it does not run on this computer" in text
    assert "Segmentation" not in text and not machine.app.exists()
    machine.with_uv()
    _write(machine.shims / "uv", "#!/bin/sh\nexit 1\n")
    code, text = machine.install("--core")
    assert code == 2 and "uv is here, but it does not run on this computer" in text and "Fix             remove it" in text


def test_a_failed_package_install_names_the_stage_the_fix_and_the_log(machine):
    code, text = machine.install("--core", FAKE_PIP="fail")
    assert code == 2 and "Install stopped: NeuroSciFi's Python packages could not be installed" in text
    assert "Details         ~/.local/state/neuroscifi/install.log" in text
    assert "network error" in (machine.state / "install.log").read_text() and "network error" not in text


def test_a_rerun_keeps_an_app_folder_with_changes_of_yours_and_fast_forwards_a_clean_one(machine):
    assert machine.install("--core")[0] == 0
    first = _git("rev-parse", "HEAD", cwd=machine.app)
    _app_tree(machine.repo, version="2")                       # a new commit upstream
    _git("commit", "-qam", "two", cwd=machine.repo)
    (machine.app / "src" / "neuroscifi" / "cli.py").write_text("MINE = True\n")
    code, text = machine.install("--core")
    assert code == 0 and "NeuroSciFi was installed here before" in text
    assert "kept as it is: it has changes of yours" in text
    assert (machine.app / "src" / "neuroscifi" / "cli.py").read_text() == "MINE = True\n"
    assert _git("rev-parse", "HEAD", cwd=machine.app) == first
    _git("checkout", "-q", "--", ".", cwd=machine.app)
    code, text = machine.install("--core")
    assert code == 0, text
    assert _git("rev-parse", "HEAD", cwd=machine.app) == _git("rev-parse", "HEAD", cwd=machine.repo)
    assert (machine.app / "src" / "neuroscifi" / "cli.py").read_text() == "VERSION = 2\n"
    assert "the environment in ~/.local/share/neuroscifi/app/.venv is kept" in text


def test_an_interrupted_install_resumes_and_finishes(machine):
    env = machine.environ(FAKE_PIP_SLEEP=60)
    # This test models foreground Ctrl-C. A CI job can inherit SIGINT ignored or blocked,
    # in which case a noninteractive sh cannot install its trap. Reset only the test child.
    foreground = [sys.executable, "-c", "import os, signal, sys; signal.signal(signal.SIGINT, signal.SIG_DFL); "
                  "signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGINT}); os.execvp(sys.argv[1], sys.argv[1:])"]
    proc = subprocess.Popen([*foreground, *machine.shell, str(machine.script), "--repo", str(machine.repo), "--yes",
                             "--no-start", "--core"], env=env, cwd=machine.base, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, start_new_session=True)
    deadline = time.monotonic() + 30
    while "pip-started" not in machine.log.read_text():
        assert time.monotonic() < deadline and proc.poll() is None
        time.sleep(0.05)
    os.killpg(proc.pid, signal.SIGINT)
    text = proc.communicate(timeout=30)[0]
    assert proc.returncode == 130, text
    assert "Stopped. What was done is kept. Run the same command again to continue." in text
    state = json.loads((machine.state / "install.json").read_text())
    assert state["complete"] is False and state["result"] == "interrupted" and state["stage"] == "Install"
    assert "packages" not in state["done"]
    code, text = machine.install("--core")
    assert code == 0, text
    assert "Resuming the installation that stopped in Install: each step is checked again." in text
    assert json.loads((machine.state / "install.json").read_text())["complete"] is True


def test_an_interrupted_clone_leaves_no_half_folder_and_a_folder_of_yours_is_not_touched(machine):
    (machine.app.parent).mkdir(parents=True)
    left = machine.app.parent / ".neuroscifi-app.Ab12Cd"          # what a clone stopped by SIGKILL leaves: marked
    (left / "app").mkdir(parents=True)
    (left / ".neuroscifi-staging").write_text("")
    yours = machine.app.parent / "app.partial"                      # a name the installer once used, now not its own
    yours.mkdir()
    (yours / "notes.txt").write_text("mine")
    code, text = machine.install("--core")
    assert code == 0 and machine.app.is_dir() and not left.exists() and (yours / "notes.txt").exists()
    assert not list(machine.app.parent.glob(".neuroscifi-app.*"))


def test_without_a_terminal_and_without_yes_nothing_is_assumed(machine):
    before = tree(machine.home)
    code, text = machine.run("--repo", str(machine.repo), "--core")
    assert code == 2 and "Nothing was changed: there is no terminal to ask for your go-ahead in." in text
    assert f"sh {machine.script} --yes --repo" in text and "--core" in text
    assert tree(machine.home) == before and not any(c.startswith(("uv", "nsf")) for c in machine.calls())


def test_without_git_the_app_comes_as_githubs_archive(machine):
    archive = machine.base / "app.tar.gz"                # as codeload serves it: git archive, the commit in its header
    archive.write_bytes(_archive(machine, "HEAD", "tar.gz", prefix="neuroscifi-main/"))
    head = _git("rev-parse", "HEAD", cwd=machine.repo)
    machine.without("git")
    code, text = machine.install("--core", "--repo", "https://github.com/MoRohn/neuroscifi.git",
                                 FAKE_TARBALL=archive)
    assert code == 0, text
    assert "curl https://codeload.github.com/MoRohn/neuroscifi/tar.gz/main" in machine.calls()
    assert (machine.app / ".neuroscifi-archive").read_text() == f"{head}\n" and is_app(machine.app)   # the commit
    code, text = machine.install("--core", "--repo", "https://github.com/MoRohn/neuroscifi.git", FAKE_TARBALL=archive)
    assert code == 0 and "kept as it is (installed from an archive" in text
    shutil.rmtree(machine.app)
    code, text = machine.install("--core")                     # a repository elsewhere needs git
    assert code == 2 and "git is needed to get NeuroSciFi from" in text


def is_app(path: Path) -> bool:
    return (path / "pyproject.toml").is_file() and (path / "src" / "neuroscifi" / "cli.py").is_file()


def test_source_uses_a_folder_in_place_and_a_foreign_folder_is_refused(machine):
    here = machine.base / "mine"
    _app_tree(here)
    code, text = machine.install("--core", "--source", str(here))
    assert code == 0 and "used as it is" in text and (here / ".venv" / "bin" / "nsf").is_file()
    assert not machine.app.exists() and not any(c.startswith("git") for c in machine.calls())
    other = machine.base / "other"
    other.mkdir()
    (other / "notes.txt").write_text("mine")
    code, text = machine.install("--core", "--dir", str(other))
    assert code == 2 and "exists and is not a NeuroSciFi folder" in text and (other / "notes.txt").exists()
    assert machine.run("--source", str(other))[0] == 2


def test_the_script_inside_a_clone_uses_that_clone(machine):
    clone = machine.base / "clone"
    _app_tree(clone)
    (clone / "scripts" / "install").mkdir(parents=True)
    _script_for(clone / "scripts" / "install" / "install.sh", machine.impl / "uv-install.sh")
    machine.script = clone / "scripts" / "install" / "install.sh"
    code, text = machine.install("--core")
    assert code == 0 and f"{clone}, used as it is" in text and not machine.app.exists()


def test_an_nsf_of_someone_else_is_left_alone(machine):
    _write(machine.home / ".local" / "bin" / "nsf", "#!/bin/sh\necho other\n")
    code, text = machine.install("--core")
    assert code == 0 and "~/.local/bin/nsf is another program's, so it is left as it is" in text
    assert (machine.home / ".local" / "bin" / "nsf").read_text() == "#!/bin/sh\necho other\n"


def test_bad_options_are_refused_and_help_lists_them(machine):
    assert machine.run("--without", "everything")[0] == 2
    assert machine.run("--bogus")[0] == 2
    assert machine.run("--dir")[0] == 2
    code, text = machine.run("--help")
    assert code == 0
    for option in ("--check", "--json", "--core", "--standard", "--without NAME", "--yes", "--dir DIR", "--source DIR", "--ref REF",
                   "--no-start", "--dry-run", "130 interrupted"):
        assert option in text


def test_the_page_command_is_the_contract(machine):
    text = SCRIPT.read_text()
    assert 'PAGE_COMMAND="curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh"' in text
    assert text.rstrip().endswith('main __nsf_installer_complete__ "$@"')     # nothing runs before the last line
    # sudo is only ever said (a fix line, the package command), never run
    run = [line.strip() for line in text.splitlines() if line.strip().startswith(("sudo", "exec sudo", "logged sudo"))]
    assert run == []


# ---- after the reviews: re-runs, a clone of yours, the log, downloads, the machine's facts ------------------------

def standard_machine(m):
    spark(m)
    m.env.update(FAKE_DOCKER="usable")
    m.memory(128)


def setup_call(m):
    return [c for c in m.calls() if c.startswith("nsf setup")][-1]


def test_a_rerun_keeps_the_install_setup_recorded_and_the_recommendation_is_only_shown(machine):
    standard_machine(machine)
    code, text = machine.install(FAKE_SETUP_RECORD="full")
    assert code == 0, text
    assert "the standard install (recommended)" in text and "--core" not in setup_call(machine)
    machine.env.update(FAKE_DOCKER="not-running", FAKE_DISK_KB=str(60 * 10 ** 9 // 1024))   # now: core recommended
    code, text = machine.install(FAKE_SETUP_RECORD="full")
    assert code == 0, text
    assert "Installing      the standard install you set up before" in text
    assert "your setup choices: the standard install (setup keeps it)" in text
    assert "(for reference only: setup keeps the install it recorded)" in text
    assert setup_call(machine) == "nsf setup --yes" and "GB free at" not in text    # its download is in place
    code, text = machine.install("--core", FAKE_SETUP_RECORD="full")
    assert code == 0 and setup_call(machine) == "nsf setup --core --yes"
    assert "(--core changes it to the core install)" not in text or "you chose --core" in text


def test_a_core_install_set_up_before_stays_core_on_a_machine_that_could_run_more(machine):
    assert machine.install("--core")[0] == 0
    standard_machine(machine)
    code, text = machine.install()
    assert code == 0, text
    assert "Installing      the core install you set up before" in text and setup_call(machine) == "nsf setup --yes"
    assert "(nsf setup --full adds the services to it)" in text and "Recommended     the standard install" in text


def full_clone(m, where):
    _git("clone", "-q", str(m.repo), str(where))
    return _git("rev-parse", "HEAD", cwd=where)


def upstream_commit(m, version):
    _app_tree(m.repo, version=version)
    _git("commit", "-qam", f"v{version}", cwd=m.repo)
    return _git("rev-parse", "HEAD", cwd=m.repo)


def test_a_full_clone_of_yours_is_fast_forwarded_and_stays_a_full_clone(machine):
    mine = machine.base / "mine"
    full_clone(machine, mine)
    new = upstream_commit(machine, "2")
    code, text = machine.install("--core", "--dir", str(mine))
    assert code == 0, text
    assert _git("rev-parse", "HEAD", cwd=mine) == new
    assert _git("rev-parse", "--is-shallow-repository", cwd=mine) == "false"
    assert _git("rev-list", "--count", "HEAD", cwd=mine) == "2"
    assert not (mine / ".git" / "neuroscifi-installed").exists()       # no mark in a clone of yours


def test_a_full_clone_with_commits_of_yours_or_another_branch_or_origin_is_kept(machine):
    mine = machine.base / "mine"
    full_clone(machine, mine)
    (mine / "notes.md").write_text("mine\n")
    _git("add", "notes.md", cwd=mine)
    _git("commit", "-qm", "mine", cwd=mine)
    ahead = _git("rev-parse", "HEAD", cwd=mine)
    code, text = machine.install("--core", "--dir", str(mine))
    assert code == 0 and "it has commits of yours that main does not have yet" in text
    upstream_commit(machine, "2")
    code, text = machine.install("--core", "--dir", str(mine))
    assert code == 0 and "it and main have each moved on" in text and "commits of yours" not in text
    assert _git("rev-parse", "HEAD", cwd=mine) == ahead
    _git("checkout", "-qb", "feature", cwd=mine)
    code, text = machine.install("--core", "--dir", str(mine))
    assert code == 0 and "kept as it is: it is on the branch feature, not main" in text
    _git("checkout", "-q", "main", cwd=mine)
    other = machine.base / "other-repo"
    shutil.copytree(machine.repo, other)
    code, text = machine.install("--core", "--dir", str(mine), "--repo", str(other))
    assert code == 0 and f"kept as it is: it comes from {machine.repo}, not {other}" in text
    assert not any("fetch" in c for c in machine.calls())
    assert _git("rev-parse", "HEAD", cwd=mine) == ahead


def test_an_app_folder_git_cannot_read_is_kept(machine):
    assert machine.install("--core")[0] == 0
    shutil.rmtree(machine.app / ".git")
    (machine.app / ".git").write_text("gitdir: /nonexistent/neuroscifi\n")
    code, text = machine.install("--core")
    assert code == 0 and "kept as it is (git cannot read it here)" in text


def test_a_log_that_is_a_link_or_not_yours_is_left_alone(machine):
    machine.state.mkdir(parents=True)
    target = machine.base / "elsewhere.txt"
    target.write_text("someone's file\n")
    target.chmod(0o644)
    (machine.state / "install.log").symlink_to(target)
    code, text = machine.install("--core", FAKE_PIP="fail")
    assert code == 2 and "Install stopped: NeuroSciFi's Python packages could not be installed" in text
    assert "Details" not in text
    assert target.read_text() == "someone's file\n" and stat.S_IMODE(target.stat().st_mode) == 0o644


def test_downloads_are_https_only_and_uv_is_pinned_and_checked(machine):
    text = SCRIPT.read_text()
    assert "curl -fsSL --proto '=https' --proto-redir '=https' --tlsv1.2" in text
    assert "--speed-limit 1024 --speed-time 60" in text and "wget -q --https-only" in text
    assert "GIT_HTTP_LOW_SPEED_LIMIT=1000 GIT_HTTP_LOW_SPEED_TIME=60" in text
    assert "UV_INSTALLER=https://astral.sh/uv/$UV_PIN/install.sh" in text
    _write(machine.impl / "uv-install.sh", "#!/bin/sh\necho tampered\n")           # not the installer pinned
    code, text = machine.install("--core")
    assert code == 2 and "its sha256 differs), so it was not run" in text
    assert not (machine.home / ".local" / "bin" / "uv").exists() and not machine.app.exists()
    assert "tampered" not in (machine.state / "install.log").read_text()


def test_attention_with_nsf_start_exits_3_after_start_and_starts_own_code_otherwise(machine):
    machine.with_uv()
    code, text = machine.run("--repo", str(machine.repo), "--yes", "--core", FAKE_SETUP_EXIT=3)
    assert code == 3 and "nsf start ran" in text
    code, text = machine.run("--repo", str(machine.repo), "--yes", "--core", FAKE_START_EXIT=1)
    assert code == 1 and "nsf start ran" in text


def test_the_standard_install_measures_the_disk_where_its_download_lands(machine):
    standard_machine(machine)
    root = machine.base / "docker-root"
    root.mkdir()
    machine.env.update(FAKE_DOCKER_ROOT=str(root), FAKE_DOCKER_DISK_KB=str(50 * 10 ** 9 // 1024))
    code, report = machine.check()
    assert report["recommend"] == "core" and report["disk_free_gb"] == 512
    assert f"50 GB free at {root}: the standard install needs about 110 GB free (a 94 GB download and room to " \
           "work)" in report["reasons"]
    machine.env.update(FAKE_DOCKER_DISK_KB=str(200 * 10 ** 9 // 1024))
    assert machine.check()[1]["recommend"] == "standard"


def test_an_nvidia_smi_without_a_working_gpu_is_no_gpu(machine):
    nvidia(machine, "NVIDIA-SMI has failed because it couldn't communicate with the NVIDIA driver.")
    machine.env["FAKE_GPU_EXIT"] = "9"
    assert machine.check()[1]["gpu"] == {"nvidia": False, "name": None}
    machine.env.update(FAKE_GPU="No devices were found", FAKE_GPU_EXIT="0")
    assert machine.check()[1]["gpu"] == {"nvidia": False, "name": None}


def test_a_dgx_that_is_not_a_spark_is_not_named_one(machine):
    nvidia(machine, "NVIDIA H100 80GB HBM3")
    machine.env.update(FAKE_ARCH="aarch64", FAKE_DOCKER="usable")
    _write(machine.sysroot / "etc" / "dgx-release", 'DGX_NAME="DGX Server"\n', 0o644)
    machine.memory(128)
    assert machine.check()[1]["machine"] == "linux-nvidia"


def test_podman_and_rootless_docker_get_their_own_fixes(machine):
    standard_machine(machine)
    machine.env.update(FAKE_DOCKER_KIND="podman")
    report = machine.check()[1]
    assert report["recommend"] == "core" and any("Podman's" in r for r in report["reasons"])
    assert not any("systemctl" in f for f in report["fixes"])
    machine.env.update(FAKE_DOCKER_KIND="rootless", FAKE_DOCKER="not-running")
    report = machine.check()[1]
    assert any(f.startswith("systemctl --user start docker") for f in report["fixes"])
    assert not any("sudo systemctl" in f for f in report["fixes"])


def test_a_stale_nsf_link_is_replaced_and_another_programs_is_not(machine):
    link = machine.home / ".local" / "bin" / "nsf"
    link.parent.mkdir(parents=True)
    link.symlink_to(machine.base / "gone" / ".venv" / "bin" / "nsf")
    code, text = machine.install("--core")
    assert code == 0 and "now points to this install" in text
    assert os.readlink(link) == str(machine.app / ".venv" / "bin" / "nsf")
    old = machine.base / "old"                                        # another NeuroSciFi of this account
    _app_tree(old)
    _write(old / ".venv" / "bin" / "nsf", "#!/bin/sh\n")
    link.unlink()
    link.symlink_to(old / ".venv" / "bin" / "nsf")
    code, text = machine.install("--core")
    assert code == 0 and os.readlink(link) == str(machine.app / ".venv" / "bin" / "nsf")
    _write(machine.base / "tool", "#!/bin/sh\n")
    link.unlink()
    link.symlink_to(machine.base / "tool")
    code, text = machine.install("--core")
    assert code == 0 and "is another program's, so it is left as it is" in text
    assert os.readlink(link) == str(machine.base / "tool")


def test_options_that_look_like_options_and_odd_addresses_are_refused(machine):
    assert machine.run("--ref", "--upload-pack=touch x")[0] == 2
    assert machine.run("--ref=-x")[0] == 2
    code, text = machine.run("--repo=-oProxyCommand=x")
    assert code == 2 and "--repo takes an https://, ssh:// or git@ address, or a folder" in text
    assert machine.run("--repo", "ftp://example.org/x.git")[0] == 2
    assert machine.run("--repo", "ext::sh -c x")[0] == 2


def test_a_dir_in_a_folder_of_another_account_is_refused(machine):
    code, text = machine.install("--core", "--dir", "/proc/neuroscifi-app")
    assert code == 2 and "is not a folder of your account" in text


def test_only_an_environment_the_installer_made_is_replaced(machine):
    assert machine.install("--core")[0] == 0
    python = machine.app / ".venv" / "bin" / "python"
    _write(python, "#!/bin/sh\nexit 1\n")                              # broken, but the installer's (it is marked)
    code, text = machine.install("--core")
    assert code == 0 and "done: Python 3.12.9" in text
    (machine.app / ".venv" / ".neuroscifi-installer").unlink()
    _write(python, "#!/bin/sh\nexit 1\n")
    code, text = machine.install("--core")
    assert code == 2 and "is not a Python 3.12 environment, and the installer did not make it" in text
    assert python.read_text() == "#!/bin/sh\nexit 1\n"


def test_a_home_of_another_account_is_refused_and_nothing_is_written_there(machine):
    code, text = machine.run("--repo", str(machine.repo), "--yes", "--core", HOME="/")
    assert code == 2 and "HOME (/) is not a folder of your account" in text and "Details" not in text


def test_a_package_index_that_does_not_answer_blocks_a_first_install_but_not_a_kept_one(machine):
    machine.env.update(FAKE_NET="noindex", UV_DEFAULT_INDEX="https://mirror.example.org/simple/")
    code, text = machine.install("--core")
    assert code == 2 and "cannot reach mirror.example.org" in text
    machine.env.update(FAKE_NET="up")
    assert machine.install("--core")[0] == 0
    machine.env.update(FAKE_NET="noindex")
    before = len(machine.calls())
    code, text = machine.install("--core")
    assert code == 0, text
    assert "kept as they are: mirror.example.org does not answer" in text
    assert not any(c.startswith("uv pip") for c in machine.calls()[before:])


def test_a_cut_short_download_runs_nothing(machine):
    text = machine.script.read_text().rstrip()
    machine.script.write_text(text[:text.rindex("\n")] + "\nmain\n")     # the last line cut to its first word
    code, out = machine.install("--core")
    assert code == 2 and "incomplete" in out and not machine.app.exists() and not machine.state.exists()


def test_a_password_in_the_repository_address_is_not_logged_or_kept(machine):
    machine.without("git")
    code, text = machine.install("--core", "--repo", "https://someone:s3cret@example.org/x/neuroscifi.git")
    assert code == 2 and "git is needed to get NeuroSciFi from https://example.org/x/neuroscifi.git" in text
    for name in ("install.log", "install.json"):
        assert "s3cret" not in (machine.state / name).read_text()


def test_an_earlier_run_is_only_named_for_the_same_app_folder(machine):
    assert machine.install("--core")[0] == 0
    other = machine.base / "elsewhere" / "app"
    code, text = machine.install("--core", "--dir", str(other))
    assert code == 0 and "installed here before" not in text and "Resuming" not in text
    code, text = machine.install("--core", "--dir", str(other))
    assert "NeuroSciFi was installed here before" in text


def test_the_path_hint_is_a_line_to_add_and_no_dotfile_is_touched(machine):
    code, text = machine.install("--core")
    assert code == 0 and 'export PATH="$HOME/.local/bin:$PATH"' in text and ">> ~/.profile" not in text
    assert not (machine.home / ".profile").exists() and not (machine.home / ".bashrc").exists()


# ---- a person at a terminal (a pty) ---------------------------------------------------------------------------------

def _pty_run(m, answers, *args, timeout=60):
    """Run the script with a terminal of its own; type each answer after its prompt appears."""
    import pty
    pid, fd = pty.fork()
    if pid == 0:                                                    # the child: its pty is /dev/tty
        os.chdir(m.base)
        os.execve(m.shell[0] if os.path.isabs(m.shell[0]) else shutil.which(m.shell[0]),
                  [*m.shell, str(m.script), *args], m.environ())
    seen, pending = b"", list(answers)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        ready, _, _ = select.select([fd], [], [], 0.2)
        if ready:
            try:
                chunk = os.read(fd, 4096)
            except OSError:
                break
            if not chunk:
                break
            seen += chunk
        if pending and pending[0][0].encode() in seen:
            os.write(fd, pending.pop(0)[1].encode())
    _, status = os.waitpid(pid, 0)
    os.close(fd)
    return os.waitstatus_to_exitcode(status), seen.decode(errors="replace")


def test_at_a_terminal_no_means_nothing_changes_and_yes_goes_on_with_the_terminal(machine):
    before = tree(machine.home)
    code, text = _pty_run(machine, [("Go ahead? [Y/n]", "n\n")], "--repo", str(machine.repo), "--core")
    assert code == 0 and "Stopped. Nothing was changed." in text and tree(machine.home) == before
    code, text = _pty_run(machine, [("Go ahead? [Y/n]", "\n")], "--repo", str(machine.repo), "--core")
    assert code == 0, text
    assert "nsf start ran" in text and "start has a terminal" in text
    assert "nsf setup --core --db" in "\n".join(machine.calls())     # no --yes: setup asks its own questions


# ---- the downloads (FROM_DOWNLOAD=1): a double-click, a window of its own, a pause after an error --------------------

# a terminal program: records how it was called, then runs the rest of its arguments as the window would (without a
# terminal: the test's session has none) and records how that ended. FAKE_TERM_FAIL names one that cannot open a window.
TERMINAL = """#!/bin/sh
me=$(basename "$0")
echo "term $me $*" >> "$FAKE_LOG"
[ "${FAKE_TERM_FAIL:-}" = "$me" ] && exit 1
while [ $# -gt 0 ]; do case $1 in -e|-x|--|start) shift ;; *) break ;; esac; done
"$@" > "$FAKE_TERM_OUT" 2>&1
echo "window ended $?" >> "$FAKE_LOG"
"""
# a terminal that hands the command to an instance already running: the window has that instance's environment, not
# the installer's; only the arguments arrive
INSTANCE_TERMINAL = """#!/bin/sh
echo "term $(basename "$0") $*" >> "$FAKE_LOG"
shift
env -i PATH="$PATH" HOME="$HOME" FAKE_LOG="$FAKE_LOG" "$@" > "$FAKE_TERM_OUT" 2>&1
echo "window ended $?" >> "$FAKE_LOG"
"""
# a terminal that hands the window to a server: it returns 0 at once, and the window starts its program later
SERVER_TERMINAL = """#!/bin/sh
echo "term $(basename "$0") $*" >> "$FAKE_LOG"
shift
( sleep "${FAKE_TERM_DELAY:-3}"; "$@" > "$FAKE_TERM_OUT" 2>&1; echo "window ended $?" >> "$FAKE_LOG" ) \
    </dev/null >/dev/null 2>&1 &
exit 0
"""
NOTIFY = """#!/bin/sh
echo "notify $*" >> "$FAKE_LOG"
"""
# each program's way to run a command with its arguments in a new window (its manual; Debian Policy 11.8.3 for
# x-terminal-emulator; xdg-terminal-exec takes the command itself)
TERMINALS = {"xdg-terminal-exec": "", "gnome-terminal": "-- ", "ptyxis": "-- ", "kgx": "-- ", "konsole": "-e ",
             "xfce4-terminal": "-x ", "alacritty": "-e ", "kitty": "-- ", "foot": "-- ", "wezterm": "start -- ",
             "ghostty": "-e ", "xterm": "-e ", "x-terminal-emulator": "-e "}
ORDER = list(TERMINALS)


def downloaded(m, name="Install-NeuroSF.sh"):
    """The machine's installer as the site's download carries it: the one marker line set to 1, under its own name."""
    text = m.script.read_text()
    assert text.count("\nFROM_DOWNLOAD=0\n") == 1
    copy = m.base / "My Downloads" / name          # a folder with a space: the path must still arrive whole
    _write(copy, text.replace("\nFROM_DOWNLOAD=0\n", "\nFROM_DOWNLOAD=1\n"))
    m.script = copy
    return copy


def the_window_ends(m, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        ended = [c for c in m.calls() if c.startswith("window ended")]
        if ended:
            return ended
        time.sleep(0.2)
    raise AssertionError(f"the window's installer never ended: {m.calls()}")


def test_a_double_clicked_download_opens_a_terminal_window_and_runs_there_once(machine):
    machine.with_uv()
    script = downloaded(machine)
    _write(machine.shims / "x-terminal-emulator", TERMINAL)
    out = machine.base / "window.txt"
    code, text = machine.run("--repo", str(machine.repo), "--yes", "--no-start", "--core", DISPLAY=":0",
                             FAKE_TERM_OUT=out, TMPDIR=machine.base)
    assert code == 0 and text == "", text            # this copy only opened the window
    assert the_window_ends(machine) == ["window ended 0"]
    terms = [c for c in machine.calls() if c.startswith("term ")]
    assert len(terms) == 1 and re.fullmatch(
        rf"term x-terminal-emulator -e /bin/sh {re.escape(str(script))} --nsf-window-mark {re.escape(str(machine.base))}"
        rf"/nsf-window\.\w+ --repo {re.escape(str(machine.repo))} --yes --no-start --core", terms[0]), terms
    shown = out.read_text()
    assert "NeuroSciFi installer" in shown and "Your Neuro agent: Hello." in shown
    assert list(machine.base.glob("nsf-window.*")) == []          # the window's copy deleted the mark as it started


@pytest.mark.parametrize("terminal", sorted(TERMINALS))
def test_each_terminal_program_gets_its_own_way_to_run_a_command(machine, terminal):
    script = downloaded(machine)
    _write(machine.shims / terminal, TERMINAL)
    code, _ = machine.run("--check", DISPLAY=":0", FAKE_TERM_OUT=machine.base / "w.txt")
    assert code == 0
    the_window_ends(machine)
    terms = [c for c in machine.calls() if c.startswith("term ")]
    assert len(terms) == 1 and re.fullmatch(rf"term {terminal} {TERMINALS[terminal]}/bin/sh {re.escape(str(script))} "
                                            r"--nsf-window-mark \S+/nsf-window\.\w+ --check", terms[0]), terms


def test_a_terminal_that_cannot_open_a_window_is_passed_over_for_the_next(machine):
    downloaded(machine)
    for name in ("xterm", "x-terminal-emulator"):
        _write(machine.shims / name, TERMINAL)
    code, _ = machine.run("--check", WAYLAND_DISPLAY="wayland-0", FAKE_TERM_FAIL="xterm",
                          FAKE_TERM_OUT=machine.base / "w.txt")
    assert code == 0
    the_window_ends(machine)
    assert [c.split()[1] for c in machine.calls() if c.startswith("term ")] == ["xterm", "x-terminal-emulator"]


def test_named_terminals_come_before_x_terminal_emulator_and_xdg_terminal_exec_first(machine):
    downloaded(machine)
    for name in ORDER:
        _write(machine.shims / name, TERMINAL)
    for expected in ORDER:
        machine.log.write_text("")
        code, _ = machine.run("--check", DISPLAY=":0", FAKE_TERM_OUT=machine.base / "w.txt")
        assert code == 0
        the_window_ends(machine)
        assert [c.split()[1] for c in machine.calls() if c.startswith("term ")] == [expected]
        (machine.shims / expected).unlink()             # then the next in the order


def test_a_terminal_that_returns_at_once_and_opens_its_window_later_gets_one_window(machine):
    """gnome-terminal, ptyxis and kgx return 0 at once and start the window from a server: a window that takes 3 s to
    start is still the only one, though another terminal program is there to try."""
    downloaded(machine)
    _write(machine.shims / "gnome-terminal", SERVER_TERMINAL)
    _write(machine.shims / "xterm", TERMINAL)
    start = time.monotonic()
    code, text = machine.run("--check", DISPLAY=":0", FAKE_TERM_OUT=machine.base / "w.txt", TMPDIR=machine.base)
    assert code == 0 and text == "" and time.monotonic() - start >= 3
    assert the_window_ends(machine) == ["window ended 0"]
    time.sleep(1)
    assert [c.split()[1] for c in machine.calls() if c.startswith("term ")] == ["gnome-terminal"]
    assert "opened too late" not in (machine.base / "w.txt").read_text()
    assert list(machine.base.glob("nsf-window.*")) == []


def test_a_terminal_that_drops_the_environment_still_gets_one_installer(machine):
    """A terminal that hands the command to an instance already running (single-instance kitty or konsole, a
    server) passes the arguments but not the environment: the mark travels in the arguments."""
    downloaded(machine)
    _write(machine.shims / "konsole", INSTANCE_TERMINAL)
    _write(machine.shims / "xterm", TERMINAL)
    code, text = machine.run("--check", DISPLAY=":0", FAKE_TERM_OUT=machine.base / "w.txt", TMPDIR=machine.base)
    assert code == 0 and text == ""
    assert len(the_window_ends(machine)) == 1       # its result is the check's, in an environment without the fakes'
    time.sleep(1)
    assert [c.split()[1] for c in machine.calls() if c.startswith("term ")] == ["konsole"]
    shown = (machine.base / "w.txt").read_text()
    assert "Check only" in shown and "opened too late" not in shown
    assert list(machine.base.glob("nsf-window.*")) == []


def test_the_window_mark_is_hidden_and_only_a_download_takes_it(machine):
    code, text = machine.run("--help")
    assert code == 0 and "nsf-window" not in text
    mark = machine.base / "nsf-window.abc"
    mark.write_text("")
    code, text = machine.run("--nsf-window-mark", str(mark), "--check")     # sh install.sh: not an option
    assert code == 2 and "--nsf-window-mark" in text and mark.exists()
    downloaded(machine)
    code, text = machine.run("--nsf-window-mark", str(machine.base / "elsewhere"), "--check")
    assert code == 2 and mark.exists()


def test_without_a_file_to_mark_the_window_it_says_so_and_exits_2(machine):
    script = downloaded(machine)
    _write(machine.shims / "xterm", TERMINAL)
    _write(machine.shims / "notify-send", NOTIFY)
    code, text = machine.run("--check", DISPLAY=":0", TMPDIR=str(machine.base / "missing"))
    assert code == 2 and not any(c.startswith("term ") for c in machine.calls())
    said = "NeuroSciFi could not start: it could not make a file in"
    assert said in text and f"sh '{script}'" in text
    assert any(c.startswith("notify ") and said in c for c in machine.calls())
    assert said in (machine.home / ".local/state/neuroscifi/install.log").read_text()


def test_a_window_that_opens_after_the_installer_gave_up_on_it_stops_and_changes_nothing(machine):
    script = downloaded(machine)
    before = tree(machine.home)
    code, text = machine.run("--nsf-window-mark", str(machine.base / "nsf-window.gone"), "--repo", str(machine.repo),
                             "--yes", "--core")
    assert code == 0 and "This window opened too late: the installer went on without it." in text
    assert tree(machine.home) == before and not any(c.startswith(("uv", "nsf")) for c in machine.calls())
    assert script.is_file()


def test_without_any_terminal_program_it_says_why_on_the_desktop_and_in_the_log_and_exits_2(machine):
    script = downloaded(machine)
    _write(machine.shims / "notify-send", NOTIFY)
    before = tree(machine.home / ".local") if (machine.home / ".local").exists() else {}
    code, text = machine.run("--yes", DISPLAY=":0")
    assert code == 2
    said = "NeuroSciFi could not start: no terminal program was found to show it in. Nothing was changed."
    assert said in text and f"sh '{script}'" in text and "Details: ~/.local/state/neuroscifi/install.log" in text
    assert 'Or follow "Prefer a terminal" on https://morohn.github.io/neuroscifi/get/' in text
    notes = [c for c in machine.calls() if c.startswith("notify ")]
    assert len(notes) == 1 and said in notes[0]
    log = (machine.state / "install.log").read_text()
    assert "(opened without a terminal)" in log and said in log
    assert stat.S_IMODE((machine.state / "install.log").stat().st_mode) == 0o600
    assert not (machine.home / ".local" / "bin").exists() and before == {}          # nothing else was made


@pytest.mark.parametrize("case", ["curl-sh", "mac", "no-desktop", "ssh-x"])
def test_only_a_linux_download_on_a_desktop_ever_opens_a_window(machine, case):
    """curl | sh and sh install.sh (FROM_DOWNLOAD=0) never open one, CI included; a Mac's .command is opened in Terminal
    by the Mac itself; without a desktop (a service), or over SSH even with a forwarded display (ssh -X), the download
    runs as before."""
    if case == "mac":
        downloaded(machine, "Install-NeuroSF.command")
        machine.env.update(FAKE_OS="Darwin", FAKE_ARCH="arm64", FAKE_MODEL_NAME="Mac Studio")
    elif case in ("no-desktop", "ssh-x"):
        downloaded(machine)
    _write(machine.shims / "x-terminal-emulator", TERMINAL)
    _write(machine.shims / "notify-send", NOTIFY)
    extra = {} if case == "no-desktop" else {"DISPLAY": ":0"}
    if case == "ssh-x":
        extra["SSH_CONNECTION"] = "192.0.2.1 50000 192.0.2.2 22"
    code, text = machine.run("--repo", str(machine.repo), "--core", **extra)
    assert code == 2 and "Nothing was changed: there is no terminal to ask for your go-ahead in." in text
    assert f"sh {machine.script} --yes" in text or f"sh '{machine.script}' --yes" in text
    assert not any(c.startswith(("term ", "notify ")) for c in machine.calls())


def test_check_json_from_a_download_never_opens_a_window(machine):
    downloaded(machine)
    _write(machine.shims / "x-terminal-emulator", TERMINAL)
    code, report = machine.check(DISPLAY=":0")
    assert code == 0 and report["os"] == "linux"
    assert not any(c.startswith("term ") for c in machine.calls())


def test_a_download_that_stops_with_an_error_keeps_its_window_open_until_return(machine):
    downloaded(machine)
    machine.env["FAKE_NET"] = "down"
    code, text = _pty_run(machine, [("Press Return to close this window.", "\n")], "--repo", str(machine.repo), "--core")
    assert code == 2 and "Press Return to close this window." in text
    assert text.index("stopped:") < text.index("Press Return")


def test_the_terminal_way_and_a_download_that_succeeds_or_is_stopped_never_wait_for_return(machine):
    machine.env["FAKE_NET"] = "down"                       # the same error, from curl | sh's copy: no pause
    code, text = _pty_run(machine, [], "--repo", str(machine.repo), "--core")
    assert code == 2 and "Press Return" not in text
    machine.env["FAKE_NET"] = "up"
    machine.with_uv()
    downloaded(machine)
    code, text = _pty_run(machine, [("Go ahead? [Y/n]", "\n")], "--repo", str(machine.repo), "--core")
    assert code == 0 and "nsf start ran" in text and "Press Return" not in text
    code, text = _pty_run(machine, [("Choose [1/2/3]:", "1\n"), ("Go ahead? [Y/n]", "n\n")], "--repo",
                          str(machine.repo), "--core")                      # opened again: Update, then no
    assert code == 0 and "Stopped. Nothing was changed." in text and "Press Return" not in text


@pytest.mark.parametrize("how", ["--yes", "ssh -t"])
def test_a_download_with_a_terminal_and_maybe_nobody_there_never_waits_for_return(machine, how):
    """--yes (expect, tmux, a script) or a session over SSH: a terminal, but perhaps nobody at it."""
    downloaded(machine)
    machine.env["FAKE_NET"] = "down"
    args = ["--repo", str(machine.repo), "--core"]
    if how == "--yes":
        args.append("--yes")
    else:
        machine.env["SSH_TTY"] = "/dev/pts/9"
    code, text = _pty_run(machine, [], *args, timeout=30)
    assert code == 2 and "stopped:" in text and "Press Return" not in text


def test_the_installer_says_that_closing_its_window_stops_your_neuro_agent(machine):
    machine.with_uv()
    code, text = machine.run("--repo", str(machine.repo), "--yes", "--core")
    assert code == 0 and "nsf start ran" in text
    assert "Keep this window open while you use it: closing it, or Ctrl-C here, stops your Neuro agent." in text
    assert text.index("closing it") < text.index("nsf start ran")



# ---- removing it: --uninstall, and a download opened again ----------------------------------------------------------

def installed(m, *args):
    """A complete install made by the installer (uv included), as the person has it afterwards."""
    code, text = m.install("--core", *args)
    assert code == 0, text
    assert json.loads((m.state / "install.json").read_text())["complete"] is True
    return text


def test_a_download_opened_again_on_a_complete_install_asks_update_remove_or_cancel(machine):
    installed(machine)
    downloaded(machine)
    before = tree(machine.home)
    code, text = _pty_run(machine, [("Choose [1/2/3]:", "3\n")], "--repo", str(machine.repo))
    assert code == 0, text
    assert "NeuroSciFi is already on this machine." in text
    assert "1) Update it" in text and "2) Remove it" in text and "3) Cancel" in text
    assert "Nothing was changed." in text and tree(machine.home) == before
    code, text = _pty_run(machine, [("Choose [1/2/3]:", "2\n"), ("Press Return", "\n")], "--repo", str(machine.repo))
    assert code == 0, text
    assert "nsf uninstall ran" in text and "uninstall has a terminal" in text
    assert f"nsf uninstall --dir {machine.app}" in machine.calls()
    code, text = _pty_run(machine, [("Choose [1/2/3]:", "1\n"), ("Go ahead? [Y/n]", "\n")], "--repo",
                          str(machine.repo))
    assert code == 0 and "installed here before" in text and "nsf start ran" in text, text


def test_the_menu_is_only_for_a_download_with_a_complete_install(machine):
    installed(machine)
    code, text = _pty_run(machine, [("Go ahead? [Y/n]", "n\n")], "--repo", str(machine.repo))   # sh install.sh
    assert "already on this machine" not in text and "installed here before" in text
    downloaded(machine)
    code, text = machine.run("--repo", str(machine.repo), "--yes", "--no-start")     # no terminal, or --yes
    assert code == 0 and "already on this machine" not in text
    state = machine.state / "install.json"
    state.write_text(state.read_text().replace('"complete": true', '"complete": false'))
    code, text = _pty_run(machine, [("Go ahead? [Y/n]", "n\n")], "--repo", str(machine.repo))
    assert "already on this machine" not in text and "Resuming the installation" in text


def test_uninstall_delegates_to_nsf_uninstall_with_the_recorded_app_folder(machine):
    installed(machine, "--dir", str(machine.home / "apps" / "nsf"))
    code, text = machine.run("--uninstall", "--yes")
    assert code == 0 and "nsf uninstall ran" in text
    assert machine.calls()[-1] == f"nsf uninstall --yes --dir {machine.home / 'apps' / 'nsf'}"
    code, text = machine.run("--uninstall", "--everything", "--dry-run", "--json")
    assert machine.calls()[-1] == f"nsf uninstall --everything --dry-run --json --dir {machine.home / 'apps' / 'nsf'}"
    code, text = machine.run("--uninstall", "--yes", FAKE_UNINSTALL_EXIT=2)
    assert code == 2


@pytest.mark.parametrize("args, why", [
    (("--everything",), "--everything goes with --uninstall"),
    (("--uninstall", "--core"), "--uninstall goes only with"),
    (("--uninstall", "--check"), "--uninstall goes only with"),
    (("--json",), "--json goes with --check or --uninstall")])
def test_uninstall_options_that_do_not_go_together_are_refused(machine, args, why):
    code, text = machine.run(*args)
    assert code == 2 and why in text


def home_files(m):
    return sorted(str(p.relative_to(m.home)) for p in m.home.rglob("*"))


def test_without_a_working_nsf_the_installer_removes_the_known_paths_itself(machine):
    installed(machine)
    db = machine.home / ".local" / "share" / "neuroscifi" / "individual.sqlite"
    db.write_text("memory")
    (machine.home / ".local" / "share" / "neuroscifi" / "models" / "kokoro-82m").mkdir(parents=True)
    (machine.home / ".cache" / "neuroscifi").mkdir(parents=True)
    _write(machine.home / ".config" / "uv" / "uv-receipt.json", "{}")       # astral's installer writes it with uv
    before = home_files(machine)
    code, text = machine.run("--uninstall", "--dry-run", FAKE_NSF_OLD=1)
    assert code == 0 and "Dry run: nothing was changed." in text and home_files(machine) == before
    assert "the app folder, with its Python environment: ~/.local/share/neuroscifi/app" in text
    assert "uv, which the installer put here: ~/.local/bin/uv" in text
    code, text = machine.run("--uninstall", FAKE_NSF_OLD=1)
    assert code == 2 and "no terminal to ask in" in text and home_files(machine) == before
    code, text = machine.run("--uninstall", "--yes", FAKE_NSF_OLD=1)
    assert code == 0, text
    assert "this install's nsf does not run" in text and "Space freed: about" in text
    assert home_files(machine) == [".cache", ".config", ".config/neuroscifi", ".config/neuroscifi/setup.json", ".local",
                                   ".local/bin", ".local/share", ".local/share/neuroscifi",
                                   ".local/share/neuroscifi/individual.sqlite", ".local/state",
                                   ".local/state/neuroscifi", ".local/state/neuroscifi/uninstall.log"]
    assert "Reinstalling later finds the kept memory of your Neuro agent in place" in text
    code, text = machine.run("--uninstall", "--yes", FAKE_NSF_OLD=1)
    assert code == 0 and "Nothing of NeuroSciFi is left to remove on your machine." in text
    code, text = machine.run("--uninstall", "--everything", "--yes", FAKE_NSF_OLD=1)
    assert code == 0, text
    assert home_files(machine) == [".cache", ".config", ".local", ".local/bin", ".local/share", ".local/state",
                                   ".local/state/neuroscifi-uninstall.log"]


def test_the_installers_own_removal_asks_and_needs_the_word_for_everything(machine):
    installed(machine)
    (machine.home / ".local" / "share" / "neuroscifi" / "individual.sqlite").write_text("memory")
    before = home_files(machine)
    machine.env["FAKE_NSF_OLD"] = "1"
    code, text = _pty_run(machine, [("Choose [1/2/3]:", "2\n"), ("Type everything to confirm:", "yes\n")],
                          "--uninstall")
    assert code == 0 and "Not confirmed. Nothing was changed." in text and home_files(machine) == before
    code, text = _pty_run(machine, [("Choose [1/2/3]:", "2\n"), ("Type everything to confirm:", "everything\n")],
                          "--uninstall")
    assert code == 0, text
    assert home_files(machine) == [".config", ".local", ".local/bin", ".local/share", ".local/state",
                                   ".local/state/neuroscifi-uninstall.log"]


def test_uv_that_was_there_before_the_install_is_kept(machine):
    machine.with_uv()
    _write(machine.home / ".local" / "bin" / "uv", "#!/bin/sh\necho mine\n")
    installed(machine)
    assert json.loads((machine.state / "install.json").read_text())["uv_by_installer"] is False
    code, text = machine.run("--uninstall", "--yes", FAKE_NSF_OLD=1)
    assert code == 0 and (machine.home / ".local" / "bin" / "uv").read_text() == "#!/bin/sh\necho mine\n"


def test_the_installer_remembers_it_put_uv_here_across_runs(machine):
    installed(machine)
    assert json.loads((machine.state / "install.json").read_text())["uv_by_installer"] is True
    installed(machine)                                   # the second run finds uv present: still the installer's
    data = json.loads((machine.state / "install.json").read_text())
    assert "uv" not in data["done"] and data["uv_by_installer"] is True


# ---- the review of 9741ca7d: what is kept never goes with the app folder; paths are checked again -------------------

def _record_db(m, db):
    record = m.home / ".config" / "neuroscifi" / "setup.json"
    record.write_text(f'{{\n  "db": "{db}",\n  "profile": "core",\n  "version": 2\n}}\n')


@pytest.mark.parametrize("level", [(), ("--everything",)])
def test_the_installers_removal_keeps_an_app_folder_that_holds_the_individual(machine, level):
    app = machine.home / "apps" / "nsf"
    installed(machine, "--dir", str(app))
    db = app / "mine" / "individual.sqlite"
    _write(db, "memory", 0o600)
    _write(app / "mine" / "individual.pocket.sqlite", "pairings", 0o600)
    _record_db(machine, db)
    code, text = machine.run("--uninstall", "--yes", *level, FAKE_NSF_OLD=1)
    assert code == 0, text
    assert db.read_text() == "memory" and (app / "mine" / "individual.pocket.sqlite").exists()
    assert (app / "pyproject.toml").exists() and not (app / ".venv").exists()
    assert "the app folder: ~/apps/nsf (it holds what stays (~/apps/nsf/mine/individual.sqlite)" in text
    assert "only its Python environment is removed" in text and "the app's Python environment: ~/apps/nsf/.venv" in text


def test_the_installers_removal_keeps_an_app_folder_holding_an_individual_no_record_names(machine):
    """Found in the round trip: a reinstall chose the usual place, and the old individual in the app stayed unnamed."""
    app = machine.home / "apps" / "nsf"
    installed(machine, "--dir", str(app))
    _write(app / "mine" / "individual.sqlite", "an older memory", 0o600)
    code, text = machine.run("--uninstall", "--yes", "--everything", FAKE_NSF_OLD=1)
    assert code == 0, text
    assert (app / "mine" / "individual.sqlite").read_text() == "an older memory" and not (app / ".venv").exists()
    assert "it holds what stays (~/apps/nsf/mine/individual.sqlite)" in text


def test_the_installers_removal_of_an_app_folder_that_is_the_data_folder_keeps_the_individual(machine):
    """An install made with --dir ~/.local/share/neuroscifi before the installer refused it."""
    installed(machine)
    data = machine.home / ".local" / "share" / "neuroscifi"
    for name in ("pyproject.toml", "src", ".git"):                  # the app's pieces, now in the data folder
        shutil.move(str(machine.app / name), str(data / name))
    shutil.move(str(machine.app / ".venv"), str(data / ".venv"))
    shutil.rmtree(machine.app)
    state = machine.state / "install.json"
    state.write_text(state.read_text().replace(f'"dir": "{machine.app}"', f'"dir": "{data}"'))
    (data / "individual.sqlite").write_text("memory")
    _record_db(machine, data / "individual.sqlite")
    code, text = machine.run("--uninstall", "--yes", FAKE_NSF_OLD=1)
    assert code == 0, text
    assert (data / "individual.sqlite").read_text() == "memory" and not (data / ".venv").exists()
    assert "it holds what stays" in text


def test_the_installer_refuses_a_dir_that_holds_the_memory_settings_or_record(machine):
    for folder in (".local/share/neuroscifi", ".local/share", ".config", ".local/state", "."):
        code, text = machine.install("--core", "--dir", str(machine.home / folder))
        assert code == 2 and "choose a folder of its own" in text, folder
    assert not (machine.home / ".local" / "share" / "neuroscifi").exists()


def test_a_path_with_a_line_break_is_never_split_into_paths_to_remove(machine):
    """The reviewer's case: --dir "~/my<newline>./app" removed ~/my and ./app."""
    installed(machine)
    (machine.home / "my").mkdir()
    (machine.home / "my" / "notes.txt").write_text("mine")
    (machine.base / "app").mkdir()
    for args, extra in ((("--dir", f"{machine.home}/my\n./app"), {}),
                        ((), {"XDG_DATA_HOME": f"{machine.home}/my\n{machine.home}/.local/share"})):
        code, text = machine.run("--uninstall", "--yes", "--everything", *args, FAKE_NSF_OLD=1, **extra)
        assert code == (2 if args else 0), text          # an XDG value that is no plain path is ignored (XDG rule)
        assert (machine.home / "my" / "notes.txt").exists() and (machine.base / "app").is_dir(), text
    assert not machine.app.exists()                    # the second run removed the usual place, and only that


def test_the_installers_removal_takes_only_the_python_the_app_runs_and_keeps_uvs_folders(machine):
    installed(machine)
    pythons = machine.home / ".local" / "share" / "uv" / "python"
    _write(pythons / "cpython-3.12.11-linux-x" / "bin" / "python3.12", "p")
    (pythons / "cpython-3.12-linux-x").symlink_to(pythons / "cpython-3.12.11-linux-x")    # as uv 0.13 makes it
    _write(pythons / "cpython-3.11.9-linux-x" / "bin" / "python3.11", "other")
    _write(machine.app / ".venv" / "pyvenv.cfg", f"home = {pythons}/cpython-3.12-linux-x/bin\n", 0o644)
    _write(machine.home / ".cache" / "uv" / "CACHEDIR.TAG", "tag", 0o644)
    code, text = machine.run("--uninstall", "--yes", FAKE_NSF_OLD=1)
    assert code == 0, text
    assert sorted(p.name for p in pythons.iterdir()) == ["cpython-3.11.9-linux-x"]
    assert (machine.home / ".cache" / "uv" / "CACHEDIR.TAG").exists()
    assert "the Python 3.12 uv downloaded for NeuroSciFi (other uv environments of yours made with Python 3.12 may " \
        "use it too): ~/.local/share/uv/python/cpython-3.12-linux-x" in text
    assert "uv's download cache: ~/.cache/uv (shared with other projects of yours; to empty it: uv cache clean" in text


def test_the_installers_removal_leaves_the_hardened_system_installs_containers_and_lists_its_steps(machine):
    installed(machine)
    machine.env.update(FAKE_DOCKER="usable", FAKE_DOCKER_PS="neuroscifi-vllm my-postgres")
    _write(machine.sysroot / "etc" / "systemd" / "system" / "neuroscifi-pocket.service", "", 0o644)
    _write(machine.sysroot / "var" / "lib" / "neuroscifi" / "individual.sqlite", "", 0o644)
    _write(machine.sysroot / "etc" / "group", "neuroscifi:x:998:pat\n", 0o644)
    _write(machine.sysroot / "etc" / "passwd", "neuroscifi:x:998:998::/var/lib/neuroscifi:/bin/false\n", 0o644)
    code, text = machine.run("--uninstall", "--yes", FAKE_NSF_OLD=1)
    assert code == 0, text
    assert "the hardened system install runs them, so they stay" in text and "docker rm -f" not in text
    assert "sudo gpasswd -d pat neuroscifi" in text and "userdel" not in text
    assert "Installed with a --prefix or --unit-dir of its own" in text
    code, text = machine.run("--uninstall", "--yes", "--everything", FAKE_NSF_OLD=1)
    assert f"sudo rm -rf {machine.sysroot}/var/lib/neuroscifi" in text and "sudo userdel neuroscifi" in text
    assert {c for c in machine.calls() if c.startswith("docker ")} == {"docker ps -a --format {{.Names}}"}


def test_the_installers_removal_prints_docker_commands_with_the_label_check(machine):
    installed(machine)
    machine.env.update(FAKE_DOCKER="usable", FAKE_DOCKER_PS="neuroscifi-searxng neuroscifi-vllm my-postgres")
    code, text = machine.run("--uninstall", "--yes", FAKE_NSF_OLD=1)
    assert code == 0, text
    assert "docker rm -f neuroscifi-searxng neuroscifi-vllm" in text and "my-postgres" not in text
    assert "neuroscifi.component" in text
    assert [c for c in machine.calls() if c.startswith("docker ")] == ["docker ps -a --format {{.Names}}"]


def test_the_installers_removal_kills_only_a_process_still_running_the_apps_environment(machine):
    """TERM to each; after its wait, KILL only while its command still starts with the app's environment."""
    installed(machine)
    python = machine.app / ".venv" / "bin" / "python3"
    python.symlink_to(sys.executable)
    stubborn = "import signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\nprint('up', flush=True)\n" \
               "time.sleep(120)\n"
    becomes = "import os, signal, time\nsignal.signal(signal.SIGTERM, lambda *a: os.execv('" + \
              shutil.which("sleep") + "', ['sleep', '120']))\nprint('up', flush=True)\ntime.sleep(120)\n"
    procs = [subprocess.Popen([str(python), "-c", code], stdout=subprocess.PIPE, text=True)
             for code in (stubborn, becomes)]
    try:
        for p in procs:
            assert p.stdout.readline().strip() == "up"
        code, text = machine.run("--uninstall", "--yes", timeout=90, FAKE_NSF_OLD=1)
        assert code == 0, text
        assert procs[0].wait(timeout=10) == -9                 # still the app's: killed after its wait
        assert procs[1].poll() is None                         # now another program: left alone
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
            p.wait()


# ---- the re-review of 8370d221: paths are compared as the file system has them ---------------------------------------

@pytest.mark.parametrize("spelling", [".local/share/neuroscifi/.", ".local/share//neuroscifi", ".local/share/neuroscifi/",
                                      "x/../.local/share/neuroscifi", "LINK", "XDG/"])
def test_the_installer_refuses_every_spelling_of_a_dir_that_holds_the_memory(machine, spelling):
    (machine.home / ".local" / "share" / "neuroscifi").mkdir(parents=True)
    (machine.home / "x").mkdir()
    (machine.home / "link").symlink_to(machine.home / ".local" / "share" / "neuroscifi")
    extra = {}
    if spelling == "LINK":
        folder = str(machine.home / "link")
    elif spelling == "XDG/":
        extra = {"XDG_DATA_HOME": f"{machine.home}/.local/share/"}
        folder = str(machine.home / ".local" / "share" / "neuroscifi")
    else:
        folder = f"{machine.home}/{spelling}"
    code, text = machine.install("--core", "--dir", folder, **extra)
    assert code == 2 and "choose a folder of its own" in text, text


def _settings_folder_app(m, recorded):
    """The reviewer's case: an installer-made app whose folder is the settings folder, recorded as `recorded`."""
    installed(m)
    config = m.home / ".config" / "neuroscifi"
    _write(config / "pocket" / "server.key", "key", 0o600)
    for name in ("pyproject.toml", "src", ".git", ".venv"):
        shutil.move(str(m.app / name), str(config / name))
    shutil.rmtree(m.app)
    state = m.state / "install.json"
    state.write_text(state.read_text().replace(f'"dir": "{m.app}"', f'"dir": "{recorded}"'))
    return config


@pytest.mark.parametrize("spelling", ["{h}/.config//neuroscifi", "{h}/.config/neuroscifi/.", "{h}/.config/neuroscifi/",
                                      "{h}/link"])
def test_an_app_recorded_with_another_spelling_of_the_settings_folder_keeps_the_keys(machine, spelling):
    (machine.home / "link").symlink_to(machine.home / ".config" / "neuroscifi")
    config = _settings_folder_app(machine, spelling.format(h=machine.home))
    code, text = machine.run("--uninstall", "--yes", FAKE_NSF_OLD=1)
    assert code == 0, text
    assert (config / "pocket" / "server.key").read_text() == "key" and (config / "setup.json").exists()
    assert "it holds what stays" in text and not (config / ".venv").exists()


@pytest.mark.parametrize("record", ["writable by others", "another form"])
def test_the_installers_removal_keeps_the_app_whole_when_the_setup_record_cannot_be_read(machine, record):
    app = machine.home / "apps" / "nsf"
    installed(machine, "--dir", str(app))
    _write(app / "memory", "an individual", 0o600)                 # no database name
    path = machine.home / ".config" / "neuroscifi" / "setup.json"
    if record == "writable by others":
        _record_db(machine, app / "memory")
        path.chmod(0o666)
    else:
        path.write_text(f'{{"db": "{app / "memory"}", "version": 2}}\n')     # on one line: not read plainly
    code, text = machine.run("--uninstall", "--yes", "--everything", FAKE_NSF_OLD=1)
    assert code == 0, text
    assert (app / "memory").read_text() == "an individual" and not (app / ".venv").exists()
    assert "the individual setup's record names (~/.config/neuroscifi/setup.json)" in text
    assert "Nothing of your Neuro agent's memory was kept" not in text
    assert "Your Neuro agent's memory may still be in the app folder kept above" in text


def test_an_app_folder_with_glob_characters_still_leaves_its_environment_out_of_the_search(machine):
    app = machine.home / "apps" / "n[sf]*"
    installed(machine, "--dir", str(app))
    _write(app / ".venv" / "lib" / "cache.sqlite", "a library's own", 0o644)    # inside .venv: not someone's memory
    code, text = machine.run("--uninstall", "--yes", FAKE_NSF_OLD=1)
    assert code == 0, text
    assert not app.exists() and "it holds what stays" not in text


# ---- the Mac memory service: the installer's removal covers what nsf uninstall's does ---------------------------------

PROVIDERS_JSON = Path(__file__).resolve().parents[1] / "deploy" / "macos" / "providers.json"
LAUNCHCTL = '#!/bin/sh\necho "launchctl $*" >> "$FAKE_LOG"\n'


def mac_memory_files(m):
    """Every `installs` path of the memory provider in a fake home (a log with its older part), plus the user's own."""
    installs = [i for s in json.loads(PROVIDERS_JSON.read_text())["services"].values() for p in s
                for i in p.get("installs", [])]
    for item in installs:
        path = m.home / item["path"][2:]
        if item["role"] in ("venv", "cache", "sockets", "weights", "vm", "runtime"):
            _write(path / "inner", "y")
        else:
            _write(path, "x", 0o644)
            if item["role"] == "log":
                _write(Path(str(path) + ".1"), "old", 0o644)
    for mine in ("Library/LaunchAgents/com.example.plist", "Library/Caches/other/f",
                 ".local/share/neuroscifi/venvs/mine/f"):
        _write(m.home / mine, "mine", 0o644)
    _write(m.shims / "launchctl", LAUNCHCTL)
    return installs


def test_the_sh_list_of_the_memory_service_is_the_providers_installs(machine):
    installed(machine)
    from_json = {str(machine.home / i["path"][2:]) for s in json.loads(PROVIDERS_JSON.read_text())["services"].values()
                 for p in s for i in p.get("installs", []) if i["role"] not in ("config", "key", "weights")}
    text = (Path(__file__).resolve().parents[1] / "scripts" / "install" / "install.sh").read_text()
    body = text[text.index("rm_mac_apps() {"):text.index("# the folders that held only those")]
    listed = set()
    for token in body.replace("\\\n", " ").split():
        if token.startswith('"$HOME_REAL/'):
            listed.add(str(machine.home / token.strip('"')[len("$HOME_REAL/"):]))
    assert {p for p in listed if not p.endswith(".1")} == from_json


@pytest.mark.parametrize("level", [(), ("--everything",)])
def test_without_a_working_nsf_the_installer_removes_the_mac_memory_service_too(machine, level):
    installed(machine)
    individual = machine.home / ".local" / "share" / "neuroscifi" / "individual.sqlite"
    individual.write_text("memory")
    installs = mac_memory_files(machine)
    before = home_files(machine)
    code, text = machine.run("--uninstall", "--dry-run", FAKE_NSF_OLD=1)
    assert code == 0 and home_files(machine) == before and "launchctl" not in "".join(machine.calls())
    for name in ("neuroscifi.memory.plist", "neuroscifi.memory-ports.plist", "venvs/memory", "memory.log",
                 "neuroscifi.tts.plist", "venvs/tts", "tts.log"):
        assert name in text, name
    code, text = machine.run("--uninstall", "--yes", *level, FAKE_NSF_OLD=1)
    assert code == 0, text
    left = home_files(machine)
    labels = sorted({Path(i["path"]).stem for i in installs if i["role"] == "agent"})   # shared agents once
    assert {"neuroscifi.memory", "neuroscifi.asr", "neuroscifi.asr-front"} <= set(labels)
    assert sorted(c for c in machine.calls() if c.startswith("launchctl")) == sorted(
        f"launchctl bootout gui/{os.getuid()}/{label}" for label in labels)
    for item in installs:
        rel = item["path"][2:]
        if item["role"] in ("config", "key"):
            assert (rel in left) == (not level), rel          # the user's: kept unless everything
        elif item["role"] != "weights":
            assert rel not in left and rel + ".1" not in left, rel
    for kept in ("Library/LaunchAgents/com.example.plist", "Library/Caches/other/f"):
        assert kept in left, kept
    assert (".local/share/neuroscifi/venvs/mine/f" in left) == (not level)     # yours, in the data folder
    assert (".local/share/neuroscifi/individual.sqlite" in left) == (not level)
    assert "Library/Logs/neuroscifi" not in left and "Library/Caches/neuroscifi" not in left
    assert ".local/state/neuroscifi/run" not in left


COLIMA = ('#!/bin/sh\necho "colima $* COLIMA_HOME=$COLIMA_HOME LIMA_HOME=$LIMA_HOME DOCKER_CONFIG=$DOCKER_CONFIG '
          'HOME=$HOME FAKE_LOG=$FAKE_LOG" >> {log}\n')       # the installer runs it with env -i: the log path is written in


def test_without_a_working_nsf_the_installer_deletes_the_search_engines_machine_with_its_own_colima(machine):
    """MS-19: the search engine's virtual machine is deleted by NeuroSciFi's own colima, with NeuroSciFi's own folders
    only, before its folder and that colima go; a Colima, Lima or Docker of the person's own is left as it is."""
    installed(machine)
    mac_memory_files(machine)
    vm = machine.home / ".local/share/neuroscifi/vm"
    _write(vm / "nsf-search" / "colima.yaml", "cpu: 2\n", 0o600)
    _write(vm / "_lima" / "colima-nsf-search" / "diffdisk", "disk", 0o600)
    colima = machine.home / ".local/share/neuroscifi/runtimes/search/bin/colima"
    _write(colima, COLIMA.format(log=shlex.quote(str(machine.log))))
    theirs = (".colima/default/colima.yaml", ".lima/default/lima.yaml", ".docker/config.json",
              "Library/Caches/lima/download/by-url-sha256/x/data")
    for mine in theirs:
        _write(machine.home / mine, "theirs", 0o644)
    code, text = machine.run("--uninstall", "--yes", FAKE_NSF_OLD=1)
    assert code == 0, text
    deleted = [c for c in machine.calls() if c.startswith("colima ")]
    assert deleted == [f"colima delete --profile nsf-search --force --data COLIMA_HOME={vm} "
                       f"LIMA_HOME={vm}/_lima DOCKER_CONFIG={vm}/_docker HOME={machine.home} FAKE_LOG="]
    left = home_files(machine)
    assert ".local/share/neuroscifi/vm" not in left and ".local/share/neuroscifi/runtimes" not in left
    for mine in theirs:
        assert mine in left, mine


def test_the_installers_removal_keeps_an_individual_when_a_folder_above_the_removed_one_is_a_link(machine):
    installed(machine)
    mac_memory_files(machine)
    caches = machine.home / "Library" / "Caches"
    shutil.move(str(caches), str(machine.base / "extcaches"))
    caches.symlink_to(machine.base / "extcaches")
    db = machine.home / "Library/Caches/neuroscifi/memory/mine.sqlite"
    _write(db, "memory", 0o644)
    _record_db(machine, db)
    machine.env["FAKE_NSF_OLD"] = "1"
    code, text = machine.run("--uninstall", "--yes", FAKE_NSF_OLD=1)
    assert code == 0, text
    assert (machine.base / "extcaches/neuroscifi/memory/mine.sqlite").read_text() == "memory"


# ---- the qualified build: release/QUALIFIED.json stamped into the installer by scripts/site/build_site.py -------------

def _archive(m, commit, fmt, prefix=None):
    """git archive of the stand-in repository, as scripts/release/qualify.py makes it."""
    prefix = prefix or f"neuroscifi-{commit}/"
    return subprocess.run(["git", "-C", str(m.repo), "archive", f"--format={fmt}", f"--prefix={prefix}", commit],
                          capture_output=True, check=True).stdout


def qualify(m, commit, version="1.0.0"):
    """The installer as the site serves it once `commit` is qualified: RELEASE_VERSION, APP_COMMIT and
    APP_ARCHIVE_SHA256 (the sha256 of the commit's uncompressed git archive) set, each on its one empty line."""
    digest = hashlib.sha256(_archive(m, commit, "tar")).hexdigest()
    text = m.script.read_text()
    for key, value in (("RELEASE_VERSION", version), ("APP_COMMIT", commit), ("APP_ARCHIVE_SHA256", digest)):
        assert text.count(f"\n{key}=\n") == 1, key
        text = text.replace(f"\n{key}=\n", f"\n{key}={value}\n")
    m.script.write_text(text)
    return digest


def test_nothing_qualified_installs_main_as_today_and_says_development_build(machine):
    later = upstream_commit(machine, "2")
    code, text = machine.run("--dry-run", "--repo", str(machine.repo), "--core")
    assert code == 0 and "a development build: main as it is now, not a qualified release" in text
    code, text = machine.install("--core")
    assert code == 0, text
    assert "a development build: main as it is now, not a qualified release" in text
    assert _git("rev-parse", "HEAD", cwd=machine.app) == later
    assert _git("symbolic-ref", "--short", "HEAD", cwd=machine.app) == "main"          # today's clone of main


def test_a_qualified_installer_installs_its_commit_when_main_has_moved_on(machine):
    qualified = _git("rev-parse", "HEAD", cwd=machine.repo)
    later = upstream_commit(machine, "2")
    qualify(machine, qualified)
    code, text = machine.install("--core")
    assert code == 0, text
    assert _git("rev-parse", "HEAD", cwd=machine.app) == qualified != later
    assert (machine.app / "src" / "neuroscifi" / "cli.py").read_text() == "VERSION = 1\n"
    assert f"NeuroSciFi 1.0.0, the qualified build (commit {qualified})" in text and "development build" not in text
    log = (machine.state / "install.log").read_text()
    assert f"fetch -q --depth 1 -- origin {qualified}" in log and "clone" not in log          # by its id
    assert (machine.app / ".git" / "neuroscifi-installed").read_text().strip() == qualified


def test_a_qualified_installer_stops_when_the_fetched_head_is_not_its_commit(machine):
    qualified = _git("rev-parse", "HEAD", cwd=machine.repo)
    qualify(machine, qualified)
    real = shutil.which("git")
    (machine.shims / "git").unlink()                     # a git whose rev-parse HEAD names another commit
    _write(machine.shims / "git", f'#!/bin/sh\nif [ "$3 $4" = "rev-parse HEAD" ]; then echo {"e" * 40}; exit 0; fi\n'
                                  f'exec {real} "$@"\n')
    code, text = machine.install("--core")
    assert code == 2, text
    assert f"is commit {'e' * 40}, not the qualified commit {qualified}, so nothing was installed" in text
    assert not machine.app.exists() and not list(machine.app.parent.glob(".neuroscifi-app.*"))


def test_ref_overrides_the_qualified_build_and_says_it_is_not_the_qualified_build(machine):
    qualified = _git("rev-parse", "HEAD", cwd=machine.repo)
    later = upstream_commit(machine, "2")
    qualify(machine, qualified)
    code, text = machine.install("--core", "--ref", "main")
    assert code == 0, text
    assert _git("rev-parse", "HEAD", cwd=machine.app) == later
    assert f"main (--ref), not the qualified build (NeuroSciFi 1.0.0 is commit {qualified})" in text


def test_a_qualified_installer_moves_an_install_on_main_to_its_commit_and_keeps_one_with_changes(machine):
    qualified = _git("rev-parse", "HEAD", cwd=machine.repo)
    (machine.repo / "notes.md").write_text("later, same version\n")   # a newer version is never moved back (below)
    _git("add", "notes.md", cwd=machine.repo)
    _git("commit", "-qm", "notes", cwd=machine.repo)
    later = _git("rev-parse", "HEAD", cwd=machine.repo)
    assert machine.install("--core")[0] == 0                                    # a development install: main
    assert _git("rev-parse", "HEAD", cwd=machine.app) == later
    qualify(machine, qualified)
    (machine.app / "src" / "neuroscifi" / "cli.py").write_text("MINE = True\n")
    code, text = machine.install("--core")
    assert code == 0 and "kept as it is: it has changes of yours" in text
    assert _git("rev-parse", "HEAD", cwd=machine.app) == later and "MINE" in (
        machine.app / "src" / "neuroscifi" / "cli.py").read_text()
    _git("checkout", "-q", "--", ".", cwd=machine.app)
    code, text = machine.install("--core")
    assert code == 0, text
    assert f"moved to the qualified commit {qualified} (NeuroSciFi 1.0.0)" in text
    assert _git("rev-parse", "HEAD", cwd=machine.app) == qualified
    assert (machine.app / "src" / "neuroscifi" / "cli.py").read_text() == "VERSION = 1\n"
    code, text = machine.install("--core")                                       # control: already there
    assert code == 0 and "already up to date" in text and _git("rev-parse", "HEAD", cwd=machine.app) == qualified


def test_a_qualified_installer_keeps_a_clone_of_yours_on_another_branch_or_with_commits_of_yours(machine):
    qualified = _git("rev-parse", "HEAD", cwd=machine.repo)
    mine = machine.base / "mine"
    full_clone(machine, mine)
    (mine / "notes.md").write_text("mine\n")
    _git("add", "notes.md", cwd=mine)
    _git("commit", "-qm", "mine", cwd=mine)
    ahead = _git("rev-parse", "HEAD", cwd=mine)
    qualify(machine, qualified)
    code, text = machine.install("--core", "--dir", str(mine))
    assert code == 0 and "commits the qualified commit does not have" in text
    assert _git("rev-parse", "HEAD", cwd=mine) == ahead
    _git("checkout", "-qb", "feature", cwd=mine)
    code, text = machine.install("--core", "--dir", str(mine))
    assert code == 0 and "kept as it is: it is on the branch feature, not main" in text


def test_without_git_a_qualified_installer_checks_the_archive_and_a_tampered_one_changes_nothing(machine):
    qualified = _git("rev-parse", "HEAD", cwd=machine.repo)
    upstream_commit(machine, "2")
    qualify(machine, qualified)
    good = machine.base / "good.tar.gz"
    good.write_bytes(_archive(machine, qualified, "tar.gz"))
    staging = machine.base / "tampered" / f"neuroscifi-{qualified}"
    _app_tree(staging, version="666")                    # the same names, other bytes
    bad = machine.base / "bad.tar.gz"
    subprocess.run(["tar", "-czf", str(bad), "-C", str(staging.parent), staging.name], check=True)
    machine.without("git")
    before = tree(machine.home)
    github = "https://github.com/MoRohn/neuroscifi.git"
    code, text = machine.install("--core", "--repo", github, FAKE_RELEASE_ASSET=bad)
    assert code == 2, text
    assert "is not the qualified one (its sha256 differs), so nothing was unpacked and nothing was installed" in text
    url = f"https://github.com/MoRohn/neuroscifi/releases/download/source-{qualified}/neuroscifi-{qualified}.tar.gz"
    assert f"curl {url}" in machine.calls()
    assert not machine.app.exists() and not (machine.home / ".local" / "bin" / "uv").exists()
    assert {k for k in tree(machine.home)} - set(before) <= {".local", ".local/state", ".local/state/neuroscifi",
                                                              ".local/state/neuroscifi/install.json",
                                                              ".local/state/neuroscifi/install.log"}
    code, text = machine.install("--core", "--repo", github, FAKE_RELEASE_ASSET=good)
    assert code == 0, text
    assert (machine.app / ".neuroscifi-archive").read_text() == f"{qualified}\n"
    assert (machine.app / "src" / "neuroscifi" / "cli.py").read_text() == "VERSION = 1\n"


# DAY 1, UAT-01 package 9: never back to an older build; an install made without git is updated; a stop names its cause


def _requalify(m, commit, version):
    _script_for(m.script, m.impl / "uv-install.sh")      # the installer as the site serves it for the newer build
    return qualify(m, commit, version)


def test_a_qualified_installer_never_moves_an_install_back_to_an_older_build(machine):
    qualified = _git("rev-parse", "HEAD", cwd=machine.repo)                    # version 0.7.1
    later = upstream_commit(machine, "2")                                      # version 0.7.2
    assert machine.install("--core")[0] == 0                                  # a development install: main
    qualify(machine, qualified)
    code, text = machine.install("--core")
    assert code == 0, text
    assert "kept as it is: it holds NeuroSciFi 0.7.2, newer than this installer's 0.7.1" in text
    assert "an install never goes back to an older build" in text
    assert _git("rev-parse", "HEAD", cwd=machine.app) == later
    assert (machine.app / "src" / "neuroscifi" / "cli.py").read_text() == "VERSION = 2\n"


def test_without_git_an_archive_install_is_updated_to_the_qualified_build_and_never_back(machine):
    first = _git("rev-parse", "HEAD", cwd=machine.repo)
    github = "https://github.com/MoRohn/neuroscifi.git"
    machine.without("git")
    qualify(machine, first)
    one = machine.base / "one.tar.gz"
    one.write_bytes(_archive(machine, first, "tar.gz"))
    assert machine.install("--core", "--repo", github, FAKE_RELEASE_ASSET=one)[0] == 0
    (machine.app / ".venv").mkdir(exist_ok=True)
    (machine.app / ".venv" / "kept").write_text("environment\n")
    second = upstream_commit(machine, "2")
    _requalify(machine, second, "1.1.0")
    two = machine.base / "two.tar.gz"
    two.write_bytes(_archive(machine, second, "tar.gz"))
    code, text = machine.install("--core", "--repo", github, FAKE_RELEASE_ASSET=two)
    assert code == 0, text
    assert f"updated to NeuroSciFi 1.1.0 (commit {second})" in text
    assert (machine.app / ".neuroscifi-archive").read_text() == f"{second}\n"
    assert (machine.app / "src" / "neuroscifi" / "cli.py").read_text() == "VERSION = 2\n"
    assert (machine.app / ".venv" / "kept").read_text() == "environment\n"              # its environment moves along
    assert not list(machine.app.parent.glob(".neuroscifi-app.*"))
    _requalify(machine, first, "1.0.0")                                       # an older installer opened again
    code, text = machine.install("--core", "--repo", github, FAKE_RELEASE_ASSET=one)
    assert code == 0, text
    assert "kept as it is: it holds NeuroSciFi 0.7.2, newer than this installer's 0.7.1" in text
    assert (machine.app / ".neuroscifi-archive").read_text() == f"{second}\n"


def test_when_the_app_folder_cannot_be_fetched_the_installer_names_the_cause(machine):
    assert machine.install("--core")[0] == 0
    upstream_commit(machine, "2")
    shutil.move(str(machine.repo), str(machine.base / "moved"))               # the repository is gone
    code, text = machine.install("--core")
    assert code == 0, text
    assert "it could not be fetched (kept as it is):" in text, text
    assert "does not appear to be a git repository" in text
