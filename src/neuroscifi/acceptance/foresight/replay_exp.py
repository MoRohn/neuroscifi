"""Selective against uniform replay at equal budgets (PREDICTIVE lane learn, item 4; directive 5.3; Mattar and Daw,
2018). Development only: every figure is labelled "development, exploratory, not evidence".

foresight.learn.consolidate spends a budget of records on a candidate version in one of two orders: `priority`
(estimated change of a later decision times the likelihood of meeting the situation again; learn.py's docstring) or
`uniform` (a fixed pseudo-random order). This experiment asks, on the same pending records and the same parent, how
many records each order needs before a later decision changes, and how many later decisions differ at each budget.

The later decisions (probes): the distinct decision contexts among the pending records (domain, scope, point, cues,
allowed choices, the existing choice and the flags select.decide reads), each decided by select.decide with the
candidate's associations at the experiment's time. Budget 0 is the parent's associations copied: what the probes
decide before anything new is counted. "First change" is the smallest budget at which any probe decides otherwise
than at budget 0 (`-` when none does within the records). Every trial runs inside a transaction that is rolled back,
on a scratch copy: the individual's file is never written.

Cases:
- `changed` (synthetic): a parent adopted from 12 records per situation in five situations, a fresh read cheap and a
  retry costly; then 200 unsurprising records of four of them and 6 records in the fifth where a fresh read now fails
  (the world changed): those few change its decision (three contradicting outcomes retire the old estimate).
- `flat` (synthetic): no parent and 40 records of one situation with one outcome (a fresh read where the existing
  policy would retry): nothing to prioritise, so both orders must tie at every budget, the first change included
  (once enough records support the fresh read, the probe takes it); the table says whether they did.
- `db` (`--db PATH`): a real individual's pending resolved records on a copy of its file, against its newest live
  version (none: nothing).

`python -m neuroscifi.acceptance.foresight.replay_exp [--seeds 0,1,2,3,4] [--budgets 1,2,4,...] [--db PATH]
[--work DIR]` prints one table.
"""
from __future__ import annotations

import argparse
import statistics
import sys
import tempfile
from pathlib import Path

from ...foresight import learn, relations, store
from ...foresight import select as selection
from ...instance import store as instance_store
from . import streams
from .streams import LABEL, T0, Situation

BUDGETS = (1, 2, 4, 8, 16, 32, 64, 128, 256)
SEEDS = (0, 1, 2, 3, 4)
ORDERS = learn.ORDERS
ALLOWED = ("fresh_read", "retry", "ask", "finish")
SITUATIONS = tuple(relations.cues(w) for w in ("stale", "contradiction", "identity_shifted", "reversible",
                                               "information_gained"))
SCOPE = streams.scope("replay")


class _Undo(Exception):
    pass


def _probes(db) -> list:
    """The distinct decision contexts among the pending records (module docstring)."""
    seen, out = set(), []
    for d in store.decisions(db, pending=True):
        if d["point"] not in relations.ACTION_POINTS:
            continue
        c = d["context"]
        key = (d["scope"], d["point"], d["cues"].text(), tuple(d["allowed"]), c["existing"], c["budget_remaining"],
               c["verify_reserve"], c["reflex_applies"], c["reflex_state"], c["candidates_disagree"],
               c["write_uncertain"])
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def _decide(db, version, probes, now) -> tuple:
    found, out = {}, []
    for d in probes:
        if d["scope"] not in found:
            found[d["scope"]] = (store.estimators(db, d["scope"], version=version) if version else store.empty())
        est, c = found[d["scope"]], d["context"]
        out.append(selection.decide(d["point"], d["cues"], tuple(d["allowed"]), c["existing"], world=est.world,
                                    critic=est.critic, now=now, budget_remaining=c["budget_remaining"],
                                    verify_reserve=c["verify_reserve"], reflex_applies=c["reflex_applies"],
                                    reflex_state=c["reflex_state"], candidates_disagree=c["candidates_disagree"],
                                    write_uncertain=c["write_uncertain"]).choice)
    return tuple(out)


