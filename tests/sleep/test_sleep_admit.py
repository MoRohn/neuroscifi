"""Sleep's admission (sleep/admit.py), its stop check for linked research tasks, and the foreground signals it reads
(sleep/foreground.py), package S1-B2."""
import json

import pytest

from neuroscifi.inference.ledger import Ledger, ledger_path
from neuroscifi.instance import store
from neuroscifi.sleep import admit, cycle, foreground
from neuroscifi.webcortex import orchestrator, state
from sleep_testkit import T0, W_END, create, link_task, noop, open_gate, sleep_on, steps

GATE = {"allowed": True, "reason": None, "why": None}


@pytest.fixture
def individual(tmp_path, monkeypatch):
    path = tmp_path / "individual.sqlite"
    db = create(path)
    state.set_config(db, {"enabled": True}, T0 - 86400)
    try:
        yield db, path
    finally:
        db.close()


def _task(db, at, origin="cli"):
    return orchestrator.submit(db, f"What is the area of the Ostra basin in year {int(at)}?", at,
                               mode="quick_lookup", origin=origin)["id"]


def test_admit_refuses_in_the_fixed_order(individual, monkeypatch):
    db, path = individual
    verdict = dict(GATE)
    open_gate(monkeypatch, verdict)
    now = T0 + 60
    assert admit.admit(db, now, need="window") == "sleep_off"
    sleep_on(db)
    assert admit.admit(db, T0 - 60, need="window") == "no_window"
    store.set_config(db, {"quiet": True}, now)
    owner = _task(db, now - 1000)
    with store.write(db):
        db.execute("UPDATE web_tasks SET created_at=? WHERE id=?", (now - 1000, owner))
        db.execute("INSERT INTO voice_sessions(id,principal,device,mode,status,started_at,updated_at) "
                   "VALUES('v1','owner','phone','text_only','active',?,?)", (now, now))
    Ledger(ledger_path(path)).record({"at": now - 30, "purpose": "answer", "status": "ok"})
    verdict.update(allowed=False, why="audio")
    monkeypatch.setattr(store, "write_allowed", lambda db: (False, "paused"))
    order = []

    def lift(word):
        order.append(admit.admit(db, now, need="window"))
        assert order[-1] == word, order
        if word == "quiet":
            store.set_config(db, {"quiet": False}, now)
        elif word == "owner_task":
            with store.write(db):
                db.execute("UPDATE web_tasks SET status='completed', created_at=? WHERE id=?", (now - 60, owner))
        elif word == "owner_task_recent":
            with store.write(db):
                db.execute("UPDATE web_tasks SET created_at=? WHERE id=?", (now - 1000, owner))
        elif word == "voice_session":
            with store.write(db):
                db.execute("UPDATE voice_sessions SET status='ended', ended_at=?", (now,))
        elif word == "model_call":
            ledger_path(path).unlink()
        elif word == "audio":
            verdict.update(why="memory")
        elif word == "pressure":
            verdict.update(allowed=True, why=None)
        elif word == "writes_paused":
            monkeypatch.setattr(store, "write_allowed", lambda db: (True, None))
    for word in ("quiet", "owner_task", "owner_task_recent", "voice_session", "model_call", "audio", "pressure",
                 "writes_paused"):
        lift(word)
    assert admit.admit(db, now, need="window") is None
    assert order == ["quiet", "owner_task", "owner_task_recent", "voice_session", "model_call", "audio", "pressure",
                     "writes_paused"]


def test_admit_for_an_open_cycle_reads_its_window_cap_and_budget(individual, monkeypatch):
    db, _ = individual
    open_gate(monkeypatch)
    steps(monkeypatch, noop(), noop("consolidate", "b"))
    monkeypatch.setattr(cycle, "_resident", lambda: cycle.RESIDENT_LIMIT + 1)
    sleep_on(db, duration_minutes=30)
    cid = cycle.advance(db, T0 + 60)["cycle"]
    assert admit.admit(db, T0 + 120, need=cid) is None
    assert admit.admit(db, T0 + 60 + 1800, need=cid) == "window_over"          # the duration cap
    assert admit.admit(db, T0 - 1, need=cid) == "window_over"
    assert admit.admit(db, T0 + 120, need="slc_" + "9" * 32) == "window_over"
    task = _task(db, T0 + 61, origin="curiosity")
    with store.write(db):
        db.execute("UPDATE web_tasks SET usage=?, created_at=? WHERE id=?",
                   (json.dumps({"requests": 999}), T0 - 9999, task))
    link_task(db, cid, task)
    assert admit.admit(db, T0 + 120, need=cid) == "budget_spent"
    assert admit.admit(db, T0 + 120, need="manual") is None                    # the owner's grant: no window asked
    assert admit.REFUSALS[-1] == "admit_error" and set(foreground.SIGNALS) < set(admit.REFUSALS)


