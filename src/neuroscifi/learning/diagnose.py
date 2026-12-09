"""Where the change response is confidently wrong, and why: the gap rule and the cause (spec RECURSIVE 6, 15.1, 16.2).

The gap rule (open_or_update). A gap opens on `wrong` act scopes only (learning/estimate.py's triggered: at least k
in a stratum with the lower end of the error share's interval above the tolerance, or RUN in a row on one scope). The
system's own checks settle nothing, so nothing they produce can open one. One gap per (capability, stratum, cause): a
repeat adds to the gap already there the references (learning_refs) to the traces, decisions and change points that
support it, and a `closed` gap opens again. A gap is opened, moved and referenced only through learning/record.py, each
move a compare-and-set, all in one write transaction (the caller's, when one is open); the rule is idempotent: what
every supporting trace of a gap's stratum is already referenced for is left as it is. It writes only with learning at
`propose`; at `off` or `observe` it returns at once and writes nothing.

The cause (diagnose), from observables only, by spec 6's fixed order: the first cause whose test holds is the cause.
Each test looks at each wrong outcome that supports the gap (an act's scope) and counts those where it holds; "most"
is more than MOST (one half) of them. The tests, in their order:

  tool_failure           the act came after a reference request of the same epoch (a test_reference trace issued
                         within the question lifetime before it) and no reference reading served any such request by
                         the act's horizon; in most of the wrong outcomes. (An unreadable reference reading leaves no
                         record in the product: "arrived unreadable" cannot be observed.)
  unreliable_evaluation  the owner's answers contradict the outcome: after the act the owner rejected a change of that
                         scope with the same start as a change they confirmed (two answers about one change disagree),
                         or, for an outcome settled by reference readings, rejected a change of that scope starting at
                         or before the act's horizon; in more than UNRELIABLE_RATE of the wrong outcomes (the
                         registered rate is not in the parts this lane may read; UNRELIABLE_RATE stands for it).
  environment_change     a change the owner confirmed preceded the act by fewer than beliefs.MIN_AFTER_CHANGE readings
                         of the scope (no change test could have seen it: the system was right to be wrong), and the
                         errors stopped after relearning: the scope's acts issued after that confirmation are settled,
                         at least one, and none is wrong; in most of the wrong outcomes.
  retrieval_failure      the act did not continue an earlier setup (feature continues_setup 0) while one matched: the
                         epoch's readings up to the act's horizon rank an earlier epoch at a posterior of at least
                         beliefs.MATCH_POSTERIOR (beliefs.match_epochs on the readings to the horizon, read with the
                         later ones removed and put back); in most of the wrong outcomes.
  mistaken_belief        the act continued an earlier setup (continues_setup 1) in most of the wrong outcomes, and in a
                         larger share of them than of the stratum's unrefuted outcomes: the errors concentrate where a
                         linked earlier setup supplied the mapping.
  missing_information    what would have told right from wrong was at its uninformative value: no reading of the scope
                         from the confirmed change's start to the act's horizon, or no reference root, no change
                         hypothesis with a positive gain and no informative question (features reference_root 0,
                         gain_share at most 0, question_bits 0); in most of the wrong outcomes.
  poor_decision          information was available (not the above) and a different allowed action scores better when
                         the trace is re-decided with it: the act's expected utility under the costs in force, with
                         the probability held discounted by the change the trace's own features showed (P(change) =
                         logistic(gain_share x ln 19) when a hypothesis was tried, else 0), is below the cost of
                         another action allowed in its region (defer, a reference request, a question); in most of the
                         wrong outcomes. The owner's evidence is not replayed: only the trace's stored features,
                         allowed actions and probability held are used.
  undetermined           none of the above.

A cause of `tool_failure`, `unreliable_evaluation` or `undetermined` (NO_CHANGE) sets the gap's next step to "no
change": the gap moves to `no_change` with the next question `wait_for_outcomes`, and its figures as next values, in
FIGURES' order: how many wrong outcomes were examined, how many met each cause's test, the linked share of the
stratum's unrefuted outcomes, and what would reopen it (REOPEN: the share of wrong outcomes meeting this cause's test at
or below which a later diagnosis names another cause, which opens a gap of its own). learning_gaps has no column for
a cause's figures and record.open_gap takes none, so a gap whose cause leads to work keeps them only in what
open_or_update returns (the night step moves it on with its own next question).
"""

