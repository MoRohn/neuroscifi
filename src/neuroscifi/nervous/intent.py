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
- Lane N24 (the plan contract with a real model): `faults(plan, objective)` lists EVERY reason, in letter order, each
  with the refused fragment of the plan's own text (at most FRAGMENT_CHARS); `check_plan` returns the first one's
  letter, so the two cannot disagree. `RULES` states each letter's check as a plain instruction made from the same
  constants (the plan prompt shows them), and `refusal_note(faults)` is what a refused plan's retry is told: the broken
  rules and at most MAX_FAULTS refused fragments, never anything a page or file says.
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
from .vocab import (CHANGE_CUES, CLAUSE_BREAKS, CLAUSE_WORDS, COMMUNICATE_CUES, ENVIRONMENT_KINDS, KIND_WORDS, LEAD_ADVERBS,
                    LEAD_INS, NAVIGATE_CUES, PERMANENCE_CUES, QUOTE_LEAD_INS, REMOVE_CUES, VERB_HOWS, VERBS)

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


# CONTINUAL L27: the phrases in which "order" at the start of a clause is a sequence ("..., order kept"), not a purchase: a
# closed list, each a whole clause. What may go on as a thing to buy ("order preserved lemons") is still a purchase
_SEQUENCE = (r"(?!\s+(?:(?:kept|unchanged)(?=\s*(?:$|[" + re.escape("".join(CLAUSE_BREAKS)) + r"])|\s+(?:and|then)(?!\w))"
             r"|preserved(?=\s*(?:$|[.;:!?\n]))))")


def _verb_pattern(cue: str) -> re.Pattern:
    return re.compile(_POSITION + r"\s+".join(re.escape(w) for w in cue.split()) + r"(?!\w)"
                      + (_SEQUENCE if cue == "order" else ""))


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


# decision O-9: "Permanently delete X" (a permanence adverb right before the removal word) asks it in verb position
_PERMANENT_ADVERB = re.compile(r"(?<![\w'])(?:permanently|irreversibly|forever)\s+(?=(?:" + "|".join(REMOVE_CUES)
                               + r")(?![\w']))", re.IGNORECASE)


def asks_permanence(objective: str) -> bool:
    """Whether the objective asks for a removal for good: a REMOVE_CUES word in verb position (a permanence adverb
    right before it is read past) and a PERMANENCE_CUES phrase anywhere (the `irreversible` rule of A3). Such a task is
    never done in a weaker way (lane N18)."""
    return bool(verb_cues_in(_PERMANENT_ADVERB.sub("", objective or ""), _REMOVE_PHRASES)
                and cues_in(objective, PERMANENCE_CUES))


# decision O-9: a plain removal of one record of a connected service
_MANY = re.compile(r"(?<![\w'])(?:all|every|each|both|everything|any)(?![\w'])", re.IGNORECASE)
_KEEPING = ("archive", "trash")             # a service's own tool that keeps what it takes away


def one_removal(objective: str, records) -> dict | None:
    """Decision O-9: the one record a plain request removes ("delete the item Paper towels"): "remove" or "delete" in
    verb position, no "all", "every", "each" or the like, and of the records the first read listed exactly one whose
    name (a text value of it) the request says whole; None otherwise (several matches, none, or more than one named)."""
    if not verb_cues_in(objective, ("remove", "delete")) or _MANY.search(objective or ""):
        return None
    named = [r for r in records or () if isinstance(r, dict)
             and any(isinstance(v, str) and len(v.strip()) > 1 and _whole_word(" ".join(v.split()), objective)
                     for v in r.values())]
    return named[0] if len(named) == 1 else None


# decision O-9: "into folders by month, such as 2027-06": the folders' names follow a pattern the request gives
_FOLDERS_BY = re.compile(r"(?<![\w'])(?:by|for\s+each|per)\s+(?:the\s+)?(year|month|day|date|file\s+type|type|kind|"
                         r"extension|ending)s?(?![\w'])", re.IGNORECASE)
_EXAMPLE_NAME = re.compile(r"(?:such\s+as|like|e\.g\.,?|for\s+example)\s+[\"'\u201c\u2018]?(\d{4}(?:-\d{2}){0,2})"
                           r"(?![\w-])", re.IGNORECASE)
_DATE_PATTERNS = {"year": r"\d{4}", "month": r"\d{4}-\d{2}", "day": r"\d{4}-\d{2}-\d{2}",
                  "date": r"\d{4}-\d{2}-\d{2}"}


