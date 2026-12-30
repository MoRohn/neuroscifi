"""One forget for every surface (console, Pocket, voice, knowledge, the command line): `forget()`.

A forget takes what was named (an exchange, a person's conversations, a research question, a knowledge item, a project's
name), then everything any store holds that carries it, then the checkpoint archives that hold it, and says in plain words
what was done and what remains.

1. What was named, and in the same transaction what every registered holder finds of it (`Holder.find`, `Holder.remove`).
   The built-in holder is the conversation itself: every later exchange of the same person whose words, or the reply's,
   repeat what was forgotten (a name, a number or three words the forgotten words brought into the conversation), with
   what was learned from it. Another store joins with `register(Holder(...))`.
2. The archives (`settle`): each archive the forget made stale is rewritten in place without it, and those a rewrite
   cannot fix are deleted and replaced by one new checkpoint (checkpoints.after_forget). The stale marks are written in
   the forget's own transaction, so a forget killed before its archives were rewritten is finished by `settle` at the
   next start (console start) or by any later forget, also one that finds nothing left to forget.
3. The words (`result["said"]`): what was forgotten, what happened to the archives, and `result["remains"]`: what is kept
   on purpose or could not be reached, each a plain sentence.

Ids a holder removes are kept, payload-free, in dialogue_forgotten, so a restored or rewritten copy of an older archive
removes them too (dialogue/store.carry calls each holder's `replay`)."""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Callable

from . import store
from .errors import InstanceError, NotFound, ValidationError

KINDS = ("exchange", "conversations", "research", "knowledge", "project")


@dataclass(frozen=True)
class Subject:
    """What is being forgotten, as a holder sees it."""
    kind: str                 # one of KINDS
    target: str               # what was named: an exchange's id, a task id, a knowledge id, a project name, a person
    person: str               # whose conversation it belongs to: dialogue.store.OWNER or a Pocket family's digest
    words: tuple = ()         # the forgotten words: what the person said, the question, the statement, the name
    since: float = 0.0        # when it was said: a holder looks at what came at or after this instant
    turns: tuple = ()         # ids of the exchanges forgotten with it, so a holder can follow what it made from them


@dataclass(frozen=True)
class Holder:
    """A store that may hold something of what is forgotten.

    find(db, subject) -> list of ids          what it holds that carries the subject (read only)
    remove(db, ids, now) -> int               remove those rows; the caller owns the transaction; returns rows removed
    remains(db, subject) -> str | None        a plain sentence on what it keeps of the subject on purpose, else None
    replay(copy, gone) -> int                 remove the rows whose ids are in `gone` from a restored or rewritten copy
                                              (None: the store has no rows of its own in an archive)"""
    name: str
    find: Callable
    remove: Callable
    remains: Callable | None = None
    replay: Callable | None = None


_HOLDERS: dict = {}


def register(holder: Holder) -> None:
    """Add a store to every forget (by name: registering the same name again replaces it)."""
    if not isinstance(holder, Holder) or not holder.name:
        raise ValidationError("a holder needs a name, find and remove")
    _HOLDERS[holder.name] = holder


def holders() -> tuple:
    return tuple(_HOLDERS.values())


# ---- the built-in holder: later exchanges that repeat what was forgotten -------------------------------------------

_WORD = re.compile(r"[^\W_][\w'’-]*")
_STARTS = re.compile(r"(?:^|[.!?:;\"“(\n]\s*)$")
SHARED_WORDS = 2          # this many words the forgotten words brought in, shared, make an exchange a repetition
# Common or public words: shared alone or with one other word they never make a repetition ("Is Friday a bank holiday?"
# repeats nothing of "I'm off to Leeds on Friday")
COMMON = frozenset("""monday tuesday wednesday thursday friday saturday sunday january february march april june july
    august september october november december today tonight tomorrow yesterday morning afternoon evening night week
    weekend weeks month months year years day days time times now soon later last next ago always never sometimes
    usually yes thanks thank please sorry okay good great nice fine bad lot lots thing things something anything
    nothing everything someone people way back going want know think see say tell told ask make made take took come
    came went let lets feel felt look looked well better best""".split())


