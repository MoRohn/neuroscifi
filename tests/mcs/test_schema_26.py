"""Migration 26 (PREREGISTRATION Correction 48, the critic's rulings Q1, Q10 and Q18; docs/mcs/ARCHITECTURE.md 7.6,
12.2, 14): a proposal's basis may hold the outcome its forward test reached (`due`) and F at that pass (`due_f`), both
or neither, only while `experimenting`, never changed once set, removed by the move that leaves `experimenting`, and
that move never writes the other outcome; a deficiency closes `applied` only at the apply of a proposal resting on it;
what Q18 needs (a `reset` by `lifecycle`, then applied -> withdrawn with reason segment_ended) is allowed already; an
INSERT OR REPLACE over a row's rowid is refused on every MCS table; a prediction's JSON refuses a key written twice and
the integer -0. A file at 25 holding rows in every state is copied, then upgraded with every row as it was; the
statements run again change nothing; the software of schema 25 refuses a file at 26."""
from contextlib import closing
import json
import sqlite3

import pytest

from neuroscifi.instance import checkpoints, evidence, schema, store
from neuroscifi.mcs import contracts, diagnose, lineage
import _before
import _w4_rows as w4
from test_schema import LEARNING_TABLES, NERVOUS_TABLES, SLEEP_TABLES, V1_TABLES, insert as insert_prediction
from test_schema_23 import COLUMNS, DID, PARAM, SCOPE, SOUND, T0, _at, _objects, insert, move, refused, refused_row
from test_schema_25 import PATH, PID, _bytes, _head_24, _state, _statements, dumps

HEAD_25 = "db9bc6e"           # the tree this lane started from: schema 25
BASIS = json.loads(SOUND["mcs_proposals"]["basis"])
DUE_S = BASIS | {"due": "supported", "due_f": 1.75}
DUE_U = BASIS | {"due": "unsupported", "due_f": -1.75}
RAW = SOUND["mcs_proposals"]["basis"][:-1]      # the sound basis without its closing brace, to append raw JSON to


@pytest.fixture
def db(tmp_path):
    conn = store.create(tmp_path / "individual.sqlite", T0)
    evidence.start_epoch(conn, "desk", T0)
    try:
        yield conn
    finally:
        conn.close()


def _basis(db):
    return json.loads(db.execute("SELECT basis FROM mcs_proposals WHERE id=?", (PID,)).fetchone()[0])


def _set(db, basis, **columns):
    sets = ", ".join(["basis=?"] + [f"{c}=?" for c in columns])
    db.execute(f"UPDATE mcs_proposals SET {sets} WHERE id=?", (dumps(basis), *columns.values(), PID))


def _experimenting(db, basis=None):
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    move(db, "experimenting")
    if basis is not None:
        _set(db, basis)


# ---- the words -------------------------------------------------------------------------------------------------------

def test_the_words_of_migration_26_are_the_contracts_words():
    assert schema.MCS_DUE_VERSION == schema.MCS_LAST_VERSION == 26
    assert schema.SCHEMA_VERSION == len(schema.MIGRATIONS) > 28         # Sleep's: tests/sleep; 28: tests/learning
    assert schema._MCS7_BASIS_OPTIONAL == contracts.PROPOSAL_BASIS_OPTIONAL_KEYS == ("paused", "due", "due_f")
    assert schema._MCS7_DUE == contracts.DUE_OUTCOMES == (contracts.SUPPORTED, contracts.UNSUPPORTED)
    assert schema._W7_KINDS == {k: v for k, v in contracts.JSON_KINDS.items() if k in contracts.W4_JSON_KEYS}
    assert contracts.JSON_KINDS["due"] == contracts.DUE_OUTCOMES and contracts.JSON_KINDS["due_f"] == "score"
    assert schema._MCS7_CLOSE_REASONS == contracts.DEFICIENCY_CLOSE_REASONS == (
        "no_longer_holds", "segment_ended", "mechanism_reverted", "setting_off", "no_candidate", "rolled_back",
        "applied")
    # appended last: diagnose reads [:5] and [5], lifecycle [:4] and [1:4], and each still means what it meant
    assert contracts.DEFICIENCY_CLOSE_REASONS[:6] == schema._MCS6_CLOSE_REASONS
    assert "applied" not in contracts.JSON_KINDS["reason"]          # a close reason, not a history reason
    assert contracts.JSON_KINDS["reason"] == schema._W5_KINDS["reason"]
    assert set(schema._TRIGGERS_26) == {
        "mcs_proposals_bounded_json_i", "mcs_proposals_bounded_json_u", "mcs_deficiencies_closed_once",
        "mcs_proposals_due_kept", "mcs_deficiencies_closed_applied", "mcs_predictions_never_replaced",
        "mcs_deficiencies_never_replaced", "mcs_proposals_never_replaced", "mcs_holds_never_replaced",
        "mcs_counts_never_replaced", "mcs_profiles_never_replaced", "mcs_refs_never_replaced",
        "mcs_predictions_shape_i", "mcs_predictions_shape_u"}
    assert not any("due_f" in s or "closed_applied" in s for s in schema.MIGRATIONS[:25])


