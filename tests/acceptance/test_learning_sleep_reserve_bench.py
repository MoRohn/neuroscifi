"""RECURSIVE R1-C: the allowance reserve for the sleep window in the sleep programme's vehicle
(acceptance/cognition/sleep_reserve.py, scripts/bench_sleep_reserve.py), on the first two development instances and
three cycles: the reserve at 0 equals default sleep leaf for leaf, the zero-opportunity control equals the existing
system, the planted positive control queues through the sleep path, every split but development is refused before a
world exists, and the frozen sleep harness's digests are the pinned ones (a one-byte change of any frozen file makes
the verdict void, with the reason). The words follow docs/learning/PREREGISTRATION.md Part 0, 0.7, checked on
constructed conditions and paired data whose bounds are worked out by hand. One check runs fourteen cycles: with this
tree's code the existing system, default sleep and the reserve at 0 reproduce the identity digests of the stored
development record made on main (docs/quality/evidence/sleep_dev_14.json.gz)."""
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import shutil
import subprocess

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
        for arm in ("V0", "V25", "V50", "Z"):         # undeclared reads are counted, never set to 0
            assert inst["arms"][arm]["z_truth"] == inst["arms"][arm]["sleep"]["reads"]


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
    assert set(verdict["controls"]) == {"X-V0", "X-Z", "X-P"} and verdict["P_queued_share"] == 1.0
    assert verdict["holm_over"] == ["V25-E", "V25-S0", "V50-E", "V50-S0"] and verdict["alpha"] == 0.05
    for arm in sleep_reserve.CANDIDATES:
        word = verdict["candidates"][arm]
        assert word["verdict"] in rule.VERDICTS and word["verdict"] != "void"
        table = verdict["table"][arm]
        for field in ("opportunity", "sleep_queued", "displaced", "PA_minus_E", "PA_minus_S0", "growth_vs_E",
                      "growth_vs_S0", "growth_minus_S0", "used_later", "word"):
            assert field in table, field
        assert table["PA_minus_E"]["alpha_lower"] <= 0.05 / 2      # Holm over four: never the unadjusted level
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


def test_an_arm_with_opportunity_everywhere_that_queued_nothing_reads_not_exercised(record):
    idle = json.loads(json.dumps(record))
    for inst in idle["instances"]:
        assert inst["arms"]["V50"]["reserve"]["opportunity_cycles"] > 0
        inst["arms"]["V50"]["reserve"]["sleep_queued"] = 0
    word = sleep_reserve.verdict(idle, rule, stats)["candidates"]["V50"]
    assert word["verdict"] == "not_exercised" and word["decided_by"] == ["queued"] and word["share"] == 1.0


def test_p_voids_only_when_it_queued_nothing(record):
    some = json.loads(json.dumps(record))
    some["instances"][0]["arms"]["P"]["reserve"]["planted_queued"] = 0
    verdict = sleep_reserve.verdict(some, rule, stats)
    assert verdict["P_queued_share"] == 0.5 and verdict["controls_failed"] == []
    assert "void" not in {w["verdict"] for w in verdict["candidates"].values()}
    for inst in some["instances"]:
        inst["arms"]["P"]["reserve"]["planted_queued"] = 0
    verdict = sleep_reserve.verdict(some, rule, stats)
    assert verdict["P_queued_share"] == 0.0 and verdict["controls_failed"] == ["X-P"]
    assert {w["verdict"] for w in verdict["candidates"].values()} == {"void"}


# ---- the words of Part 0, 0.7, on constructed conditions -------------------------------------------------------------

PASSING = {"X-V0": sleep_reserve._control(0, "lower", 0.0), "X-Z": sleep_reserve._control(0, "lower", 0.0),
           "X-P": sleep_reserve._control(3, "higher", 1.0)}
USED = {"share": 1.0, "queued": 5}


def _conds(e=(0.05, 0.03, 0.07), s0=(0.05, 0.03, 0.07), grow=(1.1, 1.0, 1.2)):
    def gain(est, low, high):
        return {"estimate": est, "lower": low, "upper": high, "margin": 0.02, "direction": "higher", "kind": "gain"}
    return {"G-E": gain(*e) | {"unchanged": 0.0}, "G-S0": gain(*s0),
            "B-GROW": {"estimate": grow[0], "lower": grow[1], "upper": grow[2], "margin": 1.25, "direction": "lower",
                       "kind": "budget"}}


def test_supported_needs_the_lower_bound_above_002_against_both():
    assert sleep_reserve.judge(PASSING, _conds(), USED, rule)["verdict"] == "supported"
    word = sleep_reserve.judge(PASSING, _conds(e=(0.03, 0.015, 0.045)), USED, rule)
    assert word["rule_verdict"] == "supported" and word["verdict"] == "inconclusive"     # 0.015 is not above 0.02
    word = sleep_reserve.judge(PASSING, _conds(s0=(0.03, 0.015, 0.045)), USED, rule)
    assert word["verdict"] == "inconclusive"


