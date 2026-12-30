"""growth/queue.py: one holder per step and per subject, every write fenced on the holder, intent before effect, and a
lease that ends on the monotonic clock of its boot only."""
from contextlib import closing
import sqlite3

import pytest

import growthkit as kit
from growthkit import BOOT, CYCLE, DAY, OWNER, PERIOD, SUBJECT, T0
from neuroscifi.growth import queue, vocab
from neuroscifi.growth import store as growth
from neuroscifi.instance import store
from neuroscifi.instance.errors import LostLease, NotFound, ValidationError
from neuroscifi.webcortex import services

OTHER = "h:2:2:sleep"


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "i.sqlite")
    kit.task(db, 1)
    yield db
    db.close()


@pytest.fixture
def oid(db):
    return kit.opportunity(db, [("episode", kit.episode_id(1))])


def test_the_same_step_is_queued_once(db, oid):
    first = queue.add(db, oid, "trial", 1, {"seed": 7}, T0)
    assert queue.add(db, oid, "trial", 1, {"seed": 7}, T0 + 9) == first
    assert queue.add(db, oid, "trial", 1, {"seed": 8}, T0) != first
    assert len(queue.steps(db, opportunity_id=oid)) == 2
    with pytest.raises(NotFound):
        queue.add(db, "go_" + "f" * 32, "trial", 1, {}, T0)
    for kind, seq, inputs in (("dream", 1, {}), ("trial", 0, {}), ("trial", True, {}), ("trial", 1, {"x": object()})):
        with pytest.raises(ValidationError):
            queue.add(db, oid, kind, seq, inputs, T0)


def test_two_workers_and_one_step(db, oid, tmp_path):
    step = queue.add(db, oid, "trial", 1, {}, T0)
    with closing(store.connect(tmp_path / "i.sqlite")) as other:
        assert kit.lease(db, step) is True
        assert kit.lease(other, step, OTHER) is False
        for write in (lambda: queue.intend(other, step, OTHER, {"n": 1}), lambda: queue.renew(other, step, OTHER, T0, 1),
                      lambda: queue.finish(other, step, OTHER, "done", now=T0), lambda: queue.release(other, step, OTHER),
                      lambda: queue.assert_held(other, step, OTHER)):
            with pytest.raises(LostLease):
                write()
    held = queue.get(db, step)
    assert (held["holder"], held["tries"], held["intent"], held["state"]) == (OWNER, 1, None, "leased")
    queue.assert_held(db, step, OWNER)


def test_a_second_step_of_a_leased_subject_is_busy_not_an_error(db, oid):
    one, two = (queue.add(db, oid, "trial", n, {}, T0, subject=SUBJECT) for n in (1, 2))
    free = queue.add(db, oid, "trial", 3, {}, T0, subject="d" * 16)
    assert kit.lease(db, one) is True
    assert kit.lease(db, two, OTHER) is False and queue.get(db, two)["state"] == "queued"
    assert kit.lease(db, free, OTHER) is True
    queue.finish(db, one, OWNER, "done", now=T0 + 1)
    assert kit.lease(db, two, OTHER) is True
    with pytest.raises(sqlite3.IntegrityError):               # (any other refusal of the file is not swallowed)
        kit.lease(db, queue.add(db, oid, "trial", 4, {}, T0), boot="not a boot id!")


def test_a_step_waits_for_its_time_and_not_past_it(db, oid):
    step = queue.add(db, oid, "trial", 1, {}, T0, not_before=T0 + 10, expires_at=T0 + 100)
    assert queue.ready(db, T0) == [] and kit.lease(db, step) is False
    assert [s["id"] for s in queue.ready(db, T0 + 10)] == [step]
    assert queue.expire(db, T0 + 99) == 0 and kit.lease(db, step, now=T0 + 100) is False
    assert queue.expire(db, T0 + 100) == 1 and queue.get(db, step)["state"] == "expired"


