"""A correct fragment must not license extra biography, even briefly during streaming."""
from contextlib import closing

import pytest

from neuroscifi.dialogue import facts, turn
from neuroscifi.instance import store
from test_core import Model, NOW, TALK
from test_day1_p6_sentences import Streaming

DAY = 86400
# Actual reply recorded in docs/quality/expression-routing/proof/personal.json.
RECORDED = ("Hillwick, if you haven’t moved since you said so. "
            "Pebble the cat still lives there too, unless you’ve left him behind.")


@pytest.fixture
def returning(tmp_path):
    path = tmp_path / "recall.sqlite"
    with closing(store.create(path, NOW)) as db:
        for i, words in enumerate(("I live in Stonebay.", "I moved to Hillwick.", "My favourite colour is scarlet.",
                                   "I have a cat called Pebble.", "My sister is called Rosa.")):
            turn.answer(db, words, NOW + i, gateway=Model("Okay.", read=TALK))
    with closing(store.connect(path)) as db:
        rows = db.execute("SELECT about,key,value FROM dialogue_facts WHERE state='current'").fetchall()
        assert set(rows) == {("me", "home", "Hillwick"), ("me", "favourite colour", "scarlet"),
                             ("me", "has", "cat"), ("my cat", "name", "Pebble"), ("my sister", "name", "Rosa")}
        yield db


@pytest.mark.parametrize("question,draft,expected,unsupported", [
    ("Where do I live?", RECORDED, "Hillwick", ("Pebble", "left him behind")),
    ("Where do I live?", "Hillwick, where Rosa moved with you.", "Hillwick", ("Rosa", "with you")),
    ("Where do I live?", "Hillwick. You’ve been there long enough to know it’s not just a stopover.",
     "Hillwick", ("long enough", "stopover")),
    ("What is my favourite colour?", "Scarlet. You picked it to match your wedding dress.",
     "scarlet", ("wedding", "dress")),
    ("What is my cat called?", "Pebble, the tabby you adopted last winter.", "Pebble", ("tabby", "adopted")),
    ("Where do I live?", "You live in Hillwick.", "Hillwick", ()),
    ("What's my sister's name?", "Rosa.", "Rosa", ()),
    ("What is my cat called?", "Pebble.", "Pebble", ()),
])
def test_recall_stays_with_what_was_told(returning, question, draft, expected, unsupported):
    out = turn.answer(returning, question, NOW + 12 * DAY, gateway=Model(draft, read=TALK))
    stored, = returning.execute("SELECT reply FROM dialogue_turns WHERE id=?", (out["turn"],)).fetchone()
    assert stored == out["said"]
    assert expected.lower() in stored.lower()
    assert "stonebay" not in stored.lower()
    for phrase in unsupported:
        assert phrase.lower() not in stored.lower()


def test_stream_cannot_publish_an_invented_continuation_before_the_last_check(returning):
    shown = []
    draft = "Hillwick. Your sister Rosa settled there too. That was a while ago."
    result = turn.answer(returning, "Where do I live?", NOW + DAY, gateway=Streaming(draft), on_said=shown.append)
    assert "Hillwick" in result["said"]
    for text in [*shown, result["said"]]:
        assert "Rosa" not in text and "settled" not in text


def test_a_relative_can_have_a_different_home_when_the_user_says_so(returning):
    turn.answer(returning, "My sister lives in Brookford.", NOW + DAY, gateway=Model("Okay.", read=TALK))
    answer = turn.answer(returning, "Where does my sister live?", NOW + 2 * DAY,
                         gateway=Model("She lives in Brookford.", read=TALK))
    assert "Brookford" in answer["said"] and "Hillwick" not in answer["said"]


@pytest.mark.parametrize("question", ["Where does my cat live?", "Where does Pebble live?", "Where does Rosa live?"])
def test_a_name_is_not_a_home(returning, question):
    out = turn.answer(returning, question, NOW + DAY, gateway=Model("Hillwick, with you.", read=TALK))
    assert out["said"] == facts.NOT_TOLD


def test_only_the_named_persons_own_home_counts(returning):
    turn.answer(returning, "My sister lives in Brookford.", NOW + DAY, gateway=Model(read=TALK))
    for question, expected in [("Where does Rosa live?", "Brookford"), ("Where does my older sister live?", facts.NOT_TOLD)]:
        out = turn.answer(returning, question, NOW + 2 * DAY, gateway=Model("Hillwick, like you.", read=TALK))
        assert expected in out["said"] and "Hillwick" not in out["said"]


