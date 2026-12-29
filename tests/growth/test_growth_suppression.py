"""growth/process.py, what stops: what was turned down, forgotten, undone or no longer permitted does not come back by a
retry, another finder or a new step."""
import pytest

import growthkit as kit
import processkit as pk
from growthkit import DAY, OWNER, T0
from neuroscifi.growth import forecasts, process, queue
from neuroscifi.growth import store as growth
from neuroscifi.instance import governance, learning_gate
from neuroscifi.instance.errors import Conflict, LostLease, ValidationError


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "i.sqlite")
    for n in (1, 2, 3):
        kit.task(db, n)
    kit.skill(db, 1, source=1, state="proposed", reason="induced")
    pk.grant(db)
    yield db
    db.close()


def state(db, oid):
    return growth.get(db, oid)["state"]


def forget(db, n):
    assert governance.forget_research(db, kit.task_id(n), T0 + 100)["status"] == "forgotten"


def test_what_was_turned_down_returns_only_on_a_reference_not_seen_before(db):
    first = pk.notice(db, 1).id
    pk.notice(db, 2)                                            # merged: seen, though the row began without it
    process.close(db, first, "rejected", "below_floor", T0 + 1)
    for again in ((1,), (2,), (2, 1)):
        assert pk.notice(db, *again, source="retry", now=T0 + 2) == (first, "suppressed")
    held = growth.get(db, first)
    assert (held["hold"], held["updated_at"]) == ("suppressed", T0 + 1) and process.queue_next(db, first, T0 + 3) is None
    second = pk.notice(db, 1, 3, now=T0 + 4)
    assert second.how == "new" and second.id != first
    process.close(db, second.id, "expired", "expired", T0 + 5)
    assert pk.notice(db, 2, now=T0 + 6).how == "suppressed"      # seen by the one before the last
    assert len(growth.opportunities(db)) == 2


def test_a_need_of_one_project_is_neither_joined_nor_held_back_by_anothers(db):
    kit.tag(db, "Harbour House", 1)
    kit.tag(db, "Allotment", 2)
    ours, theirs, standing = pk.notice(db, 1), pk.notice(db, 2), pk.notice(db, 3)
    assert [n.how for n in (ours, theirs, standing)] == ["new"] * 3
    assert pk.notice(db, 1, project="Harbour House", now=T0 + 1) == (ours.id, "merged")
    process.close(db, ours.id, "rejected", "below_floor", T0 + 2)
    assert pk.notice(db, 1, now=T0 + 3) == (ours.id, "suppressed")
    assert pk.notice(db, 2, now=T0 + 3) == (theirs.id, "merged") and pk.notice(db, 3) == (standing.id, "merged")
    with pytest.raises(ValidationError):
        pk.notice(db, 1, 3)


def test_forgotten_evidence_starts_and_joins_nothing(db):
    forget(db, 1)
    assert pk.notice(db, 1) == ("", "gone")
    oid = pk.notice(db, 1, 2).id
    assert growth.refs(db, "opportunity", oid) == [("evidence", "episode", kit.episode_id(2))]
    assert pk.notice(db, 1) == ("", "gone")
    kit.skill(db, 2, source=3)
    forget(db, 3)
    assert pk.notice(db, 2, kind="composite", components=(kit.skill_id(2),)) == ("", "gone")


def test_a_forget_stops_the_step_in_hand_and_no_retry_brings_it_back(db):
    oid = pk.notice(db, 2).id
    pk.to(db, oid, "planned")
    step = process.queue_next(db, oid, T0)
    made = []

    def work(step, renew):
        forget(db, 2)
        renew()
        made.append(step)
    with pytest.raises(LostLease):
        process.perform(db, step, OWNER, pk.clock, mode="rest", owner_ref=kit.PERIOD, intent=lambda s: {"n": 1},
                        probe=lambda s: None, work=work)
    assert made == [] and state(db, oid) == "withdrawn" and queue.get(db, step) is None
    assert {f["outcome"] for f in forecasts.forecasts(db)} == {"unknown"}       # by the forget itself
    process.recover(db, pk.clock())
    assert {f["outcome"] for f in forecasts.forecasts(db)} == {"unknown"}
    assert pk.lease(db, step) is None and process.queue_next(db, oid, T0 + 200) is None
    with pytest.raises(Conflict):
        process.queue_step(db, oid, "induce", T0 + 200)
    assert pk.notice(db, 2, now=T0 + 200) == ("", "gone")


def test_a_plan_that_names_a_forgotten_skill_is_withdrawn(db):
    kit.skill(db, 2, source=3)
    oid = pk.notice(db, 2).id
    pk.finish(db, process.queue_next(db, oid, T0), process.Result(plan=pk.plan(parents=["skill:" + kit.skill_id(2)])))
    assert process.sweep(db, T0) == {}
    forget(db, 3)
    assert state(db, oid) == "withdrawn" and queue.ready(db, T0 + 200) == []             # by the forget itself
    assert forecasts.forecasts(db, state="open") == [] and process.sweep(db, T0 + 101) == {}


