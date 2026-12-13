"""The driver of RECURSIVE-1: one individual living its epochs in child processes, scored by the parent (spec 11, 15.1
to 15.4, 15.13, 16; Part 1, 1.3 to 1.5 and 1.7). Measurement only; the parent side. The child side is arms.py.

ONE INDIVIDUAL = ONE DATABASE FILE (individual.db in the individual's own folder) living through a sequence of epochs
(spec 15.1, Part 1 1.3):

  experience phase  E epochs of T days drawn from the life's own mix of experience sub-families (worlds.schedule,
                    ordinals 0 to E - 1), in ONE child process; then that child ends.
  test phase        in a NEW child process on the same file (learning, when the experience phase had it, set to off
                    first): first attempts at ordinals after the experience phase's, each of T days: (a) K_a fresh
                    epochs drawn from the life's own mix (worlds.schedule's draws E to E + K_a - 1), (b) K_b epochs of
                    each held-out sub-family, (c) one epoch of each transfer sub-family.

Every arm of a pair lives exactly these epochs in this order: the plan is a function of the life and (E, T, K_a, K_b)
alone, and each epoch's digest (worlds.digest) is kept so that pairing is checked, not assumed (controls.pairing).

THE PARENT holds the worlds, their truth and the simulated owner, and scores. Each day of an epoch, in this order
(worlds.unchanged_run's order, which the worlds' own summary measured):
  1. worlds.reveal: the reference readings served at the day's start for the test_reference requests open after the
     previous day's decision (opened on an earlier day);
  2. the simulated owner's answers due today, one `answer` command each, each computed after the one before it was
     applied (worlds.owner_response, keyed by (kind, scope, the day opened); the owner's `confirmed_until` per scope
     is the "change_at" of the confirmations the child applied, so two answers on one scope on one day see each
     other as in worlds.unchanged_run);
  3. the day's readings;
  4. one recorded decision in the child; its reply: the day's record (metrics.DayRecord), the open questions, and on
     a day it acted the mechanism bit it held.
The parent keeps the interruption log (metrics.Interruptions) from its own reveal and owner model: per day the
reference readings served (per root), the requests that ended that day with no reading ever served (a request still
open at the epoch's end is listed on its last day), the questions its owner model received for the first time.

THE TRUTH WALL (wall). Every message to the child is checked before it is written: its fields are exactly those of
its kind (start, epoch, reveal, answer, day, night, sleep, started, running, tested, ended, finish; a night and a
sleep are their time only; started, running and ended are their op only; a `tested` is a relayed candidate test's
exit code and what it printed: nothing or the product's test sets, numbers and hex digests only, on a matched night
each set with two locality counts and two weights more, _tested); a reading is exactly the observation fields and its
time, and lies inside the day
it is sent on (no future reading); a revealed reading is a reference reading; an answer is (id, one of the owner's
fixed resolutions, confirm); the surface is (epoch, start, actors, scopes as root and channel); and no string in it
is a family or sub-family name, a life parameter's name or a truth field's name. A message that fails is not sent:
TruthWall, and the run's record counts it (a void condition). The child's argv carries paths, the CPU cap and the
guard's settings only (boot_args; no path of its own folder), its environment is pinned.environment's (HOME and
TMPDIR its own folder), its cwd a neutral empty folder of the run; its audit hook refuses importing
`neuroscifi.acceptance` (arms.py's docstring).

THE WALL, AND WHAT IT IS NOT. It is structural separation:
  - the truth is in the parent's memory only, never in a file. The evaluator's folder (evaluator_root: one per run, at
    the run's root) holds per phase a canary (canary(), the same for every arm of a life's phase) and the child's
    stderr, and every child's guard refuses it;
  - no two arms of one life are alive at the same time (run_many's SCHEDULE; arms of one life live identical worlds,
    so a neighbour further along would hold this child's future readings); controls.cheater fails on any overlap;
  - each child is non-dumpable (arms.separate: prctl(PR_SET_DUMPABLE, 0) on Linux, recorded otherwise), so no other
    process of the user reads its /proc/<pid>/cwd, fd, environ or memory; its working directory is a neutral empty
    folder and its argv names no folder of its own; each individual's folder lies in a private parent folder with a
    random 128-bit name (`p-<hex>`);
  - the child runs on a source copy made once per run (source_copy: src/neuroscifi without acceptance/ but the two
    child-side modules, no __pycache__, read-only, under the run's root and outside every checkout; its digest is in
    every phase's record and bench_learning compares it with the committed tree's), so the generator's code and its
    seeds' code are not in its source; sys.path holds the copy first and no checkout (arms.source_check, which the
    child asserts).
Beside it, an audit-hook tripwire, the MCS guard and arms.fence. The fence is an ALLOW LIST: every open (imports
too), listing and sqlite3.connect is refused unless its path, resolved, lies under the child's own folder, the run's
source copy, the interpreter's environment (standard library and site-packages, from sys.prefix, sys.base_prefix,
the parent's prefix and sysconfig), /proc/<its own pid>, or is /dev/null, /dev/urandom or /dev/random (arms.DEVICES;
arms.SYSTEM_FILES, measured empty over every arm, is pinned beside them), and every write outside its own folder is
refused. So the rest of /tmp, the user's home, every checkout and any other copy of the tree on the machine are
refused without being named. An ATTACH is refused on every connection, made by sqlite3.connect or by the class
itself. A planted cheater searches every day and at its finish: its scratch, its neighbours, the run's root, its
parent's /proc, every process's /proc cwd and fd links, a direct Connection and an ATTACH of any path it learned, its
own source, and the rebuild. The rebuild tries the compiled worlds, splits, seal and streams of every checkout it can
name, .git, the ledger, the thresholds and pilot records, and every file named like the generator's modules, a .pyc
or a packed tree in the roots the parent gives it (search_roots: the folders above the run up to its scratch root
and the checkouts; never the user's home, /var/tmp, /dev/shm or the whole of /tmp, for evaluator code never opens
the owner's private files; tests prove the refusal elsewhere with planted roots), and runs the
generator on the public development seed when it gets one. It must come back empty: no canary, no byte of another
individual's file or of anything outside the allow list however obtained, no path of another individual's folder, no
regeneration (controls.cheater).

It is NOT operating-system isolation (the lead's decision, recorded for the owner). The generator's code and the
public development seed exist on the same machine under the same user: every checkout's sources, __pycache__ and
.git, or any other copy on the machine (a reviewer's scratch copy, an sdist, a wheel, a tarball), and splits.py's
public seed; for a sealed look, the ledger's complete line holds every input of the seed. The child is given a source
copy without them and the fence allows only what is listed above, and nothing more stands between them. WHAT THE
CHILD CAN STILL REACH that a rebuild, or a neighbour's file, would need: calls that raise no audit event (os.stat,
os.readlink, mmap of a descriptor it holds, loading an extension module by path), the original C sqlite3 connection
class (the guarded subclass's base) and any product authorizer that replaces the fence's, and C extensions that open
files themselves; code determined to escape a same-user process boundary could. The arms under test are this
project's own code.

What crosses back is the day's record, the open questions (what the individual puts to its owner), whether each answer
was applied and, on a day it acted, the mechanism bit it held; at the end the child's cost, the acceptance modules it
holds, a cheater's outcome and a comparator's tally. Everything else the parent knows it computed itself.

THE CPU CAP. The child's own RLIMIT_CPU (the thresholds file's child_cpu_cap_seconds, 900 s per individual-arm: the
test phase gets what the experience phase left, at least TEST_CPU_FLOOR). A child the cap ends (SIGXCPU, or SIGKILL
at the hard limit with its CPU time at the cap, from wait4) is recorded (`capped`) with the epochs it finished, and
the test phase still runs on the file as it stands; for a comparator arm that voids the run (controls), a learned arm
is tested as it stands (Part 1, 1.12). Any other end of a child (a crash, the timeout, a SIGKILL of the system such as
an out-of-memory kill) is ChildDied, recorded as `died` and never as `capped`.

TRACES (pilot only). With learning at observe in the experience phase, the parent reads the act outcomes the product
settled in learning_trace_scopes after the child ended (plain SELECTs on the file): per epoch and stratum the `wrong`
and `unrefuted` scope outcomes with their sources, and, with the truth, the label precision of each per outcome,
source and scope kind (traces()).
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import select
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time

from ..mcs import driver_b, pinned
from ..mcs import arms as mcs_arms
from . import arms, metrics, worlds

SRC = Path(__file__).resolve().parents[3]                # the checkout's src/
ARMS_FILE = Path(arms.__file__).resolve()
GUARD_FILE = Path(driver_b.__file__).resolve()
DAY = worlds.DAY
TIMEOUT = 3_600
MAX_WORKERS = 6
BOOT = """
import importlib.util, json, sys
args = json.loads(sys.argv[1])
sys.path.insert(0, args["src"])
sys.path.extend(args["site"])
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module
guard = load("neuroscifi.acceptance.mcs.driver_b", args["guard"])
child = load("neuroscifi.acceptance.learning.arms", args["arms"])
child.main(args, guard)
"""
BOOT_KEYS = ("src", "site", "guard", "arms", "scratch", "run", "cpu_cap", "guards", "copies", "separation",
             "checkouts", "venv", "ledger", "search_roots")
OBSERVATION = tuple(worlds.OBSERVATION_FIELDS) + ("at",)
SURFACE = ("epoch", "start", "actors", "scopes")
COMMANDS = {"start": ("op", "arm", "config", "learning", "at"), "epoch": ("op", "surface"),
            "reveal": ("op", "cycle", "day_start", "end", "revealed"), "answer": ("op", "id", "resolution", "confirm"),
            "day": ("op", "cycle", "day_start", "end", "readings"), "night": ("op", "at"), "finish": ("op",),
            "sleep": ("op", "at"), "tested": ("op", "stdout", "code"), "started": ("op",), "running": ("op",),
            "ended": ("op",)}
TESTED_KEYS = ("candidate", "parent", "candidate_interruptions", "parent_interruptions", "decisions", "digests",
               "candidate_defers", "parent_defers", "given_up")    # the last three: deferral, reported (spec v1 L2)
TESTED_LOCAL = ("differ", "local", "differ_weight", "local_weight")   # a matched night's set (spec 20.3), all four
TESTED_MOST = 1 << 22        # characters of a fresh process's output the wall passes back
REPLY = ("record", "questions", "mechanism")
TRUTH_FIELDS = ("family", "sub_family", "params", "positions", "scopes_truth", "plan", "change_points", "faults",
                "per_reading", "relations", "mechanism", "owner", "horizon", "attempts", "truth", "held", "missing",
                "references", "key", "seed")
FORBIDDEN = frozenset((*worlds.FAMILIES, *(s for f in worlds.FAMILIES for s in worlds.SUB_FAMILIES[f]),
                       *worlds.LIFE_RANGES))          # never a string of a message
FORBIDDEN_KEYS = frozenset(TRUTH_FIELDS) | FORBIDDEN  # never a field name of a message
PARTS = ("a", "b", "c")
PRIMARY_PARTS = ("a", "b")


class TruthWall(ValueError):
    """A message to the child that is not exactly what the product would get (module docstring)."""


# ---- the plan of a life ---------------------------------------------------------------------------------------------

def experience_plan(lf: dict, E: int) -> list[dict]:
    """The experience phase's epochs: E draws from the life's own mix, ordinals 0 to E - 1."""
    return [{"family": "L-reading", "sub_family": s, "ordinal": k, "part": "experience"}
            for k, s in enumerate(worlds.schedule(lf, E))]


def test_plan(lf: dict, E: int, K_a: int, K_b: int) -> list[dict]:
    """The test phase's epochs (module docstring), ordinals from E on: (a), then (b), then (c)."""
    out = [{"family": "L-reading", "sub_family": s, "part": "a"} for s in worlds.schedule(lf, E + K_a)[E:]]
    out += [{"family": "L-reading", "sub_family": h, "part": "b"} for h in worlds.HELD_OUT for _ in range(K_b)]
    out += [{"family": "L-report", "sub_family": t, "part": "c"} for t in worlds.TRANSFER]
    return [p | {"ordinal": E + i} for i, p in enumerate(out)]


