"""Day 1 package 5 item 6, the lead's condition 1: the console can now allow folders, so no action level reaches its
grant route or reads its key. The console's own address (a loopback address at its port: the default one, or the one
this individual's console runs at) is refused whatever a grant allows, with or without the port in the grant; the
key's file beside the database is in no folder that can be allowed and hidden from every sandbox; a command naming
it leaves its workspace. (Without the key the console answers 403 to anything else: tests/console.)"""
import os

import pytest

from nervous_testkit import Env, Op, argv, decide, grant, individual, task, url
from neuroscifi.instance.errors import ValidationError
from neuroscifi.nervous import authority, environments, grants
from neuroscifi.nervous.levels import cli

READ = dict(kind="read", level="structure", verb="discover", how="read")
GO = dict(kind="navigate", level="structure", verb="navigate", how="go_to")
CALL = dict(kind="http_post", level="api", verb="edit", how="call", value_source="text", value_ref="{}")


@pytest.fixture
def db(tmp_path):
    db, _ = individual(tmp_path)
    try:
        yield db
    finally:
        db.close()


def web(db, value):
    grant(db, environment="web", scope_value=value, loopback=True, risk_max="persistent")


@pytest.mark.parametrize("value", ["127.0.0.1:8766", "localhost:8766"])
def test_a_browser_grant_of_the_consoles_own_address_reaches_nothing_there(db, value):
    web(db, value)
    host = value.split(":")[0]
    for op in (Op(**READ, targets=(url(f"http://{host}:8766/"),)),
               Op(**GO, targets=(url(f"http://{host}:8766/#places"),))):
        found = decide(db, op, Env(kind="web"), the_task=task(intentions={0: op.verb}, ceiling="persistent"))
        assert (found.allowed, found.reason) == (False, "out_of_scope"), op


def test_a_service_grant_on_loopback_with_or_without_the_port_reaches_no_console_route(db):
    for value in ("127.0.0.1", "127.0.0.1:8766"):
        grant(db, environment="service", scope_kind="http_host", scope_value=value, loopback=True,
              risk_max="persistent")
    the_task = task(intentions={0: "edit"}, ceiling="persistent")
    for target in ("http://127.0.0.1:8766/api/places", "http://127.0.0.1:8766/api/places/remove"):
        found = decide(db, Op(**CALL, targets=(url(target),)), Env(kind="service"), the_task=the_task)
        assert not found.allowed and found.reason == "out_of_scope", target


@pytest.mark.parametrize("host", ["127.0.0.1", "neurosf.localhost"])
def test_the_console_at_another_port_is_its_own_address_too(tmp_path, host):
    db, path = individual(tmp_path)
    try:
        path.with_name(path.stem + ".console.url").write_text(f"http://{host}:9123/#token=" + "k" * 43)
        assert authority.console_ports(db) == {8766, 9123}
        web(db, "127.0.0.1:9123")
        web(db, "127.0.0.1:8080")
        the_task = task(intentions={0: "discover"}, ceiling="persistent")
        refused = decide(db, Op(**READ, targets=(url("http://127.0.0.1:9123/"),)), Env(kind="web"), the_task=the_task)
        assert refused.reason == "out_of_scope"
        other = decide(db, Op(**READ, targets=(url("http://127.0.0.1:8080/"),)), Env(kind="web"), the_task=the_task)
        assert other.allowed                                          # another local site stays as it was
    finally:
        db.close()


def test_the_keys_file_is_in_no_folder_that_can_be_allowed_and_hidden_from_every_sandbox(tmp_path):
    (tmp_path / "data").mkdir()
    db, path = individual(tmp_path / "data")
    try:
        key_file = path.with_name(path.stem + ".console.url")
        key_file.write_text("http://127.0.0.1:8766/#token=" + "k" * 43)
        for folder in (path.parent, tmp_path):
            with pytest.raises(ValidationError):
                grants.grant(db, {"environment": "files", "scope_value": str(folder), "risk_max": "observe"},
                             1_800_000_000.0, by="owner_console")
        assert os.path.dirname(os.path.abspath(path)) in environments.provider_context(path)["hide"]
        ws = tmp_path / "ws"
        ws.mkdir()
        assert cli.check_argv(["cat", str(key_file)], str(ws)) is not None      # it leaves the workspace
        assert cli.check_argv(["cat", "../data/" + key_file.name], str(ws)) is not None
    finally:
        db.close()


def test_a_command_family_grant_cannot_name_the_consoles_port_as_a_target(db, tmp_path):
    """A terminal grant has no network by default; a command's URL is never a target it may reach (curl is in no
    family)."""
    ws = tmp_path / "ws"
    ws.mkdir()
    grant(db, environment="terminal", scope_value="files", cwd=str(ws), risk_max="persistent")
    assert cli.check_argv(["curl", "http://127.0.0.1:8766/api/places"], str(ws)) is not None
    found = decide(db, Op(kind="run", level="cli", verb="transform", how="run",
                          targets=(argv("curl", "http://127.0.0.1:8766/api/places"),)), Env(kind="terminal"),
                   the_task=task(intentions={0: "transform"}, ceiling="persistent"))
    assert not found.allowed


@pytest.mark.parametrize("host", ["0.0.0.0", "0", "127.1", "2130706433", "0x7f000001", "0177.0.0.1", "[::]"])
def test_every_spelling_of_this_machine_is_the_consoles_address_at_its_port(db, host):
    """Security review, low: 0.0.0.0, 127.1 and the one-number and hex spellings reach this machine too."""
    assert authority.console_address(db, f"http://{host}:8766/api/places")
    assert not authority.console_address(db, f"http://{host}:8080/")


@pytest.mark.parametrize("host", ["example.org", "10.0.0.1", "beef.cafe", "deadbeef", "8.8.8.8"])
def test_another_host_at_the_consoles_port_is_not_the_console(db, host):
    assert not authority.console_address(db, f"http://{host}:8766/")
