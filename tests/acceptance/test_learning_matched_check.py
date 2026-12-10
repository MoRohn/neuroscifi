"""The check set's measurement of spec 20.5 (acceptance/learning/matched.py, RECURSIVE R3-B matched check): the nights'
outcomes read from the product's own records, M3's per-candidate pairs against each candidate's own parent, and the
four figures against their kill lines. A small learned individual (two epochs of 15 days); the confirmation lives
are never named here."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from neuroscifi.acceptance.learning import driver, learned, matched, worlds


@pytest.fixture(scope="module")
def lived(tmp_path_factory):
    lf = worlds.lives("development", 1)[0]
    folder = tmp_path_factory.mktemp("m") / "learned"
    out = learned.individual(lf, "learned", E=2, T=15, K_a=0, K_b=0, folder=folder, test=False)
    return lf, folder / "individual.db", out


def _adopt(path: Path, parent: str | None = None) -> str:
    """DEFER_EVERYTHING (or RULES_LIKE after a parent) adopted through the product's writers on a planted gap."""
    from neuroscifi.instance import store
    from neuroscifi.learning import candidate, record
    from neuroscifi.learning import rule as seam
    db = store.connect(str(path))
    try:
        last, at = db.execute("SELECT max(id), max(created_at) FROM decisions").fetchone()
        taken = {s for (s,) in db.execute("SELECT stratum FROM learning_gaps WHERE cause='poor_decision'")}
        stratum = next(s for s in record.STRATA if s not in taken)
        gap = record.open_gap(db, stratum=stratum, cause="poor_decision", origin="planted", now=at + 1,
                              refs=[("decision", last)], boundary={"state_version": 0, "horizon": 0, "settled": 0,
                                                                   "wrong": 0})
        params = candidate.DEFER_EVERYTHING if parent is None else candidate.RULES_LIKE
        cid = record.propose(db, gap, destination="procedural", payload=seam.payload(params), now=at + 1,
                             parent_id=parent)
        record.judge(db, cid, training={"n": 0, "arm": "defer_everything" if parent is None else "search"},
                     divergence=0.0, test={"n": 0}, rule_word="eligible", now=at + 1)
        record.activate(db, cid, at + (3 if parent else 2), harness=record.HARNESS_OWNER)   # the second, later
        return cid
    finally:
        db.close()


def test_learning_matched_reads_each_night_from_the_product_s_records(lived):
    _, path, out = lived
    nights = matched.nights_of(path)
    assert len(nights) == len(learned.nights(out)) == 2                  # one Sleep cycle per epoch's night
    for n in nights:
        assert set(n) == {"gaps", "cannot_match", "fidelity_failed", "fidelity_waiting", "fidelity_passed", "held",
                          "searched", "tested", "judged", "adopted"}
        assert matched.words(n)
    night = {"gaps": [{"cause": "poor_decision", "allows": True}], "cannot_match": [{"n": 40}, {"n": 70, "missing":
             ["act"]}], "fidelity_failed": [["F1", "F3"]], "fidelity_waiting": [{"failed": ["F3"], "since": 12}],
             "fidelity_passed": True, "held": ["reference_late"], "searched": 1, "tested": 1,
             "judged": [{"word": "rejected", "observation": "not_local", "defer_everything": False},
                        {"word": "eligible", "observation": None, "defer_everything": True}],
             "adopted": [{"defer_everything": True}]}
    assert matched.words(night) == [
        "gap_opened:poor_decision", "practice_cannot_match_yet", "practice_lacks:act", "fidelity_failed:F1,F3",
        "waiting_after_failed_gate", "fidelity_passed", "explanation_held:reference_late", "searched", "tested",
        "keep:rejected:not_local", "keep:eligible", "eligible", "adopted", "adopted_defer_everything"]
    counts = matched.outcomes(night)
    assert {k: v for k, v in counts.items() if v} == {
        "cannot_match_yet": 1, "practice_unmatched_missing": 1, "fidelity_passed": 1, "F1_failed": 1, "F3_failed": 1,
        "waiting_after_failed_gate": 1, "searched": 1, "tested": 1, "keep:rejected": 1, "keep:eligible": 1,
        "keep:not_local": 1, "eligible": 1, "adopted": 1, "adopted_defer_everything": 1}
    assert {"F2_failed", "F4_failed", "keep:more_variants", "keep:abstained"} <= set(counts)     # zeros named too


