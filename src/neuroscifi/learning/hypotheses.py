"""Explanations of a gap, the experiment that tells them apart, and what to practise (spec RECURSIVE 6 "Explanations
and experiments" and "curriculum", 19.6; RECURSIVE R4-A).

THE TABLE. Each cause (learning/diagnose.py) has a fixed list of two to four explanations (TABLE), each a closed word
of HYPOTHESIS_LABELS (instance/schema.py, mirrored in learning/record.py). An explanation that names a better way to
decide carries a SHAPE: the policy numbers (learning/policy.py) of that way, from the start "defer everything" (the
search's own start, learning/candidate.py) with one or two numbers moved:

  acted_during_change          "defer or test the reference only while a change is building": act unless the
                               change test's gain share (features gain_share) is above BUILDING, defer then
  reference_late               "a reference was available and not requested early enough": act unless the gain
                               share is above BUILDING, request a reference then (defer where a request is not
                               allowed)
  threshold_too_strict         "the evidence threshold is too strict for this stratum's change rate": act unless
                               the gain share is above STRICT (a change below the change test's threshold is taken
                               as one), defer then
  acted_on_few_readings        "wait for more readings before acting after a settled outcome": act only once the
                               scope's readings since its last settled outcome (features readings_since) are above
                               FEW, the few_readings cell's boundary (log1p(6) / log1p(features.READINGS_CAP)),
                               defer before
  mapping_carried_too_long     "the earlier setup's mapping was carried too long": act unless the epoch continues
                               an earlier setup (features continues_setup), defer then

The others name no better way to decide, and each predicts that no shape does better: readings_too_noisy ("the
readings are too noisy for any policy to do better"), world_changed ("the world changed: being wrong was right
then"), earlier_setup_missed (a retrieval the policy's actions cannot make), reference_unreliable,
outcome_source_unreliable. Each cause with a change allowed has at least one shape; each evidence cause (spec 19.6)
has one of the act-where-safe form above, local to its cell (it acts everywhere but in the cell; spec 20.3's
`not_local` holds a candidate from it to the cell too), and readings_too_noisy, which can win: when it does, the gap is
closed waiting for outcomes (REASONS says why, in plain words; its figures hold the explanation's odds) and nothing is
searched.

ROWS. ensure() writes the gap's explanations as `learning_hypotheses` rows (status `open`) BEFORE its first
experiment; they are its round. A gap closed by `held` that the gap rule reopens on later outcomes gets a new round when
the night takes it up again: its held and dropped explanations written again `open` (a row's status never moves back),
the refuted left out, and only the experiments made since weighed (outcomes(), the `held` stop's "a search has
finished"), so the weighing starts afresh. Each row has its prior (PRIOR, normalised over the round's list) and, per
experiment kind, the result it predicts and the one that refutes it: for a shape, its practice gain over the better of the parent and "defer
everything" (utility per decision; a replay's figure is the contrast of shares below), predicted KEEP_MIN_GAIN and
refuted at 0 or below; for the others, predicted 0 and refuted from KEEP_MIN_GAIN up.

ODDS. The explanations are taken as exclusive (the main explanation of the gap). Their odds are computed on read
(odds()) from the priors and every finished experiment of the gap's round that names an outcome (its result's
`control`; a search on generic practice names none), by
the stated likelihood table LIKELIHOOD: an experiment of kind k tells the outcome its hypothesis predicts with
probability QUALITY[k], and otherwise an outcome drawn evenly from the kind's outcomes. The outcomes of a replay, an
environment or a search are the gap's shaped labels and `none` (no shape did better; predicted by every explanation
without a shape); a search's outcome is the label of the start its best candidate came from (learning/candidate.py's
`control`), `none` for the parent, rules-v1 or "defer everything". A local reinforcement's outcomes are `local_rl` (a
policy trained there did better on unseen variants: predicted by every shape) and `none`.

THE NEXT EXPERIMENT (next_experiment()). Of the kinds that fit, the one with the largest expected information (the
mutual information, in bits, between the explanation and the outcome under the current odds) per unit of cost
(simulated decisions: COST), weighed by how often the gap's stratum is decided (its share of the individual's traces,
at least WEIGHT_MIN). A replay is offered for a gap of the owner's outcomes only, once (re-deciding the same records
again tells nothing new), and never for an evidence gap (its contrast is the gap's own figures). Stop rules (spec 6):
the best remaining weighed information is under FLOOR; the last two experiments moved the leading explanation's odds
in opposite directions and no kind not yet run fits; nothing fits the budget; and a fourth the spec does not list,
`held`: an explanation without a shape ("readings too noisy" and the others of REASONS) leads at HOLD or more, once
at least one of the gap's searches has finished with an outcome (no way of deciding is "not better" before the
search, the strongest test, has tried; a search ended from outside names none). Only
`held` ends the gap's search: the gap is closed, its next question `wait_for_outcomes` and its figures the held
explanation's odds under its name (figures()), the night's row `stopped` with the explanation's word, the held
explanation `held` and the others `dropped` (without it no such explanation could ever win). Closed, the gap rule
reopens it on outcomes settled later, as any closed gap.

THE NIGHT (plan(), write(), starts(); one call site in learning/cycle.py's `sets` stage). Before the night's search,
while the chosen kind is a replay, an environment or (when it fits) a local reinforcement and fits PRE_SHARE of what is
left tonight and, with those before it, PLAN_MOST, it is run in memory (at most MOST of them; a replay or a local
reinforcement once, an environment again on variants of its own); then the search runs as before, its starts extended
by the shapes of the explanations still open or held (starts(), in the table's order), so the search's best can be a
candidate that acts where the gap's features say it is safe and defers where they say it is not. When nothing is
better than the search, the night is what it was. Experiments add up over nights (odds() reads every finished one of
the gap's round), so an explanation one night leaves short of HOLD can be held on the next: within PLAN_MOST a night
runs one environment experiment (or a replay and, on the next night, an environment), and "too noisy" waits for a
finished search too, so it is held on a gap's second night at the earliest. With learning `practice` `generic` (the
comparator, which carries nothing of the individual's own experience) no experiment is run, no explanation is
refuted or held, no shape joins the search's starts and its search names no outcome. The experiments' variants refuse
the individual's recorded real streams and one another, as the search's sets do. The experiments:

  replay       the gap's failing traces (a `wrong` scope) and the stratum's other act traces re-decided by each shape
               (pure arithmetic on the recorded features and allowed actions): its figure is the share of failing acts
               the shape would not take less the share of the others; the outcome the largest at REPLAY_MARGIN or more
  environment  each shape, the parent and "defer everything" lived greedily on ENV_VARIANTS fresh practice variants
               of the gap's signature (seeds apart from the search's): a shape's figure is its mean utility less the
               better of the other two; the outcome the largest at KEEP_MIN_GAIN or more
  local_rl     learning/local_rl.run from the parent on ENV_VARIANTS public variants, each arm's result re-scored
               greedily on as many unseen ones; the outcome `local_rl` when an arm is labelled `held` with an unseen gain of KEEP_MIN_GAIN or more
Each is written as a `learning_experiments` row (its design with the odds-based prediction, its cost, its result)
after the hypotheses it tests.

THE CURRICULUM (curriculum()): practice variants chosen by the current policy's results on a pool, by fixed shares
handed in (SHARES; the learning policy will set them): variants near the boundary (where the structure's success
lies within BOUNDARY), mastered ones replayed, more weight where results are inconsistent (the structure's variance
of success), assistance (a free reference at the right moment: Episode's `assist`) withdrawn as success rises, a
persistent failure split by factor (the failing structure's neighbours that differ in one factor), and a fixed share
for structures not yet tried. local_rl's public sets are built with it in the discovery comparison.
"""

