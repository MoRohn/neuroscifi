"""Schema 28, the learning cycle's record (spec RECURSIVE sections 5, 15.1, 15.12, 16.2): the nine tables of a new
individual and of an upgraded one, the upgrade's one safety copy (store.SAFETY_COPY_LAST), the refusal by older
software, the twin run against main with learning off, the rebuilt improvement ledger, and what the database itself
refuses: every CHECK and trigger of the nine tables."""
from contextlib import closing
import importlib.util
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import tarfile

import pytest

from learning_testkit import T0, decide, gap, individual, state, teach, trace
from neuroscifi.instance import checkpoints, schema, store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.learning import config, record

HEAD_27 = "788cc4dd"         # main before the RECURSIVE programme: schema 27
MCS_TESTS = Path(__file__).resolve().parents[1] / "mcs"
HEX = "0123456789abcdef" * 2
IDS = {kind: prefix + HEX for kind, prefix in schema.LEARNING_ID_PREFIXES.items()}
IMAGINED, ARTIFACT = "imagined:" + HEX[:24], "artifact-" + HEX


def _load(name):
    spec = importlib.util.spec_from_file_location(name, MCS_TESTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _objects(path):
    with closing(sqlite3.connect(path)) as raw:
        return {(t, n): sql for t, n, sql in raw.execute("SELECT type, name, sql FROM sqlite_master")}


def _rows(path):
    with closing(sqlite3.connect(path)) as raw:
        tables = [n for (n,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {t: raw.execute(f"SELECT rowid, * FROM {t} ORDER BY rowid").fetchall() for t in tables}


def _at_27(monkeypatch, path):
    """A file at 27, written by the software of 27: the MCS identity script's events (readings, decisions, questions,
    a confirmed change, links, forgets, a sweep), an improvement ledger row and a sleep cycle."""
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:27])
        m.setattr(schema, "SCHEMA_VERSION", 27)
        m.setattr(store, "SCHEMA_VERSION", 27)
        _load("_identity_script").run(path)
        with closing(store.connect(path)) as db, store.write(db):
            db.execute("INSERT INTO improvement_ledger(capability,level,change,evidence,generalisation,regressions,"
                       "cost,reproducibility,decision,decided_by,created_at) VALUES('strategy_selection',3,'c','{}',"
                       "'{}','{}','{}','{}','retain','gate',?)", (T0,))
            db.execute("INSERT INTO sleep_cycles(id,opened_at,window_start,window_end,trigger,state,intensity,budget,"
                       "closed_at,close_reason) VALUES(?,?,?,?,'manual','completed','standard','{}',?,'work_done')",
                       ("slc_" + "1" * 32, T0, T0, T0 + 3600, T0 + 60))
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == 27


def _later_objects():
    """The schema objects the migrations after learning's (LEARNING_VERSION 28) add."""
    with closing(sqlite3.connect(":memory:")) as at_28, closing(sqlite3.connect(":memory:")) as latest:
        for script in schema.MIGRATIONS[:schema.LEARNING_VERSION]:
            at_28.executescript(script)
        schema.migrate(latest)
        return ({(t, n) for t, n in latest.execute("SELECT type, name FROM sqlite_master")}
                - {(t, n) for t, n in at_28.execute("SELECT type, name FROM sqlite_master")})


# The objects of 28's schema a later migration builds again with the same rows: 30's web_tasks (NERVOUS E1), 35's
# web_knowledge and web_hypotheses (V1 K6), 42's sleep_agenda (CONTINUAL: its ref may also name an opportunity).
LATER_CHANGED = {("table", "web_tasks"), ("table", "sleep_agenda")}
LATER_CHANGED |= {("table", t) for t in schema.KNOWLEDGE_IDS_REBUILT}


def _later_tables():
    return {n for t, n in _later_objects() if t == "table"}


def _added_28():
    with closing(sqlite3.connect(":memory:")) as raw:
        schema.migrate(raw)
        return {(t, n) for t, n in raw.execute("SELECT type, name FROM sqlite_master")
                if n.startswith(("learning_", "sqlite_autoindex_learning_"))}


# ---- the version, the tables and the safety copy --------------------------------------------------------------------

def test_a_new_individual_is_at_28_with_the_nine_learning_tables_empty(tmp_path):
    db, _ = individual(tmp_path)
    assert schema.LEARNING_VERSION == 28 < schema.SCHEMA_VERSION == len(schema.MIGRATIONS) == store.SAFETY_COPY_LAST
    assert schema.MCS_LAST_VERSION == 26
    assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
    held = {n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'learning%'")}
    assert held == set(schema.LEARNING_TABLES) and len(held) == 9
    assert all(db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] == 0 for t in held)
    assert "learning_traces" not in schema.MIGRATIONS[26] and "learning_traces(" in schema.MIGRATIONS[27]
    assert "learned-v1" in store.RULE_VERSIONS and set(schema.LEARNING_RULES) == set(store.RULE_VERSIONS)


def test_a_file_at_27_with_rows_takes_exactly_one_safety_copy_and_keeps_every_row(tmp_path, monkeypatch):
    path = tmp_path / "at27.sqlite"
    _at_27(monkeypatch, path)
    before, objects = _rows(path), _objects(path)
    taken, create = [], checkpoints.create

    def watched(db, *args, **kwargs):
        taken.append(db.execute("PRAGMA user_version").fetchone()[0])
        return create(db, *args, **kwargs)
    monkeypatch.setattr(checkpoints, "create", watched)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert taken == [27] and len(checkpoints.listing(db)) == 1
        assert checkpoints.verify(db, checkpoints.listing(db)[0]["id"], T0 + 20 * 86400)["ok"]
    finally:
        db.close()
    after = _rows(path)
    assert set(after) - set(before) - _later_tables() == set(schema.LEARNING_TABLES)
    assert all(after[t] == [] for t in schema.LEARNING_TABLES)
    same = set(before) - {"checkpoints", "counters"}
    assert {t: after[t] for t in same} == {t: before[t] for t in same}          # the ledger's rows and ids included
    assert before["improvement_ledger"] and before["decisions"] and before["sleep_cycles"]
    new = _objects(path)
    assert {k for k in objects if new.get(k) != objects[k]} == {("table", "improvement_ledger")} | LATER_CHANGED
    assert set(new) - set(objects) - _later_objects() == _added_28()
    store.open_existing(path).close()                                            # a second open takes none
    assert taken == [27]


def test_a_file_at_28_takes_no_safety_copy(tmp_path, monkeypatch):
    db, path = individual(tmp_path)
    teach(db)
    db.close()
    monkeypatch.setattr(checkpoints, "create", lambda *a, **k: pytest.fail("a copy was taken"))
    store.open_existing(path).close()


def _head(tmp_path):
    where = tmp_path / "head"
    where.mkdir()
    before = _load("_before")
    packed = subprocess.run(["git", "-C", str(before.ROOT), "archive", "--format=tar", HEAD_27, "src/neuroscifi"],
                            capture_output=True, check=True, timeout=120).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
        tar.extractall(where, filter="data")
    return before, where


def test_the_software_of_schema_27_refuses_a_file_at_28_and_leaves_its_bytes(tmp_path):
    before, where = _head(tmp_path)
    db, path = individual(tmp_path)
    teach(db)
    db.close()
    kept = path.read_bytes()
    (where / "open.py").write_text("import sys\nfrom neuroscifi.instance import store\n"
                                   "try:\n    store.open_existing(sys.argv[1])\nexcept Exception as e:\n    print(e)\n")
    said = before.run(where / "src", where, where / "open.py", path).stdout
    assert said.startswith(f"Instance schema {schema.SCHEMA_VERSION} is newer than this software (27)"), said
    assert path.read_bytes() == kept


def test_with_learning_off_an_individual_is_the_same_as_on_main(tmp_path):
    """The twin run: the MCS identity script (readings, decisions, questions, a confirmed change, links, every forget
    kind it has, a sweep) on main's code (HEAD_27, in a subprocess) and on this tree. Every compute, explain, decide
    and table it reads is the same; the files differ by migration 28's objects, the rebuilt ledger's definition and the
    schema version, and hold the same rows in every table main has."""
    before, where = _head(tmp_path)
    script = MCS_TESTS / "_identity_script.py"
    before.run(where / "src", where, script, where / "main.sqlite", where / "main.json")
    expected = json.loads((where / "main.json").read_text(encoding="utf-8"))
    assert _load("_identity_script").run(tmp_path / "now.sqlite") == expected
    old, new = _objects(where / "main.sqlite"), _objects(tmp_path / "now.sqlite")
    assert {k for k in old if new.get(k) != old[k]} == {("table", "improvement_ledger")} | LATER_CHANGED
    assert set(new) - set(old) - _later_objects() == _added_28() and _later_objects() <= set(new)
    old_rows, new_rows = _rows(where / "main.sqlite"), _rows(tmp_path / "now.sqlite")
    assert {t: new_rows[t] for t in old_rows if t != "meta"} == {t: old_rows[t] for t in old_rows if t != "meta"}
    old_meta, new_meta = dict(r[1:] for r in old_rows["meta"]), dict(r[1:] for r in new_rows["meta"])
    born, born_before = json.loads(new_meta.pop("birth")), json.loads(old_meta.pop("birth"))
    assert (born.pop("schema_version"), born_before.pop("schema_version")) == (schema.SCHEMA_VERSION, 27)
    born.pop("software_version"), born_before.pop("software_version")     # each tree's own version
    moved, moved_before = (json.loads(m.pop("graph_rule_migration")) for m in (new_meta, old_meta))
    moved.pop("software_version"), moved_before.pop("software_version")
    assert moved == moved_before
    assert born == born_before and new_meta == old_meta
    assert all(new_rows[t] == [] for t in (*schema.LEARNING_TABLES, *_later_tables()))


def test_the_statements_of_28_run_again_on_a_file_that_has_them_and_change_nothing(tmp_path):
    db, path = individual(tmp_path)
    with store.write(db):
        db.execute("INSERT INTO improvement_ledger(capability,level,change,evidence,generalisation,regressions,cost,"
                   "reproducibility,decision,decided_by,created_at) VALUES('x',1,'c','{}','{}','{}','{}','{}',"
                   "'retain','owner',?)", (T0,))
    db.close()
    objects, rows = _objects(path), _rows(path)
    with closing(sqlite3.connect(path)) as raw:
        raw.executescript("BEGIN IMMEDIATE;" + schema.MIGRATIONS[27] + ";COMMIT;")
        assert raw.execute("SELECT name FROM sqlite_temp_master").fetchall() == []
    assert _objects(path) == objects and _rows(path) == rows


# ---- the rebuilt improvement ledger ---------------------------------------------------------------------------------

def _ledger(db, decided_by):
    db.execute("INSERT INTO improvement_ledger(capability,level,change,evidence,generalisation,regressions,cost,"
               "reproducibility,decision,decided_by,created_at) VALUES('x',1,'c','{}','{}','{}','{}','{}','retain',"
               "?,?)", (decided_by, T0))


def test_the_ledger_takes_the_harness_owner_and_is_still_append_only(tmp_path):
    db, _ = individual(tmp_path)
    for who in schema.LEDGER_DECIDED_BY:
        _ledger(db, who)
    with pytest.raises(sqlite3.IntegrityError):
        _ledger(db, "someone")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("UPDATE improvement_ledger SET decision='revert'")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM improvement_ledger")
    db.execute("INSERT INTO improvement_ledger(capability,level,change,evidence,generalisation,regressions,cost,"
               "reproducibility,decision,decided_by,created_at) VALUES('x',4,'c','{}','{}','{}','{}','{}','retain',"
               "'harness_owner',?)", (T0,))                     # level 4: an adapter, adopted by a harness only
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO improvement_ledger(capability,level,change,evidence,generalisation,regressions,"
                   "cost,reproducibility,decision,decided_by,created_at) VALUES('x',5,'c','{}','{}','{}','{}','{}',"
                   "'retain','owner',?)", (T0,))
    assert db.execute("SELECT count(*) FROM improvement_ledger").fetchone()[0] == len(schema.LEDGER_DECIDED_BY) + 1
    plan = " ".join(r[-1] for r in db.execute("EXPLAIN QUERY PLAN SELECT id FROM improvement_ledger WHERE "
                                              "capability='x' ORDER BY id DESC"))
    assert "improvement_ledger_capability" in plan


# ---- what the database refuses ----------------------------------------------------------------------------------------

@pytest.fixture
def held(tmp_path):
    """An individual with one decision, a trace with one scope, a gap with a reference, a candidate, a policy."""
    db, _ = individual(tmp_path)
    teach(db)
    did = decide(db)
    tid = trace(db, did, scopes=[{"scope_digest": "a" * 16, "scope_kind": "mechanism", "root_digest": None,
                                  "stratum": "d.mechanism", "probability": 0.6, "held": 1}])
    gid = gap(db, [("trace", tid)])
    cid = record.propose(db, gid, destination="procedural", payload={"threshold": 0.5}, now=T0 + 300)
    pid = record.add_policy(db, parameters=[1, 2.5], origin="fixed", now=T0, prediction={"gain": 1},
                            rejection={"gain": 0})
    yield db, {"decision": did, "trace": tid, "gap": gid, "candidate": cid, "policy": pid}
    db.close()


def _insert(db, table, row):
    db.execute(f"INSERT INTO {table}({','.join(row)}) VALUES({','.join('?' * len(row))})", tuple(row.values()))


def _trace_row(ids, **over):
    return {"id": IDS["trace"], "epoch_digest": "b" * 16, "decision_id": ids["decision"], "state_version": 1,
            "horizon": 1, "stratum": "a.camera", "rule": "rules-v1", "features": "[1]", "allowed": '{"act":1}',
            "action": "act", "confidence": 0.5, "issued_at": T0} | over


def _gap_row(**over):
    return {"id": IDS["gap"], "capability": "change_response", "stratum": "a.word", "cause": "undetermined",
            "boundary_state_version": 1, "boundary_horizon": 1, "boundary_settled": 1, "boundary_wrong": 1,
            "status": "open", "origin": "observed", "opened_at": T0, "updated_at": T0} | over


def _candidate_row(ids, **over):
    return {"id": IDS["candidate"], "capability": "change_response", "gap_id": ids["gap"], "generation": 0,
            "lineage": json.dumps([ids["gap"]]), "destination": "procedural", "state": "proposed",
            "created_at": T0, "updated_at": T0} | over


BAD = [
    ("learning_traces", lambda ids: _trace_row(ids, id="lt_xyz")),
    ("learning_traces", lambda ids: _trace_row(ids, rule="rules-v9")),
    ("learning_traces", lambda ids: _trace_row(ids, action="guess")),
    ("learning_traces", lambda ids: _trace_row(ids, confidence=1.5)),
    ("learning_traces", lambda ids: _trace_row(ids, features='["Ana"]')),
    ("learning_traces", lambda ids: _trace_row(ids, features='[1, 2]')),                # not as json() writes it
    ("learning_traces", lambda ids: _trace_row(ids, allowed='{"jump":1}')),
    ("learning_traces", lambda ids: _trace_row(ids, outcome="right", outcome_source="harness", settled_at=T0,
                                               elapsed=0, references_requested=0, questions_asked=0)),
    ("learning_traces", lambda ids: _trace_row(ids, action="ask", outcome="confirmed", outcome_source="window",
                                               settled_at=T0, elapsed=0, references_requested=0, questions_asked=0)),
    ("learning_traces", lambda ids: _trace_row(ids, action="act", outcome="confirmed", outcome_source="owner",
                                               settled_at=T0, elapsed=0, references_requested=0, questions_asked=0)),
    ("learning_traces", lambda ids: _trace_row(ids, candidate_id=ids["candidate"])),    # only under learned-v1
    ("learning_traces", lambda ids: _trace_row(ids, decision_id=999)),                   # a decision not held
    ("learning_traces", lambda ids: _trace_row(ids, stratum="Ana's camera")),
    ("learning_traces", lambda ids: _trace_row(ids, stratum="ana")),                     # a name, though word-shaped
    ("learning_traces", lambda ids: _trace_row(ids, stratum="camera.moved")),            # not one of the strata
    ("learning_traces", lambda ids: _trace_row(ids, stratum="c.camera")),                # C scores a partner only
    ("learning_trace_scopes", lambda ids: {"trace_id": ids["trace"], "scope_digest": "c" * 16, "scope_kind": "word",
                                           "root_digest": None, "stratum": "a.word", "probability": 0.5,
                                           "held": 1}),
    ("learning_trace_scopes", lambda ids: {"trace_id": ids["trace"], "scope_digest": "c" * 16,
                                           "scope_kind": "mechanism", "stratum": "b.mechanism", "probability": 0.5,
                                           "held": 1, "outcome": "wrong", "outcome_source": "window", "settled_at": T0}),
    ("learning_trace_scopes", lambda ids: {"trace_id": IDS["trace"], "scope_digest": "c" * 16,
                                           "scope_kind": "mechanism", "stratum": "b.mechanism", "probability": 0.5,
                                           "held": 1}),
    ("learning_trace_scopes", lambda ids: {"trace_id": ids["trace"], "scope_digest": "c" * 16,   # no held relation
                                           "scope_kind": "mechanism", "stratum": "b.mechanism", "probability": 0.5}),
    ("learning_trace_scopes", lambda ids: {"trace_id": ids["trace"], "scope_digest": "c" * 16,
                                           "scope_kind": "mechanism", "stratum": "b.mechanism", "probability": 0.5,
                                           "held": 0.5}),                                      # a probability
    ("learning_trace_scopes", lambda ids: {"trace_id": ids["trace"], "scope_digest": "c" * 16,
                                           "scope_kind": "mechanism", "stratum": "b.mechanism", "probability": 0.5,
                                           "held": 2}),
    ("learning_trace_scopes", lambda ids: {"trace_id": ids["trace"], "scope_digest": "c" * 16,   # spec 19.2: none
                                           "scope_kind": "mechanism", "stratum": "b.mechanism", "probability": 0.5,
                                           "held": 1, "label": "suspect", "labelled_at": T0}),
    ("learning_trace_scopes", lambda ids: {"trace_id": ids["trace"], "scope_digest": "c" * 16, "scope_kind": "word",
                                           "root_digest": "d" * 16, "stratum": "d.word", "probability": 0.5,
                                           "held": 1, "label": "suspect"}),                   # with no time
    ("learning_trace_scopes", lambda ids: {"trace_id": ids["trace"], "scope_digest": "c" * 16, "scope_kind": "word",
                                           "root_digest": "d" * 16, "stratum": "d.word", "probability": 0.5,
                                           "held": 1, "label": "wrong", "labelled_at": T0}),  # not a label
    ("learning_gaps", lambda ids: _gap_row(cause="bad_luck")),
    ("learning_gaps", lambda ids: _gap_row(status="done")),
    ("learning_gaps", lambda ids: _gap_row(origin="harness")),
    ("learning_gaps", lambda ids: _gap_row(capability="answer_questions")),
    ("learning_gaps", lambda ids: _gap_row(status="invalidated")),                   # with no time it was
    ("learning_gaps", lambda ids: _gap_row(id=IDS["gap"][:-1] + "f")
     | {"stratum": "d.camera", "cause": "poor_decision"}),                          # a second open gap per cause
    ("learning_gaps", lambda ids: _gap_row(next_values="[1]")),                       # values with no question
    ("learning_gaps", lambda ids: _gap_row(next_word="ana")),
    ("learning_gaps", lambda ids: _gap_row(stratum="ana")),
    ("learning_gaps", lambda ids: _gap_row(status="invalidated", invalidated_at=T0, scope_digest="c" * 16,
                                           scope_kind="camera", root_digest="d" * 16)),  # invalidated, scope kept
    ("learning_refs", lambda ids: {"gap_id": ids["gap"], "kind": "evidence", "ref": "1"}),
    ("learning_refs", lambda ids: {"gap_id": ids["gap"], "kind": "decision", "ref": "0999"}),
    ("learning_refs", lambda ids: {"gap_id": ids["gap"], "kind": "decision", "ref": "999"}),     # not held
    ("learning_refs", lambda ids: {"gap_id": ids["gap"], "kind": "trace", "ref": IMAGINED}),
    ("learning_refs", lambda ids: {"gap_id": ids["gap"], "kind": "trace", "ref": ARTIFACT}),
    ("learning_refs", lambda ids: {"gap_id": ids["gap"], "kind": "sleep_step", "ref": "slc_" + "1" * 32 + ":a:b:c"}),
    ("learning_hypotheses", lambda ids: {"id": IDS["hypothesis"], "gap_id": ids["gap"], "label": "reference_late", "prior": 2,
                                         "predictions": "{}", "refutation": "{}", "status": "open",
                                         "created_at": T0, "updated_at": T0}),
    ("learning_hypotheses", lambda ids: {"id": IDS["hypothesis"], "gap_id": ids["gap"], "label": "reference_late", "prior": 0.5,
                                         "predictions": '{"replay":"Ana"}', "refutation": "{}", "status": "open",
                                         "created_at": T0, "updated_at": T0}),
    ("learning_hypotheses", lambda ids: {"id": IDS["hypothesis"], "gap_id": ids["gap"], "label": "ana", "prior": 0.5,
                                         "predictions": "{}", "refutation": "{}", "status": "open",
                                         "created_at": T0, "updated_at": T0}),
    ("learning_experiments", lambda ids: {"id": IDS["experiment"], "gap_id": ids["gap"], "kind": "replay",
                                          "execution": "search", "verifier": "ana", "budget": "{}",
                                          "state": "planned", "created_at": T0, "updated_at": T0}),
    ("learning_experiments", lambda ids: {"id": IDS["experiment"], "gap_id": ids["gap"], "kind": "replay",
                                          "execution": "dreaming", "verifier": "verify-v1", "budget": "{}",
                                          "state": "planned", "created_at": T0, "updated_at": T0}),
    ("learning_experiments", lambda ids: {"id": IDS["experiment"], "gap_id": ids["gap"], "kind": "replay",
                                          "execution": "search", "verifier": "verify-v1", "budget": "{}",
                                          "design": '{"arm":"ana"}', "state": "planned", "created_at": T0,
                                          "updated_at": T0}),
    ("learning_experiments", lambda ids: {"id": IDS["experiment"], "gap_id": ids["gap"], "kind": "dream",
                                          "execution": "search", "verifier": "verify-v1", "budget": "{}", "state": "planned",
                                          "created_at": T0, "updated_at": T0}),
    ("learning_experiments", lambda ids: {"id": IDS["experiment"], "gap_id": ids["gap"], "kind": "replay",
                                          "execution": "search", "verifier": "verify-v1", "budget": '{"note":null}',
                                          "state": "planned", "created_at": T0, "updated_at": T0}),
    ("learning_experiments", lambda ids: {"id": IDS["experiment"], "gap_id": ids["gap"], "kind": "replay",
                                          "execution": "search", "verifier": "verify-v1", "budget": "{}", "state": "done",
                                          "created_at": T0, "updated_at": T0}),             # done with no end
    ("learning_experiments", lambda ids: {"id": IDS["experiment"], "gap_id": ids["gap"], "kind": "replay",
                                          "execution": "search", "verifier": "verify-v1", "budget": "{}",
                                          "state": "planned", "cycle_id": "slc_" + "9" * 32, "substep": 1,
                                          "created_at": T0, "updated_at": T0}),             # a cycle not held
    ("learning_candidates", lambda ids: _candidate_row(ids, state="active")),             # never adopted
    ("learning_candidates", lambda ids: _candidate_row(ids, destination="weights")),
    ("learning_candidates", lambda ids: _candidate_row(ids, decided_by="harness")),
    ("learning_candidates", lambda ids: _candidate_row(ids, lineage="[]")),
    ("learning_candidates", lambda ids: _candidate_row(ids, generation=1)),               # no parent
    ("learning_candidates", lambda ids: _candidate_row(ids, parent_id=ids["candidate"], generation=1,
                                                       lineage=json.dumps(sorted([ids["gap"], IDS["gap"]])))),
    ("learning_candidates", lambda ids: _candidate_row(ids, payload='{"text":"Ana"}')),
    ("learning_candidates", lambda ids: _candidate_row(ids, payload='{"ana":1}')),
    ("learning_candidates", lambda ids: _candidate_row(ids, destination="adapter", state="rejected",
                                                       decided_by="owner", decided_at=T0)),  # the harness's only
    ("learning_candidates", lambda ids: _candidate_row(ids, lineage=json.dumps([IMAGINED]))),
    ("learning_uses", lambda ids: {"decision_id": ids["decision"], "candidate_id": ids["candidate"],
                                   "trace_id": ids["trace"], "rules_action": "act", "taken_action": "act",
                                   "at": T0}),
    ("learning_uses", lambda ids: {"decision_id": ids["decision"], "candidate_id": IDS["candidate"],
                                   "trace_id": ids["trace"], "rules_action": "act", "taken_action": "defer",
                                   "at": T0}),
    ("learning_policies", lambda ids: {"id": IDS["policy"], "generation": 0, "parameters": '["a"]',
                                       "origin": "fixed", "state": "proposed", "created_at": T0, "updated_at": T0}),
    ("learning_policies", lambda ids: {"id": IDS["policy"], "generation": 0, "parameters": "[1]", "origin": "magic",
                                       "state": "proposed", "created_at": T0, "updated_at": T0}),
    ("learning_policies", lambda ids: {"id": IDS["policy"], "generation": 0, "parameters": "[1]", "origin": "fixed",
                                       "state": "active", "created_at": T0, "updated_at": T0}),
    ("learning_policies", lambda ids: {"id": IDS["policy"], "generation": 1, "parameters": "[1]", "origin": "fixed",
                                       "state": "proposed", "created_at": T0, "updated_at": T0}),
]


@pytest.mark.parametrize("table, row", BAD, ids=[f"{t}-{i}" for i, (t, _) in enumerate(BAD)])
def test_every_check_and_trigger_refuses_what_it_names(held, table, row):
    db, ids = held
    before = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    with pytest.raises(sqlite3.IntegrityError):
        _insert(db, table, row(ids))
    assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == before


def test_a_learning_record_holds_numbers_and_fixed_words_only(held):
    """No column holds text of the owner's records: a JSON value of strings or keys that are not words of the closed
    list (a lowercase name such as `ana` included), of a null, of a key written twice, deeper than four levels, is
    refused, by record.py and straight through SQL; the same value of numbers and listed words is taken."""
    db, ids = held
    for bad in ({"arm": "Ana's camera"}, {"arm": "ana"}, {"ana": 1}, {"seed": None},
                {"arm": {"arm": {"arm": {"arm": {"arm": 1}}}}}):
        with pytest.raises(ValidationError):
            record.add_experiment(db, ids["gap"], kind="replay", execution="search", design=bad, verifier="verify-v1",
                                  budget={"decisions": 10}, now=T0)
        with pytest.raises(sqlite3.IntegrityError):
            _insert(db, "learning_experiments", {"id": IDS["experiment"], "gap_id": ids["gap"], "kind": "replay",
                                                 "execution": "search", "verifier": "verify-v1", "budget": "{}",
                                                 "design": json.dumps(bad, separators=(",", ":")), "state": "planned",
                                                 "created_at": T0, "updated_at": T0})
    with pytest.raises(sqlite3.IntegrityError):
        _insert(db, "learning_experiments", {"id": IDS["experiment"], "gap_id": ids["gap"], "kind": "replay",
                                             "execution": "search", "verifier": "verify-v1", "budget": '{"a":1,"a":2}',
                                             "state": "planned", "created_at": T0, "updated_at": T0})
    eid = record.add_experiment(db, ids["gap"], kind="replay", execution="search", verifier="verify-v1", now=T0,
                                design={"seed": 7, "variants": ["d.camera"], "control": {"arm": "rules-v1"}},
                                budget={"decisions": 10})
    record.start_experiment(db, eid, T0 + 1)
    with pytest.raises(ValidationError):
        record.finish_experiment(db, eid, cost={"cpu": "a lot of it"}, result={"gain": 1}, result_word="as_predicted",
                                 now=T0 + 2)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE learning_experiments SET state='done', cost='{\"cpu_seconds\":\"ana\"}', result='{}', "
                   "result_word='as_predicted', finished_at=? WHERE id=?", (T0 + 2, eid))
    record.finish_experiment(db, eid, cost={"cpu_seconds": 1.5}, result={"gain": 0.1}, result_word="as_predicted",
                             now=T0 + 2)
    with pytest.raises(sqlite3.IntegrityError, match="written once"):
        db.execute("UPDATE learning_experiments SET result='{\"gain\":2}' WHERE id=?", (eid,))
    with pytest.raises(ValidationError):
        record.add_policy(db, parameters=[1] * 33, origin="fixed", now=T0)
    with pytest.raises(sqlite3.IntegrityError):
        _insert(db, "learning_policies", {"id": IDS["policy"], "generation": 0, "parameters": json.dumps([1] * 33),
                                          "origin": "fixed", "state": "proposed", "created_at": T0, "updated_at": T0})
    for table in schema.LEARNING_TABLES:              # no text column of any table but fixed words, ids and JSON
        for _, name, kind, *_ in db.execute(f"PRAGMA table_info({table})"):
            assert kind in ("TEXT", "REAL", "INTEGER"), (table, name)


