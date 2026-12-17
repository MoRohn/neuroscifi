"""Day 1 package 6 part B: the Menu pages' routes (docs/release/day1-2026-12-16/MANAGE_PAGES.md). Only the console's key,
Host and Origin reach them; a checkpoint is downloaded only while it is valid and its file has its hash; the trash page
names entries and earlier contents by name only, reads only folders allowed now and checks the folder again at the
moment of a restore; emptying the trash for good is not a route."""
import base64
from contextlib import closing
import hashlib
import json
import os

import pytest

from neuroscifi.instance import store
from neuroscifi.nervous import environments, sidecar
from neuroscifi.nervous.levels import cli as level
from test_console_web import T0, start_console, stop_console


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "Documents").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    return home


@pytest.fixture
def console(tmp_path, home):
    path = tmp_path / "individual.sqlite"
    store.create(path, T0).close()
    c = start_console(path, None, worker=False)
    try:
        yield c
    finally:
        stop_console(c)


def test_only_the_console_key_host_and_origin_reach_the_pages(console):
    c = console
    for route in ("/api/trash", "/api/checkpoints/1/download"):
        assert c.get(route, token=None)[0] == 403
        assert c.get(route, token="wrong")[0] == 403
        assert c.call("GET", route, headers={"Host": f"evil.example:{c.port}"})[0] == 403
    for route, body in (("/api/trash/restore", {"entry": "1-abcdef"}), ("/api/trash/put-back", {"capture": "x"})):
        assert c.post(route, body, token=None)[0] == 403
        assert c.call("POST", route, body, headers={"Origin": "http://evil.example"})[0] == 403
    assert c.post("/api/trash/empty", {})[0] == 404            # emptying for good stays at the terminal (ADR-144)


def test_a_valid_checkpoint_is_downloaded_as_written_and_a_stale_one_is_refused(console):
    c = console
    made = c.ok("POST", "/api/checkpoints", {"policy": "fast"})
    status, headers, body = c.call("GET", f"/api/checkpoints/{made['id']}/download")
    assert status == 200 and headers["Content-Type"] == "application/octet-stream"
    assert headers["Cache-Control"] == "no-store" and "Content-Disposition" not in headers   # the page names the file
    assert hashlib.sha256(body).hexdigest() == made["sha256"]
    with closing(store.connect(c.path)) as db, store.write(db):   # as a forget does to an older archive
        db.execute("UPDATE checkpoints SET status='stale' WHERE id=?", (made["id"],))
    status, data = c.get(f"/api/checkpoints/{made['id']}/download")
    assert status == 409 and "Make a new checkpoint" in data["error"]
    assert c.get("/api/checkpoints/999/download")[0] == 404


def test_a_changed_archive_is_not_offered(console):
    c = console
    made = c.ok("POST", "/api/checkpoints", {"policy": "fast"})
    with open(made["path"], "ab") as f:
        f.write(b"x")
    status, data = c.get(f"/api/checkpoints/{made['id']}/download")
    assert status == 409 and "no longer matches" in data["error"]


def allow(c, rel="Documents"):
    return c.ok("POST", "/api/places", {"rel": rel, "reach": "change", "until": "week"})["allowed"]


def test_the_trash_lists_names_and_restores_only_into_a_folder_allowed_now(console, home):
    c = console
    assert c.ok("GET", "/api/trash") == {"folders": [], "put_back": []}
    place = allow(c)
    folder = os.path.realpath(home / "Documents")
    (home / "Documents" / "plan.txt").write_text("Plan for the orchard")
    moved = level.to_trash(folder, "plan.txt", c.clock[0])
    entry = moved.split("/")[1]
    page = c.ok("GET", "/api/trash")
    assert [f["folder"] for f in page["folders"]] == [folder]
    assert [(e["entry"], e["path"], e["problem"]) for e in page["folders"][0]["entries"]] == [(entry, "plan.txt", None)]
    for wrong in ("../plan.txt", "plan.txt", "", 3, "1-zz"):
        status, data = c.post("/api/trash/restore", {"entry": wrong})
        assert status in (400, 409), wrong
    c.ok("POST", "/api/places/remove", {"id": place["id"]})   # the place taken back: checked again at the restore
    status, data = c.post("/api/trash/restore", {"entry": entry})
    assert status == 409 and "allow it again" in data["error"]
    assert not (home / "Documents" / "plan.txt").exists()
    allow(c)
    out = c.ok("POST", "/api/trash/restore", {"entry": entry})
    assert out["path"] == "plan.txt" and (home / "Documents" / "plan.txt").read_text() == "Plan for the orchard"
    assert c.post("/api/trash/restore", {"entry": entry})[0] == 409            # once


def test_an_earlier_content_is_put_back_only_into_a_folder_allowed_now(console, home):
    c = console
    folder = os.path.realpath(home / "Documents")
    (home / "Documents" / "list.txt").write_text("new words")
    root = environments.nervous_dir(str(c.path))
    capture, _ = sidecar.write(root, None, "overwritten", json.dumps(
        {"path": "list.txt", "root": folder, "base64": base64.b64encode(b"old words").decode()}), c.clock[0])
    status, data = c.post("/api/trash/put-back", {"capture": capture})
    assert status == 409 and "not allowed now" in data["error"]               # no place allowed yet
    assert (home / "Documents" / "list.txt").read_text() == "new words"
    allow(c)
    for wrong in ("../x", "", "nothing-kept"):
        assert c.post("/api/trash/put-back", {"capture": wrong})[0] in (400, 409), wrong
    out = c.ok("POST", "/api/trash/put-back", {"capture": capture})
    assert (home / "Documents" / "list.txt").read_text() == "old words"
    assert out["trashed"].startswith(".nervous-trash/")                       # what was there went to the trash
    assert [e["path"] for e in c.ok("GET", "/api/trash")["folders"][0]["entries"]] == ["list.txt"]


def test_the_update_page_names_the_version_and_removes_nothing(console):
    from neuroscifi import __version__
    assert console.ok("GET", "/api/install") == {"version": __version__}
    assert console.post("/api/install", {})[0] in (404, 405)
