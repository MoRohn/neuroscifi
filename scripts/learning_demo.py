"""The closed learning cycle on one scratch individual (RECURSIVE R3-B), as far as this tree takes it: on this tree
it does not reach a candidate (below: what it shows). Measurement only.

A new individual in a temporary folder, through the product's real modules and its command line (`nsf learning ...`):

  history    the rule learned-v1 (no candidate yet: rules-v1 decides), learning at propose (the CLI). Its record is
             PLANTED, through the product's own writers (the scaffold tests/sleep uses): camera readings wrong a third
             of the time, references that rarely arrive, changes you confirmed often, and three acts taken with
             probability 0.9 and settled wrong, each after a change you confirmed (executive.resolve). Planted rows
             are named as planted in the transcript.
  nights     Sleep's real entry point (sleep/cycle.start_now and advance) with the learning step at its night budget:
             the product's gap rule opens a gap from the record (nobody names it); at the setting practice `own` (the
             default since RECURSIVE R4-B, spec 20) the night first checks that practice can be matched to the
             individual's own record (at least `match_min` retained traces, default 60, and the record's reference and
             labelled-act figures) and, only when it can, searches practice variants, tests a candidate in a fresh
             process (learning/candidate.test) and keeps or rejects it. Up to --nights nights, until a candidate is
             eligible.
  adoption   you, through the CLI: `nsf learning adopt` (decided_by owner), a `rollback` and a second `adopt` (the
             rolled-back candidate shown), and what stays open.
  restart    a NEW process (this script with --after) opens the same file with learning set to off (the CLI) and the
             practice generator unimportable (no practice assistance), and decides on a new problem: an unseen
             practice variant shaped like the gap's own search, its readings only.

The four links, each printed pass or fail (and on fail the record where it broke):
  1  in the restarted process, from the file alone: a decision's reason on the new problem names a candidate, that
     candidate is the one you adopted, its gap is the gap the product opened at night (origin observed) and that gap's
     cause is the cause read then; the new problem's input holds readings only (no id, no cause, no hint);
  2  that decision's action differs from rules-v1's (its learning_uses row), and on the new problem's variants, by
     their truth (practice.reward under V1), the candidate's utility beats rules-v1's AND always-defer's (learned-v1
     with DEFER_EVERYTHING) by at least BEAT;
  3  earlier abilities kept: on generic practice variants of every factor the candidate's utility is within the keep
     rule's retention tolerance of rules-v1's AND beats always-defer's by at least BEAT;
  4  the following skill with less budget: not built yet (the learning policy, learning/meta.py, has not landed).
Links 2 and 3 print the candidate's label (the product's `defer_everything` when its search marked it so) and the
share of decisions it deferred.

What it shows on this tree (spec v1 L5, 2026-12-13). The planted record holds 13 traces and no reference or
labelled-act figures, so every night says "Practice cannot match yet" and searches, proposes and applies nothing: no
candidate exists and links 1 to 3 are NOT REACHED (they are not failed and not passed; the links are kept, with
their checks unchanged, for a record from which a candidate is kept). Before spec 20 the night searched generic
practice and kept a candidate that only defers (link 1 passed, links 2 and 3 failed: docs/learning/STATUS.md).

Exit 0 only when what the demo claims is shown: the gap was opened from the record without being told AND either
(no candidate was kept, every night's record says why practice could not be matched, and nothing was proposed or
applied) or (a candidate was kept and links 1, 2 and 3 all pass). Link 4 is not built and is no part of the claim.
Writes <out>/transcript.txt and <out>/record.json (with the tree's `source`).

Usage:
  python scripts/learning_demo.py [--out docs/quality/evidence/learning_demo] [--scratch DIR] [--nights 3]
                                  [--night-decisions 2500] [--variants 24]
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

DAY = 86_400.0
EPOCH = "desk"
NEW_EPOCH = "new-problem"
CAMERAS = (("cam-a", 39), ("cam-b", 6), ("cam-c", 6))
NEW_BASE = 9_100_000            # the new problem's practice seeds (far from the night's)
KEPT_BASE = 9_300_000           # the earlier abilities' generic seeds
SHAPE = ("stratum", "noise", "change_rate", "reference_reliability")
BEAT = 0.05                     # by how much links 2 and 3 must beat always-defer (the keep rule's KEEP_MIN_GAIN)
REPO = Path(__file__).resolve().parents[1]


class Say:
    def __init__(self):
        self.lines = []

    def __call__(self, text=""):
        print(text, flush=True)
        self.lines.append(text)


def nsf(db: Path, *args) -> dict:
    """One `nsf learning ...` command in its own process (the real CLI); its JSON answer."""
    env = os.environ | {"PYTHONPATH": str(REPO / "src")}
    done = subprocess.run([sys.executable, "-m", "neuroscifi.cli", "learning", *args, "--db", str(db), "--json"],
                          capture_output=True, text=True, env=env, timeout=120)
    if done.returncode != 0:
        raise RuntimeError(f"nsf learning {' '.join(args)}: {done.stderr.strip()}")
    return json.loads(done.stdout)


# ---- the planted history (product writers) ---------------------------------------------------------------------------

def plant(db, t0: float) -> dict:
    """The planted record (module docstring): readings, three confident acts settled wrong after a confirmed change,
    ten reference requests (one answered), five more confirmed changes. Returns the errors' ids."""
    from neuroscifi.instance import evidence, executive, governance, store
    from neuroscifi.learning import features, record
    from neuroscifi.learning import rule as seam
    digest, instance = seam.digester(db), store.birth(db)["instance_id"]
    evidence.start_epoch(db, EPOCH, t0)
    n = 0
    for root, count in CAMERAS:
        for i in range(count):
            n += 1
            evidence.observe(db, {"id": f"r{n}", "epoch": EPOCH, "channel": "camera", "action": 0,
                                  "bit": 0 if i % 3 == 2 else 1, "root": root}, t0 + n)
    horizon = db.execute("SELECT max(seq) FROM evidence").fetchone()[0]
    neutral = {"gain_share": -1.0, "margin": 0.0, "mechanism_distance": 0.0, "reference_bits": 0.0,
               "question_bits": 0.0, "budget_left": 1.0, "reference_root": 1.0, "kind_camera": 1.0, "kind_word": 0.0,
               "kind_mechanism": 0.0, "readings_since": 0.0, "change_rate": 0.0, "confident_errors": 0.0,
               "continues_setup": 0.0}

    def decision(at, kind):
        with store.write(db):
            return db.execute("INSERT INTO decisions(epoch,state_version,decision,scope,reason,created_at) "
                              "VALUES(?,1,?,NULL,'planted by the demo',?)", (EPOCH, kind, at)).lastrowid

    errors = []
    for i, (root, _) in enumerate(CAMERAS):
        at, scope = t0 + 100 + i, f"camera:{root}"
        did = decision(at, "act")
        x = neutral | {"confident_errors": 0.5}
        tid = record.write_trace(
            db, epoch_digest=digest(EPOCH), decision_id=did, state_version=1, horizon=horizon, stratum="d.camera",
            rule="rules-v1", features=[x[k] for k in features.NAMES],
            allowed={"act": 1.0, "test_reference": 0.0, "defer": 0.0}, action="act", confidence=0.9, issued_at=at,
            scopes=[{"scope_digest": digest(EPOCH, scope), "scope_kind": seam.kind_of(scope),
                     "root_digest": governance.root_digest(instance, root), "stratum": "d.camera",
                     "probability": 0.9, "held": 1}])
        with store.write(db):
            pid = db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(?,'ask',?,?,?)",
                             (EPOCH, scope, f"Did {scope} change since evidence #1?", at + 5)).lastrowid
        change = executive.resolve(db, pid, "yes, it changed", at + 9, confirm=True)["changepoint"]
        record.settle_scope(db, tid, digest(EPOCH, scope), outcome="wrong", at=at + 10, source=None)
        errors.append({"decision": did, "trace": tid, "scope": scope, "probability": 0.9, "pending": pid,
                       "change": change.get("id") if isinstance(change, dict) else change, "planted": True})
    for i in range(10):
        at = t0 + 2000 + i
        tid = record.write_trace(
            db, epoch_digest=digest(EPOCH), decision_id=decision(at, "test_reference"), state_version=1,
            horizon=horizon, stratum="d.camera", rule="rules-v1", features=[neutral[k] for k in features.NAMES],
            allowed={"act": 0.0, "test_reference": 1.0, "defer": 0.0}, action="test_reference", confidence=0.6,
            issued_at=at)
        outcome = "informative" if i == 0 else "unanswered"
        record.settle_trace(db, tid, outcome=outcome, source="window" if outcome == "unanswered" else "reference",
                            settled_at=at + 5, elapsed=5.0, references_requested=1, questions_asked=0)
    for i in range(5):
        with store.write(db):
            db.execute("INSERT INTO changepoints(epoch,scope,since_seq,pending_id,created_at,confirmed) "
                       "VALUES(?,?,?,NULL,?,1)", (EPOCH, f"camera:cam-z{i}", horizon, t0 + 3000 + i))
    return {"errors": errors, "requests": 10, "changes": 5 + len(errors)}


