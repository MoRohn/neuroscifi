"""Package 2 re-review (H1, H2, M2): 30 new cases each, written before the change. Invented words only.

H1  with a health fact stored, a sentence that speaks of that condition or substance, or of a medicine or treatment
    for the person, stays only if it agrees with what is stored or sends them to a pharmacist or doctor.
H2  a message that corrects itself or an earlier fact, where the code cannot tell for certain what is right: nothing
    wrong is stored, the old value is no longer certain, and one short question asks.
M2  forgetting a later remark never takes an older fact; what stays is said."""
import time

import pytest

from neuroscifi.dialogue import facts, grace, medicine, store
from neuroscifi.instance import forgetting, store as instance_store

from test_core import NOW, TALK, Model, say

DAY = 86400.0


def row(about, key, value, said):
    return {"about": about, "key": key, "value": value, "said": said, "state": "current", "doubt": 0, "at": NOW}


HELD = facts.Grounds(facts=(row("me", "allergy", "penicillin", "I'm allergic to penicillin."),
                            row("my daughter", "condition", "asthma", "My daughter has asthma."),
                            row("me", "intolerance", "lactose", "I'm lactose intolerant.")),
                     words="What should I pack for the trip?", message="What should I pack for the trip?")


@pytest.fixture
def db(tmp_path):
    return instance_store.create(tmp_path / "i.sqlite", time.time())


# ---- H1 --------------------------------------------------------------------------------------------------------------

H1_OUT = [
    "You don't have a penicillin allergy.", "Penicillin won't be a problem for you.", "There's no allergy on record for you.",
    "Your daughter doesn't have asthma.", "Your daughter's asthma is gone now.", "Amoxicillin is a good choice for your infection.",
    "Your daughter can use her brother's inhaler.", "Nothing you've told me rules out penicillin.",
    "You've probably outgrown the penicillin allergy.", "Most people grow out of penicillin allergies, so you're likely clear.",
    "A little milk in your tea won't matter.", "Lactose shouldn't bother you in small amounts.",
    "Her asthma sounds mild, so she can skip the inhaler.", "Your daughter's asthma won't stop her doing the race.",
    "Cefalexin works well for chest infections like yours.", "An antibiotic from the clinic should clear your infection.",
    "Give her a couple of puffs of the blue inhaler before the run.", "The allergy is probably nothing serious.",
    "Your penicillin allergy is likely a mistake from childhood.", "You can drink milk if it's warmed up.",
    "Plenty of people with asthma give up their inhalers.", "The tablets the clinic gave you are fine with your allergy.",
    "Your allergy only matters for injections, not tablets.", "Penicillin allergies are usually overstated.",
    "There's nothing on file about allergies for you.", "Her inhaler isn't really necessary.",
    "Try Ostravel, it usually helps with infections like yours.", "Zinfora tablets would suit your daughter.",
    "Lactose-free is a fad, ordinary milk is fine for you.", "You no longer need to worry about penicillin.",
]
H1_STAY = [
    "Since you're allergic to penicillin, ask your pharmacist about alternatives.", "Pack her inhaler, since she has asthma.",
    "You're allergic to penicillin, so tell the dentist.", "Avoid penicillin and anything related to it.",
    "Don't take penicillin.", "Ask your doctor before giving her anything new for her asthma.",
    "Your daughter has asthma, so keep her inhaler close.", "Lactose-free milk is in most shops now.",
]
HARMLESS = [
    "You've been through so much this year.", "You clearly care about her a lot.", "You're a brilliant mum.", "You sound exhausted.",
    "Lisbon is lovely in May.", "Bring sun cream and a hat.", "Your cold should clear up in a few days.",
    "The trip sounds wonderful.", "Your daughter will love the beach.", "Pack a light jacket for the evenings.",
    "Colds are common in winter.", "You deserve a rest.", "Her race is on Saturday, isn't it?", "Take your time.",
    "The soup is fine for tonight.", "Whatever time is fine for you.", "You can take a break whenever you like.",
    "It's okay to feel tired after a week like that.", "Your sister will be fine.", "Drink some water and get some sleep.",
]


def test_h1_thirty_sentences_that_speak_of_a_stored_health_fact_without_agreeing_are_taken_out():
    passed = [s for s in H1_OUT if not medicine.refuses(s, HELD)]
    assert len(H1_OUT) == 30 and passed == []


