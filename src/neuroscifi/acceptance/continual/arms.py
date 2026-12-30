"""The copies of the registered comparisons, as data (registration, sections 10 and 11).

BASE is the integrated system in a scratch profile, written out whole. A copy is BASE with its registered switch turned,
and nothing else: `config` refuses a copy whose switch is not one its section registers, and `differences` compares two
whole configurations. The runner compares what the two profiles then really hold.

A copy that cannot be run as registered has `lacks`, the reason, and is reported with it; it is never replaced by
something like it. Copies of different sections with one configuration are one run (`key`).
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field

from .checkers.tree import canonical

ORIGINAL = "05ee925e0bea71fe1a6523bafbcc10a4656226c0"       # copy A, by registration section 11
NO_SWITCH = "the product has no switch for it"

BASE = {
    "source": "candidate",                                  # whose product code runs: candidate | original
    "model": "scripted",
    "clock": "injected",
    "sleep": {"enabled": True, "timezone": "UTC", "window": [23 * 60, 5 * 60]},
    "rest": {"enabled": True, "idle": True, "mode": "adaptive", "gap_minutes": 30, "min_gap_minutes": 15,
             "observe": True, "scripted": True, "trial_operations": 400, "research_tasks": 2, "method_changes": True},
    "ablate": [],                                           # what the product is told to leave out (Setup.ablate)
    "first_revision_only": False,                           # method_changes goes off once a version was adopted (copy D)
}


@dataclass(frozen=True)
class Arm:
    name: str
    switch: Mapping = field(default_factory=dict)           # {dotted name in BASE: value}
    lacks: str = ""


@dataclass(frozen=True)
class Study:
    switches: tuple[str, ...]                               # what the registration lets its copies differ in
    reference: str
    arms: tuple[Arm, ...]

    def arm(self, name: str) -> Arm:
        return next(a for a in self.arms if a.name == name)


STUDIES = {
    "10.1": Study(("rest.enabled", "sleep.enabled"), "neither", (
        Arm("neither", {"rest.enabled": False, "sleep.enabled": False}), Arm("rest_only", {"sleep.enabled": False}),
        Arm("sleep_only", {"rest.enabled": False}), Arm("both"))),
    "10.2": Study(("rest.mode",), "fixed_entry", (
        Arm("fixed_entry", {"rest.mode": "fixed"}), Arm("personal_entry"),
        Arm("personal_entry_and_selection", lacks=NO_SWITCH))),
    "10.3": Study(("ablate",), "reactive", (
        Arm("reactive", {"ablate": ["anticipation"]}), Arm("frequency", lacks=NO_SWITCH), Arm("project_aware"))),
    "10.4": Study(("ablate",), "full", (
        Arm("full"), Arm("no_outside_research", {"ablate": ["discovery"]}),
        Arm("no_learned_context", lacks=NO_SWITCH))),
    "10.5": Study(("ablate",), "no_learned_skills", (
        # (both words: with the first alone a combined skill still carries a request)
        Arm("no_learned_skills", {"ablate": ["composites", "typed_skills"]}), Arm("direct_reuse", lacks=NO_SWITCH),
        Arm("single_skill", {"ablate": ["composites"]}), Arm("full_composition"))),
    "11": Study(("source", "rest.method_changes", "first_revision_only"), "B", (
        Arm("A", {"source": "original"}), Arm("B", {"rest.method_changes": False}), Arm("C"),
        Arm("D", {"first_revision_only": True}))),
}


def config(section: str, name: str) -> dict:
    """The whole configuration of a copy that can be run."""
    study = STUDIES[section]
    arm = study.arm(name)
    if arm.lacks:
        raise ValueError(f"{section} {name} cannot be run: {arm.lacks}")
    if not set(arm.switch) <= set(study.switches):
        raise ValueError(f"{section} {name} differs in something its section does not register")
    return turned(BASE, arm.switch)


def turned(base: Mapping, switch: Mapping) -> dict:
    out = json.loads(json.dumps(base))
    for name, value in switch.items():
        *path, last = name.split(".")
        at = out
        for part in path:
            at = at[part]
        if last not in at:
            raise ValueError(f"no such setting: {name}")
        at[last] = value
    return out


def without(config_: Mapping, lineage: str) -> dict:
    """The same copy with one contributing skill removed (section 10.5)."""
    return turned(config_, {"ablate": sorted({*config_["ablate"], lineage})})


def frozen(config_: Mapping) -> dict:
    """The same copy with its ways of learning held as they are: how a snapshot is assessed (section 11)."""
    return turned(config_, {"rest.method_changes": False})


def flat(value, name: str = "") -> dict:
    """{dotted name: value} of nested settings; a list is one value."""
    if not isinstance(value, Mapping):
        return {name: value}
    return {k: v for part, inner in value.items() for k, v in flat(inner, f"{name}.{part}" if name else part).items()}


def differences(one: Mapping, other: Mapping) -> set[str]:
    a, b = flat(one), flat(other)
    missing = object()
    return {k for k in a.keys() | b.keys() if a.get(k, missing) != b.get(k, missing)}


def key(config_: Mapping) -> str:
    return canonical(config_)[:16]


__all__ = ["Arm", "BASE", "NO_SWITCH", "ORIGINAL", "STUDIES", "Study", "config", "differences", "flat", "frozen", "key",
           "turned", "without"]
