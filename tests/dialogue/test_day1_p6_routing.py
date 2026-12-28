"""Day 1 package 6 (UAT-08): the right place for a message.

- Years and names with a number are no sum (DAY1-L03: "the 2019 and 2023 ... specifications" was answered as talk).
- A question about the conversation itself is talk, whatever the model reads (MIND-07: "where was I going again?" went
  to the web).
- The decision is recorded with its reason, for talk and for research alike."""
import time

import pytest

from neuroscifi.dialogue import cues, route, store, turn
from neuroscifi.instance import store as instance_store

from test_core import NOW, TALK, Model


@pytest.fixture
def db(tmp_path):
    return instance_store.create(tmp_path / "i.sqlite", time.time())


@pytest.mark.parametrize("text", [
    "What are the main differences between the 2019 and 2023 Velmorian cider laws?",
    "How did the population of Orlenfeld change between 1990 and 2020?",
    "Which is lighter, the Kestrel 15 or the Kestrel 16?",
    "Was the Orlen bridge built before 1900 or after 1950?",
])
def test_years_and_numbered_names_are_no_sum(text):
    assert "sum" not in cues.read(text).cues


@pytest.mark.parametrize("text", [
    "What is 17 times 23?", "Is 391 a prime number?", "What's 15% of 240?", "Which is bigger, 3/7 or 5/12?",
    "If I have 12 apples and eat 5, how many are left?",
])
def test_arithmetic_is_still_a_sum(text):
    assert "sum" in cues.read(text).cues


@pytest.mark.parametrize("text", [
    "Where was I going again, and for how long?",
    "What did I tell you my sister's name was?",
    "Which one did I say I liked again?",
    "Have I mentioned the trip to Velmoria before?",
    "Remind me what we decided about the garden?",
    "What did you say the bridge was called again?",
])
def test_a_question_about_the_conversation_is_talk_whatever_the_model_reads(db, text):
    turn.answer(db, "I'm off to Velmoria for five days next week.", NOW, gateway=Model("Lovely.", read=TALK))
    out = turn.answer(db, text, NOW + 60, gateway=Model("You said Velmoria, for five days.", read={"r": "research"}))
    assert out is not None and out["kind"] == "talk", out
    assert store.turns(db, "owner")[-1]["detail"]["read"]["why"]


@pytest.mark.parametrize("text", [
    "When was the Orlen bridge opened again?",        # "again" without the person in it: a world question
    "What is the capital of Velmoria?",
])
def test_a_world_question_still_goes_to_research(db, text):
    assert turn.answer(db, text, NOW, gateway=Model("x", read={"r": "research"})) is None


def test_every_decision_says_why():
    reading = cues.read("look up the population of Velmoria")
    found = route.decide(Model(read=TALK), "look up the population of Velmoria", reading)
    assert found.to == "research" and found.why
    found = route.decide(Model(read=TALK), "I had a lovely walk today", cues.read("I had a lovely walk today"))
    assert found.to == "talk" and found.why
    found = route.decide(Model(read={"r": "research"}), "Velmoria's tallest tower, how tall?", cues.read("Velmoria's tallest tower, how tall?"))
    assert found.why


@pytest.mark.parametrize("text", ["How old is the Great Pyramid of Giza?", "where does the platypus live?",
                                  "What does the enzyme lactase do for work?"])
def test_a_world_question_is_not_read_as_one_about_what_they_told(text):
    """Day 1 package 6 development set: "the" was read as a named person (the name pattern ignored case)."""
    from neuroscifi.dialogue import facts
    assert facts.asked(text) is None


@pytest.mark.parametrize("text, about", [("How old is Branwen?", "branwen"), ("how old is my sister", "my sister"),
                                         ("Where does Tomos live?", "tomos")])
def test_a_question_about_someone_they_named_still_is(text, about):
    from neuroscifi.dialogue import facts
    assert facts.asked(text)[0] == about


@pytest.mark.parametrize("text", ["Hang on, what was I saying?", "What were we talking about?"])
def test_more_questions_about_this_conversation_are_read(text):
    assert "about_talk" in cues.read(text).cues


# ---- a message that asks what a public source says (v1.1.6) ----------------------------------------------------------
# "What is the newest stable Linux kernel release listed on <site> ...?" was talk: one topic word (linux, git, sql, docker)
# made it "a technical question" before anything read what it asks for. The sites and things here are invented.
TALKS = {"r": "technical few"}


@pytest.mark.parametrize("text", [
    "What is the newest stable Linux kernel release listed on orlenkernel.org and what date is shown for it?",
    "How many compiler back ends are listed on velmoc.org?",
    "What does the front page of docs.velmorian.org say about the scheduler API?",
    "I'm reading about git. What is the newest version shown on velmo-scm.com?",
    "Can you tell me which SQL migration guide is on velmodb.com?",
    "What does velmoria.com currently list as its opening price?",
    "Which Linux builds are listed on velmo.io?",
    "Which algorithm does the velmocode.org collation page describe?",
    "Check velmo-lang.org. What kernel edition is supported today?",
])
def test_a_question_about_what_a_named_site_says_is_looked_up(text):
    found = route.decide(Model(read=TALKS), text, cues.read(text))
    assert (found.to, found.by) == ("research", "reflex"), found


