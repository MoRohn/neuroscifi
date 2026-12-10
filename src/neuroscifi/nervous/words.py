"""The one table of plain-word reasons (NERVOUS SPEC 10.2 and 16.3; lane N5b, seam B4): the phrase a person reads for
every give-up reason, refusal and provider word an action task can end with or show.

`REASON_WORDS` covers every word of `vocab.GIVE_UP_REASONS`, `vocab.REFUSALS` and `vocab.OTHER_REASONS` (the words
the runner and the providers give that no episode row stores: `place_busy`, `secret_not_typed`, `not started`), and
None (the final check did not pass). `report.py` (the task's answer sentence) and `explain.py` (the causal chain) both
read it, so one reason is said one way everywhere. `reason_words(word)` is the phrase, or the None phrase for a word
not in the table. Pure: imports only vocab.
"""

from __future__ import annotations

from . import vocab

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
    "secret_not_typed": "a secret is never typed into your open session",
    "not started": "the service was not started, because nothing had been decided yet",
    None: "the result did not pass the final check",
}


def reason_words(reason: str | None) -> str:
    """The phrase of a reason word; the None phrase for any word the table does not hold."""
    return REASON_WORDS.get(reason, REASON_WORDS[None])


def missing() -> set:
    """The reason words of the vocabulary that have no phrase (empty when the table is whole)."""
    return (set(vocab.GIVE_UP_REASONS) | set(vocab.REFUSALS) | set(vocab.OTHER_REASONS)) - set(REASON_WORDS)


__all__ = ["REASON_WORDS", "missing", "reason_words"]
