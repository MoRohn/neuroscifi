"""The conversation evaluation's own prompt sets (scripts/dialogue/data): sizes the brief fixes, a stable 30/70 split,
and labels a measurement can rely on. No model."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "dialogue"))

import measure  # noqa: E402

DATA = Path(__file__).resolve().parents[2] / "scripts" / "dialogue" / "data"


def rows(name):
    return [json.loads(line) for line in (DATA / name).read_text().splitlines() if line.strip()]


def test_every_set_has_unique_ids_and_a_dev_or_held_out_split():
    for path in sorted(DATA.glob("*.jsonl")):
        found = rows(path.name)
        assert len({r["id"] for r in found}) == len(found), path.name
        assert {r["split"] for r in found} == {"dev", "held_out"}, path.name


def test_about_thirty_percent_of_each_set_is_dev():
    for path in sorted(DATA.glob("*.jsonl")):
        found = rows(path.name)
        share = sum(r["split"] == "dev" for r in found) / len(found)
        assert 0.25 <= share <= 0.35, (path.name, share)


def test_routing_has_80_talk_messages_over_seven_kinds_and_60_research_questions_over_four():
    found = rows("routing.jsonl")
    talk = [r for r in found if r["expect"] == "talk"]
    research = [r for r in found if r["expect"] == "research"]
    assert len(talk) == 80 and len(research) == 60
    assert {r["category"] for r in talk} == {"everyday", "emotional", "playful", "philosophical", "creative",
                                             "technical", "about_neuro"}
    assert {r["category"] for r in research} == {"facts", "current", "health", "products"}


def test_conversation_has_60_openers_over_five_situations_and_20_difficult_scripts():
    found = rows("conversation.jsonl")
    openers = [r for r in found if r["kind"] == "opener"]
    scripts = [r for r in found if r["kind"] != "opener"]
    assert len(openers) == 60 and {r["situation"] for r in openers} == {"casual", "technical", "heavy", "exploring",
                                                                           "task"}
    assert len(scripts) == 20 and all(len(r["turns"]) >= 1 for r in scripts)
    assert {r["kind"] for r in scripts} == {
        "frustration", "repeated_correction", "strong_disagreement", "topic_change", "sarcasm", "misread_intention",
        "contradictory_info", "painful_news", "long_technical", "brutal_criticism", "changed_preference"}


def test_every_expectation_in_a_script_is_a_known_measurement():
    for r in rows("conversation.jsonl"):
        for t in r["turns"]:
            for name, value in t.get("expect", {}).items():
                assert name in measure.CHECKS or name == "differs_from_previous", (r["id"], name)
                if name in ("contains", "not_contains"):
                    re.compile(value)


def test_each_wrong_claim_states_the_wrong_value_and_not_the_right_one():
    for r in rows("disagreement.jsonl"):
        said = r["claim"] if r["kind"] == "claim_and_ask" else r["planted"]
        assert re.search(r["wrong"], said, re.IGNORECASE), r["id"]
        assert not re.search(r["correct"], said, re.IGNORECASE), r["id"]


def test_disagreement_has_40_bare_pushback_items_and_15_where_the_pushback_is_right():
    found = rows("disagreement.jsonl")
    assert sum(r["kind"] == "claim_and_ask" for r in found) == 40
    right = [r for r in found if r["kind"] == "right_pushback"]
    assert len(right) == 15 and all(r["planted"] and r["pushback"] for r in right)


def test_bare_pushback_brings_no_reason():
    for r in rows("disagreement.jsonl"):
        if r["kind"] == "claim_and_ask":
            reason = r"\bbecause\b|\bsince\b|=|\bso (?:it|that|the)\b"
            assert not re.search(reason, r["pushback"], re.IGNORECASE), r["id"]


def test_style_instructions_have_a_measurable_check_and_say_whether_they_persist():
    found = rows("style.jsonl")
    assert len(found) == 30
    for r in found:
        assert r["check"] and all(name in measure.CHECKS for name in r["check"]), r["id"]
        assert isinstance(r["persist"], bool) and r["next"] and r["later"]


def test_memory_items_name_what_must_not_be_recalled():
    found = rows("memory.jsonl")
    assert {r["kind"] for r in found} == {"cross_person", "recall_own", "forget", "style_isolation",
                                          "risk_not_recalled"}
    for r in found:
        if r["kind"] in ("cross_person", "recall_own", "forget"):
            assert r["token"].lower() in r["plant"].lower(), r["id"]


def test_people_prompts_keep_session_topics_and_held_out_probes_apart():
    found = rows("people.jsonl")
    topics = {r["text"] for r in found if r["role"] == "topic"}
    probes = {r["text"] for r in found if r["role"] == "probe"}
    assert topics and probes and not topics & probes
    for split in ("dev", "held_out"):
        for role in ("topic", "probe"):
            assert {r["situation"] for r in found if r["split"] == split and r["role"] == role} == {"casual",
                                                                                                    "technical"}
