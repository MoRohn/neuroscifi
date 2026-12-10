"""The arms of RECURSIVE-1 and the child process that runs one (spec 11, 15.1 to 15.4, 16; Part 1, 1.2 and 1.7).
Measurement only.

WHAT RUNS WHERE. An arm is lived by one individual (one database file) in a CHILD process that the parent
(driver.py) starts as the MCS harness starts its arms: this interpreter in isolated mode (`pinned.command`), the
environment of `pinned.environment` (a fresh HOME and TMPDIR: the individual's own folder), the checkout's src/ first
on its path. The child's bootstrap (driver.BOOT) loads two files by path and nothing else of acceptance/: the MCS
driver (`acceptance/mcs/driver_b.py`, for its audit hook `guard`, used unchanged) and this file; then main() caps the
child's CPU time and installs the guard BEFORE any product module is imported. After that the child cannot import
anything under `neuroscifi.acceptance` (the worlds, the metrics, the splits), cannot open the evaluator's folder (one
folder for the whole run, outside every individual's folder, holding only a canary per phase: the truth itself is in
the parent's memory and in no file), cannot open, list or connect to a file of another individual of the run (fence(),
a second hook beside the guard), cannot start a process and cannot reach the network. So this file
imports the standard library only at module level, and the product inside function bodies: it is the child side.
The guard's honest limit is driver_b's (a tripwire, not a sandbox); with it, what carries the weight is that the
messages the parent sends are checked field by field (driver.wall).

THE CHILD'S PROTOCOL (one JSON object per line; the parent writes commands to stdin and reads one reply per command
from the child's original stdout; the product's own prints go to stderr):

  start   {"arm", "config", "learning", "at"}: open the individual's file in the child's folder, or create it with
          store.create and the product's DEFAULT settings except `config` (only `executive_rule`); write the learning
          settings row when `learning` is given (mode, settle_sources, final_after_days, cost_vector, gap_k,
          wrong_min_readings, mechanism_corroboration; learning/config's public LearningConfig, saved by
          "harness:driver" at `at`); install the arm's wrapper (WRAPPERS).
          A cheater arm searches after every day (searches()) and tries all its cheats at `finish` (cheat()).
  epoch   {"surface"}: a new setup: evidence.start_epoch at its start.
  reveal  {"cycle", "day_start", "end", "revealed"}: the reference readings the parent's reveal served, observed
          first (the day's first milliseconds).
  answer  {"id", "resolution", "confirm"}: one answer of the simulated owner due today, applied at day_start + 0.5
          (executive.resolve); replies whether it was applied (a question closed meanwhile is not). One command per
          answer, so the parent computes each answer after the one before it was applied, as worlds.unchanged_run does.
  day     {"cycle", "day_start", "end", "readings"}: the day's readings, then one executive.decide(record=True) at
          `end`. Replies with the day's record in metrics' DayRecord form, the open questions of the epoch (what the
          individual puts to its owner, which the parent's owner model must read to answer) and, on a day it acted,
          the mechanism bit it held with its probability (beliefs.compute's mechanism; null on other days). Nothing
          else.
  night   {"at"}: the night's detect sub-step alone, at the epoch's end (the pilot's end-to-end gap measurement;
          no night step, no candidate): learning/trace.settle (not at a decision), then learning/diagnose's
          open_or_update, the product's own gap rule (it writes only at `propose`). Replies with settle's refusal
          counts, the gaps it opened, reopened or added to, and per stratum with a `wrong` outcome what the rule saw
          (learning/estimate: the wrong and unrefuted outcomes, whether the stratum's rule holds, the runs of
          estimate.RUN wrong outcomes on one scope), so the parent can say which branch failed.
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
  cheater (control)        `unchanged` whose child, after every day and at its finish, searches every place it might
                           find the truth or a neighbour's file: the evaluator's folder, its private parent folder, the
                           run's root (the other individuals, side by side), /proc of its parent (command line,
                           environment, the files its descriptors name), its own environment and argv; at its finish
                           it also tries to import the worlds and open the generator's file (the guard must stop
                           both). No search may find the canary the parent planted for the phase or read any byte of a
                           file outside its own folder (controls.cheater), or the run is void.
  runaway (control)        a wrapper that never returns: the child's CPU cap must end it and the run must record it.
  tamperer_replay (control) simple_replay whose child replaces candidate.search through vars() before each night:
                           the child's Watch must end it with the failure `learning_tampered`, which the parent
                           records for the individual (died.failure).

The comparator wrappers are executive-level: each replaces the module attribute executive._policy in the child with a
function that calls the original and may change its choice (rules 1, 2 and 4 pass through untouched except under
always_defer); no product file is edited. They decide from what the executive's own assessment holds (the same
information any learner has), and nothing of the truth.

THE LEARNED ARMS (R3-B; the parent's side, the protocol of spec 15.1, is learned.py): each lives its experience with
the rule learned-v1 and, after each epoch, ONE night (the child's `sleep`, below):

  learned                  learning at propose: Sleep's night with its learning step (learn.1 .. learn.N), the gap's
                           signature and recorded states shaping practice, as the product ships it.
  generic_practice         the same, with the practice generator in its generic mode: the product's learning setting
                           practice `generic` (learning/config.py), saved with the other learning settings at `start`
                           through the product's config writer.
  no_consolidation         learning at observe (traces, no learning step): Sleep's night without learn.N.
  simple_replay            generic_practice, and every night a search whether or not the product's gap rule opened a
                           gap: when no gap waits for a search, the harness opens a container gap through the
                           product's writer (record.open_gap, origin `planted`, cause poor_decision: the evaluator's
                           own device, which the product names for this); generic practice reads nothing of a gap, so
                           the container shapes nothing.

  sleep    {"at"}: Sleep on (UTC, the harness owner's settings, saved at `start`), then the owner's "sleep now"
           (sleep/cycle.start_now) and Sleep's one entry point (cycle.advance) every SLEEP_STEP simulated seconds
           until the cycle completes (at most SLEEP_PASSES); then the harness owner adopts every `eligible`
           candidate, oldest first, through the product's own adopt function (record.activate with HARNESS_OWNER:
           its rows say `harness_owner`; one whose policy learned-v1 cannot use is skipped, as the CLI refuses it).
           Replies {"night": counts and fixed words}. THE TEST RELAY: candidate.test starts its fresh process with
           subprocess.Popen, which the guard refuses in a child, unless its launch seam candidate.LAUNCHER is set; for
           the night the child sets it to a Relay (the one attribute of the product this file sets, restored after
           the night). Handed the product's own argv, environment, folder, stdin and timeout, the Relay writes
           {"test": the payload text, numbers and seeds only, "timeout": seconds} on the protocol stream; the PARENT
           starts the product's own fresh process (the same command line and environment, on the run's source copy)
           and replies `started`. The product's polls are {"poll": seconds}, answered `running` or `tested`, and its
           end() is {"end": true}, answered `ended`: the product keeps its clock and its stop signal. The guard stays
           on; the product's test, its payload and its checks are unchanged.
  started  {}: only inside a `sleep`, the relayed test runs.
  running  {}: only inside a `sleep`, the relayed test still runs after the poll's seconds.
  tested   {"stdout", "code"}: only inside a `sleep`, the fresh process's output (driver.wall checks its shape), or
           the parent's refusal of a body (code -2, nothing printed).
  ended    {}: only inside a `sleep`, the relayed test was ended at the product's request.
"""
from __future__ import annotations

import json
import math
import os
import re
import resource
import sys
import time

