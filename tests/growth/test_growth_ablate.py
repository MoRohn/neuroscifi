"""What each word of instance/ablation.py takes out of the learning process, one at a time, and that the rest goes on."""
import pytest

import chainkit as ck
import lookkit as lk
import nervous_typedkit as typed
import test_growth_compose as composing
from neuroscifi.growth import store as growth
from neuroscifi.instance.errors import ValidationError
from neuroscifi.webcortex import projects

taught = composing.world


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = ck.World(tmp_path, monkeypatch, enabled=True)
    yield w
    w.db.close()


def test_without_composites_no_need_for_one_is_noticed(taught):
    composing.whole(taught)
    lk.advance(taught, ablate=("composites",))
    assert composing.composites(taught) == []
    lk.advance(taught, ablate=("anticipation", "discovery", "typed_skills"))
    assert [o["state"] for o in composing.composites(taught)] == ["active"]


def test_without_anticipation_nothing_is_foreseen(world):
    for done in world.three():
        with ck.store.write(world.db):
            projects.tag(world.db, "task", done.task, projects.name("Allotment"))
    lk.advance(world, ablate=("anticipation",))
    assert world.forecasts("need") == [] and world.opportunity["source"] == "repeat_success"
    lk.advance(world, ablate=("composites", "discovery"))
    assert world.forecasts("need")


def test_without_discovery_no_look_outside_is_noticed_or_begun(tmp_path, monkeypatch):
    w = lk.world(tmp_path, monkeypatch)
    lk.allow(w)
    for a, b in ck.RENAMES[:3]:
        said, files, goal, calls = typed.renaming(a, b)
        assert w.ask(said, files, goal, [typed.read(a), *calls]).outcome == "verified"
    monkeypatch.setattr(lk.trials, "_run", lambda *a: (False, 1, {"post": 0}))
    off = {"ablate": ("discovery",)}
    lk.advance(w, research=0, **off)
    lk.advance(w, research=0, **off)
    assert w.skills()[0]["state"] == "retired" and not [o for o in growth.opportunities(w.db) if o["kind"] == "research"]
    lk.advance(w, research=0)
    held = lk.look(w)
    lk.advance(w, **off)
    assert lk.look(w) == held and lk.kinds(w) == []         # one noticed before is not taken further
    lk.advance(w, mode="use", owner_ref=None)
    lk.advance(w, **off)
    assert lk.kinds(w) == [("research", "queued")] and lk.tasks(w) == []        # nor is a step queued before
    lk.advance(w)
    assert len(lk.tasks(w)) == 1
    w.db.close()


def test_the_process_refuses_a_word_it_does_not_know_before_it_writes(world):
    before = world.db.total_changes
    with pytest.raises(ValidationError):
        lk.advance(world, ablate=("research_on",))
    assert world.db.total_changes == before