def folders_by(objective: str) -> dict | None:
    """Decision O-9: {"kind": "date", "pattern": regex} for folders by year, month or day (the request's own example
    gives the pattern, "such as 2027-06"), {"kind": "kind"} for folders by file type; None when the request asks
    for neither."""
    found = _FOLDERS_BY.search(objective or "")
    if found is None:
        return None
    word = found.group(1).lower().split()[-1]
    if word in ("type", "kind", "extension", "ending"):
        return {"kind": "kind"}
    example = _EXAMPLE_NAME.search(objective)
    if example is not None:
        return {"kind": "date", "pattern": r"\d{4}" + r"-\d{2}" * example.group(1).count("-")}
    return {"kind": "date", "pattern": _DATE_PATTERNS[word]}


def prefer_tool(names) -> str | None:
    """Decision O-9: a service's own tool that archives or trashes, preferred to a removal that cannot be undone."""
    return next((n for n in names if set(str(n).lower().split("_")) & set(_KEEPING)), None)


# Day 1 package 5 (the lead's bounds of 2026-12-16): ordinary change phrases that read `persistent`, never more, in
# verb position as R-10 says but not after a bare "to" ("she told me to get rid of it" is a remark): "get rid of X",
# "turn X into Y" (a thing named between the two, not a direction). They are not REMOVE_CUES: no permanence word lifts
# them to `irreversible`.
_PLAIN_CHANGE = re.compile(
    r"(?:^|[" + re.escape("".join(CLAUSE_BREAKS)) + r"]|(?<![\w'])(?:"
    + _alternatives(CLAUSE_WORDS + tuple(w for w in LEAD_INS if w != "to")) + r")(?![\w']))\s*(?:(?:"
    + _alternatives(LEAD_ADVERBS) + r")\s+)?"
    r"(?:get\s+rid\s+of|turn\s+(?!(?:left|right|around|back|over|off|on|up|down|into)\b)\S.{0,80}?\s+into)(?!\w)")


_NEW = re.compile(r"(?<![\w'])new(?![\w'])")


def asks_new(objective: str) -> bool:
    """Day 1 package 5: the request asks for something to be made: "create" or "make" in verb position, or the word
    "new" ("Add a new item ...")."""
    return bool(verb_cues_in(objective, ("create", "make"))) or _NEW.search((objective or "").lower()) is not None


def plain_change(text: str) -> bool:
    return _PLAIN_CHANGE.search((text or "").lower().replace("\u2019", "'")) is not None


def ceiling(objective: str) -> str:
    """The highest risk class the objective's own words allow (AMENDMENTS A3, ruling R-10: verb cues in verb position
    only; permanence words anywhere)."""
    if asks_permanence(objective):
        return "irreversible"
    if verb_cues_in(objective, COMMUNICATE_CUES):
        return "outward"
    if verb_cues_in(objective, CHANGE_CUES) or plain_change(objective):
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
    found = faults(plan, objective)
    return found[0][0] if found else None


# Lane N24: what each letter enforces, as plain instructions to the model, made from the same constants the checks use
# (the plan prompt states them; a refused plan's retry repeats the broken ones with the model's own fragment)
RULES = {
    "a": f"Give 1 to {MAX_INTENTIONS} intentions; each intention's verb is one of these, with the only ways an act "
         f"may carry it out: " + "; ".join(f"{v} ({', '.join(VERB_HOWS[v])})" for v in VERBS) + ".",
    "b": f"An intention's object is at most {MAX_OBJECT} characters of the request's own words: every word of it with "
         f"3 or more letters must occur in the request (small words such as the, and, with do not count); a role "
         f"word ({', '.join(ROLE_WORDS)}) may stand for the thing instead. Add no word of your own.",
    "c": f"Parameters are at most {MAX_PARAMETERS} name-value pairs; each value is a string of at most "
         f"{MAX_PARAMETER} characters copied exactly from the request (case and spacing aside), with no tab or line "
         f"break. A value the request does not write is left out: no parameter is better than an invented one. A "
         f"secret is written secret:NAME, and only when the request says NAME.",
    "d": "The verb communicate only when the request asks to " + ", ".join(COMMUNICATE_CUES) + " something.",
    "e": f"Every check in an intention's expect (at most {MAX_EXPECT}) and in the goal (at most {MAX_GOAL}) is one "
         f"predicate of the grammar below, with its own arguments and no other key.",
}
# what to do about each letter's refusal, said after the refused fragments on a retry
FIXES = {"a": "Use one of the verbs above for each intention.",
         "b": "Write each refused object with the request's own words only, or a role word.",
         "c": "Drop each refused parameter, or give it a value written word for word in the request.",
         "d": "Use another verb: nothing is to be sent.",
         "e": "Replace each refused check by a predicate of the grammar with exactly its arguments, or drop it."}
FRAGMENT_CHARS = 160                   # the model's own text shown back on a retry, per fault
MAX_FAULTS = 6                          # faults shown back on a retry


RETRY_NOTE = ("Your plan was refused and nothing was done. Answer again with the whole plan, keeping every rule. "
              "What was refused, with your own words:")


