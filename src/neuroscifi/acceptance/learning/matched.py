"""The measurement of spec 20.5 on development lives 0 to 23, the CHECK set (RECURSIVE R3-B matched check):
practice matched to the individual's own decisions, its night-by-night outcomes and the four figures against their
kill lines. Not the confirmation (lives 24 to 39, run once on the lead's word). Measurement only.

THE DESIGN. Arms unchanged, learned (learning at propose, practice `own`: spec 20 applies) and always_defer, each life
lived by all three (driver.run_many: the arms of one life never alive together), E epochs of T days, then the test
phase (driver.test_plan: K_a fresh epochs of the life's own mix, K_b of each held-out sub-family, the transfer set; the
thresholds file leaves K_a and K_b unset, so the R3-B smoke's 2 and 1 are used).

THE NIGHTS' OUTCOMES (nights_of), read in this process from the product's own records in the learned individual's
file once its experience phase has ended and before its test phase (driver.individual's `after`): per Sleep cycle, in
order, the time window from its opening to the next one's; in it the gaps the product's rule opened (origin observed:
the cause, and whether it allows a change, not diagnose.NO_CHANGE); the learning cycle's rows (learning_experiments
with this cycle_id): `stopped` practice_unmatched without `fidelity` is "practice cannot match yet" (its `n`, or the
figures `missing`), with `fidelity` the failed checks F1 to F4 when the row spent the pool lives (the gate), else a
night waiting after a failed gate (cycle._waiting: the gap waits for `match_min` new traces); a `sets` row stopped otherwise is the fidelity gate
passed (at practice own every sets row is behind the gate); a `sets` row stopped with an explanation's label is that
explanation held; the searches (search experiments with a design), the tests (test experiments), the candidates
proposed in the window with the keep rule's word and its observation (not_local, more_variants, ...) and the product's
label defer_everything, and the candidates the harness owner adopted (decided_at in the window).

THE FIGURES. M1: of the individuals whose rule opened a change-allowing gap, the share whose fidelity gate passed on
at least one night (also given over all individuals). M2: per life, the learned individual's test-phase figure (V1,
utility per decision pooled over parts a and b: driver.figure) minus unchanged's; mean and 90 % t interval over the
lives whose learned individual adopted a candidate, and over all lives. M3: of the kept (adopted) candidates, the share
whose gain over its own parent is positive on that life's held-out worlds: each candidate is scored on two copies of
the individual's file as it stood after the experience phase, one with the candidate active and one with its parent
active (its lineage parent made active again, or, for a first candidate, the active one rolled back: rules-v1),
each living the life's test-phase epochs of parts a and b in this process with learning off; the gain is the
difference of the two pooled utilities per decision. A life that adopted several candidates gives each its own pair,
so each candidate is measured against the parent it was searched against, on the same worlds. M4: the number of kept
candidates. Kill lines (spec 20.5): M1 < 0.40; M2 mean < 0 or its lower bound < -0.03; M3 < 0.60; M4 < 5.
"""
from __future__ import annotations

import argparse
import functools
import json
import math
from pathlib import Path
import shutil
import sqlite3
import statistics
import sys
import tempfile
import time

from . import driver, learned, metrics, planted, worlds

ARMS = ("unchanged", "learned", "always_defer")
CHECK_LIVES = 24                # development lives 0 to 23 (24 to 39 are the confirmation: never run here)
E, T, K_A, K_B = 18, 45, 2, 1
VECTOR = "V1"
KILL = {"M1": 0.40, "M2_mean": 0.0, "M2_low": -0.03, "M3": 0.60, "M4": 5}
LEVEL = 0.90


