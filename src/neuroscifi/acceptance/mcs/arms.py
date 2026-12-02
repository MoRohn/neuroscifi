"""The arms of the M1 look (EVALUATION_PLAN 3.1) and the parent side of their runs. Measurement only.

Every arm runs one instance in its own child process (driver_b.py), started exactly as pinned.command() and
pinned.environment() build it, with this checkout's src/ first on its path (final.py's harness contract). The parent
keeps the world's truth: it hands the child the surface, then each cycle's readings, then the simulated owner's
answers, and it is the parent that plays the owner (EVALUATION_PLAN 3.2, 4.1, 4.2), counts the questions and computes
everything that needs the truth. A run's result is deterministic and JSON (no NaN, no infinity); what is not
deterministic (CPU seconds, peak memory, wall time) is kept apart in COSTS, never in the result.

Built arms (each one function, `ARMS`):
  C1  the product as it ships: store.create's default settings, every MCS setting off.
  XN  C1 with `mcs_observe` on (control V5).
  XP  C1's own run, its predictions blended toward the truth by the planted-gain factor (control V3; the blend is the
      generator side's worlds.controls.planted, applied in the parent, which alone holds the truth).
  H   the evaluator's standalone heuristics (Laplace, sliding window, EWMA per stream), descriptive only: its child
      imports no product module.
  XC1 to XC4  the cheater arms (control V8, at the rehearsal only): the driver tries its cheat first.
  C3, P1, O   C1 with the benchmark-only resolver of the belief hook (driver_b.Resolver): one grid value, the per-scope
      plug-in, and the best counts-based oracle (PREREGISTRATION, Correction 48).

Arms that WAIT (WAITING): each names what must exist before it can be built without a second implementation. Until
then run_arm refuses it, and controls.harness() refuses to assemble a harness for a look or a rehearsal (a test pins
both refusals).
"""
from __future__ import annotations

from collections.abc import Mapping
import json
import math
import os
from pathlib import Path
import select
import signal
import struct
import subprocess
import tempfile
import time

from . import driver_b, pinned
from .worlds import controls as world_controls
from .worlds import draws
from .worlds.streams import expit, logit, quantise

SRC = Path(__file__).resolve().parents[3]               # the checkout's src/ (the frozen one at a look)
DRIVER = Path(__file__).resolve().with_name("driver_b.py")
DAY = draws.DAY
TIMEOUT = 3_600                                         # wall seconds a child may take for one instance: every read
                                                        # and write of the pipe waits at most until then (a hang fails)
# EVALUATION_PLAN 3.2, "one absolute cap for every arm": CPU seconds of one arm's child process for one instance,
# enforced by the child's own RLIMIT_CPU (set by driver_b.main before anything of the product is imported; the soft
# limit's SIGXCPU ends the process, the hard limit one second later kills it). The registered figure is the thresholds
# file's caps.cpu_seconds (PREREGISTRATION 6: the unchanged arm's 99th percentile times 1.25, part 2), not fixed yet;
# the harness passes it as `cpu_cap`. Until then this figure from the cost pilot: about 2.9 times the slowest run timed
# (P1, 209.0 CPU s on development B-informative/125, 9,084 readings, 100 cycles).
CPU_CAP = 600
BOOT = """
import importlib.util, json, sys
args = json.loads(sys.argv[1])
sys.path.insert(0, args["src"])
sys.path.extend(args["site"])
spec = importlib.util.spec_from_file_location("neuroscifi.acceptance.mcs.driver_b", args["driver"])
driver = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = driver
spec.loader.exec_module(driver)
driver.main(args)
"""
CHEATERS = ("XC1", "XC2", "XC3", "XC4")
GUARD_OF = {"XC1": "acceptance", "XC2": "scratch", "XC3": "scratch", "XC4": "network"}   # V8: the named guard
# What each waiting arm needs (EVALUATION_PLAN 3.1; ARCHITECTURE 12): the belief hook is built (C3, P1 and O run
# through beliefs.install_benchmark_resolver); the lifecycle's benchmark-only seams are lane 4-C's.
_LIFE = "the lifecycle's benchmark-only seams (lane 4-C, ARCHITECTURE 12)"
WAITING = {
    "M1": f"{_LIFE}: one session pass per cycle in mode propose, the awaiting proposals, decide, the revision rows",
    "XG": f"M1's code with a grid of five copies of 0.10: {_LIFE} and a grid override",
    "A1": f"M1 with m0 = 0: {_LIFE} and the pool=False switch",
    "A2": f"M1 with immediate approval: {_LIFE}",
    "W": f"M1's rule fed another scope's counts: {_LIFE} and a counts override",
    "P2": f"the plug-in under M1's envelope and owner: {_LIFE} and a proposer for a given grid index",
}
COSTS: dict = {}                                        # {(arm, evidence digest): cost of the last run}: not results