def test_the_moves_of_a_step(db, oid):
    """Every move of the table, and one refused from each state."""
    ways = {"queued": (), "leased": ("leased",), **{s: ("leased", s) for s in vocab.STEP_FINISHED}}
    n = 0
    for old, way in ways.items():
        for new in vocab.STEP_STATES:
            if old == new:
                continue
            n += 1
            step = queue.add(db, oid, "trial", n, {}, T0)
            for state in way:
                kit.lease(db, step) if state == "leased" else queue.finish(db, step, OWNER, state, now=T0)
            free = ("holder='', lease_until=NULL, lease_mono=NULL, lease_boot=NULL, owner_ref=NULL"
                    if new != "leased" else f"holder='x', lease_until=1, lease_mono=1, lease_boot='b', owner_ref='{PERIOD}'")
            done = T0 if new in vocab.STEP_FINISHED else None
            move = (f"UPDATE growth_steps SET state=?, {free}, finished_at=? WHERE id=?", (new, done, step))
            if (old, new) in vocab.STEP_TRANSITIONS:
                kit.write(db, *move)
                assert queue.get(db, step)["state"] == new
            else:
                with pytest.raises(sqlite3.IntegrityError):
                    kit.write(db, *move)


def test_a_lease_whose_time_has_passed_goes_back_and_its_worker_can_write_nothing(db, oid):
    step = queue.add(db, oid, "trial", 1, {}, T0)
    kit.lease(db, step, mono=100.0, ttl=120.0)
    assert queue.reclaim(db, 220.0, BOOT) == 0
    queue.renew(db, step, OWNER, T0 + 60, 160.0)
    assert queue.reclaim(db, 221.0, BOOT) == 0
    assert queue.reclaim(db, 281.0, BOOT) == 1
    held = queue.get(db, step)
    assert (held["state"], held["why"], held["holder"], held["lease_mono"], held["owner_ref"]) == \
        ("queued", "lost", "", None, None)
    assert kit.lease(db, step, OTHER) is True
    with pytest.raises(LostLease):
        queue.finish(db, step, OWNER, "done", effect={"n": 1}, now=T0)
    assert queue.get(db, step)["holder"] == OTHER and queue.get(db, step)["tries"] == 2


def test_a_lease_of_another_boot_or_of_a_dead_process_is_over(db, oid):
    one, two, three = (queue.add(db, oid, "trial", n, {}, T0) for n in (1, 2, 3))
    kit.lease(db, one, boot="boot-0")
    kit.lease(db, two, f"{services.host_digest()}:999999999:1:0")
    kit.lease(db, three)
    assert queue.reclaim(db, 101.0, BOOT) == 2
    assert [queue.get(db, s)["state"] for s in (one, two, three)] == ["queued", "queued", "leased"]


def test_release_then_take_again_keeps_the_intent_and_asks_for_the_probe(db, oid):
    step = queue.add(db, oid, "trial", 1, {}, T0)
    kit.lease(db, step)
    assert not queue.probe_needed(queue.get(db, step))
    queue.intend(db, step, OWNER, {"trial": "trial:nt_" + "1" * 32})
    queue.release(db, step, OWNER, not_before=T0 + 5, why="user_returned")
    assert kit.lease(db, step, OTHER, now=T0) is False
    assert kit.lease(db, step, OTHER, now=T0 + 5, mode="sleep", owner_ref=CYCLE, sleep_step="growth_rest") is True
    held = queue.get(db, step)
    assert held["intent"] == {"trial": "trial:nt_" + "1" * 32} and queue.probe_needed(held)
    assert held["sleep_step"] == "growth_rest" and held["why"] == "user_returned"