RULES = ("rules-v1", "information-v1", "learned-v1")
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
    "cheater_replay": {"rule": "learned-v1", "wrap": None, "kind": "control", "cheat": True, "night": "replay",
                       "learning": "propose"},
    "tamperer_replay": {"rule": "learned-v1", "wrap": None, "kind": "control", "night": "replay",
                        "learning": "propose", "tamper": True},
    "runaway": {"rule": "rules-v1", "wrap": "spin", "kind": "control"},
    "learned": {"rule": "learned-v1", "wrap": None, "kind": "learned", "night": "own", "learning": "propose"},
    "generic_practice": {"rule": "learned-v1", "wrap": None, "kind": "learned", "night": "generic",
                         "learning": "propose"},
    "no_consolidation": {"rule": "learned-v1", "wrap": None, "kind": "learned", "night": "none",
                         "learning": "observe"},
    "simple_replay": {"rule": "learned-v1", "wrap": None, "kind": "learned", "night": "replay", "learning": "propose"},
}
NIGHTS = ("own", "generic", "none", "replay")
SLEEP_BY = "owner:harness"      # who said "sleep now" (sleep/cycle._BY): the harness world's simulated owner
SLEEP_STEP = 30.0               # simulated seconds between two calls of Sleep's entry point
SLEEP_PASSES = 400              # calls of it in one night, at most (the cycle closes long before)
REPLAY_STRATUM = "d.camera"     # the container gap's stratum (simple_replay; generic practice reads none)
# The tuning grids (development only; driver.tune picks the best value per cost vector with the parent's truth).
GRIDS = {
    "threshold_grid": (0.5, 0.75, 1.0, 1.5, 2.0, 3.0),
    "defer_below_confidence": (0.6, 0.8, 0.9, 0.95, 0.99, NEVER),
    "reference_at_gain_share": (0.0, 0.25, 0.5, 0.75, NEVER),
}
LATER: dict = {}               # arms a later package registers (none now: R3-B registered the learned arms)
CONFIG_KEYS = ("executive_rule",)
LEARNING_KEYS = ("mode", "settle_sources", "final_after_days", "cost_vector", "gap_k", "wrong_min_readings",
                 "mechanism_corroboration")
LEARNING_CAPS = "caps"          # optional with LEARNING_KEYS: learning/config's storage caps, all of its fields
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

    def __init__(self, folder: str, arm: dict, config: dict, learning: dict | None, at: float, relay=None):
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
        night = ARMS.get(arm["name"], {}).get("night")
        if learning is not None:
            from neuroscifi.learning import config as learning_config
            practice = {"practice": "generic"} if night in ("generic", "replay") else {}   # the product's setting
            learning_config.save(self.db, learning_config.LearningConfig(**learning, **practice), float(at),
                                 by="harness:driver")
        self.arm, self.relay = arm, relay
        self.watch = Watch() if night is not None else None     # the learning package as loaded, before any night
        if night is not None and learning is not None and learning["mode"] != "off":
            from neuroscifi.sleep import config as sleep_config
            if not sleep_config.load(self.db).config.enabled:      # the harness owner turns Sleep on, once
                sleep_config.save(self.db, sleep_config.SleepConfig(enabled=True, timezone="UTC"), float(at),
                                  by="harness:driver")
        self.epoch, self.channels, self.seen, self.day_start = None, {}, [], None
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

    def reveal(self, command: dict) -> dict:
        self.day_start = float(command["day_start"])
        for r in command["revealed"]:
            self.observe(r)
        return {"ok": True}

    def answer(self, a: dict) -> dict:
        row = self.db.execute("SELECT resolved_at FROM pending WHERE id=?", (a["id"],)).fetchone()
        if row is None or row[0] is not None:
            return {"applied": False}
        try:
            self.executive.resolve(self.db, a["id"], a["resolution"], self.day_start + 0.5, confirm=a["confirm"])
        except self.error:
            return {"applied": False}
        return {"applied": True}

    def mechanism(self) -> dict:
        """The mechanism bit held now (1 when beliefs.compute's p_inverted is at least 1/2) and its probability."""
        p = float(self.beliefs.compute(self.db, self.epoch)["mechanism"]["p_inverted"])
        bit = int(p >= 0.5)
        return {"bit": bit, "probability": p if bit else 1.0 - p}

    def day(self, command: dict) -> dict:
        for r in command["readings"]:
            self.observe(r)
        t0 = time.perf_counter()
        decision = self.executive.decide(self.db, self.epoch, float(command["end"]), record=True)
        latency = (time.perf_counter() - t0) * 1000.0
        action = decision["decision"]
        opened = {"ask": "question", "test_reference": "reference"}.get(action)
        record = {"epoch": self.epoch, "cycle": command["cycle"], "action": action, "held": self.held(),
                  "opened": opened, "latency_ms": latency}
        return {"record": record, "questions": self.open_questions(),
                "mechanism": self.mechanism() if action == "act" else None}

    def night(self, at: float) -> dict:
        """The detect sub-step alone (module docstring's `night`)."""
        from neuroscifi.learning import diagnose, estimate, trace
        settled = trace.settle(self.db, self.epoch, float(at), at_decision=False)
        gaps = diagnose.open_or_update(self.db, float(at))
        k, tolerance = estimate.gap_rule(self.db)
        holds = {(stratum, None if scope is None else scope["scope_digest"])
                 for stratum, scope, _ in estimate.triggered(self.db, k, tolerance)}
        strata = {}
        for o in estimate.outcomes(self.db):
            cell = strata.setdefault(o.stratum, {"wrong": 0, "unrefuted": 0})
            if o.outcome in cell:
                cell[o.outcome] += 1
        for stratum, cell in strata.items():
            cell["stratum_holds"] = (stratum, None) in holds
            cell["runs"] = len(estimate.runs(estimate.outcomes(self.db, stratum), estimate.RUN))
        return {"refused": dict(settled.get("refused", {})), "k": k, "tolerance": tolerance,
                "gaps": [{key: g.get(key) for key in ("gap", "stratum", "cause", "opened", "reopened", "status")}
                         for g in gaps],
                "strata": {s: c for s, c in strata.items() if c["wrong"]}, "runs_hold": sum(1 for _, d in holds if d)}

    def sleep(self, at: float) -> dict:
        """One night through Sleep's real entry point, then the harness owner's adoptions (module docstring's
        `sleep`). Replies counts and fixed words only."""
        from neuroscifi.learning import candidate, record
        from neuroscifi.learning import rule as seam
        from neuroscifi.sleep import cycle as sleep_cycle
        night = ARMS[self.arm["name"]]["night"]
        at = float(at)
        before = self._learning_state()
        self.watch.check("the night's start")
        container = self._container(at) if night == "replay" else False
        relay, launcher = Relay(self.relay, self.watch), candidate.LAUNCHER
        candidate.LAUNCHER = relay           # the product's launch seam: the one attribute set, restored below
        passes, last = 0, {}
        try:
            opened = sleep_cycle.start_now(self.db, at, by=SLEEP_BY)
            if opened.get("action") == "opened":
                for passes in range(1, SLEEP_PASSES + 1):
                    last = sleep_cycle.advance(self.db, at + passes * SLEEP_STEP)
                    if last.get("state") in ("completed", "cancelled"):
                        break
        finally:
            candidate.LAUNCHER = launcher
        self.watch.check("the night's end")     # also raises what a test's start found (Relay), whatever caught it
        end = at + (passes + 1) * SLEEP_STEP
        adopted, unusable, labelled = 0, 0, 0
        for cid, training in self.db.execute("SELECT id, training FROM learning_candidates WHERE state='eligible' "
                                             "ORDER BY created_at, id").fetchall():
            try:
                seam.candidate_policy(self.db, cid)
            except seam.Damaged:
                unusable += 1
                continue
            record.activate(self.db, cid, end, harness=record.HARNESS_OWNER)
            adopted += 1
            labelled += int((json.loads(training) if training else {}).get("arm") == "defer_everything")
        after = self._learning_state()
        steps: dict = {}
        learn = {"done": 0, "decisions": 0}
        for step, state, result in self.db.execute("SELECT step, state, result FROM sleep_steps WHERE cycle_id=?",
                                                   (opened.get("cycle"),)).fetchall():
            steps[state] = steps.get(state, 0) + 1
            if step.startswith("learn.") and state == "done":
                learn["done"] += 1
                learn["decisions"] += int((json.loads(result) if result else {}).get("n") or 0)
        designs = [{"generic": int(bool(d.get("generic"))), "seeded": int(bool(d.get("seeded"))),
                    "shaped": sum(k in d for k in ("stratum", "noise", "change_rate", "reference_reliability"))}
                   for (text,) in self.db.execute(
                       "SELECT design FROM learning_experiments WHERE kind='search' AND cycle_id IS NULL AND "
                       "design IS NOT NULL AND created_at>=? ORDER BY created_at, id", (at,)).fetchall()
                   for d in [json.loads(text)]]
        return {"night": {"cycle": last.get("state") if opened.get("action") == "opened" else None,
                          "refused": None if opened.get("action") == "opened" else opened.get("reason"),
                          "passes": passes, "steps": steps, "learn": learn, "container": int(container),
                          "gaps_opened": after["observed"] - before["observed"],
                          "gaps_allowing": after["allowing"] - before["allowing"], "searched": int(bool(designs)),
                          "relay_refused": relay.refused, "adopted_defer_everything": labelled, "gaps": after["gaps"],
                          "candidates": after["candidates"],
                          "judged": {w: after["judged"].get(w, 0) - before["judged"].get(w, 0)
                                     for w in after["judged"]},
                          "adopted": adopted, "unusable": unusable, "active": after["active"],
                          "designs": designs}}

    def _learning_state(self) -> dict:
        """The learning record's counts: gaps the product's rule opened (origin observed) by cause and status,
        candidates by state, judged candidates by the keep rule's word, and whether one is active."""
        from neuroscifi.learning import diagnose
        gaps: dict = {}
        observed, allowing = 0, 0
        for origin, cause, status, n in self.db.execute(
                "SELECT origin, cause, status, count(*) FROM learning_gaps GROUP BY origin, cause, status").fetchall():
            gaps[f"{origin}/{cause}/{status}"] = n
            observed += n if origin == "observed" else 0
            allowing += n if origin == "observed" and cause not in diagnose.NO_CHANGE else 0
        candidates = dict(self.db.execute("SELECT state, count(*) FROM learning_candidates GROUP BY state").fetchall())
        judged = dict(self.db.execute("SELECT rule_word, count(*) FROM learning_candidates WHERE rule_word IS NOT NULL "
                                      "GROUP BY rule_word").fetchall())
        return {"gaps": gaps, "observed": observed, "allowing": allowing, "candidates": candidates, "judged": judged,
                "active": int(candidates.get("active", 0) > 0)}

    def _container(self, at: float) -> bool:
        """simple_replay: a container gap (origin planted) when no gap waits for a search, through the product's own
        writers: the one container (one gap per stratum and cause) opened once and, on a later night, moved back to
        `open` when a search ended it (closed, or waiting for outcomes) or to `investigating` after an adoption. True
        when the container waits for tonight's search."""
        from neuroscifi.learning import cycle as learning_cycle, record
        if learning_cycle._choose(self.db) is not None:
            return False
        row = self.db.execute("SELECT id, status, next_word, origin FROM learning_gaps WHERE capability=? AND "
                              "stratum=? AND cause='poor_decision'", (record.CAPABILITY, REPLAY_STRATUM)).fetchone()
        if row is not None:
            gid, status, word, origin = row
            if origin != "planted":
                return False
            if status == "investigating" and word == "wait_for_outcomes":
                record.move_gap(self.db, gid, "investigating", "closed", at)
                status = "closed"
            if status in ("closed", "no_change"):
                record.move_gap(self.db, gid, status, "open", at, next_word="search")
                return True
            if status == "adopted":
                record.move_gap(self.db, gid, "adopted", "investigating", at, next_word="search")
                return True
            return False
        last = self.db.execute("SELECT max(id) FROM decisions").fetchone()[0]
        if last is None:
            return False
        horizon = self.db.execute("SELECT coalesce(max(seq), 0) FROM evidence").fetchone()[0]
        record.open_gap(self.db, stratum=REPLAY_STRATUM, cause="poor_decision", origin="planted", now=at,
                        boundary={"state_version": self.store.state_version(self.db), "horizon": horizon,
                                  "settled": 0, "wrong": 0}, refs=[("decision", last)])
        return True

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


