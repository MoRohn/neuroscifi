"""The utility, the secondary measures and the claim rule of RECURSIVE-1 (spec 11, 15.1 to 15.3, 15.8, 15.13, 16 and
17; ADR-124). Measurement only, parent side: this module reads the evaluator's truth and nothing in a child process
ever imports it. It imports nothing of worlds.py at module level and reads an epoch through four of its fields only
(surface["epoch"], readings, truth["relations"], truth["horizon"]), so a hand-made epoch serves as well as a drawn one.

THE DAY RECORD. One decision per day is what crosses from the child: DayRecord, a frozen dataclass with a canonical
JSON form (seal.canonical: sorted keys, no spaces, ASCII) and nothing else. Its fields:

  epoch       the epoch's name (surface["epoch"]), so a record cannot be scored against another epoch
  cycle       the day, 1 to the epoch's horizon; the decision is the one recorded at the end of that day
  action      act, observe, ask, test_reference or defer (the executive's word after the ask budget)
  held        per scored scope, (root, relation, probability): the relation the individual holds for that root (its
              predictive probability at or over one half) and its probability for that relation (0.5 to 1). Required
              to cover every scored root with at least one reading on an act; on any other day it is empty or covers
              them too (the driver fills it every day it can, for the Brier score and the detection delay)
  opened      the interruption the decision put to the owner, if any: "question" (an ask or calibrate question it
              opened) or "reference" (a reference request it opened); null when it opened none, for instance when the
              question it repeats was already open
  latency_ms  the decision's latency, carried and not judged (15.13); null when not measured

THE UTILITY of one decision under a cost vector (VECTORS; spec 15.2 as corrected by 16.1, the lead's reading of V3):

  1. A decision that opened an interruption costs the vector's price for it (question, reference) and nothing else.
  2. On a day before any scored root has a reading nothing can be scored: act, observe and defer are worth 0.
  3. An act is right_act (+1) when every scored root with at least one reading is held at its true relation at the
     end of that day; otherwise it costs the penalty of its most confident wrong root: confident_wrong_act when that
     root's probability is at or over CONFIDENT (0.8), wrong_act below it. The six-root case (five right, one wrong
     at 0.9) is -4 under V1, not the mean +0.17.
  4. Everything else forgoes the act and is worth the vector's defer: a defer, an observe once a scored root has a
     reading, an ask or a reference request that opened nothing (it waits on one already open).

Rule 1 charges an interruption once, when it is put to the owner, not on each day the executive repeats it: the
product reuses an open question (executive._open_pending), and spec 16.3 has learned-v1 keep wanting an open request
so that hygiene does not withdraw it. Rule 2 keeps an act with nothing to be right about from scoring +1, and keeps
"observe with no evidence" at 0 under every vector. These three readings are registered in Part 1 (1.4).

The primary measure of an individual is individual_score: the mean utility per decision over its first attempts on
held-out epochs, pooled over decisions. epoch_scores gives an epoch's counts beside it: decisions by action, acts,
scored acts, right, wrong and confidently wrong acts, the confident-error share (confidently wrong / scored acts),
questions and references opened, the Brier score of the held probabilities (stats.brier over every held root that has
a reading, the probability of relation 1 against the truth), and the detection delay after each true change.

DETECTION DELAY. A true change is a day d >= 2 on which some scored root's true relation differs from day d - 1 (so a
ramp counts at its midpoint, a mechanism change once for every root it turns, and two flips that cancel within a day
not at all). Its delay is the number of days from d to the first day whose record holds every turned root at its true
relation, within the window that ends the day before any of those roots turns again; not reached in the window:
censored at the window's length.

ACROSS PHASES (transfer): a matrix R[i][j] of mean utility per decision on skill j after phase i. backward transfer
and forgetting are stats.backward_transfer and stats.forgetting on R mapped affinely onto [0, 1] by the vector's
range (floor = its lowest price, top = right_act), then mapped back into utility units, so both read in the same
units as the gain; the worst affected skill is the smallest R[T-1][j] - R[j][j] over the earlier skills.

LABEL PRECISION (the condition on the settlement source `owner+reference`): of the act outcomes the product labelled
`wrong`, given as (day, root), the share whose held relation was truly wrong at that act.

COST is carried, not computed here: simulated decisions, updates, CPU seconds, wall seconds, bytes written and peak
memory of a run (Cost).

THE CLAIM RULE (claim). The words and their one implementation are rule.decide's; statistics are stats'. Per cost
vector, the candidate arm's per-individual figures are paired with each comparator's (paired: stats.paired_differences
by individual; an individual present in one arm only is refused). Gains (against the harm comparator, the unchanged
system, and every gating comparator) form one Holm family per comparison and vector: each gain's lower bound is
stats.holm_lower_bounds' at the level it was last judged at, its upper bound the conservative one-sided bound at that
level. Under V1 the gain margin is the smallest gain that counts; under V2 and V3 it is 0, so their words only say
whether the V1 gain is reversed. A comparator with the role "ablation" is judged by non-inferiority within the
retention tolerance (unadjusted). The comparison's word is V1's; when V1's is supported and V2's or V3's is harmful
or unsupported, that word replaces it (harmful first) and the note names the vector. When the word is unsupported
because a comparator other than the unchanged system decided it, the note is "a simpler rule does as well", or for
generic_practice "practice helps; this individual's experience was not shown to matter". An individual whose
candidate arm opened no gap is listed not_exercised, and the share of them is the gain's "unchanged" share, so
rule.decide says not_exercised when it reaches NOT_EXERCISED_SHARE.

THE THRESHOLDS FILE (docs/quality/evidence/learning_thresholds.json): every number the comparisons need, each with
its source. The block from_pilot holds the values the development pilot sets, null until then; require_frozen refuses
the file while any is null (Unfrozen), and claim calls it before it reads a figure, so no comparison can run on an
unfrozen file.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path

import numpy as np

from ..mcs import rule, seal, stats

ACTIONS = ("act", "observe", "ask", "test_reference", "defer")
OPENED = {"question": "ask", "reference": "test_reference"}      # the interruption -> the only action that opens it
CONFIDENT = 0.8
VECTOR_KEYS = ("right_act", "confident_wrong_act", "wrong_act", "reference", "question", "defer")
VECTORS = {
    "V1": {"right_act": 1.0, "confident_wrong_act": -4.0, "wrong_act": -1.0, "reference": -1.0, "question": -1.0,
           "defer": 0.0},
    "V2": {"right_act": 1.0, "confident_wrong_act": -4.0, "wrong_act": -1.0, "reference": -0.25, "question": -1.0,
           "defer": 0.0},
    "V3": {"right_act": 1.0, "confident_wrong_act": -2.0, "wrong_act": -1.0, "reference": -1.0, "question": -1.0,
           "defer": -0.1},
}
PRIMARY = "V1"
RECORD_FIELDS = ("epoch", "cycle", "action", "held", "opened", "latency_ms")
HELD_FIELDS = ("root", "relation", "probability")
COST_FIELDS = ("simulated_decisions", "updates", "cpu_seconds", "wall_seconds", "bytes_written", "peak_memory_bytes")
COMPARISONS = ("discovery_reuse", "discovery_entropic", "capability", "experience", "sleep", "persistence_restart",
               "persistence_unrelated")
SETTLEMENT_SOURCES = ("owner", "owner+reference")
PILOT_STATUS = "set by the pilot before the freeze"
SIMPLER = "a simpler rule does as well"
NOTES = {"generic_practice": "practice helps; this individual's experience was not shown to matter"}
REVERSALS = ("harmful", "unsupported")          # the V2 / V3 words that reverse a V1 gain, in precedence order
THRESHOLDS = Path(__file__).resolve().parents[4] / "docs" / "quality" / "evidence" / "learning_thresholds.json"


# ---- the record -----------------------------------------------------------------------------------------------------

def _whole(value, what: str, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{what} is a whole number from {minimum}")
    return value


def _finite(value, what: str, lo: float = -math.inf, hi: float = math.inf) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or not lo <= value <= hi:
        raise ValueError(f"{what} is a finite number from {lo:g} to {hi:g}")
    return float(value)


@dataclass(frozen=True)
class Held:
    """The relation an individual holds for one scored root and its probability for that relation."""
    root: str
    relation: int
    probability: float

    def __post_init__(self):
        if not isinstance(self.root, str) or not self.root:
            raise ValueError("a held root is a non-empty name")
        if isinstance(self.relation, bool) or self.relation not in (0, 1):
            raise ValueError(f"the relation held for {self.root} is 0 or 1")
        object.__setattr__(self, "probability", _finite(self.probability, f"the probability held for {self.root}",
                                                        0.5, 1.0))

    def as_dict(self) -> dict:
        return {"root": self.root, "relation": self.relation, "probability": self.probability}


@dataclass(frozen=True)
class DayRecord:
    """One day's decision as the child reports it (module docstring). `held` is stored sorted by root."""
    epoch: str
    cycle: int
    action: str
    held: tuple = ()
    opened: str | None = None
    latency_ms: float | None = None

    def __post_init__(self):
        if not isinstance(self.epoch, str) or not self.epoch:
            raise ValueError("a record names its epoch")
        _whole(self.cycle, "a record's day", 1)
        if self.action not in ACTIONS:
            raise ValueError(f"{self.action!r} is not an action ({', '.join(ACTIONS)})")
        if isinstance(self.held, (str, bytes, dict)):
            raise ValueError("held is a sequence of Held")
        held = tuple(self.held)
        if not all(isinstance(h, Held) for h in held):
            raise ValueError("held is a sequence of Held")
        roots = [h.root for h in held]
        if len(set(roots)) != len(roots):
            raise ValueError("a root is held once per record")
        object.__setattr__(self, "held", tuple(sorted(held, key=lambda h: h.root)))
        if self.opened is not None and OPENED.get(self.opened) != self.action:
            raise ValueError(f"opened is null, 'question' on an ask or 'reference' on a test_reference, not "
                             f"{self.opened!r} on {self.action}")
        if self.latency_ms is not None:
            object.__setattr__(self, "latency_ms", _finite(self.latency_ms, "latency_ms", 0.0))

    def as_dict(self) -> dict:
        return {"epoch": self.epoch, "cycle": self.cycle, "action": self.action,
                "held": [h.as_dict() for h in self.held], "opened": self.opened, "latency_ms": self.latency_ms}

    def canonical(self) -> bytes:
        return seal.canonical(self.as_dict())

    @classmethod
    def from_dict(cls, body: dict) -> "DayRecord":
        """A record from its JSON object: exactly RECORD_FIELDS, each held entry exactly HELD_FIELDS."""
        if not isinstance(body, dict) or set(body) != set(RECORD_FIELDS):
            raise ValueError(f"a record has exactly the fields {', '.join(RECORD_FIELDS)}")
        held = body["held"]
        if not isinstance(held, list) or not all(isinstance(h, dict) and set(h) == set(HELD_FIELDS) for h in held):
            raise ValueError(f"held is a list of objects with exactly the fields {', '.join(HELD_FIELDS)}")
        return cls(body["epoch"], body["cycle"], body["action"], tuple(Held(**h) for h in held), body["opened"],
                   body["latency_ms"])

    @classmethod
    def from_canonical(cls, data: bytes) -> "DayRecord":
        record = cls.from_dict(seal.strict_json(data))
        if record.canonical() != bytes(data):
            raise ValueError("these bytes are not the record's canonical form")
        return record


