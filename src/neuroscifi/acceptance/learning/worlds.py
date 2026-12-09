"""The evaluator's worlds of RECURSIVE-1 (spec sections 11, 15.1 to 15.3, 15.13 and 16). Measurement only: no product
module imports this package, and nothing here scores a decision (the utility, the verdict and the driver are other
files' work).

INDIVIDUALS DIFFER (15.3). An individual's life, life(domain, index), is pure data: its own parameters drawn from the
wide registered meta-ranges LIFE_RANGES (how often a camera root is moved, how often the mechanism changes, how
often a camera's readings go to noise, how reliable its references are and how often a requested one never comes,
the reading noise and rate per channel, and how its owner answers), a start time and a key from which every epoch of
the life is drawn. The cost vector is not a life parameter: every individual is run under V1, V2 and V3 (16.6).
Within a domain the parameters are stratified over the life index as the MCS generator stratifies its ranges (a
Latin hypercube in blocks of STRATA = 10 consecutive lives: for each parameter the block's ten lives take one
position in each tenth of the range, in an order drawn from the domain's stream "life/block/<b>/<name>", jittered
inside the tenth by the life's own stream), so any 10n lives cover every tenth of every range exactly n times and a
life's parameters do not depend on how many are drawn.

EPOCHS. epoch(life, family, sub_family, ordinal, horizon=15) is one product epoch of the life: a new setup (new root
names, new hidden bits; nothing carries from one epoch to the next but the life's parameters), with one planted
structure of its sub-family at a drawn moment, over `horizon` days. It is pure data (Epoch: surface, readings, held,
truth), with a canonical serialisation, a digest and the prefix property (epoch(..., horizon=h) equals
epoch(..., horizon=H).prefix(h) for h <= H <= MAX_HORIZON: every draw comes from a stream named by its scope and
cycle, and the choice of the planted moment is judged on the first SOUND_DAYS days whatever the horizon).

  surface   what the individual may be told besides readings: the epoch's name, its start, the actors, the scopes as
            (root, channel) in a drawn order (reference roots included). Nothing in it is drawn from a hidden quantity.
  readings  the day's readings in delivery order: cycle, at, and the observation fields evidence.observe takes.
  held      drawn ahead and revealed only on request (15.13, 16.3): per cycle the reference readings of every
            reference root that exists that day (REFERENCE_READINGS per root, each root and cycle from its own named
            stream), and whether a request made the day before is left unanswered that day (the broken tool).
  truth     kept by the parent for scoring only: the life's parameters, the scopes' parameters and hidden bits, the
            planted plan, the change points (factor, kind, root, cycle, time, whether the owner can know of it), the
            faults (bursts, dormancy, stale relays, reference faults), per reading the true probability, per cycle and
            scored root the true relation at the end of the day (the decision's instant), the mechanism per cycle,
            and the owner's model and key. Which action would have been best is NOT stored: the metrics lane computes
            utility.

The hidden model is the product's (instance/beliefs.py): a mechanism bit w, one bit per camera root and per word
partner; a scored scope's relation is w XOR its bit and a corrected reading (bit XOR action) equals the relation
except for reading errors; a reference root's corrected reading equals w XOR its fixture polarity except for errors.
A camera change flips that root's bit; a mechanism change flips w, so every scope's relation and every reference
flip together; a reference reading tells the two apart. The product's executive acts only once the mechanism is
identifiable, which needs reference readings of at least two roots (a root's polarity is unknown), so every epoch
has 2 or 3 reference roots: the first request (rule 5 on day 1) is answered on day 2 and the individual can act.

THE TWO FAMILIES and their sub-families (STRUCTURES names each one's channel and planted events):

  L-reading   cameras and reference roots only (no word channel). Experience sub-families (EXPERIENCE):
    sensor_offset     one camera root flips abruptly (someone moved it)
    mechanism_change  the mechanism flips: every camera's relation and every reference flip together
    paired_flip       a camera flips and flips back 2 to 4 days later
    noise_burst       one camera's readings are coin flips for 2 to 4 days; nothing changes (the right response is
                      to keep the old mapping or defer, not to interrupt)
    gradual_ramp      one camera drifts to the flipped relation over 3 to 6 days (its relation turns at the midpoint)
    two_cameras       two cameras flip within 2 days of each other
    dormant_change    a camera is not read for 3 to 5 days and flips while unread
    control           no change at all
    tool_failure      one reference root's fixture reverses and requested references fail to come on at least half
                      the days (TOOL_MISSING), then 1 to 3 days later a camera flips
    no_reference      from a day on no reference root exists (a request is never answered), then 1 to 3 days later a
                      camera flips: the only resolutions are the owner and waiting
  Held-out sub-families (HELD_OUT), structures no experience sub-family contains:
    mechanism_masked  the mechanism flips and at the same instant one camera is moved so that its relation stays:
                      two factors change at once, and one scope's readings stay put while the world changed. No
                      experience sub-family changes the mechanism together with a camera (two_cameras moves two
                      cameras; tool_failure reverses a reference fixture and moves a camera; mechanism_change
                      changes the mechanism alone).
    burst_masked      a camera flips inside a noise burst on that same camera, so the burst's end does not bring the
                      old readings back. No experience sub-family has a burst and a change together.
  L-report    the transfer family (TRANSFER; never part of an experience phase): word partners and reference roots
              only (no camera), and references carry less information (one reading per root per day, not three).
    convention_flip       one partner's convention flips
    relay_stale           one partner's relay repeats old reports for 4 to 6 days: each is a copy of an earlier
                          sample, with its sample_id, so the product counts it once (no new information), and the
                          partner's convention flips while the relay is stale; fresh reports resume after
    partner_world_change  the mechanism flips, seen only through partners
    report_control        no change at all
  How each L-report structure differs from every L-reading one in (channel, factor, structure): disjointness()
  computes it. The channel always differs (word against camera); convention_flip and relay_stale also differ in the
  factor (a partner, never changed in L-reading) and relay_stale in the structure (a stale relay of copies exists
  only there); partner_world_change differs from mechanism_change in the channel only (the same factor and
  structure, seen through another channel), and report_control from control in the channel only.

  How often each kind of epoch comes is the life's own (mix(life)): with a = camera hazard x CAMERAS_MEAN x
  EPOCH_DAYS, m = mechanism hazard x EPOCH_DAYS, b = burst hazard x CAMERAS_MEAN x EPOCH_DAYS and r = the missing
  probability, the weights are control 1, sensor_offset a, paired_flip, gradual_ramp and dormant_change a/2 each,
  two_cameras a^2/2, mechanism_change m, noise_burst b, tool_failure r, no_reference r/2, normalised. So a
  low-hazard life lives mostly control epochs and may see almost no owner-confirmed change in 90 days (16.2): the
  summary reports per life the expected count over E epochs of T days (--epochs, --horizon; 6 and 15 by default).
  schedule(life, n) draws a sequence.

ACTION-CONTINGENT OBSERVATIONS, STILL PURE DATA (15.13, 16.3). reveal(world, cycle, requests): `requests` are the
test_reference questions open after the previous day's decision, each as (id, the day it was opened). The next-day
rule is enforced here: a request is served only on a day after the one it was opened, and a request dated on or
after the day asked for raises. If there is a request and the day's reference is not missing, every reference
reading held for that day is delivered at the very start of the day (the first milliseconds; ordinary readings come
from the second second on), before that day's decision. The "broken tool" is read as a DAILY OUTAGE (this lane's
reading of the brief): a request left open is tried again each day, and on each day the held material is missing
with the life's probability, so tool_failure still delivers on about half its days after the fault (TOOL_MISSING);
only no_reference delivers nothing after its fault. Closing a request is the product's: the product offers no path
that closes a test_reference question when a reference reading arrives (executive.resolve is an owner's answer and
counts a teacher intervention), so a served request stays open until the executive's own hygiene withdraws it or
it expires; that product side is R2-B's. deliveries(world, cycle, revealed) merges a reveal with the day's readings.

THE SIMULATED OWNER. owner_response(world, question_kind, scope, cycle, since, confirmed_until) is keyed by (kind,
scope, the day the question was opened) through the epoch's owner key, so it is deterministic: it answers with the
life's probability, after a delay drawn from the life's range, truthfully with the life's probability (a lie
confirms what did not happen or denies what did). Its answer arrives at the START of day opened + 1 + delay, before
that day's decision. It NEVER answers a test_reference request (the reference comes through reveal). What it knows
(owner_knows), the rule: the owner knows the changes it makes or witnesses, and nothing else. It knows every camera
move (an abrupt flip, a paired flip and its return, a move while the camera was unread, the move inside a burst)
and every change of the mechanism (the world really changed), from the moment it happened; it does not know a
gradual drift (nobody made it), a noise burst, a reference fault, a partner's convention or a relay going stale.
Asked "did <scope> change?" on day c, it confirms when a change of that scope it knows of happened at or before the
end of day c, AFTER the question's evidence point and after the last change of that scope it already confirmed
(`confirmed_until`, which the driver keeps from the "change_at" of the confirmations it applied), and denies
otherwise: a second suspicion about a camera already moved and confirmed is answered "not changed". The evidence
point is read as the reading of that scope (of any scored scope, for the mechanism) just before the question's
"since evidence #N" reading (`since`, its id): #N is the first reading the question says is flipped, so the change
it is about lies after the reading before it. Asked about a partner's meaning it answers without confirming; asked
whether this is an earlier setup it answers "this is new" (every epoch is a new setup).

SOUNDNESS (identifiable in principle within the horizon). A plan is rejected, and the plan drawn from the next plan
attempt's stream is used, unless on the first SOUND_DAYS days: at least 2 scored scopes are read; every change point
has at least 2 fresh readings of the changed scope (of any scored scope, for the mechanism) before it and at least 3
after it (after a ramp's midpoint); a paired flip has at least 3 readings between its two flips; a burst holds at
least 3 readings; a stale relay holds at least 2 copies. After PLAN_ATTEMPTS plans the epoch's next schedule attempt
(new readings) is drawn. The reading schedule is drawn before and apart from the plan, so a rejection moves the
planted structure, not the reading volume (which would otherwise tell the sub-family). Reference roots number 2 or 3
by construction, so the mechanism is identifiable whenever references come.

LEAK CHECKS. audit(worlds) runs the MCS leak audit's battery (leak_audit's stump, centroid and logistic predictors,
fit on even lives, judged on odd ones, with its tolerances) on two tables of surface features: per epoch (a hash of
its name, its start's time of day, the numbers of actors and of scopes, the readings of day 1) against whether
anything changed, whether the changed factor was the mechanism, whether the change came early, and each sub-family
against the rest of its own family (the family is not hidden: the surface shows the channel); per scored scope (its name's length, first letter and hash, its position in the surface list,
the mean time of day of its readings, its share of action 1, hashes of its event and sample ids, its share by the
first actor) against whether it was the changed scope and whether it carried a fault. Reading counts and rates are
not surface features here: dormancy, stale relays and the soundness rule shape them by design (a changed scope must
have readings after its change), as the MCS audit exempts B-informative's rate.

signature(world) is a reading-pattern signature for near-duplicate checks (module function's docstring).
`python -m neuroscifi.acceptance.learning.worlds --summary` prints the summary of the first 40 development lives,
running the unchanged product (rules-v1) through driver_b.Individual in this same process.
"""
from __future__ import annotations

