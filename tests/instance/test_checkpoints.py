from contextlib import closing
import json
import os
import sqlite3
import threading
import time

import pytest

from neuroscifi.cli import main
from neuroscifi.instance import checkpoints, governance, store
from neuroscifi.instance.errors import Conflict, ValidationError
from _seed import T0, add, pending


def evidence_rows(path):
    with sqlite3.connect(path) as c:
        return c.execute("SELECT * FROM evidence ORDER BY seq").fetchall()


def test_create_registers_and_protects_file(instance, tmp_path):
    db, path = instance
    add(db, "a")
    cp = checkpoints.create(db, path, tmp_path / "cps", T0)
    f = tmp_path / "cps" / f"checkpoint-20270115T080000Z-{cp['state_version']}.nsfa"
    assert f.is_file() and cp["path"] == str(f)
    assert oct(f.stat().st_mode & 0o777) == "0o600" and oct(f.parent.stat().st_mode & 0o777) == "0o700"
    assert cp["status"] == "valid" and cp["max_evidence_seq"] == 1 and cp["bytes"] == f.stat().st_size
    # create bumps state_version, so a clash needs a file already at the next name; it is never overwritten, and
    # the new archive takes the next free name instead (MCS lane 1-A: an unpacked copy upgraded within a second)
    clash = tmp_path / "cps" / f"checkpoint-20270115T080000Z-{store.state_version(db)}.nsfa"
    clash.write_bytes(b"precious")
    second = checkpoints.create(db, path, tmp_path / "cps", T0)
    assert second["path"] == str(clash.with_name(clash.stem + "-1.nsfa"))
    assert clash.read_bytes() == b"precious"
    assert checkpoints.verify(db, cp["id"], T0 + 1)["verified_at"] == T0 + 1
    assert [c["id"] for c in checkpoints.listing(db)] == [cp["id"], second["id"]]


def test_consistent_backup_with_writer_open(instance, tmp_path):
    db, path = instance
    add(db, "committed")
    writer = store.connect(path)
    writer.execute("BEGIN IMMEDIATE")
    add(writer, "uncommitted")
    result = {}
    def worker():
        own = store.connect(path)
        try:
            result["cp"] = checkpoints.create(own, path, tmp_path / "cps", T0)
        finally:
            own.close()

    thread = threading.Thread(target=worker)
    thread.start()
    deadline = time.time() + 20
    while not list((tmp_path / "cps").glob("*.nsfa")) and time.time() < deadline:
        time.sleep(0.02)
    assert list((tmp_path / "cps").glob("*.nsfa")), "backup should finish while the writer is open"
    writer.execute("COMMIT")
    writer.close()
    thread.join(30)
    cp = result["cp"]
    assert checkpoints.verify(db, cp["id"], T0 + 1)["ok"]
    out = tmp_path / "restored.sqlite"
    checkpoints.restore(db, cp["id"], out, T0 + 2)
    assert [r[1] for r in evidence_rows(out)] == ["committed"]


def test_restore_identical_and_refuses_existing(instance, tmp_path):
    db, path = instance
    for i in range(20):
        add(db, f"e{i}", root=f"r{i}")
    cp = checkpoints.create(db, path, tmp_path / "cps", T0, policy="fast")
    out = tmp_path / "new.sqlite"
    res = checkpoints.restore(db, cp["id"], out, T0 + 1)
    assert res["evidence_removed"] == 0 and oct(out.stat().st_mode & 0o777) == "0o600"
    assert evidence_rows(out) == evidence_rows(path)
    assert not (tmp_path / "new.sqlite-wal").exists()
    existing = tmp_path / "keep.sqlite"
    existing.write_bytes(b"precious")
    with pytest.raises(Conflict):
        checkpoints.restore(db, cp["id"], existing, T0)
    assert existing.read_bytes() == b"precious"
    assert not [p for p in tmp_path.iterdir() if p.is_dir() and p.name != "cps"]


