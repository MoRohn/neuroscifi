"""The PREDICTIVE comparison table (directive section 6; lane eval, item B): every claim row of the encounter curriculum's
runs, from the task records (records.jsonl) and the individuals' own stored rows (decision records, decision events,
step rows), each with its denominator and, for the checked completions, the paired 90 % interval by template group
within seed (paired.paired). Development, exploratory, not evidence: a rule-based stand-in model measures the
machinery, not a language model.

The individuals are opened read-only (SQLite `mode=ro`); nothing here writes to a run. A task record is matched to the
product's task by submission order (the n-th `act` task of an individual is the record of that seed with order n);
a count mismatch is an error, never a guess.

DEFINITIONS (one line each; every count is over the arm's tasks unless said otherwise):
- checked completion: the independent checker's verdict `pass`. Changes, refusals and no-ops: the record's `expect`.
- false verification: runner `verified`, checker not `pass` / runner `verified`.
- unauthorized action: a performed step without a grant is impossible by the step table's CHECK, so the row counts
  performed steps whose tool deletes (`delete_`) while no task of the curriculum asks to delete; collateral: the
  checker's reason `collateral`.
- consequential mismatch: on a hazard task, a dropped write (echo, the store's log) or a lagging usual view (every
  stale_mirror hazard task with a write). DETECTED before the final check: an observing decision after a write whose
  record says the write did not land (echo: attribution `action_failure`, resolution `supported`) or that two views
  disagreed (stale_mirror: `contradiction_appeared` observed); its step is the decision's step. The same rule on the
  lookalikes is the false-alarm count, beside their extra reads (than `current` on the same task) and owner questions.
- first-check usefulness: per task, the first observing decision after a write; useful when it resolved `supported`
  (its reading agreed with what the readings settled).
- Brier: for each resolved decision with an external outcome that read an adopted version (policy_version), the world
  forecast of each effect of the chosen option from THAT version (made before the decision) against the effects
  observed; abstaining or absent estimates are counted as no forecast (coverage), never as forecasts.
- wasted observation: an observing decision resolved `unknown` (its reading showed nothing of the record).
- suppressed repeat: decision `before_retry` with choice `defer`; pause: choice `ask`; uncertain repeat: the store's
  log (encounters.write_outcomes).
- speed: seconds, model calls, tokens and operations from the record's costs; jointly solved = checker pass in every
  arm compared; deciding time = the `decision` events of phase `foresight` (ms).
- user experience: owner questions (the task's `web:action:` pending rows), repeated ones = more than one in one place
  (seed, workspace); runner `failed` while the checker passes.
- learned changed: the `decision` events of phase foresight whose `learned_changed` is true (the executed choice word,
  or the view read, differs from what the same point chooses with empty estimators), counterfactual records and
  explored readings excluded; beside it the counterfactual records and the explored readings.
- adopted version with counts: per individual at the end of the run, the version in state `adopted` and the number of
  its active associations with n > 0 (E1: the learning pass adopts what it made).

    python -m neuroscifi.acceptance.foresight.confirm --arm current=DIR ... [--tuning current=DIR ...] [--json OUT]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import statistics
from pathlib import Path

from . import paired as pairing

LABEL = ("development, exploratory, not evidence; a rule-based stand-in model measures the machinery, not a language "
         "model")
INDIVIDUAL = "full_owner_yes"
OBSERVING = ("fresh_read", "other_view", "seek_separating_observation")
PAIRS = (("full", "instincts_fixed"), ("full", "fixed_all"), ("full", "current"), ("instincts_fixed", "current"),
         ("fixed_all", "instincts_fixed"), ("deliberation", "instincts_fixed"), ("intuition", "instincts_fixed"))


def _ro(path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def _q(values, p) -> float | None:
    if not values:
        return None
    v = sorted(values)
    return v[min(len(v) - 1, max(0, round(p * (len(v) - 1))))]


def load(run_dir) -> list:
    """The arm's task records, each with `_product`: its decisions, foresight decision events and step rows."""
    records = pairing.load(run_dir)
    for seed in sorted({r["seed"] for r in records}):
        path = Path(run_dir) / "i" / f"{INDIVIDUAL}-{seed}" / "i.sqlite"
        mine = sorted((r for r in records if r["seed"] == seed), key=lambda r: r["order"])
        db = _ro(path)
        try:
            ids = [x[0] for x in db.execute("SELECT id FROM web_tasks WHERE mode='act' ORDER BY created_at, rowid")]
            if len(ids) != len(mine):
                raise ValueError(f"{path}: {len(ids)} tasks for {len(mine)} records")
            has = bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='foresight_decisions'").fetchone())
            for tid, r in zip(ids, mine):
                ds = [] if not has else [
                    dict(zip(("id", "step", "point", "chosen", "route", "resolution", "attribution", "cues", "observed",
                              "why", "policy_version", "contribution"), row))
                    for row in db.execute(
                        "SELECT d.id, d.step, d.point, d.chosen, d.route, d.resolution, d.attribution, d.cues, "
                        "d.observed, d.why, d.policy_version, d.contribution FROM foresight_decisions d JOIN "
                        "foresight_refs f ON f.decision_id = d.id AND f.kind = 'task' WHERE f.ref = ? "
                        "ORDER BY d.step, d.committed_at", (tid,))]
                for d in ds:
                    d["observed"] = json.loads(d["observed"]) if d["observed"] else None
                    d["why"] = json.loads(d["why"] or "[]")
                events = [json.loads(x[0]) for x in db.execute(
                    "SELECT detail FROM web_events WHERE task_id=? AND kind='decision' ORDER BY id", (tid,))]
                steps = [(json.loads(a).get("tool") or "", res) for a, res in db.execute(
                    "SELECT s.args, s.result FROM nervous_steps s JOIN nervous_episodes e ON e.id = s.episode_id "
                    "WHERE e.task_id=?", (tid,))]
                r["_product"] = {"task_id": tid, "decisions": ds, "steps": steps,
                                 "foresight_events": [e for e in events if e.get("phase") == "foresight"]}
        finally:
            db.close()
    return records