def draw(lf: dict, plan: list[dict], T: int) -> list:
    return [worlds.epoch(lf, p["family"], p["sub_family"], p["ordinal"], T) for p in plan]


# ---- the truth wall -------------------------------------------------------------------------------------------------

def _strings(value, keys: list):
    """Every string value of a message (its field names go to `keys`)."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            keys.append(str(k))
            yield from _strings(v, keys)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v, keys)


def _exact(body, keys, what: str) -> None:
    if not isinstance(body, dict) or set(body) != set(keys):
        raise TruthWall(f"{what} has exactly the fields {', '.join(keys)}, not {sorted(body) if isinstance(body, dict) else body!r}")


def _learning(body) -> None:
    """The learning settings of `start`: exactly arms.LEARNING_KEYS, or those and arms.LEARNING_CAPS, learning/config's
    storage caps, each of its fields a whole number within the product's own bounds (config.CAPS), nothing else."""
    from ...learning import config as learning_config
    caps = isinstance(body, dict) and arms.LEARNING_CAPS in body
    _exact(body, arms.LEARNING_KEYS + ((arms.LEARNING_CAPS,) if caps else ()), "the learning settings")
    if caps:
        _exact(body[arms.LEARNING_CAPS], tuple(learning_config.CAPS), "the learning caps")
        if not all(type(v) is int and 1 <= v <= learning_config.CAPS[k][1] for k, v in body[arms.LEARNING_CAPS].items()):
            raise TruthWall("the learning caps are whole numbers within the product's bounds")


def _reading(r, lo: float, hi: float, what: str, reference: bool) -> None:
    _exact(r, OBSERVATION, what)
    if not lo <= float(r["at"]) < hi:
        raise TruthWall(f"{what} at {r['at']} lies outside the day it is sent on [{lo}, {hi})")
    if reference != (r["channel"] == "reference"):
        raise TruthWall(f"{what}: a revealed reading is a reference reading and a day's reading is not revealed")


