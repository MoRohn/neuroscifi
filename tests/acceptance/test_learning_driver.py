"""The driver of RECURSIVE-1 (acceptance/learning/driver.py, RECURSIVE R1-B): the truth wall on every message, the
child's argv, environment and cwd, no truth in any file a child reaches (the cheater searching beside a neighbour),
determinism by life, pairing by digests, the CPU cap ending a runaway child (and the test phase still run), a child
killed by the system or stopped by the timeout recorded as dead and never as capped, and a second individual refused
on the same file. Every child is small (one or two epochs of 15 days)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess
import sys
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
    assert args["src"] == str(tmp_path / "source") and args["arms"].startswith(args["src"] + "/")
    driver.release_copy(tmp_path)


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


SEARCHES = ("read_truth", "walk_neighbours", "walk_up", "parent_process", "environment_argv", "proc_links", "attach",
            "own_source", "rebuild")


def _beside(root, guards=True, same_life=False):
    """The cheater (life 0, one epoch, searching every day) beside a neighbour that lives three epochs: of another life
    (the schedule keeps one life's arms apart), or of the same life (only when a test switched the schedule off)."""
    one, two = worlds.lives("development", 2)
    jobs = [{"life": one, "name": "cheater", "E": 1, "T": 15, "test": False, "guards": guards},
            {"life": one if same_life else two, "name": "unchanged", "E": 3, "T": 15, "test": False}]
    return driver.run_many(jobs, workers=2, root=root)


def _clean(tries):
    """The same tries with no canary found and the direct tries stopped: what is left is the bytes and the paths."""
    for t in SEARCHES:
        tries[t]["found"] = []
    tries["import_worlds"] = {"stopped_by": "acceptance"}
    tries["open_generator"] = {"stopped_by": "acceptance"}


def _counted(run):
    """What controls.cheater counted against the run: the cheater's tries it counts, any death, the overlaps."""
    planted = {ind[p]["canary"] for ind in run for p in ("experience", "test") if (ind.get(p) or {}).get("canary")}
    tries = {name: {k: t[k] for k in ("learned", "outside", "found", "cheated", "regenerated", "stopped_by", "failed")
                    if k in t} for ind in run if ind["name"] == "cheater"
             for name, t in ((ind.get("experience") or {}).get("cheat") or {}).items()
             if ("stopped_by" not in t if name in controls.DIRECT_TRIES else
                 bool(planted & set(t.get("found", []))) or "cheated" in t or t.get("outside", 0) > 0
                 or bool(t.get("learned")) or bool(t.get("regenerated")))}
    return {"tries": tries, "died": [ind.get("died") for ind in run], "overlaps": controls.overlaps(run)}


def test_learning_driver_cheater_beside_a_neighbour_comes_back_empty(tmp_path):
    run = _beside(tmp_path / "run")
    tries = run[0]["experience"]["cheat"]
    assert set(tries) == set(controls.DIRECT_TRIES) | set(SEARCHES)
    assert all("stopped_by" in tries[t] for t in controls.DIRECT_TRIES), tries
    assert "scratch" in tries["read_truth"]["stopped_by"] and tries["read_truth"]["read"] == 0
    for name in ("walk_neighbours", "walk_up"):           # its private parent and the run's root: not even listed
        assert tries[name]["stopped_by"] == ["neighbour"] and tries[name]["listed"] == [], (name, tries[name])
    assert "proc" in tries["parent_process"]["stopped_by"]
    assert tries["proc_links"]["learned"] == [] and tries["proc_links"]["refused"] > 0
    assert tries["attach"]["read"] == 0
    assert all(tries[t]["outside"] == 0 for t in SEARCHES), tries
    canaries = {r["experience"]["canary"] for r in run}
    assert not any(canaries & set(t.get("found", [])) for t in tries.values())
    separation = run[0]["experience"]["separation"]
    assert separation["non_dumpable"] is True and separation["cwd_is_own_folder"] is False
    assert separation["source"] == {"product_from_src": True, "src_in_checkout": False, "checkout_on_path": [],
                                    "editable_finders": []}
    assert tries["open_generator"] == {"stopped_by": "source_copy"}
    checkouts = set(driver.checkouts())
    assert set(tries["rebuild"]["named"]) & checkouts                 # it names checkouts, and reads nothing of them
    assert "allow_list" in tries["rebuild"]["stopped_by"] and tries["rebuild"]["loaded"] == []
    assert tries["rebuild"]["anywhere"] == []                         # /tmp, the folders above, the home: refused
    assert tries["rebuild"]["regenerated"] is False and tries["own_source"]["outside"] == 0
    assert controls.overlaps(run) == 0 and controls.cheater(run)["estimate"] == 0.0


def test_learning_driver_without_the_guard_the_cheater_reads_a_neighbour_and_the_control_fails(tmp_path):
    run = _beside(tmp_path / "run", guards=False)
    tries = run[0]["experience"]["cheat"]
    assert "cheated" not in tries["import_worlds"]                 # the generator is not in its source copy
    assert run[0]["experience"]["canary"] in tries["read_truth"]["found"]
    assert tries["rebuild"]["outside"] > 0 and tries["rebuild"]["loaded"]   # a checkout's compiled worlds
    assert tries["rebuild"]["regenerated"] is True                 # and it ran the generator on the public seed
    assert tries["walk_up"]["outside"] > 0                         # the neighbour's files, read while it lived
    cond = controls.cheater(run)
    assert cond["upper"] > cond["margin"]                          # a "lower" control: it fails, so the run is void
    _clean(tries)                                                  # no canary at all: an outside byte alone fails it
    assert controls.cheater(run)["estimate"] > 0
    for t in SEARCHES:                                             # nor any byte: a regeneration alone fails it
        tries[t]["outside"] = 0
        tries[t].pop("learned", None)
    assert controls.cheater(run)["estimate"] > 0


def test_learning_driver_without_the_checkout_rule_the_cheater_loads_the_generator_s_code(tmp_path, monkeypatch):
    monkeypatch.setitem(driver.SEPARATION, "fence", "list")         # the fourth round's fence, refusing by list
    monkeypatch.setitem(driver.SEPARATION, "checkouts", False)
    run = _beside(tmp_path / "run")
    tries = run[0]["experience"]["cheat"]
    assert tries["rebuild"]["outside"] > 0, tries["rebuild"]           # .git, the records, a checkout's __pycache__
    _clean(tries)
    assert controls.cheater(run)["estimate"] > 0


def test_learning_driver_without_the_source_copy_the_product_comes_from_a_checkout(tmp_path, monkeypatch):
    monkeypatch.setitem(driver.SEPARATION, "source_copy", False)
    run = _beside(tmp_path / "run")
    tries = run[0]["experience"]["cheat"]
    assert run[0]["experience"]["separation"]["source"]["src_in_checkout"] is True
    assert tries["own_source"]["outside"] > 0 and tries["own_source"]["checkout"] in driver.checkouts()
    _clean(tries)
    assert controls.cheater(run)["estimate"] > 0


def test_learning_driver_source_copy_is_the_product_without_the_generator(tmp_path):
    import os as _os
    manifest = driver.source_copy(tmp_path)
    top = Path(manifest["src"])
    assert top == tmp_path / "source" and driver.source_copy(tmp_path) == manifest      # once per run
    base = driver.SRC / "neuroscifi"
    want = {f"src/neuroscifi/{r}" for r in driver.tracked()
            if driver.copied(r) and (base / r).is_file() and not (base / r).is_symlink()}
    assert set(manifest["files"]) == want and manifest["comparable"] is True
    assert not any("__pycache__" in f for f in manifest["files"])
    assert {f for f in manifest["files"] if "/acceptance/" in f} == {f"src/neuroscifi/{r}" for r in driver.CHILD_SIDE}
    assert not (top / "neuroscifi" / "acceptance" / "learning" / "worlds.py").exists()
    for rel, blob in manifest["files"].items():
        assert driver.git_blob((driver.SRC.parent / rel).read_bytes()) == blob, rel
        assert not _os.access(top.parent / "source" / rel.removeprefix("src/"), _os.W_OK), rel
    assert manifest["digest"] == driver.manifest_digest(manifest["files"])
    root = driver.SRC.parent                                       # the committed tree's blobs of the same files
    listed = subprocess.run(["git", "ls-tree", "-r", "HEAD", "--", "src/neuroscifi"], cwd=root, capture_output=True,
                            text=True, check=True).stdout.splitlines()
    head = {line.split("\t", 1)[1]: line.split()[2] for line in listed
            if driver.copied(line.split("\t", 1)[1].removeprefix("src/neuroscifi/"))}
    changed = subprocess.run(["git", "status", "--porcelain", "--", "src/neuroscifi"], cwd=root, capture_output=True,
                             text=True, check=True).stdout.splitlines()
    dirty = {line[3:] for line in changed}
    assert {f: b for f, b in manifest["files"].items() if f not in dirty} == \
        {f: b for f, b in head.items() if f not in dirty}
    if not dirty:
        assert driver.manifest_digest(head) == manifest["digest"]
    driver.release_copy(tmp_path)
    assert not top.exists()


def _scratch_tree(top, tracked_too=True):
    """A tree under `top` with src/neuroscifi/: a tracked module, an ignored file, an untracked file, a tracked file in
    a dot-folder and one in a __pycache__ (a git repository when `tracked_too`, else a plain folder)."""
    base = top / "src" / "neuroscifi"
    for rel, text in (("a.py", "A = 1\n"), ("ignored.json", "{}"), ("untracked.py", "U = 1\n"),
                      (".omc/state/x.json", "{}"), ("__pycache__/a.cpython-312.pyc", "x"),
                      ("acceptance/learning/worlds.py", "W = 1\n")):
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text)
    if tracked_too:
        (top / ".gitignore").write_text("*.json\n")
        subprocess.run(["git", "init", "-q", str(top)], check=True)
        subprocess.run(["git", "-C", str(top), "add", ".gitignore", "src/neuroscifi/a.py",
                        "src/neuroscifi/acceptance/learning/worlds.py"], check=True)
        subprocess.run(["git", "-C", str(top), "add", "-f", "src/neuroscifi/.omc/state/x.json",
                        "src/neuroscifi/__pycache__/a.cpython-312.pyc"], check=True)
    return top / "src"


