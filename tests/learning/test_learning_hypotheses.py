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


def _written(db, gap, *pairs, at=T0 + 10):
    hypotheses.write(db, gap, {"experiments": [(k, _outcome(k, c), "none", "V1") for k, c in pairs],
                               "no_change": None}, at)


def _finished(db, gap, at, *, kind="search", generic=False):
    """A finished experiment of the gap (written straight, no hypothesis moved), its outcome `none`: a search's best
    from no shape, on the gap's practice or on generic practice."""
    eid = record.add_experiment(db, gap, kind=kind, execution="search", verifier="verify-v1",
                                design={"seed": 1, "variants": [], "worlds": 0, "generic": generic},
                                budget={"decisions": 10}, now=at)
    record.start_experiment(db, eid, at)
    record.finish_experiment(db, eid, cost={"decisions": 10}, result={"control": "none"},
                             result_word="not_as_predicted", now=at)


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
    """Each evidence cause's shape is local to its cell (spec 20.3): acted_during_change and reference_late act at a
    gain share up to BUILDING (0.5, the change_building cell's edge) and defer or request the reference only above it;
    acted_on_few_readings defers only at readings since a settled outcome up to FEW (the few_readings cell's edge),
    and the table gives few_readings its own cell's shape only."""
    d = ("act", "test_reference", "defer")
    shapes = hypotheses.SHAPES
    assert hypotheses.BUILDING == 0.5
    assert hypotheses.FEW == pytest.approx(estimate.FEW_READINGS)
    building, few = estimate.CELLS["change_building"], estimate.CELLS["few_readings"]
    grid = [-1.0, -0.5, 0.0, 0.2, 0.49, 0.5, 0.500001, 0.51, 0.8, 1.5, 3.0]
    for g in grid:
        inside = building({"gain_share": g})
        assert (policy.choose(shapes["acted_during_change"], _x(gain_share=g), d) == "act") != inside
        assert policy.choose(shapes["acted_during_change"], _x(gain_share=g), ("act", "defer")) == \
            ("defer" if inside else "act")
        assert policy.choose(shapes["reference_late"], _x(gain_share=g), d) == ("test_reference" if inside else "act")
        assert policy.choose(shapes["reference_late"], _x(gain_share=g), ("act", "defer")) == \
            ("defer" if inside else "act")
    for n in range(0, 40):
        r = features._log_share(n, features.READINGS_CAP)          # readings_since as the features module makes it
        inside = few({"readings_since": r})
        assert (policy.choose(shapes["acted_on_few_readings"], _x(readings_since=r), d) == "act") != inside
    assert hypotheses.TABLE["few_readings"] == ("acted_on_few_readings", "readings_too_noisy")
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


@pytest.mark.parametrize("generic", [True, False])
def test_learning_hypotheses_generic_practice_carries_nothing_of_the_individual(generic):
    """Generic practice is the comparator: at `generic` no experiment, no shape among the starts, no explanation
    refuted or held, and a search on generic practice names no outcome; its twin on the gap's own practice holds
    "too noisy" on the same records."""
    db, gap = _gap("change_building")
    hypotheses.ensure(db, gap, T0 + 5)
    _written(db, gap, ("environment", "none"), ("environment", "none"))       # "too noisy" leads at HOLD or more
    before = hypotheses.odds(db, gap)
    _finished(db, gap, T0 + 11, generic=generic)
    assert (hypotheses.odds(db, gap) == before) == generic
    assert (hypotheses.next_experiment(db, gap, 2500)["stop"] == "held") != generic
    planned = hypotheses.plan(db, gap, 2500, 3, T0 + 12, generic=True)
    assert planned["experiments"] == [] and planned["spent"] == 0 and planned["no_change"] is None
    assert planned["starts"] == [] and planned["generic"]
    for k in range(2):                              # the shapes' odds under REFUTE, nothing moved yet
        _finished(db, gap, T0 + 13 + k, kind="environment")
    assert max(hypotheses.odds(db, gap)[label] for label in ("acted_during_change", "reference_late")) < \
        hypotheses.REFUTE
    hypotheses.write(db, gap, planned, T0 + 15)
    assert {st for _, _, st, _ in hypotheses.rows_of(db, gap)} == {"open"}           # generic: none moves
    hypotheses.write(db, gap, dict(planned, generic=False), T0 + 16)
    assert {label: st for _, label, st, _ in hypotheses.rows_of(db, gap)} == \
        {"acted_during_change": "refuted", "reference_late": "refuted", "readings_too_noisy": "open"}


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
    # the night's call site on practice as drawn before spec 20 (RECURSIVE R4-B): a handful of traces, so no match_min
    # and no matching step; the matching hands the explanations its table (tests/learning/test_learning_matched.py)
    monkeypatch.setattr(learning, "_match_min", lambda db: 0)
    monkeypatch.setattr(learning, "_match", lambda *a: (None, None))
    monkeypatch.setattr(learning, "_lacking", lambda db: [])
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


