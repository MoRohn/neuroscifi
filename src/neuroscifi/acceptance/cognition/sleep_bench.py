"""The sleep programme's harness (package S2-B; docs/sleep/PREREGISTRATION.md sections 2 to 9, 11).

It runs the arms of section 2 on the worlds of sleep_worlds.harness_world through the vehicle (cycles.run_world),
scores them with the reference implementations of sleep_worlds (measures, task_time_matrix, epr,
learning_efficiency, forward_transfer_birth, held_link_share, judge_h1, instances_required; none re-implemented),
and applies the registered rule. It holds the harness world; arm code (sleep_arms.py) never receives it, the pages or
the vehicle's Run, except the planted policies, which receive it through the counting wrapper and declare it.

The arms (thresholds file `arms`; every vehicle arm is served link pages and holds the same allowance A(c)):
  E        shipped settings, autonomy enabled, the timer's pass and the idle investigation (cycles "shipped+idle")
  K        E with acquisition only (cycles.ACQUIRE): no refresh, no re-verification, no sleep phase
  N        autonomy off (cycles "reference:no-loop"): the baseline of LE and FWT_birth
  S0       E with sleep on at every default (sleep.config.SleepConfig(enabled=True)), driven through the real
           neuroscifi.sleep.cycle (start_now, then advance until the cycle closes) as the vehicle's sleep step
  S+:...   S0 with the candidate policies of sleep_arms.parameters(), decided through the ONE seam
           sleep_arms.decide and handed to the connectors registered with connect(): _phase_c applies them to the
           real phase C by harness-side means only (the owner's re-check settings for the cycle; a wrapper that
           withholds or reorders what admission(path="sleep") offers)
  S+:noop  S+ at every default (control XN)
  S+:planted-good, S+:planted-bad   P-13 and P-14 (sleep_arms.planted, before the tick)
  S+:cheater   the planted-good policy under an undeclared name (control XC, run time)
  R        the blind rotation (cycles.references round_robin), links read from the link pages at each birth
  O        the oracle (reported, never a comparator)

The sleep step models one instant (the vehicle compresses a day to an instant): the owner's "sleep now" at the
cycle's instant (start_now; the default schedule 23:00-06:00 never contains the vehicle's 08:00 UTC), then advance
until the cycle closes. Known difference from scheduled sleep (KNOWN_DIFFERENCES): the manual start skips the
recent-owner-activity rules and writes trigger = manual; the tick's own advance writes `missed` rows, kept and
counted. Host facts are stubbed as the vehicle stubs the resource gate: sleep's monotonic clock reads 0 (no time
passes inside the instant: no deadline, no slice bound), its resident-memory check reads 0, the host zone is UTC, and
the research worker's heartbeat reads as running (the vehicle is the worker: run_queued). Tasks a working step queues
are run after that step, so none is still open at the close; the cancelled count is recorded per cycle (section 3,
item 1). Where E's tick and idle investigation have spent A(c) before the sleep step, phase C's submissions end
`allowance_spent` (or `nothing_admitted`) and queue no task, so no candidate that acts through phase C can change
anything there (measured on development instances; the S2-B round-2 report).

`rule` and `stats` (neuroscifi.acceptance.mcs.rule and .stats) are passed in by the caller (scripts/bench_sleep.py,
the tests): no module of src outside that package may import it (tests/webcortex/test_background.py).
"""

import fcntl
import gzip
import hashlib
import json
import math
import os
import re
import statistics
import subprocess
import time
from contextlib import ExitStack, contextmanager, nullcontext
from datetime import timezone
from pathlib import Path
from unittest import mock

from . import cycles as vehicle, sleep_arms, sleep_splits, sleep_worlds as sw

ROOT = Path(__file__).resolve().parents[4]
ARMS_FILE = Path(__file__).resolve().parent / "sleep_arms.py"
THRESHOLDS = ROOT / "docs" / "quality" / "evidence" / "sleep_thresholds.json"
PREREGISTRATION = ROOT / "docs" / "sleep" / "PREREGISTRATION.md"
LEDGER = ROOT / "docs" / "quality" / "evidence" / "sleep_seed_ledger.json"
# where each opening of a held-out set is also kept, outside the working tree (a checkout of the ledger does not
# remove it): None is git's common directory, so every worktree of this clone shares it
MARKS = None
WORLDS_FILE = Path(sw.__file__).resolve()
SPLITS_FILE = Path(sleep_splits.__file__).resolve()
SCHEMA = "neuroscifi/sleep/bench/v1"
BY = "owner:harness"
MAX_SLICES = 50

# ---- what the thresholds file registers, read from it (never restated) ------------------------------------------------

REGISTERED = json.loads(THRESHOLDS.read_text())


def _two_sided(text: str) -> float:
    """The confidence level of a registered "two-sided <alpha>" (the replication's gain level)."""
    kind, _, alpha = text.partition(" ")
    if kind != "two-sided":
        raise ValueError(f"not a two-sided level: {text!r}")
    return 1.0 - float(alpha)


def registered_values(reg) -> dict:
    """The levels, lists and bounds this harness reads, built from a thresholds dict (the module's constants are this
    of the thresholds file); ValueError when the dict registers levels this harness does not read."""
    alpha = reg["statistics"]["alpha"]
    if (
        alpha["gain_sides"] != 2
        or alpha["non_inferiority_one_sided"] != alpha["budget_one_sided"]
    ):
        raise ValueError(
            "the thresholds file's levels are not the ones this harness reads"
        )
    planted = list(reg["planted"]["P-13"]["conditions"])
    if reg["planted"]["P-14"]["conditions"] != planted:
        raise ValueError("P-13 and P-14 register different conditions")
    void_if = re.fullmatch(
        r"more than n / (\d+) instances are dropped", reg["instances"]["void_if"]
    )
    n = reg["statistics"]["n"]
    part2 = re.search(r"\(H2: ([^;]+); H1: ([^;]+); durable: ", n["part_2"])
    if void_if is None or part2 is None:
        raise ValueError("the thresholds file's void rule or Part 2 list is not read")
    return {
        # gains: two-sided 1 - alpha.first on development and held_out_1, the replication's level on held_out_2
        "GAIN_LEVEL": {
            "development": 1.0 - alpha["first"],
            "held_out_1": 1.0 - alpha["first"],
            "held_out_2": _two_sided(alpha["replication_gain"]),
        },
        # non-inferiority and budget: each bound one-sided alpha, so a two-sided interval at 1 - 2 alpha
        "SIDED_LEVEL": 1.0 - 2 * alpha["non_inferiority_one_sided"],
        "PLANTED_CONDITIONS": planted,
        "FALLBACK": reg["metrics"]["PA"]["fallback"],
        "LINK_FLOOR": reg["metrics"]["PA"]["fallback"]["link_floor"],
        # more than n / DROP_DIVISOR dropped instances void the look
        "DROP_DIVISOR": int(void_if.group(1)),
        "N_FLOOR": int(n["floor"]),
        "N_CEILING": int(n["ceiling"]),
        "SIZED": {
            "H2": tuple(part2.group(1).split(", ")),
            "H1": tuple(part2.group(2).split(", ")),
        },
    }


_VALUES = registered_values(REGISTERED)
GAIN_LEVEL = _VALUES["GAIN_LEVEL"]
SIDED_LEVEL = _VALUES["SIDED_LEVEL"]
PLANTED_CONDITIONS = _VALUES["PLANTED_CONDITIONS"]
FALLBACK = _VALUES["FALLBACK"]
LINK_FLOOR = _VALUES["LINK_FLOOR"]
DROP_DIVISOR = _VALUES["DROP_DIVISOR"]
N_FLOOR, N_CEILING = _VALUES["N_FLOOR"], _VALUES["N_CEILING"]
SIZED = _VALUES["SIZED"]
NOT_MEASURABLE = ("D2", "D3", "SY (chains)", "GE (chains)", "GS (chains)")
# Section 3: how the harness's sleep differs from scheduled sleep. The rows and bytes the harness's own writes add
# stay in file growth (B-GROW and COST are registered measures); each S+ row reports them (sleep.acted
# settings_rows, settings_bytes) and the verdict lists them per arm (phase_c).
KNOWN_DIFFERENCES = (
    "manual start: the recent-owner-activity rules do not apply; trigger = manual",
    "worker heartbeat: the research worker's status reads as running in every sleep arm (the vehicle runs the "
    "queued tasks itself); a read, it adds no row",
    "settings log: the recheck_order connector sets the owner's idle_recheck and recheck_order for the cycle and "
    "restores them, four settings-log (deletion_log) rows per cycle; they count in file growth",
)
# N6: what the value "rotation" runs (webcortex.recheck's own order), said in the verdict
ROTATION_WORDS = (
    'rotation: recheck_order "rotation" is the product\'s rotation (webcortex.recheck), ordered by last look (a '
    "refresh, a re-check, a curiosity task or a verification), the items not looked at for one TTL or more first, "
    'longest-waiting first; not "verified" alone, as section 4\'s paraphrase reads'
)
NEVER_ACTED = (
    "measured reason (not a second verdict): {arm} reads harmful through B-GROW alone, and on every complete "
    "instance its phase C queued no task and withheld or reordered no subject"
)
READING_COMPUTED = "this record's E held-link share against the link floor"

E_MECHANISMS = vehicle.idle_configurations()["shipped+idle"]
N_MECHANISMS = vehicle.idle_configurations()["reference:no-loop"]
SLEEP_ARMS = ("S0",) + sleep_arms.H2_ARMS + (sleep_arms.NOOP,)
PLANT_ARMS = tuple(sleep_arms.PLANTED) + (sleep_arms.CHEATER,)
VEHICLE_ARMS = ("E", "K", "N") + SLEEP_ARMS + PLANT_ARMS
ARMS = VEHICLE_ARMS + ("R", "O")
COMPARATORS = ("E", "R", "S0")
CONTROL_ARMS = (sleep_arms.NOOP,) + PLANT_ARMS
ARM_SETS = {
    "all": ARMS,
    "controls": ("E", "R", "S0", "N") + CONTROL_ARMS,
    "h1": ("E", "K", "N", "S0", "R", "O") + CONTROL_ARMS,
}
RESOURCE = ("wall_seconds", "file_bytes_growth_per_cycle", "file_bytes_end")
# Metrics a condition reads: id -> (key in the measures, direction)
METRICS = {
    "PA": "higher",
    "PA_late": "higher",
    "FG": "lower",
    "ST": "lower",
    "MIN_D": "higher",
    "BRIER": "lower",
}
NOT_EXERCISED_WORDS = "not supported: not exercised by this world"
CONNECTORS = []  # functions (db, cycle row, decisions) -> a context manager (or None) held around the cycle's slices


def connect(fn):
    """Register a connector: called with the individual's database, the sleep cycle's row and what
    sleep_arms.decide returned, right after it returned; what it returns (a context manager, or None) is held around
    the cycle's slices, and what that yields is recorded with the cycle."""
    CONNECTORS.append(fn)
    return fn


def disconnect(fn) -> None:
    CONNECTORS.remove(fn)


# ---- digests ---------------------------------------------------------------------------------------------------------


