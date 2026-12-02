"""MCS power and cost arithmetic (EVALUATION_PLAN 8.2, 10 steps 1 and 6, 11). Measurement only; reads no score.

  cap   the cap on n from a timing-only pilot (`bench_mcs_streams.py develop` output, every family): the largest
        multiple of 10 whose full look (both primary families at n, B-correct 120, B-homogeneous 20, the nine small
        families at 10, EACH FAMILY COSTED AT ITS OWN MEASURED MEAN CPU SECONDS: PREREGISTRATION, Correction 48) fits
        in the CPU budget, at most the ceiling; and the projected CPU hours of a look and of a rehearsal at a given n.
        One instance of a family costs every arm run the look makes on it (RUNS: final.py runs each non-candidate and
        control arm twice, each candidate arm once), each arm at its own mean time in that family; an arm the pilot did
        not time there is costed at the slowest arm it did time there (this script's reading: the candidate arms and
        the lifecycle's baselines cannot be timed before they are built, and none is cheaper than the slowest built
        one is assumed).
  n     n_M and n_S from the spreads (sigma) of the paired differences: the largest over the gating comparators of
        stats.instances_needed(effect / (1.2 sigma), 0.01), rounded up to a multiple of 10, at least 40.

Usage:
  python scripts/bench_mcs_power.py cap --pilot FILE [--n 110]
  python scripts/bench_mcs_power.py n --sigma C1=0.033,C3=0.024,P2=0.025,W=0.025,P1=0.025 --sigma-sparse 0.01
"""
from __future__ import annotations

import argparse
import json
import math
import sys

from neuroscifi.acceptance.mcs import final, stats, thresholds
from neuroscifi.acceptance.mcs.worlds import draws

BUDGET_HOURS = thresholds.FIXED["budget_cpu_hours"]     # PREREGISTRATION 8, ruling R-D
CEILING = draws.LOOK_CEILING
RUNS = {**dict.fromkeys(final.NON_CANDIDATE + final.CONTROL_ARMS, 2), **dict.fromkeys(final.CANDIDATE, 1)}
POWERED = dict(thresholds.FIXED["powered_effect"])
DELTA_SPARSE = thresholds.FIXED["delta_sparse"]
SPREAD = thresholds.FIXED["spread_factor"]
ALPHA = thresholds.FIXED["alpha"]["first"]


def round_up(n: int) -> int:
    return max(40, 10 * math.ceil(n / 10))


def instance_seconds(per_arm: dict) -> float:
    """CPU seconds of one instance's arm runs in a look (RUNS), from {arm: mean CPU seconds in this family}."""
    slowest = max(per_arm.values())
    return math.fsum(k * per_arm.get(arm, slowest) for arm, k in RUNS.items())


def look_seconds(n: int, per_family: dict, runs: int = 1) -> float:
    """CPU seconds of a look at n per primary family: the sum over families of its instances in the look x its own
    CPU seconds per instance (instance_seconds), x `runs`. A family the pilot did not time is refused."""
    sizes = draws.look_sizes(n, n)
    missing = sorted(set(sizes) - set(per_family))
    if missing:
        raise ValueError(f"the pilot timed no instance of {', '.join(missing)}: every family is costed at its own time")
    return sum(size * per_family[f] for f, size in sizes.items()) * runs


def cap(per_family: dict, budget_hours: float = BUDGET_HOURS, runs: int = 1) -> int | None:
    """The largest multiple of 10 from 40 to CEILING that fits the budget; None when even 40 does not."""
    best = None
    for n in range(40, CEILING + 1, 10):
        if look_seconds(n, per_family, runs) <= budget_hours * 3600:
            best = n
    return best


def n_needed(sigma: dict, sigma_sparse: float, limit: int) -> dict:
    per = {c: round_up(stats.instances_needed(POWERED[c] / (SPREAD * s), ALPHA)) for c, s in sigma.items()}
    n_s = round_up(stats.instances_needed(2 * DELTA_SPARSE / (SPREAD * sigma_sparse), ALPHA))
    return {"per_comparator": per, "n_M": max(per.values()), "n_S": min(n_s, limit),
            "opens": max(per.values()) <= limit}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("cap")
    c.add_argument("--pilot", required=True)
    c.add_argument("--n", type=int, default=110)
    n = sub.add_parser("n")
    n.add_argument("--sigma", required=True)
    n.add_argument("--sigma-sparse", type=float, required=True)
    n.add_argument("--cap", type=int, default=CEILING)
    args = p.parse_args(argv)
    if args.command == "cap":
        rows = [json.loads(line) for line in open(args.pilot)]
        timed: dict = {}
        for r in rows:
            timed.setdefault(r["instance"].split("/")[0], {}).setdefault(r["arm"], []).append(r["cost"]["cpu_seconds"])
        arm_means = {f: {a: math.fsum(t) / len(t) for a, t in sorted(by.items())} for f, by in timed.items()}
        per = {f: instance_seconds(arm_means[f]) for f in draws.FAMILIES if f in arm_means}
        try:
            hours = look_seconds(args.n, per) / 3600
        except ValueError as exc:
            raise SystemExit(str(exc)) from None
        print(json.dumps({"cpu_seconds_per_arm_run": arm_means, "cpu_seconds_per_instance": per, "cap": cap(per),
                          "look_cpu_hours_at_n": round(hours, 2), "n": args.n,
                          "rehearsal_cpu_hours_at_n": round(hours, 2)}, indent=1))
        return 0
    sigma = {k: float(v) for k, v in (item.split("=") for item in args.sigma.split(","))}
    print(json.dumps(n_needed(sigma, args.sigma_sparse, args.cap), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
