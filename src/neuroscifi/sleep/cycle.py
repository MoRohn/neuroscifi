"""The sleep cycle's lifecycle (spec section 5, with the binding changes of section 16).

A cycle is one row of sleep_cycles; its steps are rows of sleep_steps. Nothing lives in memory between two calls:
every scheduler (the tick timer's `nsf web tick`, `nsf start`'s `nsf sleep tick`, an owner's command) calls
advance(db, now), which does one bounded SLICE of work and returns a small record.

States and the only moves between them (MOVES; move() refuses any other, and every move is one short transaction
with compare-and-set on `state`):

  (none)    -> running    a window is open and admit passes, or the owner's "sleep now" (start_now)
  (none)    -> missed     a whole window passed with no cycle while sleep was on (at most the last 7 after downtime)
  running   -> paused     request `pause`
  paused    -> running    request `resume`, and admit passes
  running   -> yielding   admit refuses (quiet, owner activity, voice, pressure, write regulation)
  yielding  -> running    admit passes inside the window
  running, paused, yielding -> closing
                          window end; request `wake`; a budget or the duration cap spent; the working steps done;
                          a step out of retries; a pause that reached window end; a window that passed while the
                          lease of a slice that stopped mid-way was still held (interrupted)
  closing   -> completed  the closing steps are done
  any open  -> cancelled  request `cancel` (also: the setting reads off or damaged at a step boundary, 16.15): the
                          cancel of the cycle's unfinished tasks (linked, or found by its step tags) is requested, its
                          open agenda items become `deferred` (16.14) and those whose task finished get its outcome,
                          the lease is released; no other closing step runs

`interrupted`: a cycle found open (not closing) after its window or duration cap ended closes `interrupted` when it
was not worked on near that end: the step boundary recorded before (report.seen) is missing, or it and the
individual's last sign of life (a research task's progress write, _alive_before) are both more than CLEAN_GAP before
the end, or its lease was taken over from a slice that stopped (report.taken_over_at) at or after the end.
Otherwise it closes `window_end`, `duration_cap` or (paused) `pause_ended`. A cycle opened while the clock was ahead
(more than CLEAN_GAP after now) closes `clock_moved`; rows dated after now never hold back the next window
(last_end).

A `missed` row must not look like a cycle that ran: trigger `schedule`, window_start and window_end the window's,
opened_at = closed_at = the instant it was recorded, close_reason `missed`, phase '', report '{}', spent '{}',
budget the one the setting would have given, intensity the setting's.

The lease (the web_tasks pattern): `holder` names the process and thread of the slice (webcortex.services.holder_id:
host digest, pid, thread, process start) and `lease_until` its expiry (LEASE_SECONDS). advance takes it for its
slice and RELEASES it when it returns (16.4): between slices the row alone holds the state. Only the holder works;
any other caller returns at once ("busy"). A lease past its expiry, or held by a process of this host that is gone,
is taken over. Every write of a slice is fenced on `holder` (WHERE id=? AND holder=?); a fence that fails ends the
slice ("lost"). A slice ends after SLICE_SECONDS of wall time, when the process's resident size passes
RESIDENT_LIMIT at a step boundary, or when there is nothing to do.

Owner commands are REQUESTS (request): one short transaction writes `request`, `request_by` and `request_at`. A
pending `cancel` is never replaced by a later request (16.15: turning sleep off cannot be undone by a pause). A
slice reads the request at every step boundary and applies it with compare-and-set on `state` and on the request it
read, so a request written meanwhile is never overwritten or lost. With no live holder the command applies it at
once; a request the slice did not read (written during its last step or after its last boundary) is applied by
advance right after the slice releases its lease, before it returns (_after_release). A request that cannot apply
in the cycle's state is cleared (a `resume` of a running cycle), except a `pause` of a yielding cycle and a `resume`
that admit refuses, which wait for the state in which they apply.

Steps. The working plan is the registry WORK, filled by the module named PLAN (sleep/phases.py) at import through
register(Step(...)); the closing steps are CLOSING (the built-in steps below, then any registered with phase
"close"). A step names its phase, its step word, its kind and its function, and for a `probed` step its probe:

  pure    reads only; its function runs under a READ transaction (deferred: a snapshot, no write lock), which is
          always rolled back; its `done` row is written in a short write afterwards. A write by it is refused (an
          authorizer) and, however it happened, fails the try (pure_wrote)
  own     writes only sleep tables; its writes and its `done` row are one write transaction, interrupted at
          STEP_DEADLINE (a progress handler): it rolls back and the try records `deadline`. Python time spent
          between its statements is not interrupted, only measured: an own step must do its work in SQL and be short.
          A working own step whose work is not finished yet (the research tasks it harvests still run) returns
          Wait(result): its writes and its row are committed with the row still `started` (reason `waiting`, the
          result kept as its cursor), the try is not counted, and the slice ends ("waiting"); the step runs again in
          the next slice, until it returns its result or the cycle closes
  safe    the function is safe to run twice; it runs with no transaction open, then the `done` row is written
  probed  the `started` row is written first; then the probe ("did it already happen?", over the called module's
          own records) returns the result if it did; only otherwise is the function called; then `done`

Every try first writes the step row `started` with tries + 1 (its own transaction), so a crash at any boundary is
followed by a resume with no second row; a step whose tries reached Step.tries (TRIES) is `failed`
(out_of_tries) and a working step out of tries moves the cycle to closing (step_failed). A local step whose try
took more than STEP_DEADLINE seconds fails that try (deadline) when its transaction can still be rolled back (pure,
own), and the slice ends there: a try that failed on the deadline is tried again in a later slice, never in the same
one. A safe or probed step's effect has happened, so its `done` row says over_deadline. The slice bound is read
before every try. A cycle with no working step left closes with `work_done`.

For step authors: the lease is NOT renewed while a step runs (only at step boundaries). A step that outlasts
LEASE_SECONDS (600 s) can be found by another process as a stopped slice: that process takes the lease over, and its
probe may not yet see the effect the first is still producing, so the step can run twice. A remote step (`safe` or
`probed`, local=False) must therefore finish well inside LEASE_SECONDS, or be idempotent through its probe (the
effect is recorded before it is long, e.g. a task submitted with ctx.tag, which its probe finds).

Strings inside step results, `spent` and the report are fixed words ([a-z0-9_.:-]{1,64}) or whole references
(refs.checked(strict=True), 16.15): never free text, never the owner's words.

Budgets are fixed at open (config.budget, plus `duration_minutes` = config.cap_minutes; the schema's trigger
refuses any later change). `spent` (spent_now) holds:
  seconds      MINUTES OF WORK, counted in seconds: the wall time of the slices while the cycle is `running`, from
               one step boundary to the next. Time paused or yielding, time between slices and the time research
               tasks spend in the worker are not counted (tasks are bounded by tasks, requests, bytes and the
               duration cap; the worker's time is not attributed to the cycle)
  tasks        the research tasks the cycle submitted (sleep_agenda rows of the cycle with a task)
  requests, bytes   the traffic of those tasks (scheduler.traffic), read from their usage: a cap can be passed by
               at most one task, as usage is read when a task saves it; a usage that cannot be read counts the
               task with no traffic and no money, and is counted in USAGE_UNREADABLE (present only when not 0)
  model_calls  0: sleep makes no model call
  money        those tasks' spend at the price model of the autonomy policy (autonomy.spend)
over(budget, spent) is true when one is spent; the duration cap is calendar time since the cycle opened (every
cycle, scheduled or manual, ends at its window end or at opened_at + duration_minutes, the earlier).

Closing is maintenance (`sleep.close`): it asks no admission, is exempt from the window and from quiet, and always
finishes (a closing step out of tries is recorded `failed` and closing goes on).
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import math
import os
import re
import secrets
import sqlite3
import time
from typing import Callable

from ..instance import schema, store
from . import config, refs, window

log = logging.getLogger(__name__)

STATES = ("running", "paused", "yielding", "closing", "completed", "cancelled", "missed")
OPEN = schema.SLEEP_OPEN_STATES
CLOSED = ("completed", "cancelled", "missed")
MOVES = frozenset(
    {
        (None, "running"),
        (None, "missed"),
        ("running", "paused"),
        ("paused", "running"),
        ("running", "yielding"),
        ("yielding", "running"),
        ("running", "closing"),
        ("paused", "closing"),
        ("yielding", "closing"),
        ("closing", "completed"),
        ("running", "cancelled"),
        ("paused", "cancelled"),
        ("yielding", "cancelled"),
        ("closing", "cancelled"),
    }
)
REQUESTS = ("pause", "resume", "wake", "cancel")
KINDS = ("pure", "own", "safe", "probed")
PHASES = ("reflect", "consolidate", "discover", "synthesise", "improve", "validate")
CLOSE_PHASE = "close"
# Why a cycle closed (sleep_cycles.close_reason).
CLOSE_REASONS = (
    "work_done",  # no working step left
    "window_end",  # its window ended
    "duration_cap",  # opened_at + duration_minutes passed
    "budget_spent",  # minutes of work, requests, bytes, model calls or money spent (over)
    "wake",  # the owner's request
    "step_failed",  # a working step ran out of tries
    "pause_ended",  # a pause that reached window end
    "interrupted",  # a slice stopped mid-way (its lease expired or its process is gone) and the window passed
    "clock_moved",  # the clock moved back to before the cycle opened (it opened while the clock was ahead)
    "cancelled",  # the owner's request, or sleep turned off with the cycle open
    "missed",  # a window that passed with no cycle while sleep was on
)
# Why a step row is what it is (sleep_steps.reason).
STEP_REASONS = ("error", "deadline", "pure_wrote", "bad_result", "out_of_tries", "over_deadline", "waiting")
CLEAN_GAP = 1800.0  # seconds: two passes of the 15-minute schedulers; a cycle not seen this close to its end was cut
SETTING_OFF_BY = "sleep:setting_off"  # request_by of the cancel a slice writes when the setting reads off or damaged
LEASE_SECONDS = 600.0
SLICE_SECONDS = 60.0  # wall time of one slice, at most (checked at each step boundary)
STEP_DEADLINE = 5.0  # seconds a local step may take
TRIES = 3  # tries of a step, at most
RESIDENT_LIMIT = 2 * 1024**3  # bytes of resident memory at a step boundary above which the slice ends
PLAN = "neuroscifi.sleep.phases"  # the module that registers the working steps (phases A to F)
MAX_STEP = 64 - len("slc_") - 32 - 1  # 27: a step word's length, at most (Context.tag fits submit's 64)
SPENT_KEYS = ("seconds", "tasks", "requests", "bytes", "model_calls", "money")
# spent's count of linked tasks whose usage could not be read (not JSON, not an object, a value that is not a
# non-negative number): each still counts as a task, with no traffic and no money (S1R_CODE_1 N1)
USAGE_UNREADABLE = "usage_unreadable"
HISTORY_MAX = 1000  # history(): at most this many rows
PAUSE_WAITS = "pause_waits"  # apply_now's reason: a pause of a yielding cycle applies when the cycle runs again
REQUEST_CHANGED = "request_changed"  # apply_now's reason: another request was written while this one applied
_WORD = re.compile(r"[a-z0-9_.-]{1,64}")
# who may ask: exactly the request_by shapes the strict writer stores (refs.SHAPES), so no request is written that
# could never be applied (VAL_ARCH 3)
_BY = re.compile(r"owner:[a-z]{1,16}|sleep:setting_off")
_COLUMNS = (
    "id",
    "opened_at",
    "window_start",
    "window_end",
    "trigger",
    "state",
    "phase",
    "request",
    "request_by",
    "request_at",
    "intensity",
    "budget",
    "spent",
    "holder",
    "lease_until",
    "closed_at",
    "close_reason",
    "report",
)
_OPEN_SQL = f"state IN ({','.join(repr(s) for s in OPEN)})"
_FINISHED_TASK = ("completed", "partial", "failed", "cancelled")
_monotonic = time.monotonic
# What a pure step may not do (its authorizer): any write, schema change, attach or transaction control.
_WRITE_ACTIONS = frozenset(
    getattr(sqlite3, name)
    for name in (
        "SQLITE_INSERT", "SQLITE_UPDATE", "SQLITE_DELETE", "SQLITE_CREATE_INDEX", "SQLITE_CREATE_TABLE",
        "SQLITE_CREATE_TEMP_INDEX", "SQLITE_CREATE_TEMP_TABLE", "SQLITE_CREATE_TEMP_TRIGGER",
        "SQLITE_CREATE_TEMP_VIEW", "SQLITE_CREATE_TRIGGER", "SQLITE_CREATE_VIEW", "SQLITE_DROP_INDEX",
        "SQLITE_DROP_TABLE", "SQLITE_DROP_TEMP_INDEX", "SQLITE_DROP_TEMP_TABLE", "SQLITE_DROP_TEMP_TRIGGER",
        "SQLITE_DROP_TEMP_VIEW", "SQLITE_DROP_TRIGGER", "SQLITE_DROP_VIEW", "SQLITE_ALTER_TABLE", "SQLITE_REINDEX",
        "SQLITE_ANALYZE", "SQLITE_ATTACH", "SQLITE_DETACH", "SQLITE_TRANSACTION", "SQLITE_SAVEPOINT",
        "SQLITE_CREATE_VTABLE", "SQLITE_DROP_VTABLE",
    )
    if hasattr(sqlite3, name)
)


class IllegalMove(ValueError):
    """A move that is not in MOVES."""


class LostLease(Exception):
    """A fenced write found another holder (or none): the slice ends."""


# ---- steps and the registry ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Step:
    """One step of the plan. `run(ctx)` and, for a probed step, `probe(ctx)` take a Context; `run` returns the
    step's result, a JSON object of counts and ids (ids as "<kind>:<id>", schema.SLEEP_REF_TABLES, or agenda ids);
    `probe` returns that result when the effect already happened, else None. `local`: the step works on this
    machine only (the STEP_DEADLINE applies). `when(db)`: the step is in plan(db) only while it holds (phase E's
    learn.N, while learning is at `propose`); None: always."""

    phase: str
    step: str
    kind: str
    run: Callable
    probe: Callable | None = None
    tries: int = TRIES
    local: bool = True
    when: Callable | None = None

    def __post_init__(self):
        if self.phase not in PHASES + (CLOSE_PHASE,):
            raise ValueError("bad_phase")
        # at most MAX_STEP characters: the submission tag "<cycle id>:<step>" (37 + len(step)) stays within the
        # orchestrator's 64 (S1-R security review L1)
        if not isinstance(self.step, str) or not _WORD.fullmatch(self.step) or len(self.step) > MAX_STEP:
            raise ValueError("bad_step")
        if self.kind not in KINDS:
            raise ValueError("bad_kind")
        if (self.kind == "probed") != (self.probe is not None) or not callable(
            self.run
        ):
            raise ValueError("bad_probe")
        if isinstance(self.tries, bool) or not isinstance(self.tries, int) or self.tries < 1:
            raise ValueError("bad_tries")
        if self.when is not None and not callable(self.when):
            raise ValueError("bad_when")


@dataclass(frozen=True)
class Wait:
    """What a working `own` step returns while its work is not finished (see the module docstring): `result` is kept
    as the step's row's result (a cursor of counts and ids), the try is not counted and the slice ends."""

    result: dict


@dataclass(frozen=True)
class Context:
    """What a step's function is given: the connection, the cycle row as read at this boundary (budget and spent as
    objects), the instant of the try, the slice's holder and the step itself."""

    db: sqlite3.Connection
    cycle: dict
    now: float
    holder: str
    step: Step

    @property
    def tag(self) -> str:
        """The orchestrator's idempotency tag of a submission by this step (spec 16.3: `request` of submit)."""
        return f"{self.cycle['id']}:{self.step.step}"


