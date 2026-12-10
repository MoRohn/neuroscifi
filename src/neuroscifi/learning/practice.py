"""The product's own practice environments: generated streams with their own truth, run on in-memory individuals
(spec RECURSIVE 6 "Practice environments", 15.2, 15.3, 15.12, 16.1, 16.3; ADR-122 item 7).

What this generator can emit is declared in CAPABILITIES and pinned by its digest (CAPABILITIES_DIGEST, checked by
tests/learning): camera and reference readings only; a change of one camera's alignment (`camera_root`), of the
mechanism (`mechanism`) or of nothing (`none`); abrupt, paired or gradual changes, a burst of noise, or no change;
reference readings available, unavailable or unreliable. It has no word channel, no partner change and no relay or
repeated-report structure: those belong to the transfer family the evaluator holds out, and a test proves over 2,000
draws that no emitted stream holds a word reading, a partner change or a copied sample.

An environment (environment()) is pure data, drawn from a seed and a gap's signature: the readings of each day, the
reference reading that a request would reveal at the start of each day (drawn ahead, revealed only on request, so
the stream has the prefix property), the simulated owner's coin for each day, and the truth (the mechanism bit and
each camera's alignment bit, day by day, and the change that happened). Its digest is the sha256 of its canonical
JSON; its reading-pattern signature (pattern()) is the sha256 of what the readings show day by day (channel, the
root's rank by first appearance, the corrected reading), with no ids and no times.

The signature (signature()) is a plain dict, which learning/estimate.py will produce:
  stratum                the gap's stratum (learning/record.py STRATA) or None
  noises                 spec 20.2: the individual's per-root noise figures (estimate.world), at most NOISES_MOST
                         numbers from 0 to 0.5; with `rates`, camera i's reading error is the i-th of them, else one
                         of them drawn at random; +-NOISE_JITTER, cut to NOISES_CUT. Without it, `noise` as below
  rates                  RECURSIVE R4-B second: the individual's camera roots' readings per day (estimate.world, in
                         the order of `noises`): the variant has that many cameras at those rates. Without it, the
                         default range of cameras and rates
  noise                  the share of readings that disagree with the relation held, 0 to 0.5
  change_rate            changes the owner confirmed per 100 learning readings, 0 up
  reference_reliability  the share of reference requests a reading served, 0 to 1
  cost_vector            the costs in force (config.COST_VECTORS); read by the search, not by the generator
  warmup_days            RECURSIVE R4-B second (in place of spec 20.2's q): the individual's days since the last
                         change it saw, at its decisions (estimate.world's quantiles); a variant has a warm-up of W
                         days of readings before its first scored day, with no decision, W one of these figures drawn
                         at random, rounded, at most WARMUP_MOST; the change still starts inside the scored days.
                         Without it, no warm-up
  reference_rate         R4-B second: the individual's reference readings per day; the warm-up feeds each reference
                         root that rate over the two roots (besides the setup's readings on its first day). Without it,
                         the setup's only
  reference_flip         R4-B second: the share of the individual's reference roots reading inverted; each practice
                         reference root reads inverted with this probability. Without it, POLARITY_FLIP
  change_share           R4-B second: the individual's share of decisions in a change situation (estimate.world); a
                         variant holds a change with the probability that gives its scored days, after the onset,
                         that share (_after_share), at most 1. Without it, from change_rate as below
  weights                spec 20.2: the weights table, one number per situation cell (estimate.cell, CELLS_N of
                         them, each 0 to WEIGHT_CLIP); it does not shape a variant (environment() carries it beside the
                         world, outside its digest) and reward() scores by it
  states                 optional: feature vectors (learning/features.py, 14 numbers) of the failing traces
  patterns               optional: pattern signatures of the individual's recorded real streams (recorded_patterns())
A missing key takes the generator's default range. The mapping, key by key:
  noise                  each reading's error is drawn within +-NOISE_JITTER of it (cut to 0.01..0.35); default
                         NOISE_RANGE
  change_rate            P(the variant holds a change) = 1 - exp(-rate x the episode's expected readings / 100), cut
                         to CHANGE_SHARE_BOUNDS; default DEFAULT_CHANGE_SHARE
  reference_reliability  q: references `available` with probability q, `unreliable` and `unavailable` (1 - q) / 2
                         each; default one third each
  stratum                its kind tilts the changed factor (camera: 3 in 4 camera_root; mechanism: 3 in 4
                         mechanism; word: no tilt, this generator has no word channel); its region tilts the
                         structure (a: more paired and gradual changes, the ambiguous ones; b: references more often
                         missing or unreliable)
`generic=True` (the ablation arm `generic_practice`) ignores the signature: the default ranges, no tilt, and no
recorded state. What it lacks is everything the individual's experience says: its noise, how often its world
changes, how reliable its references are, the stratum where it fails, and where its failing decisions stood.

Nearest-state seeding (nearest()): from a pool of variants, the ones whose early state (the feature vector rules-v1's
assessment gives on the variant's probe day: two days after the onset, or mid-episode without a change) lies nearest
to the recorded feature vectors of the failing traces, each feature scaled by its range. Each probe feeds the
variant's first days to an in-memory individual; the caller counts every day fed as a simulated decision (the probe
days are known before probing, probe_day()).

A variant is refused (variants()) when its digest or its pattern was used already, when its truth cannot be told
within its horizon (unsound()), or when its pattern equals one of the individual's recorded real streams. The owner's
evidence is read only to compute those patterns (recorded_patterns()); nothing of it is copied.

run(env, params) lives an episode: an in-memory individual (store.create on ":memory:", learning `observe` so its
traces and features are the product's), fed day by day. At the start of each day the simulated owner answers the
open questions from the environment's truth as an owner could know it (they know whether a camera was moved or the
mechanism changed, and when: a change question about a scope is confirmed when that scope changed since the episode
began and that change is not confirmed yet, refused otherwise; they answer on a day only when that day's coin says
so), then a requested reference reading is revealed (the one drawn ahead for that day, when one is open and the
reference arrives), then the day's readings arrive, then the executive decides once, by `learned-v1` with `params`
as the active candidate (or by rules-v1 when `params` is None). The individual, its connection and every byte are
gone when run returns. `sample=True` draws each decision from the softmax of the allowed actions' scores
(temperature 1), by adding Gumbel noise to the biases of a fresh candidate for that day (the Gumbel-max draw).

Each day's record carries the decision's situation as the product would record it: the trace row the in-memory
individual wrote for that decision (learning `observe` traces every decision in learned-v1's regions; run() reads that
row back from the in-memory individual, by its decision's time, and writes nothing of its own): its stratum, its
features, its `confidence` and its cell (estimate.cell); None outside the regions. With `tail=True` (the fidelity check,
spec 20.4) the episode ends with a readings-only tail, TAIL_READINGS readings of each camera from the truth of the last
day, and one final settlement (trace.settle: its third pass labels each act scope from its own later readings with
trace.later_reading_label), and each day's record gains the labels of its act scopes.

reward(records, env, costs, weights) is the utility of spec 15.2 and 16.1 under a cost vector: an act scores `right_act` only
when every scored scope (the mechanism, and each camera with a reading) holds the truth's relation for that day (its
probability at or over one half, a tie read as 1), otherwise the penalty of its most confident wrong scope
(`wrong_confident` at a probability held of at least `confident_at`, else `wrong`); an act before any scored scope
has a reading (no learning reading fed yet in the episode) scores 0; a defer costs `defer`, and so does an observe on a
day when readings arrived (it waits as a defer does; an observe on a day without readings costs nothing);
interruptions are charged once per new question, once per day a reference was served, and once per request
that ended unserved (at the episode's end, an open request no reading served ended unserved). It returns the mean per
decision with its parts; with a weights table (the argument, else the environment's) the mean is weighted, sum(w u) /
sum(w), w the table's number for the day's cell (1 for a day outside learned-v1's regions, which has no cell).

weights(shares, cells) and fidelity(mix, lives, table) are spec 20.2's weights and 20.4's gate, pure (module functions
below).

Imports nothing of acceptance/: it is separate code from the evaluator's worlds.
"""

