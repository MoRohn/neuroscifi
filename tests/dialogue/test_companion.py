"""Public talk entry point with intentionally pushy drafts."""

import pytest

from test_core import Model, NOW, TALK, say
from neuroscifi.dialogue import cues, learn, store
from neuroscifi.instance import store as instance_store


@pytest.fixture
def db(tmp_path):
    with instance_store.create(tmp_path / "talk.sqlite", NOW) as conn:
        yield conn
    conn.close()


def detail(db):
    return store.turns(db, "owner")[-1]["detail"]


def test_listening_and_repair_do_not_repeat_advice_or_questions(db):
    model = Model("Again, after all that work. What will you try next?\n[[look up: buying parts]]", read=TALK)
    out = say(db, "I just need to vent. The tire is flat again.", model)
    assert out["said"] == "Again, after all that work."
    assert not out["look_up"]
    for i, text in enumerate(["Less advice.", "That sounded patronizing."], 1):
        out = say(db, text, model, NOW + i, spoken=True)
        assert detail(db)["move"] == "repair" and "parts" not in out["said"]
        assert not out["look_up"] and "?" not in out["said"] and not detail(db)["drafts"]
    say(db, "I found my pump.", model, NOW + 3)
    assert detail(db)["move"] == "acknowledge"
    say(db, "Give me one tip for patching the tire.", now=NOW + 4)
    assert detail(db)["move"] == "suggest"


def test_decline_and_accept_are_local(db):
    say(db, "One idea for dinner?", Model("Try lentils.", read=TALK))
    say(db, "Not now.", now=NOW + 1)
    assert detail(db)["move"] == "close"
    assert not [e for e in store.evidence(db, "owner") if e["dimension"] == "note"]
    say(db, "Any ideas for lunch?", now=NOW + 2)
    assert detail(db)["move"] == "suggest"


def test_stop_is_topic_specific_across_sessions_and_reversible(db):
    say(db, "Stop suggesting meditation.")
    say(db, "Stop suggesting journaling.", now=NOW + 1)
    model = Model("Try meditation.\n[[look up: meditation]]", read=TALK)
    out = say(db, "Suggest a quiet break.", model, NOW + 345600)
    assert "meditation" not in out["said"].lower() and not out["look_up"]
    assert "journaling" in str(model.seen[-1])
    say(db, "You can suggest meditation again.", now=NOW + 345601)
    out = say(db, "Suggest a quiet break.", model, NOW + 691200)
    assert "meditation" in out["said"].lower()
    assert "journaling" in str(model.seen[-1])
    assert "stop suggesting meditation" not in str(model.seen[-1]).lower()


@pytest.mark.parametrize(
    "words",
    [
        'She said "less advice."',
        "> Stop suggesting yoga.",
        "I told him to stop suggesting tea.",
        "That sounded patronizing in the play.",
        "Not now, but how do I shorten it?",
    ],
)
def test_no_boundary_from_copy_or_narration(words):
    assert not cues.directives(words, after_reply=True)


def test_repeated_question_and_explicit_invitation(db):
    say(db, "I made soup.", Model("How did it go?", read=TALK))
    model = Model("The pot survived. What about tomorrow?", read=TALK)
    assert say(db, "I spilled a little.", model, NOW + 1)["said"] == "The pot survived."
    assert "?" in say(db, "Ask me one question about it.", model, NOW + 2)["said"]


def test_preference_removal_also_excludes_echoes(db):
    say(db, "Always keep your answers short.")
    store.forget_learned(db, "owner", NOW + 1, dimension="length")
    learn.consolidate(db, NOW + 2)
    model = Model(read=TALK)
    for gap in (3, 86400, 345600):
        say(db, "Do you remember how I like my answers?", model, NOW + gap)
        assert "always keep your answers short" not in str(model.seen[-1]).lower()
        assert "length" not in detail(db)["style"]


def test_later_standing_change_and_current_instruction(db):
    say(db, "Shorter.")
    say(db, "Always give me detailed answers.", now=NOW + 1)
    say(db, "Explain tuples.", now=NOW + 2)
    assert detail(db)["style"]["length"] == [2, "said"]
    say(db, "Just this once, be brief. Explain a queue.", now=NOW + 3, options={"learned": False})
    assert detail(db)["style"]["length"] == [-2, "now"]


