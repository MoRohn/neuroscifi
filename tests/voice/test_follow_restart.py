"""R8 (ADR-053): the follow-up of a spoken research question survives a restart. The voice session keeps which task
it awaits; when its process ends before the answer (the hub closes, its follower stops), the principal's next session
in a new process picks the follow up again and the answer is delivered there, once. With the owner's resume_follow
off it is not. The microphone and speakers are test doubles here (FakeEngines): real-device validation is open."""
from contextlib import closing
import logging
import threading
import time

import pytest

from neuroscifi.instance import store
from neuroscifi.voice import config as vconfig, state as vstate, transcripts as tx
from neuroscifi.voice.hub import VoiceHub
from neuroscifi.webcortex import orchestrator

from .conftest import OWNER, FakeEngines, wait_for


def new_hub(instance):
    FakeEngines.instance = None
    vstate.reset()
    hub = VoiceHub(instance, engines_factory=FakeEngines)
    hub.fake = FakeEngines({})
    return hub


def events(hub, sid, kind=None):
    out = hub.events(sid, OWNER, 0, wait=0.1)["events"]
    return [e for e in out if kind is None or e["type"] == kind]


def ask(hub, monkeypatch):
    from neuroscifi.voice import hub as vhub
    monkeypatch.setattr(vhub, "FOLLOW_POLL", 0.05)
    sid = hub.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
    hub.text(sid, OWNER, "Research the Zephyr compiler release")
    ack = wait_for(lambda: [e for e in events(hub, sid, "reply") if e["reply"]["intent"] == "research"])[0]
    return sid, ack["reply"]["task_id"]


def test_the_answer_reaches_the_next_session_after_a_restart(instance, monkeypatch):
    first = new_hub(instance)
    sid, task_id = ask(first, monkeypatch)
    with closing(store.connect(instance)) as db:
        assert tx.session(db, sid)["context"]["follow_task_id"] == task_id
    first.close()                                       # the process ends; its follower stops looking
    with closing(store.connect(instance)) as db:
        tx.end_orphans(db, "console:", time.time())     # what the restarted console does at start
        orchestrator.cancel(db, task_id, time.time())    # the research finishes while nobody follows it
    second = new_hub(instance)
    try:
        again = second.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
        done = wait_for(lambda: [e for e in events(second, again, "reply")
                                 if e["reply"]["intent"] == "research_result"], timeout=10)
        assert len(done) == 1 and done[0]["reply"]["task_id"] == task_id and "cancelled" in done[0]["reply"]["text"]
        assert any("before the restart" in e.get("text", "") for e in events(second, again, "notice"))
        wait_for(lambda: not first._following)
        assert [s for s, _ in answers(instance, task_id)] == [again]      # never into the closed hub's conversation
        with closing(store.connect(instance)) as db:
            assert tx.session(db, again)["context"].get("follow_task_id") is None     # delivered: not again
        third = second.start(OWNER, "console:dev5678", "Console", "text_only")["session"]
        time.sleep(0.3)
        assert not [e for e in events(second, third, "reply") if e["reply"]["intent"] == "research_result"]
    finally:
        for s in list(second.sessions.values()):
            second._end(s, "test")
        second.close()
        vstate.reset()


def test_the_follow_is_kept_before_the_acknowledgement_is_shown(instance, monkeypatch):
    """Wave 2 lane X: the acknowledgement ("I'll tell you what I find") used to be shown before the follow was
    written to the session, so a process that ended right after it lost the follow; under load the test above read
    the context in that gap (KeyError 'follow_task_id', lane L's full-suite run). The write is made slow here (0.3 s,
    deterministic): when the acknowledgement is visible, the follow is already stored."""
    real = tx.update_session

    def slow(db, sid, now, **kw):
        if (kw.get("context") or {}).get("follow_task_id"):
            time.sleep(0.3)
        return real(db, sid, now, **kw)
    monkeypatch.setattr(tx, "update_session", slow)
    hub = new_hub(instance)
    try:
        sid, task_id = ask(hub, monkeypatch)
        with closing(store.connect(instance)) as db:
            assert tx.session(db, sid)["context"].get("follow_task_id") == task_id
    finally:
        for s in list(hub.sessions.values()):
            hub._end(s, "test")
        hub.close()
        vstate.reset()


