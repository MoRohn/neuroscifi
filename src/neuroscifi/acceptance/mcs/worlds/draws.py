"""The belief-stream world generator of the MCS look (EVALUATION_PLAN 4, PREREGISTRATION 5). Measurement only.

A world instance is one temporary individual with one epoch: camera roots and word partners (the profiled scopes)
and reference roots, each with a hidden process, a true reading error and a reading schedule, over cycles 1 to H;
one cycle is one simulated day (86,400 s of event time). A World is pure data:

  surface   what the system under test may be told besides the readings: the epoch's name, its start time, the
            scopes as (root, channel) in a drawn order, the actors. Nothing in it is drawn from a hidden quantity.
  readings  one dict per reading, in delivery order (time, then id): cycle, at (Unix seconds, ms resolution), and the
            observation fields evidence.observe takes (id, epoch, channel, action, bit, root, sample_id, actor);
            observation(reading) gives exactly those.
  truth     kept apart: the family, the domain, the instance's ranges and their positions, the instance's and every
            scope's parameters, the mechanism bit, per reading (aligned with readings) the true probability theta
            that the corrected reading (bit XOR action) is 1, the reading error in force, the signal and the true
            value; the change points, the bursts, the true relation of every scope at the end of every cycle, the
            simulated owner and the control material (the wrong-scope permutation, the canary).

The hidden model is the product's (instance/beliefs.py): a mechanism bit w, one bit per camera root and per partner;
a scope's relation is w XOR its bit, and a corrected reading equals the relation except for reading errors. A
reference root's reading equals w XOR its fixture polarity except for errors; the polarity is 1 with the root's
fixture flip probability. A change flips the scope's bit (so its relation). The product's constants appear only in
B-correct (CONTROL_*); everywhere else every quantity is drawn inside the committed meta-ranges.

RANGES ARE DRAWN PER INSTANCE (the lead's ruling 2). The estimand's weights, i.e. the hyper-distribution: every
quantity of META_RANGES is uniform on its meta-range in its registered scale (log scale for the hazard, the one
log-uniform range); a scalar is one such draw; a sub-range is the sorted pair of two such draws; an integer range
(the owner's delays) is the floor of a uniform draw over the whole cycles. Each instance draws its own, from its own
named streams, so no set depends on one draw. Within a family the positions are stratified over the instance index
(a Latin hypercube in blocks of STRATA = 10 consecutive instances): for each quantity (each of the two draws of a
sub-range separately) the block's ten instances take one position in each tenth of the range, in an order that is a
permutation drawn from the domain's stream "<family>/block/<b>/ranges/<quantity>", jittered inside the tenth by the
instance's own stream. So a set of n instances (n a multiple of 10, as every look's family is) has exactly n/10
draws in each tenth of each range, instance i's ranges do not depend on n (development may draw any index, and an
excluded instance's replacement is the next index), and the marginal of every draw is exactly uniform.

CHANGES HAPPEN IN TIME (the lead's ruling 1). A setup changes because someone changes it in the world, so the change
hazard is per cycle (a Poisson process in event time, at the scope's hazard per cycle), independent of how often the
scope is read. One clock for everything: a paired second change follows after a gap in cycles, a ramp lasts a
duration in cycles and its signal moves linearly in time.

  The anchor. The registered meta-range is per reading, [1/400, 1/15], log-uniform. Re-expressed so that the expected
  number of change points per instance at the centre of the meta-ranges is preserved (log-midpoints of log-uniform
  ranges, midpoints of the others; scope counts, rates, births and dormancy as registered, horizon 100):
    a scope's alive cycles (from its birth): present share 0.65 -> 0.65 x 100 + 0.35 x 50 = 82.5
    awake cycles (alive and not dormant; dormancy 0.3, start uniform from birth to 100, 5..25 cycles, cut at 100):
      82.5 - 3.847 = 78.65
    reading rate per awake cycle, log-uniform on [0.04, 8]: (8 - 0.04) / ln 200 = 1.5024
    readings per scope = 1.5024 x 78.65 = 118.17, i.e. K = 118.17 / 82.5 = 1.4323 readings per alive cycle
    per-reading hazard h -> per-cycle hazard K h; per-reading changes h x 118.17 = per-cycle changes K h x 82.5.
  So the per-cycle meta-range is [K/400, K/15] = [0.003581, 0.09549] (HAZARD_PER_CYCLE). Per instance at the centre
  (6.5 profiled scopes, changing share 0.35, h = 1/sqrt(6000) = 0.012910): 6.5 x 0.35 x 0.012910 x 118.17 = 3.471
  change onsets before and after (4.05 change points with the abrupt scopes' pairs: a third of changing scopes are
  abrupt and half of those paired, x 7/6; before ramps block onsets and the horizon cuts pairs; both clocks alike).
  At the corners the two clocks differ, because the per-reading clock scales with the reading rate:
    all ranges at their lower ends (present 0.5, rates [0.03, 6], hazard 1/400, changing 0.5): readings per scope
      80.31 over 75.0 alive cycles; onsets per instance 6.5 x 0.5 x h x 80.31 = 0.653 before, 6.5 x 0.5 x K h x 75.0
      = 0.873 after
    all at their upper ends (present 0.8, rates [0.05, 10], hazard 1/15, changing 0.2): 161.56 readings over 90.0
      alive cycles; 6.5 x 0.2 x h x 161.56 = 14.00 before, 6.5 x 0.2 x K h x 90.0 = 11.17 after
    B-sparse's sparse scopes at the centre (rates [0.04, 0.5]): 14.33 readings per scope, so per changing scope
      0.012910 x 14.33 = 0.185 changes before and 0.012910 x K x 82.5 = 1.526 after (8.2 times more)
  Pair gap and ramp length, by the same K: 2..16 readings -> [2/K, 16/K] = [1.396, 11.17] cycles (PAIR_GAP_CYCLES);
  10..200 readings -> [10/K, 200/K] = [6.982, 139.6] cycles (RAMP_CYCLES), uniform.
  Before its birth a scope has no setup and nothing changes. While it is dormant its setup keeps changing (the world
  goes on while nobody reads it). The first reading after a change that happened unread is drawn from the setup in
  force at its time: the new relation, or the ramp's position at that moment; two flips unread leave it as it was
  (both change points are still recorded, with the same reading ordinal). A change point's "reading" is the ordinal
  of the scope's first reading at or after it.
  B-readhazard keeps the old clock: a hazard per reading drawn in the registered [1/400, 1/15], pairs 2..16 readings
  apart, ramps of 10..200 readings, so a scope read more often changes more often (the hard case).

Where every number comes from:

  META_RANGES       PREREGISTRATION 5 (the hazard re-expressed per cycle as above; the registered per-reading range
                    kept as "hazard_per_reading" for B-readhazard).
  PLAN_FIXED        EVALUATION_PLAN 4.2 / 4.4 distributions that are fixed, not drawn: the scope counts, dormancy, the
                    reference fixture flip, the ramp length, the burst length, the B-sparse structure.
  UNREGISTERED      numbers the documents leave open, fixed here and listed in the generator's report: the drifting
                    scopes' share and span, the paired abrupt changes, the offset's sign, the burst type.

Order of draws inside an instance, each from its own named stream "<family>/<index>/<part>[/scope/<k>[/cycle/<c>]]":
the ranges, structure, noise, the owner, the control material, the surface; per scope schedule, noise, regime,
bits; per scope and cycle a "change" stream (change onsets: count, times, details; alive cycles only), a "surface"
stream (count, times, ids, actions, sample ids, actors) and a "hidden" stream (eight uniforms per reading: change,
change detail (both used by B-readhazard only), burst onset, burst type, burst length, value, error, burst noise).
Nothing is drawn relative to the horizon: every per-cycle quantity comes from a stream keyed by its cycle, and state
carried from one cycle to the next depends on earlier cycles only, so draw(..., horizon=14) is draw(...,
horizon=100).prefix(14) exactly (World.prefix; tested at 14 and 30).
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math

from .. import seal
from .streams import (AUDIT_LABEL, AUDIT_RECOUNT, AUDIT_SETS, Domain, DomainError, chance, expit, hex_token, integer, log_uniform, logit, permutation,
                      poisson, quantise, require_kind, token, truncated_normal, uniform)

DAY = 86_400
MAX_HORIZON = 100                         # the primary horizon (PREREGISTRATION 7); 14 and 30 are its prefixes
HORIZONS = (14, 30, 100)
FAMILIES = ("B-mixed", "B-sparse", "B-correct", "B-homogeneous", "B-abrupt", "B-recurring", "B-gradual", "B-burst",
            "B-asymmetric", "B-autocorrelated", "B-informative", "B-action", "B-readhazard")
SMALL_FAMILIES = FAMILIES[4:]             # the 10-instance families (PREREGISTRATION 5, and B-readhazard)
READING_CLOCK = ("B-readhazard",)         # changes per reading, as before the ruling
REGIMES = ("stable", "abrupt", "gradual", "recurring")
CHANGING = ("abrupt", "gradual", "recurring")
STRATA = 10                               # the Latin hypercube's block of instances

# EVALUATION_PLAN 4.2 and 4.4: fixed distributions, not drawn.
PLAN_FIXED = {
    "cameras": (2, 6), "partners": (1, 4), "references": (0, 3),
    "dormancy_probability": 0.3, "dormancy_cycles": (5, 25),
    "reference_flip": (0.0, 0.35),
    "ramp_readings": (10, 200),
    "burst_length": (2, 8),
    "all_sparse_scopes": (3, 10),          # reached as 2..6 cameras plus 1..4 partners
    "established": (3, 6), "late_sparse": (2, 4),
}
# Left open by the documents; fixed here (the generator's report lists each).
UNREGISTERED = {
    "drift_share": (0.0, 0.5),             # "drifting for a drawn share": the share's range
    "drift_cycles": 100,                   # a drifting error moves linearly in logit to its end value over this many
                                           # cycles from the scope's birth, then holds
    "pair_probability": 0.5,               # "optionally two changes close together": the share of abrupt scopes so
    "pair_gap": (2, 16),                   # paired, and the second change's distance in readings (per-reading clock)
    "offset_sign": 0.5,                    # the camera-partner offset is +size or -size with equal chance
    "burst_inverted": 0.5,                 # a burst is "inverted" with this chance, else "pure noise"
}
PER_READING_HAZARD = (1 / 400, 1 / 15)     # PREREGISTRATION 5, as registered


def exposure(present_share: float, rate_lower: float, rate_upper: float, horizon: int = MAX_HORIZON) -> dict:
    """A scope's expected alive cycles (from birth), awake cycles (alive and not dormant) and readings, with the
    registered birth and dormancy laws and a rate log-uniform on [rate_lower, rate_upper] (exact enumeration)."""
    births = [(present_share, 1)] + [((1 - present_share) / (horizon - 1), b) for b in range(2, horizon + 1)]
    lo, hi = PLAN_FIXED["dormancy_cycles"]
    alive = dormant = 0.0
    for p, b in births:
        starts = range(b, horizon + 1)
        cut = sum(min(n, horizon + 1 - s) for s in starts for n in range(lo, hi + 1)) / (len(starts) * (hi - lo + 1))
        alive += p * (horizon + 1 - b)
        dormant += p * PLAN_FIXED["dormancy_probability"] * cut
    rate = (rate_upper - rate_lower) / math.log(rate_upper / rate_lower)
    return {"alive": alive, "awake": alive - dormant, "rate": rate, "readings": rate * (alive - dormant)}


_CENTRE = exposure(0.65, 0.04, 8.0)       # the meta-ranges' centre (B-mixed's rate law)
READINGS_PER_CYCLE = quantise(_CENTRE["readings"] / _CENTRE["alive"])        # K = 1.4323
HAZARD_PER_CYCLE = (quantise(READINGS_PER_CYCLE * PER_READING_HAZARD[0]),   # [0.003581, 0.09549]
                    quantise(READINGS_PER_CYCLE * PER_READING_HAZARD[1]))
PAIR_GAP_CYCLES = (quantise(UNREGISTERED["pair_gap"][0] / READINGS_PER_CYCLE),
                   quantise(UNREGISTERED["pair_gap"][1] / READINGS_PER_CYCLE))
RAMP_CYCLES = (quantise(PLAN_FIXED["ramp_readings"][0] / READINGS_PER_CYCLE),
               quantise(PLAN_FIXED["ramp_readings"][1] / READINGS_PER_CYCLE))

# PREREGISTRATION 5 (the meta-ranges). A pair is the interval the drawn value (or the drawn sub-range) lies in; the
# hazards are log-uniform, all else uniform.
META_RANGES = {
    "noise_lower": (0.01, 0.04),
    "noise_upper": (0.30, 0.40),
    "noise_log_weight": (0.0, 1.0),
    "sigma_max": (0.6, 1.4),
    "offset_probability": (0.0, 0.5),
    "offset_max": (0.0, 0.8),
    "sparse_rate_lower": (0.03, 0.05),
    "sparse_rate_upper": (0.4, 0.6),
    "mixed_rate_upper": (6.0, 10.0),
    "present_share": (0.5, 0.8),
    "stable_share": (0.5, 0.8),
    "hazard": HAZARD_PER_CYCLE,
    "hazard_per_reading": PER_READING_HAZARD,
    "burst_rate": (0.002, 0.05),
    "asymmetry_ratio": (1.5, 4.0),
    "action_ratio": (1.5, 4.0),
    "lag_correlation": (0.2, 0.7),
    "sampling_boost": (2.0, 6.0),
    "owner_answers": (0.3, 1.0),
    "owner_truthful": (0.85, 1.0),
    "owner_answer_delay": (0, 3),
    "owner_refuses": (0.0, 0.2),
    "owner_decision_delay": (0, 3),
}
LOG_SCALE = ("hazard", "hazard_per_reading")
SCALARS = ("noise_lower", "noise_upper", "noise_log_weight", "sigma_max", "offset_probability", "offset_max",
           "sparse_rate_lower", "sparse_rate_upper", "mixed_rate_upper", "present_share", "stable_share")
SUB_RANGES = ("burst_rate", "asymmetry_ratio", "action_ratio", "lag_correlation", "sampling_boost", "owner_answers",
              "owner_truthful", "owner_refuses")
INTEGER_RANGES = ("owner_answer_delay", "owner_decision_delay")

# B-correct only: the product's own constants (instance/beliefs.py READING_ERROR, REFERENCE_FLIP, REFERENCE_ERROR),
# written here, never imported (a test checks they are equal).
CONTROL_READING_ERROR = 0.10
CONTROL_REFERENCE_FLIP = 0.15
CONTROL_REFERENCE_ERROR = 0.10

_START = (1_700_000_000, 1_900_000_000)   # the epoch's start time is drawn uniformly here (surface only)
_UNIFORMS = 8                              # hidden uniforms per reading (fixed, whatever branch is taken)


# ---- the ranges, per instance ----------------------------------------------------------------------------------

def hazard_key(family: str) -> str:
    return "hazard_per_reading" if family in READING_CLOCK else "hazard"


def _position(domain: Domain, family: str, index: int, name: str) -> float:
    """The stratified position in [0, 1) of one draw (module docstring: the Latin hypercube in blocks of STRATA)."""
    block, slot = divmod(index, STRATA)
    order = permutation(domain.stream(f"{family}/block/{block}/ranges/{name}"), STRATA)
    return (order[slot] + domain.stream(f"{family}/{index}/ranges/{name}").random()) / STRATA


def _at(name: str, u: float) -> float:
    lo, hi = META_RANGES[name]
    if name in LOG_SCALE:
        return quantise(math.exp(math.log(lo) + (math.log(hi) - math.log(lo)) * u))
    return quantise(lo + (hi - lo) * u)


def draw_ranges(domain: Domain, family: str, index: int) -> tuple[dict, dict]:
    """The instance's own ranges inside META_RANGES and the positions in [0, 1) they were drawn at."""
    r, pos = {}, {}
    for name in SCALARS + ("drift_share",):
        pos[name] = _position(domain, family, index, name)
        r[name] = (uniform_at(UNREGISTERED["drift_share"], pos[name]) if name == "drift_share"
                   else _at(name, pos[name]))
    for name in SUB_RANGES + (hazard_key(family),):
        pos[name] = [_position(domain, family, index, f"{name}/{j}") for j in (0, 1)]
        r[name] = sorted(_at(name, u) for u in pos[name])
    for name in INTEGER_RANGES:
        lo, hi = META_RANGES[name]
        pos[name] = [_position(domain, family, index, f"{name}/{j}") for j in (0, 1)]
        r[name] = sorted(lo + min(hi - lo, int(u * (hi - lo + 1))) for u in pos[name])
    rng = domain.stream(f"{family}/{index}/ranges/regime_split")
    a, b = sorted((rng.random(), rng.random()))             # the non-stable share split uniformly over the simplex
    rest = 1.0 - r["stable_share"]
    r["regime_weights"] = {"stable": r.pop("stable_share"), "abrupt": quantise(rest * a),
                           "gradual": quantise(rest * (b - a)), "recurring": quantise(rest * (1 - b))}
    return r, pos


