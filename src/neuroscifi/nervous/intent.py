"""`Intention`; `act_cue` (the rule fallback for kind choice); the objective ceiling; the plan check (NERVOUS SPEC
section 8.6 with AMENDMENTS A3, A5 and E6); `bind`; `intent_class`. Pure.

The plan is made from the objective alone: `check_plan` and `ceiling` read the owner's words and nothing an
environment shows. Names are matched to the plan's objects only after the plan is accepted, by `bind`.

- `ceiling(objective)` is the highest risk the objective allows, computed once at intake from its text alone. The
  text is lowercased; a cue of vocab's lists matches as a whole word or a whole phrase (no letter, digit or `_` on
  either side, whitespace between the words of a phrase); no stemming. Ruling R-10: a verb cue counts only in VERB
  POSITION (`verb_cues_in`): at the start of the objective or of a clause (after a CLAUSE_BREAKS character or a
  CLAUSE_WORDS word), or directly after a LEAD_INS phrase, in each case optionally after one LEAD_ADVERBS word; so
  "Read the latest post" holds the navigate cue "read" but not the noun "post". PERMANENCE_CUES count anywhere. No
  cue: `observe`; NAVIGATE_CUES: `reversible`; CHANGE_CUES: `persistent`; COMMUNICATE_CUES: `outward`;
  `irreversible` only when a REMOVE_CUES word (or "hard delete") in verb position and a PERMANENCE_CUES phrase both
  occur. The highest wins. A cue that is not in verb position ("do not delete", "never send") does not count: failing
  safe is a lower ceiling (the task is refused and says so; the owner can rephrase). The cues are English; another
  language gets `observe`.
- `check_plan(plan, objective)` accepts a plan (`{"intentions": [...], "goal": [...]}`) only when every condition
  holds, and otherwise returns the first failing letter in this order: (a) every verb is in VERBS; (b) every content
  word (lowercase, at least 3 characters, not in STOP_WORDS, not a role word) of each intention's object occurs in
  the objective, and the object has a content word or a role word; (c) no parameter value holds a control character
  (C0 or DEL, tab and line breaks included: a typed line break presses Enter), and every parameter value occurs in
  the objective after whitespace collapsing and case folding, or is a `secret:<name>` reference whose exact name
  the objective says as a whole word; (d) the verb `communicate` appears only when the objective holds a cue of
  COMMUNICATE_CUES in verb position; (e) every predicate parses (at most 8 per intention, 16 in the goal). A shape
  the plan schema forbids fails the letter of its field: the intentions list (1-12) is (a), an object (at most 200
  characters) is (b), the parameters (at most 8 strings of at most 200) are (c), the expectations and goal are (e).
- `bind(plan, percept)`: for each intention, the one entity its object names, or None (refuse, don't guess): first
  the entities whose name equals the object (with or without its role words), then those whose content words are
  exactly the object's, then those whose name holds every content word of the object; the first tier with a match
  decides, and two matches there bind nothing. A role word in the object keeps only entities of that role; an entity
  whose text the injection scan flagged is never bound.
- `act_cue(objective, places)` (AMENDMENTS E6) is true only when the objective, after a polite prefix (POLITE_PREFIXES,
  or the agent's chosen name followed by a comma), starts with a cue of ACT_OPENERS (CHANGE_CUES, COMMUNICATE_CUES and
  NAVIGATE_CUES minus NOT_OPENERS), and names a granted place as a whole word (case-insensitive).
- `intent_class(environment, verbs, roles) = sha256(canonical_json([environment, plan verbs in order, roles of the
  targets of the verified steps in order]))[:16]`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import re

from . import predicates
from .vocab import (CHANGE_CUES, CLAUSE_BREAKS, CLAUSE_WORDS, COMMUNICATE_CUES, ENVIRONMENT_KINDS, LEAD_ADVERBS,
                    LEAD_INS, NAVIGATE_CUES, PERMANENCE_CUES, QUOTE_LEAD_INS, REMOVE_CUES, VERBS)

MAX_INTENTIONS = 12
MAX_OBJECT = 200
MAX_PARAMETERS = 8
MAX_PARAMETER = 200
MAX_EXPECT = 8
MAX_GOAL = predicates.MAX_GOAL
LETTERS = ("a", "b", "c", "d", "e")

STOP_WORDS = (
    "the", "and", "for", "are", "but", "not", "you", "all", "any", "can", "her", "was", "one", "our", "out", "his",
    "has", "had", "him", "how", "its", "may", "new", "now", "own", "see", "two", "way", "who", "did", "get", "let",
    "put", "say", "she", "too", "use", "that", "with", "have", "this", "will", "your", "from", "they", "been", "were",
    "what", "when", "which", "there", "their", "into", "then", "them", "some", "these", "would", "other", "please",
)
# the role words of percept.SALIENT_ROLES (this module imports only vocab and predicates; tests hold the two equal)
ROLE_WORDS = ("alert", "alertdialog", "dialog", "status", "textbox", "searchbox", "combobox", "checkbox", "radio",
              "button", "link", "row", "cell", "listitem", "heading", "file", "stdout", "stderr", "field",
              "menuitem", "tab", "option")
NOT_OPENERS = ("find", "list", "check", "show", "read", "look up", "search for", "look at")
ACT_OPENERS = tuple(c for c in CHANGE_CUES + COMMUNICATE_CUES + NAVIGATE_CUES if c not in NOT_OPENERS)
POLITE_PREFIXES = ("please", "can you", "could you", "would you")
SECRET_REFERENCE = re.compile(r"secret:[A-Za-z0-9_.\-]{1,64}")
_TOKEN = re.compile(r"[^\W_]+")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")             # C0 controls and DEL, tab and line breaks among them


def _collapse(text: str) -> str:
    return " ".join(text.split()).casefold()


def tokens(text: str) -> list[str]:
    """Lowercase word tokens of `text` (letters and digits)."""
    return _TOKEN.findall(text.casefold())


def content_tokens(text: str) -> set[str]:
    return {t for t in tokens(text) if len(t) >= 3 and t not in STOP_WORDS}


def _cue_pattern(cue: str) -> re.Pattern:
    return re.compile(r"(?<!\w)" + r"\s+".join(re.escape(w) for w in cue.split()) + r"(?!\w)")


_CUES = {cue: _cue_pattern(cue) for cue in set(NAVIGATE_CUES + CHANGE_CUES + COMMUNICATE_CUES + REMOVE_CUES
                                               + PERMANENCE_CUES)}


def cues_in(text: str, cues) -> list[str]:
    """The cues of `cues` that occur in `text` (lowercased) as whole words or phrases, anywhere."""
    lowered = (text or "").lower()
    return [c for c in cues if (_CUES.get(c) or _cue_pattern(c)).search(lowered)]


def _alternatives(phrases) -> str:
    return "|".join(r"\s+".join(re.escape(w) for w in p.split()) for p in sorted(phrases, key=len, reverse=True))


# Ruling R-10: the place a verb stands: the start, a clause break or clause word, or a lead-in; then one adverb at most
_POSITION = (r"(?:^|[" + re.escape("".join(CLAUSE_BREAKS)) + r"]|(?<![\w'])(?:"
             + _alternatives(CLAUSE_WORDS + LEAD_INS) + r")(?![\w']))\s*(?:(?:" + _alternatives(LEAD_ADVERBS)
             + r")\s+)?")


def _verb_pattern(cue: str) -> re.Pattern:
    return re.compile(_POSITION + r"\s+".join(re.escape(w) for w in cue.split()) + r"(?!\w)")


_VERBS = {cue: _verb_pattern(cue) for cue in set(NAVIGATE_CUES + CHANGE_CUES + COMMUNICATE_CUES + REMOVE_CUES
                                                 + PERMANENCE_CUES)}


def verb_cues_in(text: str, cues) -> list[str]:
    """The cues of `cues` that occur in `text` in verb position (ruling R-10: at the start of the text or of a clause,
    or directly after a lead-in, optionally after one adverb; module doc), lowercased, curly apostrophes read as
    straight ones."""
    lowered = (text or "").lower().replace("\u2019", "'")
    return [c for c in cues if (_VERBS.get(c) or _verb_pattern(c)).search(lowered)]


# a permanence phrase that holds a removal word ("hard delete") is a removal verb where it stands as one
_REMOVE_PHRASES = REMOVE_CUES + tuple(p for p in PERMANENCE_CUES if set(p.split()) & set(REMOVE_CUES))


def asks_permanence(objective: str) -> bool:
    """Whether the objective asks for a removal for good: a REMOVE_CUES word in verb position and a PERMANENCE_CUES
    phrase anywhere (the `irreversible` rule of A3). Such a task is never done in a weaker way (lane N18)."""
    return bool(verb_cues_in(objective, _REMOVE_PHRASES) and cues_in(objective, PERMANENCE_CUES))


def ceiling(objective: str) -> str:
    """The highest risk class the objective's own words allow (AMENDMENTS A3, ruling R-10: verb cues in verb position
    only; permanence words anywhere)."""
    if asks_permanence(objective):
        return "irreversible"
    if verb_cues_in(objective, COMMUNICATE_CUES):
        return "outward"
    if verb_cues_in(objective, CHANGE_CUES):
        return "persistent"
    if verb_cues_in(objective, NAVIGATE_CUES):
        return "reversible"
    return "observe"


@dataclass(frozen=True)
class Intention:
    i: int                                  # index in the plan, 0-11
    verb: str                               # VERBS
    object: str                             # the object in the owner's words, <= 200
    parameters: dict = field(default_factory=dict, hash=False)   # name -> value copied from the request
    expect: tuple = ()                      # predicates

    def __post_init__(self):
        if not isinstance(self.i, int) or isinstance(self.i, bool) or not 0 <= self.i < MAX_INTENTIONS:
            raise ValueError(f"an intention's index is 0-{MAX_INTENTIONS - 1}")
        if self.verb not in VERBS:
            raise ValueError(f"an intention's verb is one of {', '.join(VERBS)}")
        if not isinstance(self.object, str) or len(self.object) > MAX_OBJECT:
            raise ValueError(f"an intention's object is a string of at most {MAX_OBJECT} characters")
        if (not isinstance(self.parameters, dict) or len(self.parameters) > MAX_PARAMETERS
                or any(not isinstance(k, str) or not isinstance(v, str) or len(v) > MAX_PARAMETER
                       for k, v in self.parameters.items())):
            raise ValueError(f"parameters are at most {MAX_PARAMETERS} strings of at most {MAX_PARAMETER}")
        if not isinstance(self.expect, tuple) or len(self.expect) > MAX_EXPECT:
            raise ValueError(f"an intention expects at most {MAX_EXPECT} predicates")

    def record(self) -> dict:
        """The step row's `intention` (section 4.3), before the record writer redacts `object`."""
        return {"i": self.i, "verb": self.verb, "object": self.object, "params": sorted(self.parameters)}


