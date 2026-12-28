"""Schema 30, NERVOUS wave W2 (SPEC 4.3 with AMENDMENTS A3, B1-B3, D3, E1, E2 and ruling R-8): the migration is a named
constant after 29's, `web_tasks` is rebuilt keeping every row, index and trigger with only its two lists widened and two
table CHECKs added, a populated file at 29 takes one safety copy and keeps every row byte for byte, the SQL words mirror
nervous/vocab.py, and what the database itself refuses in the four new tables (a step is resolved once, a summary goes
when its last reference goes)."""
from contextlib import closing
import hashlib
import json
import re
import sqlite3

import pytest

from neuroscifi.instance import checkpoints, imagined, schema, store
from neuroscifi.nervous import vocab
from neuroscifi.webcortex import types

from nervous_testkit import T0, individual

TASK = "11111111-2222-3333-4444-555555555555"
EPISODE = "ne_" + "a" * 32
GRANT = "ng_" + "b" * 32
D1, D2, D3 = "1" * 64, "2" * 64, "3" * 64
CLASS = "0123456789abcdef"


@pytest.fixture
def db(tmp_path):
    db, _ = individual(tmp_path)
    yield db
    db.close()


def _write(db, sql, params=()):
    with store.write(db):
        db.execute(sql, params)


def _refused(db, sql, params=()):
    with pytest.raises(sqlite3.IntegrityError):
        _write(db, sql, params)


def _row(table, **values):
    return f"INSERT INTO {table}({', '.join(values)}) VALUES({', '.join('?' * len(values))})", tuple(values.values())


def task_row(task_id=TASK, mode="act", status="completed", **kw):
    row = {"id": task_id, "objective": "rename a.txt to b.txt in my workspace", "mode": mode, "status": status,
           "origin": "cli", "created_at": T0, "updated_at": T0}
    row.update(kw)
    return _row("web_tasks", **row)


def episode_row(episode=EPISODE, task_id=TASK, **kw):
    row = {"id": episode, "task_id": task_id, "origin": "task", "device": "home", "environment": "files",
           "env_class": CLASS, "intent_class": CLASS, "verbs": json.dumps(["organize"]), "objective_digest": "0" * 64,
           "ceiling": "persistent", "initial_digest": D1, "started_at": T0}
    row.update(kw)
    return _row("nervous_episodes", **row)


def step_row(n=1, episode=EPISODE, **kw):
    row = {"episode_id": episode, "n": n, "intention": json.dumps({"i": 0, "verb": "organize", "object": "a.txt",
                                                                     "params": ["to"]}),
           "level": "cli", "op": "move_path", "target": None, "args": "{}", "risk": "persistent", "grant_id": GRANT,
           "decision": "allowed", "refusal": None, "result": "performed", "predicates": "[]", "before_digest": D1,
           "after_digest": D2, "verdict": "pass", "channel": "independent", "failed": "[]", "device": "home",
           "at": T0 + n}
    row.update(kw)
    return _row("nervous_steps", **row)


def percept_row(digest, **kw):
    row = {"digest": digest, "environment": "files", "env_class": CLASS, "summary": "{}", "entities": 0,
           "created_at": T0, "used_at": T0}
    row.update(kw)
    return _row("nervous_percepts", **row)


# ---- the migration ---------------------------------------------------------------------------------------------------

def test_migration_30_is_a_named_constant_after_29():
    at = schema.MIGRATIONS.index(schema._MIGRATION_NERVOUS_W2)
    assert at == schema.MIGRATIONS.index(schema._MIGRATION_NERVOUS_W1) + 1 == 29
    assert store.SAFETY_COPY_LAST >= at + 1 == 30                                 # B3: a safety copy before it
    assert schema.MIGRATIONS.count(schema._MIGRATION_NERVOUS_W2) == 1
    for table in schema.NERVOUS_W2_TABLES:
        assert f"CREATE TABLE IF NOT EXISTS {table}(" in schema._MIGRATION_NERVOUS_W2
        assert all(f"{table}(" not in m for m in schema.MIGRATIONS[:at])
    assert schema.NERVOUS_TABLES[:7] == schema.NERVOUS_W1_TABLES + schema.NERVOUS_W2_TABLES    # (then 31's)


