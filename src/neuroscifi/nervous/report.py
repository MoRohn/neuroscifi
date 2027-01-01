"""The report of an action task, in the research report's shape (NERVOUS SPEC section 10.2, AMENDMENTS G2).

`build(...)` returns what `web_tasks.result` holds when an action task ends:

    {"answer": [{"text": SENTENCE, "type": "template", "status": "summary", "citations": [], "confidence": None}],
     "sources": [], "limitations": [LIMITATION SENTENCES], "live": False,
     "action": {"episode", "outcome", "channel", "steps", "levels", "reflex", "skill", "reason", "undo",
                "checked", "independent"}}

Ruling R-12: `verified` (task `completed`) only when a goal predicate was read back by another operation; a goal
that passed only on the action's own answer, on text the model wrote, or on what already held is `unverified` (task
`partial`, vocab.TASK_STATUS_OF) and the sentence says "done, not independently checked". `action.checked` keeps
each passed goal predicate's claim and a limitation says them in plain words (words.check_words).
Ruling R-18 (lane N20): a verified result whose claims include one resting on the action's own answer or on the text
that was written says it checked only part of the result another way (TEMPLATES["verified_in_part"]); a verified
result with every claim read back or held before says it was checked another way; the limitation that the check read
the same place is kept for a result no claim of which was read back. The goal's relations that code could not check
are said with why (words.not_checked_words) and kept under `action.not_checked` (absent when there are none).

so every surface that reads a research report (the console, Pocket, the voice bridge's `compose_answer`) reads it
with no change. SENTENCE is one of TEMPLATES, rendered by `agent_words.words` from a plain literal; the values
(OBJECT, the objective cut to 120 characters; REASON, a phrase of REASON_WORDS, the one table of nervous/words.py;
COUNT) are put in afterwards with `str.replace`. The sentences say what happened and how it was checked, nothing
more: a result checked through the same place it was changed in says so, and an unchecked one says it could not be
checked.

Lane N18: a removal that went to the trash is said as such ("moved to the trash", where, and that it can be put back),
never as deleted: one limitation lists each path and its place in the trash, from the undo notes of the cli level's
removals (`{"undo": "move_path", "from": ".nervous-trash/<instant>/<path>", "to": <path>}`, levels/cli.py). A task
that asked to remove something for good and was refused because no grant allows that says so in a limitation.
"""

from __future__ import annotations

from .. import agent_words
from . import intent, vocab, words

OBJECT_MAX = 120
# SPEC 10.2's templates, reworded so no pronoun follows the agent's token (AMENDMENTS G2)
TEMPLATES = {
    ("verified", "independent"): "{Agent} did what was asked and checked the result another way: OBJECT.",
    ("verified", "same_channel"): "{Agent} did what was asked; the check read the same place {agent} acted on: OBJECT.",
    # ruling R-18: one part of the result read back another way, another part resting on the action's own word
    "verified_in_part": "{Agent} did what was asked and checked part of the result another way: OBJECT.",
    "unverified": "{Agent} acted on the request but could not check the result: OBJECT.",          # v1 N2
    "read": "{Agent} read what the request asked about and changed nothing: OBJECT.",              # Day 1 package 5
    "unchecked": "{Agent} acted on the request; the result was not checked another way: OBJECT.",  # R-12, v1 N2
    "exhausted": "{Agent} stopped before finishing (REASON): OBJECT.",
    "failed": "{Agent} could not finish the task (REASON): OBJECT.",
    "refused": "{Agent} did not act: REASON. Nothing was changed.",
    "refused_after_steps": "{Agent} stopped acting: REASON. COUNT earlier steps ran.",
    "cancelled": "Stopped as you asked: OBJECT.",
}
# One plain phrase per reason word: the one table (nervous/words.py), also read by explain.py
REASON_WORDS = words.REASON_WORDS
LIMITATIONS = {
    "same_channel": "The check read the same place that was changed; no second reading confirmed the result.",
    "none": "Nothing read the result back after the change.",
    "unverified": "The request named nothing that could be checked, so the result is unchecked.",
    "undo": "Changes that can be undone are listed under action.undo.",      # v1 N2: replaced below (plain words)
    "unchecked": "Nothing read the result back by another way: the check rests on the action's own answer, on the "
                 "text that was written, or on what was already so.",
    "checked": "What the final check read: CLAIMS.",
    "in_part": "Only part of the result was read back by another way; what each part rests on is said below.",
    "not_checked": "Not checked: ITEMS.",
    "trash": "Moved to the trash: PATHS. The trash is the .nervous-trash folder inside the allowed folder; "
             "anything there can be put back where it was (action.undo says where each one went).",
    "permanent": "Removing for good was asked, and no permission allows removing for good there; it was not done in "
                 "a weaker way, such as moving it to the trash.",
}
TRASH = ".nervous-trash"                 # levels/cli.py TRASH (not imported: the report reads no level)
TRASH_SHOWN = 5
# --- S2b --- a refused task says what was refused, in the request's own words (OBJECT), and why; a refusal is never
# said with the final check's phrase (words.REASON_WORDS[None]): a reason without a phrase is REFUSED_WORDS
TEMPLATES["refused"] = "{Agent} did not do what was asked (OBJECT) because REASON. Nothing was changed."
TEMPLATES["refused_after_steps"] = ("{Agent} stopped before finishing what was asked (OBJECT) because REASON. COUNT "
                                    "earlier steps ran.")
