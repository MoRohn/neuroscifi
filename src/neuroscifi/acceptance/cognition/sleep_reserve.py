"""The allowance reserve for the sleep window, measured (RECURSIVE R1-C; spec sections 10, 15.14 and 16.7).

The candidate is the PRODUCT setting `sleep_reserve` (webcortex/config.py, autonomy.sleep_reserve): a share of the
same daily task allowance kept back from the day's paths for Sleep's research. This module runs it in the sleep
programme's vehicle, beside the arms that vehicle already has, on the development worlds and seeds exactly as the
frozen harness builds them: the worlds (sleep_worlds.harness_world), the instances (sleep_bench.instances), the
vehicle arm runner, its hooks, its host stubs and its scoring (sleep_bench._Sleep, _sleep_environment,
_measured_tables, _vehicle_row, run_vehicle_arm, run_reference_arm) are imported, never copied, and no frozen file
is edited, so their digests (sleep_bench.digests, check_digests) stay the pinned ones. The words this produces are
development words under RECURSIVE-1 (docs/learning/PREREGISTRATION.md Part 0, written by the lead), never a verdict
of the Sleep registration; nothing here opens or runs a held-out set: run() refuses every split but development.

The arms (ARMS):
  E    the existing system: the timer's pass, then the idle investigation (sleep_bench's E, unchanged)
  S0   E with sleep on at every default (sleep_bench's S0, unchanged)
  R    the blind rotation (sleep_bench's R, unchanged). CAVEAT (AUDIT_SLEEP section 8): R is a generator-side
       reference, not a product policy: it has no admission, cooldown, refusal or allowance count and sees link pages
       at each subject's birth, so a difference to R is not a like-for-like policy comparison
  V25, V50   S0 with the product setting sleep_reserve at 0.25 and 0.5 (the candidates)
  V0   S0 with sleep_reserve set to 0 by the owner's path: a control, it must equal S0 with 0 differing leaves
  Z    the zero-opportunity control: V50 with Sleep's agenda emptied (a harness patch of what autonomy.admission
       offers on path "sleep": nothing is admissible to Sleep, so nothing may be kept); it must equal E leaf for leaf
  P    the positive control through the sleep path, DECLARED as planted: V50 with a planted agenda at each window
       start (subjects held by the individual, the ones whose newest held version is not the truth first, as
       sleep_arms.planted orders them through the counting wrapper; offered to autonomy.candidates, so the one
       admission rule still decides); the reserve must let Sleep queue them
Every reserve arm sets only the product setting; the cap is never changed by the harness (spec 16.7).

Per instance and arm the row is the frozen harness's (_vehicle_row, by_table) plus `reserve`: the opportunity at each
window start (the subjects Sleep's admission admits then and the places left of the allowance; a cycle has
opportunity when both are above 0), the tasks by kind for the day (DAY_KINDS) and the night (Sleep's), the planted
subjects and how many of them Sleep queued (P), and `used_later`: knowledge rows a Sleep-queued task wrote
(consolidation's `provisional`) that a later task of the same run read (a refresh or re-check of the row, or a
consolidation that strengthened, kept, superseded or contested it). Per instance, the displaced daytime work of each
arm against E: the day's launches E made and the arm did not, by kind (and the reverse). The verdict (verdict())
reads, per candidate: void when a control fails (V0 = S0, Z = E, P queued on every instance); `not_exercised` when
fewer than OPPORTUNITY_SHARE of the instances had an opportunity; otherwise acceptance/mcs/rule.decide over the gains
on PA (the registered gain measure, at the frozen harness's scoring instant and reading) against E (the harm
comparator, with the share of instances identical to E) and against S0, both with the minimum useful size 0.02, and
the file growth per cycle against E within the same 1.25 margin (sleep_bench._growth_ratio). Statistics are
acceptance/mcs/stats' (passed in by the caller, as the frozen harness takes them).
"""

from __future__ import annotations

from collections import Counter
from contextlib import ExitStack, contextmanager
import hashlib
import json
from pathlib import Path
import statistics
import time
from unittest import mock

from . import cycles as vehicle, sleep_arms, sleep_bench, sleep_worlds as sw

