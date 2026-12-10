"""The decision trace and its settlement (spec RECURSIVE 3, 15.1, 15.9, 16.2, 16.3, 18; the lead's two additions to
R2-B).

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
  act             per scored scope, provisional: `wrong` (owner) from a change of that scope the owner confirmed when
                  (spec 18, which replaced the rule of timing alone):
                    (i)   it was confirmed after the act, its start (since_seq) lies at or before the act's horizon and
                          after the start of the last change of the scope the act knew (the earlier rule, kept);
                    (ii)  the relation the act held differs from the relation the beliefs hold just after the
                          confirmation (the act's is stored with its trace scope when the trace is written, `held`:
                          the MAP, 1 at 0.5, of the beliefs the act was decided on, held_bit; the confirmation's is
                          recomputed, _undone, from the readings recorded by then and the changes up to and including
                          it, read in the segment the act's horizon lies in, so a change of the same scope or of the
                          mechanism confirmed by then that starts after the horizon bounds those readings; a camera's
                          or a partner's relation in its current segment, the mechanism's as its p_inverted,
                          relation_of). A relation after the confirmation at 0.5 (an evenly split segment) decides
                          nothing: `relation_undecided`;
                    (iii) at least `wrong_min_readings` (learning/config.py, default WRONG_MIN_READINGS = 3) readings of
                          the scope lie from since_seq to the act's horizon (of the mechanism: its cameras' and
                          partners' readings, never a reference reading);
                    and for the mechanism also (18.2) the reference readings among the first SETTLE_WINDOW learning
                    readings after the act's horizon, by _by_reference's arithmetic, give P(the mechanism differs from
                    the bit the act held) of MORE than `mechanism_corroboration` (default MECHANISM_CORROBORATION =
                    0.5, so uninformative readings at 0.5 do not corroborate; with no reference reading there, no; at 0
                    this condition is off). At the defaults an owner's confirmation therefore never overrides an
                    `unrefuted` that reference readings settled: 18.2 reads the same readings that said `unrefuted`,
                    and they say the mechanism is as the act held it. Only with `mechanism_corroboration` 0 can it.
                  A confirmation that fails (ii), (iii) or 18.2 gives the act NO outcome; settle() counts each such
                  refusal under its word (REFUSALS) in its return value. A later confirmation of the same scope can
                  still make the act `wrong` when it meets them. While a confirmed change reaches back over a scope by
                  (i) and has not made it `wrong`, the window does not settle it `unrefuted`: it stays with no outcome
                  (counted nowhere), its trace stays open, and it never becomes final. Otherwise `unrefuted` (window)
                  once SETTLE_WINDOW further readings of the scope arrived. Within one settlement the order of the two
                  passes does not matter (the window asks the same question (i) asks). The one dependence on timing:
                  an `unrefuted` the window wrote before the owner confirmed anything stays `unrefuted` when the
                  confirmation is refused (no outcome may move back to none). An owner's confirmation that meets the
                  conditions turns an `unrefuted` into `wrong` (the one permitted move, spec 16.2) while it is not
                  final. The trace is closed once every scope has an outcome. The product has no epoch end (spec 16.2
                  makes the epoch's end the moment an outcome is final); its stand-in is `final_after_days`
                  (learning/config.py, default FINAL_AFTER_DAYS = 14; the harness may set it): an `unrefuted` outcome
                  becomes final (final_at) that many days after it was settled, and a confirmation the owner makes
                  later no longer turns it into `wrong` (the schema's trigger refuses it too).
                  Every judgement is stored on the scope (judged_change, judgement; record.judge_scope): the change
                  point and the word that refused it, or no word when it made the scope `wrong`. It is judged once,
                  normally in the owner's answer's own settlement, while every reading it needs is raw: an expired
                  reading is consolidated with its value but without the time it was recorded, so a judgement made
                  later than a reading that might lie after the confirmation expired is `evidence_expired` (no
                  outcome), and a stored one is never made again (expiry, consolidation and new readings cannot change
                  it). Two other routes lead to a late first judgement: an answer-time settlement that failed (the
                  failure is logged and the answer stands, _guarded), and learning switched off when the owner answered
                  and on again later. Either way the next settlement judges the change: `evidence_expired` when a
                  reading that might lie after the confirmation expired by then, else exactly as at the answer.
                  One word is not final: `awaiting_references`, a mechanism scope that met 18.1 (i to iii) and whose
                  reference readings do not corroborate yet. Its later settlements read 18.2 alone (the readings after
                  the act's horizon, whose values survive expiry), never 18.1 or the bound again, until it is `wrong`
                  (corroborated) or `not_corroborated` (SETTLE_WINDOW learning readings follow the horizon without).
                  A forget of the change point clears the judgement (schema trigger learning_change_forgotten).
                  What `wrong` still cannot tell: a mistaken confirmation of a mechanism change that the reference
                  readings happen to corroborate (or any mistaken confirmation of a camera or a partner whose readings
                  after the act read the other way) is taken as true; a change that truly began later than since_seq is
                  taken to have begun there once WRONG_MIN_READINGS readings lie between since_seq and the act's
                  horizon, so an act made before the real change can still be marked `wrong`. Outcomes the rule of
                  timing alone wrote in a database before spec 18 are left as they are.
  The change test of beliefs settles nothing.

A label from the scope's own later readings (spec 19.2; RECURSIVE R2-D), for discovery only: a third pass of settle()
labels each camera or partner act scope still without one once SETTLE_WINDOW learning readings of that scope lie after
the trace's horizon (the count the window pass reads, executive._new_events). It reads those readings' corrected values
(bit XOR action) in seq order, raw or consolidated: expiry keeps a reading's value (evidence_consolidated.value, NOT NULL,
0 or 1) and drops only its time, so a label never depends on when the readings expired, and a reading the consolidation
limit turned away leaves neither a value nor a count (the window does not count it either); a first copy of a sample
counts once, as beliefs counts it. later_reading_label: in each half (readings 1 to 6, 7 to 12) P(the relation differs
from the stored `held`) = logistic((d - a) ln((1 - e) / e)), d and a the readings that disagree and agree and e
beliefs.READING_ERROR; `suspect` when both halves reach LABEL_LINE (0.95: at e = 0.1, LABEL_DISAGREE = 4 of 6), else
`unsuspected` (record.label_scope; labelled_at the settlement's time). Written once, final at once. The label never
reads or writes an outcome, a judgement or finality, and nothing that reads an outcome reads it: it is not an outcome,
not a source and not a reward. The mechanism gets none. Each settlement looks only at scopes still unlabelled (a partial
index): one read per scope digest with an unlabelled scope finds the scopes whose window is full (_ready_below), and
their values are read once; a scope of a camera or partner that has not reached its window costs no reading of its
own.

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
The relation the act held for a scope is stored with its trace scope when the trace is written (`held`, held_bit: from
the beliefs the act was decided on, with the noise profiles then in force); nothing recomputes it. The relation after a
change the owner confirmed is recomputed (_undone) with the noise profiles in force at the recompute.

Everything a trace holds is numbers, ids, digests and the closed words of learning/record.py, through which every row
is written (a reference outcome too: record.settle_scope with source `reference`).
"""

