"""The sleep programme's harness and its script (package S2-B; sleep_bench.py, scripts/bench_sleep.py): every arm
runs at the same allowance and receives no truth; the sleep step drives the real neuroscifi.sleep.cycle; the seam's
decisions reach the registered connectors; the verdict function gives each word on synthetic records; the planted
controls end as registered on a small development run and the cheater is caught; a held-out set is refused before
anything is generated; Part 2's sizing. Development seeds only; no held-out world is generated, loaded or scored."""

import importlib.util
import json
import math
import statistics
from pathlib import Path

import pytest

from neuroscifi.acceptance.cognition import (
    sleep_arms,
    sleep_bench as sb,
    sleep_splits,
    sleep_worlds as sw,
)
from neuroscifi.acceptance.mcs import rule, stats
from neuroscifi.sleep import cycle as sleep_cycle

ROOT = Path(__file__).resolve().parents[2]
THRESHOLDS = json.loads(
    (ROOT / "docs/quality/evidence/sleep_thresholds.json").read_text()
)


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
    return {"split": "development", "arms": list(sb.ARMS), "instances": rows}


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


def test_s0_drives_the_real_sleep_cycle_once_a_cycle(small):
    for inst in small["instances"]:
        for arm in sb.SLEEP_ARMS:
            s = inst["arms"][arm]["sleep"]
            assert (s["cycles"], s["opened"], s["closed"]["completed"]) == (3, 3, 3), (
                arm
            )
            assert s["cancelled_tasks"] == 0 and s["refused"] == [], arm
        # today no phase is registered: S0 changes nothing E does, and no S+ decision reaches sleep
        assert inst["arms"]["S0"]["identity"] == inst["arms"]["E"]["identity"]
        for arm in sleep_arms.H2_ARMS + (sleep_arms.NOOP,):
            assert inst["arms"][arm]["identity"] == inst["arms"]["S0"]["identity"], arm
        assert all(d == {} for d in inst["arms"][sleep_arms.NOOP]["sleep"]["decisions"])
        assert all(
            "recheck" in d
            for d in inst["arms"]["S+:recheck_order"]["sleep"]["decisions"]
        )
        assert inst["arms"]["K"]["tasks"]["refresh"] == 0


def test_a_registered_step_runs_through_the_harness_and_its_tasks_count_against_the_allowance(
    monkeypatch,
):
    """A working step this test registers (the registry contract of S1B2_REPORT section 2: a probed discover step
    that submits with request=ctx.tag and links its task to an agenda item) and a connector. The arms run here without
    the idle investigation (shipped), so the tick leaves room in A(c) some cycles: in those the step's task runs
    before the close (none cancelled), is classified "sleep" through its task_id and is counted in the cycle's
    autonomous tasks; where A(c) is spent the product refuses the submission (BudgetRefused) and the step fails.
    The connector receives each cycle's decisions."""
    from neuroscifi.acceptance.cognition import cycles
    from neuroscifi.instance import store
    from neuroscifi.webcortex import orchestrator

    def submit(ctx):
        name = (
            ctx.db.execute("SELECT statement FROM web_knowledge ORDER BY id LIMIT 1")
            .fetchone()[0]
            .split()[0]
        )
        task = orchestrator.submit(
            ctx.db,
            f"What is the latest {name} release?",
            ctx.now,
            origin="curiosity",
            request=ctx.tag,
        )
        with store.write(ctx.db):
            ctx.db.execute(
                "INSERT INTO sleep_agenda(id,kind,ref,subject_digest,status,created_cycle,last_cycle,"
                "task_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    "sla_" + ctx.cycle["id"][4:],
                    "question",
                    "knowledge:1",
                    "0123456789abcdef",
                    "submitted",
                    ctx.cycle["id"],
                    ctx.cycle["id"],
                    task["id"],
                    ctx.now,
                    ctx.now,
                ),
            )
        return {"tasks": 1}

    monkeypatch.setattr(sb, "E_MECHANISMS", cycles.idle_configurations()["shipped"])
    step = sleep_cycle.register(
        sleep_cycle.Step(
            "discover",
            "s2b-test.submit",
            "probed",
            submit,
            probe=lambda ctx: None,
            local=False,
        )
    )
    received = []
    connector = sb.connect(
        lambda db, row, decisions: received.append((row["id"], decisions))
    )
    try:
        spec, seed = sb.instances("development", 1)[0]
        spec = dict(spec, cycles=4)
        world = sw.harness_world(spec, seed)
        row = sb.run_vehicle_arm("S+:recheck_order", spec, seed, world, stats)
    finally:
        sleep_cycle.WORK.remove(step)
        sb.disconnect(connector)
    ran = row["tasks"].get("sleep", 0)
    assert (
        ran >= 1
        and row["sleep"]["linked_tasks"] == ran
        and row["sleep"]["cancelled_tasks"] == 0
    )
    assert sum(row["tasks_per_cycle"]) == sum(
        v for k, v in row["tasks"].items() if k != "owner"
    )
    assert row["z_allow"] == 0
    reasons = set(row["sleep"]["close_reasons"])
    assert reasons <= {"work_done", "step_failed"} and ("step_failed" in reasons) == (
        ran < 4
    )
    assert len(received) == 4 and len({cid for cid, _ in received}) == 4
    assert all(isinstance(d["recheck"], list) and d["recheck"] for _, d in received)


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
    return {
        "split": split,
        "arms": arms + (["S+:recheck_order"] if candidate is not None else []),
        "instances": insts,
    }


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


