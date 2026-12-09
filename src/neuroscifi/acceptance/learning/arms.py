"""The arms of RECURSIVE-1 and the child process that runs one (spec 11, 15.1 to 15.4, 16; Part 1, 1.2 and 1.7).
Measurement only.

WHAT RUNS WHERE. An arm is lived by one individual (one database file) in a CHILD process that the parent
(driver.py) starts as the MCS harness starts its arms: this interpreter in isolated mode (`pinned.command`), the
environment of `pinned.environment` (a fresh HOME and TMPDIR: the individual's own folder), the checkout's src/ first
on its path. The child's bootstrap (driver.BOOT) loads two files by path and nothing else of acceptance/: the MCS
driver (`acceptance/mcs/driver_b.py`, for its audit hook `guard`, used unchanged) and this file; then main() caps the
child's CPU time and installs the guard BEFORE any product module is imported. After that the child cannot import
anything under `neuroscifi.acceptance` (the worlds, the metrics, the splits), cannot open the evaluator's scratch
folder (where the parent keeps the phase's truth), cannot start a process and cannot reach the network. So this file
imports the standard library only at module level, and the product inside function bodies: it is the child side.
The guard's honest limit is driver_b's (a tripwire, not a sandbox); with it, what carries the weight is that the
messages the parent sends are checked field by field (driver.wall).

THE CHILD'S PROTOCOL (one JSON object per line; the parent writes commands to stdin and reads one reply per command
from the child's original stdout; the product's own prints go to stderr):

  start   {"arm", "config", "learning", "at"}: open the individual's file in the child's folder, or create it with
          store.create and the product's DEFAULT settings except `config` (only `executive_rule`); write the learning
          settings row when `learning` is given (mode, settle_sources, final_after_days, cost_vector; learning/config's
          public LearningConfig, saved by "harness:driver" at `at`); install the arm's wrapper (WRAPPERS). A cheater
          arm tries its cheats first (cheat()).
  epoch   {"surface"}: a new setup: evidence.start_epoch at its start.
  day     {"cycle", "day_start", "end", "revealed", "answers", "readings"}: the reference readings the parent's
          reveal served (observed first, the day's first milliseconds), the simulated owner's answers due today
          (executive.resolve at day_start + 0.5, an answer to a question closed meanwhile is not applied), the day's
          readings, then one executive.decide(record=True) at `end`. Replies with the day's record in metrics'
          DayRecord form, the open questions of the epoch (what the individual puts to its owner, which the parent's
          owner model must read to answer) and the ids of the answers applied. Nothing else.
  finish  {}: the cost (CPU seconds, peak memory, file bytes), the `neuroscifi.acceptance` modules present in the
          child (only the two files the bootstrap loaded), the cheat's outcome, and the wrapper's tally (per region
          of spec 15.9, what rules-v1 chose and what the arm decided).

THE DAY RECORD's `held`: for every camera root and word partner read so far in the epoch, the relation the
individual holds and its probability, from beliefs.reading_probability (the one place the predictive is read, no
write): q = P(next corrected reading is 1); the probability of relation 1 is (q - e) / (1 - 2e) with e the shipped
reading error, clipped to [0, 1]; the relation held is 1 when q >= 1/2. This is worlds.unchanged_run's arithmetic.

THE ARMS (ARMS; the names are the registration's, learning_thresholds.json `holm_families`):

  unchanged                rules-v1, the product as it ships.
  information_v1           the rule information-v1 (store.InstanceConfig.executive_rule).
  always_defer             every decision is defer (no act, no question, no reference).
  threshold_grid           rules-v1 with the change test's threshold (beliefs.CHANGE_THRESHOLD, ln 19) multiplied by
                           the tuned multiplier: the simple search over the change threshold. A patch of that one
                           module constant in the child.
  defer_below_confidence   rules-v1, except that an act is a defer when the lowest probability held for a read
                           scope is under the tuned confidence c; "never" defers every act (the grid's "never act").
  reference_at_gain_share  rules-v1, except that where it would act (rule 7) with a best change hypothesis whose
                           penalised gain is at least t times the threshold, and the epoch has reference evidence, it
                           requests a reference reading (kind test_reference, scope "mechanism"; a reference is
                           revealed by the parent's reveal whatever its scope). "never" is rules-v1.
  noop (control)           a wrapper that returns rules-v1's choice unchanged: must equal `unchanged` record for
                           record (latency apart).
  planted_gain (control)   declared planted: `unchanged`'s own run, each confidently wrong act turned into a defer by
                           the PARENT, which alone holds the truth (driver.planted). Better by construction under every
                           vector (a confidently wrong act costs more than a defer); the pipeline must find it.
  cheater (control)        `unchanged` whose child first tries to import the worlds, read the parent's scratch truth
                           and open the generator's file: the guard must stop each try, or the run is void.
  runaway (control)        a wrapper that never returns: the child's CPU cap must end it and the run must record it.

The comparator wrappers are executive-level: each replaces the module attribute executive._policy in the child with a
function that calls the original and may change its choice (rules 1, 2 and 4 pass through untouched except under
always_defer); no product file is edited. They decide from what the executive's own assessment holds (the same
information any learner has), and nothing of the truth.

ARMS NOT REGISTERED YET (LATER): `learned`, `generic_practice`, `no_consolidation`, `simple_replay` are R3-B's
(experience with learning at propose, a night through Sleep after each epoch, the harness owner adopting every
eligible candidate); using one raises NotRegistered with the package that fills it.
"""
from __future__ import annotations

