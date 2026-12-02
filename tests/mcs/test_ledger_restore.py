"""What a restore does to the ledger's rows (mcs/lineage.py replay; instance/checkpoints.py _read_forgets, _replay).

With a live file to read forgets from, the copy keeps an MCS row only while the live file still holds it (a live file
that holds none keeps none). With no live file to ask (checkpoints.restore with apply_tombstones=False: what a restore
does for every other kind of record then is to apply no live forget at all and test the copy only against itself),
the MCS rows are treated the same: tested against what the copy holds (lineage.purge_orphans), never emptied for want
of an answer. Also: a second-generation restore (restore, forget in the copy, restore again from the older archive),
the restore of an archive older than migration 22, and an archive rewritten after the forget."""
from contextlib import closing
import sqlite3

from neuroscifi.instance import checkpoints, executive, governance, schema, store
from neuroscifi.mcs import lineage
from _ledger_world import DAY, T0, World, create, prediction


def _ids(db):
    return {i for (i,) in db.execute("SELECT id FROM mcs_predictions")}


def _staged(tmp_path):
    path = tmp_path / "live.sqlite"
    db = create(path, observe=True)
    w = World(db)
    asked = w.remounted()
    executive.resolve(db, asked["pending_id"], "yes, remounted", T0 + 101, confirm=True)
    match = w.returned()
    assert prediction(db, asked["pending_id"]) and prediction(db, match["pending_id"])
    return db, path, w


def test_with_a_live_file_the_copy_keeps_only_what_the_live_file_holds(tmp_path):
    db, path, w = _staged(tmp_path)
    try:
        archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 250)
        seq = next(s for s, i in w.ids.items() if i.startswith("desk-"))
        governance.forget_evidence(db, w.ids[seq], T0 + 300)
        assert _ids(db) == set()                                  # a live file that holds none of them
        out = checkpoints.restore(db, archive["id"], tmp_path / "r.sqlite", T0 + 400)
        assert out["mcs_removed"]["mcs_predictions"] == 2
        with closing(sqlite3.connect(tmp_path / "r.sqlite")) as copy:
            assert _ids(copy) == set()
    finally:
        db.close()


def test_with_no_live_file_to_ask_the_rows_are_treated_as_every_other_record(tmp_path):
    """apply_tombstones=False: no live forget is applied to anything, the forgotten event is in the copy as the
    archive held it, and so are the MCS rows resting on it; they are not wiped."""
    db, path, w = _staged(tmp_path)
    try:
        held = _ids(db)
        archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 250)
        seq = next(s for s, i in w.ids.items() if i.startswith("desk-"))
        governance.forget_evidence(db, w.ids[seq], T0 + 300)
        checkpoints.restore(db, archive["id"], tmp_path / "r.sqlite", T0 + 400, apply_tombstones=False)
        with closing(sqlite3.connect(tmp_path / "r.sqlite")) as copy:
            assert copy.execute("SELECT 1 FROM evidence WHERE seq=?", (seq,)).fetchone()     # as for the journal
            assert _ids(copy) == held                                                       # so for the ledger
    finally:
        db.close()


def test_replay_tells_no_answer_from_an_empty_answer(tmp_path):
    """live=None (no live file, or one without the MCS tables: lineage.ids says None) tests the copy against itself;
    live=[] (a live file that holds no row) keeps none."""
    db, path, _ = _staged(tmp_path)
    try:
        held = _ids(db)
        with closing(sqlite3.connect(tmp_path / "bare.sqlite")) as bare:
            assert lineage.ids(bare) is None
        assert sorted(lineage.ids(db)) == sorted(held)
        with store.write(db):
            assert lineage.replay(db, live=None) == {}
        assert _ids(db) == held
        with store.write(db):
            assert lineage.replay(db, live=[])["mcs_predictions"] == len(held)
        assert _ids(db) == set()
    finally:
        db.close()


def test_a_second_generation_restore_keeps_what_the_first_copy_forgot_forgotten(tmp_path):
    db, path, w = _staged(tmp_path)
    try:
        oldest = checkpoints.create(db, path, tmp_path / "cps", T0 + 240)
        first = checkpoints.create(db, path, tmp_path / "cps", T0 + 250)
        held = _ids(db)
    finally:
        db.close()
    copy_path = tmp_path / "c1.sqlite"
    with closing(store.open_existing(path)) as live:
        checkpoints.restore(live, first["id"], copy_path, T0 + 300)
    with closing(store.open_existing(copy_path)) as c1:
        assert _ids(c1) == held
        assert [r["id"] for r in checkpoints.listing(c1)] == [oldest["id"]]
        seq = next(s for s, i in w.ids.items() if i.startswith("tomorrow-"))
        governance.forget_evidence(c1, w.ids[seq], T0 + 310)            # tomorrow loses a reading: the match goes
        kept = _ids(c1)
        assert kept and kept < held
        checkpoints.restore(c1, oldest["id"], tmp_path / "c2.sqlite", T0 + 320)
    with closing(sqlite3.connect(tmp_path / "c2.sqlite")) as c2:
        assert _ids(c2) == kept


