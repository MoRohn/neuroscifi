"""The single writer of `growth_sources` (schema 42): where research found something, which version and under what
licence, with a digest of the text and never the text. `hints` point into the closed lists of vocab.HINTS.

A source goes with the task that retrieved it (a trigger, through its `task` reference), so `add_source` writes both.
"""
from __future__ import annotations

from ..instance.errors import Conflict, ValidationError
from . import vocab
from .store import add_ref, dumps, new_id, put, row_of, transaction, word

COLUMNS = ("id", "type", "upstream", "version", "url", "retrieved_at", "evidence", "license", "content_digest", "status",
           "hints")
JSON_COLUMNS = ("hints",)


def _hints(hints) -> str:
    """Hints as [word, index, ...] lists of vocab.HINTS."""
    out = []
    for name, *indexes in hints:
        count, most = vocab.HINTS.get(name, (0, 0))
        if not count or len(indexes) != count or not all(type(i) is int and 0 <= i < most for i in indexes):
            raise ValidationError("a hint is one of the fixed words and an index into its list")
        out.append([name, *indexes])
    return dumps(out)


def add_source(db, *, type: str, upstream: str, version: str, url: str, task_id: str, content_digest: str,
               evidence: str, now: float, license: str = "unknown", hints=(), status: str = "provisional") -> str:
    """Write a source with the task that retrieved it; the id of the one held when this version of it is known (its
    first retrieval stands, and the task is added to its references). The same text under another identity is written
    `unchanged`."""
    word(type, vocab.SOURCE_TYPES, "a source's type")
    word(evidence, vocab.SOURCE_EVIDENCE, "a source's evidence")
    word(license, vocab.LICENSES, "a licence")
    word(status, vocab.SOURCE_STATES, "a source's status")
    text = _hints(hints)
    with transaction(db):
        held = db.execute("SELECT id FROM growth_sources WHERE upstream=? AND version=?", (upstream, version)).fetchone()
        if held is None:
            if db.execute("SELECT 1 FROM growth_sources WHERE content_digest=?", (content_digest,)).fetchone():
                status = "unchanged"
            source_id = new_id("source")
            db.execute(f"INSERT INTO growth_sources({', '.join(COLUMNS)}) VALUES({', '.join('?' * len(COLUMNS))})",
                       (source_id, type, upstream, version, url, now, evidence, license, content_digest, status, text))
        else:
            source_id = held[0]
        add_ref(db, "source", source_id, "task", "task", task_id)
    return source_id


def set_status(db, source_id: str, old: str, new: str) -> None:
    """Move a source along vocab.SOURCE_TRANSITIONS; Conflict when it is not in `old`."""
    if (old, new) not in vocab.SOURCE_TRANSITIONS:
        raise ValidationError(f"a source does not move from {old} to {new}")
    with transaction(db):
        if db.execute("UPDATE growth_sources SET status=? WHERE id=? AND status=?", (new, source_id, old)
                      ).rowcount != 1:
            raise Conflict(f"no such source that is {old}")


def sources(db, *, status: str | None = None) -> list[dict]:
    return [row_of(COLUMNS, r, JSON_COLUMNS) for r in db.execute(
        f"SELECT {', '.join(COLUMNS)} FROM growth_sources WHERE (? IS NULL OR status=?) ORDER BY rowid",
        (status, status))]


def carry(live: list, live_refs: list, copy) -> set:
    """In a restored copy: the live file's sources of which the copy holds a retrieving task."""
    tasks = {i for (i,) in copy.execute("SELECT id FROM web_tasks")}
    keep = {r["owner_id"] for r in live_refs if r["owner_kind"] == "source" and r["role"] == "task" and r["ref"] in tasks}
    copy.execute("DELETE FROM growth_sources")
    put(copy, "growth_sources", [r for r in live if r["id"] in keep])
    return keep
