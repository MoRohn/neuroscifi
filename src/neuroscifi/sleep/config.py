"""Sleep settings: the one `meta` row "sleep" (JSON), and the fixed budget table.

Setup saves an enabled row for a new individual. A missing row reads as off. A row that cannot be read as a JSON object, carries an
unknown format version, lacks a field, holds a field this version does not know, or holds a value out of range
reads as the defaults too (off): it is never used in part, and Loaded.problem names why with a fixed word (ERRORS)
so that status can say so. Reading a row never raises.

The row, written in canonical JSON (sorted keys, no spaces):
    {"version": 1, "enabled": false, "schedule": {"mon": ["23:00", "06:00"], ..., "sun": null},
     "timezone": "system", "intensity": "standard", "duration_minutes": null, "money_cap": 0.0,
     "set_by": "owner:cli", "set_at": 1800000000.0}
`schedule` holds every weekday: a start and an end in local 24-hour time ("HH:MM"), or null for no sleep that day.
`duration_minutes` null means "the intensity's minutes of work" (cap_minutes). `set_by` and `set_at` (who saved the
row, and when) are written by save() and write_row() and are absent from a dumped default. A repeated key anywhere
in the row is damage ("unreadable"): the canonical text never holds one.

load() only reads. save() and write_row() are the only writers of the row: they are called from setup, sleep/cli.py
and the console's config route, and nothing else in sleep/ writes a setting.

BUDGETS is the fixed budget table of a cycle, one row per intensity. It is a read-only constant outside every
policy, and its digest (budget_digest) is pinned by a test, so changing it is always deliberate. Sizes are in bytes (MB = 10**6),
money in dollars against the existing price model, and no intensity allows a model call in the first run.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from types import MappingProxyType

from ..instance import store
from ..instance.errors import ValidationError
from . import window

META_KEY = "sleep"
VERSION = 1
INTENSITIES = ("light", "standard", "deep")
OWNER_SET = "owner"  # the money of the deep row: the owner's money_cap
MB = 1_000_000
BUDGETS = MappingProxyType(
    {
        "light": MappingProxyType(
            {
                "minutes": 30,
                "tasks": 4,
                "requests": 200,
                "bytes": 20 * MB,
                "model_calls": 0,
                "money": 0.0,
            }
        ),
        "standard": MappingProxyType(
            {
                "minutes": 90,
                "tasks": 8,
                "requests": 400,
                "bytes": 40 * MB,
                "model_calls": 0,
                "money": 0.0,
            }
        ),
        "deep": MappingProxyType(
            {
                "minutes": 240,
                "tasks": 12,
                "requests": 400,
                "bytes": 80 * MB,
                "model_calls": 0,
                "money": OWNER_SET,
            }
        ),
    }
)
MAX_DURATION_MINUTES = 1440  # a manual window lasts at most a day
MAX_MONEY = 1000.0
MAX_BY = 64
MAX_SET_AT = 2.0**40  # seconds: a saved time beyond about the year 36 000 is damage
FIELDS = (
    "version",
    "enabled",
    "schedule",
    "timezone",
    "intensity",
    "duration_minutes",
    "money_cap",
)
RECORD = ("set_by", "set_at")
# Why a row or a value is refused, as fixed words (ValidationError's message; Loaded.problem).
ERRORS = (
    "unreadable",  # not a JSON object, or a key repeated anywhere in it
    "unknown_version",  # no version, or one this software does not know
    "unknown_field",  # a field this version does not know
    "missing_field",  # a field this version requires is absent
    "bad_enabled",  # not true or false
    "bad_schedule",  # not an object of the seven weekdays, each a [start, end] pair or null
    "bad_time",  # not a 24-hour "HH:MM"
    "empty_window",  # a day's start equals its end
    "schedule_overlap",  # a window that crosses midnight ends after the next day's window starts
    "bad_timezone",  # not "system" nor a zone name of letters, digits, "_", "+", "-" and "/" (at most 64)
    "bad_intensity",  # not one of INTENSITIES
    "bad_duration",  # not null nor a whole number of minutes from 1 to MAX_DURATION_MINUTES
    "bad_money",  # not a number of whole cents from 0 to MAX_MONEY
    "bad_record",  # set_by or set_at missing one of the pair, or not a short text and a time from 0 to MAX_SET_AT
    "bad_config",  # save() was given something that is not a SleepConfig
)
_TIME = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")
_ZONE = re.compile(r"[A-Za-z][A-Za-z0-9_+\-]*(/[A-Za-z0-9_+\-]+){0,3}")


@dataclass(frozen=True)
class SleepConfig:
    """The sleep settings; every instance holds valid values (ValidationError with a fixed word otherwise).
    duration_minutes is the duration cap: it bounds EVERY cycle, scheduled or manual ("sleep now"; its window is now
    to now plus the cap). None (the default) means the intensity's minutes of work (cap_minutes: 30, 90 or 240).
    money_cap is the deep row's money; the other intensities may spend none."""

    enabled: bool = False
    schedule: window.Schedule = window.DEFAULT_SCHEDULE
    timezone: str = window.SYSTEM
    intensity: str = "standard"
    duration_minutes: int | None = None
    money_cap: float = 0.0
    version: int = VERSION

    def __post_init__(self):
        if (
            isinstance(self.version, bool)
            or not isinstance(self.version, int)
            or self.version != VERSION
        ):
            raise ValidationError("unknown_version")
        if not isinstance(self.enabled, bool):
            raise ValidationError("bad_enabled")
        if not isinstance(self.schedule, window.Schedule):
            raise ValidationError("bad_schedule")
        if not isinstance(self.timezone, str) or not (
            self.timezone == window.SYSTEM
            or (len(self.timezone) <= 64 and _ZONE.fullmatch(self.timezone))
        ):
            raise ValidationError("bad_timezone")
        if not isinstance(self.intensity, str) or self.intensity not in INTENSITIES:
            raise ValidationError("bad_intensity")
        if self.duration_minutes is not None and (
            isinstance(self.duration_minutes, bool)
            or not isinstance(self.duration_minutes, int)
            or not 1 <= self.duration_minutes <= MAX_DURATION_MINUTES
        ):
            raise ValidationError("bad_duration")
        if (
            not store.sound_number(self.money_cap, 0, MAX_MONEY)
            or round(self.money_cap, 2) != self.money_cap
        ):
            raise ValidationError("bad_money")
        object.__setattr__(
            self, "money_cap", float(self.money_cap) + 0.0
        )  # -0.0 is 0.0


