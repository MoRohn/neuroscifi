"""Which body may come back into use, and how (CONTINUAL L19, L20): after live failures an earlier version returns only
when it still has the support its promotion asked for and is another body; the owner's rollback goes back as it always
did; and a body that was retired is proposed again only when it was retired as consolidated, obsolete or by a review."""
import copy

import pytest

from neuroscifi.instance import learning_gate as gate
from neuroscifi.instance.errors import Conflict
from neuroscifi.nervous import config, record, skills

from nervous_skillkit import Clock, episodes_then_induce, tried_and_settled, world

VALIDATED = config.NervousConfig(promotion="validated")


@pytest.fixture
def tried(tmp_path):
    """(db, clock, a skill that passed its trials)."""
    db, path, ws = world(tmp_path)
    clock = Clock()
    out, _ = episodes_then_induce(db, path, ws, clock)
    assert tried_and_settled(db, path, out["skill"], clock)["state"] == "eligible"
    yield db, clock, out["skill"]
    db.close()


def body_of(db, skill_id, drop=0):
    """A skill's body, or another one: the same without its last `drop` expectations."""
    body = copy.deepcopy(record.skill(db, skill_id)["body"])
    if drop:
        body["steps"][0]["expect"] = body["steps"][0]["expect"][:-drop]
    return body


def waiting(db, clock, body, **kw):
    """A version of this body, eligible, with no trial on record."""
    skill_id = skills.propose(db, body, clock(), **kw)
    record.move_skill(db, skill_id, "proposed", "eligible", "trials_passed", clock())
    return skill_id


def by_the_old_gate(db, clock, skill_id):
    """Put in use by the gate as it was before it asked for sandbox trials."""
    with record.transaction(db):
        row = record.skill(db, skill_id)
        ledger = record.add_ledger(db, change=skills.change_words(row), evidence={}, decision="retain",
                                   decided_by="gate", now=clock())
        for old in record.skills(db, state="active", lineage=row["lineage"]):
            record.move_skill(db, old["id"], "active", "superseded", "superseded_by_version", clock())
        record.move_skill(db, skill_id, "eligible", "active", "validated", clock(), ledger_id=ledger)


def fail_twice(db, clock, skill_id):
    assert skills.record_use(db, skill_id, False, clock())["demoted"] is False
    return skills.record_use(db, skill_id, False, clock())


def state(db, skill_id):
    row = record.skill(db, skill_id)
    return row["state"], row["reason"]


# ---- after live failures -------------------------------------------------------------------------------------------------

def test_a_validated_version_with_its_trials_on_record_returns(tried):
    db, clock, first = tried
    assert skills.promote_validated(db, clock(), VALIDATED) == [first]
    second = waiting(db, clock, body_of(db, first, 1))
    skills.promote(db, second, clock())
    assert fail_twice(db, clock, second) == {"demoted": True, "restored": first}
    assert state(db, first) == ("active", "restored_by_rollback") and record.reviews(db) == []


def test_a_validated_version_without_its_trials_does_not_and_nothing_answers(tried):
    db, clock, tested = tried
    first = waiting(db, clock, body_of(db, tested, 1))
    by_the_old_gate(db, clock, first)
    second = waiting(db, clock, body_of(db, tested, 2))
    skills.promote(db, second, clock())
    assert fail_twice(db, clock, second) == {"demoted": True, "restored": None}
    assert state(db, first) == ("superseded", "superseded_by_version")
    assert record.skills(db, state="active") == []
    assert [(r["skill_id"], r["trigger_word"], r["state"]) for r in record.reviews(db)] == [
        (second, "live_failure", "due")]


def test_an_owner_promoted_version_without_trials_returns(tried):
    db, clock, tested = tried
    first = waiting(db, clock, body_of(db, tested, 1))
    skills.promote(db, first, clock())
    second = waiting(db, clock, body_of(db, tested, 2))
    skills.promote(db, second, clock())
    assert fail_twice(db, clock, second)["restored"] == first


def test_the_body_that_failed_is_passed_over_for_an_earlier_other_one(tried):
    db, clock, first = tried
    skills.promote(db, first, clock())
    failing = body_of(db, first, 1)
    second = waiting(db, clock, failing)
    skills.promote(db, second, clock())
    third = waiting(db, clock, failing, again=True)
    skills.promote(db, third, clock())
    assert record.skill(db, second)["body_digest"] == record.skill(db, third)["body_digest"]
    assert fail_twice(db, clock, third)["restored"] == first
    assert state(db, second)[0] == "superseded"


def test_a_body_that_failed_before_does_not_return_by_its_earlier_version(tried):
    """Version 2 has the body of version 3, which failed; version 4 fails too: version 1 is what is left."""
    db, clock, first = tried
    skills.promote(db, first, clock())
    failing = body_of(db, first, 1)
    second = waiting(db, clock, failing)
    skills.promote(db, second, clock())
    third = waiting(db, clock, failing, again=True)
    skills.promote(db, third, clock())
    skills.demote(db, third, clock(), reason="live_failure")
    fourth = waiting(db, clock, body_of(db, first, 2))
    skills.promote(db, fourth, clock())
    assert fail_twice(db, clock, fourth)["restored"] == first


