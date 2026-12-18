"""MachineFacts: what this computer is, as detected (DESIGN §3.1): the operating system and its version, the
processor architecture (raw, and normalised so "aarch64" and "arm64" compare equal), the chip and the system, the
processor count, the memory, the accelerators and the runtimes found on the PATH. Shown by `nsf machine facts`;
selection never uses a machine's name, only these facts.

Each adapter set reads them its own way (linux/facts.py, darwin/facts.py); this module holds the record, the
portable readers and the one command runner the readers share (tests pass their own `run` and `which`)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import os
import shutil
import subprocess

from . import Unreadable

# The runtimes whose presence is a fact worth showing (found on the PATH; nothing is run to find them).
RUNTIMES = ("docker", "nvidia-ctk", "nvidia-smi", "systemctl", "launchctl", "brew", "colima", "whisper-server",
            "llama-server", "vllm")
COMMAND_TIMEOUT = 10.0
_ARCH = {"aarch64": "arm64", "arm64": "arm64", "x86_64": "x86_64", "amd64": "x86_64"}


def is_dgx_spark() -> bool:
    """Firmware product identity, independent of the host name. Never spawn a GPU probe on a turn."""
    from . import current
    if current().adapters != "linux":
        return False
    from .linux.facts import system
    return system() == "NVIDIA_DGX_Spark"


def native_mac_chat(model, key_file) -> bool:
    """Recognise the installed Metal provider. vLLM-Metal shares its alias and port.

    Setup owns the hardware check. Consult the actual launcher and its settings on
    each check so a provider switch during generation also invalidates the reply.
    """
    from pathlib import Path
    from . import current
    machine = current()
    if machine.adapters != "darwin" or not key_file:
        return False
    home = Path.home()
    try:
        choices = machine.providers.for_service("model")
        if not choices or choices[0].id != "llama-cpp":
            return False
        runner = machine.providers.runner(choices[0], home=home)
        if not runner or not runner.installed(home):
            return False
        cfg = runner.read_config(home) or {}
        return (cfg.get("service") == "model" and cfg.get("format") == 1 and cfg.get("metal") is True
                and cfg.get("served_name") == model and cfg.get("file") == model + ".gguf"
                and cfg.get("server") == str(runner.program(home))
                and cfg.get("port") == 8811 and cfg.get("key_file") == str(key_file)
                and cfg.get("max_len") == 32768 and cfg.get("slots") in (1, 4)
                and cfg.get("ctx") == 32768 * cfg["slots"])
    except (OSError, ValueError, RecursionError):
        return False


def normalise_arch(raw: str) -> str:
    """"aarch64" (Linux) and "arm64" (macOS) are one architecture; so are "x86_64" and "amd64"."""
    return _ARCH.get(str(raw).lower(), str(raw).lower())


@dataclass(frozen=True)
class MachineFacts:
    os: str                             # "linux" | "macos" | the kernel's own name
    os_version: str | None
    arch: str                           # as the kernel names it ("aarch64", "arm64", "x86_64")
    arch_normalised: str                # "arm64" | "x86_64" | ...
    chip: str | Unreadable
    system: str | Unreadable            # the maker's name of the computer (DMI on Linux, hw.model on a Mac)
    cpus: int | None
    memory_total_bytes: int | Unreadable
    accelerators: tuple = ()            # ({"kind": "cuda" | "metal", "name", "memory_bytes", "memory_semantics",
    #                                       "source"}, ...)
    runtimes: dict = field(default_factory=dict)   # {name: path or None}

    def as_dict(self) -> dict:
        out = asdict(self)
        for key, value in out.items():
            if isinstance(value, dict) and set(value) == {"reason"} and isinstance(getattr(self, key), Unreadable):
                out[key] = {"unreadable": value["reason"]}
        out["accelerators"] = [dict(a) for a in self.accelerators]
        return out


def run(argv, timeout=COMMAND_TIMEOUT) -> subprocess.CompletedProcess:
    """One read-only command, never raising (exit 127 and the error when it cannot be run)."""
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, errors="replace", timeout=timeout, check=False, cwd="/")
    except (OSError, subprocess.SubprocessError) as error:
        return subprocess.CompletedProcess(argv, 127, "", f"{type(error).__name__}: {error}")


def output(run_, argv) -> str | Unreadable:
    """The first line of a command's output, or why there is none."""
    done = run_(argv, COMMAND_TIMEOUT)
    text = (getattr(done, "stdout", "") or "").strip()
    if getattr(done, "returncode", 1) != 0 or not text:
        why = (getattr(done, "stderr", "") or "").strip().splitlines()
        return Unreadable(f"{argv[0]} gave no answer" + (f" ({why[-1][:120]})" if why else ""))
    return text.splitlines()[0].strip()


def physical_memory() -> int | Unreadable:
    """The machine's memory from the C library (page size times physical pages), where it has both."""
    try:
        size, pages = os.sysconf("SC_PAGE_SIZE"), os.sysconf("SC_PHYS_PAGES")
    except (AttributeError, ValueError, OSError):
        return Unreadable("the C library does not report the physical memory here")
    return size * pages if size > 0 and pages > 0 else Unreadable("the C library reported no physical memory")


def runtimes(which=None) -> dict:
    which = which or shutil.which
    return {name: which(name) for name in RUNTIMES}