# ---- A: `due` and `due_f` (Q1) ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("due", [DUE_S, DUE_U, DUE_S | {"due_f": 2}, DUE_U | {"due_f": -999999999.5}])
def test_a_decided_outcome_waits_in_the_basis_while_the_running_score_goes_on(db, due):
    """Set at the crossing; kept through passes that move forward_score, last_a, last_b and paused; written by the
    move to its own word, which removes both keys (and records due_f as that move's forward score, as Q1 allows)."""
    _experimenting(db, due)
    for n in range(3):
        _set(db, due | {"forward_score": -3.5 + n, "last_a": 10 + n, "last_b": 3 + n, "paused": n % 2})
        _set(db, due | {"forward_score": -3.5 + n, "last_a": 10 + n, "last_b": 3 + n, "paused": n % 2})  # again
    assert _basis(db)["due"] == due["due"]
    written = BASIS | {"forward_score": due["due_f"]}
    _set(db, written, state=due["due"], outcome=due["due"])
    assert _basis(db) == written and db.execute("SELECT state FROM mcs_proposals").fetchone() == (due["due"],)


@pytest.mark.parametrize("value", ['"inconclusive"', '"Supported"', '"supported "', '"supported\\u0000"', '""', "1",
                                   "true", "null", '["supported"]', '{"due":"supported"}', '"withdrawn"'])
def test_due_is_one_of_the_two_outcome_words(db, value):
    _experimenting(db)
    text = RAW + f',"due":{value},"due_f":1.5}}'
    refused(db, "UPDATE mcs_proposals SET basis=?", (text,))


@pytest.mark.parametrize("value", ['"1.5"', "null", "true", "[1.5]", "{}", "1e10", "-1e10", "1e400", "-1e400",
                                   "Infinity", "NaN", "-0", "0", "0.0", "-0.0", "-1.5", "1.5 ", "1.5/**/"])
def test_due_f_is_a_finite_score_on_the_side_of_its_word(db, value):
    """Wrong type, out of the score's bounds, non-finite (JSON5 Infinity and NaN, 1e400), -0, 0, the wrong side of 0
    for `supported`, and non-canonical text are refused; 1.5 is taken."""
    _experimenting(db)
    refused(db, "UPDATE mcs_proposals SET basis=?", (RAW + f',"due":"supported","due_f":{value}}}',))
    db.execute("UPDATE mcs_proposals SET basis=?", (RAW + ',"due":"supported","due_f":1.5}',))


@pytest.mark.parametrize("value", ["1.5", "0", "-0.0", "1e-300"])
def test_an_unsupported_due_has_a_negative_f(db, value):
    _experimenting(db)
    refused(db, "UPDATE mcs_proposals SET basis=?", (RAW + f',"due":"unsupported","due_f":{value}}}',))
    db.execute("UPDATE mcs_proposals SET basis=?", (RAW + ',"due":"unsupported","due_f":-1e-300}',))


@pytest.mark.parametrize("basis", [BASIS | {"due": "supported"}, BASIS | {"due_f": 1.75},
                                   BASIS | {"due_f": -1.75, "paused": 1}, BASIS | {"due": "unsupported", "paused": 0}])
def test_due_and_due_f_come_together(db, basis):
    _experimenting(db)
    refused(db, "UPDATE mcs_proposals SET basis=?", (dumps(basis),))


@pytest.mark.parametrize("text", [RAW + ',"due":"supported","due_f":1.5,"due":"supported"}',
                                  RAW + ',"due":"supported","due_f":1.5,"due_f":1.5}',
                                  RAW + ',"due":"supported","due_f":1.5,"d\\u0075e":"supported"}',
                                  RAW + ',"due":"unsupported","due_f":-1,"due_f":-1}'])
def test_no_due_key_is_written_twice(db, text):
    _experimenting(db)
    refused(db, "UPDATE mcs_proposals SET basis=?", (text,))


def test_a_drafted_proposal_holds_no_due(db):
    insert(db, "mcs_deficiencies")
    refused_row(db, "mcs_proposals", basis=dumps(DUE_S))
    insert(db, "mcs_proposals")
    refused(db, "UPDATE mcs_proposals SET basis=?", (dumps(DUE_S),))


