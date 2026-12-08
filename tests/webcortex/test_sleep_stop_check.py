"""A research task a sleep cycle submitted stops at its next stop check once its cycle's window is over; a task no
cycle submitted is not touched (sleep spec section 5, "Outside the window"; package S1-B2). The stop reads as a cancel:
the task ends 'cancelled', consolidates nothing and so writes no feedback, which is all curiosity's futility and
learning progress read (sleep spec 16.6: a stopped task is not counted as futile)."""
import json

import pytest

from neuroscifi.instance import store
from neuroscifi.webcortex import orchestrator, state
from test_orchestrator import QUESTION, T0, build, one_page_at_a_time, open_individual, serve, HookFetcher

CYCLE = "slc_" + "5" * 32
WINDOW_END = T0 + 100.0         # within the task's 120 s time budget


@pytest.fixture
def individual(tmp_path):
    yield from open_individual(tmp_path)


@pytest.fixture
def site(web):
    return serve(web)


def _cycle(db):
    with store.write(db):
        db.execute("INSERT INTO sleep_cycles(id,opened_at,window_start,window_end,trigger,state,intensity,budget) "
                   "VALUES(?,?,?,?,'manual','running','standard',?)",
                   (CYCLE, T0 - 600, T0 - 600, WINDOW_END, json.dumps({"duration_minutes": 90})))


def _link(db, task_id):
    with store.write(db):
        db.execute("INSERT INTO sleep_agenda(id,kind,ref,subject_digest,status,created_cycle,last_cycle,task_id,"
                   "created_at,updated_at) VALUES(?,'question','knowledge:1','0123456789abcdef','submitted',?,?,?,?,?)",
                   ("sla_" + "5" * 32, CYCLE, CYCLE, task_id, T0, T0))


def _run(db, path, site, *, linked):
    one_page_at_a_time(db)
    _cycle(db)
    task = orchestrator.submit(db, QUESTION, T0, mode="fact_verification", origin="curiosity")["id"]
    if linked:
        _link(db, task)
    clock = [T0]

    def on(n):
        if n == 1:
            clock[0] = WINDOW_END                                   # the window ends after the first page
    services = build(db, path, site, clock=lambda: clock[0])
    services.fetcher = HookFetcher(services.fetcher, on)
    try:
        return task, orchestrator.run(db, task, services), services.fetcher.pages
    finally:
        services.close()


def test_window_end_stops_a_linked_task_at_its_next_stop_check(individual, site):
    db, path = individual
    task, done, pages = _run(db, path, site, linked=True)
    assert done["status"] == "cancelled" and pages == 1
    stops = [e["detail"] for e in state.events(db, task) if e["detail"].get("stopped") == "sleep"]
    assert stops == [{"stopped": "sleep", "reason": "sleep_window_over"}]
    assert "consolidation" not in done["result"]
    assert db.execute("SELECT count(*) FROM web_feedback").fetchone()[0] == 0          # 16.6: nothing to count
    assert db.execute("SELECT count(*) FROM web_knowledge").fetchone()[0] == 0


def test_window_end_leaves_a_task_no_cycle_submitted_alone(individual, site):
    db, path = individual
    task, done, pages = _run(db, path, site, linked=False)
    assert done["status"] == "completed" and pages > 1
    assert not [e for e in state.events(db, task) if e["detail"].get("stopped") == "sleep"]