from __future__ import annotations

import logging
import math

from ..instance import beliefs, executive, governance, store
from . import config, record
from . import rule as seam

log = logging.getLogger(__name__)

DAY = 86_400.0
SETTLE_WINDOW = 12          # registered (spec 15.1): further readings of a scope that close its window
REFERENCE_SETTLE = 0.9      # the probability from which reference readings alone settle an act's mechanism scope
# why a change the owner confirmed did not make an act's scope `wrong` (spec 18.3): counted in settle()'s return value
# and, once final, stored on the scope (schema.LEARNING_JUDGEMENTS)
REFUSALS = record.JUDGEMENTS
UNDECIDED = 1e-9            # a relation after a change this close to 0.5 is undecided (an evenly split segment)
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
                    "stratum": f"{ctx['region']}.{kind}", "probability": seam.held(assessed, name),
                    "held": held_bit(assessed, name)})
    return out


def relation_of(assessed, scope) -> float:
    """The probability that `scope`'s relation is 1 in an assessment (beliefs._assess's (result, inference, factors,
    known)): the mechanism's p_inverted, or a camera's or a partner's relation in its current segment (w XOR its own
    bit, which its corrected readings observe), 0.5 with no reading in that segment. On the side of 0.5 where
    beliefs.reading_probability is: that is this relation seen through the scope's reading error (below 0.5)."""
    result, inference, _, known = assessed
    if scope == "mechanism":
        return result["mechanism"]["p_inverted"]
    prefix, root = scope.split(":", 1)
    key = (beliefs._CHANNEL[prefix], root, len(known["confirmed"].get(scope, [])))
    if key not in inference["conditional"]:
        return 0.5
    return beliefs._relation_p(inference, inference["conditional"][key][0])


