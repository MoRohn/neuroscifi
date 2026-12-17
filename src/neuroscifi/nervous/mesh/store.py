"""The device's own record (NERVOUS SPEC 15.2-15.8): `<individual>.embodiment.sqlite`, beside the device's individual
file, and its key `<individual>.device-key` (a 0600 Ed25519 file, signing.SparkKey's format).

It holds only what the device needs to embody its home's agent, never the home's memory:

  home       one row: the home's address and pinned key, this device's digest and enrolment state, its counter
  allow      the device owner's allow-list (`nsf nervous mesh allow ...`, typed on the device): each row an
             environment kind, a scope (`path_prefix` and an absolute folder, or `domain` and a host), the highest risk
             and the levels its owner lets a home operation use. Empty by default: a device performs nothing until its
             own owner allows a place, whatever its home's grant says (SPEC 6.7, the confused deputy)
  grants     home-signed grant copies naming this device (protocol.grant_copy), as received
  skills     home-signed skill copies (sync.py), one per lineage
  done       every request id this device started, then its result digest (at most once, SPEC 15.5)
  queue      results it could not deliver while the home was unreachable (at most QUEUE_MAX, QUEUE_DAYS days)

Writers are the device's own code (embody.py, sync.py, the device-side commands of cli.py); nothing the home sends
writes `allow` or `home`'s pinned key.
"""

from __future__ import annotations

from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import pwd
import sqlite3

from .. import vocab

QUEUE_MAX = 1000
QUEUE_DAYS = 7
ALLOW_SCOPES = ("path_prefix", "domain")
_SCHEMA = """
CREATE TABLE IF NOT EXISTS home(
  id INTEGER PRIMARY KEY CHECK(id = 1),
  url TEXT NOT NULL,
  home_key BLOB NOT NULL CHECK(length(home_key) = 32),
  home_fingerprint TEXT NOT NULL,
  device TEXT NOT NULL CHECK(length(device) = 16 AND device NOT GLOB '*[^0-9a-f]*'),
  label TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('pending', 'enrolled', 'revoked')),
  counter INTEGER NOT NULL DEFAULT 0 CHECK(counter >= 0),
  updated_at REAL NOT NULL);
CREATE TRIGGER IF NOT EXISTS home_pinned BEFORE UPDATE OF home_key, home_fingerprint, device ON home
  BEGIN SELECT RAISE(ABORT, 'the home key and this device are pinned at enrolment'); END;
CREATE TRIGGER IF NOT EXISTS home_counter_rises BEFORE UPDATE OF counter ON home WHEN NEW.counter <= OLD.counter
  BEGIN SELECT RAISE(ABORT, 'the message counter only rises'); END;
CREATE TRIGGER IF NOT EXISTS home_revoked_stays BEFORE UPDATE OF state ON home WHEN OLD.state = 'revoked'
  BEGIN SELECT RAISE(ABORT, 'a revoked device enrols again only as a new device'); END;
CREATE TABLE IF NOT EXISTS allow(
  environment TEXT NOT NULL,
  scope_kind TEXT NOT NULL CHECK(scope_kind IN ('path_prefix', 'domain')),
  scope_value TEXT NOT NULL,
  risk_max TEXT NOT NULL,
  levels TEXT NOT NULL CHECK(json_valid(levels) AND json_type(levels) = 'array'),
  created_at REAL NOT NULL,
  PRIMARY KEY(environment, scope_kind, scope_value));
CREATE TABLE IF NOT EXISTS grants(
  id TEXT PRIMARY KEY,
  copy TEXT NOT NULL CHECK(json_valid(copy)),
  received_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS skills(
  lineage TEXT PRIMARY KEY,
  version INTEGER NOT NULL CHECK(version >= 1),
  state TEXT NOT NULL,
  body_digest TEXT NOT NULL,
  copy TEXT NOT NULL CHECK(json_valid(copy)),
  received_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS done(
  request TEXT PRIMARY KEY,
  state TEXT NOT NULL CHECK(state IN ('started', 'finished')),
  result_digest TEXT,
  at REAL NOT NULL,
  CHECK((state = 'finished') = (result_digest IS NOT NULL)));
CREATE TRIGGER IF NOT EXISTS done_finishes_once BEFORE UPDATE ON done WHEN OLD.state = 'finished'
  BEGIN SELECT RAISE(ABORT, 'a request is finished once'); END;
CREATE TABLE IF NOT EXISTS queue(
  request TEXT PRIMARY KEY,
  message TEXT NOT NULL CHECK(json_valid(message)),
  at REAL NOT NULL);
"""
TABLES = ("home", "allow", "grants", "skills", "done", "queue")


