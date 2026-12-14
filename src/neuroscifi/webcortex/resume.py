"""Resume (V1 K4, spec section 5.4): "Pick up where we stopped" and "What changed since we last looked?".

`resolve` is called by orchestrator.submit before prepare() for an owner's ask box (console, Pocket, `nsf web ask`,
voice). It answers a closed set of wordings (intent.resume_intent, rules, never the brief's example sentences alone)
from durable records: it inserts no task, needs no web access and spends no budget, so it answers after a restart,
with web access off and with the day's budget spent.

Candidates are the asker's own tasks, never autonomous ones (orchestrator.user_initiated): a Pocket family's own only;
the owner's console and command line see every owner task (the owner's authority, as their task listing). With a
project active only that project's tasks are candidates. Unresolved work comes first (not finished; partial or failed;
an open question or approval of its own), then the task this surface last talked about (web_surfaces, D-V1), then
recency. Two or more unresolved tasks are one question (kind "which_task"); nothing is guessed.

The state card (`card`) is structured data, each field from stored rows; a field that cannot be established from them
is named in `uncertain`, never filled from wording. A "what changed" request returns the card and the what-changed
fields (whatchanged.build, K2) of the same task."""
from __future__ import annotations

from ..instance.errors import InstanceError
from . import state

MAX_CANDIDATES = 200
CARD_FIELDS = ("goal", "accepted_constraints", "open_questions", "evidence_versions", "decisions", "pending_approvals",
               "completed_effects", "next_step")
_FOR_TASK = ("scope IN ('web:action:' || :t, 'web:research:' || :t, 'web:review:' || :t) OR "
             "scope LIKE 'web:finding:%:' || :t OR (substr(scope, 1, 14) = 'web:knowledge:' AND "
             "CAST(substr(scope, 15) AS INTEGER) IN (SELECT id FROM web_knowledge WHERE task_id = :t))")


def _questions(db, task_id, *, open_):
    where = "resolved_at IS NULL" if open_ else "resolved_at IS NOT NULL"
    return [{"id": r[0], "scope": r[1], "question": r[2][:300], "resolution": r[3], "resolved_at": r[4]}
            for r in db.execute(f"SELECT id, scope, question, resolution, resolved_at FROM pending WHERE {where} AND "
                                f"({_FOR_TASK}) ORDER BY id", {"t": task_id})]


_OFFER = "Accept as knowledge: "          # consolidate._question, the offer of a knowledge candidate


def _offer(scope, question) -> bool:
    """A review offer: the aggregate "N candidates await review" (web:review:), or a knowledge question every part of
    which offers an item to accept (one open question per item: a later question is added to it as an "Update: "
    line). A contradiction, an echo or a failed prediction ("... Keep it as knowledge?") disputes what was concluded."""
    if scope.startswith("web:review:"):
        return True
    return scope.startswith("web:knowledge:") and all(
        line.removeprefix("Update: ").startswith(_OFFER) for line in str(question or "").splitlines() if line.strip())


def unresolved(db, task) -> bool:
    """Unresolved work (spec 5.4): not finished, partial or failed (an interrupted action included), a proposal
    waiting for approval, or an open question of its own, a question disputing what it concluded included. An offer
    to review what a finished task found (_offer) is the knowledge's question, not the task's work left open: it
    stays on the task's card and does not keep the task ahead of later work."""
    if task["status"] not in ("completed", "cancelled") or task.get("stage") == "proposed":
        return True
    return any(not _offer(scope, question) for scope, question in db.execute(
        f"SELECT scope, question FROM pending WHERE resolved_at IS NULL AND ({_FOR_TASK})", {"t": task["id"]}))


