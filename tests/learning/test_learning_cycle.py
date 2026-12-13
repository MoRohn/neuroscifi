"""learning/cycle.py, the night step's state machine (RECURSIVE R3-A3, spec 10, 15.10, 15.12, 16.4): its plan, the
nested-to-flat signature adapter (no owner's text), one row per sub-step written once, a crash between sub-steps
resuming at the cursor to the same candidate, the night's budget (a carried search a lower budget cannot finish,
truthfully reported; seconds checked before a stage), a sub-step that fails writing nothing, and the startup sweep of
`learning-scratch-*` (a live test's folder kept, a killed sub-step's removed, and a forget reaching what is left).
Sub-steps are called directly on a cycle the owner opened (`sleep now`); the Sleep side is
tests/sleep/test_learning_sleep_step.py."""
import functools
import json
import os
import re
from pathlib import Path
import signal
import subprocess
import sys
import time

import pytest

from learning_gapkit import CAMERA, DAY, OTHER, T0, Kit
from neuroscifi.instance import governance, store
from neuroscifi.learning import candidate, config, practice, record
from neuroscifi.learning import cycle as learning
from neuroscifi.sleep import cycle

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sleep"))
import sleep_testkit as sk  # noqa: E402

SRC = Path(__file__).resolve().parents[2] / "src"
SMALL = {"n_train": 4, "n_test": 8, "horizon": 8}
NIGHT = T0 + DAY + 60
ROOTS = ("garage-of-ana-cam", "porch-of-ana-cam", "attic-of-ana-cam")       # the owner's names: never in a signature


@pytest.fixture(autouse=True)
def unmatched(monkeypatch):
    """The state machine is tested on practice as the night drew it before spec 20 (RECURSIVE R4-B): no `match_min`
    and no matching step (these planted individuals hold a handful of traces). The matching itself, its gates and
    their rows are tests/learning/test_learning_matched.py's."""
    monkeypatch.setattr(learning, "_match_min", lambda db: 0)
    monkeypatch.setattr(learning, "_match", lambda *a: (None, None))
    monkeypatch.setattr(learning, "_lacking", lambda db: [])


def history(kit, roots=(CAMERA, OTHER, "cam-c")):
    """Readings wrong a third of the time, three acts settled wrong on three cameras (a poor_decision gap),
    references that rarely arrive, changes confirmed elsewhere."""
    for name, count in zip(roots, (39, 6, 6)):
        for i in range(count):
            kit.read("camera", name, 0 if i % 3 == 2 else 1)
    for i, name in enumerate(roots):
        kit.wrong(T0 + 100 + i, scope="camera:" + name, confident_errors=0.5)
    for i in range(10):
        kit.request(T0 + 2000 + i, outcome="informative" if i == 0 else "unanswered")
    for i in range(5):
        kit.change(f"camera:cam-z{i}", kit.horizon(), T0 + 3000 + i)


@pytest.fixture
def night(tmp_path, monkeypatch):
    """A planted individual, sleep on, the gate open, a small search with a fixed seed; returns (kit, opener) where
    opener(at) opens a cycle by the owner's `sleep now` and returns its id."""
    kit = Kit(tmp_path)
    history(kit)
    sk.sleep_on(kit.db, at=T0 + 5000)
    sk.open_gate(monkeypatch)
    monkeypatch.setattr(learning, "_seed", lambda cycle_id: 11)
    monkeypatch.setattr(candidate, "search", functools.partial(candidate.search, **SMALL))

    def opener(at=NIGHT):
        opened = cycle.start_now(kit.db, at, by="owner:test")
        assert opened["action"] == "opened", opened
        return opened["cycle"]
    yield kit, opener
    kit.db.close()


def run(db, cycle_id, at=NIGHT, upto=learning.N, budget=None):
    return [learning.step(db, cycle_id, n, budget, now=at + n) for n in range(1, upto + 1)]


def rows(db, cycle_id):
    return [(n, json.loads(r)["ran"], json.loads(r)["stage"], c) for n, r, c in db.execute(
        "SELECT substep, result, cursor FROM learning_experiments WHERE cycle_id=? ORDER BY substep", (cycle_id,))]


def cancel(db, at):
    assert cycle.request(db, at, "cancel", by="owner:test")["state"] == "cancelled"


# ---- the plan and the signature ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("mode", ["off", "observe", "propose"])
def test_learning_cycle_is_planned_only_at_propose(tmp_path, mode):
    kit = Kit(tmp_path, mode=mode)
    assert learning.active(kit.db) is (mode == "propose")
    assert learning.plan(kit.db) == ([f"learn.{n}" for n in range(1, learning.N + 1)] if mode == "propose" else [])
    assert learning.N == 1 + 1 + learning.SEARCH_SLICES + 1 and learning.LEARN_SLICE == 300
    kit.db.close()


def test_learning_cycle_signature_is_flat_from_the_records_and_holds_no_owner_text(tmp_path):
    from neuroscifi.learning import diagnose, estimate

    kit = Kit(tmp_path)
    history(kit, ROOTS)
    gap = diagnose.open_or_update(kit.db, T0 + 4000)[0]["gap"]
    flat = learning.signature(kit.db, gap)
    nested = estimate.signature(kit.db, "d.camera")
    # spec 20.2 (RECURSIVE R4-B): the per-root figures stand for the single noise figure; the weights table is the
    # matching step's, added at the night; R4-B second: the world's figures, the reference roots' lacking here
    world = estimate.world(kit.db)
    assert set(flat) == set(practice.SIGNATURE_KEYS) - {"noise", "weights", "reference_flip"}
    assert world["reference_flip"] is None
    assert flat["noises"] == world["noises"] == [pytest.approx(13 / 39, abs=1e-6)]
    assert all(flat[k] == world[k] for k in ("rates", "warmup_days", "reference_rate", "change_share"))
    assert nested["noise"]["n"] >= learning.SIGNATURE_MIN["noise"]
    assert flat["change_rate"] == nested["change_rate"]["value"]
    assert flat["reference_reliability"] == nested["reference_reliability"]["arrived_share"] == 0.1
    assert (flat["stratum"], flat["cost_vector"]) == ("d.camera", "V1") and len(flat["states"]) == 3
    assert practice.signature(flat)["noises"] == tuple(flat["noises"])          # the generator takes it as it is
    text = json.dumps(flat | {"patterns": sorted(flat["patterns"])})
    owner = [kit.instance, "desk", *ROOTS, *(r.split("-")[0] for r in ROOTS), "ana", "lg_"]
    assert not [w for w in owner if w in text]
    # strings: a stratum, the cost vector's name and digests; the rest numbers
    assert flat["stratum"] in record.STRATA and flat["cost_vector"] in config.COST_VECTORS
    assert all(len(p) == 64 and set(p) <= set("0123456789abcdef") for p in flat["patterns"])
    assert all(isinstance(v, float) for state in flat["states"] for v in state)
    kit.db.close()


