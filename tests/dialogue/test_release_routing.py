# ruff: noqa: F811 - pytest fixtures imported from test_surfaces
"""An open voice question and the console ask box must request the same evidence.

The stand-in model always favours conversation. No worker is started. Inspect the
actual task independently of the acknowledgement. The live counterpart is
tests/e2e/test_voice_e2e.py::test_voice_research_question_real_asr_llm_tts_latency.
"""
import time

import pytest

from neuroscifi.dialogue import cues, route
from neuroscifi.webcortex import state
from test_surfaces import console, db, handle, instance, model, owner_db, tasks  # noqa: F401 - fixtures

ORIGINAL = "When was the Python programming language first released?"
RELEASES = (
    ORIGINAL,
    "When was Python first released",  # punctuation is optional in speech recognition
    "When was Rust first released?",
    "When was the Linux kernel released?",
    "When did JavaScript first come out?",
    "When was Python 3.12 released?",  # existing versioned case
)


def assert_queued(conn, task_id, question):
    assert task_id
    assert conn.execute("SELECT id, objective, status FROM web_tasks").fetchall() == [(task_id, question, "queued")]
    assert conn.execute("SELECT count(*) FROM dialogue_turns").fetchone() == (0,)


@pytest.mark.parametrize("question", RELEASES)
def test_public_release_date_on_voice(db, model, question):
    reply = handle(db, question)
    assert reply.intent == "research" and reply.follow == reply.task_id
    assert_queued(db, reply.task_id, question)


@pytest.mark.parametrize("question", RELEASES)
def test_public_release_date_on_console(console, model, question):
    out = console.ok("POST", "/api/web/tasks", {"objective": question})
    assert out.get("status") == "queued"
    with owner_db(console) as conn:
        assert_queued(conn, out["id"], question)


def test_disabled_research_is_disclosed_instead_of_answering_from_memory(db, model):
    state.set_config(db, {"enabled": False}, time.time())
    reply = handle(db, ORIGINAL)
    assert reply.intent == "refused" and "not available" in reply.text
    assert reply.task_id is None and tasks(db) == 0


@pytest.mark.parametrize("words", [
    "How do I sort a list in Python?",
    "Fix this Python function: explain when the lock was first released.",
    "When was the Python lock released?",
    "When was my Python project first released?",
    "When did our Rust tool first come out?",
    "I prefer short replies when we talk about Python.",
    "> When was the Python programming language first released?",
    'My colleague asked: "When was JavaScript released?"',
])
def test_programming_and_personal_turns_stay_local(db, model, words):
    reading = route.reflex(cues.read(words), in_talk=False)
    assert reading is None or reading.to == "talk"
    reply = handle(db, words)
    assert reply.intent == "talk" and reply.task_id is None
    assert tasks(db) == 0