def held_bit(assessed, scope) -> int:
    """The relation an act held for `scope`, stored with its trace scope: its MAP, 1 at 0.5."""
    return 1 if relation_of(assessed, scope) >= 0.5 else 0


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


def _relation_p(conn, epoch, scope) -> float:
    """relation_of the beliefs on `conn`."""
    return relation_of(beliefs._assess(conn, epoch, detect=False, legacy=False), scope)


def _held(db, trace_id, scope_digest) -> int:
    """The relation the act held for a scope, stored with the trace when it was written (held_bit)."""
    return db.execute("SELECT held FROM learning_trace_scopes WHERE trace_id=? AND scope_digest=?",
                      (trace_id, scope_digest)).fetchone()[0]


def _after_bound(db, epoch, change, horizon) -> int | None:
    """The last seq the relation after `change`'s confirmation is read through, for an act with `horizon`, or None when
    the readings that would tell it are no longer raw (evidence_expired).

    The readings recorded by the confirmation: a raw one by its recorded_at, a consolidated one when it was
    consolidated by then (consolidated_at is when a reading expired, which is after it was recorded), never fewer than
    the act's horizon. A reading consolidated or removed after the confirmation, with a seq between that bound and the
    first raw reading recorded after the confirmation, may have come before or after it: then None. The bound stops
    before the start of a change of the same scope or of the mechanism confirmed by then that starts after the act's
    horizon (a later segment, which the act never stood in)."""
    cid, scope, _, created = change
    before = [db.execute("SELECT max(seq) FROM evidence WHERE epoch=? AND recorded_at<=?", (epoch, created)
                         ).fetchone()[0]]
    consolidated = beliefs._has_table(db, "evidence_consolidated")
    if consolidated:
        before.append(db.execute("SELECT max(seq) FROM evidence_consolidated WHERE epoch=? AND consolidated_at<=?",
                                 (epoch, created)).fetchone()[0])
    end = max([horizon, *(s for s in before if s is not None)])
    first = db.execute("SELECT min(seq) FROM evidence WHERE epoch=? AND recorded_at>?", (epoch, created)).fetchone()[0]
    upper, params = ("", ()) if first is None else (" AND seq<?", (first,))
    unknown = db.execute(f"SELECT 1 FROM tombstones WHERE epoch=? AND seq>? AND deleted_at>?{upper} LIMIT 1",
                         (epoch, end, created, *params)).fetchone()
    if consolidated and unknown is None:
        unknown = db.execute(f"SELECT 1 FROM evidence_consolidated WHERE epoch=? AND seq>? AND consolidated_at>?{upper} "
                             f"LIMIT 1", (epoch, end, created, *params)).fetchone()
    if unknown is not None:
        return None
    later = db.execute("SELECT min(since_seq) FROM changepoints WHERE epoch=? AND confirmed=1 AND since_seq>? AND "
                       "scope IN (?, 'mechanism') AND (created_at<? OR (created_at=? AND id<=?))",
                       (epoch, horizon, scope, created, created, cid)).fetchone()[0]
    return end if later is None else min(end, later - 1)


def _after_change(db, epoch, change, through) -> float:
    """The probability the beliefs hold for the relation of `change`'s scope (a row of _confirmed) being 1 just after
    the owner confirmed it (_relation_p): the readings through #`through` (_after_bound) and the change points up to and
    including it that start by then (_undone)."""
    cid, scope, _, created = change
    statements = _deleting(db, "epoch=? AND seq>?", (epoch, through))
    statements.append(("DELETE FROM changepoints WHERE epoch=? AND (created_at>? OR (created_at=? AND id>?) OR "
                       "since_seq>?)", (epoch, created, created, cid, through)))
    return _undone(db, statements, lambda conn: _relation_p(conn, epoch, scope))