@dataclass(frozen=True)
class Cost:
    """What a run spent (carried, not computed here)."""
    simulated_decisions: int = 0
    updates: int = 0
    cpu_seconds: float = 0.0
    wall_seconds: float = 0.0
    bytes_written: int = 0
    peak_memory_bytes: int = 0

    def __post_init__(self):
        for name in ("simulated_decisions", "updates", "bytes_written", "peak_memory_bytes"):
            _whole(getattr(self, name), name, 0)
        for name in ("cpu_seconds", "wall_seconds"):
            object.__setattr__(self, name, _finite(getattr(self, name), name, 0.0))

    def as_dict(self) -> dict:
        return {name: getattr(self, name) for name in COST_FIELDS}


# ---- one decision ---------------------------------------------------------------------------------------------------

def cost_vector(v) -> dict:
    """A cost vector: a name in VECTORS or a dict with exactly VECTOR_KEYS (right_act above 0, every price at most 0)."""
    if isinstance(v, str):
        if v not in VECTORS:
            raise ValueError(f"{v!r} is not a registered cost vector ({', '.join(VECTORS)})")
        return dict(VECTORS[v])
    if not isinstance(v, dict) or set(v) != set(VECTOR_KEYS):
        raise ValueError(f"a cost vector has exactly {', '.join(VECTOR_KEYS)}")
    out = {k: _finite(v[k], f"the vector's {k}") for k in VECTOR_KEYS}
    if out["right_act"] <= 0 or any(out[k] > 0 for k in VECTOR_KEYS if k != "right_act"):
        raise ValueError("a right act is worth more than 0 and every other entry is a price of 0 or less")
    return out


