"""V1 (lane k3): a restore keeps the larger id counter of web_knowledge and web_hypotheses. An id is never given again
after a forget (K6), even when the restored archive was taken before that id was issued: the copy's sqlite_sequence
must not be lower than the highest id the live file ever issued for those tables."""
import sqlite3

from neuroscifi.instance import checkpoints, governance, store
from neuroscifi.webcortex import evolution, knowledge

T0 = 1_800_000_000.0


def _sequence(conn, table):
    row = conn.execute("SELECT seq FROM sqlite_sequence WHERE name=?", (table,)).fetchone()
    return row[0] if row else 0


def _research_task(db, task_id, now):
    with store.write(db):
        db.execute("INSERT INTO web_tasks(id,objective,mode,status,origin,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                   (task_id, "What is the latest Plover release?", "quick_lookup", "completed", "cli", now, now))


def _hypothesis(db, n, task_id=None):
    with store.write(db):
        hid, _ = evolution.open_hypothesis(db, key=f"plover hypothesis {n}", statement=f"Plover {n}.0 exists.",
                                           origin="insufficient", verification={"confidence": 0.4}, claims=[],
                                           values=[f"v{n}.0"], polarity=1, now=T0 + n, task_id=task_id)
    return hid


def test_a_restore_of_an_older_checkpoint_never_gives_a_forgotten_newer_id_again(instance, tmp_path):
    db, path = instance
    old_fact = knowledge.assert_fact(db, "The Kestrel bridge is 412 metres long.", T0)["id"]
    old_hyp = _hypothesis(db, 1)
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 1)          # taken before the newer ids existed
    newer_fact = knowledge.assert_fact(db, "The Osprey tower is 96 metres tall.", T0 + 2)["id"]
    _research_task(db, "t-plover", T0 + 3)
    newer_hyp = _hypothesis(db, 2, "t-plover")
    assert newer_fact > old_fact and newer_hyp > old_hyp
    knowledge.forget(db, newer_fact, T0 + 4)
    governance.forget_research(db, "t-plover", T0 + 4)
    checkpoints.restore(db, cp["id"], tmp_path / "restored.sqlite", T0 + 5)
    with sqlite3.connect(tmp_path / "restored.sqlite") as copy:
        assert _sequence(copy, "web_knowledge") >= newer_fact
        assert _sequence(copy, "web_hypotheses") >= newer_hyp
    restored = store.open_existing(tmp_path / "restored.sqlite")
    try:
        assert knowledge.assert_fact(restored, "The Heron dam is 30 metres high.", T0 + 6)["id"] > newer_fact
        assert _hypothesis(restored, 3) > newer_hyp
    finally:
        restored.close()


def test_a_restore_keeps_the_copy_s_own_counter_when_it_is_the_larger_and_touches_no_other(instance, tmp_path):
    """Control: with nothing issued after the checkpoint, the copy's counters stay exactly the archive's, and the
    counter of another table (the evidence journal's) is the archive's as well."""
    db, path = instance
    fact = knowledge.assert_fact(db, "The Kestrel bridge is 412 metres long.", T0)["id"]
    hyp = _hypothesis(db, 1)
    with sqlite3.connect(path) as live:
        evidence_before = _sequence(live, "evidence")
    cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 1)
    checkpoints.restore(db, cp["id"], tmp_path / "restored.sqlite", T0 + 2)
    with sqlite3.connect(tmp_path / "restored.sqlite") as copy:
        assert _sequence(copy, "web_knowledge") == fact
        assert _sequence(copy, "web_hypotheses") == hyp
        assert _sequence(copy, "evidence") == evidence_before
