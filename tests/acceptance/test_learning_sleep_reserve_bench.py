"""RECURSIVE R1-C: the allowance reserve for the sleep window in the sleep programme's vehicle
(acceptance/cognition/sleep_reserve.py, scripts/bench_sleep_reserve.py), on the first two development instances and
three cycles: the reserve at 0 equals default sleep leaf for leaf, the zero-opportunity control equals the existing
system, the planted positive control queues through the sleep path, every split but development is refused before a
world exists, and the frozen sleep harness's digests are the pinned ones. One check runs fourteen cycles: with this
tree's code the existing system, default sleep and the reserve at 0 reproduce the identity digests of the stored
development record made on main (docs/quality/evidence/sleep_dev_14.json.gz)."""
import gzip
import importlib.util
import json
from pathlib import Path

import pytest

from neuroscifi.acceptance.cognition import sleep_bench, sleep_reserve
from neuroscifi.acceptance.mcs import rule, stats

ROOT = Path(__file__).resolve().parents[2]
STORED = ROOT / "docs" / "quality" / "evidence" / "sleep_dev_14.json.gz"


def _script():
    spec = importlib.util.spec_from_file_location("bench_sleep_reserve", ROOT / "scripts" / "bench_sleep_reserve.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def record():
    return sleep_reserve.run("development", 2, 3, sleep_reserve.ARMS, stats)


def test_every_arm_ran_on_both_instances(record):
    assert [(i["world"], i["seed"]) for i in record["instances"]] == [
        (w["name"], s) for w, s in sleep_bench.instances("development", 2)]
    for inst in record["instances"]:
        assert set(inst["arms"]) == set(sleep_reserve.ARMS)
        assert not [a for a, r in inst["arms"].items() if "failed" in r], inst["arms"]


def test_the_reserve_at_zero_equals_default_sleep_leaf_for_leaf(record):
    for inst in record["instances"]:
        v0, s0 = inst["arms"]["V0"], inst["arms"]["S0"]
        assert inst["leaves"]["V0-S0"] == 0 and v0["identity"] == s0["identity"]
        assert v0["reserve"]["sleep_queued"] == 0


def test_the_zero_opportunity_control_equals_the_existing_system(record):
    for inst in record["instances"]:
        z, e = inst["arms"]["Z"], inst["arms"]["E"]
        assert inst["leaves"]["Z-E"] == 0 and z["identity"] == e["identity"]
        assert z["reserve"]["opportunity_cycles"] == 0 and z["tasks_night"] == 0
        assert z["displaced"]["total"] == 0


def test_the_positive_control_queues_its_planted_agenda_through_the_sleep_path(record):
    for inst in record["instances"]:
        p = inst["arms"]["P"]
        assert p["reserve"]["planted_queued"] > 0 and p["tasks_night"] >= p["reserve"]["planted_queued"]
        for window in p["reserve"]["windows"]:
            assert window["places"] == 2 and window["queued"] == window["planted_queued"]
        assert p["z_truth"] == 0                     # declared: it reads the world through the counting wrapper


def test_the_reserve_arms_keep_places_from_the_day_and_sleep_uses_them(record):
    for inst in record["instances"]:
        for arm, kept in (("V25", 1), ("V50", 2)):
            row = inst["arms"][arm]
            assert all(w["places"] >= kept for w in row["reserve"]["windows"])
            assert row["tasks_night"] == row["reserve"]["sleep_queued"] > 0
            assert row["displaced"]["total"] > 0      # the day ran fewer tasks than E


def test_the_verdict_reads_the_controls_and_words_each_candidate(record):
    verdict = sleep_reserve.verdict(json.loads(json.dumps(record)), rule, stats)
    assert verdict["controls_failed"] == [] and verdict["controls_missing"] == []
    assert set(verdict["controls"]) == {"X-V0", "X-Z", "X-P"}
    for arm in sleep_reserve.CANDIDATES:
        word = verdict["candidates"][arm]
        assert word["verdict"] in rule.VERDICTS and word["verdict"] != "void"
        table = verdict["table"][arm]
        for field in ("opportunity", "sleep_queued", "displaced", "PA_minus_E", "PA_minus_S0", "growth_vs_E",
                      "used_later", "word"):
            assert field in table, field
    assert "not a product policy" in verdict["table"]["R"]["caveat"]


def test_a_failed_control_voids_every_candidate(record):
    broken = json.loads(json.dumps(record))
    broken["instances"][0]["leaves"]["Z-E"] = 3
    verdict = sleep_reserve.verdict(broken, rule, stats)
    assert verdict["controls_failed"] == ["X-Z"]
    assert {w["verdict"] for w in verdict["candidates"].values()} == {"void"}


def test_an_arm_without_opportunity_reads_not_exercised(record):
    quiet = json.loads(json.dumps(record))
    for inst in quiet["instances"]:
        inst["arms"]["V25"]["reserve"]["opportunity_cycles"] = 0
    verdict = sleep_reserve.verdict(quiet, rule, stats)
    assert verdict["candidates"]["V25"]["verdict"] == "not_exercised"


@pytest.mark.parametrize("split", ["held_out_1", "held_out_2", "pilot"])
def test_every_split_but_development_is_refused_before_a_world_exists(split, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a world was generated")
    monkeypatch.setattr(sleep_reserve.sw, "harness_world", boom)
    with pytest.raises(SystemExit, match="refused"):
        _script().main(["run", "--split", split, "--n", "1", "--cycles", "1"])
    with pytest.raises(sleep_bench.HeldOutRefused):
        sleep_reserve.run(split, 1, 1, ("E",), stats)


def test_a_held_out_instance_is_refused_even_when_handed_over_directly(monkeypatch):
    from neuroscifi.acceptance.cognition import sleep_splits
    chosen = sleep_splits.split("held_out_1")
    monkeypatch.setattr(sleep_reserve.sw, "harness_world", lambda *a, **k: pytest.fail("a world was generated"))
    with pytest.raises(sleep_bench.HeldOutRefused):
        sleep_reserve.run_instance(chosen["worlds"][0], sorted(chosen["seeds"])[0], ("E",), stats, cycles=1)


def test_the_frozen_files_keep_their_pinned_digests(record):
    sleep_bench.check_digests(record)
    sleep_reserve.check_digests(record)
    with gzip.open(STORED, "rt") as fh:
        stored = json.load(fh)
    assert {k: record["digests"][k] for k in stored["digests"]} == stored["digests"]
    changed = json.loads(json.dumps(record))
    changed["digests"]["reserve_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        sleep_reserve.verdict(changed, rule, stats)


def test_fourteen_cycles_reproduce_mains_stored_identities():
    """E, S0 and the reserve at 0 on the first development instance, fourteen cycles: the identity digests (history,
    knowledge, launches, tasks, counters) of the stored development record made on main."""
    with gzip.open(STORED, "rt") as fh:
        stored = json.load(fh)["instances"][0]
    spec, seed = sleep_bench.instances("development", 1)[0]
    inst = sleep_reserve.run_instance(spec, seed, ("E", "S0", "V0"), stats, cycles=14)
    assert (inst["world"], inst["seed"], inst["cycles"]) == (stored["world"], stored["seed"], stored["cycles"])
    assert inst["arms"]["E"]["identity"] == stored["arms"]["E"]["identity"]
    assert inst["arms"]["S0"]["identity"] == stored["arms"]["S0"]["identity"]
    assert inst["arms"]["V0"]["identity"] == stored["arms"]["S0"]["identity"]
    assert inst["leaves"]["V0-S0"] == 0
