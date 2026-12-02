"""The prediction ledger (docs/mcs/ARCHITECTURE.md 4): one read interface over the individual's predictions that have a
real later outcome, the scoring rules, and the writes of the two families that have no durable home elsewhere.

Families (Wave 1, contracts.WAVE1_FAMILIES):

    reading.next         P(next corrected reading of a scope = 1) under the reading error in force (beliefs.READING_ERROR
                         until a profile exists, Wave 4). Never stored: recomputed on read, reading by reading, from the
                         scope's current segment (its readings since the latest confirmed change of the scope or of the
                         mechanism, in the epoch's own journal and consolidated readings, copies of one sample counted
                         once, exactly as beliefs._aggregate counts them; readings pooled from a linked earlier epoch are
                         not part of it). By the chain rule its cumulative log score is the segment's log marginal
                         likelihood, beliefs._fresh(zeros, ones) at the shipped value (ARCHITECTURE 7.2).
    change.alarm         one row in `mcs_predictions` when the executive opens a change question (rule 2, pending kind
                         'calibrate'): p = logistic(llr) of beliefs._detect, settled by the owner's confirm or reject.
    epoch.match          one row when the executive asks whether the epoch continues an earlier setup (rule 4b): p = the
                         posterior of beliefs.match_epochs, settled by "continue there" or "new setup".
    retest.still_holds,  adapters over `web_predictions` (about a knowledge item; about a hypothesis or the owner's
    hypothesis           estimate), settled by the system's own verification: shown apart, never competence.

Writes (`emit`, `settle`) happen only through the executive's hook, and only with the owner's `mcs_observe` on
(ARCHITECTURE 15); the retention they and the sweep apply is lineage.retain's. Every write runs inside a savepoint: a
failure is undone, logged as one warning, and never reaches the decision or the answer it rides on (nothing is added to
their output, so with the setting on every printed line is what it is with the setting off); only a failure that took
the caller's whole transaction with it is raised, as the caller's own statements would raise it. A row names its scope
and epoch by lineage.digest only, its question by `pending.id`, its epoch (and a match's earlier epoch) by an `epoch`
reference and the reading a suspected change starts at by its seq (mcs_refs), so every forget finds it
(mcs/lineage.py: a reading leaving the epoch takes the row); and no row is written about a scope or an epoch that holds
no learning reading, since a forget could never reach such a row.

Read (`settled`, `score`, `prequential`) needs no setting and writes nothing.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import json
import logging
import math
import secrets
import sqlite3

import numpy as np

from ..instance import beliefs, store
from . import contracts, lineage

log = logging.getLogger(__name__)

_Z90 = 1.6448536269514722            # the standard normal quantile at 0.95: a two-sided 90 % interval
_BOOTSTRAP = 400                     # resamples behind an interval with no closed form (fixed seed: same answer each time)
_BINS = 10                           # equal-width forecast bins of the Brier decomposition
_LOG_CAP = math.log(contracts.LOG_SCORE_FLOOR)
_CHANGE, _MATCH = contracts.STORED_FAMILIES
_DETECT, _MATCHER = contracts.PREDICTORS
_VERSION = contracts.PREDICTOR_VERSIONS[0]
_OWNER_ANSWER = contracts.SETTLEMENT_RULES[0]
_OPEN, _SETTLED, _VOID, _EXPIRED = contracts.PREDICTION_STATUSES
_PREDICTORS = dict(contracts.READ_PREDICTORS)
_RULES = dict(contracts.READ_SETTLEMENT_RULES)
_KIND_OF_SCOPE = {"mechanism": "mechanism", "camera": "camera", "partner": "word", "epoch": "epoch"}


@dataclass(frozen=True)
class Settled:
    """One settled prediction, the same shape for every family (ARCHITECTURE 4). `distribution` and `outcome` hold
    numbers only (`p`, the forecast probability that the outcome `value` is 1); `strata` holds fixed words
    (contracts.STRATUM_KINDS). A stored row's `id` is its `mpr_` id; a record read on demand has an id that names its
    source record (a scope digest and a reading's seq; a `web_predictions` id), never a name."""
    id: str
    family: str
    scope_digest: str | None
    issued_at: float | None
    distribution: dict
    mechanism: str
    mechanism_version: str
    settlement_rule: str
    outcome: dict
    outcome_source: str
    settled_at: float | None
    strata: dict


# ---- writing: only through the executive's hook, only with mcs_observe on -----------------------------------------

def described(exc) -> str:
    """An exception as a warning may name it: its type and, for a database error, SQLite's error name and message
    (a corrupt or full file must not be hidden from the owner). No reading, name or value can be in it: every statement
    here binds its values, and SQLite's messages name statements, tables and columns, never a bound value."""
    if isinstance(exc, sqlite3.DatabaseError):
        name = getattr(exc, "sqlite_errorname", None)
        return f"{type(exc).__name__}{f' {name}' if name else ''}: {str(exc)[:200]}"
    return type(exc).__name__


@contextmanager
def _guarded(db, what):
    """Run a write in a savepoint; on any failure undo it, log one warning and go on (the caller's decision or answer
    is untouched). A failure that took the caller's whole transaction with it (an interrupt, a full disk, an I/O error)
    is raised again, as it would be from any statement of the caller's: nothing is left to keep unchanged, and no later
    write of the ledger runs outside the caller's transaction."""
    db.execute("SAVEPOINT mcs_ledger")
    try:
        yield
    except Exception as exc:  # noqa: BLE001 - logged; never allowed to change what the executive decides
        if not db.in_transaction:
            raise
        try:
            db.execute("ROLLBACK TO mcs_ledger")
            db.execute("RELEASE mcs_ledger")
        except sqlite3.Error:
            if not db.in_transaction:
                raise exc from None
        log.warning("MCS ledger: %s failed (%s); nothing of it was written, the executive's result is unchanged",
                    what, described(exc))
    else:
        db.execute("RELEASE mcs_ledger")


def _count(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _prediction(change, matched, epoch, kind, scope):
    """(family, predictor, distribution, scope key or None, earlier epoch or None, [reading seq]) of the question the
    executive just opened, or None when it opens no prediction of a stored family."""
    if kind == "calibrate":
        if not change or not change.get("suspected") or change.get("ambiguous") or change.get("scope") != scope:
            return None
        llr, since = change["llr"], change["since_seq"]
        if not math.isfinite(llr) or not _count(since):
            return None
        key = None
        if scope != "mechanism":
            prefix, root = scope.split(":", 1)
            key = (beliefs._CHANNEL[prefix], root)
        return _CHANGE, _DETECT, {"p": beliefs._logistic(llr), "llr": llr}, key, None, [since]
    if kind == "ask" and scope.startswith("epoch:") and matched:
        best, match = matched
        p = match.get("best_posterior")
        if scope != f"epoch:{best}" or best == epoch or p is None or not 0 <= p <= 1:
            return None
        return _MATCH, _MATCHER, {"p": p}, None, best, []
    return None


def _emit(db, now, epoch, question, kind, scope, change, matched, due_at):
    made = _prediction(change, matched, epoch, kind, scope)
    if made is None or not _count(question) or not lineage.present(db):
        return None
    family, predictor, distribution, key, earlier, readings = made
    # Never a row about a scope or an epoch that holds no learning reading: no forget could reach it.
    if not lineage.epoch_live(db, epoch) or (key is not None and not lineage.scope_live(db, epoch, *key)) \
            or (earlier is not None and not lineage.epoch_live(db, earlier)) \
            or not all(lineage.reading_held(db, seq) for seq in readings):
        return None
    pid = contracts.PREDICTION_ID_PREFIX + secrets.token_hex(contracts.PREDICTION_ID_HEX // 2)
    db.execute("INSERT INTO mcs_predictions(id,family,target_kind,target_ref,scope_digest,epoch_digest,issued_at,"
               "issued_state_version,due_at,distribution,mechanism,mechanism_version,settlement_rule,status) "
               "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (pid, family, contracts.TARGET_KINDS[0], str(question),
                lineage.digest(db, epoch, *key) if key else None, lineage.digest(db, epoch), float(now),
                store.state_version(db), None if due_at is None else float(due_at),
                json.dumps(distribution, allow_nan=False, separators=(",", ":")), predictor, _VERSION, _OWNER_ANSWER,
                _OPEN))
    # the asking epoch as a reference too: every lookup of a forget is then one index seek (lineage._of_epochs)
    refs = [("question", str(question)), ("epoch", lineage.digest(db, epoch))] + \
        [("reading", str(seq)) for seq in readings]
    if earlier is not None:
        refs.append(("epoch", lineage.digest(db, earlier)))
    db.executemany("INSERT INTO mcs_refs(owner_kind,owner_id,ref_kind,ref_id) VALUES(?,?,?,?)",
                   [(contracts.REF_OWNER_KINDS[0], pid, k, v) for k, v in refs])
    return pid


def emit(db, now, *, epoch, question=None, kind=None, scope=None, change=None, matched=None, ended=(),
         due_at=None):
    """The executive's hook after a recorded decision (caller owns the transaction; mcs_observe on). Voids the
    predictions of the questions the decision closed (`ended`: expired, or withdrawn as "resolved by evidence"), writes
    one prediction when the decision opened a question of a stored family (`question`: its new `pending.id`; `kind`,
    `scope`: the question's; `change`: the decision's change detection, beliefs._detect's result; `matched`: rule 4b's
    (earlier epoch, match_epochs result); `due_at`: when the question expires unanswered), and applies the retention
    (lineage.retain). Returns the new prediction's id, or None. Raises only what took the caller's transaction with it
    (_guarded), and then writes nothing more."""
    made = None
    if ended:
        with _guarded(db, "voiding the predictions of closed questions"):
            for pending_id in ended:
                _settle(db, pending_id, None, now)
    if question is not None:
        with _guarded(db, "writing a prediction"):
            made = _emit(db, now, epoch, question, kind, scope, change, matched, due_at)
    with _guarded(db, "the retention"):
        lineage.retain(db, now, written=made is not None)
    return made


def _settle(db, question, confirm, now):
    if not lineage.present(db):
        return 0
    where = " WHERE target_kind=? AND target_ref=? AND status=?"
    key = (contracts.TARGET_KINDS[0], str(question), _OPEN)
    if confirm is None:
        return db.execute("UPDATE mcs_predictions SET status=?, settled_at=?" + where, (_VOID, float(now), *key)
                          ).rowcount
    outcome = json.dumps({"value": int(bool(confirm))}, separators=(",", ":"))
    return db.execute("UPDATE mcs_predictions SET status=?, outcome=?, outcome_source=?, settled_at=?" + where,
                      (_SETTLED, outcome, contracts.OUTCOME_SOURCES[0], float(now), *key)).rowcount


def settle(db, question, confirm, now) -> int:
    """The executive's hook after the owner answered question `question` (caller owns the transaction; mcs_observe
    on): its open prediction is settled with value 1 (confirm=True: the change happened; "continue there") or 0
    (confirm=False), or made `void` (confirm=None: the owner answered without confirming or rejecting). Returns the
    rows changed (0 or 1). A settled or void prediction is never changed again (the database refuses it). Raises only
    what took the caller's transaction with it (_guarded)."""
    out = 0
    with _guarded(db, "settling a prediction"):
        out = _settle(db, question, confirm, now)
    return out


# ---- reading.next: recomputed from the scope's current segment --------------------------------------------------

def _softplus(x):
    return x + math.log1p(math.exp(-x)) if x > 0 else math.log1p(math.exp(x))


def _log_q(ones, zeros, e):
    """(ln P(next = 1), ln P(next = 0)) after `ones` ones and `zeros` zeros, under reading error e and a uniform hidden
    bit (ARCHITECTURE 7.2): p = logistic((ones - zeros) ln((1 - e)/e)), q = p (1 - e) + (1 - p) e, in logs."""
    hit, miss = math.log1p(-e), math.log(e)
    d = (ones - zeros) * (hit - miss)
    lp, lq = -_softplus(-d), -_softplus(d)          # ln p, ln (1 - p)
    return beliefs._lse(lp + hit, lq + miss), beliefs._lse(lp + miss, lq + hit)


def _segments(db, epoch):
    """{(channel, root): [(seq, corrected reading, time, consolidated)]}: the counted learning readings of each camera
    and word scope of the epoch in its current segment, in seq order (a journal event's recorded_at; a consolidated
    reading's consolidated_at, the only time it keeps, with consolidated 1)."""
    confirmed = beliefs.changes(db, epoch)["confirmed"]
    mechanism = confirmed.get("mechanism", [])[-1:]
    rows = db.execute("SELECT seq, channel, root, bit != action, recorded_at, 0 FROM evidence INDEXED BY evidence_epoch "
                      f"WHERE epoch=? AND channel IN ('camera','word') AND {beliefs.learning_sql(db)} ORDER BY seq",
                      (epoch,)).fetchall()
    if beliefs.has_consolidated(db):
        skip = set(beliefs._preceded(db, epoch))
        rows += [r for r in db.execute(
            "SELECT c.seq, c.channel, c.root, c.value, c.consolidated_at, 1 FROM evidence_consolidated c INDEXED BY "
            f"evidence_consolidated_epoch WHERE c.epoch=? AND c.channel IN ('camera','word') AND {beliefs._EARLIEST} "
            "ORDER BY c.seq", (epoch,)) if r[0] not in skip]
        rows.sort()
    out = {}
    for seq, channel, root, value, at, folded in rows:
        start = max([*confirmed.get(beliefs.scope_of(channel, root), [])[-1:], *mechanism], default=0)
        if seq >= start:
            out.setdefault((channel, root), []).append((seq, value, at, folded))
    return out


def _reading_records(db, since, as_of, scope):
    for (epoch, created) in db.execute("SELECT name, created_at FROM epochs ORDER BY created_at, name").fetchall():
        epoch_digest = lineage.digest(db, epoch)
        for (channel, root), readings in sorted(_segments(db, epoch).items(),
                                                key=lambda item: lineage.digest(db, epoch, *item[0])):
            digest = lineage.digest(db, epoch, channel, root)
            if scope is not None and scope not in (digest, epoch_digest):
                continue
            e = beliefs.READING_ERROR        # the value in force: the shipped one until Wave 4 adds profiles
            ones = zeros = 0
            issued, issued_folded = created, 0
            for seq, value, at, folded in readings:
                if (since is None or at >= since) and (as_of is None or at <= as_of):
                    ln1, _ = _log_q(ones, zeros, e)
                    # Issued when the reading before it came; a consolidated reading keeps only when it was
                    # consolidated, later than it came, so never issued after settled, and said in the strata.
                    strata = {"kind": channel}
                    if folded or (issued_folded and issued <= at):
                        strata["time"] = contracts.CONSOLIDATION_TIME
                    yield Settled(f"reading.next:{digest}:{seq}", "reading.next", digest, min(issued, at),
                                  {"p": math.exp(ln1), "e": e, "ones": ones, "zeros": zeros},
                                  _PREDICTORS["reading.next"], _VERSION, _RULES["reading.next"], {"value": value},
                                  contracts.OUTCOME_SOURCES[1], at, strata)
                ones, zeros, issued, issued_folded = ones + value, zeros + 1 - value, at, folded


def prequential(db, epoch) -> dict:
    """The cumulative one-step-ahead scores of `reading.next` for every camera and word scope of the epoch with a
    reading in its current segment, keyed by the scope's digest (in digest order: never a name, never a name's order):
    {"kind", "n", "ones", "zeros", "e" (the reading error in force), "log_score" (sum over the segment's readings of
    ln P(the reading), nats), "shipped" (the same at beliefs.READING_ERROR), "coin" (n ln 1/2), "brier" (summed)}.
    "log_score" is the segment's log marginal likelihood, beliefs._fresh(zeros, ones) at the shipped value, to 1e-12
    (ARCHITECTURE 7.2: the chain rule)."""
    beliefs.require_epoch(db, epoch)
    out = {}
    for (channel, root), readings in _segments(db, epoch).items():
        e = beliefs.READING_ERROR            # the value in force: the shipped one until Wave 4 adds profiles
        ones = zeros = 0
        logs, shipped, briers = [], [], []
        for _, value, _, _ in readings:
            ln1, ln0 = _log_q(ones, zeros, e)
            s1, s0 = _log_q(ones, zeros, beliefs.READING_ERROR)
            logs.append(ln1 if value else ln0)
            shipped.append(s1 if value else s0)
            briers.append((value - math.exp(ln1)) ** 2)
            ones, zeros = ones + value, zeros + 1 - value
        out[lineage.digest(db, epoch, channel, root)] = {
            "kind": channel, "n": ones + zeros, "ones": ones, "zeros": zeros, "e": e, "log_score": math.fsum(logs),
            "shipped": math.fsum(shipped), "coin": (ones + zeros) * math.log(.5), "brier": math.fsum(briers)}
    return dict(sorted(out.items()))


# ---- the stored families and the adapters ---------------------------------------------------------------------------

def _stored_records(db, family, since, as_of, scope):
    if not lineage.present(db):
        return
    where, params = ["p.family=?", "p.status=?"], [family, _SETTLED]
    if since is not None:
        where.append("p.settled_at>=?")
        params.append(since)
    if as_of is not None:
        where.append("p.settled_at<=?")
        params.append(as_of)
    if scope is not None:
        where.append("(p.scope_digest=? OR p.epoch_digest=?)")
        params += [scope, scope]
    for (pid, digest, issued, distribution, mechanism, version, rule, outcome, source, at, asked) in db.execute(
            "SELECT p.id, p.scope_digest, p.issued_at, p.distribution, p.mechanism, p.mechanism_version, "
            "p.settlement_rule, p.outcome, p.outcome_source, p.settled_at, q.scope FROM mcs_predictions p "
            "LEFT JOIN pending q ON q.id=CAST(p.target_ref AS INTEGER) AND p.target_kind='question' "
            f"WHERE {' AND '.join(where)} ORDER BY p.settled_at, p.id", params).fetchall():
        kind = _KIND_OF_SCOPE.get((asked or "").split(":", 1)[0])
        yield Settled(pid, family, digest, issued, json.loads(distribution), mechanism, version, rule,
                      json.loads(outcome), source, at, {"kind": kind} if kind else {})


def _web_records(db, family, since, as_of, scope):
    if scope is not None or not beliefs._has_table(db, "web_predictions") \
            or not beliefs._has_table(db, "web_hypotheses"):
        return
    from ..webcortex import evolution       # lazy: only the adapters read the Web Cortex's records
    for wid, p, value, created, checked, kind in evolution.settled_predictions(
            db, about_knowledge=family == "retest.still_holds", since=since, as_of=as_of):
        yield Settled(f"web_predictions:{wid}", family, None, created, {"p": float(p)}, _PREDICTORS[family],
                      _VERSION, _RULES[family], {"value": value}, contracts.OUTCOME_SOURCES[4], checked,
                      {"kind": kind} if kind in contracts.STRATUM_KINDS else {})


def _reading_counts(db, epoch, as_of):
    """How many `reading.next` records the epoch's camera and word scopes hold (settled at or before `as_of`): exactly
    the readings _segments lists, counted per scope and per change bucket with no record built: by beliefs._aggregate
    (the belief path's own tallies) without `as_of`; with it, in SQL by the times _segments gives the readings."""
    confirmed = beliefs.changes(db, epoch)["confirmed"]
    mechanism = confirmed.get("mechanism", [])[-1:]
    bounds = sorted({seq for seqs in confirmed.values() for seq in seqs})
    counts = {}

    def add(rows, sign=1):
        for channel, root, b, n in rows:
            counts.setdefault((channel, root), {}).setdefault(b, 0)
            counts[(channel, root)][b] += sign * n
    if as_of is None:       # the belief path's own tallies (covering indexes): its counts are these readings
        _, raw = beliefs._aggregate(db, epoch, bounds)
        add((channel, root, b, n0 + n1) for (channel, root, b), (n0, n1, _) in raw.items()
            if channel in contracts.SCOPE_KINDS)
    else:                   # by the readings' times, as _segments gives them
        bucket = "+".join(["({s}>=?)"] * len(bounds)) or "0"
        add(db.execute(f"SELECT channel, root, {bucket.format(s='seq')} AS b, count(*) FROM evidence WHERE epoch=? "
                       f"AND channel IN ('camera','word') AND {beliefs.learning_sql(db)} AND recorded_at<=? "
                       "GROUP BY channel, root, b", (*bounds, epoch, as_of)))
        if beliefs.has_consolidated(db):
            where = f"c.epoch=? AND c.channel IN ('camera','word') AND {beliefs._EARLIEST} AND c.consolidated_at<=?"
            add(db.execute(f"SELECT c.channel, c.root, {bucket.format(s='c.seq')} AS b, count(*) FROM "
                           f"evidence_consolidated c WHERE {where} GROUP BY c.channel, c.root, b",
                           (*bounds, epoch, as_of)))
            preceded = beliefs._preceded(db, epoch)       # first readings whose sample has an earlier journal copy
            for first in range(0, len(preceded), 400):
                chunk = preceded[first:first + 400]
                add(db.execute(f"SELECT c.channel, c.root, {bucket.format(s='c.seq')} AS b, count(*) FROM "
                               f"evidence_consolidated c WHERE {where} AND c.seq IN ({','.join('?' * len(chunk))}) "
                               "GROUP BY c.channel, c.root, b", (*bounds, epoch, as_of, *chunk)), -1)
    out = {}
    for (channel, root), by_bucket in counts.items():
        start = max([*confirmed.get(beliefs.scope_of(channel, root), [])[-1:], *mechanism], default=0)
        # every change seq is a bound, so a bucket lies wholly in the current segment or wholly before it
        n = sum(k for b, k in by_bucket.items() if start == 0 or (b and bounds[b - 1] >= start))
        if n:
            out[(channel, root)] = n
    return out


def counts(db, *, as_of=None) -> dict:
    """{family: how many settled predictions `settled(db, family, as_of=as_of)` yields} for every Wave 1 family, the
    families settled by the system itself included, counted in SQL with no record built (the agent's status shows
    counts only). Reads only."""
    out = {}
    for family in contracts.WAVE1_FAMILIES:
        if family == "reading.next":
            out[family] = sum(n for (epoch,) in db.execute("SELECT name FROM epochs").fetchall()
                              for n in _reading_counts(db, epoch, as_of).values())
        elif family in contracts.STORED_FAMILIES:
            out[family] = db.execute(
                "SELECT count(*) FROM mcs_predictions WHERE family=? AND status=?"
                + ("" if as_of is None else " AND settled_at<=?"),
                (family, _SETTLED, *([] if as_of is None else [as_of]))).fetchone()[0] if lineage.present(db) else 0
        elif beliefs._has_table(db, "web_predictions") and beliefs._has_table(db, "web_hypotheses"):
            from ..webcortex import evolution       # lazy, as the adapters
            out[family] = len(evolution.settled_predictions(db, about_knowledge=family == "retest.still_holds",
                                                            as_of=as_of))
        else:
            out[family] = 0
    return out


def settled(db, family, *, since=None, as_of=None, scope=None):
    """Every settled prediction of one family, as Settled records (oldest settlement first; `reading.next` scope by
    scope in digest order, each scope's readings in their order): settled at or after
    `since` and at or before `as_of` (seconds; None: no bound), and, with `scope` (a lineage.digest), only those about
    that scope or that epoch. Void and expired predictions are not settled and are not returned; a `web_predictions`
    outcome 'inconclusive', one without a forecast and one whose settling observation was forgotten are not either
    (as evolution.calibration). Reads only; needs no setting. Raises ValueError for a family that is not Wave 1's."""
    if family not in contracts.WAVE1_FAMILIES:
        raise ValueError(f"{family!r} is not a family of the Wave 1 ledger {contracts.WAVE1_FAMILIES}")
    if family == "reading.next":
        return _reading_records(db, since, as_of, scope)
    if family in contracts.STORED_FAMILIES:
        return _stored_records(db, family, since, as_of, scope)
    return _web_records(db, family, since, as_of, scope)


# ---- scoring (ARCHITECTURE 4, last paragraph) -----------------------------------------------------------------------

def _figure(value, low, high, n):
    return {"value": value, "interval": [low, high], "n": n}


def _mean(values):
    """The mean with a 90 % interval (normal, with the sample standard deviation)."""
    n = len(values)
    mean = math.fsum(values) / n
    sd = math.sqrt(math.fsum((v - mean) ** 2 for v in values) / (n - 1)) if n > 1 else 0.0
    half = _Z90 * sd / math.sqrt(n)
    return _figure(mean, mean - half, mean + half, n)


def _share(k, n):
    """k of n with a 90 % Wilson interval."""
    p = k / n
    centre = (p + _Z90 ** 2 / (2 * n)) / (1 + _Z90 ** 2 / n)
    half = _Z90 / (1 + _Z90 ** 2 / n) * math.sqrt(p * (1 - p) / n + _Z90 ** 2 / (4 * n * n))
    return _figure(p, max(0.0, centre - half), min(1.0, centre + half), n)


def _decomposition(p, y):
    """Brier, reliability, resolution, uncertainty and the within-bin remainder (Brier = reliability - resolution +
    uncertainty + remainder) over _BINS equal-width forecast bins, and the base-rate reference (the Brier of always
    forecasting the observed rate, which is the uncertainty) and the skill against it. Vectorised over the rows of
    p, y (one resample per row)."""
    n = p.shape[-1]
    brier = ((p - y) ** 2).mean(axis=-1)
    base = y.mean(axis=-1)
    bins = np.minimum((p * _BINS).astype(np.int64), _BINS - 1)
    rows = np.arange(p.shape[0])[:, None] * _BINS
    flat = (bins + rows).ravel()
    size = p.shape[0] * _BINS
    count = np.bincount(flat, minlength=size).reshape(-1, _BINS)
    psum = np.bincount(flat, weights=p.ravel(), minlength=size).reshape(-1, _BINS)
    ysum = np.bincount(flat, weights=y.ravel(), minlength=size).reshape(-1, _BINS)
    with np.errstate(invalid="ignore", divide="ignore"):
        pbar = np.where(count > 0, psum / count, 0.0)
        ybar = np.where(count > 0, ysum / count, 0.0)
    reliability = (count * (pbar - ybar) ** 2).sum(axis=-1) / n
    resolution = (count * (ybar - base[:, None]) ** 2).sum(axis=-1) / n
    uncertainty = base * (1 - base)
    with np.errstate(invalid="ignore", divide="ignore"):
        skill = np.where(uncertainty > 0, 1 - brier / np.where(uncertainty > 0, uncertainty, 1), np.nan)
    return {"reliability": reliability, "resolution": resolution, "uncertainty": uncertainty,
            "remainder": brier - (reliability - resolution + uncertainty), "reference_brier": uncertainty,
            "skill": skill}


def _score_binary(rows):
    p = np.array([float(r.distribution["p"]) for r in rows])
    y = np.array([float(r.outcome["value"]) for r in rows])
    n = len(rows)
    asserted = p >= .5
    logs = [max(math.log(max(q, contracts.LOG_SCORE_FLOOR)), _LOG_CAP)
            for q in np.where(y == 1, p, 1 - p).tolist()]
    k = int(y.sum())
    base = k / n
    reference_logs = [max(math.log(max(base if v else 1 - base, contracts.LOG_SCORE_FLOOR)), _LOG_CAP)
                      for v in y.tolist()]
    point = _decomposition(p[None, :], y[None, :])
    rng = np.random.default_rng(0)
    draws = rng.integers(0, n, size=(_BOOTSTRAP, n))
    resampled = _decomposition(p[draws], y[draws])
    decomposition = {}
    for name, values in resampled.items():
        value = float(point[name][0])
        finite = values[np.isfinite(values)]
        if math.isfinite(value) and len(finite):
            decomposition[name] = _figure(value, float(np.quantile(finite, .05)), float(np.quantile(finite, .95)), n)
        else:       # undefined (the skill when every outcome is the same): None, never NaN, which is not JSON
            decomposition[name] = {"value": None, "interval": None, "n": n}
    return {"brier": _mean(((p - y) ** 2).tolist()), "log_score": _mean(logs),
            "base_rate": _share(k, n), "reference_log_score": _mean(reference_logs),
            "reference_brier": decomposition.pop("reference_brier"), "skill": decomposition.pop("skill"),
            "decomposition": decomposition,
            "precision": _share(int((y[asserted] == 1).sum()), int(asserted.sum())) if asserted.any() else
            {"value": None, "interval": None, "n": 0}}


def _score_readings(rows):
    logs, shipped, briers = [], [], []
    for r in rows:
        d, value = r.distribution, r.outcome["value"]
        ln1, ln0 = _log_q(d["ones"], d["zeros"], d["e"])
        s1, s0 = _log_q(d["ones"], d["zeros"], beliefs.READING_ERROR)
        logs.append(max(ln1 if value else ln0, _LOG_CAP))
        shipped.append(max(s1 if value else s0, _LOG_CAP))
        briers.append((value - math.exp(ln1)) ** 2)
    n = len(rows)
    coin = math.log(.5)
    return {"log_score": _mean(logs), "brier": _mean(briers),
            "references": {"coin": _figure(coin, coin, coin, n), "shipped": _mean(shipped)}}


def score(rows) -> dict:
    """The scores of settled records of one family (ARCHITECTURE 4): {"family", "n", "own_pipeline"} and, with at
    least contracts.MIN_OUTCOMES records, the figures, each {"value", "interval" (90 %), "n"}; below it "status":
    "not enough outcomes" and no figure. Binary families: Brier and its decomposition over ten forecast bins
    (reliability, resolution, uncertainty, and the within-bin remainder that makes them add up to the Brier), the
    base-rate reference and the skill against it, the log score capped at ln(1/0.001) beside the base rate's, the
    base rate, and the precision of the forecasts at p >= 0.5. `reading.next`: the mean log score in nats per reading
    beside the coin (ln 1/2) and the shipped reading error on the same readings, and the Brier. Raises ValueError for
    records of more than one family."""
    rows = list(rows)
    families = {r.family for r in rows}
    if len(families) > 1:
        raise ValueError(f"score one family at a time, not {sorted(families)}")
    family = families.pop() if families else None
    out = {"family": family, "n": len(rows), "own_pipeline": family in contracts.OWN_PIPELINE_FAMILIES}
    if len(rows) < contracts.MIN_OUTCOMES:
        return out | {"status": contracts.NOT_ENOUGH}
    return out | (_score_readings(rows) if family == "reading.next" else _score_binary(rows))