from __future__ import annotations

import json
import math

import numpy as np

from . import candidate, estimate, features, policy, practice, record

KINDS = ("replay", "environment", "search", "local_rl")
BUILDING = 0.5              # gain share above which a change is building: the change_building cell (spec 19.6)
STRICT = 0.0                # gain share above which a change below the change test's threshold is taken as one
FEW = math.log1p(6) / math.log1p(features.READINGS_CAP)    # the few_readings cell: readings_since at or below it
QUALITY = {"replay": 0.2, "environment": 0.4, "search": 0.5, "local_rl": 0.6}
FLOOR = 0.01                # bits, weighed: below it no experiment is worth its cost
HOLD = 0.6                  # the odds at which a leading explanation is held when the experiments stop
REFUTE = 0.05               # the odds under which an open explanation is refuted
WEIGHT_MIN = 0.05
PRE_SHARE = 0.2             # the share of what is left tonight an experiment before the search may take
ENV_VARIANTS = 4
MOST = 4                    # experiments before one night's search
PLAN_MOST = 300             # their simulated decisions, at most, by COST: the search keeps about 600 or more of a
#                             2,500 night even with the sets' probes (measured, scripts/bench_learning_discovery.py)
REPLAY_MARGIN = 0.2
LOCAL_RL_BUDGET = 300       # simulated decisions of each local reinforcement arm in the night
ENV_OFFSET = 1 << 40        # the environment experiment's variant seeds lie above every seed of the search
_DAYS = (max(practice.MIN_HORIZON, practice.MAX_HORIZON - 5) + practice.MAX_HORIZON) / 2   # a variant's mean days
_N = features.SIZE
_BIAS = len(policy.ACTIONS) * _N
_G, _R, _S = (features.NAMES.index(n) for n in ("gain_share", "readings_since", "continues_setup"))


def _numbers(act, test_reference, defer, weights=()) -> tuple:
    """Numbers from "defer everything" (ask never above defer): the biases given, and weights (action, feature,
    value)."""
    p = [0.0] * policy.SIZE
    p[_BIAS:] = [act, test_reference, 0.0, defer]
    for action, feature, value in weights:
        p[policy.ACTIONS.index(action) * _N + feature] = value
    return policy.check(p)


