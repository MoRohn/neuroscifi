"""Schema 31, NERVOUS wave W3 (SPEC 4.4 with AMENDMENTS B1-B3, B6, F3): the migration is a named constant after 30's,
a populated file at 30 takes one safety copy and keeps every row, the SQL words mirror nervous/vocab.py, and what the
database itself refuses in the three new tables: a skill moves only along vocab.SKILL_TRANSITIONS with its reason, one
active version per lineage, a body only ever cleared and only by a forget; a trial is figures, append-only, and goes
with its skill; a policy is figures and moves once."""
from contextlib import closing
import json
import re
import sqlite3

import pytest

from neuroscifi.instance import checkpoints, schema, store
from neuroscifi.nervous import vocab

from nervous_testkit import T0, individual
from test_nervous_schema_30 import TASK, EPISODE, CLASS, episode_row, task_row

SKILL, OTHER = "nk_" + "a" * 32, "nk_" + "b" * 32
TRIAL = "nt_" + "c" * 32
POLICY = "np_" + "d" * 32
BODY = json.dumps({"schema": "nsf.nervous.skill/1", "steps": []})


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


def skill_row(skill=SKILL, **kw):
    row = {"id": skill, "lineage": CLASS, "version": 1, "state": "proposed", "reason": "induced",
           "environment": "files", "env_class": CLASS, "intent_class": CLASS, "verbs": json.dumps(["organize"]),
           "body": BODY, "body_digest": "e" * 64, "support": 3, "origin_device": "home", "created_at": T0,
           "state_at": T0, "updated_at": T0}
    row.update(kw)
    return _row("nervous_skills", **row)


def trial_row(trial=TRIAL, skill=SKILL, **kw):
    row = {"id": trial, "skill_id": skill, "kind": "replay", "subject": EPISODE, "passed": 1, "failed_step": None,
           "detail": json.dumps({"steps": 2, "verdicts": ["pass", "pass"]}), "at": T0}
    row.update(kw)
    return _row("nervous_trials", **row)


def policy_row(policy=POLICY, **kw):
    row = {"id": policy, "field": "skill_k", "before": "3", "after": "4", "signal": json.dumps({"share": 0.25}),
           "guard": "skill_live_failure_rate", "measured_before": 0.1, "window_days": 14, "state": "in_force",
           "by": "regulation", "created_at": T0}
    row.update(kw)
    return _row("nervous_policies", **row)


def _state(db, skill=SKILL):
    return db.execute("SELECT state, reason, body IS NULL FROM nervous_skills WHERE id=?", (skill,)).fetchone()


# ---- the migration ---------------------------------------------------------------------------------------------------

def test_migration_31_is_a_named_constant_after_30():
    at = schema.MIGRATIONS.index(schema._MIGRATION_NERVOUS_W3)
    assert at == schema.MIGRATIONS.index(schema._MIGRATION_NERVOUS_W2) + 1 == 30
    assert store.SAFETY_COPY_LAST >= at + 1                                    # B3: a safety copy before it
    assert schema.MIGRATIONS.count(schema._MIGRATION_NERVOUS_W3) == 1
    for table in schema.NERVOUS_W3_TABLES:
        assert f"CREATE TABLE IF NOT EXISTS {table}(" in schema._MIGRATION_NERVOUS_W3
        assert all(f"{table}(" not in m for m in schema.MIGRATIONS[:at])
    assert schema.NERVOUS_TABLES[:10] == (schema.NERVOUS_W1_TABLES + schema.NERVOUS_W2_TABLES
                                          + schema.NERVOUS_W3_TABLES)                      # (then 32's)