WORK: list[Step] = []  # the working steps, filled by register()
CLOSING: list[Step] = []  # the closing steps: the built-in ones (below), then the registered ones


def register(step: Step) -> Step:
    """Add a step to the plan (phase "close": to the closing steps, after the built-in ones). A (phase, step) pair is
    registered once (ValueError "step_twice")."""
    if not isinstance(step, Step):
        raise ValueError("bad_step")
    if any((s.phase, s.step) == (step.phase, step.step) for s in WORK + CLOSING):
        raise ValueError("step_twice")
    (CLOSING if step.phase == CLOSE_PHASE else WORK).append(step)
    return step


def plan(db=None) -> list[Step]:
    """The working steps in phase order (PHASES), each phase's in the order they were registered. Imports PLAN first
    when it exists (a literal import, as the pinned closure's static walk requires), so the module that defines the
    phases registers its steps without this module being edited. Returns the steps without `when`, and, given a
    connection `db`, the steps whose `when(db)` holds (each `when` asked once per call, so the learning setting is
    loaded once); plan() without a connection leaves every step with `when` out (the plan at learning off or
    observe)."""
    try:
        import neuroscifi.sleep.phases  # noqa: F401 - registers the working steps when it is imported
    except ModuleNotFoundError as error:
        if error.name != PLAN:
            raise
    held: dict = {}
    for s in WORK:
        if s.when is not None and db is not None and s.when not in held:
            held[s.when] = bool(s.when(db))
    steps = [s for s in WORK if s.when is None or held.get(s.when, False)]
    return sorted(steps, key=lambda s: PHASES.index(s.phase))