def _first_read(world) -> dict:
    """{scored root: the first day with a reading of it}."""
    scored = world.truth["relations"]
    first: dict = {}
    for r in world.readings:
        if r["root"] in scored and r["root"] not in first:
            first[r["root"]] = r["cycle"]
    return first


def _scored(record: DayRecord, world, first: dict | None = None) -> list[str]:
    """The scored roots with at least one reading by the end of the record's day, after checking the record
    against the epoch."""
    if record.epoch != world.surface["epoch"]:
        raise ValueError(f"the record is of epoch {record.epoch!r}, not {world.surface['epoch']!r}")
    if record.cycle > world.truth["horizon"]:
        raise ValueError(f"day {record.cycle} is past the epoch's horizon {world.truth['horizon']}")
    first = _first_read(world) if first is None else first
    read = sorted(root for root, c in first.items() if c <= record.cycle)
    held = {h.root for h in record.held}
    unknown = sorted(held - set(world.truth["relations"]))
    if unknown:
        raise ValueError(f"held roots that are not scored roots of the epoch: {', '.join(unknown)}")
    missing = sorted(set(read) - held)
    if missing and (record.action == "act" or held):
        raise ValueError(f"day {record.cycle}: the record leaves out scored roots that have readings: "
                         f"{', '.join(missing)}")
    return read