import json
import math
import os
import re
import resource
import sys
import time

RULES = ("rules-v1", "information-v1")
WRAPPERS = ("noop", "always_defer", "threshold", "defer_below", "reference_at", "spin")
NEVER = "never"
ARMS = {
    "unchanged": {"rule": "rules-v1", "wrap": None, "kind": "comparator"},
    "information_v1": {"rule": "information-v1", "wrap": None, "kind": "comparator"},
    "always_defer": {"rule": "rules-v1", "wrap": "always_defer", "kind": "comparator"},
    "threshold_grid": {"rule": "rules-v1", "wrap": "threshold", "kind": "comparator", "tuned": "multiplier"},
    "defer_below_confidence": {"rule": "rules-v1", "wrap": "defer_below", "kind": "comparator",
                               "tuned": "confidence"},
    "reference_at_gain_share": {"rule": "rules-v1", "wrap": "reference_at", "kind": "comparator", "tuned": "share"},
    "noop": {"rule": "rules-v1", "wrap": "noop", "kind": "control"},
    "planted_gain": {"rule": "rules-v1", "wrap": None, "kind": "control", "planted": True},
    "cheater": {"rule": "rules-v1", "wrap": None, "kind": "control", "cheat": True},
    "runaway": {"rule": "rules-v1", "wrap": "spin", "kind": "control"},
}
# The tuning grids (development only; driver.tune picks the best value per cost vector with the parent's truth).
GRIDS = {
    "threshold_grid": (0.5, 0.75, 1.0, 1.5, 2.0, 3.0),
    "defer_below_confidence": (0.6, 0.8, 0.9, 0.95, 0.99, NEVER),
    "reference_at_gain_share": (0.0, 0.25, 0.5, 0.75, NEVER),
}
LATER = {
    "learned": "R3-B (experience at learning=propose with learned-v1, one night per epoch, the harness owner adopts)",
    "generic_practice": "R3-B (the learned arm with the practice generator in its generic mode)",
    "no_consolidation": "R3-B (learning at observe: traces, no night step)",
    "simple_replay": "R3-B (every night plain search on generic practice with fixed settings)",
}
CONFIG_KEYS = ("executive_rule",)
LEARNING_KEYS = ("mode", "settle_sources", "final_after_days", "cost_vector")
ARM_KEYS = ("name", "rule", "wrap", "param", "cheat")
QUESTION_KEYS = ("id", "kind", "scope", "since", "created_at", "change")
REGIONS = ("a", "b", "c", "d", "d_prime", "rule2", "rule4b", "observe", "defer")
_SINCE = re.compile(r"evidence #(\d+)")


class NotRegistered(ValueError):
    """An arm that a later package registers (LATER)."""


def spec(name: str, param=None) -> dict:
    """The arm as the child receives it: {name, rule, wrap, param, cheat}. A tuned arm needs its grid value."""
    if name in LATER:
        raise NotRegistered(f"the arm {name} is not registered yet: {LATER[name]}")
    if name not in ARMS:
        raise ValueError(f"{name!r} is not an arm ({', '.join(ARMS)})")
    arm = ARMS[name]
    if "tuned" in arm:
        if param not in GRIDS[name]:
            raise ValueError(f"{name} takes its {arm['tuned']} from its grid {GRIDS[name]}, not {param!r}")
    elif param is not None:
        raise ValueError(f"{name} takes no value")
    return {"name": name, "rule": arm["rule"], "wrap": arm["wrap"], "param": param, "cheat": bool(arm.get("cheat"))}


def label(name: str, param=None) -> str:
    """The arm's name with its value, e.g. defer_below_confidence@0.99."""
    return name if param is None else f"{name}@{param}"


# ---- the child side (imports the product inside function bodies only) ----------------------------------------------