# act iff act's score is at or above defer's (1; a tie goes to act by the tie order): each evidence cause's shape
# defers (or requests the reference) exactly inside its cell, gain share above BUILDING or readings since at or below
# FEW, so a candidate from it differs from acting only there (spec 20.3, `not_local`)
_EPS = 1e-6
SHAPES = {
    "acted_during_change": _numbers(1 + 4 * BUILDING, -1.0, 1.0, (("act", _G, -4.0),)),
    "reference_late": _numbers(1 + 4 * BUILDING, 1.0 - 4 * BUILDING, 1.0,
                               (("act", _G, -4.0), ("test_reference", _G, 4.0))),
    "threshold_too_strict": _numbers(1 + 4 * STRICT - _EPS, -1.0, 1.0, (("act", _G, -4.0),)),
    "acted_on_few_readings": _numbers(1 - 8 * FEW - _EPS, -1.0, 1.0, (("act", _R, 8.0),)),
    "mapping_carried_too_long": _numbers(2.0, -1.0, 1.0, (("act", _S, -2.0),)),
}
# shapes the search is not offered at practice `own` (RECURSIVE R4-B review): mapping_carried_too_long sets only act x
# continues_setup, a frozen weight (candidate.FROZEN: a history an in-memory episode cannot reproduce), so its shape
# could only change what practice cannot show; its explanation stays in the table and is weighed by its experiments
UNOFFERED = ("mapping_carried_too_long",)
WORDS = {
    "acted_during_change": "acts went wrong while a change was building: defer or test the reference then, "
                                   "act elsewhere",
    "reference_late": "a reference was available and not requested early enough",
    "threshold_too_strict": "the evidence threshold is too strict for this stratum's change rate",
    "acted_on_few_readings": "acts came too soon after a settled outcome: wait for more readings before acting",
    "mapping_carried_too_long": "the earlier setup's mapping was carried too long",
    "readings_too_noisy": "the readings are too noisy for any policy to do better",
    "world_changed": "the world changed: being wrong was right then",
    "earlier_setup_missed": "an earlier setup that matched was not used",
    "reference_unreliable": "the reference itself failed",
    "outcome_source_unreliable": "the answers the outcomes rest on contradict each other",
}
REASONS = {
    "readings_too_noisy": "practice found no way of deciding that does better than deferring here: the readings are "
                          "too noisy for any policy tried, so no change is proposed",
    "world_changed": "practice found no better way of deciding: the world changed, and being wrong was right then, so "
                     "no change is proposed",
    "earlier_setup_missed": "practice found no better way of deciding: an earlier setup was not used, which no choice "
                            "of action can mend, so no change is proposed",
    "reference_unreliable": "the reference failed, so no change to the policy is proposed",
    "outcome_source_unreliable": "the answers the outcomes rest on contradict each other, so no change is proposed",
}
TABLE = {
    "change_building": ("acted_during_change", "reference_late", "readings_too_noisy"),
    "few_readings": ("acted_on_few_readings", "readings_too_noisy"),     # its cell's shape only (spec 20.3)
    "poor_decision": ("threshold_too_strict", "acted_during_change", "reference_late", "readings_too_noisy"),
    "missing_information": ("reference_late", "acted_during_change", "readings_too_noisy"),
    "mistaken_belief": ("mapping_carried_too_long", "acted_during_change", "readings_too_noisy"),
    "retrieval_failure": ("earlier_setup_missed", "mapping_carried_too_long", "readings_too_noisy"),
    "environment_change": ("world_changed", "threshold_too_strict", "readings_too_noisy"),
    "tool_failure": ("reference_unreliable", "readings_too_noisy"),
    "unreliable_evaluation": ("outcome_source_unreliable", "readings_too_noisy"),
    "undetermined": ("readings_too_noisy", "threshold_too_strict"),
}
PRIOR = {label: 1.0 for label in WORDS} | {"readings_too_noisy": 0.5}
CURRICULUM = ("boundary", "replay", "inconsistent", "split", "untried")
SHARES = {"boundary": 0.4, "replay": 0.1, "inconsistent": 0.15, "split": 0.15, "untried": 0.2}
ASSISTANCE = 0.5            # the share of variants assisted while the policy never succeeds; times (1 - success)
BOUNDARY = (0.3, 0.7)


# ---- the gap's explanations ------------------------------------------------------------------------------------------------

def labels(cause) -> tuple:
    return TABLE.get(cause, ())


def _predictions(label) -> tuple:
    shaped = label in SHAPES
    gain = candidate.KEEP_MIN_GAIN
    predicted = {k: (REPLAY_MARGIN if k == "replay" else gain) if shaped else 0.0 for k in KINDS}
    refuted = {k: 0.0 if shaped else (REPLAY_MARGIN if k == "replay" else gain) for k in KINDS}
    return predicted, refuted


