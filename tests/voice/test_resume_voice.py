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
    """The reply to one typed turn: the reply whose segment answers this turn's utterance, not any reply after it. A
    restarted hub also delivers the answer of a research the session followed (hub._follow, R8) as a reply of its own;
    on a slower machine it lands while a turn waits, and the first reply after the turn was that one (red ci
    49319423785: the Atlas turn read the Atlas2 delivery)."""
    seen = len(hub.events(sid, OWNER, 0, wait=0.1)["events"])
    hub.text(sid, OWNER, text)
    turn = wait_for(lambda: [e for e in hub.events(sid, OWNER, 0, wait=0.1)["events"][seen:]
                             if e["type"] == "transcript" and (e["segment"] or {}).get("speaker") == "user"])[0]
    utterance = turn["segment"]["utterance"]
    return wait_for(lambda: [e for e in hub.events(sid, OWNER, 0, wait=0.1)["events"][seen:]
                             if e["type"] == "reply"
                             and ((e.get("segment") or {}).get("detail") or {}).get("responding_to") == utterance]
                    )[0]["reply"]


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
    with no project active, the newest of all, as before (control). The console's voice session is the console's
    surface (v1 F3)."""
    with closing(store.connect(instance)) as db:
        atlas = orchestrator.submit(db, "for project Atlas: Zephyr compiler release notes", time.time(),
                                    origin="voice", surface=projects.surface_of("voice"))["id"]
        heron = orchestrator.submit(db, "for project Atlas2: Heron compiler release notes", time.time() + 1,
                                    origin="voice", surface=projects.surface_of("voice"))["id"]
        with store.write(db):
            db.execute("UPDATE web_tasks SET status='partial' WHERE id IN (?, ?)", (atlas, heron))
            projects.remember(db, projects.surface_of("voice"), time.time(), project="atlas")
        bridge = vbridge.Bridge(time.time)
        assert bridge._last_task(db, {}, OWNER)["id"] == atlas
        with store.write(db):
            projects.remember(db, projects.surface_of("voice"), time.time(), project=None)
        assert bridge._last_task(db, {}, OWNER)["id"] == heron


# ---- lane f2 (code review of the v1 candidate): voice says what changed, in plain words -----------------------------

HELD = "The Atlas report deadline is 14 March 2027."
MOVED = "The Atlas report deadline is 2 February 2027."


def _changed_since(db, now):
    """A finished research of project atlas whose answer used the owner's deadline, and a monitor's source read after
    it that states another deadline: (task id, what_changed answer through the resolver)."""
    from neuroscifi.webcortex import claims, knowledge, premises, resume, state, text
    held = knowledge.assert_fact(db, HELD, now - 5000, project="atlas")["id"]
    task = orchestrator.submit(db, "for project Atlas: When is the Atlas report deadline?", now - 4000,
                               origin="voice", surface="voice")["id"]
    mon = orchestrator.submit(db, "Atlas news", now - 1500, origin="monitor:1")["id"]
    url = "https://wire.example/atlas/1"
    with store.write(db):
        report = {"summary": "The Atlas report deadline is 14 March 2027.", "memory": {"knowledge_ids": [held]}}
        db.execute("UPDATE web_tasks SET status='completed', finished_at=?, result=? WHERE id=?",
                   (now - 3000, state.dumps(report), task))
        premises.record_task(db, task, report)
        sid = db.execute("INSERT INTO web_sources(task_id,url,canonical_url,domain,kind,published_at,retrieved_at,"
                         "retrieval_mode,content_sha256,created_at) VALUES(?,?,?,'wire.example','page',?,?,'live',?,?)",
                         (mon, url, url, now - 1400, now - 1340, "b" * 64, now - 1400)).lastrowid
        db.execute("INSERT INTO web_claims(id,task_id,source_id,text,key,kind,polarity,claim_values,source_url,domain,"
                   "retrieved_at,sentence_index,created_at) VALUES(?,?,?,?,?,'statement',1,?,?,'wire.example',?,0,?)",
                   ("d" * 24, mon, sid, MOVED, claims.claim_key(MOVED), state.dumps(text.values(MOVED)), url,
                    now - 1340, now - 1400))
    return task, resume.answer(db, "what_changed", now)


def test_voice_says_the_what_changed_sentence_and_names_what_is_not_settled(instance):
    with closing(store.connect(instance)) as db:
        task, answer = _changed_since(db, time.time())
    assert answer["kind"] == "what_changed" and answer["task_id"] == task
    wc = answer["what_changed"]
    reply = vbridge._resumed(answer)
    spoken = " ".join(reply.speech)
    assert wc["sentence"] in spoken and wc["sentence"] in reply.text           # the server's own sentence, said
    assert MOVED in spoken and HELD in spoken                                  # before and now
    assert "Not settled yet: decisive fact, source." in spoken                 # found by a source, nobody accepted it
    assert "1 item is still open." in spoken
    assert reply.task_id == task and reply.intent == "continue_research"
    hub = new_hub(instance)                                       # spoken: the same sentence, through the resolver
    try:
        sid = hub.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
        heard = say(hub, sid, "What changed since we last looked?")
        assert heard["task_id"] == task and MOVED in heard["text"] and "Not settled yet: decisive fact, source." \
            in heard["text"]
    finally:
        close(hub)


def test_voice_says_a_task_s_state_in_plain_words(instance):
    """"We were on: ... (partial)." read the raw status; control: the same card's goal and step are still said."""
    from neuroscifi.webcortex import resume
    with closing(store.connect(instance)) as db:
        task = orchestrator.submit(db, "for project Atlas: Research the Zephyr compiler release", time.time(),
                                   origin="voice", surface="voice")["id"]
        said = {}
        for status in ("partial", "completed", "failed", "queued"):
            with store.write(db):
                db.execute("UPDATE web_tasks SET status=?, finished_at=? WHERE id=?",
                           (status, None if status == "queued" else time.time(), task))
            said[status] = vbridge._resumed(resume.answer(db, "resume", time.time()))
    for status, reply in said.items():
        if status != "failed":                                     # "failed" is a plain word as it is
            assert f"({status})" not in reply.text and f"({status})" not in " ".join(reply.speech)
        assert reply.text.startswith("We were on: Research the Zephyr compiler release (") and reply.task_id == task
    assert "(finished with a partial result)" in said["partial"].text and "(finished)" in said["completed"].text
    assert "(waiting to start)" in said["queued"].text and "(failed)" in said["failed"].text
