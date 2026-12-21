"""What a person told about themselves and the people in their life, kept as they said it (migration 40).

read(text) -> [Told]   the statements in one message of the person's own, by plain patterns, no model. Only what was
                       stated: a doubt stays a doubt ("I think", "might"); a question, a hypothetical, a wish, a joke, a
                       quote or a role play gives nothing. Whom it is about is kept apart: "my daughter is allergic to
                       nuts" is about "my daughter", never about the person.
remember(db, ...)      keeps what one message stated (turn.py calls it with the exchange it came from). A correction
                       replaces the current value, which stays only as history (state 'replaced').
known(db, person)      the current facts, and those replaced, for talk (block) and for the check before a reply leaves.
asked(text)            what a question about the person or someone they named asks for, so that "nothing found" can be
                       said instead of a guess.
recall_replies(rows, direct)
                       the complete replies supported for a standalone recall request, or () for ordinary conversation.
unsupported(sentence, grounds)
                       whether one sentence of a reply states something about the person (or someone they named) that
                       neither what they told nor this conversation supports: invented, denied or out of date. It is
                       one of the checks every reply passes before it leaves (grace.CHECKS, "unsupported_personal").

Only the person's own words are a source: never Neuro's reply, a web page, a file or a tool's output. Every read takes
the person, so nothing crosses between the owner and a Pocket family, or between families.

A fact goes with the exchange it came from (whatever removes that: ON DELETE CASCADE), with a forget that names its
value, and never comes back with a restored or rewritten archive (`replay`). It joins the one forget as a holder
(instance/forgetting.py)."""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
import secrets

from ..instance import forgetting
from . import cues

MAX_SHOWN, MAX_REPLACED = 40, 6

# ---- the reading ---------------------------------------------------------------------------------------------------

_REL = (r"(?:(?:little|big|older|younger|elder|eldest|youngest|oldest|baby|twin|best|step|half|late|ex|new|old) )?"
        r"(?:mother|mum|mom|mam|father|dad|parents?|sisters?|brothers?|siblings?|daughters?|sons?|kids?|children|child|baby|"
        r"wife|husband|partner|spouse|fianc[eé]e?|boyfriend|girlfriend|friends?|boss|manager|colleague|flatmate|roommate|"
        r"housemate|neighbou?r|grandmother|grandma|gran|nan|granny|grandfather|grandpa|granddad|grandad|grandparents|"
        r"grandson|granddaughter|grandchildren|aunt|auntie|uncle|cousin|niece|nephew|godson|goddaughter|"
        r"stepmother|stepfather|stepmum|stepdad|in-laws|mother-in-law|father-in-law|dog|cat|puppy|kitten|pet|"
        r"horse|rabbit|parrot|hamster|tortoise|doctor|gp|therapist|dentist|teacher)")
_PRONOUNS = frozenset("i me my he she they them it we you who what that this there here everyone everybody someone "
                      "somebody nobody people one".split())
# Capitalised words that are not a name at the start of a clause.
_NOT_NAMES = frozenset("""i the my it this that he she they we you there here actually no yes well so and but or also
today yesterday tomorrow tonight now then everyone everybody nobody someone somebody neuro hi hello hey okay ok oh
sorry thanks please just maybe sure fine good great not still back done tired happy sad busy home ready alright
right wrong sick ill new old free off away out late early glad afraid single married don't doesn't didn't can't
won't isn't aren't wasn't weren't never do does did let""".split())
_NAME = r"(?-i:[A-Z][\w'’-]{1,24}(?: [A-Z][\w'’-]{1,24})?)"        # capitals even in a pattern that ignores case
# A name has a capital even where a pattern ignores case: "my daughter doesn't have asthma" names no one "doesn't".
_SUBJ = rf"(?P<subj>\bi\b|\bmy {_REL}(?: (?P<named>(?-i:[A-Z][a-z][\w'-]{{1,24}})))?|\b(?-i:[A-Z][a-z][\w'-]{{1,24}}))"
_POSS = rf"(?P<poss>\bmy|\bmy {_REL}'s|\b(?-i:[A-Z][a-z][\w'-]{{1,24}})'s)"
_BE = (r"(?:'m|'s|'re| am| is| are|'ve been|'s been| have been| has been|'ve always been| have always been| has always been)"
       r"(?: (?:also|still|really|very|quite|severely|seriously|badly|mildly|slightly|definitely|actually|now|just|always))*")
_MAYBE = r" (?:might|may|could|must) be"
_VAL = (r"(?P<val>[^,.;:!?()\n]{1,60}?)(?=\s+(?:and|but) (?:my|i|i'm|he|she|they|we|his|her|our|their)\b|"
        r"\s+(?:because|so|while|whereas|since|though|although)\b|\s*[,.;:!?()\n]|\s*$)")
_CONDITIONS = (r"(?:type [12] diabetes|diabetes|asthma|epilepsy|co?eliac(?: disease)?|celiac(?: disease)?|adhd|autism|dyslexia|"
               r"migraines?|high blood pressure|low blood pressure|hypertension|arthritis|crohn'?s(?: disease)?|ibs|copd|anxiety|"
               r"depression|ptsd|ocd|bipolar(?: disorder)?|a heart condition|heart disease|a pacemaker|cancer|eczema|psoriasis|"
               r"lupus|multiple sclerosis|ms|sleep apn(?:o)?ea|insomnia|tinnitus|hay ?fever|gout|anaemia|anemia|"
               r"a bad back|long covid|dementia|parkinson'?s|alzheimer'?s|a peanut allergy|a nut allergy)")
_STATES = r"(?P<val>diabetic|asthmatic|epileptic|co?eliac|celiac|autistic|dyslexic|pregnant|deaf|blind|colou?r-?blind)"
_DIETS = r"(?P<val>vegetarian|vegan|pescatarian|pescetarian|halal|kosher|teetotal|tee-total|gluten-free|dairy-free)"
# "I'm a nurse": an occupation by name, or a word ending as one does (-ist, -ian, -eer). "I'm a terrible cook", "a good
# listener", "a fighter" say what someone is like, not their job (_TRAITS, and not in the list).
_ROLE = (r"(?P<val>(?:[a-z-]+ ){0,2}(?:[a-z]+(?:ist|ian|eer)|nurse|doctor|chef|pilot|vet|student|surgeon|lawyer|cook|clerk|"
         r"medic|paramedic|midwife|carer|cleaner|barista|plumber|electrician|scientist|nanny|soldier|firefighter|"
         r"police officer|dentist|retiree|pensioner|teacher|lecturer|professor|driver|writer|author|editor|designer|"
         r"developer|programmer|accountant|manager|farmer|builder|carpenter|painter|baker|butcher|waiter|waitress|"
         r"bartender|cashier|receptionist|secretary|administrator|consultant|analyst|researcher|translator|"
         r"photographer|actor|actress|dancer|singer|counsellor|counselor|psychologist|psychiatrist|optician|physio|"
         r"mechanic|gardener|caretaker|janitor|postman|postwoman|courier|technician|welder|tailor|hairdresser|barber|"
         r"lifeguard|coach|trainer|tutor|priest|vicar|rabbi|imam|judge|officer|sailor|fisherman|miner|surveyor|"
         r"solicitor|barrister|banker|broker|social worker|care worker|support worker|teaching assistant|"
         r"childminder|housewife|homemaker|freelancer|civil servant))")
_NOT_ROLES = frozenset("vegetarian vegan pescatarian christian believer winner loser mess disaster nightmare beginner "
                       "introvert extrovert person fan lover worrier overthinker morning person night owl optimist "
                       "pessimist realist idealist perfectionist guardian comedian".split())