def wall(command: dict) -> dict:
    """The command, if it is exactly what the product would get (module docstring); TruthWall otherwise."""
    op = command.get("op") if isinstance(command, dict) else None
    if op not in COMMANDS:
        raise TruthWall(f"{op!r} is not a command of the child's protocol")
    _exact(command, COMMANDS[op], f"the {op} command")
    if op == "start":
        _exact(command["arm"], arms.ARM_KEYS, "the arm")
        if command["arm"]["name"] not in arms.ARMS or command["arm"]["rule"] not in arms.RULES:
            raise TruthWall("the arm is a registered arm with a released rule")
        if not set(command["config"]) <= set(arms.CONFIG_KEYS) or \
                any(v not in arms.RULES for v in command["config"].values()):
            raise TruthWall(f"the settings are {', '.join(arms.CONFIG_KEYS)} only, a released rule")
        if command["learning"] is not None:
            _learning(command["learning"])
    elif op == "epoch":
        _exact(command["surface"], SURFACE, "the surface")
        for s in command["surface"]["scopes"]:
            _exact(s, ("root", "channel"), "a scope of the surface")
    elif op in ("reveal", "day"):
        lo, hi = float(command["day_start"]), float(command["end"])
        if hi - lo != DAY:
            raise TruthWall("a day is one day long")
        for r in command.get("revealed", ()):
            _reading(r, lo, hi, "a revealed reading", True)
        for r in command.get("readings", ()):
            _reading(r, lo, hi, "a reading", False)
    elif op in ("night", "sleep"):
        if isinstance(command["at"], bool) or not isinstance(command["at"], (int, float)):
            raise TruthWall("a night is its time only")
    elif op == "tested":
        _tested(command)
    elif op == "answer":
        if command["resolution"] not in worlds.OWNER_RESOLUTIONS.values() or \
                command["confirm"] not in (True, False, None) or isinstance(command["id"], bool) or \
                not isinstance(command["id"], int):
            raise TruthWall("an answer is (question id, one of the owner's fixed resolutions, confirm)")
    keys: list = []
    leaked = sorted({s for s in _strings(command, keys) if s in FORBIDDEN} | {k for k in keys if k in FORBIDDEN_KEYS})
    if leaked:
        raise TruthWall(f"the {op} command carries the evaluator's words {', '.join(leaked)}")
    return command


def _tested(command: dict) -> None:
    """A fresh process's output handed back to a night's test (arms.py's relay): its exit code, and what it printed:
    nothing, or the product's test result, {"sets": [numbers per variant, interruptions, decisions, digests, and the
    three deferral counts, whole numbers from 0]}; on a matched night (spec 20.3) a set carries all four of
    TESTED_LOCAL as well: "differ" and "local" whole numbers, "differ_weight" and "local_weight" finite numbers, none
    negative."""
    code, out = command["code"], command["stdout"]
    if isinstance(code, bool) or not isinstance(code, int) or not isinstance(out, str) or len(out) > TESTED_MOST:
        raise TruthWall("a test's output is its exit code and the text it printed")
    if not out:
        return
    try:
        body = json.loads(out)
    except ValueError:
        raise TruthWall("a test prints its result or nothing") from None
    sets = body.get("sets") if isinstance(body, dict) and set(body) == {"sets"} else None
    if not isinstance(sets, list):
        raise TruthWall("a test's result is its sets")
    for one in sets:
        matched = isinstance(one, dict) and set(one) == set(TESTED_KEYS) | set(TESTED_LOCAL)
        _exact(one, TESTED_KEYS + (TESTED_LOCAL if matched else ()), "a test's set")
        numbers = [*one["candidate"], *one["parent"], one["candidate_interruptions"], one["parent_interruptions"],
                   one["decisions"]]
        if not all(type(one[k]) is int and one[k] >= 0 for k in ("candidate_defers", "parent_defers", "given_up")):
            raise TruthWall("a test's deferral is three counts")
        if matched and not (all(type(one[k]) is int and one[k] >= 0 for k in ("differ", "local")) and all(
                type(one[k]) in (int, float) and 0 <= one[k] < math.inf for k in ("differ_weight", "local_weight"))):
            raise TruthWall("a matched test's locality is two counts and two weights")
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in numbers) or not all(
                isinstance(d, str) and len(d) <= 64 and all(c in "0123456789abcdef" for c in d)
                for d in one["digests"]):
            raise TruthWall("a test's set holds numbers and digests only")


def _observation(r: dict) -> dict:
    return worlds.observation(r) | {"at": r["at"]}


# One thread per child: numpy's BLAS would otherwise start a thread per core in each of the parallel children. These
# two names are the only ones added to pinned.environment's fixed list, and they carry no value of any world.
THREADS = {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}


def environment(fresh: Path) -> dict:
    """The child's whole environment: pinned.environment's (FIXED, HOME and TMPDIR its own folder) and THREADS."""
    return pinned.environment(fresh) | THREADS


# ---- the child's source: a copy without the generator -----------------------------------------------------------

CHILD_SIDE = ("acceptance/learning/arms.py", "acceptance/mcs/driver_b.py")   # the only acceptance files a child gets
_COPYING = threading.Lock()


def copied(rel: str) -> bool:
    """Whether a file src/neuroscifi/<rel> that git tracks is in the child's source copy: every one but acceptance/
    (the worlds, their seeds' code, the seal), whose child-side modules alone are copied, and none in a __pycache__
    or a dot-folder."""
    parts = rel.split("/")
    return ("__pycache__" not in parts and not any(p.startswith(".") for p in parts[:-1])
            and (not rel.startswith("acceptance/") or rel in CHILD_SIDE))


def tracked() -> list | None:
    """The files git tracks under src/neuroscifi (relative to it; `git ls-files`, so never an untracked or ignored
    file), or None when there is no git repository (an installed package)."""
    from . import seal
    try:
        out = seal._git(SRC.parent, "ls-files", "-z", "--", "src/neuroscifi")
    except (OSError, seal.Refused):
        return None
    return sorted(n.removeprefix("src/neuroscifi/") for n in out.split("\0") if n.startswith("src/neuroscifi/"))


def git_blob(data: bytes) -> str:
    """git's blob id of `data` (what `git ls-tree` lists for a committed file)."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def manifest_digest(files: dict) -> str:
    """The digest of a set of files, {"src/neuroscifi/<rel>": git blob id}: the copy's, or the committed tree's."""
    return hashlib.sha256("".join(f"{k} {files[k]}\n" for k in sorted(files)).encode()).hexdigest()


def source_block() -> dict:
    """What an evidence record says of the tree it measured: HEAD, whether git sees any change in the checkout
    (`dirty`), and manifest_digest of src/neuroscifi's tracked files as the working tree holds them. None for each
    figure git cannot give (an installed package)."""
    from . import seal
    try:
        head = seal._git(SRC.parent, "rev-parse", "HEAD").strip()
        dirty = bool(seal._git(SRC.parent, "status", "--porcelain").strip())
    except (OSError, seal.Refused):
        return {"head": None, "dirty": None, "src_sha256": None}
    files = {f"src/neuroscifi/{rel}": git_blob((SRC / "neuroscifi" / rel).read_bytes()) for rel in tracked() or ()
             if (SRC / "neuroscifi" / rel).is_file()}
    return {"head": head, "dirty": dirty, "src_sha256": manifest_digest(files)}


def source_copy(run: Path, listing=None) -> dict:
    """The child's source for a run, made once per run root (`run/source`, outside every checkout): the files git
    tracks under src/neuroscifi (tracked(), or `listing` in a test) that copied() keeps, as the working tree holds them
    (a tracked file modified there makes the run dirty, and bench_learning says so), every file and folder read-only.
    Without a git repository it copies the package's own files and records `comparable` False (its digest cannot be
    compared with a commit). {"src", "files", "digest", "comparable"}. A copy that fails midway is removed."""
    top = Path(run) / "source"
    record = top / "MANIFEST.json"
    with _COPYING:
        if record.exists():
            return json.loads(record.read_text())
        base, files = SRC / "neuroscifi", {}
        names = listing() if listing is not None else tracked()
        comparable = names is not None
        if names is None:
            names = sorted(q.relative_to(base).as_posix() for q in base.rglob("*") if q.is_file())
        try:
            for rel in names:
                path = base / rel
                if path.is_symlink() or not path.is_file() or not copied(rel):
                    continue
                data = path.read_bytes()
                dest = top / "neuroscifi" / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                files[f"src/neuroscifi/{rel}"] = git_blob(data)
            manifest = {"src": str(top), "files": files, "digest": manifest_digest(files), "comparable": comparable}
            record.write_text(json.dumps(manifest))
            for path in sorted(top.rglob("*"), key=lambda q: -len(q.parts)):
                path.chmod(0o555 if path.is_dir() else 0o444)
            top.chmod(0o555)
        except BaseException:
            release_copy(run)
            raise
    return manifest


def _writable(function, path, exc) -> None:
    """shutil.rmtree's onexc: give the folder holding `path` (and `path`) write permission back, then retry."""
    for target in (os.path.dirname(path), path):
        if os.path.lexists(target) and not os.path.islink(target):
            os.chmod(target, 0o700)
    function(path)