def test_the_owner_can_switch_it_off(instance, monkeypatch):
    with closing(store.connect(instance)) as db:
        vconfig.update(db, {"resume_follow": False})
    first = new_hub(instance)
    sid, task_id = ask(first, monkeypatch)
    first.close()
    with closing(store.connect(instance)) as db:
        orchestrator.cancel(db, task_id, time.time())
    second = new_hub(instance)
    try:
        again = second.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
        time.sleep(0.4)
        assert not [e for e in events(second, again, "reply") if e["reply"]["intent"] == "research_result"]
        with closing(store.connect(instance)) as db:
            assert "follow_task_id" not in tx.session(db, again)["context"]
        # the first hub's follower, closed before the task finished, delivers nothing either (it used to, when its
        # pause ran out just before the close: see test_a_follower_caught_by_the_close_leaves_the_answer_alone)
        wait_for(lambda: not first._following)
        assert not answers(instance, task_id)
        assert not [e for e in events(first, sid, "reply") if e["reply"]["intent"] == "research_result"]
    finally:
        for s in list(second.sessions.values()):
            second._end(s, "test")
        second.close()
        vstate.reset()


def answers(instance, task_id):
    """The research answers written to any transcript: (session id, text)."""
    with closing(store.connect(instance)) as db:
        return db.execute("SELECT session_id, text FROM voice_segments WHERE task_id=? AND speaker='neuroscifi' AND "
                          "text LIKE '%cancelled%'", (task_id,)).fetchall()


def awaiting(instance, task_id):
    with closing(store.connect(instance)) as db:
        return db.execute("SELECT count(*) FROM voice_sessions WHERE json_extract(context,'$.follow_task_id')=?",
                          (task_id,)).fetchone()[0]


def test_a_session_that_merely_ended_is_not_followed_twice(hub, instance, monkeypatch):
    """Without a restart the hub's own follower still delivers; the next session must not start a second one. The
    answer goes to the person's session that is open when it is ready (review1 A9: it used to go to the ended one,
    and stayed awaited in the open one, which a later session then replayed "before the restart")."""
    sid, task_id = ask(hub, monkeypatch)
    hub.stop(sid, OWNER)
    again = hub.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
    assert not [e for e in events(hub, again, "notice") if "Picking up" in e.get("text", "")]
    with closing(store.connect(instance)) as db:
        orchestrator.cancel(db, task_id, time.time())
    wait_for(lambda: answers(instance, task_id))
    time.sleep(0.3)
    assert [s for s, _ in answers(instance, task_id)] == [again]                 # once, to the open session
    assert len([e for e in events(hub, again, "reply") if e["reply"]["intent"] == "research_result"]) == 1
    assert awaiting(instance, task_id) == 0                                      # off every session of the person
    later = hub.start(OWNER, "console:dev5678", "Console", "text_only")["session"]
    time.sleep(0.3)
    assert not [e for e in events(hub, later, "reply") if e["reply"]["intent"] == "research_result"]
    assert not [e for e in events(hub, later, "notice") if "Picking up" in e.get("text", "")]


def test_two_processes_following_one_task_deliver_it_once(instance, monkeypatch):
    """review1 A10: a second hub (another server process: the hub that asked is still open) picks the follow up for
    the person's new session; the delivery is claimed in the database, so the answer is given once. Neither says
    "before the restart": there was none."""
    first = new_hub(instance)
    sid, task_id = ask(first, monkeypatch)
    second = new_hub(instance)
    try:
        other = second.start(OWNER, "console:dev5678", "Console", "text_only")["session"]
        notices = [e.get("text", "") for e in events(second, other, "notice")]
        assert any("asked about earlier" in t for t in notices) and not any("restart" in t for t in notices)
        with closing(store.connect(instance)) as db:
            orchestrator.cancel(db, task_id, time.time())
        wait_for(lambda: answers(instance, task_id))
        time.sleep(0.5)
        assert len(answers(instance, task_id)) == 1
        assert awaiting(instance, task_id) == 0
    finally:
        for h in (first, second):
            for s in list(h.sessions.values()):
                h._end(s, "test")
            h.close()
        vstate.reset()


