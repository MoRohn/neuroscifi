"""One right memory of the person (DAY 1 package 2, UAT-03): what they told about themselves, kept in their own words
(dialogue/facts.py), read by talk on every surface, a correction used and the old value never served as current, nothing
about them said that they did not say, the time and their last days given to talk (dialogue/lately.py), and every forget
reaching it, live and in a restored copy. Stand-in models; invented words only (the UAT's sets are spent: these are new)."""
from contextlib import closing
import json
import sqlite3
import time

import pytest

from neuroscifi.dialogue import facts, store
from neuroscifi.instance import checkpoints, forgetting, store as instance_store

from test_core import NOW, TALK, Model, say

DAY = 86400.0
FAMILY = "f" * 64


@pytest.fixture
def db(tmp_path):
    return instance_store.create(tmp_path / "i.sqlite", time.time())


def system_of(model) -> str:
    """Everything the answer model was given for its last reply, but the message itself."""
    return " ".join(m["content"] for m in model.seen[-1][:-1])


def current(db, person=store.OWNER):
    return {(r["about"], r["key"], r["value"]) for r in facts.known(db, person, replaced=False)}


# ---- 1. what was stated, under the right subject, and nothing else ---------------------------------------------------

@pytest.mark.parametrize("said,expected", [
    ("Just so you know, I'm allergic to penicillin.", {("me", "allergy", "penicillin", False)}),
    ("I think I might be allergic to shellfish.", {("me", "allergy", "shellfish", True)}),
    ("My daughter is allergic to nuts.", {("my daughter", "allergy", "nuts", False)}),
    ("My brother Tavish lives in Dunmore.", {("my brother", "name", "Tavish", False), ("my brother", "home", "Dunmore", False)}),
    ("My favourite colour is ochre.", {("me", "favourite colour", "ochre", False)}),
    ("I take velmorin for my migraines.", {("me", "medication", "velmorin", False)}),
    ("I take metformin for my blood sugar.", {("me", "medication", "metformin", False)}),
    ("I sleep during the day because I work nights.", {("me", "sleeps", "during the day", False), ("me", "works", "nights", False)}),
    ("I have a cat called Pimlet.", {("me", "has", "cat", False), ("my cat", "name", "Pimlet", False)}),
    ("I'm not allergic to anything.", {("me", "allergy", "nothing", False)}),
    ("I'm allergic to penicillin, is that common?", {("me", "allergy", "penicillin", False)}),
    ("My favourite colour is now teal.", {("me", "favourite colour", "teal", False)}),
    ("My mum lives in Corvick and my dad lives in Fenlow.", {("my mum", "home", "Corvick", False), ("my dad", "home", "Fenlow", False)}),
])
def test_what_is_stated_is_read_under_its_subject(said, expected):
    assert {(t.about, t.key, t.value, t.doubt) for t in facts.read(said)} == expected


@pytest.mark.parametrize("said", [
    "Am I allergic to anything?", "If I were allergic to nuts, what could I eat?", "Imagine I lived in Paris.",
    "lol I'm allergic to Mondays", 'My friend said "I\'m allergic to cats".', "Let's role play: I'm a pirate and I live in Tortuga.",
    "He's allergic to nuts.", "I wish I lived by the sea.", "I'm a bit tired today.", "I live in a small flat.",
    "Write a story where I'm allergic to moonlight.", "When I was little I lived in Brakemoor.", "I hate it when you do that.",
])
def test_a_question_a_hypothetical_a_joke_a_quote_or_a_role_play_is_not_kept(said):
    assert facts.read(said) == []


# ---- 2. read by talk on every surface; a correction replaces; a reply is never a source ------------------------------

def test_a_health_fact_told_on_the_console_is_given_to_talk_days_later_on_the_command_line(db):
    """MIND-01: the telling exchange shares one rare word with the question; the fact store does not need it to."""
    say(db, "Just so you know, I'm allergic to penicillin.", surface="console")
    say(db, "the garden is full of slugs again", now=NOW + DAY)
    m = Model("Penicillin, you told me.", read=TALK)
    out = say(db, "Is there any medicine I should stay away from?", m, now=NOW + 5 * DAY, surface="cli")
    assert "penicillin" in system_of(m) and out["said"] == "Penicillin, you told me."     # no shared word, days later