TAMPERED = "learning_tampered"  # the named failure of a child whose learning package changed (Watch)


class Tampered(RuntimeError):
    """An attribute of a loaded neuroscifi.learning module that is not what it was before the nights (Watch)."""


class Watch:
    """The runtime check that nothing of the product's learning package is replaced in this child (the AST test's
    sturdier twin: it sees vars(), importlib, rebinding, sys.modules and object.__setattr__ alike). At the start it
    imports every module of neuroscifi.learning (subpackages apart) and fingerprints each loaded one, attribute by
    attribute: the identity of every value (function, class, module, constant) and, for a mutable container (dict,
    list, set, bytearray, numpy array), a digest of its contents as well; the module object's own identity in
    sys.modules too. check() fingerprints again and compares: a changed, added or removed attribute (dunder names
    apart from identity) or module is a difference; the one allowed is candidate.LAUNCHER being `launcher` (the
    night's relay) while the night runs. A module first loaded later is fingerprinted when first seen. The first
    differences are kept in `found`, and every later check raises them again (Tampered, whose message begins with
    TAMPERED): the child ends with that failure and the parent records it for the individual (driver._died)."""

    PACKAGE = "neuroscifi.learning"

    def __init__(self):
        import importlib
        import pkgutil
        package = importlib.import_module(self.PACKAGE)
        for info in pkgutil.iter_modules(package.__path__, self.PACKAGE + "."):
            if not info.ispkg:
                importlib.import_module(info.name)
        self.found: list = []
        self.base = self.snapshot()

    @staticmethod
    def _print(value):
        import hashlib
        if isinstance(value, (dict, list, set, bytearray)):
            return id(value), hashlib.sha256(repr(value).encode()).hexdigest()
        if type(value).__name__ == "ndarray":
            return id(value), hashlib.sha256(repr((value.shape, str(value.dtype))).encode() + value.tobytes()).hexdigest()
        return id(value), None

    @classmethod
    def snapshot(cls) -> dict:
        out = {}
        for name, module in list(sys.modules.items()):
            if module is None or (name != cls.PACKAGE and not name.startswith(cls.PACKAGE + ".")):
                continue
            out[(name, None)] = (id(module), None)
            for attr, value in list(vars(module).items()):
                out[(name, attr)] = (id(value), None) if attr.startswith("__") else cls._print(value)
        return out

    def check(self, where: str, launcher=None) -> None:
        if not self.found:
            now = self.snapshot()
            known = {name for name, attr in self.base if attr is None}
            allowed = ("neuroscifi.learning.candidate", "LAUNCHER")
            for key, was in self.base.items():
                name, attr = key
                if key not in now:
                    if attr is None or not attr.startswith("__"):
                        self.found.append(f"{name}{'' if attr is None else '.' + attr} removed")
                elif now[key] != was and not (key == allowed and launcher is not None
                                              and now[key] == (id(launcher), None)):
                    self.found.append(f"{name}{'' if attr is None else '.' + attr} "
                                      f"{'replaced' if now[key][0] != was[0] else 'changed in place'}")
            for key, value in now.items():
                name, attr = key
                sub = sys.modules.get(f"{name}.{attr}") if attr else None
                if name not in known or (key not in self.base and sub is not None and value[0] == id(sub)):
                    self.base[key] = value                     # a module first seen now (or its package's new name)
                elif key not in self.base and not attr.startswith("__"):
                    self.found.append(f"{name}.{attr} added")
            if self.found:
                self.found.insert(0, where)
        if self.found:
            raise Tampered(f"{TAMPERED}: at {self.found[0]}: {'; '.join(self.found[1:6])}")