@dataclass(frozen=True)
class Loaded:
    """What the saved row reads as: the settings, and `problem`, None or the fixed word (ERRORS) that says why the
    row was not used (the settings are then the defaults: off). `set_by` and `set_at` say who saved it and when."""

    config: SleepConfig
    problem: str | None = None
    set_by: str | None = None
    set_at: float | None = None

    @property
    def damaged(self) -> bool:
        return self.problem is not None


# ---- the schedule as JSON -----------------------------------------------------------------------------------------


def _minute(text) -> int:
    found = _TIME.fullmatch(text) if isinstance(text, str) else None
    if found is None:
        raise ValidationError("bad_time")
    return int(found.group(1)) * 60 + int(found.group(2))


def _hhmm(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def schedule_from_json(raw) -> window.Schedule:
    """A schedule from its JSON form ({"mon": ["23:00", "06:00"], ..., "sun": null}, every weekday present), or
    ValidationError with a fixed word."""
    if not isinstance(raw, dict) or set(raw) != set(window.DAYS):
        raise ValidationError("bad_schedule")
    days = []
    for name in window.DAYS:
        value = raw[name]
        if value is None:
            days.append(None)
            continue
        if not isinstance(value, list) or len(value) != 2:
            raise ValidationError("bad_schedule")
        try:
            days.append(window.Span(_minute(value[0]), _minute(value[1])))
        except ValueError as exc:
            raise ValidationError(str(exc)) from None
    try:
        return window.Schedule(tuple(days))
    except ValueError as exc:
        raise ValidationError(str(exc)) from None


def schedule_to_json(schedule: window.Schedule) -> dict:
    return {
        name: None if span is None else [_hhmm(span.start), _hhmm(span.end)]
        for name, span in zip(window.DAYS, schedule.days)
    }


# ---- the row --------------------------------------------------------------------------------------------------------


def dump(cfg: SleepConfig, *, by: str | None = None, at: float | None = None) -> str:
    """The row's text for `cfg`, in canonical JSON; with `by` and `at` when both are given."""
    row = {
        "version": cfg.version,
        "enabled": cfg.enabled,
        "schedule": schedule_to_json(cfg.schedule),
        "timezone": cfg.timezone,
        "intensity": cfg.intensity,
        "duration_minutes": cfg.duration_minutes,
        "money_cap": cfg.money_cap,
    }
    if by is not None or at is not None:
        _check_record(by, at)
        row |= {"set_by": by, "set_at": float(at)}
    return json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _check_record(by, at) -> None:
    if not (
        isinstance(by, str) and 0 < len(by) <= MAX_BY and by.isprintable()
    ) or not store.sound_number(at, 0, MAX_SET_AT):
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
        return Loaded(SleepConfig())
    try:
        raw = json.loads(text, object_pairs_hook=_unique)
    except (TypeError, ValueError, RecursionError):
        return Loaded(SleepConfig(), "unreadable")
    if not isinstance(raw, dict):
        return Loaded(SleepConfig(), "unreadable")
    try:
        return _read(raw)
    except ValidationError as exc:
        return Loaded(SleepConfig(), str(exc))


def _read(raw: dict) -> Loaded:
    version = raw.get("version")
    if isinstance(version, bool) or not isinstance(version, int) or version != VERSION:
        raise ValidationError("unknown_version")
    if set(raw) - set(FIELDS) - set(RECORD):
        raise ValidationError("unknown_field")
    if set(FIELDS) - set(raw):
        raise ValidationError("missing_field")
    if any(name in raw for name in RECORD):
        if not all(name in raw for name in RECORD):
            raise ValidationError("bad_record")
        _check_record(raw["set_by"], raw["set_at"])
    cfg = SleepConfig(
        enabled=raw["enabled"],
        schedule=schedule_from_json(raw["schedule"]),
        timezone=raw["timezone"],
        intensity=raw["intensity"],
        duration_minutes=raw["duration_minutes"],
        money_cap=raw["money_cap"],
        version=version,
    )
    if "set_by" in raw:
        return Loaded(cfg, None, raw["set_by"], float(raw["set_at"]))
    return Loaded(cfg)


def load(db) -> Loaded:
    """The saved settings (read only). Never raises on the row's content."""
    row = db.execute("SELECT value FROM meta WHERE key=?", (META_KEY,)).fetchone()
    return parse(
        None if row is None else row[0]
    )  # meta.value is NOT NULL: None is no row


def write_row(db, cfg: SleepConfig, now: float, *, by: str) -> None:
    """Write `cfg` as the row, with who saved it (`by`, e.g. "owner:cli", "owner:console") and when (`now`), and bump
    the state version, INSIDE the caller's write transaction (store.write): so a caller can change the setting and
    do what goes with it (request an open cycle's cancel when sleep is turned off) in one transaction. Called
    from setup, sleep/cli.py and the console's config route. RuntimeError when no transaction is open;
    ValidationError("bad_config") when `cfg` is not a SleepConfig, ("bad_record") for a bad `by` or `now`, raised
    before anything is written."""
    if not db.in_transaction:
        raise RuntimeError(
            "write_row needs the caller's write transaction (store.write)"
        )
    if not isinstance(cfg, SleepConfig):
        raise ValidationError("bad_config")
    text = dump(cfg, by=by, at=now)
    db.execute(
        "INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (META_KEY, text),
    )
    store.bump_state_version(db)


def save(db, cfg: SleepConfig, now: float, *, by: str) -> Loaded:
    """write_row in a short transaction of its own (the caller holds none); returns what the row now reads as. Called
    from setup, sleep/cli.py and the console's config route. On ValidationError nothing is written."""
    with store.write(db):
        write_row(db, cfg, now, by=by)
    return load(db)


def cap_minutes(cfg: SleepConfig) -> int:
    """The duration cap of every cycle under `cfg`, in minutes: duration_minutes, or the intensity's minutes of work
    when it is None."""
    if cfg.duration_minutes is not None:
        return cfg.duration_minutes
    return BUDGETS[cfg.intensity]["minutes"]


# ---- budgets ---------------------------------------------------------------------------------------------------------


def budget(cfg: SleepConfig) -> dict:
    """The budget of a cycle under `cfg`: its intensity's row of BUDGETS, with the deep row's money read as the
    owner's money_cap. A new dict: the caller may store it."""
    row = dict(BUDGETS[cfg.intensity])
    if row["money"] == OWNER_SET:
        row["money"] = cfg.money_cap
    return row


def budget_digest() -> str:
    """SHA-256 of BUDGETS in canonical JSON: a test pins it, so the table changes only on purpose."""
    table = {name: dict(row) for name, row in BUDGETS.items()}
    text = json.dumps(table, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
