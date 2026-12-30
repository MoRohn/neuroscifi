"""A worker that dies, or sleeps past its lease, anywhere in the chain: the next one finishes it, and no trial, charge or
promotion is written twice."""
from contextlib import contextmanager

import chainkit as ck
from chainkit import Killed
from neuroscifi.instance import store
from neuroscifi.nervous import trials

OTHER = "h:2:2:other"


def test_a_worker_killed_before_any_of_its_writes_leaves_a_chain_the_next_one_finishes_once(tmp_path, monkeypatch):
    """Every write transaction of the whole chain, in turn. (Killed inside one, it rolls back: the same as before it.)"""
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    template = tmp_path / "template.sqlite3"
    world.copy(template)
    real, count = store.write, [0, None]

    @contextmanager
    def write(db):
        if count[0] == count[1]:
            raise Killed()
        count[0] += 1
        with real(db):
            yield db
    monkeypatch.setattr(store, "write", write)
    start, mono = world.clock.t, world.machine.mono
    ck.advance(world)
    total = count[0]
    ck.in_use_once(world)
    assert total > 40                                                    # (plan, build, 15 trials, gate and the leases)
    for n in range(total):
        path = tmp_path / f"k{n}.sqlite3"
        path.write_bytes(template.read_bytes())
        world.reopen(path)
        world.clock.t, world.machine.mono = start, mono
        count[:] = [0, n]
        try:
            ck.advance(world)
        except Killed:
            pass
        else:
            raise AssertionError(f"write {n} was not reached")
        if world.db.in_transaction:
            world.db.rollback()
        count[1] = None
        world.machine.awake(600)                                         # past any lease
        ck.advance(world, holder=OTHER)
        ck.in_use_once(world)


def test_a_worker_suspended_past_its_lease_adds_no_trial_and_no_charge(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    real, ran = trials._run, []

    def overtaken(*args):
        out = real(*args)
        ran.append(1)
        if len(ran) == 5:                                       # between the fifth trial's run and its record
            world.machine.awake(600)
            other = store.open_existing(world.path)
            ck.advance(world, holder=OTHER, db=other)
            other.close()
            ran.append("resumed")
        return out
    monkeypatch.setattr(trials, "_run", overtaken)
    out = ck.advance(world)
    assert out["left"] is True and out["trials"] == 0           # what it had recorded was reported by the other
    assert ran[-1] == "resumed"                                 # and it ran nothing further
    ck.in_use_once(world)


def test_two_workers_at_once_share_one_queue_and_hold_a_step_each(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    real, seen = trials._run, []

    def meanwhile(*args):
        if not seen:                                            # Sleep's worker comes while Rest's holds the trial step
            seen.append(None)
            other = store.open_existing(world.path)
            seen.append(ck.advance(world, holder=OTHER, db=other, mode="sleep", owner_ref=ck.growthkit.CYCLE))
            other.close()
        return real(*args)
    monkeypatch.setattr(trials, "_run", meanwhile)
    ck.advance(world)
    assert seen[1]["steps"] == 0 and seen[1]["operations"] == 0
    ck.in_use_once(world)


def test_a_step_given_back_while_its_worker_slept_takes_nothing_more_from_it(tmp_path, monkeypatch):
    """The next worker has only put the step back in the queue; it has recorded nothing that would refuse the row."""
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    real, ran = trials._run, []

    def overtaken(*args):
        out = real(*args)
        ran.append(1)
        if len(ran) == 5:
            world.machine.awake(600)
            other = store.open_existing(world.path)
            ck.advance(world, holder=OTHER, db=other, left=0.0)
            other.close()
        return out
    monkeypatch.setattr(trials, "_run", overtaken)
    ck.advance(world)
    assert len(ran) == 5 and len(world.trials("sandbox")) == world.charged() == 4
    ck.advance(world, holder=OTHER)
    ck.in_use_once(world)
