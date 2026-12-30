"""No version takes over from one in use without doing what that one must still do, whoever asks the gate (CONTINUAL, spec
8.2): the learning process, the Sleep sub-steps and the hourly pass of a machine whose Rest is off, or a direct call. The
owner's own promotion is the owner's. The skills, their lessons and their trials are real; a scripted model plays the model."""
import pytest

from neuroscifi.instance.errors import Conflict
from neuroscifi.nervous import config, consolidate, learn, record, skills, trials
from neuroscifi.rest import config as rest_settings

from nervous_typedkit import PAIRS, Person, renaming
from test_consolidate_skills import says_first, says_other, two, worked
from test_upgrade_recover import into_folder, tried

RENAMES = [renaming(a, b) for a, b in PAIRS]


@pytest.fixture
def me(tmp_path):
    person = Person(tmp_path)
    assert not rest_settings.load(person.db).config.enabled
    yield person
    person.db.close()


def in_use(me, lineage=None):
    return [r["id"] for r in record.skills(me.db, state="active", lineage=lineage)]


def stands(me, skill_id):
    row = record.skill(me.db, skill_id)
    return row["state"], row["reason"]


def by_sleep(me):
    me.sleep("cycle-9")


def by_the_hour(me):
    consolidate.run_pass(me.db, me.clock(), consolidate.Budget(600), parts=("promote",))


def by_the_function(me):
    skills.promote_validated(me.db, me.clock(), config.NervousConfig(promotion="validated"))


PATHS = pytest.mark.parametrize("path", [by_sleep, by_the_hour, by_the_function])


def does_less(me):
    row = me.learn([into_folder(n) for n in "abc"])
    return row, tried(me, row, steps=row["body"]["steps"][:1], post=row["body"]["post"][:1])


@PATHS
def test_a_version_that_does_less_replaces_nothing_by_any_path(me, path):
    row, less = does_less(me)
    path(me)
    assert in_use(me) == [row["id"]] and stands(me, less) == ("retired", "regression_failed")


@PATHS
def test_a_joined_skill_is_not_replaced_by_one_that_lost_a_wording(me, path):
    first, _second = two(me)
    assert worked(me) == "consolidate"
    (kept,) = in_use(me)
    narrower = tried(me, first, pre=[])                             # the first wording's lessons alone
    path(me)
    assert in_use(me) == [kept] and stands(me, narrower) == ("retired", "regression_failed")
    assert says_first(me, 1) and says_other(me, 2)


@PATHS
def test_one_that_does_all_the_old_one_did_takes_over_as_before(me, path):
    row = me.learn(RENAMES)
    better = tried(me, row, pre=[])
    path(me)
    assert in_use(me) == [better] and stands(me, row["id"]) == ("superseded", "superseded_by_version")
    did = {t["subject"] for t in record.trials(me.db, better) if t["kind"] == "regression" and t["passed"]}
    assert set(row["body"]["sources"]) <= did and says_first(me, 1)


def test_the_gate_itself_refuses_one_whose_cases_were_not_tried(me):
    row = me.learn(RENAMES)
    better = tried(me, row, pre=[])
    with pytest.raises(Conflict, match="^must_pass: "):
        skills.promote(me.db, better, me.clock(), by="validated")
    assert in_use(me) == [row["id"]] and stands(me, better)[0] == "eligible"
    skills.promote(me.db, better, me.clock())                       # the owner may
    assert in_use(me) == [better]


def test_the_gate_itself_refuses_one_that_failed_a_case(me, monkeypatch):
    row, less = does_less(me)
    monkeypatch.setattr(trials, "takes", lambda *a: True)
    (case, *_rest) = [c for c in learn.regression_set(me.db, row) if c["kind"] == "history"]
    record.add_trial(me.db, less, "regression", case["episode"], False, 1, {}, me.clock(),
                     trial_id=trials.case_id(f"{less}:{row['id']}", case | {"digest": record.skill(me.db, less)["body_digest"]}))
    with pytest.raises(Conflict, match="^must_pass: "):
        skills.promote(me.db, less, me.clock(), by="validated")
    assert in_use(me) == [row["id"]]


def test_an_hour_with_no_room_for_trials_leaves_it_waiting(me):
    row = me.learn(RENAMES)
    better = tried(me, row, pre=[])
    counted = len(record.trials(me.db, better))
    consolidate.run_pass(me.db, me.clock(), consolidate.Budget(600, 0), parts=("promote",))
    assert in_use(me) == [row["id"]] and stands(me, better)[0] == "eligible"
    assert len(record.trials(me.db, better)) == counted
    by_sleep(me)
    assert in_use(me) == [better]


def test_the_same_body_with_more_lessons_is_put_in_use_with_no_trial_more(me):
    row = me.learn(RENAMES)
    me.ask(*renaming("a1.md", "b1.md"))
    me.sleep("cycle-2")
    (now,) = in_use(me)
    grown = record.skill(me.db, now)
    assert (grown["version"], grown["body_digest"]) == (2, row["body_digest"])
    assert [t for t in record.trials(me.db, now) if t["kind"] == "regression"] == []
