"""The review's second-round points on the ledger (mcs/ledger.py, mcs/lineage.py), each pinned:

a. a failure that took the caller's whole transaction is raised, and no later write of the ledger runs outside it;
b. a database error is logged with SQLite's name and message, and never with a reading or a name;
c. every figure score() and prequential() return is valid JSON (None, never NaN or infinity);
d. a question answered, or withdrawn, while nothing observed is closed by the retention as void, not expired;
e. the retention runs at every sweep, whatever the setting, and with no MCS row the sweep does what it did;
f. a reading.next record is never issued after it was settled, and says when a time is a consolidation time;
g. the public names the ledger reads (lineage.epoch_live, scope_live, reading_held; evolution.settled_predictions)."""
import ast
import inspect
import json
import logging
import random
import sqlite3

import pytest

from neuroscifi.instance import evidence, executive, governance, store
from neuroscifi.mcs import contracts, ledger, lineage
from neuroscifi.webcortex import evolution
from _ledger_world import DAY, PARTNER, T0, World, create, prediction, rows


@pytest.fixture
def remounted(tmp_path):
    """desk taught and its partner remounted, nothing decided yet."""
    db = create(tmp_path / "on.sqlite", observe=True)
    w = World(db)
    evidence.start_epoch(db, "desk", T0)
    w.rounds("desk", 12)
    w.rounds("desk", 6, partner=1)
    try:
        yield db
    finally:
        db.close()


# ---- a. a failure that took the whole transaction --------------------------------------------------------------------

def test_an_interrupt_inside_the_ledger_is_raised_and_nothing_is_written_after_it(remounted, monkeypatch, caplog):
    """The reviewer's probe (rv_1b/bin/fail.py, interrupt_in_ledger): SQLITE_INTERRUPT rolls the whole transaction
    back. The decision raises, as from any statement of the executive's; no warning says the result is unchanged; the
    retention does not run on (outside every transaction); the file holds what it held before the decision."""
    db = remounted
    before = {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in
              ("pending", "decisions", "mcs_predictions", "mcs_refs")}
    retained = []
    monkeypatch.setattr(lineage, "retain", lambda *a, **k: retained.append(db.in_transaction) or {})
    armed = {"on": False}
    db.set_trace_callback(lambda s: armed.__setitem__("on", armed["on"] or s.startswith("INSERT INTO mcs_predictions")))
    db.set_progress_handler(lambda: 1 if armed["on"] else 0, 1)
    with caplog.at_level(logging.WARNING), pytest.raises(sqlite3.Error):
        executive.decide(db, "desk", T0 + 100, record=True)
    db.set_progress_handler(None, 0)
    db.set_trace_callback(None)
    assert retained == [] and not db.in_transaction
    assert not any("unchanged" in r.getMessage() for r in caplog.records)
    assert {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in before} == before


def test_guarded_raises_only_when_the_transaction_is_gone(remounted):
    db = remounted
    db.execute("BEGIN")
    with ledger._guarded(db, "a write that fails inside a transaction"):
        raise RuntimeError("kept inside")           # the transaction stands: undone, logged, swallowed
    assert db.in_transaction
    db.execute("ROLLBACK")
    db.execute("BEGIN")
    with pytest.raises(RuntimeError, match="lost"):
        with ledger._guarded(db, "a write whose transaction went"):
            db.execute("ROLLBACK")
            raise RuntimeError("lost")
    assert not db.in_transaction


# ---- b. the warning names a database error, never a reading ----------------------------------------------------------

def test_a_database_error_is_logged_with_its_sqlite_name_and_message_and_no_name(remounted, caplog):
    db = remounted
    db.execute("CREATE TEMP TRIGGER no_mcs BEFORE INSERT ON main.mcs_predictions "
               "BEGIN SELECT RAISE(ABORT, 'the disk refused it'); END")
    with caplog.at_level(logging.WARNING):
        out = executive.decide(db, "desk", T0 + 100, record=True)
    assert out["decision"] == "ask" and rows(db) == []
    logged = " | ".join(r.getMessage() for r in caplog.records)
    assert "IntegrityError SQLITE_CONSTRAINT_TRIGGER: the disk refused it" in logged
    assert PARTNER.lower() not in logged.lower() and "desk" not in logged


def test_a_refused_row_logs_the_database_s_fixed_words_only(remounted, monkeypatch, caplog):
    """A row the triggers refuse (a word outside the contracts): the message is the trigger's fixed sentence."""
    monkeypatch.setattr(ledger, "_VERSION", "v2")
    with caplog.at_level(logging.WARNING):
        executive.decide(remounted, "desk", T0 + 100, record=True)
    logged = " | ".join(r.getMessage() for r in caplog.records)
    assert "names a stored family, an owner question and the fixed words" in logged
    assert PARTNER.lower() not in logged.lower()


def test_described_names_non_database_errors_by_type_only():
    assert ledger.described(ValueError(f"a reading of {PARTNER}")) == "ValueError"


