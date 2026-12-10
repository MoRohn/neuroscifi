"""Estimates of the change response, computed on read from the settled trace scopes (spec RECURSIVE 6, 15.1, 15.3,
15.11, 16.2). Nothing here is stored and nothing is written: every figure comes from the rows learning/trace.py settled,
as they stand now, the way mcs.competence computes its registry from the prediction ledger.

What an outcome is. An act is scored per scope (learning_trace_scopes): `wrong` when the owner confirmed a change the
act missed, by learning/trace.py's conditions of spec 18 (the act held the relation the change replaced, at least
`wrong_min_readings` readings of the change lay before the act's horizon, and for the mechanism reference readings
after the act corroborate it), or, when the owner chose it, reference readings said so; `unrefuted` when the scope's
window closed with no word against it. An act a confirmed change reached back over without meeting those conditions
has no outcome and counts nowhere here. There is no `right`: the product cannot know that. So the error share wrong / (wrong + unrefuted)
is a LOWER BOUND of the share of wrong acts (a policy that never asks is never refuted), and every share of wrong
outcomes returned here says so in its own record ("reads_as": "lower bound"). An `unrefuted` outcome is provisional
until its final_at; the two are counted apart ("provisional"). A row has one outcome, so an `unrefuted` the owner later
turned into `wrong` counts once, as wrong. A forgotten trace or scope is gone from the tables, so it counts nowhere.

The arithmetic is MCS's own, imported, never copied (spec 15.11): the 90 % Wilson interval of mcs.competence, and
mcs.ledger's Brier score with its decomposition over ten forecast bins, under MCS's rule that below its minimum count
of outcomes a Brier figure is "not enough outcomes". The forecast is the probability held for the mapping acted on,
and the event forecast is "not refuted" (1 for `unrefuted`, 0 for `wrong`): a Brier score of a lower bound, too.

estimate(db, now) gives, for each stratum (record.STRATA, every one, also with nothing settled) and for each
(stratum, scope) with settled outcomes: the counts of `wrong`, `unrefuted` and provisional outcomes; the error share
with its interval; the confident share (probability held at least features.CONFIDENT = 0.8) and the confident-error
share; the Brier score with its reliability bins; recency (the last settlement, the share settled in the last 30 days);
evidence quality (outcomes by source: owner, window, reference, and the share not settled by the window alone); and,
per stratum, the outcomes of its reference requests (informative, uninformative, unanswered). Below SPARSE (8) settled
outcomes a stratum's share also borrows from the pooled outcomes of the other strata, at most PSEUDO_MOST (8)
pseudo-outcomes, and is flagged "borrowed" (spec 6, sparse route). Each stratum carries "says": one plain sentence that
states how much can be said, and says so plainly when too few outcomes are settled to say anything, or too few wrong
outcomes for the gap rule.

The gap rule's figures (spec 15.1, 16.2; learning/diagnose.py opens the gaps): a stratum qualifies with at least k
`wrong` outcomes and the lower end of its error share's interval above the tolerance; a scope qualifies with RUN (3)
`wrong` outcomes in a row among its settled outcomes in the order of the acts. k and the tolerance are the learning settings' `gap_k` (default 3)
and `gap_tolerance` (default 0.10), read at each call (gap_rule): the pilot may set k (spec 16.2), and a harness sets
it the way the owner sets any learning setting (config.save). holds() asks the same of the outcomes settled after a
moment only (a closed gap reopens only on outcomes settled after it was closed).
With settle_sources `owner` a camera's or a partner's scope is refuted only by the owner's confirmation of a change,
which is rare: a stratum of those scopes may hold too few wrong outcomes for any k, and estimate says so.

Later readings (spec 19.2 to 19.6; RECURSIVE R2-D). A camera's or a partner's act scope is labelled `suspect` or
`unsuspected` from its own later readings (learning/trace.py). A label is not an outcome: nothing above reads it (the
error share, the confident shares, the Brier score and every other reader of an outcome are what they were), and each
stratum carries it apart as "later_readings", in DECISIONS (spec 19.12): how many of its decisions are labelled (at
least one of their scopes of that stratum is), how many suspect (any such scope is) and the suspect share with its
interval, read as LATER_READINGS_READ ("did not fit; not an error count"). The gap rule's second branch,
evidence_triggered(rows, k, margin), is pure and counts decisions too, because every scope of one decision lies in the
decision's cell and scope rows are not independent: for each stratum and each cell (CELLS, the decision's own feature
vector as the trace recorded it: change_building, gain_share above 0.5; few_readings, readings_since at most
log1p(6) / log1p(features.READINGS_CAP)), at least k suspect decisions in the cell and the lower end of Newcombe's
hybrid interval of P(suspect | cell) - P(suspect | the rest of the stratum), over decisions, from the two 90 % Wilson
intervals of mcs.competence, above the margin. A decision belongs to each stratum it has labelled scopes in and is
judged there by those scopes alone. An empty rest opens nothing. k = 0 turns the branch off.
holds() asks the same of the labels written after a moment only.

signature(db, stratum) is the gap signature of spec 15.3, from this individual's own records only: the observed noise
of the readings of the stratum's kind, the owner-confirmed change rate of that kind, the reference requests' observed
reliability, the costs in force and the stratum's counts.
"""

