"""Real traces from an individual of the encounter runs (directive section 7; lane eval, item E): one task as a short
step-by-step listing built only from the stored rows: the step rows (nervous_steps: tool, authority, result, the step's
verdict and its evidence channel), the foresight decision records (ids, cues, allowed alternatives with their scores,
the committed choice, route and why, the observation, the resolution and attribution, the version read), the decision
events (time of deciding), the owner's corrections of the place, and each decision replayed by the pure core with
learned=False (store.replay). Every line is marked: PRODUCT (product execution), DECISION-ACTIVE (a decision carried
out), SHADOW (a would-be decision, nothing done), SIMULATION (a replay; nothing ran), OWNER (the owner's correction).
The individual's file is opened read-only.

    python -m neuroscifi.acceptance.foresight.traces --db PATH --task TASK_UUID
    python -m neuroscifi.acceptance.foresight.traces --db PATH --find      (candidate tasks for the three traces)
"""
from __future__ import annotations

import argparse
import json
import sqlite3

MARK = {"active": "DECISION-ACTIVE", "shadow": "SHADOW", "observe": "DECISION-OBSERVED"}


def _ro(path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def listing(path, task_id: str) -> list:
    from ...foresight import store
    db = _ro(path)
    try:
        lines = []
        objective = db.execute("SELECT objective FROM web_tasks WHERE id=?", (task_id,)).fetchone()
        lines.append(f"task {task_id}: {objective[0] if objective else '?'}")
        steps = db.execute(
            "SELECT s.n, json_extract(s.args, '$.tool'), json_extract(s.intention, '$.verb'), s.decision, s.refusal, "
            "s.result, s.verdict, s.channel, s.at FROM nervous_steps s JOIN nervous_episodes e ON e.id = s.episode_id "
            "WHERE e.task_id=? ORDER BY s.at, s.n", (task_id,)).fetchall()
        refs = [r[0] for r in db.execute("SELECT decision_id FROM foresight_refs WHERE kind='task' AND ref=?",
                                         (task_id,))]
        decisions = sorted((store.decision(db, i) for i in refs), key=lambda d: (d["committed_at"], d["id"]))
        events = {}
        for (detail,) in db.execute("SELECT detail FROM web_events WHERE task_id=? AND kind='decision'", (task_id,)):
            e = json.loads(detail)
            if e.get("phase") == "foresight":
                events[e.get("decision")] = e
        rows = [(at, "step", s) for *s, at in steps] + [(d["committed_at"], "decision", d) for d in decisions]
        for _, kind, x in sorted(rows, key=lambda r: r[0]):
            if kind == "step":
                n, tool, verb, decision, refusal, result, verdict, channel = x
                lines.append(f"PRODUCT  step {n}: {tool} (intention {verb}) authority {decision}"
                             f"{' (' + refusal + ')' if refusal else ''}, {result}; step verdict {verdict} "
                             f"on {channel}")
                continue
            d = x
            c, e = d["context"], events.get(d["id"], {})
            scores = ", ".join(f"{k} {v:.3f}" for k, v in sorted(d["scores"].items())) or "none"
            lines.append(f"{MARK.get(d['mode'], d['mode'])}  decision {d['id']} at {d['point']} (step {d['step']}): "
                         f"cues {d['cues'].text()}; allowed {', '.join(d['allowed'])} (scores: {scores}); existing "
                         f"policy {c.get('existing')}; route {d['route']} because {', '.join(d['why']) or '-'}; "
                         f"chose {d['chosen']}; version read {d['policy_version'] or 'none'}; deciding "
                         f"{e.get('ms', '?')} ms")
            if d["resolution"] is not None:
                lines.append(f"PRODUCT  observed {', '.join(d['observed'] or []) or 'nothing of the listed effects'}; "
                             f"resolved {d['resolution']} from {d['outcome_source']}, attribution {d['attribution']}; "
                             f"consequence {json.dumps(d['consequence'], sort_keys=True)}")
            if d["point"] in ("after_write", "before_retry", "skill_match", "before_finish"):
                plain = store.replay(db, d["id"], learned=False)
                learned = store.replay(db, d["id"], learned=True) if d["policy_version"] else plain
                lines.append(f"SIMULATION  replayed with learned=False: {plain['choice']} (route {plain['route']}); "
                             f"with the version read: {learned['choice']} (route {learned['route']})"
                             + ("; the learned choice differs" if plain["choice"] != learned["choice"] else ""))
            if d["contribution"]:
                lines.append(f"PRODUCT  contribution recorded: {json.dumps(d['contribution'], sort_keys=True)}")
        scopes = sorted({d["scope"] for d in decisions})
        for scope in scopes:
            for cid, rule, value, at, state in db.execute(
                    "SELECT id, rule, value, at, state FROM foresight_corrections WHERE scope=? ORDER BY at", (scope,)):
                lines.append(f"OWNER  correction {cid} in this place ({scope[:12]}): {rule} = {value} ({state})")
        return lines
    finally:
        db.close()


def find(path) -> dict:
    """Candidate tasks: decisions whose learned replay differs from the unlearned one; suppressed repeats and pauses;
    tasks in a place with an owner's correction."""
    from ...foresight import store
    db = _ro(path)
    try:
        out = {"learned_differs": [], "suppressed": [], "paused": [], "corrected_places": []}
        corrected = {r[0] for r in db.execute("SELECT scope FROM foresight_corrections")}
        for d in store.decisions(db, resolved=True):
            if d["domain"] != "action":
                continue
            task = next((r[1] for r in db.execute("SELECT kind, ref FROM foresight_refs WHERE decision_id=? AND "
                                                  "kind='task'", (d["id"],))), None)
            if d["policy_version"] and d["point"] in ("after_write", "before_retry", "skill_match", "before_finish"):
                if store.replay(db, d["id"], learned=True)["choice"] != store.replay(db, d["id"])["choice"]:
                    out["learned_differs"].append((task, d["id"], d["resolution"]))
            if d["point"] == "before_retry" and d["chosen"] == "defer":
                out["suppressed"].append((task, d["id"], d["resolution"]))
            if d["chosen"] == "ask":
                out["paused"].append((task, d["id"], d["resolution"]))
            if d["scope"] in corrected and d["point"] == "before_finish":
                out["corrected_places"].append((task, d["id"], d["resolution"]))
        return out
    finally:
        db.close()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.foresight.traces")
    p.add_argument("--db", required=True)
    p.add_argument("--task", default=None)
    p.add_argument("--find", action="store_true")
    args = p.parse_args(argv)
    if args.find:
        print(json.dumps(find(args.db), indent=1))
    if args.task:
        print("\n".join(listing(args.db, args.task)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["find", "listing", "main"]
