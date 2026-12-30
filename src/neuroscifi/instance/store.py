"""Open, create and describe one persistent individual (one SQLite file).

Contract shared by every instance module:
- `connect(path)` returns a connection with foreign keys, WAL, secure_delete and a busy timeout.
- Writers wrap mutations in `with write(db):` (BEGIN IMMEDIATE ... COMMIT) and call
  `bump_state_version(db)` exactly once per committed logical change.
- Time is always passed in explicitly (`now`, seconds since the epoch) so tests control the clock.
- Configuration and the birth record are written at creation and read through `config(db)` and `birth(db)`.
  The birth record never changes; `set_config(db, changes)` changes the few settings the owner may change later.
"""
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, fields
import glob
import json
import logging
import math
import os
import re
from pathlib import Path
import shutil
import sys
import sqlite3
import time
import uuid

from .. import __version__
from .errors import Conflict, InstanceError, NotFound, ValidationError, WritesPaused, failure_kind
from .schema import SCHEMA_VERSION, migrate

log = logging.getLogger(__name__)

THERMAL_ZONES = "/sys/class/thermal/thermal_zone*/temp"  # millidegrees Celsius, one file per zone
DEFAULT_DB_ENV = "NSF_DB"
DEFAULT_DB = "neuroscifi.sqlite"
GATE_V1 = {
    "version": "gate-v1",
    "validation_tolerance": 0.02,
    "pack_candidates": {"degrees": [2, 3, 4, 6, 12], "bits": [4, 8]},
    "min_heldout_gain": 0.0,
    "retention_tolerance": 0.10,
    "byte_budget": 4096,
    "unknown_context_ratio": 3.0,
    "recall_history": 12,
}
# gate-v1 with the two optional parts of rules.py: the graph the edge-exchange learner fitted is a candidate beside the
# cuts of the dense fit, and the tolerance is measured against the better of the two learners. Same thresholds, same
# byte budget. Where the dense learner is the better one it chooses what gate-v1 chooses; where it is not (many
# populations) it packs the sparse learner's graph instead of a cut of a fit that failed.
BEST_LEARNER_V1 = {
    **GATE_V1,
    "version": "best-learner-v1",
    "pack_candidates": {"degrees": list(GATE_V1["pack_candidates"]["degrees"]),
                        "bits": list(GATE_V1["pack_candidates"]["bits"]), "learned_sparse": True},
    "pack_reference": "best_learner",
}
# What a new individual is born with, in this order: candidates are learned under the last one (rules.latest), and
# gate-v1 stays on record as the exam every individual born before best-learner-v1 started with. An individual born
# earlier keeps exactly the rules it has; its owner adopts a built-in rule with
# `nsf graph rules add --builtin best-learner-v1 --owner-approved` (cli_graphs.py).
BIRTH_RULES = (GATE_V1, BEST_LEARNER_V1)
BUILTIN_RULES = {rule["version"]: rule for rule in BIRTH_RULES}
PRIORS = {
    "state_prior": "uniform over mechanism, per-camera-root alignment and per-partner convention bits",
    "camera_reading_error": 0.10,
    "word_reading_error": 0.10,
    "reference_root_flip_probability": 0.15,
    "reference_reading_error": 0.10,
}


