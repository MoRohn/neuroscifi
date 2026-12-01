"""Round 3 (the catch-up mark): a removal logged while the file held no MCS row, or before a row was issued, never takes
that row; the catch-up still does what it exists for (a forget by an older process that kept running); and an idle
sweep whose catch-up removes nothing logs nothing, bumps nothing and adds nothing to its result."""
import json

import pytest

from neuroscifi.instance import beliefs, evidence, executive, governance, store
from neuroscifi.mcs import ledger, lineage
import _before
from _ledger_world import DAY, PARTNER, T0, World, create, prediction

OLD_FORGET = '''import sys
from neuroscifi.instance import governance, store
db = store.connect(sys.argv[1])
governance.forget_evidence(db, sys.argv[2], float(sys.argv[3]))
db.close()
'''


def _log(db):
    return db.execute("SELECT id, target_kind, effects FROM deletion_log ORDER BY id").fetchall()


@pytest.mark.parametrize("case", ["forget", "expiry"])
def test_a_removal_logged_before_the_first_row_never_takes_it(tmp_path, case):
    """rv_1b2/bin/stale_mark.py: a forget, or an expiry that keeps the readings consolidated, while the file holds no
    MCS row; then the first alarm; then idle sweeps. The alarm stays, and the idle sweeps log, bump and add nothing."""
    db = create(tmp_path / f"{case}.sqlite", observe=True)
    try:
        w = World(db)
        evidence.start_epoch(db, "desk", T0)
        w.rounds("desk", 12)
        if case == "forget":
            governance.forget_evidence(db, w.ids[3], T0 + 50)
        else:
            db.execute("UPDATE evidence SET expires_at=? WHERE seq<=2", (T0 + 40,))
            assert governance.sweep(db, T0 + 41)["consolidated"] == 2
        assert db.execute("SELECT 1 FROM meta WHERE key=?", (governance.MCS_CHECKED_KEY,)).fetchone() is None
        w.rounds("desk", 6, partner=1)
        asked = executive.decide(db, "desk", T0 + 100, record=True)
        assert prediction(db, asked["pending_id"])
        log, version = _log(db), store.state_version(db)
        for k in range(3):
            out = governance.sweep(db, T0 + 101 + k)
            assert "mcs_removed" not in out and "wal_checkpoint" not in out, out
        assert _log(db) == log and store.state_version(db) == version
        assert prediction(db, asked["pending_id"])["status"] == "open"
    finally:
        db.close()


def test_observing_turned_on_after_forgets_keeps_its_first_alarm_to_its_answer(tmp_path):
    db = create(tmp_path / "late.sqlite", observe=False)
    try:
        w = World(db)
        evidence.start_epoch(db, "desk", T0)
        w.rounds("desk", 12)
        governance.forget_evidence(db, w.ids[2], T0 + 40)
        governance.forget_evidence(db, w.ids[5], T0 + 41)
        governance.sweep(db, T0 + 42)
        assert lineage.ids(db) == [] and db.execute("SELECT 1 FROM meta WHERE key=?",
                                                     (governance.MCS_CHECKED_KEY,)).fetchone() is None
        store.set_config(db, {"mcs_observe": True}, T0 + 50)
        w.rounds("desk", 6, partner=1)
        asked = executive.decide(db, "desk", T0 + 100, record=True)
        for k in range(3):
            governance.sweep(db, T0 + 101 + k)
        executive.resolve(db, asked["pending_id"], "yes, remounted", T0 + 110, confirm=True)
        governance.sweep(db, T0 + 111)
        row = prediction(db, asked["pending_id"])
        assert (row["status"], json.loads(row["outcome"])) == ("settled", {"value": 1})
        assert [r.family for r in ledger.settled(db, "change.alarm")] == ["change.alarm"]
    finally:
        db.close()


@pytest.mark.parametrize("next_step", ["sweep", "forget"])
def test_an_older_process_s_forget_takes_the_rows_issued_before_it_and_no_later_one(tmp_path, next_step):
    """The case the mark exists for: a process of the software before MCS, still running, forgets a desk reading while
    a desk alarm exists. A row issued after that forget, by the new software, rests on nothing it removed. The next
    sweep or forget of the new software removes the earlier row, exactly, and keeps the later one."""
    path = tmp_path / "individual.sqlite"
    db = create(path, observe=True)
    try:
        w = World(db)
        before = w.remounted()["pending_id"]
        assert prediction(db, before)
        event = w.ids[min(w.ids)]
        db.close()
        where = tmp_path / "before"
        where.mkdir()
        src = _before.extract(where)
        (where / "old_forget.py").write_text(OLD_FORGET)
        _before.run(src, where, where / "old_forget.py", path, event, T0 + 150)
        db = store.open_existing(path)
        assert prediction(db, before) is not None and governance._mcs_missed(db)    # the old forget did not reach it
        change = beliefs.detect_change(db, "desk")
        q = db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES('desk','calibrate',?,'q',?)",
                       (change["scope"], T0 + 160)).lastrowid
        with store.write(db):
            later = ledger.emit(db, T0 + 160, epoch="desk", question=q, kind="calibrate", scope=change["scope"],
                                change=change, due_at=T0 + 160 + DAY)
        assert later
        version = store.state_version(db)
        if next_step == "sweep":
            out = governance.sweep(db, T0 + 170)
            removed = out["mcs_removed"]
            assert store.state_version(db) == version + 1               # the end of that earlier forget
        else:
            other = next(i for s, i in sorted(w.ids.items()) if i.startswith("desk-") and s > 40)
            out = governance.forget_evidence(db, other, T0 + 170)
            removed = out["effects"]["mcs_removed"]
        # (a forget of another desk reading takes the later row too, by the epoch rule: a reading left desk now)
        assert removed["mcs_predictions"] == (1 if next_step == "sweep" else 2)
        assert prediction(db, before) is None
        if next_step == "sweep":
            assert lineage.ids(db) == [later]                           # issued after the old forget: kept
        assert not governance._mcs_missed(db)
    finally:
        db.close()


