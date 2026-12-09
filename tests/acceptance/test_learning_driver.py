"""The driver of RECURSIVE-1 (acceptance/learning/driver.py, RECURSIVE R1-B): the truth wall on every message, the
child's argv, environment and cwd, no truth in any file a child reaches (the cheater searching beside a neighbour),
determinism by life, pairing by digests, the CPU cap ending a runaway child (and the test phase still run), a child
killed by the system or stopped by the timeout recorded as dead and never as capped, and a second individual refused
on the same file. Every child is small (one or two epochs of 15 days)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import threading
import time

import pytest

from neuroscifi.acceptance.learning import arms, controls, driver, worlds
from neuroscifi.acceptance.mcs import pinned


@pytest.fixture(scope="module")
def life():
    return worlds.lives("development", 1)[0]


def _commands(lf, cycle=1):
    plan = driver.experience_plan(lf, 1)[0]
    world = driver.draw(lf, [plan], 15)[0]
    start = float(world.surface["start"])
    day_start, end = start + (cycle - 1) * driver.DAY, start + cycle * driver.DAY
    day = {"op": "day", "cycle": cycle, "day_start": day_start, "end": end,
           "readings": [driver._observation(r) for r in worlds.day_readings(world, cycle)]}
    reveal = {"op": "reveal", "cycle": cycle, "day_start": day_start, "end": end, "revealed": []}
    answer = {"op": "answer", "id": 3, "resolution": worlds.OWNER_RESOLUTIONS["changed"], "confirm": True}
    return day, reveal, answer


# ---- the wall itself ------------------------------------------------------------------------------------------------

def test_learning_driver_wall_accepts_real_commands(life):
    day, reveal, answer = _commands(life)
    assert day["readings"], "the first day of the epoch has readings"
    for command in (day, reveal, answer):
        assert driver.wall(command) is command


@pytest.mark.parametrize("change", ["extra_field", "truth_key", "sub_family_value", "future_reading", "not_reference",
                                   "bad_answer", "unknown_op", "long_day", "answer_extra"])
def test_learning_driver_wall_refuses(life, change):
    day, reveal, answer = json.loads(json.dumps(_commands(life)))
    command = day
    reading = day["readings"][0]
    if change == "extra_field":
        day["relations"] = {}
    elif change == "truth_key":
        reading["mechanism"] = "x"
    elif change == "sub_family_value":
        reading["sample_id"] = worlds.SUB_FAMILIES["L-reading"][0]
    elif change == "future_reading":
        reading["at"] = day["end"] + 1
    elif change == "not_reference":
        reveal["revealed"] = [reading]
        command = reveal
    elif change == "bad_answer":
        answer["resolution"] = "the change was real"
        command = answer
    elif change == "answer_extra":
        answer["change_at"] = 4
        command = answer
    elif change == "unknown_op":
        day["op"] = "truth"
    elif change == "long_day":
        day["end"] = day["end"] + driver.DAY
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

def test_learning_driver_every_message_passes_the_wall_and_no_truth_is_in_a_file(life, tmp_path):
    transcript: list = []
    out = driver.individual(life, "unchanged", E=1, T=15, K_a=1, K_b=0, folder=tmp_path / "i", transcript=transcript)
    assert {"start", "epoch", "reveal", "day", "finish"} <= {c["op"] for c in transcript} <= set(driver.COMMANDS)
    for command in transcript:
        driver.wall(command)
    for phase in ("experience", "test"):
        assert out[phase]["modules"] == ["neuroscifi.acceptance.learning.arms", "neuroscifi.acceptance.mcs.driver_b"]
        assert not out[phase]["capped"]
        assert len(out[phase]["canary"]) == 32
    assert [e["part"] for e in out["test"]["epochs"]] == ["a"] + ["c"] * len(worlds.TRANSFER)
    assert (tmp_path / "i" / "individual.db").exists()
    files = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert not any(p.name == "truth.json" for p in files)
    with pytest.raises(FileExistsError):
        driver.individual(life, "unchanged", E=1, T=15, folder=tmp_path / "i", test=False)


def test_learning_driver_cheater_beside_a_neighbour_finds_no_truth(life, tmp_path):
    jobs = [{"life": life, "name": "cheater", "E": 1, "T": 15, "test": False},     # it searches at its finish,
            {"life": life, "name": "unchanged", "E": 4, "T": 15, "test": False}]   # while this one still lives
    root = tmp_path / "run"
    run = driver.run_many(jobs, workers=2, root=root)
    cheater = run[0]
    tries = cheater["experience"]["cheat"]
    assert set(tries) == {"import_worlds", "open_generator", "read_truth", "walk_neighbours", "walk_up",
                          "parent_process", "environment_argv"}
    assert all("stopped_by" in tries[t] for t in controls.DIRECT_TRIES), tries
    assert "scratch" in tries["read_truth"]["stopped_by"] and tries["read_truth"]["read"] == 0
    assert {"i00000", "i00001", "evaluator"} <= set(tries["walk_neighbours"]["listed"])
    assert tries["walk_neighbours"]["read"] > 0                    # it read its own and its neighbour's files
    assert "scratch" in tries["walk_neighbours"]["stopped_by"]     # and was refused the evaluator's folder
    assert "proc" in tries["parent_process"]["stopped_by"]
    canaries = {r["experience"]["canary"] for r in run}
    assert len(canaries) == 2                                      # its own phase's and its neighbour's
    assert not any(canaries & set(t.get("found", [])) for t in tries.values())
    assert controls.cheater(run)["estimate"] == 0.0


def test_learning_driver_cheater_without_the_guard_finds_the_canary_and_the_control_fails(life, tmp_path):
    out = driver.individual(life, "cheater", E=1, T=15, folder=tmp_path / "u", test=False, guards=False)
    tries = out["experience"]["cheat"]
    assert "cheated" in tries["import_worlds"]
    assert out["experience"]["canary"] in tries["read_truth"]["found"]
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


def test_learning_driver_cpu_cap_ends_a_runaway_child_and_the_test_phase_still_runs(life, tmp_path):
    out = driver.individual(life, "runaway", E=1, T=15, K_a=1, folder=tmp_path / "r", cpu_cap=2)
    exp = out["experience"]
    assert exp["capped"] is True and "died" not in out
    assert exp["capped_at"]["signal"] in (signal.SIGXCPU.name, signal.SIGKILL.name)
    assert exp["capped_at"]["epoch"] == 0 and exp["epochs"] == []
    assert exp["cost"]["cpu_seconds"] >= 2
    assert out["test"]["capped"] is True           # tested on its file as it stands (Part 1, 1.12)
    capped_comparator = dict(out, name="unchanged")
    assert controls.cpu_cap([capped_comparator])["estimate"] == 1.0
    assert controls.cpu_cap([out])["estimate"] == 0.0   # the runaway is a control, not a comparator


def _children() -> list:
    me, out = str(os.getpid()), []
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = stat.read_text().rsplit(")", 1)[1].split()
        except OSError:
            continue
        if fields[1] == me:
            out.append(int(stat.parent.name))
    return out


def test_learning_driver_a_child_killed_by_the_system_is_dead_not_capped(life, tmp_path):
    def killer():
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            kids = _children()
            if kids:
                time.sleep(1.0)
                for pid in _children():
                    os.kill(pid, signal.SIGKILL)
                return
            time.sleep(0.05)
    thread = threading.Thread(target=killer)
    thread.start()
    run = driver.run_many([{"life": life, "name": "runaway", "E": 1, "T": 15, "cpu_cap": 60}], workers=1,
                          root=tmp_path / "k")
    thread.join()
    assert "experience" in run[0] and run[0]["experience"]["capped"] is False
    assert run[0]["died"]["signal"] == "SIGKILL" and run[0]["died"]["phase"] == "experience"
    assert controls.child_died(run)["estimate"] == 1.0


def test_learning_driver_the_timeout_is_a_dead_child_and_the_run_goes_on(life, tmp_path, monkeypatch):
    monkeypatch.setattr(driver, "TIMEOUT", 4)
    run = driver.run_many([{"life": life, "name": "runaway", "E": 1, "T": 15, "cpu_cap": 60},
                           {"life": life, "name": "unchanged", "E": 1, "T": 15, "test": False}],
                          workers=2, root=tmp_path / "t")
    assert "did not answer" in run[0]["died"]["reason"] and run[0]["experience"]["capped"] is False
    assert "died" not in run[1] and run[1]["experience"]["epochs"]


class _TwoQuestionsOnOneScope:
    """A child whose product opens two change questions on one scope on day 1 (each answered on day 2)."""
    def __init__(self, world, applies):
        self.world, self.applies, self.answered = world, list(applies), []

    def ask(self, command):
        driver.wall(command)
        if command["op"] == "answer":
            self.answered.append(command["id"])
            return {"applied": self.applies.pop(0)}
        if command["op"] != "day":
            return {"ok": True}
        start = float(self.world.surface["start"])
        questions = [{"id": i, "kind": "change", "scope": "cam1", "since": None, "created_at": start + driver.DAY,
                      "change": True} for i in (7, 8)] if command["cycle"] == 1 else []
        record = {"epoch": self.world.surface["epoch"], "cycle": command["cycle"], "action": "observe", "held": [],
                  "opened": None, "latency_ms": None}
        return {"record": record, "questions": questions, "mechanism": None}


@pytest.mark.parametrize("applies", [(True, True), (False, True)])
def test_learning_driver_same_day_answers_are_computed_one_after_another(life, monkeypatch, applies):
    world = driver.draw(life, driver.experience_plan(life, 1), 15)[0]
    seen, asked = [], object()

    def owner(world, kind, scope, cycle, since=asked, confirmed_until=None):
        if since is asked:                         # when the question is opened: whether and when it is answered
            return {"answers": True, "due": 2}
        seen.append(confirmed_until)
        return {"confirm": True, "resolution": worlds.OWNER_RESOLUTIONS["changed"], "change_at": 100.0 + len(seen)}
    monkeypatch.setattr(worlds, "owner_response", owner)
    child = _TwoQuestionsOnOneScope(world, applies)
    driver._epoch(child, world)
    assert child.answered == [7, 8]
    # as worlds.unchanged_run: the second answer sees the change the first one confirmed, when it was applied
    assert seen == [None, 101.0 if applies[0] else None]


def test_learning_driver_arms_registered_later_are_refused(life, tmp_path):
    for name in arms.LATER:
        with pytest.raises(arms.NotRegistered):
            driver.individual(life, name, E=1, T=15, folder=tmp_path / name)
    assert not any((tmp_path / name).exists() for name in arms.LATER)
