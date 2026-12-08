"""The sleep cycle under concurrency and crashes (S1-B2): real processes racing to open, a real thread's slice
receiving a command, and a crash at every transaction boundary of a cycle followed by a resume."""
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

import pytest

from neuroscifi.instance import store
from neuroscifi.sleep import cycle, window
from sleep_testkit import BY, T0, W_END, create, noop, open_gate, rows, sleep_on, steps

RACER = """
import sys, time
from pathlib import Path
from neuroscifi.instance import store
from neuroscifi.resources import policy
from neuroscifi.sleep import cycle
import neuroscifi.sleep.phases
policy.background_gate = lambda *a, **k: {"allowed": True, "reason": None, "why": None}
cycle.WORK[:] = [cycle.Step("reflect", "wait", "safe", lambda ctx: time.sleep(0.2) or {})]
go = Path(sys.argv[2])
while not go.exists():
    time.sleep(0.005)
db = store.connect(sys.argv[1])
print(cycle.advance(db, float(sys.argv[3]))["action"])
"""


def test_two_real_processes_racing_to_open_make_exactly_one_cycle(tmp_path):
    path = tmp_path / "individual.sqlite"
    db = create(path)
    sleep_on(db)
    db.close()
    go = tmp_path / "go"
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    racers = [subprocess.Popen([sys.executable, "-c", RACER, str(path), str(go), str(T0 + 60)], env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(4)]
    go.write_text("")
    said = []
    for proc in racers:
        out, err = proc.communicate(timeout=120)
        assert proc.returncode == 0, err
        said.append(out.strip())
    db = store.connect(path)
    try:
        assert rows(db) == 1, said
        # the others found the cycle open (busy) or the window used (no_window, or admit's no_window: refused)
        assert said.count("worked") == 1 and set(said) <= {"worked", "busy", "no_window", "refused"}, said
        assert db.execute("SELECT state, close_reason FROM sleep_cycles").fetchone() == ("completed", "work_done")
        assert db.execute("SELECT count(*) FROM sleep_steps WHERE step='wait'").fetchone()[0] == 1
    finally:
        db.close()


OWNER = """
import sys, time
from pathlib import Path
from neuroscifi.instance import store
go, done = Path(sys.argv[2]), Path(sys.argv[3])
while not go.exists():
    time.sleep(0.005)
time.sleep(2.0)                                   # 2 s into the pure step
db = store.connect(sys.argv[1])
began = time.monotonic()
store.set_config(db, {"quiet": False}, float(sys.argv[4]))
done.write_text(str(time.monotonic() - began))
"""


def test_a_long_pure_step_never_blocks_an_owner_write_in_another_process(tmp_path, monkeypatch):
    """16.17 item 1, the reviewer's probe: a pure step of up to 12 s (it ends as soon as the owner's write is done);
    a second PROCESS's write 2 s in succeeds promptly, because the step holds a read snapshot, not the write lock."""
    path = tmp_path / "individual.sqlite"
    db = create(path)
    open_gate(monkeypatch)
    sleep_on(db)
    go, done = tmp_path / "go", tmp_path / "done"
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    owner = subprocess.Popen([sys.executable, "-c", OWNER, str(path), str(go), str(done), str(T0 + 62)], env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def reads_for_twelve_seconds(ctx):
        ctx.db.execute("SELECT count(*) FROM meta").fetchone()               # the snapshot is taken
        go.write_text("")
        until = time.monotonic() + 12.0
        while not done.exists() and time.monotonic() < until:
            time.sleep(0.01)
        return {}
    steps(monkeypatch, noop(run=reads_for_twelve_seconds, local=False))
    try:
        out = cycle.advance(db, T0 + 60)
        _, err = owner.communicate(timeout=60)
        assert owner.returncode == 0, err
        assert float(done.read_text()) < 1.0                                  # promptly, not after the step
        assert out["steps"][0] == {"step": "reflect.count", "try": "done"}
    finally:
        owner.kill()
        db.close()


def test_a_refused_insert_is_a_normal_return(tmp_path, monkeypatch):
    db = create(tmp_path / "individual.sqlite")
    open_gate(monkeypatch)
    sleep_on(db)
    cfg = sleep_on(db).config
    win = window.Window(T0, W_END, "2027-01-15")
    first = cycle._insert(db, cfg, win, "schedule", T0, "")
    assert first["action"] == "opened"
    assert cycle._insert(db, cfg, win, "schedule", T0 + 1, "") == {"action": "taken", "reason": "cycle_open"}
    with store.write(db):
        db.execute("UPDATE sleep_cycles SET state='completed', closed_at=?, close_reason='wake'", (T0 + 2,))
    assert cycle._insert(db, cfg, win, "schedule", T0 + 3, "") == {"action": "taken", "reason": "window_used"}
    assert rows(db) == 1
    db.close()


@pytest.mark.parametrize("word, state", [("pause", "paused"), ("wake", "completed"), ("cancel", "cancelled")])
def test_a_command_during_a_slice_on_another_thread_is_never_lost(tmp_path, monkeypatch, word, state):
    path = tmp_path / "individual.sqlite"
    db = create(path)
    open_gate(monkeypatch)
    entered, release = threading.Event(), threading.Event()

    def blocking(ctx):
        entered.set()
        assert release.wait(30)
        return {}
    steps(monkeypatch, noop("reflect", "block", "safe", run=blocking), noop("consolidate", "after"))
    sleep_on(db)
    result = {}

    def slice_():
        own = store.connect(path)
        try:
            result["out"] = cycle.advance(own, T0 + 60)
        finally:
            own.close()
    worker = threading.Thread(target=slice_)
    worker.start()
    try:
        assert entered.wait(30)
        asked = cycle.request(db, T0 + 61, word, by=BY)                          # the slice holds the cycle
        assert asked["applied"] is False and asked["reason"] == "slice_running"
        assert cycle.current(db)["request"] == word
    finally:
        release.set()
        worker.join(30)
    assert result["out"]["state"] == state
    row = cycle.history(db)[0]
    assert row["state"] == state and row["request"] == "" and row["holder"] == ""
    if word != "pause":
        assert db.execute("SELECT count(*) FROM sleep_steps WHERE step='after'").fetchone()[0] == 0
    db.close()


# ---- a crash at every boundary --------------------------------------------------------------------------------------

class Crash(BaseException):
    """The process dies: nothing after it runs, nothing of the slice is released."""


class CrashingStore:
    """store, with its k-th write transaction crashing: after its COMMIT (`after`), or before (rolled back)."""

    def __init__(self, k, after):
        self.k, self.after, self.n = k, after, 0

    def __getattr__(self, name):
        return getattr(store, name)

    @contextmanager
    def write(self, db):
        self.n += 1
        crash = self.n == self.k
        with store.write(db) as conn:
            yield conn
            if crash and not self.after:
                raise Crash()
        if crash:
            raise Crash()


def _plan(monkeypatch, effects):
    """A plan of each kind; the probed step's effect is a line in `effects`, its probe reads it back."""
    def made(ctx):
        effects.append(ctx.tag)
        return {"made": 1}

    def probe(ctx):
        return {"made": 1} if ctx.tag in effects else None

    def own(ctx):
        ctx.db.execute("UPDATE sleep_cycles SET report=json_set(report, '$.marked', 1) WHERE id=?",
                       (ctx.cycle["id"],))
        return {"marked": 1}
    steps(monkeypatch, noop(), noop("consolidate", "mark", "own", run=own),
          noop("discover", "safe", "safe", run=lambda ctx: {"n": 1}),
          noop("synthesise", "effect", "probed", run=made, probe=probe))


def _commits(tmp_path, monkeypatch):
    db = create(tmp_path / "count.sqlite")
    sleep_on(db)
    counter = CrashingStore(0, True)
    monkeypatch.setattr(cycle, "store", counter)
    _plan(monkeypatch, [])
    assert cycle.advance(db, T0 + 60)["state"] == "completed"
    monkeypatch.setattr(cycle, "store", store)
    db.close()
    return counter.n


@pytest.mark.parametrize("after", [True, False], ids=["after_commit", "before_commit"])
def test_a_crash_at_every_boundary_resumes_with_no_second_row_and_no_second_effect(tmp_path, monkeypatch, after):
    open_gate(monkeypatch)
    total = _commits(tmp_path, monkeypatch)
    assert total > 10
    taken_over = 0
    for k in range(1, total + 1):
        path = tmp_path / f"crash-{k}.sqlite"
        db = create(path)
        sleep_on(db)
        effects = []
        _plan(monkeypatch, effects)
        monkeypatch.setattr(cycle, "store", CrashingStore(k, after))
        monkeypatch.setattr(cycle, "_holder", lambda: "first-process")
        # S1R_CODE_1 N8: the process dies, so nothing releases its lease (advance's handler would, through the store)
        monkeypatch.setattr(cycle, "_release_after_error", lambda *args: None)
        with pytest.raises(Crash):
            cycle.advance(db, T0 + 60)
        db.close()
        monkeypatch.undo()                                                     # a new process ...
        open_gate(monkeypatch)
        _plan(monkeypatch, effects)
        monkeypatch.setattr(cycle, "_holder", lambda: "second-process")
        db = store.connect(path)
        left = db.execute("SELECT holder FROM sleep_cycles WHERE closed_at IS NULL").fetchone()
        assert left is None or left[0] == "first-process", (k, left)          # the dead holder's lease is left
        resumed = T0 + 60 + cycle.LEASE_SECONDS + 1                           # ... once the lease expired
        out = cycle.advance(db, resumed)
        if left is not None:                                                   # taken over from the dead holder
            assert cycle.history(db)[0]["report"]["taken_over_at"] == resumed, k
            taken_over += 1
        if rows(db) == 0:                                                      # crashed before the cycle existed
            assert out["action"] == "no_window" and k == 1 and not after
            db.close()
            continue
        row = cycle.history(db)[0]
        assert out["action"] in ("worked", "no_window") and row["state"] == "completed", (k, out)
        assert out["action"] == "worked" or k >= total - 1, (k, out)            # only the last commits end it all
        assert rows(db) == 1 and row["close_reason"] == "work_done", k
        assert effects.count(f"{row['id']}:effect") == 1, (k, effects)
        steps_ = db.execute("SELECT phase||'.'||step, state FROM sleep_steps").fetchall()
        assert sorted(steps_) == sorted([("reflect.count", "done"), ("consolidate.mark", "done"),
                                         ("discover.safe", "done"), ("synthesise.effect", "done"),
                                         ("close.cancel_tasks", "done"), ("close.defer_items", "done"),
                                         ("close.spent", "done")]), k
        assert cycle.history(db)[0]["report"].get("marked") == 1
        db.close()
        Path(path).unlink()
    assert taken_over >= total - 3                                             # nearly every crash left a lease
