"""Seeds research tasks straight into a console store for the history list's tests, measures and pictures (LIVING S3b,
ADR-120): one of each kind of row the list shows, or N plain completed ones. No worker runs, so nothing moves."""
import time
from contextlib import closing

from neuroscifi.instance import store
from neuroscifi.webcortex import orchestrator, state

# (objective, mode, origin, status, cancel_requested, proposed): one row of each kind the list must show
ROWS = [
    ("How do sea otters keep warm in cold water?", "quick_lookup", "console", "reading", False, False),
    ("Which rivers feed Lake Baikal?", "deep_research", "console", "completed", False, False),
    ("Compare the battery life of three e-readers", "comparative", "cli", "partial", False, False),
    ("What changed in the Halvard tide tables this year?", "change_detection", "monitor:3", "failed", False, False),
    ("When was the Varnel bridge rebuilt?", "fact_verification", "mcp", "cancelled", False, False),
    ("Recent work on okapi conservation", "continuous", "monitor:7", "queued", False, False),
    ("Latest advisories for the zephyr package", "technical", "curiosity", "evaluating", False, False),
]


def seed(path, rows=ROWS, now=None):
    """Writes `rows` (newest first in the list: the first row is the newest) and returns their ids in that order."""
    now = time.time() if now is None else now
    ids = []
    with closing(store.connect(path)) as db:
        state.set_config(db, {"enabled": True}, now)
        for i, (objective, mode, origin, status, cancelling, proposed) in enumerate(reversed(rows)):
            created = now - (len(rows) - i) * 60
            task = orchestrator.submit(db, objective, created, mode=mode, origin=origin, proposed=proposed)
            with store.write(db):
                db.execute("UPDATE web_tasks SET status=?, cancel_requested=?, created_at=?, updated_at=? WHERE id=?",
                           (status, int(cancelling), created, created, task["id"]))
            ids.append(task["id"])
    return ids[::-1]


def plain(n, objective="Question number {i} about the history of tide tables"):
    """N completed questions from the owner console, numbered so each is different."""
    return [(objective.format(i=i + 1), "quick_lookup", "console", "completed", False, False) for i in range(n)]
