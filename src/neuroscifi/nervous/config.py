"""The `meta` row `nervous` (NERVOUS SPEC section 5): parse, dump, load, `write_row` (owner), `write_regulated`
(regulation).

It follows learning/config.py: a frozen dataclass validated in `__post_init__`; `parse` never raises and returns
`Loaded(config, problem, set_by, set_at)`; the row is canonical JSON with `set_by` and `set_at`; a key repeated
anywhere in it is damage (`unreadable`); `problem` is one of ERRORS. An absent row means the defaults with no problem.
A row that cannot be read means the defaults with `problem` set, and while `problem` is set everything nervous is
inert (SPEC 5.3: `authority.decide` refuses `settings_unreadable` for every operation, kind choice never offers `act`,
the Sleep steps and the background pass do nothing).

Every field is required in a row: there are no optional fields in version 1. `regulation_frozen` (lane N10) is the
owner's global freeze of regulation (nervous/regulation.py): while it is true regulation writes nothing (no change is
made, and a change in force stays in force, unsettled, until the freeze ends); only the owner writes it, as every
field outside REGULATED_FIELDS.

Writers. `write_row(db, cfg, now, *, by)` takes `by` in OWNER_WRITERS (`owner_cli`: `nsf nervous ...`; `owner_setup`:
`nsf setup`), must be called inside the caller's write transaction, and bumps the state version.
`write_regulated(db, field, value, now, *, policy_id)` changes one field of REGULATED_FIELDS that the owner has not
pinned, inside the caller's transaction (regulation writes its policy row in the same one), with `set_by =
"regulation:<policy id>"`; it refuses a pinned field, a value out of bounds and a damaged row with Conflict naming the
ERRORS word. Only `nervous/cli.py` and `setup_cli.py` call `write_row`, and only `nervous/regulation.py` calls
`write_regulated` (tests/nervous/test_nervous_boundaries.py). Console, Pocket, voice and MCP have no route that
writes the row.

The row is carried through a restore as the live file holds it, damaged or not (instance/checkpoints.py
CARRIED_ROWS): a stop, a tighter budget or a damaged row reads the same in a restored copy.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field, fields, replace
from types import MappingProxyType

from ..instance import store
from ..instance.errors import Conflict, ValidationError
from . import vocab

META_KEY = "nervous"
VERSION = 1
OWNER_WRITERS = ("owner_cli", "owner_setup")          # write_row's `by` (vocab.GRANT_WRITERS)
REGULATION_BY = re.compile(r"regulation:" + vocab.ID_PREFIXES["policy"] + r"[0-9a-f]{32}")
MAX_SET_AT = 2.0**40
REPLAY_KEYS = ("failure", "novelty", "recency")
# The bounds of section 5.1: an int field's (least, most), a float field's (least, most).
INTS = MappingProxyType({"max_steps": (1, 200), "max_seconds": (10, 3600), "max_tokens": (0, 200_000),
                         "max_rounds": (1, 60), "max_replans": (0, 3), "daily_tasks": (0, 500),
                         "capture_days": (1, 30), "capture_bytes": (2**20, 2**31), "episodes_max": (100, 100_000),
                         "skill_k": (3, 10), "trial_variants": (3, 20), "retention_half_life_days": (14, 365),
                         "night_operations_cap": (0, 200), "night_operations": (0, 200),
                         "max_open_action_questions": (0, 20)})      # AMENDMENTS E3 (lane N6)
FLOATS = MappingProxyType({"exploration_share": (0.0, 0.30), "promotion_floor": (0.60, 0.95)})
DEFAULT_REPLAY_WEIGHTS = MappingProxyType({"failure": 0.5, "novelty": 0.3, "recency": 0.2})
FIELDS = ("version", "halted", "origins", "promotion", "reflexes", "max_steps", "max_seconds", "max_tokens",
          "max_rounds", "max_replans", "daily_tasks", "capture_days", "capture_bytes", "episodes_max",
          "exploration_share", "skill_k", "promotion_floor", "trial_variants", "replay_weights",
          "retention_half_life_days", "night_operations_cap", "night_operations", "pinned", "mesh_address",
          "max_open_action_questions", "regulation_frozen")
RECORD = ("set_by", "set_at")
# Why a row or a value is refused, as fixed words (ValidationError's and Conflict's message; Loaded.problem).
ERRORS = ("unreadable", "unknown_version", "unknown_field", "missing_field",
          *(f"bad_{name}" for name in FIELDS if name != "version"), "bad_record", "bad_config", "pinned")


def _int(value, name):
    least, most = INTS[name]
    if isinstance(value, bool) or not isinstance(value, int) or not least <= value <= most:
        raise ValidationError(f"bad_{name}")
    return value


def _float(value, name):
    least, most = FLOATS[name]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or not least <= value <= most:
        raise ValidationError(f"bad_{name}")
    return float(value)


def _bool(value, name):
    if not isinstance(value, bool):
        raise ValidationError(f"bad_{name}")
    return value


def _words(value, words, name, most):
    """A list of distinct words of `words` (at most `most`), as a tuple in `words`' order."""
    if not isinstance(value, (list, tuple)) or len(value) > most or len(set(value)) != len(value) \
            or not all(isinstance(w, str) and w in words for w in value):
        raise ValidationError(f"bad_{name}")
    return tuple(w for w in words if w in value)