# ---- the nights ------------------------------------------------------------------------------------------------------

def night(db, at: float) -> dict:
    from neuroscifi.sleep import cycle
    opened = cycle.start_now(db, at, by="owner:demo")
    if opened.get("action") != "opened":
        return {"refused": opened.get("reason")}
    last = {}
    for k in range(1, 400):
        last = cycle.advance(db, at + 30.0 * k)
        if last.get("state") in ("completed", "cancelled"):
            break
    return {"cycle": opened["cycle"], "state": last.get("state"), "reason": last.get("reason")}


def record_of(db) -> dict:
    gaps = [dict(zip(("id", "origin", "stratum", "cause", "status", "next_word"), r)) for r in db.execute(
        "SELECT id, origin, stratum, cause, status, next_word FROM learning_gaps ORDER BY opened_at, id")]
    for g in gaps:
        g["signature"] = next((json.loads(d) for (d,) in db.execute(
            "SELECT design FROM learning_experiments WHERE gap_id=? AND kind='search' AND design IS NOT NULL "
            "ORDER BY created_at LIMIT 1", (g["id"],))), None)
        if g["signature"]:
            g["signature"] = {k: g["signature"][k] for k in SHAPE if k in g["signature"]}
    experiments = [dict(zip(("id", "gap", "kind", "state", "word"), r)) for r in db.execute(
        "SELECT id, gap_id, kind, state, result_word FROM learning_experiments WHERE cycle_id IS NULL "
        "ORDER BY created_at, id")]
    candidates = [dict(zip(("id", "gap", "state", "rule_word", "decided_by", "label"), r[:5] + (
        (json.loads(r[5]) if r[5] else {}).get("arm"),))) for r in db.execute(
        "SELECT id, gap_id, state, rule_word, decided_by, training FROM learning_candidates ORDER BY created_at, id")]
    return {"gaps": gaps, "experiments": experiments, "candidates": candidates}


