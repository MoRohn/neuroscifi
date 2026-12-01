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
     nothing is replaced. At the first cause of a void no further arm runs.
  4. The harness's controls and P1's own conditions (its admissibility), decided by rule.decide before anything of
     the candidate is read. A control or a P1 condition whose margin is not the file's voids the look ("margins").
  5. A ledger line "valid" (written by rule.decide's on_valid, so before the candidate), or "void" with the failed
     controls.
  6. Only after "valid": the candidate, its ablations and the placebo-grid arm (CANDIDATE: M1, A1, A2, XG), once
     each per instance, then the harness's paired differences, from which this tool computes the gain conditions and
     their spreads (Correction 41), and the harness's other conditions. A run with another evidence digest or a
     module that is not the freeze's, missing or malformed differences, a condition whose margin is not the file's,
     or any other fault, is the candidate's ("unsupported" by the rule), never a void.
  7. rule.decide's verdict; the output file, with the spreads (the standard deviation of the per-instance paired
     differences on B-mixed against C1, C3, P2, W and P1, from which a second look's n is computed); the 7-day limit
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
                                                    process imported (Correction 17).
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
                                       as GAINS; recorded in the valid line. The comparators and their roles are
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
import math
from pathlib import Path
import time
from types import MappingProxyType

import numpy as np

from . import confirmation, rule, seal, stats, thresholds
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
OWN_CONTROLS = ("prefix", "repeat", "rerun", "digests", "imports", "margins", "V10")   # PREREGISTRATION 10; Plan 9.4
MODE = "propose"                       # PREREGISTRATION 1: the claim covers mode propose only
ABANDON_AFTER = 7 * 86_400             # PREREGISTRATION 7 (Beacon and seal) and 11: abandoned 7 days after the round
PREFIX_HORIZONS = (14, 30)             # PREREGISTRATION 7 (Horizon): 14 and 30 cycles are read from the same run
NOT_REPLICATED = "not_replicated"                 # PREREGISTRATION 9, Correction 11
REPLICATION_MAY_CHANGE = "docs/"                  # PREREGISTRATION 9, Correction 4; ARCHITECTURE 16.6
RULE_NAME = "src/neuroscifi/acceptance/mcs/rule.py"
HARNESS_NAME = "src/neuroscifi/acceptance/mcs"
PACKAGE_NAME = "src/neuroscifi"                   # the modules an arm reports it imported live here (Correction 17)
# ARCHITECTURE 12.4 item 5 and PREREGISTRATION Correction 39: every module of src/neuroscifi/mcs/ that the mechanism
# imports (the package's __init__ is loaded with any of them), and instance/beliefs.py. lifecycle, homeostasis and
# sentinel join when they are built: tests/acceptance/test_mcs_final.py holds this list to the mechanism's imports.
PRODUCT_FILES = tuple(f"src/neuroscifi/{p}" for p in (
    "mcs/__init__.py", "mcs/contracts.py", "mcs/registry.py", "mcs/plasticity.py", "instance/beliefs.py"))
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
    expected: Mapping
    describe: Callable | None = None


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
                      "expected)")
    for name in ("run_arm", "controls", "admissibility", "conditions", "differences"):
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
    try:
        seal.canonical(dict(harness.expected))
    except (TypeError, ValueError):
        raise Refused("the harness's expected conditions are not JSON: they are written in the valid line") from None
    return spec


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
    for rel in filter(None, out.stdout.decode().split("\0")):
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


def pins_at(repo: Path, commit: str, thresholds_sha256: str, *, running: bool = True) -> dict:
    """The result line's `pins` for a freeze: the product files of ARCHITECTURE 12.4, the rule, the thresholds file
    and every file of the measurement package, hashed at the commit. Refused when one is not in the freeze, or (with
    `running`) when the measurement code running here is not the freeze's."""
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
    return {"product_sha256": {rel.removeprefix("src/"): sha(rel) for rel in PRODUCT_FILES},
            "rule_sha256": sha(RULE_NAME), "thresholds_sha256": thresholds_sha256, "harness_sha256": harness}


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