# ---- the cycle row --------------------------------------------------------------------------------------------------


def _decode(row) -> dict | None:
    if row is None:
        return None
    out = dict(zip(_COLUMNS, row))
    for key in ("budget", "spent", "report"):
        out[key] = json.loads(out[key])
    return out


def get(db, cycle_id) -> dict | None:
    """The cycle with this id (budget, spent and report as objects), or None."""
    return _decode(
        db.execute(
            f"SELECT {','.join(_COLUMNS)} FROM sleep_cycles WHERE id=?", (cycle_id,)
        ).fetchone()
    )


def current(db) -> dict | None:
    """The open cycle (at most one: the schema's unique index), or None."""
    return _decode(
        db.execute(
            f"SELECT {','.join(_COLUMNS)} FROM sleep_cycles WHERE {_OPEN_SQL}"
        ).fetchone()
    )


def history(db, limit=20) -> list[dict]:
    """The cycles, newest first (missed windows included); `limit` is clamped to 1..HISTORY_MAX (SQLite reads a
    negative LIMIT as none)."""
    return [
        _decode(r)
        for r in db.execute(
            f"SELECT {','.join(_COLUMNS)} FROM sleep_cycles ORDER BY window_start DESC, opened_at DESC LIMIT ?",
            (max(1, min(HISTORY_MAX, int(limit))),),
        ).fetchall()
    ]


def last_end(db, now) -> float | None:
    """The end of the last window recorded (any cycle, missed ones included) by a row not dated after `now`: window's
    `not_before`. A row opened after `now` was written while the clock was ahead (S1R_CODE_1 N2); it never holds back
    the next window (future_rows counts them)."""
    return db.execute("SELECT max(window_end) FROM sleep_cycles WHERE opened_at <= ?", (now,)).fetchone()[0]


def future_rows(db, now) -> int:
    """How many cycle rows are dated after `now` (opened while the clock was ahead): `nsf sleep status` says so."""
    return db.execute("SELECT count(*) FROM sleep_cycles WHERE opened_at > ?", (now,)).fetchone()[0]


def ends(cycle: dict) -> float:
    """When the cycle's work must end: its window end or its duration cap, the earlier."""
    cap = cycle["budget"].get("duration_minutes")
    if cap is None:
        return cycle["window_end"]
    return min(cycle["window_end"], cycle["opened_at"] + 60.0 * cap)


def over(budget: dict, spent: dict) -> bool:
    """Whether one of the budgets is spent."""
    return (
        spent.get("seconds", 0.0) >= 60.0 * budget["minutes"]
        or spent.get("tasks", 0) > budget["tasks"]
        or spent.get("requests", 0) >= budget["requests"]
        or spent.get("bytes", 0) >= budget["bytes"]
        or spent.get("model_calls", 0) > budget["model_calls"]
        or spent.get("money", 0.0) > budget["money"]
    )


def left(cycle: dict) -> dict:
    """What is left of each budget (never below 0); "seconds" is minutes of work left, in seconds."""
    budget, spent = cycle["budget"], cycle["spent"]
    return {
        "seconds": max(0.0, 60.0 * budget["minutes"] - spent.get("seconds", 0.0)),
        **{
            key: max(0, budget[key] - spent.get(key, 0))
            for key in ("tasks", "requests", "bytes", "model_calls")
        },
        "money": max(0.0, round(budget["money"] - spent.get("money", 0.0), 6)),
    }


def committed(db, cycle: dict) -> dict:
    """What the cycle's linked tasks hold of its task, request, byte and money caps (S1C_REVIEW H1): a finished task
    what it used, an unfinished one (queued included) the larger of what it used and its own budget (max_requests,
    max_bytes; money: max_queries x prices_usd.search + max_pages x prices_usd.page, the autonomy policy's price
    model), so tasks submitted together never hold more than the caps. A task whose usage or budget cannot be read
    holds the whole cap."""
    from ..webcortex import autonomy, scheduler
    from ..webcortex.types import TERMINAL_STATES, Budget

    out = {"tasks": 0, "requests": 0, "bytes": 0, "money": 0.0}
    rows = db.execute(
        "SELECT t.status, t.usage, t.budget FROM sleep_agenda a JOIN web_tasks t ON t.id = a.task_id "
        "WHERE a.last_cycle = ?",
        (cycle["id"],),
    ).fetchall()
    prices = autonomy.policy(db)["prices_usd"] if rows else {}
    for status, usage, budget in rows:
        out["tasks"] += 1
        try:
            used, limits = json.loads(usage or "{}"), json.loads(budget or "{}")
            held = {}
            for key in ("requests", "bytes"):
                held[key] = scheduler.traffic(used, key)
                if status not in TERMINAL_STATES:
                    held[key] = max(held[key], int(limits.get(f"max_{key}", 0) or 0))
                if held[key] < 0:
                    raise ValueError("negative_usage")
            held["money"] = autonomy.spend(used, prices)
            if status not in TERMINAL_STATES:
                own = Budget.from_json(limits)
                held["money"] = max(
                    held["money"],
                    own.max_queries * float(prices.get("search", 0.0)) + own.max_pages * float(prices.get("page", 0.0)),
                )
            if held["money"] < 0 or not math.isfinite(held["money"]):
                raise ValueError("negative_usage")
        except Exception:  # noqa: BLE001 - what cannot be read holds everything: nothing more is submitted
            held = {key: cycle["budget"][key] for key in ("requests", "bytes", "money")}
        for key in held:
            out[key] += held[key]
    out["money"] = round(out["money"], 6)
    return out


def left_now(db, cycle: dict) -> dict:
    """left(cycle), with the tasks, requests, bytes and money the cycle's linked tasks hold now (committed) taken off:
    what the next submission may take."""
    out, held = left(cycle), committed(db, cycle)
    for key in ("tasks", "requests", "bytes"):
        out[key] = max(0, min(out[key], cycle["budget"][key] - held[key]))
    out["money"] = max(0.0, round(min(out["money"], cycle["budget"]["money"] - held["money"]), 6))
    return out


def linked_tasks(db, cycle_id) -> list[tuple]:
    """(task id, status, usage) of the research tasks the cycle submitted (sleep_agenda.task_id)."""
    return db.execute(
        "SELECT t.id, t.status, t.usage FROM sleep_agenda a JOIN web_tasks t ON t.id = a.task_id "
        "WHERE a.last_cycle = ? ORDER BY a.created_at, a.id",
        (cycle_id,),
    ).fetchall()


