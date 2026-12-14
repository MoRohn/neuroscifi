"""Decay, contradiction, retirement and forgetting of what consolidation draws from decisions, end to end through the
store and the pass (PREDICTIVE lane learn, item 7; directive 5.4): an adopted association fades with time until it
abstains; three contradicting outcomes retire it in the next version, and adopting that version removes its estimate
while a rollback brings it back; a rolled-back or retired version has no effect on store.estimators; and the adopted
state, the mode and the corrections survive a restart, while a scope's forget takes its decisions, its corrections
and its own associations from every version (skill exceptions and their skills: tests/nervous/test_foresight_part.py).
"""
import pytest

from neuroscifi.foresight import config, learn, store
from neuroscifi.foresight.estimate import DAY, HALF_LIFE_DAYS, MIN_SUPPORT
from neuroscifi.foresight.relations import cues
from neuroscifi.instance import store as instance_store
from neuroscifi.instance.errors import Conflict

import synthetic
from synthetic import T0

STALE = cues("stale")
SCOPE, ELSEWHERE = synthetic.scope("records"), synthetic.scope("mail")
ALLOWED = ("fresh_read", "retry", "ask", "finish")
READ = synthetic.Situation(STALE, "fresh_read", allowed=ALLOWED)
FAILING_READ = synthetic.Situation(STALE, "fresh_read", p_unresolved=1.0, retries=3, seconds=300, allowed=ALLOWED)


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "i.sqlite"
    db = instance_store.create(path, T0)
    config.set_mode(db, "observe")
    try:
        yield db, path
    finally:
        db.close()


def _adopted_pass(db, now):
    version = learn.consolidation_pass(db, now)["version"]
    store.adopt(db, version, now, "owner")
    return version


def _read_cost(db, now, **kw):
    return store.estimators(db, SCOPE, **kw).critic.estimate("after_write", STALE, "fresh_read", now)


def test_an_adopted_association_decays_until_it_abstains(individual):
    db, _ = individual
    synthetic.write(db, synthetic.stream(0, 12, [READ], scope=SCOPE))
    _adopted_pass(db, T0 + 1000)
    last = T0 + 11 * 60
    fresh = _read_cost(db, last)
    assert fresh.support == pytest.approx(12, rel=1e-3) and not fresh.abstained
    later = _read_cost(db, last + HALF_LIFE_DAYS * DAY)
    assert later.support == pytest.approx(6, rel=1e-3) and not later.abstained
    faded = _read_cost(db, last + 2 * HALF_LIFE_DAYS * DAY)
    assert faded.support == pytest.approx(3, rel=1e-3) and faded.support < MIN_SUPPORT
    assert "thin_support" in faded.abstain_reasons


def test_contradiction_retires_in_the_next_version_and_rollback_brings_the_estimate_back(individual):
    db, _ = individual
    synthetic.write(db, synthetic.stream(1, 10, [READ], scope=SCOPE))
    first = _adopted_pass(db, T0 + 1000)
    assert _read_cost(db, T0 + 1000).forecast < 0.2
    synthetic.write(db, synthetic.stream(2, learn.CONTRADICTION_LIMIT, [FAILING_READ], scope=SCOPE,
                                         start=T0 + 2000))
    out = learn.consolidation_pass(db, T0 + 3000)
    assert out["retired"] >= 1
    assert _read_cost(db, T0 + 3000) is not None                              # the adopted one still reads it
    assert _read_cost(db, T0 + 3000, which="shadow") is None                  # the version on trial does not
    store.adopt(db, out["version"], T0 + 3100, "owner")
    assert _read_cost(db, T0 + 3100) is None                                  # retired: no estimate at all
    assert store.rollback(db, T0 + 3200, "owner") == first
    assert _read_cost(db, T0 + 3200).forecast < 0.2                           # the rolled-back version has no effect


def test_rolled_back_and_retired_versions_have_no_effect_on_the_estimators(individual):
    db, _ = individual
    synthetic.write(db, synthetic.stream(3, 10, [READ], scope=SCOPE))
    first = _adopted_pass(db, T0 + 1000)
    assert store.estimators(db, SCOPE).version == first
    assert store.rollback(db, T0 + 1100, "owner") is None
    found = store.estimators(db, SCOPE)
    assert found.version is None and found.assoc == () and _read_cost(db, T0 + 1100) is None
    synthetic.write(db, synthetic.stream(4, 6, [READ], scope=SCOPE, start=T0 + 2000))
    trial = learn.consolidation_pass(db, T0 + 3000)["version"]
    assert store.estimators(db, SCOPE, which="shadow").version == trial
    store.retire(db, trial, T0 + 3100, "owner")
    assert store.estimators(db, SCOPE, which="shadow").version is None
    assert store.assoc_rows(db, trial, active=False) == []
    with pytest.raises(Conflict):
        store.adopt(db, trial, T0 + 3200, "owner")                            # a retired version is never adopted


def test_restart_rollback_and_a_scopes_forget_end_to_end(individual):
    db, path = individual
    synthetic.write(db, synthetic.stream(5, 10, [READ], scope=SCOPE) +
                    synthetic.stream(6, 10, [READ], scope=ELSEWHERE, start=T0 + 1000))
    correction = store.record_correction(db, SCOPE, "authoritative_view", "fresh_view", T0 + 1500)
    version = _adopted_pass(db, T0 + 2000)
    before = _read_cost(db, T0 + 2000)
    db.close()
    db = instance_store.connect(path)                                        # a restart
    try:
        assert config.mode(db) == "observe" and store.current(db, "adopted") == version
        assert _read_cost(db, T0 + 2000) == before
        assert [c["id"] for c in store.corrections(db, SCOPE)] == [correction]
        gone = store.forget_scope(db, SCOPE)
        assert gone["corrections"] == 1 and gone["decisions"] == 10 and gone["associations"] > 0
        assert _read_cost(db, T0 + 2000) is None                              # its own counts are gone
        other = store.estimators(db, ELSEWHERE).critic.estimate("after_write", STALE, "fresh_read", T0 + 2000)
        assert other.support == pytest.approx(10, rel=1e-3)                   # another place keeps its own
        assert store.decisions(db, scope=SCOPE) == [] and len(store.decisions(db, scope=ELSEWHERE)) == 10
        assert store.rollback(db, T0 + 2100, "owner") is None
    finally:
        db.close()
    db = instance_store.connect(path)
    try:
        assert store.current(db, "adopted") is None and store.estimators(db, ELSEWHERE).version is None
    finally:
        db.close()
