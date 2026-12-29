"""Schema 27, the data layer of Sleep (spec section 4): the four tables of a new individual and of an upgraded one, the
upgrade's one safety copy (store.SAFETY_COPY_LAST), the two guarantees the schema holds by itself (at most one open
cycle; at most one row per scheduled window), every CHECK, what a forget does to each table (forget_rules: sleep_*;
governance.purge_sleep), the `sleep` settings row through a restore (checkpoints.CARRIED_ROWS), and an individual on
which nothing of sleep was ever done holding no row of it."""
from contextlib import closing
import importlib.util
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import tarfile

import pytest

from neuroscifi.instance import checkpoints, evidence, governance, schema, store
from neuroscifi.webcortex import orchestrator, state

T0 = 1_800_000_000.0
TABLES = ("sleep_cycles", "sleep_steps", "sleep_agenda", "sleep_snapshots")
CYCLE, OTHER_CYCLE = "slc_" + "1" * 32, "slc_" + "2" * 32
ITEM, CHILD, KEPT_ITEM = "sla_" + "a" * 32, "sla_" + "b" * 32, "sla_" + "c" * 32
DIGEST = "0123456789abcdef"
UUID = "0f0e0d0c-0b0a-4908-8706-050403020100"                       # a task id of orchestrator.submit's shape
HEAD_26 = "a9e03be"          # main before the Sleep programme: schema 26


@pytest.fixture
def instance(tmp_path):
    path = tmp_path / "individual.sqlite"
    db = store.create(path, T0)
    try:
        yield db, path
    finally:
        db.close()


def insert(db, table, _verb="INSERT", **row):
    db.execute(f"{_verb} INTO {table}({','.join(row)}) VALUES({','.join('?' * len(row))})", tuple(row.values()))


def cycle(db, id=CYCLE, *, state="completed", trigger="schedule", start=T0, **over):
    row = {"id": id, "opened_at": start, "window_start": start, "window_end": start + 3600, "trigger": trigger,
           "state": state, "intensity": "standard", "budget": json.dumps({"tasks": 3})}
    if state not in schema.SLEEP_OPEN_STATES:
        row |= {"closed_at": start + 60, "close_reason": "missed" if state == "missed" else "work_done"}
    insert(db, "sleep_cycles", **(row | over))


def step(db, **over):
    insert(db, "sleep_steps", **({"cycle_id": CYCLE, "phase": "discover", "step": "submit.1", "state": "done",
                                  "started_at": T0 + 1, "finished_at": T0 + 2} | over))


def item(db, id=ITEM, **over):
    insert(db, "sleep_agenda", **({"id": id, "kind": "question", "ref": "knowledge:1", "subject_digest": DIGEST,
                                   "status": "submitted", "created_cycle": CYCLE, "last_cycle": CYCLE,
                                   "created_at": T0, "updated_at": T0} | over))


def snapshot(db, **over):
    insert(db, "sleep_snapshots", **({"day": "2027-01-15", "cycle_id": CYCLE, "created_at": T0,
                                      "record": json.dumps({"knowledge": 4})} | over))


def rows(db):
    return {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES}


def _at(monkeypatch, path, version):
    """A file at `version`, written by the software of that version, holding six readings (so it is not empty)."""
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:version])
        m.setattr(schema, "SCHEMA_VERSION", version)
        m.setattr(store, "SCHEMA_VERSION", version)
        db = store.create(path, T0)
        evidence.start_epoch(db, "desk", T0)
        for i in range(6):
            evidence.observe(db, {"id": f"e{i}", "epoch": "desk", "channel": ("camera", "word")[i % 2], "action": 0,
                                  "bit": i % 2, "root": ("cam-a", "ana")[i % 2]}, T0 + i)
        db.close()
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == version


def _copies_taken(monkeypatch):
    """The schema version of the file at each checkpoint taken from here on."""
    taken, create = [], checkpoints.create

    def watched(db, *args, **kwargs):
        taken.append(db.execute("PRAGMA user_version").fetchone()[0])
        return create(db, *args, **kwargs)
    monkeypatch.setattr(checkpoints, "create", watched)
    return taken


# ---- the version, the tables and the safety copy --------------------------------------------------------------------

