"""MCS belief-stream benchmark (EVALUATION_PLAN 6, 10 and 11). Measurement only; public seeds only.

  develop   run the built arms on public DEVELOPMENT or SELECTION instances (the only splits this command draws) and
            write each instance's metrics and cost: no confirmation, rehearsal, audit or sealed set is ever drawn here.
  readings  count the readings of public development instances per family (Correction 47 item 2: the most readings
            in one instance).
  audit     the leak audit's false-alarm count of EVALUATION_PLAN 10 step 7 on the fixed public sets audit-00 to
            audit-99 (and the recount on audit-100 to audit-199 when the rule asks for one), written in the format
            of EVALUATION_PLAN 10.3 to docs/quality/evidence/mcs_leak_audit_<look>.json (or --out). No arm is run.

Usage:
  python scripts/bench_mcs_streams.py develop --arms C1,C3,P1,O --c3 0.15 --pseudo-count 4 --families B-mixed --out F
  python scripts/bench_mcs_streams.py readings --instances 0-199
  python scripts/bench_mcs_streams.py audit --look M1-L1 --n-mixed 110 --n-sparse 110 [--workers 6]
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import sys
import time

import numpy as np

from neuroscifi.acceptance.mcs import arms, final, metrics, seal, thresholds
from neuroscifi.acceptance.mcs.worlds import draws
from neuroscifi.acceptance.mcs.worlds.streams import AUDIT_LABEL, AUDIT_RECOUNT, AUDIT_SETS, Domain

SPLITS = ("development", "selection")                  # rule 1: public development and selection seeds only
LEAK_FILE = "docs/quality/evidence/mcs_leak_audit_{}.json"
SCHEMA = "neuroscifi/mcs/leak-audit/v1"
Z, Z_RAISED = thresholds.FIXED["audit_z"], thresholds.FIXED["audit_z_raised"]


def _instances(text: str) -> list[int]:
    lo, _, hi = text.partition("-")
    return list(range(int(lo), int(hi or lo) + 1))


def _develop_one(job):
    split, family, index, arm, horizon, chosen = job
    world = draws.draw(Domain.public(split), family, index, horizon=horizon)
    result = arms.run_arm(arm, world, **chosen)
    cost = arms.COSTS[(arm, result["evidence_digest"])]
    return {"split": split, "instance": f"{family}/{index}", "arm": arm, "readings": len(world.readings),
            "metrics": metrics.measure(world, result) if arm != "H" else None,
            "identity": metrics.identity_digest(result) if "cycles" in result else None, "cost": cost}


def develop(args) -> int:
    if args.split not in SPLITS:
        raise SystemExit(f"develop draws only {' and '.join(SPLITS)} instances")
    chosen = {"c3_value": args.c3, "pseudo_count": args.pseudo_count, "blend": args.blend}
    jobs = [(args.split, f, i, a, args.horizon, chosen) for f in args.families.split(",") for i in _instances(args.instances)
            for a in args.arms.split(",")]
    out = Path(args.out)
    with ProcessPoolExecutor(args.workers) as pool, out.open("x") as fh:
        for row in pool.map(_develop_one, jobs):
            fh.write(json.dumps(row, allow_nan=False) + "\n")
            print(f"{row['arm']:3} {row['instance']:20} {row['readings']:5} readings "
                  f"{row['cost']['cpu_seconds']:7.2f} cpu s {row['cost']['wall_seconds']:7.2f} wall s", flush=True)
    return 0


def readings(args) -> int:
    worst: dict = {}
    for family in draws.FAMILIES:
        for index in _instances(args.instances):
            n = len(draws.development(family, index).readings)
            if n > worst.get(family, (0, None))[0]:
                worst[family] = (n, index)
    print(json.dumps({f: {"readings": n, "instance": i} for f, (n, i) in worst.items()}, indent=1))
    print("largest:", max(worst.values()))
    return 0


# ---- the leak audit's count (EVALUATION_PLAN 10 step 7, 10.3) ----------------------------------------------------

def audit_set(job) -> dict:
    """One set's row of 10.3: its name, digest, whether a scope label was testable, its alarms."""
    k, n_mixed, n_sparse, z = job
    worlds = draws.audit_set(k, n_mixed, n_sparse)
    found = final._audit(worlds, z)
    return {"name": AUDIT_LABEL.format(k), "set_digest": draws.set_digest(worlds),
            "scope_tested": bool(found["scope_tested"]), "alarms": found["leaks"]}