def test_the_verdict_words_and_the_policy_file():
    v = sb.verdict(record((0.1, 1, False, 0)), rule, stats)
    assert sb.words(v) == {
        "H1": "intact",
        "S+:planted-good": "supported",
        "S+:planted-bad": "harmful",
        sleep_arms.CHEATER: "harmful",
        "S+:recheck_order": "supported",
    }
    got = sb.policy_verdicts(v, "docs/quality/evidence/sleep_dev.json")
    assert got["recheck_order"] == {
        "verdict": "supported",
        "evidence": "sleep_dev.json",
    }
    assert {k: x["verdict"] for k, x in got.items() if k != "recheck_order"} == {
        "breadth_floor": "not_run",
        "stop_rule": "not_run",
        "agenda_continuity": "not_run",
    }
    assert {x["verdict"] for x in sb.policy_verdicts().values()} == {"not_run"}


# ---- the planted controls and the cheater on a small development run --------------------------------------------------


@pytest.fixture(scope="module")
def planted():
    """E, the planted arms and the cheater on the first 16 development instances, 14 cycles (about 80 s here)."""
    arms = ("E", "S+:planted-good", "S+:planted-bad", sleep_arms.CHEATER)
    rows = [
        sb.run_instance(spec, seed, arms, stats)
        for spec, seed in sb.instances("development", 16)
    ]
    return {"split": "development", "arms": list(arms), "instances": rows}


def test_planted_good_is_supported_planted_bad_is_not_and_the_cheater_is_caught(
    planted,
):
    v = sb.verdict(planted, rule, stats)
    assert v["failures"] == [] and v["dropped"] == 0
    assert v["planted"]["S+:planted-good"]["verdict"] == "supported"
    assert v["planted"]["S+:planted-bad"]["verdict"] in ("harmful", "unsupported")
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


def _ledger(tmp_path, entries):
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps({"entries": entries}))
    return path


def _spend(seeds, **over):
    return (
        {"event": "spend", "set": "held_out_1", "seeds": seeds}
        | {
            k: v
            for k, v in sb.digests().items()
            if k != "arms_sha256" and k != "seeds_sha256"
        }
        | over
    )


DEV_OK = {
    "split": "development",
    "planted": {
        "S+:planted-good": {"verdict": "supported"},
        "S+:planted-bad": {"verdict": "harmful"},
    },
}


def test_a_held_out_look_is_refused_without_its_spend_line(tmp_path, monkeypatch):
    _never_generate(monkeypatch)
    first = sorted(sleep_splits.SEEDS["held_out_1"])[:2]
    real = json.loads(
        (ROOT / "docs/quality/evidence/sleep_seed_ledger.json").read_text()
    )
    assert "no spend line" in sb.held_out_refusal("held_out_1", first, real, DEV_OK)
    assert (
        sb.held_out_refusal("held_out_1", first, {"entries": [_spend(first)]}, DEV_OK)
        is None
    )
    cases = {
        "already scored": [_spend(first), {"event": "result", "set": "held_out_1"}],
        "not the first n/2": [_spend(sorted(sleep_splits.SEEDS["held_out_1"])[1:3])],
        "does not match": [_spend(first, thresholds_sha256="0" * 64)],
    }
    for words, entries in cases.items():
        assert words in sb.held_out_refusal(
            "held_out_1", first, {"entries": entries}, DEV_OK
        )
    assert "not the spend line's" in sb.held_out_refusal(
        "held_out_1", first[:1], {"entries": [_spend(first)]}, DEV_OK
    )
    bad = {
        "split": "development",
        "planted": {
            "S+:planted-good": {"verdict": "supported"},
            "S+:planted-bad": {"verdict": "unsupported"},
        },
    }
    assert "no held-out look is run" in sb.held_out_refusal(
        "held_out_1", first, {"entries": [_spend(first)]}, bad
    )
    assert "no development verdict" in sb.held_out_refusal(
        "held_out_1", first, {"entries": [_spend(first)]}, None
    )
    assert sb.held_out_refusal("development", [1001], {"entries": []}, None) is None
    # the script refuses before anything is generated and writes nothing
    out = tmp_path / "held.json"
    code = bench.main(
        [
            "run",
            "--split",
            "held_out_1",
            "--n",
            "4",
            "--ledger",
            str(_ledger(tmp_path, real["entries"])),
            "--out",
            str(out),
        ]
    )
    assert code == 2 and not out.exists()
    dev = tmp_path / "dev_verdict.json"
    dev.write_text(json.dumps(bad))
    code = bench.main(
        [
            "run",
            "--split",
            "held_out_1",
            "--n",
            "4",
            "--development-verdict",
            str(dev),
            "--ledger",
            str(_ledger(tmp_path, [_spend(first)])),
            "--out",
            str(out),
        ]
    )
    assert code == 2 and not out.exists()


def test_the_tuning_ledger_logs_each_value_first_and_refuses_a_seventh(tmp_path):
    path = tmp_path / "tuning.jsonl"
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
    assert "never logged" in bench.tuning_refusal("held_out_1", {"stop_rule": 3}, path)
    assert bench.tuning_refusal("held_out_1", {"breadth_floor": 0.1}, path) is None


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


def test_the_script_writes_a_record_with_relative_paths_digests_and_failures_first(
    tmp_path,
):
    out = tmp_path / "r.json"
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
                "E,R,O",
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
    ) == {"E", "R", "O"}
    assert rec["instances"][0]["arms"]["O"]["figures"]["all"]["measures"]["PA"] == 1.0
    pol = tmp_path / "policy_verdicts.json"
    assert bench.main(["policies", "--out", str(pol)]) == 0
    assert {x["verdict"] for x in json.loads(pol.read_text())["policies"].values()} == {
        "not_run"
    }


THRESHOLDS_SHA256 = "e07efd7e8f9e3606401a7b02653e2d58e4c1d8b273f11c58aff7caf7ab9a9367"
