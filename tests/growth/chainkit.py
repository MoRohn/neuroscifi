"""What the tests of the learning chain share: one individual with a granted files folder whose typed requests a scripted
model carries, on a machine whose clocks the test moves, and the real timers that give learning its time. No network."""
from contextlib import closing
from datetime import timezone
from pathlib import Path
import json
import sqlite3
import sys

for folder in ("nervous", "sleep", "rest"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / folder))

import growthkit  # noqa: E402
import nervous_typedkit as typed  # noqa: E402
import restkit  # noqa: E402
import sleep_testkit as sleepkit  # noqa: E402
from neuroscifi.growth import forecasts, process, queue, steps  # noqa: E402
from neuroscifi.growth import store as growth  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.nervous import record, trials  # noqa: E402
from neuroscifi.resources import policy  # noqa: E402
from neuroscifi.rest import config as rest_config, period, run, work  # noqa: E402, F401
from neuroscifi.sleep import cycle  # noqa: E402
from neuroscifi.webcortex import scheduler  # noqa: E402

MINUTE, DAY = 60.0, 86400.0
WORKER = "h:1:1:worker"                             # (another host's, so never "dead")
RENAMES = (*typed.PAIRS, ("plan.txt", "goal.txt"))


class Machine(restkit.Machine):
    """The clocks, the wall clock being the person's own."""

    def __init__(self, clock):
        self.clock = clock
        super().__init__(clock.t)

    @property
    def now(self):
        return self.clock.t

    @now.setter
    def now(self, value):
        self.clock.t = float(value)

    def __call__(self, clock=None):
        m = super().__call__()
        return m if clock is None else m._replace(now=float(clock()))


class World(typed.Person):
    def __init__(self, tmp_path, monkeypatch, **rest):
        super().__init__(tmp_path)
        self.machine = Machine(self.clock)
        monkeypatch.setattr(run, "moment", self.machine)
        monkeypatch.setattr(run, "_WALL", {})
        monkeypatch.setattr(policy, "background_gate", lambda *a, **k: {"allowed": True, "reason": None, "why": None})
        if rest:
            self.rest(**rest)

    def rest(self, **fields):
        with store.write(self.db):
            rest_config.write_row(self.db, rest_config.RestConfig(**fields), self.clock(), by="owner:cli")

    def rename(self, n, **kw):
        """The n-th request of one wording: "Rename <a> to <b>"."""
        before = self.clock.t
        done = self.ask(*typed.renaming(*RENAMES[n]), **kw)
        self.machine.mono += self.clock.t - before          # (the machine was awake meanwhile)
        self.machine.boottime += self.clock.t - before
        return done

    def three(self):
        done = [self.rename(n) for n in range(3)]
        assert [(d.outcome, d.fired) for d in done] == [("verified", False)] * 3
        return done

    def rested(self, minutes=33, step=30.0):
        """The worker's turns over a gap, each with Rest's tick."""
        for _ in range(int(minutes * MINUTE / step)):
            self.machine.awake(step)
            assert scheduler._rest_pass(self.db, self.path, self.clock, None, WORKER) is not None, self.failures()

    def failures(self):
        return [t for (t,) in self.db.execute("SELECT detail FROM web_events WHERE detail LIKE '%failed:%'")]

    @property
    def opportunity(self):
        """The one acquisition (a look outside is noted beside one that failed, a review beside one in use)."""
        (held,) = [o for o in growth.opportunities(self.db) if o["kind"] not in ("research", "review")]
        return held

    def opportunity_state(self):
        return next((o["state"] for o in growth.opportunities(self.db)), None)

    @property
    def steps(self):
        return [(s["kind"], s["state"]) for s in queue.steps(self.db)]

    @property
    def closes(self):
        return [p["close_reason"] for p in reversed(period.periods(self.db))]

    def skills(self, state=None):
        return record.skills(self.db, state=state)

    def trials(self, kind=None):
        return [t for s in self.skills() for t in record.trials(self.db, s["id"]) if kind in (None, t["kind"])]

    def charged(self):
        return sum(n for (n,) in self.db.execute("SELECT used FROM nervous_trial_days"))

    def forecasts(self, kind="step_choice"):
        return forecasts.forecasts(self.db, kind=kind)

    def count(self, table):
        return self.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]

    def copy(self, path):
        with closing(sqlite3.connect(path)) as to:
            self.db.backup(to)

    def reopen(self, path):
        """Go on with a copy of the file."""
        self.db.close()
        self.path = path
        self.db = store.open_existing(path)