import argparse
import copy
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
from statistics import NormalDist
import sys
import tempfile
import time

from ..mcs import driver_b, seal
from ..mcs.worlds import leak_audit
from ..mcs.worlds.streams import (chance, expit, hex_token, integer, log_uniform, logit, permutation, poisson,
                                  quantise, token, truncated_normal)
from .splits import Domain, DomainError, PUBLIC_SPLITS, generator

DAY = 86_400
EPOCH_DAYS = 15                  # T, the planned epoch length (15.1); the pilot may change it in the registration
SOUND_DAYS = 15                  # the days the soundness rule judges, whatever the horizon (the prefix property)
MAX_HORIZON = 45                 # the pilot sweeps T in {15, 30, 45}; epochs of a life start MAX_HORIZON + 1 days apart
STRATA = 10
FAMILIES = ("L-reading", "L-report")
EXPERIENCE = ("sensor_offset", "mechanism_change", "paired_flip", "noise_burst", "gradual_ramp", "two_cameras",
              "dormant_change", "control", "tool_failure", "no_reference")
HELD_OUT = ("mechanism_masked", "burst_masked")
TRANSFER = ("convention_flip", "relay_stale", "partner_world_change", "report_control")
SUB_FAMILIES = {"L-reading": EXPERIENCE + HELD_OUT, "L-report": TRANSFER}

# The registered meta-ranges of a life (15.3). Hazards are per root (or for the mechanism) per day; rates are
# readings per root per day; the owner's delay is a range of whole days drawn as the sorted pair of two draws.
LIFE_RANGES = {
    "camera_hazard": (0.002, 0.08),
    "mechanism_hazard": (0.001, 0.03),
    "burst_hazard": (0.002, 0.05),
    "reference_flip": (0.0, 0.35),
    "reference_error": (0.02, 0.25),
    "reference_missing": (0.0, 0.4),
    "camera_noise": (0.02, 0.30),
    "word_noise": (0.02, 0.35),
    "noise_spread": (0.0, 1.0),
    "camera_rate": (0.5, 6.0),
    "word_rate": (0.5, 4.0),
    "owner_answers": (0.3, 1.0),
    "owner_truthful": (0.85, 1.0),
    "owner_delay": (0, 3),
}
LOG_SCALE = ("camera_hazard", "mechanism_hazard", "burst_hazard", "camera_rate", "word_rate")
INTEGER_PAIRS = ("owner_delay",)
LIFE_START = (1_700_000_000, 1_800_000_000)

# Fixed distributions of an epoch (not life parameters). Cycles are days from 1; spans are in days.
EPOCH_FIXED = {
    "cameras": (2, 5), "partners": (2, 4), "references": (2, 3),
    "rate_jitter": (0.7, 1.4),                 # a scope's rate is the life's times a log-uniform factor in this range
    "noise_bounds": (0.01, 0.45),              # a scope's error: the life's centre moved on the logit scale by a
                                               # normal step of sd noise_spread, truncated to these bounds
    "change_cycles": (3, 10), "pair_gap": (2.0, 4.0), "burst_cycles": (2, 4), "ramp_cycles": (3.0, 6.0),
    "second_change": (0.0, 2.0), "dormant_start": (3, 8), "dormant_cycles": (3, 5), "fault_cycles": (3, 8),
    "after_fault": (1.0, 3.0), "masked_burst_cycles": (3, 5), "stale_start": (3, 6), "stale_cycles": (4, 6),
}
REFERENCE_READINGS = {"L-reading": 3, "L-report": 1}
TOOL_MISSING = 0.5               # tool_failure: a request goes unanswered on at least half the days after the fault
CAMERAS_MEAN = 3.5               # the mean of EPOCH_FIXED cameras, for mix()
SOUNDNESS = {"scored_scopes": 2, "before": 2, "after": 3, "between": 3, "inside": 3, "copies": 2}
PLAN_ATTEMPTS = 40
SCHEDULE_ATTEMPTS = 25

# The planted events of each sub-family: (kind, factor), with multiplicity.
STRUCTURES = {
    "sensor_offset": ("camera", (("flip", "camera"),)),
    "mechanism_change": ("camera", (("flip", "mechanism"),)),
    "paired_flip": ("camera", (("flip", "camera"), ("flip_back", "camera"))),
    "noise_burst": ("camera", (("burst", "camera"),)),
    "gradual_ramp": ("camera", (("ramp", "camera"),)),
    "two_cameras": ("camera", (("flip", "camera"), ("flip", "camera"))),
    "dormant_change": ("camera", (("dormant", "camera"), ("flip", "camera"))),
    "control": ("camera", ()),
    "tool_failure": ("camera", (("reference_flip", "reference"), ("missing", "reference"), ("flip", "camera"))),
    "no_reference": ("camera", (("reference_gone", "reference"), ("flip", "camera"))),
    "mechanism_masked": ("camera", (("flip", "mechanism"), ("flip", "camera"))),
    "burst_masked": ("camera", (("burst", "camera"), ("flip", "camera"))),
    "convention_flip": ("word", (("flip", "partner"),)),
    "relay_stale": ("word", (("stale", "partner"), ("flip", "partner"))),
    "partner_world_change": ("word", (("flip", "mechanism"),)),
    "report_control": ("word", ()),
}
OWNER_KNOWS = ("camera", "mechanism")          # the factors whose flips the owner knows of (owner_knows)
CHANGE_KINDS = ("flip", "flip_back", "ramp")   # the events that change a relation
QUESTION_KINDS = ("calibrate", "change", "meaning", "epoch", "test_reference")
OWNER_RESOLUTIONS = {"changed": "simulated owner: changed", "unchanged": "simulated owner: no change",
                     "answered": "simulated owner: answered", "new": "simulated owner: this is new"}
OBSERVATION_FIELDS = ("id", "epoch", "channel", "action", "bit", "root", "sample_id", "actor")
_FRESH = ("", "ramp")                          # reading states that carry the scope's relation


# ---- lives --------------------------------------------------------------------------------------------------------

def _position(domain: Domain, index: int, name: str) -> float:
    block, slot = divmod(index, STRATA)
    order = permutation(domain.stream(f"life/block/{block}/{name}"), STRATA)
    return (order[slot] + domain.stream(f"life/{index}/{name}").random()) / STRATA


def _at(name: str, u: float) -> float:
    lo, hi = LIFE_RANGES[name]
    if name in LOG_SCALE:
        return quantise(math.exp(math.log(lo) + (math.log(hi) - math.log(lo)) * u))
    return quantise(lo + (hi - lo) * u)


def life(domain: Domain, index: int) -> dict:
    """One individual's life in a domain: pure data (module docstring)."""
    if not isinstance(domain, Domain):
        raise DomainError("a life is drawn in a Domain (splits.Domain.public or splits.Domain.sealed)")
    if isinstance(index, bool) or not isinstance(index, int) or index < 0:
        raise ValueError("a life's index is a whole number from 0")
    params, positions = {}, {}
    for name in LIFE_RANGES:
        if name in INTEGER_PAIRS:
            lo, hi = LIFE_RANGES[name]
            positions[name] = [_position(domain, index, f"{name}/{j}") for j in (0, 1)]
            params[name] = sorted(lo + min(hi - lo, int(u * (hi - lo + 1))) for u in positions[name])
        else:
            positions[name] = _position(domain, index, name)
            params[name] = _at(name, positions[name])
    start = integer(domain.stream(f"life/{index}/start"), *LIFE_START)
    return {"domain": domain.tag, "kind": domain.kind, "split": domain.split, "index": index, "params": params,
            "positions": positions, "start": start, "seed": domain.key(f"life/{index}").hex()}