def test_an_answer_is_not_lost_when_the_person_is_live_on_a_process_that_does_not_follow_it(instance, monkeypatch):
    """review1b R3: the person is live in session B of another process (started before the question, so it never
    picked the follow up); they asked in session A of this process, and A ended. When the task finishes, A's follower
    used to return because the person is active elsewhere: nobody delivered, and the task stayed awaited on A. Now,
    once no other follower claimed it within ELSEWHERE_GRACE, the answer goes into A's transcript, once."""
    from neuroscifi.voice import hub as vhub
    monkeypatch.setattr(vhub, "ELSEWHERE_GRACE", 0.2)
    second = new_hub(instance)
    first = new_hub(instance)
    try:
        other = second.start(OWNER, "console:dev5678", "Console", "text_only")["session"]
        sid, task_id = ask(first, monkeypatch)
        first.stop(sid, OWNER)
        with closing(store.connect(instance)) as db:
            orchestrator.cancel(db, task_id, time.time())
        wait_for(lambda: answers(instance, task_id), timeout=10)
        time.sleep(0.5)
        assert [s for s, _ in answers(instance, task_id)] == [sid]                # once, to the asking transcript
        assert awaiting(instance, task_id) == 0
        assert not [e for e in events(second, other, "reply") if e["reply"]["intent"] == "research_result"]
    finally:
        for h in (first, second):
            for s in list(h.sessions.values()):
                h._end(s, "test")
            h.close()
        vstate.reset()


def test_a_follower_that_gives_up_leaves_nothing_to_replay(hub, instance, monkeypatch):
    """review1 S9: after FOLLOW_MAX the follower stops; the task is taken off the sessions, so its answer is not
    spoken at the person's next session, possibly days later."""
    from neuroscifi.voice import hub as vhub
    monkeypatch.setattr(vhub, "FOLLOW_MAX", 0.3)
    sid, task_id = ask(hub, monkeypatch)
    wait_for(lambda: awaiting(instance, task_id) == 0, timeout=10)
    with closing(store.connect(instance)) as db:
        orchestrator.cancel(db, task_id, time.time())
    hub.stop(sid, OWNER)
    again = hub.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
    time.sleep(0.4)
    assert not answers(instance, task_id)
    assert not [e for e in events(hub, again, "notice") if "Picking up" in e.get("text", "")]


def test_a_task_that_finished_before_the_previous_session_ended_is_not_replayed(hub, instance, monkeypatch):
    """review1 S9: the hub that followed it is still open, so it had its chance: a stale mark (a follower that
    stopped without clearing it) does not make the next session speak an old answer; nor does an answer that
    finished more than RESUME_MAX_AGE ago, even after a restart."""
    from neuroscifi.voice import hub as vhub
    monkeypatch.setattr(vhub, "FOLLOW_POLL", 0.05)
    with closing(store.connect(instance)) as db:
        task = orchestrator.submit(db, "Research the Zephyr compiler release", time.time(), origin="voice")
        orchestrator.cancel(db, task["id"], time.time())
        old = tx.start_session(db, "owner", "console:dev1234", "text_only", time.time())
        tx.update_session(db, old, time.time(), context={"follow_task_id": task["id"], "follow_by": hub.token})
        tx.update_session(db, old, time.time(), status="ended")      # after the task finished
    again = hub.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
    time.sleep(0.4)
    # Wave 2 reconciliation (review2b N1): while its hub lives, a follower may still be asking for the delivery claim,
    # so the mark is left to it (not cleared) for FOLLOW_MAX after the task finished; it is never replayed
    assert not answers(instance, task["id"]) and awaiting(instance, task["id"]) == 2
    assert not [e for e in events(hub, again, "notice") if "Picking up" in e.get("text", "")]
    with closing(store.connect(instance)) as db:
        tx.update_session(db, again, time.time(), status="ended")
    monkeypatch.setattr(vhub, "FOLLOW_MAX", 0.0)              # past FOLLOW_MAX no follower can still be claiming it
    later = hub.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
    time.sleep(0.4)
    assert not answers(instance, task["id"]) and awaiting(instance, task["id"]) == 0
    assert not [e for e in events(hub, later, "notice") if "Picking up" in e.get("text", "")]
    monkeypatch.setattr(vhub, "FOLLOW_MAX", 3 * 3600.0)
    with closing(store.connect(instance)) as db:            # a hub that is gone, but an answer a day old
        tx.update_session(db, later, time.time(), context={"follow_task_id": task["id"], "follow_by": "1:0:gone"})
        tx.update_session(db, later, time.time(), status="ended")
    monkeypatch.setattr(vhub, "RESUME_MAX_AGE", 0.0)
    third = hub.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
    time.sleep(0.4)
    assert not answers(instance, task["id"]) and awaiting(instance, task["id"]) == 0
    assert not [e for e in events(hub, third, "notice") if "Picking up" in e.get("text", "")]


