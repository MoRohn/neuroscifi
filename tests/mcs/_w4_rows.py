"""Wave 4 rows written as the writers (mcs/diagnose.py, lifecycle.py, sentinel.py: later lanes) will write them,
through the database's rules: canonical JSON of each column's keys, a proposal drafted from the value in force, moved
along 12.2 with its outcome, applied after its revision, rolled back after a rollback revision. For the tests of
tests/mcs only; nothing here is product code."""
import json
import secrets

from neuroscifi.instance import store
from neuroscifi.mcs import contracts, lineage, registry

T0 = 1_800_000_000.0
CAP = contracts.PLASTICITY_CAPABILITY
PARAM = registry.READING_ERROR
DEFAULT = registry.PARAMETERS[PARAM].default
_OUTCOME = {"drafted": None, "experimenting": None, "unsupported": "unsupported", "inconclusive": "inconclusive"}


def dumps(value):
    """JSON as the writers store it: canonical, as SQLite's json() writes it."""
    return json.dumps(value, separators=(",", ":"))


def entry(state, at=T0, by="system", version=1, **more):
    return {"state": state, "at": at, "by": by, "state_version": version, **more}


def in_force(db, scope):
    row = db.execute("SELECT value_index FROM mcs_profiles WHERE scope_digest=? AND parameter=? ORDER BY revision "
                     "DESC LIMIT 1", (scope, PARAM)).fetchone()
    return DEFAULT if row is None else row[0]


def deficiency(db, scope, epoch, *, a=9, b=3, segment_start=2, to_index=3, variant="V1", version=None):
    """An open score-gap deficiency of the scope (`epoch`: its epoch's digest). Returns its id."""
    did = contracts.DEFICIENCY_ID_PREFIX + secrets.token_hex(16)
    db.execute("INSERT INTO mcs_deficiencies VALUES(?,?,?,?,'score_gap',?,?,?,'open',NULL,NULL)",
               (did, CAP, scope, epoch, dumps({"a": a, "b": b, "segment_start": segment_start, "to_index": to_index,
                                               "variant": variant}),
                T0, store.state_version(db) if version is None else version))
    return did


def close(db, did, reason="no_longer_holds"):
    db.execute("UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason=? WHERE id=?",
               (T0 + 1, reason, did))


def draft(db, scope, epoch, did, *, to_index=3, key=True, a=9, b=3, segment_start=2):
    """A proposal drafted on the deficiency from the scope's value in force. Returns its id."""
    pid = contracts.PROPOSAL_ID_PREFIX + secrets.token_hex(16)
    start = in_force(db, scope)
    db.execute("INSERT INTO mcs_proposals VALUES(?,?,?,?,?,?,?,?,?,'V1',?,'drafted',NULL,?,?,?)",
               (pid, lineage.content_key(db, scope, PARAM, start, to_index, did) if key else None, CAP, PARAM, scope,
                epoch, did, start, to_index,
                dumps({"a": a, "b": b, "segment_start": segment_start, "forward_score": 0.0, "last_a": a,
                       "last_b": b}), dumps([entry("drafted")]), T0, T0))
    return pid


_PROFILE = "INSERT INTO mcs_profiles(scope_digest,epoch_digest,parameter,revision,value_index,state,proposal_id," \
    "applied_at,applied_state_version,basis,by) VALUES(?,?,?,?,?,?,?,?,?,?,?)"


def advance(db, pid, *states, back_to=DEFAULT, by="sentinel"):
    """Move a proposal along `states` as the lifecycle will: the outcome with the state; an apply after its revision
    (the proposal's to_index) is written; a rollback or a withdrawal of an applied proposal after a rolled_back
    revision (to `back_to`, written by `by`) is written."""
    for state in states:
        scope, old, to_index, e = db.execute("SELECT scope_digest, state, to_index, epoch_digest FROM mcs_proposals "
                                             "WHERE id=?", (pid,)).fetchone()
        nxt = db.execute("SELECT coalesce(max(revision), 0) + 1 FROM mcs_profiles WHERE scope_digest=? "
                         "AND parameter=?", (scope, PARAM)).fetchone()[0]
        if state == "applied":
            db.execute(_PROFILE, (scope, e, PARAM, nxt, to_index, "applied", pid, T0, store.state_version(db),
                                  dumps({"a": 12, "b": 3, "segment_start": 2}), "lifecycle"))
        if old == "applied" and state in ("withdrawn", "rolled_back"):
            db.execute(_PROFILE, (scope, e, PARAM, nxt, back_to, "rolled_back", pid, T0, store.state_version(db),
                                  dumps({"a": 14, "b": 3, "segment_start": 2}), by))
        if state == "withdrawn":
            db.execute("UPDATE mcs_proposals SET state=? WHERE id=?", (state, pid))
        else:
            db.execute("UPDATE mcs_proposals SET state=?, outcome=? WHERE id=?",
                       (state, _OUTCOME.get(state, contracts.SUPPORTED), pid))


def hold(db, scope, reason="reversals"):
    hid = contracts.HOLD_ID_PREFIX + secrets.token_hex(16)
    db.execute("INSERT INTO mcs_holds VALUES(?, 'scope', ?, ?, ?, 'sentinel', ?, NULL, NULL)",
               (hid, CAP, scope, T0, reason))
    return hid
