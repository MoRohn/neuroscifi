"""The learning gate's class for a way of learning (CONTINUAL L5, L19): a change is adopted only on an exact paired sign
test of at least 6 fixes to 0 breaks over enough sound and enough defective cases, is listed with its undo, and what the
owner undid stays undone, in a restored copy too."""
from contextlib import closing
from dataclasses import replace

import pytest

from neuroscifi.acceptance.continual import verdicts
from neuroscifi.growth import methods, vocab
from neuroscifi.instance import checkpoints, learning_gate as gate, store
from neuroscifi.instance.errors import Conflict, NotFound

T0 = 1_800_000_000.0
SLOT = ("development", "cover")
WON = {"fixes": 6, "breaks": 0, "lost_correct": 0, "sound": 6, "defective": 6, "unstable": 0, "cost_ratio": 1.0}


@pytest.fixture
def db(tmp_path):
    db = store.create(tmp_path / "individual.sqlite", T0)
    yield db
    db.close()


def challenger(db, rule="fewest_components", basis="1", **kw):
    return methods.challenge(db, *SLOT, rule, kw.get("params") or {}, basis=basis * 32, design={}, now=T0)


def asked(db, **figures):
    row = methods.get(db, challenger(db))
    return gate.tier(db, gate.method_change(db, row, WON | figures))


@pytest.mark.parametrize("fixes, breaks, chance", [
    (6, 0, 1 / 64), (5, 0, 1 / 32), (1, 0, 1 / 2), (0, 0, 1.0), (7, 1, 9 / 256), (3, 3, 42 / 64)])
def test_the_sign_test_is_the_exact_one(fixes, breaks, chance):
    """By hand: 7 of 8 is (8 + 1) / 2^8; 3 of 6 is (20 + 15 + 6 + 1) / 2^6."""
    assert gate.sign_test(fixes, breaks) == chance


def test_six_fixes_to_no_break_over_both_quotas_are_enough(db):
    assert asked(db) == gate.Decision("automatic", "validated")


@pytest.mark.parametrize("figures", [
    {"fixes": 5}, {"fixes": 9, "breaks": 1, "defective": 9}, {"lost_correct": 1}, {"sound": 5},
    {"fixes": 5, "defective": 5}, {"cost_ratio": 1.11}, {"fixes": 7}, {"fixes": None}, {"fixes": True},
    {"cost_ratio": float("nan")}, {"unstable": 16, "fixes": 7, "defective": 7}, {"unstable": -1}],
    ids=lambda f: ",".join(f"{k}={v}" for k, v in f.items()))
def test_anything_less_waits(db, figures):
    """7 fixes of 6 defective cases cannot be; 16 cases the unchanged way disagrees with itself on ask for 8 fixes."""
    assert asked(db, **figures) == gate.Decision("wait", "unsupported")


def test_rerun_noise_raises_the_fixes_asked_for(db):
    assert asked(db, unstable=16, fixes=8, defective=8).tier == "automatic"


def test_one_fix_in_twenty_without_rerun_noise_is_not_adopted(db):
    one = {"fixes": 1, "breaks": 0, "lost_correct": 0, "sound": 10, "defective": 10, "unstable": 0, "cost_ratio": 1.0}
    mid = challenger(db)
    assert gate.tier(db, gate.method_change(db, methods.get(db, mid), one)) == gate.Decision("wait", "unsupported")
    for figures in (one, {}, {k: v for k, v in WON.items() if k != "sound"}):
        with pytest.raises(Conflict, match="^unsupported: "):
            methods.adopt(db, mid, figures, T0 + 1)
    assert methods.get(db, mid)["state"] == "challenger" and methods.active(db, *SLOT, T0)[1] == "goal_order"
    assert db.execute("SELECT count(*) FROM improvement_ledger").fetchone()[0] == 0


def test_a_rule_or_a_number_nobody_admitted_is_never_adopted(db):
    row = methods.get(db, challenger(db))
    for bad in (row | {"rule": "write_better_code"}, row | {"params": {"floor": 0.1}}, row | {"slot": "gate"}):
        assert gate.tier(db, gate.method_change(db, bad, WON)) == gate.Decision("never", "unclassified")
    change = gate.method_change(db, row, WON)
    assert gate.tier(db, replace(change, widens=True)).reason == "widens"
    assert gate.tier(db, replace(change, target="method.growth.gate")).reason == "unclassified"


def test_an_adopted_way_is_listed_and_the_owner_takes_it_back_for_good(db, tmp_path):
    assert gate.listing(db)["items"] == []
    base, mid = methods.active(db, *SLOT, T0)[0], challenger(db)
    methods.adopt(db, mid, WON, T0 + 1)
    (item,) = gate.listing(db)["items"]
    assert (item["id"], item["kind"], item["state"], item["since"], item["undo"]) == (mid, "method", "in use", T0 + 1, True)
    assert "fewest" in item["words"] and "_" not in item["words"]
    archived = checkpoints.create(db, tmp_path / "individual.sqlite", tmp_path / "cps", T0 + 2)["id"]

    with pytest.raises(NotFound):
        gate.undo(db, mid, T0 + 3, person="p1")
    assert gate.undo(db, mid, T0 + 3) == {"undone": mid, "kind": "method"}
    assert methods.active(db, *SLOT, T0)[0] == base and methods.get(db, mid)["state"] == "reverted"
    assert db.execute("SELECT decision, decided_by FROM improvement_ledger ORDER BY id").fetchall() == [
        ("retain", "gate"), ("revert", "owner")]
    checkpoints.restore(db, archived, tmp_path / "copy.sqlite", T0 + 9)
    with closing(store.open_existing(tmp_path / "copy.sqlite")) as copy:
        for file in (db, copy):
            assert gate.listing(file)["items"] == [] and methods.active(file, *SLOT, T0)[0] == base
            again = challenger(file, basis="2")
            with pytest.raises(Conflict, match="^undone: "):
                methods.adopt(file, again, WON, T0 + 10)
            for gone in (mid, base, again, "gm_" + "9" * 32):
                with pytest.raises(NotFound):
                    gate.undo(file, gone, T0 + 11)


def test_undoing_the_second_change_gives_the_first_back_which_can_be_undone_too(db):
    first = challenger(db)
    methods.adopt(db, first, WON, T0 + 1)
    second = challenger(db, "most_used")
    methods.adopt(db, second, WON, T0 + 2)
    gate.undo(db, second, T0 + 3)
    assert [i["id"] for i in gate.listing(db)["items"]] == [first]
    gate.undo(db, first, T0 + 4)
    assert methods.active(db, *SLOT, T0)[1] == "goal_order" and gate.listing(db)["items"] == []


def test_the_product_asks_what_was_registered():
    """The product holds the registered numbers itself: it does not import the evaluator."""
    assert (gate.LIMITS["method_fixes"], gate.LIMITS["method_sound"], gate.LIMITS["method_defective"],
            gate.LIMITS["method_noise_z"], gate.LIMITS["method_cost"]) == (
        verdicts.MIN_FIXES, verdicts.MIN_SOUND, verdicts.MIN_DEFECTIVE, verdicts.NOISE_Z, verdicts.MAX_COST_RATIO)


def test_every_way_of_learning_has_plain_words():
    assert set(gate.METHODS) == {rule for rules in vocab.SLOTS.values() for rule in rules[1:]}