@dataclass(frozen=True)
class InstanceConfig:
    evidence_ttl_seconds: int = 7 * 86400   # short default lifetime for unpromoted evidence
    max_evidence_rows: int = 1_000_000      # regulation: pause new writes beyond this
    min_free_bytes: int = 64 * 1024 * 1024  # regulation: pause new writes below this free space
    ask_budget_per_epoch: int = 3           # executive interruption budget
    # The budget's rolling window: questions asked in an epoch longer ago than this no longer count, so a long-lived
    # epoch can ask again. 0 = the whole epoch (the rule before the window existed: the budget never refills).
    ask_budget_window_seconds: float = 7 * 86400
    # Consolidation (ADR-044): when a learning event's lifetime ends, what it taught (its place in the journal, its
    # channel and root, the corrected reading, its sample id) stays as a consolidated reading, so beliefs outlive
    # their raw events. False = an expired event leaves nothing, as before schema 14; readings consolidated earlier
    # keep counting until they are forgotten.
    consolidation: bool = True
    # The most consolidated readings the file keeps (ADR-044; every reading counts, a later copy of a sample too).
    # At the limit the sweep stops adding readings: expiring learning events leave nothing, as before schema 14, and
    # the sweep, `nsf regulation`, `nsf birth` and the console say so; from CONSOLIDATION_WARN_SHARE of it they warn.
    # It never deletes a reading: lowering it below what is kept only stops further consolidation. 0 = no limit.
    max_consolidated_rows: int = 1_000_000
    max_thermal_celsius: float | None = None  # regulation: pause new writes above this temperature (None = off)
    # The graph-rule migration (graph_migration.py, ADR-047): at the next open, an individual whose newest scoring
    # rule is still gate-v1 adopts best-learner-v1, and an active graph that predicts worse than no graph is archived.
    # Both are recorded and `nsf graph migration undo --owner-approved` reverses them. False before that open = the
    # file is left as it is (the owner opts out with `nsf config --no-graph-rule-migration`, which never migrates).
    graph_rule_migration: bool = True
    # The imagined store (ADR-049, schema 17): content the system produced itself that is not evidence (simulation,
    # speculation, inference). At most this many records are kept (the oldest goes first; 0 = none may be stored), each
    # for at most this long. Nothing writes to the store by default; these bound whatever mechanism does.
    max_imagined_rows: int = 1000
    imagined_lifetime_seconds: float = 7 * 86400
    # The owner's one switch for everything done unasked (background.py, ADR-050): on = background research,
    # monitors, refreshes and idle investigations are held; work the owner asks for is not. Off by default.
    quiet: bool = False
    # ADR-051 (lane I). internal_state_history: the research worker appends a compact sample of the internal-state
    # record (numbers only) to <db>.resources/internal-state.jsonl every 30 s (internal_state.py).
    # predictive_regulation: policy.background_gate also refuses NEW background research while resources/forecast.py
    # forecasts memory
    # headroom under the critical line, or a regular voice session, within its horizon; it never touches owner work.
    # "shadow" (ADR-058): the gate decides as with it off and the forecast's verdict is only recorded, to be settled
    # against the host's memory (resources/shadow.py, `nsf internal-state --shadow-report`).
    # executive_rule: the executive's rule version (store.RULE_VERSIONS; the owner adopts one. A released version is
    # never edited; information-v1 was amended once before it was released: review1b N4).
    # decision_information: `nsf decide` shows each question's exact expected information gain and whether the
    # decision rests on a matched earlier setup (information.py); display only.
    internal_state_history: bool = True
    predictive_regulation: bool | str = False
    executive_rule: str = "rules-v1"
    decision_information: bool = True
    # Imagination (ADR-052): answers computed on a private in-memory copy of this file (instance/imagine.py), never
    # written to it. Each switch is the owner's: what-ifs on the beliefs and the comparison of possible questions,
    # multi-step forecasts from an active graph, leave-one-out retrospection, and scenario records for the Web
    # Cortex's predictions (webcortex/scenarios.py; the only one that writes, and only to the imagined store: off by
    # default). A copy is refused above imagine_max_bytes; imagine_max_seconds is checked once the one-step copy ends
    # and stops the work on the copy.
    imagine_what_if: bool = True
    imagine_forecast: bool = True
    imagine_retrospect: bool = True
    imagine_scenarios: bool = False
    imagine_max_seconds: float = 10.0
    imagine_max_bytes: int = 512 * 1024 * 1024
    # Selective broadcast (broadcast.py, ADR-053): which findings reach the other subsystems (owner question,
    # Presence, Pocket push). "off" (default) = as before; "log" = as before plus a logged salience decision per
    # finding; "on" = only findings at or above broadcast_threshold (and within broadcast.MAX_PER_HOUR) go out.
    broadcast: str = "off"
    broadcast_threshold: float = 0.5
    # The artifact store (OMNIMIND, ADR-071; artifacts/store.py): the largest file `nsf artifact add` keeps, the most
    # bytes the store beside this file (<stem>.artifacts.sqlite) may hold in all, and the external adapters (entry
    # points of neuroscifi.artifact_adapters) the owner approved; none by default, and an unnamed one is never loaded.
    # Explicit owner commands only: nothing stores an artifact unasked.
    artifact_max_bytes: int = 64 * 1024 * 1024
    artifact_store_max_bytes: int = 2 * 1024 ** 3
    artifact_adapters: list = field(default_factory=list)
    # Learning the form of a result from outcomes (OMNIMIND lane L, ADR-078; artifacts/learn.py): "off" (default)
    # records nothing and changes nothing; "record" keeps the owner's reactions to made forms and the independent
    # check's verdicts, and changes nothing; "apply" also hands what was learned to the planner.
    form_learning: str = "off"
    # The owner console's "Made and kept" view (OMNIMIND lane U, ADR-079; console/artifacts.py): on by default, it
    # shows what the owner already kept or made through `nsf artifact` and makes from kept artifacts on the owner's
    # request (it changes nothing that exists); upload of new files from the console is a new way for bytes to enter,
    # so it is off until the owner turns it on.
    console_artifacts: bool = True
    console_artifact_upload: bool = False
    # The Metaplastic Cognitive System's observation (docs/mcs/ARCHITECTURE.md 15, Wave 1): on, the prediction ledger
    # records the change alarms and epoch matches the executive asks about (mcs_predictions); off (the default), no
    # MCS row is written and nothing computes differently. Only the owner turns it on; `nsf setup` never does.
    mcs_observe: bool = False
    # M1's mode (docs/mcs/ARCHITECTURE.md 15, Wave 4): "off" (the default: nothing is diagnosed, proposed or changed),
    # "shadow" or "propose". "apply" (the system approving its own supported proposals) is refused by set_config
    # until Wave 5 closes (12.3). A damaged value reads as "off". Only the owner sets it; `nsf setup` never does.
    mcs_plasticity: str = "off"

    @classmethod
    def from_json(cls, text):
        raw = json.loads(text)
        if not isinstance(raw, dict):
            raise ValueError("the settings are not a JSON object")
        known = {f.name for f in fields(cls)}
        values = {k: v for k, v in raw.items() if k in known}
        # Never on by truthiness: a saved value that is not a JSON boolean (a hand-edited "no", a 1) reads as off,
        # the reading that cannot keep data an owner opted out of. setting_problems() reports it.
        if not isinstance(values.get("consolidation", True), bool):
            values["consolidation"] = False
        # The same for the graph-rule migration: a damaged value never changes an individual's rules or graphs.
        if not isinstance(values.get("graph_rule_migration", True), bool):
            values["graph_rule_migration"] = False
        # Quiet the other way round: a damaged value holds background work, the reading that cannot run work the
        # owner may have stopped.
        if not isinstance(values.get("quiet", False), bool):
            values["quiet"] = True
        # ADR-051: a damaged value reads as the behaviour before these settings existed (no history kept, no
        # predictive holds, the first rule version).
        for name in ("internal_state_history", "predictive_regulation", "decision_information"):
            if name in values and not isinstance(values[name], bool) and not (
                    name == "predictive_regulation" and values[name] == "shadow"):      # ADR-058's third value
                values[name] = False
        if "executive_rule" in values and not _SETTABLE["executive_rule"](values["executive_rule"]):
            del values["executive_rule"]
        # A limit that is not a whole number from 0 up (a hand-edited "none", a -1, true) is not a limit: the default
        # stands, never "no limit" by accident. setting_problems() reports it.
        if "max_consolidated_rows" in values and not _row_limit(values["max_consolidated_rows"]):
            del values["max_consolidated_rows"]
        # The imagined store's bounds: a damaged value reads as the default, never as "unbounded".
        for name in ("max_imagined_rows", "imagined_lifetime_seconds"):
            if name in values and not _SETTABLE[name](values[name]):
                del values[name]
        # Imagination (ADR-052): a damaged switch reads as off (nothing is computed or written), a damaged bound as
        # its default.
        for name in IMAGINE_SWITCHES:
            if name in values and not isinstance(values[name], bool):
                values[name] = False
        for name in ("imagine_max_seconds", "imagine_max_bytes"):
            if name in values and not _SETTABLE[name](values[name]):
                del values[name]
        # Selective broadcast: a damaged value reads as the default (off; threshold 0.5), the reading that changes
        # nothing about what reaches the owner.
        for name in ("broadcast", "broadcast_threshold"):
            if name in values and not _SETTABLE[name](values[name]):
                del values[name]
        # The artifact store: a damaged bound reads as its default, a damaged adapter list as none approved (nothing
        # external is loaded on a value the owner cannot have set).
        for name in ARTIFACT_SETTINGS:
            if name in values and not _SETTABLE[name](values[name]):
                del values[name]
        if "artifact_adapters" in values:
            values["artifact_adapters"] = list(values["artifact_adapters"])
        # MCS observation: a damaged value reads as off (no MCS row is written), as a damaged imagination switch does.
        if "mcs_observe" in values and not isinstance(values["mcs_observe"], bool):
            values["mcs_observe"] = False
        # M1's mode: a damaged value (or a saved "apply", which set_config refuses) reads as off.
        if "mcs_plasticity" in values and not _SETTABLE["mcs_plasticity"](values["mcs_plasticity"]):
            values["mcs_plasticity"] = "off"
        # Wave 4 lane D: every other stored value is checked too. A damaged ask budget reads as 0 (no question asks the
        # owner; the executive defers, as when the budget is spent). The ask budget's window is read by
        # executive._ask_window, which falls back to its default and says so with every decision.
        if "ask_budget_per_epoch" in values and not _SETTABLE["ask_budget_per_epoch"](values["ask_budget_per_epoch"]):
            values["ask_budget_per_epoch"] = 0
        # The settings fixed at `nsf init` fail CLOSED (Wave 4 fix, review4 M1): a damaged one pauses every write
        # (write_allowed, fixed_damage) until the owner repairs it (`nsf config --repair-fixed`). Its value here is
        # shown only and decides nothing while writes are paused; it is never a looser limit in force.
        for name, check in _FIXED.items():
            if name in values and not check(values[name]):
                del values[name]
        for name in sorted(set(raw) & (set(_SETTABLE) | set(_FIXED))):
            if not (_SETTABLE.get(name) or _FIXED[name])(raw[name]) and name not in _REPORTED:
                _REPORTED.add(name)             # once per process and setting, the name only
                if name in _FIXED:
                    logging.getLogger(__name__).warning("the saved instance setting %s is damaged; writes are paused "
                                                        "until it is repaired (nsf config lists it)", name)
                else:
                    logging.getLogger(__name__).warning("the saved instance setting %s is not a valid value and is "
                                                        "not used as saved (nsf config says what applies)", name)
        return cls(**values)


MAX_ROW_LIMIT = 10**12
# an approval of an external file reader: its entry-point name, and the distribution and version installed when the
# owner approved it (NAME=DIST==VERSION; security review N4); a bare name is accepted as stored before and loads nothing
_ADAPTER_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}(?:=[A-Za-z0-9][A-Za-z0-9_.-]{0,99}==[A-Za-z0-9][A-Za-z0-9_.+!-]{0,63})?")
CONSOLIDATION_WARN_SHARE = 0.8      # of max_consolidated_rows: from here the owner is warned


def _row_limit(value):
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAX_ROW_LIMIT


def default_db_path():
    """The individual a command uses when --db names none: $NSF_DB, else the one `nsf setup` made (the database its
    record names, when there is a record), else ./neuroscifi.sqlite in the current folder."""
    if os.environ.get(DEFAULT_DB_ENV):
        return Path(os.environ[DEFAULT_DB_ENV])
    return setup_record_db() or Path(DEFAULT_DB)