def test_sql_mirrors_python():
    assert schema.NERVOUS_VERBS == vocab.VERBS
    assert schema.NERVOUS_LEVELS == vocab.LEVELS
    assert schema.NERVOUS_OPERATIONS == vocab.OPERATIONS
    assert schema.NERVOUS_EPISODE_ORIGINS == vocab.EPISODE_ORIGINS
    assert schema.NERVOUS_EPISODE_OUTCOMES == vocab.EPISODE_OUTCOMES
    assert schema.NERVOUS_CHANNELS == vocab.CHANNELS
    assert schema.NERVOUS_STEP_DECISIONS == vocab.STEP_DECISIONS
    assert schema.NERVOUS_STEP_RESULTS == vocab.STEP_RESULTS and "performing" in vocab.STEP_RESULTS        # D3
    assert schema.NERVOUS_VERDICTS == vocab.VERDICTS
    assert schema.NERVOUS_RECOVERY_RUNGS == vocab.RECOVERY_RUNGS
    assert schema.NERVOUS_GIVE_UP_REASONS == vocab.GIVE_UP_REASONS and "interrupted_action" in vocab.GIVE_UP_REASONS
    assert schema.NERVOUS_REFUSALS == vocab.REFUSALS
    assert schema.NERVOUS_EPISODE_REASONS == tuple(dict.fromkeys(vocab.GIVE_UP_REASONS + vocab.REFUSALS))   # R-3
    assert schema.NERVOUS_CEILING_REASONS == vocab.CEILING_REASONS                                        # R-8
    assert schema.WEB_TASK_MODES_30 == types.TASK_MODES and schema.WEB_TASK_STATES_30 == types.TASK_STATES
    assert set(schema.WEB_TASK_ACT_STATES) == {"queued", "acting", *types.TERMINAL_STATES}
    with closing(sqlite3.connect(":memory:")) as raw:
        schema.migrate(raw)
        for table, column, words in [("nervous_episodes", "origin", vocab.EPISODE_ORIGINS),
                                     ("nervous_episodes", "ceiling", vocab.RISK_CLASSES),
                                     ("nervous_episodes", "ceiling_reason", vocab.CEILING_REASONS),
                                     ("nervous_steps", "level", vocab.LEVELS),
                                     ("nervous_steps", "decision", vocab.STEP_DECISIONS),
                                     ("nervous_steps", "result", vocab.STEP_RESULTS),
                                     ("nervous_steps", "verdict", vocab.VERDICTS),
                                     ("nervous_routes", "verb", vocab.VERBS)]:
            assert _words_of(raw, table, column) == words, (table, column)


def _words_of(raw, table, column):
    sql = " ".join(raw.execute("SELECT sql FROM sqlite_master WHERE name=?", (table,)).fetchone()[0].split())
    match = re.search(rf"\b{column} IN \(([^)]*)\)", sql)
    return tuple(w.strip().strip("'") for w in match.group(1).split(","))


def _master(raw, table):
    return sorted(raw.execute("SELECT type, name, tbl_name, sql FROM sqlite_master WHERE tbl_name=? ORDER BY name",
                              (table,)).fetchall())


def _without_the_two_lists(sql):
    """A web_tasks statement with the mode and status lists and the table CHECKs of version 30 taken out."""
    sql = " ".join((sql or "").split())
    sql = re.sub(r"CHECK\(mode IN \([^)]*\)\)", "CHECK(mode IN (…))", sql)
    sql = re.sub(r"CHECK\(status IN \([^)]*\)\)", "CHECK(status IN (…))", sql)
    sql = sql.replace(", CHECK(status <> 'acting' OR mode = 'act')", "")
    return re.sub(r", CHECK\(mode <> 'act' OR status IN \([^)]*\)\)\)$", ")", sql)


def test_web_tasks_rebuild_keeps_every_index_and_trigger(tmp_path):
    """E1: sqlite_master's rows for web_tasks before and after 30 are equal apart from the two CHECK lists (and the
    two table CHECKs); the one object added on the table is nervous_episodes_follow_task."""
    with closing(sqlite3.connect(tmp_path / "f.sqlite")) as raw:
        schema.migrate(raw, until=29)
        before = _master(raw, "web_tasks")
        schema.migrate(raw, until=30)      # (32 adds nervous_requests_follow_task: test_nervous_schema_32)
        after = _master(raw, "web_tasks")
    assert [r[:3] for r in before] == [r[:3] for r in after if r[1] != "nervous_episodes_follow_task"]
    assert {r[1] for r in after} - {r[1] for r in before} == {"nervous_episodes_follow_task"}
    assert {r[1] for r in before} == {"web_tasks", "sqlite_autoindex_web_tasks_1", "web_tasks_status",
                                      "web_tasks_family", "web_tasks_no_imagined_i", "web_tasks_no_imagined_u",
                                      "web_tasks_no_artifact_i", "web_tasks_no_artifact_u"}
    old, new = dict((r[1], r[3]) for r in before), dict((r[1], r[3]) for r in after)
    for name in old:
        if name == "web_tasks":
            assert _without_the_two_lists(new[name]) == _without_the_two_lists(old[name]) != " ".join(
                new[name].split())
        else:
            assert new[name] == old[name], name
    assert "'act'" in new["web_tasks"] and "'acting'" in new["web_tasks"]