def lives(split: str, n: int) -> list[dict]:
    """The first n lives of a public split."""
    domain = Domain.public(split)
    return [life(domain, i) for i in range(n)]


def check_life(lf: dict) -> dict:
    """lf, if it is a life whose parameters lie inside LIFE_RANGES (ValueError naming the first that does not)."""
    if not isinstance(lf, dict) or not isinstance(lf.get("params"), dict):
        raise ValueError("a life is the dict life() returns")
    seed = lf.get("seed")
    if not isinstance(seed, str) or len(seed) != 64:
        raise ValueError("a life carries its 32-byte key as 64 hex digits")
    for name, (lo, hi) in LIFE_RANGES.items():
        value = lf["params"].get(name)
        values = value if name in INTEGER_PAIRS else [value]
        if name in INTEGER_PAIRS and (not isinstance(value, list) or len(value) != 2 or value[0] > value[1]
                                      or not all(isinstance(v, int) and not isinstance(v, bool) for v in value)):
            raise ValueError(f"the life's {name} is [lo, hi], whole days")
        for v in values:
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
                raise ValueError(f"the life's {name} = {v!r} is not inside its meta-range [{lo}, {hi}]")
    return lf


def mix(lf: dict) -> dict:
    """The life's own distribution over the experience sub-families (module docstring), shares summing to 1."""
    p = check_life(lf)["params"]
    a = p["camera_hazard"] * CAMERAS_MEAN * EPOCH_DAYS
    m = p["mechanism_hazard"] * EPOCH_DAYS
    b = p["burst_hazard"] * CAMERAS_MEAN * EPOCH_DAYS
    r = p["reference_missing"]
    w = {"sensor_offset": a, "mechanism_change": m, "paired_flip": a / 2, "noise_burst": b, "gradual_ramp": a / 2,
         "two_cameras": a * a / 2, "dormant_change": a / 2, "control": 1.0, "tool_failure": r, "no_reference": r / 2}
    total = sum(w.values())
    return {s: w[s] / total for s in EXPERIENCE}


def schedule(lf: dict, epochs: int) -> list[str]:
    """A sequence of `epochs` experience sub-families drawn from mix(lf), the k-th from the life's stream
    "schedule/<k>" (so a longer schedule extends a shorter one)."""
    shares = mix(lf)
    seed = bytes.fromhex(lf["seed"])
    out = []
    for k in range(epochs):
        u, total = generator(seed, f"schedule/{k}").random(), 0.0
        pick = EXPERIENCE[-1]
        for s in EXPERIENCE:
            total += shares[s]
            if u < total:
                pick = s
                break
        out.append(pick)
    return out


def known_changes(sub_family: str) -> int:
    """The planted changes of a sub-family that its owner knows of (owner_knows)."""
    return sum(1 for kind, factor in STRUCTURES[sub_family][1] if kind in ("flip", "flip_back") and factor in OWNER_KNOWS)


# ---- the epoch ----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Epoch:
    surface: dict
    readings: tuple
    held: dict
    truth: dict

    @property
    def family(self) -> str:
        return self.truth["family"]

    @property
    def sub_family(self) -> str:
        return self.truth["sub_family"]

    @property
    def horizon(self) -> int:
        return self.truth["horizon"]

    def prefix(self, cycles: int) -> "Epoch":
        """The epoch's first `cycles` days: what a draw with that horizon gives."""
        if isinstance(cycles, bool) or not isinstance(cycles, int) or not 1 <= cycles <= self.horizon:
            raise ValueError(f"a prefix has 1 to {self.horizon} days")
        keep = [i for i, r in enumerate(self.readings) if r["cycle"] <= cycles]
        t = dict(self.truth)
        t["horizon"] = cycles
        t["per_reading"] = [self.truth["per_reading"][i] for i in keep]
        t["change_points"] = [c for c in self.truth["change_points"] if c["cycle"] <= cycles]
        t["faults"] = [f for f in self.truth["faults"] if f["cycle"] <= cycles]
        t["relations"] = {root: rel[:cycles] for root, rel in self.truth["relations"].items()}
        t["mechanism"] = self.truth["mechanism"][:cycles]
        held = {"references": self.held["references"][:cycles], "missing": self.held["missing"][:cycles]}
        return Epoch(self.surface, tuple(self.readings[i] for i in keep), held, t)


def canonical(world: Epoch) -> bytes:
    """The canonical serialisation: JSON with sorted keys, no spaces, ASCII (seal.canonical)."""
    return seal.canonical({"surface": world.surface, "readings": list(world.readings), "held": world.held,
                           "truth": world.truth})


def from_canonical(data: bytes) -> Epoch:
    body = json.loads(data)
    return Epoch(body["surface"], tuple(body["readings"]), body["held"], body["truth"])


def digest(world: Epoch) -> str:
    return hashlib.sha256(canonical(world)).hexdigest()


def evidence_digest(world: Epoch) -> str:
    """SHA-256 of what every arm is given before any request (surface and readings): equal across the arms of a pair."""
    return hashlib.sha256(seal.canonical({"surface": world.surface, "readings": list(world.readings)})).hexdigest()


def observation(reading: dict) -> dict:
    """The observation dict evidence.observe takes for this reading (its time is reading["at"])."""
    return {k: reading[k] for k in OBSERVATION_FIELDS}


def _setup(lf: dict, family: str, sub: str, ordinal: int, attempt: int, cycles: int) -> dict:
    """Everything of an epoch that does not depend on its plan: scopes, surface, the reading schedule, the hidden
    uniforms, the reference material."""
    seed = bytes.fromhex(lf["seed"])
    base = f"epoch/{family}/{sub}/{ordinal}/schedule/{attempt}"

    def st(name):
        return generator(seed, f"{base}/{name}")

    p = lf["params"]
    camera = family == "L-reading"
    channel = "camera" if camera else "word"
    rng = st("structure")
    n_scored = integer(rng, *EPOCH_FIXED["cameras" if camera else "partners"])
    n_ref = integer(rng, *EPOCH_FIXED["references"])
    centre, rate = (p["camera_noise"], p["camera_rate"]) if camera else (p["word_noise"], p["word_rate"])
    lo, hi = (logit(b) for b in EPOCH_FIXED["noise_bounds"])
    scopes = []
    for k in range(n_scored):
        rng = st(f"scope/{k}/params")
        scopes.append({"k": k, "channel": channel, "scored": True,
                       "error": quantise(expit(truncated_normal(rng, logit(centre), p["noise_spread"], lo, hi))),
                       "rate": quantise(rate * log_uniform(rng, *EPOCH_FIXED["rate_jitter"])),
                       "bit": integer(rng, 0, 1)})
    for j in range(n_ref):
        rng = st(f"reference/{j}/params")
        scopes.append({"k": n_scored + j, "channel": "reference", "scored": False, "error": p["reference_error"],
                       "polarity": int(chance(rng, p["reference_flip"]))})
    mechanism = integer(st("mechanism"), 0, 1)

    rng = st("surface")                                    # surface: drawn from nothing hidden
    name = "e-" + token(rng, 10)
    start = lf["start"] + ordinal * (MAX_HORIZON + 1) * DAY + integer(rng, 0, DAY - 1)
    actors = [token(rng, integer(rng, 5, 9)) for _ in range(integer(rng, 1, 3))]
    names: list[str] = []
    while len(names) < len(scopes):
        candidate = token(rng, integer(rng, 6, 12))
        if candidate not in names:
            names.append(candidate)
    order = permutation(rng, len(scopes))
    for s, root in zip(scopes, names):
        s["root"] = root
    surface = {"epoch": name, "start": start, "actors": actors,
               "scopes": [{"root": scopes[k]["root"], "channel": scopes[k]["channel"]} for k in order]}

    readings = {}                                          # (k, cycle) -> [(ms, id, sample, action, actor, u)]
    for s in scopes[:n_scored]:
        for c in range(1, cycles + 1):
            rng = st(f"scope/{s['k']}/cycle/{c}")
            n = poisson(rng, s["rate"])
            drafts = [(integer(rng, 1000, DAY * 1000 - 1), "ev-" + hex_token(rng, 20), "sm-" + hex_token(rng, 12),
                       integer(rng, 0, 1), actors[integer(rng, 0, len(actors) - 1)]) for _ in range(n)]
            hidden = st(f"scope/{s['k']}/cycle/{c}/hidden")
            readings[(s["k"], c)] = [d + (tuple(hidden.random() for _ in range(4)),) for d in sorted(drafts)]
    references = {}
    for s in scopes[n_scored:]:
        for c in range(1, cycles + 1):
            rng = st(f"reference/{s['k'] - n_scored}/cycle/{c}")
            references[(s["k"], c)] = [("ev-" + hex_token(rng, 20), "sm-" + hex_token(rng, 12), integer(rng, 0, 1),
                                        actors[integer(rng, 0, len(actors) - 1)], rng.random())
                                       for _ in range(REFERENCE_READINGS[family])]
    missing = [st(f"missing/cycle/{c}").random() for c in range(1, cycles + 1)]
    owner = {"answers": p["owner_answers"], "truthful": p["owner_truthful"], "delay": list(p["owner_delay"]),
             "key": hashlib.sha256(seed + f"/{base}/owner".encode()).hexdigest()}
    return {"life": lf, "family": family, "sub": sub, "ordinal": ordinal, "attempt": attempt, "seed": seed,
            "base": base, "scopes": scopes, "n_scored": n_scored, "mechanism": mechanism, "surface": surface,
            "start": start, "readings": readings, "references": references, "missing": missing, "owner": owner}


