"""The one table of plain-word reasons (NERVOUS SPEC 10.2 and 16.3; lane N5b, seam B4): the phrase a person reads for
every give-up reason, refusal and provider word an action task can end with or show.

`REASON_WORDS` covers every word of `vocab.GIVE_UP_REASONS`, `vocab.REFUSALS` and `vocab.OTHER_REASONS` (the words
the runner and the providers give that no episode row stores: `place_busy`, `secret_not_typed`, `not started`), and
None (the final check did not pass). `report.py` (the task's answer sentence) and `explain.py` (the causal chain) both
read it, so one reason is said one way everywhere. `reason_words(word)` is the phrase, or the None phrase for a word
not in the table. `check_words(claim)` says one claim of the final check (ruling R-12: what was read, and whether
it was read back, only the text that was written, only the action's own answer, or already so before). Pure:
imports only vocab.
"""

from __future__ import annotations

import re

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
# --- S2b --- ruling R-14: the runner's word when the request names more than one place it could act in
REASON_WORDS["cannot_run"] = ("the place where this would act cannot run commands, so nothing was run and nothing "
                              "was written in place of what a command prints")
REASON_WORDS["place_unclear"] = "more than one place fits the request, so which one was meant is not clear"
# --- v1 N1 --- spec-v1 N-d: something the request names is not in the place (nervous/loop.py `absent_target`)
REASON_WORDS["target_absent"] = "what the request names is not in the place"


# Ruling R-12: what the final check read, one plain sentence per passed goal predicate (report.py and explain.py).
# SUBJECT is the predicate's path, control name or role; VALUE its expected text.
CHECK_WORDS = {
    "file_exists": "the file SUBJECT exists",
    "file_absent": "the file SUBJECT is gone",
    "file_digest": "the file SUBJECT has the expected content",
    "file_contains": "the file SUBJECT holds “VALUE”",
    "url_matches": "the page address matches “VALUE”",
    "exists": "SUBJECT is there",
    "absent": "SUBJECT is not there",
    "state_has": "SUBJECT is in the expected state",
    "value_equals": "SUBJECT shows “VALUE”",
    "text_contains": "SUBJECT shows “VALUE”",
    "field_equals": "the answer's field SUBJECT is “VALUE”",
    "count_delta": "the number of SUBJECT changed as expected",
    "exit_status": "the command ended with status VALUE",
    # ruling R-18 (lane N20): the relations, checked by code against what it read itself
    "moved": "the file SUBJECT holds what VALUE held at the first look and VALUE is gone",
    "copied": "the file SUBJECT holds what VALUE held at the first look and VALUE is still there as it was",
    "moved_each": "each file of SUBJECT the request names is where it was to go with its content",
    "same_text": "the file SUBJECT holds exactly “VALUE”",
    "counted": "the file SUBJECT holds the number of lines with “VALUE” that code counted",
    "sorted_unique": "the file SUBJECT holds the sorted lines, each once, that code read",
    "unique_in_order": "the file SUBJECT holds the lines that code read, each once, in their first order",
    "rows_as_json": "the file SUBJECT holds the table's rows as code read them",
    "column_of": "the file SUBJECT holds the column “VALUE” as code read it",
    "ini_value": "the setting in SUBJECT is “VALUE” and the other settings are as before",
    "record_holds": "the record SUBJECT holds “VALUE”",
    "record_appended": "the record SUBJECT ends with “VALUE” and keeps its earlier text",
    "record_absent": "the record SUBJECT is gone",
}
# Ruling R-18: why a relation of the goal was not checked (vocab.NOT_CHECKED), said after "not checked:"
NOT_CHECKED_WORDS = {
    "not_said": "a value it names is not in the request",
    "not_read": "the reading it needs was refused or could not be made",
    "unreadable": "a file it reads is outside the allowed folder or is not text",
    "too_large": "what it reads is larger than can be read",
    "no_baseline": "nothing was read before acting to compare with",
    "no_reader": "the permission names no tool that only reads",
    "ambiguous": "more than one record, field or reading tool fits",
    "not_parsed": "what it reads is not in the expected form",
    "withheld": "what it reads carries instructions, so it was not used",
    "input_changed": "a file it compares with changed while acting",
    "nothing": "there was nothing for it to check",
    "no_check": "no check covers this part of the request",          # Day 1 package 4 (verify.uncovered)
    # security re-review P4-3: a sort that also drops repeated lines, which the request did not ask
    "drops_repeats": "the check also drops repeated lines, which the request does not ask for",
    # CONTINUAL L21: a folder where the request says a file, or the other way round
    "other_kind": "the request asks for a file and it is a folder, or the other way round",
}