from __future__ import annotations

import hashlib
import json
import math
import time

import numpy as np

from ..instance import beliefs, evidence, executive, store
from ..instance.errors import Conflict, ValidationError
from . import config, estimate, features, record
from . import rule as seam

DAY = 86_400.0
START = 1_800_000_000.0         # the practice clock's first instant (any fixed time: nothing reads the host's clock)
EPOCH = "practice"
MAX_HORIZON = 15                # spec 15.4: a practice horizon is at most 15 days
MIN_HORIZON = 8
CAPABILITIES = {
    "channels": ("camera", "reference"),
    "factors": ("camera_root", "mechanism", "none"),
    "structures": ("abrupt", "paired", "gradual", "noise_burst", "no_change"),
    "references": ("available", "unavailable", "unreliable"),
}
CAPABILITIES_DIGEST = hashlib.sha256(json.dumps(CAPABILITIES, sort_keys=True, separators=(",", ":"))
                                     .encode("ascii")).hexdigest()
CHANGE_STRUCTURES = ("abrupt", "paired", "gradual")
QUIET_STRUCTURES = ("noise_burst", "no_change")
# the generator's default ranges (the generic arm's whole world)
NOISE_RANGE = (0.03, 0.25)
NOISE_JITTER = 0.04
DEFAULT_CHANGE_SHARE = 0.6
CHANGE_SHARE_BOUNDS = (0.2, 0.9)
FACTOR_SHARE = {"camera_root": 0.6, "mechanism": 0.4}
STRUCTURE_SHARE = {"abrupt": 0.45, "paired": 0.25, "gradual": 0.30}
QUIET_SHARE = {"noise_burst": 0.5, "no_change": 0.5}
CAMERAS = (1, 3)                # cameras per variant, both ends included
RATE_RANGE = (0.6, 1.6)         # camera readings per day
OWNER_ANSWERS = (0.6, 1.0)      # the share of days on which the simulated owner answers
SETUP_REFERENCES = 2            # day 1: this many readings from each of the two reference roots (the setup)
REFERENCE_ROOTS = ("r1", "r2")
REFERENCE_ERROR = {"available": 0.10, "unreliable": 0.25}
REFERENCE_ARRIVES = {"available": 0.95, "unreliable": 0.5, "unavailable": 0.0}
POLARITY_FLIP = beliefs.REFERENCE_FLIP
RAMP = 3                        # days of a gradual change
BURST_ERROR = 0.45
BURST_READINGS = 3
MIN_AFTER = beliefs.MIN_AFTER_CHANGE    # readings of a changed channel the change test needs after the onset
SIGNATURE_KEYS = ("stratum", "noise", "noises", "rates", "warmup_days", "reference_rate", "reference_flip",
                  "change_share", "change_rate", "reference_reliability", "cost_vector", "weights", "states",
                  "patterns")
GENERATOR = "practice-v2"       # spec 20.2: the warm-up and the per-camera noise; it enters every own variant's seed
GENERIC_GENERATOR = "practice-v1"   # the generic comparator's worlds, byte-identical to before spec 20 (seed and env)
# spec 20.2: matching practice to the individual's own decisions
NOISES_MOST = estimate.NOISES_MOST
NOISES_CUT = (0.01, 0.45)
WARMUP_MOST = 30                # a warm-up's days at most: a bound on the night's cost (readings, not decisions)
RATES_MOST = 1000.0             # readings per day a signature's rate may say, at most
WEIGHT_CLIP = 5.0               # w(cell) = min(WEIGHT_CLIP, p_individual / p_practice)
TAIL_READINGS = 12              # readings of each camera after the last day: trace.SETTLE_WINDOW, so every act is labelled
# the fidelity gate (spec 20.4)
FIDELITY_ESS = 0.3              # F1: effective sample size at least this share of the traced decisions
FIDELITY_UNMATCHED = 0.10       # F1: the individual's mass in cells practice never reaches, at most
FIDELITY_SHARES = 0.10          # F2: the act and reference-request shares within this of the individual's
FIDELITY_SUSPECT = 0.08         # F3: the 90 % interval of the suspect shares' difference within +-this
FIDELITY_MEANS = 0.10           # F4: the features' weighted means within this share of the feature's range


# ---- the signature ----------------------------------------------------------------------------------------------------

