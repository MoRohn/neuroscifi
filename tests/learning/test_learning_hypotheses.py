"""A gap's explanations and the experiment that tells them apart (RECURSIVE R4-A, spec 6 "Explanations and
experiments" and "curriculum", 19.6; the additions of 2026-12-09, item 2): the table's form (each evidence cause has
an act-where-safe explanation and "readings too noisy"), the shapes act where the features say it is safe, rows
written before any experiment, the stated likelihood update, the expected information, the stop rules, "readings too
noisy" winning to `no_change` (in memory and in the night through learning/cycle.py's call site), the default night
otherwise, and the curriculum's shares."""
import functools
import json
import sys
from pathlib import Path

import pytest

from learning_gapkit import CAMERA, DAY, OTHER, T0, Kit
from neuroscifi.instance import evidence, executive, schema, store
from neuroscifi.learning import candidate, config, estimate, features, hypotheses, policy, practice, record
from neuroscifi.learning import cycle as learning
from neuroscifi.sleep import cycle

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sleep"))
import sleep_testkit as sk  # noqa: E402

SMALL = {"n_train": 4, "n_test": 8, "horizon": 8}
NIGHT = T0 + DAY + 60
SIG = {"stratum": "d.mechanism", "noise": 0.1, "change_rate": 1.5, "reference_reliability": 0.7, "cost_vector": "V1"}
G, R = features.NAMES.index("gain_share"), features.NAMES.index("readings_since")


def _gap(cause, stratum="d.mechanism"):
    db = store.create(":memory:", T0)
    config.save(db, config.LearningConfig(mode="propose"), T0, by="test")
    evidence.start_epoch(db, "e", T0)
    executive.decide(db, "e", T0 + 1, record=True)
    first = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
    gap = record.open_gap(db, stratum=stratum, cause=cause, origin="planted", now=T0 + 2, refs=[("decision", first)],
                          boundary={"state_version": 0, "horizon": 0, "settled": 0, "wrong": 0})
    record.move_gap(db, gap, "open", "investigating", T0 + 3, next_word="search", next_values=[0.0])
    return db, gap


def _outcome(kind, control):
    return {"control": control, "figures": {}, "decisions": 10, "variants": [], "seed": 0}


def _written(db, gap, *pairs):
    hypotheses.write(db, gap, {"experiments": [(k, _outcome(k, c), "none", "V1") for k, c in pairs],
                               "no_change": None}, T0 + 10)


def test_learning_hypotheses_table_forms():
    assert set(hypotheses.TABLE) == set(schema.LEARNING_CAUSES)
    for cause, labels in hypotheses.TABLE.items():
        assert 2 <= len(labels) <= 4 and len(set(labels)) == len(labels)
        assert set(labels) <= set(record.HYPOTHESIS_LABELS)
        assert "readings_too_noisy" in labels
        for label in labels:
            assert label in hypotheses.WORDS and (label in hypotheses.SHAPES) != (label in hypotheses.REASONS)
    for cause in estimate.CELLS:                    # spec 19.6's evidence causes
        assert {"acted_during_change", "acted_on_few_readings"} & set(hypotheses.TABLE[cause])
    for cause in ("change_building", "few_readings", "poor_decision", "missing_information", "mistaken_belief"):
        assert any(label in hypotheses.SHAPES for label in hypotheses.TABLE[cause])
    assert record.HYPOTHESIS_LABELS == schema.LEARNING_HYPOTHESIS_LABELS
    assert set(record.HYPOTHESIS_LABELS) <= record.JSON_WORDS


def _x(**values):
    x = [0.0] * features.SIZE
    for name, v in values.items():
        x[features.NAMES.index(name)] = v
    return x