@pytest.mark.parametrize("state", ["supported", "approved", "applied"])
@pytest.mark.parametrize("due", [DUE_S, DUE_U])
def test_no_other_open_state_holds_due(db, state, due):
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for step in PATH[state]:
        move(db, step)
    refused(db, "UPDATE mcs_proposals SET basis=?", (dumps(due),), match="keys of its column")
    db.execute("UPDATE mcs_proposals SET basis=?", (dumps(BASIS | {"forward_score": 3.0, "paused": 1}),))


@pytest.mark.parametrize("to, outcome", [("supported", "supported"), ("withdrawn", None), ("inconclusive",
                                                                                           "inconclusive")])
def test_the_move_that_leaves_experimenting_removes_due(db, to, outcome):
    _experimenting(db, DUE_S)
    refused(db, "UPDATE mcs_proposals SET state=?, outcome=?", (to, outcome))           # due carried along
    _set(db, BASIS, state=to, outcome=outcome)
    assert "due" not in _basis(db)


@pytest.mark.parametrize("change", [{"due": "unsupported", "due_f": -1.75}, {"due_f": 1.8}, {"due_f": 99.0},
                                    {"due": "supported", "due_f": 1.7500000000000002}])
def test_a_decided_due_is_never_changed(db, change):
    _experimenting(db, DUE_S)
    refused(db, "UPDATE mcs_proposals SET basis=?", (dumps(DUE_S | change),), match="never decided again")
    assert _basis(db) == DUE_S


def test_a_due_is_not_removed_while_the_proposal_stays_experimenting(db):
    _experimenting(db, DUE_U)
    refused(db, "UPDATE mcs_proposals SET basis=?", (dumps(BASIS),), match="never decided again")
    refused(db, "UPDATE mcs_proposals SET basis=?", (dumps(BASIS | {"paused": 1}),), match="never decided again")


@pytest.mark.parametrize("due, to", [(DUE_S, "unsupported"), (DUE_U, "supported"), (DUE_U, "inconclusive")])
def test_the_outcome_written_is_the_one_decided(db, due, to):
    """A decided test is never re-decided: the move that writes the outcome writes the decided word; an
    `unsupported` due is never written `inconclusive` (a bound was reached: 7.6, Q18)."""
    _experimenting(db, due)
    refused(db, "UPDATE mcs_proposals SET basis=?, state=?, outcome=?", (dumps(BASIS), to, to),
            match="never decided again")


@pytest.mark.parametrize("due, to, outcome", [(DUE_S, "withdrawn", None), (DUE_S, "inconclusive", "inconclusive"),
                                              (DUE_U, "withdrawn", None), (DUE_U, "unsupported", "unsupported")])
def test_the_moves_a_due_proposal_may_make_besides_its_own_word(db, due, to, outcome):
    """A `supported` due whose basis went is withdrawn (lifecycle) or inconclusive (Q18's wording): the schema allows
    both and leaves the choice to the lifecycle; a stand-down withdraws either."""
    _experimenting(db, due)
    _set(db, BASIS, state=to, outcome=outcome)


@pytest.mark.parametrize("due", [DUE_S, DUE_U])
def test_a_forget_ends_a_proposal_with_a_due_in_the_registered_shape(db, due):
    _experimenting(db, due)
    assert lineage.end_proposals(db, {w4.CAP: [PID]}) == {"mcs_proposals_ended": 1}
    assert db.execute("SELECT state, basis FROM mcs_proposals").fetchone() == (
        "ended", dumps({"segment_start": 3, "readings": 11}))


def test_a_proposal_sent_back_to_experimenting_takes_a_new_due(db):
    """approved -> experimenting (the apply's re-check fell) starts the test again from the running score: the old
    due was removed when the outcome was written, and a new crossing sets a new one."""
    _experimenting(db, DUE_S)
    _set(db, BASIS, state="supported", outcome="supported")
    move(db, "approved")
    db.execute("UPDATE mcs_proposals SET state='experimenting', outcome=NULL")
    _set(db, DUE_U)
    _set(db, BASIS, state="unsupported", outcome="unsupported")


# ---- B: a deficiency closed `applied` (Q10) --------------------------------------------------------------------------

CLOSE = "UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason=? WHERE id=?"


def _revision(db, state="applied", value=3, pid=PID):
    n = db.execute("SELECT coalesce(max(revision), 0) + 1 FROM mcs_profiles").fetchone()[0]
    insert(db, "mcs_profiles", revision=n, state=state, value_index=value, proposal_id=pid)


