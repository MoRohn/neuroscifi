"""Day 1 package 5 item 6: the console's Allowed places routes, under the lead's conditions. Only the console's key,
Host and Origin and a JSON POST reach the writer; two reaches (look only, change files), never removal for good;
only folders inside the home folder, never the home folder itself, nothing hidden, symlinks resolved and checked; a
week first among the times; a removal takes effect at once. Every rule is the server's, whatever the page sends."""
from contextlib import closing
import json
import os

import pytest

from neuroscifi.instance import store
from neuroscifi.nervous import grants
from test_console_web import T0, start_console, stop_console

WEEK = 7 * 86400


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    for d in ("Documents/Taxes", "Documents/.cache", "Downloads", ".secret/inner", "Music"):
        (home / d).mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (home / "Documents" / "out").symlink_to(outside)              # a link leading out of the home folder
    (home / "Hidden-by-link").symlink_to(home / ".secret")        # a link leading into a hidden folder
    (home / "Documents" / "notes.txt").write_text("a file, not a folder")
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


def rows(c):
    with closing(store.connect(c.path)) as db:
        return db.execute("SELECT scope_value, risk_max, expires_at, created_by, revoked_by, detail FROM "
                          "nervous_grants ORDER BY created_at, scope_value").fetchall()


def test_the_page_lists_the_usual_folders_and_browses_only_what_may_be_allowed(console, home):
    c = console
    page = c.ok("GET", "/api/places")
    assert page["allowed"] == [] and page["reach"] == ["look", "change"] and page["until"][0] == "week"
    assert [f["name"] for f in page["usual"]] == ["Documents", "Downloads", "Music"]
    inside = c.ok("GET", "/api/places/folders?rel=Documents")
    assert [f["name"] for f in inside["folders"]] == ["Taxes"]               # no hidden folder, link, or file
    assert inside["at"]["shown"] == "~/Documents"
    for rel in (".secret", "Hidden-by-link", "Documents/out", "../outside", str(home / "Music"), "."):
        assert c.get(f"/api/places/folders?rel={rel}")[0] == 400, rel


def test_a_folder_is_allowed_with_the_reach_and_time_chosen_and_removed_at_once(console, home):
    c = console
    out = c.ok("POST", "/api/places", {"rel": "Documents/Taxes", "reach": "change", "until": "week"})["allowed"]
    assert out["folder"] == "~/Documents/Taxes" and out["reach"].startswith("Change files")
    assert out["until"] == pytest.approx(c.clock[0] + WEEK)
    look = c.ok("POST", "/api/places", {"rel": "Music", "reach": "look", "until": "removed"})["allowed"]
    assert look["reach"] == "Look only" and look["until"] is None
    (taxes, risk, expires, by, revoked, detail), music = rows(c)
    assert (taxes, risk, by, revoked) == (os.path.realpath(home / "Documents/Taxes"), "persistent", "owner_console",
                                          None)
    assert '"trash"' not in (detail or "")                     # removals go to the trash (the default), never for good
    assert music[1] == "observe" and music[2] is None
    assert [p["folder"] for p in c.ok("GET", "/api/places")["allowed"]] == ["~/Documents/Taxes", "~/Music"]
    c.ok("POST", "/api/places/remove", {"id": out["id"]})
    assert [p["folder"] for p in c.ok("GET", "/api/places")["allowed"]] == ["~/Music"]
    assert rows(c)[0][4] == "owner_console"
    assert c.post("/api/places/remove", {"id": out["id"]})[0] == 400          # once


@pytest.mark.parametrize("body", [
    {"rel": ".", "reach": "look", "until": "week"},                      # the home folder itself
    {"rel": "", "reach": "look", "until": "week"},
    {"rel": "../outside", "reach": "look", "until": "week"},
    {"rel": "Documents/out", "reach": "look", "until": "week"},          # a link out of the home folder
    {"rel": "Hidden-by-link", "reach": "look", "until": "week"},         # a link into a hidden folder
    {"rel": ".secret/inner", "reach": "look", "until": "week"},
    {"rel": "Documents/notes.txt", "reach": "look", "until": "week"},
    {"rel": "Documents", "reach": "remove", "until": "week"},            # removal for good stays a command
    {"rel": "Documents", "reach": "irreversible", "until": "week"},
    {"rel": "Documents", "reach": "change", "until": "forever"},
    {"rel": "Documents", "reach": "change", "until": "week", "risk_max": "irreversible"},
    {"rel": "Documents", "reach": ["change"], "until": "week"},          # security review, low: a list was a 500
    {"rel": "Documents", "reach": "change", "until": ["week"]},
    {"rel": ["Documents"], "reach": "change", "until": "week"},
])
def test_the_server_checks_every_rule_itself(console, body):
    assert console.post("/api/places", body)[0] == 400
    assert rows(console) == []


