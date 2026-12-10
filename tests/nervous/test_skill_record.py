"""nervous/record.py's writers of schema 31 (NERVOUS wave W3, lane N9): a skill is written `proposed` with its source
references, moves only along vocab.SKILL_TRANSITIONS by compare-and-set, its counts only rise and a trial is counted on
its skill in the same write; a promotion's ledger row is `nervous.procedural` at level 3; regulation's policy writers
(lane N10's) keep one policy in force per field and settle it once."""
import pytest

from neuroscifi.instance import store
from neuroscifi.instance.errors import Conflict, ValidationError
from neuroscifi.nervous import record, vocab

from nervous_testkit import T0, individual
from test_nervous_schema_30 import CLASS, EPISODE, episode_row, task_row


@pytest.fixture
def db(tmp_path):
    db, _ = individual(tmp_path)
    with store.write(db):
        db.execute(*task_row())
        db.execute(*episode_row())
    yield db
    db.close()


def new_skill(db, version=1, lineage=CLASS):
    row = {"lineage": lineage, "version": version, "environment": "files", "env_class": CLASS, "intent_class": CLASS,
           "verbs": ["organize"], "body": {"schema": "nsf.nervous.skill/1", "steps": []}, "body_digest": "e" * 64,
           "support": 2, "origin_device": "home"}
    return record.add_skill(db, row, [EPISODE], T0)


def test_a_new_skill_is_proposed_with_its_sources(db):
    skill_id = new_skill(db)
    row = record.skill(db, skill_id)
    assert (row["state"], row["reason"], row["version"], row["body"]["schema"]) == \
        ("proposed", "induced", 1, "nsf.nervous.skill/1")
    assert record.skill_sources(db, skill_id) == [EPISODE]
    assert [s["id"] for s in record.skills(db, state="proposed")] == [skill_id]
    with pytest.raises(ValidationError):
        record.add_skill(db, {"lineage": CLASS}, [EPISODE], T0)
    with pytest.raises(ValidationError):
        record.add_skill(db, dict(record.skill(db, skill_id), id=None), [], T0)


def test_moves_follow_the_table_by_compare_and_set(db):
    skill_id = new_skill(db)
    with pytest.raises(ValidationError):
        record.move_skill(db, skill_id, "proposed", "active", "owner", T0 + 1)          # not a move of the table
    with pytest.raises(ValidationError):
        record.move_skill(db, skill_id, "proposed", "eligible", "owner", T0 + 1)        # the right pair, wrong reason
    record.move_skill(db, skill_id, "proposed", "eligible", "trials_passed", T0 + 1)
    with pytest.raises(Conflict):
        record.move_skill(db, skill_id, "proposed", "eligible", "trials_passed", T0 + 2)   # another writer was first
    ledger = record.add_ledger(db, change="skill v1", evidence={"trials": 16}, decision="retain", decided_by="owner",
                               now=T0 + 3)
    record.move_skill(db, skill_id, "eligible", "active", "owner", T0 + 3, ledger_id=ledger)
    row = record.skill(db, skill_id)
    assert (row["state"], row["reason"], row["ledger_id"], row["state_at"]) == ("active", "owner", ledger, T0 + 3)
    assert db.execute("SELECT capability, level, decision, decided_by FROM improvement_ledger WHERE id=?",
                      (ledger,)).fetchone() == ("nervous.procedural", 3, "retain", "owner")
    assert ("eligible", "active", "owner") in vocab.SKILL_TRANSITIONS


def test_trials_count_on_their_skill_in_one_write(db):
    skill_id = new_skill(db)
    record.add_trial(db, skill_id, "replay", EPISODE, True, None, {"steps": 1}, T0 + 1)
    record.add_trial(db, skill_id, "sandbox", "sandbox", False, 2, {"steps": 2, "collateral": 1}, T0 + 2)
    record.add_trial(db, skill_id, "regression", EPISODE, True, None, {"steps": 1}, T0 + 3)
    record.add_trial(db, skill_id, "regression", EPISODE, False, 1, {"steps": 1}, T0 + 4)
    row = record.skill(db, skill_id)
    assert (row["trials_passed"], row["trials_failed"], row["regressions_failed"]) == (1, 1, 1)
    assert [(t["kind"], t["passed"], t["failed_step"]) for t in record.trials(db, skill_id)] == \
        [("replay", 1, None), ("sandbox", 0, 2), ("regression", 1, None), ("regression", 0, 1)]
    record.count_skill(db, skill_id, T0 + 5, add={"live_failed": 1}, streak=1, lower=0.5, evidence={"n": 2})
    row = record.skill(db, skill_id)
    assert (row["live_failed"], row["live_streak_failed"], row["lower"], row["evidence"]) == (1, 1, 0.5, {"n": 2})
    with pytest.raises(ValidationError):
        record.count_skill(db, skill_id, T0 + 6, add={"live_failed": -1})
    with pytest.raises(ValidationError):
        record.add_trial(db, skill_id, "guess", EPISODE, True, None, {}, T0)


def policy(db, **kw):
    spec = {"field": "skill_k", "before": 3, "after": 4, "signal": {"share": 0.25}, "guard": "skill_live_failure_rate",
            "measured_before": 0.1, "window_days": 14, "by": "regulation", "now": T0} | kw
    return record.add_policy(db, **spec)


def test_one_policy_in_force_per_field_settled_once(db):
    first = policy(db)
    assert record.policy(db, first)["state"] == "in_force" and record.policy(db, first)["after"] == 4
    with pytest.raises(Conflict):
        policy(db, now=T0 + 1)
    second = policy(db, before=4, after=5, now=T0 + 2, supersede=True)
    assert (record.policy(db, first)["state"], record.policy(db, first)["settled_at"]) == ("superseded", T0 + 2)
    record.settle_policy(db, second, "kept", T0 + 3, measured_after=0.05)
    row = record.policy(db, second)
    assert (row["state"], row["measured_after"], row["settled_at"]) == ("kept", 0.05, T0 + 3)
    with pytest.raises(Conflict):
        record.settle_policy(db, second, "reverted", T0 + 4)
    with pytest.raises(ValidationError):
        record.settle_policy(db, second, "in_force", T0 + 4)
    with pytest.raises(ValidationError):
        policy(db, field="max_steps")
    assert [p["id"] for p in record.policies(db, field="skill_k")] == [second, first]
    assert [p["id"] for p in record.policies(db, state="kept")] == [second]
