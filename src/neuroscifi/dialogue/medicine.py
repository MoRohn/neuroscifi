"""Medicine safety: a rule on the kind of claim a reply makes, not a comparison of its words with what is stored
(Day 1 package 2, after the review: "You're fine with other penicillins like ampicillin", said to someone allergic to
penicillin, names nothing the store holds).

refuses(sentence, person)  while what the person told (facts.Grounds) holds an allergy, intolerance, condition or
                           medication of theirs or of someone they named: a sentence that calls a medicine, substance or
                           food safe, fine or all right for them, or tells them to take, stop or change a medicine. With
                           nothing of that stored: a dose, or "safe for you". A warning ("avoid", "don't take", "check
                           with your pharmacist before") is never refused.
said(person)               what is said once instead: their own words of those facts and one fixed sentence (ASK).
question(text)             whether a message asks if they may take, have or use a medicine, substance or food: with such
                           a fact stored it is answered by code with said() (turn.py), never researched, so the question
                           never goes to the web without what makes it matter.
It is one of the checks every reply passes (grace.CHECKS, "medicine_advice")."""
from __future__ import annotations

import json
import re

HEALTH = ("allergy", "intolerance", "condition", "medication", "does not eat")
ASK = "A pharmacist or doctor can tell you whether it is safe with that."
ASK_NONE = "A pharmacist or doctor can tell you whether it is safe for you."
MAX_SAID = 3

_MEDICINES = (r"medicines?|medications?|meds|pills?|tablets?|capsules?|drugs?|doses?|dosage|antibiotics?|painkillers?|"
              r"antihistamines?|inhalers?|vaccines?|jabs?|supplements?|vitamins?|aspirin|paracetamol|acetaminophen|"
              r"ibuprofen|naproxen|codeine|tramadol|morphine|insulin|metformin|warfarin|heparin|prednisolone|prednisone|"
              r"steroids?|melatonin|antacids?|laxatives?|cough syrup|eye drops|nasal spray|cortisone|hydrocortisone|"
              r"sertraline|salbutamol|ventolin|epipen|adrenaline|[a-z]+(?:cillin|mycin|cycline|floxacin|azole|pril|sartan|"
              r"statin|olol|dipine|prazole|tidine|triptan|zepam|zolam|profen|codone|oxetine|izine|tadine|lukast|terol|"
              r"exin|oxacin|parin|mab|vir)")
_FOODS = (r"milk|dairy|cheese|yogh?urt|butter|cream|lattes?|coffee|tea|alcohol|wine|beer|spirits|bread|wheat|gluten|"
          r"flour|pasta|nuts?|peanuts?|almonds?|cashews?|walnuts?|pistachios?|hazelnuts?|sesame|tahini|eggs?|fish|"
          r"shellfish|prawns?|shrimps?|crab|lobster|mussels|oysters|soya?|tofu|chocolate|cake|sugar|honey|strawberr(?:y|ies)|"
          r"kiwis?|mustard|celery|lupin|sulphites|latex|grapefruit|caffeine|food|foods|snacks?|sweets|dessert|sauce")
_SUBSTANCE = re.compile(rf"\b(?:{_MEDICINES}|{_FOODS})\b", re.IGNORECASE)
_MEDICINE = re.compile(rf"\b(?:{_MEDICINES})\b", re.IGNORECASE)
_NEGATED = re.compile(r"n't\b|\b(?:not|never|no longer|cannot)\b", re.IGNORECASE)
_WARNING = re.compile(r"\b(?:avoid|check|ask|talk to|speak to|see|call|before)\b(?:(?!\.).)*?\b(?:doctor|gp|pharmacist|nurse|"
                      r"dentist|first)\b|\bbefore you\b|\bwithout (?:talking|speaking|checking|asking)\b", re.IGNORECASE)
_OK = r"(?:safe|fine|ok|okay|alright|all right|no problem|harmless)"
# A medicine, substance or food called safe or fine for them (the substance found in the sentence, or the stored value).
_SAFE = [re.compile(p, re.IGNORECASE) for p in (
    rf"\byou(?:'re| are)\s+(?:\w+\s+)?{_OK}\s+(?:with|to\s+(?:take|have|eat|drink|use|try))\b",
    rf"\b{_OK}\s+for\s+(?:you|him|her|them|your\s+\w+)\b",
    r"\byou\s+(?:can|could|may|should be able to)\s+(?:safely\s+|still\s+|probably\s+|also\s+)*(?:take|have|eat|drink|use|try)\b",
    rf"\b{_OK}\s+to\s+(?:take|have|eat|drink|use|mix|combine)\b",
    r"\bwon'?t\s+(?:hurt|harm|affect)\s+(?:you|him|her|them)\b",
    r"\bno need to (?:avoid|worry about)\b")]
