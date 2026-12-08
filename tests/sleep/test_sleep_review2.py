"""The findings of the second pair of reviews of the sleep lifecycle (S1R_SECURITY_1, S1R_CODE_1), each with the
reviewer's probe: a cancel never waits for the next pass, a damaged usage never wedges a cycle, a clock that jumped
ahead never stops sleep, the scrub finds bare ids, a reference is checked as held where it is stored, a forgotten
item's task is stopped, a long inline pass is not an interruption, a ledger path with URI characters, the reason a
request waits, the history limit and a damaged report. Scratch individuals only; the background gate is a fixed
verdict."""
import json
import os
import threading
import time

import pytest

from neuroscifi.inference.ledger import Ledger, ledger_path
from neuroscifi.instance import governance, store
from neuroscifi.sleep import admit, cli as sleep_cli, config, cycle, foreground
from neuroscifi.webcortex import orchestrator, services, state
from sleep_testkit import BY, T0, W_END, create, link_task, noop, open_gate, sleep_on, steps

CID = "slc_" + "1" * 32
JUMP = 1095 * 86400.0  # the reviewer's forward clock jump: three years, to the same time of day
CLAIM = "c" * 24


@pytest.fixture
def individual(tmp_path, monkeypatch):
    path = tmp_path / "individual.sqlite"
    db = create(path)
    open_gate(monkeypatch)
    try:
        yield db, path
    finally:
        db.close()


def put(db, state_, *, id=CID, holder="", **over):
    row = {"id": id, "opened_at": T0, "window_start": T0, "window_end": W_END, "trigger": "schedule",
           "state": state_, "intensity": "standard",
           "budget": json.dumps(config.budget(config.SleepConfig()) | {"duration_minutes": 90}),
           "holder": holder, "lease_until": T0 + 600 if holder else None} | over
    if state_ in ("completed", "cancelled", "missed"):
        row |= {"closed_at": row["opened_at"] + 1, "close_reason": "missed" if state_ == "missed" else "work_done"}
    with store.write(db):
        db.execute(f"INSERT INTO sleep_cycles({','.join(row)}) VALUES({','.join('?' * len(row))})",
                   tuple(row.values()))
    return cycle.get(db, id)


def open_and_stop(db, monkeypatch, *work, at=T0 + 60):
    """A cycle opened by a slice that stopped after its first step (resident size), its lease released."""
    steps(monkeypatch, *(work or (noop(), noop("consolidate", "b"))))
    monkeypatch.setattr(cycle, "_resident", lambda: cycle.RESIDENT_LIMIT + 1)
    sleep_on(db)
    out = cycle.advance(db, at)
    monkeypatch.setattr(cycle, "_resident", lambda: 0)
    return out["cycle"]


def research(db, objective, at=T0 + 1, origin="curiosity"):
    state.set_config(db, {"enabled": True}, T0)
    return orchestrator.submit(db, objective, at, mode="quick_lookup", origin=origin)["id"]


def from_another_thread(path, call):
    """`call(db)` on its own connection in another thread (another holder id: a live slice of this process holds the
    cycle for it); its return."""
    out = []

    def run():
        own = store.connect(path)
        try:
            out.append(call(own))
        finally:
            own.close()
    worker = threading.Thread(target=run)
    worker.start()
    worker.join(30)
    return out[0]


def owner_cancel(own):
    return cycle.request(own, T0 + 61, "cancel", by=BY)


def owner_off(own):
    return cycle.save_settings(own, config.SleepConfig(enabled=False, timezone="UTC"), T0 + 61, by=BY)["cancel"]


# ---- S1R_SECURITY_1 M1: a cancel applies before advance returns -------------------------------------------------