SCHEMA = "neuroscifi/learning/sleep_reserve/v1"
SPLIT = "development"
MODULE_FILE = Path(__file__).resolve()
SHARES = {"V0": 0.0, "V25": 0.25, "V50": 0.5, "Z": 0.5, "P": 0.5}
CANDIDATES = ("V25", "V50")
CONTROLS = ("V0", "Z", "P")
ARMS = ("E", "S0", "R", "V0", "V25", "V50", "Z", "P")
DAY_KINDS = ("refresh", "recheck", "curiosity", "idle")
NIGHT_KIND = "sleep"
GAIN_MARGIN = 0.02              # the frozen registration's minimum useful size on PA (the brief, spec 15.14)
GROWTH_MARGIN = 1.25            # the same file-growth margin as B-GROW
OPPORTUNITY_SHARE = 0.2         # an arm with opportunity on fewer than this share of instances: not_exercised
EXPECTED = {"G-E": {"kind": "gain", "against": "E"}, "G-S0": {"kind": "gain", "against": "S0"}, "B-GROW": "budget"}
COMPARATORS = {"E": {"role": "harm"}, "S0": {"role": "gating"}}
ROTATION_CAVEAT = ("R is a generator-side reference, not a product policy (no admission, cooldown, refusal or "
                   "allowance count; it sees link pages at each birth): a difference to R is not a like-for-like "
                   "policy comparison (AUDIT_SLEEP section 8)")
LABEL = ("development words under RECURSIVE-1, in synthetic worlds driven through the real modules; never a verdict "
         "of the Sleep registration")
WITHHELD_REASON = "the zero-opportunity control withholds it (a harness patch)"
# The leaves compared for "equal leaf for leaf": everything of a row that is not a resource (wall seconds, file
# bytes, table rows) or the sleep step's own record.
LEAF_KEYS = ("figures", "EPR", "BRIER", "BRIER_constant", "CATCH", "held_link_share", "counters", "tasks",
             "autonomous_tasks", "tasks_per_cycle", "allowance", "z_allow", "pages", "identity", "launches", "history",
             "versions_by_cycle", "links_by_cycle")


def digests() -> dict:
    """The frozen harness's digests (sleep_bench.digests) and this module's own."""
    return sleep_bench.digests() | {
        "reserve_sha256": hashlib.sha256(MODULE_FILE.read_bytes()).hexdigest()}


# ---- what a run left: knowledge a Sleep task wrote and a later task read ---------------------------------------------


def used_later(db) -> dict:
    """{"written": knowledge rows Sleep-queued tasks wrote, "used_later": those a later task of the run read}."""
    sleep_tasks = {tid for (tid,) in db.execute("SELECT task_id FROM sleep_agenda WHERE task_id IS NOT NULL")}
    written, used = {}, set()
    rows = db.execute("SELECT id, origin, result FROM web_tasks ORDER BY created_at, rowid").fetchall()
    for n, (tid, origin, result) in enumerate(rows):
        try:
            found = (json.loads(result or "null") or {}).get("consolidation") or {}
        except (ValueError, AttributeError):
            found = {}
        read = set(found.get("strengthened") or []) | set(found.get("unchanged") or [])
        read |= {s.get("old") for s in found.get("superseded") or [] if isinstance(s, dict)}
        read |= {c.get("knowledge_id") for c in found.get("contested") or [] if isinstance(c, dict)}
        head, _, rest = str(origin or "").partition(":")
        if head == "refresh" and rest.isdigit():
            read.add(int(rest))
        used |= {kid for kid in read if kid in written and written[kid] < n}
        if tid in sleep_tasks:
            for kid in found.get("provisional") or []:
                written.setdefault(kid, n)
    return {"written": len(written), "used_later": len(used)}


@contextmanager
def _after_run():
    """The vehicle's summary, wrapped: used_later() read from the individual just before it. Yields the dict."""
    held = {}
    summary = vehicle.Run.summary

    def summed(self):
        held["used"] = used_later(self.db)
        return summary(self)

    with mock.patch.object(vehicle.Run, "summary", summed):
        yield held


# ---- the reserve arms ------------------------------------------------------------------------------------------------


