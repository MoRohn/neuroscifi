"""learning/trace.py: one trace per decision in learned-v1's regions while learning observes or proposes, none and no
read of a learning table while it is off; rules-v1 and information-v1 decide bit for bit as on main with learning off
and as with learning off at observe; settlement by hand (spec 15.1, 16.2, 16.3 and the lead's two additions): the
owner's answers, a change the owner confirmed reaching back over an act, the window, a reference request informative,
uninformative or unanswered, and reference readings as a second source of an act's outcome."""
import importlib.util
import io
import json
import logging
from pathlib import Path
import re
import subprocess
import tarfile

import pytest

import learning_worlds as worlds
from neuroscifi.instance import evidence, executive, schema, store
from neuroscifi.learning import config, record, trace
from neuroscifi.learning import rule as seam

HEAD_27 = "788cc4dd"        # main before the RECURSIVE programme
MCS_TESTS = Path(__file__).resolve().parents[1] / "mcs"
T0 = 1_800_000_000.0
DAY = 86_400.0
E = "desk"
WORLDS = 20


def _load(name):
    spec = importlib.util.spec_from_file_location(name, MCS_TESTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def born(mode="observe", sources="owner"):
    db = store.create(":memory:", T0)
    if mode != "off" or sources != "owner":
        config.save(db, config.LearningConfig(mode=mode, settle_sources=sources), T0, by="owner:cli")
    evidence.start_epoch(db, E, T0)
    return db


def add(db, channel, root, corrected, n=1, at=None):
    """n readings of `root` whose corrected value (bit XOR action) is `corrected`, recorded at T0 + k (or `at`);
    returns the last seq."""
    seq = None
    for _ in range(n):
        k = db.execute("SELECT count(*) FROM evidence").fetchone()[0] + 1
        action = k % 2
        seq = evidence.observe(db, {"id": f"e{k}", "epoch": E, "channel": channel, "action": action,
                                    "bit": corrected ^ action, "root": root}, T0 + k if at is None else at)["seq"]
    return seq


def resolved(mode="observe", sources="owner"):
    """Beliefs resolved (mechanism bit 0 from two reference roots; a camera): the decision acts, at horizon #18."""
    db = born(mode, sources)
    add(db, "camera", "cam-a", 0, 6)
    add(db, "reference", "r1", 0, 6)
    add(db, "reference", "r2", 0, 6)
    return db


def decide(db, now):
    return executive.decide(db, E, now, record=True)


def traces(db):
    return db.execute("SELECT id, stratum, action, outcome, outcome_source, settled_at IS NOT NULL, horizon, "
                      "references_requested, questions_asked FROM learning_traces ORDER BY issued_at, rowid").fetchall()


def scopes(db, trace_id):
    names = {d: n for d, n in trace._names(db, E, seam.digester(db)).items()}
    return {names[d]: (o, s) for d, o, s in db.execute(
        "SELECT scope_digest, outcome, outcome_source FROM learning_trace_scopes WHERE trace_id=?", (trace_id,))}


def first_act(db):
    act = decide(db, T0 + 1000)
    assert act["decision"] == "act"
    tid, stratum, action, *_ = traces(db)[0]
    assert action == "act" and stratum.startswith("d")
    return tid


# ---- off, observe, and the twin runs --------------------------------------------------------------------------------

def _main(tmp_path, rule):
    where = tmp_path / f"head-{rule}"
    where.mkdir()
    before = _load("_before")
    packed = subprocess.run(["git", "-C", str(before.ROOT), "archive", "--format=tar", HEAD_27, "src/neuroscifi"],
                            capture_output=True, check=True, timeout=120).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
        tar.extractall(where, filter="data")
    script = Path(__file__).with_name("learning_worlds.py")
    before.run(where / "src", where, script, WORLDS, rule, where / "out.json")
    return json.loads((where / "out.json").read_text(encoding="utf-8"))


def _meta(rows):
    meta = {key: value for key, value in rows}
    birth = json.loads(meta.pop("birth"))
    birth.pop("schema_version")
    birth.pop("software_version")           # main's is its own (0.7.0); this tree's is the release candidate's
    moved = json.loads(meta.pop("graph_rule_migration"))
    moved.pop("software_version")
    return meta | {"birth": birth, "graph_rule_migration": moved}


@pytest.mark.parametrize("rule", ["rules-v1", "information-v1"])
def test_with_learning_off_the_rules_decide_as_on_main_bit_for_bit(tmp_path, rule):
    """The twin run: 20 development worlds of 15 days on main's code (in a subprocess) and on this tree, learning
    off: every decision's result and every row of every table main has are the same; the learning tables are empty."""
    expected = _main(tmp_path, rule)
    got = worlds.run(WORLDS, rule)
    assert len(got) == len(expected) == WORLDS
    for now, then in zip(got, expected):
        assert now["decided"] == then["decided"]
        assert set(now["tables"]) - set(then["tables"]) == {n for n in now["tables"] if n.startswith("learning_")} \
            | set(schema.NERVOUS_TABLES + (schema.WEB_TASK_PREMISES_TABLES + schema.PROJECT_TABLES + schema.APPROVAL_TABLES + schema.FORESIGHT_TABLES + schema.DIALOGUE_TABLES
        + schema.GROWTH_TABLES + schema.REST_TABLES + schema.NERVOUS_GROWTH_TABLES))   # and migrations 29's, 30's, 34's, empty
        for name, rows in then["tables"].items():
            if name == "meta":
                assert _meta(r[:2] for r in now["tables"][name]) == _meta(r[:2] for r in rows)
            else:
                assert now["tables"][name] == rows, name
        assert all(rows == [] for name, rows in now["tables"].items() if name.startswith(("learning_", "nervous_")))


def _unversioned(row, i):
    """The row without its state_version column (i; None: it has none), and without the state_version a JSON object
    in it repeats."""
    out = []
    for value in (row if i is None else row[:i] + row[i + 1:]):
        if isinstance(value, str) and value.startswith("{"):
            value = {k: v for k, v in json.loads(value).items() if k != "state_version"}
        out.append(value)
    return out


@pytest.mark.parametrize("rule", ["rules-v1", "information-v1"])
def test_at_observe_the_rules_decide_as_with_learning_off(rule, caplog):
    """Learning at observe traces and settles, and changes no decision, question or other row: the same 20 worlds
    give the same results and rows except the learning tables, the settings row and the state version its saving
    took (one more in every state_version column). No trace or settlement failed on the way."""
    off = worlds.run(WORLDS, rule, "off")
    with caplog.at_level(logging.WARNING, logger="neuroscifi.learning.trace"):
        on = worlds.run(WORLDS, rule, "observe")
    assert "learning" not in caplog.text
    traced = versioned = 0
    for a, b in zip(off, on):
        assert a["decided"] == b["decided"]
        for name, rows in a["tables"].items():
            if name.startswith("learning_") or name == "meta":
                continue
            assert len(b["tables"][name]) == len(rows), name
            if name == "counters":
                now, then = dict(map(tuple, b["tables"][name])), dict(map(tuple, rows))
                assert now.pop("state_version") == then.pop("state_version") + 1 and now == then
                continue
            i = a["columns"][name].index("state_version") if "state_version" in a["columns"][name] else None
            assert [_unversioned(r, i) for r in b["tables"][name]] == [_unversioned(r, i) for r in rows], name
            if i is not None:
                assert {y[i] - x[i] for x, y in zip(rows, b["tables"][name])} <= {1}, name
                versioned += len(rows)
        traced += len(b["tables"]["learning_traces"])
    assert traced > 100 and versioned > 300


def test_with_learning_off_rules_v1_reads_and_writes_no_learning_table():
    statements = []
    for rule in ("rules-v1", "information-v1"):
        for world in worlds.worlds(3):
            db = worlds.born(world, rule=rule)
            db.set_trace_callback(statements.append)
            worlds.days(db, world)
            db.close()
    assert len(statements) > 500
    assert not [s for s in statements if re.search(r"\blearning_(traces|trace_scopes|gaps|refs|hypotheses|"
                                                    r"experiments|candidates|uses|policies)\b", s)]


def test_a_trace_failure_at_observe_leaves_the_decision_as_it_is(monkeypatch, caplog):
    db = resolved()
    monkeypatch.setattr(trace, "emit", lambda *a, **k: 1 / 0)
    with caplog.at_level(logging.WARNING):
        made = decide(db, T0 + 1000)
    assert made["decision"] == "act" and db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 1
    assert traces(db) == [] and "learning trace failed (ZeroDivisionError)" in caplog.text


# ---- what a trace holds ---------------------------------------------------------------------------------------------

def test_a_trace_holds_the_stratum_the_features_the_scores_and_the_scopes():
    db = resolved()
    tid = first_act(db)
    row = db.execute("SELECT rule, features, allowed, confidence, candidate_id, decision_id FROM learning_traces "
                     "WHERE id=?", (tid,)).fetchone()
    assert row[0] == "rules-v1" and len(json.loads(row[1])) == 14 and row[4] is None
    allowed = json.loads(row[2])
    assert allowed["act"] == 1.0 and set(allowed) <= {"act", "test_reference", "defer"}
    assert 0.9 < row[3] <= 1.0
    assert set(scopes(db, tid)) == {"mechanism", "camera:cam-a"}
    assert db.execute("SELECT decision FROM decisions WHERE id=?", (row[5],)).fetchone()[0] == "act"
    digests = db.execute("SELECT scope_digest, root_digest, scope_kind FROM learning_trace_scopes").fetchall()
    assert all(len(d) == 16 for d, _, _ in digests)
    assert {k for _, r, k in digests if r is None} == {"mechanism"}


# ---- settlement: acts -----------------------------------------------------------------------------------------------

def test_an_act_is_unrefuted_once_twelve_further_readings_of_a_scope_arrived():
    db = resolved()
    tid = first_act(db)
    add(db, "camera", "cam-a", 0, trace.SETTLE_WINDOW - 1)
    decide(db, T0 + 1100)
    assert scopes(db, tid) == {"mechanism": (None, None), "camera:cam-a": (None, None)}
    add(db, "camera", "cam-a", 0)
    decide(db, T0 + 1200)
    assert scopes(db, tid) == {"mechanism": ("unrefuted", "window"), "camera:cam-a": ("unrefuted", "window")}
    assert traces(db)[0][5] == 1                                    # closed once every scope has an outcome
    before = db.execute("SELECT * FROM learning_trace_scopes ORDER BY rowid").fetchall()
    trace.settle(db, E, T0 + 1300, at_decision=True)                 # idempotent
    assert db.execute("SELECT * FROM learning_trace_scopes ORDER BY rowid").fetchall() == before


def _calibrate(db, scope, since, at):
    with store.write(db):
        return db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(?,?,?,?,?)",
                          (E, "calibrate", scope, f"The readings for {scope} since evidence #{since} fit a flipped "
                           f"mapping (gain 3.00 nats). Did {scope} change? Please confirm and recalibrate.", at)
                          ).lastrowid