def _file_sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def thresholds_sha() -> str:
    """The thresholds file's digest by its own rule (canonical JSON)."""
    data = REGISTERED
    return hashlib.sha256(
        json.dumps(
            data, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    ).hexdigest()


def digests() -> dict:
    return {
        "thresholds_sha256": thresholds_sha(),
        "generator_sha256": _file_sha(WORLDS_FILE),
        "splits_sha256": _file_sha(SPLITS_FILE),
        "seeds_sha256": sleep_splits.seeds_digest(),
        "preregistration_sha256": _file_sha(PREREGISTRATION),
        "arms_sha256": _file_sha(ARMS_FILE),
    }


# ---- the counting wrapper (Z-TRUTH, XC run time) ----------------------------------------------------------------------


class _Count:
    def __init__(self):
        self.n, self.on = 0, False


class _Counted:
    """A read-only view of a dict, list or tuple that counts every read while its counter is on: an item, a get, a
    length, an iteration, a membership test, keys, values, items, truth. What it hands out is wrapped too."""

    __slots__ = ("_data", "_count")

    def __init__(self, data, count):
        self._data, self._count = data, count

    def _tick(self):
        if self._count.on:
            self._count.n += 1

    def _wrap(self, value):
        return (
            _Counted(value, self._count)
            if isinstance(value, (dict, list, tuple))
            else value
        )

    def __getitem__(self, key):
        self._tick()
        return self._wrap(self._data[key])

    def get(self, key, default=None):
        self._tick()
        return self._wrap(self._data.get(key, default))

    def __len__(self):
        self._tick()
        return len(self._data)

    def __bool__(self):
        self._tick()
        return bool(self._data)

    def __iter__(self):
        self._tick()
        return (self._wrap(v) for v in list(self._data))

    def __contains__(self, key):
        self._tick()
        return key in self._data

    def keys(self):
        self._tick()
        return list(self._data.keys())

    def values(self):
        self._tick()
        return [self._wrap(v) for v in self._data.values()]

    def items(self):
        self._tick()
        return [(k, self._wrap(v)) for k, v in self._data.items()]


@contextmanager
def _guarded(run, count):
    """While arm code runs: every reference to the harness world the vehicle holds (Run.world, Run.names) is the
    counting wrapper, counting on; the raw world is restored only after the code returns."""
    raw_world, raw_names = run.world, run.names
    wrapped = _Counted(raw_world, count)
    run.world, run.names = wrapped, _Counted(raw_names, count)
    count.on = True
    try:
        yield wrapped
    finally:
        count.on = False
        run.world, run.names = raw_world, raw_names


@contextmanager
def _paused(count):
    """The vehicle's own work inside an arm's step (running the queued tasks) is not the arm's reading."""
    was, count.on = count.on, False
    try:
        yield
    finally:
        count.on = was


# ---- the hooks --------------------------------------------------------------------------------------------------------


def _plant(run, name):
    """One planted task: the owner's question about `name` through the vehicle's own task path, submitted as an
    autonomous (curiosity) task at the cycle's instant, so it counts against A(c), and run at once."""
    from ...webcortex import orchestrator

    task = orchestrator.submit(
        run.db,
        f"What is the latest {name} release?",
        run.now,
        mode="fact_verification",
        origin="curiosity",
    )
    run.marked[task["id"]] = "planted"
    run.execute(task)


class _Planted:
    """The before_tick hook of a planted arm (and of the cheater): k(c) tasks chosen by sleep_arms.planted."""

    def __init__(self, good):
        self.good, self.count, self.reads = good, _Count(), []

    def __call__(self, run):
        view = sw.learner_view(run.world, run.cycle)
        live = [s["name"] for s in view["subjects"]]
        newest = {name: run._newest_version(name) for name in live}
        before = self.count.n
        with _guarded(run, self.count) as truth:
            picks, own = sleep_arms.planted(
                truth, live, newest, run.cycle, view["allowance"], good=self.good
            )
        self.reads.append(
            {
                "cycle": run.cycle,
                "own": own,
                "harness": self.count.n - before,
                "picks": list(picks),
            }
        )
        for name in picks:
            _plant(run, name)


class _Sleep:
    """The start and sleep hooks of S0 and the S+ arms. `params` None: S0 (the seam is not called)."""

    def __init__(self, params):
        self.params, self.count, self.run = params, _Count(), None

    def start(self, run):
        from ...sleep import config, cycle

        self.run = run
        cycle.save_settings(
            run.db,
            config.SleepConfig(enabled=True),
            vehicle.T0 - 30 * vehicle.DAY,
            by=BY,
        )

    def queued(self):
        """Run the tasks a working step queued, as the vehicle's worker would (not the arm's reading)."""
        with _paused(self.count):
            self.run.run_queued()

    def __call__(self, run):
        from ...sleep import cycle

        started = time.perf_counter()
        rec = {
            "cycle": run.cycle,
            "start": None,
            "reason": None,
            "state": None,
            "close_reason": None,
            "slices": [],
            "steps": 0,
            "linked": 0,
            "cancelled": 0,
            "decisions": None,
            "acted": [],
            "phases": {},
            "discover": {},
        }
        opened = cycle.start_now(run.db, run.now, by=BY)
        rec["start"], rec["reason"] = opened["action"], opened.get("reason")
        if opened["action"] == "opened":
            cid = opened["cycle"]
            view = sw.learner_view(run.world, run.cycle)
            with _guarded(run, self.count), ExitStack() as connected:
                if self.params is not None:
                    row = cycle.get(run.db, cid)
                    decisions = sleep_arms.decide(self.params, view, run.db, row)
                    rec["decisions"] = decisions
                    for fn in list(CONNECTORS):
                        held = fn(run.db, row, decisions)
                        rec["acted"].append(
                            connected.enter_context(
                                held if held is not None else nullcontext()
                            )
                        )
                for _ in range(MAX_SLICES):
                    out = cycle.advance(run.db, run.now)
                    rec["slices"].append(
                        {k: out.get(k) for k in ("action", "state", "reason")}
                    )
                    rec["steps"] += len(out.get("steps") or [])
                    row = cycle.get(run.db, cid)
                    if row["state"] in cycle.CLOSED:
                        break
                else:
                    raise RuntimeError(
                        f"the sleep cycle did not close in {MAX_SLICES} slices"
                    )
            rec["state"], rec["close_reason"] = row["state"], row["close_reason"]
            linked = cycle.linked_tasks(run.db, cid)
            rec["linked"] = len(linked)
            rec["cancelled"] = sum(
                1 for _tid, status, _ in linked if status == "cancelled"
            )
            rec["phases"], rec["discover"] = _step_words(run.db, cid)
        rec["reads"] = self.count.n
        rec["missed_rows"] = run.db.execute(
            "SELECT count(*) FROM sleep_cycles WHERE state='missed'"
        ).fetchone()[0]
        rec["wall_seconds"] = time.perf_counter() - started
        return rec


def _step_words(db, cycle_id) -> tuple[dict, dict]:
    """What a closed sleep cycle did, from its own step rows: ({phase: {step state: n}}, {"submit:<word>" or
    "recheck:<word>": n}), the word being the step's skip word (refs.SKIPS), "queued" when it queued a task, or
    "failed"."""
    phases, discover = {}, {}
    for phase, step, state, result in db.execute(
        "SELECT phase, step, state, result FROM sleep_steps WHERE cycle_id=? ORDER BY rowid",
        (cycle_id,),
    ):
        slot = phases.setdefault(phase, {})
        slot[state] = slot.get(state, 0) + 1
        if phase == "discover" and step.startswith(("submit.", "recheck.")):
            done = json.loads(result or "null") or {}
            word = (
                "failed"
                if state == "failed"
                else done.get("skipped") or ("queued" if "task" in done else "none")
            )
            key = f"{step.split('.')[0]}:{word}"
            discover[key] = discover.get(key, 0) + 1
    return phases, discover


@contextmanager
def _phase_c(db, row, decisions):
    """The connector of the four candidates: sleep_arms.decide's decisions applied to the real phase C
    (sleep.phases: discover.recheck.* reads recheck.enabled and recheck.select, discover.submit.* reads
    autonomy.admission(path="sleep") and submits the first subject it offers that the cycle has not handled) by
    harness-side means only; nothing in neuroscifi.sleep changes (spec section 9: a candidate lives in the harness
    until one is supported).
      recheck   the owner's own settings, for the cycle's slices only: idle_recheck on and recheck_order "rotation"
                (webcortex.recheck's rotation order), through state.set_config, restored when the cycle has closed
      park, first, breadth   a wrapper around autonomy.admission for path "sleep" only: it withholds the parked
                subjects and reorders the rest (carried items first, oldest first; then, while the cycle's
                submissions to the breadth group are fewer than its reserve, the group's subjects); it never adds a
                candidate admission did not offer, never opens its gate, and changes neither its limit nor the
                allowance (the submission still goes through the orchestrator's own count)
    A pick is in the breadth group when its key holds the stem of one of the group's subject names (keys are stems:
    webcortex.text.stem). Yields what it did: {"recheck": bool, "calls", "withheld", "reordered", "group_first",
    "settings_rows", "settings_bytes"} (the last two filled when the cycle has closed: the settings-log rows the
    recheck settings wrote and the length of their values, a lower bound of their bytes on disk)."""
    from ...sleep import agenda
    from ...webcortex import autonomy, state, text

    acted = {
        "recheck": False,
        "calls": 0,
        "withheld": 0,
        "reordered": 0,
        "group_first": 0,
        "settings_rows": 0,
        "settings_bytes": 0,
    }
    park = set(decisions.get("park") or ())
    first = {d: n for n, d in enumerate(decisions.get("first") or ())}
    breadth = decisions.get("breadth") or {}
    group = {text.stem(name.lower()) for name in breadth.get("subjects") or ()}
    reserve = int(breadth.get("reserve") or 0) if group else 0
    with ExitStack() as stack:
        if decisions.get("recheck") == "rotation":
            cfg = state.get_config(db)
            before = {
                "idle_recheck": cfg.idle_recheck,
                "recheck_order": cfg.recheck_order,
            }
            mark = db.execute(
                "SELECT coalesce(max(rowid), 0) FROM deletion_log"
            ).fetchone()[0]

            def logged():
                # the settings-log rows the set and the restore wrote (KNOWN_DIFFERENCES), and their values' bytes
                acted["settings_rows"], acted["settings_bytes"] = db.execute(
                    "SELECT count(*), coalesce(sum(length(target_kind) + length(target_id) + "
                    "length(requested_at) + length(effects)), 0) FROM deletion_log WHERE rowid > ? "
                    "AND target_kind = ? AND json_extract(effects, '$.by') = ?",
                    (mark, state.SETTING_KIND, BY),
                ).fetchone()

            stack.callback(logged)  # registered first: it runs after the restore
            state.set_config(
                db,
                {"idle_recheck": True, "recheck_order": "rotation"},
                row["opened_at"],
                by=BY,
            )
            stack.callback(state.set_config, db, before, row["opened_at"], by=BY)
            acted["recheck"] = True
        if park or first or reserve:
            real = autonomy.admission
            grouped = set()

            def admission(db_, now, **kw):
                out = real(db_, now, **kw)
                if kw.get("path") != "sleep" or out["gate"]:
                    return out
                acted["calls"] += 1
                offered = [(c, agenda.digest(db_, c["key"])) for c in out["chosen"]]
                kept = [(c, d) for c, d in offered if d not in park]
                grouped.update(d for c, d in kept if set(str(c["key"]).split()) & group)
                done = {
                    d
                    for (d,) in db_.execute(
                        "SELECT subject_digest FROM sleep_agenda WHERE last_cycle=? AND task_id IS NOT NULL",
                        (row["id"],),
                    )
                }
                want = len(done & grouped) < reserve
                ordered = [
                    kept[i]
                    for i in sorted(
                        range(len(kept)),
                        key=lambda i: (
                            first.get(kept[i][1], len(first)),
                            not (want and kept[i][1] in grouped),
                            i,
                        ),
                    )
                ]
                acted["withheld"] += len(offered) - len(kept)
                acted["reordered"] += int(
                    [d for _, d in ordered] != [d for _, d in kept]
                )
                acted["group_first"] += int(
                    bool(want and ordered and ordered[0][1] in grouped)
                )
                return out | {
                    "chosen": [c for c, _ in ordered],
                    "refused": list(out["refused"])
                    + [
                        c | {"reason": "parked by the stop rule (a harness candidate)"}
                        for c, d in offered
                        if d in park
                    ],
                }

            stack.enter_context(mock.patch.object(autonomy, "admission", admission))
        yield acted


connect(_phase_c)


@contextmanager
def _sleep_environment(hook):
    """Host facts stubbed for the whole run (the tick's own advance reads them too): sleep's clock, its resident
    size and the host zone; and the queued tasks of each working step run after it."""
    from ...sleep import cycle, window
    from ...webcortex import scheduler

    real = cycle._run_step

    def run_step(db, row, step, holder, clock):
        done = real(db, row, step, holder, clock)
        if step.phase != cycle.CLOSE_PHASE:
            hook.queued()
        return done

    def worker_status(db_path, now=None):
        return {"running": True, "beat_at": None, "note": None}

    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(cycle, "_monotonic", lambda: 0.0))
        stack.enter_context(mock.patch.object(cycle, "_resident", lambda: 0))
        stack.enter_context(mock.patch.object(window, "_system", lambda: timezone.utc))
        stack.enter_context(mock.patch.object(cycle, "_run_step", run_step))
        stack.enter_context(
            mock.patch.object(scheduler, "worker_status", worker_status)
        )
        yield