def ensure(db, gap, now) -> list:
    """The gap's hypotheses rows of its current round, written (open, inside the caller's transaction) when it has
    none: one per explanation of its cause, with priors, predictions and refutations. A gap whose round ended held
    (none of its rows open) and was reopened gets a new round at `now`: its held and dropped explanations open again
    (the refuted stay out), priors from PRIOR over them. Returns [(id, label, status, prior)]."""
    rows = rows_of(db, gap)
    if any(status == "open" for _, _, status, _ in rows):
        return rows
    if rows:
        table = tuple(label for _, label, status, _ in rows if status in ("held", "dropped"))
    else:
        table = labels(db.execute("SELECT cause FROM learning_gaps WHERE id=?", (gap,)).fetchone()[0])
    total = sum(PRIOR[label] for label in table)
    for label in table:
        predicted, refuted = _predictions(label)
        record.add_hypothesis(db, gap, label=label, prior=round(PRIOR[label] / total, 6), predictions=predicted,
                              refutation=refuted, now=now)
    return rows_of(db, gap)


def _round(db, gap):
    """The moment the gap's current round of explanations was written (None before any): only experiments made since
    are weighed."""
    return db.execute("SELECT max(created_at) FROM learning_hypotheses WHERE gap_id=?", (gap,)).fetchone()[0]


def rows_of(db, gap) -> list:
    """[(id, label, status, prior)] of the gap's hypotheses of its current round, in the table's order."""
    rows = db.execute("SELECT id, label, status, prior FROM learning_hypotheses WHERE gap_id=? AND created_at=(SELECT "
                      "max(created_at) FROM learning_hypotheses WHERE gap_id=?)", (gap, gap)).fetchall()
    cause = db.execute("SELECT cause FROM learning_gaps WHERE id=?", (gap,)).fetchone()
    order = labels(cause[0]) if cause else ()
    return sorted(rows, key=lambda r: (order.index(r[1]) if r[1] in order else len(order), r[1]))


def _outcomes(kind, live) -> tuple:
    if kind == "local_rl":
        return ("local_rl", "none")
    return tuple(label for label in live if label in SHAPES) + ("none",)


def predicted(label, kind) -> str:
    if kind == "local_rl":
        return "local_rl" if label in SHAPES else "none"
    return label if label in SHAPES else "none"


def likelihood(outcome, label, kind, live) -> float:
    """LIKELIHOOD: P(outcome | label is the explanation) for an experiment of `kind` among the `live` labels."""
    outcomes = _outcomes(kind, live)
    q = QUALITY[kind]
    return q * (outcome == predicted(label, kind)) + (1 - q) / len(outcomes)


def outcomes(db, gap) -> list:
    """[(kind, outcome word)] of the gap's finished experiments of its current round that name one, oldest first; a
    search on generic practice names none (generic worlds are not the gap's)."""
    shaped = {label for _, label, *_ in rows_of(db, gap) if label in SHAPES}
    since = _round(db, gap)
    out = []
    for kind, result, design in db.execute(
            "SELECT kind, result, design FROM learning_experiments WHERE gap_id=? AND cycle_id IS NULL AND "
            "state='done' AND result IS NOT NULL AND kind IN ('replay','environment','search','local_rl') AND "
            "created_at >= ? ORDER BY finished_at, created_at, id", (gap, -1.0 if since is None else since)).fetchall():
        control = json.loads(result).get("control")
        if control is None or (design is not None and json.loads(design).get("generic")):
            continue
        if kind == "local_rl":
            out.append((kind, "local_rl" if control == "local_rl" else "none"))
        else:
            out.append((kind, control if control in shaped else "none"))
    return out


def _prior(db, gap) -> dict:
    """{label: prior} of the gap's explanations not dropped: its rows', or, before they exist, the table's."""
    rows = rows_of(db, gap)
    if rows:
        return {label: p for _, label, status, p in rows if status != "dropped"}
    table = labels(db.execute("SELECT cause FROM learning_gaps WHERE id=?", (gap,)).fetchone()[0])
    total = sum(PRIOR[label] for label in table)
    return {label: PRIOR[label] / total for label in table}


def odds(db, gap, extra=()) -> dict:
    """{label: posterior} over the gap's explanations not dropped, from the priors and its experiments' outcomes
    (and `extra` (kind, outcome) pairs not yet written)."""
    return _posterior(_prior(db, gap), outcomes(db, gap) + list(extra))


def _posterior(prior, seen) -> dict:
    live = tuple(prior)
    if not live:
        return {}
    p = np.array([prior[label] for label in live], dtype=float)
    p = p / p.sum()
    for kind, outcome in seen:
        p = p * np.array([likelihood(outcome, label, kind, live) for label in live])
        p = p / p.sum()
    return {label: float(v) for label, v in zip(live, p)}


def information(post, kind) -> float:
    """The expected information (bits) of an experiment of `kind` over the odds `post`: I(explanation; outcome)."""
    live = tuple(post)
    if not live:
        return 0.0
    outs = _outcomes(kind, live)
    joint = np.array([[post[label] * likelihood(o, label, kind, live) for o in outs] for label in live])
    marginal = joint.sum(axis=0)

    def entropy(v):
        v = v[v > 0]
        return float(-(v * np.log2(v)).sum())
    return entropy(marginal) - sum(post[label] * entropy(np.array([likelihood(o, label, kind, live) for o in outs]))
                                   for label in live)