@pytest.mark.parametrize("order", ["close_then_move", "move_then_close"])
def test_the_apply_closes_its_deficiency_applied_in_its_transaction(db, order):
    """The revision first (12.2), then the close and the move in either order, in one store.write; through
    diagnose.close_open, as lifecycle.apply will call it."""
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for step in ("experimenting", "supported", "approved"):
        move(db, step)
    with store.write(db):
        _revision(db)
        if order == "move_then_close":
            db.execute("UPDATE mcs_proposals SET state='applied'")
        assert diagnose.close_open(db, T0 + 5, "applied", scope=SCOPE) == 1
        if order == "close_then_move":
            db.execute("UPDATE mcs_proposals SET state='applied'")
    assert db.execute("SELECT status, close_reason FROM mcs_deficiencies").fetchone() == ("closed", "applied")
    assert db.execute("SELECT state, outcome FROM mcs_proposals").fetchone() == ("applied", "supported")


@pytest.mark.parametrize("state", ["drafted", "experimenting", "supported", "approved"])
def test_no_close_applied_before_the_revision_is_written(db, state):
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for step in PATH[state]:
        move(db, step)
    refused(db, CLOSE, (T0, "applied", DID), match="closes applied only")


def test_no_close_applied_without_a_proposal(db):
    insert(db, "mcs_deficiencies")
    refused(db, CLOSE, (T0, "applied", DID), match="closes applied only")


@pytest.mark.parametrize("after", ["retained", "rolled_back", "withdrawn"])
def test_no_close_applied_once_the_apply_is_over(db, after):
    """Once the proposal is retained, or its revision is no longer the one in force (rolled back, or reset and
    withdrawn), a close `applied` is refused: it could only be a late one."""
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for step in PATH["applied"]:
        move(db, step)
    if after == "retained":
        move(db, "retained")
    else:
        _revision(db, "rolled_back" if after == "rolled_back" else "reset", 1, PID if after == "rolled_back" else None)
        move(db, after) if after == "rolled_back" else db.execute("UPDATE mcs_proposals SET state='withdrawn'")
    refused(db, CLOSE, (T0, "applied", DID), match="closes applied only")


def test_no_close_applied_while_the_applied_revision_is_another_proposals(db):
    """The revision in force must name the proposal resting on this deficiency; one resting on another deficiency of
    another scope, applied, does not let this one close `applied`."""
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for step in PATH["approved"]:
        move(db, step)
    other = "md_" + "4" * 32
    insert(db, "mcs_deficiencies", id=other, scope_digest="f" * 16)
    refused(db, CLOSE, (T0, "applied", other), match="closes applied only")
    _revision(db)
    refused(db, CLOSE, (T0, "applied", other), match="closes applied only")
    db.execute(CLOSE, (T0, "applied", DID))


def test_no_close_applied_when_the_revision_in_force_is_not_its_proposals_own(db):
    """The revision read is the latest of the scope, and it must name this deficiency's proposal: (a) an applied
    proposal whose rollback revision is written but which has not moved yet; (b) a later proposal of the same scope,
    approved, while the revision in force is the earlier (retained) proposal's apply."""
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for step in PATH["applied"]:
        move(db, step)
    _revision(db, "rolled_back", 1, PID)                                  # (a) rolled back, not yet moved
    refused(db, CLOSE, (T0, "applied", DID), match="closes applied only")
    move(db, "rolled_back")
    db.execute(CLOSE, (T0, "no_candidate", DID))
    scope, epoch = SCOPE, SOUND["mcs_deficiencies"]["epoch_digest"]
    first_did = w4.deficiency(db, scope, epoch)
    first = w4.draft(db, scope, epoch, first_did, to_index=2)                         # from 1, in force again
    w4.advance(db, first, "experimenting", "supported", "approved", "applied", "retained")
    w4.close(db, first_did, "no_candidate")
    second_did = w4.deficiency(db, scope, epoch)
    second = w4.draft(db, scope, epoch, second_did, to_index=4)
    w4.advance(db, second, "experimenting", "supported", "approved")
    refused(db, CLOSE, (T0, "applied", second_did), match="closes applied only")      # (b)


def test_the_other_close_reasons_are_as_they_were(db):
    insert(db, "mcs_deficiencies")
    for bad in ("Applied", "applied ", "apply", "applied\x00", "retained"):
        refused(db, CLOSE, (T0, bad, DID))
    db.execute(CLOSE, (T0, "no_candidate", DID))
    refused(db, "UPDATE mcs_deficiencies SET close_reason='applied'", match="closed once")


# ---- C: what Q18 needs is allowed already ----------------------------------------------------------------------------