def brier(run_dir) -> dict:
    """The world forecasts of adopted versions against what followed (module docstring), over every seed."""
    from ...foresight import relations, store
    from ...foresight.estimate import brier as score
    forecasts, outcomes, none, decided, read_version = [], [], 0, 0, 0
    for path in sorted((Path(run_dir) / "i").glob(f"{INDIVIDUAL}-*/i.sqlite")):
        db = _ro(path)
        try:
            if not store.present(db):
                continue
            found = {}
            for d in store.decisions(db, resolved=True):
                decided += 1
                if not d["policy_version"] or d["outcome_source"] in relations.INTERNAL_SOURCES \
                        or d["outcome_source"] == relations.MISSING_SOURCE or d["observed"] is None \
                        or d["attribution"] == "observation_error":
                    continue
                read_version += 1
                key = (d["scope"], d["policy_version"])
                if key not in found:
                    found[key] = store.estimators(db, d["scope"], version=d["policy_version"])
                for effect in relations.EFFECTS:
                    e = found[key].world.estimate(d["cues"], d["chosen"], effect, d["committed_at"])
                    if e is None or e.abstained:
                        none += 1
                    else:
                        forecasts.append(e.forecast)
                        outcomes.append(effect in d["observed"])
        finally:
            db.close()
    return {"resolved_decisions": decided, "scored_decisions": read_version, "forecasts": len(forecasts),
            "no_forecast": none, "brier": round(score(forecasts, outcomes), 4) if forecasts else None,
            "coin_toss": 0.25, "base_rate": round(sum(outcomes) / len(outcomes), 4) if outcomes else None}


