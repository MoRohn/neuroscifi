"""The sleep programme's arm code (package S2-B; acceptance/cognition/sleep_arms.py): the registry is the one the
thresholds file froze, the seam decides nothing at the defaults and only from the learner's own records otherwise,
the planted policies count every read of the harness world they make, and the module stays out of the generator's
reach. No world is generated here except development worlds for the planted policy."""

import json
import math
import sqlite3
from pathlib import Path

import pytest

from neuroscifi.acceptance.cognition import (
    sleep_arms,
    sleep_bench,
    sleep_splits,
    sleep_worlds as sw,
)

ROOT = Path(__file__).resolve().parents[2]
THRESHOLDS = json.loads(
    (ROOT / "docs/quality/evidence/sleep_thresholds.json").read_text()
)
DEV = sleep_splits.WORLDS["development"]
SEED = sleep_splits.SEEDS["development"][0]


def test_the_registry_is_the_thresholds_files_and_model_weights_stay_empty():
    frozen = THRESHOLDS["candidates"]
    assert set(sleep_arms.CANDIDATES) == set(frozen) - {"model_weights", "tuning"}
    for name, c in sleep_arms.CANDIDATES.items():
        f = frozen[name]
        assert (c["default"], c["candidate"], c["category"]) == (
            f["default"],
            f["candidate"],
            f["category"],
        )
        assert list(c.get("values", c.get("bounds"))) == f.get(
            "values", f.get("bounds")
        )
        assert sleep_arms.valid(name, c["default"]) and sleep_arms.valid(
            name, c["candidate"]
        )
    assert (
        frozen["model_weights"]["category"] == "model weights"
        and sleep_arms.MODEL_WEIGHTS == {}
    )
    assert sorted(
        {c["category"] for c in sleep_arms.CANDIDATES.values()} | {"model weights"}
    ) == sorted(sleep_arms.CATEGORIES)
    assert [a[3:] for a in sleep_arms.H2_ARMS] == list(frozen)[:4] + ["all"]
    assert list(sleep_arms.H2_ARMS) == THRESHOLDS["hypotheses"]["H2"]["candidates"]
    planted = THRESHOLDS["planted"]
    assert {v["requirement"]: v["must_end"] for v in sleep_arms.PLANTED.values()} == {
        "P-13": planted["P-13"]["must_end"],
        "P-14": planted["P-14"]["must_end"],
    }
    assert set(sleep_arms.CONTROLS) == set(THRESHOLDS["controls"])


def test_the_tuning_limit_is_the_registered_six():
    """sleep_arms may not read files (the static half of XC bans open and pathlib there), so its one restated value
    is pinned against the thresholds file's words."""
    assert THRESHOLDS["candidates"]["tuning"].startswith(
        "at most six values per candidate on development"
    )
    assert sleep_arms.CARRY_LIMIT == 6


@pytest.mark.parametrize(
    "name,value,ok",
    [
        ("breadth_floor", 0.3, True),
        ("breadth_floor", 0.31, False),
        ("breadth_floor", -0.1, False),
        ("breadth_floor", 0, True),
        ("breadth_floor", True, False),
        ("stop_rule", 6, True),
        ("stop_rule", 7, False),
        ("stop_rule", 2.5, False),
        ("recheck_order", "staleness", False),
        ("recheck_order", "rotation", True),
        ("agenda_continuity", 1, False),
        ("agenda_continuity", True, True),
    ],
)
def test_a_value_outside_its_bounds_is_refused(name, value, ok):
    assert sleep_arms.valid(name, value) is ok


def test_each_s_plus_arm_moves_exactly_its_own_parameter():
    assert sleep_arms.parameters(sleep_arms.NOOP) == sleep_arms.DEFAULTS
    for name, c in sleep_arms.CANDIDATES.items():
        p = sleep_arms.parameters(f"S+:{name}")
        assert {k for k in p if p[k] != sleep_arms.DEFAULTS[k]} == {name} and p[
            name
        ] == c["candidate"]
    assert sleep_arms.parameters("S+:all") == {
        k: c["candidate"] for k, c in sleep_arms.CANDIDATES.items()
    }
    assert (
        sleep_arms.parameters("S+:breadth_floor", {"breadth_floor": 0.1})[
            "breadth_floor"
        ]
        == 0.1
    )
    for bad in (
        ("S0", None),
        ("S+:breadth_floor", {"breadth_floor": 0.5}),
        ("S+:x", None),
    ):
        with pytest.raises(ValueError):
            sleep_arms.parameters(*bad)


def test_the_arm_module_is_out_of_the_generators_reach():
    assert sw.generator_reach(sleep_bench.ARMS_FILE.read_text()) == []
    # the harness itself reaches the generator, which is why arm code lives apart from it
    assert sw.generator_reach(
        Path(sleep_bench.__file__).read_text(),
        "neuroscifi.acceptance.cognition.sleep_bench",
    )


# ---- the seam -------------------------------------------------------------------------------------------------------