def test_a_crash_after_the_effect_and_before_its_commit_is_found_by_the_probe(db, oid):
    """The worker did its work, died before `finish`; whoever takes the step next is told to look first."""
    step = queue.add(db, oid, "induce", 1, {}, T0)
    kit.lease(db, step)
    queue.intend(db, step, OWNER, {"lineage": "a1"})
    with pytest.raises(KeyboardInterrupt), store.write(db):
        queue.finish(db, step, OWNER, "done", effect={"made": 1}, now=T0 + 1)
        raise KeyboardInterrupt
    assert queue.get(db, step)["effect"] is None
    assert queue.reclaim(db, 1000.0, BOOT) == 1 and kit.lease(db, step, OTHER, mono=1000.0)
    assert queue.probe_needed(queue.get(db, step))
    queue.finish(db, step, OTHER, "done", effect={"made": 1, "found": True}, cost={"seconds": 0.5}, now=T0 + 9)
    held = queue.get(db, step)
    assert not queue.probe_needed(held) and held["effect"]["found"] is True and held["cost"] == {"seconds": 0.5}
    with pytest.raises(sqlite3.IntegrityError):
        kit.write(db, "UPDATE growth_steps SET effect='{}' WHERE id=?", (step,))


def test_an_effect_without_an_intent_is_refused(db, oid):
    step = queue.add(db, oid, "trial", 1, {}, T0)
    kit.lease(db, step)
    with pytest.raises(sqlite3.IntegrityError):
        queue.finish(db, step, OWNER, "done", effect={"n": 1}, now=T0)
    with pytest.raises(sqlite3.IntegrityError):               # and no text of a request in either
        queue.intend(db, step, OWNER, {"said": "Move my letters"})
    assert queue.get(db, step)["state"] == "leased"


def test_a_clock_going_backwards_neither_ends_a_lease_nor_freezes_the_queue(db, oid):
    late = T0 + 400 * DAY
    leased = queue.add(db, oid, "trial", 1, {}, late)
    waiting = queue.add(db, oid, "trial", 2, {}, late, not_before=late + DAY, expires_at=late + 30 * DAY)
    kit.lease(db, leased, now=late, mono=100.0)
    assert queue.reclaim(db, 101.0, BOOT) == 0                 # the wall clock is not asked
    assert queue.ready(db, T0) == []
    assert queue.on_clock_break(db, T0) >= 1
    held = queue.get(db, waiting)
    assert (held["not_before"], held["expires_at"]) == (T0, T0) and queue.expire(db, T0) == 1
    queue.finish(db, leased, OWNER, "done", now=T0)            # (never before it was written)
    assert queue.get(db, leased)["finished_at"] == late
    fresh = queue.add(db, oid, "trial", 3, {}, T0)
    assert [s["id"] for s in queue.ready(db, T0)] == [fresh]


def test_a_withdrawn_opportunity_keeps_only_the_steps_that_were_done(db, oid):
    done, left = queue.add(db, oid, "plan", 1, {}, T0), queue.add(db, oid, "trial", 2, {}, T0)
    kit.lease(db, done)
    queue.finish(db, done, OWNER, "done", now=T0)
    kit.lease(db, left)
    assert queue.drop_unfinished(db, oid) == 1
    assert [s["id"] for s in queue.steps(db)] == [done]
    with pytest.raises(LostLease):                             # the worker of the other finds it gone
        queue.finish(db, left, OWNER, "done", now=T0)
    assert growth.get(db, oid) is not None


def test_a_step_that_failed_or_ran_out_of_time_is_kept_when_its_opportunity_is_withdrawn(db, oid):
    ended = {}
    for n, end in enumerate(("done", "failed", "cancelled", "expired"), 1):
        ended[queue.add(db, oid, "trial", n, {}, T0)] = end
    for step, end in ended.items():
        kit.lease(db, step)
        queue.finish(db, step, OWNER, end, why="no_room", now=T0 + 1)
    waiting = queue.add(db, oid, "trial", 5, {}, T0)
    assert queue.drop_unfinished(db, oid) == 1 and queue.get(db, waiting) is None
    assert {s["id"]: s["state"] for s in queue.steps(db)} == ended


def test_a_lease_names_its_holder_and_what_it_was_taken_for(db, oid):
    step = queue.add(db, oid, "trial", 1, {}, T0)
    for kw in ({"holder": ""}, {"mode": "dream"}, {"owner_ref": "task:7"}):
        with pytest.raises(ValidationError):
            kit.lease(db, step, **kw)
    with pytest.raises(sqlite3.IntegrityError):               # a Sleep step belongs to a cycle
        kit.lease(db, step, sleep_step="growth_rest")
