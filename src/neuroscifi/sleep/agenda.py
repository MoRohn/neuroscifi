"""Sleep's research agenda: the table sleep_agenda (spec sections 4, 7, 8 and 16).

An agenda item stands on one record of the individual (`ref`, a whole reference "<kind>:<id>": knowledge, hypothesis,
prediction, claim, feedback, or the opportunity whose look outside the cycle submitted) and names its subject only by
`subject_digest`, the instance-salted digest of the subject's key (digest(): 16 hex, modelled on governance.root_digest
and mcs.lineage.digest; never a bare hash of a subject). No question text is stored: a question is rebuilt from `ref`. One subject has one item: an item admitted
again is the same row (attempts + 1, last_cycle the new cycle), so three cycles keep one agenda.

Kinds (KINDS): question (a subject the existing admission admitted), recheck (a knowledge item the owner's re-check
offered), hypothesis (a hypothesis a cycle's task produced, written by phase D).

Statuses (STATUSES), from the existing states only:
  intent            a submission is about to be made (phase C writes it before submit; a resume finds it)
  submitted         the item's research task (`task_id`) was queued by this cycle
  kept_provisional  its task finished and consolidation kept a verified item (supported: two independent sources)
  disputed          its task finished and consolidation found the subject contested (disputed | conflicting)
  unresolved        its task finished with neither, or failed; also an item phase D wrote and nothing looked at yet
  deferred          its task did not finish inside the cycle (cancelled at window end, by the owner, or never run)
  dropped           admission admitted it but the submission was refused (the privacy screen, a duplicate in flight)
A deferred item has no order of its own: it goes back to admission like any other subject (16.2), and is asked again
only when admission admits it again (after the existing cooldown, which reads the decision event phase C wrote).

Follow-up records (phase D, spec 8 with 16.9): at most FOLLOW_UPS records per parent, and none whose parent is itself
a follow-up written in the same cycle. That is bookkeeping on phase D's records only: what is researched is decided
by admission alone.

Read functions for the CLI and the console return plain dicts of fixed words, numbers and references only:
  listing(db, *, status=None, limit=LIST_LIMIT) -> [ITEM]   newest first
  counts(db) -> {status: n}                                every status, 0 included
  get(db, item_id) -> ITEM or None
where ITEM = {"id", "kind", "ref", "status", "attempts", "created_cycle", "last_cycle", "parent", "task",
"created_at", "updated_at"}; "task" is "task:<id>" or None; "parent" an agenda id or None.
"""

from __future__ import annotations

import hashlib
import secrets

from ..instance import store
from . import refs

KINDS = ("question", "recheck", "hypothesis")
STATUSES = (
    "intent",
    "submitted",
    "kept_provisional",
    "disputed",
    "unresolved",
    "deferred",
    "dropped",
)
OUTCOMES = ("kept_provisional", "disputed", "unresolved")
FOLLOW_UPS = 2  # follow-up records per parent, at most (spec 8)
LIST_LIMIT = 50
_COLUMNS = (
    "id",
    "kind",
    "ref",
    "status",
    "attempts",
    "created_cycle",
    "last_cycle",
    "parent",
    "task_id",
    "created_at",
    "updated_at",
)


def digest(db, key) -> str:
    """The instance-salted digest of a subject's key: the first 16 hex of sha256 of "<instance id>:sleep_subject:
    <key>" (governance.root_digest's form with sleep's own label, so no other digest of the same name collides with
    it). It hides the subject from a reader who does not know it; anyone holding the file can confirm a guessed key
    (the salt is in the same file), as for root_digest (forget_rules GAPS relabels_confirmable_by_guess)."""
    if not isinstance(key, str) or not key:
        raise ValueError("bad_key")
    salt = store.birth(db)["instance_id"]
    return hashlib.sha256(f"{salt}:sleep_subject:{key}".encode()).hexdigest()[:16]


def new_id() -> str:
    return "sla_" + secrets.token_hex(16)


def _item(row) -> dict:
    out = dict(zip(_COLUMNS, row))
    task = out.pop("task_id")
    out["task"] = refs.ref("task", task) if task else None
    return out


def get(db, item_id) -> dict | None:
    row = db.execute(
        f"SELECT {','.join(_COLUMNS)} FROM sleep_agenda WHERE id=?", (item_id,)
    ).fetchone()
    return None if row is None else _item(row)


def by_digest(db, subject_digest) -> dict | None:
    """The item of a subject (the newest, should two ever exist), or None."""
    row = db.execute(
        f"SELECT {','.join(_COLUMNS)} FROM sleep_agenda WHERE subject_digest=? ORDER BY updated_at DESC, "
        "id LIMIT 1",
        (subject_digest,),
    ).fetchone()
    return None if row is None else _item(row)


def listing(db, *, status=None, limit=LIST_LIMIT) -> list[dict]:
    """The items, newest first (by when each last changed); `status`: only those of one status."""
    if status is not None and status not in STATUSES:
        raise ValueError("bad_status")
    limit = max(1, min(int(limit), 1000))
    if status is None:
        rows = db.execute(
            f"SELECT {','.join(_COLUMNS)} FROM sleep_agenda ORDER BY updated_at DESC, id LIMIT ?",
            (limit,),
        ).fetchall()
    else:
        rows = db.execute(
            f"SELECT {','.join(_COLUMNS)} FROM sleep_agenda WHERE status=? ORDER BY updated_at DESC, "
            "id LIMIT ?",
            (status, limit),
        ).fetchall()
    return [_item(r) for r in rows]


def counts(db) -> dict:
    """{status: number of items} for every status (0 included)."""
    found = dict(
        db.execute(
            "SELECT status, count(*) FROM sleep_agenda GROUP BY status"
        ).fetchall()
    )
    return {s: found.get(s, 0) for s in STATUSES}


