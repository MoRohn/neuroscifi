"""The single writer of `growth_steps` (schema 42): the work queue, one short transaction per call.

A step is `add`ed once per idempotency key and `take`n under a lease by one holder, at most one leased step per subject
(a skill lineage). Every later write is fenced on the holder: LostLease when it is no longer theirs, and nothing is
written. `intend` records what will be done before it is done, `finish` what it did, once; `release` gives it back.

A lease is over (`lease_over`) when its monotonic time has passed on the same boot, on another boot, or when its holder
is a dead process of this host. Wall time never ends or extends one, so a clock set back cannot freeze the queue.

Whoever takes a step for which `probe_needed` is true (its intent is written and its effect is not) first asks the
records whether the effect happened, whatever brought the step back: a reclaim, a release, an exception.
"""
from __future__ import annotations

import hashlib
import re
import sqlite3

from ..instance.errors import LostLease, NotFound, ValidationError
from . import vocab
from .store import check_id, dumps, new_id, put, row_of, transaction, word

TTL = 120.0
COLUMNS = ("id", "opportunity_id", "kind", "seq", "subject", "idem", "state", "why", "holder", "lease_until",
           "lease_mono", "lease_boot", "mode", "owner_ref", "sleep_step", "intent", "effect", "tries", "not_before",
           "expires_at", "cost", "created_at", "started_at", "finished_at")
JSON_COLUMNS = ("intent", "effect", "cost")
_FREE = "holder='', lease_until=NULL, lease_mono=NULL, lease_boot=NULL, owner_ref=NULL, sleep_step=NULL"
_OWNER = re.compile(r"(period:rp_|cycle:slc_)[0-9a-f]{32}")
_FREED = {"holder": "", "lease_until": None, "lease_mono": None, "lease_boot": None, "owner_ref": None,
          "sleep_step": None}


def add(db, opportunity_id: str, kind: str, seq: int, inputs: dict, now: float, *, subject: str = "",
        not_before: float | None = None, expires_at: float | None = None) -> str:
    """Queue a step. The same opportunity, kind, sequence number and inputs is the same step: its id is returned and
    nothing is written."""
    check_id(opportunity_id, "opportunity")
    word(kind, vocab.STEP_KINDS, "a step's kind")
    if isinstance(seq, bool) or not isinstance(seq, int) or seq < 1:
        raise ValidationError("a step's sequence number starts at 1")
    idem = f"{opportunity_id}:{kind}:{seq}:{hashlib.sha256(dumps(inputs).encode()).hexdigest()[:16]}"
    with transaction(db):
        held = db.execute("SELECT id FROM growth_steps WHERE idem=?", (idem,)).fetchone()
        if held is not None:
            return held[0]
        if db.execute("SELECT 1 FROM growth_opportunities WHERE id=?", (opportunity_id,)).fetchone() is None:
            raise NotFound("no such opportunity")
        step_id = new_id("step")
        db.execute("INSERT INTO growth_steps(id, opportunity_id, kind, seq, subject, idem, state, not_before, "
                   "expires_at, created_at) VALUES(?,?,?,?,?,?,'queued',?,?,?)",
                   (step_id, opportunity_id, kind, seq, subject, idem, not_before, expires_at, now))
    return step_id


def get(db, step_id: str) -> dict | None:
    row = db.execute(f"SELECT {', '.join(COLUMNS)} FROM growth_steps WHERE id=?", (step_id,)).fetchone()
    return row_of(COLUMNS, row, JSON_COLUMNS) if row else None


def steps(db, *, opportunity_id: str | None = None, state: str | None = None) -> list[dict]:
    """Steps in the order written."""
    return [row_of(COLUMNS, r, JSON_COLUMNS) for r in db.execute(
        f"SELECT {', '.join(COLUMNS)} FROM growth_steps WHERE (? IS NULL OR opportunity_id=?) AND (? IS NULL OR state=?) "
        "ORDER BY rowid", (opportunity_id, opportunity_id, state, state))]


def ready(db, now: float) -> list[dict]:
    """The queued steps that may be taken now, oldest first."""
    return [row_of(COLUMNS, r, JSON_COLUMNS) for r in db.execute(
        f"SELECT {', '.join(COLUMNS)} FROM growth_steps WHERE state='queued' AND coalesce(not_before, 0)<=? "
        "AND coalesce(expires_at, 1e18)>? ORDER BY rowid", (now, now))]


def probe_needed(step: dict) -> bool:
    return step["intent"] is not None and step["effect"] is None


def take(db, step_id: str, holder: str, *, mode: str, owner_ref: str, sleep_step: str | None = None, now: float,
         mono: float, boot: str, ttl: float = TTL) -> bool:
    """Lease a queued step whose time has come: True, or False (busy) when another holds it, it waits or has expired,
    or a step of the same subject is leased."""
    word(mode, vocab.MODES, "a mode")
    if not holder:
        raise ValidationError("a lease names its holder")
    if not (isinstance(owner_ref, str) and _OWNER.fullmatch(owner_ref)):
        raise ValidationError("a step is taken for a period or a cycle")
    try:
        with transaction(db):
            return db.execute(
                "UPDATE growth_steps SET state='leased', holder=?, lease_until=?, lease_mono=?, lease_boot=?, mode=?, "
                "owner_ref=?, sleep_step=?, tries=tries+1, started_at=coalesce(started_at, ?) WHERE id=? "
                "AND state='queued' AND coalesce(not_before, 0)<=? AND coalesce(expires_at, 1e18)>?",
                (holder, now + ttl, mono + ttl, boot, mode, owner_ref, sleep_step, now, step_id, now, now)
            ).rowcount == 1
    except sqlite3.IntegrityError as exc:
        if "growth_steps.subject" in str(exc):          # another step of the subject is leased
            return False
        raise