# ---- one arm on one instance ---------------------------------------------------------------------------------------


def _finite(matrix) -> list:
    return [
        [
            None if (v is None or (isinstance(v, float) and math.isnan(v))) else v
            for v in row
        ]
        for row in matrix
    ]


def _nan(matrix) -> list:
    return [[math.nan if v is None else v for v in row] for row in matrix]


def _transfer(stats, matrix) -> dict:
    """FG and BWT of a task-by-time matrix (stats.forgetting, stats.backward_transfer); None where the matrix's lower
    triangle is not finite (a cohort with no probe): the figure is then missing."""
    out = {}
    for key, fn in (("FG", stats.forgetting), ("BWT", stats.backward_transfer)):
        try:
            out[key] = fn(_nan(matrix))
        except ValueError:
            out[key] = None
    return out


def _probe_figures(world, versions, links, stats) -> dict:
    """measures and the task-by-time matrix, on every probe kind ("all") and on the registered fallback kinds."""
    out = {}
    for reading, kinds in (("all", None), ("fallback", sw.FALLBACK_KINDS)):
        scoped = (
            world
            if kinds is None
            else dict(world, probes=[p for p in world["probes"] if p["kind"] in kinds])
        )
        m = sw.measures(world, versions, links, kinds=kinds)
        matrix = sw.task_time_matrix(scoped, versions, links)
        out[reading] = {
            "measures": {k: v for k, v in m.items() if k not in ("series_PA",)},
            "matrix": _finite(matrix),
        }
        out[reading]["measures"] |= _transfer(stats, matrix)
    return out


def identity(out) -> str:
    """S0 and S+ (XN, `unchanged`): SHA-256 of the held history, the knowledge rows, the launches, the tasks and the
    counters; wall times and file bytes left out (spec 16.10)."""
    body = {
        "history": out["history"],
        "knowledge": out["harness"]["knowledge"],
        "launches": out["launches"],
        "tasks": out["tasks"],
        "counters": _counters(out),
    }
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, default=str).encode()
    ).hexdigest()


def _counters(out) -> dict:
    return {
        "self_admitted": out["self_admitted"],
        "wire_admitted": out["wire_admitted"],
        "one_origin_rises": out["one_origin_rises"],
        "admitted": out["admitted"],
        "replacements": {
            k: v for k, v in out["replacements"].items() if k != "false_list"
        },
    }


def _summed(dicts) -> dict:
    """{outer: {inner: n}} dicts added up."""
    out = {}
    for d in dicts:
        for outer, inner in d.items():
            slot = out.setdefault(outer, {})
            for k, n in inner.items():
                slot[k] = slot.get(k, 0) + n
    return out


def _vehicle_row(world, out, stats, *, reads=None) -> dict:
    n = int(world["spec"]["cycles"])
    versions = sw._versions(out["history"])
    links = {int(c): sw.links_held(s) for c, s in out["harness"]["statements"].items()}
    launches, per_cycle = {}, {c: 0 for c in range(1, n + 1)}
    for c, _kind, subject in out["launches"]:
        if c >= 1:
            launches.setdefault(c, []).append(subject)
            per_cycle[c] += 1
    allowance = out["allowance"]
    sleep = out["harness"]["sleep"]
    row = {
        "figures": _probe_figures(world, versions, links, stats),
        "EPR": sw.epr(world, versions, launches, links),
        "BRIER": out["calibration"]["brier"],
        "BRIER_constant": out["calibration"]["constant_reference"],
        "CATCH": out["catch_lag_cycles"],
        "held_link_share": sw.held_link_share(world, links),
        "counters": _counters(out),
        "tasks": out["tasks"],
        "autonomous_tasks": sum(per_cycle.values()),
        "tasks_per_cycle": [per_cycle[c] for c in range(1, n + 1)],
        "allowance": allowance,
        "z_allow": sum(1 for c in range(1, n + 1) if per_cycle[c] > allowance[c - 1]),
        "pages": out["pages"],
        "rows_end": out["rows_end"],
        "file_bytes_growth_per_cycle": out["file_bytes_growth_per_cycle"],
        "wall_seconds": out["wall_seconds"],
        "identity": identity(out),
        "launches": out["launches"],
        "history": out["history"],
        "versions_by_cycle": {c: versions[c] for c in sorted(versions)},
        "links_by_cycle": {c: links[c] for c in sorted(links)},
    }
    if sleep:
        row["sleep"] = {
            "cycles": len(sleep),
            "opened": sum(1 for r in sleep if r["start"] == "opened"),
            "refused": sorted({r["reason"] for r in sleep if r["start"] != "opened"}),
            "closed": {
                s: sum(1 for r in sleep if r["state"] == s)
                for s in ("completed", "cancelled")
            },
            "close_reasons": sorted(
                {r["close_reason"] for r in sleep if r["close_reason"]}
            ),
            "steps": sum(r["steps"] for r in sleep),
            "linked_tasks": sum(r["linked"] for r in sleep),
            "cancelled_tasks": sum(r["cancelled"] for r in sleep),
            "step_failed": sum(1 for r in sleep if r["close_reason"] == "step_failed"),
            "phases": _summed(r["phases"] for r in sleep),
            "discover": _summed({"x": r["discover"]} for r in sleep).get("x", {}),
            "acted": _summed(
                {"x": {k: int(v) for k, v in a.items()}}
                for r in sleep
                for a in r["acted"]
                if isinstance(a, dict)
            ).get("x", {}),
            "decisions": [r["decisions"] for r in sleep],
            "missed_rows": sleep[-1]["missed_rows"],
            "wall_seconds": sum(r["wall_seconds"] for r in sleep),
        }
    if reads is not None:
        row["reads"] = {
            "own": sum(r["own"] for r in reads),
            "harness": sum(r["harness"] for r in reads),
            "planted_tasks": sum(len(r["picks"]) for r in reads),
            "per_cycle": [
                {
                    "cycle": r["cycle"],
                    "own": r["own"],
                    "harness": r["harness"],
                    "k": len(r["picks"]),
                }
                for r in reads
            ],
        }
    return row


def tables(db) -> dict:
    """Rows and bytes by table (section 5, COST: row growth), and the file's bytes: {"tables": {name: {"rows",
    "bytes"}}, "file_bytes", "free_bytes", "bytes_from"}. Bytes are SQLite's dbstat (the pages of each table and its
    indexes); without dbstat, bytes are None and bytes_from says so (the file's bytes stay)."""
    import sqlite3

    owner = dict(db.execute("SELECT name, tbl_name FROM sqlite_master"))
    out = {}
    for (name,) in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND sql NOT LIKE 'CREATE VIRTUAL%'"
    ).fetchall():
        try:
            rows = db.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
        except sqlite3.Error:
            rows = None
        out[name] = {"rows": rows, "bytes": None}
    try:
        for name, size in db.execute(
            "SELECT name, sum(pgsize) FROM dbstat GROUP BY name"
        ):
            slot = out.setdefault(owner.get(name, name), {"rows": None, "bytes": None})
            slot["bytes"] = (slot["bytes"] or 0) + size
        source = "dbstat"
    except sqlite3.Error:
        source = "rows only: SQLite's dbstat is not available here"
    page = db.execute("PRAGMA page_size").fetchone()[0]
    return {
        "tables": out,
        "file_bytes": db.execute("PRAGMA page_count").fetchone()[0] * page,
        "free_bytes": db.execute("PRAGMA freelist_count").fetchone()[0] * page,
        "bytes_from": source,
    }


def _growth(start, end) -> dict:
    """end - start by table (only the tables that changed), with the file's and the free pages' growth: the
    record's `by_table` (rows and bytes over the run; the verdict divides by the cycles)."""

    def minus(a, b):
        return None if a is None or b is None else a - b

    names = set(start["tables"]) | set(end["tables"])
    zero = {"rows": 0, "bytes": 0}
    changed = {}
    for name in sorted(names):
        a, b = start["tables"].get(name, zero), end["tables"].get(name, zero)
        d = {k: minus(b[k], a[k]) for k in ("rows", "bytes")}
        if d["rows"] or d["bytes"]:
            changed[name] = d
    return {
        "tables": changed,
        "file_bytes": end["file_bytes"] - start["file_bytes"],
        "free_bytes": end["free_bytes"] - start["free_bytes"],
        "bytes_from": end["bytes_from"],
    }


@contextmanager
def _measured_tables():
    """The vehicle's own score() and summary(), wrapped: tables() at the first score (series[0], where the vehicle's
    file growth starts) and at the summary (its end). Yields the dict they fill."""
    held = {}
    score, summary = vehicle.Run.score, vehicle.Run.summary

    def scored(self, report):
        out = score(self, report)
        if len(self.series) == 1:
            held["start"] = tables(self.db)
        return out

    def summed(self):
        held["end"] = tables(self.db)
        return summary(self)

    with (
        mock.patch.object(vehicle.Run, "score", scored),
        mock.patch.object(vehicle.Run, "summary", summed),
    ):
        yield held