@pytest.mark.parametrize("asked", [owner_cancel, owner_off], ids=["cancel", "off"])
def test_a_cancel_written_during_a_step_that_hits_its_deadline_applies_before_advance_returns(
        individual, monkeypatch, asked):
    """The reviewer's probe: a pure step runs past its deadline; meanwhile another thread asks to cancel (or turns
    sleep off) and is told a pass is working on it. The pass ends on the deadline, and the cancel has applied."""
    db, path = individual
    monkeypatch.setattr(cycle, "STEP_DEADLINE", 0.3)
    told = []

    def slow(ctx):
        began = time.monotonic()
        told.append(from_another_thread(path, asked))
        time.sleep(max(0.0, 0.5 - (time.monotonic() - began)))
        return {}
    steps(monkeypatch, noop(run=slow), noop("consolidate", "b"))
    sleep_on(db)
    out = cycle.advance(db, T0 + 60)
    assert (told[0]["applied"], told[0]["reason"]) == (False, "slice_running")
    assert out["steps"] == [{"step": "reflect.count", "try": "deadline"}]
    row = cycle.history(db)[0]
    assert (row["state"], row["request"], row["holder"]) == ("cancelled", "", "")
    assert (out["state"], out["reason"]) == ("cancelled", "cancelled")


def test_a_cancel_written_between_the_last_boundary_and_the_release_applies_before_advance_returns(
        individual, monkeypatch):
    db, path = individual
    real, told = cycle._release, []

    def release(db_, cycle_id, holder):
        if not told:                                  # the slice's own release, its lease still held
            told.append(from_another_thread(path, owner_cancel))
        real(db_, cycle_id, holder)
    monkeypatch.setattr(cycle, "_release", release)
    cid = open_and_stop(db, monkeypatch)
    assert told[0]["reason"] == "slice_running"
    assert cycle.get(db, cid)["state"] == "cancelled" and cycle.current(db) is None


def test_a_pending_cancel_stops_a_linked_task_at_its_next_check(individual):
    db, _ = individual
    task = research(db, "What is the area of the Ostra basin?")
    live = f"{services.host_digest()}:{os.getpid()}:1:0"
    put(db, "running", holder=live)
    link_task(db, CID, task)
    assert admit.task_may_run(db, task, T0 + 61) == (True, None)
    with store.write(db):
        cycle.write_request(db, T0 + 62, "cancel", by=BY)
    assert admit.task_may_run(db, task, T0 + 63) == (False, "sleep_closing")


# ---- S1R_CODE_1 N1: a usage that cannot be read never wedges a cycle ---------------------------------------------

USAGES = ["not json", "[1, 2]", '{"requests": "many"}', '{"bytes": 1e999}', '{"requests": -3}']


def _damaged(db, monkeypatch, usage):
    cid = open_and_stop(db, monkeypatch)
    task = research(db, "What is the area of the Ostra basin?", at=T0 + 61)
    link_task(db, cid, task)
    with store.write(db):
        db.execute("UPDATE web_tasks SET usage=? WHERE id=?", (usage, task))
    return cid


@pytest.mark.parametrize("usage", USAGES)
@pytest.mark.parametrize("ending", ["cancel", "off", "wake", "window_end", "work_done"])
def test_a_linked_task_whose_usage_cannot_be_read_never_stops_a_cycle_from_closing(
        individual, monkeypatch, usage, ending):
    db, _ = individual
    cid = _damaged(db, monkeypatch, usage)
    if ending == "cancel":
        assert cycle.request(db, T0 + 62, "cancel", by=BY)["state"] == "cancelled"
    elif ending == "off":
        assert owner_off(db)["state"] == "cancelled"
    elif ending == "wake":
        assert cycle.request(db, T0 + 62, "wake", by=BY)["state"] == "closing"
        assert cycle.advance(db, T0 + 63)["state"] == "completed"
    elif ending == "window_end":
        assert cycle.advance(db, W_END + 60)["state"] == "completed"
    else:
        assert cycle.advance(db, T0 + 62)["reason"] == "work_done"
    row = cycle.get(db, cid)
    assert row["state"] in ("completed", "cancelled") and row["request"] == ""
    assert row["spent"]["tasks"] == 1 and row["spent"][cycle.USAGE_UNREADABLE] == 1
    assert (row["spent"]["requests"], row["spent"]["bytes"], row["spent"]["money"]) == (0, 0, 0.0)