def test_a_new_individual_holds_the_four_sleep_tables_empty(instance):
    """Version 27 added them; the version a new individual is at, and its safety copy's, are pinned by the newest
    migration's own test (tests/learning/test_learning_schema.py: 28)."""
    db, _ = instance
    assert schema.SCHEMA_VERSION == len(schema.MIGRATIONS) >= 27
    assert schema.MCS_LAST_VERSION == 26
    assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
    held = {n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'sleep%'")}
    assert held == set(TABLES)
    assert rows(db) == dict.fromkeys(TABLES, 0)
    indexes = {n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'sleep%'")}
    assert {"sleep_cycles_one_open", "sleep_cycles_one_per_window", "sleep_agenda_task", "sleep_agenda_subject",
            "sleep_agenda_status"} <= indexes
    assert "sleep_agenda" not in schema.MIGRATIONS[25] and "sleep_agenda(" in schema.MIGRATIONS[26]


def test_the_stop_check_reads_an_agenda_item_by_its_task_through_an_index(instance):
    db, _ = instance
    plan = " ".join(r[-1] for r in db.execute("EXPLAIN QUERY PLAN SELECT id FROM sleep_agenda WHERE task_id=?", ("t",)))
    assert "USING INDEX sleep_agenda_task" in plan


def test_a_file_at_26_takes_exactly_one_safety_copy_on_its_way_to_27(tmp_path, monkeypatch):
    path = tmp_path / "at26.sqlite"
    _at(monkeypatch, path, 26)
    taken = _copies_taken(monkeypatch)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION      # through 27, to 28
        assert taken == [26] and len(checkpoints.listing(db)) == 1
        assert checkpoints.verify(db, checkpoints.listing(db)[0]["id"], T0 + 20)["ok"]
        assert rows(db) == dict.fromkeys(TABLES, 0)
    finally:
        db.close()
    store.open_existing(path).close()                       # a second open takes none
    assert taken == [26]


@pytest.mark.parametrize("version", [21, 23, 25])
def test_an_older_file_takes_exactly_one_safety_copy_on_its_way_to_27(tmp_path, monkeypatch, version):
    path = tmp_path / f"at{version}.sqlite"
    _at(monkeypatch, path, version)
    taken = _copies_taken(monkeypatch)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert taken == [version] and len(checkpoints.listing(db)) == 1      # one copy, before the first migration
    finally:
        db.close()


def test_a_file_at_27_takes_no_safety_copy(tmp_path, monkeypatch):
    """As the software of schema 27 opened it (version 28 takes one: tests/learning/test_learning_schema.py)."""
    path = tmp_path / "at27.sqlite"
    _at(monkeypatch, path, 27)
    taken = _copies_taken(monkeypatch)
    monkeypatch.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:27])
    monkeypatch.setattr(schema, "SCHEMA_VERSION", 27)
    monkeypatch.setattr(store, "SCHEMA_VERSION", 27)
    monkeypatch.setattr(store, "SAFETY_COPY_LAST", 27)
    db = store.open_existing(path)
    try:
        assert taken == [] and checkpoints.listing(db) == []
    finally:
        db.close()


def test_the_software_of_schema_26_refuses_a_file_at_27_and_leaves_its_bytes(tmp_path, monkeypatch):
    """The tree before Sleep (git archive of HEAD_26, run in a subprocess through tests/mcs/_before.run, as
    tests/mcs/test_schema_26.py does for schema 25) opens a file this software made: the plain sentence, no change."""
    spec = importlib.util.spec_from_file_location("_before", Path(__file__).resolve().parents[1] / "mcs" / "_before.py")
    before = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(before)
    where = tmp_path / "head"
    where.mkdir()
    packed = subprocess.run(["git", "-C", str(before.ROOT), "archive", "--format=tar", HEAD_26, "src/neuroscifi"],
                            capture_output=True, check=True, timeout=120).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
        tar.extractall(where, filter="data")
    path = tmp_path / "at27.sqlite"
    _at(monkeypatch, path, 27)
    kept = path.read_bytes()
    (where / "open.py").write_text("import sys\nfrom neuroscifi.instance import store\n"
                                   "try:\n    store.open_existing(sys.argv[1])\nexcept Exception as e:\n    print(e)\n")
    said = before.run(where / "src", where, where / "open.py", path).stdout
    assert said.startswith("Instance schema 27 is newer than this software (26)"), said
    assert path.read_bytes() == kept


def test_the_statements_of_27_run_again_on_a_file_that_has_them_and_change_nothing(instance):
    db, path = instance
    before = sorted(db.execute("SELECT type, name, sql FROM sqlite_master"))
    with closing(sqlite3.connect(path)) as raw:
        raw.executescript("BEGIN IMMEDIATE;" + schema.MIGRATIONS[26] + ";COMMIT;")
        assert sorted(raw.execute("SELECT type, name, sql FROM sqlite_master")) == before


# ---- the two guarantees of the schema --------------------------------------------------------------------------------

