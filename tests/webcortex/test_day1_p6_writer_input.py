"""Day 1 package 6 (UAT-09): the research writer is handed the sentence that answers the question.

Live cause (MIND-09 Q15, the page read again on 2026-12-17): the page held four sentences with the age, all were
extracted, and all joined the cluster of a broader sentence about the same subject ("... refers to the minimum
age ...") as merely related members; a report finding is one cluster's representative, so the writer saw only the
broader sentence and answered nothing. The pages below are invented, with the same structure."""
from datetime import datetime, timezone

from neuroscifi.webcortex import claims as C, reasoning as R, synthesis as S
from neuroscifi.webcortex.types import Document

NOW = datetime(2026, 12, 16, 12, tzinfo=timezone.utc).timestamp()
Q = "At what age can you legally buy cider in Velmoria?"
PAGE = "\n".join([
    "The legal cider purchase age in Velmoria refers to the minimum age at which you can legally buy cider.",
    "What is the minimum age to buy cider in Velmoria?",
    "What is the legal age to drink cider in Velmoria?",
    "What happens if you break the legal cider purchase age in Velmoria?",
    "The minimum age to buy cider in Velmoria is generally 17 years old.",
    "You can legally drink cider in Velmoria at age 17.",
])


def _doc(text=PAGE, url="https://ages.example/cider/velmoria"):
    return Document(url=url, final_url=url, canonical_url=url, domain="ages.example", title="Cider Age in Velmoria",
                    text=text, retrieved_at=NOW - 60, retrieval_mode="live", kind="page", published_at=None)


def _report(docs, question=Q):
    claims = [c for d in docs for c in C.extract_claims(d, question)]
    return S.synthesize(question, {"mode": "quick_lookup"}, docs, C.cluster(claims), now=NOW)


def test_the_sentence_with_the_figure_reaches_the_writer():
    handed = [c["text"] for c in R.bundle(_report([_doc()]), Q)["claims"]]
    assert any("17" in t for t in handed), handed


def test_a_question_on_a_page_is_never_a_claim():
    claims = C.extract_claims(_doc(), Q)
    assert claims and not any(c.text.rstrip().endswith("?") for c in claims)


def test_restatements_and_a_related_sentence_from_other_pages():
    """Sources that restate one statement stay one finding with every source counted; a sentence of another page
    that only shares the subject becomes its own finding instead of disappearing behind it."""
    q = "Did the Hera probe reach the asteroid Didymos on 3 November 2026?"
    pages = [("https://a.example/1", "The Hera probe reached the asteroid Didymos on 3 November 2026."),
             ("https://b.example/2", "Hera reached the asteroid Didymos on 3 November 2026, the space agency said."),
             ("https://c.example/3", "After a two-year cruise, ESA's Hera probe reached asteroid Didymos on 3 November "
                                     "2026."),
             ("https://d.example/4", "The Hera probe carries two cubesats that will study the asteroid Didymos.")]
    docs = [Document(url=u, final_url=u, canonical_url=u, domain=u.split("/")[2], title="Hera at Didymos", text=t,
                     retrieved_at=NOW - 60, retrieval_mode="live", kind="page", published_at=NOW - 86400)
            for u, t in pages]
    findings = _report(docs, q)["findings"]
    reached = [f for f in findings if "reached" in f["statement"]]
    assert len(reached) == 1 and reached[0]["independent_sources"] == 3, findings
    assert any("cubesats" in f["statement"] for f in findings), findings


def test_a_stable_fact_needs_no_recent_source():
    """"Recent" does not apply to a stable fact (UAT-09, DAY1-L02): an undated or old page may say how old one must be."""
    for published in (None, NOW - 3 * 365 * 86400):
        d = _doc()
        d.published_at = published
        r = _report([d])
        assert r["freshness"]["class"] == "stable" and r["freshness"]["satisfied"] is True, r["freshness"]
        assert not any(x.startswith("Freshness requirement not met") for x in r["limitations"]), r["limitations"]
        assert "out of date" not in r["answer"][0]["text"], r["answer"][0]["text"]


def test_a_question_about_now_still_needs_a_recent_source():
    q = "Who is the current mayor of Velmoria?"
    d = _doc("Orsk Talven is the current mayor of Velmoria, the city council says.")
    d.published_at = NOW - 3 * 365 * 86400
    r = _report([d], q)
    assert r["freshness"]["class"] != "stable" and r["freshness"]["satisfied"] is False, r["freshness"]


def test_a_short_sentence_with_its_figure_is_a_claim():
    """Development set: "The council has 54 seats." (five words) was below the six-word floor and never read."""
    page = "Brenmouth council is the local authority for the city. The council has 54 seats. See also: the city."
    doc = _doc(page, "https://council.example/brenmouth")
    assert any("54" in c.text for c in C.extract_claims(doc, "How many seats does the Brenmouth council have?"))
    assert not any(c.text.startswith("See also") for c in C.extract_claims(doc, "How many seats does the council have?"))


def test_a_sentence_that_names_its_subject_by_a_pronoun_is_scored_with_the_title():
    """Development set: "It was written by Maren Lisk ..." shared no word with "Who wrote the novel The Salt
    Orchard?", so it scored nothing and was dropped; it is about the page's subject, its title."""
    from dataclasses import replace
    page = "The Salt Orchard is a 1968 novel. It was written by Maren Lisk and won the Corran Prize."
    doc = replace(_doc(page, "https://books.example/salt-orchard"), title="The Salt Orchard")
    texts = [c.text for c in C.extract_claims(doc, "Who wrote the novel The Salt Orchard?")]
    assert any("Maren Lisk" in t for t in texts), texts
