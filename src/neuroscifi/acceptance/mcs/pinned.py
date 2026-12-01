"""The pinned product files (PREREGISTRATION 11, Correction 45 part B; ARCHITECTURE 12.4 item 5 and 16.2; EVALUATION_PLAN
10 step 9 and 11). Measurement only.

The list is derived, never written by hand. It is the union of
  (a) every `neuroscifi` module in `sys.modules` after `import neuroscifi.mcs.plasticity` in a fresh interpreter at the
      freeze (`loaded`), and
  (b) every module under src/neuroscifi/ outside acceptance/ that the M1 arm reported importing at the rehearsal at the
      freeze (Correction 40's report; `reported`),
each as a path relative to the repository root in posix form, sorted, with the SHA-256 of its blob at the freeze, so
that two machines derive byte-identical lists.

Isolation. The derivation runs in a child interpreter started as `command()` builds it: `python -I -B -S` with a fresh
bytecode cache (`-X pycache_prefix=`, which is PYTHONPYCACHEPREFIX in the form isolated mode reads: -I ignores every
PYTHON* variable), in an environment that is exactly ENVIRONMENT (FIXED, and HOME and TMPDIR set to a fresh empty
directory): nothing of the caller's environment reaches it. -S is this lane's addition to the registered `-I -B` (the
stricter reading: with it no `.pth` file and no `sitecustomize` runs; the interpreter's site-packages directories are
put on the path after the freeze's tree, plainly, without processing any `.pth`). The module files are the freeze's:
the tree is the freeze commit's `src/`, extracted from git into a fresh directory (never the working tree, never an
installed copy), put first on the path; every `neuroscifi` module must have a `.py` file inside it (refused: a
namespace package, a sourceless `.pyc`, a file outside the tree), every pinned path must be a regular file in the
freeze (refused: a symlink), and no other module may be loaded from that tree (refused: a file of the freeze that
shadows a module of another package). Every arm at a look and at a rehearsal starts the same way (the harness
contract, final.py): its report carries `isolation`, which must equal isolation_expected().

What a look trusts here (PREREGISTRATION 11, the trust paragraph; Correction 46 A.5, as the independent reviewer
confirmed it):
  - the harness's own report: each arm reports the isolation it started in and the modules it imported. The tool
    checks the reports, not that they are true: an arm that reported an isolation it did not use, or fewer imports
    than it made (or that imported a pinned module after reporting), is not found. The harness's code is pinned with
    the measurement package and reviewed; that is the guard;
  - the mechanism not hiding a module: code of the mechanism that deleted an entry from `sys.modules`, or rewrote a
    module's `__file__`, would keep that module out of part (a) and out of the arm's report. Nothing mechanical finds
    it; it rests on the review of the mechanism's code;
  - found, not trusted: an unpinned product import by M1 at a look (the candidate's fault), and an isolation report
    that is not the expected one (own control "isolation", or the candidate's fault).
Where a look reproduces (Correction 46 A.4): a set drawn again and a replay compared field by field are guaranteed
only on the platform (machine()), Python minor version and numpy where the rehearsal ran (runtime()); seal open,
complete, the look and a replay refuse elsewhere, and verify reports it ("run verify on the recorded platform").
"""
from __future__ import annotations

from collections.abc import Mapping
import hashlib
import io
import json
import os
from pathlib import Path
import site
import subprocess
import sys
import tarfile
import tempfile


from . import seal

Refused = seal.Refused
ENTRY = "neuroscifi.mcs.plasticity"           # PREREGISTRATION, Correction 45 part (a): the module imported
PACKAGE = "src/neuroscifi/"                   # what is pinned: modules under it ...
EXCLUDED = "src/neuroscifi/acceptance/"       # ... outside the measurement code (Correction 45 part (b))
FLAGS = ("-I", "-B", "-S")                    # Correction 45: `python -I -B`; -S the stricter reading (module docstring)
FIXED = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "TZ": "UTC"}
ENVIRONMENT = tuple(sorted((*FIXED, "HOME", "TMPDIR")))   # the fixed list: nothing else reaches a child
REGULAR_MODES = ("100644", "100755")
_CACHE: dict = {}
CHILD = """
import json, os, sys
args = json.loads(sys.argv[1])
sys.path.insert(0, args["src"])
sys.path.extend(args["site"])
import neuroscifi.mcs.plasticity
src = os.path.realpath(args["src"]) + os.sep
mods, shadow = [], []
for name, m in sorted(sys.modules.items()):
    f = getattr(m, "__file__", None)
    if name == "neuroscifi" or name.startswith("neuroscifi."):
        mods.append([name, f])
    elif isinstance(f, str) and os.path.realpath(f).startswith(src):
        shadow.append([name, f])
print(json.dumps({"modules": mods, "shadow": shadow, "isolation": %s}))
"""
# What an isolated child reports about itself (the harness's arms return it as `isolation`): the flags of FLAGS, the
# environment's names, a fresh bytecode cache, and the Python minor version.
REPORT = ("{'isolated': sys.flags.isolated, 'dont_write_bytecode': sys.flags.dont_write_bytecode, "
          "'no_site': sys.flags.no_site, 'environment': sorted(os.environ), "
          "'pycache_prefix': sys.pycache_prefix is not None, 'python': '%d.%d' % sys.version_info[:2]}")