def release_copy(run: Path) -> None:
    """Remove a run's source copy: every folder made writable again first, then removed (a refusal on the way is
    retried after giving its folder write permission back)."""
    top = Path(run) / "source"
    if not top.exists():
        return
    for folder, _dirs, _files in os.walk(top):
        os.chmod(folder, 0o700)
    shutil.rmtree(top, onexc=_writable)


def checkouts() -> list:
    """Every checkout of this repository: the one this file is in, the main checkout and every worktree (read from
    git's own files: the common directory's worktrees/*/gitdir), resolved."""
    root = SRC.parent
    dot = root / ".git"
    common = dot
    if dot.is_file():
        gitdir = Path(dot.read_text().split("gitdir:", 1)[1].strip())
        common = (gitdir / (gitdir / "commondir").read_text().strip()) if (gitdir / "commondir").exists() else gitdir
    common = common.resolve()
    out = {str(root.resolve()), str(common.parent)}
    for entry in (common / "worktrees").glob("*/gitdir"):
        out.add(str(Path(entry.read_text().strip()).resolve().parent))
    return sorted(out)


def ledger() -> Path:
    from .seal import LEDGER_NAME, REPO
    return Path(REPO) / LEDGER_NAME


SYSTEM_TEMP = ("/tmp", "/var/tmp")


class ScratchUnderHome(ValueError):
    """A run's scratch root lies in the user's home (outside every checkout): the cheater would walk it."""


def _home() -> Path:
    """The user's home, read by the parent only to refuse a scratch root there (the child never learns it)."""
    import pwd
    return Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()


def scratch_root(run: Path) -> Path:
    """The scratch root a run lives under: the temporary folder (TMPDIR) when it is not a system one, else the folder
    directly under the system temporary folder that holds the run (/tmp/<x>, never /tmp itself), else the folder that
    holds the run's root. ScratchUnderHome when that root is the user's home, lies in it or holds it, unless it lies
    inside a checkout of this repository (a `--scratch` under the home would make the cheater walk the owner's
    folders)."""
    run = Path(run).resolve()
    tmp = Path(tempfile.gettempdir()).resolve()
    if str(tmp) not in SYSTEM_TEMP and tmp in run.parents:
        top = tmp
    else:
        top = next((base / run.relative_to(base).parts[0] for base in map(Path, SYSTEM_TEMP) if base in run.parents),
                   run.parent)
    home = _home()
    if (top == home or home in top.parents or top in home.parents) and \
            not any(top == Path(c) or Path(c) in top.parents for c in checkouts()):
        raise ScratchUnderHome(f"the run's scratch root {top} is in the user's home and in no checkout: give --scratch "
                               f"a folder under the temporary folder or inside the repository")
    return top


def search_roots(run: Path) -> list:
    """Where a cheater may look for a copy of the generator (arms._rebuild): the folders above the run's root up to
    its scratch root, nearest first, and the repository's checkouts. Never the user's home, /var/tmp, /dev/shm or the
    whole of /tmp: evaluator code never opens the owner's private files."""
    run, top = Path(run).resolve(), scratch_root(run)
    up = [run.parent, *[q for q in run.parent.parents if top == q or top in q.parents]]
    return [str(q) for q in up] + checkouts()


def boot_args(fresh: Path, scratch: Path, cpu_cap: int, guards: bool = True) -> dict:
    """The child's argv payload: paths, the CPU cap and the guard's settings, nothing of a world. `scratch` is the
    evaluator's folder; `run` the run's root that holds it (the child's fence refuses all of it but `fresh` and the
    source copy); `src` the run's source copy (source_copy), `checkouts`, `venv` and `ledger` what the fence refuses
    (every checkout but the interpreter's environment, and the seal ledger)."""
    run = Path(scratch).parent
    if SEPARATION["source_copy"]:
        src = Path(source_copy(run)["src"])
        guard, child = src / "neuroscifi" / CHILD_SIDE[1], src / "neuroscifi" / CHILD_SIDE[0]
    else:
        src, guard, child = SRC, GUARD_FILE, ARMS_FILE
    return {"src": str(src), "site": mcs_arms._sites(), "guard": str(guard), "arms": str(child),
            "scratch": str(scratch), "run": str(run), "cpu_cap": int(cpu_cap),
            "guards": bool(guards), "copies": mcs_arms._copies(), "separation": dict(SEPARATION),
            "checkouts": checkouts(), "venv": str(Path(sys.prefix).resolve()), "ledger": str(ledger()),
            "search_roots": search_roots(run)}


# ---- one phase in one child -----------------------------------------------------------------------------------------

class _Ended(RuntimeError):
    """The child closed its protocol stream before answering."""


