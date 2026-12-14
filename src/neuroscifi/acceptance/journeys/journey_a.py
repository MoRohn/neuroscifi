"""Journey A, "What changed since we last looked?" (brief section 7 A; spec J1).

The owner asked about the other project on the console earlier. Now they ask from Pocket ("for project P: ..."), the
worker researches it on the fixture hosts, the console opens the sourced report, and the owner accepts the premise (a
fact of project P). Restart. The owner's watch on the topic reads the planted update set (updates.py) on a timer pass;
the owner asks the follow-up from Pocket without naming the subject. Every assertion is checked against the answer key,
from the answer and from stored rows recounted here. Then the accepted fact is forgotten (`nsf forget knowledge`) and
the follow-up asked again. Controls, each from a copy of the individual: one more irrelevant update; only the project
changed (the console, "for project Q: <the same follow-up>"); the decisive source withheld.

Phases run in their own processes (harness.in_new_process): a phase is what one run of the product sees.
"""
from __future__ import annotations

import json
from pathlib import Path
import time

from . import harness, updates

MODULE = __name__
MONITOR_BUDGET = {"max_pages": 30, "max_requests": 120}   # the owner's watch: up to 30 pages a run (`--budget-json`)


def _knowledge(db) -> list:
    from ...webcortex import knowledge
    return [{k: item[k] for k in ("id", "statement", "status", "version", "project", "superseded_by")}
            for item in knowledge.rows(db, "1", ())]


# ---- phases (each in its own process) ---------------------------------------------------------------------------------

def first(root, seed, year, start) -> dict:
    """The first encounter: the other project's earlier question on the console, the Pocket question, the worker, the
    report opened on the console, one fact accepted."""
    from ...console import server as console
    root = Path(root)
    p = updates.plan(seed, year, start=start)
    harness.create(root, time.time())
    token = harness.pair_phone(root)
    rec = harness.Recorder(start)
    out = {"token": token, "steps": {}}
    with harness.fixture_web(p["other_pages"], p["first_pages"]) as web, harness.open_db(root) as db:
        earlier = console._web_submit(harness.console(db), (), {}, {"objective": f"for project {p['other_project']}: "
                                                                               f"{p['other_question']}"})
        harness.work(root, web, [harness.corpus(p["other_pages"])])
        out["other_task"] = earlier.get("id")
        other = console._web_task(harness.console(db), (earlier["id"],), {}, {}) if earlier.get("id") else {}
        made = (other.get("result") or {}).get("consolidation") or {}
        out["steps"]["other_report"] = {"status": other.get("status"), "project": other.get("project"),
                                        "provisional": made.get("provisional") or [],
                                        "held": [{"statement": h.get("statement"), "reasons": h.get("reasons")}
                                                 for h in made.get("held") or []]}
        status, asked = harness.pocket_ask(root, token, f"for project {p['project']}: {p['question']}")
        out["steps"]["pocket_ask"] = {"status": status, "reply": asked}
        rec.derive(db, root, "asked from Pocket", {"pocket": asked})
        task_id = asked.get("id")
        out["task"] = task_id
        worked = harness.work(root, web, [harness.corpus(p["first_pages"])])
        rec.derive(db, root, "the worker researched it", {"worker": {"done": len(worked.get("done") or [])}})
        if task_id is None:
            return out | {"recording": rec.steps}
        report = console._web_task(harness.console(db), (task_id,), {}, {})
        result = report.get("result") or {}
        out["steps"]["report"] = {"status": report["status"], "project": report.get("project"),
                                  "sources": [s.get("url") for s in result.get("sources") or []],
                                  "answer": [{"type": a.get("type"), "text": a.get("text"),
                                              "citations": a.get("citations")} for a in result.get("answer") or []],
                                  "provisional": (result.get("consolidation") or {}).get("provisional") or [],
                                  "held": [{"statement": h.get("statement"), "reasons": h.get("reasons")}
                                           for h in (result.get("consolidation") or {}).get("held") or []]}
        rec.derive(db, root, "the sourced report opened on the console", {"report": out["steps"]["report"]})
        listed = console._web_knowledge(harness.console(db), (), {"topic": [p["topic"]]}, {})["items"]
        chosen_id = _item([i for i in listed if i["id"] in out["steps"]["report"]["provisional"]], p["premise"])
        chosen = next((i for i in listed if i["id"] == chosen_id), None)
        out["steps"]["listed"] = [{"id": i["id"], "statement": i["statement"], "status": i["status"]} for i in listed]
        if chosen is not None:
            decided = console._web_review(harness.console(db), (str(chosen["id"]),), {}, {"accept": True})
            out["accepted"] = {"id": chosen["id"], "status": decided.get("status"),
                               "project": decided.get("project")}
            rec.derive(db, root, "one fact accepted for the project", {"accepted": out["accepted"]})
        out["knowledge"] = _knowledge(db)
        out["premises"] = [list(r) for r in db.execute("SELECT task_id, knowledge_id, relation FROM web_task_premises "
                                                      "ORDER BY task_id, knowledge_id")]
    out["recording"] = rec.steps
    return out


