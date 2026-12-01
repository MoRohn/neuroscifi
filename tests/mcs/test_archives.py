"""Archive files in an individual's checkpoint folder that its registry does not list (forget_rules gap
archives_outside_the_registry): never deleted, named wherever the owner looks (the sweep's and a forget's result, `nsf
checkpoint list`); the only archive ever removed is the one this software's own checkpoint began and did not register,
which its marker names (checkpoints.remove_unfinished)."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import threading
import time

import pytest

from neuroscifi.cli import main
from neuroscifi.instance import checkpoints, evidence, governance, schema, store
import _before

T0 = 1_800_000_000.0


def individual(path, archives=3, epoch="e", at=T0):
    db = store.create(path, T0)
    evidence.start_epoch(db, epoch, T0)
    for i in range(12):
        evidence.observe(db, {"id": f"x{i}", "epoch": epoch, "channel": "word", "action": 0, "bit": i % 2,
                              "root": "ana"}, T0 + i)
    made = [checkpoints.create(db, path, checkpoints.default_dir(path), at + 100 + k)["path"]
            for k in range(archives)]
    return db, made


def names(folder):
    return sorted(p.name for p in Path(folder).glob("checkpoint-*.nsfa"))


def told(db, path):
    """Every place the owner is told about the archives the registry does not list: the sweep's result, a forget's
    result, and `nsf checkpoint list` on stderr (its stdout stays the registry, as before)."""
    swept = governance.sweep(db, T0 + 10_000).get("archives_not_in_registry", {}).get("files", [])
    evidence.observe(db, {"id": "to-forget", "epoch": db.execute("SELECT name FROM epochs LIMIT 1").fetchone()[0],
                          "channel": "word", "action": 0, "bit": 0, "root": "ana"}, T0 + 10_001)
    forgot = governance.forget_evidence(db, "to-forget", T0 + 10_002).get("archives_not_in_registry", {})
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        assert main(["checkpoint", "list", "--db", str(path)]) == 0
    listed = json.loads(out.getvalue())
    assert isinstance(listed, list)
    return swept, forgot.get("files", []), err.getvalue(), forgot.get("note", "")


def assert_named(db, path, unknown):
    swept, forgot, err, note = told(db, path)
    assert swept == forgot == sorted(unknown)
    if unknown:
        assert all(n in err for n in unknown) and "Not in this individual's registry" in err
        assert "a forget does not reach them" in note and "delete them yourself if you do not" in note
    else:
        assert "registry" not in err


# ---- the reviewer's five workflows -------------------------------------------------------------------------------

def test_moving_an_individual_with_its_checkpoint_folder_keeps_every_archive(tmp_path):
    (tmp_path / "a").mkdir()
    db, made = individual(tmp_path / "a" / "ind.sqlite")
    checkpoints._mark(checkpoints.default_dir(tmp_path / "a" / "ind.sqlite"), tmp_path / "moved" / "ind.sqlite",
                      Path(made[0]).name)        # even a marker naming one of them, as if made in the new place
    db.close()
    shutil.move(str(tmp_path / "a"), str(tmp_path / "moved"))
    path = tmp_path / "moved" / "ind.sqlite"
    before = names(checkpoints.default_dir(path))
    with closing(store.open_existing(path)) as db:
        assert names(checkpoints.default_dir(path)) == before and len(before) == 3
        assert_named(db, path, before)          # the registry holds the old paths: every one is named
        assert names(checkpoints.default_dir(path)) == before


def test_restoring_and_swapping_the_copy_in_keeps_every_archive(tmp_path):
    """RUNBOOK section 5: restore to restored.sqlite and swap it in."""
    path = tmp_path / "instance.sqlite"
    db, made = individual(path, archives=4)
    ids = [r["id"] for r in checkpoints.listing(db)]
    checkpoints.restore(db, ids[1], tmp_path / "restored.sqlite", T0 + 500)
    db.close()
    os.rename(path, tmp_path / "instance.sqlite.damaged")
    os.rename(tmp_path / "restored.sqlite", path)
    with closing(store.open_existing(path)) as db:
        assert names(checkpoints.default_dir(path)) == sorted(Path(p).name for p in made)
        # the copy's registry predates the archive it was restored from and every newer one
        assert_named(db, path, sorted(Path(p).name for p in made[1:]))


def test_a_rollback_to_the_owners_copy_and_a_second_upgrade_keep_the_new_schemas_archives(tmp_path, monkeypatch):
    """MIGRATIONS.md section 2: own copy, upgrade, a checkpoint at schema 22, rollback to the own copy, upgrade
    again. The archives of the rolled-back file stay; the second upgrade takes its own safety copy."""
    path = tmp_path / "instance.sqlite"
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:21])
        m.setattr(schema, "SCHEMA_VERSION", 21)
        m.setattr(store, "SCHEMA_VERSION", 21)
        db, _ = individual(path, archives=0)
        db.close()
    shutil.copy2(path, tmp_path / "own-copy.sqlite")
    with closing(store.open_existing(path)) as db:                      # the upgrade, with its safety copy
        checkpoints.create(db, path, checkpoints.default_dir(path), T0 + 900)       # and one at schema 22
    first = names(checkpoints.default_dir(path))
    assert len(first) == 2
    os.rename(path, tmp_path / "instance.sqlite.new-schema")
    shutil.copy2(tmp_path / "own-copy.sqlite", path)                    # the rollback
    time.sleep(1.1)         # (an archive's name is its second and state version: the same file, a later second)
    with closing(store.open_existing(path)) as db:                      # and, later, the upgrade again
        now = names(checkpoints.default_dir(path))
        assert set(first) <= set(now) and len(now) == 3
        assert_named(db, path, first)


def test_two_individuals_whose_names_share_a_stem_keep_each_others_archives(tmp_path):
    db1, made1 = individual(tmp_path / "home.sqlite", archives=2)
    db1.close()
    db2, made2 = individual(tmp_path / "home.db", archives=1, epoch="f", at=T0 + 3600)
    db2.close()
    folder = checkpoints.default_dir(tmp_path / "home.sqlite")
    assert folder == checkpoints.default_dir(tmp_path / "home.db")
    everything = names(folder)
    for path, others in ((tmp_path / "home.db", made1), (tmp_path / "home.sqlite", made2)):
        with closing(store.open_existing(path)) as db:
            assert names(folder) == everything
            assert_named(db, path, sorted(Path(p).name for p in others))
    assert names(folder) == everything


def test_an_archive_copied_in_by_hand_stays_and_is_named(tmp_path):
    path = tmp_path / "ind.sqlite"
    db, made = individual(path, archives=1)
    copied = checkpoints.default_dir(path) / "checkpoint-20260101T000000Z-1.nsfa"
    shutil.copy2(made[0], copied)
    db.close()
    with closing(store.open_existing(path)) as db:
        assert copied.exists()
        assert_named(db, path, [copied.name])
        assert copied.exists()


# ---- the marker: what it may remove, and nothing else --------------------------------------------------------------

def _with_marker(tmp_path, content, plant=None):
    path = tmp_path / "ind.sqlite"
    db, made = individual(path, archives=1)
    folder = checkpoints.default_dir(path)
    if plant is not None:
        plant.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(made[0], plant)
    marker = checkpoints._marker(folder, path)
    marker.write_bytes(content if isinstance(content, bytes) else json.dumps(content).encode())
    return db, path, folder, made, marker


@pytest.mark.parametrize("content", [
    {"archive": "checkpoint-20270101T000000Z-7.nsfa"},                      # a file that does not exist
    {"archive": "../outside/checkpoint-20270101T000000Z-7.nsfa"},           # a path out of the folder
    {"archive": "sub/checkpoint-20270101T000000Z-7.nsfa"},                  # a path separator
    {"archive": "/tmp/checkpoint-20270101T000000Z-7.nsfa"},
    {"archive": "notes.txt"}, {"archive": ".."}, {"archive": ""}, {"archive": 7}, {},
    ["checkpoint-20270101T000000Z-7.nsfa"], b"\xff\xfe not json", b"",
])
def test_a_marker_that_names_nothing_it_may_remove_removes_nothing(tmp_path, content):
    path = tmp_path / "ind.sqlite"
    outside = tmp_path / "outside" / "checkpoint-20270101T000000Z-7.nsfa"
    sub = checkpoints.default_dir(path) / "sub" / "checkpoint-20270101T000000Z-7.nsfa"
    notes = checkpoints.default_dir(path) / "notes.txt"
    db, path, folder, made, marker = _with_marker(tmp_path, content, plant=outside)
    for planted in (sub, notes):
        planted.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(made[0], planted)
    try:
        assert checkpoints.remove_unfinished(db, path) == {}
        assert outside.exists() and sub.exists() and notes.exists() and Path(made[0]).exists()
        assert not marker.exists()                                          # its own marker, read once, dropped
    finally:
        db.close()


def test_a_marker_naming_a_registered_archive_removes_only_the_marker(tmp_path):
    path = tmp_path / "ind.sqlite"
    db, made = individual(path, archives=1)
    checkpoints._mark(checkpoints.default_dir(path), path, Path(made[0]).name)    # killed after registering
    try:
        assert checkpoints.remove_unfinished(db, path) == {} and Path(made[0]).exists()
        assert list(checkpoints.default_dir(path).glob(".in-progress.*")) == []
    finally:
        db.close()


def test_another_individuals_marker_is_left_alone(tmp_path):
    db1, made1 = individual(tmp_path / "home.sqlite", archives=1)
    folder = checkpoints.default_dir(tmp_path / "home.sqlite")
    unfinished = folder / "checkpoint-20270101T000000Z-9.nsfa"
    shutil.copy2(made1[0], unfinished)
    checkpoints._mark(folder, tmp_path / "home.sqlite", unfinished.name)
    db1.close()
    db2 = store.create(tmp_path / "home.db", T0)
    try:
        assert checkpoints.remove_unfinished(db2, tmp_path / "home.db") == {}
        assert governance.sweep(db2, T0 + 1).get("unfinished_archives_removed") is None
        assert unfinished.exists() and checkpoints._marker(folder, tmp_path / "home.sqlite").exists()
    finally:
        db2.close()
    with closing(store.open_existing(tmp_path / "home.sqlite")) as db1:      # its own individual removes it
        assert not unfinished.exists() and Path(made1[0]).exists()


def test_nothing_is_removed_while_the_registry_points_outside_the_folder(tmp_path):
    path = tmp_path / "ind.sqlite"
    db, made = individual(path, archives=1)
    folder = checkpoints.default_dir(path)
    unfinished = folder / "checkpoint-20270101T000000Z-9.nsfa"
    shutil.copy2(made[0], unfinished)
    checkpoints._mark(folder, path, unfinished.name)
    db.execute("UPDATE checkpoints SET path=?", (str(tmp_path / "elsewhere" / Path(made[0]).name),))
    try:
        assert checkpoints.remove_unfinished(db, path) == {} and unfinished.exists()
    finally:
        db.close()


OLD_CREATE = """import sys
from pathlib import Path
from neuroscifi.instance import checkpoints, store
db = store.connect(sys.argv[1])
for k in range(int(sys.argv[2])):
    checkpoints.create(db, Path(sys.argv[1]), checkpoints.default_dir(sys.argv[1]), 1_900_000_000.0 + k,
                       policy="fast")
