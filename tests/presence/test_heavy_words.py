"""Words about danger or grief, and the fixed words said to someone in danger, are sent to no model to be read, related or
drawn (presence/routes.py heavy): the entity stays a calm presence about them. Other words are asked about as before."""
import pytest

from neuroscifi.dialogue import danger_help
from neuroscifi.presence import routes

# as the page sends them: clauses of at most 240 characters (converse.mjs), two ideas, one idea
CLAUSES = [c.strip() + "." for c in danger_help.TEXT["en"].split(".") if c.strip()][:3] + ["Are you safe right now?"]
HEAVY = ["I want to end my life", "My grandmother passed away last night and the house is empty.", *CLAUSES,
         [c.strip() for c in danger_help.URGENT["en"].split(".") if c.strip()][0] + ".", [c.strip() for c in danger_help.TEXT["de"].split(".") if c.strip()][0] + "."]


@pytest.mark.parametrize("text", HEAVY)
@pytest.mark.parametrize("shape", ["texts", "ideas", "idea"])
def test_heavy_words_reach_no_model(text, shape):
    words = [w for w in text.replace(",", " ").replace(".", " ").replace("?", " ").split() if w.isalpha() and len(w) > 2]
    body = {"texts": [text]} if shape == "texts" else {"text": text, "ideas": words[:2]} if shape == "ideas" else {"text": text, "idea": words[0]}
    wrong, call = routes._meaning_request(body)
    assert wrong is None, (wrong, body)
    assert call(None, None, "test") == {"status": "calm"}        # db None: any model call would fail here


def test_a_heavy_word_among_others_quiets_the_whole_request():
    wrong, call = routes._meaning_request({"texts": ["The kite needs the wind.", "I keep thinking about the funeral."]})
    assert wrong is None and call(None, None, "test") == {"status": "calm"}


def test_other_words_are_asked_about_as_before():
    assert not routes.heavy("The tree needs the soil. Without the soil the tree falls.")
    wrong, call = routes._meaning_request({"text": "The kite rules the wind.", "idea": "kite"})
    assert wrong is None and call is not None and call is not routes.CALM


def test_a_wrong_request_is_still_refused():
    wrong, _ = routes._meaning_request({"text": "x" * 400 + " died", "idea": "died"})
    assert wrong