def signature(raw) -> dict:
    """`raw` (a dict of SIGNATURE_KEYS, or None) as the generator reads it: every key present, a missing one None, the
    states as tuples of 14 floats, the patterns as a frozenset. ValueError for an unknown key or a value out of range."""
    raw = dict(raw or {})
    unknown = set(raw) - set(SIGNATURE_KEYS)
    if unknown:
        raise ValueError(f"a signature holds only {', '.join(SIGNATURE_KEYS)}")
    out = {k: raw.get(k) for k in SIGNATURE_KEYS}
    if out["stratum"] is not None and out["stratum"] not in record.STRATA:
        raise ValueError("a signature's stratum is one of learning/record.py STRATA")
    for key, high in (("noise", 0.5), ("change_rate", 1e6), ("reference_reliability", 1.0)):
        value = out[key]
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))
                                  or not math.isfinite(value) or not 0 <= value <= high):
            raise ValueError(f"a signature's {key} is a number from 0 to {high:g}")
        out[key] = None if value is None else float(value)
    if out["cost_vector"] is not None and out["cost_vector"] not in config.COST_VECTORS:
        raise ValueError("a signature's cost_vector is one of config.COST_VECTORS")
    for key, high in (("reference_rate", RATES_MOST), ("reference_flip", 1.0), ("change_share", 1.0)):
        value = out[key]
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))
                                  or not math.isfinite(value) or not 0 <= value <= high):
            raise ValueError(f"a signature's {key} is a number from 0 to {high:g}")
        out[key] = None if value is None else float(value)
    for key, most, high in (("noises", NOISES_MOST, 0.5), ("weights", estimate.CELLS_N, WEIGHT_CLIP),
                            ("rates", NOISES_MOST, RATES_MOST), ("warmup_days", NOISES_MOST, 1e6)):
        values = out[key]
        if values is None:
            continue
        values = list(values)
        if not values or len(values) > most or (key == "weights" and len(values) != most) or not all(
                isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and 0 <= v <= high
                for v in values):
            raise ValueError(f"a signature's {key} are at most {most} numbers from 0 to {high:g}")
        out[key] = tuple(float(v) for v in values)
    if out["rates"] is not None and (out["noises"] is None or len(out["rates"]) != len(out["noises"])):
        raise ValueError("a signature's rates go with as many noises, root by root")
    states = []
    for x in out["states"] or ():
        if len(x) != features.SIZE or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in x):
            raise ValueError(f"a recorded state is {features.SIZE} finite numbers")
        states.append(tuple(float(v) for v in x))
    out["states"] = tuple(states)
    out["patterns"] = frozenset(out["patterns"] or ())
    return out


GENERATOR_KEYS = ("stratum", "noise", "noises", "rates", "warmup_days", "reference_rate", "reference_flip",
                  "change_share", "change_rate", "reference_reliability")
_LISTS = ("noises", "rates", "warmup_days")


def _after_share(top) -> float:
    """The mean share of a changing variant's scored days on or after its onset, over the generator's own horizons
    (MIN_HORIZON..top, as _design draws them) and onsets (3..T-3): the share change_share is divided by."""
    shares = [(T - o + 1) / T for T in range(max(MIN_HORIZON, top - 5), top + 1) for o in range(3, T - 2)]
    return sum(shares) / len(shares)


def generator_part(sig) -> dict:
    """The signature's part that shapes a variant (what a fresh-process test is handed besides its seeds): stratum,
    noise, the lists noises, rates and warmup_days, reference_rate, reference_flip, change_share, change_rate,
    reference_reliability, the absent ones left out."""
    return {k: list(sig[k]) if k in _LISTS else sig[k] for k in GENERATOR_KEYS if sig.get(k) is not None}


# ---- drawing a variant ------------------------------------------------------------------------------------------------

def _rng(sig, seed, generic, horizon):
    part = {} if generic else generator_part(sig)
    text = json.dumps([GENERIC_GENERATOR if generic else GENERATOR, part, int(seed), bool(generic), horizon],
                      sort_keys=True, separators=(",", ":"))
    words = np.frombuffer(hashlib.sha256(text.encode("ascii")).digest(), dtype=np.uint32)
    return np.random.default_rng(np.random.SeedSequence([int(w) for w in words]))


def _pick(rng, shares) -> str:
    names = sorted(shares)
    p = np.array([shares[n] for n in names], dtype=float)
    return names[int(rng.choice(len(names), p=p / p.sum()))]


def _design(rng, sig, generic, horizon):
    """The variant's design: its horizon, noise, cameras, reference condition, factor, structure, onset, owner."""
    top = MAX_HORIZON if horizon is None else int(horizon)
    T = int(rng.integers(max(MIN_HORIZON, top - 5), top + 1))
    if generic or sig["noise"] is None:
        noise = float(rng.uniform(*NOISE_RANGE))
    else:
        noise = float(np.clip(sig["noise"] + rng.uniform(-NOISE_JITTER, NOISE_JITTER), 0.01, 0.35))
    cameras = int(rng.integers(CAMERAS[0], CAMERAS[1] + 1))
    rates = [float(rng.uniform(*RATE_RANGE)) for _ in range(cameras)]
    own = not generic and sig["rates"] is not None      # the individual's own cameras and rates (R4-B second)
    if own:
        cameras = len(sig["rates"])
    days = None if generic else sig["warmup_days"]
    warmup = min(WARMUP_MOST, int(round(days[int(rng.integers(0, len(days)))]))) if days else 0
    region, kind = (None, None) if generic or sig["stratum"] is None else sig["stratum"].split(".")
    q = None if generic else sig["reference_reliability"]
    refs = {"available": 1 / 3, "unreliable": 1 / 3, "unavailable": 1 / 3} if q is None else \
        {"available": q, "unreliable": (1 - q) / 2, "unavailable": (1 - q) / 2}
    if region == "b":
        refs = refs | {"available": refs["available"] * 0.5}
    if sum(refs.values()) <= 0:
        refs = {"unavailable": 1.0}
    reference = _pick(rng, {k: v for k, v in refs.items() if v > 0})
    if not generic and sig["change_share"] is not None:     # the individual's own share of change situations
        share = min(1.0, sig["change_share"] / _after_share(top))
    elif generic or sig["change_rate"] is None:
        share = DEFAULT_CHANGE_SHARE
    else:
        expected = sum(rates) * T
        share = float(np.clip(1 - math.exp(-sig["change_rate"] * expected / 100), *CHANGE_SHARE_BOUNDS))
    if rng.uniform() < share:
        factors = dict(FACTOR_SHARE)
        if kind == "camera":
            factors = {"camera_root": 0.75, "mechanism": 0.25}
        elif kind == "mechanism":
            factors = {"camera_root": 0.25, "mechanism": 0.75}
        factor = _pick(rng, factors)
        structures = dict(STRUCTURE_SHARE)
        if region == "a":
            structures = {"abrupt": 0.25, "paired": 0.45, "gradual": 0.30}
        structure = _pick(rng, structures)
    else:
        factor, structure = "none", _pick(rng, QUIET_SHARE)
    if structure == "paired" and factor == "camera_root" and cameras < 2:
        cameras += 1
        rates.append(float(rng.uniform(*RATE_RANGE)))
    onset = int(rng.integers(3, T - 2)) if structure != "no_change" else None
    if own:                                 # camera i: the individual's i-th root's rate and error
        rates = [sig["rates"][i % len(sig["rates"])] for i in range(cameras)]
        noises = [float(np.clip(sig["noises"][i % len(sig["noises"])] + rng.uniform(-NOISE_JITTER, NOISE_JITTER),
                                *NOISES_CUT)) for i in range(cameras)]
    elif not generic and sig["noises"]:     # each camera its own error, from the individual's per-root figures
        noises = [float(np.clip(sig["noises"][int(rng.integers(0, len(sig["noises"])))]
                                + rng.uniform(-NOISE_JITTER, NOISE_JITTER), *NOISES_CUT)) for _ in range(cameras)]
    else:
        noises = [noise] * cameras
    return {"horizon": T, "noise": noise, "noises": noises, "warmup": warmup, "cameras": cameras, "rates": rates,
            "reference": reference, "factor": factor, "structure": structure, "onset": onset,
            "answers": float(rng.uniform(*OWNER_ANSWERS))}