@pytest.mark.parametrize("first, second", [(a, b) for a in schema.SLEEP_OPEN_STATES for b in schema.SLEEP_OPEN_STATES])
def test_at_most_one_cycle_is_open(instance, first, second):
    db, _ = instance
    cycle(db, state=first, trigger="manual")
    with pytest.raises(sqlite3.IntegrityError, match="one sleep cycle is open at a time"):
        cycle(db, OTHER_CYCLE, state=second, trigger="manual", start=T0 + 7200)
    assert rows(db)["sleep_cycles"] == 1


def test_a_new_cycle_opens_once_the_open_one_is_closed(instance):
    db, _ = instance
    cycle(db, state="running", holder="host:1:2", lease_until=T0 + 600)
    db.execute("UPDATE sleep_cycles SET state='completed', closed_at=?, close_reason='work_done', holder='', "
               "lease_until=NULL", (T0 + 100,))
    cycle(db, OTHER_CYCLE, state="running", start=T0 + 86400)
    with pytest.raises(sqlite3.IntegrityError):                       # and the closed one cannot open again
        db.execute("UPDATE sleep_cycles SET state='running', closed_at=NULL, close_reason='' WHERE id=?", (CYCLE,))


@pytest.mark.parametrize("state", ["completed", "missed", "running"])
def test_a_scheduled_window_has_one_row_at_most(instance, state):
    """A window that ran (open or closed) or was missed is never opened or recorded again; a manual cycle may start at
    the same instant, as can a scheduled one for another window."""
    db, _ = instance
    cycle(db, state=state)
    for again in ("completed", "missed", "running"):
        with pytest.raises(sqlite3.IntegrityError):
            cycle(db, OTHER_CYCLE, state=again)
    cycle(db, OTHER_CYCLE, state="completed", trigger="manual")
    cycle(db, "slc_" + "3" * 32, state="missed", start=T0 + 86400)
    assert rows(db)["sleep_cycles"] == 3


def _cycles(db):
    return db.execute("SELECT rowid, id, state, window_start, budget FROM sleep_cycles ORDER BY rowid").fetchall()


def test_a_replace_never_deletes_the_open_cycle_a_windows_row_or_a_fixed_budget(instance):
    """The review's probes (S1B1_REVIEW M1): an INSERT OR REPLACE of a second open cycle, one over a window's `missed`
    row, one of the same id with another budget, one over a rowid, an upsert, and an UPDATE OR REPLACE that would open
    a second cycle, take another's window or id: each refused; the rows, the budget and the step ledger as they were."""
    db, _ = instance
    cycle(db, state="running", holder="host:1:2", lease_until=T0 + 600)
    step(db)
    cycle(db, OTHER_CYCLE, state="missed", start=T0 - 86400)
    closed = "slc_" + "3" * 32
    cycle(db, closed, state="completed", start=T0 - 2 * 86400)
    held, steps = _cycles(db), db.execute("SELECT * FROM sleep_steps").fetchall()
    probes = [
        ("one sleep cycle is open at a time",
         lambda: cycle(db, "slc_" + "4" * 32, state="running", trigger="manual", start=T0 + 7200, _verb="REPLACE")),
        ("a scheduled window has one sleep cycle row",
         lambda: cycle(db, "slc_" + "4" * 32, state="missed", start=T0 - 86400, _verb="INSERT OR REPLACE")),
        ("never written twice",
         lambda: cycle(db, state="running", holder="host:1:2", lease_until=T0 + 600,
                       budget=json.dumps({"tasks": 999}), _verb="INSERT OR REPLACE")),
        ("never written twice",
         lambda: cycle(db, "slc_" + "4" * 32, state="completed", trigger="manual", start=T0 + 7200, rowid=1,
                       _verb="INSERT OR REPLACE")),
        ("never written twice",
         lambda: db.execute("INSERT INTO sleep_cycles(id,opened_at,window_start,window_end,trigger,state,intensity,"
                            "budget,holder,lease_until) VALUES(?,?,?,?,'schedule','running','standard',?,'h',?) "
                            "ON CONFLICT(id) DO UPDATE SET budget=excluded.budget",
                            (CYCLE, T0, T0, T0 + 3600, json.dumps({"tasks": 999}), T0 + 600))),
        ("one sleep cycle is open at a time",
         lambda: db.execute("UPDATE OR REPLACE sleep_cycles SET state='running', closed_at=NULL, close_reason='' "
                            "WHERE id=?", (closed,))),
        ("a scheduled window has one sleep cycle row",
         lambda: db.execute("UPDATE OR REPLACE sleep_cycles SET window_start=?, window_end=? WHERE id=?",
                            (T0, T0 + 1, closed))),
        ("never written twice", lambda: db.execute("UPDATE OR REPLACE sleep_cycles SET id=? WHERE id=?",
                                                   (CYCLE, closed))),
        ("never written twice", lambda: db.execute("UPDATE OR REPLACE sleep_cycles SET rowid=1 WHERE id=?",
                                                   (closed,))),
    ]
    for said, probe in probes:
        with pytest.raises(sqlite3.IntegrityError, match=said):
            probe()
        assert _cycles(db) == held and db.execute("SELECT * FROM sleep_steps").fetchall() == steps
    assert json.loads(db.execute("SELECT budget FROM sleep_cycles WHERE id=?", (CYCLE,)).fetchone()[0]) == {"tasks": 3}