def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def nights_of(path: Path) -> list[dict]:
    """The nights' outcomes from the product's records in the file (module docstring), one dict per Sleep cycle."""
    from ...learning import diagnose, record
    db = _ro(path)
    try:
        cycles = db.execute("SELECT id, opened_at FROM sleep_cycles ORDER BY opened_at, id").fetchall()
        out = []
        for k, (cid, lo) in enumerate(cycles):
            hi = cycles[k + 1][1] if k + 1 < len(cycles) else math.inf
            gaps = [{"cause": c, "allows": c not in diagnose.NO_CHANGE} for (c,) in db.execute(
                "SELECT cause FROM learning_gaps WHERE origin='observed' AND opened_at>=? AND opened_at<? "
                "ORDER BY opened_at", (lo, hi))]
            rows = [json.loads(r) | {"spent": json.loads(c or "{}").get("decisions", 0)} for (r, c) in db.execute(
                "SELECT result, cost FROM learning_experiments WHERE cycle_id=? AND result IS NOT NULL ORDER BY substep",
                (cid,))]
            unmatched = [r for r in rows if r.get("stopped") == "practice_unmatched"]
            gated = [r for r in unmatched if "fidelity" in r]       # a failed gate spends the pool lives; waiting does not
            sets = [r for r in rows if r.get("ran") == "sets" and r.get("stopped") != "practice_unmatched"]
            searched = db.execute("SELECT count(*) FROM learning_experiments WHERE kind='search' AND cycle_id IS NULL "
                                  "AND design IS NOT NULL AND created_at>=? AND created_at<?", (lo, hi)).fetchone()[0]
            tests = db.execute("SELECT count(*) FROM learning_experiments WHERE kind='test' AND created_at>=? AND "
                               "created_at<?", (lo, hi)).fetchone()[0]
            judged = []
            for word, reconsider, training in db.execute(
                    "SELECT rule_word, reconsider, training FROM learning_candidates WHERE created_at>=? AND "
                    "created_at<? ORDER BY created_at, id", (lo, hi)):
                judged.append({"word": word, "observation": (json.loads(reconsider) if reconsider else {}).get(
                    "observation"), "defer_everything": (json.loads(training) if training else {}).get("arm")
                    == "defer_everything"})
            adopted = [{"defer_everything": (json.loads(t) if t else {}).get("arm") == "defer_everything"}
                       | _kept_figures(json.loads(f) if f else {}) | {"id": i}
                       for (i, t, f) in db.execute(
                           "SELECT id, training, test FROM learning_candidates WHERE decided_by='harness_owner' AND "
                           "decided_at>=? AND decided_at<? AND state IN ('active','superseded','rolled_back') "
                           "ORDER BY decided_at, id", (lo, hi))]
            out.append({"gaps": gaps,
                        "cannot_match": [{k2: r[k2] for k2 in ("n", "missing") if k2 in r}
                                         for r in unmatched if "fidelity" not in r],
                        "fidelity_failed": [sorted(f"F{c}" for c in r["fidelity"]) for r in gated if r["spent"] > 0],
                        "fidelity_waiting": [{"failed": sorted(f"F{c}" for c in r["fidelity"]), "since": r["n"]}
                                             for r in gated if r["spent"] == 0],
                        "fidelity_passed": bool(sets),
                        "held": [r["stopped"] for r in sets if r.get("stopped") in record.HYPOTHESIS_LABELS],
                        "searched": searched, "tested": tests, "judged": judged, "adopted": adopted})
        return out
    finally:
        db.close()


def _kept_figures(test: dict) -> dict:
    """The keep rule's figures the product stored with a candidate (learning_candidates.test): its gain, the gain's
    lower bound and, on a matched night, the share by weight of its differing decisions inside the gap's cell."""
    local = test.get("local")
    share = None if not local or not local[3] else local[2] / local[3]
    return {"gain": test.get("gain"), "gain_low": test.get("gain_low"), "local_share_weight": share}


