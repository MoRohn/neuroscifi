"""Bounded deliberation over the allowed options (PREDICTIVE spec 1.1; directive section 3, "Deliberation resolves
genuine uncertainty"): a one-step lookahead, no randomness, no model call.

Options are considered in intuition's order (`seed_order`), then the remaining allowed choices in relations.CHOICES
order, at most `max_options` (MAX_OPTIONS) of them; `ask` and `defer` are always among them when allowed (the cap
leaves room for them). For each option c in situation `cues`:

    expected(c)  = immediate(c) + horizon(c)
    horizon(c)   = sum over successors s' of P(s' | cues, c) * V(s')         for every c but `finish`
    V(s')        = min over the allowed follow-up choices c' of critic(point, s', c')
    horizon(finish) = critic(point, cues, finish)                            (nothing follows a finish)
    horizon(c)   = critic(point, cues, c)    for c whose world forecasts abstain (UNKNOWN_COST when it abstains too)

The successors are the next observable change the world model forecasts: whether the target changed (the
acknowledgement is then no longer the only evidence: `acknowledged_only` out, `information_gained` in) and whether a
contradiction appeared (`contradiction` in), taken as independent: four successors weighted by the product of the two
world forecasts. The critic is keyed by the decision point as well as the situation (the cost of a choice at
after_write is not its cost at before_retry), and is added exactly once per option: where the world forecasts the
successors, the critic prices only what lies beyond them (the successors' values), never critic(point, cues, c)
itself, which holds the step this lookahead prices. Where the world abstains for option c (reason `world_abstained`)
there are no successors to price, so c's horizon is c's OWN critic estimate for this point and situation (the cost
its own past consequences measured; not the best of the other choices'), UNKNOWN_COST when that abstains too (reason
`critic_abstained`); likewise a successor no supported critic estimate prices costs UNKNOWN_COST. IMMEDIATE_COST is in the critic's
unit (estimate.critic_cost, 0..1).

The result ranks the options by expected cost (lower first; ties in consideration order) with their figures and
reasons, and counts the estimator reads (`evaluations`): the deliberation's own cost is measurable.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import relations

MAX_OPTIONS = 6
ALWAYS = ("ask", "defer")
UNKNOWN_COST = 0.5
IMMEDIATE_COST = {"ask": 0.15, "defer": 0.25, "finish": 0.0, "fresh_read": 0.03, "other_view": 0.03,
                  "repeat_acknowledgement": 0.05, "retry": 0.1, "seek_separating_observation": 0.03,
                  "use_reflex": 0.02}
REASONS = ("always_offered", "critic_abstained", "seeded", "world_abstained")


@dataclass(frozen=True)
class Option:
    """One considered option: the choice, its expected cost (immediate + horizon), the two parts, and the reason
    words."""
    choice: str
    expected_cost: float
    immediate_cost: float
    horizon_cost: float
    reasons: tuple


@dataclass(frozen=True)
class Deliberation:
    """The options ranked (lowest expected cost first), how many estimator reads it took, how many allowed choices
    were left out by the cap."""
    options: tuple
    evaluations: int
    capped: int

    @property
    def best(self) -> str | None:
        return self.options[0].choice if self.options else None


def _considered(allowed, seed_order, max_options):
    seeded = [c for c in dict.fromkeys(seed_order) if c in allowed]
    candidates = seeded + [c for c in relations.CHOICES if c in allowed and c not in seeded]
    always = [c for c in ALWAYS if c in allowed]
    picked = set([c for c in candidates if c not in always][:max(max_options - len(always), 0)]) | set(always)
    order = [c for c in candidates if c in picked]
    return order, len(candidates) - len(order)


def _successors(cues, p_changed, p_contra):
    changed = cues.minus("acknowledged_only").plus("information_gained")
    out = []
    for c_on, pc in ((True, p_changed), (False, 1 - p_changed)):
        for k_on, pk in ((True, p_contra), (False, 1 - p_contra)):
            weight = pc * pk
            if weight > 0:
                base = changed if c_on else cues
                out.append((weight, base.plus("contradiction") if k_on else base))
    return out


def deliberate(point: str, cues: relations.Cues, allowed, *, world, critic, now: float, seed_order=(),
               max_options: int = MAX_OPTIONS) -> Deliberation:
    """The bounded one-step lookahead of the module docstring. `world`, `critic`: estimate.World and estimate.Critic
    (their estimates that abstain are not used)."""
    relations.check_word(point, relations.DECISION_POINTS, "decision point")
    if not isinstance(cues, relations.Cues):
        raise ValueError("cues are a Cues value")
    allowed = tuple(relations.check_word(c, relations.CHOICES, "an allowed choice") for c in allowed)
    if not allowed:
        raise ValueError("at least one allowed option")
    if isinstance(max_options, bool) or not isinstance(max_options, int) or max_options < 1:
        raise ValueError("max_options is a whole number >= 1")
    order, capped = _considered(allowed, seed_order, max_options)
    reads = 0
    values = {}

    def value(state):
        nonlocal reads
        if state.text() in values:
            return values[state.text()]
        best = None
        for follow in allowed:
            reads += 1
            e = critic.estimate(point, state, follow, now)
            if e is not None and not e.abstained and (best is None or e.forecast < best):
                best = e.forecast
        values[state.text()] = best
        return best

    def forecast(choice, effect):
        nonlocal reads
        reads += 1
        e = world.estimate(cues, choice, effect, now)
        return None if e is None or e.abstained else e.forecast

    options = []
    for rank, choice in enumerate(order):
        reasons = set()
        if choice in seed_order:
            reasons.add("seeded")
        if choice in ALWAYS:
            reasons.add("always_offered")
        own = choice == "finish"
        if not own:
            p_changed, p_contra = forecast(choice, "target_changed"), forecast(choice, "contradiction_appeared")
            if p_changed is None or p_contra is None:
                reasons.add("world_abstained")
                own = True
        if own:
            reads += 1
            e = critic.estimate(point, cues, choice, now)
            if e is None or e.abstained:
                horizon = UNKNOWN_COST
                reasons.add("critic_abstained")
            else:
                horizon = e.forecast
        else:
            successors = _successors(cues, p_changed, p_contra)
            horizon = 0.0
            for weight, state in successors:
                v = value(state)
                if v is None:
                    v = UNKNOWN_COST
                    reasons.add("critic_abstained")
                horizon += weight * v
        immediate = IMMEDIATE_COST[choice]
        options.append((immediate + horizon, rank, Option(choice, immediate + horizon, immediate, horizon,
                                                          tuple(sorted(reasons)))))
    options.sort(key=lambda o: (o[0], o[1]))
    return Deliberation(tuple(o for _, _, o in options), reads, capped)