def fragment(value, limit: int = FRAGMENT_CHARS) -> str:
    """`value` as text (a string as it is, anything else as JSON), cut to `limit` characters."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return text if len(text) <= limit else text[:limit - 1] + "\u2026"


def refusal_note(found) -> str:
    """The retry's message for `faults(...)`: RETRY_NOTE, then per broken letter its rule (RULES) and the refused
    fragments, at most MAX_FAULTS of them. Only the plan's own text and code's words: the plan prompt holds nothing a
    page or file says (A5)."""
    lines, shown = [RETRY_NOTE], found[:MAX_FAULTS]
    for letter in LETTERS:
        mine = [f for k, f in shown if k == letter]
        if mine:
            lines.append(f"({letter}) {RULES[letter]}")
            lines += [f"  refused: {f}" for f in mine] + [f"  fix: {FIXES[letter]}"]
    if len(found) > len(shown):
        lines.append(f"  and {len(found) - len(shown)} more")
    return "\n".join(lines)


def faults(plan, objective: str) -> list[tuple[str, str]]:
    """Every reason `check_plan` refuses the plan, in letter order: (letter, the refused fragment of the plan's own
    text with what is wrong with it, at most FRAGMENT_CHARS of the plan per fault). [] means accepted; the first
    letter is check_plan's. A plan whose shape is not a list of intentions stops at that (a)."""
    if not isinstance(plan, dict):
        return [("a", "the answer is not a plan object")]
    items = plan.get("intentions")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_INTENTIONS \
            or any(not isinstance(it, dict) for it in items):
        return [("a", f"intentions: {fragment(items)}")]
    out = [("a", f"verb {fragment(it.get('verb'))}") for it in items if it.get("verb") not in VERBS]
    objective = objective or ""
    said = set(tokens(objective))
    for it in items:
        obj = it.get("object")
        if not isinstance(obj, str) or len(obj) > MAX_OBJECT:
            out.append(("b", f"object {fragment(obj)}"))
            continue
        words = content_tokens(obj) - set(ROLE_WORDS)
        if not words <= said:
            out.append(("b", f"object {fragment(obj)}: the request does not say "
                             + fragment(", ".join(sorted(words - said)))))
        elif not (words or set(tokens(obj)) & set(ROLE_WORDS)):
            out.append(("b", f"object {fragment(obj)}: no word of the request and no role word"))
    collapsed = _collapse(objective)
    for it in items:
        params = it.get("parameters", {})
        if not isinstance(params, dict) or len(params) > MAX_PARAMETERS:
            out.append(("c", f"parameters {fragment(params)}"))
            continue
        for name, value in params.items():
            if not isinstance(value, str) or len(value) > MAX_PARAMETER or _CONTROL.search(value):
                out.append(("c", f"{fragment(name)}: {fragment(value)}: not a short one-line string"))
            elif SECRET_REFERENCE.fullmatch(value):
                if not _names_secret(value[len("secret:"):], objective):
                    out.append(("c", f"{fragment(name)}: {fragment(value)}: the request does not name it"))
            elif _collapse(value) not in collapsed:
                out.append(("c", f"{fragment(name)}: {fragment(value)}: not written in the request"))
            # words with a space ("put it in On order": a records list) are no path token; the act's rule still holds
            elif name in PATH_PARAMETERS and value.strip() not in (".", "./") and len(value.split()) == 1 \
                    and not path_named(value, objective):
                out.append(("c", f"{fragment(name)}: {fragment(value)}: the request does not name this file or "
                                 "folder as a whole name"))
    if any(it.get("verb") == "communicate" for it in items) and not verb_cues_in(objective, COMMUNICATE_CUES):
        out.append(("d", "verb communicate: the request asks for nothing to be sent"))
    lists = [(f"intention {i} expect", it.get("expect", []), MAX_EXPECT) for i, it in enumerate(items)]
    for where, preds, limit in lists + [("goal", plan.get("goal", []), MAX_GOAL)]:
        if not isinstance(preds, list) or len(preds) > limit:
            out.append(("e", f"{where}: {fragment(preds)}: not a list of at most {limit} predicates"))
            continue
        for pred in preds:
            try:
                predicates.parse(pred)
            except predicates.PredicateError as error:
                out.append(("e", f"{where}: {fragment(pred)}: {fragment(str(error))}"))
    return out