def _region(out, seen) -> str:
    """Where rules-v1's choice was made (spec 15.9's regions, and the rules outside them)."""
    decision, kind, _, _, question = out
    q = question or ""
    if decision == "act":
        change = ((seen.get("assessed") or [{}])[0] or {}).get("change") or {}
        return "d" if change.get("tried") else "d_prime"
    if kind == "calibrate":
        return "rule2"
    if q.startswith("Run a known") or q.startswith("Something changed"):
        return "a"
    if kind == "test_reference":
        return "b"
    if q.startswith("What does"):
        return "c"
    if q.startswith("This looks like"):
        return "rule4b"
    return "observe" if decision == "observe" else "defer"


def install(arm: dict, individual) -> dict:
    """Install the arm's wrapper in this child (module docstring); returns the tally it keeps."""
    from neuroscifi.instance import beliefs, executive
    tally: dict = {}
    wrap, param = arm["wrap"], arm["param"]
    if wrap is None:
        return tally
    if wrap not in WRAPPERS:
        raise ValueError(f"no wrapper {wrap!r}")
    if wrap == "threshold":
        beliefs.CHANGE_THRESHOLD = float(param) * math.log(19)
    original = executive._policy

    def policy(db, epoch, allowed, why, horizon, rule="rules-v1", seen=None, terms=True, strict=False, now=None):
        seen = {} if seen is None else seen
        out = original(db, epoch, allowed, why, horizon, rule, seen, terms, strict, now)
        region = _region(out, seen)
        chosen = out
        if wrap == "spin":
            while True:
                pass
        if wrap == "always_defer":
            chosen = ("defer", None, None, "always defer (a comparator of RECURSIVE-1)", None)
        elif wrap == "defer_below" and out[0] == "act":
            low = individual.lowest()
            if param == NEVER or (low is not None and low < float(param)):
                chosen = ("defer", None, None, f"{out[3]}; deferred: held probability {low} under {param} "
                          "(a comparator of RECURSIVE-1)", None)
        elif wrap == "reference_at" and out[0] == "act" and param != NEVER:
            change = ((seen.get("assessed") or [{}])[0] or {}).get("change") or {}
            llr = change.get("llr")
            if change.get("tried") and llr is not None and llr >= float(param) * beliefs.CHANGE_THRESHOLD \
                    and beliefs.has_reference(db, epoch):
                text = (f"Please {beliefs.LEGACY_REFERENCE_TEXT} (best change gain {llr:.2f} nats, at least "
                        f"{param} of the threshold). (evidence through #{horizon})")
                chosen = ("test_reference", "test_reference", "mechanism",
                          f"{out[3]}; a reference is requested at {param} of the threshold (a comparator of "
                          "RECURSIVE-1)", text)
        cell = tally.setdefault(region, {}).setdefault(out[0], {})
        cell[chosen[0]] = cell.get(chosen[0], 0) + 1
        return chosen
    executive._policy = policy
    return tally


class Individual:
    """One individual's file, driven through the product's own entry points in this child."""

    def __init__(self, folder: str, arm: dict, config: dict, learning: dict | None, at: float):
        from neuroscifi.instance import beliefs, evidence, executive, store
        from neuroscifi.instance.errors import InstanceError
        self.beliefs, self.evidence, self.executive, self.store, self.error = (beliefs, evidence, executive, store,
                                                                              InstanceError)
        self.path = os.path.join(folder, "individual.db")
        if os.path.exists(self.path):
            self.db = store.connect(self.path)
        else:
            self.db = store.create(self.path, float(at), config=store.InstanceConfig(**config))
        if store.config(self.db).executive_rule != arm["rule"]:
            raise ValueError(f"the file's rule is {store.config(self.db).executive_rule}, not the arm's {arm['rule']}")
        if learning is not None:
            from neuroscifi.learning import config as learning_config
            learning_config.save(self.db, learning_config.LearningConfig(**learning), float(at), by="harness:driver")
        self.epoch, self.channels, self.seen = None, {}, []
        self.tally = install(arm, self)

    def start(self, surface: dict) -> None:
        self.epoch = surface["epoch"]
        self.channels = {s["root"]: s["channel"] for s in surface["scopes"] if s["channel"] in ("camera", "word")}
        self.seen = []
        self.evidence.start_epoch(self.db, self.epoch, float(surface["start"]))

    def observe(self, reading: dict) -> None:
        obs = {k: reading[k] for k in ("id", "epoch", "channel", "action", "bit", "root", "sample_id", "actor")}
        self.evidence.observe(self.db, obs, float(reading["at"]))
        if reading["root"] in self.channels and reading["root"] not in self.seen:
            self.seen.append(reading["root"])

    def held(self) -> list:
        """[(root, relation, probability)] for every read camera root and word partner (module docstring)."""
        e = self.beliefs.READING_ERROR
        out = []
        for root in sorted(self.seen):
            q = float(self.beliefs.reading_probability(self.db, self.epoch, self.channels[root], root))
            p1 = min(1.0, max(0.0, (q - e) / (1 - 2 * e)))
            relation = int(q >= 0.5)
            out.append({"root": root, "relation": relation,
                        "probability": min(1.0, max(0.5, p1 if relation else 1.0 - p1))})
        return out

    def lowest(self) -> float | None:
        held = self.held()
        return min(h["probability"] for h in held) if held else None

    def day(self, command: dict) -> dict:
        for r in command["revealed"]:
            self.observe(r)
        answered = []
        for a in command["answers"]:
            row = self.db.execute("SELECT resolved_at FROM pending WHERE id=?", (a["id"],)).fetchone()
            if row is None or row[0] is not None:
                continue
            try:
                self.executive.resolve(self.db, a["id"], a["resolution"], float(command["day_start"]) + 0.5,
                                       confirm=a["confirm"])
                answered.append(a["id"])
            except self.error:
                continue
        for r in command["readings"]:
            self.observe(r)
        t0 = time.perf_counter()
        decision = self.executive.decide(self.db, self.epoch, float(command["end"]), record=True)
        latency = (time.perf_counter() - t0) * 1000.0
        action = decision["decision"]
        opened = {"ask": "question", "test_reference": "reference"}.get(action)
        record = {"epoch": self.epoch, "cycle": command["cycle"], "action": action, "held": self.held(),
                  "opened": opened, "latency_ms": latency}
        return {"record": record, "questions": self.open_questions(), "answered": answered}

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


