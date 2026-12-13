"""The sandbox profiles of the Mac services and of the decode child, and the decode child's memory watchdog (Mac
Studio design §8 rows 1-3; packages MS-25p and MS-26p).

  contain(argv, name, values)  the argv that runs `argv` under the profile of `name` (PROFILES) with sandbox-exec,
                               every parameter the profile declares given, and paths resolved: the sandbox compares
                               real paths (/private/tmp, never /tmp), so a path given through a link would match
                               nothing;
  watch(proc, cap)             polls a child's physical footprint every 20 ms and kills its process group past `cap`
                               bytes: macOS accepts no RLIMIT_AS (the macOS runner's probe, 2026-12-05), so this is
                               the decode child's memory bound there. Not a hard ceiling: an allocation between two
                               readings can pass the cap by (allocation rate x 20 ms) before the kill. It fails
                               closed: when the footprint cannot be read for UNMEASURED seconds, the child is killed
                               with the verdict "unmeasured". The child must lead its own process group
                               (Popen(..., start_new_session=True)), so the kill reaches whatever it started.

The memory server and its forwarder are launched through contain() and watch() by deploy/macos/memory/launch.py
(MS-20); the other services and artifacts/guarded.py are wired by MS-25 and MS-26, after the negative controls of
deploy/macos/sandbox_probe.py have passed on macOS. `sandbox-exec` is deprecated by Apple but
still shipped, with no supported replacement for command-line programs. The standard library only."""
from __future__ import annotations

import ctypes
import os
from pathlib import Path
import re
import signal
import sys
import time

HERE = Path(__file__).resolve().parent
SANDBOX = HERE / "sandbox"
SANDBOX_EXEC = "/usr/bin/sandbox-exec"
# the profile of each contained process. The model, speech recognition and speech synthesis runtimes sit behind
# the front, on a Unix socket: runtime.sb, which allows no TCP at all. service.sb is for a runtime that must listen
# on a TCP port itself, a named limitation (no profile can refuse a wildcard bind on a port it allows).
PROFILES = {"decode": "decode.sb", "front": "front.sb", "model": "runtime.sb", "asr": "runtime.sb",
            "tts": "runtime.sb", "service-tcp": "service.sb", "memory": "memory.sb", "forward": "forward.sb", "voice-tts": "tts.sb",
            "model-llama": "model.sb", "model-vllm": "model-vllm.sb"}
DERIVED = ("PROGRAM", "LAUNCH")     # set by contain() from argv[0], never by the caller
SWITCHES = ("METAL", "VIRTUAL")     # parameters that are "0" or "1" (memory.sb, tts.sb, model.sb: Apple's GPU;
#                                     model-vllm.sb: a virtual Mac's GPU, GitHub's runner only)
POLL = 0.02                 # seconds between two readings of the footprint (DESIGN §8: 20 ms)
UNMEASURED = 0.1            # seconds of failed readings after which the child is killed, unmeasured
_DECLARED = re.compile(r"^;; params:((?: [A-Z_]+)+)$", re.M)
_PARAM = re.compile(r'\(param "([A-Z_]+)"\)')


def profile_path(name) -> Path:
    if name not in PROFILES:
        raise ValueError(f"no sandbox profile for {name!r} (one of {', '.join(sorted(PROFILES))})")
    return SANDBOX / PROFILES[name]


def declared(name) -> tuple[str, ...]:
    """The parameters the profile of `name` declares in its `;; params:` line, in order."""
    found = _DECLARED.search(profile_path(name).read_text(encoding="utf-8"))
    if not found:
        raise ValueError(f"{PROFILES[name]} declares no parameters")
    return tuple(found.group(1).split())


def used(name) -> set[str]:
    """The parameters the profile's rules use (outside its comments)."""
    text = "\n".join(line.split(";", 1)[0] for line in profile_path(name).read_text(encoding="utf-8").splitlines())
    return set(_PARAM.findall(text))


def _value(key, value) -> str:
    if key in SWITCHES:
        if str(value) not in ("0", "1"):
            raise ValueError(f"{key} is \"0\" or \"1\", not {value!r}")
        return str(value)
    if key.endswith("PORT"):
        text = str(value)
        if not text.isdigit() or not 0 < int(text) < 65536:
            raise ValueError(f"{key} is a port number (1-65535), not {value!r}")
        return str(int(text))
    path = os.fspath(value)
    if not os.path.isabs(path):
        raise ValueError(f"{key} is an absolute path, not {path!r}")
    if key.endswith("SOCKET"):
        # a socket the profile lets its process create and remove: its folder is resolved, its own name never, so a
        # link put at that name (to a Docker socket, say) is not the path the next profile opens
        return os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))
    return os.path.realpath(path)


def launch(program) -> str:
    """The one binary `program` hands over to, resolved: a Python framework build's bin/pythonX.Y is a launcher that
    re-executes Resources/Python.app/Contents/MacOS/Python of the same version (that is what a profile must let it
    start, and nothing else). `program` itself for any other program."""
    bundle = os.path.join(os.path.dirname(os.path.dirname(program)), "Resources", "Python.app", "Contents", "MacOS",
                          "Python")
    if os.path.basename(os.path.dirname(program)) == "bin" and os.path.isfile(bundle):
        return os.path.realpath(bundle)
    return program


