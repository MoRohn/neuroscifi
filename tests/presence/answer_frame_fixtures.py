"""One report per form of the answer model (src/neuroscifi/presence/web/answer-model.mjs), as the console receives it
(GET /api/web/tasks/{id}: the whole report in task.result), for the answer frame's checks (LIVING S2b-2, ADR-116):
tests/presence/test_answer_frame.py (node checks, the table of homes) and the browser tests
tests/e2e/test_answer_frame_e2e.py, which plant them as finished tasks. Pocket's shape of each is the real server's
(pocket/server.py task_detail). The shapes follow the report builders (webcortex/synthesis.py, reasoning.py,
orchestrator.py); the words are made up and about fictional things."""
import copy

NOW = 1795176360.0
DAY = 86400


def source(n, **extra):
    return {"n": n, "title": f"Varnel survey page {n}", "url": f"https://site{n}.example/varnel", "domain": f"site{n}.example",
            "published_at": NOW - (10 + n) * DAY, "retrieved_at": NOW - 3600, "retrieval_mode": "live", "kind": "page",
            "cited": True, "source_type": "secondary",
            "flags": {"boilerplate_removed": 0, "hidden_removed": 0, "injection": [], "js_suspected": False,
                      "quarantined_sentences": 0, "truncated": False}, **extra}


def sentence(text, citations, state="supported", **extra):
    return {"text": text, "citations": citations, "claims": ["C1"], "states": {"C1": state}, "hedged": False, **extra}


def item(text, citations, status="corroborated", state="supported"):
    return {"text": text, "type": "quote", "citations": citations, "corroborating": citations[1:], "confidence": 0.9,
            "status": status, "copies": len(citations), "independent_sources": len(citations),
            "verification": {"state": state, "category": "stable", "basis": "corroboration", "reason": "two groups"}}


LENGTH = "The Varnel River is 412 km long."
MOUTH = "The Varnel River flows into Lake Orrin."
SOURCE_RISE = "The Varnel River rises in the Tessaly Hills."


def base(question="How long is the Varnel River?", mode="quick_lookup"):
    return {
        "question": question, "mode": mode, "as_of": NOW, "live": True,
        "answer": [{"text": "3 sources read; 2 statement clusters had usable evidence.", "type": "template",
                    "citations": [1, 2], "confidence": None, "status": "summary"},
                   item(LENGTH, [1, 2]), item(MOUTH, [2, 3])],
        "findings": [{"statement": LENGTH, "citations": [1, 2], "status": "corroborated", "type": "quote",
                      "verification": {"state": "supported"}}],
        "contradictions": [], "uncertainties": [], "limitations": [],
        "freshness": {"class": "stable", "window_seconds": None, "satisfied": True, "newest_source_at": NOW - 11 * DAY},
        "sources": [source(1), source(2), source(3)], "verdict": None, "comparison": None, "methodology": None,
        "usage": {}, "budget": None, "sense": None, "set_aside": {},
        "reasoning": {"generated_by": "model:fake-model", "status": "model", "label": "x", "reason": None,
                      "answer": [sentence(LENGTH, [1, 2])], "rejected": [], "gaps": [], "critique": None, "usage": {}},
        "generated_by": "model:fake-model",
    }


def brief():
    r = base()
    r["reasoning"]["gaps"] = [{"text": "An independent survey of the river's length.", "by": "model"}]
    return r


def findings():
    r = base("What is known about the Varnel River?")
    r["reasoning"]["answer"] = [sentence(LENGTH, [1, 2]), sentence(MOUTH, [2, 3]), sentence(SOURCE_RISE, [3])]
    r["answer"].append(item(SOURCE_RISE, [3, 1]))
    return r


def verdict():
    r = base("Is it true that the Varnel River is 412 km long?", "fact_verification")
    r["verdict"] = {"label": "supported", "state": "supported", "confidence": 0.86, "statement": "The Varnel River is 412 km long",
                    "citations": [1, 2], "independent_groups": {"supporting": 2, "contradicting": 0},
                    "supporting": ["c1", "c2"], "contradicting": [], "basis": "corroboration", "category": "stable",
                    "reasons": ["2 independent source groups agree with the statement; 0 contradict it."]}
    return r


def compare():
    r = base("Compare the Varnel River and the Orrin River.", "comparative")
    r["comparison"] = {"items": ["Varnel River", "Orrin River"], "rows": [
        {"aspect": "length", "A": {"text": "The Varnel River is 412 km long.", "type": "quote", "citations": [1]},
         "B": {"text": "The Orrin River is 268 km long.", "type": "quote", "citations": [2]}},
        {"aspect": "mouth", "A": {"text": "The Varnel River flows into Lake Orrin.", "type": "quote", "citations": [3]},
         "B": None}]}
    r["reasoning"]["answer"] = [sentence("The Varnel River is longer than the Orrin River, 412 km against 268 km.", [1, 2])]
    return r


