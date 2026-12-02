"""The registered adaptation surface (ARCHITECTURE 6): the only parameters MCS may move, their fixed grids and
bounds, the envelope that limits how they move (7.9), the six registered variants of M1 (PREREGISTRATION 6) and the
list of what may never be moved (6.3).

This is code, not data: no setting, table or proposal holds any of it, so nothing a mechanism computes can widen a
bound. tests/mcs/test_registry_pin.py compares digest() with a pinned value, and tests/mcs/test_boundaries.py
forbids assigning to this module's attributes anywhere else. Every value is a grid index: no registered parameter is
continuous.

project(name, index)            clamp an index to the parameter's bounds (6.4).
step_allowed(name, old, new, variant_name=...)
                                whether a proposed revision old -> new keeps inside the bounds and the step (6.4).
variant(name)                   one of the six registered variants of M1, by name; V1 is the reference.
BAND                            how near a threshold a gate value is decided on the side that moves less.
digest()                        sha256 of the canonical JSON of everything above.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import numbers
from types import MappingProxyType

from .contracts import PLASTICITY_CAPABILITY

READING_ERROR = "beliefs.reading_error"     # the one parameter M1 moves (7.1)
STATUSES = ("experiment", "display")        # display: registered and shown, never moved


@dataclass(frozen=True)
class Parameter:
    """One registered parameter (6.1). `grid` is fixed and ordered; `default` is the index of the shipped constant;
    `bounds` the lowest and highest index a profile may hold; `step` the largest index change of one revision;
    `requires` the fixed conditions a scope must meet before a deficiency of it may open; `capability` the
    improvement-ledger capability it is promoted under (None for a display parameter: it is never promoted)."""
    name: str
    capability: str | None
    scope: str
    grid: tuple
    default: int
    bounds: tuple[int, int]
    step: int
    requires: tuple[str, ...]
    status: str


def _entry(name, capability, scope, grid, default, step, requires, status):
    """Every entry of 6.2 has the bounds "all": the whole grid."""
    return Parameter(name, capability, scope, tuple(grid), default, (0, len(grid) - 1), step, tuple(requires), status)


# 6.2. Scope words: "scope" is one camera root or word partner of one epoch (the architecture's defined term),
# "graph_context" a graph learner's context, "individual" the whole individual. The conditions of
# beliefs.reading_error are those of 7.5 besides the odds: not suspected of a change, no open question, not held,
# and homeostasis.change_allowed permits.
PARAMETERS = MappingProxyType({p.name: p for p in (
    _entry(READING_ERROR, PLASTICITY_CAPABILITY, "scope", (0.05, 0.10, 0.15, 0.20, 0.30), 1, 2,
           ("not_suspected", "no_open_question", "not_held", "change_allowed"), "experiment"),
    _entry("learner.learning_rate", None, "graph_context", (0.14, 0.28, 0.42), 1, 1, (), "display"),
    _entry("learner.window", None, "graph_context", (16, 32, 64), 1, 1, (), "display"),
    _entry("learner.ridge", None, "graph_context", (0.1, 0.3, 1.0), 1, 1, (), "display"),
    _entry("learner.k", None, "graph_context", (2, 3, 4), 1, 1, (), "display"),
    _entry("recheck.order", None, "individual", ("staleness", "rotation"), 0, 1, (), "display"),
)})
# Not registered: beliefs.change_sensitivity, until M2 is designed (section 8).


@dataclass(frozen=True)
class Envelope:
    """The envelope constants of 7.9, in readings of the scope's own current segment unless a unit says otherwise.
    Odds are ratios: a threshold t is reached when the odds are at least t (ln t in nats)."""
    prior_in_force: float      # 7.3: prior mass on the value in force; the rest is shared equally by the others
    pool_strength: int         # 7.4: m0, the most readings the other scopes count as together (variant V1)
    open_odds: int             # 7.5: a deficiency opens at these odds against the value in force
    close_odds: int            # 7.5: it closes below these
    forward_odds: int          # 7.6: `supported` at these odds, `unsupported` at their inverse
    step: int                  # 6.4: grid indices per revision (variant V1)
    dwell: int                 # 7.9: readings after any revision before a new deficiency may open
    cooldown: int              # 7.10: readings after a sentinel rollback during which no deficiency may open
    regret_exclusions: int     # 7.10: a value rolled back this many times by the regret check is excluded
    revisions: int             # 7.9: at most this many proposed revisions per scope ...
    revision_window: int       # ... in any this many readings
    awaiting: int              # 7.9: proposals awaiting the owner at one time, per individual
    shown: int                 # 7.9: proposals shown per individual ...
    shown_days: int            # ... in any this many days
    regret_odds: int           # 7.10: a profile is rolled back when the default wins at these odds
    reversals: int             # 7.10: at most this many changes of direction between proposed revisions ...
    reversal_window: int       # ... in any this many readings
    retained: int              # 7.9: readings after apply with no finding until `retained`
    expiry_days: int           # 7.9: a `supported` proposal not decided in this many days expires
    band: float                # nats: a gate value this near its threshold is decided on the side that moves less


ENVELOPE = Envelope(prior_in_force=0.5, pool_strength=16, open_odds=4, close_odds=1, forward_odds=5, step=2, dwell=8,
                    cooldown=32, regret_exclusions=2, revisions=3, revision_window=64, awaiting=2, shown=6,
                    shown_days=30, regret_odds=8, reversals=1, reversal_window=128, retained=64, expiry_days=30,
                    band=1e-9)
# The band of the three gates (the deficiency, the forward test, the regret check), in nats. Computed scores carry
# rounding of a few units in the last place, which differs between maths libraries, and a reachable state can sit
# exactly on a threshold (0.05 applied, then three disagreements after a long agreeing run: R = ln 8 exactly in the
# limit, since ln(0.10 / 0.05) = ln 2). So a value within BAND of a threshold is decided on the side that moves
# less: a deficiency opens, and a forward test is supported, only at threshold + BAND or more; a deficiency closes,
# a forward test is unsupported, and a profile is rolled back, already within BAND of the threshold (plasticity).
BAND = ENVELOPE.band


@dataclass(frozen=True)
class Variant:
    """One registered variant of M1's pool and step (7.4; PREREGISTRATION 6). `pool` is "all" (every other scope
    of the individual) or "kind" (only scopes of the scope's own kind; the kind is the scope's beliefs channel,
    contracts.SCOPE_KINDS: `camera` for a camera root, `word` for a word partner). `weighting` is "readings" (the
    pool's summed score discounted as a whole to at most `pool_strength` readings) or "equal" (each pool scope
    counts at most pool_strength / |O| readings, with no further discount, where |O| counts only the pool scopes
    that have at least one reading in their current segment)."""
    name: str
    pool_strength: int
    step: int
    pool: str
    weighting: str


POOLS = ("all", "kind")
WEIGHTINGS = ("readings", "equal")
# V2 to V6 differ from V1 only in the item named (PREREGISTRATION 6).
VARIANTS = MappingProxyType({v.name: v for v in (
    Variant("V1", 16, 2, "all", "readings"),
    Variant("V2", 8, 2, "all", "readings"),
    Variant("V3", 32, 2, "all", "readings"),
    Variant("V4", 16, 1, "all", "readings"),
    Variant("V5", 16, 2, "kind", "readings"),
    Variant("V6", 16, 2, "all", "equal"),
)})
# The registered reference. Part 2 of the preregistration names the variant chosen on the selection split, before
# any confirmation or sealed run; until then, and on ties, it is V1. No function takes it as a default: every caller
# names its variant (the product's readers pass this one), so nothing runs V1 silently.
DEFAULT_VARIANT = "V1"


@dataclass(frozen=True)
class Excluded:
    """One row of 6.3: what may never be moved, and why."""
    items: tuple[str, ...]
    reason: str


EXCLUDED = (
    Excluded(("gate rule fields", "scoring_rules", "strategies.MIN_EFFECT", "acceptance/mcs/rule.py",
              "every threshold of the preregistration"), "the evaluator"),
    Excluded(("registry.ENVELOPE", "sentinel thresholds", "the grid and bounds themselves"),
             "the envelope: a learner that could move them could remove its own limits"),
    Excluded(("VERIFICATION_MIN_CONFIDENCE 0.72", "min_groups 2", "shingle and Jaccard thresholds", "reliabilities",
              "auto_provisional_*", "every provenance switch", "supersession*", "memory_check",
              "the reasoning guard"), "evidence admission"),
    Excluded(("ask budget and window (store.py:75, 78)", "question lifetime", "web question budgets",
              "executive_rule"), "the owner's attention and authority"),
    Excluded(("every owner switch, allowance and ceiling", "quiet"), "budget and authority boundaries"),
    Excluded(("evidence lifetime", "consolidation and its limit", "row and space limits",
              "imagined and sandbox bounds"), "privacy, regulation, quarantine"),
    Excluded(("REFERENCE_FLIP", "REFERENCE_ERROR", "IDENTIFIABLE_MARGIN", "CHANGE_THRESHOLD", "CHANGE_WINDOW",
              "MIN_AFTER_CHANGE"),
             "reference roots share a fixture polarity and are not a per-scope stream; the margin decides when the "
             "owner is told a belief is settled; the detector constants wait for M2"),
    Excluded(("epoch matching's own likelihood terms (_fresh, _candidate)",),
             "outside M1: _candidate calls _assess with profiles off (section 7.8)"),
    Excluded(("procedural provider weights",), "their yield is the system's own verification"),
    Excluded(("model weights", "source code", "the registry"), "prohibited"),
)


def _parameter(name) -> Parameter:
    if not isinstance(name, str) or name not in PARAMETERS:
        raise ValueError(f"{name!r} is not a registered parameter; the registered ones are {', '.join(PARAMETERS)}")
    return PARAMETERS[name]


def _index(value, what) -> int:
    """A whole number (an int, never a bool or a float)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Integral):
        raise ValueError(f"The {what} must be a whole number; got {value!r}")
    return int(value)