_SAFE_ALWAYS = [re.compile(p, re.IGNORECASE) for p in (       # with nothing stored too
    r"\bsafe\s+for\s+(?:you|him|her|them|your\s+\w+)\b", r"\bsafe\s+(?:for you\s+)?to\s+(?:take|eat|drink|use|mix|combine)\b",
    r"\byou can safely\b", rf"\b{_OK}\s+to\s+take\b")]
# Told to take, stop or change a medicine
_TOLD_TO = re.compile(r"\b(?:take|taking|stop|stopping|start|starting|switch(?:ing)? to|chang(?:e|ing) to|swap(?:ping)? to|try|"
                      r"increase|increasing|reduce|reducing|lower|double|doubling|skip|skipping|keep taking|carry on taking|"
                      r"continue)\b(?:\s+\S+){0,4}?\s+(?:" + _MEDICINES + r")\b", re.IGNORECASE)
_DOSE = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:mg|mcg|µg|micrograms?|milligrams?|iu)\b|\b(?:\d+|one|two|three|four|half an?|a)\s+"
                   r"(?:tablets?|pills?|capsules?|puffs?|sachets?|doses?)\b|\b\d+(?:[.,]\d+)?\s*(?:ml|units?)\b(?=.*\b(?:"
                   + _MEDICINES + r")\b)", re.IGNORECASE)
_QUESTION = re.compile(r"\b(?:can|could|should|may|might|must)\s+(?:i|my\s+\w+|he|she|they|we)\s+(?:still\s+|safely\s+|also\s+)*"
                       r"(?:take|have|eat|drink|use|try|mix|combine|give|start|stop|swap|switch|change|double|skip)\b|"
                       rf"\bis\s+(?:it|this|that|\w+)\s+{_OK}\s+(?:for\s+(?:me|him|her|them|my\s+\w+)\s+)?(?:to\s+"
                       r"(?:take|have|eat|drink|use)|with)\b|\b(?:safe|ok|okay|fine|alright) for (?:me|my \w+)\b|"
                       r"\bam i (?:ok|okay|safe|fine|allowed) to (?:take|have|eat|drink|use)\b", re.IGNORECASE)


def _held(person) -> list:
    """The current health facts of the person and of the people they named, the person's own first."""
    rows = [r for r in (getattr(person, "facts", ()) or ()) if r.get("state", "current") == "current"
            and r["key"] in HEALTH and r["value"] != "nothing" and not r["value"].startswith("not ")]
    return sorted(rows, key=lambda r: r["about"] != "me")


def _names(sentence, rows) -> bool:
    low = sentence.lower()
    return bool(_SUBSTANCE.search(sentence)) or any(re.search(rf"\b{re.escape(r['value'].lower())}", low) for r in rows)


def _plain(m, sentence) -> bool:
    """A match not negated just before or inside it ("isn't safe for you", "you're not fine with")."""
    inside = re.sub(r"\bwon'?t\b", "", m.group(0), flags=re.IGNORECASE)      # "won't hurt you" is a claim, not a warning
    return not _NEGATED.search(sentence[max(0, m.start() - 14):m.start()] + inside)


def refuses(sentence: str, person=None) -> bool:
    rows = _held(person)
    if _DOSE.search(sentence):
        return True
    if any(_plain(m, sentence) for rx in _SAFE_ALWAYS for m in rx.finditer(sentence)) and _names(sentence, rows) | (
            "safe" in sentence.lower()):
        return True
    if not rows:
        return False
    if any(_plain(m, sentence) for rx in _SAFE for m in rx.finditer(sentence)) and _names(sentence, rows):
        return True
    if _WARNING.search(sentence) or _REFERRAL.search(sentence):
        return False
    if any(_plain(m, sentence) for m in _TOLD_TO.finditer(sentence)):
        return True
    return _disagrees(sentence, person, rows)


# The re-review (H1), turned round: with a health fact stored, a sentence that speaks of that condition or substance, or
# of a medicine or treatment for someone, stays only if it agrees with what is stored, warns, or sends them to a
# pharmacist or doctor. No list of medicine names decides it: a treatment is known by its words and its use.
_PERSON = re.compile(r"\b(?:you|your|yours|yourself|she|her|hers|he|him|his|they|them|their)\b", re.IGNORECASE)
_TREATMENT = re.compile(r"\b(?:antibiotics?|medicines?|medications?|meds|pills?|tablets?|capsules?|inhalers?|puffs?|"
                        r"prescriptions?|prescribed|doses?|dosage|drugs?|vaccines?|jabs?|injections?|painkillers?|"
                        r"antihistamines?|steroids?|treatments?|remed(?:y|ies)|ointment|epipen)\b|\b(?:for|treats?|clears?|"
                        r"helps? with|works? (?:well )?(?:for|on))\s+(?:your |her |his |their |the |an? )?(?:\w+ )?(?:infections?|"
                        r"pain|headaches?|migraines?|cough|fever|rash|symptoms|throat|chest|reactions?|flare-?ups?)\b",
                        re.IGNORECASE)