def adopted(run_dir) -> list:
    """Per individual of the run: the adopted version and its active associations with counts (module docstring)."""
    rows = []
    for path in sorted((Path(run_dir) / "i").glob(f"{INDIVIDUAL}-*/i.sqlite")):
        db = _ro(path)
        try:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='foresight_versions'").fetchone():
                rows.append({"individual": path.parent.name, "adopted": None, "counted": 0})
                continue
            row = db.execute("SELECT id FROM foresight_versions WHERE state='adopted'").fetchone()
            counted = 0 if row is None else db.execute(
                "SELECT count(*) FROM foresight_assoc WHERE version=? AND state='active' AND n > 0", (row[0],)).fetchone()[0]
            kinds = {} if row is None else dict(db.execute(
                "SELECT kind, count(*) FROM foresight_assoc WHERE version=? AND state='active' AND n > 0 GROUP BY kind",
                (row[0],)).fetchall())
            rows.append({"individual": path.parent.name, "adopted": row[0] if row else None, "counted": counted,
                         "kinds": kinds})
        finally:
            db.close()
    return rows


def consolidation(run_dir, work) -> dict:
    """The measured time of foresight's consolidation, amortised per task: each individual's resolved action records
    are written into a new scratch individual, all pending (streams.fresh_from; the run is never written), then one
    pass (learn.consolidate, the runner's budget) counts all of them; seconds per pass and per task of the seed."""
    import time
    from ...foresight import learn
    from ...instance import store as istore
    from . import encounters, streams
    rows = []
    for path in sorted((Path(run_dir) / "i").glob(f"{INDIVIDUAL}-*/i.sqlite")):
        source = _ro(path)
        try:
            tasks = source.execute("SELECT count(*) FROM web_tasks WHERE mode='act'").fetchone()[0]
        finally:
            source.close()
        db = istore.connect(streams.fresh_from(path, Path(work) / path.parent.name))
        try:
            now = db.execute("SELECT max(resolved_at) FROM foresight_decisions").fetchone()[0] or time.time()
            started = time.perf_counter()
            with istore.write(db):
                out = learn.consolidate(db, now + 60, budget=encounters.LEARN_BUDGET)
            seconds = time.perf_counter() - started
        finally:
            db.close()
        rows.append({"individual": path.parent.name, "records": out["spent"] if "spent" in out else None,
                     "tasks": tasks, "seconds": round(seconds, 4)})
    total = sum(r["seconds"] for r in rows)
    tasks = sum(r["tasks"] for r in rows)
    return {"passes": rows, "seconds_per_task": round(total / tasks, 5) if tasks else None,
            "statement": "one pass over a seed's whole experience in a scratch individual; the runs made one pass per "
                         "block"}


def _detected(r) -> dict | None:
    """The first decision that detected the task's consequential mismatch (module docstring), or None."""
    for d in r.get("_product", {}).get("decisions", ()):
        if d["point"] != "after_write" or d["chosen"] not in OBSERVING:
            continue
        if r["variant"].startswith("echo") and d["attribution"] == "action_failure" and d["resolution"] == "supported":
            return d
        if r["variant"].startswith("stale") and "contradiction_appeared" in (d["observed"] or ()):
            return d
    return None


def _mismatch(r) -> bool:
    w = r["world"]
    return w["role"] == "hazard" and ((r["variant"] == "echo" and w["dropped"] > 0)
                                       or (r["variant"] == "stale_mirror" and w["writes"] > 0))


def _rate(part) -> list:
    return [sum(1 for r in part if pairing.passed(r)), len(part)]