def _words(text) -> tuple:
    """(content words, specific words) of `text`, lowercase. Specific: a name written with a capital inside a sentence,
    or a word with a digit."""
    from ..dialogue import route
    text = text or ""
    content = route.tokens(text)
    specific = set()
    for m in _WORD.finditer(text):
        w, low = m.group(0), m.group(0).lower()
        if low not in content:
            continue
        if any(c.isdigit() for c in w) or (w[0].isupper() and not _STARTS.search(text[:m.start()])):
            specific.add(low)
    return content, specific


def brought_in(subject, earlier_texts) -> tuple:
    """(words, carrying words, names) the forgotten words brought into this conversation, less those said before.
    Words: their content words but the common ones (COMMON). Carrying: what they told (dialogue/facts.read: a name, an
    allergy, a home, …) and their numbers of two digits or more: one of these alone carries the forgotten content.
    Names: their words written with a capital inside a sentence ("Zorvex Quillo")."""
    from ..dialogue import facts
    content, carrying, named = set(), set(), set()
    for text in subject.words:
        content |= _words(text)[0]
        named |= _words(text)[1]
        carrying |= {w.lower() for w in _WORD.findall(text) if sum(c.isdigit() for c in w) >= 2}
        for told in facts.read(text):
            carrying |= {w.lower() for w in _WORD.findall(told.value)} & _words(text)[0]
    before = set()
    for text in earlier_texts:
        before |= _words(text)[0] | {w.lower() for w in _WORD.findall(text)}
    return content - before - COMMON, carrying - before, named - before - COMMON


_OWNED = re.compile(r"\b(?:my|your|our)\s+([^\W_][\w'’-]*)", re.IGNORECASE)


def repeats(text, words, carrying, named=frozenset()) -> bool:
    """Whether `text` carries what was forgotten: one of its carrying words; one of its names as the person's own
    ("your Quillo"); or SHARED_WORDS of its other words. What shares only a common or public word with it ("I love
    Leeds market", "Is Friday a bank holiday?") does not."""
    found = {w.lower() for w in _WORD.findall(text or "")}
    owned = {w.lower() for w in _OWNED.findall(text or "")}
    return bool(found & carrying or owned & named or any(_same_word(x, c) for x in found for c in carrying)) or \
        len(_words(text)[0] & words) >= SHARED_WORDS


def _same_word(a, b) -> bool:
    """A form of the same word (H6): "diabetic" of "diabetes", "allergy" of "allergic", "penicillins": a shared
    beginning of at least five letters that leaves at most two more of the shorter one."""
    if a == b:
        return True
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n >= 5 and n >= min(len(a), len(b)) - 2


def _later_turns(db, subject) -> list:
    if not subject.words:
        return []
    rows = db.execute("SELECT id, said, reply, coalesce(look_up,''), at FROM dialogue_turns WHERE person=? "
                      "ORDER BY at, rowid", (subject.person,)).fetchall()
    gone = set(subject.turns)
    earlier = [t for i, said, reply, look, at in rows if at < subject.since and i not in gone for t in (said, reply, look)]
    words, carrying, named = brought_in(subject, earlier)
    if not words and not carrying:
        return []
    return [i for i, said, reply, look, at in rows if at >= subject.since and i not in gone
            and (look in subject.words or any(repeats(t, words, carrying, named) for t in (said, reply, look)))]


def _drop_turns(db, ids, now) -> int:
    from ..dialogue import store as dstore
    out = dstore._drop(db, ids, (), now)
    return out["turns"] + out["evidence"]


register(Holder("later exchanges", find=_later_turns, remove=_drop_turns))


# ---- the forget --------------------------------------------------------------------------------------------------

def _owner():
    from ..dialogue import store as dstore
    return dstore.OWNER


def _person_of_task(family):
    return _owner() if family is None else family