from __future__ import annotations

import bisect
import json
import math
from collections import namedtuple

from ..instance import beliefs
from ..mcs import competence, ledger
from . import config, features, record

DAY = 86_400.0
RUN = 3                 # wrong outcomes in a row on one scope that open a gap
SPARSE = 8              # below this many settled outcomes a stratum borrows from the others
PSEUDO_MOST = 8         # at most this many pseudo-outcomes are borrowed
RECENT_DAYS = 30
LOWER_BOUND = "lower bound"
LOWER_BOUND_WHY = ("an act is never known to be right, only wrong (a change the owner confirmed and the act missed) "
                   "or not refuted; a policy that never asks is never refuted, so wrong / (wrong + unrefuted) is a "
                   "lower bound of the share of wrong acts")
SOURCES = ("owner", "window", "reference")
REFERENCE_OUTCOMES = ("informative", "uninformative", "unanswered")
# The channel whose readings show a kind's noise: a camera's and a partner's own readings; for the mechanism, the
# reference readings (each the mechanism through its root's fixed polarity).
NOISE_CHANNEL = {"camera": "camera", "word": "word", "mechanism": "reference"}
_SCOPE_PREFIX = {"camera": "camera:", "word": "partner:"}

Outcome = namedtuple("Outcome", "trace scope kind root stratum probability outcome source settled_at final_at "
                                "issued_at horizon epoch_digest decision_id")
_Forecast = namedtuple("_Forecast", "family distribution outcome")     # what mcs.ledger.score reads of a record

LATER_READINGS_READ = "did not fit; not an error count"
# The cells of spec 19.6, each a test on a decision's recorded features ({name: value}); the small tolerance keeps a
# value computed as the same quotient on the boundary inside the cell.
FEW_READINGS = math.log1p(6) / math.log1p(features.READINGS_CAP)
_TOLERANCE = 1e-9
CELLS = {"change_building": lambda x: x.get("gain_share", -1.0) > 0.5,
         "few_readings": lambda x: x.get("readings_since", 1.0) <= FEW_READINGS + _TOLERANCE}
# Spec 20.2: the situation cell of a traced decision (cell()) and the individual's mix over its recent traces (mix())
CELL_CONFIDENT = 0.99           # the probability held from which a decision is a confident one in the cell
CELLS_N = 8                     # (mechanism identified, confident, change building): two values each
MIX_LAST = 2000                 # the most recent traces the mix is taken over
MIX_FEATURES = ("gain_share", "margin", "mechanism_distance", "readings_since")     # fidelity F4's features
NOISE_ROOT_MIN = 20             # readings of a root's stretches behind its own noise figure
NOISES_MOST = 16                # per-root noise figures a signature holds, at most
CHANGE_DAYS = 15                # world(): a decision this many days after a confirmed change is a change situation
                                # (practice.MAX_HORIZON: the longest episode in which a change can follow its onset)
REFERENCE_ROOTS_MIN = 2         # world(): reference roots judged, at least, behind reference_flip (module doc of world)
RATE_DAYS = 7.0                 # world(): rates are per day of at least this span (a shorter record is read as this long)
WARMUP_QUANTILES = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)   # world()'s days-since-a-change figures
_DAY = 86_400.0
_GAIN = features.NAMES.index("gain_share")
EVIDENCE_FIGURES = ("cell_labelled", "cell_suspect", "rest_labelled", "rest_suspect", "difference_low")
Labelled = namedtuple("Labelled", "trace scope kind root stratum label labelled_at features issued_at horizon "
                                  "epoch_digest decision_id")
_LABELLED = ("SELECT s.trace_id, s.scope_digest, s.scope_kind, s.root_digest, s.stratum, s.label, s.labelled_at, "
             "t.features, t.issued_at, t.horizon, t.epoch_digest, t.decision_id FROM learning_trace_scopes s JOIN "
             "learning_traces t ON t.id = s.trace_id WHERE s.label IS NOT NULL")

_OUTCOMES = ("SELECT s.trace_id, s.scope_digest, s.scope_kind, s.root_digest, s.stratum, s.probability, s.outcome, "
             "s.outcome_source, s.settled_at, s.final_at, t.issued_at, t.horizon, t.epoch_digest, t.decision_id "
             "FROM learning_trace_scopes s JOIN learning_traces t ON t.id = s.trace_id WHERE s.outcome IS NOT NULL")


