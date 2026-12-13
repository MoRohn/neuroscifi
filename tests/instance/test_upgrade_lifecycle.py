"""v1 R-e (2): an individual made by NeuroSciFi 0.7.0 is upgraded by the current software, whatever its head schema.

0.7.0 (commit 9e4570a) wrote schema 13: its file is built here from the first 13 migrations of the append-only list
(test_migrations.py's way) and filled with the rows of a real individual: evidence in an epoch, the owner's knowledge,
a partner forgotten AFTER a checkpoint was taken, and that checkpoint, packed as 0.7.0 packed one (the database file
alone) and registered. Schema 13 has no artifact store (it came with schema 20), so the artifact case is a file at
schema 20, the first that can hold one. Opened by the current software, the file is migrated to the head schema with
its safety copy taken first (store._safety_copy); every row it held is kept, the forgotten partner stays forgotten
(also when the old checkpoint is restored), and the safety copy restores to a working individual (the rollback)."""
from collections import Counter
from contextlib import closing
import os
from pathlib import Path
import sqlite3

import pytest

from neuroscifi import archive
from neuroscifi.artifacts import store as A
from neuroscifi.instance import checkpoints, evidence, governance, schema, store
from neuroscifi.webcortex import knowledge
from conftest import T0

V070 = 13               # PRAGMA user_version of a 0.7.0 file (git show 9e4570a:src/neuroscifi/instance/schema.py)
FIRST_ARTIFACTS = 20    # the first schema with the artifact store (ADR-071)
FORGOTTEN = "Bob-x"
ARTIFACT_BYTES = b"kept before the upgrade\n"


def _tables(db):
    return [n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
                                     "ORDER BY name")]


def _columns(db, table):
    return [row[1] for row in db.execute(f"PRAGMA table_info({table})")]


def _rows(db, table, columns):
    """The rows' values of `columns`; the state counter left out (each registered checkpoint moves it on)."""
    where = " WHERE name!='state_version'" if table == "counters" else ""
    return Counter(db.execute(f"SELECT {','.join(columns)} FROM {table}{where}").fetchall())


def _source(tmp_path, with_artifact):
    """A current individual: evidence of two partners, the owner's knowledge, maybe an artifact. Returns (path of
    the individual before the forget, path after it, the artifact's id or None)."""
    path = tmp_path / "source.sqlite"
    db = store.create(path, T0)
    evidence.start_epoch(db, "desk", T0)
    for i in range(6):
        for root in ("ana", FORGOTTEN):
            evidence.observe(db, {"id": f"{root}-{i}", "epoch": "desk", "channel": "word", "action": i % 2,
                                  "bit": i % 2, "root": root}, T0 + 10 + i)
    knowledge.assert_fact(db, "The lab key is in the top drawer.", T0 + 20)
    artifact = A.add(db, ARTIFACT_BYTES, name="kept.txt", now=T0 + 21).id if with_artifact else None
    before = tmp_path / "before.sqlite"
    with closing(sqlite3.connect(before)) as copy:
        db.backup(copy)
    governance.forget_partner(db, FORGOTTEN, T0 + 30)
    db.close()
    return before, path, artifact


def _old_file(path, source, version):
    """A file at `version`: MIGRATIONS[:version], filled with the source's rows of those tables and columns."""
    raw = sqlite3.connect(path, isolation_level=None)
    for number, script in enumerate(schema.MIGRATIONS[:version], start=1):
        raw.executescript("BEGIN;" + script + f";PRAGMA user_version={number};COMMIT;")
    raw.execute("ATTACH DATABASE ? AS src", (str(source),))
    raw.execute("BEGIN")
    for table in _tables(raw):
        columns = ",".join(_columns(raw, table))
        raw.execute(f"INSERT INTO main.{table}({columns}) SELECT {columns} FROM src.{table}")
    raw.execute("COMMIT")
    raw.execute("DETACH DATABASE src")
    raw.close()
    return path


def _old_checkpoint(live, archived, folder):
    """The archive 0.7.0 wrote (the database alone, archive.convert 'checkpoint'), registered in `live`."""
    folder.mkdir(mode=0o700)
    out = folder / "checkpoint-20270115T080000Z-1.nsfa"
    archive.convert("checkpoint", archived, out, methods=archive.COLD)
    with closing(sqlite3.connect(live)) as raw, raw:
        raw.execute("INSERT INTO checkpoints(path,policy,sha256,bytes,state_version,max_evidence_seq,created_at,"
                    "status) VALUES(?,?,?,?,?,?,?,?)", (str(out), "cold", checkpoints._sha256(out), out.stat().st_size,
                                                        1, 12, T0 + 25, "valid"))


