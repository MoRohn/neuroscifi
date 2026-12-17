"""Resume (V1 K4, spec section 5.4): "Pick up where we stopped" and "What changed since we last looked?".

`resolve` is called by orchestrator.submit before prepare() for an owner's ask box (console, Pocket, `nsf web ask`,
voice). It answers a closed set of wordings (intent.resume_intent, rules, never the brief's example sentences alone)
from durable records: it inserts no task, needs no web access and spends no budget, so it answers after a restart,
with web access off and with the day's budget spent.

Candidates are the asker's own tasks, never autonomous ones (orchestrator.user_initiated): a Pocket family's own only;
the owner's console and command line see every owner task (the owner's authority, as their task listing). With a
project active only that project's tasks are candidates. Work not yet finished comes first (interrupted work among it);
then other unresolved work (partial or failed within the last LEFT_DAYS; an open question or approval of its own);
then work that was interrupted and has finished since; then the task this surface last talked about (web_surfaces,
D-V1), then recency. Two or more tasks of the first group that has any are one question (kind "which_task"); nothing
is guessed.

The state card (`card`) is structured data, each field from stored rows; a field that cannot be established from them
is named in `uncertain`, never filled from wording. Its `permissions` (v1 F3: "what it has permission to do next") are
the live grants covering the places the task acted in and whether the asking surface may ask for an action. A "what changed" request returns the card and the what-changed
fields (whatchanged.build, K2) of the same task."""
from __future__ import annotations

from ..instance.errors import InstanceError
from . import state

MAX_CANDIDATES = 200
CARD_FIELDS = ("goal", "accepted_constraints", "open_questions", "evidence_versions", "decisions", "pending_approvals",
               "completed_effects", "next_step", "permissions")
ASKERS = ("console", "cli", "voice")          # the owner surfaces that may ask for an action (nervous.intake.offer)
MAX_SAID_GRANTS = 3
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


def _asks(db, task_id) -> bool:
    """An open question of the task's own (not an offer to review what it found)."""
    return any(not _offer(scope, question) for scope, question in db.execute(
        f"SELECT scope, question FROM pending WHERE resolved_at IS NULL AND ({_FOR_TASK})", {"t": task_id}))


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


FINISHED = ("completed", "partial", "failed", "cancelled")
LEFT_DAYS = 3.0           # Day 1 (DAY1-R01): a failure older than this is no longer open work a resume names


def choose(db, *, family=None, project=None, surface=None, own_family=None, now=None) -> dict:
    """{"task_id"} or {"ambiguous": [tasks]} or {"task_id": None} (module docstring). Day 1 package 7 (DAY1-R01,
    OPS-20): work not yet finished (an interrupted task among it) comes before what failed or asks; a failure ages out
    after LEFT_DAYS; with nothing open, work that was interrupted and has finished since comes before the surface's
    last subject."""
    import time
    now = time.time() if now is None else now
    found = candidates(db, family=family, project=project, own_family=own_family)
    working = [t for t in found if t["status"] not in FINISHED or t.get("stage") == "proposed"]
    open_work = working or [t for t in found if unresolved(db, t) and not (
        t["status"] in ("failed", "partial") and now - float(t["updated_at"] or 0) > LEFT_DAYS * 86400
        and not _asks(db, t["id"]))]
    if len(open_work) >= 2:
        return {"ambiguous": open_work[:5]}
    if open_work:
        return {"task_id": open_work[0]["id"]}
    if found and db.execute("SELECT 1 FROM web_events WHERE task_id=? AND kind='resumed' LIMIT 1",
                            (found[0]["id"],)).fetchone():
        return {"task_id": found[0]["id"]}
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
    out = answer(db, kind, now, family=family, project=project, surface=surface, own_family=own_family,
                 asker=origin if origin in ASKERS else None)
    if surface is not None and out.get("task_id") is not None:
        try:                        # D-V1: the subject of this surface's follow-ups; a paused write loses only this
            from ..instance import store
            from . import projects
            with store.write(db):
                projects.remember(db, surface, now, task_id=out["task_id"])
        except InstanceError:
            pass
    return out


def answer(db, kind, now, *, family=None, project=None, surface=None, task_id=None, own_family=None,
           asker=None) -> dict | None:
    """resolve's answer without its intent and without remembering the surface's subject: the pages' offer on load or
    return (V1 P-b) reads it, and a "resume" answer writes nothing (whatchanged.build records its triage). With
    `task_id` (the person chose one of a "which_task" question's candidates) that task's card, or None
    when it is not one of the candidates of this family and project. `asker` (an origin of ASKERS) is who asks, for the
    card's permissions; a family or an own family is a phone; else the surface "console" or "cli" names it."""
    if task_id is not None:
        if not any(t["id"] == task_id for t in candidates(db, family=family, project=project, own_family=own_family)):
            return None
        picked = {"task_id": task_id}
    else:
        picked = choose(db, family=family, project=project, surface=surface, own_family=own_family, now=now)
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
    if family is not None or own_family is not None:
        asker = "phone"
    elif asker is None and surface in ASKERS:
        asker = surface
    out = {"kind": kind, "project": project, "task_id": picked["task_id"],
           "card": card(db, picked["task_id"], now, knowledge=family is None, asker=asker)}
    if kind == "what_changed":
        from . import whatchanged
        out["what_changed"] = whatchanged.build(db, picked["task_id"], now, family=family)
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


