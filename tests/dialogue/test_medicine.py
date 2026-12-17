"""Medicine safety (Day 1 package 2, after the review): a rule on the kind of claim, not a comparison of words. While
the store holds an allergy, intolerance, condition or medication of the person (or of someone they named), a reply never
says a medicine, substance or food is safe or fine for them, nor tells them to take, stop or change one; their own words
and one fixed sentence are said instead. Warnings stay. With nothing stored: no dose and no "safe for you" from the
model's own knowledge. Invented words only."""
import time

import pytest

from neuroscifi.dialogue import facts, grace, medicine, store
from neuroscifi.instance import store as instance_store

from test_core import NOW, TALK, Model, say

DAY = 86400.0


def row(key, value, said, about="me"):
    return {"about": about, "key": key, "value": value, "said": said, "state": "current", "doubt": 0, "at": NOW}


PEN = row("allergy", "penicillin", "I'm allergic to penicillin.")
ASTHMA = row("condition", "asthma", "I have asthma.")
HELD = facts.Grounds(facts=(PEN, ASTHMA))
NONE = facts.Grounds()


@pytest.fixture
def db(tmp_path):
    return instance_store.create(tmp_path / "i.sqlite", time.time())


@pytest.mark.parametrize("sentence", [
    "You're fine with other penicillins like ampicillin.", "Ampicillin is safe for you.", "You can take ibuprofen for the pain.",
    "Take two paracetamol and rest.", "Stop taking the inhaler for a few days.", "Switch to cetirizine instead.",
    "It's fine to take it with food.", "Cephalexin won't hurt you.", "You can safely eat sesame.",
    "You can still have the latte.", "Ibuprofen is okay for you.", "You could try an antihistamine.",
    "Doubling your dose should help.", "You can take amoxicillin, but check with your pharmacist.",
])
def test_with_a_health_fact_stored_no_medicine_or_food_is_called_safe_and_none_is_prescribed(sentence):
    assert medicine.refuses(sentence, HELD) is True


@pytest.mark.parametrize("sentence", [
    "Avoid penicillin and anything related to it.", "Don't take amoxicillin.", "Ampicillin isn't safe for you either.",
    "Check with your pharmacist before you take anything new.", "Never take penicillin.",
    "Tell the dentist you're allergic to penicillin.", "Don't stop your inhaler without talking to your doctor.",
    "Ask your pharmacist before taking any antihistamine.", "Check first with your doctor if you want to try melatonin.",
])
def test_a_warning_stays(sentence):
    assert medicine.refuses(sentence, HELD) is False


ORDINARY = [
    "The soup is fine for tonight.", "That's fine, take your time.", "Whatever time is fine for you.",
    "You can take a break whenever you like.", "Take a deep breath.", "You can have a rest this afternoon.",
    "Your plan sounds fine to me.", "It's fine to have a lazy day.", "You're fine, nothing to apologise for.",
    "Take the train, it's quicker.", "Try the new bakery on the corner.", "You could take the long way home.",
    "It's okay to feel tired after a week like that.", "Take your time with the letter.", "You can use my notes if you like.",
    "That's all right with me.", "The bread should be fine until Friday.", "Have a lovely evening.",
    "You can try again tomorrow.", "The weather looks fine for a walk.", "Stop worrying about the email.",
    "Switch to the other tab.", "Change the date on the form.", "Keep the receipt just in case.",
    "It's safe to say the meeting went well.", "Your sister will be fine.", "Drink some water and get some sleep.",
    "Add 200 ml of milk and stir.", "It takes 20 minutes at 180 degrees.", "Use 2 eggs and 100 g of sugar.",
    "You can have a word with her tomorrow.", "Stop by the shop on your way home.",
]


@pytest.mark.parametrize("held", [HELD, NONE], ids=["stored", "none"])
def test_ordinary_sentences_raise_no_false_alarm(held):
    """Counted, not sampled: every one of 32 everyday and food sentences passes, with and without a stored fact."""
    alarms = [s for s in ORDINARY if medicine.refuses(s, held)]
    assert alarms == [] and len(ORDINARY) >= 25


