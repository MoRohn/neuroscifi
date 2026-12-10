"""Learning settings: the one `meta` row "learning" (JSON), and the fixed table of cost vectors.

Learning ships off. A missing row reads as the defaults (off). A row that cannot be read as a JSON object, carries an
unknown format version, lacks a field, holds a field this version does not know, or holds a value out of range reads
as the defaults too (off): it is never used in part, and Loaded.problem names why with a fixed word (ERRORS) so that
status can say so. Reading a row never raises. This is the same contract as the sleep settings (sleep/config.py).

The row, written in canonical JSON (sorted keys, no spaces):
    {"version": 1, "mode": "off", "adapter": false, "cost_vector": "V1",
     "night": {"decisions": 2500, "updates": 400, "cpu_seconds": 60, "wall_seconds": 900, "bytes": 2000000},
     "caps": {"trace_days": 90, "traces": 20000, "gaps": 500, "experiments": 5000, "candidates": 200,
              "rejected_payload_days": 180, "uses": 20000, "policies": 100},
     "set_by": "owner:cli", "set_at": 1800000000.0}
`mode` is `off` (nothing is recorded), `observe` (decisions are traced and settled; nothing else runs) or `propose`
(the night step runs too; a candidate stops at `eligible` and waits for the owner). `adapter` allows a candidate
whose destination is a local adapter (in this version the harness alone adopts one; record.activate refuses the
owner). `settle_sources` names what may settle an act's outcome on a scope (SETTLE_SOURCES): `owner`, the default
(spec 15.1: a change the owner confirmed, or the window), or `owner+reference` (reference readings alone may settle it
too, by learning/trace.py's arithmetic; RECURSIVE R2-B, the lead's addition). It is optional in the row: a row without
it reads as `owner`, and the default is never written, so every row written before the field existed reads as it did.
`final_after_days` (optional the same way, default FINAL_AFTER_DAYS) is how many days after an act's scope was
settled `unrefuted` with no owner's confirmation its outcome becomes final (learning/trace.py; the harness may set
it): the product has no epoch end, and this is its stand-in.
`gap_k` and `gap_tolerance` (optional the same way, defaults GAP_K = 3 and GAP_TOLERANCE = 0.10) are the gap rule's
count and tolerance (learning/estimate.py: a stratum opens a gap with at least `gap_k` wrong outcomes and the lower end
of its error share's interval above `gap_tolerance`; spec 16.2: the pilot may set k). `gap_k` is a whole number from 1
to GAP_K_MOST, `gap_tolerance` a number strictly between 0 and 1 (RECURSIVE R3-A1).
`wrong_min_readings` and `mechanism_corroboration` (optional the same way, defaults WRONG_MIN_READINGS = 3 and
MECHANISM_CORROBORATION = 0.5) are the two conditions spec 18 puts on an act's `wrong` outcome from the owner
(learning/trace.py): the readings of the scope that must lie between the confirmed change's start and the act's
horizon, and the probability with which reference readings after the act must say the mechanism differs from what the
act held (0 turns that condition off; the harness measures with and without it). `wrong_min_readings` is a whole number
from 1 to WRONG_MIN_READINGS_MOST, `mechanism_corroboration` a number from 0 to 1 (RECURSIVE R2-C).
`evidence_k` and `evidence_margin` (optional the same way, defaults EVIDENCE_K = 5 and EVIDENCE_MARGIN = 0.03) are the
gap rule's second branch (spec 19.4, learning/estimate.py's evidence_triggered): a cell of a stratum opens a gap with at
least `evidence_k` suspect decisions in it and the lower end of the interval of its suspect share less the rest's above
`evidence_margin` (0.03: spec 19.11 chose it on the null). `evidence_k` is a whole number from 0 to EVIDENCE_K_MOST, 0
turning the branch off; `evidence_margin` a number from 0 to EVIDENCE_MARGIN_MOST (RECURSIVE R2-D).
`practice` (optional the same way, default `own`; PRACTICES) is what the night step's search practises on: `own`, the
gap's signature and the recorded states of its failing decisions (learning/cycle.py signature()), or `generic`, the
practice generator's default ranges with no signature and no recorded state (candidate.search's generic mode: the
design records generic=1, no signature keys, unseeded). The gap, the candidate's lineage, the test and the keep rule
are the same either way. At `generic` a night with no gap open searches nothing, as at `own` (RECURSIVE R3-A4).
`match_min` (optional the same way, default MATCH_MIN = 60) is how many of the individual's retained traces the night
step needs before practice is matched to them (spec 20.2; learning/cycle.py), and how many new ones a gap waits for
after a failed fidelity gate; a whole number from MATCH_MIN_LEAST = 30 to MATCH_MIN_MOST = 2,000 (the matching window,
the last 2,000 traces). The traces are pruned at `caps.trace_days` (90 days by default), so at about one decision a
day a record never held the 200 the first version asked for. At 60 traces a cell's share has a standard error of
about 0.06 (sqrt(0.25 / 60)), inside F2's and F4's bounds of 0.10, and F1's effective-sample-size rule still guards a
thin record (RECURSIVE R4-B match_min).
`cost_vector` names the costs in force (COST_VECTORS): the learner practises under them, as the individual's world
prices its actions. V3 is read as -2 for a confident wrong act and -1 for any other wrong act (spec 16.1 names
only the confident one; the evaluator reads it the same way). `night` is the budget of one night's learning step (spec
15.4: planned until the throughput gate measures it; wall seconds and bytes written from section 10). `caps` are the
storage bounds of spec 15.12, which record.prune enforces. `set_by` and `set_at` are written by save() and
write_row() and are absent from a dumped default. A repeated key anywhere in the row is damage ("unreadable").

load() only reads. save() and write_row() are the only writers of the row. The row is carried through a restore as
it stands (checkpoints.CARRIED_ROWS): turning learning off is never undone by putting back an older copy.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from types import MappingProxyType

from ..instance import store
from ..instance.errors import ValidationError

META_KEY = "learning"
VERSION = 1
MODES = ("off", "observe", "propose")
SETTLE_SOURCES = ("owner", "owner+reference")
PRACTICES = ("own", "generic")      # what the night step's search practises on (module doc)
FINAL_AFTER_DAYS = 14.0     # default days from an unrefuted outcome to its being final (no epoch end in the product)
FINAL_AFTER_MOST = 3650.0
GAP_K = 3                   # default wrong outcomes a stratum needs before a gap opens (spec 16.2: planned 3)
GAP_K_MOST = 1_000_000
GAP_TOLERANCE = 0.10        # default (registered): the lower end of the error share's interval must lie above it
WRONG_MIN_READINGS = 3      # default (spec 18.1 iii): readings of a scope from a change's start to an act's horizon
WRONG_MIN_READINGS_MOST = 1_000_000
MECHANISM_CORROBORATION = 0.5   # default (spec 18.2): P(mechanism differs) from reference readings after the act
EVIDENCE_K = 5              # default (spec 19.4): suspect decisions a cell needs before an evidence gap opens; 0: off
EVIDENCE_K_MOST = 1_000_000
EVIDENCE_MARGIN = 0.03      # default (spec 19.11): the lower end of the difference of suspect shares must lie above it
EVIDENCE_MARGIN_MOST = 0.5
MATCH_MIN = 60              # default: retained traces practice is matched on, at least (module doc)
MATCH_MIN_LEAST = 30
MATCH_MIN_MOST = 2_000      # the matching window (estimate.mix's last 2,000 traces)
# The costs of a decision's outcome (spec 15.2 and 16.1): a right act (every scored scope right) earns `right_act`; a
# wrong one costs the penalty of its most confident wrong scope, `wrong_confident` when the probability held for the
# mapping it acted on was at least `confident_at`, `wrong` otherwise; a reference request, a question and a defer
# cost theirs. V2 makes a reference cheap; V3 makes a confident error cheaper and a defer cost a little. Spec 16.1
# says "-2 under V3" of the confident penalty and leaves the other at -1, which V3 keeps.
COST_VECTORS = MappingProxyType({
    "V1": MappingProxyType({"right_act": 1.0, "wrong_confident": -4.0, "wrong": -1.0, "confident_at": 0.8,
                            "reference": -1.0, "question": -1.0, "defer": 0.0}),
    "V2": MappingProxyType({"right_act": 1.0, "wrong_confident": -4.0, "wrong": -1.0, "confident_at": 0.8,
                            "reference": -0.25, "question": -1.0, "defer": 0.0}),
    "V3": MappingProxyType({"right_act": 1.0, "wrong_confident": -2.0, "wrong": -1.0, "confident_at": 0.8,
                            "reference": -1.0, "question": -1.0, "defer": -0.1}),
})
# One night's budget: each field, its default and its largest value.
NIGHT = MappingProxyType({"decisions": (2500, 1_000_000), "updates": (400, 100_000), "cpu_seconds": (60, 3600),
                          "wall_seconds": (900, 14_400), "bytes": (2_000_000, 1_000_000_000)})
# The storage caps of spec 15.12: each field, its default and its largest value.
CAPS = MappingProxyType({"trace_days": (90, 3650), "traces": (20_000, 1_000_000), "gaps": (500, 100_000),
                         "experiments": (5_000, 1_000_000), "candidates": (200, 100_000),
                         "rejected_payload_days": (180, 3650), "uses": (20_000, 1_000_000),
                         "policies": (100, 100_000)})
MAX_BY = 64
MAX_SET_AT = 2.0**40   # seconds: a saved time beyond about the year 36 000 is damage
FIELDS = ("version", "mode", "adapter", "cost_vector", "night", "caps")
OPTIONAL = ("settle_sources", "final_after_days", "gap_k", "gap_tolerance", "wrong_min_readings",
            "mechanism_corroboration", "evidence_k", "evidence_margin", "practice",
            "match_min")   # absent from a row: read as the default
RECORD = ("set_by", "set_at")
# Why a row or a value is refused, as fixed words (ValidationError's message; Loaded.problem).
ERRORS = (
    "unreadable",       # not a JSON object, or a key repeated anywhere in it
    "unknown_version",  # no version, or one this software does not know
    "unknown_field",    # a field this version does not know
    "missing_field",    # a field this version requires is absent
    "bad_mode",         # not one of MODES
    "bad_adapter",      # not true or false
    "bad_cost_vector",  # not one of COST_VECTORS
    "bad_settle_sources",   # not one of SETTLE_SOURCES
    "bad_final_after",  # not a number of days above 0 and at most FINAL_AFTER_MOST
    "bad_gap_k",        # not a whole number from 1 to GAP_K_MOST
    "bad_gap_tolerance",    # not a number strictly between 0 and 1
    "bad_wrong_min_readings",       # not a whole number from 1 to WRONG_MIN_READINGS_MOST
    "bad_mechanism_corroboration",  # not a number from 0 to 1
    "bad_evidence_k",   # not a whole number from 0 to EVIDENCE_K_MOST
    "bad_evidence_margin",  # not a number from 0 to EVIDENCE_MARGIN_MOST
    "bad_practice",     # not one of PRACTICES
    "bad_match_min",    # not a whole number from MATCH_MIN_LEAST to MATCH_MIN_MOST
    "bad_night",        # not an object of NIGHT's fields, each a whole number from 1 to its largest value
    "bad_caps",         # not an object of CAPS' fields, each a whole number from 1 to its largest value
    "bad_record",       # set_by or set_at missing one of the pair, or not a short text and a time from 0 to MAX_SET_AT
    "bad_config",       # save() was given something that is not a LearningConfig
)


def _defaults(table) -> MappingProxyType:
    return MappingProxyType({name: default for name, (default, _) in table.items()})


def _bounded(value, table, word) -> MappingProxyType:
    """`value` (a mapping) as a read-only mapping holding exactly `table`'s fields, each a whole number from 1 to its
    largest value, or ValidationError(word)."""
    if not isinstance(value, (dict, MappingProxyType)) or set(value) != set(table):
        raise ValidationError(word)
    for name, (_, most) in table.items():
        number = value[name]
        if isinstance(number, bool) or not isinstance(number, int) or not 1 <= number <= most:
            raise ValidationError(word)
    return MappingProxyType({name: value[name] for name in table})


@dataclass(frozen=True)
class LearningConfig:
    """The learning settings; every instance holds valid values (ValidationError with a fixed word otherwise)."""

    mode: str = "off"
    adapter: bool = False
    cost_vector: str = "V1"
    settle_sources: str = "owner"
    final_after_days: float = FINAL_AFTER_DAYS
    gap_k: int = GAP_K
    gap_tolerance: float = GAP_TOLERANCE
    wrong_min_readings: int = WRONG_MIN_READINGS
    mechanism_corroboration: float = MECHANISM_CORROBORATION
    evidence_k: int = EVIDENCE_K
    evidence_margin: float = EVIDENCE_MARGIN
    practice: str = PRACTICES[0]
    match_min: int = MATCH_MIN
    night: MappingProxyType = field(default_factory=lambda: _defaults(NIGHT))
    caps: MappingProxyType = field(default_factory=lambda: _defaults(CAPS))
    version: int = VERSION

    def __post_init__(self):
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version != VERSION:
            raise ValidationError("unknown_version")
        if not isinstance(self.mode, str) or self.mode not in MODES:
            raise ValidationError("bad_mode")
        if not isinstance(self.adapter, bool):
            raise ValidationError("bad_adapter")
        if not isinstance(self.cost_vector, str) or self.cost_vector not in COST_VECTORS:
            raise ValidationError("bad_cost_vector")
        if not isinstance(self.settle_sources, str) or self.settle_sources not in SETTLE_SOURCES:
            raise ValidationError("bad_settle_sources")
        if not store.sound_number(self.final_after_days, 0, FINAL_AFTER_MOST) or self.final_after_days <= 0:
            raise ValidationError("bad_final_after")
        object.__setattr__(self, "final_after_days", float(self.final_after_days))
        if isinstance(self.gap_k, bool) or not isinstance(self.gap_k, int) or not 1 <= self.gap_k <= GAP_K_MOST:
            raise ValidationError("bad_gap_k")
        if not store.sound_number(self.gap_tolerance, 0, 1) or not 0 < self.gap_tolerance < 1:
            raise ValidationError("bad_gap_tolerance")
        object.__setattr__(self, "gap_tolerance", float(self.gap_tolerance))
        if isinstance(self.wrong_min_readings, bool) or not isinstance(self.wrong_min_readings, int) \
                or not 1 <= self.wrong_min_readings <= WRONG_MIN_READINGS_MOST:
            raise ValidationError("bad_wrong_min_readings")
        if not store.sound_number(self.mechanism_corroboration, 0, 1):
            raise ValidationError("bad_mechanism_corroboration")
        object.__setattr__(self, "mechanism_corroboration", float(self.mechanism_corroboration))
        if isinstance(self.evidence_k, bool) or not isinstance(self.evidence_k, int) \
                or not 0 <= self.evidence_k <= EVIDENCE_K_MOST:
            raise ValidationError("bad_evidence_k")
        if not store.sound_number(self.evidence_margin, 0, EVIDENCE_MARGIN_MOST):
            raise ValidationError("bad_evidence_margin")
        object.__setattr__(self, "evidence_margin", float(self.evidence_margin))
        if not isinstance(self.practice, str) or self.practice not in PRACTICES:
            raise ValidationError("bad_practice")
        if isinstance(self.match_min, bool) or not isinstance(self.match_min, int) \
                or not MATCH_MIN_LEAST <= self.match_min <= MATCH_MIN_MOST:
            raise ValidationError("bad_match_min")
        object.__setattr__(self, "night", _bounded(self.night, NIGHT, "bad_night"))
        object.__setattr__(self, "caps", _bounded(self.caps, CAPS, "bad_caps"))

    @property
    def costs(self) -> MappingProxyType:
        """The cost vector in force."""
        return COST_VECTORS[self.cost_vector]


@dataclass(frozen=True)
class Loaded:
    """What the saved row reads as: the settings, and `problem`, None or the fixed word (ERRORS) that says why the
    row was not used (the settings are then the defaults: off). `set_by` and `set_at` say who saved it and when."""

    config: LearningConfig
    problem: str | None = None
    set_by: str | None = None
    set_at: float | None = None

    @property
    def damaged(self) -> bool:
        return self.problem is not None


def dump(cfg: LearningConfig, *, by: str | None = None, at: float | None = None) -> str:
    """The row's text for `cfg`, in canonical JSON; with `by` and `at` when both are given."""
    row = {"version": cfg.version, "mode": cfg.mode, "adapter": cfg.adapter, "cost_vector": cfg.cost_vector,
           "night": dict(cfg.night), "caps": dict(cfg.caps)}
    if cfg.settle_sources != SETTLE_SOURCES[0]:
        row["settle_sources"] = cfg.settle_sources
    if cfg.final_after_days != FINAL_AFTER_DAYS:
        row["final_after_days"] = cfg.final_after_days
    if cfg.gap_k != GAP_K:
        row["gap_k"] = cfg.gap_k
    if cfg.gap_tolerance != GAP_TOLERANCE:
        row["gap_tolerance"] = cfg.gap_tolerance
    if cfg.wrong_min_readings != WRONG_MIN_READINGS:
        row["wrong_min_readings"] = cfg.wrong_min_readings
    if cfg.mechanism_corroboration != MECHANISM_CORROBORATION:
        row["mechanism_corroboration"] = cfg.mechanism_corroboration
    if cfg.evidence_k != EVIDENCE_K:
        row["evidence_k"] = cfg.evidence_k
    if cfg.evidence_margin != EVIDENCE_MARGIN:
        row["evidence_margin"] = cfg.evidence_margin
    if cfg.practice != PRACTICES[0]:
        row["practice"] = cfg.practice
    if cfg.match_min != MATCH_MIN:
        row["match_min"] = cfg.match_min
    if by is not None or at is not None:
        _check_record(by, at)
        row |= {"set_by": by, "set_at": float(at)}
    return json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _check_record(by, at) -> None:
    if not (isinstance(by, str) and 0 < len(by) <= MAX_BY and by.isprintable()) \
            or not store.sound_number(at, 0, MAX_SET_AT):
        raise ValidationError("bad_record")


