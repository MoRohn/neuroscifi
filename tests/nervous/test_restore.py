"""A restore and the nervous record (AMENDMENTS B4, SPEC 4.8): the copy holds exactly the live file's grants and usage
(record.carry, beside learning's held/replay in checkpoints._replay), so a revocation is never undone and a spent
budget never refunded; the settings row `nervous` is carried as the live file holds it, damaged or not. (The
restore cases of later waves, episodes, skills and devices, come with their tables.)"""
import pytest

from neuroscifi.instance import checkpoints, store
from neuroscifi.nervous import authority, config, grants, record

from nervous_testkit import T0, individual

DAY = record.day_of(T0 + 5)


@pytest.fixture
def live(tmp_path):
    db, where = individual(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    yield db, where, work
    db.close()


def _grant(db, work, now=T0):
    return grants.grant(db, {"environment": "files", "scope_value": str(work), "risk_max": "persistent"}, now,
                        by="owner_cli")


def _restore(db, where, row, name="copy.sqlite", **kw):
    dest = where.parent / name
    counts = checkpoints.restore(db, row["id"], dest, T0 + 100, **kw)
    return store.connect(dest), counts


def test_a_revoked_grant_stays_revoked_after_restore(live):
    db, where, work = live
    g = _grant(db, work)
    row = checkpoints.create(db, where, checkpoints.default_dir(where), T0 + 1)
    grants.revoke(db, g, T0 + 2, by="owner_cli")
    copy, counts = _restore(db, where, row)
    try:
        assert authority.load(copy) == [] and not authority.any_grant(copy)
        [kept] = authority.load(copy, revoked=True)
        assert (kept.id, kept.revoked_by, kept.revoked_at) == (g, "owner_cli", T0 + 2)
        assert counts["nervous_carried"] == {"nervous_grants_carried": 1}
    finally:
        copy.close()


def test_spent_budget_survives_restore(live):
    db, where, work = live
    g = _grant(db, work)
    record.charge(db, g, DAY, tasks=1, operations=1)
    row = checkpoints.create(db, where, checkpoints.default_dir(where), T0 + 1)
    record.charge(db, g, DAY, operations=40, outward=2)
    copy, _ = _restore(db, where, row)
    try:
        assert record.usage(copy, g, DAY) == {"tasks": 1, "operations": 41, "outward": 2}
        assert record.held(copy) == record.held(db)
    finally:
        copy.close()


def test_restore_keeps_live_grants_and_revocations(live):
    db, where, work = live
    old = _grant(db, work)
    row = checkpoints.create(db, where, checkpoints.default_dir(where), T0 + 1)
    new = _grant(db, work, T0 + 2)
    grants.revoke(db, old, T0 + 3, by="owner_cli")
    copy, _ = _restore(db, where, row)
    try:
        assert [x.id for x in authority.load(copy)] == [new]
        assert {x.id: x.revoked_at for x in authority.load(copy, revoked=True)} == {old: T0 + 3, new: None}
    finally:
        copy.close()


def test_a_restore_without_the_live_record_holds_no_grant(live):
    """`apply_tombstones=False` reads nothing of the live file: the copy then keeps no grant at all, never the
    archive's (which may since have been revoked)."""
    db, where, work = live
    _grant(db, work)
    row = checkpoints.create(db, where, checkpoints.default_dir(where), T0 + 1)
    copy, _ = _restore(db, where, row, apply_tombstones=False)
    try:
        assert authority.load(copy, revoked=True) == [] and copy.execute(
            "SELECT count(*) FROM nervous_usage").fetchone()[0] == 0
    finally:
        copy.close()


@pytest.mark.parametrize("damaged", [False, True])
def test_the_settings_row_is_carried_as_the_live_file_holds_it(live, damaged):
    db, where, _ = live
    row = checkpoints.create(db, where, checkpoints.default_dir(where), T0 + 1)
    with store.write(db):
        if damaged:
            db.execute("INSERT INTO meta(key, value) VALUES('nervous', '{\"halted\": tru')")
        else:
            config.write_row(db, config.NervousConfig(halted=True, max_steps=7), T0 + 2, by="owner_cli")
    copy, counts = _restore(db, where, row)
    try:
        assert config.load(copy) == config.load(db) and config.load(copy).inert
        assert copy.execute("SELECT value FROM meta WHERE key='nervous'").fetchone() == \
            db.execute("SELECT value FROM meta WHERE key='nervous'").fetchone()
        assert not any("action settings" in w for w in counts.get("settings_warnings", []))
    finally:
        copy.close()


# ---- skills (migration 31, lane N9): the copy holds the live file's rows of the skills both files hold -------------

def _skill(db, skill, lineage, version, state, reason):
    import json
    with store.write(db):
        db.execute("INSERT INTO nervous_skills(id, lineage, version, state, reason, environment, env_class, "
                   "intent_class, verbs, body, body_digest, support, origin_device, created_at, state_at, updated_at) "
                   "VALUES(?,?,?,?,?,'files',?,?,?,?,?,3,'home',?,?,?)",
                   (skill, lineage, version, state, reason, "0" * 16, "0" * 16, json.dumps(["organize"]),
                    json.dumps({"steps": []}), "e" * 64, T0, T0, T0))


def _move(db, skill, state, reason):
    with store.write(db):
        db.execute("UPDATE nervous_skills SET state=?, reason=?, state_at=? WHERE id=?", (state, reason, T0 + 2, skill))


def _states(db):
    return {i: (s, r) for i, s, r in db.execute("SELECT id, state, reason FROM nervous_skills")}


def test_restore_does_not_reactivate_a_rolled_back_skill(live):
    """The archive holds v1 superseded and v2 active, an eligible skill and an active one; live, v2 was rolled back
    (v1 restored), the eligible one adopted, the active one retired, and a skill made after the archive exists. The
    copy holds the live rows of the four skills both hold, never the archive's states, and not the newer skill."""
    db, where, _work = live
    v1, v2, waiting, gone = ("nk_" + c * 32 for c in "1234")
    _skill(db, v1, "a" * 16, 1, "active", "owner")
    _move(db, v1, "superseded", "superseded_by_version")
    _skill(db, v2, "a" * 16, 2, "active", "owner")
    _skill(db, waiting, "b" * 16, 1, "eligible", "trials_passed")
    _skill(db, gone, "c" * 16, 1, "active", "owner")
    row = checkpoints.create(db, where, checkpoints.default_dir(where), T0 + 1)
    with store.write(db):
        db.execute("UPDATE nervous_skills SET state='rolled_back', reason='live_failure', live_failed=2 WHERE id=?",
                   (v2,))
        db.execute("UPDATE nervous_skills SET state='active', reason='restored_by_rollback' WHERE id=?", (v1,))
    _move(db, waiting, "active", "owner")
    _move(db, gone, "retired", "owner")
    _skill(db, "nk_" + "5" * 32, "d" * 16, 1, "proposed", "induced")
    copy, counts = _restore(db, where, row)
    try:
        assert _states(copy) == {v1: ("active", "restored_by_rollback"), v2: ("rolled_back", "live_failure"),
                                 waiting: ("active", "owner"), gone: ("retired", "owner")}
        assert copy.execute("SELECT live_failed FROM nervous_skills WHERE id=?", (v2,)).fetchone() == (2,)
        assert counts["nervous_carried"]["nervous_skills_carried"] == 4
    finally:
        copy.close()