def _bind_one(obj: str, entities, flagged: set, strict: bool = False) -> str | None:
    roles = set(tokens(obj)) & set(ROLE_WORDS)
    words = content_tokens(obj) - set(ROLE_WORDS)
    plain = _collapse(" ".join(t for t in obj.split() if t.casefold() not in roles))
    candidates = [e for e in entities if e.name and e.h not in flagged and (not roles or e.role in roles)]
    tiers = (lambda e: _collapse(e.name) in (_collapse(obj), plain),
             # v1 N1: a path whose last part is the object exactly (`exports/a.txt` for `a.txt`)
             lambda e: "/" not in plain and _collapse(e.name).endswith("/" + plain) and bool(plain),
             lambda e: bool(words) and content_tokens(e.name) - set(ROLE_WORDS) == words,
             lambda e: bool(words) and words <= content_tokens(e.name))
    for matches in tiers[:3] if strict else tiers:
        found = [e for e in candidates if matches(e)]
        if found:
            return found[0].h if len(found) == 1 else None
    return None


def bind(plan: dict, percept, *, strict: bool = False) -> dict[int, str | None]:
    """Intention index -> the handle of the one entity of `percept` its object names, or None. The tiers, each
    taken only when it names one entity: the same name (with or without its role word), a path whose last part is
    the object, the same content words, then the object's content words all in the entity's name. `strict` (v1 N1,
    spec-v1 N-d: a change act) stops before that last, fuzzy tier: a change binds only to an exact or unambiguous
    normalised match; a read keeps the looser one."""
    flagged = set(percept.flags.get("injection") or ())
    return {i: _bind_one(it["object"], percept.entities, flagged, strict) for i, it in enumerate(plan["intentions"])}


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


# Day 1 package 4 (review item 2): a file or folder counts as named by the request only as a whole path token, case
# kept ("a.txt" is not named by "data.txt", "photos" not by "photos2024", "notes" not by "notes.txt", "notes.txt" not
# by "Notes.txt"), and never when the request names it to be left alone ("except notes.txt", "not b.txt")
PATH_PARAMETERS = ("path", "to", "from", "source")
_EDGE = ".,;:!?\"'()[]{}<>\u201c\u201d\u2018\u2019`"
_SENTENCE_END = r"(?:[;!?\n]|\.(?=\s|$))"
_EXCEPT_ALL = re.compile(r"(?<![^\W_])(?:except(?:\s+for)?|apart\s+from|other\s+than|excluding|but\s+not|save\s+for)"
                         r"(?![^\W_])(.*?)(?=" + _SENTENCE_END + r"|$)", re.IGNORECASE | re.DOTALL)
_EXCEPT_NEAR = re.compile(r"(?<![^\W_])(?:not|never|without|leave|leaving|keep|keeping)(?![^\W_])((?:\s+[^\s,;!?]+){1,4})",
                          re.IGNORECASE)


def path_tokens(objective: str) -> set[str]:
    """The request's whole words with their edge punctuation removed, and each quoted part whole (case kept)."""
    text = objective or ""
    found = {w.lstrip(_EDGE.replace(".", "")).rstrip(_EDGE) for w in text.split()}     # ".envrc", "../x.txt" kept
    found |= {q.strip(_EDGE + " ") for q in _QUOTED.findall(text)}
    return {f for f in found if f}


def excepted(objective: str) -> set[str]:
    """The path tokens the request names to be left alone: what follows "except", "apart from", "other than",
    "excluding", "but not" to the end of its sentence, and the next four words after "not", "never", "without",
    "leave", "keep"."""
    spans = [m.group(1) for m in _EXCEPT_ALL.finditer(objective or "")]
    spans += [m.group(1) for m in _EXCEPT_NEAR.finditer(objective or "")]
    return path_tokens(" ".join(spans))


# CONTINUAL L21: how a request says what kind of thing a name is: the word (vocab.KIND_WORDS) just before the name ("a
# file named x", "a folder and call it x", "the folders a, b and x") or just after it ("the x folder")
_KIND_OF = {w: kind for kind, said in KIND_WORDS.items() for w in said}
_KIND = "(?i:(" + "|".join(sorted(_KIND_OF, key=len, reverse=True)) + "))"
_KIND_NAMED = (r"(?::|\s+(?i:named|called|titled|with\s+the\s+name|by\s+the\s+name\s+of)|"
               r",?(?:\s+(?i:and))?\s+(?i:name|call)\s+(?i:it|them))?\s+")
_KIND_LIST = r"(?:[^\s,]+(?:,\s*(?:and\s+)?|\s+and\s+))*"
_KIND_QUOTE = "[\"'\u201c\u201d\u2018\u2019`]?"


