"""Executive selection (PREDICTIVE spec 1.1, AM8; directive section 3, "Select among these behaviors at each meaningful
decision"): which behaviour decides at a decision point, and the decision itself, both pure.

`choose(context) -> Route(kind, why)`, kind one of relations.ROUTES, `why` a tuple of WHY words (no free text). The
rules, in order:
1. `existing` when the route would endanger the verification budget (remaining - extra_cost < reserve:
   `reserve_endangered`);
2. `reflex` when an approved reflex applies and no learned exception or revocation holds for this context
   (`approved_reflex_applies`; otherwise `reflex_exception` / `reflex_revoked` is noted and the rules go on);
3. `intuition` when its estimate is supported (`intuition_supported`) and neither do candidates disagree nor are the
   consequences significant (a write pending or uncertain);
4. `deliberate` when candidates disagree (`candidates_disagree`), consequences are significant
   (`significant_consequence`) or the situation is unfamiliar (`unfamiliar`: intuition abstained, `intuition_abstained`,
   or has no estimate, `no_estimate`), provided something learned can be deliberated with (`deliberable`: a supported
   world or critic estimate for an allowed option; otherwise `nothing_learned`);
5. `existing` otherwise (`no_trigger`).
choose is called at AM8's four action decision points only (relations.ACTION_POINTS); the point is not a rule of its
own, the caller's flags carry what differs between points.

`decide(...)` composes the fixed priorities (instinct.py), choose, intuition (the allowed choice with the lowest
supported critic estimate at this decision point) and deliberation (deliberate.py, seeded in intuition's order) into one choice. The fixed
priorities always apply, learned state or not: an inhibited choice is never chosen, and when the existing policy's
choice is inhibited the first instinct recommendation's choice stands in for it (when the priorities leave no allowed
choice at all, the existing choice is returned on route `existing`, `reserve_endangered`: the existing loop's own
budget stop then applies). With empty estimators decide is the
existing policy under the fixed priorities: store.replay(decision_id, learned=False) re-runs a stored decision that
way. The decision counts its estimator reads (`evaluations`): the cost of deciding how much to think.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from . import deliberate as deliberation
from . import instinct, relations
from .estimate import Estimate

REFLEX_STATES = ("none", "learned_exception", "revoked")
WHY = ("approved_reflex_applies", "candidates_disagree", "deliberable", "intuition_abstained", "intuition_supported",
       "no_estimate", "no_trigger", "nothing_learned", "reflex_exception", "reflex_revoked", "reserve_endangered",
       "significant_consequence", "unfamiliar")


@dataclass(frozen=True)
class Context:
    """What choose reads at a decision point (module docstring)."""
    point: str
    budget_remaining: float
    verify_reserve: float = 0.0
    extra_cost: float = 0.0
    reflex_applies: bool = False
    reflex_state: str = "none"
    intuition: Estimate | None = None
    candidates_disagree: bool = False
    significant: bool = False
    deliberable: bool = False

    def __post_init__(self):
        relations.check_word(self.point, relations.ACTION_POINTS, "decision point")
        relations.check_word(self.reflex_state, REFLEX_STATES, "reflex state")
        for name in ("budget_remaining", "verify_reserve", "extra_cost"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or math.isnan(value):
                raise ValueError(f"{name} must be a number")
        for name in ("reflex_applies", "candidates_disagree", "significant", "deliberable"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name} is True or False")
        if self.intuition is not None and not isinstance(self.intuition, Estimate):
            raise ValueError("intuition is an Estimate or None")


@dataclass(frozen=True)
class Route:
    """The behaviour that decides (relations.ROUTES) and why (WHY words, in the order the rules noted them)."""
    kind: str
    why: tuple


def choose(context: Context) -> Route:
    """The route at a decision point by the rules of the module docstring."""
    if context.budget_remaining - context.extra_cost < context.verify_reserve:
        return Route("existing", ("reserve_endangered",))
    why = []
    if context.reflex_applies:
        if context.reflex_state == "none":
            return Route("reflex", ("approved_reflex_applies",))
        why.append("reflex_exception" if context.reflex_state == "learned_exception" else "reflex_revoked")
    familiar = context.intuition is not None and not context.intuition.abstained
    why.append("intuition_supported" if familiar else "no_estimate" if context.intuition is None
               else "intuition_abstained")
    if familiar and not context.candidates_disagree and not context.significant:
        return Route("intuition", tuple(why))
    triggers = [w for w, on in (("candidates_disagree", context.candidates_disagree),
                                ("significant_consequence", context.significant), ("unfamiliar", not familiar)) if on]
    if triggers:
        if context.deliberable:
            return Route("deliberate", tuple(why + triggers + ["deliberable"]))
        return Route("existing", tuple(why + triggers + ["nothing_learned"]))
    return Route("existing", tuple(why + ["no_trigger"]))


@dataclass(frozen=True)
class Decision:
    """A decision: the route, the choice, the fixed priorities' recommendations, the deliberation (None unless the
    route was deliberate), intuition's order of the permitted choices, and the estimator reads it took."""
    route: Route
    choice: str
    recommendations: tuple
    deliberation: deliberation.Deliberation | None
    intuition_order: tuple
    evaluations: int


