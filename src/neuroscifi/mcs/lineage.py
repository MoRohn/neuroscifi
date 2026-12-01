"""What a forget and a restore do to MCS rows, and the digest that stands for a scope or an epoch in every MCS table
(docs/mcs/ARCHITECTURE.md 2, 3.1, 3.3).

No MCS table holds a scope, epoch or partner name: a scope (one camera root or one word partner of one epoch) and an
epoch are held as `digest` values, salted with the instance id as governance.root_digest is. An MCS row rests on

- its scope (`scope_digest`): the scope must still hold a learning reading (a journal event with consent 'learn', or
  a consolidated reading, of that epoch, channel and root);
- its epoch (`epoch_digest`, and an `mcs_refs` row of kind 'epoch'): the epoch must still hold a learning reading;
- what it names (`target_kind` 'question' with `target_ref`, and `mcs_refs` rows of kind 'question' and 'reading'):
  the owner's question (`pending.id`) and each reading (by its journal position, `seq`, which an event and its
  consolidated reading share).

When any of these is gone the row goes, with its references, in the transaction that removed it.

And more than that (ADR-091 decision 3): a stored figure (a change alarm's llr, an epoch match's posterior) was computed
jointly from the readings of its epoch, and a match's from those of every epoch, so it would give away a reading that
left after it was issued. Therefore whenever a learning reading leaves an epoch (an owner's forget that removes it, or an
expiry that does not keep it as a consolidated reading), every prediction whose epoch (`epoch_digest`, or an `epoch`
reference) is that epoch or an epoch that continues it (epoch_links: it pools those readings) goes, and every epoch
match goes. An expiry that keeps the reading consolidated removes nothing: the reading is still held.

A forget finds the rows through the digest columns and `mcs_refs` (both indexed), never by reading JSON. MCS adds no
forget kind and no tombstone. A restored or rewritten copy is purged by the same test against what the copy still holds,
after every other replay, and keeps only the rows the live file still holds (replay's `live`): a row the live file
deleted for any reason, a forget above all, never comes back from an archive taken before it.

Retention (ARCHITECTURE 3.3, `retain`) is here too, as deleting MCS rows is this module's: called by mcs/ledger.py at
every recorded decision while observing and by governance.sweep whatever the setting.

Called only by instance/governance.py (every forget of readings and the sweep's expiry: readings_forgotten, which tests
only what was removed; the catch-up after a forget it was not told of: purge_orphans; the sweep: retain),
instance/checkpoints.py (replay) and mcs/ledger.py. A forget of web memory, a dataset or a conversation removes nothing
an MCS row rests on and calls nothing here.
Wave 1: the tables of migration 22 (`mcs_predictions`, `mcs_refs`). Migration 23 (Wave 4) adds what readings_forgotten
and replay must do to `mcs_deficiencies`, `mcs_proposals`, `mcs_profiles` and the scope rows of `mcs_holds`.
"""
from __future__ import annotations

import hashlib
import json

from ..instance import store
from . import contracts

_CHUNK = 300        # ids per DELETE statement
DAY = 86_400.0
_MATCH = contracts.STORED_FAMILIES[1]
_OPEN, _, _VOID, _EXPIRED = contracts.PREDICTION_STATUSES
# An owner's question the executive closed because nobody answered it (executive.EXPIRED; this module may not import
# the executive): its prediction ran out. Any other closed question was answered or withdrawn: its prediction is void.
_RAN_OUT = "expired:%"

# A reading is held while its journal event or its consolidated reading is (the same seq).
_READING_GONE = ("(r.ref_kind='reading' "
                 "AND NOT EXISTS (SELECT 1 FROM evidence e WHERE e.seq=CAST(r.ref_id AS INTEGER)) "
                 "AND NOT EXISTS (SELECT 1 FROM evidence_consolidated c WHERE c.seq=CAST(r.ref_id AS INTEGER)))")
