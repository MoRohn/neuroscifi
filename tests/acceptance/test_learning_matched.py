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
        assert set(n) == {"gaps", "cannot_match", "fidelity_failed", "fidelity_passed", "held", "searched", "tested",
                          "judged", "adopted"}
        assert matched.words(n)
    words = matched.words({"gaps": [{"cause": "poor_decision", "allows": True}], "cannot_match": [{"n": 40}],
                           "fidelity_failed": [["F1", "F3"]], "fidelity_passed": True, "held": ["reference_late"],
                           "searched": 1, "tested": 1,
                           "judged": [{"word": "rejected", "observation": "not_local", "defer_everything": False},
                                      {"word": "eligible", "observation": None, "defer_everything": True}],
                           "adopted": [{"defer_everything": True}]})
    assert words == ["gap_opened:poor_decision", "practice_cannot_match_yet", "fidelity_failed:F1,F3",
                     "fidelity_passed", "explanation_held:reference_late", "searched", "tested",
                     "keep:rejected:not_local", "keep:eligible", "eligible", "adopted", "adopted_defer_everything"]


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
    empty = {"gaps": [], "cannot_match": [], "fidelity_failed": [], "fidelity_passed": False, "held": [],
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
    assert json.dumps(out)


def test_learning_matched_never_runs_the_confirmation():
    with pytest.raises(SystemExit):
        matched.main(["--lives", "25", "--scratch", "/nonexistent", "--out", "/nonexistent/x.json"])
    assert matched.CHECK_LIVES == 24 and driver.PRIMARY_PARTS == ("a", "b")
