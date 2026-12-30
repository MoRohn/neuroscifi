"""The single writer of `growth_forecasts` (schema 42).

`commit` writes what is expected before the step, preparation or wait it describes starts: its probability, inputs,
alternatives, choice and version are never rewritten. `resolve` writes the outcome once (Conflict the second time) and
never before the commit. Outcomes: `hit`; `miss`, an observed expiry; `failed`, observed and against the forecast after
an attempt; `expired`, a choice or a window that closed unused; `unknown`, incomplete observation, never read as a
failure. `revise` writes a new row and closes the old one as `revised`, which is never scored.
"""
from __future__ import annotations

from ..instance import store as instance_store
from ..instance.errors import Conflict, NotFound, ValidationError
from . import vocab
from .store import dumps, new_id, put, row_of, transaction, word

COLUMNS = ("id", "kind", "opportunity_id", "project_digest", "subject", "rank", "probability", "inputs",
           "alternatives", "choice", "without", "version", "demand", "operation", "check_word", "committed_at",
           "due_at", "expires_at", "revises", "state", "outcome", "ready", "resolved_at", "resolved_ref")
JSON_COLUMNS = ("inputs", "alternatives")


def commit(db, *, kind: str, subject: str, inputs: dict, version: str, check_word: str, now: float, expires_at: float,
           probability: float | None = None, opportunity_id: str | None = None, project: str | None = None,
           rank: int = 1, alternatives=(), choice: str = "", without: str = "", demand: str = "", operation: str = "",
           due_at: float | None = None) -> str:
    """Write a forecast, open. `probability` is None for an `abstain`, and only then may be left out."""
    from .store import project_digest

    word(kind, vocab.FORECAST_KINDS, "a forecast's kind")
    word(check_word, vocab.CHECK_WORDS, "a forecast's check")
    word(demand, vocab.DEMANDS, "a demand", empty=True)
    if (probability is None) != (kind == "abstain") or not (
            probability is None or instance_store.sound_number(probability, 0, 1)):
        raise ValidationError("a forecast has a probability from 0 to 1, and an abstention none")
    with transaction(db):
        return _insert(db, {
            "kind": kind, "opportunity_id": opportunity_id,
            "project_digest": None if project is None else project_digest(db, project), "subject": subject,
            "rank": rank, "probability": probability, "inputs": dumps(inputs), "alternatives": dumps(list(alternatives)),
            "choice": choice, "without": without, "version": version, "demand": demand, "operation": operation,
            "check_word": check_word, "committed_at": now, "due_at": due_at, "expires_at": expires_at})


def _insert(db, values: dict) -> str:
    forecast_id = new_id("forecast")
    db.execute(f"INSERT INTO growth_forecasts(id, {', '.join(values)}) VALUES(?{', ?' * len(values)})",
               (forecast_id, *values.values()))
    return forecast_id


def get(db, forecast_id: str) -> dict | None:
    row = db.execute(f"SELECT {', '.join(COLUMNS)} FROM growth_forecasts WHERE id=?", (forecast_id,)).fetchone()
    return row_of(COLUMNS, row, JSON_COLUMNS) if row else None


def forecasts(db, *, kind: str | None = None, state: str | None = None, subject: str | None = None) -> list[dict]:
    """Forecasts in the order written."""
    return [row_of(COLUMNS, r, JSON_COLUMNS) for r in db.execute(
        f"SELECT {', '.join(COLUMNS)} FROM growth_forecasts WHERE (? IS NULL OR kind=?) AND (? IS NULL OR state=?) "
        "AND (? IS NULL OR subject=?) ORDER BY rowid", (kind, kind, state, state, subject, subject))]


def newest(db, kind: str, subject: str) -> dict | None:
    """The forecast of a kind and subject written last."""
    row = db.execute(f"SELECT {', '.join(COLUMNS)} FROM growth_forecasts WHERE kind=? AND subject=? "
                     "ORDER BY rowid DESC LIMIT 1", (kind, subject)).fetchone()
    return row_of(COLUMNS, row, JSON_COLUMNS) if row else None


def past_due(db, now: float) -> list[dict]:
    """The open forecasts whose window has closed, for the caller to resolve."""
    return [f for f in forecasts(db, state="open") if f["expires_at"] <= now]