SECOND_LOOK_REPAIRABLE = (HARNESS_NAME + "/", "tests/acceptance/test_mcs_", "scripts/bench_mcs_")
# ARCHITECTURE 16.6: after a VOID first look the new freeze may also differ in "the harness repair a void required".
# Read here as the measurement package (but never the generator or the rule, Correction 39 and PREREGISTRATION 10),
# its tests and the harness's scripts.


def _moved(repo: Path, older: str, newer: str) -> list[str]:
    diff = seal._git(repo, "diff", "--name-only", "-z", older, newer, "--")
    if diff.returncode != 0:
        raise Refused("git could not compare the two freezes")
    return [p for p in diff.stdout.decode().split("\0") if p]


def admit(repo, commit: str, look: str, mechanism: str, rows: list, *, rehearsal=None) -> dict:
    """Every refusal that depends only on the freeze and the ledger, in one place (the review's HIGH 2), run by `seal
    open`, by `look` (on the ledger before the open line, so with the same answer) and by `rehearse`:
      - the look's name in the preregistered order (Correction 40): the first look only while the mechanism has no
        open line, the second only after the first's open line, a replication only after its base's;
      - the thresholds file (thresholds.check), the pins at the freeze (pins_at: the rule and every product file in
        it, the measurement code running here the freeze's) and the confirmation file (confirmation.check);
      - for a replication: the freeze differs from the repeated look's only under docs/, and the product files hash
        as that look's result line pinned (its thresholds file is compared in thresholds.check);
      - for a second look (the review's HIGH 5; ARCHITECTURE 16.6, Corrections 4 and 39): the product files and the
        rule hash as the first look's result line pinned, the generator is the first open line's, and the freeze
        differs from the first look's only under docs/, and after a void first look also in
        SECOND_LOOK_REPAIRABLE (never the generator or the rule);
      - with `rehearsal` = (scratch ledger, output): the rehearsal record (seal.rehearsal_record).
    Returns {"thresholds", "pins", "confirmation", "rehearsal", "replicates"}."""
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
    if t["role"] == "second":
        first = next(r for r in opened.values() if r.get("digest") == earlier.get("opens"))
        if (earlier.get("pins") or {}).get("rule_sha256") != pins["rule_sha256"]:
            raise Refused("a second look keeps the rule: rule.py differs from the first look's")
        if seal._generator_at(repo, commit) != first.get("generator"):
            raise Refused("once a first look has been opened the generator is not changed (Correction 39): its files "
                          "differ from the first look's open line")
        allowed = (REPLICATION_MAY_CHANGE,) + (SECOND_LOOK_REPAIRABLE if earlier.get("verdict") == "void" else ())
        moved = [p for p in _moved(repo, first["freeze_commit"], commit)
                 if not p.startswith(allowed) or p.startswith(seal.GENERATOR_NAME + "/") or p == RULE_NAME]
        if moved:
            raise Refused(f"the second look's freeze differs from {first.get('look')}'s in ({', '.join(moved[:3])}): "
                          "only documents, the second look's n and, after a void, the harness repair it required may "
                          "change (ARCHITECTURE 16.6)")
    if earlier is not None and (earlier.get("pins") or {}).get("product_sha256") != pins["product_sha256"]:
        raise Refused("a second look or a replication tests the same frozen mechanism: its product files differ from "
                      "the earlier look's")
    confirmed = confirmation.check(repo, commit, look, mechanism, rows, t, pins)
    record = None if rehearsal is None else seal.rehearsal_record(repo, commit, look, t, pins, *rehearsal)
    return {"thresholds": t, "pins": pins, "confirmation": confirmed, "rehearsal": record, "replicates": replicates}


# ---- the look and the rehearsal ------------------------------------------------------------------------------------