def setup_record_db(path=None) -> Path | None:
    """The individual's database the setup record (the one at `path`) names (setup_record.read_setup_record: a file of this account
    that others cannot write), else None: no record, or one that is not used or names none. Read through
    setup_record, not setup_cli, which would bring setup's imports into every command (and into the closure the MCS
    freeze pins)."""
    from ..setup_record import RecordRefused, read_setup_record, setup_record_path
    try:
        record = read_setup_record(path or setup_record_path())
    except (RecordRefused, OSError, ValueError):
        return None
    db = record.get("db") if isinstance(record, dict) and record.get("version") in (1, 2) else None
    return Path(db).expanduser() if isinstance(db, str) and db else None


def add_db_argument(parser):
    parser.add_argument("--db", type=Path, default=None,
                        help=f"the individual's database (default ${DEFAULT_DB_ENV}, else the one nsf setup made, "
                             f"else ./{DEFAULT_DB})")


def resolve_db(args):
    return args.db if args.db is not None else default_db_path()


def connect(path):
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA journal_size_limit=0")  # a reset WAL is truncated, so old frames do not linger on disk
    db.execute("PRAGMA secure_delete=ON")
    db.execute("PRAGMA recursive_triggers=ON")  # REPLACE's implicit delete fires delete triggers
    db.execute("PRAGMA busy_timeout=10000")
    return db


def truncate_wal(db, *, attempts=5, pause=0.05):
    """Copy the WAL into the database and truncate it, so removed payloads leave no frames behind.

    Call after a committed destructive operation. Returns "ok", or "busy" when a reader kept the
    checkpoint from completing after `attempts` tries (the next successful checkpoint finishes the job).
    """
    db.execute("PRAGMA busy_timeout=100")
    try:
        for attempt in range(attempts):
            if attempt:
                time.sleep(pause)
            try:
                busy = db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
            except sqlite3.OperationalError:
                busy = 1
            if not busy:
                return "ok"
        return "busy"
    finally:
        db.execute("PRAGMA busy_timeout=10000")


@contextmanager
def write(db):
    """Serialize a mutation. Nested use is not supported."""
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
    except BaseException:
        db.execute("ROLLBACK")
        raise
    try:
        db.execute("COMMIT")
    except BaseException:
        # A failed COMMIT (deferred constraint, I/O error, busy) can leave the transaction open.
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


def can_write(db):
    """Whether this connection may write its file, read without asking for the write lock: not a query_only
    connection, and the file (and its folder, for the WAL) writable by this process. A False is final for this open;
    a True can still meet a busy file (optional_write)."""
    if db.execute("PRAGMA query_only").fetchone()[0]:
        return False
    path = database_path(db)
    if path is None:
        return True
    path = Path(path)
    return os.access(path, os.W_OK) and os.access(path.parent, os.W_OK)


OPTIONAL_BUSY_MS = 200   # how long an optional step at open (optional_write) waits for the write lock


def optional_write(db, body):
    """Run body(db) in a write transaction for a step an open does when it can and retries at the next open
    otherwise (the graph-rule migration, the completion of earlier forgets): the lock is waited for at most
    OPTIONAL_BUSY_MS, and a busy, locked or read-only file gives None instead of an error. A step that a check of
    the file refuses (IntegrityError: a trigger or a constraint) is rolled back, logged and tried again at the next
    open; it never makes the open fail."""
    db.execute(f"PRAGMA busy_timeout={OPTIONAL_BUSY_MS}")
    try:
        with write(db):
            return body(db)
    except sqlite3.OperationalError as error:
        text = str(error)
        if "readonly" in text or "read-only" in text or "locked" in text or "busy" in text:
            return None
        raise
    except sqlite3.IntegrityError as error:
        log.warning("an optional step at open was skipped and is tried again at the next open: %s", error)
        return None
    finally:
        db.execute("PRAGMA busy_timeout=10000")


def bump(db, name, amount=1):
    db.execute("INSERT INTO counters(name,value) VALUES(?,?) "
               "ON CONFLICT(name) DO UPDATE SET value=value+excluded.value", (name, amount))


def counter(db, name):
    row = db.execute("SELECT value FROM counters WHERE name=?", (name,)).fetchone()
    return row[0] if row else 0


def bump_state_version(db):
    bump(db, "state_version")
    return counter(db, "state_version")


def state_version(db):
    return counter(db, "state_version")


def _meta(db, key):
    row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    if row is None:
        raise NotFound(f"Instance metadata '{key}' is missing; run `nsf init` first")
    return row[0]


def config(db):
    return InstanceConfig.from_json(_meta(db, "config"))


def plasticity_mode(db) -> str:
    """config(db).mcs_plasticity, the same in every case, without building the whole settings (the belief path reads
    it at every assessment, ARCHITECTURE 7.8): the same row and the same parse, so a missing row raises NotFound and a
    row that is not JSON, or not a JSON object, raises as config does; an absent value is the default "off", and a
    damaged one (not one of MCS_PLASTICITY) reads as "off" and is reported once per process, as config reports it.
    Other settings are not looked at, so their damage is reported by config, not here."""
    raw = json.loads(_meta(db, "config"))
    if not isinstance(raw, dict):
        raise ValueError("the settings are not a JSON object")
    value = raw.get("mcs_plasticity", InstanceConfig.mcs_plasticity)
    if _SETTABLE["mcs_plasticity"](value):
        return value
    if "mcs_plasticity" not in _REPORTED:
        _REPORTED.add("mcs_plasticity")
        logging.getLogger(__name__).warning("the saved instance setting %s is not a valid value and is not used as "
                                            "saved (nsf config says what applies)", "mcs_plasticity")
    return "off"