def of_cycle(db, cycle_id) -> list[dict]:
    """The items a cycle last worked on (last_cycle), oldest first."""
    return [
        _item(r)
        for r in db.execute(
            f"SELECT {','.join(_COLUMNS)} FROM sleep_agenda WHERE last_cycle=? ORDER BY "
            "created_at, id",
            (cycle_id,),
        ).fetchall()
    ]


def pending_intent(db, cycle_id, kind) -> dict | None:
    """The cycle's item of `kind` left at `intent` (a submission a crash interrupted), or None."""
    row = db.execute(
        f"SELECT {','.join(_COLUMNS)} FROM sleep_agenda WHERE last_cycle=? AND kind=? AND "
        "status='intent' ORDER BY updated_at DESC, id LIMIT 1",
        (cycle_id, kind),
    ).fetchone()
    return None if row is None else _item(row)


# ---- writers (each inside the caller's transaction, or its own short one) ----------------------------------------------


def _check(kind, ref, subject_digest) -> None:
    if (
        kind not in KINDS
        or not refs.is_ref(ref)
        or ref.startswith("task:")
        or refs.AGENDA_ID.fullmatch(ref)
        or not isinstance(subject_digest, str)
        or len(subject_digest) != 16
    ):
        raise ValueError("bad_item")


def place(
    db, cycle_id, kind, ref, subject_digest, now, *, status="intent"
) -> str | None:
    """INSIDE the caller's write transaction: the subject's item for this cycle with `status` (intent or submitted's
    first step), no task: the subject's existing item (one subject, one item), else the cycle's item of `kind` a
    crash left at intent (taken over for this subject), else a new item. None, and nothing written, when `ref` names
    a record no longer held (a forget ran since it was read: S1-R code review N4). Returns the item's id."""
    _check(kind, ref, subject_digest)
    if not refs.is_held(db, ref):
        return None
    found = by_digest(db, subject_digest) or pending_intent(db, cycle_id, kind)
    if found is not None:
        db.execute(
            "UPDATE sleep_agenda SET kind=?, ref=?, subject_digest=?, status=?, last_cycle=?, task_id=NULL, "
            "updated_at=max(updated_at, ?) WHERE id=?",
            (kind, ref, subject_digest, status, cycle_id, now, found["id"]),
        )
        return found["id"]
    item = new_id()
    db.execute(
        "INSERT INTO sleep_agenda(id,kind,ref,subject_digest,status,attempts,created_cycle,last_cycle,"
        "parent,task_id,created_at,updated_at) VALUES(?,?,?,?,?,0,?,?,NULL,NULL,?,?)",
        (item, kind, ref, subject_digest, status, cycle_id, cycle_id, now, now),
    )
    return item


def intend(db, cycle_id, kind, ref, subject_digest, now) -> str | None:
    """place() at `intent`, in one short transaction of its own (before a submission the agenda cannot join)."""
    with store.write(db):
        return place(db, cycle_id, kind, ref, subject_digest, now)


def link(db, item_id, task_id, now) -> bool:
    """The item's task was queued: `submitted`, attempts + 1, task_id set. Inside the caller's transaction; False,
    and nothing written, when the task or the item is no longer held."""
    if db.execute("SELECT 1 FROM web_tasks WHERE id=?", (task_id,)).fetchone() is None:
        return False
    return bool(
        db.execute(
            "UPDATE sleep_agenda SET status='submitted', attempts=attempts+1, task_id=?, "
            "updated_at=max(updated_at, ?) WHERE id=?",
            (task_id, now, item_id),
        ).rowcount
    )


def settle(db, item_id, status, now) -> None:
    """Set the item's status (an outcome, deferred or dropped). Inside the caller's transaction."""
    if status not in STATUSES:
        raise ValueError("bad_status")
    db.execute(
        "UPDATE sleep_agenda SET status=?, updated_at=max(updated_at, ?) WHERE id=?",
        (status, now, item_id),
    )


def follow_up(db, cycle_id, kind, ref, subject_digest, parent, now) -> str | None:
    """Phase D: a follow-up record of `parent` (status `unresolved`, no task), inside the caller's transaction. None
    (nothing written) when the subject already has an item, when the parent already has FOLLOW_UPS follow-ups, or when
    the parent is itself a follow-up written in this cycle (spec 8)."""
    _check(kind, ref, subject_digest)
    if (
        by_digest(db, subject_digest) is not None
        or not guard_allows(db, cycle_id, parent)
        or not refs.is_held(db, ref)
    ):
        return None
    item = new_id()
    db.execute(
        "INSERT INTO sleep_agenda(id,kind,ref,subject_digest,status,attempts,created_cycle,last_cycle,parent,"
        "task_id,created_at,updated_at) VALUES(?,?,?,?,'unresolved',0,?,?,?,NULL,?,?)",
        (item, kind, ref, subject_digest, cycle_id, cycle_id, parent, now, now),
    )
    return item


def guard_allows(db, cycle_id, parent) -> bool:
    """Whether `parent` may get one more follow-up record in this cycle (spec 8): fewer than FOLLOW_UPS already, and
    the parent is not itself a follow-up written in this cycle."""
    row = db.execute(
        "SELECT parent, created_cycle FROM sleep_agenda WHERE id=?", (parent,)
    ).fetchone()
    if row is None or (row[0] is not None and row[1] == cycle_id):
        return False
    children = db.execute(
        "SELECT count(*) FROM sleep_agenda WHERE parent=?", (parent,)
    ).fetchone()[0]
    return children < FOLLOW_UPS