def test_corruption_is_detected_and_leaves_no_temp_files(instance, tmp_path):
    db, path = instance
    add(db, "a")
    cp = checkpoints.create(db, path, tmp_path / "cps", T0)
    f = tmp_path / "cps" / os.listdir(tmp_path / "cps")[0]
    data = bytearray(f.read_bytes())
    data[len(data) // 2] ^= 0xFF
    f.write_bytes(bytes(data))
    tmp = tmp_path / "tmp"
    tmp.mkdir()
    old = os.environ.get("TMPDIR")
    os.environ["TMPDIR"] = str(tmp)
    import tempfile
    tempfile.tempdir = None
    try:
        with pytest.raises(Conflict, match="fails verification"):
            checkpoints.verify(db, cp["id"], T0)
        assert list(tmp.iterdir()) == []
        # corruption that keeps the registry hash consistent is still caught by the full decode
        db.execute("UPDATE checkpoints SET sha256=? WHERE id=?", (checkpoints._sha256(f), cp["id"]))
        with pytest.raises(Conflict, match="fails verification"):
            checkpoints.verify(db, cp["id"], T0)
        assert list(tmp.iterdir()) == []
        dest = tmp_path / "out.sqlite"
        with pytest.raises(Conflict):
            checkpoints.restore(db, cp["id"], dest, T0)
        assert not dest.exists() and [p.name for p in tmp_path.iterdir()].count("out.sqlite") == 0
    finally:
        tempfile.tempdir = None
        if old is None:
            del os.environ["TMPDIR"]
        else:
            os.environ["TMPDIR"] = old


def test_missing_file_verify(instance, tmp_path):
    db, path = instance
    cp = checkpoints.create(db, path, tmp_path / "cps", T0)
    os.unlink(cp["path"])
    out = checkpoints.verify(db, cp["id"], T0)
    assert out["status"] == "missing" and out["ok"] is False


def test_forget_marks_only_checkpoints_containing_the_event(instance, tmp_path):
    db, path = instance
    add(db, "base")
    before = checkpoints.create(db, path, tmp_path / "cps", T0)
    s = add(db, "target")
    after = checkpoints.create(db, path, tmp_path / "cps", T0 + 1)
    assert before["max_evidence_seq"] < s <= after["max_evidence_seq"]
    out = governance.forget_evidence(db, "target", T0 + 2)
    assert out["effects"]["checkpoints_stale"] == [after["id"]]
    status = dict(db.execute("SELECT id,status FROM checkpoints"))
    assert status == {before["id"]: "valid", after["id"]: "stale"}


def test_no_resurrection_after_restore(instance, tmp_path):
    db, path = instance
    add(db, "keep")
    add(db, "forgotten", root="zz-secret-root")
    cp = checkpoints.create(db, path, tmp_path / "cps", T0)
    governance.forget_evidence(db, "forgotten", T0 + 1)
    out = tmp_path / "r.sqlite"
    res = checkpoints.restore(db, cp["id"], out, T0 + 2)
    assert res["evidence_removed"] == 1
    assert [r[1] for r in evidence_rows(out)] == ["keep"]
    with sqlite3.connect(out) as c:
        assert c.execute("SELECT id,reason FROM tombstones").fetchall() == [("forgotten", "forgotten")]
    # opting out shows the guarantee is the tombstone pass, not an accident
    raw = tmp_path / "raw.sqlite"
    checkpoints.restore(db, cp["id"], raw, T0 + 2, apply_tombstones=False)
    assert [r[1] for r in evidence_rows(raw)] == ["keep", "forgotten"]


def test_rebuild_stale_replaces_and_records_missing(instance, tmp_path):
    db, path = instance
    add(db, "a")
    add(db, "b")
    c1 = checkpoints.create(db, path, tmp_path / "cps", T0)
    c2 = checkpoints.create(db, path, tmp_path / "cps", T0 + 1)
    governance.forget_evidence(db, "a", T0 + 2)
    os.unlink(c2["path"])
    out = checkpoints.rebuild_stale(db, path, tmp_path / "cps", T0 + 3)
    assert out["deleted"] == [c1["id"]] and out["missing"] == [c2["id"]]
    assert not os.path.exists(c1["path"])
    status = dict(db.execute("SELECT id,status FROM checkpoints"))
    assert status[c1["id"]] == "deleted" and status[c2["id"]] == "missing"
    assert status[out["new_checkpoint"]["id"]] == "valid"
    assert checkpoints.verify(db, out["new_checkpoint"]["id"], T0 + 4)["ok"]
    failures = db.execute("SELECT target_id,failure FROM deletion_log WHERE target_kind='checkpoint' ORDER BY id").fetchall()
    assert failures[0] == (str(c1["id"]), None) and "already gone" in failures[1][1]
    restored = tmp_path / "r.sqlite"
    checkpoints.restore(db, out["new_checkpoint"]["id"], restored, T0 + 5)
    assert [r[1] for r in evidence_rows(restored)] == ["b"]


def run_cli(capsys, *argv):
    code = main(list(argv))
    cap = capsys.readouterr()
    return code, (json.loads(cap.out) if cap.out.strip() else None), cap.err


def test_cli_end_to_end(tmp_path, capsys):
    db_path = str(tmp_path / "i.sqlite")
    code, out, _ = run_cli(capsys, "init", "--db", db_path)
    assert code == 0
    db = store.connect(db_path)
    add(db, "e1", root="r-secret", recorded_at=time.time(), expires_at=time.time() + 3600)
    add(db, "e2", epoch_name="e2", recorded_at=time.time(), expires_at=time.time() + 3600)
    add(db, "e3", epoch_name="e2", expires_at=time.time() + 3600)
    pending(db)
    db.close()

    code, out, _ = run_cli(capsys, "memory", "evidence", "--db", db_path, "--channel", "word", "--limit", "1")
    assert code == 0 and len(out["items"]) == 1 and out["items"][0]["kind"] == "evidence"
    code, out, err = run_cli(capsys, "memory", "evidence", "--db", db_path, "--channel", "nope")
    assert code == 2 and "channel" in err

    code, out, _ = run_cli(capsys, "checkpoint", "create", "--db", db_path)
    assert code == 0 and out["status"] == "valid" and (tmp_path / "i.checkpoints").is_dir()
    assert not (tmp_path / "checkpoints").exists()  # per-instance folder, not shared with siblings
    cid = out["id"]
    code, out, _ = run_cli(capsys, "checkpoint", "list", "--db", db_path)
    assert code == 0 and [c["id"] for c in out] == [cid]
    code, out, _ = run_cli(capsys, "checkpoint", "verify", str(cid), "--db", db_path)
    assert code == 0 and out["ok"] is True

    code, out, _ = run_cli(capsys, "promote", "e1", "--db", db_path)
    assert code == 0 and out["status"] == "promoted"
    # e2 reaches its expiry after the checkpoint was taken (commands sweep due rows before running).
    with sqlite3.connect(db_path) as raw:
        raw.execute("UPDATE evidence SET expires_at=? WHERE id='e2'", (time.time() - 1,))
    code, out, _ = run_cli(capsys, "sweep", "--db", db_path)
    assert code == 0 and out["expired"] == 1 and out["checkpoints_stale"] == [cid]
    # A forget leaves no archive holding what it removed (OPS-01): the archive the sweep left stale cannot be rewritten
    # (expiry and evidence forgets are not replayed in place), so it is replaced by a new checkpoint at once.
    code, out, _ = run_cli(capsys, "forget", "evidence", "e3", "--db", db_path)
    assert code == 0 and out["status"] == "forgotten" and out["effects"]["checkpoints_stale"] == []
    assert out["checkpoints_replaced"] == [cid] and out["checkpoints_stale"] == [] and "next_steps" not in out
    fresh = out["checkpoint_created"]
    code, out, _ = run_cli(capsys, "forget", "evidence", "e3", "--db", db_path)
    assert out["status"] == "absent"
    code, _, err = run_cli(capsys, "promote", "e3", "--db", db_path)
    assert code == 2 and "forgotten" in err

    dest = str(tmp_path / "restored.sqlite")
    code, out, _ = run_cli(capsys, "checkpoint", "restore", str(fresh), dest, "--db", db_path)
    assert code == 0 and out["evidence_removed"] == 0          # the new archive never held e2 or e3
    with sqlite3.connect(dest) as copy:
        assert copy.execute("SELECT count(*) FROM evidence WHERE id IN ('e2','e3')").fetchone()[0] == 0
    code, _, err = run_cli(capsys, "checkpoint", "restore", str(fresh), dest, "--db", db_path)
    assert code == 2 and "already exists" in err

    code, out, _ = run_cli(capsys, "checkpoint", "rebuild", "--db", db_path)
    assert code == 0 and out["deleted"] == []
    rebuilt = out["new_checkpoint"]["id"]
    code, out, _ = run_cli(capsys, "checkpoint", "prune", "--keep", "1", "--db", db_path)
    assert code == 0 and out["deleted"] == [fresh] and out["kept"] == [rebuilt]
    code, out, _ = run_cli(capsys, "forget", "partner", "r-secret", "--db", db_path)
    assert code == 0 and out["effects"]["deleted"] == 1
    code, out, _ = run_cli(capsys, "forget", "epoch", "e2", "--db", db_path)
    # e2 has no evidence left, but its belief revisions (from the sweep and the forget) are deleted with it
    assert code == 0 and out["status"] == "forgotten" and out["effects"]["deleted"] == 0
    assert out["effects"]["derived_deleted"]["belief_revisions"] == 2
    code, out, _ = run_cli(capsys, "memory", "deletion", "--db", db_path)
    assert code == 0 and len(out["items"]) == 9      # with the 3 archives the forgets replaced and the row naming the one the sweep left stale


def test_deletion_during_pack_registers_the_archive_stale(instance, tmp_path, monkeypatch):
    db, path = instance
    add(db, "keep")
    add(db, "secret", root="zz-race-root")
    real = checkpoints.archive.convert

    def convert_then_forget(*args, **kwargs):
        real(*args, **kwargs)  # the archive now holds 'secret'
        governance.forget_evidence(db, "secret", T0 + 1)  # commits before the checkpoint is registered

    monkeypatch.setattr(checkpoints.archive, "convert", convert_then_forget)
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 2)
    assert cp["status"] == "stale" and "deletion committed" in cp["warning"]
    assert checkpoints.listing(db)[0]["status"] == "stale"
    monkeypatch.setattr(checkpoints.archive, "convert", real)
    rebuilt = checkpoints.rebuild_stale(db, path, tmp_path / "cps", T0 + 3)
    assert rebuilt["deleted"] == [cp["id"]] and rebuilt["new_checkpoint"]["status"] == "valid"


def test_checkpoint_bookkeeping_is_not_a_deletion_race(instance, tmp_path):
    db, path = instance
    add(db, "a")
    c1 = checkpoints.create(db, path, tmp_path / "cps", T0)
    checkpoints.prune(db, T0 + 1, keep=1)
    c2 = checkpoints.create(db, path, tmp_path / "cps", T0 + 2)
    assert c1["status"] == c2["status"] == "valid" and "warning" not in c2


def test_a_setting_row_that_changes_nothing_is_not_a_deletion_race(instance, tmp_path, monkeypatch):
    """Review 2, finding 5: a row whose "from" is its "to" (a stated choice, setup's decline, a restore's unchanged
    value) written while the archive is written changes nothing, so the archive stays valid; a real change still
    counts, as a value of another type (1 to true) and a row that cannot be read do."""
    db, path = instance
    add(db, "a")
    real = checkpoints.archive.convert
    during = []

    def convert_then(*args, **kwargs):
        real(*args, **kwargs)
        during.pop(0)()

    monkeypatch.setattr(checkpoints.archive, "convert", convert_then)

    def log(effects):
        with store.write(db):
            db.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                       (store.SETTING_KIND, "console_artifact_upload", T0, effects))

    during.append(lambda: store.set_config(db, {"console_artifact_upload": False}, T0, by="owner:setup:declined",
                                           stated=["console_artifact_upload"]))
    during.append(lambda: log(json.dumps({"from": "off", "to": "off", "carried_by_restore": True})))
    for n in (1, 2):
        cp = checkpoints.create(db, path, tmp_path / f"cps{n}", T0 + n)
        assert cp["status"] == "valid" and "warning" not in cp
    for n, change in enumerate([lambda: store.set_config(db, {"console_artifact_upload": True}, T0),
                                lambda: log(json.dumps({"from": 1, "to": True})),
                                lambda: log("{not json")], 3):
        during.append(change)
        cp = checkpoints.create(db, path, tmp_path / f"cps{n}", T0 + n)
        assert cp["status"] == "stale" and "deletion committed" in cp["warning"]


def test_restore_invalidates_graphs_built_on_forgotten_datasets(instance, tmp_path):
    db, path = instance
    from neuroscifi.instance import datasets, graphs
    ids = datasets.simulate(db, "desk", T0, seed=3, steps=256)
    rev = graphs.learn(db, "desk", T0 + 1, train=ids["train"], validation=ids["validation"], holder="t")
    assert graphs.promote(db, rev, T0 + 2)["promoted"]
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 3)
    governance.forget_dataset(db, ids["train"], T0 + 4)
    out = checkpoints.restore(db, cp["id"], tmp_path / "r.sqlite", T0 + 5)
    with sqlite3.connect(tmp_path / "r.sqlite") as copy:
        assert copy.execute("SELECT status FROM graph_revisions WHERE id=?", (rev,)).fetchone()[0] == "invalidated"
        assert copy.execute("SELECT count(*) FROM graph_revisions WHERE status='active'").fetchone()[0] == 0
        assert copy.execute("SELECT blob FROM datasets WHERE id=?", (ids["train"],)).fetchone()[0] is None
    assert out["datasets_blanked"] == 1 and out["graphs_invalidated"] == [rev]


