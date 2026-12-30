"""growth/budgets.py: the count of research tasks per day only goes up."""
import sqlite3

import pytest

import growthkit as kit
from growthkit import T0
from neuroscifi.growth import budgets
from neuroscifi.instance import governance
from neuroscifi.instance.errors import ValidationError

ONE, TWO, THREE = "1" * 32, "2" * 32, "3" * 32


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "i.sqlite")
    yield db
    db.close()


def test_the_cap_holds_over_the_last_24_hours(db):
    assert budgets.day(db, "2027-01-15") == (0, [])
    assert budgets.charge_research(db, "2027-01-15", ONE, 2) and budgets.charge_research(db, "2027-01-15", TWO, 2)
    assert not budgets.charge_research(db, "2027-01-15", THREE, 2)
    assert not budgets.charge_research(db, "2027-01-16", THREE, 2)                   # yesterday's two still count
    assert not budgets.charge_research(db, "2027-01-16", THREE, 2, elapsed=0.4)
    assert budgets.charge_research(db, "2027-01-16", THREE, 2, elapsed=0.5)
    assert budgets.day(db, "2027-01-15") == (2, [ONE, TWO]) and budgets.day(db, "2027-01-16") == (1, [THREE])


def test_an_opportunity_is_submitted_once_today_or_yesterday(db):
    assert budgets.charge_research(db, "2027-02-28", ONE, 6)
    assert not budgets.charge_research(db, "2027-02-28", ONE, 6)
    assert not budgets.charge_research(db, "2027-03-01", ONE, 6)
    assert budgets.charge_research(db, "2027-03-02", ONE, 6)


def test_forgetting_the_task_refunds_nothing(db):
    task = kit.task(db, 1)
    oid = kit.opportunity(db, [("episode", kit.episode_id(1))])
    from neuroscifi.growth import store as growth
    growth.add_ref(db, "opportunity", oid, "task", "task", task)
    budgets.charge_research(db, "2027-01-15", growth.get(db, oid)["digest"], 2)
    before = budgets.day(db, "2027-01-15")
    assert governance.forget_research(db, task, T0 + 5)["status"] == "forgotten"
    assert growth.refs(db, "opportunity", oid) == [] and budgets.day(db, "2027-01-15") == before == (1, before[1])
    for change in ("research=0", "submitted='[]'"):
        with pytest.raises(sqlite3.IntegrityError, match="never goes down"):
            kit.write(db, f"UPDATE growth_days SET {change}")


@pytest.mark.parametrize("bad", [("2027-1-5", ONE, 0.0), ("2027-02-30", ONE, 0.0), (None, ONE, 0.0),
                                 ("2027-01-15", "my report", 0.0), ("2027-01-15", ONE, 1.5)])
def test_a_day_and_a_digest_have_one_form(db, bad):
    name, digest, elapsed = bad
    with pytest.raises(ValidationError):
        budgets.charge_research(db, name, digest, 2, elapsed=elapsed)
    assert kit.rows(db, "growth_days") == []
