"""The nervous background pass while Sleep is off (NERVOUS SPEC 14.2; lane N11): at most hourly, only with a live
grant and quiet off, never beside an action task, bounded by night_operations sandbox operations (0 by default:
replay trials only) and stopped by the owner's activity. The research worker's idle branch calls it only while Sleep
is off (driven in tests/webcortex/test_background.py, drive_nervous_consolidate)."""
import json

from nervous_loopkit import dump
from nervous_skillkit import NAMES, Clock, rename, world
from neuroscifi.instance import store
from neuroscifi.nervous import config, consolidate, record


def three_renames(tmp_path):
    db, path, ws = world(tmp_path)
    clock = Clock()
    for src, dst in NAMES[:3]:
        rename(db, path, ws, src, dst, clock=clock)
    return db, path, ws, clock


def records(db):
    return [json.loads(t)["nervous"] for (t,) in db.execute(
        "SELECT detail FROM web_events WHERE kind='decision' AND task_id IS NULL AND "
        "json_extract(detail,'$.nervous') IS NOT NULL ORDER BY id")]


def test_by_default_the_background_pass_induces_and_replays_but_runs_no_sandbox_trial(tmp_path):
    db, path, ws, clock = three_renames(tmp_path)
    out = consolidate.background_pass(db, clock(), db_path=path)
    assert out["ran"] is True and out["skipped"] is None
    (skill,) = record.skills(db)
    assert skill["state"] == "proposed"
    assert [t["kind"] for t in record.trials(db, skill["id"]) if t["kind"] != "regression"] == ["replay"]
    (rec,) = records(db)
    assert rec["pass"] == "background" and rec["operations"] == 0
    assert rec["skipped"] == {"sandbox": "operations_spent"} and rec["induced"] == [[skill["id"], "novelty"]]
    assert store.counter(db, consolidate.BACKGROUND_COUNTER) == int(clock())


def test_with_night_operations_the_background_pass_runs_sandbox_trials_within_them(tmp_path):
    db, path, ws, clock = three_renames(tmp_path)
    with store.write(db):
        config.write_row(db, config.NervousConfig(night_operations_cap=40, night_operations=10), clock(),
                         by="owner_cli")
    consolidate.background_pass(db, clock(), db_path=path)
    (skill,) = record.skills(db)
    assert skill["state"] == "proposed" and skill["trials_passed"] == 11 and records(db)[0]["operations"] == 10
    consolidate.background_pass(db, clock() + consolidate.BACKGROUND_EVERY, db_path=path)
    row = record.skill(db, skill["id"])
    assert row["state"] == "eligible" and row["trials_passed"] == 16 and records(db)[1]["operations"] == 5


def test_at_most_one_background_pass_an_hour_and_an_idle_one_writes_no_record(tmp_path):
    db, path, ws, clock = three_renames(tmp_path)
    now = clock()
    assert consolidate.background_pass(db, now, db_path=path)["ran"] is True
    before = dump(db)
    assert consolidate.background_pass(db, now + consolidate.BACKGROUND_EVERY - 1, db_path=path) == \
        {"ran": False, "skipped": "not_due"}
    assert dump(db) == before
    out = consolidate.background_pass(db, now + consolidate.BACKGROUND_EVERY, db_path=path)
    assert out["ran"] is True and out["record"]["wrote"] is False and len(records(db)) == 1
    assert store.counter(db, consolidate.BACKGROUND_COUNTER) == int(now + consolidate.BACKGROUND_EVERY)


def test_quiet_holds_the_background_pass_and_nothing_is_written(tmp_path):
    db, path, ws, clock = three_renames(tmp_path)
    store.set_config(db, {"quiet": True}, clock())
    before = dump(db)
    assert consolidate.background_pass(db, clock(), db_path=path) == {"ran": False, "skipped": "quiet"}
    assert dump(db) == before


def test_the_owners_activity_stops_the_background_pass_between_parts(tmp_path):
    db, path, ws, clock = three_renames(tmp_path)
    asked = []

    def owner_active():
        asked.append(1)
        return len(asked) > 1                       # the owner turns up once the first part has run
    out = consolidate.background_pass(db, clock(), db_path=path, stop=owner_active)
    assert out["ran"] is True and out["skipped"] == "stopped"
    rec = records(db)[0]
    assert list(rec["parts"]) == ["sweep"] and set(rec["skipped"].values()) == {"stopped"}
    assert record.skills(db) == []


def test_the_background_pass_never_starts_a_model_a_browser_or_the_network(tmp_path, monkeypatch):
    """Nothing it reaches opens a socket or starts a process (a sandbox trial is file operations in a copied
    folder)."""
    import socket
    import subprocess

    def refused(*args, **kwargs):
        raise AssertionError("the background pass reached the network or started a process")
    db, path, ws, clock = three_renames(tmp_path)
    with store.write(db):
        config.write_row(db, config.NervousConfig(night_operations_cap=40, night_operations=40), clock(),
                         by="owner_cli")
    monkeypatch.setattr(socket, "socket", refused)
    monkeypatch.setattr(socket, "create_connection", refused)
    monkeypatch.setattr(subprocess, "Popen", refused)
    out = consolidate.background_pass(db, clock(), db_path=path)
    assert out["ran"] is True and record.skills(db)[0]["state"] == "eligible"