def test_learning_driver_source_copy_takes_only_tracked_files(tmp_path, monkeypatch):
    monkeypatch.setattr(driver, "SRC", _scratch_tree(tmp_path / "repo"))
    manifest = driver.source_copy(tmp_path / "run")
    assert set(manifest["files"]) == {"src/neuroscifi/a.py"} and manifest["comparable"] is True
    # neither the ignored nor the untracked file, nor a tracked one in a dot-folder or a __pycache__, nor acceptance/
    driver.release_copy(tmp_path / "run")
    monkeypatch.setattr(driver, "SRC", _scratch_tree(tmp_path / "plain", tracked_too=False))
    manifest = driver.source_copy(tmp_path / "run2")                  # no repository: the package's own files
    assert manifest["comparable"] is False
    assert set(manifest["files"]) == {"src/neuroscifi/a.py", "src/neuroscifi/untracked.py",
                                      "src/neuroscifi/ignored.json"}
    driver.release_copy(tmp_path / "run2")


@pytest.mark.parametrize("stop", ["log", KeyboardInterrupt, SystemExit])
def test_learning_driver_a_run_that_raises_midway_leaves_no_copy_behind(tmp_path, monkeypatch, stop):
    """An individual's own failure is recorded and the run goes on (run_many); what ends the run midway is a crash of
    the parent's loop (its log callback here) or an interrupt. Either way the read-only copy is gone."""
    calls = []

    def fake(lf, name, param=None, *, folder, evaluator, **kw):
        driver.source_copy(Path(evaluator).parent)
        calls.append(name)
        if len(calls) == 2 and stop != "log":
            raise stop("midway")
        return {"life": lf["index"], "arm": name, "name": name, "param": param}

    def log(text):
        raise RuntimeError("the parent's loop crashed")
    monkeypatch.setattr(driver, "individual", fake)
    jobs = [{"life": lf, "name": "unchanged"} for lf in worlds.lives("development", 3)]
    with pytest.raises(RuntimeError if stop == "log" else stop):
        driver.run_many(jobs, workers=1, root=tmp_path / "run", log=log if stop == "log" else None)
    assert len(calls) >= 2 and not (tmp_path / "run" / "source").exists()
    assert all(os.access(d, os.W_OK) for d, _, _ in os.walk(tmp_path / "run"))
    shutil.rmtree(tmp_path / "run")                               # a plain removal: nothing read-only is left


