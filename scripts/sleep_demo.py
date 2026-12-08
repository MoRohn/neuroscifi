#!/usr/bin/env python3
"""The recorded demonstration that a sleep cycle really runs end to end (sleep package S1-D; spec sections 5 to 7).

  cd "$REPO" && PYTHONPATH=src python scripts/sleep_demo.py                  both parts; writes
                                                                             docs/quality/evidence/sleep_demo.json
  cd "$REPO" && PYTHONPATH=src python scripts/sleep_demo.py --part 1 --quick --out /tmp/x.json
                                                                             Part 1 only, fewer measurement cycles
                                                                             (tests/sleep/test_sleep_demo.py)

Part 1: an injected clock, through the REAL timer pass (webcortex.scheduler.tick(queue=True), whose first step is
sleep.cycle.advance, which runs the real phases A to F), on scratch individuals in a temporary folder. Simulated, and
said so in the record: the background gate (resources.policy.background_gate, always "allowed"), curiosity's ranking
(fixed to the scratch individual's own knowledge items), the research worker's heartbeat ("running"), and the research
worker itself: no task is run; the script ends sleep's research tasks the way tests/sleep/sleep_testkit.py's finish()
does (it writes the task's status and an empty consolidation), so no connection is made and no model is called.
Real: the timer pass, the lifecycle, the lease, the step ledger, the phases, the agenda, the snapshot, the wake report,
the `nsf sleep` commands (cli.main in this process, with the commands' clock set to the injected one), and the
processes of checks 4, 5 and 9 (real child processes; SIGKILL is real).

Part 2: the real clock and the real `nsf start` on a scratch individual (`nsf init`), with a scratch HOME, data folder
and setup record under the scratch folder. The record names no service and no stack service (the record's own way of
leaving them out), so `nsf start` starts no research worker, console, Pocket bridge, search engine, model server or
voice container and opens no port; it runs its timer passes, and of them only the sleep pass (`nsf sleep tick`, every
15 minutes, the first 2 minutes after start) applies: the research timer pass is scheduled only with a research
service, and the idle pass only with an idle timeout. Web access stays off on that individual; the background gate,
the foreground signals and the clock are real.

Every number in the record is measured by this script in this run. A check that fails is recorded as failed and the
script exits 1.
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import datetime
import hashlib
import io
import json
import math
import os
from pathlib import Path
import platform
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

OUT = ROOT / "docs" / "quality" / "evidence" / "sleep_demo.json"
DAY = 86400.0
DAY0 = 1_799_971_200.0  # 2027-01-15 00:00 UTC: the injected clock's first day (Part 1)
ON_AT = (
    DAY0 + 22 * 3600.0
)  # sleep is turned on at 22:00, an hour before the default window opens
PASS = 900.0  # the timer pass's cadence (neuroscifi-webcortex-tick.timer, `nsf start`'s sleep pass)
NIGHT_PASSES = 29  # 23:00 to 06:00 every 15 minutes
GATE = {"allowed": True, "reason": None, "why": None, "level": "normal", "audio": False}
ORIGINAL_ENV = dict(os.environ)
MARKER_WAIT = 120.0
COOLDOWN_WORDS = "investigated autonomously"  # autonomy.admission's refusal for a subject inside its cooldown
PROMPT = "What is the melting point of tungsten?"  # the owner's question in check 3 (a scratch task, never run)


# ---- the record ------------------------------------------------------------------------------------------------------


def _git(*args) -> str | None:
    """git in the checkout, with the environment the script was started with (never a scratch HOME)."""
    try:
        return subprocess.run(
            ["git", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
            env=ORIGINAL_ENV,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def tree(out: Path) -> dict:
    """The commit the run is made on and whether the tree differs from it (the record being written excluded)."""
    status = _git("status", "--porcelain") or ""
    try:
        mine = str(out.resolve().relative_to(ROOT))
    except ValueError:
        mine = None
    dirty = [line[3:] for line in status.splitlines() if line[3:] != mine]
    return {"commit": _git("rev-parse", "HEAD"), "dirty": bool(dirty)}


def host() -> dict:
    """The host in generic words: no host name, no user name, no path."""
    mem = None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                mem = round(int(line.split()[1]) / 1024**2)
    except OSError:
        pass
    return {
        "class": f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPU threads"
        + (f", {mem} GiB memory" if mem else ""),
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
    }


class Record:
    """The checks of one part: each with its name, pass / fail, the conditions it was judged on (each held or not)
    and the facts measured."""

    def __init__(self):
        self.checks = []
        self.conditions = None

    def expect(self, conditions: dict) -> tuple[bool, str | None]:
        """expect(), the conditions kept for the next check added."""
        self.conditions = {name: bool(held) for name, held in conditions.items()}
        return expect(conditions)

    def add(self, name, passed, facts, *, why=None):
        entry = {"name": name, "passed": bool(passed)}
        if self.conditions is not None:
            entry["conditions"] = self.conditions
            self.conditions = None
        entry["facts"] = facts
        if not passed and why:
            entry["failed_because"] = why
        self.checks.append(entry)
        print(
            f"  {'pass' if passed else 'FAIL'}  {name}"
            + ("" if passed or not why else f": {why}"),
            flush=True,
        )
        return entry


def expect(conditions: dict) -> tuple[bool, str | None]:
    """All named conditions hold: (True, None); else (False, the names of those that do not)."""
    failed = [name for name, held in conditions.items() if not held]
    return not failed, ("; ".join(failed) or None)


def pct(values, q) -> float | None:
    """The q-th percentile (nearest rank) of `values`."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, min(len(ordered) - 1, math.ceil(q / 100 * len(ordered)) - 1))]


def spread_ms(seconds) -> dict:
    return {
        "n": len(seconds),
        "p50_ms": _ms(pct(seconds, 50)),
        "p95_ms": _ms(pct(seconds, 95)),
        "max_ms": _ms(max(seconds) if seconds else None),
    }


def _ms(value):
    return None if value is None else round(1000.0 * value, 3)


def iso(instant) -> str:
    return datetime.datetime.fromtimestamp(instant, datetime.timezone.utc).isoformat(
        timespec="seconds"
    )


# ---- Part 1: what is simulated ----------------------------------------------------------------------------------------


def simulate(kids):
    """The stand-ins of Part 1 (see the module docstring), in this process. Returns the ranking list (mutable)."""
    from neuroscifi.resources import policy
    from neuroscifi.webcortex import curiosity, scheduler

    ranked = ranking(*kids)
    policy.background_gate = lambda *a, **k: dict(GATE)
    curiosity.rank = lambda db, now, limit=10: [dict(r) for r in ranked]
    scheduler.worker_status = lambda *a, **k: {"running": True, "beat_at": None}
    return ranked


def ranking(*kids):
    """What curiosity.rank returns: the knowledge items `kids`, each stale (the test kit's ranking)."""
    return [
        {
            "excluded": False,
            "kind": "stale",
            "mode": "fact_verification",
            "reason": "stale",
            "info_gain": 0.9,
            "target": {
                "knowledge_id": k,
                "key": f"ostra basin {k}",
                "statement": statement(k),
            },
        }
        for k in kids
    ]


def statement(kid):
    return f"The Ostra basin {kid} covers 9,400 square kilometres of lowland."


def individual(path, kids=(3, 4, 5), *, sleep=True, web=True):
    """A scratch individual: created a day before ON_AT, web access and research on its own on (the owner's recorded
    enable), the knowledge items `kids`, and sleep turned on with `nsf sleep config --on --zone UTC` (the default
    window 23:00 to 06:00, the default intensity)."""
    from neuroscifi.instance import store
    from neuroscifi.webcortex import autonomy, state

    db = store.create(str(path), ON_AT - DAY)
    if web:
        state.set_config(db, {"enabled": True}, ON_AT - 3600)
        autonomy.enable(db, ON_AT - 3600)
    for kid in kids:
        knowledge(db, kid)
    if sleep:
        rc, lines = nsf(path, ON_AT, "sleep", "config", "--on", "--zone", "UTC")
        assert rc == 0, lines
    return db


def knowledge(db, kid, at=ON_AT - 7200):
    from neuroscifi.instance import store

    with store.write(db):
        db.execute(
            "INSERT INTO web_knowledge(id, key, version, statement, status, confidence, uncertainty, "
            "freshness_class, first_verified_at, last_verified_at, created_at, updated_at) "
            "VALUES(?, ?, 1, ?, 'accepted', 0.5, 0.5, 'stable', ?, ?, ?, ?)",
            (kid, f"ostra basin {kid}", statement(kid), at, at, at, at),
        )


def nsf(path, now, *args) -> tuple[int, list[str]]:
    """`nsf <args> --db path` in this process, the sleep commands' clock set to `now`: (exit code, lines printed)."""
    from neuroscifi import cli
    from neuroscifi.sleep import cli as sleep_cli

    sleep_cli._now = lambda: now
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = cli.main([*args, "--db", str(path)])
        except SystemExit as stop:
            rc = stop.code
    return rc, (out.getvalue() + err.getvalue()).splitlines()