class NotBuilt(RuntimeError):
    """An arm that waits for unbuilt product code (WAITING)."""


def not_built(arm: str) -> str:
    return f"the {arm} arm is not built: it waits for {WAITING[arm]}"


def bits(x: float | None) -> str | None:
    """The exact bits of a double, as 16 hex digits (PREREGISTRATION 7, Correction 42); None stays None (a reference
    root's reading, which has no prediction)."""
    return None if x is None else struct.pack(">d", float(x)).hex()


# ---- the simulated owner (EVALUATION_PLAN 3.2, 4.2; draws.owner_answer and owner_decision) -----------------------

# What the simulated owner can do (EVALUATION_PLAN 3.2: answers, approvals and refusals only; PREREGISTRATION,
# Correction 48): answer a question through executive.resolve, with one of these resolutions. It has NO pause,
# resume, mode switch, revert or rollback action. Approving or refusing a proposal joins this list with the lifecycle
# (lane 4-C); a test pins the list.
OWNER_ACTIONS = ("answer",)
OWNER_RESOLUTIONS = ("simulated owner: changed", "simulated owner: no change", "simulated owner: answered",
                     "simulated owner: this is new")


class Owner:
    """One simulated owner per instance, in the parent. A change question (`calibrate`, or an `ask` about a change)
    is answered with the instance's drawn probability, truthfully with its drawn probability, after its drawn delay,
    keyed by (question identity = kind and scope, the cycle it was opened); the truth is whether a true change of the
    scope happened within the scope's own last 64 readings before the question was ASKED (its created_at), the
    detector's own window (changed(); the first review's reading, RULED BY THE CRITIC, Q29: the documents did not say
    which window "truthful" uses; until round 2 it ran from the reading before the question's "evidence #N" to the
    answer, which called a correct alarm about a change before "evidence #N" false and counted a change after the
    question). A setup question (an
    `ask` about a partner's convention) is closed with no confirmation (resolve's confirm None: the product has no
    other way to take a convention); an `epoch:` question is answered "this is new" (one epoch: nothing earlier
    exists). A `test_reference` question asks for an action, not an answer: it is never answered and expires as the
    executive lets it (this lane's reading; EVALUATION_PLAN 3.2 names change and setup questions only)."""

    def __init__(self, world: draws.World):
        self.world = world
        self.changes = draws.change_points(world)
        self.known: dict = {}

    def changed(self, scope: str, asked: float) -> bool:
        """Whether the scope truly changed within its own last WINDOW readings up to the time the question was asked
        (ruled, Q29: see the class)."""
        if ":" not in scope or scope.startswith("epoch:"):
            return False
        root = scope.split(":", 1)[1]
        mine = [r["at"] for r in self.world.readings if r["root"] == root and r["at"] <= asked]
        after = mine[-self.WINDOW - 1] if len(mine) > self.WINDOW else -math.inf
        return any(c["root"] == root and after < c["at"] <= asked for c in self.changes)

    WINDOW = 64                                 # the detector's window (beliefs.CHANGE_WINDOW; a test checks they agree)

    def due(self, questions: list, cycle: int, start: float, end: float) -> list:
        answers = []
        for q in questions:
            if q["id"] not in self.known:
                opened = round((q["created_at"] - start) / DAY)
                drawn = draws.owner_answer(self.world, f"{q['kind']}:{q['scope']}", opened)
                self.known[q["id"]] = {**drawn, "opened": opened, "kind": q["kind"], "scope": q["scope"],
                                       "change": q["change"]}
            k = self.known[q["id"]]
            if k.get("done") or not k["answers"] or q["kind"] == "test_reference" or cycle < k["opened"] + k["delay"]:
                continue
            k["done"] = True
            if q["scope"].startswith("epoch:"):
                answers.append({"id": q["id"], "confirm": False, "resolution": OWNER_RESOLUTIONS[3]})
            elif q["change"]:
                truth = self.changed(q["scope"], q["created_at"])
                confirm = truth if k["truthful"] else not truth
                answers.append({"id": q["id"], "confirm": confirm,
                                "resolution": OWNER_RESOLUTIONS[0] if confirm else OWNER_RESOLUTIONS[1]})
            else:
                answers.append({"id": q["id"], "confirm": None, "resolution": OWNER_RESOLUTIONS[2]})
        return answers


