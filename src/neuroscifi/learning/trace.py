"""The decision trace and its settlement (spec RECURSIVE 3, 15.1, 15.9, 16.2, 16.3; the lead's two additions to R2-B).

Emission. executive._decide calls after_decision() once per recorded decision. With learning at `observe` or
`propose`, a decision in one of learned-v1's regions (learning/rule.py: a to d_prime, decided by whatever rule is in
force) writes one trace: its stratum (the region and the kind of scope it is about), the feature vector, the actions
allowed there with a score each (the candidate's scores when one decided; otherwise 1 for the action the rule in force
chose and 0 for the others), the action taken (after the ask budget), the probability the beliefs hold for the
mapping it is about, and for an act the probability held for each scored scope (learning_trace_scopes: in d and d_prime
the mechanism and every camera and partner with a reading; in a, b and c, where rules-v1 does not act, the scope the
region is about: the suspected scope, the mechanism, the ambiguous partner). rules-v1's own
choice is always recoverable: it is the action taken, unless a learning_uses row of the decision names another. A
decision that learned-v1's candidate changed (its action is not the one rules-v1 would have taken) is traced and its
use written whatever the setting, because a use names its trace (ADR-122 item 3): turning learning off stops the trace
of ordinary decisions and the settlement, never the record of what a candidate changed. With learning off and no such
decision nothing is read but the settings row, and nothing is written.

Settlement (settle(); idempotent, from records the product already has, no clock and no background entry: it runs
from after_decision() at each recorded decision and from after_answer() when the owner answers, with learning on):
  ask             the question the decision opened (a decision that kept an open one is closed with no outcome):
                  `confirmed` or `rejected` by the owner's confirm (source owner), `void` for an answer without
                  confirm (owner) or a question that expired or was withdrawn (window).
  test_reference  the request the decision opened: once a reference reading arrived after its horizon,
                  `informative` when rules-v1's decision now differs from rules-v1's decision without the readings
                  that served that request, else `uninformative` (source reference; only at a decision, the next one
                  after the reading; spec 16.3: against rules-v1, not against learned-v1). A request names no root,
                  so the readings that served it are the reference readings that arrived after its horizon and up to
                  its closing (the last reading recorded by the time it was closed; all of them while it is open);
                  later reference readings stay in both readings of the decision. They are removed and put back
                  (_undone). `unanswered` when the request ended with no reading (window).
  defer           no outcome: closed when it is written, with its costs.
  act             per scored scope, provisional: `wrong` (owner) when a change of that scope the owner confirmed after
                  the act has its start at or before the act's horizon and after the last change of the scope known at
                  the act; else `unrefuted` (window) once SETTLE_WINDOW further readings of the scope arrived. An owner's
                  confirmation turns an `unrefuted` into `wrong` (the one permitted move, spec 16.2) while it is not
                  final. The trace is closed once every scope has an outcome. The product has no epoch end (spec 16.2
                  makes the epoch's end the moment an outcome is final); its stand-in is `final_after_days`
                  (learning/config.py, default FINAL_AFTER_DAYS = 14; the harness may set it): an `unrefuted`
                  outcome becomes final (final_at) that many days after it was settled, and a confirmation the owner
                  makes later no longer turns it into `wrong` (the schema's trigger refuses it too).
  The change test of beliefs settles nothing.

Reference readings as a second source (learning settle_sources `owner+reference`, default `owner`, which never reads a
reference reading for an act's settlement). A reference root reads the mechanism through its fixture's polarity, which
is unknown (flip probability beliefs.REFERENCE_FLIP): reading = w XOR polarity, with beliefs' reading error. So:
  mechanism       settled when reference readings alone say so: the reference readings among the first
                  SETTLE_WINDOW learning readings after the act's horizon, each root's polarity integrated out with
                  beliefs' own arithmetic (beliefs._group_values) and a uniform prior on w (no belief of the
                  individual's is used), give P(w differs from the mechanism bit the act held). At or above
                  REFERENCE_SETTLE the outcome is `wrong`, at or below 1 - REFERENCE_SETTLE `unrefuted`, both with
                  source reference; in between it waits for the window. One root alone can never settle: with its
                  polarity unknown, however many of its readings agree, P(w) stays at most 1 - REFERENCE_FLIP = 0.85;
                  it takes readings of at least two roots that agree. settle() returns, with each outcome it wrote
                  from reference readings, the number of reference readings it rested on; no numeric field of a
                  scope's row fits that count (probability is the probability held at the act, final_at a time), so
                  it is returned and not stored.
                  What this cannot tell: readings after the act measure w as it is after the act. A mechanism that
                  was as the act held it and changed after the act, inside the window, reads exactly as a mechanism
                  the act held wrongly; reference settlement counts both as `wrong`. Only the owner's confirmation of
                  a change, with its start, separates them.
  camera, word    never settled by reference readings: a camera's or partner's relation is w XOR its own bit, and a
                  reference reading tells nothing about that bit; without a camera or word reading (which this source
                  may not use) the relation is not identified. They settle by the owner and the window only.
The mechanism bit the act held is recomputed when a verdict is near: beliefs without the readings after the act's
horizon and without the changes confirmed after the act (_undone; the trace keeps the probability held, not the
bit). The noise profiles are those in force at the recompute.

Everything a trace holds is numbers, ids, digests and the closed words of learning/record.py, through which every row
is written (a reference outcome too: record.settle_scope with source `reference`).
"""