def test_sql_mirrors_python():
    assert schema.NERVOUS_SKILL_STATES == vocab.SKILL_STATES
    assert schema.NERVOUS_SKILL_REASONS == vocab.SKILL_REASONS
    assert schema.NERVOUS_SKILL_TRANSITIONS == vocab.SKILL_TRANSITIONS
    assert schema.NERVOUS_TRIAL_KINDS == vocab.TRIAL_KINDS
    assert schema.NERVOUS_REGULATED_FIELDS == vocab.REGULATED_FIELDS
    assert schema.NERVOUS_GUARD_METRICS == vocab.GUARD_METRICS
    assert schema.NERVOUS_POLICY_STATES == vocab.POLICY_STATES
    assert schema.NERVOUS_POLICY_BY == vocab.POLICY_BY
    assert schema.NERVOUS_POLICY_TRANSITIONS == vocab.POLICY_TRANSITIONS
    with closing(sqlite3.connect(":memory:")) as raw:
        schema.migrate(raw)
        for table, column, words in [("nervous_skills", "state", vocab.SKILL_STATES),
                                     ("nervous_skills", "reason", vocab.SKILL_REASONS),
                                     ("nervous_skills", "environment", vocab.ENVIRONMENT_KINDS),
                                     ("nervous_trials", "kind", vocab.TRIAL_KINDS),
                                     ("nervous_policies", "field", vocab.REGULATED_FIELDS),
                                     ("nervous_policies", "guard", vocab.GUARD_METRICS),
                                     ("nervous_policies", "state", vocab.POLICY_STATES),
                                     ("nervous_policies", "by", vocab.POLICY_BY)]:
            sql = " ".join(raw.execute("SELECT sql FROM sqlite_master WHERE name=?", (table,)).fetchone()[0].split())
            match = re.search(rf"\b{column} IN \(([^)]*)\)", sql)
            assert tuple(w.strip().strip("'") for w in match.group(1).split(",")) == words, (table, column)


def _rows(path):
    with closing(sqlite3.connect(path)) as raw:
        tables = [n for (n,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {t: raw.execute(f"SELECT rowid, * FROM {t} ORDER BY rowid").fetchall() for t in tables}


def test_a_populated_30_file_migrates_with_one_safety_copy_and_keeps_every_row(tmp_path, monkeypatch):
    path = tmp_path / "at30.sqlite"
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:30])
        m.setattr(schema, "SCHEMA_VERSION", 30)
        m.setattr(store, "SCHEMA_VERSION", 30)
        m.setattr(store, "SAFETY_COPY_LAST", 30)
        db = store.create(path, T0)
        _write(db, *task_row())
        _write(db, *episode_row())
        db.close()
    before = _rows(path)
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
        assert taken == [30] and len(checkpoints.listing(db)) == 1             # B3: one safety copy, at 30
    finally:
        db.close()
    after = _rows(path)
    assert set(after) - set(before) == set(schema.NERVOUS_W3_TABLES + schema.NERVOUS_W5_TABLES
                                             + schema.NERVOUS_S2B_TABLES
                                             + (schema.WEB_TASK_PREMISES_TABLES + schema.PROJECT_TABLES + schema.APPROVAL_TABLES + schema.FORESIGHT_TABLES + schema.DIALOGUE_TABLES
        + schema.GROWTH_TABLES + schema.REST_TABLES + schema.NERVOUS_GROWTH_TABLES))       # (and 32's, 33's, 34's)
    assert all(after[t] == [] for t in schema.NERVOUS_W3_TABLES)
    same = set(before) - {"checkpoints", "counters"}
    assert {t: after[t] for t in same} == {t: before[t] for t in same} and before["nervous_episodes"]
    store.open_existing(path).close()
    assert taken == [30]


def test_the_trigger_names_are_the_helpers(db):
    names = {n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND (tbl_name IN "
                                      "('nervous_skills','nervous_trials','nervous_policies') "
                                      "OR name = 'nervous_skills_lose_source') AND name <> "
                                      "'nervous_skills_device_origin_by_owner'")}   # (32's: test_nervous_schema_32)
    names -= {"growth_refs_follow_nervous_skills", "growth_method_links_follow_skill", "nervous_reviews_follow_skill",
              "nervous_reviews_follow_body"}                                        # (42's: tests/growth, _schema_42)
    assert names == {
        "nervous_skills_bounded_json", "nervous_skills_evidence_figures", "nervous_skills_moves",
        "nervous_skills_fixed", "nervous_skills_body_only_cleared", "nervous_skills_counts_never_decrease",
        "nervous_skills_never_replaced", "nervous_skills_never_renamed", "nervous_skills_cascade",
        "nervous_skills_lose_source",
        "nervous_trials_numbers_only", "nervous_trials_name_a_skill", "nervous_trials_fixed",
        "nervous_trials_never_replaced", "nervous_trials_never_renamed",
        "nervous_policies_numbers_only", "nervous_policies_moves", "nervous_policies_fixed",
        "nervous_policies_written_once", "nervous_policies_never_replaced", "nervous_policies_never_renamed"}