def tick(db, now) -> dict:
    """One real timer pass; its sleep record ({"action": "off"} when it has none)."""
    from neuroscifi.webcortex import scheduler

    report = scheduler.tick(db, now, None, queue=True)
    return report.get("sleep") or {
        "action": "off",
        "skipped": [s for s in report["skipped"] if s.get("what") == "sleep"],
    }


def night_start(day) -> float:
    return DAY0 + day * DAY + 23 * 3600.0


def finish(db, task_id, status="completed", consolidation=None):
    """A research task ends, as the test kit's finish() writes it (the research worker's stand-in)."""
    from neuroscifi.instance import store

    with store.write(db):
        db.execute(
            "UPDATE web_tasks SET status=?, result=? WHERE id=?",
            (status, json.dumps({"consolidation": consolidation or {}}), task_id),
        )


def queued(db) -> list[str]:
    return [
        r[0]
        for r in db.execute(
            "SELECT id FROM web_tasks WHERE status='queued' ORDER BY created_at, rowid"
        )
    ]


def finish_all(db, keep=()):
    for task_id in queued(db):
        if task_id not in keep:
            finish(db, task_id)


def cycles(db) -> list[dict]:
    from neuroscifi.sleep import cycle

    return list(reversed(cycle.history(db, 1000)))


def linked(db, cycle_id) -> list[str]:
    return [
        r[0]
        for r in db.execute(
            "SELECT task_id FROM sleep_agenda WHERE last_cycle=? AND task_id IS NOT NULL",
            (cycle_id,),
        )
    ]


def step_rows(db, cycle_id) -> list[tuple]:
    return db.execute(
        "SELECT phase, step, state, reason, tries FROM sleep_steps WHERE cycle_id=? ORDER BY "
        "started_at, rowid",
        (cycle_id,),
    ).fetchall()


def duplicates(db) -> int:
    """Step rows that are a second row of one (cycle, phase, step)."""
    return db.execute(
        "SELECT coalesce(sum(n - 1), 0) FROM (SELECT count(*) n FROM sleep_steps GROUP BY cycle_id, "
        "phase, step)"
    ).fetchone()[0]


def tag_tasks(db, tag) -> int:
    return db.execute(
        "SELECT count(*) FROM web_events WHERE kind='submitted' AND json_extract(detail,'$.request')=?",
        (tag,),
    ).fetchone()[0]


def decisions(db) -> list[tuple]:
    """(created_at, subject key, path) of every autonomy decision that queued a task, oldest first."""
    out = []
    for at, detail in db.execute(
        "SELECT created_at, detail FROM web_events WHERE kind='decision' AND task_id IS NOT "
        "NULL ORDER BY created_at, id"
    ):
        inputs = json.loads(detail).get("autonomy")
        if isinstance(inputs, dict) and inputs.get("key"):
            out.append((at, inputs["key"], (inputs.get("admission") or {}).get("path")))
    return out


def wake_phases(db, cycle_id) -> dict:
    from neuroscifi.sleep import report

    found = report.of(db, cycle_id)
    return (found or {}).get("wake", {}) and found["wake"]["phases"]


def run_until_closed(
    db, day, *, first=0, before=None, limit=NIGHT_PASSES
) -> list[dict]:
    """Passes of night `day` from pass `first` until the cycle closed (and one pass more), `before(n, t)` called before
    pass n. The passes' sleep records."""
    out = []
    for n in range(first, limit):
        t = night_start(day) + n * PASS
        if before is not None:
            before(n, t)
        out.append(tick(db, t) | {"t": t})
        if out[-1].get("state") in ("completed", "cancelled"):
            out.append(tick(db, t + PASS) | {"t": t + PASS})
            break
    return out


def no_model_call(path) -> bool:
    from neuroscifi.inference.ledger import ledger_path

    return not ledger_path(path).exists()


def child(args, *more) -> list[str]:
    return [sys.executable, str(Path(__file__).resolve()), "--child", *args, *more]


def wait_marker(marker: Path, proc) -> dict | None:
    deadline = time.monotonic() + MARKER_WAIT
    while time.monotonic() < deadline:
        if marker.exists():
            text = marker.read_text()
            if text.endswith("\n"):
                return json.loads(text)
        if proc.poll() is not None:
            return None
        time.sleep(0.02)
    return None


# ---- Part 1: the checks -----------------------------------------------------------------------------------------------


def check_scheduled(rec, work):
    """1. A scheduled cycle opens by itself in the default window, runs phases A to F, writes the day's snapshot and
    the wake report, and closes; `nsf sleep report` prints it."""
    from neuroscifi.sleep import report, snapshot

    path = work / "c1.sqlite"
    db = individual(path, kids=(3, 4))
    simulate((3, 4))
    # 22:45: no window yet. Asked through `nsf sleep tick` (the pass `nsf start` runs): the timer pass would also run
    # its own curiosity, which would take subjects 3 and 4 before the window and leave the cycle nothing to research
    rc_tick, tick_lines = nsf(path, night_start(0) - PASS, "sleep", "tick", "--json")
    before = (
        json.loads("\n".join(tick_lines))
        if rc_tick == 0
        else {"action": "error", "lines": tick_lines}
    )
    passes = run_until_closed(
        db, 0, before=lambda n, t: finish_all(db) if n == 1 else None
    )
    rows = cycles(db)
    row = rows[0] if rows else None
    wake = report.of(db, row["id"]) if row else None
    phases = (wake or {}).get("wake") and wake["wake"]["phases"]
    snap = snapshot.get(db, snapshot.day_of(db, row)) if row else None
    rc, lines = nsf(path, passes[-1]["t"] + 60, "sleep", "report")
    rc_status, status_lines = nsf(path, passes[-1]["t"] + 60, "sleep", "status")
    ok, why = rec.expect(
        {
            "no cycle before the window": before.get("action") == "no_window"
            and len(rows) == 1,
            "the cycle researched (phase C submitted)": row is not None
            and row["spent"]["tasks"] > 0,
            "the first pass in the window opened it": passes[0]["action"] == "worked"
            and row is not None
            and row["opened_at"] == night_start(0),
            "opened by the schedule, no command": row is not None
            and row["trigger"] == "schedule"
            and not row["report"].get("opened_by"),
            "completed": row is not None and row["state"] == "completed",
            "every phase A to F ran, none failed": bool(phases)
            and all(
                phases[p]["done"] > 0 and phases[p]["failed"] == 0
                for p in (
                    "reflect",
                    "consolidate",
                    "discover",
                    "synthesise",
                    "improve",
                    "close",
                )
            ),
            "the day's snapshot is written": snap is not None
            and snap["cycle"] == row["id"],
            "the wake report is written": bool(
                wake and wake["wake"] and wake["wake"]["lines"]
            ),
            "nsf sleep report prints it": rc == 0
            and row is not None
            and row["id"] in lines[0],
            "no model call": no_model_call(path)
            and row is not None
            and row["spent"]["model_calls"] == 0,
            "one row, no duplicate step row": duplicates(db) == 0,
        }
    )
    rec.add(
        "scheduled_cycle",
        ok,
        {
            "window": "23:00-06:00 UTC (the default window; zone UTC)",
            "passes": [
                {
                    "at": iso(p["t"]),
                    "via": via,
                    "action": p.get("action"),
                    "state": p.get("state"),
                    "reason": p.get("reason"),
                    "steps": len(p.get("steps", [])),
                }
                for via, p in [
                    ("nsf sleep tick", before | {"t": night_start(0) - PASS})
                ]
                + [("the timer pass", p) for p in passes]
            ],
            "cycle": None
            if row is None
            else {
                "trigger": row["trigger"],
                "state": row["state"],
                "close_reason": row["close_reason"],
                "opened_at": iso(row["opened_at"]),
                "closed_at": iso(row["closed_at"]),
                "spent": row["spent"],
                "step_rows": len(step_rows(db, row["id"])),
            },
            "phases": phases,
            "snapshot_day": snap and snap["day"],
            "research_tasks": len(linked(db, row["id"])) if row else 0,
            "nsf_sleep_report": {"exit": rc, "lines": lines},
            "nsf_sleep_status": {"exit": rc_status, "lines": status_lines},
            "inference_ledger_exists": not no_model_call(path),
        },
        why=why,
    )
    db.close()