def uniform_at(pair: tuple, u: float) -> float:
    return quantise(pair[0] + (pair[1] - pair[0]) * u)


def check_ranges(r: dict) -> dict:
    """r, if every range lies inside its meta-range (ValueError naming the first that does not)."""
    def inside(name, value, lo, hi):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
            raise ValueError(f"the range {name} = {value!r} is not inside its meta-range [{lo}, {hi}]")
    for name in SCALARS[:-1]:
        inside(name, r.get(name), *META_RANGES[name])
    hazards = [k for k in LOG_SCALE if k in r]
    if len(hazards) != 1:
        raise ValueError("the ranges hold one hazard: per cycle (hazard) or per reading (hazard_per_reading)")
    for name in SUB_RANGES + INTEGER_RANGES + tuple(hazards):
        pair = r.get(name)
        if not isinstance(pair, (list, tuple)) or len(pair) != 2 or pair[0] > pair[1]:
            raise ValueError(f"the range {name} must be [lo, hi] with lo <= hi")
        for v in pair:
            inside(name, v, *META_RANGES[name])
        if name in INTEGER_RANGES and not all(isinstance(v, int) for v in pair):
            raise ValueError(f"the range {name} is whole cycles")
    weights = r.get("regime_weights")
    if not isinstance(weights, dict) or set(weights) != set(REGIMES) or any(w < 0 for w in weights.values()) \
            or abs(sum(weights.values()) - 1) > 1e-9:
        raise ValueError("regime_weights are four non-negative weights (stable, abrupt, gradual, recurring) summing "
                         "to 1")
    inside("regime_weights.stable", weights["stable"], *META_RANGES["stable_share"])
    inside("drift_share", r.get("drift_share"), *UNREGISTERED["drift_share"])
    return r


