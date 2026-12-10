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
arm against E: the day's launches E made and the arm did not, by kind (and the reverse).

The words (verdict()) are those of docs/learning/PREREGISTRATION.md Part 0, sections 0.6 and 0.7, paired by
instance:
  void           V0 differs from S0; Z differs from E; P queued nothing (the share of instances on which it queued is
                 reported); or a pinned digest of the frozen harness changed (FROZEN: the stored development record's
                 digests and the sha256 of sleep_bench.py and scripts/bench_sleep.py at 788cc4dd): the verdict file
                 then says void with the reason, it does not fail
  not_exercised  the arm had opportunity (at least one admissible item and one place) on fewer than OPPORTUNITY_SHARE
                 of the instances, or queued no task at all; no further word
  harmful        the upper bound of PA minus E's, or of PA minus S0's, below -GAIN_MARGIN; or the file growth per
                 cycle against E with its lower bound above GROWTH_MARGIN
  supported      acceptance/mcs/rule.decide says supported AND the lower bounds against E and against S0 are both
                 above GAIN_MARGIN (else inconclusive)
  otherwise      inconclusive or unsupported as rule.decide gives them (a rule.decide "harmful" that is not the
                 registration's harm, an upper bound against E between -GAIN_MARGIN and 0, is "unsupported": the
                 useful gain is excluded)
