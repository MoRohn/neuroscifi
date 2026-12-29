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

Research nobody asked for (orchestrator.is_autonomous) stays out of projects, by two guards: a record of a project is
no candidate (`held`, `is_held`; the refusal says ITEM and carries no words of the record), and the projects' names are
private terms of every autonomous request and planned query (`names`, orchestrator.screening). A task made from a
project's task or item is the project's (`of_origin`, `of_task`): the owner's runs and what it finds stays there; one
nobody asked for is refused at submission, or closed when it is claimed if it was queued already (orchestrator._claim).
A model's tool and an outside client (MCP) can read what a project keeps, and nothing tells the owner's own request
through them from one made up from what was read: a request that `repeats` a project's words or holds one of its
distinctive tokens (`holds_token`, asked of autonomous requests and of every query planned for one of these too) is refused
(orchestrator.refuse_project_words, orchestrator.screen), and the projects' names are private terms of it too.

web_surfaces (migration 36) holds, per surface, the active project and the task last talked about (D-V1: the console
may keep it in the individual's database; it falls under forget and checkpoints like any other row: a forgotten task
leaves it through the table's trigger)."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata

from ..instance.errors import ValidationError

MAX_NAME = 64
_FOR = re.compile(r"^\s*for\s+(?:the\s+)?project\s+(?P<name>[^:\n]{1,80}?)\s*:\s*(?P<rest>.*)$", re.I | re.S)
_NONE = re.compile(r"^\s*(?:no|without(?:\s+a)?)\s+project\s*(?:[:.,!]\s*(?P<rest>.*))?$", re.I | re.S)
KEEP = object()
ITEM = "project_item: it belongs to one of your projects, so it is researched only when you ask"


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


def names(db) -> list[str]:
    """Every project name held now: of a tagged item or active on a surface. Read each time, never kept."""
    return [n for (n,) in db.execute("SELECT project FROM web_projects UNION SELECT project FROM web_surfaces "
                                     "WHERE project IS NOT NULL ORDER BY 1")]


DELETION_KIND = "project"        # the deletion_log kind of a removed project (instance/forgetting.py), logged without its name
_TAGGED = {"task": "web_tasks", "knowledge": "web_knowledge", "pending": "pending"}


def read_removals(db) -> dict | None:
    """What a restore needs to take the projects the owner removed out of an older copy (`replay`): the log names none,
    so the removals (state version, requested_at, effects JSON) come with what the live file holds now: its project
    names, the project (or None) of every record that can have one, and of every surface. None: none was removed."""
    removals = [(json.loads(effects).get("state_version", float("inf")), at, effects) for at, effects in db.execute(
        "SELECT requested_at, effects FROM deletion_log WHERE target_kind=? ORDER BY id", (DELETION_KIND,))]
    if not removals:
        return None
    return {"removals": removals, "names": set(names(db)),
            "tags": {(kind, ref): project for kind, table in _TAGGED.items() for ref, project in db.execute(
                f"SELECT CAST(t.id AS TEXT), p.project FROM {table} t LEFT JOIN web_projects p ON p.kind=? AND "
                "p.ref=CAST(t.id AS TEXT)", (kind,))},
            "surfaces": dict(db.execute("SELECT surface, project FROM web_surfaces")),
            "classes": {(t, s): p for t, s, p in db.execute("SELECT task_id, source_id, project FROM web_update_classes")}}


def replay(copy, live, version) -> int:
    """In a restore's or rewrite's copy (checkpoints._replay): when a project was removed after the copy was written (a
    removal newer than the copy's state `version`), every tag, class and surface has the project the live file gives it,
    and no name the live file no longer holds stays. The copy's log takes the removal over (state version + 1), so an
    older archive restored from the copy loses the name too. Caller owns the transaction. Returns the rows changed."""
    newer = [r for r in live["removals"] if version < r[0]] if live else []
    if not newer:
        return 0

    def now(held, key, project):        # (a record only the copy holds keeps a name that is still in use)
        current = held.get(key, project)
        return current if current in live["names"] else None
    changed = 0
    for kind, ref, project in copy.execute("SELECT kind, ref, project FROM web_projects").fetchall():
        current = now(live["tags"], (kind, ref), project)
        if current is None:
            changed += copy.execute("DELETE FROM web_projects WHERE kind=? AND ref=?", (kind, ref)).rowcount
        elif current != project:
            changed += copy.execute("UPDATE web_projects SET project=? WHERE kind=? AND ref=?",
                                    (current, kind, ref)).rowcount
    for task, source, project in copy.execute(
            "SELECT task_id, source_id, project FROM web_update_classes WHERE project IS NOT NULL").fetchall():
        current = now(live["classes"], (task, source), project)
        if current != project:
            changed += copy.execute("UPDATE web_update_classes SET project=? WHERE task_id=? AND source_id=?",
                                    (current, task, source)).rowcount
    for name_, project in copy.execute("SELECT surface, project FROM web_surfaces WHERE project IS NOT NULL").fetchall():
        current = live["surfaces"].get(name_)
        if current != project:
            changed += copy.execute("UPDATE web_surfaces SET project=? WHERE surface=?", (current, name_)).rowcount
    for _, at, effects in newer:
        if copy.execute("SELECT 1 FROM deletion_log WHERE target_kind=? AND requested_at=?", (DELETION_KIND, at)).fetchone():
            continue
        carried = {k: v for k, v in json.loads(effects).items() if k != "checkpoints_stale"} \
            | {"state_version": version + 1, "replayed": True}
        copy.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                     (DELETION_KIND, DELETION_KIND, at, json.dumps(carried, sort_keys=True)))
        copy.execute("UPDATE checkpoints SET status='stale' WHERE status='valid'")
    return changed