def test_learning_cycle_signature_leaves_out_a_figure_resting_on_too_little(tmp_path):
    from neuroscifi.learning import diagnose

    kit = Kit(tmp_path)
    for i, name in enumerate((CAMERA, OTHER, "cam-c")):
        kit.readings(3, root=name)
        kit.wrong(T0 + 100 + i, scope="camera:" + name, confident_errors=0.5)
    gap = diagnose.open_or_update(kit.db, T0 + 4000)[0]["gap"]
    flat = learning.signature(kit.db, gap)
    assert not {"noise", "noises", "change_rate", "reference_reliability"} & set(flat)   # the default ranges
    assert flat["stratum"] == "d.camera"
    kit.db.close()


# ---- one row per sub-step, written once; a crash resumes at the cursor ----------------------------------------------------

def test_learning_cycle_runs_stage_by_stage_and_each_sub_step_writes_once(night):
    kit, opener = night
    db, cid = kit.db, opener()
    results = run(db, cid)
    stages = rows(db, cid)
    assert [s[1] for s in stages][:2] == ["detect", "sets"] and stages[-1][1:3] == ("test", "done")
    assert all(s[1:3] == ("slice", "slice") for s in stages[2:-2]) and stages[-2][2] == "test"
    assert [s[3] for s in stages][2:] == sorted(s[3] for s in stages[2:])     # the cursor: evaluations done
    assert results[len(stages):] == [{"n": 0}] * (learning.N - len(stages))
    assert all(r["n"] <= learning.LEARN_SLICE for r in results[2:len(stages) - 1])
    used = learning.spent(db, cid)
    assert used["decisions"] == sum(r["n"] for r in results) and used["updates"] == 0 and used["bytes"] > 0
    before = kit.rows()
    assert run(db, cid, at=NIGHT + 600) == [learning.probe(db, cid, n) or {"n": 0} for n in range(1, learning.N + 1)]
    assert kit.rows() == before                                                # the same sub-steps change nothing
    for (text,) in db.execute("SELECT result FROM learning_experiments WHERE cycle_id=?", (cid,)):
        assert "lg_" not in text and "lc_" not in text and "le_" not in text   # a cursor holds no id


def test_learning_cycle_a_sliced_night_records_the_deferral_of_its_training_variants(night):
    """Spec v1 L2: the deferral the search reports (reported only) crosses the night's cursor between slices: the
    search's result and the candidate's training record carry the "defer" of the best found against rules-v1 on the
    training variants the cursor names, lived again here; the test's figures carry their own."""
    kit, opener = night
    db, cid = kit.db, opener()
    run(db, cid)
    stages = rows(db, cid)
    assert sum(s[1] == "slice" for s in stages) >= 2                          # the search ran in slices
    cursor = json.loads(db.execute("SELECT result FROM learning_experiments WHERE cycle_id=? AND "
                                   "json_extract(result, '$.stage') = 'test'", (cid,)).fetchone()[0])
    (result,) = [json.loads(r) for (r,) in db.execute(
        "SELECT result FROM learning_experiments WHERE kind='search' AND cycle_id IS NULL AND state='done'")]
    training, tested = (json.loads(v) for v in db.execute(
        "SELECT training, test FROM learning_candidates WHERE state IN ('eligible','rejected')").fetchone())
    part = {k: cursor[k] for k in practice.GENERATOR_KEYS if k in cursor}
    envs = [practice.environment(part, s, horizon=cursor.get("horizon")) for s in cursor["train"]["seed"]]
    best = [practice.run(env, tuple(cursor["parameters"])) for env in envs]
    parent = [practice.run(env, None) for env in envs]
    expected = candidate._reported(candidate._deferral(best, candidate._right_days(parent, envs)),
                                   candidate._deferral(parent))
    assert result["defer"] == training["defer"] == expected
    assert set(tested["defer"]) == {"share", "baseline", "act"}


def test_learning_cycle_a_crash_between_sub_steps_resumes_at_the_cursor_to_the_same_candidate(tmp_path, monkeypatch,
                                                                                             night):
    kit, opener = night
    whole = opener()
    run(kit.db, whole)
    expected = kit.db.execute("SELECT payload, rule_word FROM learning_candidates").fetchall()
    twin = Kit(tmp_path, name="twin.sqlite")
    history(twin)
    sk.sleep_on(twin.db, at=T0 + 5000)
    cid = cycle.start_now(twin.db, NIGHT, by="owner:test")["cycle"]
    run(twin.db, cid, upto=3)
    twin.db.close()                                       # the process dies between learn.3 and learn.4
    again = store.open_existing(tmp_path / "twin.sqlite")
    try:
        run(again, cid)
        assert again.execute("SELECT payload, rule_word FROM learning_candidates").fetchall() == expected
        assert [r[1] for r in rows(again, cid)] == [r[1] for r in rows(kit.db, whole)]
    finally:
        again.close()