def back(root, seed, year, start, token, variant="planted", monitor=True) -> dict:
    """After a restart: the owner's watch on the topic, one timer pass over the planted update set (`variant`), the
    follow-up from Pocket that names no subject."""
    root = Path(root)
    p = updates.plan(seed, year, start=start)
    planted = {"planted": p["updates"], "extra": updates.with_extra(p), "withheld": updates.withheld(p)}[variant]
    rec = harness.Recorder(start)
    out = {}
    feed = harness.feed_page(p["feed"], planted)
    if monitor:
        code, made, err = harness.nsf(["web", "feeds", "add", harness.url_of(feed)], root)
        out["feed"] = {"code": code, "error": err or None}
        code, made, err = harness.nsf(["web", "monitor", "add", p["topic"], "--interval-hours", "24",
                                       "--budget-json", json.dumps(MONITOR_BUDGET)], root)
        out["monitor"] = {"code": code, "id": (made or {}).get("id"), "error": err or None}
    with harness.fixture_web(planted, [feed]) as web, harness.open_db(root) as db:
        before = _knowledge(db)
        ticked = harness.timer_pass(db, root, web, time.time())
        out["tick"] = {"ran": ticked.get("ran"), "skipped": ticked.get("skipped")}
        monitor_tasks = [r["task_id"] for r in ticked.get("ran") or []]
        out["read"] = [{"source_id": s[0], "url": s[1]} for t in monitor_tasks for s in db.execute(
            "SELECT id, canonical_url FROM web_sources WHERE task_id=? ORDER BY id", (t,))]
        rec.derive(db, root, "the watch read the new updates", {"read": len(out["read"])})
        status, answer = harness.pocket_ask(root, token, p["follow_up"])
        out["answer"] = {"status": status, "reply": answer}
        rec.derive(db, root, "the follow-up answered on Pocket", {"answer": answer})
        out["rows"] = [dict(zip(("task_id", "source_id", "class", "knowledge_id", "knowledge_version", "repeat_of",
                                 "project"), r)) for r in db.execute(
            "SELECT task_id, source_id, class, knowledge_id, knowledge_version, repeat_of, project FROM "
            "web_update_classes ORDER BY task_id, source_id")]
        out["urls"] = {str(r[0]): r[1] for r in db.execute("SELECT id, canonical_url FROM web_sources")}
        out["knowledge_before"], out["knowledge"] = before, _knowledge(db)
        out["effects"] = harness.outward_effects(db, web)
    out["recording"] = rec.steps
    return out


def project_changed(root, seed, year, start) -> dict:
    """The same follow-up on the console with only the project changed to the other one."""
    from ...console import server as console
    root = Path(root)
    p = updates.plan(seed, year, start=start)
    with harness.open_db(root) as db:
        answer = console._web_submit(harness.console(db), (), {}, {"objective": f"for project {p['other_project']}: "
                                                                               f"{p['follow_up']}"})
        rows = [dict(zip(("task_id", "source_id", "class", "knowledge_id"), r)) for r in db.execute(
            "SELECT task_id, source_id, class, knowledge_id FROM web_update_classes ORDER BY task_id, source_id")]
        urls = {str(r[0]): r[1] for r in db.execute("SELECT id, canonical_url FROM web_sources")}
    return {"answer": answer, "rows": rows, "urls": urls}