@pytest.mark.parametrize("short", [0, 1])
def test_learning_hypotheses_night_runs_no_experiment_unless_a_search_still_fits_after_it(night, monkeypatch, short):
    """RECURSIVE R4-B third: the experiments before the search run only when the night still holds, after their
    most (cycle.EXPERIMENTS_MOST) and the pool lives, a search of one evaluation and its test (candidate.least);
    `short` decisions under that, none runs and the search still does."""
    kit, cid = night
    left = config.load(kit.db).config.night["decisions"]        # the sets stage is the night's first to spend
    monkeypatch.setattr(candidate, "least", lambda conn, gap, **k: left - learning.EXPERIMENTS_MOST + short)
    _run(kit.db, cid)
    gap = kit.db.execute("SELECT id FROM learning_gaps WHERE cause='poor_decision'").fetchone()[0]
    kinds = [k for (k,) in kit.db.execute("SELECT kind FROM learning_experiments WHERE gap_id=? AND cycle_id IS NULL",
                                          (gap,))]
    assert "search" in kinds
    assert bool({"replay", "environment", "local_rl"} & set(kinds)) is (short == 0)


def test_learning_hypotheses_least_bounds_a_search_s_reserve_and_first_evaluation(night):
    """candidate.least, before any set is drawn, holds what the search's test reserve and one evaluation take."""
    kit, cid = night
    _run(kit.db, cid)
    gap = kit.db.execute("SELECT id FROM learning_gaps WHERE cause='poor_decision'").fetchone()[0]
    found = candidate.search(kit.db, gap, 10 ** 6, 5, now=NIGHT + 100, slice_budget=0)       # SMALL, partial
    st = found["state"]
    train = [practice.environment(st["signature"], s, generic=st["generic"], horizon=st["horizon"])
             for s in st["train"]["seeds"]]
    assert st["reserve"] + candidate._cost(train) <= candidate.least(kit.db, gap, **SMALL)


