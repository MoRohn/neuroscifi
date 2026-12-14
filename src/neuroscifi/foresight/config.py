"""Foresight's setting and scope keys (PREDICTIVE AM1, AM10): the two `meta` rows foresight owns, read and written
only here.

`foresight.mode` (MODE_KEY) holds {"mode": one of MODES} as JSON, and may carry `parts`: a list of distinct words of
PARTS, the behaviours the consumers may use (absent: all of them; the evaluator's ablation arms, ARMS). Absent, or
anything that does not parse as that, reads `off`: foresight ships off and a damaged row fails closed. `off`: no
decision record, no learned contribution; `observe`: records written, nothing learned is used; `shadow`: records
written and the shadow version's choice recorded beside the product's, which does not change; `active`: the adopted
version's learned contribution may change a choice. Only the owner's command and an evaluator on its scratch
individuals call `set_mode`. A checkpoint restore carries the live row into the copy (forget_rules.SETTINGS,
checkpoints.CARRIED_ROWS): the owner's current choice.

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
# The behaviours a consumer may use (PREDICTIVE brief action 10): the fixed priorities, learned intuition (estimates
# ranking the options), deliberation (the bounded lookahead), first reflexes (check before a repeat, suppress a needless
# one, the reflex veto), the ego model (a demoted reader) and the owner's corrections.
PARTS = ("instinct", "intuition", "deliberation", "reflex", "ego", "correction")
# The evaluator's ablation arms: (mode, parts). `fixed_all` is every fixed part (instinct, reflex, correction) without
# anything learned (no intuition, deliberation, ego): full minus fixed_all isolates what the learned state adds.
ARMS = {"instincts_fixed": ("active", ("instinct",)), "deliberation": ("active", ("instinct", "deliberation")),
        "intuition": ("active", ("instinct", "intuition")), "fixed_all": ("active", ("instinct", "reflex", "correction")),
        "full": ("active", PARTS)}
_SALT = re.compile(r"[0-9a-f]{64}")
_KIND = re.compile(r"[a-z][a-z0-9_]{0,31}")


def _meta(db, key):
    row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return None if row is None else row[0]


def _parsed(text):
    """(mode, parts) a stored row reads as; ("off", all parts) for no row or a damaged one."""
    try:
        value = json.loads(text) if isinstance(text, str) else None
    except ValueError:
        return "off", PARTS
    if not isinstance(value, dict) or not set(value) <= {"mode", "parts"} or value.get("mode") not in MODES:
        return "off", PARTS
    if "parts" not in value:
        return value["mode"], PARTS
    parts = value["parts"]
    if not isinstance(parts, list) or not all(isinstance(p, str) for p in parts) or len(set(parts)) != len(parts) \
            or not set(parts) <= set(PARTS):
        return "off", PARTS
    return value["mode"], tuple(p for p in PARTS if p in parts)


def parse_mode(text) -> str:
    """The mode a stored row reads as: `off` for no row or a row that is not {"mode": <a word of MODES>} with, at
    most, `parts` (distinct words of PARTS)."""
    return _parsed(text)[0]


def parse_parts(text) -> tuple:
    """The parts a stored row allows (all of PARTS when it names none, or when the row is absent or damaged)."""
    return _parsed(text)[1]


def mode(db) -> str:
    """The individual's foresight mode (off when the row is absent or damaged)."""
    return parse_mode(_meta(db, MODE_KEY))


def parts(db) -> tuple:
    """The behaviours the individual's consumers may use (PARTS order)."""
    return parse_parts(_meta(db, MODE_KEY))


def settings(db) -> tuple:
    """(mode, parts) from one read of the row."""
    return _parsed(_meta(db, MODE_KEY))


def set_mode(db, value: str, parts=None) -> None:
    """Set the mode (one of MODES) and, when given, the parts (distinct words of PARTS; None: all of them) in the
    caller's transaction, or a write of its own."""
    from .store import transaction
    if value not in MODES:
        raise ValidationError(f"the foresight mode is one of {', '.join(MODES)}")
    body = {"mode": value}
    if parts is not None:
        parts = list(parts)
        if not all(isinstance(p, str) for p in parts) or len(set(parts)) != len(parts) or not set(parts) <= set(PARTS):
            raise ValidationError(f"the foresight parts are distinct words of {', '.join(PARTS)}")
        body["parts"] = [p for p in PARTS if p in parts]
    with transaction(db):
        db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (MODE_KEY, json.dumps(body)))


def set_arm(db, arm: str) -> None:
    """The evaluator's ablation arm (ARMS) on its scratch individual."""
    if arm not in ARMS:
        raise ValidationError(f"the foresight arms are {', '.join(ARMS)}")
    set_mode(db, *ARMS[arm])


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
