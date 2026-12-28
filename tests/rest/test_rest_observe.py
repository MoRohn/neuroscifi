"""rest/signals.py and the gap history: whose events count, what blocks, and what is kept of the times."""
import os

import pytest

from neuroscifi.inference.ledger import Ledger, ledger_path
from neuroscifi.presence import activity
from neuroscifi.rest import observe, signals
from neuroscifi.sleep import foreground
from restkit import MINUTE, more

FAMILY = "d" * 16


def call(rest, *, ago, seconds=1.0, purpose="cli_ask", **kw):
    Ledger(ledger_path(rest.path)).record({"at": rest.machine.now - ago, "purpose": purpose, "status": "ok",
                                           "latency_ms": seconds * 1000} | kw)


def said(rest, person="owner", surface="console", n=1):
    rest.write("INSERT INTO dialogue_turns(id, person, thread, surface, said, reply, situation, at) "
               "VALUES(?, ?, ?, ?, 'hello', 'hello', (SELECT 'casual'), ?)",
               (f"dt_{n:032x}", person, "dh_" + "1" * 32, surface, rest.machine.now))


def busy(rest):
    return signals.busy(rest.db, rest.path, rest.machine.now)


# ---- what blocks -----------------------------------------------------------------------------------------------------

def test_an_in_flight_model_call_blocks_admission(rest):
    rest.on()
    rest.tick()
    rest.rested(29)
    with activity.track("generating", subsystem="reasoning", purpose="cli_ask", publish=rest.path):
        assert rest.rested(5)[-1]["reason"] == "in_flight"
    assert rest.gap <= 60                                   # the gap starts when it ended
    assert rest.rested(28)[-1]["reason"] == "gap_short"
    rest.rested(3)
    assert rest.closed == ["no_work"]


def test_a_call_longer_than_the_grace_is_still_seen(rest):
    rest.on()
    rest.tick()
    rest.rested(40, work=more)
    call(rest, ago=300, seconds=290)
    assert foreground.active(rest.db, rest.machine.now) is None and busy(rest) == "model_call"
    assert rest.tick(work=more)["reason"] == "user_returned" and rest.gap == pytest.approx(10)


@pytest.mark.parametrize("kw", [{"purpose": "memory_embed"}, {"purpose": "conversation_replay"}, {"priority": 5},
                                {"task_id": "task-1"}, {"purpose": "presence_meaning:repair"}])
def test_the_systems_own_calls_are_nobodys(rest, kw):
    rest.task(1, origin="curiosity")
    call(rest, ago=5, **kw)
    assert busy(rest) is None and signals.events(rest.db, rest.path, rest.machine.now, 0.0) == []
    entry = {"priority": "background" if "priority" in kw else "tool", "purpose": kw.get("purpose", "cli_ask"),
             "task_id": kw.get("task_id")}
    with activity.track("generating", subsystem="reasoning", **entry):
        assert busy(rest) is None


def test_background_tasks_neither_block_nor_count(rest):
    for n, origin in enumerate(("curiosity", "refresh:7", "monitor:3")):
        rest.finish(rest.task(n, origin=origin))
        rest.task(n + 10, origin=origin)
    assert busy(rest) is None and signals.events(rest.db, rest.path, rest.machine.now, 0.0) == []


def test_an_unreadable_signal_refuses(rest, monkeypatch):
    rest.on()
    rest.tick()
    rest.rested(29)
    ledger_path(rest.path).write_bytes(b"this is not a database, and it is long enough to be read as one" * 20)
    assert rest.rested(3)[-1]["reason"] == "uncertain"
    ledger_path(rest.path).unlink()

    def refused(path):
        raise PermissionError(path)
    monkeypatch.setattr(os, "listdir", refused)
    assert rest.rested(2)[-1]["reason"] == "uncertain"


def test_an_old_question_waits_for_nobody(rest):
    for scope, age, word in (("web:knowledge:4", 0, None), ("web:action:t", 601, None), ("web:action:t", 599,
                                                                                         "waiting_input")):
        rest.write("INSERT INTO pending(kind, scope, question, created_at) VALUES('ask', ?, 'May I?', ?)",
                   (scope, rest.machine.now - age))
        assert busy(rest) == word


# ---- the gap ---------------------------------------------------------------------------------------------------------

