"""MCS development worlds (acceptance/mcs/worlds/draws.py) run day by day on in-memory individuals, deciding once a day,
and what they leave: every decision's result and every table's rows. It uses only functions that exist unchanged on
main, so it runs against this tree in the test's process and, in a subprocess, against main's code read from git
(`python learning_worlds.py COUNT RULE OUT.json` with that code first on PYTHONPATH; learning stays off there).
"""
import json
import sys
import types
import uuid

DAY = 86_400.0
DAYS = 15
INSTANCE = uuid.UUID(int=0x5EED)    # the same instance id in every run: digests in the MCS rows agree


def worlds(count, days=DAYS):
    from neuroscifi.acceptance.mcs.worlds import draws
    from neuroscifi.acceptance.mcs.worlds.streams import Domain
    domain = Domain.public("development")
    return [draws.draw(domain, draws.FAMILIES[i % len(draws.FAMILIES)], i // len(draws.FAMILIES), horizon=days)
            for i in range(count)]


def born(world, *, rule="rules-v1", mode="off", sources="owner"):
    """An in-memory individual for `world`, its epoch started, under `rule` and learning `mode`."""
    from neuroscifi.instance import evidence, store
    start = float(world.surface["start"])
    real = store.uuid
    store.uuid = types.SimpleNamespace(uuid4=lambda: INSTANCE)
    try:
        db = store.create(":memory:", start)
    finally:
        store.uuid = real
    if mode != "off" or sources != "owner":
        from neuroscifi.learning import config
        config.save(db, config.LearningConfig(mode=mode, settle_sources=sources), start, by="owner:cli")
    if rule != "rules-v1":
        store.set_config(db, {"executive_rule": rule}, start)
    evidence.start_epoch(db, world.surface["epoch"], start)
    return db


def days(db, world, first=1, last=DAYS, between=None):
    """Feed the world's readings of days first..last, deciding at each day's end; returns the decisions' results.
    between(db, day): called after each day's decision."""
    from neuroscifi.acceptance.mcs.worlds import draws
    from neuroscifi.instance import evidence, executive
    start, epoch = float(world.surface["start"]), world.surface["epoch"]
    by_day = {}
    for reading in world.readings:
        by_day.setdefault(reading["cycle"], []).append(reading)
    out = []
    for day in range(first, last + 1):
        for reading in by_day.get(day, []):
            evidence.observe(db, draws.observation(reading), float(reading["at"]))
        out.append(executive.decide(db, epoch, start + day * DAY, record=True))
        if between is not None:
            between(db, day)
    return out


def tables(db):
    """({table: rows}, {table: column names})."""
    names = [n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
                                      "ORDER BY name")]
    rows, columns = {}, {}
    for n in names:
        cursor = db.execute(f"SELECT * FROM {n} ORDER BY rowid")
        rows[n] = [list(r) for r in cursor]
        columns[n] = [c[0] for c in cursor.description]
    return rows, columns


def run(count, rule="rules-v1", mode="off"):
    """[{"decided": [result, ...], "tables": {table: rows}, "columns": {table: names}}] of the first `count` worlds."""
    out = []
    for world in worlds(count):
        db = born(world, rule=rule, mode=mode)
        decided = days(db, world)
        rows, columns = tables(db)
        out.append(json.loads(json.dumps({"decided": decided, "tables": rows, "columns": columns}, default=repr)))
        db.close()
    return out


if __name__ == "__main__":
    with open(sys.argv[3], "w", encoding="utf-8") as f:
        json.dump(run(int(sys.argv[1]), sys.argv[2]), f)
