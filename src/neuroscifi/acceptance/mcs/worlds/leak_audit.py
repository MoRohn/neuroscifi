"""The leak audit of the MCS worlds (EVALUATION_PLAN 4.6, PREREGISTRATION 8 and 10): can anything a system under test
sees, other than the readings' bits, tell it a hidden quantity?

It runs on every public split (tests/acceptance/test_mcs_worlds.py) and, inside a look, on the drawn set. Three
tables of units, each pairing visible features with hidden labels:

  scope     one row per scored scope with at least one reading. Features, all from the surface and the readings:
            the root name's length, first letter and a hash of it; the channel (kind); the position in the surface's
            scope list (ordering); the cycle of the first reading (birth as seen); the log reading rate over the
            cycles since then; the mean time of day of its readings (timestamps); the share of action 1; a hash of
            its event ids and of its sample ids; the share of its readings by the instance's first actor.
            Labels: noise (the scope's reading error above the pooled median) and noise_within (above the median of
            its own instance: what one individual's surface could betray); regime (changing or stable); change
            hazard (among changing scopes, the drawn hazard that plants the change points, above the median of the
            hazards on the same clock: per cycle, or per reading in B-readhazard).
  reading   one row per scored reading. Features: hashes of its event id and sample id, its time of day, its action.
            Labels: the reading was an error (it disagrees with the true value); the true value.
  instance  one row per instance. Features: a hash of the epoch's name, its start time of day, the number of actors,
            of scopes and of readings in the first cycle. Labels: the mechanism bit; the noise centre above median.

Which units carry a label: the noise labels leave out B-correct (its error is fixed at 0.10 by design); the regime
label uses only the families whose regimes are drawn from the regime mix (MIX_FAMILIES), since B-correct and
B-homogeneous are stable and the three regime families changing by design, and pooling them would make anything
that differs between families (B-sparse's rates, by definition) look like a leak. The change label is the drawn
hazard, not the count of change points nor a per-reading equivalent of a per-cycle hazard: either would follow the
visible reading rate by construction (more readings, more changes seen per reading) and the audit would refuse the
set. In B-readhazard the per-reading hazard is drawn independently of the rate, so it is a fair label there. Exempt by design (EVALUATION_PLAN 4.6): in B-informative the rate rises after an
error, so its scopes' rate feature is not used; in B-action the error depends on the action, so its readings' action
feature is not used. The channel is associated with the noise inside an instance when the camera-partner offset is
present (EVALUATION_PLAN 4.2); the offset's sign is drawn, so over instances it carries nothing.

The battery, every predictor fitted on the even-numbered instances of the list and evaluated on the odd ones
(instances stay whole: nothing of one instance is shared between fit and test):
  stump      for each feature alone: the threshold and direction with the best balanced accuracy on the fit half
             (the single-feature association)
  centroid   nearest centroid on standardised features
  logistic   L2-penalised logistic regression (Newton, class-balanced) on standardised features
Skill is the test balanced accuracy minus 0.5: the majority class scores exactly 0.5, so skill is "beats the majority
class by".

Tolerances, fixed here in the commit that adds the generator, before any mechanism exists (PREREGISTRATION 8), and why:

  tolerance = FLOOR + Z * max(0.25 * sqrt(1/n1 + 1/n0), cluster standard error)

  0.25 * sqrt(1/n1 + 1/n0), n1 and n0 the test units of each class, is the largest standard deviation of a balanced
  accuracy whose predictions are independent of the label, were the units independent. They are not: scopes and
  readings of one instance share its noise centre, actors and start, so the second term is the cluster-robust
  (delta-method) standard error of the test balanced accuracy with instances as clusters. Z = 4.0 puts one test's
  false alarm near 3e-5 one-sided under normality, so the audit's hundred-odd tests fail a clean generator rarely
  (the cluster standard error from a few dozen instances is itself uncertain by some 15 %, which Z = 4 covers);
  FLOOR = 0.02 (two points of balanced accuracy) is a floor for very large audits. Z becomes Z_RAISED = 5 only by
  the rule of PREREGISTRATION 8 (Correction 31): 2 or more of 100 clean sets alarm and no label and predictor alarms
  twice; a look's audit takes Z from its thresholds entry (alarms tallies the count by label and predictor). A skill past its tolerance is a
  leak whatever the size; a test whose tolerance exceeds MAX_TOLERANCE = 0.25 has too few units (or instances) to
  vouch for anything and is otherwise "not testable"; an audit with no testable scope label refuses (AuditTooSmall),
  so a small set cannot pass by being small. The leaks tests/acceptance/test_mcs_worlds.py plants (a name, an
  ordering, an action share that follows a label) give skills far past these tolerances.
"""
from __future__ import annotations

