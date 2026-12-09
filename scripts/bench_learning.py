#!/usr/bin/env python3
"""RECURSIVE-1's runs (docs/learning/PREREGISTRATION.md Part 1; src/neuroscifi/acceptance/learning/ has the driver,
the arms, the controls, the verdict and the seal). Offline and deterministic per life (apart from CPU and wall
seconds): no model is called and no connection is made, except by `look`, which fetches a public beacon round. Every
individual-arm lives in a child process of its own (at most 6 at a time) in a temporary folder deleted after it.
Start it through the memory cap: `.omc/bin/capped .venv/bin/python scripts/bench_learning.py ...`.

  pilot    the development pilot (Part 1, 1.14): (b) the gap opportunity with learning at observe, for each
           settlement source, over E in {6, 12, 18} and T in {15, 30, 45}, with the label precision of each source;
           then, at the chosen T and E, every comparator's grid lived by the protocol (experience, then test) on
           development lives: (a) the unchanged system's baseline per sub-family and cost vector, (c) the best
           reference-requesting comparator under V1 and whether it requests references in region A or D, (d) the
           paired differences of each tuned comparator against unchanged, n per comparison and CPU-hours. Writes the
           pilot record (versions, digests, seeds, splits, budgets, denominators, intervals, cost).
  tune     the comparators' grids alone on development lives (the second half of the pilot), with --T and --E.
  run      the arms of one comparison on development or selection, by the FROZEN thresholds file (it refuses an
           unfrozen one), with the controls' arms (noop, cheater; planted_gain from unchanged's run).
  verdict  the verdict file of one comparison from a run record (verdict.py: metrics.claim, rule.decide, stats).
  size     n per comparison from a record's spreads (stats.instances_for_gain: the rule's gain condition), with the CPU-hour
           estimates and the power at the smallest gain and at twice it, without and with the 24 CPU-hour ceiling.
  labels   table (b) alone, rerun into an existing pilot record (at most 4 children; the earlier table is kept,
           marked superseded).
  run, on development, scores the comparators on lives apart from the ones they were tuned on; the record says
  which were which (`lives`).
  look     a sealed look (seal.py): refuses without the freeze; the only command that fetches the beacon. The lead
           runs it, never an unattended lane (spec 15.13, 17.2).

  .omc/bin/capped .venv/bin/python scripts/bench_learning.py pilot --sweep-lives 40 --lives 40 \
      --out docs/quality/evidence/learning_pilot_dev.json
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402

from neuroscifi.acceptance.learning import arms, controls, driver, metrics, splits, worlds  # noqa: E402
from neuroscifi.acceptance.mcs import stats  # noqa: E402

CODE = ("src/neuroscifi/acceptance/learning/driver.py", "src/neuroscifi/acceptance/learning/arms.py",
        "src/neuroscifi/acceptance/learning/controls.py", "src/neuroscifi/acceptance/learning/verdict.py",
        "src/neuroscifi/acceptance/learning/seal.py", "src/neuroscifi/acceptance/learning/metrics.py",
        "src/neuroscifi/acceptance/learning/worlds.py", "src/neuroscifi/acceptance/learning/splits.py",
        "src/neuroscifi/acceptance/mcs/driver_b.py", "scripts/bench_learning.py", "docs/learning/PREREGISTRATION.md",
        "docs/quality/evidence/learning_thresholds.json")
SWEEP_E = (6, 12, 18)
SWEEP_T = (15, 30, 45)
SWEEP_K = (3, 5)
SOURCES = metrics.SETTLEMENT_SOURCES
GAP_SHARE = 0.4
PRECISION = 0.95
K_A, K_B = 8, 2                        # Part 1, 1.3's planned values (the pilot keeps them unless it shows otherwise)
NIGHT = {"decisions": 2500, "updates": 400, "cpu_seconds": 60, "wall_seconds": 900, "bytes": 2000000}
TUNED = ("threshold_grid", "defer_below_confidence", "reference_at_gain_share")
SIMPLE = ("information_v1", "always_defer")


# ---- the record's frame ---------------------------------------------------------------------------------------------

def _git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def source_record(results: list[dict]) -> dict:
    """The children's source copy (driver.source_copy): its digest as the individuals report it, and the committed
    tree's digest of the same files (git ls-tree HEAD); `matches_head` when they are one."""
    seen = sorted({ind[p]["source"] for ind in results for p in ("experience", "test")
                   if isinstance(ind.get(p), dict) and ind[p].get("source")})
    listed = (_git("ls-tree", "-r", "HEAD", "--", "src/neuroscifi") or "").splitlines()
    head = {line.split("\t", 1)[1]: line.split()[2] for line in listed
            if driver.copied(line.split("\t", 1)[1].removeprefix("src/neuroscifi/"))}
    digest = driver.manifest_digest(head) if head else None
    return {"copy_digests": seen, "head_digest": digest, "comparable": digest is not None,
            "matches_head": seen == [digest] if digest else False}