def test_with_resume_follow_off_nothing_is_written(hub, instance, monkeypatch):
    """review1 A15: the follow is not kept in the session at all when the owner switched it off."""
    with closing(store.connect(instance)) as db:
        vconfig.update(db, {"resume_follow": False})
    sid, task_id = ask(hub, monkeypatch)
    time.sleep(0.2)
    with closing(store.connect(instance)) as db:
        assert "follow_task_id" not in tx.session(db, sid)["context"]
        orchestrator.cancel(db, task_id, time.time())
    wait_for(lambda: answers(instance, task_id))                # its own follower still delivers it
    assert [s for s, _ in answers(instance, task_id)] == [sid]


def test_resume_follow_is_an_owner_setting(instance):
    import pytest
    from neuroscifi.instance.errors import ValidationError
    with closing(store.connect(instance)) as db:
        assert vconfig.get(db)["resume_follow"] is True
        with pytest.raises(ValidationError):
            vconfig.update(db, {"resume_follow": "yes"})
        with pytest.raises(ValidationError):
            vconfig.update(db, {"resume_follow": False}, owner=False)


# ---- the restart race (a follower caught by the close) -------------------------------------------------------------
# A follower reads its task, pauses, and reads it again. When its pause ran out just before the hub closed, it used to
# read the task once more after the close and, finding it finished, claim it and deliver the answer into the closed
# hub's conversation: the next session found nothing to pick up, and the answer was never spoken (about 1 run in 100
# of test_the_answer_reaches_the_next_session_after_a_restart under load). The tests below hold the follower at that
# moment, so the race happens every time.

class HeldAfterPause:
    """Stands in for a hub's _closed: the first of its waits that runs out (a follower's pause between two reads of
    its task) holds that follower until `release`, just before it reads the task again."""

    def __init__(self, closed):
        self.closed, self.holding, self.release, self.armed = closed, threading.Event(), threading.Event(), True

    def wait(self, timeout=None):
        out = self.closed.wait(timeout)
        if not out and self.armed:
            self.armed = False
            self.holding.set()
            self.release.wait(10)
        return out

    def set(self):
        self.closed.set()

    def is_set(self):
        return self.closed.is_set()


def held(hub):
    hold = hub._closed = HeldAfterPause(hub._closed)
    assert hold.holding.wait(5)
    return hold


def rows(instance, sid):
    with closing(store.connect(instance)) as db:
        return db.execute("SELECT id, text FROM voice_segments WHERE session_id=? ORDER BY id", (sid,)).fetchall()


def research_results(hub, sid):
    return [e for e in events(hub, sid, "reply") if e["reply"]["intent"] == "research_result"]


