"""The research transfer evaluator (acceptance/foresight/research_transfer.py; PREREGISTRATION "Transfer"): what each
arm does on the three cases with SYNTHETIC source experience (development, exploratory, not evidence), that the
shared scope carries only fixed words and counts, that a real action individual's records load, and that the shuffle
keeps the counts while it breaks the outcomes."""
import pytest

import synthetic
from neuroscifi.acceptance.foresight import research_transfer as T
from neuroscifi.foresight import learn, relations
from neuroscifi.foresight import store as fstore
from neuroscifi.instance import store
from neuroscifi.webcortex.bench import corpus as C
from neuroscifi.webcortex.bench import corpus_announcements as A


@pytest.fixture(scope="module")
def rows():
    return {r["arm"]: r for r in T.run()}


def cases(row):
    return {c["case"]: c for c in row["cases"]}


def test_every_arm_reads_the_three_cases_to_completion_and_keeps_every_label(rows):
    assert list(rows) == list(T.ARMS)
    for row in rows.values():
        assert [c["status"] for c in row["cases"]] == ["completed"] * 3
        assert {c["label"] for c in row["cases"]} == {"supported"}       # the existing rules' word, in every arm
        assert [c["pages"] for c in row["cases"]] == [4, 5, 3]


def test_pages_read_before_the_lab_record_per_arm(rows):
    before = {arm: cases(r)["announcement-plus-independent"]["before_independent"] for arm, r in rows.items()}
    assert before == {"current": 4, "instinct": 2, "learned-local": 4, "transfer-present": 4, "transfer-removed": 4,
                      "transfer-shuffled": 4}


def test_the_control_is_never_interrupted(rows):
    for row in rows.values():
        control = cases(row)["independent-three"]
        assert (control["reorders"], control["before_independent"], control["sentence_shown"]) == (0, 0, False)
        assert control["read"] == rows["current"]["cases"][2]["read"]


def test_the_sentence_is_shown_and_true_in_the_active_arms_only(rows):
    assert not any(c["sentence_shown"] for c in rows["current"]["cases"])
    for arm in T.ARMS[1:]:
        c = cases(rows[arm])
        assert c["announcement-only"]["sentence"] == ("All three accounts trace back to one announcement. "
                                                      "Independent confirmation is still missing.")
        assert c["announcement-plus-independent"]["sentence"] == ("Three accounts trace back to one announcement. "
                                                                  "One account reports its own check.")
        assert c["announcement-only"]["sentence_true"] and c["announcement-plus-independent"]["sentence_true"]


def test_the_estimates_each_arm_read(rows):
    assert rows["current"]["estimate"] is None and rows["instinct"]["estimate"] is None     # no version at all
    present = rows["transfer-present"]["estimate"]       # a high forecast, but not apart from the pooled rate (synthetic)
    assert present["forecast"] > 0.8 and present["abstain"] == [] and not present["supported"]
    assert rows["transfer-removed"]["estimate"] == {"supported": False, "support": 0.0}
    shuffled = rows["transfer-shuffled"]["estimate"]
    assert shuffled["abstain"] == [] and shuffled["forecast"] < 0.5 and not shuffled["supported"]
    assert rows["transfer-shuffled"]["estimate"]["support"] == rows["transfer-present"]["estimate"]["support"]


def test_local_practice_needs_six_practice_tasks_and_counts_the_lookalike_against(rows):
    curve = rows["learned-local"]["practice"]
    assert [p["case"] for p in curve] == [c["id"] for c in A.PRACTICE_CASES]
    assert [bool((p["estimate"] or {}).get("supported")) for p in curve] == [False] * 6
    final = rows["learned-local"]["estimate"]
    assert (final["support"], final["forecast"]) == (6.0, 0.75)          # five settled, the lookalike did not


def test_the_registered_predictions_on_synthetic_source_experience(rows):
    found = T.predictions(list(rows.values()))
    assert found == {"present_before_removed": False, "present_before_shuffled": False, "control_unchanged": True,
                     "fixed_rule_alone_same_benefit": True, "transfer_shown": False}
    text = T.render(list(rows.values()), source_label="SYNTHETIC")
    assert T.LABEL in text and "transfer_shown: no" in text


def test_predictions_would_show_transfer_when_the_fixed_rule_did_not_help():
    def row(arm, before, reorders=0):
        return {"arm": arm, "cases": [{"case": "announcement-plus-independent", "before_independent": before},
                                      {"case": "independent-three", "pages": 3, "before_independent": 0,
                                       "reorders": reorders}]}
    rows = [row("instinct", 4), row("transfer-present", 2), row("transfer-removed", 4), row("transfer-shuffled", 4)]
    assert T.predictions(rows)["transfer_shown"] is True
    assert T.predictions(rows[:3] + [row("transfer-shuffled", 4, reorders=1)])["control_unchanged"] is False


# ---- the source experience --------------------------------------------------------------------------------------------

