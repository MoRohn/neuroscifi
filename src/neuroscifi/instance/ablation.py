"""What a study's arm may switch off in a scratch profile (CONTINUAL, spec 5.3 and 13), one thing at a time:

- `typed_skills`: no skill in use is looked up by a typed request's goal;
- `composites`: no combined skill is used, and none is put together, for a request; growth notices no need for one;
- `anticipation`: nothing is foreseen in a project;
- `discovery`: no look outside is noticed, submitted or read;
- the lineage of one skill (16 hex): that skill alone is not used on the typed route, nor any built on it.

A word only ever takes something away: there is none that turns a thing on, widens a limit or changes a setting, and
nothing is written. `checked` refuses the account's own profile, however its path is spelled. Only the evaluator gives
these words (nervous/loop.py `Setup.ablate`, nervous/runner.py `run`, growth/steps.py `advance`): no command, page, voice
or network surface passes one on (tests/instance/test_ablation.py scans for it)."""
from __future__ import annotations

import re

from . import scratch
from .errors import ValidationError

WORDS = ("typed_skills", "composites", "anticipation", "discovery")
_LINEAGE = re.compile(r"[0-9a-f]{16}")


def checked(words, db, *paths) -> frozenset:
    """`words` as a set, or ValidationError: for a word that is none of the above, and, when there is any, for a profile
    that is not a scratch file: one in memory (its file cannot be told), one with a second name, or the account's own.
    `paths`: other names the caller has for the profile's file."""
    if isinstance(words, str) or any(not isinstance(w, str) or w not in WORDS and not _LINEAGE.fullmatch(w) for w in words):
        raise ValidationError(f"what may be switched off is one of {', '.join(WORDS)}, or a skill's lineage")
    words = frozenset(words)
    if words:
        scratch.only(db, *paths, what="nothing is switched off in")
    return words


__all__ = ["WORDS", "checked"]
