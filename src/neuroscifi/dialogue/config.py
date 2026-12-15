"""The conversation settings: one `meta` row (KEY) as JSON; absent or damaged reads the defaults below, and says so.

  talk       Neuro answers ordinary conversation (off: every surface behaves as before this package)
  learn      it learns from conversation how this person likes to be talked to (off: nothing new is observed, and what
             was learned from behaviour is not applied; instructions the person gave stay in force)
  keep_days  how long what was said is kept, 1 to 3650"""
from __future__ import annotations

import json

KEY = "dialogue"
DEFAULTS = {"talk": True, "learn": True, "keep_days": 180}


def valid(name, value) -> bool:
    if name in ("talk", "learn"):
        return isinstance(value, bool)
    return name == "keep_days" and isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 3650


def get(db) -> dict:
    row = db.execute("SELECT value FROM meta WHERE key=?", (KEY,)).fetchone()
    try:
        held = json.loads(row[0]) if row else {}
    except (ValueError, TypeError):
        held = None
    if not isinstance(held, dict) or any(not valid(k, v) for k, v in held.items()):
        # a damaged row never turns on what the owner may have switched off
        return DEFAULTS | {"talk": False, "learn": False, "damaged": True}
    return DEFAULTS | held


def set_(db, changes: dict, now=None) -> dict:
    from ..instance import store
    from ..instance.errors import ValidationError
    for name, value in changes.items():
        if not valid(name, value):
            raise ValidationError("talk and learn are true or false; keep_days is a whole number from 1 to 3650")
    with store.write(db):
        merged = {k: v for k, v in (get(db) | changes).items() if k in DEFAULTS}
        db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (KEY, json.dumps(merged, sort_keys=True)))
        store.bump_state_version(db)
    return get(db)


__all__ = ["DEFAULTS", "KEY", "get", "set_", "valid"]
