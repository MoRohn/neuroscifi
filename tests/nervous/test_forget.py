"""What a forget does to the nervous record of schema 29 (forget rules of `nervous_refs`, `nervous_usage`,
`nervous_grants`): the references naming a forgotten research task go, every orphan reference goes, live and in a
restored copy, and nothing else of the record moves. (In schema 29 no table owns a reference yet, so every reference
is an orphan; the forget path calls `record.invalidate_for_forget` from wave W2 on, lane N6.)"""
import pytest

from neuroscifi.instance import checkpoints, store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.nervous import record

from nervous_testkit import T0, grant, individual

TASK, OTHER = "11111111-2222-3333-4444-555555555555", "99999999-2222-3333-4444-555555555555"
EPISODE = "ne_" + "a" * 32


def _refs(db):
    return sorted(db.execute("SELECT owner_kind, owner_id, kind, ref FROM nervous_refs"))


def _write_refs(db):
    with store.write(db):
        db.executemany("INSERT INTO nervous_refs(owner_kind, owner_id, kind, ref) VALUES(?, ?, ?, ?)",
                       [("episode", EPISODE, "task", TASK), ("episode", EPISODE, "task", OTHER),
                        ("skill", "nk_" + "b" * 32, "event", "12")])


def test_a_forgotten_task_takes_the_references_naming_it(tmp_path):
    db, _ = individual(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    g = grant(db, environment="files", scope_value=str(work), risk_max="observe")
    record.charge(db, g, record.day_of(T0), operations=3)
    _write_refs(db)
    out = record.invalidate_for_forget(db, T0, tasks=[TASK])
    assert out == {"refs": 3} and _refs(db) == []                          # the named one, and the orphans
    assert record.usage(db, g, record.day_of(T0))["operations"] == 3           # usage is numbers: it stays
    assert len(record.held(db)["nervous_grants"]["rows"]) == 1                 # grants are the owner's settings
    with pytest.raises(ValidationError):
        record.invalidate_for_forget(db, T0, tasks=["not-a-task"])
    with store.write(db):                                                      # joins the forget's transaction
        _ = record.invalidate_for_forget(db, T0, tasks=[OTHER])
        assert db.in_transaction
    db.close()


def test_a_restored_copy_holds_no_orphan_reference(tmp_path):
    db, where = individual(tmp_path)
    _write_refs(db)
    row = checkpoints.create(db, where, checkpoints.default_dir(where), T0 + 1)
    record.invalidate_for_forget(db, T0 + 2, tasks=[TASK])
    copy_path = tmp_path / "copy.sqlite"
    counts = checkpoints.restore(db, row["id"], copy_path, T0 + 3)
    assert counts["nervous_carried"] == {"nervous_refs": 3}
    copy = store.connect(copy_path)
    try:
        assert _refs(copy) == []
    finally:
        copy.close()
        db.close()


# ---- migration 30: an action task's episodes, steps and percept summaries (lane N6, SPEC 4.7, AMENDMENTS E2) --------

def _action_task(db, task_id, episode, digests):
    """An action task with one episode of two steps naming `digests` (first, middle, last) and their summaries."""
    from test_nervous_schema_30 import episode_row, percept_row, step_row, task_row
    first, middle, last = digests
    with store.write(db):
        db.execute(*task_row(task_id))
        for d in dict.fromkeys(digests):
            if not db.execute("SELECT 1 FROM nervous_percepts WHERE digest=?", (d,)).fetchone():
                db.execute(*percept_row(d))
        db.execute(*episode_row(episode, task_id, initial_digest=first))
        for n, (before, after) in enumerate(((first, middle), (middle, last)), 1):
            db.execute(*step_row(n, episode, before_digest=before, after_digest=after, grant_id=None,
                                 decision="refused", refusal="out_of_scope", result="not_performed"))
        db.execute("INSERT INTO nervous_refs(owner_kind, owner_id, kind, ref) VALUES('episode', ?, 'task', ?)",
                   (episode, task_id))


def _held(db):
    return {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            for t in ("nervous_episodes", "nervous_steps", "nervous_percepts", "nervous_refs")}


def test_forgetting_an_action_task_removes_its_episode_steps_and_orphan_percepts(tmp_path):
    from neuroscifi.instance import governance
    db, _ = individual(tmp_path)
    try:
        b = "2" * 64
        _action_task(db, TASK, EPISODE, ("1" * 64, b, "3" * 64))
        _action_task(db, OTHER, "ne_" + "b" * 32, (b, "4" * 64, "5" * 64))      # shares summary b
        assert _held(db) == {"nervous_episodes": 2, "nervous_steps": 4, "nervous_percepts": 5, "nervous_refs": 2}
        assert governance.forget_research(db, TASK, T0 + 10)["status"] != "absent"
        assert _held(db) == {"nervous_episodes": 1, "nervous_steps": 2, "nervous_percepts": 3, "nervous_refs": 1}
        assert {d for (d,) in db.execute("SELECT digest FROM nervous_percepts")} == {b, "4" * 64, "5" * 64}
        assert db.execute("SELECT 1 FROM nervous_episodes WHERE task_id=?", (TASK,)).fetchone() is None
    finally:
        db.close()


def test_a_restored_archive_replays_the_same(tmp_path):
    from neuroscifi.instance import governance
    db, where = individual(tmp_path)
    try:
        _action_task(db, TASK, EPISODE, ("1" * 64, "2" * 64, "3" * 64))
        _action_task(db, OTHER, "ne_" + "b" * 32, ("2" * 64, "4" * 64, "5" * 64))
        row = checkpoints.create(db, where, checkpoints.default_dir(where), T0 + 1)
        governance.forget_research(db, TASK, T0 + 2)
        copy_path = tmp_path / "copy.sqlite"
        checkpoints.restore(db, row["id"], copy_path, T0 + 3)
        copy = store.connect(copy_path)
        try:
            assert _held(copy) == _held(db) == {"nervous_episodes": 1, "nervous_steps": 2, "nervous_percepts": 3,
                                                "nervous_refs": 1}
            assert copy.execute("SELECT 1 FROM web_tasks WHERE id=?", (TASK,)).fetchone() is None
            assert sorted(copy.execute("SELECT digest FROM nervous_percepts")) == \
                sorted(db.execute("SELECT digest FROM nervous_percepts"))
        finally:
            copy.close()
    finally:
        db.close()


# ---- migration 31: a skill drawn from a forgotten episode (lane N9, SPEC 4.4, 4.7) ------------------------------------

def _skill_from(db, skill, episode, lineage, state="active", reason="owner"):
    from test_nervous_schema_31 import skill_row, trial_row
    with store.write(db):
        db.execute(*skill_row(skill, lineage=lineage, state=state, reason=reason))
        db.execute("INSERT INTO nervous_refs(owner_kind, owner_id, kind, ref) VALUES('skill', ?, 'episode', ?)",
                   (skill, episode))
        db.execute(*trial_row("nt_" + skill[3:], skill, subject=episode))


def _skills(db):
    return sorted(db.execute("SELECT id, state, reason, body IS NULL, (SELECT count(*) FROM nervous_trials t "
                             "WHERE t.skill_id = s.id) FROM nervous_skills s"))


def test_forgetting_a_source_scrubs_the_skill_body(tmp_path):
    """The forget of an action task deletes its episode; every skill drawn from it loses its body and is retired with
    reason source_forgotten, its trials go; a skill drawn from another task stays. Live, and in a copy restored from
    an archive taken before the forget."""
    from neuroscifi.instance import governance
    db, where = individual(tmp_path)
    try:
        other_episode = "ne_" + "b" * 32
        _action_task(db, TASK, EPISODE, ("1" * 64, "2" * 64, "3" * 64))
        _action_task(db, OTHER, other_episode, ("4" * 64, "5" * 64, "6" * 64))
        sourced, kept = "nk_" + "1" * 32, "nk_" + "2" * 32
        _skill_from(db, sourced, EPISODE, "1" * 16)
        _skill_from(db, kept, other_episode, "2" * 16, state="proposed", reason="induced")
        row = checkpoints.create(db, where, checkpoints.default_dir(where), T0 + 1)
        governance.forget_research(db, TASK, T0 + 2)
        expected = [(sourced, "retired", "source_forgotten", 1, 0), (kept, "proposed", "induced", 0, 1)]
        assert _skills(db) == expected
        assert db.execute("SELECT count(*) FROM nervous_refs WHERE owner_kind='skill'").fetchone()[0] == 1
        copy_path = tmp_path / "copy.sqlite"
        checkpoints.restore(db, row["id"], copy_path, T0 + 3)
        copy = store.connect(copy_path)
        try:
            assert _skills(copy) == expected
            assert copy.execute("SELECT body FROM nervous_skills WHERE id=?", (sourced,)).fetchone() == (None,)
        finally:
            copy.close()
    finally:
        db.close()
