"""growth/methods.py: the versions of each way of learning. One in force per slot, adopted and reverted with a ledger
row, and a proposal turned down on some cases not made again on them."""
import sqlite3

import pytest

import growthkit as kit
from growthkit import T0
from neuroscifi.growth import methods, vocab
from neuroscifi.instance.errors import Conflict, NotFound, ValidationError

SLOT = ("development", "cover")
BASIS, LATER = "1" * 32, "2" * 32
DESIGN = {"trials": 12, "seed": 7}


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "i.sqlite")
    yield db
    db.close()


def challenge(db, rule="fewest_components", params=None, basis=BASIS):
    return methods.challenge(db, *SLOT, rule, params or {}, basis=basis, design=DESIGN, now=T0)


def states(db):
    return {v["rule"]: v["state"] for v in methods.versions(db, *SLOT)}


def test_every_slot_starts_at_its_baseline_written_on_the_first_read(db):
    assert methods.versions(db) == []
    for (stage, slot), rules in vocab.SLOTS.items():
        mid, rule, params = methods.active(db, stage, slot, T0)
        assert (rule, params) == (rules[0], {}) and methods.active(db, stage, slot, T0 + 9)[0] == mid
    assert {(v["stage"], v["slot"]) for v in methods.versions(db)} == set(vocab.SLOTS)
    for bad in (("development", "rank"), ("dreaming", "cover")):
        with pytest.raises(ValidationError):
            methods.active(db, *bad, T0)
    with pytest.raises(sqlite3.IntegrityError):               # one in force per slot
        kit.write(db, "INSERT INTO growth_methods(id, stage, slot, rule, state, basis, created_at, state_at) "
                      "VALUES(?, 'development', 'cover', 'most_used', 'adopted', ?, ?, ?)", ("gm_" + "1" * 32, BASIS, T0, T0))


def test_an_adopted_version_takes_the_slot_and_a_revert_gives_it_back(db):
    base = methods.active(db, *SLOT, T0)[0]
    mid = challenge(db)
    assert methods.active(db, *SLOT, T0)[0] == base and methods.get(db, mid)["parent"] == base
    row = methods.adopt(db, mid, {"wins": 9, "losses": 2}, T0 + 1)
    assert methods.active(db, *SLOT, T0)[:2] == (mid, "fewest_components")
    assert states(db) == {"goal_order": "superseded", "fewest_components": "adopted"}
    back = methods.revert(db, mid, {"verified_drop": 0.1}, T0 + 2)
    assert methods.active(db, *SLOT, T0)[0] == base
    assert states(db) == {"goal_order": "adopted", "fewest_components": "reverted"}
    assert db.execute("SELECT id, capability, level, change, decision, decided_by FROM improvement_ledger ORDER BY id"
                      ).fetchall() == [(row, "growth.development.cover", 3, "fewest_components", "retain", "gate"),
                                       (back, "growth.development.cover", 3, "fewest_components", "revert", "gate")]
    assert methods.get(db, mid)["ledger_id"] == back


def test_a_version_retained_leaves_again_on_a_later_live_failure_and_nothing_brings_it_back(db):
    mid = challenge(db)
    methods.adopt(db, mid, {}, T0 + 1)
    methods.revert(db, mid, {}, T0 + 90 * kit.DAY)
    for refused in (lambda: methods.adopt(db, mid, {}, T0), lambda: methods.reject(db, mid, {}, T0),
                    lambda: methods.revert(db, mid, {}, T0)):
        with pytest.raises(Conflict):
            refused()
    assert states(db)["fewest_components"] == "reverted"


def test_the_moves_of_a_version(db):
    refused = 0
    for n, old in enumerate(vocab.METHOD_STATES):
        for m, new in enumerate(vocab.METHOD_STATES):
            if old == new:
                continue
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO growth_methods(id, stage, slot, rule, state, basis, created_at, state_at) "
                       "VALUES(?, 'development', 'cover', 'most_used', ?, ?, ?, ?)",
                       ("gm_" + f"{n * 10 + m:032x}", old, BASIS, T0, T0))
            try:
                db.execute("UPDATE growth_methods SET state=?", (new,))
                assert (old, new) in vocab.METHOD_TRANSITIONS
            except sqlite3.IntegrityError:
                refused += 1
                assert (old, new) not in vocab.METHOD_TRANSITIONS
            db.execute("ROLLBACK")
    assert refused == 30 - len(vocab.METHOD_TRANSITIONS)


def test_the_same_proposal_on_the_same_cases_is_refused_whatever_became_of_it(db):
    mid = challenge(db, params={"floor": 0.1})
    methods.reject(db, mid, {"wins": 1}, T0 + 1)
    with pytest.raises(Conflict):
        challenge(db, params={"floor": 0.1})
    assert challenge(db, params={"floor": 0.2}) and challenge(db, params={"floor": 0.1}, basis=LATER)
    with pytest.raises(ValidationError):
        challenge(db, rule="write_better_code")
    with pytest.raises(sqlite3.IntegrityError):
        challenge(db, params={"why": "It felt better"})
    with pytest.raises(sqlite3.IntegrityError, match="never rewritten"):
        kit.write(db, "UPDATE growth_methods SET rule='most_used' WHERE id=?", (mid,))


def test_a_skill_names_the_versions_that_made_it(db):
    kit.skill(db, 1)
    mid = methods.active(db, *SLOT, T0)[0]
    methods.link(db, kit.skill_id(1), *SLOT, mid)
    assert methods.links(db, method_id=mid) == [(kit.skill_id(1), *SLOT, mid)] == methods.links(db, skill_id=kit.skill_id(1))
    with pytest.raises(sqlite3.IntegrityError):
        methods.link(db, kit.skill_id(1), *SLOT, challenge(db))
    with pytest.raises(NotFound):
        methods.adopt(db, "gm_" + "9" * 32, {}, T0)
