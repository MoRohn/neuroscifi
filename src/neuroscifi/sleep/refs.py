"""References to other records inside sleep's JSON (sleep_cycles.spent and .report, sleep_steps.result, and the
agenda and snapshot records of the next package).

A forget reaches these columns only through governance.purge_sleep, which finds a reference by its shape: "<kind>:"
with a kind of schema.SLEEP_REF_TABLES and an id of the shape schema.SLEEP_REF_ID gives for it, or an agenda id
("sla_" and 32 hex). A bare id has no shape a scrub can recognise and would outlive a forget; a reference inside a
longer string or used as a key would take the string or the member with it. So the writers keep to one form: a
reference is a WHOLE string, keys are fixed words, and no id stands bare. Every writer of those columns passes its
value through checked() first (cycle._dumps).

  ref(kind, id) -> str    the reference "<kind>:<id>"; ValueError("ref_bad_kind" | "ref_bad_id")
  is_ref(text) -> bool    whether `text` is one whole valid reference, or an agenda id
  checked(value) -> value the value itself when it is safe to store; ValueError with one of WORDS otherwise

The id shapes of the six kinds are the schema's (schema.SLEEP_REF_ID, no second copy here): knowledge, hypothesis,
prediction, feedback (schema.SLEEP_INTEGER_KINDS): a positive integer in decimal with no leading zero, at most 19
digits; claim: 24 lowercase hex (claims._claim_id); task: a uuid4 in lowercase (orchestrator.submit).
"""

from __future__ import annotations

import math
import re

from ..instance.schema import SLEEP_INTEGER_KINDS, SLEEP_REF_ID, SLEEP_REF_TABLES

KINDS = tuple(SLEEP_REF_TABLES)
AGENDA_ID = re.compile(r"sla_[0-9a-f]{32}")
MAX_DEPTH = 16
WORDS = (
    "ref_bad_kind",  # ref(): a kind that is not one of KINDS
    "ref_bad_id",  # ref(): an id that does not have its kind's shape
    "embedded_ref",  # a string holds "<kind>:" but is not one whole valid reference
    "ref_key",  # an object key holds "<kind>:" or is a reference or an agenda id: keys are fixed words
    "bad_key",  # an object key that is not a string
    "bare_id",  # a string that is the bare id of a task or a claim (their shapes): write it as a reference
    "foreign_ref",  # a string naming an imagined record ("imagined:") or an artifact ("artifact-")
    "too_deep",  # nesting deeper than MAX_DEPTH
    "bad_number",  # a float that is not finite
    "bad_type",  # not a dict, list, str, int, float, bool or None
)
_SHAPES = {kind: re.compile(SLEEP_REF_ID[kind]) for kind in KINDS}
_UUID, _CLAIM = _SHAPES["task"], _SHAPES["claim"]
_MARKS = tuple(f"{kind}:" for kind in KINDS)


def ref(kind, id) -> str:
    """The reference to record `id` of `kind` (an int id is written in digits)."""
    if kind not in _SHAPES:
        raise ValueError("ref_bad_kind")
    text = str(id) if isinstance(id, int) and not isinstance(id, bool) else id
    if not isinstance(text, str) or not _SHAPES[kind].fullmatch(text):
        raise ValueError("ref_bad_id")
    if kind in SLEEP_INTEGER_KINDS and int(text) > 2**63 - 1:
        raise ValueError("ref_bad_id")
    return f"{kind}:{text}"


def is_ref(text) -> bool:
    """Whether `text` is one whole valid reference (ref's form) or an agenda id."""
    if not isinstance(text, str):
        return False
    if AGENDA_ID.fullmatch(text):
        return True
    kind, sep, rid = text.partition(":")
    if not sep or kind not in _SHAPES:
        return False
    try:
        return ref(kind, rid) == text
    except ValueError:
        return False


def _string(text: str) -> None:
    if "imagined:" in text or "artifact-" in text:
        raise ValueError("foreign_ref")
    if any(mark in text for mark in _MARKS) and not is_ref(text):
        raise ValueError("embedded_ref")
    if _UUID.fullmatch(text) or _CLAIM.fullmatch(text):
        raise ValueError("bare_id")


def checked(value):
    """`value` unchanged when every part of it is safe to store in a sleep JSON column, else ValueError (WORDS)."""
    _walk(value, 0)
    return value


def _walk(value, depth: int) -> None:
    if depth > MAX_DEPTH:
        raise ValueError("too_deep")
    if value is None or isinstance(value, (bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("bad_number")
        return
    if isinstance(value, str):
        _string(value)
        return
    if isinstance(value, list):
        for item in value:
            _walk(item, depth + 1)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("bad_key")
            if is_ref(key) or any(mark in key for mark in _MARKS):
                raise ValueError("ref_key")
            if "imagined:" in key or "artifact-" in key:
                raise ValueError("foreign_ref")
            _walk(item, depth + 1)
        return
    raise ValueError("bad_type")