@pytest.mark.parametrize("named", [True, False])
def test_an_applied_proposal_whose_segment_ended_is_reset_by_lifecycle_then_withdrawn_segment_ended(db, named):
    """A `reset` revision to the default written by `lifecycle` (naming the proposal or not), then applied ->
    withdrawn with a history entry of reason segment_ended, in one store.write; the outcome stays `supported`."""
    assert ("applied", "withdrawn") in contracts.PROPOSAL_TRANSITIONS and "lifecycle" in contracts.PROFILE_BY
    assert "segment_ended" in contracts.JSON_KINDS["reason"]
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for step in PATH["applied"]:
        move(db, step)
    history = json.loads(SOUND["mcs_proposals"]["history"])
    history.append(w4.entry("withdrawn", at=T0 + 9, by="system", version=9, reason="segment_ended"))
    refused(db, "UPDATE mcs_proposals SET state='withdrawn', history=?", (dumps(history),), match="rolled back first")
    with store.write(db):
        insert(db, "mcs_profiles", revision=2, state="reset", value_index=1, proposal_id=PID if named else None,
               by="lifecycle")
        db.execute("UPDATE mcs_proposals SET state='withdrawn', history=?, content_key=NULL, updated_at=?",
                   (dumps(history), T0 + 9))
    assert db.execute("SELECT state, outcome FROM mcs_proposals").fetchone() == ("withdrawn", "supported")
    refused(db, "UPDATE mcs_proposals SET state='retained'")


def test_a_reset_is_to_the_default_only(db):
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for step in PATH["applied"]:
        move(db, step)
    refused_row(db, "mcs_profiles", revision=2, state="reset", value_index=2, proposal_id=None, by="lifecycle")


# ---- D: no REPLACE over a rowid --------------------------------------------------------------------------------------

def _rows_of_every_table(db):
    """One row of each MCS table at rowid 1 (the sound ones, a prediction with a reference), and an open deficiency of
    another scope for a second proposal to rest on."""
    for n in (7, 8):
        db.execute("INSERT INTO pending(id,epoch,kind,scope,question,created_at) VALUES(?,'desk','ask','x','q',?)",
                   (n, T0))
    insert_prediction(db)
    db.execute("INSERT INTO mcs_refs VALUES('prediction', ?, 'question', '7')", ("mpr_" + "0" * 32,))
    for table in ("mcs_deficiencies", "mcs_proposals"):
        insert(db, table)
    for step in PATH["approved"]:
        move(db, step)
    for table in ("mcs_profiles", "mcs_holds", "mcs_counts"):
        insert(db, table)
    insert(db, "mcs_deficiencies", id=OTHER_DID, scope_digest="e" * 16)


OTHER_DID = "md_" + "5" * 32
ALL = ("mcs_predictions", "mcs_refs", "mcs_deficiencies", "mcs_proposals", "mcs_profiles", "mcs_holds", "mcs_counts")
# a second row each table takes (with no rowid named): a new key, and what its other triggers ask
SECOND = {"mcs_predictions": {"id": "mpr_" + "9" * 32}, "mcs_refs": {"ref_id": "8"},
          "mcs_deficiencies": {"id": "md_" + "9" * 32, "scope_digest": "d" * 16},
          "mcs_proposals": {"id": "mp_" + "9" * 32, "content_key": "b" * 32, "scope_digest": "e" * 16,
                            "deficiency_id": OTHER_DID, "state": "drafted", "outcome": None},
          "mcs_profiles": {"revision": 2, "state": "reset", "value_index": 1, "proposal_id": None},
          "mcs_holds": {"id": "mh_" + "9" * 32}, "mcs_counts": {"event": "applied"}}


@pytest.mark.parametrize("table", ALL)
def test_an_insert_or_replace_naming_a_rowid_is_refused(db, table):
    """A REPLACE would delete the row it collides with, without the delete triggers; a rowid below 1 no writer
    names. The second row, sound, is refused with rowid 1, 0 or -5 by every verb, the table left as it was; it is
    taken with no rowid named."""
    _rows_of_every_table(db)
    cols = [c[1] for c in db.execute(f"PRAGMA table_info({table})")]
    before = db.execute(f"SELECT rowid, * FROM {table} ORDER BY rowid").fetchall()
    assert before[0][0] == 1
    row = dict(zip(cols, before[0][1:])) | SECOND[table]
    for rowid in (1, 0, -5):
        for verb in ("INSERT OR REPLACE", "REPLACE", "INSERT"):
            with pytest.raises(sqlite3.IntegrityError, match="never rewritten|inserted once"):
                db.execute(f"{verb} INTO {table}(rowid, {', '.join(cols)}) VALUES(?, {', '.join('?' * len(cols))})",
                           (rowid, *row.values()))
    assert db.execute(f"SELECT rowid, * FROM {table} ORDER BY rowid").fetchall() == before
    db.execute(f"INSERT OR REPLACE INTO {table}({', '.join(cols)}) VALUES({', '.join('?' * len(cols))})",
               tuple(row.values()))
    assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == len(before) + 1


