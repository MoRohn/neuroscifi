"""Local, one-time deadline proposals. No pending records, model calls or implicit approvals."""
from datetime import date, datetime, timedelta
import re

from ..instance.errors import Conflict, ValidationError
from ..webcortex import knowledge, projects

_MOVE = re.compile(r"(?:we|I) moved (?:it|the deadline) to (Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|\d{4}-\d\d-\d\d)[.!]?", re.I)
_FACT = re.compile(r"(?P<label>[^.!?]{1,120}?\bdeadline)\s*(?:is |: ?)(?P<date>.+?)\.?$", re.I)
_DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()


def _date(text):
    for fmt in ("%Y-%m-%d", "%d %B %Y", "%B %d, %Y", "%b %d, %Y", "%A, %b %d, %Y", "%A, %B %d, %Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def _items(db, project):
    for item in knowledge.rows(db, "status='accepted' AND provenance='user_asserted' AND statement LIKE '%deadline%'"):
        if not item["project"] or (project and project != item["project"]):
            continue
        match = _FACT.fullmatch(item["statement"])
        old = match and _date(match["date"])
        if old:
            yield {"id": item["id"], "version": item["version"], "source": item["statement"],
                   "project": item["project"], "label": match["label"], "current": old.isoformat()}


def preview(db, objective):
    if not isinstance(objective, str) or len(objective) > 2000:
        raise ValidationError("Enter a short deadline correction.")
    parsed = projects.parse(objective)
    move = _MOVE.fullmatch(parsed["rest"])
    if not move or (parsed["named"] and not parsed["project"]):
        return None
    active = projects.surface(db, "console")["project"]
    project = parsed["project"] if parsed["named"] else active
    items = list(_items(db, project))
    if not items:
        return None
    target = move[1].lower()
    for item in items:
        old = date.fromisoformat(item["current"])
        if target in _DAYS:
            # Show both weeks. A bare weekday never grants authority to choose one.
            delta = (_DAYS.index(target) - old.weekday()) % 7 or 7
            item["dates"] = [(old + timedelta(days=delta + week)).isoformat() for week in (0, 7)
                             if old.toordinal() + delta + week <= date.max.toordinal()]
        else:
            item["dates"] = [target] if _date(target) and target != item["current"] else []
    return {"kind": "deadline", "choices": items, "active_project": active}


def resolve(db, body, now):
    """Re-read even on refusal. A concurrent writer must also pass the in-transaction check."""
    if type(body["confirm"]) is not bool or type(body["id"]) is not int or type(body["version"]) is not int:
        raise ValidationError("Choose a deadline and confirm or keep it.")
    proposal = preview(db, body["objective"])
    selected = next((item for item in (proposal or {}).get("choices", [])
                     if all(item[key] == body[key] for key in ("id", "version", "project", "source"))), None)
    if not selected:
        raise Conflict("The saved deadline changed. Review the current record before deciding.")
    if not body["confirm"]:
        return {"date": selected["current"], "updated": False}
    value = body["date"]
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\d", value) or not _date(value) or value == selected["current"]:
        raise ValidationError("Choose a different calendar date.")
    statement = selected["label"] + " is " + value + "."
    out = knowledge.assert_fact(db, statement, now, project=selected["project"], expected=selected)
    saved = knowledge.row(db, out["id"])
    if saved["statement"] != statement or saved["status"] != "accepted" or saved["project"] != selected["project"]:
        raise Conflict("The deadline changed again. Review the current record.")
    return {"date": value, "updated": True, "id": saved["id"]}
