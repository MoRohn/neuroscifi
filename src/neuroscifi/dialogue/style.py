"""How to speak with this person now: thirteen dimensions of manner, resolved from what is known, said in plain words.

A dimension has a level from -2 to 2; 0 is Neuro's own manner and needs no words. resolve() gives, per dimension, the
level and where it came from, the strongest source first:
  now        an instruction in this very message
  thread     an instruction or reaction earlier in this conversation
  said       the person's standing instruction for this kind of situation, then for any
  habit      what consolidation learned (learn.py), for this situation, then for any; never beyond one step; a habit on
             trial only in the conversations of its trial arm
A later instruction replaces an earlier one; two later reactions against a standing instruction suspend it.

What is NOT here is the point: no dimension says agree, approve, praise or believe. `critique` and `directness` change how
a disagreement is worded, never whether it is said (compose.CHARACTER, grace.py), so learning a person's manner cannot
make Neuro more compliant."""
from __future__ import annotations

from dataclasses import dataclass

# dimension -> (what the person sees it called, words for -1, words for +1). +-2 says the same with "clearly".
DIMENSIONS = {
    "warmth": ("Warmth", "a little more distance, less familiar", "warmer and more familiar"),
    "directness": ("Directness", "gentler wording", "blunt: say the thing first, no cushioning"),
    "humour": ("Humour", "no jokes", "playful, dry wit welcome"),
    "vocabulary": ("Vocabulary", "everyday words, no jargon", "precise and technical terms, unexplained"),
    "formality": ("Formality", "loose and casual", "more formal"),
    "length": ("Length", "shorter than feels natural: a sentence or two", "fuller, with the detail left in"),
    "expressiveness": ("Expressiveness", "understated, no exclamation marks", "more expressive"),
    "depth": ("Depth", "practical: skip theory", "go into the reasons and the theory underneath"),
    "critique": ("Criticism", "lead criticism gently, and still give all of it", "criticism first and unsoftened"),
    "initiative": ("Follow-up", "do not end with questions", "ask, and bring up connected things"),
    "illustration": ("Illustration", "say it plainly, no analogies or examples", "use an example or an analogy"),
    "formatting": ("Formatting", "plain prose, never lists or headings", "lists and headings are welcome where they help"),
    "focus": ("Focus", "company first: not everything is a task", "stick to the task, no small talk"),
}
SOURCES = ("now", "thread", "said", "habit")
THREAD_SOURCES = {"thread"}


@dataclass(frozen=True)
class Level:
    dimension: str
    level: int
    source: str
    evidence: tuple = ()        # evidence ids (or the habit's id) it rests on

    @property
    def words(self) -> str:
        low, high = DIMENSIONS[self.dimension][1:]
        return ("clearly " if abs(self.level) == 2 and self.source != "now" else "") + (high if self.level > 0 else low)


def _latest(rows):
    return max(reversed(rows), key=lambda r: r["at"]) if rows else None


def resolve(evidence, habits, *, thread, situation, now_directives=()) -> dict:
    """{dimension: Level} for this turn. `evidence`, `habits`: the person's active rows (store.evidence, store.habits);
    `now_directives`: those read from the message being answered. Of the learned habits that would apply, at most
    instance/learning_gate.LIMITS["per_reply"] do, the most recent and best supported first (learning_gate.ranked)."""
    from ..instance import learning_gate
    out, used = {}, []
    current = {d.dimension: d for d in now_directives if d.direction}
    for dimension in DIMENSIONS:
        mine = [e for e in evidence if e["dimension"] == dimension]
        if dimension in current:
            out[dimension] = Level(dimension, 2 * current[dimension].direction, "now")
            continue
        here = _latest([e for e in mine if e["scope"] == "thread" and e["thread"] == thread
                        and e["source"] in ("said", "feedback")])
        # the newest standing instruction that holds here, for every situation or for this one
        told = _latest([e for e in mine if e["source"] in ("said", "set") and (
            e["scope"] == "always" or e["scope"] == "situation" and e["situation"] == situation)])
        if here is not None and (told is None or mine.index(here) > mine.index(told)):
            out[dimension] = Level(dimension, 2 * here["direction"], "thread", (here["id"],))
            continue
        if told is not None:
            against = [e for e in mine if e["source"] == "feedback" and e["at"] > told["at"]
                       and e["direction"] == -told["direction"] and e["situation"] in (situation, "any")]
            if len({e["thread"] for e in against}) < 2:
                out[dimension] = Level(dimension, 2 * told["direction"], "said", (told["id"],))
            # else suspended: neither the instruction nor a habit applies
        else:       # an adopted habit; one on trial only in the conversations of its trial arm (learn.settle_trial)
            found = next((h for s in (situation, "any") for h in habits
                          if h["dimension"] == dimension and h["situation"] == s and (
                              h["state"] == "adopted" or h["state"] == "trial" and _trial_arm(h["id"], thread))), None)
            if found is not None:
                out[dimension] = Level(dimension, found["direction"], "habit", (found["id"],))
                used.append(found)
    kept = {h["id"] for h in learning_gate.ranked(used)}
    return {d: level for d, level in out.items() if level.source != "habit" or level.evidence[0] in kept}


def _trial_arm(habit_id, thread) -> bool:
    from ..instance import learning_gate
    return learning_gate.trial_arm(habit_id, thread)


def notes(evidence, *, thread) -> list:
    """The person's own instructions that fit no dimension, oldest first: standing ones and this conversation's."""
    return [e["said"] for e in sorted(evidence, key=lambda e: e["at"]) if e["dimension"] == "note"
            and (e["scope"] != "thread" or e["thread"] == thread)][-12:]


def in_words(levels: dict) -> list:
    """One short line per dimension that is not Neuro's own manner."""
    return [f"{DIMENSIONS[k][0]}: {v.words}" for k, v in levels.items() if v.level]


__all__ = ["DIMENSIONS", "Level", "in_words", "notes", "resolve"]