def spent_now(db, cycle: dict, seconds: float | None = None) -> dict:
    """The cycle's spent record now: `seconds` (the stored minutes of work, or the given value) and the totals of its
    linked tasks."""
    out = {key: 0 for key in SPENT_KEYS} | {
        "seconds": round(
            cycle["spent"].get("seconds", 0.0) if seconds is None else seconds, 3
        ),
        "money": 0.0,
    }
    rows = linked_tasks(db, cycle["id"])
    if rows:
        from ..webcortex import autonomy, scheduler

        prices = autonomy.policy(db)["prices_usd"]
        for _, _, usage in rows:
            out["tasks"] += 1
            try:  # S1R_CODE_1 N1: a usage that cannot be read never stops a cycle from closing
                used = json.loads(usage or "{}")
                traffic = (
                    scheduler.traffic(used, "requests"),
                    scheduler.traffic(used, "bytes"),
                    autonomy.spend(used, prices),
                )
                if min(traffic) < 0 or not math.isfinite(traffic[2]):
                    raise ValueError("negative_usage")
            except Exception:  # noqa: BLE001 - counted, its traffic zero, and said (USAGE_UNREADABLE)
                out[USAGE_UNREADABLE] = out.get(USAGE_UNREADABLE, 0) + 1
                continue
            out["requests"] += traffic[0]
            out["bytes"] += traffic[1]
            out["money"] = round(out["money"] + traffic[2], 6)
    return out


def _dumps(value) -> str:
    """The one writer of sleep's JSON columns (budget, spent, report, step results): canonical JSON of a value
    refs.checked accepts in its strict mode, so every string in it is a fixed word or a reference a forget finds."""
    return json.dumps(refs.checked(value, strict=True), sort_keys=True, separators=(",", ":"), allow_nan=False)


def _held(db, value):
    """`value` without the references to records no longer held (governance.sleep_held), read inside the caller's
    write transaction, the one that stores it (S1R_CODE_1 N4): a forget committed before it is never undone."""
    from ..instance import governance

    return governance.sleep_held(db, value)


def _report_with(db, cycle_id, fields) -> str:
    """The cycle's report as stored NOW (inside the caller's write transaction) with `fields` merged in, without the
    references no longer held: a move or a note never writes back a copy read before a forget (S1R_CODE_1 N4)."""
    row = db.execute("SELECT report FROM sleep_cycles WHERE id=?", (cycle_id,)).fetchone()
    stored = _readable(row[0]) if row else {}
    return _dumps(_held(db, stored | fields))


def _readable(text) -> dict:
    """The stored report without the entries the strict writer would refuse now (a damaged row, or a word an earlier
    build wrote): what cannot be written back is dropped, entry by entry, so a move, a note or a cancel can always
    be stored and the cycle can always close."""
    try:
        stored = json.loads(text)
    except (TypeError, ValueError, RecursionError):
        return {}
    if not isinstance(stored, dict):
        return {}
    kept = {}
    for key, value in stored.items():
        try:
            refs.checked({key: value}, strict=True)
        except (ValueError, RecursionError):
            continue
        kept[key] = value
    return kept


def _holder() -> str:
    from ..webcortex import services

    return services.holder_id()


def _live(holder, lease_until, now) -> bool:
    """Whether a lease is held by a live slice: unexpired, and not by a process of this host that is gone."""
    if not holder:
        return False
    from ..webcortex import services

    return lease_until is not None and lease_until > now and services.holder_alive(holder) is not False


# ---- moves ----------------------------------------------------------------------------------------------------------


def legal(frm, to) -> bool:
    """Whether `frm` -> `to` is a move of the lifecycle (frm None: a new row)."""
    return (frm, to) in MOVES


def move(db, cycle: dict, to, now, *, holder, reason=None, clear=None) -> bool:
    """The one way a cycle changes state: one short transaction, compare-and-set on the state read (`cycle`) and on
    the holder. IllegalMove for a move not in MOVES. `reason`: the close reason of a closed state, or why the cycle
    closes (kept in report.closing until it completes). `clear`: the (request, request_at) this move applies, cleared
    with it (compare-and-set: a request written since is kept). True when the move was made."""
    frm = cycle["state"]
    if not legal(frm, to):
        raise IllegalMove(f"illegal_move {frm}->{to}")
    sets, params, fields = ["state=?"], [to], None
    if to in CLOSED:  # a clock that stepped back closes at the opening instant, never before it
        sets += ["closed_at=?", "close_reason=?", "holder=''", "lease_until=NULL", "phase=''"]
        params += [max(now, cycle["opened_at"]), reason or cycle["report"].get("closing") or "work_done"]
    elif to == "closing":
        sets += ["phase=?", "report=?"]
        params += [CLOSE_PHASE]
        fields = {"closing": reason}
    elif to == "yielding":
        sets += ["report=?"]
        fields = {"yielding": reason}
    where, wparams = "id=? AND state=? AND holder=?", [cycle["id"], frm, holder]
    if clear is not None:
        sets += ["request=''", "request_by=''", "request_at=NULL"]
        where += " AND request=? AND request_at IS ?"
        wparams += list(clear)
    with store.write(db):
        if fields is not None:  # merged into the report as stored now, never the copy read at the boundary
            params.append(_report_with(db, cycle["id"], fields))
        done = db.execute(
            f"UPDATE sleep_cycles SET {', '.join(sets)} WHERE {where}", params + wparams
        ).rowcount
        if done:
            store.bump_state_version(db)
    return bool(done)


# ---- opening --------------------------------------------------------------------------------------------------------


def _budget(cfg) -> dict:
    return config.budget(cfg) | {"duration_minutes": config.cap_minutes(cfg)}


def _insert(db, cfg, win, trigger, now, holder, report=None) -> dict:
    """Open a cycle for `win`: one BEGIN IMMEDIATE that first looks for an open cycle and, for a scheduled window,
    for a row of that window, and refuses ("taken", a normal return) when it finds one. Only then does it insert; the
    schema's triggers (one open cycle, one row per scheduled window) are the backstop, never the check."""
    cycle_id = "slc_" + secrets.token_hex(16)
    with store.write(db):
        if db.execute(f"SELECT 1 FROM sleep_cycles WHERE {_OPEN_SQL}").fetchone():
            return {"action": "taken", "reason": "cycle_open"}
        if trigger == "schedule" and _window_used(db, win):
            return {"action": "taken", "reason": "window_used"}
        db.execute(
            "INSERT INTO sleep_cycles(id,opened_at,window_start,window_end,trigger,state,intensity,budget,spent,"
            "holder,lease_until,report) VALUES(?,?,?,?,?,'running',?,?,?,?,?,?)",
            (
                cycle_id,
                now,
                win.start,
                win.end,
                trigger,
                cfg.intensity,
                _dumps(_budget(cfg)),
                _dumps({key: 0 for key in SPENT_KEYS} | {"seconds": 0.0, "money": 0.0}),
                holder or "",
                now + LEASE_SECONDS if holder else None,
                _dumps(report or {}),
            ),
        )
        store.bump_state_version(db)
    return {"action": "opened", "cycle": cycle_id}


def _window_used(db, win) -> bool:
    return db.execute(
        "SELECT 1 FROM sleep_cycles WHERE trigger='schedule' AND window_start=?", (win.start,)
    ).fetchone() is not None


def _record_missed(db, cfg, loaded, now) -> int:
    """Write a `missed` row for each window that passed entirely while sleep was on and has no row: windows from
    the later of when the setting was saved on and the end of the last recorded window, the last window.MISSED_LIMIT
    of them. Each window is looked up first inside the one write transaction, so however many callers do this at
    once there is one row per window (the schema's trigger is the backstop)."""
    if loaded.set_at is None:
        return 0
    tz, _ = window.zone(cfg.timezone)
    end = last_end(db, now)
    since = loaded.set_at if end is None else max(loaded.set_at, end)
    found = window.missed(cfg.schedule, tz, since, now)
    if not found:
        return 0
    written = 0
    with store.write(db):
        for win in found:
            if _window_used(db, win):
                continue
            written += db.execute(
                "INSERT INTO sleep_cycles(id,opened_at,window_start,window_end,trigger,state,intensity,budget,"
                "closed_at,close_reason) VALUES(?,?,?,?,'schedule','missed',?,?,?,'missed')",
                (
                    "slc_" + secrets.token_hex(16),
                    now,
                    win.start,
                    win.end,
                    cfg.intensity,
                    _dumps(_budget(cfg)),
                    now,
                ),
            ).rowcount
        if written:
            store.bump_state_version(db)
    return written


