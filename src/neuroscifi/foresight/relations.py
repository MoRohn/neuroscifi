"""The shared vocabulary of foresight (PREDICTIVE spec 1.1, AM6): the only words that cross domains or become a key.

A domain's adapter describes a situation by relation words (RELATIONS), never by content: a service acknowledgement
that no read confirmed is `acknowledged_only`, three pages copied from one announcement are `common_origin`, a mirror
that lags is `stale`, and so on. One cue is derived, never set by hand: `redundant_confirmation` holds exactly when
`common_origin` or `acknowledged_only` holds and `independent_observation` does not (AM6). `Cues` is a frozen, sorted,
duplicate-free tuple of those words, validated when made; `cues(...)` builds one and applies the derivation.

The other fixed words: what may be chosen (CHOICES), how a committed prediction resolved (RESOLUTIONS), what a
contradicted one is attributed to (ATTRIBUTIONS), where an outcome came from (OUTCOME_SOURCES: EXTERNAL_SOURCES count
as evidence, INTERNAL_SOURCES, self-generated examples, replays and internal read-backs, are kept apart and never
count, MISSING_SOURCE is an outcome not observed), the observable effects the world model and the predictor forecast
(EFFECTS), the decision points (DECISION_POINTS; the first four are AM8's action points), the reading channels the ego
model rates (CHANNELS), the routes of select.py (ROUTES) and the association kinds of the store (ASSOC_KINDS).

`key(*parts)` is the one way a key is made: each part is a `Cues` value or a fixed word of this module (or, for the
ego model's environment class and a skill, a 16-hex digest), joined by `|`; a single cue word may be a part (the cue
associations: which cue predicts a costly mistake). Nothing else may be a key: a part that is not a fixed
word raises ValueError. `parse_key` reads one back. instance/schema.py writes the same words out for its CHECKs
(tests/foresight/test_foresight_store.py keeps the two equal).
"""
from __future__ import annotations

from dataclasses import dataclass
import re

RELATIONS = ("acknowledged_only", "common_origin", "contradiction", "identity_shifted", "independent_observation",
             "information_gained", "reversible", "stale")
DERIVED = ("redundant_confirmation",)
CUE_WORDS = tuple(sorted(RELATIONS + DERIVED))
CHOICES = ("ask", "defer", "finish", "fresh_read", "other_view", "repeat_acknowledgement", "retry",
           "seek_separating_observation", "use_reflex")
# The choices that observe without acting on the world (a separating observation, AM5) and those that repeat an act.
OBSERVING = ("fresh_read", "other_view", "seek_separating_observation")
REPEATING = ("repeat_acknowledgement", "retry")
RESOLUTIONS = ("supported", "contradicted", "unknown")
ATTRIBUTIONS = ("observation_error", "action_failure", "poor_strategy", "environment_change", "none")
EXTERNAL_SOURCES = ("authoritative_read", "checker", "independent_check", "owner")
INTERNAL_SOURCES = ("internal_readback", "replay", "self_generated")
MISSING_SOURCE = "missing"
OUTCOME_SOURCES = EXTERNAL_SOURCES + INTERNAL_SOURCES + (MISSING_SOURCE,)
EFFECTS = ("target_changed", "contradiction_appeared", "goal_unresolved")
ACTION_POINTS = ("after_write", "before_retry", "skill_match", "before_finish")
DECISION_POINTS = ACTION_POINTS + ("reading_order",)
DOMAINS = ("action", "research")
CHANNELS = ("fresh_read", "independent", "other_view", "owner", "same_channel")
ROUTES = ("reflex", "intuition", "deliberate", "existing")
ASSOC_KINDS = ("world", "critic", "ego", "cue", "skill_exception", "order")
SHARED_SCOPE = "shared"
NO_PROJECT = "no_project"
FIXED_SCOPES = (SHARED_SCOPE, NO_PROJECT)
# Every word that may stand in a key part (an environment class may also be a 16-hex digest, ANY_CLASS the aggregate;
# the decision points key the critic: the cost of a choice at one point is not the cost of it at another).
ANY_CLASS = "any"
KEY_WORDS = frozenset(CUE_WORDS + CHOICES + EFFECTS + CHANNELS + DECISION_POINTS + (ANY_CLASS,))
# The association that crosses domains (AM6): the derived cue and the choice to seek the separating observation.
SHARED_ORDER_KEY = "redundant_confirmation|seek_separating_observation"
# Its baseline: the same association pooled over all cues (every observing record), the action-independent rate.
SHARED_POOLED_KEY = "seek_separating_observation"
_DIGEST16 = re.compile(r"[0-9a-f]{16}")


