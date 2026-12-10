"""Where the change response is confidently wrong, and why: the gap rule and the cause (spec RECURSIVE 6, 15.1, 16.2).

The gap rule (open_or_update). A gap opens on `wrong` act scopes only (learning/estimate.py's triggered: at least k
in a stratum with the lower end of the error share's interval above the tolerance, or RUN in a row on one scope; k and
the tolerance are learning settings), or by spec 19.4 (the second branch, below). The system's own checks settle
nothing, so nothing they produce can open one, or by 19.4.
One gap per (capability, stratum, cause). A repeat adds to the gap already there the references (learning_refs) to
the traces, decisions and change points that support it, and refreshes its figures while it is `open` or `no_change`
(a gap the night step has moved on keeps the next values the night step wrote). A `closed` gap, or one reduced to its
summary row by record.prune, stands for the outcomes settled up to its last update: it is taken up again only when
the rule holds on outcomes settled after that moment alone (estimate.holds), so one new wrong outcome on top of old
ones never reopens it, and a gap whose references were pruned never makes the same old outcomes open a second gap. A
closed gap then opens again (to `no_change` again for a cause that proposes no change); a reduced one cannot move, and
a new gap opens beside it. A gap is opened, moved and referenced only through learning/record.py, each move a
compare-and-set, all in one write transaction (the caller's, when one is open). The rule is idempotent. It writes only
with learning at `propose`; at `off` or `observe` it returns at once and writes nothing.

The cause (diagnose), from observables only, by spec 6's fixed order: the first cause whose test holds is the cause.
Each test looks at each wrong outcome that supports the gap (an act's scope) and counts those where it holds; "most"
is more than MOST (one half) of them. The tests, in their order:

  tool_failure           the act came after a reference request of the same epoch (a test_reference trace issued
                         within the question lifetime before it), and every such request's own trace is settled
                         `unanswered` (it closed with no reading); in most of the wrong outcomes. A request whose
                         reading arrived, even after the act, is no failure of the tool. (An unreadable reference
                         reading leaves no record in the product: "arrived unreadable" cannot be observed.)
  unreliable_evaluation  the owner's answers contradict each other: the owner rejected a change of that scope (a
                         rejection's since_seq is the evidence horizon when they answered, executive._record_answer)
                         at or after the start of a change of it they confirmed later, the rejection made before that
                         confirmation; or, for an outcome settled by reference readings, the owner rejected a change of
                         that scope after the act having seen the evidence through the act's horizon (since_seq at or
                         after it); in more than UNRELIABLE_RATE of the wrong outcomes (the registered rate is not in
                         the parts this lane may read; UNRELIABLE_RATE, a named constant, stands for it).
  environment_change     a change the owner confirmed preceded the act by fewer than beliefs.MIN_AFTER_CHANGE readings
                         of the scope (no change test could have seen it: the system was right to be wrong), and the
                         errors stopped after relearning: the scope's acts issued after that confirmation are settled,
                         at least one, and none is wrong; in most of the wrong outcomes. (Since spec 18 the change that
                         makes an owner's `wrong` has at least `wrong_min_readings` readings of the scope before the
                         act's horizon, 3 by default and so as many as MIN_AFTER_CHANGE. This test, like
                         missing_information's first part, reads the change that made the outcome (_making: the change
                         the scope was judged against, else the one confirmed when it was settled, else the first
                         confirmed after the act); at the defaults only an outcome settled by reference readings or
                         written before spec 18 can meet it. For the mechanism its count includes reference readings,
                         which spec 18 leaves out.)
  retrieval_failure      the act did not continue an earlier setup (feature continues_setup 0) while one matched, on
                         what was known at the act: inside a savepoint, every epoch's readings after the act's horizon
                         and every change point confirmed after the act are removed, beliefs.match_epochs is read, and
                         everything is rolled back (also when the read raises); an earlier epoch at a posterior of at
                         least beliefs.MATCH_POSTERIOR is a match; in most of the wrong outcomes.
  mistaken_belief        the act continued an earlier setup (continues_setup 1) in most of the wrong outcomes, and in a
                         larger share of them than of the stratum's unrefuted outcomes: the errors concentrate where a
                         linked earlier setup supplied the mapping.
  missing_information    what would have told right from wrong was at its uninformative value: no reading of the scope
                         from the confirmed change's start to the act's horizon, or no reference root, no change
                         hypothesis with a positive gain and no informative question (features reference_root 0,
                         gain_share at most 0, question_bits 0); in most of the wrong outcomes.
  poor_decision          information was available (not the above) and another allowed action scores better when the
                         trace is re-decided with what it recorded. Exactly compared: the act's expected utility under
                         the costs in force, q x right_act + (1 - q) x penalty, where penalty is wrong_confident when the
                         probability the trace recorded for the scope (p) is at least confident_at, else wrong, and
                         q = min(p, 1 - e) with e the trace's feature confident_errors (the stratum's share of
                         confident wrong outcomes among its settled ones when it decided: other outcomes than this
                         scope's readings, which p already holds, so nothing is counted twice); against the largest
                         cost of the other actions the trace allowed (defer, a reference request, a question). The
                         change test's gain is not used: it is a likelihood ratio with no prior in the trace. A trace
                         without that feature, or that allowed no other action, cannot support the comparison and
                         counts as not meeting it, so such outcomes end `undetermined`. In most of the wrong outcomes.
                         The owner's evidence is not replayed.
  undetermined           none of the above.

The figures that decided the cause are stored with the gap for every cause (record.open_gap, record.move_gap,
record.refresh_gap; record.GAP_FIGURES's keys as the gap's next values, in that order): how many wrong outcomes were
examined, how many met each cause's test, the linked share of the stratum's unrefuted outcomes, and what would reopen
it (REOPEN: for a cause that proposes no change, the share of wrong outcomes meeting its test at or below which a later
diagnosis names another cause, which opens a gap of its own; 0 for the others). The next question goes with them
(NEXT): a cause of `tool_failure`, `unreliable_evaluation` or `undetermined` (NO_CHANGE) sets the gap's next step to
"no change", the gap moving to `no_change` with `wait_for_outcomes`; any other cause leaves the gap `open` with the
experiment kind its cause points to, which the night step may replace with its own.

The second branch (spec 19.4 to 19.6; RECURSIVE R2-D), after the owner branch and only at `propose`: a label from a
scope's own later readings (learning/trace.py) is no outcome, so it never feeds the branch above. Each cell of a stratum
where estimate.evidence_triggered holds (counted in decisions, 19.12: at least `evidence_k` suspect decisions in the
cell, the lower end of Newcombe's interval of the cell's suspect share less the rest's above `evidence_margin`;
learning/config.py) opens or updates its
own gap, one per (capability, stratum, cause): the cell IS the cause (EVIDENCE_CAUSES: change_building, few_readings;
the order above is not run), its next question `search`, its references the cell's suspect traces and their decisions
(a forget of their camera or partner invalidates it, as for any gap), its figures the cell's and the rest's labelled
and suspect counts and the lower end (the owner branch's figures at 0). A closed or reduced one is taken up again only
when the rule holds on labels written after its moment (estimate.holds with the cause). What the owner reads of such a
gap is evidence_sentence(): it calls a suspect neither wrong nor an error.
"""