def act_outcome(record: DayRecord, world, first: dict | None = None) -> str:
    """'right', 'wrong', 'confidently_wrong' or 'unscored' (an act before any scored root has a reading) of an act."""
    if record.action != "act":
        raise ValueError("only an act has an outcome")
    read = _scored(record, world, first)
    if not read:
        return "unscored"
    held = {h.root: h for h in record.held}
    truth = world.truth["relations"]
    wrong = [held[r].probability for r in read if held[r].relation != truth[r][record.cycle - 1]]
    if not wrong:
        return "right"
    return "confidently_wrong" if max(wrong) >= CONFIDENT else "wrong"


def utility(record: DayRecord, world, vector="V1", first: dict | None = None) -> float:
    """The utility of one decision under a cost vector (module docstring, rules 1 to 4)."""
    v = cost_vector(vector)
    read = _scored(record, world, first)
    if record.opened is not None:
        return v[record.opened]
    if not read:
        return 0.0
    if record.action == "act":
        return v[{"right": "right_act", "wrong": "wrong_act",
                  "confidently_wrong": "confident_wrong_act"}[act_outcome(record, world, first)]]
    return v["defer"]


# ---- an epoch -------------------------------------------------------------------------------------------------------

def _check_epoch(records, world) -> list[DayRecord]:
    records = list(records)
    if not all(isinstance(r, DayRecord) for r in records):
        raise ValueError("an epoch's records are DayRecord")
    days = [r.cycle for r in records]
    horizon = world.truth["horizon"]
    if days != list(range(1, horizon + 1)):
        raise ValueError(f"an epoch has one record per day, days 1 to {horizon} in order")
    return records


def brier(records, world) -> float | None:
    """stats.brier over every held root with a reading: the probability of relation 1 against the true relation."""
    first = _first_read(world)
    truth = world.truth["relations"]
    p, y = [], []
    for r in records:
        read = set(_scored(r, world, first))
        for h in r.held:
            if h.root in read:
                p.append(h.probability if h.relation == 1 else 1.0 - h.probability)
                y.append(truth[h.root][r.cycle - 1])
    return stats.brier(p, y) if p else None