def words(night: dict) -> list[str]:
    """A night's outcome in fixed words (the table counts them over all nights)."""
    out = [f"gap_opened:{g['cause']}" for g in night["gaps"]]
    out += ["practice_cannot_match_yet" if "missing" not in c else "practice_lacks:" + ",".join(c["missing"])
            for c in night["cannot_match"]]
    out += ["fidelity_failed:" + ",".join(f) for f in night["fidelity_failed"]]
    out += ["waiting_after_failed_gate"] * len(night["fidelity_waiting"])
    out += ["fidelity_passed"] * night["fidelity_passed"]
    out += [f"explanation_held:{h}" for h in night["held"]]
    out += ["searched"] * night["searched"] + ["tested"] * night["tested"]
    out += [f"keep:{j['word']}" + (f":{j['observation']}" if j["observation"] else "") for j in night["judged"]
            if j["word"]]
    out += ["eligible"] * sum(j["word"] == "eligible" for j in night["judged"])
    out += ["adopted"] * len(night["adopted"])
    out += ["adopted_defer_everything"] * sum(a["defer_everything"] for a in night["adopted"])
    return out or ["nothing"]


def outcomes(night: dict) -> dict:
    """A night's counts under the fixed outcome names, zeros included (each failed check counted on its own; the keep
    word and each rejection observation of the product's keep rule)."""
    from ...learning import candidate
    out = {"cannot_match_yet": sum("missing" not in c for c in night["cannot_match"]),
           "practice_unmatched_missing": sum("missing" in c for c in night["cannot_match"]),
           "fidelity_passed": int(night["fidelity_passed"])}
    out |= {f"F{k}_failed": sum(f"F{k}" in f for f in night["fidelity_failed"]) for k in range(1, 5)}
    out |= {"waiting_after_failed_gate": len(night["fidelity_waiting"]), "searched": night["searched"],
            "tested": night["tested"]}
    out |= {f"keep:{w}": sum(j["word"] == w for j in night["judged"]) for w in candidate.WORDS}
    out |= {f"keep:{w}": sum(j["observation"] == w for j in night["judged"]) for w in candidate.REJECTION_OBSERVATIONS}
    return out | {"eligible": sum(j["word"] == "eligible" for j in night["judged"]), "adopted": len(night["adopted"]),
                  "adopted_defer_everything": sum(a["defer_everything"] for a in night["adopted"])}


def _score(folder: Path, settings: dict, plan_worlds: list) -> dict:
    """The file in `folder` living `plan_worlds` in this process with learning off: pooled utility per decision."""
    from . import arms
    at = float(plan_worlds[0].surface["start"])
    ind = arms.Individual(str(folder), arms.spec("learned"), {"executive_rule": "learned-v1"},
                          settings | {"mode": "off"}, at)
    utility, decisions = 0.0, 0
    try:
        for world in plan_worlds:
            lived = driver._epoch(planted._Here(ind), world)
            s = metrics.epoch_scores(lived["records"], world, lived["log"], VECTOR)
            utility += s["utility"]
            decisions += s["decisions"]
    finally:
        ind.db.close()
    return {"utility": utility, "decisions": decisions, "per_decision": utility / decisions if decisions else None}


def _copy(path: Path, folder: Path) -> Path:
    folder.mkdir(parents=True)
    src, dst = sqlite3.connect(path), sqlite3.connect(folder / "individual.db")
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()
    return folder / "individual.db"