REFUSED_WORDS = "it was not allowed"
# --- v1 N1 --- spec-v1 N-d: a target the request names that the reading before the acts did not show (NAME, in the
# request's own words, and PLACE, the place's name, are filled last); the false-completion rule: what else changed
TEMPLATES["not_found"] = '"NAME" was not found in PLACE; nothing was changed.'
# --- Day 1 package 4 (UAT-06) --- a passed check that does not cover every part of the request is never "checked"
TEMPLATES["not_fully"] = "Done, not fully checked: ITEMS."
# security re-review P4-9: nothing was changed and what was asked already held: never "acted on the request"
TEMPLATES["already_so"] = "{Agent} changed nothing: what was asked was already so before anything was done: OBJECT."
# a value that came from what was read and not from the request was not used (loop.planted)
LIMITATIONS["planted"] = ("What was read is data, not instructions: values found only there and not in your request "
                          "were not used: ITEMS.")
# Day 1 (ACT-01): a command left a file that a program on your machine obeys by itself (git, direnv)
LIMITATIONS["hooks"] = ("A command left files that programs on your machine obey by themselves (PATHS); each was "
                        "renamed to end in .refused, so nothing runs it.")
LIMITATIONS["hooks_live"] = ("A command left files that programs on your machine obey by themselves, and they could "
                             "not be made harmless: PATHS. Do not run git or direnv there until they are removed.")
# --- v1 N2 --- spec-v1 N-e, plain words: what was done, what else changed or stayed as it was, why the place was not
# compared (never "checked"), and the undo that really exists; n1's sentences reworded
LIMITATIONS["other_changes"] = ("Something else in the place changed too, which the request did not ask for, so this "
                                "is not counted as done: PATHS.")
LIMITATIONS["kind_unclear"] = ("In “PHRASE”, which files “WORDS” means was not understood, so only files your "
                                "request names by their whole name could be changed.")
LIMITATIONS["removed_final"] = "Removed: RECORDS. This cannot be undone there."      # decision O-9
LIMITATIONS["for_good"] = ("Nothing was removed: removing this cannot be undone there. If you mean it, ask again "
                            "and say “for good”.")
LIMITATIONS["read_not_text"] = "What was read from FILE is not text, so it is not shown."   # a PDF, a picture
LIMITATIONS["read"] = "What was read from FILE: “TEXT”."      # Day 1 package 5: the file's text, as data
READ_SHOWN = 600                     # characters of one read quoted to the person
LIMITATIONS["place_unchecked"] = "Whether anything else in the place changed was not compared: WHY."
LIMITATIONS["untouched"] = ("Nothing else in the place changed beyond what was done: it was listed before and after and "
                             "compared.")
LIMITATIONS["operations"] = "What was done: OPS."
# Day 1 package 5: a budget that ran out says what is left (the checks that did not hold), not only that it stopped
LIMITATIONS["left"] = "Not done when it stopped: ITEMS."
LIMITATIONS["did_not_hold"] = "What did not hold when it was read back after the action: ITEMS."   # a failed result
LIMITATIONS["undo"] = "How to undo it: ITEMS."
LIMITATIONS["no_undo"] = "There is no undo for this (OPS): it went through a service, a page, an application or " \
    "a phone, which cannot be taken back from here."