def _subject(db, kind, target, person) -> Subject | None:
    """What the forget names, read before anything is removed; None when it is not held (nothing to follow)."""
    if kind == "exchange":
        row = db.execute("SELECT said, at, look_up FROM dialogue_turns WHERE id=? AND person=?",
                         (target, person)).fetchone()
        if row is None:
            raise NotFound("no such exchange")
        return Subject(kind, target, person, tuple(t for t in (row[0], row[2]) if t), row[1], (target,))
    if kind == "conversations":
        ids = tuple(r[0] for r in db.execute("SELECT id FROM dialogue_turns WHERE person=?", (person,)))
        return Subject(kind, person, person, (), 0.0, ids)
    if kind == "research":
        row = db.execute("SELECT objective, created_at, family FROM web_tasks WHERE id=?", (target,)).fetchone()
        return None if row is None else Subject(kind, target, _person_of_task(row[2]), (row[0],), row[1])
    if kind == "knowledge":
        row = db.execute("SELECT statement, created_at FROM web_knowledge WHERE id=?", (target,)).fetchone()
        return None if row is None else Subject(kind, str(target), _owner(), (row[0],), row[1])
    if kind == "project":
        return Subject(kind, target, _owner(), (), 0.0)
    raise ValidationError("forget one of: " + ", ".join(KINDS))


def _found(db, subject) -> dict:
    """{holder name: ids} of every holder, ids already forgotten left out."""
    out = {}
    for holder in holders():
        ids = [i for i in dict.fromkeys(holder.find(db, subject))
               if db.execute("SELECT 1 FROM dialogue_forgotten WHERE id=?", (str(i),)).fetchone() is None]
        if ids:
            out[holder.name] = ids
    return out


def _remove(db, found, now) -> dict:
    """Remove what the holders found and keep each id in dialogue_forgotten. Caller owns the transaction."""
    removed = {}
    for name, ids in found.items():
        removed[name] = _HOLDERS[name].remove(db, ids, now)
        db.executemany("INSERT OR IGNORE INTO dialogue_forgotten(id,at) VALUES(?,?)", [(str(i), now) for i in ids])
    return removed


def _also(db, found) -> list:
    """What the person said in the later exchanges about to go with it, in their order: the person is told."""
    ids = found.get("later exchanges") or []
    rows = [db.execute("SELECT said FROM dialogue_turns WHERE id=?", (i,)).fetchone() for i in ids]
    return [" ".join(r[0].split())[:80] for r in rows if r]


PENDING = "forget_pending"     # meta: [[kind, target, since], …] forgets whose second (primary) step is still owed


def _owed(db) -> list:
    row = db.execute("SELECT value FROM meta WHERE key=?", (PENDING,)).fetchone()
    try:
        return [[str(k), str(t), float(s or 0)] for k, t, s in json.loads(row[0])] if row else []
    except (ValueError, TypeError):
        return []


def _owe(db, item, add) -> None:
    """Record (add) or clear the primary step owed for `item` (kind, target[, since]). Caller owns the transaction."""
    items = [x for x in _owed(db) if x[:2] != list(item[:2])] + ([list(item)] if add else [])
    if items:
        db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (PENDING, json.dumps(items)))
    else:
        db.execute("DELETE FROM meta WHERE key=?", (PENDING,))


def _primary(db, kind, target, now) -> dict:
    """The forget's own step for research and knowledge (governance), then the owed record cleared."""
    from . import governance
    out = governance.forget_research(db, target, now) if kind == "research" else \
        governance.forget_knowledge(db, int(target), now)
    with store.write(db):
        _owe(db, (kind, str(target)), False)
    return out


def _held(db, subject, now, also=None) -> dict:
    """The holders' step for a forget whose own removal has its own transaction (research, knowledge, project): one
    transaction, logged as a conversation forget so the archives it makes stale are rewritten (dialogue/store.carry)."""
    from ..dialogue import store as dstore
    with store.write(db):
        found = _found(db, subject)
        if also is not None:
            also += _also(db, found)
        removed = _remove(db, found, now)
        if subject.kind in ("research", "knowledge"):      # the next step is owed: a kill here is finished later
            _owe(db, (subject.kind, str(subject.target), subject.since), True)
        if removed:         # the log names the kind and an id, never a project's name
            target = subject.kind if subject.kind == "project" else f"{subject.kind}:{subject.target}"[:64]
            dstore.logged(db, target, {"turns": 0, "evidence": 0, "held": sum(removed.values())}, now)
    return removed