def test_learning_matched_tells_a_failed_gate_from_a_night_waiting_after_it(lived, tmp_path):
    """cycle._waiting's row has the gate's shape but spends nothing: it is not a second failure."""
    from neuroscifi.instance import store
    from neuroscifi.learning import config, cycle, record
    _, path, _ = lived
    copy = matched._copy(path, tmp_path / "copy")
    db = store.connect(str(copy))
    try:
        cid = db.execute("SELECT id FROM sleep_cycles ORDER BY opened_at DESC, id DESC LIMIT 1").fetchone()[0]
        last, at = db.execute("SELECT max(id), max(created_at) FROM decisions").fetchone()
        taken = {s for (s,) in db.execute("SELECT stratum FROM learning_gaps WHERE cause='poor_decision'")}
        gap = record.open_gap(db, stratum=next(s for s in record.STRATA if s not in taken), cause="poor_decision",
                              origin="planted", now=at + 1, refs=[("decision", last)],
                              boundary={"state_version": 0, "horizon": 0, "settled": 0, "wrong": 0})
        budget = dict(config.load(db).config.night)
        # through the product's own writer: the gate's row (it spent the pool lives), then a waiting night's row
        cycle._unmatched(db, cid, 900, gap, at + 2, budget, cycle._clocks(), {"fidelity": [3], "n": 70}, 300)
        cycle._unmatched(db, cid, 901, gap, at + 3, budget, cycle._clocks(), {"fidelity": [3], "n": 12})
    finally:
        db.close()
    last = matched.nights_of(copy)[-1]
    assert last["fidelity_failed"] == [["F3"]] and last["fidelity_waiting"] == [{"failed": ["F3"], "since": 12}]
    assert matched.outcomes(last)["F3_failed"] == 1 and matched.outcomes(last)["waiting_after_failed_gate"] == 1


def test_learning_matched_scores_each_kept_candidate_against_its_own_parent(lived, tmp_path, monkeypatch):
    lf, path, out = lived
    copy = matched._copy(path, tmp_path / "copy")
    first = _adopt(copy)
    second = _adopt(copy, parent=first)
    monkeypatch.setattr(matched, "E", 2)
    monkeypatch.setattr(matched, "T", 15)
    (tmp_path / "s").mkdir()
    gains = matched.kept_gains(copy, lf, out["learning"], tmp_path / "s")
    assert [(g["candidate"], g["parent"]) for g in gains] == [(first, "rules-v1"), (second, first)]
    assert [g["defer_everything"] for g in gains] == [True, False]
    for g in gains:
        assert g["gain"] == pytest.approx(g["candidate_per_decision"] - g["parent_per_decision"])
    # each pair differs only by which policy is active: DEFER_EVERYTHING against rules-v1, then RULES_LIKE (rules-v1's
    # choices) against DEFER_EVERYTHING, so the two gains have opposite signs
    assert gains[0]["gain"] != 0 and gains[0]["gain"] * gains[1]["gain"] < 0
    assert not any((tmp_path / "s").iterdir())                          # the copies are gone
    nights = matched.nights_of(copy)
    assert sum(len(n["adopted"]) for n in nights) == 2                  # adopted inside the last night's window