def check_continuity(rec, work):
    """2. Three nights keep one agenda: an item deferred the first night is offered again through admission; nothing
    is asked twice inside the cooldown; parents are kept."""
    from neuroscifi.instance import store
    from neuroscifi.sleep import agenda
    from neuroscifi.webcortex import autonomy

    path = work / "c2.sqlite"
    db = individual(path, kids=(3, 4, 5))
    ranked = simulate((3, 4))
    from neuroscifi.webcortex import scheduler

    keep = set()
    refused_by_cooldown, tick_cooldown, after_night = {}, 0, {}

    def task_of(k):
        return db.execute(
            "SELECT task_id FROM sleep_agenda WHERE ref=?", (f"knowledge:{k}",)
        ).fetchone()[0]

    def night0(
        n, t
    ):  # the worker: subject 3's task ends; 4's never ends (its item is deferred at the cycle's end)
        if n == 1:
            keep.add(task_of(4))
            ranked[:] = ranking(
                3, 4, 5
            )  # from 23:15 the ranking also holds 5: the timer's curiosity may take it
        if n >= 1:
            finish_all(db, keep)

    def night1(
        n, t
    ):  # the worker: subject 3's task ends contested, with a hypothesis it staged (phase D's input)
        if n == 1:
            with store.write(db):
                db.execute(
                    "INSERT INTO web_hypotheses(id, key, statement, origin, status, task_id, created_at, "
                    "updated_at) VALUES(1, 'h1', 'a staged hypothesis', 'gap', 'open', ?, ?, ?)",
                    (task_of(3), t, t),
                )
            finish(db, task_of(3), consolidation={"contested": [3]})
        if n >= 1:
            finish_all(db, keep)

    for day in range(3):
        before = {0: night0, 1: night1}.get(day, lambda n, t: finish_all(db, keep))
        probe = autonomy.admission(db, night_start(day), path="sleep")
        refused_by_cooldown[day] = sorted(
            {
                r.get("key")
                for r in probe["refused"]
                if COOLDOWN_WORDS in str(r.get("reason", ""))
            }
            - {None}
        )
        for n in range(NIGHT_PASSES):
            t = night_start(day) + n * PASS
            before(n, t)
            rep = scheduler.tick(db, t, None, queue=True)
            tick_cooldown += sum(
                1 for s in rep["skipped"] if COOLDOWN_WORDS in str(s.get("reason", ""))
            )
        after_night[day] = {
            i["ref"]: (i["id"], i["status"], i["attempts"]) for i in agenda.listing(db)
        }
    rows = [c for c in cycles(db) if c["state"] != "missed"]
    items = {i["ref"]: i for i in agenda.listing(db)}
    asked = decisions(db)
    gaps = {}
    for at, key, _ in asked:
        gaps.setdefault(key, []).append(at)
    cooldown = float(autonomy.policy(db)["cooldown"])
    inside = {
        k: [round(b - a, 3) for a, b in zip(v, v[1:]) if b - a < cooldown]
        for k, v in gaps.items()
    }
    four = [(at, p) for at, k, p in asked if k == "ostra basin 4"]
    item4 = after_night[0].get("knowledge:4")
    ok, why = rec.expect(
        {
            "three cycles, all completed": len(rows) == 3
            and all(c["state"] == "completed" for c in rows),
            "one agenda item per subject": tuple(
                db.execute(
                    "SELECT count(*), count(DISTINCT subject_digest) FROM sleep_agenda"
                ).fetchone()
            )
            == (len(items), len(items)),
            "subject 4 was deferred after the first night": item4 is not None
            and item4[1] == "deferred",
            "subject 4 was offered again through admission after the first night": len(
                four
            )
            >= 2
            and all(p in ("sleep", "tick", "idle") for _, p in four[1:]),
            "subject 4 kept its one agenda item": item4 is not None
            and items["knowledge:4"]["id"] == item4[0],
            "nothing asked twice inside the cooldown (every path)": not any(
                inside.values()
            ),
            "the follow-up written the second night keeps its parent the third": items.get(
                "hypothesis:1", {}
            ).get("parent")
            == (items.get("knowledge:3") or {}).get("id")
            is not None
            and after_night[1].get("hypothesis:1") is not None,
        }
    )
    shortest = min(
        (b - a for v in gaps.values() for a, b in zip(v, v[1:])), default=None
    )
    observation = None
    if shortest is not None and 0 <= shortest - cooldown < 1.0:
        observation = (
            f"continuity: a subject sleep asked one night was asked again by sleep the next night "
            f"{round(1000 * (shortest - cooldown), 3)} ms after its cooldown ended: with the default 24-hour "
            "cooldown and a daily window, whether a subject is asked on two nights in a row is decided by "
            "how far into its pass each night's submission falls (see "
            "refused_for_cooldown_by_sleeps_admission_at_each_nights_first_pass: the same admission asked at "
            "the pass's own instant)"
        )
    rec.add(
        "continuity_three_nights",
        ok,
        {
            "observation": observation,
            "cooldown_seconds": cooldown,
            "cycles": [
                {
                    "night": i,
                    "close_reason": c["close_reason"],
                    "research_tasks": c["spent"]["tasks"],
                    "opened_at": iso(c["opened_at"]),
                    "closed_at": iso(c["closed_at"]),
                }
                for i, c in enumerate(rows)
            ],
            "asked": [
                {"at": iso(at), "subject": key, "path": p} for at, key, p in asked
            ],
            "shortest_gap_between_two_asks_of_one_subject_s": shortest,
            "asks_inside_the_cooldown": {k: v for k, v in inside.items() if v},
            "refused_for_cooldown_by_sleeps_admission_at_each_nights_first_pass": refused_by_cooldown,
            "refused_for_cooldown_by_the_timers_curiosity": tick_cooldown,
            "agenda": {
                ref: {
                    "status": i["status"],
                    "attempts": i["attempts"],
                    "parent": i["parent"] and "set",
                }
                for ref, i in sorted(items.items())
            },
            "agenda_after_each_night": {
                day: {
                    ref: {"status": s, "attempts": n}
                    for ref, (_, s, n) in sorted(v.items())
                }
                for day, v in after_night.items()
            },
            "subject_4_asked_after_the_first_night": [
                {"at": iso(at), "path": p} for at, p in four[1:]
            ],
        },
        why=why,
    )
    db.close()


def check_interruption(rec, work):
    """3. An owner task arrives while a slice is in a step: the cycle yields at the next step boundary, the owner's
    task is claimed first, and the cycle resumes and closes."""
    from neuroscifi.instance import store
    from neuroscifi.sleep import cycle
    from neuroscifi.webcortex import orchestrator, scheduler

    path = work / "c3.sqlite"
    db = individual(path, kids=(3, 4))
    simulate((3, 4))
    owner = {}
    target = ("discover", "submit.3")
    cycle.plan()  # the phases register their steps when imported
    original = list(cycle.WORK)

    def arrive(ctx, run):
        other = store.connect(str(path))
        began = time.perf_counter()
        task = orchestrator.submit(
            other, PROMPT, ctx.now, origin="cli", mode="fact_verification"
        )
        owner.update(id=task["id"], submit_s=time.perf_counter() - began, at=ctx.now)
        other.close()
        return run(ctx)

    for i, s in enumerate(cycle.WORK):
        if (s.phase, s.step) == target:
            cycle.WORK[i] = dataclasses.replace(
                s, run=lambda ctx, run=s.run: arrive(ctx, run)
            )
    try:
        first = tick(db, night_start(0))
    finally:
        cycle.WORK[:] = original
    row = cycles(db)[0]
    after = [s["step"] for s in first.get("steps", [])]
    ran_after = (
        after[after.index("discover.submit.3") + 1 :]
        if "discover.submit.3" in after
        else None
    )
    sleep_tasks = linked(db, row["id"])
    sleep_tasks_after_owner = (
        db.execute(
            f"SELECT count(*) FROM web_tasks WHERE id IN ({','.join('?' * len(sleep_tasks))}) AND created_at > ?",
            (*sleep_tasks, owner.get("at", 0)),
        ).fetchone()[0]
        if sleep_tasks
        else 0
    )
    claimed = scheduler.claim_next(db, "demo-worker", night_start(0) + 60)
    finish(db, owner["id"])
    yielded = cycle.get(db, row["id"])
    later = run_until_closed(
        db, 0, first=1, before=lambda n, t: finish_all(db) if n >= 2 else None
    )
    final = cycle.get(db, row["id"])
    ok, why = rec.expect(
        {
            "the owner's task arrived inside a step": bool(owner),
            "the cycle yielded at the next step boundary": first.get("state")
            == "yielding"
            and first.get("reason") == "owner_task"
            and ran_after == [],
            "no sleep task was queued after the owner's": sleep_tasks_after_owner == 0,
            "the owner's task was claimed first, before sleep's older tasks": claimed
            is not None
            and claimed[0] == owner.get("id")
            and len(sleep_tasks) > 0,
            "it resumed after": any(
                p.get("state") == "running" or p.get("steps") for p in later
            ),
            "and still closed": final["state"] == "completed",
        }
    )
    rec.add(
        "interruption_by_the_owner",
        ok,
        {
            "owner_task_arrived_during_step": ".".join(target),
            "owner_submit_wall_ms": _ms(owner.get("submit_s")),
            "first_pass": {
                "state": first.get("state"),
                "reason": first.get("reason"),
                "steps_run": len(after),
                "steps_after_the_arrival": ran_after,
            },
            "state_between_passes": yielded["state"],
            "yield_reason_recorded": yielded["report"].get("yielding"),
            "sleep_tasks_queued_before_the_owners": len(sleep_tasks),
            "first_task_the_worker_claims": "the owner's"
            if claimed and claimed[0] == owner.get("id")
            else "another",
            "later_passes": [
                {
                    "at": iso(p["t"]),
                    "action": p["action"],
                    "state": p.get("state"),
                    "reason": p.get("reason"),
                    "steps": len(p.get("steps", [])),
                }
                for p in later
            ],
            "close_reason": final["close_reason"],
        },
        why=why,
    )
    db.close()