def test_web_tasks_holds_an_action_task_only_in_its_statuses(db):
    _write(db, *task_row(status="queued"))
    _write(db, "UPDATE web_tasks SET status='acting' WHERE id=?", (TASK,))
    _refused(db, "UPDATE web_tasks SET status='reading' WHERE id=?", (TASK,))           # no research stage
    _refused(db, *task_row("22222222-2222-3333-4444-555555555555", mode="technical", status="acting"))
    _refused(db, *task_row("33333333-2222-3333-4444-555555555555", mode="acting"))
    _write(db, *task_row("44444444-2222-3333-4444-555555555555", mode="technical", status="reading"))
    _refused(db, *task_row("55555555-2222-3333-4444-555555555555", parent_id="imagined:" + "a" * 32))   # triggers
    _refused(db, *task_row("66666666-2222-3333-4444-555555555555", parent_id="artifact-" + "a" * 32))   # are back


# ---- a populated file at 29 ------------------------------------------------------------------------------------------

def _at_29(monkeypatch, path):
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:29])
        m.setattr(schema, "SCHEMA_VERSION", 29)
        m.setattr(store, "SCHEMA_VERSION", 29)
        m.setattr(store, "SAFETY_COPY_LAST", 29)
        db = store.create(path, T0)
        _populate(db)
        db.close()
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == 29


def _populate(db):
    """Research tasks in several statuses (one with a parent, a result, a checkpoint and a lease), their events and
    sources, an imagined record and an artifact index row: what a lived individual holds at 29."""
    ids = [f"{i:08x}-2222-3333-4444-555555555555" for i in range(1, 6)]
    with store.write(db):
        for i, (task_id, status) in enumerate(zip(ids, ("completed", "partial", "failed", "reading", "queued"))):
            db.execute(*task_row(task_id, mode=types.MODES[i], status=status, origin="console",
                                 parent_id=ids[0] if i == 2 else None,
                                 result=json.dumps({"answer": [{"text": f"answer {i}"}]}) if i < 2 else None,
                                 checkpoint=json.dumps({"stage": "reading"}) if i == 3 else None,
                                 lease_holder="host:1" if i == 3 else None,
                                 lease_expires_at=T0 + 99 if i == 3 else None,
                                 budget=json.dumps({"max_pages": 3}), usage=json.dumps({"pages": i}),
                                 started_at=T0 + 1 if i < 4 else None, finished_at=T0 + 2 if i < 3 else None,
                                 created_at=T0 + i, updated_at=T0 + i + 0.5))
            db.execute("INSERT INTO web_events(task_id, kind, detail, created_at) VALUES(?, 'submitted', '{}', ?)",
                       (task_id, T0 + i))
        db.execute("DELETE FROM web_tasks WHERE id=?", (ids[1],))          # a gap in the rowids, kept as it is
        db.execute(*task_row(ids[1], mode="deep_research", status="cancelled", created_at=T0 + 9, updated_at=T0 + 9))
    columns = {r[1]: r for r in db.execute("PRAGMA table_info(web_sources)")}
    row = {c: (ids[0] if c == "task_id" else T0 if r[2] == "REAL" else 0 if r[2] == "INTEGER" else
               "page" if c == "kind" else "live" if c == "retrieval_mode" else f"{c}-x")
           for c, r in columns.items() if r[3] and r[4] is None and r[5] == 0}
    with store.write(db):
        db.execute(*_row("web_sources", **row))
        db.execute(*_row("artifacts", id="artifact-" + "c" * 32, sha256="d" * 64, size=3, family="text",
                         format="txt", media_type="text/plain", origin="given", label="notes.txt",
                         index_json="{}", created_at=T0))
        db.execute("INSERT INTO meta(key, value) VALUES('nervous_test', 'kept')")
    imagined.record(db, **imagined.example(7), now=T0)