# ---- the world -------------------------------------------------------------------------------------------------

OBSERVATION_FIELDS = ("id", "epoch", "channel", "action", "bit", "root", "sample_id", "actor")


@dataclass(frozen=True)
class World:
    surface: dict
    readings: tuple
    truth: dict

    @property
    def family(self) -> str:
        return self.truth["family"]

    @property
    def horizon(self) -> int:
        return self.truth["horizon"]

    def prefix(self, cycles: int) -> "World":
        """The world's first `cycles` cycles: what a draw with that horizon gives."""
        if isinstance(cycles, bool) or not isinstance(cycles, int) or not 1 <= cycles <= self.horizon:
            raise ValueError(f"a prefix has 1 to {self.horizon} cycles")
        keep = [i for i, r in enumerate(self.readings) if r["cycle"] <= cycles]
        t = dict(self.truth)
        t["horizon"] = cycles
        t["per_reading"] = [self.truth["per_reading"][i] for i in keep]
        t["change_points"] = [c for c in self.truth["change_points"] if c["cycle"] <= cycles]
        t["bursts"] = [b for b in self.truth["bursts"] if b["cycle"] <= cycles]
        t["relations"] = {root: rel[:cycles] for root, rel in self.truth["relations"].items()}
        return World(self.surface, tuple(self.readings[i] for i in keep), t)