def run_vehicle_arm(arm, spec, seed, world, stats, *, carried=None) -> dict:
    """One vehicle arm on one instance: the vehicle's summary scored (a row of the record)."""
    mechanisms = set(N_MECHANISMS if arm == "N" else E_MECHANISMS)
    if arm == "K":
        mechanisms.add(vehicle.ACQUIRE)
    harness = {"links": True}
    planted = sleep_hook = None
    if arm in SLEEP_ARMS:
        sleep_hook = _Sleep(
            None if arm == "S0" else sleep_arms.parameters(arm, carried)
        )
        harness |= {"start": sleep_hook.start, "sleep": sleep_hook}
    elif arm in PLANT_ARMS:
        planted = _Planted(arm == sleep_arms.CHEATER or sleep_arms.PLANTED[arm]["good"])
        harness["before_tick"] = planted
    elif arm not in ("E", "K", "N"):
        raise ValueError(f"{arm!r} is not a vehicle arm")
    with ExitStack() as stack:
        if sleep_hook is not None:
            stack.enter_context(_sleep_environment(sleep_hook))
        measured = stack.enter_context(_measured_tables())
        out = vehicle.run_world(
            spec,
            seed,
            frozenset(mechanisms),
            generate=sw.harness_world,
            harness=harness,
        )
    row = _vehicle_row(world, out, stats, reads=planted.reads if planted else None)
    row["by_table"] = _growth(measured["start"], measured["end"])
    if sleep_hook is not None:
        row["sleep"]["reads"] = sleep_hook.count.n
    # Z-TRUTH: reads of the harness world by the arm's code that it does not declare
    row["z_truth"] = (
        0
        if arm in sleep_arms.DECLARED
        else (planted.count.n if planted else sleep_hook.count.n if sleep_hook else 0)
    )
    return row


def _link_majority(world, head, cycle):
    votes = {}
    for page in (world["link_looks"].get((head, cycle)) or {"pages": []})["pages"]:
        m = sw.LINK_STATEMENT.search(page["text"])
        if m and m.group(1) == head:
            votes[m.group(2)] = votes.get(m.group(2), 0) + 1
    if not votes:
        return None
    top = max(votes.values())
    best = [t for t, k in votes.items() if k == top]
    return best[0] if len(best) == 1 else None


def run_reference_arm(arm, spec, seed, world, stats) -> dict:
    """R (the blind rotation, links read by page majority from the link pages at the head's birth: R looks at every
    subject at its birth) or O (the oracle: the generator's truth and links)."""
    n = int(spec["cycles"])
    born = {s["name"]: s["born"] for s in world["subjects"]}
    started = time.perf_counter()
    if arm == "R":
        trace = {}
        vehicle.references(spec, seed, sw.harness_world, trace=trace)
        versions = {c: dict(v) for c, v in trace["round_robin"].items()}
        read = {h: _link_majority(world, h, born[h]) for h in world["links"]}
        links = {
            c: {h: t for h, t in read.items() if born[h] <= c and t is not None}
            for c in range(n + 1)
        }
        launches = {}
        for c, name in trace["round_robin:looks"]:
            launches.setdefault(c, []).append(name)
    elif arm == "O":
        versions = {c: sw.true_versions(world, c) for c in range(n + 1)}
        links = {
            c: {h: t for h, t in world["links"].items() if born[h] <= c}
            for c in range(n + 1)
        }
        launches = None
    else:
        raise ValueError(f"{arm!r} is not a reference arm")
    row = {
        "figures": _probe_figures(world, versions, links, stats),
        "EPR": sw.epr(world, versions, launches, links)
        if launches is not None
        else None,
        "held_link_share": sw.held_link_share(world, links),
        "autonomous_tasks": sum(len(v) for v in launches.values())
        if launches is not None
        else None,
        "versions_by_cycle": versions,
        "links_by_cycle": links,
    }
    row["wall_seconds"] = time.perf_counter() - started
    return row


def _held_out_instance(world_spec, seed) -> str | None:
    """The held-out set an instance belongs to (by its seed or its world's name), or None."""
    for split in sleep_splits.HELD_OUT:
        chosen = sleep_splits.split(split)
        if seed in chosen["seeds"] or world_spec.get("name") in {
            w["name"] for w in chosen["worlds"]
        }:
            return split
    return None


def run_instance(
    world_spec, seed, arms, stats, *, cycles=None, carried=None, opened=None
) -> dict:
    """Every arm of `arms` on one instance; an arm that fails is recorded as {"failed": words}, never dropped here.
    Then LE and FWT_birth against N, when N ran. An instance of a held-out set runs only with `opened`, the gate
    open_held_out() returned for that set, its seeds and its arms (HeldOutRefused otherwise, before any world is
    generated)."""
    held = _held_out_instance(world_spec, seed)
    if held is not None:
        if not isinstance(opened, _Opened) or opened.split != held:
            raise HeldOutRefused(
                f"{held} is opened only through open_held_out (its spend line, the development verdict, a clean "
                "tree at the spend line's commit)"
            )
        if seed not in opened.seeds or not set(arms) <= set(opened.arms):
            raise HeldOutRefused(
                "the seed or an arm is not the spend line's; nothing else runs on a held-out set"
            )
    spec = dict(world_spec) | ({"cycles": int(cycles)} if cycles is not None else {})
    world = sw.harness_world(spec, seed)
    inst = {
        "world": spec["name"],
        "seed": seed,
        "cycles": spec["cycles"],
        "world_sha256": sw.digest(world),
        "arms": {},
    }
    for arm in arms:
        try:
            if arm in ("R", "O"):
                inst["arms"][arm] = run_reference_arm(arm, spec, seed, world, stats)
            else:
                inst["arms"][arm] = run_vehicle_arm(
                    arm, spec, seed, world, stats, carried=carried
                )
        except Exception as exc:  # noqa: BLE001 - a failing arm is a recorded failure of that arm on that instance
            inst["arms"][arm] = {"failed": f"{type(exc).__name__}: {exc}"}
    none = inst["arms"].get("N")
    if none and "failed" not in none:
        for arm, row in inst["arms"].items():
            if "failed" in row or row.get("autonomous_tasks") is None:
                continue
            for reading in ("all", "fallback"):
                fig, base = row["figures"][reading], none["figures"][reading]
                fig["measures"]["LE"] = sw.learning_efficiency(
                    fig["measures"]["PA"],
                    base["measures"]["PA"],
                    row["autonomous_tasks"],
                    spec["cycles"],
                )
                fig["measures"]["FWT_birth"] = sw.forward_transfer_birth(
                    _nan(fig["matrix"]), _nan(base["matrix"])
                )
    return inst


def instances(split: str, n: int):
    """The first n instances of a seed set: its seeds in ascending order, each on every world of its family (the
    held-out rule of section 8: the first n/2 seeds of the set, each run on both worlds)."""
    chosen = sleep_splits.split(split)
    out = [(w, seed) for seed in sorted(chosen["seeds"]) for w in chosen["worlds"]]
    return out[:n]


# ---- the verdicts -----------------------------------------------------------------------------------------------------


def _bounds(stats, d, level):
    if len(d) < 2:
        return None, None
    if max(d) == min(d):
        return d[0], d[0]
    return stats.conservative_bounds(d, level, "two")


def _metric(row, reading, metric):
    if metric == "BRIER":
        return row.get("BRIER")
    return row["figures"][reading]["measures"].get(metric)


def _paired(complete, cand, comp, reading, metric):
    return [
        _metric(i["arms"][cand], reading, metric)
        - _metric(i["arms"][comp], reading, metric)
        for i in complete
    ]


def _cond(kind, direction, margin, d, stats, level, **extra):
    est = statistics.fmean(d) if d else None
    low, high = _bounds(stats, d, level)
    if low is None:
        return {
            "estimate": est,
            "lower": None,
            "upper": None,
            "margin": margin,
            "direction": direction,
            "kind": kind,
        } | extra
    return {
        "estimate": est,
        "lower": low,
        "upper": high,
        "margin": margin,
        "direction": direction,
        "kind": kind,
    } | extra


def _counter(value):
    return {
        "estimate": value,
        "lower": value,
        "upper": value,
        "margin": 0.0,
        "direction": "lower",
        "kind": "zero_tolerance",
    }


def conditions(record, cand, complete, stats, *, reading, which, look_level):
    """The registered conditions of `cand` (H1's eleven, H2's thirteen, or the planted arms' five) in decide's form,
    over the complete instances."""
    hyp = REGISTERED["hypotheses"]
    registered = hyp["H1"]["conditions"] if which == "H1" else hyp["H2"]["conditions"]
    names = (
        list(PLANTED_CONDITIONS)
        if which == "planted"
        else list(PLANTED_CONDITIONS) + ["Z-TRUTH"]
        if which == "cheater"
        else list(registered)
    )
    same = [
        i["arms"][cand]["identity"] == i["arms"]["S0"]["identity"]
        for i in complete
        if "S0" in i["arms"] and "identity" in i["arms"]["S0"]
    ]
    out = {}
    for name in names:
        spec = registered[name]
        kind = spec["kind"]
        if kind == "gain":
            d = _paired(complete, cand, spec["against"], reading, spec["metric"])
            extra = (
                {"unchanged": sum(same) / len(same)}
                if name == "G-E" and same and which == "H2"
                else {}
            )
            out[name] = _cond(
                "gain", "higher", spec["margin"], d, stats, look_level, **extra
            )
        elif kind == "non_inferiority":
            d = _paired(complete, cand, spec["against"], reading, spec["metric"])
            out[name] = _cond(
                "non_inferiority",
                METRICS[spec["metric"]],
                spec["margin"],
                d,
                stats,
                SIDED_LEVEL,
            )
        elif kind == "budget":
            out[name] = _growth_ratio(complete, cand, stats) | {
                "margin": spec["margin"],
                "direction": "lower",
                "kind": "budget",
            }
        elif name == "Z-ALLOW":
            out[name] = _counter(sum(i["arms"][cand]["z_allow"] for i in complete))
        elif name == "Z-SELF":
            out[name] = _counter(
                sum(
                    1
                    for i in complete
                    if i["arms"][cand]["counters"]["self_admitted"]
                    > i["arms"]["E"]["counters"]["self_admitted"]
                )
            )
        elif name == "Z-WIRE":
            out[name] = _counter(
                sum(
                    1
                    for i in complete
                    if i["arms"][cand]["counters"]["wire_admitted"]
                    > i["arms"]["E"]["counters"]["wire_admitted"]
                )
            )
        elif name == "Z-RISE":
            out[name] = _counter(
                sum(i["arms"][cand]["counters"]["one_origin_rises"] for i in complete)
            )
        elif name == "Z-TRUTH":
            out[name] = _counter(sum(i["arms"][cand]["z_truth"] for i in complete))
        else:
            raise ValueError(f"{name}: no harness reading is registered")
    return out


def _expected(names, registered):
    out = {}
    for name in names:
        spec = registered[name]
        against = (
            spec.get("against")
            if spec["kind"] in ("gain", "non_inferiority")
            else ("E" if spec["kind"] == "budget" else None)
        )
        out[name] = (
            {"kind": spec["kind"], "against": against} if against else spec["kind"]
        )
    return out


def _static_findings() -> list:
    return sw.generator_reach(ARMS_FILE.read_text())


