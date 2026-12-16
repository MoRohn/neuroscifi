"""`nsf talk` on a scratch individual with a stand-in model (tests/dialogue/test_core.py Model): one exchange, a
conversation line by line, a question for research queued, the switches, what was learned and the choices, start over
and forget; refusals on stderr with exit 2; with no answer model, one plain sentence on how to set one up.
(Named test_talk_cli.py: tests/webcortex/test_cli.py already holds the basename test_cli.py.)"""
import json
from pathlib import Path
import sys

import pytest

from neuroscifi import cli
from neuroscifi.dialogue import cli as talk_cli, store as dstore, turn
from neuroscifi.instance import store
from neuroscifi.webcortex import state

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_core import NOW, TALK, Model  # noqa: E402


@pytest.fixture
def path(tmp_path):
    where = tmp_path / "individual.sqlite"
    store.create(where, NOW).close()
    return where


@pytest.fixture
def model(monkeypatch):
    m = Model("Evening.", read=TALK)
    monkeypatch.setattr(turn, "_gateway", lambda db: m)
    monkeypatch.setattr(turn, "available", lambda db, person=dstore.OWNER: talk_cli.config.get(db, person)["talk"])
    return m


def nsf(capsys, path, *args):
    code = cli.main(["talk", *args, "--db", str(path)])
    out, err = capsys.readouterr()
    return code, out, err


def test_talk_is_registered_with_the_other_commands():
    assert "neuroscifi.dialogue.cli" in cli.COMMAND_MODULES


def test_one_exchange_says_the_reply_and_its_label(capsys, path, model):
    code, out, err = nsf(capsys, path, "good", "evening")
    assert code == 0 and err == "" and out == "Evening.\n(Conversation; nothing was looked up)\n"


def test_without_an_answer_model_one_plain_sentence(capsys, path):
    code, out, err = nsf(capsys, path, "good evening")
    assert code == 0 and out == talk_cli.NO_MODEL + "\n"
    assert out == "No answer model is set up, so your Neuro agent cannot talk yet: run `nsf setup --with model` to " \
                  "add the local model.\n"


@pytest.fixture
def researcher(model):
    model.reading = {"r": "research"}                   # the model reads a question about the world
    return model


def test_a_question_for_research_is_queued_and_said_so(capsys, path, researcher):
    db = store.open_existing(path)
    state.set_config(db, {"enabled": True}, NOW)
    db.close()
    code, out, _ = nsf(capsys, path, "What is the capital of Malta?")
    assert code == 0 and out == talk_cli.RESEARCH + "\n"
    db = store.open_existing(path)
    assert [r[0] for r in db.execute("SELECT objective FROM web_tasks")] == ["What is the capital of Malta?"]
    db.close()


def test_a_question_for_research_with_web_access_off_says_why(capsys, path, researcher):
    code, out, _ = nsf(capsys, path, "What is the capital of Malta?")
    assert code == 0 and out.startswith(talk_cli.RESEARCH_REFUSED)


def test_a_conversation_line_by_line(capsys, path, model, monkeypatch):
    said = iter(["good evening", "thanks", ""])
    monkeypatch.setattr("builtins.input", lambda prompt: next(said))
    code, out, _ = nsf(capsys, path)
    assert code == 0 and out.count("Evening.") == 2
    db = store.open_existing(path)
    assert [t["said"] for t in dstore.turns(db, dstore.OWNER)] == ["good evening", "thanks"]
    db.close()


def test_switches_choices_learned_reset_and_forget(capsys, path, model):
    assert nsf(capsys, path, "--off")[1].startswith("Talking: off.")
    assert nsf(capsys, path, "good evening")[1] == talk_cli.OFF + "\n"
    assert nsf(capsys, path, "--on")[1].startswith("Talking: on. Learning how you like to be talked to: on.")
    assert "Learning how you like to be talked to: off." in nsf(capsys, path, "--learning", "off")[1]
    code, out, _ = nsf(capsys, path, "--set", "length", "less")
    assert code == 0 and "Why: you chose it. Certain." in out and "Your choices: Length: less." in out
    code, out, _ = nsf(capsys, path, "--learned", "--json")
    view = json.loads(out)
    assert [i["why"] for i in view["learned"]] == ["you chose it"] and view["owner"] is True
    nsf(capsys, path, "--learning", "on")
    nsf(capsys, path, "good evening")
    assert json.loads(nsf(capsys, path, "--learned", "--json")[1])["conversations"] == 1
    assert "Nothing learned yet." in nsf(capsys, path, "--reset")[1]
    assert json.loads(nsf(capsys, path, "--forget", "--json")[1])["conversations"] == 0


def test_reflect_looks_over_the_conversations(capsys, path, model):
    code, out, _ = nsf(capsys, path, "--reflect")
    assert code == 0 and out.startswith("Looked over the conversations: 0 habit(s) adopted")


@pytest.mark.parametrize("args", [("--set", "volume", "less"), ("--set", "length", "loud")])
def test_refusals_are_one_sentence_on_stderr(capsys, path, args):
    code, out, err = nsf(capsys, path, *args)
    assert code == 2 and out == "" and err.startswith("nsf talk: ") and err.count("\n") == 1


def test_a_missing_individual_is_refused(capsys, tmp_path):
    code, out, err = nsf(capsys, tmp_path / "nothing.sqlite", "--learned")
    assert code == 2 and out == "" and err.startswith("nsf talk: ")