class _Reserve(sleep_bench._Sleep):
    """S0's start and sleep hooks (the seam is not called), with the product setting sleep_reserve set at the start,
    the opportunity read at each window start and, for P, the planted agenda of that window."""

    def __init__(self, share, mode=None):
        super().__init__(None)
        self.share, self.mode = share, mode
        self.windows, self.planted_now = [], []

    def start(self, run):
        from ...webcortex import state

        super().start(run)
        state.set_config(run.db, {"sleep_reserve": self.share}, vehicle.T0 - 30 * vehicle.DAY, by=sleep_bench.BY)

    def _plant(self, run) -> list:
        """The planted agenda: held subjects, those whose newest held version is not the truth first (sleep_arms'
        order, read through the counting wrapper: declared), then the rest by name; one knowledge row each, none
        inside its cooldown."""
        from ...webcortex import autonomy

        view = sw.learner_view(run.world, run.cycle)
        live = [s["name"] for s in view["subjects"]]
        newest = {name: run._newest_version(name) for name in live}
        with sleep_bench._guarded(run, self.count) as truth:
            order, _ = sleep_arms.planted(truth, live, newest, run.cycle, 2 * len(live) + 2, good=True)
        held = run.held()
        recent = autonomy._recent(run.db, run.now, float(autonomy.policy(run.db)["cooldown"]))
        items = []
        for name in list(order) + sorted(n for n in live if n not in order):
            rows = held.get(name)
            if not rows:
                continue
            kid = run.newest(rows)[0]
            key, statement = run.db.execute("SELECT key, statement FROM web_knowledge WHERE id=?", (kid,)).fetchone()
            if key in recent or any(i["key"] == key for i in items):
                continue
            items.append({"kind": "planted", "key": key, "statement": statement, "mode": "fact_verification",
                          "info_gain": 1.0, "signals": {}, "extra": {"knowledge_id": kid}, "name": name})
        return items

    def __call__(self, run):
        from ...webcortex import autonomy, scheduler

        if self.mode == "planted":
            self.planted_now = self._plant(run)
        try:
            admitted = autonomy.admission(run.db, run.now, path="sleep", limit=autonomy.MAX_CANDIDATES)
            cap = int(run.allowance[-1] or 0)
            used = scheduler.autonomous_usage(run.db, run.now)["tasks"]
            window = {"cycle": run.cycle, "admissible": 0 if admitted["gate"] else len(admitted["chosen"]),
                      "places": max(0, cap - used), "day_tasks": used}
            before = len(run.launches)
            rec = super().__call__(run)
        finally:
            planted, self.planted_now = self.planted_now, []
        queued = [name for c, kind, name in run.launches[before:] if kind == NIGHT_KIND]
        names = {i["name"] for i in planted}
        window |= {"opportunity": window["admissible"] > 0 and window["places"] > 0, "queued": len(queued),
                   "planted": sorted(names), "planted_queued": sum(1 for name in queued if name in names)}
        self.windows.append(window)
        return rec


def _admission_patch(hook):
    """Z: Sleep's admission offers nothing; P: the planted agenda first (through the one admission rule)."""
    from ...webcortex import autonomy

    real = autonomy.admission

    def admission(db, now, **kw):
        out = real(db, now, **kw)
        if kw.get("path") != "sleep" or out["gate"]:
            return out
        if hook.mode == "empty":
            return out | {"chosen": [], "refused": list(out["refused"])
                          + [c | {"reason": WITHHELD_REASON} for c in out["chosen"]]}
        if hook.mode == "planted" and hook.planted_now:
            offered = [{k: v for k, v in i.items() if k != "name"} for i in hook.planted_now]
            keys = {i["key"] for i in offered}
            ranked = autonomy.candidates(db, now, limit=10 ** 6, offered=offered)
            first = [c for c in ranked["chosen"] if c["key"] in keys]
            return out | {"chosen": (first + [c for c in out["chosen"] if c["key"] not in keys])[:kw.get("limit", 5)]}
        return out

    return mock.patch.object(autonomy, "admission", admission)


def run_reserve_arm(arm, spec, seed, world, stats) -> dict:
    """One reserve arm (V0, V25, V50, Z, P) on one instance: the frozen harness's row of S0's vehicle run with the
    product setting at the arm's share, plus `reserve` (see the module docstring)."""
    if arm not in SHARES:
        raise ValueError(f"{arm!r} is not a reserve arm")
    hook = _Reserve(SHARES[arm], mode={"Z": "empty", "P": "planted"}.get(arm))
    harness = {"links": True, "start": hook.start, "sleep": hook}
    with ExitStack() as stack:
        stack.enter_context(sleep_bench._sleep_environment(hook))
        measured = stack.enter_context(sleep_bench._measured_tables())
        after = stack.enter_context(_after_run())
        if hook.mode is not None:
            stack.enter_context(_admission_patch(hook))
        out = vehicle.run_world(spec, seed, frozenset(sleep_bench.E_MECHANISMS), generate=sw.harness_world,
                                harness=harness)
    row = sleep_bench._vehicle_row(world, out, stats)
    row["by_table"] = sleep_bench._growth(measured["start"], measured["end"])
    row["sleep"]["reads"] = hook.count.n
    row["z_truth"] = 0              # P reads the world through the counting wrapper and is declared as planted
    windows = hook.windows
    row["reserve"] = {"share": SHARES[arm], "windows": windows,
                      "opportunity_cycles": sum(1 for w in windows if w["opportunity"]),
                      "sleep_queued": sum(w["queued"] for w in windows),
                      "planted_queued": sum(w["planted_queued"] for w in windows),
                      "used": after["used"]}
    return _with_kinds(row)