from __future__ import annotations

import logging

from ..instance import beliefs, executive, governance, store
from . import config, record
from . import rule as seam

log = logging.getLogger(__name__)

DAY = 86_400.0
SETTLE_WINDOW = 12          # registered (spec 15.1): further readings of a scope that close its window
REFERENCE_SETTLE = 0.9      # the probability from which reference readings alone settle an act's mechanism scope
_ON = ("observe", "propose")


def _guarded(db, what, run):
    """run() inside a savepoint: a failure is logged and undone, and the decision or the answer stands as it is. A
    failure that took the whole transaction with it is raised, as from any statement of the caller's own."""
    db.execute("SAVEPOINT learning_trace")
    try:
        run()
    except Exception as exc:          # noqa: BLE001 - logged; the decision stands
        if not db.in_transaction:
            raise
        db.execute("ROLLBACK TO learning_trace")
        db.execute("RELEASE learning_trace")
        log.warning("learning %s failed (%s); the executive's result is unchanged", what, type(exc).__name__)
        return
    db.execute("RELEASE learning_trace")


# ---- emission ---------------------------------------------------------------------------------------------------------

def after_decision(db, *, epoch, now, rule, seen, chosen, decision_id, state_version, horizon, decision, asks_before,
                   budget, rules_final, opened=None):
    """Inside _decide's transaction, after its decision row: trace it (learning on, or a candidate changed it), then
    settle the epoch's earlier traces (learning on). `opened`: the question the decision opened, if any. A failure of
    a changed decision's trace or use is raised (executive._decide then undoes the decision and decides by
    rules-v1)."""
    learned = seen.get("learned")
    changed = learned is not None and rules_final != decision
    on = config.load(db).config.mode in _ON
    if changed:                         # the use is part of the decision: a failure here records neither
        emit(db, epoch=epoch, now=now, rule=rule, seen=seen, chosen=chosen, decision_id=decision_id,
             state_version=state_version, horizon=horizon, decision=decision, asks_before=asks_before, budget=budget,
             use=rules_final, pending_id=opened)
    elif on:
        _guarded(db, "trace", lambda: emit(db, epoch=epoch, now=now, rule=rule, seen=seen, chosen=chosen,
                                           decision_id=decision_id, state_version=state_version, horizon=horizon,
                                           decision=decision, asks_before=asks_before, budget=budget, use=None))
    if on:
        _guarded(db, "settlement", lambda: settle(db, epoch, now, at_decision=True))


def after_answer(db, epoch, now):
    """Inside resolve's transaction: settle the epoch's traces the owner's answer reaches (learning on)."""
    if config.load(db).config.mode in _ON:
        _guarded(db, "settlement", lambda: settle(db, epoch, now, at_decision=False))