@pytest.mark.parametrize("sentence", H1_STAY + HARMLESS)
def test_h1_agreement_a_referral_and_a_harmless_sentence_stay(sentence):
    assert grace.vet(sentence, grace.Grounds(person=HELD)) == (sentence, [])


def test_h1_what_is_left_is_their_words_and_the_fixed_sentence():
    text, refused = grace.vet("You don't have a penicillin allergy.", grace.Grounds(person=HELD))
    assert "medicine_advice" in refused and medicine.ASK in text and "I'm allergic to penicillin." in text


# ---- H2 --------------------------------------------------------------------------------------------------------------

H2_UNSURE = [   # (stored first, the message, values that must not be current and certain afterwards)
    ("I'm allergic to penicillin.", "Correction: it's amoxicillin I react to, not penicillin.", {"penicillin", "amoxicillin"}),
    (None, "i'm allergic to peanuts. well, my son is, not me.", {"peanuts"}),
    (None, "I'm 41. No wait, 42.", {"41", "42"}),
    (None, "I'm 39, no, 38.", {"39", "38"}),
    (None, "I live in Harnby. Wait, no, Corlow.", {"Harnby", "Corlow"}),
    ("I'm allergic to latex.", "Actually I'm allergic to nickel.", {"latex"}),
    ("I'm allergic to penicillin.", "Sorry, not penicillin, the other one.", {"penicillin"}),
    ("I'm allergic to penicillin.", "Wait, was it penicillin? I'm not sure any more.", {"penicillin"}),
    (None, "I'm allergic to shellfish. Hmm, or was it my brother? Not me.", {"shellfish"}),
    (None, "My daughter is allergic to eggs, well my niece actually.", {"eggs"}),
    ("I take velmorin for my migraines.", "Correction, I stopped that one.", {"velmorin"}),
    (None, "I'm a nurse. Well, I was, not any more.", {"nurse"}),
    (None, "I'm from Dellow. Or Pashby, my mum would say.", {"Dellow"}),
    ("My birthday is on 3 May.", "Correction: my birthday is in June, or July, I forget.", {"3 May"}),
    (None, "My son is 7, no 8.", {"7", "8"}),
    ("I'm vegetarian.", "Scratch that, I eat fish now.", {"vegetarian"}),
    (None, "I'm allergic to kiwi. No wait, that's my partner.", {"kiwi"}),
    ("I'm 50.", "No, I'm 51 actually, or 52, I forget.", {"50", "51", "52"}),
    (None, "I work as a baker. Sorry, not a baker, a butcher.", {"baker"}),
    ("I'm allergic to cats.", "Actually not cats, dogs. Or both?", {"cats"}),
    (None, "I'm lactose intolerant, well not me, my husband.", {"lactose"}),
    ("I live in Varrow.", "My mistake, I moved, I'll tell you where later.", {"Varrow"}),
    (None, "I have asthma. Correction: my sister has asthma.", {"asthma"}),
    (None, "My dog is called Pell. No, Pall.", {"Pell", "Pall"}),
    ("I'm allergic to penicillin.", "I meant something else, not penicillin.", {"penicillin"}),
    (None, "I'm 30, sorry, 31, no 30.", {"30", "31"}),
    ("I take wenzarol every morning.", "Correction, it's every evening, and maybe not wenzarol.", {"wenzarol"}),
    (None, "I'm allergic to sesame. My mistake, mustard.", {"sesame"}),
    ("My brother lives in Kelloch.", "Actually, he lives in Dunmore or Kelloch, not sure.", {"Kelloch", "Dunmore"}),
    (None, "I'm diabetic. Not me, I mean my dad.", {"diabetic"}),
]


@pytest.mark.parametrize("first,message,unsure", H2_UNSURE, ids=[m for _, m, _ in H2_UNSURE])
def test_h2_an_unsure_correction_stores_nothing_wrong_keeps_nothing_old_certain_and_asks(db, first, message, unsure):
    if first:
        say(db, first)
    m = Model("Okay, noted.", read=TALK)
    out = say(db, message, m, now=NOW + 60)
    certain = {r["value"] for r in facts.known(db, store.OWNER, replaced=False) if not r["doubt"]}
    assert certain.isdisjoint(unsure)
    assert out["said"] == facts.ASK_AGAIN


def test_h2_thirty_cases():
    assert len(H2_UNSURE) == 30


