"""The single writer of `rest_marks`, `rest_gaps` and `rest_watch` (schema 42). When the watch was broken is the
caller's to say. What counts as a person's act on a surface is said here (`touch` and the classifications below it);
each surface calls in at one place, and tests/rest/test_rest_boundaries.py holds the list of those places.

What is kept: per person and modality the exact time of the last event, overwritten; per gap of at least five minutes
one row of five-minute buckets and fixed words; and one row of monotonic and boot data that says since when the machine
was watched without a break, with no wall-clock value in it. `clear` takes the marks and the watch (the setting turned
off), `forget_person` a person's marks, gaps and the forecasts made from them, `prune` the gaps past their time.

`held` and `carry` are what a restore takes from the live file for every rest table (rest/period.py's part included):
the live file's gaps and periods, none left open, and no mark and no watch, so that the gap starts again at the restore.
"""
from __future__ import annotations

from contextlib import closing, contextmanager
import logging
from pathlib import Path
import re
import sqlite3
import sys

from ..instance import schema, store
from ..instance.errors import Conflict, ValidationError

BUCKET = 300                      # seconds
KEEP_DAYS = 180
KEEP_ROWS = 400                   # gaps kept per person
MODALITIES = schema.REST_MODALITIES
GAP_ENDS = schema.REST_GAP_ENDS
WATCH_COLUMNS = ("boot", "mono", "boottime", "gap_mono", "uncertain", "next_mono", "backoff", "utc_offset")
GAP_COLUMNS = ("id", "person", "start_bucket", "end_bucket", "ended", "modality", "prev_session", "scripted", "waited")
TOUCH_BUSY_MS = 200                # how long a request may wait to say the person was there

# `nsf` commands a timer, a service or the product itself runs: never a person's act. A command without a terminal
# (stdin) is nobody's either, so a unit or script missing here still counts as nobody.
SYSTEM_COMMANDS = frozenset({
    "web tick", "web work", "web mcp", "web searxng", "sleep tick", "rest tick", "resources tick", "resources wake",
    "resources load", "start", "check", "acceptance", "sweep", "console", "pocket serve", "checkpoint rebuild"})
# Console POSTs the page sends by itself: the entity's scene, a picture's address, an upload's own continuation.
CONSOLE_AUTOMATIC = re.compile(r"/api/(presence/.*|artifacts/artifact-[0-9a-f]{32}/image"
                               r"|artifacts/uploads/[0-9a-f]{32}/(chunk|finish|cancel))")
# Pocket routes that are only ever a person's tap or question. Every other route is read, polled, or sent by the page on
# load, on return or on a timer (the voice routes are the voice hub's to count).
POCKET_ACTS = frozenset({
    "forget", "unpair", "episode", "forget_episode", "link", "mute", "unmute", "research_submit", "research_cancel",
    "research_continue", "research_forget", "talk_change"})

log = logging.getLogger(__name__)


@contextmanager
def transaction(db):
    """The caller's transaction when one is open, else a write transaction of its own."""
    if db.in_transaction:
        yield db
    else:
        with store.write(db):
            yield db


def present(db) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='rest_marks'").fetchone() is not None


def bucket(at: float) -> int:
    return int(at // BUCKET)


# ---- the last event of each person and modality -----------------------------------------------------------------------

def mark(db, person: str, modality: str, at: float, mono: float, boot: str) -> None:
    """Overwrite the person's last event of a modality."""
    if modality not in MODALITIES:
        raise ValidationError(f"a modality is one of {', '.join(MODALITIES)}")
    with transaction(db):
        db.execute("INSERT INTO rest_marks(person, modality, at, mono, boot) VALUES(?,?,?,?,?) "
                   "ON CONFLICT(person, modality) DO UPDATE SET at=excluded.at, mono=excluded.mono, boot=excluded.boot",
                   (person, modality, at, mono, boot))


def unwatched(db, now: float) -> None:
    """The watch was broken: the last events keep their time of day, none later than `now`, and lose their place on the
    monotonic clock (0), because what came after them was not all seen."""
    with transaction(db):
        db.execute("UPDATE rest_marks SET mono=0, at=min(at, ?)", (now,))


def marks(db) -> list[dict]:
    """The last events, the latest first."""
    return [dict(zip(("person", "modality", "at", "mono", "boot"), r)) for r in db.execute(
        "SELECT person, modality, at, mono, boot FROM rest_marks ORDER BY at DESC")]


# ---- a person was here -----------------------------------------------------------------------------------------------

def touch(db, person: str, modality: str) -> None:
    """The person acted on a surface now: their mark, and the end of the machine's gap, so that a running period sees it
    at once. With Rest off it reads one row. It never raises and never makes the request wait long."""
    try:
        from . import config, run

        if not config.load(db).config.enabled:
            return
        m = run.moment()
        if m is None:
            return
        wait = db.execute("PRAGMA busy_timeout").fetchone()[0]
        db.execute(f"PRAGMA busy_timeout={TOUCH_BUSY_MS}")
        try:
            with transaction(db):
                mark(db, person, modality, m.now, m.mono, m.boot)
                seen = watch(db)
                if seen is not None and seen["boot"] == m.boot:
                    put_watch(db, gap_mono=m.mono, next_mono=m.mono, backoff=0)
        finally:
            db.execute(f"PRAGMA busy_timeout={wait}")
    except Exception as exc:  # noqa: BLE001 - logged by type only; a missed mark never fails the person's request
        log.warning("a use was not noted for rest (%s)", type(exc).__name__)


def _peek(path) -> tuple[bool, bool]:
    """(the file is an individual, its Rest is on), read without opening, migrating or creating anything."""
    from . import config

    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=0.2)) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='meta'").fetchone():
                return False, False
            return True, config.load(db).config.enabled
    except (OSError, ValueError, TypeError, sqlite3.Error):
        return False, False


