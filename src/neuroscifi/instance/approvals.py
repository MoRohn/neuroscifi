"""The owner's standing choices about approvals (owner's request of 2026-12-14): every confirmation or approval the
product asks has a stable type (TYPES, the one registry; docs/guide/APPROVALS.md lists it in plain words). Until the
owner chooses otherwise each ask of a type carries, beside its normal answers, the option SKIP_LABEL; choosing it
answers that ask as approved AND saves the choice, so the next ask of the type is not asked: the code that would
have asked consults choice() and proceeds as approved, writing the same record it would have written for the owner's
answer, marked ALLOWED (plain words, shown wherever that approval is shown).

Authority stays in code. Only the owner on the console or the command line (OWNER_SURFACES) saves or changes a
choice; a phone (whether or not it is marked as the owner's) and voice may answer a single question where they
already could, never this (Refused). A skipped approval widens nothing else: grants, their places, origins and risk
ceilings, budgets and every hard stop still decide what may happen at all; the choice only replaces the one question
the owner would have been asked, and only for the owner's own work: a question about knowledge that rests on research
a phone, an agent, a monitor, curiosity or voice asked for (webcortex.consolidate.rule_may_decide says which research
is the owner's), and a phone's monitor proposal, are asked as before (webcortex.knowledge._standing_choice). A
choice is a row of `approval_choices` (schema 37: type, skip, by, surface, at),
never rewritten; the last row of a type is in force; a forget leaves it, a restore carries the live file's rows
(nervous/record.carry) and an upgrade keeps them. Turning a question back on takes effect at the next ask.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from . import store
from .errors import InstanceError, ValidationError

SKIP_LABEL = "Skip the approval on these going forward"
ALLOWED = "allowed by your standing choice"
OWNER_SURFACES = ("console", "cli")
SURFACE_WORDS = {"console": "the console", "cli": "the command line"}


class Refused(InstanceError):
    """A surface that may not save or change a standing choice tried to (a phone, voice): HTTP 403."""
    http_status = 403


@dataclass(frozen=True)
class ApprovalType:
    name: str           # plain name, as the settings list shows it
    asked: str          # where it is asked
    skipping: str       # what skipping means, in plain words
    undoable: bool      # False: what it allows cannot be undone; the option's own wording says so
    built: bool = True  # False: listed, but the option is not offered (the reason is in `skipping`)


TYPES = {}       # filled below; the order is the settings list's order


def _type(type_id, name, asked, skipping, undoable, built=True):
    TYPES[type_id] = ApprovalType(name, asked, skipping, undoable, built)


# ---- the registry (docs/guide/APPROVALS.md says the same in a table; tests/instance/test_approvals.py keeps them one) -
# Questions in the `pending` table, answered on the console's Questions page or with `nsf resolve`:
_type("knowledge.accept", "Accept as knowledge",
      "a question on Questions: Accept as knowledge «…»? (from a research's conclusion, or Remember by voice)",
      "a conclusion of research you asked on the console or the command line (or of a refresh) is accepted as soon as "
      "it is offered, and Remember by voice needs no confirmation; any other research's conclusion is still asked",
      True)
_type("knowledge.keep", "Keep it as knowledge",
      "a question on Questions when sources, an echo of an earlier answer or a failed prediction dispute a held item",
      "a held item of your own research that your own research or a refresh disputes stays accepted (the dispute is "
      "still recorded with its sources); any other dispute is still asked", True)
_type("knowledge.replace", "Replace what you said before",
      "a question on Questions: You said «…». Does it replace knowledge #N «…»?",
      "a statement of yours that shares its subject with an earlier one replaces it at once; the earlier one is kept "
      "only as an old version", False)
_type("research.proposal", "Run a proposed research",
      "a question on Questions: Curiosity proposes researching «…». Run it?",
      "a proposed research is queued at once, within the daily allowance of research without being asked", False)
_type("monitor.proposal", "Start a monitor a phone proposes",
      "a question on Questions: A paired device proposes monitoring «…». Allow it?",
      "not offered: a standing choice answers only for your own work on the console or the command line, and a "
      "monitor proposal comes from a phone; you always answer this one", True, built=False)
_type("action.continue", "Continue an action that was cut off",
      "the continuation card, and a question on Questions, after an action stopped midway",
      "not offered: an interrupted action never restarts by itself (a rule of the product); you always answer this "
      "one", False, built=False)
# Confirmations the console asks before it does something (its confirmation dialog), and the command line's prompts:
_type("memory.forget", "Forget something",
      "the console's confirmation before forgetting evidence, a dataset, a reading, knowledge, an epoch, a partner, a "
      "camera or something made; voice's Forget",
      "what you ask to forget is forgotten at once", False)
_type("research.discard", "Discard a stopped research",
      "the console's confirmation before Discard on a stopped research",
      "a stopped research and what it kept are forgotten at once", False)
_type("evidence.keep", "Keep evidence for good",
      "the console's confirmation before Keep on an evidence row",
      "an evidence row is kept past its lifetime at once; you can still forget it", True)
_type("monitor.stop", "Stop a monitor",
      "the console's confirmation before Stop on a monitor",
      "a monitor stops at once and cannot be restarted (add a new one instead)", False)
_type("checkpoint.prune", "Prune or rebuild checkpoints",
      "the console's confirmation before pruning or rebuilding checkpoints",
      "older or stale checkpoint archives are deleted at once", False)
_type("node.revoke", "Revoke a research node",
      "the console's confirmation before Revoke on a research node",
      "a node loses its sessions and its key at once; it must enrol again", False)
_type("phone.unpair", "Unpair a phone",
      "the console's confirmation before Unpair on a paired phone or tablet (Add a phone)",
      "a phone is unpaired at once; when it was the last of its pairing, what it said and asked is forgotten", False)
_type("autonomy.on", "Turn on research without being asked",
      "the console's confirmation when you switch autonomous research on; voice's Turn on autonomy",
      "autonomous research switches on at once; you can switch it off", True)
_type("sleep.start", "Start a sleep cycle now",
      "the console's confirmation before Sleep now; `nsf sleep now` at the terminal",
      "a sleep cycle starts at once; you can wake it or cancel it", True)
_type("sleep.on", "Turn sleep on",
      "the console's confirmation when you turn sleep on",
      "sleep is turned on at once; you can turn it off", True)
_type("research.look_up", "Send a look-up from conversation",
      "the question a reply offered to look up (Look it up, or yes), put in the ask box to check and change first",
      "Look it up and yes send the offered question at once; words that only earlier talk holds and the names in "
      "what you said about yourself are still left out", False)
_type("disclosure.send", "Send words that look private",
      "the console's confirmation before Send anyway on a question that looks like it holds private details; voice's "
      "confirmation",
      "a question that looks like it holds private details is sent to the search providers at once", False)
_type("trash.empty", "Empty the trash for good",
      "`nsf nervous trash empty` at the terminal",
      "the trash entries you name are deleted for good at once", False)
_type("trash.put_back", "Put back an earlier version of a file",
      "the console's confirmation before Put back on the Trash page",
      "the earlier content is put back at once; what is in the file now goes to the trash, so it can be restored", True)

def type_of_question(db, pending_id, scope) -> str | None:
    """Which type question `pending_id` of the `pending` table is (None: a question of fact or an informational one,
    never skipped), from what the code that opened it recorded, never from its words (they quote web pages, so a page
    could choose the type: review of 2026-12-14). A question about a knowledge item is the offer to accept it when the
    item records it as its question (consolidate offers a candidate so, web_knowledge.pending_id), else a dispute of a
    held item (an echo, a contradiction, a failed prediction); None when there is no such item. The others are known
    by their scope."""
    scope = scope or ""
    if scope.startswith("web:knowledge:"):
        ident = scope[len("web:knowledge:"):]
        found = db.execute("SELECT pending_id FROM web_knowledge WHERE id=?", (int(ident),)).fetchone() \
            if ident.isdigit() else None
        if found is None:
            return None
        return "knowledge.accept" if found[0] == pending_id else "knowledge.keep"
    for prefix, type_id in (("web:replaces:", "knowledge.replace"), ("web:research:", "research.proposal"),
                            ("web:monitor:", "monitor.proposal")):
        if scope.startswith(prefix):
            return type_id
    return None


def require_type(type_id) -> ApprovalType:
    found = TYPES.get(type_id) if isinstance(type_id, str) else None
    if found is None:
        raise ValidationError(f"no type of approval {type_id!r} (types: {', '.join(TYPES)})")
    return found


def skip_label(type_id) -> str:
    """The option's words for this type: SKIP_LABEL, and for a type whose effect cannot be undone one short clause
    that says so."""
    kind = require_type(type_id)
    return SKIP_LABEL if kind.undoable else f"{SKIP_LABEL} (what it allows cannot be undone)"


def _present(db) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='approval_choices'").fetchone() \
        is not None


def choice(db, type_id) -> dict | None:
    """The choice in force for a type: {type, skip, by, surface, at} (the last row), or None when the owner never
    chose (the question is asked)."""
    if not _present(db):
        return None
    row = db.execute("SELECT type, skip, by, surface, at FROM approval_choices WHERE type=? ORDER BY id DESC LIMIT 1",
                     (type_id,)).fetchone()
    return None if row is None else dict(zip(("type", "skip", "by", "surface", "at"), row)) | {"skip": bool(row[1])}


def skipped(db, type_id) -> dict | None:
    """The choice in force when the owner chose to skip this type's question (and the type is one the option is built
    for), else None: the code that would have asked asks."""
    kind = TYPES.get(type_id)
    if kind is None or not kind.built:
        return None
    found = choice(db, type_id)
    return found if found and found["skip"] else None


def offered(db, type_id) -> dict | None:
    """What an ask of this type carries for the option: {type, name, label} while the owner has not chosen to skip it
    (every ask until then), else None. None for a type the option is not built for."""
    kind = TYPES.get(type_id)
    if kind is None or not kind.built or skipped(db, type_id):
        return None
    return {"type": type_id, "name": kind.name, "label": skip_label(type_id)}


def choose(db, type_id, skip: bool, surface, now) -> dict:
    """Record the owner's choice for a type: skip its question from now on (skip=True) or ask each time (False).
    Only OWNER_SURFACES may; any other surface is Refused and nothing is written. Repeating the choice in force
    writes nothing. Caller may hold a transaction; otherwise one is taken."""
    kind = require_type(type_id)
    if surface not in OWNER_SURFACES:
        raise Refused("Only you, on the console or the command line, can turn an approval off or on again; "
                      "this device can answer the question once")
    if not isinstance(skip, bool):
        raise ValidationError("skip must be true or false")
    if skip and not kind.built:
        raise ValidationError(f"The approval {type_id!r} cannot be skipped: {kind.skipping}")

    def body(db):
        current = choice(db, type_id)
        if (current["skip"] if current else False) == skip:
            return current
        db.execute("INSERT INTO approval_choices(type, skip, by, surface, at) VALUES(?,?,?,?,?)",
                   (type_id, int(skip), "owner", surface, now))
        store.bump_state_version(db)
        return choice(db, type_id)
    if db.in_transaction:
        return body(db)
    with store.write(db):
        return body(db)


def _day(at) -> str:
    return datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%d")


def state_words(found) -> str:
    """'ask each time', or 'skipped since DATE on SURFACE'."""
    if not found or not found["skip"]:
        return "ask each time"
    return f"skipped since {_day(found['at'])} on {SURFACE_WORDS.get(found['surface'], found['surface'])}"


def listing(db) -> list[dict]:
    """Every type in registry order with its state: {type, name, asked, skipping, undoable, built, skip, label (the
    option's words; None where it is not offered), allowed (the mark a record carries), state, since, surface}."""
    out = []
    for type_id, kind in TYPES.items():
        found = choice(db, type_id) if kind.built else None
        skip = bool(found and found["skip"])
        out.append({"type": type_id, "name": kind.name, "asked": kind.asked, "skipping": kind.skipping,
                    "undoable": kind.undoable, "built": kind.built, "skip": skip,
                    "label": skip_label(type_id) if kind.built else None, "allowed": allowed_note(type_id),
                    "state": state_words(found) if kind.built else "always asked",
                    "since": found["at"] if skip else None, "surface": found["surface"] if skip else None})
    return out


SKIP_WORD = "skip"      # the answer a terminal prompt takes for the option


def terminal_option(type_id) -> str:
    """The line a terminal prompt shows before its question while the option is offered."""
    return f"{skip_label(type_id)}: answer {SKIP_WORD}."


def at_terminal(db, type_id, now, ask):
    """A terminal prompt of `type_id`: ("standing", None) when the owner's standing choice answers it (ask is not
    called), ("skip", None) when the owner answered SKIP_WORD (the choice is saved, surface "cli"; go ahead), else
    ("asked", the answer as typed) for the caller to judge. `ask()` prints the question and returns the answer."""
    if skipped(db, type_id):
        return "standing", None
    answer = ask()
    if answer.strip().lower() == SKIP_WORD:
        choose(db, type_id, True, "cli", now)
        return "skip", None
    return "asked", answer


def allowed_note(type_id) -> str:
    """The words a record carries when a standing choice answered in the owner's place."""
    name = TYPES[type_id].name
    return f"{ALLOWED} ({name[0].lower()}{name[1:]})"