from __future__ import annotations

import math

from ..instance import beliefs, executive, store
from . import config, estimate, record, trace
from . import rule as seam

CAUSES = ("tool_failure", "unreliable_evaluation", "environment_change", "retrieval_failure", "mistaken_belief",
          "missing_information", "poor_decision")
UNDETERMINED = "undetermined"
NO_CHANGE = ("tool_failure", "unreliable_evaluation", UNDETERMINED)
MOST = 0.5
UNRELIABLE_RATE = 0.25
REOPEN = {"tool_failure": MOST, "unreliable_evaluation": UNRELIABLE_RATE, UNDETERMINED: MOST}
FIGURES = ("failing", *CAUSES, "linked_unrefuted_share", "reopen")
REASONS = {
    "tool_failure": ("the reference requested before most of these acts was never served by a reading: the tool "
                     "failed, so no change to the policy is proposed"),
    "unreliable_evaluation": ("your answers about these changes contradict each other or the outcome: the evaluation "
                              "is not reliable enough to learn from, so no change is proposed"),
    UNDETERMINED: "no cause could be told from the records, so no change is proposed",
}
REOPENS = {
    "tool_failure": "references are served again while wrong outcomes continue",
    "unreliable_evaluation": "your answers stop contradicting the outcomes while wrong outcomes continue",
    UNDETERMINED: "more wrong outcomes make one cause's test hold",
}
_COST_OF = {"defer": "defer", "test_reference": "reference", "ask": "question"}


def _epochs(db) -> dict:
    """{epoch digest: epoch name} of every epoch."""
    digest = seam.digester(db)
    return {digest(name): name for (name,) in db.execute("SELECT name FROM epochs")}


def _changes(db, epoch, scope, confirmed):
    if not beliefs._has_changepoints(db):
        return []
    return db.execute("SELECT id, since_seq, created_at FROM changepoints WHERE epoch=? AND scope=? AND confirmed=? "
                      "ORDER BY created_at, id", (epoch, scope, confirmed)).fetchall()


def _readings_between(db, epoch, scope, first, last) -> int:
    """Learning readings of `scope` with seq from `first` to `last`."""
    return executive._new_events(db, epoch, scope, first - 1) - executive._new_events(db, epoch, scope, last)