def weight(db, gap) -> float:
    """How often the gap's stratum is decided: its share of the individual's traces, at least WEIGHT_MIN."""
    stratum = db.execute("SELECT stratum FROM learning_gaps WHERE id=?", (gap,)).fetchone()[0]
    total = db.execute("SELECT count(*) FROM learning_traces").fetchone()[0]
    mine = db.execute("SELECT count(*) FROM learning_traces WHERE stratum=?", (stratum,)).fetchone()[0]
    return max(WEIGHT_MIN, mine / total if total else 0.0)


def _replays(db, gap):
    """(failing, others): the recorded (features, allowed) of the gap's failing act traces and of the stratum's other
    act traces."""
    stratum = db.execute("SELECT stratum FROM learning_gaps WHERE id=?", (gap,)).fetchone()[0]
    failing_ids = {r[0] for r in db.execute(
        "SELECT t.id FROM learning_refs r JOIN learning_traces t ON t.id = r.ref WHERE r.gap_id=? AND r.kind='trace' "
        "AND EXISTS (SELECT 1 FROM learning_trace_scopes s WHERE s.trace_id = t.id AND s.outcome='wrong')", (gap,))}
    failing, others = [], []
    for tid, text, allowed in db.execute("SELECT id, features, allowed FROM learning_traces WHERE stratum=? AND "
                                         "action='act'", (stratum,)):
        x = json.loads(text)
        if len(x) != features.SIZE:
            continue
        (failing if tid in failing_ids else others).append((x, tuple(json.loads(allowed))))
    return failing, others


def _shaped(db, gap, prior) -> list:
    """The shaped labels among `prior` whose rows are still open or held (all of them before the rows exist)."""
    status = {label: st for _, label, st, _ in rows_of(db, gap)}
    return [label for label in prior if label in SHAPES and status.get(label, "open") in ("open", "held")]


def cost(db, gap, kind, left, prior=None) -> int:
    """COST: the simulated decisions an experiment of `kind` is expected to take (a replay: the decisions it re-makes;
    an environment or a local reinforcement: its episodes at a variant's mean days; a search: what is left)."""
    shaped = len(_shaped(db, gap, _prior(db, gap) if prior is None else prior))
    if kind == "replay":
        failing, others = _replays(db, gap)
        return max(1, shaped * (len(failing) + len(others)))
    if kind == "environment":
        return math.ceil((shaped + 2) * ENV_VARIANTS * _DAYS)
    if kind == "local_rl":          # the three arms' budgets and the greedy lives of the start and the re-scores
        return math.ceil(3 * LOCAL_RL_BUDGET + 7 * ENV_VARIANTS * _DAYS)
    return max(1, int(left))


def _available(db, gap, kind, seen) -> bool:
    cause = db.execute("SELECT cause FROM learning_gaps WHERE id=?", (gap,)).fetchone()[0]
    if kind == "replay":
        return cause not in estimate.CELLS and not any(k == "replay" for k, _ in seen) and bool(_replays(db, gap)[0])
    return True


def _choose(db, gap, prior, seen, left, before_search, most=None) -> dict:
    post = _posterior(prior, seen)
    w = weight(db, gap)
    room = min(PRE_SHARE * left, PLAN_MOST if most is None else most) if before_search else left
    best, fits = None, []
    for kind in KINDS:
        if before_search and kind == "search":
            continue
        c = cost(db, gap, kind, left, prior)
        if c > room or not _available(db, gap, kind, seen):
            continue
        fits.append(kind)
        info = information(post, kind) * w
        if best is None or info / c > best[0]:
            best = (info / c, kind, info, c)
    out = {"odds": post, "word": None, "stop": None, "information": 0.0, "cost": 0}
    leader = max(post, key=post.get) if post else None
    searched = any(k == "search" for k, _ in seen)        # no way of deciding is "not better" before a search
    if searched and leader is not None and leader not in SHAPES and post[leader] >= HOLD:
        return out | {"stop": "held"}
    if best is None:
        return out | {"stop": "budget"}
    if best[2] < FLOOR:
        return out | {"stop": "floor", "information": best[2]}
    if len(seen) >= 2 and post:
        steps = [_posterior(prior, seen[:i])[leader] for i in range(len(seen) - 2, len(seen) + 1)]
        ran = {k for k, _ in seen}
        if (steps[1] - steps[0]) * (steps[2] - steps[1]) < 0 and all(k in ran for k in fits):
            return out | {"stop": "opposite", "information": best[2]}
    return out | {"word": best[1], "information": best[2], "cost": best[3]}


