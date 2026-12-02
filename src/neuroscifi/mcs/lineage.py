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
Wave 1: the tables of migration 22 (`mcs_predictions`, `mcs_refs`).

Wave 4, the tables of migration 23 (ARCHITECTURE 3.3; PREREGISTRATION, Correction 46): every row of a scope in
`mcs_deficiencies`, `mcs_proposals`, `mcs_profiles` and the scope rows of `mcs_holds` goes when any learning reading of
that scope leaves (an owner's forget of the reading, of its camera or partner, or of its epoch; or an expiry that does
not keep it consolidated): the rows were computed from readings that no longer exist, and the scope starts again from
nothing. And, as for the ledger's alarms: when a learning reading leaves an epoch, or the epoch is forgotten, every
non-terminal proposal of that epoch and of every epoch that continued one (governance's `linked`) is ended in place,
whatever its scope: its forward state (the score and the counts at the last counted pass) depends on which passes
counted, and that on the epoch's change detector and open questions, which read every scope of the epoch. An `ended`
row keeps its scope, parameter, from and to indexes, segment start, the scope's reading count at naming and one bit
(whether it had reached `supported`), so that a forget can neither give a candidate a fresh forward test nor erase a
proposal from the limits of 7.9. Deficiencies (their own counts only), profiles and terminal proposals of other scopes
stay: what of another scope stays in them is the stated residue of ARCHITECTURE 3.3 (a grid index, the fact that a
deficiency is open, a state word, the write counters). Holds on everything or on a capability, and `mcs_counts`, stay.
Each event raises `mcs_counts` removed_by_forget, or removed_by_expiry for an expiry, by exactly one for each capability
whose rows it removed or ended, however many scopes, rows or readings that was: a forget or an expiry (one call of
readings_forgotten), and a catch-up of removals this module was not told of, counted under the word of what was missed
(once in all when a forget catches up missed forgets). Plain SQL can delete an `ended` or `unsupported` proposal, and
so an exclusion of 7.5: only this module may delete Wave 4 rows (tests/mcs/test_boundaries.py), and a raw tool is
outside what the database can guard. A restore's replay applies the same rule (the copy
keeps a Wave 4 row only while the live file holds it, ends what the live file ended, and carries the live file's holds
in) and counts nothing: the live event was counted where it happened, and a copy's counts are its archive's.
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


def digester(db):
    """`digest` for many names of one file: reads the instance id once and returns a function (epoch, channel=None,
    root=None) -> str with digest's argument check and digest's results, byte for byte. Valid while the file's instance
    id is unchanged; a caller keeps it for one call of its own, never across calls."""
    salt = store.birth(db)["instance_id"]

    def named(epoch, channel=None, root=None) -> str:
        if (channel is None) != (root is None) or (channel is not None and channel not in contracts.SCOPE_KINDS):
            raise ValueError(f"a scope's channel is one of {contracts.SCOPE_KINDS} with a root; an epoch has neither")
        return _digest(salt, epoch, channel, root)
    return named


