"""The single writer of `rest_periods` (schema 42): one period open at a time, held under a lease by one worker. A
write by a worker that no longer holds it raises LostLease and changes nothing. Storage only: whether a period may open
is the caller's to decide."""
from __future__ import annotations

import json
import secrets

from ..instance import schema
from ..instance.errors import LostLease, ValidationError
from .observe import transaction

TTL = 120.0
CLOSE_REASONS = schema.REST_CLOSE_REASONS
HANDOFFS = schema.REST_HANDOFFS
COLUMNS = ("id", "state", "opened_at", "closed_at", "close_reason", "entry", "gap_seconds", "horizon_seconds",
           "forecast_id", "holder", "lease_mono", "lease_boot", "spent", "handoff")
_CLOSE = ("state='closed', closed_at=max(opened_at, ?), close_reason=?, holder='', lease_mono=NULL, lease_boot=NULL")


def open(db, holder: str, *, entry: str, gap_seconds: int, horizon_seconds: int, forecast_id: str, now: float,
         mono: float, boot: str, ttl: float = TTL) -> str | None:
    """Open a period and return its id, or None when one is open (another worker holds it)."""
    if entry not in schema.REST_ENTRIES or not holder:
        raise ValidationError(f"a period has a holder, and an entry of {', '.join(schema.REST_ENTRIES)}")
    period_id = schema.REST_ID_PREFIXES["period"] + secrets.token_hex(16)
    with transaction(db):
        if current(db) is not None:
            return None
        db.execute("INSERT INTO rest_periods(id, state, opened_at, entry, gap_seconds, horizon_seconds, forecast_id, "
                   "holder, lease_mono, lease_boot) VALUES(?,'open',?,?,?,?,?,?,?,?)",
                   (period_id, now, entry, gap_seconds, horizon_seconds, forecast_id, holder, mono + ttl, boot))
    return period_id


def _read(row) -> dict:
    out = dict(zip(COLUMNS, row))
    return out | {"spent": json.loads(out["spent"])}


def current(db) -> dict | None:
    """The open period."""
    row = db.execute(f"SELECT {', '.join(COLUMNS)} FROM rest_periods WHERE state='open'").fetchone()
    return _read(row) if row else None


def periods(db, limit: int = 100) -> list[dict]:
    """Periods, newest first."""
    return [_read(r) for r in db.execute(
        f"SELECT {', '.join(COLUMNS)} FROM rest_periods ORDER BY opened_at DESC, rowid DESC LIMIT ?", (int(limit),))]


def _fenced(db, sets: str, params: tuple, period_id: str, holder: str) -> None:
    if db.execute(f"UPDATE rest_periods SET {sets} WHERE id=? AND holder=? AND state='open'",
                  (*params, period_id, holder)).rowcount != 1:
        raise LostLease("the period is no longer held by this worker")


def renew(db, period_id: str, holder: str, mono: float, ttl: float = TTL) -> None:
    with transaction(db):
        _fenced(db, "lease_mono=?", (mono + ttl,), period_id, holder)


def spend(db, period_id: str, holder: str, **figures) -> None:
    """Add to what the period spent (seconds, steps, operations, tasks)."""
    if set(figures) - {"seconds", "steps", "operations", "tasks"} or any(n < 0 for n in figures.values()):
        raise ValidationError("a period spends seconds, steps, operations and tasks")
    with transaction(db):
        row = db.execute("SELECT spent FROM rest_periods WHERE id=?", (period_id,)).fetchone()
        spent = json.loads(row[0]) if row else {}
        spent |= {name: spent.get(name, 0) + n for name, n in figures.items()}
        _fenced(db, "spent=?", (json.dumps(spent, sort_keys=True, separators=(",", ":")),), period_id, holder)


def hand_off(db, period_id: str, holder: str, word: str) -> None:
    """Record that the period gave work to Sleep, or took some from it: one after the other is `both`."""
    if word not in HANDOFFS:
        raise ValidationError(f"a handoff is one of {', '.join(HANDOFFS)}")
    with transaction(db):
        _fenced(db, "handoff=CASE WHEN handoff IN ('', ?) THEN ? ELSE 'both' END", (word, word), period_id, holder)


def close(db, period_id: str, holder: str, reason: str, now: float) -> None:
    if reason not in CLOSE_REASONS:
        raise ValidationError(f"a period closes for {', '.join(CLOSE_REASONS)}")
    with transaction(db):
        _fenced(db, _CLOSE, (now, reason), period_id, holder)


def expire(db, now: float, mono: float, boot: str) -> int:
    """Close the open period as `lost` when its lease is over (growth.queue.lease_over); returns how many closed."""
    from ..growth import queue

    with transaction(db):
        held = current(db)
        if held is None or not queue.lease_over(held["holder"], held["lease_mono"], held["lease_boot"], mono, boot):
            return 0
        _fenced(db, _CLOSE, (now, "lost"), held["id"], held["holder"])
    return 1


def carry(live: list | None, copy, now: float) -> int:
    """In a restored copy: the live file's periods (None: its own), an open one closed `restored`."""
    from ..growth import store as growth

    if live is not None:
        copy.execute("DELETE FROM rest_periods")
        growth.put(copy, "rest_periods", live)
    copy.execute(f"UPDATE rest_periods SET {_CLOSE} WHERE state='open'", (now, "restored"))
    return len(live or ())
