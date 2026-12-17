"""Offline probes from the context execution plan. No endpoint or user file is used."""
import runpy
from pathlib import Path

import pytest

BENCH = runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/bench_dialogue_recall.py"))


@pytest.mark.parametrize("change", [{"stale": True}, {"contested": True}, {"status": "provisional"},
                                    {"status": "superseded"}, {"score": None}, {"score": 0.249}])
def test_shortlist_rejects_ineligible_candidates(change):
    item = dict(status="accepted", stale=False, contested=False, id="fact", score=0.9)
    source = {"mode": "semantic", "ranked_by": "rerank"}
    pick = BENCH["shortlist"]
    assert pick([item], source, 0.25) == ["fact"]
    assert pick([item | change], source, 0.25) == []
    assert pick([item], {"mode": "lexical"}, 0.25) == []
    assert pick([item], {"mode": "semantic", "ranked_by": "embed"}, 0.25) == []


def test_recorded_rankings_and_retained_candidates_are_counted_separately():
    result = BENCH["replay"]()
    assert result["rankings_replayed"] == 130
    for category, arms in result["by_split"]["combined"].items():
        for name, metrics in arms.items():
            for key, value in metrics.items():
                assert value == sum(result["by_split"][part][category][name][key]
                                    for part in ("development", "held_out"))
            if name.startswith("probe_"):
                assert metrics["any_gold"] + metrics["any_other"] + metrics["empty"] == metrics["queries"]


def test_history_diagnostics_check_forgetting_and_distinguish_retrieval_from_clipping():
    result = BENCH["history"]()
    assert not any(result["after_forgetting_newest"].values())
    assert result["scan_1024"]["1024"]["retrieved"]
    assert result["scan_1024"]["20"]["retrieved"]
    for mode in ("window_400", "scan_1024"):
        assert all(not x["in_excerpt"] or x["retrieved"] for x in result[mode].values())


def test_live_lexical_fixture_and_archived_runs_cover_the_same_cases():
    current = BENCH["lexical"]()
    recorded = BENCH["replay"]()["by_split"]["combined"]
    assert current.keys() == recorded.keys()
    for category, arms in current.items():
        for arm, metrics in arms.items():
            assert metrics["queries"] == recorded[category][arm]["queries"]
            assert metrics["any_gold"] + metrics["empty"] <= metrics["queries"]