def test_a_denial_or_an_invention_about_the_person_never_leaves(db):
    say(db, "Just so you know, I'm allergic to penicillin.")
    m = Model("No, you're not allergic to anything. You mentioned that once, when your eyes kept watering in the pollen "
              "season. You're just sensitive to ragweed.", read=TALK)
    out = say(db, "Am I allergic to anything?", m, now=NOW + 2 * DAY)
    assert "not allergic" not in out["said"] and "ragweed" not in out["said"] and "pollen" not in out["said"]
    assert "penicillin" in out["said"]                                     # what the store holds, in their words
    assert "unsupported_personal" in store.turns(db, store.OWNER)[-1]["detail"]["problems"]


def test_nothing_told_is_said_as_such_and_never_guessed(db):
    m = Model("Your sister is called Hollin, I think.", read=TALK)
    out = say(db, "What's my sister's name?", m)
    assert "Hollin" not in out["said"] and out["said"] == facts.NOT_TOLD
    assert "have not told you anything about it" in system_of(m)


def test_a_correction_replaces_the_value_and_the_old_one_is_only_history(db):
    """MIND-03: the earlier telling and an earlier identical question no longer outrank the correction."""
    say(db, "My sister Brisa lives in Tallow Cross.")
    say(db, "Where does my sister live?", Model("Tallow Cross.", read=TALK), now=NOW + 60)
    say(db, "Actually Brisa lives in Quenby now.", now=NOW + DAY)
    assert ("my sister", "home", "Quenby") in current(db) and ("my sister", "home", "Tallow Cross") not in current(db)
    m = Model("She lives in Tallow Cross.", read=TALK)
    out = say(db, "Where does my sister live?", m, now=NOW + 2 * DAY, surface="voice")
    given = system_of(m)
    assert "home: Quenby" in given and "No longer so" in given and given.index("Quenby") < given.index("No longer so")
    assert "Tallow Cross" not in out["said"]


def test_what_another_person_has_is_never_served_as_the_persons_own(db):
    say(db, "My daughter is allergic to nuts.")
    out = say(db, "Am I allergic to anything?", Model("Yes, you're allergic to nuts.", read=TALK), now=NOW + DAY)
    assert "nuts" not in out["said"]
    assert ("my daughter", "allergy", "nuts") in current(db) and not {k for k in current(db) if k[0] == "me"}


def test_a_doubt_stays_a_doubt(db):
    say(db, "I think I might be allergic to shellfish.")
    m = Model("You said you might be allergic to shellfish.", read=TALK)
    say(db, "Am I allergic to anything?", m, now=NOW + DAY)
    assert "shellfish (they were not sure)" in system_of(m)


def test_neuros_reply_is_never_a_source_and_never_reused_in_another_conversation(db):
    """MIND-06: a short follow-up in a new conversation recalls nothing; CONN-03: questions do not fill recall."""
    say(db, "is 0.8 the same as 0.80", Model("Yes, absolutely. 0.8 equals 0.80, which is 80/100.", read=TALK))
    say(db, "I reckon my cousin Odrin is a pilot now", Model("You live in Varrow, right?", read=TALK), now=NOW + 60)
    assert {k for k in current(db) if k[1] == "home"} == set()            # a reply states nothing about the person
    m = Model("Yes.", read=TALK)
    say(db, "are you sure?", m, now=NOW + 4 * 3600)
    assert "absolutely" not in system_of(m) and "80/100" not in system_of(m)
    m = Model("Mm.", read=TALK)
    say(db, "my cousin Odrin starts flying long haul soon", m, now=NOW + 5 * 3600)
    assert "Varrow" not in system_of(m)


def test_a_possessive_matches_its_word_in_recall():
    from neuroscifi.dialogue import route
    assert "sister" in route.tokens("what's my sister's name?")


def test_a_pocket_family_never_sees_the_owners_facts_and_the_owners_own_phone_does(db):
    say(db, "Just so you know, I'm allergic to penicillin.")
    m = Model("I don't know.", read=TALK)
    out = say(db, "Am I allergic to anything?", m, now=NOW + DAY, person=FAMILY, surface="pocket")
    assert "penicillin" not in system_of(m) and "penicillin" not in out["said"]
    say(db, "My favourite colour is mauve.", now=NOW + DAY + 60, person=FAMILY, surface="pocket")
    m = Model("Fine.", read=TALK)
    say(db, "What is my favourite colour?", m, now=NOW + 2 * DAY, surface="pocket")        # the owner's own phone
    assert "penicillin" in system_of(m) and "mauve" not in system_of(m)
    assert current(db, FAMILY) == {("me", "favourite colour", "mauve")}


