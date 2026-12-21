"""Offline comparisons with no worker and no real inference or network."""

from contextlib import closing
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from neuroscifi.dialogue import cues, route
from neuroscifi.webcortex import state, orchestrator
from neuroscifi.instance import store
from neuroscifi import cli
from unittest.mock import patch

sys.path[:0] = ["tests/e2e", "tests"]
from test_presence import Spark, CorpusProvider

questions = [
    "When was the Python programming language first released?",
    "Research when the Python programming language was first released.",
    "When was Python first released?",
    "When was Python 3.12 released?",
    "When was the latest version of Python released?",
    "How do I sort a list in Python?",
    "When was the Eiffel Tower built?",
]
out = {}
for q in questions:
    c = cues.read(q)
    r = route.reflex(c, in_talk=False)
    out[q] = {"cues": sorted(c.cues), "route": r.to if r else None}
with TemporaryDirectory() as tmp:
    f = Path(tmp) / "test.sqlite"
    now = time.time()
    with closing(store.create(f, now)) as db:
        state.set_config(db, {"enabled": True}, now)
    objective = "Rename notes.txt to ideas.txt in my workspace"
    rc = cli.main(["web", "ask", "--queue", "--db", str(f), objective])
    with closing(store.connect(f)) as db:
        out["enabled_without_grant"] = {
            "exit": rc,
            "is_action_request": orchestrator.asks_to_act(objective),
            "is_own_file": orchestrator.names_own_files(objective),
            "queue": db.execute(
                "select objective,mode,status from web_tasks"
            ).fetchall(),
        }
queries = []
search = CorpusProvider.search


def record(provider, query, *args, **kwargs):
    queries.append(query.text)
    return search(provider, query, *args, **kwargs)


with TemporaryDirectory() as tmp, patch.object(CorpusProvider, "search", record):
    server = Spark(tmp, delay=0)
    try:
        rc = cli.main(["web", "ask", "--queue", "--db", str(server.path), objective])
        until = time.monotonic() + 30
        while time.monotonic() < until:
            with closing(store.connect(server.path)) as db:
                rows = db.execute("select mode,status from web_tasks").fetchall()
            if rows and rows[0][1] in ("completed", "failed", "partial", "cancelled"):
                break
            time.sleep(0.25)
        out["fixture_only"] = {"exit": rc, "tasks": rows, "search_queries": queries}
    finally:
        server.close()
Path(sys.argv[1]).write_text(json.dumps(out, indent=2))