class _Case:
    """What the records say about one wrong outcome (an act's scope)."""

    def __init__(self, db, o, epoch, names, matches):
        self.o, self.epoch, self._matches = o, epoch, matches
        self.scope = names.get(o.scope) if epoch is not None else None
        self.x, self.allowed, self.action, _ = estimate.trace_features(db, o.trace)
        self.refs = [("trace", o.trace), ("decision", o.decision_id)]
        self.confirming = None
        self.contradicted = self.requested = self.unserved = False
        self.since_readings = None
        if self.scope is None:
            return
        confirmed = [c for c in _changes(db, epoch, self.scope, 1) if c[1] <= o.horizon and c[2] > o.issued_at]
        if confirmed:
            self.confirming = confirmed[0]
            self.refs.append(("changepoint", confirmed[0][0]))
            self.since_readings = _readings_between(db, epoch, self.scope, confirmed[0][1], o.horizon)
        starts = {c[1] for c in confirmed}
        for cid, since, created in _changes(db, epoch, self.scope, 0):
            if created > o.issued_at and (since in starts or (o.source == "reference" and since <= o.horizon)):
                self.contradicted = True
                self.refs.append(("changepoint", cid))
        requests = db.execute("SELECT id, horizon FROM learning_traces WHERE epoch_digest=? AND action='test_reference' "
                              "AND issued_at<=? AND issued_at>=? ORDER BY issued_at, id",
                              (o.epoch_digest, o.issued_at, o.issued_at - executive.QUESTION_TTL_SECONDS)).fetchall()
        if requests:
            self.requested = True
            served = [seam.first_reference_after(db, epoch, horizon) for _, horizon in requests]
            self.unserved = all(seq is None or seq > o.horizon for seq in served)
            if self.unserved:
                self.refs += [("trace", tid) for tid, _ in requests]

    def feature(self, name, default=0.0):
        return float(self.x.get(name, default))

    def linked(self) -> bool:
        return self.feature("continues_setup") >= 0.5

    def stopped(self, db) -> bool:
        """The scope's acts issued after the confirmation are settled, at least one, and none is wrong."""
        later = db.execute("SELECT s.outcome FROM learning_trace_scopes s JOIN learning_traces t ON t.id = s.trace_id "
                           "WHERE s.scope_digest=? AND t.action='act' AND t.issued_at>?",
                           (self.o.scope, self.confirming[2])).fetchall()
        return bool(later) and all(outcome == "unrefuted" for (outcome,) in later)

    def matched(self, db) -> bool:
        """An earlier setup matched the epoch's readings up to the act's horizon (beliefs.match_epochs' best)."""
        key = (self.epoch, self.o.horizon)
        if key not in self._matches:
            self._matches[key] = trace._undone(
                db, trace._deleting(db, "epoch=? AND seq>?", key),
                lambda conn: beliefs.match_epochs(conn, self.epoch)["best"]) is not None
        return self._matches[key]

    def uninformative(self) -> bool:
        if self.since_readings == 0:
            return True
        return self.feature("reference_root") < 0.5 and self.feature("gain_share") <= 0 \
            and self.feature("question_bits") <= 0

    def better_elsewhere(self, costs) -> bool:
        """Another allowed action's cost is above the act's expected utility re-decided with the trace's features."""
        gain = self.feature("gain_share", -1.0)
        change = 1.0 / (1.0 + math.exp(-gain * math.log(19))) if gain > -1.0 else 0.0
        p = self.o.probability
        q = p * (1.0 - change)
        penalty = costs["wrong_confident"] if p >= costs["confident_at"] else costs["wrong"]
        expected = q * costs["right_act"] + (1.0 - q) * penalty
        others = [costs[_COST_OF[a]] for a in self.allowed if a != "act" and a in _COST_OF]
        return bool(others) and max(others) > expected


def diagnose(db, failing, stratum=None) -> dict:
    """The cause of the wrong outcomes `failing` (estimate.Outcome rows of `wrong` act scopes; their stratum's
    unrefuted outcomes are read for mistaken_belief: `stratum`, or the first outcome's). Returns {"cause", "tests":
    {cause: bool}, "figures": {name: number} (FIGURES), "values": [numbers in FIGURES' order], "refs": [(kind, ref)]
    (the traces, decisions and change points the tests rested on), and for a NO_CHANGE cause "reason" and
    "reopens_when" in plain words}. Deterministic; writes nothing (a match is read inside a savepoint that is
    rolled back)."""
    failing = list(failing)
    if not failing:
        raise ValueError("a cause is diagnosed from at least one wrong outcome")
    stratum = stratum or failing[0].stratum
    epochs = _epochs(db)
    names, matches = {}, {}
    cases = []
    for o in failing:
        epoch = epochs.get(o.epoch_digest)
        if epoch is not None and epoch not in names:
            names[epoch] = trace._names(db, epoch, seam.digester(db))
        cases.append(_Case(db, o, epoch, names.get(epoch, {}), matches))
    costs = config.load(db).config.costs
    unrefuted = [o for o in estimate.outcomes(db, stratum) if o.outcome == "unrefuted"]
    linked_unrefuted = sum(1 for o in unrefuted if estimate.trace_features(db, o.trace)[0].get("continues_setup", 0)
                           >= 0.5) / len(unrefuted) if unrefuted else 0.0
    n = len(cases)
    counts = {
        "tool_failure": sum(1 for c in cases if c.unserved),
        "unreliable_evaluation": sum(1 for c in cases if c.contradicted),
        "environment_change": sum(1 for c in cases if c.confirming is not None
                                  and c.since_readings < beliefs.MIN_AFTER_CHANGE and c.stopped(db)),
        "retrieval_failure": sum(1 for c in cases if c.epoch is not None and not c.linked() and c.matched(db)),
        "mistaken_belief": sum(1 for c in cases if c.linked()),
        "missing_information": sum(1 for c in cases if c.uninformative()),
        "poor_decision": sum(1 for c in cases if not c.uninformative() and c.better_elsewhere(costs)),
    }
    tests = {cause: counts[cause] > MOST * n for cause in CAUSES}
    tests["unreliable_evaluation"] = counts["unreliable_evaluation"] > UNRELIABLE_RATE * n
    tests["mistaken_belief"] = tests["mistaken_belief"] and counts["mistaken_belief"] / n > linked_unrefuted
    cause = next((c for c in CAUSES if tests[c]), UNDETERMINED)
    figures = {"failing": n, **counts, "linked_unrefuted_share": linked_unrefuted, "reopen": REOPEN.get(cause, 0.0)}
    refs = list(dict.fromkeys(ref for c in cases for ref in c.refs))
    out = {"cause": cause, "tests": tests, "figures": figures, "values": [figures[k] for k in FIGURES],
           "refs": refs}
    if cause in NO_CHANGE:
        out |= {"reason": REASONS[cause], "reopens_when": REOPENS[cause]}
    return out