def test_learning_matched_figures_and_kill_lines_by_hand():
    def ind(life, name, figure, nights=None, kept=()):
        epochs = [{"part": "a", "scores": {"V1": {"utility": figure * 10, "decisions": 10}}}]
        out = {"life": life, "name": name, "test": {"epochs": epochs}, "experience": {"cost": {"cpu_seconds": 1.0},
                                                                                       "epochs": []}}
        if nights is not None:
            out["after_experience"] = {"nights": nights, "kept": list(kept), "parent_cpu_seconds": 0.0}
        return out
    empty = {"gaps": [], "cannot_match": [], "fidelity_failed": [], "fidelity_waiting": [], "fidelity_passed": False,
             "held": [],
             "searched": 0, "tested": 0, "judged": [], "adopted": []}
    gap = empty | {"gaps": [{"cause": "poor_decision", "allows": True}]}
    passed = gap | {"fidelity_passed": True, "adopted": [{"defer_everything": False}]}
    run = [ind(0, "unchanged", 0.1), ind(0, "always_defer", 0.0),
           ind(0, "learned", 0.2, [passed], [{"gain": 0.05}]),
           ind(1, "unchanged", 0.1), ind(1, "always_defer", 0.0), ind(1, "learned", 0.1, [gap]),
           ind(2, "unchanged", 0.3), ind(2, "always_defer", 0.0), ind(2, "learned", 0.25, [empty])]
    out = matched.summarize(run, [0, 1, 2])
    assert out["M1"]["value"] == 0.5 and out["M1"]["with_change_allowing_gap"] == 2
    assert out["M2"]["over_lives_that_adopted"]["n"] == 1
    assert out["M2"]["over_lives_that_adopted"]["mean"] == pytest.approx(0.1)
    assert out["M2"]["over_all_lives"]["mean"] == pytest.approx((0.1 + 0.0 - 0.05) / 3)
    assert out["M3"]["value"] == 1.0 and out["M4"]["value"] == 1
    assert out["kill_lines_holding"] == {"M1": False, "M2": False, "M3": False, "M4": True} and out["killed"]
    assert out["night_words"] == {"adopted": 1, "fidelity_passed": 1, "gap_opened:poor_decision": 2, "nothing": 1}
    assert {k: v for k, v in out["night_outcome_counts"].items() if v} == {"adopted": 1, "fidelity_passed": 1}
    assert json.dumps(out)


def test_learning_matched_keeps_the_superseded_run():
    first = {"source": {"head": "a"}, "set": "check set, not the confirmation", "M1": {"value": 0.0}}
    second = {"source": {"head": "b"}, "set": "check set, not the confirmation", "M1": {"value": 0.5}}
    out = matched.superseding(first, second, "match_min 200 could not be reached")
    assert out["set"] == "check set, not the confirmation"
    assert out["runs"] == [first | {"superseded": "match_min 200 could not be reached"}, second]
    assert "superseded" not in first                                    # the earlier record is not changed in place
    third = matched.superseding(out, second | {"M1": {"value": 1.0}}, "again")
    assert [r.get("superseded") for r in third["runs"]] == ["match_min 200 could not be reached", "again", None]
    assert matched.superseding(first, second, None) == {"set": second["set"], "runs": [second]}


def test_learning_matched_trace_days_reaches_the_product_s_settings_and_nothing_else(tmp_path):
    from neuroscifi.acceptance.learning import arms
    from neuroscifi.instance import store
    from neuroscifi.learning import config
    assert arms.LEARNING_CAPS not in driver.learning_settings("propose", 15)            # the default: no caps in the row
    settings = driver.learning_settings("propose", 15, trace_days=900)
    assert settings[arms.LEARNING_CAPS] == {k: d for k, (d, _) in config.CAPS.items()} | {"trace_days": 900}
    spec = arms.spec("learned")
    start = {"op": "start", "arm": spec, "config": {"executive_rule": spec["rule"]}, "learning": settings, "at": 0.0}
    assert driver.wall(start)
    caps = settings[arms.LEARNING_CAPS]
    bad = [{k: v for k, v in caps.items() if k != "traces"}, caps | {"trace_days": 0},
           caps | {"trace_days": config.CAPS["trace_days"][1] + 1}, caps | {"trace_days": True},
           caps | {"trace_days": "900"}, caps | {"trace_days": 900.0}, caps | {"truth": 1}]
    for one in bad:
        with pytest.raises(driver.TruthWall):
            driver.wall(start | {"learning": settings | {arms.LEARNING_CAPS: one}})
    with pytest.raises(driver.TruthWall):
        driver.wall(start | {"learning": settings | {"truth": 1}})
    lf = worlds.lives("development", 1)[0]
    driver.individual(lf, "learned", E=1, T=15, folder=tmp_path / "i", learning="propose", trace_days=900, test=False)
    db = store.connect(str(tmp_path / "i" / "individual.db"))
    try:                                            # saved by the child through learning/config's own writer
        assert config.load(db).config.caps["trace_days"] == 900
    finally:
        db.close()
    jobs = learned.jobs([lf], matched.ARMS, E=1, T=15, K_a=0, K_b=0, trace_days=900)
    assert {j["name"]: j.get("trace_days") for j in jobs} == {"unchanged": None, "learned": 900, "always_defer": None}