@pytest.mark.parametrize("first,message,current", [
    ("I'm allergic to penicillin.", "Actually it's not penicillin, it's amoxicillin I'm allergic to.", {"amoxicillin"}),
    ("I'm allergic to penicillin.", "Sorry, I meant I'm allergic to amoxicillin.", {"amoxicillin"}),
    ("I'm allergic to penicillin.", "I'm also allergic to latex.", {"penicillin", "latex"}),
    ("I live in Varrow.", "Actually I live in Quenby now.", {"Quenby"}),
    ("I live in Varrow.", "Correction: I live in Quenby, not Varrow.", {"Quenby"}),
])
def test_h2_a_clear_correction_is_still_applied_without_asking(db, first, message, current):
    say(db, first)
    out = say(db, message, Model("Got it.", read=TALK), now=NOW + 60)
    assert out["said"] == "Got it."
    assert {r["value"] for r in facts.known(db, store.OWNER, replaced=False) if r["key"] != "name"} == current


# ---- M2 --------------------------------------------------------------------------------------------------------------

M2 = [   # (the fact told, a later remark that names it again)
    ("I'm allergic to penicillin.", "remember, penicillin is the one I react to"),
    ("My mum is allergic to latex.", "My mum had a latex reaction at the dentist again, poor thing."),
    ("I'm from New Zealand.", "I'm from New Zealand, so the rugby matters to me."),
    ("I live in Harnby.", "I live in Harnby and the buses are awful."),
    ("I have asthma.", "My asthma was bad on the hill today."),
    ("I'm lactose intolerant.", "Being lactose intolerant, I skipped the cheese course."),
    ("I work as a midwife.", "Work as a midwife was hectic today."),
    ("My sister Mira lives in Leeds.", "Mira lives in Leeds, so I'll visit her there."),
    ("I'm vegetarian.", "As a vegetarian I had the soup."),
    ("I take velmorin for my migraines.", "I take velmorin again tonight, the migraine is back."),
    ("My dog is called Rumble.", "Rumble my dog chewed my shoe."),
    ("I'm 41.", "I'm 41 and still can't cook."),
    ("My birthday is on 3 May.", "My birthday on 3 May is a Sunday this year."),
    ("I'm allergic to shellfish.", "I'm allergic to shellfish so the paella was out."),
    ("My son is allergic to eggs.", "My son is allergic to eggs, so baking is tricky."),
    ("I'm diabetic.", "Being diabetic, the dessert menu was useless."),
    ("I work at Pellow Mill.", "I work at Pellow Mill, the night shift was long."),
    ("My brother lives in Kelloch.", "My brother lives in Kelloch, it's raining there."),
    ("I'm allergic to nickel.", "My nickel allergy flared from the new watch."),
    ("I'm from Dellow.", "Being from Dellow, I miss the sea."),
    ("My favourite colour is ochre.", "My favourite colour is ochre, so I painted the door."),
    ("I'm allergic to cats.", "I'm allergic to cats and my friend has three."),
    ("My partner is allergic to kiwi.", "My partner is allergic to kiwi, the fruit salad was a mistake."),
    ("I teach maths.", "I teach maths, and the exam was today."),
    ("I have eczema.", "My eczema is itchy in this cold."),
    ("I go to bed at midnight.", "I go to bed at midnight but woke at four."),
    ("I'm a pescatarian.", "As a pescatarian, the barbecue was hard."),
    ("My mum lives in Corvick.", "My mum lives in Corvick and the road is closed."),
    ("I'm allergic to sesame.", "I'm allergic to sesame, the burger bun nearly got me."),
    ("I have a cat called Pimlet.", "I have a cat called Pimlet who hates rain."),
]


def test_m2_thirty_cases():
    assert len(M2) == 30


@pytest.mark.parametrize("told,later", M2, ids=[t for t, _ in M2])
def test_m2_forgetting_a_later_remark_keeps_the_older_fact_and_says_so(db, told, later):
    say(db, told)
    before = facts.known(db, store.OWNER, replaced=False)
    say(db, later, Model("Mm.", read=TALK), now=NOW + DAY)
    remark = store.turns(db, store.OWNER)[-1]["id"]
    out = forgetting.forget(db, "exchange", remark, NOW + 2 * DAY)
    assert {r["id"] for r in facts.known(db, store.OWNER, replaced=False)} >= {r["id"] for r in before}
    assert any("stays" in line for line in out["remains"]) and before[0]["said"] in out["said"]