def candidates(db, *, family=None, project=None, own_family=None) -> list[dict]:
    """The asker's own non-autonomous tasks, newest first (module docstring). `own_family` (a device the owner marked
    as their own, V1 P-e, asking with no `family`): the owner's tasks and that family's, never another phone family's
    (v1 F1)."""
    from .orchestrator import user_initiated
    where, params = ["1"], []
    if family is not None:
        where.append("family = ?")
        params.append(family)
    if own_family is not None:
        where.append("(family IS NULL OR family = ?)")
        params.append(own_family)
    if project is not None:
        where.append("id IN (SELECT ref FROM web_projects WHERE kind='task' AND project=?)")
        params.append(project)
    rows = db.execute(f"SELECT id, origin, status, stage, objective, updated_at, created_at FROM web_tasks WHERE "
                      f"{' AND '.join(where)} ORDER BY updated_at DESC, created_at DESC, rowid DESC LIMIT ?",
                      (*params, MAX_CANDIDATES)).fetchall()
    return [dict(zip(("id", "origin", "status", "stage", "objective", "updated_at", "created_at"), r)) for r in rows
            if user_initiated(r[1])]


def choose(db, *, family=None, project=None, surface=None, own_family=None) -> dict:
    """{"task_id"} or {"ambiguous": [tasks]} or {"task_id": None} (module docstring)."""
    found = candidates(db, family=family, project=project, own_family=own_family)
    open_work = [t for t in found if unresolved(db, t)]
    if len(open_work) >= 2:
        return {"ambiguous": open_work[:5]}
    if open_work:
        return {"task_id": open_work[0]["id"]}
    if surface is not None:
        from . import projects
        last = projects.surface(db, surface)["task_id"]
        if last is not None and any(t["id"] == last for t in found):
            return {"task_id": last}
    return {"task_id": found[0]["id"] if found else None}


def resolve(db, objective, now, *, origin, family=None, surface=None, project=None, own_family=None) -> dict | None:
    """The answer to a resume or what-changed request, or None when `objective` is not one (submit goes on)."""
    from . import intent
    kind = intent.resume_intent(objective)
    if kind is None:
        return None
    out = answer(db, kind, now, family=family, project=project, surface=surface, own_family=own_family)
    if surface is not None and out.get("task_id") is not None:
        try:                        # D-V1: the subject of this surface's follow-ups; a paused write loses only this
            from ..instance import store
            from . import projects
            with store.write(db):
                projects.remember(db, surface, now, task_id=out["task_id"])
        except InstanceError:
            pass
    return out


def answer(db, kind, now, *, family=None, project=None, surface=None, task_id=None, own_family=None) -> dict | None:
    """resolve's answer without its intent and without remembering the surface's subject: the pages' offer on load or
    return (V1 P-b) reads it, and a "resume" answer writes nothing (whatchanged.build records its triage). With
    `task_id` (the person chose one of a "which_task" question's candidates) that task's card, or None
    when it is not one of the candidates of this family and project."""
    if task_id is not None:
        if not any(t["id"] == task_id for t in candidates(db, family=family, project=project, own_family=own_family)):
            return None
        picked = {"task_id": task_id}
    else:
        picked = choose(db, family=family, project=project, surface=surface, own_family=own_family)
    if "ambiguous" in picked:
        listed = "; ".join(f"«{t['objective'][:100]}» ({t['status']})" for t in picked["ambiguous"])
        return {"kind": "which_task", "intent": kind, "project": project,
                "candidates": [{k: t[k] for k in ("id", "objective", "status", "updated_at")}
                               for t in picked["ambiguous"]],
                "question": f"More than one piece of work is open: {listed}. Which one do you mean? Ask again and "
                            "name it."}
    if picked["task_id"] is None:
        return {"kind": kind, "project": project, "task_id": None, "card": None,
                "said": "There is no earlier work of yours to pick up" + (f" in project {project}." if project else ".")}
    out = {"kind": kind, "project": project, "task_id": picked["task_id"],
           "card": card(db, picked["task_id"], now, knowledge=family is None)}
    if kind == "what_changed":
        from . import whatchanged
        out["what_changed"] = whatchanged.build(db, picked["task_id"], now, knowledge=family is None)
    return out


def _effects(db, task):
    """Completed effects: the action episodes of an action task with their outcome and check channel; a research task
    has none (an empty list, established). None when an action task has no episode row to read."""
    if task["mode"] != "act":
        return []
    rows = db.execute("SELECT id, outcome, channel, steps, finished_at FROM nervous_episodes WHERE task_id=? "
                      "ORDER BY started_at", (task["id"],)).fetchall()
    return [{"episode_id": r[0], "outcome": r[1], "verification": r[2], "steps": r[3], "finished_at": r[4]}
            for r in rows] or None