@pytest.mark.parametrize("why", ["undone", "a lesson taken back", "a lesson gone"])
def test_a_version_the_owner_took_back_or_whose_lesson_is_gone_does_not_return(tried, why):
    db, clock, first = tried
    if why == "a lesson gone":
        body = body_of(db, first, 1)
        first = waiting(db, clock, dict(body, sources=[*body["sources"], "ne_" + "9" * 32]))
    skills.promote(db, first, clock())
    second = waiting(db, clock, body_of(db, first, 2))
    skills.promote(db, second, clock())
    row = record.skill(db, first)
    if why == "undone":
        gate.refuse(db, f"contract.{skills.contract_of(row)}")
    elif why == "a lesson taken back":
        gate.refuse(db, f"skill.{row['lineage']}.{row['body']['sources'][0]}")
    db.commit()
    assert fail_twice(db, clock, second) == {"demoted": True, "restored": None}


def test_the_owners_rollback_goes_back_as_before_whatever_the_trials_say(tried):
    db, clock, tested = tried
    first = waiting(db, clock, body_of(db, tested, 1))
    by_the_old_gate(db, clock, first)
    second = waiting(db, clock, body_of(db, tested, 1), again=True)
    skills.promote(db, second, clock())
    assert skills.rollback(db, second, clock()) == {"rolled_back": second, "restored": first}
    assert state(db, first) == ("active", "restored_by_rollback") and record.reviews(db) == []


# ---- a retired body proposed again ---------------------------------------------------------------------------------------

def retired(db, clock, skill_id, reason):
    if reason == "review":
        record.move_skill(db, skill_id, "active", "quarantined", "review", clock())
        record.move_skill(db, skill_id, "quarantined", "retired", "review", clock())
    else:
        record.move_skill(db, skill_id, "active", "retired", reason, clock())


@pytest.mark.parametrize("reason", ["consolidated", "obsolete", "review"])
def test_a_body_retired_by_a_review_returns_as_a_new_candidate_with_its_own_trials(tried, reason):
    db, clock, first = tried
    skills.promote_validated(db, clock(), VALIDATED)
    retired(db, clock, first, reason)
    row = record.skill(db, first)
    out = skills.induce(db, row["intent_class"], row["env_class"], clock(), config.NervousConfig())
    assert out["word"] == "induced" and out["skill"] != first and out["version"] == 2
    again = record.skill(db, out["skill"])
    assert (again["state"], again["reason"], again["trials_passed"]) == ("proposed", "recovered", 0)
    assert again["body_digest"] == row["body_digest"] and state(db, first) == ("retired", reason)
    assert skills.propose(db, body_of(db, first), clock()) is None                      # it waits already
    record.move_skill(db, again["id"], "proposed", "eligible", "trials_passed", clock())
    with pytest.raises(Conflict, match="no_sandbox_trials"):
        skills.promote(db, again["id"], clock(), by="validated")


ENDS = {
    "retired by the owner": lambda db, clock, s: skills.retire(db, s, clock()),
    "rolled back by the owner": lambda db, clock, s: skills.rollback(db, s, clock()),
    "undone by the owner": lambda db, clock, s: gate.undo(db, s, clock()),
    "failed in use": lambda db, clock, s: fail_twice(db, clock, s),
    "unused": lambda db, clock, s: retired(db, clock, s, "decayed"),
}


@pytest.mark.parametrize("end", sorted(ENDS))
def test_a_body_that_ended_any_other_way_is_never_proposed_again(tried, end):
    db, clock, first = tried
    skills.promote_validated(db, clock(), VALIDATED)
    ENDS[end](db, clock, first)
    assert state(db, first)[0] in ("retired", "rolled_back")
    assert skills.propose(db, body_of(db, first), clock()) is None
    assert len(record.skills(db)) == 1


@pytest.mark.parametrize("end", ["retired by the owner", "rolled back by the owner", "undone by the owner"])
def test_a_body_consolidated_into_a_skill_the_owner_ended_does_not_return(tried, end):
    db, clock, first = tried
    skills.promote_validated(db, clock(), VALIDATED)
    keeper = waiting(db, clock, body_of(db, first), lineage="f" * 16)
    skills.promote(db, keeper, clock())
    retired(db, clock, first, "consolidated")
    ENDS[end](db, clock, keeper)
    assert skills.propose(db, body_of(db, first), clock()) is None


def test_no_body_returns_to_a_lineage_the_owner_undid(tried):
    db, clock, first = tried
    skills.promote_validated(db, clock(), VALIDATED)
    retired(db, clock, first, "consolidated")
    second = waiting(db, clock, body_of(db, first, 1))
    skills.promote(db, second, clock())
    gate.undo(db, second, clock())
    assert skills.propose(db, body_of(db, first), clock()) is None