@dataclass(frozen=True)
class Cues:
    """A situation as relation words: a sorted tuple of distinct words of CUE_WORDS (empty is no cue). Validated when
    made; `cues(...)` applies the derived cue, this constructor only checks that it is consistent."""
    words: tuple = ()

    def __post_init__(self):
        if not isinstance(self.words, tuple) or any(not isinstance(w, str) for w in self.words):
            raise ValueError("cues are a tuple of words")
        unknown = [w for w in self.words if w not in CUE_WORDS]
        if unknown:
            raise ValueError(f"not a relation word: {unknown[0]!r}")
        if list(self.words) != sorted(set(self.words)):
            raise ValueError("cues are sorted and distinct")
        if ("redundant_confirmation" in self.words) != _redundant(self.words):
            raise ValueError("redundant_confirmation holds exactly when common_origin or acknowledged_only holds "
                             "without independent_observation")

    def __contains__(self, word) -> bool:
        return word in self.words

    def text(self) -> str:
        """The cues as one key part: the words joined by `+`, `none` when there is none."""
        return "+".join(self.words) or "none"

    def plus(self, *words) -> Cues:
        """These cues with `words` added (the derivation applied again)."""
        return cues(*self.words, *words)

    def minus(self, *words) -> Cues:
        """These cues without `words` (the derivation applied again)."""
        return cues(*(w for w in self.words if w not in words and w not in DERIVED))


def _redundant(words) -> bool:
    return ("common_origin" in words or "acknowledged_only" in words) and "independent_observation" not in words


def cues(*words) -> Cues:
    """A Cues value of `words` (relation words; DERIVED words given are recomputed, not trusted)."""
    base = {w for w in words if w not in DERIVED}
    if _redundant(base):
        base.add("redundant_confirmation")
    return Cues(tuple(sorted(base)))


def parse_cues(text: str) -> Cues:
    """The Cues value Cues.text() wrote (ValueError for anything else)."""
    if text == "none":
        return Cues()
    found = Cues(tuple(text.split("+")))
    if found != cues(*found.words):
        raise ValueError("cues text is not in its canonical form")
    return found


def check_word(value, words, what: str) -> str:
    """`value` when it is one of `words`, else ValueError naming `what`."""
    if not isinstance(value, str) or value not in words:
        raise ValueError(f"{what} must be one of {', '.join(words)}")
    return value


def key(*parts) -> str:
    """The key of `parts`: Cues values and fixed words (KEY_WORDS; an environment class may be a 16-hex digest),
    joined by `|`. Anything else raises ValueError: nothing but fixed words may be a key."""
    if not parts:
        raise ValueError("a key has at least one part")
    out = []
    for part in parts:
        if isinstance(part, Cues):
            out.append(part.text())
        elif isinstance(part, str) and (part in KEY_WORDS or _DIGEST16.fullmatch(part)):
            out.append(part)
        else:
            raise ValueError(f"not a fixed word: {part!r}")
    return "|".join(out)


def parse_key(text: str) -> tuple:
    """The parts of a key key() made, cue parts as Cues values (a part holding `+`, or a single relation word, or
    `none`, is read as cues). ValueError for a text key() could not have made."""
    if not isinstance(text, str) or not text:
        raise ValueError("a key is text")
    parts = []
    for part in text.split("|"):
        if part == "none" or "+" in part:
            parts.append(parse_cues(part))
        elif part in CUE_WORDS and cues(part).text() == part:
            parts.append(cues(part))          # one relation word that is a whole situation (the same text either way)
        elif part in KEY_WORDS or _DIGEST16.fullmatch(part):
            parts.append(part)
        else:
            raise ValueError(f"not a fixed word: {part!r}")
    if key(*parts) != text:
        raise ValueError("key is not in its canonical form")
    return tuple(parts)


def words_only(text: str) -> bool:
    """Whether `text` is a key of fixed words only, without any digest (what the `shared` scope may hold)."""
    try:
        parts = parse_key(text)
    except ValueError:
        return False
    return all(isinstance(p, Cues) or p in KEY_WORDS for p in parts)