def gap_rule(db) -> tuple:
    """(k, tolerance) in force: the learning settings' `gap_k` and `gap_tolerance` (k is at least 1)."""
    cfg = config.load(db).config
    return cfg.gap_k, cfg.gap_tolerance


def outcomes(db, stratum=None) -> list:
    """[Outcome] of every settled act scope (of one stratum), in the order of the acts (issued_at, trace id)."""
    where, params = (" AND s.stratum=?", (stratum,)) if stratum is not None else ("", ())
    rows = db.execute(_OUTCOMES + where + " ORDER BY t.issued_at, t.id, s.scope_digest", params).fetchall()
    return [Outcome(*r) for r in rows]


def labelled(db, stratum=None) -> list:
    """[Labelled] of every labelled act scope (of one stratum), in the order of the acts; `features` the decision's
    recorded features as {name: value}."""
    where, params = (" AND s.stratum=?", (stratum,)) if stratum is not None else ("", ())
    rows = db.execute(_LABELLED + where + " ORDER BY t.issued_at, t.id, s.scope_digest", params).fetchall()
    return [Labelled(*r[:7], dict(zip(features.NAMES, json.loads(r[7]))), *r[8:]) for r in rows]


def _later_readings(rows) -> dict:
    """A stratum's labelled DECISIONS (spec 19.12; decisions()): labelled, suspect and the suspect share (not an error
    count)."""
    own = decisions(rows)
    n = len(own)
    suspect = sum(1 for scopes in own.values() if _suspect(scopes))
    out = {"unit": "decisions", "labelled": n, "suspect": suspect, "reads_as": LATER_READINGS_READ}
    return out | {"share": _share(suspect, n) | {"reads_as": LATER_READINGS_READ}} if n else out


def newcombe_low(k1, n1, k2, n2) -> float:
    """The lower end of Newcombe's hybrid interval of p1 - p2 from the two 90 % Wilson intervals (mcs.competence):
    (p1 - p2) - sqrt((p1 - l1)^2 + (u2 - p2)^2)."""
    first, second = _share(k1, n1), _share(k2, n2)
    p1, p2 = first["value"], second["value"]
    return (p1 - p2) - math.sqrt((p1 - first["interval"][0]) ** 2 + (second["interval"][1] - p2) ** 2)


def decisions(rows) -> dict:
    """Spec 19.12: the decisions of labelled scope rows of ONE stratum, {trace: [Labelled] its labelled scopes of that
    stratum}, in the order of the acts. A decision is labelled when at least one of its scopes is, and suspect when any
    of them is suspect; its cell is its own (every scope of a decision carries the decision's features)."""
    out = {}
    for o in rows:
        out.setdefault(o.trace, []).append(o)
    return out


def _suspect(scopes) -> bool:
    return any(o.label == "suspect" for o in scopes)


def evidence_triggered(rows, k, margin) -> list:
    """The gap rule's second branch (spec 19.4, counted in DECISIONS by 19.12), pure: [(stratum, cause, [Labelled]
    the suspect scopes of the cell's suspect decisions, figures {EVIDENCE_FIGURES}, counts of decisions)] for every
    stratum (record.STRATA's order) and cell (CELLS' order) with at least k suspect decisions in the cell, a rest of
    the stratum with a labelled decision, and the lower end of Newcombe's interval of the two suspect shares of
    decisions above `margin`. A decision enters each stratum it has labelled scopes in, judged there by its scopes of
    that stratum alone (a camera scope and a word scope of one act fall in d.camera and d.word). [] when k is 0."""
    if not k:
        return []
    rows = list(rows)
    out = []
    for stratum in record.STRATA:
        own = decisions(o for o in rows if o.stratum == stratum)
        for cause, inside in CELLS.items():
            cell = [scopes for scopes in own.values() if inside(scopes[0].features)]
            rest = [scopes for scopes in own.values() if not inside(scopes[0].features)]
            suspects = [scopes for scopes in cell if _suspect(scopes)]
            if len(suspects) < k or not rest:
                continue
            rest_suspect = sum(1 for scopes in rest if _suspect(scopes))
            low = newcombe_low(len(suspects), len(cell), rest_suspect, len(rest))
            if low > margin:
                support = [o for scopes in suspects for o in scopes if o.label == "suspect"]
                out.append((stratum, cause, support,
                            dict(zip(EVIDENCE_FIGURES, (len(cell), len(suspects), len(rest), rest_suspect, low)))))
    return out


def _share(k, n) -> dict:
    return competence._wilson(k, n)