def _next_step(task, open_questions, approvals):
    status = task["status"]
    if approvals:
        return {"step": "answer", "question_id": approvals[0]["id"], "recoverable": True}
    if open_questions:
        return {"step": "answer", "question_id": open_questions[0]["id"], "recoverable": True}
    if status == "queued":
        return {"step": "wait", "detail": "queued for the worker", "recoverable": True}
    if status in ("partial", "failed", "cancelled"):
        if task["mode"] == "act":      # an action never restarts by itself (rule D3): the owner's decision
            return {"step": "owner_decides", "detail": "the action stopped; nothing restarts by itself",
                    "recoverable": False}
        return {"step": "continue", "detail": "continue the research from its checkpoint (requeue)", "recoverable": True}
    if status == "completed":
        return {"step": "follow_up", "detail": "the work is finished; ask a follow-up", "recoverable": True}
    return None                         # running: whether its worker is alive is read live, not stored


def card(db, task_id, now, *, knowledge=True) -> dict:
    """The state card of a task (module docstring). Without `knowledge` (the asker is a Pocket family not marked as the
    owner's: answer's `family`, v1 F1) no knowledge row is read into it: accepted_constraints is withheld, named in
    `uncertain` (an empty list alone would say there are none)."""
    from . import knowledge as items
    task = state.task(db, task_id)
    uncertain = [] if knowledge else ["accepted_constraints"]
    goal = {"task_id": task["id"], "objective": task["objective"], "mode": task["mode"], "status": task["status"],
            "project": task.get("project"), "asked_at": task["created_at"], "finished_at": task["finished_at"]}
    used = db.execute("SELECT DISTINCT knowledge_id FROM web_task_premises WHERE task_id=?", (task_id,)).fetchall()
    ids = {r[0] for r in used} | {r[0] for r in db.execute("SELECT id FROM web_knowledge WHERE task_id=?", (task_id,))}
    project = task.get("project")
    rows = db.execute(
        f"SELECT id, statement, {items.PROJECT}, provenance, version FROM web_knowledge WHERE "
        f"status='accepted' AND (id IN ({','.join('?' * len(ids)) or 'NULL'}) OR CAST(id AS TEXT) IN (SELECT ref FROM web_projects WHERE "
        "kind='knowledge' AND project=?)) ORDER BY id", (*sorted(ids), project)).fetchall() if knowledge else []
    constraints = [dict(zip(("id", "statement", "project", "provenance", "version"), r)) for r in rows]
    open_questions = _questions(db, task_id, open_=True)
    approvals = [q for q in open_questions if q["scope"].split(":")[1] in ("research", "action")]
    if task.get("stage") == "proposed" and not approvals:
        uncertain.append("pending_approvals")       # a proposal whose question was closed or forgotten
    evidence = [dict(zip(("source_id", "url", "retrieved_at", "published_at", "content_sha256"), r)) for r in
                db.execute("SELECT id, canonical_url, retrieved_at, published_at, content_sha256 FROM web_sources "
                           "WHERE task_id=? ORDER BY id", (task_id,))]
    report = task.get("result") if isinstance(task.get("result"), dict) else {}
    if not evidence and (report.get("sources") or []):
        uncertain.append("evidence_versions")        # the report names sources whose rows are no longer held
    decisions = [{"question_id": q["id"], "scope": q["scope"], "resolution": q["resolution"],
                  "resolved_at": q["resolved_at"]} for q in _questions(db, task_id, open_=False)]
    decisions += [{"knowledge_id": r[0], "status": r[1], "note": r[2]} for r in db.execute(
        "SELECT id, status, note FROM web_knowledge WHERE task_id=? AND status IN ('accepted','rejected') AND "
        "note LIKE 'owner %' ORDER BY id", (task_id,))]
    effects = _effects(db, task)
    if effects is None:
        uncertain.append("completed_effects")
    nxt = _next_step(task, open_questions, approvals)
    if nxt is None:
        uncertain.append("next_step")
    return {"goal": goal, "accepted_constraints": constraints, "open_questions": open_questions,
            "evidence_versions": evidence, "decisions": decisions, "pending_approvals": approvals,
            "completed_effects": effects, "next_step": nxt, "uncertain": uncertain, "as_of": now}