db.close()
"""


def test_an_archive_older_software_writes_while_this_software_opens_and_sweeps_is_never_removed(tmp_path):
    """Software before schema 22 takes no folder lock and writes no marker: whatever moment this software's open or
    sweep meets its file at, the file stays."""
    path = tmp_path / "ind.sqlite"
    db, made = individual(path, archives=1)
    db.close()
    where = tmp_path / "before"
    where.mkdir()
    src = _before.extract(where)
    (where / "old_create.py").write_text(OLD_CREATE)
    done = {}
    thread = threading.Thread(target=lambda: done.setdefault(
        "run", _before.run(src, where, where / "old_create.py", path, 12)))
    thread.start()
    seen = set()
    while thread.is_alive():
        with closing(store.open_existing(path)) as db:
            seen |= set(names(checkpoints.default_dir(path)))
            governance.sweep(db, T0 + 1)
        time.sleep(0.01)
    thread.join()
    with closing(store.connect(path)) as db:
        held = {Path(p).name for (p,) in db.execute("SELECT path FROM checkpoints")}
    assert seen <= set(names(checkpoints.default_dir(path))) and len(held) == 13
    assert set(names(checkpoints.default_dir(path))) == held


def test_the_fresh_kill_of_a_checkpoint_is_removed_through_its_marker(tmp_path):
    """A checkpoint killed between writing and registering (a real process, killed): its marker names the file, and
    the next open removes it and nothing else."""
    path = tmp_path / "ind.sqlite"
    db, made = individual(path, archives=1)
    db.close()
    script = tmp_path / "kill.py"
    script.write_text("""import os, signal, sys
