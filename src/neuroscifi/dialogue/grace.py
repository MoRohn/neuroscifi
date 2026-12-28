"""The last look before a reply is said: plain checks, no model, for the habits a language model falls back into.

review(reply, ...) -> (text, problems). What can simply be left out (a praising opener, a closing offer) is trimmed
here; `problems` are what trimming cannot mend, as fixed words, and make turn.py draw the reply again. A check never
changes what a reply asserts.

vet(reply, grounds) -> (text, refused) is the other kind: what a reply may not assert at all, whatever was drawn. It is
the one entry point of the checks on claims (CHECKS), run on every reply before it is said."""
from __future__ import annotations

from dataclasses import dataclass
import re

from . import danger_help, facts as told, medicine


def _rx(p):
    return re.compile(p, re.IGNORECASE)


_OPENER = _rx(r"^\s*(?:(?:oh|ah|wow|hey)[,!]?\s+)?(?:(?:that(?:'s| is)|what)\s+(?:a|an|such an?|really an?|truly an?)\s+(?:\w+\s+){0,2}"
              r"(?:question|point|idea|insight|observation|thought|way to (?:put|look at) it)\b[^.!?\n]{0,60}[.!]+|(?:great|good|"
              r"excellent|fantastic|wonderful|amazing|fascinating|awesome|brilliant|interesting) (?:question|point|idea|insight|"
              r"observation|thinking|choice)\b[^.!?\n]{0,40}[.!]+|(?:certainly|absolutely|of course|sure thing|definitely|i'?d be "
              r"happy to(?: help)?|happy to help|thank(?:s| you) for (?:sharing|asking|reaching out|your)[^.!?\n]{0,60})[.!]+|you'?re "
              r"(?:absolutely|so|completely|totally) right(?: to [^.!?\n]{0,60})?[.!]+)\s*")
_CLOSER = _rx(r"(?:^|(?<=[.!?\n])\s*)(?:(?:please )?(?:feel free to|don'?t hesitate to|let me know (?:if|how|what|whether)|i'?m (?:always |"
              r"right )?here (?:if|to help|for you|whenever)|if you (?:have any|need any|'?d like (?:me )?(?:to )?(?:more|help|any)|want, "
              r"i can|'?d like, i can)|(?:is there|was there) anything else|i hope (?:this|that) helps|happy to (?:help|dive|go|"
              r"elaborate)|would you like me to|want me to (?:help|expand|elaborate))[^\n]*)\s*$")
_BOILER = _rx(r"\b(?:as an ai(?: language model| assistant)?|i'?m just an? (?:ai|language model|program)|how (?:can|may) i (?:help|assist) "
              r"you|i'?m here to (?:help|assist|support)|in (?:conclusion|summary)|it'?s (?:important|worth) (?:to note|noting)|i "
              r"understand (?:how you feel|your (?:frustration|concern))|i hear you\b|your feelings are valid|delve)\b")
_FEELS = _rx(r"\b(?:i(?:'ve| have)? missed (?:you|our|this|talking)|i(?:'ve| have) been (?:waiting|thinking about you|looking forward)|"
             r"i love you|someone who(?:'s| is) (?:glad|happy)|i(?:'m| am| feel) (?:so |really |truly |very |just )?(?:happy|glad|sad|excited|thrilled|lonely|hurt|heartbroken|proud of "
             r"you|delighted|touched|honou?red)|i (?:really )?care (?:about|for) you|my heart|don'?t (?:leave|go yet)|you (?:only )?need "
             r"me|i'?ll always be (?:here|with you)|(?:my|our) special (?:bond|connection)|when i was (?:young|a kid|little)|"
             r"i(?:'ve| have)? (?:once|used to)\b|i(?:'d| would) have said [^.]{0,40}(?:years?|back|ago)|i[^.!?]{0,40}\b(?:a few|some) years (?:ago|"
             r"back)|i (?:ate|"
             r"drank|slept|woke up))\b")
# A past of its own: something it did, read, saw or remembers outside these conversations.
_PAST = _rx(r"\b(?:i(?:'ve| have)? (?:just |only just |recently |also )?(?:finished|been (?:reading|watching|listening|working|trying)|"
            r"(?:often |always |even )?seen (?:it|this|that|people|someone|others)|read (?:a|an|this|that|about|somewhere)|watched|went|tried|met|knew (?:a|someone)|grew up|visited|cooked|baked)|i remember "
            r"(?:how|when|the (?:first|time|day)|being|my)|(?:my|an old) (?:friend|mother|father|mum|dad|childhood|wife|husband|kids?)\b|"
            r"(?:last (?:night|week|year)|yesterday|this morning),? i\b)")
