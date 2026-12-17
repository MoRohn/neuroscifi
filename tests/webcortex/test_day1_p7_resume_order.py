"""Day 1 package 7 (DAY1-R01, OPS-20): "Pick up where we stopped" names the interrupted work, not old failures; a
failure ages out; once the interrupted work has finished, it is still the one named."""
import pytest

from neuroscifi.instance import store
from neuroscifi.webcortex import orchestrator, resume, state
from test_orchestrator import T0, open_individual


@pytest.fixture
def individual(tmp_path):
    yield from open_individual(tmp_path)


def task(db, tid, objective, status, at):
    with store.write(db):
        db.execute("INSERT INTO web_tasks(id,objective,mode,status,origin,created_at,updated_at) "
                   "VALUES(?,?,'quick_lookup',?,'console',?,?)", (tid, objective, status, at, at))


def pick(db, at):
    return orchestrator.submit(db, "Pick up where we stopped", at, surface="console", origin="console", resume=True)


def test_interrupted_work_comes_before_failures(individual):
    db, _ = individual
    for i in range(5):
        task(db, f"f{i}", f"Rename the photos in Brimfold {i}", "failed", T0 + i)
    task(db, "w", "What is the tallest tree in Quellmark?", "reading", T0 + 10)        # stopped in mid-work
    out = pick(db, T0 + 20)
    assert out["kind"] == "resume" and out["task_id"] == "w"


def test_a_failure_ages_out_and_a_recent_one_stays(individual):
    db, _ = individual
    task(db, "old", "Count the lines in Velmora.txt", "failed", T0)
    task(db, "done", "When does the Tarrow ferry leave?", "completed", T0 + 1)
    assert resume.choose(db, now=T0 + 60)["task_id"] == "old"                          # a recent failure is open work
    assert resume.choose(db, now=T0 + (resume.LEFT_DAYS + 1) * 86400)["task_id"] == "done"


def test_finished_interrupted_work_is_named_before_the_surfaces_older_subject(individual):
    db, _ = individual
    task(db, "a", "What is the population of Ostrel?", "completed", T0)
    assert pick(db, T0 + 1)["task_id"] == "a"                     # the console's subject is now "a"
    task(db, "b", "Who designed the Harwick bridge?", "completed", T0 + 5)
    with store.write(db):
        state.log_event(db, "b", "resumed", {"requeued": True}, T0 + 3)
    assert pick(db, T0 + 10)["task_id"] == "b"
