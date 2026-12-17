"""Working memory for a turn (V1 K13, brief 2, spec 5.5): what matters for the current task, assembled from durable
records only (the task table, knowledge, questions, sources; resume.card's fields), and cut to a token limit in a
fixed order.

Sections (each a list of records with their ids):
  goal               the turn's task (never dropped)
  constraints        accepted knowledge the task rests on or its project holds (not contradicted)
  contradictions     live knowledge of the task or its project that a held claim contradicts, with what says otherwise
  open_work          the task's open questions and approvals, and its next recoverable step
  decisions          questions the owner answered for it, items the owner accepted or rejected from it
  evidence           the sources it read, with their versions (address, dates, content digest)
  history            earlier turns of the same project (and Pocket family, for a Pocket task), newest first
  redundant_history  earlier turns that repeat a newer turn's request, or this one's
Under `limit` (tokens, inference.gateway.estimate_tokens of each record's JSON) records are dropped one at a time in
DROP_ORDER, within a section from its end (the oldest history, the last source); `dropped` lists them in that order.
The brief: remove redundant history before decision-critical evidence; preserve constraints, contradictions and
unresolved work. So those three go last, constraints the very last (a broken constraint is the costliest loss). When
the goal alone exceeds the limit, `over_limit` says so. Nothing of another project is read: history and knowledge are
filtered by the task's own project (none: only turns and items of no project)."""
from __future__ import annotations

import json

from . import projects, resume, state

DROP_ORDER = ("redundant_history", "history", "evidence", "decisions", "open_work", "contradictions", "constraints")
MAX_HISTORY = 20
_REFS = ("task_id", "knowledge_id", "question_id", "source_id")


def _cost(item) -> int:
    from ..inference.gateway import estimate_tokens
    return estimate_tokens(json.dumps(item, sort_keys=True))


def _ref(item):
    if "next_step" in item:
        return "next_step"
    return next((item[k] for k in _REFS if k in item), None)


def _said(text) -> str:
    return " ".join(str(text or "").split()).casefold()


def _history(db, task):
    project = task.get("project")
    turns = [t for t in resume.candidates(db, family=task.get("family"), project=project)
             if t["id"] != task["id"] and projects.of(db, "task", t["id"]) == project][:MAX_HISTORY]
    history, redundant, seen = [], [], {_said(task["objective"])}
    for t in turns:                                       # newest first: a repeat of a newer request is redundant
        report = state.task(db, t["id"]).get("result")
        summary = report.get("summary") if isinstance(report, dict) else None
        entry = {"task_id": t["id"], "objective": t["objective"][:300], "status": t["status"],
                 "summary": (summary or "")[:300] or None}
        (redundant if _said(t["objective"]) in seen else history).append(entry)
        seen.add(_said(t["objective"]))
    return history, redundant


def _knowledge(db, task, card):
    """(constraints, contradictions) from the task's records and its project's live items."""
    project = task.get("project")
    ids = {r[0] for r in db.execute("SELECT knowledge_id FROM web_task_premises WHERE task_id=? UNION SELECT id FROM "
                                    "web_knowledge WHERE task_id=?", (task["id"], task["id"]))}
    if project is not None:
        ids |= {int(r[0]) for r in db.execute("SELECT ref FROM web_projects WHERE kind='knowledge' AND project=?",
                                              (project,))}
    live = ",".join("?" * len(state.LIVE_KNOWLEDGE))
    rows = db.execute(f"SELECT id, statement, version, contradicting FROM web_knowledge WHERE status IN ({live}) AND "
                      f"id IN ({','.join('?' * len(ids)) or 'NULL'}) ORDER BY id",
                      (*state.LIVE_KNOWLEDGE, *sorted(ids))).fetchall()
    contradictions = []
    for kid, statement, version, against in rows:
        said = [a.get("text", "")[:200] for a in state.loads(against, []) if isinstance(a, dict) and a.get("text")]
        if said:
            contradictions.append({"knowledge_id": kid, "statement": statement, "version": version, "against": said})
    doubted = {c["knowledge_id"] for c in contradictions}
    constraints = [{"knowledge_id": c["id"], "statement": c["statement"], "version": c["version"]}
                   for c in card["accepted_constraints"] if c["id"] not in doubted]
    return constraints, contradictions


def assemble(db, task_id, now, *, limit) -> dict:
    """The working memory of the turn on `task_id`, within `limit` tokens. None delegates budgeting to the rendered prompt."""
    task = state.task(db, task_id)
    card = resume.card(db, task_id, now)
    constraints, contradictions = _knowledge(db, task, card)
    history, redundant = _history(db, task)
    open_work = [{"question_id": q["id"], "question": q["question"]} for q in card["open_questions"]]
    if card["next_step"]:
        open_work.append({"next_step": card["next_step"]})
    sections = {"constraints": constraints, "contradictions": contradictions, "open_work": open_work,
                "decisions": card["decisions"], "evidence": card["evidence_versions"], "history": history,
                "redundant_history": redundant}
    goal = card["goal"]
    tokens = _cost(goal) + sum(_cost(i) for items in sections.values() for i in items)
    dropped = []
    for name in DROP_ORDER:
        while limit is not None and tokens > limit and sections[name]:
            item = sections[name].pop()
            tokens -= _cost(item)
            dropped.append({"section": name, "ref": _ref(item)})
    return {"task_id": task["id"], "project": task.get("project"), "limit": limit, "tokens": tokens, "goal": goal,
            "sections": sections, "dropped": dropped, "over_limit": limit is not None and tokens > limit, "order": DROP_ORDER,
            "as_of": now}
