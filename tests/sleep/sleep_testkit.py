"""Shared pieces of the sleep lifecycle tests (S1-B2): a scratch individual, sleep turned on with a fixed UTC window,
a registry of test steps, and an open background gate. Imported by name from the test files of this folder."""
import json

from neuroscifi.instance import store
from neuroscifi.resources import policy
from neuroscifi.sleep import config, cycle, window
import neuroscifi.sleep.phases  # noqa: F401 - registers the plan before any test replaces it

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


# ---- the real phases (S1-C): records to research, a worker, the tasks' ends ----------------------------------------

DAY = 86400.0


def statement(kid):
    return f"The Ostra basin {kid} covers 9,400 square kilometres of lowland."


def knowledge(db, kid, *, at=ON_AT - 600.0, text=None):
    """A live knowledge item #kid with the key "ostra basin <kid>"."""
    with store.write(db):
        db.execute("INSERT INTO web_knowledge(id, key, version, statement, status, confidence, uncertainty, "
                   "freshness_class, first_verified_at, last_verified_at, created_at, updated_at) "
                   "VALUES(?, ?, 1, ?, 'accepted', 0.5, 0.5, 'stable', ?, ?, ?, ?)",
                   (kid, f"ostra basin {kid}", text or statement(kid), at, at, at, at))


def ranking(*kids, texts=None):
    """What curiosity.rank returns: the knowledge items `kids`, each stale, in this order."""
    texts = texts or {}
    return [{"excluded": False, "kind": "stale", "mode": "fact_verification", "reason": "stale", "info_gain": 0.9,
             "target": {"knowledge_id": k, "key": f"ostra basin {k}", "statement": texts.get(k) or statement(k)}}
            for k in kids]


def research_on(db, monkeypatch, kids=(3, 4), *, worker=True, enable=True, texts=None):
    """Web access and research on its own on (the owner's recorded enable), the knowledge items `kids`, curiosity's
    ranking fixed to them in that order, the background gate open and a research worker's heartbeat fresh (or not):
    what a harness stubs to drive the real phases under an injected clock. Returns the ranking list (mutable)."""
    from neuroscifi.webcortex import autonomy, curiosity, scheduler, state
    open_gate(monkeypatch)
    state.set_config(db, {"enabled": True}, ON_AT)
    if enable:
        autonomy.enable(db, ON_AT)
    for kid in kids:
        knowledge(db, kid, text=(texts or {}).get(kid))
    ranked = ranking(*kids, texts=texts)
    monkeypatch.setattr(curiosity, "rank", lambda db, now, limit=10: [dict(r) for r in ranked])
    monkeypatch.setattr(scheduler, "worker_status", lambda *a, **k: {"running": worker, "beat_at": None})
    return ranked


def tasks(db):
    """The research tasks, oldest first: [(id, status, origin, mode)]."""
    return db.execute("SELECT id, status, origin, mode FROM web_tasks ORDER BY created_at, rowid").fetchall()


def finish(db, task_id, status="completed", consolidation=None, sources=()):
    """A research task ends (what the worker would write), with its sources' kinds."""
    with store.write(db):
        db.execute("UPDATE web_tasks SET status=?, result=? WHERE id=?",
                   (status, json.dumps({"consolidation": consolidation or {}}), task_id))
        for n, kind in enumerate(sources):
            db.execute("INSERT INTO web_sources(task_id, url, canonical_url, domain, kind, retrieved_at, "
                       "retrieval_mode, created_at) VALUES(?, ?, ?, 'a.example', ?, ?, 'live', ?)",
                       (task_id, f"https://a.example/{task_id}/{n}", f"https://a.example/{task_id}/{n}", kind, T0,
                        T0))


def run_cycle(db, start, *, until=None, passes=8, step=60.0):
    """Advance from `start` every `step` seconds until the cycle completes or `passes` ran; `until(n)` is called
    before pass n (to end tasks). Returns the last advance's result."""
    out = None
    for n in range(passes):
        if until is not None:
            until(n)
        out = cycle.advance(db, start + n * step)
        if out.get("state") in ("completed", "cancelled"):
            break
    return out


def sleep_strings(db):
    """Every text of sleep's four tables, for scans of what they hold."""
    out = []
    for table in ("sleep_cycles", "sleep_steps", "sleep_agenda", "sleep_snapshots"):
        out += [json.dumps(list(r), default=repr) for r in db.execute(f"SELECT * FROM {table}")]
    return "\n".join(out)