def intentions(plan: dict) -> tuple[Intention, ...]:
    """The intentions of a plan `check_plan` accepted, indexed in order."""
    return tuple(Intention(i, it["verb"], it["object"], dict(it.get("parameters") or {}),
                           tuple(predicates.parse(p) for p in it.get("expect") or ()))
                 for i, it in enumerate(plan["intentions"]))


def _names_secret(name: str, objective: str) -> bool:
    """Whether the objective says the secret's exact name as a whole word (no letter, digit, `_`, `.` or `-` beside
    it)."""
    return re.search(rf"(?<![\w.\-]){re.escape(name)}(?![\w.\-])", objective) is not None


def check_plan(plan, objective: str) -> str | None:
    """None when the plan is accepted, otherwise the first failing letter of LETTERS (see the module docstring)."""
    if not isinstance(plan, dict):
        return "a"
    items = plan.get("intentions")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_INTENTIONS \
            or any(not isinstance(it, dict) for it in items):
        return "a"
    if any(it.get("verb") not in VERBS for it in items):
        return "a"
    objective = objective or ""
    said = set(tokens(objective))
    for it in items:
        obj = it.get("object")
        if not isinstance(obj, str) or len(obj) > MAX_OBJECT:
            return "b"
        words = content_tokens(obj) - set(ROLE_WORDS)
        if not words <= said or not (words or set(tokens(obj)) & set(ROLE_WORDS)):
            return "b"
    collapsed = _collapse(objective)
    for it in items:
        params = it.get("parameters", {})
        if not isinstance(params, dict) or len(params) > MAX_PARAMETERS:
            return "c"
        for value in params.values():
            if not isinstance(value, str) or len(value) > MAX_PARAMETER or _CONTROL.search(value):
                return "c"
            if SECRET_REFERENCE.fullmatch(value):
                if not _names_secret(value[len("secret:"):], objective):
                    return "c"
            elif _collapse(value) not in collapsed:
                return "c"
    if any(it["verb"] == "communicate" for it in items) and not verb_cues_in(objective, COMMUNICATE_CUES):
        return "d"
    try:
        for it in items:
            expect = it.get("expect", [])
            if not isinstance(expect, list) or len(expect) > MAX_EXPECT:
                return "e"
            predicates.validate(expect, limit=MAX_EXPECT)
        goal = plan.get("goal", [])
        if not isinstance(goal, list):
            return "e"
        predicates.validate(goal, limit=MAX_GOAL)
    except predicates.PredicateError:
        return "e"
    return None