def test_an_idle_sweep_s_catch_up_that_removes_rows_says_so_and_logs_no_empty_sweep(tmp_path):
    """When the catch-up of an idle sweep does remove rows: `mcs_removed` in its result, the state version bumped once,
    the WAL truncated; and no `sweep` row with nothing deleted is written to the deletion log."""
    path = tmp_path / "individual.sqlite"
    db = create(path, observe=True)
    try:
        w = World(db)
        asked = w.remounted()["pending_id"]
        event = w.ids[min(w.ids)]
        db.close()
        where = tmp_path / "before"
        where.mkdir()
        src = _before.extract(where)
        (where / "old_forget.py").write_text(OLD_FORGET)
        _before.run(src, where, where / "old_forget.py", path, event, T0 + 150)
        db = store.open_existing(path)
        log, version = _log(db), store.state_version(db)
        out = governance.sweep(db, T0 + 160)
        assert out["expired"] == 0 and out["mcs_removed"]["mcs_predictions"] == 1 and "wal_checkpoint" in out
        assert prediction(db, asked) is None
        assert _log(db) == log and store.state_version(db) == version + 1
    finally:
        db.close()


def test_with_the_setting_off_and_no_row_nothing_is_written_for_mcs(tmp_path):
    """S1: forgets and sweeps of an individual that never observed leave no catch-up mark and no MCS row."""
    db = create(tmp_path / "off.sqlite", observe=False)
    try:
        w = World(db)
        w.remounted()
        governance.forget_evidence(db, w.ids[2], T0 + 200)
        governance.sweep(db, T0 + 8 * DAY)
        governance.forget_partner(db, PARTNER, T0 + 8 * DAY + 1)
        assert db.execute("SELECT 1 FROM meta WHERE key=?", (governance.MCS_CHECKED_KEY,)).fetchone() is None
        assert lineage.ids(db) == []
    finally:
        db.close()


def test_an_archive_taken_between_an_older_process_s_forget_and_the_catch_up_becomes_stale_and_is_rebuilt(tmp_path):
    """The archive written in the window holds the row the catch-up then removes: the catch-up marks it stale, as a
    forget that removes MCS rows does, and the nightly rebuild replaces it with one that holds no removed row."""
    from contextlib import closing
    import sqlite3
    from neuroscifi.instance import checkpoints
    path = tmp_path / "individual.sqlite"
    db = create(path, observe=True)
    try:
        w = World(db)
        asked = w.remounted()["pending_id"]
        pid = prediction(db, asked)["id"]
        event = w.ids[min(w.ids)]
        db.close()
        where = tmp_path / "before"
        where.mkdir()
        src = _before.extract(where)
        (where / "old_forget.py").write_text(OLD_FORGET)
        _before.run(src, where, where / "old_forget.py", path, event, T0 + 150)
        db = store.open_existing(path)
        window = checkpoints.create(db, path, tmp_path / "cps", T0 + 155)          # registered valid, holds the row
        assert {r["id"]: r["status"] for r in checkpoints.listing(db)}[window["id"]] == "valid"
        out = governance.sweep(db, T0 + 160)
        assert out["mcs_removed"]["mcs_predictions"] == 1 and window["id"] in out["checkpoints_stale"]
        assert {r["id"]: r["status"] for r in checkpoints.listing(db)}[window["id"]] == "stale"
        fresh = checkpoints.rebuild_stale(db, path, tmp_path / "cps", T0 + 170)["new_checkpoint"]
        assert {r["id"]: r["status"] for r in checkpoints.listing(db)}[window["id"]] == "deleted"
        checkpoints.restore(db, fresh["id"], tmp_path / "r.sqlite", T0 + 180, apply_tombstones=False)
        with closing(sqlite3.connect(tmp_path / "r.sqlite")) as copy:
            assert copy.execute("SELECT count(*) FROM mcs_predictions WHERE id=?", (pid,)).fetchone()[0] == 0
        # and the next idle sweep, with nothing left to catch up on, writes nothing and stales nothing
        log, version = _log(db), store.state_version(db)
        out = governance.sweep(db, T0 + 190)
        assert out["checkpoints_stale"] == [] and "mcs_removed" not in out
        assert _log(db) == log and store.state_version(db) == version
        assert {r["id"]: r["status"] for r in checkpoints.listing(db)}[fresh["id"]] == "valid"
    finally:
        db.close()