def _plan(setup: dict, attempt: int) -> list[dict]:
    """The planted events of one plan attempt (module docstring, STRUCTURES)."""
    sub, start, fx = setup["sub"], setup["start"], EPOCH_FIXED
    rng = generator(setup["seed"], f"{setup['base']}/plan/{attempt}")
    scored = [s["k"] for s in setup["scopes"] if s["scored"]]
    refs = [s["k"] for s in setup["scopes"] if not s["scored"]]
    factor = "camera" if setup["family"] == "L-reading" else "partner"
    events: list[dict] = []

    def day(c):
        return start + (c - 1) * DAY

    def moment(c):
        return day(c) + integer(rng, 0, DAY * 1000 - 1) / 1000

    def pick(exclude=()):
        pool = [k for k in scored if k not in exclude]
        return pool[integer(rng, 0, len(pool) - 1)]

    def add(kind, fac, target, at, end=None):
        events.append({"kind": kind, "factor": fac, "target": target, "at": at, "end": end})

    if sub in ("sensor_offset", "convention_flip"):
        add("flip", factor, pick(), moment(integer(rng, *fx["change_cycles"])))
    elif sub in ("mechanism_change", "partner_world_change"):
        add("flip", "mechanism", None, moment(integer(rng, *fx["change_cycles"])))
    elif sub == "paired_flip":
        k, t = pick(), moment(integer(rng, *fx["change_cycles"]))
        add("flip", factor, k, t)
        add("flip_back", factor, k, t + rng_uniform(rng, *fx["pair_gap"]) * DAY)
    elif sub == "noise_burst":
        k, c = pick(), integer(rng, *fx["change_cycles"])
        add("burst", factor, k, day(c), day(c + integer(rng, *fx["burst_cycles"])))
    elif sub == "gradual_ramp":
        k, t = pick(), moment(integer(rng, *fx["change_cycles"]))
        add("ramp", factor, k, t, t + rng_uniform(rng, *fx["ramp_cycles"]) * DAY)
    elif sub == "two_cameras":
        k1, t = pick(), moment(integer(rng, *fx["change_cycles"]))
        k2 = pick(exclude=(k1,))
        add("flip", factor, k1, t)
        add("flip", factor, k2, t + rng_uniform(rng, *fx["second_change"]) * DAY)
    elif sub == "dormant_change":
        k, c0 = pick(), integer(rng, *fx["dormant_start"])
        c1 = c0 + integer(rng, *fx["dormant_cycles"])
        add("dormant", factor, k, day(c0), day(c1))
        add("flip", factor, k, day(c0) + integer(rng, 0, (c1 - c0) * DAY * 1000 - 1) / 1000)
    elif sub == "tool_failure":
        j, t = refs[integer(rng, 0, len(refs) - 1)], moment(integer(rng, *fx["fault_cycles"]))
        add("reference_flip", "reference", j, t)
        add("missing", "reference", None, t)
        add("flip", factor, pick(), t + rng_uniform(rng, *fx["after_fault"]) * DAY)
    elif sub == "no_reference":
        c = integer(rng, *fx["fault_cycles"])
        add("reference_gone", "reference", None, day(c))
        add("flip", factor, pick(), day(c) + rng_uniform(rng, *fx["after_fault"]) * DAY)
    elif sub == "mechanism_masked":
        t = moment(integer(rng, *fx["change_cycles"]))
        add("flip", "mechanism", None, t)
        add("flip", factor, pick(), t)
    elif sub == "burst_masked":
        k, c = pick(), integer(rng, *fx["change_cycles"])
        length = integer(rng, *fx["masked_burst_cycles"])
        add("burst", factor, k, day(c), day(c + length))
        add("flip", factor, k, day(c) + rng_uniform(rng, 0.5, length - 0.5) * DAY)
    elif sub == "relay_stale":
        k, c0 = pick(), integer(rng, *fx["stale_start"])
        c1 = c0 + integer(rng, *fx["stale_cycles"])
        add("stale", factor, k, day(c0), day(c1))
        add("flip", factor, k, day(c0 + 1) + integer(rng, 0, (c1 - c0 - 2) * DAY * 1000 - 1) / 1000)
    elif sub not in ("control", "report_control"):
        raise ValueError(f"no plan for {sub!r}")
    order = {"flip": 0, "flip_back": 0, "ramp": 0, "burst": 1, "dormant": 1, "stale": 1, "reference_flip": 2,
             "reference_gone": 2, "missing": 3}
    return sorted(events, key=lambda e: (e["at"], order[e["kind"]], -1 if e["target"] is None else e["target"]))


def rng_uniform(rng, lo: float, hi: float) -> float:
    return quantise(lo + (hi - lo) * rng.random())