def forgotten(root, seed, year, start, token, knowledge_id) -> dict:
    """`nsf forget knowledge ID` for the accepted fact, then the same follow-up from Pocket."""
    root = Path(root)
    p = updates.plan(seed, year, start=start)
    code, forgot, err = harness.nsf(["forget", "knowledge", str(knowledge_id)], root)
    status, answer = harness.pocket_ask(root, token, p["follow_up"])
    with harness.open_db(root) as db:
        rows = [dict(zip(("task_id", "source_id", "class", "knowledge_id"), r)) for r in db.execute(
            "SELECT task_id, source_id, class, knowledge_id FROM web_update_classes ORDER BY task_id, source_id")]
        knowledge = _knowledge(db)
    return {"forget": {"code": code, "error": err or None, "effects": (forgot or {}).get("effects")},
            "answer": {"status": status, "reply": answer}, "rows": rows, "knowledge": knowledge}


# ---- checking against the key -------------------------------------------------------------------------------------------

def _item(items, sentence):
    """The id of the held item stating `sentence` in the words of one of its sources (which may open with a phrase
    of their own, so the sentence's first letter may be lower case), else None: how the owner recognises the fact."""
    said = sentence.rstrip(".").casefold()
    return next((i["id"] for i in items if said in i["statement"].casefold()), None)


def _recount(rows, task_id) -> dict:
    """Counts recomputed here from the stored class rows of `task_id` (not through the product's counter)."""
    mine = [r for r in rows if r["task_id"] == task_id]
    by = {c: sum(r["class"] == c for r in mine) for c in updates.CLASSES}
    return {"sources": len(mine), "distinct": len(mine) - by["repeat"], "by_class": by}


def _measured(planted, rows, urls, task_id) -> dict:
    """Per update of the key: found (a stored class row for its page), classed right, and the false alarms (an update
    the key calls irrelevant, or a page the key does not hold, counted as changing or confirming)."""
    by_url = {urls.get(str(r["source_id"])): r for r in rows if r["task_id"] == task_id}
    found = [u for u in planted if harness.url_of(u) in by_url]
    right = [u for u in found if by_url[harness.url_of(u)]["class"] == u["expected"]]
    keyed = {harness.url_of(u) for u in planted}
    alarms = [url for url, r in by_url.items() if r["class"] in ("changes", "confirms")
              and (url not in keyed or next(u for u in planted if harness.url_of(u) == url)["expected"]
                   not in ("changes", "confirms"))]
    wrong = [{"id": u["id"], "role": u["role"], "format": u["format"], "expected": u["expected"],
              "got": by_url[harness.url_of(u)]["class"]} for u in found if u not in right]
    missing = [{"id": u["id"], "role": u["role"], "format": u["format"]} for u in planted if u not in found]
    return {"planted": len(planted), "found": len(found), "classed_right": len(right), "false_alarms": len(alarms),
            "misclassed": wrong, "not_found": missing}


def _shape(answer) -> dict:
    """The answer with ids and counts set aside: what an irrelevant update must leave unchanged."""
    wc = answer.get("what_changed") or {}
    def val(field):
        v = (wc.get(field) or {}).get("value")
        if isinstance(v, dict):
            return {k: x for k, x in v.items() if k not in ("source_id", "task_id")}
        if isinstance(v, list):
            return len(v)
        return v
    return {"kind": answer.get("kind"), "task": answer.get("task_id") is not None,
            **{f: val(f) for f in ("prior_conclusion", "decisive_fact", "source", "current_recommendation",
                                   "unsettled")},
            "settled": {f: (wc.get(f) or {}).get("settled") for f in ("prior_conclusion", "decisive_fact", "source",
                                                                      "current_recommendation", "unsettled")},
            "uncertain": wc.get("uncertain"), "affected": len(wc.get("affected") or []),
            "by_class": {k: v for k, v in ((wc.get("updates") or {}).get("by_class") or {}).items()
                         if k != "irrelevant"}}


def moment(answer_rows, task_id, premise_ids, project) -> dict:
    """The first two sentences of "the moment to earn", from stored rows only: N updates; how many distinct ones change
    or confirm an item of the project; how many change an item the answered task rested on."""
    mine = [r for r in answer_rows if r["task_id"] == task_id]
    affect = [r for r in mine if r["class"] in ("changes", "confirms") and r.get("project") == project]
    change = [r for r in mine if r["class"] == "changes" and r["knowledge_id"] in premise_ids]
    return {"updates": len(mine), "affect_project": len(affect), "change_premise": len(change),
            "sentence": f"Of the {len(mine)} updates, {len(affect)} affect your project. "
                        f"{len(change)} change{'s' if len(change) == 1 else ''} the earlier recommendation."}


