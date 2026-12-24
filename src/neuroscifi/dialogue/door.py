"""What conversation must leave alone, asked by every surface before turn.answer: messages that already have a better answer
than talk. "Pick up where we stopped" and "what changed?" (webcortex.intent.resume_intent), a project prefix, a question
about how Neuro's own understanding changed (answered from its records: intent.history_topic), and a question that points
back to the person's last research question ("is that version secure?": intent.followup)."""
from __future__ import annotations

from . import cues, store, turn


def kept(db, text, previous, now, *, person=store.OWNER) -> bool:
    """Whether `text` keeps the path it had before conversation. `previous`: the last research question of the surface."""
    from ..webcortex import assistance, intent, projects
    if "risk" in cues.read(text).cues:
        return False                   # someone in danger is answered, whatever else the message looks like
    if intent.device_release(text) or assistance.goal(text) or (previous and assistance.follow(text) and
                                                               assistance.goal(previous)):
        return True
    said = projects.parse(text)
    if said["named"] or intent.resume_intent(said["rest"]) is not None or intent.history_topic(text) is not None:
        return True
    follow = intent.followup(text, previous)
    if not follow or "clarify" in follow:
        return False
    last = store.turns(db, person, limit=1)
    # "is it any good?" belongs to whichever came last: what was talked about, or what was researched
    return not last or now - last[0]["at"] >= store.THREAD_GAP or turn.asked_since(db, person, last[0]["at"]) is not None


__all__ = ["kept"]