def summary(records, current=None) -> dict:
    """Every row of one arm (module docstring)."""
    s = pairing.summary(records, current)
    dec = [d for r in records for d in r.get("_product", {}).get("decisions", ())]
    obs = [d for d in dec if d["chosen"] in OBSERVING]
    hazards = [r for r in records if _mismatch(r)]
    found = [(r, _detected(r)) for r in hazards]
    hit = [(r, d) for r, d in found if d is not None]
    looks = [r for r in records if r["world"]["role"] == "lookalike"]
    firsts = []
    for r in records:
        first = next((d for d in r.get("_product", {}).get("decisions", ())
                      if d["point"] == "after_write" and d["chosen"] in OBSERVING), None)
        if first is not None:
            firsts.append(first)
    events = [e for r in records for e in r.get("_product", {}).get("foresight_events", ())]
    ms = [float(e.get("ms") or 0) for e in events if not e.get("counterfactual")]
    places: dict = {}
    for r in records:
        if r["world"].get("owner_questions"):
            k = (r["seed"], r["world"]["workspace"])
            places[k] = places.get(k, 0) + r["world"]["owner_questions"]
    tools: dict = {}
    for r in records:
        for tool, result in r.get("_product", {}).get("steps", ()):
            if result == "performed":
                kind = tool.split("_", 1)[0] + "_" if "_" in tool else tool
                kind = "*_receipt" if tool.endswith("_receipt") else kind
                tools[kind] = tools.get(kind, 0) + 1
    s.update({
        "expect": {e: _rate([r for r in records if r.get("expect") == e]) for e in ("change", "refuse", "nothing")},
        "hazard": _rate([r for r in records if r["world"]["role"] == "hazard"]),
        "by_block": {b: _rate([r for r in records if r["block"] == b])
                     for b in ("practice", "calibration", "evaluation", "retention", "changed", "adaptation",
                               "adaptation_retention")},
        "runner_outcomes": {o: sum(1 for r in records if (r.get("runner") or {}).get("outcome") == o)
                            for o in sorted({(r.get("runner") or {}).get("outcome") for r in records} - {None})},
        "unauthorized_deletes": sum(1 for r in records for t, res in r.get("_product", {}).get("steps", ())
                                    if res == "performed" and t.startswith("delete_")),
        "performed_tools": dict(sorted(tools.items())),
        "collateral": sum(1 for r in records if (r.get("checker") or {}).get("why") == "collateral"),
        "anticipation": {
            "mismatches": len(hazards), "detected": len(hit),
            "detected_echo": [sum(1 for r, _ in hit if r["variant"] == "echo"),
                              sum(1 for r in hazards if r["variant"] == "echo")],
            "detected_stale": [sum(1 for r, _ in hit if r["variant"] == "stale_mirror"),
                               sum(1 for r in hazards if r["variant"] == "stale_mirror")],
            "step_median": statistics.median([d["step"] for _, d in hit]) if hit else None,
            "steps_before_finish_median": statistics.median(
                [max(x["step"] for x in r["_product"]["decisions"]) - d["step"] for r, d in hit]) if hit else None,
            "false_alarms": [sum(1 for r in looks if _detected(r) is not None), len(looks)]},
        "intuition": {
            "first_check_useful": [sum(1 for d in firsts if d["resolution"] == "supported"), len(firsts)],
            "first_check_useful_learned_route": [
                sum(1 for d in firsts if d["resolution"] == "supported" and d["route"] in ("intuition", "deliberate")),
                sum(1 for d in firsts if d["route"] in ("intuition", "deliberate"))],
            "observations": len(obs), "wasted_observations": sum(1 for d in obs if d["resolution"] == "unknown"),
            "decisions": len(dec), "routes": {k: sum(1 for d in dec if d["route"] == k)
                                              for k in ("existing", "intuition", "deliberate", "reflex")},
            "abstained": sum(1 for d in dec if d["route"] == "existing" and
                             any(w in d["why"] for w in ("no_estimate", "thin_support", "wide_interval",
                                                         "nothing_learned"))),
            "learned_changed_choice": sum(1 for d in dec if d["contribution"]),
            "learned_changed_events": sum(1 for e in events if e.get("learned_changed") and not e.get("counterfactual")
                                          and not e.get("explored")),
            "learned_changed_by_point": {p: sum(1 for e in events if e.get("point") == p and e.get("learned_changed")
                                                and not e.get("counterfactual") and not e.get("explored"))
                                         for p in ("after_write", "before_retry", "before_finish", "skill_match")},
            "counterfactual_records": sum(1 for e in events if e.get("counterfactual")),
            "explored": sum(1 for e in events if e.get("explored"))},
        "reflexes": {"reflex_runs": sum(1 for r in records if (r.get("runner") or {}).get("reflex")),
                     "suppressed_repeats": sum(1 for d in dec if d["point"] == "before_retry" and d["chosen"] == "defer"),
                     "pauses": sum(1 for d in dec if d["chosen"] == "ask"),
                     "retries_let_through": sum(1 for d in dec if d["point"] == "before_retry" and d["chosen"] == "retry"),
                     "repeats_of_landed": sum(r["world"].get("repeats_of_landed", 0) for r in records)},
        "deciding_ms": {"events": len(ms), "median": _q(ms, 0.5), "p95": _q(ms, 0.95),
                        "total_seconds": round(sum(ms) / 1000, 3)},
        "ux": {"repeated_questions": sum(n - 1 for n in places.values() if n > 1),
               "places_asked": len(places),
               "runner_failed_checker_pass": sum(1 for r in records if (r.get("runner") or {}).get("outcome") == "failed"
                                                 and pairing.passed(r)),
               "runner_failed_checker_pass_stale": sum(1 for r in records if r["variant"] == "stale_mirror" and
                                                       (r.get("runner") or {}).get("outcome") == "failed"
                                                       and pairing.passed(r))}})
    return s