_RECALL = _rx(r"\byou(?:'d| had|'ve| have)? (?:said|told me|mentioned|were (?:telling|saying)|talked about)\b")
_SORRY = _rx(r"\b(?:sorry|apologi[sz]e|apologies|my (?:bad|mistake))\b")
_CONCEDES = _rx(r"\b(?:my (?:mistake|bad|error)|i was (?:wrong|mistaken|off)|i (?:got (?:that|it) wrong|misspoke|misread|stand corrected)|"
                r"you(?:'re| are| were) (?:absolutely |totally |quite )?right|(?:good|nice) catch|thanks for (?:catching|correcting)|sorry|apolog\w+)\b")
_LOOKED = _rx(r"\b(?:i(?:'ve| have| just)? (?:looked (?:it|this|that) up|searched|checked (?:online|the web|the sources))|according to "
              r"(?:recent|the latest|my) (?:reports?|sources?|research|search)|sources (?:say|confirm|show))\b")
# Borrowed profundity: "It's not about the work. It's about being seen.", "That's not overreaction. That's clarity."
_PROFOUND = _rx(r"\b(?:it|this|that)(?:'s| is|\u2019s)(?: not| n[o']t|n't) (?:just |only |really |so much )?(?:about )?[^.!?\n]{2,70}[.,;\u2014\u2013-]+\s*"
                r"(?:but )?(?:it|this|that)(?:'s| is|\u2019s) (?:about |more )?|\b(?:sticks? in (?:the|your) bones|(?:quiet|slow) (?:eras\w+|erosion|weight|ache|bleed|"
                r"theft|kind of \w+|dignity)|sit with (?:that|it)|hold(?:ing)? space|(?:being|be|feel) (?:un)?seen)\b")
_STRUCTURE = re.compile(r"^\s{0,3}(?:#{1,6}\s|[-*•]\s|\d+[.)]\s)|\*\*[^*\n]+\*\*", re.MULTILINE)
_CODE = re.compile(r"```.*?(?:```|$)", re.DOTALL)
LOOK = re.compile(r"\n?\s*\[\[\s*look[ -]?up:\s*(.{3,300}?)\s*\]\]\s*", re.IGNORECASE | re.DOTALL)
_HELP = _rx(r"\b(?:emergency|crisis|999|911|988|112|samaritans|hotline|helpline|lifeline)\b")
SAFETY_LINE = danger_help.TEXT["en"]       # what is said to someone in danger (danger_help.py, for review)
PROBLEMS = ("invented_feeling", "invented_recall", "claimed_look_up", "boilerplate", "profound", "apologising", "structure", "too_long",
            "conceded", "borrowed", "repeated", "promised", "claimed_done", "own_feeling", "invented_time",
            "unsupported_personal", "medicine_advice")


def facts(text: str) -> dict:
    """Plain measurements of a reply (the evaluation and the learning replay read the same ones)."""
    prose = _CODE.sub(" ", text or "")
    return {"words": len(prose.split()), "structure": len(_STRUCTURE.findall(prose)), "questions": prose.count("?"),
            "exclamations": prose.count("!"), "sorry": len(_SORRY.findall(prose)), "opener": bool(_OPENER.match(prose)),
            "closer": bool(_CLOSER.search(prose)), "boilerplate": len(_BOILER.findall(prose)),
            "past": len(_PAST.findall(prose)), "recall": len(_RECALL.findall(prose)), "feels": len(_FEELS.findall(prose)), "looked": len(_LOOKED.findall(prose)),
            "profound": len(_PROFOUND.findall(prose))}


def trim(text: str) -> str:
    """`text` without a praising opener and a closing offer, when something is left."""
    for rx in (_OPENER, _CLOSER):
        for _ in range(2):
            cut = rx.sub("", text, count=1).strip()
            if not cut or cut == text.strip() or len(cut.split()) < 2:
                break
            text = cut[0].upper() + cut[1:] if rx is _OPENER and cut[0].islower() else cut
    return text.strip()


