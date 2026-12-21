"""Hard stop during a local read, then let an independent worker take over without SQL edits."""

from contextlib import closing
import json
import multiprocessing as mp
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import sqlite3

from neuroscifi.instance import store
from neuroscifi.webcortex import scheduler, orchestrator, state

sys.path[:0] = ["tests/e2e", "tests"]
from test_presence import CorpusProvider, FixtureWeb, html, PAGES, QUESTION


def worker(path, delay):
    web = FixtureWeb().start()
    try:
        for (host, route), body in PAGES.items():
            web.add(host, route, html(*body), delay=delay)
        results = [
            {"url": f"http://{h}{p}", "title": t, "snippet": " ".join(x)[:160]}
            for (h, p), (t, x) in PAGES.items()
        ]
        scheduler.work(
            path,
            once=True,
            idle=False,
            fixture=web,
            providers=[CorpusProvider(results)],
        )
    finally:
        web.stop()


def snapshot(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return db.execute(
            "select id,status,lease_holder is not null,length(checkpoint),length(result) from web_tasks order by rowid"
        ).fetchall()


def main():
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.sqlite"
        with closing(store.create(path, time.time())) as db:
            state.set_config(
                db, {"enabled": True, "min_domain_interval": 0.0}, time.time()
            )
            orchestrator.submit(
                db, QUESTION, time.time(), mode="fact_verification", origin="console"
            )
        out = {"submitted": snapshot(path)}
        ctx = mp.get_context("spawn")
        child = ctx.Process(target=worker, args=(path, 9))
        child.start()
        try:
            timeout = time.monotonic() + 30
            while child.is_alive() and time.monotonic() < timeout:
                if snapshot(path)[0][1] == "reading":
                    time.sleep(0.3)
                    break
                time.sleep(0.06)
            out["at_interrupt"] = snapshot(path)
            assert out["at_interrupt"][0][1] == "reading"
        finally:
            if child.is_alive():
                child.kill()
            child.join(10)
        out["exit"] = child.exitcode
        out["after_exit"] = snapshot(path)
        next_worker = ctx.Process(target=worker, args=(path, 0))
        next_worker.start()
        next_worker.join(75)
        if next_worker.is_alive():
            next_worker.kill()
            next_worker.join()
        out["recovery_exit"] = next_worker.exitcode
        out["reopened"] = snapshot(path)
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            out["integrity"] = db.execute("pragma integrity_check").fetchone()[0]
            out["sources"] = db.execute("select count(*) from web_sources").fetchone()[
                0
            ]
            out["events"] = db.execute(
                "select kind,count(*) from web_events group by 1"
            ).fetchall()
        print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