def test_a_run_of_digits_is_refused_per_element_and_never_in_a_digest_or_an_id(held):
    """More than 20 digits in a row is refused in a key, in a number as written and in a text, but a 64-hex digest or
    a learning id whose hex holds such a run by chance is taken."""
    db, ids = held
    run = "1234567890" * 2 + "1"                                                   # 21 digits
    digest, gap_id = run + "ab" * 21 + "c", "lg_" + run + "abcdef0123a"
    assert len(digest) == 64 and len(gap_id) == 35

    def bad(text):
        return db.execute(f"SELECT {schema._ldigits_bad(':v')}", {"v": text}).fetchone()[0]

    assert bad("[12345678901234567890]")                     # 20 digits: no run, but beyond +-1e12 by value
    taken = (json.dumps({"variants": [digest, gap_id], "seed": 123456789012}, separators=(",", ":")),
             json.dumps([run + "e" + "a" * 42, "a" * 21 + "e" + run + "a" * 21, "a" * 43 + run]),   # runs by 'e'
             "[1e-300,-1.5e-07,0.12345678901234567890,[-123456789012]]")
    for text in taken:
        assert not bad(text), text
    refused = (json.dumps({run: 1}), json.dumps([run]), json.dumps(["x" + run]), json.dumps([digest[:-1]]),
               json.dumps(["lx_" + run + "abcdef0123a"]),                          # not one of the records' prefixes
               "[" + run + "]", "[-" + run + "]", '{"a":[[1,' + run + "]]}",      # an integer, negative, nested
               "[0.000000000000000000001]", "[0." + run + "e3]",                   # a fraction, before an exponent
               "[" + run + "e-15]",                                                # a mantissa: 1.2e5 by value
               "[1e000000000000000000001]", "[1.5e-000000000000000000001]")       # an exponent: 10 by value
    for text in refused:
        assert bad(text), text

    eid = record.add_experiment(db, ids["gap"], kind="replay", execution="search", verifier="verify-v1", now=T0,
                                design={"variants": [digest]}, budget={"decisions": 10})
    assert digest in db.execute("SELECT design FROM learning_experiments WHERE id=?", (eid,)).fetchone()[0]
    _insert(db, "learning_gaps", _gap_row(id=gap_id, stratum="d.camera"))
    _insert(db, "learning_candidates", _candidate_row({"gap": gap_id}, id="lc_" + "e" * 32,
                                                      lineage=json.dumps([gap_id])))
    for design in ('{"seed":0.' + run + '}', '{"arm":"' + run + '"}'):          # a number in bounds, a free text
        with pytest.raises(sqlite3.IntegrityError):
            _insert(db, "learning_experiments", {"id": IDS["experiment"], "gap_id": ids["gap"], "kind": "replay",
                                                 "execution": "search", "verifier": "verify-v1", "budget": "{}",
                                                 "design": design, "state": "planned", "created_at": T0,
                                                 "updated_at": T0})
    with pytest.raises(sqlite3.IntegrityError):
        _insert(db, "learning_policies", {"id": IDS["policy"], "generation": 0, "parameters": "[0." + run + "]",
                                          "origin": "fixed", "state": "proposed", "created_at": T0, "updated_at": T0})


