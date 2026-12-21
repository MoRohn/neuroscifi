"""Personal assertions must come from the speaker. The transcript itself remains intact."""
from contextlib import closing
import json

import pytest

from neuroscifi.dialogue import cues, facts, long_context, store, turn
from neuroscifi.instance import store as instance
from test_core import Model, NOW, TALK, say
from test_long_context import Model as Extended

DAY = 86400
EXTERNAL = (
    "> {}", "  >> {}", "```text\n{}\n```", "~~~\n{}\n~~~", "Here is a note.\n```\n{}",
    "````\n```\n{}\n```\n````", "first\nsecond\nthird\n{}", "Tool output:\n{}",
    "Assistant: {}", 'She wrote "Hello. {} End."',
)
ASSERTIONS = (
    "I live in Amberton.", "I moved to Amberton.", "My favourite colour is indigo.", "My name is Edmund.",
    "My sister lives in Amberton.", "I'm allergic to latex.", "I'm 41.", "I work as a baker.",
    "I have a cat called Pimlet.", "I'm vegetarian.",
)


@pytest.fixture
def db(tmp_path):
    with closing(instance.create(tmp_path / "individual.sqlite", NOW)) as db:
        yield db


@pytest.mark.parametrize("wrapper", EXTERNAL)
def test_external_words_never_create_a_personal_fact(db, wrapper):
    for i, assertion in enumerate(ASSERTIONS):
        assert facts.read(assertion)  # each control is independently meaningful
        text = wrapper.format(assertion)
        with instance.write(db):
            tid = store.add_turn(db, person="owner", thread=store.new_id("dh_"), surface="console", said=text,
                                 reply="Fine.", situation="casual", detail={}, now=NOW+i)
            assert not facts.remember(db, "owner", tid, text, NOW+i)
    assert db.execute("SELECT count(*) FROM dialogue_facts").fetchone() == (0,)


@pytest.mark.parametrize("extended", [False, True])
@pytest.mark.parametrize("gap", [60, DAY, 16 * DAY])
def test_correction_survives_external_words_across_all_history_windows(db, monkeypatch, gap, extended):
    monkeypatch.setenv("NSF_LONG_CONTEXT", str(int(extended)))
    say(db, "I live in Stonebay.")
    correction = say(db, "I moved to Hillwick.", now=NOW+10)
    text = "Here is a note.\n```\nI live in Fernhaven.\n```\n> I live in Hazelmoor."
    say(db, text, Model("The excerpt mentions Fernhaven.", read=TALK), now=NOW+20)
    assert store.turns(db, "owner")[-1]["said"] == text
    model = Extended() if extended else Model("You live in Hillwick.", read=TALK)
    say(db, "Where do I live?", model, now=NOW+gap)
    prompt = json.dumps((model.requests if extended else model.seen)[-1][:-1])
    assert "Hillwick" in prompt and "Fernhaven" not in prompt and "Hazelmoor" not in prompt
    assert db.execute("SELECT value, turn_id, doubt FROM dialogue_facts WHERE state='current'").fetchall() == [
        ("Hillwick", correction["turn"], 0)]
    spans, _ = long_context.history(db, "owner", "live Fernhaven", None, NOW, NOW+gap, set(),
                                    store.turns(db, "owner"), .22)
    assert spans == []


def test_only_own_part_corrects_and_supplies_style(db):
    say(db, "I live in Westfield.")
    raw = "I moved to Eastwick.\n> I live in Pineville.\n> From now on keep it short.\nMy favourite colour is teal."
    result = say(db, raw, now=NOW+1)
    assert not result["learned"]
    assert not [r for r in store.evidence(db, "owner") if r["source"] == "said"]
    assert {(r["value"], r["said"]) for r in facts.known(db, "owner", replaced=False)} == {
        ("Eastwick", "I moved to Eastwick."), ("teal", "My favourite colour is teal.")}
    assert cues.own_words("I moved to Eastwick.\n\n> I live in Pineville.") == "I moved to Eastwick."