@pytest.mark.parametrize("table", ["sleep_steps", "sleep_agenda", "sleep_snapshots"])
def test_a_step_an_agenda_item_and_a_days_snapshot_are_written_once(instance, table):
    """A second INSERT (or REPLACE) of a key or a rowid a row holds, and an UPDATE (OR REPLACE) of a row's key or rowid,
    are refused; an UPDATE of anything else stays possible (a step ends, an item moves on, the scrub rewrites a
    snapshot's record: a day's snapshot is inserted once and may be rewritten in place)."""
    db, _ = instance
    cycle(db)
    write, key, other, fresh, column, value = {
        "sleep_steps": (step, "step", "submit.2", "submit.3", "result", json.dumps({"n": 2})),
        "sleep_agenda": (item, "id", KEPT_ITEM, "sla_" + "d" * 32, "status", "deferred"),
        "sleep_snapshots": (snapshot, "day", "2027-01-16", "2027-01-17", "record", json.dumps({"knowledge": 5}))}[table]
    write(db)
    write(db, **{key: other})
    held = db.execute(f"SELECT rowid, * FROM {table} ORDER BY rowid").fetchall()
    first, second = held[0][0], held[1][0]
    for probe in (lambda: write(db), lambda: write(db, _verb="INSERT OR REPLACE"),
                  lambda: write(db, _verb="REPLACE", **{column: value}),
                  lambda: write(db, _verb="INSERT OR REPLACE", rowid=first, **{key: fresh}),
                  lambda: db.execute(f"UPDATE OR REPLACE {table} SET {key}=? WHERE rowid=?", (other, first)),
                  lambda: db.execute(f"UPDATE {table} SET {key}=? WHERE rowid=?", (fresh, first)),
                  lambda: db.execute(f"UPDATE {table} SET rowid=? WHERE rowid=?", (second + 5, first))):
        with pytest.raises(sqlite3.IntegrityError, match="never written twice"):
            probe()
        assert db.execute(f"SELECT rowid, * FROM {table} ORDER BY rowid").fetchall() == held
    db.execute(f"UPDATE {table} SET {column}=? WHERE rowid=?", (value, first))


# ---- every CHECK refuses a bad value ---------------------------------------------------------------------------------

