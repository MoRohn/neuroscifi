"""The research adapter of foresight (webcortex/foresee.py, PREDICTIVE spec 1.3 item 8, AM7): the cue words the pages
read so far give, on the three announcement cases and on lookalikes, and that the mode off and observe leave every
research report as it was."""
import pytest

from neuroscifi.acceptance.foresight import research_baseline as R
from neuroscifi.foresight import config as fconfig
from neuroscifi.webcortex import claims, foresee
from neuroscifi.webcortex.bench import corpus as C
from neuroscifi.webcortex.bench import corpus_announcements as A
from neuroscifi.webcortex.types import Document


def doc(url, host, text, title="", published=None):
    return Document(url=url, final_url=url, canonical_url=url, domain=host, title=title or host, text=text,
                    retrieved_at=C.T0, retrieval_mode="live", published_at=published)


def page_doc(page):
    return doc(page["url"], page["host"], " ".join(page["paras"]), page["title"], C.epoch(page["date"]))


def situate(question, docs):
    pages = [(d, claims.extract_claims(d, question)) for d in docs]
    everything = [c for _, found in pages for c in found]
    scored = [claims.score(c, now=C.T0, freshness_class="stable") for c in claims.cluster(everything)]
    return foresee.situation(pages, scored)


def case_docs(case):
    return [page_doc(A.BY_ID[i]) for i in case["pages"]]


# ---- the cue on the three cases -------------------------------------------------------------------------------------

def test_announcement_only_traces_to_one_announcement_with_nothing_independent():
    case = A.CASES[0]
    s = situate(case["question"], case_docs(case))
    assert s.cues.words == ("common_origin", "redundant_confirmation")
    assert sorted(s.classes.values()) == ["derived", "derived", "derived", "own"]
    assert (s.accounts, s.independent, set(s.parties)) == (3, 0, {"kalder"})


def test_announcement_plus_independent_has_one_origin_and_one_observation():
    case = A.CASES[1]
    s = situate(case["question"], case_docs(case))
    assert s.cues.words == ("common_origin", "independent_observation")
    assert s.classes[A.BY_ID["R09"]["url"]] == "observed" and s.classes[A.BY_ID["R05"]["url"]] == "own"
    assert (s.accounts, s.independent) == (3, 1)
    # before the lab record is read, the same pages are a redundant confirmation
    early = situate(case["question"], case_docs(case)[:4])
    assert "redundant_confirmation" in early.cues and early.independent == 0


def test_the_control_rests_on_three_observations_and_no_common_origin():
    case = A.CASES[2]
    s = situate(case["question"], case_docs(case))
    assert s.cues.words == ("independent_observation",)
    assert set(s.classes.values()) == {"observed"} and (s.accounts, s.independent) == (0, 3)


def test_two_pages_are_needed_for_a_common_origin():
    case = A.CASES[0]
    s = situate(case["question"], [page_doc(A.BY_ID["R02"])])
    assert "common_origin" not in s.cues and s.accounts == 1


# ---- lookalikes -----------------------------------------------------------------------------------------------------

Q = "Is it true that the Tessar-5 sensor runs for 40 months on one battery?"
CLAIM = "The Tessar-5 sensor runs for 40 months on one battery"
TERMS = foresee.terms(CLAIM)


def test_a_report_that_quotes_the_release_and_adds_its_own_measurement_is_independent():
    text = (f'In its release the company wrote that "{CLAIM.lower()}". Our lab measured three Tessar-5 sensors on a '
            "test rig: the sensor runs for 40 months on one battery at one reading a minute.")
    assert foresee.classify(text, "sensorlab.example", TERMS, {"kalder"}) == "observed"


def test_a_measurement_the_company_reports_is_not_an_observation():
    text = f"Kalder Systems said its own lab tested the sensor. {CLAIM}, the company added."
    assert foresee.classify(text, "gadgetpost.example", TERMS, {"kalder"}) == "derived"


def test_a_negated_measurement_is_not_an_observation():
    text = f"{CLAIM}. The figure was not measured by anyone outside, and the battery was never tested in the cold."
    assert foresee.classify(text, "blog.example", TERMS, set()) == "unattributed"


def test_an_observation_of_something_else_does_not_make_a_report_independent():
    text = f"{CLAIM}, according to Kalder Systems. We tested the coffee in the press room: it was cold."
    assert foresee.classify(text, "gadgetpost.example", TERMS, {"kalder"}) == "derived"


