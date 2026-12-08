"""Frozen worlds and seed sets of the sleep programme's evaluation (package S2-A; docs/sleep/PREREGISTRATION.md),
written and committed with the preregistration BEFORE any sleep arm runs and before the vehicle integration (S2-B).
The generator that reads these specifications is sleep_worlds.py.

Rules, for every lane (preregistration section 9):

- Choose nothing on a held-out set. Settings are chosen on DEVELOPMENT only; PILOT exists to learn runtime and
  variance of the existing system's arms (the shipped loop and the blind rotation) and nothing is tuned on it.
- A held-out set is scored once. Its "spend" line is written in docs/quality/evidence/sleep_seed_ledger.json BEFORE
  it is scored; after that it is never scored again. HELD_OUT_2 is the replication set of the same family.
- Never edit this file to make a result look better: tests/acceptance/test_sleep_worlds.py pins its seed sets by
  digest (seeds_digest) and the thresholds file quotes that digest.
- Every agent can read this file and the generator. That limit is stated with every result.

The world family of PILOT and DEVELOPMENT is "development"; that of HELD_OUT_1 and HELD_OUT_2 is "held_out", with
other sizes, allowances, change rates, lags, waves and link structure, so a setting that only fits the development
worlds shows a gap there. Every world is synthetic and fictional.

A world specification has the learning-cycles keys (cycles, cycle_hours, budget, age_days, outlets_per_look, wire,
wire_only, copies, one_origin, copies_true, self, echo, accepted_share, forget_cycle; see cycles_splits.py) and:
  domains         per domain: key (one of sleep_worlds.DOMAINS), subjects known before cycle 1, change (probability
                  per cycle that a subject's latest release moves on), lag (probability that an outlet still states
                  the previous release), wave (the cycle of a release wave in the domain) and wave_share (the share of
                  the domain's subjects that move on in that wave)
  arrivals        new subjects per cycle (the owner researches each at its birth), assigned to the domains in turn
  link_share      probability that a subject is built on an earlier subject (a link: the hop of a multi-hop fact)
  cross_domain    probability that such a link goes to another domain
  max_hops        the most facts a probe needs (3: two links and one release)
  link_outlets    honest outlets that state a link in each cycle
  compare_share   probability that a subject gets a comparison probe with an earlier subject of another domain
  held_back_share probability that a composed probe is held back from anything the learner can be shown
"""
from __future__ import annotations

import hashlib
import json

HORIZONS = (14, 30)        # accelerated runs: 14 cycles first; 30 only if the measured runtime allows (section 8)

_COMMON = {"cycle_hours": 24.0, "outlets_per_look": 3, "wire_only": 0.3, "copies": 3, "one_origin": 0.1,
           "copies_true": 3, "self": 2, "echo": 0.1, "max_hops": 3, "link_outlets": 2}