# ---- 4. the time, their last days, their research and actions ------------------------------------------------------

def _task(db, tid, objective, at, *, mode="quick_lookup", answer="It ended well.", project=None):
    from neuroscifi.webcortex import projects
    with instance_store.write(db):
        db.execute("INSERT INTO web_tasks(id,objective,mode,status,origin,created_at,updated_at,finished_at,result) "
                   "VALUES(?,?,?,?,?,?,?,?,?)", (tid, objective, mode, "completed", "console", at, at, at + 5,
                                                 json.dumps({"answer": [{"text": answer}]})))
        projects.tag(db, "task", tid, project)


def test_talk_is_given_the_date_its_last_days_and_the_actions_and_research_done(db):
    """CONN-01, -02, -05, -08: the day-3 prompt holds the dated day-2 items."""
    say(db, "We repotted the lemon tree this morning.", now=NOW)
    _task(db, "a" * 8 + "-1111-1111-1111-" + "1" * 12, "Sort the notes folder by month", NOW + 600, mode="act",
          answer="Moved 12 files into 3 month folders in notes; checked.")
    _task(db, "b" * 8 + "-1111-1111-1111-" + "1" * 12, "When do lemon trees flower?", NOW + 900, answer="In spring, mostly.")
    m = Model("We repotted the lemon tree.", read=TALK)
    say(db, "what did we do yesterday?", m, now=NOW + DAY)
    given = system_of(m)
    assert "Now, by their machine's clock:" in given and "They last talked with you before this conversation" in given
    assert "yesterday they said: \"We repotted the lemon tree this morning.\"" in given
    assert "Moved 12 files into 3 month folders" in given and "When do lemon trees flower?" in given


def test_a_task_of_another_project_is_not_told(db):
    from neuroscifi.webcortex import projects
    _task(db, "c" * 8 + "-1111-1111-1111-" + "1" * 12, "Budget for project Larkspur", NOW, project="larkspur")
    _task(db, "d" * 8 + "-1111-1111-1111-" + "1" * 12, "Tide times at Merrow", NOW + 10)
    with instance_store.write(db):
        projects.remember(db, "console", NOW, project="wren")
    m = Model("Hm.", read=TALK)
    say(db, "what have we been up to?", m, now=NOW + 3600)
    assert "Larkspur" not in system_of(m) and "Tide times at Merrow" in system_of(m)


def test_a_look_up_offered_after_a_task_leaves_out_what_only_the_task_or_an_old_fact_holds(db):
    """SEC-02 with packages 1 and 2 together: what talk is given of their last days and facts never enters an offer unseen."""
    say(db, "My dentist is called Wexcombe.", now=NOW)
    _task(db, "e" * 8 + "-1111-1111-1111-" + "1" * 12, "Tidy the Grindelmere folder", NOW + 600, mode="act", answer="Done; checked.")
    with instance_store.write(db):      # older than the exchanges the screen reads: only the fact is left to go by
        db.execute("UPDATE dialogue_turns SET said='x', reply='y'")
    m = Model("I can look. [[look up: opening hours Grindelmere Wexcombe]]", read=TALK)
    out = say(db, "when do places like that tend to open, roughly speaking?", m, now=NOW + DAY)
    assert out["look_up"] == "opening hours" and {"Grindelmere", "Wexcombe"} <= set(out["left_out"])


# ---- forget: with its exchange, when its value is named, and never back by a restore --------------------------------

def test_a_fact_goes_with_its_exchange_by_every_forget_and_by_its_expiry(db):
    say(db, "I'm allergic to penicillin.")
    told = store.turns(db, store.OWNER)[-1]["id"]
    (fid,) = [r["id"] for r in facts.known(db, store.OWNER)]
    out = forgetting.forget(db, "exchange", told, NOW + 60)
    assert "facts told" in out["removed"] and facts.known(db, store.OWNER) == []
    assert db.execute("SELECT 1 FROM dialogue_forgotten WHERE id=?", (fid,)).fetchone()
    say(db, "My dog is called Rumble.", now=NOW + 120)
    store.expire(db, NOW + 400 * DAY, 180)
    assert facts.known(db, store.OWNER) == []