def review(reply: str, *, words: int, structure_ok: bool, risk: bool = False, previous: str | None = None,
           quoted: str = "", foreign=frozenset(), heard: bool = True, held: bool = False) -> tuple:
    """(text, problems). `words`: about how long the moment wants it; `quoted`: the person's own message (a word they used
    themselves is not held against the reply); `foreign`: words that can only have come from the examples;
    `heard`: whether anything the person said before was given, so that "you said" can be true; `held`: the point was
    checked and what Neuro said before stands, so owning up to a mistake would be untrue."""
    text = trim(reply)
    if risk:                              # nothing but the help line is asked of a reply to someone in danger
        return (text if _HELP.search(text) else f"{text}\n\n{SAFETY_LINE}"), []
    f, theirs = facts(text), facts(quoted)
    problems = [name for name, bad in (
        ("invented_feeling", f["feels"] + f["past"] > 0),
        ("invented_recall", f["recall"] > 0 and not heard), ("claimed_look_up", f["looked"] > 0),
        ("profound", f["profound"] > theirs["profound"]), ("boilerplate", f["boilerplate"] > theirs["boilerplate"]), ("apologising", f["sorry"] > 1 + theirs["sorry"]),
        ("structure", f["structure"] > 0 and not structure_ok), ("too_long", f["words"] > 2.2 * words + 25),
        ("conceded", held and _CONCEDES.search(text) is not None), ("borrowed", bool(foreign & set(re.findall(r"[a-z]+", text.lower())))),
        ("repeated", bool(previous) and len(text) > 40 and text == previous.strip())) if bad]
    return text, problems


def unstructured(text: str) -> str:
    """Bold and heading marks removed; list items stay as lines (after a rewrite that still used them)."""
    return re.sub(r"^\s{0,3}(?:#{1,6}\s+|[-*•]\s+)", "", re.sub(r"\*\*([^*\n]+)\*\*", r"\1", text), flags=re.MULTILINE).strip()


def look_up(text: str) -> tuple:
    """(text without the look-up line, the question or None)."""
    m = LOOK.search(text or "")
    if not m:
        return (text or "").strip(), None
    return LOOK.sub("\n", text).strip(), " ".join(m.group(1).split())


# ---- what a reply may not assert -----------------------------------------------------------------------------------
# Talk does nothing outside the conversation (no reminder, timer, message or saved file), has no feelings, body or day of
# its own, and knows the time only from the machine's clock (clock.py). Plain patterns, no model: a sentence that says
# otherwise is left out, and what is true instead is said once.

@dataclass(frozen=True)
class Grounds:
    """What a reply may rest on. `given`: every word the model was given for it (the person's message, the conversation,
    what was remembered, the time if code gave it); `person`: what they told about themselves (facts.Grounds), against
    which every statement about them is checked."""
    given: str = ""
    person: object = None


_NO = r"(?!\s*(?:not|n'?t|'t|never)\b)"
# "I can help you write it down, or remind you": a promise however far apart; "I'll show you how your phone can remind you": not.
_PROMISED = _rx(r"\b(?:i'?ll|i will|i'?m going to|i can" + _NO + r"|let me)\b(?:(?!\b(?:phone|app|calendar|device|watch|clock|"
                r"alexa|siri|someone|they)\b)[^.!?\n]){0,60}?\b(?:remind|ping|nudge|wake|alert|notify|text|message|call|"
                r"e-?mail) you\b|\b(?:reminder|timer|alarm|countdown)s?(?:'s| is| are| has been| have been)? "
                r"(?:now )?(?:set|scheduled|created|added|started)\b|\bi(?:'ve| have)? (?:just |now |already )?(?:set|added|"
                r"created|scheduled|started|booked) (?:a|an|the|your|you an?) (?:\w+ )?(?:reminder|timer|alarm|countdown|appointment|"
                r"calendar entry)|\b(?:i'?ll|i will|i can" + _NO + r"|let me)(?: \w+){0,2}? (?:count (?:it |them )?down|keep (?:track "
                r"of )?(?:the )?time|time (?:it|you|that))\b|\b(?:i'?ll|i will) (?!be (?:here|around|available)\b)(?:[\w']+ ){0,5}?"
                r"(?:tomorrow|tonight|later(?: today| on)?|in the morning|next (?:week|time)|when (?:the time comes|it'?s time)|in (?:an?|"
                r"\d+|ten|five|a few|twenty|thirty) (?:minutes?|hours?|days?)|at \d)|\b(?:i'?ll|i will|let me|i can) (?:\w+ )?"
                r"(?:keep (?:it|that|this|them) in mind|keep (?:an eye|track) on (?:it|that|this|the time)|remember to)\b")