def memory():
    r = base("How long is the Varnel River?")
    r["memory"] = {"answered_from_memory": True, "knowledge_ids": [7], "provisional_ids": [], "reasons": ["fresh"]}
    r["live"] = False
    for s in r["sources"]:
        s["retrieval_mode"] = "cache"
    return r


def document():
    r = base()
    r["reasoning"] = {"generated_by": "template", "status": "not_configured", "label": "Extractive summary (template)",
                      "reason": "no model is configured", "answer": [], "rejected": [], "gaps": [], "usage": {},
                      "note": {"text": "No language model is set up, so the answer is quoted from the sources."}}
    r["generated_by"] = "template"
    # pieces the table of homes walks: a methodology table and the review link (the console's own sections)
    r["methodology"] = [{"source": 1, "kind": "survey", "design": "field survey", "sample": "3 reaches", "year": 2025}]
    r["consolidation"] = {"provisional": [7]}
    return r


def mild():
    """A brief answer with six mild cautions: three show, the rest wait behind "n more" (all shown below as well)."""
    r = base()
    r["sources"] = [source(1, published_at=None, source_type="tertiary"),
                    source(2, flags={**source(2)["flags"], "js_suspected": True, "hidden_removed": 2}),
                    source(3), source(4, cited=False)]
    r["limitations"] = ["The survey pages give no measurement method."]
    return r


def severe():
    """Findings with severe cautions: contested and single-source items, a contradiction and the cache."""
    r = findings()
    r["answer"].append(item("The Varnel River is 389 km long.", [3], status="contested", state="conflicting"))
    side = lambda n, km: {"id": f"c{n}", "text": f"The Varnel River is {km} km long.", "type": "quote", "citation": n,  # noqa: E731
                          "domain": f"site{n}.example", "published_at": NOW - 11 * DAY, "event_at": None,
                          "source_type": "secondary", "kind": "fact"}
    r["contradictions"] = [{"a": side(1, 412), "b": side(3, 389), "reason": "different values: 412 km vs 389 km",
                            "description": "One source gives 412 km for the river's length, another 389 km.",
                            "assessment": "[1] published; [3] published. Not independently confirmed."}]
    r["uncertainties"] = ["Contested: The Varnel River is 389 km long."]
    return r


def pocketfold():
    """A brief answer whose mild cautions fold on Pocket too: undated, truncated, provisional and hedged come before
    Limitations, so Limitations (shown below on both surfaces) waits behind "n more"; nothing else may."""
    r = base()
    r["sources"] = [source(1, published_at=None), source(2, flags={**source(2)["flags"], "truncated": True}), source(3)]
    r["answer"][1]["status"] = "provisional"
    r["reasoning"]["answer"] = [sentence(LENGTH, [1, 2], hedged=True)]
    r["limitations"] = ["The survey pages give no measurement method."]
    return r


FORMS = {"verdict": verdict, "compare": compare, "memory": memory, "brief": brief, "findings": findings,
         "document": document}
EXTRA = {"mild": (mild, "brief"), "severe": (severe, "findings"), "pocketfold": (pocketfold, "brief")}


def task(report, n=1):
    return {"id": f"0f8fad5b-d9cb-469f-a165-7086772895{n:02d}", "objective": report["question"], "mode": report["mode"],
            "status": "completed", "stage": None, "origin": "console", "created_at": NOW - 600, "finished_at": NOW - 60,
            "updated_at": NOW - 60, "result": copy.deepcopy(report)}


def all_reports():
    """{name: (report, the form the console draws)}"""
    out = {name: (make(), name) for name, make in FORMS.items()}
    out.update({name: (make(), form) for name, (make, form) in EXTRA.items()})
    return out