def content_key(db, scope_digest, parameter, from_index, to_index, deficiency_id) -> str:
    """A proposal's `content_key` (ARCHITECTURE 3.2): the first 32 hex of sha256 of (instance id, the kind
    'proposal', the scope's digest, the parameter, the from and to indexes, the deficiency's id), one JSON list.
    What idempotent drafting looks a proposal up by; it is deleted with its row, never kept elsewhere."""
    text = json.dumps([store.birth(db)["instance_id"], contracts.CONTENT_KEY_KIND, scope_digest, parameter,
                       from_index, to_index, deficiency_id], ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()[:contracts.CONTENT_KEY_HEX]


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


def present_w4(db) -> bool:
    """Whether this file has the MCS tables of Wave 4 (schema 23)."""
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mcs_profiles'").fetchone() is not None


def _held_w4(db) -> bool:
    """Whether this file holds a Wave 4 row a forget can concern (a row of a scope; a hold on everything or on a
    capability, and a count, concern none). At most four probes, each stopping at the first row."""
    return present_w4(db) and any(db.execute(sql).fetchone() for sql in (
        "SELECT 1 FROM mcs_deficiencies LIMIT 1", "SELECT 1 FROM mcs_proposals LIMIT 1",
        "SELECT 1 FROM mcs_profiles LIMIT 1", "SELECT 1 FROM mcs_holds WHERE scope_digest IS NOT NULL LIMIT 1"))


def held(db) -> bool:
    """Whether this file holds any MCS row a forget can concern (a few indexed reads; False without the MCS tables)."""
    return present(db) and (db.execute("SELECT 1 FROM mcs_predictions LIMIT 1").fetchone() is not None
                            or _held_w4(db))


# The Wave 4 tables a scope's rows are in, each with its index on scope_digest (mcs_profiles: its key's first column).
_W4_TABLES = (("mcs_deficiencies", "mcs_deficiencies_scope"), ("mcs_proposals", "mcs_proposals_scope"),
              ("mcs_profiles", "sqlite_autoindex_mcs_profiles_1"), ("mcs_holds", "mcs_holds_scope"))
_CAPABILITY_OF = {parameter: capability for parameter, capability, *_ in contracts.ADAPTED_PARAMETERS}
_REMOVED_BY_FORGET, _REMOVED_BY_EXPIRY = contracts.COUNT_EVENTS[-2:]
_OPEN_STATES = ",".join(f"'{state}'" for state in contracts.PROPOSAL_OPEN_STATES)
_SUPPORTED_ONCE = ",".join(f"'{state}'" for state in contracts.PROPOSAL_REACHED_SUPPORTED)
# A proposal ended by a reading leaving its epoch (Correction 46, B2): what it keeps and what it clears. The database
# refuses any other shape at that transition (schema mcs_proposals_ended_as_registered).
_END = ("UPDATE mcs_proposals SET state='ended', content_key=NULL, history='[]', basis=json_object('segment_start', "
        "json_extract(basis, '$.segment_start'), 'readings', json_extract(basis, '$.a') + json_extract(basis, '$.b')), "
        f"outcome=CASE WHEN state IN ({_SUPPORTED_ONCE}) THEN 'supported' END WHERE id IN ")


def _delete_scopes(db, scopes):
    """Delete every Wave 4 row of these scope digests (the scope rows of mcs_holds among them); a scope's profile
    revisions from the first up, as the database requires. ({table: rows deleted} without the zeros, the capabilities
    whose rows went). Index seeks only, per scope."""
    if not scopes or not present_w4(db):
        return {}, set()
    values = {"v": json.dumps(sorted(scopes))}
    capabilities = set()
    for table, index in _W4_TABLES:
        column = "parameter" if table == "mcs_profiles" else "capability"
        capabilities |= {c for (c,) in db.execute(f"SELECT DISTINCT t.{column} FROM json_each(:v) j CROSS JOIN "
                                                  f"{table} t INDEXED BY {index} ON t.scope_digest=j.value", values)}
    removed = {}
    for table, index in _W4_TABLES:
        if table == "mcs_profiles":
            order = db.execute(f"SELECT t.rowid FROM json_each(:v) j CROSS JOIN {table} t INDEXED BY {index} "
                               "ON t.scope_digest=j.value ORDER BY t.scope_digest, t.parameter, t.revision",
                               values).fetchall()
            n = sum(db.execute("DELETE FROM mcs_profiles WHERE rowid=?", row).rowcount for row in order)
        else:
            n = db.execute(f"DELETE FROM {table} WHERE rowid IN (SELECT t.rowid FROM json_each(:v) j CROSS JOIN "
                           f"{table} t INDEXED BY {index} ON t.scope_digest=j.value)", values).rowcount
        if n:
            removed[table] = n
    return removed, {_CAPABILITY_OF.get(c, c) for c in capabilities if c is not None} if removed else set()


def _open_proposals(db, versions):
    """{id: capability} of the non-terminal proposals of these epochs (`versions`: {epoch digest: the state version of
    the removal}; a proposal is concerned when its deficiency opened before the removal, or it has none to date it by:
    a removal already logged reaches back only to what was written before it). By the partial index of the
    non-terminal proposals: never a terminal one, never another epoch's."""
    if not versions or not present_w4(db):
        return {}
    found = db.execute(
        "SELECT p.id, p.capability, p.epoch_digest, d.opened_state_version FROM json_each(:v) j CROSS JOIN "
        f"mcs_proposals p INDEXED BY mcs_proposals_open_epoch ON p.epoch_digest=j.value AND p.state IN ({_OPEN_STATES}) "
        "LEFT JOIN mcs_deficiencies d ON d.id=p.deficiency_id", {"v": json.dumps(sorted(versions))}).fetchall()
    return {i: c for i, c, e, opened in found if opened is None or opened < versions[e]}


def _end(db, proposals):
    """End these proposals ({id: capability}) in place (Correction 46, B1, B2). ({table: rows ended}, capabilities)."""
    ids = sorted(proposals)
    n = 0
    for start in range(0, len(ids), _CHUNK):
        chunk = ids[start:start + _CHUNK]
        n += db.execute(f"{_END}({','.join('?' * len(chunk))})", chunk).rowcount
    return ({"mcs_proposals_ended": n} if n else {}), set(proposals.values()) if n else set()


def _count(db, capabilities, word):
    """Raise (capability, word) by one for each of these capabilities: once per event (the writers' contract of
    contracts.COUNT_EVENTS: insert a missing row at 0, then UPDATE)."""
    for capability in sorted(capabilities):
        db.execute("INSERT INTO mcs_counts(capability,event,n) SELECT ?1, ?2, 0 WHERE NOT EXISTS (SELECT 1 FROM "
                   "mcs_counts WHERE capability=?1 AND event=?2)", (capability, word))
        db.execute("UPDATE mcs_counts SET n=n+1 WHERE capability=? AND event=?", (capability, word))


def _w4_forgotten(db, salt, scopes, epochs):
    """The Wave 4 rule for one removal: delete every row of `scopes` (digests); then end every non-terminal proposal of
    `epochs` ({name: state version}: the epochs a learning reading left or the owner forgot, and those continuing one,
    which the caller names: governance passes them as `linked`, and a logged removal records them). ({table: rows},
    the capabilities whose rows went or were ended)."""
    removed, capabilities = _delete_scopes(db, scopes)
    ended, more = _end(db, _open_proposals(db, {_digest(salt, e, None, None): v for e, v in epochs.items()}))
    return _add(removed, ended), capabilities | more


def _scopes_of_epochs(db, digests):
    """The scope digests of the Wave 4 rows of these epoch digests (a scope hold has no epoch: it is found through
    the scope's other rows, or by the caller's own list of the scope's digests)."""
    if not digests or not present_w4(db):
        return set()
    values = {"v": json.dumps(sorted(digests))}
    return {d for table in ("mcs_deficiencies", "mcs_proposals", "mcs_profiles") for (d,) in db.execute(
        f"SELECT DISTINCT t.scope_digest FROM json_each(:v) j CROSS JOIN {table} t INDEXED BY {table}_epoch "
        "ON t.epoch_digest=j.value", values)}


def _w4_orphans(db, salt, epochs, lost):
    """The scope digests of the Wave 4 rows this file no longer supports (purge_orphans): a scope that holds no
    learning reading; and a scope of an epoch an unreached removal took readings from (`lost`: {name: the state version
    of the latest such removal}), when the scope has a row from before that removal (a deficiency opened, or a revision
    applied, at a lower state version: the file's own order of writes, never a clock) or has none to date it by (a hold
    alone). Which reading went is not in the log, so every such scope of the epoch goes: more than must, knowingly.
    `epochs`: {digest: name} of the live epochs. Reads every Wave 4 row of a scope once."""
    if not _held_w4(db):
        return set()
    rows = {d for table, _ in _W4_TABLES for (d,) in db.execute(
        f"SELECT DISTINCT scope_digest FROM {table} WHERE scope_digest IS NOT NULL")}
    doomed = rows - _live_scopes(db, salt, sorted(epochs.values()))
    for name, version in lost.items():
        d = _digest(salt, name, None, None)
        scopes = (_scopes_of_epochs(db, {d}) | _live_scopes(db, salt, [name])) & rows
        dated, early = set(), set()
        for table, column in (("mcs_deficiencies", "opened_state_version"), ("mcs_profiles", "applied_state_version")):
            for scope, at in db.execute(f"SELECT scope_digest, {column} FROM {table} INDEXED BY {table}_epoch "
                                        "WHERE epoch_digest=?", (d,)):
                dated.add(scope)
                if at < version:
                    early.add(scope)
        doomed |= early | (scopes - dated)
    return doomed


def _versions(epochs):
    return dict(epochs) if isinstance(epochs, dict) else dict.fromkeys(epochs, float("inf"))


def _purge(db, lost, linked):
    """purge_orphans' work, counting nothing: ({table: rows}, the capabilities whose Wave 4 rows went or were ended)."""
    if not held(db):
        return {}, set()
    salt = store.birth(db)["instance_id"]
    epochs = _live_epochs(db, salt)
    lost, linked = _versions(lost), _versions(linked)
    w4, capabilities = _w4_forgotten(db, salt, _w4_orphans(db, salt, epochs, lost),
                                     {e: max(lost.get(e, -1), linked.get(e, -1)) for e in {**lost, **linked}}) \
        if present_w4(db) else ({}, set())
    if not present(db) or db.execute("SELECT 1 FROM mcs_predictions LIMIT 1").fetchone() is None:
        return w4, capabilities
    every = {**linked, **{e: max(v, linked.get(e, v)) for e, v in lost.items()}}
    doomed = set(_of_epochs(db, salt, every))
    scoped = {d for (d,) in db.execute("SELECT DISTINCT epoch_digest FROM mcs_predictions "
                                       "WHERE scope_digest IS NOT NULL")}
    scopes = _live_scopes(db, salt, [epochs[d] for d in sorted(scoped) if d in epochs])
    doomed |= {i for (i,) in db.execute(f"SELECT p.id FROM mcs_predictions p WHERE {_UNSUPPORTED}",
                                        {"epochs": json.dumps(sorted(epochs)), "scopes": json.dumps(sorted(scopes))})}
    return _add(_delete(db, sorted(doomed)), w4), capabilities


def purge_orphans(db, *, lost=(), linked=(), count=True, expiry=False) -> dict:
    """Delete every MCS row that what this file holds no longer supports (the module's docstring), testing every row:
    the replay of a restore or rewrite (replay), and the catch-up after removals this module was not told of
    (governance: a forget or an expiry made by software older than schema 22 still running on the file; `lost`:
    {epoch: the state version of the latest such removal} of the epochs it took readings from, `linked`: of the epochs
    that continued one of them; the rows issued before it, and every epoch match issued before it, go as in
    readings_forgotten). Wave 4: every row of a scope that holds no learning reading, and of every scope of an epoch in
    `lost` with a row from before the removal (_w4_orphans); every non-terminal proposal of an epoch in `lost` or
    `linked` whose deficiency opened before the removal is ended. With `count` (not for a replay) the catch-up counts
    as one event (removed_by_expiry when `expiry`: every missed removal was an expiry; else removed_by_forget), once per
    capability. Every forget and the sweep test only what they removed (readings_forgotten). Caller owns the
    transaction. Checkpoints are not touched: the forget that removed what a row rests on already marked the archives
    that may hold it stale. Returns {table: rows deleted} ({} after one read for a file with no MCS row or no MCS
    tables); "mcs_proposals_ended" counts the proposals ended."""
    removed, capabilities = _purge(db, lost, linked)
    if count and capabilities:
        _count(db, capabilities, _REMOVED_BY_EXPIRY if expiry else _REMOVED_BY_FORGET)
    return removed


def end_proposals(db, ids_by_capability, *, word=_REMOVED_BY_EXPIRY) -> dict:
    """End the given proposals in place, as a reading leaving their epoch does (Correction 46: the registered `ended`
    shape, which the database checks), in the caller's transaction: for the lifecycle, when the individual stops
    keeping its expired readings (Correction 47, item 2: every non-terminal proposal of the individual is ended from
    that moment). `ids_by_capability`: {capability: [proposal ids]}; an id that is not a non-terminal proposal of
    that capability is left as it is. The event is counted once per capability whose proposals were ended, under
    `word`: removed_by_expiry by default (the proposals end because expired readings are no longer kept, which is
    the expiry's own cause), or removed_by_forget. Returns {"mcs_proposals_ended": n} without the zero."""
    if word not in (_REMOVED_BY_FORGET, _REMOVED_BY_EXPIRY):
        raise ValueError(f"an ending is counted as {_REMOVED_BY_FORGET} or {_REMOVED_BY_EXPIRY}, not {word!r}")
    if not present_w4(db):
        return {}
    wanted = {i: c for c, ids in dict(ids_by_capability).items() for i in ids}
    found = {}
    keys = sorted(wanted)
    for start in range(0, len(keys), _CHUNK):
        chunk = keys[start:start + _CHUNK]
        found |= {i: c for i, c in db.execute(
            f"SELECT id, capability FROM mcs_proposals WHERE id IN ({','.join('?' * len(chunk))}) "
            f"AND state IN ({_OPEN_STATES})", chunk) if wanted[i] == c}
    ended, capabilities = _end(db, found)
    if capabilities:
        _count(db, capabilities, word)
    return ended


def ended_exclusions(db, scope_digest, parameter, segment_start) -> set:
    """The to_index values a forget or an unkept expiry excluded for the scope's segment starting at `segment_start`
    (ARCHITECTURE 7.5; Correction 46, B4): those of its `ended` proposals that had not reached `supported`. One of the
    exclusions of 7.5; the others (refuted, rejected, rolled back by the owner or twice by the regret check) are read
    from the scope's other terminal proposals and its profile revisions by the lane that builds the deficiency sweep.
    An index seek on the scope."""
    if not present_w4(db):
        return set()
    return {i for (i,) in db.execute(
        "SELECT to_index FROM mcs_proposals INDEXED BY mcs_proposals_scope WHERE scope_digest=? AND parameter=? "
        "AND state='ended' AND outcome IS NULL AND json_extract(basis, '$.segment_start')=?",
        (scope_digest, parameter, segment_start))}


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


def readings_forgotten(db, readings, *, questions=(), epochs=(), roots=(), learning=None, linked=(), lost=None,
                       lost_linked=(), lost_expiry=False, expiry=False, count=True) -> dict:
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
    docstring). Wave 4 (migration 23): every row of its tables of a scope one of whose learning readings left (as
    above), of a camera or partner the owner named (in every epoch), and of every scope of an epoch the owner forgot;
    then every non-terminal proposal of an epoch a learning reading left or the owner forgot, and of an epoch that
    continued one (`linked`), is ended in place (Correction 46). `lost`, `lost_linked`: the missed removals of
    purge_orphans, caught up in the same call after this removal's own rule (governance: the forget's own catch-up).
    With `count`, once per capability whose Wave 4 rows went or were ended: this removal under removed_by_expiry
    (`expiry`: the sweep's expiry) or removed_by_forget, whenever it removed or ended rows itself; the catch-up under
    the word of what was missed (`lost_expiry`: every missed removal was an expiry), only for rows this removal would
    not have reached (rows reachable both ways are this removal's); once in all when the two words are the same. Returns {table: rows deleted} ("mcs_proposals_ended": proposals ended)."""
    readings = list(readings)
    missed, word = (_REMOVED_BY_EXPIRY if flag else _REMOVED_BY_FORGET for flag in (lost_expiry, expiry))
    if not (readings or questions or epochs or roots) or not held(db):
        caught, capabilities = _purge(db, lost, lost_linked) if lost is not None else ({}, set())
        if count and capabilities:
            _count(db, capabilities, missed)
        return caught
    salt = store.birth(db)["instance_id"]
    gone = [(e, c, r) for seq, e, c, r in readings if seq is not None and (learning is None or seq in learning)
            and not reading_held(db, seq)]
    left = {e for e, _, _ in gone} | set(epochs)
    w4, more = _w4_forgotten(db, salt, {_digest(salt, e, c, r) for e, c, r in gone if c in contracts.SCOPE_KINDS}
                             | {_digest(salt, e, c, r) for c, r in roots for (e,) in db.execute("SELECT name FROM epochs")}
                             | _scopes_of_epochs(db, {_digest(salt, e, None, None) for e in epochs}),
                             dict.fromkeys(left | (set(linked) if left else set()), float("inf")))
    # the catch-up after this event's own rule: rows reachable both ways are this event's, and the catch-up counts
    # only what this event would not have removed or ended
    caught, capabilities = _purge(db, lost, lost_linked) if lost is not None else ({}, set())
    w4 = _add(caught, w4)
    if count and missed == word and capabilities | more:
        _count(db, capabilities | more, word)
    elif count:
        for capabilities_, word_ in ((more, word), (capabilities, missed)):
            if capabilities_:
                _count(db, capabilities_, word_)
    if not present(db) or db.execute("SELECT 1 FROM mcs_predictions LIMIT 1").fetchone() is None:
        return w4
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
    return _add(_delete(db, sorted(doomed)), w4)       # (w4 holds the catch-up's Wave 1 rows too)


def ids(db) -> list | None:
    """The ids of the predictions this file holds, what a restore's copy may keep; None for a file without the MCS
    tables, which cannot say (a copy is then treated as with no live file at all: replay)."""
    return [i for (i,) in db.execute("SELECT id FROM mcs_predictions ORDER BY id")] if present(db) else None


def kept(db) -> dict | None:
    """What a restore's copy may keep of the Wave 4 tables, read from the live file (checkpoints._read_forgets):
    {"deficiencies": ids, "proposals": {id: state}, "profiles": every revision as a list of its columns (a key could
    name a revision the live file wrote again after a forget), "holds": every hold as a list of its columns}; None for
    a file without them, which cannot say."""
    if not present_w4(db):
        return None
    return {"deficiencies": [i for (i,) in db.execute("SELECT id FROM mcs_deficiencies ORDER BY id")],
            "proposals": dict(db.execute("SELECT id, state FROM mcs_proposals ORDER BY id")),
            "profiles": [list(r) for r in db.execute(f"SELECT {_PROFILE} FROM mcs_profiles ORDER BY 1, 3, 4")],
            "holds": [list(r) for r in db.execute(f"SELECT {_HOLD} FROM mcs_holds ORDER BY id")]}


_PROFILE = ("scope_digest, epoch_digest, parameter, revision, value_index, state, proposal_id, applied_at, "
            "applied_state_version, basis, by")
_HOLD = "id, target, capability, scope_digest, at, by, reason, cleared_at, cleared_by"


def _carry_holds(copy, holds):
    """Into a copy, the live file's holds as the live file has them (ARCHITECTURE 3.3, as `quiet` is carried): an
    uncleared one the copy lacks is added, and one the owner has cleared since is cleared in the copy, so a restore
    never lifts a suspension and never sets one the owner lifted. A hold of the copy the live file does not hold is
    left as it is (a hold is permanent; only a forget of its scope takes one, which the rest of the replay applies).
    Returns the ids of the holds added or cleared."""
    changed = set()
    for row in holds:
        hold = dict(zip(_HOLD.split(", "), row))
        mine = copy.execute("SELECT cleared_at FROM mcs_holds WHERE id=?", (hold["id"],)).fetchone()
        if mine is None and hold["cleared_at"] is None:
            copy.execute(f"INSERT INTO mcs_holds({_HOLD}) VALUES({','.join('?' * len(row))})", row)
            changed.add(hold["id"])
        elif mine is not None and mine[0] is None and hold["cleared_at"] is not None:
            copy.execute("UPDATE mcs_holds SET cleared_at=?, cleared_by=? WHERE id=?",
                         (hold["cleared_at"], hold["cleared_by"], hold["id"]))
            changed.add(hold["id"])
    return changed


def _not_kept(copy, kept):
    """What of the copy's Wave 4 rows the live file does not hold as the copy does (`kept`: lineage.kept of the live
    file): (the scope digests of which a deficiency, a profile revision or a scope hold is not held live: the whole
    scope goes, as a forget takes it whole; the other proposals not held live, which go alone (the retention took
    them); the copy's open proposals the live file holds ended, which are ended alike)."""
    deficiencies, proposals = set(kept["deficiencies"]), kept["proposals"]
    profiles = {json.dumps(r) for r in kept["profiles"]}
    holds = {r[0] for r in kept["holds"]}
    scopes = ({d for i, d in copy.execute("SELECT id, scope_digest FROM mcs_deficiencies") if i not in deficiencies}
              | {r[0] for r in copy.execute(f"SELECT {_PROFILE} FROM mcs_profiles")
                 if json.dumps(list(r)) not in profiles}
              | {d for i, d in copy.execute("SELECT id, scope_digest FROM mcs_holds WHERE scope_digest IS NOT NULL")
                 if i not in holds})
    rows = [(i, c, d, state) for i, c, d, state in copy.execute(
        "SELECT id, capability, scope_digest, state FROM mcs_proposals") if d not in scopes]
    alone = sorted(i for i, _, _, _ in rows if i not in proposals)
    ended = {i: c for i, c, _, state in rows if proposals.get(i) == "ended"
             and state in contracts.PROPOSAL_OPEN_STATES}
    return scopes, alone, ended


def replay(copy, *, live=None, kept=None) -> dict:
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
    (purge_orphans), never emptied for want of an answer.

    Wave 4 (`kept`: lineage.kept of the live file; None as `live`): the live file's holds are carried in first
    (_carry_holds); then every row of a scope the copy no longer supports goes (purge_orphans, which counts nothing
    here); every row of a scope of which the copy holds a deficiency, a profile revision or a scope hold the live file
    does not (a forget of one reading of a scope that still holds others is not visible in the copy, and an archive
    taken before it must not bring the scope's profile back); a proposal the live file no longer holds goes alone; and
    one the live file holds `ended` is ended in the copy too, as the live forget ended it (Correction 46: converted,
    not deleted). Holds on everything or on a capability are never removed. Returns {table: rows deleted}
    ("mcs_proposals_ended"; and "mcs_holds_carried": the holds carried that the copy keeps)."""
    carried = _carry_holds(copy, kept["holds"]) if kept is not None and present_w4(copy) else set()
    removed = purge_orphans(copy, count=False)
    if kept is not None and present_w4(copy):
        scopes, alone, ended = _not_kept(copy, kept)
        removed = _add(removed, _delete_scopes(copy, scopes)[0])
        gone = 0
        for start in range(0, len(alone), _CHUNK):
            chunk = alone[start:start + _CHUNK]
            gone += copy.execute(f"DELETE FROM mcs_proposals WHERE id IN ({','.join('?' * len(chunk))})",
                                 chunk).rowcount
        removed = _add(_add(removed, {"mcs_proposals": gone} if gone else {}), _end(copy, ended)[0])
    if carried:
        still = copy.execute(f"SELECT count(*) FROM mcs_holds WHERE id IN ({','.join('?' * len(carried))})",
                             sorted(carried)).fetchone()[0]
        if still:
            removed["mcs_holds_carried"] = still
    if live is None or not present(copy) or copy.execute("SELECT 1 FROM mcs_predictions LIMIT 1").fetchone() is None:
        return removed
    keep = set(live)
    return _add(removed, _delete(copy, [i for i in ids(copy) if i not in keep]))


def _add(a, b):
    return {k: a.get(k, 0) + b.get(k, 0) for k in {**a, **b} if a.get(k, 0) + b.get(k, 0)}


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
