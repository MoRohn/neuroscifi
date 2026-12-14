"""Which available observation would most change what I should do next (PREDICTIVE spec 1.1; directive section 3,
"expected reduction in decision error per unit of cost").

The caller states competing explanations (hypotheses, with prior probabilities), what each explanation implies should
be done (`best`: hypothesis -> action; by default the action is to act on that hypothesis, so a wrong action is a wrong
identification), optionally a loss matrix (`loss`: (action, hypothesis) -> loss >= 0), and the observations it may make,
each with a cost and, per hypothesis, a distribution over the observation's outcomes.

    decision error now          E0  = min_a sum_h p(h) L(a, h)
    decision error after o      E_o = sum_y min_a sum_h p(h) q_h(y) L(a, h)     (choose the best action per outcome y)
    score of o                  (E0 - E_o) / cost(o)

with L(a, h) = 0 when a is best[h], else 1, unless a loss matrix is given. E_o <= E0 always, so a score is never
negative. The arithmetic is exact (fractions.Fraction of the floats handed in), so:
- an observation whose outcome distribution is the same under every hypothesis (another acknowledgement when either
  explanation predicts one) scores exactly 0;
- an observation that separates the hypotheses perfectly scores exactly E0 / cost;
- relabelling an observation's outcomes (consistently across hypotheses) changes nothing.

Calibration. A likelihood learned from counts carries its support (`Observation.support`, per hypothesis). When any
support is below the floor (estimate.MIN_SUPPORT by default) the ranking ABSTAINS, with reason words, and the caller
falls back to its existing policy: a sparse table supplies no calibration. A likelihood the adapter states as a fixed
rule of its domain (support None: "either explanation predicts the same acknowledgement") is used as stated, and the
ranking says so (`rule_likelihoods`).
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import math

MIN_SUPPORT = 5
REASONS = ("no_observations", "rule_likelihoods", "thin_support")


@dataclass(frozen=True)
class Observation:
    """An observation that may be made: a name, a cost (> 0, any unit, the same for every observation ranked
    together), {hypothesis: {outcome: probability or weight}} and optionally {hypothesis: support} (None: the
    likelihoods are a stated rule, not counts)."""
    name: str
    cost: float
    likelihoods: dict
    support: dict | None = None


@dataclass(frozen=True)
class Scored:
    """One ranked observation: its score (gain / cost), the expected reduction in decision error (gain), its cost and
    the expected decision error after it."""
    name: str
    score: float
    gain: float
    cost: float
    error_after: float


@dataclass(frozen=True)
class Ranking:
    """The observations by score (highest first; ties by lower cost, then name), the action best under the prior
    (`decision`), the decision error now (`prior_error`), and whether the ranking abstained, with its reason words. An
    abstained ranking holds no scores: the caller keeps its existing policy."""
    scored: tuple
    decision: str
    prior_error: float
    abstain: bool
    reasons: tuple


def _exact(value, what) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{what} must be a finite number >= 0")
    return Fraction(value)


def _loss_table(hypotheses, best, loss):
    if loss is None:
        best = {h: h for h in hypotheses} if best is None else dict(best)
        if set(best) != set(hypotheses):
            raise ValueError("best names an action for every hypothesis, and only those")
        actions = sorted(set(best.values()))
        return actions, {(a, h): Fraction(0 if best[h] == a else 1) for a in actions for h in hypotheses}
    actions = sorted({a for a, _ in loss})
    table = {(a, h): _exact(loss.get((a, h), math.nan), f"loss of {a!r} under {h!r}") for a in actions
             for h in hypotheses}
    return actions, table


def _error(weights, actions, table):
    """min over actions of sum_h weights[h] L(a, h), and the action reaching it (first by name on a tie)."""
    best_action, best = None, None
    for a in actions:
        value = sum((w * table[(a, h)] for h, w in weights.items()), Fraction(0))
        if best is None or value < best:
            best_action, best = a, value
    return best, best_action


def rank(hypotheses: dict, observations, *, best: dict | None = None, loss: dict | None = None,
         floor: float = MIN_SUPPORT) -> Ranking:
    """Rank `observations` by expected reduction in decision error per unit of cost (module docstring). `hypotheses`:
    {name: prior} (normalised here; at least two with weight). ValueError for malformed input."""
    if not isinstance(hypotheses, dict) or len(hypotheses) < 2:
        raise ValueError("at least two hypotheses")
    priors = {h: _exact(p, f"prior of {h!r}") for h, p in hypotheses.items()}
    total = sum(priors.values(), Fraction(0))
    if total == 0:
        raise ValueError("the priors sum to zero")
    priors = {h: p / total for h, p in priors.items()}
    actions, table = _loss_table(hypotheses, best, loss)
    prior_error, decision = _error(priors, actions, table)
    reasons = []
    if not observations:
        reasons.append("no_observations")
    thin = False
    for o in observations:
        if not isinstance(o, Observation):
            raise ValueError("observations are Observation values")
        if set(o.likelihoods) != set(hypotheses):
            raise ValueError(f"{o.name}: a distribution for every hypothesis, and only those")
        if o.support is None:
            if "rule_likelihoods" not in reasons:
                reasons.append("rule_likelihoods")
        else:
            if set(o.support) != set(hypotheses):
                raise ValueError(f"{o.name}: a support for every hypothesis")
            thin |= any(_exact(o.support[h], "support") < Fraction(floor) for h in hypotheses)
    if thin:
        reasons.append("thin_support")
    if thin or not observations:
        return Ranking((), decision, float(prior_error), True, tuple(sorted(reasons)))
    scored = []
    for o in observations:
        cost = _exact(o.cost, f"cost of {o.name}")
        if cost == 0:
            raise ValueError(f"cost of {o.name} must be > 0")
        outcomes = sorted({y for dist in o.likelihoods.values() for y in dist}, key=repr)
        joint = {}
        for h in hypotheses:
            dist = {y: _exact(v, f"likelihood of {y!r} under {h!r}") for y, v in o.likelihoods[h].items()}
            mass = sum(dist.values(), Fraction(0))
            if mass == 0:
                raise ValueError(f"{o.name}: the distribution under {h!r} is empty")
            for y in outcomes:
                joint[(h, y)] = priors[h] * dist.get(y, Fraction(0)) / mass
        after = sum((_error({h: joint[(h, y)] for h in hypotheses}, actions, table)[0] for y in outcomes),
                    Fraction(0))
        gain = prior_error - after
        scored.append(Scored(o.name, float(gain / cost), float(gain), float(cost), float(after)))
    scored.sort(key=lambda s: (-s.score, s.cost, s.name))
    return Ranking(tuple(scored), decision, float(prior_error), False, tuple(sorted(reasons)))
