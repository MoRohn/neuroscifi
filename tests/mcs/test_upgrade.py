"""The upgrade to schema 22 as the owner meets it (docs/mcs/ARCHITECTURE.md 14; docs/operations/MIGRATIONS.md section 1,
"Version 22"): what it says before and after its safety copy, and that each claim holds (the copy lasts until the first
expiry or forget and the nightly rebuild, at most seven newer checkpoints); exactly one copy however many processes open
the file at once; and no archive the registry does not know outlives the next open or sweep, wherever the upgrade is
killed."""
from contextlib import closing
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time

import pytest

import neuroscifi
from neuroscifi import archive
from neuroscifi.instance import checkpoints, evidence, governance, schema, store

T0 = 1_800_000_000.0
DAY = 86_400.0
DOC = Path(__file__).resolve().parents[2] / "docs" / "operations" / "MIGRATIONS.md"
SRC = Path(neuroscifi.__file__).resolve().parents[1]


def at_21(monkeypatch, path, events=6):
    """An individual created and taught by this software with its migrations stopped at 21."""
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:21])
        m.setattr(schema, "SCHEMA_VERSION", 21)
        m.setattr(store, "SCHEMA_VERSION", 21)
        db = store.create(path, T0)
        evidence.start_epoch(db, "desk", T0)
        for i in range(events):
            evidence.observe(db, {"id": f"e{i}", "epoch": "desk", "channel": ("camera", "word")[i % 2],
                                  "action": 0, "bit": i % 2, "root": ("cam-a", "ana")[i % 2]}, T0 + i)
        db.close()
    return path


def version_of(archive_path, scratch):
    out = io.BytesIO()
    with open(archive_path, "rb") as source:
        archive.unpack(source, out)
    scratch.write_bytes(out.getvalue())
    with closing(sqlite3.connect(scratch)) as raw:
        return raw.execute("PRAGMA user_version").fetchone()[0]


def files(folder):
    return sorted(str(f) for f in Path(folder).glob("checkpoint-*.nsfa"))


def registered(db):
    return sorted(r["path"] for r in checkpoints.listing(db) if r["status"] != "deleted")


@pytest.mark.parametrize("first", ["expiry", "forget"])
def test_the_safety_copy_says_what_it_does_and_lasts_as_long_as_it_says(tmp_path, monkeypatch, capsys, first):
    path = at_21(monkeypatch, tmp_path / "ind.sqlite")
    folder = checkpoints.default_dir(path)
    db = store.open_existing(path)
    try:
        said = capsys.readouterr().err.splitlines()
        assert len(said) == 2
        assert said[0].startswith("Upgrading this individual to this version of NeuroSciFi: first a safety copy")
        assert "can take a while for a large individual" in said[0] and "nothing is lost" in said[0]
        (safety,) = checkpoints.listing(db)
        assert said[1] == f"Safety copy saved: {safety['path']}. {store.SAFETY_COPY_LASTS}"
        assert safety["status"] == "valid" and version_of(safety["path"], tmp_path / "u.sqlite") == 21
        # "the nightly checkpoint job deletes it after the first expiry or forget": until then it stays valid ...
        governance.sweep(db, T0 + 10)
        assert checkpoints.listing(db)[0]["status"] == "valid"
        if first == "expiry":
            assert governance.sweep(db, T0 + 8 * DAY)["expired"] == 6       # (every command sweeps)
        else:
            governance.forget_evidence(db, "e0", T0 + 20)
        assert checkpoints.listing(db)[0]["status"] == "stale"
        # ... and the nightly job (`nsf checkpoint rebuild --policy cold`) deletes it; what is left is at schema 22
        out = checkpoints.rebuild_stale(db, path, folder, T0 + 9 * DAY, policy="cold")
        assert out["deleted"] == [safety["id"]]
        assert not Path(safety["path"]).exists()
        assert [version_of(p, tmp_path / "v.sqlite") for p in files(folder)] == [schema.SCHEMA_VERSION]
    finally:
        db.close()


def test_the_safety_copy_is_gone_once_seven_newer_checkpoints_exist(tmp_path, monkeypatch):
    path = at_21(monkeypatch, tmp_path / "ind.sqlite")
    folder = checkpoints.default_dir(path)
    with closing(store.open_existing(path)) as db:
        (safety,) = checkpoints.listing(db)
        for night in range(7):              # nothing expires and nothing is forgotten: the nightly job alone
            checkpoints.rebuild_stale(db, path, folder, T0 + (night + 1) * 60, policy="fast")
            assert Path(safety["path"]).exists() == (night < 6), night
        assert len(files(folder)) == 7