# ---- the table of homes (ADR-116; BRIEF_S2B2 6) -------------------------------------------------------------------
# Each piece of today's report and where it is after the frame (stage open), with, per surface, what a browser test
# checks: (selector, state, when). state: "above" visible and before the frame, "visible", "closed" (a closed
# disclosure, as today), "n/a" (the surface never showed it). when: the check applies to a report that has the piece:
# None always, "light" a form other than document, "listed" a light form whose list keeps a sentence (the claim
# form does not list again a sentence that only restates the checked claim: the verdict fixture's one sentence),
# "model" a model-written answer, "cautions" and "folds" the reports listed in CAUTIONED and FOLDED, else a report
# key that is not empty (reasoning.<key> for gaps and note).
# folded: inside a section folded by default (ADR-149, details.section / details.rsection), hidden until its heading
# is opened, then visible
HOME_STATES = {"above", "visible", "closed", "folded", "n/a"}
NA = [("", "n/a", None)]
HOMES = [
    {"today": "question, status badge, Live/From cache, Answered from memory, kind, origin and times, cancel, worker "
              "and error lines, Resume/Run again", "after": "unchanged, above the frame",
     "console": [("#report h3.question", "above", None), ("#report p.badges", "above", None)],
     "pocket": [("#researchq", "above", None)]},
    {"today": "model label (parity words), unanswered, note, gaps, rejected, model usage",
     "after": "unchanged, in their section",
     "console": [("#reasoningLabel", "visible", "model"), ("#modelGaps", "visible", "gaps"),
                 ("#report details.tech", "closed", "model")],
     "pocket": [("#rmodellabel", "visible", "model")]},
    {"today": "model answer sentences, citations, claim states, self-check flags",
     "after": "the form's body (a sentence that restates the checked claim: the verdict sentence on top, with its "
              "citations), or for document unchanged",
     "console": [("#answerFrame #modelAnswer li .answermeta a.cite", "visible", "listed")],
     "pocket": [("#answerFrame #rmodelanswer li .cites a", "visible", "listed")]},
    {"today": "extractive answer items with status, confidence, copies, caution",
     "after": "unchanged section; also item blocks in findings and verdict",
     "console": [("#report ol.answers:not(#modelAnswer) li", "visible", None)],
     "pocket": [("#researchbody > p .cites a, #researchbody > blockquote .cites a", "visible", None)]},
    {"today": "verdict, comparison, methodology, contradictions, uncertainties, limitations, freshness, sources, "
              "review link", "after": "unchanged sections, today's order",
     "console": [("#verdictText", "folded", "verdict"), ("#report-comparison table", "folded", "comparison"),
                 ("#report .contradiction", "folded", "contradictions"),
                 ("#report-uncertainties ul", "folded", "uncertainties"),
                 ("#limitations", "folded", "limitations"), ("#report-freshness > :not(summary)", "folded", "freshness"),
                 ("#src-1", "folded", "sources")],
     "pocket": [("#researchview .rverdict", "folded", "verdict"),
                ("#rsec-contradictions ul", "folded", "contradictions"),
                ("#rsec-uncertainties ul", "folded", "uncertainties"),
                ("#rsec-limitations ul", "folded", "limitations"),
                ("#researchview .rfresh", "folded", "freshness"), ("#rsrc-1", "folded", "sources")]},
    {"today": "Budget and usage; Evidence: claims per source; Technical detail", "after": "unchanged, closed as today",
     "console": [("#report details[id^='usage-']", "closed", None), ("#report details.evidence", "closed", None)],
     "pocket": NA},
    {"today": "Pocket: Read aloud, Save for offline, Review evidence, Cancel/Continue, Close, saved-copy line",
     "after": "unchanged", "console": NA,
     "pocket": [("#researchview button:text-is('Save for offline')", "visible", None),
                ("#researchview button:text-is('Review evidence')", "visible", None),
                ("#researchview button:text-is('Close')", "visible", None)]},
    {"today": "(new)", "after": "new: the trust line, the caution words, \"n more\"",
     "console": [("#answerTrust", "visible", None), ("#answerCautions li", "visible", "cautions"),
                 ("#answerMore", "visible", "folds")],
     "pocket": [("#answerTrust", "visible", None), ("#answerCautions li", "visible", "cautions"),
                ("#answerMore", "visible", "folds")]},
    {"today": "methodology table; the review link to provisional knowledge", "after": "unchanged, in their section",
     "console": [("#report h4:text-is('Methodology')", "visible", "methodology"), ("#reviewLink", "visible", "consolidation")],
     "pocket": NA},
    {"today": "notes of the model or the template", "after": "unchanged, in their section",
     "console": [("#reasoningNote", "visible", "note")],
     "pocket": [("#researchview .rnote", "visible", "note")]},
    {"today": "Pocket: Read aloud", "after": "unchanged", "console": NA,
     "pocket": [("#readaloud", "visible", None)]},
    # the caution lines (ADR-065, data-caution) come from the instance's own records, not from a report, so no
    # fixture here carries one: tests/e2e/test_caution_e2e.py and test_pocket_caution_e2e.py open a real run with them
    # under the frame and check each line is visible
]
# the memory fixture's one caution (not checked live) is said by its trust line, not again in the list
CAUTIONED = {"brief", "mild", "severe", "pocketfold"}
# the fixtures whose frame lists no model sentence: the verdict's one sentence restates the checked claim
UNLISTED = {"verdict"}
FOLDED = {"console": {"mild", "pocketfold"}, "pocket": {"pocketfold"}}
# the rows each page's sections below always say in words: the only ones a test accepts behind "n more" (BRIEF_S2B2;
# written here, not read from answer-frame.mjs, so that a change there is caught)
FOLDABLE = {"console": {"undated", "limitations", "tertiary", "needs-javascript", "hidden-removed", "read-not-cited"},
            "pocket": {"undated", "limitations"}}