def in_use_once(world):
    """What a finished acquisition leaves, however often it was interrupted: every trial once, charged once."""
    (skill,) = world.skills()
    assert skill["state"] == "active" and world.opportunity["state"] == "active"
    assert world.opportunity["decided_by"] == f"skill:{skill['id']}"
    sandbox = world.trials("sandbox")
    assert [t["detail"]["variant"] for t in sandbox] == list(range(len(sandbox))) and all(t["passed"] for t in sandbox)
    assert len(world.trials()) - len(world.trials("regression")) == 16                  # 16 of 16 reach the floor 0.80
    assert world.charged() == len(sandbox) * len(skill["body"]["steps"])
    assert world.db.execute("SELECT count(*) FROM improvement_ledger WHERE decision='retain'").fetchone()[0] == 1
    assert not [s for s in queue.steps(world.db) if s["state"] == "leased"]
    return skill


class Killed(BaseException):
    """The process died here: nothing of it runs on."""


def advance(world, *, holder=WORKER, left=600.0, cap=400, seconds=60.0, db=None, mode="rest", owner_ref=None, methods=False):
    """One call of the one entry, as a period, or another owner, makes it."""
    return steps.advance(db or world.db, holder=holder, left=left if callable(left) else lambda: left, cap=cap,
                         clock=lambda: process.Clock(world.clock(), world.machine.mono, world.machine.boot),
                         tz=timezone.utc, mode=mode, seconds=seconds, methods=methods,
                         owner_ref=owner_ref or growthkit.PERIOD)


# ---- between Rest and Sleep ------------------------------------------------------------------------------------------

WINDOW = sleepkit.T0 + DAY                          # Sleep's window of the next day opens; it lasts two hours


def until(world, at):
    world.machine.awake(at - world.clock())


def in_reach_of_the_window(tmp_path, monkeypatch, **rest):
    """Three requests made, Sleep on, and the clock 45 minutes before its window: a gap opens a period before it."""
    world = World(tmp_path, monkeypatch, **{"enabled": True} | rest)
    world.three()
    sleepkit.sleep_on(world.db)
    until(world, WINDOW - 45 * MINUTE)
    return world


def night(world, passes=20, step=60.0):
    """Sleep's timer from now on, every `step` seconds, until its cycle ends: the last pass's result."""
    out = None
    for _ in range(passes):
        out = cycle.advance(world.db, world.clock())
        world.machine.awake(step)
        if out.get("state") in ("completed", "cancelled"):
            break
    return out


def at_trial(monkeypatch, n, do):
    """`do()` while the n-th sandbox trial from now runs; the list grows by one a trial run."""
    real, ran = trials.sandbox, []

    def sandbox(*args, **kwargs):
        out = real(*args, **kwargs)
        ran.append(1)
        if len(ran) == n:
            do()
        return out
    monkeypatch.setattr(trials, "sandbox", sandbox)
    return ran


def begun(monkeypatch):
    """One entry for every trial that starts to run on a copy, recorded afterwards or not."""
    real, ran = trials._run, []

    def run_(*args, **kwargs):
        ran.append(1)
        return real(*args, **kwargs)
    monkeypatch.setattr(trials, "_run", run_)
    return ran


def person_asks(world):
    now = world.clock()
    with store.write(world.db):
        world.db.execute("INSERT INTO web_tasks(id, objective, mode, status, origin, created_at, updated_at) "
                         "VALUES('t-1', 'Which plover nests here?', 'quick_lookup', 'reading', 'cli', ?, ?)", (now, now))


def finish_task(world):
    world.machine.awake(MINUTE)
    with store.write(world.db):
        world.db.execute("UPDATE web_tasks SET status='completed', finished_at=? WHERE id='t-1'", (world.clock(),))


def night_results(world, cycle_id=None):
    """{sub-step: its stored result} of the learning sub-steps, in the order they ended."""
    return {s: json.loads(r) for s, r in world.db.execute(
        "SELECT step, result FROM sleep_steps WHERE step LIKE 'nervous.%' AND (? IS NULL OR cycle_id=?) "
        "ORDER BY finished_at, rowid", (cycle_id, cycle_id))}