def test_learning_hypotheses_shapes_act_where_safe():
    """acted_during_change acts below BUILDING's gain share and defers above; reference_late requests the reference
    there where it may; acted_on_few_readings waits until the readings since a settled outcome pass FEW."""
    d = ("act", "test_reference", "defer")
    shapes = hypotheses.SHAPES
    assert policy.choose(shapes["acted_during_change"], _x(gain_share=-0.9), d) == "act"
    assert policy.choose(shapes["acted_during_change"], _x(gain_share=0.2), d) == "defer"
    assert policy.choose(shapes["acted_during_change"], _x(gain_share=0.2), ("act", "defer")) == "defer"
    assert policy.choose(shapes["reference_late"], _x(gain_share=-0.9), d) == "act"
    assert policy.choose(shapes["reference_late"], _x(gain_share=0.2), d) == "test_reference"
    assert policy.choose(shapes["reference_late"], _x(gain_share=0.2), ("act", "defer")) == "defer"
    assert policy.choose(shapes["acted_on_few_readings"], _x(readings_since=hypotheses.FEW - 0.01), d) == "defer"
    assert policy.choose(shapes["acted_on_few_readings"], _x(readings_since=hypotheses.FEW + 0.01), d) == "act"
    assert policy.choose(shapes["threshold_too_strict"], _x(gain_share=-0.2), d) == "act"
    assert policy.choose(shapes["threshold_too_strict"], _x(gain_share=0.2), d) == "defer"
    for numbers in shapes.values():
        assert len(numbers) == policy.SIZE and policy.check(numbers) == numbers


def test_learning_hypotheses_rows_and_the_likelihood_update():
    db, gap = _gap("change_building")
    rows = hypotheses.ensure(db, gap, T0 + 5)
    assert [r[1] for r in rows] == list(hypotheses.TABLE["change_building"])
    assert [r[3] for r in rows] == [0.4, 0.4, 0.2] and all(r[2] == "open" for r in rows)
    assert hypotheses.ensure(db, gap, T0 + 6) == rows                       # written once
    preds = dict(db.execute("SELECT label, predictions FROM learning_hypotheses WHERE gap_id=?", (gap,)).fetchall())
    assert json.loads(preds["acted_during_change"])["environment"] == candidate.KEEP_MIN_GAIN
    assert json.loads(preds["readings_too_noisy"])["environment"] == 0.0
    _written(db, gap, ("environment", "none"))
    # q = 0.4 over three outcomes: the predicted one 0.4 + 0.6 / 3 = 0.6, any other 0.2
    want = {"acted_during_change": 0.08 / 0.28, "reference_late": 0.08 / 0.28, "readings_too_noisy": 0.12 / 0.28}
    assert hypotheses.odds(db, gap) == pytest.approx(want)
    _written(db, gap, ("environment", "acted_during_change"))
    p = {"acted_during_change": 0.08 * 0.6, "reference_late": 0.08 * 0.2, "readings_too_noisy": 0.12 * 0.2}
    assert hypotheses.odds(db, gap) == pytest.approx({k: v / sum(p.values()) for k, v in p.items()})
    first = db.execute("SELECT min(created_at), min(rowid) FROM learning_hypotheses WHERE gap_id=?", (gap,)).fetchone()
    exp = db.execute("SELECT min(created_at), min(rowid) FROM learning_experiments WHERE gap_id=?", (gap,)).fetchone()
    assert first[0] <= exp[0]


def test_learning_hypotheses_information():
    assert hypotheses.information({"acted_during_change": 1.0, "readings_too_noisy": 0.0}, "environment") == \
        pytest.approx(0.0, abs=1e-12)
    even = {"acted_during_change": 0.5, "readings_too_noisy": 0.5}
    for kind in hypotheses.KINDS:
        bits = hypotheses.information(even, kind)
        assert 0 < bits <= 1.0
    assert hypotheses.information(even, "local_rl") > hypotheses.information(even, "replay")    # by QUALITY