def trial(db, budget: int, order: str, now: float, probes) -> tuple:
    """The probes' choices with a candidate made from `budget` records in `order`, the candidate undone."""
    found = {}
    try:
        with instance_store.write(db):
            out = learn.consolidate(db, now, budget=budget, order=order)
            found["choices"] = _decide(db, out["version"], probes, now)
            raise _Undo
    except _Undo:
        pass
    return found["choices"]


def measure(db, now: float, budgets=BUDGETS) -> dict:
    """{order: {"first": records until the first probe changes (None: none), "changed": {budget: probes changed}}}
    on the pending records of `db` (module docstring), plus "records" and "probes"."""
    probes = _probes(db)
    pending = len(store.decisions(db, pending=True))
    out = {"records": pending, "probes": len(probes)}
    if not probes:
        return out | {o: {"first": None, "changed": {b: 0 for b in budgets}} for o in ORDERS}
    base = trial(db, 0, "priority", now, probes)
    for order in ORDERS:
        first = None
        for b in range(1, pending + 1):
            if trial(db, b, order, now, probes) != base:
                first = b
                break
        changed = {}
        for b in budgets:
            choices = trial(db, min(b, pending), order, now, probes)
            changed[b] = sum(x != y for x, y in zip(choices, base))
        out[order] = {"first": first, "changed": changed}
    return out


def _changed_world(db, seed: int) -> float:
    """The `changed` case written into `db` (module docstring); returns the experiment's time."""
    parent = []
    for i, c in enumerate(SITUATIONS):
        parent += streams.stream(seed * 100 + i, 12, [Situation(c, "fresh_read", allowed=ALLOWED),
                                                      Situation(c, "retry", p_unresolved=1.0, allowed=ALLOWED)],
                                 scope_key=SCOPE, start=T0 + i * 1000)
    streams.write(db, sorted(parent, key=lambda r: r["commit"]["now"]))
    adopted = learn.consolidate(db, T0 + 9000, budget=10_000)["version"]
    store.to_shadow(db, adopted, T0 + 9000, "harness")
    store.adopt(db, adopted, T0 + 9000, "harness")
    usual = [Situation(c, "fresh_read", allowed=ALLOWED) for c in SITUATIONS[1:]]
    surprise = Situation(SITUATIONS[0], "fresh_read", p_unresolved=1.0, retries=3, seconds=300, allowed=ALLOWED)
    later = streams.stream(seed * 100 + 50, 200, usual, scope_key=SCOPE, start=T0 + 10_000) + \
        streams.stream(seed * 100 + 51, 6, [surprise], scope_key=SCOPE, start=T0 + 10_000 + 30 + seed * 600,
                       step=1800.0)
    streams.write(db, sorted(later, key=lambda r: r["commit"]["now"]))
    return T0 + 30_000


def _flat_world(db, seed: int) -> float:
    streams.write(db, streams.stream(seed, 40, [Situation(SITUATIONS[0], "fresh_read", allowed=ALLOWED,
                                                          existing="retry")], scope_key=SCOPE))
    return T0 + 5000


def synthetic(case: str, seed: int, work, budgets=BUDGETS) -> dict:
    """One synthetic case and seed on a new scratch individual under `work`."""
    path = Path(work) / f"{case}-{seed}.sqlite"
    if path.exists():
        path.unlink()
    with streams.seeded_ids(seed):
        db = instance_store.create(path, T0)
        try:
            now = (_changed_world if case == "changed" else _flat_world)(db, seed)
            return measure(db, now, budgets)
        finally:
            db.close()