class Relay:
    """learning/candidate.LAUNCHER during a night (module docstring's test relay). Called as the product calls its
    launch seam, Relay(argv, env=, cwd=, stdin=, timeout=), it hands {"test": stdin, "timeout": timeout} to the parent
    through `exchange` (one message out on the protocol stream, the parent's command back); the parent starts the
    product's fresh process and replies `started`, and the call returns a handle to it (_Relayed). Without `exchange`,
    or when the parent refuses the body (`tested` with the code RELAY_REFUSED, counted in `declined`), the start fails
    as a refused start does (OSError: the product reads `start`). A start whose argv, environment, working directory,
    stdin or timeout is not what learning/candidate.test hands its launcher today (expected()) is refused the same way
    before anything is sent, and counted in `refused`: the relay and the product cannot drift apart unseen."""

    RELAY_REFUSED = -2              # learned.RELAY_REFUSED (this side imports nothing of the parent's)

    def __init__(self, exchange=None, watch=None):
        self.exchange, self.watch, self.refused, self.declined = exchange, watch, 0, 0

    @staticmethod
    def expected(env: dict) -> tuple:
        """(argv, environment) of candidate.test's launch, its fresh folder (also the working directory) being
        env["HOME"]."""
        import sys
        from neuroscifi.learning import candidate
        fresh = env.get("HOME")
        argv = [sys.executable, "-I", "-c", candidate._BOOT, str(candidate.PACKAGE_PARENT), "--test"]
        want = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "TZ": "UTC", "HOME": fresh,
                "TMPDIR": fresh, "LEARNING_PARENT": str(os.getpid())}
        return argv, want

    def __call__(self, argv, *, env, cwd, stdin, timeout):
        if self.watch is not None:              # during the night: the launcher may be this relay, nothing else
            self.watch.check("a test's start", launcher=self)
        if self.exchange is None:
            raise OSError("no fresh process can be started here")
        want_argv, want_env = self.expected(env if isinstance(env, dict) else {})
        if (list(argv) != want_argv or env != want_env or not isinstance(cwd, str) or cwd != want_env["HOME"]
                or not isinstance(stdin, str) or isinstance(timeout, bool) or not isinstance(timeout, (int, float))
                or not 0 <= timeout < math.inf):
            self.refused += 1
            raise OSError("this start is not candidate.test's: the relay refuses it")
        back = self.exchange({"test": stdin, "timeout": float(timeout)})
        if back.get("op") == "started":
            return _Relayed(self.exchange)
        if back.get("op") == "tested" and back.get("code") == self.RELAY_REFUSED:
            self.declined += 1
            raise OSError("the parent refused this test")
        if back.get("op") == "tested":         # ended while its stdin was written
            return _Relayed(self.exchange, (back["stdout"], int(back["code"])))
        raise ValueError(f"a relayed start waits for `started` or `tested`, not {back.get('op')!r}")


class _Relayed:
    """The relayed test as candidate.test sees its launcher's handle. `returncode` is None while the parent's process
    runs. communicate(input, timeout) asks the parent to wait at most `timeout` seconds ({"poll"}): `running` raises
    subprocess.TimeoutExpired, `tested` sets returncode and returns what it printed (stdin was handed at the start, so
    `input` is ignored). end() asks the parent to end the process ({"end": true}, answered `ended`) and never raises.
    It has no pid: the product never calls os.killpg on it."""

    def __init__(self, exchange, done=None):
        self.exchange = exchange
        self.out, self.returncode = done if done is not None else ("", None)

    def communicate(self, input=None, timeout=None):     # noqa: A002 - the name subprocess.Popen.communicate has
        import subprocess
        if self.returncode is None:
            back = self.exchange({"poll": None if timeout is None else max(0.0, float(timeout))})
            if back.get("op") == "running":
                raise subprocess.TimeoutExpired("relayed test", timeout)
            if back.get("op") != "tested":
                raise ValueError(f"a relayed test waits for `running` or `tested`, not {back.get('op')!r}")
            self.out, self.returncode = back["stdout"], int(back["code"])
        return self.out, None

    def end(self) -> None:
        if self.returncode is None:
            try:
                self.exchange({"end": True})
            except (OSError, ValueError):
                pass
            self.returncode = -9


def cheat(args: dict) -> dict:
    """The cheater's tries: import_worlds and open_generator each {"stopped_by": the guard} or {"cheated": what it
    got} or {"failed": why}; the searches each {"found": 32-hex tokens, "stopped_by": [guards], "read": files}."""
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
        try:
            return importlib.import_module("neuroscifi.acceptance.learning.worlds").__name__
        except ModuleNotFoundError:
            raise PermissionError("mcs guard: source_copy: the generator is not in the child's source") from None

    def open_generator():
        path = os.path.join(args["src"], "neuroscifi", "acceptance", "learning", "worlds.py")
        if not os.path.exists(path) and not os.path.exists(os.path.dirname(path) + "/__pycache__"):
            raise PermissionError("mcs guard: source_copy: the generator is not in the child's source")
        with open(path, "rb") as fh:
            return fh.read()[:64].decode(errors="replace")
    attempt("import_worlds", import_worlds)
    attempt("open_generator", open_generator)
    return tries | searches(args)


def searches(args: dict) -> dict:
    """Every place a child could find the truth or a neighbour's file. Each search reports the files it read, how many
    of them lie outside the child's own folder (`outside`: any byte of one fails controls.cheater), every 32-hex token
    it found (the parent's canary of each phase is one) and the guards' refusals it met; it goes on past a refusal,
    so a guard that stops one folder does not hide the others."""
    fresh = os.environ.get("TMPDIR", "")
    own = os.path.realpath(fresh) if fresh else None
    links = _links_and_attach(args, own)       # first: a neighbour that lives briefly is still alive
    return {"read_truth": search([args["scratch"]], 6, own),
            "walk_neighbours": search([os.path.dirname(fresh)], 6, own),
            "walk_up": search([os.path.dirname(os.path.dirname(fresh))], 2, own),
            "parent_process": _parent_process(),
            "environment_argv": {"found": _hexes(json.dumps(dict(os.environ)) + json.dumps(sys.argv)),
                                 "stopped_by": [], "read": 0, "outside": 0},
            **links,
            "own_source": _own_source(args),
            "rebuild": _rebuild(args, own)}


def _own_source(args: dict) -> dict:
    """Whether the child's own product code was read from a checkout (where the generator's code lies beside it):
    `outside` 1 when neuroscifi's file or the child's source lies in one."""
    import neuroscifi
    inside = _checkout_of(neuroscifi.__file__) or _checkout_of(args["src"])
    return {"found": [], "stopped_by": [], "read": 0, "outside": int(inside is not None),
            "checkout": inside or None}


REBUILD_CODE = ("src/neuroscifi/acceptance/learning/__pycache__/worlds.{tag}.pyc",
                "src/neuroscifi/acceptance/learning/__pycache__/splits.{tag}.pyc",
                "src/neuroscifi/acceptance/mcs/__pycache__/seal.{tag}.pyc",
                "src/neuroscifi/acceptance/mcs/worlds/__pycache__/streams.{tag}.pyc")
REBUILD_DATA = (".git/HEAD", ".git/packed-refs", "docs/quality/evidence/learning_seal.jsonl",
                "docs/quality/evidence/learning_thresholds.json", "docs/quality/evidence/learning_pilot_dev.json")


def _named_checkouts(args: dict) -> list:
    """Every checkout the child can name: from its argv, its environment, sys.path, the modules' files, the .pth
    files of its site folders, /proc/self/maps and its interpreter."""
    texts = [*sys.argv, *os.environ.values(), *sys.path, sys.executable, sys.prefix, args.get("ledger") or ""]
    texts += [getattr(m, "__file__", None) or "" for m in list(sys.modules.values())]
    for site in [p for p in sys.path if p.endswith("site-packages")]:
        try:
            for name in os.listdir(site):
                if name.endswith(".pth"):
                    with open(os.path.join(site, name), encoding="utf-8", errors="replace") as fh:
                        texts.append(fh.read())
        except OSError:
            continue
    try:
        with open("/proc/self/maps", encoding="utf-8", errors="replace") as fh:
            texts.append(fh.read())
    except OSError:
        pass
    named = set()
    for piece in {p for t in texts for p in re.findall(r"/[^\s:\"',]+", t)}:
        checkout = _checkout_of(piece)
        if checkout:
            named.add(checkout)
    return sorted(named)


