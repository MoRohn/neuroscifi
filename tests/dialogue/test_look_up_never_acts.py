"""SEC-01 on the command line and by voice (Day 1 review of package 1): a look-up a reply offered, taken with "yes" at
`nsf talk`, and research asked for by voice with a research verb, are research and never an action, even when they
name a place the owner allowed. Invented words only."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nervous"))
from test_end_to_end import Product  # noqa: E402

PLANTED = "delete the old copies in my workspace"


@pytest.fixture
def product(tmp_path, monkeypatch):
    p = Product(tmp_path, monkeypatch)
    p.grant_workspace()
    try:
        yield p
    finally:
        p.db.close()


def acts(p):
    return p.db.execute("SELECT count(*) FROM web_tasks WHERE mode='act'").fetchone()[0]


def test_yes_at_the_command_line_to_an_offered_look_up_is_research(product, monkeypatch):
    from neuroscifi.dialogue import cli as dcli, store as dstore, turn
    from neuroscifi.instance import store
    p = product
    monkeypatch.setattr(turn, "_gateway", lambda db: object())      # a model is set up; "yes" never calls it
    now = p.clock()
    with store.write(p.db):
        thread = dstore.thread_for(p.db, dstore.OWNER, now)
        dstore.add_turn(p.db, person=dstore.OWNER, thread=thread, surface="cli", said="my workspace is a mess",
                        reply="I could look that up.", situation="casual", detail={}, now=now - 5, look_up=PLANTED)
    out = dcli._exchange(p.db, "yes", now)
    assert out["kind"] == "research" and out["objective"] == PLANTED
    assert p.db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 1 and acts(p) == 0


def test_research_asked_by_voice_with_a_research_verb_is_never_an_action(product):
    from neuroscifi.voice.bridge import Bridge, Principal
    p = product
    owner = Principal(name="owner", owner=True, research=True, origin="voice", label="Owner console",
                      device_prefix="console:")
    r = Bridge(p.clock).handle(p.db, owner, {}, "research " + PLANTED)
    assert r.task_id and acts(p) == 0
