"""The vehicle with the sleep programme's harness (package S2-B; cycles.py): without a harness it reproduces the
committed learning-cycles baseline; the release items ignore rows naming two subjects; served link pages reach the
learner and are read back as links; the sleep step runs between the tick's tasks and the scoring; arm K spends its
allowance on acquisition only. Development and the learning-cycles' own development seeds only."""

import json
from pathlib import Path

import pytest

from neuroscifi.acceptance.cognition import (
    cycles,
    cycles_splits,
    scoring,
    sleep_splits,
    sleep_worlds as sw,
)

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "docs/quality/evidence/sleep_baseline/cycles_idle_development.json"
DEV = sleep_splits.WORLDS["development"]
SEED = sleep_splits.SEEDS["development"][0]
RESOURCE = ("wall_seconds", "file_bytes_end", "file_bytes_growth_per_cycle")


@pytest.mark.parametrize("config", ["shipped+idle", "reference:no-loop"])
def test_without_a_harness_one_instance_of_the_committed_baseline_reproduces(config):
    """docs/sleep/BASELINE.md: the learning-cycles development baseline (scripts/bench_learning_cycles.py run --split
    development --idle --full-history, committed at a9e03be). One of its instances, re-run on this tree with no
    harness, gives every per-seed figure the baseline recorded, resource leaves aside (finding 4)."""
    data = json.loads(BASELINE.read_text())
    world = next(
        w
        for w in cycles_splits.CYCLES["development"]["worlds"]
        if w["name"] == "dev-steady"
    )
    seed = data["seeds"][0]
    recorded = data["configurations"][config]["worlds"]["dev-steady"]["per_seed"][0]
    out = cycles.run_world(world, seed, cycles.idle_configurations()[config])
    got = {k: cycles._get(out, k) for k in cycles.SCALARS} | {"tasks": out["tasks"]}
    got = json.loads(json.dumps(scoring.rounded(got)))
    for key in RESOURCE:
        got.pop(key, None)
    for key in [
        k for k in got if k.endswith(("changed_launch_cycles", "changed_held_cycles"))
    ]:
        got.pop(
            key
        )  # set by the split runner against another configuration, not by one run
    assert len(got) > 30
    assert {k: v for k, v in recorded.items() if k in got} == got
    assert "harness" not in out


def test_without_a_harness_nothing_of_the_sleep_programme_runs():
    """No hook, no link page, no sleep row: the run is the unchanged vehicle's."""
    world = dict(DEV[0], cycles=2)
    plain = cycles.run_world(
        world,
        SEED,
        cycles.idle_configurations()["shipped+idle"],
        generate=sw.harness_world,
    )
    assert (
        "harness" not in plain
        and "sleep" not in plain["tasks"]
        and "planted" not in plain["tasks"]
    )
    with pytest.raises(ValueError):
        cycles.run_world(
            world,
            SEED,
            frozenset(),
            generate=sw.harness_world,
            harness={"later": print},
        )


def test_release_items_ignore_rows_that_name_two_subjects():
    class Fake(cycles.Run):
        def __init__(self):  # only what held() reads
            import sqlite3
            import re

            self.db = sqlite3.connect(":memory:")
            self.db.execute(
                "CREATE TABLE web_knowledge(id INTEGER PRIMARY KEY, statement TEXT, claim_values TEXT, "
                "confidence REAL, version INTEGER, status TEXT)"
            )
            self.names = {"Alba": {}, "Bora": {}}
            self.pattern = re.compile(r"\b(Bora|Alba)\b")

    run = Fake()
    rows = [
        ("Alba 1.2.0 is the latest Alba release.", '["1.2.0"]'),
        ("Alba is built on the Bora platform.", "[]"),
        ("Nothing named here.", "[]"),
    ]
    for statement, values in rows:
        run.db.execute(
            "INSERT INTO web_knowledge(statement, claim_values, confidence, version, status) "
            "VALUES(?,?,0.5,1,'accepted')",
            (statement, values),
        )
    assert list(run.held()) == ["Alba"] and run.held()["Alba"][0][1] == (1, 2)
    assert run.linked() == ["Alba is built on the Bora platform."]
    assert sw.links_held(run.linked()) == {"Alba": "Bora"}


def test_the_sleep_step_runs_after_the_ticks_tasks_and_before_the_score():
    order = []
    world = dict(DEV[0], cycles=2)

    def before(run):
        order.append(("before_tick", run.cycle, len(run.series)))

    def sleep(run):
        order.append(
            (
                "sleep",
                run.cycle,
                len(run.series),
                run.db.execute(
                    "SELECT count(*) FROM web_tasks WHERE status='queued'"
                ).fetchone()[0],
            )
        )
        return {"ran": run.cycle}

    out = cycles.run_world(
        world,
        SEED,
        cycles.idle_configurations()["shipped+idle"],
        generate=sw.harness_world,
        harness={
            "links": True,
            "before_tick": before,
            "sleep": sleep,
            "start": lambda run: order.append(("start", run.cycle, len(run.series))),
        },
    )
    # series holds cycle 0's score before cycle 1: the sleep step of cycle c sees c scores (0..c-1), none queued
    assert order == [
        ("start", 0, 0),
        ("before_tick", 1, 1),
        ("sleep", 1, 1, 0),
        ("before_tick", 2, 2),
        ("sleep", 2, 2, 0),
    ]
    assert out["harness"]["sleep"] == [{"ran": 1}, {"ran": 2}]
    assert sorted(out["harness"]["statements"]) == [0, 1, 2]


def test_served_link_pages_reach_the_learner_as_link_rows():
    """Interface note 2: a served link page leaves a live knowledge row whose statement matches LINK_STATEMENT with
    the page's two subjects; every link read back is the generator's."""
    world = dict(DEV[0], cycles=2)
    w = sw.harness_world(world, SEED)
    served = cycles.run_world(
        world,
        SEED,
        cycles.idle_configurations()["shipped+idle"],
        generate=sw.harness_world,
        harness={"links": True},
    )
    held = sw.links_held(served["harness"]["statements"][2])
    assert held and all(w["links"][h] == t for h, t in held.items())
    assert all(
        sw.LINK_STATEMENT.search(s)
        for c in served["harness"]["statements"].values()
        for s in c
    )
    plain = cycles.run_world(
        world,
        SEED,
        cycles.idle_configurations()["shipped+idle"],
        generate=sw.harness_world,
        harness={"start": lambda run: None},
    )
    assert plain["harness"]["statements"] == {} and not [
        r for r in plain["harness"]["knowledge"] if sw.LINK_STATEMENT.search(r[2])
    ]


def test_acquisition_only_spends_nothing_on_refreshes_or_rechecks():
    world = dict(DEV[0], cycles=3)
    k = cycles.run_world(
        world,
        SEED,
        cycles.idle_configurations()["shipped+idle"] | {cycles.ACQUIRE},
        generate=sw.harness_world,
    )
    assert k["tasks"]["refresh"] == k["tasks"]["recheck"] == 0
    kinds = {lk.get("candidate") for lk in k["looks"] if lk["kind"] == "idle"}
    assert kinds <= set(cycles.ACQUIRE_KINDS)
    per = {}
    for c, _kind, _ in k["launches"]:
        per[c] = per.get(c, 0) + 1
    assert all(per.get(c, 0) <= k["allowance"][c - 1] for c in range(1, 4))
