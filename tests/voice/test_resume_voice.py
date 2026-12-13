"""V1 K13 (spec 5.5; brief 2 "prove continuity after ... an interrupted voice turn"): a spoken research turn is cut off
(its process ends before the answer; the research stopped part-way), and in a new process and a new conversation the
owner's "pick up where we stopped" resolves, through k2's resolver, to that task: the same task every time, no new
task, nothing of the other project. The microphone and speakers are test doubles (FakeEngines).

Before this lane the voice grammar took "Pick up where we stopped" and a "for project X:" prefix for chatter (they
never reached the resolver), and "continue the research" in a new conversation took the newest task of any project."""
from contextlib import closing
import time

from neuroscifi.instance import store
from neuroscifi.voice import bridge as vbridge, state as vstate
from neuroscifi.voice.hub import VoiceHub
from neuroscifi.webcortex import orchestrator, projects

from .conftest import OWNER, FakeEngines, wait_for


def new_hub(instance):
    FakeEngines.instance = None
    vstate.reset()
    hub = VoiceHub(instance, engines_factory=FakeEngines)
    hub.fake = FakeEngines({})
    return hub


def say(hub, sid, text):
    """The reply to one typed turn."""
    seen = len(hub.events(sid, OWNER, 0, wait=0.1)["events"])
    hub.text(sid, OWNER, text)
    return wait_for(lambda: [e for e in hub.events(sid, OWNER, 0, wait=0.1)["events"][seen:]
                             if e["type"] == "reply"])[0]["reply"]


def rows(instance):
    with closing(store.connect(instance)) as db:
        return db.execute("SELECT count(*) FROM web_tasks").fetchone()[0]


def close(hub):
    for s in list(hub.sessions.values()):
        hub._end(s, "test")
    hub.close()
    vstate.reset()


def test_an_interrupted_voice_turn_resumes_the_same_task_without_a_duplicate_or_a_leak(instance):
    first = new_hub(instance)
    sid = first.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
    atlas = say(first, sid, "for project Atlas: Research the Zephyr compiler release")["task_id"]
    other = say(first, sid, "for project Atlas2: Research the Heron compiler release")["task_id"]
    assert atlas and other and atlas != other
    close(first)                                       # the turn is cut off: the process ends before any answer
    with closing(store.connect(instance)) as db, db:   # the research stopped part-way; the other one finished
        db.execute("UPDATE web_tasks SET status='partial', finished_at=? WHERE id=?", (time.time(), atlas))
        db.execute("UPDATE web_tasks SET status='completed', finished_at=? WHERE id=?", (time.time(), other))
    count = rows(instance)
    second = new_hub(instance)
    try:
        again = second.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
        control = say(second, again, "for project Atlas2: Pick up where we stopped")
        assert control["task_id"] == other                                       # the other project: its own
        replies = [say(second, again, "for project Atlas: Pick up where we stopped"),
                   say(second, again, "Where were we?"),                         # the project stays named
                   say(second, again, "for project Atlas: let's continue")]
        assert [r["task_id"] for r in replies] == [atlas] * 3
        assert all(r["intent"] == "continue_research" for r in replies)
        assert all("Heron" not in r["text"] for r in replies)
        assert rows(instance) == count                                           # no task was added
        fresh = second.start(OWNER, "console:dev5678", "Console", "text_only")["session"]
        spoken = say(second, fresh, "continue the research")                     # a command: it continues it
        with closing(store.connect(instance)) as db:
            assert db.execute("SELECT parent_id FROM web_tasks WHERE id=?", (spoken["task_id"],)).fetchone()[0] \
                == atlas
    finally:
        close(second)


def test_continue_in_a_new_conversation_stays_in_the_active_project(instance):
    """`_last_task` without a conversation: the newest task of the surface's active project, not of any project;
    with no project active, the newest of all, as before (control)."""
    with closing(store.connect(instance)) as db:
        atlas = orchestrator.submit(db, "for project Atlas: Zephyr compiler release notes", time.time(),
                                    origin="voice", surface="voice")["id"]
        heron = orchestrator.submit(db, "for project Atlas2: Heron compiler release notes", time.time() + 1,
                                    origin="voice", surface="voice")["id"]
        with store.write(db):
            db.execute("UPDATE web_tasks SET status='partial' WHERE id IN (?, ?)", (atlas, heron))
            projects.remember(db, "voice", time.time(), project="atlas")
        bridge = vbridge.Bridge(time.time)
        assert bridge._last_task(db, {}, OWNER)["id"] == atlas
        with store.write(db):
            projects.remember(db, "voice", time.time(), project=None)
        assert bridge._last_task(db, {}, OWNER)["id"] == heron
