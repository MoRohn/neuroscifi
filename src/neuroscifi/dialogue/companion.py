"""Choose how much initiative to take. No new model call or store of user traits."""

from __future__ import annotations

from dataclasses import dataclass
import json
import re

from . import cues, delivery, facts, grace


@dataclass(frozen=True)
class Move:
    name: str
    guidance: str = ""
    quiet: bool = False
    blocked: tuple = ()
    acknowledgement: str = ""
    skip_tail: bool = False
    brief: bool = False

    def finish(self, reply):
        """Same check for streamed sentences and final text. Leave substantive questions and code alone."""
        if not (self.quiet or self.blocked or self.skip_tail or self.brief) or "```" in reply:
            return reply
        parts = grace.SENTENCE_END.split(reply)
        for index in range(0, len(parts), 2):
            sentence = parts[index]
            if (
                self.brief
                and index >= 4
                and parts[index - 2].endswith((".", "!", "?"))
                and "".join(parts[:index]).count("`") % 2 == 0
            ):
                return "".join(parts[:index]).strip()
            if (self.quiet or self.skip_tail and index) and sentence.endswith("?"):
                return "".join(parts[:index]).strip()
            if any(re.search(r"(?<!\w)" + re.escape(topic) + r"(?!\w)", sentence, re.I) for topic in self.blocked):
                return "".join(parts[:index]).strip()
            if self.quiet and re.match(r"(?:you (?:could|should)|why not|try|how about|maybe try)\b", sentence, re.I):
                return "".join(parts[:index]).strip()
        return reply


_HELP = re.compile(
    r"\b(?:suggest|recommend|any ideas|what (?:can|could|should) i|how (?:can|do|should) i|"
    r"give me (?:one|a|some|two|three) (?:practical )?(?:tip|step|idea|suggestion|way)|what is one way)\b"
)
_VENT = re.compile(r"\b(?:just (?:listen|venting)|(?:want|need) to vent|no advice|only sharing)\b")
_QUESTION = re.compile(r"\bask me (?:a|one|some|about|questions)\b")
_ACK = {
    "repair": "Sorry, I talked down to you. I'll drop that tone.",
    "hold": "I'll leave the advice out unless you ask.",
    "invite": "I'll offer ideas when they fit.",
    "stop": "I'll leave that suggestion out.",
    "resume": "That's an option again.",
}


def local_context(recent):
    """Keep the subject of a mixed request without replaying its instruction as dialogue."""
    for turn in recent:
        if not turn["detail"].get("preference"):
            yield turn
            continue
        # Omit whole directive sentences, including the answer which may echo them.
        sentences = re.split(r"(?<=[.!?])\s+|\n+", turn["said"])
        if len(sentences) > 1:
            topic = [s for s in sentences if not cues.directives(s, after_reply=True)]
            if topic and len(topic) < len(sentences):
                yield {**turn, "said": " ".join(topic), "reply": "", "look_up": None}


def introduction(words):
    """Only bare declarations that the fact reader can ground. Never expand a name into a backstory."""
    if not re.fullmatch(r"(?:I live in|I moved to|My \w+ (?:is called|lives in)|I renamed my \w+|I have an? \w+ (?:called|named)|"
                        r"My favou?rite colou?r is) [\w’' -]{1,60}[.!]?", words, re.I):
        return None
    entries = facts.read(words)
    if len(entries) == 2 and entries[0].key == "has" and entries[1].about == "my " + entries[0].value:
        entries = entries[1:]
    if len(entries) != 1 or entries[0].doubt:
        return None
    item = entries[0]
    if item.key == "home" and item.about == "me" and words.rstrip(".!").lower() in (
            "i live in " + item.value.lower(), "i moved to " + item.value.lower()):
        return f"So {item.value} is home."
    if item.key == "home" and item.about.startswith("my ") and words.rstrip(".!").lower() == (
            item.about + " lives in " + item.value.lower()):
        return f"Your {item.about[3:]} lives in {item.value}."
    if item.key in ("favourite colour", "favourite color", "name") and words.rstrip(".!").endswith(" " + item.value):
        return f"{item.value[0].upper()}{item.value[1:]} it is."
    return None