BAD = [
    ("sleep_cycles", {"id": "slc_123"}), ("sleep_cycles", {"id": "sla_" + "1" * 32}),
    ("sleep_cycles", {"trigger": "owner"}), ("sleep_cycles", {"state": "sleeping"}),
    ("sleep_cycles", {"intensity": "heavy"}), ("sleep_cycles", {"request": "stop", "request_by": "owner:cli",
                                                                "request_at": T0}),
    ("sleep_cycles", {"request": "pause"}),                                     # a request says who and when
    ("sleep_cycles", {"request_by": "Owner CLI", "request": "pause", "request_at": T0}),
    ("sleep_cycles", {"phase": "Discover"}), ("sleep_cycles", {"close_reason": "done because"}),
    ("sleep_cycles", {"budget": "[]"}), ("sleep_cycles", {"budget": "{"}), ("sleep_cycles", {"spent": "1"}),
    ("sleep_cycles", {"report": "[1]"}), ("sleep_cycles", {"window_end": T0}), ("sleep_cycles", {"opened_at": "x"}),
    ("sleep_cycles", {"holder": "host:1:2"}),                                   # a holder without a lease ...
    ("sleep_cycles", {"closed_at": None}),                                      # ... a closed cycle with no time
    ("sleep_cycles", {"close_reason": ""}),
    ("sleep_cycles", {"state": "running", "closed_at": T0, "close_reason": "work_done"}),  # open, yet closed
    ("sleep_steps", {"state": "running"}), ("sleep_steps", {"phase": ""}), ("sleep_steps", {"step": "Submit"}),
    ("sleep_steps", {"reason": "no reason"}), ("sleep_steps", {"tries": -1}), ("sleep_steps", {"tries": 1.5}),
    ("sleep_steps", {"finished_at": None}), ("sleep_steps", {"state": "started"}), ("sleep_steps", {"result": "[]"}),
    ("sleep_steps", {"cycle_id": OTHER_CYCLE}),                                 # a cycle that does not exist
    ("sleep_agenda", {"id": "sla_x"}), ("sleep_agenda", {"kind": "guess"}), ("sleep_agenda", {"status": "done"}),
    ("sleep_agenda", {"ref": "Who maintains the registry?"}), ("sleep_agenda", {"ref": "pending:3"}),
    ("sleep_agenda", {"ref": "knowledge:"}), ("sleep_agenda", {"ref": ":1"}),
    ("sleep_agenda", {"subject_digest": "the registry"}), ("sleep_agenda", {"subject_digest": "abc"}),
    ("sleep_agenda", {"attempts": -1}), ("sleep_agenda", {"created_cycle": "c1"}),
    ("sleep_agenda", {"last_cycle": None}), ("sleep_agenda", {"parent": "sla_" + "f" * 32}),   # no such item
    ("sleep_agenda", {"task_id": ""}), ("sleep_agenda", {"updated_at": T0 - 1}),
    ("sleep_snapshots", {"day": "2027-02-30"}), ("sleep_snapshots", {"day": "15.01.2027"}),
    ("sleep_snapshots", {"day": "2027-1-15"}), ("sleep_snapshots", {"cycle_id": "slc_"}),
    ("sleep_snapshots", {"record": "[]"}), ("sleep_snapshots", {"created_at": None}),
    # L1: a reference of its table's id shape only (review S1B1 L1)
    *(("sleep_agenda", {"ref": ref}) for ref in (
        "knowledge:abc", "knowledge:1 ", " knowledge:1", "knowledge:\n1", "knowledge:01", "knowledge:0",
        "knowledge:-1", "knowledge:" + "1" * 20, "Knowledge:1", "task:t-11", "task:" + UUID.upper(), "task:" + UUID[:-1],
        "task:" + UUID + "0", "task:" + UUID.replace("-", ""), "claim:c-9", "claim:" + "a" * 23, "claim:" + "A" * 24,
        "claim:" + "a" * 25, "feedback:1.5", "opportunity:1", "opportunity:go_" + "0F" * 16, "opportunity:go_" + "0" * 31,
        "opportunity:gs_" + "0f" * 16)),
    # L2: subject_digest is exactly 16 lowercase hex
    ("sleep_agenda", {"subject_digest": "0" * 64}), ("sleep_agenda", {"subject_digest": "0" * 17}),
    ("sleep_agenda", {"subject_digest": DIGEST.upper()}),
    # L3: a `missed` row is empty, and `missed` is its close reason only
    ("sleep_cycles", {"state": "missed", "phase": "discover"}), ("sleep_cycles", {"state": "missed", "report": '{"n":1}'}),
    ("sleep_cycles", {"state": "missed", "close_reason": "work_done"}), ("sleep_cycles", {"close_reason": "missed"}),
    # L4: times move forward on a row
    ("sleep_cycles", {"closed_at": T0 + 86400 - 1}),
    ("sleep_cycles", {"request": "pause", "request_by": "owner:cli", "request_at": T0 + 86400 - 1}),
    ("sleep_steps", {"finished_at": T0}),
    # L5: a cap on every JSON value; 5(b): none names an imagined record or an artifact
    ("sleep_cycles", {"report": json.dumps({"x": "a" * 262144})}), ("sleep_cycles", {"spent": json.dumps({"x": "a" * 65536})}),
    ("sleep_cycles", {"budget": json.dumps({"x": "a" * 65536})}), ("sleep_steps", {"result": json.dumps({"x": "a" * 65536})}),
    ("sleep_snapshots", {"record": json.dumps({"x": "a" * 262144})}), ("sleep_cycles", {"report": b'{"n":1}'}),
    ("sleep_cycles", {"report": json.dumps({"r": "imagined:" + "0" * 32})}),
    ("sleep_cycles", {"report": json.dumps({"artifact-" + "0" * 32: 1})}),
    ("sleep_steps", {"result": json.dumps({"r": ["Imagined:x"]})}),
    ("sleep_steps", {"result": json.dumps({"r": "artifact-1"})}),
    ("sleep_snapshots", {"record": json.dumps({"r": "IMAGINED:x"})}),
    ("sleep_snapshots", {"record": json.dumps({"r": "see artifact-9"})}),
]


WRITERS = {"sleep_cycles": lambda db, **o: cycle(db, **({"id": OTHER_CYCLE, "start": T0 + 86400} | o)),
           "sleep_steps": step, "sleep_agenda": item, "sleep_snapshots": snapshot}


