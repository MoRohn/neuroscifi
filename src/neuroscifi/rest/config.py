"""Rest settings: the one `meta` row "rest" (JSON). No row reads as off. A row that is not a JSON object, repeats a key,
has another version, lacks a field, holds an unknown one or a value out of range reads as off as a whole, and
Loaded.problem names why with a fixed word (ERRORS). Reading a row never raises.

    {"v": 2, "enabled": false, "idle": true, "mode": "adaptive", "gap_minutes": 30, "min_gap_minutes": 15,
     "observe": true, "scripted": false, "trial_operations": 400, "research_tasks": 2, "method_changes": false,
     "set_by": "owner:cli", "set_at": 1800000000.0}

`method_changes` is a choice of its own (L28): turning Rest on leaves it as it is, and `nsf rest methods on` alone turns it
on. Version 1 of the row wrote `true` for everyone, unasked, so that field of it reads as false; the rest of it stands.

`write_row` is the row's only writer; it runs in the caller's transaction, and with `enabled` or `observe` false it takes
the last events and the watch row with it (observe.clear), so that turning Rest off leaves no exact time behind.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace
import json

from ..instance import store
from ..instance.errors import ValidationError

META_KEY = "rest"
VERSION = 2
MODES = ("adaptive", "fixed")
SWITCHES = ("enabled", "idle", "observe", "scripted", "method_changes")
RANGES = {"gap_minutes": (15, 720), "min_gap_minutes": (15, 720), "trial_operations": (0, 2000), "research_tasks": (0, 6)}
RECORD = ("set_by", "set_at")
ERRORS = (
    "unreadable",          # not a JSON object, or a key repeated in it
    "unknown_version",     # no version, or one this software does not know
    "unknown_field", "missing_field",
    "bad_type",            # a switch that is not true or false, a number that is not whole, an unknown mode
    "out_of_range",
    "min_above_gap",       # min_gap_minutes over gap_minutes
    "bad_record",          # who saved it, or when, is missing or malformed
)


@dataclass(frozen=True)
class RestConfig:
    """The settings; every instance holds valid values (ValidationError with a fixed word otherwise)."""

    enabled: bool = False           # the scheduled learning process may run
    idle: bool = True               # Rest may work in a gap; False with `enabled`: in Sleep only
    mode: str = "adaptive"          # how the entry time is chosen
    gap_minutes: int = 30           # the fixed delay; in adaptive mode the fallback
    min_gap_minutes: int = 15       # adaptive entry is never earlier
    observe: bool = True            # keep the coarse gap history
    scripted: bool = False          # every gap of this profile is labelled scripted
    trial_operations: int = 400     # sandbox operations per local day, over Rest, Sleep and the hourly pass while Rest is on
    research_tasks: int = 2         # research tasks growth may submit in 24 hours
    method_changes: bool = False    # the ways of learning may themselves change (growth/loop.py), with `enabled` only

    def __post_init__(self):
        if not all(isinstance(getattr(self, name), bool) for name in SWITCHES) or self.mode not in MODES:
            raise ValidationError("bad_type")
        for name, (low, high) in RANGES.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValidationError("bad_type")
            if not low <= value <= high:
                raise ValidationError("out_of_range")
        if self.min_gap_minutes > self.gap_minutes:
            raise ValidationError("min_above_gap")


FIELDS = tuple(f.name for f in fields(RestConfig))


@dataclass(frozen=True)
class Loaded:
    """What the row reads as: the settings, `problem` (None, or why the row was not used: the settings are then off),
    and who saved it and when."""

    config: RestConfig
    problem: str | None = None
    set_by: str | None = None
    set_at: float | None = None


def _record(by, at) -> None:
    if not (isinstance(by, str) and 0 < len(by) <= 64 and by.isprintable()) or not store.sound_number(at, 0, 2.0**40):
        raise ValidationError("bad_record")


def _unique(pairs) -> dict:
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("repeated key")
    return out


def dump(cfg: RestConfig, *, by: str, at: float) -> str:
    """The row's text, in canonical JSON."""
    _record(by, at)
    return json.dumps({"v": VERSION, **asdict(cfg), "set_by": by, "set_at": float(at)}, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def parse(text) -> Loaded:
    """What a saved row's text reads as (None: no row). Never raises."""
    if text is None:
        return Loaded(RestConfig())
    try:
        raw = json.loads(text, object_pairs_hook=_unique)
        if not isinstance(raw, dict):
            raise ValueError("not an object")
    except (TypeError, ValueError, RecursionError):
        return Loaded(RestConfig(), "unreadable")
    try:
        if raw.get("v") not in (1, VERSION) or isinstance(raw["v"], bool):
            raise ValidationError("unknown_version")
        if set(raw) - {"v", *FIELDS, *RECORD}:
            raise ValidationError("unknown_field")
        if set(FIELDS) - set(raw):
            raise ValidationError("missing_field")
        _record(raw.get("set_by"), raw.get("set_at"))
        cfg = RestConfig(**{name: raw[name] for name in FIELDS})
        return Loaded(cfg if raw["v"] == VERSION else replace(cfg, method_changes=False), None, raw["set_by"],
                      float(raw["set_at"]))
    except ValidationError as exc:
        return Loaded(RestConfig(), str(exc))


def load(db) -> Loaded:
    """The saved settings (read only)."""
    row = db.execute("SELECT value FROM meta WHERE key=?", (META_KEY,)).fetchone()
    return parse(None if row is None else row[0])


def write_row(db, cfg: RestConfig, now: float, *, by: str) -> None:
    """Write the row, with who saved it and when, and bump the state version, inside the caller's write transaction."""
    from . import observe

    if not db.in_transaction:
        raise RuntimeError("write_row needs the caller's write transaction (store.write)")
    if not isinstance(cfg, RestConfig):
        raise ValidationError("bad_type")
    db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (META_KEY, dump(cfg, by=by, at=now)))
    if not (cfg.enabled and cfg.observe):
        observe.clear(db)
    store.bump_state_version(db)