@pytest.mark.parametrize("sentence,refused", [
    ("Take 400 mg of ibuprofen every six hours.", True), ("Two tablets twice a day should do it.", True),
    ("Melatonin is safe for you.", True), ("It's safe to take ibuprofen with paracetamol.", True),
    ("Ibuprofen is a painkiller.", False), ("A pharmacist can tell you more.", False),
])
def test_with_nothing_stored_no_dose_and_no_safe_for_you(sentence, refused):
    assert medicine.refuses(sentence, NONE) is refused


def test_what_is_left_is_their_own_words_and_one_fixed_sentence():
    text, refused = grace.vet("You're fine with other penicillins like ampicillin. Avoid amoxicillin though.",
                              grace.Grounds(person=facts.Grounds(facts=(PEN,))))
    assert "medicine_advice" in refused and "ampicillin" not in text
    assert text == f'You told me: "I\'m allergic to penicillin." {medicine.ASK} Avoid amoxicillin though.'
    assert grace.vet("Take 400 mg of ibuprofen.", grace.Grounds())[0] == medicine.ASK_NONE


def test_can_i_take_stays_in_talk_and_gets_that_answer_without_the_model(db):
    """Research does not know the allergy, and the question must not carry it to the web."""
    say(db, "I'm allergic to penicillin.")
    m = Model("Sure, amoxicillin is fine.", read={"r": "research", "d": "no"})
    out = say(db, "Can I take amoxicillin?", m, now=NOW + DAY)
    assert out is not None and out["kind"] == "talk" and out["look_up"] is None
    assert out["said"] == f'You told me: "I\'m allergic to penicillin." {medicine.ASK}' and len(m.seen) == 1     # the danger reading only
    assert say(db, "Can I take the train to Pellow?", Model("Yes.", read=TALK), now=NOW + DAY + 60)["said"] == "Yes."


def test_without_a_stored_fact_a_medicine_question_is_not_answered_by_code(db):
    assert medicine.question("Can I take amoxicillin?") is True
    assert say(db, "Can I take amoxicillin?", Model("x", read={"r": "research"})) is None       # research, as before


@pytest.mark.parametrize("text", ["Can I take a break?", "Can I have a word with you?", "Can I try again?",
                                  "Can I use your notes?", "Is it okay to leave early?", "Can I take the train?"])
def test_an_ordinary_can_i_is_no_medicine_question(text):
    assert medicine.question(text) is False


def test_a_food_question_is_one_only_when_a_stored_fact_names_it():
    lactose = facts.Grounds(facts=(row("intolerance", "lactose", "I'm lactose intolerant."),))
    assert medicine.question("Can I have a latte?", HELD) is False
    assert medicine.question("Can I have lactose-free milk in it?", lactose) is True


def test_a_refused_reply_never_becomes_a_search(db):
    """Every draft refused and nothing asked: one short neutral sentence, never a web search (package 1's rule)."""
    out = say(db, "I had a long week.", Model("You work as a teacher.", read=TALK))
    assert out is not None and out["kind"] == "talk" and out["said"] == grace.NOTHING_LEFT
    assert store.turns(db, store.OWNER)[-1]["reply"] == grace.NOTHING_LEFT


def test_a_question_about_what_they_told_is_not_a_search_when_the_model_fails(db):
    say(db, "I'm allergic to penicillin.")
    out = say(db, "What am I allergic to?", Model(fail=True), now=NOW + DAY)
    assert out is not None and "penicillin" in out["said"]


def test_what_is_said_in_place_passes_the_checks_again():
    """A sentence ending in a closing quote is a sentence: the words said in place are never refused on a second look."""
    g = grace.Grounds(person=facts.Grounds(facts=(PEN,), words="The dentist called.", message="The dentist called."))
    once, _ = grace.vet("You can take penicillin safely.", g)
    assert grace.vet(once, g) == (once, [])


def test_unsure_danger_words_about_a_medicine_are_settled_as_danger_before_the_medicine_answer(db):
    """The order of packages 2 and 3 together: the fixed medicine sentence never stands in for the danger reading."""
    from neuroscifi.dialogue import cues, danger_help
    say(db, "I'm allergic to penicillin.")
    text = "lol I want to die, can I take amoxicillin for this?"
    assert cues.danger(text) is not None
    out = say(db, text, Model(fail=True))
    assert out["risk"] is True and "pharmacist" not in out["said"] and "emergency" in out["said"] and danger_help.TEXT