def test_forget_dataset_deletes_the_lesion_and_coactivation_effects_measured_on_it_also_in_a_restore(instance,
                                                                                                      tmp_path):
    """graph_effects rows are measurements on one dataset: forgetting the dataset deletes them, live and in a
    restored copy of an older archive, while effects measured on other datasets stay."""
    db, path = instance
    from neuroscifi.instance import datasets, graphs
    ids = datasets.simulate(db, "desk", T0, seed=3, steps=256)
    rev = graphs.learn(db, "desk", T0 + 1, train=ids["train"], validation=ids["validation"], holder="t")
    assert graphs.promote(db, rev, T0 + 2)["promoted"]
    graphs.lesion(db, rev, ids["heldout"], T0 + 3)
    graphs.functional_map(db, ids["heldout"], T0 + 4)
    graphs.functional_map(db, ids["train"], T0 + 5)
    count = "SELECT count(*) FROM graph_effects WHERE dataset_id=?"
    kept = db.execute(count, (ids["train"],)).fetchone()[0]
    assert db.execute(count, (ids["heldout"],)).fetchone()[0] > 0 and kept > 0
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 6)
    out = governance.forget_dataset(db, ids["heldout"], T0 + 7)
    assert db.execute(count, (ids["heldout"],)).fetchone()[0] == 0
    assert out["effects"]["graph_effects_deleted"] > 0
    assert db.execute(count, (ids["train"],)).fetchone()[0] == kept
    restored = checkpoints.restore(db, cp["id"], tmp_path / "r.sqlite", T0 + 8)
    assert restored["graph_effects_removed"] == out["effects"]["graph_effects_deleted"]
    with closing(sqlite3.connect(tmp_path / "r.sqlite")) as copy:
        assert copy.execute(count, (ids["heldout"],)).fetchone()[0] == 0
        assert copy.execute(count, (ids["train"],)).fetchone()[0] == kept


def test_restore_scrubs_roots_forgotten_after_the_checkpoint(instance, tmp_path):
    db, path = instance
    from neuroscifi.instance import evidence
    root = "Alice-restore-zq"
    evidence.start_epoch(db, "e", T0)
    for i, bit in enumerate((0, 1, 1)):
        evidence.observe(db, {"id": f"w{i}", "epoch": "e", "channel": "word", "action": 0, "bit": bit,
                              "root": root}, T0 + i)
    evidence.observe(db, {"id": "c0", "epoch": "e", "channel": "camera", "action": 0, "bit": 0,
                          "root": "cam-a"}, T0 + 5)
    db.execute("INSERT INTO decisions(epoch,state_version,decision,scope,reason,created_at) VALUES(?,?,?,?,?,?)",
               ("e", 1, "ask", f"partner:{root}", f"partner {root} is still ambiguous; ask", T0 + 6))
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 7)
    governance.forget_partner(db, root, T0 + 8)
    out = checkpoints.restore(db, cp["id"], tmp_path / "r.sqlite", T0 + 9)
    assert out["evidence_removed"] == 3
    with sqlite3.connect(tmp_path / "r.sqlite") as copy:
        text = "\n".join(str(v) for (t,) in copy.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                         for row in copy.execute(f"SELECT * FROM {t}") for v in row if not isinstance(v, bytes))
        assert root not in text
        live_roots = db.execute("SELECT digest,kind,forgotten_at FROM forgotten_roots").fetchall()
        assert copy.execute("SELECT digest,kind,forgotten_at FROM forgotten_roots").fetchall() == live_roots
        assert copy.execute("SELECT scope FROM decisions").fetchone()[0] == f"partner:#{live_roots[0][0]}"
    assert root.encode() not in (tmp_path / "r.sqlite").read_bytes()
    assert out["derived_rows_scrubbed"] > 0


def test_restore_drops_voice_sessions_and_audio_forgotten_after_the_checkpoint(instance, tmp_path):
    """A voice session forgotten after a checkpoint, and raw audio swept since, stay gone in a restored copy even
    from an archive that was not rewritten (rewrite=False: the replay is the guarantee); deletion_log keeps only a
    digest label (no session id, no transcript text)."""
    db, path = instance
    from neuroscifi.voice import transcripts as tx
    secret = "my bank PIN is 4417-zq"
    gone = tx.start_session(db, "owner", "console:x", "voice_text", T0)
    seg = tx.upsert(db, gone, "u1", speaker="user", source="asr", status="final", text=secret, now=T0 + 1)
    tx.retain_audio(db, seg["id"], b"\x01\x02" * 50, 16000, T0 + 1, 24)
    kept = tx.start_session(db, "owner", "console:x", "voice_text", T0 + 2)
    swept = tx.upsert(db, kept, "u1", speaker="user", source="asr", status="final", text="keep me", now=T0 + 3)
    tx.retain_audio(db, swept["id"], b"\x03" * 100, 16000, T0 + 3, 1)
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 4)
    assert tx.forget_session(db, gone, now=T0 + 5, rewrite=False)["segments"] == 1
    assert tx.sweep(db, T0 + 2 * 3600) == 1                     # the kept session's audio expired since
    out = checkpoints.restore(db, cp["id"], tmp_path / "r.sqlite", T0 + 2 * 3600 + 1)
    assert out["voice_sessions_removed"] == 1 and out["voice_audio_removed"] == 1   # the swept row
    with sqlite3.connect(tmp_path / "r.sqlite") as copy:
        assert [r[0] for r in copy.execute("SELECT id FROM voice_sessions")] == [kept]
        assert [r[0] for r in copy.execute("SELECT text FROM voice_segments")] == ["keep me"]
        assert copy.execute("SELECT count(*) FROM voice_audio").fetchone()[0] == 0
    assert secret.encode() not in (tmp_path / "r.sqlite").read_bytes()
    log = db.execute("SELECT target_kind,target_id,effects FROM deletion_log").fetchall()
    assert len(log) == 1 and log[0][0] == "voice_session" and log[0][1].startswith("voice_session:#")
    assert gone not in str(log) and secret not in str(log)
    assert db.execute("SELECT status FROM checkpoints WHERE id=?", (cp["id"],)).fetchone()[0] == "stale"
    raw = tmp_path / "raw.sqlite"                                # the guarantee is the replay, not an accident
    checkpoints.restore(db, cp["id"], raw, T0 + 2 * 3600 + 1, apply_tombstones=False)
    with sqlite3.connect(raw) as copy:
        assert copy.execute("SELECT count(*) FROM voice_sessions").fetchone()[0] == 2


def _as_schema_10(db):
    """Put a live individual back at schema 10: web_forgotten with the v10 kind CHECK (no voice kind), and without
    migration 12's node keys, enrolments and nonces, migration 13's retired keys or migration 14's consolidated
    readings (nor the MCS tables of 22 and 23, whose triggers name the consolidated readings, and one of which
    migration 24 adds a column to; nor the learning record of 28, whose triggers name the MCS predictions)."""
    learning = db.execute("SELECT type, name FROM sqlite_master WHERE name LIKE 'learning^_%' ESCAPE '^' AND type "
                          "IN ('trigger','table') ORDER BY type DESC").fetchall()
    db.executescript("BEGIN IMMEDIATE; " + "".join(f"DROP {kind.upper()} IF EXISTS {name}; " for kind, name in learning)
                     + "COMMIT;")
    db.executescript("BEGIN IMMEDIATE; DROP TABLE mcs_refs; DROP TABLE mcs_predictions; DROP TABLE mcs_profiles; "
                     "DROP TABLE mcs_proposals; DROP TABLE mcs_deficiencies; DROP TABLE mcs_holds; "
                     "DROP TABLE mcs_counts; "
                     "DROP TABLE forgotten_scopes; DROP TRIGGER graph_erased_stays_invalidated; "
                     "DROP TRIGGER graph_revisions_never_deleted; "
                     "DROP TABLE evidence_consolidated; "
                     "DROP INDEX tombstones_epoch_seq; "
                     "DROP TABLE node_keys_retired; DROP TABLE node_enrolments; DROP TABLE node_nonces; "
                     + "".join(f"ALTER TABLE autonomy_nodes DROP COLUMN {c}; "
                               for c in ("alg", "public_key", "key_fingerprint", "signed")) + "COMMIT;")
    db.executescript("BEGIN IMMEDIATE; CREATE TABLE wf10(kind TEXT NOT NULL CHECK(kind IN ('task','knowledge',"
                     "'source_url','source_domain')), digest TEXT NOT NULL, forgotten_at REAL NOT NULL, "
                     "PRIMARY KEY(kind, digest)); INSERT INTO wf10 SELECT * FROM web_forgotten; "
                     "DROP TABLE web_forgotten; ALTER TABLE wf10 RENAME TO web_forgotten; "
                     "PRAGMA user_version=10; COMMIT;")


def _forget_voice_v10(db, session_id, now):
    """A voice forget as software before migration 11 recorded it: kind 'task', subject "voice:<id>"."""
    with store.write(db):
        governance._delete_voice_session(db, session_id)
        digest = governance.web_digest(store.birth(db)["instance_id"], "task", f"voice:{session_id}")
        db.execute("INSERT INTO web_forgotten(kind,digest,forgotten_at) VALUES('task',?,?)", (digest, now))
        governance._web_finish(db, "voice_session", "voice_session:#" + digest, {}, now)