def test_only_the_consoles_key_origin_and_a_json_post_reach_the_writer(console):
    c = console
    body = {"rel": "Documents", "reach": "change", "until": "week"}
    assert c.post("/api/places", body, token=None)[0] == 403
    assert c.post("/api/places", body, token="wrong")[0] == 403
    assert c.call("POST", "/api/places", body, headers={"Origin": "http://evil.example"})[0] == 403
    assert c.call("POST", "/api/places", body, headers={"Host": f"localhost.evil:{c.port}"})[0] == 403
    assert c.call("POST", "/api/places", raw=b"rel=Documents&reach=change&until=week",
                  headers={"Content-Type": "application/x-www-form-urlencoded"})[0] == 400    # what a form could send
    assert c.call("GET", "/api/places/remove")[0] == 405
    assert c.get("/api/places", token=None)[0] == 403
    assert rows(c) == []


def test_a_link_changed_while_the_folder_is_being_allowed_leaves_nothing_allowed(tmp_path, home, monkeypatch):
    """The lead's condition 4: symlinks resolved before the check and again at the moment of writing."""
    from neuroscifi import setup_cli
    from neuroscifi.instance.errors import ValidationError
    from neuroscifi.nervous import grants
    (home / "Work").mkdir()
    (home / "Link").symlink_to(home / "Work")
    path = tmp_path / "individual.sqlite"
    store.create(path, T0).close()
    real_grant = grants.grant

    def retarget_then_grant(db, spec, now, *, by):
        (home / "Link").unlink()
        (home / "Link").symlink_to(home / ".secret")                 # into a hidden folder, between check and write
        return real_grant(db, spec, now, by=by)
    monkeypatch.setattr(grants, "grant", retarget_then_grant)
    with closing(store.connect(path)) as db:
        with pytest.raises(ValidationError):
            setup_cli.place_allow(db, "Link", "change", "week", T0 + 5)
        assert db.execute("SELECT COUNT(*) FROM nervous_grants").fetchone() == (0,)
        assert not db.in_transaction


def test_a_folder_allowed_twice_is_one_allowance_and_one_removal_ends_it(console, home):
    """Security review, low: a double press on Allow made two grants, so one removal left the folder allowed."""
    c = console
    first = c.ok("POST", "/api/places", {"rel": "Downloads", "reach": "look", "until": "week"})["allowed"]
    again = c.ok("POST", "/api/places", {"rel": "Downloads", "reach": "change", "until": "week"})["allowed"]
    allowed = c.ok("GET", "/api/places")["allowed"]
    assert [(p["id"], p["reach"][:12]) for p in allowed] == [(again["id"], "Change files")] and first["id"] != again["id"]
    c.ok("POST", "/api/places/remove", {"id": again["id"]})
    assert c.ok("GET", "/api/places")["allowed"] == []
    assert [r[4] for r in rows(c)] == ["owner_console", "owner_console"]


def test_a_link_to_neuroscifis_own_data_is_never_offered(console, home, tmp_path):
    """Security review, low: a link to the folder holding the individual was offered, then refused when allowed."""
    c = console
    (home / "Documents" / "Data").symlink_to(tmp_path)                 # holds individual.sqlite
    names = [f["name"] for f in c.ok("GET", "/api/places/folders?rel=Documents")["folders"]]
    assert names == ["Taxes"]
    assert c.post("/api/places", {"rel": "Documents/Data", "reach": "look", "until": "week"})[0] == 400


def test_change_files_now_runs_a_script_when_asked_and_a_folder_allowed_before_is_offered_it_not_given_it(console,
                                                                                                         home):
    """Decision O-9: "Change files" on the page also runs a script there when the request asks; a folder allowed
    before keeps what it had, and the page offers the run, which keeps its time and changes nothing else."""
    c = console
    out = c.ok("POST", "/api/places", {"rel": "Documents/Taxes", "reach": "change", "until": "week"})["allowed"]
    assert out["reach"].startswith("Change files and run a script there when you ask") and out["run"] is True
    assert json.loads(rows(c)[0][5])["run"] == 1
    look = c.ok("POST", "/api/places", {"rel": "Music", "reach": "look", "until": "week"})["allowed"]
    assert look["run"] is False and look["offer_run"] is False
    with closing(store.connect(c.path)) as db:            # a folder allowed before today: changes, no run
        old = grants.grant(db, {"environment": "files", "scope_value": os.path.realpath(home / "Downloads"),
                                "risk_max": "persistent", "expires_at": c.clock[0] + 3600}, c.clock[0],
                           by="owner_console")
    (shown,) = [p for p in c.ok("GET", "/api/places")["allowed"] if p["id"] == old]
    assert shown["run"] is False and shown["offer_run"] is True and "run" not in shown["reach"]
    after = c.ok("POST", "/api/places/run", {"id": old})["allowed"]
    assert after["run"] is True and after["until"] == pytest.approx(c.clock[0] + 3600)
    assert after["folder"] == "~/Downloads" and after["id"] != old
    assert [p["folder"] for p in c.ok("GET", "/api/places")["allowed"]].count("~/Downloads") == 1
    assert c.post("/api/places/run", {"id": old})[0] == 400                   # the old one is gone
    assert c.post("/api/places/run", {"id": look["id"]})[0] == 400            # look only never runs
