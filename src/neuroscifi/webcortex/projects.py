"""The owner's projects (V1 K3, spec section 5.3) and what each surface last talked about (K4, owner decision D-V1).

A project is a tag the owner gives, never inferred: "for project Atlas: ..." at the start of the one ask box (or
`nsf web ask --project Atlas`) names it, and it stays active on that surface for follow-ups until the owner names another
or says "no project". Names match exactly after trimming, case-insensitively (`name`): "Atlas" and "Atlas2" are two
projects, however similar. The prefix is stripped before the objective goes anywhere else (prepare, the privacy screen,
any provider, the task row).

A task records the project active when it was asked; what it makes (knowledge, questions) inherits it. An item with no
project is standing knowledge, recalled in every project (assumption A4: items made before v1 are standing).
knowledge.query(project=...) recalls standing items and the project's own, nothing of another project.

When a request names no project and none is active, and the knowledge it would recall disagrees across projects (or a
standing item disagrees with a project item), nothing is queued: one "which project" question is returned instead
(`which_project`), as the runner's "which place".

web_surfaces (migration 36) holds, per surface, the active project and the task last talked about (D-V1: the console
may keep it in the individual's database; it falls under forget and checkpoints like any other row: a forgotten task
leaves it through the table's trigger)."""
from __future__ import annotations

import re

from ..instance.errors import ValidationError

MAX_NAME = 64
_FOR = re.compile(r"^\s*for\s+(?:the\s+)?project\s+(?P<name>[^:\n]{1,80}?)\s*:\s*(?P<rest>.*)$", re.I | re.S)
_NONE = re.compile(r"^\s*(?:no|without(?:\s+a)?)\s+project\s*(?:[:.,!]\s*(?P<rest>.*))?$", re.I | re.S)
KEEP = object()


def name(text) -> str | None:
    """The stored form of a project name: trimmed, single spaces, casefolded; None for a blank one."""
    if text is None:
        return None
    if not isinstance(text, str):
        raise ValidationError("project must be a string")
    out = " ".join(text.split()).casefold()
    if not out:
        return None
    if len(out) > MAX_NAME or any(ord(c) < 32 or 127 <= ord(c) < 160 for c in out):
        raise ValidationError(f"project must be a name of at most {MAX_NAME} characters without control characters")
    return out


def parse(objective) -> dict:
    """{"named": True, "project": name or None, "rest": the objective without the prefix} when the text starts with
    "for project NAME:" or says "no project" (alone or before a colon); else {"named": False, "rest": objective}."""
    text = objective if isinstance(objective, str) else ""
    m = _FOR.match(text)
    if m:
        return {"named": True, "project": name(m.group("name")), "rest": " ".join(m.group("rest").split())}
    m = _NONE.match(text)
    if m:
        return {"named": True, "project": None, "rest": " ".join((m.group("rest") or "").split())}
    return {"named": False, "rest": objective}


def surface_of(origin, family=None) -> str:
    """The surface a request came from: a Pocket family's own ("pocket:<digest>"), else its origin ("console", "cli").
    The console's own voice session is the console (v1 F3): a spoken request follows the console's active project and
    names it for the console's line, so what it finds is never standing knowledge by mistake."""
    if family:
        return f"pocket:{family}"
    return "console" if origin == "voice" else str(origin or "cli")[:128]


def surface(db, surface_name) -> dict:
    """{"project", "task_id"} kept for the surface ({None, None} when nothing is)."""
    row = db.execute("SELECT project, task_id FROM web_surfaces WHERE surface=?", (surface_name,)).fetchone()
    return {"project": row[0], "task_id": row[1]} if row else {"project": None, "task_id": None}


def remember(db, surface_name, now, *, project=KEEP, task_id=KEEP) -> None:
    """Keep the surface's active project and/or last subject (KEEP leaves one as it is). Caller owns the txn."""
    held = surface(db, surface_name)
    project = held["project"] if project is KEEP else project
    task_id = held["task_id"] if task_id is KEEP else task_id
    db.execute("INSERT INTO web_surfaces(surface, project, task_id, updated_at) VALUES(?,?,?,?) ON CONFLICT(surface) "
               "DO UPDATE SET project=excluded.project, task_id=excluded.task_id, updated_at=excluded.updated_at",
               (surface_name, project, task_id, now))