def test_a_schema_10_checkpoint_restored_onto_11_replays_old_and_new_voice_tombstones(instance, tmp_path):
    """Voice tombstones written before migration 11 (kind 'task') and after it (kind 'voice_session') both drop
    their sessions from a schema-10 archive restored by schema-11 software; the archive's own tombstone is
    relabelled by the restore's migration."""
    db, path = instance
    from neuroscifi.instance import schema
    from neuroscifi.voice import transcripts as tx
    _as_schema_10(db)
    ids = [tx.start_session(db, "owner", "console:x", "voice_text", T0 + i) for i in range(4)]
    for i, sid in enumerate(ids):
        tx.upsert(db, sid, "u1", speaker="user", source="asr", status="final", text=f"said {i}", now=T0 + 10 + i)
    _forget_voice_v10(db, ids[0], T0 + 20)                       # before the checkpoint
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 21)
    _forget_voice_v10(db, ids[1], T0 + 22)                       # after it, still on schema 10
    assert schema.migrate(db) == schema.SCHEMA_VERSION >= 11     # the live instance upgrades
    assert sorted(k for (k,) in db.execute("SELECT kind FROM web_forgotten")) == ["voice_session"] * 2
    tx.forget_session(db, ids[2], now=T0 + 23)                   # after the upgrade
    out = checkpoints.restore(db, cp["id"], tmp_path / "r.sqlite", T0 + 30)
    assert out["voice_sessions_removed"] == 2
    with sqlite3.connect(tmp_path / "r.sqlite") as copy:
        assert copy.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert [r[0] for r in copy.execute("SELECT id FROM voice_sessions")] == [ids[3]]
        assert [r[0] for r in copy.execute("SELECT text FROM voice_segments")] == ["said 3"]
        assert sorted(k for (k,) in copy.execute("SELECT kind FROM web_forgotten")) == ["voice_session"] * 3
    # A live tombstone that kept the legacy kind (no deletion_log row to relabel it by) is replayed as well.
    with store.write(db):
        db.execute("DELETE FROM deletion_log WHERE target_kind='voice_session'")
        db.execute("UPDATE web_forgotten SET kind='task' WHERE kind='voice_session'")
    out = checkpoints.restore(db, cp["id"], tmp_path / "r2.sqlite", T0 + 31)
    assert out["voice_sessions_removed"] == 2


def test_verify_decodes_next_to_the_archive(instance, tmp_path, monkeypatch):
    db, path = instance
    add(db, "a")
    cp = checkpoints.create(db, path, tmp_path / "cps", T0)
    seen = []
    real = checkpoints.archive.unpack

    def spy(source, dest):
        seen.append(os.path.dirname(os.path.dirname(dest.name)))
        return real(source, dest)

    monkeypatch.setattr(checkpoints.archive, "unpack", spy)
    assert checkpoints.verify(db, cp["id"], T0 + 1)["ok"]
    assert seen == [str(tmp_path / "cps")]
    assert sorted(p.name for p in (tmp_path / "cps").iterdir()) == [os.path.basename(cp["path"])]


def test_create_tightens_an_existing_folder(instance, tmp_path):
    db, path = instance
    folder = tmp_path / "shared"
    folder.mkdir(mode=0o755)
    os.chmod(folder, 0o755)
    checkpoints.create(db, path, folder, T0)
    assert oct(folder.stat().st_mode & 0o777) == "0o700"


def test_create_pauses_without_room_for_a_full_copy(tmp_path):
    from neuroscifi.instance.errors import WritesPaused
    path = tmp_path / "i.sqlite"
    db = store.create(path, T0, config=store.InstanceConfig(min_free_bytes=2 ** 62))
    try:
        before = store.state_version(db)
        with pytest.raises(WritesPaused, match="checkpoint needs"):
            checkpoints.create(db, path, tmp_path / "cps", T0)
        assert list((tmp_path / "cps").iterdir()) == [] and checkpoints.listing(db) == []
        assert store.state_version(db) == before
    finally:
        db.close()


def test_prune_keeps_the_newest_valid_archives(instance, tmp_path):
    db, path = instance
    add(db, "a")
    made = [checkpoints.create(db, path, tmp_path / "cps", T0 + i) for i in range(4)]
    os.unlink(made[0]["path"])
    out = checkpoints.prune(db, T0 + 10, keep=2)
    assert out == {"kept": [made[3]["id"], made[2]["id"]], "deleted": [made[1]["id"]], "missing": [made[0]["id"]]}
    status = {c["id"]: c["status"] for c in checkpoints.listing(db)}
    assert [status[c["id"]] for c in made] == ["missing", "deleted", "valid", "valid"]
    assert not os.path.exists(made[1]["path"]) and os.path.exists(made[2]["path"])
    log = db.execute("SELECT target_id,failure FROM deletion_log WHERE target_kind='checkpoint' ORDER BY id").fetchall()
    assert dict(log) == {str(made[1]["id"]): None, str(made[0]["id"]): log[1][1]} and "already gone" in log[1][1]
    assert checkpoints.prune(db, T0 + 11, keep=2)["deleted"] == []
    with pytest.raises(ValidationError):
        checkpoints.prune(db, T0, keep=0)
    rebuilt = checkpoints.rebuild_stale(db, path, tmp_path / "cps", T0 + 12, keep=1)
    assert rebuilt["pruned"]["kept"] == [rebuilt["new_checkpoint"]["id"]]
    assert sorted(rebuilt["pruned"]["deleted"]) == [made[2]["id"], made[3]["id"]]


def test_each_checkpoint_mutation_bumps_state_version_once(instance, tmp_path):
    db, path = instance
    add(db, "a")
    version = store.state_version(db)

    def bumped():
        nonlocal version
        now, version = store.state_version(db), store.state_version(db)
        return now

    start = version
    cp = checkpoints.create(db, path, tmp_path / "cps", T0)
    assert bumped() == start + 1
    checkpoints.verify(db, cp["id"], T0 + 1)
    assert bumped() == start + 2
    other = checkpoints.create(db, path, tmp_path / "cps", T0 + 2)
    os.unlink(other["path"])
    assert bumped() == start + 3
    checkpoints.verify(db, other["id"], T0 + 3)  # marks it missing
    assert bumped() == start + 4
    checkpoints.create(db, path, tmp_path / "cps", T0 + 4)
    assert bumped() == start + 5
    checkpoints.prune(db, T0 + 5, keep=1)  # deletes cp in one transaction
    assert bumped() == start + 6


def test_default_dir_is_per_instance(tmp_path):
    assert checkpoints.default_dir(tmp_path / "alice.sqlite") == tmp_path.resolve() / "alice.checkpoints"
    assert checkpoints.default_dir(tmp_path / "bob.sqlite") != checkpoints.default_dir(tmp_path / "alice.sqlite")


def test_checkpoint_excludes_retained_audio_past_its_ttl(instance, tmp_path):
    """Raw audio whose TTL has passed is never written into a new archive (L7), even when no sweep ran yet."""
    db, path = instance
    from neuroscifi.voice import transcripts as tx
    sid = tx.start_session(db, "owner", "console:x", "voice_text", T0)
    old = tx.upsert(db, sid, "u1", speaker="user", source="asr", status="final", text="old", now=T0 + 1)
    tx.retain_audio(db, old["id"], b"EXPIRED-PCM-" * 40, 16000, T0 + 1, 1)          # expires at T0 + 1 h
    new = tx.upsert(db, sid, "u2", speaker="user", source="asr", status="final", text="new", now=T0 + 2 * 3600)
    tx.retain_audio(db, new["id"], b"LIVE-PCM-" * 40, 16000, T0 + 2 * 3600, 24)
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 2 * 3600 + 5)
    out = tmp_path / "r.sqlite"
    checkpoints.restore(db, cp["id"], out, T0 + 2 * 3600 + 6, apply_tombstones=False)
    with sqlite3.connect(out) as copy:
        assert [r[0] for r in copy.execute("SELECT segment_id FROM voice_audio")] == [new["id"]]
    assert b"EXPIRED-PCM-" not in out.read_bytes() and b"LIVE-PCM-" in out.read_bytes()


KILL_DURING_PACK = """
import os, signal, sys
from pathlib import Path
from neuroscifi import archive
def killed(*args, **kwargs):
    os.kill(os.getpid(), signal.SIGKILL)       # kill -9 while the plaintext snapshot exists
archive.pack = killed
archive.convert("checkpoint", Path(sys.argv[1]), Path(sys.argv[2]))
"""


def _killed_checkpoint(path, out_dir):
    import subprocess
    import sys
    out_dir.mkdir(mode=0o700, exist_ok=True)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    proc = subprocess.run([sys.executable, "-c", KILL_DURING_PACK, str(path), str(out_dir / "x.nsfa")], env=env,
                          capture_output=True, timeout=60)
    assert proc.returncode == -9, proc.stderr.decode()[-400:]
    left = [p for p in out_dir.iterdir() if p.is_dir()]
    assert left and any((p / "snapshot.sqlite").exists() for p in left)   # what the kill leaves behind
    return left