@pytest.mark.parametrize("table, bad", BAD, ids=[f"{n}-{t}-{'-'.join(b)}" for n, (t, b) in enumerate(BAD)])
def test_every_check_refuses_a_bad_value(instance, table, bad):
    db, _ = instance
    cycle(db)
    WRITERS[table](db)                                                  # the row as it is: accepted
    db.execute(f"DELETE FROM {table} WHERE rowid=(SELECT max(rowid) FROM {table})")
    with pytest.raises(sqlite3.IntegrityError):
        WRITERS[table](db, **bad)


def test_every_reference_shape_a_missed_row_and_a_value_at_its_cap_are_accepted(instance):
    db, _ = instance
    cycle(db)
    refs = ("knowledge:1", "hypothesis:22", "prediction:9223372036854775807", "feedback:7", "claim:" + "0a" * 12,
            "task:" + UUID, "opportunity:go_" + "0f" * 16)
    for n, ref in enumerate(refs):
        item(db, f"sla_{n:032x}", ref=ref)
    big, small = ('{"x":"' + "a" * (cap - 8) + '"}' for cap in (262144, 65536))
    assert (len(big), len(small)) == (262144, 65536)
    cycle(db, OTHER_CYCLE, start=T0 + 86400, report=big, spent=small, budget=small)
    step(db, result=small)
    snapshot(db, record=big)
    cycle(db, "slc_" + "3" * 32, state="missed", start=T0 + 2 * 86400, opened_at=T0 + 3 * 86400,
          closed_at=T0 + 3 * 86400)                                   # recorded later: opened = closed = then
    assert rows(db) == {"sleep_cycles": 3, "sleep_steps": 1, "sleep_agenda": len(refs), "sleep_snapshots": 1}


def test_a_cycles_budget_is_fixed_when_it_opens(instance):
    db, _ = instance
    cycle(db, state="running")
    with pytest.raises(sqlite3.IntegrityError, match="budget is fixed"):
        db.execute("UPDATE sleep_cycles SET budget='{\"tasks\": 9}'")
    db.execute("UPDATE sleep_cycles SET spent='{\"tasks\": 1}', phase='discover'")


# ---- what a forget does --------------------------------------------------------------------------------------------

def _research(db, objective):
    state.set_config(db, {"enabled": True}, T0)
    return orchestrator.submit(db, objective, T0, mode="fact_verification", origin="cli")["id"]


def test_an_agenda_item_on_forgotten_research_goes_live_and_restored(instance, tmp_path):
    """An item standing on the forgotten task (`ref`) and one whose submission made it (`task_id`) go; the item one of
    them led to stays and loses the link; an item on research still held stays; in the live file and in the restore of
    an archive taken before the forget."""
    db, path = instance
    gone, held = _research(db, "Who maintains the okapi registry?"), _research(db, "When was the quokka index made?")
    cycle(db)
    item(db, ref=f"task:{gone}")
    item(db, "sla_" + "d" * 32, ref=f"task:{held}", task_id=gone)
    item(db, CHILD, ref=f"task:{held}", parent=ITEM)
    item(db, KEPT_ITEM, ref=f"task:{held}", task_id=held)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 5)

    effects = governance.forget_research(db, gone, T0 + 10)["effects"]
    assert effects["sleep"]["agenda_removed"] == 2
    kept = {i: p for i, p in db.execute("SELECT id, parent FROM sleep_agenda")}
    assert kept == {CHILD: None, KEPT_ITEM: None}

    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 20)
    with closing(store.connect(tmp_path / "restored.sqlite")) as copy:
        assert {i: p for i, p in copy.execute("SELECT id, parent FROM sleep_agenda")} == kept


def test_a_forgotten_tasks_id_leaves_step_results_reports_and_snapshots_live_and_restored(instance, tmp_path):
    db, path = instance
    gone, held = _research(db, "Who maintains the okapi registry?"), _research(db, "When was the quokka index made?")
    cycle(db, report=json.dumps({"close": "work_done", "tasks": [f"task:{gone}", f"task:{held}"], "submitted": 2,
                                 "agenda": [ITEM], "by_task": {f"task:{gone}": 1, f"task:{held}": 1}}))
    step(db, result=json.dumps({"task": f"task:{gone}", "item": ITEM, "count": 1}))
    step(db, step="submit.2", result=json.dumps({"task": f"task:{held}", "item": KEPT_ITEM, "count": 1}))
    item(db, ref=f"task:{gone}")
    item(db, KEPT_ITEM, ref=f"task:{held}")
    snapshot(db, record=json.dumps({"tasks": {"done": [f"task:{gone}", f"task:{held}"]}, "knowledge": 4}))
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 5)
    secret = gone

    effects = governance.forget_research(db, gone, T0 + 10)["effects"]
    assert effects["sleep"] == {"agenda_removed": 1, "steps": 1, "cycles": 1, "snapshots": 1}
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 20)
    with closing(store.connect(tmp_path / "restored.sqlite")) as copy:
        for each in (db, copy):
            assert json.loads(each.execute("SELECT report FROM sleep_cycles").fetchone()[0]) == {
                "close": "work_done", "tasks": [f"task:{held}"], "submitted": 2, "agenda": [],
                "by_task": {f"task:{held}": 1}}
            assert [json.loads(r) for (r,) in each.execute("SELECT result FROM sleep_steps ORDER BY step")] == [
                {"count": 1}, {"task": f"task:{held}", "item": KEPT_ITEM, "count": 1}]
            assert json.loads(each.execute("SELECT record FROM sleep_snapshots").fetchone()[0]) == {
                "tasks": {"done": [f"task:{held}"]}, "knowledge": 4}
            for table in TABLES:
                assert not any(secret in str(v) for r in each.execute(f"SELECT * FROM {table}") for v in r), table


