"""The look tool of an MCS look (PREREGISTRATION 10 and 11, EVALUATION_PLAN 9.4 and 10.1, ARCHITECTURE 16.5).
Measurement only: no product module imports it (background.MEASUREMENT_ONLY lists neuroscifi.acceptance.mcs).

It runs after `seal complete`, on the look's open line (`look`), or on the freeze's public rehearsal seed into a
scratch ledger (`rehearse`, EVALUATION_PLAN 10 step 9). Both read n and every threshold from the thresholds file at
the freeze (thresholds.check: no argument for n). In this order, writing the ledger lines as it goes:

  1. Refusals, before anything is drawn (Refused, nothing written): an open line that is missing, altered,
     abandoned or not completed; a completing line that is altered or whose seed or round is not the lines'
     (seal.seed_of); a look that already has a valid, void or result line (a look is never repeated); another numpy
     than the open line's, a tree that is not exactly the freeze, a generator or preregistration that is not the
     line's (seal's own checks); a look more than ABANDON_AFTER past its round (it is abandoned and counts as
     "unsupported"); every refusal that depends only on the freeze and the ledger, which is admit(), the one
     function `seal open` runs too, so that nothing `seal open` accepted is refused here for a cause it could know
     (the review's HIGH 2); an open line whose pinned thresholds or confirmation file is not the freeze's; an
     expected condition with no margin in the file; an output path inside the checkout or already there; a harness
     that is not as described below.
  2. The draw: every family at the file's sizes, each instance drawn by the committed generator from the look's
     domain. An instance whose 14- or 30-cycle draw is not the prefix of its 100-cycle draw voids the look (control
     "prefix"; no arm is run, nothing is replaced: Correction 27). The leak audit runs on the set (V10), at the Z of
     the look's thresholds entry (Correction 31).
  3. Every non-candidate arm (NON_CANDIDATE) and the control arms XP and XN (CONTROL_ARMS), twice per instance; the
     two runs must be identical ("repeat"). One failed attempt is allowed per arm and instance over both runs; a
     second voids the look ("rerun"); every failed attempt is listed (`reruns`). A run whose evidence digest is not
     the generator's ("digests", V9) or that imported a module that is not the freeze's ("imports") voids the look;
     nothing is replaced. A run that is not JSON (a NaN, an infinity, a value JSON cannot hold) is not an attempt
     that failed by chance: it voids the look with its own cause ("results"). At the first cause of a void no
     further arm runs.
  4. The harness's controls and P1's own conditions (its admissibility), decided by rule.decide before anything of
     the candidate is read. A control or a P1 condition whose margin is not the file's voids the look ("margins").
  5. A ledger line "valid" (written by rule.decide's on_valid, so before the candidate), or "void" with the failed
     controls.
  6. Only after "valid": the candidate, its ablations and the placebo-grid arm (CANDIDATE: M1, A1, A2, XG), once
     each per instance, then the harness's paired differences and its applied-revision counts and identity digests,
     from which this tool computes the gain conditions, `unchanged`, the exact condition ID and the spreads in one
     step (`computed`; Corrections 41 and 42), and the harness's other conditions. A run with another evidence
     digest, a module that is not the freeze's or a result that is not JSON, missing or malformed differences,
     counts or digests, a harness that gives a gain or ID itself, a condition whose margin is not the file's, or any
     other fault, is the candidate's ("unsupported" by the rule), never a void.
  7. rule.decide's verdict; the output file, with the spreads (the standard deviation of the per-instance paired
     differences on B-mixed against C1, C3, P2, W and P1, from which a second look's n is computed) and `figures`,
     the per-instance differences, applied revisions and identity digests, from which `seal verify` computes the
     gains, ID and the spreads again; the 7-day limit
     checked again (an abandon line written meanwhile ends the look: nothing more is written);
     the result line, or past the limit an abandon line that records the output's SHA-256 (Correction 28). A
     replication's result reads "supported" when the rule says supported, "void" when it says void, and
     NOT_REPLICATED otherwise (Correction 11); the rule itself has no such word.

The interface for the arms and the driver (a Harness; the later lane meets it without changing this file):

  run_arm(arm, world) -> mapping       runs one arm (a name of NON_CANDIDATE, CONTROL_ARMS or CANDIDATE) on one
                                       instance (draws.World) in its own temporary individual and returns what the
                                       evaluation needs, as JSON (no NaN, no infinity: a run that is not JSON counts as
                                       a failed attempt), with at least
                                         "evidence_digest": the SHA-256 of what the driver delivered, computed as
                                                            draws.evidence_digest computes it;
                                         "imports": {absolute path: SHA-256} of every `neuroscifi` module the arm's
                                                    process imported (Correction 17), taken from the child's
                                                    sys.modules as its LAST act, after all its computation, each
                                                    module's __file__ and the SHA-256 of that file's bytes;
                                         "isolation": the child's own report, pinned.REPORT evaluated in it, which
                                                    must equal pinned.isolation_expected() at the look's Python
                                                    (Correction 45), the arm's numpy_identity() included (pass
                                                    10c: the expression reads it; nothing else is asked of the
                                                    child).
                                       Each arm's child is started as pinned.command() and pinned.environment() build
                                       it (`python -I -B -S`, a fresh bytecode cache, the environment exactly
                                       pinned.ENVIRONMENT) and puts the frozen checkout's src/ first on its path. The
                                       tool checks the report: a non-candidate or control arm whose isolation is not
                                       the expected one voids the look ("isolation"); a candidate arm's, or an M1
                                       arm at a look importing a product module the open line does not pin, is the
                                       candidate's fault. What the tool cannot check, and so trusts, is in
                                       pinned's module docstring (Correction 46 A.5): the harness's own reports, and
                                       the mechanism not hiding a module. The M1 arm's imports at the rehearsal are part (b) of the pinned
                                       product files (pinned.reported).
                                       Deterministic: two calls give equal data. It may raise.
  controls(context, runs) -> {name: condition of kind "control"}   the controls of EVALUATION_PLAN 9.4 the harness
                                       computes (V1 to V9 and V11, V4 as V4-C1, V4-C3 and V4-headroom, and at a
                                       rehearsal V8-XC1 to V8-XC4; not this tool's own names: OWN_CONTROLS), from the
                                       arms run so far (no candidate arm). Margin 0, V4-headroom's fixed.headroom
                                       (thresholds.margin_for); another margin voids the look.
  admissibility(context, runs) -> {name: condition}   P1's own conditions against C1, exactly P1_ADMISSIBLE_IF, each
                                       with the file's margin.
  conditions(context, runs) -> {name: condition}      every condition of `expected` but the gains, each with the
                                       file's margin (thresholds.margin_for); called only after the valid line, with
                                       every arm's runs.
  identity(context, runs) -> {"applied_revisions": {instance id: n}, "identity": {"M1": {instance id: digest},
                                       "C1": {instance id: digest}}}   REQUIRED (PREREGISTRATION 7 and 9, Correction 42):
                                       for every instance of every family, the number of revisions M1 applied,
                                       counted by the harness from the instance's revision rows (never reported by
                                       the arm; a revision applied and rolled back was applied), and the identity
                                       digest of M1 and of C1 (the SHA-256 of the canonical JSON of section 7's five
                                       items, numbers as the exact bits of their doubles, computed in the parent
                                       process with the same code for every arm). From them this tool computes
                                       `unchanged` (the share of B-mixed instances with no applied revision) and ID
                                       (identity_count). Missing or malformed figures after the valid line are the
                                       candidate's fault; a harness that gives ID itself is too.
  differences(context, runs) -> {comparator: {instance id: difference}}   REQUIRED (PREREGISTRATION 8, Correction 41):
                                       for C1, C3, P2, W and P1 (P1's whether or not it is admissible), the paired
                                       difference on every B-mixed instance, the comparator's excess log loss minus
                                       M1's (PREREGISTRATION 3). From them the tool computes, in one step, each gain
                                       condition G-C1 ... G-P1 (GAINS: estimate, bounds at the look's level with the
                                       look's bootstrap seed, `unchanged` against C1) and its spread, written in the
                                       output file. Missing or malformed differences after the valid line are the
                                       candidate's fault ("unsupported"); a harness that gives a gain condition itself
                                       is too.
  expected                             the preregistered conditions, as rule.decide takes them, with the gains named
                                       as GAINS and ID as "zero_tolerance"; recorded in the valid line. The comparators and their roles are
                                       COMPARATORS, fixed here.
  describe(context, runs, verdict) -> mapping   optional: descriptive results (H-S, the cost of governance, ...),
                                       stored in the output file; a failure or a non-JSON answer is recorded, never
                                       costs the result.

A condition is rule.py's {estimate, lower, upper, margin, direction, kind}, in memory or in its JSON form
(rule.encode): never NaN where a number is required. Only a rate condition (gain, non-inferiority, budget) with both
bounds infinite (or null) has no bound and may carry a NaN or null estimate; a zero-tolerance condition or a control
whose estimate is not a finite number is malformed: before the valid line that voids the look, after it it is the
candidate's fault. Lines and the output file are written in the JSON form only (no NaN, no infinity: seal.canonical
refuses them).

What the harness is given is never what the tool checks against (the review's MEDIUM): `context` is a Context whose
`thresholds` is a deep, read-only copy (MappingProxyType, tuples) of the file the tool keeps privately, and whose
`worlds` ({instance id "<family>/<index>": World} in drawn order) is the harness's own deep copy of the set, the one
run_arm receives too; the tool's digests, set digest and margins are taken from its own copies. Its other fields: the
look, the open line's digest (None in a rehearsal), the mechanism, alpha (the level of the gains, two-sided: a gain
bound at two-sided a is a one-sided bound at a / 2), whether it is a replication, whether it is a rehearsal (the
cheater arms XC1 to XC4 run at the rehearsal only), and the bootstrap seed (stats.bootstrap_seed of the look's
seed). `runs` is {arm: {instance id: what run_arm returned}}.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
import copy
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import resource
import sys
import time
from types import MappingProxyType

import numpy as np

from . import confirmation, pinned, rule, seal, stats, thresholds
from .worlds import draws, leak_audit
from .worlds.streams import REHEARSAL_RANDOMNESS, REHEARSAL_SUFFIX, Domain

REPO = seal.REPO
NON_CANDIDATE = ("C1", "C3", "P1", "P2", "W", "O", "H")       # EVALUATION_PLAN 9.4 step 3
CONTROL_ARMS = ("XP", "XN")                                    # PREREGISTRATION 10, Correction 10: before `valid`
CANDIDATE = ("M1", "A1", "A2", "XG")                           # EVALUATION_PLAN 9.4 step 6; XG: Correction 10
P1_ADMISSIBLE_IF = ("FA", "DD", "REC", "Q", "CW", "R1", "SP", "MC", "HOM", "T", "MIS", "FAMH")   # PREREGISTRATION 4
COMPARATORS = {"C1": {"role": "harm"}, "C3": {"role": "gating"}, "P2": {"role": "gating"},      # PREREGISTRATION 2, 4
               "W": {"role": "gating"}, "P1": {"role": "gating", "admissible_if": P1_ADMISSIBLE_IF},
               "A1": {"role": "ablation"}}                                                        # Correction 3
# The gain conditions, which this tool computes itself from the harness's paired differences (PREREGISTRATION 8,
# Correction 41; the names are Correction 40's): the gain against each comparator of H-M1 (PREREGISTRATION 2, 4).
GAINS = {"G-C1": "C1", "G-C3": "C3", "G-P2": "P2", "G-W": "W", "G-P1": "P1"}
IDENTITY = "ID"            # PREREGISTRATION 7 and 9, Correction 42: the exact condition this tool computes itself
IDENTITY_ARMS = ("M1", "C1")           # Correction 42: the identity digests ID compares
# PREREGISTRATION 10; Plan 9.4. "results": an arm whose result is not JSON (a NaN, an infinity, a value JSON cannot
# hold) has not failed an attempt by chance: the same input gives the same result, so it is not a rerun; it voids the
# look with its own cause (the review's LOW; the documents name no control for it, see the lane's report).
# "isolation": an arm that did not start in the isolated mode of Correction 45 (pinned.isolation_expected) voids the
# look before the valid line (the documents name no control for it; this lane's reading); since pass 10c its report
# carries the arm's numpy (pinned.REPORT), so an arm that loaded another numpy than the tool's fails it too.
# "tool_imports" (pass 10c): a product module outside TOOL_PRODUCT first loaded into the tool's own process during the
# run (the tool, or the harness's callbacks that run in it): the product runs only in the arms' children. Before the
# valid line it voids the look; at the end of the run (after the candidate) it is the candidate's fault, as every
# failure after the valid line is. Modules already loaded when the run began are not counted: the process that
# calls the tool (a test session, a harness script) may hold others, which this control does not judge.
# "registered" (pass 10d, E-23): a control of REGISTERED_CONTROLS (and at a rehearsal REHEARSAL_CONTROLS) that the
# harness declared but did not return voids the look; one it does not declare refuses the look before anything runs.
# Since pass 10e any control the harness declares (control_names) beyond those is owed the same way (the rehearsal's
# V8-XC1 to XC4 only at a rehearsal).
# "cpu" (Q32): a run of a non-candidate or control arm whose child processes spent more CPU time than the thresholds
# file's caps.cpu_seconds is a failed attempt (rerun once, then "rerun" voids), as a run the harness ended is.
OWN_CONTROLS = ("prefix", "repeat", "rerun", "digests", "imports", "results", "isolation", "tool_imports", "margins",
                "registered", "V10")
# The controls of EVALUATION_PLAN 9.4 (its table, the one registered list; PREREGISTRATION, Correction 40 for V4's three
# names and the cheater arms) that the harness computes before the valid line: every one is required (E-23). Not here:
# V6, which in a look is the condition PG after the valid line and at a rehearsal is PG at 0 (seal.rehearsal_record),
# so the harness's expected conditions must hold PG (PLACEBO); and V10, the leak audit, which is this tool's own.
REGISTERED_CONTROLS = ("V1", "V2", "V3", "V4-C1", "V4-C3", "V4-headroom", "V5", "V7", "V8", "V9", "V11")
REHEARSAL_CONTROLS = seal.CHEATER_CONTROLS          # V8-XC1 to V8-XC4: at a rehearsal only (Correction 40)
PLACEBO = "PG"                                      # V6 (PREREGISTRATION, Correction 10)
# The registry is named through the module thresholds.py imports (the measurement package's one product import), not
# by a string: no module outside the registry names its path in a string (tests/mcs/test_boundaries.py, 6.4).
TOOL_PRODUCT = ("neuroscifi", "neuroscifi.mcs", "neuroscifi.mcs.contracts", thresholds.registry.__name__)


def _children_cpu() -> float:
    """CPU seconds, user plus system, of this process's terminated and reaped child processes (Q32)."""
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    return used.ru_utime + used.ru_stime