def observation(reading: dict) -> dict:
    """The observation dict evidence.observe takes for this reading (its time is reading["at"])."""
    return {k: reading[k] for k in OBSERVATION_FIELDS}


def canonical(world: World) -> bytes:
    """The world's canonical serialisation: JSON with sorted keys, no spaces, ASCII (floats as Python's repr)."""
    return seal.canonical({"surface": world.surface, "readings": list(world.readings), "truth": world.truth})


def from_canonical(data: bytes) -> World:
    body = json.loads(data)
    return World(body["surface"], tuple(body["readings"]), body["truth"])


def digest(world: World) -> str:
    """SHA-256 (hex) of the canonical serialisation."""
    return hashlib.sha256(canonical(world)).hexdigest()


def evidence_digest(world: World) -> str:
    """SHA-256 of what every arm is given (surface and readings, not the truth): equal across arms of an instance."""
    return hashlib.sha256(seal.canonical({"surface": world.surface, "readings": list(world.readings)})).hexdigest()


def set_digest(worlds) -> str:
    """SHA-256 over the instances' digests in order (the drawn set's digest of a `valid` line)."""
    return hashlib.sha256("\n".join(digest(w) for w in worlds).encode("ascii")).hexdigest()


# ---- drawing one instance --------------------------------------------------------------------------------------

def _noise(rng, inst: dict, ranges: dict, channel: str) -> float:
    """A scope's reading error: the instance's centre moved by a normal step of sd sigma on the logit scale (plus the
    camera-partner offset for a partner), kept inside N's bounds by truncation."""
    lo, hi = logit(ranges["noise_lower"]), logit(ranges["noise_upper"])
    mean = logit(inst["centre"]) + (inst["offset"] if channel == "word" else 0.0)
    return quantise(expit(truncated_normal(rng, mean, inst["sigma"], lo, hi)))


def _structure(domain: Domain, base: str, family: str, index: int) -> tuple[str | None, list[dict]]:
    rng = domain.stream(f"{base}/structure")
    scopes = []
    variant = None
    if family == "B-sparse":
        variant = "all-sparse" if index % 2 == 0 else "beside-established"
    if variant == "beside-established":
        for role, (lo, hi) in (("established", PLAN_FIXED["established"]), ("late-sparse", PLAN_FIXED["late_sparse"])):
            for _ in range(integer(rng, lo, hi)):
                channel = "camera" if chance(rng, 0.5) else "word"
                scopes.append({"channel": channel, "role": role})
    else:
        role = "sparse" if variant == "all-sparse" else "mixed"
        scopes += [{"channel": "camera", "role": role} for _ in range(integer(rng, *PLAN_FIXED["cameras"]))]
        scopes += [{"channel": "word", "role": role} for _ in range(integer(rng, *PLAN_FIXED["partners"]))]
    ref_role = {"all-sparse": "sparse", "beside-established": "established"}.get(variant, "mixed")
    scopes += [{"channel": "reference", "role": ref_role} for _ in range(integer(rng, *PLAN_FIXED["references"]))]
    for s in scopes:      # scored: the profiled scopes, except B-sparse's established ones (EVALUATION_PLAN 4.4)
        s["scored"] = s["channel"] != "reference" and s["role"] != "established"
    return variant, scopes


def _rate(rng, role: str, ranges: dict) -> float:
    lo, hi = {"sparse": ("sparse_rate_lower", "sparse_rate_upper"),
              "late-sparse": ("sparse_rate_lower", "sparse_rate_upper"),
              "established": ("sparse_rate_upper", "mixed_rate_upper"),
              "mixed": ("sparse_rate_lower", "mixed_rate_upper")}[role]
    return log_uniform(rng, ranges[lo], ranges[hi])