def kept_gains(path: Path, lf: dict, settings: dict, scratch: Path) -> list[dict]:
    """M3 (module docstring): each adopted candidate against its own parent on the life's held-out worlds."""
    from ...instance import store
    from ...learning import record
    db = _ro(path)
    try:
        kept = db.execute("SELECT id, parent_id, training FROM learning_candidates WHERE decided_by='harness_owner' "
                          "AND state IN ('active','superseded','rolled_back') ORDER BY decided_at, id").fetchall()
    finally:
        db.close()
    if not kept:
        return []
    plan = [p for p in driver.test_plan(lf, E, K_A, K_B) if p["part"] in driver.PRIMARY_PARTS]
    held = driver.draw(lf, plan, T)
    at = float(held[0].surface["start"]) - driver.DAY
    out = []
    for i, (cid, parent, training) in enumerate(kept):
        base = Path(tempfile.mkdtemp(prefix=f"m3-{i}-", dir=scratch))
        try:
            sides = {}
            for side in ("candidate", "parent"):
                copy = _copy(path, base / side)
                conn = store.connect(str(copy))
                try:
                    active = record.active(conn)
                    want = cid if side == "candidate" else parent
                    if want is None:
                        if active is not None:
                            record.rollback(conn, active, at, harness=record.HARNESS_OWNER)
                    elif active != want:
                        record.activate(conn, want, at, harness=record.HARNESS_OWNER)
                    assert record.active(conn) == want
                finally:
                    conn.close()
                sides[side] = _score(base / side, settings, held)
            mine, theirs = sides["candidate"]["per_decision"], sides["parent"]["per_decision"]
            out.append({"candidate": cid, "parent": parent or "rules-v1",
                        "defer_everything": (json.loads(training) if training else {}).get("arm") == "defer_everything",
                        "candidate_per_decision": mine, "parent_per_decision": theirs,
                        "gain": None if mine is None or theirs is None else mine - theirs})
        finally:
            shutil.rmtree(base, ignore_errors=True)
    return out


def after_experience(path: Path, out: dict, *, lf: dict, scratch: Path) -> dict:
    """driver.individual's `after` for the learned arm: the nights' outcomes and M3's per-candidate gains."""
    began = time.process_time()
    nights = nights_of(path)
    gains = kept_gains(path, lf, out["learning"], scratch)
    return {"nights": nights, "kept": gains, "parent_cpu_seconds": round(time.process_time() - began, 1)}


def interval(values: list[float]) -> dict:
    """Mean and the two-sided LEVEL t interval."""
    from ...learning import candidate
    n = len(values)
    if n == 0:
        return {"n": 0, "mean": None, "low": None, "high": None}
    mean = math.fsum(values) / n
    if n < 2:
        return {"n": n, "mean": mean, "low": None, "high": None}
    half = candidate.t_quantile(1 - (1 - LEVEL) / 2, n - 1) * statistics.stdev(values) / math.sqrt(n)
    return {"n": n, "mean": mean, "low": mean - half, "high": mean + half}