@pytest.mark.parametrize("table", ["mcs_predictions", "mcs_holds", "mcs_counts"])
def test_an_insert_with_a_null_or_a_new_rowid_is_taken(db, table):
    _rows_of_every_table(db)
    cols = [c[1] for c in db.execute(f"PRAGMA table_info({table})")]
    row = dict(zip(cols, db.execute(f"SELECT * FROM {table}").fetchone()))
    new = {"mcs_predictions": [{"id": "mpr_" + h * 32} for h in "9a"],
           "mcs_holds": [{"id": "mh_" + h * 32} for h in "9a"],
           "mcs_counts": [{"event": e} for e in ("retained", "withdrawn")]}[table]
    sql = f"INSERT INTO {table}(rowid, {', '.join(cols)}) VALUES(?, {', '.join('?' * len(cols))})"
    db.execute(sql, (None, *(row | new[0]).values()))
    db.execute(sql, (1000, *(row | new[1]).values()))
    assert db.execute(f"SELECT count(*), max(rowid) FROM {table}").fetchone() == (3, 1000)


# ---- E: a prediction's JSON: no key twice, no -0 ---------------------------------------------------------------------

@pytest.fixture
def ledger(db):
    for n in (7, 8):
        db.execute("INSERT INTO pending(id,epoch,kind,scope,question,created_at) VALUES(?,'desk','ask','x','q',?)",
                   (n, T0))
    return db


@pytest.mark.parametrize("text", ['{"p":0.7,"llr":1.25,"p":0.7}', '{"p":0.7,"llr":1.25,"\\u0070":0.1}',
                                  '{"p":0.7,"llr":{"value":1,"value":0}}', '{"p":0.7,"llr":[{"p":1,"p":1}]}',
                                  '{"p":0.7,"llr":-0}', '{"p":0.7,"llr":[1,-0]}', '{"p":0.7,"llr":[-0]}',
                                  '{"p":0.7,"llr":[-0,2]}', '{"value":-0}'])
def test_a_distribution_has_no_key_twice_and_no_minus_zero(ledger, text):
    with pytest.raises(sqlite3.IntegrityError):
        insert_prediction(ledger, distribution=text)


@pytest.mark.parametrize("text", ['{"p":0.7,"llr":-0.0}', '{"p":0.7,"llr":[1,-0.5,0]}', '{"p":0.7,"llr":1e-0}',
                                  '{"p":0.7,"llr":{"value":1,"p":0}}', '{"p":0,"llr":-10}'])
def test_a_distribution_without_them_is_taken(ledger, text):
    insert_prediction(ledger, distribution=text)


@pytest.mark.parametrize("text", ['{"value":1,"value":1}', '{"value":-0}', '{"value":1,"\\u0076alue":0}'])
def test_an_outcome_has_no_key_twice_and_no_minus_zero(ledger, text):
    insert_prediction(ledger)
    settle = "UPDATE mcs_predictions SET status='settled', outcome=?, outcome_source='owner', settled_at=?"
    refused(ledger, settle, (text, T0 + 1))
    with pytest.raises(sqlite3.IntegrityError):
        insert_prediction(ledger, id="mpr_" + "8" * 32, target_ref="8", status="settled", outcome=text,
                          outcome_source="owner", settled_at=T0 + 1)
    ledger.execute(settle, ('{"value":0}', T0 + 1))


# ---- F: the upgrade from 25 ------------------------------------------------------------------------------------------

