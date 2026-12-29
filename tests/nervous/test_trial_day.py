"""The records of a sandbox trial under a guard: one row a variant, the lease and the day's count in its transaction."""
import pytest

import nervous_typedkit as typed
from neuroscifi.nervous import consolidate, learn, record, skills, trials

DAY = "2026-12-28"


@pytest.fixture
def proposed(tmp_path):
    person = typed.Person(tmp_path)
    for n in range(3):
        assert person.ask(*typed.renaming(*typed.PAIRS[n])).outcome == "verified"
    ep = record.episodes(person.db)[0]
    made = skills.induce(person.db, ep["intent_class"], ep["env_class"], person.clock())
    return person, made["skill"]


def sandbox(person, skill, v, guard=None):
    return trials.sandbox(person.db, record.skill(person.db, skill), v, person.path, person.clock(), guard=guard)


def test_a_variant_is_recorded_once_whoever_runs_it(proposed):
    person, skill = proposed
    first = sandbox(person, skill, 0)
    assert first == trials.sandbox_id(skill, 0) == sandbox(person, skill, 0) != sandbox(person, skill, 1)
    assert len(record.trials(person.db, skill)) == record.skill(person.db, skill)["trials_passed"] == 2


def test_a_trial_the_day_does_not_take_is_neither_recorded_nor_counted(proposed):
    person, skill = proposed

    def guard(db, operations):
        learn.charge(db, DAY, operations, 2)
    sandbox(person, skill, 0, guard)
    sandbox(person, skill, 1, guard)
    with pytest.raises(learn.Spent):
        sandbox(person, skill, 2, guard)
    assert record.trial_day(person.db, DAY)[0] == 2 and learn.room(person.db, DAY, 2) == 0
    assert len(record.trials(person.db, skill)) == record.skill(person.db, skill)["trials_passed"] == 2


def test_a_variant_already_recorded_is_not_charged_again(proposed):
    person, skill = proposed

    def guard(db, operations):
        learn.charge(db, DAY, operations, 9)
    sandbox(person, skill, 0, guard)
    sandbox(person, skill, 0, guard)
    assert record.trial_day(person.db, DAY)[0] == 1


def test_a_guard_that_refuses_leaves_no_replay_no_trial_and_no_decision(proposed):
    person, skill = proposed
    before = record.skill(person.db, skill)

    def lost(db, operations):
        raise RuntimeError("not the holder")
    with pytest.raises(RuntimeError):
        trials.evaluate(person.db, skill, person.clock(), db_path=person.path, guard=lost)
    assert record.trials(person.db, skill) == [] and record.skill(person.db, skill) == before


def test_the_hourly_pass_asks_the_shared_total_for_each_trial(proposed):
    from neuroscifi.nervous import config

    person, _skill = proposed
    asked = []
    budget = consolidate.Budget(60.0, 100, ledger=lambda n: asked.append(n) or len(asked) < 3)
    assert [budget.operations(1) for _ in range(4)][:3] == [True, True, False] and asked[:3] == [1, 1, 1]
    assert config.load(person.db).config.night_operations == 0