def minor(version: str | None = None) -> str:
    """The Python minor version, "3.12", of `version` (default: the running interpreter's)."""
    parts = (version or python()).split(".")
    return ".".join(parts[:2])


def python() -> str:
    """The Python version an arm's interpreter reports (PROBE), recorded in the open line (Corrections 45, 47)."""
    return _probe()["python"]


# What an arm's interpreter is (Corrections 46 and 47): read in a child started exactly as an arm starts (command(),
# environment()), so that nothing of the caller's environment (NPY_DISABLE_CPU_FEATURES or another NPY_* variable, a
# PYTHONPATH with another numpy) changes it. One string for the platform: the operating system (sys.platform), the
# architecture (platform.machine()), the C library that holds libm with its version (platform.libc_ver(); on macOS libm
# is in libSystem, named by the macOS version), and the CPU features numpy was built for and dispatches to on this CPU
# (its exp and log loops differ with them), e.g. "linux;aarch64;glibc 2.43;numpy simd NEON,ASIMD;dispatch ASIMDHP,SVE".
# A part that cannot be read is "unknown", and an "unknown" part never equals anything (Correction 47).
PROBE = r"""
import json, platform, sys
sys.path.extend(json.loads(sys.argv[1]))
if sys.platform == "darwin":
    libm = "libSystem macOS " + (platform.mac_ver()[0] or "unknown")
else:
    lib, version = platform.libc_ver()
    libm = lib + " " + version if lib and version else "unknown"
try:
    import numpy
    from numpy._core import _multiarray_umath as umath
    baseline = ",".join(umath.__cpu_baseline__) or "none"
    dispatch = ",".join(f for f in umath.__cpu_dispatch__ if umath.__cpu_features__.get(f)) or "none"
    version = numpy.__version__
except Exception:
    baseline = dispatch = version = "unknown"
text = ";".join([sys.platform, platform.machine() or "unknown", libm, "numpy simd " + baseline, "dispatch " + dispatch])
print(json.dumps({"numpy": version, "platform": text, "python": platform.python_version()}))
"""
PARTS = ("the operating system", "the architecture", "the C library (libm)", "numpy's build CPU features",
         "numpy's CPU features dispatched on this CPU")
CURE = ("Run it on the machine recorded in the open line, unchanged since the rehearsal (the same C library version, "
        "the same numpy).")
_RUNTIME: dict = {}


def _probe() -> dict:
    """{numpy, platform, python} as an arm's interpreter sees them (PROBE in a child started as command() and
    environment() build it); kept for the process, since nothing of the caller's environment reaches the child."""
    if sys.executable in _RUNTIME:
        return dict(_RUNTIME[sys.executable])
    sites = json.dumps([p for p in site.getsitepackages() if os.path.isdir(p)])
    with tempfile.TemporaryDirectory(prefix="mcs-runtime-") as tmp:
        try:
            run = subprocess.run(command(Path(tmp), "-c", PROBE, sites), env=environment(Path(tmp)), cwd=tmp,
                                 capture_output=True, timeout=600)
            out = json.loads(run.stdout) if run.returncode == 0 else None
        except (OSError, subprocess.SubprocessError, ValueError):
            out = None
    if not isinstance(out, dict) or sorted(out) != sorted(RUNTIME) or not all(isinstance(v, str) for v in out.values()):
        raise Refused("this computer's platform, numpy and Python could not be read in an interpreter started as an "
                      "arm starts (Correction 47)")
    _RUNTIME[sys.executable] = out
    return dict(out)


def machine() -> str:
    """The platform recorded beside numpy and python (Corrections 45 to 47), as an arm's interpreter sees it (PROBE)."""
    return _probe()["platform"]


RUNTIME = ("numpy", "platform", "python")     # where a run ran (Correction 46): python compared by minor version


