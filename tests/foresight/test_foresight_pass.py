"""Foresight's consolidation pass (foresight/learn.py consolidation_pass, sleep_step, sleep_probe; PREDICTIVE lane learn,
item 1): it runs only while foresight.mode is observe or higher, makes a candidate from at most its budget of records,
stops between records when its caller says so (the rest stay pending), moves the candidate to shadow and never
adopts; a Sleep probe finds the version made since the cycle opened."""
import pytest

from neuroscifi.foresight import config, learn, store
from neuroscifi.foresight.relations import cues
from neuroscifi.instance import store as instance_store

import synthetic
from synthetic import T0

ACK = cues("acknowledged_only")
SCOPE = synthetic.scope("records")
ALLOWED = ("fresh_read", "retry", "ask", "finish")
READ = synthetic.Situation(ACK, "fresh_read", allowed=ALLOWED)


@pytest.fixture
def db(tmp_path):
    db = instance_store.create(tmp_path / "i.sqlite", T0)
    try:
        yield db
    finally:
        db.close()


def _versions(db):
    return [(v["state"], v["decided_by"]) for v in store.versions(db)]


def test_with_the_mode_off_or_absent_nothing_is_read_or_written(db):
    synthetic.write(db, synthetic.stream(0, 10, [READ], scope=SCOPE))
    before = db.total_changes
    for mode in (None, "off"):
        if mode:
            config.set_mode(db, mode)
            before = db.total_changes
        out = learn.consolidation_pass(db, T0 + 1000)
        assert out["ran"] is False and out["made"] == 0 and out["version"] is None
        assert db.total_changes == before
        assert store.versions(db) == [] and len(store.decisions(db, pending=True)) == 10
        assert learn.sleep_step(db, T0 + 1000) == {"skipped": "gate_closed"}


@pytest.mark.parametrize("mode", ["observe", "shadow", "active"])
def test_a_pass_makes_a_candidate_moves_it_to_shadow_and_never_adopts(db, mode):
    config.set_mode(db, mode)
    synthetic.write(db, synthetic.stream(1, 12, [READ], scope=SCOPE))
    out = learn.consolidation_pass(db, T0 + 1000)
    assert out["ran"] and (out["records"], out["spent"], out["made"], out["shadow"]) == (12, 12, 1, 1)
    assert store.current(db, "shadow") == out["version"] and store.current(db, "adopted") is None
    assert _versions(db) == [("shadow", "consolidation")]
    # the next pass's candidate descends from the shadow one and replaces it; still nothing adopted
    synthetic.write(db, synthetic.stream(2, 3, [READ], scope=SCOPE, start=T0 + 2000))
    again = learn.consolidation_pass(db, T0 + 3000)
    assert again["spent"] == 3 and store.version(db, again["version"])["parent"] == out["version"]
    assert _versions(db) == [("retired", "consolidation"), ("shadow", "consolidation")]
    assert store.estimators(db, SCOPE).version is None                     # nothing adopted: nothing read
    critic = store.estimators(db, SCOPE, which="shadow").critic.estimate("after_write", ACK, "fresh_read", T0 + 3000)
    assert critic.support == pytest.approx(15, rel=1e-3)                   # the retired parent's counts carried
    # nothing pending: no version is made
    assert learn.consolidation_pass(db, T0 + 4000)["made"] == 0 and len(store.versions(db)) == 2


def test_a_pass_spends_at_most_its_budget_and_the_rest_stays_pending(db):
    config.set_mode(db, "observe")
    synthetic.write(db, synthetic.stream(3, 30, [READ], scope=SCOPE))
    out = learn.consolidation_pass(db, T0 + 5000, budget=8)
    assert (out["records"], out["spent"]) == (30, 8) and len(store.decisions(db, pending=True)) == 22
    assert learn.consolidation_pass(db, T0 + 6000, budget=100)["spent"] == 22


def test_a_stop_ends_the_pass_between_records_and_leaves_the_rest_pending(db):
    config.set_mode(db, "observe")
    synthetic.write(db, synthetic.stream(4, 20, [READ], scope=SCOPE))
    asked = []

    def stop():
        asked.append(1)
        return len(asked) > 6                       # the candidate's check, then five records
    out = learn.consolidation_pass(db, T0 + 5000, stop=stop)
    assert out["stopped"] is True and out["spent"] == 5 and out["made"] == 1
    assert len(store.decisions(db, pending=True)) == 15
    assert store.version(db, out["version"])["summary"]["spent"] == 5
    # a stop before anything is counted makes no version at all
    out = learn.consolidation_pass(db, T0 + 6000, stop=lambda: True)
    assert out["stopped"] is True and out["made"] == 0 and len(store.decisions(db, pending=True)) == 15


def test_the_sleep_step_and_its_probe(db):
    config.set_mode(db, "observe")
    opened = T0 + 900
    assert learn.sleep_probe(db, opened) is None
    synthetic.write(db, synthetic.stream(5, 7, [READ], scope=SCOPE))
    assert learn.sleep_step(db, opened + 60) == {"n": 7, "made": 1}
    assert learn.sleep_probe(db, opened) == {"n": 7, "made": 1}
    assert learn.sleep_probe(db, opened + 61) is None                     # made before that cycle opened
    assert learn.sleep_step(db, opened + 120) == {"n": 0, "made": 0}      # nothing pending: nothing more made