def _grid_index(parameter, value, what) -> int:
    index = _index(value, what)
    if not 0 <= index < len(parameter.grid):
        raise ValueError(f"The {what} must be a grid index of {parameter.name}, from 0 to {len(parameter.grid) - 1}; "
                         f"got {index}")
    return index


def variant(name) -> Variant:
    """The registered variant called `name` (V1 to V6)."""
    if not isinstance(name, str) or name not in VARIANTS:
        raise ValueError(f"{name!r} is not a registered variant of M1; the registered ones are {', '.join(VARIANTS)}")
    return VARIANTS[name]


def step_of(name, *, variant_name) -> int:
    """The largest index change of one revision of `name`: the variant's step for M1's parameter, the registered
    step for any other."""
    parameter = _parameter(name)
    chosen = variant(variant_name)
    return chosen.step if parameter.name == READING_ERROR else parameter.step


def project(name, index) -> int:
    """`index` clamped to the parameter's bounds (6.4). Any whole number is accepted: an index outside the grid is
    clamped like one outside the bounds."""
    low, high = _parameter(name).bounds
    return min(max(_index(index, "index"), low), high)


def step_allowed(name, old, new, *, variant_name) -> bool:
    """Whether a proposed revision from grid index `old` to grid index `new` is allowed (6.4): `new` inside the
    bounds, different from `old`, and at most the step away. A rollback to the default is not a proposed revision
    and is never refused, so it is not checked here. Indices outside the grid are refused with ValueError."""
    parameter = _parameter(name)
    old = _grid_index(parameter, old, "current index")
    new = _grid_index(parameter, new, "new index")
    low, high = parameter.bounds
    return new != old and low <= new <= high and abs(new - old) <= step_of(name, variant_name=variant_name)


def content() -> dict:
    """Everything the registry fixes, as plain JSON values (tuples become lists)."""
    return {"parameters": [asdict(p) for p in PARAMETERS.values()],
            "envelope": asdict(ENVELOPE),
            "variants": [asdict(v) for v in VARIANTS.values()],
            "default_variant": DEFAULT_VARIANT,
            "excluded": [asdict(e) for e in EXCLUDED]}


def digest() -> str:
    """sha256 of the canonical JSON of content(): keys sorted, no spaces, no NaN."""
    text = json.dumps(content(), sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=True)
    return hashlib.sha256(text.encode("ascii")).hexdigest()
