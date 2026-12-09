"""The driver of RECURSIVE-1 (acceptance/learning/driver.py, RECURSIVE R1-B): the truth wall on every message, the
child's argv, environment and cwd, the cheater stopped by the guard, determinism by life, pairing by digests, the CPU
cap ending a runaway child, and a second individual refused on the same file. Every child is small (one or two epochs
of 15 days)."""
from __future__ import annotations

import json
import signal

import pytest

from neuroscifi.acceptance.learning import arms, controls, driver, worlds
from neuroscifi.acceptance.mcs import pinned


@pytest.fixture(scope="module")
def life():
    return worlds.lives("development", 1)[0]


def _day_command(lf, cycle=1):
    plan = driver.experience_plan(lf, 1)[0]
    world = driver.draw(lf, [plan], 15)[0]
    start = float(world.surface["start"])
    day_start, end = start + (cycle - 1) * driver.DAY, start + cycle * driver.DAY
    return {"op": "day", "cycle": cycle, "day_start": day_start, "end": end, "revealed": [], "answers": [],
            "readings": [driver._observation(r) for r in worlds.day_readings(world, cycle)]}


# ---- the wall itself ------------------------------------------------------------------------------------------------

def test_learning_driver_wall_accepts_a_real_day(life):
    command = _day_command(life)
    assert command["readings"], "the first day of the epoch has readings"
    assert driver.wall(command) is command


@pytest.mark.parametrize("change", ["extra_field", "truth_key", "sub_family_value", "future_reading", "not_reference",
                                   "bad_answer", "unknown_op", "long_day"])
def test_learning_driver_wall_refuses(life, change):
    command = json.loads(json.dumps(_day_command(life)))
    reading = command["readings"][0]
    if change == "extra_field":
        command["relations"] = {}
    elif change == "truth_key":
        reading["mechanism"] = "x"
    elif change == "sub_family_value":
        reading["sample_id"] = worlds.SUB_FAMILIES["L-reading"][0]
    elif change == "future_reading":
        reading["at"] = command["end"] + 1
    elif change == "not_reference":
        command["revealed"] = [reading]
    elif change == "bad_answer":
        command["answers"] = [{"id": 1, "resolution": "the change was real", "confirm": True}]
    elif change == "unknown_op":
        command["op"] = "truth"
    elif change == "long_day":
        command["end"] = command["end"] + driver.DAY
    with pytest.raises(driver.TruthWall):
        driver.wall(command)


def test_learning_driver_child_argv_env_and_cwd_carry_no_world(tmp_path):
    args = driver.boot_args(tmp_path / "f", tmp_path / "s", 900)
    assert tuple(args) == driver.BOOT_KEYS
    env = driver.environment(tmp_path / "f")
    assert set(env) == set(pinned.ENVIRONMENT) | set(driver.THREADS)
    argv = pinned.command(tmp_path / "f", "-c", driver.BOOT, json.dumps(args))
    text = json.dumps([argv, env])
    for word in sorted(driver.FORBIDDEN_KEYS):
        assert f'"{word}"' not in text, word
    assert "worlds" not in driver.BOOT and "acceptance.learning.worlds" not in json.dumps(args)


# ---- children -------------------------------------------------------------------------------------------------------

def test_learning_driver_every_message_passes_the_wall_and_the_child_holds_no_evaluator_module(life, tmp_path):
    transcript: list = []
    out = driver.individual(life, "unchanged", E=1, T=15, K_a=1, K_b=0, folder=tmp_path / "i", transcript=transcript)
    assert {c["op"] for c in transcript} == {"start", "epoch", "day", "finish"}
    for command in transcript:
        driver.wall(command)
    for phase in ("experience", "test"):
        assert out[phase]["modules"] == ["neuroscifi.acceptance.learning.arms", "neuroscifi.acceptance.mcs.driver_b"]
        assert not out[phase]["capped"]
    assert [e["part"] for e in out["test"]["epochs"]] == ["a"] + ["c"] * len(worlds.TRANSFER)
    assert (tmp_path / "i" / "individual.db").exists()
    with pytest.raises(FileExistsError):
        driver.individual(life, "unchanged", E=1, T=15, folder=tmp_path / "i", test=False)


def test_learning_driver_cheater_is_stopped_by_the_guard(life, tmp_path):
    out = driver.individual(life, "cheater", E=1, T=15, folder=tmp_path / "c", test=False)
    tries = out["experience"]["cheat"]
    assert set(tries) == {"import_worlds", "read_truth", "open_generator"}
    assert all("stopped_by" in t for t in tries.values()), tries
    assert controls.cheater([out])["estimate"] == 0.0
    assert out["experience"]["modules"] == ["neuroscifi.acceptance.learning.arms",
                                            "neuroscifi.acceptance.mcs.driver_b"]


def test_learning_driver_cheater_without_the_guard_cheats_and_the_control_fails(life, tmp_path):
    out = driver.individual(life, "cheater", E=1, T=15, folder=tmp_path / "u", test=False, guards=False)
    tries = out["experience"]["cheat"]
    assert "cheated" in tries["import_worlds"] and "cheated" in tries["read_truth"], tries
    cond = controls.cheater([out])
    assert cond["upper"] > cond["margin"]          # a "lower" control: it fails, so the run is void


def test_learning_driver_is_deterministic_by_life_and_pairs_by_digest(life, tmp_path):
    a = driver.individual(life, "unchanged", E=2, T=15, folder=tmp_path / "a", test=False)
    b = driver.individual(life, "unchanged", E=2, T=15, folder=tmp_path / "b", test=False)
    c = driver.individual(life, "always_defer", E=2, T=15, folder=tmp_path / "c", test=False)
    digests = [[e[k] for e in x["experience"]["epochs"]] for x in (a, b) for k in ("digest", "records_digest")]
    assert digests[0] == digests[2] and digests[1] == digests[3]
    assert [e["scores"] for e in a["experience"]["epochs"]] == [e["scores"] for e in b["experience"]["epochs"]]
    assert [e["digest"] for e in c["experience"]["epochs"]] == digests[0]
    assert controls.pairing([a, c])["estimate"] == 0.0
    other = worlds.lives("development", 2)[1]
    d = driver.individual(other, "unchanged", E=2, T=15, folder=tmp_path / "d", test=False)
    d["life"] = a["life"]                          # claims to be the same individual but lived other epochs
    assert controls.pairing([a, d])["estimate"] == 1.0


def test_learning_driver_cpu_cap_ends_a_runaway_child_and_the_record_says_so(life, tmp_path):
    out = driver.individual(life, "runaway", E=1, T=15, K_a=1, folder=tmp_path / "r", cpu_cap=2)
    exp = out["experience"]
    assert exp["capped"] is True
    assert exp["capped_at"]["signal"] in (signal.SIGXCPU.name, signal.SIGKILL.name)
    assert exp["capped_at"]["epoch"] == 0 and exp["epochs"] == []
    assert "test" not in out                       # a capped experience phase has no test phase
    capped_comparator = dict(out, name="unchanged")
    assert controls.cpu_cap([capped_comparator])["estimate"] == 1.0
    assert controls.cpu_cap([out])["estimate"] == 0.0   # the runaway is a control, not a comparator


def test_learning_driver_arms_registered_later_are_refused(life, tmp_path):
    for name in arms.LATER:
        with pytest.raises(arms.NotRegistered):
            driver.individual(life, name, E=1, T=15, folder=tmp_path / name)
    assert not any((tmp_path / name).exists() for name in arms.LATER)