def _scope(domain: Domain, base: str, k: int, spec: dict, family: str, inst: dict, ranges: dict) -> dict:
    channel, role = spec["channel"], spec["role"]
    s = {"entity": k, "channel": channel, "role": role, "scored": spec["scored"]}
    rng = domain.stream(f"{base}/scope/{k}/schedule")
    if role == "established":
        present = True
    elif role == "late-sparse":
        present = False
    else:
        present = chance(rng, ranges["present_share"])
    s["birth"] = 1 if present else integer(rng, 2, MAX_HORIZON)
    s["late_born"] = not present
    s["rate"] = _rate(rng, role, ranges)
    if chance(rng, PLAN_FIXED["dormancy_probability"]):
        s["dormant"] = [integer(rng, s["birth"], MAX_HORIZON), integer(rng, *PLAN_FIXED["dormancy_cycles"])]
    else:
        s["dormant"] = None

    rng = domain.stream(f"{base}/scope/{k}/noise")
    if channel == "reference":
        if family == "B-correct":
            s["error"], s["flip"] = CONTROL_REFERENCE_ERROR, CONTROL_REFERENCE_FLIP
        else:
            s["error"] = _noise(rng, inst | {"offset": 0.0}, ranges, channel)
            s["flip"] = uniform(rng, *PLAN_FIXED["reference_flip"])
        s["polarity"] = int(chance(rng, s["flip"]))
        s["drift_end"] = None
    elif family == "B-correct":
        s["error"], s["drift_end"] = CONTROL_READING_ERROR, None
    else:
        s["error"] = _noise(rng, inst, ranges, channel)
        drifting = family != "B-homogeneous" and chance(rng, ranges["drift_share"])
        s["drift_end"] = _noise(rng, inst, ranges, channel) if drifting else None

    rng = domain.stream(f"{base}/scope/{k}/regime")
    if channel == "reference":
        s["regime"] = "reference"
    elif family in ("B-correct", "B-homogeneous"):
        s["regime"] = "stable"
    elif family in ("B-abrupt", "B-recurring", "B-gradual"):
        s["regime"] = family[2:]
    else:
        u, total, s["regime"] = rng.random(), 0.0, "stable"
        for regime in REGIMES:
            total += ranges["regime_weights"][regime]
            if u < total:
                s["regime"] = regime
                break
    s["clock"] = "reading" if family in READING_CLOCK else "cycle"
    key = hazard_key(family)
    s["hazard"] = log_uniform(rng, *ranges[key]) if s["regime"] in CHANGING else None
    s["paired"] = s["regime"] == "abrupt" and chance(rng, UNREGISTERED["pair_probability"])
    feature = channel != "reference"
    s["burst_rate"] = uniform(rng, *ranges["burst_rate"]) if feature and family == "B-burst" else None
    s["asymmetry"] = ({"ratio": uniform(rng, *ranges["asymmetry_ratio"]), "higher": integer(rng, 0, 1)}
                      if feature and family == "B-asymmetric" else None)
    s["lag_correlation"] = (uniform(rng, *ranges["lag_correlation"]) if feature and family == "B-autocorrelated"
                            else None)
    s["sampling_boost"] = (uniform(rng, *ranges["sampling_boost"]) if feature and family == "B-informative"
                           else None)
    s["action"] = ({"ratio": uniform(rng, *ranges["action_ratio"]), "higher": integer(rng, 0, 1)}
                   if feature and family == "B-action" else None)
    s["bit"] = integer(domain.stream(f"{base}/scope/{k}/bits"), 0, 1)
    return s


def _split(e: float, ratio: float, higher: int) -> tuple[float, float]:
    """Two rates with the given ratio whose mean is e: (rate for case 0, rate for case 1)."""
    lo = quantise(2 * e / (1 + ratio))
    hi = quantise(ratio * lo)
    return (hi, lo) if higher == 0 else (lo, hi)


def _error_at(s: dict, cycle: int) -> float:
    if s["drift_end"] is None:
        return s["error"]
    frac = min(1.0, (cycle - s["birth"]) / UNREGISTERED["drift_cycles"])
    return quantise(expit(logit(s["error"]) + (logit(s["drift_end"]) - logit(s["error"])) * frac))


def _dormant(s: dict, cycle: int) -> bool:
    return s["dormant"] is not None and s["dormant"][0] <= cycle < s["dormant"][0] + s["dormant"][1]


class _State:
    """A scope's hidden state carried from reading to reading and cycle to cycle."""
    __slots__ = ("relation", "signal", "ramp", "pending", "burst", "prev_error", "count", "disagreed")

    def __init__(self, relation: int):
        self.relation, self.signal = relation, float(relation)
        self.ramp = self.pending = self.burst = self.prev_error = None
        self.count, self.disagreed = 0, False


def _point(truth: dict, s: dict, st: _State, cycle: int, at: float, **extra) -> None:
    truth["change_points"].append({"root": s["root"], "cycle": cycle, "at": at, "reading": st.count,
                                   "kind": s["regime"], "relation": st.relation, **extra})


def _flip(s: dict, st: _State) -> None:
    st.relation = 1 - st.relation
    st.signal = float(st.relation)


# -- the per-cycle clock: changes as a Poisson process in event time --