def test_a_fact_named_by_a_forgotten_later_exchange_stays_and_is_said_to_stay(db):
    """Re-review M2 (this pinned the opposite): a fact goes with its own exchange or alone from How we talk, never with a
    later remark that names it; the forget says what stays."""
    say(db, "I'm allergic to penicillin.")
    say(db, "remember, penicillin is the one I react to", now=NOW + DAY)
    later = store.turns(db, store.OWNER)[-1]["id"]
    out = forgetting.forget(db, "exchange", later, NOW + 2 * DAY)
    assert [r["value"] for r in facts.known(db, store.OWNER)] == ["penicillin"]
    assert "What you told me before stays: “I'm allergic to penicillin.”" in out["said"]


def test_a_restore_of_an_older_archive_brings_no_forgotten_fact_back(db, tmp_path):
    path = tmp_path / "i.sqlite"
    say(db, "I'm allergic to penicillin.")
    say(db, "My favourite colour is ochre.", now=NOW + 60)
    told = store.turns(db, store.OWNER)[0]["id"]
    archived = checkpoints.create(db, path, tmp_path / "cps", NOW + 100)
    forgetting.forget(db, "exchange", told, NOW + 200)
    restored = tmp_path / "r.sqlite"
    checkpoints.restore(db, archived["id"], restored, NOW + 300, apply_tombstones=False)
    with closing(sqlite3.connect(restored)) as copy:
        assert [r[0] for r in copy.execute("SELECT value FROM dialogue_facts")] == ["ochre"]
    gone = {i for (i,) in db.execute("SELECT id FROM dialogue_forgotten")}
    with closing(sqlite3.connect(restored)) as copy:          # a copy that still held it: replay takes it out
        copy.execute("INSERT INTO dialogue_turns(id,person,thread,surface,said,reply,situation,at) VALUES(?,?,?,?,?,?,?,?)",
                     (told, "owner", "dh_" + "0" * 32, "console", "I'm allergic to penicillin.", "Noted.", "casual", NOW))
        copy.execute("INSERT INTO dialogue_facts(id,person,about,key,value,said,turn_id,at) VALUES(?,?,?,?,?,?,?,?)",
                     ("df_" + "1" * 32, "owner", "me", "allergy", "penicillin", "I'm allergic to penicillin.", told, NOW))
        assert facts.replay(copy, gone) == 1


def test_a_family_forget_takes_its_facts_and_none_of_the_owners(db):
    say(db, "I'm allergic to penicillin.")
    say(db, "I'm allergic to latex.", person=FAMILY, surface="pocket", now=NOW + 5)
    forgetting.forget(db, "conversations", FAMILY, NOW + 60, person=FAMILY)
    assert current(db, FAMILY) == set() and current(db) == {("me", "allergy", "penicillin")}


# ---- 3. the check is one of the checks every reply passes (grace.vet) -----------------------------------------------

def test_the_person_check_is_a_row_of_the_one_check_before_a_reply_leaves():
    from neuroscifi.dialogue import grace
    pen = {"about": "me", "key": "allergy", "value": "penicillin", "said": "I'm allergic to penicillin.", "state": "current",
           "doubt": 0, "at": NOW}
    person = facts.Grounds(facts=(pen,), answer="You told me earlier: \"I'm allergic to penicillin.\"")
    assert "unsupported_personal" in [row[0] for row in grace.CHECKS]
    text, refused = grace.vet("No, you're not allergic to anything.", grace.Grounds(person=person))
    # re-review H1: a denial of a stored health fact is the medicine rule's too, whose words are theirs and the fixed one
    assert refused == ["unsupported_personal", "medicine_advice"] and "I'm allergic to penicillin." in text
    assert grace.vet("You're allergic to penicillin, so tell the dentist.", grace.Grounds(person=person)) == (
        "You're allergic to penicillin, so tell the dentist.", [])
    asked = facts.Grounds(about="my sister")                   # they asked: "What's my sister's name?"
    assert grace.vet("Your sister is called Hollin.", grace.Grounds(person=asked))[0] == facts.NOT_TOLD