def test_learning_hypotheses_stop_rules(monkeypatch):
    db, gap = _gap("change_building")
    hypotheses.ensure(db, gap, T0 + 5)
    assert hypotheses.weight(db, gap) == hypotheses.WEIGHT_MIN                  # no trace of its stratum
    assert hypotheses.next_experiment(db, gap, 0)["stop"] == "budget"
    assert hypotheses.next_experiment(db, gap, 100, before_search=True)["stop"] == "budget"
    floor = hypotheses.FLOOR
    monkeypatch.setattr(hypotheses, "FLOOR", hypotheses.information(hypotheses.odds(db, gap), "environment"))
    assert hypotheses.next_experiment(db, gap, 2500, before_search=True)["stop"] == "floor"    # weighed under it
    monkeypatch.setattr(hypotheses, "FLOOR", floor)
    monkeypatch.setattr(hypotheses, "weight", lambda db, gap: 1.0)              # a stratum decided every time
    first = hypotheses.next_experiment(db, gap, 2500, before_search=True)
    assert first["word"] == "environment" and first["stop"] is None
    prior = hypotheses._prior(db, gap)
    # up, then down for the leader, with every kind that fits (the environment only, at this budget) run already
    seen = [("environment", "acted_during_change"), ("environment", "none")]
    assert hypotheses._choose(db, gap, prior, seen, 1500, True)["stop"] == "opposite"
    assert hypotheses._choose(db, gap, prior, seen, 2500, False)["stop"] is None          # the search not yet run
    _written(db, gap, ("environment", "none"), ("environment", "none"))
    assert hypotheses.next_experiment(db, gap, 2500)["stop"] != "held"       # no search of the gap has finished
    _written(db, gap, ("search", "none"))
    held = hypotheses.next_experiment(db, gap, 2500)
    assert held["stop"] == "held" and max(held["odds"], key=held["odds"].get) == "readings_too_noisy"
    assert held["odds"]["readings_too_noisy"] >= hypotheses.HOLD


def test_learning_hypotheses_noisy_can_win(monkeypatch):
    """When the environment experiment and the first night's search find no shape better, "readings too noisy" is held
    (the fourth stop, `held`) on the second night (one environment a night within PLAN_MOST; the odds add up over
    nights), the others dropped, no start is added and the reason is a plain sentence."""
    db, gap = _gap("change_building")
    hypotheses.ensure(db, gap, T0 + 5)
    real = hypotheses.run_environment
    monkeypatch.setattr(hypotheses, "run_environment", lambda *a, **k: dict(real(*a, **k), control="none"))
    first = hypotheses.plan(db, gap, 2500, 3, T0 + 6, signature=SIG)
    assert [k for k, *_ in first["experiments"]] == ["environment"] and first["no_change"] is None
    assert 0 < first["spent"] and hypotheses.cost(db, gap, "environment", 2500) <= hypotheses.PLAN_MOST
    assert {label for label, _ in first["starts"]} == {"acted_during_change", "reference_late"}
    hypotheses.write(db, gap, first, T0 + 7)
    _written(db, gap, ("search", "none"))           # the first night's search: its best came from no shape
    second = hypotheses.plan(db, gap, 2500, 4, T0 + 8, signature=SIG)
    assert second["experiments"] == [] and second["spent"] == 0                # held before any experiment
    assert second["no_change"] == "readings_too_noisy" and second["starts"] == []
    assert second["odds"]["readings_too_noisy"] >= hypotheses.HOLD
    hypotheses.write(db, gap, second, T0 + 9)
    status = {label: st for _, label, st, _ in hypotheses.rows_of(db, gap)}
    assert status == {"readings_too_noisy": "held", "acted_during_change": "dropped", "reference_late": "dropped"}
    sentence = hypotheses.reason("readings_too_noisy")
    assert "no change is proposed" in sentence and "_" not in sentence
    assert hypotheses.starts(db, gap) == []


def test_learning_hypotheses_plan_adds_the_shapes_to_the_search():
    db, gap = _gap("few_readings")
    hypotheses.ensure(db, gap, T0 + 5)
    planned = hypotheses.plan(db, gap, 2500, 4, T0 + 6, signature=SIG)
    assert planned["no_change"] is None
    assert {label for label, _ in planned["starts"]} <= {"acted_on_few_readings", "acted_during_change"}
    assert planned["starts"] and all(len(p) == policy.SIZE for _, p in planned["starts"])
    before = db.execute("SELECT count(*) FROM learning_experiments").fetchone()[0]
    assert before == 0                                                          # plan() writes nothing
    ids = hypotheses.write(db, gap, planned, T0 + 7)
    assert len(ids) == len(planned["experiments"])
    for (design, result, cost) in db.execute("SELECT design, result, cost FROM learning_experiments"):
        assert "control" in json.loads(design)["prediction"] and "control" in json.loads(result)
        assert json.loads(cost)["decisions"] > 0