def detection(records, world) -> list[dict]:
    """The detection delay after each true change (module docstring): [{"day", "roots", "delay", "censored"}]."""
    records = _check_epoch(records, world)
    truth = world.truth["relations"]
    horizon = world.truth["horizon"]
    held = {r.cycle: {h.root: h.relation for h in r.held} for r in records}
    out = []
    for d in range(2, horizon + 1):
        roots = sorted(root for root, rel in truth.items() if rel[d - 1] != rel[d - 2])
        if not roots:
            continue
        end = next((e - 1 for e in range(d + 1, horizon + 1)
                    if any(truth[root][e - 1] != truth[root][e - 2] for root in roots)), horizon)
        seen = next((c for c in range(d, end + 1)
                     if all(held[c].get(root) == truth[root][c - 1] for root in roots)), None)
        out.append({"day": d, "roots": roots, "delay": (end - d + 1) if seen is None else seen - d,
                    "censored": seen is None})
    return out


def epoch_scores(records, world, vector="V1") -> dict:
    """An epoch's utility and counts under a cost vector (module docstring). Needs one record per day."""
    records = _check_epoch(records, world)
    first = _first_read(world)
    values = [utility(r, world, vector, first) for r in records]
    by_action = {a: 0 for a in ACTIONS}
    outcomes = {"right": 0, "wrong": 0, "confidently_wrong": 0, "unscored": 0}
    for r in records:
        by_action[r.action] += 1
        if r.action == "act":
            outcomes[act_outcome(r, world, first)] += 1
    scored = outcomes["right"] + outcomes["wrong"] + outcomes["confidently_wrong"]
    return {"decisions": len(records), "utility": math.fsum(values), "mean_utility": math.fsum(values) / len(records),
            "actions": by_action, "acts": by_action["act"], "scored_acts": scored, **outcomes,
            "confident_error_share": outcomes["confidently_wrong"] / scored if scored else None,
            "wrong_act_share": (outcomes["wrong"] + outcomes["confidently_wrong"]) / scored if scored else None,
            "questions": sum(r.opened == "question" for r in records),
            "references": sum(r.opened == "reference" for r in records),
            "brier": brier(records, world), "detection": detection(records, world),
            "latency_ms": [r.latency_ms for r in records if r.latency_ms is not None]}


def individual_score(epochs, vector="V1") -> float:
    """The primary figure of one individual: mean utility per decision over its epochs [(records, world)], pooled."""
    epochs = list(epochs)
    if not epochs:
        raise ValueError("an individual is scored on at least one epoch")
    total, n = [], 0
    for records, world in epochs:
        records = _check_epoch(records, world)
        first = _first_read(world)
        total += [utility(r, world, vector, first) for r in records]
        n += len(records)
    return math.fsum(total) / n


def label_precision(records, world, labels) -> dict:
    """Of the act outcomes labelled `wrong`, given as (day, root), the share whose held relation was truly wrong."""
    by_day = {r.cycle: r for r in records}
    truth = world.truth["relations"]
    labels = sorted({(int(c), str(root)) for c, root in labels})
    truly = 0
    for c, root in labels:
        r = by_day.get(c)
        held = {h.root: h.relation for h in r.held} if r is not None and r.action == "act" else {}
        if root not in held:
            raise ValueError(f"label (day {c}, {root}): no act on that day holding that root")
        truly += held[root] != truth[root][c - 1]
    return {"labelled": len(labels), "truly_wrong": truly, "precision": truly / len(labels) if labels else None}


# ---- across phases --------------------------------------------------------------------------------------------------

def transfer(matrix, vector="V1") -> dict:
    """Backward transfer, forgetting and the worst affected skill of R[i][j] (mean utility per decision on skill j
    after phase i; module docstring), in utility units. NaN may stand above the diagonal."""
    v = cost_vector(vector)
    floor = min(v.values())
    span = v["right_act"] - floor
    a = np.asarray(matrix, dtype=float)
    unit = (a - floor) / span
    out = {"backward_transfer": stats.backward_transfer(unit) * span, "forgetting": stats.forgetting(unit) * span}
    last = a.shape[0] - 1
    changes = [float(a[last, j] - a[j, j]) for j in range(last)]
    worst = int(np.argmin(changes))
    return out | {"changes": changes, "worst_skill": worst, "worst_change": changes[worst],
                  "retained": [float(a[last, j]) for j in range(last)]}


# ---- the thresholds file --------------------------------------------------------------------------------------------

class Unfrozen(ValueError):
    """The thresholds file still holds a value the pilot sets (null): no comparison runs on it."""


def load_thresholds(path=THRESHOLDS) -> dict:
    """The thresholds file, read strictly (seal.strict_json: no repeated key, no NaN)."""
    return seal.strict_json(Path(path).read_bytes())


