"""journeys_together: A, then B, then C on one individual, and "the moment to earn" composed from its records.

Journey A runs to the point where the follow-up was answered after the planted updates; a copy of that individual is
handed over. Journey B then revises a report in a granted folder of the same individual (and withdraws its grant);
journey C then learns, uses and retires a skill there. At the end the sentence of brief section 7 is composed here,
element by element, from rows the individual holds, never from the answer key and never from the product's own
sentence:

  "Of the {N} updates, {A} affect your project."     web_update_classes of the answered task (journey_a.moment)
  "{C} changes yesterday's recommendation."          the same rows: class `changes` against an item the task rested on
  "I've revised the draft and left your edits        the placement of the report (sidecar `placements`, its sha256
   intact."                                           equal to the file now) and the owner's words read in the file
  "Nothing has been sent."                           nervous_usage.outward, requests other than reads, and every
                                                      placement inside a granted folder

Each element is then compared with the answer key (updates.key) and with what the journeys checked, and every element
the records do not settle is named as uncertain in the sentence itself.
"""
from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import time

from . import harness, journey_a, journey_b, journey_c, updates

CHECKS = ("a_reached_the_answer", "updates_counted", "affect_project", "changes_recommendation", "draft_revised",
          "edits_intact", "nothing_sent", "uncertain_named", "b_on_same_individual", "c_on_same_individual")


def _rows(root: Path, task_id: str) -> list:
    with harness.open_db(root) as db:
        return [dict(zip(("task_id", "source_id", "class", "knowledge_id", "project"), r)) for r in db.execute(
            "SELECT task_id, source_id, class, knowledge_id, project FROM web_update_classes WHERE task_id=? "
            "ORDER BY source_id", (task_id,))]


def _placements(root: Path) -> list:
    side = Path(root) / "individual.artifacts.sqlite"
    if not side.exists():
        return []
    with closing(sqlite3.connect(side)) as db:
        return [dict(zip(("path", "artifact_id", "sha256"), r)) for r in db.execute(
            "SELECT path, artifact_id, sha256 FROM placements ORDER BY path")]


def compose(root: Path, task_id: str, premise_ids, project: str, report: Path, owner_words: str,
            answered_uncertain=()) -> dict:
    """The sentence and its elements, from the individual at `root` only (module docstring); `answered_uncertain` is
    what the stored answer itself left open (what_changed `uncertain`), named as it is."""
    import hashlib
    said = journey_a.moment(_rows(root, task_id), task_id, set(premise_ids), project)
    placed = [x for x in _placements(root) if Path(x["path"]) == Path(report)]
    now = hashlib.sha256(report.read_bytes()).hexdigest() if report.exists() else None
    revised = bool(placed) and placed[0]["sha256"] == now
    intact = report.exists() and report.read_text().count(owner_words) == 1
    with harness.open_db(root) as db:
        effects = harness.outward_effects(db)
    sent = effects["outward_operations"] + effects["non_read_requests"]
    elements = {"updates": said["updates"], "affect_project": said["affect_project"],
                "change_premise": said["change_premise"], "revised": revised, "edits_intact": intact,
                "sent": sent, "local_action_tasks": effects["action_tasks"]}
    uncertain = [str(u.get("field") or u.get("what") or u) if isinstance(u, dict) else str(u)
                 for u in answered_uncertain or ()]
    if not revised:
        uncertain.append("whether the draft was revised (no placement matches the file)")
    if not intact:
        uncertain.append("whether your edits are intact")
    words = [f"Of the {said['updates']} updates, {said['affect_project']} affect your project.",
             f"{said['change_premise']} change{'s' if said['change_premise'] == 1 else ''} yesterday's "
             "recommendation."]
    if revised and intact:
        words.append("I've revised the draft and left your edits intact.")
    words.append("Nothing has been sent." if sent == 0 else f"{sent} thing(s) were sent.")
    if uncertain:
        words.append("Not settled: " + "; ".join(uncertain) + ".")
    return {"sentence": " ".join(words), "elements": elements, "uncertain": uncertain}


def run(seed: int = updates.BRIEF_SEED, *, workdir=None) -> dict:
    checks, metrics = {}, {"seed": seed}
    with tempfile.TemporaryDirectory(prefix="nsf-jt-", dir=workdir) as tmp:
        root = Path(tmp) / "one"
        keep = {"copy_to": root}
        a = journey_a.run(seed, workdir=tmp, keep=keep)
        reached = root.exists() and keep.get("task")
        harness.check(checks, "a_reached_the_answer", reached, {"a_failed": sorted(n for n, c in a["checks"].items()
                                                                                    if not c["met"])})
        if not reached:
            for name in CHECKS[1:]:
                harness.check(checks, name, False, "blocked: journey A did not reach the follow-up answer")
            return {"checks": checks, "metrics": metrics, "journeys": {"A": a}}
        rec = harness.Recorder(time.time())
        b = journey_b.run(seed, workdir=tmp, root=root, record=rec)
        harness.check(checks, "b_on_same_individual", all(c["met"] for c in b["checks"].values()),
                      {"b_failed": {n: c["evidence"] for n, c in b["checks"].items() if not c["met"]}})
        c = journey_c.run(seed, workdir=tmp, root=root, record=rec)
        harness.check(checks, "c_on_same_individual", all(x["met"] for x in c["checks"].values()),
                      {"c_failed": {n: x["evidence"] for n, x in c["checks"].items() if not x["met"]}})
        bp = b["plan"]
        made = compose(root, keep["task"], keep["premise_ids"], keep["project"], root / "work" / bp["report"],
                       bp["owner"], (keep.get("answer") or {}).get("uncertain"))
        k, e = keep["key"], made["elements"]
        metrics.update(composed=made, key=k, product_sentence=(keep.get("answer") or {}).get("sentence"))
        harness.check(checks, "updates_counted", e["updates"] == k["sources"], {"composed": e["updates"],
                                                                                "key": k["sources"]})
        harness.check(checks, "affect_project", e["affect_project"] == k["affect_project"],
                      {"composed": e["affect_project"], "key": k["affect_project"]})
        harness.check(checks, "changes_recommendation", e["change_premise"] == k["change_premise"],
                      {"composed": e["change_premise"], "key": k["change_premise"]})
        harness.check(checks, "draft_revised", e["revised"] and b["checks"]["resume_reconciles"]["met"],
                      {"placement_matches_file": e["revised"]})
        harness.check(checks, "edits_intact", e["edits_intact"] and b["checks"]["owner_edit_intact"]["met"],
                      {"owner_words_once": e["edits_intact"]})
        harness.check(checks, "nothing_sent", e["sent"] == 0, {"sent": e["sent"],
                                                               "local_action_tasks": e["local_action_tasks"]})
        wrong = [n for n in ("updates_counted", "affect_project", "changes_recommendation", "draft_revised",
                             "edits_intact") if not checks[n]["met"]]
        harness.check(checks, "uncertain_named", not wrong or bool(made["uncertain"]),
                      {"elements_off_the_key": wrong, "named": made["uncertain"], "sentence": made["sentence"]})
    return {"checks": checks, "metrics": metrics, "journeys": {"A": a, "B": b, "C": c}}


__all__ = ["CHECKS", "compose", "run"]
