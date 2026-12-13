"""nervous/sidecar.py (NERVOUS SPEC section 4.6, AMENDMENTS B5): the path and permission bits, per-task folders, the
8 MiB cut, expiry and the size cap (oldest first), forgetting a task, browser profiles, never following a link out of
the root, and that a checkpoint archive holds the captures of the tasks it holds and no other (v1 R-c)."""
from contextlib import closing
import os
from pathlib import Path
import stat

import pytest

from neuroscifi.nervous import environments, sidecar

TASK = "0f0e0d0c-0b0a-4090-8070-605040302010"
OTHER = "1f0e0d0c-0b0a-4090-8070-605040302010"
GRANT = "ng_" + "a" * 32
DAY = 86400.0


def mode(path):
    return stat.S_IMODE(os.lstat(path).st_mode)


def test_paths_and_modes(tmp_path):
    root = sidecar.folder(tmp_path / "ada.sqlite")
    assert root == tmp_path / "ada.nervous" == environments.nervous_dir(tmp_path / "ada.sqlite")
    old = os.umask(0)
    try:
        capture, truncated = sidecar.write(root, TASK, "dom", "<html></html>", 1000.0)
    finally:
        os.umask(old)
    path = root / "captures" / TASK / f"{capture}.json.zst"
    assert capture.startswith("nc_") and len(capture) == 35 and not truncated
    assert mode(root) == mode(root / "captures") == mode(root / "captures" / TASK) == 0o700
    assert mode(path) == 0o600 and os.lstat(path).st_mtime == 1000.0
    data = sidecar.read(root, capture)
    assert data == {"schema": sidecar.SCHEMA, "id": capture, "task": TASK, "kind": "dom", "at": 1000.0,
                    "truncated": False, "body": "<html></html>"}
    outside, _ = sidecar.write(root, None, "stdout", "x", 1000.0)
    assert (root / "captures" / "_none" / f"{outside}.json.zst").is_file()