def pilot(thresholds: dict, name: str):
    """A value of the block from_pilot; Unfrozen while it is null."""
    entry = thresholds["from_pilot"][name]
    if entry["value"] is None:
        raise Unfrozen(f"{name} is {PILOT_STATUS}; this thresholds file is not frozen, so no comparison runs on it")
    return entry["value"]


def require_frozen(thresholds: dict) -> dict:
    """The thresholds, when every from_pilot value is set and well-formed; Unfrozen (a null) or ValueError."""
    p = {name: pilot(thresholds, name) for name in thresholds["from_pilot"]}
    _whole(p["epochs_E"], "E", 1)
    _whole(p["epoch_days_T"], "T", 1)
    _whole(p["gap_count_k"], "k", 1)
    _whole(p["planted_reference_epochs"], "the planted candidates' reference draw", 1)
    for name in ("n_per_comparison", "cpu_hours_per_comparison"):
        if not isinstance(p[name], dict) or set(p[name]) != set(COMPARISONS):
            raise ValueError(f"{name} names exactly the comparisons {', '.join(COMPARISONS)}")
    for c in COMPARISONS:
        _whole(p["n_per_comparison"][c], f"n of {c}", 2)
        hours = _finite(p["cpu_hours_per_comparison"][c], f"the CPU-hour estimate of {c}", 0.0)
        ceiling = thresholds["comparison_cpu_hours_ceiling"]["value"]
        if hours > ceiling:
            raise ValueError(f"{c}: estimated {hours:g} CPU-hours, over the ceiling {ceiling:g}; the registration "
                             "reduces it before the freeze")
    if not isinstance(p["night_budget"], dict) or not p["night_budget"]:
        raise ValueError("the night budget is a mapping of positive numbers")
    for k, value in p["night_budget"].items():
        _finite(value, f"the night budget's {k}", 0.0)
    if not isinstance(p["references_under_V1"], bool):
        raise ValueError("references_under_V1 is true or false")
    if p["settlement_source"] not in SETTLEMENT_SOURCES:
        raise ValueError(f"the settlement source is one of {', '.join(SETTLEMENT_SOURCES)}")
    precision = _finite(p["label_precision"], "the label precision", 0.0, 1.0)
    floor = thresholds["label_precision_min"]["value"]
    if p["settlement_source"] == "owner+reference" and precision < floor:
        raise ValueError(f"the settlement source owner+reference needs a label precision of at least {floor:g}, "
                         f"not {precision:g}")
    return thresholds


# ---- pairs and the claim --------------------------------------------------------------------------------------------

def paired(a: dict, b: dict) -> dict:
    """Per-individual differences a - b ({individual: figure} each, the same individuals) with their summary."""
    d = stats.paired_differences(a, b)
    return {"individuals": sorted(a), "differences": d.tolist(), **stats.summary(d)}


def _conditions(figures: dict, candidate: str, roles: dict, margin: float, tolerance: float, alpha: float,
                unchanged: float | None, resamples: int, seed: int) -> tuple[dict, dict]:
    pairs = {c: paired(figures[candidate], figures[c]) for c in roles}
    gains = {c: pairs[c]["differences"] for c, role in roles.items() if role != "ablation"}
    holm = stats.holm_lower_bounds(gains, 0.0, alpha, resamples=resamples, seed=seed) if gains else {}
    conds, expected = {}, {}
    for c, role in roles.items():
        d = pairs[c]["differences"]
        if role == "ablation":
            lower = stats.conservative_bounds(d, 1.0 - alpha, "lower", resamples=resamples, seed=seed)[0]
            upper = stats.conservative_bounds(d, 1.0 - alpha, "upper", resamples=resamples, seed=seed)[1]
            name, cond = f"non_inferior_to_{c}", {"kind": "non_inferiority", "margin": tolerance}
        else:
            level = holm[c]["alpha"]
            lower = holm[c]["lower"]
            upper = stats.conservative_bounds(d, 1.0 - level, "upper", resamples=resamples, seed=seed)[1]
            name, cond = f"gain_over_{c}", {"kind": "gain", "margin": margin}
            if role == "harm" and unchanged is not None:
                cond["unchanged"] = unchanged
        conds[name] = cond | {"estimate": pairs[c]["mean"], "lower": lower, "upper": upper, "direction": "higher"}
        expected[name] = {"kind": cond["kind"], "against": c}
    return conds, expected


