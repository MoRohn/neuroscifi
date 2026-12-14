"""A decision left open (its task lost the lease before it ended, or crashed) is resolved `unknown` with a missing
outcome by the consolidation pass once it is older than a task's longest lifetime (PREDICTIVE M3), and only with the mode
on; nothing learns from it."""
import pytest

from neuroscifi.foresight import config, learn, store
from neuroscifi.foresight.relations import cues
from neuroscifi.instance import store as instance_store
from neuroscifi.nervous import config as nervous_config

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "foresight"))
import synthetic  # noqa: E402
from synthetic import T0  # noqa: E402

SCOPE = synthetic.scope("records")
SITUATION = synthetic.Situation(cues("acknowledged_only"), "fresh_read")


@pytest.fixture
def individual(tmp_path):
    db = instance_store.create(tmp_path / "i.sqlite", T0)
    yield db
    db.close()


def _open(db, at):
    commit = synthetic.record(scope=SCOPE, cues=cues("acknowledged_only"), chosen="fresh_read", at=at)["commit"]
    return store.commit(db, **commit)


def _state(db, decision_id):
    (d,) = [x for x in store.decisions(db, scope=SCOPE) if x["id"] == decision_id]
    return d["resolution"], d["outcome_source"], d["resolved_at"]


def test_the_lifetime_is_the_longest_a_task_can_be_set_to_run():
    assert learn.TASK_SECONDS == nervous_config.INTS["max_seconds"][1] == 3600


def test_only_an_open_decision_older_than_the_lifetime_is_resolved_unknown_missing(individual):
    db = individual
    config.set_mode(db, "observe")
    old, edge, young = _open(db, T0), _open(db, T0 + 1000), _open(db, T0 + 3000)
    now = T0 + 3600 + 500                                  # old: 4100 s ago, edge: 3100 s ago, young: 1100 s ago
    out = learn.consolidation_pass(db, now)
    assert out["orphans"] == 1 and out["ran"] is True
    assert _state(db, old) == ("unknown", "missing", now)
    assert _state(db, edge)[2] is None and _state(db, young)[2] is None
    again = learn.consolidation_pass(db, now + 700)        # edge is now 3800 s old; young 1800 s
    assert again["orphans"] == 1 and _state(db, edge)[:2] == ("unknown", "missing") and _state(db, young)[2] is None
    assert learn.consolidation_pass(db, now + 700)["orphans"] == 0     # resolved once, never twice


def test_with_the_mode_off_nothing_is_resolved_and_nothing_is_made_of_an_orphan(individual):
    db = individual
    config.set_mode(db, "observe")
    old = _open(db, T0)
    config.set_mode(db, "off")
    out = learn.consolidation_pass(db, T0 + 10_000)
    assert out["ran"] is False and out["orphans"] == 0 and _state(db, old)[2] is None
    config.set_mode(db, "observe")
    learn.consolidation_pass(db, T0 + 10_000)
    assert _state(db, old)[:2] == ("unknown", "missing")