The PA intervals are the more conservative of t and BCa (stats.conservative_bounds), at alpha ALPHA with Holm over the
four differences of V25 and V50 against E and S0 (stats.holm_lower_bounds, and the same step-down on the negated
differences for the upper bounds); not the Sleep registration's development level. Growth is reported against E and
against S0 (stats.ratio_bounds at 1 - ALPHA, two-sided); a growth difference against S0 (the arm's ratio to E minus
S0's) within WOBBLE is labelled as inside the run-to-run wobble. Statistics are acceptance/mcs/stats' (passed in by
the caller, as the frozen harness takes them).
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
GAIN_MARGIN = 0.02              # the smallest gain that counts (Part 0, 0.7: the Sleep registration's figure)
GROWTH_MARGIN = 1.25            # file growth against E: harm when its lower bound is above this
OPPORTUNITY_SHARE = 0.2         # an arm with opportunity on fewer than this share of instances: not_exercised
ALPHA = 0.05                    # Part 0, 0.7: alpha 0.05, Holm over the four differences of V25 and V50
WOBBLE = 0.001                  # Part 0, 0.7: default Sleep's run-to-run wobble of growth against E
WOBBLE_WORDS = "inside the run-to-run wobble"
ROOT = MODULE_FILE.parents[4]
# The frozen harness's pins: the stored development record's digests (docs/quality/evidence/sleep_dev_14.json.gz,
# made on main) and the sha256 of the two files that record holds no digest of, at 788cc4dd.
FROZEN = {
    "thresholds_sha256": "e07efd7e8f9e3606401a7b02653e2d58e4c1d8b273f11c58aff7caf7ab9a9367",
    "generator_sha256": "515aa14a887e578c0f1d4b91151a92cd8ccfec23bf1785268ad2935a2eedd760",
    "splits_sha256": "6e21dae2cce184a61b808f88e48d9c02f69650602cf053fd36f72907ee3923a5",
    "seeds_sha256": "9599cc1c3adfd4e7c934fba384ae8959d4c79e24ffad9718d9f899d2beea84c8",
    "preregistration_sha256": "ddd0d2c86a17d6ac3f0736fbe0847cef99e7b7e6168e2bdfd9661af68e05b730",
    "arms_sha256": "862d24d91e73d68eb10610d986b4fc00be4fd12048cb7606eb547f725fd7537a",
    "harness_sha256": "6a78362101aaee514d0e4fc5e207c3651522e730f8e6dd445dc8e1f07947f882",
    "bench_script_sha256": "87560a18b797182c09e0cc03df35683eda45d6dbccf5a31860678a347ea63a66",
}
FROZEN_FILES = {"harness_sha256": Path(sleep_bench.__file__).resolve(),
                "bench_script_sha256": ROOT / "scripts" / "bench_sleep.py"}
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


def _sha(path) -> str | None:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def digests() -> dict:
    """The frozen harness's digests (sleep_bench.digests), the sha256 of its two files that has none there
    (FROZEN_FILES) and this module's own."""
    return sleep_bench.digests() | {k: _sha(f) for k, f in FROZEN_FILES.items()} | {"reserve_sha256": _sha(MODULE_FILE)}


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
    # Z-TRUTH: reads of the harness world the arm's code does not declare; only P's planted agenda is declared
    row["z_truth"] = 0 if arm == "P" else hook.count.n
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


# ---- the verdict (Part 0, sections 0.6 and 0.7) ---------------------------------------------------------------------


def _control(estimate, direction, margin) -> dict:
    return {"estimate": float(estimate), "lower": float(estimate), "upper": float(estimate), "margin": float(margin),
            "direction": direction, "kind": "control"}


def p_share(complete) -> float | None:
    """The share of instances on which P queued at least one planted task (reported; P voids only at nothing)."""
    rows = [i["arms"]["P"]["reserve"]["planted_queued"] for i in complete if "P" in i["arms"]]
    return sum(1 for n in rows if n > 0) / len(rows) if rows else None


def controls(complete) -> dict:
    """X-V0 (V0 equals S0: differing leaves, 0 allowed), X-Z (Z equals E: the same), X-P (the planted tasks P queued
    over every instance: at least one)."""
    out = {}
    if all("V0-S0" in i["leaves"] for i in complete):
        out["X-V0"] = _control(sum(i["leaves"]["V0-S0"] for i in complete), "lower", 0.0)
    if all("Z-E" in i["leaves"] for i in complete):
        out["X-Z"] = _control(sum(i["leaves"]["Z-E"] for i in complete), "lower", 0.0)
    if complete and all("P" in i["arms"] for i in complete):
        out["X-P"] = _control(sum(i["arms"]["P"]["reserve"]["planted_queued"] for i in complete), "higher", 1.0)
    return out


def gain_bounds(differences, stats) -> dict:
    """{family: {"estimate", "lower", "upper", "alpha_lower", "alpha_upper", "n"}} for paired PA differences
    {family: [d]}: Holm at ALPHA over the families given (stats.holm_lower_bounds, conservative bounds; the upper
    bounds by the same step-down on the negated differences). A family with fewer than two instances: no bound."""
    usable = {k: list(d) for k, d in differences.items() if len(d) >= 2}
    low = stats.holm_lower_bounds(usable, GAIN_MARGIN, ALPHA) if usable else {}
    high = stats.holm_lower_bounds({k: [-x for x in d] for k, d in usable.items()}, GAIN_MARGIN, ALPHA) \
        if usable else {}
    out = {}
    for k, d in differences.items():
        est = statistics.fmean(d) if d else None
        if k in usable:
            out[k] = {"estimate": est, "lower": low[k]["lower"], "upper": -high[k]["lower"],
                      "alpha_lower": low[k]["alpha"], "alpha_upper": high[k]["alpha"], "n": len(d)}
        else:
            out[k] = {"estimate": est, "lower": None, "upper": None, "alpha_lower": None, "alpha_upper": None,
                      "n": len(d)}
    return out


def growth(complete, cand, comp, stats) -> dict:
    """The ratio of sums of `cand`'s file growth per cycle to `comp`'s, with its two-sided interval at 1 - ALPHA
    (stats.ratio_bounds); bounds None when unbounded."""
    pairs = {f"{i['world']}/{i['seed']}": (i["arms"][cand]["file_bytes_growth_per_cycle"],
                                           i["arms"][comp]["file_bytes_growth_per_cycle"]) for i in complete}
    r = stats.ratio_bounds(pairs, level=1 - ALPHA, side="two")
    return {"estimate": r["estimate"], "lower": r["lower"] if r["bounded"] else None,
            "upper": r["upper"] if r["bounded"] else None}


def wobble(difference) -> str | None:
    """WOBBLE_WORDS when a growth difference against S0 is within WOBBLE, else None."""
    return WOBBLE_WORDS if difference is not None and abs(difference) <= WOBBLE else None


def exercised(complete, arm) -> dict:
    """{"share": instances with opportunity / instances, "queued": tasks Sleep queued over every instance}."""
    res = [i["arms"][arm]["reserve"] for i in complete]
    return {"share": sum(1 for x in res if x["opportunity_cycles"] > 0) / len(res) if res else 0.0,
            "queued": sum(x["sleep_queued"] for x in res)}


def _gain(bounds, unchanged=None) -> dict:
    out = {"estimate": bounds["estimate"], "lower": bounds["lower"], "upper": bounds["upper"], "margin": GAIN_MARGIN,
           "direction": "higher", "kind": "gain"}
    return out | ({"unchanged": unchanged} if unchanged is not None else {})


def judge(ctrl, conds, use, rule) -> dict:
    """One candidate's word under Part 0, 0.7, from its controls, its conditions {"G-E", "G-S0", "B-GROW"} (gains with
    Holm bounds, growth against E) and `use` (exercised()): see the module docstring. rule.decide is the rule; the
    registration's own conditions are applied after it and say so in "registration"."""
    failed = sleep_bench._failed_controls(ctrl, rule)
    missing = [c for c in ("X-V0", "X-Z", "X-P") if c not in ctrl]
    if failed or missing:
        return {"verdict": "void", "decided_by": failed or missing, "registration": "a control failed or is missing"}
    if use["share"] < OPPORTUNITY_SHARE or use["queued"] == 0:
        why = (f"opportunity on {use['share']:.0%} of instances (fewer than {OPPORTUNITY_SHARE:.0%})"
               if use["share"] < OPPORTUNITY_SHARE else "it queued no task at all")
        return {"verdict": "not_exercised", "decided_by": ["opportunity" if use["share"] < OPPORTUNITY_SHARE
                                                           else "queued"], "registration": why} | use
    v = rule.decide(ctrl, lambda: conds, EXPECTED, COMPARATORS)
    out = v.as_dict() | {"rule_verdict": v.verdict, "conditions": {k: rule.encode(c) for k, c in conds.items()}} | use
    ge, gs, gr = conds["G-E"], conds["G-S0"], conds["B-GROW"]

    def below(c):
        return c["upper"] is not None and c["upper"] < -GAIN_MARGIN
    harm = [k for k, c in (("G-E", ge), ("G-S0", gs)) if below(c)]
    if gr["lower"] is not None and gr["lower"] > GROWTH_MARGIN:
        harm.append("B-GROW")
    if harm:
        return out | {"verdict": "harmful", "decided_by": harm,
                      "registration": "an upper bound below -0.02, or growth against E with its lower bound above "
                                      "1.25"}
    if v.verdict == "harmful":
        return out | {"verdict": "unsupported", "registration": "the rule's harm is not the registration's (no upper "
                                                                "bound below -0.02): the useful gain is excluded"}
    if v.verdict == "supported" and not all(c["lower"] is not None and c["lower"] > GAIN_MARGIN for c in (ge, gs)):
        return out | {"verdict": "inconclusive", "registration": "supported needs the lower bound above 0.02 against "
                                                                 "both E and S0"}
    return out | {"registration": "as the rule gives it"}


def _pa_rows(complete, arm, reading):
    return [sleep_bench._metric(i["arms"][arm], reading, "PA") for i in complete]


def arm_table(complete, arm, reading, stats, holm=None) -> dict:
    """What the lead reports per arm: opportunity, tasks queued by Sleep, displaced work, PA with its interval against
    E and S0 (Holm-adjusted for the candidates, `holm`; 1 - ALPHA two-sided for the others), growth against E and
    against S0 (with the wobble label), used_later."""
    rows = [i["arms"][arm] for i in complete]
    pa = _pa_rows(complete, arm, reading)
    out = {"instances": len(rows), "PA": statistics.fmean(pa) if pa else None,
           "tasks_day": dict(sum((Counter(r.get("tasks_day") or {}) for r in rows), Counter())),
           "tasks_night": sum(r.get("tasks_night") or 0 for r in rows)}
    if arm == "R":
        return out | {"caveat": ROTATION_CAVEAT}
    used = [(r.get("reserve") or {}).get("used") or {} for r in rows]
    out["used_later"] = {"written": sum(u.get("written", 0) for u in used),
                         "used_later": sum(u.get("used_later", 0) for u in used)}
    if arm == "E":
        return out
    for comp in ("E", "S0"):
        if arm == comp:
            continue
        key = f"{arm}-{comp}"
        if holm is not None and key in holm:
            out[f"PA_minus_{comp}"] = holm[key]
        else:
            d = sleep_bench._paired(complete, arm, comp, reading, "PA")
            low, high = sleep_bench._bounds(stats, d, 1 - ALPHA)
            out[f"PA_minus_{comp}"] = {"estimate": statistics.fmean(d) if d else None, "lower": low, "upper": high}
    out["growth_vs_E"] = growth(complete, arm, "E", stats)
    out["displaced"] = {"total": sum(r["displaced"]["total"] for r in rows),
                        "by_kind": dict(sum((Counter(r["displaced"]["by_kind"]) for r in rows), Counter()))}
    if arm == "S0":
        return out
    out["growth_vs_S0"] = growth(complete, arm, "S0", stats)
    s0 = growth(complete, "S0", "E", stats)["estimate"]
    diff = None if out["growth_vs_E"]["estimate"] is None or s0 is None else out["growth_vs_E"]["estimate"] - s0
    out["growth_minus_S0"] = {"difference": diff, "label": wobble(diff)}
    res = [r["reserve"] for r in rows]
    use = exercised(complete, arm)
    out["opportunity"] = {"instances": sum(1 for x in res if x["opportunity_cycles"] > 0), "share": use["share"],
                          "cycles": sum(x["opportunity_cycles"] for x in res)}
    out["sleep_queued"] = use["queued"]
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


def check_digests(record) -> None:
    """Refuse (ValueError) a record whose digests are not the files' now (sleep_bench.check_digests, and every digest
    of digests()) or not the frozen pins (FROZEN)."""
    sleep_bench.check_digests(record)
    got, now = record.get("digests") or {}, digests()
    for key in sorted(set(now)):
        if got.get(key) != now[key]:
            raise ValueError(f"the record's {key} is not the file's now: no verdict from it")
    for key, value in FROZEN.items():
        if got.get(key) != value:
            raise ValueError(f"the record's {key} is not the frozen harness's pinned one")


def verdict(record, rule, stats, *, reading=None) -> dict:
    """The development words of every candidate under Part 0 (see the module docstring), the controls and the table
    per arm. A digest change of the frozen harness is the word void for every candidate, with the reason."""
    sw._module(rule, "neuroscifi.acceptance.mcs.rule")
    sw._module(stats, "neuroscifi.acceptance.mcs.stats")
    if record.get("schema") != SCHEMA or record.get("split") != SPLIT:
        raise ValueError("not a development record of this harness")
    arms = [a for a in ARMS if a in record["arms"]]
    out = {"label": LABEL, "split": SPLIT, "alpha": ALPHA, "holm_over": [], "n": len(record["instances"]),
           "rotation_caveat": ROTATION_CAVEAT, "candidates": {}, "table": {}}
    try:
        check_digests(record)
    except ValueError as exc:
        reason = f"a pinned digest changed: {exc}"
        out["candidates"] = {a: {"verdict": "void", "decided_by": ["digests"], "registration": reason}
                             for a in CANDIDATES if a in arms}
        return out | {"void": reason}
    reading, source = sleep_bench.reading_of(record, reading)
    failures = [{"world": i["world"], "seed": i["seed"], "arm": a, "failed": r["failed"]}
                for i in record["instances"] for a, r in i["arms"].items() if "failed" in r]
    dropped, complete = sleep_bench._drops(record["instances"], arms)
    ctrl = controls(complete)
    cands = [a for a in CANDIDATES if a in arms]
    families = {f"{a}-{c}": sleep_bench._paired(complete, a, c, reading, "PA") for a in cands for c in ("E", "S0")}
    holm = gain_bounds(families, stats) if complete else {}
    out |= {"reading": reading, "reading_from": source, "failures": failures, "complete": len(complete),
            "dropped": len(dropped), "holm_over": sorted(families), "controls": {k: rule.encode(v)
                                                                               for k, v in ctrl.items()},
            "controls_failed": sleep_bench._failed_controls(ctrl, rule),
            "controls_missing": [c for c in ("X-V0", "X-Z", "X-P") if c not in ctrl],
            "P_queued_share": p_share(complete)}
    out["table"] = {a: arm_table(complete, a, reading, stats, holm) for a in arms} if complete else {}
    for arm in cands:
        if not complete:
            out["candidates"][arm] = {"verdict": "void", "decided_by": ["no complete instance"]}
            continue
        same = [i["arms"][arm]["identity"] == i["arms"]["E"]["identity"] for i in complete]
        conds = {"G-E": _gain(holm[f"{arm}-E"], sum(same) / len(same)), "G-S0": _gain(holm[f"{arm}-S0"]),
                 "B-GROW": growth(complete, arm, "E", stats) | {"margin": GROWTH_MARGIN, "direction": "lower",
                                                                "kind": "budget"}}
        word = judge(ctrl, conds, exercised(complete, arm), rule)
        word["growth_minus_S0"] = out["table"][arm]["growth_minus_S0"]
        out["candidates"][arm] = word
        out["table"][arm]["word"] = word["verdict"]
    return out