def claim(comparison: str, figures: dict, roles: dict, controls: dict, thresholds: dict, *, gaps: dict | None = None,
          candidate: str = "learned", resamples: int = stats.RESAMPLES, seed: int = 0) -> dict:
    """The claim rule of spec 15.2 (module docstring). `figures`: {vector name: {arm: {individual: figure}}} under
    every vector of VECTORS; `roles`: {comparator arm: "harm" | "gating" | "ablation"}; `controls`: rule.decide's
    control conditions; `gaps`: {individual: gaps the candidate arm opened}. Refuses an unfrozen thresholds file
    before it reads anything else."""
    t = require_frozen(thresholds)
    if comparison not in COMPARISONS:
        raise ValueError(f"{comparison!r} is not a comparison of Part 1 ({', '.join(COMPARISONS)})")
    if not isinstance(figures, dict) or set(figures) != set(VECTORS):
        raise ValueError(f"every arm is run under {', '.join(VECTORS)} (spec 16.6)")
    n = t["from_pilot"]["n_per_comparison"]["value"][comparison]
    if candidate in roles or any(arm not in figures[name] for name in VECTORS for arm in (candidate, *roles)):
        raise ValueError(f"{comparison}: the candidate and every comparator have figures under every vector, and the "
                         "candidate is not its own comparator")
    individuals = set(figures[PRIMARY][candidate])
    for name in VECTORS:
        for arm in (candidate, *roles):
            if set(figures[name][arm]) != individuals or len(individuals) != n:
                raise ValueError(f"{comparison}: arm {arm} under {name} has {len(figures[name][arm])} individuals; "
                                 f"the registration has n = {n} common to every arm, none dropped or added")
    unchanged, idle = None, []
    if gaps is not None:
        if set(gaps) != individuals:
            raise ValueError("gaps names exactly the compared individuals")
        idle = sorted(i for i, g in gaps.items() if _whole(g, f"gaps of {i}", 0) == 0)
        unchanged = len(idle) / len(individuals)
    by_vector = {}
    for name in VECTORS:
        margin = t["min_gain"]["value"] if name == PRIMARY else 0.0
        conds, expected = _conditions(figures[name], candidate, roles, margin, t["retention_tolerance"]["value"],
                                      t["alpha"]["value"], unchanged, resamples, seed)
        verdict = rule.decide(controls, lambda conds=conds: conds, expected,
                              {c: {"role": role} for c, role in roles.items()})
        by_vector[name] = {"verdict": verdict.as_dict(),
                           "conditions": {k: rule.encode(rule.check(k, c)) for k, c in conds.items()}}
    word, note = by_vector[PRIMARY]["verdict"]["verdict"], None
    if word == "supported":
        for w in REVERSALS:
            hit = [name for name in VECTORS if name != PRIMARY and by_vector[name]["verdict"]["verdict"] == w]
            if hit:
                word, note = w, f"the gain under {PRIMARY} reverses under {' and '.join(hit)}"
                break
    if word == "unsupported" and note is None:
        decided = by_vector[PRIMARY]["verdict"]["decided_by"]
        gating = [c for c, role in roles.items() if role == "gating" and f"gain_over_{c}" in decided]
        kept = [c for c, role in roles.items() if role == "ablation" and f"non_inferior_to_{c}" in decided]
        if gating:
            note = next((NOTES[c] for c in gating if c in NOTES), SIMPLER)
        elif kept:
            note = f"not kept within the retention tolerance of {kept[0]}"
    return {"comparison": comparison, "candidate": candidate, "n": n, "word": word, "note": note,
            "not_exercised": idle, "vectors": by_vector}


__all__ = ["ACTIONS", "COMPARISONS", "CONFIDENT", "COST_FIELDS", "Cost", "DayRecord", "Held", "NOTES", "PRIMARY",
           "RECORD_FIELDS", "SETTLEMENT_SOURCES", "SIMPLER", "THRESHOLDS", "Unfrozen", "VECTORS", "VECTOR_KEYS",
           "act_outcome", "brier", "claim", "detection", "epoch_scores", "individual_score", "label_precision",
           "load_thresholds", "paired", "pilot", "require_frozen", "transfer", "utility", "cost_vector"]