def _conversation(db, subject, now, *, turn_id=None, also=None) -> tuple:
    """An exchange or all of a person's conversations, with what the holders found, in one transaction."""
    from ..dialogue import store as dstore
    with store.write(db):
        found = _found(db, subject)
        if also is not None:
            also += _also(db, found)
        target, effects = dstore.drop_turns(db, subject.person, now, turn_id=turn_id)
        removed = _remove(db, found, now)
        effects = dstore.logged(db, target, effects | {"held": sum(removed.values())}, now)
        _owe(db, ("reach", f"{subject.kind}:{subject.target}"[:80], subject.since), True)   # N6: reach() is owed
    return effects, removed


def _forget_project(db, name, now) -> dict:
    """A project's name leaves every surface that had it active and every tag (the tagged items stay, as standing)."""
    from ..growth import store as growth
    from ..webcortex import projects
    project = projects.name(name)
    if project is None:
        raise ValidationError("name the project to forget")
    with store.write(db):
        surfaces = db.execute("UPDATE web_surfaces SET project=NULL WHERE project=?", (project,)).rowcount
        tags = db.execute("DELETE FROM web_projects WHERE project=?", (project,)).rowcount
        classes = db.execute("UPDATE web_update_classes SET project=NULL WHERE project=?", (project,)).rowcount
        grown = growth.forget_project(db, project)
        if not surfaces and not tags and not classes and not grown:
            return {"status": "absent", "effects": {}}
        from . import governance
        sleep = governance.purge_sleep(db, now) if grown else {}     # (a night's report may name what went)
        stale = governance._stale_all(db)
        effects = {"surfaces": surfaces, "tags": tags, **({"classes": classes} if classes else {}),
                   **({"growth": grown} if grown else {}),
                   **({"sleep": sleep} if sleep else {}), "checkpoints_stale": stale,
                   "state_version": store.bump_state_version(db)}
        db.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                   (projects.DELETION_KIND, projects.DELETION_KIND, now, json.dumps(effects, sort_keys=True)))
    return {"status": "forgotten", "effects": effects}


HELD_KIND = "forget_reach"    # the deletion_log kind naming the archives a routine expiry made stale that hold it too


def reach(db, now, *, since=0.0, kind="forget") -> None:
    """After a forget: the archives a routine expiry made stale (checkpoints.ROUTINE) and made at or after `since`
    (when what is forgotten came to be; 0 when that is not known) hold it too: a log row names them as this forget's,
    so they are rewritten or replaced with the others, also after a kill. One made before it is the person's restore
    history and stays (Day 1 review)."""
    from . import checkpoints
    ids = [i for (i,) in db.execute("SELECT id FROM checkpoints WHERE status='stale' AND created_at>=? ORDER BY id",
                                    (since,)) if checkpoints._causes(db, i) <= checkpoints.ROUTINE]
    if ids:
        with store.write(db):
            db.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                       (HELD_KIND, kind, now,
                        json.dumps({"checkpoints_stale": ids}, sort_keys=True)))


def settle(db, now) -> dict:
    """Finish a forget killed between its two steps, then the archive step of every forget: each stale archive
    rewritten in place, else replaced by a new checkpoint (checkpoints.after_forget). Nothing stale: {} at once."""
    from . import checkpoints
    for kind, target, since in _owed(db):   # a research or knowledge forget killed between its two steps
        if kind == "reach":                  # a conversation forget killed before it named the archives (N6)
            reach(db, now, since=since, kind=target.partition(":")[0])
            with store.write(db):
                _owe(db, (kind, target), False)
            continue
        try:
            _primary(db, kind, target, now)
        except InstanceError:               # it cannot be done (a malformed record): not owed for ever
            with store.write(db):
                _owe(db, (kind, target), False)
            continue
        reach(db, now, since=since, kind=kind)
    if db.execute("SELECT 1 FROM checkpoints WHERE status='stale' LIMIT 1").fetchone() is None:
        return {}
    return checkpoints.after_forget(db, now)