def summarize(run: list[dict], lives: list[int], given: dict | None = None) -> dict:
    """Per-life rows, the night-outcome table and M1 to M4 against the kill lines. `given`: {(life, arm): that arm's
    row of an earlier block ({"figure", "cpu_seconds", "died"})} for the arms not lived in this run."""
    by = {(r["life"], r["name"]): r for r in run}
    rows, table, counts, all_figs = [], {}, {}, {a: [] for a in ARMS}
    m1_with, m1_passed, m2_all, m2_adopted, gains = 0, 0, [], [], []
    cpu = {a: [] for a in ARMS}
    for life in lives:
        row = {"life": life}
        for a in ARMS:
            if (life, a) in (given or {}) and (life, a) not in by:
                row[a] = dict(given[(life, a)])
                fig, used = row[a]["figure"], row[a]["cpu_seconds"]
            else:
                ind = by.get((life, a)) or {}
                fig = driver.figure(ind["test"]["epochs"], VECTOR) if "test" in ind else None
                used = learned.cpu(ind) if ind else None
                row[a] = {"figure": fig, "cpu_seconds": None if used is None else round(used, 1),
                          "died": ind.get("died")}
            if fig is not None:
                all_figs[a].append(fig)
            if used is not None:
                cpu[a].append(used)
        mine = (by.get((life, "learned")) or {}).get("after_experience") or {"nights": [], "kept": []}
        nights = mine["nights"]
        for n in nights:
            for w in words(n):
                table[w] = table.get(w, 0) + 1
            for k, v in outcomes(n).items():
                counts[k] = counts.get(k, 0) + v
        allowing = any(g["allows"] for n in nights for g in n["gaps"])
        passed = any(n["fidelity_passed"] for n in nights)
        m1_with += allowing
        m1_passed += allowing and passed
        adopted = sum(len(n["adopted"]) for n in nights)
        diff = None if row["learned"]["figure"] is None or row["unchanged"]["figure"] is None else \
            row["learned"]["figure"] - row["unchanged"]["figure"]
        if diff is not None:
            m2_all.append(diff)
            if adopted:
                m2_adopted.append(diff)
        gains += [g for g in mine["kept"] if g["gain"] is not None]
        row |= {"nights": [words(n) for n in nights], "night_outcomes": nights,
                "cannot_match_n": [c.get("n") for n in nights for c in n["cannot_match"]],
                "change_allowing_gap": allowing, "fidelity_passed": passed,
                "adopted": adopted, "kept": mine["kept"], "learned_minus_unchanged": diff,
                "m3_parent_cpu_seconds": mine.get("parent_cpu_seconds")}
        rows.append(row)
    m1 = m1_passed / m1_with if m1_with else None
    m2a, m2 = interval(m2_adopted), interval(m2_all)
    m3 = sum(g["gain"] > 0 for g in gains) / len(gains) if gains else None
    m4 = sum(r["adopted"] for r in rows)
    kills = {"M1": m1 is None or m1 < KILL["M1"],
             "M2": m2a["mean"] is None or m2a["mean"] < KILL["M2_mean"] or (m2a["low"] is not None
                                                                           and m2a["low"] < KILL["M2_low"]),
             "M3": m3 is None or m3 < KILL["M3"], "M4": m4 < KILL["M4"]}
    return {"rows": rows, "night_words": dict(sorted(table.items())), "night_outcome_counts": counts,
            "M1": {"value": m1, "passed": m1_passed, "with_change_allowing_gap": m1_with,
                   "over_all_individuals": m1_passed / len(lives) if lives else None, "kill_below": KILL["M1"]},
            "M2": {"over_lives_that_adopted": m2a, "over_all_lives": m2, "level": LEVEL,
                   "kill": "mean < 0 or lower bound < -0.03 (over the lives that adopted)"},
            "M3": {"value": m3, "positive": sum(g["gain"] > 0 for g in gains), "measured": len(gains),
                   "kill_below": KILL["M3"]},
            "M4": {"value": m4, "kill_below": KILL["M4"]},
            "kill_lines_holding": kills, "killed": any(kills.values()),
            "utility_per_decision": {a: interval(all_figs[a]) for a in ARMS},
            "learned_minus_always_defer": interval([r["learned"]["figure"] - r["always_defer"]["figure"]
                                                    for r in rows if r["learned"]["figure"] is not None
                                                    and r["always_defer"]["figure"] is not None]),
            "cpu_seconds_per_individual": {a: round(math.fsum(v) / len(v), 1) if v else None
                                           for a, v in cpu.items()}}


def run(*, lives: int, workers: int, root: Path, log=None, trace_days: int | None = None,
        given: dict | None = None) -> dict:
    """The check set's run (module docstring). `trace_days`: the learned arm's individuals' caps.trace_days, set
    through the product's own settings writer (driver.learning_settings); the run is then exploratory (the default
    retention's run is the check). The comparators keep no learning row, so the setting does not reach them.
    `given`: the comparators' rows of an earlier block (summarize's `given`); only the learned arm is lived then."""
    from ...learning import config
    began = time.monotonic()
    chosen = worlds.lives("development", lives)
    names = ("learned",) if given else ARMS
    jobs = learned.jobs(chosen, names, E=E, T=T, K_a=K_A, K_b=K_B, vector=VECTOR, trace_days=trace_days)
    scratch = root / "m3"
    scratch.mkdir(parents=True, exist_ok=True)
    for job in jobs:
        if job["name"] == "learned":
            job["after"] = functools.partial(after_experience, lf=job["life"], scratch=scratch)
    out = driver.run_many(jobs, workers=workers, root=root / "run", log=log)
    summary = summarize(out, [lf["index"] for lf in chosen], given)
    return {"set": "check set, not the confirmation", "split": "development",
            "lives": [chosen[0]["index"], chosen[-1]["index"]], "arms": list(ARMS),
            "E": E, "T": T, "K_a": K_A, "K_b": K_B, "vector": VECTOR,
            "K_source": "learning_thresholds.json leaves test_epochs_K_a and test_epochs_K_b unset; the R3-B smoke's "
                        "2 and 1 are used",
            "practice": "own (the learned arm; spec 20 applies)", "match_min": config.MATCH_MIN,
            "match_min_source": "the setting's default", "workers": workers,
            "trace_days": config.CAPS["trace_days"][0] if trace_days is None else trace_days,
            "trace_days_source": "the setting's default" if trace_days is None else
            "set for the learned arm's individuals through learning/config's writer (the CLI has no flag for caps)",
            "exploratory": trace_days is not None,
            "comparators": "lived in this run" if not given else
            "not rerun: they keep no learning row, so neither the product's learning code nor its settings reach "
            "them; their rows are an earlier block's (comparators_from)",
            "wall_seconds": round(time.monotonic() - began, 1)} | summary


