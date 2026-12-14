"""Foresight's setting and scope keys (PREDICTIVE AM1, AM10): the two `meta` rows foresight owns, read and written
only here.

`foresight.mode` (MODE_KEY) holds {"mode": one of MODES} as JSON. Absent, or anything that does not parse as that,
reads `off`: foresight ships off and a damaged row fails closed. `off`: no decision record, no learned contribution;
`observe`: records written, nothing learned is used; `shadow`: records written and the shadow version's choice
recorded beside the product's, which does not change; `active`: the adopted version's learned contribution may change
a choice. Only the owner's command and an evaluator on its scratch individuals call `set_mode`. A checkpoint restore
carries the live row into the copy (forget_rules.SETTINGS, checkpoints.CARRIED_ROWS): the owner's current choice.

`foresight.salt` (SALT_KEY) holds 32 random bytes as hex, made on first use: the per-individual key of the scope HMAC
(AM10). It is the archive's own in a restored copy (the copy's scope keys were made with it).

`scope_key(db, kind, identity)` is HMAC-SHA256(salt, kind + NUL + identity) as 64 hex: an action scope is
(environment kind, the place's identity as its grant names it), so it survives a grant's recreation and cannot be
derived without the individual's file; a research scope is ("research", project) and a task with no project uses the
fixed scope relations.NO_PROJECT.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets

from ..instance.errors import ValidationError
from . import relations

MODE_KEY = "foresight.mode"
SALT_KEY = "foresight.salt"
MODES = ("off", "observe", "shadow", "active")
_SALT = re.compile(r"[0-9a-f]{64}")
_KIND = re.compile(r"[a-z][a-z0-9_]{0,31}")


def _meta(db, key):
    row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return None if row is None else row[0]


def parse_mode(text) -> str:
    """The mode a stored row reads as: `off` for no row or a row that is not {"mode": <a word of MODES>}."""
    try:
        value = json.loads(text) if isinstance(text, str) else None
    except ValueError:
        return "off"
    if isinstance(value, dict) and set(value) == {"mode"} and value["mode"] in MODES:
        return value["mode"]
    return "off"


def mode(db) -> str:
    """The individual's foresight mode (off when the row is absent or damaged)."""
    return parse_mode(_meta(db, MODE_KEY))


def set_mode(db, value: str) -> None:
    """Set the mode (one of MODES) in the caller's transaction, or a write of its own."""
    from .store import transaction
    if value not in MODES:
        raise ValidationError(f"the foresight mode is one of {', '.join(MODES)}")
    with transaction(db):
        db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (MODE_KEY, json.dumps({"mode": value})))


def salt(db) -> bytes:
    """The individual's scope salt, made (in the caller's transaction or one of its own) on first use."""
    from .store import transaction
    held = _meta(db, SALT_KEY)
    if isinstance(held, str) and _SALT.fullmatch(held):
        return bytes.fromhex(held)
    with transaction(db):
        held = _meta(db, SALT_KEY)              # another writer may have made it meanwhile
        if not (isinstance(held, str) and _SALT.fullmatch(held)):
            held = secrets.token_hex(32)
            db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                       (SALT_KEY, held))
    return bytes.fromhex(held)


def scope_key(db, kind: str, identity: str) -> str:
    """The scope of (kind, identity): 64 hex of HMAC-SHA256 under the individual's salt (module docstring)."""
    if not isinstance(kind, str) or not _KIND.fullmatch(kind):
        raise ValidationError("a scope kind is a lowercase word")
    if not isinstance(identity, str) or not identity or "\x00" in identity:
        raise ValidationError("a scope identity is non-empty text")
    return hmac.new(salt(db), f"{kind}\x00{identity}".encode(), hashlib.sha256).hexdigest()


def research_scope(db, project: str | None) -> str:
    """The scope of research in `project` (None: the fixed scope `no_project`)."""
    return relations.NO_PROJECT if project is None else scope_key(db, "research", project)