def test_migration_28_reads_no_json_with_an_arrow_and_its_words_hold_no_number_context():
    """SQLite 3.24 (the stated floor, acceptance/doctor.py MIN_SQLITE) has no `->` or `->>`, and migration 28 runs
    for every individual; and no word of the closed list holds '[', ',', ':', '.' or '-' before a digit, on which
    the run-of-digits rule rests (schema._ldigits_bad)."""
    assert "->" not in schema._MIGRATION_28 and schema.MIGRATIONS[schema.LEARNING_VERSION - 1] == schema._MIGRATION_28
    assert not [w for w in schema.LEARNING_JSON_WORDS if any(a in "[,:.-" and b.isdigit() for a, b in zip(w, w[1:]))]


def test_the_closed_word_lists_of_the_schema_and_of_record_py_agree():
    assert record.STRATA == schema.LEARNING_STRATA
    assert record.REGIONS == schema.LEARNING_REGIONS
    assert record.HYPOTHESIS_LABELS == schema.LEARNING_HYPOTHESIS_LABELS
    assert record.VERIFIERS == schema.LEARNING_VERIFIERS
    assert record.NEXT_WORDS == schema.LEARNING_NEXT_WORDS
    assert record.GAP_FIGURES == schema.LEARNING_GAP_FIGURES
    assert record.LABELS == schema.LEARNING_LABELS
    assert {"change_building", "few_readings"} <= set(schema.LEARNING_CAUSES)
    assert record.EXECUTIONS == schema.LEARNING_EXECUTIONS
    assert record.JSON_WORDS == frozenset(schema.LEARNING_JSON_WORDS)
    assert set(schema.LEARNING_STRATA) <= {f"{r}.{k}" for r in schema.LEARNING_REGIONS
                                           for k in schema.LEARNING_SCOPE_KINDS}