def test_learning_cycle_a_sub_step_that_fails_writes_nothing_and_runs_again(night, monkeypatch):
    kit, opener = night
    db, cid = kit.db, opener()
    run(db, cid, upto=2)
    before = kit.rows()
    real = candidate.search

    def failing(*args, **kwargs):
        real(*args, **kwargs)
        raise OSError("the machine went away mid-slice")
    monkeypatch.setattr(candidate, "search", failing)
    with pytest.raises(OSError):
        learning.step(db, cid, 3, now=NIGHT + 3)
    assert kit.rows() == before and not db.in_transaction
    monkeypatch.setattr(candidate, "search", real)
    assert learning.step(db, cid, 3, now=NIGHT + 3)["n"] > 0 and rows(db, cid)[-1][1] == "slice"


# ---- the night's budget --------------------------------------------------------------------------------------------------

def test_learning_cycle_a_budget_that_cannot_finish_the_search_leaves_a_resumable_cursor(night):
    """Night 1 is cancelled after its first slice. Night 2's budget holds the test's reserve and one evaluation more:
    one evaluation runs, the next sub-step stops `cycle_budget_spent` with nothing written, and its report says what
    was spent of what. Night 3, at the usual budget, resumes the same search and tests it."""
    kit, opener = night
    db = kit.db
    first = opener()
    run(db, first, upto=3)
    cursor = json.loads(db.execute("SELECT result FROM learning_experiments WHERE cycle_id=? AND substep=3",
                                   (first,)).fetchone()[0])
    cancel(db, NIGHT + 10)
    cost = SMALL["n_train"] * SMALL["horizon"]          # one evaluation: each training variant lived once
    low =dict(config.LearningConfig().night) | {"decisions": cursor["reserve"] + cost + cost // 2}
    second = opener(NIGHT + DAY)
    out = run(db, second, at=NIGHT + DAY, upto=4, budget=low)
    assert out[1] == {"n": cost} and out[2:] == [{"skipped": "cycle_budget_spent"}] * 2
    assert [r[1:3] for r in rows(db, second)] == [("detect", "slice"), ("slice", "slice")]
    section = learning.summary(db, second)
    assert section["spent"]["decisions"] == cost
    assert section["lines"][2].startswith(f"Budget spent tonight: {cost} of {low['decisions']} simulated decisions, "
                                          "0 of ")
    cancel(db, NIGHT + DAY + 10)
    third = opener(NIGHT + 2 * DAY)
    run(db, third, at=NIGHT + 2 * DAY)
    assert rows(db, third)[0][1:3] == ("detect", "slice") and rows(db, third)[-1][1:3] == ("test", "done")
    assert db.execute("SELECT count(*) FROM learning_experiments WHERE kind='search' AND cycle_id IS NULL"
                      ).fetchone()[0] == 1                       # one search, carried over three nights
    assert db.execute("SELECT rule_word FROM learning_candidates").fetchone()[0] in ("eligible", "rejected")


def test_learning_cycle_seconds_are_checked_before_a_stage(night):
    kit, opener = night
    db, cid = kit.db, opener()
    tight = dict(config.LearningConfig().night) | {"cpu_seconds": 1}
    out = run(db, cid, upto=3, budget=tight)
    assert out[0] == {"n": 0} and out[1:] == [{"skipped": "cycle_budget_spent"}] * 2
    assert [r[1:3] for r in rows(db, cid)] == [("detect", "sets")]               # the cursor waits for a night
    assert learning.step(db, cid, 4, now=NIGHT + 4)["n"] > 0                     # with seconds, the sets are drawn


def test_learning_cycle_a_stop_between_two_experiment_variants_ends_the_sets_stage_and_it_runs_again(night,
                                                                                                    monkeypatch):
    """Spec v1 L3 (the explanations' side; the pool lives' is tests/sleep/test_learning_sleep_step.py's): stop()
    true after the first variant an experiment lives ends the sets stage before the next variant, with nothing
    written but its row (`stopped` interrupted, the stage still `sets`, charged what was lived); the next sub-step
    draws the sets as a stage never stopped does (a stop() never true is the control: the same rows as no stop)."""
    kit, opener = night
    db, cid = kit.db, opener()
    lived, real_run = [], practice.run

    def counted(env, params, **kwargs):
        out = real_run(env, params, **kwargs)
        lived.append(out["counters"]["decisions"])
        return out
    monkeypatch.setattr(practice, "run", counted)
    from neuroscifi.learning import hypotheses

    replayed, real_replay = [], hypotheses.run_replay       # a replay experiment before it: its decisions count too
    monkeypatch.setattr(hypotheses, "run_replay", lambda *a: replayed.append(real_replay(*a)) or replayed[-1])
    asked = []
    assert learning.step(db, cid, 1, now=NIGHT + 1) == {"n": 0}
    before = kit.rows()
    out = learning.step(db, cid, 2, now=NIGHT + 2, stop=lambda: asked.append(len(lived)) or len(lived) >= 1)
    assert len(lived) == 1 and asked[-1] == 1                    # asked after the first variant; none lived after
    assert out == {"n": lived[0] + sum(r["decisions"] for r in replayed)}
    result = json.loads(db.execute("SELECT result FROM learning_experiments WHERE cycle_id=? AND substep=2",
                                   (cid,)).fetchone()[0])
    assert result == {"ran": "sets", "stage": "sets", "stopped": "interrupted"}
    after = kit.rows()
    assert {k: v for k, v in after.items() if k != "learning_experiments"} == \
        {k: v for k, v in before.items() if k != "learning_experiments"}
    assert len(after["learning_experiments"]) == len(before["learning_experiments"]) + 1
    lived.clear()
    assert learning.step(db, cid, 3, now=NIGHT + 3, stop=lambda: False)["n"] > 0     # the control
    assert [r[1:3] for r in rows(db, cid)] == [("detect", "sets"), ("sets", "sets"), ("sets", "slice")]
    assert db.execute("SELECT count(*) FROM learning_experiments WHERE kind='search' AND cycle_id IS NULL"
                      ).fetchone()[0] == 1


def test_learning_cycle_at_observe_or_off_the_step_does_nothing(night):
    kit, opener = night
    db, cid = kit.db, opener()
    config.save(db, config.LearningConfig(mode="observe"), NIGHT, by="owner:cli")
    before = kit.rows()
    assert run(db, cid, upto=2) == [{"skipped": "gate_closed"}] * 2 and kit.rows() == before


# ---- scratch: the startup sweep and a killed sub-step ---------------------------------------------------------------------

def test_learning_cycle_sweep_removes_what_a_crash_left_and_never_a_live_test(tmp_path, monkeypatch):
    scratch = tmp_path / "tmp"
    scratch.mkdir()
    monkeypatch.setattr(learning.tempfile, "tempdir", str(scratch))
    dead, young, live, other = (scratch / f"learning-scratch-{w}" for w in ("dead", "young", "live", "x"))
    for path in (dead, young, live):
        path.mkdir()
        (path / "left").write_text("x")
    (scratch / "unrelated").mkdir()
    other.symlink_to(scratch / "unrelated")
    keeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], cwd=live)
    try:
        now = time.time() + learning.GRACE + 1
        os.utime(young, (now - 5, now - 5))
        assert learning.sweep(now) == 1
        assert sorted(p.name for p in scratch.iterdir()) == ["learning-scratch-live", "learning-scratch-x",
                                                              "learning-scratch-young", "unrelated"]
    finally:
        keeper.kill()
        keeper.wait()
    assert learning.sweep(now) == 1                     # nothing works in it now
    assert sorted(p.name for p in scratch.iterdir()) == ["learning-scratch-x", "learning-scratch-young", "unrelated"]
    assert learning.sweep(now + learning.GRACE) == 1    # past its grace, the young one goes too
    assert sorted(p.name for p in scratch.iterdir()) == ["learning-scratch-x", "unrelated"]


