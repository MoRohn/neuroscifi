"""Throughput gate of the learning cycle's episodes (RECURSIVE R2-B). Measurement only; public development seeds only.

An in-memory individual is fed MCS development worlds (acceptance/mcs/worlds/draws.py) day by day and decides once a
day, as the cycle's episodes will. Two figures, in decisions per CPU second of this process:

  fresh      each episode is a new individual that reads its world's 15 days and decides 15 times;
  branched   each episode starts from a state saved after the first --branch-at days (SQLite's backup API, in
             memory) and decides on the remaining days: the cost of the cycle's branched replays.

With --mode observe (the default) every decision is traced and settled as the learning cycle runs it; --mode off
measures the product as it is.

Usage:
  python scripts/bench_learning_throughput.py [--worlds 16] [--days 15] [--branch-at 7] [--mode observe]
                                              [--rule rules-v1] [--settle-sources owner]
"""
from __future__ import annotations

import argparse
import json
import time

from neuroscifi.acceptance.mcs.worlds import draws
from neuroscifi.acceptance.mcs.worlds.streams import Domain
from neuroscifi.instance import evidence, executive, store
from neuroscifi.learning import config

DAY = 86_400.0


def _worlds(count, days):
    domain = Domain.public("development")
    return [draws.draw(domain, draws.FAMILIES[i % len(draws.FAMILIES)], i // len(draws.FAMILIES), horizon=days)
            for i in range(count)]


def _born(world, mode, rule, sources):
    start = float(world.surface["start"])
    db = store.create(":memory:", start)
    if mode != "off" or sources != "owner":
        config.save(db, config.LearningConfig(mode=mode, settle_sources=sources), start, by="owner:cli")
    if rule != "rules-v1":
        store.set_config(db, {"executive_rule": rule}, start)
    evidence.start_epoch(db, world.surface["epoch"], start)
    return db


def _episode(db, world, first, last):
    """Feed days first..last, deciding at the end of each; returns the number of decisions."""
    start, epoch = float(world.surface["start"]), world.surface["epoch"]
    by_day = {}
    for reading in world.readings:
        by_day.setdefault(reading["cycle"], []).append(reading)
    made = 0
    for day in range(first, last + 1):
        for reading in by_day.get(day, []):
            evidence.observe(db, draws.observation(reading), float(reading["at"]))
        executive.decide(db, epoch, start + day * DAY, record=True)
        made += 1
    return made


def measure(worlds, days, branch_at, mode, rule, sources):
    fresh_cpu = fresh_n = 0.0
    for world in worlds:
        t = time.process_time()
        db = _born(world, mode, rule, sources)
        fresh_n += _episode(db, world, 1, days)
        fresh_cpu += time.process_time() - t
        db.close()
    saved = []
    for world in worlds:
        db = _born(world, mode, rule, sources)
        _episode(db, world, 1, branch_at)
        keep = store.connect(":memory:")
        db.backup(keep)
        db.close()
        saved.append(keep)
    branched_cpu = branched_n = 0.0
    for world, keep in zip(worlds, saved):
        t = time.process_time()
        db = store.connect(":memory:")
        keep.backup(db)
        branched_n += _episode(db, world, branch_at + 1, days)
        branched_cpu += time.process_time() - t
        db.close()
        keep.close()
    return {"worlds": len(worlds), "days": days, "branch_at": branch_at, "mode": mode, "rule": rule,
            "settle_sources": sources,
            "fresh": {"decisions": int(fresh_n), "cpu_seconds": round(fresh_cpu, 3),
                      "decisions_per_cpu_second": round(fresh_n / fresh_cpu, 1)},
            "branched": {"decisions": int(branched_n), "cpu_seconds": round(branched_cpu, 3),
                         "decisions_per_cpu_second": round(branched_n / branched_cpu, 1)}}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--worlds", type=int, default=16)
    p.add_argument("--days", type=int, default=15)
    p.add_argument("--branch-at", type=int, default=7)
    p.add_argument("--mode", choices=config.MODES, default="observe")
    p.add_argument("--rule", choices=store.RULE_VERSIONS, default="rules-v1")
    p.add_argument("--settle-sources", choices=config.SETTLE_SOURCES, default="owner")
    args = p.parse_args(argv)
    if not 0 < args.branch_at < args.days:
        p.error("--branch-at must lie between 0 and --days")
    print(json.dumps(measure(_worlds(args.worlds, args.days), args.days, args.branch_at, args.mode, args.rule,
                             args.settle_sources), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
