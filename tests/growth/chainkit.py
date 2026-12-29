"""What the tests of the learning chain share: one individual with a granted files folder whose typed requests a scripted
model carries, on a machine whose clocks the test moves, and the real timers that give learning its time. No network."""
from contextlib import closing
from datetime import timezone
from pathlib import Path
import sqlite3
import sys

for folder in ("nervous", "sleep", "rest"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / folder))

import growthkit  # noqa: E402
import nervous_typedkit as typed  # noqa: E402
import restkit  # noqa: E402
from neuroscifi.growth import forecasts, process, queue, steps  # noqa: E402
from neuroscifi.growth import store as growth  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.nervous import record  # noqa: E402
from neuroscifi.resources import policy  # noqa: E402
from neuroscifi.rest import config as rest_config, period, run  # noqa: E402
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
        (held,) = growth.opportunities(self.db)
        return held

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


def advance(world, *, holder=WORKER, left=600.0, cap=400, seconds=60.0, db=None, mode="rest", owner_ref=None):
    """One call of the one entry, as a period, or another owner, makes it."""
    return steps.advance(db or world.db, holder=holder, left=left if callable(left) else lambda: left, cap=cap,
                         clock=lambda: process.Clock(world.clock(), world.machine.mono, world.machine.boot),
                         tz=timezone.utc, mode=mode, seconds=seconds,
                         owner_ref=owner_ref or growthkit.PERIOD)
