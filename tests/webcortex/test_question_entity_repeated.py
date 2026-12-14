"""The question's entity when its name is said more than once (acceptance journey A, seed 3, lane k4): in "What are the
Juniper shipment arrival date and the Juniper shipment weight?" each mention completes the name differently, and what
the mentions share ("Juniper shipment") is the entity; the words that differ ("arrival date", "weight") are what is
asked. A direct answer ("The Juniper shipment arrives on 15 January 2027.") is then about the question's entity, so it
is not set aside as off the question's subject. Expected values follow from the question's own words."""
from neuroscifi.webcortex import claims as C
from neuroscifi.webcortex import synthesis as S
from neuroscifi.webcortex import text as T
from neuroscifi.webcortex.types import Claim

QUESTION = "What are the Juniper shipment arrival date and the Juniper shipment weight?"


def _claim(sentence):
    """A statement of a page titled "Juniper details" as extraction keys it for the question."""
    return Claim(id="c", text=sentence, source_url="https://a.example/j", domain="a.example", title="Juniper details",
                 retrieved_at=1.0, key=C.claim_key(sentence), kind="statement", polarity=1, values=T.values(sentence),
                 relevance=0.2)


def test_a_name_said_twice_is_completed_by_what_both_mentions_share():
    focus = S.question_focus(QUESTION, {})
    assert focus["entities"] == [C.subject_tokens("Juniper shipment")]
    assert {T.stem("arrival"), T.stem("weight")} <= frozenset().union(*focus["relation"])
    for sentence in ("The Juniper shipment arrives on 15 January 2027.",
                     "The Juniper shipment weighs 250 kilograms according to the committee."):
        assert S.subject_tier(_claim(sentence), focus) == 0, sentence


def test_a_name_said_once_keeps_its_whole_phrase_and_other_subjects_stay_apart():
    newt = S.question_focus("Is it true that the brain of the Ostra marsh newt contains 86 million neurons?", {})
    assert newt["entities"] == [C.subject_tokens("Ostra marsh newt")]                      # control: as before
    bridge = S.question_focus("When did the Halvorsen Bridge open?", {})
    assert bridge["entities"] == [C.subject_tokens("Halvorsen Bridge")]
    other = _claim("The Kestrel ferry arrives on 15 January 2027.")
    assert S.subject_tier(other, S.question_focus(QUESTION, {})) == 2                    # another subject
