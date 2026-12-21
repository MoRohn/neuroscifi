# ruff: noqa: F811
"""Exercise the real talk, How we talk and voice paths with isolated people and a stand-in model."""
from contextlib import closing
import time

import pytest

from neuroscifi.dialogue import cli, cues, store, turn
from neuroscifi.instance import store as instance_store
from test_surfaces import db, handle, instance, model  # noqa: F401


def say(db, words):
    out = turn.answer(db, words, time.time())
    assert out["delivery"]["turn"] == out["turn"]
    return out["delivery"]


def test_owner_channel_controls_survive_reopen_and_clear_separately(db, model, instance):
    assert say(db, "Speak more slowly.")["pace"] < 1
    assert say(db, "Less animation.")["motion"] < .5
    say(db, "Keep the humor, but be more direct.")
    with closing(instance_store.connect(instance)) as again:
        reply = handle(again, "I finally finished my painting!")
        plan = reply.public()["delivery"]
        assert plan["intent"] == "celebrate" and plan["pace"] < 1 and plan["motion"] < .5
        assert set(plan) == {"v", "turn", "intent", "tone", "pace", "motion", "energy"}
        assert "delivery" not in reply.text and "delivery" not in " ".join(reply.speech)
        style = store.turns(again, store.OWNER)[-1]["detail"]["style"]
        assert style["directness"][0] > 0 and style["humour"][0] > 0
        assert "Speak more slowly" not in str(model.seen[-1])
        change = lambda key, value: cli.change(again, store.OWNER, {"set": {"dimension": key, "choice": value}}, time.time())
        view = change("pace", "more")
        assert {r["dimension"]: r["choice"] for r in view["dimensions"]}["pace"] == "more"
        assert say(again, "Hello")["pace"] > 1
        change("pace", "natural")
        natural = say(again, "Hello")
        assert natural["pace"] == 1 and natural["motion"] < .5
        cli.change(again, store.OWNER, {"reset": True}, time.time())
        assert say(again, "Hello")["motion"] >= .5


def test_correction_and_provenance(db, model):
    say(db, "Speak faster.")
    say(db, "Speak more slowly.")
    rows = cli.view(db, store.OWNER, time.time())["learned"]
    assert len(rows) == 1 and "more slowly" in rows[0]["why"]
    cli.change(db, store.OWNER, {"withdraw": rows[0]["id"]}, time.time())
    assert say(db, "Hello")["pace"] == 1
    assert say(db, "Speak faster just this time.")["pace"] > 1
    assert say(db, "Hello")["pace"] == 1
    assert say(db, "That reaction was too much.")["motion"] < .5


def test_work_scope(db, model):
    say(db, "Be calmer when we’re working.")
    assert say(db, "Hello")["motion"] >= .5
    assert say(db, "How do I sort a list in Python?")["motion"] < .5


@pytest.mark.parametrize("words", ['"Speak more slowly."', 'Jo said: Less animation.', 'If I say speak faster, what happens?',
                                   'Translate: Speak more slowly.', '> Less animation.', 'I finally finished my painting?'])
def test_no_instruction_or_celebration_by_accident(words):
    assert not cues.directives(words, after_reply=True)


def test_stream_motion_and_cancelled_audio():
    import subprocess
    from pathlib import Path
    subprocess.run(["node", str(Path(__file__).parents[1] / "js" / "delivery_check.mjs")], check=True, timeout=30)


@pytest.mark.parametrize(("reply", "expected"), [
    ("I can't confirm the exact day.", "uncertain"), ("I disagree with that conclusion.", "disagree"),
    ("The next train leaves at noon.", "answer"),
])
def test_answer_variations_preserve_qualifications(reply, expected):
    from neuroscifi.dialogue import delivery
    plan = delivery.plan("answer", "casual", reply, {}, {})
    assert plan["intent"] == expected
    assert delivery.speed(1, None) == 1
    assert .5 <= delivery.speed(.5, plan) <= delivery.speed(2, plan) <= 2


def test_a_screened_draft_can_acknowledge_only_the_reported_milestone(db, model):
    model.replies = ["How does it look?"]
    out = turn.answer(db, "I finally finished my painting!", time.time())
    assert "painting" in out["said"].lower() and out["delivery"]["intent"] == "celebrate"
    assert say(db, "I just passed my deadline.")["intent"] != "celebrate"
    assert say(db, "I just finished my painting but it was ruined.")["intent"] != "celebrate"


def test_voice_does_not_drop_a_trailing_qualification(db, model):
    model.replies = ["Here is one idea. " * 30 + "I cannot confirm that date."]
    reply = handle(db, "Hello")
    assert "I cannot confirm that date." in " ".join(reply.speech)