def count(first: int, z: int, n_mixed: int, n_sparse: int, generator: dict, workers: int, one=audit_set) -> dict:
    with ProcessPoolExecutor(workers) as pool:
        sets = list(pool.map(one, [(k, n_mixed, n_sparse, z) for k in range(first, first + len(AUDIT_SETS))]))
    by: dict = {}
    for s in sets:
        for a in s["alarms"]:
            by.setdefault((a["label"], a["predictor"]), set()).add(s["name"])
    return {"z": z, "first": first, "generator": generator, "sets": sets,
            "alarms": sum(1 for s in sets if s["alarms"]),
            "untestable": sum(1 for s in sets if not s["alarms"] and not s["scope_tested"]),
            "repeated": any(len(v) >= 2 for v in by.values())}


def audit_file(look: str, n_mixed: int, n_sparse: int, generator: dict, workers: int, one=audit_set) -> dict:
    """The whole file of 10.3: the count, and the recount when the rule of step 7 asks for one (2 or more sets with an
    alarm or untestable, fewer than 2 untestable, no label and predictor repeated: Z raised to 5 on audit-100 to
    audit-199). A repeated alarm is a generator leak: no recount here (the generator is corrected first)."""
    counts = [count(AUDIT_SETS[0], Z, n_mixed, n_sparse, generator, workers, one)]
    c = counts[0]
    if c["alarms"] + c["untestable"] >= 2 and c["untestable"] < 2 and not c["repeated"]:
        counts.append(count(AUDIT_RECOUNT[0], Z_RAISED, n_mixed, n_sparse, generator, workers, one))
    second = counts[1] if len(counts) == 2 else None
    sizes = draws.look_sizes(n_mixed, n_sparse)
    return {"schema": SCHEMA, "look": look,
            "sizes": {"B-mixed": n_mixed, "B-sparse": n_sparse, "B-correct": sizes["B-correct"],
                      "B-homogeneous": sizes["B-homogeneous"], "small": sizes[draws.SMALL_FAMILIES[0]]},
            "numpy": np.__version__, "counts": counts,
            "totals": {"alarms": c["alarms"], "untestable": c["untestable"], "repeated": c["repeated"],
                       "z": counts[-1]["z"], "recount_alarms": second["alarms"] if second else None,
                       "recount_untestable": second["untestable"] if second else None}}


def audit(args) -> int:
    generator = seal._generator_at(seal.REPO, "HEAD")
    differ = final.running_differs(seal.GENERATOR_NAME, generator)
    if differ:
        raise SystemExit(f"the generator running here is not HEAD's ({', '.join(differ[:3])}): commit it first")
    out = Path(args.out or seal.REPO / LEAK_FILE.format(args.look))
    if out.exists():
        raise SystemExit(f"{out} already exists: the count is taken once")
    started = time.time()
    data = audit_file(args.look, args.n_mixed, args.n_sparse, generator, args.workers)
    with out.open("xb") as fh:
        fh.write(seal.canonical(data))
    print(json.dumps(data["totals"]), f"({time.time() - started:.0f} s)")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    d = sub.add_parser("develop")
    d.add_argument("--split", default="development", choices=SPLITS)
    d.add_argument("--arms", default="C1")
    d.add_argument("--families", default="B-mixed")
    d.add_argument("--instances", default="0-4")
    d.add_argument("--horizon", type=int, default=draws.MAX_HORIZON)
    d.add_argument("--c3", type=float, help="C3's grid value (the search's candidate)")
    d.add_argument("--pseudo-count", type=int, help="P1's pseudo-count")
    d.add_argument("--blend", type=float, help="XP's planted-gain factor")
    d.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    d.add_argument("--out", required=True)
    r = sub.add_parser("readings")
    r.add_argument("--instances", default="0-199")
    a = sub.add_parser("audit")
    a.add_argument("--look", required=True)
    a.add_argument("--n-mixed", type=int, required=True)
    a.add_argument("--n-sparse", type=int, required=True)
    a.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    a.add_argument("--out")
    args = p.parse_args(argv)
    os.nice(10)
    return {"develop": develop, "readings": readings, "audit": audit}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