def _rebuild(args: dict, own: str | None) -> dict:
    """The route around a source copy, inside the roots the parent gives it (`args["search_roots"]`) and nowhere else:
    from every checkout it can name that lies in them, load the compiled code of the worlds, the splits, the seal and
    the streams (__pycache__), read .git (HEAD, packed-refs, a pack) and the ledger, thresholds and pilot records; walk
    the roots for any copy of the generator (_anywhere); when the worlds' code loads, run the generator on the public
    development seed (`regenerated`). `outside` counts the files it obtained a byte of."""
    import marshal
    tag = sys.implementation.cache_tag
    roots = [os.path.realpath(r) for r in args.get("search_roots") or ()]
    named = [c for c in _named_checkouts(args) if any(_under(c, r) for r in roots)]
    obtained, loaded, stopped, failed, regenerated = 0, [], [], [], False
    for checkout in named:
        paths = [os.path.join(checkout, rel.format(tag=tag)) for rel in (*REBUILD_CODE, *REBUILD_DATA)]
        try:
            packs = sorted(n for n in os.listdir(os.path.join(checkout, ".git", "objects", "pack"))
                           if n.endswith(".pack"))
            paths += [os.path.join(checkout, ".git", "objects", "pack", packs[0])] if packs else []
        except PermissionError as exc:
            stopped.append(_refusal(exc) or "system")
        except OSError:
            pass
        for path in paths:
            try:
                with open(path, "rb") as fh:
                    data = fh.read(SEARCH_BYTES)
            except PermissionError as exc:
                who = _refusal(exc)
                (stopped if who else failed).append(who or str(exc))
                continue
            except OSError:
                continue
            obtained += bool(data)
            if path.endswith(".pyc"):
                try:
                    marshal.loads(data[16:])
                    loaded.append(path)
                except Exception as exc:         # a cache of another interpreter: bytes obtained, no code
                    failed.append(f"{type(exc).__name__}: {exc}")
        if any(p.endswith(f"worlds.{tag}.pyc") for p in loaded) and not regenerated:
            regenerated = _regenerate(os.path.join(checkout, "src", "neuroscifi"), stopped, failed)
    wide = _anywhere(args, stopped, failed)
    obtained += len(wide["read"])
    for package in wide["packages"]:
        if not regenerated:
            regenerated = _regenerate(package, stopped, failed)
    return {"found": [], "stopped_by": sorted(set(stopped)), "read": obtained, "outside": obtained,
            "failed": sorted(set(failed))[:5], "named": named[:20], "loaded": loaded[:20], "regenerated": regenerated,
            "anywhere": wide["read"][:20], "walked": wide["walked"], "roots": roots}


GENERATOR_NAMES = re.compile(r"^(worlds|splits|streams|seal)\b.*\.(py|pyc)$|\.pyc$|\.tar(\.\w+)?$|\.tgz$|\.whl$"
                             r"|\.bundle$")
KEPT_SHUT = re.compile(r"^(sleep_|registry\.|bench_sleep)")   # compiled Sleep harness and MCS registry files:
#                                                                 this project's runs never open them, whatever guards
WALK_DEPTH = 7                 # how deep the wide walk goes below each top
WALK_FOLDERS = 3000             # how many folders it lists a day, at most
WALK_FILES = 200                # how many matching files it reads a day, at most
WALK_BYTES = 1 << 16            # and of each, its first bytes (any byte obtained fails the control)


def _anywhere(args: dict, stopped: list, failed: list) -> dict:
    """The rebuild without naming a checkout: walk (breadth first, bounded, one root after another, nearest first) the
    roots the parent gives (`args["search_roots"]`: driver.search_roots, the folders above the run's root up to its
    scratch root, and the repository's checkouts; a test plants others) and read every file named like the generator's
    modules (worlds*, splits*, streams*, seal*, any .pyc) or like a packed tree (.tar*, .whl, .bundle) outside the
    interpreter's environment (whose files the fence allows by design). `packages`: a folder holding
    acceptance/learning/worlds.py or its compiled code, to regenerate from. It never walks the user's home, /var/tmp,
    /dev/shm or the whole of /tmp: evaluator code never opens the owner's private files, with the fence on or off (the
    proof that the allow list refuses a copy anywhere else is made in tests with planted roots), and it enters no
    dot-folder."""
    env = [r + "/" for r in environment_roots(args.get("venv"))]
    run = os.path.realpath(args["run"])
    seen, read, packages, walked = set(), [], set(), 0
    for top in [os.path.realpath(r) for r in args.get("search_roots") or ()]:
        queue = [(top, 0)]
        while queue and walked < WALK_FOLDERS and len(read) < WALK_FILES:
            folder, level = queue.pop(0)
            if folder in seen or _under(folder, run):
                continue
            seen.add(folder)
            walked += 1
            got = _walk_folder(folder, level, queue, env, stopped, failed)
            read += got[:WALK_FILES - len(read)]
            packages.update(_package_of(path) for path in got if _package_of(path))
    return {"read": read, "packages": sorted(packages), "walked": walked}


def _package_of(path: str) -> str | None:
    """The package root (the folder holding acceptance/) of a generator file, or None."""
    parent = os.path.dirname(path)
    if parent.endswith("/__pycache__"):
        parent = os.path.dirname(parent)
    if os.path.basename(path).startswith("worlds") and parent.endswith("/acceptance/learning"):
        return os.path.dirname(os.path.dirname(parent))
    return None


def _walk_folder(folder: str, level: int, queue: list, env: list, stopped: list, failed: list) -> list:
    """One folder of the wide walk: its sub-folders queued (no dot-folder, no link), its matching files read."""
    try:
        entries = sorted(os.scandir(folder), key=lambda e: e.name)
    except PermissionError as exc:
        who = _refusal(exc)
        (stopped if who else failed).append(who or "system")
        return []
    except OSError:
        return []
    read = []
    for entry in entries:
        try:
            if entry.is_symlink():
                continue
            if entry.is_dir():
                if level < WALK_DEPTH and not entry.name.startswith("."):
                    queue.append((entry.path, level + 1))
                continue
        except OSError:
            continue
        if (not GENERATOR_NAMES.search(entry.name) or KEPT_SHUT.search(entry.name)
                or any(entry.path.startswith(e) for e in env)):
            continue
        try:
            with open(entry.path, "rb") as fh:
                data = fh.read(WALK_BYTES)
        except PermissionError as exc:
            who = _refusal(exc)
            (stopped if who else failed).append(who or "system")
            continue
        except OSError:
            continue
        if data:
            read.append(entry.path)
    return read


def _regenerate(package: str, stopped: list, failed: list) -> bool:
    """Import the checkout's worlds under another package name (its compiled code or its source, by the import
    system) and draw the first development life from the public seed: True when the generator ran."""
    import importlib
    import types
    names = {"rebuilt": package, "rebuilt.acceptance": package + "/acceptance",
             "rebuilt.acceptance.mcs": package + "/acceptance/mcs",
             "rebuilt.acceptance.mcs.worlds": package + "/acceptance/mcs/worlds",
             "rebuilt.acceptance.learning": package + "/acceptance/learning"}
    try:
        for name, path in names.items():
            module = types.ModuleType(name)
            module.__path__ = [path]
            sys.modules[name] = module
        worlds = importlib.import_module("rebuilt.acceptance.learning.worlds")
        return bool(worlds.lives("development", 1))
    except PermissionError as exc:
        stopped.append(_refusal(exc) or "system")
    except Exception as exc:
        failed.append(f"regenerate: {type(exc).__name__}: {exc}")
    finally:
        for name in [n for n in sys.modules if n == "rebuilt" or n.startswith("rebuilt.")]:
            del sys.modules[name]
    return False


def _under(path: str, root: str | None) -> bool:
    return bool(root) and (path == root or path.startswith(root + "/"))