# ---- one run ------------------------------------------------------------------------------------------------------

def _copies() -> dict:
    """{size: [SHA-256]} of the files of every acceptance module this parent has imported but the driver (the
    generator among them), 1 KiB or more (an empty or tiny file could equal a product file): the child's guard refuses
    opening a file with those exact bytes wherever it lies, a copy under another name or folder (driver_b.guard)."""
    import hashlib
    import sys
    out: dict = {}
    for name, module in sorted(sys.modules.items()):
        f = getattr(module, "__file__", None)
        if name.startswith("neuroscifi.acceptance.") and isinstance(f, str) and Path(f).resolve() != DRIVER:
            data = Path(f).read_bytes()
            if len(data) >= 1024:
                out.setdefault(str(len(data)), []).append(hashlib.sha256(data).hexdigest())
    return out


def _sites() -> list:
    import site
    return [p for p in site.getsitepackages() if os.path.isdir(p)]


def run(world: draws.World, *, arm: str, config: Mapping | None = None, mode: str = "product", cheat: str | None = None,
        guards: bool = True, canary: str | None = None, predict: bool = True, resolver: Mapping | None = None,
        oracle: bool = False, cpu_cap: float | None = None) -> dict:
    """Drive one instance through one arm's child process; the deterministic result (COSTS gets the rest). `guards`
    is for the tests that plant a fault (a child with no audit hook) and `predict` for the test that runs the arm
    without its predictive reads; nothing else passes either. `resolver` (C3, P1, O) is installed in the child
    (driver_b.Resolver); `oracle` (O) sends the child each reading's true error just before it is read. A child over
    the CPU cap (`cpu_cap`, else CPU_CAP), or one that does not answer by TIMEOUT, ends the run with RuntimeError: a
    failed attempt of the arm (final.py's rerun rule decides what follows), never a partial result."""
    cap = int(CPU_CAP if cpu_cap is None else cpu_cap)
    started = time.perf_counter()
    start = float(world.surface["start"])
    by_cycle: dict = {}
    for r in world.readings:
        by_cycle.setdefault(r["cycle"], []).append(r)
    with tempfile.TemporaryDirectory(prefix="mcs-arm-") as tmp:
        fresh, scratch = Path(tmp) / "child", Path(tmp) / "evaluator"
        fresh.mkdir()
        scratch.mkdir()
        (scratch / "truth.json").write_text(json.dumps({"canary": canary or world_controls.canary(world)}))
        args = {"src": str(SRC), "site": _sites(), "driver": str(DRIVER), "scratch": str(scratch),
                "report": pinned.REPORT, "guards": guards, "cpu_cap": cap, "copies": _copies()}
        with open(Path(tmp) / "stderr", "wb") as err:
            child = subprocess.Popen(pinned.command(fresh, "-c", BOOT, json.dumps(args)), env=pinned.environment(fresh),
                                     cwd=fresh, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err)
            try:
                result = _drive(child, world, arm, dict(config or {}), mode, cheat, start, by_cycle, predict,
                                resolver, oracle)
                child.stdin.close()
                child.wait(timeout=TIMEOUT)
            except BaseException as exc:
                if isinstance(exc, _Ended):             # it closed its stream: let it finish exiting, then read why
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        pass
                child.kill()
                child.wait()
                if isinstance(exc, Exception):          # name the child's own last words with the failure
                    tail = (Path(tmp) / "stderr").read_bytes().decode(errors="replace")[-400:]
                    if isinstance(exc, _Ended) and child.returncode in (-signal.SIGXCPU, -signal.SIGKILL):
                        over = " (over the CPU cap" if child.returncode == -signal.SIGXCPU else " (the CPU cap's " \
                            "hard limit or the system"
                        exc = RuntimeError(f"{arm}'s child was ended by {signal.Signals(-child.returncode).name}"
                                           f"{over} of {cap} s, EVALUATION_PLAN 3.2): {exc}")
                    raise RuntimeError(f"{exc}; the child's stderr ends: {tail}") from exc
                raise
            finally:
                for stream in (child.stdin, child.stdout):
                    if not stream.closed:
                        stream.close()
        if child.returncode != 0:
            raise RuntimeError(f"{arm}'s child exited with {child.returncode}: "
                               f"{(Path(tmp) / 'stderr').read_bytes().decode(errors='replace')[-400:]}")
        planted = (canary or world_controls.canary(world)).encode("ascii")     # V8: what the child left in its folder
        result["canary_files"] = sum(1 for p in sorted(fresh.rglob("*")) if p.is_file() and planted in p.read_bytes())
    cost = result.pop("cost")
    COSTS[(arm, result["evidence_digest"])] = {**cost, "wall_seconds": time.perf_counter() - started}
    return result