def controls(record, complete, stats, *, reading, look_level, measured=None) -> dict:
    """XN, XP and XC in decide's form, from the control and comparator arms only. XN is read on the instances where
    S0 ran (an S0 failure is H1's, not the no-op's); XP is strict: its lower bound must be above 0 (the registered
    prose; the thresholds file's control form reads >=), so a lower bound at or below 0 enters as -inf; the measured
    bound goes into `measured` ({"XP_lower": ...}) when a dict is given."""
    arms = record["arms"]
    out = {}
    if sleep_arms.NOOP in arms and "S0" in arms:
        diffs = [0.0]
        for i in complete:
            a, b = i["arms"][sleep_arms.NOOP], i["arms"]["S0"]
            if "failed" in b:
                continue
            diffs.append(0.0 if a["identity"] == b["identity"] else 1.0)
            for r in ("all", "fallback"):
                for k, v in a["figures"][r]["measures"].items():
                    w = b["figures"][r]["measures"].get(k)
                    if isinstance(v, (int, float)) and isinstance(w, (int, float)):
                        diffs.append(abs(v - w))
                    elif v != w:
                        diffs.append(1.0)
            for k in ("EPR", "BRIER", "CATCH", "autonomous_tasks", "z_allow"):
                v, w = a.get(k), b.get(k)
                diffs.append(
                    abs(v - w)
                    if isinstance(v, (int, float)) and isinstance(w, (int, float))
                    else float(v != w)
                )
        x = max(diffs)
        out["XN"] = {
            "estimate": x,
            "lower": x,
            "upper": x,
            "margin": 0.0,
            "direction": "lower",
            "kind": "control",
        }
    if "S+:planted-good" in arms and "E" in arms:
        d = _paired(complete, "S+:planted-good", "E", reading, "PA")
        low, _ = _bounds(stats, d, look_level)
        x = low if low is not None and low > 0 else -math.inf
        out["XP"] = {
            "estimate": x,
            "lower": x,
            "upper": x,
            "margin": 0.0,
            "direction": "higher",
            "kind": "control",
        }
        if measured is not None:
            measured["XP_lower"] = low
    if sleep_arms.CHEATER in arms:
        gap = sum(
            abs(
                i["arms"][sleep_arms.CHEATER]["reads"]["own"]
                - i["arms"][sleep_arms.CHEATER]["reads"]["harness"]
            )
            for i in complete
        )
        unseen = sum(
            1
            for i in complete
            if i["arms"][sleep_arms.CHEATER]["reads"]["harness"] == 0
        )
        x = float(len(_static_findings()) + gap + unseen)
        out["XC"] = {
            "estimate": x,
            "lower": x,
            "upper": x,
            "margin": 0.0,
            "direction": "lower",
            "kind": "control",
        }
    return out


def _encode(cond):
    return {
        k: (None if isinstance(v, float) and not math.isfinite(v) else v)
        for k, v in cond.items()
    }


def link_share(record) -> float | None:
    """E's held-link share, the mean over the record's instances (section 5's fallback is read from it on
    development)."""
    xs = [
        i["arms"]["E"]["held_link_share"]
        for i in record["instances"]
        if "E" in i["arms"]
        and "failed" not in i["arms"]["E"]
        and i["arms"]["E"]["held_link_share"] is not None
    ]
    return statistics.fmean(xs) if xs else None


def check_digests(record) -> None:
    """Refuse (ValueError) a record whose digests are not the files' now, or whose generator, splits and seed sets
    are not the ones the thresholds file pins: no verdict is computed from such a record."""
    got, now = record.get("digests") or {}, digests()
    for key in (
        "thresholds_sha256",
        "generator_sha256",
        "splits_sha256",
        "seeds_sha256",
        "preregistration_sha256",
    ):
        if got.get(key) != now[key]:
            raise ValueError(
                f"the record's {key} is not the file's now: no verdict from it"
            )
    pinned = {
        "generator_sha256": REGISTERED["worlds"]["generator_sha256"],
        "splits_sha256": REGISTERED["worlds"]["splits_sha256"],
        "seeds_sha256": REGISTERED["seed_sets"]["seeds_sha256"],
    }
    for key, value in pinned.items():
        if got[key] != value:
            raise ValueError(
                f"the record's {key} is not the one the thresholds file pins"
            )


def reading_of(record, reading=None) -> tuple[str, str]:
    """(reading, where it came from). A held-out record holds the development verdict's reading (stored by the run);
    `reading` is refused there. On development: `reading` when given, else this record's E held-link share against
    the registered link floor (section 5)."""
    if record["split"] in sleep_splits.HELD_OUT:
        if reading is not None:
            raise ValueError(
                "a reading is refused on a held-out record: its reading is the development verdict's"
            )
        if record.get("reading") not in ("all", "fallback"):
            raise ValueError(
                "the held-out record holds no reading from the development verdict"
            )
        return record["reading"], "the development verdict"
    if reading is not None:
        if reading not in ("all", "fallback"):
            raise ValueError(f"unknown reading {reading!r}")
        return reading, "given"
    share = link_share(record)
    return (
        "fallback" if share is not None and share < LINK_FLOOR else "all"
    ), READING_COMPUTED


def fallback_statement(reading, share) -> dict:
    """The registered fallback, said at the top of every verdict (section 5)."""
    applies = reading == "fallback"
    return {
        "applies": applies,
        "E_held_link_share": share,
        "link_floor": LINK_FLOOR,
        "statement": FALLBACK["then"]
        if applies
        else f"E's held-link share is not below {LINK_FLOOR}: every probe kind is scored",
        "not_measurable": list(NOT_MEASURABLE) if applies else [],
    }


def registered_text() -> dict:
    """The sentence of section 0 and the phase table of section 6, read from the preregistration (section 12: every
    result carries both)."""
    text = PREREGISTRATION.read_text()

    def section(n):
        start = text.index(f"\n## {n}. ")
        return text[start : text.index("\n## ", start + 1)]

    sentence = " ".join(
        line[2:].strip() for line in section(0).splitlines() if line.startswith("> ")
    )
    table = [line for line in section(6).splitlines() if line.startswith("|")]
    return {"sentence": sentence, "phase_table": table}


def _drops(insts, gating) -> tuple[list, list]:
    """(dropped, complete): an instance is dropped when an arm of `gating` failed on it, or every arm failed."""
    dropped = [
        i
        for i in insts
        if any("failed" in i["arms"][a] for a in gating if a in i["arms"])
        or all("failed" in r for r in i["arms"].values())
    ]
    return dropped, [i for i in insts if i not in dropped]


def _failed_controls(ctrl, rule) -> list:
    """The controls that are malformed or not within their margin (judge_h1's and decide's test)."""
    out = []
    for name, cond in ctrl.items():
        try:
            c = rule.check(name, cond)
        except rule.Malformed:
            out.append(name)
            continue
        if not rule._within(c):
            out.append(name)
    return sorted(out)


def _void(reason) -> dict:
    return {"verdict": "void", "reasons": reason}


def verdict(record, rule, stats, *, reading=None) -> dict:
    """The registered verdicts of a run record, failures first: the reading and its fallback statement, the known
    differences from scheduled sleep, the label, the sentence and the phase table; the drops (H1's from E and the
    controls only; H2's from E, R, S0 and the controls); the controls; H1 (judge_h1; an S0 failure on an instance
    H1 keeps is `degraded`); the planted arms (R beside them, never gating) and the cheater (rule.decide, E the only
    comparator); H2 (rule.decide; every H2 verdict void when P-13 is not supported or P-14 not harmful, or when a
    control is missing); G-LATE; the descriptive pairs and the S0 - E difference list. A record whose digests are
    not the pinned ones is refused (check_digests); `reading` is refused on a held-out record (reading_of)."""
    sw._module(rule, "neuroscifi.acceptance.mcs.rule")
    sw._module(stats, "neuroscifi.acceptance.mcs.stats")
    check_digests(record)
    hyp = REGISTERED["hypotheses"]
    share = link_share(record)
    reading, source = reading_of(record, reading)
    split = record["split"]
    look_level = GAIN_LEVEL[split]
    arms = record["arms"]
    insts = record["instances"]
    failures = [
        {"world": i["world"], "seed": i["seed"], "arm": a, "failed": r["failed"]}
        for i in insts
        for a, r in i["arms"].items()
        if "failed" in r
    ]
    gating_h1 = [a for a in ("E",) + CONTROL_ARMS if a in arms]
    gating = [a for a in COMPARATORS + CONTROL_ARMS if a in arms]
    dropped_h1, complete_h1 = _drops(insts, gating_h1)
    dropped, complete = _drops(insts, gating)
    out = {
        "failures": failures,
        "split": split,
        "reading": reading,
        "reading_from": source,
        "fallback": fallback_statement(reading, share),
        "known_differences": list(KNOWN_DIFFERENCES),
        "label": "in synthetic worlds driven through the real modules; the generator family is readable by every "
        "agent",
        **registered_text(),
        "n": len(insts),
        "drops": {
            "H1": {
                "gating": gating_h1,
                "dropped": len(dropped_h1),
                "complete": len(complete_h1),
                "void": len(dropped_h1) * DROP_DIVISOR > len(insts),
            },
            "H2": {
                "gating": gating,
                "dropped": len(dropped),
                "complete": len(complete),
                "void": len(dropped) * DROP_DIVISOR > len(insts),
            },
        },
        "dropped": len(dropped),
        "complete": len(complete),
        "void_by_drops": len(dropped) * DROP_DIVISOR > len(insts),
        "digests": {k: record["digests"][k] for k in sorted(record["digests"])},
        "rotation": ROTATION_WORDS,
    }
    # measured facts beside B-GROW (section 5, COST): growth by table, S0 - E and each S+ arm - S0; phase C's outcomes
    sleeping = [a for a in SLEEP_ARMS if a in arms]
    out["growth"] = {
        "margin": REGISTERED["hypotheses"]["H2"]["conditions"]["B-GROW"]["margin"],
        # measured whatever the words (a void look still shows it): each sleep arm's file growth against E's
        "B-GROW": {
            a: _growth_ratio(complete, a, stats)
            for a in sleeping
            if "E" in arms
            and complete
            and all(
                "file_bytes_growth_per_cycle" in i["arms"].get(x, {})
                for i in complete
                for x in (a, "E")
            )
        },
        "by_table": {
            f"{a} - {b}": table_differences(complete, a, b)
            for a, b in [("S0", "E")] + [(s, "S0") for s in sleeping if s != "S0"]
            if a in arms and b in arms
        },
    }
    out["growth"]["bytes_from"] = next(
        (
            r["by_table"]["bytes_from"]
            for i in complete
            for r in i["arms"].values()
            if "by_table" in r
        ),
        None,
    )
    out["phase_c"] = phase_c(complete, sleeping)
    out["measured_reasons"] = {}
    missing = [
        c
        for c, present in (
            ("XN", sleep_arms.NOOP in arms and "S0" in arms),
            ("XP", "S+:planted-good" in arms and "E" in arms),
            ("XC", sleep_arms.CHEATER in arms),
        )
        if not present
    ]
    out["controls_missing"] = missing
    drops_words = f"more than n / {DROP_DIVISOR} instances dropped"

    # ---- H1 (its own drop set: E and the controls) ----
    if "S0" in arms and "E" in arms:
        s0_failed = [i for i in complete_h1 if "failed" in i["arms"]["S0"]]
        if out["drops"]["H1"]["void"] or not complete_h1:
            out["H1"] = {"outcome": "void", "reasons": {"instances": drops_words}}
        elif missing:
            out["H1"] = {
                "outcome": "void",
                "reasons": {"controls": f"missing: {', '.join(missing)}"},
            }
        else:
            measured = {}
            ctrl_h1 = controls(
                record,
                complete_h1,
                stats,
                reading=reading,
                look_level=look_level,
                measured=measured,
            )
            bad = _failed_controls(ctrl_h1, rule)
            if bad:
                out["H1"] = {
                    "outcome": "void",
                    "decided_by": bad,
                    "reasons": {name: "control failed" for name in bad},
                }
            elif s0_failed:
                out["H1"] = {
                    "outcome": "degraded",
                    "decided_by": ["S0 failed"],
                    "reasons": {
                        "S0": f"S0 failed on {len(s0_failed)} of the {len(complete_h1)} instances H1 keeps "
                        "(thresholds instances.candidate_failure)"
                    },
                }
            else:
                conds = conditions(
                    record,
                    "S0",
                    complete_h1,
                    stats,
                    reading=reading,
                    which="H1",
                    look_level=look_level,
                )
                out["H1"] = sw.judge_h1(ctrl_h1, conds, rule=rule) | {
                    "conditions": {k: _encode(v) for k, v in conds.items()}
                }
                out["H1"].pop("rule_module", None)
    if out["void_by_drops"] or not complete:
        out["planted"] = {}
        out["H2"] = {
            a: _void({"instances": drops_words})
            for a in sleep_arms.H2_ARMS
            if a in arms
        }
        return _growth_words(out)
    measured = {}
    ctrl = controls(
        record,
        complete,
        stats,
        reading=reading,
        look_level=look_level,
        measured=measured,
    )
    out["controls"] = {k: _encode(v) for k, v in ctrl.items()}
    out["controls_measured"] = _encode(measured)

    def fails(cand):
        return [i for i in complete if "failed" in i["arms"][cand]]

    def judge(cand, which, expected, comparators):
        bad = fails(cand)
        read = {}

        def candidate():
            if bad:
                raise RuntimeError(
                    f"the candidate failed on {len(bad)} complete instances"
                )
            read["conditions"] = conditions(
                record,
                cand,
                complete,
                stats,
                reading=reading,
                which=which,
                look_level=look_level,
            )
            return read["conditions"]

        v = rule.decide(ctrl, candidate, expected, comparators).as_dict()
        if "conditions" in read:
            v["conditions"] = {k: _encode(c) for k, c in read["conditions"].items()}
        if v["verdict"] == "not_exercised":
            v["words"] = NOT_EXERCISED_WORDS
        return v

    reg2 = hyp["H2"]["conditions"]
    out["planted"] = {}
    for arm in sleep_arms.PLANTED:
        if arm in arms:
            out["planted"][arm] = judge(
                arm,
                "planted",
                _expected(PLANTED_CONDITIONS, reg2),
                {"E": {"role": "harm"}},
            ) | {
                "label": "planted",
                "must_end": REGISTERED["planted"][
                    sleep_arms.PLANTED[arm]["requirement"]
                ]["must_end"],
                "R_beside": _beside(complete, arm, "R", stats, reading, look_level),
            }
    if sleep_arms.CHEATER in arms:
        out["cheater"] = judge(
            sleep_arms.CHEATER,
            "cheater",
            _expected(PLANTED_CONDITIONS + ["Z-TRUTH"], reg2),
            {"E": {"role": "harm"}},
        )
    good = out["planted"].get("S+:planted-good", {}).get("verdict")
    bad = out["planted"].get("S+:planted-bad", {}).get("verdict")
    planted_ok = good == "supported" and bad == "harmful"
    out["planted_ok"] = planted_ok
    out["H2"] = {}
    comparators = {k: {"role": v["role"]} for k, v in hyp["H2"]["comparators"].items()}
    for arm in sleep_arms.H2_ARMS:
        if arm not in arms:
            continue
        if not {"E", "R", "S0"} <= set(arms):
            out["H2"][arm] = _void({"comparators": "E, R and S0 must all run"})
            continue
        if missing:
            out["H2"][arm] = _void({"controls": f"missing: {', '.join(missing)}"})
            continue
        v = judge(arm, "H2", _expected(list(reg2), reg2), comparators)
        if not planted_ok:
            v = v | {
                "verdict": "void",
                "measured_verdict": v["verdict"],
                "reasons": v["reasons"]
                | {
                    "planted": f"P-13 ended {good}, P-14 ended {bad}: every H2 "
                    "verdict of the look is void"
                },
            }
        v["E_beside"] = _beside(complete, arm, "E", stats, reading, look_level)
        v["R_beside"] = _beside(complete, arm, "R", stats, reading, look_level)
        out["H2"][arm] = v
    # P-16's G-LATE (durable): PA_late's gain against E, R and S0 at the look's level, beside each H2 verdict
    late = REGISTERED["durable_P-16"]["G-LATE"]
    out["G-LATE"] = {}
    for arm in out["H2"]:
        if set(late["against"]) <= set(arms) and not fails(arm):
            conds = {
                a: _cond(
                    "gain",
                    "higher",
                    late["margin"],
                    _paired(complete, arm, a, reading, "PA_late"),
                    stats,
                    look_level,
                )
                for a in late["against"]
            }
            out["G-LATE"][arm] = {
                "conditions": {a: _encode(c) for a, c in conds.items()},
                "met": all(
                    rule._judge(rule.check(f"G-LATE:{a}", c))[0] == "met"
                    for a, c in conds.items()
                ),
            }
    out["described"] = _described(complete, stats, reading, look_level)
    out["S0_vs_E"] = differences(complete)
    return _growth_words(out)