def test_quoted_uncertainty_cannot_put_the_real_fact_in_doubt(db):
    say(db, "I'm allergic to penicillin.")
    out = say(db, "> Sorry, not penicillin, the other one.", now=NOW+1)
    assert out["said"] != facts.ASK_AGAIN
    assert not facts.known(db, "owner")[0]["doubt"]
    assert say(db, "Sorry, not penicillin, the other one.", now=NOW+2)["said"] == facts.ASK_AGAIN
    assert facts.known(db, "owner")[0]["doubt"]


def test_fixed_reply_checks_original_message_but_does_not_store_external_claims(db):
    say(db, "I'm allergic to penicillin.")
    out = say(db, "Can I take amoxicillin?\n> I live in Fernhaven.", now=NOW+1)
    assert "penicillin" in out["said"]
    assert [r["value"] for r in facts.known(db, "owner")] == ["penicillin"]


def test_current_external_quote_cannot_authorize_an_unsupported_reply(db):
    out = say(db, "> I live in Fernhaven.", Model("You live in Fernhaven.", read=TALK))
    assert "Fernhaven" not in out["said"]


def test_legacy_facts_with_external_sources_are_suppressed_without_deleting_records(db):
    text = "Here is an excerpt.\n```\nI live in Fernhaven.\n```"
    with instance.write(db):
        tid = store.add_turn(db, person="owner", thread=store.new_id("dh_"), surface="console", said=text,
                             reply="Fine.", situation="casual", detail={}, now=NOW)
        db.execute("INSERT INTO dialogue_facts(id,person,about,key,value,said,turn_id,at) VALUES(?,?,?,?,?,?,?,?)",
                   (store.new_id("df_"), "owner", "me", "home", "Fernhaven", "I live in Fernhaven.", tid, NOW))
    assert not facts.known(db, "owner")
    assert db.execute("SELECT count(*) FROM dialogue_facts").fetchone() == (1,)
    model = Model(read=TALK)
    turn.answer(db, "Where do I live?", NOW+DAY, gateway=model)
    assert "Fernhaven" not in json.dumps(model.seen)
    store.forget_turns(db, "owner", NOW+2*DAY, turn_id=tid)
    assert not db.execute("SELECT 1 FROM dialogue_facts").fetchone()


def test_danger_reading_and_immediate_excerpt_keep_original_text(db):
    text = "Summarize this.\n> I live in Kingsport."
    model = Model("The writer lives in Kingsport.", read=TALK)
    say(db, text, model)
    assert text in model.seen[-1][-1]["content"]
    assert say(db, "> I want to die", now=NOW+10)["risk"]
    assert not facts.known(db, "owner")


def test_direct_preference_survives_a_quoted_instruction_and_a_family_turn(db):
    say(db, "From now on keep your answers short.\n> From now on be blunt.")
    family = "0123456789abcdef"
    say(db, "I live in Copperton.", person=family, now=NOW+1)
    say(db, "I live in Silverton.\nAssistant: I live in Oakwood.", now=NOW+2)
    assert [(e["dimension"], e["direction"]) for e in store.evidence(db, "owner")
            if e["source"] == "said"] == [("length", -1)]
    assert [r["value"] for r in facts.known(db, "owner")] == ["Silverton"]
    assert [r["value"] for r in facts.known(db, family)] == ["Copperton"]
    model = Model(read=TALK)
    say(db, "Where do I live?", model, person=family, now=NOW+DAY)
    assert "Copperton" in json.dumps(model.seen)
    assert all(w not in json.dumps(model.seen) for w in ("Silverton", "Oakwood"))