def closed_and_cancelled(hub, instance, task_id):
    """The restart: the hub closes; the restarted console ends the sessions it finds open, and the research ends."""
    hub.close()
    with closing(store.connect(instance)) as db:
        tx.end_orphans(db, "console:", time.time())
        orchestrator.cancel(db, task_id, time.time())


@pytest.mark.parametrize("resume_follow", [True, False], ids=["kept", "not-kept"])
def test_a_follower_caught_by_the_close_leaves_the_answer_alone(instance, monkeypatch, resume_follow):
    """kept: the follow is in the session context, so the closed hub's follower would have claimed it (taking it off
    every session) and delivered it. not-kept (the owner's resume_follow off): it would have delivered it with no
    claim. Either way the closed hub now writes nothing; with the follow kept, the next hub picks it up and says it,
    once; without, the answer stays in the research task (the owner chose that nothing is resumed)."""
    if not resume_follow:
        with closing(store.connect(instance)) as db:
            vconfig.update(db, {"resume_follow": False})
    first = new_hub(instance)
    sid, task_id = ask(first, monkeypatch)
    hold = held(first)                       # its pause ran out just before the close
    closed_and_cancelled(first, instance, task_id)
    before = rows(instance, sid)
    hold.release.set()
    wait_for(lambda: not first._following)   # it read the finished task once more, and ended
    assert rows(instance, sid) == before     # nothing claimed, nothing written into the closed hub's conversation
    assert not research_results(first, sid)
    assert awaiting(instance, task_id) == (1 if resume_follow else 0)       # the follow is still on the context
    second = new_hub(instance)
    try:
        again = second.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
        if resume_follow:
            done = wait_for(lambda: research_results(second, again))
            assert any("before the restart" in e.get("text", "") for e in events(second, again, "notice"))
        time.sleep(0.4)
        if resume_follow:
            assert len(research_results(second, again)) == 1 and done[0]["reply"]["task_id"] == task_id
            assert [s for s, _ in answers(instance, task_id)] == [again]    # once, to the next session
            assert awaiting(instance, task_id) == 0
        else:
            assert not research_results(second, again) and not answers(instance, task_id)
        assert rows(instance, sid) == before
    finally:
        for s in list(second.sessions.values()):
            second._end(s, "test")
        second.close()
        vstate.reset()


def test_a_closed_follower_does_not_give_up_for_the_next_hub(instance, monkeypatch):
    """The other write a follower makes, giving up after FOLLOW_MAX (it takes the follow off the sessions): a follower
    whose pause ran out just before the close and whose time ran out meanwhile leaves the follow to the next hub."""
    from neuroscifi.voice import hub as vhub
    first = new_hub(instance)
    sid, task_id = ask(first, monkeypatch)
    monkeypatch.setattr(vhub, "FOLLOW_MAX", 0.5)
    hold = held(first)
    first.close()
    time.sleep(0.6)                          # past FOLLOW_MAX while it is held
    hold.release.set()
    wait_for(lambda: not first._following)
    assert awaiting(instance, task_id) == 1
    vstate.reset()


def test_close_does_not_wait_for_a_follower_stuck_in_a_read(instance, monkeypatch):
    """A follower stuck in a slow read of its task (a busy database) has begun nothing: close() returns at once, and
    when the read ends, after the task finished, that follower claims and delivers nothing. The next hub does."""
    first = new_hub(instance)
    sid, task_id = ask(first, monkeypatch)
    real_get, stuck, release = orchestrator.get, threading.Event(), threading.Event()

    def get(db, tid, **kw):
        if threading.current_thread().name == "nsf-voice-follow" and not stuck.is_set():
            stuck.set()
            release.wait(10)
        return real_get(db, tid, **kw)
    monkeypatch.setattr(orchestrator, "get", get)
    assert stuck.wait(5)
    began = time.monotonic()
    first.close(timeout=2.0)
    assert time.monotonic() - began < 1.0
    with closing(store.connect(instance)) as db:
        tx.end_orphans(db, "console:", time.time())
        orchestrator.cancel(db, task_id, time.time())
    before = rows(instance, sid)
    release.set()
    wait_for(lambda: not first._following)
    assert rows(instance, sid) == before and not research_results(first, sid)
    assert awaiting(instance, task_id) == 1
    second = new_hub(instance)
    try:
        again = second.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
        wait_for(lambda: research_results(second, again))
        time.sleep(0.3)
        assert [s for s, _ in answers(instance, task_id)] == [again]
    finally:
        for s in list(second.sessions.values()):
            second._end(s, "test")
        second.close()
        vstate.reset()