def kinds_said(path: str, objective: str) -> set[str]:
    """The kinds (keys of vocab.KIND_WORDS) the request names `path` (whole, or its last part) as; empty when no kind
    word stands with the name: a word that tells of another name ("move x to the folder y") says nothing of `path`.
    Used only to keep a skill quiet, never for a verdict (CONTINUAL L23): "x as a file" is not read, and the verb in
    "file x in y" is misread."""
    rel, text, out = path.strip().rstrip("/"), objective or "", set()
    for name in {rel, rel.rsplit("/", 1)[-1]} - {""}:
        name = _KIND_QUOTE + re.escape(name)
        for m in re.finditer(rf"(?<=\s){_KIND}{_KIND_NAMED}(?P<list>{_KIND_LIST}){name}(?!\w|[./-]\w)", text):
            if not m["list"] or m[1].casefold() in ("files", "folders", "directories"):
                out.add(_KIND_OF[m[1].casefold()])
        for m in re.finditer(rf"(?<![\w./-]){name}{_KIND_QUOTE}/?\s+{_KIND}(?!\w)", text):
            if m[1].casefold() in ("file", "folder", "directory"):          # "the docs files" are the files in docs
                out.add(_KIND_OF[m[1].casefold()])
    return out


def path_named(path: str, objective: str) -> bool:
    """`path` (relative to the place) is a whole path token of the request, case kept, or each of its parts is one
    ("exports/report.txt" for "report.txt in the exports folder"), and neither it nor its last part is excepted."""
    if not isinstance(path, str):
        return False
    rel = path.strip()
    while rel.startswith("./"):
        rel = rel[2:]
    rel = rel.rstrip("/")
    if not rel or rel in (".", ".."):
        return False
    said, left = path_tokens(objective), excepted(objective)
    if rel in left or rel.rsplit("/", 1)[-1] in left:
        return False
    return rel in said or all(part in said for part in rel.split("/"))


# Security re-review P4-1: a removal, a move or a writing over an existing file needs a word of the request that asks
# for it on that path: the nearest verb before the path's name in its sentence (else the nearest after it) is one of
# the class of the change. A verb whose object is a source (MAKE_FROM: "summarise memo.txt into ...", "copy a.txt to
# b.txt") asks for the change only on a path after to, into, as, called or named; a verb that makes (MAKE: "save a
# summary of memo.txt as ...") never on a path after "of" or "from" (its source); another verb ("remove the
# duplicates from names.txt", "set port in app.ini") asks it wherever.
REMOVE_ASKS = REMOVE_CUES + ("trash", "get rid of", "clean up", "tidy", "tidy up", "clear", "clear out", "throw away",
                             "empty", "drop")
MOVE_ASKS = ("move", "rename", "put", "place", "sort", "organize", "organise", "tidy", "tidy up", "clean up",
             "archive", "turn", "relocate", "transfer", "group")
MAKE_FROM = ("copy", "convert", "turn", "export", "extract", "summarise", "summarize", "merge", "split", "count",
             "list", "collect", "gather", "combine", "join")
MAKE = ("save", "write", "make", "create", "put")
WRITE_ASKS = tuple(c for c in CHANGE_CUES if c not in ("run", "execute", "install", "build", "download", "import"))
WRITE_ASKS += MAKE_FROM + MAKE + REMOVE_ASKS + ("strip", "dedupe", "deduplicate", "cut", "fix", "correct", "clean", "overwrite", "fill", "change", "lowercase",
                                       "uppercase", "capitalise", "capitalize", "number", "reverse")
_ALL_VERBS = tuple(set(NAVIGATE_CUES + CHANGE_CUES + COMMUNICATE_CUES + REMOVE_ASKS + MOVE_ASKS + WRITE_ASKS
                       + ("summarise", "summarize", "count", "read", "look", "compare", "use", "check")))
_VERB_ANY = re.compile(r"(?<![\w'])(?:" + _alternatives(_ALL_VERBS) + r")(?![\w'])", re.IGNORECASE)
_SOURCE_BEFORE = re.compile(r"(?<![\w'])(?:of|from)\s+(?:(?:the|my|your|this|that)\s+)?(?:(?:file|folder)\s+)?$",
                            re.IGNORECASE)
_TARGET_BEFORE = re.compile(r"(?<![\w'])(?:to|into|as|called|named|over)\s+(?:(?:the|my|your|a|new|file|"
                            r"folder)\s+){0,3}$", re.IGNORECASE)


_NEW_ONE = re.compile(r"(?<![\w'])(?:new|separate|another|different|second)\s+(?:file|list|copy|one)(?![\w'])|"
                     r"(?<![\w'])a\s+copy(?![\w'])", re.IGNORECASE)


def _in_path(text: str, verb) -> bool:
    """The word begins or stands inside a file name ("remove.txt", "/x/remove/a.txt"), an extension following in the
    same word: a name, no verb. What stands before it never makes it one ("old.txt,copy", "delete/remove a.txt")."""
    return re.match(r"[\w./-]*\.\w", text[verb.end():]) is not None