def _act_scopes(assessed, ctx, digest, epoch, instance_id):
    result = assessed[0]
    if ctx["region"] not in ("d", "d_prime"):     # an act where rules-v1 would not act (a candidate, information-v1)
        names = [ctx["scope"]]                      # is scored on the scope its region is about
    else:
        names = ["mechanism"] + [beliefs.scope_of("camera", r) for r, v in sorted(result["sensors"].items())
                                 if v["n"]] + [beliefs.scope_of("word", r) for r, v in sorted(result["partners"].items())
                                               if v["n"]]
    out = []
    for name in names:
        kind = seam.kind_of(name)
        out.append({"scope_digest": digest(epoch, name), "scope_kind": kind,
                    "root_digest": None if kind == "mechanism" else governance.root_digest(instance_id,
                                                                                           name.split(":", 1)[1]),
                    "stratum": f"{ctx['region']}.{kind}", "probability": seam.held(assessed, name)})
    return out


def emit(db, *, epoch, now, rule, seen, chosen, decision_id, state_version, horizon, decision, asks_before, budget,
         use, pending_id=None):
    """Write the decision's trace (nothing outside the regions); with `use` (rules-v1's action), the candidate's use,
    naming the question the decision opened (`pending_id`)."""
    assessed = seen.get("assessed")
    learned = seen.get("learned")
    digest = seam.digester(db)
    if learned is not None:
        ctx, allowed, candidate = learned["context"], learned["allowed"], learned["candidate"]
    else:
        rules_choice = chosen
        if rule == "information-v1" and seen.get("late"):
            rules_choice = executive._late_rules(db, epoch, assessed[0], horizon)
        where = seam.region(assessed, rules_choice, seen.get("late"))
        if where is None:
            return None
        ctx = seam.context(db, epoch, assessed, where, rules_choice, asks_before, budget, digest)
        # the rule in force scores 1 for its choice (information-v1's may lie outside rules-v1's region) and 0 else
        allowed = {a: 0.0 for a in seam.allowed_actions(where, rules_choice)} | {chosen[0]: 1.0}
        candidate = None
    instance_id = store.birth(db)["instance_id"]
    scopes = _act_scopes(assessed, ctx, digest, epoch, instance_id) if decision == "act" else ()
    tid = record.write_trace(db, epoch_digest=digest(epoch), decision_id=decision_id, state_version=state_version,
                             horizon=horizon, stratum=ctx["stratum"], rule=rule, features=list(ctx["x"]),
                             allowed=allowed, action=decision, confidence=ctx["confidence"], issued_at=now,
                             scopes=scopes, candidate_id=candidate)
    if decision == "defer" or (decision == "act" and not scopes):
        record.close_trace(db, tid, settled_at=now, elapsed=0.0, references_requested=0, questions_asked=0)
    if use is not None:
        record.record_use(db, decision_id=decision_id, candidate_id=candidate, trace_id=tid, rules_action=use,
                          taken_action=decision, at=now, pending_id=pending_id)
    return tid


# ---- settlement -------------------------------------------------------------------------------------------------------

def _opened(db, epoch, decision_id, action):
    """(id, resolved_at, resolution) of the question or request the decision opened, or None when it kept one that
    was open already. The question has the opening decision's time and scope, and of several decisions at that time
    and scope only the first can have opened it (the later ones found it open)."""
    row = db.execute("SELECT created_at, scope FROM decisions WHERE id=?", (decision_id,)).fetchone()
    if row is None or db.execute("SELECT min(id) FROM decisions WHERE epoch=? AND created_at=? AND scope IS ?",
                                 (epoch, row[0], row[1])).fetchone()[0] != decision_id:
        return None
    kinds = ("ask", "calibrate") if action == "ask" else ("test_reference",)
    return db.execute(f"SELECT id, resolved_at, resolution FROM pending WHERE epoch=? AND kind IN "
                      f"({','.join('?' * len(kinds))}) AND scope IS ? AND created_at=? ORDER BY id LIMIT 1",
                      (epoch, *kinds, row[1], row[0])).fetchone()