_TRAITS = frozenset("good great bad terrible awful wonderful amazing brilliant lousy poor decent natural born careful "
                    "caring kind loving patient proud real total true big huge massive fast slow keen avid serious "
                    "hopeless useless lucky lovely strong tough messy picky fussy nervous anxious excellent fantastic "
                    "fine nice sweet devoted loyal perfect awesome horrible dreadful rubbish crap shit decent proper "
                    "secret frustrated failed wannabe aspiring amateur closet weekend part-time-ish".split())
_DRUG_END = re.compile(r"(?:ol|in|ine|ide|pril|sartan|statin|azole|cillin|mab|one|ate|ium|xin|pam|lam|tide|fen|mide|"
                       r"cycline|mycin|vir|parin|amine|oxetine|afil|zepam|profen)$")
_ANIMALS = r"(?:dogs?|cats?|puppy|puppies|kittens?|rabbits?|birds?|parrots?|horses?|fish|hamsters?|guinea pigs?|tortoises?|snakes?)"
_PEOPLE = r"(?:kids|children|a child|a daughter|daughters|a son|sons|a sister|sisters|a brother|brothers|grandchildren|twins)"
_COUNT = r"(?:an?|one|two|three|four|five|six|seven|eight|\d+)"

# (key, pattern, how): how is "+" (a value), "-" (a negation of a value), "name" (a relation's name).
_PATTERNS = [
    ("allergy", rf"{_SUBJ}(?P<be>{_BE}|{_MAYBE})(?P<neg> not| no longer| never been| not actually)? (?:\w+ )?(?:allergic|allergy) to {_VAL}", "+"),
    ("allergy", rf"{_SUBJ} (?:have|has|'ve got|have got|has got) (?:an?|a severe|a mild|a bad|a serious) {_VAL} allergy\b", "+"),
    ("allergy", rf"{_SUBJ} (?:don't|doesn't|do not|does not) have any (?:{_VAL} )?allerg(?:y|ies)\b", "nothing"),
    ("allergy", rf"{_SUBJ} (?:have|has|'ve got|have got|has got) no (?:known )?allerg(?:y|ies)\b", "nothing"),
    ("allergy", rf"{_POSS} (?:only )?allerg(?:y|ies) (?:is|are) (?:to )?{_VAL}", "+"),
    # "it's not penicillin, it's amoxicillin I'm allergic to": the value named first, the old one after "not"
    ("allergy", rf"\bit'?s (?:actually )?(?:not (?P<old>[a-z][\w-]{{1,30}}),? (?:it'?s |but )?)?(?P<val>[a-z][\w-]{{1,30}}) "
                rf"(?:that )?{_SUBJ}(?:'m| am| is| are) (?:\w+ )?allergic to\b", "+"),
    ("intolerance", rf"{_SUBJ}(?P<be>{_BE}|{_MAYBE})(?P<neg> not)? (?:intolerant (?:to|of)|sensitive to) {_VAL}", "+"),
    ("intolerance", rf"{_SUBJ}(?P<be>{_BE}|{_MAYBE})(?P<neg> not)? (?P<val>lactose|gluten|fructose|histamine|caffeine) intolerant\b", "+"),
    ("home", rf"{_SUBJ}(?:{_BE} (?:now |currently )?living| (?:now |currently |still )?lives?| (?:'ve |have |has )?(?:just |recently |now )?moved) (?:in|to) {_VAL}", "+"),
    ("home", rf"{_SUBJ} (?:don't|doesn't|do not|does not|no longer) live in {_VAL}", "-"),
    ("from", rf"{_SUBJ}(?:'m| am| is|'s) (?:originally )?from {_VAL}", "+"),
    ("job", rf"{_SUBJ} (?:work|works|'m working|am working|is working) as (?:an? )?{_VAL}", "+"),
    ("job", rf"{_SUBJ}(?:'m| am| is|'s)(?: now)? an? {_ROLE}\b", "+"),
    ("job", rf"{_POSS} job is (?:an? |being an? )?{_VAL}", "+"),
    ("teaches", rf"{_SUBJ} (?:teach|teaches) {_VAL}", "+"),
    ("workplace", rf"{_SUBJ} (?:work|works) (?:at|for) {_VAL}", "+"),
    ("age", rf"{_SUBJ}(?:'m| am| is|'s) (?P<val>\d{{1,3}})(?: years? old)?(?=\s*(?:$|[,.;!]| and\b| now\b| this\b| actually\b| or\b))", "+"),
    ("birthday", rf"{_POSS} birthday(?:'s| is) (?:on )?{_VAL}", "+"),
    ("name", rf"{_POSS} name(?:'s| is) (?P<val>{_NAME})", "+"),
    ("name", rf"{_SUBJ}(?:'s| is| am|'m) (?:called|named) (?P<val>{_NAME})", "+"),
    ("diet", rf"{_SUBJ}(?P<be>{_BE}|{_MAYBE})(?P<neg> not| no longer)?(?: an?)? {_DIETS}\b", "+"),
    ("does not eat", rf"{_SUBJ} (?:don't|doesn't|do not|does not|never|can't|cannot) eat {_VAL}", "+"),
    ("condition", rf"{_SUBJ} (?:have|has|'ve got|have got|has got|suffer from|suffers from|live with|lives with|"
                  rf"(?:was|were|'ve been|has been|have been|got) diagnosed with) (?P<val>{_CONDITIONS})\b", "+"),
    ("condition", rf"{_SUBJ} (?:was|were|'ve been|has been|have been|got) diagnosed with {_VAL}", "+"),
    ("condition", rf"{_SUBJ}(?P<be>{_BE}|{_MAYBE})(?P<neg> not)? {_STATES}\b", "+"),
    ("medication", rf"{_SUBJ}(?:'m| am| is)? (?:take|takes|taking|on) (?P<val>[a-z][a-z-]{{2,24}}(?: \d+ ?mg)?)"
                   r"(?= for\b| every\b| each\b| daily\b| twice\b| once\b| \d| at night| in the morning|\s*$|[,.;])", "drug"),
    ("has", rf"{_SUBJ} (?:have|has|'ve got|have got|has got) (?P<val>{_COUNT} (?:{_ANIMALS}|{_PEOPLE}))\b", "+"),
    ("has", rf"{_SUBJ}(?: (?:don't|doesn't|do not|does not) have|(?:'ve| have| has)? never (?:had|owned)) (?:an?|any) (?P<val>{_ANIMALS}|kids|children)\b", "-"),
    ("name", rf"\b(?:an?|my|our) (?P<rel>{_REL}) (?:called|named) (?P<val>{_NAME})", "pet"),
    ("goes to bed", rf"{_SUBJ} (?:usually |normally |always )?(?:go|goes) to bed {_VAL}", "+"),
    ("sleeps", rf"{_SUBJ} (?:usually |normally |always )?(?:sleep|sleeps) (?P<val>during the day|in the day(?:time)?|by day|"
               r"at night|nights|days|in the mornings?|in the afternoons?|until [^,.;!?]{1,20}|from [^,.;!?]{1,30})", "+"),
    ("works", rf"{_SUBJ} (?:usually |normally |always )?(?:work|works) (?P<val>nights|night shifts?|days|day shifts?|"
              r"from home|remotely|weekends|part[- ]time|full[- ]time|early shifts?|late shifts?)\b", "+"),
    ("favourite", rf"{_POSS} (?:fav(?:ou?rite)?|favou?rite) (?P<fav>[a-z][a-z ]{{1,24}}?)(?:'s| is| are| has always been) {_VAL}", "+"),
    ("likes", rf"{_SUBJ} (?:really |absolutely |totally )?(?:love|loves|like|likes|adore|adores|enjoy|enjoys) {_VAL}", "+"),
    ("dislikes", rf"{_SUBJ} (?:really |absolutely |totally )?(?:hate|hates|can't stand|cannot stand|don't like|doesn't like|"
                 rf"do not like|does not like|dislike|dislikes|detest|detests) {_VAL}", "+"),
]
_COMPILED = [(k, re.compile(p, re.IGNORECASE), how) for k, p, how in _PATTERNS]
# A name said right after a relation ("my sister Mira") is that relation's name.
_NAMED = re.compile(rf"\bmy (?P<rel>{_REL}),? (?P<val>[A-Z][a-z][\w'-]{{1,24}})\b(?!'s)", re.IGNORECASE)
_I_AM = re.compile(r"(?:^|[,;]\s*|\b(?:hi|hello|hey)\W+)i(?:'m| am) (?P<val>[A-Z][a-z]{1,24})(?=\s*(?:[,.!;]|$|\band\b|\bfrom\b|\bhere\b))",
                   re.IGNORECASE)