def start_now(db, now, *, by) -> dict:
    """The owner's "sleep now" (the CLI asks for confirmation first): open a cycle with trigger `manual` and window
    now to now + the duration cap, when admit(need="manual") passes and no cycle is open. {"action": "opened",
    "cycle"} or {"action": "refused" | "taken", "reason"}. The lease is not held: the next advance works on it."""
    if not isinstance(by, str) or not _BY.fullmatch(by):
        raise ValueError("bad_by")
    from . import admit

    loaded = config.load(db)
    why = admit.admit(db, now, need="manual")
    if why is not None:
        return {"action": "refused", "reason": why}
    cfg = loaded.config
    tz, _ = window.zone(cfg.timezone)
    win = window.manual(now, config.cap_minutes(cfg), tz)
    return _insert(db, cfg, win, "manual", now, "", report={"opened_by": by})


# ---- requests --------------------------------------------------------------------------------------------------------


def write_request(db, now, word, *, by) -> str | None:
    """Write the owner's request on the open cycle INSIDE the caller's write transaction (so turning sleep off and
    the cancel go together); the id of the cycle, or None when none is open. RuntimeError without a transaction. A
    pending `cancel` is never replaced by another word (16.15): the request is then not written (request() says
    cancel_pending)."""
    return _write_request(db, now, word, by=by)[0]


def _write_request(db, now, word, *, by) -> tuple[str | None, bool]:
    """(the open cycle's id or None, whether `word` was written)."""
    if not db.in_transaction:
        raise RuntimeError("write_request needs the caller's write transaction (store.write)")
    if word not in REQUESTS:
        raise ValueError("bad_request")
    if not isinstance(by, str) or not _BY.fullmatch(by):
        raise ValueError("bad_by")
    row = db.execute(f"SELECT id, opened_at FROM sleep_cycles WHERE {_OPEN_SQL}").fetchone()
    if row is None:
        return None, False
    written = db.execute(  # a clock that stepped back asks at the opening instant, never before it
        "UPDATE sleep_cycles SET request=?, request_by=?, request_at=? WHERE id=? AND (request != 'cancel' OR ?)",
        (word, by, max(now, row[1]), row[0], word == "cancel"),
    ).rowcount
    if written:
        store.bump_state_version(db)
    return row[0], bool(written)


def save_settings(db, cfg, now, *, by) -> dict:
    """Save the sleep settings (config.write_row) and, when they turn sleep off with a cycle open, that cycle's cancel
    request, in ONE transaction; then the cancel is applied at once when no slice holds the cycle (a running slice
    applies it at its next step boundary). {"loaded": config.Loaded, "cancel": None or what apply_now returned}. The
    one writer of the setting for `nsf sleep config | schedule` and the console's settings route."""
    with store.write(db):
        config.write_row(db, cfg, now, by=by)
        asked = None if cfg.enabled else write_request(db, now, "cancel", by=by)
    return {"loaded": config.load(db), "cancel": apply_now(db, now) if asked else None}


def request(db, now, word, *, by) -> dict:
    """The owner's `pause`, `resume`, `wake` or `cancel`: written in one short transaction, then applied at once
    when no live slice holds the cycle (a running slice applies it at its next step boundary). {"cycle": id or
    None, "applied": bool, "state": the state after, "reason": why not applied (no_cycle, slice_running, or the
    refusal of a resume, or cancel_pending: a cancel is pending and is not replaced, the cancel is what applies)}."""
    with store.write(db):
        cycle_id, written = _write_request(db, now, word, by=by)
    if cycle_id is None:
        return {"cycle": None, "applied": False, "state": None, "reason": "no_cycle"}
    out = apply_now(db, now)
    return out if written else out | {"applied": False, "reason": "cancel_pending"}


def apply_now(db, now) -> dict:
    """Apply the open cycle's request at once when no live slice holds it: take the lease, apply, release."""
    cycle = current(db)
    if cycle is None:
        return {"cycle": None, "applied": False, "state": None, "reason": "no_cycle"}
    holder = _holder()
    if _take(db, cycle, holder, now) is not None:
        return {"cycle": cycle["id"], "applied": False, "state": cycle["state"], "reason": "slice_running"}
    try:
        cycle = get(db, cycle["id"])
        asked = cycle["request"]
        cycle = _apply_request(db, cycle, holder, now)
    except BaseException:
        _release_after_error(db, cycle["id"] if cycle else None, holder)
        raise
    _release(db, cycle["id"] if cycle else None, holder)
    after = get(db, cycle["id"]) if cycle else None
    applied = bool(asked) and (after is None or after["request"] == "")
    return {
        "cycle": after["id"] if after else None,
        "applied": applied,
        "state": after["state"] if after else None,
        "reason": None if applied or after is None else _waits(after),
    }


def _waits(cycle) -> str | None:
    """Why the cycle's request is still pending right after it was applied (S1R_CODE_1 N10: the reason true now, never
    a report.waiting an earlier refusal left): a pause of a yielding cycle waits for it to run (PAUSE_WAITS); a resume
    that admit refused just now, that refusal (report.waiting, written by this apply); another request written while
    this one applied (REQUEST_CHANGED: it is applied by the command that wrote it). None with nothing pending."""
    word, state = cycle["request"], cycle["state"]
    if not word:
        return None
    if word == "pause" and state == "yielding":
        return PAUSE_WAITS
    if word == "resume" and state == "paused" and cycle["report"].get("waiting"):
        return cycle["report"]["waiting"]
    return REQUEST_CHANGED


def _apply_request(db, cycle, holder, now) -> dict:
    """Apply the request of `cycle` (as read at this boundary); the cycle row after. Each case is one compare-and-set
    with the request it read, so a request written since is never lost."""
    word = cycle["request"]
    if not word:
        return cycle
    asked = (word, cycle["request_at"])
    state = cycle["state"]
    if word == "cancel":
        _cancel(db, cycle, holder, now, asked)
    elif word == "wake" and state in ("running", "paused", "yielding"):
        move(db, cycle, "closing", now, holder=holder, reason="wake", clear=asked)
    elif word == "pause" and state == "running":
        move(db, cycle, "paused", now, holder=holder, clear=asked)
    elif word == "pause" and state == "yielding":
        return cycle  # it applies when the cycle runs again
    elif word == "resume" and state == "paused":
        from . import admit

        why = admit.admit(db, now, need=cycle["id"])
        if why is None:
            move(db, cycle, "running", now, holder=holder, clear=asked)
        else:
            _note(db, cycle, holder, {"waiting": why})
    else:  # it cannot apply in this state: cleared, with nothing else changed
        with store.write(db):
            db.execute(
                "UPDATE sleep_cycles SET request='', request_by='', request_at=NULL WHERE id=? AND holder=? "
                "AND request=? AND request_at IS ?",
                (cycle["id"], holder, *asked),
            )
    return get(db, cycle["id"])


def _note(db, cycle, holder, fields) -> None:
    with store.write(db):
        db.execute(
            "UPDATE sleep_cycles SET report=? WHERE id=? AND holder=?",
            (_report_with(db, cycle["id"], fields), cycle["id"], holder),
        )


def _cancel(db, cycle, holder, now, asked) -> None:
    """The owner's cancel: the cancel of the unfinished linked tasks is requested, then the cycle is cancelled and its
    lease released in one compare-and-set, and in the same transaction its open agenda items become `deferred`
    (16.14: they go back to admission), and its items whose task already finished get that task's outcome (VAL_CODE 9:
    no item stays `submitted` for good); no other closing step. report.cancelled_by keeps who asked (request_by)."""
    _cancel_tasks_of(db, cycle["id"], now)
    with store.write(db):
        if db.execute(
            "UPDATE sleep_cycles SET state='cancelled', closed_at=?, close_reason='cancelled', holder='', "
            "lease_until=NULL, phase='', request='', request_by='', request_at=NULL, spent=?, report=? "
            "WHERE id=? AND holder=? AND state=? AND request=? AND request_at IS ?",
            (
                max(now, cycle["opened_at"]),
                _dumps(spent_now(db, cycle)),
                _report_with(db, cycle["id"], {"cancelled_by": cycle["request_by"]}),
                cycle["id"],
                holder,
                cycle["state"],
                *asked,
            ),
        ).rowcount:
            _settle_finished(db, cycle["id"], now)
            _defer(db, cycle["id"], now)
            store.bump_state_version(db)