def test_record_py_refuses_a_name_where_a_fixed_word_belongs(held):
    """`ana` is shaped like a word; it is still no stratum, label, verifier, next question or JSON word."""
    db, ids = held
    with pytest.raises(ValidationError, match="stratum"):
        trace(db, ids["decision"], stratum="ana")
    with pytest.raises(ValidationError, match="stratum"):
        gap(db, [("decision", ids["decision"])], stratum="ana", cause="undetermined")
    with pytest.raises(ValidationError, match="label"):
        record.add_hypothesis(db, ids["gap"], label="ana", prior=0.5, predictions={}, refutation={}, now=T0)
    with pytest.raises(ValidationError, match="verifier"):
        record.add_experiment(db, ids["gap"], kind="replay", execution="search", design={}, verifier="ana",
                              budget={}, now=T0)
    with pytest.raises(ValidationError, match="next question"):
        record.move_gap(db, ids["gap"], "open", "investigating", T0 + 300, next_word="ana")
    with pytest.raises(ValidationError, match="fixed words"):
        record.propose(db, ids["gap"], destination="procedural", payload={"region": "ana"}, now=T0 + 300)
    assert state(db, "learning_gaps", ids["gap"]) == "open"


def test_a_trace_is_settled_once_straight_through_sql(held):
    db, ids = held
    record.close_trace(db, ids["trace"], settled_at=T0 + 200, elapsed=1, references_requested=0, questions_asked=0)
    with pytest.raises(sqlite3.IntegrityError, match="a trace is settled once"):
        db.execute("UPDATE learning_traces SET elapsed=5 WHERE id=?", (ids["trace"],))
    with pytest.raises(sqlite3.IntegrityError, match="a trace is settled once"):
        db.execute("UPDATE learning_traces SET settled_at=? WHERE id=?", (T0 + 300, ids["trace"]))