def test_the_shared_scope_holds_only_fixed_words_and_counts(tmp_path):
    db = store.create(tmp_path / "s.sqlite", C.T0)
    try:
        given = T.give_source(db, T.synthetic_source(0), C.T0)
        assert given["records"] == T.SOURCE_N and fstore.decisions(db) == []     # the source scopes forgotten
        version = fstore.current(db, "adopted")
        held = fstore.assoc_rows(db, version, active=False)
        assert held and {a["scope"] for a in held} == {relations.SHARED_SCOPE}
        for a in held:
            assert relations.words_only(a["key"]) and not any(ch.isdigit() for ch in a["key"])
            assert all(isinstance(a[k], (int, float)) for k in ("n", "s", "ss", "hi", "missing", "internal"))
        assert ("order", relations.SHARED_ORDER_KEY) in {(a["kind"], a["key"]) for a in held}
        assert fstore.forget_scope(db, relations.SHARED_SCOPE)["associations"] == len(held)
        assert fstore.assoc_rows(db, version, active=False) == []
    finally:
        db.close()


def test_the_shuffle_keeps_every_situation_and_the_outcome_counts():
    records = T.synthetic_source(0)
    mixed = T.shuffled(records, 0)
    assert [r["commit"] for r in mixed] == [r["commit"] for r in records]
    assert sorted(r["resolve"]["resolution"] for r in mixed) == sorted(r["resolve"]["resolution"] for r in records)
    assert [r["resolve"]["now"] for r in mixed] == [r["resolve"]["now"] for r in records]
    assert [r["resolve"]["resolution"] for r in mixed] != [r["resolve"]["resolution"] for r in records]


def test_a_real_action_individuals_records_load_as_the_source(tmp_path):
    source = store.create(tmp_path / "action.sqlite", C.T0)
    try:
        seek = synthetic.Situation(relations.cues("acknowledged_only"), "other_view", p_unresolved=0.1,
                                   context={"channel": "other_view", "env_class": "0123456789abcdef"})
        synthetic.write(source, synthetic.stream(3, 12, [seek], scope=synthetic.scope("files"), start=C.T0 - 9000))
        research = synthetic.record(scope=synthetic.scope("research"), cues=relations.cues("common_origin"),
                                    chosen="seek_separating_observation", at=C.T0 - 100, domain="research",
                                    point="reading_order", allowed=("seek_separating_observation",))
        synthetic.write(source, [research])
        fstore.commit(source, **synthetic.record(scope=synthetic.scope("files"), cues=relations.cues(),
                                                 chosen="retry", at=C.T0 - 50)["commit"])      # never resolved
    finally:
        source.close()
    loaded = T.load_source(tmp_path / "action.sqlite")
    assert len(loaded) == 12 and {r["commit"]["domain"] for r in loaded} == {"action"}
    assert {r["commit"]["channel"] for r in loaded} == {"other_view"}
    a = store.create(tmp_path / "a.sqlite", C.T0)
    b = store.create(tmp_path / "b.sqlite", C.T0)
    try:
        T.give_source(a, loaded, C.T0)
        synthetic.write(b, synthetic.stream(3, 12, [seek], scope=synthetic.scope("files"), start=C.T0 - 9000))
        learn.consolidate(b, C.T0, budget=1000)
        mine = fstore.assoc_row(a, fstore.current(a, "adopted"), relations.SHARED_SCOPE, "order",
                                relations.SHARED_ORDER_KEY)
        theirs = fstore.assoc_row(b, fstore.newest(b), relations.SHARED_SCOPE, "order", relations.SHARED_ORDER_KEY)
        assert (mine["n"], mine["s"]) == (theirs["n"], theirs["s"])
    finally:
        a.close()
        b.close()


def test_practice_cases_share_nothing_with_the_evaluation_cases():
    evaluation = {p["host"] for p in A.ARTICLES} | {p["url"] for p in A.ARTICLES}
    practice = {p["host"] for p in A.PRACTICE_ARTICLES} | {p["url"] for p in A.PRACTICE_ARTICLES}
    assert not evaluation & practice and not {p["host"] for p in A.PRACTICE_ARTICLES} & {
        p["host"] for p in C.ARTICLES}
    assert len(A.PRACTICE_CASES) == 6 and sum(1 for c in A.PRACTICE_CASES if c["independent"]) == 5
    assert A.search_results() == A.search_results(A.ARTICLES)


def test_a_source_where_the_cue_beats_the_pooled_rate_moves_present_and_not_shuffled_or_removed():
    cue = synthetic.Situation(relations.cues("acknowledged_only"), "other_view", p_unresolved=0.05)
    rest = synthetic.Situation(relations.cues("stale"), "other_view", p_unresolved=0.9)
    source = synthetic.stream(0, 40, [cue, rest, rest, rest], scope=synthetic.scope("action-source"),
                              start=C.T0 - 86400 - 40 * 60.0)
    found = {r["arm"]: r for r in T.run(("transfer-present", "transfer-removed", "transfer-shuffled"),
                                        source=[{"commit": s["commit"], "resolve": s["resolve"]} for s in source])}
    before = {a: cases(r)["announcement-plus-independent"]["before_independent"] for a, r in found.items()}
    assert found["transfer-present"]["estimate"]["supported"]
    assert before["transfer-present"] == 2 and before["transfer-removed"] == before["transfer-shuffled"] == 4
    assert cases(found["transfer-present"])["independent-three"]["reorders"] == 0
