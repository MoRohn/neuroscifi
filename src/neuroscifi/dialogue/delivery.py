"""Conversation delivery v1. No execution status, text, or independent profile.

Channel choices are explicit, attributed notes in the same evidence ledger as
wording. Shared style (including trial habits) is resolved once by style.resolve.
"""
import re

CONTROLS = {
    "pace": ("Speech pace", "Speak more slowly", "Speak faster"),
    "energy": ("Vocal energy", "Use less vocal energy", "Use more vocal energy"),
    "motion": ("Movement", "Less animation", "More animation"),
}
_COMMANDS = {words.lower(): (key, direction) for key, (_, low, high) in CONTROLS.items()
             for words, direction in ((low, -1), (high, 1))}
_COMMANDS.update({"speak slower": ("pace", -1), "speak more quickly": ("pace", 1),
                  "talk more slowly": ("pace", -1), "talk faster": ("pace", 1),
                  "less movement": ("motion", -1), "more movement": ("motion", 1)})
_ONCE = r"(?:just this time|this once|on this one)"
_MANNER = re.compile(r"(?:(?:please|always|from now on|for now|in this chat|" + _ONCE + r"),? )?"
                     r"(.+?)(?:,? (?:please|from now on|for now|in this chat|" + _ONCE + r"))?[.!]?")
_WORK = re.compile(r"be calmer (?:when|while) we(?:'re| are) working")
_COMBINED = re.compile(r"keep the humo[u]?r,? but be more direct")


def command(words):
    match = _MANNER.fullmatch(" ".join((words or "").casefold().replace("’", "'").split()))
    return match[1] if match else ""


def choice(words):
    return _COMMANDS.get(command(words))


def instructions(words, after_reply):
    from .cues import Directive
    key = command(words)
    scope = "thread" if re.search(r"\b(?:for now|in this chat|" + _ONCE + r")\b", words, re.I) else "always"
    if key in _COMMANDS:
        return (Directive("note", 0, scope, "any", "said", words),)
    if _COMBINED.fullmatch(key):
        return tuple(Directive(d, 1, scope, "any", "said", words) for d in ("humour", "directness"))
    if _WORK.fullmatch(key) and scope == "always":
        return tuple(Directive("expressiveness", -1, "situation", s, "said", words) for s in ("task", "technical"))
    if key == "that reaction was too much":
        return (Directive("expressiveness", -1, "thread", "any", "feedback" if after_reply else "said", words),)
    return ()


def receipt(words):
    key = command(words)
    if key in _COMMANDS:
        dimension, direction = _COMMANDS[key]
        return {"pace": ("I'll slow down.", "I'll speak a little faster."),
                "motion": ("I'll move less.", "I'll use a little more movement."),
                "energy": ("I'll keep my voice low-key.", "I'll use a livelier delivery.")}[dimension][direction > 0]
    if _WORK.fullmatch(key):
        return "I'll keep things low-key when we're working."
    if _COMBINED.fullmatch(key):
        return "I'll get to the point and keep the humor."
    if key == "that reaction was too much":
        return "I'll tone it down."
    return ""


def overrides(evidence, thread, directives=()):
    selected = {}
    for e in evidence:
        if e["dimension"] == "note" and (e["scope"] == "always" or e["scope"] == "thread" and e["thread"] == thread):
            if pair := choice(e["said"]):
                selected[pair[0]] = pair[1]
    for d in directives:
        if d.dimension == "note" and (pair := choice(d.said)):
            selected[pair[0]] = pair[1]
    return selected


# Natural delivery is centred on the person's configured voice. Modest variation only.
_VOCABULARY = {
    "answer": ("steady", 1., .55),
    "acknowledge": ("warm", 1., .5),
    "clarify": ("curious", .97, .58),
    "suggest": ("open", 1., .55),
    "celebrate": ("bright", 1.045, .82),
    "repair": ("composed", .96, .35),
    "disagree": ("steady", .97, .4),
    "uncertain": ("measured", .94, .35),
    "listen": ("composed", .94, .25),
}


def plan(move, situation, reply, levels, selected):
    def level(name):
        return levels[name].level / 2 if name in levels else 0

    intent = {"challenge": "disagree", "close": "acknowledge", "explore": "clarify"}.get(move, move)
    if situation == "heavy" or move == "safety":
        intent = "listen"
    elif intent != "repair" and re.search(
            r"\b(?:i(?:'m|’m| am) (?:not sure|uncertain)|i (?:don't|don’t|do not) know|"
            r"i can(?:not|'t|’t) (?:tell|verify|confirm)|rather not guess|not enough (?:information|evidence))\b", reply, re.I):
        intent = "uncertain"
    elif intent == "answer" and re.match(r"(?:I disagree|I don't agree|No, (?:that|it))\b", reply, re.I):
        intent = "disagree"
    tone, pace, intensity = _VOCABULARY[intent]
    expressive = level("expressiveness")
    playful = level("humour") if intent in ("celebrate", "acknowledge") else 0
    intensity *= 1 + .52 * expressive + .15 * playful
    energy = intensity + .04 * level("warmth")
    pace *= 1 + .04 * expressive
    motion = intensity
    if "motion" in selected:
        motion = intensity * (.28 if selected["motion"] < 0 else 1.35)
    if "energy" in selected:
        energy = .25 if selected["energy"] < 0 else .85
    if "pace" in selected:
        pace *= .84 if selected["pace"] < 0 else 1.14
    limit = .45 if intent in ("listen", "repair", "uncertain", "disagree") else 1.
    return dict(v=1, intent=intent, tone=tone, pace=round(pace, 3),
                motion=round(min(limit, motion), 3), energy=round(min(limit, energy), 3))


def speed(base, delivery):
    """Kokoro exposes rate only. Keep punctuation and all the spoken words intact."""
    if not delivery or delivery.get("v") != 1:
        return base
    return round(max(.5, min(2., base * delivery["pace"] * (1 + .08 * (delivery["energy"] - .55)))), 3)