def test_a_readable_usage_is_counted_beside_an_unreadable_one(individual, monkeypatch):
    db, _ = individual
    cid = _damaged(db, monkeypatch, "not json")
    other = research(db, "When was the quokka index made?", at=T0 + 61)
    link_task(db, cid, other, item="sla_" + "b" * 32)
    with store.write(db):
        db.execute("UPDATE web_tasks SET usage=? WHERE id=?", (json.dumps({"requests": 3, "bytes": 700}), other))
    spent = cycle.spent_now(db, cycle.get(db, cid))
    assert (spent["tasks"], spent["requests"], spent["bytes"], spent[cycle.USAGE_UNREADABLE]) == (2, 3, 700, 1)
    assert admit.admit(db, T0 + 62, need=cid) is None                     # the budget check reads it too


# ---- S1R_CODE_1 N2: a forward clock jump ---------------------------------------------------------------------------

def test_a_forward_clock_jump_never_stops_sleep_until_that_date(individual, monkeypatch):
    """The reviewer's probe: three years ahead, the pass records 7 missed windows and runs a cycle there; with the
    clock right again a window opens at once, and status says that records are dated in the future."""
    db, _ = individual
    steps(monkeypatch, noop())
    sleep_on(db)
    ahead = cycle.advance(db, T0 + JUMP + 60)
    assert ahead["missed"] == 7 and ahead["state"] == "completed"
    assert cycle.last_end(db, T0 + 60) is None and cycle.future_rows(db, T0 + 60) == 8
    back = cycle.advance(db, T0 + 60)
    assert (back["action"], back["state"]) == ("worked", "completed")
    status = sleep_cli.status(db, T0 + 120, schedulers=lambda: True)
    assert status["future_rows"] == 8
    assert ("8 cycle records are dated after the time your machine shows now: its clock was ahead when they were "
            "written. They do not hold back the next window.") in status["lines"]


def test_a_cycle_opened_while_the_clock_was_ahead_closes_when_it_is_right_again(individual, monkeypatch):
    db, _ = individual
    cid = open_and_stop(db, monkeypatch, at=T0 + JUMP + 60)
    assert cycle.current(db)["id"] == cid
    back = cycle.advance(db, T0 + 60)
    assert (back["state"], back["reason"]) == ("completed", "clock_moved")
    assert cycle.get(db, cid)["close_reason"] == "clock_moved" and cycle.current(db) is None
    assert cycle.advance(db, T0 + 61)["action"] == "worked"                  # today's window opens
    assert sleep_cli.CLOSE_WORDS["clock_moved"]


# ---- S1R_CODE_1 N3: the scrub finds bare ids --------------------------------------------------------------------------

def test_the_scrub_finds_a_bare_id_inside_any_string(individual):
    """The reviewer's probes ("tasks:<uuid>", "x-<uuid>", "claims:<24 hex>") go when nothing holds the id; the same
    around a task still held stays, as do a cycle id, an agenda id still held and a digest (other hex runs)."""
    db, _ = individual
    gone, held = research(db, "Who maintains the okapi registry?"), research(db, "When was the quokka index made?")
    put(db, "completed", report=json.dumps({
        "a": f"tasks:{gone}", "b": f"x-{gone}", "c": f"claims:{CLAIM}", "d": [f"x-{gone.upper()}-y", "work_done"],
        f"k-{gone}": 1, "e": f"tasks:{held}", "f": f"x-{held}", "cycle": CID, "digest": "0123456789abcdef",
        "long": "a" + CLAIM}))
    effects = governance.forget_research(db, gone, T0 + 10)["effects"]
    assert effects["sleep"] == {"cycles": 1}
    assert cycle.get(db, CID)["report"] == {"d": ["work_done"], "e": f"tasks:{held}", "f": f"x-{held}",
                                            "cycle": CID, "digest": "0123456789abcdef", "long": "a" + CLAIM}