def test_unrelated_creation_does_not_receive_old_address(db):
    say(db, "I live in Mossford.")
    model = Model(read={"r": "task few"})
    say(db, "Write a one-line caption for a lighthouse.", model, NOW + 345600)
    assert "Mossford" not in str(model.seen[-1])
    say(db, "Where do I live?", model, NOW + 691200)
    assert "Mossford" in str(model.seen[-1])


def test_no_unsolicited_repetition_after_refusal(db):
    say(db, "Stop suggesting meditation.")
    model = Model("You have the afternoon free. Try meditation.", read=TALK)
    out = say(db, "I cleared my schedule.", model, NOW + 345600)
    assert out["said"] == "You have the afternoon free."


def test_one_off_does_not_replace_standing_or_train_a_habit(db):
    say(db, "Always give me detailed answers.")
    say(db, "Just this once, be brief. Explain a queue.", now=NOW + 1)
    say(db, "Explain a stack.", now=NOW + 2)
    assert detail(db)["style"]["length"] == [2, "said"]
    assert len([e for e in store.evidence(db, "owner") if e["dimension"] == "length"]) == 1


def test_reversal_then_withdrawal_cannot_resurrect_an_older_rule(db):
    say(db, "Stop suggesting meditation.")
    say(db, "You can suggest meditation again.", now=NOW + 10)
    store.withdraw(db, "owner", store.evidence(db, "owner")[-1]["id"], NOW + 11)
    assert not [e for e in store.evidence(db, "owner") if e["dimension"] == "note"]


def test_quoted_material_does_not_turn_a_repair_into_an_ack(db):
    say(db, "I planted beans.")
    out = say(db, 'Less advice. Translate "good night" into Spanish.', Model("Buenas noches.", read=TALK), NOW + 1)
    assert out["said"] == "Buenas noches."


def test_empty_filtered_draft_uses_existing_redraw(db):
    model = Model("How did it happen?", "All that work, and the tire's flat again.", read=TALK)
    out = say(db, "I just want to vent. That tire went flat again.", model)
    assert "tire" in out["said"] and "?" not in out["said"]
    assert "Examples of your manner" not in str(model.seen[-1])


def test_direct_brevity_drops_extra_prose_and_preserves_code(db):
    model = Model("One. Two. Three. Four.", "Here it is.\n\n```py\nprint('Hello.')\n```", read=TALK)
    say(db, "Explain a loop.")
    assert say(db, "Shorter.", model, NOW + 1)["said"] == "One. Two."
    assert "print" in say(db, "Give me Python code.", model, NOW + 2)["said"]


def test_no_pitch_after_one_requested_idea(db):
    model = Model("Read for five minutes. Want me to pick a book?", read=TALK)
    assert say(db, "Give me one suggestion.", model)["said"] == "Read for five minutes."


def test_delete_pre_upgrade_instruction_without_erasing_transcript(db):
    say(db, "Always keep your answers short.")
    db.execute("UPDATE dialogue_turns SET detail='{}'")
    store.forget_learned(db, "owner", NOW + 1, dimension="length")
    model = Model(read=TALK)
    say(db, "Remember how I like my answers?", model, NOW + 2)
    assert "Always keep your answers short" not in str(model.seen[-1])
    assert store.turns(db, "owner")[0]["said"] == "Always keep your answers short."


def test_ordinary_clarity_after_brevity(db):
    say(db, "Always keep your answers short.")
    model = Model("A list is ordered. It can change. For instance, `append` adds an element.", read=TALK)
    assert say(db, "Explain a Python list.", model, NOW + 1)["said"] == "A list is ordered. It can change."


def test_unnamed_rejection_does_not_repeat_the_same_step(db):
    say(db, "Give me a suggestion.", Model("Try a walk.", read=TALK))
    say(db, "Stop suggesting this.", now=NOW + 1)
    out = say(db, "Any ideas?", Model("Try a walk.", "Draw a postcard.", read=TALK), NOW + 2)
    assert out["said"] == "Draw a postcard."
    assert not [e for e in store.evidence(db, "owner") if e["scope"] == "always"]


