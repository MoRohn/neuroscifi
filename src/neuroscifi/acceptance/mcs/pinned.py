"""The pinned product files (PREREGISTRATION 11, Correction 45 part B; ARCHITECTURE 12.4 item 5 and 16.2; EVALUATION_PLAN
10 step 9 and 11). Measurement only.

The list is derived, never written by hand. It is the union of
  (a) every `neuroscifi` module in `sys.modules` after `import neuroscifi.mcs.session` (ENTRY: the one pass of the
      product path, session.once, which reaches the lifecycle, the limits and the sentinel; the critic's ruling of
      pass 10, Correction 48; before it, `neuroscifi.mcs.plasticity`) in a fresh interpreter at the freeze
      (`loaded`), and
  (b) every module under src/neuroscifi/ outside acceptance/ that the M1 arm reported importing at the rehearsal at the
      freeze (Correction 40's report; `reported`),
each as a path relative to the repository root in posix form, sorted, with the SHA-256 of its blob at the freeze, so
that two machines derive byte-identical lists. Part (a) must hold REQUIRED (the mechanism and the registry), or the
derivation is refused (pass 10b): an ENTRY whose imports became lazy would otherwise pin less, silently.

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
import copy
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
ENTRY = "neuroscifi.mcs.session"           # PREREGISTRATION, Correction 45 part (a): the module imported
PACKAGE = "src/neuroscifi/"                   # what is pinned: modules under it ...
EXCLUDED = "src/neuroscifi/acceptance/"       # ... outside the measurement code (Correction 45 part (b))
FLAGS = ("-I", "-B", "-S")                    # Correction 45: `python -I -B`; -S the stricter reading (module docstring)
FIXED = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "TZ": "UTC"}
ENVIRONMENT = tuple(sorted((*FIXED, "HOME", "TMPDIR")))   # the fixed list: nothing else reaches a child
REGULAR_MODES = ("100644", "100755")
REQUIRED = ("src/neuroscifi/mcs/plasticity.py", "src/neuroscifi/mcs/registry.py")   # always in part (a) (pass 10b)
_CACHE: dict = {}
CHILD = """
import json, os, sys
args = json.loads(sys.argv[1])
sys.path.insert(0, args["src"])
sys.path.extend(args["site"])
import importlib
importlib.import_module(args["entry"])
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
#
# Which numpy is loaded (passes 10b and 10c, the review's M1 and MEDIUM): numpy's own strings (version, build,
# dispatch) are the same for a copy of numpy whose Python was changed, so numpy_identity() also reads where the numpy
# package was loaded from (the real path of its directory) and the SHA-256 of EVERY compiled file (NUMPY_COMPILED:
# *.so, versioned *.so.N, *.pyd, *.dylib) under that directory and under its sibling `numpy.libs` (the bundled
# OpenBLAS and libgfortran of a wheel; outside the numpy directory, so its path does not cover them), keyed by the
# path relative to the directory above, sorted; "unknown" for a file that cannot be read. Everything compiled that
# `import numpy` can load is there, not only the draw's path. It costs about 25 ms here (21 files, 38.5 MB; measured
# 2026-12-01), once per process. The same text is run by the tool (_tool_numpy), by the child started as an arm starts
# (PROBE) and, through REPORT, by every arm's child, so all are read by one rule.
NUMPY_COMPILED = r"\.(so(\.[0-9]+)*|pyd|dylib)$"
NUMPY_READ = f"NUMPY_COMPILED = {NUMPY_COMPILED!r}\n" + r'''
def numpy_identity():
    import hashlib, os, re
    try:
        import numpy
        from numpy._core import _multiarray_umath as umath
        baseline = ",".join(umath.__cpu_baseline__) or "none"
        dispatch = ",".join(f for f in umath.__cpu_dispatch__ if umath.__cpu_features__.get(f)) or "none"
        version = numpy.__version__
        path = os.path.realpath(os.path.dirname(numpy.__file__))
    except Exception:
        baseline = dispatch = version = path = "unknown"
    files = {}
    if path != "unknown":
        top = os.path.dirname(path)
        for root in (path, os.path.join(top, "numpy.libs")):
            for folder, _, names in os.walk(root):
                for name in names:
                    if re.search(NUMPY_COMPILED, name):
                        full = os.path.join(folder, name)
                        rel = os.path.relpath(full, top).replace(os.sep, "/")
                        try:
                            with open(full, "rb") as f:
                                files[rel] = hashlib.sha256(f.read()).hexdigest()
                        except OSError:
                            files[rel] = "unknown"
    return {"version": version, "build": "numpy simd " + baseline, "dispatch": "dispatch " + dispatch, "path": path,
            "sha256": dict(sorted(files.items()))}
'''
# What an isolated child reports about itself (the harness's arms return it as `isolation`): the flags of FLAGS, the
# environment's names, a fresh bytecode cache, the Python minor version, and (pass 10c) its numpy_identity(), read
# by the arm's child when it evaluates this expression (the last act of driver_b's child: it needs nothing but this
# text), so that an arm started after numpy changed on disk reports another numpy than the tool's.
REPORT = ("{'isolated': sys.flags.isolated, 'dont_write_bytecode': sys.flags.dont_write_bytecode, "
          "'no_site': sys.flags.no_site, 'environment': sorted(os.environ), "
          "'pycache_prefix': sys.pycache_prefix is not None, 'python': '%d.%d' % sys.version_info[:2], "
          "'numpy': (lambda g: (exec(" + repr(NUMPY_READ) + ", g), g['numpy_identity']())[1])({})}")