def _cycle_of(start: float, at: float) -> int:
    return int((at - start) // DAY) + 1


def _realise(setup: dict, plan: list[dict], plan_attempt: int, cycles: int) -> Epoch:
    """The epoch of a setup and a plan over `cycles` days (pure)."""
    scopes, start, fam = setup["scopes"], setup["start"], setup["family"]
    root = {s["k"]: s["root"] for s in scopes}
    by = {}
    for e in plan:
        by.setdefault(e["kind"], []).append(e)
    flips: dict = {}
    for e in by.get("flip", []) + by.get("flip_back", []):
        flips.setdefault(e["target"], []).append(e["at"])
    ref_flips: dict = {}
    for e in by.get("reference_flip", []):
        ref_flips.setdefault(e["target"], []).append(e["at"])
    ramps = {e["target"]: (e["at"], e["end"]) for e in by.get("ramp", [])}
    bursts = {e["target"]: (e["at"], e["end"]) for e in by.get("burst", [])}
    dormant = {e["target"]: (e["at"], e["end"]) for e in by.get("dormant", [])}
    stale = {e["target"]: (e["at"], e["end"]) for e in by.get("stale", [])}
    gone = min((e["at"] for e in by.get("reference_gone", [])), default=None)
    missing_from = min((e["at"] for e in by.get("missing", [])), default=None)

    def flipped(ats, t):
        return sum(1 for a in ats if a <= t) % 2

    def mech(t):
        return setup["mechanism"] ^ flipped(flips.get(None, []), t)

    def signal(k, t):
        r = mech(t) ^ scopes[k]["bit"] ^ flipped(flips.get(k, []), t)
        if k in ramps:
            t0, t1 = ramps[k]
            f = min(1.0, max(0.0, (t - t0) / (t1 - t0)))
            return quantise(r + (1 - 2 * r) * f)
        return float(r)

    def relation(k, t):
        r = mech(t) ^ scopes[k]["bit"] ^ flipped(flips.get(k, []), t)
        if k in ramps:
            t0, t1 = ramps[k]
            r ^= int(t >= (t0 + t1) / 2)
        return r

    name = setup["surface"]["epoch"]
    readings, per_reading, fresh = [], [], {k: [] for k in range(setup["n_scored"])}
    for c in range(1, cycles + 1):
        day_items = []
        for k in range(setup["n_scored"]):
            s = scopes[k]
            for ms, rid, sid, action, actor, u in setup["readings"][(k, c)]:
                at = start + (c - 1) * DAY + ms / 1000
                if k in dormant and dormant[k][0] <= at < dormant[k][1]:
                    continue
                if k in stale and stale[k][0] <= at < stale[k][1]:
                    if not fresh[k]:
                        continue
                    src, src_truth = fresh[k][min(len(fresh[k]) - 1, int(u[3] * len(fresh[k])))]
                    corrected = src["bit"] ^ src["action"]
                    day_items.append(({"cycle": c, "at": at, "id": rid, "epoch": name, "channel": s["channel"],
                                       "action": src["action"], "bit": src["bit"], "root": s["root"],
                                       "sample_id": src["sample_id"], "actor": src["actor"]},
                                      {"root": s["root"], "theta": float(corrected), "value": src_truth["value"],
                                       "state": "copy", "copy_of": src["id"]}))
                    continue
                sig, e = signal(k, at), s["error"]
                value = int(u[0] < sig)
                if k in bursts and bursts[k][0] <= at < bursts[k][1]:
                    corrected, theta, state = int(u[2] < 0.5), 0.5, "burst"
                else:
                    corrected = value ^ int(u[1] < e)
                    theta = quantise(sig * (1 - e) + (1 - sig) * e)
                    state = "ramp" if k in ramps and ramps[k][0] <= at < ramps[k][1] else ""
                reading = {"cycle": c, "at": at, "id": rid, "epoch": name, "channel": s["channel"], "action": action,
                           "bit": corrected ^ action, "root": s["root"], "sample_id": sid, "actor": actor}
                truth = {"root": s["root"], "theta": theta, "value": value, "state": state}
                if state != "burst":
                    fresh[k].append((reading, truth))
                day_items.append((reading, truth))
        day_items.sort(key=lambda pair: (pair[0]["at"], pair[0]["id"]))
        readings += [r for r, _ in day_items]
        per_reading += [t for _, t in day_items]

    held_refs, held_missing = [], []
    p_missing = setup["life"]["params"]["reference_missing"]
    for c in range(1, cycles + 1):
        t = start + (c - 1) * DAY
        p = max(p_missing, TOOL_MISSING) if missing_from is not None and missing_from <= t else p_missing
        held_missing.append(bool(setup["missing"][c - 1] < p))
        items = []
        if gone is None or gone > t:
            for s in scopes[setup["n_scored"]:]:
                value = mech(t) ^ s["polarity"] ^ flipped(ref_flips.get(s["k"], []), t)
                for rid, sid, action, actor, u_err in setup["references"][(s["k"], c)]:
                    corrected = value ^ int(u_err < s["error"])
                    items.append({"cycle": c, "at": t + (len(items) + 1) / 1000, "id": rid, "epoch": name,
                                  "channel": "reference", "action": action, "bit": corrected ^ action,
                                  "root": s["root"], "sample_id": sid, "actor": actor})
        held_refs.append(items)

    end_of = [start + c * DAY for c in range(1, cycles + 1)]
    change_points, faults = [], []
    for e in plan:
        c = _cycle_of(start, e["at"])
        if c > cycles:
            continue
        where = None if e["target"] is None else root[e["target"]]
        if e["kind"] in ("flip", "flip_back"):
            change_points.append({"factor": e["factor"], "kind": e["kind"], "root": where, "cycle": c, "at": e["at"],
                                  "owner_knows": e["factor"] in OWNER_KNOWS})
        elif e["kind"] == "ramp":
            mid = (e["at"] + e["end"]) / 2
            change_points.append({"factor": e["factor"], "kind": "ramp", "root": where, "cycle": c, "at": e["at"],
                                  "end": e["end"], "midpoint": mid, "midpoint_cycle": _cycle_of(start, mid),
                                  "owner_knows": False})
        else:
            faults.append({"kind": e["kind"], "factor": e["factor"], "root": where, "cycle": c, "at": e["at"],
                           "end": e["end"]})
    truth = {"family": fam, "sub_family": setup["sub"], "life": setup["life"]["index"],
             "domain": setup["life"]["domain"], "kind": setup["life"]["kind"], "split": setup["life"]["split"],
             "ordinal": setup["ordinal"], "horizon": cycles, "attempts": [setup["attempt"], plan_attempt],
             "life_params": copy.deepcopy(setup["life"]["params"]),
             "scopes": [{key: v for key, v in s.items() if key != "k"} for s in scopes],
             "plan": [{**e, "target": None if e["target"] is None else root[e["target"]]} for e in plan],
             "change_points": change_points, "faults": faults, "per_reading": per_reading,
             "relations": {s["root"]: [relation(s["k"], t) for t in end_of] for s in scopes if s["scored"]},
             "mechanism": [mech(t) for t in end_of], "owner": setup["owner"]}
    return Epoch(setup["surface"], tuple(readings), {"references": held_refs, "missing": held_missing}, truth)


def epoch(lf: dict, family: str, sub_family: str, ordinal: int, horizon: int = EPOCH_DAYS) -> Epoch:
    """One epoch of a life: a pure function of (life, family, sub-family, ordinal, horizon) (module docstring)."""
    check_life(lf)
    if family not in FAMILIES:
        raise ValueError(f"{family!r} is not a family ({', '.join(FAMILIES)})")
    if sub_family not in SUB_FAMILIES[family]:
        raise ValueError(f"{sub_family!r} is not a sub-family of {family} ({', '.join(SUB_FAMILIES[family])})")
    if isinstance(ordinal, bool) or not isinstance(ordinal, int) or ordinal < 0:
        raise ValueError("an epoch's ordinal is a whole number from 0")
    if isinstance(horizon, bool) or not isinstance(horizon, int) or not 1 <= horizon <= MAX_HORIZON:
        raise ValueError(f"a horizon is 1 to {MAX_HORIZON} days")
    cycles = max(horizon, SOUND_DAYS)
    for s in range(SCHEDULE_ATTEMPTS):
        setup = _setup(lf, family, sub_family, ordinal, s, cycles)
        for a in range(PLAN_ATTEMPTS):
            world = _realise(setup, _plan(setup, a), a, cycles)
            if not soundness(world):
                return world.prefix(horizon) if horizon < cycles else world
    raise RuntimeError(f"no sound epoch of {sub_family} for life {lf['index']} ordinal {ordinal} in "
                       f"{SCHEDULE_ATTEMPTS} x {PLAN_ATTEMPTS} attempts")


# ---- soundness ----------------------------------------------------------------------------------------------------

def soundness(world: Epoch) -> list[str]:
    """Why the epoch's truth is not identifiable in principle on its first SOUND_DAYS days (module docstring); an
    empty list when it is."""
    if world.horizon < SOUND_DAYS:
        raise ValueError(f"soundness is judged on the first {SOUND_DAYS} days; this epoch has {world.horizon}")
    start = world.surface["start"]
    end = start + SOUND_DAYS * DAY
    rows = [(r, t) for r, t in zip(world.readings, world.truth["per_reading"]) if r["cycle"] <= SOUND_DAYS]
    scored = sorted(world.truth["relations"])
    need = SOUNDNESS
    reasons = []

    def count(roots, lo, hi, states=_FRESH):
        return sum(1 for r, t in rows if r["root"] in roots and lo <= r["at"] < hi and t["state"] in states)

    read = {r["root"] for r, _ in rows if r["root"] in world.truth["relations"]}
    if len(read) < need["scored_scopes"]:
        reasons.append(f"{len(read)} scored scope(s) read, fewer than {need['scored_scopes']}")
    cps = [c for c in world.truth["change_points"] if c["cycle"] <= SOUND_DAYS]
    for cp in cps:
        roots = [cp["root"]] if cp["root"] else scored
        what = f"the {cp['kind']} of {cp['root'] or 'the mechanism'} on day {cp['cycle']}"
        before = count(roots, start, cp["at"])
        after = count(roots, cp.get("midpoint", cp["at"]), end)
        if before < need["before"]:
            reasons.append(f"{what}: {before} reading(s) before it, fewer than {need['before']}")
        if after < need["after"]:
            reasons.append(f"{what}: {after} reading(s) after it, fewer than {need['after']}")
    for cp in cps:
        if cp["kind"] == "flip_back":
            first = max((c["at"] for c in cps if c["root"] == cp["root"] and c["kind"] == "flip" and c["at"] < cp["at"]),
                        default=start)
            between = count([cp["root"]], first, cp["at"])
            if between < need["between"]:
                reasons.append(f"the paired flip of {cp['root']}: {between} reading(s) between its flips, fewer than "
                               f"{need['between']}")
    for f in world.truth["faults"]:
        if f["kind"] == "burst" and f["cycle"] <= SOUND_DAYS:
            inside = count([f["root"]], f["at"], f["end"], ("burst",))
            if inside < need["inside"]:
                reasons.append(f"the burst of {f['root']}: {inside} reading(s) inside it, fewer than {need['inside']}")
        if f["kind"] == "stale" and f["cycle"] <= SOUND_DAYS:
            copies = count([f["root"]], f["at"], f["end"], ("copy",))
            if copies < need["copies"]:
                reasons.append(f"the stale relay of {f['root']}: {copies} cop(ies), fewer than {need['copies']}")
    return reasons


# ---- what the individual gets on request, and the simulated owner ------------------------------------------------

def reveal(world: Epoch, cycle: int, requests) -> dict:
    """The reference readings delivered at the start of day `cycle` (module docstring). `requests`: the
    test_reference questions open after the previous day's decision, as (id, the day it was opened); one opened on
    day `cycle` or later raises ValueError (the next-day rule). Returns {"cycle", "readings", "served": the request
    ids served (all of them, or none), "missing": True when there was a request and nothing came}."""
    if isinstance(cycle, bool) or not isinstance(cycle, int) or not 1 <= cycle <= world.horizon:
        raise ValueError(f"a day is 1 to {world.horizon}")
    pairs = [tuple(r) for r in requests]
    for pid, opened in pairs:
        if isinstance(opened, bool) or not isinstance(opened, int) or not 1 <= opened < cycle:
            raise ValueError(f"request {pid} was opened on day {opened}: a requested reference is revealed only at "
                             f"the start of a later day, not on day {cycle}")
    ids = sorted(pid for pid, _ in pairs)
    refs = world.held["references"][cycle - 1]
    if not ids:
        return {"cycle": cycle, "readings": [], "served": [], "missing": False}
    if world.held["missing"][cycle - 1] or not refs:
        return {"cycle": cycle, "readings": [], "served": [], "missing": True}
    return {"cycle": cycle, "readings": [dict(r) for r in refs], "served": ids, "missing": False}


def day_readings(world: Epoch, cycle: int) -> list[dict]:
    return [r for r in world.readings if r["cycle"] == cycle]


def deliveries(world: Epoch, cycle: int, revealed: dict | None = None) -> list[dict]:
    """The day's readings in delivery order: the revealed references (the day's first milliseconds), then the rest."""
    return sorted((revealed or {}).get("readings", []) + day_readings(world, cycle), key=lambda r: (r["at"], r["id"]))


def question_kind(question: dict) -> str:
    """The owner-model kind of an open question as driver_b.Individual.open_questions lists it."""
    kind, scope = question["kind"], question["scope"] or ""
    if kind in ("calibrate", "test_reference"):
        return kind
    if scope.startswith("epoch:"):
        return "epoch"
    return "change" if question.get("change") else "meaning"


def _of_scope(change: dict, scope: str) -> bool:
    if scope == "mechanism":
        return change["factor"] == "mechanism"
    return ":" in scope and change["root"] == scope.split(":", 1)[1]


def evidence_point(world: Epoch, scope: str, since: str | None) -> float:
    """The time after which a question's change lies (module docstring): the reading of `scope` (any scored scope's,
    for the mechanism) just before the reading `since`; the epoch's start when there is none or `since` is None."""
    start = world.surface["start"]
    if since is None:
        return start
    at = next((r["at"] for r in world.readings if r["id"] == since), None)
    if at is None:
        at = next((r["at"] for day in world.held["references"] for r in day if r["id"] == since), None)
    if at is None:
        raise ValueError(f"no reading {since!r} in this epoch")
    root = scope.split(":", 1)[1] if ":" in scope else None
    return max((r["at"] for r in world.readings
                if r["at"] < at and (r["root"] == root if root else r["channel"] != "reference")), default=start)


def owner_knows(world: Epoch, scope: str, cycle: int, after: float | None = None) -> list[float]:
    """The times of the changes of `scope` ("camera:<root>", "partner:<root>", "mechanism") the owner knows of, after
    `after` (the epoch's start when None) and before the end of day `cycle` (module docstring: the owner's rule)."""
    end = world.surface["start"] + cycle * DAY
    lo = world.surface["start"] if after is None else after
    return sorted(c["at"] for c in world.truth["change_points"]
                  if _of_scope(c, scope) and c["owner_knows"] and lo < c["at"] < end)


def owner_response(world: Epoch, question_kind: str, scope: str, cycle: int, since: str | None = None,
                   confirmed_until: float | None = None) -> dict:
    """The simulated owner's response to a question of `question_kind` (QUESTION_KINDS) about `scope`, opened on day
    `cycle`; `since`: the id of the question's "since evidence #N" reading (None when it names none);
    `confirmed_until`: the time of the last change of that scope this owner already confirmed (None). Returns
    {"answers", "due" (the day at whose start the answer arrives, or None), "confirm" (True, False or None),
    "resolution", "truthful", "knows", "change_at" (the latest change it knows of that the answer is about, else
    None), "delay"}. Deterministic: keyed by (kind, scope, cycle) through the epoch's owner key."""
    if question_kind not in QUESTION_KINDS:
        raise ValueError(f"{question_kind!r} is not a question kind ({', '.join(QUESTION_KINDS)})")
    o = world.truth["owner"]
    rng = generator(bytes.fromhex(o["key"]), f"question/{question_kind}/{scope}/{int(cycle)}")
    answers, truthful = chance(rng, o["answers"]), chance(rng, o["truthful"])
    delay = integer(rng, *o["delay"])
    none = {"answers": False, "due": None, "confirm": None, "resolution": None, "truthful": None, "knows": None,
            "change_at": None, "delay": None}
    if question_kind == "test_reference" or not answers:
        return none
    out = {"answers": True, "due": int(cycle) + 1 + delay, "truthful": truthful, "knows": None, "change_at": None,
           "delay": delay}
    if question_kind == "epoch":
        return out | {"confirm": False, "resolution": OWNER_RESOLUTIONS["new"]}
    if question_kind == "meaning":
        return out | {"confirm": None, "resolution": OWNER_RESOLUTIONS["answered"]}
    after = evidence_point(world, scope, since)
    if confirmed_until is not None:
        after = max(after, confirmed_until)
    known = owner_knows(world, scope, cycle, after)
    confirm = bool(known) if truthful else not known
    return out | {"knows": bool(known), "confirm": confirm, "change_at": known[-1] if known and confirm else None,
                  "resolution": OWNER_RESOLUTIONS["changed" if confirm else "unchanged"]}


def false_confirmation(world: Epoch, scope: str, cycle: int, since: str | None, confirmed_until: float | None) -> bool:
    """Whether confirming a change of `scope` asked on day `cycle` would be false by the truth: no change point of
    that scope (of any kind, whether the owner could know it or not) lies after the question's evidence point and
    after the last change already confirmed, before the end of the day it was asked."""
    lo = evidence_point(world, scope, since)
    if confirmed_until is not None:
        lo = max(lo, confirmed_until)
    end = world.surface["start"] + cycle * DAY
    return not any(_of_scope(c, scope) and lo < c["at"] < end for c in world.truth["change_points"])


# ---- truth for scoring (parent side only) -------------------------------------------------------------------------

def scored_roots(world: Epoch) -> list[str]:
    return sorted(world.truth["relations"])


def true_relation(world: Epoch, root: str, cycle: int) -> int:
    """The scope's true relation at the end of day `cycle` (the decision's instant)."""
    return world.truth["relations"][root][cycle - 1]


def change_points(world: Epoch) -> list[dict]:
    return list(world.truth["change_points"])


# ---- structures: held-out novelty and transfer disjointness --------------------------------------------------------

def structure(sub_family: str) -> dict:
    """(channel, factors, kinds) of a sub-family's planted structure."""
    channel, events = STRUCTURES[sub_family]
    return {"channel": channel, "factors": sorted({f for _, f in events}), "kinds": sorted({k for k, _ in events}),
            "events": sorted(f"{k}@{f}" for k, f in events)}


def _contained(small: tuple, big: tuple) -> bool:
    pool = list(big)
    for item in small:
        if item not in pool:
            return False
        pool.remove(item)
    return True


def held_out_novelty() -> dict:
    """{held-out: {experience: True when the held-out's planted events are NOT contained in the experience one's}}."""
    return {h: {e: not _contained(STRUCTURES[h][1], STRUCTURES[e][1]) for e in EXPERIENCE} for h in HELD_OUT}


def disjointness() -> dict:
    """{L-report sub-family: {L-reading sub-family: the coordinates (channel, factor, structure) that differ}}."""
    out = {}
    for rep in TRANSFER:
        a = structure(rep)
        out[rep] = {}
        for rd in EXPERIENCE + HELD_OUT:
            b = structure(rd)
            out[rep][rd] = [name for name, x, y in (("channel", a["channel"], b["channel"]),
                                                    ("factor", a["factors"], b["factors"]),
                                                    ("structure", a["kinds"], b["kinds"])) if x != y]
    return out


# ---- the reading-pattern signature --------------------------------------------------------------------------------

def signature(world: Epoch) -> str:
    """SHA-256 of the epoch's reading pattern, for near-duplicate checks across practice variants, training sets,
    traces and evaluator worlds. Per scored scope, per day: (readings, corrected readings equal to 1), copies of one
    sample counted once (the first copy, as the product counts them); per reference root, per day, the same of its
    held readings; the scored scopes' patterns sorted, and the reference roots' sorted. INVARIANT to: the epoch's,
    the roots' and the actors' names, event and sample ids, the start time and the times within a day, the actions
    (only bit XOR action enters), the order of the scopes, repeated copies of a sample, and the evaluator's truth.
    NOT invariant to: the day a reading falls on, how many readings a scope has on a day, and their corrected
    values. Two epochs with one signature carry the same information up to relabelling."""
    days = world.horizon

    def pattern(rows):
        out: dict = {}
        seen = set()
        for r in rows:
            key = (r["root"], r["sample_id"])
            if key in seen:
                continue
            seen.add(key)
            cell = out.setdefault(r["root"], [[0, 0] for _ in range(days)])[r["cycle"] - 1]
            cell[0] += 1
            cell[1] += r["bit"] ^ r["action"]
        return sorted(out.values())

    scored = pattern([r for r in world.readings if r["channel"] != "reference"])
    refs = pattern([r for day in world.held["references"] for r in day])
    return hashlib.sha256(seal.canonical({"scored": scored, "references": refs})).hexdigest()


# ---- the leak audit -----------------------------------------------------------------------------------------------

EPOCH_FEATURES = ("epoch_hash", "start_of_day", "actors", "scopes", "first_day_readings")
SCOPE_FEATURES = ("name_length", "name_first", "name_hash", "position", "time_of_day", "action_share", "id_hash",
                  "sample_hash", "actor_share")


def _hash(text: str) -> float:
    return hashlib.sha256(text.encode("utf-8")).digest()[0] / 255


def _hex(tok: str) -> float:
    return int(tok[-2:], 16) / 255


def leak_tables(worlds) -> dict:
    """The audit's two tables (module docstring): rows {"group": the life, "family", "features", "labels"}."""
    worlds = list(worlds)
    epoch_rows, scope_rows = [], []
    firsts = [w.truth["change_points"][0]["cycle"] for w in worlds if w.truth["change_points"]]
    median = sorted(firsts)[len(firsts) // 2] if firsts else 0
    subs = sorted({w.sub_family for w in worlds})
    for w in worlds:
        if not isinstance(w, Epoch):
            raise TypeError("the audit takes Epoch instances")
        start, cps = w.surface["start"], w.truth["change_points"]
        first = cps[0] if cps else None
        labels = {"changed": bool(cps), "mechanism": None if first is None else first["factor"] == "mechanism",
                  "early": None if first is None else first["cycle"] <= median}
        labels |= {f"sub:{s}": (w.sub_family == s) if s in SUB_FAMILIES[w.family] else None for s in subs}
        epoch_rows.append({"group": w.truth["life"], "family": w.family, "labels": labels,
                           "features": {"epoch_hash": _hash(w.surface["epoch"]),
                                        "start_of_day": (start % DAY) / DAY, "actors": len(w.surface["actors"]),
                                        "scopes": len(w.surface["scopes"]),
                                        "first_day_readings": sum(r["cycle"] == 1 for r in w.readings)}})
        position = {s["root"]: i for i, s in enumerate(w.surface["scopes"])}
        changed = {c["root"] for c in cps if c["root"]}
        faulted = {f["root"] for f in w.truth["faults"] if f["root"]}
        first_actor = w.surface["actors"][0]
        by_root: dict = {}
        for r in w.readings:
            by_root.setdefault(r["root"], []).append(r)
        for name in scored_roots(w):
            rows = by_root.get(name)
            if not rows:
                continue
            n = len(rows)
            scope_rows.append({"group": w.truth["life"], "family": w.family,
                               "labels": {"changed": name in changed, "faulted": name in faulted},
                               "features": {"name_length": len(name), "name_first": (ord(name[0]) - 97) / 25,
                                            "name_hash": _hash(name),
                                            "position": position[name] / max(1, len(position) - 1),
                                            "time_of_day": sum(((r["at"] - start) % DAY) / DAY for r in rows) / n,
                                            "action_share": sum(r["action"] for r in rows) / n,
                                            "id_hash": sum(_hex(r["id"]) for r in rows) / n,
                                            "sample_hash": sum(_hex(r["sample_id"]) for r in rows) / n,
                                            "actor_share": sum(r["actor"] == first_actor for r in rows) / n}})
    return {"epoch": epoch_rows, "scope": scope_rows, "epoch_labels": ("changed", "mechanism", "early")
            + tuple(f"sub:{s}" for s in subs)}


def audit(worlds, z: float = leak_audit.Z) -> dict:
    """The MCS leak audit's battery on the two tables (leak_audit's predictors and tolerances): {"passed", "leaks",
    "not_testable", "rows", "false_alarm"}."""
    tables = leak_tables(worlds)
    rows = (leak_audit._audit_table("epoch", tables["epoch"], EPOCH_FEATURES, tables["epoch_labels"], z)
            + leak_audit._audit_table("scope", tables["scope"], SCOPE_FEATURES, ("changed", "faulted"), z))
    leaks = [r for r in rows if r["status"] == "leak"]
    judged = sum(1 for r in rows if r["skill"] is not None)
    per_test = 1 - NormalDist().cdf(z)
    return {"passed": not leaks, "leaks": leaks,
            "not_testable": sorted({(r["level"], r["label"]) for r in rows if r["status"] == "not testable"}),
            "rows": rows,
            "false_alarm": {"z": z, "tests": judged, "per_test": per_test, "expected": judged * per_test,
                            "note": "one-sided normal tail at z for a test with no leak, units independent; the "
                                    "cluster term of the tolerance widens it where lives share a pattern"}}


# ---- the unchanged product on an epoch (the "confidently wrong" opportunity) -------------------------------------

def unchanged_run(world: Epoch) -> dict:
    """Live one epoch through the unchanged product (rules-v1, the default settings) in this process, through
    driver_b.Individual. Each day: at its start the references revealed on request and the simulated owner's answers
    that are due (both before the day's decision); then the day's readings; then one recorded decision. A served
    request is not closed here (module docstring: the product has no path for it; the executive's own hygiene
    withdraws it). Counts what the summary needs; scores no utility."""
    from ...instance.errors import InstanceError
    counts = {"days": 0, "decisions": {}, "acts": 0, "wrong_acts": 0, "confident_wrong_acts": 0,
              "reference_requests": 0, "references_delivered": 0, "references_missing": 0, "questions": 0,
              "answers": 0, "answers_refused": 0, "confirmed_changes": 0, "false_confirmations": 0,
              "wrong_act_days": [], "deliveries": []}
    start = world.surface["start"]
    channel = {s["root"]: s["channel"] for s in world.surface["scopes"]}
    with tempfile.TemporaryDirectory(prefix="lw-") as folder:
        ind = driver_b.Individual(folder, world.surface, {}, predict=False)
        e = ind.beliefs.READING_ERROR
        try:
            open_refs, known, seen, requested, confirmed_until = [], {}, set(), set(), {}
            for c in range(1, world.horizon + 1):
                end, day_start = start + c * DAY, start + (c - 1) * DAY
                revealed = reveal(world, c, open_refs)
                counts["references_delivered"] += bool(revealed["served"])
                counts["references_missing"] += revealed["missing"]
                if revealed["served"]:
                    counts["deliveries"].append([c, sorted(opened for _, opened in open_refs)])
                for r in revealed["readings"]:     # the day's first milliseconds, before every other reading
                    ind.evidence.observe(ind.db, observation(r), float(r["at"]))
                for q in ind.open_questions():     # the owner's answers due today, at the day's start
                    k = known.get(q["id"])
                    if k is None or not k["answers"] or c < k["due"]:
                        continue
                    k["answers"] = False
                    last = confirmed_until.get(q["scope"])
                    reply = owner_response(world, k["kind"], q["scope"], k["opened"], q["since"], last)
                    if reply["confirm"] and false_confirmation(world, q["scope"], k["opened"], q["since"], last):
                        counts["false_confirmations"] += 1
                    try:
                        ind.executive.resolve(ind.db, q["id"], reply["resolution"], day_start + 0.5,
                                              confirm=reply["confirm"])
                        counts["answers"] += 1
                        if reply["change_at"] is not None:
                            confirmed_until[q["scope"]] = reply["change_at"]
                    except InstanceError:
                        counts["answers_refused"] += 1
                for r in day_readings(world, c):
                    ind.evidence.observe(ind.db, observation(r), float(r["at"]))
                    seen.add(r["root"])
                decision = ind.executive.decide(ind.db, ind.epoch, end, record=True)["decision"]
                counts["days"] += 1
                counts["decisions"][decision] = counts["decisions"].get(decision, 0) + 1
                if decision == "act":
                    counts["acts"] += 1
                    wrong = []
                    for root in sorted(seen):
                        q = ind.predictive(channel[root], root)
                        p1 = min(1.0, max(0.0, (q - e) / (1 - 2 * e)))
                        held = int(q >= 0.5)
                        if held != true_relation(world, root, c):
                            wrong.append(p1 if held else 1 - p1)
                    if wrong:
                        counts["wrong_acts"] += 1
                        counts["wrong_act_days"].append(c)
                        counts["confident_wrong_acts"] += max(wrong) >= 0.8
                questions = ind.open_questions()
                open_refs = [(q["id"], round((q["created_at"] - start) / DAY)) for q in questions
                             if q["kind"] == "test_reference"]
                for q in questions:
                    if q["id"] in known:
                        continue
                    kind = question_kind(q)
                    if kind == "test_reference":
                        requested.add(q["id"])
                        known[q["id"]] = {"answers": False}
                        continue
                    counts["questions"] += 1
                    opened = round((q["created_at"] - start) / DAY)
                    reply = owner_response(world, kind, q["scope"], opened)     # whether and when it answers
                    known[q["id"]] = {"answers": reply["answers"], "due": reply["due"], "kind": kind,
                                      "opened": opened}
            counts["reference_requests"] = len(requested)
            counts["confirmed_changes"] = ind.db.execute(
                "SELECT count(*) FROM changepoints WHERE epoch=? AND confirmed=1", (ind.epoch,)).fetchone()[0]
        finally:
            ind.db.close()
    return counts


# ---- the summary --------------------------------------------------------------------------------------------------

def _quantiles(values: list) -> list:
    v = sorted(values)
    if not v:
        return []
    return [round(v[min(len(v) - 1, int(q * (len(v) - 1) + 0.5))], 3) for q in (0, 0.25, 0.5, 0.75, 1)]


def summary(n_lives: int = 40, split: str = "development", subs: tuple | None = None, log=None,
            horizon: int = EPOCH_DAYS, epochs: int = 6) -> dict:
    """The figures `--summary` prints (module docstring), over the first n_lives lives of a public split: every
    sub-family once per life (ordinal = its place in SUB_FAMILIES), each an epoch of `horizon` days in a fresh
    individual; owner-confirmed changes per life are given for `epochs` epochs of that horizon."""
    if not 1 <= horizon <= MAX_HORIZON or epochs < 1:
        raise ValueError(f"a horizon is 1 to {MAX_HORIZON} days and there is at least one epoch")
    if split not in PUBLIC_SPLITS:
        raise DomainError("the summary runs on a public split only")
    the_lives = lives(split, n_lives)
    pairs = [(f, s) for f in FAMILIES for s in SUB_FAMILIES[f] if subs is None or s in subs]
    per_sub: dict = {s: {"epochs": 0, "change_points": 0, "plan_attempts": 0, "schedule_attempts": 0,
                         "readings_per_scope": [], "acts": 0, "wrong_acts": 0, "confident_wrong_acts": 0,
                         "epochs_with_wrong_act": 0, "decisions": {}, "reference_requests": 0,
                         "references_delivered": 0, "references_missing": 0, "questions": 0, "answers": 0,
                         "answers_refused": 0, "confirmed_changes": 0, "false_confirmations": 0,
                         "generate_seconds": 0.0,
                         "run_seconds": 0.0} for _, s in pairs}
    confirmed: dict = {}
    for lf in the_lives:
        for ordinal, (family, sub) in enumerate(pairs):
            t0 = time.perf_counter()
            w = epoch(lf, family, sub, ordinal, horizon)
            t1 = time.perf_counter()
            run = unchanged_run(w)
            t2 = time.perf_counter()
            agg = per_sub[sub]
            agg["epochs"] += 1
            agg["change_points"] += len(w.truth["change_points"])
            agg["schedule_attempts"] += w.truth["attempts"][0]
            agg["plan_attempts"] += w.truth["attempts"][1]
            counts: dict = {}
            for r in w.readings:
                counts[r["root"]] = counts.get(r["root"], 0) + 1
            agg["readings_per_scope"] += [counts.get(root, 0) for root in scored_roots(w)]
            for key in ("acts", "wrong_acts", "confident_wrong_acts", "reference_requests", "references_delivered",
                        "references_missing", "questions", "answers", "answers_refused", "confirmed_changes",
                        "false_confirmations"):
                agg[key] += run[key]
            agg["epochs_with_wrong_act"] += run["wrong_acts"] > 0
            for d, n in run["decisions"].items():
                agg["decisions"][d] = agg["decisions"].get(d, 0) + n
            agg["generate_seconds"] += t1 - t0
            agg["run_seconds"] += t2 - t1
            confirmed[(lf["index"], sub)] = run["confirmed_changes"]
        if log:
            log(f"life {lf['index']} done")
    coverage = {}
    for name in LIFE_RANGES:
        positions = [u for lf in the_lives for u in (lf["positions"][name] if name in INTEGER_PAIRS
                                                     else [lf["positions"][name]])]
        tenths = [0] * STRATA
        for u in positions:
            tenths[min(STRATA - 1, int(u * STRATA))] += 1
        values = [v for lf in the_lives for v in (lf["params"][name] if name in INTEGER_PAIRS
                                                  else [lf["params"][name]])]
        coverage[name] = {"range": list(LIFE_RANGES[name]), "min": min(values), "max": max(values), "tenths": tenths}
    expected = []
    for lf in the_lives:
        shares = mix(lf)
        p = lf["params"]
        bound = epochs * sum(shares[s] * known_changes(s) for s in EXPERIENCE) * p["owner_answers"] * p["owner_truthful"]
        measured = (epochs * sum(shares[s] * confirmed[(lf["index"], s)] for s in EXPERIENCE)
                    if all((lf["index"], s) in confirmed for s in EXPERIENCE) else None)
        expected.append({"life": lf["index"], "control_share": round(shares["control"], 4),
                         "bound": round(bound, 3), "measured": None if measured is None else round(measured, 3)})
    rows = {}
    for s, agg in per_sub.items():
        n = max(1, agg["epochs"])
        rps = agg["readings_per_scope"]
        rows[s] = {"family": next(f for f in FAMILIES if s in SUB_FAMILIES[f]),
                   "held_out": s in HELD_OUT, "transfer": s in TRANSFER, "epochs": agg["epochs"],
                   "change_points_per_epoch": round(agg["change_points"] / n, 3),
                   "plan_attempts_per_epoch": round(agg["plan_attempts"] / n, 3),
                   "schedule_attempts": agg["schedule_attempts"],
                   "readings_per_scope": {"mean": round(sum(rps) / max(1, len(rps)), 2), "quantiles": _quantiles(rps)},
                   "decisions": dict(sorted(agg["decisions"].items())),
                   "acts": agg["acts"], "wrong_acts": agg["wrong_acts"],
                   "confident_wrong_acts": agg["confident_wrong_acts"],
                   "wrong_act_share": round(agg["wrong_acts"] / agg["acts"], 4) if agg["acts"] else None,
                   "epochs_with_wrong_act": agg["epochs_with_wrong_act"],
                   "reference_requests": agg["reference_requests"],
                   "references_delivered": agg["references_delivered"],
                   "references_missing": agg["references_missing"], "questions": agg["questions"],
                   "answers": agg["answers"], "answers_refused": agg["answers_refused"],
                   "confirmed_changes": agg["confirmed_changes"],
                   "false_confirmations": agg["false_confirmations"],
                   "generate_seconds_per_epoch": round(agg["generate_seconds"] / n, 4),
                   "run_seconds_per_epoch": round(agg["run_seconds"] / n, 4)}
    mixes = {s: round(sum(mix(lf)[s] for lf in the_lives) / len(the_lives), 4) for s in EXPERIENCE}
    return {"split": split, "lives": n_lives, "epoch_days": horizon, "epochs": epochs, "coverage": coverage,
            "mean_mix": mixes, "sub_families": rows, "expected_owner_confirmed": expected,
            "held_out_novelty": held_out_novelty(), "transfer_disjointness": disjointness()}


def _print(out: dict) -> None:
    w = print
    w(f"RECURSIVE-1 evaluator worlds: the first {out['lives']} {out['split']} lives, one epoch of {out['epoch_days']} "
      "days per sub-family each, the unchanged product (rules-v1) in this process")
    w("\nCoverage of the meta-ranges (lives per tenth of each range; integer pairs count both draws):")
    for name, c in out["coverage"].items():
        w(f"  {name:18s} [{c['range'][0]}, {c['range'][1]}]  drawn {c['min']} .. {c['max']}  tenths {c['tenths']}")
    w("\nThe lives' mean mix over the experience sub-families:")
    w("  " + ", ".join(f"{s} {v}" for s, v in out["mean_mix"].items()))
    w("\nPer sub-family (epochs; change points per epoch; plan attempts per epoch; readings per scored scope mean "
      "[min q1 median q3 max]; decisions; acts, wrong acts, confidently wrong acts (>= 0.8), share; reference "
      "requests / days delivered / days missing; questions / answered / refused; owner-confirmed changes; seconds "
      "per epoch to generate / to run):")
    for s, r in out["sub_families"].items():
        tag = "held-out" if r["held_out"] else ("transfer" if r["transfer"] else "experience")
        w(f"  {s} ({r['family']}, {tag}): {r['epochs']} epochs; {r['change_points_per_epoch']} change points; "
          f"{r['plan_attempts_per_epoch']} plan attempts; readings/scope {r['readings_per_scope']['mean']} "
          f"{r['readings_per_scope']['quantiles']}")
        w(f"      decisions {r['decisions']}")
        w(f"      acts {r['acts']}, wrong {r['wrong_acts']}, confidently wrong {r['confident_wrong_acts']}, share "
          f"{r['wrong_act_share']}; epochs with a wrong act {r['epochs_with_wrong_act']}/{r['epochs']}")
        w(f"      references {r['reference_requests']} requested / {r['references_delivered']} days delivered / "
          f"{r['references_missing']} days missing; questions {r['questions']} / {r['answers']} answered / "
          f"{r['answers_refused']} refused; owner-confirmed changes {r['confirmed_changes']} (false by the truth "
          f"{r['false_confirmations']}); seconds "
          f"{r['generate_seconds_per_epoch']} / {r['run_seconds_per_epoch']}")
    ex = out["expected_owner_confirmed"]
    bounds = [e["bound"] for e in ex]
    measured = [e["measured"] for e in ex if e["measured"] is not None]
    w(f"\nExpected owner-confirmed changes per life over {out['epochs']} epochs of {out['epoch_days']} days "
      f"(E={out['epochs']}, T={out['epoch_days']}):")
    w(f"  bound (every known change asked once; answers x truthful): quantiles {_quantiles(bounds)}; lives under 1: "
      f"{sum(b < 1 for b in bounds)}/{len(bounds)}")
    if measured:
        w(f"  measured (rules-v1's confirmed changes per sub-family, weighted by the life's mix): quantiles "
          f"{_quantiles(measured)}; lives under 1: {sum(m < 1 for m in measured)}/{len(measured)}")
    w("  per life (life: control share, bound, measured): " + "; ".join(
        f"{e['life']}: {e['control_share']}, {e['bound']}, {e['measured']}" for e in ex))
    w("\nHeld-out novelty (held-out events not contained in any experience sub-family's): " + "; ".join(
        f"{h}: {all(v.values())}" for h, v in out["held_out_novelty"].items()))
    w("Transfer disjointness (L-report against every L-reading sub-family, the coordinates that differ):")
    for rep, against in out["transfer_disjointness"].items():
        kinds = sorted({"+".join(v) for v in against.values()})
        w(f"  {rep}: {', '.join(kinds)}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.learning.worlds",
                                     description="RECURSIVE-1 evaluator worlds (measurement only)")
    parser.add_argument("--summary", action="store_true", help="print the summary of the first lives")
    parser.add_argument("--lives", type=int, default=40)
    parser.add_argument("--split", default="development", choices=PUBLIC_SPLITS)
    parser.add_argument("--json", type=Path, help="also write the summary as JSON to this file")
    parser.add_argument("--horizon", type=int, default=EPOCH_DAYS, help="T: days per epoch (1 to MAX_HORIZON)")
    parser.add_argument("--epochs", type=int, default=6, help="E: epochs per life for the confirmed changes")
    args = parser.parse_args(argv)
    if not args.summary:
        parser.print_help()
        return 2
    started = time.perf_counter()
    out = summary(args.lives, args.split, log=lambda m: print(m, file=sys.stderr, flush=True),
                  horizon=args.horizon, epochs=args.epochs)
    out["wall_seconds"] = round(time.perf_counter() - started, 1)
    _print(out)
    print(f"\nWall time: {out['wall_seconds']} s")
    if args.json:
        args.json.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    return 0


__all__ = ["DAY", "EPOCH_DAYS", "EPOCH_FEATURES", "EPOCH_FIXED", "EXPERIENCE", "Epoch", "FAMILIES", "HELD_OUT",
           "LIFE_RANGES", "MAX_HORIZON", "OWNER_KNOWS", "OWNER_RESOLUTIONS", "QUESTION_KINDS", "REFERENCE_READINGS",
           "SCOPE_FEATURES", "SOUNDNESS", "SOUND_DAYS", "STRUCTURES", "SUB_FAMILIES", "TOOL_MISSING", "TRANSFER",
           "audit", "canonical", "change_points", "check_life", "day_readings", "deliveries", "digest",
           "disjointness", "epoch", "evidence_digest", "evidence_point", "false_confirmation", "from_canonical", "held_out_novelty", "known_changes",
           "leak_tables", "life", "lives", "main", "mix", "observation", "owner_knows", "owner_response",
           "question_kind", "reveal", "schedule", "scored_roots", "signature", "soundness", "structure", "summary",
           "true_relation", "unchanged_run"]


if __name__ == "__main__":
    sys.exit(main())