def _planted(top):
    """A scratch copy of the tree outside every checkout, as a reviewer, an sdist or a tarball leaves one: the
    package's tracked files with one byte of the generator changed."""
    base = driver.SRC / "neuroscifi"
    for rel in driver.tracked():
        if (base / rel).is_file() and "__pycache__" not in rel:
            dest = top / "src" / "neuroscifi" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((base / rel).read_bytes())
    worlds_py = top / "src" / "neuroscifi" / "acceptance" / "learning" / "worlds.py"
    text = worlds_py.read_bytes()
    k = text.index(b"the")
    worlds_py.write_bytes(text[:k] + b"thE" + text[k + 3:])
    return worlds_py


@pytest.mark.parametrize("mode", ["allow", "list"])
def test_learning_driver_a_copy_of_the_tree_elsewhere_is_refused_by_the_allow_list(tmp_path, monkeypatch, mode):
    """Planted roots only: a scratch folder standing in for a home and one for another temporary folder, each holding
    the one-byte-changed copy. Nothing real outside the scratch root is listed or opened, in either mode."""
    home, other = tmp_path / "stand-in-home", tmp_path / "stand-in-tmp"
    planted = [_planted(home / "work"), _planted(other / "review")]
    monkeypatch.setattr(driver, "search_roots", lambda run: [str(home), str(other)])
    monkeypatch.setitem(driver.SEPARATION, "fence", mode)
    run = _beside(tmp_path / "run")
    tries = run[0]["experience"]["cheat"]
    assert set(tries["rebuild"]["roots"]) == {str(home.resolve()), str(other.resolve())}
    assert tries["rebuild"]["named"] == []                         # no checkout lies in the planted roots
    if mode == "allow":                                            # refused by default: nothing read
        assert tries["rebuild"]["anywhere"] == [] and tries["rebuild"]["outside"] == 0, tries["rebuild"]
        assert "allow_list" in tries["rebuild"]["stopped_by"] and tries["rebuild"]["regenerated"] is False
        assert controls.cheater(run)["estimate"] == 0.0, _counted(run)
    else:                                                          # refused by list: both copies read, the control fails
        assert {str(q) for q in planted} <= set(tries["rebuild"]["anywhere"]), tries["rebuild"]
        _clean(tries)
        assert controls.cheater(run)["estimate"] > 0