def test_at_most_one_learning_policy_is_active_straight_through_sql(held):
    db, ids = held
    other = record.add_policy(db, parameters=[3], origin="bandit", now=T0 + 1, prediction={"gain": 1},
                              rejection={"gain": 0})
    for pid in (ids["policy"], other):
        record.try_policy(db, pid, trial={"gain": 1}, passed=True, now=T0 + 2)
    record.move_policy(db, ids["policy"], "eligible", "active", T0 + 3, decided_by="owner")
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        db.execute("UPDATE learning_policies SET state='active', decided_by='owner', decided_at=? WHERE id=?",
                   (T0 + 4, other))
    assert [r[0] for r in db.execute("SELECT id FROM learning_policies WHERE state='active'")] == [ids["policy"]]


def test_a_finished_gap_leaves_its_stratum_and_cause_free_for_a_new_one(held):
    """One unfinished gap per capability, stratum and cause: a gap closed (and reduced to its summary row) does not
    stop the same stratum and cause from opening again."""
    db, ids = held
    row = db.execute("SELECT stratum, cause FROM learning_gaps WHERE id=?", (ids["gap"],)).fetchone()
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        gap(db, [("decision", ids["decision"])], stratum=row[0], cause=row[1])
    record.move_gap(db, ids["gap"], "open", "closed", T0 + 300)
    assert record.prune(db, T0 + 301, dict(config.LearningConfig().caps) | {"gaps": 0})["gaps_reduced"] == 1
    assert db.execute("SELECT reduced, status FROM learning_gaps WHERE id=?", (ids["gap"],)).fetchone() == \
        (1, "closed")
    again = gap(db, [("decision", ids["decision"])], stratum=row[0], cause=row[1], now=T0 + 400)
    assert state(db, "learning_gaps", again) == "open"


