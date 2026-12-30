"""What the owner undid stays undone through a restore (instance/learning_gate.py held and carry). An undo is permanent
by design: the gate has no way to lift an undone or refused mark, so a restored copy holds the union of the archive's
marks and the live file's; the anchors are the live file's, field by field. Learnings are made as routing and
regulation write them; every archive and restore is a real one. Scratch individuals only."""
from contextlib import contextmanager
from dataclasses import replace
import json

import pytest

from neuroscifi.instance import checkpoints, learning_gate as gate, store
from neuroscifi.nervous import config, record

T0 = 1_800_000_000.0
FIELD = "exploration_share"


@pytest.fixture
def live(instance):
    """An individual past the gate's one-time step that learned which way works in two places and tuned one setting."""
    db, path = instance
    gate.ensure(db, T0)
    with store.write(db):
        for environment in ("files", "terminal"):
            db.execute("INSERT INTO nervous_routes(env_class, environment, verb, level, device, s, f, n, latency_ms, "
                       "tokens, updated_at) VALUES('0000000000000001', ?, 'create', 'cli', 'home', 1, 0, 9, 40, 0, ?)",
                       (environment, T0))
        policy = record.add_policy(db, field=FIELD, before=0.10, after=0.12, signal={"count": 25},
                                   guard="routing_regret", measured_before=0.0, window_days=14, by="regulation", now=T0)
        config.write_regulated(db, FIELD, 0.12, T0, policy_id=policy)
    assert _listed(db) == {policy, "routing:files", "routing:terminal"}
    return db, path, policy


def _listed(db):
    return {item["id"] for item in gate.listing(db)["items"]}


def _again(db):
    """The gate's answer to the same tuning change made again."""
    return gate.tier(db, gate.tuning_change(db, FIELD, 0.10, 0.12))


def _archive(db, path, tmp_path):
    return checkpoints.create(db, path, tmp_path / "cps", T0 + 1)["id"]


@contextmanager
def _restored(db, checkpoint_id, tmp_path, **kw):
    dest = tmp_path / "restored.sqlite"
    counts = checkpoints.restore(db, checkpoint_id, dest, T0 + 100, **kw)
    copy = store.open_existing(dest)
    try:
        yield copy, counts
    finally:
        copy.close()


def _write(db, key, text):
    with store.write(db):
        db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (key, text))


def test_a_learning_undone_after_the_archive_stays_undone_in_the_restored_copy(live, tmp_path):
    db, path, _ = live
    archived = _archive(db, path, tmp_path)
    gate.undo(db, "routing:files", T0 + 2)
    with _restored(db, archived, tmp_path) as (copy, counts):
        assert gate.applies(copy, "routing", "files") is False
        assert "routing:files" not in _listed(copy)
        assert gate.applies(copy, "routing", "terminal") is True        # nothing the owner did not undo is undone
        assert counts["learning_gate_carried"] == {"undone": 1}


def test_a_change_refused_after_the_archive_is_never_made_again_in_the_restored_copy(live, tmp_path):
    db, path, policy = live
    archived = _archive(db, path, tmp_path)
    assert _again(db).tier == "automatic"
    gate.undo(db, policy, T0 + 2)
    with _restored(db, archived, tmp_path) as (copy, _):
        assert _again(copy) == gate.Decision("never", "undone")
        assert policy not in _listed(copy)
        assert policy in gate._meta(copy, gate.UNDONE, {})["tuning"]
        assert config.load(copy).config.exploration_share == 0.10


def test_an_anchor_the_owner_set_after_the_archive_is_the_copys(live, tmp_path):
    db, path, _ = live
    archived = _archive(db, path, tmp_path)
    with store.write(db):
        config.write_row(db, replace(config.load(db).config, **{FIELD: 0.20}), T0 + 2, by="owner_cli")
    assert gate.anchors(db)[FIELD] == 0.20
    with _restored(db, archived, tmp_path) as (copy, counts):
        assert gate.anchors(copy) == gate.anchors(db)
        assert counts["learning_gate_carried"] == {"anchors": 1}


def test_a_restore_invents_no_undo(live, tmp_path):
    db, path, policy = live
    archived = _archive(db, path, tmp_path)
    with _restored(db, archived, tmp_path) as (copy, counts):
        assert _listed(copy) == {policy, "routing:files", "routing:terminal"}
        assert _again(copy).tier == "automatic"
        assert gate.held(copy) == gate.held(db)
        assert "learning_gate_carried" not in counts