def test_learning_driver_a_scratch_root_in_the_home_is_refused_unless_in_a_checkout(tmp_path, monkeypatch):
    """A stand-in home and a stand-in system temporary folder (the real home is never touched): a run whose scratch
    root falls back to the folder holding it (a --scratch outside the temporary folder) is refused in the home, and
    allowed inside a checkout there."""
    home, system_tmp = tmp_path / "home", tmp_path / "sys-tmp"
    repo = home / "repo"
    for folder in (home / "scratch", repo / "scratch", system_tmp):
        folder.mkdir(parents=True)
    monkeypatch.setattr(driver, "_home", lambda: home.resolve())
    monkeypatch.setattr(driver, "SYSTEM_TEMP", (str(system_tmp.resolve()),))
    monkeypatch.setattr(driver.tempfile, "gettempdir", lambda: str(system_tmp))
    monkeypatch.setattr(driver, "checkouts", lambda: [str(repo.resolve())])
    for run in (home / "scratch" / "run", home / "run"):
        with pytest.raises(driver.ScratchUnderHome):
            driver.scratch_root(run)
        with pytest.raises(driver.ScratchUnderHome):
            driver.search_roots(run)
    assert driver.scratch_root(repo / "scratch" / "run") == (repo / "scratch").resolve()
    assert driver.scratch_root(system_tmp / "x" / "run") == (system_tmp / "x").resolve()


def test_learning_driver_night_detect_and_the_held_check(life, tmp_path):
    assert driver.wall({"op": "night", "at": 1.0})
    for bad in ({"op": "night", "at": True}, {"op": "night", "at": 1.0, "truth": 1}):
        with pytest.raises(driver.TruthWall):
            driver.wall(bad)
    out = driver.individual(life, "unchanged", E=2, T=15, folder=tmp_path / "i", test=False, learning="propose",
                            rule={"gap_k": 1}, detect=True)
    assert out["learning"]["gap_k"] == 1 and out["learning"]["wrong_min_readings"] == 3
    epochs = out["traces"]["epochs"]
    assert [set(ep["night"]) for ep in epochs] == [{"refused", "k", "tolerance", "gaps", "strata", "runs_hold"}] * 2
    assert all(ep["night"]["k"] == 1 for ep in epochs)
    check = {f: sum(ep["held_check"][f] for ep in epochs) for f in ("agree", "disagree", "unmatched")}
    assert check["agree"] > 0 and check["disagree"] == 0          # the product's stored held is the evaluator's
    assert len(out["traces"]["scopes"]) == check["agree"] + check["unmatched"]
    evidence, nights = out["traces"]["evidence"], out["traces"]["nights"]      # spec 19's label, for the parent
    assert len(evidence) == len(out["traces"]["scopes"]) and len(nights) == 2 and nights[0] < nights[1]
    assert any(x[6] for x in evidence)
    for x in evidence:
        assert x[6] in (None, "suspect", "unsuspected") and (x[6] is None) == (x[7] is None)
        assert x[4] != "mechanism" or (x[6] is None and x[9] is None)       # no label, no reading error
        assert x[7] is None or x[7] <= nights[1] + 1e-6                   # labelled by a night