def _brier(rows) -> dict:
    """The Brier score of "not refuted" forecast at the probability held, with its decomposition and reliability bins
    (mcs.ledger.score's arithmetic; "not enough outcomes" below MCS's minimum)."""
    forecasts = [_Forecast(None, {"p": o.probability}, {"value": 1 if o.outcome == "unrefuted" else 0}) for o in rows]
    scored = ledger.score(forecasts)
    if "brier" not in scored:
        return {"status": scored["status"], "n": scored["n"]}
    held = {}
    for o in rows:
        held.setdefault(min(int(o.probability * competence.BINS), competence.BINS - 1), []).append(o)
    bins = [{"lower": b / competence.BINS, "upper": (b + 1) / competence.BINS, "n": len(items),
             "unrefuted": sum(1 for o in items if o.outcome == "unrefuted"),
             "mean_probability": math.fsum(o.probability for o in items) / len(items),
             "observed": _share(sum(1 for o in items if o.outcome == "unrefuted"), len(items))}
            for b, items in sorted(held.items())]
    return scored["brier"] | {"reliability": scored["decomposition"]["reliability"],
                              "resolution": scored["decomposition"]["resolution"], "bins": bins}


def _figures(rows, now) -> dict:
    """The figures of a list of settled outcomes (module doc)."""
    n = len(rows)
    wrong = sum(1 for o in rows if o.outcome == "wrong")
    confident = [o for o in rows if o.probability >= features.CONFIDENT]
    confident_wrong = sum(1 for o in confident if o.outcome == "wrong")
    out = {"settled": n, "wrong": wrong, "unrefuted": n - wrong,
           "provisional": sum(1 for o in rows if o.outcome == "unrefuted" and o.final_at is None),
           "confident_wrong": confident_wrong}
    if not n:
        return out
    by_source = {source: sum(1 for o in rows if o.source == source) for source in SOURCES}
    return out | {
        "error_share": _share(wrong, n) | {"reads_as": LOWER_BOUND},
        "confident": _share(len(confident), n),
        "confident_error_share": _share(confident_wrong, n) | {"reads_as": LOWER_BOUND},
        "brier": _brier(rows),
        "recency": {"last_settled": max(o.settled_at for o in rows),
                    "share_last_30_days": sum(1 for o in rows if o.settled_at >= now - RECENT_DAYS * DAY) / n},
        "sources": by_source | {"not_window_share": (n - by_source["window"]) / n},
    }


def _borrowed(own, others) -> dict | None:
    """The sparse route: the stratum's share with the other strata's pooled share counted as at most PSEUDO_MOST
    outcomes; None when no other stratum has a settled outcome."""
    m = min(PSEUDO_MOST, len(others))
    if not m:
        return None
    pooled = sum(1 for o in others if o.outcome == "wrong") / len(others)
    wrong = sum(1 for o in own if o.outcome == "wrong")
    return _share(wrong + m * pooled, len(own) + m) | {"pseudo_outcomes": m, "pooled_share": pooled,
                                                       "reads_as": LOWER_BOUND}


def _says(n, wrong, borrowed, k) -> str:
    """One plain sentence: how much these settled outcomes can say."""
    if not n:
        return "Nothing is settled here yet: nothing can be said about it."
    counted = f"{n} settled outcome{'s' if n != 1 else ''}, {wrong} of them wrong"
    if n < SPARSE:
        said = (f"{counted}: too few to say anything on their own (fewer than {SPARSE}); the share shown borrows the "
                f"weight of {borrowed['pseudo_outcomes']} outcomes from the other strata" if borrowed else
                f"{counted}: too few to say anything (fewer than {SPARSE}), and no other stratum has settled outcomes "
                "to borrow from")
    else:
        said = f"{counted}; the share of wrong outcomes is a lower bound"
    if wrong < k:
        said += f"; a gap needs at least {k} wrong outcomes"
    return said + "."


def estimate(db, now) -> dict:
    """The estimates as they stand at `now` (module doc): {"as_of", "lower_bound" (why the share is one), "gap_rule":
    {"k", "tolerance", "run"}, "strata": [{"stratum", figures, "borrowed" (below SPARSE; None with nothing to borrow),
    "says", "references": {informative, uninformative, unanswered}, "later_readings": {"labelled", "suspect",
    "reads_as", "share" (with a labelled scope)}, "scopes": [{"scope_digest", "scope_kind", figures}]}]}, every stratum
    of record.STRATA in that order. Reads only."""
    rows, later = outcomes(db), labelled(db)
    k, tolerance = gap_rule(db)
    references = {}
    for stratum, outcome, n in db.execute("SELECT stratum, outcome, count(*) FROM learning_traces WHERE "
                                          "action='test_reference' AND outcome IS NOT NULL GROUP BY stratum, outcome"):
        references[(stratum, outcome)] = n
    strata = []
    for stratum in record.STRATA:
        own = [o for o in rows if o.stratum == stratum]
        item = {"stratum": stratum} | _figures(own, now)
        borrowed = _borrowed(own, [o for o in rows if o.stratum != stratum]) if len(own) < SPARSE else None
        if len(own) < SPARSE:
            item["borrowed"] = borrowed
        item["says"] = _says(len(own), item["wrong"], borrowed, k)
        item["references"] = {word: references.get((stratum, word), 0) for word in REFERENCE_OUTCOMES}
        item["later_readings"] = _later_readings([o for o in later if o.stratum == stratum])
        scopes = {}
        for o in own:
            scopes.setdefault((o.scope, o.kind), []).append(o)
        item["scopes"] = [{"scope_digest": scope, "scope_kind": kind} | _figures(items, now)
                          for (scope, kind), items in scopes.items()]
        strata.append(item)
    return {"as_of": now, "lower_bound": LOWER_BOUND_WHY, "gap_rule": {"k": k, "tolerance": tolerance, "run": RUN},
            "strata": strata}