def check_kill(rec, work):
    """4. A real child process running a slice is killed with SIGKILL at a step boundary and in the middle of a step;
    the next pass takes the lease over and finishes with no second step row and no second task."""
    from neuroscifi.sleep import cycle

    facts, good = {}, {}
    for where, step in (
        ("boundary", "discover.submit.1"),
        ("middle", "discover.submit.2"),
    ):
        path = work / f"c4{where[0]}.sqlite"
        db = individual(path, kids=(3, 4))
        db.close()
        marker = work / f"c4{where[0]}.marker"
        proc = subprocess.Popen(
            child(
                [
                    "kill",
                    "--db",
                    str(path),
                    "--at",
                    repr(night_start(0)),
                    "--kids",
                    "3,4",
                    "--where",
                    where,
                    "--step",
                    step,
                    "--marker",
                    str(marker),
                ]
            ),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        seen = wait_marker(marker, proc)
        if seen is None:
            proc.kill()
            err = proc.communicate()[1]
            good[where] = False
            facts[where] = {
                "error": "the child never reached the step",
                "stderr_tail": err[-400:],
            }
            continue
        os.kill(proc.pid, signal.SIGKILL)
        proc.communicate()
        from neuroscifi.instance import store

        db = store.connect(str(path))
        simulate((3, 4))
        row = cycles(db)[0]
        phase, name = step.split(".", 1)
        held = row["holder"].split(":")[1:2] == [str(proc.pid)]
        at_kill = db.execute(
            "SELECT state, tries FROM sleep_steps WHERE cycle_id=? AND phase=? AND step=?",
            (row["id"], phase, name),
        ).fetchone()
        tasks_at_kill = (
            len(linked(db, row["id"]))
            + db.execute(
                "SELECT count(*) FROM web_tasks WHERE id NOT IN (SELECT task_id FROM sleep_agenda WHERE task_id IS NOT "
                "NULL)"
            ).fetchone()[0]
        )
        resume = tick(db, night_start(0) + PASS)
        taken = cycle.get(db, row["id"])
        later = run_until_closed(db, 0, first=2, before=lambda n, t: finish_all(db))
        final = cycle.get(db, row["id"])
        tag = f"{row['id']}:{name}"
        rows_of_step = db.execute(
            "SELECT count(*), max(tries), group_concat(state) FROM sleep_steps WHERE "
            "cycle_id=? AND phase=? AND step=?",
            (row["id"], phase, name),
        ).fetchone()
        all_tasks = db.execute("SELECT count(*) FROM web_tasks").fetchone()[0]
        per_tag = [tag_tasks(db, f"{row['id']}:submit.{k}") for k in range(1, 13)]
        good[where] = all(
            [
                held,
                row["state"] == "running",
                at_kill == (("done", 1) if where == "boundary" else ("started", 1)),
                resume["action"] == "worked",
                taken["report"].get("taken_over_at") is not None,
                final["state"] == "completed",
                duplicates(db) == 0,
                rows_of_step[0] == 1,
                tag_tasks(db, tag) == 1,
                max(per_tag) == 1,
                all_tasks == len(set(linked(db, row["id"]))),
            ]
        )
        facts[where] = {
            "killed_pid_held_the_lease": held,
            "child_stopped_after": seen.get("after"),
            "state_at_kill": row["state"],
            "the_steps_row_at_kill": list(at_kill) if at_kill else None,
            "tasks_at_kill": tasks_at_kill,
            "next_pass": {
                "action": resume["action"],
                "state": resume.get("state"),
                "reason": resume.get("reason"),
                "steps": len(resume.get("steps", [])),
                "taken_over": taken["report"].get("taken_over_at") is not None,
            },
            "the_steps_rows_after": {
                "rows": rows_of_step[0],
                "tries": rows_of_step[1],
                "state": rows_of_step[2],
            },
            "tasks_carrying_the_steps_tag": tag_tasks(db, tag),
            "tasks_after": all_tasks,
            "tasks_per_submit_step_tag_max": max(per_tag),
            "second_step_rows_in_the_cycle": duplicates(db),
            "final": {"state": final["state"], "close_reason": final["close_reason"]},
            "passes_to_close": 1 + len(later),
        }
        db.close()
    ok, why = rec.expect(
        {
            f"killed at a step {k}: taken over and finished once": v
            for k, v in good.items()
        }
        | {
            # each child reached its step and was held there when it was killed
            "both kills ran": [f.get("child_stopped_after") for f in facts.values()]
            == [
                "discover.submit.1 done",
                "discover.submit.2 effect, before its done row",
            ]
        }
    )
    rec.add("kill_and_restart", ok, facts, why=why)


def check_starters(rec, work):
    """5. Two real processes call the timer pass at the same instant: one cycle, one row for the window."""
    path = work / "c5.sqlite"
    db = individual(path, kids=(3, 4))
    db.close()
    go = time.time() + 6.0
    procs = [
        subprocess.Popen(
            child(
                [
                    "tick",
                    "--db",
                    str(path),
                    "--at",
                    repr(night_start(0)),
                    "--kids",
                    "3,4",
                    "--go",
                    repr(go),
                ]
            ),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for _ in range(2)
    ]
    outs = [p.communicate(timeout=180) for p in procs]
    said = []
    for (out, err), p in zip(outs, procs):
        try:
            said.append(json.loads(out.strip().splitlines()[-1]))
        except (ValueError, IndexError):
            said.append({"error": err[-400:], "exit": p.returncode})
    from neuroscifi.instance import store

    db = store.connect(str(path))
    windows = db.execute(
        "SELECT count(*), count(DISTINCT window_start) FROM sleep_cycles"
    ).fetchone()
    actions = sorted(s.get("sleep", {}).get("action", "error") for s in said)
    starts = [s.get("started") for s in said if s.get("started")]
    ok, why = rec.expect(
        {
            "both processes ran the pass": len(starts) == 2,
            "exactly one worked": actions.count("worked") == 1,
            "one cycle, one row for the window": tuple(windows) == (1, 1),
            "no second step row": duplicates(db) == 0,
        }
    )
    rec.add(
        "two_starters_at_once",
        ok,
        {
            "actions": actions,
            "reasons": sorted(str(s.get("sleep", {}).get("reason")) for s in said),
            "start_skew_ms": _ms(abs(starts[0] - starts[1]))
            if len(starts) == 2
            else None,
            "cycle_rows": windows[0],
            "windows": windows[1],
        },
        why=why,
    )
    db.close()


def check_quiet(rec, work):
    """6. With quiet on, sleep's cognition is held (no cycle opens; an open cycle yields and runs no working step), and
    closing still completes."""
    from neuroscifi.instance import store
    from neuroscifi.sleep import report, snapshot

    path = work / "c6.sqlite"
    db = individual(path, kids=(3, 4))
    simulate((3, 4))
    store.set_config(
        db, {"quiet": True}, night_start(0) - 600
    )  # what `nsf quiet on` writes
    held = tick(db, night_start(0))
    rows_held = len(cycles(db))
    store.set_config(db, {"quiet": False}, night_start(0) + 600)
    opened = tick(db, night_start(0) + PASS)
    quiet_at = night_start(0) + PASS + 300
    store.set_config(db, {"quiet": True}, quiet_at)
    later = run_until_closed(db, 0, first=2)
    row = cycles(db)[0]
    working_after = db.execute(
        "SELECT count(*) FROM sleep_steps WHERE cycle_id=? AND phase!='close' AND "
        "started_at>=?",
        (row["id"], quiet_at),
    ).fetchone()[0]
    closing = db.execute(
        "SELECT count(*), sum(state='done') FROM sleep_steps WHERE cycle_id=? AND phase='close'",
        (row["id"],),
    ).fetchone()
    wake = report.of(db, row["id"])
    snap = snapshot.get(db, snapshot.day_of(db, row))
    ok, why = rec.expect(
        {
            "quiet before the window: no cycle opened": held["action"] == "refused"
            and held["reason"] == "quiet"
            and rows_held == 0,
            "quiet off: the cycle opened": opened["action"] == "worked",
            "quiet on mid-cycle: it yields": any(
                p.get("state") == "yielding" and p.get("reason") == "quiet"
                for p in later
            ),
            "no working step ran while quiet": working_after == 0,
            "closing completed under quiet": row["state"] == "completed"
            and closing[0] > 0
            and closing[0] == closing[1],
            "the snapshot and the wake report are written": snap is not None
            and bool(wake and wake["wake"]),
        }
    )
    rec.add(
        "quiet",
        ok,
        {
            "pass_with_quiet_on_before_the_window": {
                "action": held["action"],
                "reason": held.get("reason"),
                "cycle_rows": rows_held,
            },
            "pass_after_quiet_off": {
                "action": opened["action"],
                "state": opened.get("state"),
                "reason": opened.get("reason"),
                "steps": len(opened.get("steps", [])),
            },
            "passes_after_quiet_on": [
                {
                    "at": iso(p["t"]),
                    "action": p["action"],
                    "state": p.get("state"),
                    "reason": p.get("reason"),
                    "steps": len(p.get("steps", [])),
                }
                for p in later
            ],
            "working_steps_started_while_quiet": working_after,
            "closing_steps": {"rows": closing[0], "done": closing[1]},
            "close_reason": row["close_reason"],
            "state": row["state"],
        },
        why=why,
    )
    db.close()


def check_commands(rec, work):
    """7. The owner's commands: pause, resume, wake; cancel; turning sleep off with a cycle open; a pause that reaches
    the end of the cycle's time."""
    from neuroscifi.sleep import cycle, snapshot

    path = work / "c7.sqlite"
    db = individual(path, kids=(3, 4))
    simulate((3, 4))
    facts, conds = {}, {}

    def cli(now, *words):
        rc, lines = nsf(path, now, "sleep", *words)
        return {"command": "nsf sleep " + " ".join(words), "exit": rc, "lines": lines}

    def summary(row):
        unfinished = [
            t
            for t in linked(db, row["id"])
            if db.execute("SELECT status FROM web_tasks WHERE id=?", (t,)).fetchone()[0]
            not in ("completed", "partial", "failed", "cancelled")
        ]
        deferred = db.execute(
            "SELECT count(*) FROM sleep_agenda WHERE last_cycle=? AND status='deferred'",
            (row["id"],),
        ).fetchone()[0]
        return {
            "state": row["state"],
            "close_reason": row["close_reason"],
            "unfinished_tasks": len(unfinished),
            "deferred_items": deferred,
            "cancelled_by": row["report"].get("cancelled_by"),
            "snapshot": snapshot.get(db, snapshot.day_of(db, row)) is not None,
        }

    # night 0: pause, a pass while paused, resume, wake
    t = night_start(0)
    tick(db, t)
    c0 = cycles(db)[-1]["id"]
    said = [cli(t + 300, "pause")]
    paused_pass = tick(db, t + PASS)
    said.append(cli(t + PASS + 300, "resume"))
    resumed = cycle.get(db, c0)["state"]
    said.append(cli(t + PASS + 600, "wake"))
    row = cycle.get(db, c0)
    facts["pause_resume_wake"] = {
        "said": said,
        "pass_while_paused": {
            "state": paused_pass.get("state"),
            "steps": len(paused_pass.get("steps", [])),
        },
        "state_after_resume": resumed,
    } | summary(row)
    conds["pause, resume and wake"] = (
        paused_pass.get("state") == "paused"
        and not paused_pass.get("steps")
        and resumed == "running"
        and row["state"] == "completed"
        and row["close_reason"] == "wake"
    )
    # night 1: cancel
    t = night_start(1)
    tick(db, t)
    c1 = cycles(db)[-1]["id"]
    said = [cli(t + 300, "cancel")]
    row = cycle.get(db, c1)
    facts["cancel"] = {"said": said} | summary(row)
    conds["cancel"] = (
        row["state"] == "cancelled"
        and row["close_reason"] == "cancelled"
        and facts["cancel"]["unfinished_tasks"] == 0
        and facts["cancel"]["deferred_items"] > 0
        and not facts["cancel"]["snapshot"]
    )
    # night 2: sleep turned off with the cycle open
    t = night_start(2)
    tick(db, t)
    c2 = cycles(db)[-1]["id"]
    said = [cli(t + 300, "config", "--off")]
    after = tick(db, t + PASS)
    row = cycle.get(db, c2)
    facts["turned_off_with_a_cycle_open"] = {
        "said": said,
        "next_pass": after["action"],
    } | summary(row)
    conds["turned off"] = (
        row["state"] == "cancelled"
        and row["close_reason"] == "cancelled"
        and after["action"] == "off"
        and facts["turned_off_with_a_cycle_open"]["unfinished_tasks"] == 0
    )
    # night 3: on again; a pause that reaches the end of the cycle's time
    t = night_start(3)
    said = [cli(t - 600, "config", "--on")]
    tick(db, t)
    c3 = cycles(db)[-1]["id"]
    said.append(cli(t + 300, "pause"))
    passes = run_until_closed(db, 3, first=1)
    row = cycle.get(db, c3)
    facts["pause_until_the_end"] = {"said": said, "passes": len(passes)} | summary(row)
    conds["a pause that reaches the end"] = (
        row["state"] == "completed" and row["close_reason"] == "pause_ended"
    )
    conds["every command exited 0"] = all(
        s["exit"] == 0 for f in facts.values() for s in f["said"]
    )
    ok, why = rec.expect(conds)
    rec.add("owner_commands", ok, facts, why=why)
    db.close()


def check_off(rec, work):
    """8. Off means absent: the same timer passes with sleep off leave the individual row for row what a twin that
    never had sleep becomes (the twin is copied before the setting is written and gets the one state-version bump
    writing it makes; the `sleep` meta row itself is the one difference, excluded from the comparison)."""
    from neuroscifi.instance import store
    from neuroscifi.sleep import config

    base = work / "c8x.sqlite"
    db = individual(base, kids=(3, 4), sleep=False)
    db.close()
    twin = work / "c8y.sqlite"
    shutil.copyfile(base, twin)
    db = store.connect(str(base))
    from neuroscifi.sleep import cycle as sleep_cycle

    sleep_cycle.save_settings(
        db, config.SleepConfig(enabled=False, timezone="UTC"), ON_AT, by="owner:cli"
    )
    db.close()
    db = store.connect(str(twin))
    with store.write(db):
        store.bump_state_version(db)
    db.close()
    seen, digests = {}, {}
    real_time, real_uuid4 = time.time, uuid.uuid4
    try:
        for which, path in (("sleep_off", base), ("never_had_sleep", twin)):
            ids = iter(range(1, 10**6))
            uuid.uuid4 = lambda: uuid.UUID(int=next(ids))
            time.time = lambda: ON_AT
            db = store.connect(str(path))
            simulate((3, 4))
            for day in range(2):
                for n in range(NIGHT_PASSES):
                    tick(db, night_start(day) + n * PASS)
                    finish_all(db)
            seen[which] = dump(db, skip_meta=config.META_KEY)
            digests[which] = hashlib.sha256(
                json.dumps(seen[which], sort_keys=True).encode()
            ).hexdigest()
            db.close()
    finally:
        time.time, uuid.uuid4 = real_time, real_uuid4
    differ = sorted(
        t
        for t in set(seen["sleep_off"]) | set(seen["never_had_sleep"])
        if seen["sleep_off"].get(t) != seen["never_had_sleep"].get(t)
    )
    sleep_rows = {
        t: len(seen["sleep_off"].get(t, []))
        for t in ("sleep_cycles", "sleep_steps", "sleep_agenda", "sleep_snapshots")
    }
    ok, why = rec.expect(
        {
            "the passes did work to compare": len(
                seen["sleep_off"].get("web_tasks", [])
            )
            > 0,
            "every table the same, row for row": not differ,
            "sleep's tables are empty": not any(sleep_rows.values()),
        }
    )
    rec.add(
        "off_means_absent",
        ok,
        {
            "passes": 2 * NIGHT_PASSES,
            "tables_compared": len(seen["sleep_off"]),
            "tables_that_differ": differ,
            "rows_compared": sum(len(v) for v in seen["sleep_off"].values()),
            "research_tasks_in_each": len(seen["sleep_off"].get("web_tasks", [])),
            "sha256_of_every_row_sleep_off": digests["sleep_off"],
            "sha256_of_every_row_never_had_sleep": digests["never_had_sleep"],
            "sleep_rows": sleep_rows,
            "held_fixed_for_both": "time.time and uuid.uuid4 (so the two runs write the same ids and instants)",
        },
        why=why,
    )


def dump(db, skip_meta=None) -> dict:
    tables = [
        r[0]
        for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE "
            "'sqlite_%' ORDER BY name"
        )
    ]
    out = {}
    for t in tables:
        rows = db.execute(f"SELECT * FROM {t}").fetchall()
        if t == "meta" and skip_meta is not None:
            rows = [r for r in rows if r[0] != skip_meta]
        out[t] = sorted(json.dumps(list(r), default=repr) for r in rows)
    return out


def table_sizes(db) -> dict:
    """{table: [rows, payload bytes, page bytes]} of the table and its indexes (dbstat: the bytes of the records
    stored, and of the pages that hold them)."""
    owner = dict(
        db.execute(
            "SELECT name, tbl_name FROM sqlite_master WHERE type IN ('table','index')"
        )
    )
    sizes = {}
    for name, payload, pages in db.execute(
        "SELECT name, sum(payload), sum(pgsize) FROM dbstat GROUP BY name"
    ):
        table = owner.get(name, name)
        old = sizes.get(table, (0, 0))
        sizes[table] = (old[0] + payload, old[1] + pages)
    out = {}
    for (t,) in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ):
        out[t] = [
            db.execute(f"SELECT count(*) FROM {t}").fetchone()[0],
            *sizes.get(t, (0, 0)),
        ]
    return out