def real(path, work, budgets=BUDGETS) -> dict:
    """The `db` case on a scratch copy of the individual's file at `path`, at the time of its newest record."""
    copy = streams.scratch_copy(path, Path(work) / "db")
    db = instance_store.connect(copy)
    try:
        if not store.present(db):
            return {"records": 0, "probes": 0, "missing_tables": True}
        newest = db.execute("SELECT max(resolved_at) FROM foresight_decisions").fetchone()[0]
        restarted = False
        if not store.decisions(db, pending=True):
            # An individual whose every record a pass has consumed (the encounter runs consolidate after every
            # block) leaves nothing pending: on the copy only, every resolved record is made pending again and the
            # versions are set aside, so both orders start from nothing on the individual's whole experience.
            with instance_store.write(db):
                db.execute("UPDATE foresight_decisions SET consolidated_in=NULL")
                db.execute("DELETE FROM foresight_assoc")
                db.execute("DELETE FROM foresight_versions")
            restarted = True
        return measure(db, (newest or T0) + 60, budgets) | {"restarted": restarted}
    finally:
        db.close()


def _cell(value) -> str:
    return "-" if value is None else str(value)


def table(rows, budgets=BUDGETS) -> str:
    """One table: a row per case, seed and order (rows: [(case, seed, measured)])."""
    head = ["case", "seed", "records", "probes", "order", "first change"] + [f"b={b}" for b in budgets]
    lines = [head]
    for case, seed, m in rows:
        for order in ORDERS:
            got = m.get(order, {"first": None, "changed": {}})
            lines.append([case, _cell(seed), str(m["records"]), str(m["probes"]), order, _cell(got["first"])]
                         + [_cell(got["changed"].get(b)) for b in budgets])
    widths = [max(len(r[i]) for r in lines) for i in range(len(head))]
    return "\n".join("  ".join(v.ljust(w) for v, w in zip(r, widths)).rstrip() for r in lines)


def summary(rows) -> list:
    """Plain lines: the median first change per order on `changed`, and whether `flat` tied everywhere."""
    out = []
    changed = [m for case, _, m in rows if case == "changed"]
    if changed:
        for order in ORDERS:
            firsts = [m[order]["first"] for m in changed]
            known = [f for f in firsts if f is not None]
            out.append(f"changed, {order}: first change after a median of "
                       f"{statistics.median(known) if known else '-'} records "
                       f"({len(known)}/{len(firsts)} seeds changed within the records)")
    flat = [m for case, _, m in rows if case == "flat"]
    if flat:
        tied = all(m["priority"] == m["uniform"] for m in flat)
        out.append(f"flat (nothing to prioritise): the two orders tie on every seed and budget: {'yes' if tied else 'NO'}")
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.foresight.replay_exp",
                                description="selective against uniform replay at equal budgets (" + LABEL + ")")
    p.add_argument("--seeds", default=",".join(map(str, SEEDS)))
    p.add_argument("--budgets", default=",".join(map(str, BUDGETS)))
    p.add_argument("--db", default=None, help="a real individual's file (read through a scratch copy)")
    p.add_argument("--work", default=None, help="scratch folder (default: a new temporary one)")
    args = p.parse_args(argv)
    seeds = [int(s) for s in args.seeds.split(",") if s]
    budgets = tuple(int(b) for b in args.budgets.split(",") if b)
    work = Path(args.work or tempfile.mkdtemp(prefix="replay-"))
    work.mkdir(parents=True, exist_ok=True)
    rows = []
    if args.db:
        rows.append(("db", None, real(args.db, work, budgets)))
    else:
        for case in ("changed", "flat"):
            for seed in seeds:
                rows.append((case, seed, synthetic(case, seed, work, budgets)))
    print(f"Selective against uniform replay at equal budgets ({LABEL}; "
          f"{'a copy of ' + args.db if args.db else 'synthetic decision streams'})")
    if args.db and rows[0][2].get("restarted"):
        print("nothing was pending (every record already consolidated): on the copy every resolved record was made "
              "pending again and the versions set aside, so both orders start from nothing")
    print("first change: records spent before any later decision differs; b=N: later decisions that differ "
          "after N records")
    print(table(rows, budgets))
    for line in summary(rows):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