PROBE = NUMPY_READ + r"""
import json, platform, sys
sys.path.extend(json.loads(sys.argv[1]))
if sys.platform == "darwin":
    libm = "libSystem macOS " + (platform.mac_ver()[0] or "unknown")
else:
    lib, version = platform.libc_ver()
    libm = lib + " " + version if lib and version else "unknown"
numpy_ = numpy_identity()
text = ";".join([sys.platform, platform.machine() or "unknown", libm, numpy_["build"], numpy_["dispatch"]])
print(json.dumps({"numpy": numpy_["version"], "platform": text, "python": platform.python_version(),
                  "numpy_files": {"path": numpy_["path"], "sha256": numpy_["sha256"]}}))
"""
_READ: dict = {}
exec(NUMPY_READ, _READ)                          # numpy_identity() in this process: the same text as the child's
PARTS = ("the operating system", "the architecture", "the C library (libm)", "numpy's build CPU features",
         "numpy's CPU features dispatched on this CPU")
CURE = ("Run it on the machine recorded in the open line, unchanged since the rehearsal (the same C library version, "
        "the same numpy).")
_RUNTIME: dict = {}


def _probe() -> dict:
    """{numpy, platform, python, numpy_files} as an arm's interpreter sees them (PROBE in a child started as command()
    and environment() build it; numpy_files: where its numpy was loaded from and the SHA-256 of NUMPY_COMPILED); kept
    for the process, since nothing of the caller's environment reaches the child."""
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
    if not isinstance(out, dict) or sorted(out) != sorted((*RUNTIME, "numpy_files")) or not all(
            isinstance(out[k], str) for k in RUNTIME) or not isinstance(out["numpy_files"], dict):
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
    one_numpy()


def _tool_numpy() -> dict:
    """The numpy of this process, the tool's, which draws the set (numpy_identity, NUMPY_READ): its version, build and
    dispatched CPU features in the form of the platform string's numpy parts, the real path of its package directory,
    and the SHA-256 of every compiled file of NUMPY_COMPILED. Read once, the first time it is asked, and kept for the
    process: what the tool loaded then is what it draws with, so an arm whose numpy changed on disk afterwards reports
    another numpy than this (isolation_expected, pass 10c)."""
    if "identity" not in _TOOL:
        _TOOL["identity"] = _READ["numpy_identity"]()
    return copy.deepcopy(_TOOL["identity"])


_TOOL: dict = {}
# Refused in the tool's own environment (one_numpy): variables that change which numpy, which Python or which compiled
# library the tool's process loads, or how numpy's libraries compute, while the arms (ENVIRONMENT) never see them: the
# dynamic loader's (LD_PRELOAD, LD_LIBRARY_PATH, LD_AUDIT, GLIBC_TUNABLES; on macOS DYLD_*), numpy's, and those of
# the BLAS libraries numpy may use (OpenBLAS, its legacy GOTO_*, MKL, OpenMP, Apple Accelerate's VECLIB_*).
TOOL_VARIABLES = ("PYTHONPATH", "PYTHONHOME", "LD_PRELOAD", "LD_LIBRARY_PATH", "LD_AUDIT", "GLIBC_TUNABLES")
TOOL_PREFIXES = ("NPY_", "OPENBLAS_", "GOTO_", "MKL_", "OMP_", "VECLIB_", "DYLD_")