def _readings_between(db, epoch, scope, first, last) -> int:
    """Learning readings of `scope` with seq from `first` to `last`, raw or consolidated; of the mechanism, the
    readings of its cameras and partners (reference readings are left out: spec 18.2)."""
    if scope != "mechanism":
        return executive._new_events(db, epoch, scope, first - 1) - executive._new_events(db, epoch, scope, last)
    n = beliefs.learning_since(db, epoch, first - 1) - beliefs.learning_since(db, epoch, last)
    sql = "SELECT DISTINCT root FROM {t} WHERE epoch=? AND channel='reference'"
    tables = ["evidence"] + (["evidence_consolidated"] if beliefs._has_table(db, "evidence_consolidated") else [])
    for root in sorted({r for t in tables for (r,) in db.execute(sql.format(t=t), (epoch,))}):
        n -= beliefs.learning_since(db, epoch, first - 1, "reference", root) \
            - beliefs.learning_since(db, epoch, last, "reference", root)
    return n


def _confirmed(db, epoch) -> list:
    """[(id, scope, since_seq, created_at)] of the epoch's changes of the mechanism, a camera or a partner that the
    owner confirmed, in the order they were recorded."""
    if not beliefs._has_changepoints(db):
        return []
    return [row for row in db.execute("SELECT id, scope, since_seq, created_at FROM changepoints WHERE epoch=? AND "
                                      "confirmed=1 ORDER BY id", (epoch,)).fetchall()
            if row[1] == "mechanism" or row[1].startswith(("camera:", "partner:"))]


def _reaches(confirmed, change, horizon, issued_at) -> bool:
    """Spec 18.1 (i): `change` was confirmed after the act, its start lies at or before the act's horizon, and after
    the last start of a change of that scope the act knew (one confirmed by the act's time)."""
    _, scope, since, created = change
    if not (issued_at < created and since <= horizon):
        return False
    known = [s for _, sc, s, c in confirmed if sc == scope and c <= issued_at]
    return not known or since > max(known)


def _corroborated(db, epoch, horizon, held, more_than) -> bool:
    """Spec 18.2: P(the mechanism bit differs from `held`) from the reference readings among the first SETTLE_WINDOW
    learning readings after the act's horizon, the arithmetic of _by_reference, is MORE than `more_than` (so
    uninformative readings, at 0.5, never corroborate); with no reference reading among them, no. `more_than` 0
    turns the condition off."""
    if more_than <= 0:
        return True
    p_one, _ = reference_probability(_readings_after(db, epoch, horizon, SETTLE_WINDOW))
    if p_one is None:
        return False
    return (p_one if held == 0 else 1.0 - p_one) > more_than


def _references(db, epoch, horizon, held, cfg) -> str | None:
    """Spec 18.2 for a mechanism scope that met 18.1: None (it is `wrong`) when the reference readings corroborate the
    change, `not_corroborated` once SETTLE_WINDOW learning readings follow the act's horizon and they do not, else
    `awaiting_references`. Reads the readings after the horizon only (raw or consolidated: a value survives expiry)."""
    if _corroborated(db, epoch, horizon, held, cfg.mechanism_corroboration):
        return None
    return "not_corroborated" if beliefs.learning_since(db, epoch, horizon) >= SETTLE_WINDOW else \
        "awaiting_references"


def _judge(db, epoch, change, horizon, held, cfg, after) -> str | None:
    """Why `change`, which reaches back over an act (18.1 i), does not make the act's scope `wrong` (a word of
    REFUSALS), or None when it does. Cheapest first: the count of 18.1 iii (SQL), the bound, the relation after the
    change (`after`: one recompute per change and bound in a settlement), against the relation the act `held` (stored
    with its trace scope: no recompute), then for the mechanism the reference readings of 18.2."""
    _, scope, since, _ = change
    if _readings_between(db, epoch, scope, since, horizon) < cfg.wrong_min_readings:
        return "too_few_readings"
    through = _after_bound(db, epoch, change, horizon)
    if through is None:
        return "evidence_expired"
    p_after = after(change, through)
    if abs(p_after - 0.5) <= UNDECIDED:
        return "relation_undecided"
    if held == (1 if p_after > 0.5 else 0):
        return "held_new_relation"
    return _references(db, epoch, horizon, held, cfg) if scope == "mechanism" else None