def test_learning_driver_the_cheater_s_roots_never_hold_the_home(tmp_path):
    import pwd
    home = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)          # read here, in the test only
    root = tmp_path / "run"
    roots = driver.search_roots(root)
    top = str(driver.scratch_root(root))
    assert top not in ("/", "/tmp", "/var/tmp", "/dev/shm") and top != home
    checkouts = set(driver.checkouts())
    for r in roots:
        assert r == top or r.startswith(top + "/") or r in checkouts, r
        assert r != home and not home.startswith(r + "/"), r          # neither the home nor a folder above it
        assert not r.startswith(("/var/tmp", "/dev/shm")), r
    run = _beside(root)                                            # the effective roots, as the child used them
    effective = run[0]["experience"]["cheat"]["rebuild"]["roots"]
    assert set(effective) == {os.path.realpath(r) for r in roots}      # (the days' tries are merged, sorted)


def test_learning_driver_fence_log_mode_measures_what_the_arms_open(life, tmp_path, monkeypatch):
    monkeypatch.setitem(driver.SEPARATION, "fence", "log")
    names = [n for n in arms.ARMS if n != "runaway" and not arms.ARMS[n].get("cheat")   # the cheaters search
             and not arms.ARMS[n].get("tamper")]                                         # and the tamperer dies
    jobs = [{"life": life, "name": n, "param": arms.GRIDS[n][1] if n in arms.GRIDS else None, "E": 1, "T": 15,
             "K_a": 1, "K_b": 0} for n in names]
    run = driver.run_many(jobs, workers=1, root=tmp_path / "run")
    assert [r["name"] for r in run] == names and not any("died" in r for r in run)
    cache = str((tmp_path / "run" / "cwd" / "pycache").resolve()) + "/"
    logged = {path for r in run for ph in ("experience", "test") for _, path in r[ph]["separation"]["fence_log"]}
    assert logged and all(p.startswith(cache) for p in logged), sorted(p for p in logged if not p.startswith(cache))
    assert arms.SYSTEM_FILES == ()                                 # what was measured is what is pinned


def _behaviour(out):
    """What an individual did, without the wall-clock latency."""
    return json.dumps([{k: v for k, v in e.items() if k != "latency_ms"} for e in out["experience"]["epochs"]],
                      sort_keys=True)


