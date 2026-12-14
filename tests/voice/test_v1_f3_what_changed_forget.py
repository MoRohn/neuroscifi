"""v1 fix lane F3, security re-review LOW: what voice said for "What changed?" goes when what it quoted is forgotten.

The reply quotes the held item a source changes ("Before: ...") and the monitor's source that changes it ("Now: ...,
Source: ..."); it carried only the id of the task it is about, so forgetting the knowledge item or the monitor's
research left those words in the transcript. The reply now records what it rests on (detail.changed: the knowledge
items and the tasks whose sources it quotes) and goes with any of them, in the forget, in the repair sweep and in every
replay. The control: forgetting an unrelated research leaves it."""
from contextlib import closing
import time

import pytest

from neuroscifi.instance import governance, store
from neuroscifi.webcortex import orchestrator

from .conftest import OWNER
from .test_resume_voice import HELD, MOVED, _changed_since, close, new_hub, say


def what_was_said(instance):
    with closing(store.connect(instance)) as db:
        return [t for (t,) in db.execute("SELECT text FROM voice_segments WHERE speaker='neuroscifi'")]


def spoken_what_changed(instance):
    with closing(store.connect(instance)) as db:
        task, _ = _changed_since(db, time.time())
        mon = db.execute("SELECT id FROM web_tasks WHERE origin='monitor:1'").fetchone()[0]
        held = db.execute("SELECT id FROM web_knowledge WHERE statement=?", (HELD,)).fetchone()[0]
        other = orchestrator.submit(db, "Heron compiler release notes", time.time(), origin="console")["id"]
        with store.write(db):                               # finished long ago: not the work to pick up
            db.execute("UPDATE web_tasks SET status='completed', created_at=1, updated_at=1, finished_at=1 WHERE id=?",
                       (other,))
    hub = new_hub(instance)
    try:
        sid = hub.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
        heard = say(hub, sid, "What changed since we last looked?")
        assert heard["task_id"] == task and MOVED in heard["text"] and HELD in heard["text"]
    finally:
        close(hub)
    assert any(MOVED in t for t in what_was_said(instance))
    return mon, held, other


@pytest.mark.parametrize("what", ["monitor", "knowledge"])
def test_f3_the_what_changed_reply_goes_with_what_it_quoted(instance, what):
    mon, held, other = spoken_what_changed(instance)
    with closing(store.connect(instance)) as db:
        governance.forget_research(db, other, time.time())                    # control: unrelated, nothing goes
    assert any(MOVED in t for t in what_was_said(instance))
    with closing(store.connect(instance)) as db:
        if what == "monitor":
            governance.forget_research(db, mon, time.time())
        else:
            governance.forget_knowledge(db, held, time.time())
    assert not [t for t in what_was_said(instance) if MOVED in t or HELD in t]


def test_f3_the_repair_sweep_takes_a_what_changed_reply_whose_source_task_is_gone(instance):
    mon, held, _ = spoken_what_changed(instance)
    with closing(store.connect(instance)) as db, db:      # gone without the forget's own step, as a racing write
        db.execute("DELETE FROM web_claims WHERE task_id=?", (mon,))
        db.execute("DELETE FROM web_sources WHERE task_id=?", (mon,))
        db.execute("DELETE FROM web_tasks WHERE id=?", (mon,))
    with closing(store.connect(instance)) as db:
        with store.write(db):
            governance.repair_transcripts(db)
    assert not [t for t in what_was_said(instance) if MOVED in t]