def decide(point: str, cues: relations.Cues, allowed, existing: str, *, world, critic, now: float,
           budget_remaining: float, verify_reserve: float = 0.0, reflex_applies: bool = False,
           reflex_state: str = "none", candidates_disagree: bool = False, write_uncertain: bool = False) -> Decision:
    """One decision at an action decision point (module docstring). `existing`: what the existing policy would choose
    (one of `allowed`). `world`, `critic`: estimate.World and estimate.Critic (empty ones: nothing learned)."""
    allowed = tuple(relations.check_word(c, relations.CHOICES, "an allowed choice") for c in allowed)
    relations.check_word(existing, allowed, "the existing choice")
    if reflex_applies and "use_reflex" not in allowed:
        raise ValueError("a reflex that applies is an allowed choice")
    recs = instinct.recommend(point, cues, allowed, write_uncertain=write_uncertain,
                              budget_remaining=budget_remaining, verify_reserve=verify_reserve)
    permitted = instinct.permitted(allowed, recs)
    if not permitted:                         # the fixed priorities leave nothing: the existing policy's own stops
        return Decision(Route("existing", ("reserve_endangered",)), existing, recs, None, (), 0)
    reads = 0
    estimates = {}
    for c in permitted:
        reads += 1
        estimates[c] = critic.estimate(point, cues, c, now)
    supported = sorted((e.forecast, relations.CHOICES.index(c), c) for c, e in estimates.items()
                       if e is not None and not e.abstained)
    order = tuple(c for _, _, c in supported)
    if supported:
        intuition = estimates[order[0]]
    else:
        tried = [estimates[c] for c in permitted if estimates[c] is not None]
        intuition = tried[0] if tried else None
    known = bool(supported)
    for c in permitted:
        if known:
            break
        for effect in relations.EFFECTS:
            reads += 1
            e = world.estimate(cues, c, effect, now)
            if e is not None and not e.abstained:
                known = True
                break
    extra = instinct.STEP_BUDGET["use_reflex"] if reflex_applies else 0
    route = choose(Context(point, budget_remaining, verify_reserve, extra, reflex_applies, reflex_state, intuition,
                           candidates_disagree, write_uncertain, known))
    plan = None
    if route.kind == "reflex" and "use_reflex" in permitted:
        choice = "use_reflex"
    elif route.kind == "intuition":
        choice = order[0]
    elif route.kind == "deliberate":
        plan = deliberation.deliberate(point, cues, permitted, world=world, critic=critic, now=now, seed_order=order)
        reads += plan.evaluations
        choice = plan.best
    elif existing in permitted:
        choice = existing
    else:
        stand_in = [r.choice for r in recs if r.kind in ("check", "ask") and r.choice in permitted]
        choice = stand_in[0] if stand_in else permitted[0]
    return Decision(route, choice, recs, plan, order, reads)