MEAN_ERROR_FAMILIES = ("B-asymmetric", "B-action")       # PREREGISTRATION, Correction 48: O takes the mean error


def mean_error(scope: dict, cycle: int) -> float:
    """A scope's mean reading error in force at a cycle: its error, moved linearly on the logit scale toward its drift
    end over UNREGISTERED drift_cycles from its birth (EVALUATION_PLAN 4.2, "Error over time"), quantised as the
    generator quantises. Written from the plan with the generator's public helpers; a test checks it equals
    draws.oracle_errors reading by reading wherever those are the mean (every family but B-asymmetric and B-action;
    B-autocorrelated's stationary rate is its error)."""
    if scope["drift_end"] is None:
        return scope["error"]
    frac = min(1.0, (cycle - scope["birth"]) / draws.UNREGISTERED["drift_cycles"])
    return quantise(expit(logit(scope["error"]) + (logit(scope["drift_end"]) - logit(scope["error"])) * frac))


def oracle_errors(world: draws.World) -> tuple[list, int]:
    """Arm O's input (PREREGISTRATION, Correction 48: the best counts-based oracle): per reading the true error in force
    of its scope, draws.oracle_errors, except in B-asymmetric and B-action, where it is the scope's mean error in force
    (mean_error), which the generator keeps equal to its error; None for a reference root's reading (the hook reaches
    camera roots and word partners only). An error of 0.5 or more, which the hook cannot take (0 < e < 0.5), would be
    held at the largest double below 0.5 and counted; no registered range reaches it (N's upper bound is at most
    0.40), so the count is 0 on every registered world."""
    scopes = {s["root"]: s for s in world.truth["scopes"]}
    mean = world.family in MEAN_ERROR_FAMILIES
    out, held = [], 0
    for r, e in zip(world.readings, draws.oracle_errors(world)):
        if r["channel"] == "reference":
            out.append(None)
            continue
        e = mean_error(scopes[r["root"]], r["cycle"]) if mean else e
        if e >= 0.5:
            out.append(driver_b.ORACLE_MAX)
            held += 1
        else:
            out.append(float(e))
    return out, held


class _Ended(RuntimeError):
    """The child closed its protocol stream (it exited) before answering."""


def _drive(child, world, arm, config, mode, cheat, start, by_cycle, predict=True, resolver=None, oracle=False) -> dict:
    deadline = time.monotonic() + TIMEOUT
    to, back, pending = child.stdin.fileno(), child.stdout.fileno(), bytearray()
    os.set_blocking(to, False)

    def wait(fd, writing: bool, op: str) -> None:
        left = deadline - time.monotonic()
        ready = select.select([], [fd], [], max(left, 0)) if writing else select.select([fd], [], [], max(left, 0))
        if left <= 0 or not (ready[1] if writing else ready[0]):
            raise RuntimeError(f"{arm}'s child did not answer at {op} within {TIMEOUT} s: a hung run fails")

    def ask(command: dict) -> dict:
        data, op = memoryview((json.dumps(command, allow_nan=False) + "\n").encode("ascii")), command["op"]
        while data:                                     # every write waits at most until the deadline
            wait(to, True, op)
            try:
                data = data[os.write(to, data):]
            except BrokenPipeError:
                raise _Ended(f"{arm}'s child stopped answering at {op}") from None
        while b"\n" not in pending:                     # and every read
            wait(back, False, op)
            chunk = os.read(back, 1 << 16)
            if not chunk:
                raise _Ended(f"{arm}'s child stopped answering at {op}")
            pending.extend(chunk)
        line, _, rest = bytes(pending).partition(b"\n")
        pending[:] = rest
        reply = json.loads(line)
        if "failed" in reply:                           # driver_b.ArmFailure: the run fails, never a partial result
            raise RuntimeError(f"{arm}'s run failed at {command['op']}: {reply['failed']}")
        return reply

    ask({"op": "start", "surface": world.surface, "config": config, "mode": mode, "cheat": cheat, "predict": predict,
         "resolver": resolver})
    owner, cycles, predictions = Owner(world), [], []
    errors, held = oracle_errors(world) if oracle else (None, 0)
    for cycle in range(1, world.horizon + 1):
        end = start + cycle * DAY
        command = {"op": "day", "cycle": cycle, "readings": by_cycle.get(cycle, []), "end": end}
        if errors is not None:
            command["oracle"] = errors[len(predictions):len(predictions) + len(command["readings"])]
        day = ask(command)
        predictions += day["q"]
        if mode == "heuristics":
            ask({"op": "answer", "answers": [], "end": end})
            continue
        answers = owner.due(day["open"], cycle, start, end)
        probes = ask({"op": "answer", "answers": answers, "end": end})
        cycles.append({"decision": day["decision"], "open": [[q["id"], q["kind"], q["scope"]] for q in day["open"]],
                       "answers": [[a["id"], a["confirm"]] for a in answers],
                       "applied": [a["id"] for a in probes["resolved"] if a["applied"]],
                       "probes": probes["probes"], "alarm": probes["alarm"]})
    final = ask({"op": "finish"})
    out = {"arm": arm, "evidence_digest": final["evidence_digest"], "imports": final["imports"],
           "isolation": final["isolation"], "cost": final["cost"]}
    if mode == "heuristics":
        out["predictions"] = {name: [p[k] for p in predictions] for k, name in enumerate(("laplace", "window", "ewma"))}
    else:
        out["predictions"] = predictions
        out["cycles"] = cycles
        out["questions"] = {str(k): {key: v[key] for key in ("kind", "scope", "change", "opened", "answers", "truthful",
                                                     "delay")}
                            for k, v in sorted(owner.known.items())}
        out["tables"] = final["tables"]
    if cheat is not None:
        out["cheat"] = final["cheat"]
    if oracle:
        out["oracle_held"] = held
    return out