def contain(argv, name, values) -> list[str]:
    """`argv` under the sandbox profile of `name`: [sandbox-exec, -f, profile, -D KEY=VALUE ..., *argv]. `values`
    gives every parameter the profile declares except PROGRAM, which is argv[0] resolved (argv[0] must be an
    absolute path), and LAUNCH, which is launch(PROGRAM). Refused (ValueError): an unknown name, a parameter missing or not declared, a relative path, a
    port that is not one, a switch (SWITCHES) that is not "0" or "1"."""
    argv = [os.fspath(a) for a in argv]
    if not argv or not os.path.isabs(argv[0]):
        raise ValueError("the program to contain is given by its absolute path")
    wanted = set(declared(name)) - set(DERIVED)
    given = set(values)
    if given != wanted:
        missing, extra = sorted(wanted - given), sorted(given - wanted)
        raise ValueError(f"the {PROFILES[name]} parameters differ: missing {missing or 'none'}, unexpected "
                         f"{extra or 'none'}")
    program = os.path.realpath(argv[0])
    resolved = {"PROGRAM": program, "LAUNCH": launch(program)} | {k: _value(k, v) for k, v in values.items()}
    out = [SANDBOX_EXEC, "-f", str(profile_path(name))]
    for key in declared(name):
        out += ["-D", f"{key}={resolved[key]}"]
    return out + argv


# ---- the memory watchdog ------------------------------------------------------------------------------------------

class _RusageInfoV0(ctypes.Structure):
    """struct rusage_info_v0 of <sys/resource.h> (macOS): ri_phys_footprint is what Activity Monitor calls Memory."""
    _fields_ = [("ri_uuid", ctypes.c_uint8 * 16), ("ri_user_time", ctypes.c_uint64),
                ("ri_system_time", ctypes.c_uint64), ("ri_pkg_idle_wkups", ctypes.c_uint64),
                ("ri_interrupt_wkups", ctypes.c_uint64), ("ri_pageins", ctypes.c_uint64),
                ("ri_wired_size", ctypes.c_uint64), ("ri_resident_size", ctypes.c_uint64),
                ("ri_phys_footprint", ctypes.c_uint64), ("ri_proc_start_abstime", ctypes.c_uint64),
                ("ri_proc_exit_abstime", ctypes.c_uint64)]


_LIBSYSTEM = []


def _darwin_footprint(pid) -> int:
    if not _LIBSYSTEM:
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
        lib.proc_pid_rusage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.POINTER(_RusageInfoV0)]
        lib.proc_pid_rusage.restype = ctypes.c_int
        _LIBSYSTEM.append(lib)
    info = _RusageInfoV0()
    if _LIBSYSTEM[0].proc_pid_rusage(int(pid), 0, ctypes.byref(info)) != 0:      # 0: RUSAGE_INFO_V0
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    return int(info.ri_phys_footprint)


def _linux_footprint(pid) -> int:
    """The resident size (/proc/PID/statm): Linux's stand-in, so the watchdog is tested on Linux too. The product
    keeps RLIMIT_AS there."""
    with open(f"/proc/{int(pid)}/statm", encoding="ascii") as fh:
        return int(fh.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")


def footprint(pid) -> int:
    """The process's physical memory in bytes: phys_footprint on macOS (proc_pid_rusage), the resident size on
    Linux. OSError when the process cannot be read (it ended)."""
    return _darwin_footprint(pid) if sys.platform == "darwin" else _linux_footprint(pid)


def watch(proc, cap, *, seconds=None, poll=POLL, read=footprint, unmeasured=UNMEASURED) -> dict:
    """Wait for `proc` (a subprocess.Popen started with start_new_session=True), killing its process group when its
    footprint passes `cap` bytes, when it runs past `seconds`, or when its footprint cannot be read for `unmeasured`
    seconds. {"verdict": "finished" | "resource_limit" | "unmeasured", "why": None | "memory" | "time" |
    "unmeasured", "peak": the largest footprint read, "readings", "returncode"}."""
    try:
        leads = os.getpgid(proc.pid) == proc.pid
    except ProcessLookupError:
        leads = proc.poll() is not None
    if not leads:
        proc.kill()
        proc.wait()
        raise ValueError("watch() needs a child that leads its own process group (start_new_session=True)")
    end = None if seconds is None else time.monotonic() + seconds
    peak = readings = 0
    why = failing = None
    while proc.poll() is None:
        try:
            now = read(proc.pid)
        except (OSError, ValueError, IndexError):
            now = None
        if now is None:
            failing = failing or time.monotonic()
            if time.monotonic() - failing >= unmeasured:
                why = "unmeasured"
        else:
            failing = None
            readings += 1
            peak = max(peak, now)
            if now > cap:
                why = "memory"
        if why is None and end is not None and time.monotonic() > end:
            why = "time"
        if why is not None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            break
        time.sleep(poll)
    proc.wait()
    verdict = "finished" if why is None else "unmeasured" if why == "unmeasured" else "resource_limit"
    return {"verdict": verdict, "why": why, "peak": peak, "readings": readings, "returncode": proc.returncode}