def _names(db, epoch, digest):
    """{scope digest: scope name} of the mechanism and every camera and partner the epoch has read."""
    names = {digest(epoch): "mechanism"}
    sql = "SELECT DISTINCT channel, root FROM {t} WHERE epoch=? AND channel IN ('camera','word')"
    tables = ["evidence"] + (["evidence_consolidated"] if beliefs._has_table(db, "evidence_consolidated") else [])
    for table in tables:
        for channel, root in db.execute(sql.format(t=table), (epoch,)):
            scope = beliefs.scope_of(channel, root)
            names[digest(epoch, scope)] = scope
    return names


def _undone(db, statements, read):
    """read(db) with `statements` applied and then undone: a savepoint inside the caller's transaction, rolled back
    before anything else is written. It stands for the specification's "in-memory copy" (spec 15.1, 16.3): a copy
    cannot be taken from inside the decision's own write transaction (SQLite's backup waits for the lock that
    transaction holds), and the savepoint gives the same rows to the same arithmetic. Nothing in the decision path
    caches a belief by state version (beliefs' one cache is keyed by counts), so nothing read here outlives it."""
    db.execute("SAVEPOINT learning_without")
    try:
        for sql, params in statements:
            db.execute(sql, params)
        return read(db)
    finally:
        db.execute("ROLLBACK TO learning_without")
        db.execute("RELEASE learning_without")


def _deleting(db, where, params):
    """DELETE statements for the evidence rows `where` selects, raw and consolidated."""
    tables = ["evidence"] + (["evidence_consolidated"] if beliefs._has_table(db, "evidence_consolidated") else [])
    return [(f"DELETE FROM {t} WHERE {where}", params) for t in tables]


def served_by(db, epoch, after, closed_at) -> tuple:
    """(after, through): the seqs bounding the reference readings that served a request with horizon #`after`:
    those after it and up to the last reading recorded by `closed_at` (None: the request is open; every one)."""
    if closed_at is None:
        return after, None
    through = db.execute("SELECT max(seq) FROM evidence WHERE epoch=? AND recorded_at<=?", (epoch, closed_at)
                         ).fetchone()[0]
    return after, max(after, through or 0)


def informative(db, epoch, after, through=None) -> bool:
    """Whether rules-v1's decision now differs from its decision without the epoch's reference readings with seq
    after `after` and up to `through` (None: no upper bound), the readings that served one request (spec 16.3; read
    with them removed and put back, _undone)."""
    def choice(conn):
        return executive._policy(conn, epoch, True, None, executive._horizon(conn, epoch), "rules-v1")[:3]
    where, params = "epoch=? AND channel='reference' AND seq>?", (epoch, after)
    if through is not None:
        where, params = where + " AND seq<=?", params + (through,)
    without = _undone(db, _deleting(db, where, params), choice)
    return choice(db) != without


def _readings_after(db, epoch, after, limit):
    """[(seq, channel, root, corrected reading)] of the epoch's first `limit` learning readings after #`after`."""
    rows = db.execute(f"SELECT seq, channel, root, bit != action FROM evidence WHERE epoch=? AND seq>? AND "
                      f"{beliefs.learning_sql(db)} ORDER BY seq LIMIT ?", (epoch, after, limit)).fetchall()
    if beliefs._has_table(db, "evidence_consolidated"):
        rows += db.execute(f"SELECT c.seq, c.channel, c.root, c.value FROM evidence_consolidated c WHERE c.epoch=? "
                           f"AND c.seq>? AND {beliefs._EARLIEST} ORDER BY c.seq LIMIT ?", (epoch, after, limit)).fetchall()
    return sorted(rows)[:limit]


def reference_probability(readings) -> tuple:
    """(P(w = 1) from the reference readings among `readings` alone, the number of roots), each root's fixture
    polarity integrated out by beliefs' arithmetic, w uniform a priori; (None, 0) with no reference reading."""
    tallies = {}
    for _, channel, root, value in readings:
        if channel == "reference":
            tallies.setdefault(root, [0, 0])[int(value)] += 1
    if not tallies:
        return None, 0
    llr = 0.0
    for root in sorted(tallies):
        zero, one = beliefs._group_values(*tallies[root])
        llr += one - zero
    return beliefs._logistic(llr), len(tallies)


