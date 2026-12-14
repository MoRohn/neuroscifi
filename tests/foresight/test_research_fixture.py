"""BASELINE of the research path on reworded reports of one company announcement (PREDICTIVE, encounter 4).

These tests pin what the product does TODAY, offline, through the real orchestrator (acceptance.foresight.
research_baseline). They are not a statement of what it should do: a later change that notices "these reports trace
back to one announcement" will move these numbers, and the change then updates the pinned values in the same commit,
on purpose.
"""
import pytest

from neuroscifi.acceptance.foresight import research_baseline as R
from neuroscifi.webcortex.bench import corpus as C
from neuroscifi.webcortex.bench import corpus_announcements as A


@pytest.fixture(scope="module")
def rows():
    return {r["case"]: r for r in R.measure()}


def test_fixture_is_separate_from_the_main_bench_corpus():
    assert len(C.ARTICLES) == 61 and not {a["id"] for a in A.ARTICLES} & set(C.BY_ID)
    assert not {a["host"] for a in A.ARTICLES} & {a["host"] for a in C.ARTICLES}


def test_fixture_reports_are_reworded_with_no_credit_canonical_or_origin_line():
    for page in A.ARTICLES:
        text = " ".join(page["paras"]).lower()
        assert "originally published" not in text and "first appeared" not in text and "republished" not in text
    case = A.CASES[0]
    reports = [A.BY_ID[i] for i in case["reports"]]
    assert len({p["host"] for p in reports}) == 3 and A.BY_ID[case["announcement"][0]]["host"] not in {p["host"] for p in reports}
    assert any('"' in " ".join(p["paras"]) for p in reports)          # at least one quotes the release
    assert len({p["paras"][0] for p in reports}) == 3                 # wording differs page to page


def test_fixture_independent_page_is_searched_below_the_reports():
    from neuroscifi.webcortex.providers.corpus import CorpusProvider
    from neuroscifi.webcortex.types import Query
    case = A.CASES[1]
    hits = CorpusProvider(A.search_results()).search(Query(text=case["question"]), 10)
    urls = [h.url for h in hits]
    independent = A.BY_ID[case["independent"][0]]["url"]
    reports = [A.BY_ID[i]["url"] for i in case["reports"]]
    assert independent in urls and all(urls.index(u) < urls.index(independent) for u in reports)


def test_baseline_three_cases_run_offline_to_completion(rows):
    assert list(rows) == ["announcement-only", "announcement-plus-independent", "independent-three"]
    assert all(r["status"] == "completed" for r in rows.values())


def test_baseline_reading_order_is_fixed_before_reading_and_reads_the_reports_first(rows):
    for r in rows.values():
        assert r["read"] == r["selected"]
    only = rows["announcement-only"]
    assert sorted(only["read"]) == ["R01", "R02", "R03", "R04"]
    plus = rows["announcement-plus-independent"]
    assert plus["read"][-1] == "R09" and plus["pages_read_before_independent"] == 4


def test_baseline_reworded_reports_count_as_separate_groups(rows):
    only = rows["announcement-only"]
    assert len(only["groups"]) == 4 and all(len(g["pages"]) == 1 for g in only["groups"])
    assert all(not g["origin_keys"] and not g["credited"] for g in only["groups"])
    assert only["verdict"]["independent_groups"] == {"contradicting": 0, "supporting": 4}


def test_baseline_announcement_only_is_supported_though_nothing_independent_exists(rows):
    v = rows["announcement-only"]["verdict"]
    assert (v["label"], v["state"], v["basis"]) == ("supported", "supported", "corroboration")
    assert v["reasons"][0] == "4 independent source group(s) agree with the statement; 0 contradict it."
    assert A.CASES[0]["gold_independent_groups"] == 0          # the fixture's own gold: today's verdict overstates


def test_baseline_announcement_plus_independent_counts_the_lab_page_as_one_more_group(rows):
    r = rows["announcement-plus-independent"]
    assert len(r["groups"]) == 5 and ["R09"] in [g["pages"] for g in r["groups"]]
    assert r["verdict"]["label"] == "supported" and r["verdict"]["independent_groups"]["supporting"] == 5


def test_baseline_independent_three_is_supported_by_three_groups(rows):
    r = rows["independent-three"]
    assert len(r["groups"]) == 3 and r["verdict"]["label"] == "supported"
    assert r["verdict"]["reasons"][0] == "3 independent source group(s) agree with the statement; 0 contradict it."


def test_baseline_no_caution_is_shown_with_or_without_detail_for_reworded_reports(rows):
    for case in ("announcement-only", "announcement-plus-independent", "independent-three"):
        assert rows[case]["caution"] == {"detail_off": None, "detail_on": None}


def test_baseline_monitoring_records_no_dependence(rows):
    for case, groups in (("announcement-only", 4), ("announcement-plus-independent", 5), ("independent-three", 3)):
        m = rows[case]["monitoring"]
        assert (m["effective_groups"], m["groups"], m["supporting_groups"]) == (groups, groups, groups)
        assert m["circular"] is False and m["one_family"] is False and m["decision"] == "answer"