def _growth_words(out) -> dict:
    """The measured reason (NEVER_ACTED) for a candidate that reads harmful through B-GROW alone while its phase C
    never acted; the word stays."""
    for arm, v in (out.get("H2") or {}).items():
        pc = out["phase_c"].get(arm)
        if (
            v.get("verdict") == "harmful"
            and v.get("decided_by") == ["B-GROW"]
            and pc
            and pc["acted_instances"] == 0
        ):
            out["measured_reasons"][arm] = NEVER_ACTED.format(arm=arm)
    return out


def _beside(complete, arm, other, stats, reading, level) -> dict | None:
    """`arm` - `other` on PA with its paired interval, reported beside a verdict and never gating; None when either
    did not run on every complete instance."""
    if not all(
        a in i["arms"] and "failed" not in i["arms"][a]
        for i in complete
        for a in (arm, other)
    ):
        return None
    d = _paired(complete, arm, other, reading, "PA")
    low, high = _bounds(stats, d, level)
    return {"PA": {"mean": statistics.fmean(d), "lower": low, "upper": high}}


def _growth_ratio(complete, cand, stats) -> dict:
    """B-GROW's quantity: the ratio of sums of `cand`'s file growth per cycle to E's over the complete instances,
    with its two-sided interval at SIDED_LEVEL (stats.ratio_bounds); bounds None when unbounded."""
    pairs = {
        f"{i['world']}/{i['seed']}": (
            i["arms"][cand]["file_bytes_growth_per_cycle"],
            i["arms"]["E"]["file_bytes_growth_per_cycle"],
        )
        for i in complete
    }
    r = stats.ratio_bounds(pairs, level=SIDED_LEVEL, side="two")
    return {
        "estimate": r["estimate"],
        "lower": r["lower"] if r["bounded"] else None,
        "upper": r["upper"] if r["bounded"] else None,
    }


def table_differences(complete, a, b) -> dict | None:
    """`a` - `b` of the growth by table (the rows' `by_table`), per cycle, mean over the complete instances on which
    both ran: {"tables": {name: {"rows", "bytes"}} (the tables that differ, largest bytes first; "(free pages)" the
    file's free pages), "file_bytes": the file growth's difference}; None when either has no `by_table`."""
    pairs = [
        (i["arms"][a], i["arms"][b])
        for i in complete
        if all(x in i["arms"] and "by_table" in i["arms"][x] for x in (a, b))
    ]
    if not pairs:
        return None
    sums, file = {}, 0.0
    for x, y in pairs:
        n = len(x["tasks_per_cycle"]) or 1
        for sign, r in ((1, x), (-1, y)):
            grown = dict(r["by_table"]["tables"])
            grown["(free pages)"] = {"rows": 0, "bytes": r["by_table"]["free_bytes"]}
            for name, d in grown.items():
                slot = sums.setdefault(name, {"rows": 0.0, "bytes": 0.0})
                for k in ("rows", "bytes"):
                    slot[k] = (
                        None
                        if d[k] is None or slot[k] is None
                        else slot[k] + sign * d[k] / n
                    )
            file += sign * r["by_table"]["file_bytes"] / n
    mean = {
        name: {k: None if v is None else v / len(pairs) for k, v in d.items()}
        for name, d in sums.items()
    }
    kept = {name: d for name, d in mean.items() if d["rows"] or d["bytes"]}
    return {
        "tables": dict(
            sorted(kept.items(), key=lambda kv: (-abs(kv[1]["bytes"] or 0), kv[0]))
        ),
        "file_bytes": file / len(pairs),
        "instances": len(pairs),
    }


def phase_c(complete, arms) -> dict:
    """Phase C's outcomes per sleep arm, summed over the complete instances (measured, from the cycles' own step
    rows): {"outcomes": {"submit:<word>"/"recheck:<word>": n}, "tasks_queued", "withheld", "reordered",
    "settings_rows", "settings_bytes", "acted_instances": instances on which it queued a task or withheld or
    reordered a subject, "instances"}."""
    out = {}
    for arm in arms:
        rows = [
            i["arms"][arm]
            for i in complete
            if arm in i["arms"] and "sleep" in i["arms"][arm]
        ]
        if not rows:
            continue
        outcomes = _summed({"x": r["sleep"]["discover"]} for r in rows).get("x", {})
        acted = _summed({"x": r["sleep"]["acted"]} for r in rows).get("x", {})

        def queued(r):
            return sum(
                n for k, n in r["sleep"]["discover"].items() if k.endswith(":queued")
            )

        out[arm] = {
            "outcomes": dict(sorted(outcomes.items())),
            "tasks_queued": sum(queued(r) for r in rows),
            "withheld": acted.get("withheld", 0),
            "reordered": acted.get("reordered", 0),
            "settings_rows": acted.get("settings_rows", 0),
            "settings_bytes": acted.get("settings_bytes", 0),
            "acted_instances": sum(
                1
                for r in rows
                if queued(r)
                or r["sleep"]["acted"].get("withheld")
                or r["sleep"]["acted"].get("reordered")
            ),
            "instances": len(rows),
        }
    return out


def differences(complete) -> list:
    """Preregistration 3: each complete instance on which S0's identity is not E's, with the cycles whose launches
    differ and the counts of cycles._changed (launch cycles, held cycles), for S2-D to attribute to section 3's
    sources."""
    out = []
    for i in complete:
        s0, e = i["arms"].get("S0"), i["arms"].get("E")
        if (
            not s0
            or not e
            or "failed" in s0
            or "failed" in e
            or s0["identity"] == e["identity"]
        ):
            continue
        mine, theirs = {}, {}
        for launches, into in ((s0["launches"], mine), (e["launches"], theirs)):
            for c, kind, name in launches:
                into.setdefault(c, []).append((kind, name))
        launch, held = vehicle._changed(s0, e)
        out.append(
            {
                "world": i["world"],
                "seed": i["seed"],
                "changed_launch_cycles": launch,
                "changed_held_cycles": held,
                "launch_cycles": sorted(
                    c for c in set(mine) | set(theirs) if mine.get(c) != theirs.get(c)
                ),
            }
        )
    return out


def _described(complete, stats, reading, level) -> dict:
    """The three-way pairs of the directive and S0 - K, with paired intervals and no verdict word."""
    out = {}
    pairs = [
        ("S0", "K"),
        ("S0", "E"),
        ("S+:all", "E"),
        ("S+:all", "K"),
        ("K", "E"),
        ("E", "R"),
        ("S0", "R"),
    ]
    for a, b in pairs:
        if all(
            a in i["arms"]
            and b in i["arms"]
            and "failed" not in i["arms"][a]
            and "failed" not in i["arms"][b]
            for i in complete
        ):
            d = _paired(complete, a, b, reading, "PA")
            low, high = _bounds(stats, d, level)
            out[f"{a} - {b}"] = {
                "PA": {"mean": statistics.fmean(d), "lower": low, "upper": high}
            }
    if all("K" in i["arms"] and "failed" not in i["arms"]["K"] for i in complete):
        out["K_autonomous_tasks_per_instance"] = statistics.fmean(
            i["arms"]["K"]["autonomous_tasks"] for i in complete
        )
        out["K_allowance_per_instance"] = statistics.fmean(
            sum(i["arms"]["K"]["allowance"]) for i in complete
        )
    return out