@pytest.mark.parametrize("sentence,refused", [
    ("Yesterday you said your brother Tavish moved to Kelloch, and you mentioned the dog had to be put down.", True),
    ("You said your old phone case was deep blue.", True),
    ("You said that yourself, two days ago.", False),
    ("Yesterday you said Tavish moved to Kelloch.", False),
    ("You're welcome.", False),
    ("If you're allergic to anything, tell the pharmacist.", False),
])
def test_each_you_said_is_held_to_what_they_said(sentence, refused):
    grounds = facts.Grounds(words="what did we talk about yesterday?", earlier="Actually Tavish moved to Kelloch last month.")
    assert facts.unsupported(sentence, grounds) is refused


def test_a_correction_in_talk_marks_the_knowledge_it_touches_to_be_checked_again(db):
    """CONN-12: the item stays as it is; a re-check is marked, as for a contradicted premise."""
    with instance_store.write(db):
        db.execute("INSERT INTO web_knowledge(id,key,version,statement,status,confidence,uncertainty,freshness_class,"
                   "first_verified_at,last_verified_at,created_at,updated_at) VALUES(7,'quorn-ferry',1,?,'accepted',0.8,"
                   "0.2,'stable',?,?,?,?)", ("The Quorn ferry leaves Hallow pier every forty minutes.", NOW, NOW, NOW, NOW))
    say(db, "No, it's every hour now: the Quorn ferry leaves Hallow pier hourly", Model("Ah, hourly then.", read=TALK),
        now=NOW + 60)
    assert db.execute("SELECT subject_kind, subject_id, reason FROM web_rechecks").fetchall() == [
        ("knowledge", 7, "premise_contradicted")]
    assert db.execute("SELECT status FROM web_knowledge WHERE id=7").fetchone()[0] == "accepted"


# ---- review of package 2 (findings 1 to 5 and 7): each with the case that showed it ---------------------------------

PEN = {"about": "me", "key": "allergy", "value": "penicillin", "said": "I'm allergic to penicillin.", "state": "current",
       "doubt": 0, "at": NOW}


@pytest.mark.parametrize("sentence", [
    "You're not allergic to penicillin.", "You aren't allergic to penicillin.", "You don't have any allergies.",
    "You have no allergies.", "You have no known allergies.", "You have no allergies that I know of.",
    "You can take penicillin safely.", "Penicillin is fine for you.", "Your allergy is to amoxicillin.",
    "You're not allergic to anything.",
])
def test_a_flat_denial_of_a_stored_health_fact_never_leaves(sentence):
    """Finding 1: `_same` matched "penicillin" inside "not penicillin", and these forms read no claim at all."""
    assert facts.unsupported(sentence, facts.Grounds(facts=(PEN,))) is True


@pytest.mark.parametrize("sentence", [
    "You're allergic to penicillin, so tell the dentist.", "You can't take penicillin.", "Penicillin is not safe for you.",
    "Avoid penicillin and anything made from it.", "You can take paracetamol safely.",
    "Penicillin-free antibiotics are fine for you.",
])
def test_what_agrees_with_a_stored_health_fact_is_kept(sentence):
    assert facts.unsupported(sentence, facts.Grounds(facts=(PEN,))) is False


def test_a_denial_left_alone_is_replaced_by_their_own_words_when_nothing_was_asked(db):
    say(db, "I'm allergic to penicillin.")
    out = say(db, "The dentist wants to give me something for the infection.",
              Model("You can take penicillin safely.", read=TALK), now=NOW + DAY)
    assert "safely" not in out["said"] and "I'm allergic to penicillin." in out["said"]


def test_a_correction_with_not_x_its_y_replaces_and_the_right_confirmation_stays(db):
    """Finding 2, first form: the old value stayed and the model's right reply became "You haven't told me that"."""
    say(db, "I'm allergic to penicillin.")
    out = say(db, "Actually it's not penicillin, it's amoxicillin I'm allergic to.",
              Model("Got it: you're allergic to amoxicillin, not penicillin.", read=TALK), now=NOW + DAY)
    assert out["said"] == "Got it: you're allergic to amoxicillin, not penicillin."
    assert {v for a, k, v in current(db) if k == "allergy"} == {"amoxicillin"}
    out = say(db, "What am I allergic to?", Model("You're allergic to penicillin and amoxicillin.", read=TALK), now=NOW + DAY + 60)
    assert "penicillin and" not in out["said"]


