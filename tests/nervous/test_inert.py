"""Invariant I1 (NERVOUS SPEC 1, AMENDMENTS E6): with no grant in force, or with the nervous settings stopped or
unreadable, every research submission is what it was before action tasks existed: prepare's answer and every stored row are
those of the path that never asks nervous.intake (nervous_offer=False), the model is never offered `act`, nothing is
written to a nervous table, and the forget and the worker's claim behave as before. Automatic owner requests for
local file operations stop before research."""
import json

import pytest

from neuroscifi.instance import governance, schema, store
from neuroscifi.instance.errors import InstanceError
from neuroscifi.nervous import config, grants, intake
from neuroscifi.webcortex import kind_choice, orchestrator, scheduler, state

from nervous_testkit import T0

ASKS = ("Rename notes.txt to old.txt in my workspace", "Send the report in workspace to Sam",
        "Open example.org and fill in the form", "How tall is the Eiffel Tower?", "Is it true that coffee dehydrates?",
        "Compare Rust and Go for a small web service", "Keep me informed about outages at example.org",
        "Delete the old files in my workspace permanently")
CALLS = [dict(origin="console"), dict(origin="cli"), dict(origin="voice"), dict(origin="console", mode="act"),
         dict(origin="cli", mode="quick_lookup"), dict(origin="pocket", family="f" * 64), dict(origin="mcp"),
         dict(origin="curiosity"), dict(origin="owner", mode="act")]


def _blocked(ask, call):
    return ask in (ASKS[0], ASKS[-1]) and "mode" not in call and call["origin"] in ("console", "cli", "voice")


def _individual(tmp_path, name, *, setup=None):
    db = store.create(tmp_path / name, T0)
    state.set_config(db, {"enabled": True, "kind_choice": False}, T0)
    (tmp_path / "workspace").mkdir(exist_ok=True)
    if setup is not None:
        setup(db, tmp_path)
    return db


def _outcome(fn):
    try:
        out = fn()
    except InstanceError as exc:
        return type(exc).__name__, str(exc)
    return out


def _prepared(db, ask, call, offer):
    out = _outcome(lambda: orchestrator.prepare(db, ask, T0 + 1, nervous_offer=offer, **call))
    if isinstance(out, dict):
        out = dict(out, budget=out["budget"] if isinstance(out["budget"], dict) else out["budget"].to_json())
    return out


def _stored(db):
    tasks = [r[1:] for r in db.execute("SELECT rowid, objective, mode, status, stage, origin, family, budget, usage, "
                                       "checkpoint FROM web_tasks ORDER BY rowid")]
    events = [(k, json.loads(d)) for k, d in db.execute("SELECT kind, detail FROM web_events ORDER BY id")]
    return tasks, events


def _nervous_rows(db):
    return {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in schema.NERVOUS_TABLES
            if t != "nervous_grants"}


def _stopped(db, tmp_path):
    grants.grant(db, {"environment": "files", "scope_value": str(tmp_path / "workspace"), "risk_max": "persistent"},
                 T0, by="owner_cli")
    with store.write(db):
        config.write_row(db, config.NervousConfig(halted=True), T0, by="owner_cli")


def _unreadable(db, tmp_path):
    grants.grant(db, {"environment": "files", "scope_value": str(tmp_path / "workspace"), "risk_max": "persistent"},
                 T0, by="owner_cli")
    with store.write(db):
        db.execute("INSERT INTO meta(key, value) VALUES('nervous', '[1]')")


def _revoked(db, tmp_path):
    gid = grants.grant(db, {"environment": "files", "scope_value": str(tmp_path / "workspace"),
                            "risk_max": "persistent"}, T0, by="owner_cli")
    grants.revoke(db, gid, T0, by="owner_cli")


def _expired(db, tmp_path):
    grants.grant(db, {"environment": "files", "scope_value": str(tmp_path / "workspace"), "risk_max": "persistent",
                      "expires_at": T0 + 0.5}, T0, by="owner_cli")


@pytest.mark.parametrize("setup", [None, _stopped, _unreadable, _revoked, _expired],
                         ids=["no_grant", "halted", "unreadable", "revoked", "expired"])
def test_with_no_grant_in_force_prepare_is_the_path_without_nervous(tmp_path, setup):
    db = _individual(tmp_path, "i.sqlite", setup=setup)
    try:
        for ask in ASKS:
            for call in CALLS:
                assert intake.offer(db, call["origin"], call.get("family"), T0 + 1) is None
                if _blocked(ask, call):
                    assert _prepared(db, ask, call, True)[0] == "Conflict"
                    continue
                assert _prepared(db, ask, call, True) == _prepared(db, ask, call, False), (ask, call)
                if call.get("mode") == "act":
                    assert _prepared(db, ask, call, True)[0] == "ValidationError"
    finally:
        db.close()


@pytest.mark.parametrize("setup", [None, _stopped, _unreadable], ids=["no_grant", "halted", "unreadable"])
def test_with_no_grant_in_force_every_stored_row_is_the_path_without_nervous(tmp_path, setup):
    """Two individuals take the same submissions, one through the product path and one with nervous_offer=False:
    the tasks and events they store are the same, no task is an action and no nervous row is written."""
    product = _individual(tmp_path, "a.sqlite", setup=setup)
    without = _individual(tmp_path, "b.sqlite", setup=setup)
    try:
        for ask in ASKS:
            for call in CALLS:
                if call.get("mode") == "act" or call["origin"] == "curiosity":
                    continue
                one = _outcome(lambda: orchestrator.submit(product, ask, T0 + 1, **call))
                if _blocked(ask, call):
                    assert one[0] == "Conflict"
                    assert _stored(product) == _stored(without)
                    continue
                two = _outcome(lambda: orchestrator.submit(without, ask, T0 + 1, nervous_offer=False, **call))
                assert type(one) is type(two)
        assert _stored(product) == _stored(without)
        assert all(mode != "act" for _, mode, *_ in _stored(product)[0])
        assert set(_nervous_rows(product).values()) == {0}
        assert kind_choice.ACT_MEASUREMENT is None
    finally:
        product.close()
        without.close()


def test_with_no_grant_the_forget_and_the_claim_are_as_before(tmp_path):
    db = _individual(tmp_path, "i.sqlite")
    try:
        first = orchestrator.submit(db, "How tall is the Eiffel Tower?", T0, origin="console")["id"]
        second = orchestrator.submit(db, "How tall is Mont Blanc?", T0, origin="console")["id"]
        assert scheduler.claim_next(db, "me:1:1", T0 + 2) == (first, False)
        effects = governance.forget_research(db, second, T0 + 3)
        assert effects["status"] != "absent"
        assert set(_nervous_rows(db).values()) == {0}
        assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 1
    finally:
        db.close()