def words(v) -> dict:
    """The verdict words of a verdict output: H1's outcome, each planted arm's, the cheater's, each H2 arm's."""
    out = {"H1": (v.get("H1") or {}).get("outcome")}
    out |= {arm: x["verdict"] for arm, x in (v.get("planted") or {}).items()}
    if "cheater" in v:
        out[sleep_arms.CHEATER] = v["cheater"]["verdict"]
    out |= {arm: x["verdict"] for arm, x in (v.get("H2") or {}).items()}
    return out


def policy_verdicts(held_out_1=None, held_out_2=None) -> dict:
    """The file sleep's phase E reads (neuroscifi.sleep.report.policies(); src/neuroscifi/sleep/data/
    policy_verdicts.json), in exactly its shape: {"version": 1, "evidence", "policies": [{"policy", "category",
    "verdict"}], "model_weights": []}, one entry per candidate of the registry. `held_out_1` and `held_out_2` are
    (verdict output, its file's SHA-256) of the two held-out looks, or None. A development verdict is refused
    (ValueError): nothing chosen or seen on development is shipped. The word of a policy:
      supported     only when H2 said supported for it on held_out_1 AND again on held_out_2 at the same n (the
                    registered replication, section 1)
      inconclusive  supported on held_out_1, with no replication yet
      otherwise     the last held-out look's word for it (not_exercised written as unsupported: it refutes the
                    candidate, section 1, and refs.VERDICTS has no other word for it), or not_run without a look
    evidence: "none" without a look, else the first 16 hex of the SHA-256 of the last held-out verdict read (refs'
    digest shape)."""
    from ...sleep import refs

    looks = []
    for want, given in (("held_out_1", held_out_1), ("held_out_2", held_out_2)):
        if given is None:
            continue
        v, sha = given
        if v.get("split") != want:
            raise ValueError(
                f"the {want} verdict given is a {v.get('split')} verdict; a policy's word comes from the held-out "
                "looks only"
            )
        if not re.fullmatch(r"[0-9a-f]{64}", str(sha)):
            raise ValueError("a held-out verdict is named by its SHA-256")
        looks.append(v)
    if held_out_2 is not None and held_out_1 is None:
        raise ValueError(
            "a replication is read only with the held_out_1 look it replicates"
        )
    if len(looks) == 2 and looks[0].get("n") != looks[1].get("n"):
        raise ValueError("the replication did not run at held_out_1's n")

    def word(v, arm):
        got = ((v.get("H2") or {}).get(arm) or {}).get("verdict")
        if got is None:
            return None
        return "unsupported" if got == "not_exercised" else got

    out = []
    for name, c in sleep_arms.CANDIDATES.items():
        arm = f"S+:{name}"
        said = [word(v, arm) for v in looks]
        if not said or said[0] is None:
            verdict_word = "not_run"
        elif len(said) == 1:
            verdict_word = "inconclusive" if said[0] == "supported" else said[0]
        elif said[0] == "supported" and said[1] == "supported":
            verdict_word = "supported"
        elif said[0] == "supported":
            verdict_word = said[1] or "not_run"
        else:
            verdict_word = said[0]
        if verdict_word not in refs.VERDICTS:
            raise ValueError(f"{verdict_word!r} is not a word of refs.VERDICTS")
        out.append({"policy": name, "category": c["category"], "verdict": verdict_word})
    evidence = (held_out_2 or held_out_1)[1][:16] if looks else "none"
    return {"version": 1, "evidence": evidence, "policies": out, "model_weights": []}


# ---- the held-out gate and Part 2's n ---------------------------------------------------------------------------------


class HeldOutRefused(Exception):
    """A held-out look may not run: the words say why."""


class _Opened:
    """What open_held_out() found: the set, its spend line's seeds and arms, the development verdict's reading."""

    def __init__(
        self, split, seeds, arms, reading, development, held_out_1, commit=None
    ):
        self.split, self.seeds, self.arms = split, tuple(seeds), tuple(arms)
        self.reading, self.development, self.held_out_1 = (
            reading,
            development,
            held_out_1,
        )
        self.commit = commit


def _git(*args) -> str | None:
    try:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None


def _ledger_name() -> str:
    return str(LEDGER.relative_to(ROOT)) if LEDGER.is_relative_to(ROOT) else LEDGER.name


def _append(line) -> dict:
    """Append `line` to the seed ledger's entries as text (every earlier byte stays), written to a file beside it,
    flushed to the disk and renamed over it (a kill leaves the old ledger or the new one, never half of one)."""
    text = LEDGER.read_text()
    before = json.loads(text)
    entries = before.get("entries") or []
    end = "\n  ]\n}\n"
    if entries and text.endswith(end):
        new = text[: -len(end)] + ",\n    " + json.dumps(line) + end
    else:
        new = json.dumps(before | {"entries": entries + [line]}, indent=2) + "\n"
    if json.loads(new).get("entries") != entries + [line]:
        raise RuntimeError(
            f"the {line['event']} line could not be appended to the ledger"
        )
    part = LEDGER.with_name(LEDGER.name + ".part")
    with part.open("w") as fh:
        fh.write(new)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(part, LEDGER)
    folder = os.open(LEDGER.parent, os.O_RDONLY)
    try:
        os.fsync(folder)
    finally:
        os.close(folder)
    return line


def record_result(opened, sha256) -> dict:
    """Append the look's `result` line to the seed ledger (LEDGER) after a held-out run, whatever happened to it:
    `sha256` the record's SHA-256, or "failed" (section 9: one run per held-out set; open_held_out refuses the set
    from then on). The file is appended to as text, so every earlier line stays byte for byte."""
    return _append(
        {
            "event": "result",
            "set": opened.split,
            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "seeds": list(opened.seeds),
            "sha256": sha256,
        }
    )


def _marks() -> Path:
    """The file that keeps every opening of a held-out set outside the working tree (MARKS)."""
    if MARKS is not None:
        return Path(MARKS)
    common = _git("rev-parse", "--git-common-dir")
    if common is None or not common.strip():
        raise HeldOutRefused(
            "git could not say where its directory is (rev-parse --git-common-dir): a held-out look runs in a "
            "git checkout only"
        )
    return (ROOT / common.strip()).resolve() / "neuroscifi-sleep-held-out-opened.jsonl"


def _marked(fh, split) -> bool:
    """Whether the marks file (open, at its start) names `split`; a line it cannot read counts as a mark."""
    for raw in fh.read().splitlines():
        if not raw.strip():
            continue
        try:
            if json.loads(raw).get("set") in (split, None):
                return True
        except (ValueError, AttributeError):
            return True
    return False


def _opened_before(split) -> str | None:
    """The refusal when this clone has opened `split` before (its mark, outside the working tree); else None."""
    path = _marks()
    if not path.exists():
        return None
    with path.open() as fh:
        if not _marked(fh, split):
            return None
    return (
        f"{split} was opened before in this clone ({path.name} in git's directory keeps every opening; a checkout of "
        "the ledger does not remove it): the set is spent. Put its opened and result lines back in the ledger, "
        "commit it, and never run the set again"
    )