def _with_kinds(row) -> dict:
    tasks = row.get("tasks") or {}
    row["tasks_day"] = {k: int(tasks.get(k, 0)) for k in DAY_KINDS}
    row["tasks_night"] = int(tasks.get(NIGHT_KIND, 0))
    return row


def _vehicle(arm, spec, seed, world, stats) -> dict:
    with _after_run() as after:
        row = sleep_bench.run_vehicle_arm(arm, spec, seed, world, stats)
    row["reserve"] = {"used": after["used"]}
    return _with_kinds(row)


# ---- leaves and displaced work ---------------------------------------------------------------------------------------


def _flat(value, path, out):
    if isinstance(value, dict):
        for k in sorted(value, key=str):
            _flat(value[k], f"{path}.{k}", out)
    elif isinstance(value, (list, tuple)):
        out[f"{path}#"] = len(value)
        for n, v in enumerate(value):
            _flat(v, f"{path}[{n}]", out)
    else:
        out[path] = json.dumps(value, sort_keys=True, default=str)
    return out


def differing_leaves(a, b) -> int:
    """How many leaves of LEAF_KEYS differ between two rows (a leaf one row lacks counts as differing)."""
    fa = _flat({k: a.get(k) for k in LEAF_KEYS}, "", {})
    fb = _flat({k: b.get(k) for k in LEAF_KEYS}, "", {})
    return sum(1 for k in set(fa) | set(fb) if fa.get(k) != fb.get(k))


def displaced(e_row, row) -> dict:
    """The day's launches (DAY_KINDS) E made and `row` did not, by kind, and those `row` made and E did not."""
    def day(r):
        return Counter((c, kind, name) for c, kind, name in r["launches"] if kind in DAY_KINDS and c >= 1)
    e, v = day(e_row), day(row)
    gone, added = e - v, v - e
    return {"by_kind": {k: sum(n for (_, kind, _), n in gone.items() if kind == k) for k in DAY_KINDS},
            "total": sum(gone.values()),
            "added_by_kind": {k: sum(n for (_, kind, _), n in added.items() if kind == k) for k in DAY_KINDS}}


# ---- one instance, the run ---------------------------------------------------------------------------------------------


def run_instance(world_spec, seed, arms, stats, *, cycles=None) -> dict:
    """Every arm of `arms` on one development instance; a failing arm is recorded as {"failed": words}. Then each
    arm's displaced daytime work against E and the controls' differing leaves."""
    if sleep_bench._held_out_instance(world_spec, seed) is not None:
        raise sleep_bench.HeldOutRefused("this harness runs development instances only")
    spec = dict(world_spec) | ({"cycles": int(cycles)} if cycles is not None else {})
    world = sw.harness_world(spec, seed)
    inst = {"world": spec["name"], "seed": seed, "cycles": spec["cycles"], "world_sha256": sw.digest(world),
            "arms": {}}
    for arm in arms:
        try:
            if arm == "R":
                inst["arms"][arm] = sleep_bench.run_reference_arm(arm, spec, seed, world, stats)
            elif arm in ("E", "S0"):
                inst["arms"][arm] = _vehicle(arm, spec, seed, world, stats)
            else:
                inst["arms"][arm] = run_reserve_arm(arm, spec, seed, world, stats)
        except Exception as exc:  # noqa: BLE001 - a failing arm is a recorded failure of that arm on that instance
            inst["arms"][arm] = {"failed": f"{type(exc).__name__}: {exc}"}
    rows = inst["arms"]
    ok = {a: r for a, r in rows.items() if "failed" not in r}
    if "E" in ok:
        for arm, row in ok.items():
            if arm not in ("E", "R"):
                row["displaced"] = displaced(ok["E"], row)
    inst["leaves"] = {}
    if "V0" in ok and "S0" in ok:
        inst["leaves"]["V0-S0"] = differing_leaves(ok["V0"], ok["S0"])
    if "Z" in ok and "E" in ok:
        inst["leaves"]["Z-E"] = differing_leaves(ok["Z"], ok["E"])
    return inst