from __future__ import annotations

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
FIGURES = record.GAP_FIGURES
EVIDENCE_CAUSES = tuple(estimate.CELLS)       # spec 19.6: the cell is the cause; both allow a change
# the next question a cause points to (spec 6: each cause leads to a different experiment; NO_CHANGE: none)
NEXT = {"tool_failure": "wait_for_outcomes", "unreliable_evaluation": "wait_for_outcomes",
        UNDETERMINED: "wait_for_outcomes", "environment_change": "environment", "retrieval_failure": "replay",
        "mistaken_belief": "replay", "missing_information": "environment", "poor_decision": "search",
        "change_building": "search", "few_readings": "search"}
# spec 19.3: what the owner reads of an evidence gap; the cell in plain words
CELL_WORDS = {"change_building": "a change seemed to be building up",
              "few_readings": "few readings had come in since the last settled act"}
REASONS = {
    "tool_failure": ("the reference requested before most of these acts closed with no reading: the tool failed, so "
                     "no change to the policy is proposed"),
    "unreliable_evaluation": ("your answers about these changes contradict each other: the evaluation is not "
                              "reliable enough to learn from, so no change is proposed"),
    UNDETERMINED: "no cause could be told from the records, so no change is proposed",
}
REOPENS = {
    "tool_failure": "references are served again while wrong outcomes continue",
    "unreliable_evaluation": "your answers stop contradicting each other while wrong outcomes continue",
    UNDETERMINED: "more wrong outcomes make one cause's test hold",
}
_COST_OF = {"defer": "defer", "test_reference": "reference", "ask": "question"}
_ACTIVE = ("open", "no_change")      # the statuses whose figures a repeat refreshes