def _rows(path):
    with closing(sqlite3.connect(path)) as raw:
        tables = [n for (n,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {t: raw.execute(f"SELECT rowid, * FROM {t} ORDER BY rowid").fetchall() for t in tables}


def _digests(rows):
    return {t: hashlib.sha256(repr([[(type(v).__name__, v) for v in r] for r in rs]).encode()).hexdigest()
            for t, rs in rows.items()}


def test_a_populated_29_file_migrates_with_one_safety_copy_and_keeps_every_row(tmp_path, monkeypatch):
    path = tmp_path / "at29.sqlite"
    _at_29(monkeypatch, path)
    before = _rows(path)
    assert len(before["web_tasks"]) == 5 and before["web_events"] and before["web_sources"]
    taken, create = [], checkpoints.create

    def watched(db, *args, **kwargs):
        taken.append(db.execute("PRAGMA user_version").fetchone()[0])
        return create(db, *args, **kwargs)
    monkeypatch.setattr(checkpoints, "create", watched)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert taken == [29] and len(checkpoints.listing(db)) == 1             # B3: one safety copy, at 29
        assert db.execute("SELECT name FROM sqlite_temp_master").fetchall() == []
    finally:
        db.close()
    after = _rows(path)
    assert set(after) - set(before) == set(schema.NERVOUS_TABLES) - set(schema.NERVOUS_W1_TABLES) \
        | set((schema.WEB_TASK_PREMISES_TABLES + schema.PROJECT_TABLES + schema.APPROVAL_TABLES + schema.FORESIGHT_TABLES + schema.DIALOGUE_TABLES
        + schema.GROWTH_TABLES + schema.REST_TABLES + schema.NERVOUS_GROWTH_TABLES))                                                       # (and later)
    assert all(after[t] == [] for t in schema.NERVOUS_W2_TABLES)
    same = set(before) - {"checkpoints", "counters"}
    assert {t: len(after[t]) for t in same} == {t: len(before[t]) for t in same}
    assert {t: d for t, d in _digests(after).items() if t in same} == {t: d for t, d in _digests(before).items()
                                                                        if t in same}
    assert [r[0] for r in after["web_tasks"]] == [r[0] for r in before["web_tasks"]]   # rowids, a gap included
    store.open_existing(path).close()
    assert taken == [29]


# ---- what the database refuses ---------------------------------------------------------------------------------------

def _episode(db, **kw):
    _write(db, *task_row())
    _write(db, *episode_row(**kw))


@pytest.mark.parametrize("change", [
    {"id": "ne_short"}, {"task_id": "not-a-uuid"}, {"task_id": None}, {"origin": "exploration"}, {"origin": "dream"},
    {"device": "phone"}, {"environment": "kitchen"}, {"env_class": "0123"}, {"intent_class": "G" * 16},
    {"verbs": "[]"}, {"verbs": json.dumps(["fly"])}, {"verbs": json.dumps(["edit"] * 21)}, {"verbs": "{bad"},
    {"objective_digest": "0" * 16}, {"ceiling": "anything"}, {"ceiling_reason": "page"}, {"initial_digest": "A" * 64},
    {"outcome": "verified"}, {"outcome": "won", "finished_at": T0 + 1}, {"finished_at": T0 - 1, "outcome": "failed"},
    {"channel": "loud"}, {"reflex": 2}, {"skill_id": "ng_" + "a" * 32}, {"steps": -1}, {"seconds": -0.5},
    {"reason": "bored"}, {"policy": "[]"}, {"policy": json.dumps({"x": "y" * 5000})},
])
def test_an_episode_outside_its_checks_is_refused(db, change):
    _write(db, *task_row())
    _refused(db, *episode_row(**change))


def test_an_episode_is_fixed_settled_once_and_its_ceiling_never_moves(db):
    _episode(db)
    _write(db, *episode_row("ne_" + "c" * 32, task_id=None, origin="exploration", ceiling="outward",
                            ceiling_reason="cue_and_granted_place", reason="halted"))   # R-8; R-3's shared word
    for column, value in [("ceiling", "irreversible"), ("ceiling_reason", "cue_and_granted_place"),
                          ("task_id", None), ("objective_digest", "f" * 64), ("initial_digest", D2),
                          ("started_at", T0 + 5)]:
        _refused(db, f"UPDATE nervous_episodes SET {column}=? WHERE id=?", (value, EPISODE))
    _write(db, "UPDATE nervous_episodes SET steps=3, tokens=40, seconds=1.5, verbs=? WHERE id=?",
           (json.dumps(["organize", "verify"]), EPISODE))
    _refused(db, "UPDATE nervous_episodes SET verbs='[\"fly\"]' WHERE id=?", (EPISODE,))
    _write(db, "UPDATE nervous_episodes SET outcome='verified', channel='independent', final_digest=?, "
           "finished_at=? WHERE id=?", (D2, T0 + 3, EPISODE))
    _refused(db, "UPDATE nervous_episodes SET outcome='failed' WHERE id=?", (EPISODE,))
    _refused(db, *episode_row())                                                       # never written twice
    _refused(db, "INSERT OR REPLACE INTO nervous_episodes(id, task_id, origin, device, environment, env_class, "
             "intent_class, verbs, objective_digest, ceiling, initial_digest, started_at) "
             "SELECT id, task_id, origin, device, environment, env_class, intent_class, verbs, objective_digest, "
             "ceiling, initial_digest, started_at FROM nervous_episodes WHERE id=?", (EPISODE,))


@pytest.mark.parametrize("change", [
    {"n": 0}, {"level": "telepathy"}, {"op": "run", "level": "structure"}, {"op": "fly"}, {"target": "x" * 65},
    {"args": "[]"}, {"args": json.dumps({"x": "y" * 2100})}, {"risk": "huge"}, {"grant_id": None},
    {"decision": "refused"}, {"decision": "refused", "grant_id": None, "refusal": "bored", "result": "not_performed"},
    {"result": "maybe"}, {"predicates": "{}"}, {"predicates": json.dumps([{"p": 1}] * 33)}, {"before_digest": D1[:16]},
    {"verdict": "yes"}, {"channel": "loud"}, {"failed": json.dumps(["a"])}, {"failed": json.dumps([-1])},
    {"prediction_error": 1.5}, {"recovery": "pray"}, {"latency_ms": -1}, {"device": "phone"}, {"at": "now"},
    {"intention": json.dumps({"i": 0, "verb": "fly", "object": "a", "params": []})},
    {"intention": json.dumps({"i": 12, "verb": "edit", "object": "a", "params": []})},
    {"intention": json.dumps({"i": 0, "verb": "edit", "object": "a" * 201, "params": []})},
    {"intention": json.dumps({"i": 0, "verb": "edit", "object": "a", "params": [1]})},
    {"intention": json.dumps({"i": 0, "verb": "edit", "object": "a"})},
    {"decision": "refused", "grant_id": None, "refusal": "no_grant", "result": "performing"},
])
def test_a_step_outside_its_checks_is_refused(db, change):
    _episode(db)
    _refused(db, *step_row(**change))


def test_a_performing_step_is_resolved_once_and_then_never_changes(db):
    """D3: the row is written with result `performing` before the operation runs, then resolved once."""
    _episode(db)
    _write(db, *step_row(result="performing", after_digest=None, verdict="unknown", channel="none"))
    _write(db, *step_row(2, decision="refused", grant_id=None, refusal="out_of_scope", result="not_performed",
                         after_digest=None, verdict="unknown", channel="none"))
    _refused(db, "UPDATE nervous_steps SET args='{\"x\":1}' WHERE n=1")                  # fixed columns
    _refused(db, "UPDATE nervous_steps SET result='performing' WHERE n=2")               # no move back
    _write(db, "UPDATE nervous_steps SET result='performed', after_digest=?, verdict='pass', channel='same_channel', "
           "latency_ms=12 WHERE n=1", (D2,))
    for sql in ("UPDATE nervous_steps SET verdict='fail' WHERE n=1",
                "UPDATE nervous_steps SET result='error' WHERE n=1", "UPDATE nervous_steps SET tokens=5 WHERE n=2"):
        _refused(db, sql)
    _refused(db, *step_row())                                                           # never written twice


def test_a_percept_summary_goes_when_its_last_reference_goes(db):
    """E2: no sweep; the trigger removes a summary when no step, episode or reference names it any more."""
    _episode(db)
    _write(db, *episode_row("ne_" + "d" * 32, task_id="99999999-2222-3333-4444-555555555555", initial_digest=D3))
    for d in (D1, D2, D3):
        _write(db, *percept_row(d))
    _write(db, *step_row(1, before_digest=D1, after_digest=D2))
    _write(db, "INSERT INTO nervous_refs(owner_kind, owner_id, kind, ref) VALUES('episode', ?, 'percept', ?)",
           ("ne_" + "d" * 32, D2))
    _refused(db, "UPDATE nervous_percepts SET summary='{\"a\":1}' WHERE digest=?", (D1,))
    _write(db, "UPDATE nervous_percepts SET used_at=? WHERE digest=?", (T0 + 9, D1))
    _write(db, "DELETE FROM nervous_episodes WHERE id=?", (EPISODE,))                  # its step goes with it
    assert db.execute("SELECT count(*) FROM nervous_steps").fetchone()[0] == 0
    held = {d for (d,) in db.execute("SELECT digest FROM nervous_percepts")}
    assert held == {D2, D3}                                     # D1 was named only by the episode and its step
    _write(db, "DELETE FROM nervous_refs WHERE ref=?", (D2,))
    assert {d for (d,) in db.execute("SELECT digest FROM nervous_percepts")} == {D3}
    _write(db, "DELETE FROM nervous_episodes")
    assert db.execute("SELECT count(*) FROM nervous_percepts").fetchone()[0] == 0


@pytest.mark.parametrize("change", [
    {"env_class": "**"}, {"environment": "x"}, {"verb": "fly"}, {"level": "x"}, {"device": "phone"}, {"s": -1},
    {"f": "a"}, {"n": 1.5}, {"latency_ms": -2}, {"tokens": -1}, {"updated_at": "t"},
])
def test_routes_hold_numbers_and_fixed_words_only(db, change):
    """nervous_routes (forget rule `numbers`): class digests, fixed words and numbers; the environment is part of the
    key, so the aggregate '*' of two environment kinds are two rows."""
    row = {"env_class": "*", "environment": "files", "verb": "edit", "level": "cli", "device": "home", "s": 1.5,
           "f": 0, "n": 2, "latency_ms": 10.0, "tokens": 0, "updated_at": T0}
    _write(db, *_row("nervous_routes", **row))
    _write(db, *_row("nervous_routes", **(row | {"environment": "terminal"})))
    _write(db, *_row("nervous_routes", **(row | {"env_class": CLASS})))
    _refused(db, *_row("nervous_routes", **row))
    _refused(db, *_row("nervous_routes", **(row | {"verb": "create"} | change)))
    _write(db, "UPDATE nervous_routes SET s=2.5, n=3, updated_at=? WHERE env_class='*' AND environment='files'",
           (T0 + 1,))
    _refused(db, "UPDATE nervous_routes SET verb='create' WHERE environment='files' AND env_class='*'")


def test_the_trigger_names_are_the_helpers(db):
    """B2: `{table}_fixed`, `{table}_written_once`, `{table}_moves`, `{table}_never_replaced` / `_never_renamed`."""
    names = {n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND (tbl_name IN "
                                      "('nervous_episodes','nervous_steps','nervous_percepts','nervous_routes') "
                                      "OR name LIKE 'nervous_%_release_percepts' OR name = "
                                      "'nervous_episodes_follow_task') AND name <> 'nervous_skills_lose_source' "
                                      "AND name NOT LIKE 'foresight_%' "
                                      "AND name <> 'growth_refs_follow_nervous_episodes'")}
    assert names == {               # (42's: tests/growth/test_growth_forget; 31's trigger on episodes: test_nervous_schema_31; 38's: tests/foresight)
        "nervous_episodes_bounded_json", "nervous_episodes_verbs_bounded", "nervous_episodes_fixed",
        "nervous_episodes_written_once", "nervous_episodes_never_replaced", "nervous_episodes_never_renamed",
        "nervous_episodes_cascade", "nervous_episodes_follow_task",
        "nervous_steps_bounded_json", "nervous_steps_fixed", "nervous_steps_moves", "nervous_steps_resolved_once",
        "nervous_steps_after_bounded", "nervous_steps_never_replaced", "nervous_steps_never_renamed",
        "nervous_steps_release_percepts", "nervous_steps_release_after",
        "nervous_percepts_fixed", "nervous_percepts_never_replaced", "nervous_percepts_never_renamed",
        "nervous_refs_release_percepts",
        "nervous_routes_never_replaced", "nervous_routes_never_renamed"}
