"""A device's label is the owner's (ruling R-14, second security review finding 2).

A label routes a task to a device when the objective names it as a whole word, so it must never be a word an owner
would type anyway. The rules, one place for the device's own command (embody.enrol), the home's enrolment handler
(home.py) and the owner's approval (`nsf nervous approve FINGERPRINT [--label NAME]`, cli.py):

- 3 to 40 ASCII letters, digits or hyphens, starting and ending with a letter or digit;
- not a word of vocab.LABEL_STOP_WORDS (compared case-folded);
- unique, case-folded, among the devices that are not revoked.

What a device asked with is a suggestion: shown to the owner through `shown` (anything but letters, digits, space,
`-`, `_` and `.` becomes `?`), never trusted. Only an enrolled device's label routes (`enrolled_labels`, the one
function the routing lane reads); a pending device's label routes nothing.
"""

from __future__ import annotations

import re

from .. import record, vocab

LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{1,38}[A-Za-z0-9]")
SHOWN_MAX = 40
BAD_FORM = "a device's label is 3 to 40 letters, digits or hyphens (no space), such as kitchen-laptop"
COMMON = ("{label} is a common word that could send a task to that device by accident; choose a name such as "
          "kitchen-laptop")
TAKEN = "another device is called {label} already"


def shown(label) -> str:
    """A label as it may be printed: at most SHOWN_MAX characters, anything but ASCII letters, digits, space and
    `-_.` replaced by `?`."""
    text = label if isinstance(label, str) else ""
    return "".join(c if c.isascii() and (c.isalnum() or c in " -_.") else "?" for c in text[:SHOWN_MAX])


def label_reason(label) -> str | None:
    """Why `label` cannot name a device (its form or a common word), in plain words; None when it can."""
    if not isinstance(label, str) or not LABEL.fullmatch(label):
        return BAD_FORM
    if label.casefold() in vocab.LABEL_STOP_WORDS:
        return COMMON.format(label=label)
    return None


def taken_reason(db, label: str, device_id: str | None = None) -> str | None:
    """Why `label` is not free: another device that is not revoked is called that (case-folded); None otherwise."""
    for row in record.devices(db):
        if row["id"] != device_id and row["state"] != "revoked" and row["label"].casefold() == label.casefold():
            return TAKEN.format(label=shown(label))
    return None


def enrolled_labels(db) -> dict:
    """{label: device id} of the enrolled devices only (never a pending or revoked one): the labels a task may be
    routed by."""
    return {row["label"]: row["id"] for row in record.devices(db) if row["state"] == "enrolled"}


__all__ = ["BAD_FORM", "LABEL", "enrolled_labels", "label_reason", "shown", "taken_reason"]
