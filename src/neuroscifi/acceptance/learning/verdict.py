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

The controls are judged FIRST: a run that fails one (a capped comparator, a dead child, ...) is `void` through
rule.decide and nothing of its pairs or figures is read. Then pairing: every arm of the comparison lived exactly the
record's scoring lives (`lives.scoring`, else 0 to n - 1), each the same test epochs (their digests), no two lives an
epoch in common (one individual counted twice), and the count is the registered n (claim refuses otherwise); a
duplicate record of one arm and life is refused (controls.Duplicate).

Reported: the claim on the primary pool, (a) and (b) together; (a) and (b) apart (figures and paired differences,
descriptive, Part 1 1.3); and the claim for (c), near transfer, which Part 1 1.3 registers: "(c) is near transfer
(1.9), with a claim of its own under the same rule".
"""
from __future__ import annotations

from ..mcs import rule, stats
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


def check_pairs(individuals: list[dict], names: set, tuned: dict, lives: list) -> dict:
    """{life: the test epoch digests every arm lived}; Unpaired when an arm's lives are not exactly `lives` (the
    record's scoring lives), when an arm lived other epochs than another for one life, or when two lives share an
    epoch (one individual counted twice under two numbers)."""
    lived = controls.by_arm(individuals)
    want = set(lives)
    if len(want) != len(lives):
        raise Unpaired("the scoring lives name one life twice")
    seen: dict = {}
    for v in metrics.VECTORS:
        for arm in sorted(names):
            mine = lived.get(_label(arm, v, tuned), {})
            if set(mine) != want:
                raise Unpaired(f"arm {arm} under {v} lived {len(mine)} individuals, not the {len(want)} scoring "
                               "lives of the record")
            for life, ind in mine.items():
                digests = [e["digest"] for e in (ind.get("test") or {}).get("epochs", [])]
                if seen.setdefault(life, digests) != digests:
                    raise Unpaired(f"individual {life}: arm {arm} lived other test epochs than the arms before it")
    owner: dict = {}
    for life, digests in seen.items():
        for d in digests:
            if owner.setdefault(d, life) != life:
                raise Unpaired(f"individuals {owner[d]} and {life} lived the same epoch: one individual counted twice")
    return seen


def expected(comparison: str, thresholds: dict) -> dict:
    """rule.decide's preregistered conditions of a comparison (as metrics.claim builds them)."""
    out = {}
    for arm, role in roles(comparison, thresholds).items():
        if role == "ablation":
            out[f"non_inferior_to_{arm}"] = {"kind": "non_inferiority", "against": arm}
        else:
            out[f"gain_over_{arm}"] = {"kind": "gain", "against": arm}
    if comparison.startswith("persistence"):
        ablation = thresholds["comparisons"]["value"][comparison]["ablation"][0]
        out |= {name: {"kind": "non_inferiority", "against": ablation} for name in metrics.PERSISTENCE}
    return out


def _void(comparison: str, conds: dict, t: dict) -> dict:
    """The claim of a run whose controls failed: rule.decide's word, the candidate never read."""
    def unread():
        raise AssertionError("the candidate is not read when a control failed")
    comparators = {c: {"role": role} for c, role in roles(comparison, t).items()}
    by = {v: {"verdict": rule.decide(conds, unread, expected(comparison, t), comparators).as_dict()}
          for v in metrics.VECTORS}
    return {"comparison": comparison, "candidate": t["comparisons"]["value"][comparison]["candidate"],
            "word": by[metrics.PRIMARY]["verdict"]["verdict"], "note": "failed: " + ", ".join(controls.failing(conds)),
            "not_exercised": [], "vectors": by}


def _apart(mine: dict, other: dict) -> dict | None:
    """metrics.paired over the lives where both arms have a figure of the pool (None when fewer than 2 have)."""
    both = [life for life in mine if mine[life] is not None and other.get(life) is not None]
    if len(both) < 2:
        return None
    return metrics.paired({life: mine[life] for life in both}, {life: other[life] for life in both}) | {"n": len(both)}


def verdict(record: dict, comparison: str, thresholds: dict, *, pins: dict | None = None, extra: dict | None = None,
            resamples: int = stats.RESAMPLES, seed: int = 0) -> dict:
    """The verdict file of one comparison from a run record (module docstring). `pins`: the pinned files' digests the
    run must match (default: the files now); `extra`: further controls (the verifier's, the keep rule's). The controls
    are judged first: a run that fails one is `void` and nothing of its figures or pairs is read."""
    t = metrics.require_frozen(thresholds)
    individuals = record["individuals"]
    names = arms_of(comparison, t)
    tuned = record.get("tuned") or {}
    conds = controls.conditions(individuals, at_run=record["frame"]["pinned"],
                                pins=controls.digests() if pins is None else pins, extra=extra,
                                alpha=t["alpha"]["value"], resamples=resamples, seed=seed)
    out = {"comparison": comparison, "split": record["frame"]["split"], "frame": record["frame"],
           "lives": record.get("lives"), "controls": conds, "isolation": record["frame"].get("isolation")}
    if controls.failing(conds):
        return out | {"claim": _void(comparison, conds, t)}
    n = t["from_pilot"]["n_per_comparison"]["value"][comparison]
    scoring = (record.get("lives") or {}).get("scoring", list(range(n)))
    pairs = check_pairs(individuals, names, tuned, scoring)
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
    role = roles(comparison, t)
    kw = {"gaps": gaps, "phases": phases, "resamples": resamples, "seed": seed}
    result = metrics.claim(comparison, figures(individuals, names, tuned), role, conds, t, **kw)
    # Part 1, 1.3: "(c) is near transfer (1.9), with a claim of its own under the same rule".
    near = metrics.claim(comparison, figures(individuals, names, tuned, ("c",)), role, conds, t, **kw)
    pools = {}
    for part in ("a", "b"):
        figs = figures(individuals, names, tuned, (part,))
        pools[part] = {v: {"figures": figs[v], "against": {c: _apart(figs[v][candidate], figs[v][c]) for c in role}}
                       for v in metrics.VECTORS}
    denominators = {arm: len(lived.get(_label(arm, metrics.PRIMARY, tuned), {})) for arm in sorted(names)}
    return out | {"claim": result, "denominators": denominators, "paired_individuals": len(pairs),
                  "pools_reported_apart": pools,
                  "transfer_c": {"claim": near, "label": "near transfer",
                                 "figures": figures(individuals, names, tuned, ("c",))[metrics.PRIMARY]}}


__all__ = ["Unpaired", "arms_of", "check_pairs", "expected", "figures", "roles", "verdict"]