def _product_modules() -> set:
    """The product modules (`neuroscifi` and its modules outside neuroscifi.acceptance) in this process's sys.modules."""
    return {n for n in list(sys.modules) if n == "neuroscifi" or n.startswith("neuroscifi.")
            and not n.startswith("neuroscifi.acceptance")}
MODE = "propose"                       # PREREGISTRATION 1: the claim covers mode propose only
ABANDON_AFTER = 7 * 86_400             # PREREGISTRATION 7 (Beacon and seal) and 11: abandoned 7 days after the round
PREFIX_HORIZONS = (14, 30)             # PREREGISTRATION 7 (Horizon): 14 and 30 cycles are read from the same run
NOT_REPLICATED = "not_replicated"                 # PREREGISTRATION 9, Correction 11
REPLICATION_MAY_CHANGE = "docs/"                  # PREREGISTRATION 9, Correction 4; ARCHITECTURE 16.6
RULE_NAME = "src/neuroscifi/acceptance/mcs/rule.py"
HARNESS_NAME = "src/neuroscifi/acceptance/mcs"
PACKAGE_NAME = "src/neuroscifi"                   # the modules an arm reports it imported live here (Correction 17)
# The pinned product files are derived, never written (ARCHITECTURE 12.4 item 5; PREREGISTRATION, Correction 45 part
# B): pinned.loaded at the freeze, joined with what the M1 arm reported importing at the rehearsal (pinned.reported).
SCOPE_OF_CLAIM = ("synthetic belief-stream worlds of the committed generator, every range drawn inside the "
                  "meta-ranges of PREREGISTRATION 5 under the weights of ruling R-B, driven through the real modules "
                  "in mode propose")                # PREREGISTRATION 5.1 and 12
SOURCE = Path(__file__).resolve().parents[4]     # the checkout this code runs from

Refused = seal.Refused


@dataclass(frozen=True)
class Context:
    look: str
    opens: str | None
    mechanism: str
    alpha: float
    replication: bool
    rehearsal: bool
    bootstrap_seed: int
    thresholds: dict
    worlds: dict


@dataclass(frozen=True)
class Harness:
    run_arm: Callable
    controls: Callable
    admissibility: Callable
    conditions: Callable
    differences: Callable
    identity: Callable
    expected: Mapping
    describe: Callable | None = None
    control_names: tuple = ()          # the controls `controls` computes (pass 10d, E-23): REGISTERED_CONTROLS at least


# ---- small helpers ---------------------------------------------------------------------------------------------------

def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _count_control(count: int) -> dict:
    """A count that must be 0 (rule.py: a control of direction "lower", margin 0, passes when upper <= 0)."""
    return {"estimate": float(count), "lower": float(count), "upper": float(count), "margin": 0.0,
            "direction": "lower", "kind": "control"}


def _harness(harness) -> dict:
    """The harness checked; returns the expected conditions as {name: (kind, comparator)}."""
    if not isinstance(harness, Harness):
        raise Refused("the harness is a final.Harness (run_arm, controls, admissibility, conditions, differences, "
                      "identity, expected)")
    for name in ("run_arm", "controls", "admissibility", "conditions", "differences", "identity"):
        if not callable(getattr(harness, name)):
            raise Refused(f"the harness's {name} is not callable")
    if harness.describe is not None and not callable(harness.describe):
        raise Refused("the harness's describe is not callable")
    try:
        spec = rule._expected(harness.expected)
        rule._comparators(COMPARATORS, spec)
    except (ValueError, TypeError, AttributeError) as exc:
        raise Refused(f"the harness's expected conditions are not a preregistered set for these comparators: {exc}")
    if {n: against for n, (kind, against) in spec.items() if kind == "gain"} != GAINS:
        raise Refused(f"the harness's expected gains are not {', '.join(GAINS)}, each against its comparator: the tool "
                      "computes them from the paired differences (Correction 41)")
    if spec.get(IDENTITY) != ("zero_tolerance", None):
        raise Refused(f"the harness's expected conditions lack {IDENTITY}, the exact condition of Correction 42 "
                      "(zero tolerance, no comparator): the tool computes it from the identity digests")
    try:
        seal.canonical(dict(harness.expected))
    except (TypeError, ValueError):
        raise Refused("the harness's expected conditions are not JSON: they are written in the valid line") from None
    return spec


def _registered(harness: Harness, spec: dict, rehearsal: bool) -> None:
    """Refused unless the harness declares every registered control (REGISTERED_CONTROLS, and at a rehearsal
    REHEARSAL_CONTROLS) and expects PG, V6's condition (pass 10d, E-23: a harness built directly is checked here, not
    only by the harness's own assembly). That it returns what it declares is checked when it runs ("registered")."""
    names = harness.control_names
    if not isinstance(names, (tuple, list)) or not all(isinstance(n, str) for n in names):
        raise Refused("the harness's control_names is not a list of names")
    wanted = REGISTERED_CONTROLS + (REHEARSAL_CONTROLS if rehearsal else ())
    missing = [n for n in wanted if n not in names]
    if missing:
        raise Refused(f"the harness does not compute the registered control{'s' if len(missing) > 1 else ''} "
                      f"{', '.join(missing)} (EVALUATION_PLAN 9.4): a look or a rehearsal runs every registered "
                      "control, or the rule names, before the look, what replaces it")
    if spec.get(PLACEBO) != ("zero_tolerance", None):
        raise Refused(f"the harness's expected conditions lack {PLACEBO}, the placebo-grid condition that is control V6 "
                      "(zero tolerance, no comparator)")


def _output(out, repo: Path) -> Path:
    path = Path(out).resolve()
    if path.is_relative_to(repo) or path.is_relative_to(SOURCE):
        raise Refused(f"the output {out} is inside the checkout: write it outside and copy it in with the result")
    if path.exists() or not path.parent.is_dir():
        raise Refused(f"the output {out} already exists or its directory does not: a look writes a new file")
    return path


def _listing(repo: Path, commit: str, prefix: str) -> dict:
    """{path: SHA-256} of every .py file under `prefix` at the commit."""
    out = seal._git(repo, "ls-tree", "-r", "-z", "--name-only", commit, "--", prefix)
    if out.returncode != 0:
        raise Refused(f"git could not list {prefix} at {commit[:12]}")
    files = {}
    for rel in seal.names(out.stdout, f"{prefix} at {commit[:12]}"):
        if rel.endswith(".py"):
            files[rel] = _sha(seal._frozen(repo, commit, rel) or b"")
    return files


def running_differs(prefix: str, recorded: Mapping) -> list[str]:
    """The .py files under `prefix` in the checkout this code runs from that are not the recorded ones (changed,
    missing or extra): the code that draws and judges must be the freeze's."""
    here = {p.relative_to(SOURCE).as_posix() for p in (SOURCE / prefix).rglob("*.py")}
    wanted = {rel for rel in recorded if rel.endswith(".py")}
    return sorted(rel for rel in here | wanted
                  if rel not in here or rel not in wanted or _sha((SOURCE / rel).read_bytes()) != recorded[rel])


def pins_at(repo: Path, commit: str, thresholds_sha256: str, *, running: bool = True, product=None) -> dict:
    """The `pins` for a freeze: the product files (`product`, {path: SHA-256}; by default part (a) of Correction 45,
    pinned.loaded at the commit), the rule, the thresholds file and every file of the measurement package, hashed at
    the commit. Refused when one is not in the freeze, or (with `running`) when the measurement code running here is
    not the freeze's."""
    def sha(rel):
        data = seal._frozen(repo, commit, rel)
        if data is None:
            raise Refused(f"{rel} is not in the freeze commit {commit[:12]}: the freeze holds the mechanism and the rule "
                          "(PREREGISTRATION 11, item 1)")
        return _sha(data)
    harness = _listing(repo, commit, HARNESS_NAME)
    differ = running_differs(HARNESS_NAME, harness) if running else []
    if differ:
        raise Refused(f"the measurement code running here is not the freeze's ({', '.join(differ[:3])}): run the look "
                      "from the frozen checkout")
    files = dict(product) if product is not None else pinned.loaded(repo, commit)
    return {"product_sha256": files, "rule_sha256": sha(RULE_NAME), "thresholds_sha256": thresholds_sha256,
            "harness_sha256": harness}


def covers(result_pins, pins: Mapping) -> bool:
    """Whether a result line's pins are `pins` but for its product files, which hold every one of `pins`'s with the
    same hash (a rehearsal's and a replay's: part (a) joined with what its M1 arm reported, Correction 45)."""
    if not isinstance(result_pins, Mapping) or not isinstance(result_pins.get("product_sha256"), Mapping):
        return False
    rest = {k: v for k, v in result_pins.items() if k != "product_sha256"}
    return rest == {k: v for k, v in pins.items() if k != "product_sha256"} and all(
        result_pins["product_sha256"].get(k) == v for k, v in pins["product_sha256"].items())


def _margins_known(spec: dict, data: Mapping) -> None:
    """Every expected condition and every P1 condition has a margin in the file (thresholds.margin_for)."""
    for name, (kind, _) in spec.items():
        thresholds.margin_for(data, name, kind)
    for name in P1_ADMISSIBLE_IF:
        thresholds.margin_for(data, name, "zero_tolerance" if name == "FAMH" else "non_inferiority")