def sound_number(value, low=None, high=None) -> bool:
    """Whether a value read from a stored setting or record is a number (never a bool) that is finite, within what a
    float can hold, and within [low, high] where given. Judged without converting it: JSON holds integers of any size,
    and float() or math.isfinite() of a 400-digit one raises OverflowError (review 6 M-2), so every check of a stored
    number goes through here. Never raises."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        if isinstance(value, float) and not math.isfinite(value):
            return False
        if not -_FLOAT_MAX <= value <= _FLOAT_MAX:
            return False
        return (low is None or value >= low) and (high is None or value <= high)
    except ArithmeticError:
        return False


_FLOAT_MAX = sys.float_info.max


# Settings the owner may change after birth (`nsf config`), each with its check. The others are fixed at `nsf init`.
_SETTABLE = {
    "ask_budget_per_epoch": lambda v: isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 1000,
    "ask_budget_window_seconds": lambda v: sound_number(v, 0, 36500 * 86400),
    "consolidation": lambda v: isinstance(v, bool),
    "max_consolidated_rows": _row_limit,
    "graph_rule_migration": lambda v: isinstance(v, bool),
    "max_imagined_rows": lambda v: isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= MAX_IMAGINED_ROWS,
    "imagined_lifetime_seconds": lambda v: sound_number(v, 60, MAX_IMAGINED_LIFETIME),
    "quiet": lambda v: isinstance(v, bool),
    "internal_state_history": lambda v: isinstance(v, bool),
    "predictive_regulation": lambda v: isinstance(v, bool) or v == "shadow",
    "executive_rule": lambda v: isinstance(v, str) and v in RULE_VERSIONS,
    "decision_information": lambda v: isinstance(v, bool),
    "imagine_what_if": lambda v: isinstance(v, bool),
    "imagine_forecast": lambda v: isinstance(v, bool),
    "imagine_retrospect": lambda v: isinstance(v, bool),
    "imagine_scenarios": lambda v: isinstance(v, bool),
    "imagine_max_seconds": lambda v: sound_number(v, 0.1, 600),
    "imagine_max_bytes": lambda v: isinstance(v, int) and not isinstance(v, bool) and 1 << 20 <= v <= 64 << 30,
    "broadcast": lambda v: v in ("off", "log", "on"),
    "artifact_max_bytes": lambda v: isinstance(v, int) and not isinstance(v, bool) and 1 << 10 <= v <= 1 << 30,
    "artifact_store_max_bytes": lambda v: isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 1 << 40,
    "artifact_adapters": lambda v: (isinstance(v, (list, tuple)) and len(v) <= 64
                                    and all(isinstance(n, str) and _ADAPTER_NAME.fullmatch(n) for n in v)
                                    and len(set(v)) == len(v)),
    "broadcast_threshold": lambda v: sound_number(v, 0, 1),
    "form_learning": lambda v: isinstance(v, str) and v in FORM_LEARNING,
    "console_artifacts": lambda v: isinstance(v, bool),
    "console_artifact_upload": lambda v: isinstance(v, bool),
    "mcs_observe": lambda v: isinstance(v, bool),
    "mcs_plasticity": lambda v: isinstance(v, str) and v in MCS_PLASTICITY,
}
# The settings fixed at `nsf init` and their checks (Wave 4 lane D: checked on load as well; since the Wave 4 fix a
# damaged one pauses writes, as on main, where it made the write check fail, until `nsf config --repair-fixed`).
_FIXED = {
    "evidence_ttl_seconds": lambda v: sound_number(v, 0),   # `nsf init --ttl-days` may round to 0 (expires at once)
    "max_evidence_rows": lambda v: isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= MAX_ROW_LIMIT,
    "min_free_bytes": lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 0,
    "max_thermal_celsius": lambda v: v is None or sound_number(v),
}
_REPORTED: set = set()
# The executive's rule versions (executive._policy; information.information_policy): added; a released one is never
# edited (information-v1 was amended once before its release: review1b N4). learned-v1 (RECURSIVE): the active
# candidate of the learning cycle decides where it changes the response; with none active, rules-v1 decides and the
# decision says so (schema.LEARNING_RULES holds the same words, for the learning record's CHECK).
RULE_VERSIONS = ("rules-v1", "information-v1", "learned-v1")
MAX_IMAGINED_ROWS = 100_000
MAX_IMAGINED_LIFETIME = 365 * 86400    # also how long an imagined tombstone is kept (imagined.expire)
IMAGINE_SWITCHES = ("imagine_what_if", "imagine_forecast", "imagine_retrospect", "imagine_scenarios")
ARTIFACT_SETTINGS = ("artifact_max_bytes", "artifact_store_max_bytes", "artifact_adapters",
                     "form_learning",        # lane L (ADR-078): a damaged value reads as "off"
                     "console_artifacts", "console_artifact_upload")   # lane U (ADR-079): damaged reads as default
FORM_LEARNING = ("off", "record", "apply")
# The values of mcs_plasticity set_config accepts (mcs.contracts.SETTABLE_PLASTICITY_MODES, written out: this module
# does not import neuroscifi.mcs; tests/mcs/test_schema_23.py keeps them equal).
MCS_PLASTICITY = ("off", "shadow", "propose")


SETTING_KIND = "setting"      # deletion_log.target_kind of a changed setting (target_id: the setting's name)


def valid_setting(name, value):
    """Whether `value` is one that set_config would accept for the owner-settable setting `name`."""
    return name in _SETTABLE and bool(_SETTABLE[name](value))


def setting_problems(db):
    """Owner-settable settings whose saved value set_config would refuse (a hand-edited or damaged settings row), as
    sentences; [] for a sound row. Such a value is never used as it stands: consolidation reads as off, the ask
    budget's window as its default (executive._ask_window). Then the damaged parts of the record a forget's clean-up
    keeps in the same table (governance.cleanup_problems), which are left out as well."""
    from .governance import cleanup_problems      # lazy: governance imports store
    return _config_problems(db) + cleanup_problems(db)


def _config_problems(db):
    try:
        raw = json.loads(_meta(db, "config"))
    except ValueError:
        return ["the saved settings cannot be read as JSON"]
    if not isinstance(raw, dict):
        return ["the saved settings are not a JSON object"]
    notes = {"consolidation": "; consolidation is treated as off until it is set with `nsf config --consolidation` or "
                              "`--no-consolidation`",
             "max_consolidated_rows": f"; the default limit of {InstanceConfig.max_consolidated_rows} consolidated "
                                      "readings applies until it is set with `nsf config --max-consolidated-rows N`",
             "graph_rule_migration": "; the graph-rule migration is treated as off until it is set with "
                                     "`nsf config --graph-rule-migration` or `--no-graph-rule-migration`",
             "max_imagined_rows": f"; the default limit of {InstanceConfig.max_imagined_rows} imagined records applies "
                                  "until it is set with `nsf config --max-imagined-rows N`",
             "imagined_lifetime_seconds": "; the default lifetime of imagined records applies until it is set with "
                                          "`nsf config --imagined-lifetime-days D`",
             "quiet": "; quiet is treated as on (background work held) until it is set with `nsf quiet on` or "
                      "`nsf quiet off`",
             "internal_state_history": "; no internal-state history is kept until it is set with `nsf config "
                                       "--internal-state-history`",
             "predictive_regulation": "; predictive regulation is treated as off until it is set with `nsf config "
                                      "--predictive-regulation`, `--no-predictive-regulation` or "
                                      "`--predictive-regulation-shadow`",
             "executive_rule": "; the executive uses rules-v1 until it is set with `nsf config --executive-rule`",
             "decision_information": "; decisions are shown without their information gains until it is set with "
                                     "`nsf config --decision-information`",
             **{name: f"; it is treated as off until it is set with `nsf config --{name.replace('_', '-')}` or "
                      f"`--no-{name.replace('_', '-')}`" for name in IMAGINE_SWITCHES},
             "imagine_max_seconds": "; the default of 10 seconds applies until it is set with "
                                    "`nsf config --imagine-max-seconds S`",
             "imagine_max_bytes": "; the default of 512 MiB applies until it is set with "
                                  "`nsf config --imagine-max-mib M`",
             "artifact_max_bytes": "; the default of 64 MiB per file applies until it is set with "
                                   "`nsf config --artifact-max-mib M`",
             "artifact_store_max_bytes": "; the default of 2 GiB in all applies until it is set with "
                                         "`nsf config --artifact-store-max-mib M`",
             "artifact_adapters": "; no external adapter is loaded until the list is set with "
                                  "`nsf config --artifact-adapters NAME,...`",
             "form_learning": "; form learning is treated as off (nothing recorded, nothing applied) until it is "
                              "set with `nsf config --form-learning off|record|apply`",
             "console_artifacts": "; the console's \"Made and kept\" view is shown (the default) until it is set "
                                  "with `nsf config --console-artifacts on|off`",
             "console_artifact_upload": "; upload from the console stays off (the default) until it is set with "
                                        "`nsf config --console-artifact-upload on|off`",
             "mcs_observe": "; MCS observation stays off (no MCS row is written) until it is set again with "
                            "`nsf mcs observe on|off`",
             "mcs_plasticity": "; it reads as off (nothing is proposed or changed) until a valid value is saved; "
                               "this version has no command that sets it",
             "ask_budget_per_epoch": "; it reads as 0 (no question asks you; the executive defers) until it is set "
                                     "with `nsf config --ask-budget N`",
             **{name: "; " + _fixed_remedy(name) for name in _FIXED}}
    checks = _SETTABLE | _FIXED
    return [f"the saved {name} ({raw[name]!r}) is not a valid value" + notes.get(name, "")
            for name in sorted(checks) if name in raw and not checks[name](raw[name])]


# What each fixed setting's check (_FIXED) accepts, in words (the repair refuses anything else and says this).
_FIXED_ACCEPTS = {"evidence_ttl_seconds": "a finite number of seconds from 0",
                  "max_evidence_rows": f"a whole number from 0 to {MAX_ROW_LIMIT}",
                  "min_free_bytes": "a whole number of bytes from 0",
                  "max_thermal_celsius": "a finite number of degrees Celsius, or null for no limit"}
# The value a fixed setting had at creation is kept only in the settings row itself (the birth record holds no
# settings and `nsf init` logs none), so once that row is damaged this file no longer says what it was (Wave 4 second
# fix round, review4 security second pass 2a). An archive keeps the row as it was when the archive was written.
CREATION_VALUE_NOTE = ("the value chosen when the individual was created is recorded nowhere in this file; a checkpoint "
                       "archive taken before the damage holds the value then in force (`nsf checkpoint restore ID "
                       "NEW_FILE`, then `nsf config --db NEW_FILE`)")


def _fixed_remedy(name):
    default = getattr(InstanceConfig, name)
    return (f"writes are paused until it is repaired with `nsf config --repair-fixed {name}=VALUE` (VALUE: "
            f"{_FIXED_ACCEPTS[name]}; {CREATION_VALUE_NOTE}; the default is {json.dumps(default)})")


def fixed_damage(db, text=None):
    """The settings fixed at `nsf init` whose saved value is damaged, by name (sorted); [] for a sound row. While one
    is damaged every write pauses (write_allowed): the strictest reading, as on main, where such a value made the
    write check fail (review4 M1)."""
    try:
        raw = json.loads(_meta(db, "config") if text is None else text)
    except ValueError:
        return []           # an unreadable row: config() itself raises, which already stops every write
    if not isinstance(raw, dict):
        return []
    return sorted(name for name, check in _FIXED.items() if name in raw and not check(raw[name]))


# What an agent (the MCP scope) is told instead of a refusal that names damaged settings: the owner's surfaces keep
# the full sentence (Wave 4 second fix round, review4 security second pass 2a). An exception carrying it is marked
# `for_repair` where it is raised.
PAUSED_FOR_REPAIR = "the individual is paused for repair by its owner"


def fixed_damage_reason(names):
    """The owner's sentence for damaged fixed settings: which, what happens, how to repair."""
    return "; ".join(f"the saved {name} is damaged, so {_fixed_remedy(name)}" for name in names)