KILLED = r'''
import sys
from neuroscifi.instance import store
from neuroscifi.learning import cycle
db = store.open_existing(sys.argv[1])
cycle.step(db, sys.argv[2], int(sys.argv[3]), now=float(sys.argv[4]))
'''


def _up_to_test(tmp_path, monkeypatch):
    """A planted individual whose night has run up to its test (its search done, a candidate proposed): (kit, cycle
    id, the test's sub-step)."""
    kit = Kit(tmp_path)
    history(kit)
    sk.sleep_on(kit.db, at=T0 + 5000)
    sk.open_gate(monkeypatch)
    monkeypatch.setattr(learning, "_seed", lambda cycle_id: 11)
    monkeypatch.setattr(candidate, "search", functools.partial(candidate.search, n_train=4, horizon=8))
    db = kit.db
    cid = cycle.start_now(db, NIGHT, by="owner:test")["cycle"]
    n = 0
    while n < 1 or rows(db, cid)[-1][2] != "test":
        n += 1
        assert n < learning.N
        learning.step(db, cid, n, now=NIGHT + n)
    return kit, cid, n + 1


def _in(folder) -> list:
    """The processes of this host working in `folder` or under it."""
    real, out = os.path.realpath(folder), []
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit():
            try:
                cwd = os.readlink(entry / "cwd")
            except OSError:
                continue
            if cwd == real or cwd.startswith(real + os.sep):
                out.append(int(entry.name))
    return out