def next_experiment(db, gap, left, *, before_search=False) -> dict:
    """The next experiment for the gap (module doc) with `left` simulated decisions: {"word": a kind or None,
    "stop": None or held | floor | opposite | budget, "information": weighed bits, "cost", "odds"}. `before_search`: only the
    kinds run before the night's search, within PRE_SHARE of `left` and PLAN_MOST."""
    return _choose(db, gap, _prior(db, gap), outcomes(db, gap), left, before_search)


# ---- the experiments, in memory ----------------------------------------------------------------------------------------------

def _live_shapes(db, gap) -> list:
    return [label for _, label, status, _ in rows_of(db, gap) if label in SHAPES and status in ("open", "held")]


def run_replay(db, gap) -> dict:
    """The replay (module doc): {"control", "figures": {label: contrast}, "decisions"}."""
    failing, others = _replays(db, gap)
    figures, spent = {}, 0
    for label in _live_shapes(db, gap):
        def held_back(rows):
            n = [policy.choose(SHAPES[label], x, allowed) != "act" for x, allowed in rows if "act" in allowed]
            return sum(n) / len(n) if n else 0.0
        figures[label] = round(held_back(failing) - held_back(others), 6)
        spent += len(failing) + len(others)
    top = max(figures, key=figures.get, default=None)
    control = top if top is not None and figures[top] >= REPLAY_MARGIN else "none"
    return {"control": control, "figures": figures, "decisions": spent, "variants": [], "seed": 0}


def _environments(sig, seed, generic, horizon, n=ENV_VARIANTS, again=0, used=None):
    """`n` variants of their own seeds; `used` (a set of digests and patterns, extended) and the signature's patterns
    (the individual's recorded real streams) refused, as in the search's sets."""
    seeds = (ENV_OFFSET + int(seed) * 100_000 + again * 10_000 + i for i in range(10_000))
    envs, _ = practice.variants(sig, seeds, n, generic=generic, horizon=horizon, used=used)
    return envs


def run_environment(db, gap, sig, seed, costs, *, generic=False, horizon=None, again=0, used=None, stop=None) -> dict:
    """The environment experiment (module doc): {"control", "figures": {label: gain}, "baseline", "defer",
    "decisions", "variants", "seed"}. `again`: how many ran before it tonight (each draws variants of its own).
    `stop()`, asked before each variant is lived, raises candidate.Interrupted when true (spec v1 L3)."""
    envs = _environments(sig, seed, generic, horizon, again=again, used=used)
    parent = candidate._parent(db)[1]
    spent = 0
    frames = []                 # the parent's cells on each variant: every shape's days are weighed by them

    def mean(params):
        nonlocal spent
        us = []
        for i, env in enumerate(envs):
            if stop is not None and stop():
                raise candidate.Interrupted(spent)
            lived = practice.run(env, params)
            spent += lived["counters"]["decisions"]
            if len(frames) < len(envs):
                frames.append(candidate.frame(lived["records"]))
            us.append(practice.reward(lived["records"], env, costs, None, frames[i])["utility"])
        return float(np.mean(us))
    base, defer = mean(parent), mean(candidate.DEFER_EVERYTHING)
    figures = {label: round(mean(SHAPES[label]) - max(base, defer), 6) for label in _live_shapes(db, gap)}
    top = max(figures, key=figures.get, default=None)
    control = top if top is not None and figures[top] >= candidate.KEEP_MIN_GAIN else "none"
    return {"control": control, "figures": figures, "baseline": round(base, 6), "defer": round(defer, 6),
            "decisions": spent, "variants": [e["digest"] for e in envs], "seed": int(seed)}


def run_local_rl(db, gap, sig, seed, costs, *, generic=False, horizon=None, used=None) -> dict:
    """The local reinforcement experiment (module doc), from the parent (rules-v1's numbers when there is none)."""
    from . import local_rl

    envs = _environments(sig, seed, generic, horizon, 2 * ENV_VARIANTS, used=used)
    parent = candidate._parent(db)[1] or candidate.RULES_LIKE
    out = local_rl.run(envs[:ENV_VARIANTS], envs[ENV_VARIANTS:], parent, LOCAL_RL_BUDGET, costs=costs, seed=seed,
                       weighed=not generic)
    arms = out["arms"]
    held = [a for a, v in arms.items() if v["kept"] and v["unseen_gain"] >= candidate.KEEP_MIN_GAIN]
    spent = sum(v["decisions"] for v in arms.values()) + out["scoring"]
    return {"control": "local_rl" if held else "none",
            "figures": [round(arms[a]["unseen_gain"], 6) for a in local_rl.ARMS if a in arms],
            "decisions": spent, "variants": [e["digest"] for e in envs], "seed": int(seed),
            "updates": sum(v["updates"] for v in arms.values())}


# ---- the night ------------------------------------------------------------------------------------------------------------------

