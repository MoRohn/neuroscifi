"""The validated gate promotes a skill only on trials that ran (CONTINUAL L5): as many passed sandbox executions as the
settings' `trial_variants`, counted from the trial rows in the transaction that promotes. A skill that is eligible on
replays alone, whatever its evidence says of itself, waits for the owner, whose own promotion is not held to this. A
skill with no source is not known to be drawn from home."""
import pytest

from neuroscifi.instance.errors import Conflict
from neuroscifi.nervous import config, consolidate, record, skills, trials

from nervous_skillkit import Clock, episodes_then_induce, rename, tried_and_settled, world

LOWERED = config.NervousConfig(promotion="validated", promotion_floor=0.60, skill_k=9)


@pytest.fixture
def place(tmp_path):
    db, path, ws = world(tmp_path)
    yield db, path, ws, Clock()
    db.close()


def counted(db, skill_id, kind):
    return sum(t["kind"] == kind and t["passed"] for t in record.trials(db, skill_id))


def replayed_only(place):
    """18 verified renames under an owner-lowered floor and a larger `skill_k`: 6 held back, 6 replays, no sandbox."""
    db, path, ws, clock = place
    with record.transaction(db):
        config.write_row(db, LOWERED, clock(), by="owner_cli")
    for n in range(18):
        action = rename(db, path, ws, f"a{n}.txt", f"b{n}.txt", clock=clock)[1]
        assert action["outcome"] == "verified"
    ep = record.episode(db, action["episode"])
    out = skills.induce(db, ep["intent_class"], ep["env_class"], clock(), LOWERED)
    assert out["word"] == "induced", out
    settled = trials.evaluate(db, out["skill"], clock(), cfg=LOWERED, db_path=path)
    assert settled["state"] == "eligible"
    assert (counted(db, out["skill"], "replay"), counted(db, out["skill"], "sandbox")) == (6, 0)
    return out["skill"]


def test_replays_alone_never_pass_the_validated_gate(place):
    """On 05ee925e this skill was active after 6 replays and no execution."""
    db, path, _ws, clock = place
    skill_id = replayed_only(place)
    assert not (record.skill(db, skill_id)["evidence"] or {}).get("replay_only")    # its evidence does not say so
    assert skills.promote_validated(db, clock(), LOWERED) == []
    with pytest.raises(Conflict, match="^no_sandbox_trials:"):
        skills.promote(db, skill_id, clock(), by="validated")
    clock.advance(60)
    rec = consolidate.run_pass(db, clock(), consolidate.Budget(30, None), parts=("promote",), db_path=path)
    assert rec["parts"]["promote"] == {"promoted": 0}                               # the night's own caller too
    assert record.skill(db, skill_id)["state"] == "eligible"


def test_the_owner_may_adopt_what_the_gate_does_not(place):
    db, _path, _ws, clock = place
    skill_id = replayed_only(place)
    assert skills.promote(db, skill_id, clock())["active"] == skill_id
    row = record.skill(db, skill_id)
    assert (row["state"], row["reason"]) == ("active", "owner")


def test_only_passed_sandbox_runs_count_and_as_many_as_the_settings_ask(place):
    db, _path, _ws, clock = place
    skill_id = replayed_only(place)
    need = LOWERED.trial_variants
    for _ in range(need - 1):
        record.add_trial(db, skill_id, "sandbox", "sandbox", True, None, {}, clock())
    record.add_trial(db, skill_id, "sandbox", "sandbox", False, 1, {}, clock())
    assert skills.promote_validated(db, clock(), LOWERED) == []
    record.add_trial(db, skill_id, "sandbox", "sandbox", True, None, {}, clock())
    assert skills.promote_validated(db, clock(), LOWERED) == [skill_id]
    assert record.skill(db, skill_id)["reason"] == "validated"


def test_another_skills_and_an_older_versions_runs_do_not_count(place):
    db, _path, _ws, clock = place
    skill_id = replayed_only(place)
    body = record.skill(db, skill_id)["body"]
    newer = skills.propose(db, dict(body, post=body["post"][:1]), clock())                  # the next version
    other = skills.propose(db, dict(body, intent_class="a" * 16), clock())                  # another lineage
    assert record.skill(db, newer)["lineage"] == record.skill(db, skill_id)["lineage"] != record.skill(db, other)["lineage"]
    record.move_skill(db, newer, "proposed", "eligible", "trials_passed", clock())
    for owner in (skill_id, other):
        for _ in range(LOWERED.trial_variants):
            record.add_trial(db, owner, "sandbox", "sandbox", True, None, {}, clock())
    with pytest.raises(Conflict, match="^no_sandbox_trials:.* passed 0 of"):
        skills.promote(db, newer, clock(), by="validated")
    assert skills.promote_validated(db, clock(), LOWERED) == [skill_id]                     # its own runs count for it
    assert record.skill(db, newer)["state"] == "eligible"


def test_a_skill_tried_in_the_sandbox_is_promoted_under_the_shipped_figures(place):
    db, path, ws, clock = place
    out, _ = episodes_then_induce(db, path, ws, clock)
    assert tried_and_settled(db, path, out["skill"], clock)["state"] == "eligible"
    assert skills.promote_validated(db, clock(), config.NervousConfig(promotion="validated")) == [out["skill"]]


def test_a_skill_without_a_source_waits_for_the_owner(place):
    db, path, ws, clock = place
    out, _ = episodes_then_induce(db, path, ws, clock)
    skill_id = out["skill"]
    assert tried_and_settled(db, path, skill_id, clock)["state"] == "eligible"
    assert skills.home_only(db, record.skill(db, skill_id))
    db.execute("DELETE FROM nervous_refs WHERE owner_kind='skill' AND owner_id=? AND kind='episode'", (skill_id,))
    assert not skills.home_only(db, record.skill(db, skill_id))
    assert skills.promote_validated(db, clock(), config.NervousConfig(promotion="validated")) == []
    with pytest.raises(Conflict, match="only the owner promotes it"):
        skills.promote(db, skill_id, clock(), by="validated")
    assert skills.promote(db, skill_id, clock())["active"] == skill_id