def look(open_digest: str, harness: Harness, *, out, repo=REPO, clock=time.time) -> dict:
    """THE look at a completed open line (module docstring). Returns {"set": the valid or void line, "result": the
    result line (or None), "abandon": the abandon line written at the second 7-day check (or None), "output": the
    output file's path}."""
    repo = Path(repo).resolve()
    ledger = repo / seal.LEDGER_NAME
    spec = _harness(harness)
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
                    replicates, repo, freeze, ledger, out, clock, still, deadline, t["audit_z"])


def rehearse(look_name: str, harness: Harness, *, mechanism: str, ledger, out, repo=REPO, clock=time.time) -> dict:
    """The rehearsal of EVALUATION_PLAN 10 step 9 and ARCHITECTURE 16.5: the whole look, candidate included, on the
    freeze's public rehearsal seed (HEAD, which must be a clean tree), into a scratch ledger outside the checkout,
    with n and every threshold from the thresholds file at HEAD. Its lines carry "rehearsal": true and "opens": null;
    it may be repeated. `seal open` checks its record."""
    repo = Path(repo).resolve()
    spec = _harness(harness)
    out = _output(out, repo)
    ledger = Path(ledger).resolve()
    if ledger.is_relative_to(repo) or ledger.is_relative_to(SOURCE):
        raise Refused("a rehearsal writes a scratch ledger outside the checkout, never the look ledger")
    mechanism = seal._words(mechanism, "the mechanism")
    commit = seal._commit(repo, "HEAD")
    seal._clean_and_frozen(repo, commit)
    admitted = admit(repo, commit, look_name, mechanism, seal.read_ledger(repo / seal.LEDGER_NAME))
    t, pins = admitted["thresholds"], admitted["pins"]
    _margins_known(spec, t["data"])
    prereg = seal._frozen(repo, commit, seal.PREREGISTRATION_NAME)
    seed = seal.derive_seed(commit, _sha(prereg), look_name + REHEARSAL_SUFFIX, REHEARSAL_RANDOMNESS)
    context = dict(look=look_name, opens=None, mechanism=mechanism, alpha=t["alpha"],
                   replication=t["role"] == "replication", rehearsal=True, bootstrap_seed=stats.bootstrap_seed(seed),
                   thresholds=t["data"])

    def still(mine):
        """The scratch ledger checked as the look's ledger is: our lines last, matched by digest."""
        now = seal.read_ledger(ledger) if mine else []
        if [r.get("digest") for r in now[len(now) - len(mine):]] != [m["digest"] for m in mine]:
            raise Refused("the scratch ledger changed during the rehearsal")
    return _conduct(context, harness, spec, Domain.rehearsal(commit, _sha(prereg), look_name), "public", t["sizes"],
                    pins, None, repo, commit, ledger, out, clock, still, None, t["audit_z"])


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


def _differences(found, worlds: Mapping) -> dict:
    """The harness's paired differences, checked (PREREGISTRATION 8, Correction 41): {comparator: [difference per
    B-mixed instance, in instance order]} for C1, C3, P2, W and P1 (P1's whether or not it is admissible), each a
    finite number, the comparator's loss minus M1's (PREREGISTRATION 3). ValueError when they are missing or
    malformed: after the valid line that is the candidate's fault ("unsupported")."""
    mixed = sorted(i for i in worlds if i.startswith("B-mixed/"))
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


def _gain(d: list, alpha: float, seed: int, fixed: Mapping, *, unchanged: bool) -> dict:
    """A gain condition from its paired differences (PREREGISTRATION 8, Correction 41): the estimate is their mean;
    the bounds are the more conservative of the paired-t and the BCa bound (PREREGISTRATION 9; stats.
    conservative_bounds, fixed.resamples resamples, the look's bootstrap seed), at two-sided `alpha`, i.e. one-sided
    bounds at alpha / 2 on each side (PREREGISTRATION 9: the look's level, 0.05 for a replication); the margin is delta.
    Against C1 it also reports `unchanged`, the share of instances whose difference is exactly 0: the instances in
    which M1 applied no revision, whose arithmetic is C1's bit for bit (PREREGISTRATION 1 and 9)."""
    lower, upper = stats.conservative_bounds(d, 1.0 - alpha, "two", resamples=fixed["resamples"], seed=seed)
    out = {"kind": "gain", "estimate": math.fsum(d) / len(d), "lower": lower, "upper": upper,
           "margin": fixed["delta"], "direction": "higher"}
    if unchanged:
        out["unchanged"] = sum(1 for v in d if v == 0.0) / len(d)
    return out


