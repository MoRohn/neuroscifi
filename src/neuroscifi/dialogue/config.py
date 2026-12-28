"""The conversation settings: one `meta` row (KEY) as JSON; absent or damaged reads the defaults below, and says so.

  talk       Neuro answers ordinary conversation (off: every surface behaves as before this package)
  learn      it learns from conversation how this person likes to be talked to (off: nothing new is observed, and what
             was learned from behaviour is not applied; instructions the person gave stay in force)
  keep_days  how long what was said is kept, 1 to 3650
  people     {Pocket family digest: {talk, learn}}: each person's own switches. They only narrow what the owner allows."""
from __future__ import annotations

import json

KEY = "dialogue"
DEFAULTS = {"talk": True, "learn": True, "keep_days": 180}
OWN = ("talk", "learn")          # what each person may also switch off for themselves
PEOPLE = "people"


def valid(name, value) -> bool:
    if name in ("talk", "learn"):
        return isinstance(value, bool)
    return name == "keep_days" and isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 3650


def _people(value) -> bool:
    return isinstance(value, dict) and all(
        isinstance(p, str) and isinstance(own, dict) and all(k in OWN and isinstance(v, bool) for k, v in own.items())
        for p, own in value.items())


def _held(db) -> dict | None:
    """The stored row, or None when it is damaged."""
    row = db.execute("SELECT value FROM meta WHERE key=?", (KEY,)).fetchone()
    try:
        held = json.loads(row[0]) if row else {}
    except (ValueError, TypeError):
        return None
    if not isinstance(held, dict) or not all(_people(v) if k == PEOPLE else valid(k, v) for k, v in held.items()):
        return None
    return held


def get(db, person=None) -> dict:
    """The settings that hold for `person` (None or the owner: the owner's own)."""
    held = _held(db)
    if held is None:          # a damaged row never turns on what someone may have switched off
        return DEFAULTS | {"talk": False, "learn": False, "damaged": True}
    out = DEFAULTS | {k: v for k, v in held.items() if k != PEOPLE}
    own = held.get(PEOPLE, {}).get(person, {}) if person else {}
    return out | {k: out[k] and own.get(k, True) for k in OWN}


def set_(db, changes: dict, now=None, *, person=None) -> dict:
    """Change the owner's settings, or (`person`, a Pocket family's digest) that person's own talk and learn."""
    from ..instance import store
    from ..instance.errors import ValidationError
    from .store import OWNER
    person = None if person == OWNER else person
    for name, value in changes.items():
        if not valid(name, value) or (person and name not in OWN):
            raise ValidationError("talk and learn are true or false; keep_days is a whole number from 1 to 3650 and the owner's")
    with store.write(db):
        held = _held(db)
        if held is None:
            held = {"talk": False, "learn": False}
        if person:
            people = held.setdefault(PEOPLE, {})
            people[person] = people.get(person, {}) | changes
        else:
            held |= changes
        _keep(db, held)
        store.bump_state_version(db)
    return get(db, person)


def forget_person(db, person) -> None:
    """A removed Pocket family leaves no setting behind, and no timing (rest/observe.py). Caller owns the
    transaction."""
    from ..rest import observe

    observe.forget_person(db, person)
    held = _held(db)
    if held and held.get(PEOPLE, {}).pop(person, None) is not None:
        _keep(db, held)


def _keep(db, held):
    db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (KEY, json.dumps(held, sort_keys=True)))


__all__ = ["DEFAULTS", "KEY", "forget_person", "get", "set_", "valid"]