from pathlib import Path
from neuroscifi.instance import checkpoints, store
real = checkpoints._sha256
def die(p):
    os.kill(os.getpid(), signal.SIGKILL)
checkpoints._sha256 = die
db = store.connect(sys.argv[1])
checkpoints.create(db, Path(sys.argv[1]), checkpoints.default_dir(sys.argv[1]), 1_900_000_000.0, policy="fast")
""")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NSF_", "PYTHON"))}
    env |= {"PYTHONPATH": str(Path(checkpoints.__file__).parents[2]), "HOME": str(tmp_path)}
    run = subprocess.run([sys.executable, str(script), str(path)], env=env, capture_output=True, timeout=120)
    assert run.returncode == -9
    left = set(names(checkpoints.default_dir(path))) - {Path(made[0]).name}
    assert len(left) == 1
    with closing(store.open_existing(path)) as db:
        assert names(checkpoints.default_dir(path)) == [Path(made[0]).name]
        assert checkpoints.unknown_archives(db, path) == []
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("SELECT count(*) FROM checkpoints").fetchone()[0] == 1


def test_a_marker_naming_a_link_removes_neither_the_link_nor_what_it_points_to(tmp_path):
    path = tmp_path / "ind.sqlite"
    db, made = individual(path, archives=1)
    folder = checkpoints.default_dir(path)
    outside = tmp_path / "elsewhere.nsfa"
    shutil.copy2(made[0], outside)
    link = folder / "checkpoint-20270101T000000Z-7.nsfa"
    link.symlink_to(outside)
    checkpoints._mark(folder, path, link.name)
    try:
        assert checkpoints.remove_unfinished(db, path) == {}
        assert link.is_symlink() and outside.exists()
    finally:
        db.close()


KILL_AT = """import os, signal, sys
from pathlib import Path
from neuroscifi.instance import checkpoints, store
where, out = sys.argv[2], (Path(sys.argv[3]) if len(sys.argv) > 3 else None)
real_unmark = checkpoints._unmark
def die(*a, **k):
    os.kill(os.getpid(), signal.SIGKILL)
