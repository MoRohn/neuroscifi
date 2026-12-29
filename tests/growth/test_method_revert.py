"""A changed way of learning is watched: a failure that comes later, of what was learned under it, takes it back."""
import pytest

import growthkit as kit
import methodkit as mk
from neuroscifi.growth import forecasts, loop, methods
from neuroscifi.growth import store as growth
from neuroscifi.instance import checkpoints, learning_gate as gate, store

DAY = kit.DAY


@pytest.fixture
def p(tmp_path, monkeypatch):
    p = mk.Profile(tmp_path / "i.sqlite")
    mk.plant(monkeypatch)
    version = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    mk.history(p, mk.VARIANTS, version)
    p.advance()
    p.base, p.made = version, methods.versions(p.db, *mk.VARIANTS)[-1]["id"]
    assert p.rule(mk.VARIANTS) == "edge_first"
    yield p
    p.db.close()


def learned(p, n=900):
    """A skill in use that was made with the changed way."""
    return mk.skill(p, n, made=p.now, state="active", reason="validated", good=2, slot=mk.VARIANTS, version=p.made)


def fails(p, sid):
    kit.write(p.db, "UPDATE nervous_skills SET state='rolled_back', reason='live_failure', live_failed=2, state_at=?, "
                    "updated_at=? WHERE id=?", (p.now, p.now, sid))


def test_a_delayed_failure_takes_it_back_and_opens_reviews_of_what_was_learned_under_it(p, monkeypatch):
    p.now += DAY
    one, other = learned(p), learned(p, 901)
    before = mk.skill(p, 902, made=p.now, state="active", reason="validated", slot=mk.VARIANTS, version=p.base)
    p.now += DAY
    fails(p, one)
    loop.note(p.db, p.now)
    assert methods.active(p.db, *mk.VARIANTS, p.now)[:2] == (p.base, "seeded")
    held = methods.get(p.db, p.made)
    assert held["state"] == "reverted" and growth.refs(p.db, "method", p.made, "against") == [("against", "skill", one)]
    reverted = [r for r in p.reviews() if r[1] == "method_reverted"]
    assert reverted == [(other, "method_reverted", "due")] and before not in {r[0] for r in reverted}
    assert [o["state"] for o in p.changes] == ["lapsed"]
    assert [f["outcome"] for f in forecasts.forecasts(p.db, kind="method_effect")] == ["hit", "failed"]
    assert p.db.execute("SELECT decision, decided_by FROM improvement_ledger ORDER BY id").fetchall() == [
        ("retain", "gate"), ("revert", "gate")]


def test_with_the_switch_off_a_delayed_failure_still_takes_it_back_and_starts_nothing_new(p):
    from neuroscifi.growth import queue

    p.now += DAY
    one, other = learned(p), learned(p, 901)
    mk.history(p, mk.VARIANTS, p.base, at=p.now - 2 * DAY)              # (reason enough for another change, were it on)
    charged = p.db.execute("SELECT sum(method_used) FROM nervous_trial_days").fetchone()
    p.now += DAY
    fails(p, one)
    p.advance(methods=False)
    assert p.rule(mk.VARIANTS) == "seeded" and methods.get(p.db, p.made)["state"] == "reverted"
    assert (other, "method_reverted") in {r[:2] for r in p.reviews()}
    assert [o["state"] for o in p.changes] == ["lapsed"]
    p.days(3, methods=False)
    assert len(p.changes) == 1 and not queue.steps(p.db, state="queued")
    assert len([v for v in methods.versions(p.db) if v["parent"]]) == 1
    assert p.db.execute("SELECT sum(method_used) FROM nervous_trial_days").fetchone() == charged


def test_with_the_switch_off_the_watch_ends_as_it_does_with_it_on(p):
    p.days(15, methods=False)
    assert p.rule(mk.VARIANTS) == "edge_first" and [o["state"] for o in p.changes] == ["retained"]