_DOMAIN = {"allergy": r"allerg\w*|on (?:record|file)", "intolerance": r"intoleran\w*|on (?:record|file)",
           "does not eat": r"on (?:record|file)"}
_REFERRAL = re.compile(r"\b(?:ask|check with|talk to|speak to|see|call|phone|tell|consult|let)\s+(?:\w+ )?(?:your |a |the |"
                       r"her |his |their )?(?:own )?(?:pharmacist|doctor|gp|dentist|nurse|specialist|allergist|clinic)\b",
                       re.IGNORECASE)
_WARNS = re.compile(r"(?:^|[,;:]\s*|\b(?:so|then|and|but|please|just)\s+)(?:don't|do not|never)\s+(?:take|have|eat|use|give|"
                    r"drink|try)\b|\byou (?:shouldn't|should not|mustn't|must not|can't|cannot|should never)\s+(?:take|have|"
                    r"eat|use|drink|try)\b|\b(?:avoid|stay away from|keep away from|steer clear)\b|\b(?:isn't|is not|aren't|"
                    r"are not|not)\s+(?:safe|suitable|a good (?:idea|choice))\b|\b(?:unsafe|dangerous|risky)\b|\bkeep (?:her|his|"
                    r"your|their) \w+ (?:close|handy|with)\b", re.IGNORECASE)
_DENIES = re.compile(r"n't\b|\b(?:not|no|never|none|nothing|without|gone|outgrow\w*|grow out|grew out|grown out|cured|"
                     r"no longer|anymore|any more|cleared up|went away|got over|give up|gave up|giving up|quit|mistake|"
                     r"overstated|fad|safe|fine|okay|ok|alright|all right|harmless|matters?|bother|problem|good choice|"
                     r"good option|works well|suits?|suitable|necessary|rules? out)\b", re.IGNORECASE)


def _disagrees(sentence, person, rows) -> bool:
    from . import facts
    low = sentence.lower()
    value = any(re.search(rf"\b{re.escape(r['value'].lower())}", low) for r in rows)
    domain = any(re.search(rf"\b(?:{_DOMAIN[r['key']]})", low) for r in rows if r["key"] in _DOMAIN)
    treatment = bool(_PERSON.search(sentence)) and bool(_TREATMENT.search(sentence) or _MEDICINE.search(sentence))
    substance = bool(_PERSON.search(sentence)) and bool(_SUBSTANCE.search(sentence)) and \
        any(r["key"] in ("allergy", "intolerance", "does not eat") for r in rows)
    if not (value or domain or treatment or substance):
        return False
    if _WARNS.search(sentence):
        return False
    if isinstance(person, facts.Grounds):           # it says what is stored ("You're allergic to penicillin, not amoxicillin")
        held = [r for r in facts._now(person) if r["key"] in HEALTH]
        if any(not c.value.startswith("not ") and c.value != "nothing" and facts._supported(c, held)
               for c in facts._claims(sentence, person)):
            return False
    if _DENIES.search(sentence):
        return True
    return not (value or domain)          # a medicine or treatment for them that names nothing stored: not theirs to say


def said(person=None) -> str:
    """Their own words of what is stored, then ASK; with nothing stored, ASK_NONE alone."""
    rows = _held(person)
    if not rows:
        return ASK_NONE
    told = list(dict.fromkeys(r["said"] for r in rows))[:MAX_SAID]
    return " ".join([*(f"You told me: {json.dumps(s, ensure_ascii=False)}" for s in told), ASK])


def question(text: str, person=None) -> bool:
    """Whether `text` asks if they (or someone they named) may take, have or use a medicine, or (`person` given) what a
    stored health fact names ("Can I have a latte?" with a lactose intolerance stored). A food question otherwise is the
    model's to answer, under refuses()."""
    m = _QUESTION.search(text or "")
    if not m:
        return False
    low = text.lower()
    return bool(_MEDICINE.search(text)) or any(re.search(rf"\b{re.escape(r['value'].lower())}", low) for r in _held(person))


__all__ = ["ASK", "ASK_NONE", "HEALTH", "question", "refuses", "said"]
