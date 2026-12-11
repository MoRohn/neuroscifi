"""The kill switch, `nsf nervous stop` (NERVOUS SPEC 6.6), as far as schema 29 goes. Step 1 (settings `halted`) is
complete. Step 2 acts on `web_tasks` rows with `mode = 'act'`, which exist from migration 30 (lane N6), and step 3
on `nervous_requests`, which exists from migration 32 (lane N13): step 2 is tested here on a file without its words
(nothing to act on) and on a stand-in `web_tasks` with migration 30's words added to its CHECKs, step 3 on the real
table of migration 32. The loop's own stop between operations
(`test_loop_stops_before_next_operation`) belongs to the runner of wave W2 and is not here."""
from contextlib import closing
import sqlite3

import pytest

from neuroscifi import cli
from neuroscifi.instance import store
from neuroscifi.nervous import authority, config
from neuroscifi.nervous import cli as nervous_cli

from nervous_testkit import T0, Env, Op, decide, grant, individual, path

QUEUED, ACTING, DONE = (f"{c * 8}-2222-3333-4444-555555555555" for c in "abc")


@pytest.fixture
def db(tmp_path):
    db, _ = individual(tmp_path)
    yield db
    db.close()


def _with_action_tasks(path_):
    """The individual's web_tasks as migration 30 will word it: mode `act`, status `acting` (a stand-in: the table's
    stored SQL gains the two words; nothing else of it changes)."""
    with closing(sqlite3.connect(path_)) as raw:
        raw.execute("PRAGMA writable_schema=ON")
        raw.execute("UPDATE sqlite_master SET sql=replace(replace(sql, '''gap_resolution'')', "
                    "'''gap_resolution'',''act'')'), '''cancelled'')', '''cancelled'',''acting'')') "
                    "WHERE type='table' AND name='web_tasks'")
        version = raw.execute("PRAGMA schema_version").fetchone()[0]
        raw.execute(f"PRAGMA schema_version={version + 1}")
        raw.execute("PRAGMA writable_schema=OFF")
        raw.commit()
        assert raw.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    db = store.open_existing(path_, graph_migration=False)
    with store.write(db):
        for task_id, mode, status in ((QUEUED, "act", "queued"), (ACTING, "act", "acting"),
                                      (DONE, "quick_lookup", "queued")):
            db.execute("INSERT INTO web_tasks(id, objective, mode, status, origin, created_at, updated_at, "
                       "lease_holder, lease_expires_at) VALUES(?, 'x', ?, ?, 'cli', ?, ?, 'w', ?)",
                       (task_id, mode, status, T0, T0, T0 + 60))
    return db


def test_stop_sets_halted_and_nothing_is_allowed_until_resume(db, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    grant(db, environment="files", scope_value=str(work), risk_max="persistent")
    op = Op(targets=(path(work / "a"),), value_source="text", value_ref="x")
    assert decide(db, op, Env()).allowed
    out = nervous_cli.stop(db, T0 + 1)
    assert out == {"halted": True, "tasks_cancelled": 0, "tasks_asked": 0, "requests_revoked": 0,
                   "grants_revoked": 0, "devices": []}      # (schema 30 holds action tasks, 32 requests: none here;
                                                            # N17: the enrolled devices the halt reaches, none)
    loaded = config.load(db)
    assert loaded.config.halted and loaded.set_by == "owner_cli" and loaded.inert
    assert decide(db, op, Env()).reason == "halted"
    assert authority.any_grant(db)                                         # stop does not revoke
    nervous_cli._cmd_resume(db, None, T0 + 2)
    assert not config.load(db).config.halted and decide(db, op, Env()).allowed


def test_stop_on_a_damaged_row_still_stops(db):
    with store.write(db):
        db.execute("INSERT INTO meta(key, value) VALUES('nervous', 'damaged')")
    nervous_cli.stop(db, T0)
    assert config.load(db).problem is None and config.load(db).config.halted


def test_stop_cancels_queued_and_running_and_revokes_leases(tmp_path):
    """Step 2 on a file whose web_tasks can hold action tasks: the queued one is cancelled at once (with its event
    and its lease cleared), the running one is asked to cancel; a research task is left alone."""
    db, where = individual(tmp_path)
    db.close()
    db = _with_action_tasks(where)
    try:
        out = nervous_cli.stop(db, T0 + 5)
        assert (out["tasks_cancelled"], out["tasks_asked"]) == (1, 1)
        rows = {r[0]: r[1:] for r in db.execute("SELECT id, status, cancel_requested, finished_at, lease_holder "
                                                 "FROM web_tasks")}
        assert rows[QUEUED] == ("cancelled", 1, T0 + 5, None)
        assert rows[ACTING] == ("acting", 1, None, "w")                     # the loop stops it at its next point
        assert rows[DONE] == ("queued", 0, None, "w")
        events = db.execute("SELECT task_id, kind, detail FROM web_events").fetchall()
        assert events == [(QUEUED, "cancelled", '{"reason": "stopped by the owner"}')]
        assert nervous_cli.stop(db, T0 + 6)["tasks_asked"] == 0             # asked once
    finally:
        db.close()


def test_stop_revokes_open_delegations_when_the_table_exists(db):
    from test_nervous_schema_32 import enrolled, request_row
    enrolled(db)
    ids = {state: "nq_" + c * 32 for state, c in zip(("sent", "accepted", "done", "failed"), "1234")}
    with store.write(db):
        for state, rid in ids.items():
            db.execute(*request_row(rid, task_id=None, episode_id=None, n=None))
            if state != "sent":
                db.execute("UPDATE nervous_requests SET state='accepted', lease_holder='d', lease_expires_at=? "
                           "WHERE id=?", (T0 + 60, rid))
            if state in ("done", "failed"):
                db.execute("UPDATE nervous_requests SET state=?, result='{}' WHERE id=?", (state, rid))
    assert nervous_cli.stop(db, T0 + 3)["requests_revoked"] == 2
    assert dict(db.execute("SELECT id, state FROM nervous_requests")) == {
        ids["sent"]: "revoked", ids["accepted"]: "revoked", ids["done"]: "done", ids["failed"]: "failed"}


def test_stop_revoke_revokes_every_grant_as_the_kill_switch(db, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    for _ in range(2):
        grant(db, environment="files", scope_value=str(work), risk_max="observe")
    out = nervous_cli.stop(db, T0 + 3, revoke=True)
    assert out["grants_revoked"] == 2 and not authority.any_grant(db)
    assert {r for (r,) in db.execute("SELECT DISTINCT revoked_by FROM nervous_grants")} == {"kill_switch"}


def test_the_stop_command_says_what_it_did(tmp_path, capsys):
    _, where = individual(tmp_path, "s.sqlite")
    assert cli.main(["nervous", "stop", "--db", str(where)]) == 0
    said = capsys.readouterr().out.splitlines()
    assert said[0] == ("Stopped: 0 queued or running actions cancelled, 0 delegations revoked, 0 grants "
                       "revoked.")                       # (schema 30 holds action tasks, 32 delegations)
    assert said[1] == ("Stopped: nothing acts until `nsf nervous resume`; your Neuro agent does nothing in your "
                       "environments meanwhile.")
    assert cli.main(["nervous", "resume", "--db", str(where)]) == 0