# A prediction no longer supported, as SQL over the row p (parameters: the digests of the epochs and of the scopes
# that still hold a learning reading, each a JSON list).
_UNSUPPORTED = (
    "(p.epoch_digest IS NOT NULL AND p.epoch_digest NOT IN (SELECT value FROM json_each(:epochs))) "
    "OR (p.scope_digest IS NOT NULL AND p.scope_digest NOT IN (SELECT value FROM json_each(:scopes))) "
    "OR (p.target_kind='question' AND NOT EXISTS (SELECT 1 FROM pending q WHERE q.id=CAST(p.target_ref AS INTEGER))) "
    "OR EXISTS (SELECT 1 FROM mcs_refs r WHERE r.owner_kind='prediction' AND r.owner_id=p.id AND ("
    "(r.ref_kind='epoch' AND r.ref_id NOT IN (SELECT value FROM json_each(:epochs))) "
    "OR (r.ref_kind='question' AND NOT EXISTS (SELECT 1 FROM pending q WHERE q.id=CAST(r.ref_id AS INTEGER))) "
    f"OR {_READING_GONE}))")
# The camera and word roots of one epoch that hold a learning reading.
_SCOPES = ("SELECT channel, root FROM evidence WHERE epoch=?1 AND consent='learn' AND channel IN ('camera','word') "
           "UNION SELECT channel, root FROM evidence_consolidated WHERE epoch=?1 AND channel IN ('camera','word')")


def present(db) -> bool:
    """Whether this file has the MCS tables of Wave 1 (schema 22)."""
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mcs_predictions'"
                      ).fetchone() is not None