def unreadable(text) -> list[str]:
    """The PARTS of a platform string that could not be read ("unknown"); all of them for a string not of five parts."""
    parts = text.split(";") if isinstance(text, str) else []
    if len(parts) != len(PARTS):
        return list(PARTS)
    return [name for name, part in zip(PARTS, parts) if part == "unknown" or part.endswith(" unknown")]


def known() -> None:
    """Refused when a part of this computer's platform, or numpy's version, could not be read (Correction 47): two such
    computers could not be told apart. Called at the rehearsal and at seal open, where a refusal spends nothing."""
    here = runtime()
    missing = unreadable(here["platform"]) + (["numpy's version"] if here["numpy"] == "unknown" else [])
    if missing:
        raise Refused(f"{', '.join(missing)} could not be read on this computer, so it could not be told from another: "
                      "a rehearsal and a look run only on a computer whose platform can be read (Correction 47)")


def runtime() -> dict:
    """Where an arm runs here: what a rehearsal's output records and a look must match (Correction 46)."""
    return {"numpy": _probe()["numpy"], "platform": machine(), "python": python()}


def runtime_differs(recorded) -> list[str]:
    """The names of RUNTIME on which this computer differs from `recorded` (Python by its minor version); every name
    when `recorded` does not hold them as strings. An "unknown" part, here or recorded, never equals anything."""
    if not isinstance(recorded, Mapping) or not all(isinstance(recorded.get(k), str) for k in RUNTIME):
        return list(RUNTIME)
    here = runtime()

    def differs(k):
        if k == "python":
            return minor(recorded[k]) != minor(here[k])
        if k == "platform":
            return recorded[k] != here[k] or bool(unreadable(recorded[k]) or unreadable(here[k]))
        return recorded[k] != here[k] or "unknown" in (recorded[k], here[k])
    return [k for k in RUNTIME if differs(k)]


def isolation_expected(version: str | None = None) -> dict:
    """The `isolation` an arm started as command() starts reports (REPORT), at this Python minor version."""
    return {"isolated": 1, "dont_write_bytecode": 1, "no_site": 1, "environment": list(ENVIRONMENT),
            "pycache_prefix": True, "python": minor(version)}


def environment(fresh: Path) -> dict:
    """The child's whole environment: FIXED, with HOME and TMPDIR a fresh empty directory."""
    return {**FIXED, "HOME": str(fresh), "TMPDIR": str(fresh)}


def command(fresh: Path, *args: str) -> list[str]:
    """How a child is started (the derivation's, and every arm's): this interpreter in isolated mode, its bytecode
    cache in a fresh directory."""
    return [sys.executable, *FLAGS, "-X", f"pycache_prefix={Path(fresh) / 'pycache'}", *args]


def _regular(repo: Path, commit: str, rel: str) -> bytes:
    """The blob of a regular file at the freeze; Refused for a symlink, a submodule or an absent path."""
    out = seal._git(repo, "--literal-pathspecs", "ls-tree", "-z", commit, "--", rel)
    entries = [e for e in seal.names(out.stdout, f"git ls-tree at {commit[:12]}") if e.partition("\t")[2] == rel] \
        if out.returncode == 0 else []
    if not entries or entries[0].split(" ")[0] not in REGULAR_MODES:
        raise Refused(f"{rel} is not a regular file in the freeze {commit[:12]}: a pinned product file is one "
                      "(Correction 45)")
    data = seal._frozen(repo, commit, rel)
    if data is None:
        raise Refused(f"{rel} could not be read at {commit[:12]}")
    return data


def hashed(repo, commit: str, rels) -> dict:
    """{path: SHA-256 of its blob at the freeze}, sorted, each a regular file under PACKAGE outside EXCLUDED."""
    out = {}
    for rel in sorted(set(rels)):
        if not rel.startswith(PACKAGE) or rel.startswith(EXCLUDED) or not rel.endswith(".py") or \
                ".." in rel.split("/"):
            raise Refused(f"{rel} is not a product module (a .py file under {PACKAGE} outside {EXCLUDED})")
        out[rel] = hashlib.sha256(_regular(Path(repo), commit, rel)).hexdigest()
    return out