SINGLE = frozenset({"name", "home", "from", "job", "teaches", "workplace", "age", "birthday", "diet", "goes to bed", "sleeps",
                    "works"})
_NOTHING = re.compile(r"^(?:anything|anything at all|any(?:thing)? (?:food|foods|medicine|medicines|drugs?)|nothing|none)$", re.I)

_SKIP_MESSAGE = re.compile(r"\b(?:let'?s (?:play|pretend|imagine|say)|role-?play|pretend (?:you|i|to|that|we)|you are an? \w+ and i|"
                           r"in (?:this|the|my|a) (?:story|game|novel|scene|script|play)|role[- ]?play|(?:just )?(?:kidding|joking)|\bjk\b|j/k|"
                           r"\blol\b|\blmao\b|\brofl\b|\bha(?:ha)+\b|\bhehe\b|😂|🤣|😜|😉|as a joke|write (?:me )?an? (?:story|poem|"
                           r"song|dialogue|scene|letter|email|message|post|speech))", re.IGNORECASE)
# "My husband thinks I'm allergic to latex": what someone else believes of them is not their own statement.
_THEIR_VIEW = re.compile(r"\b(?!i\b)\w+ (?:thinks?|believes?|reckons?|assumes?|assumed|claims?|claimed|insists?|insisted|"
                         r"suspects?|suspected|thought|is convinced|keeps? saying|keeps? telling (?:me|people)) (?:that )?"
                         r"(?:i\b|i'm\b|i've\b|my\b)", re.IGNORECASE)
# "Sorry, I meant amoxicillin": the value said last is replaced, also where a key holds several ("also" adds one).
_MEANT = re.compile(r"\b(?:i meant|i mean|sorry,? (?:wrong|typo)|correction|i misspoke|i got (?:that|it) wrong|my mistake|"
                    r"scratch that)\b", re.IGNORECASE)
_SKIP_SENTENCE = re.compile(r"\b(?:if|imagine|imagining|suppose|supposing|pretend|pretending|what if|hypothetically|"
                            r"i wish|wish i|i'?d (?:love|like|want|hate) to|i would|would be|i'?d be|could be|when i was|"
                            r"used to|in my dreams?|i dreamt|i dreamed|unless|whether|in case|say i|for example|"
                            r"for instance|such as|like if|someone who)\b", re.IGNORECASE)
_DOUBT = re.compile(r"\b(?:i think|i believe|i guess|i suppose|i reckon|i suspect|i feel like|probably|maybe|perhaps|"
                    r"possibly|might|may be|i'?m not (?:sure|certain)|not sure|apparently|could be|kind of|sort of|"
                    r"or something|i'?m pretty sure)\b", re.IGNORECASE)
_QUOTED = re.compile(r"\"[^\"]*\"|“[^”]*”|‘[^’]*’|(?<!\w)'[^'\n]{3,}'(?!\w)|\b(?:said|says|wrote|writes|asked|asks|goes|"
                     r"texted|posted|tweeted|yelled|shouted)\s*[:,]\s*.*$", re.IGNORECASE)
_REPLACED = re.compile(r"^\s*(?:,\s*)?(?:(?:and )?not|rather than|instead of|no longer)\s+(?P<old>[^,.;!?]{1,40})", re.I)
_CUT = re.compile(r"\s+(?:and (?:i|he|she|they|we|my|it|so|that)\b|but|because|so|since|which|who|when|while|though|"
                  r"although|whereas|until|unless|if|after|before|as well as|rather than|instead of|not|anymore|"
                  r"any more|these days|now|nowadays|too|as well|though|actually|at the moment|at all|again|last \w+|"
                  r"this (?:year|month|week|spring|summer|autumn|winter)|next \w+|(?:a|\d+|a few|two|three) \w+ ago|"
                  r"in \d{4}|recently|yesterday|today)\b.*$",
                  re.IGNORECASE)
_LEAD_WORDS = re.compile(r"^(?:a|an|the|some|really|very|quite|so|just|also|still|now|actually)\s+", re.IGNORECASE)
# "I'm allergic to penicillin, is that common?": the statement before the question is kept.
_TAG_QUESTION = re.compile(r",\s*(?=(?:is|isn't|are|aren't|do|does|can|could|should|would|will|what|how|why|when|where|which|"
                           r"who|any|right|ok|okay)\b)", re.IGNORECASE)
_ASKING = re.compile(r"^\W*(?:who|whom|whose|when|where|which|what|why|how|is|are|am|was|were|does|did|do|has|have|had|can|"
                     r"could|should|would|will)\b", re.IGNORECASE)
_SENTENCES = re.compile(r"(?<=[.!?;])\s+|\n+")
_BAD_VALUE = re.compile(r"^(?:it|that|this|these|those|them|him|her|you|your|me|my|when|how|what|where|why|who|whether|"
                        r"being|having|getting|doing|to|the way|there|here|one|ones|lots|things?|stuff|everything|"
                        r"something|someone|anyone|everyone|nobody|no one|people|talking|chatting|you guys)\b", re.I)


@dataclass(frozen=True)
class Told:
    about: str           # "me", "my sister", or a name
    key: str             # "allergy", "name", "favourite colour", ...
    value: str           # as said, or "nothing" / "not <value>"
    doubt: bool
    said: str            # the person's sentence (at most 300 characters)
    replaces: tuple = ()  # values it says are no longer so ("amoxicillin, not penicillin")
    corrects: bool = False  # "I meant ...": it replaces the value said last of its kind


def _about(text, m, names) -> str | None:
    """Whom a match is about: "me", "my <relation>", a name the person gave, or None (a pronoun: unknown whom)."""
    groups = m.groupdict()
    if groups.get("rel"):
        return "my " + " ".join(groups["rel"].lower().split())
    who = groups.get("subj") or groups.get("poss")
    if who is None:
        return "me"
    raw = text[m.start("subj" if groups.get("subj") else "poss"):m.end("subj" if groups.get("subj") else "poss")]
    low = " ".join(who.lower().split())
    if low.endswith("'s"):
        low, raw = low[:-2], raw[:-2]
    if low in ("i", "my"):
        return "me"
    if low.startswith("my "):
        named = groups.get("named")
        rel = low[3:]
        if named:
            rel = rel[: -len(named)].strip()
        return "my " + rel
    if low in _PRONOUNS or low in _NOT_NAMES or not raw[:1].isupper():
        return None
    return names.get(low, raw)          # None: two people they named have this name, and which is not said


def _learn(names, name, about) -> None:
    """`name` is that of `about`; a name two people have is no one's in particular (None)."""
    low = name.lower()
    names[low] = about if names.get(low, about) == about else None