def _populated_25(path, monkeypatch):
    """A file at 25, written by the software of 25: a proposal in each of the 13 states (each its own scope), their
    deficiencies open or closed with each reason of 25, revisions applied, rolled back and reset by each writer, a
    basis holding `paused`, holds (one cleared), counts, and two predictions (one settled) with their references."""
    _at(monkeypatch, path, 25)
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:25])
        m.setattr(schema, "SCHEMA_VERSION", 25)
        m.setattr(store, "SCHEMA_VERSION", 25)
        m.setattr(store, "SAFETY_COPY_LAST", 25)  # (the safety copy as that software took it)
        old = store.open_existing(path)
        reasons = iter(schema._MCS6_CLOSE_REASONS)
        with store.write(old):
            e = lineage.digest(old, "desk")
            for n, state in enumerate(PATH):
                scope = lineage.digest(old, "desk", "camera", f"cam-{n}")
                did = w4.deficiency(old, scope, e)
                pid = w4.draft(old, scope, e, did)
                if n == 1:
                    old.execute("UPDATE mcs_proposals SET basis=? WHERE id=?", (dumps(BASIS | {"paused": 1}), pid))
                w4.advance(old, pid, *PATH[state])
                if state == "ended":
                    lineage.end_proposals(old, {w4.CAP: [pid]})
                if state == "retained":           # resets after it, one by each writer
                    for k, by in enumerate(schema._MCS6_PROFILE_BY):
                        old.execute(w4._PROFILE, (scope, e, PARAM, 2 + k, w4.DEFAULT, "reset", None, T0 + 9, 7,
                                                  dumps({"a": 1, "b": 2, "segment_start": 0}), by))
                if state not in contracts.PROPOSAL_OPEN_STATES:
                    reason = next(reasons, None)
                    if reason is not None:
                        w4.close(old, did, reason)
            w4.hold(old, lineage.digest(old, "desk", "camera", "cam-0"))
            old.execute("INSERT INTO mcs_holds VALUES(?, 'all', NULL, NULL, ?, 'owner', 'owner_pause', NULL, NULL)",
                        ("mh_" + "9" * 32, T0))
            old.execute("UPDATE mcs_holds SET cleared_at=?, cleared_by='owner' WHERE target='all'", (T0 + 1,))
            old.execute("INSERT INTO mcs_counts VALUES(?, 'drafted', 13)", (w4.CAP,))
            for n in (7, 8):
                old.execute("INSERT INTO pending(id,epoch,kind,scope,question,created_at) VALUES(?,'desk','ask','x',"
                            "'q',?)", (n, T0))
            insert_prediction(old)
            insert_prediction(old, id="mpr_" + "8" * 32, target_ref="8", status="settled", outcome='{"value":1}',
                              outcome_source="owner", settled_at=T0 + 1)
            old.execute("INSERT INTO mcs_refs VALUES('prediction', ?, 'question', '7')", ("mpr_" + "0" * 32,))
        old.close()
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == 25
        assert {s for (s,) in raw.execute("SELECT state FROM mcs_proposals")} == set(contracts.PROPOSAL_STATES)
        assert {r for (r,) in raw.execute("SELECT close_reason FROM mcs_deficiencies")} == \
            set(schema._MCS6_CLOSE_REASONS) | {None}
        assert {b for (b,) in raw.execute("SELECT by FROM mcs_profiles")} == set(schema._MCS6_PROFILE_BY)


def test_a_file_at_25_with_rows_in_every_state_is_copied_and_upgraded_with_every_row_as_it_was(tmp_path, monkeypatch):
    path = tmp_path / "at25.sqlite"
    _populated_25(path, monkeypatch)
    before = _bytes(path)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        taken = checkpoints.listing(db)
        assert len(taken) == 1 and taken[0]["status"] == "valid"           # the safety copy, at 25
        assert checkpoints.verify(db, taken[0]["id"], T0 + 20)["ok"]
    finally:
        db.close()
    after = _bytes(path)
    assert set(after) == set(before) | set(SLEEP_TABLES) | set(LEARNING_TABLES) | set(NERVOUS_TABLES) \
        | set(V1_TABLES)                                                                    # 27-29, 34: empty
    assert {t: r for t, r in after.items() if t not in ("checkpoints", "counters")} == \
        {t: r for t, r in before.items() if t not in ("checkpoints", "counters")} | \
        dict.fromkeys((*SLEEP_TABLES, *LEARNING_TABLES, *NERVOUS_TABLES, *V1_TABLES), [])
    with closing(sqlite3.connect(path)) as raw:                         # the statements of 26 run again: nothing
        objects = _objects(path)
        raw.executescript("BEGIN IMMEDIATE;" + schema.MIGRATIONS[25] + ";COMMIT;")
        assert raw.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert raw.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    assert _bytes(path) == after and _objects(path) == objects
    store.open_existing(path).close()                                   # a second open changes nothing
    assert _bytes(path) == after
    with closing(sqlite3.connect(path)) as raw:                         # every stored row is still writable as it is
        raw.execute("UPDATE mcs_deficiencies SET measure=measure WHERE status='open'")
        raw.execute("UPDATE mcs_proposals SET basis=basis, history=history WHERE state IN (%s)"
                    % schema._OPEN)