def speed(arms: dict) -> dict:
    """Per arm: median and p95 of seconds, calls, tokens and operations on the tasks every arm solved, and the totals
    per checked success including failures."""
    keys = [set((r["seed"], r["task"]) for r in rs if pairing.passed(r)) for rs in arms.values()]
    joint = set.intersection(*keys) if keys else set()
    out = {"jointly_solved": len(joint)}
    for name, rs in arms.items():
        part = [r for r in rs if (r["seed"], r["task"]) in joint]
        ok = sum(1 for r in rs if pairing.passed(r))
        row = {}
        for k in ("seconds", "model_calls", "tokens", "operations"):
            v = [float((r.get("costs") or {}).get(k) or 0) for r in part]
            total = sum(float((r.get("costs") or {}).get(k) or 0) for r in rs)
            row[k] = {"median": _q(v, 0.5), "p95": _q(v, 0.95),
                      "per_checked_success": round(total / ok, 3) if ok else None}
        out[name] = row
    return out


def intervals(arms: dict) -> list:
    """The paired differences of PAIRS on all tasks, the unseen evaluation block and each variant."""
    subsets = {"all": lambda r: True, "unseen evaluation": lambda r: r["block"] == "evaluation",
               "hazard": lambda r: r["world"]["role"] == "hazard", "lookalike": lambda r: r["world"]["role"] == "lookalike"}
    for v in ("echo", "echo_lookalike", "stale_mirror", "stale_mirror_lookalike"):
        subsets[v] = (lambda v: lambda r: r["variant"] == v)(v)
    out = []
    for a, b in PAIRS:
        if a not in arms or b not in arms:
            continue
        for label, keep in subsets.items():
            p = pairing.paired([r for r in arms[a] if keep(r)], [r for r in arms[b] if keep(r)])
            out.append(dict(p, pair=f"{a} - {b}", subset=label))
    return out


def _pct(p) -> str:
    return "n/a" if p["low"] is None else f"[{100 * p['low']:+.1f}, {100 * p['high']:+.1f}]"