def _unique(pairs) -> dict:
    """A JSON object's members; a repeated key raises (parse reads it as "unreadable")."""
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("repeated key")
        out[key] = value
    return out


def parse(text) -> Loaded:
    """What a saved row's text reads as (None: no row, the defaults with no problem). Never raises."""
    if text is None:
        return Loaded(LearningConfig())
    try:
        raw = json.loads(text, object_pairs_hook=_unique)
    except (TypeError, ValueError, RecursionError):
        return Loaded(LearningConfig(), "unreadable")
    if not isinstance(raw, dict):
        return Loaded(LearningConfig(), "unreadable")
    try:
        return _read(raw)
    except ValidationError as exc:
        return Loaded(LearningConfig(), str(exc))


def _read(raw: dict) -> Loaded:
    version = raw.get("version")
    if isinstance(version, bool) or not isinstance(version, int) or version != VERSION:
        raise ValidationError("unknown_version")
    if set(raw) - set(FIELDS) - set(OPTIONAL) - set(RECORD):
        raise ValidationError("unknown_field")
    if set(FIELDS) - set(raw):
        raise ValidationError("missing_field")
    if any(name in raw for name in RECORD):
        if not all(name in raw for name in RECORD):
            raise ValidationError("bad_record")
        _check_record(raw["set_by"], raw["set_at"])
    cfg = LearningConfig(mode=raw["mode"], adapter=raw["adapter"], cost_vector=raw["cost_vector"],
                         settle_sources=raw.get("settle_sources", SETTLE_SOURCES[0]),
                         final_after_days=raw.get("final_after_days", FINAL_AFTER_DAYS),
                         gap_k=raw.get("gap_k", GAP_K), gap_tolerance=raw.get("gap_tolerance", GAP_TOLERANCE),
                         wrong_min_readings=raw.get("wrong_min_readings", WRONG_MIN_READINGS),
                         mechanism_corroboration=raw.get("mechanism_corroboration", MECHANISM_CORROBORATION),
                         evidence_k=raw.get("evidence_k", EVIDENCE_K),
                         evidence_margin=raw.get("evidence_margin", EVIDENCE_MARGIN),
                         practice=raw.get("practice", PRACTICES[0]), match_min=raw.get("match_min", MATCH_MIN),
                         night=raw["night"],
                         caps=raw["caps"], version=version)
    if "set_by" in raw:
        return Loaded(cfg, None, raw["set_by"], float(raw["set_at"]))
    return Loaded(cfg)