def plan(db, gap, left, seed, now, *, signature=None, generic=False, horizon=None, costs=None, stop=None) -> dict:
    """What the night does before its search (module doc), computed with no write: {"experiments": [(kind, result,
    the outcome the leading explanation predicted, the cost vector)], "spent": simulated decisions, "updates",
    "no_change": the held label or None, "starts": [(label, numbers)], "odds", "generic"}. write() writes it. Its
    variants refuse the individual's recorded real streams (practice.recorded_patterns) and one another's digests and
    patterns (one `used` set for the night's experiments). `stop()` (spec v1 L3), asked before each experiment and
    between the environment experiment's variants, raises candidate.Interrupted with the decisions spent so far."""
    from . import config

    out = {"experiments": [], "spent": 0, "updates": 0, "no_change": None, "starts": [], "odds": {},
           "generic": bool(generic)}
    prior = _prior(db, gap)
    if not prior or generic:    # generic practice carries nothing of the individual's: no experiment, no shape
        return out
    raw = {k: v for k, v in dict(signature or {}).items() if k != "states"}
    raw.setdefault("stratum", db.execute("SELECT stratum FROM learning_gaps WHERE id=?", (gap,)).fetchone()[0])
    raw["patterns"] = set(raw.get("patterns") or ()) | practice.recorded_patterns(db)
    sig = practice.signature(raw)
    costs = costs or sig["cost_vector"] or config.load(db).config.cost_vector
    used = set()
    seen = outcomes(db, gap)
    while True:
        chosen = _choose(db, gap, prior, seen, left - out["spent"], True, PLAN_MOST - out["spent"])
        kind = chosen["word"]
        ran = [k for k, *_ in out["experiments"]]
        if kind is None or (kind != "environment" and kind in ran) or len(ran) >= MOST:
            break
        leader = max(chosen["odds"], key=chosen["odds"].get)
        if stop is not None and stop():
            raise candidate.Interrupted(out["spent"])
        if kind == "replay":
            result = run_replay(db, gap)
        elif kind == "environment":
            try:
                result = run_environment(db, gap, sig, seed, costs, horizon=horizon, again=ran.count("environment"),
                                         used=used, stop=stop)
            except candidate.Interrupted as cut:
                raise candidate.Interrupted(out["spent"] + cut.decisions) from None
        else:
            result = run_local_rl(db, gap, sig, seed, costs, horizon=horizon, used=used)
        out["experiments"].append((kind, result, predicted(leader, kind), costs))
        out["spent"] += result["decisions"]
        out["updates"] += result.get("updates", 0)
        seen = seen + [(kind, result["control"] if kind == "local_rl" or result["control"] in SHAPES else "none")]
    final = _choose(db, gap, prior, seen, left - out["spent"], False)
    post = out["odds"] = final["odds"]
    leader = max(post, key=post.get)
    if final["stop"] == "held":
        out["no_change"] = leader
    else:
        out["starts"] = [(label, list(SHAPES[label])) for label in _shaped(db, gap, prior)
                         if post[label] >= REFUTE and label not in UNOFFERED]
    return out


def write(db, gap, planned, now) -> list:
    """Write what plan() computed, inside the caller's transaction: the hypotheses (when the gap has none), each
    experiment (planned with its prediction, run, finished with its cost and result) and the hypotheses' moves: one
    under REFUTE refuted; at a `no_change`, the held one held and the others dropped; on generic practice none moves.
    Returns the experiments' ids."""
    ensure(db, gap, now)
    ids = []
    for kind, result, guess, costs in planned["experiments"]:
        design = {"seed": result["seed"], "variants": result["variants"], "worlds": len(result["variants"]),
                  "cost_vector": costs.lower(), "prediction": {"control": guess}}
        eid = record.add_experiment(db, gap, kind=kind, execution="test_time_rl" if kind == "local_rl" else "search",
                                    design=design, verifier="verify-v1",
                                    budget={"decisions": int(result["decisions"])}, now=now)
        record.start_experiment(db, eid, now)
        ids.append(eid)
        body = {"control": result["control"], "gain": result["figures"], "n": len(result["variants"])}
        if "baseline" in result:
            body |= {"baseline": result["baseline"], "defer_everything": result["defer"]}
        record.finish_experiment(db, eid, cost={"decisions": int(result["decisions"]),
                                                "updates": int(result.get("updates", 0))},
                                 result=body, result_word="as_predicted" if result["control"] == guess
                                 else "not_as_predicted", now=now)
    if planned.get("generic"):
        return ids
    post = odds(db, gap)
    held = planned["no_change"]
    for hid, label, status, _ in rows_of(db, gap):
        if status != "open":
            continue
        if held is not None:
            record.move_hypothesis(db, hid, "open", "held" if label == held else "dropped", now,
                                   posterior=round(post.get(label, 0.0), 6))
        elif post.get(label, 1.0) < REFUTE:
            record.move_hypothesis(db, hid, "open", "refuted", now, posterior=round(post[label], 6))
    return ids


def starts(db, gap) -> list:
    """[(label, numbers)] the night's search adds to its starts: the shapes of the gap's explanations still open or
    held, in the table's order (the same list in every slice of one search: only experiments before it move them),
    UNOFFERED's left out (the search is called with these at practice `own` only; at generic none is offered)."""
    return [(label, list(SHAPES[label])) for _, label, status, _ in rows_of(db, gap)
            if label in SHAPES and label not in UNOFFERED and status in ("open", "held")]


