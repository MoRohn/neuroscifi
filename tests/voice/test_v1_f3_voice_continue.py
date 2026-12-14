"""v1 fix lane F3 (architecture review): what voice's "continue" may do, which task it means, and which project a spoken
request on the console belongs to.

1. "Continue" never sends an action back: a finished action's objective went through the research ask again, an
   action task is never joined to another (orchestrator.submit), so with a grant open to voice the action ran a second
   time while voice said "I'm researching that now". Whatever the action's status, voice now says that it was an
   action and nothing is done again.
6. One resolver: with no task in the conversation, "continue" picks the task as "pick up where we stopped" does
   (resume.choose: unresolved work first, two or more open is one question), not the newest task.
7. The console's own voice session is the console: a spoken request follows the console's active project, so what it
   finds is never standing knowledge recalled in every project. A phone's voice keeps its family's own surface."""
from contextlib import closing
import json
import time
import uuid

import pytest

from neuroscifi.instance import store
from neuroscifi.nervous import grants
from neuroscifi.voice import bridge as vbridge
from neuroscifi.webcortex import orchestrator, projects

from .conftest import OWNER, pocket_principal


@pytest.fixture
def db(instance):
    with closing(store.connect(instance)) as conn:
        yield conn


def handle(db, text, principal=OWNER, ctx=None):
    return vbridge.Bridge(time.time).handle(db, principal, ctx or {}, text, None)


def tasks(db, mode=None):
    return db.execute("SELECT count(*) FROM web_tasks" + (" WHERE mode=?" if mode else ""),
                      (mode,) if mode else ()).fetchone()[0]


def task_row(db, objective, *, mode="quick_lookup", status="completed", at=None, origin="voice"):
    at = time.time() if at is None else at
    tid = str(uuid.uuid4())
    budget = {"max_steps": 30, "max_seconds": 300, "max_tokens": 24000, "max_rounds": 16, "max_replans": 1} \
        if mode == "act" else {"max_queries": 4, "max_pages": 8}
    with store.write(db):
        db.execute("INSERT INTO web_tasks(id, objective, mode, status, origin, budget, usage, checkpoint, created_at, "
                   "updated_at, finished_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (tid, objective, mode, status, origin, json.dumps(budget), "{}",
                    json.dumps({"ceiling": "persistent", "ceiling_reason": "cue"}) if mode == "act" else None,
                    at, at, None if status in ("queued", "acting") else at))
    return tid


@pytest.fixture
def granted(db, tmp_path):
    """A folder the owner allowed, open to every origin a grant may name (voice among them: the default)."""
    folder = tmp_path / "ledger"
    folder.mkdir()
    (folder / "notes.txt").write_text("hello")
    grants.grant(db, {"environment": "files", "scope_kind": "path_prefix", "scope_value": str(folder),
                      "risk_max": "persistent"}, time.time(), by="owner_cli")
    return folder


@pytest.mark.parametrize("status", ["completed", "acting", "failed"])
@pytest.mark.parametrize("words", ["continue the previous investigation", "keep researching that"])
def test_f3_voice_continue_never_repeats_or_continues_an_action(db, granted, status, words):
    action = task_row(db, "Rename notes.txt in ledger to ideas.txt", mode="act", status=status)
    before = tasks(db)
    for ctx in ({"last_task_id": action}, {}):           # the conversation's own task, and the one the resolver finds
        said = handle(db, words, ctx=ctx)
        assert said.follow is None and said.task_id in (None, action)
        assert "researching that now" not in said.text.lower() and "action" in said.text
        assert not said.actions or all(a.get("last_task_id") in (None, action) for a in said.actions)
    assert tasks(db) == before and tasks(db, "act") == 1                    # nothing queued, the action not again


def test_f3_control_a_new_spoken_action_request_still_starts_within_the_grants(db, granted):
    """The owner's decision of 2026-12-14: a request spoken to the console's own voice can start an action within the
    grants (their origins include voice by default); only "continue" never repeats one."""
    said = handle(db, "Can you rename notes.txt in ledger to ideas.txt?")
    assert said.task_id and orchestrator.get(db, said.task_id)["mode"] == "act"


def test_f3_voice_continue_resolves_like_pick_up_where_we_stopped(db):
    now = time.time()
    first = task_row(db, "Research the Zephyr compiler release", status="partial", at=now - 300)
    second = task_row(db, "Research the Heron compiler release", status="failed", at=now - 200)
    task_row(db, "Research the Osprey compiler release", status="completed", at=now - 100)   # newest, finished
    before = tasks(db)
    asked = handle(db, "continue the previous investigation")
    assert asked.intent == "clarify" and "Which one do you mean?" in asked.text      # two open: one question
    assert "Zephyr" in asked.text and "Heron" in asked.text and tasks(db) == before   # nothing continued
    with store.write(db):
        db.execute("UPDATE web_tasks SET status='completed' WHERE id=?", (second,))
    spoken = handle(db, "Pick up where we stopped")                        # the same resolver, the same task
    assert spoken.task_id == first
    went_on = handle(db, "continue the previous investigation")           # one open: that one, not the newest
    assert went_on.intent == "continue_research"
    assert orchestrator.get(db, went_on.task_id)["parent_id"] == first


def test_f3_control_continue_in_a_conversation_keeps_its_own_task(db):
    now = time.time()
    task_row(db, "Research the Zephyr compiler release", status="partial", at=now - 300)
    mine = task_row(db, "Research the Heron compiler release", status="cancelled", at=now - 200)
    task_row(db, "Research the Osprey compiler release", status="failed", at=now - 100)
    went_on = handle(db, "continue the previous investigation", ctx={"last_task_id": mine})
    assert went_on.intent == "continue_research" and orchestrator.get(db, went_on.task_id)["parent_id"] == mine


def test_f3_a_spoken_request_on_the_console_follows_the_consoles_project(db):
    orchestrator.submit(db, "for project Atlas: What is the latest Kestrel release?", time.time(), surface="console")
    said = handle(db, "When was the Zephyr compiler 4.2 released?")
    assert said.task_id and projects.of(db, "task", said.task_id) == "atlas"
    named = handle(db, "for project Borealis: When was the Heron compiler 2 released?")     # named by voice
    assert projects.of(db, "task", named.task_id) == "borealis"
    assert projects.surface(db, "console")["project"] == "borealis"          # one surface: the console's line too
    orchestrator.submit(db, "no project", time.time(), surface="console")
    plain = handle(db, "When was the Osprey compiler 3 released?")           # control: no project active
    assert plain.task_id and projects.of(db, "task", plain.task_id) is None


def test_f3_control_a_phones_voice_keeps_its_familys_own_surface(db):
    orchestrator.submit(db, "for project Atlas: What is the latest Kestrel release?", time.time(), surface="console")
    phone = pocket_principal(family="fam-A")
    phone.admit = None
    said = vbridge.Bridge(time.time).handle(db, phone, {}, "When was the Zephyr compiler 4.2 released?", None)
    assert said.task_id and projects.of(db, "task", said.task_id) is None