def test_the_prefilter_still_reads_a_reference_hidden_by_an_escape_or_a_non_ascii_letter(individual):
    """L3's prefilter parses only rows that may hold a reference; a reference that shows only once decoded (a
    JSON escape, the Kelvin sign that matches "k" in any case) is still found."""
    db, _ = individual
    gone = research(db, "Who maintains the okapi registry?")
    escaped = json.dumps({"a": f"task:{gone}", "b": "Knowledge:5", "n": 1}).replace("task:", "task\\u003a")
    put(db, "completed", report=escaped)                                  # no "task:" and no non-ASCII in its text
    with store.write(db):
        db.execute("INSERT INTO sleep_steps(cycle_id,phase,step,state,started_at,finished_at,result) "
                   "VALUES(?,?,?,?,?,?,?)", (CID, "reflect", "s", "done", T0, T0 + 1, '{"r":"Knowledge:5"}'))
    assert "\\u003a" in db.execute("SELECT report FROM sleep_cycles WHERE id=?", (CID,)).fetchone()[0]
    effects = governance.forget_research(db, gone, T0 + 10)["effects"]
    assert effects["sleep"] == {"cycles": 1, "steps": 1}
    assert cycle.get(db, CID)["report"] == {"n": 1}
    assert db.execute("SELECT result FROM sleep_steps").fetchone()[0] == "{}"


def test_sleep_held_drops_what_is_no_longer_held_from_one_value(individual):
    db, _ = individual
    held = research(db, "When was the quokka index made?")
    value = {"tasks": [f"task:{held}", "task:" + "0f0e0d0c-0b0a-4908-8706-050403020100"], "claim": f"x-{CLAIM}",
             "n": 2, "knowledge:7": 1}
    assert governance.sleep_held(db, value) == {"tasks": [f"task:{held}"], "n": 2}
    assert governance.sleep_held(db, "knowledge:7") is None and governance.sleep_held(db, "work_done") == "work_done"
    assert governance.sleep_held(db, 3) == 3


# ---- S1R_CODE_1 N4: a reference is checked where it is stored ------------------------------------------------------

def _forget_from_another_connection(path, task):
    own = store.connect(path)
    try:
        governance.forget_research(own, task, T0 + 70)
    finally:
        own.close()


def test_a_step_result_never_stores_a_reference_forgotten_while_the_step_ran(individual, monkeypatch):
    """The reviewer's probe: a step reads task:<id>; another connection forgets the task (and its purge finds no
    sleep row holding it yet); the step's done row stores nothing of it."""
    db, path = individual
    task = research(db, "Who maintains the okapi registry?")

    def reads_then_forgotten(ctx):
        found = [f"task:{t}" for (t,) in ctx.db.execute("SELECT id FROM web_tasks")]
        _forget_from_another_connection(path, task)
        return {"tasks": found, "n": len(found)}
    steps(monkeypatch, noop("reflect", "look", "safe", run=reads_then_forgotten))
    sleep_on(db)
    cycle.advance(db, T0 + 60)
    result = json.loads(db.execute("SELECT result FROM sleep_steps WHERE step='look'").fetchone()[0])
    assert result == {"tasks": [], "n": 1}
    assert not [r for r in db.execute("SELECT result FROM sleep_steps") if task in r[0]]


def test_a_move_merges_into_the_report_as_stored_never_the_copy_read_at_the_boundary(individual, monkeypatch):
    """The report read at the step boundary names the task; a forget scrubs the stored report before the move to
    yielding; the move writes its field into the scrubbed report, not the boundary's copy back."""
    db, path = individual
    task = research(db, "Who maintains the okapi registry?")
    cid = open_and_stop(db, monkeypatch)
    with store.write(db):
        db.execute("UPDATE sleep_cycles SET report=json_set(report, '$.tasks', json_array(?)) WHERE id=?",
                   (f"task:{task}", cid))

    def refuses_after_a_forget(db_, now, *, need):
        _forget_from_another_connection(path, task)
        return "pressure"
    monkeypatch.setattr(admit, "admit", refuses_after_a_forget)
    assert cycle.advance(db, T0 + 120)["state"] == "yielding"
    report = cycle.get(db, cid)["report"]
    assert report["yielding"] == "pressure" and report["tasks"] == [] and task not in json.dumps(report)


