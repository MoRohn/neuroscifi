"""Synthetic timings and correctness checks. Run from repo root."""

import contextlib
import json
import math
import resource
import statistics
import sys
import tempfile
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest
from neuroscifi.dialogue import store, learn, long_context as mem
from neuroscifi.instance import store as instance
from behavior import T, DAY, ask

sys.path.insert(0, "tests/nervous")
from test_end_to_end import (
    Product,
    Scripted,
    call,
    test_web_a_loopback_form_is_filled_and_submitted as web_test,
)

clock = time.perf_counter


def stats(a):
    return dict(
        n=len(a),
        p50=round(statistics.median(a), 3),
        p95=round(sorted(a)[math.ceil(0.95 * len(a)) - 1], 3),
        max=round(max(a), 3),
    )


def measure(f, n=30):
    a = []
    cpu = time.process_time()
    for _ in range(n + 1):
        start = clock()
        f()
        a.append((clock() - start) * 1000)
    return dict(
        first=round(a[0], 3),
        **stats(a[1:]),
        cpu_per_ms=round(1000 * (time.process_time() - cpu) / (n + 1), 3),
    )


def footprint(db):
    return (
        db.execute("pragma page_count").fetchone()[0]
        * db.execute("pragma page_size").fetchone()[0]
    )


def populate(db, size):
    with instance.write(db):
        for i in range(size):
            msg = {
                0: "The amber lighthouse holds a book.",
                size - 1: "The cobalt orchard grows pears.",
            }.get(
                i,
                f"I left the numbered blue notebook {i} in the downstairs cupboard near the printer.",
            )
            store.add_turn(
                db,
                person="owner",
                thread="dh_" + "a" * 32,
                surface="console",
                said=msg,
                reply="Okay.",
                situation="casual",
                detail={},
                now=T - 2 * DAY + i,
            )


def history(db):
    older = store.turns(db, "owner", limit=400)
    expected = {}
    out = {}
    for label in ["baseline", "memo"]:
        cached = lru_cache(maxsize=4200)(mem.terms)
        with patch.object(mem, "terms", cached if label == "memo" else mem.terms):
            queries = ["amber lighthouse", "cobalt orchard", "purple cruise"]
            got = []
            full = {}

            def one():
                q = queries[len(got) % len(queries)]
                spans, mode = mem.history(
                    db, "owner", q, None, T - 3 * DAY, T, set(), older, 0.22
                )
                if label == "baseline":
                    full.setdefault(q, spans)
                else:
                    assert reference[q] == spans
                got.append((q, mode, [s["id"] for s in spans]))

            result = measure(one)
            if label == "baseline":
                reference = full
            for q, mode, ids in got:
                if label == "baseline":
                    expected[q] = ids
                else:
                    assert ids == expected[q]
            result["modes"] = dict(Counter(m for _, m, _ in got))
            result["hits"] = {
                q: sum(ids == [tid] for key, _, ids in got if key == q)
                for q, tid in zip(
                    queries,
                    [
                        db.execute(
                            "select id from dialogue_turns order by at "
                            + order
                            + " limit 1"
                        ).fetchone()[0]
                        for order in ["asc", "desc"]
                    ],
                )
            }
            result["false"] = sum(bool(ids) for key, _, ids in got if key == queries[2])
            tid = expected[queries[1]][0]

            def get(skip=()):
                return mem.history(
                    db,
                    "owner",
                    queries[1],
                    None,
                    T - 3 * DAY,
                    T,
                    set(skip),
                    older,
                    0.22,
                )[0]

            assert not get([tid])
            with instance.write(db):
                db.execute("update dialogue_turns set said='gone' where id=?", (tid,))
                assert not get()
                db.execute(
                    "update dialogue_turns set said='The cobalt orchard grows pears.' where id=?",
                    (tid,),
                )
            assert get()[0]["id"] == tid
            out[label] = result
        cached.cache_clear()
    return out


def foreground(db, long, n=30):
    calls = []
    first = []
    failures = []
    from behavior import turn

    def one():
        start = clock()
        shown = []
        try:
            reply, prompt = ask(
                db,
                "good evening",
                T + len(calls) + len(failures),
                long=long,
                on_said=lambda txt: shown.append(clock()),
            )
        except turn.Unanswered as e:
            failures.append(str(e))
            return
        first.append(((shown or [clock()])[0] - start) * 1000)
        assert reply["said"]
        last = store.turns(db, "owner", limit=1)[0]["detail"]
        calls.append((last["drafts"], last["shown_early"], len(prompt)))

    result = measure(one, n)
    return result | dict(
        first_text=stats(first[1:]),
        failures=dict(Counter(failures)),
        drafts=sum(t[0] for t in calls),
        early=sum(t[1] for t in calls),
        median_json_chars=statistics.median(t[2] for t in calls),
    )