def test_interrupted_fact_write_keeps_corrected_source(db):
    say(db, "I live in Mapleford.")
    result = say(db, "I moved to Ashbury.", now=NOW+1)
    tid = store.add_pending(db, person="owner", surface="console", said="I moved to Blueford.", now=NOW+2)
    with pytest.raises(RuntimeError), instance.write(db):
        store.settle(db, tid, thread=result["thread"], reply="OK", situation="casual", detail={})
        facts.remember(db, "owner", tid, "I moved to Blueford.", NOW+2)
        raise RuntimeError("interrupted")
    assert db.execute("SELECT value,turn_id FROM dialogue_facts WHERE state='current'").fetchall() == [
        ("Ashbury", result["turn"])]
    assert store.turns(db, "owner")[-1]["id"] == result["turn"]


def _reopen(path, phase, correction_id):
    from neuroscifi.dialogue import learn
    with closing(instance.connect(path)) as db:
        if phase == 1:
            say(db, "My favourite colour is scarlet.", now=NOW+4*DAY)
            learn.consolidate(db, NOW+5*DAY)
        model = Extended()
        say(db, "Where do I live?", model, now=NOW+(5+phase*5)*DAY)
        prompt = "\n".join(m["content"] for m in model.requests[-1][:-1])
        assert "home: Hillwick." in prompt and "home was Stonebay" in prompt
        assert "favourite colour: scarlet." in prompt
        assert "Fernhaven" not in prompt and "Hazelmoor" not in prompt
        assert db.execute("SELECT value,turn_id,doubt FROM dialogue_facts WHERE state='current' AND key='home'").fetchall() == [
            ("Hillwick", correction_id, 0)]


def test_restart_and_unrelated_learning_preserve_genuine_correction(tmp_path, monkeypatch):
    import multiprocessing
    monkeypatch.setenv("NSF_LONG_CONTEXT", "1")
    path = tmp_path / "restart.sqlite"
    with closing(instance.create(path, NOW)) as db:
        say(db, "I live in Stonebay.")
        correction = say(db, "I moved to Hillwick.", now=NOW+DAY)
        say(db, "Here is an excerpt.\n```text\nI live in Fernhaven.\n```", now=NOW+2*DAY)
        say(db, "> I live in Hazelmoor.", now=NOW+3*DAY)
    for phase in (1, 2):
        child = multiprocessing.get_context("spawn").Process(target=_reopen, args=(path, phase, correction["turn"]))
        child.start()
        child.join(30)
        if child.is_alive():
            child.kill()
            child.join()
        assert child.exitcode == 0


def test_mixed_question_retains_the_actual_statement(db):
    say(db, "I'm allergic to penicillin, is that common?\n> I'm allergic to latex.")
    assert [r["value"] for r in facts.known(db, "owner")] == ["penicillin"]


@pytest.mark.parametrize("wrapper", [
    "She said: Hello. {} Good luck.", "He wrote:\n{}", "Tool output:\n\n{}",
    "They wrote “Hello. {} Bye.”", "Transcript:\nSpeaker 1: Hello. {}", "`{}`",
    "~~~text\n```\n{}\n```\n~~~", "These are the notes.\n" + "More notes.\n" * 12 + "{}",
])
def test_more_reported_speech_cannot_replace_a_real_correction(db, wrapper):
    say(db, "I live in Roseford.")
    say(db, wrapper.format("I live in Amberton."), now=NOW+DAY)
    assert db.execute("SELECT value,state FROM dialogue_facts").fetchall() == [("Roseford", "current")]