def test_large_capture_is_cut_and_marked(tmp_path):
    root = tmp_path / "i.nervous"
    body = "é" * (sidecar.MAX_BODY // 2 + 10)                         # 2 bytes each: just over 8 MiB
    capture, truncated = sidecar.write(root, TASK, "dom", body, 0.0)
    data = sidecar.read(root, capture)
    assert truncated and data["truncated"] and len(data["body"].encode()) <= sidecar.MAX_BODY
    assert body.startswith(data["body"])


def test_read_refuses_bad_ids_and_misses(tmp_path):
    root = tmp_path / "i.nervous"
    for bad in ("../../etc/passwd", "nc_" + "A" * 32, "nc_x", ""):
        with pytest.raises(ValueError):
            sidecar.read(root, bad)
    assert sidecar.read(root, "nc_" + "0" * 32) is None
    with pytest.raises(ValueError):
        sidecar.write(root, "../escape", "dom", "x", 0.0)
    with pytest.raises(ValueError):
        sidecar.write(root, TASK, "../dom", "x", 0.0)


def test_sweep_removes_expired(tmp_path):
    root = tmp_path / "i.nervous"
    old, _ = sidecar.write(root, TASK, "dom", "old", 0.0)
    new, _ = sidecar.write(root, OTHER, "dom", "new", 6 * DAY)
    edge, _ = sidecar.write(root, OTHER, "dom", "edge", 1 * DAY)
    counts = sidecar.sweep(root, 8 * DAY, capture_days=7)
    assert counts["expired"] == 1 and counts["kept"] == 2
    assert sidecar.read(root, old) is None and sidecar.read(root, new) and sidecar.read(root, edge)
    assert not (root / "captures" / TASK).exists()                       # an emptied task folder goes too
    assert sidecar.sweep(root, 8 * DAY, capture_days=7)["expired"] == 0


def test_sweep_removes_oldest_while_over_size(tmp_path):
    root = tmp_path / "i.nervous"
    ids = [sidecar.write(root, TASK, "dom", os.urandom(3000).hex(), float(t))[0] for t in (5, 1, 3, 4, 2)]
    sizes = {i: (root / "captures" / TASK / f"{i}.json.zst").stat().st_size for i in ids}
    cap = sum(sizes.values()) - 1
    counts = sidecar.sweep(root, 10.0, capture_days=30, capture_bytes=cap)
    assert counts["over_size"] == 1 and sidecar.read(root, ids[1]) is None           # written at t=1
    assert all(sidecar.read(root, i) for i in ids if i != ids[1])
    counts = sidecar.sweep(root, 10.0, capture_days=30, capture_bytes=0)
    assert counts["over_size"] == 4 and counts["bytes"] == 0


def test_forget_task(tmp_path):
    root = tmp_path / "i.nervous"
    a, _ = sidecar.write(root, TASK, "dom", "a", 0.0)
    b, _ = sidecar.write(root, OTHER, "dom", "b", 0.0)
    assert sidecar.forget_task(root, TASK) is True
    assert sidecar.read(root, a) is None and sidecar.read(root, b)
    assert sidecar.forget_task(root, TASK) is False
    with pytest.raises(ValueError):
        sidecar.forget_task(root, "../..")


def test_never_follows_symlinks(tmp_path):
    root = tmp_path / "i.nervous"
    target = tmp_path / "elsewhere"
    target.mkdir()
    victim = target / ("nc_" + "1" * 32 + ".json.zst")
    victim.write_bytes(b"not ours")
    os.utime(victim, (0, 0))
    sidecar.write(root, TASK, "dom", "x", 100 * DAY)
    os.symlink(victim, root / "captures" / TASK / victim.name)                # a capture-named link
    os.symlink(target, root / "captures" / OTHER)                            # a task folder that is a link
    counts = sidecar.sweep(root, 100 * DAY, capture_days=1, capture_bytes=0)
    assert victim.read_bytes() == b"not ours" and target.is_dir()
    assert sidecar.read(root, "nc_" + "1" * 32) is None                      # a link is never read
    assert counts["over_size"] == 1                                          # only our own capture went
    assert sidecar.forget_task(root, OTHER) is True                          # the link goes, not its target
    assert target.is_dir() and victim.exists()
    linked = tmp_path / "linked.nervous"
    os.symlink(target, linked)
    with pytest.raises(sidecar.SidecarError):
        sidecar.write(linked, TASK, "dom", "x", 0.0)
    assert sidecar.sweep(linked, 100 * DAY, capture_days=1)["problem"]
    assert victim.exists() and sidecar.forget_task(linked, TASK) is False


def test_profiles(tmp_path):
    root = tmp_path / "i.nervous"
    folder = sidecar.profile_dir(root, GRANT)
    assert folder == root / "profiles" / GRANT and mode(folder) == 0o700
    (folder / "Cookies").write_text("c")
    assert sidecar.drop_profile(root, GRANT) is True and not folder.exists()
    assert sidecar.drop_profile(root, GRANT) is False
    target = tmp_path / "keep"
    target.mkdir()
    (target / "f").write_text("keep")
    os.symlink(target, root / "profiles" / GRANT)
    assert sidecar.drop_profile(root, GRANT) is True and (target / "f").exists()
    with pytest.raises(ValueError):
        sidecar.profile_dir(root, "../x")


def test_archive_holds_the_captures_of_its_own_tasks_only(tmp_path):
    """v1 R-c (replacing "a checkpoint archive holds no capture"): a capture of a task the individual holds is in the
    archive, verbatim (still compressed); one of a task it does not hold is not."""
    from neuroscifi import archive
    from neuroscifi.instance import checkpoints, store
    db_path = tmp_path / "ada.sqlite"
    marker = "capture-marker-" + os.urandom(8).hex()
    db = store.create(db_path, 1000.0, note="sidecar archive test")
    with closing(db):
        with store.write(db):
            db.execute("INSERT INTO web_tasks(id,objective,mode,status,origin,created_at,updated_at) "
                       "VALUES(?,?,?,?,?,?,?)", (TASK, "rename a.txt", "act", "completed", "cli", 1000.0, 1000.0))
        held, _ = sidecar.write(sidecar.folder(db_path), TASK, "dom", marker * 50, 1000.0)
        stray, _ = sidecar.write(sidecar.folder(db_path), OTHER, "dom", marker * 50, 1000.0)
        made = checkpoints.create(db, db_path, tmp_path / "ckpt", 1001.0, policy="fast")
    assert made["holds"]["captures"] == 1
    unpacked = tmp_path / "unpacked.sqlite"
    with open(made["path"], "rb") as source, open(unpacked, "wb") as dest:
        archive.unpack(source, dest)
    data = unpacked.read_bytes()
    assert data.startswith(b"SQLite format 3") and marker.encode() not in data       # compressed, as on disk
    assert held.encode() in data and stray.encode() not in data
    assert Path(made["path"]).parent == tmp_path / "ckpt"
    assert not any(".nervous" in str(p) for p in (tmp_path / "ckpt").rglob("*"))