def evidence_sentence(cause) -> str | None:
    """The owner-facing sentence of an evidence gap (spec 19.3), None for any other cause."""
    if cause not in CELL_WORDS:
        return None
    return (f"Your readings after some acts did not fit what Neuro acted on, mostly when {CELL_WORDS[cause]}; Neuro "
            "will practise these situations.")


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


def _making(db, o, confirmed):
    """Of the changes `confirmed` after the act that reach back over it ((id, since_seq, created_at), in the order
    they were confirmed), the one that made the outcome `wrong`: the change its scope was judged against with no word
    of refusal (learning/trace.py stores it), else the one confirmed at the moment the outcome was settled, else the
    first."""
    row = db.execute("SELECT judged_change FROM learning_trace_scopes WHERE trace_id=? AND scope_digest=? AND "
                     "judgement IS NULL AND outcome='wrong' AND outcome_source='owner'", (o.trace, o.scope)).fetchone()
    by_id = {c[0]: c for c in confirmed}
    if row is not None and row[0] in by_id:
        return by_id[row[0]]
    return next((c for c in confirmed if o.source == "owner" and c[2] == o.settled_at), confirmed[0])


def known_at(db, horizon, issued_at, read):
    """read(db) on what was known at an act: every epoch's readings after `horizon` and every change point confirmed
    after `issued_at` removed inside a savepoint, rolled back afterwards, also when read raises (trace._undone)."""
    statements = trace._deleting(db, "seq>?", (horizon,))
    if beliefs._has_changepoints(db):
        statements.append(("DELETE FROM changepoints WHERE confirmed=1 AND created_at>?", (issued_at,)))
    return trace._undone(db, statements, read)


class _Case:
    """What the records say about one wrong outcome (an act's scope)."""

    def __init__(self, db, o, epoch, names, matches):
        self.o, self.epoch, self._matches = o, epoch, matches
        self.scope = names.get(o.scope) if epoch is not None else None
        self.x, self.allowed, self.action, _ = estimate.trace_features(db, o.trace)
        self.refs = [("trace", o.trace), ("decision", o.decision_id)]
        self.confirming = None
        self.contradicted = self.unserved = False
        self.since_readings = None
        requests = db.execute("SELECT id, outcome FROM learning_traces WHERE epoch_digest=? AND "
                              "action='test_reference' AND issued_at<=? AND issued_at>=? ORDER BY issued_at, id",
                              (o.epoch_digest, o.issued_at, o.issued_at - executive.QUESTION_TTL_SECONDS)).fetchall()
        if requests and all(outcome == "unanswered" for _, outcome in requests):
            self.unserved = True
            self.refs += [("trace", tid) for tid, _ in requests]
        if self.scope is None:
            return
        confirmed = [c for c in _changes(db, epoch, self.scope, 1) if c[1] <= o.horizon and c[2] > o.issued_at]
        if confirmed:
            self.confirming = _making(db, o, confirmed)
            self.refs.append(("changepoint", self.confirming[0]))
            self.since_readings = _readings_between(db, epoch, self.scope, self.confirming[1], o.horizon)
        for cid, seen_through, created in _changes(db, epoch, self.scope, 0):
            against = any(seen_through >= start and created < at for _, start, at in confirmed) or (
                o.source == "reference" and created > o.issued_at and seen_through >= o.horizon)
            if against:
                self.contradicted = True
                self.refs.append(("changepoint", cid))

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
        """An earlier setup matched the epoch's readings on what was known at the act (known_at)."""
        key = (self.epoch, self.o.horizon, self.o.issued_at)
        if key not in self._matches:
            self._matches[key] = known_at(db, self.o.horizon, self.o.issued_at,
                                          lambda conn: beliefs.match_epochs(conn, self.epoch)["best"]) is not None
        return self._matches[key]

    def uninformative(self) -> bool:
        if self.since_readings == 0:
            return True
        return self.feature("reference_root") < 0.5 and self.feature("gain_share") <= 0 \
            and self.feature("question_bits") <= 0

    def better_elsewhere(self, costs) -> bool:
        """The poor_decision comparison (module doc); False when the trace cannot support it."""
        others = [costs[_COST_OF[a]] for a in self.allowed if a != "act" and a in _COST_OF]
        if "confident_errors" not in self.x or not others:
            return False
        p = self.o.probability
        q = min(p, 1.0 - self.feature("confident_errors"))
        penalty = costs["wrong_confident"] if p >= costs["confident_at"] else costs["wrong"]
        return max(others) > q * costs["right_act"] + (1.0 - q) * penalty