# ---- V1 P-a: the forms chosen from the report's structure, and their fallbacks -------------------------------------
# revision (report.change: before and after per page), dispute (the verdict's independent groups on both sides, with
# the contradicting sentences), outcome (an action's result.action, built here by the real nervous/report.py). Each
# fallback breaks or leaves out one field the form needs: a malformed field gives the document (plain text), a missing
# one leaves the form unchosen and the report is drawn as before. {name: (report, console form, Pocket form)}.
BASELINE_TASK = "1e0c4f3a-9b2d-4c6e-8f10-2a3b4c5d6e7f"
OLD_LENGTH, NEW_LENGTH = "The Varnel River is 412 km long.", "The Varnel River is 415 km long."
GAUGE = "A gauge station was added at Orrin Ford."


def revision():
    r = base("Has the Varnel survey page changed?", "change_detection")
    r["answer"][0]["text"] = ("Changed since 2026-10-28 (previous check: task 1e0c4f3a): 1 page(s) with different content; "
                              "2 statement(s) new, 1 no longer present (listed under change).")
    r["answer"][1:] = [item(NEW_LENGTH, [1]), item(GAUGE, [1])]
    r["findings"] = []
    r["reasoning"]["answer"] = [sentence("The survey page now gives 415 km for the river's length.", [1])]
    r["change"] = {"baseline_task": BASELINE_TASK, "since": NOW - 23 * DAY, "unchanged": False, "pages": [
        {"url": source(1)["url"], "content_changed": True, "added": [GAUGE, NEW_LENGTH], "removed": [OLD_LENGTH]},
        {"url": source(2)["url"], "content_changed": False, "added": [], "removed": []}]}
    return r


def dispute():
    """A checked claim with one independent group for it and one against; the group against holds two pages of one
    site (a copy counts once), so the side against lists that site once with both citations."""
    r = base("Is it true that the Varnel River is 412 km long?", "fact_verification")
    r["sources"] = [source(1), source(2), source(3, domain="site2.example", url="https://site2.example/varnel-copy")]
    side = lambda cid, n, km: {"id": cid, "text": f"The Varnel River is {km} km long.", "type": "quote", "citation": n,  # noqa: E731
                               "domain": r["sources"][n - 1]["domain"], "published_at": r["sources"][n - 1]["published_at"],
                               "event_at": None, "source_type": "secondary", "kind": "fact"}
    r["verdict"] = {"label": "disputed", "state": "disputed", "confidence": 0.41, "statement": "The Varnel River is 412 km long",
                    "citations": [1, 2, 3], "independent_groups": {"supporting": 1, "contradicting": 1},
                    "supporting": ["c1"], "contradicting": ["c2", "c3"], "basis": "contradiction", "category": "stable",
                    "reasons": ["1 independent source group(s) agree with the statement; 1 contradict it."]}
    r["contradictions"] = [
        {"a": side("c1", 1, 412), "b": side("c2", 2, 389), "reason": "fact check: gives another value", "verdict": True,
         "description": "Sources disagree about the checked statement: [1] supports it, [2] gives another value.",
         "values": None, "assessment": "Counted against the statement in the verdict."},
        {"a": side("c1", 1, 412), "b": side("c3", 3, 389), "reason": "fact check: gives another value", "verdict": True,
         "description": "Sources disagree about the checked statement: [1] supports it, [3] gives another value.",
         "values": None, "assessment": "Counted against the statement in the verdict."}]
    r["answer"][1:] = [item(LENGTH, [1], status="contested", state="disputed")]
    r["reasoning"]["answer"] = [sentence("One survey gives 412 km; two pages of another site give 389 km.", [1, 2, 3], "disputed")]
    return r


