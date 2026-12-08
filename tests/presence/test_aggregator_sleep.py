"""The aggregator's sleep source (spec-sleep section 11, package S3-B): an open sleep cycle that a slice is working on
shows its phase through an EXISTING activity, below every other "doing something" candidate; paused or yielding,
between slices, sleep off, or sleep's tables absent or unreadable, the state is byte for byte what it was without
the source."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import time

import pytest

from neuroscifi.instance import store
from neuroscifi.presence import activity, aggregator
from neuroscifi.resources import policy
from neuroscifi.sleep import config, cycle, window
import neuroscifi.sleep.phases  # noqa: F401 - registers the plan before a test replaces it
from neuroscifi.webcortex import orchestrator, state

NOW = time.time()
CYCLE = "slc_" + "1" * 32
HOLDER = "test-holder"
CONTRACTS = Path(aggregator.__file__).resolve().parent / "web" / "contracts.mjs"
# The vocabulary as it stood before sleep (aggregator.py, contracts.mjs), written out here: sleep adds no word.
WORDS = ("idle", "listening", "interpreting", "reasoning", "planning", "searching", "reading", "analyzing",
         "verifying", "comparing", "learning", "consolidating", "predicting", "simulating", "executing",
         "generating", "responding", "waiting", "recovering", "resting")
RANKS = {"user_critical": 5, "communication": 4, "foreground": 3, "tool": 2, "background": 1, "idle": 0}
# The mapping (the package's design decision), written out here rather than read from aggregator.SLEEP_ACTIVITY.
PHASE_ACTIVITY = {"reflect": "analyzing", "consolidate": "consolidating", "discover": None, "synthesise": "analyzing",
                  "improve": "analyzing", "validate": "analyzing", "close": "analyzing", "": None}
WORKING = ("running", "closing")
OPEN = ("running", "paused", "yielding", "closing")


@pytest.fixture
def inst(tmp_path, monkeypatch):
    # host readings fixed (as tests/presence/cognitive_fixtures.py does), so two derives differ only by the rows
    monkeypatch.setattr(aggregator, "_resource_level", lambda: "ok")
    monkeypatch.setattr(aggregator, "_starting", lambda db_path: [])
    monkeypatch.setattr(store, "write_allowed", lambda *a, **k: (True, None))
    aggregator._cache.clear()
    path = tmp_path / "individual.sqlite"
    with closing(store.create(path, NOW - 7200)) as db:
        state.set_config(db, {"enabled": True, "pocket_research": True}, NOW - 7200)
    db = store.connect(path)
    yield db, path
    db.close()
    aggregator._cache.clear()


def sleep_on(db, enabled=True):
    config.save(db, config.SleepConfig(enabled=enabled, timezone="UTC"), NOW - 3600, by="owner:test")


def put(db, state_, phase, *, holder=HOLDER, lease=None):
    """An open cycle row as a slice leaves it: its state, its phase, and its lease (holder and expiry)."""
    row = {"id": CYCLE, "opened_at": NOW - 600, "window_start": NOW - 600, "window_end": NOW + 3600,
           "trigger": "schedule", "state": state_, "phase": phase, "intensity": "standard",
           "budget": json.dumps(config.budget(config.SleepConfig()) | {"duration_minutes": 90}),
           "holder": holder, "lease_until": (NOW + 600 if lease is None else lease) if holder else None}
    with store.write(db):
        db.execute("DELETE FROM sleep_cycles")
        db.execute(f"INSERT INTO sleep_cycles({','.join(row)}) VALUES({','.join('?' * len(row))})",
                   tuple(row.values()))


def derive(db, path, now=NOW, **kw):
    return aggregator.derive(db, path, now, **kw)


def asleep(s):
    return [c for c in s["activities"] if c["subsystem"] == "sleep"]


def text(s):
    return json.dumps(s, sort_keys=True)


def run(db, task_id, status, *, origin=None):
    db.execute("UPDATE web_tasks SET status=?, stage=?, started_at=?, updated_at=?, lease_holder='w:1', "
               "lease_expires_at=? WHERE id=?", (status, status, NOW - 5, NOW, NOW + 600, task_id))
    if origin:
        db.execute("UPDATE web_tasks SET origin=? WHERE id=?", (origin, task_id))
    state.log_event(db, task_id, "stage", {"stage": status}, NOW - 4, stage=status)


# ---- the mapping ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("state_", OPEN)
@pytest.mark.parametrize("phase", list(PHASE_ACTIVITY))
def test_each_state_and_phase_shows_its_existing_activity_or_nothing(inst, state_, phase):
    db, path = inst
    sleep_on(db)
    put(db, state_, phase)
    s = derive(db, path)
    expected = PHASE_ACTIVITY[phase] if state_ in WORKING else None
    if expected is None:          # paused, yielding, discover, between phases: nothing of sleep's own
        assert asleep(s) == [] and s["primary"]["activity"] == "resting"
        return
    p = s["primary"]
    assert p["activity"] == expected and p["subsystem"] == "sleep" and p["priority"] == "background"
    assert p["concept"] is None and p["since"] is None and p["detail"].startswith("Sleep: ")
    assert p["secondary"] == (["knowledge_consolidation"] if phase == "consolidate" else [])


def test_the_mapping_covers_every_phase_of_the_cycle_and_adds_no_word():
    assert aggregator.ACTIVITIES == WORDS and aggregator.RANK == RANKS
    contract = re.search(r"ACTIVITIES\s*=\s*Object\.freeze\(\[(.*?)\]\)", CONTRACTS.read_text(), re.S).group(1)
    assert tuple(re.findall(r"'([a-z_]+)'", contract)) == WORDS        # the browser's list is the same 20 words
    assert aggregator.SLEEP_ACTIVITY == {k: v for k, v in PHASE_ACTIVITY.items() if v}
    assert set(aggregator.SLEEP_ACTIVITY) | {"discover"} == set(cycle.PHASES) | {cycle.CLOSE_PHASE}
    assert set(aggregator.SLEEP_ACTIVITY.values()) <= set(WORDS)
    assert set(aggregator.SLEEP_WORKING) | {"paused", "yielding"} == set(cycle.OPEN)


def test_the_candidate_has_the_shape_of_every_other_source(inst):
    db, path = inst
    sleep_on(db)
    put(db, "running", "consolidate")
    with activity.track("generating", subsystem="reasoning", purpose="presence_scene"):
        s = derive(db, path)
    mine, other = asleep(s)[0], [c for c in s["activities"] if c["subsystem"] != "sleep"][0]
    assert set(mine) == set(other)
    assert mine["rank"] == aggregator.RANK["background"] and mine["progress"] is None and mine["step"] is None
    assert mine["task_id"] is None and mine["label"] is None and set(mine["secondary"]) <= set(aggregator.SECONDARY)


# ---- freshness: only while a slice holds the lease ------------------------------------------------------------------

@pytest.mark.parametrize("holder,lease", [("", None), (HOLDER, NOW - 1), (HOLDER, NOW)])
def test_between_slices_or_with_an_expired_lease_sleep_shows_nothing(inst, holder, lease):
    db, path = inst
    sleep_on(db)
    put(db, "running", "consolidate", holder=holder, lease=lease)
    s = derive(db, path)
    assert asleep(s) == [] and s["primary"]["activity"] == "resting"


def test_the_version_changes_with_the_phase_and_not_with_the_clock(inst):
    db, path = inst
    sleep_on(db)
    put(db, "running", "reflect")
    a, b = derive(db, path), derive(db, path, NOW + 1)
    assert a["version"] == b["version"]
    db.execute("UPDATE sleep_cycles SET phase='consolidate'")
    c = derive(db, path, NOW + 2)
    assert c["version"] != a["version"] and c["primary"]["activity"] == "consolidating"


# ---- the ranking ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("origin", ["console", "voice", "pocket"])
def test_the_owners_own_research_outranks_sleep(inst, origin):
    db, path = inst
    sleep_on(db)
    put(db, "running", "consolidate")
    task = orchestrator.submit(db, "When did the Zephyr compiler 4.2 ship?", NOW - 30, origin="console")
    run(db, task["id"], "reading", origin=origin)
    s = derive(db, path)
    assert s["primary"]["task_id"] == task["id"] and s["primary"]["priority"] == "foreground"
    assert [c["subsystem"] for c in s["activities"]][-1] == "sleep"


def test_a_voice_session_a_fresh_question_and_a_model_call_outrank_sleep(inst):
    from neuroscifi.voice import state as vstate
    db, path = inst
    sleep_on(db)
    put(db, "running", "improve")
    vstate.reset()
    try:
        vstate.update("s1", owner=True, mode="voice_text", session_active=True, mic_capturing=True)
        assert derive(db, path)["primary"]["activity"] == "listening"
    finally:
        vstate.reset()
    db.execute("INSERT INTO pending(kind,scope,question,created_at) VALUES('ask','web:research:x','May I?',?)",
               (NOW - 30,))
    assert derive(db, path)["primary"]["priority"] == "user_critical"
    db.execute("DELETE FROM pending")
    with activity.track("generating", subsystem="reasoning", purpose="presence_scene"):
        s = derive(db, path)
    assert s["primary"]["priority"] == "tool" and asleep(s) == [s["activities"][-1]]


def test_sleep_is_the_last_of_the_background_work_and_above_idle(inst):
    db, path = inst
    sleep_on(db)
    put(db, "running", "synthesise")
    bg = orchestrator.submit(db, "Okapi conservation status", NOW - 90, origin="curiosity")
    run(db, bg["id"], "reading")
    s = derive(db, path)
    assert s["primary"]["task_id"] == bg["id"]                       # background research of its own, not sleep
    assert [c["subsystem"] for c in s["activities"]] == ["web_cortex", "sleep"]
    db.execute("UPDATE web_tasks SET status='completed', finished_at=? WHERE id=?", (NOW - 600, bg["id"]))
    assert derive(db, path)["primary"]["subsystem"] == "sleep"       # alone, it leads over idle and resting


def test_a_yielding_cycle_leaves_the_owner_activity_alone(inst):
    db, path = inst
    sleep_on(db)
    task = orchestrator.submit(db, "When did the Zephyr compiler 4.2 ship?", NOW - 30, origin="console")
    run(db, task["id"], "reading")
    without = text(derive(db, path))
    put(db, "yielding", "consolidate")
    assert text(derive(db, path)) == without


# ---- the twin: nothing changes when sleep says nothing ---------------------------------------------------------------

def _baseline(db, path, **kw):
    """The state with no sleep at all: no setting, no cycle (what the aggregator returned before the source)."""
    return text(derive(db, path, **kw))


def test_sleep_off_with_a_working_cycle_is_byte_identical(inst):
    db, path = inst
    before = _baseline(db, path)
    sleep_on(db, enabled=False)
    put(db, "running", "consolidate")
    assert text(derive(db, path)) == before
    sleep_on(db)                                                      # the twin is not vacuous: on, it shows
    assert text(derive(db, path)) != before


def test_sleep_on_with_no_cycle_open_changes_nothing(inst):
    db, path = inst
    before = _baseline(db, path)
    sleep_on(db)
    assert text(derive(db, path)) == before
    assert json.loads(before)["primary"]["activity"] == "resting"   # the idle rule's own resting, as before


def test_absent_sleep_tables_skip_the_source(inst):
    db, path = inst
    before = _baseline(db, path)
    sleep_on(db)
    put(db, "running", "consolidate")
    db.execute("PRAGMA foreign_keys=OFF")
    for table in ("sleep_snapshots", "sleep_agenda", "sleep_steps", "sleep_cycles"):
        db.execute(f"DROP TABLE {table}")
    assert text(derive(db, path)) == before


@pytest.mark.parametrize("error", [sqlite3.OperationalError("no such table: sleep_cycles"),
                                   sqlite3.DatabaseError("database disk image is malformed"), ValueError("json")])
def test_an_unreadable_cycle_or_setting_skips_the_source(inst, monkeypatch, error):
    db, path = inst
    before = _baseline(db, path)
    sleep_on(db)
    put(db, "running", "consolidate")

    def fails(*a, **k):
        raise error
    current = cycle.current
    monkeypatch.setattr(cycle, "current", fails)
    assert text(derive(db, path)) == before
    monkeypatch.setattr(cycle, "current", current)
    monkeypatch.setattr(config, "load", fails)
    assert text(derive(db, path)) == before


def test_family_scope_never_sees_sleep(inst):
    db, path = inst
    mine = state.family_digest(db, "family-a")
    task = orchestrator.submit(db, "Zephyr compiler 4.2 notes", NOW - 30, origin="pocket", family=mine)
    run(db, task["id"], "reading")
    before = _baseline(db, path, family=mine)
    sleep_on(db)
    put(db, "running", "consolidate")
    assert text(derive(db, path, family=mine)) == before


# ---- a real cycle: the phase a slice writes is what the entity shows ------------------------------------------------

def test_a_real_slice_shows_each_phase_while_it_works_and_nothing_after(tmp_path, monkeypatch):
    t0 = 1_799_971_200.0 + 8 * 3600.0      # 08:00 UTC, inside the window below
    monkeypatch.setattr(aggregator, "_resource_level", lambda: "ok")
    monkeypatch.setattr(aggregator, "_starting", lambda db_path: [])
    monkeypatch.setattr(policy, "background_gate", lambda *a, **k: {"allowed": True, "reason": None, "why": None})
    path = tmp_path / "individual.sqlite"
    db = store.create(path, t0 - 86400 - 3600)
    seen = []

    def look(ctx):
        seen.append((ctx.step.phase, derive(ctx.db, path, ctx.now)["primary"]["activity"]))
        return {}
    work = [cycle.Step(phase, "look", "safe", look) for phase in cycle.PHASES]
    monkeypatch.setattr(cycle, "WORK", work)
    monkeypatch.setattr(cycle, "CLOSING", list(cycle.CLOSING[:3]) + [cycle.Step("close", "look", "safe", look)])
    try:
        config.save(db, config.SleepConfig(enabled=True, timezone="UTC",
                                           schedule=window.Schedule.daily(8 * 60, 10 * 60)), t0 - 3600, by="owner:test")
        out = cycle.advance(db, t0 + 60)
        assert out["state"] == "completed"
        assert seen == [(phase, PHASE_ACTIVITY[phase] or "resting") for phase in cycle.PHASES + ("close",)]
        assert derive(db, path, t0 + 120)["primary"]["subsystem"] != "sleep"      # closed: nothing of sleep's own
    finally:
        db.close()