def unmark_then_die(*a, **k):
    real_unmark(*a, **k)
    die()
if where == "after_unmark":
    checkpoints._unmark = unmark_then_die        # between clearing the marker and the registering COMMIT
else:
    checkpoints._sha256 = die                    # after the file is written, before it is registered
db = store.connect(sys.argv[1])
checkpoints.create(db, Path(sys.argv[1]), out or checkpoints.default_dir(sys.argv[1]), 1_900_000_000.0,
                   policy="fast")
"""


def _kill(tmp_path, path, where, out=None):
    script = tmp_path / "kill_at.py"
    script.write_text(KILL_AT)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NSF_", "PYTHON"))}
    env |= {"PYTHONPATH": str(Path(checkpoints.__file__).parents[2]), "HOME": str(tmp_path)}
    run = subprocess.run([sys.executable, str(script), str(path), where, *([str(out)] if out else [])], env=env,
                         capture_output=True, timeout=120)
    assert run.returncode == -9, run.stderr[-500:]


def test_a_kill_between_clearing_the_marker_and_registering_leaves_a_named_archive_never_a_deleted_one(tmp_path):
    """The reviewer's swap: the archive of the file in use is written and its marker cleared, the process dies before
    the registration commits, and the owner then puts another file in its place (an unpacked safety copy, the own
    copy from before the upgrade). Nothing is deleted at its first open; the archive is named."""
    path = tmp_path / "instance.sqlite"
    db, made = individual(path, archives=1)
    db.close()
    shutil.copy2(path, tmp_path / "own-copy.sqlite")
    _kill(tmp_path, path, "after_unmark")
    folder = checkpoints.default_dir(path)
    written = sorted(set(names(folder)) - {Path(made[0]).name})
    assert len(written) == 1 and list(folder.glob(".in-progress.*")) == []
    os.rename(path, tmp_path / "instance.sqlite.damaged")
    for suffix in ("-wal", "-shm"):
        Path(f"{path}{suffix}").unlink(missing_ok=True)
    shutil.copy2(tmp_path / "own-copy.sqlite", path)
    with closing(store.open_existing(path)) as db:
        assert set(written) <= set(names(folder))
        assert governance.sweep(db, T0 + 10_000)["archives_not_in_registry"]["files"] == written


def test_a_killed_checkpoint_into_another_folder_is_named_and_left_where_it_is(tmp_path):
    path = tmp_path / "ind.sqlite"
    db, _ = individual(path, archives=0)
    db.close()
    elsewhere = tmp_path / "my-archives"
    _kill(tmp_path, path, "registering", out=elsewhere)
    (archive_file,) = elsewhere.glob("checkpoint-*.nsfa")
    with closing(store.connect(path)) as db:
        out = governance.sweep(db, T0 + 10_000)
        assert out["unfinished_archives_elsewhere"]["files"] == [str(archive_file.resolve())]
        assert "delete it yourself" in out["unfinished_archives_elsewhere"]["note"]
        assert "unfinished_archives_removed" not in out and archive_file.exists()
        assert governance.sweep(db, T0 + 10_001).get("unfinished_archives_elsewhere") is None    # said once
    assert archive_file.exists()


def test_a_killed_checkpoint_into_another_folder_is_said_at_the_next_open(tmp_path, capsys):
    path = tmp_path / "ind.sqlite"
    db, _ = individual(path, archives=0)
    db.close()
    elsewhere = tmp_path / "my-archives"
    _kill(tmp_path, path, "registering", out=elsewhere)
    (archive_file,) = elsewhere.glob("checkpoint-*.nsfa")
    capsys.readouterr()
    store.open_existing(path).close()
    said = capsys.readouterr().err
    assert str(archive_file.resolve()) in said and "delete it yourself" in said and archive_file.exists()


def test_a_name_already_taken_gets_a_name_of_its_own_and_the_file_there_is_untouched(tmp_path, monkeypatch):
    """The same second and state version (an unpacked copy upgraded at once): the archive takes the next free name;
    the upgrade does not fail with a misleading sentence."""
    path = tmp_path / "ind.sqlite"
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:21])
        m.setattr(schema, "SCHEMA_VERSION", 21)
        m.setattr(store, "SCHEMA_VERSION", 21)
        db, _ = individual(path, archives=0)
        version = store.state_version(db)
        db.close()
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(time.time()))
    folder = checkpoints.default_dir(path)
    folder.mkdir()
    taken = folder / f"checkpoint-{stamp}-{version}.nsfa"
    taken.write_bytes(b"the owner's other archive")
    monkeypatch.setattr(store.time, "time", lambda: time.mktime(time.strptime(stamp, "%Y%m%dT%H%M%SZ"))
                        - time.timezone)
    with closing(store.open_existing(path)) as db:
        (row,) = checkpoints.listing(db)
        assert Path(row["path"]).name == f"checkpoint-{stamp}-{version}-1.nsfa"
    assert taken.read_bytes() == b"the owner's other archive"
