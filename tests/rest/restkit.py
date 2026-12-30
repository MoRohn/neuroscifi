"""What the Rest admission tests share: an individual with Rest on, and a machine whose clocks the test moves."""
from pathlib import Path
import sys

for folder in ("growth", "sleep"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / folder))

from neuroscifi.instance import store  # noqa: E402
from neuroscifi.rest import config, observe, period, run  # noqa: E402
from sleep_testkit import DAY0  # noqa: E402

NOON = DAY0 + 12 * 3600.0                       # outside the Sleep tests' window (08:00 to 10:00 UTC)
MINUTE = 60.0
HOLDER = "h:1:1:worker"                         # (another host's, so never "dead")
OTHER = "h:2:2:other"


class Machine:
    """Four clocks, moved by hand. `awake` moves all of them, `suspended` the two that run on in a suspend."""

    def __init__(self, now=NOON):
        self.now, self.mono, self.boottime, self.boot = now, 1000.0, 1500.0, "boot-1"

    def __call__(self, clock=None):
        return run.Moment(self.now, self.mono, self.boottime, self.boot)

    def awake(self, seconds):
        self.now += seconds
        self.mono += seconds
        self.boottime += seconds

    def suspended(self, seconds):
        self.now += seconds
        self.boottime += seconds

    def rebooted(self, down=30.0):
        self.now += down
        self.mono, self.boottime, self.boot = 5.0, 5.0, "boot-2"


class Rest:
    """One individual, ticked by one worker (or more: `holder`)."""

    def __init__(self, path, machine):
        self.path, self.machine = str(path), machine
        self.db = store.create(path, NOON - 86400.0)

    def on(self, **fields):
        with store.write(self.db):
            config.write_row(self.db, config.RestConfig(**{"enabled": True} | fields), self.machine.now, by="owner:cli")
        return self

    def tick(self, holder=HOLDER, **kw):
        return run.tick(self.db, self.path, holder=holder, clock=lambda: self.machine.now, **kw)

    def beat(self, holder=HOLDER):
        return run.beat(self.db, self.path, self.machine(), holder)

    def through(self, seconds, step=5.0, **kw):
        """Tick every `step` seconds, as the worker's loop does; the answers whose action is not "waiting"."""
        said = []
        for _ in range(round(seconds / step)):
            self.machine.awake(step)
            out = self.tick(**kw)
            if out["action"] != "waiting":
                said.append(out)
        return said

    def rested(self, minutes=31, **kw):
        """A gap long enough: ticks at a slower pace that still counts as one watch."""
        return self.through(minutes * MINUTE, 60.0, **kw)

    def write(self, sql, params=()):
        with store.write(self.db):
            return self.db.execute(sql, params)

    def task(self, n=1, *, at=None, status="queued", origin="cli", family=None, finished=None):
        at = self.machine.now if at is None else at
        self.write("INSERT INTO web_tasks(id, objective, mode, status, origin, family, created_at, updated_at, "
                   "finished_at) VALUES(?, 'Which plover nests here?', 'quick_lookup', ?, ?, ?, ?, ?, ?)",
                   (f"task-{n}", status, origin, family, at, at, finished))
        return f"task-{n}"

    def finish(self, task):
        self.write("UPDATE web_tasks SET status='completed', finished_at=? WHERE id=?", (self.machine.now, task))

    @property
    def period(self):
        return period.current(self.db)

    @property
    def closed(self):
        return [p["close_reason"] for p in reversed(period.periods(self.db)) if p["state"] == "closed"]

    @property
    def watch(self):
        return observe.watch(self.db)

    @property
    def gap(self):
        return self.machine.mono - self.watch["gap_mono"]

    def rows(self):
        return {t: self.db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                for t in ("rest_marks", "rest_gaps", "rest_watch", "rest_periods", "growth_forecasts")}


def lived(db, days, *, until=NOON, person="owner", scripted=False, evening=180):
    """A made-up past, for tests only: on each of the `days` before `until`'s day a short gap at 07:00 UTC after a brief
    spoken session (22 minutes) and a long one at 19:00 after a long typed one (`evening` minutes), each forecast and
    answered through rest/timing.py as the ticks do it. Needs Sleep's settings in UTC."""
    from neuroscifi.rest import timing

    midnight = until // 86400 * 86400
    cfg = config.RestConfig(enabled=True, scripted=scripted)
    for day in range(days, 0, -1):
        for hour, minutes, modality, session in ((7, 22, "voice", "brief"), (19, evening, "typed", "long")):
            start = midnight - 86400 * day + 3600 * hour
            gap = {"id": observe.open_gap(db, person, start, modality, session, scripted=scripted)}
            gap = next(g for g in observe.gaps(db, person, ended="open") if g["id"] == gap["id"])
            if minutes > 15:
                timing.watch_gap(db, cfg, start + 900, gap, 900.0)
            observe.close_gaps(db, "returned", start + 60 * minutes, person=person)
            timing.settle(db, start + 60 * minutes, "returned", person)


def more(db, period_id, stop):
    """Work of which there is always more."""
    return True
