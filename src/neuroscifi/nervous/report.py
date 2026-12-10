"""The report of an action task, in the research report's shape (NERVOUS SPEC section 10.2, AMENDMENTS G2).

`build(...)` returns what `web_tasks.result` holds when an action task ends:

    {"answer": [{"text": SENTENCE, "type": "template", "status": "summary", "citations": [], "confidence": None}],
     "sources": [], "limitations": [LIMITATION SENTENCES], "live": False,
     "action": {"episode", "outcome", "channel", "steps", "levels", "reflex", "skill", "reason", "undo"}}

so every surface that reads a research report (the console, Pocket, the voice bridge's `compose_answer`) reads it
with no change. SENTENCE is one of TEMPLATES, rendered by `agent_words.words` from a plain literal; the values
(OBJECT, the objective cut to 120 characters; REASON, a phrase of REASON_WORDS; COUNT) are put in afterwards with
`str.replace`. The sentences say what happened and how it was checked, nothing more: a result checked through the
same place it was changed in says so, and an unchecked one says it could not be checked.
"""

from __future__ import annotations

from .. import agent_words
from . import vocab

OBJECT_MAX = 120
# SPEC 10.2's templates, reworded so no pronoun follows the agent's token (AMENDMENTS G2)
TEMPLATES = {
    ("verified", "independent"): "{Agent} did what was asked and checked the result another way: OBJECT.",
    ("verified", "same_channel"): "{Agent} did what was asked; the check read the same place {agent} acted on: OBJECT.",
    "unverified": "{Agent} did what was asked but could not check the result: OBJECT.",
    "exhausted": "{Agent} stopped before finishing (REASON): OBJECT.",
    "failed": "{Agent} could not finish the task (REASON): OBJECT.",
    "refused": "{Agent} did not act: REASON. Nothing was changed.",
    "refused_after_steps": "{Agent} stopped acting: REASON. COUNT earlier steps ran.",
    "cancelled": "Stopped as you asked: OBJECT.",
}
# One plain phrase per give-up reason and refusal word; None: the final check did not pass.
REASON_WORDS = {
    "budget_steps": "the step limit was reached",
    "budget_seconds": "the time limit was reached",
    "budget_tokens": "the limit on model text was reached",
    "budget_rounds": "the limit on model turns was reached",
    "refused_repeatedly": "three actions in a row were not allowed",
    "same_failure_twice": "the same action failed the same check twice",
    "ladder_exhausted": "every way to recover was tried",
    "no_plan": "no usable plan could be made from the request",
    "no_level": "no way to act in that place is available on your machine",
    "settings_unreadable": "the action settings could not be read",
    "halted": "actions are stopped (nsf nervous stop)",
    "grant_revoked": "the permission for that place was taken back",
    "environment_lost": "the place changed while the task was paused",
    "model_unavailable": "the language model could not be reached",
    "interrupted_action": "an action was cut off midway, so nothing more was done",
    "place_busy": "another action was already working in the same place",
    "cancelled": "the task was cancelled",
    "no_grant": "no permission covers that place",
    "grant_expired": "the permission for that place has expired",
    "device_not_granted": "that device has no permission for this place",
    "origin_not_granted": "requests from here may not start actions",
    "out_of_scope": "the action reached outside the allowed place",
    "verb_not_in_plan": "the action was not part of the plan",
    "how_not_in_verb": "the action did not fit the planned step",
    "value_not_in_plan": "the value did not come from the request",
    "risk_above_verb": "the action went further than the planned step allows",
    "risk_above_objective": "the action went further than the request allows",
    "risk_above_grant": "the action went further than the permission allows",
    "network_not_granted": "network access is not allowed there",
    "live_session_not_granted": "acting in your open session is not allowed",
    "budget_task": "the task's limits were reached",
    "budget_day": "today's limit of actions was reached",
    "level_unavailable": "no way to act there is available right now",
    "sandbox_unavailable": "the sandbox for commands is not available on your machine",
    "secret_unknown": "a named secret is not stored",
    "secret_not_granted": "the permission does not cover that secret",
    None: "the result did not pass the final check",
}
LIMITATIONS = {
    "same_channel": "The check read the same place that was changed; no second reading confirmed the result.",
    "none": "Nothing read the result back after the change.",
    "unverified": "The request named nothing that could be checked, so the result is unchecked.",
    "undo": "Changes that can be undone are listed under action.undo.",
}


def reason_words(reason: str | None) -> str:
    return REASON_WORDS.get(reason, REASON_WORDS[None])


def sentence(outcome: str, channel: str, objective: str, reason: str | None = None, *, performed: int = 0,
             name: str | None = None) -> str:
    """The one sentence of the answer."""
    if outcome == "verified":
        template = TEMPLATES[("verified", "independent" if channel == "independent" else "same_channel")]
    elif outcome == "refused" and performed:
        template = TEMPLATES["refused_after_steps"]
    else:
        template = TEMPLATES[outcome]
    text = agent_words.words(template, name)
    obj = " ".join((objective or "").split())[:OBJECT_MAX]
    text = text.replace("REASON", reason_words(reason)).replace("COUNT", str(performed))
    return text.replace("OBJECT", obj)                    # last: the objective's own words are never replaced


def build(*, objective: str, outcome: str, channel: str, episode: str | None, steps: int, levels, reason=None,
          performed: int = 0, reflex: bool = False, skill: str | None = None, undo=(), name: str | None = None) -> dict:
    """The act report (see the module docstring)."""
    if outcome not in vocab.EPISODE_OUTCOMES or channel not in vocab.CHANNELS:
        raise ValueError("an outcome and a channel are vocabulary words")
    limitations = []
    if outcome == "verified" and channel != "independent":
        limitations.append(LIMITATIONS["same_channel"])
    elif outcome == "unverified":
        limitations.append(LIMITATIONS["unverified" if channel != "none" else "none"])
    if undo:
        limitations.append(LIMITATIONS["undo"])
    return {"answer": [{"text": sentence(outcome, channel, objective, reason, performed=performed, name=name),
                        "type": "template", "status": "summary", "citations": [], "confidence": None}],
            "sources": [], "limitations": limitations, "live": False,
            "action": {"episode": episode, "outcome": outcome, "channel": channel, "steps": int(steps),
                       "levels": [lv for lv in vocab.LEVELS if lv in set(levels)], "reflex": bool(reflex),
                       "skill": skill, "reason": reason, "undo": list(undo)}}


__all__ = ["LIMITATIONS", "OBJECT_MAX", "REASON_WORDS", "TEMPLATES", "build", "reason_words", "sentence"]