# ---- the new problem and the utilities (the demo's truth) ------------------------------------------------------------

def variants(sig: dict | None, base: int, n: int) -> list:
    from neuroscifi.learning import practice
    out, seed = [], base
    while len(out) < n and seed < base + 50 * n:
        env = practice.environment(sig, seed, generic=sig is None)
        seed += 1
        if not practice.unsound(env):
            out.append(env)
    return out


def scored(envs, params) -> dict:
    """The mean utility per decision by the variants' truth (V1) and the share of decisions that deferred."""
    from neuroscifi.learning import practice
    values, defers, decisions = [], 0, 0
    for env in envs:
        records = practice.run(env, params)["records"]
        values.append(practice.reward(records, env, "V1")["utility"])
        defers += sum(r["decision"] == "defer" for r in records)
        decisions += len(records)
    return {"utility": math.fsum(values) / len(values), "deferred": defers / decisions if decisions else None}


def compare(envs, params) -> dict:
    """The candidate, rules-v1 and always-defer (learned-v1 with DEFER_EVERYTHING) on the same variants."""
    from neuroscifi.learning import candidate
    return {"candidate": scored(envs, params), "rules_v1": scored(envs, None),
            "always_defer": scored(envs, candidate.DEFER_EVERYTHING), "variants": len(envs)}