def loaded(repo, commit: str) -> dict:
    """Part (a) at the freeze `commit`: {path: SHA-256} of every `neuroscifi` module loaded by importing ENTRY in an
    isolated child on the freeze's tree (module docstring). A commit names its tree, so the result is kept for the
    process."""
    key = (commit, sys.executable)
    if key in _CACHE:
        return dict(_CACHE[key])
    repo = Path(repo).resolve()
    archive = seal._git(repo, "archive", "--format=tar", commit, "--", "src")
    if archive.returncode != 0:
        raise Refused(f"git could not read the freeze's src/ at {commit[:12]}")
    with tempfile.TemporaryDirectory(prefix="mcs-pinned-") as tmp:
        tree, fresh = Path(tmp) / "tree", Path(tmp) / "fresh"
        tree.mkdir()
        fresh.mkdir()
        try:
            with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
                tar.extractall(tree, filter="data")
        except (tarfile.TarError, OSError) as exc:
            raise Refused(f"the freeze's src/ could not be laid out to import from ({exc})") from None
        src = tree / "src"
        args = json.dumps({"src": str(src), "site": [p for p in site.getsitepackages() if os.path.isdir(p)]})
        try:
            run = subprocess.run(command(fresh, "-c", CHILD % REPORT, args), env=environment(fresh), cwd=fresh,
                                 capture_output=True, timeout=600)
        except (OSError, subprocess.SubprocessError) as exc:
            raise Refused(f"the isolated interpreter could not be run ({exc})") from None
        if run.returncode != 0:
            raise Refused(f"importing {ENTRY} at the freeze {commit[:12]} failed in an isolated interpreter: "
                          f"{run.stderr.decode(errors='replace')[-300:]}")
        report = json.loads(run.stdout)
        if report["isolation"] != isolation_expected():
            raise Refused(f"the derivation's interpreter was not isolated as required: {report['isolation']}")
        if report["shadow"]:
            raise Refused(f"the freeze's tree shadows a module of another package ({report['shadow'][0][0]} from "
                          f"{report['shadow'][0][1]}): refused (Correction 45)")
        root = os.path.realpath(src) + os.sep
        rels = []
        for name, file in report["modules"]:
            if not isinstance(file, str) or not file.endswith(".py"):
                raise Refused(f"{name} was loaded with no .py file ({file!r}): a namespace package or a sourceless "
                              "module is refused (Correction 45)")
            if not os.path.realpath(file).startswith(root) or not os.path.abspath(file).startswith(
                    os.path.abspath(src) + os.sep):
                raise Refused(f"{name} was loaded from {file}, outside the freeze's tree: refused (Correction 45)")
            rels.append("src/" + Path(os.path.abspath(file)).relative_to(os.path.abspath(src)).as_posix())
    files = hashed(repo, commit, rels)
    _CACHE[key] = files
    return dict(files)


def reported(repo, commit: str, runs: Mapping, source: Path) -> dict:
    """Part (b): {path: SHA-256 at the freeze} of every module under PACKAGE outside EXCLUDED that the M1 arm reported
    importing (each run's `imports`, paths absolute under `source`, the checkout the arms ran from), over every
    instance. Empty when no M1 arm ran (none exists before the harness is built)."""
    rels = set()
    for result in (runs or {}).values():
        for path in ((result or {}).get("imports") or {}) if isinstance(result, Mapping) else ():
            p = Path(str(path)).resolve()
            if p.is_relative_to(Path(source) / "src"):
                rel = p.relative_to(source).as_posix()
                if rel.startswith(PACKAGE) and not rel.startswith(EXCLUDED):
                    rels.add(rel)
    return hashed(repo, commit, rels)


def record(loaded_files: Mapping, reported_files: Mapping) -> dict:
    """What the rehearsal's output records (Correction 45): the two parts, by path, and the union with hashes."""
    return {"loaded": sorted(loaded_files), "m1": sorted(reported_files),
            "sha256": dict(sorted({**loaded_files, **reported_files}.items()))}


def pinned_files(result_line: Mapping) -> dict:
    """For promotion (lifecycle.promote, another lane's): the pinned product files and their SHA-256 of a look's
    result line (`pins.product_sha256`), so that the installed files can be compared with them; Refused for a result
    line that does not carry them in this form."""
    files = ((result_line or {}).get("pins") or {}).get("product_sha256") if isinstance(result_line, Mapping) else None
    if not isinstance(files, Mapping) or not files or not all(
            isinstance(k, str) and k.startswith(PACKAGE) and not k.startswith(EXCLUDED) and isinstance(v, str)
            and seal._HEX64.fullmatch(v) for k, v in files.items()):
        raise Refused("the result line does not pin the product files as {path: SHA-256} (Correction 45)")
    return dict(sorted(files.items()))


__all__ = ["ENTRY", "ENVIRONMENT", "FIXED", "FLAGS", "command", "environment", "hashed", "isolation_expected",
           "loaded", "machine", "minor", "pinned_files", "python", "record", "reported", "RUNTIME", "runtime",
           "runtime_differs", "CURE", "PARTS", "known", "unreadable"]