def test_a_change_the_owner_confirms_back_over_the_act_makes_it_wrong():
    """Spec 18.1: the change starts at #3 (four readings of the camera from there to the act's horizon) and after it
    the camera reads the other way (six readings after the act), so the act held the old relation."""
    db = resolved()
    tid = first_act(db)
    add(db, "camera", "cam-a", 1, 6)
    pid = _calibrate(db, "camera:cam-a", 3, T0 + 1100)
    done = executive.resolve(db, pid, "yes, it changed", T0 + 1200, confirm=True)
    assert done["changepoint"]["since_seq"] == 3
    assert scopes(db, tid) == {"mechanism": (None, None), "camera:cam-a": ("wrong", "owner")}


def test_a_change_that_starts_after_the_act_or_one_the_act_knew_settles_nothing():
    db = resolved()
    with store.write(db):
        db.execute("INSERT INTO changepoints(epoch,scope,since_seq,pending_id,created_at,confirmed) "
                   "VALUES(?,?,?,?,?,1)", (E, "camera:cam-a", 4, None, T0 + 500))
    tid = first_act(db)
    with store.write(db):
        db.execute("INSERT INTO changepoints(epoch,scope,since_seq,pending_id,created_at,confirmed) "
                   "VALUES(?,?,?,?,?,1)", (E, "camera:cam-a", 2, None, T0 + 1100))     # before the one it knew
        db.execute("INSERT INTO changepoints(epoch,scope,since_seq,pending_id,created_at,confirmed) "
                   "VALUES(?,?,?,?,?,1)", (E, "mechanism", 19, None, T0 + 1100))       # after its horizon
        db.execute("INSERT INTO changepoints(epoch,scope,since_seq,pending_id,created_at,confirmed) "
                   "VALUES(?,?,?,?,?,0)", (E, "mechanism", 3, None, T0 + 1100))        # rejected
    trace.settle(db, E, T0 + 1200, at_decision=False)
    assert scopes(db, tid) == {"mechanism": (None, None), "camera:cam-a": (None, None)}