@pytest.mark.parametrize("ends", ["before-the-bound", "after-the-bound"])
def test_a_delivery_under_way_when_the_hub_closes_is_given_once(instance, monkeypatch, ends):
    """The claim was made before the close and the answer is being written (held after the claim): that delivery is
    the one, it finishes, and the next hub has nothing to pick up. close() waits for it up to its bound; past the
    bound it returns, and the delivery still ends in its own thread, once."""
    first = new_hub(instance)
    sid, task_id = ask(first, monkeypatch)
    real_caution, writing, release = first._caution, threading.Event(), threading.Event()

    def caution(task, principal):            # called after the claim, before the answer is written
        writing.set()
        release.wait(10)
        return real_caution(task, principal)
    first._caution = caution
    with closing(store.connect(instance)) as db:
        orchestrator.cancel(db, task_id, time.time())
    assert writing.wait(5)
    assert awaiting(instance, task_id) == 0                 # claimed by the first hub
    if ends == "before-the-bound":
        threading.Timer(0.3, release.set).start()
        began = time.monotonic()
        first.close(timeout=5.0)
        assert 0.25 <= time.monotonic() - began < 4.0       # it waited for the delivery
        assert [s for s, _ in answers(instance, task_id)] == [sid]      # written before close() returned
    else:
        began = time.monotonic()
        first.close(timeout=0.3)
        assert 0.25 <= time.monotonic() - began < 2.0       # bounded
        assert not answers(instance, task_id)
        release.set()
        wait_for(lambda: answers(instance, task_id))
    wait_for(lambda: not first._following)
    with closing(store.connect(instance)) as db:
        tx.end_orphans(db, "console:", time.time())
    second = new_hub(instance)
    try:
        again = second.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
        time.sleep(0.4)
        assert not research_results(second, again)
        assert not [e for e in events(second, again, "notice") if "Picking up" in e.get("text", "")]
        assert [s for s, _ in answers(instance, task_id)] == [sid]      # once, by the hub that claimed it
        assert len(research_results(first, sid)) == 1
    finally:
        release.set()
        for s in list(second.sessions.values()):
            second._end(s, "test")
        second.close()
        vstate.reset()


def test_a_closed_follower_shows_no_progress(instance, monkeypatch):
    """The progress step is a write too (the progress event, and the spoken "Still working" line): a follower whose
    pause ran out just before the close, finding a new stage after it, shows and says nothing."""
    from neuroscifi.voice import hub as vhub
    monkeypatch.setattr(vhub, "FOLLOW_POLL", 0.05)
    monkeypatch.setattr(vhub, "PROGRESS_SPEAK_EVERY", 0.0)
    first = new_hub(instance)
    sid = first.start(OWNER, "console:dev1234", "Console", "voice_text")["session"]
    first.text(sid, OWNER, "Research the Zephyr compiler release")
    task_id = wait_for(lambda: [e for e in events(first, sid, "reply")
                                if e["reply"]["intent"] == "research"])[0]["reply"]["task_id"]
    s = first.sessions[sid]
    with s.lock:                             # the acknowledgement was said: a progress line may be spoken now
        for turn in s.turns.values():
            first._cancel_turn(turn, "stop")

    def stage(name):
        with closing(store.connect(instance)) as db, store.write(db):
            db.execute("UPDATE web_tasks SET status=?, stage=? WHERE id=?", (name, name, task_id))

    def shown(name):
        return [e for e in events(first, sid, "progress") if e.get("stage") == name]

    def said():
        return [e for e in events(first, sid, "reply") if e["reply"]["intent"] == "progress"]
    stage("reading")                         # open: shown and said
    wait_for(lambda: shown("reading") and said())
    spoken = len(said())
    hold = first._closed = HeldAfterPause(first._closed)
    assert hold.holding.wait(5)
    first.close()
    stage("synthesizing")
    before = rows(instance, sid)
    hold.release.set()
    wait_for(lambda: not first._following)
    assert not shown("synthesizing") and len(said()) == spoken and rows(instance, sid) == before
    vstate.reset()