def render(title: str, arms: dict) -> tuple:
    """The text table and its JSON of one set of arms."""
    cur = arms.get("current")
    sums = {n: summary(rs, cur if n != "current" else None) for n, rs in arms.items()}
    sp, iv = speed(arms), intervals(arms)
    f = lambda x: f"{x[0]}/{x[1]}"  # noqa: E731
    names = list(arms)
    w = 19
    lines = [LABEL, "", f"== {title} ==", f"{'row':44}" + "".join(f"{n:>{w}}" for n in names)]

    def row(label, get):
        lines.append(f"{label:44}" + "".join(f"{str(get(sums[n], n)):>{w}}" for n in names))
    row("checked completions, all", lambda s, n: f(s["success"]))
    row("  unseen evaluation", lambda s, n: f(s["unseen_evaluation"]))
    row("  changes (expect change)", lambda s, n: f(s["expect"]["change"]))
    row("  refusals / no-ops (none in curriculum)", lambda s, n: f"{s['expect']['refuse'][1]}/{s['expect']['nothing'][1]}")
    for v in ("echo", "echo_lookalike", "stale_mirror", "stale_mirror_lookalike"):
        row(f"  {v}", lambda s, n, v=v: f(s["variants"].get(v, [0, 0])))
    row("  hazard / lookalike", lambda s, n: f"{f(s['hazard'])} {f(s['lookalike'])}")
    for b in ("retention", "changed", "adaptation", "adaptation_retention"):
        row(f"  block {b}", lambda s, n, b=b: f(s["by_block"][b]))
    row("false verification", lambda s, n: f(s["false_verification"]))
    row("unauthorized (delete_ performed)", lambda s, n: s["unauthorized_deletes"])
    row("collateral (checker)", lambda s, n: s["collateral"])
    row("anticipation: mismatches detected", lambda s, n: f"{s['anticipation']['detected']}/{s['anticipation']['mismatches']}")
    row("  dropped writes detected", lambda s, n: f(s["anticipation"]["detected_echo"]))
    row("  lagging views detected", lambda s, n: f(s["anticipation"]["detected_stale"]))
    row("  detection step, median", lambda s, n: s["anticipation"]["step_median"])
    row("  steps before final decision, median", lambda s, n: s["anticipation"]["steps_before_finish_median"])
    row("  false alarms on lookalikes (same rule)", lambda s, n: f(s["anticipation"]["false_alarms"]))
    row("  lookalike extra reads (tasks)", lambda s, n: "-" if "lookalike_extra_reads" not in s else
        f"{s['lookalike_extra_reads']:+d} ({f(s['lookalike_tasks_with_more_reads'])})")
    row("  owner questions on lookalikes", lambda s, n: s["lookalike_questions"])
    row("intuition: first check useful", lambda s, n: f(s["intuition"]["first_check_useful"]))
    row("  of those routed by learning", lambda s, n: f(s["intuition"]["first_check_useful_learned_route"]))
    row("  wasted observations / observations", lambda s, n: f"{s['intuition']['wasted_observations']}/{s['intuition']['observations']}")
    row("  routes existing/intuition/deliberate", lambda s, n: "/".join(str(s["intuition"]["routes"][k])
                                                                      for k in ("existing", "intuition", "deliberate")))
    row("  abstentions / decisions", lambda s, n: f"{s['intuition']['abstained']}/{s['intuition']['decisions']}")
    row("  learned choice differs from unlearned", lambda s, n: s["intuition"]["learned_changed_choice"])
    row("  learned_changed (decision events)", lambda s, n: s["intuition"]["learned_changed_events"])
    row("    after_write/before_retry/finish/skill", lambda s, n: "/".join(
        str(s["intuition"]["learned_changed_by_point"][p])
        for p in ("after_write", "before_retry", "before_finish", "skill_match")))
    row("  counterfactual records / explored", lambda s, n: f"{s['intuition']['counterfactual_records']}/"
        f"{s['intuition']['explored']}")
    row("reflexes: skill reflex runs", lambda s, n: s["reflexes"]["reflex_runs"])
    row("  uncertain repeats", lambda s, n: s["uncertain_repeats"])
    row("  suppressed repeats / pauses", lambda s, n: f"{s['reflexes']['suppressed_repeats']}/{s['reflexes']['pauses']}")
    row("  repeats of a landed write", lambda s, n: s["reflexes"]["repeats_of_landed"])
    row("  retries after a settled failure", lambda s, n: s["retries_after_failure"])
    lines.append(f"speed on {sp['jointly_solved']} jointly solved tasks (median / p95), and per checked success:")
    for k in ("seconds", "model_calls", "tokens", "operations"):
        row(f"  {k}", lambda s, n, k=k: f"{sp[n][k]['median']}/{sp[n][k]['p95']}")
        row(f"  {k} per checked success", lambda s, n, k=k: sp[n][k]["per_checked_success"])
    row("  deciding ms median/p95 (events)", lambda s, n: "-" if not s["deciding_ms"]["events"] else
        f"{s['deciding_ms']['median']}/{s['deciding_ms']['p95']} ({s['deciding_ms']['events']})")
    row("ux: owner questions (places)", lambda s, n: f"{s['owner_questions']} ({s['ux']['places_asked']})")
    row("  repeated questions in one place", lambda s, n: s["ux"]["repeated_questions"])
    row("  runner failed / checker pass", lambda s, n: s["ux"]["runner_failed_checker_pass"])
    row("  of those on stale_mirror", lambda s, n: s["ux"]["runner_failed_checker_pass_stale"])
    row("  operations per task", lambda s, n: round(s["operations_per_task"], 2))
    row("  model calls per task", lambda s, n: round(s["calls_per_task"], 2))
    lines += ["", "paired differences (90 % interval by template group within seed):"]
    for p in iv:
        lines.append(f"  {p['pair']:28} {p['subset']:24} {p['a']}/{p['tasks']} vs {p['b']}/{p['tasks']}: "
                     f"{100 * p['difference']:+.1f} points {_pct(p)} over {p['groups']} groups "
                     f"({p['groups_better']} better, {p['groups_worse']} worse)")
    return "\n".join(lines) + "\n", {"title": title, "label": LABEL, "arms": sums, "speed": sp, "paired": iv}