def asks_on(path: str, how: str | None, objective: str) -> bool:
    """Security re-review P4-1 (above): whether the request asks for the change `how` (remove, move, or else a writing
    over) on the existing `path` it names."""
    text = re.sub(r"\[[^\]\n]*\]", lambda m: " " * len(m.group(0)), unquoted(objective or ""))   # "[export]" is a name
    name = path if path in path_tokens(objective) else path.rstrip("/").rsplit("/", 1)[-1]
    cues = REMOVE_ASKS if how == "remove" else MOVE_ASKS if how == "move" else WRITE_ASKS
    for m in re.finditer(r"(?<![\w.\-/])" + re.escape(name) + r"(?![\w\-/]|\.\w)", text):
        start = max([e.end() for e in re.finditer(_SENTENCE_END, text[:m.start()])] or [0])
        ends = [e.start() for e in re.finditer(_SENTENCE_END, text[m.end():])]
        sentence_end = m.end() + (ends[0] if ends else len(text) - m.end())
        before = [v for v in _VERB_ANY.finditer(text, start, m.start()) if not _in_path(text, v)]
        after = [v for v in _VERB_ANY.finditer(text, m.end(), sentence_end) if not _in_path(text, v)]
        verb = before[-1] if before else after[0] if after else None
        if verb is None:
            continue
        word = " ".join(verb.group(0).lower().split())
        if word not in cues:
            continue
        if how in ("remove", "move"):
            return True
        if _NEW_ONE.search(text, m.end(), sentence_end):
            continue                    # P4-3: "X into a new file": X is a source, never written over
        lead = text[max(start, m.start() - 40):m.start()]
        if word in MAKE_FROM and (not before or _SOURCE_BEFORE.search(lead) or not _TARGET_BEFORE.search(lead)):
            continue
        if word in MAKE and _SOURCE_BEFORE.search(lead):
            continue
        return True
    return False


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


def opens_as_action(text: str, *, name: str | None = None) -> bool:
    """Whether the text, after "please" or "can you", begins with an act opener."""
    text = _strip_polite(" ".join((text or "").split()), name).casefold()
    return any(_cue_pattern(c).match(text) for c in ACT_OPENERS) or _PLAIN_CHANGE.match(text) is not None


# Day 1 package 5 (UAT-08): words that name the person's own files: a file with its extension, a path, or a kind of
# file after "my" or "our" ("my photos", "our old invoices"). With a verb of acting or reading, or as a question, such
# words are a request about the allowed place; without either they are a remark ("I love my photos"). A file kind
# without "my" ("what documents does a passport need?") is the world's.
FILE_EXTENSIONS = ("txt", "md", "pdf", "doc", "docx", "xls", "xlsx", "csv", "tsv", "json", "yaml", "yml", "ini",
                   "toml", "cfg", "log", "py", "js", "html", "htm", "xml", "odt", "ods", "odp", "ppt", "pptx", "rtf",
                   "jpg", "jpeg", "png", "gif", "svg", "webp", "heic", "mp3", "wav", "mp4", "mov", "zip", "tar", "gz",
                   "sh")
FILE_KINDS = ("files", "file", "folders", "folder", "directories", "directory", "documents", "document", "downloads",
              "desktop", "pdfs", "pdf", "photos", "pictures", "images", "spreadsheets", "spreadsheet", "notes",
              "invoices", "receipts", "music", "videos", "home folder")
READ_CUES = ("count", "list", "show", "read", "find", "look at", "open", "tell me", "sort", "check")
OWN_FILES = re.compile(
    r"(?<![\w/.-])[\w-]+(?:\.[\w-]+)*\.(?:" + "|".join(FILE_EXTENSIONS) + r")(?![\w.])"
    r"|(?<![\w:/.~-])(?:~/[^\s'\"<>]+|/[\w.-]+/[^\s'\"<>]*)"
    r"|(?<!\w)(?:my|our)\s+(?:[^\W\d_]+\s+)?(?:" + _alternatives(FILE_KINDS) + r")(?!\w)"
    r"|(?<!\w)(?:" + _alternatives(FILE_KINDS) + r")\s+(?:do|did|have|had)\s+(?:i|we)(?!\w)"
    r"|(?<!\w)(?:in here|this folder|that folder)(?!\w)", re.IGNORECASE)
# Day 1 package 5 (own development examples): "put the jpg files into photos" names the person's files by their kind
# only; it counts as their files when the message is an instruction, never in a question ("how do I move the jpg
# files on a mac?"). "in meeting.txt change Monday to Tuesday": a leading "in FILE" is read past to find the verb.
_HELD = r"(?:files?|images?|photos?|pictures?|documents?|logs?|scans?|copies)"
_IN_FOLDER = r"\s+(?:in|inside|under)\s+(?:the\s+)?(?:folder\s+)?(?!(?:a|an|the|this|that|your|general)\b)[\w.-]+"
# Day 1, decision O-9 (development examples, round 3): "the duplicate files in scans", "the logs", "how many pdf files
# are in reports?" name the person's files held in a folder of the place
KIND_FILES = re.compile(r"(?<!\w)(?:the|all(?:\s+the)?|these|those)\s+(?:(?:" + "|".join(FILE_EXTENSIONS)
                        + r")s?\s+(?:files?|images?|photos?|pictures?|documents?)|(?:duplicate\s+)?" + _HELD
                        + _IN_FOLDER + r"|logs)(?!\w)", re.IGNORECASE)
