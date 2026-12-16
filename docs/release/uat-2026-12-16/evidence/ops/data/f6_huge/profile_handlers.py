"""Which SQL makes /api/self, /api/presence, /api/web/tasks, /api/web/resume slow on a big individual? Calls the
console's own handlers in-process (individual stopped) and times every SQL statement via sqlite3's trace callback.
usage: profile_handlers.py DB"""
import sqlite3, sys, time
from pathlib import Path
from neuroscifi.console import server
from neuroscifi.instance import store

dbp = Path(sys.argv[1]).resolve()


class Srv:   # what the handlers read from the server object
    db_path = dbp
    pocket_db = None
    clock = staticmethod(time.time)
    sleep_scheduler = None
    audio_beacon = None


for name, fn in (("self", server._self), ("presence", server._presence), ("web/tasks", server._web_tasks),
                 ("web/resume", server._web_resume_offer)):
    db = store.open_existing(dbp)
    stmts = []
    last = [time.perf_counter(), None]

    def trace(sql):
        t = time.perf_counter()
        if last[1] is not None:
            stmts.append((t - last[0], last[1]))
        last[0], last[1] = t, sql
    db.set_trace_callback(trace)
    t0 = time.perf_counter()
    try:
        fn(server._Context(db, dbp, time.time(), Srv()), [], {}, None)
        err = None
    except Exception as e:  # noqa: BLE001
        err = repr(e)[:200]
    total = time.perf_counter() - t0
    trace("END")
    db.close()
    stmts.sort(reverse=True)
    print(f"== {name}: total {total:.3f}s, {len(stmts)} statements, error={err}")
    for dt, sql in stmts[:4]:   # time until the next statement starts = this one's cost incl. Python consuming it
        print(f"  {dt:.3f}s  {' '.join(sql.split())[:230]}")