def _covers(grant, place) -> bool:
    """Whether `grant` covers `place` (device, environment, scope kind, scope value): the same place, or for a folder
    grant a folder holding it."""
    from ..nervous import authority
    device, environment, kind, value = place
    if (grant.device, grant.environment, grant.scope_kind) != (device, environment, kind):
        return False
    return grant.scope_value == value or (kind == "path_prefix" and authority.path_within(value, grant.scope_value))


def _place_name(grant) -> str:
    value = str(grant["place"])
    return (value.rstrip("/").rsplit("/", 1)[-1] or value) if grant["environment"] == "files" else value


def _said(perm, mode, asker) -> str:
    """The permissions in plain words, composed from the fields (never from a model): the same words on every surface."""
    from datetime import datetime, timezone
    from ..nervous import vocab
    if perm["grants"] is None:
        parts = ["Where it may act next cannot be read from the records."]
    elif mode != "act":
        parts = ["It is research: it reads and acts in no place."]
    elif not perm["grants"]:
        parts = ["No permission is in force for the places it acted in."]
    else:
        parts = [f"Allowed in {_place_name(g)} up to {vocab.RISK_WORDS.get(g['risk_max'], g['risk_max'])}, "
                 + (f"until {datetime.fromtimestamp(g['expires_at'], timezone.utc):%d %B %Y}."
                    if g["expires_at"] else "with no end date.") for g in perm["grants"][:MAX_SAID_GRANTS]]
        if len(perm["grants"]) > MAX_SAID_GRANTS:
            parts.append(f"{len(perm['grants']) - MAX_SAID_GRANTS} more permissions cover its places.")
    if asker == "phone":
        parts.append("This phone cannot act.")
    elif perm["may_act"] is None:
        parts.append("Whether an action can be asked for from here is not known.")
    else:
        parts.append("From here an action can be asked for within your permissions." if perm["may_act"]
                     else "No action can be asked for from here now.")
    return " ".join(parts)


def _permissions(db, task, now, asker) -> dict:
    """What the task has permission to do next (brief's opening paragraph; v1 F3): the live grants that cover the
    places it acted in (the grants its allowed steps were decided under: their device, environment and scope), each with
    its highest risk and its expiry; research acts in no place ([]); None when an action's places are not in the
    records. `may_act`: whether `asker` may ask for an action now (nervous.intake.offer with no family; a phone never,
    D-N6); None when the asker is not known. A phone not marked as the owner's gets no grant detail (`withheld`)."""
    if asker == "phone_unmarked":
        return {"may_act": False, "grants": None, "withheld": True, "said": "This phone cannot act."}
    from ..nervous import authority, record
    from . import orchestrator
    grants = []
    if task["mode"] == "act":
        grants = None
        if record.present(db, "nervous_grants") and record.present(db, "nervous_steps"):
            used = {r[0] for r in db.execute(
                "SELECT DISTINCT s.grant_id FROM nervous_steps s JOIN nervous_episodes e ON e.id = s.episode_id "
                "WHERE e.task_id=? AND s.grant_id IS NOT NULL", (task["id"],))}
            every = authority.load(db, revoked=True) if used else []
            places = {(g.device, g.environment, g.scope_kind, g.scope_value) for g in every if g.id in used}
            if places:
                grants = [{"grant_id": g.id, "environment": g.environment, "device": g.device, "place": g.scope_value,
                           "risk_max": g.risk_max, "expires_at": g.expires_at, "origins": list(g.origins)}
                          for g in every if g.live(now) and any(_covers(g, p) for p in places)]
    may_act = None                  # each owner surface written out: an origin passed on is read as a launch site
    if asker == "phone":
        may_act = False
    elif asker == "console":
        may_act = orchestrator.actions_open(db, now, origin="console")
    elif asker == "cli":
        may_act = orchestrator.actions_open(db, now, origin="cli")
    elif asker == "voice":
        may_act = orchestrator.actions_open(db, now, origin="voice")
    out = {"may_act": may_act, "grants": grants}
    out["said"] = _said(out, task["mode"], asker)
    return out


def card(db, task_id, now, *, knowledge=True, asker=None) -> dict:
    """The state card of a task (module docstring). Without `knowledge` (the asker is a Pocket family not marked as the
    owner's: answer's `family`, v1 F1) no knowledge row is read into it: accepted_constraints is withheld, named in
    `uncertain` (an empty list alone would say there are none), and its permissions say only that the phone cannot act
    (v1 F3). `asker`: who asks, for the permissions (answer's)."""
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
    permissions = _permissions(db, task, now, "phone_unmarked" if not knowledge else asker)
    if permissions["grants"] is None and not permissions.get("withheld"):
        uncertain.append("permissions")
    return {"goal": goal, "accepted_constraints": constraints, "open_questions": open_questions,
            "evidence_versions": evidence, "decisions": decisions, "pending_approvals": approvals,
            "completed_effects": effects, "next_step": nxt, "permissions": permissions, "uncertain": uncertain,
            "as_of": now}