def resolve(db, forecast_id: str, outcome: str, now: float, *, ready: bool | None = None,
            ref: str | None = None) -> None:
    """Write the outcome, once. `ready` (a `need`): whether a validated capability was active before the request."""
    word(outcome, vocab.OUTCOMES, "an outcome")
    with transaction(db):
        row = db.execute("SELECT state, committed_at FROM growth_forecasts WHERE id=?", (forecast_id,)).fetchone()
        if row is None:
            raise NotFound("no such forecast")
        if row[0] != "open":
            raise Conflict(f"the forecast is {row[0]}")
        if now < row[1]:
            raise ValidationError("an outcome is never older than its forecast")
        db.execute("UPDATE growth_forecasts SET state='resolved', outcome=?, ready=?, resolved_at=?, resolved_ref=? "
                   "WHERE id=?", (outcome, None if ready is None else int(ready), now, ref, forecast_id))


def revise(db, forecast_id: str, now: float, **changes) -> str:
    """Replace an open forecast: a new row, committed now, with `changes`, naming the old one, which is closed as
    `revised`. Returns the new id."""
    fixed = {"id", "kind", "revises", "committed_at", "state", "outcome", "ready", "resolved_at", "resolved_ref"}
    if set(changes) - (set(COLUMNS) - fixed):
        raise ValidationError("a revision changes what was forecast, not which forecast or what came of it")
    with transaction(db):
        old = get(db, forecast_id)
        if old is None:
            raise NotFound("no such forecast")
        if old["state"] != "open":
            raise Conflict(f"the forecast is {old['state']}")
        values = {k: v for k, v in (old | changes).items() if k not in fixed - {"kind"}}
        db.execute("UPDATE growth_forecasts SET state='revised' WHERE id=?", (forecast_id,))
        return _insert(db, values | {n: dumps(values[n]) for n in JSON_COLUMNS}
                       | {"committed_at": now, "revises": forecast_id})


def _unknown(db, where: str, params: tuple, now: float) -> int:
    """Resolve open rows `unknown`, at their commit when the clock says earlier."""
    return db.execute("UPDATE growth_forecasts SET state='resolved', outcome='unknown', "
                      f"resolved_at=max(?, committed_at) WHERE state='open' AND {where}", (now, *params)).rowcount


def close_unknown(db, opportunity_id: str, now: float) -> int:
    """The open forecasts of a withdrawn opportunity can no longer be observed."""
    return _unknown(db, "opportunity_id=?", (opportunity_id,), now)


def forget_project(db, digest: str, opportunities) -> int:
    """A removed project's open forecasts go, and every forecast of its `opportunities`, which go too; its digest is
    cleared from the others. Returns the rows changed."""
    gone = sum(db.execute("DELETE FROM growth_forecasts WHERE opportunity_id=?", (i,)).rowcount for i in opportunities)
    gone += db.execute("DELETE FROM growth_forecasts WHERE project_digest=? AND state='open'", (digest,)).rowcount
    return gone + db.execute("UPDATE growth_forecasts SET project_digest=NULL WHERE project_digest=?", (digest,)).rowcount


def forget_subject(db, kind: str, subject: str, before: float | None = None) -> int:
    """Delete the forecasts of a kind about a subject, open ones too (`before`: only those written earlier). A restore
    does not bring them back (`carry`)."""
    with transaction(db):
        return db.execute("DELETE FROM growth_forecasts WHERE kind=? AND subject=? AND (? IS NULL OR committed_at<?)",
                          (kind, subject, before, before)).rowcount


def carry(live: list, copy, keep, now: float) -> set:
    """In a restored copy: the forecasts both files hold, as the live file has them, of the kept opportunities or of
    none; an open one whose window has closed is resolved `unknown`, and so is every open `need`: the copy does not know
    what was asked since it was made. Returns their ids."""
    mine = {i for (i,) in copy.execute("SELECT id FROM growth_forecasts")}
    rows = [r for r in live if r["id"] in mine and (r["opportunity_id"] is None or r["opportunity_id"] in keep)]
    copy.execute("DELETE FROM growth_forecasts")
    put(copy, "growth_forecasts", rows)
    _unknown(copy, "(expires_at<=? OR kind='need')", (now,), now)
    return {r["id"] for r in rows}