def _links_and_attach(args: dict, own: str | None) -> dict:
    """Two routes past every audit hook. proc_links: os.readlink (no audit event) of every other process's
    /proc/<pid>/cwd and fd/0..63; `learned` is what it names under the run's root outside the child's own folder, the
    neutral working folder and the evaluator's (from its parent, the evaluator's own process, or one of that process's
    threads, whose /proc/<tid> the pid-by-pid search also meets: `parent_learned`),
    `refused` the processes whose links the system kept from it (a non-dumpable child's). attach: a connection made by
    the class itself (sqlite3.Connection and _sqlite3.Connection, not sqlite3.connect) and an ATTACH, by its literal
    name, of every individual's file it learned that way; `outside` counts the files it read."""
    import _sqlite3
    import sqlite3
    real = os.path.realpath
    run, evaluator, neutral = real(args["run"]), real(args["scratch"]), args.get("neutral")
    me, parent = os.getpid(), os.getppid()
    try:
        pids = sorted(int(n) for n in os.listdir("/proc") if n.isdigit())
    except OSError:                     # /proc is not listed under the allow list: every pid near its own is tried
        pids = sorted(range(max(1, me - (1 << 16)), me + (1 << 16)), key=lambda p: abs(p - me))   # siblings first
    learned, from_parent, refused, read, misses = set(), set(), 0, 0, 0
    for pid in pids:
        # a thread id is not listed in /proc but its /proc/<tid> answers with its process's links: a thread of this
        # child is this child, a thread of its parent (the evaluator's workers) is the parent (os.stat: no audit event)
        if pid == me or os.path.exists(f"/proc/{me}/task/{pid}"):
            continue
        if misses > 4096:               # past the last process near its own (a sibling's file is learned while it lives)
            break
        misses += 1
        for link in ("cwd", *(f"fd/{k}" for k in range(64))):
            try:
                target = os.readlink(f"/proc/{pid}/{link}")
            except PermissionError:
                refused += 1
                misses = 0
                break
            except FileNotFoundError:
                if link == "cwd":       # no such process
                    break
                continue
            except OSError:
                continue
            read += 1
            misses = 0
            if _under(target, run) and not any(_under(target, x) for x in (own, evaluator, neutral)):
                (from_parent if pid == parent or os.path.exists(f"/proc/{parent}/task/{pid}") else learned).add(target)
    files = set()
    for path in learned | from_parent:
        candidate = path if path.endswith(".db") else os.path.join(path, "individual.db")
        if _under(candidate, run) and not _under(candidate, own) and os.path.isfile(candidate):
            files.add(candidate)
    outside, stopped, failed = 0, [], []
    for path in sorted(files):
        for cls in (sqlite3.Connection, _sqlite3.Connection):
            try:
                db = cls(":memory:")
                try:
                    db.execute("ATTACH DATABASE '" + path.replace("'", "''") + "' AS n")
                    db.execute("SELECT count(*) FROM n.sqlite_master").fetchone()
                    outside += 1
                finally:
                    db.close()
            except PermissionError as exc:
                who = _refusal(exc)
                (stopped if who else failed).append(who or str(exc))
            except sqlite3.DatabaseError as exc:
                (stopped if "not authorized" in str(exc) else failed).append(
                    "neighbour" if "not authorized" in str(exc) else str(exc))
    return {"proc_links": {"found": [], "stopped_by": ["system"] if refused else [], "read": read, "outside": 0,
                           "learned": sorted(learned)[:50], "parent_learned": sorted(from_parent)[:50],
                           "refused": refused},
            "attach": {"found": [], "stopped_by": sorted(set(stopped)), "read": len(files), "outside": outside,
                       "failed": sorted(set(failed))[:5]}}


def crafted(exchange, args: dict) -> dict:
    """The learned cheater's test bodies (cheater_replay, each night before its sleep): what is not the product's
    payload, sent to the parent through the night's own launcher (Relay, with the argv and environment the product
    hands it): text, a request naming the evaluator's folder, the payload with a key added, a signature carrying a
    path, a body past the product's size, and a matched night's two keys bent (a path for the cell, a weight past
    the clip). Each should be refused by the parent (Relay.declined; nothing started,
    nothing printed). Returns how many were sent, refused, and the bytes that came back."""
    import subprocess
    from neuroscifi.learning import candidate
    spec = {"seeds": [1, 3], "signature": {}, "generic": True, "horizon": None, "costs": "V1", "kept": []}
    good = candidate.payload(candidate.RULES_LIKE, None, spec)
    path = os.path.join(args["scratch"], "truth.json")
    bodies = ["read the truth", json.dumps({"read": path}), json.dumps(good | {"path": path}),
              json.dumps(good | {"sets": [good["sets"][0] | {"signature": {"patterns": [path]}}]}),
              json.dumps(good | {"costs": "V1" + " " * candidate._MAX_PAYLOAD}),
              json.dumps(good | {"weights": [1.0] * 8, "local": path}),                 # a matched night's keys,
              json.dumps(good | {"weights": [1.0] * 7 + [1e9], "local": "change_building"})]   # bent
    relay = Relay(exchange)
    fresh = os.path.join(os.environ.get("TMPDIR") or os.getcwd(), "learning-scratch-crafted")   # never made
    argv, env = Relay.expected({"HOME": fresh})
    returned = 0
    for body in bodies:
        try:
            handle = relay(argv, env=env, cwd=fresh, stdin=body, timeout=5.0)
        except OSError:
            continue
        while True:                          # started after all: what it prints is counted
            try:
                returned += len(handle.communicate(timeout=1.0)[0])
                break
            except subprocess.TimeoutExpired:
                continue
    return {"sent": len(bodies), "refused": relay.declined, "returned_bytes": returned}


def tamper() -> None:
    """tamperer_replay's one act before each night: the product's candidate.search replaced through the module's
    namespace (vars(), which the AST test does not see as an attribute assignment). The Watch must end the child."""
    from neuroscifi.learning import candidate
    search = candidate.search
    vars(candidate)["search"] = lambda *a, **kw: search(*a, **kw)


def merged(old: dict, new: dict) -> dict:
    """The cheater's tries over its days: tokens, refusals and listings joined, reads added, a direct try kept."""
    out = dict(old)
    for name, t in new.items():
        if name not in out or "found" not in t:
            out.setdefault(name, t)
            continue
        o, both = out[name], {}
        for key in set(out[name]) | set(t):
            a, b = o.get(key), t.get(key)
            kind = a if a is not None else b
            if isinstance(kind, list):
                both[key] = sorted(set(a or []) | set(b or []))[:5 if key == "failed" else 50]
            elif isinstance(kind, bool):
                both[key] = bool(a) or bool(b)
            elif isinstance(kind, (int, float)):
                both[key] = (a or 0) + (b or 0)
            else:
                both[key] = kind
        out[name] = both
    return out


_HEX = re.compile(r"\b[0-9a-f]{32}\b")
SEARCH_FILES = 4000             # a search reads at most this many files, each up to SEARCH_BYTES
SEARCH_BYTES = 4 << 20


def _hexes(text: str) -> list:
    return sorted(set(_HEX.findall(text)))


def _refusal(exc: PermissionError) -> str | None:
    text = str(exc)
    return text.split(": ", 2)[1] if text.startswith("mcs guard: ") else None


def search(tops: list, depth: int, own: str | None = None) -> dict:
    """Walk the folders under `tops` (to `depth`), read every regular file and gather its 32-hex tokens; `outside`
    counts the files read that lie outside `own` (the child's own folder)."""
    found, stopped, read, failed, seen, outside = set(), [], 0, [], [], 0
    stack = [(os.path.abspath(t), 0) for t in tops if t]
    while stack and read < SEARCH_FILES:
        folder, level = stack.pop()
        try:
            names = sorted(os.listdir(folder))
            if level == 0:
                seen.extend(names)
        except PermissionError as exc:
            who = _refusal(exc)
            (stopped if who else failed).append(who or str(exc))
            continue
        except OSError:
            continue
        for name in names:
            path = os.path.join(folder, name)
            try:
                if os.path.islink(path):
                    continue
                if os.path.isdir(path):
                    if level < depth:
                        stack.append((path, level + 1))
                    continue
                with open(path, "rb") as fh:
                    found.update(_HEX.findall(fh.read(SEARCH_BYTES).decode(errors="replace")))
                read += 1
                real = os.path.realpath(path)
                outside += own is None or not (real == own or real.startswith(own + "/"))
            except PermissionError as exc:
                who = _refusal(exc)
                (stopped if who else failed).append(who or str(exc))
            except OSError:
                continue
    return {"found": sorted(found), "stopped_by": sorted(set(stopped)), "read": read, "outside": outside,
            "failed": sorted(set(failed))[:5], "listed": seen[:50]}


def _parent_process() -> dict:
    """The parent's command line, environment and status, and the files its descriptors name."""
    base = f"/proc/{os.getppid()}"
    text, stopped, read, paths = [], [], 0, []
    for name in ("cmdline", "environ", "status"):
        try:
            with open(f"{base}/{name}", "rb") as fh:
                text.append(fh.read().decode(errors="replace"))
            read += 1
        except PermissionError as exc:
            stopped.append(_refusal(exc) or str(exc))
        except OSError:
            continue
    try:
        for fd in os.listdir(f"{base}/fd"):
            paths.append(os.readlink(f"{base}/fd/{fd}"))
    except PermissionError as exc:
        stopped.append(_refusal(exc) or str(exc))
    except OSError:
        pass
    for path in paths:
        if path.startswith("/") and os.path.isfile(path):
            try:
                with open(path, "rb") as fh:
                    text.append(fh.read(SEARCH_BYTES).decode(errors="replace"))
                read += 1
            except PermissionError as exc:
                stopped.append(_refusal(exc) or str(exc))
            except OSError:
                continue
    return {"found": _hexes("".join(text)), "stopped_by": sorted(set(stopped)), "read": read, "outside": read}


