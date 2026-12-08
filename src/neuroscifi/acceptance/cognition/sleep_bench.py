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
           sleep_arms.decide and handed to the connectors registered with connect() (none until the phases exist)
  S+:noop  S+ at every default (control XN)
  S+:planted-good, S+:planted-bad   P-13 and P-14 (sleep_arms.planted, before the tick)
  S+:cheater   the planted-good policy under an undeclared name (control XC, run time)
  R        the blind rotation (cycles.references round_robin), links read from the link pages at each birth
  O        the oracle (reported, never a comparator)

The sleep step models one instant (the vehicle compresses a day to an instant): the owner's "sleep now" at the
cycle's instant (start_now; the default schedule 23:00-06:00 never contains the vehicle's 08:00 UTC), then advance
until the cycle closes. Host facts are stubbed as the vehicle stubs the resource gate: sleep's monotonic clock reads
0 (no time passes inside the instant: no deadline, no slice bound), its resident-memory check reads 0, and the host
zone is UTC. Tasks a working step queues are run after that step (the vehicle's worker), so none is still open at the
close; the cancelled count is recorded per cycle (section 3, item 1).

`rule` and `stats` (neuroscifi.acceptance.mcs.rule and .stats) are passed in by the caller (scripts/bench_sleep.py,
the tests): no module of src outside that package may import it (tests/webcortex/test_background.py).
"""

import hashlib
import json
import math
import statistics
import time
from contextlib import ExitStack, contextmanager
from datetime import timezone
from pathlib import Path
from unittest import mock

from . import cycles as vehicle, sleep_arms, sleep_splits, sleep_worlds as sw

ROOT = Path(__file__).resolve().parents[4]
ARMS_FILE = Path(__file__).resolve().parent / "sleep_arms.py"
THRESHOLDS = ROOT / "docs" / "quality" / "evidence" / "sleep_thresholds.json"
PREREGISTRATION = ROOT / "docs" / "sleep" / "PREREGISTRATION.md"
WORLDS_FILE = Path(sw.__file__).resolve()
SPLITS_FILE = Path(sleep_splits.__file__).resolve()
SCHEMA = "neuroscifi/sleep/bench/v1"
BY = "owner:harness"
MAX_SLICES = 50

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
GAIN_LEVEL = {"development": 0.99, "held_out_1": 0.99, "held_out_2": 0.95}  # two-sided
SIDED_LEVEL = (
    0.90  # two-sided 0.90: each bound one-sided 0.05 (non-inferiority, budget)
)
NOT_EXERCISED_WORDS = "not supported: not exercised by this world"
CONNECTORS = []  # functions (db, cycle row, decisions) -> None; the second round registers the phases' reader


def connect(fn):
    """Register a connector: called with the individual's database, the sleep cycle's row and what
    sleep_arms.decide returned, right after it returned and before the cycle's first slice."""
    CONNECTORS.append(fn)
    return fn


def disconnect(fn) -> None:
    CONNECTORS.remove(fn)


# ---- digests ---------------------------------------------------------------------------------------------------------


def _file_sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def thresholds_sha() -> str:
    """The thresholds file's digest by its own rule (canonical JSON)."""
    data = json.loads(THRESHOLDS.read_text())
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
        }
        opened = cycle.start_now(run.db, run.now, by=BY)
        rec["start"], rec["reason"] = opened["action"], opened.get("reason")
        if opened["action"] == "opened":
            cid = opened["cycle"]
            view = sw.learner_view(run.world, run.cycle)
            with _guarded(run, self.count):
                if self.params is not None:
                    row = cycle.get(run.db, cid)
                    decisions = sleep_arms.decide(self.params, view, run.db, row)
                    rec["decisions"] = decisions
                    for fn in list(CONNECTORS):
                        fn(run.db, row, decisions)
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
        rec["reads"] = self.count.n
        rec["missed_rows"] = run.db.execute(
            "SELECT count(*) FROM sleep_cycles WHERE state='missed'"
        ).fetchone()[0]
        rec["wall_seconds"] = time.perf_counter() - started
        return rec


@contextmanager
def _sleep_environment(hook):
    """Host facts stubbed for the whole run (the tick's own advance reads them too): sleep's clock, its resident
    size and the host zone; and the queued tasks of each working step run after it."""
    from ...sleep import cycle, window

    real = cycle._run_step

    def run_step(db, row, step, holder, clock):
        done = real(db, row, step, holder, clock)
        if step.phase != cycle.CLOSE_PHASE:
            hook.queued()
        return done

    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(cycle, "_monotonic", lambda: 0.0))
        stack.enter_context(mock.patch.object(cycle, "_resident", lambda: 0))
        stack.enter_context(mock.patch.object(window, "_system", lambda: timezone.utc))
        stack.enter_context(mock.patch.object(cycle, "_run_step", run_step))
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
        out = vehicle.run_world(
            spec,
            seed,
            frozenset(mechanisms),
            generate=sw.harness_world,
            harness=harness,
        )
    row = _vehicle_row(world, out, stats, reads=planted.reads if planted else None)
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