def test_negated_invitation_is_not_permission_to_ask(db):
    model = Model("One page is a start. Which book?", read=TALK)
    out = say(db, "Don't ask me a question. I finished a page.", model)
    assert "?" not in out["said"]


def test_asking_about_feedback_creates_no_preference():
    assert not cues.read("Do you remember when I asked for shorter replies?", after_reply=True).directives


def test_mixed_request_keeps_the_topic_without_the_style_after_reset(db):
    say(db, "Always keep your answers short. Explain a copper hinge.", Model("It pivots.", read=TALK))
    store.forget_learned(db, "owner", NOW + 1)
    model = Model(read=TALK)
    say(db, "What is it made of?", model, NOW + 2)
    assert "copper hinge" in str(model.seen[-1]) and "Always keep" not in str(model.seen[-1])


@pytest.mark.parametrize("words", ["Always give me detailed answers.", "From now on, give me more detail."])
def test_preference_confirmation_does_not_become_a_detailed_answer(db, words):
    say(db, words, Model("I'll guess what the silence means.", read=TALK))
    assert detail(db)["drafts"] == 0
    assert detail(db)["words"] < 12
    model = Model("It has two parts.", read=TALK)
    assert say(db, "Give me more detail.", model, NOW + 2)["said"] == "It has two parts."


def test_no_interview_at_first_meeting(db):
    out = say(db, "Hello, first time here.", Model("Welcome. Are you in a rush?", read=TALK))
    assert out["said"] == "Welcome."


def test_brief_text_omits_extra_paragraph(db):
    model = Model("The queue is FIFO. The stack is LIFO.\n\nIn other words, consider a line.", read=TALK)
    say(db, "Always keep your answers short.")
    assert say(db, "Explain stacks and queues.", model, NOW + 1)["said"] == "The queue is FIFO. The stack is LIFO."


def test_first_contact_does_not_claim_privacy_or_a_shared_episode(db):
    out = say(db, "Hello, I'm new here.", Model("Welcome. Nobody else can hear you.", read=TALK))
    assert out["said"] == "Welcome."
    out = say(db, "I prefer follow-up questions.", Model("How is the bookshelf?", read=TALK), NOW + 1)
    assert "bookshelf" not in out["said"] and not out["applied"]
    assert detail(db)["style"]["initiative"] == [2, "now"]


def test_repeated_example_leak_is_not_released_when_all_drafts_fail(db):
    out = say(db, "I finished my project.", Model("How's that bookshelf coming along?", read=TALK))
    assert "bookshelf" not in out["said"]


def test_bare_personal_facts_do_not_invite_invented_backstory(db):
    out = say(db, "I live in Larchwood.", Model("Larchwood has a lovely old mill.", read=TALK))
    assert "mill" not in out["said"] and "Larchwood" in out["said"]
    out = say(db, "My dog is called Orion.", Model("Does he like the old mill?", read=TALK), NOW + 1)
    assert "Orion" in out["said"] and "mill" not in out["said"]
    out = say(db, "I live in Larchwood. Can you write a rhyme?", Model("On the hill.", read=TALK), NOW + 2)
    assert out["said"] == "On the hill."


def test_memory_inspection_is_grounded_even_if_model_insists_after_reset(db):
    say(db, "Keep your answers short.")
    prompt = "Do you remember when I asked for shorter replies?"
    model = Model("Yes. I'm keeping them short.", read=TALK)
    assert "shorter" in say(db, prompt, model, NOW + 345600)["said"]
    store.forget_learned(db, "owner", NOW + 345601, dimension="length")
    out = say(db, prompt, model, NOW + 691200)
    assert "no active" in out["said"].lower() and not store.evidence(db, "owner")
    store.set_preference(db, "owner", "length", 1, NOW + 691201)
    out = say(db, prompt, model, NOW + 691202)
    assert "more detail" in out["said"].lower()