def _settle_finished(db, cycle_id, now) -> None:
    """Inside the caller's transaction: the cycle's `submitted` items whose task finished get its outcome
    (phases.settle_finished, what the harvest and the closing outcomes step write); when a task's result cannot be
    read, those items become `deferred` instead, so a cancel always applies."""
    from . import phases

    db.execute("SAVEPOINT sleep_cancel_outcomes")
    try:
        phases.settle_finished(db, cycle_id, now)
    except Exception as exc:  # noqa: BLE001 - a result that cannot be read never blocks the cancel
        db.execute("ROLLBACK TO sleep_cancel_outcomes")
        log.warning("sleep could not read a finished task's outcome (%s); its item is deferred", type(exc).__name__)
        db.execute(
            "UPDATE sleep_agenda SET status='deferred', updated_at=max(updated_at, ?) WHERE last_cycle=? AND "
            "status='submitted'",
            (now, cycle_id),
        )
    db.execute("RELEASE sleep_cancel_outcomes")


# ---- the lease -------------------------------------------------------------------------------------------------------


def _take(db, cycle, holder, now) -> str | None:
    """Take the cycle's lease for `holder`: None when taken, "busy" while a live slice holds it."""
    old = cycle["holder"]
    if old != holder and _live(old, cycle["lease_until"], now):
        return "busy"
    fields = {}
    if old and old != holder:  # a slice that stopped: when, kept for `interrupted` (whoever takes it over)
        fields = {"taken_over_at": now}
    with store.write(db):
        taken = db.execute(
            f"UPDATE sleep_cycles SET holder=?, lease_until=?, report=? WHERE id=? AND holder=? AND {_OPEN_SQL}",
            (holder, now + LEASE_SECONDS, _report_with(db, cycle["id"], fields), cycle["id"], old),
        ).rowcount
    return None if taken else "busy"


def _release(db, cycle_id, holder) -> None:
    if cycle_id is None:
        return
    with store.write(db):
        db.execute(
            "UPDATE sleep_cycles SET holder='', lease_until=NULL WHERE id=? AND holder=?",
            (cycle_id, holder),
        )


def _release_after_error(db, cycle_id, holder) -> None:
    """Release on the way out of an error: a release that fails itself is logged, never raised over the error."""
    try:
        _release(db, cycle_id, holder)
    except Exception as exc:  # noqa: BLE001 - the original error is the one that propagates
        log.warning("sleep could not release its lease (%s); it expires by itself", type(exc).__name__)


def _fenced(db, cycle_id, holder) -> dict:
    """The cycle, read inside the caller's transaction; LostLease when `holder` no longer holds it."""
    cycle = get(db, cycle_id)
    if cycle is None or cycle["holder"] != holder:
        raise LostLease(cycle_id)
    return cycle


def _resident() -> int:
    """This process's resident memory in bytes (Linux: /proc/self/statm; elsewhere the peak, ru_maxrss)."""
    try:
        with open("/proc/self/statm", "rb") as handle:
            return int(handle.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, IndexError):
        import resource
        import sys

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak if sys.platform == "darwin" else peak * 1024


# ---- the step engine -------------------------------------------------------------------------------------------------


def _row_of(db, cycle_id, step) -> tuple | None:
    return db.execute(
        "SELECT state, tries FROM sleep_steps WHERE cycle_id=? AND phase=? AND step=?",
        (cycle_id, step.phase, step.step),
    ).fetchone()


def _write_step(db, cycle_id, step, state, now, *, tries, reason="", result=None):
    """The step's row: inserted the first time (a plain insert), updated after (a try `started` moves started_at)."""
    finished = None if state == "started" else now
    key = (cycle_id, step.phase, step.step)
    if result:  # checked inside the transaction that stores it: a reference a forget removed meanwhile is dropped
        result = _held(db, result)
    if _row_of(db, cycle_id, step) is None:
        db.execute(
            "INSERT INTO sleep_steps(cycle_id,phase,step,state,reason,tries,started_at,finished_at,result) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (*key, state, reason, tries, now, finished, _dumps(result or {})),
        )
        return
    db.execute(  # an end never before the start (a clock that stepped back ends the step at its start)
        "UPDATE sleep_steps SET state=?, reason=?, tries=?, finished_at=CASE WHEN ? IS NULL THEN NULL ELSE "
        "max(?, started_at) END, result=?, started_at=CASE WHEN ?='started' THEN ? ELSE started_at END "
        "WHERE cycle_id=? AND phase=? AND step=?",
        (state, reason, tries, finished, finished, _dumps(result or {}), state, now, *key),
    )


def _next_step(db, cycle_id, steps) -> Step | None:
    ended = {
        (p, s)
        for p, s in db.execute(
            "SELECT phase, step FROM sleep_steps WHERE cycle_id=? AND state!='started'",
            (cycle_id,),
        )
    }
    return next((s for s in steps if (s.phase, s.step) not in ended), None)


class _Failed(Exception):
    def __init__(self, word):
        super().__init__(word)
        self.word = word


def _result(value) -> dict:
    if not isinstance(value, dict):
        raise _Failed("bad_result")
    _dumps(value)
    return value


def _guard(db, began, why) -> None:
    """Interrupt the connection's statements once the step's try has passed STEP_DEADLINE (why["word"] = deadline)."""

    def handler():
        if _monotonic() - began > STEP_DEADLINE:
            why["word"] = "deadline"
            return 1
        return 0

    db.set_progress_handler(handler, 1000)


def _read_only(why):
    """A pure step's authorizer: any write is refused (why["word"] = pure_wrote)."""

    def authorizer(action, *args):
        if action in _WRITE_ACTIONS:
            why["word"] = "pure_wrote"
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    return authorizer


def _unguard(db) -> None:
    db.set_progress_handler(None, 1000)
    db.set_authorizer(None)


def _run_step(db, cycle, step, holder, clock) -> str:
    """One try of `step`: "done", "retry" (the try failed; the row stays `started`), "deadline" (the try failed on
    STEP_DEADLINE: the slice ends) or "failed" (out of tries)."""
    cycle_id = cycle["id"]
    now = clock()
    with store.write(db):
        cycle = _fenced(db, cycle_id, holder)
        row = _row_of(db, cycle_id, step)
        tries = row[1] if row else 0
        if tries >= step.tries:
            _write_step(db, cycle_id, step, "failed", now, tries=tries, reason="out_of_tries")
            return "failed"
        tries += 1
        _write_step(db, cycle_id, step, "started", now, tries=tries)
        db.execute(
            "UPDATE sleep_cycles SET phase=? WHERE id=? AND holder=?",
            (step.phase, cycle_id, holder),
        )
    ctx = Context(db, cycle, now, holder, step)
    began = _monotonic()
    why = {}
    try:
        if step.kind == "pure":
            db.execute("BEGIN")  # deferred: a read snapshot; the owner's writes are never blocked by it
            try:
                _fenced(db, cycle_id, holder)
                before = db.total_changes
                db.set_authorizer(_read_only(why))
                if step.local:
                    _guard(db, began, why)
                try:
                    result = _result(step.run(ctx))
                finally:
                    _unguard(db)
                if why.get("word") == "pure_wrote" or db.total_changes != before:
                    raise _Failed("pure_wrote")
            finally:
                if db.in_transaction:
                    db.execute("ROLLBACK")
            if step.local and _monotonic() - began > STEP_DEADLINE:
                raise _Failed("deadline")
            with store.write(db):
                _fenced(db, cycle_id, holder)
                _write_step(db, cycle_id, step, "done", clock(), tries=tries, result=result)
            return "done"
        if step.kind == "own":
            with store.write(db):
                _fenced(db, cycle_id, holder)
                _guard(db, began, why)  # it holds the write lock: always interrupted at the deadline
                try:
                    value = step.run(ctx)
                    waiting = isinstance(value, Wait) and step.phase != CLOSE_PHASE
                    result = _result(value.result if waiting else value)
                finally:
                    _unguard(db)
                if _monotonic() - began > STEP_DEADLINE:
                    raise _Failed("deadline")
                if waiting:  # not finished: committed with the row `started`, this try not counted
                    _write_step(db, cycle_id, step, "started", clock(), tries=tries - 1, reason="waiting",
                                result=result)
                    return "waiting"
                _write_step(db, cycle_id, step, "done", clock(), tries=tries, result=result)
            return "done"
        result = step.probe(ctx) if step.kind == "probed" else None
        result = _result(step.run(ctx) if result is None else result)
        late = step.local and _monotonic() - began > STEP_DEADLINE
        with store.write(db):
            _fenced(db, cycle_id, holder)
            _write_step(
                db,
                cycle_id,
                step,
                "done",
                clock(),
                tries=tries,
                reason="over_deadline" if late else "",
                result=result,
            )
        return "done"
    except LostLease:
        raise
    except Exception as exc:  # noqa: BLE001 - a failed try is recorded with a fixed word and its type is logged
        word = exc.word if isinstance(exc, _Failed) else why.get("word", "error")
        log.warning("sleep step %s.%s failed (%s)", step.phase, step.step, type(exc).__name__)
        with store.write(db):
            _fenced(db, cycle_id, holder)
            _write_step(db, cycle_id, step, "started", now, tries=tries, reason=word)
        return "deadline" if word == "deadline" else "retry"