def forget(db, kind, target, now, *, person=None) -> dict:
    """Forget `target` of `kind` (KINDS) for `person` (the owner unless a Pocket family's digest is given), everything
    a holder finds of it, and every archive that holds it. Returns the forget's own result (its `effects`), with
    {"status": "forgotten" | "absent", "removed": {holder: rows}, the archives' outcome (settle), "remains": [plain
    sentences], "said": one plain paragraph}. An exchange that is not this person's raises NotFound."""
    person = _owner() if person is None else person
    subject = _subject(db, kind, target, person)
    removed, also = {}, []
    if kind in ("exchange", "conversations"):
        effects, removed = _conversation(db, subject, now, turn_id=target if kind == "exchange" else None, also=also)
        out = {"status": "forgotten" if effects["turns"] or effects["evidence"] or removed else "absent",
               "effects": effects}
    else:
        if subject is not None:
            removed = _held(db, subject, now, also)
        if kind in ("research", "knowledge"):
            out = _primary(db, kind, target, now)
        else:
            out = _forget_project(db, target, now)
        if removed and out.get("status") == "absent":
            out = out | {"status": "forgotten"}
    out = {k: v for k, v in out.items() if k != "next_steps"} | {"removed": removed, "also": also}
    if out["status"] == "forgotten":
        reach(db, now, since=subject.since if subject is not None else 0.0, kind=kind)
    if kind in ("exchange", "conversations") and subject is not None:
        with store.write(db):
            _owe(db, ("reach", f"{subject.kind}:{subject.target}"[:80]), False)
    out |= settle(db, now)
    if out["status"] == "forgotten":       # the removed rows' old pages leave the write-ahead log too
        out["wal_checkpoint"] = store.truncate_wal(db)
    out["remains"] = _remains(db, kind, subject, out)
    out["said"] = said(kind, out)
    return out


# ---- the words ---------------------------------------------------------------------------------------------------

NAMES = {"exchange": "that exchange", "conversations": "your conversations", "research": "that research question",
         "knowledge": "that item of knowledge", "project": "that project's name"}


def _remains(db, kind, subject, out) -> list:
    lines = []
    if out.get("checkpoints_stale"):
        n = len(out["checkpoints_stale"])
        lines.append(f"{n} older checkpoint{'s' if n != 1 else ''} could not be rewritten yet and still hold{'s' if n == 1 else ''} "
                     "it; that is finished the next time your Neuro agent starts, or now with `nsf checkpoint rebuild`.")
    if (out.get("archives_not_in_registry") or {}).get("files"):
        lines.append("Archive files moved into the checkpoint folder by hand were not changed: "
                     + ", ".join(out["archives_not_in_registry"]["files"]) + ".")
    if (out.get("remains") or {}).get("says"):
        lines.append(out["remains"]["says"])
    if kind == "exchange" and subject is not None:
        asked = [t for t in subject.words if db.execute(
            "SELECT 1 FROM web_tasks WHERE objective=? AND created_at>=? LIMIT 1", (t, subject.since)).fetchone()]
        if asked:
            lines.append("Research you asked about the same words is kept; forget it in your research list.")
    if subject is not None:
        for holder in holders():
            if holder.remains is not None:
                line = holder.remains(db, subject)
                if line:
                    lines.append(line)
    if kind == "project":
        lines.append("The research and knowledge that had this project stay, without its name.")
    return lines


def _plural(n, word):
    return f"{n} {word}{'s' if n != 1 else ''}"


def said(kind, out) -> str:
    """One plain paragraph: what went, what happened to the archives, what remains."""
    if out.get("status") == "absent":
        first = "There was nothing left to forget."
    else:
        also = out.get("also") or []
        first = f"Forgotten: {NAMES.get(kind, 'it')}" + (       # what went besides what the person named, in words
            f", and {_plural(len(also), 'later exchange')} that repeated it: " + "; ".join(f"“{t}”" for t in also)
            if also else "") + "."
    parts = [first]
    rewritten, replaced = len(out.get("checkpoints_rewritten") or []), len(out.get("checkpoints_replaced") or [])
    if rewritten:
        parts.append(f"{_plural(rewritten, 'checkpoint')} rewritten without it.")
    if replaced:
        parts.append(f"{_plural(replaced, 'older checkpoint')} held it and {'were' if replaced != 1 else 'was'} "
                     "replaced by a new one.")
    parts += out.get("remains") or []
    return " ".join(parts)


__all__ = ["Holder", "KINDS", "Subject", "brought_in", "forget", "holders", "register", "repeats", "said", "settle"]

from ..dialogue import facts as _facts  # noqa: E402,F401 - what a person told about themselves joins every forget (a holder)