def test_learning_hypotheses_generic_practice_runs_no_experiment():
    """At learning practice `generic` nothing is run on worlds that are not the gap's: no experiment, no `no_change`,
    the shapes still added to the search's starts."""
    db, gap = _gap("change_building")
    hypotheses.ensure(db, gap, T0 + 5)
    _written(db, gap, ("environment", "none"), ("environment", "none"))       # "too noisy" leads at HOLD or more
    planned = hypotheses.plan(db, gap, 2500, 3, T0 + 6, generic=True)
    assert planned["experiments"] == [] and planned["spent"] == 0 and planned["no_change"] is None
    assert [label for label, _ in planned["starts"]] == ["acted_during_change", "reference_late"]


@pytest.fixture
def night(tmp_path, monkeypatch):
    """The cycle tests' planted individual (a poor_decision gap from three wrong acts), sleep on, the gate open."""
    kit = Kit(tmp_path)
    for name, count in zip((CAMERA, OTHER, "cam-c"), (39, 6, 6)):      # as tests/learning/test_learning_cycle.py
        for i in range(count):
            kit.read("camera", name, 0 if i % 3 == 2 else 1)
    for i, name in enumerate((CAMERA, OTHER, "cam-c")):
        kit.wrong(T0 + 100 + i, scope="camera:" + name, confident_errors=0.5)
    for i in range(10):
        kit.request(T0 + 2000 + i, outcome="informative" if i == 0 else "unanswered")
    for i in range(5):
        kit.change(f"camera:cam-z{i}", kit.horizon(), T0 + 3000 + i)
    sk.sleep_on(kit.db, at=T0 + 5000)
    sk.open_gate(monkeypatch)
    monkeypatch.setattr(learning, "_seed", lambda cycle_id: 11)
    monkeypatch.setattr(candidate, "search", functools.partial(candidate.search, **SMALL))
    opened = cycle.start_now(kit.db, NIGHT, by="owner:test")
    assert opened["action"] == "opened"
    yield kit, opened["cycle"]
    kit.db.close()


def _run(db, cid):
    return [learning.step(db, cid, n, now=NIGHT + n) for n in range(1, learning.N + 1)]


def test_learning_hypotheses_night_default_path(night):
    """The night: the gap's explanations written at detect, before any experiment; the experiments they call for
    (a replay first: the owner's gap) before the search; the search as before, its decisions counted with theirs."""
    kit, cid = night
    out = _run(kit.db, cid)
    gap = kit.db.execute("SELECT id FROM learning_gaps WHERE cause='poor_decision'").fetchone()[0]
    labels = [label for _, label, _, _ in hypotheses.rows_of(kit.db, gap)]
    assert labels == list(hypotheses.TABLE["poor_decision"])
    made = kit.db.execute("SELECT max(created_at) FROM learning_hypotheses WHERE gap_id=?", (gap,)).fetchone()[0]
    kinds = kit.db.execute("SELECT kind, created_at FROM learning_experiments WHERE gap_id=? AND cycle_id IS NULL "
                           "ORDER BY rowid", (gap,)).fetchall()
    order = [k for k, _ in kinds]
    # the search's row is begun first (its sets drawn with no lock held); the experiments run before it are written
    # under the same write lock, finished, at the same instant
    assert "replay" in order and "search" in order and all(t >= made for _, t in kinds)
    before = kit.db.execute("SELECT kind, state, finished_at FROM learning_experiments WHERE gap_id=? AND cycle_id "
                            "IS NULL AND kind IN ('replay','environment','local_rl')", (gap,)).fetchall()
    searched = kit.db.execute("SELECT created_at FROM learning_experiments WHERE gap_id=? AND kind='search' AND "
                              "cycle_id IS NULL", (gap,)).fetchone()[0]
    assert before and all(state == "done" and at <= searched for _, state, at in before)
    assert sum(r.get("n", 0) for r in out) == learning.spent(kit.db, cid)["decisions"]