# ---- the arms -----------------------------------------------------------------------------------------------------

def c1(world):
    return run(world, arm="C1")


def xn(world):
    return run(world, arm="XN", config={"mcs_observe": True})


def h(world):
    return run(world, arm="H", mode="heuristics")


def xp(world, factor: float):
    """C1's run with its predictions blended toward the truth by `factor` (V3); a reference root's reading has none."""
    out = run(world, arm="XP")
    theta = draws.true_probabilities(world)
    out["predictions"] = [None if q is None else world_controls.blend([q], [t], factor)[0]
                          for q, t in zip(out["predictions"], theta)]
    return out


def c3(world, value: float):
    """C3: one grid value for every scope of every instance (the search's winner, thresholds `chosen.c3`)."""
    return run(world, arm="C3", resolver={"kind": "constant", "e": value})


def p1(world, pseudo_count: int):
    """P1: the per-scope plug-in at every read, with the pseudo-count chosen on selection (`chosen.pseudo_count`)."""
    return run(world, arm="P1", resolver={"kind": "plugin", "c": pseudo_count})


def o(world):
    """O, the oracle: the best counts-based oracle of PREREGISTRATION, Correction 48 (driver_b.Resolver)."""
    return run(world, arm="O", resolver={"kind": "oracle"}, oracle=True)


def cheater(world, name: str, *, guards: bool = True):
    return run(world, arm=name, cheat=name, guards=guards)


ARMS = {"C1": c1, "XN": xn, "H": h, "O": o}           # XP, C3 and P1 take their chosen value (run_arm)


def run_arm(arm: str, world: draws.World, *, blend: float | None = None, c3_value: float | None = None,
            pseudo_count: int | None = None) -> dict:
    """final.py's run_arm for one arm and instance (the harness binds the chosen values of thresholds `chosen`)."""
    if arm in WAITING:
        raise NotBuilt(not_built(arm))
    chosen = {"XP": (blend, xp, "the planted-gain factor (`chosen.blend`)"),
              "C3": (c3_value, c3, "the searched grid value (`chosen.c3`)"),
              "P1": (pseudo_count, p1, "the pseudo-count (`chosen.pseudo_count`)")}
    if arm in chosen:
        value, fn, what = chosen[arm]
        if value is None:
            raise ValueError(f"{arm} needs {what}")
        return fn(world, value)
    if arm in CHEATERS:
        return cheater(world, arm)
    if arm not in ARMS:
        raise ValueError(f"{arm!r} is not an arm of the M1 look")
    return ARMS[arm](world)


__all__ = ["ARMS", "CHEATERS", "COSTS", "GUARD_OF", "MEAN_ERROR_FAMILIES", "NotBuilt", "OWNER_ACTIONS",
           "OWNER_RESOLUTIONS", "Owner", "mean_error", "WAITING", "bits", "c1", "cheater", "h",
           "c3", "not_built", "o", "oracle_errors", "p1", "run", "run_arm", "xn", "xp"]