def test_the_owner_turns_an_unrefuted_act_into_a_wrong_one():
    db = resolved()
    tid = first_act(db)
    add(db, "camera", "cam-a", 1, trace.SETTLE_WINDOW)
    decide(db, T0 + 1100)
    assert scopes(db, tid)["camera:cam-a"] == ("unrefuted", "window")
    executive.resolve(db, _calibrate(db, "camera:cam-a", 3, T0 + 1150), "yes", T0 + 1200, confirm=True)
    assert scopes(db, tid) == {"mechanism": ("unrefuted", "window"), "camera:cam-a": ("wrong", "owner")}


def test_with_learning_off_nothing_is_traced_or_settled():
    db = resolved("off")
    decide(db, T0 + 1000)
    add(db, "camera", "cam-a", 0, trace.SETTLE_WINDOW)
    decide(db, T0 + 1100)
    assert traces(db) == []


# ---- settlement: reference readings as a second source (the lead's addition 1) --------------------------------------

def test_reference_readings_of_two_roots_say_an_act_held_the_wrong_mechanism():
    db = resolved(sources="owner+reference")
    tid = first_act(db)
    add(db, "reference", "r1", 1, 3)
    add(db, "reference", "r2", 1, 3)
    decide(db, T0 + 1100)
    assert scopes(db, tid) == {"mechanism": ("wrong", "reference"), "camera:cam-a": (None, None)}