def test_an_exception_while_admitting_refuses(individual, monkeypatch):
    db, _ = individual
    open_gate(monkeypatch)
    sleep_on(db)

    def broken(db, now):
        raise sqlite3_error()
    monkeypatch.setattr(foreground, "active", broken)
    assert admit.admit(db, T0 + 60, need="window") == "admit_error"


def sqlite3_error():
    import sqlite3
    return sqlite3.OperationalError("disk I/O error")


def test_the_background_gate_is_asked_with_record(individual, monkeypatch):
    db, _ = individual
    calls = open_gate(monkeypatch)
    sleep_on(db)
    assert admit.admit(db, T0 + 60, need="window") is None and calls == [True]


# ---- the stop check of linked tasks ------------------------------------------------------------------------------------

def _open(db, monkeypatch):
    open_gate(monkeypatch)
    steps(monkeypatch, noop(), noop("consolidate", "b"))
    monkeypatch.setattr(cycle, "_resident", lambda: cycle.RESIDENT_LIMIT + 1)
    sleep_on(db)
    return cycle.advance(db, T0 + 60)["cycle"]


def test_task_may_run_is_one_indexed_lookup_and_leaves_unlinked_tasks_alone(individual, monkeypatch):
    db, _ = individual
    cid = _open(db, monkeypatch)
    linked, unlinked = _task(db, T0 + 61, "curiosity"), _task(db, T0 + 62, "curiosity")
    assert linked != unlinked
    link_task(db, cid, linked)
    statements = []
    db.set_trace_callback(statements.append)
    try:
        assert admit.task_may_run(db, unlinked, T0 + 100) == (True, None)
    finally:
        db.set_trace_callback(None)
    assert len(statements) == 1
    plan = " ".join(r[-1] for r in db.execute("EXPLAIN QUERY PLAN " + statements[0].replace(
        f"'{unlinked}'", "?"), (unlinked,)))
    assert "SEARCH a USING INDEX sleep_agenda_task (task_id=?)" in plan, plan
    assert "SEARCH c USING INDEX sqlite_autoindex_sleep_cycles_1 (id=?)" in plan and "SCAN" not in plan, plan
    assert admit.task_may_run(db, linked, T0 + 100) == (True, None)
    assert admit.task_may_run(db, linked, W_END) == (False, "sleep_window_over")
    assert admit.task_may_run(db, unlinked, W_END) == (True, None)
    cycle.request(db, T0 + 101, "pause", by="owner:test")
    assert admit.task_may_run(db, linked, T0 + 102) == (False, "sleep_paused")
    cycle.request(db, T0 + 103, "wake", by="owner:test")
    assert admit.task_may_run(db, linked, T0 + 104) == (False, "sleep_closing")
    monkeypatch.setattr(cycle, "_resident", lambda: 0)
    cycle.advance(db, T0 + 105)
    assert admit.task_may_run(db, linked, T0 + 106) == (False, "sleep_closed")
    assert admit.task_may_run(db, unlinked, T0 + 106) == (True, None)


# ---- the foreground signals ----------------------------------------------------------------------------------------------

def test_foreground_reads_only_existing_records_and_writes_nothing(individual):
    db, path = individual
    before = db.total_changes
    assert foreground.active(db, T0) is None
    assert not ledger_path(path).exists()                                       # never created by reading
    assert db.total_changes == before


def test_background_and_sleep_tasks_are_not_the_owners(individual, monkeypatch):
    db, path = individual
    cid = _open(db, monkeypatch)
    background_task = _task(db, T0 + 61, "curiosity")
    assert foreground.active(db, T0 + 62) is None
    sleep_task = _task(db, T0 + 63, "cli")                                       # an owner-looking origin ...
    link_task(db, cid, sleep_task)
    assert foreground.active(db, T0 + 64) is None                               # ... that a cycle submitted
    led = Ledger(ledger_path(path))
    led.record({"at": T0 + 64, "purpose": "answer", "status": "ok", "task_id": background_task})
    led.record({"at": T0 + 64, "purpose": "answer", "status": "ok", "task_id": sleep_task})
    led.record({"at": T0 + 64, "purpose": "chat", "status": "ok", "priority": 5})
    assert foreground.active(db, T0 + 65) is None
    led.record({"at": T0 + 64, "purpose": "chat", "status": "ok"})
    assert foreground.active(db, T0 + 65) == "model_call"
    assert foreground.active(db, T0 + 64 + foreground.MODEL_RECENT + 1) is None


