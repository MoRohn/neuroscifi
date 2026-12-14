"""The opportunity funnel of a nervous evaluator run (directive section 2; spec 1.4): how many learning opportunities
survive each stage, from a run directory's records.jsonl and, when the run kept them, its scratch individuals
(`i/<arm>-<seed>/i.sqlite`, read only). Development only; nothing here is evidence of capability.

STAGES, per arm (columns: each family, and all):
  tasks                     task records
  plan accepted             the loop's plan check accepted a plan (`runner.plan_tries` holds "accepted"; records
                            older than lane N24 have no plan_tries: n/a)
  grounded action           at least one step performed (`runner.performed` >= 1)
  runner verified           the runner's outcome is `verified`
  independently verified    runner verified and the independent checker passed
  eligible for induction    independently verified, checked on the `independent` channel and not a reflex run (what
                            skills.candidates may take as a source; the source must also hold steps whose own verdict
                            is pass, which only the individual shows: `usable sources` below)
  usable sources            (individuals only) eligible episodes that skills.material accepts with at least one step
                            whose own verdict is pass, or a service call acknowledged in an episode verified on an
                            independent read-back (skills.acknowledged)
  skills induced            pass records: parts.induce.induced (by environment when individuals are kept)
  trials run                pass records: parts.trials.trials
  eligible                  pass records: parts.trials.eligible
  adopted                   the owner's promotions the harness made (owner_promoted) plus the validated gate's
                            (parts.promote.promoted)
  later matched             tasks after an adoption (same arm and seed, later in records.jsonl) whose episode's class
                            (intent_class, env_class) is an adopted skill's (individuals only; from records alone, a
                            lower bound: later tasks of the kind and intent of a reflex run of that skill)
  reflex used               runner.reflex
  reflex succeeded          reflex and checker pass
Induction words: what each pass said of each due class (parts' `classes` list: induced, not_enough, not_aligned, ...).
TERMINAL REASONS (every task, one word each): verified; budget (outcome exhausted, or the harness's time limit);
no_plan; invalid_arguments (refused for the act contract: ACT_CONTRACT); refusal_words (refused by authority for
another word: risk_above_grant, target_absent, ...); check_failed (acted; the goal check failed or stayed unknown:
outcome failed or unverified without a reason); other (any other reason word).

`python -m neuroscifi.acceptance.foresight.funnel RUN_DIR_OR_RECORDS [...]` prints one table per arm.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ACT_CONTRACT = ("schema_refused", "value_not_in_plan", "how_not_in_verb", "out_of_scope", "refused_repeatedly",
                "invalid_arguments", "unknown_handle")
STAGES = ("tasks", "plan accepted", "grounded action", "runner verified", "independently verified",
          "eligible for induction", "usable sources", "skills induced", "trials run", "eligible", "adopted",
          "later matched", "reflex used", "reflex succeeded")
REASONS = ("verified", "budget", "no_plan", "invalid_arguments", "refusal_words", "check_failed", "other")
FAMILY_OF_ENVIRONMENT = {"files": "B", "terminal": "B", "service": "C", "web": "A", "desktop": "D", "mobile": "E"}


def load(path) -> tuple[list, Path | None]:
    """(records, run directory or None) of a run directory or a records file."""
    path = Path(path)
    run_dir = path if path.is_dir() else None
    records_path = path / "records.jsonl" if path.is_dir() else path
    out = []
    for line in records_path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out, run_dir


def terminal(r: dict) -> str:
    """The terminal reason word of one task record (module docstring)."""
    ru = r.get("runner") or {}
    outcome, reason = ru.get("outcome"), ru.get("reason")
    if outcome == "verified":
        return "verified"
    if outcome == "exhausted" or ru.get("harness") or str(reason or "").startswith("budget"):
        return "budget"
    if reason == "no_plan":
        return "no_plan"
    if outcome == "refused":
        return "invalid_arguments" if reason in ACT_CONTRACT else "refusal_words"
    if outcome in ("failed", "unverified") and not reason:
        return "check_failed"
    return "other"


def _passed(r) -> bool:
    return (r.get("checker") or {}).get("verdict") == "pass"


def _individual(run_dir: Path | None, arm: str, seed) -> sqlite3.Connection | None:
    if run_dir is None:
        return None
    path = run_dir / "i" / f"{arm}-{seed}" / "i.sqlite"
    if not path.exists():
        return None
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def _episodes(db, tasks_in_order: list) -> dict | None:
    """{record index: episode row dict} by order: the k-th task record of an arm and seed is the k-th webcortex task
    the evaluator submitted (one per task); None when the counts differ."""
    web = [row[0] for row in db.execute("SELECT id FROM web_tasks ORDER BY created_at, rowid")]
    if len(web) != len(tasks_in_order):
        return None
    cols = ("id", "task_id", "environment", "intent_class", "env_class", "outcome", "channel", "reflex")
    by_task = {}
    for row in db.execute(f"SELECT {', '.join(cols)} FROM nervous_episodes ORDER BY started_at, rowid"):
        by_task.setdefault(row[1], dict(zip(cols, row)))
    return {k: by_task.get(t) for k, t in enumerate(web)}


def _usable(db, episode: dict) -> bool:
    """skills.material's test, read only: performed, allowed steps, checked steps independent, at least one step
    whose own verdict is pass or that is a service call acknowledged in an episode verified on an independent
    read-back (skills.acknowledged: an api step, verdict unknown on the same channel; this module imports nothing
    of nervous, tests/nervous/test_nervous_boundaries.py)."""
    steps = list(db.execute("SELECT decision, result, verdict, channel, level FROM nervous_steps WHERE episode_id=?",
                            (episode["id"],)))
    if any(d != "allowed" or res != "performed" for d, res, _v, _c, _lv in steps):
        return False
    if any(c != "independent" for _d, _r, v, c, _lv in steps if v == "pass"):
        return False
    verified = episode.get("outcome") == "verified" and episode.get("channel") == "independent"
    return any(v == "pass" or (verified and lv == "api" and v == "unknown" and c == "same_channel")
               for _d, _r, v, c, lv in steps)


def funnel(records: list, run_dir: Path | None = None) -> dict:
    """{arm: {"stages": {stage: {column: count or None}}, "reasons": {...}, "induction_words": {...}, "notes": [...]}}"""
    out = {}
    for arm in sorted({r.get("arm") for r in records if r.get("record") in ("task", "pass")}):
        mine = [r for r in records if r.get("arm") == arm]
        tasks_ = [r for r in mine if r.get("record") == "task"]
        fams = sorted({r.get("family") for r in tasks_})
        cols = fams + ["all"]

        def count(test, rows=tasks_):
            got = {f: sum(1 for r in rows if r.get("family") == f and test(r)) for f in fams}
            got["all"] = sum(got.values())
            return got
        st = {"tasks": count(lambda r: True)}
        has_tries = any("plan_tries" in (r.get("runner") or {}) for r in tasks_)
        st["plan accepted"] = count(lambda r: "accepted" in ((r.get("runner") or {}).get("plan_tries") or ())) \
            if has_tries else dict.fromkeys(cols)
        st["grounded action"] = count(lambda r: ((r.get("runner") or {}).get("performed") or 0) >= 1)
        st["runner verified"] = count(lambda r: (r.get("runner") or {}).get("outcome") == "verified")
        st["independently verified"] = count(lambda r: (r.get("runner") or {}).get("outcome") == "verified"
                                             and _passed(r))

        def eligible(r):
            ru = r.get("runner") or {}
            return ru.get("outcome") == "verified" and _passed(r) and ru.get("channel") == "independent" \
                and not ru.get("reflex")
        st["eligible for induction"] = count(eligible)
        notes = []
        usable = dict.fromkeys(cols, 0)
        induced, trials_, elig, adopted, matched = (dict.fromkeys(cols, 0) for _ in range(5))
        words: dict = {}
        exact = True
        for seed in sorted({r.get("seed") for r in mine}):
            rows = [r for r in mine if r.get("seed") == seed]
            seed_tasks = [r for r in rows if r.get("record") == "task"]
            db = _individual(run_dir, arm, seed)
            eps = _episodes(db, seed_tasks) if db is not None else None
            if db is not None and eps is None:
                notes.append(f"seed {seed}: the individual's tasks do not line up with the records; records only")
            env_of_class, adopted_classes = {}, set()
            if eps is not None:
                for e in eps.values():
                    if e:
                        env_of_class[e["env_class"]] = e["environment"]
                for k, r in enumerate(seed_tasks):
                    e = eps.get(k)
                    if e and eligible(r) and _usable(db, e):
                        usable[r["family"]] += 1
                        usable["all"] += 1
            adoption_seen = False
            reflex_classes, tried = set(), set()
            for n, r in enumerate(rows):
                if r.get("record") == "pass":
                    rec = (r.get("pass") or {}).get("record") or {}
                    parts = rec.get("parts") or {}
                    for c in rec.get("classes") or ():
                        word = c[2] if len(c) > 2 else "?"
                        fam = FAMILY_OF_ENVIRONMENT.get(env_of_class.get(c[1]) or "", "?") if eps else "?"
                        words.setdefault(fam, {})
                        words[fam][word] = words[fam].get(word, 0) + 1
                    new_ids = [p["skill"] for p in r.get("owner_promoted") or () if p.get("promoted")]
                    fam_counts = _by_environment(db, rec, new_ids, tried) if eps is not None else None
                    for key, total, target in (("induced", (parts.get("induce") or {}).get("induced", 0), induced),
                                               ("trials", (parts.get("trials") or {}).get("trials", 0), trials_),
                                               ("eligible", (parts.get("trials") or {}).get("eligible", 0), elig),
                                               ("adopted", len(new_ids) + (parts.get("promote") or {}).get(
                                                   "promoted", 0), adopted)):
                        target["all"] += total
                        if fam_counts is not None:
                            for f, v in fam_counts[key].items():
                                if f in target:
                                    target[f] += v
                    if new_ids:
                        adoption_seen = True
                        if db is not None:
                            adopted_classes |= {tuple(x) for x in db.execute(
                                f"SELECT intent_class, env_class FROM nervous_skills WHERE id IN "
                                f"({','.join('?' * len(new_ids))})", new_ids)}
                    continue
                if r.get("record") != "task" or not adoption_seen:
                    continue
                ru = r.get("runner") or {}
                if ru.get("reflex"):
                    reflex_classes.add((r.get("kind"), r.get("intent")))
                if eps is not None:
                    e = eps.get(seed_tasks.index(r))
                    hit = bool(e and (e["intent_class"], e["env_class"]) in adopted_classes)
                else:
                    exact = False
                    hit = (r.get("kind"), r.get("intent")) in reflex_classes or bool(ru.get("reflex"))
                if hit:
                    matched[r["family"]] += 1
                    matched["all"] += 1
            if db is not None:
                db.close()
        has_db = run_dir is not None and any((run_dir / "i" / f"{arm}-{s}" / "i.sqlite").exists()
                                             for s in {r.get("seed") for r in mine})
        st["usable sources"] = usable if has_db else dict.fromkeys(cols)
        for name, values in (("skills induced", induced), ("trials run", trials_), ("eligible", elig),
                             ("adopted", adopted)):
            st[name] = values if has_db else {**dict.fromkeys(fams), "all": values["all"]}
        st["later matched"] = matched
        if not exact:
            notes.append("later matched: records only, a lower bound (kind and intent of a reflex run after an "
                         "adoption)")
        st["reflex used"] = count(lambda r: bool((r.get("runner") or {}).get("reflex")))
        st["reflex succeeded"] = count(lambda r: bool((r.get("runner") or {}).get("reflex")) and _passed(r))
        reasons = {w: count(lambda r, w=w: terminal(r) == w) for w in REASONS}
        out[arm] = {"columns": cols, "stages": st, "reasons": reasons, "induction_words": words, "notes": notes}
    return out


def _by_environment(db, rec: dict, owner_ids: list, counted: set) -> dict:
    """{"induced"|"trials"|"eligible"|"adopted": {family: n}} of one pass, from its id lists and the individual (a
    skill's trials, as the individual holds them at the end, are counted at the first pass that tried it)."""
    def fam(skill_id):
        row = db.execute("SELECT environment FROM nervous_skills WHERE id=?", (skill_id,)).fetchone()
        return FAMILY_OF_ENVIRONMENT.get(row[0] if row else "", "?")
    out = {k: {} for k in ("induced", "trials", "eligible", "adopted")}
    for item in rec.get("induced") or ():
        f = fam(item[0] if isinstance(item, list) else item)
        out["induced"][f] = out["induced"].get(f, 0) + 1
    for skill_id in rec.get("tried") or ():
        if skill_id in counted:
            continue
        counted.add(skill_id)
        f = fam(skill_id)
        n = db.execute("SELECT count(*) FROM nervous_trials WHERE skill_id=?", (skill_id,)).fetchone()[0]
        out["trials"][f] = out["trials"].get(f, 0) + n
    for skill_id in rec.get("eligible") or ():
        f = fam(skill_id)
        out["eligible"][f] = out["eligible"].get(f, 0) + 1
    for skill_id in owner_ids:
        f = fam(skill_id)
        out["adopted"][f] = out["adopted"].get(f, 0) + 1
    return out


def table(result: dict, title: str = "") -> str:
    lines = [title] if title else []
    for arm, a in result.items():
        cols = a["columns"]
        lines.append(f"[{arm}]" + " " * max(1, 24 - len(arm)) + "".join(f"{c:>8}" for c in cols))
        for stage in STAGES:
            vals = a["stages"][stage]
            lines.append(f"  {stage:<24}" + "".join(f"{'n/a' if vals.get(c) is None else vals[c]:>8}" for c in cols))
        lines.append("  terminal reasons")
        for w in REASONS:
            vals = a["reasons"][w]
            lines.append(f"    {w:<22}" + "".join(f"{vals[c]:>8}" for c in cols))
        if a["induction_words"]:
            lines.append("  induction words by family: " + "; ".join(
                f"{f} {dict(sorted(ws.items()))}" for f, ws in sorted(a["induction_words"].items())))
        lines += [f"  note: {n}" for n in a["notes"]]
        lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print("usage: python -m neuroscifi.acceptance.foresight.funnel RUN_DIR_OR_RECORDS [...]", file=sys.stderr)
        return 2
    for item in argv:
        records, run_dir = load(item)
        print(table(funnel(records, run_dir), f"== {item}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())


__all__ = ["ACT_CONTRACT", "REASONS", "STAGES", "funnel", "load", "main", "table", "terminal"]