# ---- the gap rule's figures -------------------------------------------------------------------------------------------

def runs(rows, length=RUN) -> list:
    """[[Outcome]]: every longest unbroken run of at least `length` wrong outcomes on one scope, among that scope's
    settled outcomes in the order of the acts (an `unrefuted` outcome breaks a run)."""
    by_scope = {}
    for o in rows:
        by_scope.setdefault(o.scope, []).append(o)
    out = []
    for items in by_scope.values():
        current = []
        for o in items + [None]:
            if o is not None and o.outcome == "wrong":
                current.append(o)
                continue
            if len(current) >= length:
                out.append(current)
            current = []
    return out


def _stratum_holds(own, k, tolerance) -> bool:
    wrong = sum(1 for o in own if o.outcome == "wrong")
    return wrong >= max(1, k) and _share(wrong, len(own))["interval"][0] > tolerance


def holds(db, stratum, scope, k, tolerance, after, cause=None) -> bool:
    """Whether the gap rule holds on the outcomes settled after `after` alone: for `scope` None, the stratum's rule
    on its outcomes settled since; for a scope digest, a run of RUN wrong outcomes on that scope among its outcomes
    settled since. For `cause` a cell of CELLS, the second branch on the labels written since (k and `tolerance` then
    the evidence settings: evidence_k and evidence_margin), counted in decisions: a decision counts by its scopes
    labelled since, only."""
    if cause in CELLS:
        found = evidence_triggered([o for o in labelled(db, stratum) if o.labelled_at > after], k, tolerance)
        return any(c == cause for _, c, _, _ in found)
    rows = [o for o in outcomes(db) if o.settled_at > after]
    if scope is None:
        return _stratum_holds([o for o in rows if o.stratum == stratum], k, tolerance)
    return bool(runs([o for o in rows if o.scope == scope]))


def triggered(db, k, tolerance) -> list:
    """[(stratum, scope, [Outcome])] where the gap rule holds now: a stratum with at least k wrong outcomes and its
    error share's interval above `tolerance` (scope None; every wrong outcome of the stratum supports it), then each
    run of RUN wrong outcomes on one scope (its scope {"scope_digest", "scope_kind", "root_digest"}; the run supports
    it; its stratum is that of the run's last outcome)."""
    rows = outcomes(db)
    out = []
    for stratum in record.STRATA:
        own = [o for o in rows if o.stratum == stratum]
        if _stratum_holds(own, k, tolerance):
            out.append((stratum, None, [o for o in own if o.outcome == "wrong"]))
    for run in runs(rows):
        last = run[-1]
        out.append((last.stratum, {"scope_digest": last.scope, "scope_kind": last.kind, "root_digest": last.root},
                    run))
    return out


# ---- the gap signature (spec 15.3) ------------------------------------------------------------------------------------