def _digest(salt, epoch, channel, root):
    text = json.dumps([salt, epoch, channel, root], ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()[:contracts.DIGEST_HEX]


def digest(db, epoch, channel=None, root=None) -> str:
    """The digest that stands for a scope (epoch, channel 'camera' or 'word', root) or, with no channel and root, for
    an epoch: the first 16 hex of sha256 of (instance id, epoch, channel, root), written as one JSON list so that no
    two inputs share a text. Salted as governance.root_digest is: it hides a name from a reader who does not know it,
    but anyone holding the file can confirm a guessed name while the scope exists (ARCHITECTURE 17)."""
    if (channel is None) != (root is None) or (channel is not None and channel not in contracts.SCOPE_KINDS):
        raise ValueError(f"a scope's channel is one of {contracts.SCOPE_KINDS} with a root; an epoch has neither")
    return _digest(store.birth(db)["instance_id"], epoch, channel, root)


def _live_epochs(db, salt):
    """{digest: name} of the epochs that hold a learning reading."""
    return {_digest(salt, name, None, None): name for (name,) in db.execute(
        "SELECT name FROM epochs e WHERE EXISTS (SELECT 1 FROM evidence v WHERE v.epoch=e.name AND v.consent='learn') "
        "OR EXISTS (SELECT 1 FROM evidence_consolidated c WHERE c.epoch=e.name)")}


def _live_scopes(db, salt, epochs):
    """The digests of the scopes of `epochs` (names) that hold a learning reading."""
    return {_digest(salt, epoch, channel, root) for epoch in epochs for channel, root in db.execute(_SCOPES, (epoch,))}


def _delete(db, ids):
    """Delete these predictions and their references; {table: rows deleted}, without the zeros."""
    predictions = refs = 0
    for start in range(0, len(ids), _CHUNK):
        chunk = ids[start:start + _CHUNK]
        marks = ",".join("?" * len(chunk))
        refs += db.execute(f"DELETE FROM mcs_refs WHERE owner_kind='prediction' AND owner_id IN ({marks})",
                           chunk).rowcount
        predictions += db.execute(f"DELETE FROM mcs_predictions WHERE id IN ({marks})", chunk).rowcount
    return {table: n for table, n in (("mcs_predictions", predictions), ("mcs_refs", refs)) if n}


def held(db) -> bool:
    """Whether this file holds any MCS row (one indexed read; False without the MCS tables)."""
    return present(db) and db.execute("SELECT 1 FROM mcs_predictions LIMIT 1").fetchone() is not None


def purge_orphans(db, *, lost=()) -> dict:
    """Delete every MCS row that what this file holds no longer supports (the module's docstring), testing every row:
    the replay of a restore or rewrite (replay), and the catch-up after forgets this module was not told of
    (governance: a forget made by software older than schema 22 still running on the file; `lost`: {epoch: the state
    version of the latest such forget}, whose rows issued before it, and every epoch match issued before it, go as in
    readings_forgotten). Every forget and the
    sweep test only what they removed (readings_forgotten). Caller owns the transaction. Checkpoints are not touched:
    the forget that removed what a row rests on already marked the archives that may hold it stale. Returns {table:
    rows deleted} ({} after one read for a file with no MCS row or no MCS tables)."""
    if not held(db):
        return {}
    salt = store.birth(db)["instance_id"]
    doomed = set(_of_epochs(db, salt, lost))
    epochs = _live_epochs(db, salt)
    scoped = {d for (d,) in db.execute("SELECT DISTINCT epoch_digest FROM mcs_predictions "
                                       "WHERE scope_digest IS NOT NULL")}
    scopes = _live_scopes(db, salt, [epochs[d] for d in sorted(scoped) if d in epochs])
    doomed |= {i for (i,) in db.execute(f"SELECT p.id FROM mcs_predictions p WHERE {_UNSUPPORTED}",
                                        {"epochs": json.dumps(sorted(epochs)), "scopes": json.dumps(sorted(scopes))})}
    return _delete(db, sorted(doomed))


def scope_live(db, epoch, channel, root) -> bool:
    """Whether one scope still holds a learning reading: index seeks only (evidence_tally, consolidated tally)."""
    return bool(db.execute(
        "SELECT EXISTS (SELECT 1 FROM evidence WHERE epoch=?1 AND consent='learn' AND sample_id IS NULL "
        "AND channel=?2 AND root=?3) OR EXISTS (SELECT 1 FROM evidence WHERE epoch=?1 AND consent='learn' "
        "AND sample_id IS NOT NULL AND channel=?2 AND root=?3) OR EXISTS (SELECT 1 FROM evidence_consolidated "
        "WHERE epoch=?1 AND channel=?2 AND root=?3)", (epoch, channel, root)).fetchone()[0])


def epoch_live(db, epoch) -> bool:
    """Whether one epoch still holds a learning reading."""
    return bool(db.execute(
        "SELECT EXISTS (SELECT 1 FROM evidence WHERE epoch=?1 AND consent='learn') OR EXISTS (SELECT 1 FROM "
        "evidence_consolidated WHERE epoch=?1)", (epoch,)).fetchone()[0])


_FROM_VALUES = "SELECT r.owner_id FROM json_each(:v) j CROSS JOIN"


def _of(db, sql, value):
    return {i for (i,) in db.execute(sql, (value,))}


def _ids(db, sql, values):
    """The prediction ids a query over a JSON list of values (bound as :v) returns."""
    return {i for (i,) in db.execute(sql, {"v": json.dumps(sorted(values))})} if values else set()


def reading_held(db, seq) -> bool:
    """Whether a reading (a journal event or a consolidated reading of that seq) is held."""
    return bool(db.execute("SELECT EXISTS (SELECT 1 FROM evidence WHERE seq=?1) OR EXISTS (SELECT 1 FROM "
                           "evidence_consolidated WHERE seq=?1)", (seq,)).fetchone()[0])


def _of_epochs(db, salt, epochs):
    """The ids of the predictions a reading leaving one of `epochs` takes with it: those whose epoch, or an epoch they
    name, is one of them or continues one of them (epoch_links), and every epoch match. `epochs`: names, or {name:
    state version} for removals already past (the catch-up), which take only the rows issued before them (a row's
    issued_state_version is below the removal's: the file's own order of writes, never a clock). Index seeks only, per
    epoch; nothing when `epochs` is empty."""
    versions = dict(epochs) if isinstance(epochs, dict) else dict.fromkeys(epochs, float("inf"))
    if not versions:
        return set()
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='epoch_links'").fetchone():
        for epoch, source in db.execute("SELECT l.epoch, l.source_epoch FROM json_each(:v) j CROSS JOIN epoch_links l "
                                        "ON l.source_epoch=j.value", {"v": json.dumps(sorted(versions))}).fetchall():
            versions[epoch] = max(versions.get(epoch, versions[source]), versions[source])
    by_digest = {_digest(salt, e, None, None): v for e, v in versions.items()}
    values = {"v": json.dumps(sorted(by_digest))}
    found = db.execute("SELECT p.id, p.issued_state_version, p.epoch_digest FROM json_each(:v) j CROSS JOIN "
                       "mcs_predictions p INDEXED BY mcs_predictions_epoch ON p.epoch_digest=j.value",
                       values).fetchall()
    found += db.execute("SELECT r.owner_id, p.issued_state_version, r.ref_id FROM json_each(:v) j CROSS JOIN "
                        "mcs_refs r INDEXED BY mcs_refs_target ON r.ref_kind='epoch' AND r.ref_id=j.value "
                        "JOIN mcs_predictions p ON p.id=r.owner_id WHERE r.owner_kind='prediction'", values).fetchall()
    doomed = {i for i, issued, d in found if issued < by_digest[d]}
    latest = max(by_digest.values())
    return doomed | {i for i, issued in db.execute(
        "SELECT id, issued_state_version FROM mcs_predictions INDEXED BY mcs_predictions_family WHERE family=?",
        (_MATCH,)) if issued < latest}


def readings_forgotten(db, readings, *, questions=(), epochs=(), roots=(), learning=None, linked=()) -> dict:
    """What one forget or one expiry removed, applied to the MCS rows, in its transaction (governance._remove): only
    the rows resting on what it removed are looked at, through the indexed digest columns, the target index and
    `mcs_refs`, so the cost follows what was removed, never the number of MCS rows or of readings held.

    readings: (seq, epoch, channel, root) of every journal event and consolidated reading it removed (one reading, a
    partner, a camera, an epoch, the sweep's expiry; an expired event kept as a consolidated reading of the same seq
    is still held). questions: the ids of the owner's questions it deleted (a forgotten epoch's). epochs, roots: what
    the owner named (an epoch; a camera's or partner's (channel, root), in every epoch), tested even when no reading
    went with it. A prediction goes
    when a reading or question it names is gone, when its scope is one of those touched and holds no learning reading
    any more, or when its epoch, or an epoch it names, is one of those touched and holds none (ARCHITECTURE 3.3:
    "when the scope is gone or any referenced row is gone"). And whenever a learning reading left an epoch (`learning`: the seqs among `readings`
    that were learning readings, an event with consent 'learn' or a consolidated reading; None: all of them; one still
    held, as a consolidated reading of the same seq, did not leave), or the owner forgot an epoch (`epochs`), every
    prediction of that epoch, of an epoch that names it, of an epoch that continues it (epoch_links now, and `linked`:
    the epochs that continued one of them before this forget took the link), and every epoch match goes (the module's
    docstring). Wave 4 (migration 23) adds: every row of its tables of a scope one of whose readings the owner forgot.
    Returns {table: rows deleted}."""
    readings = list(readings)
    if not (readings or questions or epochs or roots) or not held(db):
        return {}
    salt = store.birth(db)["instance_id"]
    left = {e for seq, e, _, _ in readings if seq is not None and (learning is None or seq in learning)
            and not reading_held(db, seq)} | set(epochs)
    doomed_epochs = _of_epochs(db, salt, left | (set(linked) if left else set()))
    if roots:               # a camera or partner named by the owner: its scope in every epoch
        every = [e for (e,) in db.execute("SELECT name FROM epochs")]
        readings = readings + [(None, e, channel, root) for channel, root in roots for e in every]
    readings = readings + [(None, e, None, None) for e in epochs]
    # Each query starts from the values in hand (CROSS JOIN keeps that order) and names its index: the planner would
    # otherwise take the key's first column, owner_kind, and read every reference once per value.
    doomed = doomed_epochs | _ids(db, f"{_FROM_VALUES} mcs_refs r INDEXED BY mcs_refs_target ON r.ref_kind='reading' "
                      "AND r.ref_id=j.value WHERE r.owner_kind='prediction' AND NOT EXISTS (SELECT 1 FROM evidence e "
                      "WHERE e.seq=CAST(j.value AS INTEGER)) AND NOT EXISTS (SELECT 1 FROM evidence_consolidated c "
                      "WHERE c.seq=CAST(j.value AS INTEGER))", {str(r[0]) for r in readings if r[0] is not None})
    named = {_digest(salt, e, c, r): (e, c, r) for _, e, c, r in readings if c in contracts.SCOPE_KINDS}
    for d in _ids(db, "SELECT DISTINCT p.scope_digest FROM json_each(:v) j CROSS JOIN mcs_predictions p "
                      "INDEXED BY mcs_predictions_scope ON p.scope_digest=j.value", named):
        if not scope_live(db, *named[d]):
            doomed |= _of(db, "SELECT id FROM mcs_predictions INDEXED BY mcs_predictions_scope WHERE scope_digest=?", d)
    epochs = {_digest(salt, e, None, None): e for _, e, _, _ in readings}
    used = _ids(db, "SELECT DISTINCT p.epoch_digest FROM json_each(:v) j CROSS JOIN mcs_predictions p "
                    "INDEXED BY mcs_predictions_epoch ON p.epoch_digest=j.value", epochs) | \
        _ids(db, "SELECT DISTINCT r.ref_id FROM json_each(:v) j CROSS JOIN mcs_refs r INDEXED BY mcs_refs_target "
                 "ON r.ref_kind='epoch' AND r.ref_id=j.value", epochs)
    for d in used:
        if not epoch_live(db, epochs[d]):
            doomed |= _of(db, "SELECT id FROM mcs_predictions INDEXED BY mcs_predictions_epoch WHERE epoch_digest=?", d)
            doomed |= _of(db, "SELECT owner_id FROM mcs_refs INDEXED BY mcs_refs_target WHERE ref_kind='epoch' "
                              "AND ref_id=? AND owner_kind='prediction'", d)
    asked = {str(q) for q in questions}
    doomed |= _ids(db, "SELECT p.id FROM json_each(:v) j CROSS JOIN mcs_predictions p INDEXED BY "
                       "mcs_predictions_target ON p.target_kind='question' AND p.target_ref=j.value", asked)
    doomed |= _ids(db, f"{_FROM_VALUES} mcs_refs r INDEXED BY mcs_refs_target ON r.ref_kind='question' "
                       "AND r.ref_id=j.value WHERE r.owner_kind='prediction'", asked)
    return _delete(db, sorted(doomed))


def ids(db) -> list | None:
    """The ids of the predictions this file holds, what a restore's copy may keep; None for a file without the MCS
    tables, which cannot say (a copy is then treated as with no live file at all: replay)."""
    return [i for (i,) in db.execute("SELECT id FROM mcs_predictions ORDER BY id")] if present(db) else None


def replay(copy, *, live=None) -> dict:
    """In a restore's or rewrite's copy, last of checkpoints._replay (caller owns the transaction): delete the MCS rows
    the copy no longer supports (purge_orphans: every forget the live file made since the archive was written has by
    then removed from the copy what it removed live), and every row the live file no longer holds (`live`: lineage.ids
    of the live file; None: no live file to ask). A row the live file holds rests on nothing it forgot since the row was
    issued; a row it no longer holds went for a reason (a forget that took a reading the row was computed from, which
    the copy can no longer tell apart from an older removal; or the retention), and an archive taken before must not
    bring it back. Holds in a copy of a copy, as its live file is then the first copy. `live` [] (a live file that
    holds no row) keeps none; `live` None (a restore with no live file to read forgets from, checkpoints.restore with
    apply_tombstones=False, or a live file without the MCS tables) does what the replay does then for every other
    kind of record: no live forget is applied, and the copy is only tested against what it holds itself
    (purge_orphans), never emptied for want of an answer. Wave 4 adds the scope rows of migration 23 whose readings
    the live file forgot since. Returns {table: rows deleted}."""
    removed = purge_orphans(copy)
    if live is None or not held(copy):
        return removed
    keep = set(live)
    gone = _delete(copy, [i for i in ids(copy) if i not in keep])
    return {table: removed.get(table, 0) + gone.get(table, 0) for table in ("mcs_predictions", "mcs_refs")
            if removed.get(table, 0) + gone.get(table, 0)}


def retain(db, now, *, written=False) -> dict:
    """Retention of `mcs_predictions` (ARCHITECTURE 3.3), whatever the setting: an open prediction 30 days past its due
    time is closed: `expired` when its question really ran out (still open, or closed by the executive as unanswered),
    `void` when the owner answered it or the executive withdrew it while nothing observed (the ledger did not see how);
    a closed one (settled, void or expired) is deleted 400 days after it closed; beyond 100,000 rows (counted only when
    `written`: only a new row can pass the limit) the oldest closed rows go first, then the oldest open ones. Caller owns
    the transaction. {"expired": n, "void": n, "deleted": n} without the zeros ({} after one read with no MCS row)."""
    if not held(db):
        return {}
    grace = now - contracts.PREDICTION_OPEN_GRACE_DAYS * DAY
    answered = ("EXISTS (SELECT 1 FROM pending q WHERE q.id=CAST(mcs_predictions.target_ref AS INTEGER) "
                "AND mcs_predictions.target_kind='question' AND q.resolved_at IS NOT NULL AND q.resolution NOT LIKE ?)")
    void = db.execute(f"UPDATE mcs_predictions SET status=?, settled_at=? WHERE status=? AND due_at<? AND {answered}",
                      (_VOID, float(now), _OPEN, grace, _RAN_OUT)).rowcount
    expired = db.execute("UPDATE mcs_predictions SET status=?, settled_at=? WHERE status=? AND due_at<?",
                         (_EXPIRED, float(now), _OPEN, grace)).rowcount
    old = [i for family in contracts.STORED_FAMILIES for (i,) in db.execute(
        "SELECT id FROM mcs_predictions INDEXED BY mcs_predictions_family WHERE family=? AND settled_at<?",
        (family, now - contracts.PREDICTION_SETTLED_DAYS * DAY))]
    deleted = _delete(db, old).get("mcs_predictions", 0)
    over = db.execute("SELECT count(*) FROM mcs_predictions").fetchone()[0] - contracts.PREDICTION_MAX_ROWS \
        if written else 0
    if over > 0:        # the oldest closed rows first (by the family index: no sort of the table), then the oldest open
        closed = []
        for family in contracts.STORED_FAMILIES:
            closed += db.execute("SELECT settled_at, id FROM mcs_predictions INDEXED BY mcs_predictions_family "
                                 "WHERE family=? AND settled_at IS NOT NULL ORDER BY settled_at LIMIT ?",
                                 (family, over)).fetchall()
        doomed = [i for _, i in sorted(closed)[:over]]
        if len(doomed) < over:
            doomed += [i for (i,) in db.execute("SELECT id FROM mcs_predictions WHERE status=? ORDER BY issued_at, id "
                                                "LIMIT ?", (_OPEN, over - len(doomed)))]
        deleted += _delete(db, doomed).get("mcs_predictions", 0)
    return {name: n for name, n in (("expired", expired), ("void", void), ("deleted", deleted)) if n}