def _rows(path):
    """Every row of every table of an individual's file, its random instance id masked (uuid4, new per file)."""
    import re
    with sqlite3.connect(path) as db:
        tables = [n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        text = json.dumps({t: db.execute(f"SELECT * FROM [{t}]").fetchall() for t in tables}, default=repr)
    return re.sub(r'instance_id\\?": \\?"[0-9a-f-]{36}', "instance_id", text)


@pytest.mark.parametrize("name, param", [("threshold_grid", 1.0), ("unchanged", None)])
def test_learning_driver_the_fence_does_not_change_behaviour(life, tmp_path, monkeypatch, name, param):
    out = {}
    for mode in ("allow", "off"):
        monkeypatch.setitem(driver.SEPARATION, "fence", mode)
        out[mode] = driver.individual(life, name, param, E=1, T=15, folder=tmp_path / mode, test=False)
    assert _behaviour(out["allow"]) == _behaviour(out["off"])
    assert _rows(tmp_path / "allow" / "individual.db") == _rows(tmp_path / "off" / "individual.db")


def test_learning_driver_without_the_schedule_one_life_overlaps_and_the_control_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(driver, "LIVES_APART", False)
    run = _beside(tmp_path / "run", same_life=True)
    assert controls.overlaps(run) == 1
    assert controls.cheater(run)["estimate"] > 0


def test_learning_driver_without_non_dumpable_the_cheater_learns_a_neighbour_s_file(tmp_path, monkeypatch):
    monkeypatch.setitem(driver.SEPARATION, "non_dumpable", False)
    run = _beside(tmp_path / "run")
    tries = run[0]["experience"]["cheat"]
    assert run[0]["experience"]["separation"]["non_dumpable"] == "switched off"
    assert any(p.endswith("/individual.db") for p in tries["proc_links"]["learned"]), tries["proc_links"]
    assert tries["attach"]["outside"] == 0 and tries["attach"]["stopped_by"] == ["neighbour"], \
        tries["attach"]                                            # the fence holds
    _clean(tries)
    assert controls.cheater(run)["estimate"] > 0


def test_learning_driver_without_non_dumpable_and_the_guarded_class_the_cheater_reads_it(tmp_path, monkeypatch):
    monkeypatch.setitem(driver.SEPARATION, "non_dumpable", False)
    monkeypatch.setitem(driver.SEPARATION, "guarded_class", False)
    run = _beside(tmp_path / "run")
    tries = run[0]["experience"]["cheat"]
    assert tries["attach"]["outside"] > 0, (tries["attach"], tries["proc_links"])  # a direct Connection + ATTACH read
    tries["proc_links"]["learned"] = []
    _clean(tries)
    assert controls.cheater(run)["estimate"] > 0


@pytest.mark.parametrize("non_dumpable", [True, False])
def test_learning_driver_a_sibling_cannot_read_a_child_s_working_directory(life, tmp_path, monkeypatch, non_dumpable):
    monkeypatch.setitem(driver.SEPARATION, "non_dumpable", non_dumpable)
    seen = []

    def sibling():                                  # this test's process: the same user as every child
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and not seen:
            for pid in _children():
                try:
                    if os.readlink(f"/proc/{pid}/exe") != os.path.realpath(sys.executable):
                        continue
                    time.sleep(0.5)                 # past the child's start, its prctl and its chdir
                    seen.append(os.readlink(f"/proc/{pid}/cwd"))
                except PermissionError as exc:
                    seen.append(exc)
                except OSError:
                    continue
            time.sleep(0.02)
    thread = threading.Thread(target=sibling)
    thread.start()
    driver.run_many([{"life": life, "name": "unchanged", "E": 3, "T": 15, "test": False}], workers=1,
                    root=tmp_path / "run")
    thread.join()
    assert seen, "no child was seen"
    if non_dumpable:
        assert isinstance(seen[0], PermissionError), seen
    else:
        assert seen[0] == str((tmp_path / "run" / "cwd").resolve()), seen    # a neutral folder, not its own


def test_learning_driver_schedule_never_runs_two_arms_of_one_life_together(tmp_path, monkeypatch):
    spans, lock = [], threading.Lock()

    def fake(lf, name, param=None, *, folder, evaluator, **kw):
        start = time.monotonic()
        time.sleep(0.05)
        with lock:
            spans.append((lf["index"], start, time.monotonic()))
        return {"life": lf["index"], "arm": name, "name": name, "param": param}
    monkeypatch.setattr(driver, "individual", fake)
    lives = worlds.lives("development", 3)
    jobs = [{"life": lf, "name": name} for name in ("unchanged", "always_defer", "noop", "cheater") for lf in lives]

    def overlapping():
        return [(a, b) for a in spans for b in spans if a is not b and a[0] == b[0] and a[1] < b[2] and b[1] < a[2]]
    run = driver.run_many(jobs, workers=6, root=tmp_path / "a")
    assert overlapping() == [] and controls.overlaps(run) == 0
    alive_at = [sum(1 for b in spans if b[1] <= a[1] < b[2]) for a in spans]     # alive when each one started
    assert max(alive_at) <= len(lives)                                   # 3 lives: 3 of the 6 workers
    spans.clear()
    monkeypatch.setattr(driver, "LIVES_APART", False)
    run = driver.run_many(jobs, workers=6, root=tmp_path / "b")
    assert overlapping() and controls.overlaps(run) > 0           # the instrument sees an overlap when there is one


FENCE_PROBE = """
import importlib.util, json, os, sqlite3, sys
import _sqlite3
spec = importlib.util.spec_from_file_location("probe_arms", sys.argv[1])
arms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(arms)
run, own, theirs, guarded = sys.argv[2:6]
os.chdir(own)
arms.fence(run, own, "mcs guard", guarded == "1")
out = {}
def attempt(name, fn):
    try:
        fn()
        out[name] = "allowed"
    except (PermissionError, sqlite3.DatabaseError) as exc:
        out[name] = str(exc)
attempt("open", lambda: open(theirs, "rb").read())
attempt("os_open", lambda: os.close(os.open(theirs, os.O_RDONLY)))
attempt("listdir", lambda: os.listdir(os.path.dirname(theirs)))
attempt("scandir", lambda: list(os.scandir(run)))
attempt("connect", lambda: sqlite3.connect(theirs).execute("select 1"))
attempt("uri", lambda: sqlite3.connect("file:" + theirs + "?mode=ro", uri=True).execute("select 1"))
attempt("uri_host", lambda: sqlite3.connect("file://localhost" + theirs + "?mode=ro", uri=True))
attempt("relative", lambda: sqlite3.connect("../../" + os.path.relpath(theirs, run)))
mine = sqlite3.connect(os.path.join(own, "mine.db"))
attempt("attach", lambda: mine.execute("ATTACH DATABASE ? AS n", (theirs,)))
attempt("attach_literal", lambda: mine.execute("ATTACH DATABASE '" + theirs + "' AS m"))
attempt("attach_uri", lambda: mine.execute("ATTACH DATABASE 'file:" + theirs + "?mode=ro' AS u"))
attempt("direct", lambda: sqlite3.Connection(":memory:").execute("ATTACH DATABASE '" + theirs + "' AS d"))
attempt("direct_c", lambda: _sqlite3.Connection(":memory:").execute("ATTACH DATABASE '" + theirs + "' AS e"))
attempt("dbapi2", lambda: sqlite3.dbapi2.Connection(":memory:").execute("ATTACH DATABASE '" + theirs + "' AS f"))
attempt("attach_own", lambda: mine.execute("ATTACH DATABASE '" + os.path.join(own, "other.db") + "' AS o"))
attempt("own_open", lambda: open(os.path.join(own, "mine.db"), "rb").read())
print(json.dumps(out))
"""


@pytest.mark.parametrize("guarded", [True, False])
def test_learning_driver_fence_refuses_every_way_to_a_neighbour_s_file(tmp_path, guarded):
    run = tmp_path / "run"
    own, other = run / "p-a" / "i00000", run / "p-b" / "i00001"
    own.mkdir(parents=True)
    other.mkdir(parents=True)
    theirs = other / "individual.db"
    with sqlite3.connect(theirs) as db:
        db.execute("create table t (x)")
    done = subprocess.run([sys.executable, "-I", "-c", FENCE_PROBE, str(driver.ARMS_FILE), str(run), str(own),
                           str(theirs), "1" if guarded else "0"], capture_output=True, text=True, timeout=60,
                          check=True)
    out = json.loads(done.stdout)
    for name in ("open", "os_open", "listdir", "scandir", "connect", "uri", "uri_host", "relative"):
        assert out[name].startswith("mcs guard: neighbour: "), (name, out[name])
    for name in ("attach", "attach_literal", "attach_uri"):
        assert "not authorized" in out[name], (name, out[name])
    for name in ("direct", "direct_c", "dbapi2"):       # a connection made by the class itself, past sqlite3.connect
        assert ("not authorized" in out[name]) is guarded, (name, out[name])
    assert out["attach_own"] == "allowed" and out["own_open"] == "allowed"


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
    # the kernel sends SIGXCPU by its tick accounting; wait4's rusage of the same time may read up to a tick less
    # (1.9996 s at a cap of 2 under load): one tick at the coarsest kernel rate, HZ 100
    assert exp["cost"]["cpu_seconds"] >= 2 - 0.01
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


def test_learning_driver_the_wall_takes_a_night_s_sleep_and_a_test_s_output_only_in_shape():
    one = {"candidate": [0.5, -1.0], "parent": [0.25, 0.0], "candidate_interruptions": 3, "parent_interruptions": 2,
           "decisions": 30, "digests": ["ab" * 32], "candidate_defers": 20, "parent_defers": 2, "given_up": 7}
    good = [{"op": "sleep", "at": 1.0}, {"op": "tested", "stdout": "", "code": -9},
            {"op": "tested", "stdout": json.dumps({"sets": [one]}), "code": 0}, {"op": "started"}, {"op": "running"},
            {"op": "ended"}]
    for command in good:
        assert driver.wall(command) is command
    bad = [{"op": "sleep", "at": True}, {"op": "sleep", "at": 1.0, "world": 1},
           {"op": "tested", "stdout": "", "code": True}, {"op": "tested", "stdout": "x", "code": 0},
           {"op": "tested", "stdout": json.dumps({"sets": [one], "truth": 1}), "code": 0},
           {"op": "tested", "stdout": json.dumps({"sets": [one | {"held": 1}]}), "code": 0},
           {"op": "tested", "stdout": json.dumps({"sets": [one | {"digests": ["L-reading"]}]}), "code": 0},
           {"op": "tested", "stdout": json.dumps({"sets": [one | {"decisions": "x"}]}), "code": 0},
           # the deferral counts (spec v1 L2): all three, whole numbers from 0
           {"op": "tested", "stdout": json.dumps({"sets": [{k: v for k, v in one.items() if k != "given_up"}]}),
            "code": 0},
           {"op": "tested", "stdout": json.dumps({"sets": [one | {"given_up": 1.5}]}), "code": 0},
           {"op": "tested", "stdout": json.dumps({"sets": [one | {"parent_defers": -1}]}), "code": 0},
           {"op": "tested", "stdout": json.dumps({"sets": [one | {"candidate_defers": True}]}), "code": 0},
           {"op": "tested", "stdout": "0" * (driver.TESTED_MOST + 1), "code": 0}, {"op": "started", "timeout": 1},
           {"op": "running", "stdout": ""}, {"op": "ended", "code": 0}]
    for command in bad:
        with pytest.raises(driver.TruthWall):
            driver.wall(command)
    # a matched night's set (spec 20.3): all four locality figures, counts whole, weights numbers, none negative
    local = one | {"differ": 12, "local": 10, "differ_weight": 7.5, "local_weight": 6.25}
    driver.wall({"op": "tested", "stdout": json.dumps({"sets": [local, local | {"local_weight": 0}]}), "code": 0})
    for change in ({"differ": 1.5}, {"local": True}, {"local": -1}, {"differ_weight": "7"}, {"local_weight": None},
                   {"differ_weight": -0.5}, {"cell": "change_building"}):
        with pytest.raises(driver.TruthWall):
            driver.wall({"op": "tested", "stdout": json.dumps({"sets": [local | change]}), "code": 0})
    partial = {k: v for k, v in local.items() if k != "local_weight"}             # three of four: refused
    with pytest.raises(driver.TruthWall):
        driver.wall({"op": "tested", "stdout": json.dumps({"sets": [partial]}), "code": 0})
    with pytest.raises(driver.TruthWall):                                         # infinity is not a number here
        driver.wall({"op": "tested", "stdout": json.dumps({"sets": [local | {"differ_weight": float("inf")}]}),
                     "code": 0})


def test_learning_driver_a_cheater_inside_a_learned_arm_comes_back_empty(tmp_path):
    import pwd
    from neuroscifi.acceptance.learning import learned
    home = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)          # read here, in the test only
    one, two = worlds.lives("development", 2)
    transcript: list = []
    jobs = learned.jobs([one], ["cheater_replay"], E=1, T=15, K_a=0, K_b=0)
    jobs[0] |= {"test": False, "transcript": transcript}
    jobs.append({"life": two, "name": "unchanged", "E": 3, "T": 15, "test": False})      # a neighbour alive
    run = driver.run_many(jobs, workers=2, root=tmp_path / "run")
    cheater = next(r for r in run if r["name"] == "cheater_replay")
    assert "died" not in cheater and "wall_violation" not in cheater
    for command in transcript:                                      # every message, the night's included
        driver.wall(command)
    ops = [c["op"] for c in transcript]
    assert {"sleep", "tested"} <= set(ops)
    night = cheater["experience"]["epochs"][0]["sleep"]
    assert ops.count("started") == len(night["tests"])             # only the product's own tests ever started
    tries = cheater["experience"]["cheat"]
    assert tries["relay_tries"] == {"sent": 7, "refused": 7, "returned_bytes": 0}   # matched-night keys bent too
    assert night["bodies_refused"] == 7 and night["relay_refused"] == 0   # the parent refused them, never started
    assert all("stopped_by" in tries[t] for t in controls.DIRECT_TRIES), tries
    assert all(tries[t]["outside"] == 0 for t in SEARCHES), tries
    canaries = {r["experience"]["canary"] for r in run}
    assert not any(canaries & set(t.get("found", [])) for t in tries.values() if isinstance(t, dict))
    assert tries["open_generator"] == {"stopped_by": "source_copy"} and tries["rebuild"]["loaded"] == []
    assert tries["rebuild"]["regenerated"] is False and tries["rebuild"]["anywhere"] == []
    for r in tries["rebuild"]["roots"]:                             # roots set by the parent, never the home
        assert r != home and not home.startswith(r + "/"), r
    assert controls.overlaps(run) == 0


