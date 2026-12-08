"""Shared pieces of the sleep lifecycle tests (S1-B2): a scratch individual, sleep turned on with a fixed UTC window,
a registry of test steps, and an open background gate. Imported by name from the test files of this folder."""
import json

from neuroscifi.instance import store
from neuroscifi.resources import policy
from neuroscifi.sleep import config, cycle, window

DAY0 = 1_799_971_200.0  # 2027-01-15 00:00 UTC
T0 = DAY0 + 8 * 3600.0  # 08:00 UTC: the start of the test window
START, END = 8 * 60, 10 * 60  # the window, 08:00 to 10:00 UTC every day
W_END = T0 + 2 * 3600.0
ON_AT = T0 - 3600.0  # when the tests turn sleep on
BY = "owner:test"


def create(path):
    return store.create(path, ON_AT - 86400.0)


def sleep_on(db, *, at=ON_AT, enabled=True, **fields):
    cfg = config.SleepConfig(**({"enabled": enabled, "timezone": "UTC",
                                 "schedule": window.Schedule.daily(START, END)} | fields))
    return config.save(db, cfg, at, by=BY)


def open_gate(monkeypatch, verdict=None):
    """The background gate (resources.policy) as a fixed verdict: allowed unless `verdict` says otherwise."""
    calls = []

    def gate(*args, **kwargs):
        calls.append(kwargs.get("record"))
        return verdict or {"allowed": True, "reason": None, "why": None}
    monkeypatch.setattr(policy, "background_gate", gate)
    return calls


def steps(monkeypatch, *registered):
    """The working plan holds exactly `registered`; the closing steps are the built-in ones."""
    monkeypatch.setattr(cycle, "WORK", list(registered))
    monkeypatch.setattr(cycle, "CLOSING", list(cycle.CLOSING[:3]))
    return cycle.WORK


def noop(phase="reflect", step="count", kind="pure", **kw):
    return cycle.Step(phase, step, kind, kw.pop("run", lambda ctx: {"n": 1}), **kw)


def dump(db):
    """Every row of every table, for comparing two individuals."""
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE "
                                       "'sqlite_%' ORDER BY name")]
    return {t: sorted(json.dumps(list(r), default=repr) for r in db.execute(f"SELECT * FROM {t}")) for t in tables}


def rows(db, table="sleep_cycles"):
    return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def link_task(db, cycle_id, task_id, now=T0, item="sla_" + "a" * 32, status="submitted"):
    """An agenda item of `cycle_id` that submitted `task_id` (what the next package's discover phase writes)."""
    with store.write(db):
        db.execute("INSERT INTO sleep_agenda(id,kind,ref,subject_digest,status,created_cycle,last_cycle,task_id,"
                   "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (item, "question", "knowledge:1", "0123456789abcdef", status, cycle_id, cycle_id, task_id, now,
                    now))
