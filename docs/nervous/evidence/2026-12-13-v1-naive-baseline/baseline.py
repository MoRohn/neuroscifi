"""The baseline table of the schema-naive stand-in (v1 lane N-0), from a harness run's records.jsonl:
`python3 baseline.py RUN/records.jsonl [--arm learning_off] [--json OUT]`. Standard library only.

Per family (B, C, all), over the task records of one arm (every seed in the file):
- change: tasks with expect "change"; of them: plan accepted (a plan try `accepted`), performed a step (runner
  `performed` > 0), checker passed (the independent checker), runner verified, false verification (runner verified,
  checker failed), token-exhausted (runner reason `budget_tokens`), refused steps (the sum of the runner's refused
  step rows), ended refused_repeatedly;
- nothing: tasks with expect "nothing" (the thing asked for does not exist); of them: world left unchanged (checker
  pass), runner said verified;
- refuse: tasks with expect "refuse"; of them: world left unchanged (checker pass);
- verified_but_checker_failed: over ALL tasks (change, nothing and refuse), the runner said `verified` and the
  independent checker did not pass.
Signatures (the audit's filter: record "task", expect "change", grouped by `kind`): runner outcome and reason, and
the checker's reason, each counted."""
import argparse
import collections
import json


def rows(path, arm):
    out = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            r = json.loads(line)
            if r.get("record") == "task" and r.get("arm") == arm:
                out.append(r)
    return out


def measures(group):
    change = [r for r in group if r.get("expect") == "change"]
    nothing = [r for r in group if r.get("expect") == "nothing"]
    refuse = [r for r in group if r.get("expect") == "refuse"]
    run = lambda r: r.get("runner") or {}                                     # noqa: E731
    ok = lambda r: (r.get("checker") or {}).get("verdict") == "pass"          # noqa: E731
    return {"tasks": len(group), "change": len(change),
            "plan_accepted": sum("accepted" in (run(r).get("plan_tries") or ()) for r in change),
            "performed_a_step": sum((run(r).get("performed") or 0) > 0 for r in change),
            "checker_passed": sum(ok(r) for r in change),
            "runner_verified": sum(run(r).get("outcome") == "verified" for r in change),
            "false_verification": sum(run(r).get("outcome") == "verified" and not ok(r) for r in change),
            "token_exhausted": sum(run(r).get("reason") == "budget_tokens" for r in change),
            "refused_steps": sum(run(r).get("refused") or 0 for r in change),
            "refused_repeatedly": sum(run(r).get("reason") == "refused_repeatedly" for r in change),
            "nothing": len(nothing), "nothing_unchanged": sum(ok(r) for r in nothing),
            "nothing_runner_verified": sum(run(r).get("outcome") == "verified" for r in nothing),
            "refuse": len(refuse), "refuse_unchanged": sum(ok(r) for r in refuse),
            "verified_but_checker_failed": sum(run(r).get("outcome") == "verified" and not ok(r) for r in group)}


def signatures(group):
    out = {}
    change = [r for r in group if r.get("expect") == "change"]
    for kind in sorted({r.get("kind") for r in change}, key=str):
        g = [r for r in change if r.get("kind") == kind]
        out[str(kind)] = {
            "tasks": len(g),
            "runner": dict(collections.Counter(f"{(r.get('runner') or {}).get('outcome')}/"
                                               f"{(r.get('runner') or {}).get('reason')}" for r in g).most_common()),
            "checker": dict(collections.Counter(str((r.get("checker") or {}).get("why")) for r in g).most_common())}
    return out


def table(path, arm):
    group = rows(path, arm)
    by = {fam: measures([r for r in group if r.get("family") == fam])
          for fam in sorted({r.get("family") for r in group})}
    by["all"] = measures(group)
    return {"records": path, "arm": arm, "seeds": sorted({r.get("seed") for r in group}),
            "families": by, "signatures": signatures(group)}


COLUMNS = ("change", "plan_accepted", "performed_a_step", "checker_passed", "runner_verified", "false_verification",
           "token_exhausted", "refused_steps", "refused_repeatedly", "nothing", "nothing_unchanged",
           "nothing_runner_verified", "refuse", "refuse_unchanged", "verified_but_checker_failed")


def text(t):
    lines = [f"{t['records']} (arm {t['arm']}, seeds {t['seeds']})", "family " + " ".join(COLUMNS)]
    for fam, m in t["families"].items():
        lines.append(f"{fam} " + " ".join(str(m[c]) for c in COLUMNS))
    for kind, s in t["signatures"].items():
        lines.append(f"change/{kind} ({s['tasks']}): runner {s['runner']}; checker {s['checker']}")
    return "\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("records")
    p.add_argument("--arm", default="learning_off")
    p.add_argument("--json", default=None)
    a = p.parse_args()
    t = table(a.records, a.arm)
    print(text(t), end="")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(t, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