def held(db) -> dict:
    """The records whose words belong to a project, each with the project: {"knowledge": by id, "hypothesis": by id,
    "key": by subject key}. A hypothesis is held through its task, its knowledge item or the hypothesis it revises; a
    subject key through any claim or outcome of a project's task. A refresh of a project's item queued before
    refreshes carried the tag has none of its own, but its words are the item's, so it counts as a task of the
    project."""
    tasks = ("SELECT ref, project FROM web_projects WHERE kind='task' UNION SELECT t.id, p.project FROM web_tasks t JOIN "
             "web_projects p ON p.kind='knowledge' AND t.origin IN ('refresh:' || p.ref, 'refresh-owner:' || p.ref)")
    return {"knowledge": {int(r): p for r, p in db.execute(
                "SELECT ref, project FROM web_projects WHERE kind='knowledge'")},
            "hypothesis": dict(db.execute(
                f"WITH RECURSIVE tasks(id, project) AS ({tasks}), found(id, project) AS (SELECT h.id, t.project FROM "
                "web_hypotheses h JOIN tasks t ON h.task_id=t.id UNION SELECT h.id, p.project FROM web_hypotheses h "
                "JOIN web_projects p ON p.kind='knowledge' AND p.ref=CAST(h.knowledge_id AS TEXT) UNION SELECT h.id, "
                "f.project FROM web_hypotheses h JOIN found f ON h.parent_id=f.id) SELECT id, project FROM found")),
            "key": dict(db.execute(
                f"WITH tasks(id, project) AS ({tasks}) SELECT c.key, t.project FROM web_claims c JOIN tasks t ON "
                "c.task_id=t.id UNION SELECT f.key, t.project FROM web_feedback f JOIN tasks t ON f.task_id=t.id"))}


def is_held(found, *, knowledge_id=None, hypothesis_id=None, key=None) -> bool:
    """Whether a candidate belongs to a project, given `held`'s answer: by the record it was made from, and by its
    subject key only when there is none (a standing item keeps its own words whatever a project says of the subject)."""
    if knowledge_id is None and hypothesis_id is None:
        return key in found["key"]
    return knowledge_id in found["knowledge"] or hypothesis_id in found["hypothesis"]


def of_words(db, text) -> str | None:
    """The project of the knowledge item `text` states or has the subject key of, for a text kept without a record (a
    monitor's topic, a proposal's objective); None when a live standing item has the same words."""
    from . import claims
    from .state import LIVE_KNOWLEDGE
    found = db.execute("SELECT p.project, k.status FROM web_knowledge k LEFT JOIN web_projects p ON p.kind='knowledge' "
                       "AND p.ref=CAST(k.id AS TEXT) WHERE k.statement=? OR (k.key=? AND k.key<>'') ORDER BY k.id DESC",
                       (text, claims.claim_key(text))).fetchall()
    if any(project is None and status in LIVE_KNOWLEDGE for project, status in found):
        return None
    return next((project for project, _ in found if project is not None), None)