def not_checked_words(item: dict) -> str:
    """One goal relation that was not checked, in plain words (its claim's subject and why); a part of the request no
    check covers (Day 1, `p` "request") in the request's own words."""
    if item.get("p") == "request":
        return f"“{item.get('subject') or ''}” ({NOT_CHECKED_WORDS['no_check']})"
    text = CHECK_WORDS.get(item.get("p"), "a check").replace("SUBJECT", str(item.get("subject") or "it"))
    return "whether " + text.replace("“VALUE”", "the value").replace("VALUE", "the original") + \
        " (" + NOT_CHECKED_WORDS.get(item.get("why"), NOT_CHECKED_WORDS["not_read"]) + ")"
EVIDENCE_WORDS = {
    "read_back": "when read back after the action",
    "composed": "and holds the text that was written; whether that text is right was not checked",
    "acknowledged": "only by the action's own answer",
    "unchanged": "but that was already so before anything was done",
}
# v1 N2 (spec-v1 N-e): an operation acknowledged, a step passed and a goal verified another way are three facts; a
# result no other reading confirmed is said as acted, never as done
NOT_INDEPENDENT = "acted, not checked another way"
# The outcome of an action task in a few words: one table for `nsf nervous explain` and `nsf nervous status`
OUTCOME_WORDS = {"verified": "done and checked", "unverified": "acted, not checked", "failed": "not done",
                 "refused": "refused, nothing was done", "cancelled": "stopped as you asked",
                 "exhausted": "stopped before finishing"}
# n1's schema refusal is stored with the step word `value_not_in_plan` (the step table's closed list); the task's
# reason is then the report-only word SCHEMA_REASON (never stored in a row), said in its own words
SCHEMA_REFUSED = "the arguments were not in the form the tool takes"
SCHEMA_REASON = "schema_refused"
REASON_WORDS[SCHEMA_REASON] = SCHEMA_REFUSED
# D-P5 (owner decision 2026-12-14): a service tool whose risk the permission does not state counts as a change that
# cannot be undone, so it is refused above that; the step keeps its risk word (risk_above_verb, _objective, _grant)
# and the task's reason is the report-only word TOOL_RISK_REASON, which says how the owner states the tool's risk
TOOL_RISK_REFUSED = ("the service's tool has no risk stated in your permission, so it counts as a change that cannot "
                     "be undone; to allow it, state its true risk in the permission (nsf nervous grant service NAME "
                     "--tool-risk TOOL=RISK)")