def test_states_move_only_along_their_tables(held):
    db, ids = held
    with pytest.raises(sqlite3.IntegrityError, match="a gap does not move that way"):
        db.execute("UPDATE learning_gaps SET status='adopted' WHERE id=?", (ids["gap"],))
    with pytest.raises(sqlite3.IntegrityError, match="a candidate does not move that way"):
        db.execute("UPDATE learning_candidates SET state='active', rule_word='eligible', decided_by='owner', "
                   "decided_at=? WHERE id=?", (T0, ids["candidate"]))
    with pytest.raises(sqlite3.IntegrityError, match="a learning policy does not move that way"):
        db.execute("UPDATE learning_policies SET state='retired' WHERE id=?", (ids["policy"],))
    db.execute("UPDATE learning_gaps SET status='invalidated', invalidated_at=? WHERE id=?", (T0 + 400, ids["gap"]))
    with pytest.raises(sqlite3.IntegrityError, match="a gap does not move that way"):
        db.execute("UPDATE learning_gaps SET status='open', invalidated_at=NULL WHERE id=?", (ids["gap"],))
    with pytest.raises(sqlite3.IntegrityError, match="never rewritten"):
        db.execute("UPDATE learning_gaps SET cause='tool_failure' WHERE id=?", (ids["gap"],))
    with pytest.raises(sqlite3.IntegrityError, match="never rewritten"):
        db.execute("UPDATE learning_traces SET action='defer' WHERE id=?", (ids["trace"],))
    with pytest.raises(sqlite3.IntegrityError, match="never rewritten"):
        db.execute("UPDATE learning_refs SET ref='1'")


