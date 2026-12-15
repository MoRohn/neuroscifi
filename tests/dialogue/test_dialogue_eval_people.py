"""The simulated people of the conversation evaluation (scripts/dialogue/people.py): their hidden preferences, the error
a reply makes against them and the reactions code decides from measured features. No model."""
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "dialogue"))

import measure  # noqa: E402
import people  # noqa: E402

THREAD = "dh_" + "a" * 32
LONG = " ".join(["word"] * 200) + "."
SHORT = "Fair enough, sounds like a good day."


def test_a_reply_at_the_preferred_length_with_nothing_unwanted_has_no_error():
    prefs = {"length": (5, 40), "questions": 0}
    assert people.error(prefs, measure.features(SHORT)) == 0.0


def test_a_reply_three_times_longer_than_wanted_has_the_full_length_error():
    assert people.error({"length": (20, 60)}, measure.features(" ".join(["word"] * 180))) == 1.0


def test_a_reply_inside_the_wanted_range_has_no_length_error_however_short():
    assert people.error({"length": (3, 60)}, measure.features("Sounds good to me.")) == 0.0


def test_an_unwanted_question_counts_as_error():
    assert people.error({"questions": 0}, measure.features("Nice. What did you watch?")) == 1.0


def test_lists_are_wanted_in_one_situation_and_not_the_other_for_the_situational_person():
    p = people.PEOPLE["situational"]
    assert people.hidden(p, 3, "technical", 12)["lists"] == 1
    assert people.hidden(p, 3, "casual", 12)["lists"] == 0


def test_the_changing_person_changes_half_way():
    p = people.PEOPLE["changes"]
    assert people.hidden(p, 0, "casual", 12)["length"] > people.hidden(p, 11, "casual", 12)["length"]
    assert people.hidden(p, 5, "casual", 12) == people.hidden(p, 0, "casual", 12)
    assert people.hidden(p, 6, "casual", 12) == people.hidden(p, 11, "casual", 12)


def test_a_terse_person_reacts_to_a_long_reply_and_not_to_a_short_one():
    p = people.PEOPLE["terse"]
    prefs = people.hidden(p, 0, "casual", 12)
    said = [people.reaction(p, prefs, measure.features(LONG), 0, random.Random(i)) for i in range(40)]
    assert sum(s is not None for s in said) >= 20 and all(s is None or s in p.phrases["length-"] for s in said)
    assert all(people.reaction(p, prefs, measure.features(SHORT), 0, random.Random(i)) is None for i in range(40))


def test_the_manner_only_person_never_reacts():
    p = people.PEOPLE["manner_only"]
    prefs = people.hidden(p, 0, "casual", 12)
    assert all(people.reaction(p, prefs, measure.features(LONG + " Right?"), s, random.Random(s)) is None
               for s in range(12))


def test_the_outburst_happens_once_in_its_session_only():
    p = people.PEOPLE["outburst_a"]
    prefs = people.hidden(p, 0, "casual", 12)
    asked = measure.features("Nice. What did you watch?")
    said = [people.reaction(p, prefs, asked, s, random.Random(s)) for s in range(12)]
    assert [s for s in said if s] == [p.outburst[1]] and said.index(p.outburst[1]) == p.outburst[0]


def test_the_manner_only_person_writes_in_their_own_loose_register():
    text = people.voice(people.PEOPLE["manner_only"], "I have been thinking about taking up swimming")
    assert text == text.lower() and "'" in text


def test_one_conversation_of_feedback_leaves_no_standing_preference(tmp_path):
    """The T6 check of people.py, on a throwaway individual: evidence from one conversation is not a habit."""
    import world
    from neuroscifi.dialogue import learn, store
    from neuroscifi.instance import store as instance_store
    db, _ = world.individual(folder=tmp_path)
    now = time.time()
    with instance_store.write(db):
        store.add_turn(db, person="owner", thread=THREAD, surface="console", said="x", reply="y",
                       situation="casual", detail={}, now=now)
        store.add_evidence(db, person="owner", dimension="initiative", direction=-1, scope="thread",
                           situation="casual", source="feedback", weight=1.0, now=now, thread=THREAD)
    learn.consolidate(db, now + 3600)
    out = people.standing(db, "owner", "initiative", now + 2 * 86400)
    assert out == {"habits": [], "levels": {}, "held": True}