def embodiment_path(individual) -> Path:
    p = Path(individual)
    return p.with_name(p.name + ".embodiment.sqlite")


def key_path(individual) -> Path:
    """The device key (SPEC 15.2: `<embodiment stem>.device-key`)."""
    p = Path(individual)
    return p.with_name(p.name + ".device-key")


def connect(path) -> sqlite3.Connection:
    """The embodiment file, created 0600 with its tables when absent."""
    path = Path(path)
    if not path.exists():
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        os.close(fd)
    db = sqlite3.connect(path, timeout=10, isolation_level=None, check_same_thread=False)
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript(_SCHEMA)
    return db


@contextmanager
def write(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
    except BaseException:
        db.execute("ROLLBACK")
        raise
    db.execute("COMMIT")


def home(db) -> dict | None:
    row = db.execute("SELECT url, home_key, home_fingerprint, device, label, state, counter FROM home").fetchone()
    if row is None:
        return None
    return dict(zip(("url", "home_key", "home_fingerprint", "device", "label", "state", "counter"), row))


def pin_home(db, url: str, home_key: bytes, home_fingerprint: str, device: str, label: str, now: float) -> None:
    """The home this device asked to embody, pinned once (a device has one home; a new home is a new device)."""
    with write(db):
        if db.execute("SELECT 1 FROM home").fetchone() is not None:
            raise ValueError("this device has a home already")
        db.execute("INSERT INTO home(id, url, home_key, home_fingerprint, device, label, state, updated_at) "
                   "VALUES(1, ?, ?, ?, ?, ?, 'pending', ?)", (url, home_key, home_fingerprint, device, label, now))


def next_counter(db) -> int:
    with write(db):
        db.execute("UPDATE home SET counter = counter + 1")
        return db.execute("SELECT counter FROM home").fetchone()[0]


def set_state(db, state: str, now: float) -> None:
    with write(db):
        db.execute("UPDATE home SET state=?, updated_at=? WHERE state <> ?", (state, now, state))


def forget_home_copies(db, now: float) -> None:
    """SPEC 15.8: the home revoked this device: its grant and skill copies and its undelivered results go; the row of
    its home stays, `revoked`, so it never acts for it again."""
    with write(db):
        db.execute("DELETE FROM grants")
        db.execute("DELETE FROM skills")
        db.execute("DELETE FROM queue")
        db.execute("UPDATE home SET state='revoked', updated_at=? WHERE state <> 'revoked'", (now,))


# ---- the device owner's allow-list -----------------------------------------------------------------------------------

def protected(db) -> tuple:
    """What no allowed folder may hold or lie inside (ruling R-17; review N4), each a real path: the device's own files
    (its individual, the embodiment file `db` is, its key, the individual's checkpoints and `<stem>.nervous` folder)
    and vocab.PROTECTED_HOME_DIRS under this user's home ($HOME and the account's own home)."""
    own = []
    for _, name, file in db.execute("PRAGMA database_list"):
        if name == "main" and file and file.endswith(".embodiment.sqlite"):
            individual = Path(file[:-len(".embodiment.sqlite")])
            own = [individual, Path(file), key_path(individual), individual.with_name(individual.stem + ".checkpoints"),
                   individual.with_name(individual.stem + ".nervous")]
    homes = {os.path.expanduser("~"), pwd.getpwuid(os.getuid()).pw_dir}
    from ..authority import code_protected
    dirs = vocab.PROTECTED_HOME_DIRS + vocab.MAC_PROTECTED_HOME_DIRS            # Day 1 package 5 (T-2): and the code
    return tuple(sorted({os.path.realpath(p) for p in own} | set(code_protected())
                        | {os.path.realpath(os.path.join(h, d)) for h in homes for d in dirs}))


def allow(db, environment: str, scope_kind: str, scope_value: str, risk_max: str, levels, now: float) -> None:
    """Add (or replace) one allow-list row; called only by the device owner's command. An allowed folder never holds
    or lies inside a folder of `protected`."""
    if environment not in vocab.ENVIRONMENT_KINDS or scope_kind not in ALLOW_SCOPES \
            or risk_max not in vocab.RISK_CLASSES:
        raise ValueError("an allowed place names an environment kind, a scope and a risk of the vocabulary")
    levels = sorted(set(levels))
    if not levels or any(level not in vocab.LEVELS for level in levels):
        raise ValueError("an allowed place names the levels it allows")
    if scope_kind == "path_prefix":
        if not os.path.isabs(scope_value) or not os.path.isdir(scope_value):
            raise ValueError("an allowed folder is an absolute path to a folder of this device")
        scope_value = os.path.realpath(scope_value)
        if scope_value == "/":
            raise ValueError("the whole disk is never allowed")
        for root in protected(db):
            if root == scope_value or root.startswith(scope_value.rstrip("/") + "/") \
                    or scope_value.startswith(root.rstrip("/") + "/"):
                raise ValueError(f"{scope_value} holds or lies inside {root}: this device's own embodiment files and "
                                 "key, NeuroSciFi's settings and data, the session's start-up settings and your keys "
                                 "are never allowed")
    with write(db):
        db.execute("INSERT OR REPLACE INTO allow(environment, scope_kind, scope_value, risk_max, levels, created_at) "
                   "VALUES(?, ?, ?, ?, ?, ?)", (environment, scope_kind, scope_value, risk_max, json.dumps(levels),
                                                 now))


def disallow(db, environment: str, scope_kind: str, scope_value: str) -> int:
    with write(db):
        return db.execute("DELETE FROM allow WHERE environment=? AND scope_kind=? AND scope_value=?",
                          (environment, scope_kind, scope_value)).rowcount


def allowed(db) -> list:
    return [{"environment": e, "scope_kind": k, "scope_value": v, "risk_max": r, "levels": tuple(json.loads(lv))}
            for e, k, v, r, lv in db.execute("SELECT environment, scope_kind, scope_value, risk_max, levels FROM "
                                             "allow ORDER BY environment, scope_kind, scope_value")]


# ---- copies, at most once, the queue ---------------------------------------------------------------------------------

def put_grant(db, grant_id: str, copy: dict, now: float) -> None:
    with write(db):
        db.execute("INSERT OR REPLACE INTO grants(id, copy, received_at) VALUES(?, ?, ?)",
                   (grant_id, json.dumps(copy, sort_keys=True), now))


def start(db, request_id: str, now: float) -> bool:
    """Record that this device starts a request, before it performs anything; False when it started it before
    (a re-delivery: it is never performed twice)."""
    try:
        with write(db):
            db.execute("INSERT INTO done(request, state, at) VALUES(?, 'started', ?)", (request_id, now))
        return True
    except sqlite3.IntegrityError:
        return False


def finish(db, request_id: str, result_digest: str, now: float) -> None:
    with write(db):
        db.execute("UPDATE done SET state='finished', result_digest=?, at=? WHERE request=? AND state='started'",
                   (result_digest, now, request_id))


def enqueue(db, request_id: str, message: dict, now: float) -> bool:
    """Keep a result the home could not take now; False when the queue is full."""
    with write(db):
        db.execute("DELETE FROM queue WHERE at < ?", (now - QUEUE_DAYS * 86400.0,))
        if db.execute("SELECT count(*) FROM queue").fetchone()[0] >= QUEUE_MAX:
            return False
        db.execute("INSERT OR REPLACE INTO queue(request, message, at) VALUES(?, ?, ?)",
                   (request_id, json.dumps(message, sort_keys=True), now))
    return True


def queued(db) -> list:
    return [(r, json.loads(m)) for r, m in db.execute("SELECT request, message FROM queue ORDER BY at, request")]


def dequeue(db, request_id: str) -> None:
    with write(db):
        db.execute("DELETE FROM queue WHERE request=?", (request_id,))


def counts(path) -> dict:
    """{table: rows} of an embodiment file, for the forget rules' tests and `mesh status`."""
    with closing(connect(path)) as db:
        return {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES}


__all__ = ["ALLOW_SCOPES", "QUEUE_DAYS", "QUEUE_MAX", "TABLES", "allow", "allowed", "connect", "counts", "dequeue",
           "disallow", "embodiment_path", "enqueue", "finish", "forget_home_copies", "home", "key_path",
           "next_counter", "pin_home", "protected", "put_grant", "queued", "set_state", "start", "write"]