def test_a_voice_session_counts_only_while_it_was_updated_in_the_last_ten_minutes(individual):
    """16.16: a session left 'active' by a process that died is not the owner."""
    db, _ = individual
    with store.write(db):
        db.execute("INSERT INTO voice_sessions(id,principal,device,mode,status,started_at,updated_at) "
                   "VALUES('v1','owner','phone','text_only','active',?,?)", (T0 - 3600, T0))
    assert foreground.active(db, T0 + foreground.VOICE_FRESH) == "voice_session"
    assert foreground.active(db, T0 + foreground.VOICE_FRESH + 1) is None


@pytest.mark.parametrize("purpose", ["research_kind", "memory_embed", "memory_query", "memory_rerank", "memory_pair",
                                     "research_kind:repair"])
def test_the_systems_own_calls_with_no_task_and_no_priority_are_not_the_owner(individual, purpose):
    """Item 10: kind_choice (every submission, the tick's curiosity included; no task yet) and semantic's embed and
    rerank calls (no task id, never a priority) are made by the system on its own as well."""
    db, path = individual
    Ledger(ledger_path(path)).record({"at": T0, "purpose": purpose, "status": "ok"})
    assert foreground.active(db, T0 + 1) is None
    Ledger(ledger_path(path)).record({"at": T0, "purpose": "cli_ask", "status": "ok"})
    assert foreground.active(db, T0 + 1) == "model_call"


def test_a_manual_start_is_not_refused_for_recent_signals_but_is_for_live_ones(individual, monkeypatch):
    """16.16: the owner's "sleep now" is the explicit word; a live owner task, an active voice session, quiet,
    pressure and paused writes still refuse it, and a manual cycle's own slices go on likewise."""
    db, path = individual
    open_gate(monkeypatch)
    sleep_on(db)
    now = T0 - 4 * 3600                                                       # outside every window
    owner = _task(db, now - 60)
    with store.write(db):
        db.execute("UPDATE web_tasks SET status='completed' WHERE id=?", (owner,))
    Ledger(ledger_path(path)).record({"at": now - 30, "purpose": "cli_ask", "status": "ok"})
    assert admit.admit(db, now, need="window") == "no_window"
    assert foreground.active(db, now) == "owner_task_recent"
    assert admit.admit(db, now, need="manual") is None
    steps(monkeypatch, noop())
    opened = cycle.start_now(db, now, by="owner:test")
    assert opened["action"] == "opened" and admit.admit(db, now + 1, need=opened["cycle"]) is None
    live = _task(db, now + 2)
    assert admit.admit(db, now + 3, need="manual") == "owner_task"
    with store.write(db):
        db.execute("UPDATE web_tasks SET status='completed' WHERE id=?", (live,))
        db.execute("INSERT INTO voice_sessions(id,principal,device,mode,status,started_at,updated_at) "
                   "VALUES('v1','owner','phone','text_only','active',?,?)", (now, now))
    assert admit.admit(db, now + 4, need="manual") == "voice_session"
    with store.write(db):
        db.execute("UPDATE voice_sessions SET status='ended', ended_at=?", (now + 4,))
    store.set_config(db, {"quiet": True}, now + 5)
    assert admit.admit(db, now + 5, need="manual") == "quiet"
    store.set_config(db, {"quiet": False}, now + 6)
    open_gate(monkeypatch, {"allowed": False, "reason": "memory", "why": "memory"})
    assert admit.admit(db, now + 6, need="manual") == "pressure"
    open_gate(monkeypatch)
    monkeypatch.setattr(store, "write_allowed", lambda db: (False, "paused"))
    assert admit.admit(db, now + 7, need="manual") == "writes_paused"


def test_an_unreadable_ledger_is_no_signal(individual):
    db, path = individual
    ledger_path(path).write_bytes(b"not a database at all, just bytes" * 10)
    assert foreground.active(db, T0) is None
