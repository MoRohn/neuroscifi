"""scripts/install/install.sh, the one-line installer (docs/install/VALIDATION.md has the clean-container runs).

The script runs with a PATH of shims (uname, nvidia-smi, docker, df, curl, uv, sysctl and the app's own nsf) and a
short list of the host's basic tools, so each case decides what the computer looks like; /proc/meminfo and
/etc/dgx-release come from NSF_INSTALL_SYSROOT, the script's one hook for tests. git is the real one, against a tiny
local repository that stands in for NeuroSciFi. Every case runs under `sh`, and under dash and busybox ash when they
are on PATH (Debian's and Alpine's /bin/sh). Each run gets a new session, so it has no terminal unless the case gives
it one (a pty)."""
import json
import os
from pathlib import Path
import select
import shutil
import signal
import stat
import subprocess
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "install" / "install.sh"
TOOLS = ("awk", "sed", "grep", "cat", "mkdir", "rm", "mv", "ln", "chmod", "date", "tr", "head", "tail", "dirname",
         "basename", "id", "tar", "gzip", "mktemp", "cp", "touch", "readlink", "env", "ls", "sleep", "sh", "git")
GIB_KB = 1024 * 1024
SCHEMA = {"os", "arch", "machine", "machine_label", "memory_gib", "disk_free_gb", "gpu", "docker", "cdi", "python312",
          "uv", "git", "network", "recommend", "reasons", "fixes", "existing"}


def _shells():
    found = [("sh", ["sh"])]
    if shutil.which("dash"):
        found.append(("dash", [shutil.which("dash")]))
    if shutil.which("busybox"):
        found.append(("busybox", [shutil.which("busybox"), "sh"]))
    return found


SHELLS = _shells()

# ---- the shims ------------------------------------------------------------------------------------------------------