# ---- c. valid JSON, whatever the outcomes ----------------------------------------------------------------------------

def _record(p, y, family="change.alarm", i=0):
    return ledger.Settled(f"r{i}", family, None, T0, {"p": p}, "beliefs.detect_change", "v1", "owner_answer",
                          {"value": y}, "owner", T0 + 1, {})


@pytest.mark.parametrize("case", ["all ones", "all zeros", "all at one half", "certain and right", "certain and wrong",
                                  "none asserted", "random"])
def test_every_figure_of_score_is_valid_json(case):
    rng = random.Random(case)
    n = 25
    p, y = {"all ones": ([.9] * n, [1] * n), "all zeros": ([.9] * n, [0] * n), "all at one half": ([.5] * n, [1, 0] * 12 + [1]),
            "certain and right": ([1.0] * n, [1] * n), "certain and wrong": ([0.0] * n, [1] * n),
            "none asserted": ([.1] * n, [0] * n),
            "random": ([rng.random() for _ in range(n)], [rng.randrange(2) for _ in range(n)])}[case]
    out = ledger.score(_record(a, b, i=i) for i, (a, b) in enumerate(zip(p, y)))
    text = json.dumps(out, allow_nan=False)                         # raises on NaN or infinity
    assert "brier" in out
    if case in ("all ones", "all zeros", "certain and right", "certain and wrong", "none asserted"):
        assert out["skill"] == {"value": None, "interval": None, "n": n}       # undefined: every outcome the same
    assert "NaN" not in text and "Infinity" not in text


def test_every_figure_of_reading_next_and_prequential_is_valid_json(tmp_path):
    db = create(tmp_path / "r.sqlite", observe=False)
    try:
        evidence.start_epoch(db, "desk", T0)
        for n in range(1, 61):
            evidence.observe(db, {"id": f"d{n}", "epoch": "desk", "channel": "word", "action": 0, "bit": 1,
                                  "root": "ana"}, T0 + n)
        json.dumps(ledger.prequential(db, "desk"), allow_nan=False)
        json.dumps(ledger.score(ledger.settled(db, "reading.next")), allow_nan=False)
        assert ledger.score([]) == {"family": None, "n": 0, "own_pipeline": False, "status": contracts.NOT_ENOUGH}
    finally:
        db.close()


# ---- d. answered while nothing observed: void ------------------------------------------------------------------------

def test_a_question_answered_while_the_setting_was_off_is_closed_void_and_one_that_ran_out_expired(tmp_path):
    db = create(tmp_path / "d.sqlite", observe=True)
    try:
        w = World(db)
        answered = w.remounted()["pending_id"]
        ran_out = w.returned()["pending_id"]
        store.set_config(db, {"mcs_observe": False}, T0 + 300)
        executive.resolve(db, answered, "yes, remounted", T0 + 301, confirm=True)       # the ledger does not see it
        executive.decide(db, "tomorrow", T0 + 8 * DAY, record=True)                     # closes the other: expired
        assert prediction(db, answered)["status"] == prediction(db, ran_out)["status"] == "open"
        due = T0 + 200 + executive.QUESTION_TTL_SECONDS
        assert lineage.retain(db, due + 30 * DAY + 1) == {"void": 1, "expired": 1}
        assert (prediction(db, answered)["status"], prediction(db, ran_out)["status"]) == ("void", "expired")
        assert prediction(db, answered)["outcome"] is None
    finally:
        db.close()


# ---- e. the sweep's retention, whatever the setting ------------------------------------------------------------------

def test_the_sweep_applies_the_retention_with_the_setting_off(tmp_path):
    db = create(tmp_path / "e.sqlite", observe=True)
    try:
        w = World(db)
        asked = w.remounted()["pending_id"]
        executive.resolve(db, asked, "yes", T0 + 101, confirm=True)
        store.set_config(db, {"mcs_observe": False}, T0 + 102)
        out = governance.sweep(db, T0 + 101 + 400 * DAY)
        assert "mcs_retained" not in out and prediction(db, asked) is not None
        # (the sweep's expiry consolidated the readings: the row still rests on what is held)
        out = governance.sweep(db, T0 + 101 + 400 * DAY + 1)
        assert out["mcs_retained"] == {"deleted": 1} and rows(db) == [] and rows(db, "mcs_refs") == []
    finally:
        db.close()