@pytest.mark.parametrize("version", [21, 22, 23, 24, 25])
def test_new_and_upgraded_files_hold_the_same_schema_objects_with_one_safety_copy(tmp_path, monkeypatch, version):
    store.create(tmp_path / "new.sqlite", T0).close()
    path = tmp_path / f"from{version}.sqlite"
    _at(monkeypatch, path, version)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION and len(checkpoints.listing(db)) == 1
    finally:
        db.close()
    assert _objects(path) == _objects(tmp_path / "new.sqlite")
    assert {("trigger", n) for n in schema._TRIGGERS_26} <= {(t, n) for t, n, _, _ in _objects(path)}


def test_a_failure_at_any_statement_of_26_leaves_the_file_at_25_byte_for_byte(tmp_path, monkeypatch):
    source = tmp_path / "at25.sqlite"
    _populated_25(source, monkeypatch)
    before = source.read_bytes()
    statements = _statements(schema.MIGRATIONS[25])
    assert len(statements) == 2 * len(schema._TRIGGERS_26)              # a DROP and a CREATE each
    for k in range(len(statements) + 1):
        path = tmp_path / f"fail{k}.sqlite"
        path.write_bytes(before)
        failing = "".join(statements[:k]) + "\nSELECT * FROM no_such_table_26;" + "".join(statements[k:])
        with monkeypatch.context() as m:
            m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:25] + [failing])
            with closing(sqlite3.connect(path)) as raw:
                with pytest.raises(sqlite3.OperationalError, match="no_such_table_26"):
                    schema.migrate(raw)
                assert not raw.in_transaction and raw.execute("PRAGMA user_version").fetchone()[0] == 25
        assert path.read_bytes() == before, k
        path.unlink()


def test_a_failure_in_26_comes_after_the_safety_copy_and_the_next_open_finishes(tmp_path, monkeypatch):
    path = tmp_path / "at25.sqlite"
    _populated_25(path, monkeypatch)
    before = _state(path)
    statements = _statements(schema.MIGRATIONS[25])
    failing = "".join(statements[:5]) + "\nSELECT * FROM no_such_table_26;" + "".join(statements[5:])
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:25] + [failing])
        with pytest.raises(sqlite3.OperationalError):
            store.open_existing(path)
    after = _state(path)
    assert after[0] == 25 and after[1] == before[1] and len(after[2]["checkpoints"]) == 1
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION and len(checkpoints.listing(db)) == 1
    finally:
        db.close()


def test_the_software_of_schema_25_refuses_a_file_at_26(tmp_path, monkeypatch):
    where = tmp_path / "head"
    where.mkdir()
    monkeypatch.setattr("test_schema_25.HEAD_24", HEAD_25)
    src = _head_24(where)
    path = tmp_path / "at26.sqlite"
    store.create(path, T0).close()
    kept = path.read_bytes()
    (where / "open.py").write_text("import sys\nfrom neuroscifi.instance import store\n"
                                   "try:\n    store.open_existing(sys.argv[1])\nexcept Exception as e:\n    print(e)\n")
    said = _before.run(src, where, where / "open.py", path).stdout
    assert said.startswith(f"Instance schema {schema.SCHEMA_VERSION} is newer than this software (25)")
    assert path.read_bytes() == kept


# ---- the database's own words, read from the triggers a file at 26 holds -------------------------------------------

def test_the_due_words_the_database_allows_are_exactly_the_contracts(db):
    """Every word contracts.py fixes and its near misses, as `due` with a due_f on the matching side, against the
    proposal triggers the file holds: only DUE_OUTCOMES pass."""
    from test_schema_25 import _candidates
    _experimenting(db)
    allowed = set()
    for word in _candidates(contracts.DUE_OUTCOMES):
        for f in (1.5, -1.5):
            try:
                db.execute("SAVEPOINT probe")
                db.execute("UPDATE mcs_proposals SET basis=?", (dumps(BASIS | {"due": word, "due_f": f}),))
                allowed.add(word)
            except sqlite3.IntegrityError:
                pass
            finally:
                db.execute("ROLLBACK TO probe")
                db.execute("RELEASE probe")
    assert allowed == set(contracts.DUE_OUTCOMES)


def test_a_deficiency_closed_applied_is_counted_in_the_columns_reason(db):
    """closed_at and the reason of an applied close are those the caller gives (diagnose.close_open: the later of now
    and opened_at), and the row keeps COLUMNS' shape."""
    insert(db, "mcs_deficiencies")
    insert(db, "mcs_proposals")
    for step in PATH["applied"]:
        move(db, step)
    db.execute(CLOSE, (T0 + 3, "applied", DID))
    row = dict(zip(COLUMNS["mcs_deficiencies"], db.execute("SELECT * FROM mcs_deficiencies").fetchone()))
    assert (row["status"], row["closed_at"], row["close_reason"]) == ("closed", T0 + 3, "applied")