def test_learning_matched_reads_the_keep_rule_s_figures_and_keeps_runs():
    assert matched._kept_figures({"gain": 0.02, "gain_low": 0.004, "local": ["change_building", 30, 2.5, 3.0]}) == {
        "gain": 0.02, "gain_low": 0.004, "local_share_weight": pytest.approx(2.5 / 3.0)}
    assert matched._kept_figures({"gain": 0.02, "gain_low": 0.004})["local_share_weight"] is None
    first, second = {"set": "s", "M1": 0}, {"set": "s", "M1": 1}
    kept = matched.superseding({"set": "s", "runs": [first]}, second, None, keep=True)
    assert kept["runs"] == [first, second] and "superseded" not in kept["runs"][0]
    old = {"set": "s", "runs": [first | {"superseded": "earlier"}, first, second]}
    marked = matched.superseding(old, {"set": "s"}, "fixed")             # every block not yet superseded, its own kept
    assert [r.get("superseded") for r in marked["runs"]] == ["earlier", "fixed", "fixed", None]


def test_learning_matched_learned_only_takes_the_comparators_from_the_latest_block_that_lived_them():
    def row(life, u, d):
        return {"life": life, "unchanged": {"figure": u, "cpu_seconds": 2.0, "died": None},
                "always_defer": {"figure": d, "cpu_seconds": 1.0, "died": None},
                "learned": {"figure": 9.0, "cpu_seconds": 3.0, "died": None}}
    record = {"runs": [{"rows": [row(0, 0.5, 0.0)]}, {"rows": [row(0, 0.1, 0.0)]},
                       {"rows": [row(0, 7.0, 7.0)], "comparators": "not rerun: ..."}]}
    k, given = matched.comparators(record)
    assert k == 1 and given == {(0, "unchanged"): {"figure": 0.1, "cpu_seconds": 2.0, "died": None},
                                (0, "always_defer"): {"figure": 0.0, "cpu_seconds": 1.0, "died": None}}
    epochs = [{"part": "a", "scores": {"V1": {"utility": 3.0, "decisions": 10}}}]
    lived = [{"life": 0, "name": "learned", "test": {"epochs": epochs},
              "experience": {"cost": {"cpu_seconds": 4.0}, "epochs": []},
              "after_experience": {"nights": [], "kept": [], "parent_cpu_seconds": 0.0}}]
    out = matched.summarize(lived, [0], given)
    assert out["rows"][0]["unchanged"]["figure"] == 0.1 and out["rows"][0]["learned"]["figure"] == pytest.approx(0.3)
    assert out["rows"][0]["learned_minus_unchanged"] == pytest.approx(0.2)
    assert out["cpu_seconds_per_individual"] == {"unchanged": 2.0, "learned": 4.0, "always_defer": 1.0}


def test_learning_matched_never_runs_the_confirmation():
    with pytest.raises(SystemExit):
        matched.main(["--lives", "25", "--scratch", "/nonexistent", "--out", "/nonexistent/x.json"])
    assert matched.CHECK_LIVES == 24 and driver.PRIMARY_PARTS == ("a", "b")
