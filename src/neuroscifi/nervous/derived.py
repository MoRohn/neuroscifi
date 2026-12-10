"""Derived values (lane N18): where a file or folder moves to, computed by code, never written by the model.

An `act` may give `{"derived": "<transform>"}` or `{"derived": "<transform>:<word>"}` (vocab.DERIVED_TRANSFORMS; the
transforms of vocab.DERIVED_TAKES_WORD take a word) for a move of one file or folder of the latest percept. The new
path is computed here from two inputs only: the target entity's own name (a path relative to the granted folder, as
the percept lists it) and, for a word, a word that occurs literally in the owner's objective (bounded by characters
that are not letters or digits, case kept). Nothing else, and no free string from the model, reaches the result:

  swap_extension:W   <folder>/<stem>.W           (W given with or without its leading dot)
  stem               <folder>/<stem>
  lowercase          <folder>/<name lowercased>
  prefix:W           <folder>/W<name>
  suffix:W           <folder>/<stem>W.<extension>
  month_folder       <folder>/<YYYY-MM>/<name>   (the first date YYYY-MM-DD or YYYYMMDD, with `-`, `_` or `.`
                                                  between the parts or none, in the name itself)

<folder> is the entity's own folder: a result never leaves it (month_folder adds one folder level inside it). A word
is 1-32 letters, digits, `_` or `-` (no `/`, no dot), so it can name no other place; it starts with a letter or digit
except for `suffix` (`_v2`, `-old`), so no name is made to start with `-`.
`derive` returns None when the reference is not one of these forms, its word is not in the objective, the name has no
date for month_folder, or the result would equal the name. The caller (loop.attempt) refuses a derived value on an
entity whose text carries an injection flag, and the result still goes through the level's own path normalisation
(levels/cli.py `_contained`) and `authority.decide`'s scope check; authority admits the source only for a cli
`move_path` of the organize verb in a files place (A4).
"""
from __future__ import annotations

import posixpath
import re

from .vocab import DERIVED_TAKES_WORD, DERIVED_TRANSFORMS

MAX_REF = 64
WORD = re.compile(r"[A-Za-z0-9_-]{1,32}")
_LEADS = re.compile(r"[A-Za-z0-9]")
_DATE = re.compile(r"(?<![0-9])((?:19|20)[0-9]{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12][0-9]|3[01])(?![0-9])")


def parse(ref) -> tuple[str, str | None] | None:
    """(transform, word or None) of a derived reference, or None when it is not one of the closed forms."""
    if not isinstance(ref, str) or not 0 < len(ref) <= MAX_REF:
        return None
    transform, sep, word = ref.partition(":")
    if transform not in DERIVED_TRANSFORMS:
        return None
    if transform not in DERIVED_TAKES_WORD:
        return (transform, None) if not sep else None
    if transform == "swap_extension":
        word = word.removeprefix(".")
    if transform != "suffix" and not _LEADS.match(word):
        return None                     # a name never starts with `-` or `_` because of a word (an option's look)
    return (transform, word) if sep and WORD.fullmatch(word) else None


def in_objective(word: str, objective: str) -> bool:
    """Whether `word` occurs in the objective as it is written, not inside a longer word or number."""
    return re.search(rf"(?<![A-Za-z0-9]){re.escape(word)}(?![A-Za-z0-9])", objective or "") is not None


def derive(ref, name, objective: str) -> str | None:
    """The new relative path for the entity named `name` (module doc), or None."""
    found = parse(ref)
    if found is None or not isinstance(name, str) or not name or name.startswith("/") or "\x00" in name:
        return None
    transform, word = found
    if word is not None and not in_objective(word, objective):
        return None
    folder, base = posixpath.split(name)
    if base in ("", ".", ".."):
        return None
    stem, dot, extension = base.rpartition(".")
    if not stem:                                     # no extension (or a name that starts with its only dot)
        stem, dot, extension = base, "", ""
    if transform == "month_folder":
        date = _DATE.search(base)
        return posixpath.join(folder, f"{date.group(1)}-{date.group(2)}", base) if date else None
    new = {"swap_extension": f"{stem}.{word}", "stem": stem, "lowercase": base.lower(), "prefix": f"{word}{base}",
           "suffix": f"{stem}{word}{dot}{extension}"}[transform]
    if new == base or new in (".", ".."):
        return None
    return posixpath.join(folder, new)


__all__ = ["MAX_REF", "WORD", "derive", "in_objective", "parse"]