UNAME = """#!/bin/sh
case $1 in -s) echo "$FAKE_OS" ;; -m) echo "$FAKE_ARCH" ;; *) echo "$FAKE_OS" ;; esac
"""
NVIDIA_SMI = """#!/bin/sh
echo "$FAKE_GPU"
"""
DOCKER = """#!/bin/sh
case $FAKE_DOCKER in
  usable) if [ "$FAKE_CDI" = 1 ]; then
            echo '{"ServerVersion":"28.3.0","DiscoveredDevices":[{"Source":"cdi","ID":"nvidia.com/gpu=all"}]}'
          else echo '{"ServerVersion":"28.3.0","DiscoveredDevices":[]}'; fi ;;
  no-permission) echo 'permission denied while trying to connect to the Docker daemon socket' >&2; exit 1 ;;
  *) echo 'Cannot connect to the Docker daemon at unix:///var/run/docker.sock' >&2; exit 1 ;;
esac
"""
DF = """#!/bin/sh
echo "Filesystem 1024-blocks Used Available Capacity Mounted on"
echo "/dev/fake 999999999 1 $FAKE_DISK_KB 1% /"
"""
SYSCTL = """#!/bin/sh
echo 68719476736
"""
# reachability (-w) answers by FAKE_NET; downloads: the uv installer and GitHub's archive of the app
CURL = """#!/bin/sh
url='' out='' probe=0
while [ $# -gt 0 ]; do
  case $1 in -o) out=$2; shift ;; -w) probe=1; shift ;; http*) url=$1 ;; esac
  shift
done
echo "curl $url" >> "$FAKE_LOG"
if [ "$FAKE_NET" = down ]; then [ $probe = 1 ] && printf 000; exit 6; fi
if [ $probe = 1 ]; then
  case "$FAKE_NET:$url" in nohf:*huggingface*) printf 000; exit 6 ;; esac
  printf 200; exit 0
fi
case $url in
  https://astral.sh/uv/install.sh)
    printf '#!/bin/sh\\nmkdir -p "$UV_INSTALL_DIR" && cp "%s" "$UV_INSTALL_DIR/uv" && chmod +x "$UV_INSTALL_DIR/uv"\\n' \\
      "$FAKE_UV" > "$out" ;;
  https://codeload.github.com/*) cp "$FAKE_TARBALL" "$out" ;;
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
       sleep "${FAKE_PIP_SLEEP:-0}"
       cp "$FAKE_NSF" "$(dirname "$py")/nsf" && chmod +x "$(dirname "$py")/nsf" ;;
esac
"""
# the app's nsf: setup writes a record (or not), check prints a first answer; exit codes from the case
NSF = """#!/bin/sh
echo "nsf $*" >> "$FAKE_LOG"
case $1 in
  --version) echo "nsf 0.7.0" ;;
  setup) if [ "$FAKE_SETUP_RECORD" != 0 ]; then
           mkdir -p "$HOME/.config/neuroscifi"
           printf '{\\n  "db": "%s",\\n  "profile": "core",\\n  "version": 2\\n}\\n' \\
             "$HOME/.local/share/neuroscifi/individual.sqlite" > "$HOME/.config/neuroscifi/setup.json"
         fi
         echo "nsf setup ran"; exit "${FAKE_SETUP_EXIT:-0}" ;;
  check) echo "NeuroSciFi check: is it ready for its first question?"; echo "Your Neuro agent: Hello."
         exit "${FAKE_CHECK_EXIT:-0}" ;;
  start) echo "nsf start ran"; [ -t 0 ] && echo "start has a terminal"; exit 0 ;;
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
        self.script = base / "install.sh"         # outside any NeuroSciFi folder, as a downloaded script is
        shutil.copy(SCRIPT, self.script)
        for name in TOOLS:
            found = shutil.which(name)
            if found:
                (self.shims / name).parent.mkdir(parents=True, exist_ok=True)
                (self.shims / name).symlink_to(found)
        self.impl = base / "impl"
        _write(self.impl / "uv", UV)
        _write(self.impl / "nsf", NSF)
        for name, text in (("uname", UNAME), ("docker", DOCKER), ("df", DF), ("curl", CURL), ("sysctl", SYSCTL),
                           ("nvidia-smi", NVIDIA_SMI)):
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


def test_linux_with_nvidia_docker_and_64_gib_gets_the_standard_install_but_not_as_a_reference(machine):
    nvidia(machine)
    machine.env.update(FAKE_DOCKER="usable")
    machine.memory(62.6)                 # what a computer sold with 64 GiB shows
    code, report = machine.check()
    assert code == 0 and report["machine"] == "linux-nvidia" and report["recommend"] == "standard"
    assert report["reasons"] == ["not a reference machine: setup checks each service and says if one cannot run"]
    assert report["docker"] == "usable" and report["gpu"]["name"] == "NVIDIA RTX 6000 Ada Generation"


def test_linux_without_a_gpu_gets_the_core_install_with_the_reason(machine):
    code, report = machine.check()
    assert code == 0 and (report["machine"], report["recommend"]) == ("linux", "core")
    assert report["gpu"] == {"nvidia": False, "name": None} and report["docker"] == "missing"
    assert report["reasons"] == ["no NVIDIA GPU was found: the local model, memory by meaning and voice need one"]
    code, text = machine.run("--check")
    assert code == 0 and "the core install: NeuroSciFi without its four services, because" in text
    assert "no NVIDIA GPU was found" in text and "nothing was changed" in text


def test_docker_closed_to_the_account_gives_the_core_install_and_the_usermod_fix(machine):
    nvidia(machine)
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
    nvidia(machine)
    machine.env.update(FAKE_DOCKER="usable", FAKE_CDI="0")
    machine.memory(128)
    report = machine.check()[1]
    assert report["cdi"] is False and report["recommend"] == "core"
    assert any("nvidia-ctk cdi generate" in fix for fix in report["fixes"])


def test_low_memory_gives_the_core_install_with_the_number(machine):
    nvidia(machine)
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
    nvidia(machine)
    machine.env.update(FAKE_DOCKER="usable")
    machine.memory(128)
    report = machine.check()[1]
    assert report["recommend"] == "core" and "60 GB free disk: the services' download needs about 94 GB" in \
        report["reasons"]


@pytest.mark.parametrize("arch", ["arm64", "x86_64"])
def test_a_mac_is_told_not_yet_with_exit_4_and_nothing_changes(machine, arch):
    machine.env.update(FAKE_OS="Darwin", FAKE_ARCH=arch)
    (machine.sysroot / "proc" / "meminfo").unlink()
    before = tree(machine.home)
    code, report = machine.check()
    assert code == 4 and report["machine"] == "mac" and report["recommend"] == "unsupported"
    assert report["os"] == "macos" and report["memory_gib"] == 64
    assert report["reasons"] == ["NeuroSciFi does not install on a Mac yet. The Apple Mac Studio is being built as "
                                 "the second reference machine."]
    code, text = machine.install()
    assert code == 4 and "does not install on a Mac yet" in text and "Nothing was changed." in text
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
    nvidia(machine)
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
    for said in ("would install uv from https://astral.sh/uv/install.sh", "would get NeuroSciFi (main)",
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
    assert code == 0 and "Already here    your individual: kept as they are" in text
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
    env = machine.environ(FAKE_PIP_SLEEP=30)
    proc = subprocess.Popen([*machine.shell, str(machine.script), "--repo", str(machine.repo), "--yes",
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


def test_an_interrupted_clone_leaves_no_half_folder(machine):
    (machine.app.parent).mkdir(parents=True)
    (machine.app.parent / "app.partial").mkdir()              # what an interrupted clone leaves
    code, text = machine.install("--core")
    assert code == 0 and not (machine.app.parent / "app.partial").exists() and machine.app.is_dir()


def test_without_a_terminal_and_without_yes_nothing_is_assumed(machine):
    before = tree(machine.home)
    code, text = machine.run("--repo", str(machine.repo), "--core")
    assert code == 2 and "Nothing was changed: there is no terminal to ask for your go-ahead in." in text
    assert "| sh -s -- --yes --repo" in text and "--core" in text
    assert tree(machine.home) == before and not any(c.startswith(("uv", "nsf")) for c in machine.calls())


def test_without_git_the_app_comes_as_githubs_archive(machine):
    machine.without("git")
    archive = machine.base / "app.tar.gz"
    staging = machine.base / "neuroscifi-main"
    _app_tree(staging)
    subprocess.run(["tar", "-czf", str(archive), "-C", str(machine.base), "neuroscifi-main"], check=True)
    code, text = machine.install("--core", "--repo", "https://github.com/MoRohn/neuroscifi.git",
                                 FAKE_TARBALL=archive)
    assert code == 0, text
    assert "curl https://codeload.github.com/MoRohn/neuroscifi/tar.gz/main" in machine.calls()
    assert (machine.app / ".neuroscifi-archive").read_text() == "main\n" and is_app(machine.app)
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
    shutil.copy(SCRIPT, clone / "scripts" / "install" / "install.sh")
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
    for option in ("--check", "--json", "--core", "--without NAME", "--yes", "--dir DIR", "--source DIR", "--ref REF",
                   "--no-start", "--dry-run", "130 interrupted"):
        assert option in text


def test_the_page_command_is_the_contract(machine):
    text = SCRIPT.read_text()
    assert 'PAGE_COMMAND="curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh"' in text
    assert text.rstrip().endswith('main "$@"')           # nothing runs before the last line
    # sudo is only ever said (a fix line, the package command), never run
    run = [line.strip() for line in text.splitlines() if line.strip().startswith(("sudo", "exec sudo", "logged sudo"))]
    assert run == []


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