@pytest.mark.parametrize("text", [
    "Find the list of supported releases on velmojs.org",
    "Show me the index entry for the TLS schema on orlen-editor.org",
    "Compare the async features on docs.velmorian.org with those on velmojs.org",
    "please get the exchange table from velmobank.com.",
])
def test_a_request_for_what_a_named_site_holds_is_looked_up_without_a_question_mark(db, text):
    assert route.decide(Model(read=TALKS), text, cues.read(text)).to == "research"
    assert turn.answer(db, text, NOW, gateway=Model("x", read=TALKS)) is None


def test_a_technical_word_does_not_hide_a_question_about_a_release():
    text = "What is the newest stable Linux kernel release?"
    assert route.decide(Model(read=TALKS), text, cues.read(text)).to == "research"


@pytest.mark.parametrize("read, to", [({"r": "research"}, "research"), (TALKS, "talk")])
def test_a_fact_asked_with_a_technical_word_is_the_models_to_read(read, to):
    text = "What is the date of the last Docker engine release?"
    found = route.decide(Model(read=read), text, cues.read(text))
    assert (found.to, found.by) == (to, "model")


@pytest.mark.parametrize("text", ["How long does a docker build usually take?", "When does the kernel free the buffer?"])
def test_how_a_technical_thing_works_is_still_talk(text):
    found = route.decide(Model(read={"r": "research"}), text, cues.read(text))
    assert (found.to, found.by) == ("talk", "reflex")


def test_a_request_the_model_reads_as_research_is_not_a_statement():
    text = "Find the opening year of the Orlen bridge"
    assert route.decide(Model(read={"r": "research"}), text, cues.read(text)).to == "research"
    assert route.decide(Model(read=TALK), text, cues.read(text)).to == "talk"


@pytest.mark.parametrize("text", ["I found the Orlen bridge lovely", "Find my sister's address in Orlenfeld",
                                  "The Orlen bridge opened in 1931", "Tell me what I said about Tomvar"])
def test_a_statement_or_a_personal_request_is_still_never_researched(text):
    assert route.decide(Model(read={"r": "research"}), text, cues.read(text)).to == "talk"


@pytest.mark.parametrize("text", [
    "I was on orlenkernel.org yesterday and it was lovely.",                 # a statement
    "Is my account on velmobank.com suspended?",                             # theirs
    "Why does my function in utils.py throw an exception?",
    "What exception does asyncio.run raise?", "What is returned from user.id in the ORM?",       # code, no site
    "What went wrong in the mail from tomvar@velmobank.com?",                # an address, no site
    "How is an asp.net app compiled?",
    "What is listed on printer.local?", "What does nas.lan show?",           # the person's own network
    "Write a poem about what is listed on orlenkernel.org",
    "What do you think of the design on orlenkernel.org?",
    "hey, how was your day?", "What can you do?", "Explain how a mutex differs from a spinlock",
])
def test_these_name_no_public_source_to_look_up(text):
    assert "look_up" not in cues.read(text).cues


def test_a_named_site_is_not_looked_up_when_asked_to_stay_offline():
    text = "From memory, what is listed on orlenkernel.org?"
    assert route.decide(Model(read=TALKS), text, cues.read(text)).to == "talk"


@pytest.mark.parametrize("text", ["Look up the height of Mount Orlen and tell me the prefecture too.",
                                  "Look up the Orlen bridge and let me know when it opened"])
def test_tell_me_is_no_self_disclosure(db, text):
    assert turn.withheld(text) is None
    assert turn.answer(db, text, NOW, gateway=Model("x", read=TALK)) is None


@pytest.mark.parametrize("text, left", [("I have Orlen fever. Tell me what is listed on velmohealth.org?", "fever"),
                                        ("tell me why my Orlen count is high", "Orlen")])
def test_what_they_tell_beside_tell_me_is_still_withheld(text, left):
    assert left in turn.withheld(text)[1]


def test_a_refused_date_in_a_public_question_is_not_answered_with_the_clock():
    from neuroscifi.dialogue import facts, grace
    dated = "The date is 5 December."

    def said(message):
        return grace.vet(dated, grace.Grounds(person=facts.Grounds(message=message)))
    assert said("When did the Orlen bridge committee publish its report?") == (grace.NOT_LOOKED_UP, ["invented_time"])
    assert said("is it nearly noon?") == (grace.NO_CLOCK, ["invented_time"])
    assert grace.vet(dated)[0] == grace.NO_CLOCK