def _referenced(db, stratum) -> set:
    """The traces referenced by a gap of `stratum` that is not invalidated."""
    return {r[0] for r in db.execute("SELECT r.ref FROM learning_refs r JOIN learning_gaps g ON g.id = r.gap_id "
                                     "WHERE g.stratum=? AND g.status!='invalidated' AND r.kind='trace'", (stratum,))}


def open_or_update(db, now) -> list:
    """Apply the gap rule now (module doc): returns [{"gap", "stratum", "cause", "opened", "refs_added", "status",
    "figures"}] of every gap it opened or added to; [] and nothing written unless learning is at `propose`."""
    if config.load(db).config.mode != "propose":
        return []
    done = []
    with record._tx(db):
        k, tolerance = estimate.gap_rule(db)
        for stratum, scope, support in estimate.triggered(db, k, tolerance):
            if {o.trace for o in support} <= _referenced(db, stratum):
                continue
            found = diagnose(db, support, stratum)
            cause = found["cause"]
            row = db.execute("SELECT id, status FROM learning_gaps WHERE capability=? AND stratum=? AND cause=? AND "
                             "status!='invalidated' AND reduced=0 ORDER BY opened_at, id LIMIT 1",
                             (record.CAPABILITY, stratum, cause)).fetchone()
            if row is None:
                settled = estimate.outcomes(db, stratum)
                boundary = {"state_version": store.state_version(db), "horizon": max(o.horizon for o in support),
                            "settled": len(settled), "wrong": sum(1 for o in settled if o.outcome == "wrong")}
                gid = record.open_gap(db, stratum=stratum, cause=cause, boundary=boundary, now=now, scope=scope,
                                      refs=found["refs"])
                status = "open"
                if cause in NO_CHANGE:
                    record.move_gap(db, gid, "open", "no_change", now, next_word="wait_for_outcomes",
                                    next_values=found["values"])
                    status = "no_change"
                done.append({"gap": gid, "stratum": stratum, "cause": cause, "opened": True,
                             "refs_added": len(found["refs"]), "status": status, "figures": found["figures"]})
                continue
            gid, status = row
            have = set(db.execute("SELECT kind, ref FROM learning_refs WHERE gap_id=?", (gid,)).fetchall())
            added = [(kind, ref) for kind, ref in found["refs"] if (kind, str(ref)) not in have]
            for kind, ref in added:
                record.add_ref(db, gid, kind, ref)
            if status == "closed":
                record.move_gap(db, gid, "closed", "open", now)
                status = "open"
            done.append({"gap": gid, "stratum": stratum, "cause": cause, "opened": False, "refs_added": len(added),
                         "status": status, "figures": found["figures"]})
    return done


__all__ = ["CAUSES", "FIGURES", "MOST", "NO_CHANGE", "UNDETERMINED", "UNRELIABLE_RATE", "diagnose", "open_or_update"]