def _weights(value):
    if not isinstance(value, (dict, MappingProxyType)) or set(value) != set(REPLAY_KEYS):
        raise ValidationError("bad_replay_weights")
    out = {}
    for key in REPLAY_KEYS:
        w = value[key]
        if isinstance(w, bool) or not isinstance(w, (int, float)) or not math.isfinite(w) or not 0 <= w <= 1:
            raise ValidationError("bad_replay_weights")
        out[key] = float(w)
    if abs(sum(out.values()) - 1.0) > 1e-9:
        raise ValidationError("bad_replay_weights")
    return MappingProxyType(out)


_HOST = re.compile(r"(?:\[[0-9A-Fa-f:.]{2,45}\]|[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?)")


def _address(value):
    """`host:port` with port 1024-65535 (an IPv6 host in brackets), or None."""
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > 262:
        raise ValidationError("bad_mesh_address")
    host, sep, port = value.rpartition(":")
    if not sep or not _HOST.fullmatch(host) or not port.isdigit() or port != str(int(port)) \
            or not 1024 <= int(port) <= 65535:
        raise ValidationError("bad_mesh_address")
    return value


@dataclass(frozen=True)
class NervousConfig:
    """The nervous settings; every instance holds valid values (ValidationError with an ERRORS word otherwise)."""

    halted: bool = False
    origins: tuple = vocab.GRANT_ORIGINS
    promotion: str = "owner"
    reflexes: bool = True
    max_steps: int = 30
    max_seconds: int = 300
    max_tokens: int = 24000
    max_rounds: int = 16
    max_replans: int = 1
    daily_tasks: int = 50
    capture_days: int = 7
    capture_bytes: int = 268_435_456
    episodes_max: int = 5000
    exploration_share: float = 0.10
    skill_k: int = 3
    promotion_floor: float = 0.80
    trial_variants: int = 5
    replay_weights: MappingProxyType = field(default_factory=lambda: DEFAULT_REPLAY_WEIGHTS)
    retention_half_life_days: int = 60
    night_operations_cap: int = 0
    night_operations: int = 0
    pinned: tuple = ()
    mesh_address: str | None = None
    max_open_action_questions: int = 3        # open `web:action:` questions at most (AMENDMENTS E3, intake)
    regulation_frozen: bool = False           # the owner's freeze of regulation (lane N10): no policy change at all
    version: int = VERSION

    def __post_init__(self):
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version != VERSION:
            raise ValidationError("unknown_version")
        _bool(self.halted, "halted")
        object.__setattr__(self, "origins", _words(self.origins, vocab.GRANT_ORIGINS, "origins", 6))
        if not isinstance(self.promotion, str) or self.promotion not in vocab.PROMOTION_POLICIES:
            raise ValidationError("bad_promotion")
        _bool(self.reflexes, "reflexes")
        _bool(self.regulation_frozen, "regulation_frozen")
        for name in INTS:
            _int(getattr(self, name), name)
        for name in FLOATS:
            object.__setattr__(self, name, _float(getattr(self, name), name))
        object.__setattr__(self, "replay_weights", _weights(self.replay_weights))
        if self.night_operations > self.night_operations_cap:
            raise ValidationError("bad_night_operations")
        object.__setattr__(self, "pinned", _words(self.pinned, vocab.REGULATED_FIELDS, "pinned",
                                                  len(vocab.REGULATED_FIELDS)))
        _address(self.mesh_address)

    def as_row(self) -> dict:
        """The fields as the row holds them (lists and objects as JSON values)."""
        out = {}
        for f in fields(self):
            value = getattr(self, f.name)
            out[f.name] = list(value) if isinstance(value, tuple) else dict(value) \
                if isinstance(value, MappingProxyType) else value
        return out