def load(db) -> Loaded:
    """The saved settings (read only). Never raises on the row's content."""
    row = db.execute("SELECT value FROM meta WHERE key=?", (META_KEY,)).fetchone()
    return parse(None if row is None else row[0])      # meta.value is NOT NULL: None is no row


def write_row(db, cfg: LearningConfig, now: float, *, by: str) -> None:
    """Write `cfg` as the row, with who saved it (`by`, e.g. "owner:cli") and when (`now`), and bump the state
    version, INSIDE the caller's write transaction (store.write). RuntimeError when no transaction is open;
    ValidationError("bad_config") when `cfg` is not a LearningConfig, ("bad_record") for a bad `by` or `now`, raised
    before anything is written."""
    if not db.in_transaction:
        raise RuntimeError("write_row needs the caller's write transaction (store.write)")
    if not isinstance(cfg, LearningConfig):
        raise ValidationError("bad_config")
    text = dump(cfg, by=by, at=now)
    db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (META_KEY, text))
    store.bump_state_version(db)


def save(db, cfg: LearningConfig, now: float, *, by: str) -> Loaded:
    """write_row in a short transaction of its own (the caller holds none); returns what the row now reads as. On
    ValidationError nothing is written."""
    with store.write(db):
        write_row(db, cfg, now, by=by)
    return load(db)