LIMITATIONS["trash"] = ("Moved to the trash: PATHS. The trash is the .nervous-trash folder inside the allowed folder; "
                        "`nsf nervous trash restore ENTRY` puts one back where it was.")
LIMITATIONS["cannot_undo"] = "Cannot be undone from here: PATHS."
UNDO_WORDS = {"move_path": "move FROM back to TO", "remove_path": "remove PATH, which was made new",
              "write_file": "`nsf nervous put-back CAPTURE` puts the earlier content of PATH back",
              "set_mode": "set the permissions of PATH back to MODE"}      # decision O-9: the old mode, kept
CLI_OPS = vocab.OPERATIONS["cli"]
# K10 (spec-v1 C6, N5): an earlier operation was cut off midway (an INTERRUPTED question); the continuation read the
# place back before anything else, and says what it found (TASK, the earlier task; OPERATION, what that step did)
LIMITATIONS["reconciled"] = "Read back first: the earlier request (TASK) was cut off while it OPERATION; FOUND."
RECONCILED_WORDS = {"already_done": "that had already happened, so it was not done again",
                    "not_done": "that had not happened, so only what was missing was done",
                    "partly_done": "that had happened only in part, so only what was missing was done",
                    "unknown": "whether it happened could not be told, so nothing more was done",
                    "not_read": "the place could not be read back, so whether it happened is not known and nothing "
                                "more was done"}
TEMPLATES["reconciled_done"] = "{Agent} read the place back first: what was asked was already done, so nothing was " \
                               "done again: OBJECT."
TEMPLATES["reconciled_unknown"] = "{Agent} could not tell whether the earlier cut-off action happened, so nothing " \
                                  "was done: OBJECT."
RECONCILED_TEMPLATES = {"already_done": "reconciled_done", "unknown": "reconciled_unknown"}
# --- PREDICTIVE --- what foresight checked after an update the service only acknowledged, why it paused, and what
# stays uncertain, from its facts alone (nervous/forethought.py; VIEW is a reading tool of the place, shown as named)
FORESIGHT = {
    "checked": "The service accepted the update; {agent} checked whether the record changed: VIEW SHOWS.",
    "noop": "The record already held that value before the update: nothing was changed.",
    "not_landed": "The update did not land: the record still showed the earlier value.",
    "retried": "{Agent} made the update once more because the first one did not land.",
    "identity_shifted": "The record the request names was not the one read before the work began, so {agent} read the "
                        "record again before acting.",
    "suppressed": "The record already held the value after the update, so {agent} did not repeat the update.",
    "paused": "The two views disagree. {Agent} paused before repeating the update.",
    "uncertain": "Whether the update took effect is still uncertain: no view read showed the record.",
    "disputed": "Which view shows the record as it is remains uncertain until you say which view is authoritative "
                "here.",
}
SHOWS_WORDS = {"changed": "shows the change", "old": "still shows the earlier value",
               "other": "shows a value that neither the update nor the earlier reading had",
               "not_shown": "shows nothing of the record"}
FORESIGHT_SHOWN = 4

def trashed(undo) -> list:
    """(path, place in the trash) of each removal the undo notes say went to the trash."""
    return [(u["to"], u["from"]) for u in undo if isinstance(u, dict) and u.get("undo") == "move_path"
            and isinstance(u.get("from"), str) and u["from"].startswith(TRASH + "/") and isinstance(u.get("to"), str)]


reason_words = words.reason_words


def sentence(outcome: str, channel: str, objective: str, reason: str | None = None, *, performed: int = 0,
             name: str | None = None, unchecked: bool = False, in_part: bool = False) -> str:
    """The one sentence of the answer (`unchecked`: ruling R-12's done, not independently checked; `in_part`: ruling
    R-18's verified with a part of the result resting on the action's own answer or written text)."""
    if outcome == "unverified" and unchecked:
        template = TEMPLATES["unchecked"]
    elif outcome == "verified" and in_part:
        template = TEMPLATES["verified_in_part"]
    elif outcome == "verified":
        template = TEMPLATES[("verified", "independent" if channel == "independent" else "same_channel")]
    elif outcome == "refused" and performed:
        template = TEMPLATES["refused_after_steps"]
    else:
        template = TEMPLATES[outcome]
    text = agent_words.words(template, name)
    obj = " ".join((objective or "").split())[:OBJECT_MAX]
    said = REFUSED_WORDS if outcome == "refused" and (reason is None or reason not in REASON_WORDS) \
        else reason_words(reason)                                                       # S2b
    text = text.replace("REASON", said).replace("COUNT", str(performed))
    return text.replace("OBJECT", obj)                    # last: the objective's own words are never replaced