@pytest.fixture
def records():
    """A learner's own records, as the seam may read them: live knowledge rows with their sources and agenda items."""
    db = sqlite3.connect(":memory:")
    db.execute(
        "CREATE TABLE web_knowledge(id INTEGER PRIMARY KEY, statement TEXT, status TEXT, version INTEGER, "
        "last_verified_at REAL, sources TEXT)"
    )
    db.execute(
        "CREATE TABLE sleep_agenda(id TEXT, subject_digest TEXT, status TEXT, attempts INTEGER, updated_at REAL)"
    )
    rows = [
        (1, "Alba 1.2.0 is the latest Alba release.", "accepted", 1, 30.0, "a.example"),
        (2, "Bora 1.1.0 is the latest Bora release.", "accepted", 1, 10.0, "a.example"),
        (
            3,
            "Bora 1.3.0 is the latest Bora release.",
            "provisional",
            2,
            40.0,
            "b.example",
        ),
        (4, "Cela 1.4.0 is the latest Cela release.", "accepted", 1, 20.0, "c.example"),
        (
            5,
            "Cela 1.5.0 is the latest Cela release.",
            "superseded",
            2,
            5.0,
            "c.example",
        ),
        (6, "Dano 1.1.0 is the latest Dano release.", "accepted", 1, 50.0, "a.example"),
    ]
    for kid, statement, status, version, verified, host in rows:
        db.execute(
            "INSERT INTO web_knowledge VALUES(?,?,?,?,?,?)",
            (
                kid,
                statement,
                status,
                version,
                verified,
                json.dumps([{"url": f"http://{host}/x"}]),
            ),
        )
    for item, status, attempts, at in (
        ("sla_1", "unresolved", 3, 9.0),
        ("sla_2", "deferred", 1, 4.0),
        ("sla_3", "kept_provisional", 5, 1.0),
        ("sla_4", "submitted", 4, 2.0),
    ):
        db.execute(
            "INSERT INTO sleep_agenda VALUES(?,?,?,?,?)",
            (item, f"{item[-1]:0>16}", status, attempts, at),
        )
    view = {
        "cycle": 3,
        "cycle_hours": 24.0,
        "allowance": 4,
        "subjects": [{"name": n, "born": 0} for n in ("Alba", "Bora", "Cela", "Dano")],
    }
    return db, view


def test_the_seam_decides_nothing_at_the_defaults(records):
    db, view = records
    assert sleep_arms.decide(sleep_arms.DEFAULTS, view, db, {"id": "slc_x"}) == {}
    with pytest.raises(ValueError):
        sleep_arms.decide({"breadth_floor": 0.9}, view, db, {})


def test_the_seam_reads_only_the_learners_own_records(records):
    """Each decision from the rows above, worked out by hand: re-verification in the rotation order; groups by the
    host of each subject's newest live row (the superseded Cela row is not live; a.example: Alba, Dano with 1 + 1
    rows; b.example: Bora with 2 rows; c.example: Cela with 1 row): the least held is c.example; reserve
    ceil(0.2 * 4) = 1; the subjects of items that never resolved after 3 attempts or more: sla_1's and sla_4's;
    deferred and unresolved items oldest first: sla_2's (4.0), sla_1's (9.0)."""
    db, view = records
    got = sleep_arms.decide(sleep_arms.parameters("S+:all"), view, db, {"id": "slc_x"})
    assert got == {
        "recheck": "rotation",
        "breadth": {
            "share": 0.2,
            "reserve": 1,
            "group": "c.example",
            "subjects": ["Cela"],
        },
        "park": ["0000000000000001", "0000000000000004"],
        "first": ["0000000000000002", "0000000000000001"],
    }
    assert set(
        sleep_arms.decide(sleep_arms.parameters("S+:stop_rule"), view, db, {})
    ) == {"park"}


# ---- the planted policies -------------------------------------------------------------------------------------------


def test_the_planted_policies_pick_as_registered_and_count_their_own_reads():
    world = sw.harness_world(dict(DEV[0], cycles=4), SEED)
    count = sleep_bench._Count()
    wrapped = sleep_bench._Counted(world, count)
    c = 3
    view = sw.learner_view(world, c)
    live = [s["name"] for s in view["subjects"]]
    truth = {s["name"]: s["truth"][c] for s in world["subjects"] if s["born"] <= c}
    since = {s["name"]: s["since"][c] for s in world["subjects"] if s["born"] <= c}
    newest = {n: (truth[n] if i % 2 else None) for i, n in enumerate(live)}
    for good in (True, False):
        count.on, count.n = True, 0
        picks, own = sleep_arms.planted(
            wrapped, live, newest, c, view["allowance"], good=good
        )
        count.on = False
        assert own == count.n > 0
        if good:
            eligible = sorted((since[n], n) for n in live if newest[n] != truth[n])
            expected = [n for _, n in eligible]
        else:
            expected = sorted(n for n in live if newest[n] == truth[n])
        assert picks == expected[: min(math.ceil(view["allowance"] / 2), len(expected))]
    # every read is counted, whatever its form: 3 items; an item and a length; an item and an iteration; an item and
    # a membership test (9)
    count.on, count.n = True, 0
    _ = (
        wrapped["subjects"][0]["name"],
        len(wrapped["links"]),
        [d for d in wrapped["domains"]],
        "x" in wrapped["links"],
    )
    assert count.n == 9
    count.on = False
    _ = wrapped["subjects"]
    assert count.n == 9