def _noise(db, kind) -> dict:
    """The observed noise of the readings of a kind: within each root's stretch between confirmed changes (of its own
    scope and of the mechanism; the mechanism's only, for reference readings), a reading against the stretch's
    majority is counted as noise; the share of those among the readings of stretches with at least two readings. A
    change the owner never confirmed is counted as noise too, so this is at most the true noise plus the unconfirmed
    changes' share. "roots" (spec 20.2): the same share per root (per epoch's root) with at least NOISE_ROOT_MIN such
    readings, the NOISES_MOST roots with the most readings, most readings first: no root is named or ordered by its
    name; "counts" their readings, in the same order. For "roots" a root's stretches are cut also where the
    individual's own traces saw a change building (gain_share above 0.5: the readings' horizon then), so a change
    the owner never confirmed inflates a root's figure only up to its detection (RECURSIVE R4-B second)."""
    channel = NOISE_CHANNEL[kind]
    readings = db.execute(f"SELECT epoch, root, seq, bit != action FROM evidence WHERE channel=? AND "
                          f"{beliefs.learning_sql(db)}", (channel,)).fetchall()
    if beliefs._has_table(db, "evidence_consolidated"):
        readings += db.execute(f"SELECT c.epoch, c.root, c.seq, c.value FROM evidence_consolidated c WHERE "
                               f"c.channel=? AND {beliefs._EARLIEST}", (channel,)).fetchall()
    changes = {}
    if beliefs._has_changepoints(db):
        for epoch, scope, since in db.execute("SELECT epoch, scope, since_seq FROM changepoints WHERE confirmed=1"):
            changes.setdefault((epoch, scope), []).append(since)
    for seqs in changes.values():
        seqs.sort()
    detected = sorted({h for h, text in db.execute("SELECT horizon, features FROM learning_traces")
                       if json.loads(text)[_GAIN] > 0.5})
    groups, cut = {}, {}
    for epoch, root, seq, value in readings:
        own = changes.get((epoch, _SCOPE_PREFIX[kind] + root), []) if kind != "mechanism" else []
        key = (epoch, root, beliefs._segment(changes.get((epoch, "mechanism"), []), seq), beliefs._segment(own, seq))
        groups.setdefault(key, [0, 0])[int(value)] += 1
        cut.setdefault(key + (bisect.bisect_left(detected, seq),), [0, 0])[int(value)] += 1
    counted = {key: g for key, g in groups.items() if sum(g) >= 2}
    n = sum(sum(g) for g in counted.values())
    per_root = {}
    for (epoch, root, *_), g in cut.items():
        if sum(g) >= 2:
            figures = per_root.setdefault((epoch, root), [0, 0])
            figures[0] += min(g)
            figures[1] += sum(g)
    roots = sorted(((noise / total, total) for noise, total in per_root.values() if total >= NOISE_ROOT_MIN),
                   key=lambda r: (-r[1], r[0]))[:NOISES_MOST]
    return {"value": sum(min(g) for g in counted.values()) / n if n else None, "n": n,
            "roots": [round(share, 6) for share, _ in roots], "counts": [total for _, total in roots]}


def _change_rate(db, kind) -> dict:
    """The changes of a kind of scope the owner confirmed, per 100 learning readings of this individual (the feature
    change_rate's arithmetic, unscaled)."""
    like = {"camera": "camera:%", "word": "partner:%", "mechanism": "mechanism"}[kind]
    changes = db.execute("SELECT count(*) FROM changepoints WHERE confirmed=1 AND scope LIKE ?", (like,)).fetchone()[0] \
        if beliefs._has_changepoints(db) else 0
    readings = db.execute(f"SELECT count(*) FROM evidence WHERE {beliefs.learning_sql(db)}").fetchone()[0]
    if beliefs._has_table(db, "evidence_consolidated"):
        readings += db.execute(f"SELECT count(*) FROM evidence_consolidated c WHERE {beliefs._EARLIEST}").fetchone()[0]
    return {"value": 100.0 * changes / readings if readings else None, "changes": changes, "readings": readings}


def _reference_reliability(db) -> dict:
    """The reference requests this individual made and saw closed (every stratum: how reliable references are is a
    property of its world): requested, arrived (informative or uninformative), informative, the share that arrived and
    the share of arrivals that were informative; `open` the requests not settled yet."""
    counts = dict(db.execute("SELECT outcome, count(*) FROM learning_traces WHERE action='test_reference' AND "
                             "outcome IS NOT NULL GROUP BY outcome").fetchall())
    informative, uninformative = counts.get("informative", 0), counts.get("uninformative", 0)
    arrived = informative + uninformative
    requested = arrived + counts.get("unanswered", 0)
    pending = db.execute("SELECT count(*) FROM learning_traces WHERE action='test_reference' AND settled_at IS NULL"
                         ).fetchone()[0]
    return {"requested": requested, "arrived": arrived, "informative": informative, "open": pending,
            "arrived_share": arrived / requested if requested else None,
            "informative_share": informative / arrived if arrived else None}


def signature(db, stratum) -> dict:
    """The gap signature of `stratum` (spec 15.3) from this individual's own records only: {"stratum", "kind",
    "noise": {"value", "n"}, "change_rate": {"value" (per 100 readings), "changes", "readings"},
    "reference_reliability": {"requested", "arrived", "informative", "open", "arrived_share", "informative_share"},
    "cost_vector" (its name), "costs" (the vector's numbers), "counts": {"traces", "settled", "wrong", "unrefuted",
    "confident_wrong"}}. A figure with nothing to rest on is None. ValueError for a stratum not in record.STRATA.
    Units: noise a share of readings (0 to 1) over n readings; change_rate confirmed changes per 100 learning readings;
    reference_reliability counts of requests and shares (0 to 1); costs utility per decision as COST_VECTORS states
    them (confident_at a probability); counts whole numbers of traces and of settled scope outcomes. Reads only."""
    if stratum not in record.STRATA:
        raise ValueError(f"no stratum {stratum!r}")
    kind = stratum.split(".", 1)[1]
    cfg = config.load(db).config
    rows = outcomes(db, stratum)
    figures = _figures(rows, 0.0)
    traces = db.execute("SELECT count(*) FROM learning_traces WHERE stratum=?", (stratum,)).fetchone()[0]
    return {"stratum": stratum, "kind": kind, "noise": _noise(db, kind), "change_rate": _change_rate(db, kind),
            "reference_reliability": _reference_reliability(db), "cost_vector": cfg.cost_vector,
            "costs": dict(cfg.costs),
            "counts": {"traces": traces} | {key: figures[key] for key in ("settled", "wrong", "unrefuted",
                                                                          "confident_wrong")}}


