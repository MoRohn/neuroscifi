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
    assert set(flat) == set(practice.SIGNATURE_KEYS)
    assert flat["noise"] == nested["noise"]["value"] and nested["noise"]["n"] >= learning.SIGNATURE_MIN["noise"]
    assert flat["change_rate"] == nested["change_rate"]["value"]
    assert flat["reference_reliability"] == nested["reference_reliability"]["arrived_share"] == 0.1
    assert (flat["stratum"], flat["cost_vector"]) == ("d.camera", "V1") and len(flat["states"]) == 3
    assert practice.signature(flat)["noise"] == flat["noise"]                  # the generator takes it as it is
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
    assert not {"noise", "change_rate", "reference_reliability"} & set(flat)   # the generator's default ranges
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
    assert section["lines"][2].startswith(f"Budget spent: {cost} of {low['decisions']} simulated decisions, 0 of ")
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


def test_learning_cycle_a_sub_step_killed_mid_test_leaves_nothing_after_the_sweep(tmp_path, monkeypatch):
    """The test sub-step runs in its own process and is killed (its process group: the fresh process too) while the
    fresh-process test works in its scratch folder. The folder is left; the startup sweep removes it; the sub-step
    run again stops the orphaned test experiment and tests the candidate once; a forget of the epoch reaches every
    learning row that rests on it."""
    kit = Kit(tmp_path)
    history(kit)
    sk.sleep_on(kit.db, at=T0 + 5000)
    sk.open_gate(monkeypatch)
    monkeypatch.setattr(learning, "_seed", lambda cycle_id: 11)
    monkeypatch.setattr(candidate, "search", functools.partial(candidate.search, n_train=4, horizon=8))
    db = kit.db
    cid = cycle.start_now(db, NIGHT, by="owner:test")["cycle"]
    n = 0
    while n < 1 or rows(db, cid)[-1][2] != "test":      # up to the test: its search done, a candidate proposed
        n += 1
        assert n < learning.N
        learning.step(db, cid, n, now=NIGHT + n)
    n += 1
    scratch = tmp_path / "tmp"
    scratch.mkdir()
    (tmp_path / "killed.py").write_text(KILLED)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "NSF_"))}
    env |= {"PYTHONPATH": str(SRC), "TMPDIR": str(scratch), "HOME": str(tmp_path)}
    sub = subprocess.Popen([sys.executable, str(tmp_path / "killed.py"), str(tmp_path / "individual.sqlite"), cid,
                            str(n), str(NIGHT + n)], env=env, start_new_session=True, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 60
        while not list(scratch.glob("learning-scratch-*")) and time.monotonic() < deadline:
            time.sleep(0.02)
        time.sleep(0.5)                                   # the fresh process is at work in the folder
        assert sub.poll() is None, "the sub-step ended before it could be killed"
    finally:
        os.killpg(sub.pid, signal.SIGKILL)
        sub.wait()
    assert len(list(scratch.glob("learning-scratch-*"))) == 1                  # what the crash left
    assert db.execute("SELECT state FROM learning_experiments WHERE kind='test'").fetchall() == [("running",)]
    monkeypatch.setattr(learning.tempfile, "tempdir", str(scratch))
    monkeypatch.setattr(candidate.tempfile, "tempdir", str(scratch))
    assert learning.sweep(time.time() + learning.GRACE + 1) == 1
    assert list(scratch.iterdir()) == []
    assert learning.step(db, cid, n, now=NIGHT + n + 100)["n"] > 0             # run again: tested once more, cleanly
    assert sorted(db.execute("SELECT state FROM learning_experiments WHERE kind='test'").fetchall()) == \
        [("done",), ("stopped",)]
    assert list(scratch.iterdir()) == []
    assert db.execute("SELECT count(*) FROM learning_candidates WHERE rule_word IS NOT NULL").fetchone()[0] == 1
    governance.forget_epoch(db, "desk", NIGHT + DAY)
    assert {s for (s,) in db.execute("SELECT status FROM learning_gaps")} == {"invalidated"}
    assert {s for (s,) in db.execute("SELECT state FROM learning_candidates")} == {"invalidated"}
    assert db.execute("SELECT count(*) FROM learning_traces").fetchone()[0] == 0
    kit.db.close()