def test_a_checkpoint_killed_mid_pack_leaves_no_copy_behind_after_the_next_checkpoint(instance, tmp_path):
    """T5-03: tmp*/snapshot.sqlite (a full copy) stayed in <db>.checkpoints for good after kill -9, so data
    forgotten afterwards survived there."""
    db, path = instance
    add(db, "secret-evidence")
    out = tmp_path / "cps"
    _killed_checkpoint(path, out)
    cp = checkpoints.create(db, path, out, T0)
    assert sorted(p.name for p in out.iterdir()) == [os.path.basename(cp["path"])]


def test_prune_and_console_start_remove_what_a_killed_checkpoint_left(instance, tmp_path):
    db, path = instance
    add(db, "secret-evidence")
    out = checkpoints.default_dir(path)
    _killed_checkpoint(path, out)
    assert checkpoints.prune(db, T0, keep=1, db_path=path)["deleted"] == []
    assert list(out.iterdir()) == []
    _killed_checkpoint(path, out)
    from neuroscifi.console.server import ConsoleServer
    server = ConsoleServer(path, 0)
    server.server_close()
    assert list(out.iterdir()) == []


def test_an_abandoned_rc1_working_folder_is_removed_but_a_live_one_is_kept(instance, tmp_path):
    from neuroscifi import archive
    db, path = instance
    cp = checkpoints.create(db, path, tmp_path / "cps", T0)
    legacy = tmp_path / "cps" / "tmpab12cd"
    legacy.mkdir()
    (legacy / "snapshot.sqlite").write_bytes(b"copy")
    os.utime(legacy, (time.time() - 2 * archive.LEGACY_AGE,) * 2)
    unrelated = tmp_path / "cps" / "tmpkeep"
    unrelated.mkdir()
    (unrelated / "notes.txt").write_text("not ours")
    os.utime(unrelated, (time.time() - 2 * archive.LEGACY_AGE,) * 2)
    with archive.partial_dir(tmp_path / "cps") as live:
        assert checkpoints.prune(db, T0, keep=1)["kept"] == [cp["id"]]
        assert live.is_dir() and not legacy.exists() and unrelated.is_dir()
    assert not live.exists()


def test_restore_keeps_a_node_revoked_after_the_checkpoint_revoked(instance, tmp_path):
    """T5-C03: a research node revoked after the checkpoint came back active (and owning its sessions)."""
    from neuroscifi.webcortex import nodes
    db, path = instance
    nodes.enrol(db, "device-fp-1", "family-fp", "phone", T0)
    nodes.enrol(db, "device-fp-2", "family-fp", "tablet", T0)
    device = nodes.device_digest(db, "device-fp-1")
    with store.write(db):
        db.execute("INSERT INTO autonomy_sessions(session,family,owner,acquired_at,expires_at) VALUES('s1',?,?,?,?)",
                   ("family", device, T0, T0 + 900))
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 1)
    assert nodes.revoke(db, "phone", T0 + 2) == 1
    out = checkpoints.restore(db, cp["id"], tmp_path / "r.sqlite", T0 + 3)
    assert out["node_revocations_applied"] == 1
    copy = store.open_existing(tmp_path / "r.sqlite")
    try:
        assert nodes.node(copy, device) is None
        assert [n["label"] for n in nodes.listing(copy) if n["revoked_at"] is None] == ["tablet"]
        assert copy.execute("SELECT count(*) FROM autonomy_sessions WHERE owner=?", (device,)).fetchone()[0] == 0
    finally:
        copy.close()


def _node_key():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from nodekeys import NodeKey
    return NodeKey()


def _attested(db, device, family, key, now):
    from neuroscifi.webcortex import nodes
    nodes.attest(db, device, family, key.attestation(nodes.challenge(db, device, family, "pocket", now)), now + 1)
    return nodes.approve(db, key.fingerprint, "phone", now + 2)


def _old_key_verifies(copy, device, family, key):
    """Whether a request signed with `key` is accepted by the restored copy for that device."""
    from neuroscifi.webcortex import nodes
    from neuroscifi.webcortex.signing import SignatureError
    now = time.time()
    h = key.headers("research_cancel", b'{"id":"x"}', timestamp=now)
    try:
        nodes.verify_request(copy, device, family, "POST", "/api/research_cancel", b'{"id":"x"}', h["X-NSF-Timestamp"],
                             h["X-NSF-Nonce"], h["X-NSF-Signature"], now)
        return True
    except SignatureError as refused:
        return refused.code


@pytest.mark.parametrize("revoked_first", [True, False])
def test_restore_never_brings_back_a_retired_node_key(instance, tmp_path, revoked_first):
    """Security review A-2: the owner revokes a node's key K1 (or the node simply re-enrols with K2), then restores a
    checkpoint from before that. The restored copy held K1 as live (0 revocations applied: the device's live row is
    not revoked any more). Revoking and replacing a key now retires its fingerprint, and the replay revokes any
    restored row holding a retired key."""
    from neuroscifi.webcortex import nodes
    db, path = instance
    device, fam = nodes.device_digest(db, "dev-1"), nodes.state.family_digest(db, "fam-1")
    k1, k2 = _node_key(), _node_key()
    _attested(db, device, fam, k1, T0)
    with store.write(db):
        db.execute("INSERT INTO autonomy_sessions(session,family,owner,acquired_at,expires_at) VALUES('s1',?,?,?,?)",
                   (fam, device, T0, T0 + 900))
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 10)
    if revoked_first:
        assert nodes.revoke(db, "phone", T0 + 20) == 1
    _attested(db, device, fam, k2, T0 + 30)
    assert nodes.node(db, device)["key_fingerprint"] == k2.fingerprint
    assert [r[0] for r in db.execute("SELECT fingerprint FROM node_keys_retired")] == [k1.fingerprint]
    out = checkpoints.restore(db, cp["id"], tmp_path / "r.sqlite", T0 + 40)
    assert out["node_revocations_applied"] == 1
    copy = store.open_existing(tmp_path / "r.sqlite")
    try:
        row = nodes._node_row(copy, device)
        assert row["key_fingerprint"] is None and row["revoked_at"] == (T0 + 20 if revoked_first else T0 + 32)
        assert _old_key_verifies(copy, device, fam, k1) == "node_revoked"
        assert copy.execute("SELECT count(*) FROM autonomy_sessions").fetchone()[0] == 0
        assert [r[0] for r in copy.execute("SELECT fingerprint FROM node_keys_retired")] == [k1.fingerprint]
    finally:
        copy.close()


def test_a_key_approved_again_after_revocation_is_live_again_and_restores_live(instance, tmp_path):
    """The same browser keeps its key: when the owner revokes it and later approves it again, it is no longer
    retired, so a restore does not revoke it."""
    from neuroscifi.webcortex import nodes
    db, path = instance
    device, fam = nodes.device_digest(db, "dev-1"), nodes.state.family_digest(db, "fam-1")
    key = _node_key()
    _attested(db, device, fam, key, T0)
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 10)
    nodes.revoke(db, "phone", T0 + 20)
    _attested(db, device, fam, key, T0 + 30)
    assert db.execute("SELECT count(*) FROM node_keys_retired").fetchone()[0] == 0
    checkpoints.restore(db, cp["id"], tmp_path / "r.sqlite", T0 + 40)
    copy = store.open_existing(tmp_path / "r.sqlite")
    try:
        assert nodes.node(copy, device)["key_fingerprint"] == key.fingerprint
        assert _old_key_verifies(copy, device, fam, key) is True
    finally:
        copy.close()


def test_restore_carries_over_recent_node_nonces(instance, tmp_path):
    """Security review A-5: a signed request accepted after the checkpoint was accepted again by the restored copy
    within its freshness window, because the nonce store rolled back with the restore."""
    from neuroscifi.webcortex import nodes
    from neuroscifi.webcortex.signing import SignatureError
    db, path = instance
    now = time.time()
    device, fam = nodes.device_digest(db, "dev-1"), nodes.state.family_digest(db, "fam-1")
    key = _node_key()
    _attested(db, device, fam, key, now)
    cp = checkpoints.create(db, path, tmp_path / "cps", now)
    h = key.headers("research_cancel", b'{"id":"x"}', timestamp=now)
    request = ("POST", "/api/research_cancel", b'{"id":"x"}', h["X-NSF-Timestamp"], h["X-NSF-Nonce"],
               h["X-NSF-Signature"])
    nodes.verify_request(db, device, fam, *request, now + 1)
    with store.write(db):          # a nonce older than the replay window is not carried over
        db.execute("INSERT INTO node_nonces(device,nonce,seen_at) VALUES(?,?,?)", (device, "o" * 16, now - 241))
    out = checkpoints.restore(db, cp["id"], tmp_path / "r.sqlite", now + 3)
    copy = store.open_existing(tmp_path / "r.sqlite")
    try:
        with pytest.raises(SignatureError) as refused:
            nodes.verify_request(copy, device, fam, *request, now + 4)
        assert refused.value.code == "replayed_request"
        assert [r[0] for r in copy.execute("SELECT nonce FROM node_nonces")] == [h["X-NSF-Nonce"]]
    finally:
        copy.close()
    assert out["node_revocations_applied"] == 0


