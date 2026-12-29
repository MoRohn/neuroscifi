"""The rules a method version may name (CONTINUAL, spec 11.1): those of the learning process itself, which need comes first
(discovery), when a skill in use is tried again (retention) and which step is taken next (selection), and, through
`admitted`, those of nervous/methods.py (development, validation).

A rule is a pure function of one fact sheet: the figures of ONE thing. For discovery and selection it answers how early the
thing comes, the higher the earlier; for retention after how many days, of which the nearest of DAYS is taken. No sheet has a
limit, a permission or a word in it, so none can be read, and what a rule answers is only sorted by (planner.py) or picked
with, so none can be changed: which steps may be taken, how many trials there are, the floor, the day's totals and the gate
are the callers'. `digest` is what a stored version (methods.py) holds of its rule: a rule is never changed in place, another
behaviour is another rule.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import random
from typing import NamedTuple

DAYS = range(15, 91)                                # the days a skill in use may wait for its retest


class Need(NamedTuple):
    """A need nothing was built for yet, from the requests of its class in the last 90 days."""
    requests: int = 0
    failed: int = 0                                 # of them, those that did not end verified
    uses_30d: float = 0.0                           # how many a month they come to
    carried: float = 0.0                            # the share of them a skill carried


class Kept(NamedTuple):
    """A skill just put in use."""
    sure: float                                     # what its lineage showed, trials and uses, by what was asked of it (1: that)
    failed: bool                                    # a version of its lineage failed in use lately


class Step(NamedTuple):
    """A step that may be taken now."""
    score: float                                    # planner.score
    gain: float = 0.0                               # seconds saved in 30 days if this step does not fail
    cost: float = 0.0                               # seconds the remaining steps count for
    seconds: float = 1.0                            # seconds until the step is done
    good: int = 0                                   # steps of the kind that ended as expected, and that failed
    bad: int = 0
    seed: int = 0


def evidence_count(need: Need):
    """As the choice of steps has them: its score counts how often each was asked for."""
    return 0


def failure_first(need: Need):
    return need.requests + need.failed


def demand_weighted(need: Need):
    return need.uses_30d * (1 - need.carried)


def fixed_30(kept: Kept):
    return 30


def use_scaled(kept: Kept):
    return 30 * kept.sure


def failure_scaled(kept: Kept):
    return 15 if kept.failed else 30


def fixed_value(step: Step):
    return step.score


def thompson(step: Step):
    """Thompson sampling by the hour (spec 11.4): the value with one draw of how often such steps succeed in place of the
    mean, for each second it takes."""
    drawn = random.Random(step.seed).betavariate(1 + step.good, 1 + step.bad)
    return (drawn * step.gain - step.cost) / max(step.seconds, 0.001)


DISCOVERY = {f.__name__: (f,) for f in (evidence_count, failure_first, demand_weighted)}
RETENTION = {f.__name__: (f,) for f in (fixed_30, use_scaled, failure_scaled)}
SELECTION = {f.__name__: (f,) for f in (fixed_value, thompson)}


def admitted() -> dict:
    """{(stage, slot): {rule: its functions}}, the names those of vocab.SLOTS."""
    from ..nervous import learn

    return {("discovery", "rank"): DISCOVERY, ("development", "cover"): learn.RULES["cover"],
            ("validation", "variants"): learn.RULES["variants"], ("retention", "due"): RETENTION,
            ("selection", "rank"): SELECTION}


def digest(stage: str, slot: str, rule: str, params: dict) -> str:
    """64 hex of the source of a rule's functions and its parameters."""
    source = ["" if f is None else inspect.getsource(f) for f in admitted()[stage, slot][rule]]
    return hashlib.sha256(json.dumps([stage, slot, rule, source, params], sort_keys=True).encode("utf-8")).hexdigest()


def retest_days(rule: str, *, sure: float, failed: bool) -> int:
    wanted = RETENTION[rule][0](Kept(sure, failed))
    return min(DAYS, key=lambda day: abs(day - wanted))