def test_the_announcers_own_host_is_its_own_page_and_a_shared_quote_is_derived():
    assert foresee.classify(f"{CLAIM}.", "www.kaldersystems.example", TERMS, {"kalder"}) == "own"
    quoted = f'Readers asked about it. "{CLAIM}," the page reads.'
    other = foresee._normal(f"Some text. {CLAIM}. More text.")
    assert foresee.classify(quoted, "aggregator.example", TERMS, set(), [other]) == "derived"
    assert foresee.classify(quoted, "aggregator.example", TERMS, set(), []) == "unattributed"


def test_parties_are_named_speakers_and_sources_not_sentence_openings():
    assert foresee.parties("The Tessar-5 sensor runs long, Kalder Systems said.") == {"kalder"}
    assert foresee.parties("It ships soon, according to the announcement Orvane Labs made.") == {"orvane"}
    assert foresee.parties("The company said it would ship. We said nothing.") == set()


def test_two_announcers_or_an_unattributed_report_are_not_one_origin():
    a = doc("https://a.example/1", "a.example", f"{CLAIM}, Kalder Systems said.")
    b = doc("https://b.example/2", "b.example", f"{CLAIM}, Brightwave Labs said in a statement.")
    s = situate(Q, [a, b])
    assert "common_origin" not in s.cues and len(s.parties) == 2
    c = doc("https://c.example/3", "c.example", f"{CLAIM}, Kalder Systems said.")
    d = doc("https://d.example/4", "d.example", f"{CLAIM}. It is a small grey box.")
    s = situate(Q, [c, d])
    assert "common_origin" not in s.cues and sorted(s.classes.values()) == ["derived", "unattributed"]


def test_the_cue_adds_contradiction_and_stale_from_the_statement():
    a = doc("https://a.example/1", "a.example", f"{CLAIM}, Kalder Systems said.", published=C.T0 - 400 * 86400)
    b = doc("https://b.example/2", "b.example", "The Tessar-5 sensor runs for 20 months on one battery, Kalder Systems "
                                                "said.", published=C.T0 - 400 * 86400)
    pages = [(d, claims.extract_claims(d, Q)) for d in (a, b)]
    scored = [claims.score(c, now=C.T0, freshness_class="stable") for c in claims.cluster(
        [c for _, f in pages for c in f])]
    s = foresee.situation(pages, scored, stale=lambda newest: C.T0 - newest > 365 * 86400)
    assert "contradiction" in s.cues and "stale" in s.cues


# ---- the mode off and observe change no research report ---------------------------------------------------------------

def test_off_and_observe_give_the_same_reports_as_the_baseline():
    off = R.measure()
    assert R.measure("off") == off
    assert R.measure("observe") == off


def test_the_adapter_opens_only_when_the_mode_is_on(tmp_path):
    from neuroscifi.instance import store

    class Run:
        documents, checkpoint = [], {}

        def __init__(self, db):
            self.db = db

        def clock(self):
            return C.T0

        def scored(self, everything):
            return []

        def page_claims(self, doc):
            return []

        def ttl_overrides(self):
            return None
    db = store.create(tmp_path / "a.sqlite", C.T0)
    try:
        assert foresee.open(Run(db)) is None
        fconfig.set_mode(db, "observe")
        assert foresee.open(Run(db)).mode == "observe"
    finally:
        db.close()


@pytest.mark.parametrize("row, mode, parts", [
    ('{"mode": "active"}', "active", set(fconfig.PARTS)),
    ('{"mode": "active", "parts": ["instinct"]}', "active", {"instinct"}),
    ('{"mode": "shadow", "parts": []}', "shadow", set()),
    ('{"mode": "active", "parts": ["instinct", "instinct"]}', "off", set(fconfig.PARTS)),
    ('{"mode": "active", "parts": ["hunch"]}', "off", set(fconfig.PARTS)),
    ('{"mode": "active", "parts": "instinct"}', "off", set(fconfig.PARTS)),
    ('{"mode": "active", "more": 1}', "off", set(fconfig.PARTS)),
])
def test_the_mode_row_may_carry_the_parts_an_ablation_enables(row, mode, parts):
    assert fconfig.parse_mode(row) == mode and fconfig.parse_parts(row) == parts


def test_set_mode_writes_the_parts(tmp_path):
    from neuroscifi.instance import store
    from neuroscifi.instance.errors import ValidationError
    db = store.create(tmp_path / "p.sqlite", C.T0)
    try:
        assert fconfig.parts(db) == frozenset(fconfig.PARTS)
        fconfig.set_mode(db, "active", ["intuition"])
        assert (fconfig.mode(db), fconfig.parts(db)) == ("active", frozenset({"intuition"}))
        fconfig.set_mode(db, "active")
        assert fconfig.parts(db) == frozenset(fconfig.PARTS)
        with pytest.raises(ValidationError):
            fconfig.set_mode(db, "active", ["hunch"])
    finally:
        db.close()