def test_reference_readings_of_two_roots_leave_an_act_unrefuted_and_a_confirmation_they_contradict_does_not_override():
    """Spec 18: the owner confirms a mechanism change since #4 (three camera readings from there to the horizon), but
    every reading after it still says the mechanism the act held: the `unrefuted` stands (the override itself:
    test_the_owner_turns_an_unrefuted_act_into_a_wrong_one, test_learning_settle_precision.py)."""
    db = resolved(sources="owner+reference")
    tid = first_act(db)
    add(db, "reference", "r1", 0, 3)
    add(db, "reference", "r2", 0, 3)
    decide(db, T0 + 1100)
    assert scopes(db, tid)["mechanism"] == ("unrefuted", "reference")
    executive.resolve(db, _calibrate(db, "mechanism", 4, T0 + 1150), "yes", T0 + 1200, confirm=True)
    assert scopes(db, tid)["mechanism"] == ("unrefuted", "reference")


def test_one_root_alone_never_settles_and_the_act_waits():
    db = resolved(sources="owner+reference")
    tid = first_act(db)
    add(db, "reference", "r1", 1, 8)
    decide(db, T0 + 1100)
    p, roots = trace.reference_probability(trace._readings_after(db, E, 18, trace.SETTLE_WINDOW))
    assert roots == 1 and 0.5 < p < trace.REFERENCE_SETTLE
    assert scopes(db, tid) == {"mechanism": (None, None), "camera:cam-a": (None, None)}


def test_with_settle_sources_owner_no_reference_reading_is_read_for_an_act(monkeypatch):
    calls = []
    monkeypatch.setattr(trace, "_readings_after", lambda *a: calls.append(a) or [])
    monkeypatch.setattr(trace, "reference_probability", lambda *a: calls.append(a) or (None, 0))
    db = resolved()
    tid = first_act(db)
    add(db, "reference", "r1", 1, 3)
    add(db, "reference", "r2", 1, 3)
    decide(db, T0 + 1100)
    assert calls == [] and scopes(db, tid) == {"mechanism": (None, None), "camera:cam-a": (None, None)}