def diagnose(db, failing, stratum=None) -> dict:
    """The cause of the wrong outcomes `failing` (estimate.Outcome rows of `wrong` act scopes; their stratum's
    unrefuted outcomes are read for mistaken_belief: `stratum`, or the first outcome's). Returns {"cause", "tests":
    {cause: bool}, "figures": {key: number} (FIGURES), "next_word" (NEXT), "refs": [(kind, ref)] (the traces,
    decisions and change points the tests rested on), and for a NO_CHANGE cause "reason" and "reopens_when" in plain
    words}. Deterministic; writes nothing (what was known at an act is read inside a savepoint rolled back)."""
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
    figures = dict.fromkeys(FIGURES, 0) | {"failing": n, **counts, "linked_unrefuted_share": linked_unrefuted,
                                           "reopen": REOPEN.get(cause, 0.0)}
    refs = list(dict.fromkeys(ref for c in cases for ref in c.refs))
    out = {"cause": cause, "tests": tests, "figures": figures, "next_word": NEXT[cause], "refs": refs}
    if cause in NO_CHANGE:
        out |= {"reason": REASONS[cause], "reopens_when": REOPENS[cause]}
    return out


def _referenced(db, stratum, cause=None) -> set:
    """The traces referenced by a gap of `stratum` (and `cause`, where given) that is not invalidated."""
    return {r[0] for r in db.execute("SELECT r.ref FROM learning_refs r JOIN learning_gaps g ON g.id = r.gap_id "
                                     "WHERE g.stratum=? AND g.status!='invalidated' AND r.kind='trace' AND "
                                     "(? IS NULL OR g.cause=?)", (stratum, cause, cause))}


def _open(db, stratum, scope, support, found, now) -> tuple:
    """A new gap for `found` (diagnose's result): (id, status)."""
    settled = estimate.outcomes(db, stratum)
    boundary = {"state_version": store.state_version(db), "horizon": max(o.horizon for o in support),
                "settled": len(settled), "wrong": sum(1 for o in settled if o.outcome == "wrong")}
    gid = record.open_gap(db, stratum=stratum, cause=found["cause"], boundary=boundary, now=now, scope=scope,
                          refs=found["refs"], next_word=found["next_word"], figures=found["figures"])
    if found["cause"] in NO_CHANGE:
        record.move_gap(db, gid, "open", "no_change", now, next_word=found["next_word"], figures=found["figures"])
        return gid, "no_change"
    return gid, "open"


