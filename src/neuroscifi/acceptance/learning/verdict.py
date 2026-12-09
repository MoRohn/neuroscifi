"""One function from a run's records to the verdict file of one comparison (Part 1, 1.2, 1.7, 1.11; spec 15.2). The
statistics and the words are acceptance/mcs/rule.decide and acceptance/mcs/stats only, through metrics.claim; this
module builds what claim takes and nothing else.

A run record (scripts/bench_learning.py `run`) holds `individuals`, one entry per individual-arm (driver.individual's
result, or {"wall_violation"} for one the truth wall stopped), the tuned comparators' values per vector (`tuned`) and
its frame (versions, digests). From it:

  figures    {vector: {arm: {life: the test phase's mean utility per decision over parts (a) and (b)}}}. A tuned
             comparator's figure under a vector is its individual-arm at the value tuned for that vector; every other
             arm runs once and is scored under each vector (its decisions do not depend on the vector).
  roles      the registered ones (thresholds `comparisons` and `holm_families`): harm, gating, ablation.
  controls   controls.conditions: void when any fails, before a figure is read.
  gaps       {life: gaps opened} from the candidate's individual-arms (`gaps`, which the learned arms' package records);
             required by claim for a learned candidate.
  phases     {life: R under V1} (`phases`), for a persistence comparison only.

Pairing is checked before the claim: every arm of the comparison has the same lives as the candidate, each lived the
same epochs (their digests), and the count is the registered n (claim refuses otherwise).
"""
from __future__ import annotations

from ..mcs import stats
from . import controls, driver, metrics


class Unpaired(ValueError):
    """The arms of a comparison did not live the same individuals and epochs."""


def roles(comparison: str, thresholds: dict) -> dict:
    """{comparator arm: role} as registered: the harm comparator, every other gain of the Holm family a gating one,
    and the ablations."""
    reg = thresholds["comparisons"]["value"][comparison]
    out = {}
    for gain in thresholds["holm_families"]["value"][comparison]:
        arm = gain.removeprefix("gain_over_")
        out[arm] = "harm" if arm == reg["harm"] else "gating"
    for arm in reg["ablation"]:
        out[arm] = "ablation"
    return out


def arms_of(comparison: str, thresholds: dict) -> set:
    """Every arm a comparison runs: its candidate and its comparators."""
    return {thresholds["comparisons"]["value"][comparison]["candidate"], *roles(comparison, thresholds)}


def _label(arm: str, vector: str, tuned: dict) -> str:
    entry = (tuned or {}).get(vector, {}).get(arm)
    return arm if entry is None else f"{arm}@{entry['value']}"


def figures(individuals: list[dict], names: set, tuned: dict, parts=driver.PRIMARY_PARTS) -> dict:
    """{vector: {arm: {life: figure}}} of the named arms (module docstring)."""
    lived = controls.by_arm(individuals)
    out: dict = {}
    for v in metrics.VECTORS:
        out[v] = {}
        for arm in sorted(names):
            label = _label(arm, v, tuned)
            out[v][arm] = {str(life): driver.figure(ind["test"]["epochs"], v, parts)
                           for life, ind in sorted(lived.get(label, {}).items())}
    return out


def check_pairs(individuals: list[dict], names: set, tuned: dict) -> dict:
    """{life: the epoch digests every arm lived}; Unpaired when an arm misses a life or lived other epochs."""
    lived = controls.by_arm(individuals)
    seen: dict = {}
    lives = None
    for v in metrics.VECTORS:
        for arm in sorted(names):
            mine = lived.get(_label(arm, v, tuned), {})
            if lives is None:
                lives = set(mine)
            if set(mine) != lives:
                raise Unpaired(f"arm {arm} under {v} lived {len(mine)} individuals, not the same {len(lives)} as the "
                               "others")
            for life, ind in mine.items():
                digests = [e["digest"] for e in ind["test"]["epochs"]]
                if seen.setdefault(life, digests) != digests:
                    raise Unpaired(f"individual {life}: arm {arm} lived other test epochs than the arms before it")
    return seen


def verdict(record: dict, comparison: str, thresholds: dict, *, pins: dict | None = None, extra: dict | None = None,
            resamples: int = stats.RESAMPLES, seed: int = 0) -> dict:
    """The verdict file of one comparison from a run record (module docstring). `pins`: the pinned files' digests the
    run must match (default: the files now); `extra`: further controls (the verifier's, the keep rule's)."""
    t = metrics.require_frozen(thresholds)
    individuals = record["individuals"]
    names = arms_of(comparison, t)
    tuned = record.get("tuned") or {}
    conds = controls.conditions(individuals, at_run=record["frame"]["pinned"],
                                pins=controls.digests() if pins is None else pins, extra=extra,
                                alpha=t["alpha"]["value"], resamples=resamples, seed=seed)
    pairs = check_pairs(individuals, names, tuned)
    candidate = t["comparisons"]["value"][comparison]["candidate"]
    lived = controls.by_arm(individuals)
    gaps = phases = None
    if candidate in metrics.LEARNED_ARMS:
        mine = lived.get(_label(candidate, metrics.PRIMARY, tuned), {})
        if all("gaps" in ind for ind in mine.values()):
            gaps = {str(life): ind["gaps"] for life, ind in mine.items()}
    if comparison.startswith("persistence"):
        mine = lived.get(_label(candidate, metrics.PRIMARY, tuned), {})
        phases = {str(life): ind["phases"] for life, ind in mine.items() if "phases" in ind}
    result = metrics.claim(comparison, figures(individuals, names, tuned), roles(comparison, t), conds, t, gaps=gaps,
                           phases=phases, resamples=resamples, seed=seed)
    denominators = {arm: len(lived.get(_label(arm, metrics.PRIMARY, tuned), {})) for arm in sorted(names)}
    return {"comparison": comparison, "split": record["frame"]["split"], "frame": record["frame"],
            "claim": result, "controls": conds, "denominators": denominators, "paired_individuals": len(pairs),
            "transfer_c": {"figures": figures(individuals, names, tuned, ("c",))[metrics.PRIMARY],
                           "label": "near transfer"},
            "isolation": record["frame"].get("isolation")}


__all__ = ["Unpaired", "arms_of", "check_pairs", "figures", "roles", "verdict"]