def _standing(db) -> list[str]:
    """The statements of the live items outside every project."""
    from .state import LIVE_KNOWLEDGE
    return [s for (s,) in db.execute(
        "SELECT statement FROM web_knowledge WHERE id NOT IN (SELECT CAST(ref AS INTEGER) FROM web_projects WHERE "
        f"kind='knowledge') AND status IN ({','.join('?' * len(LIVE_KNOWLEDGE))})", LIVE_KNOWLEDGE)]


def _kept(db) -> list[str]:
    """What the projects keep in words: their statements, tasks' questions, claims found and hypotheses."""
    kept = [s for (s,) in db.execute(
        "SELECT k.statement FROM web_knowledge k JOIN web_projects p ON p.kind='knowledge' AND p.ref=CAST(k.id AS TEXT) "
        "UNION SELECT t.objective FROM web_tasks t JOIN web_projects p ON p.kind='task' AND p.ref=t.id "
        "UNION SELECT c.text FROM web_claims c JOIN web_projects p ON p.kind='task' AND p.ref=c.task_id")]
    hypotheses = held(db)["hypothesis"]
    return kept + [s for i, s in db.execute("SELECT id, statement FROM web_hypotheses") if i in hypotheses]


_EDGE = ".,;:!?*'\"`()[]{}<>«»“”„…–—-"
_JOINS = re.compile(r"[/@:=?&#;|()\[\]{}<>\"«»“”+]+|(?<!\d),|,(?!\d)")
_DOTTED = re.compile(r"(?:[\w-]{3,}\.[^\W\d_]|[\w-]+\.[^\W\d_]\w)\w{0,9}$")       # a file name or a host, not "e.g" or "U.S"
_NAME_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)*")
_TOKENS: dict = {}          # {digest of a kept text: its distinctive tokens}, only of the texts kept at the last call