def test_the_documents_say_what_the_upgrade_says():
    text = " ".join(DOC.read_text(encoding="utf-8").split())
    assert "**This safety copy is short-lived.**" in text
    assert "**the lasting way back is your own copy of the file from before the upgrade**" in text
    assert "sudo systemctl stop 'neuroscifi-*'" in text
    assert "**It also keeps whatever you forget after the upgrade**" in text
    assert "never put it in `/etc/neuroscifi/neuroscifi.env`" in text


OPEN = """import json, sys, time
start = float(sys.argv[2])
while time.time() < start:
    time.sleep(0.001)
from neuroscifi.instance import store
try:
    db = store.open_existing(sys.argv[1])
    print(json.dumps({"ok": True, "version": db.execute("PRAGMA user_version").fetchone()[0]}))
except Exception as error:
    print(json.dumps({"ok": False, "error": f"{type(error).__name__}: {error}"}))
"""


def _env(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NSF_", "PYTHON"))}
    return env | {"PYTHONPATH": str(SRC), "HOME": str(tmp_path), "XDG_STATE_HOME": str(tmp_path / "state")}


def test_processes_opening_an_old_file_at_once_take_exactly_one_safety_copy(tmp_path, monkeypatch):
    path = at_21(monkeypatch, tmp_path / "ind.sqlite", events=400)
    script = tmp_path / "open.py"
    script.write_text(OPEN)
    start = time.time() + 1.5
    runs = [subprocess.Popen([sys.executable, str(script), str(path), str(start)], env=_env(tmp_path),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(5)]
    done = [p.communicate(timeout=120) for p in runs]
    assert [json.loads(out) for out, _ in done] == [{"ok": True, "version": schema.SCHEMA_VERSION}] * 5
    assert sum(err.count("Safety copy saved:") for _, err in done) == 1       # one process upgraded; one said so
    with closing(store.open_existing(path)) as db:
        assert len(registered(db)) == 1 and files(checkpoints.default_dir(path)) == registered(db)
        assert version_of(registered(db)[0], tmp_path / "u.sqlite") == 21
    # and a second open later finds the file upgraded: no second copy
    with closing(store.open_existing(path)) as db:
        assert len(registered(db)) == 1


KILL = """import os, signal, sqlite3, sys
n, seen = int(sys.argv[2]), [0]
real = sqlite3.connect
def trace(statement):
    seen[0] += 1
    if seen[0] == n:
        os.kill(os.getpid(), signal.SIGKILL)
def connect(*a, **k):
    c = real(*a, **k)
    c.set_trace_callback(trace)
    return c
sqlite3.connect = connect
from neuroscifi.instance import store
store.open_existing(sys.argv[1]).close()
print(seen[0])
"""


def test_a_kill_at_any_statement_of_the_upgrade_leaves_no_unregistered_archive_after_the_next_open_or_sweep(
        tmp_path, monkeypatch):
    base = at_21(monkeypatch, tmp_path / "base.sqlite")
    script = tmp_path / "kill.py"
    script.write_text(KILL)
    count = tmp_path / "count"
    count.mkdir()
    shutil.copy2(base, count / "ind.sqlite")
    total = int(subprocess.run([sys.executable, str(script), str(count / "ind.sqlite"), "0"], env=_env(tmp_path),
                               capture_output=True, text=True, check=True, timeout=120).stdout)
    assert total > 20
    killed_after_writing, reported = 0, []
    for n in range(1, total + 1):
        work = tmp_path / f"k{n:03d}"
        work.mkdir()
        path = work / "ind.sqlite"
        shutil.copy2(base, path)
        run = subprocess.run([sys.executable, str(script), str(path), str(n)], env=_env(tmp_path),
                             capture_output=True, text=True, timeout=120)
        assert run.returncode == -9, (n, run.stderr[-500:])
        folder = checkpoints.default_dir(path)
        with closing(sqlite3.connect(path)) as raw:
            listed = {p for (p,) in raw.execute("SELECT path FROM checkpoints")}
        killed_after_writing += bool(set(files(folder)) - listed)
        if n % 2:           # the next open removes it (and upgrades); then a forget and a sweep
            db = store.open_existing(path)
            told = governance.forget_evidence(db, "e1", T0 + 100).get("archives_not_in_registry", {})
        else:               # or the next sweep, before any open by this software
            db = store.connect(path)
            told = governance.sweep(db, T0 + 100).get("archives_not_in_registry", {})
        try:
            # What may stay: the one archive killed after its marker was cleared and before the transaction that
            # registers it committed; it is never removed, and it is named.
            left = sorted(set(files(folder)) - set(registered(db)))
            assert len(left) <= 1 and [Path(f).name for f in left] == told.get("files", []), n
            reported += [n] if left else []
            assert not folder.is_dir() or \
                [p.name for p in folder.iterdir() if p.name.startswith(archive.PARTIAL_PREFIX)] == [], n
            if n % 2:
                governance.sweep(db, T0 + 101)
                assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
                assert len(registered(db)) == 1, n
        finally:
            db.close()
        shutil.rmtree(work)
    assert killed_after_writing        # some kills did leave an archive the registry did not know
    assert len(reported) <= 2, reported         # only the kills at the registering transaction's COMMIT


def test_an_archive_being_made_is_left_alone_by_an_open_or_a_sweep_meanwhile(tmp_path, monkeypatch):
    """remove_unfinished skips the folder while a checkpoint is made there (the folder lock, held by create from
    marking to registering), so another process's open or sweep never removes an archive about to be registered."""
    path = at_21(monkeypatch, tmp_path / "ind.sqlite")
    with closing(store.open_existing(path)) as db:
        folder = checkpoints.default_dir(path)
        real, seen = checkpoints.archive.convert, {}

        def convert(command, source, destination, **kwargs):
            real(command, source, destination, **kwargs)
            seen["removed"] = checkpoints.remove_unfinished(db, path)      # (a second lock on the folder: busy)
            seen["there"] = Path(destination).exists()
        monkeypatch.setattr(checkpoints.archive, "convert", convert)
        made = checkpoints.create(db, path, folder, T0 + 50)
        assert seen == {"removed": {}, "there": True} and made["path"] in registered(db)
        assert files(folder) == registered(db)
        assert list(folder.glob(".in-progress.*")) == []        # the marker goes once the archive is registered


@pytest.mark.parametrize("by", ["open", "sweep"])
def test_an_archive_this_software_began_and_did_not_register_goes_at_the_next_open_or_sweep(tmp_path, by):
    """Any checkpoint, not only the upgrade's: one killed between writing its file and registering it, which its
    marker names. Nothing else in the folder goes."""
    path = tmp_path / "ind.sqlite"
    db = store.create(path, T0)
    folder = checkpoints.default_dir(path)
    made = checkpoints.create(db, path, folder, T0 + 1)
    unfinished = folder / "checkpoint-20270101T000000Z-99.nsfa"
    kept = folder / "checkpoint-20270101T000000Z-98.nsfa"
    for f in (unfinished, kept):
        shutil.copy2(made["path"], f)
    checkpoints._mark(folder, path, unfinished.name)
    if by == "open":
        db.close()
        db = store.open_existing(path)
    else:
        out = governance.sweep(db, T0 + 2)
        assert out["unfinished_archives_removed"] == [unfinished.name]
        assert out["archives_not_in_registry"]["files"] == [kept.name]
    try:
        assert not unfinished.exists() and kept.exists() and list(folder.glob(".in-progress.*")) == []
        assert checkpoints.unknown_archives(db, path) == [kept.name]
    finally:
        db.close()


def test_a_checkpoint_waits_for_the_folder_lock(tmp_path):
    """create holds the folder lock from packing to registering: while another holds it (a rewrite, a prune, a
    removal of unregistered archives), it waits."""
    import threading
    path = tmp_path / "ind.sqlite"
    folder = checkpoints.default_dir(path)
    folder.mkdir()
    db = store.create(path, T0)
    held_for = 0.4
    taken = threading.Event()

    def hold():
        with checkpoints._folder_lock(folder):
            taken.set()
            time.sleep(held_for)
    holder = threading.Thread(target=hold)
    holder.start()
    taken.wait()
    started = time.monotonic()
    try:
        checkpoints.create(db, path, folder, T0 + 1)
        assert time.monotonic() - started >= held_for * 0.9
    finally:
        holder.join()
        db.close()
