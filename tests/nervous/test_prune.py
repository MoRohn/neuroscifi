"""record.prune (NERVOUS SPEC 4.9, as far as schema 29 goes): usage rows older than USAGE_DAYS days and orphan
references go; a grant, today's usage and the settings stay; the state version does not move."""
import pytest

from neuroscifi.instance import store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.nervous import config, record

from nervous_testkit import DAY, T0, grant, individual


def test_prune_removes_old_usage_and_orphan_references(tmp_path):
    db, _ = individual(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    g = grant(db, environment="files", scope_value=str(work), risk_max="observe")
    now = T0 + 40 * DAY
    for days_ago in (40, 32, 31, 30, 0):
        record.charge(db, g, record.day_of(now - days_ago * DAY), operations=1)
    with store.write(db):
        db.execute("INSERT INTO nervous_refs(owner_kind, owner_id, kind, ref) VALUES('episode', ?, 'event', '5')",
                   ("ne_" + "c" * 32,))
    before = store.state_version(db)
    assert record.prune(db, now) == {"usage": 2, "refs": 1, "requests": 0, "nonces": 0}     # N17: prune_mesh joined
    kept = {d for (d,) in db.execute("SELECT day FROM nervous_usage")}
    assert kept == {record.day_of(now - d * DAY) for d in (31, 30, 0)}
    assert store.state_version(db) == before
    assert record.prune(db, now, config.NervousConfig()) == {"usage": 0, "refs": 0, "requests": 0, "nonces": 0}
    with pytest.raises(ValidationError):
        record.prune(db, now, {"episodes_max": 1})
    with pytest.raises(ValidationError):
        record.prune(db, float("nan"))
    db.close()


def test_charge_and_its_refusals(tmp_path):
    db, _ = individual(tmp_path)
    with pytest.raises(Exception, match="no grant"):
        record.charge(db, "ng_" + "e" * 32, "2027-01-15", operations=1)
    for bad in ({"operations": -1}, {"operations": True}, {"tasks": 1.0}):
        with pytest.raises(ValidationError):
            record.charge(db, "ng_" + "e" * 32, "2027-01-15", **bad)
    with pytest.raises(ValidationError):
        record.charge(db, "not-a-grant", "2027-01-15")
    assert record.usage(db, "ng_" + "e" * 32, "2027-01-15") == {"tasks": 0, "operations": 0, "outward": 0}
    assert record.tasks_on(db, "2027-01-15") == 0
    assert record.new_id("grant").startswith("ng_") and len(record.new_id("episode")) == 35
    with pytest.raises(ValidationError):
        record.new_id("planet")
    db.close()