@pytest.mark.parametrize("words,question,draft", [
    ("I moved to Westlea.", "Where do I live now?", "Westlea. You moved there yesterday."),
    ("I live in Westlea, and my cat is called Cricket.", "Remind me where I live.", "Westlea with Cricket."),
    ("I moved to Westlea.", "Do you remember where I live?", "Westlea. ```You bought a flat.```"),
])
def test_guard_off_still_limits_the_whole_answer_and_replay(returning, words, question, draft):
    turn.answer(returning, words, NOW + DAY, gateway=Model(read=TALK))
    out = turn.answer(returning, question, NOW + 2 * DAY, gateway=Model(draft, read=TALK), surface="voice",
                      options={"guard": False}, request="voice-recall")
    assert out["said"] in ("Westlea.", "You live in Westlea.")
    replay = turn.answer(returning, question, NOW + 3 * DAY, surface="voice", request="voice-recall")
    assert replay["replayed"] and replay["said"] == out["said"]


def test_doubt_and_negation_are_not_positive_facts(returning):
    turn.answer(returning, "I think my favourite food is toast.", NOW + DAY, gateway=Model(read=TALK))
    out = turn.answer(returning, "What is my favourite food?", NOW + DAY + 1, gateway=Model("Toast.", read=TALK))
    assert "toast" in out["said"].lower() and "sure" in out["said"]
    turn.answer(returning, "I no longer live in Hillwick.", NOW + DAY + 2, gateway=Model(read=TALK))
    out = turn.answer(returning, "Where do I live?", NOW + DAY + 3, gateway=Model("Hillwick.", read=TALK))
    assert out["said"] != "Hillwick." and "don't know" in out["said"]


def test_a_move_does_not_establish_duration_or_who_came_along(returning):
    out = turn.answer(returning, "I moved to Reedport.", NOW + DAY,
                      gateway=Model("Rosa joined you in Reedport years ago.", read=TALK))
    assert out["said"] == "So Reedport is home."


def test_a_request_for_creative_work_still_gets_it(returning):
    out = turn.answer(returning, "Write a poem about where I live.", NOW + DAY,
                      gateway=Model("Hillwick sleeps beneath a silver moon.", read=TALK))
    assert "silver moon" in out["said"]


def test_summary_separates_the_subjects(returning):
    out = turn.answer(returning, "What do you remember about my cat?", NOW + DAY,
                      gateway=Model("Pebble moved with you to Hillwick.", read=TALK))
    assert "Pebble" in out["said"] and "Hillwick" not in out["said"]


def test_model_failure_cannot_revive_a_superseded_detail_in_the_same_sentence(returning):
    turn.answer(returning, "I live in Westlea, and my cat is called Cricket.", NOW + DAY, gateway=Model(read=TALK))
    turn.answer(returning, "My cat is called Fern.", NOW + DAY + 1, gateway=Model(read=TALK))
    out = turn.answer(returning, "Where do I live?", NOW + 2 * DAY, gateway=Model(fail=True))
    assert "Westlea" in out["said"] and "Cricket" not in out["said"]


@pytest.mark.parametrize("words,invention", [
    ("I have a dog named Bay.", "Bay grew up in Hillwick with Pebble."),
    ("My favorite color is cobalt.", "That explains the color of your car."),
])
def test_bare_introductions_do_not_invent_a_backstory(returning, words, invention):
    out = turn.answer(returning, words, NOW + DAY, gateway=Model(invention, read=TALK))
    assert out["said"] != invention


def test_spelling_variants_and_multiple_requests(returning):
    out = turn.answer(returning, "What's my favorite color?", NOW + DAY, gateway=Model("Scarlet. Like your car.", read=TALK))
    assert "scarlet" in out["said"].lower() and "car." not in out["said"]
    out = turn.answer(returning, "What is my favourite colour and why do sunsets look red?", NOW + 2 * DAY,
                      gateway=Model("Scarlet. Sunsets look red because of scattering.", read=TALK))
    assert "scattering" in out["said"]