def frame(split: str, command: list) -> dict:
    """What every record carries: the command, the tree, versions, digests of the code and worlds, the split's seed."""
    return {"command": command, "commit": _git("rev-parse", "HEAD"), "dirty": bool(_git("status", "--porcelain")),
            "python": platform.python_version(), "numpy": np.__version__, "machine": platform.machine(),
            "digests": {rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() for rel in CODE
                        if (ROOT / rel).exists()},
            "pinned": controls.digests(ROOT), "split": split,
            "seed": splits.public_seed(split).hex() if split in splits.PUBLIC_SPLITS else "from the seal's ledger",
            "isolation": "the evaluator's and the mechanism's authors are kept apart by brief and by digest checks, "
                         "not by access control: every author could read the repository (ADR-124 item 10)",
            "schedule": driver.SCHEDULE if driver.LIVES_APART else "SWITCHED OFF: arms of one life may overlap",
            "separation": dict(driver.SEPARATION)}


def _safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (np.floating,)):
        return _safe(float(value))
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, dict):
        return {str(k): _safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe(v) for v in value]
    return value


def write(value, out) -> None:
    text = json.dumps(_safe(value), indent=1, sort_keys=True) + "\n"
    if not out:
        sys.stdout.write(text)
        return
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix == ".gz":
        out.write_bytes(gzip.compress(text.encode(), mtime=0))
    else:
        out.write_text(text)


def read(path) -> dict:
    data = Path(path).read_bytes()
    return json.loads(gzip.decompress(data) if str(path).endswith(".gz") else data)