def _named(rows) -> dict:
    """{lowercase name: whom (None: several)}: the names the person gave the people and animals in their life."""
    out = {}
    for r in rows:
        if r["key"] == "name" and r["about"] != "me" and r.get("state", "current") == "current":
            _learn(out, r["value"], r["about"])
    return out


_MOVE_TIME = (r"in (?:\d{4}|January|February|March|April|May|June|July|August|September|October|November|December)"
              r"|last \w+|yesterday|\w+ \w+ ago")


def _place(value):
    # A companion at move-in is not part of the place, nor evidence of a
    # present housemate. Also apply on recall for rows written before this fix.
    return re.split(rf"\s+(?:with|{_MOVE_TIME})\b", value, maxsplit=1, flags=re.I)[0]


def _clean(value, key) -> str | None:
    value = " ".join((value or "").replace("’", "'").split())
    if key in ("home", "from") and re.match(r"(?:a|an|the|my|our|his|her|their) (?![A-Z])", value):
        return None                      # "a small flat" is not where: a place is named
    value = _CUT.sub("", value).strip(" -'\"")
    if key in ("home", "from"):
        # A following observation ("and the buses are awful") is not part of the place.
        value = re.split(r"\s+and the (?=[a-z])", value, maxsplit=1)[0]
    if key == "home":
        value = _place(value)
    if key in ("teaches", "job", "workplace"):
        value = re.sub(r"\s+(?:in|at|for|with|from)\b.*$", "", value, flags=re.IGNORECASE)
    while True:
        cut = _LEAD_WORDS.sub("", value)
        if cut == value:
            break
        value = cut
    value = re.sub(r"\s+(?:now|too|then|please|though)$", "", value, flags=re.I).strip()
    if not value or len(value) > 60 or _BAD_VALUE.match(value) and not _NOTHING.match(value):
        return None
    if key in ("likes", "dislikes") and len(value.split()) > 5:
        return None
    return value


def _same_key(a, b):
    return a == b or {a, b} == {"favourite colour", "favourite color"}


def _single(key):
    # Each named favourite has its own slot. A title can contain "and".
    return key in SINGLE or key.startswith("favourite ")


def _values(value, key) -> list:
    """One value, or several for a list ("penicillin and nuts") where a key can hold several."""
    if _single(key):
        return [value]
    parts = [p.strip() for p in re.split(r",|\band\b|&|\bor\b", value) if p.strip()]
    return [p for p in (_clean(p, key) for p in parts) if p] or [value]


def _statements(text):
    """Candidate source sentences, including the assertion before a tag question."""
    text = text.replace("’", "'").replace("‘", "'")
    if _SKIP_MESSAGE.search(text):
        return
    for sentence in _SENTENCES.split(text):
        sentence = sentence.strip()
        if sentence.endswith("?"):
            head = _TAG_QUESTION.split(sentence, maxsplit=1)[0]
            sentence = "" if head == sentence or _ASKING.match(head) else head
        if not sentence or _SKIP_SENTENCE.search(sentence) or _THEIR_VIEW.search(sentence):
            continue
        yield sentence


def _said(sentence):
    return " ".join(sentence.split())[:300]


def read(text: str, names=None) -> list:
    """The statements about the person and the people they name in `text` (the person's own words only). `names`:
    {lowercase name: "my <relation>"} the person gave before, so "Mira lives in Leeds" is about "my sister"."""
    names = dict(names or {})
    out = []
    for sentence in _statements(text or ""):
        own = _QUOTED.sub(" ", sentence)
        corrects = bool(_MEANT.search(own))
        said = _said(sentence)
        doubt = bool(_DOUBT.search(own))
        for m in _NAMED.finditer(own):
            value = own[m.start("val"):m.end("val")]
            if value.lower() not in _NOT_NAMES and value[:1].isupper():
                rel = "my " + " ".join(m.group("rel").lower().split())
                _learn(names, value, rel)
                out.append(Told(rel, "name", value, doubt, said))
        m = _I_AM.search(own)
        if m and own[m.start("val")].isupper() and m.group("val").lower() not in _NOT_NAMES:
            out.append(Told("me", "name", m.group("val"), doubt, said))
        for key, rx, how in _COMPILED:
            for m in rx.finditer(own):
                about = _about(own, m, names)
                if about is None:
                    continue
                groups = m.groupdict()
                if groups.get("subj") and about != "me" and re.match(r"(?:'m| am)\b", own[m.end("subj"):].lstrip()[:3] or ""):
                    continue
                if about == "me" and groups.get("subj") and re.match(r"\s*(?:'s|is|'re|are)\b", own[m.end("subj"):]):
                    continue
                k = key
                if key == "favourite":
                    k = "favourite " + " ".join(groups["fav"].lower().split())
                raw = own[m.start("val"):m.end("val")] if groups.get("val") is not None else ""
                neg = bool(groups.get("neg")) or how == "-"
                if how == "nothing":
                    vals, neg = ["nothing"], False
                elif how == "drug":
                    v = _clean(raw, key)
                    if v is None or not (_DRUG_END.search(v.split()[0].lower()) or re.search(r"\bfor\b|\bmg\b", own[m.end("val"):][:12], re.I)):
                        continue
                    vals = [v]
                else:
                    v = _clean(raw, key)
                    if v is None:
                        continue
                    if key == "job" and (v.lower() in _NOT_ROLES or set(v.lower().split()) & _TRAITS):
                        continue
                    if key == "name" and not v[:1].isupper() and how != "+":
                        continue
                    vals = ["nothing"] if _NOTHING.match(v) else _values(v, k)
                if neg and vals == ["nothing"]:
                    vals, neg = ["nothing"], False
                elif neg:
                    vals = ["not " + v for v in vals]
                if how == "pet":
                    about = "my " + " ".join(groups["rel"].lower().split())
                    _learn(names, vals[0], about)
                if key == "name" and about != "me" and how == "+":
                    _learn(names, vals[0], about)
                old = _REPLACED.match(own[m.end("val"):]) if groups.get("val") is not None else None
                replaces = (_clean(old.group("old"), key),) if old and not neg else ()
                if groups.get("old") and not neg:
                    replaces += (_clean(groups["old"], key),)
                doubtful = doubt or bool(groups.get("be") and re.search(r"might|may|could|must", groups["be"] or ""))
                for v in vals:
                    out.append(Told(about, k, v, doubtful, said, tuple(r for r in replaces if r), corrects))
    seen, unique = set(), []
    for t in out:
        if (t.about, t.key, t.value.lower()) not in seen:
            seen.add((t.about, t.key, t.value.lower()))
            unique.append(t)
    return unique


# ---- the store -----------------------------------------------------------------------------------------------------

