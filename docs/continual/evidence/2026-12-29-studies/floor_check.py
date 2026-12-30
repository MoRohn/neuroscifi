#!/usr/bin/env python3
"""Why so few of the scripted requests end well: development needs, asked of the full system, with the product's own word
beside the evaluator's. Development material, not evidence of any study. Adds one record to records.jsonl.

    PYTHONPATH=src python docs/continual/evidence/2026-12-29-studies/floor_check.py NEW_FOLDER
"""
import json
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts/continual")]

import run_studies  # noqa: E402
from neuroscifi.acceptance.continual import arms, run, streams  # noqa: E402

out = run.scratch(sys.argv[1])
built = streams.build("dev", {"floor": (streams.Design(9), list(range(81, 87)))})
asked = [r for s in built["streams"] for n in streams.needs(s["needs"]) for r in (*n.cues, n.competence, n.retest)]
words, said = Counter(), {}
with run.Copy(out / "copy", arms.BASE, run_studies.door(), minute=600) as copy:
    tell = copy.tell
    copy.tell = lambda **command: said.update(tell(**command)) or said
    for n, request in enumerate(asked):
        if n and n % 10 == 0:                           # a few a day: the product has a daily allowance
            copy.suspend(streams.DAY)
        found = copy.ask(request)
        words[f"product: {said['status']}; evaluator: {found.verdict[0]}"] += 1
with closing(sqlite3.connect(out / "copy/profile/neuro.sqlite")) as db:
    episodes = dict(db.execute("SELECT outcome, count(*) FROM nervous_episodes GROUP BY 1"))
    refusals = dict(db.execute("SELECT refusal, count(*) FROM nervous_steps WHERE refusal IS NOT NULL GROUP BY 1"))
row = {"record": "development_check", "use": run.REHEARSAL, "label": "stand-in", "model": "scripted", "clock": "injected",
       "verified_home_episode": False, "requests": len(asked), "words": words, "episodes": episodes, "refused_steps": refusals}
with (HERE / "records.jsonl").open("a") as lines:
    lines.write(json.dumps(row, sort_keys=True) + "\n")