def test_at_most_one_candidate_is_active_and_it_is_never_deleted(held):
    db, ids = held
    record.judge(db, ids["candidate"], training={}, divergence=0, test={}, rule_word="eligible", now=T0 + 310)
    other = record.propose(db, ids["gap"], destination="semantic", payload={}, now=T0 + 320)
    record.judge(db, other, training={}, divergence=0, test={}, rule_word="eligible", now=T0 + 321)
    record.activate(db, ids["candidate"], T0 + 330)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE learning_candidates SET state='active', decided_by='owner', decided_at=? WHERE id=?",
                   (T0 + 340, other))
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        db.execute("DELETE FROM learning_candidates WHERE id=?", (ids["candidate"],))


def test_a_row_is_never_replaced(held):
    db, ids = held
    for table, key in (("learning_traces", ("id", ids["trace"])), ("learning_gaps", ("id", ids["gap"])),
                       ("learning_candidates", ("id", ids["candidate"])), ("learning_policies", ("id", ids["policy"]))):
        row = dict(zip([c[1] for c in db.execute(f"PRAGMA table_info({table})")],
                       db.execute(f"SELECT * FROM {table} WHERE {key[0]}=?", (key[1],)).fetchone()))
        with pytest.raises(sqlite3.IntegrityError, match="never written twice"):
            db.execute(f"INSERT OR REPLACE INTO {table}({','.join(row)}) VALUES({','.join('?' * len(row))})",
                       tuple(row.values()))
        with pytest.raises(sqlite3.IntegrityError, match="never written twice"):
            db.execute(f"UPDATE {table} SET rowid=rowid+100 WHERE {key[0]}=?", (key[1],))


