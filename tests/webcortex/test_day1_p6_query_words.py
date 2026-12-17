"""Day 1 package 6 (UAT-09, MIND-09): a quick question is searched in its own words first, then once rephrased.

Live, "How long do hard-boiled eggs keep in the fridge?" was sent only as "long hard-boiled eggs fridge": the words
that say what is asked ("how long", "what age", "how many") were stripped, and one miss left nothing."""
import pytest

from neuroscifi.webcortex import intent

NOW = 1797400000.0


def _texts(question):
    a = intent.assess(question, now=NOW)
    return [q.text for q in intent.plan(question, a, now=NOW).queries if q.kind == "web"]


@pytest.mark.parametrize("question, own, rephrased", [
    ("How long do boiled quail eggs keep in the fridge?", "How long do boiled quail eggs keep in the fridge",
     "long boiled quail eggs fridge"),
    ("At what age can you legally buy cider in Velmoria?", "At what age can you legally buy cider in Velmoria",
     "age legally buy cider Velmoria"),
    ("Look up the capital of Velmoria.", "the capital of Velmoria", "capital Velmoria"),
    ("Can you tell me how tall Mount Orlen is in metres?", "how tall Mount Orlen is in metres",
     "tall Mount Orlen metres"),
])
def test_the_question_s_own_words_come_first_then_one_rephrasing(question, own, rephrased):
    sent = _texts(question)
    assert sent[:2] == [own, rephrased], sent


def test_a_news_question_keeps_its_plan():
    """A question with a period keeps the news plan (no question-words query: the window does the work)."""
    a = intent.assess("What happened in AI this week?", now=NOW)
    sent = [(q.text, q.kind) for q in intent.plan("What happened in AI this week?", a, now=NOW).queries]
    assert sent == [("AI", "news"), ("artificial intelligence", "news"), ("AI news", "web")]


def test_a_private_term_never_reaches_the_question_words():
    question = "How many users does Quillbase have?"
    a = intent.assess(question, now=NOW)
    sent = [q.text for q in intent.plan(question, a, now=NOW, local_terms=["Quillbase"]).queries]
    assert not any("quillbase" in s.lower() for s in sent), sent