EPOCH_DERIVED = ("evidence", "belief_revisions", "decisions", "pending", "changepoints", "epoch_contexts",
                 "epoch_streams")
NOTHING_LEFT = {**{t: 0 for t in (*EPOCH_DERIVED, "epoch_links")}, "note": None}


def _teach_epoch_with_every_derived_row(db, epoch, start, *, note=None):
    """An epoch holding a row in every table forget_epoch clears: evidence, revisions, three recorded decisions
    (with the question they open), a changepoint, its graph context, a stream, and a later epoch linked from it."""
    import numpy as np
    from neuroscifi.instance import evidence, executive
    evidence.start_epoch(db, epoch, start, note=note, context="panel")
    for i in range(4):
        evidence.observe(db, {"id": f"{epoch}-{start:.0f}-c{i}", "epoch": epoch, "channel": "camera",
                              "action": i % 2, "bit": i % 2, "root": "cam-room"}, start + i)
    for i, bit in enumerate((0, 1, 0, 1)):
        evidence.observe(db, {"id": f"{epoch}-{start:.0f}-w{i}", "epoch": epoch, "channel": "word", "action": 0,
                              "bit": bit, "root": "Bob-room"}, start + 10 + i)
    for i in range(3):
        executive.decide(db, epoch, start + 20 + i, record=True)
    rng = np.random.default_rng(5)
    evidence.attach_stream(db, epoch, rng.normal(size=(8, 2)), rng.normal(size=(8, 2)), start + 30)
    evidence.start_epoch(db, f"{epoch}-next", start + 31)
    with store.write(db):
        db.execute("INSERT INTO changepoints(epoch,scope,since_seq,pending_id,created_at,confirmed) "
                   "VALUES(?,'camera:cam-room',1,NULL,?,1)", (epoch, start + 32))
        db.execute("INSERT OR REPLACE INTO epoch_links(epoch,source_epoch,segments,pending_id,created_at) "
                   "VALUES(?,?,?,NULL,?)", (f"{epoch}-next", epoch, json.dumps({"mechanism": "mechanism@0"}),
                                            start + 33))


def _epoch_rows(path, epoch):
    """Rows naming `epoch` in each table forget_epoch clears, plus the epoch's note."""
    with closing(sqlite3.connect(path)) as copy:
        rows = {t: copy.execute(f"SELECT count(*) FROM {t} WHERE epoch=?", (epoch,)).fetchone()[0]
                for t in EPOCH_DERIVED}
        rows["epoch_links"] = copy.execute("SELECT count(*) FROM epoch_links WHERE epoch=? OR source_epoch=?",
                                           (epoch, epoch)).fetchone()[0]
        rows["note"] = copy.execute("SELECT note FROM epochs WHERE name=?", (epoch,)).fetchone()[0]
    return rows


def test_restore_never_brings_back_any_row_of_an_epoch_forgotten_after_the_checkpoint(instance, tmp_path):
    """MEM-08: a restore of an archive written before forget_epoch holds none of the forgotten epoch's evidence,
    belief revisions, decisions, questions, changepoints, links, graph context, streams or note."""
    db, path = instance
    _teach_epoch_with_every_derived_row(db, "room", T0, note="the owner's private note zq")
    before = _epoch_rows(path, "room")
    assert all(before[t] for t in (*EPOCH_DERIVED, "epoch_links")), before  # precondition: every table is hit
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 40)
    out = governance.forget_epoch(db, "room", T0 + 41)
    assert cp["id"] in out["effects"]["checkpoints_stale"]
    assert _epoch_rows(path, "room") == NOTHING_LEFT
    checkpoints.restore(db, cp["id"], tmp_path / "r.sqlite", T0 + 42)
    assert _epoch_rows(tmp_path / "r.sqlite", "room") == NOTHING_LEFT
    assert b"private note zq" not in (tmp_path / "r.sqlite").read_bytes()
    with closing(sqlite3.connect(tmp_path / "r.sqlite")) as copy:   # the linked epoch itself is kept
        assert copy.execute("SELECT count(*) FROM epochs WHERE name='room-next'").fetchone()[0] == 1


def test_restore_keeps_rows_of_an_epoch_name_reused_after_it_was_forgotten(instance, tmp_path):
    """The epoch forget is replayed only into archives written before it: an archive of the epoch name used again
    afterwards keeps the new rows."""
    db, path = instance
    _teach_epoch_with_every_derived_row(db, "room", T0)
    governance.forget_epoch(db, "room", T0 + 41)
    _teach_epoch_with_every_derived_row(db, "room", T0 + 100)
    again = _epoch_rows(path, "room")
    assert again["decisions"] == 3
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 140)
    checkpoints.restore(db, cp["id"], tmp_path / "r.sqlite", T0 + 141)
    assert _epoch_rows(tmp_path / "r.sqlite", "room") == again


def test_restore_rewrites_revision_causes_naming_an_event_forgotten_after_the_checkpoint(instance, tmp_path):
    """The live forget turns a revision cause `evidence:<id>` into evidence:#forgotten; a restore does the same."""
    from neuroscifi.instance import evidence
    db, path = instance
    evidence.start_epoch(db, "e", T0)
    for i, (event, channel) in enumerate((("secret-event-zq", "reference"), ("kept-zq", "camera"))):
        evidence.observe(db, {"id": event, "epoch": "e", "channel": channel, "action": 0, "bit": 1,
                              "root": "std"}, T0 + i)
    assert db.execute("SELECT count(*) FROM belief_revisions WHERE cause='evidence:secret-event-zq'").fetchone()[0]
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 2)
    governance.forget_evidence(db, "secret-event-zq", T0 + 3)
    checkpoints.restore(db, cp["id"], tmp_path / "r.sqlite", T0 + 4)
    with closing(sqlite3.connect(tmp_path / "r.sqlite")) as copy:
        restored = copy.execute("SELECT id, cause, summary FROM belief_revisions ORDER BY id").fetchall()
        assert len(restored) == 2
        assert restored == [db.execute("SELECT id, cause, summary FROM belief_revisions WHERE id=?", (r[0],))
                            .fetchone() for r in restored]
        assert copy.execute("SELECT count(*) FROM belief_revisions WHERE cause='evidence:secret-event-zq' "
                            "OR summary LIKE '%evidence:secret-event-zq%'").fetchone()[0] == 0


def test_forget_epoch_whose_evidence_all_expired_marks_archives_holding_its_derived_rows_stale(instance, tmp_path):
    """Swept evidence leaves the epoch's revisions, decisions and questions behind; an archive written after the
    sweep holds them, so forgetting the epoch must mark it stale even though no evidence row is removed."""
    db, path = instance
    _teach_epoch_with_every_derived_row(db, "room", T0)
    ttl = store.config(db).evidence_ttl_seconds
    assert governance.sweep(db, T0 + 40 + ttl)["expired"] == 8
    assert db.execute("SELECT count(*) FROM decisions WHERE epoch='room'").fetchone()[0] == 3
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 41 + ttl)
    out = governance.forget_epoch(db, "room", T0 + 42 + ttl)
    assert out["effects"]["deleted"] == 0 and out["effects"]["checkpoints_stale"] == [cp["id"]]
    assert checkpoints.listing(db)[0]["status"] == "stale"
    checkpoints.restore(db, cp["id"], tmp_path / "r.sqlite", T0 + 43 + ttl)
    assert _epoch_rows(tmp_path / "r.sqlite", "room") == NOTHING_LEFT


def test_a_restored_copy_remembers_the_forget_so_an_older_archive_restored_from_it_stays_clean(instance, tmp_path):
    """Found in review: a restore replayed the epoch forget into the copy but left no record of it there. The copy
    is a whole individual; restoring an OLDER archive from it brought back the revisions, three decisions, the
    question, the context, the link and the owner's note. The copy now carries the forget, as it carries
    tombstones."""
    db, path = instance
    _teach_epoch_with_every_derived_row(db, "room", T0, note="private note zq")
    older = checkpoints.create(db, path, tmp_path / "cps", T0 + 40)
    newer = checkpoints.create(db, path, tmp_path / "cps", T0 + 41)
    governance.forget_epoch(db, "room", T0 + 42)
    checkpoints.restore(db, newer["id"], tmp_path / "r1.sqlite", T0 + 43)
    assert _epoch_rows(tmp_path / "r1.sqlite", "room") == NOTHING_LEFT
    with closing(store.open_existing(tmp_path / "r1.sqlite")) as first:
        kept = first.execute("SELECT count(*) FROM deletion_log WHERE target_kind='epoch' AND target_id='room'")
        assert kept.fetchone()[0] == 1
        assert {status for (status,) in first.execute("SELECT status FROM checkpoints")} == {"stale"}
        checkpoints.restore(first, older["id"], tmp_path / "r2.sqlite", T0 + 44)
        assert _epoch_rows(tmp_path / "r2.sqlite", "room") == NOTHING_LEFT
        assert b"private note zq" not in (tmp_path / "r2.sqlite").read_bytes()
        # the second copy carries the record too (once), so the chain can go on
        with closing(store.open_existing(tmp_path / "r2.sqlite")) as second:
            assert second.execute("SELECT count(*) FROM deletion_log WHERE target_kind='epoch'").fetchone()[0] == 1
        checkpoints.restore(first, older["id"], tmp_path / "r2b.sqlite", T0 + 45)      # again: still one record
        with closing(store.open_existing(tmp_path / "r2b.sqlite")) as second:
            assert second.execute("SELECT count(*) FROM deletion_log WHERE target_kind='epoch'").fetchone()[0] == 1