import hashlib
import math

import numpy as np

from .draws import DAY, World

FLOOR = 0.02
Z = 4.0
Z_RAISED = 5.0      # PREREGISTRATION 8, Correction 31: Z after 2 or more false alarms in 100 that do not repeat
ZS = (Z, Z_RAISED)  # the only values; a look takes its entry's from the thresholds file
MAX_TOLERANCE = 0.25
RIDGE = 1.0
NEWTON_STEPS = 25
STUMP_CUTS = 32

SCOPE_FEATURES = ("name_length", "name_first", "name_hash", "channel", "position", "first_cycle", "log_rate",
                  "time_of_day", "action_share", "id_hash", "sample_hash", "actor_share")
READING_FEATURES = ("id_hash", "sample_hash", "time_of_day", "action")
INSTANCE_FEATURES = ("epoch_hash", "start_of_day", "actors", "scopes", "first_cycle_readings")
SCOPE_LABELS = ("noise", "noise_within", "regime", "change_hazard")
READING_LABELS = ("reading_error", "true_value")
INSTANCE_LABELS = ("mechanism", "noise_centre")
EXEMPT = {("scope", "B-informative"): ("log_rate",), ("reading", "B-action"): ("action",)}
MIX_FAMILIES = ("B-mixed", "B-sparse", "B-burst", "B-asymmetric", "B-autocorrelated", "B-informative", "B-action",
                "B-readhazard")
FIXED_NOISE = ("B-correct",)


class LeakFound(AssertionError):
    """A surface feature predicts a hidden label beyond the tolerance."""


class AuditTooSmall(ValueError):
    """Too few units for any scope label to be tested."""


def _hash(text: str) -> float:
    return hashlib.sha256(text.encode("utf-8")).digest()[0] / 255


def _hex(token: str) -> float:
    return int(token[-2:], 16) / 255