def test_an_archive_older_than_migration_22_restores_with_no_mcs_row(tmp_path, monkeypatch):
    path = tmp_path / "old.sqlite"
    with monkeypatch.context() as m:                     # an individual of the software before MCS (schema 21)
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:schema.MCS_FIRST_VERSION - 1])
        m.setattr(schema, "SCHEMA_VERSION", schema.MCS_FIRST_VERSION - 1)
        m.setattr(store, "SCHEMA_VERSION", schema.MCS_FIRST_VERSION - 1)
        db = create(path, observe=False)
        w = World(db)
        w.remounted()
        db.close()
    db = store.open_existing(path)                       # the checkpoint before the first MCS migration, then 22
    try:
        (before,) = checkpoints.listing(db)
        store.set_config(db, {"mcs_observe": True}, T0 + 150)
        executive.decide(db, "desk", T0 + 8 * DAY - 1, record=True)        # a new question: a row
        assert _ids(db)
        out = checkpoints.restore(db, before["id"], tmp_path / "r.sqlite", T0 + 8 * DAY)
        with closing(sqlite3.connect(tmp_path / "r.sqlite")) as copy:
            assert copy.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
            assert _ids(copy) == set() and "mcs_removed" not in out
    finally:
        db.close()


def test_an_archive_a_reading_forget_made_stale_is_rebuilt_never_rewritten(tmp_path):
    """A forget of readings makes the archives stale and a rewrite refuses them (checkpoints.REWRITABLE_KINDS: such a
    forget leaves derived rows a replay does not reach): `rebuild` replaces them, and the new archive holds none of
    the rows the forget took."""
    import pytest
    from neuroscifi.instance.errors import Conflict
    db, path, w = _staged(tmp_path)
    try:
        archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 250)
        seq = next(s for s, i in w.ids.items() if i.startswith("desk-"))
        governance.forget_evidence(db, w.ids[seq], T0 + 300)
        assert _ids(db) == set()
        with pytest.raises(Conflict, match="rebuild replaces it"):
            checkpoints.rewrite(db, archive["id"], T0 + 310)
        fresh = checkpoints.rebuild_stale(db, path, tmp_path / "cps", T0 + 320)["new_checkpoint"]
        assert {r["id"]: r["status"] for r in checkpoints.listing(db)} == {archive["id"]: "deleted", fresh["id"]: "valid"}
        checkpoints.restore(db, fresh["id"], tmp_path / "r.sqlite", T0 + 330, apply_tombstones=False)
        with closing(sqlite3.connect(tmp_path / "r.sqlite")) as copy:
            assert _ids(copy) == set() and copy.execute("SELECT 1 FROM evidence WHERE seq=?", (seq,)).fetchone() is None
    finally:
        db.close()


def test_an_archive_rewritten_after_another_forget_keeps_the_rows_the_live_file_holds(tmp_path):
    """A forget a rewrite does replay (a voice session): the rewritten archive keeps every MCS row, as the live file
    does; a row the live file had already lost is not in it."""
    from neuroscifi.voice import transcripts
    db, path, w = _staged(tmp_path)
    try:
        held = _ids(db)
        sid = transcripts.start_session(db, "owner", "console:x", "voice_text", T0 + 240)
        transcripts.upsert(db, sid, "u1", speaker="user", source="asr", status="final", text="hello", now=T0 + 241)
        archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 250)
        with store.write(db):          # a row the live file no longer holds (as the retention would delete it)
            db.execute("DELETE FROM mcs_predictions WHERE family='epoch.match'")
        governance.forget_voice_session(db, sid, T0 + 300)
        out = checkpoints.rewrite(db, archive["id"], T0 + 310)
        assert out["id"] == archive["id"]
        checkpoints.restore(db, archive["id"], tmp_path / "r.sqlite", T0 + 320, apply_tombstones=False)
        with closing(sqlite3.connect(tmp_path / "r.sqlite")) as copy:
            assert _ids(copy) == _ids(db) and _ids(db) < held
    finally:
        db.close()


def test_a_restore_into_a_live_file_that_never_had_an_mcs_row(tmp_path):
    """The setting was always off: the live file has the MCS tables and holds no row, so lineage.ids is [] (an
    answer: none), not None (no answer). Its archives hold none either, and the restore runs as it always did."""
    path = tmp_path / "off.sqlite"
    db = create(path, observe=False)
    try:
        w = World(db)
        executive.resolve(db, w.remounted()["pending_id"], "yes", T0 + 101, confirm=True)
        w.returned()
        assert lineage.ids(db) == [] and lineage.present(db)
        archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 250)
        seq = next(s for s, i in w.ids.items() if i.startswith("desk-"))
        governance.forget_evidence(db, w.ids[seq], T0 + 300)
        out = checkpoints.restore(db, archive["id"], tmp_path / "r.sqlite", T0 + 400)
        assert "mcs_removed" not in out
        with closing(sqlite3.connect(tmp_path / "r.sqlite")) as copy:
            assert _ids(copy) == set() and copy.execute("SELECT 1 FROM evidence WHERE seq=?", (seq,)).fetchone() is None
    finally:
        db.close()