def _line(c: dict, label) -> str:
    return (f"candidate {c['candidate']['utility']:.3f} (label {label or 'none'}, deferred "
            f"{c['candidate']['deferred']:.0%} of its decisions), rules-v1 {c['rules_v1']['utility']:.3f}, "
            f"always-defer (learned-v1 holding DEFER_EVERYTHING) {c['always_defer']['utility']:.3f}")


ALWAYS_DEFER_NOTE = ("always-defer here is learned-v1 holding candidate.DEFER_EVERYTHING on the same variants: it "
                     "scores below 0 because the references already requested in a variant are charged; it is not "
                     "the evaluator's always_defer arm, which scores 0")


def after(db_path: Path, problem: Path) -> int:
    """The restarted process (module docstring): learning off, no practice generator, the new problem's readings."""
    sys.modules["neuroscifi.learning.practice"] = None              # no practice assistance in this process
    from neuroscifi.instance import evidence, executive, store
    days = json.loads(problem.read_text())
    db = store.open_existing(db_path)
    try:
        t = float(db.execute("SELECT max(created_at) FROM decisions").fetchone()[0]) + DAY
        rows = {"pid": os.getpid(), "decisions": [],
                "input_keys": sorted({k for day in days for r in day for k in r})}
        start_rows = {t_: db.execute(f"SELECT count(*) FROM {t_}").fetchone()[0]
                      for t_ in ("learning_gaps", "learning_experiments", "learning_candidates")}
        evidence.start_epoch(db, NEW_EPOCH, t)
        for d, today in enumerate(days, 1):
            for k, r in enumerate(today):
                evidence.observe(db, {"id": f"n{d}-{k}", "epoch": NEW_EPOCH, "channel": r["channel"],
                                      "action": r["action"], "bit": r["bit"], "root": r["root"]},
                                 t + (d - 1) * DAY + 60 * (k + 1))
            out = executive.decide(db, NEW_EPOCH, t + d * DAY - 1, record=True)
            did = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
            use = db.execute("SELECT candidate_id, rules_action, taken_action FROM learning_uses WHERE "
                             "decision_id=?", (did,)).fetchone()
            reason = out.get("reason", "")
            named = re.search(r"\bcandidate (lc_[0-9a-f]+)", reason)
            chain = None
            if named:               # the reason's candidate, its gap and the gap's cause: read from the file alone
                row = db.execute("SELECT c.id, g.id, g.origin, g.cause FROM learning_candidates c JOIN learning_gaps g "
                                 "ON g.id = c.gap_id WHERE c.id=?", (named.group(1),)).fetchone()
                chain = dict(zip(("candidate", "gap", "origin", "cause"), row)) if row else {"candidate": named.group(1)}
            rows["decisions"].append({"id": did, "decision": out["decision"], "reason": reason, "chain": chain,
                                      "use": list(use) if use else None})
        rows["wrote"] = {t_: db.execute(f"SELECT count(*) FROM {t_}").fetchone()[0] - n
                         for t_, n in start_rows.items()}
        rows["practice_imported"] = sys.modules.get("neuroscifi.learning.practice") is not None
    finally:
        db.close()
    print(json.dumps(rows))
    return 0


# ---- the demo --------------------------------------------------------------------------------------------------------