def test_the_gap_starts_at_the_later_of_the_request_and_its_end(rest):
    rest.on()
    rest.tick()
    task = rest.task(status="reading")
    assert {o["reason"] for o in rest.rested(20)} == {"owner_task"}
    rest.finish(task)
    rest.machine.awake(60)
    rest.tick()
    assert rest.gap == pytest.approx(60, abs=1)
    rest.rested(28)
    assert rest.closed == []
    rest.rested(2)
    assert rest.closed == ["no_work"]


@pytest.mark.parametrize("who", ["owner", FAMILY])
def test_anybodys_request_ends_the_gap_and_the_times_are_kept_apart(rest, who):
    rest.on()
    rest.tick()
    said(rest, n=1)
    said(rest, FAMILY, "pocket", n=2)
    rest.rested(work=more)
    said(rest, who, "pocket", n=3)
    assert rest.tick(work=more)["reason"] == "user_returned" and rest.gap < 1
    ended = {g["person"]: g["ended"] for g in observe.gaps(rest.db)}
    assert ended == {"owner": "open", FAMILY: "open"} | {who: "returned"}


def test_a_mark_another_process_wrote_ends_the_period(rest):
    """A surface with no record of its own marks the event (rest_marks); the tick takes it as it is."""
    rest.on()
    rest.tick()
    rest.rested(work=more)
    m = rest.machine()
    observe.mark(rest.db, "owner", "typed", m.now, m.mono, m.boot)
    rest.machine.awake(5)
    assert rest.tick(work=more)["reason"] == "user_returned" and rest.gap == 5


def test_the_history_is_one_coarse_row_per_gap(rest):
    rest.on(scripted=True)
    rest.tick()
    for n in range(4):                                      # a session of requests three minutes apart
        said(rest, n=n + 1)
        rest.rested(3)
    assert observe.gaps(rest.db) == []
    rest.rested(27)                                         # half an hour since the last: a period opened
    said(rest, n=9)
    rest.rested(12)                                         # no period in this one
    said(rest, n=10)
    rest.tick()
    first, second = observe.gaps(rest.db)
    assert (first["ended"], first["prev_session"], first["waited"], first["scripted"]) == ("returned", "brief", 0, 1)
    assert (second["ended"], second["prev_session"], second["waited"]) == ("returned", "brief", 1)
    assert first["end_bucket"] - first["start_bucket"] == 6
    assert second["end_bucket"] - second["start_bucket"] in (2, 3)


def test_the_session_before_a_gap_is_told_from_the_gap_before_it(rest):
    rest.on()
    rest.tick()
    lengths = []
    for n, minutes in enumerate((0, 20, 40)):
        for k in range(minutes // 4 + 1):
            said(rest, n=100 * n + k + 1)
            rest.rested(4)
        rest.rested(12)
        lengths.append(observe.gaps(rest.db)[-1]["prev_session"])
    assert lengths == ["brief", "short", "long"]


def test_no_gap_is_kept_with_observing_off_and_rest_still_starts(rest):
    rest.on(observe=False)
    rest.tick()
    said(rest)
    rest.rested(work=more)
    assert observe.gaps(rest.db) == [] and rest.period["entry"] == "fixed"


def test_a_forgotten_person_is_not_written_again(rest):
    rest.on()
    rest.tick()
    rest.finish(rest.task(origin="pocket", family=FAMILY))
    rest.rested(12)
    assert observe.marks(rest.db) and observe.gaps(rest.db)
    observe.forget_person(rest.db, FAMILY)
    rest.rested(12)
    assert observe.marks(rest.db) == [] and observe.gaps(rest.db) == []


def test_only_coarse_times_and_fixed_words_are_kept(rest):
    """L12, L19: one exact time per person and modality, no wall time in the watch, buckets in the history."""
    columns = {t: [r[1] for r in rest.db.execute(f"PRAGMA table_info({t})")] for t in ("rest_marks", "rest_gaps",
                                                                                     "rest_watch")}
    assert columns["rest_marks"] == ["person", "modality", "at", "mono", "boot"]
    assert set(columns["rest_gaps"]) == set(observe.GAP_COLUMNS)
    assert set(columns["rest_watch"]) == {"id", *observe.WATCH_COLUMNS}
    rest.on()
    rest.tick()
    for n in range(3):
        said(rest, n=n + 1)
        rest.rested(10)
    assert len(observe.marks(rest.db)) == 1
    assert all(abs(v) < 1e6 for k, v in rest.watch.items() if isinstance(v, float))
    assert MINUTE * 5 == observe.BUCKET