def test_the_marks_of_the_archive_and_of_the_live_file_are_joined(live, tmp_path):
    """An undo is permanent by design (nothing in the gate lifts one), so a mark only the archive holds, here because
    the live file lost its rows, stays beside the marks made since."""
    db, path, policy = live
    gate.undo(db, "routing:files", T0)
    gate.undo(db, policy, T0)
    archived = _archive(db, path, tmp_path)
    with store.write(db):
        db.execute("DELETE FROM meta WHERE key IN (?,?)", (gate.UNDONE, gate.REFUSED))
        gate.refuse(db, "skill.other")
    gate.undo(db, "routing:terminal", T0 + 2)
    with _restored(db, archived, tmp_path) as (copy, _):
        assert gate._meta(copy, gate.UNDONE, {}) == {"routing": ["files", "terminal"], "tuning": [policy]}
        assert gate._meta(copy, gate.REFUSED, []) == [[f"tuning.{FIELD}", 1], ["skill.other", 0]]


@pytest.mark.parametrize("damaged", ["{not json", "[]", "7", "null", "[" * 100_000])
def test_a_live_row_that_cannot_be_read_never_takes_an_undo_out_of_the_copy(live, tmp_path, damaged):
    db, path, _ = live
    gate.undo(db, "routing:files", T0)
    archived = _archive(db, path, tmp_path)
    _write(db, gate.UNDONE, damaged)
    with _restored(db, archived, tmp_path) as (copy, counts):
        assert gate.applies(copy, "routing", "files") is False
        assert any("what you undid" in w for w in counts["settings_warnings"])


def test_what_can_be_read_of_a_damaged_live_row_is_carried(live, tmp_path):
    db, path, _ = live
    archived = _archive(db, path, tmp_path)
    _write(db, gate.UNDONE, json.dumps({"routing": ["files", 3], "tuning": 5}))
    _write(db, gate.REFUSED, json.dumps([[f"tuning.{FIELD}", 1], "x", [2, 1]]))
    _write(db, gate.ANCHORS, json.dumps({FIELD: "much", "skill_k": 4}))
    with _restored(db, archived, tmp_path) as (copy, counts):
        assert gate._meta(copy, gate.UNDONE, {}) == {"routing": ["files"]}
        assert gate._meta(copy, gate.REFUSED, []) == [[f"tuning.{FIELD}", 1]]
        anchors = gate.anchors(copy)
        assert (anchors[FIELD], anchors["skill_k"]) == (0.10, 4)       # the archive's where the live one is damaged
        assert len(counts["settings_warnings"]) == 3


def test_an_archive_from_before_the_gate_gets_the_marks_and_still_runs_its_own_one_time_step(live, tmp_path):
    """learning_gate.v2 says the one-time step ran on THIS file's habits and changes: it stays the archive's."""
    db, path, _ = live
    rows = db.execute("SELECT key, value FROM meta WHERE key LIKE 'learning_gate.%'").fetchall()
    with store.write(db):
        db.execute("DELETE FROM meta WHERE key LIKE 'learning_gate.%'")
    archived = _archive(db, path, tmp_path)
    for key, value in rows:
        _write(db, key, value)
    gate.undo(db, "routing:files", T0 + 2)
    with _restored(db, archived, tmp_path) as (copy, _):
        assert gate._meta(copy, gate.MIGRATED, None) is None
        gate.ensure(copy, T0 + 101)
        assert gate._meta(copy, gate.MIGRATED, None) is not None
        assert gate.applies(copy, "routing", "files") is False and gate.anchors(copy) == gate.anchors(db)


def test_a_restore_without_the_replay_has_the_archives_marks_only(live, tmp_path):
    """apply_tombstones=False reads nothing of the live file: the copy is the archive as it was, forgotten rows and
    learnings undone since included."""
    db, path, _ = live
    gate.undo(db, "routing:files", T0)
    archived = _archive(db, path, tmp_path)
    before = gate.held(db)
    gate.undo(db, "routing:terminal", T0 + 2)
    with _restored(db, archived, tmp_path, apply_tombstones=False) as (copy, counts):
        assert gate.held(copy) == before
        assert "learning_gate_carried" not in counts