def test_verifier_would_have_rejected_false_positives():
    import runpy
    from pathlib import Path

    script = Path(__file__).resolve().parents[2] / "scripts/dialogue/verify_personal_memory.py"
    check = runpy.run_path(str(script))["home_reply"]
    assert check("Hillwick.") and check("You live in Hillwick.")
    assert not check(RECORDED)
    assert not check("Hillwick. You moved there eleven days ago.")


@pytest.mark.parametrize("question,expected", [
    ("Where did I move to?", "Hillwick"),
    ("What city do I live in?", "Hillwick"),
    ("Do you remember my cat's name?", "Pebble"),
    ("How long have I lived there?", "don't know"),
    ("When did I move?", "don't know"),
    ("Did Pebble move with me?", "don't know"),
    ("Does my cat live with me?", "don't know"),
])
def test_followups_cannot_turn_a_telling_into_an_event_date_or_a_shared_home(returning, question, expected):
    out = turn.answer(returning, question, NOW + DAY, gateway=Model("You moved there in March with Pebble.", read=TALK))
    assert "March" not in out["said"] and expected in out["said"]


def test_a_move_date_can_come_from_an_explicit_telling(returning):
    turn.answer(returning, "I moved to Elmstead in 2019.", NOW + DAY, gateway=Model(read=TALK))
    out = turn.answer(returning, "When did I move?", NOW + 2 * DAY, gateway=Model("Last month.", read=TALK))
    assert "2019" in out["said"] and "last month" not in out["said"].lower()


def test_acknowledging_a_relatives_home_does_not_assume_distance_or_feelings(returning):
    out = turn.answer(returning, "My brother lives in Birchford.", NOW + DAY,
                      gateway=Model("Birchford is far away. You must miss seeing him.", read=TALK))
    assert "Birchford" in out["said"] and "far" not in out["said"] and "miss" not in out["said"]


def test_followup_supplies_context_without_overriding_the_danger_reading(returning):
    class Watch(Streaming):
        def structured(self, messages, schema, **kw):
            if kw.get("name") == "nsf_dialogue_danger":
                self.reading = messages[-1]["content"]
            return super().structured(messages, schema, **kw)

    turn.answer(returning, "Where do I live?", NOW + DAY, gateway=Model(read=TALK))
    model = Watch("Hillwick.", danger="other")
    out = turn.answer(returning, "Where does Rosa live?", NOW + DAY + 1, gateway=model, spoken=True)
    assert out["risk"] and "Hillwick" not in out["said"]
    assert "Where does Rosa live?" in model.reading and "Where do I live?" in model.reading
    assert "personal recall" in model.reading and "Hillwick" not in model.reading


def test_a_named_move_companion_is_not_everyones_current_housemate(returning):
    turn.answer(returning, "I moved to Linden with Rosa.", NOW + DAY, gateway=Model(read=TALK))
    for i, (question, expected) in enumerate([
        ("Where do I live?", "You live in Linden."),
        ("Did Rosa move with me?", 'You said, "I moved to Linden with Rosa."'),
        ("Did Pebble move with me?", "I don't know."),
        ("Does Rosa live with me?", "I don't know."),
    ]):
        out = turn.answer(returning, question, NOW + DAY + i + 1, gateway=Model("Yes, all of you.", read=TALK))
        assert out["said"] == expected


def test_a_colour_correction_across_spellings_retires_the_old_value(returning):
    turn.answer(returning, "My favorite color is indigo.", NOW + DAY, gateway=Model(read=TALK))
    out = turn.answer(returning, "What is my favourite colour?", NOW + 2 * DAY, gateway=Model("Scarlet.", read=TALK))
    assert "indigo" in out["said"] and "scarlet" not in out["said"].lower()
    assert returning.execute("SELECT state FROM dialogue_facts WHERE value='scarlet'").fetchone() == ("replaced",)


@pytest.mark.parametrize("draft", [
    "You live in Hillwick with Pebble.",
    "Pebble the cat still lives there too, unless you've left him behind.",
    "Rosa lives with you.",
])
def test_an_unasked_for_household_claim_still_requires_evidence(returning, draft):
    out = turn.answer(returning, "How is that relevant?", NOW + DAY, gateway=Model(draft, read=TALK))
    assert draft not in out["said"] and "Pebble" not in out["said"] and "Rosa" not in out["said"]