def instances(split: str, n: int):
    """The frozen harness's instances (sleep_bench.instances), development only."""
    if split != SPLIT:
        raise sleep_bench.HeldOutRefused(f"this harness runs the development split only, not {split!r}")
    return sleep_bench.instances(split, n)


def run(split: str, n: int, cycles: int, arms, stats, *, progress=None) -> dict:
    """The record: {"schema", "label", "split", "n", "cycles", "arms", "digests", "rotation_caveat",
    "instances", "wall_seconds"}. Refuses every split but development before any world is generated."""
    chosen = instances(split, n)
    unknown = sorted(set(arms) - set(ARMS))
    if unknown:
        raise ValueError(f"unknown arms: {', '.join(unknown)}")
    started = time.perf_counter()
    insts = []
    for k, (spec, seed) in enumerate(chosen):
        insts.append(run_instance(spec, seed, arms, stats, cycles=cycles))
        if progress is not None:
            progress(k + 1, len(chosen), spec["name"], seed)
    return {"schema": SCHEMA, "label": LABEL, "split": split, "n": len(insts), "cycles": int(cycles),
            "arms": list(arms), "digests": digests(), "rotation_caveat": ROTATION_CAVEAT, "instances": insts,
            "wall_seconds": time.perf_counter() - started}


# ---- the verdict ---------------------------------------------------------------------------------------------------


def _control(estimate, direction, margin) -> dict:
    return {"estimate": float(estimate), "lower": float(estimate), "upper": float(estimate), "margin": float(margin),
            "direction": direction, "kind": "control"}


def controls(complete) -> dict:
    """X-V0 (V0 equals S0: differing leaves, 0 allowed), X-Z (Z equals E: the same), X-P (the share of instances
    on which Sleep queued at least one planted task under P: all of them)."""
    out = {}
    if all("V0-S0" in i["leaves"] for i in complete):
        out["X-V0"] = _control(sum(i["leaves"]["V0-S0"] for i in complete), "lower", 0.0)
    if all("Z-E" in i["leaves"] for i in complete):
        out["X-Z"] = _control(sum(i["leaves"]["Z-E"] for i in complete), "lower", 0.0)
    if complete and all("P" in i["arms"] for i in complete):
        share = sum(1 for i in complete if i["arms"]["P"]["reserve"]["planted_queued"] > 0) / len(complete)
        out["X-P"] = _control(share, "higher", 1.0)
    return out


def _pa(complete, a, b, reading, stats, level) -> dict:
    d = sleep_bench._paired(complete, a, b, reading, "PA")
    low, high = sleep_bench._bounds(stats, d, level)
    return {"mean": statistics.fmean(d) if d else None, "lower": low, "upper": high}


def arm_table(complete, arm, reading, stats) -> dict:
    """What the lead reports per arm: opportunity, tasks queued by Sleep, displaced work, PA (with its paired
    interval against E and S0), growth against E, used_later."""
    level = sleep_bench.GAIN_LEVEL[SPLIT]
    rows = [i["arms"][arm] for i in complete]
    out = {"instances": len(rows),
           "PA": statistics.fmean(sleep_bench._metric(r, reading, "PA") for r in rows) if rows else None,
           "tasks_day": dict(sum((Counter(r.get("tasks_day") or {}) for r in rows), Counter())),
           "tasks_night": sum(r.get("tasks_night") or 0 for r in rows)}
    if arm == "R":
        return out | {"caveat": ROTATION_CAVEAT}
    used = [(r.get("reserve") or {}).get("used") or {} for r in rows]
    out["used_later"] = {"written": sum(u.get("written", 0) for u in used),
                         "used_later": sum(u.get("used_later", 0) for u in used)}
    if arm != "E":
        out["PA_minus_E"] = _pa(complete, arm, "E", reading, stats, level)
        out["growth_vs_E"] = sleep_bench._growth_ratio(complete, arm, stats)
        out["displaced"] = {"total": sum(r["displaced"]["total"] for r in rows),
                            "by_kind": dict(sum((Counter(r["displaced"]["by_kind"]) for r in rows), Counter()))}
    if arm not in ("E", "S0"):
        out["PA_minus_S0"] = _pa(complete, arm, "S0", reading, stats, level)
        res = [r["reserve"] for r in rows]
        out["opportunity"] = {"instances": sum(1 for x in res if x["opportunity_cycles"] > 0),
                              "share": sum(1 for x in res if x["opportunity_cycles"] > 0) / len(res) if res else 0.0,
                              "cycles": sum(x["opportunity_cycles"] for x in res)}
        out["sleep_queued"] = sum(x["sleep_queued"] for x in res)
        out["planted_queued"] = sum(x["planted_queued"] for x in res)
        out["growth_by_table_per_cycle"] = _per_cycle_tables(complete, arm)
    return out