@dataclass(frozen=True)
class Loaded:
    """What the saved row reads as: the settings and `problem`, None or the ERRORS word that says why the row was not
    used (the settings are then the defaults, and everything nervous is inert). `set_by` and `set_at` say who saved
    it and when."""

    config: NervousConfig
    problem: str | None = None
    set_by: str | None = None
    set_at: float | None = None

    @property
    def inert(self) -> bool:
        """Whether nothing nervous may act: the row is damaged, or the owner stopped it."""
        return self.problem is not None or self.config.halted


def _check_record(by, at) -> None:
    if not (isinstance(by, str) and (by in OWNER_WRITERS or REGULATION_BY.fullmatch(by))) \
            or not store.sound_number(at, 0, MAX_SET_AT):
        raise ValidationError("bad_record")


def dump(cfg: NervousConfig, *, by: str | None = None, at: float | None = None) -> str:
    """The row's text for `cfg`, in canonical JSON; with `by` and `at` when both are given."""
    if not isinstance(cfg, NervousConfig):
        raise ValidationError("bad_config")
    row = cfg.as_row()
    if by is not None or at is not None:
        _check_record(by, at)
        row |= {"set_by": by, "set_at": float(at)}
    return json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _unique(pairs) -> dict:
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("repeated key")
        out[key] = value
    return out


def parse(text) -> Loaded:
    """What a saved row's text reads as (None: no row, the defaults with no problem). Never raises."""
    if text is None:
        return Loaded(NervousConfig())
    try:
        raw = json.loads(text, object_pairs_hook=_unique)
    except (TypeError, ValueError, RecursionError):
        return Loaded(NervousConfig(), "unreadable")
    if not isinstance(raw, dict):
        return Loaded(NervousConfig(), "unreadable")
    try:
        return _read(raw)
    except ValidationError as exc:
        return Loaded(NervousConfig(), str(exc))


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
    cfg = NervousConfig(**{name: raw[name] for name in FIELDS})
    if "set_by" in raw:
        return Loaded(cfg, None, raw["set_by"], float(raw["set_at"]))
    return Loaded(cfg)


def load(db) -> Loaded:
    """The saved settings (read only). Never raises on the row's content."""
    row = db.execute("SELECT value FROM meta WHERE key=?", (META_KEY,)).fetchone()
    return parse(None if row is None else row[0])


def _write(db, text) -> None:
    db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (META_KEY, text))
    store.bump_state_version(db)


def write_row(db, cfg: NervousConfig, now: float, *, by: str) -> None:
    """Write `cfg` as the row, with who saved it (`by`, one of OWNER_WRITERS) and when (`now`), and bump the state
    version, INSIDE the caller's write transaction (store.write). RuntimeError when no transaction is open;
    ValidationError("bad_config") when `cfg` is not a NervousConfig, ("bad_record") for a bad `by` or `now`, raised
    before anything is written."""
    if not db.in_transaction:
        raise RuntimeError("write_row needs the caller's write transaction (store.write)")
    if not isinstance(cfg, NervousConfig):
        raise ValidationError("bad_config")
    if by not in OWNER_WRITERS:
        raise ValidationError("bad_record")
    old = load(db)
    _write(db, dump(cfg, by=by, at=now))
    from ..instance import learning_gate        # Day 1 package 8: a regulated field the owner set is its new anchor
    learning_gate.owner_set(db, old.config if old.problem is None else None, cfg)


def write_regulated(db, field_name: str, value, now: float, *, policy_id: str) -> Loaded:
    """Change one field of REGULATED_FIELDS that the owner has not pinned, INSIDE the caller's write transaction,
    with `set_by = "regulation:<policy id>"`; returns what the row now reads as. ValidationError("unknown_field") for
    a field regulation may not move; Conflict("pinned") for a pinned one, Conflict(<the ERRORS word>) for a value out
    of bounds or a row that cannot be read (regulation never repairs or overwrites a damaged row), raised before
    anything is written."""
    if not db.in_transaction:
        raise RuntimeError("write_regulated needs the caller's write transaction (store.write)")
    if field_name not in vocab.REGULATED_FIELDS:
        raise ValidationError("unknown_field")
    by = f"regulation:{policy_id}"
    if not isinstance(policy_id, str) or not REGULATION_BY.fullmatch(by):
        raise ValidationError("bad_record")
    loaded = load(db)
    if loaded.problem is not None:
        raise Conflict(loaded.problem)
    if field_name in loaded.config.pinned:
        raise Conflict("pinned")
    try:
        cfg = replace(loaded.config, **{field_name: value})
    except ValidationError as exc:
        raise Conflict(str(exc)) from None
    _write(db, dump(cfg, by=by, at=now))
    return load(db)


__all__ = ["META_KEY", "VERSION", "ERRORS", "FIELDS", "OWNER_WRITERS", "NervousConfig", "Loaded", "dump", "parse",
           "load", "write_row", "write_regulated"]