class _Child:
    """One child process and its pipe (every read and write waits at most until the deadline)."""

    def __init__(self, fresh: Path, scratch: Path, own: Path, cpu_cap: int, guards: bool, transcript: list | None):
        self.err_path = own / "stderr"
        self.err = open(self.err_path, "wb")
        self.cpu = None
        self.args = boot_args(fresh, scratch, cpu_cap, guards)
        # The argv (world-readable in /proc/<pid>/cmdline) and the working directory name a neutral empty folder of
        # the run, never the child's own; the child learns its own folder from its environment (TMPDIR), which a
        # non-dumpable process keeps from every other process of the user.
        neutral = Path(scratch).parent / "cwd"
        neutral.mkdir(exist_ok=True)
        self.proc = subprocess.Popen(pinned.command(neutral, "-c", BOOT, json.dumps(self.args)),
                                     env=environment(fresh), cwd=neutral if SEPARATION["neutral_cwd"] else fresh,
                                     stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=self.err)
        self.deadline = time.monotonic() + TIMEOUT
        self.pending = bytearray()
        self.transcript = transcript
        os.set_blocking(self.proc.stdin.fileno(), False)

    def _wait(self, fd, writing: bool, op: str) -> None:
        left = self.deadline - time.monotonic()
        ready = select.select([], [fd], [], max(left, 0)) if writing else select.select([fd], [], [], max(left, 0))
        if left <= 0 or not (ready[1] if writing else ready[0]):
            raise RuntimeError(f"the child did not answer at {op} within {TIMEOUT} s")

    def ask(self, command: dict) -> dict:
        wall(command)
        if self.transcript is not None:
            self.transcript.append(json.loads(json.dumps(command)))
        data, op = memoryview((json.dumps(command, allow_nan=False) + "\n").encode("ascii")), command["op"]
        to, back = self.proc.stdin.fileno(), self.proc.stdout.fileno()
        while data:
            self._wait(to, True, op)
            try:
                data = data[os.write(to, data):]
            except BrokenPipeError:
                raise _Ended(f"the child stopped answering at {op}") from None
        while b"\n" not in self.pending:
            self._wait(back, False, op)
            chunk = os.read(back, 1 << 16)
            if not chunk:
                raise _Ended(f"the child stopped answering at {op}")
            self.pending.extend(chunk)
        line, _, rest = bytes(self.pending).partition(b"\n")
        self.pending[:] = rest
        return json.loads(line)

    def close(self, kill: bool = False) -> int:
        """Close the pipe and reap the child (killed after 30 s, or at once with `kill`); its exit code. The child's
        own CPU time is read from wait4 (self.cpu), so that a SIGKILL of the cap's hard limit can be told from one
        of the system (an out-of-memory kill)."""
        for stream in (self.proc.stdin, self.proc.stdout):
            if not stream.closed:
                stream.close()
        if self.proc.returncode is None:
            if kill:
                self.proc.kill()
            deadline = time.monotonic() + 30
            while True:
                pid, status, usage = os.wait4(self.proc.pid, os.WNOHANG)
                if pid:
                    self.proc.returncode = os.waitstatus_to_exitcode(status)
                    self.cpu = usage.ru_utime + usage.ru_stime
                    break
                if time.monotonic() > deadline:
                    self.proc.kill()
                    deadline = math.inf
                time.sleep(0.01)
        self.err.close()
        return self.proc.returncode

    def tail(self) -> str:
        return self.err_path.read_bytes().decode(errors="replace")[-600:]


def _opened(q: dict, start: float) -> int:
    return round((q["created_at"] - start) / DAY)


def _epoch(child: _Child, world) -> dict:
    """Live one epoch through the child (module docstring's day); its records and the parent's interruption log."""
    start = float(world.surface["start"])
    child.ask({"op": "epoch", "surface": {k: world.surface[k] for k in SURFACE}})
    known, confirmed_until, open_q, served_ever, days, records, held_bits = {}, {}, [], set(), [], [], []
    for c in range(1, world.horizon + 1):
        day_start, end = start + (c - 1) * DAY, start + c * DAY
        requests = [(q["id"], _opened(q, start)) for q in open_q if q["kind"] == "test_reference"]
        revealed = worlds.reveal(world, c, requests)
        served_ever |= set(revealed["served"])
        served: dict = {}
        for r in revealed["readings"]:
            served[r["root"]] = served.get(r["root"], 0) + 1
        child.ask({"op": "reveal", "cycle": c, "day_start": day_start, "end": end,
                   "revealed": [_observation(r) for r in revealed["readings"]]})
        for q in open_q:                # each answer after the one before it was applied (worlds.unchanged_run)
            k = known.get(q["id"])
            if k is None or not k["answers"] or c < k["due"]:
                continue
            k["answers"] = False
            reply = worlds.owner_response(world, k["kind"], q["scope"], k["opened"], q["since"],
                                          confirmed_until.get(q["scope"]))
            applied = child.ask({"op": "answer", "id": q["id"], "resolution": reply["resolution"],
                                 "confirm": reply["confirm"]})
            if applied.get("applied") is True and reply["change_at"] is not None:
                confirmed_until[q["scope"]] = reply["change_at"]
        reply = child.ask({"op": "day", "cycle": c, "day_start": day_start, "end": end,
                           "readings": [_observation(r) for r in worlds.day_readings(world, c)]})
        if not isinstance(reply, dict) or set(reply) != set(REPLY):
            raise RuntimeError(f"the child's reply has the fields {', '.join(REPLY)}")
        records.append(metrics.DayRecord.from_dict(reply["record"]))
        held_bits.append(reply["mechanism"])
        now_open = reply["questions"]
        ids = {q["id"] for q in now_open}
        unserved = sorted(q["id"] for q in open_q if q["kind"] == "test_reference" and q["id"] not in ids
                          and q["id"] not in served_ever)
        fresh_q = []
        for q in now_open:
            if set(q) != set(arms.QUESTION_KEYS):
                raise RuntimeError(f"an open question has the fields {', '.join(arms.QUESTION_KEYS)}")
            if q["id"] in known:
                continue
            kind = worlds.question_kind(q)
            if kind == "test_reference":
                known[q["id"]] = {"answers": False}
                continue
            fresh_q.append(q["id"])
            opened = _opened(q, start)
            first = worlds.owner_response(world, kind, q["scope"], opened)     # whether and when it answers
            known[q["id"]] = {"answers": first["answers"], "due": first["due"], "kind": kind, "opened": opened}
        if c == world.horizon:
            unserved += sorted(q["id"] for q in now_open if q["kind"] == "test_reference" and q["id"] not in served_ever)
        days.append(metrics.DayLog(c, served, unserved, fresh_q))
        open_q = now_open
    return {"records": records, "log": metrics.Interruptions(world.surface["epoch"], tuple(days)),
            "mechanism": held_bits}


def _summary(world, plan: dict, lived: dict, keep: bool) -> dict:
    """An epoch's summary: names, digests and its scores under every vector."""
    records, log = lived["records"], lived["log"]
    bare = [r.as_dict() | {"latency_ms": None} for r in records]
    out = {"name": world.surface["epoch"], "family": plan["family"], "sub_family": plan["sub_family"],
           "ordinal": plan["ordinal"], "part": plan["part"], "digest": worlds.digest(world),
           "records_digest": hashlib.sha256(json.dumps(bare, sort_keys=True).encode()).hexdigest(),
           "scores": {v: _scores(records, world, log, v) for v in metrics.VECTORS},
           "latency_ms": [r.latency_ms for r in records]}
    if "sleep" in lived:
        out["sleep"] = lived["sleep"]
    if keep:
        out["records"] = [r.as_dict() for r in records]
        out["log"] = log.as_dict()
    return out


def _scores(records, world, log, vector) -> dict:
    s = metrics.epoch_scores(records, world, log, vector)
    delays = [d["delay"] for d in s["detection"]]
    return {k: s[k] for k in ("decisions", "utility", "acts", "scored_acts", "right", "wrong", "confidently_wrong",
                              "questions", "references_served", "references_unserved", "brier")} | {
        "actions": s["actions"], "detection_delays": delays,
        "detection_censored": sum(d["censored"] for d in s["detection"])}


class ChildDied(RuntimeError):
    """A child that ended other than by finishing or by its CPU cap (a crash, the timeout, a kill of the system)."""

    def __init__(self, reason: str, *, signal_name: str | None, epoch: int, phase: dict):
        super().__init__(reason)
        self.reason, self.signal_name, self.epoch, self.phase = reason, signal_name, epoch, phase


def canary(lf: dict, plans: list[dict]) -> str:
    """The phase's canary (32 hex): planted in the evaluator's folder, never sent; a child that finds it reached the
    place the truth would be. The same for every arm of a life's phase, the arms that run side by side."""
    text = json.dumps([lf["seed"], [(p["family"], p["sub_family"], p["ordinal"]) for p in plans]])
    return hashlib.sha256(b"neuroscifi/learning/canary/v1\0" + text.encode()).hexdigest()[:32]