def choose(words, reading, situation, previous, levels, notes, recent, *, whole):
    if "risk" in reading.cues:
        return Move("safety")
    text = words.lower().strip().rstrip(".!")
    # The question can name a preference even after reset. Its premise is not evidence.
    if whole and re.fullmatch(
        r"(?:do you (?:still )?remember (?:when |that |whether |if )?i (?:asked for|prefer|like)|"
        r"did i (?:ever )?ask for) (?:short(?:er)?|long(?:er)?|brief|detailed|more detailed) (?:replies|answers)\??",
        text,
    ):
        length = levels.get("length")
        if not length or length.source == "habit":
            return Move("answer", acknowledgement="I have no active instruction about reply length.")
        choice = "shorter replies" if length.level < 0 else "more detail"
        return Move("answer", acknowledgement=f"Your current instruction is for {choice}.")
    if whole and not reading.cues & {"heavy", "question", "make", "look_up"}:
        if intro := introduction(words):
            return Move("acknowledge", acknowledgement=intro)
        if re.fullmatch(r"(?:hi|hello|hey)[, !]+(?:i['’]m |i am )?(?:new here|first time here)", text):
            return Move("acknowledge", acknowledgement="Welcome.")
        if re.fullmatch(r"i prefer (?:more )?follow.up questions", text):
            return Move("acknowledge", acknowledgement="I'll ask when there's something worth following up.")
    if whole and reading.directives and (ack := delivery.receipt(words)):
        return Move("repair", acknowledgement=ack)
    achievement = re.fullmatch(
        r"i (?:finally|just) (finished|completed|won|passed) (?:my|the) "
        r"(painting|novel|degree|race|marathon|exam|test|competition|thesis|project|first draft|song|puzzle)", text
    )
    if achievement and whole and not reading.cues & {"heavy", "question", "make", "correction", "pushback"}:
        # Ground recognition in their verb and object. A home, a name or a
        # place recalled elsewhere is not evidence of where this happened.
        verb, thing = achievement.groups()
        level = levels.get("expressiveness")
        playful = levels.get("humour")
        plain = level and level.level < 0
        end = "!" if level and level.level > 0 else "."
        line = f"You {verb} your {thing}." if plain else f"Congratulations on your {thing}{end}"
        if not plain and playful and playful.level > 0 and verb in ("finished", "completed") and thing in (
                "painting", "song", "novel", "first draft"):
            line = f"Your {thing} is finished. Take a bow{end}"
        return Move("celebrate", acknowledgement=line)
    current = next((cues.boundary(d.said) for d in reading.directives if d.dimension == "note"), None)
    if current:
        return Move("repair", acknowledgement=_ACK[current[1]])
    # A choice about future answers needs only a receipt. "More detail" by itself asks for a fuller answer.
    if (
        whole
        and any(d.scope == "always" and d.dimension == "length" for d in reading.directives)
        and re.fullmatch(
            r"(?:please )?(?:from now on,? |always |i prefer )?(?:give me )?"
            r"(?:detailed answers|more detail|short answers|keep (?:it|your answers|your replies) short)(?: from now on)?",
            text,
        )
    ):
        more = levels["length"].level > 0
        return Move("acknowledge", acknowledgement="I'll include more detail." if more else "I'll keep it brief.")
    if "greeting" in reading.cues and previous is None and re.search(r"\b(?:first time|new here)\b", text):
        return Move("acknowledge", "Offer a simple welcome. Leave the next move to them.", quiet=True)
    if previous and text in ("not now", "no thanks", "maybe later"):
        return Move("close", acknowledgement="Okay." if text == "no thanks" else "We can leave it there.")
    if "farewell" in reading.cues or text in (
        "thanks",
        "thank you",
        "thanks, that's all",
        "thanks, that's all for today",
        "that's all for today",
    ):
        return Move("close", "Let the exchange end here.", quiet=True)
    if "sum" in reading.cues:
        return Move("challenge", "Give the result and reasoning. No speculation about why they asked.", skip_tail=True)
    if reading.cues & {"correction", "pushback", "critique"}:
        return Move("challenge" if "correction" not in reading.cues else "repair")
    rules = dict(rule for note in notes if (rule := cues.boundary(note)))
    questions = bool(_QUESTION.search(text))
    help_wanted = bool(_HELP.search(text))
    level = levels.get("initiative")
    if _VENT.search(text) and not help_wanted:
        return Move(
            "acknowledge",
            "In one short statement, notice the specific setback. No diagnosis, solution or question.",
            quiet=True,
        )
    if re.search(r"\b(?:don['’]?t|do not|never) ask me (?:a |any )?questions?\b", text):
        return Move("acknowledge", "Respond directly without asking back.", quiet=True)
    if questions:
        return Move("explore", "Ask one useful question about their choice. Skip the advice.")
    blocked = tuple(k for k, v in rules.items() if v == "stop" and k not in text and k not in ("this", "it", "that"))
    if help_wanted:
        if (
            previous
            and previous["detail"].get("preference")
            and recent
            and any(rules.get(k) == "stop" for k in ("it", "this", "that"))
        ):
            # Only compare a short, immediately preceding suggestion, never infer a durable topic.
            prior = recent[-1]["reply"].strip().lower().rstrip(".!?")
            if 4 <= len(prior) <= 160:
                blocked += (prior,)
        guide = "Use the stated goal. Give one feasible next step unless they asked for options. No follow-up pitch."
        if blocked:
            guide += " Leave these rejected ideas out entirely: " + json.dumps(blocked)
        return Move("suggest", guide, blocked=blocked, skip_tail=True)
    if previous is None and re.search(r"\b(?:the (?:second|other|last) one|improve it|make it better)\b", text):
        return Move("clarify", "If the referent is missing ask just for that. Do not invent it.")
    sharing = situation in ("casual", "heavy", "exploring") and not reading.cues & {
        "question",
        "look_up",
        "make",
        "technical",
        "about_neuro",
        "fact_form",
    }
    if sharing and (
        rules.get("advice") == "hold"
        or "tone" in rules
        or level
        and level.level < 0
        or any(rules.get(k) == "stop" for k in ("this", "it", "that"))
    ):
        return Move(
            "acknowledge",
            "Respond as an equal in one short observation about the detail. Leave out instructions, tips, praise and questions.",
            quiet=True,
        )
    if sharing and previous and previous["reply"].endswith("?"):
        return Move(
            "acknowledge", "Respond to their answer without another follow-up.", blocked=blocked, skip_tail=True
        )
    if sharing and (situation == "exploring" or level and level.level > 0 or rules.get("advice") == "invite"):
        return Move(
            "explore",
            "Follow one live thread. Offer an idea only for a clear goal. One question at most.",
            blocked=blocked,
        )
    if sharing:
        return Move("acknowledge", "A specific observation can be enough. No automatic next steps.", blocked=blocked)
    return Move("answer")