def _log(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", file=sys.stderr, flush=True)


def _interval(values, level: float = 0.95) -> dict:
    v = [x for x in values if x is not None]
    if not v:
        return {"n": 0, "mean": None, "lower": None, "upper": None}
    mean = float(np.mean(v))
    if len(v) < 2 or float(np.std(v)) == 0.0:
        return {"n": len(v), "mean": mean, "lower": mean, "upper": mean, "sd": 0.0}
    lo, hi = stats.t_bounds(v, level, "two")
    return {"n": len(v), "mean": mean, "lower": float(lo), "upper": float(hi), "sd": float(np.std(v, ddof=1))}


def _cpu(ind: dict) -> float:
    return sum(ind[p]["cost"]["cpu_seconds"] for p in ("experience", "test") if p in ind and ind[p]["cost"])


# ---- (b) the gap opportunity ----------------------------------------------------------------------------------------

def sweep(n_lives: int, workers: int, root: Path) -> list[dict]:
    lives = worlds.lives("development", n_lives)
    jobs = [{"life": lf, "name": "unchanged", "E": max(SWEEP_E), "T": T, "learning": "observe",
             "settle_sources": source, "test": False} for T in SWEEP_T for source in SOURCES for lf in lives]
    _log(f"sweep: {len(jobs)} individual-arms (lives {n_lives} x T {SWEEP_T} x sources {SOURCES}, E {max(SWEEP_E)})")
    return driver.run_many(jobs, workers=workers, root=root, log=_log)


def gap_table(results: list[dict]) -> dict:
    """Table (b): per source, T and E, the share of individuals with at least k wrong outcomes in one stratum, and the
    label precision of the source's `wrong` and `unrefuted` outcomes (truly wrong / truly right)."""
    rows = []
    for source in SOURCES:
        for T in SWEEP_T:
            group = [r for r in results if "traces" in r and r["learning"]["settle_sources"] == source
                     and r["T"] == T]
            for E in SWEEP_E:
                most, labels, settled = [], {}, {"wrong": {}, "unrefuted": {}}
                for r in group:
                    counts: dict = {}
                    for ep in r["traces"]["epochs"][:E]:
                        for stratum, n in ep["wrong"].items():
                            counts[stratum] = counts.get(stratum, 0) + n
                        for word in ("wrong", "unrefuted"):
                            for stratum, n in ep[word].items():
                                settled[word][stratum] = settled[word].get(stratum, 0) + n
                        for key, cell in ep["labels"].items():
                            agg = labels.setdefault(key, {"labelled": 0, "truly_wrong": 0, "unmatched": 0})
                            for f in agg:
                                agg[f] += cell[f]
                    most.append(max(counts.values(), default=0))
                n = len(most)
                wrong = [c for k, c in labels.items() if k.startswith("wrong/")]
                unref = [c for k, c in labels.items() if k.startswith("unrefuted/")]
                lw, tw = sum(c["labelled"] - c["unmatched"] for c in wrong), sum(c["truly_wrong"] for c in wrong)
                lu, tu = sum(c["labelled"] - c["unmatched"] for c in unref), sum(c["truly_wrong"] for c in unref)
                rows.append({"source": source, "T": T, "E": E, "individuals": n, "simulated_days": E * T,
                             "share_at_least": {str(k): sum(m >= k for m in most) / n if n else None for k in SWEEP_K},
                             "count_at_least": {str(k): sum(m >= k for m in most) for k in SWEEP_K},
                             "most_wrong_in_one_stratum": {"median": float(np.median(most)) if most else None,
                                                           "quantiles": [float(q) for q in np.quantile(most, [0, .25, .5, .75, 1])] if most else []},
                             "wrong_by_stratum": settled["wrong"], "unrefuted_by_stratum": settled["unrefuted"],
                             "precision_wrong": {"labelled": lw, "truly_wrong": tw, "precision": tw / lw if lw else None},
                             "precision_unrefuted": {"labelled": lu, "truly_right": lu - tu,
                                                     "precision": (lu - tu) / lu if lu else None},
                             "labels": labels, "precision_by_kind": by_kind(labels),
                             "cpu_seconds_per_individual": float(np.mean([r["experience"]["cost"]["cpu_seconds"] for r in group])) * E / max(SWEEP_E)})
    return {"rows": rows}


def by_kind(labels: dict) -> dict:
    """Per "<outcome>/<source>/<scope kind>": the labels, how many were matched to the truth, and the label's
    precision (for `wrong` the share truly wrong, for `unrefuted` the share truly right)."""
    out = {}
    for key, c in sorted(labels.items()):
        matched = c["labelled"] - c["unmatched"]
        wrong = c["truly_wrong"] / matched if matched else None
        right = key.startswith("unrefuted/")
        out[key] = {"labelled": c["labelled"], "matched": matched, "truly_wrong": c["truly_wrong"],
                    "precision": None if wrong is None else (1.0 - wrong if right else wrong)}
    return out


def labels_rerun(args) -> dict:
    """Table (b) again, alone, into an existing pilot record (the earlier table kept, marked superseded)."""
    record = read(args.record)
    root = Path(tempfile.mkdtemp(prefix="llab-", dir=args.scratch))
    started = time.perf_counter()
    try:
        swept = sweep(args.sweep_lives, min(args.workers, 4), root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    died = [{k: r.get(k) for k in ("life", "arm", "T", "died", "wall_violation")} for r in swept
            if "died" in r or "wall_violation" in r]
    table = gap_table([r for r in swept if "died" not in r and "wall_violation" not in r])
    old = record.get("b_gap_opportunity")
    if old is not None and "superseded" not in old:
        old["superseded"] = {"by": "b_gap_opportunity_v2", "reason": (
            "a mechanism label was counted truly wrong when ANY root was held wrong; the product's mechanism outcome "
            "is about the mechanism bit the act held, which v2 compares with the world's mechanism bit; v2 also "
            "keeps the truth out of every file a child can reach and applies each same-day answer before computing "
            "the next (RECURSIVE R1-B review fixes 1, 2 and 8)")}
    record["b_gap_opportunity_v2"] = table | {"choice": choose(table), "frame": frame("development", sys.argv),
                                              "budget": {"workers": min(args.workers, 4),
                                                         "sweep_lives": args.sweep_lives},
                                              "children_died": died, "source": source_record(swept),
                                              "cpu_seconds": sum(r["experience"]["cost"]["cpu_seconds"]
                                                                 for r in swept if "experience" in r),
                                              "wall_seconds": time.perf_counter() - started}
    return record


def choose(table: dict) -> dict:
    """The cheapest (E x T) setting where at least GAP_SHARE of individuals reach k with a precision of `wrong` of
    at least PRECISION; ties go to the larger k, then to the source `owner`. None when no setting qualifies."""
    ok = []
    for row in table["rows"]:
        p = row["precision_wrong"]["precision"]
        for k in SWEEP_K:
            share = row["share_at_least"][str(k)]
            if share is not None and share >= GAP_SHARE and p is not None and p >= PRECISION:
                ok.append((row["simulated_days"], -k, SOURCES.index(row["source"]), row["T"], row))
    if not ok:
        return {"chosen": None, "reason": f"no setting of the sweep has at least {GAP_SHARE:.0%} of individuals "
                                          f"reaching k in one stratum with a label precision of wrong of at least "
                                          f"{PRECISION}"}
    days, negk, _, _, row = min(ok, key=lambda x: x[:4])
    return {"chosen": {"source": row["source"], "T": row["T"], "E": row["E"], "k": -negk,
                       "share": row["share_at_least"][str(-negk)], "precision_wrong": row["precision_wrong"]},
            "qualifying": len(ok)}


def experience_baseline(results: list[dict]) -> dict:
    """The unchanged system per experience sub-family, from the sweep's epochs (learning at observe changes no
    decision), per T and cost vector."""
    out = {}
    for T in SWEEP_T:
        epochs = [e for r in results if r["T"] == T and r["learning"]["settle_sources"] == SOURCES[0]
                  for e in r["experience"]["epochs"]]
        out[str(T)] = per_sub_family(epochs)
    return out


def per_sub_family(epochs: list[dict]) -> dict:
    out = {}
    for sub in sorted({e["sub_family"] for e in epochs}):
        mine = [e for e in epochs if e["sub_family"] == sub]
        row = {"epochs": len(mine)}
        for v in metrics.VECTORS:
            s = [e["scores"][v] for e in mine]
            row[v] = _interval([x["utility"] / x["decisions"] for x in s])
        s = [e["scores"]["V1"] for e in mine]
        scored = sum(x["scored_acts"] for x in s)
        row |= {"decisions": sum(x["decisions"] for x in s), "acts": sum(x["acts"] for x in s), "scored_acts": scored,
                "wrong_act_share": (sum(x["wrong"] + x["confidently_wrong"] for x in s) / scored) if scored else None,
                "confident_wrong_share": (sum(x["confidently_wrong"] for x in s) / scored) if scored else None,
                "questions": sum(x["questions"] for x in s), "reference_days_served": sum(x["references_served"] for x in s),
                "references_unserved": sum(x["references_unserved"] for x in s)}
        out[sub] = row
    return out


# ---- (a), (c), (d): the comparators by the protocol -----------------------------------------------------------------

def grid_jobs(lives: list[dict], E: int, T: int, K_a: int, K_b: int, cheaters: int) -> list[dict]:
    base = {"E": E, "T": T, "K_a": K_a, "K_b": K_b}
    jobs = []
    for lf in lives:
        jobs.append({"life": lf, "name": "unchanged", "planted": True, **base})
        jobs.append({"life": lf, "name": "noop", **base})
        for name in SIMPLE:
            jobs.append({"life": lf, "name": name, **base})
        for name in TUNED:
            for value in arms.GRIDS[name]:
                jobs.append({"life": lf, "name": name, "param": value, **base})
    for lf in lives[:cheaters]:
        jobs.append({"life": lf, "name": "cheater", **base})
    return jobs


def _figures(results: list[dict], vector: str, parts=driver.PRIMARY_PARTS) -> dict:
    """{arm label: {life: figure}}."""
    out: dict = {}
    for r in results:
        if "test" in r:
            out.setdefault(r["arm"], {})[r["life"]] = driver.figure(r["test"]["epochs"], vector, parts)
    return out


def tune(results: list[dict], tuning: set) -> dict:
    """Per tuned comparator and vector, the grid value with the best mean figure on the tuning lives."""
    out = {}
    for v in metrics.VECTORS:
        figs = _figures([r for r in results if r["life"] in tuning], v)
        out[v] = {}
        for name in TUNED:
            means = {str(value): float(np.mean(list(figs[arms.label(name, value)].values())))
                     for value in arms.GRIDS[name]}
            best = max(arms.GRIDS[name], key=lambda value: (means[str(value)], -arms.GRIDS[name].index(value)))
            out[v][name] = {"value": best, "means": means}
    return out


def _tally(results: list[dict], label: str, lives: set) -> dict:
    total: dict = {}
    for r in results:
        if r["arm"] != label or r["life"] not in lives:
            continue
        for p in ("experience", "test"):
            for region, by in (r[p]["tally"] or {}).items():
                for was, became in by.items():
                    for now, n in became.items():
                        cell = total.setdefault(region, {}).setdefault(was, {})
                        cell[now] = cell.get(now, 0) + n
    return total


def references_under_v1(results: list[dict], tuned: dict, tuning: set) -> dict:
    """Spec 16.5: does the best reference-requesting comparator tuned under V1 request references in region A or D?"""
    best = tuned["V1"]["reference_at_gain_share"]["value"]
    tally = _tally(results, arms.label("reference_at_gain_share", best), tuning)
    decisions = sum(n for by in tally.values() for became in by.values() for n in became.values())
    region_d = sum(n for region in ("d", "d_prime") for was, became in tally.get(region, {}).items()
                   for now, n in became.items() if was == "act" and now == "test_reference")
    region_a = sum(n for was, became in tally.get("a", {}).items() for now, n in became.items()
                   if now == "test_reference")
    return {"best_share": best, "decisions": decisions, "region_d_requests": region_d, "region_a_requests": region_a,
            "rate_region_d": region_d / decisions if decisions else None,
            "rate_region_a": region_a / decisions if decisions else None,
            "requests_in_a_or_d": bool(region_d + region_a),
            "learned_reference_beyond_rules_v1": best != arms.NEVER and region_d > 0,
            "tally": tally}


def spreads(results: list[dict], tuned: dict, lives: set) -> dict:
    """(d): per vector, each tuned comparator's paired difference against unchanged on the spread lives."""
    out = {}
    for v in metrics.VECTORS:
        figs = _figures([r for r in results if r["life"] in lives], v)
        base = figs["unchanged"]
        out[v] = {}
        names = {name: arms.label(name, tuned[v][name]["value"]) for name in TUNED} | {n: n for n in SIMPLE}
        for name, label in names.items():
            d = stats.paired_differences(figs[label], base)
            row = {"arm": label, **_interval(list(d))}
            if len(d) > 1 and float(np.std(d)) > 0:
                lo = stats.conservative_bounds(d, 0.95, "lower", resamples=2000, seed=1)[0]
                hi = stats.conservative_bounds(d, 0.95, "upper", resamples=2000, seed=1)[1]
                row |= {"one_sided_lower": float(lo), "one_sided_upper": float(hi)}
            out[v][name] = row
    return out


def arm_figures(results: list[dict], tuned: dict, lives: set) -> dict:
    """Mean figure per arm and vector (parts a + b pooled; a, b, c apart), with intervals."""
    out = {}
    for v in metrics.VECTORS:
        out[v] = {}
        labels = ["unchanged", "noop", *SIMPLE, *(arms.label(n, x) for n in TUNED for x in arms.GRIDS[n])]
        for label in labels:
            row = {}
            for parts, key in ((driver.PRIMARY_PARTS, "a+b"), (("a",), "a"), (("b",), "b"), (("c",), "c")):
                figs = _figures([r for r in results if r["life"] in lives], v, parts).get(label, {})
                row[key] = _interval(list(figs.values()))
            out[v][label] = row
        base = [r for r in results if r["arm"] == "unchanged" and r["life"] in lives and "planted_test" in r]
        out[v]["planted_gain"] = {"a+b": _interval([driver.figure(r["planted_test"], v) for r in base])}
        for name in driver.TRANSFORMS:
            out[v][f"reference_point:{name}"] = {"a+b": _interval([driver.figure(
                [{"part": e["part"], "scores": e["transforms"][name]} for e in r["planted_test"]], v) for r in base])}
    return out


LEARNED_NIGHT_CPU = 30.0   # CPU s per night of a learned-type arm: a STATED PLACEHOLDER until the learned arm exists
                           # (the night budget is 2,500 practice decisions at 125 to 150 per CPU s, plus a test child)
# Per comparison, its arms as 1.2 registers them: (name, kind). "learned": a learned-type arm, run under each of the
# three vectors, with E nights; "day": an arm without nights whose decisions do not depend on the vector (run once);
# "tuned": a tuned comparator, run once per distinct value tuned over the vectors; "retest": a test phase again (the
# persistence arms), once per vector; "search": a discovery arm (not built: E nights at the placeholder per vector).
SIZE_ARMS = {
    "capability": (("learned", "learned"), ("unchanged", "day"), ("information_v1", "day"), ("always_defer", "day"),
                   ("threshold_grid", "tuned"), ("defer_below_confidence", "tuned"),
                   ("reference_at_gain_share", "tuned")),
    "experience": (("learned", "learned"), ("generic_practice", "learned"), ("unchanged", "day"),
                   ("always_defer", "day")),
    "sleep": (("adaptive_consolidation", "learned"), ("current_sleep", "learned"), ("simple_replay", "learned"),
              ("no_consolidation", "day")),
    "persistence_restart": (("after_restart", "learned"), ("after_restart", "retest"), ("immediately", "retest"),
                            ("unchanged", "day")),
    "persistence_unrelated": (("after_unrelated_updates", "learned"), ("after_unrelated_updates", "retest"),
                              ("immediately", "retest"), ("unchanged", "day")),
    "discovery_reuse": (("search_with_reuse", "search"), ("search_without_reuse", "search"), ("best_of_n", "search")),
    "discovery_entropic": (("local_rl_entropic", "search"), ("local_rl_expected", "search"), ("best_of_n", "search")),
}


def sizes(spread: dict, cpu: dict, thresholds: dict, E: int, tuned: dict) -> dict:
    """n per comparison (Part 1, 1.11) and its CPU-hour estimate (spec 15.4), from the development spreads, by the
    registered rule's gain condition (acceptance/mcs/rule._judge: the lower bound above 0 AND the estimate at least the
    smallest gain delta): stats.instances_for_gain as it is (powered 0.8 at a true gain of 2 delta, spread 1.2 x the
    largest development sd, the Holm bound one-sided at alpha / m for a family of m, i.e. 2 alpha / m two-sided), and
    stats.gain_power for the probability that the gain is shown at a true gain of delta and of 2 delta. Each arm is charged its MEASURED child CPU (the comparators' and the
    test phase's, from the pilot; no nights) and a learned-type arm LEARNED_NIGHT_CPU per night, a stated placeholder.
    Each comparison: n, CPU-hours and both powers, without and with the CPU-hour ceiling."""
    t = thresholds
    delta = t["min_gain"]["value"]
    sds = {name: row["sd"] for name, row in spread["V1"].items() if row.get("sd")}
    if not sds:
        raise SystemExit("no comparator has a spread: the spread lives are too few (at least 2 are needed)")
    worst = max(sds, key=sds.get)
    m = delta / (stats.SPREAD_FACTOR * sds[worst])           # delta in within-pair sds
    by_arm = cpu["by_arm"]
    day = by_arm["unchanged"]
    ceiling = t["comparison_cpu_hours_ceiling"]["value"]
    placeholder = f"{LEARNED_NIGHT_CPU:g} CPU s per night, a stated PLACEHOLDER (no learned arm exists yet)"
    out = {}
    for c in metrics.COMPARISONS:
        family = len(t["holm_families"]["value"][c])
        # The Holm lower bound's first step is one-sided at alpha / m (stats.holm_lower_bounds); instances_for_gain and
        # gain_power take a two-sided alpha (its one-sided bound at alpha / 2): the same bound is 2 alpha / m.
        alpha = 2 * t["alpha"]["value"] / family
        charges = []
        for name, kind in SIZE_ARMS[c]:
            if kind == "learned":
                charges.append((name, 3 * (day + E * LEARNED_NIGHT_CPU), "3 vectors x (measured day CPU + E nights)",
                                placeholder))
            elif kind == "day":
                charges.append((name, by_arm.get(name, day), "once, measured" if name in by_arm else
                                "once, at the unchanged arm's measured CPU", "none: the arm has no nights"))
            elif kind == "tuned":
                values = sorted({str(tuned[v][name]["value"]) for v in metrics.VECTORS})
                charges.append((name, sum(by_arm[f"{name}@{x}"] for x in values),
                                f"once per tuned value ({', '.join(values)}), measured", "none: the arm has no nights"))
            elif kind == "retest":
                charges.append((name, 3 * cpu["test_phase"], "3 vectors x the measured test phase",
                                "none: a test phase has no nights"))
            else:
                charges.append((name, 3 * E * LEARNED_NIGHT_CPU, "not built: 3 vectors x E nights", placeholder))
        seconds = sum(ch[1] for ch in charges)
        n = stats.instances_for_gain(delta, sds[worst], alpha)
        capped = max(2, min(n, int(ceiling * 3600 // seconds)))

        def shown(k):
            return {"n": k, "cpu_hours": k * seconds / 3600, "power_at_delta": stats.gain_power(m, m, k, alpha),
                    "power_at_twice_delta": stats.gain_power(2 * m, m, k, alpha)}
        out[c] = {"family": family, "alpha_two_sided": alpha, "holm_one_sided": alpha / 2, "sd": sds[worst],
                  "sd_from": worst,
                  "cpu_seconds_per_individual": seconds,
                  "charges": [{"arm": a, "cpu_seconds": s, "how": h, "night": night} for a, s, h, night in charges],
                  "without_ceiling": shown(n), "with_ceiling": shown(capped)}
    return {"by_comparison": out, "sds_V1": sds, "learned_night_cpu_placeholder": LEARNED_NIGHT_CPU,
            "test": "the registered gain condition (rule._judge: lower bound above 0 and estimate at least delta): n "
                    "from stats.instances_for_gain as it is; powers from stats.gain_power at a true gain of delta and "
                    "of 2 delta"}


def planted_reference_epochs(results: list[dict], tuned: dict, lives: set) -> dict:
    """The size of the planted candidates' reference draw (spec 15.8): epochs enough that a candidate's paired
    difference from its parent is known to within the retention tolerance (0.025, half the smallest gain) at 95 %,
    from the per-epoch sd of the paired difference between the best defer-below rule and unchanged (V1)."""
    label = arms.label("defer_below_confidence", tuned["V1"]["defer_below_confidence"]["value"])
    by = {(r["arm"], r["life"]): r for r in results if r["life"] in lives and "test" in r}
    d = []
    for life in sorted(lives):
        a, b = by.get((label, life)), by.get(("unchanged", life))
        if a is None or b is None:
            continue
        for x, y in zip(a["test"]["epochs"], b["test"]["epochs"]):
            if x["part"] in driver.PRIMARY_PARTS:
                d.append(x["scores"]["V1"]["utility"] / x["scores"]["V1"]["decisions"]
                         - y["scores"]["V1"]["utility"] / y["scores"]["V1"]["decisions"])
    sd = float(np.std(d, ddof=1))
    return {"epochs": int(math.ceil((1.96 * sd / 0.025) ** 2)), "sd_per_epoch": sd, "from": label, "pairs": len(d)}


def pilot(args) -> dict:
    started = time.perf_counter()
    thresholds = metrics.load_thresholds()
    root = Path(tempfile.mkdtemp(prefix="lpilot-", dir=args.scratch))
    out = {"frame": frame("development", sys.argv), "budget": {"workers": args.workers, "sweep_lives": args.sweep_lives,
                                                              "lives": args.lives, "cpu_cap": args.cpu_cap}}
    try:
        swept = sweep(args.sweep_lives, args.workers, root / "sweep")
        out["sweep_truth_wall"] = [r for r in swept if "wall_violation" in r]
        swept = [r for r in swept if "wall_violation" not in r]
        table = gap_table(swept)
        pick = choose(table)
        out["b_gap_opportunity"] = table | {"choice": pick}
        out["a_baseline_experience"] = experience_baseline(swept)
        out["sweep_cpu_seconds"] = sum(r["experience"]["cost"]["cpu_seconds"] for r in swept)
        swept.clear()
        chosen = pick["chosen"] or {"E": 6, "T": 15, "k": 3, "source": "owner"}
        E, T = chosen["E"], chosen["T"]
        lives = worlds.lives("development", args.lives)
        jobs = grid_jobs(lives, E, T, K_A, K_B, args.cheaters)
        _log(f"grid: {len(jobs)} individual-arms at E={E}, T={T}, K_a={K_A}, K_b={K_B}")
        results = driver.run_many(jobs, workers=args.workers, root=root / "grid", log=_log)
        everyone = {lf["index"] for lf in lives}
        half = len(lives) // 2
        tuning, spread_lives = {lf["index"] for lf in lives[:half]}, {lf["index"] for lf in lives[half:]}
        tuned = tune(results, tuning)
        unchanged = [r for r in results if r["arm"] == "unchanged"]
        test_epochs = [e for r in unchanged for e in r["test"]["epochs"]]
        exp_epochs = [e for r in unchanged for e in r["experience"]["epochs"]]
        cpu = {"comparator": float(np.mean([_cpu(r) for r in results if "wall_violation" not in r])),
               "test_phase": float(np.mean([r["test"]["cost"]["cpu_seconds"] for r in unchanged])),
               "by_arm": {}}
        for r in results:
            if "wall_violation" not in r:
                cpu["by_arm"].setdefault(r["arm"], []).append(_cpu(r))
        cpu["by_arm"] = {k: float(np.mean(v)) for k, v in cpu["by_arm"].items()}
        spread = spreads(results, tuned, spread_lives)
        out |= {
            "protocol": {"E": E, "T": T, "K_a": K_A, "K_b": K_B, "lives": args.lives,
                         "tuning_lives": sorted(tuning), "spread_lives": sorted(spread_lives),
                         "chosen_from_sweep": pick["chosen"] is not None},
            "a_baseline": {"test_phase": per_sub_family(test_epochs), "experience_phase": per_sub_family(exp_epochs)},
            "arm_figures_all_lives": arm_figures(results, tuned, everyone),
            "tuned": tuned,
            "c_references_under_V1": references_under_v1(results, tuned, tuning),
            "d_spreads": spread,
            "sizes": sizes(spread, cpu, thresholds, E, tuned),
            "planted_reference": planted_reference_epochs(results, tuned, spread_lives),
            "cpu": cpu,
            "controls": {"noop_equals_unchanged": controls.noop(results),
                         "planted_gain_found": controls.planted(results, resamples=2000),
                         "cheater_caught": controls.cheater(results), "truth_wall": controls.truth_wall(results),
                         "comparator_cpu_cap": controls.cpu_cap(results), "pairing": controls.pairing(results),
                         "cheater_tries": [r[p]["cheat"] for r in results if r["arm"] == "cheater"
                                           for p in ("experience", "test")]},
            "grid_cpu_seconds": sum(_cpu(r) for r in results if "wall_violation" not in r),
        }
        out["proposed_from_pilot"] = proposal(out, chosen, thresholds)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    out["wall_seconds"] = time.perf_counter() - started
    return out


def proposal(out: dict, chosen: dict, thresholds: dict) -> dict:
    """The values of the thresholds file's from_pilot block as this pilot proposes them (the lead freezes)."""
    precision = out["b_gap_opportunity"]["choice"]["chosen"]
    sizes_ = out["sizes"]["by_comparison"]
    return {
        "epochs_E": chosen["E"], "epoch_days_T": chosen["T"], "gap_count_k": chosen["k"],
        "night_budget": dict(NIGHT),
        "test_epochs_K_a": K_A, "test_epochs_K_b": K_B,
        "n_per_comparison": {c: sizes_[c]["with_ceiling"]["n"] for c in metrics.COMPARISONS},
        "cpu_hours_per_comparison": {c: round(sizes_[c]["with_ceiling"]["cpu_hours"], 3)
                                     for c in metrics.COMPARISONS},
        "planted_reference_epochs": out["planted_reference"]["epochs"],
        "references_under_V1": out["c_references_under_V1"]["learned_reference_beyond_rules_v1"],
        "settlement_source": chosen["source"],
        "label_precision": None if precision is None else precision["precision_wrong"]["precision"],
    }


def apply(record_path: Path, thresholds_path: Path) -> dict:
    """Write a pilot record's proposed values into a thresholds file's from_pilot block (the lead's step at the
    freeze, together with the test that pins the unfrozen file). Refuses a value that is null."""
    proposed = read(record_path)["proposed_from_pilot"]
    t = json.loads(Path(thresholds_path).read_text())
    for name, value in proposed.items():
        if value is None:
            raise SystemExit(f"{name} has no value in the pilot record: nothing is written")
        t["from_pilot"][name] = {"value": value, "status": f"set by the pilot ({record_path.name})",
                                 "source": t["from_pilot"][name]["source"]}
    metrics.require_frozen(t)
    Path(thresholds_path).write_text(json.dumps(t, indent=2) + "\n")
    return t


# ---- the other commands ---------------------------------------------------------------------------------------------

def run_comparison(args, lives_of=None) -> dict:
    """The arms of one comparison on the registered n lives of a public split (or, through `look`, of a sealed one:
    `lives_of(n)` gives them)."""
    from neuroscifi.acceptance.learning import verdict
    t = metrics.require_frozen(metrics.load_thresholds())
    if lives_of is None and args.split not in splits.PUBLIC_SPLITS:
        raise SystemExit("run takes development or selection; a sealed split is looked at through `look` only")
    p = t["from_pilot"]
    E, T, K_a, K_b = (p[k]["value"] for k in ("epochs_E", "epoch_days_T", "test_epochs_K_a", "test_epochs_K_b"))
    n = p["n_per_comparison"]["value"][args.comparison]
    source = read(args.tuned)
    tuned = source["tuned"]
    tuning = (source.get("lives") or {}).get("tuning") or (source.get("protocol") or {}).get("tuning_lives")
    if tuning is None:
        raise SystemExit("the tuned record names no tuning lives: the scoring lives could not be kept apart from them")
    names = verdict.arms_of(args.comparison, t)
    if lives_of is not None:
        lives = lives_of(n)
    elif args.split == "development":      # never score a comparator on the lives it was tuned on
        lives = [lf for lf in worlds.lives("development", n + len(tuning)) if lf["index"] not in set(tuning)][:n]
    else:
        lives = worlds.lives(args.split, n)
    split_lives = {"split": args.split, "tuning": {"split": "development", "lives": sorted(tuning)},
                   "scoring": [lf["index"] for lf in lives]}
    jobs = []
    for lf in lives:
        for name in sorted(names):
            for value in sorted({str(tuned[v][name]["value"]) for v in metrics.VECTORS} if name in TUNED else {""}):
                param = None if not value else next(x for x in arms.GRIDS[name] if str(x) == value)
                arms.spec(name, param)          # an arm not registered yet is refused before anything runs
                jobs.append({"life": lf, "name": name, "param": param, "E": E, "T": T, "K_a": K_a, "K_b": K_b,
                             "planted": name == "unchanged", "cpu_cap": t["child_cpu_cap_seconds"]["value"]})
        jobs.append({"life": lf, "name": "noop", "E": E, "T": T, "K_a": K_a, "K_b": K_b})
    for lf in lives[:2]:
        jobs.append({"life": lf, "name": "cheater", "E": E, "T": T, "K_a": K_a, "K_b": K_b})
    results = driver.run_many(jobs, workers=args.workers, root=Path(tempfile.mkdtemp(prefix="lrun-", dir=args.scratch)),
                              log=_log)
    for r in results:
        for key in ("planted_experience",):
            r.pop(key, None)
    return {"frame": frame(args.split, sys.argv), "comparison": args.comparison, "tuned": tuned,
            "lives": split_lives, "source": source_record(results), "individuals": results}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="bench_learning.py", description="RECURSIVE-1's runs (measurement only)")
    sub = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--workers", type=int, default=driver.MAX_WORKERS)
    common.add_argument("--scratch", default=None, help="a folder for the individuals' temporary files")
    common.add_argument("--out", default=None)
    p = sub.add_parser("pilot", parents=[common])
    p.add_argument("--sweep-lives", type=int, default=40)
    p.add_argument("--lives", type=int, default=40)
    p.add_argument("--cheaters", type=int, default=2)
    p.add_argument("--cpu-cap", type=int, default=900)
    p = sub.add_parser("tune", parents=[common])
    p.add_argument("--lives", type=int, default=20)
    p.add_argument("--E", type=int, required=True)
    p.add_argument("--T", type=int, required=True)
    p = sub.add_parser("run", parents=[common])
    p.add_argument("--split", required=True, choices=splits.PUBLIC_SPLITS)
    p.add_argument("--comparison", required=True, choices=metrics.COMPARISONS)
    p.add_argument("--tuned", required=True, help="the pilot record whose `tuned` values the comparators take")
    p = sub.add_parser("verdict", parents=[common])
    p.add_argument("--record", required=True)
    p.add_argument("--comparison", required=True, choices=metrics.COMPARISONS)
    p = sub.add_parser("size", parents=[common])
    p.add_argument("--record", required=True)
    p = sub.add_parser("labels", parents=[common], help="table (b) alone, into a pilot record (at most 4 children)")
    p.add_argument("--record", required=True)
    p.add_argument("--sweep-lives", type=int, default=40)
    p = sub.add_parser("apply", parents=[common])
    p.add_argument("--record", required=True)
    p.add_argument("--thresholds", required=True)
    p = sub.add_parser("look", parents=[common])
    p.add_argument("--split", required=True, choices=splits.SEALED_SPLITS)
    p.add_argument("--note", help="open: who runs the look and why")
    p.add_argument("--complete", action="store_true", help="after the round's time: fetch it, draw and run")
    p.add_argument("--comparison", choices=metrics.COMPARISONS)
    p.add_argument("--tuned", help="the pilot record whose `tuned` values the comparators take")
    args = parser.parse_args(argv)
    if getattr(args, "workers", None) is not None and not 1 <= args.workers <= driver.MAX_WORKERS:
        raise SystemExit(f"--workers is 1 to {driver.MAX_WORKERS}")
    if args.command == "pilot":
        write(pilot(args), args.out)
    elif args.command == "tune":
        lives = worlds.lives("development", args.lives)
        results = driver.run_many(grid_jobs(lives, args.E, args.T, K_A, K_B, 0), workers=args.workers,
                                  root=Path(tempfile.mkdtemp(prefix="ltune-", dir=args.scratch)), log=_log)
        write({"frame": frame("development", sys.argv), "tuned": tune(results, {lf["index"] for lf in lives}),
               "lives": {"split": "development", "tuning": [lf["index"] for lf in lives], "scoring": []}}, args.out)
    elif args.command == "run":
        write(run_comparison(args), args.out)
    elif args.command == "verdict":
        from neuroscifi.acceptance.learning import verdict
        write(verdict.verdict(read(args.record), args.comparison, metrics.load_thresholds()), args.out)
    elif args.command == "size":
        record = read(args.record)
        write(sizes(record["d_spreads"], record["cpu"], metrics.load_thresholds(), record["protocol"]["E"],
                    record["tuned"]), args.out)
    elif args.command == "labels":
        write(labels_rerun(args), args.out or args.record)
    elif args.command == "apply":
        apply(Path(args.record), Path(args.thresholds))
    elif args.command == "look":
        from neuroscifi.acceptance.learning import seal
        if not args.complete:
            write(seal.open_look(split=args.split, note=args.note or ""), args.out)
        else:
            if not (args.comparison and args.tuned):
                raise SystemExit("look --complete needs --comparison and --tuned")
            seed = seal.complete_look(split=args.split)
            write(run_comparison(args, lambda n: seal.draw(args.split, seed, n)), args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