def _advance(s: dict, st: _State, t: float, start: int, truth: dict, *, before: bool = False) -> None:
    """Bring a scope's setup to time t: a paired change falling due (at or before t; strictly before with before=True)
    and a ramp's progress."""
    if st.pending is not None and (st.pending < t if before else st.pending <= t):
        due, st.pending = st.pending, None
        _flip(s, st)
        _point(truth, s, st, int((due - start) // DAY) + 1, due)
    if st.ramp is not None:
        t0, span, frm, to = st.ramp
        if t >= t0 + span:
            st.ramp, st.signal, st.relation = None, float(to), int(to)
        else:
            st.signal = quantise(frm + (to - frm) * (t - t0) / span)
            if 2 * (t - t0) >= span:
                st.relation = int(to)


def _onset(s: dict, st: _State, t: float, u: float, cycle: int, truth: dict) -> None:
    if s["regime"] == "gradual":
        if st.ramp is not None:                     # no new onset while a ramp runs
            return
        cycles = uniform_at(RAMP_CYCLES, u)
        st.ramp = [t, cycles * DAY, st.signal, 1.0 - st.signal]
        truth["change_points"].append({"root": s["root"], "cycle": cycle, "at": t, "reading": st.count,
                                       "kind": "gradual", "relation": 1 - st.relation, "duration": cycles})
        return
    if st.pending is not None:                      # a pair's second change is due: no new onset before it
        return
    _flip(s, st)
    _point(truth, s, st, cycle, t)
    if s["paired"]:
        st.pending = t + uniform_at(PAIR_GAP_CYCLES, u) * DAY


# -- the per-reading clock (B-readhazard): the generator's original change process --

def _read_change(s: dict, st: _State, u, cycle: int, at: float, truth: dict) -> None:
    if s["regime"] in ("abrupt", "recurring"):
        change = False
        if st.pending is not None:
            st.pending -= 1
            if st.pending == 0:
                st.pending, change = None, True
        elif u[0] < s["hazard"]:
            change = True
            if s["paired"]:
                lo, hi = UNREGISTERED["pair_gap"]
                st.pending = lo + min(hi - lo, int(u[1] * (hi - lo + 1)))
        if change:
            _flip(s, st)
            _point(truth, s, st, cycle, at)
    elif s["regime"] == "gradual":
        if st.ramp is None and u[0] < s["hazard"]:
            lo, hi = PLAN_FIXED["ramp_readings"]
            length = lo + min(hi - lo, int(u[1] * (hi - lo + 1)))
            st.ramp = [st.signal, 1.0 - st.signal, 0, length]
            truth["change_points"].append({"root": s["root"], "cycle": cycle, "at": at, "reading": st.count,
                                           "kind": "gradual", "relation": 1 - st.relation, "length": length})
        if st.ramp is not None:
            st.ramp[2] += 1
            frm, to, k, length = st.ramp
            st.signal = quantise(frm + (to - frm) * k / length)
            if 2 * k >= length:
                st.relation = int(to)
            if k >= length:
                st.ramp = None


def _read(s: dict, st: _State, u, cycle: int, at: float, action: int, truth: dict) -> tuple[int, dict]:
    """One reading of a scope under the setup in force: bursts, the error in force, the draw; returns (corrected
    reading, the reading's truth)."""
    root = s["root"]
    state = ""
    if s["burst_rate"] is not None:
        if st.burst is None and u[2] < s["burst_rate"]:
            lo, hi = PLAN_FIXED["burst_length"]
            kind = "inverted" if u[3] < UNREGISTERED["burst_inverted"] else "noise"
            st.burst = [kind, lo + min(hi - lo, int(u[4] * (hi - lo + 1)))]
            truth["bursts"].append({"root": root, "cycle": cycle, "at": at, "reading": st.count, "kind": kind,
                                    "length": st.burst[1]})
        if st.burst is not None:
            state = f"burst-{st.burst[0]}"
            st.burst[1] -= 1
            if st.burst[1] == 0:
                st.burst = None
    e = _error_at(s, cycle)
    oracle = e
    if s["asymmetry"] is not None:                  # (P(read 1 | true 0), P(read 0 | true 1))
        e0, e1 = _split(e, s["asymmetry"]["ratio"], s["asymmetry"]["higher"])
        oracle = e1 if st.relation == 1 else e0
    elif s["action"] is not None:
        e0 = e1 = oracle = _split(e, s["action"]["ratio"], s["action"]["higher"])[action]
    elif s["lag_correlation"] is not None:          # a two-state chain of errors, stationary at e
        r = s["lag_correlation"]
        p = e if st.prev_error is None else (e + r * (1 - e) if st.prev_error else e * (1 - r))
        e0 = e1 = quantise(p)
    else:
        e0 = e1 = e
    value = int(u[5] < st.signal)
    err = u[6] < (e1 if value == 1 else e0)
    corrected = value ^ int(err)
    theta = st.signal * (1 - e1) + (1 - st.signal) * e0
    if state == "burst-noise":
        corrected, theta = int(u[7] < 0.5), 0.5
    elif state == "burst-inverted":
        corrected, theta = 1 - corrected, 1 - theta
    st.prev_error = err
    st.disagreed = st.disagreed or corrected != value
    st.count += 1
    if not state and st.ramp is not None:
        state = "ramp"
    return corrected, {"root": root, "theta": quantise(theta), "error": oracle, "signal": st.signal, "value": value,
                       "state": state}


def _derangement(rng, n: int) -> list[int]:
    while True:
        p = permutation(rng, n)
        if all(i != j for i, j in enumerate(p)):
            return p


def draw(domain: Domain, family: str, index: int, *, horizon: int = MAX_HORIZON, ranges: dict | None = None) -> World:
    """One instance of a family in a domain: a pure function of (domain, family, index, horizon, ranges). Without
    `ranges` the instance draws its own (draw_ranges); a public domain may be given them."""
    if not isinstance(domain, Domain):
        raise DomainError("a draw needs a Domain (Domain.public, Domain.rehearsal or Domain.sealed)")
    if family not in FAMILIES:
        raise ValueError(f"{family!r} is not a family ({', '.join(FAMILIES)})")
    if isinstance(index, bool) or not isinstance(index, int) or index < 0:
        raise ValueError("an instance index is a whole number from 0")
    if isinstance(horizon, bool) or not isinstance(horizon, int) or not 1 <= horizon <= MAX_HORIZON:
        raise ValueError(f"a horizon is 1 to {MAX_HORIZON} cycles")
    if ranges is not None and domain.kind == "sealed":
        raise DomainError("a sealed set draws its ranges from the look's seed; none may be given")
    if ranges is None:
        ranges, positions = draw_ranges(domain, family, index)
    else:
        positions = None
    ranges = check_ranges(ranges)
    if hazard_key(family) not in ranges:
        raise ValueError(f"{family} needs the range {hazard_key(family)}")
    base = f"{family}/{index}"

    variant, specs = _structure(domain, base, family, index)
    rng = domain.stream(f"{base}/noise")
    lo, hi = ranges["noise_lower"], ranges["noise_upper"]
    centre = log_uniform(rng, lo, hi) if chance(rng, ranges["noise_log_weight"]) else uniform(rng, lo, hi)
    sigma = uniform(rng, 0.0, ranges["sigma_max"])
    offset = 0.0
    if chance(rng, ranges["offset_probability"]):
        offset = uniform(rng, 0.0, ranges["offset_max"]) * (1 if chance(rng, UNREGISTERED["offset_sign"]) else -1)
    if family in ("B-correct", "B-homogeneous"):
        sigma, offset = 0.0, 0.0
    if family == "B-correct":
        centre = CONTROL_READING_ERROR
    inst = {"centre": centre, "sigma": sigma, "offset": quantise(offset)}
    inst["mechanism"] = integer(domain.stream(f"{base}/mechanism"), 0, 1)
    rng = domain.stream(f"{base}/owner")
    inst["owner"] = {"answers": uniform(rng, *ranges["owner_answers"]),
                     "truthful": uniform(rng, *ranges["owner_truthful"]),
                     "answer_delay": list(ranges["owner_answer_delay"]),
                     "refuses": uniform(rng, *ranges["owner_refuses"]),
                     "decision_delay": list(ranges["owner_decision_delay"]),
                     "key": domain.key(f"{base}/owner").hex()}

    scopes = [_scope(domain, base, k, spec, family, inst, ranges) for k, spec in enumerate(specs)]

    rng = domain.stream(f"{base}/surface")       # surface: drawn from nothing hidden
    epoch = "e-" + token(rng, 10)
    start = integer(rng, *_START)
    actors = [token(rng, integer(rng, 5, 9)) for _ in range(integer(rng, 1, 3))]
    names: list[str] = []
    while len(names) < len(scopes):
        name = token(rng, integer(rng, 6, 12))
        if name not in names:
            names.append(name)
    order = permutation(rng, len(scopes))
    for s, name in zip(scopes, names):
        s["root"] = name
    surface = {"epoch": epoch, "start": start, "actors": actors,
               "scopes": [{"root": scopes[k]["root"], "channel": scopes[k]["channel"]} for k in order]}

    rng = domain.stream(f"{base}/control")
    profiled = [s["root"] for s in scopes if s["channel"] != "reference"]
    perm = _derangement(rng, len(profiled))
    control = {"permutation": {profiled[i]: profiled[perm[i]] for i in range(len(profiled))},
               "canary": hex_token(rng, 32)}

    w = inst["mechanism"]
    states = [_State(w ^ (s["bit"] if s["channel"] != "reference" else s["polarity"])) for s in scopes]
    truth_lists = {"change_points": [], "bursts": []}
    relations = {s["root"]: [] for s in scopes}
    readings, per_reading = [], []
    for cycle in range(1, horizon + 1):
        day = []
        end = start + cycle * DAY
        for k, (s, st) in enumerate(zip(scopes, states)):
            if cycle < s["birth"]:                  # no setup before birth: nothing changes, nothing is read
                st.disagreed = False
                continue
            timed = s["clock"] == "cycle" and s["regime"] in CHANGING
            items = []
            if timed:                               # change onsets: alive cycles, dormant ones included
                rng = domain.stream(f"{base}/scope/{k}/cycle/{cycle}/change")
                for _ in range(poisson(rng, s["hazard"])):
                    items.append((start + (cycle - 1) * DAY + integer(rng, 0, DAY * 1000 - 1) / 1000, 0, "",
                                  rng.random()))
            if not _dormant(s, cycle):
                rate = s["rate"] * (s["sampling_boost"] if s["sampling_boost"] is not None and st.disagreed else 1.0)
                st.disagreed = False
                rng = domain.stream(f"{base}/scope/{k}/cycle/{cycle}/surface")
                n = poisson(rng, rate)
                if n:
                    offsets = [integer(rng, 0, DAY * 1000 - 1) for _ in range(n)]
                    visible = [{"id": "ev-" + hex_token(rng, 20), "sample_id": "sm-" + hex_token(rng, 12),
                                "action": integer(rng, 0, 1), "actor": actors[integer(rng, 0, len(actors) - 1)]}
                               for _ in range(n)]
                    hidden = domain.stream(f"{base}/scope/{k}/cycle/{cycle}/hidden")
                    for ms, v in sorted(zip(offsets, visible), key=lambda p: (p[0], p[1]["id"])):   # delivery order
                        u = [hidden.random() for _ in range(_UNIFORMS)]
                        # IEEE arithmetic only: the same everywhere
                        items.append((start + (cycle - 1) * DAY + ms / 1000, 1, v["id"], (v, u)))
            else:
                st.disagreed = False
            for at, kind, _, payload in sorted(items, key=lambda item: item[:3]):
                if timed:
                    _advance(s, st, at, start, truth_lists)
                if kind == 0:
                    _onset(s, st, at, payload, cycle, truth_lists)
                    continue
                v, u = payload
                if s["clock"] == "reading":
                    _read_change(s, st, u, cycle, at, truth_lists)
                corrected, t = _read(s, st, u, cycle, at, v["action"], truth_lists)
                day.append(({"cycle": cycle, "at": at, "id": v["id"], "epoch": epoch, "channel": s["channel"],
                             "action": v["action"], "bit": corrected ^ v["action"], "root": s["root"],
                             "sample_id": v["sample_id"], "actor": v["actor"]}, t))
            if timed:
                _advance(s, st, end, start, truth_lists, before=True)
        day.sort(key=lambda pair: (pair[0]["at"], pair[0]["id"]))
        readings += [r for r, _ in day]
        per_reading += [t for _, t in day]
        for s, st in zip(scopes, states):
            relations[s["root"]].append(st.relation)
    for lst in truth_lists.values():
        lst.sort(key=lambda c: (c["at"], c["root"]))
    truth = {"family": family, "domain": domain.kind, "tag": domain.tag, "index": index, "horizon": horizon,
             "variant": variant, "ranges": ranges, "positions": positions, "instance": inst, "scopes": scopes,
             "per_reading": per_reading, "relations": relations, "control": control, **truth_lists}
    return World(surface, tuple(readings), truth)


# ---- sets and the guard ----------------------------------------------------------------------------------------

PUBLIC_SIZES = {      # EVALUATION_PLAN 4.6 (B-readhazard as every other small family)
    "development": {"B-mixed": 20, "B-sparse": 20, **{f: 5 for f in FAMILIES[2:]}},
    "selection": {"B-mixed": 20, "B-sparse": 20},
    # the nine small families at 10 each were added by PREREGISTRATION Correction 30 (P1's projected admissibility);
    # each instance has its own named streams, so no earlier instance of the split changed
    "confirmation": {"B-mixed": 20, "B-sparse": 20, "B-correct": 10, "B-homogeneous": 10,
                     **{f: 10 for f in SMALL_FAMILIES}},
}


LOOK_CEILING = 400      # instances per primary family: the hard ceiling of the compute-budget cap (R-D)
B_CORRECT = 120         # PREREGISTRATION 5 and Correction 2 (40 before it): the instances FM needs to be a test


def look_sizes(n_mixed: int, n_sparse: int) -> dict:
    """The instances of a look (PREREGISTRATION 5): n_M and n_S are multiples of 10 from 40 to the hard ceiling of
    400; the cap in force is the compute budget's, fixed as a number in part 2 (PREREGISTRATION 8, ruling R-D).
    B-correct has B_CORRECT instances (Correction 2). A size changes no draw: an instance is a function of its
    domain, family and index only."""
    for name, n in (("n_M", n_mixed), ("n_S", n_sparse)):
        if isinstance(n, bool) or not isinstance(n, int) or not 40 <= n <= LOOK_CEILING or n % 10:
            raise ValueError(f"{name} is a multiple of 10 from 40 to {LOOK_CEILING} (PREREGISTRATION 8)")
    return {"B-mixed": n_mixed, "B-sparse": n_sparse, "B-correct": B_CORRECT, "B-homogeneous": 20,
            **{f: 10 for f in SMALL_FAMILIES}}


def _set(domain: Domain, kind: str, sizes: dict, horizon: int) -> list[World]:
    require_kind(domain, kind)
    worlds = [draw(domain, family, i, horizon=horizon) for family in FAMILIES for i in range(sizes.get(family, 0))]
    return [require(w, kind) for w in worlds]


def public_set(split: str, *, horizon: int = MAX_HORIZON) -> list[World]:
    """A public split (development, selection, confirmation) at its documented sizes."""
    return _set(Domain.public(split), "public", PUBLIC_SIZES[split], horizon)


def rehearsal_set(freeze_commit: str, preregistration_sha256: str, look: str, n_mixed: int, n_sparse: int, *,
                  horizon: int = MAX_HORIZON) -> list[World]:
    """The freeze's public rehearsal set (ARCHITECTURE 16.5), at a look's sizes."""
    return _set(Domain.rehearsal(freeze_commit, preregistration_sha256, look), "public",
                look_sizes(n_mixed, n_sparse), horizon)


def audit_domain(k: int) -> Domain:
    """Leak-audit set k's public domain (streams.Domain.audit; PREREGISTRATION 8, Corrections 25 and 31): only the
    fixed labels audit-00 to audit-199 exist, and nobody chooses a first label."""
    try:
        return Domain.audit(k)
    except DomainError as exc:
        raise ValueError(str(exc)) from None


def audit_set(k: int, n_mixed: int, n_sparse: int, *, horizon: int = MAX_HORIZON) -> list[World]:
    """Leak-audit set k at a look's sizes, for counting the audit's false alarms on clean sets (no arm is run)."""
    return _set(audit_domain(k), "public", look_sizes(n_mixed, n_sparse), horizon)


def sealed_set(open_digest: str, n_mixed: int, n_sparse: int, *, repo=None,
               horizon: int = MAX_HORIZON) -> list[World]:
    """A look's drawn set: only from the seed of a completed look in the ledger (Domain.sealed)."""
    return _set(Domain.sealed(open_digest, repo=repo), "sealed", look_sizes(n_mixed, n_sparse), horizon)


def require(world: World, kind: str) -> World:
    """The world, if it was drawn in a domain of this kind (DomainError otherwise)."""
    if world.truth.get("domain") != kind:
        raise DomainError(f"a {kind} path was given a {world.truth.get('domain')} world ({world.truth.get('tag')})")
    return world


def development(family: str, index: int, *, horizon: int = MAX_HORIZON) -> World:
    """A development instance (any index: development may be drawn from without limit)."""
    return draw(Domain.public("development"), family, index, horizon=horizon)


# ---- the simulated owner (EVALUATION_PLAN 3.2, 4.2) ------------------------------------------------------------

def owner_answer(world: World, question: str, cycle: int) -> dict:
    """The owner's response to a change or setup question, keyed by (question identity, cycle): whether it answers,
    whether truthfully, and after how many cycles."""
    o = world.truth["instance"]["owner"]
    rng = seal.stream(bytes.fromhex(o["key"]), f"question/{question}/{int(cycle)}")
    return {"answers": chance(rng, o["answers"]), "truthful": chance(rng, o["truthful"]),
            "delay": integer(rng, *o["answer_delay"])}


def owner_decision(world: World, scope: str, ordinal: int) -> dict:
    """The owner's decision on a proposal, keyed by (scope, the proposal's ordinal for that scope): approved with
    probability 1 - r, after a drawn delay."""
    o = world.truth["instance"]["owner"]
    rng = seal.stream(bytes.fromhex(o["key"]), f"proposal/{scope}/{int(ordinal)}")
    return {"approves": not chance(rng, o["refuses"]), "delay": integer(rng, *o["decision_delay"])}


# ---- reference quantities the evaluation needs (generator side only) -------------------------------------------

def scored(world: World) -> list[bool]:
    """Per reading: whether it is scored (a profiled scope's reading; never a reference root's, never an established
    scope's in B-sparse)."""
    flags = {s["root"]: s["scored"] for s in world.truth["scopes"]}
    return [flags[r["root"]] for r in world.readings]


def true_probabilities(world: World) -> list[float]:
    """Per reading: theta, the generator's probability that the corrected reading (bit XOR action) is 1."""
    return [t["theta"] for t in world.truth["per_reading"]]


def oracle_errors(world: World) -> list[float]:
    """Per reading: the oracle arm's input, the scope's true reading error in force (in B-asymmetric and B-action the
    rate that applies to that reading; in B-autocorrelated the chain's stationary rate)."""
    return [t["error"] for t in world.truth["per_reading"]]


def change_points(world: World, kinds=CHANGING) -> list[dict]:
    """The planted change points (root, cycle, time, the ordinal of the scope's first reading at or after it, kind,
    new relation; a ramp's duration in cycles, or its length in readings in B-readhazard)."""
    return [c for c in world.truth["change_points"] if c["kind"] in kinds]


def task_by_time(world: World) -> dict:
    """The task-by-time structure for retention and transfer: per scored scope (a task) its birth, whether it was
    born late (an unseen context), its readings per cycle, and its true relation at the end of every cycle."""
    tasks = [s for s in world.truth["scopes"] if s["scored"]]
    counts = {s["root"]: [0] * world.horizon for s in tasks}
    for r in world.readings:
        if r["root"] in counts:
            counts[r["root"]][r["cycle"] - 1] += 1
    return {"cycles": world.horizon, "tasks": [s["root"] for s in tasks],
            "birth": {s["root"]: s["birth"] for s in tasks},
            "late_born": [s["root"] for s in tasks if s["late_born"]],
            "readings": counts, "relation": {s["root"]: world.truth["relations"][s["root"]] for s in tasks}}


__all__ = ["AUDIT_LABEL", "AUDIT_RECOUNT", "AUDIT_SETS", "B_CORRECT", "CHANGING", "CONTROL_READING_ERROR", "CONTROL_REFERENCE_ERROR", "CONTROL_REFERENCE_FLIP", "DAY",
           "FAMILIES", "HAZARD_PER_CYCLE", "HORIZONS", "MAX_HORIZON", "META_RANGES", "OBSERVATION_FIELDS",
           "PAIR_GAP_CYCLES", "audit_domain", "audit_set", "PER_READING_HAZARD", "PLAN_FIXED", "PUBLIC_SIZES", "RAMP_CYCLES", "READINGS_PER_CYCLE",
           "READING_CLOCK", "REGIMES", "SMALL_FAMILIES", "STRATA", "UNREGISTERED", "World", "canonical",
           "change_points", "check_ranges", "development", "digest", "draw", "draw_ranges", "evidence_digest",
           "exposure", "from_canonical", "hazard_key", "look_sizes", "observation", "oracle_errors", "owner_answer",
           "owner_decision", "public_set", "rehearsal_set", "require", "scored", "sealed_set", "set_digest",
           "task_by_time", "true_probabilities"]