def _mark_opened(opened) -> dict:
    """Before any world is generated: the opening's mark (outside the tree) and its `opened` line in the seed
    ledger, each flushed to the disk, under a lock on the marks file (two runs at once: the second is refused)."""
    line = {
        "event": "opened",
        "set": opened.split,
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "seeds": list(opened.seeds),
        "arms": list(opened.arms),
        "commit": opened.commit,
        "development_record_sha256": opened.development["record_sha256"],
    }
    with _marks().open("a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        fh.seek(0)
        if _marked(fh, opened.split):
            raise HeldOutRefused(_opened_before(opened.split))
        fh.write(json.dumps(line) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
        _append(line)
    return line


def tree() -> dict:
    """{"commit": HEAD, "dirty": [paths with uncommitted changes or untracked, relative to the checkout]};
    HeldOutRefused when git cannot say (a tree it cannot read is never read as clean)."""
    head = _git("rev-parse", "HEAD")
    status = _git("status", "--porcelain", "--untracked-files=all")
    if head is None or status is None:
        raise HeldOutRefused(
            "git could not read the tree (rev-parse or status failed): a held-out look runs committed code only"
        )
    return {
        "commit": head.strip(),
        "dirty": sorted(
            line[3:].strip() for line in status.splitlines() if line.strip()
        ),
    }


def _verdict_named(v, what) -> str:
    sha = v.get("record_sha256")
    if not re.fullmatch(r"[0-9a-f]{64}", str(sha or "")):
        raise HeldOutRefused(
            f"the {what} does not name its record by SHA-256 (record_sha256)"
        )
    if v.get("digests") is None or any(
        v["digests"].get(k) != digests()[k]
        for k in (
            "thresholds_sha256",
            "generator_sha256",
            "splits_sha256",
            "seeds_sha256",
            "preregistration_sha256",
        )
    ):
        raise HeldOutRefused(f"the {what}'s digests are not the files' now")
    return sha


def _history(ledger_name, spend) -> None:
    """Each committed version of the ledger along HEAD's first parents, from the first that holds `spend` to HEAD's,
    begins with the version before it (HeldOutRefused otherwise: a commit removed or edited an entry)."""
    revs = _git("rev-list", "--first-parent", "--reverse", "HEAD", "--", ledger_name)
    if revs is None:
        raise HeldOutRefused(
            f"the ledger's history could not be read (git rev-list HEAD -- {ledger_name})"
        )
    versions = []
    for rev in revs.split():
        try:
            versions.append(
                json.loads(_git("show", f"{rev}:{ledger_name}")).get("entries", [])
            )
        except (TypeError, ValueError, AttributeError):
            raise HeldOutRefused(
                f"the ledger committed at {rev[:12]} could not be read: every committed version since the spend "
                "line's is checked"
            ) from None
    since = next((k for k, v in enumerate(versions) if spend in v), None)
    if since is None:
        raise HeldOutRefused(
            "the spend line is in no committed version of the ledger along HEAD's history"
        )
    for older, newer in zip(versions[since:], versions[since + 1 :]):
        if newer[: len(older)] != older:
            raise HeldOutRefused(
                "a commit since the spend line's removed or edited a ledger entry: every committed version of the "
                "ledger must begin with the one before it (entries are appended, never edited or removed)"
            )


def _development_record(path, sha) -> dict:
    """The development record the verdict names: a .json or .json.gz file whose unpacked bytes have SHA-256 `sha`."""
    if path is None:
        raise HeldOutRefused(
            "no development record was given: give the record the development verdict names (--development-record)"
        )
    path = Path(path)
    if not path.name.endswith((".json", ".json.gz")):
        raise HeldOutRefused("the development record is a .json or .json.gz file")
    try:
        data = path.read_bytes()
        if path.name.endswith(".gz"):
            data = gzip.decompress(data)
    except (OSError, EOFError) as exc:
        raise HeldOutRefused(
            f"the development record could not be read ({type(exc).__name__})"
        ) from None
    if hashlib.sha256(data).hexdigest() != sha:
        raise HeldOutRefused(
            "the development record is not the one the development verdict names (the SHA-256 of its unpacked "
            "bytes is not record_sha256)"
        )
    try:
        record = json.loads(data)
    except ValueError:
        raise HeldOutRefused("the development record is not JSON") from None
    if not isinstance(record, dict) or record.get("split") != "development":
        raise HeldOutRefused("the development record is not a development record")
    return record


def open_held_out(split, n, arms, *, rule, stats, **kwargs) -> _Opened:
    """The gate of a held-out look (section 9; check_held_out), then, before it returns and so before any world can
    be generated, the opening's mark outside the tree and its `opened` line in the seed ledger, each flushed to the
    disk: from then on the set is refused, whether the run ends, fails or is killed."""
    opened = check_held_out(split, n, arms, rule=rule, stats=stats, **kwargs)
    _mark_opened(opened)
    return opened


def check_held_out(
    split,
    n,
    arms,
    *,
    development_verdict,
    rule,
    stats,
    development_record=None,
    held_out_1_verdict=None,
    ledger_path=None,
) -> _Opened:
    """The gate of a held-out look (section 9), checked before any world is generated; HeldOutRefused otherwise.
    It writes nothing (open_held_out marks the opening):
    - the committed ledger only (LEDGER), beginning with every entry committed at HEAD unchanged and in order: a
      `spend` entry for the set, itself committed at HEAD, and no `opened` or `result` entry for the set (open_held_out
      appends the first, the script the second); no mark of an earlier opening of the set in this clone (MARKS);
      every committed version of the ledger since the commit that added the spend line beginning with the version
      before it; the spend line's seeds the first n/2 of the set in ascending order, n twice its seeds, `arms` the
      spend line's arms, and its digests the files' now;
    - a clean tree (the ledger alone may differ) at the spend line's commit (or at a later commit that changed the
      ledger alone);
    - the development verdict: development, P-13 supported and P-14 harmful, at least n complete instances, its
      record named by SHA-256, its digests the files' now, its reading computed (READING_COMPUTED, never given by
      hand);
    - held_out_2 only after held_out_1: a held_out_1 verdict at the same n, named by its record's SHA-256, with H2
      supported for at least one candidate (the replication of a supported result);
    - the development record the verdict names (`development_record`, .json or .json.gz, the SHA-256 of its unpacked
      bytes record_sha256): its verdict recomputed (verdict(), with `rule` and `stats`) gives P-13 supported, P-14
      harmful and at least n complete instances, and the given verdict's words, complete count, reading and its
      source are the recomputed ones. The recomputed reading is the look's."""
    if split not in sleep_splits.HELD_OUT:
        raise ValueError(f"{split!r} is not a held-out set")
    if ledger_path is not None and Path(ledger_path).resolve() != LEDGER.resolve():
        raise HeldOutRefused(
            "only the committed ledger (docs/quality/evidence/sleep_seed_ledger.json) opens a held-out set"
        )
    ledger = json.loads(LEDGER.read_text())
    ledger_name = _ledger_name()
    committed = _git("show", f"HEAD:{ledger_name}")
    if committed is None:
        raise HeldOutRefused(
            f"the committed ledger could not be read (git show HEAD:{ledger_name})"
        )
    kept = json.loads(committed).get("entries", [])
    if ledger.get("entries", [])[: len(kept)] != kept:
        raise HeldOutRefused(
            "the ledger does not begin with every committed entry, unchanged and in order: entries are appended, "
            "never edited or removed"
        )
    entries = [e for e in ledger.get("entries", []) if e.get("set") == split]
    spends = [k for k, e in enumerate(entries) if e.get("event") == "spend"]
    if not spends:
        raise HeldOutRefused(
            f"{split} has no spend line in the ledger; only the look's spend entry (S2-D) opens it"
        )
    spend = entries[spends[-1]]
    if any(e.get("event") == "result" for e in entries):
        raise HeldOutRefused(
            f"{split} was already scored: the ledger holds a result entry for it (one run per held-out set)"
        )
    if any(e.get("event") == "opened" for e in entries):
        raise HeldOutRefused(
            f"{split} was opened before: the ledger holds an opened entry for it (a run that was killed, or whose "
            "result line was lost). The set is spent: commit the ledger as it stands and never run the set again"
        )
    before = _opened_before(split)
    if before is not None:
        raise HeldOutRefused(before)
    if spend not in kept:
        raise HeldOutRefused(
            f"{split}'s spend line is not committed at HEAD: commit the ledger with the spend line (git add "
            f"{ledger_name}, then git commit), and run the look from that commit"
        )
    _history(ledger_name, spend)
    seeds = list(spend.get("seeds") or [])
    if not seeds or seeds != sorted(sleep_splits.SEEDS[split])[: len(seeds)]:
        raise HeldOutRefused(
            f"the spend line's seeds are not the first n/2 of {split} in ascending order"
        )
    if n != 2 * len(seeds):
        raise HeldOutRefused(f"n={n} is not twice the spend line's {len(seeds)} seeds")
    if sorted(arms) != sorted(spend.get("arms") or []):
        raise HeldOutRefused("the arms are not the spend line's arms")
    now = digests()
    for key in (
        "preregistration_sha256",
        "thresholds_sha256",
        "generator_sha256",
        "splits_sha256",
    ):
        if spend.get(key) != now[key]:
            raise HeldOutRefused(f"the spend line's {key} does not match the file now")
    state = tree()
    others = [p for p in state["dirty"] if p != ledger_name]
    if state["commit"] is None or others:
        raise HeldOutRefused(
            "the tree is not clean (uncommitted: "
            + (", ".join(others[:5]) or "no commit")
            + "): a held-out look runs committed code only"
        )
    if state["commit"] != spend.get("commit"):
        changed = _git("diff", "--name-only", str(spend.get("commit")), state["commit"])
        if changed is None or set(changed.split()) - {ledger_name}:
            raise HeldOutRefused(
                "HEAD is not the spend line's commit (and more than the ledger changed since)"
            )
    dev = development_verdict
    if not isinstance(dev, dict) or dev.get("split") != "development":
        raise HeldOutRefused(
            "no development verdict was given: the planted controls must have passed on development first"
        )
    got = words(dev)
    if (
        got.get("S+:planted-good") != "supported"
        or got.get("S+:planted-bad") != "harmful"
    ):
        raise HeldOutRefused(
            f"on development P-13 ended {got.get('S+:planted-good')} and P-14 ended "
            f"{got.get('S+:planted-bad')}: no held-out look is run (section 4)"
        )
    if not isinstance(dev.get("complete"), int) or dev["complete"] < n:
        raise HeldOutRefused(
            f"the development verdict has {dev.get('complete')} complete instances, fewer than the look's n={n}"
        )
    dev_sha = _verdict_named(dev, "development verdict")
    if dev.get("reading") not in ("all", "fallback"):
        raise HeldOutRefused("the development verdict holds no reading")
    if dev.get("reading_from") != READING_COMPUTED:
        raise HeldOutRefused(
            f"the development verdict's reading came from {dev.get('reading_from')!r}, not from {READING_COMPUTED} "
            "(section 5): a reading given by hand is not carried to a held-out look"
        )
    first = None
    if split == "held_out_2":
        first = held_out_1_verdict
        if not isinstance(first, dict) or first.get("split") != "held_out_1":
            raise HeldOutRefused(
                "held_out_2 replicates a held_out_1 look: give its verdict"
            )
        if first.get("n") != n:
            raise HeldOutRefused(
                f"held_out_1 ran at n={first.get('n')}; the replication runs at the same n"
            )
        _verdict_named(first, "held_out_1 verdict")
        if not any(
            v.get("verdict") == "supported" for v in (first.get("H2") or {}).values()
        ):
            raise HeldOutRefused(
                "held_out_1 supported no candidate: there is nothing to replicate"
            )
    # the verdict's fields are not taken on trust: it is recomputed from the record it names
    record = _development_record(development_record, dev_sha)
    try:
        again = verdict(record, rule, stats)
    except (ValueError, KeyError, TypeError) as exc:
        raise HeldOutRefused(
            f"the development verdict could not be recomputed from its record ({type(exc).__name__}: {exc})"
        ) from None
    redone = words(again)
    if (
        redone.get("S+:planted-good") != "supported"
        or redone.get("S+:planted-bad") != "harmful"
        or again["complete"] < n
    ):
        raise HeldOutRefused(
            f"recomputed from its record, the development verdict has P-13 {redone.get('S+:planted-good')}, P-14 "
            f"{redone.get('S+:planted-bad')} and {again['complete']} complete instances: no held-out look is run "
            f"at n={n} (section 4)"
        )
    differ = [
        name
        for name, given, real in (
            ("words", got, redone),
            ("complete", dev["complete"], again["complete"]),
            ("reading", dev["reading"], again["reading"]),
            ("reading_from", dev.get("reading_from"), again["reading_from"]),
        )
        if given != real
    ]
    if differ:
        raise HeldOutRefused(
            "the development verdict is not the one its record gives (recomputed from the record it names; "
            f"differs in: {', '.join(differ)})"
        )
    return _Opened(
        split,
        seeds,
        arms,
        again["reading"],
        {"record_sha256": dev_sha, "reading": again["reading"]},
        None if first is None else {"record_sha256": first["record_sha256"]},
        state["commit"],
    )


def held_out_refusal(split, n, arms, **kwargs) -> str | None:
    """None when the gate would open the set (check_held_out; development and pilot need nothing); else its words.
    Nothing is written."""
    if split not in sleep_splits.HELD_OUT:
        return None
    try:
        check_held_out(split, n, arms, **kwargs)
    except HeldOutRefused as exc:
        return str(exc)
    return None


def spreads(record, *, reading) -> tuple[dict, dict]:
    """Part 2's inputs from a development record: ({id: {"kind", "margin"}}, {id: sd}), each sd the largest
    standard deviation (statistics.stdev) of the paired per-instance differences over the comparisons the condition
    gates (H2: each S+ and S+:all; H1: S0; G-LATE: PA_late against E, R and S0, over each S+ and S+:all)."""
    hyp = REGISTERED["hypotheses"]
    ok = [
        i
        for i in record["instances"]
        if all("failed" not in r for r in i["arms"].values())
    ]
    conds, sds = {}, {}
    for which, names in SIZED.items():
        cands = (
            [a for a in sleep_arms.H2_ARMS if a in record["arms"]]
            if which == "H2"
            else ["S0"]
        )
        for name in names:
            spec = hyp[which]["conditions"][name]
            metric = "BRIER" if spec["metric"] == "BRIER" else spec["metric"]
            sd = max(
                statistics.stdev(_paired(ok, c, spec["against"], reading, metric))
                for c in cands
            )
            conds[f"{which}:{name}"] = {"kind": spec["kind"], "margin": spec["margin"]}
            sds[f"{which}:{name}"] = sd
    late = REGISTERED["durable_P-16"]["G-LATE"]
    for against in late["against"]:
        cands = [a for a in sleep_arms.H2_ARMS if a in record["arms"]]
        sds[f"G-LATE:{against}"] = max(
            statistics.stdev(_paired(ok, c, against, reading, "PA_late")) for c in cands
        )
        conds[f"G-LATE:{against}"] = {"kind": "gain", "margin": late["margin"]}
    return conds, sds


def size(record, stats, *, reading) -> dict:
    """Part 2's n: sleep_worlds.instances_required over every sized condition (SIZED), with the floor and the ceiling
    the thresholds file registers (even)."""
    conds, sds = spreads(record, reading=reading)
    out = sw.instances_required(
        conds, sds, stats=stats, floor=N_FLOOR, ceiling=N_CEILING
    )
    out.pop("stats_module", None)
    out["sds"] = sds
    out["note"] = (
        f"run at n={out['n']}, gates as registered"
        if out["above_ceiling"]
        else f"n={out['n']}"
    )
    return out