def interference(root, mixed):
    path = root / ("mixed" if mixed else "solo")
    db = instance.create(path, T - 3 * DAY)
    populate(db, 1000)
    db.close()
    stop = threading.Event()
    ready = threading.Event()

    def background():
        with contextlib.closing(instance.connect(path)) as conn:
            a = []
            while not stop.is_set():
                start = clock()
                learn.consolidate(conn, T)
                a.append((clock() - start) * 1000)
                ready.set()
                stop.wait(0.01)
            return stats(a)

    with (
        ThreadPoolExecutor(1) as pool,
        contextlib.closing(instance.connect(path)) as db,
    ):
        if mixed:
            job = pool.submit(background)
            assert ready.wait(10)
        try:
            out = foreground(db, True, 60)
        finally:
            stop.set()
        if mixed:
            out["passes"] = job.result()
        return out


def concurrent(root):
    from behavior import turn, Long

    path = root / "multi"
    db = instance.create(path, T)
    populate(db, 1000)
    barrier = threading.Barrier(4, timeout=20)

    def client(i):
        a = []
        errors = []
        with contextlib.closing(instance.connect(path)) as conn:
            for j in range(20):
                barrier.wait()
                start = clock()
                try:
                    turn.answer(
                        conn, "good evening", T + j, gateway=Long(), request=f"{i}-{j}"
                    )
                except Exception as e:
                    errors.append(type(e).__name__)
                a.append(1000 * (clock() - start))
        return a, errors

    with patch.dict("os.environ", NSF_LONG_CONTEXT="1"), ThreadPoolExecutor(4) as pool:
        run = list(pool.map(client, range(4)))
    result = stats([x for a, _ in run for x in a])
    result["errors"] = dict(Counter(x for _, errs in run for x in errs))
    result["stored"] = db.execute(
        "select count(*) from dialogue_turns where request is not null"
    ).fetchone()[0]
    db.close()
    return result


def tools(root):
    results = []

    def one():
        folder = root / f"task{len(results)}"
        folder.mkdir()
        with pytest.MonkeyPatch.context() as mp, contextlib.redirect_stdout(StringIO()):
            p = Product(folder, mp)
            p.grant_workspace()
            model = Scripted(
                {"goal": [{"p": "moved", "from": "notes.txt", "to": "ideas.txt"}]},
                [
                    [call("move_file", **{"from": "notes.txt", "to": "ideas.txt"})],
                    [call("done", outcome="completed", say="Renamed.")],
                ],
            )
            start = clock()
            task = p.submit()
            queued = clock()
            out = p.work(model)
            finished = clock()
            assert task["status"] == "queued"
            action = out["result"]["action"]
            if action["outcome"] == "verified":
                assert (p.ws / "ideas.txt").read_text() == "hello" and not (
                    p.ws / "notes.txt"
                ).exists()
            else:
                assert (
                    action["reason"] == "sandbox_unavailable"
                    and (p.ws / "notes.txt").read_text() == "hello"
                )
                assert not (p.ws / "ideas.txt").exists()
            results.append(
                (
                    (queued - start) * 1000,
                    (finished - start) * 1000,
                    len(model.requests),
                    action["steps"],
                    action["outcome"],
                )
            )
            p.db.close()

    measure(one, 20)
    return dict(
        first=results[0],
        queue=stats([a[0] for a in results[1:]]),
        complete=stats([a[1] for a in results[1:]]),
        requests_steps=sorted(set(a[2:] for a in results)),
    )


def web(root):
    rows = []
    for i in range(11):
        folder = root / f"web{i}"
        folder.mkdir()
        with pytest.MonkeyPatch.context() as mp, contextlib.redirect_stdout(StringIO()):
            p = Product(folder, mp)
            work = p.work

            def track(model):
                start = clock()
                out = work(model)
                elapsed = (clock() - start) * 1000
                rows.append(
                    (elapsed, len(model.requests), out["result"]["action"]["outcome"])
                )
                return out

            p.work = track
            web_test(p, mp)
            p.db.close()
    return dict(
        first=rows[0],
        work=stats([r[0] for r in rows[1:]]),
        calls_outcome=sorted(set(r[1:] for r in rows)),
    )


def main(root):
    result = {}
    for size in [0, 100, 1000, 4000, 5000]:
        start = clock()
        db = instance.create(root / str(size), T - 3 * DAY)
        row = dict(create_ms=round(1000 * (clock() - start), 3))
        populate(db, size)
        row["bytes"] = footprint(db)
        if size:
            row["history"] = history(db)
        if size in (0, 1000, 4000):
            row["dialogue"] = foreground(db, bool(size))
            row["after_bytes"] = footprint(db)
        db.close()
        result[size] = row
    result["parallel"] = concurrent(root)
    result["solo"] = interference(root, False)
    result["mixed"] = interference(root, True)
    result["files"] = tools(root)
    result["web"] = web(root)
    result["peak_rss"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        main(Path(folder))