def demo(out_dir: Path, scratch: Path, nights: int, night_decisions: int, n_variants: int) -> int:
    from neuroscifi.instance import store
    from neuroscifi.learning import candidate, config
    from neuroscifi.learning import rule as seam
    from neuroscifi.sleep import config as sleep_config
    from neuroscifi.acceptance.learning import driver
    say, rec = Say(), {"links": {}, "source": driver.source_block()}
    folder = Path(tempfile.mkdtemp(prefix="demo-", dir=scratch))
    db_path = folder / "individual.sqlite"
    try:
        t0 = math.floor(time.time() / DAY) * DAY - 6 * DAY
        db = store.create(db_path, t0, config=store.InstanceConfig(executive_rule="learned-v1"))
        nsf(db_path, "config", "--mode", "propose")
        cfg = config.load(db).config
        if night_decisions != cfg.night["decisions"]:
            config.save(db, dataclasses.replace(cfg, night=dict(cfg.night) | {"decisions": night_decisions}), t0,
                        by="owner:cli")
        sleep_config.save(db, sleep_config.SleepConfig(enabled=True, timezone="UTC"), t0, by="owner:demo")
        say(f"A new individual: {db_path.name} in a temporary folder; rule learned-v1; learning at propose; "
            f"night budget {night_decisions} simulated decisions.")
        planted = plant(db, t0)
        rec["planted"] = planted
        say("History (PLANTED through the product's writers): camera readings wrong a third of the time, references "
            "that rarely arrive (1 of 10), changes you confirmed often.")
        for e in planted["errors"]:
            say(f"  the original confident error: decision #{e['decision']} acted on {e['scope']} with probability "
                f"{e['probability']}, settled wrong after the change you confirmed (question #{e['pending']}, "
                f"change {e['change']}).")
        seen, eligible, cycles = None, None, []
        for k in range(nights):
            n = night(db, t0 + (k + 1) * DAY)
            cycles.append(n.get("cycle"))
            seen = record_of(db)
            say(f"Night {k + 1}: {n}")
            eligible = next((c for c in seen["candidates"] if c["state"] == "eligible"), None)
            if eligible or n.get("refused"):
                break
        rec["nights"], rec["record_after_nights"] = k + 1, seen
        observed = [g for g in seen["gaps"] if g["origin"] == "observed"]
        say("A gap opened without being told: " + ("; ".join(
            f"{g['id']} cause {g['cause']} on {g['stratum']}, signature {g['signature']}" for g in observed)
            if observed else "FAIL: no gap of origin observed in learning_gaps"))
        say("Investigated: " + ("; ".join(f"{x['id']} {x['kind']} ({x['state']}, {x['word']})"
                                          for x in seen["experiments"]) or "nothing"))
        for c in seen["candidates"]:
            say(f"  candidate {c['id']} on gap {c['gap']}: {c['state']} (keep rule: {c['rule_word']}; label "
                f"{c['label'] or 'none'})"
                + ("  <- a rejected candidate" if c["state"] == "rejected" else ""))
        if eligible is None:
            say("Kept overnight: nothing eligible; the record where it broke: " + json.dumps(seen["candidates"]))
            why = unmatched(db, cycles)
            rec["unmatched"] = why
            for k, said in enumerate(why["said"], 1):
                say(f"  night {k} said: {said}")
            plain = bool(observed) and why["nights"] == len(cycles) and not seen["candidates"] and not why["applied"]
            say(("Shown: " if plain else "NOT shown: ") + "the gap was opened from the record; practice could not be "
                "matched to it on any night, so nothing was searched, proposed or applied, and the record says why.")
            return finish(say, rec, out_dir, {1: None, 2: None, 3: None}, shown=plain)
        say(f"Kept overnight: candidate {eligible['id']} (eligible), waiting for you.")
        db.close()
        rec["adopt"] = nsf(db_path, "adopt", eligible["id"])
        rec["rollback"] = nsf(db_path, "rollback", eligible["id"])
        rec["adopt_again"] = nsf(db_path, "adopt", eligible["id"])
        db = store.open_existing(db_path)
        decided = db.execute("SELECT decision, decided_by FROM improvement_ledger ORDER BY id").fetchall()
        rec["ledger"] = decided
        say(f"Your adoption (nsf learning adopt {eligible['id']}), a rollback (nsf learning rollback: the rolled-back "
            f"candidate) and adopted again; the ledger: {decided}.")
        still = [g for g in record_of(db)["gaps"] if g["status"] not in ("closed", "invalidated")]
        say("Still open: " + ("; ".join(f"gap {g['id']} {g['status']}, next: {g['next_word']}" for g in still)
                              or "nothing"))
        params = seam.candidate_policy(db, eligible["id"])
        gap = next(g for g in seen["gaps"] if g["id"] == eligible["gap"])
        db.close()
        nsf(db_path, "config", "--mode", "off")
        sig = gap["signature"] or {"stratum": gap["stratum"]}
        new = variants(sig, NEW_BASE, n_variants)
        problem = folder / "problem.json"
        problem.write_text(json.dumps([[{k: r[k] for k in ("channel", "root", "action", "bit")} for r in day]
                                       for day in new[0]["days"]]))
        env = os.environ | {"PYTHONPATH": str(REPO / "src")}
        ran = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--after", str(db_path), str(problem)],
                             capture_output=True, text=True, env=env, timeout=600)
        if ran.returncode != 0:
            say("Restart: FAIL, the new process ended with " + ran.stderr.strip()[-400:])
            return finish(say, rec, out_dir, {1: False, 2: False, 3: False}, shown=False)
        later = json.loads(ran.stdout.strip().splitlines()[-1])
        rec["restart"] = later | {"parent_pid": os.getpid()}
        say(f"Restarted: process {later['pid']} (this one is {os.getpid()}), learning off, the practice generator "
            f"unimportable (imported: {later['practice_imported']}); a new problem of {len(new[0]['days'])} days. "
            f"Learning rows written: {later['wrote']}.")
        want = {"candidate": eligible["id"], "gap": gap["id"], "origin": "observed", "cause": gap["cause"]}
        chained = [d for d in later["decisions"] if d["chain"] == want]
        clean = later["input_keys"] == ["action", "bit", "channel", "root"]
        one = bool(chained) and clean and gap["origin"] == "observed"
        shown = chained[0] if chained else next((d for d in later["decisions"] if d["chain"]), None)
        say(f"Link 1 {'pass' if one else 'fail'}: " + (
            f"decision #{shown['id']} reason: {shown['reason'][:120]}...; read back from the file in process "
            f"{later['pid']}: candidate {shown['chain'].get('candidate')} -> gap {shown['chain'].get('gap')} "
            f"({shown['chain'].get('origin')}, cause {shown['chain'].get('cause')}); expected {want}; the input "
            f"held only {later['input_keys']}" if shown else
            "no decision's reason names a candidate: " + json.dumps(later["decisions"][:3])))
        used = [d for d in later["decisions"] if d["use"]]
        label = eligible.get("label")
        deferred_here = sum(d["decision"] == "defer" for d in later["decisions"]) / max(1, len(later["decisions"]))
        new_c = compare(new, params)
        mine, parent, defer = (new_c[k]["utility"] for k in ("candidate", "rules_v1", "always_defer"))
        two = bool(used) and mine > parent and mine >= defer + BEAT
        rec["utility"] = {"new_problem": new_c, "beat": BEAT, "label": label,
                          "restart_deferred": deferred_here}
        say(f"Link 2 {'pass' if two else 'fail'}: " + (
            f"decision #{used[0]['id']} took {used[0]['use'][2]} where rules-v1 takes {used[0]['use'][1]}; "
            if used else "no learning_uses row on the new problem; ") +
            f"in the restarted process {deferred_here:.0%} of its {len(later['decisions'])} decisions deferred; "
            f"utility per decision on {len(new)} variants by their truth (V1): {_line(new_c, label)}; it must beat "
            f"rules-v1 and always-defer by {BEAT} ({ALWAYS_DEFER_NOTE})")
        kept = variants(None, KEPT_BASE, n_variants)
        old_c = compare(kept, params)
        k_mine, k_parent, k_defer = (old_c[k]["utility"] for k in ("candidate", "rules_v1", "always_defer"))
        three = k_mine >= k_parent - candidate.KEEP_RETENTION_TOLERANCE and k_mine >= k_defer + BEAT
        rec["utility"]["earlier"] = old_c | {"tolerance": candidate.KEEP_RETENTION_TOLERANCE}
        say(f"Link 3 {'pass' if three else 'fail'}: earlier abilities on {len(kept)} generic variants: "
            f"{_line(old_c, label)} (within {candidate.KEEP_RETENTION_TOLERANCE} of rules-v1 and {BEAT} above "
            f"always-defer needed)")
        return finish(say, rec, out_dir, {1: one, 2: two, 3: three}, shown=bool(observed) and one and two and three)
    finally:
        try:
            db.close()
        except Exception:                               # noqa: BLE001 - already closed
            pass
        shutil.rmtree(folder, ignore_errors=True)