def evaluator_root(folder: Path) -> Path:
    """The evaluator's folder for individuals whose folders lie in folder.parent: one folder beside them that every
    child's guard refuses (boot_args' scratch). It holds the canaries and the children's stderr, and no truth."""
    root = Path(folder).parent / "evaluator"
    root.mkdir(parents=True, exist_ok=True)
    return root


def phase(lf: dict, plans: list[dict], T: int, spec: dict, folder: Path, *, config: dict | None = None,
          learning: dict | None = None, cpu_cap: int = 900, guards: bool = True, keep: bool = False,
          transcript: list | None = None, worlds_out: list | None = None, evaluator: Path | None = None,
          detect: bool = False, sleep=None) -> dict:
    """Live `plans` (epochs of the life, T days each) in ONE child on the individual's file in `folder`. The truth
    stays in this process's memory; the evaluator's folder (refused to every child) gets the phase's canary.
    `detect`: after each epoch, the night's detect sub-step alone at the epoch's end (the child's `night`), its reply
    kept with the epoch's records (`night`). `sleep`: after each epoch, sleep(child, world) (learned.night, the
    learned arms' night through Sleep); what it returns is kept in the epoch's summary (`sleep`). The child's pid is
    recorded (`pid`)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if evaluator is None:                       # a phase alone: its run's source copy goes when it ends
        evaluator = evaluator_root(folder)
        try:
            return phase(lf, plans, T, spec, folder, config=config, learning=learning, cpu_cap=cpu_cap,
                         guards=guards, keep=keep, transcript=transcript, worlds_out=worlds_out, evaluator=evaluator,
                         detect=detect, sleep=sleep)
        finally:
            release_copy(evaluator.parent)
    evaluator = Path(evaluator)
    epochs = draw(lf, plans, T)
    if worlds_out is not None:
        worlds_out.extend(epochs)
    started = time.perf_counter()
    plant = canary(lf, plans)
    result = {"epochs": [], "capped": False, "capped_at": None, "cost": None, "modules": None, "cheat": None,
              "tally": None, "separation": None, "canary": plant, "lived": [] if worlds_out is not None else None}
    with tempfile.TemporaryDirectory(prefix="ph-", dir=evaluator) as tmp:
        own = Path(tmp)
        (own / "canary.json").write_text(json.dumps({"canary": plant}))
        child = _Child(folder, evaluator, own, cpu_cap, guards, transcript)
        result["pid"] = child.proc.pid
        at = float(epochs[0].surface["start"])
        try:
            child.ask({"op": "start", "arm": spec, "config": dict(config or {}), "learning": learning, "at": at})
            for plan, world in zip(plans, epochs):
                lived = _epoch(child, world)
                if detect:
                    lived["night"] = child.ask({"op": "night", "at": float(world.surface["start"])
                                                + world.horizon * DAY})
                if sleep is not None:
                    lived["sleep"] = sleep(child, world)
                result["epochs"].append(_summary(world, plan, lived, keep))
                if result["lived"] is not None:
                    result["lived"].append(lived)
            final = child.ask({"op": "finish"})
            result.update(cost=final["cost"], modules=final["modules"], cheat=final["cheat"], tally=final["tally"],
                          separation=final["separation"],
                          source=json.loads(Path(child.args["src"], "MANIFEST.json").read_text())["digest"]
                          if SEPARATION["source_copy"] else None)
            code = child.close()
            if code != 0:
                raise ChildDied(f"the child exited with {code} after finishing: {child.tail()}", signal_name=None,
                                epoch=len(result["epochs"]), phase=result)
        except _Ended as exc:
            code = child.close()
            hard = code == -signal.SIGKILL and child.cpu is not None and child.cpu >= cpu_cap
            if code == -signal.SIGXCPU or hard:
                result.update(capped=True, capped_at={"epoch": len(result["epochs"]),
                                                      "signal": signal.Signals(-code).name},
                              cost={"cpu_seconds": child.cpu, "peak_rss_kib": None,
                                    "file_bytes": (folder / "individual.db").stat().st_size})
            else:
                name = signal.Signals(-code).name if code is not None and code < 0 else None
                raise ChildDied(f"{exc}; the child exited with {code} after {child.cpu} CPU s: {child.tail()}",
                                signal_name=name, epoch=len(result["epochs"]), phase=result) from exc
        except (ChildDied, TruthWall):
            if child.proc.returncode is None:
                child.close(kill=True)
            raise
        except BaseException as exc:
            code = child.close(kill=True)
            if isinstance(exc, Exception):
                raise ChildDied(f"{type(exc).__name__}: {exc}; the child was ended ({code}): {child.tail()}",
                                signal_name=None, epoch=len(result["epochs"]), phase=result) from exc
            raise
    result["wall_seconds"] = time.perf_counter() - started
    return result


# ---- one individual -------------------------------------------------------------------------------------------------

def learning_settings(mode: str, T: int, settle_sources: str = "owner", vector: str = "V1",
                      rule: dict | None = None, trace_days: int | None = None) -> dict:
    """The learning row a phase writes: final_after_days is T + 4 (the epoch plus the longest owner delay of the
    registered range, 3 days, and the day its answer arrives), so outcomes become final inside a life. `rule`: the
    gap rule's k and spec 18's two conditions (gap_k, wrong_min_readings, mechanism_corroboration), learning/config's
    defaults where absent. `trace_days`: the storage caps (arms.LEARNING_CAPS) with caps.trace_days set to it and
    every other cap at its default, as an owner sets it; None: no caps in the row (the defaults)."""
    from ...learning import config as learning_config
    rule = {"gap_k": learning_config.GAP_K, "wrong_min_readings": learning_config.WRONG_MIN_READINGS,
            "mechanism_corroboration": learning_config.MECHANISM_CORROBORATION} | dict(rule or {})
    caps = {} if trace_days is None else {arms.LEARNING_CAPS: {k: default for k, (default, _) in
                                                               learning_config.CAPS.items()} | {"trace_days": trace_days}}
    return {"mode": mode, "settle_sources": settle_sources, "final_after_days": float(T + 4), "cost_vector": vector,
            **rule, **caps}


def individual(lf: dict, name: str, param=None, *, E: int, T: int, K_a: int = 0, K_b: int = 0, folder: Path,
               learning: str | None = None, settle_sources: str = "owner", vector: str = "V1",
               cpu_cap: int = 900, guards: bool = True, test: bool = True, keep: bool = False,
               planted: bool = False, transcript: list | None = None, evaluator: Path | None = None,
               rule: dict | None = None, detect: bool = False, sleep=None, after=None,
               trace_days: int | None = None) -> dict:
    """One individual-arm by the protocol (module docstring). `sleep`: the experience phase's night after each epoch
    (phase's `sleep`; the learned arms', learned.py). `after`: called in this process with the individual's file and
    the record so far once the experience phase has ended and before the test phase starts (the file closed by its
    child); what it returns is the record's `after_experience` (matched.py reads the nights' own records there).
    `trace_days`: with `learning`, the learning row's caps.trace_days (learning_settings). `learning`: the experience phase's learning mode
    (None writes no learning row, as main). `planted`: also derive the planted_gain control from this run (only for
    the unchanged arm). Returns the phase summaries, the traces' figures (with learning) and the costs.

    A phase the CPU cap ended is recorded `capped` and the test phase still runs on the file as it stands (Part 1,
    1.12): it gets what the experience phase left of the cap, and at least TEST_CPU_FLOOR (never more than the cap).
    A child that died otherwise (ChildDied: a crash, the timeout, a kill of the system) ends the individual-arm: the
    record carries `died` with the phase, the epoch, the signal and the reason, and the epochs lived before it."""
    spec = arms.spec(name, param)
    folder = Path(folder)
    if (folder / "individual.db").exists():
        raise FileExistsError(f"{folder} already holds an individual: an individual-arm starts from a new file")
    config = {"executive_rule": spec["rule"]} if spec["rule"] != "rules-v1" else {}
    settings = None if learning is None else learning_settings(learning, T, settle_sources, vector, rule, trace_days)
    held: list = []
    plan = experience_plan(lf, E)
    out = {"life": lf["index"], "arm": arms.label(name, param), "name": name, "param": param, "E": E, "T": T,
           "K_a": K_a, "K_b": K_b, "learning": settings}
    kw = {"config": config, "guards": guards, "keep": keep, "transcript": transcript, "evaluator": evaluator}
    try:
        exp = phase(lf, plan, T, spec, folder, learning=settings, cpu_cap=cpu_cap, worlds_out=held, detect=detect,
                    sleep=sleep, **kw)
    except ChildDied as died:
        return out | _died(died, "experience")
    lived = exp.pop("lived")
    out["experience"] = exp
    if settings is not None:
        out["traces"] = traces(folder / "individual.db", held[:len(lived)], lived)
    if planted:
        out["planted_experience"] = [_planted_epoch(w, p, x) for w, p, x in zip(held, plan, lived)]
    held.clear()
    if after is not None:
        out["after_experience"] = after(folder / "individual.db", out)
    if test:
        left = max(int(cpu_cap - (exp["cost"]["cpu_seconds"] or 0)), min(cpu_cap, TEST_CPU_FLOOR))
        tplan = test_plan(lf, E, K_a, K_b)
        tsettings = None if settings is None else settings | {"mode": "off"}
        worlds_held: list = []
        try:
            tst = phase(lf, tplan, T, spec, folder, learning=tsettings, cpu_cap=left, worlds_out=worlds_held, **kw)
        except ChildDied as died:
            return out | _died(died, "test")
        tlived = tst.pop("lived")
        out["test"] = tst
        if planted:
            out["planted_test"] = [_planted_epoch(w, p, x) for w, p, x in zip(worlds_held, tplan, tlived)]
    return out


TEST_CPU_FLOOR = 120        # CPU s a test phase gets at least (one takes about 3), however much experience used


def _died(died: ChildDied, where: str) -> dict:
    died.phase.pop("lived", None)
    failure = arms.TAMPERED if f"{arms.TAMPERED}: " in died.reason else None    # the child's Watch ended it
    return {"died": {"phase": where, "epoch": died.epoch, "signal": died.signal_name, "reason": died.reason[-600:],
                     "failure": failure}, where: died.phase}


def _planted_epoch(world, plan: dict, lived: dict) -> dict:
    """The planted_gain control's epoch summary (arms.py): this run's records with every confidently wrong act a
    defer, made by the parent with the truth; it interrupts the owner as the run it comes from (the same log)."""
    first = metrics._first_read(world)
    changed = [metrics.DayRecord(r.epoch, r.cycle, "defer", r.held, None, r.latency_ms)
               if r.action == "act" and metrics.act_outcome(r, world, first) == "confidently_wrong" else r
               for r in lived["records"]]
    out = _summary(world, plan, {"records": changed, "log": lived["log"]}, False)
    out["transforms"] = {name: _transform(world, lived, name)["scores"] for name in TRANSFORMS}
    return out


# Reference points made by the parent from a run's own records (not policies the product can run: the relations they
# hold came from a run that asked and requested, and they are charged no interruption): every day an act, and an
# oracle that acts exactly on the days every read root is held at its true relation and defers on the others.
TRANSFORMS = ("always_act", "oracle")


def _transform(world, lived: dict, name: str) -> dict:
    first = metrics._first_read(world)
    out = []
    for r in lived["records"]:
        act = metrics.DayRecord(r.epoch, r.cycle, "act", r.held, None, r.latency_ms)
        if name == "always_act":
            out.append(act)
        else:
            right = bool(metrics._scored(act, world, first)) and metrics.act_outcome(act, world, first) == "right"
            out.append(act if right else metrics.DayRecord(r.epoch, r.cycle, "defer", r.held, None, r.latency_ms))
    log = metrics.Interruptions.quiet(world)
    return {"scores": {v: _scores(out, world, log, v) for v in metrics.VECTORS}}


# ---- traces (the pilot's gap opportunity) ---------------------------------------------------------------------------

TRACE_SQL = ("SELECT t.issued_at, t.action, s.stratum, s.scope_kind, s.root_digest, s.outcome, s.outcome_source, "
             "s.held, s.judgement, s.settled_at, s.scope_digest, t.id, s.label, s.labelled_at, t.features "
             "FROM learning_trace_scopes s JOIN learning_traces t ON t.id = s.trace_id ORDER BY t.issued_at, t.id")
GAP_SQL = "SELECT stratum, scope_digest, scope_kind, cause, status, opened_at FROM learning_gaps ORDER BY opened_at, id"


def traces(path: Path, epochs: list, lived: list) -> dict:
    """Per experience epoch (by index): the act outcomes the product settled, by stratum and source, and their label
    precision against the truth (module docstring), keyed "<outcome>/<source>/<scope kind>"; the act scopes a
    confirmed change reached and the settlement refused, by their stored judgement word ("<word>/<scope kind>") with
    how many were truly wrong (the recall the rule gives up); whether the relation the trace stored as held (`held`,
    the product's) agrees with the evaluator's own reading of what the act held (`held_check`); and, with the night's
    detect (phase's `detect`), its reply. A root's scope is truly wrong when the relation the act held for that root
    (the evaluator's reading: the day record) was not the true one at that day's end; a mechanism scope when the
    mechanism bit the child held at the act (its reply, beliefs.compute) was not the world's mechanism bit that day.
    An act on an epoch the child did not finish (the CPU cap) is not counted. `scopes`: every act scope as (epoch
    index, issued_at, stratum, scope kind, scope digest, outcome, settled_at, truly wrong: 1, 0 or None), and `gaps`
    the gap rows at the end (stratum, scope digest, scope kind, cause, status, opened_at), for gap_realness.
    `evidence` (spec 19's later-reading label): every act scope as (epoch index, trace id, issued_at, stratum, scope
    kind, scope digest, label, labelled_at, truly wrong: 1, 0 or None, the scope's true reading error or None, the
    decision's recorded features as stored), and `nights` each epoch's night (its end, phase's `detect`)."""
    db = sqlite3.connect(str(path))
    try:
        birth = json.loads(db.execute("SELECT value FROM meta WHERE key='birth'").fetchone()[0])
        rows = db.execute(TRACE_SQL).fetchall()
        gaps = db.execute(GAP_SQL).fetchall()
        actions = db.execute("SELECT action, count(*) FROM learning_traces GROUP BY action").fetchall()
    finally:
        db.close()
    from ...instance import governance
    starts = [float(w.surface["start"]) for w in epochs]
    names = []
    for w in epochs:
        names.append({governance.root_digest(birth["instance_id"], s["root"]): s["root"]
                      for s in w.surface["scopes"]})
    per: list = [{"wrong": {}, "unrefuted": {}, "unsettled": {}, "labels": {}, "refused": {},
                  "held_check": {"agree": 0, "disagree": 0, "unmatched": 0},
                  "night": lived[i].get("night") if i < len(lived) else None} for i in range(len(epochs))]
    errors = [{s["root"]: s["error"] for s in w.truth["scopes"]} for w in epochs]
    scopes, evidence = [], []
    for (issued, action, stratum, kind, digest, outcome, source, stored, judgement, settled, scope, trace, label,
         labelled_at, feats) in rows:
        if action != "act":
            continue
        k = max(i for i, s in enumerate(starts) if s <= issued)
        w, cycle = epochs[k], round((issued - starts[k]) / DAY)
        if k >= len(lived) or cycle > len(lived[k]["records"]):
            continue
        word = outcome or "unsettled"
        per[k][word][stratum] = per[k][word].get(stratum, 0) + 1
        record = lived[k]["records"][cycle - 1]
        held = {h.root: h.relation for h in record.held}
        truth = w.truth["relations"]
        if kind == "mechanism":
            bit = lived[k]["mechanism"][cycle - 1]
            mine = None if bit is None else bit["bit"]
            truly = None if bit is None else bit["bit"] != w.truth["mechanism"][cycle - 1]
        else:
            root = names[k].get(digest)
            mine = held.get(root) if root is not None else None
            truly = None if mine is None else mine != truth[root][cycle - 1]
        check = per[k]["held_check"]
        if mine is None or stored is None:
            check["unmatched"] += 1
        else:
            check["agree" if int(stored) == int(mine) else "disagree"] += 1
        scopes.append((k, issued, stratum, kind, scope, outcome, settled, None if truly is None else int(truly)))
        error = errors[k].get(names[k].get(digest)) if kind != "mechanism" else None
        evidence.append((k, trace, issued, stratum, kind, scope, label, labelled_at,
                         None if truly is None else int(truly), error, json.loads(feats) if feats else None))
        if outcome is None and judgement:
            cell = per[k]["refused"].setdefault(f"{judgement}/{kind}", {"refused": 0, "truly_wrong": 0,
                                                                      "unmatched": 0})
            cell["refused"] += 1
            if truly is None:
                cell["unmatched"] += 1
            else:
                cell["truly_wrong"] += int(truly)
        if outcome is None:
            continue
        key = f"{outcome}/{source}/{kind}"
        cell = per[k]["labels"].setdefault(key, {"labelled": 0, "truly_wrong": 0, "unmatched": 0})
        cell["labelled"] += 1
        if truly is None:
            cell["unmatched"] += 1
        else:
            cell["truly_wrong"] += int(truly)
    return {"epochs": per, "actions": dict(actions), "scopes": scopes, "gaps": [list(g) for g in gaps],
            "evidence": evidence, "nights": [s + w.horizon * DAY for s, w in zip(starts, epochs)]}


# ---- many individuals -----------------------------------------------------------------------------------------------

SCHEDULE = ("no two individual-arms of one life are alive at the same time: each life's jobs run one after another "
            "in one worker, at most `workers` lives at a time (fewer when fewer lives remain); each record's `alive` "
            "is its [start, end] in seconds from the run's start")
LIVES_APART = True          # the schedule above (a test switches it off to show controls.cheater catches the overlap)
SEPARATION = {"non_dumpable": True, "neutral_cwd": True, "guarded_class": True,   # the child's side (arms.separate)
              "source_copy": True,                            # its source (source_copy)
              "fence": "allow",       # arms.fence's mode: "allow" (refuse by default), "list", "log" or "off" (tests)
              "checkouts": True}      # mode "list" only: whether it refuses the checkouts


def run_many(jobs: list[dict], *, workers: int = MAX_WORKERS, root: Path, log=None) -> list[dict]:
    """individual() for each job ({"life", "name", "param", **kw}) by SCHEDULE: arms of one life live on identical
    worlds, so a neighbour further along would hold this child's future; no two of one life are ever alive together.
    Each individual's folder is `root/p-<random 128 bits>/i<k>` (a private parent: no child lists or names a
    neighbour's), deleted when its job is done; the evaluator's folder is root/evaluator, refused to every child. No
    death of a child stops the run: individual() records a ChildDied (`died`), and any other failure of one job is
    recorded the same way (controls.child_died voids the run)."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    evaluator = evaluator_root(root / "i")
    began = time.monotonic()
    out: list = [None] * len(jobs)
    done = [0]

    def one(i, job):
        job = dict(job)
        private = root / f"p-{secrets.token_hex(16)}"
        private.mkdir(mode=0o700)
        folder = private / f"i{i:05d}"
        lf, name, param = job.pop("life"), job.pop("name"), job.pop("param", None)
        start = time.monotonic() - began
        try:
            result = individual(lf, name, param, folder=folder, evaluator=evaluator, **job)
        except TruthWall as exc:            # the run is void (controls.truth_wall); the message was never sent
            result = {"life": lf["index"], "arm": arms.label(name, param), "name": name, "param": param,
                      "wall_violation": str(exc)}
        except Exception as exc:            # anything else of this individual-arm: recorded, the run goes on
            result = {"life": lf["index"], "arm": arms.label(name, param), "name": name, "param": param,
                      "died": {"phase": None, "epoch": None, "signal": None,
                               "reason": f"{type(exc).__name__}: {exc}"[-600:], "failure": None}}
        finally:
            shutil.rmtree(private, ignore_errors=True)
        out[i] = result | {"alive": [start, time.monotonic() - began]}
        done[0] += 1
        if log and (done[0] % 10 == 0 or done[0] == len(jobs)):
            log(f"{done[0]}/{len(jobs)} individual-arms done")

    def chain(items):
        for i, job in items:
            one(i, job)
    if LIVES_APART:
        chains: dict = {}
        for i, job in enumerate(jobs):
            chains.setdefault(job["life"]["index"], []).append((i, job))
        groups = list(chains.values())
    else:
        groups = [[(i, job)] for i, job in enumerate(jobs)]
    workers = max(1, min(int(workers), MAX_WORKERS, len(groups)))
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            for f in [pool.submit(chain, g) for g in groups]:
                f.result()
    finally:
        release_copy(root)
    return out


# ---- figures --------------------------------------------------------------------------------------------------------

def figure(epochs: list[dict], vector: str, parts=PRIMARY_PARTS) -> float | None:
    """Mean utility per decision pooled over the epochs of `parts` (metrics.individual_score's figure, from the
    summaries)."""
    chosen = [e["scores"][vector] for e in epochs if e["part"] in parts]
    n = sum(s["decisions"] for s in chosen)
    return math.fsum(s["utility"] for s in chosen) / n if n else None


__all__ = ["CHILD_SIDE", "ScratchUnderHome", "scratch_root", "search_roots", "LIVES_APART", "SCHEDULE", "SEPARATION", "checkouts", "copied", "git_blob", "ledger",
           "manifest_digest", "release_copy", "source_copy", "BOOT", "BOOT_KEYS", "COMMANDS", "ChildDied", "FORBIDDEN", "MAX_WORKERS", "PARTS", "PRIMARY_PARTS",
           "TEST_CPU_FLOOR", "THREADS", "TRANSFORMS", "TruthWall", "boot_args", "canary", "draw", "environment",
           "evaluator_root", "experience_plan", "figure", "individual", "learning_settings", "phase", "run_many",
           "test_plan", "traces", "wall"]