def _fenced(db, sets: str, params: tuple, step_id: str, holder: str) -> None:
    if db.execute(f"UPDATE growth_steps SET {sets} WHERE id=? AND holder=? AND state='leased'",
                  (*params, step_id, holder)).rowcount != 1:
        raise LostLease("the step is no longer held by this worker")


def renew(db, step_id: str, holder: str, now: float, mono: float, ttl: float = TTL) -> None:
    with transaction(db):
        _fenced(db, "lease_until=?, lease_mono=?", (now + ttl, mono + ttl), step_id, holder)


def assert_held(db, step_id: str, holder: str) -> None:
    """LostLease unless `holder` holds the step: for use inside another writer's transaction."""
    if db.execute("SELECT 1 FROM growth_steps WHERE id=? AND holder=? AND state='leased'",
                  (step_id, holder)).fetchone() is None:
        raise LostLease("the step is no longer held by this worker")


def intend(db, step_id: str, holder: str, intent: dict) -> None:
    """Record what is about to be done, before it is."""
    with transaction(db):
        _fenced(db, "intent=?", (dumps(intent),), step_id, holder)


def finish(db, step_id: str, holder: str, state: str, *, effect: dict | None = None, why: str = "",
           cost: dict | None = None, now: float) -> None:
    """End the step in one of vocab.STEP_FINISHED, with what it did (after its intent) and what it cost."""
    word(state, vocab.STEP_FINISHED, "a finished step's state")
    with transaction(db):
        _fenced(db, f"state=?, effect=coalesce(?, effect), why=?, cost=?, finished_at=max(?, created_at), {_FREE}",
                (state, None if effect is None else dumps(effect), why, dumps(cost or {}), now), step_id, holder)


def release(db, step_id: str, holder: str, *, not_before: float | None = None, why: str = "") -> None:
    """Give the step back to the queue; its intent stays. `error` is counted (`errors`), any other word is not."""
    with transaction(db):
        _fenced(db, f"state='queued', not_before=?, why=?, cost=?, {_FREE}",
                (not_before, why, dumps(_returned(db, step_id, why))), step_id, holder)


def _returned(db, step_id: str, why: str) -> dict:
    """What an unfinished step holds as its cost: how often its work raised, and how often in a row its worker was lost with
    it. What it ends with replaces it."""
    errors, lost = returns(get(db, step_id) or {"cost": {}})
    counts = {"errors": errors + (why == "error"), "lost": lost + 1 if why == "lost" else 0}
    return {k: n for k, n in counts.items() if n}


def returns(step: dict) -> tuple[int, int]:
    """(the times a queued step raised, the last times in a row that its worker was lost)."""
    return step["cost"].get("errors", 0), step["cost"].get("lost", 0)


def put_off(db, step_id: str, until: float) -> None:
    """A queued step waits until then, and what counted against it is counted anew."""
    with transaction(db):
        db.execute("UPDATE growth_steps SET not_before=?, cost='{}' WHERE id=? AND state='queued'", (until, step_id))


def lease_over(holder: str, lease_mono: float, lease_boot: str, mono: float, boot: str) -> bool:
    from ..webcortex import services

    return lease_boot != boot or mono > lease_mono or services.holder_alive(holder) is False


def reclaim(db, mono: float, boot: str) -> int:
    """Put every step whose lease is over back in the queue, counted as `lost`; returns how many."""
    with transaction(db):
        over = [(i, h) for i, h, m, b in db.execute(
            "SELECT id, holder, lease_mono, lease_boot FROM growth_steps WHERE state='leased'").fetchall()
            if lease_over(h, m, b, mono, boot)]
        for step_id, holder in over:
            _fenced(db, f"state='queued', why='lost', cost=?, {_FREE}", (dumps(_returned(db, step_id, "lost")),),
                    step_id, holder)
    return len(over)


def expire(db, now: float) -> int:
    """End the queued steps whose time has passed; returns how many."""
    with transaction(db):
        return db.execute("UPDATE growth_steps SET state='expired', finished_at=? WHERE state='queued' "
                          "AND expires_at<=?", (now, now)).rowcount


def on_clock_break(db, now: float) -> int:
    """After the clock went back: no queued step written later than `now`, and no opportunity, waits beyond `now`."""
    from . import store

    with transaction(db):
        return store.on_clock_break(db, now) + db.execute(
            "UPDATE growth_steps SET not_before=min(not_before, ?), expires_at=min(expires_at, ?) "
            "WHERE state='queued' AND max(created_at, coalesce(started_at, 0))>?", (now, now, now)).rowcount


def drop_unfinished(db, opportunity_id: str) -> int:
    """The steps of a withdrawn opportunity that are still queued or leased go; what ended, well or not, is kept."""
    return db.execute("DELETE FROM growth_steps WHERE opportunity_id=? AND state IN ('queued','leased')",
                      (opportunity_id,)).rowcount


def drop(db, opportunity_id: str) -> int:
    """Every step of an opportunity that is itself removed (store.forget_project)."""
    return db.execute("DELETE FROM growth_steps WHERE opportunity_id=?", (opportunity_id,)).rowcount


def carry(live: list | None, copy, keep) -> set:
    """In a restored copy: the live file's steps of the kept opportunities, every lease cleared (`live` None: the
    copy's own). Returns their ids."""
    if live is None:
        copy.execute(f"UPDATE growth_steps SET state='queued', why='restored', {_FREE} WHERE state='leased'")
        return set()
    copy.execute("DELETE FROM growth_steps")
    rows = [r | ({"state": "queued", "why": "restored", **_FREED} if r["state"] == "leased" else {})
            for r in live if r["opportunity_id"] in keep]
    put(copy, "growth_steps", rows)
    return {r["id"] for r in rows}