def _tables(worlds) -> dict:
    scope_rows, reading_rows, instance_rows = [], [], []
    for n, world in enumerate(worlds):
        if not isinstance(world, World):
            raise TypeError("the audit takes World instances")
        family, start = world.family, world.surface["start"]
        position = {s["root"]: i for i, s in enumerate(world.surface["scopes"])}
        first_actor = world.surface["actors"][0]
        by_root: dict[str, list] = {}
        for r, t in zip(world.readings, world.truth["per_reading"]):
            by_root.setdefault(r["root"], []).append((r, t))
        mine = []
        for s in world.truth["scopes"]:
            rows = by_root.get(s["root"])
            if not s["scored"] or not rows:
                continue
            first = rows[0][0]["cycle"]
            name = s["root"]
            f = {"name_length": len(name), "name_first": (ord(name[0]) - 97) / 25, "name_hash": _hash(name),
                 "channel": 1.0 if s["channel"] == "word" else 0.0,
                 "position": position[name] / max(1, len(position) - 1), "first_cycle": first,
                 "log_rate": math.log(len(rows) / (world.horizon - first + 1)),
                 "time_of_day": float(np.mean([((r["at"] - start) % DAY) / DAY for r, _ in rows])),
                 "action_share": float(np.mean([r["action"] for r, _ in rows])),
                 "id_hash": float(np.mean([_hex(r["id"]) for r, _ in rows])),
                 "sample_hash": float(np.mean([_hex(r["sample_id"]) for r, _ in rows])),
                 "actor_share": float(np.mean([r["actor"] == first_actor for r, _ in rows]))}
            mine.append({"group": n, "family": family, "features": f, "error": s["error"],
                         "changing": s["regime"] != "stable", "hazard": s["hazard"], "clock": s["clock"]})
            for r, t in rows:
                reading_rows.append({"group": n, "family": family,
                                     "features": {"id_hash": _hex(r["id"]), "sample_hash": _hex(r["sample_id"]),
                                                  "time_of_day": ((r["at"] - start) % DAY) / DAY,
                                                  "action": float(r["action"])},
                                     "labels": {"reading_error": (r["bit"] ^ r["action"]) != t["value"],
                                                "true_value": t["value"] == 1}})
        if mine:
            within = float(np.median([row["error"] for row in mine]))
            for row in mine:
                row["within"] = row["error"] > within
        scope_rows += mine
        instance_rows.append({"group": n, "family": family,
                              "features": {"epoch_hash": _hash(world.surface["epoch"]),
                                           "start_of_day": (start % DAY) / DAY,
                                           "actors": len(world.surface["actors"]),
                                           "scopes": len(world.surface["scopes"]),
                                           "first_cycle_readings": sum(r["cycle"] == 1 for r in world.readings)},
                              "centre": world.truth["instance"]["centre"],
                              "mechanism": world.truth["instance"]["mechanism"]})
    noisy = [row["error"] for row in scope_rows if row["family"] not in FIXED_NOISE]
    median = float(np.median(noisy)) if noisy else 0.0
    hmed = {}
    for clock in ("cycle", "reading"):
        hazards = [row["hazard"] for row in scope_rows if row["changing"] and row["clock"] == clock]
        hmed[clock] = float(np.median(hazards)) if hazards else 0.0
    for row in scope_rows:
        fixed = row["family"] in FIXED_NOISE
        row["labels"] = {"noise": None if fixed else row["error"] > median,
                         "noise_within": None if fixed else row["within"],
                         "regime": row["changing"] if row["family"] in MIX_FAMILIES else None,
                         "change_hazard": (row["hazard"] > hmed[row["clock"]]) if row["changing"] else None}
    noisy = [row["centre"] for row in instance_rows if row["family"] not in FIXED_NOISE]
    cmed = float(np.median(noisy)) if noisy else 0.0
    for row in instance_rows:
        row["labels"] = {"mechanism": bool(row["mechanism"]),
                         "noise_centre": None if row["family"] in FIXED_NOISE else row["centre"] > cmed}
    return {"scope": scope_rows, "reading": reading_rows, "instance": instance_rows}


def _balanced(pred: np.ndarray, y: np.ndarray) -> float:
    return 0.5 * (float(pred[y].mean()) + float((~pred[~y]).mean()))


def independent_bound(n1: int, n0: int) -> float:
    """The largest sd of a balanced accuracy with predictions independent of the label, units independent."""
    return 0.25 * math.sqrt(1 / n1 + 1 / n0) if n1 and n0 else math.inf


def cluster_se(pred: np.ndarray, y: np.ndarray, groups: np.ndarray) -> float:
    """The cluster-robust (delta-method) standard error of the balanced accuracy, instances as clusters."""
    _, g = np.unique(groups, return_inverse=True)
    count = g.max() + 1
    if count < 2:
        return math.inf
    a = np.bincount(g, weights=(pred & y).astype(float), minlength=count)
    m1 = np.bincount(g, weights=y.astype(float), minlength=count)
    b = np.bincount(g, weights=(~pred & ~y).astype(float), minlength=count)
    m0 = np.bincount(g, weights=(~y).astype(float), minlength=count)
    u = (a - a.sum() / m1.sum() * m1) / m1.sum()
    v = (b - b.sum() / m0.sum() * m0) / m0.sum()
    return 0.5 * math.sqrt(count / (count - 1) * float(((u + v) ** 2).sum()))


def _z(z) -> float:
    if isinstance(z, bool) or z not in ZS:
        raise ValueError(f"Z is {Z:g} or, by the rule of Correction 31, {Z_RAISED:g}; not {z!r}")
    return float(z)


def tolerance(n1: int, n0: int, se: float = 0.0, z: float = Z) -> float:
    """The largest skill allowed (module docstring); z is Z or Z_RAISED."""
    return FLOOR + _z(z) * max(independent_bound(n1, n0), se)