def _evidence(cause, support, figures) -> dict:
    """What an evidence gap is opened or updated with (diagnose's shape): the cell as the cause, its figures, `search`,
    the suspect traces and their decisions."""
    refs = list(dict.fromkeys(ref for o in support for ref in (("trace", o.trace), ("decision", o.decision_id))))
    return {"cause": cause, "figures": dict.fromkeys(FIGURES, 0) | figures, "next_word": NEXT[cause], "refs": refs}


def _apply(db, stratum, scope, support, found, now, holds) -> dict | None:
    """Open, reopen or add to the gap of (stratum, found's cause); None when nothing is done (a closed or reduced gap
    the rule does not hold for again: holds(after) on what was settled or labelled since)."""
    cause = found["cause"]
    row = db.execute("SELECT id, status, reduced, updated_at, next_word FROM learning_gaps WHERE capability=? AND "
                     "stratum=? AND cause=? AND status!='invalidated' ORDER BY reduced, opened_at DESC, id "
                     "LIMIT 1", (record.CAPABILITY, stratum, cause)).fetchone()
    entry = {"stratum": stratum, "cause": cause, "opened": False, "reopened": False, "figures": found["figures"]}
    fresh = row is not None and (row[2] or row[1] == "closed")
    if fresh and not holds(row[3]):
        return None         # nothing settled since it was closed or reduced makes the rule hold again
    if row is None or row[2]:
        gid, status = _open(db, stratum, scope, support, found, now)
        return entry | {"gap": gid, "opened": True, "refs_added": len(found["refs"]), "status": status}
    gid, status = row[0], row[1]
    have = set(db.execute("SELECT kind, ref FROM learning_refs WHERE gap_id=?", (gid,)).fetchall())
    added = [(kind, ref) for kind, ref in found["refs"] if (kind, str(ref)) not in have]
    for kind, ref in added:
        record.add_ref(db, gid, kind, ref)
    if status == "closed":
        record.move_gap(db, gid, "closed", "open", now, next_word=found["next_word"], figures=found["figures"])
        status = "open"
        if cause in NO_CHANGE:
            record.move_gap(db, gid, "open", "no_change", now, next_word=found["next_word"], figures=found["figures"])
            status = "no_change"
        entry["reopened"] = True
    elif status in _ACTIVE and added and row[4] is not None:
        record.refresh_gap(db, gid, status, now, figures=found["figures"])
    return entry | {"gap": gid, "refs_added": len(added), "status": status}


def open_or_update(db, now) -> list:
    """Apply the gap rule now (module doc): the owner branch, then the evidence branch. Returns [{"gap", "stratum",
    "cause", "opened", "reopened", "refs_added", "status", "figures"}] of every gap it opened, reopened or added to;
    [] and nothing written unless learning is at `propose`."""
    cfg = config.load(db).config
    if cfg.mode != "propose":
        return []
    done = []
    with record._tx(db):
        k, tolerance = estimate.gap_rule(db)
        for stratum, scope, support in estimate.triggered(db, k, tolerance):
            if {o.trace for o in support} <= _referenced(db, stratum):
                continue
            digest = scope and scope["scope_digest"]
            entry = _apply(db, stratum, scope, support, diagnose(db, support, stratum), now,
                           lambda after: estimate.holds(db, stratum, digest, k, tolerance, after))
            if entry is not None:
                done.append(entry)
        rows = estimate.labelled(db) if cfg.evidence_k else []
        for stratum, cause, support, figures in estimate.evidence_triggered(rows, cfg.evidence_k,
                                                                            cfg.evidence_margin):
            if {o.trace for o in support} <= _referenced(db, stratum, cause):
                continue
            entry = _apply(db, stratum, None, support, _evidence(cause, support, figures), now,
                           lambda after: estimate.holds(db, stratum, None, cfg.evidence_k, cfg.evidence_margin,
                                                        after, cause=cause))
            if entry is not None:
                done.append(entry)
    return done


__all__ = ["CAUSES", "CELL_WORDS", "EVIDENCE_CAUSES", "FIGURES", "MOST", "NEXT", "NO_CHANGE", "UNDETERMINED",
           "UNRELIABLE_RATE", "diagnose", "evidence_sentence", "known_at", "open_or_update"]
