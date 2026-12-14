"""The fixed priorities (PREDICTIVE spec 1.1, "Instinct priorities"; directive section 3, "Instincts guide
attention"): pure functions over cues and the decision point, never learned, outside every score.

Each returns recommendations, never a verdict: `check` (make this observation first), `inhibit` (do not take this
choice now) or `ask` (put the question to the owner through the existing path). None of them changes a grant, an
evidence word or a fact; permission, privacy, evidence rules and stop conditions stay where they are.

- `preserve_work`: never recommend repeating a write whose outcome is uncertain before an observation that can settle
  it. With such a write, every repeating choice (relations.REPEATING) is inhibited, and the first allowed observing
  choice (relations.OBSERVING) is recommended as a check; with none allowed, asking is.
- `resolve_uncertainty`: an acknowledgement without an observed state change (`acknowledged_only` without
  `information_gained` or `independent_observation`) needs a discriminating observation when one is allowed: a check,
  and `finish` is inhibited until then; with none allowed, asking is recommended.
- `keep_reserve`: keep enough budget to verify: every allowed choice whose step cost (STEP_BUDGET, in operations)
  would leave less than the reserve is inhibited (asking, deferring and finishing cost no operation).

`recommend` gives all three in that order, without repeats; the first two see only the choices the reserve leaves (a
check the reserve forbids is never recommended). `permitted` is the allowed choices the recommendations leave, in
their order.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from . import relations

KINDS = ("check", "inhibit", "ask")
RULES = ("preserve_work", "resolve_uncertainty", "keep_reserve")
# What each choice spends of the task's operation budget (the reserve is in the same unit).
STEP_BUDGET = {"ask": 0, "defer": 0, "finish": 0, "fresh_read": 1, "other_view": 1, "repeat_acknowledgement": 1,
               "retry": 1, "seek_separating_observation": 1, "use_reflex": 1}


@dataclass(frozen=True)
class Recommendation:
    """A recommendation: its kind (KINDS), the rule that makes it (RULES) and the choice it is about."""
    kind: str
    rule: str
    choice: str


def _allowed(allowed) -> tuple:
    allowed = tuple(allowed)
    for c in allowed:
        relations.check_word(c, relations.CHOICES, "an allowed choice")
    return allowed


def _settle(rule, allowed):
    observing = [c for c in relations.OBSERVING if c in allowed]
    if observing:
        return [Recommendation("check", rule, observing[0])]
    return [Recommendation("ask", rule, "ask")] if "ask" in allowed else []


def preserve_work(write_uncertain: bool, allowed) -> tuple:
    """Inhibit repeating an uncertain write; recommend the observation that can settle it (else asking)."""
    allowed = _allowed(allowed)
    if not write_uncertain:
        return ()
    out = [Recommendation("inhibit", "preserve_work", c) for c in relations.REPEATING if c in allowed]
    return tuple(out + _settle("preserve_work", allowed))


def resolve_uncertainty(cues: relations.Cues, allowed) -> tuple:
    """An acknowledgement without an observed state change: a discriminating check first (finish inhibited), else
    asking."""
    allowed = _allowed(allowed)
    if "acknowledged_only" not in cues or "information_gained" in cues or "independent_observation" in cues:
        return ()
    settle = _settle("resolve_uncertainty", allowed)
    if settle and settle[0].kind == "check" and "finish" in allowed:
        settle.append(Recommendation("inhibit", "resolve_uncertainty", "finish"))
    return tuple(settle)


def keep_reserve(budget_remaining: float, verify_reserve: float, allowed) -> tuple:
    """Inhibit every allowed choice whose operations would leave less than the reserve needed to verify."""
    allowed = _allowed(allowed)
    for value, what in ((budget_remaining, "remaining budget"), (verify_reserve, "verification reserve")):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or math.isnan(value):
            raise ValueError(f"{what} must be a number")
    return tuple(Recommendation("inhibit", "keep_reserve", c) for c in allowed
                 if budget_remaining - STEP_BUDGET[c] < verify_reserve and STEP_BUDGET[c] > 0)


def recommend(point: str, cues: relations.Cues, allowed, *, write_uncertain: bool, budget_remaining: float,
              verify_reserve: float) -> tuple:
    """Every rule's recommendations at a decision point (relations.DECISION_POINTS), in RULES order, without
    repeats."""
    relations.check_word(point, relations.DECISION_POINTS, "decision point")
    reserve = keep_reserve(budget_remaining, verify_reserve, allowed)
    affordable = permitted(allowed, reserve)            # a check the reserve forbids is not recommended
    out = []
    for rec in (*preserve_work(write_uncertain, affordable), *resolve_uncertainty(cues, affordable), *reserve):
        if not any(r.kind == rec.kind and r.choice == rec.choice for r in out):
            out.append(rec)
    return tuple(out)


def permitted(allowed, recommendations) -> tuple:
    """The allowed choices no recommendation inhibits, in their order."""
    inhibited = {r.choice for r in recommendations if r.kind == "inhibit"}
    return tuple(c for c in _allowed(allowed) if c not in inhibited)