def test_a_reference_reading_says_nothing_about_a_camera_or_a_word():
    readings = [(i, "reference", "r1", 1) for i in range(6)] + [(i, "reference", "r2", 1) for i in range(6, 12)]
    assert trace.reference_probability(readings)[0] > trace.REFERENCE_SETTLE
    assert trace.reference_probability([(1, "camera", "cam-a", 1)] * 12) == (None, 0)
    assert trace.reference_probability([(1, "word", "ana", 1)] * 12) == (None, 0)
    db = resolved(sources="owner+reference")
    tid = first_act(db)
    add(db, "reference", "r1", 1, 6)
    add(db, "reference", "r2", 1, 6)
    decide(db, T0 + 1100)
    assert scopes(db, tid)["camera:cam-a"] == (None, None)        # twelve readings, none of the camera


# ---- settlement: reference requests and questions -------------------------------------------------------------------

def unidentified():
    """Six camera readings: the mechanism is not identifiable, rule 5 asks for a reference (region b)."""
    db = born()
    add(db, "camera", "cam-a", 0, 6)
    made = decide(db, T0 + 1000)
    assert (made["decision"], made["scope"]) == ("test_reference", "mechanism")
    return db


def test_a_request_is_informative_when_its_readings_change_rules_v1s_decision():
    db = unidentified()
    add(db, "reference", "r1", 0, 6)
    add(db, "reference", "r2", 0, 6)
    trace.after_answer(db, E, T0 + 1050)                  # measured at a decision only
    assert traces(db)[0][3] is None
    assert decide(db, T0 + 1100)["decision"] == "act"
    assert traces(db)[0][1:] == ("b.mechanism", "test_reference", "informative", "reference", 1, 6, 1, 0)


def test_a_request_is_uninformative_when_rules_v1_decides_the_same_without_its_readings():
    db = unidentified()
    add(db, "reference", "r1", 0)
    assert decide(db, T0 + 1100)["decision"] == "test_reference"
    assert traces(db)[0][3:5] == ("uninformative", "reference")


def test_a_request_that_ends_with_no_reading_is_unanswered():
    db = unidentified()
    decide(db, T0 + 1000 + 8 * DAY)                         # the question expired in this decision
    assert traces(db)[0][3:6] == ("unanswered", "window", 1)


def test_a_decision_that_keeps_an_open_request_is_closed_with_no_outcome():
    db = unidentified()
    decide(db, T0 + 1100)
    first, second = traces(db)
    assert second[2] == "test_reference" and second[3:6] == (None, None, 1)
    assert first[5] == 0


def _asked(db, scope, question, at, horizon=6):
    """An ask decision and its question by hand, with a trace in region a."""
    with store.write(db):
        did = db.execute("INSERT INTO decisions(epoch,state_version,decision,scope,reason,created_at) "
                         "VALUES(?,?,?,?,?,?)", (E, 1, "ask", scope, "by hand", at)).lastrowid
        pid = db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(?,?,?,?,?)",
                         (E, "ask", scope, question, at)).lastrowid
    tid = record.write_trace(db, epoch_digest=seam.digester(db)(E), decision_id=did, state_version=1, horizon=horizon,
                             stratum="a.camera", rule="rules-v1", features=[0.0] * 14, allowed={"ask": 1.0},
                             action="ask", confidence=0.5, issued_at=at)
    return pid, tid


@pytest.mark.parametrize("confirm,outcome,source", [(True, "confirmed", "owner"), (False, "rejected", "owner"),
                                                    (None, "void", "owner")])
def test_the_owners_answer_settles_a_question(confirm, outcome, source):
    db = born()
    add(db, "camera", "cam-a", 0, 6)
    pid, tid = _asked(db, "camera:cam-a", "Did camera:cam-a change since evidence #3? (evidence through #6)",
                      T0 + 100)
    executive.resolve(db, pid, "an answer", T0 + 200, confirm=confirm)
    row = db.execute("SELECT outcome, outcome_source, questions_asked, settled_at FROM learning_traces WHERE id=?",
                     (tid,)).fetchone()
    assert row == (outcome, source, 1, T0 + 200)


def test_a_question_the_system_closed_is_void_by_the_window():
    db = born()
    add(db, "camera", "cam-a", 0, 6)
    _, tid = _asked(db, "camera:cam-a", "q", T0 + 100)
    decide(db, T0 + 100 + 8 * DAY)
    assert db.execute("SELECT outcome, outcome_source FROM learning_traces WHERE id=?", (tid,)).fetchone() == \
        ("void", "window")


# ---- review fixes: what settlement leaves untouched, the readings that served a request, final outcomes -------------