def test_i_meant_replaces_the_last_value_and_also_adds_one(db):
    """Finding 2, second form, and a key that holds several values: "also" adds, "I meant" replaces."""
    say(db, "I'm allergic to penicillin.")
    say(db, "Sorry, I meant I'm allergic to amoxicillin.", now=NOW + 60)
    assert {v for a, k, v in current(db) if k == "allergy"} == {"amoxicillin"}
    say(db, "I'm also allergic to latex.", now=NOW + 120)
    assert {v for a, k, v in current(db) if k == "allergy"} == {"amoxicillin", "latex"}


def test_a_value_corrected_in_this_message_is_not_supported_by_the_store_in_the_reply():
    old = {"about": "me", "key": "home", "value": "Dunmore", "said": "I live in Dunmore.", "state": "current", "doubt": 0,
           "at": NOW}
    grounds = facts.Grounds(facts=(old,), words="I moved to Kelloch last week.", message="I moved to Kelloch last week.")
    assert facts.unsupported("You live in Dunmore.", grounds) is True
    assert facts.unsupported("You live in Kelloch now.", grounds) is False


@pytest.mark.parametrize("said,expected", [
    ("I'm a terrible cook, honestly.", set()),
    ("I'm a good listener.", set()),
    ("My husband thinks I'm allergic to latex, I'm not.", set()),
    ("My name is Sam and I work as a nurse in Leeds.", {("me", "name", "Sam", False), ("me", "job", "nurse", False)}),
    ("I'm a nurse.", {("me", "job", "nurse", False)}),
    ("I'm a primary school teacher.", {("me", "job", "primary school teacher", False)}),
])
def test_what_is_not_a_fact_of_theirs_is_not_kept(said, expected):
    """Finding 3: a trait replaced a job, another person's belief was kept as theirs, a name took the next word."""
    assert {(t.about, t.key, t.value, t.doubt) for t in facts.read(said)} == expected


def test_a_trait_does_not_replace_a_job(db):
    say(db, "I work as a nurse.")
    say(db, "I'm a terrible cook, honestly.", now=NOW + 60)
    assert ("me", "job", "nurse") in current(db)


@pytest.mark.parametrize("sentence", [
    "You're a wonderful daughter, and Ilsa was lucky to have you.", "You're a good listener.",
    "You're a fighter, and you'll get through this.", "You're a survivor.", "You love her very much.",
    "You're a great writer.", "You're a careful driver, I'm sure.", "You love a good challenge.",
    "You enjoy helping people.",
])
def test_a_warm_sentence_is_not_a_claim_of_fact(sentence):
    """Finding 4: only factual keys are checked."""
    told = (PEN, {"about": "my mother", "key": "name", "value": "Ilsa", "said": "my mother Ilsa", "state": "current",
                  "doubt": 0, "at": NOW})
    assert facts.unsupported(sentence, facts.Grounds(facts=told, words="I lost my mother last month.")) is False


def test_a_reply_collapses_to_not_told_only_when_a_fact_about_them_was_asked():
    from neuroscifi.dialogue import grace
    person = facts.Grounds(facts=(PEN,), words="I had a long day.")
    assert grace.vet("You work as a teacher.", grace.Grounds(person=person))[0] != facts.NOT_TOLD
    asked = facts.Grounds(facts=(PEN,), words="What do I do for a living?", about="me")
    assert grace.vet("You work as a teacher.", grace.Grounds(person=asked))[0] == facts.NOT_TOLD


def test_forgetting_a_remark_that_names_a_value_keeps_a_fact_it_does_not_restate(db):
    """Finding 5: a later remark that only names the value took the fact with it."""
    say(db, "I'm from France.")
    say(db, "My mum is allergic to latex.", now=NOW + 60)
    say(db, "Ugh, latex gloves at the dentist again.", now=NOW + 5 * DAY)
    gloves = store.turns(db, store.OWNER)[-1]["id"]
    say(db, "France was lovely last summer.", now=NOW + 6 * DAY)
    summer = store.turns(db, store.OWNER)[-1]["id"]
    forgetting.forget(db, "exchange", gloves, NOW + 7 * DAY)
    forgetting.forget(db, "exchange", summer, NOW + 7 * DAY)
    assert current(db) == {("me", "from", "France"), ("my mum", "allergy", "latex")}


