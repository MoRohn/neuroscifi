"""The forget-rule registry on the web side (instance/forget_rules.py; the rest: tests/instance/test_forget_rules.py):
kinds cascade, scrub and orphan leave nothing of a forgotten research task, live and in a restored copy."""
from contextlib import closing
import sqlite3

import pytest

from neuroscifi.instance import checkpoints, forget_rules, governance, store
from neuroscifi.webcortex import predictions, scheduler, state
from test_consolidate import DAY, T0, consolidated, open_db, two_sources

SECRET = "What is the latest numpy release version for quokkazz-rules?"


@pytest.fixture
def db(tmp_path):
    yield from open_db(tmp_path)


def holding(db, *needles):
    """Tables with a value (not a blob) holding any of the needles."""
    found = set()
    for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        for row in db.execute(f"SELECT * FROM {table}"):
            if any(not isinstance(v, bytes) and n in str(v) for v in row for n in needles):
                found.add(table)
                break
    return found


def test_a_forgotten_task_is_in_no_removing_table_live_or_restored(db, tmp_path):
    """The task's objective and events, its claims and sources, the knowledge resting on them with its question,
    prediction and entities: after forget_research no table of a removing kind holds the objective, the statement's
    entity or the task's id (the deletion log, an audit table, names the id), nor does the restore of an archive
    taken before the forget."""
    tid, out = consolidated(db, [two_sources()], objective=SECRET)
    predictions.record(db, out["provisional"][0], "still holds at next refresh", T0 + DAY, T0)
    with store.write(db):
        state.log_event(db, tid, "query", {"text": SECRET}, T0)
    needles = ("quokkazz", "NumPy", tid)
    removing = {t for t, rule in forget_rules.INDIVIDUAL.items() if rule.kind in forget_rules.REMOVING}
    before = holding(db, *needles)
    assert {forget_rules.INDIVIDUAL[t].kind for t in before} >= set(forget_rules.REMOVING)
    path = tmp_path / "individual.sqlite"
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 1)

    assert governance.forget_research(db, tid, T0 + 2)["status"] == "forgotten"
    assert holding(db, *needles) & removing == set()
    assert holding(db, tid) == {"deletion_log"}

    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 3)
    with closing(sqlite3.connect(tmp_path / "restored.sqlite")) as copy:
        assert holding(copy, *needles) & removing == set()


def test_a_monitor_keeps_its_topic_and_loses_a_forgotten_source_and_task(db, tmp_path):
    """Kind scrub, web_monitors: the owner's standing monitor stays; a forget of a source prunes the baseline records
    naming it and a forget of the task clears the monitor's last task, live and in the restore of an archive taken
    before each. (Both replayed by one restore, in either order of the live forgets:
    test_forget_reach.py::test_a_restored_or_rewritten_copy_equals_the_live_file_whatever_the_order_of_the_forgets.)"""
    path = tmp_path / "individual.sqlite"
    tid, _ = consolidated(db, [two_sources()])
    monitor = scheduler.monitor_add(db, "numpy releases", T0, interval=7200, authorized_by="owner",
                                    baseline={"seen": [{"url": "http://a.example/numpy"}, {"url": "http://c.example/"}]})
    with store.write(db):
        db.execute("UPDATE web_monitors SET last_task_id=? WHERE id=?", (tid, monitor["id"]))

    def monitor_of(held):
        return held.execute("SELECT topic, baseline, last_task_id FROM web_monitors").fetchone()

    before_source = checkpoints.create(db, path, tmp_path / "cps", T0 + 1)
    assert governance.forget_source(db, "a.example", T0 + 2)["status"] == "forgotten"
    checkpoints.restore(db, before_source["id"], tmp_path / "source.sqlite", T0 + 3)
    before_task = checkpoints.create(db, path, tmp_path / "cps", T0 + 4)
    assert governance.forget_research(db, tid, T0 + 5)["status"] == "forgotten"
    checkpoints.restore(db, before_task["id"], tmp_path / "task.sqlite", T0 + 6)

    topic, baseline, last = monitor_of(db)
    assert topic == "numpy releases" and last is None
    assert "a.example" not in baseline and "c.example" in baseline
    with closing(sqlite3.connect(tmp_path / "source.sqlite")) as copy:
        assert monitor_of(copy) == (topic, baseline, tid)
    with closing(sqlite3.connect(tmp_path / "task.sqlite")) as copy:
        assert monitor_of(copy) == (topic, baseline, None)