def _rows(db, sql, params=()) -> list:
    cur = db.execute(sql, params)
    names = [c[0] for c in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def known(db, person, *, replaced=True) -> list:
    """The person's facts, current first and newest first; with `replaced` the corrected ones too (as history)."""
    states = ("current", "replaced") if replaced else ("current",)
    rows = _rows(db, f"""SELECT f.*, t.said AS source_text FROM dialogue_facts f
                          JOIN dialogue_turns t ON t.id=f.turn_id AND t.person=f.person
                          WHERE f.person=? AND f.state IN ({','.join('?' * len(states))})
                          ORDER BY f.state='replaced', f.at DESC, f.rowid DESC""", (person, *states))
    trusted = []
    for row in rows:
        # Before attribution checks, another speaker's words could replace a real fact.
        # Check the source without rewriting history or reactivating an older value.
        source = row.pop("source_text").strip()
        own = cues.own_words(source)
        if own == source or any(row["said"] == _said(sentence) for sentence in _statements(own)):
            trusted.append(row)
    return trusted


def names(db, person) -> dict:
    """{lowercase name: whom (None: two people they named have it)}."""
    return _named(known(db, person, replaced=False))


def _same(a, b) -> bool:
    """One value said two ways ("nuts", "tree nuts"); never a value and its negation ("not penicillin")."""
    a, b = " ".join(a.lower().split()), " ".join(b.lower().split())
    if a.startswith("not ") != b.startswith("not "):
        return False
    return a == b or (len(a) > 3 and len(b) > 3 and (a in b or b in a))


def _same_value(key, a, b):
    # Partial matches help with allergens ("nuts", "tree nuts"), but York and
    # New York are different homes, even when one contains the other's name.
    if _single(key):
        return a.casefold() == b.casefold()
    return _same(a, b)


def _gone(current, t) -> list:
    """Which of `current` (the current facts of t's subject and key, newest first) the statement `t` ends."""
    if _single(t.key) or t.value == "nothing":
        return list(current)
    if t.value.startswith("not "):
        return [r for r in current if _same(r["value"], t.value[4:]) or _same(r["value"], t.value) or r["value"] == "nothing"]
    gone = [r for r in current if r["value"] == "nothing" or _same(r["value"], "not " + t.value)
            or _same(r["value"], t.value) or any(_same(r["value"], old) for old in t.replaces)]
    if t.corrects and current and current[0] not in gone:      # "I meant ...": the one said last
        gone.append(current[0])
    return gone


# Re-review H2: a message that corrects itself or an earlier fact. Some say plainly what is right ("it's not X, it's Y
# I'm allergic to", "I meant I'm allergic to Y", a new place to live); others leave it open ("I'm 41. No wait, 42.",
# "well, my son is, not me", "Correction: it's amoxicillin I react to"). Those are asked about, never guessed.
_REPAIR = re.compile(r"\b(?:correction|no wait|wait|scratch that|my mistake|i misspoke|not sure|i forget|or was it|or both)\b|"
                     r"\bnot (?:me|him|her|mine|any ?more)\b|(?:^|[.!?]\s+)(?:or|no)\b|\bno,?\s+(?:\d|that'?s|i'?m)|"
                     r"\bsorry,?\s+(?:not|no|\d)|\bi mean\b|\bwell,?\s+(?:my|not|i)\b", re.IGNORECASE)
_OPEN = re.compile(r"\b(?:i forget|not sure|or was it|or both|i think|maybe)\b|\bor\s+\w+\s*(?:\?|,|$|\bi\b)", re.IGNORECASE)
_AMEND = re.compile(r"(?:^|[.!?]\s+)actually\b|\bi meant\b", re.IGNORECASE)
ASK_AGAIN = "I want to keep this right: could you say it once more, in one sentence?"


def _touched(text, items, rows) -> list:
    """The stored facts an unsure correction speaks of: their value named, their subject and key restated, or (nothing
    read) their key's words."""
    low = " ".join(text.lower().replace("’", "'").split())
    pairs = {(t.about, t.key) for t in items}
    out = []
    for r in rows:
        value = re.sub(r"^not ", "", r["value"].lower())
        if value != "nothing" and re.search(rf"\b{re.escape(value)}\b", low) or (r["about"], r["key"]) in pairs or \
                not items and any(re.search(rf"\b{re.escape(c)}", low) for c in _KEY_WORDS.get(r["key"], tuple(r["key"].split()))):
            out.append(r)
    return out


def unsure(text, rows) -> bool:
    """Whether `text` corrects itself or a stored fact (`rows`: current) in a way the code cannot settle for certain."""
    text = cues.own_words(text).replace("’", "'")
    repair, amend = _REPAIR.search(text), _AMEND.search(text)
    if not (repair or amend):
        return False
    items = read(text, _named(rows))
    if not items:      # nothing read: it repairs a stored fact ("Correction, I stopped that one") or means another value
        hit, low = _touched(text, items, rows), text.lower()
        if not hit or not repair and not ("i meant" in low and any(
                re.search(rf"\b{re.escape(re.sub(r'^not ', '', r['value'].lower()))}\b", low) for r in hit)):
            return False
    if items and all(any(r["about"] == t.about and r["key"] == t.key and _same_value(t.key, r["value"], t.value) for r in rows)
                     for t in items):
        return False                                    # it says again what is stored ("No, I'm 41, as I said.")
    seen = {}
    for t in items:
        seen.setdefault((t.about, t.key), set()).add(t.value.lower())
    clashing = any(len(v) > 1 for (a, k), v in seen.items() if _single(k)) or \
        any(("not " + v) in vs for vs in seen.values() for v in vs)
    settled = items and not clashing and not _OPEN.search(text) and all(t.replaces or t.corrects or (not repair and _single(t.key)) for t in items)
    return not settled


def remember(db, person, turn_id, text, now, *, unsure=False) -> list:
    """Keep what `text` (the person's own message of exchange `turn_id`) states. Caller owns the transaction. Returns
    the ids added. `unsure` (unsure()): nothing of it is kept, and what it speaks of is kept as a doubt."""
    text = cues.own_words(text)
    if not text:
        return []
    if unsure:
        current = known(db, person, replaced=False)
        touched = _touched(text, read(text, _named(current)), current)
        db.executemany("UPDATE dialogue_facts SET doubt=1 WHERE id=?", [(r["id"],) for r in touched])
        return []
    added = []
    for t in read(text, names(db, person)):
        current = [r for r in known(db, person, replaced=False) if r["about"] == t.about and _same_key(r["key"], t.key)]
        if any(_same_value(t.key, r["value"], t.value) and not (r["doubt"] and not t.doubt) for r in current):
            continue                       # said again as it stands: the first telling stays the source
        if t.key == "has" and t.value.startswith("not "):     # "I've never had a dog": nor a dog's name
            noun = t.value[4:].rstrip("s")
            current += [r for r in known(db, person, replaced=False) if r["about"] in (f"my {noun}", f"my {noun}s")]
        gone = _gone(current, t) + [r for r in current if t.key == "has" and r["key"] != t.key]
        db.executemany("UPDATE dialogue_facts SET state='replaced', replaced_at=? WHERE id=?", [(now, r["id"]) for r in gone])
        fid = "df_" + secrets.token_hex(16)
        db.execute("INSERT INTO dialogue_facts(id,person,about,key,value,doubt,said,turn_id,at) VALUES(?,?,?,?,?,?,?,?,?)",
                   (fid, person, t.about[:80], t.key[:60], t.value[:200], int(t.doubt), t.said[:300], turn_id, now))
        added.append(fid)
    return added


def shown(rows) -> list:
    """The current facts for How we talk, newest first: {id, words, said}, in plain words ("Allergy: penicillin",
    "Your brother's home: Dunmore")."""
    out = []
    for r in rows:
        if r["state"] != "current":
            continue
        whose = "" if r["about"] == "me" else f"Your {r['about'][3:]}'s " if r["about"].startswith("my ") else f"{r['about']}'s "
        key = r["key"] if whose else r["key"][:1].upper() + r["key"][1:]
        out.append({"id": r["id"], "words": f"{whose}{key}: {r['value']}" + (" (not sure)" if r["doubt"] else ""),
                    "said": r["said"]})
    return out[:MAX_SHOWN]


def forget(db, person, fid, now) -> dict:
    """Forget one fact of `person`'s: it goes, is kept as forgotten (no restored archive brings it back) and the archives
    that hold it are rewritten (instance/forgetting.py settle). The exchange it was said in stays. Not theirs: NotFound."""
    from ..instance import store as instance_store
    from ..instance.errors import NotFound
    from . import store as dstore
    with instance_store.write(db):
        if not isinstance(fid, str) or db.execute("SELECT 1 FROM dialogue_facts WHERE id=? AND person=?",
                                                  (fid, person)).fetchone() is None:
            raise NotFound("no such fact")
        _remove(db, [fid], now)
        db.execute("INSERT OR IGNORE INTO dialogue_forgotten(id,at) VALUES(?,?)", (fid, now))
        dstore.logged(db, f"fact:{fid}", {"turns": 0, "evidence": 0, "held": 1}, now)
    return forgetting.settle(db, now)


def _when(at, now) -> str:
    days = int((now - at) // 86400)
    return "today" if days < 1 else "yesterday" if days == 1 else f"{days} days ago"


def _whom(about) -> str:
    return "them" if about == "me" else f"their {about[3:]}" if about.startswith("my ") else about


def block(rows, now, *, asking=None) -> str:
    """What talk is told of the person: their facts in their own words, the corrected values as no longer so, and how to
    use them. `asking`: what the message asks about them (asked()), to say plainly when nothing was told."""
    current = [r for r in rows if r["state"] == "current"][:MAX_SHOWN]
    old = [r for r in rows if r["state"] == "replaced"][:MAX_REPLACED]
    lines = []
    for r in current:
        value = r["value"] + (" (they were not sure)" if r["doubt"] else "")
        lines.append(f"- about {_whom(r['about'])}: {r['key']}: {value}. They said, {_when(r['at'], now)}: "
                     f"{json.dumps(r['said'], ensure_ascii=False)}")
    out = ["What they told you about themselves and people in their life, in their own words. This and this conversation are all "
           "you know of them: if they ask about something that is not here, say plainly that they have not told you; never "
           "guess it, deny it or add a detail to it. Keep apart whom each line is about. A doubt stays a doubt."]
    out.append("\n".join(lines) if lines else "- Nothing yet.")
    if old:
        out.append("No longer so (they corrected these; never give them as current):\n" + "\n".join(
            f"- about {_whom(r['about'])}: {r['key']} was {r['value']}" for r in old))
    if asking is not None:
        about, key = asking
        have = [r for r in current if _about_matches(r["about"], about) and (key is None or _key_matches(r["key"], key))]
        what = f"{_whom(about)}" if key is None else f"{key} of {_whom(about)}".replace("of them", "of theirs")
        if not have:
            out.append(f"They ask about the {what}. They have not told you anything about it: say so in one short sentence, "
                       "and do not guess.")
    return "\n\n".join(out)


def answer(rows, asking, now) -> str:
    """What they told, in their own words, about what `asking` (asked()) asks; "" when they told nothing of it."""
    if asking is None:
        return ""
    about, key = asking
    have = [r for r in rows if r["state"] == "current" and _about_matches(r["about"], about)
            and (key is None or _key_matches(r["key"], key))][:3]
    said = list(dict.fromkeys(r["said"] for r in have))
    return " ".join(f"You told me {_when(have[i]['at'], now)}: {json.dumps(s, ensure_ascii=False)}" for i, s in
                    enumerate(said)).replace("You told me today", "You told me earlier").strip()


def _about_matches(stored, asked) -> bool:
    if stored == asked:
        return True
    if stored.startswith("my ") and asked.startswith("my "):
        return stored.split()[-1].rstrip("s") == asked.split()[-1].rstrip("s")
    return False


def _key_matches(stored, asked) -> bool:
    return _same_key(stored, asked) or (asked == "allergy" and stored == "intolerance") or (asked == "pets" and stored in ("has", "name"))


# A name is capitalised whatever the rest's case (Day 1 package 6: "How old is the Great Pyramid?" read "the" as one)
_ASKED = [
    ("allergy", re.compile(rf"\b(?:am|is|are) (?P<subj>i|my {_REL}|(?-i:[A-Z][a-z]+)) (?:\w+ )?allergic\b|\b(?:what|which) "
                           rf"(?:am|is|are) (?P<subj2>i|my {_REL}|(?-i:[A-Z][a-z]+)) allergic\b|\b(?:what are|do you know|what'?s) "
                           rf"(?P<subj3>my|my {_REL}'s) allerg", re.I)),
    ("name", re.compile(rf"\bwhat(?:'s| is) (?P<subj3>my {_REL}'s|my) name\b|\bwhat(?:'s| is) (?P<subj>my {_REL}) called\b", re.I)),
    ("home", re.compile(rf"\bwhere (?:do|does) (?P<subj>i|my {_REL}|(?-i:[A-Z][a-z]+)) live\b", re.I)),
    ("job", re.compile(rf"\bwhat (?:do|does) (?P<subj>i|my {_REL}|(?-i:[A-Z][a-z]+)) do for (?:a living|work)\b|\bwhat(?:'s| is) "
                       rf"(?P<subj3>my|my {_REL}'s) job\b", re.I)),
    ("age", re.compile(rf"\bhow old (?:am|is) (?P<subj>i|my {_REL}|(?-i:[A-Z][a-z]+))\b", re.I)),
    ("birthday", re.compile(rf"\bwhen(?:'s| is) (?P<subj3>my|my {_REL}'s) birthday\b", re.I)),
    ("medication", re.compile(r"\bwhat (?:medication|medicine|meds|pills|tablets) (?:do|does) (?P<subj>i) take\b", re.I)),
    ("diet", re.compile(r"\b(?:am|is) (?P<subj>i) (?:a )?(?:vegetarian|vegan)\b|\bwhat (?:can't|can ?not) (?P<subj2>i) eat\b", re.I)),
    ("condition", re.compile(r"\bwhat (?:condition|conditions|illness|illnesses) do (?P<subj>i) have\b", re.I)),
    (None, re.compile(rf"\bwhat (?:did|have) (?:i|i've) (?:tell|told|say|said) (?:you )?about (?P<subj>me|myself|my {_REL})\b|"
                      rf"\bwhat do you (?:know|remember) about (?P<subj2>me|myself|my {_REL})\b", re.I)),
]


def asked(text, *, direct=False) -> tuple | None:
    """(about, key or None) when `text` asks what the person told about themselves or someone they named; else None."""
    text = (text or "").replace("’", "'")
    # Routing also recognises embedded questions. Only a standalone request can be
    # answered by a single stored value ("write a poem about where I live" cannot).
    if direct:
        text = " ".join(text.split()).rstrip("?.!")
        text = re.sub(r"^(?:please[ ,]+)?(?:(?:(?:can|could|would) you )?(?:remind me|tell me)|do you (?:still )?(?:know|remember))?[ ,]*",
                      "", text, flags=re.I)
        text = re.sub(r"[ ,]+(?:again|now|please|these days|right now)$", "", text, flags=re.I)
        if re.fullmatch(r"where i live|what (?:town|city) do i live in", text, re.I):
            return "me", "home"
        if re.fullmatch(r"where did i move(?: to)?", text, re.I):
            return "me", "destination"
        if re.fullmatch(r"when did i move(?: (?:here|there))?|how long have i (?:lived|been living) (?:here|there)", text, re.I):
            return "me", "move date"
        companion = re.fullmatch(rf"(?:who|(?:did|does) (?P<who>my {_REL}|[a-z]+)) (?P<verb>moves?|moved|lives?) with me", text, re.I)
        if companion:
            return (companion["who"] or "who").lower(), "co-move" if companion["verb"].lower().startswith("mov") else "household"
        if re.fullmatch(rf"(?:my|my {_REL}'s) (?:name|job|birthday|favou?rite \w+)", text, re.I):
            text = "what is " + text
    match = re.fullmatch if direct else re.search
    m = match(r"\bwhat(?:'s| is| are) (?P<poss>my|my " + _REL + r"'s) (?:fav(?:ou?rite)?|favou?rite) (?P<fav>[a-z][a-z ]{1,24}?)\W*$",
              text.strip(), re.I)
    if m:
        if direct and re.search(r"\b(?:and|or|but|why|how)\b", m.group("fav"), re.I):
            return None
        about = "me" if m.group("poss").lower() == "my" else "my " + m.group("poss")[3:-2].lower()
        return about, "favourite " + " ".join(m.group("fav").lower().split())
    for key, rx in _ASKED:
        m = rx.fullmatch(text) if direct else rx.search(text)
        if m is None:
            continue
        who = next((g for g in (m.groupdict().get(n) for n in ("subj", "subj2", "subj3")) if g), "me").lower()
        who = who[:-2] if who.endswith("'s") else who
        about = "me" if who in ("i", "me", "myself", "my") else " ".join(who.split()) if who.startswith("my ") else who
        return about, key
    return None


def _move_reply(current, about, key):
    # Only the original assertion can supply timing or companions. The
    # timestamp on a home row is the time of the message, never the move.
    home = next((r for r in current if r["about"] == "me" and r["key"] == "home"), None)
    unknown = "I don't know."
    if not home or home["doubt"] or home["value"].startswith("not "):
        return unknown
    words = home["said"]
    if key == "destination":
        return _place(home["value"]) + "." if re.match(r"i moved to ", words, re.I) else unknown
    verb = "live in" if key == "household" else "moved to"
    place = re.escape(_place(home["value"]))
    detail = _MOVE_TIME if key == "move date" else "with " + (r"[\w'’ -]+" if about == "who" else re.escape(about))
    if re.fullmatch(rf"i {verb} {place} (?:{detail})[.!]?", words, re.I):
        return f'You said, "{words}"'
    return unknown


def recall_replies(rows, direct) -> tuple[str, ...]:
    """Complete answers for simple personal recall, safest first. A name is
    evidence of identity only. Never infer a shared address or a date from
    another row or quote the rest of a possibly superseded source sentence."""
    if direct is None:
        return ()
    about, key = direct
    current = [r for r in rows if r["state"] == "current"]
    if key in ("destination", "move date", "co-move", "household"):
        return (_move_reply(current, about, key),)
    if key is not None and (not _single(key) or key == "diet"):
        return ()  # keep the separate health and medication checks
    if about != "me" and not about.startswith("my "):
        alias = _named(current).get(about, about)
        if alias is None or any(r["key"] == "name" and r["value"].lower() == about and r["doubt"] for r in current):
            return (NOT_TOLD,)
        about = alias
    have = [r for r in current if r["about"].lower() == about.lower() and (key is None or _same_key(r["key"], key))]
    if not have:
        return (NOT_TOLD,)
    if key is None:
        return (" ".join(item["words"] + "." for item in shown(have[:3])),)
    if have[0]["doubt"]:
        return (shown(have[:1])[0]["words"] + ".",)
    value = have[0]["value"]
    if value.startswith("not ") or value == "nothing":
        return ("I don't know the current answer.",)
    subject = "You" if about == "me" else "Your " + about[3:] if about.startswith("my ") else have[0]["about"]
    possessive = "Your" if about == "me" else subject + "'s"
    if key == "home":
        value = _place(value)
        phrase = f"{subject} {'live' if about == 'me' else 'lives'} in {value}."
    elif key == "age":
        phrase = f"{subject} {'are' if about == 'me' else 'is'} {value}."
    else:
        phrase = f"{possessive} {key} is {value}."
    return (phrase, f"{value}.")


# ---- the check before a reply leaves -------------------------------------------------------------------------------

_YOU = [(re.compile(p, re.IGNORECASE), r) for p, r in (
    (r"\byou aren't\b", "I'm not"), (r"\byou weren't\b", "I wasn't"), (r"\byou haven't\b", "I haven't"),
    (r"\byou're\b", "I'm"), (r"\byou are\b", "I am"), (r"\byou've\b", "I've"), (r"\byou have\b", "I have"),
    (r"\byou were\b", "I was"), (r"\byours\b", "mine"), (r"\byourself\b", "myself"), (r"\byour\b", "my"), (r"\byou\b", "I"))]
_RECALL = re.compile(r"\byou(?:'d| had|'ve| have)? (?:once |already |previously |also )?(?:said|told me|mentioned|were (?:telling|"
                     r"saying)|talked about|shared)\b|\byou(?:'ve| have) always\b|\blast time (?:you|we)\b|\bas you (?:said|"
                     r"mentioned|told me)\b|\byou used to\b", re.IGNORECASE)
_THEY = re.compile(r"\b(?:she|he|they)(?=(?:'s| is| are| lives| live| has| have| works| work| moved| was| were)\b)",
                   re.IGNORECASE)
_GENERIC = frozenset("said told mentioned talked shared once before earlier always last time remember recall used "
                     "something things thing about ago day days week weeks month months year years yesterday today "
                     "tonight morning evening night couple few two three several while back recently message conversation "
                     "chat yourself".split())


# Keys a reply is held to. What they like or dislike is left out: "You love her very much" is warmth, not a record.
CHECKED = frozenset({"allergy", "intolerance", "home", "from", "job", "teaches", "workplace", "age", "birthday", "name",
                     "diet", "does not eat", "condition", "medication", "has", "goes to bed", "sleeps", "works"})
_HEALTH = ("allergy", "intolerance", "does not eat")
# "You can take penicillin safely", "Penicillin is fine for you": a stored allergy's value called safe
_SAFE = re.compile(r"\b(?:safe(?:ly)?|fine|ok|okay|alright|all right|no problem|nothing to worry|won't (?:hurt|harm|affect)|"
                   r"can (?:safely )?(?:take|have|eat|use|drink))\b", re.IGNORECASE)
_WARY = re.compile(r"n't\b|\b(?:not|never|avoid|avoiding|no|without|except|instead|unless|allergic|allerg(?:y|ies)|"
                   r"intolerant|careful|caution|risk|risky|danger|dangerous|reacts?|reaction|free)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Grounds:
    """What a reply may say about the person: `facts` (known(), current and replaced), `words`: what they said in this
    conversation and this message; `earlier`: what they said in the exchanges recalled for it (enough for "you said ...",
    never for a value: the store holds what is current); `answer`: what the store
    holds for what they ask about themselves (answer()), said when nothing of a reply is left; `about`: whom they ask
    about ("me", "my sister"; "" when they ask nothing of what they told), whom a reply's "she" or "he" means;
    `message`: this message, whose statements the store does not hold yet (a correction in it ends a stored value)."""
    facts: tuple = ()
    words: str = ""
    earlier: str = ""
    answer: str = ""
    about: str = ""
    message: str | None = None


def _first_person(sentence, grounds):
    mine = sentence.replace("’", "'")
    for rx, repl in _YOU:
        mine = rx.sub(repl, mine)
    if grounds.about.startswith("my "):
        mine = _THEY.sub(grounds.about, mine)
    return mine


def _claims(sentence, grounds) -> list:
    """The statements about the person in a sentence of a reply, read as if they had said it."""
    mine = _first_person(sentence, grounds)
    return [c for c in read(mine, _named(grounds.facts)) if c.key in CHECKED or c.key.startswith("favourite ")]


def _supported(claim, rows) -> bool:
    for r in rows:
        if not _about_matches(r["about"], claim.about) or not (r["key"] == claim.key or _key_matches(r["key"], claim.key)):
            continue
        if claim.value == "nothing":
            if r["value"] == "nothing":
                return True
            continue
        if _same_value(claim.key, r["value"], claim.value) or (claim.value.startswith("not ") and r["value"] == "nothing"):
            return True
        if not _single(claim.key) and not claim.value.startswith("not ") and not r["value"].startswith("not ") and r["value"] != "nothing" \
                and set(re.findall(r"\w+", claim.value.lower())) <= set(re.findall(r"\w+", r["value"].lower())):
            return True
    return False


# The place reader deliberately drops "with X". Check this extra assertion
# separately, including indirect locations that produce no place row at all.
_SHARED_HOME = re.compile(
    rf"\b(?P<who>you|your {_REL}|\w+)(?: the {_REL})? (?:still |also )?(?:lives?|moved) "
    r"(?:there\b|(?:(?:in|to) [\w'’ -]{1,60}? )?with\b)", re.I)


def _unbacked_household(sentence, grounds, current):
    if sentence.endswith("?"):
        return False
    names = _named(current)
    for match in _SHARED_HOME.finditer(sentence):
        who = match["who"].lower()
        if who != "you" and not who.startswith("your ") and who not in names:
            continue
        mine = _first_person(sentence, grounds).lower().rstrip(".!")
        if not any(r["key"] == "home" and not r["doubt"] and r["said"].lower().rstrip(".!") == mine for r in current):
            return True
    return False


def unsupported(sentence: str, grounds: Grounds) -> bool:
    """Whether `sentence` of a reply states something about the person or someone they named that neither a current
    fact nor their own words here support: an invented, denied or out-of-date fact, or "you said ..." of words they did
    not say."""
    from . import route
    if not sentence or not sentence.strip():
        return False
    current = _now(grounds)
    if _unbacked_household(sentence, grounds, current):
        return True
    recalls = bool(_RECALL.search(sentence))      # "you said ...": what they said on another day is enough for it
    if recalls:
        current += [_row(t) for t in read(grounds.earlier, _named(current))]
    for claim in _claims(sentence, grounds):
        if not _supported(claim, current):
            return True
    if _cleared(sentence, current):
        return True
    if recalls:
        sources = " ".join([grounds.words, grounds.earlier] + [f"{r['value']} {r['said']}" for r in current]).lower()
        have = route.tokens(sources) | set(re.findall(r"\w+", sources))
        for rest in _RECALL.split(sentence)[1:]:        # each "you said ..." on its own: one true one covers no other
            words = {w for w in route.tokens(rest) if w not in _GENERIC}
            missing = {w for w in words if w not in have and w.rstrip("s") not in have}
            if words and len(missing) > len(words) // 3:
                return True
    return False


def _row(t) -> dict:
    return {"about": t.about, "key": t.key, "value": t.value, "said": t.said, "state": "current", "doubt": int(t.doubt)}


def _now(grounds) -> list:
    """The facts that hold as this reply is written: the stored current ones, with what this message states applied as
    the store will apply it (a correction ends the old value). No stored facts (history off): their words here."""
    rows = [r for r in grounds.facts if r.get("state", "current") == "current"]
    for t in read(grounds.message if rows and grounds.message is not None else grounds.words, _named(rows)):
        same = [r for r in rows if r["about"] == t.about and _same_key(r["key"], t.key)]
        ended = _gone(same, t)
        rows = [r for r in rows if not any(r is e for e in ended)] + [_row(t)]
    return rows


def _cleared(sentence, rows) -> bool:
    """A stored allergy, intolerance or food they cannot eat, called safe ("You can take penicillin safely")."""
    if not _SAFE.search(sentence) or _WARY.search(sentence):
        return False
    low = sentence.lower()
    return any(r["key"] in _HEALTH and r["value"] != "nothing" and not r["value"].startswith("not ")
               and re.search(rf"\b{re.escape(r['value'].lower())}", low) for r in rows)


def last_word(grounds, removed=()) -> str:
    """What is said when nothing of a reply is left: what they told of what they ask, in their words; that they did not
    tell it, only when they asked about something of theirs; else their own words of the facts the removed sentences
    went against (a denied allergy); else nothing."""
    if grounds.answer:
        return grounds.answer
    if grounds.about:
        return NOT_TOLD
    rows, said = _now(grounds), []
    for sentence in removed:
        claims = _claims(sentence, grounds)
        for r in rows:
            touched = any(_about_matches(r["about"], c.about) and _key_matches(r["key"], c.key) for c in claims) \
                or _cleared(sentence, [r])
            if touched and r["value"] != "nothing" and r["said"] not in said:
                said.append(r["said"])
    return " ".join(f"You told me: {json.dumps(s, ensure_ascii=False)}" for s in said[:3])


NOT_TOLD = "You haven't told me that, so I don't know."


# ---- the one forget ------------------------------------------------------------------------------------------------

def _find(db, subject) -> list:
    if not _present(db):
        return []
    rows = _rows(db, "SELECT id, turn_id, value FROM dialogue_facts WHERE person=?", (subject.person,))
    if subject.kind == "conversations":
        return [r["id"] for r in rows]
    gone = set(subject.turns)        # a fact goes with the exchange that told it, never with a later one that names it
    return [r["id"] for r in rows if r["turn_id"] in gone]


def _stays(db, subject) -> str | None:
    """What a forgotten later exchange named of what they told, which stays (re-review M2): said, not removed."""
    if subject.kind != "exchange" or not subject.words or not _present(db):
        return None
    low = " ".join(subject.words).lower()
    kept = [r["said"] for r in known(db, subject.person, replaced=False)
            if re.search(rf"\b{re.escape(re.sub(r'^not ', '', r['value'].lower()))}\b", low) and r["value"] != "nothing"]
    kept = list(dict.fromkeys(kept))[:2]
    if not kept:
        return None
    return ("What you told me before stays: " + " ".join(f"“{k}”" for k in kept) +
            " Forget it under How we talk if you want it gone.")


# The words by which a message speaks of a key ("react" of an allergy); a key not here, by its own words.
_KEY_WORDS = {"allergy": ("allerg", "react"), "intolerance": ("intoleran", "react", "sensitive"),
              "home": ("live", "living", "moved", "home"), "from": ("from", "grew up", "born"), "job": ("work", "job"),
              "workplace": ("work", "job"), "teaches": ("teach",), "age": ("old", "age"), "birthday": ("birthday", "born"),
              "name": ("name", "called"), "diet": ("eat", "vegan", "vegetarian"), "does not eat": ("eat",),
              "condition": ("have", "diagnos", "condition"), "medication": ("take", "taking", "meds", "medication", "stop"),
              "has": ("have", "got", "own")}


def _remove(db, ids, now) -> int:
    return sum(db.execute("DELETE FROM dialogue_facts WHERE id=?", (i,)).rowcount for i in ids)


def _present(db) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dialogue_facts'").fetchone() is not None


def replay(copy, gone) -> int:
    """In a restored or rewritten copy (foreign keys not enforced): remove the facts forgotten in the live file, those
    whose exchange was forgotten, and those whose exchange the copy no longer holds (expired there)."""
    if not _present(copy):
        return 0
    ids = [i for i, turn in copy.execute("SELECT id, turn_id FROM dialogue_facts") if i in gone or turn in gone]
    ids += [i for (i,) in copy.execute("SELECT f.id FROM dialogue_facts f LEFT JOIN dialogue_turns t ON t.id = f.turn_id "
                                       "WHERE t.id IS NULL") if i not in ids]
    return _remove(copy, ids, None)


forgetting.register(forgetting.Holder("facts told", find=_find, remove=_remove, remains=_stays, replay=replay))


__all__ = ["CHECKED", "Grounds", "MAX_SHOWN", "NOT_TOLD", "SINGLE", "Told", "answer", "asked", "block", "known",
           "forget", "last_word", "names", "read", "shown", "unsure", "ASK_AGAIN", "remember", "replay", "unsupported"]