def test_harm_is_an_upper_bound_below_minus_002_against_either_or_growth_over_125():
    word = sleep_reserve.judge(PASSING, _conds(s0=(-0.05, -0.07, -0.03)), USED, rule)     # against S0 alone
    assert word["rule_verdict"] == "unsupported" and word["verdict"] == "harmful" and word["decided_by"] == ["G-S0"]
    word = sleep_reserve.judge(PASSING, _conds(e=(-0.05, -0.07, -0.03)), USED, rule)
    assert word["verdict"] == "harmful" and word["decided_by"] == ["G-E"]
    word = sleep_reserve.judge(PASSING, _conds(grow=(1.4, 1.3, 1.5)), USED, rule)
    assert word["verdict"] == "harmful" and word["decided_by"] == ["B-GROW"]
    word = sleep_reserve.judge(PASSING, _conds(e=(-0.02, -0.03, -0.01)), USED, rule)     # below 0, not below -0.02
    assert word["rule_verdict"] == "harmful" and word["verdict"] == "unsupported"


def test_not_exercised_comes_before_any_other_word_and_void_before_it():
    assert sleep_reserve.judge(PASSING, _conds(), {"share": 1.0, "queued": 0}, rule)["verdict"] == "not_exercised"
    assert sleep_reserve.judge(PASSING, _conds(), {"share": 0.15, "queued": 4}, rule)["verdict"] == "not_exercised"
    assert sleep_reserve.judge(PASSING, _conds(), {"share": 0.2, "queued": 4}, rule)["verdict"] == "supported"
    failed = PASSING | {"X-Z": sleep_reserve._control(2, "lower", 0.0)}
    assert sleep_reserve.judge(failed, _conds(), {"share": 1.0, "queued": 0}, rule)["verdict"] == "void"


def test_holm_over_the_four_differences_by_hand():
    # a: every difference 0.03, so both bounds are 0.03 at any level; shown above 0.02 at the first step (0.05 / 4)
    # b, c, d: 0.01 and 0.05, mean 0.03, sd 0.02 * sqrt(2), se 0.02; never shown; judged again at 0.05 / 3
    spread = [0.01, 0.05]
    out = sleep_reserve.gain_bounds({"a": [0.03, 0.03], "b": spread, "c": spread, "d": spread}, stats)
    assert out["a"]["lower"] == pytest.approx(0.03) and out["a"]["upper"] == pytest.approx(0.03)
    assert out["a"]["alpha_lower"] == 0.05 / 4
    t = math.tan(math.pi * (1 - 0.05 / 3 - 0.5))        # Student t quantile with 1 degree of freedom: tan(pi (p - 1/2))
    for k in "bcd":
        assert out[k]["alpha_lower"] == pytest.approx(0.05 / 3) and out[k]["estimate"] == pytest.approx(0.03)
        assert out[k]["lower"] <= 0.03 - t * 0.02 + 1e-9         # the more conservative of t and BCa
        assert out[k]["upper"] >= 0.03 + t * 0.02 - 1e-9
    assert sleep_reserve.gain_bounds({"a": [0.03]}, stats)["a"]["lower"] is None     # one instance: no bound


def test_growth_against_s0_inside_the_wobble_is_called_that():
    assert sleep_reserve.wobble(0.0004) == sleep_reserve.wobble(-0.001) == "inside the run-to-run wobble"
    assert sleep_reserve.wobble(0.0011) is None and sleep_reserve.wobble(None) is None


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
    assert {k: sleep_reserve.FROZEN[k] for k in stored["digests"]} == stored["digests"]
    for key, rel in (("harness_sha256", "src/neuroscifi/acceptance/cognition/sleep_bench.py"),
                     ("bench_script_sha256", "scripts/bench_sleep.py")):
        at = subprocess.run(["git", "show", f"788cc4dd:{rel}"], cwd=ROOT, capture_output=True, check=True).stdout
        assert sleep_reserve.FROZEN[key] == hashlib.sha256(at).hexdigest() == record["digests"][key]


@pytest.mark.parametrize("key", ["harness_sha256", "bench_script_sha256"])
def test_a_one_byte_change_of_a_frozen_file_makes_the_verdict_void_with_its_reason(record, key, tmp_path, monkeypatch):
    changed = tmp_path / sleep_reserve.FROZEN_FILES[key].name
    shutil.copyfile(sleep_reserve.FROZEN_FILES[key], changed)
    data = bytearray(changed.read_bytes())
    data[-1] ^= 1
    changed.write_bytes(bytes(data))
    monkeypatch.setitem(sleep_reserve.FROZEN_FILES, key, changed)
    with pytest.raises(ValueError, match=key):
        sleep_reserve.check_digests(record)                  # the file is not the one the record was made with
    verdict = sleep_reserve.verdict(json.loads(json.dumps(record)), rule, stats)
    assert {w["verdict"] for w in verdict["candidates"].values()} == {"void"} and key in verdict["void"]
    remade = json.loads(json.dumps(record))
    remade["digests"] = sleep_reserve.digests()              # a record made with the changed file: not the pin
    verdict = sleep_reserve.verdict(remade, rule, stats)
    assert {w["verdict"] for w in verdict["candidates"].values()} == {"void"} and "pinned" in verdict["void"]


def test_a_changed_record_digest_is_void_not_a_crash(record):
    changed = json.loads(json.dumps(record))
    changed["digests"]["reserve_sha256"] = "0" * 64
    verdict = sleep_reserve.verdict(changed, rule, stats)
    assert {w["verdict"] for w in verdict["candidates"].values()} == {"void"} and "reserve_sha256" in verdict["void"]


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