def check_measurements(rec, work, quick):
    """9. Measured on this host under a simulated gate: per-step time (p50 / p95 / max) of every registered step; the
    longest wait of a concurrent owner write (another process) while cycles worked; rows and bytes one cycle adds."""
    from neuroscifi.sleep import cycle

    path = work / "c9.sqlite"
    db = individual(path, kids=tuple(range(3, 53)))
    simulate(
        (3, 4)
    )  # two subjects: the cycle takes both, so the timer's own curiosity adds no task of its own
    # rows and bytes of one cycle (night 0), the writer not running yet
    before = table_sizes(db)
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    size_before = path.stat().st_size
    run_until_closed(db, 0, before=lambda n, t: finish_all(db) if n == 1 else None)
    first = cycles(db)[0]
    not_the_cycles = db.execute(
        "SELECT count(*) FROM web_tasks WHERE id NOT IN (SELECT task_id FROM sleep_agenda "
        "WHERE task_id IS NOT NULL)"
    ).fetchone()[0]
    after = table_sizes(db)
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    size_after = path.stat().st_size
    zero = [0, 0, 0]
    added = {
        t: {
            "rows": after[t][0] - before.get(t, zero)[0],
            "payload_bytes": after[t][1] - before.get(t, zero)[1],
            "page_bytes": after[t][2] - before.get(t, zero)[2],
        }
        for t in after
        if after[t] != before.get(t)
    }
    # the owner's writer: alone first, then while the cycles of the next nights work
    nights = 3 if quick else 20
    stop, out_alone, out_during = work / "c9.stop", work / "c9a.json", work / "c9b.json"
    baseline = writer(path, stop, out_alone, seconds=1.0 if quick else 3.0)
    proc = subprocess.Popen(
        child(
            ["writer", "--db", str(path), "--stop", str(stop), "--out", str(out_during)]
        ),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    windows = []
    try:  # the writer stops however the night loop ends
        ready = work / "c9b.json.ready"
        deadline = time.monotonic() + MARKER_WAIT
        while (
            not ready.exists() and time.monotonic() < deadline and proc.poll() is None
        ):
            time.sleep(0.02)
        for day in range(1, 1 + nights):

            def worked(n, t):
                if n == 1:
                    finish_all(db)

            for n in range(NIGHT_PASSES):
                t = night_start(day) + n * PASS
                worked(n, t)
                began = time.time()
                res = tick(db, t)
                windows.append((began, time.time()))
                if res.get("state") in ("completed", "cancelled"):
                    break
    finally:
        stop.write_text("stop")
        try:
            proc.communicate(timeout=120)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            raise
    during = json.loads(out_during.read_text()) if out_during.exists() else []
    overlapping = [
        d for s, d in during if any(a <= s + d and s <= b for a, b in windows)
    ]
    # per-step times from the step rows of every completed cycle of this individual
    steps = {f"{s.phase}.{s.step}": [] for s in cycle.plan() + cycle.CLOSING}
    for phase, step, started, finished in db.execute(
        "SELECT s.phase, s.step, s.started_at, s.finished_at FROM sleep_steps s JOIN sleep_cycles c ON "
        "c.id=s.cycle_id WHERE c.state='completed' AND s.state='done'"
    ):
        steps.setdefault(f"{phase}.{step}", []).append(finished - started)
    per_step = {name: spread_ms(v) for name, v in steps.items()}
    all_steps = [x for v in steps.values() for x in v]
    completed = db.execute(
        "SELECT count(*) FROM sleep_cycles WHERE state='completed'"
    ).fetchone()[0]
    longest = max(overlapping) if overlapping else None
    # the growth measured holds the completed cycle's own rows (its cycle row, its step rows), and it queued tasks
    own_growth = (
        first["state"] == "completed"
        and added.get("sleep_cycles", {}).get("rows") == 1
        and added.get("sleep_steps", {}).get("rows", 0) > 0
        and first["spent"]["tasks"] > 0
    )
    ok, why = rec.expect(
        {
            "every registered step was measured": all(
                v["n"] > 0
                for name, v in per_step.items()
                if not name.startswith("discover.recheck")
            ),
            "the owner's writer wrote while cycles worked": len(overlapping) > 0,
            "the longest owner write while a cycle worked stayed under one second": longest
            is not None
            and longest < 1.0,
            "one cycle's growth was measured, with no task but the cycle's": own_growth
            and not_the_cycles == 0,
        }
    )
    rec.add(
        "measurements",
        ok,
        {
            "label": "measured on this host under a simulated gate (resources.policy.background_gate always allowed) "
            "with an injected clock; the research worker simulated (tasks ended by the script)",
            "cycles_measured": completed,
            "individual": {
                "knowledge_items": 50,
                "file_bytes_before_the_first_cycle": size_before,
            },
            "step_time": {"all_steps": spread_ms(all_steps), "per_step": per_step},
            "step_time_note": "finished_at - started_at of each step's done row (the injected clock advances with the "
            "wall clock inside a slice); discover.recheck.* run only with idle_recheck on (off here: "
            "they record recheck_off)",
            "owner_write_wait": {
                "write": "instance.evidence.observe (one observation, the owner's `nsf observe`), in another process",
                "alone": spread_ms(baseline),
                "while_cycles_worked": spread_ms(overlapping),
                "all_during_the_run": spread_ms([d for _, d in during]),
                "longest_ms": _ms(longest),
                "passes_timed": len(windows),
            },
            "one_cycle_adds": {
                "by_table": dict(sorted(added.items())),
                "file_bytes": size_after - size_before,
                "cycle": {
                    "close_reason": first["close_reason"],
                    "research_tasks": first["spent"]["tasks"],
                },
                "tasks_not_the_cycles": not_the_cycles,
                "note": "night 0's cycle, with its research tasks (queued, then ended by the script with "
                "no sources) and their events; payload_bytes: the records' bytes, page_bytes: the "
                "pages that hold them, of the table and its indexes (dbstat); file_bytes: the file "
                "after a WAL checkpoint",
            },
        },
        why=why,
    )
    db.close()


def writer(path, stop, out, seconds):
    """The owner's writer alone (no cycle working) for `seconds`: its write durations."""
    stop.unlink(missing_ok=True)
    proc = subprocess.Popen(
        child(["writer", "--db", str(path), "--stop", str(stop), "--out", str(out)]),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    ready = Path(str(out) + ".ready")
    deadline = time.monotonic() + MARKER_WAIT
    while not ready.exists() and time.monotonic() < deadline and proc.poll() is None:
        time.sleep(0.02)
    time.sleep(seconds)
    stop.write_text("stop")
    proc.communicate(timeout=120)
    stop.unlink(missing_ok=True)
    return [d for _, d in json.loads(out.read_text())] if out.exists() else []


# ---- the child processes ----------------------------------------------------------------------------------------------


def run_child(a):
    from neuroscifi.instance import store

    # a child stops for good once the demonstration that started it is gone
    parent = os.getppid()
    if a.child == "writer":
        from neuroscifi.instance import evidence

        db = store.connect(a.db)
        epoch = f"demo{os.getpid()}"
        evidence.start_epoch(db, epoch, DAY0)
        Path(a.out + ".ready").write_text("ready")
        out, n = [], 0
        while not Path(a.stop).exists():
            if os.getppid() != parent:
                return 1
            began_wall, began = time.time(), time.perf_counter()
            evidence.observe(
                db,
                {
                    "id": f"{epoch}-{n}",
                    "epoch": epoch,
                    "channel": "word",
                    "action": 0,
                    "bit": n % 2,
                    "root": "demo-root",
                },
                DAY0 + n,
            )
            out.append((began_wall, time.perf_counter() - began))
            n += 1
            time.sleep(0.005)
        Path(a.out).write_text(json.dumps(out))
        return 0
    simulate(tuple(int(k) for k in a.kids.split(",")))
    from neuroscifi.sleep import cycle

    db = store.connect(a.db)
    if a.child == "tick":
        while time.time() < a.go:
            time.sleep(0.0005)
        began = time.time()
        said = tick(db, a.at)
        print(
            json.dumps(
                {
                    "sleep": {k: said.get(k) for k in ("action", "state", "reason")},
                    "started": began,
                }
            )
        )
        return 0
    # a.child == "kill": stop for good at a step boundary (after the step's done row) or inside a step (after its
    # effect, before its done row), and say so in the marker; the parent kills this process there
    marker = Path(a.marker)

    def hold(after):
        marker.write_text(json.dumps({"after": after, "pid": os.getpid()}) + "\n")
        deadline = time.monotonic() + 3600
        while time.monotonic() < deadline:
            if os.getppid() != parent:
                os._exit(1)
            time.sleep(0.2)

    if a.where == "boundary":
        real = cycle._run_step

        def run_step(db_, c, step, holder, clock):
            out = real(db_, c, step, holder, clock)
            if f"{step.phase}.{step.step}" == a.step and out == "done":
                hold(f"{a.step} done")
            return out

        cycle._run_step = run_step
    else:
        cycle.plan()  # the phases register their steps when imported
        for i, s in enumerate(cycle.WORK):
            if f"{s.phase}.{s.step}" == a.step:

                def inside(ctx, run=s.run):
                    out = run(ctx)
                    hold(f"{a.step} effect, before its done row")
                    return out

                cycle.WORK[i] = dataclasses.replace(s, run=inside)
    tick(db, a.at)
    return 1  # never reached when the step is found


# ---- Part 2: the real clock and the real `nsf start` -------------------------------------------------------------------


# seconds Part 2 waits for `nsf start`'s process group after SIGINT, then after SIGKILL
STOP_WAIT = (60.0, 10.0)


def stop_group(proc) -> None:
    """SIGINT to the process group `proc` leads (`nsf start` and what it spawned), then SIGKILL to what is left;
    nothing when the group is gone."""
    if proc is None:
        return
    for sig, wait in zip((signal.SIGINT, signal.SIGKILL), STOP_WAIT):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            return
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            proc.poll()  # the leader, once it has exited, leaves the group
            try:
                os.killpg(proc.pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.1)


def part2(rec, scratch: Path) -> dict:
    """Part 2 in its scratch root; on every way out (an error, a timeout, Ctrl-C) `nsf start`'s process group is
    stopped (stop_group) and the root removed."""
    root = Path(tempfile.mkdtemp(prefix="p2", dir=scratch))
    held = {}
    try:
        return _part2(rec, root, held)
    finally:
        stop_group(held.get("proc"))
        if held.get("log") is not None:
            held["log"].close()
        shutil.rmtree(root, ignore_errors=True)


def _part2(rec, root: Path, held: dict) -> dict:
    home = root / "h"
    data = root / "d"
    for d in (home, data, home / ".config" / "neuroscifi"):
        d.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in ORIGINAL_ENV.items() if not k.startswith(("XDG_", "NSF_"))}
    env |= {
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local/share"),
        "XDG_STATE_HOME": str(home / ".local/state"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_RUNTIME_DIR": str(root / "run"),
        "PYTHONPATH": str(ROOT / "src"),
        "NO_COLOR": "1",
    }
    (root / "run").mkdir(mode=0o700)
    db = data / "individual.sqlite"

    def scrub(text: str) -> str:
        return text.replace(str(root), "<scratch>").replace(str(ROOT), "<repo>")

    def nsf2(*args, timeout=120):
        done = subprocess.run(
            [sys.executable, "-P", "-m", "neuroscifi.cli", *args],
            env=env,
            cwd=root,
            capture_output=True,
            text=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
        return {
            "command": "nsf " + scrub(" ".join(args)),
            "exit": done.returncode,
            "lines": [scrub(x) for x in (done.stdout + done.stderr).splitlines()],
        }

    init = nsf2("init", "--db", str(db))
    said = [
        init
        | {
            "lines": [
                f"(the new individual's birth record, {len(init['lines'])} lines of JSON)"
            ]
        }
    ]
    web = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
    from neuroscifi.webcortex import state

    web_on = state.get_config(web).enabled
    web.close()
    from neuroscifi.sleep import window

    tz, _ = window.zone(window.SYSTEM)
    configured = time.time()
    start = math.ceil((configured + 150) / 60.0) * 60.0
    length = 5 * 60.0
    local = datetime.datetime.fromtimestamp(start, tz)
    end_local = datetime.datetime.fromtimestamp(start + length, tz)
    span = f"{local:%H:%M}-{end_local:%H:%M}"
    said.append(nsf2("sleep", "schedule", "--daily", span, "--db", str(db)))
    said.append(nsf2("sleep", "config", "--on", "--db", str(db)))
    record = {
        "version": 2,
        "services": [],
        "stack": [],
        "db": str(db),
        "pocket_db": str(data / "pocket.sqlite"),
        "console_url_file": str(root / "console.url"),
    }
    record_path = home / ".config" / "neuroscifi" / "setup.json"
    record_path.write_text(json.dumps(record))
    record_path.chmod(0o600)
    dry = nsf2("start", "--dry-run")
    launch_at = start - 90.0
    while time.time() < launch_at:
        time.sleep(0.2)
    log = held["log"] = (root / "start.log").open("w")
    launched = time.time()
    proc = held["proc"] = subprocess.Popen(
        [sys.executable, "-P", "-m", "neuroscifi.cli", "start", "--no-browser"],
        env=env,
        cwd=root,
        stdout=log,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        start_new_session=True,
    )
    started = {proc.pid: "nsf start"}
    closed_row, deadline = None, start + length + 120.0
    marker = str(db)
    while time.time() < deadline:
        for pid in os.listdir("/proc"):
            if pid.isdigit() and int(pid) not in started:
                try:
                    cmd = (
                        Path(f"/proc/{pid}/cmdline")
                        .read_bytes()
                        .decode("utf-8", "replace")
                        .split("\0")
                    )
                except OSError:
                    continue
                if marker in cmd and "tick" in cmd:
                    words = (
                        cmd[cmd.index("neuroscifi.cli") + 1 :]
                        if "neuroscifi.cli" in cmd
                        else ["a", "pass"]
                    )
                    started[int(pid)] = "nsf " + " ".join(
                        w for w in words if w and w != marker
                    )
        try:
            con = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
            closed_row = con.execute(
                "SELECT id, trigger, state, close_reason, opened_at, closed_at, request_by, report "
                "FROM sleep_cycles WHERE state IN ('completed','cancelled') ORDER BY opened_at "
                "DESC LIMIT 1"
            ).fetchone()
            con.close()
        except sqlite3.Error:
            closed_row = None
        if closed_row is not None:
            break
        time.sleep(0.5)
    time.sleep(2.0)
    status = nsf2("sleep", "status", "--db", str(db))
    status_json = nsf2("sleep", "status", "--json", "--db", str(db))
    report_words = nsf2("sleep", "report", "--db", str(db))
    history = nsf2("sleep", "history", "--db", str(db))
    stop_at = time.time()
    proc.send_signal(signal.SIGINT)  # Ctrl-C
    try:
        exit_code = proc.wait(60)
        killed = False
    except subprocess.TimeoutExpired:
        proc.kill()
        exit_code = proc.wait()
        killed = True
    log.close()
    time.sleep(1.0)
    alive = {
        pid: what for pid, what in started.items() if Path(f"/proc/{pid}").exists()
    }
    left = []
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                if str(root) in Path(f"/proc/{pid}/cmdline").read_bytes().decode(
                    "utf-8", "replace"
                ):
                    left.append(int(pid))
            except OSError:
                continue
    con = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
    rows = con.execute(
        "SELECT trigger, state, close_reason, opened_at, closed_at, request_by FROM sleep_cycles "
        "ORDER BY opened_at"
    ).fetchall()
    steps = con.execute(
        "SELECT phase, count(*), sum(state='done'), sum(state='failed') FROM sleep_steps GROUP BY "
        "phase"
    ).fetchall()
    tasks = con.execute("SELECT count(*) FROM web_tasks").fetchone()[0]
    con.close()
    start_log = [scrub(x) for x in (root / "start.log").read_text().splitlines()]
    try:
        scheduler_said = json.loads("\n".join(status_json["lines"])).get("scheduler")
    except ValueError:
        scheduler_said = None
    cycle_row = closed_row
    ok, why = rec.expect(
        {
            "nsf init, schedule and config exited 0": all(s["exit"] == 0 for s in said),
            "web access stays off": web_on is False,
            "a cycle opened by itself (trigger schedule, no command)": cycle_row
            is not None
            and cycle_row[1] == "schedule"
            and not json.loads(cycle_row[7]).get("opened_by")
            and not cycle_row[6],
            "it opened inside the window, after nsf start's first sleep pass": cycle_row
            is not None
            and start <= cycle_row[4] < start + length,
            "it closed completed": cycle_row is not None
            and cycle_row[2] == "completed",
            "nsf sleep status and report exited 0": status["exit"] == 0
            and report_words["exit"] == 0,
            "status saw a scheduler running": scheduler_said is True,
            "nothing it started is left running": not alive and not left,
            "nsf start stopped on Ctrl-C": not killed,
            "no research task (web access off)": tasks == 0,
        }
    )
    facts = {
        "real": "the clock; `nsf init`, `nsf sleep schedule`, `nsf sleep config --on`, `nsf start` (its sleep pass "
        "spawned `nsf sleep tick` by itself), the background gate, the foreground signals, the phases",
        "not_started": "no research worker, console, Pocket bridge, search engine, model server or voice container "
        "(the setup record names no service and no stack service); no port was opened; the host's "
        "running services were not touched",
        "web_access_on": web_on,
        "said_before_start": said,
        "nsf_start_dry_run": dry,
        "window_local": span,
        "window_length_minutes": length / 60.0,
        "times_utc": {
            "configured": iso(configured),
            "nsf_start_launched": iso(launched),
            "window_opens": iso(start),
            "window_closes": iso(start + length),
            "cycle_opened": cycle_row and iso(cycle_row[4]),
            "cycle_closed": cycle_row and iso(cycle_row[5]),
            "stopped": iso(stop_at),
        },
        "seconds_from_configuring": {
            "window_opens": round(start - configured, 1),
            "nsf_start_launched": round(launched - configured, 1),
            "cycle_opened": cycle_row and round(cycle_row[4] - configured, 1),
            "cycle_closed": cycle_row and round(cycle_row[5] - configured, 1),
        },
        "cycles": [
            {
                "trigger": r[0],
                "state": r[1],
                "close_reason": r[2],
                "opened_at": iso(r[3]),
                "closed_at": r[4] and iso(r[4]),
                "request_by": r[5],
            }
            for r in rows
        ],
        "steps_by_phase": {
            p: {"rows": n, "done": d, "failed": f} for p, n, d, f in steps
        },
        "research_tasks": tasks,
        "nsf_sleep_status": status,
        "nsf_sleep_status_scheduler": scheduler_said,
        "nsf_sleep_report": report_words,
        "nsf_sleep_history": history,
        "nsf_start_output": start_log,
        "processes_started": [
            {"pid": pid, "what": what} for pid, what in sorted(started.items())
        ],
        "processes_left_running": sorted(alive) + left,
        "nsf_start_exit": exit_code,
        "nsf_start_killed": killed,
    }
    rec.add("real_clock_nsf_start", ok, facts, why=why)
    return facts


# ---- main --------------------------------------------------------------------------------------------------------------


CHECKS = (
    "scheduled",
    "continuity",
    "interruption",
    "kill",
    "starters",
    "quiet",
    "commands",
    "off",
    "measurements",
)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--part", choices=("1", "2", "all"), default="all")
    p.add_argument(
        "--quick",
        action="store_true",
        help="Part 1 with 3 measurement cycles instead of 20",
    )
    p.add_argument("--out", default=str(OUT))
    p.add_argument(
        "--scratch",
        default="/tmp/claude-1000",
        help="where the scratch folders are made",
    )
    p.add_argument(
        "--child", choices=("tick", "kill", "writer"), help=argparse.SUPPRESS
    )
    for name in ("--db", "--kids", "--where", "--step", "--marker", "--stop"):
        p.add_argument(name, help=argparse.SUPPRESS)
    p.add_argument("--at", type=float, help=argparse.SUPPRESS)
    p.add_argument("--go", type=float, help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    if a.child:
        return run_child(a)
    out = Path(a.out)
    rel = []
    for arg in argv if argv is not None else sys.argv[1:]:
        path = Path(arg)
        rel.append(
            str(path.resolve().relative_to(ROOT))
            if path.is_absolute() and path.resolve().is_relative_to(ROOT)
            else (f"<outside>/{path.name}" if path.is_absolute() else arg)
        )
    at = tree(out)
    scratch = Path(a.scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="sd", dir=scratch))
    home = work / "h"
    home.mkdir()
    # Part 1 runs under a scratch HOME (set before anything of the product is imported; the children inherit it)
    os.environ.update(
        {
            "HOME": str(home),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local/share"),
            "XDG_STATE_HOME": str(home / ".local/state"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "PYTHONPATH": str(ROOT / "src"),
        }
    )
    record = {
        "evidence": "sleep_demo",
        "package": "S1-D (cognitive sleep): the recorded demonstration that a sleep cycle runs end to end",
        "command": 'cd "$REPO" && PYTHONPATH=src python scripts/sleep_demo.py'
        + "".join(f" {x}" for x in rel),
        "commit": at["commit"],
        "dirty": at["dirty"],
        "generated_at": iso(time.time()),
        "host": host(),
        "failures": [],
        "simulated": [
            "Part 1: the clock (injected; nights from 2027-01-15, the default window 23:00-06:00 in UTC)",
            "Part 1: the background gate (resources.policy.background_gate: always allowed)",
            "Part 1: curiosity's ranking (curiosity.rank: the scratch individual's own knowledge items, stale)",
            "Part 1: the research worker (its heartbeat reads running; no task runs: the script ends sleep's tasks as "
            "tests/sleep/sleep_testkit.py finish() does, with an empty consolidation; check 2 also stages the "
            "hypothesis a task would have produced). The repository's offline FixtureWeb (webcortex/services.py) "
            "was not used: no research task ran",
            "Part 1, check 3: the owner's question is submitted from inside a step by wrapping that step's function "
            "(the step itself runs unchanged)",
            "Part 1, check 4: the child process is held at the boundary or inside the step by a wrapper, then killed",
        ],
        "real": [
            "Part 1: webcortex.scheduler.tick (queue=True) and sleep.cycle.advance with the real phases A to F, the "
            "lease, the step ledger, the agenda, the snapshot, the wake report; the `nsf sleep` and `nsf quiet` writes "
            "(sleep commands through cli.main with their clock set to the injected one); real child processes for "
            "the kills (SIGKILL), the two starters and the owner's writer",
            "Part 2: the clock, `nsf init`, `nsf sleep schedule`, `nsf sleep config`, `nsf start` and the `nsf sleep "
            "tick` it spawned, the background gate, the foreground signals",
        ],
        "not_as_specified": [],
        "observations": [],
        "part1": None,
        "part2": None,
    }
    status = 0
    if a.part in ("1", "all"):
        print("Part 1 (injected clock, the real timer pass)", flush=True)
        rec = Record()
        for name in CHECKS:
            fn = globals()[f"check_{name}"]
            try:
                fn(rec, work, a.quick) if name == "measurements" else fn(rec, work)
            except Exception as error:  # noqa: BLE001 - a check that raises is a failed check, recorded
                import traceback

                rec.conditions = None  # none was judged
                rec.add(
                    name,
                    False,
                    {
                        "error": type(error).__name__,
                        "trace": traceback.format_exc().replace(str(work), "<scratch>")[
                            -1500:
                        ],
                    },
                    why=f"raised {type(error).__name__}",
                )
        record["part1"] = {"clock": "injected", "quick": a.quick, "checks": rec.checks}
    if a.part in ("2", "all"):
        print("Part 2 (real clock, real nsf start)", flush=True)
        rec = Record()
        try:
            part2(rec, scratch)
        except Exception as error:  # noqa: BLE001
            import traceback

            rec.conditions = None  # none was judged
            rec.add(
                "real_clock_nsf_start",
                False,
                {
                    "error": type(error).__name__,
                    "trace": traceback.format_exc()[-1500:],
                },
                why=f"raised {type(error).__name__}",
            )
        record["part2"] = {"clock": "real", "checks": rec.checks}
    for part in ("part1", "part2"):
        for check in (record[part] or {}).get("checks", []):
            if check["facts"].get("observation"):
                record["observations"].append(check["facts"]["observation"])
            if not check["passed"]:
                record["failures"].append(
                    f"{part}: {check['name']}: {check.get('failed_because')}"
                )
                record["not_as_specified"].append(f"{part}: {check['name']}")
                status = 1
    text = json.dumps(record, indent=1, sort_keys=False, allow_nan=False) + "\n"
    text = text.replace(str(work), "<scratch>").replace(str(ROOT), "<repo>")
    home_path = ORIGINAL_ENV.get("HOME")
    if home_path and len(home_path) > 1:
        text = text.replace(home_path, "<home>")
    out.write_text(text)
    shutil.rmtree(work, ignore_errors=True)
    print(
        f"wrote {out.name}: {sum(c['passed'] for p in ('part1', 'part2') for c in (record[p] or {}).get('checks', []))}"
        f" passed, {len(record['failures'])} failed",
        flush=True,
    )
    return status


if __name__ == "__main__":
    sys.exit(main())