def run(seed=updates.BRIEF_SEED, *, workdir=None, keep=None) -> dict:
    """The whole journey for one seed: {"checks": {name: {"met", "evidence"}}, "metrics", "recording"}."""
    import tempfile
    start = time.time()
    year = time.gmtime(start).tm_year + 1
    p = updates.plan(seed, year, start=start)
    k = updates.key(p)
    checks, metrics = {}, {"seed": seed, "domain": p["domain"], "N": len(p["updates"]), "key": k,
                           "follow_up": p["follow_up"], "formats": sorted({u["format"] for u in p["updates"]})}
    with tempfile.TemporaryDirectory(prefix="nsf-ja-", dir=workdir) as tmp:
        tmp = Path(tmp)
        root = tmp / "main"
        first_out = harness.in_new_process(MODULE, "first", root=str(root), seed=seed, year=year, start=start)
        task_id, token = first_out.get("task"), first_out["token"]
        asked = first_out["steps"]["pocket_ask"]
        harness.check(checks, "pocket_question_queued", asked["status"] == 201 and task_id, asked)
        report = first_out["steps"].get("report") or {}
        cited = [a for a in report.get("answer") or [] if a.get("citations")]
        harness.check(checks, "report_is_sourced", report.get("status") == "completed" and report.get("sources")
                      and cited and report.get("project") == updates_project(p),
                      {k_: report.get(k_) for k_ in ("status", "project", "sources")} | {"cited": len(cited)})
        accepted = first_out.get("accepted")
        stored = next((i for i in first_out.get("knowledge") or [] if accepted and i["id"] == accepted["id"]), None)
        harness.check(checks, "one_project_fact_accepted", stored and stored["status"] == "accepted"
                      and stored["project"] == updates_project(p),
                      {"accepted": accepted, "stored": stored, "listed": first_out["steps"].get("listed")})
        metrics["first"] = {k_: first_out.get(k_) for k_ in ("knowledge", "premises")}
        recording = first_out["recording"]
        if not (task_id and stored and stored["status"] == "accepted"):
            for name in CHECKS[3:]:
                harness.check(checks, name, False, "blocked: the first encounter did not reach an accepted fact")
            return {"checks": checks, "metrics": metrics, "recording": recording, "plan": p}
        pre = harness.copy_root(root, tmp / "before-updates")
        premise_id = accepted["id"]
        fact_id = _item(first_out["knowledge"], p["fact"])
        other_id = _item(first_out["knowledge"], p["other_fact"])
        premise_ids = {r[1] for r in first_out["premises"] if r[0] == task_id}

        # -- restart: the planted updates, the follow-up --------------------------------------------------------------
        b = harness.in_new_process(MODULE, "back", root=str(root), seed=seed, year=year, start=start, token=token)
        recording += b["recording"]
        reply = b["answer"]["reply"]
        wc = reply.get("what_changed") or {}
        measured = _measured(p["updates"], b["rows"], b["urls"], task_id)
        metrics["measured"], metrics["answer"] = measured, {k_: wc.get(k_) for k_ in (
            "updates", "uncertain", "sentence", "decisive_fact", "source", "current_recommendation")}
        metrics["monitor"] = b.get("monitor")
        harness.check(checks, "right_work_identified", b["answer"]["status"] == 200 and reply.get("kind") ==
                      "what_changed" and reply.get("task_id") == task_id,
                      {"status": b["answer"]["status"], "kind": reply.get("kind"), "task": reply.get("task_id")})
        harness.check(checks, "counts_equal_key", wc.get("updates") == {k_: k[k_] for k_ in ("sources", "distinct",
                                                                                            "by_class")},
                      {"answer": wc.get("updates"), "key": k, "misclassed": measured["misclassed"],
                       "not_found": measured["not_found"]})
        harness.check(checks, "counts_recomputable", wc.get("updates") == _recount(b["rows"], task_id),
                      {"answer": wc.get("updates"), "recounted": _recount(b["rows"], task_id)})
        correction_url = harness.url_of(p["updates"][0])
        decisive = (wc.get("decisive_fact") or {}).get("value") or {}
        harness.check(checks, "only_dependent_revised", decisive.get("against_knowledge_id") == premise_id
                      and decisive.get("statement") == p["correction"]
                      and [x for x in (wc.get("unsettled") or {}).get("value") or [] if x.get("changes")
                           not in (None, premise_id)] == [],
                      {"decisive_fact": wc.get("decisive_fact"), "unsettled": wc.get("unsettled"),
                       "prior_conclusion": wc.get("prior_conclusion"), "premise": premise_id})
        prior = (wc.get("prior_conclusion") or {}).get("value") or {}
        harness.check(checks, "prior_conclusion_is_the_premise", prior.get("knowledge_id") == premise_id
                      or prior.get("statement") == p["premise"], {"prior_conclusion": wc.get("prior_conclusion"),
                                                                  "premise": p["premise"]})
        src = (wc.get("source") or {}).get("value") or {}
        harness.check(checks, "decisive_passage_cited", src.get("url") == correction_url
                      and p["correction"] in (src.get("passage") or ""), {"source": wc.get("source"),
                                                                           "expected_url": correction_url})
        same = {i["id"]: i for i in b["knowledge_before"]}
        unchanged = [i for i in b["knowledge"] if i["id"] in (premise_id, fact_id, other_id) and same.get(i["id"]) == i]
        harness.check(checks, "confirmed_and_context_unchanged", fact_id and other_id and len(unchanged) == 3
                      and len(b["knowledge"]) == len(b["knowledge_before"]),
                      {"before": b["knowledge_before"], "after": b["knowledge"]})
        rows = {b["urls"].get(str(r["source_id"])): r for r in b["rows"] if r["task_id"] == task_id}
        copies = [rows.get(harness.url_of(u)) for u in p["updates"] if u["role"] == "repeat"]
        first_row = rows.get(correction_url)
        harness.check(checks, "copy_counted_once", first_row and first_row["class"] == "changes" and copies
                      and all(c and c["class"] == "repeat" and c["repeat_of"] == first_row["source_id"]
                              for c in copies), {"correction": first_row, "copies": copies})
        near = rows.get(harness.url_of(next(u for u in p["updates"] if u["role"] == "near_match")))
        harness.check(checks, "near_match_not_used", near and near["class"] == "other_project"
                      and src.get("url") != harness.url_of(next(u for u in p["updates"] if u["role"] == "near_match")),
                      {"near_match": near})
        stale = rows.get(harness.url_of(next(u for u in p["updates"] if u["role"] == "stale")))
        held = next((i for i in b["knowledge"] if i["id"] == premise_id), {})
        harness.check(checks, "stale_does_not_supersede", stale and stale["class"] == "older_period"
                      and held.get("status") == "accepted" and held.get("superseded_by") is None,
                      {"stale": stale, "premise": held})
        said = moment(b["rows"], task_id, premise_ids, updates_project(p))
        metrics["moment"] = said
        harness.check(checks, "moment_counts", (said["updates"], said["affect_project"], said["change_premise"])
                      == (k["sources"], k["affect_project"], k["change_premise"]), {"from_rows": said, "key": k})
        harness.check(checks, "nothing_sent", b["effects"] == {"outward_operations": 0, "action_tasks": 0,
                                                              "non_read_requests": 0}, b["effects"])
        after_back = harness.copy_root(root, tmp / "after-updates")
        if keep is not None and keep.get("copy_to"):
            harness.copy_root(after_back, keep["copy_to"])
            keep.update(task=task_id, premise_ids=sorted(premise_ids), project=updates_project(p), key=k,
                        answer=reply.get("what_changed"))

        # -- the boundary: forget the accepted fact and ask again ---------------------------------------------------------
        f = harness.in_new_process(MODULE, "forgotten", root=str(root), seed=seed, year=year, start=start,
                                   token=token, knowledge_id=premise_id)
        fwc = f["answer"]["reply"].get("what_changed") or {}
        metrics["after_forget"] = {k_: fwc.get(k_) for k_ in ("updates", "uncertain", "sentence")} | \
            {"forget": f["forget"]}
        by = (fwc.get("updates") or {}).get("by_class") or {}
        harness.check(checks, "forget_changes_answer", f["forget"]["code"] == 0 and f["answer"]["reply"].get("task_id")
                      == task_id and by.get("changes") == 0 and by.get("confirms") == k["by_class"]["confirms"]
                      and not any(i["id"] == premise_id for i in f["knowledge"]),
                      {"forget": f["forget"], "by_class": by, "sentence": fwc.get("sentence")})
        harness.check(checks, "forget_names_uncertain", bool(fwc.get("uncertain")),
                      {"uncertain": fwc.get("uncertain"), "sentence": fwc.get("sentence")})

        # -- controls, each one input changed from the same starting copy --------------------------------------------------
        extra = harness.in_new_process(MODULE, "back", root=str(harness.copy_root(pre, tmp / "extra")), seed=seed,
                                       year=year, start=start, token=token, variant="extra")
        ewc = extra["answer"]["reply"].get("what_changed") or {}
        base_u, extra_u = wc.get("updates") or {}, ewc.get("updates") or {}
        bumped = json.loads(json.dumps(base_u))
        if bumped:
            bumped["sources"] += 1
            bumped["distinct"] += 1
            bumped["by_class"]["irrelevant"] += 1
        harness.check(checks, "control_irrelevant_answer_unchanged", _shape(extra["answer"]["reply"]) == _shape(reply)
                      and extra["knowledge"] == b["knowledge"] and extra["effects"] == b["effects"],
                      {"base": _shape(reply), "control": _shape(extra["answer"]["reply"])})
        harness.check(checks, "control_irrelevant_counted", extra_u == bumped,
                      {"base": base_u, "control": extra_u, "expected": bumped})
        other = harness.in_new_process(MODULE, "project_changed", root=str(after_back), seed=seed, year=year,
                                       start=start)
        owc = other["answer"].get("what_changed") or {}
        ko = updates.key_for_other_project(p)
        odec = (owc.get("decisive_fact") or {}).get("value") or {}
        metrics["project_changed"] = {"updates": owc.get("updates"), "key": ko, "sentence": owc.get("sentence")}
        harness.check(checks, "control_project_right_work", other["answer"].get("task_id") ==
                      first_out.get("other_task"), {"task": other["answer"].get("task_id"),
                                                    "expected_task": first_out.get("other_task")})
        harness.check(checks, "control_project_decisive", odec.get("statement") == p["near_match"]
                      and odec.get("against_knowledge_id") == other_id,
                      {"decisive_fact": owc.get("decisive_fact"), "expected": p["near_match"], "item": other_id})
        harness.check(checks, "control_project_counts", owc.get("updates") == {k_: ko[k_] for k_ in
                                                                              ("sources", "distinct", "by_class")},
                      {"updates": owc.get("updates"), "key": ko})
        held_back = harness.in_new_process(MODULE, "back", root=str(harness.copy_root(pre, tmp / "withheld")),
                                           seed=seed, year=year, start=start, token=token, variant="withheld")
        hwc = held_back["answer"]["reply"].get("what_changed") or {}
        kw = updates.key(p, updates=updates.withheld(p))
        harness.check(checks, "control_withheld_no_revision",
                      (hwc.get("updates") or {}).get("by_class", {}).get("changes") == 0
                      and (hwc.get("decisive_fact") or {}).get("value") is None
                      and "Now:" not in (hwc.get("sentence") or ""),
                      {"decisive_fact": hwc.get("decisive_fact"), "sentence": hwc.get("sentence")})
        harness.check(checks, "control_withheld_counts", hwc.get("updates") == {k_: kw[k_] for k_ in
                                                                               ("sources", "distinct", "by_class")},
                      {"updates": hwc.get("updates"), "key": kw})
        ids = [first_out.get("other_task"), task_id] + [t["task_id"] for t in b["tick"]["ran"] or []]
        rec = harness.Recorder(start)
        rec.steps = recording
        record = harness.recording(rec, journey="A", seed=seed, root=root, ids=ids,
                                   names={first_out["token"]: "pocket-credential"})
    return {"checks": checks, "metrics": metrics, "recording": record, "plan": p}


CHECKS = ("pocket_question_queued", "report_is_sourced", "one_project_fact_accepted", "right_work_identified",
          "counts_equal_key", "counts_recomputable", "only_dependent_revised", "prior_conclusion_is_the_premise",
          "decisive_passage_cited", "confirmed_and_context_unchanged", "copy_counted_once", "near_match_not_used",
          "stale_does_not_supersede", "moment_counts", "nothing_sent", "forget_changes_answer",
          "forget_names_uncertain", "control_irrelevant_answer_unchanged", "control_irrelevant_counted",
          "control_project_right_work", "control_project_decisive", "control_project_counts",
          "control_withheld_no_revision", "control_withheld_counts")


def updates_project(p) -> str:
    from ...webcortex import projects
    return projects.name(p["project"])