def test_a_cancel_merges_into_the_report_as_stored(individual, monkeypatch):
    db, path = individual
    task = research(db, "Who maintains the okapi registry?")
    cid = open_and_stop(db, monkeypatch)
    with store.write(db):
        db.execute("UPDATE sleep_cycles SET report=json_set(report, '$.tasks', json_array(?)) WHERE id=?",
                   (f"task:{task}", cid))
    real = cycle._cancel_tasks_of

    def forgotten_first(db_, cycle_id, now):
        _forget_from_another_connection(path, task)
        return real(db_, cycle_id, now)
    monkeypatch.setattr(cycle, "_cancel_tasks_of", forgotten_first)
    assert cycle.request(db, T0 + 62, "cancel", by=BY)["state"] == "cancelled"
    report = cycle.get(db, cid)["report"]
    assert report["cancelled_by"] == BY and task not in json.dumps(report)


# ---- S1R_CODE_1 N6: a forgotten item's task is stopped ----------------------------------------------------------------

def test_forgetting_an_items_record_requests_the_cancel_of_its_unfinished_task(individual):
    db, _ = individual
    gone, running = research(db, "Who maintains the okapi registry?"), research(db, "When was the quokka index made?")
    put(db, "running")
    link_task(db, CID, running)
    with store.write(db):
        db.execute("UPDATE sleep_agenda SET ref=? WHERE task_id=?", (f"task:{gone}", running))
    effects = governance.forget_research(db, gone, T0 + 10)["effects"]
    assert effects["sleep"] == {"agenda_removed": 1, "tasks_cancelled": 1}
    assert db.execute("SELECT status, cancel_requested FROM web_tasks WHERE id=?", (running,)).fetchone() == (
        "cancelled", 1)
    assert db.execute("SELECT count(*) FROM sleep_agenda").fetchone()[0] == 0


def test_a_cancel_that_fails_never_blocks_the_forget_and_leaves_the_stop_flag(individual):
    """The settlement of a cancel cannot read a damaged usage: the forget still goes through, and the task is
    flagged for its next stop check."""
    db, _ = individual
    gone, running = research(db, "Who maintains the okapi registry?"), research(db, "When was the quokka index made?")
    with store.write(db):
        db.execute("UPDATE web_tasks SET usage='[1, 2]' WHERE id=?", (running,))
    put(db, "running")
    link_task(db, CID, running)
    with store.write(db):
        db.execute("UPDATE sleep_agenda SET ref=? WHERE task_id=?", (f"task:{gone}", running))
    effects = governance.forget_research(db, gone, T0 + 10)["effects"]
    assert effects["sleep"] == {"agenda_removed": 1, "tasks_cancelled": 1}
    assert db.execute("SELECT status, cancel_requested FROM web_tasks WHERE id=?", (running,)).fetchone() == (
        "queued", 1)
    assert db.execute("SELECT count(*) FROM web_tasks WHERE id=?", (gone,)).fetchone()[0] == 0


def test_a_finished_task_of_a_forgotten_item_is_left_as_it_is(individual):
    db, _ = individual
    gone, done = research(db, "Who maintains the okapi registry?"), research(db, "When was the quokka index made?")
    with store.write(db):
        db.execute("UPDATE web_tasks SET status='completed', finished_at=? WHERE id=?", (T0 + 5, done))
    put(db, "running")
    link_task(db, CID, done)
    with store.write(db):
        db.execute("UPDATE sleep_agenda SET ref=? WHERE task_id=?", (f"task:{gone}", done))
    assert governance.forget_research(db, gone, T0 + 10)["effects"]["sleep"] == {"agenda_removed": 1}
    assert db.execute("SELECT status FROM web_tasks WHERE id=?", (done,)).fetchone()[0] == "completed"


# ---- S1R_CODE_1 N7: a long inline pass is not an interruption ---------------------------------------------------------