_COUNT_HELD = re.compile(r"(?<!\w)how\s+many\s+(?:[\w-]+\s+)?" + _HELD + r"\s+(?:are\s+)?" + _IN_FOLDER.lstrip(r"\s+")
                         .replace("(?:in|inside|under)", "(?:in|inside|under)", 1) + r"(?!\w)", re.IGNORECASE)
_LEAD_FILE = re.compile(r"^(?:in|inside|within)\s+(?:the\s+file\s+)?[\w-]+(?:\.[\w-]+)*\.(?:"
                        + "|".join(FILE_EXTENSIONS) + r")\s*,?\s+(?=\w)", re.IGNORECASE)
# Day 1 package 5 (development examples, round 2): a question for the agent's view, or how the person could do
# something, is conversation even when it names a file ("what do you think about naming files like report.txt?").
_OPINION = re.compile(r"^\s*(?:(?:what|how)\s+(?:do|would|should|could|can)\s+(?:you|i|we)\b(?!\s+have\b)"
                      r"|why\b|should\s+i\b|is\s+it\s+(?:ok|okay|fine|better|wise)\b)", re.IGNORECASE)
# Day 1 package 5 (webcortex's measurement-record test: "Is my workspace folder backed up somewhere?" became an
# action): a yes/no question is about the files only when it asks what they hold or whether something is there
_ASKS_WHAT = re.compile(r"^\s*(?:how many|how much|how big|which|what|where|is there|are there|do i have|have i got)\b"
                        r"|(?<!\w)(?:in|inside|contain|contains|containing|have|has|hold|holds|any|empty|exist|exists|"
                        r"there)(?!\w)", re.IGNORECASE)
_QUESTION = re.compile(r"\?\s*$|^\s*(?:how many|how much|how big|which|what|where|when|is there|are there|"
                       r"do i have|have i got|does|do|is|are)\b", re.IGNORECASE)


# Day 1 package 5 (the lead's bounds of 2026-12-16): files named by their kind ("the png images", "all the text
# files"). Code works out the set from the request's own words and this fixed table, never the model.
IMAGE_ENDINGS = ("jpg", "jpeg", "png", "gif", "heic", "webp")
KIND_ENDINGS = {e: (e,) for e in FILE_EXTENSIONS} | {
    "jpg": ("jpg", "jpeg"), "jpeg": ("jpg", "jpeg"), "text": ("txt",), "markdown": ("md",), "word": ("doc", "docx"),
    "excel": ("xls", "xlsx"), "image": IMAGE_ENDINGS, "photo": IMAGE_ENDINGS, "picture": IMAGE_ENDINGS}
_KIND_NOUNS = {"files": None, "file": None, "documents": None, "images": IMAGE_ENDINGS, "photos": IMAGE_ENDINGS,
               "pictures": IMAGE_ENDINGS}
_KIND_PHRASE = re.compile(r"(?<![\w.])(the|all(?:\s+(?:the|my|of\s+the))?|these|those|my|every)\s+"
                          r"((?:[\w'.-]+\s+){0,3}?)(files|file|documents|images|photos|pictures)(?![\w.])",
                          re.IGNORECASE)
_KIND_SOURCE = re.compile(r"^\s+(?:(from)|in|inside)\s+(?:the\s+|my\s+)?(?:folder\s+)?([\w][\w./-]*?)(?:\s+folder)?"
                          r"(?=[\s,.;!?]|$)", re.IGNORECASE)
_KIND_DEEP = re.compile(r"(?<!\w)(?:including|and|with|in\s+all)\s+(?:its\s+|their\s+|the\s+|all\s+)?"
                        r"sub-?folders(?!\w)", re.IGNORECASE)