def switched_on(path) -> bool:
    """Whether the individual at `path` has Rest on."""
    return bool(path) and _peek(path)[1]


def console_post(db, path: str, body) -> None:
    """A console POST: the person at the desk, unless the page sends it by itself."""
    if CONSOLE_AUTOMATIC.fullmatch(path) or (path == "/api/phones/invite" and body.get("renew")):
        return
    touch(db, "owner", "typed")


def pocket_act(route: str, data: dict) -> bool:
    """Whether a paired device's request is a person's act."""
    if route == "research_session":
        return data.get("action", "status") != "status"
    if route == "research_resume":     # without an id the page asks by itself, on load and on return
        return "id" in data
    if route == "save":                # a sound reading is also shared by the page's own timer
        return data.get("channel") != "sound"
    if route == "push":
        return data.get("action") == "test"
    return route in POCKET_ACTS


def command(argv: list[str], path) -> None:
    """An `nsf` command a person typed: in a terminal, and none of the product's own (SYSTEM_COMMANDS). `path`: the
    command's --db; where it has none, or names another kind of file, the setup record's individual."""
    words = [str(a) for a in argv[:2]]
    if not words or words[0] in SYSTEM_COMMANDS or " ".join(words) in SYSTEM_COMMANDS:
        return
    try:
        if not sys.stdin.isatty():
            return
        individual, on = _peek(path) if path else (False, False)
        if not individual:
            from .. import setup_record

            path = setup_record.read_setup_record(setup_record.setup_record_path()).get("db")
            on = switched_on(path)
        if on:
            from ..instance import store as instance_store

            with closing(instance_store.connect(path)) as db:
                touch(db, "owner", "typed")
    except Exception as exc:  # noqa: BLE001 - as in touch
        log.debug("a command was not noted for rest (%s)", type(exc).__name__)


# ---- gaps ------------------------------------------------------------------------------------------------------------

def open_gap(db, person: str, start: float, modality: str, prev_session: str, *, scripted: bool = False) -> int:
    """Start a person's gap at the time of their last event; Conflict when one is open. It counts as `waited` until a
    period is admitted in it."""
    with transaction(db):
        if db.execute("SELECT 1 FROM rest_gaps WHERE person=? AND ended='open'", (person,)).fetchone():
            raise Conflict("a gap of this person is open")
        return db.execute("INSERT INTO rest_gaps(person, start_bucket, ended, modality, prev_session, scripted, waited) "
                          "VALUES(?,?,'open',?,?,?,1)",
                          (person, bucket(start), modality, prev_session, int(scripted))).lastrowid


def admitted(db) -> int:
    """A period was admitted: no open gap is `waited` any more."""
    with transaction(db):
        return db.execute("UPDATE rest_gaps SET waited=0 WHERE ended='open' AND waited=1").rowcount


def close_gaps(db, ended: str, end: float, *, person: str | None = None) -> int:
    """Close a person's open gap, or everyone's, with how it ended (GAP_ENDS)."""
    if ended not in GAP_ENDS:
        raise ValidationError(f"a gap ends as {', '.join(GAP_ENDS)}")
    with transaction(db):
        return db.execute("UPDATE rest_gaps SET ended=?, end_bucket=max(start_bucket, ?) WHERE ended='open' "
                          "AND (? IS NULL OR person=?)", (ended, bucket(end), person, person)).rowcount