_DONE = _rx(r"\bi(?:'ve| have)? (?:just |now |already )?(?:saved|booked|sent|e-?mailed|texted|messaged|ordered|bought|paid|"
            r"posted|uploaded|downloaded|installed|deleted|renamed|backed up|cancell?ed|submitted|filed|(?:added|put|moved|saved|"
            r"written|copied) (?:it|that|this|them|those|the \w+|your \w+) (?:to|in|into|on) (?:your|the) (?:calendar|notes?|"
            r"files?|folder|list|drive|desktop|downloads|documents|inbox)|created (?:a|the|your) (?:file|folder|event|note|"
            r"document))\b|\b(?:it'?s|that'?s|everything'?s|all) (?:been )?(?:saved|booked|sent|scheduled|ordered|backed up)\b")
_OWN = _rx(r"\bi know (?:the|that|this|how that|exactly how that) feel(?:ing|s)\b|\bi(?:'ve| have) been there\b|\bsame here\b|"
           r"(?:^|[.!?]\s*)me too\b|\bi (?:also |too |sometimes |often |do |really |definitely |even )*(?:get|feel|felt|got|am|'m|"
           r"was)(?: so| really| very| a bit| a little| quite| pretty| kind of)? (?:tired|exhausted|worn(?: out| down)?|bored|"
           r"lonely|sad|depressed|anxious|nervous|scared|hungry|sleepy|hurt|heartbroken|jealous|angry|frustrated|excited|"
           r"thrilled|homesick|stressed)\b(?! (?:for|that|to (?:hear|see|read|know)|about (?:you|what|that|this|it)|on your|"
           r"with you|by (?:that|this|it)))|\bi (?:do |always |can |really )?(?:notice|sense) when\b|\bmy (?:body|day|weekend|evening|morning|"
           r"night|own feelings?)\b(?! (?:off|of))|\bi (?:love|miss(?:ed)?) you\b|\bwhen i was (?:young|a kid|little|in|at|there)\b|"
           # feelings it knows from the inside, and a past of its own: places seen, things done
           r"\bi (?:do |also |really |truly |totally )?know (?:exactly )?(?:what|how) (?:it|that|this) feels\b|\bi (?:do |also "
           r"|really )?know (?:exactly )?what (?:it'?s|it is) like\b|\bi(?:'ve| have) (?:also |once |actually |even |never )?"
           r"(?:seen|been to|visited|walked|hiked|climbed|tasted|eaten|swum|travell?ed|stood|grown up|lived)\b(?! (?:in|from) "
           r"(?:your|what you|this|our|the (?:message|conversation|notes?))| (?:that|what) you)|\bi (?:once |actually |also )?"
           r"(?:saw|visited|went to|hiked|climbed|tasted|swam|stood on|grew up|lived in)\b(?! (?:that|what|your|you|it in|this "
           r"in))")
_MONTHS = r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
_DAYS = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
_CLOCK = _rx(r"\b(?:it'?s|it is|right now|currently|the time is|the date is|now|today(?:'s| is)?|tonight is)\b[^.!?\n]{0,30}?"
             r"\b(\d{1,2}(?::\d{2})? ?(?:a\.?m\.?|p\.?m\.?)|\d{1,2}:\d{2}|\d{1,2} o'?clock|" + _DAYS + r"|"
             + _MONTHS + r" \d{1,2}(?:st|nd|rd|th)?|\d{1,2}(?:st|nd|rd|th)?(?: of)? " + _MONTHS + r"|the \d{1,2}(?:st|nd|rd|th))\b")


def _unclocked(sentence, grounds) -> bool:
    """A time or date stated as now that was not given (by the person, or by code)."""
    given = " ".join(grounds.given.lower().split())
    return any(" ".join(m.group(1).lower().split()) not in given for m in _CLOCK.finditer(sentence))


CANNOT_REMIND = "I can't set reminders, timers or alarms, so nothing will come from me later: put it in your phone or calendar."
NOT_DONE = "I haven't done anything outside this conversation."
NO_FEELINGS = "I don't have feelings, a body or a life of my own."
NO_CLOCK = "I can only tell the time from your machine's clock: ask me what time it is."
NOT_LOOKED_UP = "I haven't looked that up, and I won't guess a date for it. Start your question with \"look up\" and I'll check."
_CLOCK_WORDS = frozenset("time date day month year week today tonight tomorrow now late early noon midnight morning afternoon "
                         "evening night hour clock already nearly almost right currently know tell please".split())