def _bind_one(obj: str, entities, flagged: set) -> str | None:
    roles = set(tokens(obj)) & set(ROLE_WORDS)
    words = content_tokens(obj) - set(ROLE_WORDS)
    plain = _collapse(" ".join(t for t in obj.split() if t.casefold() not in roles))
    candidates = [e for e in entities if e.name and e.h not in flagged and (not roles or e.role in roles)]
    tiers = (lambda e: _collapse(e.name) in (_collapse(obj), plain),
             lambda e: bool(words) and content_tokens(e.name) - set(ROLE_WORDS) == words,
             lambda e: bool(words) and words <= content_tokens(e.name))
    for matches in tiers:
        found = [e for e in candidates if matches(e)]
        if found:
            return found[0].h if len(found) == 1 else None
    return None


def bind(plan: dict, percept) -> dict[int, str | None]:
    """Intention index -> the handle of the one entity of `percept` its object names, or None."""
    flagged = set(percept.flags.get("injection") or ())
    return {i: _bind_one(it["object"], percept.entities, flagged) for i, it in enumerate(plan["intentions"])}


def _strip_polite(text: str, name: str | None) -> str:
    alternatives = [re.escape(p) + r"\b" for p in POLITE_PREFIXES]
    if name and name.strip():
        alternatives.append(re.escape(name.strip()) + r"\s*,")
    rx = re.compile(r"^\s*(?:" + "|".join(alternatives) + r")[\s,]*", re.IGNORECASE)
    while True:
        stripped = rx.sub("", text, count=1)
        if stripped == text:
            return text
        text = stripped