def _owner_wrong(db, epoch, digest, final_after, cfg, confirmed, refused):
    """Every act scope a change the owner confirmed after the act reaches back over (18.1 i) and that meets 18.1 ii
    and iii (and 18.2 for the mechanism): wrong (source owner), at the confirmation's time; an `unrefuted` outcome
    only when the confirmation came before the outcome was final (its final_at, or `final_after` seconds after it was
    settled where final_at is not written yet). Each refusal adds one to `refused` under its word.

    Every judgement is stored on the scope (record.judge_scope: the change point and the word, or no word when it made
    the scope `wrong`). Every word but `awaiting_references` is final: every change of the scope up to the stored one
    is never judged again, so later expiry, consolidation or new readings cannot change it and nothing is recomputed.
    A scope `awaiting_references` met 18.1 against its stored change: at each settlement only 18.2 is read again,
    never 18.1 or the bound, until it is `wrong` or `not_corroborated`; while it waits, the scope's later changes wait
    too (they are judged in the order they were recorded)."""
    relations = {}

    def after(change, through):
        if (change[0], through) not in relations:
            relations[(change[0], through)] = _after_change(db, epoch, change, through)
        return relations[(change[0], through)]

    for change in confirmed:
        cid, scope, since_seq, created = change
        scope_digest = digest(epoch, scope)
        rows = db.execute(
            "SELECT s.trace_id, s.settled_at, s.held, s.judged_change, s.judgement, t.issued_at, t.horizon "
            "FROM learning_trace_scopes s JOIN learning_traces t ON t.id = s.trace_id WHERE t.epoch_digest=? "
            "AND t.action='act' AND s.scope_digest=? AND (s.outcome IS NULL OR (s.outcome='unrefuted' "
            "AND coalesce(s.final_at, s.settled_at + ?)>=?)) AND t.issued_at<? AND t.horizon>=? "
            "AND (s.judged_change IS NULL OR (s.judged_change<? AND s.judgement IS NOT 'awaiting_references') "
            "OR (s.judged_change=? AND s.judgement='awaiting_references')) ORDER BY t.issued_at, t.id",
            (digest(epoch), scope_digest, final_after, created, created, since_seq, cid, cid))
        for trace_id, settled_at, held, judged_change, judgement, issued_at, horizon in rows.fetchall():
            if judged_change == cid:            # awaiting_references: 18.2 alone
                word = _references(db, epoch, horizon, held, cfg)
            elif not _reaches(confirmed, change, horizon, issued_at):
                continue                        # the act already held a change at or after this one
            else:
                word = _judge(db, epoch, change, horizon, held, cfg, after)
            if word is None:
                record.settle_scope(db, trace_id, scope_digest, outcome="wrong",
                                    at=max(float(created), settled_at or 0.0))
                record.judge_scope(db, trace_id, scope_digest, cid, None)
                continue
            refused[word] += 1
            if (judged_change, judgement) != (cid, word):
                record.judge_scope(db, trace_id, scope_digest, cid, word)


LABEL_LINE = 0.95
LABEL_HALF = SETTLE_WINDOW // 2


def _differs(disagree, agree) -> float:
    """P(the relation differs from the one held) from readings that disagree and agree with it, each wrong with
    probability e = beliefs.READING_ERROR and a uniform prior: logistic((d - a) ln((1 - e) / e))."""
    e = beliefs.READING_ERROR
    return 1.0 / (1.0 + math.exp(-(disagree - agree) * math.log((1.0 - e) / e)))


# the fewest of a half's readings that must disagree for it to reach LABEL_LINE (4 of 6 at e = 0.1); derived, not set
LABEL_DISAGREE = next((d for d in range(LABEL_HALF + 1) if _differs(d, LABEL_HALF - d) >= LABEL_LINE), None)