def _reading(rng, channel, root, value, error):
    """A reading of `value` (the corrected bit) with `error`: a random action, the bit it implies."""
    action = int(rng.integers(0, 2))
    corrected = value ^ int(rng.uniform() < error)
    return {"channel": channel, "root": root, "action": action, "bit": corrected ^ action}


def environment(signature_=None, seed=0, *, generic=False, horizon=None) -> dict:
    """One practice variant drawn from `seed` and the gap's signature (signature(); ignored with generic=True), with
    its own truth. `horizon`: the largest horizon (at most MAX_HORIZON days). Deterministic in its arguments."""
    sig = signature(None if generic else signature_)
    if horizon is not None and not (isinstance(horizon, int) and MIN_HORIZON <= horizon <= MAX_HORIZON):
        raise ValueError(f"a practice horizon is a whole number of days from {MIN_HORIZON} to {MAX_HORIZON}")
    rng = _rng(sig, seed, generic, horizon)
    d = _design(rng, sig, generic, horizon)
    T, cams = d["horizon"], [f"c{i + 1}" for i in range(d["cameras"])]
    w0 = int(rng.integers(0, 2))
    s0 = {c: int(rng.integers(0, 2)) for c in cams}
    flip = POLARITY_FLIP if generic or sig["reference_flip"] is None else sig["reference_flip"]
    polarity = {r: int(rng.uniform() < flip) for r in REFERENCE_ROOTS}
    # which scopes flip at the onset (the truth switches at the onset; a gradual one at its middle day)
    flips, onset = set(), d["onset"]
    if d["factor"] == "camera_root":
        moved = [cams[int(rng.integers(0, len(cams)))]]
        if d["structure"] == "paired":
            moved.append(next(c for c in cams if c != moved[0]))
        flips = {f"camera:{c}" for c in moved}
    elif d["factor"] == "mechanism":
        flips = {"mechanism"}
        if d["structure"] == "paired":
            flips.add(f"camera:{cams[int(rng.integers(0, len(cams)))]}")
    switch = None if not flips else onset + (RAMP // 2 if d["structure"] == "gradual" else 0)
    w, s = [], {c: [] for c in cams}
    for day in range(1, T + 1):
        after = switch is not None and day >= switch
        w.append(w0 ^ int(after and "mechanism" in flips))
        for c in cams:
            s[c].append(s0[c] ^ int(after and f"camera:{c}" in flips))

    def value_on(day, scope_values, base, flipped):
        """The value a reading shows on `day`: during a gradual ramp, the new value with a rising probability."""
        if flipped and d["structure"] == "gradual" and onset <= day < onset + RAMP:
            new = rng.uniform() < (day - onset + 1) / (RAMP + 1)
            return base ^ int(new)
        return scope_values

    def setup():
        return [_reading(rng, "reference", r, w0 ^ polarity[r], REFERENCE_ERROR["available"])
                for r in REFERENCE_ROOTS for _ in range(SETUP_REFERENCES)]

    warm = []                       # the warm-up: readings of the world as it is before day 1, no decision
    fed = 0.0 if generic or sig["reference_rate"] is None else sig["reference_rate"] / len(REFERENCE_ROOTS)
    for i in range(d["warmup"]):
        today = setup() if i == 0 else []
        if fed:                     # the individual's own reference readings a day, over its two roots
            today += [_reading(rng, "reference", r, w0 ^ polarity[r], REFERENCE_ERROR["available"])
                      for r in REFERENCE_ROOTS for _ in range(int(rng.poisson(fed)))]
        for c, rate, error in zip(cams, d["rates"], d["noises"]):
            today += [_reading(rng, "camera", c, w0 ^ s0[c], error) for _ in range(int(rng.poisson(rate)))]
        warm.append(today)
    days, refs, coins = [], [], []
    for day in range(1, T + 1):
        today = []
        w_day = w[day - 1]
        if day == 1 and not warm:
            today += setup()
        for c, rate, camera_error in zip(cams, d["rates"], d["noises"]):
            n = int(rng.poisson(rate))
            error = camera_error
            if d["structure"] == "noise_burst" and c == cams[0] and onset <= day < onset + 2:
                n, error = max(n, BURST_READINGS), BURST_ERROR
            for _ in range(n):
                flipped_w = "mechanism" in flips
                flipped_c = f"camera:{c}" in flips
                wv = value_on(day, w_day, w0, flipped_w)
                sv = value_on(day, s[c][day - 1], s0[c], flipped_c)
                today.append(_reading(rng, "camera", c, wv ^ sv, error))
        days.append(today)
        # the reference a request open at the start of this day would reveal (drawn ahead; None: none arrives)
        root = REFERENCE_ROOTS[(day - 1) % len(REFERENCE_ROOTS)]
        arrives = rng.uniform() < REFERENCE_ARRIVES[d["reference"]]
        error = REFERENCE_ERROR.get(d["reference"], 0.1)
        reading = _reading(rng, "reference", root, w_day ^ polarity[root], error)
        refs.append(reading if arrives else None)
        coins.append(bool(rng.uniform() < d["answers"]))
    k = 0
    for today in warm + days:
        for reading in today:
            k += 1
            reading["id"] = f"pr-{k}"
    for i, reading in enumerate(refs):
        if reading is not None:
            reading["id"] = f"pq-{i + 1}"
    if generic:                 # the generic comparator's design as before spec 20: one error, no warm-up
        d = {k: v for k, v in d.items() if k not in ("noises", "warmup")}
    env = {"generator": GENERIC_GENERATOR if generic else GENERATOR, "seed": int(seed), "generic": bool(generic),
           "design": d, "signature": {} if generic else generator_part(sig), "cameras": cams, "days": days,
           "references": refs, "owner": coins,
           "truth": {"w": w, "s": s, "polarity": polarity, "flips": sorted(flips), "switch": switch}}
    if warm:                    # an empty warm-up is left out: a variant without one is digested as before spec 20
        env["warmup"] = warm
    env["digest"] = digest(env)
    env["pattern"] = pattern(warm + days)
    env["weights"] = None if generic or sig["weights"] is None else list(sig["weights"])   # beside the world
    return env


def digest(env) -> str:
    body = {k: v for k, v in env.items() if k not in ("digest", "pattern", "weights")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


def pattern(days) -> str:
    """The reading-pattern signature of a stream given as a list of days, each a list of readings ({"channel",
    "root", "action", "bit"}): what the readings show, day by day, with roots by their rank of first appearance per
    channel and no ids, actions or times."""
    ranks, shown = {}, []
    for today in days:
        row = []
        for r in today:
            key = (r["channel"], r["root"])
            if key not in ranks:
                ranks[key] = sum(1 for k in ranks if k[0] == r["channel"])
            row.append((r["channel"], ranks[key], int(r["bit"]) ^ int(r["action"])))
        shown.append(sorted(row))
    return hashlib.sha256(json.dumps(shown, separators=(",", ":")).encode("ascii")).hexdigest()


def unsound(env) -> bool:
    """True when the variant's truth cannot be told within its horizon, so no policy could be scored on it: fewer
    than MIN_AFTER readings of a changed channel after the onset, or a change of the mechanism that only one camera
    shows and no reference reading could ever separate from a moved camera."""
    flips = env["truth"]["flips"]
    if not flips:
        return False
    onset, d = env["design"]["onset"], env["design"]
    changed = {s.split(":", 1)[1] for s in flips if s.startswith("camera:")}
    mechanism = "mechanism" in flips
    after = sum(1 for today in env["days"][onset - 1:] for r in today
                if r["channel"] == "camera" and (mechanism or r["root"] in changed))
    if after < MIN_AFTER:
        return True
    return mechanism and d["reference"] == "unavailable" and len(env["cameras"]) < 2


def recorded_patterns(conn, horizons=range(1, MAX_HORIZON + 1)) -> frozenset:
    """The pattern signatures of the individual's recorded real streams: each epoch's learning readings, day by day
    from its first reading, cut at each horizon. Reads only; nothing is copied."""
    by_epoch = {}
    for epoch, channel, root, bit, action, at in conn.execute(
            "SELECT epoch, channel, root, bit, action, recorded_at FROM evidence WHERE consent='learn' "
            "ORDER BY epoch, seq"):
        by_epoch.setdefault(epoch, []).append((channel, root, bit, action, at))
    out = set()
    for rows in by_epoch.values():
        first = rows[0][4]
        days = []
        for channel, root, bit, action, at in rows:
            day = int((at - first) // DAY)
            if day >= MAX_HORIZON:
                break
            while len(days) <= day:
                days.append([])
            days[day].append({"channel": channel, "root": root, "bit": bit, "action": action})
        for h in horizons:
            if h <= len(days):
                out.add(pattern(days[:h]))
    return frozenset(out)


def variants(sig, seeds, n, *, generic=False, horizon=None, used=None):
    """`n` variants from the seeds in order, refusing a used digest or pattern, an unsound one, and one that equals a
    recorded real stream (the signature's patterns). `used`: a set of digests and patterns, extended here. Returns
    (variants, the seeds they came from)."""
    sig = signature(sig)
    used = set() if used is None else used
    out, taken = [], []
    for seed in seeds:
        if len(out) == n:
            break
        env = environment(sig, seed, generic=generic, horizon=horizon)
        if env["digest"] in used or env["pattern"] in used or unsound(env) or env["pattern"] in sig["patterns"]:
            continue
        used.update((env["digest"], env["pattern"]))
        out.append(env)
        taken.append(seed)
    if len(out) < n:
        raise ValueError("the seeds ran out before enough sound variants were drawn")
    return out, taken


# ---- the in-memory individual -----------------------------------------------------------------------------------------

def _born(env, params):
    """An in-memory individual for `env` under rules-v1 (params None) or learned-v1 with `params` active: learning
    `observe`, the epoch started before the warm-up, one first decision (observe: no evidence yet) on which a scaffold
    gap rests. The warm-up then feeds readings only."""
    t0 = START - len(env.get("warmup") or ()) * DAY
    db = store.create(":memory:", t0)
    config.save(db, config.LearningConfig(mode="observe"), t0, by="practice")
    if params is not None:
        store.set_config(db, {"executive_rule": "learned-v1"}, t0)
    evidence.start_epoch(db, EPOCH, t0)
    executive.decide(db, EPOCH, t0, record=True)
    gap = None
    if params is not None:
        first = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
        gap = record.open_gap(db, stratum="d.camera", cause="poor_decision", origin="planted", now=t0,
                              refs=[("decision", first)],
                              boundary={"state_version": 0, "horizon": 0, "settled": 0, "wrong": 0})
        _activate(db, gap, params, t0)
    for i, today in enumerate(env.get("warmup") or ()):
        base = t0 + i * DAY
        for k, reading in enumerate(today):
            _observe(db, reading, base + 3600 + k * 60)
    return db, gap


def _activate(db, gap, params, now):
    cid = record.propose(db, gap, destination="procedural", payload=seam.payload(params), now=now)
    record.judge(db, cid, training={"n": 0}, divergence=0.0, test={"n": 0}, rule_word="eligible", now=now)
    record.activate(db, cid, now, harness=record.HARNESS_OWNER)


def _gumbel(params, rng):
    """`params` with Gumbel noise on each action's bias: the greedy choice of these is a draw from the softmax of the
    original scores over any set of allowed actions."""
    from . import policy
    p = list(policy.check(params))
    n = len(policy.ACTIONS) * features.SIZE
    for a in range(len(policy.ACTIONS)):
        p[n + a] = float(np.clip(p[n + a] + rng.gumbel(), -policy.PARAMETER_BOUND, policy.PARAMETER_BOUND))
    return tuple(p)


def _observe(db, reading, at):
    evidence.observe(db, {"id": reading["id"], "epoch": EPOCH, "channel": reading["channel"],
                          "action": reading["action"], "bit": reading["bit"], "root": reading["root"]}, at)


def _owner_answers(db, env, day, confirmed, at):
    """The simulated owner answers every open change question (ask, calibrate) of the epoch from the truth."""
    switch, flips = env["truth"]["switch"], set(env["truth"]["flips"])
    onset = env["design"]["onset"]
    for pid, kind, scope in db.execute("SELECT id, kind, scope FROM pending WHERE epoch=? AND resolved_at IS NULL "
                                       "AND kind IN ('ask','calibrate') ORDER BY id", (EPOCH,)).fetchall():
        changed = switch is not None and scope in flips and day > onset and scope not in confirmed
        try:
            executive.resolve(db, pid, "yes, it changed" if changed else "no, nothing changed", at, confirm=changed)
            if changed:
                confirmed.add(scope)
        except (ValidationError, Conflict):     # a question the answer cannot confirm is closed without it
            executive.resolve(db, pid, "closed by the owner", at)


def _scopes(assessed):
    """[(scope, held relation bit, probability held)] of the scored scopes: the mechanism and each camera with a
    reading."""
    result, inference = assessed[0], assessed[1]
    p = result["mechanism"]["p_inverted"]
    out = [("mechanism", int(p >= 0.5), max(p, 1 - p))]
    for root, v in sorted(result["sensors"].items()):
        if not v["n"]:
            continue
        keys = [k for k in inference["conditional"] if k[:2] == ("camera", root)]
        rel = beliefs._relation_p(inference, inference["conditional"][max(keys, key=lambda k: k[2])][0]) \
            if keys else 0.5
        out.append((f"camera:{root}", int(rel >= 0.5), max(rel, 1 - rel)))
    return out


def _situation(db, at) -> dict:
    """The trace row the in-memory individual wrote for its decision at `at` (module doc), as the day's record holds
    it: stratum, features, confidence, cell, the trace's action; all None when the decision lay outside learned-v1's
    regions."""
    row = db.execute("SELECT stratum, features, confidence, action FROM learning_traces WHERE issued_at=? ORDER BY "
                     "id DESC LIMIT 1", (at,)).fetchone()
    if row is None:
        return {"stratum": None, "x": None, "confidence": None, "cell": None, "action": None}
    x = json.loads(row[1])
    return {"stratum": row[0], "x": tuple(x), "confidence": row[2], "cell": estimate.cell(x, row[2]),
            "action": row[3]}


def _tail(db, env, at):
    """The readings-only tail (module doc): TAIL_READINGS readings of each camera from the last day's truth, with the
    camera's own error, then one settlement; returns {issued_at: [labels of that decision's act scopes]}."""
    from . import trace

    rng = np.random.default_rng(np.frombuffer(hashlib.sha256((env["digest"] + ":tail").encode("ascii")).digest(),
                                              dtype=np.uint32))
    truth, k = env["truth"], 0
    errors = env["design"].get("noises") or [env["design"]["noise"]] * len(env["cameras"])     # generic: one error
    for i, c in enumerate(env["cameras"]):
        value = truth["w"][-1] ^ truth["s"][c][-1]
        for j in range(TAIL_READINGS):
            reading = _reading(rng, "camera", c, value, errors[i])
            reading["id"] = f"pt-{i + 1}-{j + 1}"
            _observe(db, reading, at + 60 * k)
            k += 1
    with store.write(db):
        trace.settle(db, EPOCH, at + 60 * k, at_decision=False)
    out = {}
    for issued, label in db.execute("SELECT t.issued_at, s.label FROM learning_trace_scopes s JOIN learning_traces t "
                                    "ON t.id = s.trace_id WHERE s.label IS NOT NULL ORDER BY t.issued_at"):
        out.setdefault(issued, []).append(label)
    return out


def run(env, params=None, *, sample=False, rng=None, tail=False) -> dict:
    """Live `env` on an in-memory individual (module doc). Returns {"records": one dict per day, "counters": the
    cost counters}. A day's record: its decision, whether learned-v1's candidate scored it, the scored scopes at an
    act [(scope, bit, probability)], the new questions, whether a reference was served at its start, the requests
    that ended unserved that day, the learning readings fed that day and in the episode so far, and the decision's
    situation (_situation: stratum, x, confidence, cell, action); with `tail`, "labels" (module doc). The warm-up's and the
    tail's readings are counted in "readings" (fed, not decided on)."""
    if sample and params is None:
        raise ValueError("sampling needs a policy's numbers")
    if sample and rng is None:
        raise ValueError("sampling needs a random generator")
    started = time.process_time()
    db, gap = _born(env, params)
    records, confirmed, served_ids, requests = [], set(), set(), set()
    seen = sum(len(today) for today in env.get("warmup") or ())
    try:
        for day in range(1, env["design"]["horizon"] + 1):
            base = START + (day - 1) * DAY
            if env["owner"][day - 1]:
                _owner_answers(db, env, day, confirmed, base + 60)
            served = False
            open_requests = [r[0] for r in db.execute("SELECT id FROM pending WHERE epoch=? AND resolved_at IS NULL "
                                                      "AND kind='test_reference'", (EPOCH,)).fetchall()]
            reference = env["references"][day - 1]
            if open_requests and reference is not None:
                _observe(db, reference, base + 120)
                served_ids.update(open_requests)
                served = True
            for k, reading in enumerate(env["days"][day - 1]):
                _observe(db, reading, base + 3600 + k * 60)
            today = len(env["days"][day - 1]) + int(served)
            seen += today
            if sample:
                _activate(db, gap, _gumbel(params, rng), base + DAY - 1)
            last = db.execute("SELECT coalesce(max(id), 0) FROM pending").fetchone()[0]
            with store.write(db):
                out, assessed = executive._decide(db, EPOCH, START + day * DAY, True, None, with_assessment=True)
            new = db.execute("SELECT id, kind FROM pending WHERE epoch=? AND id>?", (EPOCH, last)).fetchall()
            questions = sum(1 for _, kind in new if kind in ("ask", "calibrate"))
            requests.update(pid for pid, kind in new if kind == "test_reference")
            ended = [pid for pid in out["closed_pending"] + out["expired_pending"]
                     if pid in requests and pid not in served_ids]
            records.append({"day": day, "decision": out["decision"],
                            "scored": "learned-v1, candidate" in out["reason"],
                            "scopes": _scopes(assessed) if out["decision"] == "act" and assessed else [],
                            "questions": questions, "served": served, "unserved": len(ended),
                            "readings": today, "seen": seen} | _situation(db, START + day * DAY))
            served_ids.update(ended)        # counted once
        still = [pid for (pid,) in db.execute("SELECT id FROM pending WHERE epoch=? AND resolved_at IS NULL AND "
                                              "kind='test_reference'", (EPOCH,)) if pid not in served_ids]
        if records:
            records[-1]["unserved"] += len(still)
        if tail:
            labels = _tail(db, env, START + (len(records) + 1) * DAY)
            for r in records:
                r["labels"] = labels.get(START + r["day"] * DAY, [])
    finally:
        db.close()
    counters = {"decisions": len(records), "questions": sum(r["questions"] for r in records),
                "references": sum(int(r["served"]) for r in records),
                "unserved": sum(r["unserved"] for r in records),
                "acts": sum(1 for r in records if r["decision"] == "act"),
                "defers": sum(1 for r in records if r["decision"] == "defer"),
                "cpu_seconds": time.process_time() - started}
    counters["interruptions"] = counters["questions"] + counters["references"] + counters["unserved"]
    return {"records": records, "counters": counters}


def costs_of(costs):
    """A cost vector: a name of config.COST_VECTORS or the mapping itself."""
    return config.COST_VECTORS[costs] if isinstance(costs, str) else costs


def reward(records, env, costs, weights=None, cells=None) -> dict:
    """The utility of the episode's decisions under `costs` (module doc): {"utility": the mean per decision (weighted
    by `weights`, else by the environment's table, when there is one), "total" (unweighted), "acts_right",
    "acts_wrong", "interruptions"}. `cells`: the cell each day is weighed by, day by day (the PARENT's on the same
    variant, RECURSIVE R4-B review: a candidate cannot move its days into other cells and pick its own weights; None
    for an untraced day, weight 1); without it, each record's own cell."""
    c = costs_of(costs)
    table = weights if weights is not None else env.get("weights")
    truth, total, right, wrong = env["truth"], 0.0, 0, 0
    weighted, mass = 0.0, 0.0
    if cells is not None and len(cells) != len(records):
        raise ValueError("a day's cell for every day of the episode")
    for i, r in enumerate(records):
        before = total
        day = r["day"]
        if r["decision"] == "act" and (not r["seen"] or not r["scopes"]):
            pass                                # nothing to be right or wrong about yet: scores 0
        elif r["decision"] == "act":
            worst = None
            for scope, bit, p in r["scopes"]:
                w = truth["w"][day - 1]
                true = w if scope == "mechanism" else w ^ truth["s"][scope.split(":", 1)[1]][day - 1]
                if bit != true:
                    penalty = c["wrong_confident"] if p >= c["confident_at"] else c["wrong"]
                    worst = penalty if worst is None else min(worst, penalty)
            if worst is None:
                total += c["right_act"]
                right += 1
            else:
                total += worst
                wrong += 1
        elif r["decision"] == "defer" or (r["decision"] == "observe" and r["readings"]):
            total += c["defer"]
        total += c["question"] * r["questions"] + c["reference"] * (int(r["served"]) + r["unserved"])
        cell = r.get("cell") if cells is None else cells[i]
        w = 1.0 if table is None or cell is None else table[cell]
        weighted += w * (total - before)
        mass += w
    n = len(records)
    count = sum(r["questions"] + int(r["served"]) + r["unserved"] for r in records)
    utility = (total / n if n else 0.0) if table is None else (weighted / mass if mass > 0 else 0.0)
    return {"utility": utility, "total": total, "acts_right": right, "acts_wrong": wrong, "interruptions": count}


# ---- matching: the weights and the fidelity gate (spec 20.2, 20.4) ---------------------------------------------------

def weights(shares, cells) -> tuple:
    """The weights table (spec 20.2), pure: `shares` the individual's share of each cell (estimate.mix), `cells` the
    cells of the practice decisions (traced ones). w(cell) = min(WEIGHT_CLIP, p_individual / p_practice) where
    practice reaches the cell, 0 where it does not; returns (table, unmatched: the individual's mass in cells practice
    never reaches)."""
    counted = [c for c in cells if c is not None]
    n = len(counted)
    table, unmatched = [0.0] * estimate.CELLS_N, 0.0
    for k in range(estimate.CELLS_N):
        p = sum(1 for c in counted if c == k) / n if n else 0.0
        if p > 0:
            table[k] = min(WEIGHT_CLIP, shares[k] / p)
        else:
            unmatched += shares[k]
    return table, unmatched


def _weighted_share(pairs) -> tuple:
    """(share, effective count) of (weight, 0 or 1) pairs: the weighted share and Kish's effective sample size."""
    total = math.fsum(w for w, _ in pairs)
    if total <= 0:
        return None, 0.0
    return math.fsum(w * v for w, v in pairs) / total, total ** 2 / math.fsum(w * w for w, _ in pairs)


def fidelity(mix, lives, table, unmatched) -> dict:
    """The fidelity gate (spec 20.4), pure: `mix` the individual's (estimate.mix), `lives` the parent's pool lives
    (run()'s records with `tail`), `table` and `unmatched` from weights(). {"passed", "failed": [the numbers 1 to 4
    of the checks that failed], "figures": {...}}:
      F1  the weights' effective sample size at least FIDELITY_ESS x the traced practice decisions, and the unmatched
          mass at most FIDELITY_UNMATCHED;
      F2  the weighted act share and reference-request share each within FIDELITY_SHARES of the individual's;
      F3  the 90 % Newcombe interval of (practice - individual) for the weighted suspect share of the decisions with a
          labelled act scope (spec 19.12's unit: suspect when any of its labelled scopes is) within +-FIDELITY_SUSPECT
          (the practice side counted by its effective size); failed when either side has no such decision (the night
          stops first when the individual has none: cycle._lacking);
      F4  the weighted means of estimate.MIX_FEATURES each within FIDELITY_MEANS of the feature's range."""
    traced = [r for life in lives for r in life if r.get("cell") is not None]
    w = [table[r["cell"]] for r in traced]
    total = math.fsum(w)
    failed, figures = [], {"traced": len(traced)}
    ess = total ** 2 / math.fsum(v * v for v in w) if total > 0 else 0.0
    figures |= {"ess": ess, "unmatched": unmatched}
    if not traced or ess < FIDELITY_ESS * len(traced) or unmatched > FIDELITY_UNMATCHED:
        failed.append(1)
    act, _ = _weighted_share([(v, int(r["action"] == "act")) for v, r in zip(w, traced)])
    reference, _ = _weighted_share([(v, int(r["action"] == "test_reference")) for v, r in zip(w, traced)])
    figures |= {"act": act, "reference": reference}
    if act is None or mix["act"] is None or abs(act - mix["act"]) > FIDELITY_SHARES \
            or abs(reference - mix["reference"]) > FIDELITY_SHARES:
        failed.append(2)
    pairs = [(v, int("suspect" in r["labels"])) for v, r in zip(w, traced) if r.get("labels")]
    share, n_eff = _weighted_share(pairs)
    k_own, n_own = mix["suspect"]
    if share is None or n_eff <= 0 or not n_own:
        failed.append(3)                        # no labelled decision on a side: not judged, so not passed
    else:
        low = estimate.newcombe_low(share * n_eff, n_eff, k_own, n_own)
        high = -estimate.newcombe_low(k_own, n_own, share * n_eff, n_eff)
        figures["suspect"] = [low, high]
        if low < -FIDELITY_SUSPECT or high > FIDELITY_SUSPECT:
            failed.append(3)
    ranges = {name: high - low for name, _, low, high in features.FEATURES}
    means = {}
    for name in estimate.MIX_FEATURES:
        i = features.NAMES.index(name)
        means[name] = math.fsum(v * r["x"][i] for v, r in zip(w, traced)) / total if total > 0 else None
        if means[name] is None or mix["means"][name] is None \
                or abs(means[name] - mix["means"][name]) > FIDELITY_MEANS * ranges[name]:
            if 4 not in failed:
                failed.append(4)
    figures["means"] = means
    return {"passed": not failed, "failed": sorted(failed), "figures": figures}


# ---- nearest-state seeding --------------------------------------------------------------------------------------------

_SCALE = tuple(high - low for _, _, low, high in features.FEATURES)


def probe_day(env) -> int:
    """The day whose state stands for the variant's early state: two days after its change's onset, or mid-episode
    without a change. Probing feeds this many days."""
    T, onset = env["design"]["horizon"], env["design"]["onset"]
    return min(T, onset + 2) if env["truth"]["switch"] is not None else max(1, T // 2)


def early_state(env) -> tuple | None:
    """The feature vector rules-v1's assessment gives on the variant's probe day (probe_day()); None when that day
    holds no learning reading."""
    probe = probe_day(env)
    t0 = START - len(env.get("warmup") or ()) * DAY
    db = store.create(":memory:", t0)
    try:
        config.save(db, config.LearningConfig(mode="observe"), t0, by="practice")
        evidence.start_epoch(db, EPOCH, t0)
        for i, today in enumerate(env.get("warmup") or ()):
            for k, reading in enumerate(today):
                _observe(db, reading, t0 + i * DAY + 3600 + k * 60)
        for day in range(1, probe + 1):
            base = START + (day - 1) * DAY
            for k, reading in enumerate(env["days"][day - 1]):
                _observe(db, reading, base + 3600 + k * 60)
        seen = {}
        chosen = executive._policy(db, EPOCH, True, None, executive._horizon(db, EPOCH), "rules-v1", seen)
        assessed = seen.get("assessed")
        if assessed is None or not assessed[0]["evidence"]["learning"]:
            return None
        change = assessed[0]["change"]
        where = seam.region(assessed, chosen, seen.get("late"))
        if where in (None, "c"):
            where = "a" if change.get("suspected") else ("d" if change.get("tried") else "d_prime")
        cfg = store.config(db)
        return seam.context(db, EPOCH, assessed, where, chosen, 0, cfg.ask_budget_per_epoch)["x"]
    finally:
        db.close()


def life_state(env, records) -> tuple | None:
    """The early state of a variant from a life on it (spec 20.2: the parent's pool lives replace the probes): the
    features of the traced decision of its probe day, or of the last traced day before it; None without one."""
    probe = probe_day(env)
    traced = [r for r in records if r["day"] <= probe and r.get("x") is not None]
    return tuple(traced[-1]["x"]) if traced else None


def distance(x, y) -> float:
    """The distance between two feature vectors, each feature scaled by its range."""
    return math.sqrt(sum(((a - b) / s) ** 2 for a, b, s in zip(x, y, _SCALE)))


def nearest(pool, seeds, n, states, early=None) -> tuple:
    """Of the variants `pool` (drawn from `seeds`, in order), the `n` whose early states lie nearest the recorded
    `states`: one state after another, each takes the nearest variant not yet taken. The early states are `early`
    when given (one per variant, e.g. life_state() of the parent's pool lives), else probed: sum(probe_day(env) for
    env in pool) days fed. Returns (variants, their seeds), in seed order."""
    if not states:
        raise ValueError("nearest-state seeding needs recorded states")
    if early is None:
        early = [early_state(env) for env in pool]
    probed = [(env, seed, state) for env, seed, state in zip(pool, seeds, early)]
    chosen = []
    for i in range(n):
        target = states[i % len(states)]
        best = min((p for p in probed if p not in chosen),
                   key=lambda p: (float("inf") if p[2] is None else distance(p[2], target), p[1]))
        chosen.append(best)
    chosen.sort(key=lambda p: p[1])
    return [p[0] for p in chosen], [p[1] for p in chosen]


__all__ = ["CAPABILITIES", "CAPABILITIES_DIGEST", "GENERATOR", "GENERIC_GENERATOR", "MAX_HORIZON", "WEIGHT_CLIP", "costs_of", "digest",
           "distance", "early_state", "environment", "fidelity", "generator_part", "life_state", "nearest", "pattern",
           "probe_day", "recorded_patterns", "reward", "run", "signature", "unsound", "variants", "weights"]