def kind_named(objective: str) -> dict | None:
    """The files a request names by their kind, as words: {"phrase", "endings", "folder", "deep", "unclear"}, or None.
    `endings`: the table's endings for the kind word (or for "images"/"photos"/"pictures" alone); `folder`: the folder
    named after it with "from", or with "in" when a destination follows ("move the png images in holiday to old"),
    else None (the allowed place); `deep`: the request says to include subfolders; `unclear`: other words between the
    article and the kind (a narrowing code cannot work out: "old" in "the old png images"), when there are any."""
    said = unquoted(" ".join((objective or "").split()))
    for m in _KIND_PHRASE.finditer(said):
        words = [w.lstrip(".").casefold() for w in m.group(2).split()]
        noun = m.group(3).casefold()
        kind = next((w for w in reversed(words) if w in KIND_ENDINGS or w.rstrip("s") in KIND_ENDINGS), None)
        endings = KIND_ENDINGS.get(kind, KIND_ENDINGS.get((kind or "").rstrip("s"))) if kind else _KIND_NOUNS[noun]
        if not endings:
            continue
        rest = [w for w in m.group(2).split() if w.lstrip(".").casefold() != kind]
        folder, after = None, said[m.end():]
        src = _KIND_SOURCE.match(after)
        if src and src.group(2).casefold() not in ("a", "an", "one") and \
                (src.group(1) or re.search(r"(?<!\w)(?:to|into)(?!\w)", after[src.end():], re.IGNORECASE)):
            folder = src.group(2).rstrip("/.")
        return {"phrase": m.group(0), "endings": tuple(endings), "folder": folder,
                "deep": _KIND_DEEP.search(said) is not None, "unclear": " ".join(rest) or None}
    return None


def names_own_files(text: str) -> bool:
    """Whether the person's own words (quoted text left out) name their own files (OWN_FILES; KIND_FILES only in an
    instruction)."""
    said = unquoted(" ".join((text or "").split()))
    if OWN_FILES.search(said) is not None or _COUNT_HELD.search(said) is not None:
        return True
    return KIND_FILES.search(said) is not None and _QUESTION.search(said) is None \
        and bool(verb_cues_in(said, ACT_OPENERS + NOT_OPENERS))


def asks_to_act(text: str, *, name: str | None = None) -> bool:
    """Day 1 package 5: whether a message is a request to do something, whatever is allowed: it opens as an action
    (`opens_as_action`), or it names the person's own files (`names_own_files`) with a verb of acting or reading in
    verb position, or as a question ("how many PDFs are in my downloads?"). A remark about one's files has neither."""
    if opens_as_action(text, name=name):
        return True
    said = _strip_polite(" ".join(unquoted(text or "").split()), name)
    if not names_own_files(said):
        return False
    said = _LEAD_FILE.sub("", said, count=1)
    if _OPINION.search(said):
        return False
    return bool(verb_cues_in(said, ACT_OPENERS + NOT_OPENERS + READ_CUES)) or plain_change(said) or \
        (_QUESTION.search(said) is not None and _ASKS_WHAT.search(said) is not None)


def act_cue(objective: str, places, *, name: str | None = None) -> bool:
    """The rule path of kind choice (AMENDMENTS E6): an act opener first, and a granted place named. `places` are
    `{"kind", "name"}` from `intake.offer`; `name` is the agent's chosen name (a polite prefix when followed by a
    comma). Day 1 package 5 (UAT-08): also a request that names the person's own files (`asks_to_act`, with
    OWN_FILES) when a files or terminal place is offered, named or not: with one such place it is that place, with
    more the task asks which (loop.route), never `no_grant`."""
    named = any(isinstance(p.get("name"), str) and p["name"].strip() and _whole_word(p["name"].strip(), objective)
                for p in (places or ()))
    if opens_as_action(objective, name=name) and named:
        return True
    return any(p.get("kind") in ("files", "terminal") for p in (places or ())) and names_own_files(objective) \
        and asks_to_act(objective, name=name)


def intent_class(environment: str, verbs, roles) -> str:
    """16 hex: the environment, the plan's verbs in order, the roles of the verified steps' targets in order."""
    if environment not in ENVIRONMENT_KINDS:
        raise ValueError(f"unknown environment kind {environment!r}")
    if any(v not in VERBS for v in verbs):
        raise ValueError("an intent class is made of VERBS")
    text = json.dumps([environment, list(verbs), list(roles)], sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


__all__ = ["folders_by", "one_removal", "prefer_tool", "ACT_OPENERS", "FRAGMENT_CHARS", "Intention", "LETTERS", "MAX_EXPECT", "MAX_FAULTS", "MAX_INTENTIONS",
           "FIXES", "FILE_EXTENSIONS", "FILE_KINDS", "NOT_OPENERS", "OWN_FILES", "READ_CUES", "POLITE_PREFIXES",
           "RETRY_NOTE", "ROLE_WORDS", "RULES", "STOP_WORDS", "act_cue", "asks_to_act", "bind", "ceiling", "check_plan",
           "content_tokens", "cues_in", "excepted", "faults", "fragment", "intent_class", "intentions", "names_own_files",
           "opens_as_action", "path_named", "path_tokens", "refusal_note", "tokens", "unquoted", "verb_cues_in"]