def _plain(text) -> str:
    """NFKC without format characters, one spelling of the apostrophe and the path separator, single spaces."""
    if not text.isascii():
        text = "".join(c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf")
    return " ".join(re.sub(r"[\\/]+", "/", text.replace("\u2019", "'")).split())


def _is_token(word) -> bool:
    if not any(c.isalpha() for c in word):
        return sum(c.isdigit() for c in word) >= 3
    return any(c.isdigit() or c in "_/@" for c in word) or _DOTTED.search(word) is not None


def _tokens(text) -> frozenset:
    """The distinctive tokens of a text, casefolded: words that are a path, a file or host name or an e-mail address, or
    hold a digit or an underscore, each also in its parts and without its extension; and, with a space between, every two
    capitalised words in a row (function words apart). A number of fewer than three digits is none."""
    from .intent import STOPWORDS
    found, before = set(), None
    for chunk in _plain(text).split():
        steps = [s for s in chunk.split("/") if s]
        parts = [chunk, *_JOINS.split(chunk), *(f"{a}/{b}" for a, b in zip(steps, steps[1:]))]
        for part in parts:
            part = part.strip(_EDGE).removesuffix("'s").removeprefix("www.")
            while part and _is_token(part):
                found.add(part.casefold())
                part = part.rpartition(".")[0] if _DOTTED.search(part) else ""
        words = _NAME_WORD.findall(chunk)
        for word in words:
            word = word.removesuffix("'s")
            name_ = word[0].isupper() and word.casefold() not in STOPWORDS - {"will", "may"}     # (Will and May are names)
            if name_ and before and len(before) + len(word) > 2:
                found.add(f"{before} {word}".casefold())
            before = word if name_ else None
        if chunk[-1] in "!?;:,)" or chunk[-1] == "." and words and len(words[-1]) > 3:         # ("J." and "Dr." go on)
            before = None
    return frozenset(found)


def _spellings(text) -> tuple[str, str]:
    """A text as a word is looked for in it, and as two words of a name are: whatever separates them is one space."""
    plain = _plain(text).casefold()
    return plain, re.sub(r"[\W_]+", " ", plain.replace("'s", " "))


def _holds(spellings, token) -> bool:
    text = spellings[" " in token]
    if " " in token:
        token = re.sub(r"[\W_]+", " ", token)
    return token in text and re.search(rf"(?<![^\W_]){re.escape(token)}(?![^\W_])", text) is not None


def holds_token(db, text) -> bool:
    """Whether `text` holds a distinctive token (`_tokens`) of what a project keeps, whatever other words are around it
    and in any case; not one that a live standing item holds too."""
    global _TOKENS
    kept = {hashlib.sha256(s.encode("utf-8", "replace")).digest(): s for s in _kept(db)}
    before = _TOKENS
    _TOKENS = known = {digest: before[digest] if digest in before else _tokens(s) for digest, s in kept.items()}
    asked = _spellings(text)
    found = {token for tokens in known.values() for token in tokens if _holds(asked, token)}
    for statement in _standing(db) if found else ():
        said = _spellings(statement)
        found = {token for token in found if not _holds(said, token)}
        if not found:
            break
    return bool(found)


def repeats(db, text) -> bool:
    """Whether `text` repeats what a project keeps: a statement, a hypothesis, the question of a project's task or a
    claim it found, in the same words, with the same subject key, or with most of its topical words in common, either
    way round (intent.covers; a kept text of one or two such words is too general to find in a longer one); or holds one
    of its distinctive tokens, however many other words are around it (`holds_token`). A text a live standing item states
    word for word is not a project's.

    What still passes: a paraphrase, or a few plain words of a kept text among others ("a merger offer worth millions");
    a name of one word ("Jensen"), one written in lower case where it is kept, or two words of it written as one; a
    number of one or two digits; a name in a script without capitals; a token translated, misspelt or taken apart."""
    from . import claims, intent
    words, key = " ".join(text.split()).casefold(), claims.claim_key(text)
    if any(" ".join(s.split()).casefold() == words for s in _standing(db)):
        return False
    return holds_token(db, text) or any(
        " ".join(s.split()).casefold() == words or (key and claims.claim_key(s) == key) or
        intent.covers({"statement": s}, text) or
        (len(intent.keywords(s)) >= 3 and intent.covers({"statement": text}, s)) for s in _kept(db))


def of_origin(db, origin, objective) -> str | None:
    """The project a request of `origin` takes its words from: a refresh's item's, a monitor's topic's; else None."""
    kind, _, ref = str(origin).partition(":")
    if kind in ("refresh", "refresh-owner"):
        return of(db, "knowledge", ref)
    return of_words(db, objective) if kind == "monitor" else None


def of_task(db, task) -> str | None:
    """The project a stored task belongs to: its tag, else its origin's (of_origin), else, for a curiosity task, that
    of the subject its decision event records (a record's id, else its key), else of its words."""
    if task.get("project") is not None or task["origin"] != "curiosity":
        return task.get("project") or of_origin(db, task["origin"], task["objective"])
    found = held(db)
    for hid, kid, key in db.execute(
            "SELECT json_extract(detail,'$.autonomy.hypothesis_id'), json_extract(detail,'$.autonomy.knowledge_id'), "
            "coalesce(json_extract(detail,'$.autonomy.key'), json_extract(detail,'$.key')) FROM web_events WHERE "
            "task_id=? AND kind='decision' ORDER BY id", (task["id"],)):
        if hid is not None or kid is not None:
            return found["knowledge"].get(kid) or found["hypothesis"].get(hid)
        if key in found["key"]:
            return found["key"][key]
    return of_words(db, task["objective"])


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
    project and one standing). Reads only. Without `quote` (a Pocket family not marked as the owner's) None: the
    question itself would tell that device that what the owner knows differs by project (v1 F3; v1 F1 had taken its
    statements out); its request goes on with no project, so only standing items are recalled."""
    if not quote:
        return None
    from . import intent, knowledge
    items = [i for i in knowledge.query(db, objective, now)["items"] if intent.covers(i, objective)]
    pairs = [(a, b) for i, a in enumerate(items) for b in items[i + 1:]
             if a.get("project") != b.get("project") and _disagree(a, b)]
    if not pairs:
        return None
    ask = ("Which project is this for? Ask again starting with «for project NAME:», or say «no project» to use only "
           "what applies everywhere.")
    shown = list(dict.fromkeys(x["id"] for pair in pairs for x in pair))[:4]
    by_id = {i["id"]: i for i in items}
    names = sorted({by_id[k]["project"] or "" for k in shown})
    listed = "; ".join(f"#{k} ({'project ' + by_id[k]['project'] if by_id[k]['project'] else 'every project'}) "
                       f"«{knowledge.quote(by_id[k]['statement'])[:120]}»" for k in shown)
    return {"kind": "which_project", "objective": objective, "projects": [n or None for n in names],
            "knowledge_ids": shown,
            "question": f"What I know about this differs by project: {listed}. {ask}"}