def test_a_failure_of_what_was_made_before_or_by_the_way_before_does_not(p):
    p.now += DAY
    old = mk.skill(p, 903, made=p.now, state="active", reason="validated", slot=mk.VARIANTS, version=p.base)
    fails(p, old)
    late = learned(p)
    kit.write(p.db, "UPDATE nervous_skills SET live_passed=9 WHERE id=?", (late,))
    fails(p, late)                                      # after nine good uses: no trial could have been blamed for it
    loop.note(p.db, p.now)
    assert p.rule(mk.VARIANTS) == "edge_first"


def test_a_failure_long_after_still_takes_it_back_when_the_skill_was_made_in_the_watched_time(p):
    p.now += 13 * DAY
    sid = learned(p)
    p.now += 30 * DAY
    loop.note(p.db, p.now)
    assert [o["state"] for o in p.changes] == ["retained"] and p.rule(mk.VARIANTS) == "edge_first"
    fails(p, sid)
    loop.note(p.db, p.now)
    assert p.rule(mk.VARIANTS) == "seeded" and [o["state"] for o in p.changes] == ["lapsed"]


def test_one_failure_of_what_was_made_later_is_a_loss_like_any_other(p):
    p.now += 20 * DAY
    fails(p, learned(p))
    loop.note(p.db, p.now)
    assert p.rule(mk.VARIANTS) == "edge_first"


def test_what_was_taken_back_returns_only_on_new_evidence(p):
    p.now += DAY
    fails(p, learned(p))
    p.advance()
    assert p.rule(mk.VARIANTS) == "seeded"
    p.days(40)
    assert p.rule(mk.VARIANTS) == "seeded"
    mk.history(p, mk.VARIANTS, p.base, at=p.now - 2 * DAY)
    p.advance()
    assert p.states(mk.VARIANTS) == [("seeded", "superseded"), ("edge_first", "reverted"), ("edge_first", "adopted")]


def test_two_taken_back_in_a_month_pause_the_loop_for_a_month(p):
    p.now += DAY
    fails(p, learned(p))
    p.advance()
    mk.history(p, mk.VARIANTS, p.base, at=p.now - DAY)
    p.advance()
    p.made = methods.versions(p.db, *mk.VARIANTS)[-1]["id"]
    p.now += DAY
    fails(p, learned(p, 950))
    p.advance()
    assert p.rule(mk.VARIANTS) == "seeded"
    p.days(5)
    mk.history(p, mk.VARIANTS, p.base, at=p.now - DAY)
    p.days(20)
    assert p.rule(mk.VARIANTS) == "seeded" and loop.propose(p.db, p.now) is None
    mk.history(p, mk.VARIANTS, p.base, at=p.now - DAY)
    p.days(6)
    assert p.rule(mk.VARIANTS) == "edge_first"


def test_the_owners_undo_holds_in_a_restored_copy(p, tmp_path):
    archived = checkpoints.create(p.db, p.path, tmp_path / "cps", p.now + 1)["id"]
    gate.undo(p.db, p.made, p.now + 2)
    checkpoints.restore(p.db, archived, tmp_path / "copy.sqlite", p.now + 3)
    p.db.close()
    p.db, p.path = store.open_existing(tmp_path / "copy.sqlite"), tmp_path / "copy.sqlite"
    p.now += DAY
    mk.history(p, mk.VARIANTS, p.base, at=p.now - 2 * DAY)
    p.days(20)
    assert p.rule(mk.VARIANTS) == "seeded" and len([v for v in methods.versions(p.db) if v["parent"]]) == 1


def test_a_version_turned_down_and_its_spent_cases_stay_so_in_a_restored_copy(p, tmp_path):
    archived = checkpoints.create(p.db, p.path, tmp_path / "cps", p.now + 1)["id"]
    spent = growth.refs(p.db, "method", p.made, "subject")
    p.now += DAY
    fails(p, learned(p))
    loop.note(p.db, p.now)
    checkpoints.restore(p.db, archived, tmp_path / "copy.sqlite", p.now + 3)
    copy = store.open_existing(tmp_path / "copy.sqlite")
    try:
        assert methods.active(copy, *mk.VARIANTS, p.now)[1] == "seeded" and methods.get(copy, p.made)["state"] == "reverted"
        assert growth.refs(copy, "method", p.made, "subject") == spent and loop.propose(copy, p.now) is None
    finally:
        copy.close()