def tag(db, kind, ref, project) -> None:
    """Tag a task, knowledge item or question with `project` (nothing for None: standing). Caller owns the txn."""
    if project is not None:
        db.execute("INSERT OR REPLACE INTO web_projects(kind, ref, project) VALUES(?,?,?)", (kind, str(ref), project))


def of(db, kind, ref) -> str | None:
    row = db.execute("SELECT project FROM web_projects WHERE kind=? AND ref=?", (kind, str(ref))).fetchone()
    return row[0] if row else None


def of_scope(db, scope) -> str | None:
    """The project a question of `scope` inherits: its task's (web:action|research|review:<task>,
    web:finding:<monitor>:<task>) or its knowledge item's (web:knowledge:<id>, web:replaces:<new>:<old>)."""
    parts = str(scope or "").split(":")
    if len(parts) < 3 or parts[0] != "web":
        return None
    if parts[1] in ("knowledge", "replaces"):
        return of(db, "knowledge", parts[2])
    if parts[1] in ("action", "research", "review", "finding"):
        return of(db, "task", parts[-1])
    return None


def _disagree(a, b) -> bool:
    """Two live items about one subject that say different things: the same or a near-identical key with other
    values or polarity (consolidate._compare), or keys that share their subject and differ in the one word that is
    their value (knowledge.shares_subject: "metric" against "imperial")."""
    from . import claims
    from .consolidate import SIMILAR_KEY, _compare, _similar
    from .knowledge import shares_subject
    pairs = [(x, y) for x in {a["key"], claims.claim_key(a["statement"])}
             for y in {b["key"], claims.claim_key(b["statement"])} if x and y]
    same = any(x == y or _similar(x, y) >= SIMILAR_KEY for x, y in pairs)
    if not same and not any(shares_subject(x, y) for x, y in pairs):
        return False
    if a["polarity"] != b["polarity"]:
        return True
    verdict = _compare(b["values"], b["polarity"], {"claim_values": a["values"], "polarity": a["polarity"],
                                                     "statement": a["statement"], "key": a["key"]})[0]
    return verdict != "same" or not same


def which_project(db, objective, now, *, quote=True) -> dict | None:
    """The one "which project" question for a request that names no project while none is active (spec 5.3): None
    unless the live items it would recall include two that disagree and belong to different projects (or one to a
    project and one standing). Reads only. Without `quote` (a Pocket family not marked as the owner's: v1 F1) the
    question names no statement, item or project: the owner's knowledge never reaches that device."""
    from . import intent, knowledge
    items = [i for i in knowledge.query(db, objective, now)["items"] if intent.covers(i, objective)]
    pairs = [(a, b) for i, a in enumerate(items) for b in items[i + 1:]
             if a.get("project") != b.get("project") and _disagree(a, b)]
    if not pairs:
        return None
    ask = ("Which project is this for? Ask again starting with «for project NAME:», or say «no project» to use only "
           "what applies everywhere.")
    if not quote:
        return {"kind": "which_project", "objective": objective, "projects": [], "knowledge_ids": [],
                "question": f"What I know about this differs by project. {ask}"}
    shown = list(dict.fromkeys(x["id"] for pair in pairs for x in pair))[:4]
    by_id = {i["id"]: i for i in items}
    names = sorted({by_id[k]["project"] or "" for k in shown})
    listed = "; ".join(f"#{k} ({'project ' + by_id[k]['project'] if by_id[k]['project'] else 'every project'}) "
                       f"«{knowledge.quote(by_id[k]['statement'])[:120]}»" for k in shown)
    return {"kind": "which_project", "objective": objective, "projects": [n or None for n in names],
            "knowledge_ids": shown,
            "question": f"What I know about this differs by project: {listed}. {ask}"}
