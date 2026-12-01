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

When any of these is gone the row goes, with its references, in the transaction that removed it. A forget finds the
rows through the digest columns and `mcs_refs` (both indexed), never by reading JSON. MCS adds no forget kind and no
tombstone: a restored or rewritten copy is purged by the same test against what the copy still holds, after every other
replay has removed what the live file forgot since the archive was written, so an archive taken before a forget cannot
bring a row of the forgotten thing back.

Called only by instance/governance.py (every forget of readings and the sweep's expiry: readings_forgotten, which tests
only what was removed; the catch-up after a forget it was not told of: purge_orphans) and instance/checkpoints.py
(replay: purge_orphans), the two instance modules allowed to import this one. A forget of web memory, a dataset or a
conversation removes nothing an MCS row rests on and calls nothing here.
Wave 1: the tables of migration 22 (`mcs_predictions`, `mcs_refs`). Migration 23 (Wave 4) adds what readings_forgotten
and replay must do to `mcs_deficiencies`, `mcs_proposals`, `mcs_profiles` and the scope rows of `mcs_holds`.
"""
from __future__ import annotations

import hashlib
import json

from ..instance import store
from . import contracts

_CHUNK = 300        # ids per DELETE statement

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


def purge_orphans(db) -> dict:
    """Delete every MCS row that what this file holds no longer supports (the module's docstring), testing every row:
    the replay of a restore or rewrite (replay), and the catch-up after forgets this module was not told of
    (governance: a forget made by software older than schema 22 still running on the file). Every forget and the
    sweep test only what they removed (readings_forgotten). Caller owns the transaction. Checkpoints are not touched:
    the forget that removed what a row rests on already marked the archives that may hold it stale. Returns {table:
    rows deleted} ({} after one read for a file with no MCS row or no MCS tables)."""
    if not held(db):
        return {}
    salt = store.birth(db)["instance_id"]
    epochs = _live_epochs(db, salt)
    scoped = {d for (d,) in db.execute("SELECT DISTINCT epoch_digest FROM mcs_predictions "
                                       "WHERE scope_digest IS NOT NULL")}
    scopes = _live_scopes(db, salt, [epochs[d] for d in sorted(scoped) if d in epochs])
    doomed = [i for (i,) in db.execute(f"SELECT p.id FROM mcs_predictions p WHERE {_UNSUPPORTED} ORDER BY p.id",
                                       {"epochs": json.dumps(sorted(epochs)), "scopes": json.dumps(sorted(scopes))})]
    return _delete(db, doomed)


def _scope_live(db, epoch, channel, root):
    """Whether one scope still holds a learning reading: index seeks only (evidence_tally, consolidated tally)."""
    return bool(db.execute(
        "SELECT EXISTS (SELECT 1 FROM evidence WHERE epoch=?1 AND consent='learn' AND sample_id IS NULL "
        "AND channel=?2 AND root=?3) OR EXISTS (SELECT 1 FROM evidence WHERE epoch=?1 AND consent='learn' "
        "AND sample_id IS NOT NULL AND channel=?2 AND root=?3) OR EXISTS (SELECT 1 FROM evidence_consolidated "
        "WHERE epoch=?1 AND channel=?2 AND root=?3)", (epoch, channel, root)).fetchone()[0])


def _epoch_live(db, epoch):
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


def readings_forgotten(db, readings, *, questions=(), epochs=(), roots=()) -> dict:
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
    "when the scope is gone or any referenced row is gone"); the other rows of a touched scope stay, as they name
    nothing that was removed. Wave 4 (migration 23) adds: every row of its tables of a scope one of whose readings the
    owner forgot. Returns {table: rows deleted}."""
    readings = list(readings)
    if not (readings or questions or epochs or roots) or not held(db):
        return {}
    salt = store.birth(db)["instance_id"]
    if roots:               # a camera or partner named by the owner: its scope in every epoch
        every = [e for (e,) in db.execute("SELECT name FROM epochs")]
        readings = readings + [(None, e, channel, root) for channel, root in roots for e in every]
    readings = readings + [(None, e, None, None) for e in epochs]
    # Each query starts from the values in hand (CROSS JOIN keeps that order) and names its index: the planner would
    # otherwise take the key's first column, owner_kind, and read every reference once per value.
    doomed = _ids(db, f"{_FROM_VALUES} mcs_refs r INDEXED BY mcs_refs_target ON r.ref_kind='reading' "
                      "AND r.ref_id=j.value WHERE r.owner_kind='prediction' AND NOT EXISTS (SELECT 1 FROM evidence e "
                      "WHERE e.seq=CAST(j.value AS INTEGER)) AND NOT EXISTS (SELECT 1 FROM evidence_consolidated c "
                      "WHERE c.seq=CAST(j.value AS INTEGER))", {str(r[0]) for r in readings if r[0] is not None})
    named = {_digest(salt, e, c, r): (e, c, r) for _, e, c, r in readings if c in contracts.SCOPE_KINDS}
    for d in _ids(db, "SELECT DISTINCT p.scope_digest FROM json_each(:v) j CROSS JOIN mcs_predictions p "
                      "INDEXED BY mcs_predictions_scope ON p.scope_digest=j.value", named):
        if not _scope_live(db, *named[d]):
            doomed |= _of(db, "SELECT id FROM mcs_predictions INDEXED BY mcs_predictions_scope WHERE scope_digest=?", d)
    epochs = {_digest(salt, e, None, None): e for _, e, _, _ in readings}
    used = _ids(db, "SELECT DISTINCT p.epoch_digest FROM json_each(:v) j CROSS JOIN mcs_predictions p "
                    "INDEXED BY mcs_predictions_epoch ON p.epoch_digest=j.value", epochs) | \
        _ids(db, "SELECT DISTINCT r.ref_id FROM json_each(:v) j CROSS JOIN mcs_refs r INDEXED BY mcs_refs_target "
                 "ON r.ref_kind='epoch' AND r.ref_id=j.value", epochs)
    for d in used:
        if not _epoch_live(db, epochs[d]):
            doomed |= _of(db, "SELECT id FROM mcs_predictions INDEXED BY mcs_predictions_epoch WHERE epoch_digest=?", d)
            doomed |= _of(db, "SELECT owner_id FROM mcs_refs INDEXED BY mcs_refs_target WHERE ref_kind='epoch' "
                              "AND ref_id=? AND owner_kind='prediction'", d)
    asked = {str(q) for q in questions}
    doomed |= _ids(db, "SELECT p.id FROM json_each(:v) j CROSS JOIN mcs_predictions p INDEXED BY "
                       "mcs_predictions_target ON p.target_kind='question' AND p.target_ref=j.value", asked)
    doomed |= _ids(db, f"{_FROM_VALUES} mcs_refs r INDEXED BY mcs_refs_target ON r.ref_kind='question' "
                       "AND r.ref_id=j.value WHERE r.owner_kind='prediction'", asked)
    return _delete(db, sorted(doomed))


def replay(copy) -> dict:
    """In a restore's or rewrite's copy, last of checkpoints._replay (caller owns the transaction): delete the MCS rows
    the copy no longer supports. Every forget the live file made since the archive was written has by then removed
    from the copy what it removed live (tombstones, forgotten epochs, partners and cameras), so the full test
    (purge_orphans) removes the same rows the live forgets removed, whether the archive was taken before, between or
    after the forgets, and in a copy of a copy. Wave 4 adds the scope rows of migration 23 whose readings the live
    file forgot since. Returns {table: rows deleted}."""
    return purge_orphans(copy)