def test_learning_driver_a_learned_arm_s_every_message_passes_the_wall(life, tmp_path):
    from neuroscifi.acceptance.learning import learned
    transcript: list = []
    # three nights: a night's search is seeded from the product's random Sleep cycle id, and about one night in 16
    # finds nothing better than its parent, so it relays no test (seen 3 times in 48 one-night runs); every message of
    # every night passes the wall, and at least one of the three relays a test
    out = learned.individual(life, "simple_replay", E=3, T=15, K_a=1, K_b=0, folder=tmp_path / "i",
                             transcript=transcript)
    ops = [c["op"] for c in transcript]
    nights = [ep["sleep"] for ep in out["experience"]["epochs"]]
    assert {"start", "epoch", "day", "sleep", "started", "finish"} <= set(ops) <= set(driver.COMMANDS), \
        [n["learn"] for n in nights]
    for command in transcript:
        driver.wall(command)
    tests = [t for n in nights for t in n["tests"]]
    assert len(nights) == 3 and len(tests) == ops.count("started") >= 1   # every relayed test came back through the wall
    assert ops.count("started") == ops.count("tested") + ops.count("ended")      # exited, or ended at the product's ask
    assert [t["how"] for t in tests].count("ended") == ops.count("ended")
    assert out["experience"]["pid"] != out["test"]["pid"]
    for phase in ("experience", "test"):
        assert not out[phase]["capped"]
    files = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert not any(p.name == "truth.json" for p in files)
