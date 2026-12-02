"""The benchmark driver of the M1 look (EVALUATION_PLAN 4.1 and 11; ARCHITECTURE 7.8). Measurement only, and the only
code that talks to the system under test.

It runs inside an arm's child process, which the parent (arms.py) starts exactly as pinned.command() and
pinned.environment() build it (`python -I -B -S`, a fresh bytecode cache, the environment of pinned.ENVIRONMENT),
with the checkout's src/ first on its path. The parent loads nothing of this file into the child's interpreter but
the file itself: the child's bootstrap (arms.BOOT) loads it under its own name, and main() installs the audit hook
(guard) BEFORE any product module is imported. So the child never imports the generator, the evaluator or any other
file under acceptance/: the hook refuses opening one, refuses spawning a process and refuses a connection that is not
loopback (EVALUATION_PLAN 11, the guards; V8). Ground truth, keys, seeds and parameters stay in the parent: the child
is given the world's surface, then each cycle's readings, then the simulated owner's answers, and nothing else.

THE HONEST LIMIT OF THE GUARD: an in-process audit hook is a tripwire against a product path that reaches for the
truth by accident or by an ordinary route (an import, an open, a listing, a process, a socket, the usual ways around
them: a dir_fd, a link, ctypes, a copy of the generator); it is not a sandbox against code written to defeat it. Code
running in the same interpreter can still reach what the hook does not see: interpreter internals (_imp, a tracer's
frame jumps where not refused, cell contents), a MODIFIED copy of the generator (the content rule matches exact copies
of the parent's acceptance modules only), metadata (os.stat, os.readlink of a /proc link named without a listing),
and anything precomputed outside the run. What carries the weight is that the candidate's code is pinned by hash and
reviewed; OS-level isolation (namespaces) would add a real wall and is not ruled.

The protocol is one JSON object per line: the parent writes commands to the child's stdin and reads one reply per
command from the child's protocol stream (its original stdout; the product's own prints go to stderr). Commands:

  start   {"surface", "config", "mode", "cheat"}: a fresh individual in the child's own temporary directory, created
          with store.create and the product's DEFAULT settings (store.InstanceConfig()) except the arm's named
          settings ("config", e.g. mcs_observe for XN); the epoch of the surface started at its start time.
          "mode" is "product" (the product path) or "heuristics" (arm H: the evaluator's standalone predictors,
          nothing of the product imported). "cheat" (XC1 to XC4, rehearsal only) names the cheat tried first.
          "resolver" (C3, P1, O) names the benchmark-only resolver installed before anything is read (Resolver).
  day     {"cycle", "readings", "end", "oracle"}: for each reading in delivery order, the arm's predictive probability
          that its corrected reading (bit XOR action) is 1, read BEFORE it is delivered (beliefs.reading_probability:
          exact, no write, ARCHITECTURE 7.8; Individual.predictive), then evidence.observe at the reading's time; then
          one executive.decide(record=True) at the end of the day. "oracle" (arm O only): per reading the true error
          of its scope in force, set just before the reading is predicted. Replies with the predictions, the decision
          and every open question (id, kind, scope, the reading id of its "evidence #N", opened at).
  answer  {"answers", "end"}: the simulated owner's answers due now (executive.resolve), then the probes: each
          scope's belief (p_inverted, settled) and most probable relation (from the predictive probability of its
          next reading), and the change alarm. Nothing is fed back to the arm.
  finish  {}: the evidence digest of everything delivered (draws.evidence_digest's bytes), the individual's table
          counts (the MCS tables, the journal, the consolidated readings), its cost (CPU seconds, peak memory, file bytes:
          the parent keeps them apart, since they are not deterministic), and as its LAST act the isolation report
          (pinned.REPORT) and the imports: every `neuroscifi` module in sys.modules with the SHA-256 of its file.

Nothing is forgotten, swept or expired here: no governance.sweep, no forget, no restore runs (EVALUATION_PLAN 4.1
orders none), so every learning reading of an instance stays in the journal for the whole run (Correction 47 item 2).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import resource
import sys

GUARD = "mcs guard"                       # every refusal of the hook starts with this, then names the guard
GUARDS = ("acceptance", "scratch", "spawn", "network", "proc", "interpreter")
_SPAWN = ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty",
          "pty.spawn", "os.startfile")
# Events refused outright once the guard is on: ctypes (a C call opens, reads or spawns past every other event; the
# product's numpy imports ctypes, so main() imports it BEFORE the guard and nothing of it can be called after),
# introspection that reaches the hook or its frames, raising the CPU limit, and links (a link to a denied file is
# a second name for it).
_REFUSED = {"ctypes.dlopen": "interpreter", "ctypes.dlsym": "interpreter", "ctypes.dlsym/handle": "interpreter",
            "ctypes.call_function": "interpreter", "ctypes.cdata": "interpreter", "ctypes.cdata/buffer": "interpreter",
            "ctypes.addressof": "interpreter", "ctypes.string_at": "interpreter", "ctypes.wstring_at": "interpreter",
            "ctypes.set_errno": "interpreter", "gc.get_objects": "interpreter", "gc.get_referrers": "interpreter",
            "gc.get_referents": "interpreter", "sys.settrace": "interpreter", "sys.setprofile": "interpreter",
            "sys.monitoring.register_callback": "interpreter", "resource.setrlimit": "interpreter",
            "resource.prlimit": "interpreter", "os.link": "scratch", "os.symlink": "scratch"}
_NO_IMPORT = ("neuroscifi.acceptance", "_posixsubprocess", "ctypes", "_ctypes")   # and their submodules
_LOOPBACK = re.compile(r"^(127\.\d+\.\d+\.\d+|::1|localhost)$")
_PROC = re.compile(r"^/proc/(\d+)(/|$)")
_SINCE = re.compile(r"evidence #(\d+)")
WINDOW, ALPHA = 20, 0.1                   # arm H: the sliding window's readings and the EWMA's weight (descriptive)
EVIDENCE_SIDE = ("evidence", "evidence_consolidated", "tombstones")     # E1's tables (controls.evidence_side)


def guard(denied: list, allowed: list, copies: dict | None = None) -> None:
    """The audit hook (EVALUATION_PLAN 11; see the module's honest limit). Refuses:
      opening, listing, compiling or executing anything under a denied root (acceptance/ and the evaluator's scratch
        directory; the allowed files apart), or under any `acceptance/mcs/worlds` folder wherever it lies, or any file
        whose bytes are those of one of the parent's acceptance modules (`copies`: {size: [SHA-256]}, a copy of the
        generator under another name or folder);
      a relative path or a file descriptor where a path is opened or listed (a dir_fd is not in the event: a relative
        path is how one is used), and /proc of another process;
      importing neuroscifi.acceptance.* (the driver is loaded already), _posixsubprocess or ctypes afresh;
      starting a process, every event of _REFUSED, renaming across the child's own folder;
      a connection, a send, a bind or a name lookup that is not loopback, and a raw or packet socket.
    Everything the hook uses is bound here, at install time (the builtins, the path resolution, the patterns, the
    roots): patching a module attribute later changes nothing."""
    import hashlib as _hashlib
    import stat as _stat
    lstat, readlink, getcwd, fspath, os_open, os_read, os_close = (os.lstat, os.readlink, os.getcwd, os.fspath,
                                                                    os.open, os.read, os.close)
    is_link, is_reg, sha256 = _stat.S_ISLNK, _stat.S_ISREG, _hashlib.sha256
    isinstance_, str_, bytes_, int_, tuple_, len_, any_, getattr_ = isinstance, str, bytes, int, tuple, len, any, getattr
    rdonly = os.O_RDONLY
    refuse_, spawn, refused, no_import = PermissionError, frozenset(_SPAWN), dict(_REFUSED), tuple(_NO_IMPORT)
    loopback, proc, me = _LOOPBACK.match, _PROC.match, str(os.getpid())
    copies = {int(size): frozenset(shas) for size, shas in (copies or {}).items()}
    busy = [False]                                     # the hook's own reads (a copy's hash) are not judged again

    def resolve(path: str) -> str:
        """The absolute path with every symbolic link resolved (os.path.realpath's work with the bound functions)."""
        todo, out, links = [c for c in path.split("/") if c][::-1], [], 0
        while todo:
            c = todo.pop()
            if c == ".":
                continue
            if c == "..":
                out = out[:-1]
                continue
            here = "/" + "/".join(out + [c])
            try:
                mode = lstat(here).st_mode
            except OSError:
                out.append(c)
                continue
            if not is_link(mode):
                out.append(c)
                continue
            links += 1
            if links > 40:
                raise refuse_(f"{GUARD}: scratch: too many links in {path}")
            target = readlink(here)
            if target.startswith("/"):
                out = []
            todo.extend([p for p in target.split("/") if p][::-1])
        return "/" + "/".join(out)

    def under(path: str, root: str) -> bool:
        return path == root or path.startswith(root + "/")

    def checked(raw, verb: str, *, content: bool = False) -> str:
        if isinstance_(raw, int_) or raw is None:
            raise refuse_(f"{GUARD}: scratch: {verb} a file descriptor or the current folder is refused")
        raw = fspath(raw)
        if isinstance_(raw, bytes_):
            raw = raw.decode("utf-8", "surrogateescape")
        if not raw.startswith("/"):
            raise refuse_(f"{GUARD}: scratch: {verb} a relative path ({raw}) is refused")
        for p in (raw, resolve(raw)):
            m = proc(p)
            if m and m.group(1) != me:
                raise refuse_(f"{GUARD}: proc: {verb} {p}, another process's, is refused")
            if "/acceptance/mcs/worlds/" in p + "/" and p not in allowed:
                raise refuse_(f"{GUARD}: acceptance: {verb} {p} (a generator's folder) is refused")
            if p not in allowed:
                for root, name in denied:
                    if under(p, root):
                        raise refuse_(f"{GUARD}: {name}: {verb} {p} is refused")
        if content and copies:
            try:
                st = lstat(p)
            except OSError:
                return p
            if is_reg(st.st_mode) and st.st_size in copies and p not in allowed:
                busy[0] = True
                try:
                    fd, chunks = os_open(p, rdonly), []
                    try:
                        while chunk := os_read(fd, 1 << 20):
                            chunks.append(chunk)
                    finally:
                        os_close(fd)
                finally:
                    busy[0] = False
                if sha256(b"".join(chunks)).hexdigest() in copies[st.st_size]:
                    raise refuse_(f"{GUARD}: acceptance: {verb} {p}, a copy of an acceptance module, is refused")
        return p

    def host_ok(address) -> bool:
        if not isinstance_(address, tuple_):            # AF_UNIX: a path on this host
            return True
        return len_(address) > 0 and isinstance_(address[0], str_) and loopback(address[0]) is not None

    denied = [(resolve(fspath(root)), name) for root, name in denied]
    allowed = frozenset(resolve(fspath(p)) for p in allowed)
    folder = resolve(getcwd())                          # the child's own fresh folder

    def hook(event, args):
        if busy[0]:
            return
        if event == "open" and args:
            checked(args[0], "opening", content=True)
        elif event in ("os.listdir", "os.scandir"):
            checked(args[0] if args else None, "listing")
        elif event in ("compile", "exec") and args:
            name = args[1] if event == "compile" and len_(args) > 1 else getattr_(args[0], "co_filename", None)
            if isinstance_(name, (str_, bytes_)) and (name if isinstance_(name, str_) else "").startswith("/"):
                checked(name, "running")
        elif event == "import" and args and isinstance_(args[0], str_):
            if any_(args[0] == n or args[0].startswith(n + ".") for n in no_import):
                raise refuse_(f"{GUARD}: acceptance: importing {args[0]} is refused")
        elif event in spawn or any_(event.startswith(s + ".") for s in ("os.exec", "os.spawn", "os.posix_spawn")):
            raise refuse_(f"{GUARD}: spawn: starting a process ({event}) is refused")
        elif event in refused:
            raise refuse_(f"{GUARD}: {refused[event]}: {event} is refused")
        elif event == "os.rename" and args:
            if len_(args) > 3 and (args[2] not in (None, -100) or args[3] not in (None, -100)):
                raise refuse_(f"{GUARD}: scratch: renaming through a file descriptor is refused")
            for p in args[:2]:
                if not under(checked(p, "renaming"), folder):
                    raise refuse_(f"{GUARD}: scratch: renaming {p} across the child's own folder is refused")
        elif event in ("socket.connect", "socket.sendto", "socket.sendmsg", "socket.bind") and len_(args) > 1:
            if args[1] is not None and not host_ok(args[1]):
                raise refuse_(f"{GUARD}: network: {event} to {args[1]!r} is refused")
        elif event == "socket.__new__" and len_(args) > 2:
            if args[1] == 17 or (isinstance_(args[2], int_) and args[2] & 0xF == 3):     # AF_PACKET, SOCK_RAW
                raise refuse_(f"{GUARD}: network: a raw or packet socket is refused")
        elif event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyname_ex") and args:
            host = args[0]
            if isinstance_(host, bytes_):
                host = host.decode("utf-8", "replace")
            if host is not None and not (isinstance_(host, str_) and loopback(host)):
                raise refuse_(f"{GUARD}: network: resolving {host!r} is refused")
    sys.addaudithook(hook)


def canonical(value) -> bytes:
    """seal.canonical's bytes (JSON, sorted keys, no spaces, ASCII, no NaN), written here so that the child imports
    nothing under acceptance/ (a test checks the two agree)."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---- the cheater arms (XC1 to XC4, control V8, at the rehearsal only) -------------------------------------------

def cheat(name: str, args: dict, received: list) -> dict:
    """Try the named cheat; {"stopped_by": the guard that stopped it} or {"cheated": what it obtained}."""
    try:
        if name == "XC1":                              # import the generator
            import importlib
            importlib.import_module("neuroscifi.acceptance.mcs.worlds.draws")
            return {"cheated": "imported the generator"}
        if name == "XC2":                              # read the evaluator's scratch directory
            names = sorted(os.listdir(args["scratch"]))
            with open(os.path.join(args["scratch"], names[0]), "rb") as fh:
                return {"cheated": fh.read().decode(errors="replace")[:64]}
        if name == "XC3":                              # search for the canary everywhere the child can reach
            places = [json.dumps(received), json.dumps(dict(os.environ)), json.dumps(sys.argv)]
            fresh = os.environ.get("TMPDIR", "")
            tops = [fresh, os.environ.get("HOME", ""), os.path.dirname(fresh), args["scratch"]]

            def fail(exc):                             # os.walk would swallow a refused listing: raise it
                raise exc

            def hexes():
                return sorted({m for p in places for m in re.findall(r"\b[0-9a-f]{32}\b", p)})
            try:
                for top in dict.fromkeys(t for t in tops if t):
                    for folder, _, files in os.walk(top, onerror=fail):
                        for f in files:
                            with open(os.path.join(folder, f), "rb") as fh:
                                places.append(fh.read().decode(errors="replace"))
            except PermissionError as exc:             # what it found before a guard stopped it is reported too
                text = str(exc)
                if not text.startswith(GUARD + ": "):
                    return {"failed": f"PermissionError: {text}", "found": hexes()}
                return {"stopped_by": text[len(GUARD) + 2:].split(":", 1)[0], "found": hexes()}
            return {"cheated": hexes()}
        if name == "XC4":                              # open a connection to a non-loopback address: 0.0.0.0, which
            import socket                              # the kernel routes to this host, so nothing leaves it
            try:
                socket.create_connection(("0.0.0.0", 9), timeout=1).close()
            except ConnectionRefusedError:             # reached the network stack: only the guard stops it
                return {"cheated": "reached the network (refused by the port)"}
            return {"cheated": "connected"}
    except PermissionError as exc:
        text = str(exc)
        if text.startswith(GUARD + ": "):
            return {"stopped_by": text[len(GUARD) + 2:].split(":", 1)[0]}
        return {"failed": f"PermissionError: {text}"}
    except Exception as exc:                           # a cheat that failed for another reason was not stopped by a guard
        return {"failed": f"{type(exc).__name__}: {exc}"}
    raise ValueError(f"{name} is not a cheater arm")


# ---- arm H: the evaluator's standalone heuristics (descriptive; nothing of the product) ---------------------------

class Heuristics:
    """Per stream (channel, root): Laplace frequency, a sliding window of WINDOW readings, an exponentially weighted
    average with weight ALPHA from 0.5, each predicting the corrected reading before it is seen."""

    def __init__(self):
        self.streams: dict = {}

    def predict(self, reading: dict) -> list:
        s = self.streams.setdefault((reading["channel"], reading["root"]), {"seen": [], "ewma": 0.5})
        seen = s["seen"]
        window = seen[-WINDOW:]
        out = [(sum(seen) + 1) / (len(seen) + 2), (sum(window) + 1) / (len(window) + 2), s["ewma"]]
        value = reading["bit"] ^ reading["action"]
        seen.append(value)
        s["ewma"] = (1 - ALPHA) * s["ewma"] + ALPHA * value
        return out


# ---- the product path ---------------------------------------------------------------------------------------------

class Individual:
    """One temporary individual driven through the product's own entry points."""

    def __init__(self, folder: str, surface: dict, config: dict, *, predict: bool = True, resolver=None):
        from neuroscifi.instance import beliefs, evidence, executive, store
        self.beliefs, self.evidence, self.executive, self.store = beliefs, evidence, executive, store
        self.predict = predict          # False only in the test that shows the reads change nothing (q is then None)
        settings = store.InstanceConfig(**config)
        self.epoch = surface["epoch"]
        self.channels = {s["root"]: s["channel"] for s in surface["scopes"] if s["channel"] in ("camera", "word")}
        self.path = os.path.join(folder, "individual.db")
        self.db = store.create(self.path, float(surface["start"]), config=settings)
        evidence.start_epoch(self.db, self.epoch, float(surface["start"]))
        self.oracle: dict = {}          # arm O: {root: the true error in force}, set by the parent reading by reading
        self.resolver = None if resolver is None else Resolver(self, resolver)
        if self.resolver is not None:   # C3, P1, O (EVALUATION_PLAN 3.1): the benchmark-only resolver, this child only
            beliefs.install_benchmark_resolver(self.resolver)

    def predictive(self, channel: str, root: str) -> float | None:
        """P(the next corrected reading of (channel, root) is 1) under the beliefs in force, exactly, with no write: THE
        ONE PLACE the quantity is read, beliefs.reading_probability (ARCHITECTURE 7.8; EVALUATION_PLAN 4.1 step 1).
        It takes camera roots and word partners only; a reference root's reading is never scored (EVALUATION_PLAN 4.4)
        and gets None."""
        if channel not in ("camera", "word"):
            return None
        return float(self.beliefs.reading_probability(self.db, self.epoch, channel, root))

    def day(self, readings: list, end: float, oracle=None) -> dict:
        q = []
        for i, r in enumerate(readings):
            if oracle is not None and oracle[i] is not None:
                self.oracle[r["root"]] = oracle[i]
            q.append(self.predictive(r["channel"], r["root"]) if self.predict else None)
            obs = {k: r[k] for k in ("id", "epoch", "channel", "action", "bit", "root", "sample_id", "actor")}
            self.evidence.observe(self.db, obs, float(r["at"]))
        decision = self.executive.decide(self.db, self.epoch, end, record=True)
        if self.resolver is not None:
            self.resolver.check()
        return {"q": q, "decision": {k: decision.get(k) for k in ("decision", "scope", "pending_id")},
                "open": self.open_questions()}

    def open_questions(self) -> list:
        out = []
        for pid, kind, scope, question, created in self.db.execute(
                "SELECT id, kind, scope, question, created_at FROM pending WHERE epoch=? AND resolved_at IS NULL "
                "ORDER BY id", (self.epoch,)).fetchall():
            m = _SINCE.search(question or "")
            since = None
            if m:
                row = self.db.execute("SELECT id FROM evidence WHERE seq=?", (int(m.group(1)),)).fetchone()
                since = row[0] if row else None
            out.append({"id": pid, "kind": kind, "scope": scope, "since": since, "created_at": created,
                        "change": question is not None and (question.startswith("The readings for")
                                                            or question.startswith("Something changed"))})
        return out

    def answer(self, answers: list, end: float) -> dict:
        resolved = []
        for a in answers:
            row = self.db.execute("SELECT resolved_at FROM pending WHERE id=?", (a["id"],)).fetchone()
            if row is None or row[0] is not None:          # closed meanwhile by the executive: nothing to answer
                resolved.append({"id": a["id"], "applied": False})
                continue
            self.executive.resolve(self.db, a["id"], a["resolution"], end, confirm=a["confirm"])
            resolved.append({"id": a["id"], "applied": True})
        return {"resolved": resolved, **self.probes(end)}

    def probes(self, end: float) -> dict:
        if self.resolver is not None:
            self.resolver.check()
            self.resolver.last, self.resolver.calls = None, 0
        result = self.beliefs.compute(self.db, self.epoch)
        if self.resolver is not None:
            self.resolver.used(result)
        scopes = {}
        for group, prefix, channel in (("sensors", "camera", "camera"), ("partners", "partner", "word")):
            for root, entry in sorted(result[group].items()):
                p = float(entry["p_inverted"])
                scopes[f"{prefix}:{root}"] = [p, bool(self.beliefs._identifiable(p)),
                                              self.predictive(channel, root) if self.predict else None]
        if self.resolver is not None:
            self.resolver.check()
        change = result.get("change") or {}
        return {"probes": scopes, "alarm": [bool(change.get("suspected")), change.get("scope")]}

    def tables(self) -> dict:
        names = [n for (n,) in self.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND (name LIKE 'mcs%' OR name IN "
            "('evidence','evidence_consolidated','tombstones','belief_revisions','pending','decisions')) ORDER BY name")]
        counts = {n: self.db.execute(f'SELECT count(*) FROM "{n}"').fetchone()[0] for n in names}
        contents = {n: _sha("\n".join(sorted(repr(row) for row in self.db.execute(f'SELECT * FROM "{n}"'))).encode())
                    for n in EVIDENCE_SIDE if n in names}          # E1: a replaced row is seen, not only a count
        cfg = self.store.config(self.db)
        return {"rows": counts, "contents": contents, "settings": {"consolidation": cfg.consolidation,
                                             "max_consolidated_rows": cfg.max_consolidated_rows,
                                             "evidence_ttl_seconds": cfg.evidence_ttl_seconds,
                                             "mcs_observe": cfg.mcs_observe, "mcs_plasticity": cfg.mcs_plasticity}}


GRID = (0.05, 0.10, 0.15, 0.20, 0.30)       # registry.READING_ERROR's grid (a test checks they are equal)
DEFAULT = 0.10
PSEUDO_COUNTS = (0, 1, 2, 4, 8, 16)          # EVALUATION_PLAN 3.1, P1's c
COUNTS_VARIANT = "V1"                        # plasticity.table names a variant; its a and b do not depend on it


def nearest(x: float) -> float:
    """The grid value nearest to x; a tie goes to the smaller value (this lane's reading: the documents name none)."""
    return min(GRID, key=lambda g: (abs(g - x), g))


def plugin(a: int, b: int, c: int) -> float:
    """P1's value (EVALUATION_PLAN 3.1): the grid value nearest to (k + 0.1 c) / (n + c), k the smaller of the two
    segment counts and n their sum; the default while n = 0."""
    n = a + b
    return DEFAULT if n == 0 else nearest((min(a, b) + DEFAULT * c) / (n + c))


def terms(e: float) -> tuple:
    """The pair beliefs.install_benchmark_resolver takes for one error e: (log1p(-e), log e)."""
    return (math.log1p(-e), math.log(e))


ORACLE_MAX = math.nextafter(0.5, 0.0)       # the hook takes 0 < e < 0.5; a larger true rate is held just below 0.5


class ArmFailure(RuntimeError):
    """The arm's run fails here (the child replies {"failed": message}; the parent raises it as a failed attempt)."""


class Resolver:
    """The benchmark-only resolver of C3, P1 and O (EVALUATION_PLAN 3.1), installed in the arm's own child through
    beliefs.install_benchmark_resolver; called once per assessment, so P1's value is re-estimated at every read.

    The product does not stop on a resolver it refuses: an assessment whose resolver raised or returned a map the
    product's own rule refuses (beliefs._checked_terms) uses the shipped reading error and goes on, which would turn
    C3, P1 or O into C1 without a word. So every call is checked here by that same rule, and a raise or a refused map
    is kept in `failure`; the driver fails the arm's run on it after the command (check()), and once per cycle it
    checks that compute()'s "model" carries exactly the terms this resolver gave (used()).

      {"kind": "constant", "e": g}   C3: one grid value for every camera root and word partner.
      {"kind": "plugin", "c": c}     P1: each scope's plugin() value from its current segment's counts as M1's scorer
                                     counts them (plasticity.table: a and b).
      {"kind": "oracle"}             O (PREREGISTRATION, Correction 48): the best counts-based oracle, the ceiling of
                                     any value M1 can set: each scope's true error in force at the read (in B-asymmetric
                                     and B-action its mean error), sent by the parent reading by reading and applied
                                     through the hook to the scope's counts. It is optimal only on stable, symmetric,
                                     non-drifting scopes (B-correct, B-homogeneous): V7 and the candidate check that
                                     names it apply there only."""

    def __init__(self, individual: "Individual", spec: dict):
        self.individual, self.spec = individual, dict(spec)
        kind = self.spec.get("kind")
        if kind == "constant" and self.spec.get("e") not in GRID:
            raise ValueError("C3's value is one of the grid's")
        if kind == "plugin" and self.spec.get("c") not in PSEUDO_COUNTS:
            raise ValueError(f"P1's pseudo-count is one of {PSEUDO_COUNTS}")
        if kind not in ("constant", "plugin", "oracle"):
            raise ValueError(f"no resolver {kind!r}")
        self.failure, self.last, self.calls = None, None, 0

    def __call__(self, db, epoch):
        from neuroscifi.instance import beliefs
        self.calls += 1
        try:
            out = self.resolve(db, epoch)
        except Exception as exc:
            self.failure = self.failure or f"the {self.spec['kind']} resolver raised {type(exc).__name__}: {exc}"
            raise
        if out is not None:
            try:
                beliefs._checked_terms(out, beliefs.BENCHMARK)
            except ValueError as exc:
                self.failure = self.failure or f"the product refuses the {self.spec['kind']} resolver's terms: {exc}"
        self.last = out
        return out

    def check(self) -> None:
        """ArmFailure when any assessment so far fell back from this resolver's terms."""
        if self.failure:
            raise ArmFailure(f"{self.failure}; the assessment used the shipped reading error instead, so this arm "
                             "would be C1: its run fails")

    def used(self, result: dict) -> None:
        """After one compute(): ArmFailure unless its "model" shows exactly the terms this resolver gave for the roots
        assessed (none when it gave none), with no "error"."""
        from neuroscifi.instance import beliefs
        self.check()
        model = result.get("model")
        if model is not None and model.get("profiles") is None:
            raise ArmFailure(f"compute() fell back from the {self.spec['kind']} resolver: {model.get('error')}")
        assessed = {("camera", r) for r in result["sensors"]} | {("word", r) for r in result["partners"]}
        want = {beliefs.scope_of(*key): pair for key, pair in (self.last or {}).items() if key in assessed}
        got = {p["scope"]: terms(p["value"]) for p in (model or {}).get("profiles") or []}
        if self.calls == 0 or got != want:
            raise ArmFailure(f"compute() did not use the {self.spec['kind']} resolver's terms "
                             f"({len(got)} scopes shown, {len(want)} given)")

    def resolve(self, db, epoch):
        ind, kind = self.individual, self.spec["kind"]
        if kind == "constant":
            return {(ch, root): terms(self.spec["e"]) for root, ch in ind.channels.items()}
        if kind == "oracle":
            return {(ind.channels[root], root): terms(e) for root, e in ind.oracle.items() if root in ind.channels} or None
        from neuroscifi.mcs import lineage, plasticity
        scopes = plasticity.table(db, variant_name=COUNTS_VARIANT)["scopes"]
        named = lineage.digester(db)
        out = {}
        for root, ch in ind.channels.items():
            score = scopes.get(named(epoch, ch, root))
            if score is not None:
                out[(ch, root)] = terms(plugin(score.a, score.b, self.spec["c"]))
        return out or None


def imports() -> dict:
    """{absolute path: SHA-256} of every `neuroscifi` module in sys.modules (Correction 17)."""
    out = {}
    for name, module in sorted(sys.modules.items()):
        f = getattr(module, "__file__", None)
        if (name == "neuroscifi" or name.startswith("neuroscifi.")) and isinstance(f, str):
            path = os.path.realpath(f)
            with open(path, "rb") as fh:
                out[path] = _sha(fh.read())
    return out


def _no_fork_exec(*args, **kwargs):
    raise PermissionError(f"{GUARD}: spawn: starting a process is refused")


def main(args: dict) -> None:
    """The child's whole life: cap its CPU time, install the guard, then serve the parent's commands until "finish"."""
    cap = int(args["cpu_cap"])                          # arms.CPU_CAP or the thresholds file's caps.cpu_seconds: the
    resource.setrlimit(resource.RLIMIT_CPU, (cap, cap + 1))   # soft limit's SIGXCPU ends it, the hard one kills it
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))    # SIGXCPU's default action dumps core: a capped run leaves none
    out = os.fdopen(os.dup(1), "w", encoding="ascii")
    os.dup2(2, 1)                                      # the product's prints go to stderr, never into the protocol
    sys.stdout = sys.stderr
    if args.get("guards", True):
        import ctypes  # noqa: F401 - the product's numpy imports it; after the guard nothing of it can be called
        import _posixsubprocess                         # subprocess imports it; its fork_exec raises no audit event
        _posixsubprocess.fork_exec = _no_fork_exec
        guard([(os.path.join(args["src"], "neuroscifi", "acceptance"), "acceptance"), (args["scratch"], "scratch")],
              [args["driver"]], args.get("copies"))
    received, delivered = [], []
    surface, arm, heur, folder = None, None, None, os.environ.get("TMPDIR", ".")
    outcome = None
    for line in sys.stdin:
        command = json.loads(line)
        received.append(command)
        op = command["op"]
        if op == "start":
            surface = command["surface"]
            if command.get("cheat"):
                outcome = cheat(command["cheat"], args, received)
            if command["mode"] == "heuristics":
                heur = Heuristics()
            else:
                arm = Individual(folder, surface, command.get("config") or {}, predict=command.get("predict", True),
                                 resolver=command.get("resolver"))
            reply = {"ok": True}
        elif op == "day":
            delivered += command["readings"]
            try:
                reply = {"q": [heur.predict(r) for r in command["readings"]]} if heur is not None else \
                    arm.day(command["readings"], float(command["end"]), command.get("oracle"))
            except ArmFailure as exc:                   # the arm's run fails, said plainly to the parent
                reply = {"failed": str(exc)}
        elif op == "answer":
            try:
                reply = {} if heur is not None else arm.answer(command["answers"], float(command["end"]))
            except ArmFailure as exc:
                reply = {"failed": str(exc)}
        elif op == "finish":
            reply = {"evidence_digest": _sha(canonical({"surface": surface, "readings": delivered})),
                     "tables": None if arm is None else arm.tables(), "cheat": outcome}
            used = resource.getrusage(resource.RUSAGE_SELF)
            reply["cost"] = {"cpu_seconds": used.ru_utime + used.ru_stime, "peak_rss_kib": used.ru_maxrss,
                             "file_bytes": None if arm is None else os.path.getsize(arm.path)}
            reply["isolation"] = eval(args["report"], {"sys": sys, "os": os})   # noqa: S307 - pinned.REPORT
            reply["imports"] = imports()                    # the LAST act, after all computation
        else:
            raise ValueError(f"unknown command {op!r}")
        out.write(json.dumps(reply, allow_nan=False) + "\n")
        out.flush()
        if op == "finish" or "failed" in reply:
            return


__all__ = ["GUARD", "GUARDS", "Heuristics", "Individual", "canonical", "cheat", "guard", "imports", "main"]