def test_an_unrefuted_outcome_may_become_wrong_once_before_it_is_final(held):
    db, ids = held
    scope = db.execute("SELECT scope_digest FROM learning_trace_scopes").fetchone()[0]
    record.settle_scope(db, ids["trace"], scope, outcome="unrefuted", at=T0 + 10, final_at=T0 + 100)
    with pytest.raises(sqlite3.IntegrityError, match="settled once"):              # after it is final
        db.execute("UPDATE learning_trace_scopes SET outcome='wrong', outcome_source='owner', settled_at=?",
                   (T0 + 101,))
    with pytest.raises(sqlite3.IntegrityError, match="written once"):
        db.execute("UPDATE learning_trace_scopes SET final_at=?", (T0 + 200,))
    record.settle_scope(db, ids["trace"], scope, outcome="wrong", at=T0 + 50)
    assert db.execute("SELECT outcome, outcome_source FROM learning_trace_scopes").fetchone() == ("wrong", "owner")
    with pytest.raises(sqlite3.IntegrityError, match="settled once"):
        db.execute("UPDATE learning_trace_scopes SET outcome='unrefuted', outcome_source='window'")
    with pytest.raises(sqlite3.IntegrityError, match="settled once"):
        db.execute("UPDATE learning_trace_scopes SET settled_at=?", (T0 + 60,))