def instances_of(sizes: Mapping) -> list[str]:
    """The instance ids of a set of these sizes, in drawn order: each family's indices 0..n-1 (nothing is replaced,
    Correction 27)."""
    return [f"{f}/{i}" for f in draws.FAMILIES for i in range(sizes.get(f, 0))]


def _conduct(ctx: dict, harness: Harness, spec: dict, domain: Domain, kind: str, sizes: dict, pins: dict,
             replicates, repo: Path, commit: str, ledger: Path, out: Path, clock, still, deadline, audit_z) -> dict:
    mine: list[dict] = []

    def write(entry):
        entry = {**entry, "at": seal._iso(math.floor(clock()))}
        if ctx["opens"] is None:
            entry["rehearsal"] = True
            entry["freeze_commit"] = commit          # Correction 40: a rehearsal's lines record their freeze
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
    differ, failed, mismatched, foreign, reruns, problems = [], [], [], [], [], []
    for iid, world in ([] if prefix_failed else worlds.items()):
        for arm in before:
            got, failures = [], 0
            while len(got) < 2 and failures < 2:
                try:
                    result = harness.run_arm(arm, theirs_worlds[iid])
                    if not isinstance(result, Mapping):
                        raise TypeError(f"returned a {type(result).__name__}, not a mapping")
                    got.append((dict(result), _sha(seal.canonical(dict(result)))))
                except Exception as exc:     # an arm's failure is rerun once, then voids the look
                    failures += 1
                    reruns.append({"arm": arm, "instance": iid, "error": f"{type(exc).__name__}: {exc}"})
            if failures >= 2:
                failed.append(f"{arm} on {iid}")
                break
            runs[arm][iid] = got[0][0]
            if got[0][1] != got[1][1]:
                differ.append(f"{arm} on {iid}")
            if got[0][0].get("evidence_digest") != delivered[iid]:
                mismatched.append(f"{arm} on {iid}")
            foreign += [f"{arm} on {iid}: {w}" for w in imports_differ(got[0][0])]
            if differ or mismatched or foreign:
                break
        if failed or differ or mismatched or foreign:
            break
    problems += [f"{p} has no prefix property" for p in prefix_failed] + mismatched + foreign
    private = ctx["thresholds"]                  # the tool's own copy: the harness gets a read-only one
    context = Context(**{**ctx, "thresholds": read_only(private)}, worlds=MappingProxyType(theirs_worlds))

    # 4. the checks on those arms: this tool's own and the harness's; P1's admissibility and its margins
    own = {"prefix": _count_control(len(prefix_failed)), "repeat": _count_control(len(differ)),
           "rerun": _count_control(len(failed)), "digests": _count_control(len(mismatched)),
           "imports": _count_control(len(foreign)), "margins": _count_control(0),
           "V10": _count_control(len(audit["leaks"]) + (0 if audit["scope_tested"] else 1))}
    controls, admissibility = dict(own), {}
    if not any(own[k]["estimate"] for k in ("prefix", "repeat", "rerun", "digests", "imports")):
        try:
            theirs = dict(harness.controls(context, runs))
            clash = sorted(set(theirs) & set(own))
            if clash:
                raise ValueError(f"the harness named its controls like this tool's own: {', '.join(clash)}")
            controls.update(theirs)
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
                result = harness.run_arm(arm, theirs_worlds[iid])
                if not isinstance(result, Mapping) or result.get("evidence_digest") != delivered[iid]:
                    raise ValueError(f"{arm} on {iid} returned no mapping or was delivered other readings")
                wrong = imports_differ(result)
                if wrong:
                    raise ValueError(f"{arm} on {iid} imported modules that are not the freeze's: {wrong[0]}")
                runs[arm][iid] = dict(result)
        differences = _differences(harness.differences(context, runs), worlds)
        found = harness.conditions(context, runs)
        if isinstance(found, Mapping):
            given = sorted(set(found) & set(GAINS))
            if given:
                raise ValueError(f"the harness gave the gain conditions {', '.join(given)}; the tool computes them "
                                 "from the paired differences (Correction 41)")
            wrong = _wrong_margins(found, {n: k for n, (k, _) in spec.items()}, private)
            if wrong:
                raise ValueError(f"a margin that is not the thresholds file's: {wrong[0]}")
            found = {**found, **{name: _gain(differences[c], ctx["alpha"], ctx["bootstrap_seed"], private["fixed"],
                                             unchanged=c == "C1") for name, c in GAINS.items()}}
        seen["spreads"] = {c: stats.summary(d)["sd"] for c, d in differences.items()}
        seen["conditions"] = found
        return found

    verdict = rule.decide(controls, candidate, harness.expected, COMPARATORS, comparator_results=admissibility,
                          on_valid=on_valid)
    if not verdict.candidate_read:           # void: the line says which controls failed, then a void result
        written["set"] = write({"event": "void", **header, "failed": list(verdict.decided_by),
                                "reasons": verdict.reasons, "problems": safe(problems), "controls": encoded(controls),
                                **drawn_set})

    # 7. the verdict, the spreads, the output file, the 7-day limit again, the result (or abandon) line
    conditions, spreads = {}, None
    if verdict.candidate_read and verdict.fault is None:
        conditions = encoded(seen["conditions"])
        spreads = seen["spreads"]
    word = verdict.verdict
    if ctx["replication"] and word not in ("supported", "void"):
        word = NOT_REPLICATED
    descriptive = None
    if harness.describe is not None:
        try:                                 # descriptive only: its failure or a non-JSON answer is recorded
            descriptive = safe(harness.describe(context, runs, verdict.as_dict()))
        except Exception as exc:
            descriptive = {"failed": f"{type(exc).__name__}: {exc}"}
    output = seal.canonical({"look": ctx["look"], "opens": ctx["opens"], "rehearsal": ctx["rehearsal"],
                             "set": written["set"], "verdict": safe(verdict.as_dict()), "word": word,
                             "expected": harness.expected, "conditions": conditions, "controls": encoded(controls),
                             "admissibility": {k: encoded(v) for k, v in admissibility.items()}, "reruns": reruns,
                             "audit": safe(audit), "problems": safe(problems), "spreads": spreads,
                             "descriptive": descriptive})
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
    16.4, PREREGISTRATION 11 item 6): the line intact, the same numpy, the generator running here the freeze's, the
    instance list the one its sizes give, and the set's digest the recorded one."""
    if seal.line_digest(dict(line)) != line.get("digest"):
        return [f"the {line.get('event')} line was altered after it was written"]
    if opened.get("numpy") != np.__version__:
        return [f"numpy is {np.__version__} here and {opened.get('numpy')!r} in the open line: the set is "
                "re-drawn with the line's"]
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


__all__ = ["ABANDON_AFTER", "CANDIDATE", "COMPARATORS", "CONTROL_ARMS", "Context", "Harness", "MODE",
           "NON_CANDIDATE", "NOT_REPLICATED", "OWN_CONTROLS", "P1_ADMISSIBLE_IF", "PREFIX_HORIZONS", "PRODUCT_FILES",
           "Refused", "instances_of", "look", "pins_at", "redraw_problems", "rehearse", "running_differs",
           "set_digest_of"]