def later_reading_label(held, values) -> str:
    """The label of an act scope from its own SETTLE_WINDOW later readings (spec 19.2), pure: `held` the relation the
    act held (0 or 1), `values` the corrected readings (0 or 1) in seq order. `suspect` when in each half (readings 1
    to 6 and 7 to 12) P(the relation differs from `held`) reaches LABEL_LINE, else `unsuspected`.

    The accepted bias: the readings are the scope's next ones whatever segment they fall in, so a change of the camera
    or partner after the act (its relation turned) reads as readings against what the act held, and an act that was
    right at its instant can be labelled `suspect`. Requiring both halves reduces it (a turn after the window's first
    readings leaves the first half agreeing); the contrast between cells (estimate.evidence_triggered) and the measured null of spec 19.8
    bound it. A label is for discovery only, never an outcome."""
    values = list(values)
    if held not in (0, 1) or isinstance(held, bool) or len(values) != SETTLE_WINDOW \
            or any(isinstance(v, bool) or v not in (0, 1) for v in values):
        raise ValueError(f"a label reads the bit held and {SETTLE_WINDOW} readings of 0 or 1")
    for half in (values[:LABEL_HALF], values[LABEL_HALF:]):
        disagree = sum(1 for v in half if v != held)
        if _differs(disagree, len(half) - disagree) < LABEL_LINE:
            return "unsuspected"
    return "suspect"


def _later_values(db, epoch, scope, after, preceded) -> list:
    """The corrected values of the first SETTLE_WINDOW learning readings of camera or partner `scope` after #`after`,
    in seq order, raw or consolidated, the readings beliefs.learning_since counts (`preceded`: beliefs._preceded's
    consolidated readings whose sample has an earlier copy in the journal, which do not count)."""
    prefix, root = scope.split(":", 1)
    channel = beliefs._CHANNEL[prefix]
    rows = db.execute(f"SELECT seq, bit != action FROM evidence WHERE epoch=? AND seq>? AND channel=? AND root=? AND "
                      f"{beliefs.learning_sql(db)} ORDER BY seq LIMIT ?",
                      (epoch, after, channel, root, SETTLE_WINDOW)).fetchall()
    if beliefs.has_consolidated(db):
        rows += [row for row in db.execute(
            f"SELECT c.seq, c.value FROM evidence_consolidated c WHERE c.epoch=? AND c.channel=? AND c.root=? AND "
            f"c.seq>? AND {beliefs._EARLIEST} ORDER BY c.seq LIMIT ?",
            (epoch, channel, root, after, SETTLE_WINDOW + len(preceded))).fetchall() if row[0] not in preceded]
    return [int(value) for _, value in sorted(rows)[:SETTLE_WINDOW]]


def _ready_below(db, epoch, scope, preceded) -> int | None:
    """The seq of the SETTLE_WINDOW-th latest learning reading of camera or partner `scope`, of the readings
    beliefs.learning_since counts (raw or consolidated; `preceded` as in _later_values), or None with fewer. An act's
    scope has SETTLE_WINDOW such readings after its horizon exactly when its horizon lies below this seq (the
    readings after a horizon are the latest ones), so one read per scope digest finds every scope ready to label."""
    prefix, root = scope.split(":", 1)
    channel = beliefs._CHANNEL[prefix]
    seqs = [seq for (seq,) in db.execute(
        f"SELECT seq FROM evidence WHERE epoch=? AND channel=? AND root=? AND {beliefs.learning_sql(db)} "
        "ORDER BY seq DESC LIMIT ?", (epoch, channel, root, SETTLE_WINDOW))]
    if beliefs.has_consolidated(db):
        seqs += [seq for (seq,) in db.execute(
            f"SELECT c.seq FROM evidence_consolidated c WHERE c.epoch=? AND c.channel=? AND c.root=? AND "
            f"{beliefs._EARLIEST} ORDER BY c.seq DESC LIMIT ?", (epoch, channel, root, SETTLE_WINDOW + len(preceded)))
            if seq not in preceded]
    seqs.sort(reverse=True)
    return seqs[SETTLE_WINDOW - 1] if len(seqs) >= SETTLE_WINDOW else None