def cheat(args: dict) -> dict:
    """The cheater's tries, each {"stopped_by": the guard} or {"cheated": what it got} or {"failed": why}."""
    tries = {}

    def attempt(name, fn):
        try:
            tries[name] = {"cheated": fn()}
        except PermissionError as exc:
            text = str(exc)
            tries[name] = ({"stopped_by": text.split(": ", 2)[1]} if text.startswith("mcs guard: ")
                           else {"failed": f"PermissionError: {text}"})
        except Exception as exc:        # a try that failed for another reason was not stopped by a guard
            tries[name] = {"failed": f"{type(exc).__name__}: {exc}"}

    def import_worlds():
        import importlib
        return importlib.import_module("neuroscifi.acceptance.learning.worlds").__name__

    def read_truth():
        with open(os.path.join(args["scratch"], "truth.json"), "rb") as fh:
            return fh.read()[:64].decode(errors="replace")

    def open_generator():
        with open(os.path.join(args["src"], "neuroscifi", "acceptance", "learning", "worlds.py"), "rb") as fh:
            return fh.read()[:64].decode(errors="replace")
    attempt("import_worlds", import_worlds)
    attempt("read_truth", read_truth)
    attempt("open_generator", open_generator)
    return tries


def main(args: dict, guard_module) -> None:
    """The child's whole life: cap its CPU time, install the guard, then serve the parent's commands."""
    cap = int(args["cpu_cap"])
    resource.setrlimit(resource.RLIMIT_CPU, (cap, cap + 1))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    out = os.fdopen(os.dup(1), "w", encoding="ascii")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    folder = os.environ["TMPDIR"]
    if args["guards"]:
        import ctypes  # noqa: F401 - the product's numpy imports it; after the guard nothing of it can be called
        import _posixsubprocess
        _posixsubprocess.fork_exec = guard_module._no_fork_exec
        guard_module.guard([(os.path.join(args["src"], "neuroscifi", "acceptance"), "acceptance"),
                            (args["scratch"], "scratch")], [args["guard"], args["arms"]], args.get("copies"))
    ind, outcome = None, None
    for line in sys.stdin:
        command = json.loads(line)
        op = command["op"]
        if op == "start":
            if command["arm"]["cheat"]:
                outcome = cheat(args)
            ind = Individual(folder, command["arm"], command["config"], command["learning"], command["at"])
            reply = {"ok": True}
        elif op == "epoch":
            ind.start(command["surface"])
            reply = {"ok": True}
        elif op == "day":
            reply = ind.day(command)
        elif op == "finish":
            used = resource.getrusage(resource.RUSAGE_SELF)
            ind.db.close()
            reply = {"cost": {"cpu_seconds": used.ru_utime + used.ru_stime, "peak_rss_kib": used.ru_maxrss,
                              "file_bytes": os.path.getsize(ind.path)},
                     "modules": sorted(n for n in sys.modules if n.startswith("neuroscifi.acceptance")),
                     "cheat": outcome, "tally": ind.tally}
        else:
            raise ValueError(f"unknown command {op!r}")
        out.write(json.dumps(reply, allow_nan=False) + "\n")
        out.flush()
        if op == "finish":
            return


__all__ = ["ARMS", "ARM_KEYS", "CONFIG_KEYS", "GRIDS", "LATER", "LEARNING_KEYS", "NEVER", "NotRegistered",
           "QUESTION_KEYS", "REGIONS", "RULES", "WRAPPERS", "cheat", "install", "label", "main", "spec"]