def run_instance(world_spec, seed, arms, stats, *, cycles=None, carried=None) -> dict:
    """Every arm of `arms` on one instance; an arm that fails is recorded as {"failed": words}, never dropped here.
    Then LE and FWT_birth against N, when N ran."""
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
    hyp = json.loads(THRESHOLDS.read_text())["hypotheses"]
    registered = hyp["H1"]["conditions"] if which == "H1" else hyp["H2"]["conditions"]
    names = (
        ["G-E", "Z-ALLOW", "Z-SELF", "Z-WIRE", "Z-RISE"]
        if which == "planted"
        else ["G-E", "Z-ALLOW", "Z-SELF", "Z-WIRE", "Z-RISE", "Z-TRUTH"]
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
            pairs = {
                f"{i['world']}/{i['seed']}": (
                    i["arms"][cand]["file_bytes_growth_per_cycle"],
                    i["arms"]["E"]["file_bytes_growth_per_cycle"],
                )
                for i in complete
            }
            r = stats.ratio_bounds(pairs, level=SIDED_LEVEL, side="two")
            out[name] = {
                "estimate": r["estimate"],
                "lower": r["lower"] if r["bounded"] else None,
                "upper": r["upper"] if r["bounded"] else None,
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


def controls(record, complete, stats, *, reading, look_level) -> dict:
    """XN, XP and XC in decide's form, from the control and comparator arms only."""
    arms = record["arms"]
    out = {}
    if sleep_arms.NOOP in arms and "S0" in arms:
        diffs = [0.0]
        for i in complete:
            a, b = i["arms"][sleep_arms.NOOP], i["arms"]["S0"]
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
        low = -math.inf if low is None else low
        out["XP"] = {
            "estimate": low,
            "lower": low,
            "upper": low,
            "margin": 0.0,
            "direction": "higher",
            "kind": "control",
        }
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


def verdict(record, rule, stats, *, reading=None) -> dict:
    """The registered verdicts of a run record: failures and drops first, the controls, H1 (judge_h1), the planted
    arms and the cheater (rule.decide, E the only comparator), then H2 (rule.decide; every H2 verdict void when P-13
    is not supported or P-14 not harmful), and the descriptive three-way pairs. `reading` "all" or "fallback" (the
    probe kinds of section 5); None: from this record's E held-link share against LINK_FLOOR."""
    sw._module(rule, "neuroscifi.acceptance.mcs.rule")
    sw._module(stats, "neuroscifi.acceptance.mcs.stats")
    hyp = json.loads(THRESHOLDS.read_text())["hypotheses"]
    share = link_share(record)
    if reading is None:
        reading = "fallback" if share is not None and share < sw.LINK_FLOOR else "all"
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
    gating = [a for a in COMPARATORS + CONTROL_ARMS if a in arms]
    dropped = [
        i
        for i in insts
        if any("failed" in i["arms"][a] for a in gating)
        or all("failed" in r for r in i["arms"].values())
    ]
    complete = [i for i in insts if i not in dropped]
    out = {
        "split": split,
        "reading": reading,
        "E_held_link_share": share,
        "link_floor": sw.LINK_FLOOR,
        "failures": failures,
        "n": len(insts),
        "dropped": len(dropped),
        "complete": len(complete),
        "void_by_drops": len(dropped) > len(insts) / 10,
    }
    if out["void_by_drops"] or not complete:
        out["H1"] = {
            "outcome": "void",
            "reasons": {"instances": "more than n / 10 instances dropped"},
        }
        out["planted"], out["H2"] = (
            {},
            {
                a: {
                    "verdict": "void",
                    "reasons": {"instances": "more than n / 10 instances dropped"},
                }
                for a in sleep_arms.H2_ARMS
                if a in arms
            },
        )
        return out
    ctrl = controls(record, complete, stats, reading=reading, look_level=look_level)
    out["controls"] = {k: _encode(v) for k, v in ctrl.items()}

    def fails(cand):
        return [i for i in complete if "failed" in i["arms"][cand]]

    if "S0" in arms and "E" in arms:
        if fails("S0"):
            out["H1"] = {
                "outcome": "degraded",
                "decided_by": ["S0 failed"],
                "reasons": {
                    "S0": f"S0 failed on {len(fails('S0'))} complete instances"
                },
            }
        else:
            conds = conditions(
                record,
                "S0",
                complete,
                stats,
                reading=reading,
                which="H1",
                look_level=look_level,
            )
            out["H1"] = sw.judge_h1(ctrl, conds, rule=rule) | {
                "conditions": {k: _encode(v) for k, v in conds.items()}
            }
            out["H1"].pop("rule_module", None)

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
    planted_names = ["G-E", "Z-ALLOW", "Z-SELF", "Z-WIRE", "Z-RISE"]
    out["planted"] = {}
    for arm in sleep_arms.PLANTED:
        if arm in arms:
            out["planted"][arm] = judge(
                arm, "planted", _expected(planted_names, reg2), {"E": {"role": "harm"}}
            ) | {"label": "planted", "must_end": sleep_arms.PLANTED[arm]["must_end"]}
    if sleep_arms.CHEATER in arms:
        out["cheater"] = judge(
            sleep_arms.CHEATER,
            "cheater",
            _expected(planted_names + ["Z-TRUTH"], reg2),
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
            out["H2"][arm] = {
                "verdict": "void",
                "reasons": {"comparators": "E, R and S0 must all run"},
            }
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
        out["H2"][arm] = v
    # P-16's G-LATE (durable): PA_late's gain against E, R and S0 at the look's level, beside each H2 verdict
    late = json.loads(THRESHOLDS.read_text())["durable_P-16"]["G-LATE"]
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


def policy_verdicts(verdict_out=None, evidence=None) -> dict:
    """What sleep's phase E lists (spec 9, E): {policy: {"verdict": word, "evidence": file name}} for every candidate
    of the registry, from a committed evidence record's verdict; {"verdict": "not_run"} when there is none."""
    out = {}
    for name in sleep_arms.CANDIDATES:
        arm = f"S+:{name}"
        if verdict_out is None or arm not in (verdict_out.get("H2") or {}):
            out[name] = {"verdict": "not_run", "evidence": None}
        else:
            out[name] = {
                "verdict": verdict_out["H2"][arm]["verdict"],
                "evidence": Path(evidence).name,
            }
    return out


# ---- the held-out gate and Part 2's n ---------------------------------------------------------------------------------


def held_out_refusal(split, seeds, ledger, development_verdict) -> str | None:
    """None when a held-out look may run; else why not. A held-out set runs only (1) after its spend line: a
    `spend` entry of the ledger for the set, with no `result` entry after it, whose seeds are the first of the set
    in ascending order and are exactly `seeds`, and whose digests match the files now; and (2) when on development P-13
    ended supported and P-14 harmful (section 4). Development and pilot need neither."""
    if split not in sleep_splits.HELD_OUT:
        return None
    entries = [e for e in (ledger or {}).get("entries", []) if e.get("set") == split]
    spends = [k for k, e in enumerate(entries) if e.get("event") == "spend"]
    if not spends:
        return f"{split} has no spend line in the ledger; only the look's spend entry (S2-D) opens it"
    spend = entries[spends[-1]]
    if any(e.get("event") == "result" for e in entries[spends[-1] + 1 :]):
        return f"{split} was already scored: its spend line has a result entry"
    first = sorted(sleep_splits.SEEDS[split])[: len(spend.get("seeds") or [])]
    if list(spend.get("seeds") or []) != first or not first:
        return f"the spend line's seeds are not the first n/2 of {split} in ascending order"
    if sorted(seeds) != first:
        return "the seeds asked for are not the spend line's seeds"
    now = digests()
    for key in (
        "preregistration_sha256",
        "thresholds_sha256",
        "generator_sha256",
        "splits_sha256",
    ):
        if spend.get(key) != now[key]:
            return f"the spend line's {key} does not match the file now"
    if development_verdict is None or development_verdict.get("split") != "development":
        return "no development verdict was given: the planted controls must have passed on development first"
    got = words(development_verdict)
    if (
        got.get("S+:planted-good") != "supported"
        or got.get("S+:planted-bad") != "harmful"
    ):
        return (
            f"on development P-13 ended {got.get('S+:planted-good')} and P-14 ended "
            f"{got.get('S+:planted-bad')}: no held-out look is run (section 4)"
        )
    return None


SIZED = {
    "H2": ("G-E", "G-R", "G-S0", "NI-FG", "NI-ST", "NI-MIND", "NI-CAL"),
    "H1": ("NI-PA", "NI-FG", "NI-ST", "NI-MIND", "NI-CAL"),
}


def spreads(record, *, reading) -> tuple[dict, dict]:
    """Part 2's inputs from a development record: ({id: {"kind", "margin"}}, {id: sd}), each sd the largest
    standard deviation (statistics.stdev) of the paired per-instance differences over the comparisons the condition
    gates (H2: each S+ and S+:all; H1: S0; G-LATE: PA_late against E, R and S0, over each S+ and S+:all)."""
    hyp = json.loads(THRESHOLDS.read_text())["hypotheses"]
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
    late = json.loads(THRESHOLDS.read_text())["durable_P-16"]["G-LATE"]
    for against in late["against"]:
        cands = [a for a in sleep_arms.H2_ARMS if a in record["arms"]]
        sds[f"G-LATE:{against}"] = max(
            statistics.stdev(_paired(ok, c, against, reading, "PA_late")) for c in cands
        )
        conds[f"G-LATE:{against}"] = {"kind": "gain", "margin": late["margin"]}
    return conds, sds


def size(record, stats, *, reading) -> dict:
    """Part 2's n: sleep_worlds.instances_required over every sized condition (floor 30, ceiling 200, even)."""
    conds, sds = spreads(record, reading=reading)
    out = sw.instances_required(conds, sds, stats=stats)
    out.pop("stats_module", None)
    out["sds"] = sds
    out["note"] = (
        f"run at n={out['n']}, gates as registered"
        if out["above_ceiling"]
        else f"n={out['n']}"
    )
    return out