def _killed(tmp_path, kit, cid, n, *, alone):
    """Run sub-step learn.n in its own process and kill it while the fresh-process test works in its scratch folder:
    its whole process group, or (`alone`) the sub-step's process only. Returns the scratch folder."""
    scratch = tmp_path / "tmp"
    scratch.mkdir()
    (tmp_path / "killed.py").write_text(KILLED)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "NSF_"))}
    env |= {"PYTHONPATH": str(SRC), "TMPDIR": str(scratch), "HOME": str(tmp_path)}
    sub = subprocess.Popen([sys.executable, str(tmp_path / "killed.py"), str(tmp_path / "individual.sqlite"), cid,
                            str(n), str(NIGHT + n)],
                           env=env, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 60
        while not (list(scratch.glob("learning-scratch-*")) and _in(scratch)) and time.monotonic() < deadline:
            time.sleep(0.02)
        time.sleep(0.5)                                   # the fresh process is at work in the folder
        assert sub.poll() is None, "the sub-step ended before it could be killed"
        assert _in(scratch), "no fresh process works in the scratch folder"
    finally:
        if alone:
            os.kill(sub.pid, signal.SIGKILL)
        else:
            os.killpg(sub.pid, signal.SIGKILL)
        sub.wait()
    return scratch


def test_learning_cycle_a_sub_step_killed_mid_test_is_not_tested_again_and_the_sweep_clears_its_folder(
        tmp_path, monkeypatch):
    """The crash point "during the child": the test sub-step runs in its own process and is killed (its process
    group: the fresh process too) while the fresh-process test works. The folder is left; the startup sweep removes
    it. The sub-step run again does not test the candidate a second time on the same test variants: the test
    experiment is stopped and charged its reserve, the candidate judged `abstained`, the gap back to a fresh search.
    A forget of the epoch then reaches every learning row that rests on it."""
    kit, cid, n = _up_to_test(tmp_path, monkeypatch)
    db = kit.db
    reserve = json.loads(db.execute("SELECT result FROM learning_experiments WHERE cycle_id=? AND substep=?",
                                    (cid, n - 1)).fetchone()[0])["reserve"]
    scratch = _killed(tmp_path, kit, cid, n, alone=False)
    assert len(list(scratch.glob("learning-scratch-*"))) == 1                  # what the crash left
    assert db.execute("SELECT state FROM learning_experiments WHERE kind='test'").fetchall() == [("running",)]
    monkeypatch.setattr(learning.tempfile, "tempdir", str(scratch))
    monkeypatch.setattr(candidate.tempfile, "tempdir", str(scratch))
    assert learning.sweep(time.time() + learning.GRACE + 1) == 1
    assert list(scratch.iterdir()) == []
    started = []
    monkeypatch.setattr(candidate.subprocess, "Popen", lambda *a, **k: started.append(1))
    assert learning.step(db, cid, n, now=NIGHT + n + 100) == {"n": reserve}      # charged, not tested again
    assert started == [] and list(scratch.iterdir()) == []
    assert db.execute("SELECT state, json_extract(cost, '$.decisions') FROM learning_experiments WHERE kind='test'"
                      ).fetchall() == [("stopped", reserve)]
    assert db.execute("SELECT rule_word, state FROM learning_candidates").fetchall() == [("abstained", "rejected")]
    assert json.loads(db.execute("SELECT result FROM learning_experiments WHERE cycle_id=? AND substep=?",
                                 (cid, n)).fetchone()[0])["stopped"] == "test_lost"
    assert db.execute("SELECT status, next_word FROM learning_gaps").fetchone() == ("investigating", "search")
    governance.forget_epoch(db, "desk", NIGHT + DAY)
    assert {s for (s,) in db.execute("SELECT status FROM learning_gaps")} == {"invalidated"}
    assert {s for (s,) in db.execute("SELECT state FROM learning_candidates")} == {"invalidated"}
    assert db.execute("SELECT count(*) FROM learning_traces").fetchone()[0] == 0
    kit.db.close()


def test_learning_cycle_a_parent_killed_alone_leaves_no_child_and_no_folder_after_the_sweep(tmp_path, monkeypatch):
    """Only the sub-step's process is killed, not its group: the fresh process dies with its parent (the
    parent-death signal) and leaves no process behind; the sweep then removes its folder."""
    kit, cid, n = _up_to_test(tmp_path, monkeypatch)
    scratch = _killed(tmp_path, kit, cid, n, alone=True)
    deadline = time.monotonic() + 10
    while _in(scratch) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert _in(scratch) == []                                                   # no orphan
    monkeypatch.setattr(learning.tempfile, "tempdir", str(scratch))
    assert learning.sweep(time.time() + learning.GRACE + 1) == 1 and list(scratch.iterdir()) == []
    kit.db.close()


class Crash(BaseException):
    """The process dying at this point: nothing after it runs, nothing catches it."""


def test_learning_cycle_a_crash_before_the_child_tests_the_candidate_once_on_resume(tmp_path, monkeypatch):
    """The crash point "before the child": the test experiment is `planned` and no child ran. The resume stops it
    (nothing spent) and runs the test: one child in all, the candidate judged once."""
    kit, cid, n = _up_to_test(tmp_path, monkeypatch)
    db = kit.db
    real, started = candidate.subprocess.Popen, []

    def crash(*args, **kwargs):
        raise Crash()
    monkeypatch.setattr(candidate.subprocess, "Popen", crash)
    with pytest.raises(Crash):
        learning.step(db, cid, n, now=NIGHT + n)
    assert db.execute("SELECT state FROM learning_experiments WHERE kind='test'").fetchall() == [("planned",)]
    assert not db.in_transaction and learning.probe(db, cid, n) is None

    def counted(*args, **kwargs):
        started.append(1)
        return real(*args, **kwargs)
    monkeypatch.setattr(candidate.subprocess, "Popen", counted)
    assert learning.step(db, cid, n, now=NIGHT + n + 1)["n"] > 0
    assert started == [1]
    assert sorted(db.execute("SELECT state, json_extract(cost, '$.decisions') > 0 FROM learning_experiments WHERE "
                             "kind='test'").fetchall()) == [("done", 1), ("stopped", 0)]
    assert db.execute("SELECT count(*) FROM learning_candidates WHERE rule_word IS NOT NULL").fetchone()[0] == 1
    kit.db.close()


def test_learning_cycle_a_crash_after_the_child_before_its_write_is_charged_and_not_tested_again(tmp_path,
                                                                                                monkeypatch):
    """The crash point "after the child, before the write": the writes after the child are one transaction, so
    nothing of them stays (the experiment `running`, the candidate not judged, no row). The resume does not test the
    candidate again on the same variants: charged the reserve, judged `abstained`. A finished experiment the code
    before these fixes left unjudged is judged from its result, with no child either."""
    kit, cid, n = _up_to_test(tmp_path, monkeypatch)
    db = kit.db
    real_judge, real_popen, started = record.judge, candidate.subprocess.Popen, []

    def counted(*args, **kwargs):
        started.append(1)
        return real_popen(*args, **kwargs)

    def crash(*args, **kwargs):
        raise Crash()
    monkeypatch.setattr(candidate.subprocess, "Popen", counted)
    monkeypatch.setattr(record, "judge", crash)
    with pytest.raises(Crash):
        learning.step(db, cid, n, now=NIGHT + n)
    assert started == [1] and not db.in_transaction
    assert db.execute("SELECT state, cost FROM learning_experiments WHERE kind='test'").fetchall() == [("running", None)]
    assert db.execute("SELECT rule_word FROM learning_candidates").fetchall() == [(None,)]
    assert learning.probe(db, cid, n) is None
    # the earlier code's crash between finishing the experiment and judging: judged from the result
    eid = db.execute("SELECT id FROM learning_experiments WHERE kind='test'").fetchone()[0]
    record.finish_experiment(db, eid, cost={"decisions": 40, "updates": 0}, now=NIGHT + n,
                             result={"n": 8, "gain": 0.2, "gain_low": 0.1}, result_word="as_predicted")
    monkeypatch.setattr(record, "judge", real_judge)
    assert learning.step(db, cid, n, now=NIGHT + n + 1) == {"n": 40} and started == [1]
    assert db.execute("SELECT rule_word FROM learning_candidates").fetchall() == [("eligible",)]
    assert db.execute("SELECT status FROM learning_gaps").fetchone() == ("eligible",)
    kit.db.close()


def test_learning_cycle_an_interrupted_test_leaves_its_candidate_unjudged_until_the_bound(night, monkeypatch):
    """stop() true while the fresh process runs: its group is killed at the next poll and nothing was seen, so the
    candidate stays `proposed` and the gap `candidate`, the test experiment is `stopped` with the word `interrupted`,
    charged at most its reserve (the elapsed share, an estimate), the row keeps the cursor at `test`, and no process
    is left in its folder. The timeout handed to the test is the least of the harness's cap, half of Sleep's lease
    and the night's seconds left. After INTERRUPTED_MOST interrupted tests the candidate is judged `abstained`
    (observation `interrupted`) with no further child."""
    from neuroscifi.sleep.cycle import LEASE_SECONDS

    kit, opener = night
    db, cid = kit.db, opener()
    n = 0
    while n < 1 or rows(db, cid)[-1][2] != "test":
        n += 1
        learning.step(db, cid, n, now=NIGHT + n)
    reserve = json.loads(db.execute("SELECT result FROM learning_experiments WHERE cycle_id=? AND substep=?",
                                    (cid, n)).fetchone()[0])["reserve"]
    real, seen = candidate.trial, {}

    def trial(*args, **kwargs):
        seen["timeout"] = kwargs["timeout"]
        return real(*args, **kwargs)
    monkeypatch.setattr(candidate, "trial", trial)
    folders = []
    real_test = candidate.test

    def test(*args, **kwargs):
        folders.append(Path(candidate.tempfile.gettempdir()))
        return real_test(*args, **kwargs)
    monkeypatch.setattr(candidate, "test", test)
    for k in range(1, learning.INTERRUPTED_MOST + 1):
        asked = []
        began = time.monotonic()
        used = learning.spent(db, cid)
        budget = dict(config.LearningConfig().night) | {"wall_seconds": used["wall_seconds"] + 50}   # 50 s left
        out = learning.step(db, cid, n + k, budget, now=NIGHT + n + k, stop=lambda: asked.append(1) or True)
        assert asked and time.monotonic() - began < 30
        assert seen["timeout"] == pytest.approx(50) and 50 < min(candidate.TEST_TIMEOUT, LEASE_SECONDS / 2)
        assert db.execute("SELECT state, rule_word FROM learning_candidates").fetchall() == [("proposed", None)]
        assert db.execute("SELECT status FROM learning_gaps").fetchone() == ("candidate",)
        assert db.execute("SELECT state, result FROM learning_experiments WHERE kind='test'").fetchall() == \
            [("stopped", '{"stopped":"interrupted"}')] * k
        assert 0 <= out["n"] <= reserve
        assert rows(db, cid)[-1][1:3] == ("test", "test")
        assert not [p for p in folders[0].glob("learning-scratch-*") if _in(p)]
    variants = {d for (d,) in db.execute("SELECT json_extract(design, '$.variants') FROM learning_experiments "
                                         "WHERE kind='test'")}
    assert len(variants) == 1                                   # each time the same test variants
    started = len(folders)
    assert learning.step(db, cid, n + learning.INTERRUPTED_MOST + 1, now=NIGHT + 50) == {"n": 0}
    assert len(folders) == started
    assert db.execute("SELECT state, rule_word, json_extract(reconsider, '$.observation') FROM learning_candidates"
                      ).fetchall() == [("rejected", "abstained", "interrupted")]
    assert db.execute("SELECT status, next_word FROM learning_gaps").fetchone() == ("investigating", "search")


def test_learning_cycle_a_launcher_is_handed_the_nights_seconds_and_its_interrupted_test_waits(night, monkeypatch):
    """Through candidate.LAUNCHER (RECURSIVE R3-A4) the test is handed the cycle's own timeout (the night's seconds
    left, here 50) and, stopped, ends by the launcher's end() with no os.killpg: the candidate `proposed`, the row at
    `test` with the word `interrupted`, as with the product's own child."""
    kit, opener = night
    db, cid = kit.db, opener()
    n = 0
    while n < 1 or rows(db, cid)[-1][2] != "test":
        n += 1
        learning.step(db, cid, n, now=NIGHT + n)
    handed, ended, killed = [], [], []

    class Elsewhere:
        returncode = None

        def communicate(self, input=None, timeout=None):
            time.sleep(timeout or 0)
            raise subprocess.TimeoutExpired("elsewhere", timeout)

        def end(self):
            ended.append(1)
            self.returncode = -9

    def launcher(argv, *, env, cwd, stdin, timeout):
        handed.append(timeout)
        return Elsewhere()
    monkeypatch.setattr(candidate, "LAUNCHER", launcher)
    monkeypatch.setattr(os, "killpg", lambda *a: killed.append(a))
    used = learning.spent(db, cid)
    budget = dict(config.LearningConfig().night) | {"wall_seconds": used["wall_seconds"] + 50}
    out = learning.step(db, cid, n + 1, budget, now=NIGHT + n + 1, stop=lambda: True)
    assert handed == [pytest.approx(50)] and ended == [1] and killed == [] and out["n"] >= 0
    assert db.execute("SELECT state, rule_word FROM learning_candidates").fetchall() == [("proposed", None)]
    assert db.execute("SELECT state, result FROM learning_experiments WHERE kind='test'").fetchall() == \
        [("stopped", '{"stopped":"interrupted"}')]
    assert rows(db, cid)[-1][1:3] == ("test", "test")


def test_learning_cycle_practice_generic_searches_with_no_signature_and_own_is_unchanged(night, tmp_path):
    """The setting practice (RECURSIVE R3-A4) on twins of one individual: at `generic` the night's search is begun in
    the generator's generic mode (design generic, no signature key, unseeded), the gap, the lineage, the test and
    the keep rule the same; at `own` (the default, and set explicitly) its design is the one the night wrote before
    the setting existed: the search begun with the gap's signature."""
    import dataclasses

    kit, opener = night
    db, cid = kit.db, opener()
    run(db, cid, upto=1)
    gap = db.execute("SELECT id FROM learning_gaps WHERE status='investigating'").fetchone()[0]
    keys = practice.GENERATOR_KEYS          # what shapes a variant (the world figures since RECURSIVE R4-B)

    def designs(conn):
        return [json.loads(d) for (d,) in conn.execute("SELECT design FROM learning_experiments WHERE kind='search' "
                                                       "AND cycle_id IS NULL ORDER BY created_at, id")]

    def twin(name, practice_word):
        other = Kit(tmp_path, name=name)
        history(other)
        sk.sleep_on(other.db, at=T0 + 5000)
        if practice_word is not None:
            cfg = config.load(other.db).config
            config.save(other.db, dataclasses.replace(cfg, practice=practice_word), T0 + 5001, by="owner:test")
        other_cid = cycle.start_now(other.db, NIGHT, by="owner:test")["cycle"]
        return other, other_cid

    used = learning.spent(db, cid)
    direct = candidate.search(db, gap, dict(config.load(db).config.night)["decisions"] - used["decisions"], 11,
                              signature=learning.signature(db, gap), now=NIGHT + 2, slice_budget=0)
    before = designs(db)[0]
    for name, word in (("own.sqlite", "own"), ("plain.sqlite", None)):
        other, other_cid = twin(name, word)
        run(other.db, other_cid, upto=2)
        assert designs(other.db) == [before]          # as the search begun with the gap's signature
        other.db.close()
    assert direct["state"]["generic"] is False and set(keys) & set(before)
    generic, generic_cid = twin("generic.sqlite", "generic")
    run(generic.db, generic_cid)
    (design,) = designs(generic.db)
    assert design["generic"] is True and design["seeded"] is False and design["states"] == 0
    assert not set(keys) & set(design)
    assert {k: v for k, v in design.items() if k not in ("generic", "variants", "seeded", "states") + keys} == \
        {k: v for k, v in before.items() if k not in ("generic", "variants", "seeded", "states") + keys}
    tested = generic.db.execute("SELECT design FROM learning_experiments WHERE kind='test'").fetchall()
    assert [json.loads(d)["generic"] for (d,) in tested] == [True] * len(tested)
    for (gap_id, parent) in generic.db.execute("SELECT gap_id, parent_id FROM learning_candidates"):
        assert gap_id is not None and parent is None
    assert generic.db.execute("SELECT count(*) FROM learning_gaps").fetchone()[0] == 1
    generic.db.close()


def test_learning_cycle_a_slice_whose_parent_changed_under_it_proposes_nothing(night, monkeypatch):
    """The candidate in force changes while a slice computes (the owner adopted or rolled back): the slice's write,
    re-checking under the write lock, stops the search (`stopped` parent_changed) and proposes nothing."""
    kit, opener = night
    db, cid = kit.db, opener()
    run(db, cid, upto=2)
    real_search, real_parent, changed = candidate.search, candidate._parent, {}

    def search(*args, **kwargs):
        out = real_search(*args, **kwargs)
        changed["now"] = True
        return out

    def parent(conn):
        return ("lc_" + "0" * 32, list(candidate.DEFER_EVERYTHING)) if changed else real_parent(conn)
    monkeypatch.setattr(candidate, "search", search)
    monkeypatch.setattr(candidate, "_parent", parent)
    assert learning.step(db, cid, 3, now=NIGHT + 3) == {"n": 0}
    result = json.loads(db.execute("SELECT result FROM learning_experiments WHERE cycle_id=? AND substep=3",
                                   (cid,)).fetchone()[0])
    assert (result["ran"], result["stage"], result["stopped"]) == ("slice", "done", "parent_changed")
    assert db.execute("SELECT state, result FROM learning_experiments WHERE kind='search' AND cycle_id IS NULL"
                      ).fetchall() == [("stopped", '{"stopped":"parent_changed"}')]
    assert db.execute("SELECT count(*) FROM learning_candidates").fetchone()[0] == 0


def test_learning_cycle_a_gap_closed_at_its_test_withdraws_its_proposed_candidate(night, monkeypatch):
    """The search limit closes a gap whose candidate waits for its test: in the same transaction the candidate is
    withdrawn (judged `abstained`, observation search_limit); nothing is left `proposed`."""
    kit, opener = night
    db = kit.db
    monkeypatch.setattr(learning, "SEARCH_LIMIT", 1)
    first = opener()
    n = 0
    while n < 1 or rows(db, first)[-1][2] != "test":
        n += 1
        learning.step(db, first, n, now=NIGHT + n)
    cancel(db, NIGHT + 30)
    assert db.execute("SELECT state FROM learning_candidates").fetchall() == [("proposed",)]
    second = opener(NIGHT + DAY)
    assert learning.step(db, second, 1, now=NIGHT + DAY + 1) == {"n": 0}
    assert rows(db, second)[0][1:3] == ("detect", "done")
    assert db.execute("SELECT status FROM learning_gaps").fetchone() == ("closed",)
    assert db.execute("SELECT state, rule_word, json_extract(reconsider, '$.observation') FROM learning_candidates"
                      ).fetchall() == [("rejected", "abstained", "search_limit")]


# ---- a forget mid-night, lock time, the caps' reads, the night's budget, the search limit ------------------------------

@pytest.mark.parametrize("stage", ["sets", "slice", "test"])
def test_learning_cycle_a_forget_between_sub_steps_stops_the_stage_cleanly(night, stage):
    """The epoch is forgotten between two sub-steps (its gap invalidated, its candidate too): the next sub-step,
    whichever stage it works on, ends normally, its row `stopped` gap_moved, every experiment of the gap stopped,
    and the later sub-steps do nothing."""
    kit, opener = night
    db, cid = kit.db, opener()
    n = 0
    while n < 1 or rows(db, cid)[-1][2] != stage:
        n += 1
        assert n < learning.N
        learning.step(db, cid, n, now=NIGHT + n)
    governance.forget_epoch(db, "desk", NIGHT + n)
    assert {s for (s,) in db.execute("SELECT status FROM learning_gaps")} == {"invalidated"}
    assert learning.step(db, cid, n + 1, now=NIGHT + n + 1) == {"n": 0}
    result = json.loads(db.execute("SELECT result FROM learning_experiments WHERE cycle_id=? AND substep=?",
                                   (cid, n + 1)).fetchone()[0])
    assert (result["ran"], result["stage"], result["stopped"]) == (stage, "done", "gap_moved")
    assert db.execute("SELECT count(*) FROM learning_experiments WHERE state IN ('planned','running')"
                      ).fetchone()[0] == 0
    assert [learning.step(db, cid, k, now=NIGHT + k) for k in range(n + 2, learning.N + 1)] == \
        [{"n": 0}] * (learning.N - n - 1)


def test_learning_cycle_sets_and_slices_compute_without_the_write_lock(night, monkeypatch):
    """While the sets are drawn and while a slice evaluates, another connection writes and commits at once (no busy
    wait): no stage holds the write lock, or a snapshot that would refuse its own writes after, while it computes."""
    kit, opener = night
    db, cid = kit.db, opener()
    other = store.open_existing(kit.db.execute("PRAGMA database_list").fetchone()[2])
    other.execute("PRAGMA busy_timeout=0")
    wrote = []

    def write_elsewhere():
        other.execute("BEGIN IMMEDIATE")
        other.execute("UPDATE meta SET value=value WHERE key=(SELECT min(key) FROM meta)")
        other.execute("COMMIT")
        wrote.append(1)
    real_sets, real_episodes = candidate._sets, candidate._episodes

    def sets(*args, **kwargs):
        write_elsewhere()
        return real_sets(*args, **kwargs)

    def episodes(*args, **kwargs):
        write_elsewhere()
        return real_episodes(*args, **kwargs)
    monkeypatch.setattr(candidate, "_sets", sets)
    monkeypatch.setattr(candidate, "_episodes", episodes)
    try:
        out = run(db, cid, upto=3)
    finally:
        other.close()
    assert len(wrote) >= 2 and [r[1] for r in rows(db, cid)] == ["detect", "sets", "slice"]
    assert out[1]["n"] > 0 and out[2]["n"] > 0


def test_learning_cycle_prune_at_off_reads_only_the_setting_and_writes_only_learning_tables(tmp_path):
    kit = Kit(tmp_path, mode="off")
    history(kit)
    seen = []
    kit.db.set_trace_callback(seen.append)
    assert learning.prune(kit.db, NIGHT) is None
    kit.db.set_trace_callback(None)
    assert seen == [f"SELECT value FROM meta WHERE key='{config.META_KEY}'"]           # the setting, nothing else
    config.save(kit.db, config.LearningConfig(mode="observe", caps=dict(config.LearningConfig().caps) | {
        "traces": 1, "trace_days": 1}), NIGHT, by="owner:cli")
    seen.clear()
    kit.db.set_trace_callback(seen.append)
    out = learning.prune(kit.db, NIGHT + 3 * DAY)
    kit.db.set_trace_callback(None)
    assert out["traces"] > 0
    writes = [s for s in seen if re.match(r"\s*(INSERT|UPDATE|DELETE|REPLACE)", s, re.I)]
    assert writes and all(re.match(r"\s*(INSERT INTO|UPDATE|DELETE FROM|REPLACE INTO)\s+learning_", s, re.I)
                          for s in writes)
    kit.db.close()


def test_learning_cycle_the_budget_is_the_nights_and_a_lost_try_is_charged(night):
    """A cancel followed by "sleep now" the same night gets no fresh budget: the second cycle's spent() holds the
    first's. A try of a stage that failed before its row (Sleep's tries) is charged at its stage's most."""
    kit, opener = night
    db = kit.db
    first = opener()
    run(db, first, upto=3)
    cancel(db, NIGHT + 10)
    before = learning.spent(db, first)
    assert before["decisions"] > 0
    second = opener(NIGHT + 600)                                    # the same night
    assert learning.spent(db, second) == before
    assert learning.summary(db, second)["lines"][2].startswith(f"Budget spent tonight: {before['decisions']} of ")
    cancel(db, NIGHT + 610)
    third = opener(NIGHT + DAY)                                    # the next night starts afresh
    assert learning.spent(db, third)["decisions"] == 0
    cancel(db, NIGHT + DAY + 10)
    with store.write(db):                                           # learn.4 of the first cycle: tried twice, failed
        db.execute("INSERT INTO sleep_steps(cycle_id, phase, step, state, tries, started_at, finished_at, reason) "
                   "VALUES(?, 'improve', 'learn.4', 'failed', 2, ?, ?, 'out_of_tries')", (first, NIGHT + 5, NIGHT + 6))
    assert learning.spent(db, second)["decisions"] == before["decisions"] + 2 * learning.LOST["slice"]


def test_learning_cycle_a_gap_searched_on_the_limit_of_nights_waits_for_new_outcomes(night):
    """A gap searched on SEARCH_LIMIT nights without a kept candidate is closed by the next night's detect (next:
    wait_for_outcomes, `stopped` search_limit) and not searched again; reopened by the gap rule, it is searched
    again, its count started afresh."""
    kit, opener = night
    db = kit.db
    for k in range(learning.SEARCH_LIMIT):
        cid = opener(NIGHT + k * DAY)
        run(db, cid, at=NIGHT + k * DAY, upto=2)                    # detect and the sets: one night of search
        cancel(db, NIGHT + k * DAY + 10)
        gap = db.execute("SELECT gap_id FROM learning_experiments WHERE cycle_id=? AND substep=2", (cid,)).fetchone()[0]
        with store.write(db):                                       # its search came to nothing kept
            learning._end_experiments(db, gap, NIGHT + k * DAY + 20, "gap_moved")
    at = NIGHT + learning.SEARCH_LIMIT * DAY
    cid = opener(at)
    assert run(db, cid, at=at, upto=2) == [{"n": 0}, {"n": 0}]
    result = json.loads(db.execute("SELECT result FROM learning_experiments WHERE cycle_id=? AND substep=1",
                                   (cid,)).fetchone()[0])
    assert (result["stage"], result["stopped"]) == ("done", "search_limit")
    assert db.execute("SELECT status, next_word FROM learning_gaps WHERE id=?", (gap,)).fetchone() == \
        ("closed", "wait_for_outcomes")
    cancel(db, at + 10)
    record.move_gap(db, gap, "closed", "open", at + 20)               # the gap rule, on outcomes settled later
    cid = opener(at + DAY)
    run(db, cid, at=at + DAY, upto=1)
    assert rows(db, cid)[0][1:3] == ("detect", "sets")