def unmatched(db, cycles) -> dict:
    """Why the nights searched nothing, from the record: the nights whose sets row says practice could not be
    matched (spec 20.2, 20.4), each night's own sentence (learning/cycle.py summary), and whether anything was applied
    (an active candidate or a learned decision)."""
    from neuroscifi.learning import cycle as learning
    from neuroscifi.learning import record
    found = [c for c in cycles if c and db.execute(
        "SELECT 1 FROM learning_experiments WHERE cycle_id=? AND json_extract(result, '$.stopped') = "
        "'practice_unmatched'", (c,)).fetchone()]
    said = [next((x for x in learning.summary(db, c)["lines"] if x.startswith("Practice ")), "nothing said")
            for c in cycles if c]
    applied = record.active(db) is not None or db.execute("SELECT count(*) FROM learning_uses").fetchone()[0] > 0
    return {"nights": len(found), "said": said, "applied": applied}


def finish(say, rec, out_dir: Path, links: dict, *, shown: bool) -> int:
    for k, v in links.items():
        if v is None:
            say(f"Link {k} not reached: no candidate was kept, so there is nothing to adopt or to decide with.")
    say("Link 4 not built yet: the following skill with less budget needs the learning policy (learning/meta.py), "
        "which has not landed.")
    passed = sum(v is True for v in links.values())
    rec["links"] = {str(k): "not reached" if v is None else bool(v) for k, v in links.items()} | {"4": "not built yet"}
    rec["shown"] = bool(shown)
    words = ("none", "one", "two", "three", "four")
    say(f"{words[passed].capitalize()} of four links {'passes' if passed == 1 else 'pass'} (link 4 is not built "
        "yet" + ("; links 1 to 3 were not reached" if all(v is None for v in links.values()) else "") + ").")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "transcript.txt").write_text("\n".join(say.lines) + "\n")
    (out_dir / "record.json").write_text(json.dumps(rec, indent=1, sort_keys=True, default=str) + "\n")
    return 0 if shown else 1


def main(argv=None) -> int:
    if argv is None and len(sys.argv) == 4 and sys.argv[1] == "--after":
        return after(Path(sys.argv[2]), Path(sys.argv[3]))
    p = argparse.ArgumentParser(description="the closed learning cycle on one scratch individual (RECURSIVE R3-B)")
    p.add_argument("--out", default=str(REPO / "docs" / "quality" / "evidence" / "learning_demo"))
    p.add_argument("--scratch", default=None, help="the temporary folder's parent (default: the system's)")
    p.add_argument("--nights", type=int, default=3)
    p.add_argument("--night-decisions", type=int, default=2500)
    p.add_argument("--variants", type=int, default=24)
    args = p.parse_args(argv)
    return demo(Path(args.out), Path(args.scratch or tempfile.gettempdir()), args.nights, args.night_decisions,
                args.variants)


if __name__ == "__main__":
    raise SystemExit(main())