# ---- skills ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("change", [
    {"id": "nk_short"}, {"lineage": "xyz"}, {"version": 0}, {"version": 1.5}, {"state": "dreaming"},
    {"reason": "because"}, {"state": "active", "reason": "induced"}, {"state": "eligible", "reason": "owner"},
    {"environment": "kitchen"}, {"env_class": "0" * 15}, {"verbs": "[]"}, {"verbs": json.dumps(["fly"])},
    {"body": "[]"}, {"body": json.dumps({"x": "y" * 40000})}, {"body": None}, {"body_digest": "e" * 16},
    {"support": 0}, {"trials_passed": -1}, {"lower": 1.5}, {"ledger_id": 0}, {"origin_device": "phone"},
    {"state_at": T0 - 1}, {"evidence": json.dumps({"n": 5, "objective": "rename my notes"})},
    {"evidence": json.dumps({"Bad Key": 1})}, {"evidence": "[1]"},
])
def test_a_skill_outside_its_checks_is_refused(db, change):
    _refused(db, *skill_row(**change))


def test_a_skill_may_be_inserted_in_any_state_a_move_ends_in(db):
    """(a restore's carry inserts the live file's rows verbatim)"""
    for n, (state, reason) in enumerate(schema.NERVOUS_SKILL_HOLDS):
        body = None if reason == "source_forgotten" else BODY
        _write(db, *skill_row("nk_" + f"{n:032x}", lineage=f"{n:016x}", state=state, reason=reason, body=body))
    _refused(db, *skill_row(state="retired", reason="source_forgotten", body=BODY, lineage="f" * 16))


def test_transitions_outside_table_refused_by_sql(db):
    """Every (from, to, reason) of vocab.SKILL_TRANSITIONS is accepted by the trigger nervous_skills_moves and every
    other pair of states, or a right pair with a wrong reason, is refused."""
    holds = dict.fromkeys(schema.NERVOUS_SKILL_HOLDS)
    allowed = set(vocab.SKILL_TRANSITIONS)
    n = 0
    for a in vocab.SKILL_STATES:
        start = next((s, r) for s, r in holds if s == a)
        for b in vocab.SKILL_STATES:
            for reason in vocab.SKILL_REASONS:
                if a == b or (b, reason) not in holds:
                    continue
                n += 1
                sid = "nk_" + f"{n:032x}"
                body = None if start[1] == "source_forgotten" else BODY
                _write(db, *skill_row(sid, lineage=f"{n:016x}", state=start[0], reason=start[1], body=body))
                move = ("UPDATE nervous_skills SET state=?, reason=?" + (", body=NULL" if reason == "source_forgotten"
                                                                         else "") + " WHERE id=?")
                if (a, b, reason) in allowed:
                    _write(db, move, (b, reason, sid))
                    assert _state(db, sid)[:2] == (b, reason)
                else:
                    _refused(db, move, (b, reason, sid))
    assert n > len(allowed)
    _write(db, *skill_row())                                     # the reason never moves alone
    _refused(db, "UPDATE nervous_skills SET reason='owner' WHERE id=?", (SKILL,))


def test_one_active_version_per_lineage_and_fixed_columns(db):
    _write(db, *skill_row(state="active", reason="owner"))
    _refused(db, *skill_row(OTHER, version=2, state="active", reason="owner"))
    _refused(db, *skill_row(OTHER, version=1))                             # UNIQUE(lineage, version)
    _write(db, *skill_row(OTHER, version=2, state="eligible", reason="trials_passed"))
    _refused(db, "UPDATE nervous_skills SET state='active', reason='owner' WHERE id=?", (OTHER,))
    for column, value in [("lineage", "f" * 16), ("version", 9), ("env_class", "f" * 16), ("body_digest", "f" * 64),
                          ("verbs", json.dumps(["edit"])), ("support", 9), ("origin_device", "0" * 16)]:
        _refused(db, f"UPDATE nervous_skills SET {column}=? WHERE id=?", (value, SKILL))
    _refused(db, "UPDATE nervous_skills SET body=? WHERE id=?", (json.dumps({"other": 1}), SKILL))
    _refused(db, "UPDATE nervous_skills SET body=NULL WHERE id=?", (SKILL,))
    _write(db, "UPDATE nervous_skills SET live_passed=3, live_streak_failed=1 WHERE id=?", (SKILL,))
    _write(db, "UPDATE nervous_skills SET live_streak_failed=0 WHERE id=?", (SKILL,))      # the streak resets
    _refused(db, "UPDATE nervous_skills SET live_passed=2 WHERE id=?", (SKILL,))
    _refused(db, *skill_row())                                                         # never written twice