def test_learning_hypotheses_night_held_closes_and_later_outcomes_reopen(night, monkeypatch):
    """When the experiments find no shape better, the night closes the gap waiting for outcomes, "readings too noisy"
    held, named in the row and its odds in the gap's figures (what `show` prints, with the reason in plain words); no
    search is run. Later outcomes reopen it through the gap rule, and the night that takes it up again opens a new
    round: the held and dropped explanations open again and only experiments made since are weighed."""
    from neuroscifi.learning import cli as learning_cli
    from neuroscifi.learning import diagnose

    kit, cid = night
    real = hypotheses.run_environment
    monkeypatch.setattr(hypotheses, "run_environment", lambda *a, **k: dict(real(*a, **k), control="none"))
    monkeypatch.setattr(hypotheses, "run_replay", lambda db, gap: {"control": "none", "figures": {}, "decisions": 3,
                                                                   "variants": [], "seed": 0})
    learning.step(kit.db, cid, 1, now=NIGHT + 1)                                # detect: the gap investigated
    gap = kit.db.execute("SELECT id FROM learning_gaps WHERE cause='poor_decision'").fetchone()[0]
    _written(kit.db, gap, ("search", "none"), at=NIGHT + 1.5)   # an earlier night's search, its best from no shape
    for n in range(2, learning.N + 1):
        learning.step(kit.db, cid, n, now=NIGHT + n)
    status, word, values = kit.db.execute("SELECT status, next_word, next_values FROM learning_gaps WHERE id=?",
                                          (gap,)).fetchone()
    assert (status, word) == ("closed", "wait_for_outcomes")
    first = {label: st for _, label, st, _ in hypotheses.rows_of(kit.db, gap)}
    assert [label for label, st in first.items() if st == "held"] == ["readings_too_noisy"]
    assert record.gap_figures(values)["readings_too_noisy"] >= hypotheses.HOLD
    assert record.gap_figures(values)["failing"] == 3                          # diagnose's figures kept
    assert kit.db.execute("SELECT count(*) FROM learning_experiments WHERE gap_id=? AND kind='search' AND cycle_id "
                          "IS NULL", (gap,)).fetchone()[0] == 1                 # the earlier one only
    stopped = [json.loads(r).get("stopped") for (r,) in kit.db.execute(
        "SELECT result FROM learning_experiments WHERE cycle_id=?", (cid,)) if r]
    assert "readings_too_noisy" in stopped
    shown, lines = learning_cli._cmd_show(kit.db, type("Args", (), {"id": gap})(), NIGHT + 100)
    assert shown["figures"]["readings_too_noisy"] >= hypotheses.HOLD
    assert shown["closed_because"] == hypotheses.reason("readings_too_noisy")
    assert any("no change is proposed" in line for line in lines)
    # later outcomes: three more acts settled wrong after the close; the gap rule reopens the gap
    later = NIGHT + DAY
    for i, name in enumerate((CAMERA, OTHER, "cam-c")):
        kit.wrong(later + i, scope="camera:" + name, confident_errors=0.5)
    with store.write(kit.db):
        done = diagnose.open_or_update(kit.db, later + 100)
    assert [(e["gap"], e["reopened"], e["status"]) for e in done] == [(gap, True, "open")]
    assert record.gap_figures(kit.db.execute("SELECT next_values FROM learning_gaps WHERE id=?", (gap,)).fetchone()[0]
                              )["readings_too_noisy"] == 0
    # the night that takes it up again (detect: investigating, then ensure): a fresh round, weighed afresh
    with store.write(kit.db):
        record.move_gap(kit.db, gap, "open", "investigating", later + 200, next_word="search", next_values=[0.0])
        rows = hypotheses.ensure(kit.db, gap, later + 200)
    assert [label for _, label, _, _ in rows] == [label for label, st in first.items() if st in ("held", "dropped")]
    assert {st for _, _, st, _ in rows} == {"open"}
    assert hypotheses.outcomes(kit.db, gap) == []                               # the first round's are not weighed
    assert hypotheses.odds(kit.db, gap) == pytest.approx({label: p for _, label, _, p in rows}, abs=1e-6)
    assert hypotheses.next_experiment(kit.db, gap, 2500)["stop"] != "held"
    assert [label for label, _ in hypotheses.starts(kit.db, gap)] == \
        [label for _, label, _, _ in rows if label in hypotheses.SHAPES]


def _evaluated(monkeypatch):
    """The numbers every search evaluation lives (candidate._episodes' params), in order."""
    seen = []
    real = candidate._episodes

    def spy(envs, params, costs, *weights):        # the weights table since spec 20 (RECURSIVE R4-B)
        seen.append(None if params is None else tuple(params))
        return real(envs, params, costs, *weights)
    monkeypatch.setattr(candidate, "_episodes", spy)
    return seen


def _shapes_in(seen):
    return {label for label, numbers in hypotheses.SHAPES.items() if tuple(numbers) in seen}