SNAPSHOT = ("evidence", "evidence_consolidated", "changepoints", "deletion_log")


def snapshot(db):
    return {t: db.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in SNAPSHOT}


def _settling():
    """owner+reference: an act (horizon #18), a reference request by hand at the same horizon, a camera change the
    owner confirmed after the act (starting after its horizon), one starting at #3 that reaches back over the act
    (spec 18.1: its two recomputes run, and refuse it: the camera reads as it did) and six reference readings of two
    roots saying the mechanism is the other way."""
    db = resolved(sources="owner+reference")
    tid = first_act(db)
    with store.write(db):
        did = db.execute("INSERT INTO decisions(epoch,state_version,decision,scope,reason,created_at) "
                         "VALUES(?,?,?,?,?,?)", (E, 1, "test_reference", "mechanism", "by hand", T0 + 1010)).lastrowid
        db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(?,?,?,?,?)",
                   (E, "test_reference", "mechanism", "q (evidence through #18)", T0 + 1010))
        db.execute("INSERT INTO changepoints(epoch,scope,since_seq,pending_id,created_at,confirmed) "
                   "VALUES(?,?,?,?,?,1)", (E, "camera:cam-a", 30, None, T0 + 1050))
        db.execute("INSERT INTO changepoints(epoch,scope,since_seq,pending_id,created_at,confirmed) "
                   "VALUES(?,?,?,?,?,1)", (E, "camera:cam-a", 3, None, T0 + 1060))
    request = record.write_trace(db, epoch_digest=seam.digester(db)(E), decision_id=did, state_version=1,
                                 horizon=18, stratum="b.mechanism", rule="rules-v1", features=[0.0] * 14,
                                 allowed={"test_reference": 1.0}, action="test_reference", confidence=0.5,
                                 issued_at=T0 + 1010)
    add(db, "reference", "r1", 1, 3)
    add(db, "reference", "r2", 1, 3)
    return db, tid, request


def test_settlement_and_its_recomputes_leave_the_evidence_and_changes_as_they_were():
    """Review fix 4: evidence, consolidated readings, changes and the deletion log are the same before and after
    settlement, which removes readings and changes only to read without them."""
    db, tid, request = _settling()
    before = snapshot(db)
    with store.write(db):
        out = trace.settle(db, E, T0 + 1100, at_decision=True)
        assert snapshot(db) == before
    assert snapshot(db) == before
    assert out == {"by_reference": [{"trace": tid, "scope_digest": seam.digester(db)(E), "outcome": "wrong",
                                     "references": 6}],
                   "refused": dict.fromkeys(trace.REFUSALS, 0) | {"held_new_relation": 1},
                   "labelled": {"suspect": 0, "unsuspected": 0}}
    assert scopes(db, tid) == {"mechanism": ("wrong", "reference"), "camera:cam-a": (None, None)}
    assert db.execute("SELECT outcome FROM learning_traces WHERE id=?", (request,)).fetchone()[0] in \
        ("informative", "uninformative")


@pytest.mark.parametrize("where", ["informative", "assessment", "after_change"])
def test_a_recompute_that_fails_midway_leaves_them_as_they_were_too(monkeypatch, where):
    """Each fault is raised inside _undone, after its deletes: rules-v1's decision without a request's readings, the
    beliefs' assessment, the camera's relation after the confirmation (spec 18.1 ii). The relation the act held is
    stored with its trace and never recomputed."""
    db, tid, request = _settling()
    before = snapshot(db)

    def fault(*a, **k):
        raise ZeroDivisionError("injected")
    if where == "informative":
        monkeypatch.setattr(executive, "_policy", fault)
    elif where == "assessment":
        monkeypatch.setattr(trace.beliefs, "_assess", fault)
    else:
        monkeypatch.setattr(trace, "relation_of", fault)
    with store.write(db):
        with pytest.raises(ZeroDivisionError):
            trace.settle(db, E, T0 + 1100, at_decision=True)
        assert snapshot(db) == before
    assert snapshot(db) == before


def test_a_reference_outcome_is_written_through_record_py():
    db, tid, _ = _settling()
    mechanism = seam.digester(db)(E)
    with pytest.raises(trace.record.ValidationError):
        record.settle_scope(db, tid, mechanism, outcome="wrong", at=T0 + 1100, source="window")
    record.settle_scope(db, tid, mechanism, outcome="unrefuted", at=T0 + 1100, source="reference")
    assert scopes(db, tid)["mechanism"] == ("unrefuted", "reference")