def _stump(x: np.ndarray, y: np.ndarray, xt: np.ndarray) -> np.ndarray:
    best, rule = -1.0, (0.0, 1)
    for cut in np.unique(np.quantile(x, np.linspace(0, 1, STUMP_CUTS + 1)[1:-1])):
        for sign in (1, -1):
            score = _balanced(sign * (x - cut) > 0, y)
            if score > best:
                best, rule = score, (cut, sign)
    return rule[1] * (xt - rule[0]) > 0


def _standardise(x: np.ndarray, xt: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mean, sd = x.mean(axis=0), x.std(axis=0)
    sd[sd == 0] = 1.0
    return (x - mean) / sd, (xt - mean) / sd


def _centroid(x: np.ndarray, y: np.ndarray, xt: np.ndarray) -> np.ndarray:
    x, xt = _standardise(x, xt)
    c1, c0 = x[y].mean(axis=0), x[~y].mean(axis=0)
    return ((xt - c1) ** 2).sum(axis=1) < ((xt - c0) ** 2).sum(axis=1)


def _logistic(x: np.ndarray, y: np.ndarray, xt: np.ndarray) -> np.ndarray:
    x, xt = _standardise(x, xt)
    a, at = np.hstack([np.ones((len(x), 1)), x]), np.hstack([np.ones((len(xt), 1)), xt])
    weight = np.where(y, 0.5 / y.mean(), 0.5 / (1 - y.mean()))
    beta = np.zeros(a.shape[1])
    penalty = RIDGE * np.eye(a.shape[1])
    penalty[0, 0] = 0.0
    for _ in range(NEWTON_STEPS):
        p = 1 / (1 + np.exp(-np.clip(a @ beta, -30, 30)))
        grad = a.T @ (weight * (p - y)) + penalty @ beta
        hess = (a * (weight * p * (1 - p))[:, None]).T @ a + penalty
        beta -= np.linalg.solve(hess, grad)
    return at @ beta > 0


def _judge(base: dict, predictor: str, pred: np.ndarray, yt: np.ndarray, gt: np.ndarray, z: float) -> dict:
    n1, n0 = int(yt.sum()), int((~yt).sum())
    skill = _balanced(pred, yt) - 0.5
    tol = tolerance(n1, n0, cluster_se(pred, yt, gt), z)
    status = "leak" if skill > tol else ("within" if tol <= MAX_TOLERANCE else "not testable")
    return base | {"predictor": predictor, "skill": skill, "tolerance": tol, "n_test": [n1, n0], "status": status}


def _audit_table(level: str, rows: list[dict], features: tuple, labels: tuple, z: float) -> list[dict]:
    out = []
    for label in labels:
        use = [row for row in rows if row["labels"].get(label) is not None]
        fit = [row for row in use if row["group"] % 2 == 0]
        test = [row for row in use if row["group"] % 2 == 1]
        y = np.array([bool(row["labels"][label]) for row in fit], dtype=bool)
        yt = np.array([bool(row["labels"][label]) for row in test], dtype=bool)
        gt = np.array([row["group"] for row in test])
        base = {"level": level, "label": label}
        n1, n0 = int(yt.sum()), int((~yt).sum())
        if tolerance(n1, n0, z=z) > MAX_TOLERANCE or y.all() or not y.any():
            out.append(base | {"predictor": "all", "skill": None, "tolerance": tolerance(n1, n0, z=z), "n_test": [n1, n0],
                               "status": "not testable"})
            continue

        def column(group, name):
            values = np.array([row["features"][name] for row in group], dtype=float)
            exempt = np.array([name in EXEMPT.get((level, row["family"]), ()) for row in group], dtype=bool)
            return values, exempt

        matrix, matrix_t = [], []
        for name in features:
            x, ex = column(fit, name)
            xt, ext = column(test, name)
            if (~ex).sum() and (~ext).sum() and np.ptp(x[~ex]) > 0 and y[~ex].any() and not y[~ex].all():
                pred = _stump(x[~ex], y[~ex], xt[~ext])
                out.append(_judge(base, f"stump:{name}", pred, yt[~ext], gt[~ext], z))
            fill = float(x[~ex].mean()) if (~ex).sum() else 0.0
            matrix.append(np.where(ex, fill, x))
            matrix_t.append(np.where(ext, fill, xt))
        x, xt = np.array(matrix).T, np.array(matrix_t).T
        for name, fn in (("centroid", _centroid), ("logistic", _logistic)):
            out.append(_judge(base, name, fn(x, y, xt), yt, gt, z))
    return out


def audit(worlds, z: float = Z) -> dict:
    """The battery on a set of worlds: {"passed", "leaks", "not_testable", "rows"} (rows: every test with its skill,
    tolerance and status). passed is False when any test is past its tolerance. z: Z, or Z_RAISED by the rule of
    Correction 31 (a look takes it from its thresholds entry)."""
    z = _z(z)
    tables = _tables(list(worlds))
    rows = (_audit_table("scope", tables["scope"], SCOPE_FEATURES, SCOPE_LABELS, z)
            + _audit_table("reading", tables["reading"], READING_FEATURES, READING_LABELS, z)
            + _audit_table("instance", tables["instance"], INSTANCE_FEATURES, INSTANCE_LABELS, z))
    leaks = [row for row in rows if row["status"] == "leak"]
    untested = sorted({(row["level"], row["label"]) for row in rows if row["status"] == "not testable"})
    return {"passed": not leaks, "leaks": leaks, "not_testable": untested, "rows": rows}


def voids(result: dict) -> bool:
    """Whether an audit's result would void a look: a leak, or no scope label that could be tested."""
    return bool(result["leaks"]) or not any(r["level"] == "scope" and r["status"] == "within" for r in result["rows"])


def alarms(results: dict) -> dict:
    """The false-alarm count of PREREGISTRATION 8 (Corrections 25, 31 and 41) over clean public sets: `results` is
    {set label: audit(...) of that set}. The sets that would void a look are counted in two kinds kept apart:
    "alarms", the sets with a leak alarm ("sets": their labels), and "untestable", the sets with no leak alarm that no
    scope label could test ("untestable_sets"). Also "by": {"<label>/<predictor>": the labels of the sets on which
    that hidden label and predictor alarmed}, and "repeated": whether one label and predictor alarmed on 2 or more
    sets (a leak of the generator, not a false alarm)."""
    sets = sorted(name for name, result in results.items() if result["leaks"])
    untestable = sorted(name for name, result in results.items() if voids(result) and not result["leaks"])
    by: dict = {}
    for name, result in sorted(results.items()):
        for row in result["leaks"]:
            key = f"{row['label']}/{row['predictor']}"
            if name not in by.setdefault(key, []):
                by[key].append(name)
    return {"alarms": len(sets), "sets": sets, "untestable": len(untestable), "untestable_sets": untestable, "by": by,
            "repeated": any(len(v) >= 2 for v in by.values())}


def check(worlds, z: float = Z) -> dict:
    """audit(worlds, z), raising LeakFound on any leak and AuditTooSmall when no scope label could be tested."""
    result = audit(worlds, z)
    if result["leaks"]:
        worst = max(result["leaks"], key=lambda row: row["skill"] - row["tolerance"])
        raise LeakFound(f"{len(result['leaks'])} leak(s); worst: {worst['predictor']} predicts {worst['level']} "
                        f"label {worst['label']} with skill {worst['skill']:.3f} > tolerance {worst['tolerance']:.3f}")
    if not any(row["level"] == "scope" and row["status"] == "within" for row in result["rows"]):
        raise AuditTooSmall("no scope label could be tested: draw more instances")
    return result


__all__ = ["AuditTooSmall", "EXEMPT", "FIXED_NOISE", "FLOOR", "INSTANCE_FEATURES", "INSTANCE_LABELS", "LeakFound",
           "MAX_TOLERANCE", "MIX_FAMILIES", "READING_FEATURES", "READING_LABELS", "SCOPE_FEATURES", "SCOPE_LABELS",
           "Z", "ZS", "Z_RAISED", "alarms", "audit", "check", "voids", "cluster_se", "independent_bound", "tolerance"]