def _forgotten_held(db):
    """What a copy still holds of the forgotten partner: its evidence rows and its name in any belief summary."""
    rows = db.execute("SELECT count(*) FROM evidence WHERE root=?", (FORGOTTEN,)).fetchone()[0]
    named = db.execute("SELECT count(*) FROM belief_revisions WHERE summary LIKE ?", (f"%{FORGOTTEN}%",)).fetchone()[0]
    return rows + named


@pytest.mark.parametrize("version", [V070, FIRST_ARTIFACTS], ids=["0.7.0", "schema-20-with-an-artifact"])
def test_an_old_individual_upgrades_keeps_every_row_and_its_safety_copy_rolls_back(tmp_path, version, monkeypatch):
    monkeypatch.delenv(store.MIGRATE_WITHOUT_CHECKPOINT, raising=False)
    before, after, artifact = _source(tmp_path, with_artifact=version >= FIRST_ARTIFACTS)
    live = _old_file(tmp_path / "live.sqlite", after, version)
    old_archive = _old_file(tmp_path / "archived.sqlite", before, version)
    _old_checkpoint(live, old_archive, checkpoints.default_dir(live))
    if artifact:                     # the bytes beside it, as the store of that time kept them
        os.replace(after.with_name(after.stem + A.SIDECAR_SUFFIX), live.with_name(live.stem + A.SIDECAR_SUFFIX))
    with closing(sqlite3.connect(live)) as raw:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == version
        held = {t: (_columns(raw, t), _rows(raw, t, _columns(raw, t))) for t in _tables(raw)}
        assert raw.execute("SELECT count(*) FROM web_knowledge").fetchone()[0] == 1
        assert raw.execute("SELECT count(*) FROM forgotten_roots").fetchone()[0] == 1
        assert _forgotten_held(raw) == 0

    db = store.open_existing(live)                 # the current software: migrate, its safety copy first
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        for table, (columns, rows) in held.items():           # every row kept (the old columns of it)
            assert not rows - _rows(db, table, columns), table
        assert _forgotten_held(db) == 0
        registry = checkpoints.listing(db)
        assert len(registry) == 2                              # the 0.7.0 checkpoint and the safety copy
        old_id, safety = registry[0]["id"], registry[1]
        if artifact:
            assert A.read_bytes(db, artifact) == ARTIFACT_BYTES

        # the old checkpoint, taken before the forget, restores without the forgotten partner
        copy_path = tmp_path / "from-0.7.0.sqlite"
        checkpoints.restore(db, old_id, copy_path, T0 + 40)
        with closing(store.open_existing(copy_path, graph_migration=False)) as copy:
            assert _forgotten_held(copy) == 0
            assert copy.execute("SELECT count(*) FROM evidence WHERE root='ana'").fetchone()[0] == 6
            assert copy.execute("SELECT count(*) FROM web_knowledge").fetchone()[0] == 1

        # rollback: the safety copy is the file as it was before the MCS migrations ...
        rolled = tmp_path / "rollback.sqlite"
        archive.convert("unpack", Path(safety["path"]), rolled)
        with closing(sqlite3.connect(rolled)) as raw:
            assert raw.execute("PRAGMA user_version").fetchone()[0] == max(version, schema.MCS_FIRST_VERSION - 1)
            assert raw.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            for table, (columns, rows) in held.items():
                assert not rows - _rows(raw, table, columns), table
        # ... and restores to a working individual, also with the kept file's sidecar gone
        if artifact:
            for suffix in ("", "-wal", "-shm"):
                path = str(live.with_name(live.stem + A.SIDECAR_SUFFIX)) + suffix
                if os.path.exists(path):
                    os.unlink(path)
        restored = tmp_path / "restored.sqlite"
        checkpoints.restore(db, safety["id"], restored, T0 + 50)
    finally:
        db.close()
    with closing(store.open_existing(restored)) as copy:
        assert copy.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert _forgotten_held(copy) == 0
        assert copy.execute("SELECT count(*) FROM web_knowledge").fetchone()[0] == 1
        if artifact:
            assert A.read_bytes(copy, artifact) == ARTIFACT_BYTES
        evidence.observe(copy, {"id": "after-rollback", "epoch": "desk", "channel": "word", "action": 0, "bit": 0,
                                "root": "ana"}, T0 + 60)
        assert copy.execute("SELECT count(*) FROM evidence WHERE root='ana'").fetchone()[0] == 7