# ---- the situation cell and the individual's mix (spec 20.2) ------------------------------------------------------------

def cell(x, confidence) -> int:
    """The situation cell of a traced decision (spec 20.2), 0 to 7: bit 1 the mechanism identified (mechanism_distance
    = 0), bit 2 the probability held for the decided scope (the trace's `confidence`) at least CELL_CONFIDENT, bit 4 a
    change building (gain_share above 0.5). `x` the decision's features as {name: value} or in FEATURES' order."""
    x = x if isinstance(x, dict) else dict(zip(features.NAMES, x))
    return (int(x["mechanism_distance"] <= 0.0) + 2 * int(confidence is not None and confidence >= CELL_CONFIDENT)
            + 4 * int(x["gain_share"] > 0.5))


def mix(db, last=MIX_LAST) -> dict:
    """The individual's mix over its `last` most recent learning traces (spec 20.2, 20.4): {"n", "shares": [the share
    of each cell, CELLS_N of them], "act", "reference": the shares of acts and of reference requests, "means": {MIX_FEATURES: the
    mean}, "suspect": [suspect, labelled] decisions of those traces (spec 19.12's unit: a decision with a labelled act
    scope, camera or partner (spec 19.2), suspect when any of them is)}. Reads only."""
    rows = db.execute("SELECT id, features, confidence, action FROM learning_traces ORDER BY issued_at DESC, id DESC "
                      "LIMIT ?", (int(last),)).fetchall()
    n = len(rows)
    out = {"n": n, "shares": [0.0] * CELLS_N, "act": None, "reference": None,
           "means": dict.fromkeys(MIX_FEATURES), "suspect": [0, 0]}
    if not n:
        return out
    cells, sums = [0] * CELLS_N, dict.fromkeys(MIX_FEATURES, 0.0)
    for _, text, confidence, _ in rows:
        x = dict(zip(features.NAMES, json.loads(text)))
        cells[cell(x, confidence)] += 1
        for name in MIX_FEATURES:
            sums[name] += x[name]
    ids = [r[0] for r in rows]
    suspect = labelled = 0
    for at in range(0, len(ids), 500):
        part = ids[at:at + 500]
        for (any_suspect,) in db.execute(
                f"SELECT max(label = 'suspect') FROM learning_trace_scopes WHERE label IS NOT NULL AND trace_id IN "
                f"({','.join('?' * len(part))}) GROUP BY trace_id", part):
            labelled += 1
            suspect += int(any_suspect)
    return out | {"shares": [c / n for c in cells],
                  "act": sum(1 for r in rows if r[3] == "act") / n,
                  "reference": sum(1 for r in rows if r[3] == "test_reference") / n,
                  "means": {name: sums[name] / n for name in MIX_FEATURES},
                  "suspect": [suspect, labelled]}


