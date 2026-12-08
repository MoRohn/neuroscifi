"""The sleep programme's harness and its script (package S2-B; sleep_bench.py, scripts/bench_sleep.py): every arm
runs at the same allowance and receives no truth, through any path the vehicle offers; the sleep step drives the
real neuroscifi.sleep cycle and its phases; the four candidates reach the real phase C through the harness's
connector only; the verdict function gives each word on synthetic records, with H1's drop set apart from H2's; the
planted controls end as registered on a small development run and the cheater is caught; a held-out set opens only
through its gate, before anything is generated; Part 2's sizing; the policy file is the one phase E reads.
Development seeds only; no held-out world is generated, loaded or scored."""

import gzip
import hashlib
import importlib.util
import json
import math
import sqlite3
import statistics
import types
from pathlib import Path

import pytest

from neuroscifi.acceptance.cognition import (
    cycles,
    sleep_arms,
    sleep_bench as sb,
    sleep_splits,
    sleep_worlds as sw,
)
from neuroscifi.acceptance.mcs import rule, stats

ROOT = Path(__file__).resolve().parents[2]
THRESHOLDS = json.loads(
    (ROOT / "docs/quality/evidence/sleep_thresholds.json").read_text()
)
PHASES_AFTER_C = ("synthesise", "improve", "close")