def _sourced(db, skill, episode=EPISODE, **kw):
    _write(db, *skill_row(skill, **kw))
    _write(db, "INSERT INTO nervous_refs(owner_kind, owner_id, kind, ref) VALUES('skill', ?, 'episode', ?)",
           (skill, episode))


def test_a_forgotten_source_clears_the_body_of_every_skill_drawn_from_it(db):
    _write(db, *task_row())
    _write(db, *episode_row())
    _sourced(db, SKILL, state="active", reason="owner")
    _sourced(db, OTHER, lineage="f" * 16, state="retired", reason="owner")
    _write(db, *trial_row())
    third = "nk_" + "9" * 32
    _write(db, *skill_row(third, lineage="e" * 16))                         # drawn from another episode
    _write(db, "DELETE FROM web_tasks WHERE id=?", (TASK,))                 # the task's forget deletes its row
    assert _state(db, SKILL) == ("retired", "source_forgotten", 1)
    assert _state(db, OTHER) == ("retired", "source_forgotten", 1)          # whatever its state
    assert _state(db, third) == ("proposed", "induced", 0)
    assert db.execute("SELECT count(*) FROM nervous_trials").fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM nervous_refs WHERE owner_kind='skill'").fetchone()[0] == 0


# ---- trials ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("change", [
    {"id": "nt_x"}, {"skill_id": OTHER}, {"kind": "guess"}, {"subject": "sandbox"}, {"kind": "sandbox"},
    {"subject": "ne_short"}, {"passed": 2}, {"passed": 1, "failed_step": 2}, {"failed_step": 0, "passed": 0},
    {"detail": "[]"}, {"detail": json.dumps({"note": "the folder Notes"})}, {"detail": json.dumps({"ok": True})},
    {"detail": json.dumps({"a": {"b": {"c": {"d": 1}}}})},
])
def test_a_trial_outside_its_checks_is_refused(db, change):
    _write(db, *skill_row())
    _refused(db, *trial_row(**change))


def test_a_trial_is_figures_only_append_only_and_goes_with_its_skill(db):
    _write(db, *skill_row())
    _write(db, *trial_row())
    _write(db, *trial_row("nt_" + "e" * 32, kind="sandbox", subject="sandbox", passed=0, failed_step=2,
                          detail=json.dumps({"seconds": 1.5, "collateral": 0, "verdict": "fail"})))
    _refused(db, "UPDATE nervous_trials SET passed=0 WHERE id=?", (TRIAL,))
    _refused(db, *trial_row())
    _write(db, *_row("nervous_refs", owner_kind="skill", owner_id=SKILL, kind="episode", ref=EPISODE))
    _write(db, "DELETE FROM nervous_skills WHERE id=?", (SKILL,))
    assert db.execute("SELECT count(*) FROM nervous_trials").fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM nervous_refs").fetchone()[0] == 0


# ---- policies --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("change", [
    {"id": "np_"}, {"field": "max_steps"}, {"before": "not json"}, {"after": json.dumps("five")},
    {"signal": json.dumps({"why": "it felt right"})}, {"signal": "[]"}, {"guard": "happiness"},
    {"measured_before": "x"}, {"window_days": 0}, {"window_days": 31}, {"state": "kept"}, {"by": "model"},
    {"state": "dreaming"}, {"measured_after": 0.2},
])
def test_a_policy_outside_its_checks_is_refused(db, change):
    _refused(db, *policy_row(**change))


def test_a_policy_holds_figures_only_and_moves_once(db):
    _write(db, *policy_row())
    _write(db, *policy_row("np_" + "e" * 32, field="replay_weights", before=json.dumps({"failure": 0.5}),
                           after=json.dumps({"failure": 0.6}), state="kept", settled_at=T0 + 1, measured_after=0.2))
    _refused(db, *policy_row("np_" + "f" * 32))                       # never two in force on one field
    _refused(db, "UPDATE nervous_policies SET after='5' WHERE id=?", (POLICY,))
    _refused(db, "UPDATE nervous_policies SET state='superseded' WHERE id=?", (POLICY,))   # settled_at with it
    _write(db, "UPDATE nervous_policies SET state='reverted', measured_after=0.3, settled_at=? WHERE id=?",
           (T0 + 14 * 86400, POLICY))
    _refused(db, "UPDATE nervous_policies SET state='kept' WHERE id=?", (POLICY,))
    _refused(db, "UPDATE nervous_policies SET measured_after=0.1 WHERE id=?", (POLICY,))
    _write(db, *policy_row("np_" + "f" * 32))                         # the field is free again