def figures(db, gap, label, posterior) -> dict:
    """The gap's figures (record.GAP_FIGURES) when explanation `label` is held: those it holds (all 0 when its next
    values hold none) with the held explanation's odds under its own key, so the owner reads why it closed."""
    text = db.execute("SELECT next_values FROM learning_gaps WHERE id=?", (gap,)).fetchone()[0]
    out = record.gap_figures(text) or dict.fromkeys(record.GAP_FIGURES, 0)
    return out | ({label: round(float(posterior), 6)} if label in record.GAP_FIGURES else {})


def reason(label) -> str | None:
    """The plain sentence of a `no_change` reached by explanation `label`, None for a shape."""
    return REASONS.get(label)


# ---- the curriculum -------------------------------------------------------------------------------------------------------------

def _structure(env) -> tuple:
    d = env["design"]
    return (d["factor"], d["structure"], d["reference"])


def curriculum(pool, results, n, *, shares=None, tried=(), assistance=ASSISTANCE, seed=0) -> list:
    """`n` practice variants from `pool` (environments) by the current policy's `results` on them (its utility per
    decision on each, the same order; success is a utility above 0), by `shares` (SHARES' keys; defaults SHARES):
      boundary      structures (factor, structure, reference condition) whose success share lies within BOUNDARY
      replay        mastered structures (success above BOUNDARY's top)
      inconsistent  drawn with weight the structure's variance of utility
      split         a persistent failure (success under BOUNDARY's bottom) split by factor: variants whose structure
                    differs from a failing one in exactly one of its three parts
      untried       structures not in `tried`
    A share with no variant to take gives its places to the next in CURRICULUM's order (then to any not yet taken).
    Each variant chosen is assisted (the free reference on its onset's next day) with probability `assistance` x
    (1 - the success share of its structure): withdrawn as success rises. Returns [(env, tag, assist day or None)]."""
    shares = dict(SHARES if shares is None else shares)
    if set(shares) != set(CURRICULUM) or any(v < 0 for v in shares.values()) or sum(shares.values()) <= 0:
        raise ValueError("the curriculum's shares are " + ", ".join(CURRICULUM) + ", none below 0")
    if len(results) != len(pool) or n > len(pool):
        raise ValueError("a result per variant of the pool, and no more variants asked than it holds")
    rng = np.random.default_rng([int(seed), 7])
    groups = {}
    for i, env in enumerate(pool):
        groups.setdefault(_structure(env), []).append(i)
    success = {k: sum(results[i] > 0 for i in v) / len(v) for k, v in groups.items()}
    spread = {k: float(np.var([results[i] for i in v])) for k, v in groups.items()}
    low, high = BOUNDARY
    failing = [k for k, s in success.items() if s < low]
    near = {
        "boundary": [i for k, v in groups.items() if low <= success[k] <= high for i in v],
        "replay": [i for k, v in groups.items() if success[k] > high for i in v],
        "inconsistent": sorted(range(len(pool)), key=lambda i: -spread[_structure(pool[i])]),
        "split": [i for k, v in groups.items() for i in v
                  if any(sum(a != b for a, b in zip(k, f)) == 1 for f in failing)],
        "untried": [i for k, v in groups.items() if k not in set(map(tuple, tried)) for i in v],
    }
    total = sum(shares.values())
    places = {k: int(math.floor(n * shares[k] / total)) for k in CURRICULUM}
    for k in CURRICULUM[:n - sum(places.values())]:
        places[k] += 1
    chosen, out = set(), []
    carry = 0
    for tag in CURRICULUM:
        want = places[tag] + carry
        take = [i for i in near[tag] if i not in chosen][:want] if tag == "inconsistent" else \
            [i for i in rng.permutation(near[tag]).tolist() if i not in chosen][:want]
        for i in take:
            chosen.add(i)
            out.append((i, tag))
        carry = want - len(take)
    rest = [i for i in range(len(pool)) if i not in chosen]
    for i in rest[:n - len(out)]:
        out.append((i, "untried"))
    picked = []
    for i, tag in out:
        env = pool[i]
        onset = env["design"]["onset"]
        p = assistance * (1 - success[_structure(env)])
        assist = None if onset is None or rng.uniform() >= p else min(env["design"]["horizon"], onset + 1)
        picked.append((env, tag, assist))
    return picked


__all__ = ["BUILDING", "CURRICULUM", "FEW", "FLOOR", "HOLD", "KINDS", "PRE_SHARE", "PRIOR", "QUALITY", "REASONS",
           "REFUTE", "SHAPES", "SHARES", "STRICT", "TABLE", "UNOFFERED", "WORDS", "curriculum", "ensure", "figures", "information",
           "labels", "likelihood", "next_experiment", "odds", "outcomes", "plan", "reason", "rows_of", "starts",
           "write"]