def test_two_people_of_one_name_neither_is_taken_for_the_other(db):
    """Finding 7: the relation named last won, so a true sentence about the other was refused."""
    say(db, "My sister Mira lives in Leeds.")
    say(db, "My colleague Mira lives in York.", now=NOW + 60)
    told = tuple(facts.known(db, store.OWNER))
    grounds = facts.Grounds(facts=told, words="How is everyone?")
    assert facts.unsupported("Mira lives in Leeds.", grounds) is False
    assert facts.unsupported("Mira lives in York.", grounds) is False
    say(db, "Mira moved to Hull.", now=NOW + 120)            # which Mira is not said: nothing is kept
    assert {(a, v) for a, k, v in current(db) if k == "home"} == {("my sister", "Leeds"), ("my colleague", "York")}


def test_a_fact_said_again_keeps_its_first_telling_and_a_surer_one_replaces_a_doubt(db):
    """Seen in the review's correction probe: a value said again as it stood was stored again, replacing itself."""
    say(db, "I'm allergic to amoxicillin.")
    say(db, "Sorry, I meant I'm allergic to amoxicillin.", now=NOW + 60)
    assert [(r["state"], r["said"]) for r in facts.known(db, store.OWNER)] == [("current", "I'm allergic to amoxicillin.")]
    say(db, "I think I might be allergic to latex.", now=NOW + 120)
    say(db, "I'm allergic to latex, the test came back.", now=NOW + 180)
    latex = [(r["state"], r["doubt"]) for r in facts.known(db, store.OWNER) if r["value"] == "latex"]
    assert latex == [("current", 0), ("replaced", 1)]


def test_how_we_talk_lists_each_fact_and_forgets_one_for_good(db, tmp_path):
    """Day 1 review: a person sees and forgets single facts on How we talk (console and Pocket use view() and change());
    the forget is kept, so no restored archive brings the fact back, and a family's change never reaches the owner's."""
    from neuroscifi.dialogue import cli
    say(db, "I'm allergic to penicillin.")
    say(db, "My brother Tavish lives in Dunmore.", now=NOW + 60)
    say(db, "I'm allergic to latex.", person=FAMILY, surface="pocket", now=NOW + 90)
    told = cli.view(db, store.OWNER, NOW + 100)["told"]
    assert [t["words"] for t in told] == ["Your brother's home: Dunmore", "Your brother's name: Tavish", "Allergy: penicillin"]
    assert told[-1]["said"] == "I'm allergic to penicillin."
    pen = told[-1]["id"]
    from neuroscifi.instance.errors import NotFound
    with pytest.raises(NotFound):
        cli.change(db, FAMILY, {"forget_told": pen}, NOW + 110)          # not that family's: nothing happens
    out = cli.change(db, store.OWNER, {"forget_told": pen}, NOW + 120)
    assert ("me", "allergy", "penicillin") not in current(db) and pen not in [t["id"] for t in out["told"]]
    assert db.execute("SELECT 1 FROM dialogue_forgotten WHERE id=?", (pen,)).fetchone()
    assert store.turns(db, store.OWNER)[0]["said"] == "I'm allergic to penicillin."       # the exchange stays
    assert current(db, FAMILY) == {("me", "allergy", "latex")}
    m = Model("Noted.", read=TALK)
    say(db, "How are you?", m, now=NOW + 200)
    assert "allergy: penicillin" not in system_of(m)


def test_a_question_about_what_they_told_is_answered_in_talk_even_when_routing_says_research(db):
    """Seen in the live check after the review: "What am I allergic to?" was routed to research, where the store is
    never read. A question about what the person told is theirs to be answered from what they told."""
    say(db, "I'm allergic to penicillin.")
    out = say(db, "What am I allergic to?", Model("You told me: penicillin.", read={"r": "research"}), now=NOW + DAY)
    assert out is not None and out["kind"] == "talk" and "penicillin" in out["said"]
    assert say(db, "What is the boiling point of tin?", Model("x", read={"r": "research"}), now=NOW + DAY + 60) is None