def _whole_word(name: str, text: str) -> bool:
    return re.search(rf"(?<![^\W_]){re.escape(name.casefold())}(?![^\W_])", text.casefold()) is not None


# Ruling R-14: quoted text (double, curly or back quotes, to the line's end when unclosed; single quotes only as a
# pair that stands apart from a word, so an apostrophe is not a quote) and the rest of a sentence after a
# QUOTE_LEAD_INS word are data
_QUOTED = re.compile("\"[^\"\\n]*\"?|\u201c[^\u201d\\n]*\u201d?|\u2018[^\u2019\\n]*\u2019?|`[^`\\n]*`?"
                     r"|(?<![^\W_])'(?:[^'\n]|'(?=[^\W_]))*'(?![^\W_])")
_SAYS = re.compile(r"(?<![^\W_])(?:" + _alternatives(QUOTE_LEAD_INS) + r")(?![^\W_])[^\n]*?(?=[.!?](?:\s|$)|\n|$)",
                   re.IGNORECASE)


def unquoted(text: str) -> str:
    """The owner's own words of `text`: each quoted part, and the rest of a sentence after a QUOTE_LEAD_INS word
    ("as the page says ..."), replaced by a space. What routing reads to find the place and the device a task names
    (ruling R-14): a name that only occurs as data routes nothing."""
    return _SAYS.sub(" ", _QUOTED.sub(" ", text or ""))


def act_cue(objective: str, places, *, name: str | None = None) -> bool:
    """The rule path of kind choice (AMENDMENTS E6): an act opener first, and a granted place named. `places` are
    `{"kind", "name"}` from `intake.offer`; `name` is the agent's chosen name (a polite prefix when followed by a
    comma)."""
    text = _strip_polite(objective or "", name).lower()
    if not any(_cue_pattern(c).match(text) for c in ACT_OPENERS):
        return False
    return any(isinstance(p.get("name"), str) and p["name"].strip() and _whole_word(p["name"].strip(), objective)
               for p in (places or ()))


def intent_class(environment: str, verbs, roles) -> str:
    """16 hex: the environment, the plan's verbs in order, the roles of the verified steps' targets in order."""
    if environment not in ENVIRONMENT_KINDS:
        raise ValueError(f"unknown environment kind {environment!r}")
    if any(v not in VERBS for v in verbs):
        raise ValueError("an intent class is made of VERBS")
    text = json.dumps([environment, list(verbs), list(roles)], sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


__all__ = ["ACT_OPENERS", "Intention", "LETTERS", "MAX_EXPECT", "MAX_INTENTIONS", "NOT_OPENERS", "POLITE_PREFIXES",
           "ROLE_WORDS", "STOP_WORDS", "act_cue", "bind", "ceiling", "check_plan", "content_tokens", "cues_in",
           "intent_class", "intentions", "tokens", "unquoted", "verb_cues_in"]