def test_informative_takes_away_only_the_readings_that_served_the_request():
    """Review fix 5: one reading served the request before it was closed; eleven arrived after. Without that one
    reading rules-v1 decides as it does now: uninformative (taking away every later reading would have said
    informative)."""
    db = unidentified()
    add(db, "reference", "r1", 0, at=T0 + 1050)                             # #7 serves the request
    executive.resolve(db, 1, "ran it", T0 + 1100)
    add(db, "reference", "r1", 0, 5, at=T0 + 1200)
    add(db, "reference", "r2", 0, 6, at=T0 + 1200)
    assert trace.served_by(db, E, 6, T0 + 1100) == (6, 7) and trace.served_by(db, E, 6, None) == (6, None)
    assert trace.informative(db, E, 6) and not trace.informative(db, E, 6, 7)
    assert decide(db, T0 + 1300)["decision"] == "act"
    assert traces(db)[0][3:5] == ("uninformative", "reference")


def _unrefuted(final_after=None):
    db = resolved()
    if final_after is not None:
        config.save(db, config.LearningConfig(mode="observe", final_after_days=final_after), T0 + 1, by="harness")
    tid = first_act(db)
    add(db, "camera", "cam-a", 1, trace.SETTLE_WINDOW)      # after the act the camera reads the other way
    decide(db, T0 + 1100)
    assert scopes(db, tid)["camera:cam-a"] == ("unrefuted", "window")
    return db, tid


def final(db, tid):
    return dict(db.execute("SELECT scope_digest, final_at FROM learning_trace_scopes WHERE trace_id=?", (tid,)))


def test_the_owner_overrides_an_unrefuted_act_before_it_is_final():
    db, tid = _unrefuted()
    decide(db, T0 + 1100 + 13 * DAY)
    assert set(final(db, tid).values()) == {None}
    executive.resolve(db, _calibrate(db, "camera:cam-a", 3, T0 + 1100 + 13.5 * DAY), "yes", T0 + 1100 + 13.6 * DAY,
                      confirm=True)
    assert scopes(db, tid)["camera:cam-a"] == ("wrong", "owner")


def test_after_final_after_days_the_outcome_is_final_and_the_owner_no_longer_overrides_it():
    db, tid = _unrefuted()
    assert config.FINAL_AFTER_DAYS == 14.0
    decide(db, T0 + 1100 + 15 * DAY)
    assert set(final(db, tid).values()) == {T0 + 1100 + 14 * DAY}
    executive.resolve(db, _calibrate(db, "camera:cam-a", 3, T0 + 1100 + 16 * DAY), "yes", T0 + 1100 + 16 * DAY,
                      confirm=True)
    assert scopes(db, tid)["camera:cam-a"] == ("unrefuted", "window")
    camera = seam.digester(db)(E, "camera:cam-a")
    with pytest.raises(trace.record.Conflict, match="is unrefuted"):                   # record.py refuses
        record.settle_scope(db, tid, camera, outcome="wrong", at=T0 + 1100 + 16 * DAY)
    with pytest.raises(Exception, match="before it is final"):                          # and so does the schema
        db.execute("UPDATE learning_trace_scopes SET outcome='wrong', outcome_source='owner', settled_at=? "
                   "WHERE trace_id=? AND scope_digest=?", (T0 + 1100 + 16 * DAY, tid, camera))


def test_the_harness_may_set_final_after_days():
    db, tid = _unrefuted(final_after=2)
    decide(db, T0 + 1100 + 3 * DAY)
    assert set(final(db, tid).values()) == {T0 + 1100 + 2 * DAY}
    text = config.dump(config.LearningConfig(final_after_days=2))
    assert json.loads(text)["final_after_days"] == 2.0 and config.parse(text).config.final_after_days == 2.0
    assert "final_after_days" not in config.dump(config.LearningConfig())
    for bad in (0, -1, "2", True, 1e9):
        row = json.loads(config.dump(config.LearningConfig())) | {"final_after_days": bad}
        assert config.parse(json.dumps(row)).problem == "bad_final_after"