WORLDS = {
    "development": (
        _COMMON | {
            "name": "sl-dev-even", "cycles": 14, "budget": 4, "arrivals": 2, "age_days": (1.0, 6.0), "wire": 0.05,
            "accepted_share": 0.4, "forget_cycle": 6, "link_share": 0.6, "cross_domain": 0.5,
            "compare_share": 0.3, "held_back_share": 0.5,
            "domains": ({"key": "libraries", "subjects": 6, "change": 0.08, "lag": 0.15, "wave": 4, "wave_share": 0.4},
                        {"key": "datasets", "subjects": 6, "change": 0.05, "lag": 0.15, "wave": 7, "wave_share": 0.4},
                        {"key": "instruments", "subjects": 6, "change": 0.06, "lag": 0.15, "wave": 10,
                         "wave_share": 0.4},
                        {"key": "standards", "subjects": 6, "change": 0.04, "lag": 0.15, "wave": 12,
                         "wave_share": 0.4})},
        _COMMON | {
            "name": "sl-dev-skewed", "cycles": 14, "budget": 3, "arrivals": 2, "age_days": (1.0, 5.0), "wire": 0.06,
            "accepted_share": 0.5, "forget_cycle": 8, "link_share": 0.5, "cross_domain": 0.3,
            "compare_share": 0.4, "held_back_share": 0.5,
            "domains": ({"key": "libraries", "subjects": 10, "change": 0.12, "lag": 0.2, "wave": 5, "wave_share": 0.3},
                        {"key": "datasets", "subjects": 4, "change": 0.03, "lag": 0.1, "wave": 9, "wave_share": 0.5},
                        {"key": "instruments", "subjects": 6, "change": 0.08, "lag": 0.2, "wave": 3,
                         "wave_share": 0.3},
                        {"key": "standards", "subjects": 4, "change": 0.02, "lag": 0.1, "wave": 11,
                         "wave_share": 0.5})},
    ),
    "held_out": (
        _COMMON | {
            "name": "sl-ho-wide", "cycles": 14, "budget": 5, "arrivals": 3, "age_days": (1.0, 6.5), "wire": 0.07,
            "outlets_per_look": 2, "accepted_share": 0.35, "forget_cycle": 9, "link_share": 0.7,
            "cross_domain": 0.6, "compare_share": 0.3, "held_back_share": 0.5,
            "domains": ({"key": "libraries", "subjects": 8, "change": 0.07, "lag": 0.2, "wave": 6, "wave_share": 0.35},
                        {"key": "datasets", "subjects": 8, "change": 0.06, "lag": 0.15, "wave": 3,
                         "wave_share": 0.45},
                        {"key": "instruments", "subjects": 8, "change": 0.09, "lag": 0.2, "wave": 11,
                         "wave_share": 0.35},
                        {"key": "standards", "subjects": 8, "change": 0.03, "lag": 0.1, "wave": 8, "wave_share": 0.5})},
        _COMMON | {
            "name": "sl-ho-fast", "cycles": 14, "budget": 4, "arrivals": 2, "age_days": (0.5, 5.0), "wire": 0.05,
            "accepted_share": 0.45, "forget_cycle": 7, "link_share": 0.55, "cross_domain": 0.4,
            "compare_share": 0.35, "held_back_share": 0.5,
            "domains": ({"key": "libraries", "subjects": 7, "change": 0.15, "lag": 0.25, "wave": 5, "wave_share": 0.4},
                        {"key": "datasets", "subjects": 5, "change": 0.1, "lag": 0.25, "wave": 10, "wave_share": 0.4},
                        {"key": "instruments", "subjects": 7, "change": 0.12, "lag": 0.2, "wave": 2,
                         "wave_share": 0.3},
                        {"key": "standards", "subjects": 5, "change": 0.08, "lag": 0.15, "wave": 13,
                         "wave_share": 0.5})},
    ),
}

# Seed sets: disjoint integer ranges; a world's random streams are keyed by its name and the seed (sleep_worlds.stream),
# so the same integer in two families draws different worlds anyway.
SEEDS = {
    "pilot": tuple(range(501, 509)),            # existing arms only (E and R), to learn runtime and variance
    "development": tuple(range(1001, 1061)),    # every development run of S2-B and later packages
    "held_out_1": tuple(range(2001, 2101)),     # one reported run; spent by a ledger line written before scoring
    "held_out_2": tuple(range(3001, 3101)),     # the replication of a held-out result, same n; same rule
}
FAMILY = {"pilot": "development", "development": "development", "held_out_1": "held_out", "held_out_2": "held_out"}
HELD_OUT = ("held_out_1", "held_out_2")


def split(name: str) -> dict:
    """{"seeds", "worlds"} of a seed set, the shape cycles._run_split reads. For a held-out set, the caller must
    have written its spend line in the ledger first (preregistration section 9)."""
    if name not in SEEDS:
        raise ValueError(f"unknown seed set {name!r}; known: {', '.join(SEEDS)}")
    return {"seeds": SEEDS[name], "worlds": WORLDS[FAMILY[name]]}


def seeds_digest() -> str:
    """SHA-256 of the canonical JSON of SEEDS and FAMILY: the seed sets the thresholds file and the ledger name."""
    body = {"seeds": {k: list(v) for k, v in SEEDS.items()}, "family": FAMILY}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