@pytest.mark.parametrize("closed", [False, True], ids=["open", "closed"])
def test_a_closed_hub_clears_no_stale_follow(instance, monkeypatch, closed):
    """A new session's pick-up clears a follow it finds stale (here: finished longer than RESUME_MAX_AGE ago, its
    hub gone). A session started on a hub already closed (a request that raced the server's close) clears nothing:
    the next hub decides."""
    from neuroscifi.voice import hub as vhub
    monkeypatch.setattr(vhub, "RESUME_MAX_AGE", 0.0)
    hub = new_hub(instance)
    with closing(store.connect(instance)) as db:
        task = orchestrator.submit(db, "Research the Zephyr compiler release", time.time(), origin="voice")
        orchestrator.cancel(db, task["id"], time.time())
        old = tx.start_session(db, "owner", "console:dev1234", "text_only", time.time())
        tx.update_session(db, old, time.time(), context={"follow_task_id": task["id"], "follow_by": "1:0:gone"})
        tx.update_session(db, old, time.time(), status="ended")
    if closed:
        hub.close()
    try:
        hub.start(OWNER, "console:dev1234", "Console", "text_only")
        assert awaiting(instance, task["id"]) == (2 if closed else 0)   # closed: on the old session and the carry
        assert not answers(instance, task["id"])
    finally:
        for s in list(hub.sessions.values()):
            hub._end(s, "test")
        hub.close()
        vstate.reset()


def held_delivery(hub):
    """Hold `hub`'s follower after its claim, before the answer is written (in _caution)."""
    real, writing, release = hub._caution, threading.Event(), threading.Event()

    def caution(task, principal):
        writing.set()
        release.wait(10)
        return real(task, principal)
    hub._caution = caution
    return writing, release


def test_close_is_bounded_by_its_timeout_as_a_whole(instance, monkeypatch):
    """The wait for a delivery under way and the writer's stop share one deadline: with both stuck, close(timeout=t)
    returns after about t (it used to take up to 3 t: each step had the whole timeout)."""
    hub = new_hub(instance)
    sid, task_id = ask(hub, monkeypatch)
    writing, release = held_delivery(hub)
    with closing(store.connect(instance)) as db:
        orchestrator.cancel(db, task_id, time.time())
    assert writing.wait(5)
    busy = threading.Event()
    assert hub._write_later(lambda: (busy.set(), release.wait(10)))     # a transcript write stuck on a busy file
    assert busy.wait(5)
    began = time.monotonic()
    hub.close(timeout=0.5)
    took = time.monotonic() - began
    release.set()
    assert 0.45 <= took < 0.8, took
    wait_for(lambda: answers(instance, task_id))
    wait_for(lambda: not hub._following)
    assert [s for s, _ in answers(instance, task_id)] == [sid]
    vstate.reset()


def test_close_called_inside_a_delivery_does_not_wait_for_it(instance, monkeypatch, caplog):
    """close() made by the thread that is delivering (a counted write) does not wait for itself, so it neither takes
    its whole timeout nor reports a delivery "still under way"; the delivery ends, once."""
    caplog.set_level(logging.WARNING, logger="neuroscifi.voice.hub")
    hub = new_hub(instance)
    sid, task_id = ask(hub, monkeypatch)
    real, took = hub._caution, []

    def caution(task, principal):
        began = time.monotonic()
        hub.close(timeout=2.0)
        took.append(time.monotonic() - began)
        return real(task, principal)
    hub._caution = caution
    with closing(store.connect(instance)) as db:
        orchestrator.cancel(db, task_id, time.time())
    wait_for(lambda: answers(instance, task_id))
    wait_for(lambda: not hub._following)
    assert len(took) == 1 and took[0] < 0.5, took
    assert not [r for r in caplog.records if "still under way" in r.getMessage()]
    assert [s for s, _ in answers(instance, task_id)] == [sid] and hub._acts == 0
    vstate.reset()