def test_the_scrub_reads_every_kind_of_reference_and_keeps_what_is_not_one(instance):
    """Each kind of SLEEP_REF_TABLES is looked up in its own table (an integer id, or a claim's and a task's text id);
    an agenda id goes when its item went; a word, a number, a kind the sleep tables do not reference and a value of
    another shape stay."""
    db, _ = instance
    held = _research(db, "When was the quokka index made?")
    cycle(db)
    item(db, ref="knowledge:999")                                       # stands on a record not held
    item(db, CHILD, ref=f"task:{held}", parent=ITEM)
    gone_refs = ["knowledge:999", "hypothesis:7", "prediction:8", "claim:" + "c" * 24, "feedback:10", "task:" + UUID,
                 "knowledge:0999", "knowledge:" + "9" * 30, "knowledge:" + "9" * 5000, ITEM]
    kept_refs = [f"task:{held}", CHILD, "work_done", "pending:3", "knowledge:x1", "knowledge:²", "task:t-11",
                 "claim:c-9", "12", CYCLE]
    report = {"refs": gone_refs + kept_refs, "n": 3, "on": True, "none": None,
              "nested": [{"ref": "hypothesis:7", "keep": "work_done"}, [ITEM, CHILD]],
              **{ref: 1 for ref in gone_refs}, "stays": 1}
    db.execute("UPDATE sleep_cycles SET report=?", (json.dumps(report),))
    with store.write(db):
        out = governance.purge_sleep(db)
    assert out == {"agenda_removed": 1, "cycles": 1}
    assert [i for (i,) in db.execute("SELECT id FROM sleep_agenda")] == [CHILD]
    assert db.execute("SELECT parent FROM sleep_agenda").fetchone()[0] is None
    assert json.loads(db.execute("SELECT report FROM sleep_cycles").fetchone()[0]) == {
        "refs": kept_refs, "n": 3, "on": True, "none": None, "nested": [{"keep": "work_done"}, [CHILD]], "stays": 1}
    with store.write(db):
        assert governance.purge_sleep(db) == {}                         # a second pass finds nothing


def test_the_scrub_fails_safe_on_a_reference_inside_other_text(instance):
    """The review's misses (S1B1_REVIEW M2): a reference to the forgotten task inside a sentence, in another case, after
    a space, in a key, goes; the same around a task still held stays. A bare uuid goes too when no task holds it
    (S1R_CODE_1 N3; more in test_sleep_review2.py)."""
    db, _ = instance
    gone, held = _research(db, "Who maintains the okapi registry?"), _research(db, "When was the quokka index made?")
    said = [f"submitted task:{gone}", f"Task:{gone}", f" task:{gone}", f"TASK:{gone.upper()}", f"x-task:{gone}-y"]
    cycle(db, report=json.dumps({"said": said + [f"submitted task:{held}", "task:skipped"],
                                 "keys": {f"about task:{gone}": 1, f"task:{held}": 2},
                                 "deep": [[{"k": f"see Task:{gone}"}]], "bare": gone}))
    effects = governance.forget_research(db, gone, T0 + 10)["effects"]
    assert effects["sleep"] == {"cycles": 1}
    assert json.loads(db.execute("SELECT report FROM sleep_cycles").fetchone()[0]) == {
        "said": [f"submitted task:{held}", "task:skipped"], "keys": {f"task:{held}": 2}, "deep": [[{}]]}