TOOL_RISK_REASON = "tool_risk_unstated"
REASON_WORDS[TOOL_RISK_REASON] = TOOL_RISK_REFUSED
# What one changing operation did, from its step row's recorded arguments (PATH, TO, TOOL, URL, COMMAND)
OP_WORDS = {
    "write_file": "wrote PATH", "make_dir": "made the folder PATH", "move_path": "moved PATH to TO",
    "remove_path": "moved PATH to the trash", "run": "ran the command COMMAND", "mcp_call": "called the tool TOOL",
    "http_post": "sent to URL", "http_put": "sent to URL", "http_patch": "sent to URL", "http_delete": "deleted at URL",
    "navigate": "opened a page", "click": "pressed a control", "fill": "filled in a field",
    "select_option": "chose an option", "check": "ticked a box", "uncheck": "unticked a box", "press": "pressed a key",
    "do_action": "used a control", "set_text": "set a text", "key_press": "pressed a key", "type_text": "typed text",
    "pointer_click": "clicked", "touch_tap": "tapped", "touch_swipe": "swiped",
}
OP_PERMANENT = "removed PATH for good"
OP_NOT_COMPLETED = " (it did not complete)"
# Why the whole place was not compared before and after (loop.other_changes), said after "was not compared"
PLACE_WHY = {
    "no_listing": "a site, an application or a phone gives no list of everything in it to compare",
    "too_large": "the list of its records is longer than one answer holds",
    "no_baseline": "nothing was listed before acting",
    "no_reader": "the permission names no tool that only reads",
    "not_read": "the listing was refused or could not be made",
    "not_parsed": "the listing was not in a form that could be read",
    "withheld": "the listing carries instructions, so it was not used",
    "ambiguous": "the request names no single record",
    "cut": "the listing of the place was cut at its limit, so what lies past it was not compared",
}


def operation_words(step: dict) -> str | None:
    """What one changing step did, in plain words, from its row (op, args, result); None for a reading step."""
    kind, args = step.get("op"), step.get("args") or {}
    if kind not in OP_WORDS or vocab.OP_BASE_RISK.get(kind) == "observe":
        return None
    text = OP_PERMANENT if kind == "remove_path" and step.get("risk") == "irreversible" else OP_WORDS[kind]
    if kind == "write_file" and isinstance(args.get("change"), str):     # decision O-9: a file's permissions
        text = "made PATH " + {"executable": "executable", "not_executable": "not executable",
                               "read_only": "read-only", "writable": "writable"}.get(args["change"], "-")
    argv = args.get("argv")
    command = " ".join(str(a) for a in argv)[:60] if isinstance(argv, list) else "-"
    slots = {"PATH": "path", "TO": "to", "TOOL": "tool", "URL": "url"}
    text = re.sub(r"\b(PATH|TOOL|TO|URL|COMMAND)\b", lambda m: command if m[1] == "COMMAND" else
                  str(args.get(slots[m[1]]) or "-")[:80], text)
    return text + (OP_NOT_COMPLETED if step.get("result") == "error" else "")


def check_phrase(claim: dict) -> str:
    """What one check (verify.claim) asks, in plain words, without what it rests on (Day 1 package 5: a check that did
    not hold, said to the model after `done` and in the report when a budget ran out)."""
    text = CHECK_WORDS.get(claim.get("p"), "a check held").replace("SUBJECT", str(claim.get("subject") or "it"))
    return text.replace("VALUE", str(claim.get("value") or ""))


def check_words(claim: dict) -> str:
    """One claim of the final check (verify.claim) in plain words: what was checked and what it rests on."""
    text = CHECK_WORDS.get(claim.get("p"), "a check held").replace("SUBJECT", str(claim.get("subject") or "it"))
    return text.replace("VALUE", str(claim.get("value") or "")) + " " + EVIDENCE_WORDS[claim["evidence"]]


def reason_words(reason: str | None) -> str:
    """The phrase of a reason word; the None phrase for any word the table does not hold."""
    return REASON_WORDS.get(reason, REASON_WORDS[None])


def missing() -> set:
    """The reason words of the vocabulary that have no phrase (empty when the table is whole)."""
    return (set(vocab.GIVE_UP_REASONS) | set(vocab.REFUSALS) | set(vocab.OTHER_REASONS)) - set(REASON_WORDS)


__all__ = ["CHECK_WORDS", "EVIDENCE_WORDS", "NOT_CHECKED_WORDS", "NOT_INDEPENDENT", "OP_WORDS", "OUTCOME_WORDS",
           "PLACE_WHY", "REASON_WORDS", "SCHEMA_REASON", "SCHEMA_REFUSED", "TOOL_RISK_REASON", "TOOL_RISK_REFUSED",
           "check_words", "missing",
           "not_checked_words", "operation_words", "reason_words"]
