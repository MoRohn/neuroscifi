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
HOME_STATES = {"above", "visible", "closed", "n/a"}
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
     "console": [("#verdictText", "visible", "verdict"), ("#report h4:text-is('Comparison')", "visible", "comparison"),
                 ("#report .contradiction", "visible", "contradictions"),
                 ("#report h4:text-is('Uncertainties')", "visible", "uncertainties"),
                 ("#limitations", "visible", "limitations"), ("#report h4:text-is('Freshness')", "visible", "freshness"),
                 ("#src-1", "visible", "sources")],
     "pocket": [("#researchview .rverdict", "visible", "verdict"),
                ("#researchview h4:text-is('Contradictions')", "visible", "contradictions"),
                ("#researchview h4:text-is('Uncertainties')", "visible", "uncertainties"),
                ("#researchview h4:text-is('Limitations')", "visible", "limitations"),
                ("#researchview .rfresh", "visible", "freshness"), ("#rsrc-1", "visible", "sources")]},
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