@pytest.mark.parametrize("word", ["own", "generic"])
def test_learning_hypotheses_night_a_slice_evaluates_a_shape(night, monkeypatch, word):
    """The night's slices evaluate the explanations' shapes still open as starts of the product's search, on the
    gap's own practice; on generic practice (the comparator) none."""
    import dataclasses

    kit, cid = night
    if word == "generic":
        config.save(kit.db, dataclasses.replace(config.load(kit.db).config, practice="generic"), NIGHT, by="test")
    seen = _evaluated(monkeypatch)
    _run(kit.db, cid)
    gap = kit.db.execute("SELECT id FROM learning_gaps WHERE cause='poor_decision'").fetchone()[0]
    assert tuple(candidate.DEFER_EVERYTHING) in seen                            # the search ran its starts
    if word == "generic":
        assert _shapes_in(seen) == set()
    else:
        live = [label for label, _ in hypotheses.starts(kit.db, gap)]
        assert live and _shapes_in(seen) == set(live)


def test_learning_hypotheses_a_restart_between_sets_and_slice_keeps_the_starts(night, monkeypatch):
    """The shapes are not carried in the cursor: a restart after the sets stage (a fresh connection to the same
    file) rebuilds the same starts, and its slices evaluate them."""
    kit, cid = night
    for n in (1, 2):
        learning.step(kit.db, cid, n, now=NIGHT + n)
    gap = kit.db.execute("SELECT id FROM learning_gaps WHERE cause='poor_decision'").fetchone()[0]

    def starts(db):
        stage, cursor = learning._stage_of(db, cid, 3)
        assert stage == "slice"
        cursor.pop("ran")
        cursor.pop("stopped", None)
        return [(label, None if p is None else tuple(p)) for label, p in learning._decode(db, gap, cursor)["starts"]]
    before = starts(kit.db)
    other = store.open_existing(kit.db.execute("PRAGMA database_list").fetchone()[2])
    try:
        after = starts(other)
        shaped = [label for label, _ in after if label in hypotheses.SHAPES]
        assert after == before and shaped == [label for label, _ in hypotheses.starts(other, gap)] and shaped
        seen = _evaluated(monkeypatch)
        for n in range(3, learning.N + 1):
            learning.step(other, cid, n, now=NIGHT + n)
        assert _shapes_in(seen) == set(shaped)
    finally:
        other.close()


def test_learning_hypotheses_a_gap_moved_during_the_sets_is_charged_what_was_computed(night, monkeypatch):
    """The gap moves while the sets stage computes (after the experiments and the search's sets were drawn): the
    stage stops `gap_moved` and its row is charged the simulated decisions it computed, the experiments' and the
    sets' probes, not 0."""
    kit, cid = night
    computed = []
    real_plan, real_search = hypotheses.plan, candidate.search

    def plan(db, gap, *a, **k):
        out = real_plan(db, gap, *a, **k)
        computed.append(out["spent"])
        with store.write(kit.db):                   # the gap moves while the stage computes, no lock held
            record.move_gap(kit.db, gap, "investigating", "closed", NIGHT + 2, next_word="wait_for_outcomes",
                            next_values=[0.0])
        return out

    def search(*a, **k):
        out = real_search(*a, **k)
        computed.append(out["spent"])
        return out
    monkeypatch.setattr(hypotheses, "plan", plan)
    monkeypatch.setattr(candidate, "search", search)
    learning.step(kit.db, cid, 1, now=NIGHT + 1)
    out = learning.step(kit.db, cid, 2, now=NIGHT + 2)
    result, cost = kit.db.execute("SELECT result, cost FROM learning_experiments WHERE cycle_id=? AND substep=2",
                                  (cid,)).fetchone()
    assert json.loads(result)["stopped"] == "gap_moved"
    assert len(computed) == 2 and computed[0] > 0
    assert out == {"n": sum(computed)} and json.loads(cost)["decisions"] == sum(computed)
    assert learning.spent(kit.db, cid)["decisions"] == sum(computed)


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