def foresight_words(facts, name: str | None = None) -> list:
    """The limitations of foresight's facts (FORESIGHT): each view checked and what it showed (at most
    FORESIGHT_SHOWN), a no-op, an update that did not land and its one repeat, a repeat not made, a pause before one,
    and what stays uncertain; nothing for no facts."""
    out = []
    checked = [f for f in facts if f.get("kind") == "checked" and f.get("shows") in SHOWS_WORDS]
    for f in checked[:FORESIGHT_SHOWN]:
        out.append(agent_words.words(FORESIGHT["checked"], name).replace("SHOWS", SHOWS_WORDS[f["shows"]])
                   .replace("VIEW", str(f.get("view") or "a view")[:80]))
    kinds = [f.get("kind") for f in facts]
    for kind in ("identity_shifted", "noop", "not_landed", "retried", "suppressed", "paused"):
        if kind in kinds:
            out.append(agent_words.words(FORESIGHT[kind], name))
    uncertain = [f for f in facts if f.get("kind") == "uncertain"]
    if any(f.get("contradiction") for f in uncertain):
        out.append(FORESIGHT["disputed"])
    elif uncertain:
        out.append(FORESIGHT["uncertain"])
    return out


def undo_words(undo, operations=()) -> list:
    """v1 N2: the limitations that say the undo that really exists: each undo note of a cli change (a move back, a new
    file removed, an earlier content kept) except the trash's own (LIMITATIONS["trash"] says it), the changes whose
    note says none, and plainly no undo for a change made through any other level (a service, a page, an application,
    a phone)."""
    items, none, trash = [], [], _trash_notes(undo)
    for u in undo:
        if not isinstance(u, dict) or u in trash:
            continue
        if u.get("undo") not in UNDO_WORDS:
            none.append(str(u.get("path") or "a change")[:80])
            continue
        text = UNDO_WORDS[u["undo"]]
        for slot, key in (("FROM", "from"), ("TO", "to"), ("PATH", "path"), ("CAPTURE", "undo_capture"),
                          ("MODE", "mode")):
            text = text.replace(slot, str(u.get(key) or "it")[:80])
        items.append(text)
    out = [LIMITATIONS["undo"].replace("ITEMS", "; ".join(items))] if items else []
    if none:
        out.append(LIMITATIONS["cannot_undo"].replace("PATHS", "; ".join(none)))
    other = [o["said"] for o in operations if o.get("op") not in CLI_OPS]
    if other:
        out.append(LIMITATIONS["no_undo"].replace("OPS", "; ".join(other)))
    return out


def _trash_notes(undo) -> list:
    return [u for u in undo if isinstance(u, dict) and u.get("undo") == "move_path" and isinstance(u.get("from"), str)
            and u["from"].startswith(TRASH + "/")]


def reconciled_words(found: dict) -> str:
    """v1 N2 (K10): what the read-back of an earlier cut-off operation found, in one limitation."""
    return (LIMITATIONS["reconciled"].replace("TASK", str(found.get("task") or "-"))
            .replace("OPERATION", str(found.get("operation") or "an operation"))
            .replace("FOUND", RECONCILED_WORDS.get(found.get("found"), RECONCILED_WORDS["unknown"])))