def test_learning_hypotheses_night_no_change(night, monkeypatch):
    """When the experiments find no shape better, the night moves the gap to no_change, waiting for outcomes, with
    "readings too noisy" held and named in the row; no search is run."""
    kit, cid = night
    real = hypotheses.run_environment
    monkeypatch.setattr(hypotheses, "run_environment", lambda *a, **k: dict(real(*a, **k), control="none"))
    monkeypatch.setattr(hypotheses, "run_replay", lambda db, gap: {"control": "none", "figures": {}, "decisions": 3,
                                                                   "variants": [], "seed": 0})
    learning.step(kit.db, cid, 1, now=NIGHT + 1)                                # detect: the gap investigated
    gap = kit.db.execute("SELECT id FROM learning_gaps WHERE cause='poor_decision'").fetchone()[0]
    _written(kit.db, gap, ("search", "none"))       # an earlier night's search of the gap, its best from no shape
    for n in range(2, learning.N + 1):
        learning.step(kit.db, cid, n, now=NIGHT + n)
    gap, status, word = kit.db.execute("SELECT id, status, next_word FROM learning_gaps WHERE cause='poor_decision'"
                                       ).fetchone()
    assert (status, word) == ("no_change", "wait_for_outcomes")
    held = [label for _, label, st, _ in hypotheses.rows_of(kit.db, gap) if st == "held"]
    assert held == ["readings_too_noisy"]
    assert kit.db.execute("SELECT count(*) FROM learning_experiments WHERE gap_id=? AND kind='search' AND cycle_id "
                          "IS NULL", (gap,)).fetchone()[0] == 1                 # the earlier one only
    stopped = [json.loads(r).get("stopped") for (r,) in kit.db.execute(
        "SELECT result FROM learning_experiments WHERE cycle_id=?", (cid,)) if r]
    assert "readings_too_noisy" in stopped


def _pool(n=40):
    return practice.variants({"stratum": "d.camera"}, range(500, 500 + 40 * n), n, horizon=8)[0]


def _eligible(pool, results, low, high):
    groups = {}
    for e, r in zip(pool, results):
        groups.setdefault(hypotheses._structure(e), []).append(r > 0)
    return sum(len(v) for v in groups.values() if low <= sum(v) / len(v) <= high)


def test_learning_hypotheses_curriculum_shares():
    pool = _pool()
    picked = hypotheses.curriculum(pool, [1.0] * len(pool), 10, seed=1)
    assert len(picked) == 10 and len({e["digest"] for e, _, _ in picked}) == 10
    assert all(a is None for _, _, a in picked)                    # all mastered: no assistance
    assert {t for _, t, _ in picked} <= set(hypotheses.CURRICULUM)
    assert sum(t == "replay" for _, t, _ in picked) >= 1
    failing = hypotheses.curriculum(pool, [-1.0] * len(pool), 20, seed=1)
    assisted = [a for e, _, a in failing if e["design"]["onset"] is not None]
    assert any(a is not None for a in assisted)                     # all failing: assistance given at times
    assert sum(t == "split" for _, t, _ in failing) >= 1
    half = [1.0 if i % 2 else -1.0 for i in range(len(pool))]
    near = _eligible(pool, half, *hypotheses.BOUNDARY)
    mixed = hypotheses.curriculum(pool, half, 10, seed=2)
    # 40 % of 10 places at the 30-70 % boundary (4), and the place the rounding leaves goes first in CURRICULUM's order
    assert sum(t == "boundary" for _, t, _ in mixed) == min(5, near)
    only = hypotheses.curriculum(pool, half, 10, shares={k: float(k == "boundary") for k in hypotheses.SHARES},
                                 seed=3)
    assert len(only) == 10 and sum(t == "boundary" for _, t, _ in only) == min(10, near)
    tried = {hypotheses._structure(e) for e in pool}
    assert not any(t == "untried" for _, t, _ in hypotheses.curriculum(pool, half, 4, seed=2, tried=tried))
    for bad in ({"boundary": 1.0}, dict(hypotheses.SHARES, replay=-0.1)):
        with pytest.raises(ValueError):
            hypotheses.curriculum(pool, half, 10, shares=bad)
    with pytest.raises(ValueError):
        hypotheses.curriculum(pool, half[:-1], 10)