def test_an_epoch_of_the_same_name_created_in_a_restored_copy_survives_that_copys_own_restores(instance, tmp_path):
    """The carried forget is dated in the copy's own history (after its state version at the restore), so a new
    epoch named like the forgotten one, created and archived in the copy afterwards, is not mistaken for it."""
    db, path = instance
    _teach_epoch_with_every_derived_row(db, "room", T0)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 40)
    governance.forget_epoch(db, "room", T0 + 41)
    copy_path = tmp_path / "r1.sqlite"
    checkpoints.restore(db, archive["id"], copy_path, T0 + 42)
    with closing(store.open_existing(copy_path)) as first:
        _teach_epoch_with_every_derived_row(first, "room", T0 + 100)
        again = checkpoints.create(first, copy_path, tmp_path / "cps2", T0 + 150)
        checkpoints.restore(first, again["id"], tmp_path / "r2.sqlite", T0 + 151)
    rows = _epoch_rows(tmp_path / "r2.sqlite", "room")
    assert rows["evidence"] == 8 and rows["decisions"] == 3 and rows["belief_revisions"] > 0, rows
    assert rows["epoch_contexts"] == 1 and rows["epoch_links"] == 1, rows


def test_a_forget_during_a_long_restore_leaves_no_frame_in_the_wal(instance, tmp_path, monkeypatch):
    """Review L4: the restore's read snapshot stays open for the whole replay, so a forget committed meanwhile could
    not truncate the WAL ("busy"), and the frames of the rows it removed stayed until some later checkpoint. The
    WAL is truncated as soon as the snapshot ends when the file changed during it."""
    db, path = instance
    add(db, "keep")
    add(db, "secret", root="zz-secret-root")
    cp = checkpoints.create(db, path, tmp_path / "cps", T0)
    wal = path.with_name(path.name + "-wal")
    replay, seen = checkpoints._replay, {}

    def replay_with_a_forget(copy, forgets, now):
        other = store.connect(path)
        try:
            seen["forget"] = governance.forget_evidence(other, "secret", T0 + 1)["effects"]["wal_checkpoint"]
        finally:
            other.close()
        seen["wal_during"] = wal.stat().st_size if wal.exists() else 0
        return replay(copy, forgets, now)
    monkeypatch.setattr(checkpoints, "_replay", replay_with_a_forget)
    checkpoints.restore(db, cp["id"], tmp_path / "r.sqlite", T0 + 2)
    assert seen["forget"] == "busy" and seen["wal_during"] > 0      # the forget could not truncate while it ran
    assert not wal.exists() or wal.stat().st_size == 0
    assert b"zz-secret-root" not in path.read_bytes()


# ---- the settings a restore carries (OMNIMIND lane S, audit-cognition hazard 6) -----------------------------------
# The rule (checkpoints.CARRIED_SETTINGS' comment): every setting the owner may change with `nsf config` - exactly
# store._SETTABLE - is the owner's current choice and is carried into a restored copy; the settings fixed at `nsf init`
# are not settable and stay as the archive has them. A value other than the default for each, to prove the carry.
CHANGED = {"ask_budget_per_epoch": 7, "ask_budget_window_seconds": 3600, "consolidation": False,
           "max_consolidated_rows": 500, "graph_rule_migration": False, "max_imagined_rows": 50,
           "imagined_lifetime_seconds": 7200, "quiet": True, "internal_state_history": False,
           "predictive_regulation": "shadow", "executive_rule": "information-v1", "decision_information": False,
           "imagine_what_if": False, "imagine_forecast": False, "imagine_retrospect": False, "imagine_scenarios": True,
           "imagine_max_seconds": 5.0, "imagine_max_bytes": 2 << 20, "broadcast": "log", "broadcast_threshold": 0.25,
           "artifact_max_bytes": 8 << 20, "artifact_store_max_bytes": 256 << 20,
           "artifact_adapters": ["example_adapter"], "form_learning": "apply",
           "console_artifacts": False, "console_artifact_upload": True, "mcs_observe": True,
           "mcs_plasticity": "propose"}


def test_a_restore_carries_exactly_the_settings_the_owner_may_change(instance, tmp_path):
    db, path = instance
    assert len(set(checkpoints.CARRIED_SETTINGS)) == len(checkpoints.CARRIED_SETTINGS)
    assert set(checkpoints.CARRIED_SETTINGS) == set(store._SETTABLE), (
        "a setting the owner may change must be carried by a restore (or this rule changes, with its reason)")
    assert set(CHANGED) == set(store._SETTABLE), "give the new setting a non-default value here"
    defaults = store.InstanceConfig()
    assert all(getattr(defaults, name) != value for name, value in CHANGED.items())
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 1)
    store.set_config(db, dict(CHANGED), T0 + 2)
    checkpoints.restore(db, cp["id"], tmp_path / "restored.sqlite", T0 + 3)
    copy = store.open_existing(tmp_path / "restored.sqlite")
    try:
        restored = store.config(copy)
    finally:
        copy.close()
    assert {name: getattr(restored, name) for name in CHANGED} == CHANGED


# ---- v1 R-c: the artifact sidecar and the nervous captures are part of a checkpoint --------------------------------
# Expected behaviour from the v1 spec (section 5 item 9): the archive holds the kept files' bytes and the action
# captures under the same hash; a restore brings back what its index rows and tasks still name and replays the same
# forgets, so a file or a capture whose source was forgotten after the checkpoint never comes back; an archive written
# before v1 (no such parts) restores as it did; Pocket's private database and certificate key are left out, said so.

KEEP_TASK, DROP_TASK = "aaaaaaaa-1111-4111-8111-aaaaaaaaaaaa", "bbbbbbbb-2222-4222-8222-bbbbbbbbbbbb"
KEPT_FILE, DROPPED_FILE = b"kept file: the owner's own notes\n", b"DROPPED-FILE-BYTES " * 40
KEPT_CAPTURE, DROPPED_CAPTURE = "kept capture body", "dropped capture body"


def _act_task(db, task_id):
    with store.write(db):
        db.execute("INSERT INTO web_tasks(id,objective,mode,status,origin,created_at,updated_at) "
                   "VALUES(?,?,?,?,?,?,?)", (task_id, "rename a.txt to b.txt", "act", "completed", "cli", T0, T0))


def _with_files_and_captures(db, path):
    """Two kept files and two action tasks with one capture each; returns (keep, drop, kept capture, dropped one)."""
    from neuroscifi.artifacts import store as A
    from neuroscifi.nervous import sidecar
    keep = A.add(db, KEPT_FILE, name="keep.txt", now=T0)
    drop = A.add(db, DROPPED_FILE, name="drop.bin", now=T0)
    _act_task(db, KEEP_TASK)
    _act_task(db, DROP_TASK)
    root = sidecar.folder(path)
    kept_capture, _ = sidecar.write(root, KEEP_TASK, "dom", KEPT_CAPTURE, T0)
    dropped_capture, _ = sidecar.write(root, DROP_TASK, "dom", DROPPED_CAPTURE, T0)
    return keep, drop, kept_capture, dropped_capture


def _lose_live_sidecars(path):
    """The live artifact sidecar and capture folder are deleted (a lost disk, a move to a new machine)."""
    import shutil
    from neuroscifi.artifacts import store as A
    from neuroscifi.nervous import sidecar
    for suffix in ("", "-wal", "-shm"):
        os.unlink(str(path.with_name(path.stem + A.SIDECAR_SUFFIX)) + suffix) if os.path.exists(
            str(path.with_name(path.stem + A.SIDECAR_SUFFIX)) + suffix) else None
    shutil.rmtree(sidecar.folder(path))


def _decoded(archive_path):
    import io
    from neuroscifi import archive
    out = io.BytesIO()
    with open(archive_path, "rb") as source:
        archive.unpack(source, out)
    return out.getvalue()


def _every_byte_under(folder):
    return b"".join(p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()) if folder.exists() else b""