def _per_cycle_tables(complete, arm) -> dict:
    """The arm's growth by table, per cycle, mean over the instances (tables that changed)."""
    sums = {}
    for i in complete:
        for name, d in i["arms"][arm]["by_table"]["tables"].items():
            slot = sums.setdefault(name, {"rows": 0.0, "bytes": 0.0})
            for k in ("rows", "bytes"):
                slot[k] += (d[k] or 0) / i["cycles"] / len(complete)
    return {k: {m: round(v, 3) for m, v in d.items()} for k, d in sorted(sums.items())}


def candidate_conditions(complete, arm, reading, stats) -> dict:
    level = sleep_bench.GAIN_LEVEL[SPLIT]
    same = [i["arms"][arm]["identity"] == i["arms"]["E"]["identity"] for i in complete]
    return {
        "G-E": sleep_bench._cond("gain", "higher", GAIN_MARGIN, sleep_bench._paired(complete, arm, "E", reading, "PA"),
                                 stats, level, unchanged=sum(same) / len(same)),
        "G-S0": sleep_bench._cond("gain", "higher", GAIN_MARGIN,
                                  sleep_bench._paired(complete, arm, "S0", reading, "PA"), stats, level),
        "B-GROW": sleep_bench._growth_ratio(complete, arm, stats) | {"margin": GROWTH_MARGIN, "direction": "lower",
                                                                     "kind": "budget"},
    }


def check_digests(record) -> None:
    """The frozen harness's check (sleep_bench.check_digests) and this module's own digest."""
    sleep_bench.check_digests(record)
    if (record.get("digests") or {}).get("reserve_sha256") != digests()["reserve_sha256"]:
        raise ValueError("the record's reserve_sha256 is not the module's now: no verdict from it")


def verdict(record, rule, stats, *, reading=None) -> dict:
    """The development words of every candidate (see the module docstring), with the table per arm."""
    sw._module(rule, "neuroscifi.acceptance.mcs.rule")
    sw._module(stats, "neuroscifi.acceptance.mcs.stats")
    if record.get("schema") != SCHEMA or record.get("split") != SPLIT:
        raise ValueError("not a development record of this harness")
    check_digests(record)
    reading, source = sleep_bench.reading_of(record, reading)
    arms = [a for a in ARMS if a in record["arms"]]
    failures = [{"world": i["world"], "seed": i["seed"], "arm": a, "failed": r["failed"]}
                for i in record["instances"] for a, r in i["arms"].items() if "failed" in r]
    dropped, complete = sleep_bench._drops(record["instances"], arms)
    ctrl = controls(complete)
    failed = sleep_bench._failed_controls(ctrl, rule)
    missing = [c for c in ("X-V0", "X-Z", "X-P") if c not in ctrl]
    out = {"label": LABEL, "split": SPLIT, "reading": reading, "reading_from": source, "failures": failures,
           "n": len(record["instances"]), "complete": len(complete), "dropped": len(dropped),
           "controls": {k: rule.encode(v) for k, v in ctrl.items()}, "controls_failed": failed,
           "controls_missing": missing, "rotation_caveat": ROTATION_CAVEAT,
           "table": {a: arm_table(complete, a, reading, stats) for a in arms} if complete else {},
           "candidates": {}}
    for arm in CANDIDATES:
        if arm not in arms:
            continue
        if not complete or failed or missing:
            out["candidates"][arm] = {"verdict": "void", "decided_by": failed or missing or ["no complete instance"]}
            continue
        share = out["table"][arm]["opportunity"]["share"]
        if share < OPPORTUNITY_SHARE:
            out["candidates"][arm] = {"verdict": "not_exercised", "decided_by": ["opportunity"],
                                      "opportunity_share": share}
            continue
        conds = candidate_conditions(complete, arm, reading, stats)
        v = rule.decide(ctrl, lambda conds=conds: conds, EXPECTED, COMPARATORS)
        out["candidates"][arm] = v.as_dict() | {"opportunity_share": share,
                                                "conditions": {k: rule.encode(c) for k, c in conds.items()}}
    for arm, word in out["candidates"].items():
        out["table"].setdefault(arm, {})["word"] = word["verdict"]
    return out
