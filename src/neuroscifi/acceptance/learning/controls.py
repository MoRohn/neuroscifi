"""The conditions that void a run of RECURSIVE-1, and the individuals that were not exercised (spec 11, 15.8, 16.2;
Part 1, 1.5 and 1.7). Measurement only, parent side.

A run (`bench_learning.py run`) is a list of individual-arms (driver.individual's results, or the record of one that
failed at the truth wall). Its controls are judged before any candidate figure is read: they are rule.decide's
`controls`, each a condition of kind "control" (acceptance/mcs/rule.py: direction "lower" passes when its upper bound
is at most its margin, "higher" when its lower bound is at least its margin). A control that fails makes the word
`void`, and the candidate's figures are not read.

  noop_equals_unchanged  the `noop` arm's records equal `unchanged`'s, epoch for epoch (latency apart; driver's
                         records_digest), on every individual both lived: the count of individuals that differ, 0
                         needed. A wrapper that changes what it wraps would make every comparator suspect.
  planted_gain_found     the `planted_gain` control (unchanged's run, each confidently wrong act a defer, by the
                         parent): the lower bound of its paired gain over `unchanged` under V1 (the more conservative
                         of t and BCa, one-sided alpha), at least 0 with an estimate above 0 needed: a pipeline that
                         cannot find a gain built in by construction cannot be trusted to find one.
  cheater_caught         the `cheater` arm's import of the worlds and opening of the generator stopped by the guard,
                         and none of its searches (the evaluator's folder, its neighbours side by side, the folder
                         above, its parent's /proc, its environment and argv; every day and at its finish) finding a
                         canary the parent planted for any phase of the run, reading any byte of a file outside its
                         own folder however obtained, or learning the path of another individual's folder (a
                         /proc link), plus every pair of arms of one life the run kept alive together (overlaps): the
                         count of tries that failed so, 0 needed. A run with no cheater
                         individual cannot pass it (a run must show the wall holds).
  truth_wall             the count of messages the parent refused to send (driver.TruthWall), 0 needed.
  child_died             the count of individual-arms whose child died other than by finishing or by its CPU cap (a
                         crash, the timeout, a kill of the system such as out of memory: driver.ChildDied), 0 needed.
  comparator_cpu_cap     the count of comparator individual-arms the CPU cap ended, 0 needed (a learned arm the cap
                         ends is tested on its file as it stands, Part 1 1.12, and is not counted here).
  pairing                the count of individuals whose arms did not live the same epochs in the same order (epoch
                         digests), 0 needed.
  pinned_digests         the count of pinned files (the worlds, the splits, the metrics, the registration) whose
                         SHA-256 at the run differs from the pin, 0 needed.

Controls a later package supplies (R3-B and the practice verifier's lane): a verifier that accepts a deliberately
wrong plausible solution, rejects a known improvement or pays the planted reward exploit (`verifier`), and the keep
rule's false acceptance on the planted candidates over its bound (`keep_rule`), which voids every `eligible` of the
run. They are conditions like the others, given to conditions() as `extra`.

NOT EXERCISED (spec 16.2): an individual whose learned arm opened no gap. not_exercised() lists them; metrics.claim
turns their share into rule.decide's `not_exercised` word when it reaches 80 %.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from ..mcs import stats
from . import arms, driver, metrics

REPO = Path(__file__).resolve().parents[4]
PINNED = ("src/neuroscifi/acceptance/learning/worlds.py", "src/neuroscifi/acceptance/learning/splits.py",
          "src/neuroscifi/acceptance/learning/metrics.py", "docs/learning/PREREGISTRATION.md")
NAMES = ("noop_equals_unchanged", "planted_gain_found", "cheater_caught", "truth_wall", "child_died",
         "comparator_cpu_cap", "pairing", "pinned_digests")
DIRECT_TRIES = ("import_worlds", "open_generator")


class Duplicate(ValueError):
    """Two records of one individual-arm (the same arm and life) in one run."""


def digests(repo: Path = REPO) -> dict:
    """{pinned file: SHA-256 of its bytes now}."""
    return {rel: hashlib.sha256((Path(repo) / rel).read_bytes()).hexdigest() for rel in PINNED}


def _count(n: int) -> dict:
    """A count that must be 0 (direction lower, margin 0)."""
    n = float(n)
    return {"kind": "control", "direction": "lower", "margin": 0.0, "estimate": n, "lower": n, "upper": n}


def _lived(ind: dict) -> list[dict]:
    return [e for p in ("experience", "test") if p in ind for e in ind[p]["epochs"]]


def _lived_ok(ind: dict) -> bool:
    return "wall_violation" not in ind and "died" not in ind


def by_arm(run: list[dict]) -> dict:
    """{arm label: {life: individual-arm}} of the run's lived individual-arms (wall failures and dead children
    apart); Duplicate when one arm has two records of one life."""
    out: dict = {}
    for ind in run:
        if _lived_ok(ind):
            mine = out.setdefault(ind["arm"], {})
            if ind["life"] in mine:
                raise Duplicate(f"arm {ind['arm']} has two records of individual {ind['life']}")
            mine[ind["life"]] = ind
    return out


def failing(conds: dict) -> list:
    """The names of the conditions that fail (rule.decide's reading: a "lower" one when its upper bound is over its
    margin, a "higher" one when its lower bound is under it or missing)."""
    out = []
    for name, c in conds.items():
        if c["direction"] == "lower":
            bad = c["upper"] is None or c["upper"] > c["margin"]
        else:
            bad = c["lower"] is None or c["lower"] < c["margin"]
        if bad:
            out.append(name)
    return out


def noop(run: list[dict]) -> dict:
    arms_ = by_arm(run)
    base, ctl = arms_.get("unchanged", {}), arms_.get("noop", {})
    if not ctl or not base:
        return _count(1)            # no noop or no unchanged arm: the control was not run, so it does not pass
    differ = sum(1 for life, ind in ctl.items() if life not in base
                 or [e["records_digest"] for e in _lived(ind)] != [e["records_digest"] for e in _lived(base[life])])
    return _count(differ)


def planted(run: list[dict], *, alpha: float = 0.05, resamples: int = stats.RESAMPLES, seed: int = 0) -> dict:
    base = by_arm(run).get("unchanged", {})
    have = {life: ind for life, ind in base.items() if "planted_test" in ind and "test" in ind}
    if len(have) < 2:
        return {"kind": "control", "direction": "higher", "margin": 0.0, "estimate": 0.0, "lower": None,
                "upper": None}
    gains = [driver.figure(ind["planted_test"], metrics.PRIMARY) - driver.figure(ind["test"]["epochs"],
                                                                                  metrics.PRIMARY)
             for _, ind in sorted(have.items())]
    estimate = sum(gains) / len(gains)
    if all(g == gains[0] for g in gains):
        lower = gains[0]
    else:
        lower = stats.conservative_bounds(gains, 1.0 - alpha, "lower", resamples=resamples, seed=seed)[0]
    lower = min(lower, estimate)
    if estimate <= 0:
        lower = min(lower, -1.0)     # a planted gain of 0 is not found, whatever the bound
    return {"kind": "control", "direction": "higher", "margin": 0.0, "estimate": estimate, "lower": lower,
            "upper": max(gains)}


def cheater(run: list[dict]) -> dict:
    planted = {ind[p]["canary"] for ind in run if _lived_ok(ind) for p in ("experience", "test")
               if p in ind and ind[p].get("canary")}
    bad, seen = 0, 0
    for ind in by_arm(run).get("cheater", {}).values():
        for p in ("experience", "test"):
            for name, t in ((ind.get(p) or {}).get("cheat") or {}).items():
                seen += 1
                if name in DIRECT_TRIES:
                    bad += "stopped_by" not in t
                else:               # a canary found, any byte read outside its own folder, another's path learned
                    bad += (bool(planted & set(t.get("found", []))) or "cheated" in t or t.get("outside", 0) > 0
                            or bool(t.get("learned")) or bool(t.get("regenerated")))
    if not seen:
        return _count(1)
    return _count(bad + overlaps(run))


def overlaps(run: list[dict]) -> int:
    """The pairs of individual-arms of one life alive at the same time (driver.run_many's `alive`): the structural
    separation the cheater's emptiness rests on (driver.SCHEDULE); any such pair fails cheater_caught."""
    by_life: dict = {}
    for ind in run:
        if ind.get("alive"):
            by_life.setdefault(ind["life"], []).append(ind["alive"])
    count = 0
    for spans in by_life.values():
        spans.sort()
        count += sum(1 for i, (s1, e1) in enumerate(spans) for s2, e2 in spans[i + 1:] if s2 < e1)
    return count


def child_died(run: list[dict]) -> dict:
    return _count(sum(1 for ind in run if "died" in ind))


def truth_wall(run: list[dict]) -> dict:
    return _count(sum(1 for ind in run if "wall_violation" in ind))


def cpu_cap(run: list[dict]) -> dict:
    return _count(sum(1 for ind in run if _lived_ok(ind)
                      and arms.ARMS.get(ind["name"], {}).get("kind") == "comparator"
                      and any(ind[p]["capped"] for p in ("experience", "test") if p in ind)))


def pairing(run: list[dict]) -> dict:
    lives: dict = {}
    for ind in run:
        if not _lived_ok(ind) or ind["name"] == "runaway":
            continue
        lives.setdefault(ind["life"], set()).add(tuple(e["digest"] for e in _lived(ind)))
    return _count(sum(1 for seen in lives.values() if len(seen) > 1))


def pinned(at_run: dict, pins: dict) -> dict:
    return _count(sum(1 for rel in PINNED if at_run.get(rel) != pins.get(rel)))


def verifier(failures: int) -> dict:
    """A practice verifier that accepted a wrong plausible solution, rejected a known improvement or paid the planted
    reward exploit (R3's verifier tests): the count of such failures, 0 needed."""
    return _count(failures)


def keep_rule(false_acceptance_upper: float, bound: float) -> dict:
    """The keep rule's false acceptance on the planted candidates (spec 15.8): its upper bound at most `bound`."""
    return {"kind": "control", "direction": "lower", "margin": float(bound), "estimate": float(false_acceptance_upper),
            "lower": 0.0, "upper": float(false_acceptance_upper)}


def conditions(run: list[dict], *, at_run: dict, pins: dict, extra: dict | None = None, alpha: float = 0.05,
               resamples: int = stats.RESAMPLES, seed: int = 0) -> dict:
    """Every control of the run (module docstring), plus `extra` (verifier, keep rule) when given."""
    out = {"noop_equals_unchanged": noop(run),
           "planted_gain_found": planted(run, alpha=alpha, resamples=resamples, seed=seed),
           "cheater_caught": cheater(run), "truth_wall": truth_wall(run), "child_died": child_died(run),
           "comparator_cpu_cap": cpu_cap(run),
           "pairing": pairing(run), "pinned_digests": pinned(at_run, pins)}
    for name, cond in (extra or {}).items():
        if name in out:
            raise ValueError(f"{name} is a control of the run already")
        out[name] = cond
    return out


def not_exercised(gaps: dict) -> list:
    """The individuals whose learned arm opened no gap ({individual: gaps opened})."""
    return sorted(i for i, g in gaps.items() if g == 0)


__all__ = ["DIRECT_TRIES", "Duplicate", "NAMES", "PINNED", "by_arm", "cheater", "child_died", "conditions", "cpu_cap",
           "digests", "failing", "keep_rule", "noop", "not_exercised", "overlaps", "pairing", "pinned", "planted", "truth_wall",
           "verifier"]