# ---- the closing steps (built in) ------------------------------------------------------------------------------------


def _unfinished(db, cycle_id) -> list[str]:
    return [tid for tid, status, _ in linked_tasks(db, cycle_id) if status not in _FINISHED_TASK]


def _tagged(db, cycle_id) -> list[str]:
    """The unfinished tasks queued with one of this cycle's step tags (Context.tag of its probed steps), linked or not:
    a re-check is submitted and linked in two transactions, so a crash between them leaves its task unlinked until
    the probe runs (VAL_SEC N4)."""
    from ..webcortex import orchestrator

    out = []
    for step in plan():
        if step.kind != "probed":
            continue
        task_id = orchestrator.by_request(db, None, f"{cycle_id}:{step.step}")
        if task_id is None or task_id in out:
            continue
        row = db.execute("SELECT status FROM web_tasks WHERE id=?", (task_id,)).fetchone()
        if row is not None and row[0] not in _FINISHED_TASK:
            out.append(task_id)
    return out


def _cancel_tasks_of(db, cycle_id, now) -> list[str]:
    """Request the cancel of the cycle's unfinished linked tasks and of the unfinished tasks of its step tags
    (_tagged) (orchestrator.cancel: a queued task is cancelled at once, a running one stops at its next stop check).
    A cancel that fails sets the task's stop flag (cancel_requested), as governance.purge_sleep does. Safe to run
    twice."""
    from ..instance.errors import NotFound
    from ..webcortex import orchestrator, state
    from ..webcortex.types import TERMINAL_STATES

    asked = []
    unfinished = _unfinished(db, cycle_id)
    for task_id in unfinished + [t for t in _tagged(db, cycle_id) if t not in unfinished]:
        try:
            orchestrator.cancel(db, task_id, now)
        except NotFound:  # forgotten meanwhile: nothing to stop
            continue
        except Exception as exc:  # noqa: BLE001 - a cycle can always close (S1R_CODE_1 N1): a cancel that fails
            # (a usage the settlement cannot read) sets the task's stop flag, which its next stop check reads, so it
            # never runs outside a window even once its agenda link is gone (VAL_SEC N3)
            log.warning("sleep could not cancel a research task (%s); its stop flag is set", type(exc).__name__)
            with store.write(db):
                row = db.execute("SELECT status FROM web_tasks WHERE id=?", (task_id,)).fetchone()
                flagged = row is not None and row[0] not in TERMINAL_STATES
                if flagged:
                    state.update_task(db, task_id, now, cancel_requested=1)
                    store.bump_state_version(db)
            if not flagged:
                continue
        asked.append(task_id)
    return asked


def _cancel_tasks(ctx) -> dict:
    return {"tasks": [refs.ref("task", t) for t in _cancel_tasks_of(ctx.db, ctx.cycle["id"], ctx.now)]}


def _defer(db, cycle_id, now) -> list[str]:
    """The cycle's agenda items whose task did not finish (or that never got one) become `deferred`: they go back to
    admission like any other subject (16.2). Inside the caller's transaction; the ids."""
    rows = db.execute(
        "SELECT a.id FROM sleep_agenda a LEFT JOIN web_tasks t ON t.id = a.task_id WHERE a.last_cycle=? AND "
        "a.status IN ('intent','submitted') AND (a.task_id IS NULL OR t.id IS NULL OR "
        "t.status NOT IN ('completed','partial','failed')) ORDER BY a.created_at, a.id",
        (cycle_id,),
    ).fetchall()
    ids = [r[0] for r in rows]
    for item in ids:
        db.execute(
            "UPDATE sleep_agenda SET status='deferred', updated_at=max(updated_at, ?) WHERE id=?",
            (now, item),
        )
    return ids


def _defer_items(ctx) -> dict:
    return {"deferred": _defer(ctx.db, ctx.cycle["id"], ctx.now)}


def _total(ctx) -> dict:
    spent = spent_now(ctx.db, ctx.cycle)
    ctx.db.execute(
        "UPDATE sleep_cycles SET spent=? WHERE id=? AND holder=?",
        (_dumps(spent), ctx.cycle["id"], ctx.holder),
    )
    return {"spent": spent}


CLOSING += [
    Step(CLOSE_PHASE, "cancel_tasks", "safe", _cancel_tasks),
    Step(CLOSE_PHASE, "defer_items", "own", _defer_items),
    Step(CLOSE_PHASE, "spent", "own", _total),
]


# ---- advance ---------------------------------------------------------------------------------------------------------