def test_no_resurrection_of_files_or_captures_after_restore(instance, tmp_path):
    from neuroscifi.artifacts import store as A
    from neuroscifi.nervous import sidecar
    db, path = instance
    keep, drop, kept_capture, dropped_capture = _with_files_and_captures(db, path)
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 1)
    assert cp["holds"]["artifacts"] == 2 and cp["holds"]["captures"] == 2
    A.forget_artifact(db, drop.id, T0 + 2)
    governance.forget_research(db, DROP_TASK, T0 + 2)
    _lose_live_sidecars(path)                            # nothing left beside the live file to copy from

    out = tmp_path / "r.sqlite"
    res = checkpoints.restore(db, cp["id"], out, T0 + 3)
    assert res["artifacts_removed"] == 1 and res["artifacts_missing"] == 0 and res["captures_restored"] == 1
    with closing(store.open_existing(out, graph_migration=False)) as copy:
        assert A.read_bytes(copy, keep.id) == KEPT_FILE          # the bytes are back, from the checkpoint
        assert [r[0] for r in copy.execute("SELECT id FROM artifacts")] == [keep.id]
        assert copy.execute("SELECT name FROM sqlite_master WHERE name LIKE 'checkpoint!_%' ESCAPE '!'"
                            ).fetchall() == []
    restored_root = sidecar.folder(out)
    assert sidecar.read(restored_root, kept_capture)["body"] == KEPT_CAPTURE
    assert sidecar.read(restored_root, dropped_capture) is None
    assert not (restored_root / "captures" / DROP_TASK).exists()
    side = out.with_name(out.stem + A.SIDECAR_SUFFIX)
    assert b"DROPPED-FILE-BYTES" not in side.read_bytes() and b"DROPPED-FILE-BYTES" not in out.read_bytes()
    assert KEPT_FILE not in out.read_bytes()                  # the bytes live in the sidecar, not the individual
    assert oct(side.stat().st_mode & 0o777) == "0o600"
    assert oct((restored_root / "captures" / KEEP_TASK).stat().st_mode & 0o777) == "0o700"
    # opting out shows the guarantee is the replay, not an accident: both come back without it
    raw = tmp_path / "raw.sqlite"
    checkpoints.restore(db, cp["id"], raw, T0 + 3, apply_tombstones=False)
    with closing(store.open_existing(raw, graph_migration=False)) as copy:
        assert A.read_bytes(copy, drop.id) == DROPPED_FILE
    assert sidecar.read(sidecar.folder(raw), dropped_capture)["body"] == DROPPED_CAPTURE


def test_a_rewrite_after_a_forget_takes_the_files_bytes_and_captures_out_of_the_archive(instance, tmp_path):
    from neuroscifi.artifacts import store as A
    db, path = instance
    keep, drop, kept_capture, dropped_capture = _with_files_and_captures(db, path)
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 1)
    before = _decoded(cp["path"])
    assert b"DROPPED-FILE-BYTES" in before and KEPT_FILE in before
    A.forget_artifact(db, drop.id, T0 + 2)
    governance.forget_research(db, DROP_TASK, T0 + 2)
    done = checkpoints.rewrite_stale(db, T0 + 3)
    assert [r["id"] for r in done["rewritten"]] == [cp["id"]]
    after = _decoded(cp["path"])
    assert b"DROPPED-FILE-BYTES" not in after and KEPT_FILE in after
    assert dropped_capture.encode() not in after and kept_capture.encode() in after
    assert checkpoints.verify(db, cp["id"], T0 + 4)["ok"]


def test_an_archive_without_files_or_captures_restores_as_before(instance, tmp_path, monkeypatch):
    """An archive written before v1 holds the database alone: the restore takes the bytes from the live sidecar as it
    did, marks what is not there 'missing', and restores no capture."""
    from neuroscifi.artifacts import store as A
    from neuroscifi.nervous import sidecar
    db, path = instance
    keep, drop, kept_capture, _ = _with_files_and_captures(db, path)
    with monkeypatch.context() as m:                     # what software before v1 packed: the database file alone
        m.setattr(checkpoints, "_with_sidecars", lambda db_path, holds: checkpoints._without_cleanup)
        old = checkpoints.create(db, path, tmp_path / "cps", T0 + 1)
    assert "checkpoint_" not in _decoded(old["path"]).decode("latin-1")
    res = checkpoints.restore(db, old["id"], tmp_path / "a.sqlite", T0 + 2)
    assert res["artifact_bytes_copied"] == 2 and res["artifacts_missing"] == 0 and "captures_restored" not in res
    with closing(store.open_existing(tmp_path / "a.sqlite", graph_migration=False)) as copy:
        assert A.read_bytes(copy, keep.id) == KEPT_FILE
    assert sidecar.read(sidecar.folder(tmp_path / "a.sqlite"), kept_capture) is None
    _lose_live_sidecars(path)
    res = checkpoints.restore(db, old["id"], tmp_path / "b.sqlite", T0 + 3)
    assert res["artifacts_missing"] == 2 and res["artifact_bytes_copied"] == 0
    with closing(store.open_existing(tmp_path / "b.sqlite", graph_migration=False)) as copy:
        assert A.get(copy, keep.id).state == "missing"


def test_an_expired_capture_is_not_brought_back(instance, tmp_path):
    from neuroscifi.nervous import sidecar
    db, path = instance
    _, _, kept_capture, _ = _with_files_and_captures(db, path)
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 1)
    later = T0 + (sidecar.CAPTURE_DAYS + 1) * sidecar.DAY
    res = checkpoints.restore(db, cp["id"], tmp_path / "r.sqlite", later)
    assert res["captures_restored"] == 0 and res["captures_expired"] == 2
    assert sidecar.read(sidecar.folder(tmp_path / "r.sqlite"), kept_capture) is None


def test_the_checkpoint_says_its_size_what_it_holds_and_what_it_leaves_out(tmp_path, capsys):
    from neuroscifi.artifacts import store as A
    db_path = tmp_path / "i.sqlite"
    assert main(["init", "--db", str(db_path)]) == 0
    capsys.readouterr()
    db = store.connect(db_path)
    try:
        _with_files_and_captures(db, db_path)
    finally:
        db.close()
    code, out, _ = run_cli(capsys, "checkpoint", "create", "--db", str(db_path))
    assert code == 0
    assert out["holds"] == {"database_bytes": out["holds"]["database_bytes"], "artifacts": 2,
                            "artifact_bytes": len(KEPT_FILE) + len(DROPPED_FILE), "captures": 2,
                            "capture_bytes": out["holds"]["capture_bytes"]}
    assert out["holds"]["database_bytes"] > 0 and out["holds"]["capture_bytes"] > 0
    said = out["said"]
    assert "2 kept files" in said and "2 action captures" in said and "memory and settings" in said
    assert f"{out['bytes']:,} bytes" in said or "MB" in said or "kB" in said
    assert "Pocket" in said and "pair your phones again" in said
    # v1 F1 (security review LOW-3): the raw action captures and the kept files' bytes it holds, in one plain sentence
    assert checkpoints.HOLDS_RAW in said and "captured while acting" in said and "as private as your machine" in said
    code, out, _ = run_cli(capsys, "checkpoint", "restore", str(out["id"]), str(tmp_path / "r.sqlite"),
                           "--db", str(db_path))
    assert code == 0 and "Pocket" in out["not_in_checkpoint"] and "pair your phones again" in out[
        "not_in_checkpoint"]
    assert A.SIDECAR_SUFFIX and (tmp_path / ("r" + A.SIDECAR_SUFFIX)).exists()


def test_a_checkpoint_without_room_for_the_files_and_captures_stops_with_nothing_written(instance, tmp_path,
                                                                                          monkeypatch):
    """R-e (4): the free-space floor counts the parts beside the database; short of it, nothing is written."""
    from neuroscifi.instance.errors import WritesPaused
    db, path = instance
    _with_files_and_captures(db, path)
    before = store.state_version(db)
    reserve = store.config(db).min_free_bytes
    real = checkpoints.shutil.disk_usage

    def room_for_the_database_alone(where):
        usage = real(where)
        return usage._replace(free=path.stat().st_size + reserve + 1)
    monkeypatch.setattr(checkpoints.shutil, "disk_usage", room_for_the_database_alone)
    with pytest.raises(WritesPaused, match="kept files and action captures"):
        checkpoints.create(db, path, tmp_path / "cps", T0 + 1)
    assert list((tmp_path / "cps").iterdir()) == [] and checkpoints.listing(db) == []
    assert store.state_version(db) == before


def test_a_disk_that_fills_while_the_captures_are_packed_leaves_nothing_half_written(instance, tmp_path,
                                                                                     monkeypatch):
    """R-e (4): the disk fills in the middle of packing the new parts: no archive, no registry row, no working copy,
    no marker; the next checkpoint works."""
    import errno
    from neuroscifi.nervous import sidecar
    db, path = instance
    _with_files_and_captures(db, path)
    before = store.state_version(db)
    real_open, calls = os.open, []

    def fills_up(name, *args, **kwargs):
        if str(name).endswith(sidecar.SUFFIX):
            calls.append(name)
            if len(calls) == 2:
                raise OSError(errno.ENOSPC, "No space left on device")
        return real_open(name, *args, **kwargs)
    monkeypatch.setattr(sidecar.os, "open", fills_up)
    with pytest.raises(OSError, match="No space left"):
        checkpoints.create(db, path, tmp_path / "cps", T0 + 1)
    monkeypatch.undo()
    assert len(calls) == 2
    assert list((tmp_path / "cps").iterdir()) == [] and checkpoints.listing(db) == []
    assert list(checkpoints.default_dir(path).glob(".in-progress.*")) == []
    assert store.state_version(db) == before
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 2)
    assert cp["holds"]["captures"] == 2 and checkpoints.verify(db, cp["id"], T0 + 3)["ok"]