def _act(outcome, channel, *, checked=(), undo=(), not_checked=(), reason=None, unchecked=False, performed=2,
         operations=()):
    from neuroscifi.nervous import report as act_report
    r = act_report.build(objective="Tidy the survey notes folder", outcome=outcome, channel=channel, episode="ne_0001",
                         steps=3, levels=["cli"], reason=reason, performed=performed, undo=list(undo), checked=list(checked),
                         unchecked=unchecked, not_checked=list(not_checked), operations=list(operations))
    return {"question": "Tidy the survey notes folder", "mode": "act", **r}


TRASHED = {"undo": "move_path", "from": ".nervous-trash/1795176000000-a1b2c3/old/draft.txt", "to": "old/draft.txt"}
# Day 1 package 4 (review item 5): a written-over file's earlier content, put back by `nsf nervous put-back KEPT`
WRITTEN_OVER = {"undo": "write_file", "path": "notes/plan.txt", "undo_capture": "nc_5e5e5e5e5e5e5e5e5e5e5e5e5e5e5e5e"}


def outcome():
    """Done and checked another way, with a removal that went to the trash and a file written over (each undo is the
    CLI's command)."""
    return _act("verified", "independent", undo=[TRASHED, {"undo": "remove_path", "path": "notes/summary.txt"},
                                                 WRITTEN_OVER],
                checked=[{"p": "file_absent", "subject": "old/draft.txt", "evidence": "read_back"},
                         {"p": "file_exists", "subject": "notes/summary.txt", "evidence": "read_back"}])


def outcome_unchecked():
    """Done, but the check rests on the action's own answer: acted; not checked."""
    return _act("unverified", "same_channel", unchecked=True,
                checked=[{"p": "file_exists", "subject": "notes/summary.txt", "evidence": "acknowledged"}],
                not_checked=[{"p": "same_text", "subject": "notes/summary.txt", "why": "no_reader"}])


def outcome_refused():
    """Not done: refused before anything changed."""
    return _act("refused", "none", reason="out_of_scope", performed=0)


def outcome_failed():
    """Not done, after a file was written (Day 1, DAY1-L01): what was done and how to undo it are still shown."""
    return _act("failed", "none", reason="same_failure_twice", performed=1,
                undo=[{"undo": "write_file", "path": "notes/empty.txt", "undo_capture": "c1"}],
                operations=[{"op": "write_file", "said": "wrote notes/empty.txt"}])


def revision_malformed():
    r = revision()
    r["change"]["pages"][0]["added"] = "a gauge station"          # not a list: the form cannot be read
    return r


def revision_first_check():
    r = revision()
    r["change"] = {"baseline_task": None, "since": None, "unchanged": None, "pages": []}   # the baseline run: no before
    return r


def dispute_malformed():
    """A side cites a source the report does not list: the dispute could not be drawn truthfully."""
    r = dispute()
    r["contradictions"][1]["b"]["citation"] = 9
    return r


def dispute_groups_malformed():
    """The verdict's group counts are not numbers: no dispute is read from them, and the report is drawn as before."""
    r = dispute()
    r["verdict"]["independent_groups"] = {"supporting": "1", "contradicting": 1}
    return r


def dispute_one_sided():
    """The groups say both sides, but no contradicting sentence is in the report to show: the form is not chosen and the
    report is drawn as before (its lead rests on a disputed claim: the document)."""
    r = dispute()
    r["contradictions"] = []
    return r


def outcome_malformed():
    r = outcome()
    r["action"]["outcome"] = "mostly"
    return r


STRUCTURE = {"revision": (revision, "revision", "revision"), "dispute": (dispute, "dispute", "dispute"),
             # Pocket is never sent an action report (pocket/server.py phone_report; Pocket cannot start an action)
             "outcome": (outcome, "outcome", "document"),
             "outcome-unchecked": (outcome_unchecked, "outcome", "document"),
             "outcome-refused": (outcome_refused, "outcome", "document"),
             "outcome-failed": (outcome_failed, "outcome", "document")}
FALLBACKS = {"revision-malformed": (revision_malformed, "document", "document"),
             "revision-first-check": (revision_first_check, "document", "document"),
             "dispute-malformed": (dispute_malformed, "document", "document"),
             "dispute-groups-malformed": (dispute_groups_malformed, "document", "document"),
             "dispute-one-sided": (dispute_one_sided, "document", "document"),
             "outcome-malformed": (outcome_malformed, "document", "document")}


def structure_reports():
    """{name: (report, console form, Pocket form)} for the three forms and each fallback"""
    return {name: (make(), c, p) for name, (make, c, p) in {**STRUCTURE, **FALLBACKS}.items()}