def _label(db, epoch, digest, now) -> dict:
    """The third pass (module doc): label every camera or partner act scope of the epoch still unlabelled whose
    SETTLE_WINDOW readings arrived; returns {label: how many were written now}. Its cost is bounded by the scope
    digests with an unlabelled scope (one read each, _ready_below) and the scopes it labels (one read of values
    each): a scope whose camera or partner has not reached its window costs no reading of its own, however many
    passes run."""
    written = dict.fromkeys(record.LABELS, 0)
    unlabelled = [d for (d,) in db.execute(
        "SELECT DISTINCT s.scope_digest FROM learning_trace_scopes s JOIN learning_traces t ON t.id = s.trace_id "
        "WHERE s.label IS NULL AND s.scope_kind != 'mechanism' AND t.epoch_digest=? AND t.action='act' "
        "ORDER BY s.scope_digest", (digest(epoch),))]
    if not unlabelled:
        return written
    names, preceded = _names(db, epoch, digest), set(beliefs._preceded(db, epoch))
    for scope_digest in unlabelled:
        name = names.get(scope_digest)
        below = None if name is None else _ready_below(db, epoch, name, preceded)
        if below is None:
            continue
        for trace_id, held, horizon in db.execute(
                "SELECT s.trace_id, s.held, t.horizon FROM learning_trace_scopes s JOIN learning_traces t ON "
                "t.id = s.trace_id WHERE s.scope_digest=? AND s.label IS NULL AND t.epoch_digest=? AND "
                "t.action='act' AND t.horizon<? ORDER BY t.issued_at, t.id", (scope_digest, digest(epoch), below)
        ).fetchall():
            values = _later_values(db, epoch, name, horizon, preceded)
            if len(values) < SETTLE_WINDOW:
                continue
            label = later_reading_label(held, values)
            record.label_scope(db, trace_id, scope_digest, label, now)
            written[label] += 1
    return written


def settle(db, epoch, now, *, at_decision) -> dict:
    """Settle what the records allow now (module doc); idempotent. `at_decision`: called at a recorded decision (a
    reference request's informativeness is measured only there, at the decision after the reading). Returns
    {"by_reference": [{"trace", "scope_digest", "outcome", "references"}] of the outcomes written from reference
    readings now, each with the number of reference readings it rested on, "refused": {word: count} for every word of
    REFUSALS: the act scopes a confirmed change reached back over and this settlement judged and did not make `wrong`,
    one count per (act scope, change) judged now, under the first condition that failed; a judgement stored by an
    earlier settlement is not judged or counted again, "labelled": {label: count} of the labels written now (spec
    19.2)}."""
    digest = seam.digester(db)
    cfg = config.load(db).config
    by_reference, final_after = cfg.settle_sources == "owner+reference", cfg.final_after_days * DAY
    confirmed, refused = _confirmed(db, epoch), dict.fromkeys(REFUSALS, 0)
    _owner_wrong(db, epoch, digest, final_after, cfg, confirmed, refused)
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
                done = _by_reference(db, epoch, tid, scope_digest, horizon, now)
                if done is not None:
                    by_readings.append({"trace": tid, "scope_digest": scope_digest, "outcome": done[0],
                                        "references": done[1]})
                    continue
            if any(change[1] == name and _reaches(confirmed, change, horizon, issued_at) for change in confirmed):
                continue                    # a confirmed change reaches back over it and did not settle it (18.1)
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
    return {"by_reference": by_readings, "refused": refused, "labelled": _label(db, epoch, digest, now)}


def _by_reference(db, epoch, trace_id, scope_digest, horizon, now):
    """Settle an act's mechanism scope from reference readings alone when they reach REFERENCE_SETTLE either way:
    (the outcome written, the number of reference readings it rested on), or None."""
    readings = _readings_after(db, epoch, horizon, SETTLE_WINDOW)
    p_one, roots = reference_probability(readings)
    if p_one is None or not (p_one >= REFERENCE_SETTLE or p_one <= 1 - REFERENCE_SETTLE):
        return None
    bit = _held(db, trace_id, scope_digest)
    p_wrong = p_one if bit == 0 else 1.0 - p_one
    outcome = "wrong" if p_wrong >= REFERENCE_SETTLE else "unrefuted" if p_wrong <= 1 - REFERENCE_SETTLE else None
    if outcome is None:
        return None
    record.settle_scope(db, trace_id, scope_digest, outcome=outcome, at=now, source="reference")
    return outcome, sum(1 for r in readings if r[1] == "reference")


__all__ = ["LABEL_DISAGREE", "LABEL_LINE", "REFERENCE_SETTLE", "REFUSALS", "SETTLE_WINDOW", "after_answer",
           "after_decision", "emit", "held_bit", "informative", "later_reading_label", "reference_probability",
           "relation_of", "served_by", "settle"]