def test_with_no_mcs_row_the_sweep_reads_once_and_returns_what_it_returned(tmp_path, monkeypatch):
    """With no MCS row the retention is one probe (are there MCS tables, is there a row) and adds nothing to the
    sweep's result or its log: the same sweep with the retention taken out returns byte-identical output. (The identity
    test S1, tests/mcs/test_identity.py, compares every sweep result with the software before MCS.)"""
    outs = {}
    for name, retain in (("with", lineage.retain), ("without", lambda db, now, **k: {})):
        db = create(tmp_path / f"{name}.sqlite", observe=False)
        try:
            World(db).remounted()
            statements = []
            monkeypatch.setattr(lineage, "retain", retain)
            db.set_trace_callback(statements.append)
            out = governance.sweep(db, T0 + 8 * DAY)
            db.set_trace_callback(None)
            outs[name] = (json.dumps(out, sort_keys=True),
                          db.execute("SELECT effects FROM deletion_log ORDER BY id").fetchall())
            if name == "with":
                assert "mcs_retained" not in out and not any("UPDATE mcs_" in s or "DELETE FROM mcs_" in s
                                                             for s in statements)
        finally:
            db.close()
    assert outs["with"] == outs["without"]


# ---- f. reading.next times -------------------------------------------------------------------------------------------

def test_a_reading_next_record_is_never_issued_after_it_was_settled_and_names_a_consolidation_time(tmp_path):
    """Half the readings are consolidated by a sweep (their only time is the sweep's), then more readings come: the
    first journal reading after them would take the sweep's later time as its issue time."""
    db = create(tmp_path / "f.sqlite", observe=False, evidence_ttl_seconds=int(DAY))
    try:
        evidence.start_epoch(db, "desk", T0)
        for n in range(1, 11):
            evidence.observe(db, {"id": f"a{n}", "epoch": "desk", "channel": "word", "action": 0, "bit": int(n % 3 == 0),
                                  "root": "ana"}, T0 + n)
        governance.sweep(db, T0 + 2 * DAY)                    # consolidated at T0 + 2 days
        for n in range(11, 21):
            evidence.observe(db, {"id": f"a{n}", "epoch": "desk", "channel": "word", "action": 0, "bit": 1,
                                  "root": "ana"}, T0 + DAY + n)       # recorded before the consolidation time
        records = list(ledger.settled(db, "reading.next"))
        assert len(records) == 20
        assert all(r.issued_at <= r.settled_at for r in records)
        folded = records[:10]
        assert all(r.strata == {"kind": "word", "time": contracts.CONSOLIDATION_TIME} for r in folded)
        assert all(r.settled_at == T0 + 2 * DAY for r in folded)
        assert records[10].issued_at == records[10].settled_at == T0 + DAY + 11    # clamped: never after
        assert all(r.strata == {"kind": "word"} for r in records[10:])
    finally:
        db.close()


# ---- g. public names ---------------------------------------------------------------------------------------------------

def test_the_ledger_reads_lineage_and_evolution_by_public_names_only():
    tree = ast.parse(inspect.getsource(ledger))
    private = [f"{n.value.id}.{n.attr}" for n in ast.walk(tree) if isinstance(n, ast.Attribute)
               and isinstance(n.value, ast.Name) and n.value.id in ("lineage", "evolution") and n.attr.startswith("_")]
    assert private == []


def test_the_public_names_answer(tmp_path):
    db = create(tmp_path / "g.sqlite", observe=False)
    try:
        evidence.start_epoch(db, "desk", T0)
        seq = evidence.observe(db, {"id": "g1", "epoch": "desk", "channel": "word", "action": 0, "bit": 0,
                                    "root": "ana"}, T0 + 1)["seq"]
        evidence.start_epoch(db, "quiet", T0)
        assert lineage.epoch_live(db, "desk") and not lineage.epoch_live(db, "quiet")
        assert lineage.scope_live(db, "desk", "word", "ana") and not lineage.scope_live(db, "desk", "camera", "ana")
        assert lineage.reading_held(db, seq) and not lineage.reading_held(db, seq + 1)
        assert lineage.ids(db) == []
        k = db.execute("INSERT INTO web_hypotheses(key,statement,origin,status,created_at,updated_at) "
                       "VALUES('k','s','gap','open',?,?)", (T0, T0)).lastrowid
        db.execute("INSERT INTO web_predictions(knowledge_id,hypothesis_id,expectation,probability,check_after,"
                   "created_at,checked_at,outcome) VALUES(NULL,?,'e',0.25,?,?,?,'error')", (k, T0, T0, T0 + 5))
        db.execute("INSERT INTO web_predictions(knowledge_id,expectation,probability,check_after,created_at,checked_at,"
                   "outcome) VALUES(3,'e',0.75,?,?,?,'confirmed')", (T0, T0, T0 + 6))
        assert evolution.settled_predictions(db, about_knowledge=False) == [(1, 0.25, 0, T0, T0 + 5, "hypothesis")]
        assert evolution.settled_predictions(db, about_knowledge=True) == [(2, 0.75, 1, T0, T0 + 6, "knowledge")]
        assert evolution.settled_predictions(db, about_knowledge=True, since=T0 + 7) == []
        assert evolution.settled_predictions(db, about_knowledge=True, as_of=T0 + 5) == []
        assert not hasattr(lineage, "_epoch_live") and not hasattr(lineage, "_scope_live")
    finally:
        db.close()