def gaps(db, person: str | None = None, *, ended: str | None = None, limit: int = -1) -> list[dict]:
    """The gap history, oldest first: all of it, a person's, those that ended one way, the newest `limit`."""
    return [dict(zip(GAP_COLUMNS, r)) for r in reversed(db.execute(
        f"SELECT {', '.join(GAP_COLUMNS)} FROM rest_gaps WHERE (? IS NULL OR person=?) AND (? IS NULL OR ended=?) "
        "ORDER BY id DESC LIMIT ?", (person, person, ended, ended, limit)).fetchall())]


# ---- the watch -------------------------------------------------------------------------------------------------------

def put_watch(db, **values) -> None:
    """Write the one watch row: all its columns the first time, any of them after."""
    if set(values) - set(WATCH_COLUMNS):
        raise ValidationError(f"the watch row's columns are {', '.join(WATCH_COLUMNS)}")
    with transaction(db):
        if db.execute("SELECT 1 FROM rest_watch").fetchone() is None:
            db.execute(f"INSERT INTO rest_watch(id, {', '.join(values)}) VALUES(1{', ?' * len(values)})",
                       tuple(values.values()))
        elif values:
            db.execute(f"UPDATE rest_watch SET {', '.join(f'{c}=?' for c in values)}", tuple(values.values()))


def watch(db) -> dict | None:
    row = db.execute(f"SELECT {', '.join(WATCH_COLUMNS)} FROM rest_watch").fetchone()
    return dict(zip(WATCH_COLUMNS, row)) if row else None


# ---- what goes -------------------------------------------------------------------------------------------------------

def clear(db) -> None:
    """The last events and the watch row go; the history stays."""
    with transaction(db):
        db.execute("DELETE FROM rest_marks")
        db.execute("DELETE FROM rest_watch")


def forget_person(db, person: str) -> int:
    """A person leaves no timing behind; returns the rows removed."""
    if not present(db):
        return 0
    from ..growth import forecasts

    with transaction(db):
        return forecasts.forget_subject(db, "availability", person) + sum(
            db.execute(f"DELETE FROM {table} WHERE person=?", (person,)).rowcount
            for table in ("rest_marks", "rest_gaps"))


def prune(db, now: float) -> int:
    """Closed gaps older than KEEP_DAYS go, and a person's beyond the newest KEEP_ROWS; so do the forecasts made before
    the oldest gap a person keeps. Returns the gaps removed."""
    from ..growth import forecasts

    with transaction(db):
        old = db.execute("DELETE FROM rest_gaps WHERE ended!='open' AND end_bucket<?",
                         (bucket(now - KEEP_DAYS * 86400),)).rowcount
        old += db.execute("DELETE FROM rest_gaps WHERE ended!='open' AND id NOT IN (SELECT id FROM (SELECT id, "
                          "row_number() OVER (PARTITION BY person ORDER BY id DESC) AS n FROM rest_gaps) "
                          "WHERE n<=?)", (KEEP_ROWS,)).rowcount
        for person, first in db.execute("SELECT person, min(start_bucket) FROM rest_gaps GROUP BY person").fetchall():
            forecasts.forget_subject(db, "availability", person, before=first * BUCKET)
        return old


# ---- a restore -------------------------------------------------------------------------------------------------------

def held(db) -> dict | None:
    """The live file's gaps and periods (checkpoints._read_forgets); None before schema 42."""
    from ..growth import store as growth

    if not present(db):
        return None
    return {table: growth.rows_of(db, table) for table in ("rest_gaps", "rest_periods")}


def carry(live: dict | None, copy, now: float) -> dict:
    """Give a restored or rewritten copy, inside its transaction, the live file's gaps and periods (`live` None: its own
    stand); none stays open, and it holds no mark and no watch."""
    from ..growth import store as growth
    from . import period

    if not present(copy):
        return {}
    with transaction(copy):
        clear(copy)
        if live is not None:
            copy.execute("DELETE FROM rest_gaps")
            growth.put(copy, "rest_gaps", live["rest_gaps"])
        # (nothing is known of the gap after it began: it ends, censored, where it started)
        close_gaps(copy, "censored_restore", 0.0)
        periods = period.carry(None if live is None else live["rest_periods"], copy, now)
    return {"rest_periods_carried": periods} if periods else {}