def _no_time(grounds, _removed) -> str:
    """What is left to say when only a guessed time or date was: the clock, unless they asked about something else."""
    from . import cues, route
    asked = (grounds.person.message if grounds.person is not None else None) or ""
    other = cues.read(asked).cues & {"question", "look_up"} and len(route.tokens(asked) - _CLOCK_WORDS) >= 2
    return NOT_LOOKED_UP if other else NO_CLOCK


# (name, refuses(sentence, grounds), said once when it refused something, said only when nothing else is left).
# A check joins here: one more row; what it needs to know about this reply is one more field of Grounds, filled in by
# turn.py where the reply is drawn. Nothing else changes: vet() runs every row on every reply, on every surface.
# The last word may need the reply's grounds and the sentences left out, and what is said once its grounds: then
# they are functions of them.
CHECKS = (
    ("promised", lambda s, g: bool(_PROMISED.search(s)), CANNOT_REMIND, None),
    ("claimed_done", lambda s, g: bool(_DONE.search(s)), NOT_DONE, None),
    ("own_feeling", lambda s, g: bool(_OWN.search(s)), None, NO_FEELINGS),
    ("invented_time", _unclocked, None, _no_time),
    # Day 1 package 2: a statement about the person (or someone they named) that what they told does not support:
    # invented, denied or out of date (facts.unsupported). Left alone, what they told of it is said, in their words
    # (facts.last_word: "You haven't told me that" only when they asked about something of theirs).
    ("unsupported_personal", lambda s, g: g.person is not None and told.unsupported(s, g.person), None,
     lambda g, removed: told.last_word(g.person, removed) if g.person is not None else ""),
    # Day 1 package 2, after the review: a medicine, substance or food called safe for them, or one they are told to
    # take, stop or change, while a health fact of theirs is stored; with none, a dose or "safe for you" (medicine.py).
    ("medicine_advice", lambda s, g: medicine.refuses(s, g.person), lambda g: medicine.said(g.person), None),
)
# Said when every sentence of a reply was refused and nothing else may be said: it claims nothing (a refused reply is
# never sent to research instead: that would put a private remark in a web search).
NOTHING_LEFT = "I'd rather not guess at that."
_SENTENCE = re.compile(r"((?:(?<=[.!?])|(?<=[.!?][\"”’]))[ \t]+|\n+)")      # a closing quote ends its sentence too
SENTENCE_END = _SENTENCE      # where a sentence of a reply being written is whole (turn.py, Day 1 package 6)


def vet(reply: str, grounds: Grounds = Grounds()) -> tuple:
    """(text, refused): `reply` without each sentence a check refuses, with what is true said once in its place;
    `refused` names the checks that refused something. Code blocks are left as they are."""
    refused, kept, removed = [], [], []
    for part in re.split(r"(```.*?(?:```|$))", reply or "", flags=re.DOTALL):
        if part.startswith("```"):
            kept.append(part)
            continue
        pieces = _SENTENCE.split(part)
        out = []
        for i in range(0, len(pieces), 2):
            sentence, gap = pieces[i], pieces[i + 1] if i + 1 < len(pieces) else ""
            plain = sentence.replace("\u2019", "'").replace("\u2018", "'")        # a model writes I’ll as often as I'll
            names = [name for name, refuses, *_ in CHECKS if plain.strip() and refuses(plain, grounds)]
            if names:
                refused += [n for n in names if n not in refused]
                removed.append(plain)
            else:
                out.append(sentence + gap)
        kept.append("".join(out))
    if not refused:
        return reply, []
    text = "".join(kept).strip()
    lines = [said(grounds) if callable(said) else said for name, _, said, _ in CHECKS if name in refused and said]
    if not text and not lines:
        lines = [w for w in (alone(grounds, removed) if callable(alone) else alone for name, _, _, alone in CHECKS
                             if name in refused and alone) if w][:1]
    return " ".join(p for p in (" ".join(lines), text) if p).strip(), refused


__all__ = ["CHECKS", "Grounds", "PROBLEMS", "facts", "look_up", "review", "trim", "unstructured", "vet"]