def one_numpy() -> None:
    """Refused unless the tool's numpy (it draws the set) and the arms' numpy (read as an arm starts, PROBE) are one
    numpy: the same version, build and dispatched CPU features (the critic's ruling of pass 10, Correction 48), loaded
    from the same directory, with the same compiled files (NUMPY_COMPILED, under numpy's directory and numpy.libs;
    passes 10b and 10c). Refused first when the tool's own environment sets a variable that changes which numpy or
    which compiled library loads, or how it computes (TOOL_VARIABLES, TOOL_PREFIXES): the arms start without any.
    Called at the rehearsal, seal open, seal complete and the look, before anything is written or drawn, and by seal
    verify before it draws a set again (final.redraw_problems). Every arm's child reports its own numpy_identity()
    (REPORT), which must equal the tool's (isolation_expected): an arm that loaded another numpy voids the look before
    the valid line, or is the candidate's fault after it.

    What remains trusted: this compares files, paths and strings, not behaviour.
      - Python code run inside the tool's process before the draw (a sitecustomize, a `.pth` file's import line, a
        usercustomize) could replace a function of the numpy it loaded; nothing here sees it.
      - numpy's Python files could be edited in place: the arms then load the same edited files (one numpy, but not
        numpy's); only the compiled files are hashed.
      - The compiled code loaded from outside numpy's directory and numpy.libs is not hashed: the dynamic loader,
        libc, libm, libstdc++, libgcc_s, libz, libpthread, libdl, librt and libutil where they are separate
        libraries, and a system BLAS if numpy were built against one. The platform string names the C library's
        version only, so a library replaced on disk is seen only when that version changes. Of the loader's
        variables, LD_PRELOAD, LD_LIBRARY_PATH, LD_AUDIT and GLIBC_TUNABLES are refused by name and every DYLD_*
        by prefix (TOOL_VARIABLES, TOOL_PREFIXES); other LD_* variables are not refused.
      - The interpreter binary (sys.executable) is not hashed: the tool and every arm run the same one (command()).
      - The tool's identity is read once, when first asked, before the draw; each arm's is read by the arm itself at
        its end, so a numpy changed on disk during a look is found at the next arm, and an arm that ran wholly before
        the change and the draw itself are not re-checked; a change and a change back between two arms is not seen.
    The tool's interpreter and its site-packages are the operator's; they are not checked beyond this."""
    named = sorted(k for k in os.environ if k in TOOL_VARIABLES or k.startswith(TOOL_PREFIXES))
    if named:
        raise Refused(f"{', '.join(named)} {'is' if len(named) == 1 else 'are'} set in this shell: the tool draws the "
                      "set with its own numpy and libraries, which must be the arms', and the arms start with no "
                      f"{', '.join(TOOL_VARIABLES)} or {'*, '.join(TOOL_PREFIXES)}* variable. Run `unset "
                      f"{' '.join(named)}` and run the tool again.")
    tool, here = _tool_numpy(), _probe()
    parts = here["platform"].split(";")
    arms = {"version": here["numpy"], "build": parts[3] if len(parts) == 5 else "unknown",
            "dispatch": parts[4] if len(parts) == 5 else "unknown", **here["numpy_files"]}
    theirs = arms.get("sha256") or {}
    differ = [n for n in sorted(set(tool["sha256"]) | set(theirs))
              if tool["sha256"].get(n) != theirs.get(n) or tool["sha256"].get(n) == "unknown"]
    if tool != arms or differ or not tool["sha256"] or "unknown" in (tool["path"], tool["version"]):
        raise Refused(f"the tool's numpy ({tool['version']}; {tool['build']}; {tool['dispatch']}; loaded from "
                      f"{tool['path']}) is not the arms' numpy ({arms['version']}; {arms['build']}; "
                      f"{arms['dispatch']}; loaded from {arms.get('path')})"
                      + (f", their compiled files differ or cannot be read ({', '.join(differ[:3])}"
                         + (f" and {len(differ) - 3} more" if len(differ) > 3 else "") + ")" if differ else "")
                      + ("" if tool["sha256"] else ", no compiled file of the tool's numpy was found")
                      + ": the set is drawn with the tool's and the arms run with theirs, so they must be one numpy. "
                      "Run the tool with the interpreter the arms use.")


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
    """The `isolation` an arm started as command() starts reports (REPORT), at this Python minor version, with the
    tool's own numpy (_tool_numpy, pass 10c): a report without it, or with another numpy, is not this."""
    return {"isolated": 1, "dont_write_bytecode": 1, "no_site": 1, "environment": list(ENVIRONMENT),
            "pycache_prefix": True, "python": minor(version), "numpy": _tool_numpy()}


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
    process. Refused when the freeze has no module for ENTRY, and when the list does not hold REQUIRED (an ENTRY
    whose imports became lazy would otherwise give a shorter list, silently)."""
    key = (commit, sys.executable, ENTRY)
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
        entry = "src/" + ENTRY.replace(".", "/")
        if not (tree / f"{entry}.py").is_file() and not (tree / entry / "__init__.py").is_file():
            raise Refused(f"the freeze {commit[:12]} has no {entry}.py, the module part (a) is derived from "
                          "(Correction 45, pass 10): commit it, then rehearse")
        args = json.dumps({"src": str(src), "site": [p for p in site.getsitepackages() if os.path.isdir(p)],
                           "entry": ENTRY})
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
    missing = [rel for rel in REQUIRED if rel not in files]
    if missing:
        raise Refused(f"importing {ENTRY} at the freeze {commit[:12]} did not load {' or '.join(missing)}: part (a) "
                      "must hold the mechanism and the registry, so the session must import them when it is "
                      "imported, not later inside a function (Correction 45, pass 10b)")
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
           "runtime_differs", "CURE", "PARTS", "known", "one_numpy", "unreadable", "NUMPY_COMPILED", "REQUIRED",
           "TOOL_PREFIXES", "TOOL_VARIABLES"]