def repair_fixed(db, name, value, now=None):
    """Repair ONE damaged setting fixed at `nsf init` (`nsf config --repair-fixed NAME=VALUE`). Only a damaged one
    can be written this way: a sound fixed setting stays fixed (ValidationError), and only a value the setting's own
    check accepts (_FIXED). Logged like set_config's changes, with the note that the value at creation is not recorded
    (CREATION_VALUE_NOTE): the repair cannot be checked against it."""
    if name not in _FIXED:
        raise ValidationError(f"{name!r} is not a setting fixed at creation ({', '.join(sorted(_FIXED))})")
    if not _FIXED[name](value):
        raise ValidationError(f"{name}: {value!r} is not {_FIXED_ACCEPTS[name]}")
    with write(db):
        raw = json.loads(_meta(db, "config"))
        if name not in fixed_damage(db, json.dumps(raw)):
            raise ValidationError(f"the saved {name} is not damaged; it is fixed when the individual is created")
        before = raw[name]
        raw[name] = value
        db.execute("UPDATE meta SET value=? WHERE key='config'", (json.dumps(raw, sort_keys=True),))
        version = bump_state_version(db)
        db.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                   (SETTING_KIND, name, time.time() if now is None else now,
                    json.dumps({"from": before, "to": value, "state_version": version, "repair": True,
                                "creation_value_recorded": False}, sort_keys=True)))
    return {"config": asdict(config(db)), "changed": [name],
            "notes": [f"{name} is now {json.dumps(value)} (the damaged value was {json.dumps(before)}); "
                      f"{CREATION_VALUE_NOTE}, so this repair could not be checked against it"]}


def consolidation_room(db, cfg=None):
    """How many more consolidated readings the file may take: None without a limit (max_consolidated_rows 0), else
    the limit less what is kept, never below 0. One count over the smallest index of the table."""
    cfg = config(db) if cfg is None else cfg
    if not cfg.max_consolidated_rows:
        return None
    held = db.execute("SELECT count(*) FROM evidence_consolidated").fetchone()[0]
    return max(0, cfg.max_consolidated_rows - held)


_CAP_REMEDY = ("Raise the limit with `nsf config --max-consolidated-rows N` (0 = no limit), or forget an epoch, a "
               "partner or a camera that is no longer needed (`nsf forget epoch|partner|camera NAME`).")


def consolidation_warnings(db, held=None, cfg=None):
    """What the owner must be told about the limit on consolidated readings, as sentences; [] below
    CONSOLIDATION_WARN_SHARE of it, without a limit, and while consolidation is off (nothing is added then)."""
    cfg = config(db) if cfg is None else cfg
    limit = cfg.max_consolidated_rows
    if not limit or not cfg.consolidation:
        return []
    if held is None:
        held = db.execute("SELECT count(*) FROM evidence_consolidated").fetchone()[0]
    if held >= limit:
        return [f"The limit on consolidated readings is reached ({held} of {limit}): a learning event that reaches "
                "the end of its lifetime now leaves nothing, as before consolidation existed, so beliefs stop "
                f"outliving new evidence. Nothing already kept is removed. {_CAP_REMEDY}"]
    if held >= CONSOLIDATION_WARN_SHARE * limit:
        return [f"Consolidated readings are at {100 * held // limit} % of their limit ({held} of {limit}). At the "
                f"limit a learning event that reaches the end of its lifetime leaves nothing. {_CAP_REMEDY}"]
    return []


def last_setting_change(db, name, kind=SETTING_KIND):
    """The effects of the deletion log's last row of setting `name` (of `kind`) as a dict: None when there is none,
    {} when it cannot be read."""
    row = db.execute("SELECT effects FROM deletion_log WHERE target_kind=? AND target_id=? ORDER BY id DESC LIMIT 1",
                     (kind, name)).fetchone()
    if row is None:
        return None
    try:
        effects = json.loads(row[0])
    except (ValueError, TypeError):
        return {}
    return effects if isinstance(effects, dict) else {}


def same_setting(a, b):
    """Whether two saved values of a setting are the same, type included (a saved 1 is not true)."""
    return a == b and isinstance(a, bool) == isinstance(b, bool)


def _already_stated(db, name, value, by):
    last = last_setting_change(db, name)
    return bool(last) and "to" in last and same_setting(last["to"], value) and last.get("by") == (
        None if by is None else str(by)[:64])


