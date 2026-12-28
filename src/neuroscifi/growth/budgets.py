"""The single writer of `growth_days` (schema 42): the research tasks growth submitted per local day, and for which
opportunities. The count only goes up: forgetting the task refunds nothing, and an opportunity submitted today or
yesterday is not submitted again."""
from __future__ import annotations

from datetime import date, timedelta
import json
import re

from ..instance.errors import ValidationError
from .store import dumps, put, transaction


def _day(day: str) -> date:
    try:
        if len(day) == 10:
            return date.fromisoformat(day)
    except (TypeError, ValueError):
        pass
    raise ValidationError("a day is YYYY-MM-DD")


def day(db, name: str) -> tuple[int, list]:
    """(research tasks submitted, the opportunity digests) of a local day."""
    row = db.execute("SELECT research, submitted FROM growth_days WHERE day=?", (name,)).fetchone()
    return (row[0], json.loads(row[1])) if row else (0, [])


def charge_research(db, name: str, digest: str, cap: int, *, elapsed: float = 0.0) -> bool:
    """Count one research task for the opportunity `digest`, in the transaction that precedes its submission. False,
    and nothing is counted, when the last 24 hours are at `cap` (today's, and yesterday's weighted by the share of it
    still inside them: `elapsed` is the share of today already gone) or the opportunity was submitted today or
    yesterday."""
    before = (_day(name) - timedelta(days=1)).isoformat()
    if not (isinstance(digest, str) and re.fullmatch("[0-9a-f]{32}", digest)):
        raise ValidationError("an opportunity's digest is 32 hex characters")
    if not 0 <= elapsed <= 1:
        raise ValidationError("the share of a day is from 0 to 1")
    with transaction(db):
        (today, submitted), (yesterday, earlier) = day(db, name), day(db, before)
        if digest in submitted or digest in earlier or today + yesterday * (1 - elapsed) + 1 > cap:
            return False
        # (no upsert: the trigger that refuses a second row of a day fires before its conflict is looked at)
        text = dumps([*submitted, digest])
        if db.execute("UPDATE growth_days SET research=research+1, submitted=? WHERE day=?", (text, name)).rowcount == 0:
            db.execute("INSERT INTO growth_days(day, research, submitted) VALUES(?,1,?)", (name, text))
    return True


def carry(live: list, copy) -> None:
    """In a restored copy: per day the higher count and the opportunities of both files."""
    mine = {d: (n, json.loads(s)) for d, n, s in copy.execute("SELECT day, research, submitted FROM growth_days")}
    theirs = {r["day"]: (r["research"], json.loads(r["submitted"])) for r in live}
    copy.execute("DELETE FROM growth_days")
    none = (0, [])
    put(copy, "growth_days", [
        {"day": d, "research": max(mine.get(d, none)[0], theirs.get(d, none)[0]),
         "submitted": dumps(list(dict.fromkeys(theirs.get(d, none)[1] + mine.get(d, none)[1])))}
        for d in sorted({*mine, *theirs})])