@pytest.mark.parametrize("research_wrote, reason", [(True, "duration_cap"), (False, "interrupted")])
def test_a_long_pass_that_kept_researching_past_the_end_is_not_an_interruption(
        individual, monkeypatch, research_wrote, reason):
    """The last slice ran 40 minutes before the end; then the tick ran research inline, writing its progress until
    5 minutes before the end, and the next slice came 10 minutes after it. Nothing stopped: a clean close. With no
    sign of life after that slice (a machine that was off), the cycle was cut."""
    db, _ = individual
    cid = open_and_stop(db, monkeypatch)
    end = cycle.ends(cycle.current(db))
    task = research(db, "Who maintains the okapi registry?", at=T0 + 61)
    with monkeypatch.context() as m:
        m.setattr(admit, "admit", lambda *a, **k: "pressure")
        assert cycle.advance(db, end - 2400)["state"] == "yielding"        # the last boundary: 40 minutes before
    with store.write(db):
        db.execute("UPDATE web_tasks SET updated_at=? WHERE id=?", (end - 300 if research_wrote else T0 + 61, task))
    out = cycle.advance(db, end + 600)
    assert (out["state"], out["reason"]) == ("completed", reason)
    assert cycle.get(db, cid)["close_reason"] == reason


# ---- S1R_SECURITY_1 L2 / S1R_CODE_1 N9: the ledger's URI --------------------------------------------------------------

def test_a_ledger_path_with_uri_characters_is_read_and_creates_no_stray_file(tmp_path, monkeypatch):
    folder = tmp_path / "a#b?c%d"
    folder.mkdir()
    path = folder / "individual.sqlite"
    db = create(path)
    try:
        Ledger(ledger_path(path)).record({"at": T0 - 30, "purpose": "cli_ask", "status": "ok"})
        before = sorted(p.name for p in tmp_path.iterdir())
        assert foreground.active(db, T0) == "model_call"
        assert sorted(p.name for p in tmp_path.iterdir()) == before == ["a#b?c%d"]
    finally:
        db.close()


# ---- S1R_CODE_1 N10: the reason that is true now ------------------------------------------------------------------------

def test_a_pause_of_a_yielding_cycle_reports_why_it_waits_now_not_an_earlier_refusal(individual):
    db, _ = individual
    sleep_on(db)
    put(db, "yielding", report=json.dumps({"waiting": "quiet", "yielding": "pressure"}))
    out = cycle.request(db, T0 + 61, "pause", by=BY)
    assert (out["applied"], out["state"], out["reason"]) == (False, "yielding", cycle.PAUSE_WAITS)
    assert sleep_cli.WHY_WORDS[cycle.PAUSE_WAITS] and sleep_cli.WHY_WORDS[cycle.REQUEST_CHANGED]


# ---- nsf sleep history --limit ----------------------------------------------------------------------------------------

def test_the_history_limit_is_clamped(individual):
    db, _ = individual
    for i in range(3):
        put(db, "missed", id=f"slc_{i:032x}", window_start=T0 + i * 86400, window_end=W_END + i * 86400)
    assert [len(cycle.history(db, n)) for n in (-1, 0, 2, 10**9)] == [1, 1, 2, 3]


# ---- the very low note: a damaged report ---------------------------------------------------------------------------------

def test_a_seen_or_taken_over_that_is_not_a_number_never_raises_at_the_end(individual, monkeypatch):
    db, _ = individual
    steps(monkeypatch, noop())
    sleep_on(db)
    put(db, "running", report=json.dumps({"seen": "soon", "taken_over_at": "later"}))
    out = cycle.advance(db, W_END + 60)
    assert (out["state"], out["reason"]) == ("completed", "interrupted")


def test_a_stored_report_the_strict_writer_refuses_never_stops_a_move(individual, monkeypatch):
    """A word an earlier build wrote, text that is not JSON, or a list where the report should be an object: the entry
    that cannot be written back is dropped and every other entry is kept, so the cycle still closes."""
    db, _ = individual
    steps(monkeypatch, noop())
    sleep_on(db)
    put(db, "running", report=json.dumps({"seen": "a word nobody registered", "taken_over_at": T0}))
    out = cycle.advance(db, W_END + 60)
    assert out["state"] == "completed"
    report = cycle.current(db) or cycle.history(db, limit=1)[0]
    assert "a word nobody registered" not in json.dumps(report["report"])
    assert cycle._readable("not json") == {} and cycle._readable("[1, 2]") == {}
    assert cycle._readable(json.dumps({"seen": 5.0, "closing": "free words here"})) == {"seen": 5.0}