def set_config(db, changes, now=None, *, by=None, stated=()):
    """Change owner-settable instance settings. Returns {"config": the settings now, "changed": [names]}.

    ValidationError for an unknown or fixed setting or a value out of range; nothing is written then. A real change
    bumps the state version and leaves a row in the deletion log (kind 'setting', the name, {"from", "to"}), beside
    the forgets and sweeps whose meaning it changes: the log then shows from when to when expired events left no
    consolidated reading. `by` (at most 64 characters) is added to the row as "by" when given, as
    webcortex.state.set_config records it: `nsf setup` passes "owner:setup", so a later run tells its own change from
    one made by hand (`nsf config`, which gives none). Settings saved by older software keep every field they have; a
    field they lack reads as its default (InstanceConfig.from_json). A lower max_imagined_rows or
    imagined_lifetime_seconds applies to the imagined records already held, in the same transaction (imagined.bound;
    "imagined_removed" counts what it removed, absent while zero).

    stated: names in `changes` the owner stated explicitly. One that already has the value stated is no change (not
    in "changed", no state-version bump), but it leaves a row recording the choice: {"from": value, "to": value,
    "stated": true, "state_version": the current one, "by" as above}, so `nsf setup` keeps it as the owner set it.
    None is written when the last row of that name already records the same value by the same `by`.
    """
    if not isinstance(changes, dict):
        raise ValidationError("settings must be a JSON object")
    for name, value in changes.items():
        check = _SETTABLE.get(name)
        if check is None:
            raise ValidationError(f"{name!r} cannot be changed (changeable: {', '.join(sorted(_SETTABLE))})")
        if name == "mcs_plasticity" and value == "apply":
            raise ValidationError("mcs_plasticity cannot be set to 'apply' yet: NeuroSciFi does not approve its own "
                                  "changes until that step has been tested; the values now are off, shadow and "
                                  "propose")
        if not check(value):
            raise ValidationError(f"{name}: value {value!r} is out of range")
    removed = 0
    with write(db):
        raw = json.loads(_meta(db, "config"))
        current = asdict(InstanceConfig.from_json(json.dumps(raw)))
        # (against what is saved, type included: setting a damaged "no" to false is a change and repairs the row)
        current = current | {name: raw[name] for name in changes if name in raw}
        changed = sorted(name for name, value in changes.items()
                         if current[name] != value or isinstance(current[name], bool) != isinstance(value, bool))
        if changed:
            raw.update({name: changes[name] for name in changed})
            db.execute("UPDATE meta SET value=? WHERE key='config'", (json.dumps(raw, sort_keys=True),))
            version = bump_state_version(db)
            db.executemany("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)", [
                (SETTING_KIND, name, time.time() if now is None else now, json.dumps(
                    {"from": current[name], "to": changes[name], "state_version": version,
                     **({} if by is None else {"by": str(by)[:64]})}, sort_keys=True))
                for name in changed])
            if {"max_imagined_rows", "imagined_lifetime_seconds"} & set(changed):
                from . import imagined     # a lower limit applies to the records already held (ADR-049)
                removed = imagined.bound(db, time.time() if now is None else now)
        said = [name for name in sorted(set(stated) & set(changes) - set(changed))
                if not _already_stated(db, name, changes[name], by)]
        if said:
            version = state_version(db)
            db.executemany("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)", [
                (SETTING_KIND, name, time.time() if now is None else now, json.dumps(
                    {"from": changes[name], "to": changes[name], "stated": True, "state_version": version,
                     **({} if by is None else {"by": str(by)[:64]})}, sort_keys=True))
                for name in said])
    out = {"config": asdict(config(db)), "changed": changed}
    if removed:
        out["imagined_removed"] = removed       # absent while zero
    return out


def birth(db):
    return json.loads(_meta(db, "birth"))


def create(path, now, *, action_semantics=None, config=None, founding_graph=None, note=None, birth_rules=None):
    """Create a new individual. Refuses an existing file so an individual is never overwritten.

    birth_rules: the scoring rules it starts with, registered in order (default BIRTH_RULES); graphs are learned
    under the last. Given explicitly to reproduce an individual born under gate-v1 alone: `birth_rules=(GATE_V1,)`.
    """
    path = Path(path)
    if path.exists():
        raise ValidationError(f"{path} already exists; each file is one individual")
    birth_rules = BIRTH_RULES if birth_rules is None else tuple(birth_rules)
    if not birth_rules:
        raise ValidationError("An individual needs at least one scoring rule at birth")
    from . import rules  # registered at birth so every individual starts with an immutable exam
    for rule in birth_rules:
        rules.validate(rule)
    config = config or InstanceConfig()
    semantics = action_semantics or {
        "0": "commanded direction A, as declared by the owner",
        "1": "commanded direction B, as declared by the owner",
    }
    if set(semantics) != {"0", "1"} or not all(isinstance(v, str) and v.strip() for v in semantics.values()):
        raise ValidationError("Action semantics must describe actions '0' and '1'")
    old_umask = os.umask(0o077)
    try:
        db = connect(path)
    finally:
        os.umask(old_umask)
    try:
        migrate(db)
        record = {
            "instance_id": str(uuid.uuid4()),
            "created_at": now,
            "software_version": __version__,
            "schema_version": SCHEMA_VERSION,
            "priors": PRIORS,
            "action_semantics": semantics,
            "encoders": [
                {"name": "manual-bit-encoding", "channels": ["camera", "word", "reference"],
                 "externally_trained": False,
                 "provenance": "owner-declared binary encoding of commanded and observed directions"},
            ],
            "initial_graph": None,
            "note": note,
        }
        with write(db):
            db.execute("INSERT INTO meta VALUES('config',?)", (json.dumps(asdict(config), sort_keys=True),))
            db.execute("INSERT INTO meta VALUES('birth',?)", (json.dumps(record, sort_keys=True),))
            for rule in birth_rules:
                rules.register(db, rule, now, created_by="birth")
            # A new individual's rules are the ones it was born with, chosen now: the migration for files of older
            # software (graph_migration.py) never applies to it.
            from . import graph_migration
            graph_migration.settle_at_birth(db, now)
            bump_state_version(db)
        if founding_graph is not None:
            from . import graphs
            revision = graphs.register_founding(db, founding_graph, now)
            record["initial_graph"] = {"revision_id": revision, "context": "founding"}
            with write(db):
                db.execute("UPDATE meta SET value=? WHERE key='birth'", (json.dumps(record, sort_keys=True),))
    except BaseException:
        db.close()
        path.unlink(missing_ok=True)
        for suffix in ("-wal", "-shm"):
            Path(str(path) + suffix).unlink(missing_ok=True)
        raise
    return db


def open_existing(path, *, graph_migration=True):
    """Open an individual, bringing its schema up to date. graph_migration=False skips the graph-rule migration
    (graph_migration.apply): `nsf config`, so that an owner can opt out before it runs, and `nsf graph migration`."""
    path = Path(path)
    if not path.is_file():
        raise NotFound(f"No instance at {path}; create one with `nsf init --db {path}`")
    db = connect(path)
    try:
        _checkpoint_before_mcs(db, path)
        migrate(db)
        birth(db)  # fail early on a non-instance database
        from . import checkpoints       # an archive this software began and never registered never outlives an open
        unfinished = checkpoints.remove_unfinished(db, path)
        if unfinished.get("removed"):
            log.warning("an archive a checkpoint left unfinished was removed from the checkpoint folder: %s",
                        ", ".join(unfinished["removed"]))
        if unfinished.get("left"):
            _say(f"{', '.join(unfinished['left'])}: {checkpoints.UNFINISHED_ELSEWHERE}.")
        # A dataset forgotten by an earlier version left the weights learned from it (ADR-048): finish that forget
        # once, as a restore of any archive does in its copy. Not an owner's choice: the owner already forgot it.
        from . import governance
        governance.finish_earlier_forgets(db, time.time())
        if graph_migration:
            from . import graph_migration as adopt
            adopt.apply(db, time.time())
    except BaseException:
        db.close()
        raise
    return db


# ARCHITECTURE 14: the way past the safety copy taken before the first MCS migration when it cannot be saved. Only the
# exact value "1" counts; every upgrade that uses it says so on stderr.
MIGRATE_WITHOUT_CHECKPOINT = "NSF_MIGRATE_WITHOUT_CHECKPOINT"
UPGRADE_LOCK = ".upgrade.lock"      # in the checkpoint folder: one upgrade at a time across processes
# What a file holds that `nsf init` wrote and nothing else (_holds_nothing): no safety copy is needed for it.
_BIRTH_META = {"birth", "config", "graph_rule_migration"}
_BIRTH_TABLES = {"meta", "counters", "scoring_rules", "sqlite_sequence"}
# The last migration the upgrade's safety copy is taken before (_checkpoint_before_mcs): schema.MCS_LAST_VERSION 26
# for MCS, then 27 for Sleep (spec section 4), then 28 for the learning cycle's record (RECURSIVE), then 29 for the
# nervous system's grants (NERVOUS W1; each nervous migration raises it to its own number, AMENDMENTS B3), then 30 for
# its episodes and the rebuilt web_tasks (NERVOUS W2), then 31 for its skills, trials and policies (NERVOUS W3), then
# 32 for its devices, delegated requests and nonces (NERVOUS W5), then 33 for the name the owner gives a device at
# approval (NERVOUS S2b), then 34 for what a finished task used and produced and 35 for the rebuilt knowledge and
# hypothesis tables (V1 K1, K6), then 36 for the project columns and the surfaces table (V1 K3, K4), then 37 for the
# owner's standing choices about approvals, then 38 for foresight's decision records, associations, versions and
# corrections (PREDICTIVE), then 39 for conversation (RELATIONAL), then 40 for what a person told about themselves (Day 1
# package 2) and 41 for the grants made on the console's Allowed places page (Day 1 package 5), then 42 for the rebuilt
# skills, growth and Rest (CONTINUAL). A file going from 33 to 42 gets one copy, an older file one in all.
SAFETY_COPY_LAST = 42
SAFETY_COPY_LASTS = ("It is short-lived: the nightly checkpoint job deletes it after the first expiry or forget, and "
                     "in any case once seven newer checkpoints exist. The lasting way back to the earlier software is "
                     "your own copy of the file from before the upgrade (docs/operations/MIGRATIONS.md, section 2).")


