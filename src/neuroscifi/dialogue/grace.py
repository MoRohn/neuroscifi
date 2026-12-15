"""The last look before a reply is said: plain checks, no model, for the habits a language model falls back into.

review(reply, ...) -> (text, problems). What can simply be left out (a praising opener, a closing offer) is trimmed
here; `problems` are what trimming cannot mend, as fixed words, and make turn.py draw the reply again. A check never
changes what a reply asserts."""
from __future__ import annotations

import re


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
_HELP = _rx(r"\b(?:emergency|crisis|999|911|988|112|samaritans|hotline|helpline|lifeline)\b")
LOOK = re.compile(r"\n?\s*\[\[\s*look[ -]?up:\s*(.{3,1500}?)\s*\]\]\s*", re.IGNORECASE | re.DOTALL)
SAFETY_LINE = ("If you might act on this, please contact your local emergency number or a crisis line now, or get someone near you "
               "to stay with you.")
PROBLEMS = ("invented_feeling", "invented_recall", "claimed_look_up", "boilerplate", "profound", "apologising", "structure", "too_long",
            "conceded", "borrowed", "repeated")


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


__all__ = ["PROBLEMS", "facts", "look_up", "review", "trim", "unstructured"]