def world(db, last=MIX_LAST) -> dict:
    """The figures of the individual's own world that practice is drawn from (spec 20.2, RECURSIVE R4-B second): each
    a statistic of this individual's record, None when the record lacks it (then the night does not search: practice
    cannot match yet). Reads only.
      rates           the camera roots of _noise's "roots", in the same order (most readings first): each root's
                      learning readings per day of the record (its first to its last decision, at least RATE_DAYS
                      days: a rate is never above what a week of record shows); no root named
      noises          those roots' noise figures (_noise's "roots", stretches cut at detected changes too)
      reference_flip  the share of reference roots reading inverted, over the whole record: within each stretch
                      between the owner's confirmed changes of the mechanism (per epoch), a root's majority reading
                      (of at least two) against the majority of the stretch's roots' majorities; a root (per epoch)
                      is inverted when it disagrees in more of its stretches than it agrees; None below
                      REFERENCE_ROOTS_MIN (2) judged roots. Not 5: over the whole record each root is judged on
                      all its readings, so the share is this world's own (a world of two roots has only 0, 1/2 or 1
                      to show), not a sample of a wider one; practice draws two reference roots itself, so a floor
                      of 5 would refuse every individual living in a world like practice's
      reference_rate  reference readings per day of the record
                      Both read the journal and the consolidated readings, as _noise does (RECURSIVE R4-B reference
                      figures: the journal alone holds a week, so the figures existed only after a reference burst)
      warmup_days     the WARMUP_QUANTILES of the days, at each of the last `last` traced decisions, since the last
                      change the individual saw (a decision of its own with a change building, gain_share above 0.5,
                      or a change the owner confirmed; else since its first decision)
      change_share    of the same decisions, the share in a change situation: a change building, or at most
                      CHANGE_DAYS days after a change the owner confirmed"""
    first, last_at = db.execute("SELECT min(created_at), max(created_at) FROM decisions").fetchone()
    out = dict.fromkeys(("rates", "noises", "reference_flip", "reference_rate", "warmup_days", "change_share"))
    if first is None:
        return out
    days = max(RATE_DAYS, (last_at - first) / _DAY)
    noise = _noise(db, "camera")
    if noise["roots"]:
        out["noises"] = noise["roots"]
        out["rates"] = [round(count / days, 6) for count in noise["counts"]]
    readings = db.execute(f"SELECT epoch, root, seq, bit != action FROM evidence WHERE channel='reference' AND "
                          f"{beliefs.learning_sql(db)}").fetchall()
    if beliefs._has_table(db, "evidence_consolidated"):
        readings += db.execute(f"SELECT c.epoch, c.root, c.seq, c.value FROM evidence_consolidated c WHERE "
                               f"c.channel='reference' AND {beliefs._EARLIEST}").fetchall()
    out["reference_rate"] = round(len(readings) / days, 6)
    out["reference_flip"] = _reference_flip(db, readings)
    confirmed = sorted(at for (at,) in db.execute("SELECT created_at FROM changepoints WHERE confirmed=1")) \
        if beliefs._has_changepoints(db) else []
    rows = db.execute("SELECT issued_at, features FROM learning_traces ORDER BY issued_at DESC, id DESC LIMIT ?",
                      (int(last),)).fetchall()
    building = sorted(at for at, text in db.execute("SELECT issued_at, features FROM learning_traces")
                      if json.loads(text)[_GAIN] > 0.5)
    if rows:
        since, changing = [], 0
        for at, text in rows:
            seen = [x for x in (_before(building, at), _before(confirmed, at)) if x is not None]
            since.append((at - max(seen, default=first)) / _DAY)
            after = _before(confirmed, at)
            changing += json.loads(text)[_GAIN] > 0.5 or (after is not None and at - after <= CHANGE_DAYS * _DAY)
        since.sort()
        out["warmup_days"] = [round(since[min(len(since) - 1, int(q * len(since)))], 3) for q in WARMUP_QUANTILES]
        out["change_share"] = changing / len(rows)
    return out


def _reference_flip(db, readings):
    """world()'s reference_flip from the reference `readings` (epoch, root, seq, corrected reading), or None."""
    mechanism = {}
    if beliefs._has_changepoints(db):
        for epoch, since in db.execute("SELECT epoch, since_seq FROM changepoints WHERE confirmed=1 AND "
                                       "scope='mechanism'"):
            mechanism.setdefault(epoch, []).append(since)
    for seqs in mechanism.values():
        seqs.sort()
    stretches = {}
    for epoch, root, seq, value in readings:
        key = (epoch, beliefs._segment(mechanism.get(epoch, []), seq))
        stretches.setdefault(key, {}).setdefault(root, [0, 0])[int(value)] += 1
    votes = {}
    for (epoch, _), roots in stretches.items():
        majority = {root: int(v[1] > v[0]) for root, v in roots.items() if sum(v) >= 2 and v[0] != v[1]}
        ones = sum(majority.values())
        if len(majority) < 2 or 2 * ones == len(majority):
            continue                                # one root, or a tie: nothing to read a root against
        consensus = int(2 * ones > len(majority))
        for root, m in majority.items():
            votes.setdefault((epoch, root), [0, 0])[int(m != consensus)] += 1
    judged = [int(v[1] > v[0]) for v in votes.values() if v[0] != v[1]]
    return sum(judged) / len(judged) if len(judged) >= REFERENCE_ROOTS_MIN else None


def _before(times, at):
    """The last of the sorted `times` strictly before `at`, or None."""
    i = bisect.bisect_left(times, at)
    return times[i - 1] if i else None


def trace_features(db, trace_id) -> tuple:
    """(features as {name: value}, allowed {action: score}, action, confidence) of one trace."""
    row = db.execute("SELECT features, allowed, action, confidence FROM learning_traces WHERE id=?",
                     (trace_id,)).fetchone()
    values = json.loads(row[0])
    return dict(zip(features.NAMES, values)), json.loads(row[1]), row[2], row[3]


__all__ = ["CELLS", "CELLS_N", "CELL_CONFIDENT", "EVIDENCE_FIGURES", "MIX_FEATURES", "MIX_LAST", "REFERENCE_ROOTS_MIN", "cell", "mix", "world", "FEW_READINGS", "LATER_READINGS_READ", "LOWER_BOUND", "PSEUDO_MOST", "RUN",
           "SPARSE", "Labelled", "Outcome", "estimate", "evidence_triggered", "gap_rule", "holds", "labelled",
           "newcombe_low", "outcomes", "runs", "signature", "trace_features", "triggered"]