def _say(line):
    """A line for the owner on stderr: what an upgrade does, which they see whatever logging is set up."""
    sys.stderr.write(line + "\n")
    sys.stderr.flush()


def _size(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{max(1, round(n / 1e6))} MB"


def _holds_nothing(db):
    """Whether the file holds only what `nsf init` writes (its identity, its settings, the scoring rules it is born
    with, the state counter) and nothing added since: not an epoch, a reading, a question, web memory, a conversation,
    an artifact, an imagined record, a changed setting (a deletion-log row) or any other row."""
    tables = [t for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'") if t not in _BIRTH_TABLES]
    if any(db.execute(f'SELECT 1 FROM "{t}" LIMIT 1').fetchone() for t in tables):
        return False
    return ({k for (k,) in db.execute("SELECT key FROM meta")} <= _BIRTH_META
            and {n for (n,) in db.execute("SELECT name FROM counters")} <= {"state_version"}
            and db.execute("SELECT 1 FROM scoring_rules WHERE created_by!='birth' LIMIT 1").fetchone() is None)


def _refusal(reason, fix, detail="", *, at):
    """The one sentence an upgrade stopped for its safety copy says, with both ways forward; the technical part last
    (`at`: the schema version of the file the copy was to be taken of: the next migration is the one not applied)."""
    return WritesPaused(
        f"The upgrade of this individual to this version of NeuroSciFi stopped before applying what this version adds, "
        f"because the safety copy it saves first could not be saved: {reason}; {fix}, or run the command again with "
        f"{MIGRATE_WITHOUT_CHECKPOINT}=1 to upgrade without a safety copy. Detail: the checkpoint at schema "
        f"{at} before migration {at + 1}{': ' + detail if detail else ''}.")


_PERMISSION = "let the user that runs NeuroSciFi write there"


def _folder_problem(folder):
    """Why the checkpoint folder cannot take the safety copy (reason, fix), or None."""
    if folder.exists() and not folder.is_dir():
        return f"{folder} is a file where its folder should be", "move that file away"
    if folder.is_dir():
        if not os.access(folder, os.W_OK | os.X_OK) and folder.stat().st_uid == os.getuid():
            try:            # a folder of its own: made writable, as checkpoints.create always did (chmod 0700)
                os.chmod(folder, 0o700)
            except OSError:
                pass
        if not os.access(folder, os.W_OK | os.X_OK):
            return f"the folder {folder} cannot be written", _PERMISSION
        return None
    if not os.access(folder.parent, os.W_OK | os.X_OK):
        return f"the folder {folder.parent} cannot be written, so {folder.name} cannot be made in it", _PERMISSION
    return None


def _checkpoint_before_mcs(db, path):
    """Before a migration from schema.MCS_FIRST_VERSION 22 to SAFETY_COPY_LAST 42 (MCS's to 26, Sleep's 27, the
    learning record's 28, then the nervous grants' 29, episodes' 30, skills' 31, devices' 32 and their names' 33, then
    V1's task premises 34, rebuilt knowledge ids 35, projects 36 and the standing choices about approvals 37, then
    foresight's 38, conversation's 39, a person's own facts' 40, the console's grants' 41 and growth's and Rest's 42)
    runs on an existing individual, take one safety copy (ARCHITECTURE 14): bring a file older than 22 to 21, or take
    a file at 22 to 26 as it is, take a checkpoint of it (checkpoints.create, into
    checkpoints.default_dir, registered like any other), then migrate, all under one lock across processes
    (UPGRADE_LOCK; the version is read again once it is held, so however many processes open the file at once exactly
    one copy is taken and the others find the file migrated). The owner is told on stderr before it starts (it can take
    a while for a large individual) and when it is saved (with how long it lasts: SAFETY_COPY_LASTS). When it cannot be
    saved, no MCS migration is applied and WritesPaused says why in one sentence with both ways forward: fix
    what is wrong (make room, a folder that can be written), or repeat the command with
    NSF_MIGRATE_WITHOUT_CHECKPOINT=1.
    One copy for a file going from 21 or older to 30, taken at 21. No copy is taken for a file already at 30 or
    later, for one that holds only what `nsf init` wrote
    (_holds_nothing), or with that variable set to 1 (said on stderr). Returns the checkpoint's row, or None."""
    import fcntl
    from .schema import MCS_FIRST_VERSION
    if db.execute("PRAGMA user_version").fetchone()[0] >= SAFETY_COPY_LAST:
        return None
    path = Path(path)
    if os.environ.get(MIGRATE_WITHOUT_CHECKPOINT) == "1":
        _say(f"{MIGRATE_WITHOUT_CHECKPOINT}=1: this individual is upgraded without a safety copy, so the only way back "
             "to the earlier software is your own copy of the file from before the upgrade; remove the setting once "
             "the upgrade is done.")
        return None
    if db.execute("PRAGMA query_only").fetchone()[0] or not os.access(path, os.W_OK):
        raise WritesPaused(f"This individual cannot be upgraded to this version of NeuroSciFi because its file {path} "
                           "cannot be written; let the user that runs NeuroSciFi write it, then run the command again.")
    at = migrate(db, until=MCS_FIRST_VERSION - 1)          # 21, or 22 to 27 for a file already there
    if at >= SAFETY_COPY_LAST or _holds_nothing(db):
        return None                         # (migrate is safe across processes; open_existing applies the rest)
    from . import checkpoints       # lazy: checkpoints imports this module
    folder = checkpoints.default_dir(path)
    problem = _folder_problem(folder)
    if problem is None:
        try:
            folder.mkdir(mode=0o700, exist_ok=True)
        except OSError as error:
            problem = f"the folder {folder} could not be made", _PERMISSION, failure_kind(error)
    if problem is not None:
        raise _refusal(*problem, at=at)
    with open(folder / UPGRADE_LOCK, "a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        if db.execute("PRAGMA user_version").fetchone()[0] >= SAFETY_COPY_LAST:
            return None                     # another process upgraded the file while this one waited
        left = checkpoints.remove_unfinished(db, path).get("left")     # what a killed upgrade left, never kept
        if left:
            _say(f"{', '.join(left)}: {checkpoints.UNFINISHED_ELSEWHERE}.")
        latest = db.execute("SELECT id, path FROM checkpoints WHERE status='valid' AND state_version=? "
                            "ORDER BY id DESC LIMIT 1", (state_version(db) - 1,)).fetchone()
        if latest and Path(latest[1]).is_file():         # nothing changed since it was taken (an upgrade killed after
            migrate(db)                                  # registering its copy): it is the safety copy
            _say(f"Safety copy saved: {latest[1]}. {SAFETY_COPY_LASTS}")
            return checkpoints._row(db, latest[0])
        size = path.stat().st_size + (Path(f"{path}-wal").stat().st_size if Path(f"{path}-wal").exists() else 0)
        needed, free = size + config(db).min_free_bytes, shutil.disk_usage(folder).free
        if free < needed:
            raise _refusal(f"it needs about {_size(needed)} free in {folder} and {_size(free)} is free",
                           "make room there", at=at)
        _say(f"Upgrading this individual to this version of NeuroSciFi: first a safety copy of it, about "
             f"{_size(size)}, is saved in {folder}, which can take a while for a large individual. If this is interrupted nothing "
             "is lost, and the next command starts the upgrade again.")
        try:
            row = checkpoints.create(db, path, folder, time.time())
        except (WritesPaused, OSError, ValueError, sqlite3.Error, Conflict) as error:
            raise _refusal("saving it failed", "make sure the disk has room and works", failure_kind(error),
                           at=at) from None
        migrate(db)
        _say(f"Safety copy saved: {row['path']}. {SAFETY_COPY_LASTS}")
        return row


def _hottest_zone():
    """Highest readable thermal zone temperature in Celsius, or None when no zone is readable."""
    readings = []
    for name in glob.glob(THERMAL_ZONES):
        try:
            readings.append(int(Path(name).read_text().strip()) / 1000)
        except (OSError, ValueError):
            continue
    return max(readings) if readings else None


def write_allowed(db, path=None):
    """Regulation: return (allowed, reason). Reads stay available while writes are paused.

    Pauses on journal size, on free space below the reserve and, when config.max_thermal_celsius is set, on any
    thermal zone above that temperature; and while a setting fixed at `nsf init` is damaged (fixed_damage). The free-space check uses `path`, else the connection's own file (PRAGMA
    database_list), so every caller is covered whether or not it knows the path; an in-memory database has no
    free-space check.
    """
    text = _meta(db, "config")
    cfg = InstanceConfig.from_json(text)
    damaged = fixed_damage(db, text)
    if damaged:                     # fail closed (review4 M1): no limit is read looser than the owner set it
        return False, fixed_damage_reason(damaged)
    if path is None:
        path = database_path(db)
    rows = db.execute("SELECT count(*) FROM evidence").fetchone()[0]
    if rows >= cfg.max_evidence_rows:
        return False, f"evidence journal holds {rows} rows (limit {cfg.max_evidence_rows})"
    if path is not None:
        free = shutil.disk_usage(Path(path).resolve().parent).free
        if free < cfg.min_free_bytes:
            return False, f"{free} free bytes is below the {cfg.min_free_bytes}-byte reserve"
    if cfg.max_thermal_celsius is not None:
        hottest = _hottest_zone()
        if hottest is not None and hottest > cfg.max_thermal_celsius:
            return False, (f"hardware temperature {hottest:.1f} C exceeds the {cfg.max_thermal_celsius} C limit; "
                           "writes are paused while the device is throttled")
    return True, None


def require_write_allowed(db, path=None):
    allowed, reason = write_allowed(db, path)
    if not allowed:
        exc = WritesPaused(reason)
        exc.for_repair = bool(fixed_damage(db))     # an agent is told PAUSED_FOR_REPAIR only
        raise exc


def database_path(db):
    """The file behind the connection's main database (PRAGMA database_list), or None for an in-memory one."""
    for _, name, file in db.execute("PRAGMA database_list").fetchall():
        if name == "main":
            return file or None
    return None


def regulation(db, path=None, *, measure=False):
    """Write regulation and interruption load. open_questions counts every open question; open_web_questions
    counts the Web Cortex ones (scope 'web:...'), which have their own budget (WebConfig.max_open_web_questions)
    and never use an epoch's ask budget. measure=True also reports the largest epoch and times one compute() of it
    (largest_epoch): `nsf regulation` and the console's overview ask for it; the console header, which reloads after
    every teaching action, does not, so teaching never pays for a belief computation it does not show."""
    allowed, reason = write_allowed(db, path)
    cfg = config(db)
    held = db.execute("SELECT count(*) FROM evidence_consolidated").fetchone()[0]
    out = {
        "writes_allowed": allowed, "reason": reason,
        "evidence_rows": db.execute("SELECT count(*) FROM evidence").fetchone()[0],
        "consolidated_readings": held,
        "open_questions": db.execute("SELECT count(*) FROM pending WHERE resolved_at IS NULL").fetchone()[0],
        "open_web_questions": db.execute("SELECT count(*) FROM pending WHERE resolved_at IS NULL "
                                         "AND scope LIKE 'web:%'").fetchone()[0],
        "write_volume": counter(db, "evidence_written"),
        "state_version": state_version(db),
        "config": asdict(cfg),
    }
    if held and measure:
        out["largest_epoch"] = _largest_epoch(db)       # absent while nothing is consolidated, or not asked for
    warnings = consolidation_warnings(db, held, cfg)
    if warnings:
        out["warnings"] = warnings                      # absent while there is nothing to say
    return out


def _largest_epoch(db):
    """The epoch with the most consolidated readings and what its beliefs cost to compute now: {"epoch",
    "consolidated_readings", "compute_ms"}. Belief computation is linear in an epoch's readings (ADR-044), and every
    decision and belief read of that epoch pays it, so the owner sees the cost here before it is felt. One grouped
    pass over the epoch index and one compute(); compute_ms is None when the epoch's beliefs cannot be computed."""
    epoch, readings = db.execute("SELECT epoch, count(*) FROM evidence_consolidated GROUP BY epoch "
                                 "ORDER BY 2 DESC, 1 LIMIT 1").fetchone()
    from .beliefs import compute                        # lazy: beliefs imports this module
    started = time.perf_counter()
    try:
        compute(db, epoch)
        elapsed = round((time.perf_counter() - started) * 1000, 1)
    except InstanceError:
        elapsed = None
    return {"epoch": epoch, "consolidated_readings": readings, "compute_ms": elapsed}


def inventory(db):
    """Birth record plus the live memory inventory and development counters."""
    count = lambda sql: db.execute(sql).fetchone()[0]  # noqa: E731
    out = {
        "birth": birth(db),
        "state_version": state_version(db),
        "memory": {
            "epochs": count("SELECT count(*) FROM epochs"),
            "evidence": count("SELECT count(*) FROM evidence"),
            "promoted_evidence": count("SELECT count(*) FROM evidence WHERE retention='promoted'"),
            "consolidated_readings": count("SELECT count(*) FROM evidence_consolidated"),
            "tombstones": count("SELECT count(*) FROM tombstones"),
            "belief_revisions": count("SELECT count(*) FROM belief_revisions"),
            "open_questions": count("SELECT count(*) FROM pending WHERE resolved_at IS NULL"),
            "datasets": count("SELECT count(*) FROM datasets WHERE deleted_at IS NULL"),
            "graph_revisions": count("SELECT count(*) FROM graph_revisions"),
            "active_graphs": count("SELECT count(*) FROM graph_revisions WHERE status='active'"),
            "checkpoints": count("SELECT count(*) FROM checkpoints WHERE status IN ('valid','stale')"),
        },
        "development": {name: value for name, value in db.execute(
            "SELECT name,value FROM counters WHERE name!='state_version' AND name NOT LIKE 'epoch\\_answer:%' "
            "ESCAPE '\\' ORDER BY name")},     # an answer's own record (beliefs.ANSWER_MARK) is not a count
    }
    from ..webcortex import state as web_state  # lazy: the Web Cortex tables exist from migration 6
    web = web_state.counts(db)
    if web:
        out["web"] = web
    from .graph_migration import shown       # lazy: graph_migration imports this module
    migration = shown(db)
    if migration is not None:
        out["graph_rule_migration"] = migration   # absent for an individual it never applied to
    warnings = consolidation_warnings(db, out["memory"]["consolidated_readings"])
    if warnings:
        out["warnings"] = warnings      # absent while there is nothing to say (the limit on consolidated readings)
    return out
