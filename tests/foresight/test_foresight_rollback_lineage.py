"""A rollback takes the versions built on the rolled-back one with it (PREDICTIVE M6): their counts include the rolled-back
version's, so none may be adopted later, and the next candidate's parent is the version now in use."""
import pytest

from neuroscifi.foresight import learn, store
from neuroscifi.foresight.relations import cues
from neuroscifi.instance import store as instance_store
from neuroscifi.instance.errors import Conflict

import synthetic
from synthetic import T0

SCOPE = synthetic.scope("records")
SITUATION = synthetic.Situation(cues("acknowledged_only"), "fresh_read")


@pytest.fixture
def individual(tmp_path):
    db = instance_store.create(tmp_path / "i.sqlite", T0)
    yield db
    db.close()


def _made(db, seed, start):
    synthetic.write(db, synthetic.stream(seed, 10, [SITUATION], scope=SCOPE, start=start))
    return learn.consolidate(db, start + 1000, budget=50)["version"]


def test_a_shadow_built_on_a_rolled_back_version_is_retired_and_cannot_bring_its_counts_back(individual):
    db = individual
    first = _made(db, 1, T0)
    store.to_shadow(db, first, T0 + 1001)
    store.adopt(db, first, T0 + 1002)
    second = _made(db, 2, T0 + 2000)
    store.to_shadow(db, second, T0 + 3001)
    store.adopt(db, second, T0 + 3002)
    third = _made(db, 3, T0 + 4000)                       # built on the second (the newest live version)
    assert store.version(db, third)["parent"] == second
    store.to_shadow(db, third, T0 + 5001)
    fourth = _made(db, 4, T0 + 6000)                      # a candidate built on the shadow one, two levels down
    assert store.version(db, fourth)["parent"] == third and store.assoc_rows(db, third)

    assert store.rollback(db, T0 + 7000) == first
    for vid in (third, fourth):
        assert store.version(db, vid)["state"] == "retired" and store.assoc_rows(db, vid, active=False) == []
    assert store.version(db, second)["state"] == "rolled_back"
    with pytest.raises(Conflict):
        store.adopt(db, third, T0 + 7001)                 # nothing on trial any more: no counts come back
    assert store.newest(db) == first                      # the lineage of the rolled-back version is not a parent
    again = learn.consolidate(db, T0 + 8000, budget=50)["version"]
    assert again is not None and store.version(db, again)["parent"] == first
    assert store.version(db, again)["generation"] == 1


def test_a_rollback_leaves_a_version_not_built_on_the_rolled_back_one(individual):
    db = individual
    first = _made(db, 1, T0)
    store.to_shadow(db, first, T0 + 1001)
    store.adopt(db, first, T0 + 1002)
    assert store.rollback(db, T0 + 1003) is None
    assert store.version(db, first)["state"] == "rolled_back"
    other = _made(db, 2, T0 + 2000)                       # nothing is live: a candidate with no parent
    assert store.version(db, other)["parent"] is None and store.version(db, other)["state"] == "candidate"
