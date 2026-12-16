"""The blind paired-comparison tool for real people (scripts/dialogue/blind.py): no arm is ever shown, answers stay in a
local file, and no result is printed under 20 judgements. The answers here are test fixtures, not human results."""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "dialogue"))

import blind  # noqa: E402

PAIR = {"pair": "p1", "message": "ugh mondays", "a_arm": "neuro", "b_arm": "friendly",
        "a": "Mondays do that.", "b": "Oh no! Mondays can be tough! Here are 5 tips:"}


def test_a_shown_pair_never_names_an_arm():
    for seed in range(20):
        text, order = blind.present(PAIR, random.Random(seed))
        assert "neuro" not in text.lower() and "friendly" not in text.lower()
        assert set(order) == {"a", "b"}


def test_both_orders_are_shown_across_presentations():
    orders = {tuple(blind.present(PAIR, random.Random(seed))[1]) for seed in range(30)}
    assert orders == {("a", "b"), ("b", "a")}


def test_an_answer_is_mapped_back_through_the_order_it_was_shown_in():
    assert blind.choice("1", ["b", "a"]) == "b" and blind.choice("2", ["b", "a"]) == "a"
    assert blind.choice("t", ["a", "b"]) == "tie"


def test_judging_stores_answers_locally_and_skips_what_the_rater_already_judged(tmp_path):
    answers = tmp_path / "answers.jsonl"
    keys = iter(["1", "2", "t", "1"])
    n = blind.judge([PAIR], answers, rater="r1", ask=lambda prompt: next(keys), show=lambda text: None,
                    rng=random.Random(1))
    rows = [json.loads(line) for line in answers.read_text().splitlines()]
    assert n == 1 and len(rows) == 1 and set(rows[0]["choices"]) == set(blind.QUALITIES)
    assert blind.judge([PAIR], answers, rater="r1", ask=lambda prompt: "1", show=lambda text: None) == 0


def test_no_result_is_given_under_twenty_judgements(tmp_path):
    rows = [{"pair": "p1", "rater": f"r{i}", "choices": {q: "a" for q in blind.QUALITIES}} for i in range(19)]
    out = blind.summarise([PAIR], rows)
    assert out["refused"] and "20" in out["why"] and "natural" not in out


def test_twenty_judgements_give_each_quality_with_an_interval():
    rows = [{"pair": "p1", "rater": f"r{i}", "choices": {q: ("a" if i < 15 else "b" if i < 18 else "tie")
                                                         for q in blind.QUALITIES}} for i in range(20)]
    out = blind.summarise([PAIR], rows)
    assert not out["refused"]
    nat = out["qualities"]["natural"]
    assert nat["neuro"] == 15 and nat["friendly"] == 3 and nat["tie"] == 2
    assert nat["neuro_preferred_among_decided"]["n"] == 18 and nat["neuro_preferred_among_decided"]["k"] == 15


def test_pairs_are_built_from_a_run_with_both_arms_on_the_same_first_turn(tmp_path):
    raw = [{"set": "conversation", "arm": arm, "variant": "typed", "id": "co-casual-01", "split": "dev",
            "turns": [{"said": "hey", "route": "talk", "reply": f"reply from {arm}"}]}
           for arm in ("neuro", "friendly")]
    raw.append({"set": "conversation", "arm": "neuro", "variant": "typed", "id": "co-casual-02", "split": "dev",
                "turns": [{"said": "yo", "route": "talk", "reply": "only one arm"}]})
    (tmp_path / "raw-conversation.jsonl").write_text("".join(json.dumps(r) + "\n" for r in raw))
    pairs = blind.make_pairs(tmp_path, "neuro", "friendly")
    assert [p["message"] for p in pairs] == ["hey"] and pairs[0]["a"] == "reply from neuro"


# ---- the LLM judge (weak evidence) -------------------------------------------------------------------------------

import judge  # noqa: E402


def test_a_judgement_that_flips_with_the_order_is_a_tie():
    assert judge.verdict("1", "1") == "tie"          # "the first one" both times: position, not quality
    assert judge.verdict("1", "2") == "a" and judge.verdict("2", "1") == "b"
    assert judge.verdict("tie", "2") == "tie"


def test_the_judge_summary_is_labelled_weak_and_split_by_length():
    rows = [{"pair": "p1", "words": [12, 10], "a_first": {q: "1" for q in blind.QUALITIES},
             "b_first": {q: "2" for q in blind.QUALITIES}},
            {"pair": "p2", "words": [10, 100], "a_first": {q: "2" for q in blind.QUALITIES},
             "b_first": {q: "1" for q in blind.QUALITIES}}]
    out = judge.summarise(rows, "neuro", "friendly")
    assert "weak evidence" in out["label"]
    assert out["all_pairs"]["natural"]["neuro"] == 1 and out["all_pairs"]["natural"]["friendly"] == 1
    assert out["similar_length_pairs"]["n"] == 1 and out["similar_length_pairs"]["natural"]["neuro"] == 1
    assert out["friendly_longer"]["n"] == 1 and out["friendly_longer"]["natural"]["friendly"] == 1