def _acted_bit(db, epoch, horizon, issued_at) -> int:
    """The mechanism bit the beliefs held at an act (its MAP): beliefs without the readings after the act's horizon
    and the changes confirmed after the act (_undone)."""
    statements = _deleting(db, "epoch=? AND seq>?", (epoch, horizon))
    if beliefs._has_changepoints(db):
        statements.append(("DELETE FROM changepoints WHERE epoch=? AND created_at>?", (epoch, issued_at)))
    p = _undone(db, statements, lambda conn: beliefs._assess(conn, epoch, detect=False, legacy=False)[0]
                ["mechanism"]["p_inverted"])
    return 1 if p >= 0.5 else 0


def _owner_wrong(db, epoch, digest, final_after):
    """Every act scope a change the owner confirmed after the act reaches back over: wrong (source owner), at the
    confirmation's time; an `unrefuted` outcome only when the confirmation came before the outcome was final (its
    final_at, or `final_after` seconds after it was settled where final_at is not written yet)."""
    if not beliefs._has_changepoints(db):
        return
    confirmed = db.execute("SELECT scope, since_seq, created_at FROM changepoints WHERE epoch=? AND confirmed=1 "
                           "ORDER BY id", (epoch,)).fetchall()
    for scope, since_seq, created in confirmed:
        if scope != "mechanism" and not scope.startswith(("camera:", "partner:")):
            continue
        rows = db.execute(
            "SELECT s.trace_id, s.settled_at, t.issued_at FROM learning_trace_scopes s JOIN learning_traces t "
            "ON t.id = s.trace_id WHERE t.epoch_digest=? AND t.action='act' AND s.scope_digest=? "
            "AND (s.outcome IS NULL OR (s.outcome='unrefuted' AND coalesce(s.final_at, s.settled_at + ?)>=?)) "
            "AND t.issued_at<? AND t.horizon>=?",
            (digest(epoch), digest(epoch, scope), final_after, created, created, since_seq))
        for trace_id, settled_at, issued_at in rows.fetchall():
            known = [s for sc, s, c in confirmed if sc == scope and c <= issued_at]
            if known and since_seq <= max(known):
                continue                    # the act already held a change at or after this one
            record.settle_scope(db, trace_id, digest(epoch, scope), outcome="wrong",
                                at=max(float(created), settled_at or 0.0))