def comparators(old: dict) -> tuple[int, dict]:
    """The latest block of the record `old` that lived the comparators: (its index, summarize's `given`)."""
    runs = old.get("runs", [old])
    k = max(i for i, r in enumerate(runs) if r.get("comparators", "lived in this run") == "lived in this run")
    return k, {(row["life"], a): row[a] for row in runs[k]["rows"] for a in ARMS if a != "learned"}


def superseding(old: dict | None, new: dict, reason: str | None, keep: bool = False) -> dict:
    """The record with `new` as its last run: without a reason (and without `keep`) `new` alone; else the earlier
    runs kept in order (a record of one run becomes the first block), each of them not yet superseded marked
    superseded for the reason when one is given."""
    if old is None or (reason is None and not keep):
        return {"set": new["set"], "runs": [new]}
    runs = [dict(r) for r in old.get("runs", [old])]
    if reason is not None:
        for r in runs:
            r.setdefault("superseded", reason)
    return {"set": new["set"], "runs": runs + [new]}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.learning.matched",
                                description="spec 20.5 on the check set (development lives 0 to 23)")
    p.add_argument("--lives", type=int, default=CHECK_LIVES, help="the first N development lives (at most 24)")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--scratch", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--supersede", metavar="REASON", help="keep the record's earlier runs, the last marked superseded")
    p.add_argument("--keep", action="store_true", help="keep the record's earlier runs as they are")
    p.add_argument("--trace-days", type=int, metavar="N",
                   help="the learned arm's caps.trace_days (an exploratory run; default: the setting's default)")
    p.add_argument("--learned-only", action="store_true",
                   help="live the learned arm only; the comparators' rows are the record's latest that lived them")
    args = p.parse_args(argv)
    if not 1 <= args.lives <= CHECK_LIVES:
        raise SystemExit("the check set is development lives 0 to 23; 24 to 39 are the confirmation")
    root = Path(args.scratch)
    driver.scratch_root(root)
    old = json.loads(Path(args.out).read_text()) if Path(args.out).exists() else None
    given, source = None, None
    if args.learned_only:
        if old is None:
            raise SystemExit("--learned-only takes the comparators from the record, and there is none")
        source, given = comparators(old)
    out = {"source": driver.source_block()} | run(lives=args.lives, workers=max(1, min(args.workers, 4)), root=root,
                                                  log=lambda m: print(m, file=sys.stderr, flush=True),
                                                  trace_days=args.trace_days, given=given)
    if source is not None:
        out["comparators_from"] = source
    old = old if (args.supersede or args.keep) else None
    Path(args.out).write_text(json.dumps(superseding(old, out, args.supersede, args.keep), indent=1, sort_keys=True)
                              + "\n")
    print(json.dumps({k: out[k] for k in ("M1", "M2", "M3", "M4", "killed", "utility_per_decision",
                                          "night_words", "wall_seconds")}, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["ARMS", "CHECK_LIVES", "KILL", "after_experience", "interval", "kept_gains", "main", "nights_of", "run",
           "summarize", "words"]