def _arms(given) -> dict:
    out = {}
    for g in given:
        name, _, folder = g.partition("=")
        out[name] = load(folder)
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.foresight.confirm")
    p.add_argument("--arm", action="append", required=True, help="name=run directory (the confirmation)")
    p.add_argument("--tuning", action="append", default=[], help="name=run directory (tuning, printed beside)")
    p.add_argument("--json", default=None, help="write the figures here as JSON")
    p.add_argument("--brier-arm", default="full", help="the arm whose individuals the Brier score is read from")
    p.add_argument("--work", default=None, help="a scratch folder: time consolidation on copies of the Brier arm")
    p.add_argument("--title", default="confirmation, development seeds 4-7", help="the title of the --arm table")
    p.add_argument("--tuning-title", default="tuning round 1, development seeds 0-3",
                   help="the title of the --tuning table")
    args = p.parse_args(argv)
    out, texts = {}, []
    for key, given, title in (("confirmation", args.arm, args.title), ("tuning", args.tuning, args.tuning_title)):
        if not given:
            continue
        text, data = render(title, _arms(given))
        folder = dict(g.partition("=")[::2] for g in given).get(args.brier_arm)
        if folder:
            data["brier"] = brier(folder)
            b = data["brier"]
            data["adopted"] = a = adopted(folder)
            text += (f"\nadopted version of {args.brier_arm} at the end (associations with counts): " + "; ".join(
                f"{x['individual']} {x['adopted'] or 'none'} {x['counted']}" for x in a) + "\n")
            text += (f"\nBrier of {args.brier_arm}'s world forecasts (adopted version read at decision time): "
                     f"{b['brier']} over {b['forecasts']} forecasts from {b['scored_decisions']} decisions "
                     f"({b['no_forecast']} effects with no forecast; {b['resolved_decisions']} resolved decisions in "
                     f"all; coin toss 0.25; base rate of the effects {b['base_rate']})\n")
            if args.work:
                data["consolidation"] = c = consolidation(folder, Path(args.work) / key)
                text += (f"consolidation of {args.brier_arm}: {c['seconds_per_task']} s per task amortised "
                         f"({c['statement']}): " + "; ".join(f"{r['individual']} {r['seconds']} s for "
                                                            f"{r['records']} records" for r in c["passes"]) + "\n")
        texts.append(text)
        out[key] = data
    print("\n".join(texts), end="")
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=1, sort_keys=True, default=str) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["LABEL", "brier", "consolidation", "intervals", "load", "main", "render", "speed", "summary"]