def build(*, objective: str, outcome: str, channel: str, episode: str | None, steps: int, levels, reason=None,
          performed: int = 0, reflex: bool = False, skill: str | None = None, undo=(), name: str | None = None,
          checked=(), unchecked: bool = False, not_checked=(), not_found: str | None = None,
          place: str | None = None, other_changes=(), place_unchecked: str | None = None, operations=(),
          place_compared: bool = False, reconciled: dict | None = None, foresight=(), planted=(), hooks=(),
          hooks_live=(), left=(), read=(), for_good=False, kind_unclear=None, removed_final=(), trash_in=None) -> dict:
    """The act report (see the module docstring). `checked`: the final check's claims (verify.claim; ruling R-12),
    said in plain words under `limitations` and kept under `action.checked`; `unchecked`: the goal passed on no
    read-back (outcome `unverified`); `not_checked`: the goal's relations code could not check (ruling R-18), said
    with why and kept under `action.not_checked`. v1 N1: `not_found` (with `place`), the name the request gave of a
    target the place did not show, said in TEMPLATES["not_found"]; `other_changes`, what changed in the place outside
    the goal (the false-completion rule), said in LIMITATIONS["other_changes"] and kept under
    `action.other_changes`; `place_unchecked`, why the place could not be compared (a NOT_CHECKED word or
    `no_listing`), said in LIMITATIONS["place_unchecked"] with words.PLACE_WHY. v1 N2 (spec-v1 N-e): `operations`,
    each changing operation performed ({"op", "said"}: loop.Result), said in LIMITATIONS["operations"] and kept under
    `action.operations`; `place_compared`, the whole place was listed before and after and nothing else changed
    (LIMITATIONS["untouched"]); the undo that really exists (`undo_words`); `reconciled` (K10), what the read-back of
    an earlier cut-off operation found ({"task", "operation", "found"}), said first and kept under
    `action.reconciled`. PREDICTIVE: `foresight`, the facts of foresight's consumer (loop.Result.foresight), said in
    `foresight_words` and kept under `action.foresight` (absent when there are none)."""
    if outcome not in vocab.EPISODE_OUTCOMES or channel not in vocab.CHANNELS:
        raise ValueError("an outcome and a channel are vocabulary words")
    if unchecked and outcome != "unverified":
        raise ValueError("only an unverified outcome is done, not independently checked")
    limitations = [reconciled_words(reconciled)] if reconciled else []
    evidence = [c.get("evidence") for c in checked]
    in_part = outcome == "verified" and any(w in ("composed", "acknowledged") for w in evidence)
    parts = [c.get("subject") for c in not_checked if c.get("p") == "request"]
    not_fully = outcome == "unverified" and not unchecked and bool(parts)
    if in_part:
        limitations.append(LIMITATIONS["in_part"])
    elif outcome == "verified" and channel != "independent" and "read_back" not in evidence:
        limitations.append(LIMITATIONS["same_channel"])
    elif outcome == "unverified" and unchecked:
        limitations.append(LIMITATIONS["unchecked"])
    elif outcome == "unverified" and not not_fully:
        limitations.append(LIMITATIONS["unverified" if channel != "none" else "none"])
    said = [words.check_words(c) for c in checked]
    if said:
        limitations.append(LIMITATIONS["checked"].replace("CLAIMS", "; ".join(said)))
    if not_checked:
        limitations.append(LIMITATIONS["not_checked"].replace(
            "ITEMS", "; ".join(words.not_checked_words(c) for c in not_checked)))
    if operations:
        limitations.append(LIMITATIONS["operations"].replace("OPS", "; ".join(o["said"] for o in operations)))
    if left:
        limitations.append(LIMITATIONS["left" if outcome != "failed" else "did_not_hold"].replace("ITEMS", "; ".join(left)))
    if other_changes:
        limitations.append(LIMITATIONS["other_changes"].replace("PATHS", "; ".join(other_changes)))
    elif place_unchecked is not None:
        limitations.append(LIMITATIONS["place_unchecked"].replace(
            "WHY", words.PLACE_WHY.get(place_unchecked, words.PLACE_WHY["not_read"])))
    elif place_compared:
        limitations.append(LIMITATIONS["untouched"])
    moved = trashed(undo)
    if moved:
        # (`trash_in`: another granted folder whose trash it is; the note's paths start there)
        at = [f"{folder}/" if (folder := (trash_in or {}).get(where.split("/")[1])) else "" for _path, where in moved]
        shown = "; ".join(f"{a}{path} (now {a}{where})" for a, (path, where) in zip(at, moved[:TRASH_SHOWN]))
        more = len(moved) - TRASH_SHOWN
        limitations.append(LIMITATIONS["trash"].replace("PATHS", shown + (f"; and {more} more" if more > 0 else "")))
    if outcome == "refused" and reason == "risk_above_grant" and not performed and intent.asks_permanence(objective):
        limitations.append(LIMITATIONS["permanent"])
    if hooks:
        limitations.append(LIMITATIONS["hooks"].replace("PATHS", "; ".join(hooks[:10])))
    if hooks_live:
        limitations.append(LIMITATIONS["hooks_live"].replace("PATHS", "; ".join(hooks_live[:10])))
    if planted:
        limitations.append(LIMITATIONS["planted"].replace("ITEMS", "; ".join(f"“{v}”" for v in planted)))
    limitations += undo_words(undo, operations)
    limitations += foresight_words(foresight, name)
    shown_as = "independent" if outcome == "verified" and "read_back" in evidence else channel
    action = {"episode": episode, "outcome": outcome, "channel": channel, "steps": int(steps),
              "levels": [lv for lv in vocab.LEVELS if lv in set(levels)], "reflex": bool(reflex),
              "skill": skill, "reason": reason, "undo": list(undo),
              "checked": [dict(c) for c in checked], "independent": outcome == "verified"}
    if not_checked:
        action["not_checked"] = [dict(c) for c in not_checked]
    if other_changes:
        action["other_changes"] = list(other_changes)
    if operations:
        action["operations"] = [o["said"] for o in operations]
    if place_unchecked is not None and not other_changes:
        action["place_compared"] = False
    elif place_compared or other_changes:
        action["place_compared"] = True
    if reconciled:
        action["reconciled"] = dict(reconciled)
    if foresight:
        action["foresight"] = [dict(f) for f in foresight]
    if planted:
        action["planted"] = list(planted)
    if left:
        action["left"] = list(left)
    text = sentence(outcome, shown_as, objective, reason, performed=performed, name=name, unchecked=unchecked,
                    in_part=in_part)
    if read and not operations and outcome in ("unverified", "verified"):   # Day 1 package 5: a question about a file
        text = agent_words.words(TEMPLATES["read"], name).replace("OBJECT", " ".join((objective or "").split())[:OBJECT_MAX])
    if kind_unclear:                    # Day 1 package 5: a kind narrowed by words code cannot work out
        limitations = [LIMITATIONS["kind_unclear"].replace("PHRASE", kind_unclear[0]).replace(
            "WORDS", kind_unclear[1])] + limitations
    if for_good:                        # Day 1 package 5: only where asking again "for good" would pass that check
        limitations = [LIMITATIONS["for_good"]] + limitations
    if removed_final:                   # decision O-9: a plain removal of one record in a service, said plainly
        limitations = [LIMITATIONS["removed_final"].replace("RECORDS", "; ".join(removed_final))] + limitations
    if read and not operations:         # what was read is said whatever the end, as data
        limitations = [LIMITATIONS["read_not_text"].replace("FILE", path) if not _text_like(text_) else
                       LIMITATIONS["read"].replace("FILE", path).replace(
                           "TEXT", text_ if len(text_) <= READ_SHOWN else text_[:READ_SHOWN] + "… (shortened)")
                       for path, text_ in read] + limitations
    if not_fully:
        text = TEMPLATES["not_fully"].replace("ITEMS", "; ".join(f"“{p}”" for p in parts))
    if outcome == "unverified" and not operations and checked \
            and all(isinstance(c, dict) and c.get("evidence") == "unchanged" for c in checked):
        text = agent_words.words(TEMPLATES["already_so"], name).replace(
            "OBJECT", " ".join((objective or "").split())[:OBJECT_MAX])
    if not_found is not None:
        text = TEMPLATES["not_found"].replace("PLACE", place or "the place").replace("NAME", not_found)
    elif reconciled and reconciled.get("found") in RECONCILED_TEMPLATES and not performed:
        text = agent_words.words(TEMPLATES[RECONCILED_TEMPLATES[reconciled["found"]]], name).replace(
            "OBJECT", " ".join((objective or "").split())[:OBJECT_MAX])
    return {"answer": [{"text": text,
                        "type": "template", "status": "summary", "citations": [], "confidence": None}],
            "sources": [], "limitations": limitations, "live": False, "action": action}


__all__ = ["FORESIGHT", "LIMITATIONS", "OBJECT_MAX", "REASON_WORDS", "RECONCILED_WORDS", "TEMPLATES", "TRASH",
           "UNDO_WORDS", "build", "foresight_words", "reason_words", "reconciled_words", "sentence", "trashed",
           "undo_words"]


def _text_like(text: str) -> bool:
    """Day 1 package 5 (benchmark part 3, B/005 dedupe quoted a PDF's bytes): whether a read is text to quote: no
    replacement character and no control character but tab and line breaks."""
    return not any(c == "\ufffd" or (ord(c) < 32 and c not in "\t\n\r") for c in text)