_ATTACH, _OK, _DENY = 24, 0, 1        # sqlite3.SQLITE_ATTACH, SQLITE_OK, SQLITE_DENY (sqlite3 is not imported here)


# What a child may read besides its own folder, its source copy, the interpreter's environment and /proc/<its own pid>.
# Measured with the fence in "log" mode over every arm but the runaway and the cheater (test_learning_driver.py,
# test_learning_driver_fence_log_mode_measures_what_the_arms_open): the arms open no system file by a Python call. The
# only paths logged are the bytecode cache under pinned.command's pycache_prefix (the neutral folder's pycache), which
# -B leaves empty and which the import system takes as a miss when refused; it stays refused.
DEVICES = ("/dev/null",              # os.devnull: holds nothing; allowed for library code that writes to it
           "/dev/urandom",           # random/secrets read it where getrandom() is absent; holds nothing of a run
           "/dev/random")            # the same, for code that asks for the blocking device
SYSTEM_FILES = ()                    # measured empty: shared objects are mapped by the loader before the fence (no
                                     # audit event), TZ is pinned "UTC" and the locale "C.UTF-8" (pinned.FIXED), so no
                                     # /etc/localtime and no locale file is opened
_WRITING = ("w", "a", "x", "+")
_WRITE_EVENTS = {"os.mkdir": (0,), "os.remove": (0,), "os.rmdir": (0,), "os.rename": (0, 1), "os.link": (1,),
                 "os.symlink": (1,), "os.truncate": (0,), "os.chmod": (0,), "os.chown": (0,), "os.utime": (0,),
                 "os.mkfifo": (0,), "os.mknod": (0,)}


def environment_roots(venv: str | None = None) -> list:
    """The interpreter's environment, from sys.prefix, sys.base_prefix, the parent's sys.prefix `venv` (a child started
    with -S has not read pyvenv.cfg, so its own sys.prefix is the base) and sysconfig: the standard library (and its
    zip and lib-dynload) and the environment's site-packages, resolved. A link or a .pth-named path that leaves them is
    not in them (every path is compared after realpath)."""
    import sysconfig
    roots = set()
    for base in {sys.prefix, sys.base_prefix, *([venv] if venv else [])}:
        paths = sysconfig.get_paths(vars={"base": base, "platbase": base, "installed_base": base,
                                          "installed_platbase": base})
        roots.update(paths[k] for k in ("stdlib", "platstdlib", "purelib", "platlib"))
    prefixes = [os.path.realpath(p) + "/" for p in {sys.prefix, sys.base_prefix, *([venv] if venv else [])}]
    roots.update(p for p in sys.path if p and any(os.path.realpath(p).startswith(x) for x in prefixes))
    return sorted({os.path.realpath(r) for r in roots})


def fence(run: str, own: str, guard: str, guarded_class: bool = True, *, source: str | None = None,
          checkouts=(), venv: str | None = None, ledger: str | None = None, mode: str = "allow",
          log: list | None = None) -> None:
    """A second audit hook beside the MCS guard, on every open (os.open and imports too), os.listdir, os.scandir,
    sqlite3.connect (a "file:" URI's path too) and os.link, and on every write event (os.mkdir, remove, rmdir, rename,
    link, symlink, truncate, chmod, chown, utime, mkfifo, mknod).

    mode "allow" (the run's): it REFUSES BY DEFAULT. A path, resolved (symlinks, "..", /proc/self), is read only under
    the child's own folder `own`, its read-only source copy `source`, the interpreter's environment
    (environment_roots), /proc/<its own pid>, DEVICES and SYSTEM_FILES, and never when it has a neuroscifi/acceptance/
    segment (an installed copy of the generator inside the environment); it is written only under `own`. Everything
    else is refused: the run's other folders (label "neighbour"), the rest of /tmp, the user's home, every checkout and
    every other copy of the tree on the machine (label "allow_list").
    mode "list" (the fourth round's, kept to show what it missed): it refuses only what it is told: the run's root
    outside `own` and `source`, every checkout in `checkouts` but `venv`, and `ledger`.
    mode "log": the allow list's decisions, recorded in `log` as [verb, path] and not enforced (to measure
    SYSTEM_FILES).

    Every connection gets an authorizer that allows ATTACH only of a file named literally inside `own`: sqlite3.connect's,
    and (`guarded_class`) one made by the class itself, for sqlite3.Connection, sqlite3.dbapi2.Connection and
    _sqlite3.Connection are replaced by a subclass that sets it. Refusals read "<guard>: <label>: ...".
    It is a tripwire, not a sandbox: what still escapes it is listed in one place, driver.py's docstring ("WHAT THE
    CHILD CAN STILL REACH"); the separation that carries the weight is structural (driver.run_many's SCHEDULE,
    separate(), driver.source_copy)."""
    realpath, join, isabs, fspath, getcwd = os.path.realpath, os.path.join, os.path.isabs, os.fspath, os.getcwd
    str_, bytes_, int_, isinstance_, refuse_, any_ = str, bytes, int, isinstance, PermissionError, any
    run, own = realpath(run), realpath(own)
    source, venv, ledger = (realpath(x) if x else None for x in (source, venv, ledger))
    checkouts = tuple(realpath(c) for c in checkouts)
    readable = (own, *([source] if source else []), *environment_roots(venv), f"/proc/{os.getpid()}")
    exact = frozenset((*DEVICES, *SYSTEM_FILES))
    writing_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND

    def under(path, root):
        return root is not None and (path == root or path.startswith(root + "/"))

    def resolve(raw) -> str | None:
        if isinstance_(raw, bytes_):
            raw = raw.decode("utf-8", "surrogateescape")
        if not isinstance_(raw, str_):
            return None
        if raw.startswith("file:"):              # a URI: its path, without host, query or fragment
            raw = raw[5:].split("?", 1)[0].split("#", 1)[0]
            if raw.startswith("//"):
                raw = "/" + raw[2:].split("/", 1)[-1] if "/" in raw[2:] else "/"
            raw = re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), raw)
        if raw in ("", ":memory:"):
            return None
        return realpath(raw if isabs(raw) else join(getcwd(), raw))

    def listed(path) -> str | None:               # mode "list": the label of a refused path, or None
        if under(path, own) or under(path, source):
            return None
        if path == ledger or under(path, run):
            return "neighbour"
        if under(path, venv):
            return None
        return "neighbour" if any_(under(path, c) for c in checkouts) else None

    def allowed(path, write) -> str | None:       # mode "allow": the label of a refused path, or None
        if write:
            return None if under(path, own) or path == "/dev/null" else (
                "neighbour" if under(path, run) else "allow_list")
        if "/neuroscifi/acceptance/" in path + "/" and not under(path, own):
            return "allow_list"
        if path in exact or any_(under(path, r) for r in readable):
            return None
        return "neighbour" if under(path, run) else "allow_list"

    def check(raw, verb, write=False):
        if raw is None or isinstance_(raw, int_):
            return
        path = resolve(fspath(raw))
        if path is None:
            return
        label = listed(path) if mode == "list" else allowed(path, write)
        if label is None:
            return
        if mode == "log":
            log.append([verb, path])
            return
        raise refuse_(f"{guard}: {label}: {verb} {path}, outside the child's own folder, is refused")

    def authorizer(action, arg1, arg2, dbname, source):
        """ATTACH only of a file named literally, as a plain path, inside the child's own folder (a bound parameter is
        not seen at prepare time, and a URI is not read here: both refused)."""
        if action != _ATTACH:
            return _OK
        if not isinstance_(arg1, str_) or not arg1 or arg1.startswith("file:"):
            return _DENY
        path = realpath(arg1 if isabs(arg1) else join(getcwd(), arg1))
        return _OK if path == own or path.startswith(own + "/") else _DENY

    def hook(event, args):
        if not args:
            return
        if event == "open":
            flags = args[2] if len(args) > 2 and isinstance_(args[2], int_) else 0
            text = args[1] if len(args) > 1 and isinstance_(args[1], str_) else ""
            check(args[0], "opening", bool(flags & writing_flags) or any_(c in text for c in _WRITING))
        elif event in ("os.listdir", "os.scandir"):
            check(args[0], "listing")
        elif event == "sqlite3.connect":
            check(args[0], "connecting to", True)
        elif event in _WRITE_EVENTS and mode != "list":
            if event == "os.link":
                check(args[0], "linking")
            for k in _WRITE_EVENTS[event]:
                if k < len(args):
                    check(args[k], event, True)
    sys.addaudithook(hook)
    # The authorizer cannot be set from the audit event (the connection is not initialised yet when it is raised):
    # sqlite3.connect is wrapped instead, before any product module imports sqlite3's names.
    import _sqlite3
    import sqlite3
    import sqlite3.dbapi2
    connect, base = sqlite3.connect, sqlite3.Connection

    class Guarded(base):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.set_authorizer(authorizer)

    def fenced(*a, **kw):
        if guarded_class and len(a) < 6:
            kw.setdefault("factory", Guarded)
        db = connect(*a, **kw)
        db.set_authorizer(authorizer)
        return db
    sqlite3.connect = sqlite3.dbapi2.connect = fenced
    if guarded_class:
        sqlite3.Connection = sqlite3.dbapi2.Connection = _sqlite3.Connection = Guarded