def test_a_conversation_forgotten_while_its_answer_is_written_ends_the_follower_cleanly(instance, monkeypatch,
                                                                                         caplog):
    """The delivery was claimed; then the person forgot the conversation (its session row and segments are deleted)
    before the answer was written. The write fails on the segment's key to the deleted session: that is the
    conversation forgotten meanwhile, as NotFound is. The follower ends normally (it used to die with an
    IntegrityError), nothing is written, and nothing of the conversation is logged."""
    caplog.set_level(logging.DEBUG)
    hub = new_hub(instance)
    real_follow, ended = hub._follow_task, []

    def follow_task(s, task_id, kept=False):
        try:
            real_follow(s, task_id, kept)
        except BaseException as exc:
            ended.append(type(exc).__name__)
            raise
        ended.append("returned")
    hub._follow_task = follow_task
    sid, task_id = ask(hub, monkeypatch)
    writing, release = held_delivery(hub)
    with closing(store.connect(instance)) as db:
        orchestrator.cancel(db, task_id, time.time())
    assert writing.wait(5)
    assert awaiting(instance, task_id) == 0              # claimed
    hub.forget(OWNER, sid)
    release.set()
    wait_for(lambda: not hub._following)
    assert ended == ["returned"]
    with closing(store.connect(instance)) as db:
        assert not db.execute("SELECT 1 FROM voice_sessions WHERE id=?", (sid,)).fetchone()
        assert not db.execute("SELECT 1 FROM voice_segments WHERE session_id=?", (sid,)).fetchone()
    assert not answers(instance, task_id)
    assert not [r for r in caplog.records if "Zephyr" in r.getMessage()]
    hub.close()
    vstate.reset()


def test_a_session_starting_as_the_answer_is_claimed_does_not_get_it_again(instance, monkeypatch):
    """A new session carries the previous session's follow. It read that context, then the follower claimed the
    delivery (taking the follow off every session) and gave the answer, then the new session wrote what it had read:
    a follow already delivered, which its pick-up delivered a second time. The carry now checks, in the transaction
    that writes it, that the previous session still awaits the task."""
    hub = new_hub(instance)
    sid, task_id = ask(hub, monkeypatch)
    real, read, go, starter, seen = tx.last_session, threading.Event(), threading.Event(), [], []

    def last_session(db, principal):
        out = real(db, principal)
        if threading.current_thread() in starter:
            seen.append(out)
            read.set()
            go.wait(10)
        return out
    monkeypatch.setattr(tx, "last_session", last_session)
    box = {}
    t = threading.Thread(target=lambda: box.update(out=hub.start(OWNER, "console:dev5678", "Console", "text_only")))
    starter.append(t)
    t.start()
    try:
        assert read.wait(5)
        assert seen[0]["id"] == sid and seen[0]["context"]["follow_task_id"] == task_id
        with closing(store.connect(instance)) as db:
            orchestrator.cancel(db, task_id, time.time())
        wait_for(lambda: answers(instance, task_id))     # the follower claimed and delivered it
        wait_for(lambda: not hub._following)
        go.set()
        t.join(5)
        two = box["out"]["session"]
        assert "follow_task_id" not in box["out"]["context"]
        time.sleep(0.4)
        assert [s for s, _ in answers(instance, task_id)] == [sid]    # once
        assert awaiting(instance, task_id) == 0
        assert not research_results(hub, two)
        assert not [e for e in events(hub, two, "notice") if "Picking up" in e.get("text", "")]
    finally:
        go.set()
        for s in list(hub.sessions.values()):
            hub._end(s, "test")
        hub.close()
        vstate.reset()