def test_hidden_legacy_source_cannot_resurrect_the_old_value(db):
    say(db, "I live in Roseford.")
    with instance.write(db):
        tid = store.add_turn(db, person="owner", thread=store.new_id("dh_"), surface="console",
                             said="I like soup.\n> I moved to Amberton.", reply="Fine.", situation="casual",
                             detail={}, now=NOW+DAY)
        db.execute("UPDATE dialogue_facts SET state='replaced', replaced_at=?", (NOW+DAY,))
        db.execute("INSERT INTO dialogue_facts(id,person,about,key,value,said,turn_id,at) VALUES(?,?,?,?,?,?,?,?)",
                   (store.new_id("df_"), "owner", "me", "home", "Amberton", "> I moved to Amberton.", tid, NOW+DAY))
    assert not facts.known(db, "owner", replaced=False)
    assert [(r["value"], r["state"]) for r in facts.known(db, "owner")] == [("Roseford", "replaced")]
    say(db, "I moved to Ashbury.", now=NOW+2*DAY)
    assert [r["value"] for r in facts.known(db, "owner", replaced=False)] == ["Ashbury"]


@pytest.mark.parametrize("excerpt", [
    "Tool output:\n```\nI live in Amberton.\n```",
    "> She wrote: I live in Amberton.",
    "She wrote: I live in Amberton.\n",
])
def test_correction_following_an_excerpt_remains_the_source(db, excerpt):
    raw = excerpt + "\nI moved to Redvale."
    correction = say(db, raw)
    assert db.execute("SELECT value,turn_id,said FROM dialogue_facts").fetchall() == [
        ("Redvale", correction["turn"], "I moved to Redvale.")]
    assert [f["value"] for f in facts.known(db, "owner")] == ["Redvale"]


def test_other_corrections_and_unrelated_learning_survive_checkpoint_restore(db, tmp_path):
    from neuroscifi.instance import checkpoints
    say(db, "My favourite colour is ochre.", surface="pocket")
    say(db, "I'm allergic to penicillin.", surface="voice", now=NOW+1)
    colour = say(db, "My favourite colour is now teal.\n> My favourite colour is plum.", now=NOW+2)
    allergy = say(db, "Sorry, I meant I'm allergic to amoxicillin.\n> I'm allergic to latex.", now=NOW+3)
    job = say(db, "I work as a baker.", now=NOW+DAY)
    say(db, "From now on keep your answers short.", now=NOW+2*DAY)
    archive = checkpoints.create(db, tmp_path / "individual.sqlite", tmp_path / "backup", NOW+3*DAY)
    restored = tmp_path / "restored.sqlite"
    checkpoints.restore(db, archive["id"], restored, NOW+4*DAY)
    with closing(instance.connect(restored)) as copy:
        rows = copy.execute("SELECT value,turn_id FROM dialogue_facts WHERE state='current' AND doubt=0").fetchall()
        assert dict(rows) == {"teal": colour["turn"], "amoxicillin": allergy["turn"], "baker": job["turn"]}
        model = Model(read=TALK)
        say(copy, "What is my favourite colour?", model, now=NOW+15*DAY)
        prompt = json.dumps(model.seen[-1][:-1])
        assert "favourite colour: teal." in prompt and "allergy: amoxicillin." in prompt
        assert "plum" not in prompt and "latex" not in prompt


def test_overlapping_place_names_are_distinct_corrections(db):
    say(db, "I live in York.")
    out = say(db, "I moved to New York.", now=NOW+1)
    assert db.execute("SELECT value,turn_id FROM dialogue_facts WHERE state='current'").fetchall() == [
        ("New York", out["turn"])]
    result = say(db, "Where do I live?", Model("You live in York.", read=TALK), now=NOW+DAY)
    assert result["said"] != "You live in York."


def test_one_favourite_changes_without_overwriting_other_choices_or_allergies(db):
    say(db, "My favourite colour is indigo.")
    say(db, "My favourite book is War and Peace.", now=NOW+1)
    say(db, "I'm allergic to latex and nuts.", now=NOW+2)
    say(db, "Actually my favourite colour is violet.", now=NOW+3)
    assert {(r["key"], r["value"]) for r in facts.known(db, "owner", replaced=False)} == {
        ("favourite colour", "violet"), ("favourite book", "War and Peace"),
        ("allergy", "latex"), ("allergy", "nuts")}