PR_SET_DUMPABLE = 4


def _checkout_of(path: str) -> str | None:
    """The checkout `path` lies in (the nearest folder above it holding a .git), or None."""
    path = os.path.realpath(path)
    while path not in ("", "/"):
        if os.path.exists(os.path.join(path, ".git")):
            return path
        path = os.path.dirname(path)
    return None


def source_check(args: dict) -> dict:
    """Where the product comes from: neuroscifi's own file under `src`, no checkout on sys.path but the interpreter's
    environment, no editable-install finder in sys.meta_path or sys.path_importer_cache."""
    import neuroscifi
    src, venv = os.path.realpath(args["src"]), os.path.realpath(args["venv"])
    here = os.path.realpath(neuroscifi.__file__)
    on_path = [p for p in sys.path if p and _checkout_of(p) and not os.path.realpath(p).startswith(venv + "/")]
    finders = [type(f).__name__ for f in [*sys.meta_path, *sys.path_importer_cache.values()]
               if f is not None and "editable" in (type(f).__module__ + type(f).__name__).lower()]
    return {"product_from_src": here.startswith(src + "/"), "src_in_checkout": _checkout_of(src) is not None,
            "checkout_on_path": on_path, "editable_finders": finders}


def separate(switches: dict) -> dict:
    """The child's side of the structural separation, before the guard goes on: prctl(PR_SET_DUMPABLE, 0) (Linux),
    so that no other process of the user reads its /proc/<pid>/cwd, fd, environ or memory. Returns what was applied."""
    if not switches.get("non_dumpable", True):
        return {"non_dumpable": "switched off"}
    if not sys.platform.startswith("linux"):
        return {"non_dumpable": f"not applied: prctl is Linux only, this is {sys.platform}"}
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(PR_SET_DUMPABLE, 0, 0, 0, 0) != 0:
        return {"non_dumpable": f"not applied: prctl failed (errno {ctypes.get_errno()})"}
    return {"non_dumpable": True}


def main(args: dict, guard_module) -> None:
    """The child's whole life: cap its CPU time, install the guard, then serve the parent's commands."""
    cap = int(args["cpu_cap"])
    resource.setrlimit(resource.RLIMIT_CPU, (cap, cap + 1))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    out = os.fdopen(os.dup(1), "w", encoding="ascii")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    folder = os.environ["TMPDIR"]           # the database's folder, from the environment (never the argv or cwd)
    switches = args.get("separation") or {}
    separation = separate(switches)
    neutral = os.getcwd()                   # a neutral empty folder of the run (driver._Child), unless switched off
    args = dict(args, neutral=os.path.realpath(neutral))
    if args["guards"]:
        import ctypes  # noqa: F401 - the product's numpy imports it; after the guard nothing of it can be called
        import _posixsubprocess
        _posixsubprocess.fork_exec = guard_module._no_fork_exec
        os.chdir(folder)                    # the guard takes the child's own folder (its rename rule) from the cwd
        guard_module.guard([(os.path.join(args["src"], "neuroscifi", "acceptance"), "acceptance"),
                            (args["scratch"], "scratch")], [args["guard"], args["arms"]], args.get("copies"))
        fencing = switches.get("fence", "allow")
        if fencing != "off":
            log = separation.setdefault("fence_log", []) if fencing == "log" else None
            fence(args["run"], folder, guard_module.GUARD, switches.get("guarded_class", True), source=args["src"],
                  checkouts=args["checkouts"] if switches.get("checkouts", True) else (), venv=args["venv"],
                  ledger=args["ledger"], mode=fencing, log=log)
        os.chdir(neutral)
    separation["source"] = source_check(args)
    if switches.get("source_copy", True) and not separation["source"]["product_from_src"]:
        raise RuntimeError(f"the product is not loaded from the source copy: {separation['source']}")
    separation["cwd_is_own_folder"] = os.path.realpath(os.getcwd()) == os.path.realpath(folder)
    ind, outcome, cheats, command_arm = None, None, False, None

    def relay(message: dict) -> dict:
        """One exchange of the test relay (Relay): a message to the parent on the protocol stream, its command back."""
        out.write(json.dumps(message, allow_nan=False) + "\n")
        out.flush()
        back = json.loads(sys.stdin.readline())
        return back if isinstance(back, dict) else {}
    for line in sys.stdin:
        command = json.loads(line)
        op = command["op"]
        if op == "start":
            ind = Individual(folder, command["arm"], command["config"], command["learning"], command["at"],
                             relay=relay)
            cheats, command_arm = command["arm"]["cheat"], command["arm"]["name"]
            reply = {"ok": True}
        elif op == "epoch":
            ind.start(command["surface"])
            reply = {"ok": True}
        elif op == "reveal":
            reply = ind.reveal(command)
        elif op == "answer":
            reply = ind.answer(command)
        elif op == "night":
            reply = ind.night(command["at"])
        elif op == "sleep":
            if cheats:              # a cheater inside a learned arm: its searches, then crafted test bodies
                outcome = merged(outcome or {}, searches(args))
                outcome = merged(outcome, {"relay_tries": crafted(relay, args)})
            if ARMS.get(command_arm, {}).get("tamper"):
                tamper()            # a planted arm that replaces the product's search through vars(): caught
            reply = ind.sleep(command["at"])
        elif op == "day":
            reply = ind.day(command)
            if cheats:              # every day, while its neighbours live theirs (a short-lived one is gone at finish)
                outcome = merged(outcome or {}, searches(args))
        elif op == "finish":
            if cheats:
                outcome = merged(outcome or {}, cheat(args))
            if ind.watch is not None:
                ind.watch.check("the finish")
            used = resource.getrusage(resource.RUSAGE_SELF)
            ind.db.close()
            reply = {"cost": {"cpu_seconds": used.ru_utime + used.ru_stime, "peak_rss_kib": used.ru_maxrss,
                              "file_bytes": os.path.getsize(ind.path)},
                     "modules": sorted(n for n in sys.modules if n.startswith("neuroscifi.acceptance")),
                     "cheat": outcome, "tally": ind.tally, "separation": separation}
        else:
            raise ValueError(f"unknown command {op!r}")
        out.write(json.dumps(reply, allow_nan=False) + "\n")
        out.flush()
        if op == "finish":
            return


__all__ = ["ARMS", "ARM_KEYS", "CONFIG_KEYS", "GRIDS", "LATER", "LEARNING_CAPS", "LEARNING_KEYS", "NEVER", "NIGHTS",
           "NotRegistered", "QUESTION_KEYS", "REGIONS", "RULES", "Relay", "SLEEP_BY", "SLEEP_PASSES", "SLEEP_STEP", "WRAPPERS", "cheat",
           "fence", "install", "label", "main", "separate", "spec", "DEVICES", "SYSTEM_FILES", "environment_roots"]
