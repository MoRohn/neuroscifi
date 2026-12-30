#!/usr/bin/env python3
"""A against B outside the sealed set: fresh requests of the same nine families, from seeds of this program's own, asked of the
original commit (A), of this branch with Rest and changes of method on (C), and of this branch with both Rest and Sleep off
(neither). It reads what stopped each task from the product's own rows. Not evidence of a study. Adds records to records.jsonl.

    PYTHONPATH=src python docs/continual/evidence/2026-12-29-studies/a_against_b.py NEW_FOLDER [ROOTS]
"""
import json
import re
import sqlite3
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts/continual")]

import run_studies  # noqa: E402
from neuroscifi.acceptance.continual import arms, cases, run, streams  # noqa: E402

MARK = {"use": run.REHEARSAL, "label": "stand-in", "model": "scripted", "clock": "injected", "verified_home_episode": False}
COPIES = {"A": ("11", "A"), "C": ("11", "C"), "neither": ("10.1", "neither")}


def asked(roots: int) -> list:
    return [r for n in range(roots) for f in cases.families("study") for need in [cases.need("dev", f, f"a-against-b|{n}")]
            for r in need.requests()]


def play(root: Path, config, door, requests) -> list[dict]:
    """For each request: the product's word, the evaluator's, and what the rows say of the task."""
    out = []
    with run.Copy(root, config, door, minute=600) as copy:
        said, tell = {}, copy.tell
        copy.tell = lambda **command: said.update(tell(**command)) or said
        for n, request in enumerate(requests):
            if n and n % 10 == 0:                       # a few a day: the product has a daily allowance
                copy.suspend(streams.DAY)
            found = copy.ask(request)
            out.append({"task": found.task, "status": said["status"], "right": found.verdict[0] == "pass",
                        "why": found.verdict[1].get("why"), "calls": found.calls})
    with closing(sqlite3.connect(root / "profile/neuro.sqlite")) as db:
        for row in out:
            task = row.pop("task")
            one = db.execute("SELECT id, ceiling, outcome FROM nervous_episodes WHERE task_id=?", (task,)).fetchone()
            row |= {"limit": one and one[1], "outcome": one and one[2], "refused": sorted({f"{op}: {why}" for op, why in db.execute(
                "SELECT op, refusal FROM nervous_steps WHERE episode_id=? AND refusal IS NOT NULL", (one[0],))}) if one else []}
    return out


def append(rows) -> None:
    with (HERE / "records.jsonl").open("a") as lines:
        lines.writelines(json.dumps(MARK | row, sort_keys=True) + "\n" for row in rows)


FORMS = {"as asked": lambda text: text, "the same without \"order kept\"": lambda text: text.replace(", order kept", ""),
         "the same with a verb of change": lambda text: re.sub(r"^I want (\S+) to list what is in (\S+),", r"Write what is in \2 to \1,",
                                                               text)}


def forms(out: Path, original: Path, requests) -> None:
    """The requests that A gets right and B refuses, said in three ways: how many each gets right."""
    some = [r for r in requests if re.fullmatch(r"I want [^;]*, order kept; then take the write protection off [^;]*", r.text)]
    door, rows = run_studies.door(original), []
    for form, said in FORMS.items():
        for name in COPIES:
            got = play(out / "forms" / form.replace('"', "") / name, arms.config(*COPIES[name]), door,
                       [replace(r, text=said(r.text)) for r in some])
            rows.append({"record": "a_against_b_form", "form": form, "copy": name, "requests": len(some),
                         "right": sum(g["right"] for g in got), "status": dict(Counter(g["status"] for g in got)),
                         "limit": dict(Counter(g["limit"] for g in got)),
                         "refused": dict(Counter(why for g in got for why in g["refused"]))})
    append(rows)


def main(out: Path, roots: int = 60) -> None:
    out, requests = run.scratch(out), asked(roots)
    with run_studies.original_tree(out / "original") as original, ThreadPoolExecutor(3) as pool:
        door = run_studies.door(original)
        waiting = {n: pool.submit(play, out / n, arms.config(*arm), door, requests) for n, arm in COPIES.items()}
        got = {n: w.result() for n, w in waiting.items()}
        forms(out, original, requests)
    kept = ["order kept" in r.text for r in requests]
    rows = [{"record": "a_against_b", "requests": len(requests), "saying_order_kept": sum(kept),
             "neither_differs_from_C": sum(x != y for x, y in zip(got["neither"], got["C"]))}]
    found = Counter()
    for request, said, a, c in zip(requests, kept, got["A"], got["C"]):
        if (a["status"], a["right"], a["why"]) != (c["status"], c["right"], c["why"]):
            how = "right" if a["right"] else a["why"]
            found[(said, "asks for nothing" if not request.params["effects"] else "asks for a change", a["limit"], a["status"],
                   a["outcome"], how, a["calls"], c["limit"], c["status"], c["why"], c["calls"], "; ".join(c["refused"]))] += 1
    names = ("says_order_kept", "request", "a_limit", "a_status", "a_outcome", "a_files", "a_calls", "b_limit", "b_status",
             "b_files", "b_calls", "b_refused")
    rows += [{"record": "a_against_b_difference", "count": n, **dict(zip(names, key))} for key, n in sorted(found.items(), key=str)]
    append(rows)
    (out / "all.json").write_text(json.dumps({"text": [r.text for r in requests], "kept": kept, **got}))


if __name__ == "__main__":
    main(Path(sys.argv[1]), *map(int, sys.argv[2:]))