def _wrong_margins(found: Mapping, kinds: Mapping, data: Mapping) -> list[str]:
    """The conditions among `found` whose margin is not the file's (check 8); kinds: {name: kind}."""
    wrong = []
    for name, cond in found.items():
        if isinstance(cond, Mapping) and name in kinds:
            want = thresholds.margin_for(data, name, kinds[name])
            if want is not None and cond.get("margin") != want:
                wrong.append(f"{name} has margin {cond.get('margin')!r}, the file's is {want!r}")
    return wrong


def _closing(rows: list[dict], digest: str, events=("valid", "void", "result")) -> list[dict]:
    return [r for r in rows if r.get("event") in events and r.get("opens") == digest]


def safe(value):
    """`value` as JSON that a ledger line or the output file can hold (the review's HIGH 1): a NaN or an infinity
    becomes null and anything that is not JSON becomes its repr, so a harness's malformed figure is recorded, never a
    crash. Conditions go through encoded() first, which keeps their meaning."""
    if isinstance(value, Mapping):
        return {str(k): safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [safe(v) for v in value]
    if isinstance(value, bool) or value is None or isinstance(value, (str, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return repr(value)


def encoded(found) -> dict:
    """{name: condition} in rule.py's JSON form (rule.encode) where the condition is well formed, else safe()."""
    if not isinstance(found, Mapping):
        return safe(found)
    out = {}
    for name, cond in found.items():
        try:
            out[str(name)] = rule.encode(rule.check(str(name), cond))
        except (rule.Malformed, TypeError, KeyError):
            out[str(name)] = safe(cond)
    return out


def read_only(value):
    """A deep, read-only copy for the harness (the review's MEDIUM): mappings become MappingProxyType, sequences
    tuples, so the copy cannot be edited and nothing the tool checks against is shared with it."""
    if isinstance(value, Mapping):
        return MappingProxyType({k: read_only(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(read_only(v) for v in value)
    return copy.deepcopy(value)


# PREREGISTRATION 11 and Corrections 42 and 43: after a void first look, of the files outside docs/ only those the
# block "Second-look repairs" names may differ, and a named path must be under one of these and never the generator,
# the rule or a product file. After an inconclusive first look nothing outside docs/ differs.
REPAIRABLE = (HARNESS_NAME + "/", "tests/acceptance/test_mcs_", "scripts/bench_mcs_")
REVIEW_FILE = "docs/quality/evidence/mcs_repair_review_{}.json"       # PREREGISTRATION 11, Correction 42
REVIEW_SCHEMA = "neuroscifi/mcs/repair-review/v1"
REVIEW_KEYS = ("schema", "look", "first_freeze", "paths", "diff_sha256", "differences", "reviewer", "statement",
               "reviewed_at")
REVIEW_STATEMENT = ("This repair changes nothing registered; each named figure moves only because of the named fault, "
                    "and only in the direction this file allows.")      # PREREGISTRATION 11, Correction 43, exactly
# What a replay is compared on with the first rehearsal (PREREGISTRATION 11, Corrections 42 and 43), leaf by leaf:
# the valid line's, the result line's and the output's fields. What the block "Second-look repair differences" may
# name (Correction 43), each an exact leaf that exists in the first rehearsal: the estimate or a bound of a
# condition, a control or an admissibility entry of P1, and a spread; never set_digest, verdict, decided_by, anything
# under comparators or arm_digests, a margin, a kind or a direction (nor anything else: `unchanged` and `no_bound`
# are not figures the correction lists).
REPLAY_FIELDS = {"valid": ("set_digest", "arm_digests", "controls", "comparators", "admissibility"),
                 "result": ("conditions", "verdict", "decided_by"), "output": ("spreads",)}
NAMEABLE = ("estimate", "lower", "upper")
# Correction 43: the paths that differ between two freezes are listed without rename detection (a rename is a deletion
# and an addition), submodules included and no external driver, whatever the user's git configuration; an entry that
# differs must be a regular file.
MOVED = ("diff", "--no-renames", "--ignore-submodules=none", "--no-ext-diff", "--name-only", "-z")
REGULAR_MODES = ("100644", "100755")


def repairable(path: str) -> bool:
    """Whether a path may be named in the block "Second-look repairs" (PREREGISTRATION 11, Correction 42)."""
    return (path.startswith(REPAIRABLE) and not path.startswith(seal.GENERATOR_NAME + "/") and path != RULE_NAME
            and not (path.startswith(pinned.PACKAGE) and not path.startswith(pinned.EXCLUDED))
            and ".." not in path.split("/"))


def nameable(field: str) -> bool:
    """Whether a field may be named in the block "Second-look repair differences" (Correction 43; it must also be an
    existing leaf of the first rehearsal's compared fields, which admit checks)."""
    parts = field.split(".")
    if parts[0] == "spreads":
        return len(parts) == 2
    if parts[0] in ("conditions", "controls"):
        return len(parts) == 3 and parts[2] in NAMEABLE
    return parts[0] == "admissibility" and len(parts) == 4 and parts[1] == "P1" and parts[3] in NAMEABLE


def _tree_entry(repo: Path, commit: str, path: str):
    """(mode, object id) of a path in a commit (`git ls-tree`), or None when it is absent."""
    out = seal._git(repo, "--literal-pathspecs", "ls-tree", "-z", commit, "--", path)
    if out.returncode != 0:
        raise Refused(f"git could not list {path} at {commit[:12]}")
    for item in seal.names(out.stdout, f"git ls-tree at {commit[:12]}"):
        meta, _, name = item.partition("\t")
        if name == path:
            mode, _, oid = meta.split(" ")
            return mode, oid
    return None


def _entry(repo: Path, commit: str, path: str):
    """[mode, SHA-256 of the blob] of a path in a commit (the blob read with `git cat-file blob`), None when absent;
    refused for an entry that is not a regular file (Correction 43)."""
    found = _tree_entry(repo, commit, path)
    if found is None:
        return None
    mode, oid = found
    if mode not in REGULAR_MODES:
        raise Refused(f"{path} differs between the freezes and is not a regular file (mode {mode}) at "
                      f"{commit[:12]}: a symlink or a submodule is refused (Correction 43)")
    blob = seal._git(repo, "cat-file", "blob", oid)
    if blob.returncode != 0:
        raise Refused(f"git could not read {path} at {commit[:12]}")
    return [mode, _sha(blob.stdout)]


def repair_diff(repo: Path, older: str, newer: str, paths) -> str:
    """`diff_sha256` (PREREGISTRATION 11, Correction 43): the SHA-256 of the canonical JSON (seal.canonical) of the
    list, in the order of the paths, of [path, [mode, SHA-256 of the blob] at `older`, the same at `newer`], null for
    an absent side. It does not depend on git's version or settings."""
    return _sha(seal.canonical([[p, _entry(repo, older, p), _entry(repo, newer, p)] for p in sorted(paths)]))


def _review(repo: Path, commit: str, look: str, first: Mapping, paths, fields, diff_sha: str) -> str:
    """The review file of a repair (PREREGISTRATION 11, Corrections 42 and 43), checked; returns its SHA-256."""
    rel = REVIEW_FILE.format(look)
    raw = seal._frozen(repo, commit, rel)
    if raw is None:
        raise Refused(f"{rel} is not in the freeze: a repair is reviewed, in the freeze its replay runs at, before "
                      "the second look (Correction 42)")
    try:
        data = seal.strict_json(raw)
    except ValueError as exc:
        raise Refused(f"{rel} is not JSON: {exc}") from None
    if not isinstance(data, dict) or set(data) != set(REVIEW_KEYS):
        raise Refused(f"{rel} does not have exactly the keys {', '.join(REVIEW_KEYS)}")
    want = {"schema": REVIEW_SCHEMA, "look": look, "first_freeze": first.get("freeze_commit"), "paths": list(paths),
            "diff_sha256": diff_sha, "differences": list(fields), "statement": REVIEW_STATEMENT}
    wrong = [k for k, v in want.items() if data[k] != v]
    if wrong:
        raise Refused(f"{rel}: {', '.join(wrong)} not as required (the schema, this look, the first freeze, the two "
                      "blocks, the difference computed again and the fixed statement of Correction 43)")
    for key in ("reviewer", "reviewed_at"):
        if not isinstance(data[key], str) or not data[key].strip():
            raise Refused(f"{rel}: {key} is blank")
    return _sha(raw)


def _flat(value, prefix: str = "") -> dict:
    """{dotted path: leaf} of a JSON value (lists are leaves)."""
    if isinstance(value, Mapping) and value:
        out = {}
        for k, v in value.items():
            out.update(_flat(v, f"{prefix}.{k}" if prefix else str(k)))
        return out
    return {prefix: value}


def _compared(valid: Mapping, result: Mapping, output) -> dict:
    """The fields a replay is compared on, leaf by leaf (`decided_by` as a set, sorted)."""
    picked = {**{k: valid.get(k) for k in REPLAY_FIELDS["valid"]}, **{k: result.get(k) for k in REPLAY_FIELDS["result"]},
              **{k: (output.get(k) if isinstance(output, dict) else None) for k in REPLAY_FIELDS["output"]}}
    picked["decided_by"] = sorted(map(str, picked["decided_by"] or []))
    return _flat(picked)


def first_rehearsal(repo: Path, commit: str, first: Mapping) -> tuple[dict, dict, dict]:
    """(valid line, result line, output) of the first rehearsal as committed in this freeze under EVIDENCE_ROOT, found
    by the record the first open line pinned and checked against it (the review's MEDIUM): the result line whose
    digest, computed again, is the pinned one; an intact valid line of it before it; their set digest, arm digests,
    verdict and output hash the pinned ones; the output file with that hash, whose `set` is that valid line."""
    record = first.get("rehearsal") or {}
    want = record.get("digest")
    files = seal._committed(repo, {}, commit)
    found = None
    for rel, data in files.values():
        if not (isinstance(want, str) and want.encode("ascii") in data):
            continue
        try:
            rows = seal._rows(data.decode("utf-8"), rel)
        except (Refused, UnicodeDecodeError):
            continue
        at = [i for i, r in enumerate(rows) if r.get("event") == "result" and r.get("rehearsal") is True
              and r.get("digest") == want and seal.line_digest(r) == want]
        if at:
            found = rows, at[-1]
            break
    output = files.get(record.get("output_sha256"))
    if found is None or output is None:
        raise Refused(f"the first rehearsal's ledger and output, intact, are not committed in this freeze under "
                      f"{seal.EVIDENCE_ROOT} (Correction 42: the replay is compared with them)")
    rows, at = found
    result = rows[at]
    valid = [r for r in rows[:at] if r.get("event") == "valid" and r.get("rehearsal") is True
             and r.get("look") == result.get("look") and not r.get("replay")]
    if not valid or seal.line_digest(valid[-1]) != valid[-1].get("digest") or (
            valid[-1].get("set_digest"), valid[-1].get("arm_digests"), result.get("verdict"),
            result.get("output_sha256")) != (record.get("set_digest"), record.get("arm_digests"),
                                              record.get("verdict"), record.get("output_sha256")):
        raise Refused("the first rehearsal's committed valid line is not intact or not the one the first open line "
                      "pinned (set digest, arm digests, verdict, output)")
    try:
        out = seal.strict_json(output[1])
    except ValueError as exc:
        raise Refused(f"the first rehearsal's committed output is not JSON: {exc}") from None
    if not isinstance(out, dict) or out.get("set") != valid[-1]:
        raise Refused("the first rehearsal's committed valid line is not the one its pinned output records under "
                      "`set` (the review's MEDIUM): a valid line written into the ledger is not the rehearsal's")
    return valid[-1], result, out


def _toward(field: str, first: tuple) -> int:
    """The direction a named figure may move from the first rehearsal to the replay (Correction 43): +1 up, -1 down,
    0 either way (a spread). A condition of M1 towards failing it, an admissibility entry of P1 towards meeting it,
    a control towards failing it, each by its own `direction` in the first rehearsal."""
    valid, result, _ = first
    parts = field.split(".")
    if parts[0] == "spreads":
        return 0
    entry = {"conditions": lambda: result["conditions"][parts[1]], "controls": lambda: valid["controls"][parts[1]],
             "admissibility": lambda: valid["admissibility"]["P1"][parts[2]]}[parts[0]]()
    higher = entry["direction"] == "higher"
    if parts[0] == "admissibility":
        return 1 if higher else -1
    return -1 if higher else 1


def _ordered(field: str, value) -> float:
    """A figure of the JSON form as a number (a null lower bound is -inf, a null upper bound +inf); a null estimate
    has no order and is refused where a direction is checked."""
    if value is None:
        if field.endswith(".lower"):
            return -math.inf
        if field.endswith(".upper"):
            return math.inf
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Refused(f"{field} is not a number in the first rehearsal or the replay: its direction cannot be checked")
    return float(value)


def _replayed(repo: Path, commit: str, first: Mapping, fields, pins: Mapping, sizes: Mapping, ledger_path,
              output_path) -> str:
    """The replay record (PREREGISTRATION 11, Corrections 42 and 43): in the scratch ledger, the last valid line and its
    result line marked as a replay of the first rehearsal's result line, at this freeze, digests intact, with this
    freeze's pins and the first look's n; its output file; and leaf by leaf equal to the first rehearsal's committed
    ledger and output (first_rehearsal), but for the fields `fields` names, each of which moves only in the direction
    worse for M1 (_toward). Returns the replay's result line digest."""
    want = (first.get("rehearsal") or {}).get("digest")
    rows = seal.read_ledger(ledger_path) if ledger_path is not None and Path(ledger_path).is_file() else []
    ours = [r for r in rows if r.get("rehearsal") is True and r.get("replay") == want and r.get("look") ==
            first.get("look") and r.get("freeze_commit") == commit]
    pairs, last = [], None
    for r in ours:
        if r.get("event") in ("valid", "void"):
            last = r
        elif r.get("event") == "result" and last is not None:
            pairs.append((last, r))
            last = None
    if not pairs or pairs[-1][0].get("event") != "valid":
        raise Refused(f"no replay of {first.get('look')}'s rehearsal that ran to a result at this freeze: a repaired "
                      "second look needs it (Correction 42; final.rehearse with replay=True)")
    valid, result = pairs[-1]
    if seal.line_digest(valid) != valid.get("digest") or seal.line_digest(result) != result.get("digest"):
        raise Refused("a line of the replay was altered after it was written")
    if not covers(result.get("pins"), pins) or result.get("n") != sizes:
        raise Refused("the replay did not run at this freeze with the first look's n")
    output = Path(output_path) if output_path is not None else None
    if output is None or not output.is_file() or _sha(output.read_bytes()) != result.get("output_sha256"):
        raise Refused("the replay's output file does not hash to its result line's output_sha256")
    try:
        ran = seal.strict_json(output.read_bytes()).get("runtime")
    except (ValueError, AttributeError):
        ran = None
    if ran != (first.get("rehearsal") or {}).get("runtime"):
        raise Refused("the replay did not run where the first look's rehearsal ran (its output's runtime is not the "
                      "first rehearsal's: Correction 46)")
    replay_compare(repo, commit, first, fields, valid, result, output.read_bytes())
    return result["digest"]


def replay_compare(repo: Path, commit: str, first: Mapping, fields, valid: Mapping, result: Mapping,
                   output: bytes) -> None:
    """The replay's valid line, result line and output against the first rehearsal committed in this freeze
    (first_rehearsal), leaf by leaf (replay_moves); run by seal open (_replayed) and by `seal verify` on the committed
    replay (the review's MEDIUM: nothing after open re-checked it)."""
    try:
        replay_out = seal.strict_json(output)
    except ValueError as exc:
        raise Refused(f"the replay's output is not JSON: {exc}") from None
    if not isinstance(replay_out, dict) or replay_out.get("set") != dict(valid):
        raise Refused("the replay's output does not record its valid line under `set`")
    earlier = first_rehearsal(repo, commit, first)
    replay_moves(_compared(*earlier), _compared(valid, result, replay_out), fields, earlier)


def replay_moves(old: Mapping, new: Mapping, fields, earlier: tuple) -> None:
    """Refused unless every leaf that differs between the first rehearsal (`old`) and the replay (`new`) is named in
    `fields` and moves only in the direction worse for M1 (Correction 43: _toward, _ordered). A leaf present on one
    side only differs: so a move to "no bound" brings `no_bound`, which can never be named."""
    absent = object()
    differ = sorted(k for k in set(old) | set(new) if old.get(k, absent) != new.get(k, absent))
    unnamed = [k for k in differ if k not in fields]
    if unnamed:
        raise Refused(f"the replay does not reproduce the first rehearsal in {', '.join(unnamed[:5])}: a field may "
                      "differ only when the block \"Second-look repair differences\" names it (Correction 42)")
    for k in differ:
        way = _toward(k, earlier)
        if way and (_ordered(k, new[k]) - _ordered(k, old[k])) * way <= 0:
            raise Refused(f"the replay moves {k} from {old[k]!r} to {new[k]!r}, which is not the direction worse for "
                          "M1 that Correction 43 allows")


def second_look_repair(repo: Path, commit: str, look: str, first: Mapping, earlier: Mapping, rule_sha256: str,
                       prereg: bytes) -> tuple[dict, tuple]:
    """The checks of a second look's freeze against the first look's (ARCHITECTURE 16.6; PREREGISTRATION 11,
    Corrections 39, 42 and 43), run by admit and by `seal verify`: the rule and the generator unchanged; the
    repair blocks; the paths that differ outside docs/ (_moved: no rename detection) exactly the named ones, each
    repairable; and, when a path is repaired, the review file. Returns ({} or {"paths", "diff_sha256",
    "review_sha256"}, the differences block)."""
    if (earlier.get("pins") or {}).get("rule_sha256") != rule_sha256:
        raise Refused("a second look keeps the rule: rule.py differs from the first look's")
    if seal._generator_at(repo, commit) != first.get("generator"):
        raise Refused("once a first look has been opened the generator is not changed (Correction 39): its files "
                      "differ from the first look's open line")
    paths, fields = seal.repair_blocks(prereg)
    never = [p for p in paths if not repairable(p)]
    if never:
        raise Refused(f"the block \"Second-look repairs\" names {never[0]}, which may never change (only files of "
                      f"{', '.join(REPAIRABLE)}, never the generator, the rule or a product file; Correction 42)")
    unknown = [f for f in fields if not nameable(f)]
    if unknown:
        raise Refused(f"the block \"Second-look repair differences\" names {unknown[0]}, which may never be named or "
                      "is not a figure a replay is compared on (Correction 43: only the estimate or a bound of a "
                      "condition, a control or an admissibility entry of P1, and a spread)")
    if earlier.get("verdict") != "void" and (paths or fields):
        raise Refused("after an inconclusive first look nothing is repaired: the repair blocks are empty "
                      "(Correction 42)")
    moved = [p for p in _moved(repo, first["freeze_commit"], commit) if not p.startswith(REPLICATION_MAY_CHANGE)]
    unnamed = [p for p in moved if p not in paths]
    if unnamed:
        raise Refused(f"the second look's freeze differs from {first.get('look')}'s in ({', '.join(unnamed[:3])}): "
                      "after an inconclusive first look only documents may differ, after a void one only "
                      "documents and the paths the block \"Second-look repairs\" names (Correction 42)")
    unmoved = [p for p in paths if p not in moved]
    if unmoved or (fields and not paths):
        raise Refused(f"the repair blocks name {', '.join(unmoved[:3]) or 'fields'} but "
                      f"{'it does not differ' if unmoved else 'no path is repaired'}: they name exactly what "
                      "the repair changes (Correction 42)")
    if not paths:
        return {}, fields
    leaves = set(_compared(*first_rehearsal(repo, commit, first)))
    missing = [f for f in fields if f not in leaves]
    if missing:
        raise Refused(f"the block \"Second-look repair differences\" names {missing[0]}, which is not a leaf of the "
                      "first rehearsal's compared fields (Correction 43: a name is an exact, existing leaf)")
    diff_sha = repair_diff(repo, first["freeze_commit"], commit, paths)
    return ({"paths": list(paths), "diff_sha256": diff_sha,
             "review_sha256": _review(repo, commit, look, first, paths, fields, diff_sha)}, fields)


def _moved(repo: Path, older: str, newer: str) -> list[str]:
    """The paths that differ between two freezes (Correction 43): `git diff` with MOVED, so a rename is a deletion
    and an addition and nothing depends on the user's git configuration; every differing entry a regular file
    (_entry refuses a symlink or a submodule, under docs/ as elsewhere: the stricter reading)."""
    diff = seal._git(repo, *MOVED, older, newer, "--")
    if diff.returncode != 0:
        raise Refused("git could not compare the two freezes")
    paths = seal.names(diff.stdout, "the paths that differ between the freezes")
    for p in paths:
        _entry(repo, older, p)
        _entry(repo, newer, p)
    return paths


def admit(repo, commit: str, look: str, mechanism: str, rows: list, *, rehearsal=None) -> dict:
    """Every refusal that depends only on the freeze and the ledger, in one place (the review's HIGH 2), run by `seal
    open`, by `look` (on the ledger before the open line, so with the same answer) and by `rehearse`:
      - the look's name in the preregistered order (Correction 40): the first look only while the mechanism has no
        open line, the second only after the first's open line, a replication only after its base's;
      - the thresholds file (thresholds.check), the pins at the freeze (pins_at: the rule and every product file in
        it, the measurement code running here the freeze's) and the confirmation file (confirmation.check);
      - for a replication: the freeze differs from the repeated look's only under docs/, and the product files hash
        as that look's result line pinned (its thresholds file is compared in thresholds.check);
      - for a second look (ARCHITECTURE 16.6; PREREGISTRATION 11, Corrections 39, 42 and 43): second_look_repair,
        which `seal verify` runs too (the rule and generator unchanged, the repair blocks, the paths that differ
        outside docs/ listed without rename detection, each regular and named, and when a path is repaired the
        differences block's names existing figures of the first rehearsal and the review file); `repair` is
        {"paths", "diff_sha256", "review_sha256"} or {};
      - with `rehearsal` = (scratch ledger, output[, replay output]): the rehearsal record (seal.rehearsal_record),
        and for a repaired second look the replay record (`_replayed`), whose result digest joins `repair`.
    Returns {"thresholds", "pins", "confirmation", "rehearsal", "replicates", "repair" (None but for a second
    look)}."""
    repo = Path(repo).resolve()
    prereg = seal._frozen(repo, commit, seal.PREREGISTRATION_NAME)
    if prereg is None:
        raise Refused("the freeze has no preregistration")
    names = seal.look_names(prereg)
    if look not in names:
        raise Refused(f"{look!r} is not a preregistered look name ({', '.join(names)})")
    opened = {r.get("look"): r for r in rows if r.get("event") == "open" and r.get("mechanism") == mechanism}
    if stats.REPLICATION.search(look):
        if stats.REPLICATION.sub("", look) not in opened:
            raise Refused(f"{look} repeats {stats.REPLICATION.sub('', look)}, which has no open line in the ledger")
    else:
        order = [n for n in names if not stats.REPLICATION.search(n)]
        at = order.index(look)
        if at == 0 and opened:
            raise Refused(f"{look} is the first look, and {mechanism} already has an open line "
                          f"({', '.join(opened)})")
        if at > 0 and order[at - 1] not in opened:
            raise Refused(f"{look} follows {order[at - 1]}, which has no open line in the ledger")
    t = thresholds.check(repo, commit, look, mechanism, rows)
    pins = pins_at(repo, commit, t["sha256"])
    replicates = None
    earlier = t["earlier"]
    if t["role"] == "replication":
        base = opened[t["key"]]
        moved = [p for p in _moved(repo, base["freeze_commit"], commit) if not p.startswith(REPLICATION_MAY_CHANGE)]
        if moved:
            raise Refused(f"the replication's freeze differs from {t['key']}'s outside {REPLICATION_MAY_CHANGE} "
                          f"({', '.join(moved[:3])}): the same frozen mechanism, rule and thresholds")
        replicates = base["digest"]
    repair, first, fields = None, None, ()
    if t["role"] == "second":
        first = next(r for r in opened.values() if r.get("digest") == earlier.get("opens"))
        repair, fields = second_look_repair(repo, commit, look, first, earlier, pins["rule_sha256"], prereg)
    first_files = (earlier.get("pins") or {}).get("product_sha256") if earlier is not None else None
    if earlier is not None and (not isinstance(first_files, Mapping) or any(
            first_files.get(k) != v for k, v in pins["product_sha256"].items())):
        raise Refused("a second look or a replication tests the same frozen mechanism: its product files differ from "
                      "the earlier look's")
    confirmed = confirmation.check(repo, commit, look, mechanism, rows, t, pins)
    record = None if rehearsal is None else seal.rehearsal_record(repo, commit, look, t, pins, *rehearsal[:2])
    if record is not None and earlier is not None and record["product_files"] != dict(first_files):
        raise Refused("the pinned product files derived again at this freeze (with this rehearsal's M1 imports) are not "
                      "the earlier look's, file for file and hash for hash (Correction 45)")
    if rehearsal is not None and repair:
        n = t["data"]["n"][first["look"]]
        repair["replay"] = _replayed(repo, commit, first, fields, pins, draws.look_sizes(n["B-mixed"], n["B-sparse"]),
                                     rehearsal[0], rehearsal[2] if len(rehearsal) > 2 else None)
    return {"thresholds": t, "pins": pins, "confirmation": confirmed, "rehearsal": record, "replicates": replicates,
            "repair": repair}


# ---- the look and the rehearsal ------------------------------------------------------------------------------------

def look(open_digest: str, harness: Harness, *, out, repo=REPO, clock=time.time, entry=None) -> dict:
    """THE look at a completed open line (module docstring). Returns {"set": the valid or void line, "result": the
    result line (or None), "abandon": the abandon line written at the second 7-day check (or None), "output": the
    output file's path}. `entry`: what the command line (main) checked before it called this, recorded in the output;
    with it the "tool_imports" control counts from the interpreter's start (absolute), without it from the call."""
    repo = Path(repo).resolve()
    ledger = repo / seal.LEDGER_NAME
    spec = _harness(harness)
    _registered(harness, spec, False)
    out = _output(out, repo)
    rows = seal.read_ledger(ledger)
    opens = [r for r in rows if r.get("event") == "open" and r.get("digest") == open_digest]
    if not opens:
        raise Refused(f"no open line with digest {str(open_digest)[:12]}... in the ledger")
    row = opens[-1]
    if seal.line_digest(row) != open_digest:
        raise Refused("the open line was altered after it was written")
    if _closing(rows, open_digest, ("abandon",)):
        raise Refused(f"look {row.get('look')!r} was abandoned: it counts as a look and is not scored")
    if not _closing(rows, open_digest, ("complete",)):
        raise Refused(f"look {row.get('look')!r} is not completed: run `seal complete` first")
    seal.one_completion(rows, open_digest)
    seed = seal.seed_of(open_digest, repo=repo)
    if _closing(rows, open_digest):
        raise Refused(f"look {row.get('look')!r} already has a valid, void or result line: a look is not repeated")
    seal._environment(repo, row)
    deadline = seal.round_time(row["round"]) + ABANDON_AFTER
    if clock() > deadline:
        raise Refused(f"look {row.get('look')!r} is more than 7 days past its round: abandon it (it counts as "
                      "\"unsupported\")")
    before = rows[:next(i for i, r in enumerate(rows) if r is row)]
    freeze = row["freeze_commit"]
    admitted = admit(repo, freeze, row["look"], row["mechanism"], before)
    t, pins, replicates = admitted["thresholds"], admitted["pins"], admitted["replicates"]
    if (row.get("thresholds_sha256"), row.get("confirmation_sha256")) != (t["sha256"],
                                                                          admitted["confirmation"]["sha256"]):
        raise Refused("the open line pinned another thresholds or confirmation file than the freeze holds")
    if admitted["repair"] is not None and {k: v for k, v in (row.get("repair") or {}).items() if k != "replay"} != \
            admitted["repair"]:
        raise Refused("the open line's repair is not the freeze's (Correction 42)")
    listed = (row.get("rehearsal") or {}).get("product_files")
    if not isinstance(listed, dict) or any(listed.get(k) != v for k, v in pins["product_sha256"].items()) or \
            pinned.hashed(repo, freeze, listed) != listed:
        raise Refused("the open line's pinned product files are not the freeze's (Correction 45): part (a) derived "
                      "again, each file hashed at the freeze")
    _margins_known(spec, t["data"])
    context = dict(look=row["look"], opens=open_digest, mechanism=row["mechanism"], alpha=t["alpha"],
                   replication=t["role"] == "replication", rehearsal=False, bootstrap_seed=stats.bootstrap_seed(seed),
                   thresholds=t["data"])

    def still(mine):
        """Nothing of this look written but ours, matched by digest (a NaN never reaches a line, and dicts are not
        compared); its open line still there; and no abandon line, which ends the look (the review's MEDIUM)."""
        now = seal.read_ledger(ledger)
        if _closing(now, open_digest, ("abandon",)):
            raise Refused(f"look {row.get('look')!r} was abandoned while it ran: nothing more is written for it")
        if [r.get("digest") for r in _closing(now, open_digest)] != [m["digest"] for m in mine] or \
                open_digest not in {r.get("digest") for r in now if r.get("event") == "open"}:
            raise Refused("the ledger changed during the look (its open line, or a line for it from elsewhere)")
    return _conduct(context, harness, spec, Domain.sealed(open_digest, repo=repo), "sealed", t["sizes"], pins,
                    replicates, repo, freeze, ledger, out, clock, still, deadline, t["audit_z"], pinned_list=listed,
                    python=row.get("python"), entry=entry)


def _replay_of(look_name: str, mechanism: str, rows: list, prereg: bytes) -> tuple[dict, str]:
    """(the first look's open line, the second look's name) for a replay of `look_name`'s rehearsal
    (PREREGISTRATION 11, Correction 42): the look is the mechanism's first, opened, with a void result, and the
    second look is not yet opened."""
    order = [n for n in seal.look_names(prereg) if not stats.REPLICATION.search(n)]
    first = [r for r in rows if r.get("event") == "open" and r.get("look") == look_name
             and r.get("mechanism") == mechanism]
    if look_name not in order or order.index(look_name) != 0 or not first or len(order) < 2:
        raise Refused(f"a replay repeats the first look's rehearsal: {look_name} is not an opened first look")
    result = thresholds._result(rows, first[-1].get("digest"))
    if result is None or result.get("verdict") != "void":
        raise Refused(f"a replay follows a void first look (the only one a repair may follow); {look_name} is "
                      f"{'without a result' if result is None else result.get('verdict')}")
    if any(r.get("event") == "open" and r.get("look") == order[1] for r in rows):
        raise Refused(f"{order[1]} is already opened: the replay comes before the second look's open line")
    return first[-1], order[1]


def rehearse(look_name: str, harness: Harness, *, mechanism: str, ledger, out, repo=REPO, clock=time.time,
             replay: bool = False, entry=None) -> dict:
    """The rehearsal of EVALUATION_PLAN 10 step 9 and ARCHITECTURE 16.5: the whole look, candidate included, on the
    freeze's public rehearsal seed (HEAD, which must be a clean tree), into a scratch ledger outside the checkout,
    with n and every threshold from the thresholds file at HEAD. Its lines carry "rehearsal": true and "opens": null;
    it may be repeated. `seal open` checks its record.

    replay=True (PREREGISTRATION 11, Correction 42): the replay of a repaired second look. `look_name` is the first
    look's; it runs at HEAD (the new freeze, which admit() checks for the second look) on the FIRST freeze's
    rehearsal seed (its commit and preregistration hash), with the first look's n, level and leak-audit Z, and its
    lines carry "replay": the digest of the first rehearsal's result line, which the first open line pinned.

    Every run first writes a `start` line (its look, `rehearsal`, `freeze_commit`, and `replay` for a replay), before
    it draws (Correction 43): a start line with neither a valid nor a void line after it is a run that was
    interrupted. A scratch ledger that ends in an interrupted write is closed first by a void marker line (failed
    ["torn"], recording the fragment's SHA-256 as `torn`), which carries the look, freeze and `replay` of the last
    start line before the tear, never the caller's (none when there is no start line: it then counts against every
    look at every freeze). seal.rehearsal_voids counts both as void rehearsals at that freeze, which only a new
    freeze clears (Corrections 33 and 43); a replay's do not count. The rehearsal then stops."""
    repo = Path(repo).resolve()
    spec = _harness(harness)
    _registered(harness, spec, True)
    out = _output(out, repo)
    ledger = Path(ledger).resolve()
    tree = next((p for p in ledger.parents if (p / ".git").exists()), None)     # any git work tree (pass 10e)
    if ledger.is_relative_to(repo) or ledger.is_relative_to(SOURCE) or ledger.as_posix().endswith(
            "/" + seal.LEDGER_NAME) or tree is not None:
        raise Refused("a rehearsal writes a scratch ledger outside the checkout, never the look ledger"
                      + (f" (it is inside the git work tree {tree})" if tree is not None else ""))
    mechanism = seal._words(mechanism, "the mechanism")
    commit = seal._commit(repo, "HEAD")
    seal._clean_and_frozen(repo, commit)
    rows = seal.read_ledger(repo / seal.LEDGER_NAME)
    prereg = seal._frozen(repo, commit, seal.PREREGISTRATION_NAME)
    if prereg is None:
        raise Refused("the freeze has no preregistration")
    seed_commit, seed_prereg, replay_of = commit, _sha(prereg), None
    pinned.known()                           # Correction 47: before the start line, nothing written or run
    if replay:
        first, second = _replay_of(look_name, mechanism, rows, prereg)
        admitted = admit(repo, commit, second, mechanism, rows)
        if not admitted["repair"]:
            raise Refused(f"nothing outside docs/ differs from {look_name}'s freeze: no repair, so no replay "
                          "(Correction 42)")
        t = admitted["thresholds"]
        n = t["data"]["n"][look_name]
        sizes, alpha = draws.look_sizes(n["B-mixed"], n["B-sparse"]), thresholds.FIXED["alpha"]["first"]
        audit_z = t["data"]["leak_audit"][look_name]["z"]
        seed_commit, seed_prereg = first["freeze_commit"], first["preregistration_sha256"]
        replay_of = (first.get("rehearsal") or {}).get("digest")
        differ = pinned.runtime_differs((first.get("rehearsal") or {}).get("runtime"))
        if differ:                           # before the start line: nothing is written or run (Correction 46)
            raise Refused(f"this computer is not where {look_name}'s rehearsal ran ({', '.join(differ)} differ): its "
                          "replay runs on the first rehearsal's platform, Python minor version and numpy "
                          f"(Correction 46). {pinned.CURE}")
    else:
        admitted = admit(repo, commit, look_name, mechanism, rows)
        t = admitted["thresholds"]
        sizes, alpha, audit_z = t["sizes"], t["alpha"], t["audit_z"]
    pins = admitted["pins"]
    _margins_known(spec, t["data"])
    domain = Domain.rehearsal(seed_commit, seed_prereg, look_name)
    torn = seal.torn_tail(ledger)
    if torn is not None:                     # the tear is the run's whose start line is the last before it
        text = ledger.read_text(encoding="utf-8")
        starts = [r for r in seal._rows(text[:-len(torn)], ledger) if r.get("event") == "start"
                  and r.get("rehearsal") is True]
        cut = starts[-1] if starts else {}
        marker = {"event": "void", "look": cut.get("look"), "opens": None, "failed": ["torn"],
                  "reasons": {"torn": "the scratch ledger ended in an interrupted write"}, "problems": [],
                  "torn": _sha(torn.encode("utf-8")), "rehearsal": True, "freeze_commit": cut.get("freeze_commit"),
                  **({"replay": cut["replay"]} if cut.get("replay") else {}), "at": seal._iso(math.floor(clock()))}
        marker["digest"] = seal.line_digest(marker)
        seal._append(ledger, marker, after_torn=True)
        raise Refused("the scratch ledger ended in an interrupted write: it is closed by a void marker, which counts "
                      "as a void rehearsal at this freeze; only a new freeze clears it (Correction 33)")
    seed = seal.derive_seed(seed_commit, seed_prereg, look_name + REHEARSAL_SUFFIX, REHEARSAL_RANDOMNESS)
    context = dict(look=look_name, opens=None, mechanism=mechanism, alpha=alpha,
                   replication=t["role"] == "replication", rehearsal=True, bootstrap_seed=stats.bootstrap_seed(seed),
                   thresholds=t["data"])

    def still(mine):
        """The scratch ledger checked as the look's ledger is: our lines last, matched by digest."""
        now = seal.read_ledger(ledger) if mine else []
        if [r.get("digest") for r in now[len(now) - len(mine):]] != [m["digest"] for m in mine]:
            raise Refused("the scratch ledger changed during the rehearsal")
    return _conduct(context, harness, spec, domain, "public", sizes, pins, None, repo, commit, ledger, out, clock,
                    still, None, audit_z, replay_of, entry=entry)


# ---- steps 2 to 7 ----------------------------------------------------------------------------------------------------

def _has_prefixes(domain: Domain, family: str, index: int, world: draws.World) -> bool:
    """Its 14- and 30-cycle draws are the prefixes of its 100-cycle draw."""
    return all(draws.digest(draws.draw(domain, family, index, horizon=h)) == draws.digest(world.prefix(h))
               for h in PREFIX_HORIZONS)


def _audit(worlds, z) -> dict:
    """The leak audit's summary at the thresholds entry's Z: leaks, the untestable labels, whether any scope label was
    testable."""
    result = leak_audit.audit(worlds, z)
    return {"leaks": [{k: row[k] for k in ("level", "label", "predictor", "skill", "tolerance")}
                      for row in result["leaks"]],
            "not_testable": [list(x) for x in result["not_testable"]],
            "scope_tested": any(r["level"] == "scope" and r["status"] == "within" for r in result["rows"])}


def _mixed(worlds) -> list[str]:
    """The B-mixed instance ids, in the order the differences are taken (sorted ids; the bounds and the spread do not
    depend on the order)."""
    return sorted(i for i in worlds if i.startswith("B-mixed/"))


def _differences(found, worlds: Mapping) -> dict:
    """The harness's paired differences, checked (PREREGISTRATION 8, Correction 41): {comparator: [difference per
    B-mixed instance, in _mixed order]} for C1, C3, P2, W and P1 (P1's whether or not it is admissible), each a
    finite number, the comparator's loss minus M1's (PREREGISTRATION 3). ValueError when they are missing or
    malformed: after the valid line that is the candidate's fault ("unsupported")."""
    mixed = _mixed(worlds)
    if not isinstance(found, Mapping) or set(found) != set(GAINS.values()):
        raise ValueError("the harness gave no paired differences against C1, C3, P2, W and P1 (Correction 41)")
    out = {}
    for c in GAINS.values():
        d = found[c]
        if not isinstance(d, Mapping) or sorted(d) != mixed:
            raise ValueError(f"the paired differences against {c} are not one per B-mixed instance")
        values = [d[i] for i in mixed]
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values):
            raise ValueError(f"a paired difference against {c} is not a finite number")
        out[c] = [float(v) for v in values]
    return out


def _identity(found, worlds: Mapping) -> dict:
    """What the harness returns for the exact condition ID and for "unchanged" (PREREGISTRATION 7 and 9, Correction
    42), checked: {"applied_revisions": {instance id: the number of revisions M1 applied, counted by the harness from
    the instance's revision rows}, "identity": {"M1": {instance id: identity digest}, "C1": {...}}}, for every
    instance of every family, a count a whole number and a digest 64 lowercase hex characters. ValueError otherwise:
    after the valid line that is the candidate's fault."""
    ids = sorted(worlds)
    if not isinstance(found, Mapping) or set(found) != {"applied_revisions", "identity"}:
        raise ValueError("the harness gave no applied_revisions and identity digests (Correction 42)")
    applied, digests = found["applied_revisions"], found["identity"]
    if not isinstance(applied, Mapping) or sorted(applied) != ids or not all(
            isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in applied.values()):
        raise ValueError("the applied revisions are not one whole number per instance of every family")
    if not isinstance(digests, Mapping) or set(digests) != set(IDENTITY_ARMS):
        raise ValueError(f"the identity digests are not given for {' and '.join(IDENTITY_ARMS)}")
    for arm in IDENTITY_ARMS:
        if not isinstance(digests[arm], Mapping) or sorted(digests[arm]) != ids or not all(
                isinstance(v, str) and seal._HEX64.fullmatch(v) for v in digests[arm].values()):
            raise ValueError(f"the identity digests of {arm} are not one SHA-256 per instance of every family")
    return {"applied_revisions": {i: applied[i] for i in ids},
            "identity": {arm: {i: digests[arm][i] for i in ids} for arm in IDENTITY_ARMS}}


def identity_count(ident: Mapping, mixed: list, c1_differences: list) -> list[str]:
    """The instances ID counts (PREREGISTRATION 7, Correction 42): those in which M1 applied no revision and its
    identity digest is not C1's, and the B-mixed ones with no applied revision whose paired difference against C1 is
    not exactly 0 (each instance once)."""
    applied, digest = ident["applied_revisions"], ident["identity"]
    counted = {i for i, n in applied.items() if n == 0 and digest["M1"][i] != digest["C1"][i]}
    counted |= {i for i, d in zip(mixed, c1_differences) if applied[i] == 0 and d != 0.0}
    return sorted(counted)


def _identity_condition(counted: list) -> dict:
    """ID as an exact counter (zero tolerance, margin 0; above 0 is "harmful", PREREGISTRATION 10)."""
    n = float(len(counted))
    return {"kind": "zero_tolerance", "estimate": n, "lower": n, "upper": n, "margin": 0.0, "direction": "lower"}


def _gain(d: list, alpha: float, seed: int, fixed: Mapping, *, unchanged: float | None = None) -> dict:
    """A gain condition from its paired differences (PREREGISTRATION 8, Correction 41): the estimate is their mean;
    the bounds are the more conservative of the paired-t and the BCa bound (PREREGISTRATION 9; stats.
    conservative_bounds, fixed.resamples resamples, the look's bootstrap seed), at two-sided `alpha`, i.e. one-sided
    bounds at alpha / 2 on each side (PREREGISTRATION 9: the look's level, 0.05 for a replication); the margin is delta.
    Against C1 it also carries `unchanged`: the share of B-mixed instances in which M1 applied no revision, from the
    harness's count of applied revisions (PREREGISTRATION 9, Correction 42), given here."""
    lower, upper = stats.conservative_bounds(d, 1.0 - alpha, "two", resamples=fixed["resamples"], seed=seed)
    out = {"kind": "gain", "estimate": math.fsum(d) / len(d), "lower": lower, "upper": upper,
           "margin": fixed["delta"], "direction": "higher"}
    if unchanged is not None:
        out["unchanged"] = unchanged
    return out


def computed(differences: Mapping, ident: Mapping, mixed: list, alpha: float, seed: int, fixed: Mapping) -> dict:
    """Everything this tool computes itself from the harness's per-instance figures, in one step: the gain conditions
    (with `unchanged` against C1), ID, and the spreads. `seal.verify` calls it again on the committed output."""
    unchanged = sum(1 for i in mixed if ident["applied_revisions"][i] == 0) / len(mixed)
    conditions = {name: _gain(differences[c], alpha, seed, fixed, unchanged=unchanged if c == "C1" else None)
                  for name, c in GAINS.items()}
    conditions[IDENTITY] = _identity_condition(identity_count(ident, mixed, differences["C1"]))
    return {"conditions": conditions, "spreads": {c: stats.summary(d)["sd"] for c, d in differences.items()}}


def instances_of(sizes: Mapping) -> list[str]:
    """The instance ids of a set of these sizes, in drawn order: each family's indices 0..n-1 (nothing is replaced,
    Correction 27)."""
    return [f"{f}/{i}" for f in draws.FAMILIES for i in range(sizes.get(f, 0))]


def _conduct(ctx: dict, harness: Harness, spec: dict, domain: Domain, kind: str, sizes: dict, pins: dict,
             replicates, repo: Path, commit: str, ledger: Path, out: Path, clock, still, deadline, audit_z,
             replay=None, *, pinned_list=None, python=None, entry=None) -> dict:
    """Steps 2 to 7 (module docstring). `pins` hold part (a) of the product files; `pinned_list` is the open line's
    pinned list at a look (None at a rehearsal, whose list is part (a) joined with its M1 arm's imports); `python`
    the open line's Python version (None: the running one), which every arm's isolation report must give; `entry`
    what main() checked (None for a call from a Python session)."""
    mine: list[dict] = []
    isolated = pinned.isolation_expected(python)
    # "tool_imports": from the interpreter's start when the run came through main() (absolute: main refused a process
    # that held any product module but TOOL_PRODUCT), else from this call (relative: a test session may hold others)
    present = set() if entry is not None else _product_modules()
    came = {"via": "command" if entry is not None else "session", "isolated": bool(sys.flags.isolated),
            "tool_imports": "absolute" if entry is not None else "relative", **dict(entry or {})}
    cap = (ctx["thresholds"].get("caps") or {}).get("cpu_seconds")
    cpu: dict = {}                           # Q32: {arm: [CPU seconds of its child processes, per run]}

    def timed(arm, world):
        """run_arm, with the CPU time of the child processes it ran and reaped (getrusage RUSAGE_CHILDREN, user plus
        system: never wall time; Q32); a run over caps.cpu_seconds raises, as a run the harness ended would. Only a
        run that returned or raised an ordinary Exception is measured (pass 10e, the review's MEDIUM 2): a
        KeyboardInterrupt, a SystemExit or any other BaseException passes unchanged, never turned into a failed
        attempt, and stops the run where it is."""
        start = _children_cpu()

        def measured(cause=None):
            spent = _children_cpu() - start
            cpu.setdefault(arm, []).append(spent)
            if isinstance(cap, (int, float)) and spent > cap:
                raise RuntimeError(f"{arm}'s child processes spent {spent:.1f} CPU seconds, over the cap of {cap} "
                                   "(EVALUATION_PLAN 3.2: CPU time, never wall time)") from cause
        try:
            result = harness.run_arm(arm, world)
        except Exception as exc:
            measured(exc)
            raise
        measured()
        return result

    def loaded_here() -> list[str]:
        return sorted(_product_modules() - present - set(TOOL_PRODUCT))

    def write(entry):
        entry = {**entry, "at": seal._iso(math.floor(clock()))}
        if ctx["opens"] is None:
            entry["rehearsal"] = True
            entry["freeze_commit"] = commit          # Correction 40: a rehearsal's lines record their freeze
            if replay is not None:
                entry["replay"] = replay             # Correction 42: a replay of the first rehearsal's result
        entry["digest"] = seal.line_digest(entry)
        still(mine)
        seal._append(ledger, entry)
        mine.append(entry)
        return entry

    frozen: dict = {}

    def imports_differ(result) -> list[str]:
        """The modules an arm reports it imported that are not the freeze's (Correction 17)."""
        found = result.get("imports")
        if not isinstance(found, Mapping) or not found:
            return ["no record of the modules it imported"]
        wrong = []
        for path, sha in found.items():
            p = Path(str(path))
            if not p.is_absolute() or not p.resolve().is_relative_to(SOURCE / PACKAGE_NAME):
                wrong.append(f"{path} is not in the frozen checkout")
                continue
            rel = p.resolve().relative_to(SOURCE).as_posix()
            if rel not in frozen:
                data = seal._frozen(repo, commit, rel)
                frozen[rel] = None if data is None else _sha(data)
            if frozen[rel] is None or frozen[rel] != sha:
                wrong.append(f"{rel} is not the freeze's")
        return wrong

    if ctx["opens"] is None:                 # Correction 43: a rehearsal's start line, before anything is drawn
        write({"event": "start", "look": ctx["look"], "opens": None})

    # 2. the draw, the prefix property and the leak audit
    worlds: dict = {}
    prefix_failed = []
    for iid in instances_of(sizes):
        family, index = iid.rsplit("/", 1)
        world = draws.require(draws.draw(domain, family, int(index)), kind)
        worlds[iid] = world
        if not _has_prefixes(domain, family, int(index), world):
            prefix_failed.append(iid)
    audit = _audit(list(worlds.values()), audit_z)
    delivered = {iid: draws.evidence_digest(w) for iid, w in worlds.items()}
    theirs_worlds = copy.deepcopy(worlds)     # the harness's copy: nothing it does reaches the tool's own worlds

    # 3. every non-candidate and control arm, twice per instance; the first cause of a void stops the arms
    before = NON_CANDIDATE + CONTROL_ARMS
    runs: dict = {arm: {} for arm in before}
    differ, failed, mismatched, foreign, malformed, reruns, problems = [], [], [], [], [], [], []
    unisolated: list = []
    for iid, world in ([] if prefix_failed else worlds.items()):
        for arm in before:
            got, failures = [], 0
            while len(got) < 2 and failures < 2 and not malformed:
                try:
                    result = timed(arm, theirs_worlds[iid])
                    if not isinstance(result, Mapping):
                        raise TypeError(f"returned a {type(result).__name__}, not a mapping")
                except Exception as exc:     # an arm's failure is rerun once, then voids the look
                    failures += 1
                    reruns.append({"arm": arm, "instance": iid,      # a free text: no personal data (seal.scrub)
                                   "error": seal.scrub(f"{type(exc).__name__}: {exc}")})
                    continue
                try:
                    got.append((dict(result), _sha(seal.canonical(dict(result)))))
                except (TypeError, ValueError) as exc:   # not JSON: deterministic, its own cause, never a rerun
                    malformed.append(f"{arm} on {iid}: its result is not JSON ({type(exc).__name__}: {exc})")
            if malformed:
                break
            if failures >= 2:
                failed.append(f"{arm} on {iid}")
                break
            runs[arm][iid] = got[0][0]
            if got[0][1] != got[1][1]:
                differ.append(f"{arm} on {iid}")
            if got[0][0].get("evidence_digest") != delivered[iid]:
                mismatched.append(f"{arm} on {iid}")
            foreign += [f"{arm} on {iid}: {w}" for w in imports_differ(got[0][0])]
            if got[0][0].get("isolation") != isolated:          # Correction 45: started in isolated mode
                unisolated.append(f"{arm} on {iid} did not start in the isolated mode of Correction 45 "
                                  f"({got[0][0].get('isolation')!r})")
            if differ or mismatched or foreign or unisolated:
                break
        if failed or differ or mismatched or foreign or malformed or unisolated:
            break
    problems += [f"{p} has no prefix property" for p in prefix_failed] + mismatched + foreign + malformed + unisolated
    private = ctx["thresholds"]                  # the tool's own copy: the harness gets a read-only one
    context = Context(**{**ctx, "thresholds": read_only(private)}, worlds=MappingProxyType(theirs_worlds))

    # 4. the checks on those arms: this tool's own and the harness's; P1's admissibility and its margins
    own = {"prefix": _count_control(len(prefix_failed)), "repeat": _count_control(len(differ)),
           "rerun": _count_control(len(failed)), "digests": _count_control(len(mismatched)),
           "imports": _count_control(len(foreign)), "results": _count_control(len(malformed)),
           "isolation": _count_control(len(unisolated)), "tool_imports": _count_control(len(loaded_here())),
           "margins": _count_control(0), "registered": _count_control(0),
           "V10": _count_control(len(audit["leaks"]) + (0 if audit["scope_tested"] else 1))}
    controls, admissibility = dict(own), {}
    if not any(own[k]["estimate"] for k in ("prefix", "repeat", "rerun", "digests", "imports", "results",
                                            "isolation", "tool_imports")):
        try:
            theirs = dict(harness.controls(context, runs))
            clash = sorted(set(theirs) & set(own))
            if clash:
                raise ValueError(f"the harness named its controls like this tool's own: {', '.join(clash)}")
            controls.update(theirs)
            owed = [n for n in dict.fromkeys(REGISTERED_CONTROLS + (REHEARSAL_CONTROLS if ctx["rehearsal"] else ())
                                             + tuple(n for n in harness.control_names if n not in REHEARSAL_CONTROLS))
                    if n not in theirs]          # pass 10d, E-23: declared but not returned (10e: any declared one)
            if owed:
                controls["registered"] = _count_control(len(owed))
                problems += [f"the harness did not return the "
                             f"{'registered' if n in REGISTERED_CONTROLS + REHEARSAL_CONTROLS else 'declared'} "
                             f"control {n}" for n in owed]
            wrong = _wrong_margins(theirs, {n: "control" for n in theirs}, private)    # Correction 40, item 1
            if wrong:
                controls["margins"] = _count_control(len(wrong))
                problems += wrong
        except Exception as exc:             # a harness that cannot evaluate its controls voids the look
            controls["harness controls"] = _count_control(1)
            problems.append(f"controls: {type(exc).__name__}: {exc}")
        try:
            p1 = dict(harness.admissibility(context, runs))
            wrong = _wrong_margins(p1, {n: (c.get("kind") if isinstance(c, Mapping) else None) for n, c in p1.items()
                                        if isinstance(c, Mapping) and c.get("kind") in rule.KINDS},
                                   private)
            if wrong:
                controls["margins"] = _count_control(controls["margins"]["estimate"] + len(wrong))
                problems += [f"P1: {w}" for w in wrong]
            admissibility = {"P1": p1}
        except Exception as exc:             # without P1's own figures its admissibility cannot be decided: void
            admissibility = {"P1": None}
            problems.append(f"admissibility: {type(exc).__name__}: {exc}")
    extra = loaded_here()                    # again after the harness's own callbacks, before the valid line
    controls["tool_imports"] = _count_control(len(extra))
    problems += [f"the tool's process loaded the product module {name} during the run" for name in extra]
    header = {"look": ctx["look"], "opens": ctx["opens"]}
    drawn_set = {"n": sizes, "instances": list(worlds), "reruns": reruns,
                 "set_digest": draws.set_digest(list(worlds.values())), "evidence_digests": delivered}
    written: dict = {}

    def on_valid(status):                    # 5. the valid line, before anything of the candidate is read
        written["set"] = write({"event": "valid", **header, "controls": encoded(controls), "comparators": status,
                                "admissibility": {k: encoded(v) for k, v in admissibility.items()},
                                "expected": harness.expected, **drawn_set,
                                "arm_digests": {arm: _sha(seal.canonical(r)) for arm, r in runs.items()}})

    # 6. only then the candidate, its ablations and the placebo-grid arm, once per instance, and the conditions
    seen: dict = {}

    def candidate():
        for arm in CANDIDATE:
            runs[arm] = {}
            for iid, world in worlds.items():
                result = timed(arm, theirs_worlds[iid])
                if not isinstance(result, Mapping) or result.get("evidence_digest") != delivered[iid]:
                    raise ValueError(f"{arm} on {iid} returned no mapping or was delivered other readings")
                wrong = imports_differ(result)
                if wrong:
                    raise ValueError(f"{arm} on {iid} imported modules that are not the freeze's: {wrong[0]}")
                try:                         # a candidate arm's result that is not JSON is the candidate's fault
                    seal.canonical(dict(result))
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"{arm} on {iid}: its result is not JSON ({exc})") from None
                got = result.get("isolation")
                if got != isolated:
                    keys = sorted(k for k in set(isolated) | set(got) if got.get(k) != isolated.get(k)) \
                        if isinstance(got, Mapping) else []
                    if keys == ["numpy"]:            # the candidate's fault all the same (pass 10c): the cause kept
                        seen["environment"] = [f"{arm} on {iid}: its numpy is not the tool's"]
                        raise ValueError(f"{arm} on {iid}: its numpy is not the tool's (the arm's child loaded "
                                         "another numpy than the one the tool drew the set with)")
                    raise ValueError(f"{arm} on {iid} did not start in the isolated mode of Correction 45"
                                     + (f" ({', '.join(keys)} differ)" if keys else ""))
                runs[arm][iid] = dict(result)
        if pinned_list is not None:          # a look: M1 may import no product module the open line did not pin
            extra = sorted(set(pinned.reported(repo, commit, runs["M1"], SOURCE)) - set(pinned_list))
            if extra:
                raise ValueError(f"M1 imported product modules the open line does not pin ({', '.join(extra[:3])}): "
                                 "the rehearsal at the freeze did not load them (Correction 45)")
        differences = _differences(harness.differences(context, runs), worlds)
        ident = _identity(harness.identity(context, runs), worlds)
        found = harness.conditions(context, runs)
        if isinstance(found, Mapping):
            given = sorted(set(found) & (set(GAINS) | {IDENTITY}))
            if given:
                raise ValueError(f"the harness gave the conditions {', '.join(given)}; the tool computes them from "
                                 "the paired differences and the identity digests (Corrections 41 and 42)")
            wrong = _wrong_margins(found, {n: k for n, (k, _) in spec.items()}, private)
            if wrong:
                raise ValueError(f"a margin that is not the thresholds file's: {wrong[0]}")
            mixed = _mixed(worlds)
            mine_ = computed(differences, ident, mixed, ctx["alpha"], ctx["bootstrap_seed"], private["fixed"])
            found = {**found, **mine_["conditions"]}
            seen["spreads"] = mine_["spreads"]
            seen["figures"] = {"differences": {c: dict(zip(mixed, d)) for c, d in differences.items()}, **ident}
        seen["conditions"] = found
        extra = loaded_here()                # the end of the run: after the candidate and the harness's callbacks
        if extra:
            raise ValueError(f"the tool's process loaded product modules during the run ({', '.join(extra[:3])}): "
                             "only the arms' children may run the product")
        return found

    verdict = rule.decide(controls, candidate, harness.expected, COMPARATORS, comparator_results=admissibility,
                          on_valid=on_valid)
    if not verdict.candidate_read:           # void: the line says which controls failed, then a void result
        written["set"] = write({"event": "void", **header, "failed": list(verdict.decided_by),
                                "reasons": seal.scrub(safe(verdict.reasons)), "problems": seal.scrub(safe(problems)),
                                "controls": encoded(controls),
                                **drawn_set})

    # 7. the verdict, the spreads, the output file, the 7-day limit again, the result (or abandon) line
    conditions, spreads, figures = {}, None, None
    if verdict.candidate_read and verdict.fault is None:
        conditions = encoded(seen["conditions"])
        spreads, figures = seen["spreads"], seen["figures"]
    word = verdict.verdict
    if ctx["replication"] and word not in ("supported", "void"):
        word = NOT_REPLICATED
    descriptive = None
    if harness.describe is not None:
        try:                                 # descriptive only: its failure or a non-JSON answer is recorded
            descriptive = seal.scrub(safe(harness.describe(context, runs, verdict.as_dict())))
        except Exception as exc:
            descriptive = {"failed": seal.scrub(f"{type(exc).__name__}: {exc}")}
    try:                                     # Correction 45: what this run loaded and what its M1 arm reported
        product = pinned.record(pins["product_sha256"], pinned.reported(repo, commit, runs.get("M1", {}), SOURCE))
    except Refused as exc:
        product = {"loaded": sorted(pins["product_sha256"]), "m1": None, "sha256": None,
                   "refused": seal.scrub(str(exc))}
    pins = {**pins, "product_sha256": pinned_list if pinned_list is not None else (
        product["sha256"] if product["sha256"] is not None else pins["product_sha256"])}
    # the output is committed and pushed: every free text in it goes through seal.scrub (pass 10e); `system` and
    # `entry` are built without personal data, and `set` is the line as written
    output = seal.canonical({"look": ctx["look"], "opens": ctx["opens"], "rehearsal": ctx["rehearsal"],
                             "set": written["set"], "verdict": seal.scrub(safe(verdict.as_dict())), "word": word,
                             "expected": harness.expected, "conditions": conditions, "controls": encoded(controls),
                             "admissibility": {k: encoded(v) for k, v in admissibility.items()}, "reruns": reruns,
                             "audit": safe(audit), "problems": seal.scrub(safe(problems)), "spreads": spreads,
                             "figures": figures, "product_files": product, "runtime": pinned.runtime(),
                             "descriptive": descriptive, "environment": seal.scrub(seen.get("environment", [])),
                             "entry": came, "system": pinned.system(),
                             "cpu": {"measure": "CPU seconds (user plus system) of the child processes each run_arm "
                                                "call ran and reaped (getrusage RUSAGE_CHILDREN in the tool's process); "
                                                "never wall time (Q32)", "cap_seconds": cap,
                                     "arms": {a: {"runs": len(v), "total_seconds": math.fsum(v),
                                                  "max_seconds": max(v)} for a, v in sorted(cpu.items())}}})
    with out.open("xb") as fh:
        fh.write(output)
    if deadline is not None and clock() > deadline:      # Corrections 14 and 28: no result line; the output is kept
        still(mine)
        line = seal.abandon_look(ctx["opens"], note="past the 7-day limit before the result line (Correction 28)",
                                 output=out, repo=repo, clock=clock)
        return {"set": written["set"], "result": None, "abandon": line, "output": str(out)}
    result = write({"event": "result", **header, "mechanism": ctx["mechanism"], "mode": MODE, "verdict": word,
                    "decided_by": list(verdict.decided_by), "conditions": conditions, "n": sizes,
                    "alpha": ctx["alpha"], "pins": pins,
                    "scope_of_claim": {"worlds": SCOPE_OF_CLAIM, "generator": {
                        rel: sha for rel, sha in pins["harness_sha256"].items()
                        if rel.startswith(seal.GENERATOR_NAME + "/")}},
                    **({"replicates": replicates} if replicates is not None else {}),
                    "output_sha256": _sha(output)})
    return {"set": written["set"], "result": result, "abandon": None, "output": str(out)}


# ---- re-drawing a look's set (seal.verify, seal.open) ----------------------------------------------------------

def set_digest_of(domain: Domain, sizes: Mapping) -> str:
    """The digest of the set of these sizes drawn in this domain (draws.set_digest, instances in drawn order)."""
    worlds = []
    for iid in instances_of(sizes):
        family, index = iid.rsplit("/", 1)
        worlds.append(draws.draw(domain, family, int(index)))
    return draws.set_digest(worlds)


def redraw_problems(line: Mapping, opened: Mapping, *, repo=REPO) -> list[str]:
    """What does not hold when the set a valid or void line records is drawn again from the look's seed (ARCHITECTURE
    16.4, PREREGISTRATION 11 item 6): the line intact, the same numpy, and the verifier's numpy the one its arms would
    run (pinned.one_numpy, whose sentence is the problem), the generator running here the freeze's, the
    instance list the one its sizes give, and the set's digest the recorded one."""
    if seal.line_digest(dict(line)) != line.get("digest"):
        return [f"the {line.get('event')} line was altered after it was written"]
    if opened.get("numpy") != np.__version__:
        return [f"numpy is {np.__version__} here and {opened.get('numpy')!r} in the open line: the set is "
                "re-drawn with the line's"]
    try:
        pinned.one_numpy()                   # the verifier's numpy is the one its arms would run (pass 10b)
    except Refused as exc:
        return [f"the set is not drawn again here: {exc}"]
    differ = running_differs(seal.GENERATOR_NAME, opened.get("generator") or {})
    if differ or not opened.get("generator"):
        return [f"the generator running here is not the freeze's ({', '.join(differ[:3])}): the set cannot be "
                "re-drawn here"]
    sizes = line.get("n")
    try:
        if not isinstance(sizes, Mapping) or draws.look_sizes(sizes.get("B-mixed"), sizes.get("B-sparse")) != sizes:
            return ["the line's sizes are not a look's sizes"]
    except (ValueError, TypeError) as exc:
        return [f"the line's sizes are not a look's sizes: {exc}"]
    if instances_of(sizes) != line.get("instances"):
        return ["the line's instance list is not the one its sizes give"]
    if set_digest_of(Domain.sealed(opened["digest"], repo=repo), sizes) != line.get("set_digest"):
        return ["the set drawn again from the seed does not have the digest the line recorded"]
    return []


# ---- the command line (pass 10d) ------------------------------------------------------------------------------------
#
#   python -I -m neuroscifi.acceptance.mcs.final rehearse --look NAME --mechanism NAME --ledger SCRATCH.jsonl
#          --beacon rehearsal --freeze COMMIT --out OUTPUT.json [--repo PATH] [--replay]
#   python -I -m neuroscifi.acceptance.mcs.final look --line DIGEST --ledger REPO/docs/quality/evidence/mcs_final_uses.jsonl
#          --beacon ROUND --freeze COMMIT --out OUTPUT.json [--repo PATH]
#
# Nothing runs by accident: the ledger, the beacon and the freeze are always given, and each must be the one the run
# would use anyway (a rehearsal: a scratch ledger outside the checkout, the public rehearsal seed, HEAD; a look: the
# look ledger, the open line's round, the open line's freeze), or the run is refused before anything is written. A
# rehearsal's lines carry "rehearsal": true and "opens": null, so none of them is a line a look reads (_closing).
# Before either: the interpreter is in isolated mode (-I: no PYTHONPATH, no user site, no current directory on the
# path), the process holds no product module but TOOL_PRODUCT (the absolute "tool_imports" check: from the
# interpreter's start, which only this entry point can see), and no stray copy of the worlds package can be found
# (pinned.stray_worlds, the critic's ruling Q15). What it checked is written in the output under `entry`.
REHEARSAL_BEACON = "rehearsal"


def _isolated() -> bool:
    return bool(sys.flags.isolated)


def entry_checks(repo: Path, roots=None) -> dict:
    """The entry point's refusals (above), in order; returns what it checked, for the output's `entry`."""
    if not _isolated():
        raise Refused("run the look tool as `python -I -m neuroscifi.acceptance.mcs.final ...`: in isolated mode "
                      "nothing of the shell's PYTHONPATH, user site or current directory reaches it")
    extra = sorted(_product_modules() - set(TOOL_PRODUCT))
    if extra:
        raise Refused(f"the tool's process holds product modules before it starts ({', '.join(extra[:3])}): only "
                      f"{', '.join(TOOL_PRODUCT)} may be loaded; run it as its own command, not from a script")
    # the repository and the running checkout are walked too (pass 10e, the review's finding 5): only the frozen
    # package's own directory and git's object store are skipped, so a copy under a worktree or a build directory
    # inside the checkout is found (the child could read it: contained() hides only the frozen one)
    roots = [*pinned.stray_roots(), str(repo), str(SOURCE)] if roots is None else [str(r) for r in roots]
    keep = [p for top in {repo, SOURCE} for p in (top / seal.GENERATOR_NAME, top / ".git")]
    strays = pinned.stray_worlds(roots, keep=keep)
    if strays:
        raise Refused(f"a copy of the worlds package other than the frozen one lies at {strays[0]}"
                      + (f" (and {len(strays) - 1} more)" if len(strays) > 1 else "")
                      + ": remove every copy before a rehearsal or a look (the critic's ruling Q15), then run again")
    return {"stray_roots": len(set(roots)), "namespaces": pinned.namespaces()}   # a count: the paths are personal


def _harness_at(repo: Path, commit: str):
    """The registered harness (controls.harness), with the planted-gain factor of the thresholds file at the freeze."""
    from . import controls                    # imported here: the harness lane's module, not this tool's
    raw = seal._frozen(repo, commit, thresholds.NAME)
    try:
        blend = seal.strict_json(raw)["chosen"]["blend"]
    except (TypeError, ValueError, KeyError):
        raise Refused(f"{thresholds.NAME} at the freeze gives no chosen.blend for the harness") from None
    return controls.harness(blend=blend)


def main(argv=None, *, build=None, roots=None, clock=time.time) -> int:
    """The command line (above). `build(repo, commit)`, `roots` and `clock` are for tests: by default the registered
    harness, pinned.stray_roots() with the repository and the running checkout (entry_checks), and the time."""
    import argparse
    parser = argparse.ArgumentParser(prog="python -I -m neuroscifi.acceptance.mcs.final")
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("rehearse", help="the rehearsal, into a scratch ledger outside the checkout")
    r.add_argument("--look", required=True)
    r.add_argument("--mechanism", required=True)
    r.add_argument("--replay", action="store_true")
    k = sub.add_parser("look", help="THE look, at a completed open line")
    k.add_argument("--line", required=True)
    for p in (r, k):
        p.add_argument("--ledger", required=True)
        p.add_argument("--beacon", required=True)
        p.add_argument("--freeze", required=True)
        p.add_argument("--out", required=True)
        p.add_argument("--repo", default=str(REPO))
    args = parser.parse_args(argv)
    repo = Path(args.repo).resolve()
    try:
        entry = entry_checks(repo, roots)
        make = build or _harness_at
        if args.command == "rehearse":
            if args.beacon != REHEARSAL_BEACON:
                raise Refused(f"a rehearsal draws from the public rehearsal seed: --beacon {REHEARSAL_BEACON} (a beacon "
                              "round is a look's)")
            head = seal._commit(repo, "HEAD")
            if args.freeze != head:
                raise Refused(f"--freeze {args.freeze} is not HEAD ({head}): a rehearsal runs at the freeze checked out")
            done = rehearse(args.look, make(repo, head), mechanism=args.mechanism, ledger=args.ledger, out=args.out,
                            repo=repo, clock=clock, replay=args.replay, entry=entry)
        else:
            if Path(args.ledger).resolve() != repo / seal.LEDGER_NAME:
                raise Refused(f"a look writes the look ledger {repo / seal.LEDGER_NAME}, not {args.ledger}")
            rows = seal.read_ledger(repo / seal.LEDGER_NAME)
            row = seal._find_open([r for r in rows if r.get("event") != "complete"], args.line)
            if not args.beacon.isdigit() or int(args.beacon) != row.get("round"):
                raise Refused(f"--beacon {args.beacon} is not the round {row.get('round')} the open line commits to")
            if args.freeze != row.get("freeze_commit"):
                raise Refused(f"--freeze {args.freeze} is not the open line's freeze ({row.get('freeze_commit')})")
            done = look(args.line, make(repo, row["freeze_commit"]), out=args.out, repo=repo, clock=clock, entry=entry)
    except Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({k: (v.get("digest") if isinstance(v, Mapping) else v) for k, v in done.items()}, sort_keys=True))
    return 0


__all__ = ["ABANDON_AFTER", "CANDIDATE", "COMPARATORS", "CONTROL_ARMS", "Context", "Harness", "MODE",
           "NON_CANDIDATE", "NOT_REPLICATED", "OWN_CONTROLS", "P1_ADMISSIBLE_IF", "PREFIX_HORIZONS",
           "REGISTERED_CONTROLS", "REHEARSAL_CONTROLS", "Refused", "entry_checks", "instances_of", "main", "look", "pins_at", "redraw_problems", "rehearse", "running_differs",
           "set_digest_of"]

if __name__ == "__main__":
    from neuroscifi.acceptance.mcs import final as _final     # one copy of this module, the package's
    raise SystemExit(_final.main())