def _instant(value) -> float | None:
    """A recorded instant as a number, or None when it is missing or not a finite number (a damaged report never
    raises here)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def _alive_before(db, end) -> float | None:
    """The last sign of life of this individual at or before `end`: the latest write of a research task's progress
    (web_tasks.updated_at; a running task renews its lease after every fetch and search round, at least every
    orchestrator.LEASE_SECONDS)."""
    return db.execute("SELECT max(updated_at) FROM web_tasks WHERE updated_at <= ?", (end,)).fetchone()[0]


def _closing_due(cycle, now, seen, db=None) -> str | None:
    """Why an open cycle that is not closing must close now, or None. `seen`: the step boundary recorded before this
    one (report.seen; None: never).

    After its end, the cycle closes `interrupted` when a slice that stopped was taken over at or after the end, or when
    nothing was seen alive near the end: its last boundary is more than CLEAN_GAP before the end AND (with `db`) so is
    the individual's last sign of life (_alive_before). S1R_CODE_1 N7: under the tick timer a long pass runs research
    inline after its slice, and systemd skips the runs that fall due meanwhile, so the next slice can come well after
    the end with nothing stopped; that pass's research kept writing its progress, a machine that was off or a process
    that died wrote nothing. A cycle opened more than CLEAN_GAP after `now` (the clock was ahead when it opened, N2)
    closes `clock_moved`: its window cannot be reached again."""
    if now < cycle["opened_at"] - CLEAN_GAP:
        return "clock_moved"
    end = ends(cycle)
    if now >= end:
        taken, seen = _instant(cycle["report"].get("taken_over_at")), _instant(seen)
        if taken is not None and taken >= end:
            return "interrupted"
        if seen is None:
            return "interrupted"
        if seen < end - CLEAN_GAP:
            alive = _instant(_alive_before(db, end)) if db is not None else None
            if alive is None or alive < end - CLEAN_GAP:
                return "interrupted"
        if cycle["state"] == "paused":
            return "pause_ended"
        return "window_end" if now >= cycle["window_end"] else "duration_cap"
    if over(cycle["budget"], cycle["spent"]):
        return "budget_spent"
    return None


def advance(db, now) -> dict:
    """The one entry point of every scheduler: one bounded slice. With sleep off (no `sleep` settings row, or one
    that says off or cannot be read) and no open cycle it returns at once after ONE read (the setting and whether a
    cycle is open, in one statement), writing nothing ({"action": "off"}). Otherwise it
    records missed windows (sleep on), opens a cycle when a window is open and admit passes, continues an open cycle
    from its step rows and closes it when due. Returns {"action", "cycle", "state", "reason", "steps", "missed"}:
    action off | no_window | refused | busy | worked | lost."""
    text, is_open = db.execute(
        f"SELECT (SELECT value FROM meta WHERE key=?), EXISTS(SELECT 1 FROM sleep_cycles WHERE {_OPEN_SQL})",
        (config.META_KEY,),
    ).fetchone()
    if text is None and not is_open:
        return {"action": "off"}
    loaded = config.Loaded(config.SleepConfig()) if text is None else config.parse(text)
    cfg = loaded.config
    if not cfg.enabled and not is_open:
        return {"action": "off"}
    cycle = current(db)
    out = {"action": None, "cycle": None, "state": None, "reason": None, "steps": [], "missed": 0}
    if cfg.enabled:
        out["missed"] = _record_missed(db, cfg, loaded, now)
    holder = _holder()
    if cycle is None:
        tz, _ = window.zone(cfg.timezone)
        win = window.open_at(cfg.schedule, tz, now, not_before=last_end(db, now))
        if win is None:
            return out | {"action": "no_window"}
        from . import admit

        why = admit.admit(db, now, need="window")
        if why is not None:
            return out | {"action": "refused", "reason": why}
        opened = _insert(db, cfg, win, "schedule", now, holder)
        if opened["action"] != "opened":
            return out | {"action": "busy", "reason": opened["reason"]}
        cycle = get(db, opened["cycle"])
    elif _take(db, cycle, holder, now) is not None:
        return out | {"action": "busy", "cycle": cycle["id"], "state": cycle["state"]}
    out |= {"action": "worked", "cycle": cycle["id"]}
    began = _monotonic()
    try:
        out = _slice(db, cycle["id"], holder, now, out)
    except LostLease:
        return out | {"action": "lost"}
    except BaseException:  # KeyboardInterrupt and SystemExit too; a failing release never hides the error
        _release_after_error(db, cycle["id"], holder)
        raise
    _release(db, cycle["id"], holder)
    return _after_release(db, cycle["id"], now + (_monotonic() - began), out)


def _after_release(db, cycle_id, now, out) -> dict:
    """S1R_SECURITY_1 M1: a request the slice did not read (written during a step that hit its deadline, or between
    the slice's last boundary and its release) applies before advance returns, as an owner command with no live
    holder applies it: at once (apply_now). A pause of a yielding cycle still waits for it to run (16: it applies when
    the cycle works again); out's state and reason become what holds after it."""
    pending = current(db)
    if pending is None or pending["id"] != cycle_id or not pending["request"]:
        return out
    if (pending["request"], pending["state"]) == ("pause", "yielding"):
        return out
    applied = apply_now(db, now)
    if not applied["applied"]:
        return out
    after = get(db, cycle_id)
    return out | {"state": after["state"], "reason": after["close_reason"] or out.get("reason")}


def _slice(db, cycle_id, holder, now, out) -> dict:
    started = _monotonic()
    last = started

    def clock():
        return now + (_monotonic() - started)

    ran = False  # a step ran since the last boundary: the slice's bounds are read
    while True:
        tick = _monotonic()
        t = now + (tick - started)
        with store.write(db):
            cycle = _fenced(db, cycle_id, holder)
            if not config.load(db).config.enabled and cycle["request"] != "cancel":
                # 16.15: a setting that reads off (or damaged) at a step boundary is a cancel
                at = max(t, cycle["opened_at"])
                db.execute(
                    "UPDATE sleep_cycles SET request='cancel', request_by=?, request_at=? WHERE id=? AND holder=?",
                    (SETTING_OFF_BY, at, cycle_id, holder),
                )
                cycle |= {"request": "cancel", "request_by": SETTING_OFF_BY, "request_at": at}
            seen = cycle["report"].get("seen")  # the boundary before this one (this slice's or an earlier one's)
            seconds = cycle["spent"].get("seconds", 0.0) + (
                tick - last if cycle["state"] == "running" else 0.0
            )
            cycle["spent"] = cycle["spent"] | {"seconds": round(seconds, 3)}  # what a cancel now records
            # merged into the report as stored, without what the strict writer refuses now (VAL_ARCH 2: a stored
            # entry it refuses never stops every slice, so the cycle can always close)
            text = _report_with(db, cycle_id, {"seen": max(t, cycle["opened_at"])})
            cycle["report"] = json.loads(text)
            db.execute(
                "UPDATE sleep_cycles SET lease_until=?, report=? WHERE id=? AND holder=?",
                (t + LEASE_SECONDS, text, cycle_id, holder),
            )
        last = tick
        out |= {"state": cycle["state"]}
        if cycle["request"]:  # S1R_CODE_1 N1: the setting and the request before anything is counted
            cycle = _apply_request(db, cycle, holder, t)
            if cycle["state"] in CLOSED:
                return out | {"state": cycle["state"], "reason": cycle["close_reason"]}
            if cycle["holder"] != holder:
                raise LostLease(cycle_id)
        with store.write(db):  # then what was spent, counted
            cycle = _fenced(db, cycle_id, holder)
            cycle["spent"] = spent_now(db, cycle, seconds)
            db.execute(
                "UPDATE sleep_cycles SET spent=? WHERE id=? AND holder=?",
                (_dumps(cycle["spent"]), cycle_id, holder),
            )
        if ran:
            ran = False
            if _monotonic() - started >= SLICE_SECONDS:
                return out | {"state": cycle["state"], "reason": "slice_time"}
            if _resident() > RESIDENT_LIMIT:
                return out | {"state": cycle["state"], "reason": "resident_size"}
        state = cycle["state"]
        if state in ("running", "paused", "yielding"):
            why = _closing_due(cycle, t, seen, db)
            if why is not None:
                move(db, cycle, "closing", t, holder=holder, reason=why)
                continue
        if state == "paused":
            return out | {"state": state}
        if state in ("running", "yielding"):
            from . import admit

            why = admit.admit(db, t, need=cycle_id)
            if why is not None:
                if state == "running":
                    move(db, cycle, "yielding", t, holder=holder, reason=why)
                elif cycle["report"].get("yielding") != why:  # the refusal true now (VAL_CODE 11)
                    _note(db, cycle, holder, {"yielding": why})
                return out | {"state": "yielding", "reason": why}
            if state == "yielding":
                move(db, cycle, "running", t, holder=holder)
                continue
            step = _next_step(db, cycle_id, plan(db))  # read at each boundary: a setting may change the plan
            if step is None:
                move(db, cycle, "closing", t, holder=holder, reason="work_done")
                continue
            if _monotonic() - started >= SLICE_SECONDS:  # the slice bound, read before every try
                return out | {"state": state, "reason": "slice_time"}
            done = _run_step(db, cycle, step, holder, clock)
            out["steps"].append({"step": f"{step.phase}.{step.step}", "try": done})
            ran = True
            if done == "deadline":  # never tried again in the same slice
                return out | {"state": state, "reason": "step_deadline"}
            if done == "waiting":  # its work goes on outside the slice (research tasks): the next slice looks again
                return out | {"state": state, "reason": "waiting"}
            if done == "failed":
                move(db, get(db, cycle_id), "closing", clock(), holder=holder, reason="step_failed")
        elif state == "closing":
            from .. import background

            background.allowed(db, "sleep.close")  # maintenance: never held; asked so the scans see the activity
            step = _next_step(db, cycle_id, CLOSING)
            if step is None:
                move(db, cycle, "completed", t, holder=holder)
                final = get(db, cycle_id)
                return out | {"state": final["state"], "reason": final["close_reason"]}
            if _monotonic() - started >= SLICE_SECONDS:
                return out | {"state": state, "reason": "slice_time"}
            done = _run_step(db, cycle, step, holder, clock)
            out["steps"].append({"step": f"{step.phase}.{step.step}", "try": done})
            ran = True
            if done == "deadline":
                return out | {"state": state, "reason": "step_deadline"}
