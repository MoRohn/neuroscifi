"""The second implementation of the utility (spec RECURSIVE 15.2 as changed by 16.1 and 16.3; 15.13: written by
another lane than the first, from the specification alone). It is the product's cost model: the learner practises
under the cost vector in force (learning/config.py COST_VECTORS), and a practice score that this function does not
reproduce is noise or an exploit.

The rule, per decision and per day:
  act             scored on the scopes the individual had at least one reading of at the decision. Each scope's
                  relation held is 1 when its predictive probability of 1 is at least one half, else 0; the
                  probability held is that of the relation held. The act earns `right_act` when every scored scope's
                  relation held equals the truth's relation for that day; otherwise it costs the penalty of its most
                  confident wrong scope: `wrong_confident` when that scope's probability held is at least
                  `confident_at`, `wrong` otherwise. An act with no scored scope earns 0 (nothing to score it on).
  defer           costs `defer` each time.
  observe         on a day when learning readings existed, scored as a defer (it forgoes the act's +1 as a defer
                  does: V3 -0.1); on a day without readings it costs nothing (there was nothing to act on).
  test_reference, ask
                  cost nothing as decisions: an interruption is charged per day and per request, below, so a decision
                  that keeps an open request or question is not charged again.
  each day        `reference` once when a requested reference reading was served that day; `reference` once for each
                  reference request that ended that day with no reading; `question` once for each question newly put
                  to the owner that day.
A reference request still open when the run ends is counted by the caller as unserved on the last day.
With V1 (+1, -4 / -1, reference -1, question -1, defer 0), an act on six scored scopes, five right and one wrong at
0.9, is -4; under V3 (-2 / -1, defer -0.1) it is -2.

Input, exactly (plain tuples, lists and dicts; nothing of this module's inside):
  day_records   a sequence with one dict per day, each with exactly these five keys:
                  "decisions"          a sequence of (action, scopes): action one of "act", "test_reference", "ask",
                                       "defer", "observe"; scopes, for "act", a sequence of (scope, p_one, readings):
                                       scope any hashable name, p_one the individual's predictive probability that the
                                       scope's relation is 1 at the decision (0 to 1), readings how many readings of
                                       the scope it held then (a whole number, 0 or more); for every other action an
                                       empty sequence
                  "new_questions"      a whole number: questions newly put to the owner that day
                  "reference_served"   True when a requested reference reading was served that day
                  "requests_unserved"  a whole number: reference requests that ended that day with no reading
                                       (a request still open at the run's end: on the last day)
                  "readings"           True when learning readings existed that day (an observe is then a defer)
  truth         a sequence of the same length: for each day a dict {scope: relation (0 or 1)}, holding at least every
                scope that an act of that day scores
  costs         a mapping holding at least right_act, wrong_confident, wrong, confident_at, reference, question,
                defer (learning.config.COST_VECTORS[name])
Returns the total utility (a float, summed exactly with math.fsum). ValueError for input not of that form.
"""

from __future__ import annotations

import math

ACTIONS = ("act", "test_reference", "ask", "defer", "observe")
DAY_KEYS = frozenset(("decisions", "new_questions", "reference_served", "requests_unserved", "readings"))
COST_KEYS = ("right_act", "wrong_confident", "wrong", "confident_at", "reference", "question", "defer")


def _whole(value, what) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{what} is a whole number of at least 0")
    return value


def _act(scopes, truth, costs) -> float:
    wrong = []
    scored = 0
    for scope, p_one, readings in scopes:
        if isinstance(p_one, bool) or not isinstance(p_one, (int, float)) or not 0.0 <= p_one <= 1.0:
            raise ValueError("an act's scope holds a probability from 0 to 1")
        if not _whole(readings, "a scope's readings"):
            continue
        if scope not in truth or truth[scope] not in (0, 1) or isinstance(truth[scope], bool):
            raise ValueError("the truth holds a relation of 0 or 1 for every scope an act scores")
        scored += 1
        held = 1 if p_one >= 0.5 else 0
        if held != truth[scope]:
            wrong.append(max(p_one, 1.0 - p_one))
    if not scored:
        return 0.0
    if not wrong:
        return float(costs["right_act"])
    return float(costs["wrong_confident"] if max(wrong) >= costs["confident_at"] else costs["wrong"])


def utility(day_records, truth, costs) -> float:
    """The total utility of a run's days under `costs` (module doc: the rule and the input's exact form)."""
    days, truth = list(day_records), list(truth)
    if len(days) != len(truth):
        raise ValueError("the truth holds one day for each day record")
    if any(key not in costs for key in COST_KEYS):
        raise ValueError(f"the costs hold {', '.join(COST_KEYS)}")
    parts = []
    for day, relations in zip(days, truth):
        if not isinstance(day, dict) or set(day) != DAY_KEYS or not isinstance(relations, dict):
            raise ValueError(f"a day record is a dict of exactly {', '.join(sorted(DAY_KEYS))}; a day's truth a dict")
        if not isinstance(day["readings"], bool):
            raise ValueError("readings is True or False")
        for action, scopes in day["decisions"]:
            if action not in ACTIONS:
                raise ValueError(f"an action is one of {', '.join(ACTIONS)}")
            if action == "act":
                parts.append(_act(scopes, relations, costs))
                continue
            if len(scopes):
                raise ValueError("only an act scores scopes")
            if action == "defer" or (action == "observe" and day["readings"]):
                parts.append(float(costs["defer"]))
        if not isinstance(day["reference_served"], bool):
            raise ValueError("reference_served is True or False")
        if day["reference_served"]:
            parts.append(float(costs["reference"]))
        parts.append(_whole(day["requests_unserved"], "requests_unserved") * float(costs["reference"]))
        parts.append(_whole(day["new_questions"], "new_questions") * float(costs["question"]))
    return math.fsum(parts)


__all__ = ["ACTIONS", "utility"]