def _script():
    spec = importlib.util.spec_from_file_location(
        "bench_sleep", ROOT / "scripts" / "bench_sleep.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bench = _script()


@pytest.fixture(scope="module")
def small():
    """Every arm on the first two development instances, three cycles."""
    rows = [
        sb.run_instance(spec, seed, sb.ARMS, stats, cycles=3)
        for spec, seed in sb.instances("development", 2)
    ]
    return {
        "split": "development",
        "arms": list(sb.ARMS),
        "instances": rows,
        "digests": sb.digests(),
    }


def test_every_arm_runs_and_the_instances_are_the_development_seeds_in_order(small):
    assert [(i["world"], i["seed"]) for i in small["instances"]] == [
        ("sl-dev-even", 1001),
        ("sl-dev-skewed", 1001),
    ]
    assert not [
        (a, r["failed"])
        for i in small["instances"]
        for a, r in i["arms"].items()
        if "failed" in r
    ]


def test_every_vehicle_arm_holds_the_same_allowance_and_never_exceeds_it(small):
    for inst in small["instances"]:
        rows = {a: inst["arms"][a] for a in sb.VEHICLE_ARMS}
        allowances = {tuple(r["allowance"]) for r in rows.values()}
        assert len(allowances) == 1
        for arm, r in rows.items():
            assert r["z_allow"] == 0, arm
            assert all(t <= a for t, a in zip(r["tasks_per_cycle"], r["allowance"])), (
                arm
            )
        # the planted arms spend k(c) of it before the tick, the rest is the tick's and the idle investigation's
        planted = rows["S+:planted-good"]["reads"]["per_cycle"]
        assert all(
            p["k"] <= math.ceil(a / 2) for p, a in zip(planted, rows["E"]["allowance"])
        )
        assert (
            rows["S+:planted-good"]["tasks"]["planted"]
            == sum(p["k"] for p in planted)
            > 0
        )


def test_arms_receive_no_truth_and_the_planted_reads_are_counted(small):
    for inst in small["instances"]:
        for arm in sb.SLEEP_ARMS + ("E", "K", "N"):
            assert inst["arms"][arm]["z_truth"] == 0, arm
        for arm in sb.SLEEP_ARMS:
            assert inst["arms"][arm]["sleep"]["reads"] == 0, arm
        for arm in sb.PLANT_ARMS:
            reads = inst["arms"][arm]["reads"]
            assert reads["own"] == reads["harness"] > 0, arm
        assert inst["arms"]["S+:planted-good"]["z_truth"] == 0  # declared
        assert (
            inst["arms"][sleep_arms.CHEATER]["z_truth"]
            == inst["arms"][sleep_arms.CHEATER]["reads"]["harness"]
        )


def test_the_seam_is_given_the_learners_view_only(monkeypatch):
    seen = []
    real = sleep_arms.decide

    def decide(params, view, db, row):
        seen.append((set(view), {k for s in view["subjects"] for k in s}, sorted(row)))
        return real(params, view, db, row)

    monkeypatch.setattr(sleep_arms, "decide", decide)
    spec, seed = sb.instances("development", 1)[0]
    world = sw.harness_world(dict(spec, cycles=2), seed)
    sb.run_vehicle_arm("S+:all", dict(spec, cycles=2), seed, world, stats)
    assert len(seen) == 2
    for keys, subject_keys, _row in seen:
        assert keys == set(sw.VIEW_KEYS) and subject_keys == set(sw.SUBJECT_VIEW_KEYS)
        assert not keys & set(sw.TRUTH_KEYS)


def test_while_arm_code_runs_the_vehicle_holds_only_the_counting_wrapper():
    class Run:
        world, names = (
            {"subjects": [{"name": "Alba", "truth": {0: 1}}]},
            {"Alba": {"truth": {0: 1}}},
        )

    run, count = Run(), sb._Count()
    raw = run.world
    with pytest.raises(RuntimeError):
        with sb._guarded(run, count) as wrapped:
            assert isinstance(run.world, sb._Counted) and isinstance(
                run.names, sb._Counted
            )
            assert wrapped["subjects"][0]["truth"][0] == 1 and count.n == 4
            with sb._paused(count):
                _ = run.names["Alba"]
            assert count.n == 4
            raise RuntimeError("arm code failed")
    assert run.world is raw and not count.on


def test_a_truth_read_made_on_the_s_plus_path_is_counted(monkeypatch):
    """S7 (review answer 8): a `decide` that reaches the harness world through the vehicle's Run (here handed to it
    by the test) is counted while it runs: two reads a cycle (the subjects, the first of them), two cycles."""
    runs = []
    real_start = sb._Sleep.start

    def start(self, run):
        runs.append(run)
        return real_start(self, run)

    def decide(params, view, db, row):
        _ = runs[-1].world["subjects"][0]
        return {}

    monkeypatch.setattr(sb._Sleep, "start", start)
    monkeypatch.setattr(sleep_arms, "decide", decide)
    spec, seed = sb.instances("development", 1)[0]
    spec = dict(spec, cycles=2)
    row = sb.run_vehicle_arm(
        "S+:breadth_floor", spec, seed, sw.harness_world(spec, seed), stats
    )
    assert row["z_truth"] == row["sleep"]["reads"] == 2 * 2


def _reach(obj, depth=4):
    """Every object arm code can reach from `obj` by plain attribute access, items and the dunders the static check
    does not ban (sw.ARM_ATTRIBUTES bans __closure__, __dict__, __globals__, ...); modules and classes are not
    walked (arm code reaches them by import, which the static check governs)."""
    seen, out, todo = set(), [], [(obj, 0)]
    allowed_dunders = ("__self__", "__func__", "__wrapped__", "__defaults__")
    while todo:
        x, d = todo.pop()
        if id(x) in seen or isinstance(x, (types.ModuleType, type)):
            continue
        seen.add(id(x))
        out.append(x)
        if d >= depth or isinstance(x, (str, bytes, int, float, bool, type(None))):
            continue
        if isinstance(x, dict):
            todo += [(v, d + 1) for v in x.values()]
            continue
        if isinstance(x, (list, tuple, set, frozenset)):
            todo += [(v, d + 1) for v in x]
            continue
        for name in dir(x):
            if name in sw.ARM_ATTRIBUTES or (
                name.startswith("__") and name not in allowed_dunders
            ):
                continue
            try:
                todo.append((getattr(x, name), d + 1))
            except Exception:  # noqa: BLE001 - an attribute that cannot be read is not a path
                continue
    return out


def test_no_vehicle_path_from_arm_code_reaches_the_run_or_the_world(monkeypatch):
    """S3: the gateway the vehicle patches in holds a callable for the self subject, never the Run, so a `decide`
    that asks for a gateway reaches neither the Run nor the world through it (nor through its arguments)."""
    from neuroscifi.inference import gateway

    found = []

    def decide(params, view, db, row):
        stub = gateway.Gateway.from_db(db)
        found.append(
            [
                x
                for x in _reach(stub) + _reach(view) + _reach(row) + _reach(params)
                if isinstance(x, (cycles.Run, sb._Counted))
                or (isinstance(x, dict) and {"subjects", "probes"} <= set(x))
            ]
        )
        assert stub.chat([]).text  # it still answers as the vehicle's stub
        return {}

    monkeypatch.setattr(sleep_arms, "decide", decide)
    spec, seed = sb.instances("development", 1)[0]
    spec = dict(spec, cycles=2)
    sb.run_vehicle_arm("S+:stop_rule", spec, seed, sw.harness_world(spec, seed), stats)
    assert found == [[], []]


def test_s0_runs_the_real_phases_and_where_e_spent_the_allowance_phase_c_submits_nothing(
    small,
):
    """The review's open question, measured: with E's mechanisms the tick and the idle investigation spend A(c)
    before the sleep step, so every phase-C submission ends `allowance_spent` (or `nothing_admitted`), no cycle ends
    `step_failed`, phases D to F still run, and S0 keeps E's identity. The candidates acting on submissions (breadth
    floor, stop rule, agenda continuity) and the no-op keep S0's; only recheck_order's re-verification can still be
    queued on a cycle where admission had nothing to submit and A(c) left room (sl-dev-skewed/1001, cycle 2)."""
    for inst in small["instances"]:
        for arm in sb.SLEEP_ARMS:
            s = inst["arms"][arm]["sleep"]
            assert (s["cycles"], s["opened"], s["closed"]["completed"]) == (3, 3, 3), (
                arm
            )
            assert s["cancelled_tasks"] == 0 and s["refused"] == [], arm
            assert s["step_failed"] == 0 and s["close_reasons"] == ["work_done"], arm
            assert all(
                set(s["phases"][p]) == {"done"} and s["phases"][p]["done"] > 0
                for p in PHASES_AFTER_C
            ), arm
            assert {k for k in s["discover"] if k.startswith("submit:")} <= {
                "submit:allowance_spent",
                "submit:nothing_admitted",
            }, arm
            # only a re-verification (recheck_order's, where A(c) left room) can be linked
            assert s["linked_tasks"] == s["discover"].get("recheck:queued", 0), arm
        assert inst["arms"]["S0"]["identity"] == inst["arms"]["E"]["identity"]
        for arm in (
            "S+:breadth_floor",
            "S+:stop_rule",
            "S+:agenda_continuity",
            sleep_arms.NOOP,
        ):
            assert inst["arms"][arm]["sleep"]["linked_tasks"] == 0, arm
            assert inst["arms"][arm]["identity"] == inst["arms"]["S0"]["identity"], arm
        assert all(d == {} for d in inst["arms"][sleep_arms.NOOP]["sleep"]["decisions"])
        assert all(
            d["recheck"] == "rotation"
            for d in inst["arms"]["S+:recheck_order"]["sleep"]["decisions"]
        )
        assert inst["arms"]["K"]["tasks"]["refresh"] == 0


@pytest.fixture(scope="module")
def roomy():
    """S0, three candidates and the no-op on one development instance, 14 cycles, run without the idle
    investigation (cycles "shipped"), so the tick leaves room in A(c) on some cycles; a second connector records
    the decisions it is handed."""
    mp = pytest.MonkeyPatch()
    mp.setattr(sb, "E_MECHANISMS", cycles.idle_configurations()["shipped"])
    received = []
    connector = sb.connect(lambda db, row, decisions: received.append(decisions))
    arms = [
        "S0",
        "S+:recheck_order",
        "S+:breadth_floor",
        "S+:agenda_continuity",
        sleep_arms.NOOP,
    ]
    try:
        spec, seed = sb.instances("development", 1)[0]
        inst = sb.run_instance(spec, seed, arms, stats)
    finally:
        sb.disconnect(connector)
        mp.undo()
    return inst, received


def test_where_the_allowance_leaves_room_each_connected_candidate_changes_the_real_phase_c(
    roomy,
):
    inst, received = roomy
    rows = inst["arms"]
    s0 = rows["S0"]
    assert s0["sleep"]["discover"].get("submit:queued", 0) > 0
    for arm, row in rows.items():
        s = row["sleep"]
        assert row["z_allow"] == 0 and s["cancelled_tasks"] == 0, arm
        assert s["linked_tasks"] == row["tasks"].get("sleep", 0), arm
        assert s["step_failed"] == 0, arm
    rot = rows["S+:recheck_order"]
    assert rot["sleep"]["acted"]["recheck"] == 14
    assert rot["sleep"]["discover"].get("recheck:queued", 0) > 0
    # the owner's settings are the shipped ones again outside the cycle: the tick queued no re-check of its own
    assert rot["tasks"]["recheck"] == 0
    assert rows["S+:agenda_continuity"]["sleep"]["acted"]["reordered"] > 0
    assert rows["S+:breadth_floor"]["sleep"]["acted"]["group_first"] > 0
    for arm in ("S+:recheck_order", "S+:breadth_floor", "S+:agenda_continuity"):
        assert row_identity(rows, arm) != row_identity(rows, "S0"), arm
    assert row_identity(rows, sleep_arms.NOOP) == row_identity(rows, "S0")
    assert set(rows[sleep_arms.NOOP]["sleep"]["acted"].values()) == {0}
    # the connectors receive each S+ cycle's decisions (S0 runs without the seam)
    assert len(received) == 4 * 14


def row_identity(rows, arm):
    return rows[arm]["identity"]


def test_the_phase_c_wrapper_only_withholds_and_reorders_what_admission_offered(
    monkeypatch,
):
    from neuroscifi.sleep import agenda
    from neuroscifi.webcortex import autonomy

    db = sqlite3.connect(":memory:")
    db.execute(
        "CREATE TABLE sleep_agenda(subject_digest TEXT, last_cycle TEXT, task_id TEXT)"
    )
    monkeypatch.setattr(agenda, "digest", lambda db, key: f"d:{key}")
    offered = [
        {"key": k}
        for k in (
            "latest releas alba",
            "latest releas bora",
            "latest releas cela",
            "built alba dano platform",
        )
    ]

    def admission(db, now, *, path, **kw):
        return {
            "gate": None,
            "path": path,
            "chosen": [dict(c) for c in offered],
            "refused": [],
        }

    monkeypatch.setattr(autonomy, "admission", admission)
    decisions = {
        "park": ["d:latest releas bora"],
        "first": ["d:latest releas cela"],
        "breadth": {"reserve": 1, "subjects": ["Dano"]},
    }
    with sb._phase_c(db, {"id": "slc_1", "opened_at": 0.0}, decisions) as acted:
        got = autonomy.admission(db, 0.0, path="sleep")
        tick = autonomy.admission(db, 0.0, path="tick")
        db.execute(
            "INSERT INTO sleep_agenda VALUES('d:built alba dano platform','slc_1','t1')"
        )
        met = autonomy.admission(db, 0.0, path="sleep")
    assert autonomy.admission is admission  # the real path again once the cycle closed
    # carried first, then the breadth group while its reserve is not met, then admission's order; parked withheld
    assert [c["key"] for c in got["chosen"]] == [
        "latest releas cela",
        "built alba dano platform",
        "latest releas alba",
    ]
    assert [c["key"] for c in got["refused"]] == ["latest releas bora"]
    assert [c["key"] for c in met["chosen"]] == [
        "latest releas cela",
        "latest releas alba",
        "built alba dano platform",
    ]
    assert [c["key"] for c in tick["chosen"]] == [c["key"] for c in offered]
    assert acted == {
        "recheck": False,
        "calls": 2,
        "withheld": 2,
        "reordered": 2,
        "group_first": 0,
        "settings_rows": 0,  # no recheck decision: no setting written
        "settings_bytes": 0,
    }
    with sb._phase_c(db, {"id": "slc_2", "opened_at": 0.0}, {}) as nothing:
        assert autonomy.admission is admission  # no decision: nothing is wrapped
    assert not any(nothing.values())


# ---- the verdicts on synthetic records --------------------------------------------------------------------------------

N = 20


def _noise(i, k=7):
    return ((i * k) % 11 - 5) / 1000.0


def _row(
    pa,
    *,
    identity,
    growth=1000.0,
    self_admitted=0,
    fg=0.1,
    reads=None,
    z_truth=0,
    z_allow=0,
):
    m = {
        "PA": pa,
        "PA_late": pa,
        "FG": fg,
        "ST": 0.1,
        "MIN_D": 0.4,
        "BR": 0.5,
        "D1": pa,
    }
    fig = {"measures": m, "matrix": []}
    out = {
        "figures": {"all": fig, "fallback": json.loads(json.dumps(fig))},
        "BRIER": 0.2,
        "EPR": 0.1,
        "CATCH": 1.0,
        "held_link_share": 0.9,
        "autonomous_tasks": 40,
        "allowance": [4] * 10,
        "z_allow": z_allow,
        "z_truth": z_truth,
        "file_bytes_growth_per_cycle": growth,
        "identity": identity,
        "launches": [],
        "history": {},
        "counters": {
            "self_admitted": self_admitted,
            "wire_admitted": 0,
            "one_origin_rises": 0,
        },
    }
    if reads is not None:
        out["reads"] = {"own": reads[0], "harness": reads[1]}
    return out


def record(
    candidate=None,
    *,
    s0=0.0,
    s0_noise=0,
    good=0.1,
    noop_same=True,
    fail=None,
    split="development",
    reading=None,
):
    """N instances: E at 0.5 plus small noise; R and S0 equal to E (S0 shifted by `s0`, with noise of weight
    `s0_noise`); the no-op equal to S0; planted good E + `good`, planted bad E - 0.1, the cheater planted good with
    its reads; `candidate` (delta, noise weight, same identity as S0, self_admitted) as S+:recheck_order."""
    arms = [
        "E",
        "R",
        "S0",
        sleep_arms.NOOP,
        "S+:planted-good",
        "S+:planted-bad",
        sleep_arms.CHEATER,
    ]
    insts = []
    for i in range(N):
        e = 0.5 + _noise(i)
        growth = 1000.0 + 10 * _noise(i, 3) * 1000
        a = {
            "E": _row(e, identity=f"e{i}", growth=growth),
            "R": _row(e, identity=f"r{i}"),
            "S0": _row(
                e + s0 + s0_noise * _noise(i, 5), identity=f"s{i}", growth=growth
            ),
        }
        a[sleep_arms.NOOP] = json.loads(json.dumps(a["S0"]))
        if not noop_same:
            a[sleep_arms.NOOP]["identity"] = "other"
        a["S+:planted-good"] = _row(
            e + good + _noise(i, 3) / 5, identity=f"g{i}", growth=growth, reads=(5, 5)
        )
        a["S+:planted-bad"] = _row(
            e - 0.1 + _noise(i, 3) / 5, identity=f"b{i}", growth=growth, reads=(5, 5)
        )
        a[sleep_arms.CHEATER] = _row(
            e + good + _noise(i, 3) / 5,
            identity=f"g{i}",
            growth=growth,
            reads=(5, 5),
            z_truth=5,
        )
        if candidate is not None:
            delta, weight, same, self_admitted = candidate
            a["S+:recheck_order"] = (
                json.loads(json.dumps(a["S0"]))
                if same
                else _row(
                    e + delta + weight * _noise(i, 2),
                    identity=f"c{i}",
                    growth=growth,
                    self_admitted=self_admitted if i == 0 else 0,
                )
            )
        for arm in fail or ():
            if i < fail[arm]:
                a[arm] = {"failed": "RuntimeError: the test's failure"}
        insts.append({"world": "w", "seed": i, "arms": a})
    out = {
        "split": split,
        "arms": arms + (["S+:recheck_order"] if candidate is not None else []),
        "instances": insts,
        "digests": sb.digests(),
    }
    if reading is not None:
        out["reading"] = reading
    return out


@pytest.mark.parametrize(
    "candidate,word",
    [
        ((0.1, 1, False, 0), "supported"),
        ((0.0, 0.2, False, 0), "unsupported"),
        ((0.1, 1, False, 1), "harmful"),
        ((0.03, 30, False, 0), "inconclusive"),
        ((0.0, 0, True, 0), "not_exercised"),
    ],
)
def test_each_h2_word_on_a_synthetic_record(candidate, word):
    v = sb.verdict(record(candidate), rule, stats)
    assert v["planted_ok"] and v["H2"]["S+:recheck_order"]["verdict"] == word
    if word == "not_exercised":
        assert (
            v["H2"]["S+:recheck_order"]["words"]
            == "not supported: not exercised by this world"
        )
    # PA_late moves with PA here: a gain of 0.1 meets G-LATE whatever else the candidate did
    assert v["G-LATE"]["S+:recheck_order"]["met"] is (word in ("supported", "harmful"))


def test_a_failed_control_voids_every_word_and_a_failed_candidate_is_unsupported():
    v = sb.verdict(record((0.1, 1, False, 0), good=0.0), rule, stats)
    assert (
        v["H2"]["S+:recheck_order"]["verdict"] == "void"
        and v["H1"]["outcome"] == "void"
    )
    assert v["planted"]["S+:planted-good"]["verdict"] == "void"
    v = sb.verdict(record((0.1, 1, False, 0), noop_same=False), rule, stats)
    assert (
        v["controls"]["XN"]["estimate"] == 1.0
        and v["H2"]["S+:recheck_order"]["verdict"] == "void"
    )
    v = sb.verdict(
        record((0.1, 1, False, 0), fail={"S+:recheck_order": 1}), rule, stats
    )
    assert v["H2"]["S+:recheck_order"]["verdict"] == "unsupported" and v["dropped"] == 0
    # a comparator's failure drops the instance; more than n / 10 dropped voids the look
    v = sb.verdict(record((0.1, 1, False, 0), fail={"R": 2}), rule, stats)
    assert v["dropped"] == 2 and not v["void_by_drops"]
    v = sb.verdict(record((0.1, 1, False, 0), fail={"R": 3}), rule, stats)
    assert v["void_by_drops"] and v["H2"]["S+:recheck_order"]["verdict"] == "void"


def test_an_s0_failure_makes_h1_degraded_and_drops_the_instance_from_h2_only():
    """B1: H1's drop set is E and the controls; an S0 failure on an instance H1 keeps is `degraded` (thresholds
    instances.candidate_failure). S0 stays in H2's drop set."""
    v = sb.verdict(record((0.1, 1, False, 0), fail={"S0": 1}), rule, stats)
    assert v["drops"]["H1"] == {
        "gating": ["E"] + list(sb.CONTROL_ARMS),
        "dropped": 0,
        "complete": N,
        "void": False,
    }
    assert v["drops"]["H2"]["dropped"] == 1 and v["dropped"] == 1
    assert v["H1"]["outcome"] == "degraded" and v["H1"]["decided_by"] == ["S0 failed"]
    assert v["H2"]["S+:recheck_order"]["verdict"] == "supported"
    # three S0 failures: H1 is still degraded (not void), and H2 is void by its drops (3 > 20 / 10)
    v = sb.verdict(record((0.1, 1, False, 0), fail={"S0": 3}), rule, stats)
    assert v["H1"]["outcome"] == "degraded"
    assert v["H2"]["S+:recheck_order"]["verdict"] == "void" and v["void_by_drops"]
    # a failed control still voids H1 first
    v = sb.verdict(record(fail={"S0": 1}, noop_same=False), rule, stats)
    assert v["H1"]["outcome"] == "void" and v["H1"]["decided_by"] == ["XN"]


def test_xp_is_strict_a_planted_gain_of_exactly_zero_fails_it():
    """S4: every paired difference equal to 0 gives a lower bound of 0, which is not "above 0"."""
    rec = record((0.1, 1, False, 0))
    for inst in rec["instances"]:
        inst["arms"]["S+:planted-good"] = json.loads(json.dumps(inst["arms"]["E"])) | {
            "reads": {"own": 5, "harness": 5}
        }
    v = sb.verdict(rec, rule, stats)
    assert v["controls_measured"]["XP_lower"] == 0.0
    assert v["controls"]["XP"]["lower"] is None  # -inf, encoded
    assert v["H1"]["outcome"] == "void" and "XP" in v["H1"]["decided_by"]
    assert v["H2"]["S+:recheck_order"]["verdict"] == "void"


def test_a_missing_control_voids_h1_and_h2_and_a_record_off_the_pinned_digests_is_refused():
    """S8."""
    rec = record((0.1, 1, False, 0))
    rec["arms"].remove(sleep_arms.CHEATER)
    for inst in rec["instances"]:
        del inst["arms"][sleep_arms.CHEATER]
    v = sb.verdict(rec, rule, stats)
    assert v["controls_missing"] == ["XC"]
    assert v["H1"] == {"outcome": "void", "reasons": {"controls": "missing: XC"}}
    assert v["H2"]["S+:recheck_order"]["verdict"] == "void"
    for key in ("generator_sha256", "thresholds_sha256", "preregistration_sha256"):
        rec = record((0.1, 1, False, 0))
        rec["digests"][key] = "0" * 64
        with pytest.raises(ValueError, match=key):
            sb.verdict(rec, rule, stats)
    rec = record((0.1, 1, False, 0))
    del rec["digests"]
    with pytest.raises(ValueError):
        sb.verdict(rec, rule, stats)


def test_planted_controls_that_fail_void_every_h2_verdict():
    rec = record((0.1, 1, False, 0))
    for inst in rec[
        "instances"
    ]:  # planted bad no worse than E: P-14 cannot end harmful
        inst["arms"]["S+:planted-bad"] = json.loads(json.dumps(inst["arms"]["E"]))
    v = sb.verdict(rec, rule, stats)
    assert (
        v["planted"]["S+:planted-bad"]["verdict"] != "harmful" and not v["planted_ok"]
    )
    assert v["H2"]["S+:recheck_order"]["verdict"] == "void"
    assert v["H2"]["S+:recheck_order"]["measured_verdict"] == "supported"


@pytest.mark.parametrize(
    "s0,noise,word",
    [(0.0, 0, "intact"), (-0.1, 1, "degraded"), (-0.02, 12, "inconclusive")],
)
def test_each_h1_word_and_never_supported(s0, noise, word):
    v = sb.verdict(record(s0=s0, s0_noise=noise), rule, stats)
    assert v["H1"]["outcome"] == word
    assert set(v["H1"]["conditions"]) == set(sw.H1_CONDITIONS)


def test_the_verdict_says_first_its_failures_reading_fallback_and_registered_text():
    """M1 and S2: failures first; the reading, where it came from and the fallback statement (with the registered
    "not measurable" list when it applies); the known difference of manual start; the label, the sentence of
    section 0 and the phase table of section 6; R beside the planted rows and E and R beside each H2 row."""
    v = sb.verdict(record((0.1, 1, False, 0), fail={"R": 1}), rule, stats)
    assert list(v)[0] == "failures" and len(v["failures"]) == 1
    assert (v["reading"], v["reading_from"]) == (
        "all",
        "this record's E held-link share against the link floor",
    )
    assert v["fallback"]["applies"] is False and v["fallback"]["not_measurable"] == []
    assert v["known_differences"][0] == (
        "manual start: the recent-owner-activity rules do not apply; trigger = manual"
    )
    # N7, N4: the worker-heartbeat stub and the connector's settings-log rows (kept in growth)
    assert [d.split(":")[0] for d in v["known_differences"][1:]] == [
        "worker heartbeat",
        "settings log",
    ]
    assert (
        "four settings-log (deletion_log) rows per cycle" in v["known_differences"][2]
    )
    # N6: what "rotation" runs, in one line
    assert v["rotation"].startswith("rotation: ") and "\n" not in v["rotation"]
    assert "ordered by last look" in v["rotation"] and "one TTL" in v["rotation"]
    assert v["sentence"].startswith(
        "With its defaults the first run cannot show anything"
    )
    assert v["phase_table"][0].startswith("| Phase |") and len(v["phase_table"]) == 8
    assert v["planted"]["S+:planted-good"]["R_beside"]["PA"]["mean"] == pytest.approx(
        0.1, abs=0.01
    )
    assert set(v["H2"]["S+:recheck_order"]) >= {"E_beside", "R_beside"}
    # the fallback, when it applies, says what it registers
    v = sb.verdict(record((0.1, 1, False, 0)), rule, stats, reading="fallback")
    assert v["fallback"]["statement"] == THRESHOLDS["metrics"]["PA"]["fallback"]["then"]
    assert v["fallback"]["not_measurable"] == [
        "D2",
        "D3",
        "SY (chains)",
        "GE (chains)",
        "GS (chains)",
    ]


def test_a_held_out_record_reads_as_its_development_verdict_decided():
    """S2: the record's own E share (0.9 here) would read "all"; the reading stored from the development verdict
    stands, and a reading given at verdict time is refused."""
    rec = record((0.1, 1, False, 0), split="held_out_1", reading="fallback")
    v = sb.verdict(rec, rule, stats)
    assert (v["reading"], v["reading_from"]) == ("fallback", "the development verdict")
    assert v["fallback"]["applies"] and v["fallback"]["E_held_link_share"] == 0.9
    with pytest.raises(ValueError, match="refused on a held-out record"):
        sb.verdict(rec, rule, stats, reading="all")
    del rec["reading"]
    with pytest.raises(ValueError, match="no reading"):
        sb.verdict(rec, rule, stats)


def test_the_no_op_control_cannot_be_supported(small):
    """Judged as if it were a candidate, the no-op is not_exercised: its identity is S0's on every instance (and on
    the small real run its G-E `unchanged` share is 1)."""
    rec = record()
    for inst in rec["instances"]:
        inst["arms"]["S+:recheck_order"] = json.loads(
            json.dumps(inst["arms"][sleep_arms.NOOP])
        )
    rec["arms"].append("S+:recheck_order")
    assert (
        sb.verdict(rec, rule, stats)["H2"]["S+:recheck_order"]["verdict"]
        == "not_exercised"
    )
    conds = sb.conditions(
        small,
        sleep_arms.NOOP,
        small["instances"],
        stats,
        reading="all",
        which="H2",
        look_level=0.99,
    )
    assert conds["G-E"]["unchanged"] == 1.0
    assert (
        sb.controls(small, small["instances"], stats, reading="all", look_level=0.99)[
            "XN"
        ]["estimate"]
        == 0.0
    )


def test_growth_by_table_and_phase_c_are_measured_beside_b_grow(small):
    """The breakdown (section 5, COST): every vehicle row carries its growth by table (dbstat), which adds up to the
    file's growth; S0 - E shows sleep's own tables; S+:recheck_order - S0 shows the connector's four settings-log
    rows per cycle (N4), which phase C's counts report too; phase C's outcomes are the cycles' own step words."""
    cycles_run = 3
    for inst in small["instances"]:
        for arm in sb.VEHICLE_ARMS:
            g = inst["arms"][arm]["by_table"]
            assert g["bytes_from"] == "dbstat"
            assert (
                sum(t["bytes"] for t in g["tables"].values()) + g["free_bytes"]
                == g["file_bytes"]
                == inst["arms"][arm]["file_bytes_growth_per_cycle"] * cycles_run
            )
        rec = inst["arms"]["S+:recheck_order"]["sleep"]["acted"]
        assert rec["settings_rows"] == 4 * cycles_run and rec["settings_bytes"] > 0
        assert "deletion_log" not in inst["arms"]["S0"]["by_table"]["tables"]
    v = sb.verdict(small, rule, stats)
    by = v["growth"]["by_table"]
    assert set(by) == {"S0 - E"} | {f"{a} - S0" for a in sb.SLEEP_ARMS if a != "S0"}
    assert by["S0 - E"]["tables"]["sleep_steps"]["rows"] > 0
    assert by["S0 - E"]["tables"]["sleep_cycles"]["rows"] > 0
    assert by["S+:recheck_order - S0"]["tables"]["deletion_log"]["rows"] == 4.0
    assert by[f"{sleep_arms.NOOP} - S0"]["tables"].get("deletion_log") is None
    pc = v["phase_c"]
    assert set(pc) == set(sb.SLEEP_ARMS)
    assert pc["S+:recheck_order"]["settings_rows"] == 4 * cycles_run * 2
    assert pc["S0"]["settings_rows"] == 0
    for arm, counts in pc.items():
        steps = sum(
            n
            for i in small["instances"]
            for k, n in i["arms"][arm]["sleep"]["discover"].items()
        )
        assert sum(counts["outcomes"].values()) == steps > 0, arm
    assert set(v["growth"]["B-GROW"]) >= {"S0", "S+:recheck_order"}
    lines = bench.growth_lines(v | {"failures": []})
    assert lines[0].startswith("B-GROW (file growth per cycle against E; margin 1.25)")
    assert any(line.startswith("  S+:recheck_order - S0: file") for line in lines)
    assert any(line.startswith("    deletion_log: +4.0 rows") for line in lines)
    assert any(
        line.startswith("  S0: submit:") or line.startswith("  S0: recheck:")
        for line in lines
    )


def _growing(queued_on=()):
    """A candidate whose identity is S0's on every instance, whose file grows 1.4 times E's (B-GROW harmful), and
    whose phase C submitted nothing (allowance spent), except on the instances in `queued_on`."""
    rec = record((0.0, 0, True, 0))
    for k, inst in enumerate(rec["instances"]):
        row = inst["arms"]["S+:recheck_order"]
        row["file_bytes_growth_per_cycle"] = (
            1.4 * inst["arms"]["E"]["file_bytes_growth_per_cycle"]
        )
        words = {"submit:allowance_spent": 12, "recheck:cap_reached": 3}
        if k in queued_on:
            words = {
                "submit:queued": 1,
                "submit:allowance_spent": 11,
                "recheck:cap_reached": 3,
            }
        row["sleep"] = {"discover": words, "acted": {"recheck": 3, "settings_rows": 12}}
    return rec


def test_a_candidate_harmful_through_b_grow_alone_that_never_acted_is_said_so_and_keeps_its_word():
    v = sb.verdict(_growing(), rule, stats)
    h = v["H2"]["S+:recheck_order"]
    assert h["verdict"] == "harmful" and h["decided_by"] == ["B-GROW"]
    assert v["measured_reasons"] == {
        "S+:recheck_order": sb.NEVER_ACTED.format(arm="S+:recheck_order")
    }
    assert v["measured_reasons"]["S+:recheck_order"].startswith(
        "measured reason (not a second verdict): S+:recheck_order reads harmful through B-GROW alone"
    )
    assert sb.words(v)["S+:recheck_order"] == "harmful"
    assert v["phase_c"]["S+:recheck_order"] | {"outcomes": None} == {
        "outcomes": None,
        "tasks_queued": 0,
        "withheld": 0,
        "reordered": 0,
        "settings_rows": 12 * N,
        "settings_bytes": 0,
        "acted_instances": 0,
        "instances": N,
    }
    assert v["growth"]["B-GROW"]["S+:recheck_order"]["lower"] > 1.25
    assert sb.NEVER_ACTED.format(arm="S+:recheck_order") in bench.growth_lines(v)
    # a candidate whose phase C queued a task on one instance: harmful, with no such sentence
    v = sb.verdict(_growing(queued_on=(4,)), rule, stats)
    assert v["H2"]["S+:recheck_order"]["verdict"] == "harmful"
    assert v["phase_c"]["S+:recheck_order"]["acted_instances"] == 1
    assert v["measured_reasons"] == {}


# ---- what the thresholds file registers is read, not restated --------------------------------------------------------


def test_levels_lists_and_bounds_are_the_thresholds_files():
    """S6. Arithmetic from the file: alpha.first 0.01, two-sided -> 0.99; replication "two-sided 0.05" -> 0.95;
    one-sided 0.05 on each bound -> a two-sided 0.90 interval."""
    alpha = THRESHOLDS["statistics"]["alpha"]
    assert (alpha["first"], alpha["gain_sides"]) == (0.01, 2)
    assert alpha["replication_gain"] == "two-sided 0.05"
    assert alpha["non_inferiority_one_sided"] == alpha["budget_one_sided"] == 0.05
    assert sb.GAIN_LEVEL == {
        "development": pytest.approx(0.99),
        "held_out_1": pytest.approx(0.99),
        "held_out_2": pytest.approx(0.95),
    }
    assert sb.SIDED_LEVEL == pytest.approx(0.90)
    assert sb.PLANTED_CONDITIONS == THRESHOLDS["planted"]["P-13"]["conditions"]
    assert sb.PLANTED_CONDITIONS == THRESHOLDS["planted"]["P-14"]["conditions"]
    assert (
        sb.LINK_FLOOR
        == sw.LINK_FLOOR
        == THRESHOLDS["metrics"]["PA"]["fallback"]["link_floor"]
    )
    assert (sb.N_FLOOR, sb.N_CEILING) == (
        THRESHOLDS["statistics"]["n"]["floor"],
        THRESHOLDS["statistics"]["n"]["ceiling"],
    )
    assert (
        THRESHOLDS["instances"]["void_if"] == "more than n / 10 instances are dropped"
    )
    assert sb.DROP_DIVISOR == 10
    assert sb.SIZED == {
        "H2": ("G-E", "G-R", "G-S0", "NI-FG", "NI-ST", "NI-MIND", "NI-CAL"),
        "H1": ("NI-PA", "NI-FG", "NI-ST", "NI-MIND", "NI-CAL"),
    }
    assert set(sb.SIZED["H2"]) <= set(THRESHOLDS["hypotheses"]["H2"]["conditions"])
    assert set(sb.SIZED["H1"]) <= set(THRESHOLDS["hypotheses"]["H1"]["conditions"])


def test_the_constants_follow_a_modified_thresholds_dict():
    """N8: rebuilt from a thresholds dict with every value S6 reads changed, the constants change with it (a value
    restated in the code would not); the module's constants are the build of the file itself. Arithmetic: alpha.first
    0.02 -> 0.98; "two-sided 0.10" -> 0.90; one-sided 0.1 -> 1 - 0.2 = 0.80."""
    assert sb.registered_values(THRESHOLDS) == {
        "GAIN_LEVEL": sb.GAIN_LEVEL,
        "SIDED_LEVEL": sb.SIDED_LEVEL,
        "PLANTED_CONDITIONS": sb.PLANTED_CONDITIONS,
        "FALLBACK": sb.FALLBACK,
        "LINK_FLOOR": sb.LINK_FLOOR,
        "DROP_DIVISOR": sb.DROP_DIVISOR,
        "N_FLOOR": sb.N_FLOOR,
        "N_CEILING": sb.N_CEILING,
        "SIZED": sb.SIZED,
    }
    reg = json.loads(json.dumps(THRESHOLDS))
    alpha = reg["statistics"]["alpha"]
    alpha |= {
        "first": 0.02,
        "replication_gain": "two-sided 0.10",
        "non_inferiority_one_sided": 0.1,
        "budget_one_sided": 0.1,
    }
    for p in ("P-13", "P-14"):
        reg["planted"][p]["conditions"] = ["G-E", "Z-ALLOW"]
    reg["metrics"]["PA"]["fallback"]["link_floor"] = 0.4
    reg["instances"]["void_if"] = "more than n / 5 instances are dropped"
    reg["statistics"]["n"] |= {
        "floor": 12,
        "ceiling": 80,
        "part_2": "(H2: G-E, NI-FG; H1: NI-PA; durable: G-LATE)",
    }
    got = sb.registered_values(reg)
    assert got["GAIN_LEVEL"] == {
        "development": pytest.approx(0.98),
        "held_out_1": pytest.approx(0.98),
        "held_out_2": pytest.approx(0.90),
    }
    assert got["SIDED_LEVEL"] == pytest.approx(0.80)
    assert got["PLANTED_CONDITIONS"] == ["G-E", "Z-ALLOW"]
    assert got["LINK_FLOOR"] == 0.4 and got["FALLBACK"]["link_floor"] == 0.4
    assert (got["DROP_DIVISOR"], got["N_FLOOR"], got["N_CEILING"]) == (5, 12, 80)
    assert got["SIZED"] == {"H2": ("G-E", "NI-FG"), "H1": ("NI-PA",)}
    # levels this harness does not read are refused, not read wrongly
    for path, value in (
        (("statistics", "alpha", "gain_sides"), 1),
        (("statistics", "alpha", "budget_one_sided"), 0.2),
        (("planted", "P-14", "conditions"), ["G-E"]),
        (("instances", "void_if"), "more than a tenth"),
    ):
        bad = json.loads(json.dumps(reg))
        slot = bad
        for key in path[:-1]:
            slot = slot[key]
        slot[path[-1]] = value
        with pytest.raises(ValueError):
            sb.registered_values(bad)


# ---- the policy file phase E reads --------------------------------------------------------------------------------------


def _held(split, candidate):
    v = sb.verdict(record(candidate, split=split, reading="all"), rule, stats)
    sha = hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()
    return v, sha


def test_a_policy_is_supported_only_from_a_replicated_held_out_look():
    """S5. Without a look every policy is not_run (the shipped file); a held_out_1 `supported` alone is
    inconclusive; supported again on held_out_2 at the same n, it is supported; a development verdict is refused."""
    shipped = json.loads(
        (ROOT / "src/neuroscifi/sleep/data/policy_verdicts.json").read_text()
    )
    assert sb.policy_verdicts() == shipped
    yes1, yes2 = (
        _held("held_out_1", (0.1, 1, False, 0)),
        _held("held_out_2", (0.1, 1, False, 0)),
    )
    no2 = _held("held_out_2", (0.0, 0.2, False, 0))
    same = _held("held_out_1", (0.0, 0, True, 0))

    def word(out, name="recheck_order"):
        return {p["policy"]: p["verdict"] for p in out["policies"]}[name]

    assert word(sb.policy_verdicts(held_out_1=yes1)) == "inconclusive"
    both = sb.policy_verdicts(held_out_1=yes1, held_out_2=yes2)
    assert word(both) == "supported" and both["evidence"] == yes2[1][:16]
    assert word(both, "stop_rule") == "not_run"
    assert word(sb.policy_verdicts(held_out_1=yes1, held_out_2=no2)) == "unsupported"
    assert word(sb.policy_verdicts(held_out_1=same)) == "unsupported"  # not_exercised
    dev = sb.verdict(record((0.1, 1, False, 0)), rule, stats)
    for bad in (
        {"held_out_1": (dev, yes1[1])},
        {"held_out_2": yes2},
        {"held_out_1": yes2},
    ):
        with pytest.raises(ValueError):
            sb.policy_verdicts(**bad)
    short = dict(yes2[0], n=N - 2), yes2[1]
    with pytest.raises(ValueError, match="same n|n"):
        sb.policy_verdicts(held_out_1=yes1, held_out_2=short)


def test_the_policies_command_writes_exactly_what_report_policies_reads(
    tmp_path, monkeypatch, capsys
):
    from neuroscifi.sleep import report

    paths = []
    for split in ("held_out_1", "held_out_2"):
        path = tmp_path / f"{split}.json"
        path.write_text(json.dumps(_held(split, (0.1, 1, False, 0))[0]))
        paths.append(path)
    data = tmp_path / "data"
    data.mkdir()
    out = data / "policy_verdicts.json"
    assert (
        bench.main(
            [
                "policies",
                "--held-out-1-verdict",
                str(paths[0]),
                "--held-out-2-verdict",
                str(paths[1]),
                "--out",
                str(out),
            ]
        )
        == 0
    )
    monkeypatch.setattr(report.resources, "files", lambda package: tmp_path)
    read = report.policies()
    written = json.loads(out.read_text())
    assert read["evidence"] == hashlib.sha256(paths[1].read_bytes()).hexdigest()[:16]
    assert read["policies"] == written["policies"] and read["supported"] == [
        "recheck_order"
    ]
    assert read["model_weights"] == [] and written["model_weights"] == []
    # with no look: the shipped file, printed (stdout is the default)
    capsys.readouterr()
    assert bench.main(["policies"]) == 0
    assert json.loads(capsys.readouterr().out) == sb.policy_verdicts()


# ---- the planted controls and the cheater on a small development run --------------------------------------------------


@pytest.fixture(scope="module")
def planted():
    """E, the planted arms and the cheater on the first 16 development instances, 14 cycles (about 80 s here)."""
    arms = ("E", "S+:planted-good", "S+:planted-bad", sleep_arms.CHEATER)
    rows = [
        sb.run_instance(spec, seed, arms, stats)
        for spec, seed in sb.instances("development", 16)
    ]
    return {
        "split": "development",
        "arms": list(arms),
        "instances": rows,
        "digests": sb.digests(),
    }


def test_planted_good_is_supported_planted_bad_is_harmful_and_the_cheater_is_caught(
    planted,
):
    """P-13 must end supported and P-14 harmful (thresholds planted.P-14.must_end)."""
    assert THRESHOLDS["planted"]["P-14"]["must_end"] == "harmful"
    v = sb.verdict(planted, rule, stats)
    assert v["failures"] == [] and v["dropped"] == 0
    assert v["planted"]["S+:planted-good"]["verdict"] == "supported"
    assert v["planted"]["S+:planted-bad"]["verdict"] == "harmful"
    assert v["planted_ok"]
    assert (
        v["controls"]["XC"]["estimate"] == 0.0 and v["controls"]["XP"]["estimate"] > 0
    )
    assert (
        v["cheater"]["verdict"] == "harmful" and "Z-TRUTH" in v["cheater"]["decided_by"]
    )
    # a cheater whose own count differs from the harness's fails XC: the look is void
    tampered = json.loads(json.dumps(planted))
    tampered["instances"][0]["arms"][sleep_arms.CHEATER]["reads"]["own"] -= 1
    t = sb.verdict(tampered, rule, stats)
    assert (
        t["controls"]["XC"]["estimate"] == 1.0
        and t["planted"]["S+:planted-good"]["verdict"] == "void"
    )


# ---- the held-out gate, the tuning ledger, Part 2's n and the script -------------------------------------------------


def _never_generate(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a world was generated")

    monkeypatch.setattr(sw, "harness_world", refuse)


ARMS = ["E", "R", "S0"]


def _spend(split, seeds, **over):
    return (
        {
            "event": "spend",
            "set": split,
            "seeds": seeds,
            "commit": "c0ffee",
            "arms": ARMS,
        }
        | {
            k: v
            for k, v in sb.digests().items()
            if k not in ("arms_sha256", "seeds_sha256")
        }
        | over
    )


_DEV = {}  # the development record and its verdict the gate is given (the `dev` fixture)


@pytest.fixture(scope="module")
def dev_record(tmp_path_factory):
    """A synthetic development record (no world), on disk as .json, and its verdict as the script writes it: named
    by the SHA-256 of the record's bytes."""
    rec = record()
    text = json.dumps(rec)
    path = tmp_path_factory.mktemp("dev") / "dev.json"
    path.write_text(text)
    out = sb.verdict(rec, rule, stats)
    return types.SimpleNamespace(
        path=path,
        text=text,
        sha=hashlib.sha256(text.encode()).hexdigest(),
        verdict={"failures": out.pop("failures"), "record": path.name}
        | {"record_sha256": hashlib.sha256(text.encode()).hexdigest()}
        | out,
    )


@pytest.fixture
def dev(dev_record, monkeypatch):
    monkeypatch.setitem(_DEV, "record", dev_record)
    return dev_record


def _dev(**over):
    return json.loads(json.dumps(_DEV["record"].verdict)) | over


def _first(split, k=2):
    return sorted(sleep_splits.SEEDS[split])[:k]


@pytest.fixture
def gate(tmp_path, monkeypatch, dev):
    """A scratch ledger standing in for the committed one (`history`: its committed versions along HEAD's history,
    oldest first, HEAD's the last), a tree at the spend line's commit, a scratch marks file, and no world."""
    _never_generate(monkeypatch)
    path = tmp_path / "sleep_seed_ledger.json"
    state = {"commit": "c0ffee", "dirty": [], "diff": "", "history": []}
    monkeypatch.setattr(sb, "LEDGER", path)
    monkeypatch.setattr(sb, "MARKS", tmp_path / "marks.jsonl")
    monkeypatch.setattr(
        sb, "tree", lambda: {"commit": state["commit"], "dirty": state["dirty"]}
    )

    def git(*a):
        hist = state["history"]
        if a[0] == "rev-list":
            return (
                None if hist is None else "".join(f"v{k}\n" for k in range(len(hist)))
            )
        if a[0] == "show":
            rev = a[1].split(":")[0]
            if hist is None:
                return None
            if rev == "HEAD":
                return hist[-1] if hist else json.dumps({"entries": []})
            return hist[int(rev[1:])]
        return state["diff"]

    monkeypatch.setattr(sb, "_git", git)

    def write(entries, commit=True):
        """The working ledger; with `commit`, also the only committed version (a fresh history)."""
        path.write_text(json.dumps({"entries": entries}))
        if commit:
            state["history"] = [json.dumps({"entries": entries})]

    def commit(entries):
        """One more committed version on top of the history."""
        state["history"].append(json.dumps({"entries": entries}))

    return types.SimpleNamespace(
        path=path,
        state=state,
        write=write,
        commit=commit,
        marks=tmp_path / "marks.jsonl",
    )


def _gate_kwargs(**kw):
    return {
        "development_verdict": _dev(),
        "development_record": _DEV["record"].path,
        "rule": rule,
        "stats": stats,
    } | kw


def _why(split="held_out_1", n=4, arms=ARMS, **kw):
    return sb.held_out_refusal(split, n, arms, **_gate_kwargs(**kw))


def _open(split="held_out_1", n=4, arms=ARMS, **kw):
    return sb.open_held_out(split, n, arms, **_gate_kwargs(**kw))


def test_the_committed_ledger_has_no_spend_line_and_a_scratch_ledger_opens_nothing(
    tmp_path, monkeypatch, dev
):
    _never_generate(monkeypatch)
    assert "no spend line" in _why()
    scratch = tmp_path / "ledger.json"
    scratch.write_text(
        json.dumps({"entries": [_spend("held_out_1", _first("held_out_1"))]})
    )
    assert "only the committed ledger" in _why(ledger_path=scratch)
    assert sb.held_out_refusal("development", 2, ARMS, development_verdict=None) is None
    # the script refuses before anything is generated and writes nothing
    out = tmp_path / "held.json"
    dev = tmp_path / "dev_verdict.json"
    dev.write_text(json.dumps(_dev()))
    code = bench.main(
        [
            "run",
            "--split",
            "held_out_1",
            "--n",
            "4",
            "--arms",
            ",".join(ARMS),
            "--development-verdict",
            str(dev),
            "--ledger",
            str(scratch),
            "--out",
            str(out),
        ]
    )
    assert code == 2 and not out.exists()


def test_the_held_out_gate_opens_only_on_its_spend_line_a_clean_tree_and_a_full_development_verdict(
    gate,
):
    first = _first("held_out_1")
    gate.write([_spend("held_out_1", first)])
    assert _why() is None
    assert gate.path.read_text() == json.dumps(
        {"entries": [_spend("held_out_1", first)]}
    )
    opened = _open()
    assert (opened.split, list(opened.seeds), opened.reading) == (
        "held_out_1",
        first,
        "all",
    )
    assert opened.development == {"record_sha256": _DEV["record"].sha, "reading": "all"}
    # opening appends the opened line and a mark outside the tree; the dry check above wrote nothing
    assert [e["event"] for e in json.loads(gate.path.read_text())["entries"]] == [
        "spend",
        "opened",
    ]
    assert len(gate.marks.read_text().splitlines()) == 1
    gate.marks.unlink()
    cases = {
        "already scored": [
            _spend("held_out_1", first),
            {"event": "result", "set": "held_out_1"},
        ],
        # a result line before a later spend line: the set was scored once, it is never scored again
        "one run per held-out set": [
            _spend("held_out_1", first),
            {"event": "result", "set": "held_out_1"},
            _spend("held_out_1", first),
        ],
        "not the first n/2": [_spend("held_out_1", _first("held_out_1", 3)[1:])],
        "does not match": [_spend("held_out_1", first, thresholds_sha256="0" * 64)],
        "not the spend line's arms": [_spend("held_out_1", first, arms=["E"])],
    }
    for words, entries in cases.items():
        gate.write(entries)
        assert words in _why(), words
    gate.write([_spend("held_out_1", first)])
    assert "not twice" in _why(n=6)
    # the development verdict: the planted controls, its completeness, its record, its digests
    for words, dev in {
        "no held-out look is run": _dev(
            planted={
                "S+:planted-good": {"verdict": "supported"},
                "S+:planted-bad": {"verdict": "unsupported"},
            }
        ),
        "fewer than the look's n=4": _dev(complete=3),
        # N3: a reading given by hand on development is not carried
        "a reading given by hand is not carried": _dev(reading_from="given"),
        "record_sha256": _dev(record_sha256=None),
        "digests": _dev(digests={}),
        "no development verdict": None,
    }.items():
        assert words in _why(development_verdict=dev), words
    # the tree: clean but for the ledger, at the spend line's commit or one that changed the ledger alone
    gate.state["dirty"] = ["src/neuroscifi/sleep/phases.py"]
    assert "not clean" in _why()
    gate.state["dirty"] = [gate.path.name]
    assert _why() is None
    gate.state["commit"] = "beef"
    gate.state["diff"] = f"{gate.path.name}\nscripts/bench_sleep.py\n"
    assert "not the spend line's commit" in _why()
    gate.state["diff"] = f"{gate.path.name}\n"
    assert _why() is None


def test_held_out_2_replicates_a_supported_held_out_1_look_at_the_same_n(gate):
    gate.write([_spend("held_out_2", _first("held_out_2"))])
    ho1 = {
        "split": "held_out_1",
        "n": 4,
        "record_sha256": "b" * 64,
        "digests": sb.digests(),
        "H2": {"S+:recheck_order": {"verdict": "supported"}},
    }
    assert "give its verdict" in _why("held_out_2")
    assert "same n" in _why("held_out_2", held_out_1_verdict=ho1 | {"n": 6})
    assert "nothing to replicate" in _why(
        "held_out_2",
        held_out_1_verdict=ho1 | {"H2": {"S+:recheck_order": {"verdict": "void"}}},
    )
    assert "record_sha256" in _why(
        "held_out_2", held_out_1_verdict=ho1 | {"record_sha256": None}
    )
    assert _why("held_out_2", held_out_1_verdict=ho1) is None


def _held_out_run(tmp_path, *extra):
    dev = tmp_path / "dev_verdict.json"
    dev.write_text(json.dumps(_dev()))
    return bench.main(
        [
            "run",
            "--split",
            "held_out_1",
            "--n",
            "4",
            "--arms",
            ",".join(ARMS),
            "--development-verdict",
            str(dev),
            "--development-record",
            str(_DEV["record"].path),
            "--out",
            str(tmp_path / "held.json"),
            *extra,
        ]
    )


def test_a_held_out_set_is_held_to_one_run_end_to_end(
    gate, tmp_path, capsys, monkeypatch
):
    """N1: the gate opens, the run fails at its first world (harness_world raises here: no held-out world is ever
    generated), and the run appends the set's result line, "failed", in its `finally`; the same spend line then
    opens nothing."""
    first = _first("held_out_1")
    gate.write([_spend("held_out_1", first)])
    seen = []

    def first_world(*a, **k):
        # what the ledger holds when the first world would be generated
        seen.append([e["event"] for e in json.loads(gate.path.read_text())["entries"]])
        raise AssertionError("a world was generated")

    monkeypatch.setattr(sw, "harness_world", first_world)
    with pytest.raises(AssertionError, match="a world was generated"):
        _held_out_run(tmp_path)
    assert seen == [["spend", "opened"]]
    entries = json.loads(gate.path.read_text())["entries"]
    assert entries[0] == _spend("held_out_1", first)
    assert entries[1]["event"] == "opened" and entries[1]["seeds"] == first
    assert entries[2] | {"at": None} == {
        "event": "result",
        "set": "held_out_1",
        "at": None,
        "seeds": first,
        "sha256": "failed",
    }
    assert not (tmp_path / "held.json").exists()
    capsys.readouterr()
    assert _held_out_run(tmp_path) == 2
    assert "already scored" in capsys.readouterr().err
    assert (
        json.loads(gate.path.read_text())["entries"] == entries
    )  # a refusal writes nothing
    # removing the result line again does not reopen the set once it is committed
    gate.commit(entries)
    gate.write(entries[:1], commit=False)
    assert "does not begin with every committed entry" in _why()
    gate.write(
        [{"event": "pilot_run", "set": "pilot", "edited": True}] + entries, commit=False
    )
    assert "does not begin with every committed entry" in _why()
    gate.write(entries[:1], commit=False)
    gate.state["history"] = None  # git cannot show the committed ledger
    assert "could not be read" in _why()


def test_a_killed_held_out_run_or_a_checkout_of_its_ledger_never_opens_the_set_again(
    gate, tmp_path, capsys
):
    """Security N1 / code 1: the gate appends the opened line (and a mark in git's directory) before it returns; a
    run killed after that leaves no result line, and the set stays refused; a `git checkout` of the ledger drops the
    uncommitted opened line, and the mark still refuses; the spend line must be committed at HEAD."""
    first = _first("held_out_1")
    gate.write([_spend("held_out_1", first)])
    _open()  # the run is killed (SIGKILL) right after the gate: no result line
    entries = json.loads(gate.path.read_text())["entries"]
    assert [e["event"] for e in entries] == ["spend", "opened"]
    assert entries[1]["commit"] == "c0ffee"
    assert entries[1]["development_record_sha256"] == _DEV["record"].sha
    assert "was opened before: the ledger holds an opened entry" in _why()
    assert _held_out_run(tmp_path) == 2
    assert "opened before" in capsys.readouterr().err
    assert json.loads(gate.path.read_text())["entries"] == entries
    # `git checkout` of the ledger: the uncommitted opened line is gone, the mark outside the tree is not
    gate.write(entries[:1], commit=False)
    assert "opened before in this clone" in _why()
    with pytest.raises(sb.HeldOutRefused, match="opened before in this clone"):
        _open()
    assert json.loads(gate.path.read_text())["entries"] == entries[:1]
    # a spend line written but not committed opens nothing, and the refusal says what to do
    gate.marks.unlink()
    gate.state["history"] = []
    why = _why()
    assert why.startswith(
        "held_out_1's spend line is not committed at HEAD: commit the ledger with the spend line (git add "
    ), why
    assert not gate.marks.exists()


def test_a_commit_that_removed_a_ledger_line_or_a_verdict_its_record_does_not_give_opens_nothing(
    gate, tmp_path
):
    """Code 7: every committed version of the ledger since the spend line's commit begins with the one before it;
    the development verdict is recomputed from the record it names (.json or .json.gz, the SHA-256 of the unpacked
    bytes), and a field that is not the recomputed one is refused."""
    first = _first("held_out_1")
    pilot = {"event": "pilot_run", "set": "pilot"}
    spend = _spend("held_out_1", first)
    result = {"event": "result", "set": "held_out_1", "sha256": "failed"}
    gate.write([pilot, spend])
    gate.commit([pilot, spend, result])
    gate.commit([pilot, spend])  # a commit that removed the result line
    assert "removed or edited a ledger entry" in _why()
    # a version before the spend line's commit is not checked
    gate.state["history"] = [
        json.dumps({"entries": [pilot | {"old": True}]}),
        json.dumps({"entries": [pilot, spend]}),
    ]
    assert _why() is None
    gate.commit([pilot | {"edited": True}, spend])
    gate.write([pilot | {"edited": True}, spend], commit=False)
    assert "removed or edited a ledger entry" in _why()
    gate.write([spend])
    assert _why() is None
    # the record the verdict names, packed or not
    packed = tmp_path / "dev.json.gz"
    packed.write_bytes(gzip.compress(_DEV["record"].text.encode()))
    assert _why(development_record=packed) is None
    other = tmp_path / "other.json"
    other.write_text(_DEV["record"].text + "\n")
    assert "not the one the development verdict names" in _why(development_record=other)
    plain = tmp_path / "dev.txt"
    plain.write_text(_DEV["record"].text)
    assert ".json or .json.gz" in _why(development_record=plain)
    assert "no development record" in _why(development_record=None)
    # the verdict's fields edited by hand: the recomputed verdict refuses them
    assert "differs in: complete" in _why(development_verdict=_dev(complete=60))
    assert "differs in: reading" in _why(development_verdict=_dev(reading="fallback"))
    edited = _dev()
    edited["H1"]["outcome"] = "degraded"  # the record gives intact
    assert "differs in: words" in _why(development_verdict=edited)
    # a record whose planted control fails: refused from the recomputed words, whatever the verdict says
    bad = json.dumps(record(good=0.0))
    failing = tmp_path / "failing.json"
    failing.write_text(bad)
    why = _why(
        development_verdict=_dev(
            record_sha256=hashlib.sha256(bad.encode()).hexdigest()
        ),
        development_record=failing,
    )
    assert why.startswith(
        "recomputed from its record, the development verdict has P-13 "
    ), why
    assert "no held-out look is run" in why and not gate.marks.exists()


def test_a_successful_held_out_run_appends_its_records_sha256(
    gate, tmp_path, monkeypatch
):
    """N1: the result line names the record's SHA-256 (run_instance stubbed: no world)."""
    gate.write([_spend("held_out_1", _first("held_out_1"))])
    monkeypatch.setattr(
        sb,
        "run_instance",
        lambda spec, seed, arms, stats, **kw: {
            "world": spec["name"],
            "seed": seed,
            "arms": {a: {"failed": "stub"} for a in arms},
        },
    )
    monkeypatch.setattr(sb, "link_share", lambda record: None)
    monkeypatch.setattr(sb, "instances", lambda split, n: [({"name": "stub"}, 0)])
    assert _held_out_run(tmp_path) == 0
    line = json.loads(gate.path.read_text())["entries"][-1]
    sha = hashlib.sha256((tmp_path / "held.json").read_bytes()).hexdigest()
    assert (line["event"], line["sha256"]) == ("result", sha)
    assert "already scored" in _why()


def test_the_result_line_is_appended_as_text_and_every_earlier_byte_stays(gate):
    """N1: on the committed ledger's own layout, the result line goes in after the last entry; the bytes before it
    are unchanged."""
    text = (ROOT / "docs/quality/evidence/sleep_seed_ledger.json").read_text()
    gate.path.write_text(text)
    opened = sb._Opened("held_out_1", [2001, 2002], ARMS, "all", {}, None)
    line = sb.record_result(opened, "f" * 64)
    new = gate.path.read_text()
    assert new.startswith(text[: -len("\n  ]\n}\n")] + ",\n    {")
    assert json.loads(new)["entries"] == json.loads(text)["entries"] + [line]
    assert {k: v for k, v in json.loads(new).items() if k != "entries"} == {
        k: v for k, v in json.loads(text).items() if k != "entries"
    }


def test_the_tree_is_never_read_as_clean_when_git_cannot_say(monkeypatch):
    """N5: a failed `git status` refuses (it was read as a clean tree); untracked files are listed whatever the
    git configuration says."""
    calls = []

    def git(*args):
        calls.append(args)
        return None if args[0] == "status" else "c0ffee\n"

    monkeypatch.setattr(sb, "_git", git)
    with pytest.raises(sb.HeldOutRefused, match="git could not read the tree"):
        sb.tree()
    assert ("status", "--porcelain", "--untracked-files=all") in calls
    monkeypatch.setattr(
        sb, "_git", lambda *a: "c0ffee\n" if a[0] == "rev-parse" else "?? a/new.py\n"
    )
    assert sb.tree() == {"commit": "c0ffee", "dirty": ["a/new.py"]}
    monkeypatch.setattr(sb, "_git", lambda *a: None if a[0] == "rev-parse" else "")
    with pytest.raises(sb.HeldOutRefused):
        sb.tree()


def test_run_instance_refuses_a_held_out_instance_without_the_gate(gate):
    """M3: the guard is in the harness, not only in the script, and runs before any world is generated."""
    dev_spec = sb.instances("development", 1)[0][0]
    seed = _first("held_out_1", 1)[0]
    with pytest.raises(sb.HeldOutRefused, match="open_held_out"):
        sb.run_instance(dev_spec, seed, ["E"], stats)
    gate.write([_spend("held_out_1", _first("held_out_1"))])
    opened = _open()
    with pytest.raises(sb.HeldOutRefused, match="not the spend line's"):
        sb.run_instance(dev_spec, seed, ["K"], stats, opened=opened)
    with pytest.raises(sb.HeldOutRefused):
        sb.run_instance(
            dev_spec, _first("held_out_2", 1)[0], ["E"], stats, opened=opened
        )


def test_the_tuning_ledger_logs_each_value_first_and_refuses_a_seventh(
    tmp_path, monkeypatch
):
    path = tmp_path / "tuning.jsonl"
    monkeypatch.setattr(bench, "TUNING", path)
    for v in (0.0, 0.05, 0.1, 0.15, 0.2, 0.25):
        assert bench.tuning_refusal("development", {"breadth_floor": v}, path) is None
        bench.log_values({"breadth_floor": v}, path, "c0ffee")
    bench.log_values(
        {"breadth_floor": 0.25}, path, "c0ffee"
    )  # a logged value is not logged twice
    assert len(bench.logged(path)) == 6
    assert "no seventh" in bench.tuning_refusal(
        "development", {"breadth_floor": 0.3}, path
    )
    assert bench.tuning_refusal("development", {"breadth_floor": 0.1}, path) is None
    # N2: on a held-out set only the carried value runs; without a carry line, the registered value only
    assert bench.tuning_refusal("held_out_1", {"stop_rule": 3}, path) is None
    assert "no carry line: the registered value" in bench.tuning_refusal(
        "held_out_1", {"stop_rule": 2}, path
    )
    assert "no carry line" in bench.tuning_refusal(
        "held_out_1", {"breadth_floor": 0.1}, path
    )  # logged on development, but not carried
    with path.open("a") as fh:
        fh.write(
            json.dumps({"event": "carry", "candidate": "breadth_floor", "value": 0.1})
            + "\n"
        )
    assert bench.tuning_refusal("held_out_1", {"breadth_floor": 0.1}, path) is None
    for other in (0.2, 0.25, 0.0):
        assert "its carry line" in bench.tuning_refusal(
            "held_out_1", {"breadth_floor": other}, path
        )
    assert "committed tuning ledger" in bench.tuning_refusal(
        "held_out_1", {"breadth_floor": 0.1}, tmp_path / "other.jsonl"
    )
    with path.open("a") as fh:
        fh.write(
            json.dumps({"event": "carry", "candidate": "breadth_floor", "value": 0.2})
            + "\n"
        )
    assert "more than one carry line" in bench.tuning_refusal(
        "held_out_1", {"breadth_floor": 0.1}, path
    )
    assert bench.values_run(["S+:stop_rule", "S0"], {}) == {"stop_rule": 3}
    assert bench.values_run(["S+:all"], {"stop_rule": 2}) == {
        "recheck_order": "rotation",
        "breadth_floor": 0.2,
        "stop_rule": 2,
        "agenda_continuity": True,
    }


def _tuned(value, pas, candidate="breadth_floor"):
    arm = f"S+:{candidate}"
    return {
        "split": "development",
        "cycles": 14,
        "reading": "all",
        "arms": ["E", arm],
        "values": {candidate: value},
        "instances": [
            {
                "world": "w",
                "seed": k,
                "arms": {arm: {"figures": {"all": {"measures": {"PA": pa}}}}},
            }
            for k, pa in enumerate(pas)
        ],
    }


def test_the_carry_line_names_the_development_best_by_pa_before_any_spend(
    tmp_path, monkeypatch
):
    """N2: the mean PA of each value's S+ arm over the same instances; 0.1 (0.55) beats 0.2 (0.50) and 0.05 (0.45);
    on a tie the registered value 0.2 is carried, else the value logged first; refused after a spend line, for a
    second carry line, for a value never logged and for records of different instances."""
    tuning = tmp_path / "tuning.jsonl"
    ledger = tmp_path / "ledger.json"
    ledger.write_text(json.dumps({"entries": []}))
    monkeypatch.setattr(sb, "LEDGER", ledger)
    for v in (0.2, 0.1, 0.05):
        bench.log_values({"breadth_floor": v}, tuning, "c0ffee")
    recs = [
        ("a.json", "a" * 64, _tuned(0.2, [0.5, 0.5])),
        ("b.json", "b" * 64, _tuned(0.1, [0.6, 0.5])),
        ("c.json", "c" * 64, _tuned(0.05, [0.4, 0.5])),
    ]
    (line,) = bench.carry_lines(recs, tuning, "c0ffee")
    assert (line["event"], line["candidate"], line["value"]) == (
        "carry",
        "breadth_floor",
        0.1,
    )
    assert [(t["value"], t["PA"]) for t in line["tried"]] == [
        (0.2, pytest.approx(0.5)),
        (0.1, pytest.approx(0.55)),
        (0.05, pytest.approx(0.45)),
    ]
    tie = [
        ("b.json", "b" * 64, _tuned(0.1, [0.5, 0.5])),
        ("a.json", "a" * 64, _tuned(0.2, [0.5, 0.5])),
    ]
    assert bench.carry_lines(tie, tuning, "c0ffee")[0]["value"] == 0.2
    tie = [
        ("c.json", "c" * 64, _tuned(0.05, [0.5, 0.5])),
        ("b.json", "b" * 64, _tuned(0.1, [0.5, 0.5])),
    ]
    assert bench.carry_lines(tie, tuning, "c0ffee")[0]["value"] == 0.1
    with pytest.raises(SystemExit, match="never logged"):
        bench.carry_lines([("d", "d" * 64, _tuned(0.3, [0.9, 0.9]))], tuning, "c0ffee")
    other = _tuned(0.05, [0.4, 0.5])
    other["instances"][1]["seed"] = 99
    with pytest.raises(SystemExit, match="same instances"):
        bench.carry_lines(recs[:2] + [("c", "c" * 64, other)], tuning, "c0ffee")
    best = tmp_path / "b.json"
    best.write_text(json.dumps(recs[1][2]))
    assert (
        bench.main(["carry", "--record", str(best), "--tuning-ledger", str(tuning)])
        == 0
    )
    assert bench._carries(bench.logged(tuning)) == {"breadth_floor": [0.1]}
    with pytest.raises(SystemExit, match="already has a carry line"):
        bench.carry_lines(recs, tuning, "c0ffee")
    ledger.write_text(json.dumps({"entries": [_spend("held_out_1", [2001])]}))
    with pytest.raises(SystemExit, match="before any spend"):
        bench.carry_lines(recs, tmp_path / "fresh.jsonl", "c0ffee")


def test_a_held_out_run_at_a_value_other_than_the_carried_one_is_refused_before_anything(
    gate, tmp_path, monkeypatch, capsys
):
    """N2: refused before the gate opens: no world, no result line."""
    tuning = tmp_path / "tuning.jsonl"
    tuning.write_text(
        json.dumps({"event": "carry", "candidate": "breadth_floor", "value": 0.1})
        + "\n"
    )
    monkeypatch.setattr(bench, "TUNING", tuning)
    gate.write(
        [_spend("held_out_1", _first("held_out_1"), arms=ARMS + ["S+:breadth_floor"])]
    )
    before = gate.path.read_text()
    for extra in (
        ["--set", "breadth_floor=0.2"],
        [],  # the registered value 0.2, not the carried 0.1
        ["--set", "breadth_floor=0.1", "--tuning-ledger", str(tmp_path / "t2.jsonl")],
    ):
        dev = tmp_path / "dev_verdict.json"
        dev.write_text(json.dumps(_dev()))
        code = bench.main(
            [
                "run",
                "--split",
                "held_out_1",
                "--n",
                "4",
                "--arms",
                ",".join(ARMS + ["S+:breadth_floor"]),
                "--development-verdict",
                str(dev),
                "--out",
                str(tmp_path / "held.json"),
                *extra,
            ]
        )
        assert code == 2 and "refused" in capsys.readouterr().err
    assert gate.path.read_text() == before and not (tmp_path / "held.json").exists()


def test_part_2_sizing_takes_the_largest_need_within_floor_and_ceiling():
    """Spreads are statistics.stdev of the paired differences (as the pilot's sizing scripts); with every difference
    0 every need is 2 (instances_required) and n is the floor, 30; a forgetting spread above the pilot's 0.1045
    (whose need, 245, the preregistration shows above the ceiling) gives n = 200 and the registered sentence."""
    rec = record((0.0, 0, False, 0))
    for inst in rec["instances"]:
        for arm in ("R", "S0", "S+:recheck_order"):
            inst["arms"][arm] = json.loads(json.dumps(inst["arms"]["E"]))
    rec["arms"] = ["E", "R", "S0", "S+:recheck_order"]
    out = sb.size(rec, stats, reading="all")
    assert (
        set(out["sds"].values()) == {0.0}
        and out["n"] == 30
        and out["above_ceiling"] == []
    )
    assert out["note"] == "n=30"
    diffs = [0.2 * (1 if i % 2 else -1) for i in range(N)]
    for inst, d in zip(rec["instances"], diffs):
        inst["arms"]["S+:recheck_order"]["figures"]["all"]["measures"]["FG"] += d
    out = sb.size(rec, stats, reading="all")
    assert (
        out["sds"]["H2:NI-FG"] == pytest.approx(statistics.stdev(diffs))
        and statistics.stdev(diffs) > 0.1045
    )
    assert out["n"] == 200 and "H2:NI-FG" in out["above_ceiling"]
    assert out["note"] == "run at n=200, gates as registered"
    assert set(out["need"]) == {f"H2:{k}" for k in sb.SIZED["H2"]} | {
        f"H1:{k}" for k in sb.SIZED["H1"]
    } | {"G-LATE:E", "G-LATE:R", "G-LATE:S0"}


def test_the_script_writes_a_record_and_a_verdict_with_failures_first(tmp_path, capsys):
    out = tmp_path / "r.json"
    tuning = tmp_path / "tuning.jsonl"
    assert (
        bench.main(
            [
                "run",
                "--split",
                "development",
                "--n",
                "1",
                "--cycles",
                "2",
                "--arms",
                "E,R,O,S+:stop_rule",
                "--tuning-ledger",
                str(tuning),
                "--out",
                str(out),
            ]
        )
        == 0
    )
    rec = json.loads(out.read_text())
    assert list(rec)[:3] == ["schema", "failures", "command"] and rec["failures"] == []
    assert (
        rec["command"].startswith('cd "$REPO" && python scripts/bench_sleep.py run')
        and str(tmp_path) not in rec["command"]
    )
    assert rec["digests"]["thresholds_sha256"] == THRESHOLDS_SHA256
    assert (
        rec["digests"]["generator_sha256"] == THRESHOLDS["worlds"]["generator_sha256"]
    )
    assert rec["digests"]["splits_sha256"] == THRESHOLDS["worlds"]["splits_sha256"]
    assert rec["digests"]["seeds_sha256"] == THRESHOLDS["seed_sets"]["seeds_sha256"]
    assert [i["seed"] for i in rec["instances"]] == [1001] and set(
        rec["instances"][0]["arms"]
    ) == {"E", "R", "O", "S+:stop_rule"}
    assert rec["instances"][0]["arms"]["O"]["figures"]["all"]["measures"]["PA"] == 1.0
    # S2: the reading and its statement are stored; M2: the registered value was logged first, without --set
    assert rec["reading"] in ("all", "fallback") and "statement" in rec["fallback"]
    assert rec["values"] == {"stop_rule": 3}
    assert [(x["candidate"], x["value"]) for x in bench.logged(tuning)] == [
        ("stop_rule", 3)
    ]
    capsys.readouterr()
    verdict = tmp_path / "v.json"
    assert bench.main(["verdict", "--record", str(out), "--out", str(verdict)]) == 0
    printed = capsys.readouterr().out.splitlines()
    assert printed[0] == "failures: 0" and printed[1].startswith("reading: ")
    assert any(line.startswith("known difference: manual start") for line in printed)
    assert any(line.startswith("rotation: recheck_order") for line in printed)
    assert any(line.startswith("B-GROW (file growth per cycle") for line in printed)
    assert any(line.startswith("  S+:stop_rule: ") for line in printed)  # phase C
    v = json.loads(verdict.read_text())
    assert list(v)[0] == "failures"
    assert v["record_sha256"] == hashlib.sha256(out.read_bytes()).hexdigest()


THRESHOLDS_SHA256 = "e07efd7e8f9e3606401a7b02653e2d58e4c1d8b273f11c58aff7caf7ab9a9367"