def test_the_scrub_keeps_fixed_words_shaped_like_a_reference(instance):
    """The review's false positive (S1B1_REVIEW M2), with nothing forgotten: nothing is lost; a reference of the right
    shape to a record that is not held is still removed, whatever it stands next to."""
    db, _ = instance
    probe = {"by_status": {"knowledge:accepted": 3}, "phase_words": ["task:skipped", "work_done"]}
    cycle(db, report=json.dumps(probe))
    with store.write(db):
        assert governance.purge_sleep(db) == {}
    assert json.loads(db.execute("SELECT report FROM sleep_cycles").fetchone()[0]) == probe
    db.execute("UPDATE sleep_cycles SET report=?", (json.dumps(probe | {"r": "knowledge:5", "knowledge:5": 1}),))
    with store.write(db):
        assert governance.purge_sleep(db) == {"cycles": 1}
    assert json.loads(db.execute("SELECT report FROM sleep_cycles").fetchone()[0]) == probe


def test_a_value_the_scrub_cannot_read_or_rewrite_never_blocks_a_forget(instance):
    """The review's probe (S1B1_REVIEW M3): a report nested 995 levels deep (SQLite reads it as valid JSON) no longer
    blocks the forget; nor does a step result whose rewrite would be longer than its cap (1e5 is written 100000.0).
    Each becomes {} (the forget wins) and is counted."""
    db, _ = instance
    gone = _research(db, "Who maintains the okapi registry?")
    deep = '{"a":' * 995 + json.dumps(f"task:{gone}") + "}" * 995
    assert db.execute("SELECT json_valid(?)", (deep,)).fetchone()[0] == 1
    cycle(db, report=deep)
    near = '{"n":[' + ",".join(["1e5"] * 15000) + f'],"t":"task:{gone}"}}'
    assert len(near) <= 65536 < len(json.dumps(json.loads(near), separators=(",", ":")))
    step(db, result=near)
    effects = governance.forget_research(db, gone, T0 + 10)["effects"]
    assert effects["sleep"] == {"cycles": 1, "steps": 1, "unreadable": 2}
    assert db.execute("SELECT count(*) FROM web_tasks WHERE id=?", (gone,)).fetchone()[0] == 0
    assert db.execute("SELECT report FROM sleep_cycles").fetchone()[0] == "{}"
    assert db.execute("SELECT result FROM sleep_steps").fetchone()[0] == "{}"


# ---- the settings row through a restore ----------------------------------------------------------------------------

def _sleep_row(db):
    row = db.execute("SELECT value FROM meta WHERE key='sleep'").fetchone()
    return row and row[0]


def test_the_sleep_settings_row_is_carried_through_a_restore(instance, tmp_path):
    """The copy gets the live file's row (the owner's current choice), not the archive's; a row the live file no
    longer holds leaves the copy; a live row that is not a JSON object leaves it too (no row reads as sleep off) and
    the result says so in plain words."""
    db, path = instance
    archived = json.dumps({"enabled": True, "start": "01:00"})
    with store.write(db):
        db.execute("INSERT INTO meta(key,value) VALUES('sleep',?)", (archived,))
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 5)
    for n, (live, expected) in enumerate([(json.dumps({"enabled": False, "start": "02:30"}), "live"),
                                          (None, None), ("not json", None), ('"a string"', None)]):
        with store.write(db):
            db.execute("DELETE FROM meta WHERE key='sleep'")
            if live is not None:
                db.execute("INSERT INTO meta(key,value) VALUES('sleep',?)", (live,))
        out = checkpoints.restore(db, archive["id"], tmp_path / f"restored{n}.sqlite", T0 + 6 + n)
        with closing(store.connect(tmp_path / f"restored{n}.sqlite")) as copy:
            assert _sleep_row(copy) == (live if expected == "live" else None), live
        damaged = live is not None and expected is None
        assert any("sleep settings" in w for w in out.get("settings_warnings") or []) == damaged, out


# ---- nothing of sleep where it was never used -------------------------------------------------------------------------

def test_an_individual_that_never_slept_holds_no_sleep_row(instance, tmp_path):
    """Readings, research, a forget, a sweep, a checkpoint and its restore: no row in any sleep table, no `sleep`
    settings row and no sleep effect in the deletion log."""
    db, path = instance
    evidence.start_epoch(db, "desk", T0)
    evidence.observe(db, {"id": "e1", "epoch": "desk", "channel": "word", "action": 0, "bit": 1, "root": "ana"}, T0)
    task = _research(db, "Who maintains the okapi registry?")
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 5)
    effects = governance.forget_research(db, task, T0 + 10)["effects"]
    governance.sweep(db, T0 + 20)
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 30)
    assert "sleep" not in effects
    with closing(store.connect(tmp_path / "restored.sqlite")) as copy:
        for each in (db, copy):
            assert rows(each) == dict.fromkeys(TABLES, 0)
            assert _sleep_row(each) is None
            assert not any('"sleep"' in e for (e,) in each.execute("SELECT effects FROM deletion_log"))