@pytest.mark.parametrize("at", ["screened", "planned", "testing", "active", "retained"])
def test_a_grant_taken_back_withdraws_what_rests_on_it_and_a_new_one_revives_nothing(db, at):
    oid = pk.notice(db, 1).id
    process.queue_next(db, oid, T0)
    pk.to(db, oid, "active" if at == "retained" else at)
    if at == "retained":
        fid = kit.forecast(db, kind="hypothesis", check_word="delayed_success", opportunity_id=oid, now=T0 + 11)
        forecasts.resolve(db, fid, "hit", T0 + 12)
        process.answer_retention(db, oid, T0 + 13)
    left = process.queue_next(db, oid, T0 + 15)
    pk.revoke(db)
    assert process.sweep(db, T0 + 21) == {"withdrawn": 1}
    assert state(db, oid) == ("lapsed" if at == "retained" else "withdrawn")
    assert forecasts.forecasts(db, state="open") == [] and (left is None or queue.get(db, left) is None)
    pk.grant(db, 2)
    assert process.queue_next(db, oid, T0 + 30) is None
    assert pk.notice(db, 1, now=T0 + 30) == (oid, "suppressed")


def test_the_grant_is_asked_again_when_a_step_is_taken_and_an_expired_one_is_none(db):
    kit.write(db, "UPDATE nervous_grants SET revoked_at=?, revoked_by='owner_cli'", (T0,))
    pk.grant(db, 2, expires_at=T0 + 50)
    oid = pk.notice(db, 2).id
    pk.to(db, oid, "planned")
    step = process.queue_next(db, oid, T0 + 10)
    done = []
    run = dict(mode="rest", owner_ref=kit.PERIOD, intent=lambda s: {"n": 1}, probe=lambda s: None,
               work=lambda s, renew: done.append(s))
    assert process.perform(db, step, OWNER, lambda: pk.clock(T0 + 50), **run) == "revoked"
    assert done == [] and state(db, oid) == "withdrawn"
    assert process.perform(db, step, OWNER, lambda: pk.clock(T0 + 51), **run) == "busy"


def test_a_change_of_method_needs_no_grant(db):
    pk.revoke(db)
    oid = pk.notice(db, 1, kind="method", source="method").id
    assert process.queue_step(db, oid, "locate", T0 + 21) and process.sweep(db, T0 + 21) == {}


def test_a_procedure_the_owner_took_back_ends_what_names_it(db):
    oid = pk.notice(db, 2).id
    pk.to(db, oid, "active")
    kit.skill(db, 2, source=2)
    waiting = pk.notice(db, 2, kind="composite", components=(kit.skill_id(1), kit.skill_id(2))).id
    assert process.queue_next(db, waiting, T0 + 20)
    kit.write(db, "UPDATE nervous_skills SET state='rolled_back', reason='owner' WHERE id=?", (kit.skill_id(1),))
    db.execute("BEGIN IMMEDIATE")
    learning_gate.refuse(db, f"skill.{1:016x}")
    db.execute("COMMIT")
    assert process.sweep(db, T0 + 30) == {"withdrawn": 2}
    assert growth.get(db, waiting)["decision_reason"] == "undone" and state(db, oid) == "withdrawn"
    late = pk.notice(db, 3, kind="composite", components=(kit.skill_id(1),)).id
    assert process.queue_next(db, late, T0 + 31) is None and state(db, late) == "withdrawn"


def test_what_is_in_use_lapses_with_the_last_version_of_its_skill(db):
    oid = pk.notice(db, 2).id
    pk.to(db, oid, "active")
    assert process.sweep(db, T0 + 20) == {}
    kit.write(db, "UPDATE nervous_skills SET state='quarantined', reason='review' WHERE id=?", (kit.skill_id(1),))
    assert process.sweep(db, T0 + 21) == {"lapsed": 1} and state(db, oid) == "lapsed"


def test_a_plan_past_its_time_expires_and_its_unrun_choice_with_it(db):
    oid = pk.notice(db, 1).id
    pk.finish(db, process.queue_next(db, oid, T0), process.Result(plan=pk.plan(forecast=pk.FORECAST | {
        "expires_at": T0 + 60 * DAY})))
    need = process.foresee_need(db, kit.EFFECT, T0, opportunity_id=oid, **pk.FORECAST | {"expires_at": T0 + 60 * DAY})
    step = process.queue_next(db, oid, T0)
    assert process.sweep(db, T0 + 30 * DAY - 1) == {}
    assert process.sweep(db, T0 + 30 * DAY) == {"expired": 1}
    assert (state(db, oid), growth.get(db, oid)["decision"]) == ("expired", "expired") and queue.get(db, step) is None
    assert [f["outcome"] for f in forecasts.forecasts(db)] == ["expired", ""]
    assert process.request_seen(db, kit.EFFECT, T0 + 31 * DAY, ready=False) == [need]     # the need was still foreseen


def test_no_text_of_the_owners_reaches_a_row(db):
    import sqlite3
    oid = pk.notice(db, 1).id
    with pytest.raises(sqlite3.IntegrityError):
        process.close(db, oid, "rejected", "Move my letters", T0)
    with pytest.raises(sqlite3.IntegrityError):
        pk.notice(db, 1, effect_class="d" * 16, shape={"name": "My tax folder"})
    step = process.queue_next(db, oid, T0)
    with pytest.raises(sqlite3.IntegrityError):
        pk.finish(db, step, process.Result(plan=pk.plan(predicted={"said": "do my taxes"})))
    assert state(db, oid) == "screened"