def settle(db, epoch, now, *, at_decision) -> list:
    """Settle what the records allow now (module doc); idempotent. `at_decision`: called at a recorded decision (a
    reference request's informativeness is measured only there, at the decision after the reading). Returns
    [{"trace", "scope_digest", "outcome", "references"}] of the outcomes written from reference readings now, each
    with the number of reference readings it rested on."""
    digest = seam.digester(db)
    cfg = config.load(db).config
    by_reference, final_after = cfg.settle_sources == "owner+reference", cfg.final_after_days * DAY
    _owner_wrong(db, epoch, digest, final_after)
    names, by_readings = None, []
    for tid, decision_id, horizon, action, issued_at in db.execute(
            "SELECT id, decision_id, horizon, action, issued_at FROM learning_traces WHERE epoch_digest=? "
            "AND settled_at IS NULL ORDER BY issued_at, id", (digest(epoch),)).fetchall():
        if action in ("ask", "test_reference"):
            opened = _opened(db, epoch, decision_id, action)
            if opened is None:
                record.close_trace(db, tid, settled_at=now, elapsed=now - issued_at, references_requested=0,
                                   questions_asked=0)
                continue
            pid, resolved_at, resolution = opened
            if action == "ask":
                if resolved_at is None:
                    continue
                cp = db.execute("SELECT confirmed FROM changepoints WHERE pending_id=? ORDER BY id LIMIT 1",
                                (pid,)).fetchone() if beliefs._has_changepoints(db) else None
                if cp is not None:
                    outcome, source = ("confirmed" if cp[0] else "rejected"), "owner"
                elif (resolution or "").startswith(executive._SYSTEM_RESOLUTIONS):
                    outcome, source = "void", "window"
                else:
                    outcome, source = "void", "owner"
                at = max(resolved_at, issued_at)
                record.settle_trace(db, tid, outcome=outcome, source=source, settled_at=at, elapsed=at - issued_at,
                                    references_requested=0, questions_asked=1)
                continue
            arrived = seam.first_reference_after(db, epoch, horizon)
            if arrived is not None and at_decision:
                served = served_by(db, epoch, horizon, resolved_at)
                outcome = "informative" if informative(db, epoch, *served) else "uninformative"
                record.settle_trace(db, tid, outcome=outcome, source="reference", settled_at=now,
                                    elapsed=now - issued_at, references_requested=1, questions_asked=0)
            elif arrived is None and resolved_at is not None:
                at = max(resolved_at, issued_at)
                record.settle_trace(db, tid, outcome="unanswered", source="window", settled_at=at,
                                    elapsed=at - issued_at, references_requested=1, questions_asked=0)
            continue
        if action != "act":
            continue
        names = names if names is not None else _names(db, epoch, digest)
        open_scopes = db.execute("SELECT scope_digest, scope_kind FROM learning_trace_scopes WHERE trace_id=? "
                                 "AND outcome IS NULL", (tid,)).fetchall()
        for scope_digest, kind in open_scopes:
            name = names.get(scope_digest)
            if name is None:
                continue
            if by_reference and kind == "mechanism":
                done = _by_reference(db, epoch, tid, scope_digest, horizon, issued_at, now)
                if done is not None:
                    by_readings.append({"trace": tid, "scope_digest": scope_digest, "outcome": done[0],
                                        "references": done[1]})
                    continue
            if executive._new_events(db, epoch, name, horizon) >= SETTLE_WINDOW:
                record.settle_scope(db, tid, scope_digest, outcome="unrefuted", at=now)
        if not db.execute("SELECT 1 FROM learning_trace_scopes WHERE trace_id=? AND outcome IS NULL",
                          (tid,)).fetchone():
            record.close_trace(db, tid, settled_at=now, elapsed=now - issued_at, references_requested=0,
                               questions_asked=0)
    for trace_id, scope_digest, settled_at in db.execute(
            "SELECT s.trace_id, s.scope_digest, s.settled_at FROM learning_trace_scopes s JOIN learning_traces t "
            "ON t.id = s.trace_id WHERE t.epoch_digest=? AND s.outcome='unrefuted' AND s.final_at IS NULL "
            "AND s.settled_at + ? <= ?", (digest(epoch), final_after, now)).fetchall():
        record.finalise_scope(db, trace_id, scope_digest, settled_at + final_after)
    return by_readings


def _by_reference(db, epoch, trace_id, scope_digest, horizon, issued_at, now):
    """Settle an act's mechanism scope from reference readings alone when they reach REFERENCE_SETTLE either way:
    (the outcome written, the number of reference readings it rested on), or None."""
    readings = _readings_after(db, epoch, horizon, SETTLE_WINDOW)
    p_one, roots = reference_probability(readings)
    if p_one is None or not (p_one >= REFERENCE_SETTLE or p_one <= 1 - REFERENCE_SETTLE):
        return None
    bit = _acted_bit(db, epoch, horizon, issued_at)
    p_wrong = p_one if bit == 0 else 1.0 - p_one
    outcome = "wrong" if p_wrong >= REFERENCE_SETTLE else "unrefuted" if p_wrong <= 1 - REFERENCE_SETTLE else None
    if outcome is None:
        return None
    record.settle_scope(db, trace_id, scope_digest, outcome=outcome, at=now, source="reference")
    return outcome, sum(1 for r in readings if r[1] == "reference")


__all__ = ["REFERENCE_SETTLE", "SETTLE_WINDOW", "after_answer", "after_decision", "emit", "informative",
           "reference_probability", "served_by", "settle"]
